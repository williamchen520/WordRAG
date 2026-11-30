#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
词素标注脚本 (Morpheme Annotator)
==================================
功能：遍历数据源JSONL，给每个单词的词素打标签（语义+形态规则）。

工作流：
  1. 读取JSONL每条记录
  2. 用 MorphemeExtractor 提取词素（只提取词典明确标注的）
  3. 用 SemanticRouter 给每个词素判定语义（五层优先级）
  4. 把标注结果写回JSONL（新增 morphemes_annotated 字段）
  5. 输出统计信息

用法：
  python3 morpheme_annotator.py \
    --input ./data/sources/wiktionary.jsonl \
    --output ./data/sources_annotated/wiktionary.jsonl \
    --source wiktionary \
    --variant-rules ./morpheme/morpheme_variant_rules.json

注意：
  - 本脚本只标注，不建索引。建索引用 build_morpheme_index.py
  - 标注是离线一次性操作，跑完后查询时直接读标注结果
  - 不会修改原始文件，输出到新文件
"""

import json
import os
import sys
import time
import argparse
from typing import List, Dict, Any, Optional

# 导入同目录下的模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from morpheme_extractor import MorphemeExtractor
from morpheme_semantic_router import SemanticRouter


class MorphemeAnnotator:
    """词素标注器 - 遍历JSONL给每个单词的词素打标签"""

    def __init__(self, variant_rules_path: str, unbreakable_words_path: Optional[str] = None):
        self.extractor = MorphemeExtractor(variant_rules_path, unbreakable_words_path)
        self.router = SemanticRouter(variant_rules_path)
        self.stats = {
            'total_words': 0,
            'words_with_morphemes': 0,
            'unbreakable_words': 0,  # 不可拆词黑名单命中数
            'total_morphemes': 0,
            'morphemes_by_type': {'prefix': 0, 'suffix': 0, 'root': 0, 'affix': 0, 'other': 0},
            'morphemes_by_confidence': {'high': 0, 'medium': 0, 'low': 0, 'ambiguous': 0},
            'morphemes_by_layer': {1: 0, 2: 0, 3: 0, 4: 0, 5: 0},
            'unique_morpheme_ids': set(),
            'unique_standard_forms': set(),
            'words_with_ambiguous': 0,
            'bad_lines': 0,
            'rule_hits': {}
        }

    def annotate_record(self, record: Dict[str, Any], source: str) -> Dict[str, Any]:
        """
        标注一条记录
        :param record: JSONL记录
        :param source: 数据源名称
        :return: 带标注的记录（新增 morphemes_annotated 字段）
        """
        self.stats['total_words'] += 1

        # 不可拆词黑名单检查
        word = record.get('word', '')
        if self.extractor.is_unbreakable(word):
            self.stats['unbreakable_words'] += 1
            record['morphemes_annotated'] = []
            record['has_morpheme_annotation'] = False
            record['is_unbreakable'] = True
            return record

        # 提取词素
        raw_morphemes = self.extractor.extract(record, source)

        if not raw_morphemes:
            record['morphemes_annotated'] = []
            record['has_morpheme_annotation'] = False
            return record

        self.stats['words_with_morphemes'] += 1

        # 给每个词素判定语义
        annotated = []
        has_ambiguous = False
        for m in raw_morphemes:
            result = self.router.resolve(m, word_record=record)
            annotated.append(result)

            # 统计
            self.stats['total_morphemes'] += 1
            mtype = result['type'] if result['type'] in self.stats['morphemes_by_type'] else 'other'
            self.stats['morphemes_by_type'][mtype] += 1
            self.stats['morphemes_by_confidence'][result['confidence']] += 1
            self.stats['morphemes_by_layer'][result['confidence_layer']] += 1
            self.stats['unique_morpheme_ids'].add(result['morpheme_id'])
            self.stats['unique_standard_forms'].add(result['standard_form'])

            if result['is_ambiguous']:
                has_ambiguous = True

            if result['rule_id']:
                self.stats['rule_hits'][result['rule_id']] = \
                    self.stats['rule_hits'].get(result['rule_id'], 0) + 1

        if has_ambiguous:
            self.stats['words_with_ambiguous'] += 1

        record['morphemes_annotated'] = annotated
        record['has_morpheme_annotation'] = True
        record['morpheme_count'] = len(annotated)

        return record

    def annotate_file(self, input_path: str, output_path: str, source: str,
                       max_lines: int = 0):
        """
        标注整个文件
        :param input_path: 输入JSONL路径
        :param output_path: 输出JSONL路径
        :param source: 数据源名称
        :param max_lines: 最多处理多少行（0=全部）
        """
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        start_time = time.time()
        lines_processed = 0

        with open(input_path, 'r', encoding='utf-8') as fin, \
             open(output_path, 'w', encoding='utf-8') as fout:

            for line in fin:
                line = line.strip()
                if not line:
                    continue

                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    self.stats['bad_lines'] += 1
                    if self.stats['bad_lines'] <= 5:
                        print(f"    ⚠️  第 {lines_processed + 1} 行 JSON 解析失败")
                    continue

                annotated = self.annotate_record(record, source)
                fout.write(json.dumps(annotated, ensure_ascii=False) + '\n')

                lines_processed += 1
                if max_lines > 0 and lines_processed >= max_lines:
                    break

                # 每10万行打印一次进度
                if lines_processed % 100000 == 0:
                    elapsed = time.time() - start_time
                    speed = lines_processed / elapsed if elapsed > 0 else 0
                    print(f"  已处理 {lines_processed:,} 行, 速度: {speed:,.0f} 行/秒, "
                          f"耗时: {elapsed:.1f}秒")

        elapsed = time.time() - start_time
        self._print_stats(lines_processed, elapsed)

    def _print_stats(self, lines_processed: int, elapsed: float):
        """打印统计信息"""
        s = self.stats
        print("\n" + "=" * 70)
        print("📊 词素标注结果统计")
        print("=" * 70)
        print(f"  处理单词数:        {lines_processed:,}")
        print(f"  有词素标注的单词:  {s['words_with_morphemes']:,} "
              f"({s['words_with_morphemes']/max(s['total_words'],1)*100:.1f}%)")
        print(f"  不可拆词黑名单:    {s['unbreakable_words']:,} "
              f"({s['unbreakable_words']/max(s['total_words'],1)*100:.1f}%)")
        print(f"  总词素数:          {s['total_morphemes']:,}")
        print(f"  平均每词词素数:    {s['total_morphemes']/max(s['words_with_morphemes'],1):.2f}")
        print(f"  唯一词素ID数:      {len(s['unique_morpheme_ids']):,}")
        print(f"  唯一标准形式数:    {len(s['unique_standard_forms']):,}")
        print(f"  含ambiguous的词:   {s['words_with_ambiguous']:,}")
        print()

        print("  【词素类型分布】")
        for mtype, count in sorted(s['morphemes_by_type'].items(), key=lambda x: -x[1]):
            if count > 0:
                print(f"    {mtype:12s}: {count:>10,} ({count/max(s['total_morphemes'],1)*100:.1f}%)")

        print("\n  【置信度分布】")
        for conf in ['high', 'medium', 'low', 'ambiguous']:
            count = s['morphemes_by_confidence'].get(conf, 0)
            print(f"    {conf:12s}: {count:>10,} ({count/max(s['total_morphemes'],1)*100:.1f}%)")

        print("\n  【判定层级分布】")
        layer_names = {1: '第1层: 词典结构化标注', 2: '第2层: 词源文本关键词',
                       3: '第3层: 词干词性验证', 4: '第4层: 人工表匹配',
                       5: '第5层: 保守兜底(ambiguous)'}
        for layer in [1, 2, 3, 4, 5]:
            count = s['morphemes_by_layer'].get(layer, 0)
            print(f"    {layer_names[layer]:30s}: {count:>10,} ({count/max(s['total_morphemes'],1)*100:.1f}%)")

        print("\n  【规则命中TOP15】")
        for rule_id, count in sorted(s['rule_hits'].items(), key=lambda x: -x[1])[:15]:
            print(f"    {rule_id:10s}: {count:>10,}")

        print(f"\n  坏行（JSON 解析失败）: {s.get('bad_lines', 0):,}")
        print(f"  总耗时: {elapsed:.1f}秒")
        print(f"  处理速度: {lines_processed/max(elapsed,0.001):,.0f} 行/秒")
        print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description='词素标注脚本 - 遍历JSONL给词素打标签')
    parser.add_argument('--input', required=True, help='输入JSONL文件路径')
    parser.add_argument('--output', required=True, help='输出JSONL文件路径')
    parser.add_argument('--source', required=True,
                        choices=['wiktionary', 'etymology_db', 'ahd4', 'ldoce',
                                 'websters_collegiate_11th', 'etymonline', 'generic'],
                        help='数据源名称')
    parser.add_argument('--variant-rules', required=True, help='变体表JSON路径')
    parser.add_argument('--unbreakable-words', default=None,
                        help='不可拆词黑名单JSON路径（防止语义污染）')
    parser.add_argument('--max-lines', type=int, default=0,
                        help='最多处理多少行（0=全部，用于测试）')

    args = parser.parse_args()

    print("=" * 70)
    print("🔧 词素标注脚本")
    print("=" * 70)
    print(f"  输入文件: {args.input}")
    print(f"  输出文件: {args.output}")
    print(f"  数据源:   {args.source}")
    print(f"  变体表:   {args.variant_rules}")
    if args.max_lines > 0:
        print(f"  最大行数: {args.max_lines:,}（测试模式）")
    print("=" * 70)
    print()

    annotator = MorphemeAnnotator(args.variant_rules, args.unbreakable_words)
    annotator.annotate_file(args.input, args.output, args.source, args.max_lines)

    print(f"\n✅ 标注完成，输出文件: {args.output}")


if __name__ == '__main__':
    main()
