#!/usr/bin/env python3
"""
给已有的 data/oewn.db 补两个索引：`synset_domain(pos, off)` 与 `antonym(pos, off)`。

为什么要补（都是量出来的，不是猜的）：
    查询层取「一个词的若干义项」时拼的是 `(pos=? AND off=?) OR (pos=? AND off=?) ...`
    这样一条 OR 链。`synset_domain` 上只有 (kind,label) 索引、`antonym` 上只有
    (word) / (t_word) 索引，都覆盖不到这个形状 —— EXPLAIN 出来是 **SCAN**：
        synset_domain  8.80 ms  SCAN
        antonym        4.80 ms  SCAN
    加上 (pos, off) 之后变成 MULTI-INDEX OR + SEARCH，各 **0.29 ms**；
    建索引 144 ms、库 39.5 → 39.8 MB。这条 SQL 在 /wordnet 路由里占 53%。

为什么允许「只加索引、不动数据」：
    CREATE INDEX 不改变任何一行数据 —— 所以这里的证明不是「改了多少行」，
    而是「**两张表的全量内容哈希前后完全一致**」，加上行数一致。
    哈希按主键序逐行喂 md5，比 ORDER BY 稳（表本身就是按主键存的）。

用法（默认干跑，只报数不写）：
    python data_processing/add_oewn_indexes.py
    python data_processing/add_oewn_indexes.py --apply

写库协议（与项目其它写库脚本一致）：
    备份 → 单事务 → **证明旧行一条没变**（全表 md5）→ 复验执行计划已用上索引
"""
import argparse
import hashlib
import os
import shutil
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, 'data', 'oewn.db')

# (索引名, 表, 列, 该表的主键序 —— 用于稳定的全表哈希)
INDEXES = [
    ('idx_dom_synset', 'synset_domain', 'pos, off', 'pos, off, kind, label'),
    ('idx_ant_synset', 'antonym', 'pos, off', 'pos, off, word, t_pos, t_off, t_word'),
]

# 复验用的 OR 链长度：一个常见词（take 有 9 个义项）取 12 已经够代表性
OR_N = 12


def _table_hash(conn, table, order_by):
    """按主键序逐行喂 md5 —— 索引建好与否都不该影响这个值。

    ⚠️ V11.47 踩坑：第一版写的是 `h.update(repr(row))`，而连接设了
    `row_factory = sqlite3.Row`，`repr(Row)` 里带**内存地址** →
    同一个库前后两次跑出来的哈希必然不同，脚本于是报「❌ 变了」。
    判据坏了会把「数据没动」误判成「数据被改了」，所以这里必须 `tuple(row)`。
    """
    h = hashlib.md5()
    n = 0
    for row in conn.execute('SELECT * FROM %s ORDER BY %s' % (table, order_by)):
        h.update(repr(tuple(row)).encode('utf-8'))
        h.update(b'\n')
        n += 1
    return h.hexdigest(), n


def _or_chain_sql(table, cols, extra=''):
    ors = ' OR '.join(['(pos=? AND off=?)'] * OR_N)
    return 'SELECT %s FROM %s WHERE %s%s ORDER BY pos, off' % (cols, table, ors, extra)


def _params(extra=None):
    p = []
    for i in range(OR_N):
        p += ['n', i * 7919]
    return p + list(extra or [])


def plan_of(conn, sql, params):
    """返回 (是否全表扫描, 计划文本)。只认 SCAN <本表>。"""
    rows = conn.execute('EXPLAIN QUERY PLAN ' + sql, params).fetchall()
    text = ' | '.join(str(r[3]) for r in rows)
    return ('SCAN ' in text), text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--apply', action='store_true', help='真写库（默认只干跑）')
    args = ap.parse_args()

    if not os.path.exists(args.db):
        print('缺库：%s' % args.db)
        return 2

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    existing = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'")}
    todo = [x for x in INDEXES if x[0] not in existing]
    have = [x[0] for x in INDEXES if x[0] in existing]

    print('库：%s（%.1f MB）' % (args.db, os.path.getsize(args.db) / 1048576.0))
    print('已有的目标索引：%s' % (', '.join(have) if have else '两个都没有'))

    # ---- 现状：执行计划 + 耗时
    probes = [
        ('synset_domain', 'pos, off, kind, label', ''),
        ('antonym', 'pos, off, word, t_pos, t_off, t_word', ' AND word=?'),
    ]
    print('\n-- 现状 --')
    for table, cols, extra in probes:
        sql = _or_chain_sql(table, cols, extra)
        params = _params(['take'] if extra else None)
        scan, text = plan_of(conn, sql, params)
        ts = []
        for _ in range(5):
            t0 = time.time()
            conn.execute(sql, params).fetchall()
            ts.append((time.time() - t0) * 1000.0)
        print('   %-14s %s  %.2f ms' % (table, 'SCAN（全表扫）' if scan else 'SEARCH',
                                        sum(ts) / len(ts)))

    if not todo:
        print('\n两个索引都已在，无需动作。')
        conn.close()
        return 0

    print('\n-- 待建 --')
    for name, table, cols, _o in todo:
        print('   %s ON %s(%s)' % (name, table, cols))

    if not args.apply:
        print('\n（干跑：加 --apply 才写库）')
        conn.close()
        return 0

    # ---- 备份
    before = {}
    for _n, table, _c, order_by in INDEXES:
        before[table] = _table_hash(conn, table, order_by)
    print('\n-- 写前哈希 --')
    for table, (h, n) in before.items():
        print('   %-14s %d 行  %s' % (table, n, h))

    backup = args.db + '.bak-before-indexes'
    shutil.copy2(args.db, backup)
    print('   备份：%s（%.1f MB）' % (backup, os.path.getsize(backup) / 1048576.0))

    # ---- 单事务建索引
    t0 = time.time()
    try:
        conn.execute('BEGIN IMMEDIATE')
        for name, table, cols, _o in todo:
            conn.execute('CREATE INDEX %s ON %s(%s)' % (name, table, cols))
        conn.execute('COMMIT')
    except Exception as e:  # noqa: BLE001
        conn.execute('ROLLBACK')
        print('!! 建索引失败，已回滚：%s' % e)
        conn.close()
        return 1
    print('   建索引完成：%.0f ms，库 → %.1f MB'
          % ((time.time() - t0) * 1000.0, os.path.getsize(args.db) / 1048576.0))

    # ---- 证明旧行一条没变
    after = {}
    for _n, table, _c, order_by in INDEXES:
        after[table] = _table_hash(conn, table, order_by)
    print('\n-- 写后哈希 --')
    bad = 0
    for table, (h, n) in after.items():
        same = (h, n) == before[table]
        print('   %-14s %d 行  %s  %s' % (table, n, h, '✅ 一致' if same else '❌ 变了'))
        if not same:
            bad += 1

    # ---- 复验计划
    print('\n-- 复验执行计划 --')
    for table, cols, extra in probes:
        sql = _or_chain_sql(table, cols, extra)
        params = _params(['take'] if extra else None)
        scan, text = plan_of(conn, sql, params)
        used = 'idx_dom_synset' if table == 'synset_domain' else 'idx_ant_synset'
        ts = []
        for _ in range(5):
            t0 = time.time()
            conn.execute(sql, params).fetchall()
            ts.append((time.time() - t0) * 1000.0)
        ok = (not scan) and (used in text)
        print('   %-14s %s  %.2f ms  %s' % (
            table, 'SEARCH' if not scan else 'SCAN', sum(ts) / len(ts),
            ('✅ 用上 %s' % used) if ok else '❌ 没用上索引'))
        if not ok:
            bad += 1

    conn.close()
    print('\n结论：%s' % ('全部符合预期' if bad == 0 else '有 %d 项不符，请勿继续' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
