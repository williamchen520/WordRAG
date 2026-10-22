#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.97 词源树：这条数据到底有多少、切得动多少（**全量计数，不抽样** —— 铁律 42）。

由来：`words.etymology_text` 里有一批是**结构化数据被压成一串行**（首行 `Etymology tree`，
后面每行「语言 + 词形」，最后才是人写的散文）。前端把它当散文渲染，用户看到的就是一团
`Proto-Indo-European *deyḱ- Proto-Italic *deikō …`（`biology` 那张截图最上面那段）。

`web_service/etymology_split.py` 的模块头写了「量过的数」，**那些数的来源就是本脚本**。
改动切分规则（阈值 / 引导词）之后必须重跑，把模块头的表更新掉 —— 否则头部那张表就开始撒谎。

量七件事：
  A. `words` 总行数 / `etymology_text` 非空行数
  B. 首行是 `Etymology tree` 的行数（这条是「本功能影响面」）
  C. **调 `split_tree` 真正切得动多少**（切不动 = 两个字段都空 = 前端退回原样，不算事故）
  D. 切不出来的那些长什么样 —— 打印样本，判断是阈值问题还是本来就没有散文
  E. 树块的行数分布（折叠标题上的「N 行」就是这个 N）
  F. 树块里的标记（`▲` / `der.` / `lbor.`）占比 —— 说明为什么它是数据不是散文
  G. 散文块长度分布（顺便看有没有「散文只有一行、被误判成树行」的反向错误）

用法：
    ./venv_rag/Scripts/python.exe tests/measure_etymology_tree.py
"""
import os
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from console_io import make_console_safe  # noqa: E402

make_console_safe()

import etymology_split  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

#: 打印几条切不出来的样本就够了；**计数是全量的，样本只是给人看的**
N_FAIL_SAMPLES = 12
N_GOOD_SAMPLES = 3
#: 高频词探针：这些词用户最容易撞见，单独看一眼切分结果
PROBES = ('dictionary', 'free', 'encyclopedia', 'biology', 'gratis')


def head(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)

    total = 0            # A：words 总行数
    has_text = 0         # A：etymology_text 非空
    marked = 0           # B：首行 Etymology tree
    split_ok = 0         # C：切出（两半都有）
    split_fail = 0       # C：切不出
    tree_lines = Counter()   # E：树块行数分布
    prose_len = []           # G：散文块长度
    marked_words = set()     # B：去重后的词形数（一行 ≠ 一个词，铁律）
    has_mark = 0             # F：树块里带 ▲ / der. / lbor. 之类的标记
    fail_samples = []
    good_samples = []

    for w, etext in conn.execute('SELECT word, etymology_text FROM words'):
        total += 1
        if not etext or not str(etext).strip():
            continue
        has_text += 1
        if not etymology_split.has_tree(etext):
            continue
        marked += 1
        marked_words.add(w)
        tree, prose = etymology_split.split_tree(etext)
        if tree and prose:
            split_ok += 1
            tree_lines[len(tree.split('\n'))] += 1
            prose_len.append(len(prose))
            if any(m in tree for m in ('\u25b2', 'der.', 'lbor.', 'bor.', 'cf.')):
                has_mark += 1
            if len(good_samples) < N_GOOD_SAMPLES and len(prose) < 200:
                good_samples.append((w, tree, prose))
        else:
            split_fail += 1
            if len(fail_samples) < N_FAIL_SAMPLES:
                fail_samples.append((w, etext[:160]))

    head('A / B：影响面')
    print('words 总行数                     : %d' % total)
    print('etymology_text 非空              : %d' % has_text)
    print('首行 = Etymology tree            : %d  (%.1f%% of 有散文)'
          % (marked, 100.0 * marked / has_text if has_text else 0))
    print('去重后词形数                      : %d  (一行 ≠ 一个词)' % len(marked_words))

    head('C：切得动多少')
    n = split_ok + split_fail
    print('切出（树 + 散文都在）             : %d  (%.1f%%)'
          % (split_ok, 100.0 * split_ok / n if n else 0))
    print('切不出（两字段都空 → 前端原样）   : %d  (%.1f%%)'
          % (split_fail, 100.0 * split_fail / n if n else 0))

    head('D：切不出来的长什么样（前 %d 条，各 160 字符）' % len(fail_samples))
    for w, s in fail_samples:
        print('--- %s' % w)
        print(s.replace('\n', ' \\n '))

    head('E：树块行数分布（折叠标题上的 N）')
    for k in sorted(tree_lines)[:15]:
        print('  %3d 行 : %d' % (k, tree_lines[k]))
    if tree_lines:
        print('  最多   : %d 行' % max(tree_lines))
        avg = sum(k * v for k, v in tree_lines.items()) / float(sum(tree_lines.values()))
        print('  平均   : %.2f 行' % avg)

    head('F：树块里带结构化标记的比例')
    print('带 ▲ / der. / lbor. / bor. / cf. : %d / %d  (%.1f%%)'
          % (has_mark, split_ok, 100.0 * has_mark / split_ok if split_ok else 0))

    head('G：散文块长度（字符）')
    if prose_len:
        prose_len.sort()
        print('  最短 : %d' % prose_len[0])
        print('  中位 : %d' % prose_len[len(prose_len) // 2])
        print('  最长 : %d' % prose_len[-1])

    head('探针：高频词切成什么样')
    for p in PROBES:
        row = conn.execute(
            'SELECT etymology_text FROM words WHERE word = ? LIMIT 1', (p,)).fetchone()
        if not row or not row[0]:
            print('--- %s : 库里没有' % p)
            continue
        tree, prose = etymology_split.split_tree(row[0])
        print('--- %s : %s' % (p, '切出' if tree else '切不出'))
        if tree:
            print('   树  : %s' % tree.replace('\n', ' / ')[:110])
            print('   散文: %s' % prose[:110])


if __name__ == '__main__':
    main()
