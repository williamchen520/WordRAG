#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_morpheme_semantics.py —— 假绿检验：WO-25 的新判据会不会红。

三个变异分别打在三处：
  A 关键词退回裸子串（check_morpheme_semantics §1 红）
  B {{af}} 退回一律 prefix（§2 的后缀/裸词形红）
  C morphophonology 退回 `'-' in form`（§3 的 well-known 红）

还原统一走 `_falsify_io`（原始字节 + finally + atexit/SIGTERM 兜底）。
用法：python tests/_falsify_morpheme_semantics.py
"""
import os
import subprocess
import sys

from _falsify_io import PY, AnchorMissing, mutated, verify_restored

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_morpheme_semantics.py')
ROUTER = os.path.join(ROOT, 'morpheme_processing', 'morpheme_semantic_router.py')
EXTRACTOR = os.path.join(ROOT, 'morpheme_processing', 'morpheme_extractor.py')
MORPH_TEXT = os.path.join(ROOT, 'data_processing', 'morph_text.py')
TIMEOUT = 30


def mutate(name, path, old, new):
    try:
        with mutated(path, old, new):
            r = subprocess.run([PY, GUARD], capture_output=True, text=True,
                               encoding='utf-8', timeout=TIMEOUT)
    except AnchorMissing:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    except subprocess.TimeoutExpired:
        print('  MISS %s  rc=TIMEOUT' % name)
        return False
    hit = r.returncode != 0
    print('  %s %s  rc=%d' % ('HIT ' if hit else 'MISS', name, r.returncode))
    return hit


def main():
    print('=== 假绿检验：WO-25 语义判据 ===')
    results = [
        mutate('A 关键词退回裸子串', ROUTER,
               '                if _has_keyword(context_lower, context, kw):',
               '                if kw in context_lower:'),
        mutate('B {{af}} 退回一律 prefix', EXTRACTOR,
               '                extracted = self._parse_af_template(args, word, tmpl)',
               "                extracted = self._parse_affix_template(args, 'prefix', word, tmpl)"),
        mutate('C morphophonology 退回含连字符即收', MORPH_TEXT,
               '    return (template_name or \'\').strip().lower() in AFFIX_TEMPLATES',
               '    return True'),
        mutate('D language_hint 退回硬编码 Latin', EXTRACTOR,
               "            'meaning_hint': meaning_hint,\n            'language_hint': '',\n            'word': word",
               "            'meaning_hint': meaning_hint,\n"
               "            'language_hint': 'Latin' if mtype in ('prefix', 'suffix') else '',\n"
               "            'word': word"),
    ]
    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 1
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
