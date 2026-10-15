#!/usr/bin/env python3
"""
MorphoLex xlsx → morphemes JSONL 适配器

输入: data/sources/morpholex/MorphoLEX_en.xlsx（34 个 Sheet）
输出: data/sources/morpholex/morpholex_morphemes.jsonl

遍历 31 个 PRS 数据 Sheet（跳过 Presentation 和 3 个词素汇总表），
解析 MorphoLexSegm 切分串提取词素：
- 前缀: <mis< / <tri<      → 记号 <xxx<
- 词根: {(hit)} (alien)     → 花括号内的 (xxx)
- 后缀: >ist> >ic>          → 记号 >xxx>

每行输出格式（对齐 etymology_db.jsonl 的 morphemes 字段结构，
便于 build_unified_index_v2.py 复用 extract 逻辑）:
{
  "word": <单词，小写>,
  "pos": <Penn词性码映射>,
  "nmorph": <词素数>,
  "prs_signature": "P,R,S",
  "segmentation": "<原始切分串>",
  "morphemes": [{"form": <词素>, "type": "prefix|root|suffix"}],
  "source": "morpholex"
}

用法:
  python convert_morpholex_to_jsonl.py \
    --input data/sources/morpholex/MorphoLEX_en.xlsx \
    --output data/sources/morpholex/morpholex_morphemes.jsonl
"""

import argparse
import json
import os
import re
import time
from collections import defaultdict

import openpyxl

# 切分记号正则
PREFIX_RE = re.compile(r'<([^<>]+)<')
SUFFIX_RE = re.compile(r'>([^<>]+)>')
ROOT_RE = re.compile(r'\(([^()]+)\)')

# Penn Treebank 词性码 → 可读词性
POS_MAP = {
    'NN': 'noun', 'NNS': 'noun', 'NNP': 'noun', 'NNPS': 'noun',
    'VB': 'verb', 'VBD': 'verb', 'VBG': 'verb', 'VBN': 'verb',
    'VBP': 'verb', 'VBZ': 'verb',
    'JJ': 'adj', 'JJR': 'adj', 'JJS': 'adj',
    'RB': 'adv', 'RBR': 'adv', 'RBS': 'adv',
}

SKIP_SHEETS = {'Presentation', 'All prefixes', 'All suffixes', 'All roots'}


def map_pos(pos):
    """Penn 码映射（可带 | 组合，取第一个）"""
    if not pos:
        return ''
    first = str(pos).split('|')[0].strip()
    return POS_MAP.get(first, first.lower())


def parse_segmentation(segm):
    """解析 MorphoLexSegm 切分串 → 词素列表

    保持出现顺序（前缀在词前，词根中间，后缀在词尾）。
    MorphoLex 的记号：前缀 <xxx<、后缀 >xxx>、词根 {(xxx)} 或裸 (xxx)
    """
    segm = segm.strip()
    morphemes = []
    seen = set()

    # 按出现位置顺序提取全部词素
    tokens = []
    for m in PREFIX_RE.finditer(segm):
        tokens.append((m.start(), 'prefix', m.group(1)))
    for m in SUFFIX_RE.finditer(segm):
        tokens.append((m.start(), 'suffix', m.group(1)))
    for m in ROOT_RE.finditer(segm):
        tokens.append((m.start(), 'root', m.group(1)))

    tokens.sort(key=lambda t: t[0])
    for _, mtype, form in tokens:
        form = form.lower().strip()
        if form and (form, mtype) not in seen:
            seen.add((form, mtype))
            morphemes.append({'form': form, 'type': mtype})

    return morphemes


def convert(input_file, output_file):
    print(f"[输入] {input_file}")
    print(f"[输出] {output_file}")
    print()

    wb = openpyxl.load_workbook(input_file, read_only=True)
    stats = defaultdict(int)
    start = time.time()

    out = open(output_file, 'w', encoding='utf-8')
    total_words = 0

    for sheet_name in wb.sheetnames:
        if sheet_name in SKIP_SHEETS:
            continue
        ws = wb[sheet_name]

        # 动态找表头行（含 MorphoLexSegm 的行）
        rows = ws.iter_rows(values_only=True)
        header = None
        header_idx = None
        for i, r in enumerate(rows):
            if r and any(c == 'MorphoLexSegm' for c in r if c):
                header = {c: j for j, c in enumerate(r) if c is not None}
                header_idx = i
                break
        if header is None:
            print(f"  [跳过] Sheet {sheet_name}: 未找到表头")
            continue

        col_word = header.get('Word')
        col_pos = header.get('POS')
        col_nmorph = header.get('Nmorph')
        col_prs = header.get('PRS_signature')
        col_segm = header.get('MorphoLexSegm')

        count = 0
        for r in rows:
            def get(col):
                return r[col] if col is not None and col < len(r) else None

            word = get(col_word)
            segm = get(col_segm)
            if not word or not segm:
                continue
            word = str(word).lower().strip()
            if not word or ' ' in word:
                continue

            morphemes = parse_segmentation(str(segm))
            if not morphemes:
                stats['no_morpheme'] += 1
                continue

            obj = {
                'word': word,
                'pos': map_pos(get(col_pos)),
                'nmorph': get(col_nmorph),
                'prs_signature': str(get(col_prs) or ''),
                'segmentation': str(segm),
                'morphemes': morphemes,
                'source': 'morpholex',
            }
            out.write(json.dumps(obj, ensure_ascii=False) + '\n')
            count += 1
            total_words += 1
            for m in morphemes:
                stats[f"morpheme_{m['type']}"] += 1

        print(f"  Sheet {sheet_name}: {count:,} 词")
        stats['words'] += count

    out.close()
    wb.close()

    elapsed = time.time() - start
    print()
    print("=" * 60)
    print("[完成] MorphoLex 转换完成")
    print(f"  输出文件: {output_file} ({os.path.getsize(output_file) / 1e6:.1f} MB)")
    print(f"  总单词数: {stats['words']:,}")
    print(f"  词根关系: {stats['morpheme_root']:,}")
    print(f"  前缀关系: {stats['morpheme_prefix']:,}")
    print(f"  后缀关系: {stats['morpheme_suffix']:,}")
    print(f"  无词素行: {stats['no_morpheme']:,}")
    print(f"  耗时: {elapsed:.1f}秒")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description='MorphoLex → morphemes JSONL 适配器')
    parser.add_argument('--input', default='data/sources/morpholex/MorphoLEX_en.xlsx')
    parser.add_argument('--output', default='data/sources/morpholex/morpholex_morphemes.jsonl')
    args = parser.parse_args()
    convert(args.input, args.output)


if __name__ == '__main__':
    main()
