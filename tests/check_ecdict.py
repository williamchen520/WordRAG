#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ECDICT 补充库（V11.37）守卫

为什么要有这个守卫：
屈折表错了**不会报错**，只会给出一个看起来很像回事的错答案 ——
`go` 的过去式写成 `goed`、`pd` 这种复合类型码被当成一种独立的「屈折类型」、
`0:` / `1:` 这两类元数据被算成边（第一版文档算出的「196,391 条边」就是这么来的，
真值 81,177）。这些错法在界面上一个都不会红。

所以这里的断言必须**正反两面都有**：
  · 正向：`go` 的屈折里必须有 went / gone / going / goes（真英语事实）；
  · 反向：`go` 的屈折里绝不能有 `goed`；库里绝不能出现 `pd` / `s3` 这种复合码，
          也绝不能出现 `0` / `1` 这两个元数据码。

用法：
    ./venv_rag/Scripts/python.exe tests/check_ecdict.py     # 6 节

设计原则（与前几个守卫一致）：
- DDL 与 meta **从真库读**，不手抄数字。
- 全库不变量用**独立 SQL 复算**，不复用 `build_ecdict.read_csv()`。
- 屈折正确性用**外部英语知识**当判据（go→went 是事实，不是「构建脚本这么说」）。
- 判据本身也要自检（§4 的两个内存库）：放水成恒假的判据必须在这里被抓住。
"""
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import ecdict  # noqa: E402

DB = os.path.join(ROOT, 'data', 'ecdict.db')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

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
        return None
    return sqlite3.connect('file:%s?mode=ro' % DB, uri=True)


def cols(conn, table):
    return [r[1] for r in conn.execute('PRAGMA table_info(%s)' % table)]


# ---------------------------------------------------------------- §1 结构
def sec_schema(conn, meta):
    says('§1 库结构（DDL / meta / 索引）')
    check(cols(conn, 'entries') == [
        'word', 'phonetic', 'translation', 'definition',
        'bnc_rank', 'frq_rank', 'collins', 'oxford', 'tag',
    ], 'entries 列不符：%r' % (cols(conn, 'entries'),))
    check(cols(conn, 'inflections') == ['lemma', 'form', 'kind'],
          'inflections 列不符：%r' % (cols(conn, 'inflections'),))
    check(cols(conn, 'meta') == ['key', 'value'], 'meta 列不符')

    # 反向约束：列名必须表明「这是排名」，不是频次。叫 count / freq 就是第二次「单位冒充」。
    ent = cols(conn, 'entries')
    check('bnc_rank' in ent and 'frq_rank' in ent,
          '排名列必须叫 *_rank（与 word_freq.count 区分单位）')
    check(not any(c in ent for c in ('count', 'freq', 'frequency')),
          'entries 里出现了 count/freq 这类会与词频混淆的列名：%r' % (ent,))

    idx = [r[1] for r in conn.execute('PRAGMA index_list(inflections)')]
    check(any('form' in str(i) for i in idx), '缺少 form 上的索引（反查 went→go 会全表扫）')

    for k in ('rows', 'words', 'inflections', 'dangling', 'phonetic_raw',
              'source', 'source_license', 'source_sha256', 'source_size',
              'phonetic_scheme', 'built_at'):
        check(k in meta, 'meta 缺键 %s' % k)
    check(meta.get('source_license') == 'MIT', '许可应记为 MIT，实际 %r' % meta.get('source_license'))
    check(len(meta.get('source_sha256') or '') == 64, '源文件 sha256 长度应为 64')
    check(ecdict.PHONETIC_SCHEME and meta.get('phonetic_scheme') == ecdict.PHONETIC_SCHEME,
          'meta 里的音标体系说明与查询层常量不一致（两份真相）')

    # 主库必须一条没动：本库是独立小库，任何时候都不许往主库写
    if os.path.exists(MAIN_DB):
        mc = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
        try:
            names = [r[0] for r in mc.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")]
        finally:
            mc.close()
        check('entries' not in names and 'inflections' not in names,
              '主库里出现了 ECDICT 的表 —— 独立小库被塞进主库了')


# ---------------------------------------------------------------- §2 不变量
def bad_kinds(conn):
    """库里不在 `INFLECTION_KINDS` 里的 kind。**判据函数**，供 §4 自检复用。"""
    return [(k, n) for k, n in
            conn.execute('SELECT kind, COUNT(*) FROM inflections GROUP BY kind').fetchall()
            if k not in ecdict.INFLECTION_KINDS]


def bad_tag_codes(conn):
    """库里不在 `EXAM_TAGS` 里的标签码。**判据函数**，供 §4 自检复用。"""
    cnt = Counter()
    for (t,) in conn.execute("SELECT tag FROM entries WHERE tag IS NOT NULL AND tag != ''"):
        for code in t.split():
            if code not in ecdict.EXAM_TAGS:
                cnt[code] += 1
    return cnt


def dangling_count(conn):
    """原形指针指向不存在条目的**不同 lemma 数**（独立 SQL，不复用构建脚本）。"""
    return conn.execute(
        'SELECT COUNT(*) FROM (SELECT DISTINCT lemma FROM inflections '
        'WHERE lemma NOT IN (SELECT word FROM entries))').fetchone()[0]


def sec_invariants(conn, meta):
    says('§2 全库不变量（独立 SQL 复算，不复用构建脚本）')
    n_e = conn.execute('SELECT COUNT(*) FROM entries').fetchone()[0]
    n_i = conn.execute('SELECT COUNT(*) FROM inflections').fetchone()[0]

    check(n_e == int(meta['rows']), 'entries 行数(%s) ≠ meta.rows(%s)' % (n_e, meta['rows']))
    check(n_i == int(meta['inflections']),
          'inflections 行数(%s) ≠ meta.inflections(%s)' % (n_i, meta['inflections']))
    check(n_e == 770611, 'entries 应为 770,611 行（ECDICT 导出全量），实际 %s' % format(n_e, ','))
    check(n_i > 70000, 'inflections 应 >7 万条（实测 81,177），实际 %s' % format(n_i, ','))

    # 词形：全小写、无空白、非空
    bad = conn.execute("SELECT COUNT(*) FROM entries WHERE word = '' OR word != TRIM(word)").fetchone()[0]
    check(bad == 0, '有 %d 条空词形或首尾带空白的词形' % bad)
    up = conn.execute('SELECT COUNT(*) FROM entries WHERE word != lower(word)').fetchone()[0]
    check(up == 0, '有 %d 条词形没转小写（查 Go 会取不到 go）' % up)

    # 屈折：lemma / form / kind 都非空
    bad2 = conn.execute(
        "SELECT COUNT(*) FROM inflections WHERE lemma = '' OR form = '' OR kind = ''"
    ).fetchone()[0]
    check(bad2 == 0, '有 %d 条边的 lemma/form/kind 为空' % bad2)

    # 元数据码绝不能入库（0=原形指针、1=类型标记，都不是屈折类型）
    meta_codes = [k for k in ('0', '1') if conn.execute(
        'SELECT 1 FROM inflections WHERE kind = ? LIMIT 1', (k,)).fetchone()]
    check(not meta_codes, '元数据码 %r 被当成屈折类型入库了' % (meta_codes,))

    # 复合码绝不能入库（`pd` / `s3` / `s3d` 必须拆成单类型）
    combo = [k for k in ('pd', 'dp', 's3', '3s', 's3d', 'ip') if conn.execute(
        'SELECT 1 FROM inflections WHERE kind = ? LIMIT 1', (k,)).fetchone()]
    check(not combo, '复合类型码 %r 没拆开就入库了（会与原形侧的 d:/p: 边对不上）' % (combo,))

    bk = bad_kinds(conn)
    check(not bk, '库里出现了表外的屈折类型：%r' % (bk,))

    # 排名：必须落在整数区间内（ECDICT 截断在 5 万）
    for col, cap in (('bnc_rank', 50000), ('frq_rank', 50000)):
        mn, mx = conn.execute(
            'SELECT MIN(%s), MAX(%s) FROM entries WHERE %s IS NOT NULL' % (col, col, col)).fetchone()
        check(mn is not None and mn >= 1, '%s 最小值应 ≥1，实际 %r' % (col, mn))
        check(mx is not None and mx <= cap, '%s 最大值应 ≤%d（源数据截断在此），实际 %r'
              % (col, cap, mx))

    # collins 1..5 星、oxford 只有 1
    cvals = [r[0] for r in conn.execute(
        'SELECT DISTINCT collins FROM entries WHERE collins IS NOT NULL')]
    check(all(1 <= v <= 5 for v in cvals), 'collins 出现 1..5 之外的值：%r' % (cvals,))
    ovals = [r[0] for r in conn.execute(
        'SELECT DISTINCT oxford FROM entries WHERE oxford IS NOT NULL')]
    check(all(v == 1 for v in ovals), 'oxford 只应是 1 或 NULL，实际 %r' % (ovals,))

    # 音标：清洗生效（首尾不许残留引号/方括号），但**前导 ' 是重音符号，必须保留**
    wrapped = conn.execute(
        'SELECT COUNT(*) FROM entries WHERE phonetic LIKE \'"%\' OR phonetic LIKE \'%"\' '
        'OR phonetic LIKE \'[%\' OR phonetic LIKE \'%]\'').fetchone()[0]
    check(wrapped == 0, '有 %d 条音标首尾残留引号/方括号（清洗没生效）' % wrapped)
    accent = conn.execute(
        "SELECT COUNT(*) FROM entries WHERE phonetic LIKE '''%'").fetchone()[0]
    check(accent > 50000,
          "前导 ' 是重音符号，应大量保留（实测 6 万+），实际只有 %s 条 —— 是不是被当脏数据清了？"
          % format(accent, ','))

    # 音标原始串：meta 里的数必须等于从库里重算的数
    raw = sum(1 for (p,) in conn.execute(
        "SELECT phonetic FROM entries WHERE phonetic IS NOT NULL AND phonetic != ''")
        if ecdict.is_raw_phonetic(p))
    check(raw == int(meta['phonetic_raw']),
          'meta.phonetic_raw(%s) ≠ 从库里重算(%s)' % (meta['phonetic_raw'], raw))
    check(raw < 100, '音标原始串应极少（实测 23 条），实际 %d —— 判据可能放水了' % raw)

    # dangling：指针指向不存在的条目 —— **保留但报数**，不许静默丢
    dan = dangling_count(conn)
    check(dan == int(meta['dangling']),
          'meta.dangling(%s) ≠ 独立复算(%s)' % (meta['dangling'], dan))
    check(dan > 0, 'dangling 应为正数（ECDICT 里确有 %s 条指向古语条目）' % meta['dangling'])

    # 标签码必须都在表里（表外的要报数，这里断言为 0）
    bt = bad_tag_codes(conn)
    check(not bt, '出现了表外的考试标签码：%r' % (dict(bt),))
    print('  entries %s 行 / inflections %s 条边 / dangling %s / 音标原始串 %s'
          % (format(n_e, ','), format(n_i, ','), dan, raw))


# ---------------------------------------------------------------- §3 真英语事实
# 这些是**外部知识**，不是「构建脚本这么说」。表里每条都是不容争辩的英语事实。
FACTS_LEMMA = {
    'go': {(('went'), 'p'), (('gone'), 'd'), (('going'), 'i'), (('goes'), '3')},
    'child': {(('children'), 's')},
    'good': {(('better'), 'r'), (('best'), 't')},
    'happy': {(('happier'), 'r'), (('happiest'), 't')},
    'dictionary': {(('dictionaries'), 's')},
    'take': {(('took'), 'p'), (('taken'), 'd'), (('taking'), 'i'), (('takes'), '3')},
    'run': {(('ran'), 'p'), (('running'), 'i')},
    'mouse': {(('mice'), 's')},
}
FACTS_FORM = {
    'went': ('go', 'p'),
    'children': ('child', 's'),
    'better': ('good', 'r'),
    'mice': ('mouse', 's'),
    'took': ('take', 'p'),
}
# 反向：这些**错答案**绝不能出现
NEVER = {
    'go': {('goed', 'p'), ('goed', 'd'), ('goes', 'p')},
    'child': {('childs', 's'), ('childes', 's')},
    'good': {('gooder', 'r'), ('goodest', 't')},
}


def sec_facts():
    says('§3 已知英语事实（外部知识当判据，不靠构建脚本自证）')
    for w, want in FACTS_LEMMA.items():
        r = ecdict.get_reference(w)
        got = {(x['form'], x['kind']) for x in r['infl']['as_lemma']}
        missing = want - got
        check(not missing, '%s 的屈折缺 %r（实际 %r）' % (w, missing, sorted(got)))
        for form, kind in want:
            item = [x for x in r['infl']['as_lemma'] if x['form'] == form and x['kind'] == kind]
            check(item and item[0]['label'],
                  '%s→%s 的屈折类型 %r 没有中文标签' % (w, form, kind))

    for w, (lemma, kind) in FACTS_FORM.items():
        r = ecdict.get_reference(w)
        got = {(x['lemma'], x['kind']) for x in r['infl']['as_form']}
        check((lemma, kind) in got,
              '%s 反查不到「%s 的%s」（实际 %r）' % (w, lemma, kind, sorted(got)))
        check(r['found'] is True, '%s 应该查得到' % w)

    for w, bads in NEVER.items():
        got = {(x['form'], x['kind']) for x in ecdict.get_reference(w)['infl']['as_lemma']}
        hit = bads & got
        check(not hit, '%s 的屈折里出现了错答案 %r' % (w, hit))

    # `cut` 三种形式同形：过去式与过去分词**都**等于原形，两条边都要在
    cut = {(x['form'], x['kind']) for x in ecdict.get_reference('cut')['infl']['as_lemma']}
    check(('cut', 'p') in cut and ('cut', 'd') in cut,
          'cut 的过去式/过去分词都等于原形，两条边都应有，实际 %r' % sorted(cut))
    check(('cutting', 'i') in cut and ('cuts', '3') in cut, 'cut 缺现在分词或三单')

    # 音标不许冒充 IPA：体系说明必须随结果下发，且不是空串
    r = ecdict.get_reference('dictionary')
    check(r['phonetic'] != '', 'dictionary 应有音标')
    check(r['phonetic_scheme'] == ecdict.PHONETIC_SCHEME,
          '音标体系说明没随结果下发（前端会把它当 IPA 显示）')
    check('IPA' in r['phonetic_scheme'] or '音标' in r['phonetic_scheme'],
          '音标体系说明没提到体系名称：%r' % r['phonetic_scheme'])
    check(r['phonetic_raw'] is False, 'dictionary 的音标不该被判成原始串')

    # 中文释义：词要能取到，而且是多义项（不是把一整行塞进一个元素）
    check(len(r['translation']) >= 1, 'dictionary 应有中文释义')
    check(any('字典' in t or '词典' in t for t in r['translation']),
          'dictionary 的中文里应有「字典/词典」，实际 %r' % (r['translation'][:2],))

    # 标签映射：label 由后端下发，且与表一致
    tags = ecdict.get_reference('go')['tags']
    check(tags, 'go 应有考试标签')
    for t in tags:
        check(t['label'] == ecdict.EXAM_TAGS.get(t['code']),
              '标签 %r 的 label 与表不一致' % t['code'])


# ---------------------------------------------------------------- §4 反向约束
def _mem_db(kind_rows, tag_rows):
    conn = sqlite3.connect(':memory:')
    conn.executescript(
        'CREATE TABLE entries (word TEXT PRIMARY KEY, phonetic TEXT, translation TEXT,'
        ' definition TEXT, bnc_rank INTEGER, frq_rank INTEGER, collins INTEGER,'
        ' oxford INTEGER, tag TEXT);'
        'CREATE TABLE inflections (lemma TEXT, form TEXT, kind TEXT);')
    conn.executemany('INSERT INTO inflections VALUES (?,?,?)', kind_rows)
    conn.executemany('INSERT INTO entries (word, tag) VALUES (?,?)', tag_rows)
    return conn


def sec_reverse(conn):
    says('§4 反向约束 + 判据自检（证明判据不是恒真/恒假）')

    # 4.1 分类表本身：数量与内容都不能随便改
    check(len(ecdict.INFLECTION_KINDS) == 8,
          '屈折类型应恰好 8 种（p/d/i/3/s/f/r/t），实际 %d：%r'
          % (len(ecdict.INFLECTION_KINDS), sorted(ecdict.INFLECTION_KINDS)))
    check('f' in ecdict.INFLECTION_KINDS,
          "`f`（不规则复数，如 DJs / courts-martial）必须在表里 —— 调研文档第一版漏了它")
    check(len(ecdict.EXAM_TAGS) == 8,
          '考试标签应恰好 8 种，实际 %d：%r' % (len(ecdict.EXAM_TAGS), sorted(ecdict.EXAM_TAGS)))
    for code in ('zk', 'gk', 'cet4', 'cet6', 'ky', 'toefl', 'ielts', 'gre'):
        check(code in ecdict.EXAM_TAGS, '考试标签缺 %s' % code)
    # 表里的每个值都要有中文（空 label 会让界面露出英文 code）
    for code, label in ecdict.INFLECTION_KINDS.items():
        check(bool(label) and not re.search(r'[a-z]{3}', label),
              '屈折类型 %r 的中文标签不像中文：%r' % (code, label))
    for code, label in ecdict.EXAM_TAGS.items():
        check(bool(label) and not re.search(r'[a-z]{3}', label),
              '考试标签 %r 的中文标签不像中文：%r' % (code, label))

    # 4.2 判据自检：库干净 → 判据必须说「干净」
    clean = _mem_db([('go', 'went', 'p'), ('child', 'children', 's')],
                    [('go', 'gk cet4')])
    check(bad_kinds(clean) == [], '干净库被判出坏类型（判据误报）')
    check(not bad_tag_codes(clean), '干净库被判出坏标签（判据误报）')
    clean.close()

    # 4.3 判据自检：塞一条复合码 → 判据必须抓住（放水成恒假就会在这里红）
    dirty = _mem_db([('go', 'went', 'pd')], [('go', 'gk toefl99')])
    got = bad_kinds(dirty)
    check(('pd', 1) in got, '复合码 pd 没被 bad_kinds 抓住（判据恒假）：%r' % (got,))
    got2 = bad_tag_codes(dirty)
    check('toefl99' in got2, '未知标签码没被 bad_tag_codes 抓住：%r' % (dict(got2),))
    dirty.close()

    # 4.4 真实库：类型分布要与实测一致（改了就要能看出来）
    dist = dict(conn.execute(
        'SELECT kind, COUNT(*) FROM inflections GROUP BY kind').fetchall())
    check(dist.get('s', 0) > 30000, '复数边应最多（实测 34,399），实际 %r' % dist.get('s'))
    check(dist.get('f', 0) == 5, "不规则复数 f 实测恰好 5 条（DJs/frescos/...），实际 %r" % dist.get('f'))
    check(set(dist) == set(ecdict.INFLECTION_KINDS),
          '库里的类型集合与表不一致：库 %r / 表 %r'
          % (sorted(dist), sorted(ecdict.INFLECTION_KINDS)))


# ---------------------------------------------------------------- §5 API
def sec_api():
    says('§5 API 端到端（Flask 测试客户端，真走路由）')
    from web_api import app as flask_app
    client = flask_app.test_client()

    r = client.get('/api/word/go/reference')
    check(r.status_code == 200, '接口状态码 %s' % r.status_code)
    d = r.get_json()
    for k in ('word', 'available', 'found', 'reason', 'phonetic', 'phonetic_scheme',
              'phonetic_raw', 'translation', 'definition', 'ranks', 'collins',
              'oxford', 'tags', 'infl', 'stats'):
        check(k in d, '响应缺字段 %s' % k)
    check(d['found'] is True and d['available'] is True, 'go 应 found 且 available')
    check(len(d['infl']['as_lemma']) == 4, 'go 应有 4 条屈折，实际 %d' % len(d['infl']['as_lemma']))
    check(d['stats']['rows'] == 770611, 'stats.rows 应为 770,611')
    check(d['stats']['inflections'] > 70000, 'stats.inflections 应 >7 万')
    check(d['stats']['dangling'] > 0, 'stats.dangling 应 >0（要如实报数）')

    # 反查：查变形词时，as_form 必须把用户送回原形
    d2 = client.get('/api/word/went/reference').get_json()
    check(d2['found'] is True, 'went 应 found')
    check((d2['infl']['as_form'] or [{}])[0].get('lemma') == 'go',
          'went 的 as_form 第一条应是 go，实际 %r' % (d2['infl']['as_form'],))
    check(d2['infl']['as_lemma'] == [], 'went 自己不该有「它的变形」')

    # 只有屈折、没有条目的词：reason 要单独标出来，不能混成「没有数据」
    d3 = client.get('/api/word/abacuse/reference').get_json()
    check(d3['found'] is True, 'abacuse 只有屈折，也应 found')
    check(d3['reason'] == 'inflection-only',
          'abacuse 的 reason 应为 inflection-only，实际 %r' % d3['reason'])
    check(d3['translation'] == [] and d3['phonetic'] == '',
          'abacuse 没有正文条目，中文与音标都应是空')

    # 词形归一：大小写不敏感
    d4 = client.get('/api/word/GO/reference').get_json()
    check(d4['word'] == 'go' and d4['found'] is True, 'GO 应等价于 go')

    # 查不到：明确 no-entry（不是 db-missing、也不是 db-broken）
    d5 = client.get('/api/word/zzzznotaword/reference').get_json()
    check(d5['found'] is False, '不存在的词应 found=false')
    check(d5['reason'] == 'no-entry', 'reason 应为 no-entry，实际 %r' % d5['reason'])
    check(d5['available'] is True, '库在的时候 available 应是 true（不是「库没建」）')

    # 音标原始串：被判成 raw 但要照原样返回，不许清洗
    d6 = client.get('/api/word/classis/reference').get_json()
    check(d6.get('phonetic_raw') is True,
          'classis 的音标是原始串（%r），应标 raw=True' % d6.get('phonetic'))
    check('/' in (d6.get('phonetic') or ''), '原始串应原样返回（含 /）')

    # 缺库降级：available=false，且不抛 500
    ecdict.set_ecdict_db('/nonexistent/ecdict.db')
    r7 = client.get('/api/word/go/reference')
    d7 = r7.get_json()
    check(r7.status_code == 200, '缺库时不该 500，实际 %s' % r7.status_code)
    check(d7['available'] is False, '缺库时 available 应为 false')
    check(d7['reason'] == 'db-missing', '缺库时 reason 应为 db-missing，实际 %r' % d7['reason'])
    check(d7['infl'] == {'as_lemma': [], 'as_form': []},
          '缺库时屈折应是空列表（模板要能直接渲染）')
    ecdict.set_ecdict_db(DB)

    # 恢复后必须又能取到（证明上一步只是临时改路径）
    d8 = client.get('/api/word/go/reference').get_json()
    check(d8['found'] is True, '恢复路径后应重新取到数据')


# ---------------------------------------------------------------- §6 前端契约
def _code_only(src):
    """去掉注释再查（注释里写「过去式」「ASCII」是说明，不是第二份映射表）。"""
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    return re.sub(r'//[^\n]*', '', src)


def sec_frontend():
    says('§6 前端契约（脚本顺序 / refs / 不存第二份表）')
    idx = open(os.path.join(FRONT, 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(FRONT, 'js', 'app.js'), encoding='utf-8').read()
    mod = open(os.path.join(FRONT, 'js', 'ecdict-module.js'), encoding='utf-8').read()

    i_mod = idx.find('js/ecdict-module.js')
    i_app = idx.find('js/app.js')
    i_col = idx.find('js/collocation-module.js')
    check(i_mod > 0, 'index.html 没有引入 ecdict-module.js')
    check(i_mod < i_app, 'ecdict-module.js 必须排在 app.js 之前（否则 createEcdictModule 不存在）')
    check(i_mod > i_col, '应排在 collocation-module.js 之后（顺序 = 依赖顺序，diff 只落末尾）')

    lookup = open(os.path.join(FRONT, 'js', 'use-lookup-session.js'), encoding='utf-8').read()
    for name in ('ecdict', 'ecdictLoading', 'ecdictError', 'ecdictWord'):
        check(re.search(r'var %s = Vue\.ref\(' % name, lookup),
              'use-lookup-session.js 没定义 ref %s' % name)
        check(len(re.findall(r'\b%s: %s,' % (name, name), app)) >= 2,
              'app.js 里 %s 没有同时进 ctx 和 return（应各一处）' % name)
    check(re.search(r'window\.createEcdictModule\(ctx\)', app),
          'app.js 没调用 createEcdictModule')
    check('...ecdictModule' in app, 'app.js 没展开 ecdictModule 的返回值')
    check('ctx.loadEcdict(word)' in app, 'app.js 没在取词成功后调用 loadEcdict')
    check('ctx.resetEcdict()' in app, 'app.js 没在切词时重置 ECDICT 状态')

    code = _code_only(mod)
    # 铁律 12：前端不许自己存映射表 —— 标签中文与屈折中文都只能来自后端
    for word in ('过去式', '过去分词', '现在分词', '第三人称', '复数', '比较级', '最高级',
                 '中考', '高考', '四级', '六级', '考研', '托福', '雅思'):
        check(word not in code, 'ecdict-module.js 里出现了标签中文 %r（应全部由后端下发）' % word)
    for code_ in ('cet4', 'cet6', 'toefl', 'ielts', 'gre', 'zk', 'gk'):
        check("'%s'" % code_ not in code, 'ecdict-module.js 里出现了标签码 %r（第二份映射表）' % code_)
    # 阈值/枚举也不能在前端另写
    check('INFLECTION_KINDS' not in code, 'ecdict-module.js 里出现了后端常量名（说明抄了一份）')

    # 三个空状态的文案必须分开（模板里各有分支）
    for want in ("'db-missing'", "'no-entry'", "'inflection-only'"):
        check(want in code, 'ecdict-module.js 缺空状态 %s' % want)
    for want in ('ecdictEmptyReason === \'db-missing\'',
                 'ecdictEmptyReason === \'no-entry\'',
                 'ecdictEmptyReason === \'inflection-only\''):
        check(want in idx, 'index.html 缺空状态分支 %s' % want)

    # 音标必须与主库那份分开显示（不许并成一个字段）
    check('ecdict-phonetic' in idx, 'index.html 缺 ECDICT 音标块')
    check('ecdictPhoneticScheme' in idx, 'index.html 没显示音标体系说明（会被当成 IPA）')
    check('ecdictInflectedFrom' in idx, 'index.html 缺「这是某词的某形式」提示条')

    # 排名文案必须带 `#`，否则 3332 会被读成「出现 3332 次」（单位冒充）
    check("'#' +" in code or '"#" +' in code,
          'ecdictRankText 没给排名加 `#` 前缀（会被当成出现次数）')

    # 模板里用到的名字都必须在**模块的返回值**里（不是逐字出现在 app.js：
    # 它们是经 `...ecdictModule` 展开进去的，逐字查 app.js 会误报 —— 第一版就是这么错的）。
    ret = mod[mod.find('    return {'):]
    for name in ('ecdictHasContent', 'ecdictAsLemma', 'ecdictRankText', 'ecdictStats',
                 'ecdictCollins', 'ecdictOxford', 'ecdictRawPhonetic',
                 'ecdictPhoneticScheme', 'ecdictInflectedFrom'):
        check(re.search(r'\b%s: %s' % (name, name), ret),
              'ecdict-module.js 的返回值里缺 %s（模板用到了但没有）' % name)
        check(re.search(r'\b%s\b' % name, idx), 'index.html 没用上 %s' % name)


def main():
    print('ECDICT 补充库守卫（V11.37）')
    conn = connect()
    # 库不在 = 这条守卫**在本机跑不了**，不是守卫失败（跟 check_warmup 缺 requests 一样）。
    # 以前这里先 `check(conn is not None, ...)` 再 `return 1`：失败清单要等到函数末尾
    # 才打印，于是退出的那一刻只有「rc=1」，**一条理由都看不到** —— 看日志的人只能猜
    # 是库缺了还是断言真红了。缺依赖用 2 表示，与「跑了并且红了」的 1 分开。
    if conn is None:
        print('\n[SKIP] 库不存在：%s' % DB)
        print('       先跑 data_processing/build_ecdict.py --apply 再造库。')
        print('       返回 2 = 本机跑不了（既不是 PASS，也不是 FAIL）。')
        return 2
    meta = ecdict.read_meta(conn)
    try:
        sec_schema(conn, meta)
        sec_invariants(conn, meta)
        sec_facts()
        sec_reverse(conn)
        sec_api()
        sec_frontend()
    finally:
        conn.close()

    says('结果')
    print('通过 %d 条断言' % PASS[0])
    if FAIL:
        print('失败 %d 条：' % len(FAIL))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('✓ 全部通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
