#!/usr/bin/env python3
"""
UniMorph eng.tsv → relations JSONL 适配器

输入: data/sources/unimorph/eng.tsv（三列：词干 \t 词形 \t UniMorph特征码）
输出: data/sources/unimorph/unimorph_relations.jsonl

每行输出格式（与流水线 relations 格式对齐）:
{
  "word": <词形，小写>,
  "target": <词干，小写>,
  "relation_type": "inflection",
  "tags": [<分类槽友好的标签>],
  "unimorph_schema": "<原始特征串>"
}

UniMorph 特征码 → 分类槽映射参照 KaikkiClassifier.classify_infection() 的槽位命名
（动词过去式/现在分词/过去分词/三单/复数/所有格/比较级/最高级 等）。

用法:
  python convert_unimorph_to_jsonl.py \
    --input data/sources/unimorph/eng.tsv \
    --output data/sources/unimorph/unimorph_relations.jsonl
"""

import argparse
import json
import os
import time
from collections import defaultdict

# ============================================================================
# UniMorph 特征码 → (标签列表, 分类槽描述)
# ============================================================================

# 精确匹配（特征集合完全一致时优先）
EXACT_MAP = {
    frozenset(['N', 'PL']): (['plural'], '名词-复数'),
    frozenset(['V', 'PRS', '3', 'SG']): (['present', 'singular', 'third-person'], '动词-第三人称单数现在式'),
    frozenset(['V', 'PST']): (['past'], '动词-过去式'),
    frozenset(['V', 'V;PTCP'.split(';')[0], 'PRS']): (['present', 'participle'], '动词-现在分词'),
    frozenset(['V', 'PTCP', 'PST']): (['past', 'participle'], '动词-过去分词'),
    frozenset(['ADJ', 'CMPR']): (['comparative'], '形容词/副词-比较级'),
    frozenset(['ADJ', 'SPRL']): (['superlative'], '形容词/副词-最高级'),
    frozenset(['N', 'SG']): (['singular'], '名词-单数'),
    frozenset(['V', 'INF']): (['infinitive'], '动词-不定式'),
    frozenset(['N', 'PSS']): (['possessive'], '名词-所有格'),
}

# 单特征映射（兜底用）
SINGLE_FEATURE_MAP = {
    'PL': (['plural'], '复数'),
    'SG': (['singular'], '单数'),
    'PST': (['past'], '过去式'),
    'PRS': (['present'], '现在式'),
    'PRF': (['perfect'], '完成时'),
    'IPFV': (['imperfective'], '未完成体'),
    'PFV': (['perfective'], '完成体'),
    'CMPR': (['comparative'], '比较级'),
    'SPRL': (['superlative'], '最高级'),
    'INF': (['infinitive'], '不定式'),
    'PTCP': (['participle'], '分词'),
    'GER': (['gerund'], '动名词'),
    'NMLZ': (['nominalization'], '名物化'),
    'PSS': (['possessive'], '所有格'),
}

POS_MAP = {'N': 'noun', 'V': 'verb', 'ADJ': 'adj', 'ADV': 'adv',
           'PRO': 'pron', 'ADP': 'prep', 'CONJ': 'conj', 'DET': 'det'}


def parse_features(schema):
    """解析 UniMorph 特征串（分号分隔），返回 (词性, 特征列表)

    注意 UniMorph 用复合特征码如 V.PTCP（动词分词），归一化为 PTCP
    """
    parts = [p.strip() for p in schema.split(';') if p.strip()]
    parts = [('PTCP' if p == 'V.PTCP' else p) for p in parts]
    if not parts:
        return '', []
    pos_raw = parts[0]
    pos = POS_MAP.get(pos_raw, pos_raw.lower())
    features = parts[1:]
    return pos, features


def schema_to_tags(schema):
    """把 UniMorph 特征码转成 Wiktionary 风格 tags（供 classify_infection 使用）"""
    pos, features = parse_features(schema)

    key = frozenset([s.strip() for s in schema.split(';') if s.strip()] or [''])
    key = frozenset(('PTCP' if p == 'V.PTCP' else p) for p in key)
    if key in EXACT_MAP:
        tags, slot = EXACT_MAP[key]
        return pos, tags, slot

    # 组合兜底：逐个特征映射
    tags = []
    slots = []
    for f in features:
        if f in SINGLE_FEATURE_MAP:
            t, s = SINGLE_FEATURE_MAP[f]
            tags.extend(t)
            slots.append(s)
    if not slots:
        slots = ['其他屈折变化' if features else '原形']
        tags = [f.lower() for f in features]

    return pos, tags, '/'.join(slots[:3]) if slots else '其他屈折变化'


def convert(input_file, output_file):
    print(f"[输入] {input_file}")
    print(f"[输出] {output_file}")

    stats = defaultdict(int)
    start = time.time()

    # 先按 (word, target) 聚合：同一词形→词干的多条特征合并到一行
    agg = {}
    with open(input_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.rstrip('\n')
            if not line:
                continue
            cols = line.split('\t')
            if len(cols) < 3:
                stats['bad_lines'] += 1
                continue
            lemma, form, schema = cols[0].lower().strip(), cols[1].lower().strip(), cols[2].strip()
            if not lemma or not form or lemma == form:
                continue

            key = (form, lemma)
            if key not in agg:
                agg[key] = {
                    'word': form,
                    'target': lemma,
                    'relation_type': 'inflection',
                    'tags': [],
                    'schemas': [],
                }
            entry = agg[key]
            if schema not in entry['schemas']:
                entry['schemas'].append(schema)
            pos, tags, slot = schema_to_tags(schema)
            for t in tags:
                if t not in entry['tags']:
                    entry['tags'].append(t)
            if slot and slot not in entry['tags']:
                # 槽位描述放 tags 末尾，便于分类槽展示
                pass
            stats['relations'] += 1

            if line_num % 100000 == 0:
                print(f"  已读取 {line_num:,} 行")

    # 写出
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        for entry in agg.values():
            schemas = entry.pop('schemas')
            entry['unimorph_schema'] = '|'.join(schemas[:5])
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')

    elapsed = time.time() - start
    print()
    print("=" * 60)
    print(f"[完成] UniMorph 转换完成")
    print(f"  输出文件: {output_file} ({os.path.getsize(output_file) / 1e6:.1f} MB)")
    print(f"  原始行数: {stats['relations']:,}")
    print(f"  聚合后关系数: {len(agg):,}（词形→词干 去重）")
    print(f"  无效行: {stats['bad_lines']:,}")
    print(f"  耗时: {elapsed:.1f}秒")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description='UniMorph → relations JSONL 适配器')
    parser.add_argument('--input', default='data/sources/unimorph/eng.tsv')
    parser.add_argument('--output', default='data/sources/unimorph/unimorph_relations.jsonl')
    args = parser.parse_args()
    convert(args.input, args.output)


if __name__ == '__main__':
    main()
