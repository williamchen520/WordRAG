#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把反义关系的**分类槽**回填成 antonym_taxonomy 的判定结果（RELATION_ROADMAP 第 2 项）

做的是什么
----------
只 **UPDATE** `relation_categories` 的两列（`sub_category` / `detail_category`），
外加把证据写进 `extra` 的 `antonym_taxonomy` 键。
**不插行、不删行、不动 `relations`** —— 所以 `relations` 行数前后必须一模一样。

分类规则不在这里，全部来自 `antonym_taxonomy.py`（铁律 1）。

为什么是 UPDATE 而不是"清掉噪声"
--------------------------------
因为这里没有"噪声"可删：
  · `happy -> unhappy` 是**真反义**，只是同时也是否定派生 → 只标不删；
  · `abhorrent -> nonabhorrent` 这类只是**词表里没有那个派生形** → 单列一格，
    默认仍然展示（可能是冷僻真词，如 `unbiblical`）；
  · 只有结构上不可能是词形的（模板泄漏）才判 `inval`，由**前端**隐藏，
    且隐藏多少条要在界面上说出来（铁律 10：降级不许静默）。
删行的方案被否掉，因为那等于替用户做「这个词不重要」的判断，且不可逆。

幂等
----
判据是「这一行现在的 sub/detail/extra 已经等于目标值」，相等就跳过。
所以重复跑第二次的 UPDATE 数是 0，可用它自证幂等。

用法
----
    # 干跑（默认）：只打印分布与"会改多少行"，不写库
    ./venv_rag/Scripts/python.exe data_processing/backfill_antonym_taxonomy.py

    # 真正写入（默认先备份 DB 到 vocabulary.db.pre_antonym_taxonomy.bak）
    ./venv_rag/Scripts/python.exe data_processing/backfill_antonym_taxonomy.py --apply
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from antonym_taxonomy import (  # noqa: E402
    KINDS, KIND_TO_LABEL, build_lexicon, classify,
)

# 写进 extra 的键名。用独立 key 而不是散字段，方便整体删除回滚。
EXTRA_KEY = 'antonym_taxonomy'

DEFAULT_DB = os.path.join(os.path.dirname(_HERE), 'data', 'unified_db', 'vocabulary.db')


def fmt(n):
    return format(n, ',')


# ---------------------------------------------------------------------------
# 1. 现状
# ---------------------------------------------------------------------------
def load_rows(conn):
    """反义的分类行：[(cat_id, relation_id, source, sub, detail, extra_raw, word, target)]"""
    cur = conn.execute(
        'SELECT c.id, c.relation_id, c.source, c.sub_category, c.detail_category, '
        '       c.extra, r.word, r.target '
        'FROM relation_categories c JOIN relations r ON r.id = c.relation_id '
        "WHERE r.relation_type='antonym' ORDER BY c.id")
    return cur.fetchall()


def plan(conn, cat_rows):
    """算出要改的行。返回 (updates, unchanged, dist)。

    updates: [(cat_id, new_sub, new_detail, new_extra_json, kind)]
    """
    pairs = sorted({(r[6].lower(), r[7].lower()) for r in cat_rows})
    lex = build_lexicon(conn, pairs)
    # 每条关系只算一次分类，它的多行分类槽共用同一个判定
    verdict = {}
    for w, t in pairs:
        verdict[(w, t)] = classify(w, t, lex)

    updates, unchanged = [], 0
    dist = Counter()
    for cat_id, rel_id, source, sub, det, extra_raw, word, target in cat_rows:
        v = verdict[(word.lower(), target.lower())]
        dist[v['kind']] += 1

        # 证据合并进 extra，保留原有键（wordnet 行的 pos 不能丢）
        try:
            extra = json.loads(extra_raw) if extra_raw else {}
        except (TypeError, ValueError):
            extra = {}
        if not isinstance(extra, dict):
            extra = {}
        old_ev = extra.get(EXTRA_KEY)
        new_ev = dict(v['evidence'])
        new_ev['kind'] = v['kind']
        extra[EXTRA_KEY] = new_ev
        new_extra_json = json.dumps(extra, ensure_ascii=False, sort_keys=True)

        already = (sub == v['sub_category'] and det == v['detail_category']
                   and old_ev == new_ev)
        if already:
            unchanged += 1
            continue
        updates.append((cat_id, v['sub_category'], v['detail_category'],
                        new_extra_json, v['kind']))
    return updates, unchanged, dist, lex


# ---------------------------------------------------------------------------
# 2. 快照与签名
# ---------------------------------------------------------------------------
def snapshot(conn):
    """写入前后各跑一次，用来证明「只有该改的行被改了」。"""
    cur = conn.cursor()
    snap = {
        'relations_total': cur.execute('SELECT COUNT(*) FROM relations').fetchone()[0],
        'categories_total': cur.execute('SELECT COUNT(*) FROM relation_categories').fetchone()[0],
        'antonym_rel': cur.execute(
            "SELECT COUNT(*) FROM relations WHERE relation_type='antonym'").fetchone()[0],
        'antonym_cat': cur.execute(
            'SELECT COUNT(*) FROM relation_categories c JOIN relations r ON r.id=c.relation_id '
            "WHERE r.relation_type='antonym'").fetchone()[0],
        'by_type': dict(cur.execute(
            'SELECT relation_type, COUNT(*) FROM relations GROUP BY 1').fetchall()),
        'rel_without_cat': cur.execute(
            'SELECT COUNT(*) FROM relations r WHERE NOT EXISTS '
            '(SELECT 1 FROM relation_categories c WHERE c.relation_id = r.id)').fetchone()[0],
    }
    snap['non_antonym_sig'] = _non_antonym_signature(conn)
    return snap


def _non_antonym_signature(conn):
    """非反义分类行的内容签名：行数 + id 和 + 三列长度和。

    为什么不是逐行 md5：516 万行逐行哈希太慢。行数+id 和能抓出「插了/删了行」，
    长度和能抓出「改了值但行数不变」—— 这两项合起来足够证明没被误伤。
    """
    row = conn.execute(
        'SELECT COUNT(*), COALESCE(SUM(c.id),0), '
        '       COALESCE(SUM(LENGTH(COALESCE(c.sub_category,\'\'))'
        '                  + LENGTH(COALESCE(c.detail_category,\'\'))'
        '                  + LENGTH(COALESCE(c.extra,\'\'))),0) '
        'FROM relation_categories c JOIN relations r ON r.id=c.relation_id '
        "WHERE r.relation_type != 'antonym'").fetchone()
    raw = '%d|%d|%d' % (row[0], row[1], row[2])
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:16], raw


def diff_snapshot(before, after):
    """返回差异列表；空列表 = 只有该改的动了。"""
    problems = []
    for k in ('relations_total', 'categories_total', 'antonym_rel', 'antonym_cat',
              'rel_without_cat'):
        if before[k] != after[k]:
            problems.append('%s 变了：%s → %s' % (k, fmt(before[k]), fmt(after[k])))
    if before['by_type'] != after['by_type']:
        for t in sorted(set(before['by_type']) | set(after['by_type'])):
            a, b = before['by_type'].get(t, 0), after['by_type'].get(t, 0)
            if a != b:
                problems.append('relation_type=%s 行数变了：%d → %d' % (t, a, b))
    if before['non_antonym_sig'] != after['non_antonym_sig']:
        problems.append('非反义分类行签名变了：%s → %s'
                        % (before['non_antonym_sig'][1], after['non_antonym_sig'][1]))
    return problems


# ---------------------------------------------------------------------------
# 3. 写入（单事务）
# ---------------------------------------------------------------------------
def apply_updates(conn, updates):
    conn.isolation_level = None          # 否则显式 BEGIN 会报"事务中开事务"
    cur = conn.cursor()
    cur.execute('BEGIN')
    started = time.time()
    try:
        for cat_id, sub, det, extra_json, _kind in updates:
            cur.execute(
                'UPDATE relation_categories SET sub_category=?, detail_category=?, extra=? '
                'WHERE id=?', (sub, det, extra_json, cat_id))
        conn.execute('COMMIT')
    except Exception:
        conn.execute('ROLLBACK')
        raise
    return time.time() - started


# ---------------------------------------------------------------------------
# 4. 主流程
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description='反义分类槽回填（默认干跑）')
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--apply', action='store_true', help='真正写入（默认只干跑）')
    ap.add_argument('--no-backup', action='store_true', help='写入前不备份（不建议）')
    args = ap.parse_args()

    if not os.path.exists(args.db):
        raise SystemExit('主库不存在：%s' % args.db)

    conn = sqlite3.connect(args.db)
    cat_rows = load_rows(conn)
    print('反义分类行 %s 条（关系 %d 条）'
          % (fmt(len(cat_rows)), len({r[1] for r in cat_rows})))

    updates, unchanged, dist, lex = plan(conn, cat_rows)
    print('词表：%s' % lex.stats())

    total = sum(dist.values())
    print('\n分类分布（每行一个分类槽，同一条关系的两个来源各算一行）：')
    print('  %-34s %10s %8s' % ('kind', '条数', '占比'))
    for k in KINDS:
        print('  %-34s %10s %7.2f%%' % (KIND_TO_LABEL[k], fmt(dist[k]),
                                        100.0 * dist[k] / total))

    print('\n需要更新 %s 行，已是目标值 %s 行' % (fmt(len(updates)), fmt(unchanged)))
    if not updates:
        print('→ 无事可做（幂等：这正说明上一次已经写对了）。')
        conn.close()
        return 0

    if not args.apply:
        print('\n[干跑] 未写入。确认无误后加 --apply。')
        conn.close()
        return 0

    # 备份
    if not args.no_backup:
        bak = args.db + '.pre_antonym_taxonomy.bak'
        t0 = time.time()
        shutil.copy2(args.db, bak)
        print('\n已备份 → %s（%.1f s, %s B）'
              % (bak, time.time() - t0, fmt(os.path.getsize(bak))))

    before = snapshot(conn)
    print('写入前快照：relations=%s categories=%s 非反义签名=%s'
          % (fmt(before['relations_total']), fmt(before['categories_total']),
             before['non_antonym_sig'][0]))

    elapsed = apply_updates(conn, updates)
    print('写入完成：%s 行，%.1f s' % (fmt(len(updates)), elapsed))

    after = snapshot(conn)
    problems = diff_snapshot(before, after)
    if problems:
        print('\n❌ 对账不通过：')
        for p in problems:
            print('   ' + p)
        conn.close()
        return 1
    print('对账通过：行数未变、非反义分类行签名未变、无孤儿关系。')

    # 幂等自证：再算一遍，应该 0 条要更新
    updates2, unchanged2, _, _ = plan(conn, load_rows(conn))
    print('幂等自检：再算一遍需要更新 %d 行（应为 0），已是目标值 %s 行'
          % (len(updates2), fmt(unchanged2)))
    conn.close()
    return 0 if not updates2 else 1


if __name__ == '__main__':
    raise SystemExit(main())
