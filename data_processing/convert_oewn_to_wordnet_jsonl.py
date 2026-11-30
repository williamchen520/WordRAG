#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""OEWN 2025 -> wordnet.jsonl（主库三段链 ``--wordnet`` 分支的本地源适配器）。

为什么需要这个脚本
------------------
``build_unified_index_v2.py`` 的 ``--wordnet`` 是 ``required=True``，历史实现
``convert_wordnet_to_jsonl.py`` 依赖 NLTK 在线下载 WordNet 3.0 语料。本轮重建
用户明确「不用管 nltk」，而 OEWN 2025 是已下载的 9 个真实源之一
（``data/sources/english-wordnet-2025.zip``），本身就是 WordNet。

本脚本从该 ZIP **直读 WNDB ``data.*``**（不解压、不联网、不 import nltk），
按 ``data_processing/wordnet_fields.py`` 的权威字段表生成等价的
``wordnet.jsonl``，把三段链的 wordnet 分支接到真实已下载源上。

严格保持「各自独立建库 + 联邦索引」原则
----------------------------------------
OEWN 的完整结构化数据已经独立落在 ``data/oewn.db``（107,519 synset /
185,129 sense / 指针 / gloss）。本脚本只把**关系引用**喂给统一索引层，
不把 OEWN 并进主库、不改任何 DDL、不动 ``oewn.db``。

字段与归一化口径（对齐 ``convert_wordnet_to_jsonl.py``）
------------------------------------------------------
  * 按 ``(word, pos)`` 聚合，``pos`` ∈ noun / verb / adjective / adverb
  * lemma 下划线 -> 空格、剥离 ``(a)/(p)/(ip)`` 括号后缀、小写
  * ``synonyms`` = 同 synset 的其他 lemma
  * ``related_words`` = ``also_see`` + ``similar_to``（历史兼容字段）
  * WNDB 指针符号 -> 16 个关系字段，见 ``PTR_SYMBOL_TO_FIELD``
  * 输出字段名直接取自 ``FIELD_TO_RELATION_TYPE``，杜绝手抄漂移

保留结构化信息（走 sidecar，不污染 wordnet.jsonl 契约）
------------------------------------------------------
``wordnet.jsonl`` 顶层**只放** ``word`` / ``pos`` / ``definition`` / ``examples``
和 17 个权威关系字段 —— 与 nltk 版 ``convert_wordnet_to_jsonl.py`` 字段集合逐字一致，
可互换，且能通过 ``tests/check_wordnet_field_map.py`` §3 的「上游加字段、下游没接」检查。
源 synset 的 offset / lex_filenum / ss_type / 指针符号计数 / gloss 全文另行写到
``data/structured/oewn_wordnet_structured.jsonl``（按源分开的无损 sidecar，本项目
本轮既定做法）。二者以 ``(word, pos)`` 关联，换机器可据此复核每条关系的真实来源。

⚠ 曾把 ``structured`` 直接塞进 ``wordnet.jsonl`` 顶层，被 §3 守卫正确报红
（不是误报）：它要求除 4 个结构字段外每个顶层字段都必须在映射表里。
**不要改守卫洗白**，把元数据挪到 sidecar 才是符合契约的解法。

用法（默认干跑，只报数；``--apply`` 才写文件）::

    python data_processing/convert_oewn_to_wordnet_jsonl.py
    python data_processing/convert_oewn_to_wordnet_jsonl.py --apply
"""
import argparse
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 新增可执行入口按 AGENTS.md 约定做控制台编码兜底。
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                    # 输出编码失败不该挡住构建
    pass

# 复用已验证的 WNDB 解析器，不另写一套（铁律 1）。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_oewn  # noqa: E402
from wordnet_fields import FIELD_TO_RELATION_TYPE  # noqa: E402

DEFAULT_ZIP = os.path.join(ROOT, 'data', 'sources', 'english-wordnet-2025.zip')
DEFAULT_OUT = os.path.join(ROOT, 'data', 'sources', 'wordnet', 'wordnet.jsonl')
DEFAULT_SIDECAR = os.path.join(ROOT, 'data', 'structured',
                               'oewn_wordnet_structured.jsonl')

# WNDB 指针符号 -> wordnet.jsonl 关系字段。**唯一出处**，与 convert_wordnet_to_jsonl.py
# 的 nltk 方法逐一对应；反向 domain / 分词指针没有对应字段，跳过并报数，不静默丢。
PTR_SYMBOL_TO_FIELD = {
    '!': 'antonyms',
    '@': 'hypernyms',
    '~': 'hyponyms',
    '%p': 'holonyms', '%m': 'holonyms', '%s': 'holonyms',
    '#p': 'meronyms', '#m': 'meronyms', '#s': 'meronyms',
    '*': 'entailments',
    '>': 'causes',
    '$': 'verb_groups',
    '&': 'similar_to',
    '^': 'also_see',
    '=': 'attribute',
    ';c': 'topic_domains',
    ';r': 'region_domains',
    ';u': 'usage_domains',
    '+': 'derived_words',
    '\\': 'derived_words',
}
# 明确「不映射」的符号（不是解析失败，是设计选择），单列出来便于复核。
UNMAPPED_SYMBOLS = {
    '-c': 'member of domain TOPIC（反向，nltk 侧无对应字段）',
    '-r': 'member of domain REGION（反向）',
    '-u': 'member of domain USAGE（反向）',
    '<': 'participle of verb（无对应字段）',
}

POS_MAP = {'n': 'noun', 'v': 'verb', 'a': 'adjective',
           's': 'adjective', 'r': 'adverb'}

BRACKET_SUFFIX = re.compile(r'\((?:a|p|ip)\)$')
OUT_FIELDS = tuple(FIELD_TO_RELATION_TYPE)          # 17 个权威字段，不手抄


def norm_lemma(raw):
    """OEWN lemma -> 主库词形：下划线转空格、剥离括号后缀、小写。"""
    w = raw.replace('_', ' ').strip().lower()
    w = BRACKET_SUFFIX.sub('', w)
    return w.strip()


def source_words_for_pointer(words, src_tgt, stats=None):
    """词级指针只属于**源 synset 的那一个 lemma**。

    WNDB 的 `source/target` 是 4 位十六进制：前 2 位 source、后 2 位 target，
    两段都是 1-based。旧实现只解码 target，源仍然摊到整个 synset —— 实测
    `{abaxial, dorsal}` 的 `!` 指针（src_tgt=0101）会给 `dorsal` 也挂上
    `adaxial`（dorsal 的真反义是 ventral）。这里把源半段也解出来。

    解析失败 / 越界时退回整个 synset（宁可多挂，不静默丢；越界本身由
    `ptr_bad_source` 统计，不冒充成功）。
    """
    if not src_tgt or src_tgt == '0000':
        return words
    try:
        src_idx = int(src_tgt[:2], 16)
    except ValueError:
        if stats is not None:
            stats['ptr_bad_source'] += 1
        return words
    if 0 < src_idx <= len(words):
        return [words[src_idx - 1]]
    if stats is not None:
        stats['ptr_bad_source'] += 1
    return words


def read_synsets(zf):
    """直读 ZIP 里 4 个 data.*，返回 (synsets, offset 索引, 统计)。"""
    synsets, st = [], Counter()
    for fn, file_pos in build_oewn.DATA_FILES:
        name = 'oewn2025/' + fn
        if name not in zf.namelist():
            raise SystemExit('ZIP 里缺条目：%s' % name)
        got, one = build_oewn.read_data_file((zf, name), file_pos)
        synsets.extend(got)
        for k, v in one.items():
            st[k] += v

    # (ss_type, offset) -> [归一化词形]。
    # ⚠ WNDB 指针的第 3 段 pos 只用 n/v/a/r 四个字母，**没有 's'**：形容词卫星
    # synset 在 data.adj 里 ss_type='s'，但指向它的指针一律写 'a'。实测 20,582 个
    # 指针（&/+/\/-c/-u/^/!/;c）因此查不到目标。所以除了按真实 ss_type 建键，
    # 还要给卫星 synset 补一个 (a, offset) 别名键；setdefault 保证不覆盖同 offset
    # 的真实 'a' synset（两者 offset 不同，实测无冲突）。
    by_offset = {}
    for s in synsets:
        words = [norm_lemma(w['raw']) for w in s['words']]
        words = [w for w in words if w]
        by_offset[(s['ss_type'], s['off'])] = words
        if s['ss_type'] == 's':
            by_offset.setdefault(('a', s['off']), words)
    return synsets, by_offset, st


def convert(zf):
    """返回 (rows, stat)。rows 是 [(word, pos, obj)]，按 word/pos 排序。"""
    synsets, by_offset, st = read_synsets(zf)
    agg = defaultdict(lambda: defaultdict(lambda: {
        'relations': defaultdict(set),
        'glosses': set(),
        'synsets': [],
        'ptr_symbols': Counter(),
    }))
    unresolved = Counter()

    for s in synsets:
        words = [norm_lemma(w['raw']) for w in s['words']]
        words = [w for w in words if w]
        if not words:
            continue
        pos = POS_MAP.get(s['ss_type'], s['ss_type'])
        gloss = s['gloss'].strip()

        # synonyms：同 synset 内的其他 lemma（与 nltk 侧 others 同义）。
        for w in words:
            e = agg[w][pos]
            e['glosses'].add(gloss)
            e['synsets'].append({'pos': s['ss_type'], 'offset': s['off'],
                                 'lex_filenum': s['lex_filenum']})
            for other in words:
                if other != w:
                    e['relations']['synonyms'].add(other)

        # 指针：目标 synset 的全部 lemma（词级指针用 src_tgt 精确定位）。
        for symbol, off_str, tgt_pos, src_tgt in s['ptrs']:
            st['ptr_seen'] += 1
            field = PTR_SYMBOL_TO_FIELD.get(symbol)
            if field is None:
                if symbol in UNMAPPED_SYMBOLS:
                    st['ptr_unmapped'] += 1
                else:
                    st['ptr_unknown_symbol'] += 1
                    unresolved[symbol] += 1
                continue
            try:
                tgt_off = int(off_str)
            except ValueError:
                st['ptr_bad_offset'] += 1
                continue
            targets = by_offset.get((tgt_pos, tgt_off))
            if targets is None:
                # 卫星形容词的指针 pos 有时写 'a'，回退到该文件的 'a' 键。
                targets = by_offset.get((tgt_pos if tgt_pos != 's' else 'a', tgt_off))
            if targets is None:
                st['ptr_unresolved'] += 1
                unresolved[symbol] += 1
                continue

            # src_tgt 是 4 位十六进制：前 2 位 source word 序号、后 2 位 target 序号
            # （两段都 1-based）。非 0000 表示词级指针（如反义词）：
            #   · source 半段决定这条关系挂在**哪个 lemma** 上；
            #   · target 半段决定指向**哪个 lemma**。
            # 旧实现只解码 target，source 仍摊到整个 synset —— 见
            # `source_words_for_pointer` 的 docstring。
            if src_tgt and src_tgt != '0000':
                try:
                    tgt_idx = int(src_tgt[-2:], 16)
                    if 0 < tgt_idx <= len(targets):
                        targets = [targets[tgt_idx - 1]]
                except ValueError:
                    st['ptr_bad_target'] += 1
                st['ptr_word_level'] += 1

            for w in source_words_for_pointer(words, src_tgt, st):
                e = agg[w][pos]
                e['ptr_symbols'][symbol] += 1
                for t in targets:
                    if t and t != w:
                        e['relations'][field].add(t)

    rows = []
    for word in sorted(agg):
        for pos in sorted(agg[word]):
            e = agg[word][pos]
            rel = e['relations']
            # 兼容字段：related_words = also_see + similar_to（与 nltk 版一致）。
            rel['related_words'] = set(rel['also_see']) | set(rel['similar_to'])
            obj = {
                'word': word,
                'pos': pos,
                'definition': ' | '.join(sorted(g for g in e['glosses'] if g)),
                'examples': [],
            }
            for f in OUT_FIELDS:
                obj[f] = sorted(rel.get(f, ()))
            # 元数据走 sidecar，不进 wordnet.jsonl 顶层（见文件头说明）。
            sidecar = {
                'word': word,
                'pos': pos,
                'source': 'OEWN-2025',
                'source_file': 'english-wordnet-2025.zip',
                'synsets': e['synsets'],
                'ptr_symbols': dict(sorted(e['ptr_symbols'].items())),
                'glosses': sorted(g for g in e['glosses'] if g),
            }
            rows.append((word, pos, obj, sidecar))

    # 只对非空字段计数，便于和 nltk 版对账。
    for f in OUT_FIELDS:
        st['field__' + f] = sum(1 for _, _, o, _ in rows if o[f])
    st['rows'] = len(rows)
    st['lemmas'] = len(agg)
    if unresolved:
        st['unresolved_breakdown'] = dict(unresolved)
    return rows, st


def main():
    ap = argparse.ArgumentParser(
        description='OEWN 2025 ZIP -> wordnet.jsonl（三段链 --wordnet 分支，不用 nltk）')
    ap.add_argument('--zip', default=DEFAULT_ZIP, help='OEWN 2025 ZIP（默认直读，不解压）')
    ap.add_argument('--out', default=DEFAULT_OUT, help='输出 wordnet.jsonl')
    ap.add_argument('--structured-out', default=DEFAULT_SIDECAR,
                    help='结构化元数据 sidecar（按源分开，不进 wordnet.jsonl 顶层）')
    ap.add_argument('--apply', action='store_true', help='真正写文件（默认干跑只报数）')
    a = ap.parse_args()

    if not zipfile.is_zipfile(a.zip):
        raise SystemExit('找不到 OEWN ZIP：%s' % a.zip)
    zf = zipfile.ZipFile(a.zip)
    print('[输入] %s（ZIP 直读，不解压、不联网、不 import nltk）' % a.zip)
    print('[输出] %s' % a.out)
    print('[元数据 sidecar] %s' % a.structured_out)

    rows, st = convert(zf)
    print()
    print('=' * 66)
    print('[干跑统计] OEWN -> wordnet.jsonl')
    print('  synset            %s' % format(st['synsets'], ','))
    print('  lemma             %s' % format(st['lemmas'], ','))
    print('  (word,pos) 行     %s' % format(st['rows'], ','))
    print('  指针已见          %s' % format(st['ptr_seen'], ','))
    print('  指针已映射        %s' % format(st['ptr_seen'] - st['ptr_unmapped']
                                          - st['ptr_unknown_symbol'], ','))
    print('  反向/分词跳过     %s' % format(st['ptr_unmapped'], ','))
    print('  未知符号          %s' % format(st['ptr_unknown_symbol'], ','))
    print('  目标 synset 未解析 %s' % format(st['ptr_unresolved'], ','))
    print('  -- 各字段非空行数 --')
    for f in OUT_FIELDS:
        print('    %-18s %s' % (f, format(st['field__' + f], ',')))
    print('=' * 66)
    if st.get('unresolved_breakdown'):
        print('  未解析/未知符号明细：%s' % st['unresolved_breakdown'])

    if not a.apply:
        print('\n（干跑，不写文件；加 --apply 才落盘）')
        return
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(a.structured_out)), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as fh:
        for _, _, obj, _ in rows:
            fh.write(json.dumps(obj, ensure_ascii=False) + '\n')
    with open(a.structured_out, 'w', encoding='utf-8') as fh:
        for _, _, _, side in rows:
            fh.write(json.dumps(side, ensure_ascii=False) + '\n')
    print('\n[完成] 写出 %s 行 -> %s（%s B）'
          % (format(len(rows), ','), a.out,
             format(os.path.getsize(a.out), ',')))
    print('[完成] 结构化 sidecar -> %s（%s B）'
          % (a.structured_out, format(os.path.getsize(a.structured_out), ',')))


if __name__ == '__main__':
    main()
