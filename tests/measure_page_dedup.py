# -*- coding: utf-8 -*-
"""阶段 3 前置量测（二）：**一个词页内部**有多少条是重复的。

为什么单独量这一件事：`tests/measure_translate_batch.py` 已经证明了两条路都不通 ——
① 并发 31 条只快 1.28×（Ollama `NUM_PARALLEL` 默认 1，线程只是在排队）；
② 让模型一次翻 N 条不可靠（JSON 模式返回 object、编号模式 31 进 32 出）。
但 `hood` 那 31 条里，「Particular parts of conveyances」出现 5 次、「Various body parts」
出现 4 次、还有两条逐字相同 —— **页内去重是确定性的**，不依赖模型听话。

这个脚本只读库，回答三个问题：
  1. 前端真会发的那一批（释义 + 例句 + 词源）里，有多少条是**页内重复**的？
  2. 去重后还剩多少条要真翻（= 模型调用次数）？
  3. 折叠态（只翻可见 2 条例句）和展开态分别省多少？

用法：
    ./venv_rag/Scripts/python.exe tests/measure_page_dedup.py
    ./venv_rag/Scripts/python.exe tests/measure_page_dedup.py --sample 500
"""

import argparse
import json
import os
import random
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

# 前端常量（frontend/vue_latest/js/app.js）
EXAMPLES_PREVIEW_COUNT = 2      # 折叠时只翻前 2 条例句
EX_TRANSLATE_LIMIT = 10         # 展开后的上限


def norm(s):
    """与 tm_store.normalize_key 同一口径：去首尾空白 + 折叠空白，不小写。"""
    return ' '.join(s.split())


def page_of(defs, examples, etym, ex_limit):
    out = []
    for d in defs:
        if d:
            out.append(('def', d))
    for e in examples[:ex_limit]:
        if e:
            out.append(('example', e))
    if etym:
        out.append(('etymology', etym))
    return out


def parse_arr(raw):
    if not raw:
        return []
    try:
        arr = json.loads(raw)
    except ValueError:
        return []
    out = []
    for x in arr:
        t = x.get('text') if isinstance(x, dict) else x
        if isinstance(t, str) and t.strip():
            out.append(t.strip())
    return out


def sample_rows(conn, n, seed):
    """按 rowid 抽。

    ⚠️ 两个坑都踩过：`LIMIT 1 OFFSET n` 在 238 万行上是 O(n)（200 次跑不完）；
    `ORDER BY random() LIMIT n` 是全表随机排序，同样吃满一遍全表。
    这里在 [min(rowid), max(rowid)] 里随机取点、各走一次 `rowid >= ? LIMIT 1`
    —— 索引查找，单次 O(log n)，样本量线性。
    """
    lo, hi, total = conn.execute(
        'SELECT MIN(rowid), MAX(rowid), COUNT(*) FROM words').fetchone()
    if not total:
        return []
    if lo == hi:
        targets = [lo]
    else:
        targets = sorted(set(random.randint(lo, hi) for _ in range(n)))
    out, seen = [], set()
    for r in targets:
        row = conn.execute(
            'SELECT id, word, definitions, examples, etymology_text FROM words '
            'WHERE rowid >= ? ORDER BY rowid LIMIT 1', (r,)).fetchone()
        if row and row[0] not in seen:
            seen.add(row[0])
            out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sample', type=int, default=400)
    ap.add_argument('--seed', type=int, default=20261020)
    args = ap.parse_args()

    random.seed(args.seed)
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    try:
        rows = sample_rows(conn, args.sample, args.seed)
    finally:
        conn.close()
    print('样本 %d 行（按 id 随机）' % len(rows))

    # 两种视图：折叠（只翻可见 2 条例句）/ 展开（翻到上限）
    views = {'folded': EXAMPLES_PREVIEW_COUNT,
             'expanded': EX_TRANSLATE_LIMIT}
    agg = {k: {'pages': 0, 'total': 0, 'distinct': 0,
               'words_with_dup': 0, 'max_dup': 0, 'zero': 0} for k in views}
    worst = []

    for _id, word, defs_raw, ex_raw, etym in rows:
        defs = parse_arr(defs_raw)
        exs = parse_arr(ex_raw)
        for vk, lim in views.items():
            page = page_of(defs, exs, (etym or '').strip(), lim)
            if not page:
                agg[vk]['zero'] += 1
                continue
            keys = [norm(t) for _, t in page]
            uniq = list(dict.fromkeys(keys))
            a = agg[vk]
            a['pages'] += 1
            a['total'] += len(keys)
            a['distinct'] += len(uniq)
            saved = len(keys) - len(uniq)
            if saved:
                a['words_with_dup'] += 1
                a['max_dup'] = max(a['max_dup'], saved)
                if vk == 'folded':
                    worst.append((saved, word, len(keys), len(uniq)))
    print()

    for vk in ('folded', 'expanded'):
        a = agg[vk]
        if not a['pages']:
            continue
        print('=== %s（例句上限 %d）===' % (vk, views[vk]))
        print('   有内容的页: %d 条，空页 %d' % (a['pages'], a['zero']))
        print('   页内请求总数: %d 条' % a['total'])
        print('   去重后: %d 条（省 %d 条 = %.1f%%）'
              % (a['distinct'], a['total'] - a['distinct'],
                 100.0 * (a['total'] - a['distinct']) / a['total'] if a['total'] else 0))
        print('   平均每页: %.2f 条 → %.2f 条' % (a['total'] / a['pages'], a['distinct'] / a['pages']))
        print('   有重复的页: %d / %d = %.1f%%；单页最多省 %d 条'
              % (a['words_with_dup'], a['pages'],
                 100.0 * a['words_with_dup'] / a['pages'], a['max_dup']))
        print()

    # 分类别看：释义/例句/词源 各自有多少重复（在同一次遍历里算，不重新抽样 ——
    # 抽样两次会让两段数字口径不同，看起来像互相矛盾）
    kind_tot = {'def': 0, 'example': 0, 'etymology': 0}
    kind_dup = {'def': 0, 'example': 0, 'etymology': 0}
    for _id, word, defs_raw, ex_raw, etym in rows:
        page = page_of(parse_arr(defs_raw), parse_arr(ex_raw),
                       (etym or '').strip(), EXAMPLES_PREVIEW_COUNT)
        seen = set()
        for kind, t in page:
            k = norm(t)
            kind_tot[kind] += 1
            if k in seen:
                kind_dup[kind] += 1
            seen.add(k)

    worst.sort(reverse=True)
    print('=== 分类别（folded 视图，按出现次数）===')
    for kind in ('def', 'example', 'etymology'):
        t, d = kind_tot[kind], kind_dup[kind]
        print('   %-10s 请求 %6d 条，其中页内重复 %5d 条 = %.1f%%'
              % (kind, t, d, 100.0 * d / t if t else 0))
    print('\n=== 重复最多的 10 个词（folded）===')
    for saved, word, tot, uni in worst[:10]:
        print('   %-18s %2d 条 → %2d 条（省 %d）' % (word, tot, uni, saved))

    print('\n结论口径提醒：这里是**页内**去重，和 measure_tm_scope 的**跨词**复用是两回事，')
    print('别相加，也别拿这个数当 TM 的命中率。')


if __name__ == '__main__':
    main()
