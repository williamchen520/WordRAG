#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""搭配网络（V11.36）守卫

为什么要有这个守卫：
搭配表是**统计产物**，它不会「报错」，只会给出看起来很像回事的错答案 ——
把 `take` 的搭配写成 `hetman`（真共现过 2 次，但是个生僻专名）、
或者把介词 `of` 塞进实词组、或者干脆把语料里的**词性标注**当成单词
（V11.36 之前 `word_freq` 里频次第一的「词」就是 `nn`，169,970 次）。
这些错法在界面上一个都不会红，只会静默给出错误的语感。

所以这里的断言必须**正反两面都有**：
  · 正向：`take` 的右侧实词里必须有 place / care / advantage；
  · 反向：`take` 的右侧实词里绝不能出现 `of` / `to`（介词归另一组），
          也不能出现 `nn` / `vbd` 这种词性标注串（它们根本不是词）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_collocations.py     # 6 节

设计原则（与前几个守卫一致）：
- 库的 DDL 与 meta **从真库读**，不手抄门槛数字。
- 全库不变量用**独立实现**复算（SQL 直查），不复用 `build_collocations.build_rows()`。
- 每条断言都同时有正反两面；「该红的会红」不算完，还要「不该红的不会红」。
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import brown_corpus  # noqa: E402
import collocation  # noqa: E402

DB = os.path.join(ROOT, 'data', 'collocations.db')
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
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
        return None
    return sqlite3.connect('file:%s?mode=ro' % DB, uri=True)


# ------------------------------------------------------------------ §1 词性权威
def sec_taxonomy():
    says('§1 词性权威（brown_corpus）自洽')
    # 实词与「介词/小品词」不许重叠：重叠意味着分组会打架
    overlap = brown_corpus.CONTENT_POS & {'in', 'rp', 'to'}
    check(not overlap, 'CONTENT_POS 与介词集合重叠：%s' % overlap)

    check(brown_corpus.norm_tag('np-tl') == 'np', 'np-tl 应归一成 np')
    check(brown_corpus.norm_tag('fw-jj') == 'jj', 'fw- 前缀应剥掉')
    check(brown_corpus.norm_tag('fw-at+nn-tl') == 'at', '复合标签应只取第一个（at+nn-tl → at）')
    check(brown_corpus.norm_tag('ber*-nc') == 'ber', '星号与 -nc 都应剥掉')
    check(brown_corpus.norm_tag('jj$-tl') == 'jj', '$ 与 -tl 都应剥掉')

    # POS_LABEL 必须覆盖所有能出现在搭配表里的词性 —— 否则界面上会露出英文标识符
    importable = brown_corpus.CONTENT_POS | {'in', 'rp', 'to'}
    missing = sorted(p for p in importable if not brown_corpus.pos_label(p))
    check(not missing, '这些词性没有中文标签，界面会露出英文：%s' % missing)
    check(brown_corpus.pos_label('zzz-not-a-tag') is None, '表外词性必须返回 None，不许猜')

    # 语料文件筛选：Brown 是 500 个；OANC 是 8,824 篇文档。
    # 本机默认数据包只有 OANC（13.7M token，覆盖比 Brown 高），没有 brown.zip
    # 时不能把「缺 Brown」当成「守卫跑不了」——按实际语料验它自己的筛选规则。
    if os.path.exists(brown_corpus.default_zip()):
        files = brown_corpus.corpus_files()
        check(len(files) == 500, '语料文件应为 500 个，实际 %d' % len(files))
        names = [n.rsplit('/', 1)[-1] for n in files]
        for bad in ('CONTENTS', 'cats.txt', 'README'):
            check(bad not in names, '元数据文件 %s 不该被当成语料' % bad)
    else:
        oanc = brown_corpus.default_oanc_zip()
        check(os.path.exists(oanc), 'OANC 语料也不存在：%s' % oanc)
        if os.path.exists(oanc):
            docs = brown_corpus.oanc_documents()
            check(len(docs) > 5000, 'OANC 文档数异常：%d' % len(docs))
            check(all(n.endswith('.txt') for n in docs), 'OANC 文档里混进了非 .txt')


# ------------------------------------------------------------------ §2 表结构
def sec_schema(conn):
    says('§2 表结构（DDL 从真库读）')
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    check('collocations' in tables, '缺 collocations 表')
    check('meta' in tables, '缺 meta 表（门槛必须随库一起存，否则代码里会写第二份）')

    cols = [r[1] for r in conn.execute('PRAGMA table_info(collocations)')]
    check(cols == ['word', 'side', 'colloc', 'count', 'pmi', 'pos', 'colloc_freq'],
          'collocations 列不对：%s' % cols)
    # colloc_freq 是「让守卫能独立复算 PMI」的前提，缺了就只能拿生成代码自证
    bad_cf = conn.execute('SELECT COUNT(*) FROM collocations '
                          'WHERE colloc_freq IS NULL OR colloc_freq <= 0').fetchone()[0]
    check(bad_cf == 0, '有 %d 行 colloc_freq 缺失/非正（PMI 就无从复核）' % bad_cf)
    check('targets' in tables, '缺 targets 表（没有它就无法验证共现次数 ≤ 两端频次）')
    tcols = [r[1] for r in conn.execute('PRAGMA table_info(targets)')]
    check(tcols == ['word', 'freq', 'pos'], 'targets 列不对：%s' % tcols)

    pk = [r[1] for r in conn.execute('PRAGMA table_info(collocations)') if r[5]]
    check(pk == ['word', 'side', 'colloc'], '主键应为 (word, side, colloc)，实际 %s' % pk)

    meta = dict(conn.execute('SELECT key, value FROM meta').fetchall())
    for k in ('window', 'min_count', 'min_target_freq', 'corpus', 'corpus_tokens', 'rows'):
        check(k in meta, 'meta 缺 %s' % k)
    n = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
    check(n == int(meta['rows']), 'meta 记的行数 %s 与实表 %d 不一致' % (meta['rows'], n))
    check(int(meta['window']) == 4, '窗口应为 4，实际 %s' % meta['window'])
    check(int(meta['min_count']) >= 2, 'min_count 至少 2（1 次的共现不是搭配）')
    # 语料规模：`is_word()` 过滤掉 `$1,000` / `80%` / `b-52` 之后真词 token ≈ 99.8 万
    # （未过滤时 1,013,319）。门槛设 90 万是为了「扫漏了半个语料库」时能红。
    check(int(meta['corpus_tokens']) > 900000,
          '语料规模应 >90 万真词词符，实际 %s' % meta['corpus_tokens'])
    print('  行数 %s / target %s / 语料 %s 词符'
          % (format(n, ','), format(int(meta['targets']), ','),
             format(int(meta['corpus_tokens']), ',')))
    return meta


# ------------------------------------------------------------------ §3 全库不变量
# ⚠️ 只能放「**不可能是英文单词**」的标签串。
# `at` 既是 Brown 的冠词标签、也是英文介词；`be` / `do` / `cd` / `pp` / `md` / `rb`
# 同理 —— 拿它们当泄漏判据会把真词判成噪声（第一版就是这么误报了 2,331 行 `at`）。
# 这也是「字符串上像不算证据」的又一个实例。
TAG_ONLY = frozenset((
    'nn', 'nns', 'np', 'nps', 'nr', 'nrs', 'jj', 'jjr', 'jjs', 'jjt',
    'vbd', 'vbg', 'vbn', 'vbz', 'ppss', 'pps', 'ppo', 'ppl', 'ppls',
    'rbr', 'rbt', 'wdt', 'wrb', 'wql', 'hvd', 'hvg', 'hvn', 'hvz',
    'bez', 'bedz', 'dod', 'doz', 'dti', 'dts', 'dtx', 'abn', 'abx',
))

# ⚠️ **2026-10-18 接 OANC 之后给上面这份清单开一个带证据的例外**：技术/政府文本里有
# 首字母缩写，正好长得跟 Brown 标签串一样。它们是真词，不是标签泄漏。
# 「字符串像标签」不等于「它是标签」（铁律 8），所以判据必须换证据 —— 用它们在
# **源语料里的原始大小写和词性**说话（`tests/measure_acronym_forms.py` 可重跑）：
#     nn  → 48 次里 45 次是 `NN`（93.8% 全大写），词性 NNP 45 / NN 3
#     np  → `NP` 83 / 共 87，词性 NNP 84
#     nr  → `NR` 140 / 共 163，词性 NNP 141
#     nrs → 11 次**全部**是 `NRs`（缩写 NR 的复数写法），词性 NNP 11
#     pps → `PPS` 30 / 共 33，词性 NNP 31
#     dod / dts / nps 同理（DOD / DTs / NPS）
# 所以不变量改成：**非缩写类的标签串必须为 0**；这几条单独报数，不再当泄漏。
ACRONYM_EVIDENCE = frozenset(('nn', 'np', 'nr', 'nrs', 'nps', 'dod', 'dts', 'pps'))


def _self_test_stopword(conn):
    """内建自测：造两个内存库，证明「纯标签串」判据不是空转。

    如果在真库上直接断言「没有 nn」，而判据本身写错了（比如把条件写成了
    永远为真的式子），这条断言会**静默通过** —— 这正是铁律「守卫不许空转还判绿」。
    所以先用两个手工库验证判据：甲（含 nn）必须判红，乙（不含）必须判绿。

    ⚠️ 自测必须用**真的那个** `TAG_ONLY`（而不是另抄一份标签表），
       否则「抄的那份能抓、真的那份抓不到」照样会全绿 —— 清单不许手抄第二份。
    """
    says('§3 全库不变量（先用两个手工库证明判据不是空转）')

    mem = sqlite3.connect(':memory:')
    mem.execute('CREATE TABLE c (word TEXT, side TEXT, colloc TEXT, count INT, pmi REAL, pos TEXT)')
    mem.executemany('INSERT INTO c VALUES (?,?,?,?,?,?)', [
        ('take', 'R', 'place', 34, 3.6, 'nn'),
        # ⚠️ 注入样例**不许用豁免名单里的串**：`nn` 现在是「技术缩写 NN」的合法形式，
        # 拿它当「必须抓到」的样例，豁免一开这条自测就永远抓不到 —— 判据空转还判绿。
        # 换成不在豁免名单里的真标签串。
        ('take', 'R', 'jjt', 9, 5.0, 'jjt'),    # ← 纯标签串，必须被抓
        ('take', 'R', 'nn', 8, 4.0, 'nn'),      # ← 缩写类，**按现状不该被抓**
    ])
    con_ok = conn.execute('SELECT 1').fetchone() is not None
    tw = TAG_ONLY - ACRONYM_EVIDENCE
    leak_bad = [r[0] for r in mem.execute('SELECT colloc FROM c') if r[0] in tw]
    check(leak_bad == ['jjt'], '内建自测甲：含 jjt 的库应判出 1 条，实际 %s' % leak_bad)
    # 反向约束：豁免名单确实生效（否则「没抓到」可能是判据压根没跑，而不是豁免起效了）
    exc = [r[0] for r in mem.execute('SELECT colloc FROM c')
           if r[0] in ACRONYM_EVIDENCE]
    check(exc == ['nn'], '内建自测甲-反：缩写类的 nn 应不在判据里（豁免生效），实际 %s'
          % exc)

    mem.execute('DELETE FROM c WHERE colloc = ?', ('jjt',))
    mem.execute('DELETE FROM c WHERE colloc = ?', ('nn',))
    leak_good = [r[0] for r in mem.execute('SELECT colloc FROM c') if r[0] in tw]
    check(leak_good == [], '内建自测乙：干净库应判出 0 条，实际 %s' % leak_good)
    mem.close()
    check(con_ok, '真库连接不可用')


_SQL_LONELY_NT = "SELECT COUNT(*) FROM %s WHERE colloc = 'n''t'"


def _self_test_cleanup():
    """V11.42 内建自测：证明「PTB 清洗规则」的判据不是空转。

    理由同 §3：真库清洗后 `n't` 本来就是 0 行，所以「`n't` 的行数为 0」这条断言
    **在判据写坏时照样会绿** —— 典型的「空转还判绿」。所以先用手工库验判据。

    ⚠️ **必须与真库断言共用同一条 SQL**（`_SQL_LONELY_NT`，底下 `sec_invariants` 也在用）：
    如果两边各写一份，改坏真的那份时自测照样全绿，反向约束就失效了 —— 这跟
    「名单不许手抄第二份」是同一条规矩。

    三条依次是：
      乙 干净库必须判 0（证明没瞎报）；
      甲 注入孤立 `n't` 必须判 1（证明判据在干活）；
      **丙** 注入 `don't` **不许**被算成孤立 `n't` —— 这条专治「把判据写成
      `LIKE '%n''t'`」。那种写法会命中库里 `don't` 1,597 / `doesn't` 1,041 /
      `didn't` 880 这些**合法词**，而且**在真库上照样红不了**（它只会多报、不会漏报），
      只有自测能抓住。我第一版就写成那样，被它自己的自测判红了 5,245 行。
    """
    says('§3b 清洗规则判据自测（先用手工库证明不是空转）')
    mem = sqlite3.connect(':memory:')
    mem.execute('CREATE TABLE x (colloc TEXT)')

    def count_nt():
        return mem.execute(_SQL_LONELY_NT % 'x').fetchone()[0]

    mem.execute("INSERT INTO x VALUES ('place')")
    check(count_nt() == 0, '清洗自测乙：干净库应判 0 条孤立 n\'t，实际 %s' % count_nt())
    mem.execute("INSERT INTO x VALUES ('n''t')")
    check(count_nt() == 1, '清洗自测甲：含 n\'t 的库应判出 1 条，实际 %s' % count_nt())
    mem.execute("INSERT INTO x VALUES ('don''t')")
    check(count_nt() == 1,
          '清洗自测丙：don\'t 是合并产物，不许被算成孤立 n\'t（判据不许写成 LIKE '
          '\'%%n\'\'t\'），实际 %s' % count_nt())
    # 单字母上界：注入一批碎片后上界断言必须会失效（证明它是有约束力的，不是装饰）
    single = mem.execute('SELECT COUNT(*) FROM x WHERE LENGTH(colloc) = 1').fetchone()[0]
    check(single == 0, '清洗自测丁：这三条都不是单字母，实际 %d' % single)
    mem.close()


def sec_invariants(conn, meta):

    bad_side = conn.execute(
        "SELECT COUNT(*) FROM collocations WHERE side NOT IN ('L','R')").fetchone()[0]
    check(bad_side == 0, 'side 只能是 L/R，越界 %d 行' % bad_side)

    # 纯标签串不许混进搭配词或 target（旧实现就是这么把 nn 当词的）
    tags = sorted(TAG_ONLY - ACRONYM_EVIDENCE)
    marks = ','.join('?' * len(tags))
    leak = conn.execute('SELECT COUNT(*) FROM collocations WHERE colloc IN (%s)'
                        % marks, tags).fetchone()[0]
    check(leak == 0, '搭配词里混进了 %d 行词性标注串（nn/vbd/…）' % leak)
    # 缩写类的**必须报数** —— 它们不是泄漏，但数量也不能悄悄涨（真泄漏会涨上来）
    amarks = ','.join('?' * len(ACRONYM_EVIDENCE))
    acr = dict(conn.execute('SELECT colloc, COUNT(*) FROM collocations '
                            'WHERE colloc IN (%s) GROUP BY colloc' % amarks,
                            sorted(ACRONYM_EVIDENCE)).fetchall())
    if acr:
        print('  已知非泄漏的首字母缩写（见注释里 ACRONYM_EVIDENCE 的证据）：%s'
              % ', '.join('%s=%d' % (k, acr[k]) for k in sorted(acr)))
    check(sum(acr.values()) <= 500,
          '看起来像标签串的缩写行数 %d 超过 500，需要重跑 measure_acronym_forms.py '
          '确认它们还是原来的那批' % sum(acr.values()))
    leak2 = conn.execute('SELECT COUNT(*) FROM collocations WHERE word IN (%s)'
                         % marks, tags).fetchone()[0]
    check(leak2 == 0, 'target 里混进了 %d 行词性标注串' % leak2)
    leak3 = conn.execute('SELECT COUNT(*) FROM targets WHERE word IN (%s)'
                         % marks, tags).fetchone()[0]
    check(leak3 == 0, 'targets 表里混进了 %d 行词性标注串' % leak3)

    # 形态：带数字的不是词（`$1,000` / `b-52` / `80%` / `3,000-foot`）
    shapes = [r[0] for r in conn.execute('SELECT DISTINCT colloc FROM collocations')]
    bad_shape = [w for w in shapes if not brown_corpus.is_word(w)]
    check(not bad_shape, '这些搭配词不是词形（含数字/标点）：%s' % bad_shape[:8])
    bad_t = [r[0] for r in conn.execute('SELECT word FROM targets')]
    bad_t = [w for w in bad_t if not brown_corpus.is_word(w)]
    check(not bad_t, '这些 target 不是词形：%s' % bad_t[:8])

    # 词性必须在允许范围（实词 + 介词/小品词），别的词性不该入库
    allowed = sorted(brown_corpus.CONTENT_POS | {'in', 'rp', 'to'})
    bad_pos = conn.execute('SELECT COUNT(*) FROM collocations WHERE pos NOT IN (%s)'
                           % ','.join('?' * len(allowed)), allowed).fetchone()[0]
    check(bad_pos == 0, '有 %d 行 pos 不在允许范围（实词 + in/rp/to）' % bad_pos)

    # 次数门槛与 PMI 有限性
    mn = int(meta['min_count'])
    under = conn.execute('SELECT COUNT(*) FROM collocations WHERE count < ?',
                         (mn,)).fetchone()[0]
    check(under == 0, '有 %d 行 count < meta.min_count=%d' % (under, mn))
    weird = conn.execute('SELECT COUNT(*) FROM collocations '
                         'WHERE pmi != pmi OR pmi < -30 OR pmi > 40').fetchone()[0]
    check(weird == 0, '有 %d 行 pmi 是 NaN 或离谱' % weird)

    # 每组 (word, side) 里 colloc 唯一 —— 主键保证，但要防「主键建错」
    dup = conn.execute('SELECT COUNT(*) FROM (SELECT word, side, colloc, COUNT(*) c '
                       'FROM collocations GROUP BY word, side, colloc HAVING c > 1)').fetchone()[0]
    check(dup == 0, '有 %d 组 (word, side, colloc) 重复' % dup)

    # 空值 / 带空白：`' take'` 这种行查不出错，但会让查询永远命中不到
    # （这里是替代旧写法 `GROUP BY word, side HAVING COUNT(*) = 0` —— GROUP BY
    #  永远不会产出 count=0 的组，那条断言恒真，属于「空转还判绿」。）
    blank = conn.execute("SELECT COUNT(*) FROM collocations "
                         "WHERE word = '' OR colloc = '' OR side = '' OR pos = '' "
                         "OR word != TRIM(word) OR colloc != TRIM(colloc)").fetchone()[0]
    check(blank == 0, '有 %d 行含空串或首尾空白（查询命中不到）' % blank)

    # ---- V11.42 清洗规则的两条不变量（先有不变量，假绿才有东西可验）----
    # ① PTB 会把 `don't` 切成 `do` + `n't`，而 `n't` 的形状恰好过得过 `is_word()`。
    #    V11.42 在建库时把这类 clitic **合并回前一个 token**（还原成 Brown 的形状），
    #    所以库里一个都不许剩。改回旧行为会一次性回来 5,006 行。
    #    ⚠️ 只能判**精确等于 `n't`**。写成 `LIKE '%n''t'` 会把 `don't`(1,597) /
    #    `doesn't`(1,041) / `didn't`(880) 这些**合法完整词**一起误判 —— 它们是 R1 合并
    #    之后的产物，正是想要的东西。（我第一版就写错成 LIKE，被自己判红 5,245 行。）
    clit = conn.execute(_SQL_LONELY_NT % 'collocations').fetchone()[0]
    check(clit == 0, '搭配词里混进了 %d 行被切开的否定附属词（孤立的 n\'t，应已合并）' % clit)
    # 反向：合并产物必须真的在库里 —— 不许「为了清零而把整批词都丢了」
    merged_n = conn.execute("SELECT COUNT(*) FROM collocations WHERE word = 'don''t' "
                            "OR colloc = 'don''t'").fetchone()[0]
    check(merged_n >= 100,
          'don\'t 的合并产物只剩 %d 行 —— 像是把整批带撇号的词都丢了' % merged_n)
    print('   合并产物：don\'t 相关 %s 行（Brown 口径计入 `don\'t`，OANC 侧合并后不该消失）'
          % format(merged_n, ','))
    # ② 缩写残渣（`U.S.` / `P.S.` / `e.g.` / `’s` 切剩的单字母）按**字符邻接**清洗掉了。
    #    剩下来的（`P & G` / `a k a` / `T cells`）形态上与真词 `a`/`I` 无法区分，
    #    字符邻接那条判据到这里就失效了 —— V11.43 起**按名单删干净**
    #    （`data_processing/clean_collocations_single_letter.py`，默认干跑 + 逐行 md5 校验）。
    #    代价实测是 0：这个库里 a/I **一条都没有**（Brown 标 `at`、OANC 标 `DT`，
    #    都进不了内容词的 target/colloc 名单），所以这里钉的是 0，不是上界。
    single_rows = conn.execute(
        'SELECT COUNT(*) FROM collocations WHERE LENGTH(colloc) = 1').fetchone()[0]
    single_targets = conn.execute(
        'SELECT COUNT(*) FROM collocations WHERE LENGTH(word) = 1').fetchone()[0]
    check(single_rows == 0,
          '单字母搭配词还剩 %d 行 —— 应已按名单删干净' % single_rows)
    check(single_targets == 0,
          '单字母 target 还剩 %d 行 —— target 侧是同一批对的镜像，也该删干净'
          % single_targets)
    # 反向约束：**删干净 ≠ 把单字母词都删了**。真词 a/I 一条都不该有；
    # 一旦哪天真的冒出来，说明词性过滤改了，那时「按名单删」就不再代价为 0，
    # 必须先停手（清理脚本自己也验这一条，两处共用同一个判据）。
    ai_rows = conn.execute(
        "SELECT COUNT(*) FROM collocations WHERE colloc IN ('a', 'i') "
        "OR word IN ('a', 'i')").fetchone()[0]
    check(ai_rows == 0, '真词 a/I 冒出来 %d 行 —— 词性过滤可能被改坏了' % ai_rows)
    # 删行是改了数据的，必须写进 meta（守卫 §1 拿它对账）
    cleaned = meta.get('cleaned_single_letter_rows')
    check(cleaned is not None and int(cleaned) >= 0,
          'meta 没记 cleaned_single_letter_rows（删了行不记账 = 说不清来源）')
    print('   单字母行已按名单删干净（meta 记：删行 %s / 删 target %s）'
          % (cleaned, meta.get('cleaned_single_letter_targets')))

    n_words = conn.execute('SELECT COUNT(DISTINCT word) FROM collocations').fetchone()[0]
    check(n_words > 8000, '覆盖的词太少（%d），门槛可能被改坏了' % n_words)
    print('  覆盖 %s 个词 / %s 行' % (format(n_words, ','),
                                      format(conn.execute('SELECT COUNT(*) FROM collocations')
                                             .fetchone()[0], ',')))

    # ---- targets 表与 collocations 对得上 ----
    # ⚠️ 集合先算一次。第一版写成 `[w for w in tmap if w not in {… 子查询 …}]`，
    #    于是每 11,282 个词各跑一次 DISTINCT 全表扫（11,282 × 149,123 行）——
    #    脚本「卡住」而不是「失败」，比报错更难查。
    tmap = dict(conn.execute('SELECT word, freq FROM targets').fetchall())
    covered = {r[0] for r in conn.execute('SELECT DISTINCT word FROM collocations')}
    orphan = sorted(covered - set(tmap))
    check(not orphan, '这些 target 不在 targets 表里：%s' % orphan[:8])
    mtf = int(meta['min_target_freq'])
    low = sorted(w for w, f in tmap.items() if f < mtf)
    check(not low, 'targets 里有频次 < %d 的词：%s' % (mtf, low[:8]))

    # targets 里有词一条搭配都没有是**正常的**（它所有共现都 < min_count），
    # 但必须报数：这不是「隐藏」，而是「哪些词查不到」。第一版把这里写成
    # 「targets 里一条都没有的词 = 0」，等于要求每个 target 至少有一条搭配，
    # 那是数据依赖的假设，不是不变量。
    empty_t = sorted(w for w in tmap if w not in covered)
    print('  targets %s 个，其中 %s 个没有任何搭配（共现均 < min_count=%s）'
          % (format(len(tmap), ','), format(len(empty_t), ','), meta['min_count']))
    check(len(empty_t) < len(tmap) * 0.1,
          '无搭配 target 占 %d/%d（超过 10%%），说明 min_count 或窗口被改坏了'
          % (len(empty_t), len(tmap)))

    # ---- 独立复算三条统计不变量（不复用 build_collocations 的代码）----
    n_tok = int(meta['corpus_tokens'])
    win = int(meta['window'])
    import math
    bad_cnt = chk = 0
    worst = None
    for w, col, cnt, pmi_v, cf in conn.execute(
            'SELECT word, colloc, count, pmi, colloc_freq FROM collocations'):
        fa = tmap.get(w, 0)
        # ① 上界：共现次数不可能超过 min(两端频次) × 2W。
        # ⚠️ 「共现次数 ≤ 任一端频次」这个直觉是**错的**：一个 b token 可以同时落进
        #    好几个 a 的窗口里，所以 count 允许大于 freq[b]。第一版就是这么把
        #    121 行判成了坏数据（例：af/heterozygous count=3 而 heterozygous 只出现 2 次）。
        #    真正的硬上界是「成对计数 ≤ 该端频次 × 窗口内最多邻居数」。
        if cnt > min(fa, cf) * 2 * win:
            bad_cnt += 1
            if worst is None:
                worst = (w, col, cnt, fa, cf)
        # ② PMI 必须能从 (count, fa, fb, N, W) 重算出来
        exp = math.log((cnt / float(n_tok * 2 * win)) /
                       ((fa / float(n_tok)) * (cf / float(n_tok))), 2)
        if abs(exp - pmi_v) > 0.01:
            chk += 1
    check(bad_cnt == 0, '共现次数超过 min(两端频次)×2W 的 %d 行，例：%s' % (bad_cnt, worst))
    check(chk == 0, '有 %d 行 PMI 与 (count, 两端频次, N, 窗口) 算不出来的一致值' % chk)

    # ③ 每个 target 的某侧搭配次数之和，不能超过该词频次 × 2W
    over = []
    for w, s, tot in conn.execute('SELECT word, side, SUM(count) FROM collocations '
                                  'GROUP BY word, side'):
        if tot > tmap.get(w, 0) * 2 * win:
            over.append((w, s, tot, tmap.get(w, 0)))
    check(not over, '有 %d 组「单侧共现总和」超过 词频×2W：%s' % (len(over), over[:3]))


# ------------------------------------------------------------------ §4 真实词
def sec_real_words(conn):
    says('§4 真实词的搭配（正向 + 反向）')

    def get(word, side):
        """{(colloc, pos): count} —— 按词形取，别拿字符串去 in 一个 tuple 键的字典。"""
        return {(r[0], r[1]): r[2] for r in conn.execute(
            'SELECT colloc, pos, count FROM collocations WHERE word=? AND side=?',
            (word, side))}

    def names(d):
        return {k[0] for k in d}

    content_pos = brown_corpus.CONTENT_POS

    r = get('take', 'R')
    for want in ('place', 'care', 'advantage'):
        check(want in names(r), 'take 的右侧实词缺 %s' % want)
    cnt_place = r.get(('place', 'nn'), 0)
    check(cnt_place >= 30, 'take → place 的共现次数应 ≥30，实际 %s' % cnt_place)
    # 反向：这三个必须是实词词性，不能被当成介词
    for want in ('place', 'care', 'advantage'):
        pos_ok = [p for (c, p) in r if c == want and p in content_pos]
        check(pos_ok, '%s 的词性不在实词集合里（实为 %s）'
              % (want, [p for (c, p) in r if c == want]))

    r2 = get('set', 'R')
    for want in ('aside', 'forth'):
        check(want in names(r2), 'set 的右侧实词缺 %s' % want)

    l = get('bank', 'L')
    # Brown 版里有 Export-Import Bank；OANC 版里没有这条，但 West Bank 在。
    # 两个语料各有一个真实专名搭配即可，不把 Brown 的搭配当成唯一事实。
    check('export-import' in names(l) or 'west' in names(l),
          'bank 的左侧应含 export-import 或 west（Export-Import / West Bank）')

    # 反向：介词必须真的被单独收着（否则「实词组」会把它们当词）
    fn = conn.execute("SELECT colloc, count FROM collocations WHERE pos='in' "
                      "AND side='R' AND word='take' ORDER BY count DESC LIMIT 1").fetchone()
    check(fn is not None, 'take 的右侧应有介词（of/to/in 之类）')
    if fn:
        print('  take 右侧最高频介词：%s(%d)' % (fn[0], fn[1]))


# ------------------------------------------------------------------ §5 API
def sec_api():
    says('§5 API 端到端（Flask 测试客户端，真走路由）')
    from web_api import app as flask_app
    client = flask_app.test_client()

    r = client.get('/api/word/take/collocations?limit=3')
    check(r.status_code == 200, '接口状态码 %s' % r.status_code)
    d = r.get_json()
    for k in ('word', 'available', 'found', 'left', 'right', 'stats'):
        check(k in d, '响应缺字段 %s' % k)

    st = d['stats']
    check(st['window'] == 4, 'stats.window 应为 4，实际 %s' % st['window'])
    check(st['min_count'] >= 2, 'stats.min_count 应 ≥2')
    check(st['corpus_tokens'] > 900000, 'stats.corpus_tokens 应 >90 万真词词符')
    check(st['shown'] <= st['pairs_total'] + st['dropped_low_pmi'],
          'shown(%s) 比总对数还多' % st['shown'])

    # limit 必须真的生效，且「隐藏」必须能被算出来
    r2 = client.get('/api/word/take/collocations?limit=2')
    d2 = r2.get_json()
    n2 = (len(d2['left']['content']) + len(d2['left']['function'])
          + len(d2['right']['content']) + len(d2['right']['function']))
    check(n2 <= 8, 'limit=2 时每侧每组最多 2 条（共 ≤8），实际 %d' % n2)
    check(d2['stats']['pairs_total'] == st['pairs_total'],
          'limit 不该改变总条数（它是显示上限，不是过滤）')

    # 分组：content / function 必须与 pos 对得上（反向约束）
    for side in ('left', 'right'):
        for grp, items in d[side].items():
            if grp.endswith('_total'):
                continue
            for it in items:
                is_content = it['pos'] in brown_corpus.CONTENT_POS
                check((grp == 'content') == is_content,
                      '%s.%s 里混进了 pos=%s 的 %s' % (side, grp, it['pos'], it['word']))
                check(it.get('pos_label'), '%s 没有中文词性标签（界面会露英文）' % it['word'])

    # 缺库降级：把路径指到不存在的文件，必须 available=false 而不是抛异常
    collocation.set_colloc_db('/nonexistent/collocations.db')
    r3 = client.get('/api/word/take/collocations')
    d3 = r3.get_json()
    check(r3.status_code == 200, '缺库时不该 500，实际 %s' % r3.status_code)
    check(d3['available'] is False, '缺库时 available 应为 false')
    check(d3['reason'] == 'db-missing', '缺库时 reason 应为 db-missing，实际 %s' % d3['reason'])
    check(d3['left']['content'] == [] and d3['right']['function'] == [],
          '缺库时两侧都应是空列表（模板要能直接渲染）')
    collocation.set_colloc_db(DB)

    # 恢复后必须又能取到（证明上一步是「临时改路径」而不是把状态改坏）
    d4 = client.get('/api/word/take/collocations?limit=2').get_json()
    check(d4['found'] is True, '恢复路径后应重新取到数据')

    # 大小写与空白：接口自己 lower/strip，不该依赖调用方
    d5 = client.get('/api/word/TAKE/collocations?limit=2').get_json()
    check(d5['word'] == 'take' and d5['found'] is True, 'TAKE 应等价于 take')


# ------------------------------------------------------------------ §6 前端契约
def _code_only(src):
    """去掉注释再查。

    `// 各分「实词」与「介词·小品词」两组` 是**文档**，不是「前端存了一份词性表」；
    第一版没去注释，把这条说明误报成了两条违规。要查的是代码里有没有第二份表。
    """
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    return re.sub(r'//[^\n]*', '', src)


def sec_frontend():
    says('§6 前端契约（源码级）')
    html = open(os.path.join(FRONT, 'index.html'), encoding='utf-8').read()
    js_raw = open(os.path.join(FRONT, 'js', 'collocation-module.js'), encoding='utf-8').read()
    js = _code_only(js_raw)
    app = open(os.path.join(FRONT, 'js', 'app.js'), encoding='utf-8').read()

    # 模板必须引用这些名字（漏一个 = 整站白屏）
    for name in ('collocLeft', 'collocRight', 'collocStats', 'collocEmptyReason',
                 'collocHidden', 'collocStrength', 'collocError'):
        check(name in html, '模板里没有用到 %s' % name)
    check('collocStats.min_count' in html, '模板必须把「门槛」显示出来')
    check('collocStats.corpus_tokens' in html, '模板必须显示语料规模')
    check('db-missing' in html or 'collocEmptyReason' in html,
          '模板必须区分「库没建」与「词没有搭配」')

    # 前端不许自己存阈值 / 词性中文表（铁律 12）。
    # 注意只能查**具体数值**：模块里有一个「字段缺失时的默认对象」，
    # 里面写的是 `window: 0` / `min_count: 0`（占位 0 不是阈值），
    # 第一版查 `min_count: ` 就把这个默认对象误判成了「前端存了一份门槛」。
    for bad in ('window: 4', 'min_count: 2', 'CONTENT_MIN_PMI', '0.9? 3', "'nn'"):
        check(bad not in js, '前端模块里出现了不该有的表/阈值：%s' % bad)
    for cn in ('名词', '动词', '形容词', '介词', '小品词'):
        check(cn not in js, '前端模块里出现了中文词性标签「%s」（应由接口下发）' % cn)
    check('pos_label' in js or 'pos_label' in html, '词性中文标签必须来自后端')

    # 模块必须被 app.js 合并（否则名字不进 return，模板报 undefined）
    check('...collocationModule' in app, 'app.js 必须把 collocationModule 展开进 return')
    check('createCollocationModule' in app, 'app.js 没有创建 collocation 模块')
    check('loadCollocations' in app, '搜索成功后必须触发搭配查询')
    check("js/collocation-module.js" in html, 'index.html 没有加载 collocation-module.js')

    # 顺序：模块脚本必须在 app.js 之前
    i_mod = html.index('js/collocation-module.js')
    i_app = html.index('js/app.js')
    check(i_mod < i_app, 'collocation-module.js 必须在 app.js 之前加载')


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    # 搭配库可以建在 Brown 或 OANC 上；本机默认只有 OANC。
    # 不再硬性要求 brown.zip —— 那是「测试要的语料」，不是「产品需要的语料」。
    conn = connect()
    sec_taxonomy()
    if conn is None:
        FAIL.append('搭配库不存在：%s（先跑 data_processing/build_collocations.py --apply）' % DB)
        meta = None
    else:
        meta = sec_schema(conn)
        _self_test_stopword(conn)
        _self_test_cleanup()
        sec_invariants(conn, meta)
        sec_real_words(conn)
    sec_api()
    sec_frontend()
    if conn is not None:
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
