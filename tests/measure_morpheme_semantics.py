#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试：量词 WO-25 的三处语义判据，**只测量、不改数据**。

背景
----
WO-25 要动三处：
  ① `morpheme_semantic_router._match_keywords()` 用裸子串匹配 `on` / `in` / `to`，
     命中的可能是 `onion`、`thing`、`into` 里的片段；
  ② `morpheme_extractor._extract_from_wiktionary()` 把 `{{af|...}}` 一律当前缀；
  ③ `build_unified_index_v2` 用 `'-' in form` 把 `well-known` 这类普通连字符词
     也收进 morphophonology。

这三处都会改变 `morpheme_id`，必须和 WO-11 同一个重建窗口；本轮先量清楚：
  - 改成词边界后，关键词命中会减少多少、哪些词会改判；
  - 主库 morphophonology 里有多少「中间连字符」词，样例是什么；
  - `{{af}}` 产物里有多少是「没有连字符」的裸词形（位置判据失效的证据）。

用法
----
    python tests/measure_morpheme_semantics.py
    python tests/measure_morpheme_semantics.py --sample-words 50000 --json out.json
"""
import argparse
import collections
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from morpheme_processing.morpheme_semantic_router import SEMANTIC_KEYWORDS  # noqa: E402

DEFAULT_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
EN_WORD_CHARS = 'a-z'


def _boundary_re(kw):
    """英文关键词的“独立词”判据：两侧都不是 ASCII 字母。

    不能直接用 `\\b`：`un-` / `non-` 的结尾是连字符，`\\b` 会把它判成边界，
    于是 `un-` 仍然匹配 `un-happy` 以外的位置；这里统一用“两侧非字母”。
    """
    return re.compile(r'(?<![%s])%s(?![%s])' % (EN_WORD_CHARS, re.escape(kw), EN_WORD_CHARS))


_BOUNDARY = {kw: _boundary_re(kw) for info in SEMANTIC_KEYWORDS.values()
             for kw in info['keywords'] if kw and kw.isascii()}


def _score(text, boundary):
    """复刻 `_match_keywords` 的打分，只把子串判据换成 boundary 版。"""
    text_lower = text.lower()
    best = None
    best_score = 0
    for meaning, info in SEMANTIC_KEYWORDS.items():
        score = 0
        for kw in info['keywords']:
            if kw.isascii():
                hit = bool(_BOUNDARY.get(kw, _boundary_re(kw)).search(text_lower)) if boundary \
                    else kw in text_lower
            else:
                hit = kw in text
            if hit:
                score += 2 if len(kw) > 3 else 1
        for kw in info['keywords_cn']:
            if kw in text:
                score += 2
        if score > best_score:
            best_score = score
            best = meaning
    return best if best_score >= 2 else None


def measure_keywords(db, sample_words):
    """§1：旧子串 vs 新词边界 —— 命中数、假阳性样例、改判词。"""
    stats = collections.defaultdict(lambda: {'old': 0, 'new': 0, 'words': set()})
    examples = collections.defaultdict(list)
    transitions = collections.Counter()
    changed = []

    sql = ('SELECT word, etymology_text FROM words '
           'WHERE etymology_text IS NOT NULL AND length(etymology_text) > 0')
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(sql + ' LIMIT ?', (sample_words,))
        total = 0
        for word, text in rows:
            total += 1
            lower = text.lower()
            for info in SEMANTIC_KEYWORDS.values():
                for kw in info['keywords']:
                    if not kw or not kw.isascii():
                        continue
                    old_hits = lower.count(kw)
                    new_hits = len(_BOUNDARY.get(kw, _boundary_re(kw)).findall(lower))
                    if old_hits:
                        stats[kw]['old'] += old_hits
                        stats[kw]['words'].add(word)
                    if new_hits:
                        stats[kw]['new'] += new_hits
                    if old_hits > new_hits and len(examples[kw]) < 5:
                        pos = lower.find(kw)
                        examples[kw].append((word, text[max(0, pos - 30):pos + len(kw) + 30]
                                             .replace('\n', ' ')))
            old_meaning = _score(text, boundary=False)
            new_meaning = _score(text, boundary=True)
            if old_meaning != new_meaning:
                transitions[(old_meaning, new_meaning)] += 1
                if len(changed) < 20:
                    changed.append({'word': word, 'old': old_meaning, 'new': new_meaning})
    finally:
        conn.close()

    summary = []
    total_old = total_new = 0
    for kw, s in sorted(stats.items(), key=lambda kv: kv[1]['old'] - kv[1]['new'], reverse=True):
        delta = s['old'] - s['new']
        total_old += s['old']
        total_new += s['new']
        if delta:
            summary.append({'keyword': kw, 'old': s['old'], 'new': s['new'],
                            'false_positive': delta, 'words': len(s['words']),
                            'examples': examples.get(kw, [])})
    return {'sampled_words': total, 'old_hits': total_old, 'new_hits': total_new,
            'false_positive': total_old - total_new, 'keywords': summary,
            'transitions': [{'from': list(k), 'count': v}
                            for k, v in transitions.most_common()],
            'changed_samples': changed}


def measure_hyphen(db):
    """§2：morphophonology 的 target 里，中间连字符 / 语言代码各有多少。"""
    middle = re.compile(r'^[A-Za-z][A-Za-z]+-[A-Za-z][A-Za-z]+$')
    two_seg = re.compile(r'^[A-Za-z]+-[A-Za-z]+$')
    lang_like = re.compile(r'^[a-z]{2,4}-[a-z]{2,4}$')
    stats = collections.Counter()
    top = collections.Counter()
    samples = {'ordinary': [], 'two_segment': [], 'gloss': []}
    words = collections.Counter()

    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT word, target FROM relations WHERE relation_type='morphophonology'")
        for word, target in rows:
            stats['total'] += 1
            t = (target or '').strip()
            if '-' not in t:
                stats['plain'] += 1
                continue
            if t.startswith('-') or t.endswith('-'):
                stats['affix_edge'] += 1
                continue
            stats['middle_hyphen'] += 1
            top[t] += 1
            if lang_like.match(t):
                stats['language_like'] += 1
            elif two_seg.match(t):
                stats['two_segment_word'] += 1
                if len(samples['two_segment']) < 20:
                    samples['two_segment'].append((word, t))
            elif ' ' in t or '<' in t or ',' in t:
                stats['gloss_or_markup'] += 1
                if len(samples['gloss']) < 10:
                    samples['gloss'].append((word, t))
            else:
                stats['other_middle'] += 1
                if len(samples['ordinary']) < 30:
                    samples['ordinary'].append((word, t))
            words[word] += 1
    finally:
        conn.close()
    return {'stats': dict(stats), 'top_targets': top.most_common(20),
            'ordinary_samples': samples['ordinary'],
            'two_segment_samples': samples['two_segment'],
            'gloss_samples': samples['gloss'],
            'words_with_middle_hyphen': len(words)}


def measure_af(db):
    """§3：refs 里标了 `template=af` 的行，target 有没有连字符可判位置。"""
    stats = collections.Counter()
    samples = {'leading': [], 'trailing': [], 'bare': []}

    conn = sqlite3.connect(db)
    try:
        rows = conn.execute("SELECT word, target, refs FROM relations "
                            "WHERE relation_type='morphophonology' AND refs LIKE '%\"af\"%'")
        for word, target, refs in rows:
            try:
                parsed = json.loads(refs or '[]')
            except (TypeError, ValueError):
                continue
            if not any(isinstance(r, dict) and r.get('template') == 'af' for r in parsed):
                continue
            stats['total'] += 1
            t = (target or '').strip()
            if t.startswith('-'):
                stats['leading'] += 1
                if len(samples['leading']) < 5:
                    samples['leading'].append((word, t))
            elif t.endswith('-'):
                stats['trailing'] += 1
                if len(samples['trailing']) < 5:
                    samples['trailing'].append((word, t))
            else:
                stats['bare'] += 1
                if len(samples['bare']) < 10:
                    samples['bare'].append((word, t))
    finally:
        conn.close()
    return {'stats': dict(stats), 'samples': samples}


def main():
    ap = argparse.ArgumentParser(description='量 WO-25 三处语义判据（只测量）')
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--sample-words', type=int, default=20000,
                    help='抽样多少条 words（默认 20000）')
    ap.add_argument('--json', default='', help='把结果写到这个 JSON 文件')
    args = ap.parse_args()

    if not os.path.exists(args.db):
        print('[SKIP] 主库不存在：%s' % args.db)
        return 2

    kw = measure_keywords(args.db, args.sample_words)
    hy = measure_hyphen(args.db)
    af = measure_af(args.db)
    result = {'db': args.db, 'keywords': kw, 'hyphen': hy, 'af': af}

    print('=== WO-25 语义判据测量（只测量，不改数据） ===')
    print('库: %s' % args.db)
    print('\n§1 关键词：裸子串 → 词边界')
    print('  抽样 words: %d' % kw['sampled_words'])
    print('  关键词命中: 旧 %d / 新 %d / 假阳性 %d'
          % (kw['old_hits'], kw['new_hits'], kw['false_positive']))
    for row in kw['keywords'][:12]:
        print('    %-8s 旧 %4d 新 %4d 假阳性 %4d  例: %s'
              % (row['keyword'], row['old'], row['new'], row['false_positive'],
                 row['examples'][0][1] if row['examples'] else ''))
    print('  改判样本: %d 个（最多列 20）' % len(kw['changed_samples']))
    for c in kw['changed_samples'][:10]:
        print('    %-20s %s → %s' % (c['word'], c['old'], c['new']))

    print('\n§2 morphophonology 的 target')
    for k in ('total', 'plain', 'affix_edge', 'middle_hyphen', 'language_like',
              'two_segment_word', 'gloss_or_markup', 'other_middle'):
        print('  %-18s %d' % (k, hy['stats'].get(k, 0)))
    print('  中间连字符词数: %d' % hy['words_with_middle_hyphen'])
    print('  高频 target: %s' % hy['top_targets'][:10])
    print('  两段连字符词样例: %s' % hy['two_segment_samples'][:10])
    print('  释义/标记串样例: %s' % hy['gloss_samples'][:5])
    print('  其它连字符样例: %s' % hy['ordinary_samples'][:10])

    print('\n§3 {{af}} 产物')
    for k in ('total', 'leading', 'trailing', 'bare'):
        print('  %-10s %d' % (k, af['stats'].get(k, 0)))
    print('  裸词形样例: %s' % af['samples']['bare'][:5])

    if args.json:
        with open(args.json, 'w', encoding='utf-8') as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print('\nJSON: %s' % args.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
