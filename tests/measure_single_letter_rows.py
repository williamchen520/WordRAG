#!/usr/bin/env python3
"""量 collocations.db 里残留的单字母行（临时脚本，可删）。

为什么要单独量：单字母碎片（`U.S.` 的 U/S、`P & G` 的 P/G、`a k a` 的 a/k/a）
与真词 `a` / `I` **形态上无法区分** —— 都是「一个字母 + 前后空白」。
所以删之前必须先把代价摆出来：删掉的 10,620 行里，有多少是真词 `a`/`i` 的行。
"""
import os
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'collocations.db')


def main():
    conn = sqlite3.connect(DB)
    total = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
    print('总行数 %d' % total)

    rows = conn.execute(
        'SELECT word, side, colloc, count, pos FROM collocations '
        'WHERE LENGTH(word) = 1 OR LENGTH(colloc) = 1').fetchall()
    print('单字母行 %d' % len(rows))

    by_letter = Counter()
    by_col = Counter()
    for w, _s, c, _n, _p in rows:
        if len(w) == 1:
            by_letter[w] += 1
            by_col['target(word)'] += 1
        if len(c) == 1:
            by_letter[c] += 1
            by_col['colloc'] += 1
    print()
    print('== 按列 ==')
    for k, v in sorted(by_col.items(), key=lambda kv: -kv[1]):
        print('  %-14s %d' % (k, v))
    print()
    print('== 按字母（含 a / i）==')
    for k, v in sorted(by_letter.items(), key=lambda kv: -kv[1]):
        tag = ''
        if k in ('a', 'i'):
            tag = '  ← 真词'
        print('  %-2s %6d%s' % (k, v, tag))

    ai = sum(v for k, v in by_letter.items() if k in ('a', 'i'))
    other = sum(v for k, v in by_letter.items() if k not in ('a', 'i'))
    print('  真词 a/i: %d / 其它字母: %d' % (ai, other))

    # ---- 单字母行里 target 侧与 colloc 侧的典型上下文 ----
    print()
    print('== 样本：colloc 是单字母的高频行 ==')
    for r in conn.execute(
            'SELECT word, side, colloc, count, pos FROM collocations '
            'WHERE LENGTH(colloc) = 1 ORDER BY count DESC LIMIT 15'):
        print('   %-14s %s %-3s %5d  %s' % (r[0], r[1], r[2], r[3], r[4]))
    print('== 样本：target 是单字母的行 ==')
    for r in conn.execute(
            'SELECT word, side, colloc, count FROM collocations '
            'WHERE LENGTH(word) = 1 ORDER BY count DESC LIMIT 15'):
        print('   %-3s %s %-14s %5d' % (r[0], r[1], r[2], r[3]))

    # ---- targets 表里有多少单字母 target（删完行它们会变成孤儿）----
    t = conn.execute(
        "SELECT word, freq, pos FROM targets WHERE LENGTH(word) = 1").fetchall()
    print()
    print('== targets 表里的单字母 target：%d 个 ==' % len(t))
    for r in t:
        print('   %-3s freq=%-8d pos=%s' % (r[0], r[1], r[2]))

    # ---- 删完后每个 target 还剩几行（只看会受影响的）----
    print()
    print('== 删行后可能变空的 target ==')
    for (w,) in conn.execute(
            "SELECT DISTINCT word FROM collocations WHERE LENGTH(word) = 1").fetchall():
        n_all = conn.execute(
            'SELECT COUNT(*) FROM collocations WHERE word = ?', (w,)).fetchone()[0]
        n_del = conn.execute(
            'SELECT COUNT(*) FROM collocations WHERE word = ? AND '
            '(LENGTH(word) = 1 OR LENGTH(colloc) = 1)', (w,)).fetchone()[0]
        print('   %-3s 现有 %4d 行，删掉 %4d 行，剩 %4d 行' % (w, n_all, n_del, n_all - n_del))
    return 0


if __name__ == '__main__':
    sys.exit(main())
