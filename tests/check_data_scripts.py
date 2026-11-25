#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据脚本修复的回归守卫（2026-11-26 代码审核）。

只测**纯函数**，不读 2.8 GB 源、不建库 —— 秒级可跑。
覆盖四项会静默污染主库的判据：

1. OEWN 词级指针的 **source 半段**（旧实现只解码 target，给 `dorsal`
   挂上属于 `abaxial` 的 `adaxial`）；
2. kaikki 链接标题的语言解析（旧正则要求 `#Lang:`，真实是 `#Lang`）；
3. 模板参数清洗（`-` / `<id:…>` / `la-new:` 不许进库）；
4. 搭配 PMI 必须用调用方传的 window，不许用模块常量。

用法：`python tests/check_data_scripts.py`；退出码 0 = 通过，1 = 有失败。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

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

    print('=== §1 模板参数清洗（morph_text）===')
    from morph_text import clean_template_arg, is_placeholder_form
    ok(clean_template_arg('-') == '', '单字符 - 不是词素')
    ok(clean_template_arg('non-<id:not>') == 'non-', '剥 <id:…> 标记，保留 non-')
    ok(clean_template_arg('la-new:encyclopaedīa<id:encyclopedia>')
       == 'encyclopaedīa', '剥语言前缀 + 标记')
    ok(clean_template_arg('-er<id:occupation>') == '-er', '真后缀一个字不动')
    ok(clean_template_arg('pre-') == 'pre-', '真前缀一个字不动')
    ok(clean_template_arg('-i-<id:latinate') == '-i-', '未闭合的 <id:… 也要剥')
    ok(is_placeholder_form('-') and not is_placeholder_form('-i-'),
       '占位符判据只认 - / — / – / *')

    print('\n=== §2 OEWN 词级指针的 source 半段 ===')
    from convert_oewn_to_wordnet_jsonl import source_words_for_pointer
    words = ['abaxial', 'dorsal']
    ok(source_words_for_pointer(words, '0101') == ['abaxial'],
       'src_tgt=0101 → 只挂 abaxial')
    ok(source_words_for_pointer(words, '0201') == ['dorsal'],
       'src_tgt=0201 → 只挂 dorsal')
    ok(source_words_for_pointer(words, '0000') == words,
       'synset 级指针（0000）仍挂整个 synset')
    ok(source_words_for_pointer(words, 'zz01') == words,
       '非法 source 退回整个 synset（不静默丢）')

    print('\n=== §3 kaikki 链接标题 → 语言 ===')
    import build_etymology_db_from_kaikki as ety
    ok(ety.parse_language('dictio#Latin') == 'Latin', '无冒号标题 #Latin')
    ok(ety.parse_language('dictio#Latin:gloss') == 'Latin', '带冒号标题 #Latin:gloss')
    ok(ety.parse_language('dixionare#Middle_English') == 'Middle English',
       '下划线语言名')

    print('\n=== §4 搭配 PMI 用调用方 window ===')
    import build_collocations as coll
    captured = []
    original = coll.bc.pmi

    def fake_pmi(c, fa, fb, n_tok, window):
        captured.append(window)
        return 1.0

    try:
        coll.bc.pmi = fake_pmi
        data = {
            'freq': {'a': 10, 'b': 5},
            'pos_of': {'b': 'nn'},
            'targets': ['a'],
            'colloc_list': ['b'],
            'n_tok': 100,
            'base': 100,
            'left': {0: 3},
            'right': {},
        }
        rows, _dropped = coll.build_rows(data, min_count=1, window=6)
    finally:
        coll.bc.pmi = original
    ok(bool(rows), 'build_rows 产出了一行')
    ok(captured == [6], 'PMI 收到的 window 是 6（实际 %r）' % (captured,))

    print('\n=== §5 index_meta 统计与关系行数守恒 ===')
    from build_unified_index_v2 import UnifiedIndexBuilder
    b = UnifiedIndexBuilder()
    b._add_relation('a', 'b', 'synonym', 'kaikki', {'n': 1})
    b._add_relation('a', 'b', 'synonym', 'wordnet', {'n': 2})
    ok(len(b.relations) == 1, '同 (word,target,type) 只留一条关系')
    ok(b.stats['synonym'] == 1,
       '多源命中同一关系时 stats 只加一次（实际 %r）' % (dict(b.stats),))
    b._add_relation('a', '-', 'inflection', 'kaikki', {})
    b._add_relation('a', 'x<id:y', 'morphophonology', 'kaikki', {})
    ok(len(b.relations) == 1, '占位符 / <id: 目标在最后一道闸被拒')

    print('\n' + '=' * 60)
    if FAIL:
        print('数据脚本守卫：PASS %d / FAIL %d' % (PASS, FAIL))
        return 1
    print('数据脚本守卫：PASS %d / FAIL 0' % PASS)
    return 0


if __name__ == '__main__':
    sys.exit(main())
