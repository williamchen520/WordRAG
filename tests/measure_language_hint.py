#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""WO-11 抽样：硬编码 `Latin` / `Greek` 与 `_infer_language` 的分布对比。

只读 kaikki 源前 N 条（默认 30000），不建库、不改数据。
输出四列：
  old      旧实现会写的 language_hint（prefix/suffix/af → Latin；compound → Greek）
  current  当前提取器的 language_hint（WO-11 后为空）
  inferred router._infer_language(form, type) 的推断值
  changed  旧 vs 推断不同的条数

验收样本同时检查 `un-` 不再标 Latin、`football` 成分不再标 Greek。

用法：
    python tests/measure_language_hint.py
    python tests/measure_language_hint.py --limit 100000 --json out.json
"""
import argparse
import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from morpheme_processing.morpheme_extractor import MorphemeExtractor  # noqa: E402
from morpheme_processing.morpheme_semantic_router import SemanticRouter  # noqa: E402

DEFAULT_SOURCE = os.path.join(ROOT, 'data', 'sources',
                              'kaikki.org-dictionary-English.jsonl')
AFFIX_TEMPLATES = {'prefix', 'suffix', 'af'}


def old_language(template, morpheme):
    """复刻 WO-11 之前的两个三元表达式。"""
    tmpl = (template or '').lower()
    if tmpl in AFFIX_TEMPLATES and morpheme.get('type') in ('prefix', 'suffix'):
        return 'Latin'
    if morpheme.get('is_compound_part'):
        return 'Greek'
    return ''


def main():
    ap = argparse.ArgumentParser(description='WO-11 语言分布抽样')
    ap.add_argument('--source', default=DEFAULT_SOURCE)
    ap.add_argument('--limit', type=int, default=30000)
    ap.add_argument('--json', default='')
    args = ap.parse_args()

    if not os.path.exists(args.source):
        print('[SKIP] kaikki 源不存在：%s' % args.source)
        return 2

    ext = MorphemeExtractor()
    router = SemanticRouter()
    counts = collections.Counter()
    old_new = collections.Counter()
    examples = collections.defaultdict(list)
    un_labels = collections.Counter()
    football = []

    with open(args.source, encoding='utf-8') as fh:
        for i, line in enumerate(fh):
            if i >= args.limit:
                break
            try:
                rec = json.loads(line)
            except ValueError:
                counts['bad_json'] += 1
                continue
            word = rec.get('word', '')
            # kaikki 原始记录把 etymology_templates 放在顶层；提取器吃的是
            # build_etymology_db_from_kaikki 归一化后的 {etymology: {...}} 形状。
            probe = {'word': word, 'etymology': rec}
            try:
                extracted = ext.extract(probe, 'wiktionary')
            except Exception:
                counts['extract_error'] += 1
                continue
            for m in extracted:
                form = m.get('form', '')
                raw = m.get('raw_template') or {}
                tmpl = raw.get('name', '') if isinstance(raw, dict) else ''
                old = old_language(tmpl, m)
                new = m.get('language_hint', '') or ''
                inferred = router._infer_language(form, m.get('type', ''))
                counts['morphemes'] += 1
                old_new[(old, new, inferred)] += 1
                if old and old != inferred:
                    counts['changed_from_old'] += 1
                if form.rstrip('-') == 'un' or form == 'un-':
                    un_labels[(old, new, inferred)] += 1
                if len(examples[old or '(empty)']) < 5:
                    examples[old or '(empty)'].append((word, form, tmpl, inferred))
            if word.lower() == 'football':
                for m in extracted:
                    football.append({k: m.get(k) for k in
                                     ('form', 'type', 'language_hint', 'raw_template')})

    print('=== WO-11 语言分布抽样 ===')
    print('源: %s' % args.source)
    print('行数上限: %d；抽到词素: %d；异常: %s'
          % (args.limit, counts['morphemes'],
             {k: v for k, v in counts.items() if k != 'morphemes'}))
    print('\n旧 → 当前 → 推断（前 15 组）:')
    for (old, new, inferred), n in old_new.most_common(15):
        print('  %-8s → %-8s → %-8s  %d' % (old or '(空)', new or '(空)',
                                            inferred or '(空)', n))
    print('\n旧标签与推断不同: %d / %d (%.1f%%)'
          % (counts['changed_from_old'], counts['morphemes'],
             100.0 * counts['changed_from_old'] / max(1, counts['morphemes'])))
    print('\nun- 样本: %s' % dict(un_labels))
    print('football 成分:')
    for m in football[:8]:
        print('  %s' % m)

    result = {'limit': args.limit, 'morphemes': counts['morphemes'],
              'changed_from_old': counts['changed_from_old'],
              'old_new_inferred': [{'old': k[0], 'new': k[1], 'inferred': k[2],
                                    'count': v} for k, v in old_new.most_common()],
              'un': [{'old': k[0], 'new': k[1], 'inferred': k[2], 'count': v}
                     for k, v in un_labels.items()],
              'football': football,
              'examples': examples}
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print('\nJSON: %s' % args.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
