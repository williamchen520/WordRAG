#!/usr/bin/env python3
"""measure_family_quality.py（V11.28）—— 词族产出的**质量**测量，让「好不好用」可复现

为什么需要它：
    词族接口的单元测试只钉了「port 这一族排得对不对」，钉不住「其他词族是不是也在乱给」。
    而 V11.28 发现的真问题是**面**上的：大量词的词根里混进了**派生后缀/前缀**
    （happiness 的词根里有个 ness，于是它的「同族词」变成 business / darkness / weakness…），
    这类退化用「某几个词对不对」是量不出来的，必须**固定词表跑一遍看产出**。

口径（刻意写死，便于逐版对比）：
    · 词表是**写死**的 40 个词（覆盖：真词根词 / 后缀派生词 / 前缀派生词 / 普通词），
      不随机采样 —— 随机采样每次结果不同，没法跟前一版对比。
    · 每个词取 `get_family(word, 8)`，打印词根、每个词干的**规模**与产出成员。
    · 聚合指标只统计两件可判定的事：
        ① 词根里含「可疑词干」（规模 > 1000）的词占多少
        ② 这类词的平均首位成员（用于人工对比：修好后首位应当是真正的同族词）

复现：
    ./venv_rag/Scripts/python.exe tests/measure_family_quality.py
（需要 data/word_family.db 与 data/unified_db/vocabulary.db 就位）
"""
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import word_family as wf  # noqa: E402

SUSPICIOUS_SIZE = 1000      # 词干规模超过它 → 基本是词缀（详见 V11.28 的实测 gap）

# 写死的词表：20 个真词根词 + 10 个后缀派生词 + 10 个前缀派生词
WORDS = [
    # 真词根词
    'port', 'portable', 'transport', 'import', 'export', 'spectator', 'inspect', 'expect',
    'describe', 'dictionary', 'capture', 'credit', 'audit', 'graph', 'telephone',
    'form', 'inform', 'reform', 'log', 'dialogue',
    # 后缀派生词（V11.28 的重灾区）
    'happiness', 'kindness', 'business', 'careless', 'hopeless', 'readable', 'quickly',
    'hopeful', 'weakness', 'darkness',
    # 前缀派生词
    'movement', 'development', 'teacher', 'actor', 'ability', 'electricity', 'national',
    'famous', 'invisible', 'impossible',
]


def stem_sizes():
    con = sqlite3.connect(os.path.join(ROOT, 'data', 'word_family.db'))
    try:
        return {s: c for s, c in con.execute(
            'SELECT stem, COUNT(*) FROM family_stems GROUP BY stem')}
    finally:
        con.close()


def main():
    wf.set_main_db(os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db'))
    wf.set_family_db(os.path.join(ROOT, 'data', 'word_family.db'))
    sizes = stem_sizes()

    print('词族产出质量测量（写死 %d 个词；可疑词干阈值 = 规模 > %d）'
          % (len(WORDS), SUSPICIOUS_SIZE))
    print('=' * 78)

    n_dirty = 0
    dirty_words = []
    for w in WORDS:
        d = wf.get_family(w, 8)
        roots = d['roots']
        marked = [(s, sizes.get(s, 0)) for s in roots]
        bad = [s for s, n in marked if n > SUSPICIOUS_SIZE]
        if bad:
            n_dirty += 1
            dirty_words.append(w)
        kind = d.get('family_kind', '?')
        print('%-13s kind=%-5s 词根=%s' % (
            w, kind,
            ', '.join('%s(%d)%s' % (s, n, ' ←可疑' if n > SUSPICIOUS_SIZE else '')
                      for s, n in marked) or '(无)'))
        for m in d['members'][:6]:
            print('                  %-16s freq=%-5d %s' % (
                m['word'], m.get('freq', 0), m['meaning'][:52]))
        print()

    print('=' * 78)
    print('聚合：%d/%d 个词（%.0f%%）的词根里含可疑词干'
          % (n_dirty, len(WORDS), n_dirty * 100.0 / len(WORDS)))
    if dirty_words:
        print('  这些词是：%s' % ', '.join(dirty_words))
    n_affix = sum(1 for w in WORDS if wf.get_family(w, 8).get('family_kind') == 'affix')
    print('  其中 family_kind=affix（只剩词缀词根，已如实降级标注）的有 %d 个' % n_affix)
    return 0


if __name__ == '__main__':
    sys.exit(main())
