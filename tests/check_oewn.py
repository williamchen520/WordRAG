#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""词网义项库 / 义项级反义（V11.40）守卫

为什么要有这个守卫：**义项错位不会报错，只会把 A 义项的关系挂到 B 义项上** ——
而那正是本项要修的病（主库 `buy → cheap`）。所以「有数据」不算通过，
必须证明「这条反义挂在这个义项上是对的」。断言正反两面都要有：

  正向：`buy` 的**动词义项 1**（obtain by purchase）反义必须是 `sell`；
        `cosy` 必须有两个 `sense_no = 1`（形容词主体 + 卫星），且 head 不同；
        `physical entity` / `outback` 必须能查到（下划线归一、括号后缀剥离）。
  反向：响应里**不许出现 offset**（WADB 的 offset 是文件字节偏移，跨版本会变）；
        `sense.ss_type` 不许是 `1`/`2` 这种数字（两套编码混用会让词性静默变空）；
        `domain_kinds` 的 key 不许是 `;c` 这种 WNDB 符号（查询层按 kind 查不到）；
        主库 `vocabulary.db` 不许出现任何 oewn 表（一个概念一套存储）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_oewn.py     # 6 节

设计原则与前几个守卫一致：
- 表结构 / 计数 / 说明文字**从真库读**，不手抄；
- 不变量用**独立 SQL 复算**，不复用 `build_oewn.normalize_lemma()`；
- 判据用**外部英语事实**当锚（`buy` 的名词义项是「划算的买卖」是词典事实，
  不是「我们的脚本这么算」）；
- 判据本身也自检（§4）：放水成恒真的判据必须在这里被抓住；
- API 的义项数必须能被守卫自己 sqlite3 查库复算，**不许调 `oewn.get_word()`**。
"""
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import oewn  # noqa: E402

DB = os.path.join(ROOT, 'data', 'oewn.db')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')

TABLES = {'synset', 'synset_word', 'sense', 'antonym',
          'synset_example', 'synset_domain', 'meta'}
SS_TYPES = {'n', 'v', 'a', 's', 'r'}
DOMAIN_KINDS = {'topic', 'region', 'usage'}
PAREN = re.compile(r'\([a-z]+\)$')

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


def cols(conn, table):
    return [r[1] for r in conn.execute('PRAGMA table_info(%s)' % table)]


def one(conn, sql, args=()):
    r = conn.execute(sql, args).fetchone()
    return r[0] if r else None


# ---------------------------------------------------------------- §1

DDL = """
CREATE TABLE synset (pos TEXT NOT NULL, off INTEGER NOT NULL,
  lex_filenum INTEGER NOT NULL, ss_type TEXT NOT NULL, gloss TEXT NOT NULL,
  PRIMARY KEY (pos, off)) WITHOUT ROWID;
CREATE TABLE synset_word (pos TEXT NOT NULL, off INTEGER NOT NULL,
  rank INTEGER NOT NULL, word TEXT NOT NULL, raw TEXT NOT NULL,
  lex_id INTEGER NOT NULL, PRIMARY KEY (pos, off, rank)) WITHOUT ROWID;
CREATE TABLE sense (word TEXT NOT NULL, pos TEXT NOT NULL, ss_type TEXT NOT NULL,
  lex_id INTEGER NOT NULL, sense_no INTEGER NOT NULL, head TEXT NOT NULL,
  off INTEGER NOT NULL, sense_key TEXT NOT NULL, tag_cnt INTEGER NOT NULL,
  PRIMARY KEY (word, pos, ss_type, lex_id, sense_no)) WITHOUT ROWID;
CREATE TABLE antonym (pos TEXT NOT NULL, off INTEGER NOT NULL, word TEXT NOT NULL,
  t_pos TEXT NOT NULL, t_off INTEGER NOT NULL, t_word TEXT NOT NULL);
CREATE TABLE synset_example (pos TEXT NOT NULL, off INTEGER NOT NULL,
  idx INTEGER NOT NULL, text TEXT NOT NULL,
  PRIMARY KEY (pos, off, idx)) WITHOUT ROWID;
CREATE TABLE synset_domain (pos TEXT NOT NULL, off INTEGER NOT NULL,
  kind TEXT NOT NULL, label TEXT NOT NULL);
CREATE TABLE meta (key TEXT NOT NULL PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
"""


def sec_schema(conn):
    says('§1 表结构 / 索引 / meta（从真库读，不手抄）')
    got = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    check(got == TABLES, '表集合应是 %r，实际 %r' % (sorted(TABLES), sorted(got)))

    check(cols(conn, 'synset') == ['pos', 'off', 'lex_filenum', 'ss_type', 'gloss'],
          'synset 列名不符：%r' % cols(conn, 'synset'))
    # ⚠ 主键必须含 head：形容词卫星按 head concept 各自编号，
    # 少了 head 就会把 `cosy` 的两个「义项 1」合并成一条（V11.40 实测 3 个词这样）
    check(cols(conn, 'sense') == ['word', 'pos', 'ss_type', 'lex_id', 'sense_no',
                                  'head', 'off', 'sense_key', 'tag_cnt'],
          'sense 列名不符：%r' % cols(conn, 'sense'))
    # ⚠ 主键的分组键是 lex_id，不是 head：`heavy` 作形容词卫星时 sense_no 跨 head
    # 一路排到 27（head 只是「挂在哪个 head concept 下」的说明）。
    check('lex_id' in cols(conn, 'sense'), 'sense 表必须有 lex_id 列（义项序号的分组键）')
    check('head' in cols(conn, 'sense'), 'sense 表必须有 head 列（卫星义项挂在哪个 head 下）')

    idx = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'")}
    for need in ('idx_synset_word', 'idx_ant_word', 'idx_ant_tword',
                 'idx_sense_off', 'idx_dom_word',
                 # V11.47：查询层是按 (pos, off) 的 OR 链取义项的，上面那两个都覆盖不到
                 'idx_dom_synset', 'idx_ant_synset'):
        check(need in idx, '缺少索引 %s（实际 %r）' % (need, sorted(idx)))

    meta = meta_of(conn)
    for k in ('source', 'source_url', 'license', 'version', 'built', 'pos_map',
              'domain_kinds', 'word_normalization', 'id_note', 'sense_no_note',
              'synsets', 'synset_words', 'lemmas', 'senses', 'antonym_ptrs',
              'antonyms', 'antonym_pairs', 'examples', 'synsets_with_example',
              'domains', 'domain_labels', 'sense_align_fail', 'source_sha256'):
        check(k in meta, 'meta 缺键 %s' % k)
    check('CC BY 4.0' in (meta.get('license') or ''),
          '许可必须写明 CC BY 4.0，实际 %r' % meta.get('license'))
    check('WordNet' in (meta.get('source') or ''),
          '数据源名不符：%r' % meta.get('source'))

    # 三条说明文字必须**说清坑在哪**，否则下一个读库的人会重写一遍错的
    check('offset' in (meta.get('id_note') or '')
          and '不是' in (meta.get('id_note') or ''),
          'id_note 必须写明「offset 不是 ID」')
    check('下划线' in (meta.get('word_normalization') or '')
          or 'underscore' in (meta.get('word_normalization') or ''),
          'word_normalization 必须写明下划线→空格，实际 %r'
          % meta.get('word_normalization'))
    check('head' in (meta.get('sense_no_note') or ''),
          'sense_no_note 必须说明卫星义项按 head 分组编号')

    # domain_kinds 的 key 必须是**入库的 kind 值**（topic/region/usage），
    # 不是 WNDB 的指针符号 `;c`/`;r`/`;u` —— 用符号当 key，查询层按 kind
    # 查不到中文标签，界面上只剩英文（V11.40 真踩过）
    dk = json.loads(meta.get('domain_kinds') or '{}')
    check(set(dk) == DOMAIN_KINDS,
          'domain_kinds 的 key 应是 %r（不是 ;c/;r/;u），实际 %r'
          % (sorted(DOMAIN_KINDS), sorted(dk)))
    for k, v in dk.items():
        check(bool(v.get('label')), 'domain_kinds[%s] 缺中文标签' % k)

    pm = json.loads(meta.get('pos_map') or '{}')
    check(set(pm) == set('nvasr'), 'pos_map 必须覆盖 n/v/a/s/r，实际 %r' % sorted(pm))
    check(set(pm.values()) <= {'noun', 'verb', 'adj', 'adv'},
          'pos_map 的值必须是 pos_norm 的规范词性，实际 %r' % sorted(set(pm.values())))
    # 词性中文标签的唯一出处是 pos_norm —— meta 里**不许**存中文词性表
    check('名词' not in json.dumps(pm, ensure_ascii=False),
          'pos_map 里不许出现中文（词性中文的唯一出处是 pos_norm.py）')

    # ---- 计数对账（meta vs 真行数）----
    for key, table in (('synsets', 'synset'), ('synset_words', 'synset_word'),
                       ('senses', 'sense'), ('antonym_ptrs', 'antonym'),
                       ('examples', 'synset_example'), ('domains', 'synset_domain')):
        check(int(meta[key]) == one(conn, 'SELECT count(*) FROM %s' % table),
              'meta.%s 与 %s 行数不符（%s vs %s）'
              % (key, table, meta[key], one(conn, 'SELECT count(*) FROM %s' % table)))
    check(int(meta['sense_align_fail']) == 0,
          'sense_align_fail 必须为 0（义项与 lemma 全对齐），实际 %s'
          % meta['sense_align_fail'])
    check(int(meta['dropped_bad_rows']) == 0,
          '解析坏行必须为 0，实际 %s' % meta['dropped_bad_rows'])

    # ---- 反向：主库 / 词族库不许被这次改动污染 ----
    m = connect(MAIN_DB)
    if m:
        mt = {r[0] for r in m.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        check(not (mt & {'synset', 'synset_word', 'antonym', 'synset_example'}),
              '主库 vocabulary.db 不许出现 oewn 的表，实际 %r' % (mt & {'synset', 'synset_word'}))
        m.close()
    f = connect(FAMILY_DB)
    if f:
        fc = cols(f, 'word_freq')
        check(not [c for c in fc if 'sense' in c or 'oewn' in c],
              'word_family.db 的 word_freq 不许加义项列（一个概念一套存储）')
        f.close()
    print('  表 %d / 索引 %d / meta %d 键；计数与行数逐项对上'
          % (len(got), len(idx), len(meta)))


# ---------------------------------------------------------------- §1b
# 查询层的形状：一个词有 N 个义项 → 一条 `(pos=? AND off=?) OR …` 的链。
# 12 项已经比绝大多数词的实际义项数还多（`take` 9 个、`light` 12 个），
# 计划形状不会因为再多几项而变，所以拿它当稳定夹具。
OR_CHAIN_N = 12

# (表, 取的列, 额外的 AND 条件, 该用的索引)
PROBES = [
    ('synset_domain', 'pos, off, kind, label', '', 'idx_dom_synset'),
    ('antonym', 'pos, off, word, t_pos, t_off, t_word', ' AND word=?', 'idx_ant_synset'),
]


def or_chain_sql(table, cols, extra=''):
    """**只在这里拼一次**：真库检查与内建自测必须共用同一条 SQL（铁律 31.6）。"""
    ors = ' OR '.join(['(pos=? AND off=?)'] * OR_CHAIN_N)
    return 'SELECT %s FROM %s WHERE %s%s ORDER BY pos, off' % (cols, table, ors, extra)


def or_chain_params(extra=None):
    p = []
    for i in range(OR_CHAIN_N):
        p += ['n', i * 7919]
    return p + list(extra or [])


def plan_text(conn, sql, params):
    return ' | '.join(str(r[3]) for r in conn.execute('EXPLAIN QUERY PLAN ' + sql, params))


def sec_index_plans():
    says('§1b 索引覆盖：义项查询必须是 SEARCH，不许 SCAN')
    print('夹具：%d 项 (pos,off) 的 OR 链（比 take 的 9 个义项还多）' % OR_CHAIN_N)
    conn = connect()
    try:
        for table, cols, extra, idxname in PROBES:
            sql = or_chain_sql(table, cols, extra)
            text = plan_text(conn, sql, or_chain_params(['take'] if extra else None))
            check('SCAN %s' % table not in text,
                  '§1b %s 在走全表扫描（缺 %s）：%s' % (table, idxname, text))
            check(idxname in text,
                  '§1b 执行计划里没用上 %s（那它就是个摆设）：%s' % (idxname, text))
            print('  %-14s %s' % (table, text[:100]))

        # 索引清单必须从 /status 里能看到 —— 少了索引查询结果不变、只是慢 20 倍，
        # 光看数据判不出来（V11.47 加的探针）
        st = oewn.get_status(DB)
        idxs = st.get('indexes') or []
        check('idx_dom_synset' in idxs and 'idx_ant_synset' in idxs,
              '§1b /wordnet/status 没把索引报出来（实际 %r）' % (idxs[:6],))
    finally:
        conn.close()

    # ---- 内建自测：把判据放到一张**没有索引**同形表上，它必须先红；
    # 建好索引之后必须变绿。两步共用上面同一组函数 —— 各写一份的话，
    # 改坏真库那条时自测照样全绿，反向约束就失效了。
    mem = sqlite3.connect(':memory:')
    try:
        mem.executescript(DDL)
        table, cols, extra, idxname = PROBES[0]
        sql = or_chain_sql(table, cols, extra)
        before = plan_text(mem, sql, or_chain_params())
        check('SCAN %s' % table in before,
              '§1b 自测：无索引的裸表居然没有 SCAN，判据抓不到东西（before=%s）' % before)
        mem.execute('CREATE INDEX idx_dom_synset ON synset_domain(pos, off)')
        after = plan_text(mem, sql, or_chain_params())
        check('SCAN %s' % table not in after and idxname in after,
              '§1b 自测：加了索引之后计划仍不对（after=%s）' % after)
        print('  自测：无索引 → SCAN，建索引 → SEARCH（判据确实会红也会绿）')
    finally:
        mem.close()


# ---------------------------------------------------------------- §2

def sec_invariants(conn):
    says('§2 不变量（独立 SQL 复算，不复用构建脚本的函数）')

    check(one(conn, 'SELECT count(*) FROM (SELECT pos, off FROM synset'
                    ' GROUP BY pos, off HAVING count(*) > 1)') == 0,
          'synset 的 (pos, off) 必须唯一')

    # lemma 归一化必须彻底：库里不该再有下划线 / 括号后缀 / 大写
    check(one(conn, "SELECT count(*) FROM synset_word WHERE word LIKE '%\\_%' ESCAPE '\\'") == 0,
          'synset_word.word 里不许有下划线（主库 0 个下划线词形）')
    check(one(conn, "SELECT count(*) FROM synset_word WHERE word <> lower(word)") == 0,
          'synset_word.word 必须全小写')
    bad_paren = one(conn, "SELECT count(*) FROM synset_word WHERE word LIKE '%(%)'")
    check(bad_paren == 0, 'synset_word.word 里不许留括号后缀（outback(a) 这类），实际 %s'
          % bad_paren)

    # ss_type 两表必须同一套编码（数字 1-5 vs 字母 n/v/a/s/r 混用会让词性静默变空）
    s_ss = {r[0] for r in conn.execute('SELECT DISTINCT ss_type FROM synset')}
    q_ss = {r[0] for r in conn.execute('SELECT DISTINCT ss_type FROM sense')}
    check(q_ss <= SS_TYPES, 'sense.ss_type 出现非字母值 %r（应为 n/v/a/s/r）' % (q_ss - SS_TYPES))
    check(q_ss == s_ss, 'sense.ss_type 与 synset.ss_type 取值必须同一套：%r vs %r'
          % (sorted(q_ss), sorted(s_ss)))

    # synset.ss_type 与 pos 必须自洽（s 卫星与 a 主体都在 data.adj 里）
    bad_pair = one(conn, "SELECT count(*) FROM synset WHERE"
                         " (ss_type IN ('s') AND pos <> 'a')")
    check(bad_pair == 0, 'ss_type=s 的 synset 必须落在 pos=a，实际 %d 条' % bad_pair)

    # 每个 synset 的 rank 必须 0..n-1 连续（代表词 rank=0）
    bad_rank = one(conn, """
        SELECT count(*) FROM (SELECT pos, off, count(*) n, min(rank) lo, max(rank) hi
          FROM synset_word GROUP BY pos, off) WHERE lo <> 0 OR hi <> n - 1""")
    check(bad_rank == 0, 'synset_word 的 rank 必须 0..n-1 连续，%d 个 synset 不满足' % bad_rank)

    # 义项必须落在它声称的那个 synset 的词表里（lemma 对齐）
    bad_align = one(conn, """
        SELECT count(*) FROM sense s
         WHERE NOT EXISTS (SELECT 1 FROM synset_word w
                            WHERE w.pos = s.pos AND w.off = s.off AND w.word = s.word)""")
    check(bad_align == 0, '%d 条义项的 (词, pos, offset) 在该 synset 的词表里找不到' % bad_align)

    # 义项序号必须从 1 开始连续（按 词/词性/ss_type/head 分组）
    # 义项序号：名词 / 动词 / 副词必须 1..n 连续；**形容词是例外** ——
    # 实测 a 有 459 组、卫星 s 有 1,873 组跳号（`heavy` 作卫星时从 5 开始、
    # 排到 27），那是 PWN 原始 sense 索引的历史空洞，不是我们的缺陷。
    # 所以这里钉的是「n/v/r 连续」+「全库 min >= 1」，形容词只**报数不钉死**
    # （换 OEWN 版本时数字会变，钉死会变成假红）。
    for ss in ('n', 'v', 'r'):
        bad = one(conn, """
            SELECT count(*) FROM (SELECT word, pos, count(*) n,
                                         min(sense_no) lo, max(sense_no) hi
                                    FROM sense WHERE ss_type = ?
                                   GROUP BY word, pos) WHERE lo <> 1 OR hi <> n""", (ss,))
        check(bad == 0, '词性 %r 的义项序号必须从 1 连续编号，%d 组不满足' % (ss, bad))
    check(one(conn, 'SELECT min(sense_no) FROM sense') >= 1,
          '义项序号不许出现 0 或负数')
    gap = {}
    for ss in ('a', 's'):
        gap[ss] = one(conn, """
            SELECT count(*) FROM (SELECT word, pos, count(*) n,
                                         min(sense_no) lo, max(sense_no) hi
                                    FROM sense WHERE ss_type = ?
                                   GROUP BY word, pos) WHERE lo <> 1 OR hi <> n""", (ss,))
    print('  义项序号：n/v/r 全部 1..n 连续；形容词 a %d 组 / 卫星 s %d 组**有跳号**'
          '（PWN 历史空洞，`heavy` 的卫星义项从 5 开始）'
          % (gap['a'], gap['s']))

    # 同一个词在同一个 (pos, ss_type) 下有两个 sense_no=1 时，head 必须不同
    dup_one = one(conn, """
        SELECT count(*) FROM (SELECT word, pos, ss_type, sense_no,
                                     count(DISTINCT lex_id) h, count(*) n FROM sense
                                GROUP BY word, pos, ss_type, sense_no HAVING n > 1 AND h < n)""")
    check(dup_one == 0, '%d 组 (词,词性,ss_type,序号) 重复且 lex_id 也没区分开' % dup_one)

    # 反义：两端都必须真实存在
    bad_ant = one(conn, """
        SELECT count(*) FROM antonym a
         WHERE NOT EXISTS (SELECT 1 FROM synset_word w
                            WHERE w.pos = a.pos AND w.off = a.off AND w.word = a.word)""")
    check(bad_ant == 0, '%d 条反义的源端在该 synset 的词表里找不到' % bad_ant)
    bad_ant2 = one(conn, """
        SELECT count(*) FROM antonym a
         WHERE NOT EXISTS (SELECT 1 FROM synset_word w
                            WHERE w.pos = a.t_pos AND w.off = a.t_off AND w.word = a.t_word)""")
    check(bad_ant2 == 0, '%d 条反义的目标端在该 synset 的词表里找不到' % bad_ant2)

    # 例句 / 领域必须挂在存在的 synset 上
    bad_ex = one(conn, """
        SELECT count(*) FROM synset_example e
         WHERE NOT EXISTS (SELECT 1 FROM synset s WHERE s.pos = e.pos AND s.off = e.off)""")
    check(bad_ex == 0, '%d 条例句挂在不存在的 synset 上' % bad_ex)
    bad_dom = one(conn, """
        SELECT count(*) FROM synset_domain d
         WHERE NOT EXISTS (SELECT 1 FROM synset s WHERE s.pos = d.pos AND s.off = d.off)""")
    check(bad_dom == 0, '%d 条领域挂在不存在的 synset 上' % bad_dom)
    bad_kind = one(conn, "SELECT count(*) FROM synset_domain WHERE kind NOT IN"
                         " ('topic','region','usage')")
    check(bad_kind == 0, '%d 条领域的 kind 不在 topic/region/usage 里' % bad_kind)

    check(one(conn, "SELECT count(*) FROM synset WHERE trim(gloss) = ''") == 0,
          'synset.gloss 不许为空（空释义等于没有义项边界）')

    # 规模下界：这一版真实是 107,519 / 127,311 / 185,129，
    # 钉下界而不是钉精确值 —— 换 OEWN 版本时数字会变，但不该掉到一半
    n_syn = one(conn, 'SELECT count(*) FROM synset')
    n_lem = one(conn, 'SELECT count(DISTINCT word) FROM synset_word')
    check(n_syn >= 100000, 'synset 数掉到 %s（这一版应 ≥10 万）' % n_syn)
    check(n_lem >= 120000, '词形数掉到 %s（这一版应 ≥12 万）' % n_lem)

    # 覆盖率：对主库的词形覆盖 —— 报数不钉精确值（换机器主库可能不同）
    m = connect(MAIN_DB)
    if m:
        mw = {r[0] for r in m.execute('SELECT DISTINCT lower(word) FROM words')}
        m.close()
        ow = {r[0] for r in conn.execute('SELECT DISTINCT word FROM synset_word')}
        hit = len(ow & mw)
        print('  对主库：OEWN %s 词形 → 命中 %s = %.2f%%（主库 %s 词形）'
              % (format(len(ow), ','), format(hit, ','),
                 hit * 100.0 / max(1, len(mw)), format(len(mw), ',')))
        # ⚠ 下界 8% 是**归一化后**的真实覆盖率；未做「下划线→空格」时只有 5.06%
        # （127,311 个词形里 52,934 个带下划线、主库 0 个带下划线）
        check(hit * 100.0 / max(1, len(mw)) >= 8.0,
              '对主库覆盖率 %.2f%% 低于 8%% —— 归一化多半又失效了'
              % (hit * 100.0 / max(1, len(mw))))
    print('  107,519 synset / %s 词形 / %s 义项；反义/例句/领域两端全部对得上'
          % (format(n_lem, ','), format(one(conn, 'SELECT count(*) FROM sense'), ',')))


# ---------------------------------------------------------------- §3

def sec_facts():
    says('§3 外部英语事实（判据不来自「我们的脚本这么算」）')
    syn = lambda w: oewn.get_word(w)
    buy = syn('buy')
    check(buy['found'] and buy['total'] == 6,
          'buy 应有 6 个义项，实际 %r' % buy['total'])
    nouns = [s for s in buy['senses'] if s['pos'] == 'noun']
    verbs = sorted([s for s in buy['senses'] if s['pos'] == 'verb'],
                   key=lambda s: s['sense_no'])
    # 名词义项「划算的买卖」没有反义 —— 这条专门抓「把反义拍平成词级」
    # （拍平后 buy 的每个义项都会拿到 sell，界面上的表现是「所有义项反义一样」）
    check(nouns and nouns[0]['antonyms'] == [],
          'buy 的名词义项不该有反义（有 = 反义被拍平成词级了），实际 %r'
          % (nouns[0]['antonyms'] if nouns else None))
    check(len(nouns) == 1 and 'advantageous purchase' in nouns[0]['gloss'],
          'buy 的名词义项应是「划算的买卖」，实际 %r'
          % (nouns[0]['gloss'][:40] if nouns else None))
    check('obtain by purchase' in verbs[0]['gloss'],
          'buy 的动词义项 1 应是「购买」，实际 %r' % verbs[0]['gloss'][:40])
    # ★ 本项存在的理由：买的反义是卖，且挂在**这个义项**上
    check([a['word'] for a in verbs[0]['antonyms']] == ['sell'],
          'buy 的「购买」义项反义必须只有 sell，实际 %r'
          % [a['word'] for a in verbs[0]['antonyms']])
    check(verbs[0]['antonyms'][0]['sense_no'] == 1,
          'sell 那一侧也应带义项号（1），实际 %r' % verbs[0]['antonyms'][0]['sense_no'])
    # 主库的词级反义给的是 cheap —— 两套结果不同正是「义项级」的价值所在
    check('cheap' not in [a['word'] for s in buy['senses'] for a in s['antonyms']],
          '义项级反义里不该出现 cheap（那是主库把义项拍平后的产物）')

    # 领域：buy 的「购买」义项属于 commerce
    check([d['label'] for d in verbs[0]['domains']] == ['commerce'],
          'buy 的「购买」义项领域应是 commerce，实际 %r'
          % [d['label'] for d in verbs[0]['domains']])
    check(verbs[0]['domains'][0]['kind_label'] == '主题领域',
          '领域类别中文应由 meta 下发（主题领域），实际 %r'
          % verbs[0]['domains'][0]['kind_label'])
    # 例句
    check('The family purchased a new car' in verbs[0]['examples'],
          'buy 的「购买」义项例句不符：%r' % verbs[0]['examples'][:2])

    # 形容词两套编号：cosy 有两个 sense_no=1，靠 head 区分
    cosy = syn('cosy')
    ones = [s for s in cosy['senses'] if s['sense_no'] == 1]
    # 3 个：名词义项 1 + 两个形容词卫星义项 1（lex_id 00=comfortable / 01=close）
    check(len(ones) == 3, 'cosy 应有 3 个义项序号 1（名词 1 + 卫星 2），实际 %d' % len(ones))
    check(len({(s['ss_type'], s['head']) for s in ones}) == 3,
          'cosy 的三个「义项 1」必须能互相区分，实际 %r'
          % [(s['ss_type'], s['head']) for s in ones])
    check({'comfortable', 'close'} <= {s['head'] for s in ones},
          'cosy 的卫星 head 必须含 comfortable / close，实际 %r'
          % [s['head'] for s in ones])
    check(any(s['satellite'] for s in cosy['senses']),
          'cosy 必须有卫星义项（satellite=True）')

    # 归一化：下划线写成空格的词形必须查得到；两种写法都要能查
    pe = syn('physical entity')
    check(pe['found'] and 'physical existence' in pe['senses'][0]['gloss'],
          'physical entity 必须查到「有物理存在」，实际 %r'
          % (pe['senses'][0]['gloss'][:40] if pe['senses'] else None))
    check(syn('physical_entity')['found'],
          'physical_entity（下划线写法）也应查得到 —— 查询层必须做同一个归一化')
    # 括号后缀剥离：data 里是 outback(a)
    check(syn('outback')['found'], 'outback 必须查到（源里是 outback(a)，后缀要剥掉）')
    check(not syn('outback(a)')['found'],
          'outback(a) 不该查得到 —— 库里存的是剥离后的词形，不是两套')

    # 基础词在库（排除「整个库空了但格式正确」）
    for w in ('good', 'bad', 'sell', 'run', 'computer'):
        check(syn(w)['found'], '%r 必须在词网里' % w)
    # 反向：WordNet 只收开放类词，冠词 `the` **不在**库里 —— 这不是缺陷，
    # 把它当「历史/文言」收进去才是错（主库有 the，词网没有，两套来源各自的边界）
    check(not syn('the')['found'], 'the 不该在词网里（WordNet 不收冠词）')
    # 反义对称性：sell 的义项里必须有 buy
    sell = syn('sell')
    check(any('buy' in [a['word'] for a in s['antonyms']] for s in sell['senses']),
          'sell 的某个义项必须反向给出 buy')
    print('  buy 6 义项（名词「划算买卖」+ 动词「购买」反义 sell）/ '
          'cosy 三个义项 1（名词 + 两个卫星）/ 归一化两种写法都通')


# ---------------------------------------------------------------- §4

def bad_rows(conn):
    """判据函数：返回 [(kind, 说明)]。给 §4 自检用，也给 §2 复用。"""
    out = []
    q = lambda sql: one(conn, sql)

    n = q('SELECT count(*) FROM sense WHERE ss_type NOT IN (%s)'
          % ','.join("'%s'" % s for s in sorted(SS_TYPES)))
    if n:
        out.append(('sense_ss_bad', '%d 条 sense.ss_type 不是字母 n/v/a/s/r' % n))
    n = q("SELECT count(*) FROM synset WHERE trim(gloss) = ''")
    if n:
        out.append(('gloss_empty', '%d 条 synset 释义为空' % n))
    n = q("SELECT count(*) FROM synset_word WHERE word LIKE '%\\_%' ESCAPE '\\'"
          " OR word LIKE '%(%)' OR word <> lower(word)")
    if n:
        out.append(('lemma_raw', '%d 条 lemma 没归一化（下划线/括号/大写）' % n))
    n = q("SELECT count(*) FROM synset_domain WHERE kind NOT IN"
          " ('topic','region','usage')")
    if n:
        out.append(('domain_kind', '%d 条领域的 kind 不在 topic/region/usage' % n))
    n = q('SELECT count(*) FROM sense WHERE sense_no < 1')
    if n:
        out.append(('sense_no_zero', '%d 条义项序号 < 1' % n))
    n = q("""SELECT count(*) FROM antonym a
              WHERE NOT EXISTS (SELECT 1 FROM synset s
                                 WHERE s.pos = a.t_pos AND s.off = a.t_off)""")
    if n:
        out.append(('ant_target_missing', '%d 条反义的目标 synset 不存在' % n))
    return out


def sec_judge_selftest():
    says('§4 判据自检（干净库不误报 / 塞坏行必被抓）')

    def fresh(syn_rows=None, sw_rows=None, sense_rows=None, ant_rows=None,
              dom_rows=None):
        c = sqlite3.connect(':memory:')
        c.executescript(DDL)
        c.executemany('INSERT INTO synset VALUES (?,?,?,?,?)',
                      syn_rows or [('n', 1, 9, 'n', 'a physical thing')])
        c.executemany('INSERT INTO synset_word VALUES (?,?,?,?,?,?)',
                      sw_rows or [('n', 1, 0, 'thing', 'thing', 0)])
        c.executemany('INSERT INTO sense VALUES (?,?,?,?,?,?,?,?,?)',
                      sense_rows or [('thing', 'n', 'n', 0, 1, '', 1,
                                      'thing%1:00:00::', 0)])
        if ant_rows:
            c.executemany('INSERT INTO antonym VALUES (?,?,?,?,?,?)', ant_rows)
        if dom_rows:
            c.executemany('INSERT INTO synset_domain VALUES (?,?,?,?)', dom_rows)
        return c

    # 干净库：不该误报（反向约束的一半）
    c = fresh()
    check(bad_rows(c) == [], '干净库被误报了：%r' % bad_rows(c))
    c.close()

    cases = [
        (dict(sense_rows=[('thing', 'n', '1', 0, 1, '', 1, 'k', 0)]),
         'sense_ss_bad', 'sense.ss_type 写成数字 1'),
        (dict(syn_rows=[('n', 1, 9, 'n', '  ')]), 'gloss_empty', '释义是空白'),
        (dict(sw_rows=[('n', 1, 0, 'physical_thing', 'physical_thing', 0)]),
         'lemma_raw', 'lemma 还带下划线'),
        (dict(dom_rows=[('n', 1, ';c', 'law')]), 'domain_kind', 'kind 写成 WNDB 符号'),
        (dict(sense_rows=[('thing', 'n', 'n', 0, 0, '', 1, 'k', 0)]),
         'sense_no_zero', '义项序号从 0 开始'),
        (dict(ant_rows=[('n', 1, 'thing', 'n', 999, 'nope')]),
         'ant_target_missing', '反义指向不存在的 synset'),
    ]
    for kw, kind, desc in cases:
        c = fresh(**kw)
        kinds = [k for k, *_ in bad_rows(c)]
        check(kind in kinds, '判据漏掉了「%s」，抓到的是 %r' % (desc, kinds))
        c.close()

    # ⚠ 反向约束：判据不能「只要不是空就算坏」。上面 6 类都在干净库上是 0 误报，
    # 但如果 bad_rows 被改成 `return [('x','y')]` 恒真，干净库那条就会红 ——
    # 这正是 §4 第一条断言的作用（假绿检验 H 项会验证它真的能红）。
    # 另外夹具不许选「本来就是极端值」的样本：这里测 ss_type 用 '1'（合法值是字母），
    # 不是拿 'n' 这种本来就合法的值去测。
    print('  判据自检：干净库 0 误报；6 类坏行（编码/空释义/未归一/kinds/序号/悬空反义）'
          '全部命中')


# ---------------------------------------------------------------- §5

def sec_api():
    says('§5 API 端到端（Flask 测试客户端，真走路由）')
    from web_api import app as flask_app

    oewn.set_oewn_db(DB)
    client = flask_app.test_client()

    r = client.get('/api/wordnet/status')
    check(r.status_code == 200, 'status 状态码 %s' % r.status_code)
    st = r.get_json()
    check(st.get('available') is True, 'status 必须报 available=True')
    check(st.get('size') == os.path.getsize(DB), 'status 的 size 必须是真库文件大小')
    check(set(st.get('domain_kinds') or {}) == DOMAIN_KINDS,
          'status 的 domain_kinds key 应是 topic/region/usage，实际 %r'
          % sorted(st.get('domain_kinds') or {}))
    check((st.get('stats') or {}).get('synsets') == 107519,
          'status 的 synsets 应是 107,519，实际 %r' % (st.get('stats') or {}).get('synsets'))

    r = client.get('/api/word/buy/wordnet')
    d = r.get_json()
    check(r.status_code == 200 and d['found'] is True, 'buy 应查到')
    # ★ 独立复算：守卫自己查库数义项，不调 oewn.get_word()
    c = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    n_expected = one(c, 'SELECT count(*) FROM sense WHERE word = ?', ('buy',))
    c.close()
    check(d['total'] == n_expected,
          'API 报 %r 个义项，守卫独立查库是 %r' % (d['total'], n_expected))

    # ★ offset 不许下发（跨版本会变；与 SentiWordNet 按 offset 对齐只中 0.005%）
    allowed = {'sense_key', 'pos', 'pos_label', 'ss_type', 'satellite', 'sense_no',
               'head', 'gloss', 'lemmas', 'examples', 'domains', 'antonyms'}
    for s in d['senses']:
        extra = set(s) - allowed
        check(not extra, '义项里多出字段 %r（不许下发 offset / 内部列）' % sorted(extra))
        check('off' not in s and 'offset' not in s, '义项里不许出现 offset')
    check(all(s.get('sense_key') for s in d['senses']), '每个义项都要有 sense_key')

    # 义项级反义：只在这条义项上
    v1 = [s for s in d['senses'] if s['pos'] == 'verb' and s['sense_no'] == 1]
    check(len(v1) == 1 and [a['word'] for a in v1[0]['antonyms']] == ['sell'],
          'API 也要给出 buy「购买」义项反义 = sell')

    # 形容词两套编号不能合并
    r2 = client.get('/api/word/cosy/wordnet')
    d2 = r2.get_json()
    ones = [s for s in d2['senses'] if s['sense_no'] == 1]
    check(len(ones) == 3, 'API 里 cosy 必须有 3 个义项序号 1（名词 1 + 卫星 2），实际 %d'
          % len(ones))
    check(len({(s['ss_type'], s['head']) for s in ones}) == 3,
          'API 里三个「义项 1」必须能互相区分（ss_type + head）')
    check(all(s['satellite'] in (True, False) for s in d2['senses']),
          'satellite 必须是布尔，不许是 None')

    # 查不到 —— 不许伪装成「没有义项」
    r3 = client.get('/api/word/zzznotaword/wordnet')
    d3 = r3.get_json()
    check(d3['found'] is False and d3['reason'] == 'not-found',
          '查不到应 found=False reason=not-found，实际 %r/%r'
          % (d3['found'], d3['reason']))
    check(d3['senses'] == [], '查不到时 senses 必须是空数组')

    # 截断必须报数
    r4 = client.get('/api/word/buy/wordnet?limit=2')
    d4 = r4.get_json()
    check(d4['total'] == 6 and d4['shown'] == 2 and d4['truncated'] is True,
          'limit=2 时应 total=6 shown=2 truncated=True，实际 %r/%r/%r'
          % (d4['total'], d4['shown'], d4['truncated']))

    # 缺库降级：available=False + db-missing，而不是 500
    oewn.set_oewn_db('/nonexistent/oewn.db')
    r5 = client.get('/api/word/buy/wordnet')
    d5 = r5.get_json()
    check(r5.status_code == 200, '缺库时状态码应是 200（降级不是错误），实际 %s'
          % r5.status_code)
    check(d5['available'] is False and d5['reason'] == 'db-missing',
          '缺库应 available=False reason=db-missing，实际 %r/%r'
          % (d5['available'], d5['reason']))
    check(d5['senses'] == [], '缺库时 senses 必须是空数组')
    r6 = client.get('/api/wordnet/status')
    check(r6.get_json()['available'] is False, '缺库时 status 的 available 应为 False')

    # 恢复，别污染后续（前端节不依赖，但保持干净）
    oewn.set_oewn_db(DB)
    print('  status / buy / cosy / not-found / limit 截断 / 缺库降级 全部按契约返回')


# ---------------------------------------------------------------- §6

def sec_frontend():
    says('§6 前端（模块暴露 / 模板文案 / 不存映射表）')
    mod = os.path.join(FRONT, 'js', 'wordnet-module.js')
    html = os.path.join(FRONT, 'index.html')
    css = os.path.join(FRONT, 'css', 'style.css')

    src = open(mod, encoding='utf-8').read()
    names = ['loadWordnet', 'resetWordnet', 'wordnetMatchesWord', 'wordnetAvailable',
             'wordnetFound', 'wordnetSenses', 'wordnetStats', 'wordnetEmptyReason',
             'wordnetTruncated', 'wordnetTotal', 'wordnetShown', 'wordnetSenseKey',
             'wordnetPosText', 'wordnetSenseNoText', 'wordnetHeadText',
             'wordnetAntText', 'wordnetHasContent', 'wordnetIdNote',
             'wordnetSenseNoNote']
    for n in names:
        check(src.count(n) >= 2, '前端名字 %s 出现次数 %d（应 ≥2：定义 + 导出）'
              % (n, src.count(n)))

    # 前端不许存映射表（铁律 12 / 规则 17）
    check('名词' not in src, '前端不许出现词性中文（应由接口 pos_label 下发）')
    check('主题领域' not in src and '使用地区' not in src,
          '前端不许出现领域类别中文（应由接口 domains[].kind_label 下发）')
    check('107519' not in src and '185129' not in src,
          '前端不许写死库规模（应由 stats 下发）')
    # 列表 key 必须用 sense_key，不许用 offset
    check('sense_key' in src, '列表 key 必须用 sense_key')
    check('s.off' not in src and 's.offset' not in src and 'offset:' not in src,
          '前端不许把 offset 当字段用（只能出现在解释「为什么不用」的注释里）')

    h = open(html, encoding='utf-8').read()
    # ⚠ 这里必须钉**界面上那句完整文案**，不能只查 '不做对齐' 四个字：
    # 模板 840 行的 HTML 注释里也有这四个字，删掉界面上那句守卫照样绿（V11.41 假绿 E 项踩过）。
    for frag in ('wordnet-module.js', 'wordnetSenses', 'wordnetPosText',
                 'wordnetSenseKey(s)', 'wordnetAntText(a)', 'wordnetTruncated',
                 '按词性并列、<b>不做对齐</b>', '两套体系', 'wordnetEmptyReason'):
        check(frag in h, 'index.html 缺 %r' % frag)
    check(h.count('🕸 词网义项') == 1, '应该只有一处词网义项块，实际 %d 处'
          % h.count('🕸 词网义项'))

    css_src = open(css, encoding='utf-8').read()
    for cls in ('.wordnet-hint', '.wordnet-sense', '.wordnet-pos', '.wordnet-gloss',
                '.wordnet-chip', '.wordnet-ant', '.wordnet-examples', '.wordnet-foot',
                '.wordnet-domain', '.wordnet-note'):
        check(cls in css_src, 'style.css 缺样式 %r' % cls)
    print('  19 个名字 / 模板 9 处锚点 / CSS 10 个类；前端不存词性与领域中文')


# ---------------------------------------------------------------- main

def main():
    conn = connect()
    if conn is None:
        print('缺库：%s（先跑 data_processing/build_oewn.py --apply --oewn <目录>）' % DB)
        return 2
    # ⚠ 必须把查询层指向本守卫测的库：否则 §3 走默认路径读真库，
    # 数据侧改坏只影响一半（V11.38 / V11.39 的教训）
    oewn.set_oewn_db(DB)
    try:
        sec_schema(conn)
        sec_invariants(conn)
    finally:
        conn.close()
    sec_index_plans()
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
