#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""共现网络（V11.45，T10 第 7 项）守卫

它要盯的缺陷**不会报错**：
  · 边的次数若把 `(a,·,b)` 与 `(b,·,a)` 两行都加起来，就**翻倍** ——
    图谱照画、节点照有、PMI 只差 1 bit，没人会察觉，但「共现多少次的数是假的」；
    实测对称：`chorus L opera 5` ↔ `opera R chorus 5`（同一批事件）。
  · 表里有 **6,692 行自配对**（`had–had` / `time–time`，同一个词在窗口里出现两次），
    不排掉则每个节点都有一条连自己的边 —— 看起来像「这个词跟自己很抱团」。
  · 边若按**次数**排，第一屏永远是通用词互搭（`believes` → `many–people 529`），
    按 PMI 排才是 `attitudes–knowledge 5.9`。排序改坏了也不会报错，只会变难用。
  · 节点/边被截断但不报数 = 静默隐藏（铁律 2）。

所以断言**正反两面都要有**：
  正向：真库上抽样，每条边**独立复算**次数与 PMI 必须对得上；
  反向（§6 内建自测）：用一个**刻意造的小库**（答案已知：a–b 合计 12 不是 24、
      b–c 是 8 不是 16、自配对必须消失、弱边必须被滤）跑**同一个 `get_cooccurrence`**，
      自测与真库断言**共用同一条复算函数**（各写一份的话，改坏真库那条时自测照样全绿）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_cooccurrence.py     # 7 节
"""
import math
import os
import random
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import brown_corpus            # noqa: E402
import cooccurrence            # noqa: E402

COLLOC_DB = os.path.join(ROOT, 'data', 'collocations.db')
ZIPF_DB = os.path.join(ROOT, 'data', 'wordfreq.db')
WEB_SRC = os.path.join(ROOT, 'web_service', 'cooccurrence.py')
COLLOC_SRC = os.path.join(ROOT, 'web_service', 'collocation.py')
BUILD_SRC = os.path.join(ROOT, 'data_processing', 'build_collocations.py')
FRONT_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'collocation-module.js')
FRONT_HTML = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')

SAMPLE = 120
MAX_NODES = 16
MAX_EDGES = 24

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def says(t):
    print('  ' + t)


def sep(t):
    print('\n' + '=' * 74)
    print(t)
    print('=' * 74)


# --------------------------------------------------------------------------
# 复算：**不调用被测函数**（铁律 25），直接从表里按「只取一侧」的规则重算一遍。
# 真库断言与内建自测**都用它** —— 各写一份的话，改坏一处另一处照样全绿。
# --------------------------------------------------------------------------
def recompute_edge(conn, a, b):
    """无向边 {a,b} 的共现次数。

    规则（与被测代码一致，但**独立实现**，用来当判据）：
      取 `word` = 字母序在前那个的行；若那一侧没行，取另一侧。**绝不两侧都加**。
      同一个 `word` 下 L/R 两行相加。
    """
    x, y = (a, b) if a < b else (b, a)
    rows = conn.execute(
        'SELECT side, count FROM collocations WHERE word = ? AND colloc = ?',
        (x, y)).fetchall()
    if not rows:
        rows = conn.execute(
            'SELECT side, count FROM collocations WHERE word = ? AND colloc = ?',
            (y, x)).fetchall()
    return sum(r[1] for r in rows)


def recompute_pmi(conn, a, b, count):
    """独立复算 PMI（公式与 `brown_corpus.pmi` 同形，但不调用它）。"""
    meta = dict(conn.execute('SELECT key, value FROM meta').fetchall())
    n_tok = int(meta.get('corpus_tokens', 0) or 0)
    window = int(meta.get('window', 0) or 0)
    if not n_tok or not window or count <= 0:
        return None
    fa = conn.execute('SELECT freq FROM targets WHERE word = ?', (a,)).fetchone()
    fb = conn.execute('SELECT freq FROM targets WHERE word = ?', (b,)).fetchone()
    fa = fa[0] if fa else None
    fb = fb[0] if fb else None
    if not fa or not fb:
        return None
    return math.log((count / float(n_tok * 2 * window)) /
                    ((fa / float(n_tok)) * (fb / float(n_tok))), 2)


def section_1():
    sep('§1 形状：不新建库、不复制判据、PMI 公式只有一份')
    # ① 不许新建库：模块里不许出现任何 CREATE TABLE / 别的 db 文件名
    src = open(WEB_SRC, encoding='utf-8').read()
    check('CREATE TABLE' not in src,
          'cooccurrence.py 里不许建表（共现网络是查询时派生视图，不许存第二份）')
    # ⚠️ 只看**字符串字面量**：文档里提到 `data/collocations.db` 是说明，不是硬编码路径。
    #    第一版用 `src.count('.db')` 把文档也算了进去 —— 那是判错了对象。
    lits = re.findall(r"['\"][^'\"]*\.db['\"]", src)
    check(not lits,
          'cooccurrence.py 里不许写死 .db 路径字面量（要跟 collocation 同一份）：%r' % lits)
    says('不建表、不写死库名（派生视图，九个库一条没动）')

    # ② PMI 门槛不许新造：必须引用 collocation 的常量
    check('CONTENT_MIN_PMI' in src or 'collocation.CONTENT_MIN_PMI' in src,
          'PMI 门槛必须复用 collocation.CONTENT_MIN_PMI，不许另写一个数')
    check(cooccurrence.MIN_PMI == __import__('collocation').CONTENT_MIN_PMI,
          'cooccurrence.MIN_PMI 与 collocation.CONTENT_MIN_PMI 不相等：%r vs %r'
          % (cooccurrence.MIN_PMI, __import__('collocation').CONTENT_MIN_PMI))
    says('PMI 门槛 = collocation.CONTENT_MIN_PMI = %s（同一把尺子）'
         % cooccurrence.MIN_PMI)

    # ③ PMI 公式只有一份：构建脚本不许再留一份 def pmi
    build = open(BUILD_SRC, encoding='utf-8').read()
    check('def pmi(' not in build,
          'build_collocations.py 里不许再定义 pmi（V11.45 已搬到 brown_corpus，'
          '建库与查询必须是同一个函数）')
    check('bc.pmi(' in build, 'build_collocations.py 没有改用 bc.pmi(...)')
    check(hasattr(brown_corpus, 'pmi'), 'brown_corpus 里没有 pmi 函数')
    says('PMI 公式唯一在 brown_corpus.pmi（构建侧与查询侧同一个函数）')

    # ④ 节点判据不许重写：节点必须走 collocation 的实现
    check('get_collocations' in src,
          '节点必须由 collocation.get_collocations 出（content + PMI 判据不许复制一份）')
    says('节点判据复用 collocation.get_collocations（不复制 content/PMI 过滤）')


def section_2(conn, words):
    sep('§2 真库：每条边都独立复算（次数、PMI、自配对、门槛）')
    mism_cnt = mism_pmi = 0
    self_edges = 0
    below_gate = 0
    outside_nodes = 0
    edges_n = 0
    t0 = time.perf_counter()
    for w in words:
        res = cooccurrence.get_cooccurrence(w, max_nodes=MAX_NODES,
                                            max_edges=MAX_EDGES, path=COLLOC_DB)
        if not res.get('found'):
            continue
        node_set = {n['word'] for n in res['nodes']}
        stats = res['stats']
        check(stats['nodes_shown'] <= MAX_NODES,
              '%s 的 nodes_shown=%d 超过 max_nodes=%d' % (w, stats['nodes_shown'], MAX_NODES))
        check(stats['edges_shown'] <= MAX_EDGES,
              '%s 的 edges_shown=%d 超过 max_edges=%d' % (w, stats['edges_shown'], MAX_EDGES))
        for e in res['edges']:
            edges_n += 1
            if e['source'] == e['target']:
                self_edges += 1
                continue
            if e['source'] not in node_set or e['target'] not in node_set:
                outside_nodes += 1
                continue
            if e['pmi'] < cooccurrence.MIN_PMI - 1e-9:
                below_gate += 1
            c = recompute_edge(conn, e['source'], e['target'])
            if c != e['count']:
                mism_cnt += 1
            p = recompute_pmi(conn, e['source'], e['target'], c)
            if p is not None and abs(p - e['pmi']) > 0.011:
                mism_pmi += 1
    dt = (time.perf_counter() - t0) / max(1, len(words)) * 1000
    check(edges_n > 200, '抽样只拿到 %d 条边 —— 夹具不够，下面的断言会空转' % edges_n)
    check(self_edges == 0, '出现 %d 条自配对边（同一个词连自己）' % self_edges)
    check(outside_nodes == 0, '出现 %d 条端点不在节点集合里的边' % outside_nodes)
    check(below_gate == 0, '出现 %d 条低于 PMI 门槛却没被滤掉的边' % below_gate)
    check(mism_cnt == 0,
          '%d 条边的次数与独立复算不一致（多半是两侧都加 → 翻倍）' % mism_cnt)
    check(mism_pmi == 0, '%d 条边的 PMI 与独立复算不一致' % mism_pmi)
    says('抽样 %d 个词 / %d 条边：自配对 %d、越界端点 %d、低于门槛 %d、'
         '次数不符 %d、PMI 不符 %d'
         % (len(words), edges_n, self_edges, outside_nodes, below_gate,
            mism_cnt, mism_pmi))
    says('单次耗时 %.2f ms（含节点取数 + 单条 IN+IN 取边）' % dt)


def section_3(conn, words):
    sep('§3 排序：边必须按 PMI 降序（不是次数降序）')
    # 判据：若按 PMI 排，相邻两条的 PMI 必须单调不增；
    # 同时**不能**是「按次数排」——否则会出现 pmi 高但排在后面的逆序对。
    not_sorted = 0
    would_be_count_sorted = 0
    checked = 0
    for w in words:
        res = cooccurrence.get_cooccurrence(w, max_nodes=MAX_NODES,
                                            max_edges=MAX_EDGES, path=COLLOC_DB)
        es = res.get('edges') or []
        if len(es) < 3:
            continue
        checked += 1
        for i in range(len(es) - 1):
            if es[i]['pmi'] < es[i + 1]['pmi'] - 1e-9:
                not_sorted += 1
        # 若「完全按次数降序」也成立，说明排序其实是次数（两种情况都可能，
        # 所以要靠**两者不一致**来证明不是次数序）
        by_count = all(es[i]['count'] >= es[i + 1]['count'] for i in range(len(es) - 1))
        if by_count:
            would_be_count_sorted += 1
    check(checked >= 30, '只有 %d 个词有足够的边 —— 夹具不够，本条会空转' % checked)
    check(not_sorted == 0, '%d 处相邻边的 PMI 逆序 —— 不是按 PMI 降序' % not_sorted)
    # 反向：如果**每个**词的边都恰好也满足次数降序，那多半就是按次数排的
    check(would_be_count_sorted < checked * 0.5,
          '%d/%d 个词的边也满足次数降序 —— 排序可能实际是次数而不是 PMI'
          % (would_be_count_sorted, checked))
    says('%d 个词：PMI 逆序 %d 处；同时满足次数降序的只有 %d 个（说明确实是 PMI 序）'
         % (checked, not_sorted, would_be_count_sorted))


def section_4(conn):
    sep('§4 报数：节点/边被截断、弱边被滤，都必须说出来')
    res = cooccurrence.get_cooccurrence('radio', max_nodes=8, max_edges=5,
                                        path=COLLOC_DB)
    check(res.get('found'), 'radio 应该有共现网络')
    s = res['stats']
    check(s['nodes_total'] >= s['nodes_shown'] > 0,
          'nodes_total/shown 不对：%r' % (s,))
    check(s['edges_total'] >= s['edges_shown'] > 0,
          'edges_total/shown 不对：%r' % (s,))
    check(s['nodes_shown'] == 8 and s['edges_shown'] == 5,
          'max_nodes=8 / max_edges=5 没生效：%r' % (s,))
    check('dropped_low_pmi' in s and 'density' in s and 'min_pmi' in s,
          'stats 缺 dropped_low_pmi/density/min_pmi：%r' % sorted(s))
    says('radio（max_nodes=8, max_edges=5）：节点 %d/%d、边 %d/%d、'
         '滤掉弱边 %d、密度 %s'
         % (s['nodes_shown'], s['nodes_total'], s['edges_shown'],
            s['edges_total'], s['dropped_low_pmi'], s['density']))

    # 降级：库不在 / 词不在库里 / 只有 1 个搭配词，三种都要给 reason 且不算错
    miss = cooccurrence.get_cooccurrence('radio', path=os.path.join(ROOT, 'nope.db'))
    check(miss['available'] is False and miss['reason'] == 'db-missing',
          '缺库时必须是 available=false + reason=db-missing，实际 %r'
          % (miss['reason'],))
    nodata = cooccurrence.get_cooccurrence('zzzznotawordzzzz', path=COLLOC_DB)
    check(nodata['available'] is True and nodata['found'] is False,
          '词不在库里必须 available=true + found=false（缺库与缺词是两件事）')
    says('降级分三档：缺库(available=false) / 缺词(found=false) / 数据不足')


def section_5(conn):
    sep('§5 前端契约：门槛与口径不许在前端复制')
    js = open(FRONT_JS, encoding='utf-8').read()
    html = open(FRONT_HTML, encoding='utf-8').read()
    # ① 门槛不许写死在前端 —— 但可以**从 stats 读**。
    #    ⚠️ 第一版连「读 stats.min_pmi」一起禁了，那是判错了对象：
    #    禁止的是「前端自己存一份数」，不是「把接口给的数显示出来」。
    bad = []
    for pat in ('MIN_PMI', 'CONTENT_MIN_PMI'):
        if pat in js:
            bad.append('js:' + pat)
        if pat in html:
            bad.append('html:' + pat)
    check(not bad, '前端不许自己定义 PMI 门槛常量（只能读接口下发的 stats.min_pmi）：%r'
          % bad)
    # 反过来：门槛**必须**是从 stats 读出来的（否则就是前端自己拍的数）
    reads_stats = ('coocStats.value.min_pmi' in js or 's.min_pmi' in js
                   or 'stats.min_pmi' in js)
    check(reads_stats,
          '前端的 PMI 门槛必须取自 stats.min_pmi（接口下发），实际没读到')
    # ② 边必须把 PMI 和次数都显示（只有 PMI 看不出证据量）
    check('e.pmi' in html and 'e.count' in html,
          '边的模板必须同时显示 pmi 与 count（PMI 是强度、次数是证据量）')
    # ③ 隐藏必须报数
    check('coocHiddenText' in html, '共现网络块必须有「隐藏报数」那一行')
    # ④ 不许把共现网络说成搭配
    check('coocEmptyText' in html, '共现网络块必须有空态文案（缺库/缺词要分开说）')
    says('前端 0 处 PMI 常量、PMI 与次数同显、隐藏报数、空态分档')


def section_6():
    sep('§6 内建自测：刻意的小库上，四个已知答案必须逐项对上')
    # 造一个小库：答案全部手算，且与真库断言**共用 recompute_edge / recompute_pmi**。
    #   N=1000, W=2
    #   a–b: (a,R,b)=8 + (a,L,b)=4 → 12   （镜像行 (b,R,a)=8 / (b,L,a)=4 **不许再加**）
    #   b–c: (b,R,c)=6 + (b,L,c)=2 → 8    （镜像 (c,R,b)=2 / (c,L,b)=6）
    #   hi1–hi2: 20 次但两端各 100 频次 → PMI 为负，**必须被滤掉**
    #   自配对 (a,R,a)=99 / (center,R,center)=50 → 必须消失
    tmp = os.path.join(ROOT, 'tests', '_tmp_cooc_selftest.db')
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(tmp)
    try:
        conn.execute('CREATE TABLE collocations (word TEXT, side TEXT, colloc TEXT,'
                     ' count INTEGER, pmi REAL, pos TEXT, colloc_freq INTEGER,'
                     ' PRIMARY KEY (word, side, colloc))')
        conn.execute('CREATE TABLE targets (word TEXT PRIMARY KEY, freq INTEGER,'
                     ' pos TEXT)')
        conn.execute('CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)')
        for k, v in (('corpus_tokens', '1000'), ('window', '2'),
                     ('corpus', 'selftest'), ('built_at', 'x')):
            conn.execute('INSERT INTO meta VALUES (?, ?)', (k, v))
        for w, f in (('center', 200), ('a', 10), ('b', 10), ('c', 10),
                     ('hi1', 100), ('hi2', 100)):
            conn.execute('INSERT INTO targets VALUES (?, ?, ?)', (w, f, 'nn'))
        rows = [
            # 中心词的搭配（pmi 直接给 5.0，过节点门槛；内容词性 nn）
            ('center', 'R', 'a', 30, 5.0, 'nn', 10),
            ('center', 'R', 'b', 20, 5.0, 'nn', 10),
            ('center', 'R', 'c', 10, 5.0, 'nn', 10),
            ('center', 'L', 'hi1', 15, 5.0, 'nn', 100),
            ('center', 'L', 'hi2', 15, 5.0, 'nn', 100),
            ('center', 'R', 'center', 50, 5.0, 'nn', 200),   # 自配对：节点要排除
            # a–b 两侧共 12（镜像行也写进去，验证「只取一侧」）
            ('a', 'R', 'b', 8, 6.0, 'nn', 10),
            ('a', 'L', 'b', 4, 6.0, 'nn', 10),
            ('b', 'R', 'a', 8, 6.0, 'nn', 10),
            ('b', 'L', 'a', 4, 6.0, 'nn', 10),
            ('a', 'R', 'a', 99, 9.0, 'nn', 10),              # 自配对：边要排除
            # b–c 两侧共 8
            ('b', 'R', 'c', 6, 6.0, 'nn', 10),
            ('b', 'L', 'c', 2, 6.0, 'nn', 10),
            ('c', 'R', 'b', 2, 6.0, 'nn', 10),
            ('c', 'L', 'b', 6, 6.0, 'nn', 10),
            # hi1–hi2 次数高但 PMI 为负 → 必须被门槛滤掉
            ('hi1', 'R', 'hi2', 20, 6.0, 'nn', 100),
            ('hi2', 'L', 'hi1', 20, 6.0, 'nn', 100),
        ]
        conn.executemany('INSERT INTO collocations VALUES (?,?,?,?,?,?,?)', rows)
        conn.commit()

        res = cooccurrence.get_cooccurrence('center', max_nodes=8, max_edges=8,
                                            path=tmp)
        check(res.get('found'), '自测库里 center 应该有网络：%r' % res.get('reason'))
        nodes = [n['word'] for n in res['nodes']]
        check('center' not in nodes,
              '中心词自己不该出现在节点里（表里有 6,692 行自配对）：%r' % nodes)
        check(sorted(nodes) == ['a', 'b', 'c', 'hi1', 'hi2'],
              '节点集合不对：%r' % nodes)

        by_pair = {(e['source'], e['target']): e for e in res['edges']}
        check(len(by_pair) == len(res['edges']), '边有重复：%r' % res['edges'])

        # ① 不翻倍：a–b 必须是 12（不是 24）
        e_ab = by_pair.get(('a', 'b'))
        check(e_ab is not None, 'a–b 边缺失：%r' % res['edges'])
        if e_ab:
            check(e_ab['count'] == 12,
                  'a–b 的次数应为 12（两侧相加），实际 %d —— 多半是把镜像行也加了（24）'
                  % e_ab['count'])
            check(recompute_edge(conn, 'a', 'b') == 12,
                  '复算函数自己算错了：%d' % recompute_edge(conn, 'a', 'b'))
            exp = recompute_pmi(conn, 'a', 'b', 12)
            check(exp is not None and abs(exp - e_ab['pmi']) <= 0.011,
                  'a–b 的 PMI 应为 %.3f，实际 %s' % (exp, e_ab['pmi']))
        # ② b–c 必须是 8（不是 16）
        e_bc = by_pair.get(('b', 'c'))
        check(e_bc is not None, 'b–c 边缺失：%r' % res['edges'])
        if e_bc:
            check(e_bc['count'] == 8,
                  'b–c 的次数应为 8，实际 %d' % e_bc['count'])
        # ③ 自配对必须消失
        check(('a', 'a') not in by_pair and ('hi1', 'hi1') not in by_pair,
              '出现了自配对边：%r' % res['edges'])
        # ④ 弱边必须被滤掉（hi1–hi2 次数 20 但 PMI 为负）
        check(('hi1', 'hi2') not in by_pair,
              'hi1–hi2 的 PMI 为负，必须被门槛滤掉，但它出现了')
        check(res['stats']['dropped_low_pmi'] >= 1,
              'dropped_low_pmi 应为 ≥1，实际 %r' % res['stats']['dropped_low_pmi'])
        # ⑤ PMI 降序
        pmis = [e['pmi'] for e in res['edges']]
        check(all(pmis[i] >= pmis[i + 1] for i in range(len(pmis) - 1)),
              '自测库里的边不是 PMI 降序：%r' % pmis)

        says('自测库（N=1000/W=2）：节点 %r' % nodes)
        says('边 %r' % [(e['source'], e['target'], e['count'], e['pmi'])
                        for e in res['edges']])
        says('a–b=12（不翻倍）、b–c=8、自配对消失、弱边被滤（dropped=%d）'
             % res['stats']['dropped_low_pmi'])
    finally:
        conn.close()
        if os.path.exists(tmp):
            os.remove(tmp)


def section_7(conn):
    sep('§7 已知未修（报数，不许假装没看见）')
    self_pairs = conn.execute(
        'SELECT COUNT(*) FROM collocations WHERE word = colloc').fetchone()[0]
    total = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
    says('表里仍有 %s 行自配对（word = colloc，同一个词在窗口里出现两次，占 %.2f%%）'
         % (format(self_pairs, ','), 100.0 * self_pairs / total))
    says('→ 共现网络在建边时排掉了它们；但**搭配面板本身**仍会把 `had` 显示成 '
         '`had` 的搭配词（同一批行），本版不修、只报数')
    n_orphan = conn.execute(
        'SELECT COUNT(DISTINCT c.colloc) FROM collocations c '
        'WHERE NOT EXISTS (SELECT 1 FROM targets t WHERE t.word = c.colloc)'
    ).fetchone()[0]
    says('搭配词里有 %s 个不是 target（它们当 `word` 时库里没有行，'
         '所以边只能从另一侧取 —— 已按「只取一侧」处理）' % format(n_orphan, ','))


def main():
    print('=== 共现网络守卫（V11.45）===')
    section_1()
    if not os.path.exists(COLLOC_DB):
        print('\n搭配库不存在，真库断言跳过（§2–§4、§7 无法执行）')
        section_6()
    else:
        conn = sqlite3.connect('file:%s?mode=ro' % COLLOC_DB, uri=True)
        zf = sqlite3.connect('file:%s?mode=ro' % ZIPF_DB, uri=True)
        try:
            common = [r[0] for r in zf.execute(
                'SELECT word FROM word_zipf WHERE zipf >= 4 ORDER BY zipf DESC')]
            targets = {r[0] for r in conn.execute('SELECT word FROM targets')}
            cand = [w for w in common if w in targets]
            random.seed(20261018)
            random.shuffle(cand)
            words = cand[:SAMPLE]
            says('夹具：zipf≥4 常用词 ∩ target，随机 %d 个' % len(words))
            section_2(conn, words)
            section_3(conn, words)
            section_4(conn)
            section_5(conn)
            section_6()
            section_7(conn)
        finally:
            conn.close()
            zf.close()

    print()
    print('通过 %d 项' % PASS[0])
    if FAIL:
        print('失败 %d 项：' % len(FAIL))
        for m in FAIL:
            print('  FAIL ' + m)
        return 1
    print('结论：全部通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
