#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""多义拆分（V11.34）后端守卫：`query_word_metadata()` 的 `entries` 契约

为什么要有这个守卫：
`entries` 是前端分组**唯一**的依据。它一旦坏掉（下标越界、一个释义被两个条目
同时认领、词性没归一），前端不会报错 —— 只会少显示几条、或者把同一句释义印两遍。
无头回归用的是**桩数据**，抓不到真后端算出来的东西，所以这里直接调用真函数，
喂一个用**真库 DDL** 建的小库。

用法：
    python tests/check_polysemy_split.py      # 7 节，秒级

设计原则：
- 小库的 DDL 从真库读（`SELECT sql FROM sqlite_master`），不手抄 —— 手抄的表结构
  迟早和真库漂移，而漂移后这个守卫会「照样全绿」。
- 每条断言都**同时**验证正反两面：该露的露、该不露的不露。
- 去重口径必须与旧实现（`if d not in merged`）逐项一致 ——
  V11.34 把 O(n²) 的 `in list` 换成下标字典，换实现不改语义，得证明。
"""
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

from web_api import query_word_metadata  # noqa: E402
from pos_norm import normalize_pos, pos_rank  # noqa: E402

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


def _partition_violations(defs, entries):
    """`def_indices` 必须构成**分区**：每条释义恰好被一个条目认领，且正好覆盖 0..n-1。

    返回问题列表（空 = 没问题）。**故意抽成函数**：这样假绿检验能把这里放水成
    永远返回 []，再看 §2 的内建自测会不会红 —— 守卫不许「空转还判绿」。
    """
    problems = []
    owner = {}
    for i, e in enumerate(entries):
        for k in e.get('def_indices') or []:
            if k in owner:
                problems.append('第 %d 条释义被条目 %d 和 %d 同时认领' % (k, owner[k], i))
            owner[k] = i
    missing = [k for k in range(len(defs)) if k not in owner]
    if missing:
        problems.append('有 %d 条释义没有任何条目认领：%s' % (len(missing), missing[:5]))
    return problems


def real_ddl():
    if not os.path.exists(DB):
        raise SystemExit('主库不存在：%s' % DB)
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    try:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='words'").fetchone()
    finally:
        conn.close()
    if not row or not row[0]:
        raise SystemExit('读不到 words 表的 DDL')
    return row[0]


def make_db(ddl):
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.execute(ddl)
    return conn


def add_row(conn, word, source, pos, defs, etym=''):
    conn.execute(
        'INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, '
        'etymology_text, etymology_detail, morphemes, cognates, line_num) '
        'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
        (word, source, json.dumps(pos, ensure_ascii=False), '[]',
         json.dumps(defs, ensure_ascii=False), '[]', etym, '{}', '[]', '[]', 1))
    conn.commit()


def sec_section1(conn):
    says('§1 条目数 / 顺序 / 字段（entries 必须逐行对得上，不许合并）')
    md = query_word_metadata(conn, 'bank')
    check(len(md['entries']) == 4, '§1 4 行应出 4 个条目，实际 %d' % len(md['entries']))
    srcs = [e['source'] for e in md['entries']]
    check(srcs == ['kaikki', 'kaikki', 'wordnet', 'etymology_db'],
          '§1 条目顺序应与行序一致，实际 %s' % srcs)
    e0 = md['entries'][0]
    check(e0['pos'] == ['noun'] and e0['pos_labels'] == ['名词'],
          '§1 pos / pos_labels 不对：%s / %s' % (e0['pos'], e0['pos_labels']))
    check(e0['pos_rank'] == pos_rank('noun'),
          '§1 pos_rank 不等于 pos_norm.pos_rank(noun)')
    check(e0['definition_count'] == 3, '§1 definition_count 应为 3（原始条数），实际 %s'
          % e0['definition_count'])
    # 同源多行不许被合并 —— 这是 entries 存在的理由
    check(srcs.count('kaikki') == 2, '§1 同源两行被合并成一个条目了')
    # sources 仍是老形状（每源一行）：这是**已知行为**，任何人想按源取全部行都不能用它
    check(list(md['sources'].keys()) == ['kaikki', 'wordnet', 'etymology_db'],
          '§1 sources 的键不对：%s' % list(md['sources'].keys()))
    print('  bank：4 行 → 4 个条目；sources 仍只留每源一行（已知，用 entries）')


def sec_section2(conn):
    says('§2 分区不变量：每个释义**恰好**归属一个条目，且归属的是第一个收录它的条目')
    # 内建自测（先测守卫自己，再测被测代码）：
    check(bool(_partition_violations([{}, {}], [{'def_indices': [0, 1]},
                                                {'def_indices': [1]}])),
          '§2 自测：重复归属没有被抓住（守卫空转）')
    check(bool(_partition_violations([{}, {}], [{'def_indices': [0]}])),
          '§2 自测：漏掉的释义没有被抓住（守卫空转）')

    md = query_word_metadata(conn, 'bank')
    defs = md['merged']['definitions']
    problems = _partition_violations(defs, md['entries'])
    check(not problems, '§2 归属不是分区：%s' % problems[:3])
    # 独立复算：某个下标的第一归属，必须是「第一个含这句释义的行」
    keys_in_rows = []
    for row in list(conn.execute("SELECT definitions FROM words WHERE word='bank' ORDER BY id")):
        keys_in_rows.append([json.dumps(d, sort_keys=True, ensure_ascii=False)
                             for d in json.loads(row['definitions'])])
    merged_keys = [json.dumps(d, sort_keys=True, ensure_ascii=False) for d in defs]
    owner = {}
    for i, e in enumerate(md['entries']):
        for k in e['def_indices']:
            owner[k] = i
    bad = []
    for k, ow in owner.items():
        want = None
        for ri, keys in enumerate(keys_in_rows):
            if merged_keys[k] in keys:
                want = ri
                break
        if want != ow:
            bad.append((k, want, ow))
    check(not bad, '§2 归属不是「第一个收录它的条目」：%s' % bad[:5])
    print('  %d 条释义，%d 个条目，无重复归属、无遗漏' % (len(defs), len(md['entries'])))


def sec_section3(conn):
    says('§3 词性归一：adj / adjective 不许同时出现；未知词性原样透传')
    md = query_word_metadata(conn, 'bank')
    check(md['merged']['pos_list'] == ['noun', 'verb'],
          '§3 pos_list 应归一成 noun,verb，实际 %s' % md['merged']['pos_list'])
    # 这条是归一的核心：同一个词性被两个源写成两种值
    md3 = query_word_metadata(conn, 'posmix')
    check(md3['merged']['pos_list'] == ['adj', 'adv'],
          '§3 posmix 的 pos_list 应为 adj,adv（adjective/adverb 必须归一），实际 %s'
          % md3['merged']['pos_list'])
    check('adjective' not in md3['merged']['pos_list'],
          '§3 pos_list 里还有 adjective')
    # 反向：表里没有的词性不许被"猜"成别的
    mdz = query_word_metadata(conn, 'zzz')
    check(mdz['merged']['pos_list'] == ['xyz'],
          '§3 未知词性应原样透传（不许猜），实际 %s' % mdz['merged']['pos_list'])
    print('  adjective→adj、adverb→adv 已归一；未知词性 xyz 原样透传')


def sec_section4(conn):
    says('§4 去重口径必须与旧实现逐项一致（换实现不改语义）')
    md = query_word_metadata(conn, 'dup')
    # 旧实现
    old = []
    for row in conn.execute("SELECT definitions FROM words WHERE word='dup' ORDER BY id"):
        for d in json.loads(row['definitions']):
            if d not in old:
                old.append(d)
    check(md['merged']['definitions'] == old,
          '§4 新去重结果与旧实现不同：%d vs %d 条'
          % (len(md['merged']['definitions']), len(old)))
    # 键顺序不同但内容相同的 dict 必须算同一个（Python dict 判等不看键序）
    check(len(md['merged']['definitions']) == 2,
          '§4 dup 应只剩 2 条（跨行相同 + 键序不同算一条），实际 %d'
          % len(md['merged']['definitions']))
    # 反过来：只差一个「别的键」的两条**不是**同一条 —— 判等键必须比全部键值，
    # 只比 pos+text 会把带不同 tags 的两条义项误并成一条。
    md_tagged = query_word_metadata(conn, 'tagged')
    check(len(md_tagged['merged']['definitions']) == 2,
          '§4 tagged 的两条义项只差 tags，应保留 2 条（判等键不能只比 pos+text），实际 %d'
          % len(md_tagged['merged']['definitions']))
    print('  与旧实现逐项相同；键序不同但内容相同的释义仍被认作同一条')


def sec_section5(conn):
    says('§5 边界：没有释义的行、非 dict 释义、空词')
    md = query_word_metadata(conn, 'bank')
    empty = [e for e in md['entries'] if e['definition_count'] == 0]
    check(len(empty) == 1, '§5 etymology_db 那行没有释义，应留下 1 个空条目')
    check(empty and empty[0]['def_indices'] == [], '§5 空条目的 def_indices 必须是 []')
    md2 = query_word_metadata(conn, 'weird')
    check(md2['merged']['definitions'] == ['plain string', {'pos': 'noun', 'text': 'd'}],
          '§5 字符串释义项应原样保留在 merged 里，实际 %s'
          % md2['merged']['definitions'])
    check(len(md2['entries'][0]['def_indices']) == 2, '§5 字符串释义也要有归属下标')
    md3 = query_word_metadata(conn, 'nosuchword')
    check(md3['entries'] == [] and md3['merged']['definitions'] == [],
          '§5 不存在的词应返回空 entries，实际 %s' % md3['entries'])
    print('  空条目 / 字符串释义 / 不存在的词都有确定行为')


def sec_section6(conn):
    says('§6 三个高频词的实况（真库）：前 5 条到底覆盖了几个条目')
    if not os.path.exists(DB):
        check(False, '§6 主库不存在，跳过')
        return
    real = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    real.row_factory = sqlite3.Row
    try:
        for w in ('bank', 'set', 'run'):
            md = query_word_metadata(real, w)
            n_entries = len([e for e in md['entries'] if e['def_indices']])
            total = len(md['merged']['definitions'])
            first = len(md['entries'][0]['def_indices'])
            check(total > 5, '§6 %s 的释义应有 5 条以上（否则这个样本说明不了问题）' % w)
            check(n_entries > 1, '§6 %s 应有多于 1 个有释义的条目' % w)
            check(first > 5, '§6 %s 第一个条目就超过 5 条 —— 老口径必然只显示它' % w)
            print('  %-5s %3d 条释义 / %2d 个有释义条目：第一个条目 %d 条，'
                  '老口径前 5 条全压在它上面' % (w, total, n_entries, first))
    finally:
        real.close()


def sec_section7():
    says('§7 前端契约：分组必须由 entries 驱动，且「前 5 条」的老写法必须消失')
    app = open(os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js'),
               encoding='utf-8').read()
    trans = open(os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'translation-module.js'),
                 encoding='utf-8').read()
    html = open(os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html'),
                encoding='utf-8').read()
    need_app = [
        ("md.entries", 'app.js 没有读 metadata.entries（分组会退回按 pos 的兜底）'),
        ("e.def_indices", 'app.js 没有用 def_indices 建组'),
        ("e.pos_labels", 'app.js 没有用后端给的中文词性标签（前端会另写一份表）'),
        ("visibleDefinitionIndices", 'app.js 没有可见下标集合（翻译会退回写死前 N 条）'),
        ("hiddenDefinitionGroupsCount", 'app.js 没有隐藏组数（会静默少显示）'),
        ("hiddenDefinitionGroupsSenses", 'app.js 没有隐藏条数'),
        ("ensureDefTranslations", 'app.js 没有按下标补翻的函数'),
    ]
    for token, msg in need_app:
        # V11.127 起按可见下标补翻的函数搬进 translation-module.js
        hay = trans if token == 'ensureDefTranslations' else app
        check(token in hay, '§7 ' + msg)
    check('definitionsList.slice(0, 5)' not in app and
          'definitionsList.slice(0, 5)' not in html,
          '§7 还有 definitionsList.slice(0, 5) —— 老口径没删干净')
    check('DEF_TRANSLATE_LIMIT' not in app,
          '§7 DEF_TRANSLATE_LIMIT 还在（新口径由可见集合决定，留着会两套口径打架）')
    need_html = [
        ('visibleDefinitionGroups', 'index.html 没有渲染 visibleDefinitionGroups'),
        ('hasMultipleDefinitionGroups', 'index.html 没有区分单组/多组'),
        ('isDefTranslationPending', 'index.html 的「翻译中…」没有按真实在飞来显示'),
        ('toggleAllDefinitionGroups', 'index.html 没有「展开其余分组」'),
    ]
    for token, msg in need_html:
        check(token in html, '§7 ' + msg)
    print('  源码契约 %d 项全部在位' % (len(need_app) + len(need_html) + 2))


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    ddl = real_ddl()
    conn = make_db(ddl)

    # bank：4 行（kaikki 名词 3 条 / kaikki 动词 2 条 / wordnet 名词 adjective? 不，
    # 这里 wordnet 用 'adjective' 来测归一 → 换成一个 adj 行）+ etymology_db 空行
    add_row(conn, 'bank', 'kaikki', ['noun'],
            [{'pos': 'noun', 'text': 'financial institution'},
             {'pos': 'noun', 'text': 'branch office'},
             {'pos': 'noun', 'text': 'river edge'}])
    add_row(conn, 'bank', 'kaikki', ['verb'],
            [{'pos': 'verb', 'text': 'to tilt'},
             {'pos': 'verb', 'text': 'to deposit'}])
    add_row(conn, 'bank', 'wordnet', ['noun'],
            [{'pos': 'noun', 'text': 'sloping land'},
             # 故意和 kaikki 第一行重复一句 —— 用来验「同一句只归第一个条目」
             {'pos': 'noun', 'text': 'branch office'}])
    add_row(conn, 'bank', 'etymology_db', ['noun'], [])
    # posmix：同一个词性被两个源写成两种值（wordnet 写全称）
    add_row(conn, 'posmix', 'kaikki', ['adj'], [{'pos': 'adj', 'text': 'p1'}])
    add_row(conn, 'posmix', 'wordnet', ['adjective'], [{'pos': 'adjective', 'text': 'p2'}])
    add_row(conn, 'posmix', 'wordnet', ['adverb'], [{'pos': 'adverb', 'text': 'p3'}])
    # zzz：表里没有的词性 —— 必须原样透传，不许猜
    add_row(conn, 'zzz', 'kaikki', ['xyz'], [{'pos': 'xyz', 'text': 'z'}])
    # dup：跨行重复 + 键序不同但内容相同
    add_row(conn, 'dup', 'kaikki', ['noun'],
            [{'pos': 'noun', 'text': 'same'}, {'pos': 'noun', 'text': 'only once'}])
    add_row(conn, 'dup', 'wordnet', ['noun'],
            [{'text': 'same', 'pos': 'noun'}])
    # weird：字符串释义项
    add_row(conn, 'weird', 'kaikki', ['noun'], ['plain string', {'pos': 'noun', 'text': 'd'}])
    # tagged：只差一个别的键 —— 判等必须比全部键值，不能只比 pos+text
    add_row(conn, 'tagged', 'kaikki', ['noun'],
            [{'pos': 'noun', 'text': 'x', 'tags': ['a']},
             {'pos': 'noun', 'text': 'x', 'tags': ['b']}])

    sec_section1(conn)
    sec_section2(conn)
    sec_section3(conn)
    sec_section4(conn)
    sec_section5(conn)
    sec_section6(conn)
    sec_section7()

    print('\n' + '=' * 74)
    if FAIL:
        print('失败 %d 项：' % len(FAIL))
        for f in FAIL:
            print('  -', f)
        return 1
    print('全部通过（%d 项断言）' % PASS[0])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
