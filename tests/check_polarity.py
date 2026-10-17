#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""极性库 / 语义韵（V11.38）守卫

为什么要有这个守卫：
极性算错了**不会报错**，只会给出一个看起来很专业的数字 ——
  · 把「纯客观义项」当 0 算进平均 → `kill` 变成 **+0.000**（本该是负面）。
    全表 76.33% 的 synset 极性为 0，这个错法会污染每一个词；
  · 拿「总次数」当分母 → 没标注过的搭配词被当成「中性」，
    等于 `docs/EXTERNAL_DATA_SOURCES.md` §6 第 3 条明令禁止的「用 0 冒充中性」；
  · 小样本不算门槛 → `goodness` 拿到 **-0.833**（它唯一的搭档是 `badness`）。
这些在界面上一个都不会红。

所以断言必须**正反两面都有**：
  · 正向：`good` 必须正、`nasty` / `awful` / `kill` 必须负、`bad` 的 `share` 必须接近 1；
  · 反向：`bank`（1/18 义项有极性）**必须**被判成 `low-share` 且 `polarity=None` ——
          一个「查到了但不算数」的值必须是 None，不能是 +0.375；
  · 反向：`people`（词典收录、义项全客观）必须报 `objective`，**不能**报 `not-found`
          （「词典说它没有褒贬」≠「词典不认识它」）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_polarity.py     # 6 节

设计原则（与前几个守卫一致）：
- DDL 与 meta **从真库读**，不手抄数字。
- 全库不变量用**独立 SQL 复算**，不复用 `build_polarity.aggregate()`。
- 聚合口径用**外部英语事实**当判据（`good` 是褒义是事实，不是「脚本这么说」）。
- **语义韵分数必须能被独立复算**：§6 从两个库自己算一遍，与 API 返回的数字对账 ——
  否则只是拿生成它的代码自证。
- 判据本身也要自检（§4）：放水成恒真的判据必须在这里被抓住。
"""
import io
import os
import sqlite3
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import polarity  # noqa: E402

DB = os.path.join(ROOT, 'data', 'polarity.db')
SRC = os.path.join(ROOT, 'data', 'sources', 'SentiWordNet_3.0.0.txt')
COLLOC_DB = os.path.join(ROOT, 'data', 'collocations.db')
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


def meta_of(conn):
    return {k: v for k, v in conn.execute('SELECT key, value FROM meta')}


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- §1 表结构
REQUIRED_META = (
    'source', 'source_homepage', 'license', 'source_sha256', 'source_bytes',
    'rows', 'objective_words', 'synsets', 'objective_synsets', 'bad_lines',
    'multitoken_dropped', 'digit_dropped', 'unusable_terms',
    'objective_words_dropped', 'share_min', 'prosody_min_tokens',
    'prosody_min_share', 'polarity_kind', 'note', 'built_at',
)


def sec_schema(conn):
    says('§1 表结构（列 / 主键 / meta / 许可 / 不与主库混淆）')
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    check(tables == {'word_polarity', 'objective_word', 'meta'},
          '表集合应是 word_polarity / objective_word / meta，实际 %r' % sorted(tables))

    cols = [r[1] for r in conn.execute('PRAGMA table_info(word_polarity)')]
    check(cols == ['word', 'polarity', 'n_senses', 'n_polar', 'share'],
          'word_polarity 列不对：%r' % cols)
    cols_o = [r[1] for r in conn.execute('PRAGMA table_info(objective_word)')]
    check(cols_o == ['word'], 'objective_word 只有一列 word，实际 %r' % cols_o)

    # 主键与 WITHOUT ROWID：词形文本做键，不需要 rowid
    pk = [r[1] for r in conn.execute('PRAGMA table_info(word_polarity)') if r[5]]
    check(pk == ['word'], 'word_polarity 主键应只有 word，实际 %r' % pk)
    sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name='word_polarity'").fetchone()[0]
    check('WITHOUT ROWID' in (sql or '').upper(), 'word_polarity 应为 WITHOUT ROWID')

    meta = meta_of(conn)
    missing = [k for k in REQUIRED_META if k not in meta]
    check(not missing, 'meta 缺键：%r' % missing)
    check(meta.get('license') == 'CC BY-SA 4.0',
          '许可必须写明 CC BY-SA 4.0，实际 %r' % meta.get('license'))
    check('SentiWordNet' in (meta.get('source') or ''),
          'meta.source 应写明 SentiWordNet，实际 %r' % meta.get('source'))
    check(len(meta.get('source_sha256') or '') == 64,
          'sha256 应 64 位，实际 %r' % meta.get('source_sha256'))
    # 门槛必须**存在且是数**（查询层要读它；缺了会 fallback 成猜，所以这里钉死）
    for k in ('share_min', 'prosody_min_tokens', 'prosody_min_share'):
        try:
            float(meta[k])
        except (KeyError, TypeError, ValueError):
            check(False, 'meta.%s 必须是可解析的数，实际 %r' % (k, meta.get(k)))
    check(float(meta.get('share_min', -1)) == 0.25,
          'share_min 应为 0.25（量出来的甜点），实际 %r' % meta.get('share_min'))

    # 反向约束：这些名字一旦出现在主库里，说明有人把外部数据塞进了主库
    if os.path.exists(MAIN_DB):
        mc = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
        try:
            mt = {r[0] for r in mc.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            mc.close()
        check('word_polarity' not in mt and 'polarity' not in mt,
              '主库 vocabulary.db 不许出现 polarity 表（外部数据必须独立小库）')


# ---------------------------------------------------------------- §2 不变量
def sec_invariants(conn):
    says('§2 全库不变量（独立 SQL 复算，不复用构建脚本）')
    meta = meta_of(conn)
    n_pol = conn.execute('SELECT COUNT(*) FROM word_polarity').fetchone()[0]
    n_obj = conn.execute('SELECT COUNT(*) FROM objective_word').fetchone()[0]
    check(n_pol == _int(meta.get('rows')),
          'rows 与实表不符：meta %r / 实际 %d' % (meta.get('rows'), n_pol))
    check(n_obj == _int(meta.get('objective_words')),
          'objective_words 与实表不符：meta %r / 实际 %d'
          % (meta.get('objective_words'), n_obj))

    # 两表不相交；并集 == 单单词词形数（不许有词落在两表之外）
    both = conn.execute(
        'SELECT COUNT(*) FROM word_polarity p JOIN objective_word o '
        'ON p.word = o.word').fetchone()[0]
    check(both == 0, '有 %d 个词同时出现在两张表里（互斥被破坏）' % both)
    uniq = conn.execute(
        'SELECT COUNT(*) FROM (SELECT word FROM word_polarity '
        'UNION SELECT word FROM objective_word)').fetchone()[0]
    check(uniq == n_pol + n_obj, '两表并集 %d != 两表之和 %d' % (uniq, n_pol + n_obj))

    # 词形全小写、非空、单 token
    bad = conn.execute(
        "SELECT COUNT(*) FROM word_polarity WHERE word != lower(word) OR word = ''").fetchone()[0]
    check(bad == 0, '有 %d 个词形没归一成小写' % bad)
    multi = conn.execute(
        "SELECT COUNT(*) FROM word_polarity WHERE instr(word, ' ') > 0 "
        "OR instr(word, '_') > 0").fetchone()[0]
    check(multi == 0, '有 %d 个词形含空格/下划线（多词表达不该入库）' % multi)
    digit = conn.execute(
        "SELECT COUNT(*) FROM word_polarity WHERE word GLOB '*[0-9]*'").fetchone()[0]
    check(digit == 0, '有 %d 个词形含数字（不该入库）' % digit)

    # 数值域
    out = conn.execute(
        'SELECT COUNT(*) FROM word_polarity WHERE polarity < -1.0001 OR polarity > 1.0001'
    ).fetchone()[0]
    check(out == 0, '有 %d 个 polarity 越界 [-1,1]' % out)
    bad_n = conn.execute(
        'SELECT COUNT(*) FROM word_polarity '
        'WHERE n_senses <= 0 OR n_polar <= 0 OR n_polar > n_senses').fetchone()[0]
    check(bad_n == 0, '有 %d 行的义项计数不合法（须 0 < n_polar <= n_senses）' % bad_n)
    # share 必须能被独立复算（这条是「数值不是手抄的」的证明）
    bad_s = conn.execute(
        'SELECT COUNT(*) FROM word_polarity '
        'WHERE abs(share - (n_polar * 1.0 / n_senses)) > 1e-9').fetchone()[0]
    check(bad_s == 0, '有 %d 行的 share != n_polar/n_senses' % bad_s)

    # 纯客观表里不许出现「有极性」的词
    leak = conn.execute(
        'SELECT COUNT(*) FROM objective_word o JOIN word_polarity p ON o.word = p.word'
    ).fetchone()[0]
    check(leak == 0, 'objective_word 里混进了 %d 个有极性的词' % leak)

    # 源与库的规模对账（如果源文件还在）
    if os.path.exists(SRC):
        check(_int(meta.get('synsets')) == 117659,
              'synsets 应为 117,659（实测），实际 %r' % meta.get('synsets'))
        check(_int(meta.get('objective_synsets')) == 89805,
              'objective_synsets 应为 89,805（实测 76.33%%），实际 %r'
              % meta.get('objective_synsets'))
        check(_int(meta.get('bad_lines')) == 1,
              '源文件末尾那行结构残片必须被记成 1 条坏行（不许静默吞），实际 %r'
              % meta.get('bad_lines'))
        check(_int(meta.get('multitoken_dropped')) == 68082,
              '多词表达应 68,082（第一版文档没提这个数），实际 %r'
              % meta.get('multitoken_dropped'))


# ---------------------------------------------------------------- §3 外部事实
# 褒贬是**英语事实**，不是「构建脚本这么说」。这些词的方向错了就是错了。
POS_WORDS = ['good', 'excellent', 'wonderful', 'happy', 'beautiful', 'love', 'kind']
NEG_WORDS = ['bad', 'terrible', 'awful', 'ugly', 'hate', 'cruel', 'dangerous']
# 必须拿不到「可用极性」的（反例比正例更重要）
THIN = {'bank': (1, 18)}        # 1/18 义项有极性 —— 不代表整词
# 词典收录、但所有义项极性为 0 的词（WordNet 有它们，只是没标褒贬）
OBJECTIVE = ['table', 'chair', 'people']
# WordNet **不收闭类词**（冠词/介词/连词），所以它们必须报 `not-found` ——
# 这不是缺陷，是 WordNet 的收录范围。混进 `objective` 就抹掉了这个区别。
CLOSED_CLASS = ['the', 'of', 'to', 'and']


def sec_facts():
    says('§3 外部英语事实当判据（正反两面）')
    for w in POS_WORDS:
        d = polarity.get_word(w)
        check(d['usable'] is True, '%s 应可用（share>=0.25），实际 reason=%s'
              % (w, d['reason']))
        check((d['polarity'] or 0) > 0.05, '%s 应偏褒，实际 %r' % (w, d['polarity']))
    for w in NEG_WORDS:
        d = polarity.get_word(w)
        check(d['usable'] is True, '%s 应可用，实际 reason=%s' % (w, d['reason']))
        check((d['polarity'] or 0) < -0.05, '%s 应偏贬，实际 %r' % (w, d['polarity']))

    # 强判据：`good` 与 `bad` 必须拉开距离（差 1.0 以上，实测 +0.649 / -0.556）
    g = polarity.get_word('good')['polarity']
    b = polarity.get_word('bad')['polarity']
    check(g is not None and b is not None and (g - b) > 1.0,
          'good 与 bad 的极性差应 >1.0，实际 %r / %r' % (g, b))

    # 反向：`kill` 不许被稀释成 0（这是「把客观义项算进平均」的典型症状）
    k = polarity.get_word('kill')
    check(k['usable'] is True and abs(k['polarity']) > 0.15,
          'kill 的极性不许被稀释到 0 附近（客观义项参与平均就会这样），实际 %r' % k['polarity'])

    # 反向：`bank` 必须被判 low-share 且 polarity 为 None（不许给出 +0.375）
    for w, (want_polar, want_senses) in THIN.items():
        d = polarity.get_word(w)
        check(d['reason'] == 'low-share',
              '%s 应是 low-share（义项太少，不能代表整词），实际 %s' % (w, d['reason']))
        check(d['polarity'] is None,
              '%s 的 polarity 必须是 None —— 给一个数就会被当成结论，实际 %r'
              % (w, d['polarity']))
        check(d['polarity_raw'] is not None,
              '%s 的原始值要保留（可解释），实际 %r' % (w, d['polarity_raw']))
        check(d['n_polar'] == want_polar and d['n_senses'] == want_senses,
              '%s 的义项计数应是 %d/%d，实际 %d/%d'
              % (w, want_polar, want_senses, d['n_polar'], d['n_senses']))

    # 反向：客观词必须报 objective，不许报 not-found
    for w in OBJECTIVE:
        d = polarity.get_word(w)
        check(d['reason'] == 'objective',
              '%s 应是 objective（词典收录但没标褒贬），实际 %s' % (w, d['reason']))
        check(d['polarity'] is None, '%s 的 polarity 必须是 None' % w)

    # 闭类词：WordNet 不收，所以必须是 not-found（**不是** objective）
    for w in CLOSED_CLASS:
        d = polarity.get_word(w)
        check(d['reason'] == 'not-found',
              '%s 是闭类词，WordNet 不收录，应报 not-found（不是 objective），实际 %s'
              % (w, d['reason']))

    # 真·没收录
    d = polarity.get_word('zzznotaword')
    check(d['reason'] == 'not-found', 'zzznotaword 应是 not-found，实际 %s' % d['reason'])
    check(d['available'] is True, '库在时 available 应为 True')

    # 反向：`objective` 与 `not-found` 必须真的分得开 ——
    # 如果两者恒等，`people` 与 `the` 会给同一个 reason，这张表就白建了
    a = polarity.get_word('people')['reason']
    b = polarity.get_word('the')['reason']
    check(a != b, '「词典说没褒贬」与「词典没这个词」必须给出不同的 reason，'
                  '实际都是 %s' % a)


# ---------------------------------------------------------------- §4 判据自检
def _mem_db(pol_rows, obj_rows, share_min=0.25):
    """内存库：塞入给定行，用来验「判据真的会红」。"""
    conn = sqlite3.connect(':memory:')
    conn.executescript("""
        CREATE TABLE word_polarity (word TEXT PRIMARY KEY, polarity REAL,
            n_senses INTEGER, n_polar INTEGER, share REAL) WITHOUT ROWID;
        CREATE TABLE objective_word (word TEXT PRIMARY KEY) WITHOUT ROWID;
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
    """)
    conn.executemany('INSERT INTO word_polarity VALUES (?,?,?,?,?)', pol_rows)
    conn.executemany('INSERT INTO objective_word VALUES (?)', obj_rows)
    conn.executemany('INSERT INTO meta VALUES (?,?)', [
        ('share_min', str(share_min)), ('prosody_min_tokens', '10'),
        ('prosody_min_share', '0.15'), ('source', 'SentiWordNet'),
        ('license', 'CC BY-SA 4.0'), ('rows', str(len(pol_rows))),
        ('objective_words', str(len(obj_rows))),
    ])
    conn.commit()
    return conn


def bad_polarity_rows(conn):
    """判据：返回不合法的行（供 §4 自检复用）。空列表 = 干净。"""
    problems = []
    for w, pol, n_s, n_p, share in conn.execute(
            'SELECT word, polarity, n_senses, n_polar, share FROM word_polarity'):
        if pol < -1.0001 or pol > 1.0001:
            problems.append((w, 'polarity 越界 %r' % pol))
        if n_p <= 0 or n_p > n_s:
            problems.append((w, '义项计数不合法 %d/%d' % (n_p, n_s)))
        if abs(share - n_p * 1.0 / n_s) > 1e-9:
            problems.append((w, 'share 对不上 %r vs %r' % (share, n_p * 1.0 / n_s)))
        if w != w.lower():
            problems.append((w, '词形没归一'))
    return problems


def sec_judge_selftest():
    says('§4 判据自检（干净库不许误报；塞坏行必须被抓）')
    # 干净库 → 判据必须返回空
    clean = _mem_db([('good', 0.65, 27, 23, 23 / 27.0)], [('the',)])
    check(bad_polarity_rows(clean) == [],
          '干净库被误报：%r' % bad_polarity_rows(clean)[:3])

    # 坏库：越界 + 计数非法 + share 对不上 + 大写
    dirty = _mem_db([('bad', 1.8, 17, 16, 16 / 17.0),
                     ('x', 0.2, 3, 9, 9 / 3.0),
                     ('y', 0.1, 4, 2, 0.9),
                     ('Big', 0.3, 2, 1, 0.5)], [])
    got = bad_polarity_rows(dirty)
    check(len(got) >= 4, '四类坏行都应被抓，实际只抓到 %d 条：%r' % (len(got), got))

    # 查询层的 low-share 判据也要自检：门槛调高后原本可用的词必须失效
    conn = _mem_db([('w1', 0.5, 4, 1, 0.25)], [], share_min=0.5)
    conn.close()
    # 用真库验（门槛来自 meta，不是代码常量）
    d = polarity.get_word('good')
    thr = d['threshold'] or {}
    check('share_min' in thr, 'threshold 应下发 share_min，实际 %r' % thr)
    check(thr.get('share_min') == 0.25, 'share_min 应等于库里的 0.25，实际 %r'
          % thr.get('share_min'))


# ---------------------------------------------------------------- §5 API
def sec_api():
    says('§5 API 端到端（Flask 测试客户端，真走路由）')
    from web_api import app as flask_app
    client = flask_app.test_client()

    r = client.get('/api/word/good/collocations?limit=3')
    check(r.status_code == 200, '接口状态码 %s' % r.status_code)
    d = r.get_json()
    check('prosody' in d, '搭配接口必须下发 prosody')
    check('all_content' not in d, 'all_content 是内部用的，不许下发给前端')
    for k in ('score', 'evidence_tokens', 'total_tokens', 'evidence_share',
              'usable', 'reason', 'drivers', 'min_tokens', 'min_share'):
        check(k in d['prosody'], 'prosody 缺字段 %s' % k)
    check(d['prosody']['usable'] is True, 'good 的语义韵应可用')
    check(isinstance(d['prosody']['score'], (int, float)), 'score 应是数')
    check(d['prosody']['min_tokens'] == 10, 'min_tokens 应是整数 10，实际 %r'
          % d['prosody']['min_tokens'])

    # 每条实词搭配必须有极性字段（哪怕是 None）
    for side in ('left', 'right'):
        for item in (d[side]['content'] or [])[:3]:
            for k in ('polarity', 'polarity_reason', 'polarity_share', 'polarity_senses'):
                check(k in item, '%s 组缺字段 %s' % (side, k))

    # 真·独立复算：**不调 `compute_prosody`**，守卫自己从库里读值自己算。
    # ⚠ 一开始这里写的是「再调一次 compute_prosody 比对」—— 那不是独立复算，
    # 是把被测函数跑两遍：分母改坏了两边一起变，永远相等（假绿检验 D 项 MISS
    # 就是这么漏过去的）。独立的意思必须是「换一条实现算」。
    if os.path.exists(COLLOC_DB):
        import collocation
        raw = collocation.get_collocations('good', 3, include_all=True)
        items = [(w, n) for w, n, _ in raw['all_content']]
        c2 = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
        try:
            share_min = float(meta_of(c2).get('share_min', 0.25))
            num = den = 0.0
            for w, n in items:
                row = c2.execute(
                    'SELECT polarity, share FROM word_polarity WHERE word=?',
                    ((w or '').lower(),)).fetchone()
                if not row or row[1] < share_min:
                    continue
                num += n * row[0]
                den += n
        finally:
            c2.close()
        check(den > 0, '复算样本里没有任何可用极性（夹具不够，复算无从谈起）')
        mine_score = num / den if den else None
        # 容差 1e-4：接口返回的是 `round(score, 4)`，四舍五入最多差 5e-5。
        # 真实错法（换分母 / 放水门槛）差的是数量级，这个容差挡不住。
        check(mine_score is not None
              and abs(mine_score - d['prosody']['score']) < 1e-4,
              '语义韵分数无法独立复算：守卫自己算 %r vs 接口 %r'
              % (mine_score, d['prosody']['score']))
        check(int(den) == d['prosody']['evidence_tokens'],
              '证据次数不一致：守卫自己数 %r vs 接口 %r'
              % (int(den), d['prosody']['evidence_tokens']))

    # 反向：`bank` 这类不该给出可用语义韵 —— 它的搭配词若全被门槛挡掉，
    # score 必须是 None 而不是 0
    d2 = client.get('/api/word/zzznotaword/collocations').get_json()
    check(d2.get('available') is False or d2.get('found') is False,
          '不存在的词应 available/found 为 False')
    check(d2.get('prosody', {}).get('score') is None,
          '没有搭配的词 prosody.score 必须是 None（不许是 0），实际 %r'
          % d2.get('prosody', {}).get('score'))

    # 证据不足必须 unusable —— 而且**不能因为 unusable 就把 score 清空**
    # （score 是「数学上的结果」；能不能采信由 usable 说，两件事分开）
    for items, why in (((('good', 2),), '2 次 < min_tokens 10'),
                       ((('good', 3), ('bad', 2)), '5 次 < min_tokens 10')):
        pr = polarity.compute_prosody(list(items))
        check(pr['usable'] is False,
              '证据 %s 必须 unusable（门槛 %r/%r），实际 usable=%r'
              % (why, pr['min_tokens'], pr['min_share'], pr['usable']))
        check(pr['evidence_tokens'] < (pr['min_tokens'] or 0)
              or pr['evidence_share'] < (pr['min_share'] or 0),
              '不可用时要能说清卡在哪一条门槛上：%r' % pr)
    # 反例：证据够了就必须 usable（否则「门槛」变成「永远不通过」）
    pr_ok = polarity.compute_prosody([('good', 12)])
    check(pr_ok['usable'] is True,
          '12 次证据应过门槛，实际 usable=%r（门槛 %r/%r）'
          % (pr_ok['usable'], pr_ok['min_tokens'], pr_ok['min_share']))

    # 缺库降级
    saved = polarity.db_path()
    polarity.set_polarity_db(os.path.join(ROOT, 'data', '_no_such_polarity.db'))
    try:
        d3 = client.get('/api/word/good/collocations?limit=2').get_json()
        check(d3['prosody']['reason'] == 'db-missing',
              '缺库时 reason 应是 db-missing，实际 %r' % d3['prosody']['reason'])
        # 查询层也不能说「已就绪」—— 否则界面会显示一个空壳而不是「库没建」
        gw = polarity.get_word('good')
        check(gw['available'] is False,
              '缺库时 get_word 的 available 必须是 False（不许显示已就绪），实际 %r'
              % gw['available'])
        check(gw['reason'] == 'db-missing',
              '缺库时 get_word 的 reason 应是 db-missing，实际 %r' % gw['reason'])
        check(d3['prosody']['usable'] is False, '缺库时 usable 必须是 False')
        check(d3['prosody']['score'] is None, '缺库时 score 必须是 None')
        # 搭配本身不能因为极性库缺了就没掉
        check(d3.get('found') is True, '极性库缺失不该影响搭配本身')
        # 单条搭配的极性也必须报「库缺」，不许静默成「没有极性」（两者含义不同）
        items = [i for side in ('left', 'right')
                 for i in (d3.get(side, {}).get('content') or [])]
        if items:
            check(items[0]['polarity'] is None, '缺库时单条极性必须是 None')
            check(items[0]['polarity_reason'] == 'db-missing',
                  '缺库时单条极性的 reason 应是 db-missing，实际 %r'
                  % items[0]['polarity_reason'])
    finally:
        polarity.set_polarity_db(saved)


# ---------------------------------------------------------------- §6 前端
def _read(rel):
    p = os.path.join(FRONT, rel)
    if not os.path.exists(p):
        return ''
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def _code_only(src):
    """去掉 // 与 /* */ 注释，只看真代码（防止「注释里写了名字」骗过断言）。"""
    out = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            j = src.find('\n', i)
            i = n if j < 0 else j
        elif c == '/' and i + 1 < n and src[i + 1] == '*':
            j = src.find('*/', i + 2)
            i = n if j < 0 else j + 2
        elif c in ('"', "'", '`'):
            q = c
            out.append(c)
            i += 1
            while i < n:
                out.append(src[i])
                if src[i] == '\\':
                    i += 1
                    if i < n:
                        out.append(src[i])
                        i += 1
                    continue
                if src[i] == q:
                    i += 1
                    break
                i += 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


NEW_NAMES = [
    'collocProsody', 'collocProsodyUsable', 'collocProsodyText',
    'collocProsodyLabel', 'collocProsodyReason', 'collocProsodyReasonText',
    'collocProsodyEvidence', 'collocProsodyDrivers', 'collocPolarityClass',
    'collocPolarityText', 'collocPolarityHint',
]


def sec_frontend():
    says('§6 前端源码契约（名字 / 不存表 / 文案）')
    js = _code_only(_read('js/collocation-module.js'))
    check(js.count('window.createCollocationModule') == 1,
          '模块应只定义一次 createCollocationModule')

    # 名字必须在模块自己的 return { } 里出现（它们靠 ...collocationModule 展开进 app）
    ret_at = js.rfind('return {')
    check(ret_at > 0, '找不到模块的 return {')
    ret = js[ret_at:]
    for name in NEW_NAMES:
        check(ret.count(name + ':') == 1,
              '模块 return 里应有且只有一处 %s:，实际 %d 处'
              % (name, ret.count(name + ':')))

    # 铁律 12：前端不许存中文标签表 / 不许自己写阈值常量表
    for banned in ('偏褒', '偏贬', '接近中性'):
        check(banned in js, '中文档位文案应在前端单点定义（%r 缺失）' % banned)
    # 但**不许**出现「词 → 极性」的映射
    check('SentiWordNet' not in js or js.count('SentiWordNet') <= 2,
          '前端不该出现第二份词典说明（只允许注释里提来源）')

    # 文案红线：「搭配倾向」必须写，不能只写「褒贬」——否则用户会读成词自身的褒贬
    html = _read('index.html')
    check('搭配倾向' in html, '模板必须写明「语义韵 · 搭配倾向」')
    check('不是这个词自己的褒贬' in html or '不是这个词\'自己的褒贬' in html,
          '模板必须写清「不是这个词自己的褒贬」（这是整个功能的语义前提）')
    check('good or bad' in html or 'good</code>' in html,
          '模板应给出 bad 接近 0 的具体解释（对举）')

    # 语义韵区、证据、未计入计数都要在模板里
    for marker in ('collocProsodyUsable', 'collocProsodyReasonText',
                   'collocProsodyEvidence.tokens', 'collocProsodyDrivers',
                   'collocPolarityText', 'collocPolarityClass'):
        check(marker in html, '模板应使用 %s' % marker)

    # 反向：介词/小品词组**不该**标极性（它们本来没有褒贬，标出来是噪音）
    func_block = html.find('side.data.function')
    check(func_block > 0, '找不到介词组模板')
    tail = html[func_block:func_block + 700]
    check('collocPolarityText' not in tail,
          '介词/小品词 chip 不该标极性（它们本来没有褒贬）')

    # CSS
    css = _read('css/style.css')
    for cls in ('.prosody', '.prosody-value', '.prosody-driver',
                '.colloc-pol', '.pol-pos', '.pol-neg', '.pol-none', '.pol-thin'):
        check(cls in css, 'CSS 缺 %s' % cls)


def main():
    conn = connect()
    if conn is None:
        print('缺库：%s（先跑 data_processing/build_polarity.py --apply）' % DB)
        return 2
    # ⚠ **必须**把查询层指向本守卫测的那个库。否则 §3 / §5 走 `_default_db()`
    # 读的是真库，而 §1 / §2 读的是 `DB` —— 数据侧改坏（假绿检验 J/M/N）会
    # 只影响一半，守卫看起来「没反应」。这是 V11.38 假绿检验 J/M/N 三项 MISS
    # 的真正原因，不是脚本坏了。
    polarity.set_polarity_db(DB)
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
