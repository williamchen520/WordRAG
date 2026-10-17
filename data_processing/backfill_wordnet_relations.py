#!/usr/bin/env python3
"""把 WordNet 新增的 11 个关系字段**增量回填**进 data/unified_db/vocabulary.db。

为什么是增量，不是重跑全量
--------------------------
全量链路是
    convert_wordnet_to_jsonl.py → wordnet.jsonl
    → build_unified_index_v2.py → unified_relations.jsonl (1.66 GB)
    → build_unified_db.py       → vocabulary.db (4.26 GB)
重跑一遍要重扫 kaikki 源（3.3 GB）+ 重写 1.66 GB 索引 + 重建整库，
而 README §5.3 自认**端到端从没复跑过**。所以这里只做「补差」：
已有的 (word,target,relation_type) 一行不动，只插入缺的。

产出形状与全量流水线**逐字一致**，因为它用的就是全量流水线那套代码
（`UnifiedIndexBuilder.extract_from_wordnet` + `wordnet_fields`），
不另写一套抽取逻辑（铁律 1）。

两类写入
--------
1. 新 key  → INSERT relations + INSERT relation_categories
2. 撞 key  → 只可能是 `meronym`（库里已有 4,719 条 kaikki 的）。
             按全量流水线的行为「合并来源」：UPDATE 该行的 sources/refs 追加
             'wordnet'，再 INSERT 一条 source='wordnet' 的分类行。
             sources 顺序必须是 ["kaikki","wordnet"] —— 全量流水线先扫 kaikki，
             后扫 wordnet，这里是同一顺序。

幂等
----
`sources` 里已有 'wordnet' 的行会被跳过（记为 skipped），所以重复跑不会翻倍。
真正落库前会先做一次 `--dry-run` 对账（默认行为），看数字对不对再 `--apply`。

用法
----
    # 干跑：不写库，只打印「会插入多少、会合并多少」并与源口径对账
    ./venv_rag/Scripts/python.exe data_processing/backfill_wordnet_relations.py \
        --db data/unified_db/vocabulary.db \
        --wordnet data/sources/wordnet/wordnet.jsonl

    # 真正写入（默认先自动备份 DB）
    ./venv_rag/Scripts/python.exe data_processing/backfill_wordnet_relations.py \
        --db data/unified_db/vocabulary.db \
        --wordnet data/sources/wordnet/wordnet.jsonl --apply
"""

import argparse
import json
import os
import shutil
import sqlite3
import sys
import time
from collections import Counter, defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from wordnet_fields import FIELD_TO_RELATION_TYPE, NEW_FIELDS  # noqa: E402
from build_unified_index_v2 import UnifiedIndexBuilder  # noqa: E402

# 本次要补的 relation_type（由映射表推出，不另抄一份）
NEW_TYPES = tuple(sorted({FIELD_TO_RELATION_TYPE[f] for f in NEW_FIELDS}))


def fmt(n):
    return format(n, ',')


# ---------------------------------------------------------------------------
# 1. 抽取：走全量流水线同一条代码路径
# ---------------------------------------------------------------------------
def load_new_relations(wordnet_path):
    """返回 {(word, target, relation_type): {sources:[...]}}，只含 NEW_TYPES。"""
    builder = UnifiedIndexBuilder()
    builder.extract_from_wordnet(wordnet_path, only_types=set(NEW_TYPES))
    rels = builder.relations
    bad = [t for t in rels if rels[t]['relation_type'] not in NEW_TYPES]
    if bad:  # 不该发生：only_types 过滤失效
        raise AssertionError('only_types 过滤失效，出现了 %d 条非目标类型' % len(bad))
    return rels


# ---------------------------------------------------------------------------
# 2. 现状：库里已有哪些 key
# ---------------------------------------------------------------------------
def fetch_existing(conn, types):
    """返回 {(word,target,relation_type): {'id':int,'sources':[...],'refs':[...]}}"""
    cur = conn.cursor()
    q = ('SELECT id, word, target, relation_type, sources, refs FROM relations '
         'WHERE relation_type IN (%s)' % ','.join('?' * len(types)))
    out = {}
    for rid, word, target, rtype, sources, refs in cur.execute(q, types):
        out[(word, target, rtype)] = {
            'id': rid,
            'sources': json.loads(sources) if sources else [],
            'refs': json.loads(refs) if refs else [],
        }
    return out


def plan(existing, new_rels):
    """算出三类动作：insert / merge / skip（幂等）。"""
    inserts, merges, skips = [], [], []
    for key in sorted(new_rels):
        rec = new_rels[key]
        entry = next(s for s in rec['sources'] if s['source'] == 'wordnet')
        if key not in existing:
            inserts.append((rec, entry))
            continue
        if 'wordnet' in existing[key]['sources']:
            skips.append(key)
            continue
        merges.append((key, existing[key], entry))
    return inserts, merges, skips


# ---------------------------------------------------------------------------
# 3. 写入（单事务）
# ---------------------------------------------------------------------------
def _cat_tuple(rel_id, entry):
    cats = entry.get('categories') or {}
    extra = {k: v for k, v in cats.items()
             if k not in ('category', 'sub_category', 'detail_category')}
    return (rel_id, entry['source'],
            cats.get('category', ''), cats.get('sub_category', ''),
            cats.get('detail_category', ''), json.dumps(extra, ensure_ascii=False))


def apply_plan(conn, inserts, merges):
    """在**一个事务**里完成所有写入。返回 (新插入关系数, 合并数, 分类行数)。

    先写完再 commit；中途任何异常 → rollback，库里回到原样（可回滚的第一道保险）。
    """
    cur = conn.cursor()
    cur.execute('BEGIN')
    try:
        # 3.1 合并：给已有行补来源
        for key, old, entry in merges:
            word, target, rtype = key
            sources = old['sources'] + [entry['source']]
            refs = old['refs'] + [entry.get('ref', {})]
            cur.execute('UPDATE relations SET sources = ?, refs = ? WHERE id = ?',
                        (json.dumps(sources, ensure_ascii=False),
                         json.dumps(refs, ensure_ascii=False), old['id']))
            cur.execute(
                'INSERT INTO relation_categories '
                '(relation_id, source, category, sub_category, detail_category, extra) '
                'VALUES (?, ?, ?, ?, ?, ?)', _cat_tuple(old['id'], entry))

        # 3.2 新插入：先插关系行拿 id，再插分类行
        n_cat = 0
        for rec, entry in inserts:
            cur.execute(
                'INSERT INTO relations (word, target, relation_type, sources, refs) '
                'VALUES (?, ?, ?, ?, ?)',
                (rec['word'], rec['target'], rec['relation_type'],
                 json.dumps([entry['source']], ensure_ascii=False),
                 json.dumps([entry.get('ref', {})], ensure_ascii=False)))
            rel_id = cur.lastrowid
            cur.execute(
                'INSERT INTO relation_categories '
                '(relation_id, source, category, sub_category, detail_category, extra) '
                'VALUES (?, ?, ?, ?, ?, ?)', _cat_tuple(rel_id, entry))
            n_cat += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(inserts), len(merges), n_cat + len(merges)


# ---------------------------------------------------------------------------
# 4. 对账快照
# ---------------------------------------------------------------------------
def snapshot(conn, deep=False):
    """对账快照。

    deep=True 时才跑两项全表不变量检验 —— 它们要扫 460 万行，几十秒级，
    干跑阶段不值得付这个成本，但**写入前后各跑一次**才是硬证据。
    """
    cur = conn.cursor()
    snap = {
        'relations_total': cur.execute('SELECT COUNT(*) FROM relations').fetchone()[0],
        'categories_total': cur.execute('SELECT COUNT(*) FROM relation_categories').fetchone()[0],
        'by_type': dict(cur.execute(
            'SELECT relation_type, COUNT(*) FROM relations GROUP BY 1').fetchall()),
        'by_type_sources': dict(
            ((t, s), n) for t, s, n in cur.execute(
                'SELECT relation_type, sources, COUNT(*) FROM relations '
                'WHERE relation_type IN (%s) GROUP BY 1,2' % ','.join('?' * len(NEW_TYPES)),
                NEW_TYPES).fetchall()),
        'rel_without_cat': None,
        'dup_keys': None,
    }
    if deep:
        snap['rel_without_cat'] = cur.execute(
            'SELECT COUNT(*) FROM relations r WHERE NOT EXISTS '
            '(SELECT 1 FROM relation_categories c WHERE c.relation_id = r.id)').fetchone()[0]
        snap['dup_keys'] = cur.execute(
            'SELECT COUNT(*) FROM (SELECT word, target, relation_type FROM relations '
            'GROUP BY 1,2,3 HAVING COUNT(*) > 1)').fetchone()[0]
    return snap


def print_snapshot(title, snap):
    print('  [%s] relations=%s  relation_categories=%s' % (
        title, fmt(snap['relations_total']), fmt(snap['categories_total'])))
    if snap['rel_without_cat'] is not None:
        print('        无分类行的关系 = %s ；重复 key 组 = %s'
              % (fmt(snap['rel_without_cat']), fmt(snap['dup_keys'])))
    else:
        print('        （未做全表不变量检验；加 --deep 或 --apply 才会跑）')


def diff_snapshot(before, after):
    """返回「旧类型一行没变」的判据结果。只有 NEW_TYPES 允许变。"""
    problems = []
    for t, n in before['by_type'].items():
        if t in NEW_TYPES:
            continue
        if after['by_type'].get(t) != n:
            problems.append('旧类型 %s 行数变了：%s → %s'
                            % (t, fmt(n), fmt(after['by_type'].get(t, 0))))
    return problems


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description='WordNet 11 个新关系字段增量回填')
    ap.add_argument('--db', required=True, help='目标 SQLite（vocabulary.db）')
    ap.add_argument('--wordnet', required=True, help='wordnet.jsonl')
    ap.add_argument('--apply', action='store_true', help='真正写入（默认只干跑）')
    ap.add_argument('--no-backup', action='store_true', help='写入前不备份 DB（不推荐）')
    ap.add_argument('--deep', action='store_true',
                    help='连全表不变量检验一起跑（写入模式下自动开启）')
    args = ap.parse_args()

    # 写入模式一律做全表不变量检验：没有它就没有「旧数据一条没变」的硬证据
    deep = args.deep or args.apply

    print('=' * 78)
    print('WordNet 新关系字段增量回填　%s' % ('【APPLY 真写】' if args.apply else '【DRY-RUN 干跑】'))
    print('=' * 78)
    print('  目标库  : %s' % args.db)
    print('  词网源  : %s' % args.wordnet)
    print('  目标类型: %s' % ', '.join(NEW_TYPES))
    print()

    if not os.path.exists(args.wordnet):
        print('❌ wordnet 源不存在: %s' % args.wordnet)
        return 2
    if not os.path.exists(args.db):
        print('❌ 目标库不存在: %s' % args.db)
        return 2

    # ---- 抽取 ----
    t0 = time.time()
    new_rels = load_new_relations(args.wordnet)
    print('  抽取完成：%s 条（去重后）· %.1fs' % (fmt(len(new_rels)), time.time() - t0))
    per_type = Counter(r['relation_type'] for r in new_rels.values())
    for t in NEW_TYPES:
        print('      %-14s %9s' % (t, fmt(per_type.get(t, 0))))

    # ---- 现状 ----
    conn = sqlite3.connect(args.db)
    # 关掉 python 的隐式事务，让 apply_plan 自己 BEGIN/COMMIT/ROLLBACK —— 只有这样才能
    # 保证「要么全成、要么全不动」。用默认的隐式事务时，显式 BEGIN 会报
    # "cannot start a transaction within a transaction"。
    conn.isolation_level = None
    before = snapshot(conn, deep=deep)
    print()
    print('写入前：')
    print_snapshot('before', before)

    existing = fetch_existing(conn, NEW_TYPES)
    inserts, merges, skips = plan(existing, new_rels)
    print()
    print('  库里已有的目标类型行 = %s' % fmt(len(existing)))
    print('  计划：新插入 %s 条 / 合并来源 %s 条 / 跳过（已是 wordnet）%s 条'
          % (fmt(len(inserts)), fmt(len(merges)), fmt(len(skips))))
    mg = Counter(k[2] for k, _, _ in merges)
    if mg:
        print('  合并明细: %s' % ', '.join('%s=%s' % (t, fmt(n)) for t, n in sorted(mg.items())))

    if not args.apply:
        print()
        print('  ★ 干跑结束，未写任何东西。加 --apply 才会落库。')
        conn.close()
        return 0

    # ---- 备份（可回滚的第二道保险；第一道是单事务 rollback）----
    if not args.no_backup:
        bak = args.db + '.pre_relations_backfill.bak'
        if os.path.exists(bak):
            print('  备份已存在，跳过：%s' % bak)
        else:
            print()
            print('  备份中 → %s' % bak)
            t1 = time.time()
            shutil.copy2(args.db, bak)
            print('    完成 %s 字节 · %.1fs' % (fmt(os.path.getsize(bak)), time.time() - t1))

    # ---- 写入 ----
    print()
    print('  写入中（单事务）...')
    t1 = time.time()
    n_ins, n_mrg, n_cat = apply_plan(conn, inserts, merges)
    print('    完成：新插入 %s / 合并 %s / 分类行 %s · %.1fs'
          % (fmt(n_ins), fmt(n_mrg), fmt(n_cat), time.time() - t1))

    # ---- 对账 ----
    after = snapshot(conn, deep=deep)
    print()
    print('写入后：')
    print_snapshot('after', after)
    print()
    print('  Delta：relations %+d ；relation_categories %+d'
          % (after['relations_total'] - before['relations_total'],
             after['categories_total'] - before['categories_total']))

    ok = True
    for t in NEW_TYPES:
        print('      %-14s %9s → %9s' % (
            t, fmt(before['by_type'].get(t, 0)), fmt(after['by_type'].get(t, 0))))

    problems = diff_snapshot(before, after)
    if problems:
        ok = False
        print()
        print('  ❌ 旧数据被动到了（不该发生）：')
        for p in problems:
            print('     - %s' % p)
    if after['rel_without_cat'] is not None and after['rel_without_cat'] != 0:
        ok = False
        print('  ❌ 出现没有分类行的关系 %s 条（破坏了「每条关系至少一个分类槽」的不变量）'
              % fmt(after['rel_without_cat']))
    if (before['dup_keys'] is not None
            and after['dup_keys'] != before['dup_keys']):
        ok = False
        print('  ❌ 重复 key 组数变了：%s → %s（不该引入新的重复）'
              % (fmt(before['dup_keys']), fmt(after['dup_keys'])))

    print()
    print('  ✅ 对账通过：旧类型行数一条没变，新类型已就位，分类槽完整性保持。'
          if ok else '  ❌ 对账未通过，见上。')
    conn.close()
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
