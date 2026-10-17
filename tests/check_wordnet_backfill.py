#!/usr/bin/env python3
"""回填脚本的**小库守卫**：用真实 schema 在临时库上演练一遍，不碰 4.26 GB 主库。

为什么要有它
------------
`backfill_wordnet_relations.py` 会往 4.26 GB 的主库里写 30 万行，而其中有一条
**合并**路径（wordnet 的 meronym 撞上库里已有的 kaikki meronym）—— 这条路径在主库上
一旦写错就得回滚整库。所以先在临时库上把它跑通、跑出断言，再动主库。

守的是这几条不变量（每条都能红）：
  1. 新插入行的 sources/refs 形状与全量流水线一致（["wordnet"] / [{"line_num","pos"}]）
  2. 撞 key 时**不改 key、不加行**：只把 'wordnet' 追加到 sources 尾部（顺序 kaikki→wordnet）
  3. 合并行**多出一条** source='wordnet' 的分类行，且 extra 里带 pos
  4. 「每条关系至少一个分类槽」不被破坏
  5. 幂等：第二次 plan 必须是 0 插入 / 0 合并 / 全跳过
  6. 旧行（(word,target,type) 集合）一条没变

用法：
    ./venv_rag/Scripts/python.exe tests/check_wordnet_backfill.py
"""

import json
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

REAL_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

from backfill_wordnet_relations import (  # noqa: E402
    NEW_TYPES, apply_plan, fetch_existing, load_new_relations, plan, snapshot,
)
from wordnet_fields import FIELD_TO_RELATION_TYPE, NEW_FIELDS  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=''):
    if cond:
        PASS.append(name)
        print('  ✅ %s' % name)
    else:
        FAIL.append(name)
        print('  ❌ %s   %s' % (name, detail))


def real_schema():
    """从真库读 DDL —— 保证临时库与主库**同一份** schema，而不是另抄一份。"""
    conn = sqlite3.connect('file:%s?mode=ro' % REAL_DB, uri=True)
    cur = conn.cursor()
    out = {}
    for name in ('relations', 'relation_categories'):
        row = cur.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()
        out[name] = row[0] if row else None
    conn.close()
    return out


def make_tmp_db(schema):
    fd, path = tempfile.mkstemp(suffix='.db', prefix='wb_backfill_test_')
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.isolation_level = None
    cur = conn.cursor()
    for name in ('relations', 'relation_categories'):
        if not schema[name]:
            raise RuntimeError('真库里找不到 %s 的 DDL' % name)
        cur.execute(schema[name])
    cur.execute('CREATE INDEX idx_relations_word_type ON relations(word, relation_type)')
    cur.execute('CREATE INDEX idx_categories_relation ON relation_categories(relation_id)')

    # 种子：两条 kaikki 的 meronym（其中一条将撞 wordnet 的 key）
    seeds = [
        (1, 'dictionary', 'vocabularium', 'meronym', '["kaikki"]', '[{"line_num": 1}]'),
        (2, 'tree', 'branch', 'meronym', '["kaikki"]', '[{"line_num": 7}]'),
    ]
    cur.executemany('INSERT INTO relations (id, word, target, relation_type, sources, refs) '
                    'VALUES (?,?,?,?,?,?)', seeds)
    cur.executemany('INSERT INTO relation_categories '
                    '(relation_id, source, category, sub_category, detail_category, extra) '
                    'VALUES (?,?,?,?,?,?)',
                    [(1, 'kaikki', '语义关系', 'meronym', 'meronyms', '{}'),
                     (2, 'kaikki', '语义关系', 'meronym', 'meronyms', '{}')])
    return path, conn


def make_wordnet_jsonl(path):
    """造一份最小 wordnet.jsonl：11 个新字段各出一条，外加一条老字段做对照。"""
    recs = [
        # tree -> branch 会与种子第 2 条撞 key（wordnet 的 meronyms）
        {'word': 'tree', 'pos': 'n', 'meronyms': ['branch'],
         'holonyms': ['forest'], 'topic_domains': ['botany']},
        {'word': 'buy', 'pos': 'v', 'entailments': ['pay'], 'verb_groups': ['purchase'],
         'region_domains': ['US'], 'usage_domains': ['informal']},
        {'word': 'rain', 'pos': 'v', 'causes': ['wet'], 'also_see': ['snow']},
        {'word': 'sweet', 'pos': 'a', 'attribute': ['sweetness']},
        # related_words 属于**老**映射，确保 only_types 把它滤掉了
        {'word': 'fast', 'pos': 'a', 'similar_to': ['quick'], 'related_words': ['speedy']},
    ]
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')


def main():
    print('=' * 78)
    print('回填脚本小库守卫（真实 schema，临时库，不碰主库）')
    print('=' * 78)
    if not os.path.exists(REAL_DB):
        print('⚠️  找不到主库 %s，无法取真实 schema，跳过。' % REAL_DB)
        return 0

    schema = real_schema()
    db_path, conn = make_tmp_db(schema)
    tmp_dir = tempfile.mkdtemp(prefix='wb_backfill_jsonl_')
    wn_path = os.path.join(tmp_dir, 'wordnet.jsonl')
    make_wordnet_jsonl(wn_path)
    print('  临时库: %s' % db_path)
    print('  临时源: %s' % wn_path)
    print()

    try:
        before = snapshot(conn, deep=True)
        old_keys = set(
            (w, t, ty) for w, t, ty in conn.execute(
                'SELECT word, target, relation_type FROM relations'))

        new_rels = load_new_relations(wn_path)
        print('  抽取: %d 条 %s' % (len(new_rels), sorted(
            {r['relation_type'] for r in new_rels.values()})))
        print()

        check('1.1 老类型 related 被 only_types 滤掉',
              all(r['relation_type'] in NEW_TYPES for r in new_rels.values()))
        # 11 个字段必须各产出一个类型（期望值由权威映射推出，不手抄）
        expect_types = {FIELD_TO_RELATION_TYPE[f] for f in NEW_FIELDS}
        check('1.2 11 个新字段各产出一个类型（共 %d 个）' % len(expect_types),
              {r['relation_type'] for r in new_rels.values()} == expect_types,
              str(sorted({r['relation_type'] for r in new_rels.values()})))
        check('1.3 老字段 related_words 没有混进来',
              'related' not in {r['relation_type'] for r in new_rels.values()})

        existing = fetch_existing(conn, NEW_TYPES)
        inserts, merges, skips = plan(existing, new_rels)
        check('2.1 计划：1 条合并（tree→branch）、其余插入、0 跳过',
              len(merges) == 1 and len(skips) == 0 and len(inserts) == len(new_rels) - 1,
              'inserts=%d merges=%d skips=%d' % (len(inserts), len(merges), len(skips)))
        check('2.2 被合并的正是 (tree, branch, meronym)',
              len(merges) == 1 and merges[0][0] == ('tree', 'branch', 'meronym'),
              str(merges[0][0]) if merges else 'no merge')

        n_ins, n_mrg, n_cat = apply_plan(conn, inserts, merges)
        check('3.1 写入计数 = 计划', n_ins == len(inserts) and n_mrg == len(merges),
              'ins=%d mrg=%d' % (n_ins, n_mrg))

        # ---- 合并行形态 ----
        row = conn.execute(
            'SELECT id, sources, refs FROM relations WHERE word=? AND target=? AND relation_type=?',
            ('tree', 'branch', 'meronym')).fetchone()
        check('4.1 合并行 id 未变（没删旧行重插）', row is not None and row[0] == 2,
              str(row[0]) if row else 'row missing')
        src = json.loads(row[1]) if row else []
        refs = json.loads(row[2]) if row else []
        check('4.2 sources = ["kaikki","wordnet"]（顺序与全量流水线一致）',
              src == ['kaikki', 'wordnet'], str(src))
        check('4.3 refs 追加了一条且原 ref 未动',
              len(refs) == 2 and refs[0] == {'line_num': 7} and 'line_num' in refs[1]
              and refs[1].get('pos') == 'n', str(refs))

        catrows = conn.execute(
            'SELECT source, category, sub_category, detail_category, extra '
            'FROM relation_categories WHERE relation_id = 2').fetchall()
        check('4.4 合并行现在有 2 条分类行', len(catrows) == 2, str(catrows))
        wncat = [c for c in catrows if c[0] == 'wordnet']
        check('4.5 新分类行落的是「语义关系/部分整体关系/部分词（组成部分）」且 extra 带 pos',
              len(wncat) == 1 and wncat[0][1:4] == (
                  '语义关系', '部分整体关系', '部分词（组成部分）')
              and json.loads(wncat[0][4]).get('pos') == '名词', str(wncat))

        # ---- 新插入行形态 ----
        nrow = conn.execute(
            'SELECT sources, refs FROM relations WHERE word=? AND target=? AND relation_type=?',
            ('buy', 'pay', 'entailment')).fetchone()
        check('5.1 新插入行 sources=["wordnet"]、refs 单条含 pos',
              nrow is not None and json.loads(nrow[0]) == ['wordnet']
              and len(json.loads(nrow[1])) == 1, str(nrow))

        # ---- 全局不变量 ----
        after = snapshot(conn, deep=True)
        check('6.1 每条关系都有分类行', after['rel_without_cat'] == 0,
              str(after['rel_without_cat']))
        check('6.2 没有引入重复 key', after['dup_keys'] == before['dup_keys'],
              '%s -> %s' % (before['dup_keys'], after['dup_keys']))
        new_keys = set((w, t, ty) for w, t, ty in conn.execute(
            'SELECT word, target, relation_type FROM relations'))
        check('6.3 旧 key 集合是子集（一条没少）', old_keys <= new_keys,
              str(old_keys - new_keys))
        check('6.4 只多了该多的行数',
              len(new_keys) - len(old_keys) == len(inserts),
              '%d vs %d' % (len(new_keys) - len(old_keys), len(inserts)))

        # ---- 幂等 ----
        existing2 = fetch_existing(conn, NEW_TYPES)
        ins2, mrg2, sk2 = plan(existing2, new_rels)
        check('7.1 幂等：重跑 plan 为 0 插入 / 0 合并 / 全跳过',
              len(ins2) == 0 and len(mrg2) == 0 and len(sk2) == len(new_rels),
              'ins=%d mrg=%d skip=%d' % (len(ins2), len(mrg2), len(sk2)))

    finally:
        conn.close()
        for p in (db_path, wn_path):
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass

    print()
    print('=' * 78)
    print('通过 %d / %d' % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print('失败：')
        for f in FAIL:
            print('   - %s' % f)
        return 1
    print('✅ 全部通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
