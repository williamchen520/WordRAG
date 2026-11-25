#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""语域 / 主题打标（V11.35）守卫

为什么要有这个守卫：
`word_sense_tags` 的 `def_index` 是「这个 `words` 行的第几条释义」。
它一旦错位（源里 sense 顺序与库里 definitions 顺序对不上），标签会挂到**别的释义**上 ——
而界面看起来一切正常：一个词确实有「俚语」标签，只是挂错了句子。
同理，如果按词打标（整行共用一组标签），用户会看到「银行」被标成俚语，
只因同一行的「Money; profit.」是俚语（实测 19.93% 的条目只有部分义项带语域）。

这两类错误都**不会报错**，只会静默给出错误的知识。所以这里的断言必须：
  · 正向：该挂上的挂上了（`bank` 的「Money; profit.」= 俚语）
  · 反向：不该挂的没挂（同一行的「A branch office…」不是俚语）

用法：
    ./venv_rag/Scripts/python.exe tests/check_sense_tags.py     # 7 节

设计原则（与前几个守卫一致）：
- 小库的 DDL 从真库读，不手抄。
- 全库不变量用**独立实现**复算，不复用 `backfill_sense_tags.check_invariants()`
  —— 复用等于「同一段代码自己证明自己」。
- 每条断言都同时有正反两面。
"""
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

from web_api import query_word_metadata  # noqa: E402
from register_taxonomy import (  # noqa: E402
    NOT_REGISTER_BUT_USAGE, REGISTER_GROUPS, REGISTER_ORDER, REGISTER_TAGS,
    TOPIC_LABELS, primary_topic, register_group_rank, register_of, registers_of_raw,
    topic_label,
)

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')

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


def connect():
    if not os.path.exists(DB):
        raise SystemExit('主库不存在：%s' % DB)
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# §1 收敛表本身
# ---------------------------------------------------------------------------
def sec_taxonomy():
    says('§1 收敛表（web_service/register_taxonomy.py）')
    codes = [v[0] for v in REGISTER_TAGS.values()]
    check(len(codes) == len(set(codes)), 'REGISTER_TAGS 的 code 有重复')
    check(len(REGISTER_TAGS) == 14, '语域标签应为 14 个，实际 %d' % len(REGISTER_TAGS))
    check(sorted(REGISTER_ORDER) == sorted(set(codes)),
          'REGISTER_ORDER 必须与 REGISTER_TAGS 一一对应')
    check(all(v[2] in REGISTER_GROUPS for v in REGISTER_TAGS.values()),
          '有标签的组不在 REGISTER_GROUPS 里')

    # 态度类标签**不许**混进语域（它们归第 10 项）
    leaked = [t for t in NOT_REGISTER_BUT_USAGE if t in REGISTER_TAGS]
    check(not leaked, '态度标签被误纳入语域：%s' % leaked)
    for t in NOT_REGISTER_BUT_USAGE:
        check(register_of(t) is None, 'register_of(%s) 应返回 None' % t)

    # 表外标签一律不猜
    check(register_of('plural') is None, 'register_of(plural) 应返回 None（语法标签不是语域）')
    check(register_of('') is None, 'register_of("") 应返回 None')
    check(register_of(None) is None, 'register_of(None) 应返回 None')

    # 顺序稳定：registers_of_raw 的结果不受输入顺序影响（set 迭代顺序不可依赖）
    a = registers_of_raw(['slang', 'obsolete'])
    b = registers_of_raw(['obsolete', 'slang', 'plural'])
    check(a == b == ['obsolete', 'slang'],
          'registers_of_raw 应按 REGISTER_ORDER 排序且忽略非语域标签，实际 %s / %s' % (a, b))

    # 组的排序位必须有意义
    check(register_group_rank('古旧') < register_group_rank('比喻'),
          '组排序位不对（古旧应排在比喻之前）')
    check(register_group_rank('不存在的组') == len(REGISTER_GROUPS),
          '未知组应排最后而不是抛异常')

    # 主题表：不许空洞、不许原样回显
    check(len(TOPIC_LABELS) >= 60, '主题中文标签太少（%d），收敛表没起作用' % len(TOPIC_LABELS))
    check(all(TOPIC_LABELS.values()), '主题表有空标签')
    check(all(k not in v for k, v in TOPIC_LABELS.items()), '主题标签只是原样回显英文标识符')
    check(topic_label('rail-transport-niche-xyz') is None, '表外主题必须返回 None（不猜）')
    check(topic_label('chemistry') == '化学', 'chemistry 应映射到「化学」')

    # 「最具体」的判据方向：越罕见越优先
    freq = {'natural-sciences': 99022, 'chemistry': 38483, 'organic-chemistry': 16299}
    check(primary_topic(['natural-sciences', 'chemistry', 'organic-chemistry'], freq)
          == 'organic-chemistry', 'primary_topic 应选频次最低（最具体）的那个')
    check(primary_topic([], freq) is None, '空 topics 应返回 None')


# ---------------------------------------------------------------------------
# §2 表结构（DDL 从真库读，不手抄）
# ---------------------------------------------------------------------------
def sec_schema(conn):
    says('§2 表结构')
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='word_sense_tags'"
    ).fetchone()
    check(row is not None, 'word_sense_tags 表不存在（回填没跑？）')
    if not row:
        return False
    sql = row[0]
    for col in ('word_id', 'def_index', 'kind', 'tag', 'rank'):
        check(col in sql, '表缺少列：%s' % col)
    check('PRIMARY KEY' in sql, '表缺少主键（重复写入会翻倍）')

    # 主键必须包含这四列，否则「同一条释义同一个标签」可以被插两次
    cols = [r[1] for r in conn.execute('PRAGMA table_info(word_sense_tags)')]
    check(cols == ['word_id', 'def_index', 'kind', 'tag', 'rank'],
          '列顺序/列名与预期不符：%s' % cols)

    n = conn.execute('SELECT COUNT(*) FROM word_sense_tags').fetchone()[0]
    check(n > 500000, '行数太少（%d）—— 回填可能只写了一部分' % n)
    print('  表内 %s 行' % format(n, ','))
    return True


def _count_partial_tagged_rows(conn):
    """统计「有的释义带语域标签、有的不带」的 words 行数。

    这是「标签是义项级」的**唯一可量化证据**。如果回填时把整行共用一组标签，
    这个数会掉到 0，而界面上看不出任何异常（每个词照样有标签）。
    """
    return conn.execute(
        'SELECT COUNT(*) FROM (SELECT t.word_id FROM word_sense_tags t '
        "WHERE t.kind='register' GROUP BY t.word_id "
        'HAVING COUNT(DISTINCT t.def_index) < (SELECT json_array_length(w.definitions) '
        'FROM words w WHERE w.id = t.word_id))').fetchone()[0]


def _self_test_partial(conn):
    """内建自测：证明上面那条判据**不是空转**。

    造两个内存库：
      库甲：一行 2 条释义，只有第 0 条带标签  → 必须算 1 个「部分带标签」行
      库乙：一行 2 条释义，两条都带标签      → 必须算 0
    任何「恒返回常数」的实现都会在其中一个上翻车 —— 这才是自测的意义
    （铁律：守卫不许空转还判绿）。
    """
    words_ddl = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='words'").fetchone()[0]
    tags_ddl = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='word_sense_tags'").fetchone()[0]

    def build(defs, tagged):
        mem = sqlite3.connect(':memory:')
        mem.execute(words_ddl)
        mem.execute(tags_ddl)
        mem.execute('INSERT INTO words (id, word, source, definitions) VALUES (1,?,?,?)',
                    ('x', 'kaikki', json.dumps([{'pos': 'noun', 'text': t} for t in defs])))
        for i in tagged:
            mem.execute("INSERT INTO word_sense_tags (word_id, def_index, kind, tag, rank) "
                        "VALUES (1, ?, 'register', 'slang', 0)", (i,))
        return mem

    partial = build(['a', 'b'], [0])
    full = build(['a', 'b'], [0, 1])
    try:
        got_partial = _count_partial_tagged_rows(partial)
        got_full = _count_partial_tagged_rows(full)
    finally:
        partial.close()
        full.close()

    check(got_partial == 1, '内建自测：「只有部分释义带标签」应算 1，实际 %r' % got_partial)
    check(got_full == 0, '内建自测：「全部释义都带标签」应算 0，实际 %r' % got_full)


# ---------------------------------------------------------------------------
# §3 全库不变量（独立复算）
# ---------------------------------------------------------------------------
def sec_invariants(conn):
    says('§3 全库不变量（独立实现，不复用回填脚本的判据）')

    # ① kind 只有两种；两种都必须有
    kinds = dict(conn.execute(
        'SELECT kind, COUNT(*) FROM word_sense_tags GROUP BY kind').fetchall())
    check(set(kinds) == {'register', 'topic'}, 'kind 只有 register / topic 两种，实际 %s' % list(kinds))
    check(kinds.get('register', 0) > 100000, 'register 行太少：%d' % kinds.get('register', 0))
    check(kinds.get('topic', 0) > 100000, 'topic 行太少：%d' % kinds.get('topic', 0))
    print('  register %s 行 / topic %s 行'
          % (format(kinds.get('register', 0), ','), format(kinds.get('topic', 0), ',')))

    # ② 语域标签必须在收敛表里（反向：库里不许出现表外标签）
    seen = {r[0] for r in conn.execute(
        "SELECT DISTINCT tag FROM word_sense_tags WHERE kind='register'")}
    extra = seen - set(REGISTER_TAGS)
    check(not extra, '库里有收敛表外的语域标签：%s' % sorted(extra)[:8])
    check(len(seen) == 14, '14 个语域标签应全部出现过，实际 %d 个' % len(seen))

    # ③ def_index 不许越界（越界 = 下标错位，标签会挂到别人的释义上）
    bad = conn.execute(
        'SELECT COUNT(*) FROM word_sense_tags t JOIN words w ON w.id = t.word_id '
        'WHERE t.def_index < 0 OR t.def_index >= json_array_length(w.definitions)'
    ).fetchone()[0]
    check(bad == 0, '%d 行 def_index 越界' % bad)

    # ④ 只有 kaikki 行有标签（其余源的释义里没有义项序号可比）
    bad = conn.execute(
        "SELECT COUNT(*) FROM word_sense_tags t JOIN words w ON w.id = t.word_id "
        "WHERE w.source != 'kaikki'").fetchone()[0]
    check(bad == 0, '%d 行挂在了非 kaikki 源上' % bad)

    # ⑤ 主题的 rank：从 0 连续、且 rank=0 唯一
    bad_gap = conn.execute(
        'SELECT COUNT(*) FROM (SELECT word_id, def_index, COUNT(*) c, MAX(rank) m, MIN(rank) n '
        'FROM word_sense_tags WHERE kind=\'topic\' GROUP BY 1,2 '
        'HAVING n != 0 OR m != c-1)').fetchone()[0]
    check(bad_gap == 0, '%d 条释义的 topic rank 不连续（有空洞或没从 0 开始）' % bad_gap)
    bad_dup = conn.execute(
        'SELECT COUNT(*) FROM (SELECT word_id, def_index FROM word_sense_tags '
        "WHERE kind='topic' AND rank=0 GROUP BY 1,2 HAVING COUNT(*) > 1)").fetchone()[0]
    check(bad_dup == 0, '%d 条释义有多个 rank=0 的 topic' % bad_dup)

    # ⑥ 语域 rank 必须落在 REGISTER_ORDER 的合法区间
    bad_rk = conn.execute(
        "SELECT COUNT(*) FROM word_sense_tags WHERE kind='register' AND (rank < 0 OR rank >= ?)",
        (len(REGISTER_ORDER),)).fetchone()[0]
    check(bad_rk == 0, '%d 行语域 rank 越界' % bad_rk)

    # ⑦ 「义项级」不是空话：必须存在「同一行有的释义带标签、有的不带」
    n_partial = _count_partial_tagged_rows(conn)
    check(n_partial > 10000,
          '只有 %d 行是「部分义项带语域」—— 若接近 0，说明标签被按词平摊了' % n_partial)
    print('  「部分义项带语域」的 words 行：%s（义项级打标的直接证据）' % format(n_partial, ','))

    # ⑧ 收敛表里的主题至少命中一次（否则是抄错了名字）
    hit = {r[0] for r in conn.execute(
        "SELECT DISTINCT tag FROM word_sense_tags WHERE kind='topic'")}
    unused = sorted(set(TOPIC_LABELS) - hit)
    check(not unused, '收敛表里有 %d 个主题在数据里从未出现：%s' % (len(unused), unused[:8]))
    print('  主题词表：库内 %d 种 / 收敛表 %d 种（表外 %d 种只存库不展示）'
          % (len(hit), len(TOPIC_LABELS), len(hit - set(TOPIC_LABELS))))


# ---------------------------------------------------------------------------
# §4 真实词：义项级（正向 + 反向）
# ---------------------------------------------------------------------------
def sec_real_words(conn):
    says('§4 真实词：标签挂在**那一条**释义上')
    # bank 的 kaikki 名词行里，「Money; profit.」是俚语，「A branch office…」不是。
    # 这两条断言必须成对出现：只证「俚语挂上了」而不证「别的没被挂上」，
    # 就抓不到「整行共用一组标签」这个最可能的错误。
    rows = conn.execute(
        "SELECT w.id, w.definitions FROM words w WHERE w.word='bank' AND w.source='kaikki' "
        "AND w.pos_list LIKE '%noun%'").fetchall()
    check(len(rows) >= 1, '库里找不到 bank 的 kaikki 名词行')

    slang_idx, branch_idx = None, None
    for r in rows:
        defs = json.loads(r['definitions'])
        tags = {x['def_index'] for x in conn.execute(
            "SELECT def_index FROM word_sense_tags WHERE word_id=? AND kind='register' "
            "AND tag='slang'", (r['id'],))}
        for i, d in enumerate(defs):
            text = d.get('text') or ''
            if 'Money; profit' in text:
                slang_idx = (r['id'], i, i in tags)
            if 'A branch office of such an institution' in text:
                branch_idx = (r['id'], i, i in tags)

    check(slang_idx is not None, '没找到 bank 的「Money; profit.」释义')
    check(branch_idx is not None, '没找到 bank 的「A branch office…」释义')
    if slang_idx:
        check(slang_idx[2] is True,
              'bank 的「Money; profit.」（第 %d 条）应带俚语标签' % slang_idx[1])
    if branch_idx:
        check(branch_idx[2] is False,
              'bank 的「A branch office…」（第 %d 条）**不该**带俚语标签 —— '
              '带了就说明标签被按行平摊了' % branch_idx[1])
    if slang_idx and branch_idx:
        print('  bank 第 %d 条「Money; profit.」= 俚语；第 %d 条「A branch office…」不是'
              % (slang_idx[1], branch_idx[1]))

    # 主题：set 的某个义项带「数学」或更具体的领域
    tops = conn.execute(
        "SELECT w.word, t.def_index, t.tag, t.rank FROM word_sense_tags t "
        "JOIN words w ON w.id=t.word_id WHERE w.word IN ('set','bank') AND t.kind='topic' "
        "AND t.rank=0 LIMIT 5").fetchall()
    check(len(tops) >= 1, 'set / bank 一条 rank=0 的主题都没有')
    for t in tops[:3]:
        check(t['tag'] in TOPIC_LABELS or topic_label(t['tag']) is None,
              '主题标签命中了一个既不在表里、topic_label 又没返回 None 的值：%s' % t['tag'])
    if tops:
        print('  主题样例：%s 第 %d 条 → %s（rank 0 = 最具体）'
              % (tops[0]['word'], tops[0]['def_index'], tops[0]['tag']))


# ---------------------------------------------------------------------------
# §5 API 端到端
# ---------------------------------------------------------------------------
def sec_api(conn):
    says('§5 API：definition_tags / tag_stats')
    md = query_word_metadata(conn, 'bank')
    check(isinstance(md.get('definition_tags'), dict), 'definition_tags 不是字典')
    check(md['tag_stats'].get('available') is True,
          'tag_stats.available 应为 True（表在，只是这个词可能有/没有标签）')
    check(len(md['definition_tags']) > 0, 'bank 的 definition_tags 为空')
    check(md['tag_stats']['register_defs'] > 0, 'bank 的 register_defs 应 > 0')

    # 键必须是 merged.definitions 的下标字符串，且落在合法范围内
    n_defs = len(md['merged']['definitions'])
    bad_keys = [k for k in md['definition_tags']
                if not k.isdigit() or int(k) >= n_defs]
    check(not bad_keys, 'definition_tags 的键越界或不是数字：%s' % bad_keys[:5])

    # 标签结构
    first = md['definition_tags'][sorted(md['definition_tags'], key=int)[0]]
    if 'registers' in first:
        r = first['registers'][0]
        check(set(r) == {'code', 'label', 'group'}, '语域项字段应为 code/label/group，实际 %s' % list(r))
        check(r['label'] in [v[1] for v in REGISTER_TAGS.values()],
              'API 下发的 label 不在收敛表里：%s' % r['label'])

    # entries 上的语域汇总必须来自它自己的释义（不是整词的）
    ent_with = [e for e in md['entries'] if e.get('registers')]
    check(len(ent_with) > 0, 'bank 的 entries 里没有一条带 registers')
    owned = set()
    for e in ent_with:
        check(isinstance(e['registers'], list) and e['registers'],
              'entries[].registers 形状不对')
        owned.update(i for i in e['def_indices'])
    check(len(owned) <= n_defs, 'entries 的 def_indices 超出释义总数')

    # 隐藏数必须自洽（恒 0 的实现会在这里翻车）
    st = md['tag_stats']
    check(st['topics_hidden'] == st['topics_total'] - st['topics_shown'],
          'topics_hidden 与 total-shown 对不上：%s' % st)
    check(st['topics_total'] > 0, 'bank 应有主题总数')

    # API 标的必须是**同一批释义**。
    # ⚠️ 不能直接比下标：库里的 `def_index` 是「行内第几条」，API 的键是
    # 「merged.definitions 的下标」（跨行合并后）。两者本来就不同 ——
    # 所以按**释义文本**对账（这也是唯一与下标编码无关的口径）。
    db_texts = set()
    for w_id, di in conn.execute(
            "SELECT t.word_id, t.def_index FROM word_sense_tags t "
            "JOIN words w ON w.id=t.word_id WHERE w.word='bank' AND t.kind='register'"):
        defs = conn.execute('SELECT definitions FROM words WHERE id=?', (w_id,)).fetchone()
        db_texts.add(json.loads(defs[0])[di].get('text'))
    api_texts = {md['merged']['definitions'][int(k)].get('text')
                 for k, v in md['definition_tags'].items() if v.get('registers')}
    check(api_texts == db_texts,
          'API 标了俚语的释义与库里的不是同一批（API 多 %s / 少 %s）'
          % (sorted(api_texts - db_texts)[:3], sorted(db_texts - api_texts)[:3]))

    # 一个确定没有标签的词：必须「available=True 但空」，不能和「表缺失」混为一谈
    plain = query_word_metadata(conn, 'dictionary')
    check(plain['tag_stats'].get('available') is True, 'dictionary 的 available 应为 True')
    if plain['tag_stats']['register_defs'] == 0:
        check(plain['definition_tags'] == {}, '没有语域的词 definition_tags 应为空')
    print('  bank：%d 条释义 / %d 条带语域 / %d 条带主题 / 隐藏领域 %d'
          % (n_defs, md['tag_stats']['register_defs'], md['tag_stats']['topic_defs'],
             md['tag_stats']['topics_hidden']))


# ---------------------------------------------------------------------------
# §6 缺表时不许静默
# ---------------------------------------------------------------------------
def sec_missing_table(conn):
    says('§6 缺表降级：available 必须是 False，不能「看起来没有标签」')
    ddl = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='words'").fetchone()[0]
    mem = sqlite3.connect(':memory:')
    mem.row_factory = sqlite3.Row
    mem.execute(ddl)
    row = conn.execute("SELECT * FROM words WHERE word='bank' LIMIT 1").fetchone()
    cols = [r[1] for r in conn.execute('PRAGMA table_info(words)')]
    mem.execute('INSERT INTO words (%s) VALUES (%s)'
                % (','.join(cols), ','.join('?' * len(cols))), [row[c] for c in cols])

    md = query_word_metadata(mem, 'bank')
    check(md['tag_stats'].get('available') is False,
          '缺 word_sense_tags 表时 available 必须为 False（否则「没标签」和「没数据」分不清）')
    check(md['tag_stats']['topics_hidden'] == 0, '缺表时各计数应为 0')
    check(md['definition_tags'] == {}, '缺表时definition_tags 应为空')
    # 缺表**不许**影响释义本身
    check(len(md['merged']['definitions']) > 0, '缺表时释义不该受影响')
    mem.close()


# ---------------------------------------------------------------------------
# §7 前端与「唯一权威」契约
# ---------------------------------------------------------------------------
def sec_frontend():
    says('§7 前端契约 + 收敛表唯一性')

    def read(rel):
        with open(os.path.join(FRONT, rel), encoding='utf-8') as f:
            return f.read()

    html = read('index.html')
    check('defRegisters(def.index)' in html,
          '模板必须按 def.index 取语域（按词取会把整行都说成俚语）')
    check('defTopics(def.index)' in html, '模板必须按 def.index 取主题')
    check('defRegisters()' not in html, '模板里出现了不带下标的 defRegisters()')
    check('showTagSummary' in html, '汇总条没接进模板')
    check('topics_hidden' in html, '隐藏的领域标签没有报数（铁律 10）')

    js = read('js/sense-tag-module.js')
    # 前端不许自带标签映射表：出现收敛表里的中文标签就是抄了第二份
    leaked = [v[1] for v in REGISTER_TAGS.values() if ("'%s'" % v[1]) in js or ('"%s"' % v[1]) in js]
    check(not leaked, 'sense-tag-module.js 里出现了语域中文标签（应只从后端拿）：%s' % leaked)
    leaked_topic = [v for v in TOPIC_LABELS.values() if ("'%s'" % v) in js]
    check(not leaked_topic, 'sense-tag-module.js 里出现了主题中文标签：%s' % leaked_topic[:5])
    check('definition_tags' in js, '模块没读后端的 definition_tags')

    # app.js 是通过 `...senseTagModule` 展开进模板 return 的（与 vocabModule 等一致），
    # 所以判据是「模块确实 return 了这些名字」+「app.js 确实展开了它」。
    # 只查 app.js 里有没有 `x: x` 会漏掉展开式，也会误报。
    app = read('js/app.js')
    check('createSenseTagModule' in app, 'app.js 没有创建 sense-tag 模块')
    check('...senseTagModule' in app,
          'app.js 的 return {} 没有展开 senseTagModule（模板会白屏）')
    for name in ('definitionTags', 'tagStats', 'registerSummary', 'showTagSummary',
                 'tagMismatch', 'defRegisters', 'defTopics'):
        check(('%s: %s' % (name, name)) in js,
              'sense-tag-module.js 的 return {} 里缺 %s' % name)

    # 模板引用的每个名字都必须在「模块 return ∪ app.js 显式返回」里，一个都不许悬空
    import re
    used = set(re.findall(r'\b(defRegisters|defTopics|definitionTags|tagStats|'
                          r'registerSummary|showTagSummary|tagMismatch)\b', html))
    for name in sorted(used):
        check(('%s: %s' % (name, name)) in js or ('%s: %s' % (name, name)) in app,
              '模板用了 %s，但没有任何地方返回它（整站白屏）' % name)

    # 唯一权威：语域映射只许出现在 register_taxonomy.py
    offenders = []
    for sub in ('js', 'css'):
        d = os.path.join(FRONT, sub)
        for fn in os.listdir(d):
            if fn.endswith(('.js', '.css')):
                with open(os.path.join(d, fn), encoding='utf-8') as f:
                    body = f.read()
                if "'figuratively'" in body or '"figuratively"' in body:
                    offenders.append('frontend/%s/%s' % (sub, fn))
    # P2：语域收敛（`_finalize_def_tags` / `_sort_registers`）已搬到 query_graph.py，
    # 所以"收敛表之外不许再出现原始标签"这句话必须把新文件也算进去 ——
    # 少扫一个文件，等于给第二份映射表留了一个不会被发现的落点。
    for fn in ('pos_norm.py', 'web_api.py', 'query_graph.py'):
        with open(os.path.join(ROOT, 'web_service', fn), encoding='utf-8') as f:
            body = f.read()
        if 'figuratively' in body and fn != 'register_taxonomy.py':
            offenders.append('web_service/' + fn)
    check(not offenders, '原始语域标签在收敛表之外又出现了一份：%s' % offenders)


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    conn = connect()
    sec_taxonomy()
    has_table = sec_schema(conn)
    if has_table:
        _self_test_partial(conn)      # 先证明判据不是空转，再用它判真库
        sec_invariants(conn)
        sec_real_words(conn)
        sec_api(conn)
        sec_missing_table(conn)
    sec_frontend()
    conn.close()

    print('\n' + '=' * 74)
    if FAIL:
        print('失败 %d 项 / 断言 %d 条：' % (len(FAIL), PASS[0] + len(FAIL)))
        for f in FAIL:
            print('  ✗ %s' % f)
        return 1
    print('全部通过：%d 条断言' % PASS[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
