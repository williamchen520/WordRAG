#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""WO-25 的三处语义判据回归守卫（纯函数，不读 2.8 GB 源、不建库）。

覆盖：
  ① `SemanticRouter._match_keywords` 用词边界，而不是裸子串；
  ② `MorphemeExtractor._parse_af_template` 按连字符位置判前后缀，裸词形不猜；
  ③ `morph_text.is_morphophonology_form` 只收词缀，不收语言代码/普通连字符词。

用法：python tests/check_morpheme_semantics.py；rc 0 = 通过。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

from morpheme_processing.morpheme_semantic_router import SemanticRouter  # noqa: E402
from morpheme_processing.morpheme_extractor import MorphemeExtractor  # noqa: E402
from morph_text import is_morphophonology_form  # noqa: E402

PASS = 0
FAIL = 0


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % msg)
    else:
        FAIL += 1
        print('  FAIL %s' % msg)
    return bool(cond)


def main():
    global PASS, FAIL
    print('=== WO-25 语义判据 ===')

    print('\n§1 关键词必须按独立词匹配')
    router = SemanticRouter()
    ok(router._match_keywords('From Proto-Indo-European *deyḱ-') is None,
       'Proto-Indo-European 里的 to 不再命中')
    ok(router._match_keywords('notion un-') is None,
       'notion 里的 not 不再与独立 un- 叠加命中')
    ok(router._match_keywords('to enter the house') == 'into',
       '真正的 to + enter 仍判 into')
    ok(router._match_keywords('not opposite') == 'not',
       '真正的 not + opposite 仍判 not')
    ctx = router._get_morpheme_context('dictionary and etymology', 'in', 'in')
    ok('dictionary' in ctx and ctx.startswith('dictionary'),
       '词素定位不会切到 dictionary 中间的 in')

    print('\n§2 {{af}} 按连字符判前后缀')
    ext = MorphemeExtractor()
    rec = {'word': 'impossible',
           'etymology': {'etymology_templates': [
               {'name': 'af', 'args': {'1': 'en', '2': 'im-', '3': 'possible'}}]}}
    got = ext._extract_from_wiktionary(rec)
    ok(any(m.get('type') == 'prefix' and m.get('form', '').endswith('-') for m in got),
       '{{af|en|im-|possible}} → prefix')
    rec = {'word': 'happiness',
           'etymology': {'etymology_templates': [
               {'name': 'af', 'args': {'1': 'en', '2': 'happy', '3': '-ness'}}]}}
    got = ext._extract_from_wiktionary(rec)
    ok(any(m.get('type') == 'suffix' and m.get('form', '').startswith('-') for m in got),
       '{{af|en|happy|-ness}} → suffix')
    rec = {'word': 'happiness',
           'etymology': {'etymology_templates': [
               {'name': 'af', 'args': {'1': 'en', '2': 'happy', '3': 'ness'}}]}}
    ok(ext._extract_from_wiktionary(rec) == [],
       '{{af|en|happy|ness}} 裸词形不猜位置')

    print('\n§3 morphophonology 只收词缀')
    ok(is_morphophonology_form('im-', 'prefix'), 'im- 收')
    ok(is_morphophonology_form('-ness', 'suffix'), '-ness 收')
    ok(is_morphophonology_form('*pel-', 'inh'), '*pel- 收')
    ok(not is_morphophonology_form('ine-pro', 'inh'), 'ine-pro 语言代码不收')
    ok(not is_morphophonology_form('ine-pro', 'af'), 'af 模板里的语言代码也不收')
    ok(not is_morphophonology_form('well-known', 'der'), 'well-known 普通连字符不收')
    ok(not is_morphophonology_form('reddish-brown', 'compound'), 'reddish-brown 普通连字符不收')
    ok(is_morphophonology_form('-ness', 'suffix'), '词缀模板的 -ness 收')
    ok(not is_morphophonology_form('-', 'suffix'), '占位符 - 不收')
    ok(not is_morphophonology_form('verb-forming suffix', 'suffix'), '释义串不收')

    print('\n§4 language_hint 不许硬编码 Latin/Greek')
    rec = {'word': 'unhappy',
           'etymology': {'etymology_templates': [
               {'name': 'prefix', 'args': {'1': 'en', '2': 'un', '3': 'happy'}}]}}
    got = ext._extract_from_wiktionary(rec)
    ok(any(m.get('form', '').rstrip('-') == 'un' and m.get('language_hint', '') == ''
           for m in got),
       'un- 的 language_hint 为空，不写 Latin')
    ok(router._infer_language('un-', 'prefix') == 'Germanic',
       'un- 推断为 Germanic')
    rec = {'word': 'football',
           'etymology': {'etymology_templates': [
               {'name': 'compound', 'args': {'1': 'en', '2': 'foot', '3': 'ball'}}]}}
    got = ext._extract_from_wiktionary(rec)
    ok(got and all(m.get('language_hint', '') == '' for m in got),
       'football 成分不写 Greek')
    ok(not any(m.get('language_hint') == 'Greek' for m in got),
       'football 成分没有 Greek 硬编码')
    ok(router._infer_language('foot', 'root') == 'unknown',
       'foot 推断为 unknown，不冒充 Greek')

    print('\n' + '=' * 60)
    print('PASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
