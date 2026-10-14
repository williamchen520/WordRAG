#!/usr/bin/env python3
"""
派生形态学网络索引构建器
从词典的 derived_words / synonyms / antonyms 字段提取关系，建立双向索引

用法：
python3 build_derivation_index.py \
  --input ./data/sources/wiktionary.jsonl ./data/sources/etymology_db.jsonl \
  --source wiktionary etymology_db \
  --output-dir ./data/derivation_index/
"""

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from typing import Dict, List, Any, Set, Tuple


class DerivationIndexBuilder:
    """派生形态学网络索引构建器"""

    def __init__(self):
        # 正向索引：原词 → 关系列表
        self.derivation_forward: Dict[str, List[Dict]] = defaultdict(list)
        self.synonym_forward: Dict[str, List[str]] = defaultdict(list)
        self.antonym_forward: Dict[str, List[str]] = defaultdict(list)

        # 反向索引：派生词 → 原词
        self.derivation_inverted: Dict[str, List[Dict]] = defaultdict(list)
        self.synonym_inverted: Dict[str, List[str]] = defaultdict(list)
        self.antonym_inverted: Dict[str, List[str]] = defaultdict(list)

        # 统计
        self.stats = {
            'total_words': 0,
            'words_with_derivations': 0,
            'words_with_synonyms': 0,
            'words_with_antonyms': 0,
            'total_derivation_relations': 0,
            'total_synonym_relations': 0,
            'total_antonym_relations': 0,
            'unique_derivation_words': set(),
            'unique_synonym_words': set(),
            'unique_antonym_words': set(),
        }

    def _is_valid_word(self, word: str) -> bool:
        """判断是否是有效的单词（过滤短语、习语等）"""
        if not word:
            return False
        # 过滤包含空格的短语/习语
        if ' ' in word:
            return False
        # 过滤包含多个连字符的（可能是短语）
        if word.count('-') > 1:
            return False
        # 过滤纯数字
        if word.isdigit():
            return False
        # 长度限制（太短或太长）
        if len(word) < 2 or len(word) > 50:
            return False
        return True

    def _extract_word_list(self, field_value: Any, filter_phrases: bool = True) -> List[str]:
        """从字段值中提取单词列表，支持 list[str] 和 list[dict] 格式"""
        if not field_value:
            return []

        words = []
        if isinstance(field_value, list):
            for item in field_value:
                if isinstance(item, str):
                    word = item.strip()
                    if word and (not filter_phrases or self._is_valid_word(word)):
                        words.append(word)
                elif isinstance(item, dict):
                    # 支持 {"word": "xxx"} 或 {"term": "xxx"} 格式
                    word = item.get('word', item.get('term', item.get('morpheme', ''))).strip()
                    if word and (not filter_phrases or self._is_valid_word(word)):
                        words.append(word)
        elif isinstance(field_value, str):
            # 可能是逗号分隔的字符串
            for word in field_value.split(','):
                word = word.strip()
                if word and (not filter_phrases or self._is_valid_word(word)):
                    words.append(word)

        return words

    def process_record(self, record: Dict[str, Any], source: str):
        """处理一条记录，提取派生关系、同义词、反义词"""
        word = record.get('word', '').strip().lower()
        if not word:
            return

        self.stats['total_words'] += 1

        # 1. 提取派生词
        derived_words = self._extract_word_list(record.get('derived_words'))
        if derived_words:
            self.stats['words_with_derivations'] += 1
            for dw in derived_words:
                dw_lower = dw.lower()
                if dw_lower == word:
                    continue  # 跳过自己

                relation = {
                    'word': dw_lower,
                    'source': source,
                    'relation_type': 'derivative'
                }

                # 正向索引
                self.derivation_forward[word].append(relation)
                # 反向索引
                self.derivation_inverted[dw_lower].append({
                    'root': word,
                    'source': source,
                    'relation_type': 'derivative'
                })

                self.stats['total_derivation_relations'] += 1
                self.stats['unique_derivation_words'].add(word)
                self.stats['unique_derivation_words'].add(dw_lower)

        # 2. 提取同义词
        synonyms = self._extract_word_list(record.get('synonyms'))
        if synonyms:
            self.stats['words_with_synonyms'] += 1
            for syn in synonyms:
                syn_lower = syn.lower()
                if syn_lower == word:
                    continue

                # 正向索引
                if syn_lower not in self.synonym_forward[word]:
                    self.synonym_forward[word].append(syn_lower)
                # 反向索引
                if word not in self.synonym_inverted[syn_lower]:
                    self.synonym_inverted[syn_lower].append(word)

                self.stats['total_synonym_relations'] += 1
                self.stats['unique_synonym_words'].add(word)
                self.stats['unique_synonym_words'].add(syn_lower)

        # 3. 提取反义词
        antonyms = self._extract_word_list(record.get('antonyms'))
        if antonyms:
            self.stats['words_with_antonyms'] += 1
            for ant in antonyms:
                ant_lower = ant.lower()
                if ant_lower == word:
                    continue

                # 正向索引
                if ant_lower not in self.antonym_forward[word]:
                    self.antonym_forward[word].append(ant_lower)
                # 反向索引
                if word not in self.antonym_inverted[ant_lower]:
                    self.antonym_inverted[ant_lower].append(word)

                self.stats['total_antonym_relations'] += 1
                self.stats['unique_antonym_words'].add(word)
                self.stats['unique_antonym_words'].add(ant_lower)

    def process_file(self, input_path: str, source: str):
        """处理一个文件"""
        print(f"\n── 处理数据源: {source} ({input_path}) ──")

        start_time = time.time()
        count = 0

        with open(input_path, 'r', encoding='utf-8') as f:
            for line in f:
                count += 1
                if count % 100000 == 0:
                    elapsed = time.time() - start_time
                    speed = count / elapsed if elapsed > 0 else 0
                    print(f"  已处理 {count:,} 行, 速度: {speed:,.0f} 行/秒, 耗时: {elapsed:.1f}秒")

                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue

                self.process_record(record, source)

        elapsed = time.time() - start_time
        print(f"  完成: {count:,} 行, 耗时: {elapsed:.1f}秒")

    def _deduplicate_relations(self):
        """去重关系列表"""
        # 派生关系去重
        for word in self.derivation_forward:
            seen = set()
            unique = []
            for rel in self.derivation_forward[word]:
                key = rel['word']
                if key not in seen:
                    seen.add(key)
                    unique.append(rel)
            self.derivation_forward[word] = unique

        for word in self.derivation_inverted:
            seen = set()
            unique = []
            for rel in self.derivation_inverted[word]:
                key = rel['root']
                if key not in seen:
                    seen.add(key)
                    unique.append(rel)
            self.derivation_inverted[word] = unique

    def save_index(self, output_dir: str):
        """保存索引到文件"""
        print(f"\n{'='*70}")
        print(f"💾 保存派生形态学网络索引到: {output_dir}")
        print(f"{'='*70}")

        os.makedirs(output_dir, exist_ok=True)

        # 去重
        self._deduplicate_relations()

        # 转换 set 为 list 以便 JSON 序列化
        stats_serializable = {
            k: (list(v) if isinstance(v, set) else v)
            for k, v in self.stats.items()
        }

        # 保存正向索引
        files = {
            'derivation_forward.json': dict(self.derivation_forward),
            'derivation_inverted.json': dict(self.derivation_inverted),
            'synonym_forward.json': dict(self.synonym_forward),
            'synonym_inverted.json': dict(self.synonym_inverted),
            'antonym_forward.json': dict(self.antonym_forward),
            'antonym_inverted.json': dict(self.antonym_inverted),
            'index_meta.json': stats_serializable,
        }

        total_size = 0
        for filename, data in files.items():
            filepath = os.path.join(output_dir, filename)
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
            size = os.path.getsize(filepath) / (1024 * 1024)
            total_size += size
            print(f"  {filename:<40} {size:>8.2f} MB")

        print(f"\n  总大小: {total_size:.2f} MB")

        # 输出统计
        print(f"\n{'='*70}")
        print(f"📊 派生形态学网络索引统计")
        print(f"{'='*70}")
        print(f"  总单词数:              {self.stats['total_words']:,}")
        print(f"  有派生词的单词:        {self.stats['words_with_derivations']:,} ({self.stats['words_with_derivations']/self.stats['total_words']*100:.1f}%)")
        print(f"  有同义词的单词:        {self.stats['words_with_synonyms']:,} ({self.stats['words_with_synonyms']/self.stats['total_words']*100:.1f}%)")
        print(f"  有反义词的单词:        {self.stats['words_with_antonyms']:,} ({self.stats['words_with_antonyms']/self.stats['total_words']*100:.1f}%)")
        print(f"  总派生关系数:          {self.stats['total_derivation_relations']:,}")
        print(f"  总同义关系数:          {self.stats['total_synonym_relations']:,}")
        print(f"  总反义关系数:          {self.stats['total_antonym_relations']:,}")
        print(f"  派生网络唯一单词数:    {len(self.stats['unique_derivation_words']):,}")
        print(f"  同义网络唯一单词数:    {len(self.stats['unique_synonym_words']):,}")
        print(f"  反义网络唯一单词数:    {len(self.stats['unique_antonym_words']):,}")

        # 最大的派生家族
        print(f"\n  【最大的10个派生家族】")
        top_families = sorted(
            self.derivation_forward.items(),
            key=lambda x: len(x[1]),
            reverse=True
        )[:10]
        for word, relations in top_families:
            print(f"    {word:<20} {len(relations):>5} 个派生词")

        print(f"\n✅ 派生形态学网络索引构建完成！")
        print(f"   查询测试: python3 morpheme/test_derivation_index.py --index-dir {output_dir} --word happy")


def main():
    parser = argparse.ArgumentParser(description='派生形态学网络索引构建器')
    parser.add_argument('--input', nargs='+', required=True, help='输入 JSONL 文件路径列表')
    parser.add_argument('--source', nargs='+', required=True, help='数据源名称列表（与输入文件一一对应）')
    parser.add_argument('--output-dir', required=True, help='输出索引目录')
    args = parser.parse_args()

    if len(args.input) != len(args.source):
        print("❌ 错误：--input 和 --source 的数量必须一致")
        sys.exit(1)

    print(f"{'='*70}")
    print(f"🔧 派生形态学网络索引构建器")
    print(f"{'='*70}")
    print(f"  输入文件 ({len(args.input)}个):")
    for i, (inp, src) in enumerate(zip(args.input, args.source), 1):
        print(f"    [{i}] {inp}  (source: {src})")
    print(f"  输出目录: {args.output_dir}")
    print(f"{'='*70}")

    builder = DerivationIndexBuilder()

    for inp, src in zip(args.input, args.source):
        builder.process_file(inp, src)

    builder.save_index(args.output_dir)


if __name__ == '__main__':
    main()
