# -*- coding: utf-8 -*-
"""临时：验 V11.44「1 跳邻居改轮转口径」到底改善了什么、代价是什么。

改之前必须能回答三件事，否则这个改动只是「看起来更讲究」：

  ① **多样性**：每个词能看到的关系类型数涨了多少？`synonym` 的可见率回到多少？
  ② **代价**：轮转要扫该词的**全部**关系行再排序（原来是取前 50 行就收工），
     最坏的词（`time` 1,994 行）慢多少？**这是本次改动唯一的真实成本**。
  ③ **不退工**：节点数不许变少（原来能看见的边，一条都不许消失——
     注意是「不放大小于」，因为节点是按 target 去重的）。

用法（只读）：
    python tests/measure_network_rotation.py
"""
import os
import random
import sqlite3
import sys
import time

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

DB = 'data/unified_db/vocabulary.db'
N = 300
MAX_NODES = 50

# ⚠️ SQL 不许手抄第二份（教训：清单抄两份必漏改）。这里直接从被测模块导入，
#    并按**列名**取值 —— 第一版按列位置取，把 `target` 当成了 `relation_type`，
#    算出「每个词 46.77 种关系类型」这种不可能的数（总共才 21 种）。
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               '..', 'web_service'))
import web_api

NETWORK_SQL = web_api._NETWORK_SQL.format(flt='')


def types_of(conn, word, sql, args):
    return [r[0] for r in conn.execute(sql, args)]


def main():
    if tuple(int(x) for x in sqlite3.sqlite_version.split('.')) < (3, 25, 0):
        print('SQLite %s 不支持窗口函数，本改动不成立' % sqlite3.sqlite_version)
        return 1
    print('SQLite %s（窗口函数可用，改动成立）' % sqlite3.sqlite_version)

    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row      # 按列名取，不按位置（位置一变就静默算错）

    # 夹具：常用词（教训 28：不许挑「关系最多的词」当样本，那是极端值）
    zf = sqlite3.connect('data/wordfreq.db')
    common = [r[0] for r in zf.execute(
        'SELECT word FROM word_zipf WHERE zipf >= 4 ORDER BY zipf DESC')]
    zf.close()
    random.seed(20261018)
    random.shuffle(common)

    words = []
    for w in common:
        if len(words) >= N:
            break
        if conn.execute('SELECT COUNT(*) FROM relations WHERE word = ?',
                        (w,)).fetchone()[0] > MAX_NODES:
            words.append(w)     # 只取真的会被截断的词（其他词改了也无感）
    print('夹具：%d 个常用词，**全部是关系行数 > %d 的**（只对这些词才有影响）'
          % (len(words), MAX_NODES))

    old_types = 0
    new_types = 0
    old_syn = 0
    new_syn = 0
    syn_total = 0
    old_nodes = 0
    new_nodes = 0
    t_old = 0.0
    t_new = 0.0
    samples = []

    for w in words:
        t0 = time.perf_counter()
        orows = conn.execute(
            'SELECT target, relation_type FROM relations WHERE word = ? LIMIT ?',
            (w, MAX_NODES)).fetchall()
        t_old += time.perf_counter() - t0

        t0 = time.perf_counter()
        raw = conn.execute(NETWORK_SQL, (w, MAX_NODES, MAX_NODES * 2)).fetchall()
        t_new += time.perf_counter() - t0

        # 与 do_query **同一口径**：边遍历边去重，凑满 max_nodes 个节点就停。
        # （不许拿「取到的行数」当节点数 —— 靶子和被测代码必须走同一条路。）
        seen = set()
        nrows = []
        for r in raw:
            tg = r['target']
            if tg and tg not in seen:
                if len(seen) >= MAX_NODES:
                    break
                seen.add(tg)
                nrows.append(r)

        old_nodes += len({r['target'] for r in orows})
        new_nodes += len(nrows)
        ot = len({r['relation_type'] for r in orows})
        nt = len({r['relation_type'] for r in nrows})
        old_types += ot
        new_types += nt
        old_syn += sum(1 for r in orows if r['relation_type'] == 'synonym')
        new_syn += sum(1 for r in nrows if r['relation_type'] == 'synonym')
        syn_total += conn.execute(
            'SELECT COUNT(*) FROM relations WHERE word = ? AND relation_type = "synonym"',
            (w,)).fetchone()[0]
        if len(samples) < 5 and nt > ot:
            samples.append((w, ot, nt))

    print()
    print('① 多样性：')
    print('  看得见的关系类型数：%d → **%d**（平均每个词 %.2f → **%.2f** 种）'
          % (old_types, new_types, old_types / len(words), new_types / len(words)))
    if syn_total:
        print('  `synonym` 可见率：%.1f%% → **%.1f%%**（库里共 %d 条）'
              % (100.0 * old_syn / syn_total, 100.0 * new_syn / syn_total, syn_total))
    print('  样例（类型数 旧→新）：%s'
          % ', '.join('%s %d→%d' % s for s in samples))

    print()
    print('② 代价（耗时，300 个词累计）：')
    print('  旧（LIMIT 直接截断）：%.1f ms　新（轮转）：%.1f ms　**慢 %.2f 倍**'
          % (t_old * 1000, t_new * 1000, t_new / max(t_old, 1e-9)))
    print('  单次均值：%.2f ms → %.2f ms' % (t_old / len(words) * 1000,
                                             t_new / len(words) * 1000))

    print()
    print('③ 不退工（去重后的节点数，旧 → 新）：')
    print('  %d → %d（%+.1f%%）' % (old_nodes, new_nodes,
                                    100.0 * (new_nodes - old_nodes) / old_nodes))
    if new_nodes < old_nodes:
        print('  ⚠️ **节点变少了** —— 轮转把本来能看见的节点挤掉了，这是退工')
    else:
        print('  ✅ 节点数没变少（同一批词，看到的边一条都没少）')

    # 最坏情况单独量
    worst = conn.execute(
        'SELECT word, COUNT(*) n FROM relations GROUP BY word ORDER BY n DESC LIMIT 3').fetchall()
    print()
    print('最坏情况（关系最多的 3 个词，各查 20 次取均值）：')
    for w, n in worst:
        t0 = time.perf_counter()
        for _ in range(20):
            conn.execute('SELECT target FROM relations WHERE word = ? LIMIT ?',
                         (w, MAX_NODES)).fetchall()
        old = (time.perf_counter() - t0) / 20
        t0 = time.perf_counter()
        for _ in range(20):
            conn.execute(NETWORK_SQL, (w, MAX_NODES, MAX_NODES)).fetchall()
        new = (time.perf_counter() - t0) / 20
        print('  %-10s %s 行：%.2f ms → %.2f ms（%.1f 倍）'
              % (w, format(n, ','), old * 1000, new * 1000, new / max(old, 1e-9)))

    conn.close()
    print()
    return 0


if __name__ == '__main__':
    sys.exit(main())
