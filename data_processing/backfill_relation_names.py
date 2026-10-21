#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把语义关系的**分类槽**里残留的英文字段名改成中文（RELATION_ROADMAP §10.5）

做的是什么
----------
只 **UPDATE** `relation_categories` 的两列（`sub_category` / `detail_category`）。
不插行、不删行、不动 `relations`、不动 `extra` —— 所以 `relations` 与
`relation_categories` 的行数前后必须一模一样。

为什么会有英文字段名
--------------------
`build_unified_index_v2.py` 的 kaikki 分支原来是这么写的：

    categories = {'category': '语义关系', 'sub_category': rel_type,
                  'detail_category': field}

也就是**直接把源字段名写进分类槽**。于是同一个界面里 kaikki 是 `related`、
wordnet 是「相关关系」—— 两套口径并存。V11.33 只回填了 `antonym` 一种，
**生产者没改**，所以：

* 库里还留着 6 种 = 183,041 行（本次回填的对象）；
* 谁重建一次索引，连反义的中文都会被一起打回英文（V11.89 已改生产者）。

命名从哪来
----------
`wordnet_fields.RELATION_CATEGORIES` / `classify()` —— 唯一权威，本脚本**不另存一份表**。
判据也只认它：`sub_category` 恰好等于某个 `relation_type` 键名的行才算「英文残留」。
表外的 ASCII 值一律**不猜**，只报数（靠猜改名字是另一种造假）。

幂等
----
判据是「这一行现在的 sub/detail 已经等于目标值」，相等就跳过。
所以重复跑第二次的 UPDATE 数是 0，可用它自证幂等。

用法
----
    # 干跑（默认）：只打印分布与「会改多少行」，不写库
    ./venv_rag/Scripts/python.exe data_processing/backfill_relation_names.py

    # 真正写入（默认先备份到 vocabulary.db.pre_relation_names.bak）
    ./venv_rag/Scripts/python.exe data_processing/backfill_relation_names.py --apply
"""

import argparse
import os
import shutil
import sqlite3
import sys
import time
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from wordnet_fields import RELATION_CATEGORIES, classify  # noqa: E402

DEFAULT_DB = os.path.join(os.path.dirname(_HERE), 'data', 'unified_db', 'vocabulary.db')

# 「英文残留」的判据：sub_category 的字面值恰好是一个关系类型的键名。
# 这些键名同时也是 API 里 `relation_type` 的取值 —— 所以判据不是「看起来像英文」，
# 而是「分类槽里装了一个类型名」，那一定是写错了列。
ENGLISH_KEYS = frozenset(RELATION_CATEGORIES)


def fmt(n):
    return format(n, ',')


# ---------------------------------------------------------------------------
# 1. 现状与计划
# ---------------------------------------------------------------------------
def load_english_rows(conn):
    """所有 sub_category 恰好等于某个关系类型键名的分类行。

    返回 [(cat_id, source, category, sub, detail)]，按 id 升序。
    """
    marks = ','.join('?' * len(ENGLISH_KEYS))
    cur = conn.execute(
        'SELECT id, source, category, sub_category, detail_category '
        'FROM relation_categories WHERE sub_category IN (%s) ORDER BY id' % marks,
        tuple(sorted(ENGLISH_KEYS)))
    return cur.fetchall()


def plan(rows):
    """算出要改的行。返回 (updates, unchanged, dist)。

    updates: [(cat_id, old_sub, old_detail, new_sub, new_detail)]

    ⚠️ 判据只认「`sub_category` 的字面值是一个 `relation_type` 键名」——
    不是「看起来像英文」。所以 `sub_category` 的取值域**就是** `RELATION_CATEGORIES`
    的键集合，这里可以直接下标取值，不需要「表外怎么办」的分支（表外的 ASCII 值
    根本进不了 `rows`，由 `scan_other_ascii()` 单独报数）。
    """
    updates = []
    unchanged = 0
    dist = Counter()
    for cat_id, source, category, sub, det in rows:
        slot = RELATION_CATEGORIES[sub]
        new_sub, new_det = slot['sub_category'], slot['detail_category']
        dist[(source, sub, new_sub, new_det)] += 1
        if sub == new_sub and det == new_det:
            unchanged += 1
            continue
        updates.append((cat_id, sub, det, new_sub, new_det))
    return updates, unchanged, dist


def scan_other_ascii(conn):
    """兜底报数：分类槽里还有没有**表外**的纯 ASCII 值（只报，不改）。"""
    cur = conn.execute(
        "SELECT source, category, sub_category, detail_category, COUNT(*) "
        "FROM relation_categories "
        "WHERE sub_category GLOB '*[A-Za-z]*' OR detail_category GLOB '*[A-Za-z]*' "
        "GROUP BY 1,2,3,4 ORDER BY 5 DESC")
    out = []
    for source, category, sub, det, n in cur.fetchall():
        if sub in ENGLISH_KEYS:
            continue                            # 本次要改的，不算「表外」
        out.append((source, category, sub, det, n))
    return out


# ---------------------------------------------------------------------------
# 2. 快照与对账
# ---------------------------------------------------------------------------
def snapshot(conn):
    """写入前后各跑一次。行数/id 和/内容长度和 三项合起来证明「只有该改的行被改了」。"""
    cur = conn.cursor()
    c = cur.execute(
        'SELECT COUNT(*), COALESCE(SUM(id),0), '
        '       COALESCE(SUM(LENGTH(COALESCE(sub_category,\'\')) '
        '                  + LENGTH(COALESCE(detail_category,\'\'))),0) '
        'FROM relation_categories').fetchone()
    rel = cur.execute(
        'SELECT COUNT(*), COALESCE(SUM(id),0) FROM relations').fetchone()
    return {
        'relations_total': rel[0],
        'relations_id_sum': rel[1],
        'categories_total': c[0],
        'categories_id_sum': c[1],
        'categories_len_sum': c[2],
        'by_source': dict(cur.execute(
            'SELECT source, COUNT(*) FROM relation_categories GROUP BY 1').fetchall()),
        'english_rows': cur.execute(
            'SELECT COUNT(*) FROM relation_categories WHERE sub_category IN (%s)'
            % ','.join('?' * len(ENGLISH_KEYS)),
            tuple(sorted(ENGLISH_KEYS))).fetchone()[0],
    }


def expected_len_sum(before, updates):
    """按计划应当变化多少：只允许这两列的长度差。"""
    delta = 0
    for _cid, old_sub, old_det, new_sub, new_det in updates:
        delta += (len(new_sub) + len(new_det)) - (len(old_sub) + len(old_det))
    return before['categories_len_sum'] + delta


def diff_snapshot(before, after, updates):
    problems = []
    if before['relations_total'] != after['relations_total']:
        problems.append('relations 行数变了：%s → %s'
                        % (fmt(before['relations_total']), fmt(after['relations_total'])))
    if before['relations_id_sum'] != after['relations_id_sum']:
        problems.append('relations id 和变了（说明删了又插）')
    if before['categories_total'] != after['categories_total']:
        problems.append('relation_categories 行数变了：%s → %s'
                        % (fmt(before['categories_total']), fmt(after['categories_total'])))
    if before['categories_id_sum'] != after['categories_id_sum']:
        problems.append('relation_categories id 和变了（说明删了又插）')
    if before['by_source'] != after['by_source']:
        problems.append('按数据源的行数变了：%s → %s'
                        % (before['by_source'], after['by_source']))
    want = expected_len_sum(before, updates)
    if after['categories_len_sum'] != want:
        problems.append('两列长度和与预期不符：预期 %s，实际 %s（差 %s）'
                        % (fmt(want), fmt(after['categories_len_sum']),
                           fmt(after['categories_len_sum'] - want)))
    if after['english_rows'] != 0:
        problems.append('改完之后仍有 %s 行分类槽是英文字段名'
                        % fmt(after['english_rows']))
    return problems


# ---------------------------------------------------------------------------
# 3. 写入（单事务）
# ---------------------------------------------------------------------------
def apply_updates(conn, updates):
    conn.isolation_level = None          # 否则显式 BEGIN 会报「事务中开事务」
    cur = conn.cursor()
    cur.execute('BEGIN')
    started = time.time()
    try:
        for cat_id, _old_sub, _old_det, new_sub, new_det in updates:
            cur.execute(
                'UPDATE relation_categories SET sub_category=?, detail_category=? '
                'WHERE id=?', (new_sub, new_det, cat_id))
        conn.execute('COMMIT')
    except Exception:
        conn.execute('ROLLBACK')
        raise
    return time.time() - started


# ---------------------------------------------------------------------------
# 4. 主流程
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description='语义关系分类槽英文名归一（默认干跑）')
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--apply', action='store_true', help='真正写入（默认只干跑）')
    ap.add_argument('--no-backup', action='store_true', help='写入前不备份（不建议）')
    args = ap.parse_args()

    if not os.path.exists(args.db):
        raise SystemExit('主库不存在：%s' % args.db)

    conn = sqlite3.connect(args.db)
    rows = load_english_rows(conn)
    print('分类槽里是英文字段名的行：%s 条' % fmt(len(rows)))
    if not rows:
        print('→ 无事可做（库里已经没有英文分类槽了）。')
        conn.close()
        return 0

    updates, unchanged, dist = plan(rows)
    print('\n映射（权威 = data_processing/wordnet_fields.py）：')
    print('  %-10s %-10s -> %-14s %s' % ('source', '旧 sub', '新 sub', '新 detail'))
    for (source, old_sub, new_sub, new_det), n in sorted(dist.items(),
                                                         key=lambda kv: -kv[1]):
        print('  %-10s %-10s -> %-14s %s  (%s 行)'
              % (source, old_sub, new_sub, new_det, fmt(n)))
    print('\n按旧值汇总：')
    agg = Counter()
    for (_source, old_sub, _ns, _nd), n in dist.items():
        agg[old_sub] += n
    for old_sub, n in sorted(agg.items(), key=lambda kv: -kv[1]):
        print('  %-14s %10s' % (old_sub, fmt(n)))
    print('  %-14s %10s' % ('合计', fmt(sum(agg.values()))))

    others = scan_other_ascii(conn)
    if others:
        print('\nℹ️ 另有 %d 组分类槽含 ASCII 字符但**不**等于任何关系类型键名（只报数，未改）：'
              % len(others))
        for source, category, sub, det, n in others[:10]:
            print('   %-8s %-10s %-18s %-18s %s' % (source, category, sub, det, fmt(n)))
    else:
        print('\n其余分类槽没有 ASCII 残留。')

    print('\n需要更新 %s 行，已是目标值 %s 行'
          % (fmt(len(updates)), fmt(unchanged)))
    if not updates:
        print('→ 无事可做（幂等：这正说明上一次已经写对了）。')
        conn.close()
        return 0

    if not args.apply:
        print('\n[干跑] 未写入。确认无误后加 --apply。')
        conn.close()
        return 0

    if not args.no_backup:
        bak = args.db + '.pre_relation_names.bak'
        t0 = time.time()
        shutil.copy2(args.db, bak)
        print('\n已备份 → %s（%.1f s, %s B）'
              % (bak, time.time() - t0, fmt(os.path.getsize(bak))))

    before = snapshot(conn)
    print('写入前快照：relations=%s categories=%s english=%s 长度和=%s'
          % (fmt(before['relations_total']), fmt(before['categories_total']),
             fmt(before['english_rows']), fmt(before['categories_len_sum'])))

    elapsed = apply_updates(conn, updates)
    print('写入完成：%s 行，%.1f s' % (fmt(len(updates)), elapsed))

    after = snapshot(conn)
    print('写入后快照：relations=%s categories=%s english=%s 长度和=%s'
          % (fmt(after['relations_total']), fmt(after['categories_total']),
             fmt(after['english_rows']), fmt(after['categories_len_sum'])))

    problems = diff_snapshot(before, after, updates)
    if problems:
        print('\n❌ 对账不通过：')
        for p in problems:
            print('   ' + p)
        conn.close()
        return 1
    print('对账通过：行数未变、id 和未变、按源行数未变、长度和与预期一致、英文残留归零。')

    # 幂等自证：再算一遍，应该 0 条要更新
    rows2 = load_english_rows(conn)
    updates2, _unchanged2, _d2 = plan(rows2)
    print('幂等自检：再扫一遍发现英文行 %d 条、需要更新 %d 行（都应为 0）'
          % (len(rows2), len(updates2)))
    conn.close()
    return 0 if not updates2 else 1


if __name__ == '__main__':
    raise SystemExit(main())
