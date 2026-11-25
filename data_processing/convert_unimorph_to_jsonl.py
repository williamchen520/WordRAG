#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UniMorph eng TSV → relations JSONL 适配器

2026-11-25 按真实下载文件重写（旧版有三处硬错，见文件末「改写记录」）：

  · 真实路径是 `data/sources/unimorph-eng.tsv`，不是 `data/sources/unimorph/eng.tsv`；
  · 真实特征束只有 13 种原子，且 **`V.PTCP` / `IMP+SBJV` 是整体原子**
    （不是 `V` + `PTCP`，也不能按 `+` 再拆）；旧版的
    `frozenset(['V', 'V;PTCP'.split(';')[0], 'PRS'])` 实际等于 `{'V','PRS'}`，
    是一条写错的启发式；
  · 旧版把同一 (词形→词干) 的多条特征只留前 5 个并用 `|` 拼成字符串，
    其余结构全丢。本版保留**全部**特征束与原子原文。

输入：三列 TSV `lemma \t form \t 特征束`（652,477 行 / 13 种原子 / 全量 3 列）
输出：每行一个 JSON，除兼容字段外新增 `structured`，保留无损结构。

用法：
  python data_processing/convert_unimorph_to_jsonl.py --dry-run --limit 20000
  python data_processing/convert_unimorph_to_jsonl.py
"""

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_INPUT = os.path.join(ROOT, 'data', 'sources', 'unimorph-eng.tsv')
DEFAULT_OUTPUT = os.path.join(ROOT, 'data', 'sources', 'unimorph',
                              'unimorph_relations.jsonl')

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# ---------------------------------------------------------------------------
# 实测的 13 种原子（2026-11-25 全量 652,477 行统计，一个不多一个不少）。
# 原子可以含 '.' 与 '+'，所以**只按 ';' 切**，不对原子本身做二次拆分。
# ---------------------------------------------------------------------------
KNOWN_ATOMS = frozenset((
    'N', 'SG', 'ADJ', 'V', 'PL', 'PRS', 'V.PTCP', 'PST',
    'NFIN', 'IMP+SBJV', '3', 'CMPR', 'SPRL',
))
POS_MAP = {'N': 'noun', 'V': 'verb', 'ADJ': 'adj', 'ADV': 'adv',
           'PRO': 'pron', 'ADP': 'prep', 'CONJ': 'conj', 'DET': 'det'}

# 特征束 → (分类槽标签, 中文槽位描述)。键用 frozenset，与顺序无关。
EXACT_MAP = {
    frozenset(['N', 'PL']): (['plural'], '名词-复数'),
    frozenset(['N', 'SG']): (['singular'], '名词-单数'),
    frozenset(['V', 'PRS', '3', 'SG']): (
        ['present', 'singular', 'third-person'], '动词-第三人称单数现在式'),
    frozenset(['V', 'PST']): (['past'], '动词-过去式'),
    frozenset(['V', 'V.PTCP', 'PRS']): (
        ['present', 'participle'], '动词-现在分词'),
    frozenset(['V', 'V.PTCP', 'PST']): (
        ['past', 'participle'], '动词-过去分词'),
    frozenset(['V', 'NFIN']): (['infinitive'], '动词-不定式'),
    frozenset(['V', 'IMP+SBJV']): (
        ['imperative', 'subjunctive'], '动词-命令/虚拟式'),
    frozenset(['ADJ', 'CMPR']): (['comparative'], '形容词-比较级'),
    frozenset(['ADJ', 'SPRL']): (['superlative'], '形容词-最高级'),
}

# 单原子兜底（组合没命中时逐原子解释，不静默吞掉）
SINGLE_FEATURE_MAP = {
    'PL': (['plural'], '复数'),
    'SG': (['singular'], '单数'),
    'PST': (['past'], '过去式'),
    'PRS': (['present'], '现在式'),
    'V.PTCP': (['participle'], '分词'),
    'NFIN': (['infinitive'], '不定式'),
    'IMP+SBJV': (['imperative', 'subjunctive'], '命令/虚拟式'),
    '3': (['third-person'], '第三人称'),
    'CMPR': (['comparative'], '比较级'),
    'SPRL': (['superlative'], '最高级'),
}


def parse_schema(schema):
    """特征串 → (词性, 原子列表)。只按 ';' 切，原子原样保留。"""
    atoms = [a.strip() for a in schema.split(';') if a.strip()]
    if not atoms:
        return '', []
    pos = POS_MAP.get(atoms[0], atoms[0].lower())
    return pos, atoms[1:]


def schema_to_tags(schema):
    """→ (词性, 标签列表, 槽位描述, 原子列表)。未知原子也报数，不静默。"""
    pos, features = parse_schema(schema)
    atoms = [a.strip() for a in schema.split(';') if a.strip()]
    key = frozenset(atoms)
    if key in EXACT_MAP:
        tags, slot = EXACT_MAP[key]
        return pos, list(tags), slot, atoms
    tags, slots = [], []
    for f in features:
        if f in SINGLE_FEATURE_MAP:
            t, s = SINGLE_FEATURE_MAP[f]
            tags.extend(t)
            slots.append(s)
        else:
            tags.append(f.lower())
            slots.append('未知特征:' + f)
    if not slots:
        slots = ['原形']
    return pos, tags, '/'.join(slots[:3]), atoms


def convert(input_file, output_file, dry_run=False, limit=0):
    print('[输入] %s' % input_file)
    print('[输出] %s%s' % (output_file, '（干跑，不写文件）' if dry_run else ''))
    if not os.path.exists(input_file):
        raise SystemExit('找不到源文件：%s\n'
                         '应在 data/sources/unimorph-eng.tsv（三列 TSV）' % input_file)

    stats = Counter()
    start = time.time()
    agg = {}

    with open(input_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            if limit and line_num > limit:
                stats['limited'] += 1
                break
            line = line.rstrip('\r\n')
            if not line:
                stats['blank'] += 1
                continue
            cols = line.split('\t')
            if len(cols) != 3:
                stats['bad_cols'] += 1
                continue
            lemma, form, schema = (c.lower().strip() if i < 2 else c.strip()
                                   for i, c in enumerate(cols))
            if not lemma or not form or lemma == form:
                stats['skipped_self'] += 1
                continue

            stats['rows'] += 1
            atoms = [a.strip() for a in schema.split(';') if a.strip()]
            for a in atoms:
                if a not in KNOWN_ATOMS:
                    stats['unknown_atom'] += 1
            pos, tags, slot, atoms = schema_to_tags(schema)

            key = (form, lemma)
            entry = agg.get(key)
            if entry is None:
                entry = {
                    'word': form,
                    'target': lemma,
                    'relation_type': 'inflection',
                    'tags': [],
                    'structured': {
                        'pos': pos,
                        'schemas': [],
                        'feature_bundles': [],
                        'slots': [],
                        'atoms': set(),
                    },
                }
                agg[key] = entry
            if schema not in entry['structured']['schemas']:
                entry['structured']['schemas'].append(schema)
                entry['structured']['feature_bundles'].append(atoms)
                entry['structured']['slots'].append(slot)
            entry['structured']['atoms'].update(atoms)
            if pos and not entry['structured']['pos']:
                entry['structured']['pos'] = pos
            for t in tags:
                if t not in entry['tags']:
                    entry['tags'].append(t)
            if line_num % 200000 == 0:
                print('  已读取 %s 行' % format(line_num, ','))

    # 序列化前把 set 换成排序列表（JSON 不能存 set）
    for entry in agg.values():
        s = entry['structured']
        s['atoms'] = sorted(s['atoms'])
        # 兼容字段：旧版只留前 5 个 schema，本版保留全部
        entry['unimorph_schema'] = '|'.join(s['schemas'])

    elapsed = time.time() - start
    print('\n' + '=' * 66)
    print('[完成] UniMorph 转换（%s）' % ('干跑' if dry_run else '写入'))
    print('  读取行数        %s' % format(stats['rows'], ','))
    print('  聚合关系数      %s（词形→词干 去重）' % format(len(agg), ','))
    print('  坏列数          %s' % format(stats['bad_cols'], ','))
    print('  未知原子        %s' % format(stats['unknown_atom'], ','))
    print('  自指/空行跳过   %s' % format(stats['skipped_self'] + stats['blank'], ','))
    print('  行数上限截断    %s' % ('是（--limit %d）' % limit if limit else '否'))
    print('  耗时            %.1f 秒' % elapsed)
    print('=' * 66)

    if dry_run:
        return agg

    out_dir = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(out_dir, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        for entry in agg.values():
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    print('  输出文件 %s (%.1f MB)' % (
        output_file, os.path.getsize(output_file) / 1e6))
    return agg


def main():
    ap = argparse.ArgumentParser(description='UniMorph → relations JSONL（结构化保留版）')
    ap.add_argument('--input', default=DEFAULT_INPUT,
                    help='三列 TSV（默认 data/sources/unimorph-eng.tsv）')
    ap.add_argument('--output', default=DEFAULT_OUTPUT)
    ap.add_argument('--dry-run', action='store_true', help='只统计、不写文件')
    ap.add_argument('--limit', type=int, default=0, help='只读前 N 行（干跑用，0=全量）')
    a = ap.parse_args()
    convert(a.input, a.output, dry_run=a.dry_run, limit=a.limit)


if __name__ == '__main__':
    main()


# ---------------------------------------------------------------------------
# 改写记录（2026-11-25，符合 docs/SOURCE-FORMAT-ANALYSIS.md）
#   1) 默认输入 data/sources/unimorph/eng.tsv → data/sources/unimorph-eng.tsv
#   2) EXACT_MAP 按 13 个真实原子重写；删掉 'V;PTCP'.split(';')[0] 那条错写法
#   3) `unimorph_schema` 由「前 5 个 schema 拼串」改为「全部 schema 拼串」，
#      并新增 structured.{schemas,feature_bundles,slots,atoms,pos} 无损保留
#   4) 新增 --dry-run / --limit，便于在 D 盘环境里只跑通解析器而不落盘
# ---------------------------------------------------------------------------
