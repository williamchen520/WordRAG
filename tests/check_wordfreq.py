#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""当代词频库 / 词族排序（V11.39）守卫

为什么要有这个守卫：**词频错了不会报错，只会把顺序排得看起来很合理**。
  · 把 `zipf_frequency()` 直接当「这个词的值」→ 带连字符/撇号的词会被**分词后**取值：
    实测 `zipf_frequency('e-mail') = 4.61`、`well-known = 5.3`，而这两个词**都不在词表里**；
  · 把「查不到」当 0 存进库 → 下一个读它的人会以为「极罕见」，
    而词表里最低的 zipf 是 **1.01**，一条 0 都没有 —— 0 只表示「没有这个词」；
  · 把 Zipf 塞进 1961 年 Brown 的 `count` → 两种单位混成一个「词频」，
    正是 `docs/EXTERNAL_DATA_SOURCES.md` §6 第 2 条明令禁止的；
  · 档位阈值前后端各写一份 → 改一处忘另一处，界面说「常见」而排序按「罕见」在走。

所以断言**正反两面都要有**：
  正向：`the` 必须 7.73、必须是全库最大、档位必须是「极常见」；
        `internet` / `smartphone` 必须在库（1961 年的 Brown 里不会有这些词）；
  反向：`zzznotaword` 必须 `not-found` 且 **zipf is None**（不能是 0）；
        `e-mail` / `well-known` 在库外 —— 证明我们没有用「分词后的值」把它们塞进来；
        `word_family.db` 里**不许**出现 zipf 列（一个概念一套存储）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_wordfreq.py     # 6 节

设计原则（与前几个守卫一致）：
- DDL 与 meta **从真库读**，不手抄数字；
- 全库不变量用**独立 SQL/Python 复算**，不复用 `build_wordfreq.band_of()`；
- 判据用**外部英语事实**当锚（`the` 比 `abacus` 常用是事实，不是「脚本这么说」）；
- 判据本身也要自检（§4）：放水成恒真的判据必须在这里被抓住；
- API 的 zipf 值与排序必须能被**独立复算**（守卫自己 sqlite3 查库），
  不许调 `zipf.get_words()` —— 否则被测代码改坏时两边一起变，等于拿它自证。
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import zipf  # noqa: E402

DB = os.path.join(ROOT, 'data', 'wordfreq.db')
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')

WORD_RE = re.compile(r'[a-z]+')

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


def connect(path=None):
    p = path or DB
    if not os.path.exists(p):
        return None
    return sqlite3.connect('file:%s?mode=ro' % p.replace('\\', '/'), uri=True)


def meta_of(conn):
    return {k: v for k, v in conn.execute('SELECT key, value FROM meta')}


def _edges(meta):
    return [float(x) for x in meta['band_edges'].split(',')]


def _labels(meta):
    out = []
    for item in meta['band_labels'].split(','):
        code, label = item.split(':', 1)
        out.append((code, label))
    return out


def band_by_meta(zipf_val, meta):
    """**独立复算**档位：只用 meta 里的字符串，不复用 `zipf.band_of()`。"""
    for edge, (code, _label) in zip(_edges(meta), _labels(meta)):
        if zipf_val >= edge:
            return code
    return _labels(meta)[-1][0]


# ---------------------------------------------------------------- §1

def sec_schema(conn):
    says('§1 表结构与 meta')
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    check(tables == {'word_zipf', 'meta'}, '表集合应是 {word_zipf, meta}，实际 %r' % tables)

    cols = [(r[1], r[2], r[3]) for r in conn.execute('PRAGMA table_info(word_zipf)')]
    check([c[0] for c in cols] == ['word', 'zipf', 'band'], 'word_zipf 列名/顺序不对：%r' % cols)
    check(cols[0][1] == 'TEXT' and cols[1][1] == 'REAL' and cols[2][1] == 'TEXT',
          '列类型不对：%r' % cols)
    check(cols[0][2] == 1, 'word 必须是主键（否则同词多行会静默重复）')
    # WITHOUT ROWID：词表是纯 KV，带 rowid 等于多存一份隐式索引
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name='word_zipf'").fetchone()[0]
    check('WITHOUT ROWID' in sql.upper(), 'word_zipf 应是 WITHOUT ROWID')
    check('PRIMARY KEY' in sql.upper(), 'word_zipf 缺主键定义')

    meta = meta_of(conn)
    need = ['source', 'package_version', 'license_data', 'license_code', 'list_total',
            'kept', 'dropped_union', 'dropped_has_digit', 'dropped_has_apostrophe',
            'dropped_has_dot', 'dropped_non_ascii', 'dropped_ascii_other', 'zipf_zero',
            'zipf_min', 'zipf_max', 'distinct_zipf', 'band_edges', 'band_labels',
            'band_counts', 'unit_note', 'built']
    for k in need:
        check(k in meta, 'meta 缺键 %s（门槛/口径只许有一份，缺了就只能靠猜）' % k)
    check(len(meta) == len(need), 'meta 键数 %d，预期 %d（多出来的键要么补进守卫，要么是脏数据）'
          % (len(meta), len(need)))
    check('CC BY-SA' in (meta.get('license_data') or ''), '数据许可必须写明 CC BY-SA')
    check('Apache' in (meta.get('license_code') or ''), '代码许可必须写明 Apache-2.0')
    check((meta.get('package_version') or '') == '3.1.1',
          '版本号应记录建库时的 3.1.1，实际 %r' % meta.get('package_version'))
    check('zipf' in (meta.get('unit_note') or '').lower(), 'unit_note 必须说明 zipf 不是频次')

    # 行数与 meta 对账：入册数必须等于真实行数
    n = conn.execute('SELECT COUNT(*) FROM word_zipf').fetchone()[0]
    check(n == int(meta['kept']), 'meta.kept=%s 与真实行数 %d 不一致' % (meta['kept'], n))
    # 词表总数 = 入册 + 丢弃并集（**不是各类相加**：类别互有重叠）
    check(int(meta['list_total']) == int(meta['kept']) + int(meta['dropped_union']),
          'list_total 必须 = kept + dropped_union：%s vs %s + %s'
          % (meta['list_total'], meta['kept'], meta['dropped_union']))
    # 反向：各类相加**必然**大于并集 —— 如果有人把它们加起来了，这里会红
    cats = sum(int(meta[k]) for k in ('dropped_has_digit', 'dropped_has_apostrophe',
                                      'dropped_has_dot', 'dropped_non_ascii',
                                      'dropped_ascii_other'))
    check(cats > int(meta['dropped_union']),
          '丢弃类别是**互不排斥**的：相加(%d) 必须大于并集(%s)。相等说明分类被写成了互斥链，'
          '会漏数（V11.38 的 term 分类踩过这个坑）' % (cats, meta['dropped_union']))

    # 外部数据不许进主库、也不许并进词族库（一个概念一套存储）
    if os.path.exists(MAIN_DB):
        c2 = connect(MAIN_DB)
        try:
            main_tables = {r[0] for r in c2.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            check('word_zipf' not in main_tables, '主库 vocabulary.db 不许出现 word_zipf 表')
        finally:
            c2.close()
    if os.path.exists(FAMILY_DB):
        c3 = connect(FAMILY_DB)
        try:
            fcols = [r[1] for r in c3.execute('PRAGMA table_info(word_freq)')]
            check('zipf' not in fcols,
                  'word_family.db 的 word_freq 表不许加 zipf 列（两套单位不许并表）：%r' % fcols)

            # ---- V11.43：词频语料必须是 Brown+OANC，退回「只有 Brown」必须被抓 ----
            # 这是最安静的一种失败：语料缩回 1/10，词族顺序**看起来仍然合理**
            # （Zipf 还是第一信号，语料频次只是次级判据），只有数字会变小。
            n_freq = c3.execute('SELECT COUNT(*) FROM word_freq').fetchone()[0]
            check(n_freq > 60000,
                  'word_freq 只有 %d 个词 —— 词频语料可能被退回「只有 Brown」（21,569）'
                  % n_freq)
            the = c3.execute('SELECT freq FROM word_freq WHERE word = ?',
                             ('the',)).fetchone()
            check(the is not None and the[0] > 500000,
                  '`the` 的语料频次 %r 太小 —— Brown+OANC 是 674,914，只扫 Brown 是 62,713'
                  % (the and the[0]))
            # 反向：**口径换了不许改变存储形状** —— 单字母与 1 次的词依然不入库
            badf = c3.execute(
                'SELECT COUNT(*) FROM word_freq WHERE LENGTH(word) < 2 OR freq < 2'
            ).fetchone()[0]
            check(badf == 0, 'word_freq 里有 %d 行不该入库的词（长度 < 2 或只出现 1 次）'
                  % badf)
            # 两条信号不许混：Zipf 是 0–8 的对数值，灌进来的话最大值不会超过 8
            mx = c3.execute('SELECT MAX(freq) FROM word_freq').fetchone()[0]
            check(mx > 100000,
                  'word_freq 的最大频次只有 %r —— 像是把 Zipf 值（0–8）灌进来了' % mx)
        finally:
            c3.close()


# ---------------------------------------------------------------- §2

def bad_rows(conn):
    """**判据函数**（供 §4 自检用）：返回所有违反不变量的行。

    每一条都对应一个真实的错法：
      `non_word`  词形不是纯小写字母 → 说明过滤顺序错了（先取值后过滤 → 分词假值）
      `zero`      zipf <= 0        → 把「查不到」当 0 存了
      `range`     zipf > 8         → 单位错了（次数/概率冒充 Zipf）
      `bad_band`  档位与 meta 阈值算出来的不一致 → 阈值两份实现
    """
    meta = meta_of(conn)
    out = []
    for w, z, b in conn.execute('SELECT word, zipf, band FROM word_zipf'):
        if not WORD_RE.fullmatch(w or ''):
            out.append(('non_word', w, z, b))
        elif z is None or z <= 0:
            out.append(('zero', w, z, b))
        elif z > 8:
            out.append(('range', w, z, b))
        elif b != band_by_meta(z, meta):
            out.append(('bad_band', w, z, b))
    return out


def sec_invariants(conn):
    says('§2 全库不变量（独立 SQL / Python 复算）')
    meta = meta_of(conn)

    bad = bad_rows(conn)
    check(not bad, '有 %d 行违反不变量，前 3 条：%r' % (len(bad), bad[:3]))

    n = conn.execute('SELECT COUNT(*) FROM word_zipf').fetchone()[0]
    check(n == int(meta['kept']), '行数 %d ≠ meta.kept %s' % (n, meta['kept']))

    # 词形唯一性由主键保证，仍复核一次：重复会让「查一个词命中两行」
    dup = conn.execute('SELECT COUNT(*) FROM (SELECT word FROM word_zipf '
                       'GROUP BY word HAVING COUNT(*) > 1)').fetchone()[0]
    check(dup == 0, '有 %d 个词形重复' % dup)

    # zipf 的取值范围与 meta 对账
    lo, hi = conn.execute('SELECT MIN(zipf), MAX(zipf) FROM word_zipf').fetchone()
    check(abs(lo - float(meta['zipf_min'])) < 1e-9, 'zipf_min 对不上：%r vs %r'
          % (lo, meta['zipf_min']))
    check(abs(hi - float(meta['zipf_max'])) < 1e-9, 'zipf_max 对不上：%r vs %r'
          % (hi, meta['zipf_max']))
    check(lo > 0, '最小 zipf 必须 > 0（0 表示「查不到」，不入库）：%r' % lo)

    distinct = conn.execute('SELECT COUNT(DISTINCT zipf) FROM word_zipf').fetchone()[0]
    check(distinct == int(meta['distinct_zipf']), '不同 zipf 取值 %d ≠ meta %s'
          % (distinct, meta['distinct_zipf']))
    # 562 个取值 / 28.9 万个词 —— 长尾里大量并列，这决定了「排名」不能当精确值用
    check(distinct < 1000, 'zipf 只有 %d 个不同取值，说明它是**分档的对数值**，不是频次' % distinct)

    # 档位分布与 meta.band_counts 对账
    counts = dict(conn.execute('SELECT band, COUNT(*) FROM word_zipf GROUP BY band'))
    declared = {}
    for item in meta['band_counts'].split(','):
        code, c = item.split(':', 1)
        declared[code] = int(c)
    check(counts == declared, '档位分布与 meta.band_counts 不一致：%r vs %r' % (counts, declared))
    check(sum(counts.values()) == n, '档位计数之和 %d ≠ 行数 %d' % (sum(counts.values()), n))
    # 档位必须覆盖 meta 定义的全部档位，且没有多余档位
    check(set(counts) == {code for code, _l in _labels(meta)},
          '档位集合不一致：库里 %r vs meta %r' % (set(counts), set(_labels(meta))))

    # 档位单调性：zipf 越大，档位不能更"低"。用边界值直接验，不依赖数据分布
    edges = _edges(meta)
    codes = [code for code, _l in _labels(meta)]
    check(edges == sorted(edges, reverse=True), 'band_edges 必须降序：%r' % edges)
    for i in range(len(edges) - 1):
        check(edges[i] > edges[i + 1], '相邻阈值必须严格递减：%r' % edges)
    top = conn.execute('SELECT band FROM word_zipf ORDER BY zipf DESC LIMIT 1').fetchone()[0]
    check(top == codes[0], '最高 zipf 的档位应是 %r，实际 %r' % (codes[0], top))


# ---------------------------------------------------------------- §3

def sec_facts():
    says('§3 真英语事实当判据（不连 wordfreq，只读库）')
    conn = connect()
    try:
        meta = meta_of(conn)

        def z(w):
            return conn.execute('SELECT zipf FROM word_zipf WHERE word=?', (w,)).fetchone()

        # ① 闭类高频词：`the` 必须是全库最高
        check(z('the') is not None, '`the` 必须入库')
        check(abs(z('the')[0] - 7.73) < 1e-9, '`the` 的 zipf 应是 7.73，实际 %r' % z('the')[0])
        top = conn.execute('SELECT word FROM word_zipf ORDER BY zipf DESC, word LIMIT 3').fetchall()
        check(top and top[0][0] == 'the', '`the` 应是全库第一，实际前三是 %r' % top)

        # ② 外部事实：常见词 > 生僻词（换成数字就是 let/its 这类噪音了）
        for a, b in (('computer', 'abacus'), ('internet', 'abacus'), ('happy', 'abacus')):
            za, zb = z(a), z(b)
            check(za and zb and za[0] > zb[0],
                  '%s 应比 %s 常用：%r vs %r' % (a, b, za and za[0], zb and zb[0]))

        # ③ 时代证据：1961 年的 Brown 里不会有这些词，当代词表里必须有
        for w in ('internet', 'smartphone', 'website', 'online', 'email'):
            check(z(w) is not None, '%s 必须入库（Brown 1961 里不可能有，这正是换源的收益）' % w)

        # ④ 反向：不在词表里的词**不许**有行 —— 尤其是 `zipf_frequency` 会给值的那些
        for w in ('e-mail', 'well-known', 'zzznotaword'):
            check(z(w) is None,
                  '%s 不许入库：`zipf_frequency` 会先分词再查，给出的是别的词的值' % w)
        check(z("it's") is None, '带撇号的词不许入库（会被拆成 it + s 拿到假值）')

        # ⑤ 文档里写的对照点必须能在库里复现：第 1,000 名的 zipf
        row = conn.execute('SELECT zipf FROM word_zipf ORDER BY zipf DESC LIMIT 1 OFFSET 999'
                           ).fetchone()
        check(row and 5.0 <= row[0] <= 5.05,
              '按 zipf 降序第 1,000 名的 zipf 应在 5.0±0.05（文档写 5.01），实际 %r'
              % (row and row[0]))

        # ⑥ 档位的中文标签必须是**库里下发的**，不是代码里写死的
        labels = _labels(meta)
        check([c for c, _l in labels][0] == 'very-common', '档位顺序应为 very-common 起')
        check(any(l == '极常见' for _c, l in labels), '档位标签必须含「极常见」')
    finally:
        conn.close()


# ---------------------------------------------------------------- §4

def sec_judge_selftest():
    says('§4 判据自检（干净库不误报 / 塞坏行必被抓）')
    meta_sql = ('CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;'
                'CREATE TABLE word_zipf (word TEXT PRIMARY KEY, zipf REAL NOT NULL,'
                ' band TEXT NOT NULL) WITHOUT ROWID;')
    base_meta = {
        'band_edges': '5,4,3,2', 'band_labels': 'very-common:极常见,common:常见,'
                                                'normal:一般,rare:少见,very-rare:罕见',
    }

    def fresh(rows, meta=None):
        c = sqlite3.connect(':memory:')
        c.executescript(meta_sql)
        m = dict(base_meta)
        m.update(meta or {})
        c.executemany('INSERT INTO meta VALUES (?,?)', list(m.items()))
        c.executemany('INSERT INTO word_zipf VALUES (?,?,?)', rows)
        return c

    # 干净库：不该误报（反向约束的一半）
    c = fresh([('the', 7.73, 'very-common'), ('abacus', 2.65, 'rare')])
    check(bad_rows(c) == [], '干净库被误报了：%r' % bad_rows(c))
    c.close()

    # 四类坏行必须各被抓到
    cases = [
        ([('The', 7.0, 'very-common')], 'non_word', '大写词形'),
        ([('e-mail', 4.6, 'common')], 'non_word', '带连字符'),
        ([('ghost', 0.0, 'very-rare')], 'zero', 'zipf=0'),
        ([('huge', 9.5, 'very-common')], 'range', 'zipf>8'),
        ([('the', 7.73, 'rare')], 'bad_band', '档位与阈值不符'),
    ]
    for rows, kind, desc in cases:
        c = fresh(rows)
        kinds = [k for k, *_ in bad_rows(c)]
        check(kind in kinds, '判据漏掉了「%s」（%r），抓到的是 %r' % (desc, rows, kinds))
        c.close()

    # 阈值被改坏（放水成 0）时必须能看出来：`abacus` 该是 rare，阈值全改 0 后会算成
    # very-common，与库里写的 band 对不上。⚠️ 用 the 做夹具测不出来 —— 它本来就是
    # 最高档，阈值怎么放水都还是最高档（夹具选错 = 检验空转，V11.34 A/C 的教训）。
    c = fresh([('abacus', 2.65, 'rare')], meta={'band_edges': '0,0,0,0'})
    kinds = [k for k, *_ in bad_rows(c)]
    check('bad_band' in kinds,
          '把 band_edges 全改成 0 后 abacus 的档位必然对不上 —— 判据却没红（%r）' % kinds)
    c.close()
    print('  （判据自检：干净库 0 误报；5 类坏行 + 1 类放水全部命中）')


# ---------------------------------------------------------------- §5

def sec_api():
    says('§5 API 端到端（Flask 测试客户端，真走路由）')
    import word_family
    from web_api import app as flask_app

    word_family.set_main_db(MAIN_DB)
    word_family.set_family_db(FAMILY_DB)
    zipf.set_wordfreq_db(DB)
    word_family.set_zipf_db(DB)
    client = flask_app.test_client()

    r = client.get('/api/word-family/status')
    check(r.status_code == 200, 'status 状态码 %s' % r.status_code)
    st = r.get_json()
    check(st.get('zipf_available') is True, 'status 必须报 zipf_available=True')
    check(st.get('zipf_words') == 289023, 'zipf_words 应是 289,023，实际 %r'
          % st.get('zipf_words'))
    # V11.43：语料已是 Brown+OANC，ranking 代码里的 brown 改成 corpus
    check(st.get('ranking') == 'zipf+corpus',
          '两个信号都在时 ranking 应是 zipf+corpus，实际 %r' % st.get('ranking'))
    check(st.get('zipf_version') == '3.1.1', 'status 应报 package_version')

    r = client.get('/api/word-family/crypt?limit=8')
    check(r.status_code == 200, '词族接口状态码 %s' % r.status_code)
    d = r.get_json()['data']
    ms = d['members']
    check(len(ms) >= 5, '`crypt` 词族成员太少（%d），夹具不够' % len(ms))
    for k in ('zipf', 'zipf_band', 'zipf_band_label'):
        check(all(k in m for m in ms), '成员缺字段 %s（哪怕是 None 也要有键）' % k)
    check(any(m['zipf'] for m in ms), '`crypt` 词族里应有人能拿到当代词频')

    sig = d.get('signals') or {}
    check(sig.get('ranking') == 'zipf+corpus',
          'signals.ranking 不对：%r' % sig.get('ranking'))
    check('当代词频' in (sig.get('ranking_text') or ''),
          '排序说明必须由接口下发且提到当代词频，实际 %r' % sig.get('ranking_text'))
    # 反向约束：ranking_text 里不许再出现 1961 —— 语料换了，文案没跟着换就是撒谎
    check('1961' not in (sig.get('ranking_text') or ''),
          '排序说明还在说 1961，语料已换成 Brown+OANC：%r' % sig.get('ranking_text'))
    cs = sig.get('corpus') or {}
    check('corpus' in sig, 'signals 的词频覆盖键应叫 corpus（不再叫 brown）')
    check('brown' not in sig, 'signals 里不该再有 brown 键：%r' % sorted(sig))
    check(cs.get('total', 0) >= len(ms),
          'signals.corpus.total 应是全部候选(%d)，实际 %r' % (len(ms), cs.get('total')))
    zs = sig.get('zipf') or {}
    check(zs.get('total', 0) >= len(ms), 'signals.zipf.total 应是全部候选(%d)而不是前 %d 条'
          % (zs.get('total', 0), len(ms)))
    check(0 <= zs.get('covered', -1) <= zs.get('total', 0),
          'signals.zipf.covered 越界：%r / %r' % (zs.get('covered'), zs.get('total')))
    check(zs.get('covered', 0) >= sum(1 for m in ms if m['zipf']),
          'covered 不该小于前 N 条里有值的个数：%r vs %d'
          % (zs.get('covered'), sum(1 for m in ms if m['zipf'])))

    # **排序不变量（独立于实现）**：有 zipf 的必须全部排在没 zipf 的前面，且降序。
    vals = [m['zipf'] if m['zipf'] is not None else 0.0 for m in ms]
    check(vals == sorted(vals, reverse=True),
          '成员必须按 zipf 降序（None 视 0 垫底）：%r' % vals)
    # 外部英语事实：cryptography 比 cryptozoic 常用（后者基本只出现在地质学里）
    order = [m['word'] for m in ms]
    if 'cryptography' in order and 'cryptozoic' in order:
        check(order.index('cryptography') < order.index('cryptozoic'),
              'cryptography 应排在 cryptozoic 前面：%r' % order)

    # **真·独立复算**：守卫自己 sqlite3 查，**不调 zipf.get_words()**。
    # 调它就是把被测代码跑两遍 —— 阈值/取值改坏时两边一起变，永远相等（拿它自证）。
    c2 = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    try:
        for m in ms[:6]:
            row = c2.execute('SELECT zipf FROM word_zipf WHERE word=?', (m['word'],)).fetchone()
            want = row[0] if row else None
            check(m['zipf'] == want,
                  '%s 的 zipf 无法独立复算：库里 %r vs 接口 %r' % (m['word'], want, m['zipf']))
    finally:
        c2.close()

    # 反向：查不到的词必须 not-found 且 zipf 为 None（**不是 0**）
    one = zipf.get_word('zzznotaword')
    check(one['reason'] == 'not-found', 'zzznotaword 应 reason=not-found，实际 %r' % one['reason'])
    check(one['zipf'] is None, '查不到时 zipf 必须是 None，不许是 0：%r' % one['zipf'])
    # 档位必须跟着 meta 阈值走：abacus（2.65）落在 rare 档。
    # 这条专门抓「band_of 忽略阈值、一律返回最高档」—— 那种改法对 the 看不出来（它本来就是最高档）
    low = zipf.get_word('abacus')
    check(low['reason'] == 'ok' and low['band'] == 'rare',
          'abacus（zipf %.2f）的档位与 reason 都应是正常（ok / rare），实际 %r / %r'
          % (low['zipf'] or 0, low['reason'], low['band']))
    ok = zipf.get_word('the')
    check(ok['reason'] == 'ok' and ok['zipf'] == 7.73 and ok['band_label'] == '极常见',
          'the 的查询结果不对：%r' % {k: ok[k] for k in ('reason', 'zipf', 'band_label')})
    # 档位表必须随响应下发（前端不存映射表）
    check(isinstance(ok.get('bands'), list) and len(ok['bands']) == 5,
          '单查响应应带 5 档的 bands（阈值 + 中文标签），实际 %r' % (ok.get('bands'),))
    check(all('min_zipf' in b and 'label' in b for b in ok['bands']),
          'bands 每项要有 min_zipf 与 label')

    # 缺库降级：不许 500，也不许假装有数据
    word_family.set_zipf_db('/nonexistent/no-such-wordfreq.db')
    zipf.set_wordfreq_db('/nonexistent/no-such-wordfreq.db')
    try:
        st2 = client.get('/api/word-family/status').get_json()
        check(st2.get('zipf_available') is False, '缺库时 zipf_available 必须是 False')
        check(st2.get('ranking') == 'corpus-freq',
              '缺库时 ranking 应退回 corpus-freq（语料口径），实际 %r' % st2.get('ranking'))
        d2 = client.get('/api/word-family/crypt?limit=6').get_json()['data']
        check(all(m['zipf'] is None for m in d2['members']),
              '缺库时成员 zipf 必须全是 None，不许给 0')
        check('语料词频' in (d2['signals'].get('ranking_text') or ''),
              '缺库时排序说明必须说「书面语料词频」，实际 %r'
              % d2['signals'].get('ranking_text'))
        check('1961' not in (d2['signals'].get('ranking_text') or ''),
              '缺库时的排序说明还在说 1961，语料已换成 Brown+OANC：%r'
              % d2['signals'].get('ranking_text'))
        deg = zipf.get_word('the')
        check(deg['available'] is False and deg['reason'] == 'db-missing',
              '缺库时 get_word 应 available=False / db-missing，实际 %r' % deg['reason'])
    finally:
        word_family.set_zipf_db(DB)
        zipf.set_wordfreq_db(DB)


# ---------------------------------------------------------------- §6

def sec_frontend():
    says('§6 前端契约（源码级）')
    mod = open(os.path.join(FRONT, 'js', 'family-module.js'), encoding='utf-8').read()
    html = open(os.path.join(FRONT, 'index.html'), encoding='utf-8').read()
    css = open(os.path.join(FRONT, 'css', 'style.css'), encoding='utf-8').read()

    names = ['familyZipfBadge', 'familyZipfBand', 'familyZipfTitle', 'familyBrownBadge',
             'familyBrownTitle', 'familyHasFreq', 'familySignalSummary', 'familyRankingText']
    for n in names:
        check(mod.count(n) >= 2, '模块里缺 %s（定义 + 导出）' % n)
    check('familySignals: familySignals' in mod or 'ctx.familySignals' in mod,
          '模块必须从 ctx 取 familySignals')

    # 前端不许硬编码档位中文（档位标签由接口按 meta 下发）
    for label in ('极常见', '非常见', '很常见'):
        check(label not in mod,
              '模块里不许出现档位中文 %r —— 标签必须由接口下发（规则 17）' % label)
    # 前端也不许自己写「ranking 代码 → 文案」的映射
    check('zipf+corpus' not in mod, '模块里不许出现 ranking 代码（文案由接口给）')
    check('zipf+brown' not in mod, '模块里不许出现旧的 ranking 代码 zipf+brown')
    # V11.43：徽标/提示里的「1961」必须撤掉 —— 语料换成 Brown+OANC 了
    for f, src in (('family-module.js', mod), ('index.html', html)):
        check('1961' not in src, '%s 里还在说 1961，语料口径已经换了' % f)
    check('OANC' in mod, '语料口径必须写明是 Brown + OANC（Tooltip 里要说清来源）')

    for token in ('family-freq', 'family-zipf', 'family-brown', 'family-signal-note',
                  'family-signal-hint'):
        check(token in html, '模板缺 class %s' % token)
    check('不等于' in html, '模板必须写明「当代无 ≠ 罕见」')
    check('只用来排序' in html and '不相加' in html,
          '模板必须写明两套词频口径不同、只排序不相加')
    check('{{ familyRankingText }}' in html, '排序说明必须渲染接口下发的 familyRankingText')

    for cls in ('.family-freq', '.family-zipf', '.family-zipf.none', '.family-brown',
                '.family-signal-note', '.family-signal-hint'):
        check(cls in css, 'CSS 缺 %s' % cls)


def main():
    conn = connect()
    if conn is None:
        print('缺库：%s（先跑 data_processing/build_wordfreq.py --apply）' % DB)
        return 2
    # ⚠ 必须把查询层指向本守卫测的库：否则 §3/§5 走默认路径读真库，
    # 数据侧改坏只影响一半，守卫看起来「没反应」（V11.38 假绿 J/M/N 的教训）
    zipf.set_wordfreq_db(DB)
    try:
        sec_schema(conn)
        sec_invariants(conn)
    finally:
        conn.close()
    sec_facts()
    sec_judge_selftest()
    sec_api()
    sec_frontend()

    print('\n' + '=' * 74)
    if FAIL:
        print('失败 %d 条 / 通过 %d 条' % (len(FAIL), PASS[0]))
        for i, m in enumerate(FAIL, 1):
            print('  %2d. %s' % (i, m))
        return 1
    print('全部通过：%d 条断言' % PASS[0])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
