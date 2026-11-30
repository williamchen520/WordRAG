#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
词素倒排索引构建脚本 (Morpheme Inverted Index Builder)
=========================================================
核心思路：倒排索引（Inverted Index）
  正排：单词 -> 包含哪些词素、遵循哪些规则
  倒排：词素/规则/语义 -> 哪些单词包含它

构建的索引维度：
  1. 词素槽索引 (morpheme_index)：morpheme_id -> 单词列表
     例：(in-, not, Latin, prefix) -> [impossible, inactive, illegal, ...]
  2. 标准形式索引 (standard_form_index)：standard_form -> morpheme_id列表
     例：in- -> [(in-, not, ...), (in-, into, ...), (in-, intensive, ...)]
  3. 规则槽索引 (rule_index)：rule_id -> 单词列表
     例：R01c -> [impossible, imbalance, immature, ...]
  4. 语义槽索引 (meaning_index)：meaning -> morpheme_id列表
     例：not -> [(in-, not, ...), (un-, not, ...), (dis-, not, ...)]
  5. 单词正排索引 (word_forward_index)：word -> 词素标注列表
     例：impossible -> [im-(in-/not/R01c), possible(root)]
  6. 形式快速查找 (form_lookup)：变体形式 -> 标准形式+规则

查询流程（由单词反查槽，由槽扩展单词）：
  用户输入 impossible
    -> 查 word_forward_index: impossible 有哪些词素？
       -> im-(标准形式in-, 语义not, 规则R01c)
       -> possible(词根)
    -> 查 morpheme_index: (in-, not, Latin, prefix) 槽里还有哪些单词？
       -> [inactive, invisible, incorrect, illegal, irregular, ...]
    -> 查 rule_index: R01c 规则槽里还有哪些单词？
       -> [impossible, imbalance, immature, impolite, ...]
    -> 多槽结果合并去重，构建词素网络

用法：
  python3 build_morpheme_index.py \
    --input ./data/sources_annotated/wiktionary.jsonl \
    --output-dir ./data/morpheme_index/ \
    --source wiktionary
"""

import json
import os
import sys
import time
import argparse
from collections import defaultdict
from typing import List, Dict, Any, Set

# 位图索引（可选加速器）
try:
    from bitmap_index import BitmapIndex
except ImportError:
    BitmapIndex = None


class MorphemeIndexBuilder:
    """词素倒排索引构建器"""

    def __init__(self):
        # 1. 词素槽索引：morpheme_id -> 单词集合（V11.135：list 的 `not in` 是 O(n)，
        #    巨型槽会退化成平方；集合去重后输出时再排序）
        self.morpheme_index = defaultdict(set)
        # 2. 标准形式索引：standard_form -> morpheme_id列表
        self.standard_form_index = defaultdict(list)
        # 3. 规则槽索引：rule_id -> 单词集合
        self.rule_index = defaultdict(set)
        # 4. 语义槽索引：meaning -> morpheme_id列表
        self.meaning_index = defaultdict(list)
        # 5. 单词正排索引：word -> 词素标注列表
        self.word_forward_index = {}
        # 6. 形式快速查找：form -> 标准形式信息
        self.form_lookup = {}
        # 7. 规则集版本号收集（防止规则迭代时数据混乱）
        self.rule_versions = set()
        # 8. 位图索引（可选加速器，用于多槽交集查询）
        self.bitmap_index = BitmapIndex() if BitmapIndex else None

        # 统计
        self.stats = {
            'total_words': 0,
            'words_with_annotation': 0,
            'total_morphemes': 0,
            'unique_morpheme_ids': set(),
            'unique_standard_forms': set(),
            'unique_rule_ids': set(),
            'unique_meanings': set(),
            'ambiguous_morphemes': 0,
            'bad_lines': 0,
            'words_per_morpheme_dist': defaultdict(int)
        }

    def process_record(self, record: Dict[str, Any], source: str):
        """处理一条标注后的记录"""
        self.stats['total_words'] += 1

        word = record.get('word', '')
        if not word:
            return

        annotated = record.get('morphemes_annotated', [])
        if not annotated:
            return

        self.stats['words_with_annotation'] += 1

        # 单词正排索引
        self.word_forward_index[word] = {
            'word': word,
            'source': source,
            'morphemes': annotated,
            'morpheme_count': len(annotated)
        }

        # 处理每个词素
        for m in annotated:
            morpheme_id = m.get('morpheme_id', '')
            standard_form = m.get('standard_form', '')
            meaning = m.get('meaning', '')
            rule_id = m.get('rule_id', '')
            is_ambiguous = m.get('is_ambiguous', False)
            rule_version = m.get('rule_version', 'unknown')

            if not morpheme_id:
                continue

            # 收集规则集版本号
            if rule_version and rule_version != 'unknown':
                self.rule_versions.add(rule_version)

            self.stats['total_morphemes'] += 1
            self.stats['unique_morpheme_ids'].add(morpheme_id)
            if standard_form:
                self.stats['unique_standard_forms'].add(standard_form)
            if rule_id:
                self.stats['unique_rule_ids'].add(rule_id)
            if meaning:
                self.stats['unique_meanings'].add(meaning)
            if is_ambiguous:
                self.stats['ambiguous_morphemes'] += 1

            # 1. 词素槽索引
            self.morpheme_index[morpheme_id].add(word)

            # 2. 标准形式索引
            if morpheme_id not in self.standard_form_index[standard_form]:
                self.standard_form_index[standard_form].append(morpheme_id)

            # 3. 规则槽索引
            if rule_id:
                self.rule_index[rule_id].add(word)

            # 3.5 位图索引（可选加速器，同时构建）
            if self.bitmap_index:
                self.bitmap_index.add_to_morpheme_slot(morpheme_id, word)
                if rule_id:
                    self.bitmap_index.add_to_rule_slot(rule_id, word)
                if meaning and meaning != 'unknown':
                    self.bitmap_index.add_to_meaning_slot(meaning, word)
                if standard_form:
                    self.bitmap_index.add_to_standard_form_slot(standard_form, word)

            # 4. 语义槽索引
            if meaning and meaning != 'unknown':
                if morpheme_id not in self.meaning_index[meaning]:
                    self.meaning_index[meaning].append(morpheme_id)

            # 6. 形式快速查找
            form = m.get('form', '')
            if form and form not in self.form_lookup:
                self.form_lookup[form] = {
                    'standard_form': standard_form,
                    'meaning': meaning,
                    'language': m.get('language', ''),
                    'type': m.get('type', ''),
                    'rule_id': rule_id,
                    'rule_group': m.get('rule_group', ''),
                    'morpheme_id': morpheme_id,
                    'display_label': m.get('display_label', '')
                }

    def process_file(self, input_path: str, source: str, max_lines: int = 0):
        """处理整个标注文件"""
        start_time = time.time()
        lines_processed = 0

        with open(input_path, 'r', encoding='utf-8') as f:
            for line in f:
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

                self.process_record(record, source)
                lines_processed += 1

                if max_lines > 0 and lines_processed >= max_lines:
                    break

                if lines_processed % 100000 == 0:
                    elapsed = time.time() - start_time
                    print(f"  已处理 {lines_processed:,} 行, "
                          f"唯一词素ID: {len(self.stats['unique_morpheme_ids']):,}, "
                          f"耗时: {elapsed:.1f}秒")

        # 统计每个词素槽的单词数分布
        for morpheme_id, words in self.morpheme_index.items():
            count = len(words)
            if count <= 5:
                self.stats['words_per_morpheme_dist']['1-5'] += 1
            elif count <= 20:
                self.stats['words_per_morpheme_dist']['6-20'] += 1
            elif count <= 100:
                self.stats['words_per_morpheme_dist']['21-100'] += 1
            elif count <= 500:
                self.stats['words_per_morpheme_dist']['101-500'] += 1
            else:
                self.stats['words_per_morpheme_dist']['500+'] += 1

        elapsed = time.time() - start_time
        self._print_stats(lines_processed, elapsed)

    def save(self, output_dir: str):
        """保存所有索引到文件"""
        os.makedirs(output_dir, exist_ok=True)

        # 元数据
        meta = {
            'version': '1.0',
            'build_time': time.strftime('%Y-%m-%d %H:%M:%S'),
            'total_words': self.stats['total_words'],
            'words_with_annotation': self.stats['words_with_annotation'],
            'total_morphemes': self.stats['total_morphemes'],
            'unique_morpheme_ids': len(self.stats['unique_morpheme_ids']),
            'unique_standard_forms': len(self.stats['unique_standard_forms']),
            'unique_rule_ids': len(self.stats['unique_rule_ids']),
            'unique_meanings': len(self.stats['unique_meanings']),
            'ambiguous_morphemes': self.stats['ambiguous_morphemes'],
            'rule_versions': sorted(list(self.rule_versions)),  # 规则集版本号列表，防止规则迭代时数据混乱
            'index_dimensions': [
                'morpheme_index (词素槽)',
                'standard_form_index (标准形式)',
                'rule_index (规则槽)',
                'meaning_index (语义槽)',
                'word_forward_index (单词正排)',
                'form_lookup (形式快速查找)'
            ],
            'design_principle': '倒排索引：离线一次性归类建索引，在线由单词反查槽、由槽扩展单词'
        }

        # 保存各索引
        self._save_json(meta, os.path.join(output_dir, 'index_meta.json'))
        self._save_json({k: sorted(v) for k, v in self.morpheme_index.items()},
                        os.path.join(output_dir, 'morpheme_index.json'))
        self._save_json(dict(self.standard_form_index), os.path.join(output_dir, 'standard_form_index.json'))
        self._save_json({k: sorted(v) for k, v in self.rule_index.items()},
                        os.path.join(output_dir, 'rule_index.json'))
        self._save_json(dict(self.meaning_index), os.path.join(output_dir, 'meaning_index.json'))
        self._save_json(self.word_forward_index, os.path.join(output_dir, 'word_forward_index.json'))
        self._save_json(self.form_lookup, os.path.join(output_dir, 'form_lookup.json'))

        # 保存位图索引（可选加速器）
        if self.bitmap_index:
            bitmap_dir = os.path.join(output_dir, 'bitmap')
            self.bitmap_index.save(bitmap_dir)
            bm_stats = self.bitmap_index.stats()
            print(f"  [位图索引] 已保存到 {bitmap_dir}/")
            print(f"    总单词数: {bm_stats['total_words']:,}, "
                  f"词素槽: {bm_stats['morpheme_slots']:,}, "
                  f"规则槽: {bm_stats['rule_slots']:,}")

        # 估算文件大小
        total_size = 0
        for fname in os.listdir(output_dir):
            fpath = os.path.join(output_dir, fname)
            if os.path.isfile(fpath):
                total_size += os.path.getsize(fpath)

        print(f"\n💾 索引已保存到: {output_dir}")
        print(f"  总大小: {total_size / 1024 / 1024:.1f} MB")
        for fname in sorted(os.listdir(output_dir)):
            fpath = os.path.join(output_dir, fname)
            if os.path.isfile(fpath):
                size = os.path.getsize(fpath) / 1024 / 1024
                print(f"    {fname:40s} {size:8.2f} MB")

    def _save_json(self, data, path):
        """保存JSON文件"""
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)

    def _print_stats(self, lines_processed: int, elapsed: float):
        """打印统计信息"""
        s = self.stats
        print("\n" + "=" * 70)
        print("📊 词素倒排索引构建结果")
        print("=" * 70)
        print(f"  处理单词数:          {lines_processed:,}")
        print(f"  坏行（JSON 解析失败）: {self.stats.get('bad_lines', 0):,}")
        print(f"  有标注的单词:        {s['words_with_annotation']:,} "
              f"({s['words_with_annotation']/max(s['total_words'],1)*100:.1f}%)")
        print(f"  总词素标注数:        {s['total_morphemes']:,}")
        print(f"  唯一词素ID数:        {len(s['unique_morpheme_ids']):,}")
        print(f"  唯一标准形式数:      {len(s['unique_standard_forms']):,}")
        print(f"  唯一规则ID数:        {len(s['unique_rule_ids']):,}")
        print(f"  唯一语义数:          {len(s['unique_meanings']):,}")
        print(f"  ambiguous词素数:     {s['ambiguous_morphemes']:,}")
        print()

        print("  【词素槽大小分布】（每个词素槽里有多少单词）")
        for bucket in ['1-5', '6-20', '21-100', '101-500', '500+']:
            count = s['words_per_morpheme_dist'].get(bucket, 0)
            print(f"    {bucket:10s} 个单词的槽: {count:>8,} 个")

        print("\n  【最大的10个词素槽】")
        sorted_morphemes = sorted(self.morpheme_index.items(),
                                    key=lambda x: len(x[1]), reverse=True)[:10]
        for morpheme_id, words in sorted_morphemes:
            print(f"    {morpheme_id:50s} {len(words):>8,} 个单词")

        print("\n  【规则槽分布】")
        for rule_id, words in sorted(self.rule_index.items(), key=lambda x: -len(x[1])):
            print(f"    {rule_id:10s}: {len(words):>8,} 个单词")

        print(f"\n  总耗时: {elapsed:.1f}秒")
        print(f"  处理速度: {lines_processed/max(elapsed,0.001):,.0f} 行/秒")
        print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description='词素倒排索引构建脚本')
    parser.add_argument('--input', nargs='+', required=True,
                        help='标注后的JSONL文件路径（支持多个文件，空格分隔）')
    parser.add_argument('--output-dir', required=True, help='索引输出目录')
    parser.add_argument('--source', nargs='+', required=True,
                        help='数据源名称（支持多个，与--input一一对应；只传一个则所有文件共用）')
    parser.add_argument('--max-lines', type=int, default=0,
                        help='最多处理多少行（0=全部，用于测试）')

    args = parser.parse_args()

    # 校验输入文件和数据源数量
    if len(args.source) == 1:
        sources = args.source * len(args.input)
    elif len(args.source) == len(args.input):
        sources = args.source
    else:
        print(f"❌ 错误：--input 有 {len(args.input)} 个文件，但 --source 有 {len(args.source)} 个，数量不匹配")
        print(f"   请确保 --source 数量为 1（所有文件共用）或与 --input 数量相同")
        sys.exit(1)

    print("=" * 70)
    print("🔧 词素倒排索引构建（多数据源合并）")
    print("=" * 70)
    print(f"  输入文件 ({len(args.input)}个):")
    for i, (inp, src) in enumerate(zip(args.input, sources)):
        print(f"    [{i+1}] {inp}  (source: {src})")
    print(f"  输出目录: {args.output_dir}")
    if args.max_lines > 0:
        print(f"  最大行数: {args.max_lines:,}（测试模式，每个文件）")
    print("=" * 70)
    print()

    builder = MorphemeIndexBuilder()
    for inp, src in zip(args.input, sources):
        print(f"\n── 处理数据源: {src} ({inp}) ──")
        builder.process_file(inp, src, args.max_lines)

    builder.save(args.output_dir)

    print(f"\n✅ 倒排索引构建完成！")
    print(f"   查询测试: python3 test_morpheme_index.py --index-dir {args.output_dir} --word impossible")


if __name__ == '__main__':
    main()
