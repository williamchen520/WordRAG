#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_degree_scale_verdict.py —— T10 第 9 项「程度级阶」值不值得做的终局量测

`docs/RELATION_ROADMAP.md` §16 已经判过「不做」，但那个判断里有一个数字是**估计**，
不是实测：「939 对去重后形容词量级是几百（**未下载实测，属估计**）」。
一个估计撑起来的机会成本决策，随时可能被推翻 —— 所以本脚本把数据真的拉下来量。

只读，不改任何代码、不建库。量五件事：

  §1 数据到底有多少：三套源各多少条 scale、多少行、拆开 `||` 之后多少个独立词形。
  §2 主库命中率：这些词形在主库 `words` 表里查不查得到（精确 / 各种归一化）；
     「命中」还不够 —— 有行没释义（`definitions` 空）等于点进去是空页面。
  §3 常见词暴露：用户随手查的**常见词**里，有多大比例能看到级阶？
     这一节才是「值不值得」的真分母 —— 939 对不是分母，2,890 个常用词才是。
  §4 链的形状与自洽：链有多长、一个词平均出现在几条链里、三套源之间有没有互相打脸。
  §5 增量的边界：这些词的「同族」主库是不是已经用 synonym 表达了 ——
     已经表达 → 外挂数据只补一个方向箭头；完全没表达 → 它补的不止箭头。

用法（数据 14 MB，不进仓库）：
    curl -sL -o /tmp/sa.tar.gz https://codeload.github.com/ainagari/scalar_adjs/tar.gz/refs/heads/master
    mkdir -p /tmp/scalar_adjs && tar xzf /tmp/sa.tar.gz -C /tmp/scalar_adjs --strip-components=1
    ./venv_rag/Scripts/python.exe tests/measure_degree_scale_verdict.py

    # 数据在别处：
    ... tests/measure_degree_scale_verdict.py --data-dir <数据目录>/scalar_adjs/data
"""
from __future__ import annotations

import argparse
import collections
import glob
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                    # 安全：输出编码失败不该影响量测
    pass

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FREQ_DB = os.path.join(ROOT, 'data', 'wordfreq.db')

SOURCES = ('demelo', 'crowd', 'wilkinson')
DEFAULT_DATA_DIRS = ('/tmp/scalar_adjs/data', '/tmp/scalar_adjs-master/data')


def sec(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


def find_data_dir(explicit):
    if explicit:
        if not os.path.isdir(explicit):
            sys.exit('数据目录不存在：%s' % explicit)
        return explicit
    for d in DEFAULT_DATA_DIRS:
        if os.path.isdir(d):
            return d
    sys.exit('找不到数据集。先按脚本头部两条命令下载，或用 --data-dir 指定。')


# ---------------------------------------------------------------- 解析

def split_variants(cell):
    """`scary || frightening` → ['scary', 'frightening']（同一档的异形/同义写法）。"""
    return [v.strip() for v in cell.split('||') if v.strip()]


def load_scales(data_dir):
    """返回 [(source, scale_name, [ {rank: [变体...]}, ... ])]，按 rank 升序。"""
    out = []
    for src in SOURCES:
        pattern = os.path.join(data_dir, src, 'gold_rankings', '*.rankings')
        for path in sorted(glob.glob(pattern)):
            name = os.path.basename(path)[:-len('.rankings')]
            levels = []
            with open(path, encoding='utf-8', errors='replace') as f:
                for line in f:
                    line = line.rstrip('\n')
                    if not line.strip():
                        continue
                    parts = line.split('\t')
                    if len(parts) < 2:
                        continue
                    try:
                        rank = int(parts[0].strip())
                    except ValueError:
                        continue
                    variants = split_variants(parts[1])
                    if variants:
                        levels.append((rank, variants))
            levels.sort(key=lambda x: x[0])
            if levels:
                out.append((src, name, levels))
    return out


# ---------------------------------------------------------------- 归一化

_APOS = re.compile(r"['\u2019`]")
_NONWORD = re.compile(r'[^a-z0-9 \-]')


def norm_key(text):
    """主库的键是「小写、连字符保留」的词形（`ash-gray` 就是 `ash-gray`）。
    这里只做**宽松归一化**，用来量「严格不中但归一化能中」有多少。"""
    t = text.strip().lower()
    t = _APOS.sub('', t)
    t = t.replace('_', ' ')
    t = _NONWORD.sub('', t)
    return re.sub(r'\s+', ' ', t).strip()


def candidates(term):
    """给一个词形，列出要依次试的键（严格 → 宽松）。
    顺序有意义：先试主库真键，再试归一化，最后试连字符拆开 ——
    这样「命中」永远包含「严格命中」，不会出现「宽松算中、严格算不中」的倒挂。"""
    t = term.strip().lower()
    keys = [t]
    for k in (t.replace('_', ' '), re.sub(r'\s+', ' ', t)):
        if k not in keys:
            keys.append(k)
    nk = norm_key(t)
    if nk and nk not in keys:
        keys.append(nk)
    if '-' in t:
        for k in (t.replace('-', ' '), t.replace('-', '')):
            if k not in keys:
                keys.append(k)
    return keys


# ---------------------------------------------------------------- 主库查询

class MainDB:
    def __init__(self, path):
        self.conn = sqlite3.connect('file:%s?mode=ro' % path.replace('\\', '/'), uri=True,
                                    check_same_thread=False)
        self._word_cache = {}
        self._syn_cache = {}

    def word_row(self, key):
        """该键在主库里有没有行、有没有非空释义。一行 ≠ 一个词，但这里只问「有没有内容」。"""
        if key in self._word_cache:
            return self._word_cache[key]
        row = self.conn.execute(
            'SELECT definitions FROM words WHERE word = ? '
            'ORDER BY (definitions IS NOT NULL) DESC LIMIT 1', (key,)).fetchone()
        got = (row is not None, bool(row and row[0] and row[0].strip()))
        self._word_cache[key] = got
        return got

    def synonym_count(self, word):
        if word in self._syn_cache:
            return self._syn_cache[word]
        n = self.conn.execute(
            "SELECT count(*) FROM relations WHERE word = ? AND relation_type = 'synonym'",
            (word,)).fetchone()[0]
        self._syn_cache[word] = n
        return n


def resolve(main, term):
    """返回 (层级, 命中的键)。
    层级：'exact' 严格命中且有释义 / 'exact-no-def' 有行无释义 /
          'loose' 归一化后被过 / 'miss' 主库没有。"""
    first_hit = None
    for i, key in enumerate(candidates(term)):
        exists, has_def = main.word_row(key)
        if exists and has_def:
            return ('exact' if i == 0 else 'loose'), key
        if exists and first_hit is None:
            first_hit = key
    if first_hit is not None:
        return 'exact-no-def', first_hit
    return 'miss', None


# ---------------------------------------------------------------- 主流程

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-dir', default=None,
                    help='scalar_adjs 的 data 目录（默认 /tmp/scalar_adjs/data）')
    ap.add_argument('--show-miss', type=int, default=12, help='打印多少个未命中样本')
    args = ap.parse_args()
    data_dir = find_data_dir(args.data_dir)

    scales = load_scales(data_dir)
    main_db = MainDB(MAIN_DB)

    print('程度级阶（T10 第 9 项）终局量测 —— 只读，不改代码')
    print('数据：%s' % data_dir)
    print('主库：%s' % MAIN_DB)

    # ---------------- §1 规模
    sec('§1 数据到底有多少（把「939 对」拆成可用的分母）')
    per_src = collections.Counter(s[0] for s in scales)
    for src in SOURCES:
        print('  %-10s scale %3d 条' % (src, per_src[src]))
    print('  %-10s scale %3d 条（= %s）' % ('合计', len(scales),
                                            ' + '.join(str(per_src[s]) for s in SOURCES)))

    lines = 0
    terms_by_src = collections.defaultdict(set)
    for src, name, levels in scales:
        flat = [v for _, variants in levels for v in variants]
        for _, variants in levels:
            lines += len(variants)
        terms_by_src[src].update(flat)
    all_terms = set()
    for s in terms_by_src.values():
        all_terms |= s
    print('  %-10s %d 行（每行 = 一种词形；`a || b` 算两行）' % ('词形行数', lines))
    for src in SOURCES:
        print('  %-10s %d 个独立词形' % (src, len(terms_by_src[src])))
    print('  %-10s **%d**（三套去重后的并集）' % ('独立词形', len(all_terms)))
    overlap = len(terms_by_src['demelo'] & terms_by_src['crowd'])
    print('  %-10s demelo ∩ crowd = %d 个词形' % ('跨源重叠', overlap))

    # ---------------- §2 主库覆盖
    sec('§2 主库覆盖：这些词形点得进去吗（能点进去但没释义 = 空页面）')
    verdict = collections.Counter()
    misses = []
    resolved = {}                          # term -> (level, key)
    for term in sorted(all_terms):
        level, key = resolve(main_db, term)
        verdict[level] += 1
        resolved[term] = (level, key)
        if level == 'miss':
            misses.append(term)
    total = len(all_terms)
    for level, label in (('exact', '严格命中且有释义'),
                         ('loose', '归一化后才命中'),
                         ('exact-no-def', '有行但无释义'),
                         ('miss', '主库没有')):
        n = verdict[level]
        print('  %-18s %5d  %6.2f%%' % (label, n, n * 100.0 / total))
    usable = verdict['exact'] + verdict['loose']
    print('  %-18s %5d  %6.2f%%  ← 真正能展示的' % ('可展示', usable, usable * 100.0 / total))
    if misses and args.show_miss:
        print('  未命中样本（前 %d 个，看形状）：%s'
              % (min(args.show_miss, len(misses)), ' / '.join(misses[:args.show_miss])))

    # ---------------- §3 常见词暴露
    sec('§3 常见词暴露：用户随手查的是一个常见词，它有多大概率看到级阶')
    freq = sqlite3.connect('file:%s?mode=ro' % FREQ_DB.replace('\\', '/'), uri=True)
    zipf = {w: z for w, z in freq.execute('SELECT word, zipf FROM word_zipf')}
    freq.close()
    print('  wordfreq 词表 %d 条' % len(zipf))

    usable_terms = [t for t, (lv, _) in resolved.items() if lv in ('exact', 'loose')]
    hit_zipf = [(t, zipf[t]) for t in usable_terms if t in zipf]
    print('  可展示词形里有词频数据的：%d / %d' % (len(hit_zipf), len(usable_terms)))
    if hit_zipf:
        common = [z for _, z in hit_zipf]
        common.sort()
        print('  它们的 zipf 中位数 %.2f（≥5 = 英美剧/新闻级别常用，≥4 = 常见）' % common[len(common) // 2])
        for cut in (6.0, 5.0, 4.0, 3.0):
            n = sum(1 for z in common if z >= cut)
            print('    zipf ≥ %.1f：%4d 个（%.1f%%）' % (cut, n, n * 100.0 / len(common)))

    # 反向分母：常见词里有多少落在数据里 —— 这才是「用户查的词」
    term_set = set(usable_terms)
    ranked = sorted(((z, w) for w, z in zipf.items() if w.isalpha()), reverse=True)
    for topn in (1000, 3000, 5000, 10000, 20000):
        head = ranked[:topn]
        if not head:
            continue
        n = sum(1 for z, w in head if w in term_set)
        print('  最常用 %5d 词里落在级阶数据中的：%4d（%.2f‰）'
              % (topn, n, n * 1000.0 / len(head)))

    # ---- 三个分母必须一起报：它们能差 100 倍，选错口径结论就反过来（铁律 60）
    print('\n  ⚠️ 同一份数据、三个分母（这是本项最容易被说错的数）：')
    total_mass = sum(10 ** z for z in zipf.values() if z)
    hit_mass = sum(10 ** zipf[t] for t in term_set if t in zipf)
    n_forms = main_db.conn.execute('SELECT count(DISTINCT word) FROM words').fetchone()[0]
    print('    a) 均分于主库 %d 个词形      → %.3f%%（每 1000 次查 %.1f 次）'
          % (n_forms, total / n_forms * 100, total / n_forms * 1000))
    print('    b) 均分于 wordfreq %d 个词   → %.3f%%（每 1000 次查 %.1f 次）'
          % (len(zipf), len(term_set) / len(zipf) * 100, len(term_set) / len(zipf) * 1000))
    print('    c) 按使用频率加权（真实查词分布）→ %.3f%%（每 1000 次查 %.1f 次）'
          % (hit_mass / total_mass * 100, hit_mass / total_mass * 1000))
    print('    → 文档 §16.4 用的是 a)，说的是「千分之零点几」；真实用户口径是 c)。')

    # ---------------- §4 链的形状
    sec('§4 链的形状与自洽：一条链有多长、一个词被几条链带出来、源之间打不打脸')
    lens = [len({v.lower() for _, variants in levels for v in variants}) for _, _, levels in scales]
    lens.sort()
    print('  链长度（每条 scale 有多少档）：min %d / 中位 %d / max %d / 平均 %.1f'
          % (lens[0], lens[len(lens) // 2], lens[-1], sum(lens) / len(lens)))
    short = sum(1 for x in lens if x <= 2)
    print('  只有 2 档的链：%d 条（%.0f%%）—— 「A < B」这种信息量就等于一个 synonym'
          % (short, short * 100.0 / len(lens)))

    memb = collections.Counter()
    for _, _, levels in scales:
        for _, variants in levels:
            for v in {x.lower() for x in variants}:
                memb[v] += 1
    multi = sum(1 for n in memb.values() if n > 1)
    print('  出现在 ≥2 条链里的词形：%d / %d（%.0f%%）' % (multi, len(memb), multi * 100.0 / len(memb)))

    # 同一对词在不同链里顺序相反 = 数据自相矛盾（只统计可展示的词对）
    order = collections.defaultdict(set)          # (a,b) 有序对 -> {source}
    for src, name, levels in scales:
        flat = []
        for _, variants in levels:
            forms = [x.lower() for x in variants if x.lower() in term_set]
            if forms:
                flat.append(forms)
        for i in range(len(flat)):
            for j in range(i + 1, len(flat)):
                for a in flat[i]:
                    for b in flat[j]:
                        order[(a, b)].add(src)
    conflicts = sum(1 for (a, b) in order if (b, a) in order)
    pairs = len(order)
    print('  可展示的有序词对 %d 对；跨链方向相反的（两边都出现）%d 对（%.1f%%）'
          % (pairs, conflicts, conflicts * 100.0 / max(pairs, 1)))

    # ---------------- §5 增量边界
    sec('§5 增量的边界：主库是不是已经用 synonym 说了「同族」')
    with_syn = 0
    syn_hits = []
    for t in usable_terms:
        key = resolved[t][1]
        n = main_db.synonym_count(key)
        if n:
            with_syn += 1
            syn_hits.append(n)
    print('  可展示词形中已有 synonym 关系：%d / %d（%.0f%%）'
          % (with_syn, len(usable_terms), with_syn * 100.0 / len(usable_terms)))
    if syn_hits:
        syn_hits.sort()
        print('  它们的同义词数中位数 %d（说明「同族」这一层已经有了）'
              % syn_hits[len(syn_hits) // 2])
    print('  → 外挂数据补的是**方向**（谁比谁强），不是「谁和谁同类」；')
    print('    这部分主库覆盖率已如上。')

    # ---------------- §6 一句话汇总
    sec('§6 汇总（这三个数是决策要用的，不是形容词）')
    print('  ① 数据规模：%d 条 scale / %d 个独立词形（三套并集去重后）' % (len(scales), total))
    print('  ② 能展示：%d 个（%.1f%%），其中 zipf ≥ 4 的常用词 %d 个'
          % (usable, usable * 100.0 / total,
             sum(1 for _, z in hit_zipf if z >= 4.0)))
    if ranked:
        top10k = sum(1 for z, w in ranked[:10000] if w in term_set)
        print('  ③ 常见词命中：最常用 10,000 词里 %d 个（%.2f‰）—— '
              '这就是「随手查一个词能碰到级阶」的真实概率' % (top10k, top10k / 10.0))
    print('  （分母口径：①=数据自身，②=数据自身，③=用户真实查询分布）')


if __name__ == '__main__':
    main()
