#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""量「翻译记忆（TM）」到底能命中多少 —— 阶段 2 的第一个问题。

`docs/TRANSLATION_PLAN.md` §3 说「32.39% 的请求是重复串」，但那个数的口径是
**全库静态去重**（1 - distinct/total）。它回答的是「如果全库都预翻过，能省多少」，
而 TM 是**按需长出来**的：只有「别人先翻过同一句」才有命中。两个数是两件事
（铁律 21：分子分母同单位；铁律 16：坐标系不同不能直接比）。

所以本脚本只量**三个互不替代的口径**：

  §1 静态重复率      全库去重 —— 只作对照，**不是** TM 命中率
  §2 跨词复用        同一个串出现在**不同 word** 下 —— TM 唯一能自己长出来的命中来源
  §3 一页的命中率    抽 N 个词，看它那 7 条请求里有多少条在别的词下也出现
                     —— 这才是「用户浏览别处之后回到这个词」的真实收益

外加两件会影响设计的：

  §4 真实文本长度    TM 一行多大 → 库会长到多大
  §5 大小写折叠值不值  `Polish`（波兰的）vs `polish`（抛光）—— 折叠会**静默错译**

另记 §6：模板层（V11.64）已经吃掉的部分不算 TM 的功劳。

跑法（只读，约 2–3 分钟）：
    ./venv_rag/Scripts/python.exe tests/measure_tm_scope.py
    ./venv_rag/Scripts/python.exe tests/measure_tm_scope.py --limit 200000   # 调试
"""
from __future__ import print_function

import argparse
import collections
import json
import os
import random
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import def_template                      # noqa: E402

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

try:
    from console_io import make_console_safe   # type: ignore
except ImportError:
    def make_console_safe():
        pass


def norm(text):
    """TM 的键归一化：**只做两件无损的事** —— 去首尾空白、折叠内部空白。

    ⚠️ **不小写**（§5 量的）：`Polish` / `polish` 是两个词，折叠后同一行会
    返回同一句译文 —— 那是静默错译，比少命中糟（铁律 30：归一化不是通则）。
    """
    return ' '.join(text.split())


class Reuse(object):
    """记「串 → 它出现在哪些 word 下」。

    只对**出现过 ≥2 次**的串保留集合（1.7M 个 distinct 释义全挂 set 是几百 MB），
    出现 1 次的串不可能跨词复用，不需要记。
    """

    __slots__ = ('first', 'dup', 'total', 'distinct')

    def __init__(self):
        self.first = {}      # norm_text -> 首次见到的 word
        self.dup = {}        # norm_text -> set(words)，只装出现过 ≥2 次的
        self.total = 0       # 原始条数
        self.distinct = 0    # 去重条数

    def add(self, text, word):
        k = norm(text)
        if not k:
            return
        self.total += 1
        w = self.first.get(k)
        if w is None:
            self.first[k] = word
            self.distinct += 1
        else:
            s = self.dup.get(k)
            if s is None:
                s = set()
                self.dup[k] = s
                s.add(w)
            s.add(word)

    def cross_word_texts(self):
        """出现在 ≥2 个不同 word 下的串数（TM 能靠别人浏览长出来的那些）。"""
        return sum(1 for s in self.dup.values() if len(s) >= 2)

    def cross_word_hits(self, texts):
        """这批文本里，有多少条能在别处找到（即：别人先翻过就有 TM 命中）。"""
        n = 0
        for t in texts:
            s = self.dup.get(norm(t))
            if s and len(s) >= 2:
                n += 1
        return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='只扫前 N 行 words（调试用）')
    ap.add_argument('--sample', type=int, default=200, help='§3 抽样词数')
    ap.add_argument('--seed', type=int, default=20261020, help='§3 抽样种子（可复现）')
    args = ap.parse_args()

    make_console_safe()
    print('库：%s' % DB)

    defs = Reuse()
    exs = Reuse()
    ety = Reuse()

    # §5 用的对照：小写后去重条数（只对释义量，够看量级）
    lower_seen = set()

    conn = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    n_rows = 0
    n_words = 0
    word_set = set()
    try:
        cur = conn.execute(
            'SELECT id, word, definitions, examples, etymology_text FROM words')
        for rowid, word, d_raw, e_raw, t_raw in cur:
            n_rows += 1
            word_set.add(word)
            if args.limit and n_rows > args.limit:
                break

            if d_raw:
                try:
                    arr = json.loads(d_raw)
                except ValueError:
                    arr = None
                if isinstance(arr, list):
                    for d in arr:
                        t = d.get('text') if isinstance(d, dict) else d
                        if isinstance(t, str) and t.strip():
                            defs.add(t, word)
                            lower_seen.add(norm(t).lower())

            if e_raw:
                try:
                    arr = json.loads(e_raw)
                except ValueError:
                    arr = None
                if isinstance(arr, list):
                    for e in arr:
                        t = e.get('text') if isinstance(e, dict) else e
                        if isinstance(t, str) and t.strip():
                            exs.add(t, word)

            if t_raw and t_raw.strip():
                ety.add(t_raw, word)
    finally:
        conn.close()

    n_words = len(word_set)
    print('扫完：%d 行 / %d 个 distinct word\n' % (n_rows, n_words))

    print('=' * 74)
    print('§1 静态重复率（全库去重）—— **只作对照，不是 TM 命中率**')
    print('=' * 74)
    for name, r in (('释义', defs), ('例句', exs), ('词源', ety)):
        if not r.total:
            continue
        print('%-4s 原始 %9d 条 ｜ 去重 %9d ｜ 重复率 %6.2f%%'
              % (name, r.total, r.distinct, 100.0 * (r.total - r.distinct) / r.total))

    print('\n§5 大小写折叠能多认多少（**只量，不用**：`Polish`/`polish` 会撞）')
    if defs.distinct:
        print('    释义：去重（保原样）%9d ｜ 再折叠小写 %9d ｜ 多认 %6.2f%%'
              % (defs.distinct, len(lower_seen),
                 100.0 * (defs.distinct - len(lower_seen)) / defs.distinct))

    print('\n' + '=' * 74)
    print('§2 跨词复用 —— TM 唯一能靠「别人浏览」自己长出来的命中来源')
    print('=' * 74)
    for name, r in (('释义', defs), ('例句', exs), ('词源', ety)):
        if not r.total:
            continue
        cw = r.cross_word_texts()
        occ = sum(1 for k, s in r.dup.items() if len(s) >= 2)
        print('%-4s 去重 %9d ｜ 跨词 %8d 种（占去重 %5.2f%%）'
              % (name, r.distinct, cw, 100.0 * cw / r.distinct))
        # 出现 ≥2 次的串里有多少是真跨词的（不是同一词里重复）
        multi = len(r.dup)
        print('     出现 ≥2 次的串 %8d ｜ 其中真跨词 %8d（%5.1f%%）'
              % (multi, cw, 100.0 * cw / multi if multi else 0))

    print('\n跨词复用最多的前 10 条（释义）：')
    top = sorted(defs.dup.items(), key=lambda kv: -len(kv[1]))[:10]
    for k, s in top:
        print('  %6d 个词 ｜ %s' % (len(s), k[:70]))
    print('  它们的词数合计 %d ｜ 占全部跨词出现 %s'
          % (sum(len(s) for _, s in top),
             '%.1f%%' % (100.0 * sum(len(s) for _, s in top)
                         / max(1, sum(len(s) for s in defs.dup.values())))))

    print('\n' + '=' * 74)
    print('§6 跨词复用的释义里，模板层（V11.64）已经吃掉多少（不算 TM 的功劳）')
    print('=' * 74)
    tpl = 0
    checked = 0
    for k, s in defs.dup.items():
        if len(s) < 2:
            continue
        checked += 1
        if def_template.render(k):
            tpl += 1
    print('跨词释义 %d 条 ｜ 已被模板层处理 %d（%5.2f%%）｜ 留给 TM %d'
          % (checked, tpl, 100.0 * tpl / checked if checked else 0, checked - tpl))

    print('\n' + '=' * 74)
    print('§3 一页的命中率（抽 %d 个词，每页 = 释义 + 例句 + 词源）' % args.sample)
    print('=' * 74)
    random.seed(args.seed)
    conn = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    try:
        # ⚠️ 必须按 **rowid** 抽，不能 `LIMIT 1 OFFSET n` —— 后者在 238 万行上是
        # O(n) 扫描，200 次抽样的实测代价是**跑不完**（第一版就是这么卡住的）。
        # 这是「抽样方式本身决定代价」的又一例（铁律 13）。
        max_id = conn.execute('SELECT MAX(rowid) FROM words').fetchone()[0]
        picks = set()
        while len(picks) < args.sample * 2:
            picks.add(random.randrange(1, max_id + 1))
        pages = []
        for rid in picks:
            row = conn.execute(
                'SELECT word, definitions, examples, etymology_text FROM words '
                'WHERE rowid = ?', (rid,)).fetchone()
            if row:
                pages.append(row)
            if len(pages) >= args.sample:
                break
    finally:
        conn.close()

    pages = [p for p in pages if p[1] or p[2] or p[3]]
    tot = 0
    hit = 0
    zero_words = 0
    per_kind = collections.Counter()
    per_kind_hit = collections.Counter()
    for word, d_raw, e_raw, t_raw in pages:
        texts = []
        if d_raw:
            try:
                for d in json.loads(d_raw) or []:
                    t = d.get('text') if isinstance(d, dict) else d
                    if isinstance(t, str) and t.strip():
                        texts.append(('释义', t))
            except (ValueError, TypeError):
                pass
        if e_raw:
            try:
                for e in json.loads(e_raw) or []:
                    t = e.get('text') if isinstance(e, dict) else e
                    if isinstance(t, str) and t.strip():
                        texts.append(('例句', t))
            except (ValueError, TypeError):
                pass
        if t_raw and t_raw.strip():
            texts.append(('词源', t_raw))
        if not texts:
            continue
        h = 0
        for kind, t in texts:
            tot += 1
            per_kind[kind] += 1
            if defs.cross_word_hits([t]) + exs.cross_word_hits([t]) + ety.cross_word_hits([t]):
                hit += 1
                h += 1
                per_kind_hit[kind] += 1
        if h == 0:
            zero_words += 1
    print('页面请求 %d 条（%d 页）｜ 别人先翻过就能命中 %d 条 = %.2f%%'
          % (tot, len(pages), hit, 100.0 * hit / tot if tot else 0))
    for k in ('释义', '例句', '词源'):
        if per_kind[k]:
            print('  %-4s %6d 条 ｜ 可命中 %5d = %5.2f%%'
                  % (k, per_kind[k], per_kind_hit[k],
                     100.0 * per_kind_hit[k] / per_kind[k]))
    print('  整页一条都命不中的词：%d / %d = %.1f%%'
          % (zero_words, len(pages), 100.0 * zero_words / len(pages) if pages else 0))

    print('\n' + '=' * 74)
    print('§4 一行 TM 的成本（决定库会长多大）')
    print('=' * 74)
    def avg_len(d):
        if not d:
            return 0
        return sum(len(k) for k in d) / float(len(d))
    print('释义 去重 %9d 条 ｜ 平均 %5.1f 字符 ｜ 粗估 %.0f MB'
          % (defs.distinct, avg_len(defs.first), defs.distinct * (avg_len(defs.first) * 3 + 120) / 1048576.0))
    print('例句 去重 %9d 条 ｜ 平均 %5.1f 字符' % (exs.distinct, avg_len(exs.first)))
    print('词源 去重 %9d 条 ｜ 平均 %5.1f 字符' % (ety.distinct, avg_len(ety.first)))
    print('\n（字符按 UTF-8 中文 3 字节估；120 是行开销的粗估，不是实测）')


if __name__ == '__main__':
    main()
