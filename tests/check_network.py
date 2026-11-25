#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""1 跳邻居网络（V11.44）守卫

为什么要有这个守卫：**少给用户看几类关系，不会报错，只会让图谱看起来很正常**。
  · 原来 `SELECT * FROM relations WHERE word = ? LIMIT ?` **没有 `ORDER BY`**，
    SQLite 按物理顺序返回 = 插入顺序 = 按类型分批导入的先后 →
    `etymology_relation` / `derivation` 垄断前 50 行，`synonym` 一条都挤不进来；
  · V11.32 往 `relations` 补了 30 万条关系（`464 万 → 494 万`），
    但**用户在网络视野里几乎看不见** —— 补数据等于白补，而且没人会报错；
  · 反过来，若修法写错（比如照抄 `query_full_network` 的 `type_priority`），
    `etymology` 还是排最前，**改了等于没改，而所有现有测试照样全绿**。

所以断言**正反两面都要有**：
  正向：`synonym` 可见率必须从 0.8% 抬到 30% 以上、每词可见类型数翻 2 倍以上；
  反向（内建自测 §7）：用**同一个 `query_network`**、同一条 `_NETWORK_SQL` 造一个
      刻意的小库（类型 A 先插入 100 条、类型 B 后插入 100 条），
      若轮转失效则 B 一条都不露 —— 自测与真库断言共用同一条代码路径，
      **改坏时自测跟着红**（各写一份的话，改坏真库那条时自测照样全绿）。

设计原则（与前几个守卫一致）：
- 不复用被测逻辑算期望值：期望值用**旧口径 SQL 现场算**（旧口径只有两行，是判据不是实现）；
- 直接调 `web_api.query_network`（真函数），不复制它的去重/截断逻辑；
- 节点数按 `target` 去重算，与被测代码同口径（不按行数算）；
- 判据本身也要自检（§7）；
- 已知未修的同类缺陷（别处的 `LIMIT` 无 `ORDER BY`）在 §8 **报数**，不许假装没看见。

用法：
    ./venv_rag/Scripts/python.exe tests/check_network.py     # 8 节
"""
import os
import random
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import web_api  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
# P2：`query_network` / `_NETWORK_SQL` 已搬到 query_layer 的 query_graph.py。
# 源码断言必须读**宿主文件**：留在 web_api.py 上 `src.index('def query_network(')`
# 会直接 ValueError（好在它是崩，不是假绿；但守卫不该因为搬家就崩）。
QUERY_GRAPH = os.path.join(ROOT, 'web_service', 'query_graph.py')
ZIPF_DB = os.path.join(ROOT, 'data', 'wordfreq.db')

MAX_NODES = 50          # query_network 的默认 max_nodes
SAMPLE = 300
OLD_SQL = 'SELECT target, relation_type FROM relations WHERE word = ? LIMIT ?'

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def says(head):
    print('\n' + '-' * 68)
    print(head)
    print('-' * 68)


def old_way(conn, word):
    """旧口径（无 ORDER BY 的裸 LIMIT）当场算一遍，用来当**比较基准**。

    只有两行、不含任何新逻辑 —— 它是判据，不是实现。
    """
    return conn.execute(OLD_SQL, (word, MAX_NODES)).fetchall()


def neighbours(res):
    """只取**邻居**节点，抛掉中心词。

    第一版把 `res['nodes']` 整个当邻居数：返回结构里第 1 个是中心词
    （`type='word'` / `is_center=True`），于是每个词都多出 1 个，
    「节点数 > max_nodes」那条就把正确的结果判成了红。
    """
    return [n for n in (res.get('nodes') or []) if not n.get('is_center')]


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    sqlite_ver = tuple(int(x) for x in sqlite3.sqlite_version.split('.')[:3])

    # ==================================================================
    says('§1 轮转口径本身成立（窗口函数的两个前提）')
    check(sqlite_ver >= (3, 25, 0),
          'SQLite %s < 3.25，不支持窗口函数 —— 轮转口径不成立（守卫不许在这时判绿）'
          % sqlite3.sqlite_version)
    print('   SQLite %s（≥ 3.25，窗口函数可用）' % sqlite3.sqlite_version)

    src = open(QUERY_GRAPH, encoding='utf-8', newline='').read().replace('\r\n', '\n')
    # ⚠️ 第一版钉成「全文只许出现 1 次 `FROM relations WHERE word = ?`」，
    #    实测 4 次 —— 但另外 3 次**不是同类缺陷**，是三种不同的取数方式：
    #      · `query_relations_flat`：全取（它要把所有关系按类型分组展示，全取是设计）；
    #      · `query_full_network`：全取后在 Python 侧按价值分排序截断（排序在内存里）。
    #    真正的判据是**「1 跳 network 这个函数里不许自己写 SQL」**，
    #    不是「全文不许出现这句 SQL」。钉错对象会把正确的代码判成红。
    i = src.index('def query_network(')
    j = src.index('\ndef ', i + 1)
    body = src[i:j]
    check('FROM relations' not in body,
          '`query_network` 函数体内直接写了 relations 查询 —— SQL 必须只来自 `_NETWORK_SQL`，'
          '否则「SQL 只有一份」就是假的（抄两份必有一份漏改）')
    check('_NETWORK_SQL' in body,
          '`query_network` 没用 `_NETWORK_SQL` —— 轮转口径没接上')
    # 那唯一一处必须带 ORDER BY，且必须按 rn 轮转（不是按 id 直接截断）
    check('ORDER BY rn' in web_api._NETWORK_SQL,
          '轮转 SQL 里没有 `ORDER BY rn` —— 少了它就不是轮转，退化成先到先得')
    check('ROW_NUMBER() OVER (PARTITION BY relation_type' in web_api._NETWORK_SQL,
          '轮转 SQL 里没有按 relation_type 分区的 ROW_NUMBER() —— 类型多样性无从谈起')
    check('ORDER BY rn, id' in web_api._NETWORK_SQL,
          '轮转 SQL 缺少 `id` 做同轮次 tie-break —— 结果不确定，守卫没法判')
    print('   `query_network` 内不自带 SQL，只引用 `_NETWORK_SQL`；'
          '含 `ROW_NUMBER() ... PARTITION BY relation_type` + `ORDER BY rn, id`')

    # ==================================================================
    says('§2 多样性：轮转之后，每种类型都露面（真库 %d 个常用词）' % SAMPLE)
    conn = sqlite3.connect(MAIN_DB)
    conn.row_factory = sqlite3.Row

    # 夹具：常用词里**真的会被截断**的那些（教训 28：不许挑极端值当样本）
    zf = sqlite3.connect(ZIPF_DB)
    common = [r[0] for r in zf.execute(
        'SELECT word FROM word_zipf WHERE zipf >= 4 ORDER BY zipf DESC')]
    zf.close()
    random.seed(20261018)
    random.shuffle(common)
    words = []
    for w in common:
        if len(words) >= SAMPLE:
            break
        if conn.execute('SELECT COUNT(*) FROM relations WHERE word = ?',
                        (w,)).fetchone()[0] > MAX_NODES:
            words.append(w)
    check(len(words) >= 200, '只凑到 %d 个样本词，少于 200 个 —— 结论不可信' % len(words))
    print('   夹具：%d 个常用词（全部关系行数 > %d，只对这些词才有影响）'
          % (len(words), MAX_NODES))

    old_types = new_types = 0
    old_syn = new_syn = syn_total = 0
    old_nodes = new_nodes = 0
    over_cap = 0
    t_old = t_new = 0.0
    worst_ms = 0.0
    syn_word = None      # 第一个**真的有 synonym 关系**的词（§6 过滤测试要用）

    for w in words:
        t0 = time.perf_counter()
        orows = old_way(conn, w)
        t_old += time.perf_counter() - t0

        t0 = time.perf_counter()
        res = web_api.query_network(conn, w, max_nodes=MAX_NODES)
        dt = (time.perf_counter() - t0) * 1000
        t_new += dt
        worst_ms = max(worst_ms, dt)

        nlist = neighbours(res)
        old_types += len({r['relation_type'] for r in orows})
        new_types += len({n['type'] for n in nlist})
        old_syn += sum(1 for r in orows if r['relation_type'] == 'synonym')
        new_syn += sum(1 for n in nlist if n['type'] == 'synonym')
        syn_total += conn.execute(
            'SELECT COUNT(*) FROM relations WHERE word = ? '
            'AND relation_type = "synonym"', (w,)).fetchone()[0]
        old_nodes += len({r['target'] for r in orows})
        new_nodes += len(nlist)
        if len(nlist) > MAX_NODES:
            over_cap += 1
        if syn_word is None and any(n['type'] == 'synonym' for n in nlist):
            syn_word = w

    ot = old_types / len(words)
    nt = new_types / len(words)
    print('   每词可见关系类型数：%.2f → **%.2f** 种' % (ot, nt))
    check(nt >= ot * 2,
          '每词可见类型数 %.2f，没有到旧口径（%.2f）的 2 倍 —— 轮转没生效' % (nt, ot))
    check(nt >= 8.5,
          '每词可见类型数 %.2f < 8.5（实测 9.54）—— 多样性掉了，先怀疑轮转被改坏' % nt)

    if syn_total:
        rate = 100.0 * new_syn / syn_total
        print('   `synonym` 可见率：%.1f%% → **%.1f%%**（这批词库里共 %d 条）'
              % (100.0 * old_syn / syn_total, rate, syn_total))
        check(rate >= 30.0,
              '`synonym` 可见率 %.1f%% < 30%%（旧口径 0.8%%，修完实测 37.6%%）'
              '—— 补进库的关系又看不见了' % rate)

    # ==================================================================
    says('§3 不退工（去重后的节点数，旧 → 新）')
    print('   %d → %d（%+.1f%%）' % (old_nodes, new_nodes,
                                     100.0 * (new_nodes - old_nodes) / old_nodes))
    check(new_nodes >= old_nodes,
          '节点数 %d < 旧口径 %d —— 轮转把本来能看见的节点挤掉了，这是退工'
          % (new_nodes, old_nodes))
    check(over_cap == 0,
          '有 %d 个词返回的节点数超过 max_nodes=%d —— 截断没生效' % (over_cap, MAX_NODES))
    print('   且没有词超过 max_nodes=%d 上限' % MAX_NODES)

    # ==================================================================
    says('§4 代价（耗时：轮转要扫该词的全部关系行，这是唯一真实成本）')
    # ⚠️ 单位：t_old 累加的是秒、t_new 累加的是毫秒，混在一起就错 1000 倍
    #    （第一版把已经是毫秒的数又乘了 1000，算出「1471 ms / 次」这种假数）
    avg_old = t_old / len(words) * 1000
    avg_new = t_new / len(words)
    print('   单次均值 %.2f ms → %.2f ms（%.1f 倍）' % (avg_old, avg_new, avg_new / avg_old))
    print('   最坏单次 %.2f ms' % worst_ms)
    check(worst_ms < 25.0, '最坏单次 %.2f ms 超过 25 ms 上界 —— 轮转型成了慢查询' % worst_ms)
    check(avg_new < 5.0, '单次均值 %.2f ms 超过 5 ms 上界' % avg_new)

    # ==================================================================
    says('§5 确定性（同一词查两次，邻居与顺序必须一致）')
    a1 = [n['id'] for n in neighbours(web_api.query_network(conn, words[0],
                                                           max_nodes=MAX_NODES))]
    a2 = [n['id'] for n in neighbours(web_api.query_network(conn, words[0],
                                                           max_nodes=MAX_NODES))]
    check(a1 == a2,
          '同一个词（%s）查两次结果不同 —— 缺 tie-break，界面会自己乱跳' % words[0])
    print('   %s 查两次，%d 个邻居顺序完全一致' % (words[0], len(a1)))

    # ==================================================================
    says('§6 带 relation_types 过滤时，走的是同一条轮转 SQL')
    # ⚠️ 夹具不许挑测不出东西的样本（教训 28）：第一版拿 words[0]='quantum'，
    #    而它恰好一条 synonym 都没有 → 「0 个邻居」被判成「过滤失效」。
    #    这里必须用**确实有 synonym 关系**的词，否则判的是空气。
    check(syn_word is not None,
          '%d 个样本词里没有一个有 synonym 关系 —— 夹具失效，本节结论作废' % len(words))
    res = web_api.query_network(conn, syn_word, max_nodes=20,
                                relation_types='synonym')
    types = {n['type'] for n in neighbours(res)}
    check(types <= {'synonym'} and len(neighbours(res)) > 0,
          '过滤 synonym 后返回了 %r（%d 个邻居）—— 过滤没生效'
          % (types, len(neighbours(res))))
    print('   过滤 synonym（词 = %s）→ %d 个邻居，类型集合 %r（无泄漏）'
          % (syn_word, len(neighbours(res)), types))

    res2 = web_api.query_network(conn, 'time', max_nodes=20,
                                 relation_types='synonym,hyponym')
    types2 = {n['type'] for n in neighbours(res2)}
    check(types2 <= {'synonym', 'hyponym'},
          '过滤两个类型后返回了 %r —— 过滤没生效' % types2)
    # 多类型过滤时也要轮转（两种类型都得露面），这才证明走的是同一条 SQL
    if len(types2) == 2:
        print('   过滤 synonym,hyponym → 两种类型都露面（证明走的是同一条轮转 SQL）')
    else:
        print('   过滤 synonym,hyponym → 只露出 %r（该词可能只有一种）' % types2)

    conn.close()

    # ==================================================================
    says('§7 内建自测：刻意的小库上，小类型不许被饿死')
    # 用**同一个 query_network / 同一条 _NETWORK_SQL**，只换 conn。
    # 类型 aaa 先插入 100 条（模拟先导入的 etymology），bbb 后插入 100 条（模拟 synonym）。
    mem = sqlite3.connect(':memory:')
    mem.row_factory = sqlite3.Row
    mem.execute(
        'CREATE TABLE relations ('
        ' id INTEGER PRIMARY KEY AUTOINCREMENT, word TEXT NOT NULL,'
        ' target TEXT NOT NULL, relation_type TEXT NOT NULL,'
        ' sources TEXT, refs TEXT, created_at TIMESTAMP)')
    rows = []
    for i in range(100):
        rows.append(('w', 'a%03d' % i, 'aaa'))
    for i in range(100):
        rows.append(('w', 'b%03d' % i, 'bbb'))
    mem.executemany(
        'INSERT INTO relations (word, target, relation_type, sources) VALUES (?,?,?,"[]")',
        rows)
    mem.commit()

    r = web_api.query_network(mem, 'w', max_nodes=10)
    got = [n['type'] for n in neighbours(r)]
    n_aaa = got.count('aaa')
    n_bbb = got.count('bbb')
    print('   小库：aaa 100 条（先插入）+ bbb 100 条（后插入），取 10 个 → aaa %d / bbb %d'
          % (n_aaa, n_bbb))
    check(n_bbb >= 4,
          '小库里后插入的 bbb 只露出 %d 条（应在 5 条左右）—— 轮转失效，'
          '改回去就是「先导入的类型垄断视野」那个老 bug' % n_bbb)
    check(n_aaa >= 4,
          '小库里先插入的 aaa 只露出 %d 条 —— 轮转过头了，反过来了' % n_aaa)
    check(abs(n_aaa - n_bbb) <= 1,
          '小库里两类露出数量差 %d（应在 1 以内）—— 轮转不均匀' % abs(n_aaa - n_bbb))

    # 极端：某类型只有 1 条，也必须露出来（不许被大类型饿死）
    mem.execute(
        'INSERT INTO relations (word, target, relation_type, sources) '
        'VALUES ("w","only1","ccc","[]")')
    mem.commit()
    r2 = web_api.query_network(mem, 'w', max_nodes=10)
    got2 = [n['type'] for n in neighbours(r2)]
    print('   再加一个只有 1 条的 ccc 类型 → 10 个节点里 ccc %d 条' % got2.count('ccc'))
    check(got2.count('ccc') == 1,
          '只有 1 条的类型 ccc 没露出来（实际 %d 条）—— 小类型被饿死，正是本缺陷的原形'
          % got2.count('ccc'))
    mem.close()

    # ==================================================================
    says('§8 已知未修：别处的 `LIMIT` 无 `ORDER BY`（报数，不在本项范围）')
    ws = os.path.join(ROOT, 'web_service')
    hits = []
    for fn in sorted(os.listdir(ws)):
        if not fn.endswith('.py'):
            continue
        txt = open(os.path.join(ws, fn), encoding='utf-8').read()
        for m in re.finditer(r'SELECT[^\n"\']{0,200}LIMIT \?', txt):
            seg = m.group(0)
            if 'ORDER BY' in seg:
                continue
            if 'network' in seg.lower():
                continue        # 本项已修的那条不算
            hits.append((fn, seg.strip()[:90]))
    for fn, seg in hits:
        print('   ⚠️ %s: %s' % (fn, seg))
    if not hits:
        print('   无')
    print('   → 共 %d 处（本项只修 network 那条；其余记档，不静默）' % len(hits))

    # ==================================================================
    print('\n' + '=' * 68)
    if FAIL:
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('PASS %d 项，无 FAIL' % PASS[0])
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
