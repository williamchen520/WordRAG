#!/usr/bin/env python3
"""量「word_family 的 word_freq 换成 OANC」到底变了多少（临时脚本，可删）。

为什么先量：word_freq 是词族排序的**第二信号**（Zipf 之后、义项数之前），
换语料会连带改变所有成员的次序。换之前必须知道：
  ① 覆盖率：family_stems 里 37 万个词形，Brown 有一半以上根本查不到；
  ② 次序：抽样词族的 top-10 到底有几个位置会动，动的幅度多大。

用法：
    python tests/measure_family_freq_oanc.py            # 扫 OANC（慢，约 10 分钟）
    python tests/measure_family_freq_oanc.py --from-cache   # 复用上次扫出来的计数

缓存放在系统临时目录（不进仓库、不进 data/）。
"""
import argparse
import json
import os
import random
import sqlite3
import sys
import tempfile
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import brown_corpus  # noqa: E402
import zipf as zipf_query  # noqa: E402

FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
ZIPF_DB = os.path.join(ROOT, 'data', 'wordfreq.db')
CACHE = os.path.join(tempfile.gettempdir(), 'oanc_family_freq.json')

SAMPLE_FAMILIES = 300
TOP_N = 10


def load_brown_freq():
    """现有 word_freq 表（1961 年 Brown 口径）"""
    conn = sqlite3.connect(FAMILY_DB)
    try:
        return {w: c for w, c in conn.execute('SELECT word, freq FROM word_freq')}
    finally:
        conn.close()


def scan_oanc():
    """只扫 OANC 书面。keep_case=True 与 build_freq_table 的口径一致。"""
    cnt = Counter()
    n_doc = 0
    for sent in brown_corpus.iter_sentences_oanc(written_only=True, keep_case=True):
        for word, _tag in sent:
            if word.islower():
                cnt[word] += 1
        n_doc += 1
    return cnt, n_doc


def cache_load():
    if os.path.exists(CACHE):
        with open(CACHE, encoding='utf-8') as f:
            d = json.load(f)
        return Counter(d['counter']), d['docs']
    return None, None


def cache_save(cnt, docs):
    with open(CACHE, 'w', encoding='utf-8') as f:
        json.dump({'counter': dict(cnt), 'docs': docs}, f)


def keep(cnt):
    """build_freq_table 的两条过滤（len>=2 且 出现>=2 次）——量的时候口径要一致"""
    return {w: c for w, c in cnt.items() if len(w) >= 2 and c >= 2}


def family_members(conn, word):
    rows = conn.execute(
        'SELECT b.word FROM family_stems a JOIN family_stems b ON a.stem = b.stem '
        'WHERE a.word = ? AND b.word != ?', (word, word)).fetchall()
    return sorted({r[0] for r in rows})


def zipf_map(words):
    return zipf_query.get_words(words, path=ZIPF_DB)


def rank_key(word, z, freq, shared):
    """与 word_family._rank_key 同构（senses 忽略：A/B 两边取同一个值，不影响比较）"""
    return (-z, -freq, 0, -shared, len(word), word)


def order(words, zmap, freq, shared=1):
    return sorted(words, key=lambda w: rank_key(w, zmap.get(w, 0.0) or 0.0,
                                                freq.get(w, 0), shared))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from-cache', action='store_true')
    args = ap.parse_args()

    brown = load_brown_freq()
    print('现有 word_freq（Brown）：%d 词 / 合计 %d 次' % (len(brown), sum(brown.values())))

    if args.from_cache:
        oanc, docs = cache_load()
        if oanc is None:
            print('缓存不存在：%s' % CACHE)
            return 1
        print('（复用缓存）OANC 书面：%d 篇' % docs)
    else:
        print('开始扫 OANC 书面…')
        oanc, docs = scan_oanc()
        cache_save(oanc, docs)
        print('OANC 书面：%d 句 / %d 个 token（小写）/ distinct %d'
              % (docs, sum(oanc.values()), len(oanc)))

    oanc_kept = keep(oanc)
    union = Counter(brown)
    union.update(oanc)
    union_kept = keep(union)

    print()
    print('== 换源后的 word_freq 行数 ==')
    print('  OANC 书面单独      : %d 词' % len(oanc_kept))
    print('  Brown + OANC 书面  : %d 词' % len(union_kept))
    print('  （现在）Brown 单独 : %d 词' % len(keep(brown)))
    print('  合计次数：Brown %d / OANC %d / 并集 %d'
          % (sum(keep(brown).values()), sum(oanc_kept.values()),
             sum(union_kept.values())))
    for label, m in (('OANC', oanc_kept), ('并集', union_kept)):
        top = sorted(m.items(), key=lambda kv: -kv[1])[:8]
        print('  %s top8：%s' % (label, ', '.join('%s %d' % kv for kv in top)))

    # ---- 覆盖率：family_stems 里有多少词形能在 word_freq 里查到 ----
    conn = sqlite3.connect(FAMILY_DB)
    try:
        all_words = [r[0] for r in conn.execute(
            'SELECT DISTINCT word FROM family_stems').fetchall()]
        hot = [r[0] for r in conn.execute(
            'SELECT word FROM family_stems GROUP BY word '
            'ORDER BY COUNT(*) DESC LIMIT 20000').fetchall()]
        sample_words = random.sample(all_words, min(4000, len(all_words)))
    finally:
        conn.close()
    hit_b = sum(1 for w in sample_words if brown.get(w, 0) > 0)
    hit_u = sum(1 for w in sample_words if union_kept.get(w, 0) > 0)
    print()
    print('== 覆盖率（随机 %d 个词族成员）==' % len(sample_words))
    print('  Brown 命中 %d (%.2f%%) / 并集命中 %d (%.2f%%)'
          % (hit_b, 100.0 * hit_b / len(sample_words),
             hit_u, 100.0 * hit_u / len(sample_words)))
    # 热门成员（出镜多的词）单独看：长尾命中率没意义
    hb = sum(1 for w in hot if brown.get(w, 0) > 0)
    hu = sum(1 for w in hot if union_kept.get(w, 0) > 0)
    print('  前 2 万热门成员：Brown %.2f%% → 并集 %.2f%%'
          % (100.0 * hb / len(hot), 100.0 * hu / len(hot)))

    # ---- 次序影响：抽样词族的 top-10 ----
    conn = sqlite3.connect(FAMILY_DB)
    try:
        pool = [r[0] for r in conn.execute(
            'SELECT DISTINCT word FROM family_stems LIMIT 200000').fetchall()]
    finally:
        conn.close()
    random.shuffle(pool)
    moved_total = 0
    cmp_total = 0
    changed_families = 0
    used = 0
    fconn = sqlite3.connect(FAMILY_DB)
    for w in pool:
        if used >= SAMPLE_FAMILIES:
            break
        mem = family_members(fconn, w)
        if len(mem) < TOP_N:
            continue
        used += 1
        zmap = zipf_map(mem)
        z = {k: (v or {}).get('zipf', 0.0) or 0.0 for k, v in zmap.items()}
        a = order(mem, z, brown, 1)[:TOP_N]
        b = order(mem, z, union_kept, 1)[:TOP_N]
        if a != b:
            changed_families += 1
            moved_total += sum(1 for i in range(TOP_N) if a[i] != b[i])
        cmp_total += TOP_N
    fconn.close()
    print()
    print('== 次序影响（%d 个词族 × top%d）==' % (used, TOP_N))
    print('  有变化的词族：%d (%.1f%%)' % (changed_families,
                                          100.0 * changed_families / max(used, 1)))
    print('  变动的位置：%d / %d (%.2f%%)'
          % (moved_total, cmp_total, 100.0 * moved_total / max(cmp_total, 1)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
