#!/usr/bin/env python3
"""
检查数据源中 derived_words / synonyms / antonyms 字段的格式
用法：python3 check_derivation_fields.py --input ./data/sources/wiktionary.jsonl --limit 20
"""

import argparse
import json
import sys
from collections import Counter


def check_file(input_path: str, limit: int = 20):
    """检查文件中的字段格式"""
    print(f"{'='*70}")
    print(f"📋 检查文件: {input_path}")
    print(f"{'='*70}")

    total = 0
    has_derived = 0
    has_synonyms = 0
    has_antonyms = 0
    has_related = 0

    derived_formats = Counter()
    synonyms_formats = Counter()
    antonyms_formats = Counter()

    examples = {
        'derived_words': [],
        'synonyms': [],
        'antonyms': [],
        'related_words': []
    }

    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            total += 1
            if total > limit:
                break

            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue

            word = record.get('word', '?')

            # 检查 derived_words
            dw = record.get('derived_words')
            if dw:
                has_derived += 1
                if isinstance(dw, list):
                    if len(dw) > 0 and isinstance(dw[0], str):
                        derived_formats['list[str]'] += 1
                    elif len(dw) > 0 and isinstance(dw[0], dict):
                        derived_formats['list[dict]'] += 1
                    else:
                        derived_formats['list[other]'] += 1
                elif isinstance(dw, str):
                    derived_formats['str'] += 1
                else:
                    derived_formats[type(dw).__name__] += 1

                if len(examples['derived_words']) < 3:
                    examples['derived_words'].append((word, dw[:5] if isinstance(dw, list) else dw))

            # 检查 synonyms
            syn = record.get('synonyms')
            if syn:
                has_synonyms += 1
                if isinstance(syn, list):
                    if len(syn) > 0 and isinstance(syn[0], str):
                        synonyms_formats['list[str]'] += 1
                    elif len(syn) > 0 and isinstance(syn[0], dict):
                        synonyms_formats['list[dict]'] += 1
                    else:
                        synonyms_formats['list[other]'] += 1
                elif isinstance(syn, str):
                    synonyms_formats['str'] += 1
                else:
                    synonyms_formats[type(syn).__name__] += 1

                if len(examples['synonyms']) < 3:
                    examples['synonyms'].append((word, syn[:5] if isinstance(syn, list) else syn))

            # 检查 antonyms
            ant = record.get('antonyms')
            if ant:
                has_antonyms += 1
                if isinstance(ant, list):
                    if len(ant) > 0 and isinstance(ant[0], str):
                        antonyms_formats['list[str]'] += 1
                    elif len(ant) > 0 and isinstance(ant[0], dict):
                        antonyms_formats['list[dict]'] += 1
                    else:
                        antonyms_formats['list[other]'] += 1
                elif isinstance(ant, str):
                    antonyms_formats['str'] += 1
                else:
                    antonyms_formats[type(ant).__name__] += 1

                if len(examples['antonyms']) < 3:
                    examples['antonyms'].append((word, ant[:5] if isinstance(ant, list) else ant))

            # 检查 related_words
            rw = record.get('related_words')
            if rw:
                has_related += 1
                if len(examples['related_words']) < 3:
                    examples['related_words'].append((word, rw[:5] if isinstance(rw, list) else rw))

    # 输出统计
    print(f"\n📊 统计结果（前 {limit} 条）:")
    print(f"  总记录数:        {total}")
    print(f"  有 derived_words: {has_derived} ({has_derived/total*100:.1f}%)")
    print(f"  有 synonyms:      {has_synonyms} ({has_synonyms/total*100:.1f}%)")
    print(f"  有 antonyms:      {has_antonyms} ({has_antonyms/total*100:.1f}%)")
    print(f"  有 related_words: {has_related} ({has_related/total*100:.1f}%)")

    print(f"\n📋 derived_words 格式分布:")
    for fmt, count in derived_formats.most_common():
        print(f"  {fmt}: {count}")

    print(f"\n📋 synonyms 格式分布:")
    for fmt, count in synonyms_formats.most_common():
        print(f"  {fmt}: {count}")

    print(f"\n📋 antonyms 格式分布:")
    for fmt, count in antonyms_formats.most_common():
        print(f"  {fmt}: {count}")

    # 输出示例
    for field_name, field_examples in examples.items():
        if field_examples:
            print(f"\n📝 {field_name} 示例:")
            for word, value in field_examples:
                print(f"  [{word}]: {json.dumps(value, ensure_ascii=False)[:200]}")

    print()


def main():
    parser = argparse.ArgumentParser(description='检查数据源中派生词语段格式')
    parser.add_argument('--input', required=True, help='输入 JSONL 文件路径')
    parser.add_argument('--limit', type=int, default=20, help='检查的记录数（默认20）')
    args = parser.parse_args()

    check_file(args.input, args.limit)


if __name__ == '__main__':
    main()
