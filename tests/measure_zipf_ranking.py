#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""词族排序：加当代词频**前后各出一份对照**（V11.39，只读）

`docs/EXTERNAL_DATA_SOURCES.md` §5 对第 3 步的验收口径写的是「词族排序改动前后各出一份
对照」—— 这个脚本就是那份对照，不手抄数字。

做法：同一批词干、同一份代码，**只切换词频库在不在**：
  · 之前 = 不挂 wordfreq 库（等价于 V11.18 的口径：Brown 次数 → 义项数 → 共享词干数）
  · 之后 = 挂上 `data/wordfreq.db`（Zipf → Brown 次数 → 义项数）
两次都走生产代码 `word_family.get_family()`，不另写一份排序键 —— 否则比的不是「改动前后」，
而是「我的另一份实现」。

词干样本是确定性的：`family_stems` 里成员数 8–200 的、按成员数降序取前 400 个。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_zipf_ranking.py
    ./venv_rag/Scripts/python.exe tests/measure_zipf_ranking.py --stems 800 --examples 15
"""
import argparse
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import word_family as wf  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
ZIPF_DB = os.path.join(ROOT, 'data', 'wordfreq.db')


def sample_stems(limit):
    conn = sqlite3.connect('file:%s?mode=ro' % FAMILY_DB.replace('\\', '/'), uri=True)
    try:
        return [r[0] for r in conn.execute(
            'SELECT stem FROM family_stems GROUP BY stem '
            'HAVING COUNT(*) BETWEEN 8 AND 200 ORDER BY COUNT(*) DESC, stem LIMIT ?',
            (limit,))]
    finally:
        conn.close()


def dump(tag, stems, limit):
    out = {}
    for s in stems:
        d = wf.get_family(s, limit=limit)
        out[s] = ([m['word'] for m in d['members']], d['signals'])
    return out


def main():
    ap = argparse.ArgumentParser(description='词族排序改动前后对照（V11.39，只读）')
    ap.add_argument('--stems', type=int, default=400)
    ap.add_argument('--limit', type=int, default=100, help='每个词族取多少个成员来排（默认 100）')
    ap.add_argument('--examples', type=int, default=10)
    a = ap.parse_args()

    if not os.path.exists(ZIPF_DB):
        print('缺 %s —— 先跑 data_processing/build_wordfreq.py --apply' % ZIPF_DB)
        return 2

    wf.set_main_db(MAIN_DB)
    wf.set_family_db(FAMILY_DB)

    stems = sample_stems(a.stems)
    print('词干样本 %d 个（family_stems 里成员数 8–200，按成员数降序）' % len(stems))

    # 之前：不挂词频库
    wf.set_zipf_db('/nonexistent/no-wordfreq.db')
    before = dump('before', stems, a.limit)
    # 之后：挂上真库
    wf.set_zipf_db(ZIPF_DB)
    after = dump('after', stems, a.limit)
    wf.set_zipf_db(ZIPF_DB)

    top1 = top5 = 0
    members = brown_zero = zipf_hit = 0
    examples = []
    for s in stems:
        b, nb = before[s][0], after[s][0]
        if not nb:
            continue
        if b[:1] != nb[:1]:
            top1 += 1
        if b[:5] != nb[:5]:
            top5 += 1
        if len(examples) < a.examples and b[:8] != nb[:8]:
            examples.append((s, b[:8], nb[:8]))

    # 覆盖率：用「之后」那次响应里的 signals（total 是全部候选，不是前 N 条）
    for s in stems:
        sg = after[s][1]
        members += sg['zipf']['total']
        zipf_hit += sg['zipf']['covered']
        brown_zero += sg['brown']['total'] - sg['brown']['covered']

    n = len(stems)
    print('\n【顺序变化】top1 变了 %d / %d = %.2f%%；top5 变了 %d / %d = %.2f%%'
          % (top1, n, 100.0 * top1 / max(n, 1), top5, n, 100.0 * top5 / max(n, 1)))
    print('【覆盖率】候选成员共 %s 个：当代词频命中 %s = %.2f%%；'
          'Brown 命中 %s = %.2f%%（**缺失** %s）'
          % (format(members, ','), format(zipf_hit, ','),
             100.0 * zipf_hit / max(members, 1),
             format(members - brown_zero, ','),
             100.0 * (members - brown_zero) / max(members, 1),
             format(brown_zero, ',')))

    print('\n【例子】前 8 名对比（之前 = 只有 Brown；之后 = 当代词频优先）')
    for s, b, n2 in examples:
        print('  词根 %r' % s)
        print('    之前 ' + ' > '.join(b))
        print('    之后 ' + ' > '.join(n2))

    print('\n注：顺序变化**不等于改进**。判断标准是外部英语事实（`cryptography` 比 '
          '`cryptozoic` 常用），守卫 `tests/check_wordfreq.py` §5 钉的就是这类事实。')
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
