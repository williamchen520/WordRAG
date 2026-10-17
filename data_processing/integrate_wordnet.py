#!/usr/bin/env python3
"""
WordNet 数据整合脚本
从 WordNet 提取语义关系，与 kaikki.org 关系合并去重，输出合并后的关系文件。

用法:
  python3 morpheme/integrate_wordnet.py \
    --wordnet ./data/sources/wordnet.jsonl \
    --kaikki-relations ./data/kaikki_relations_v1.3.jsonl \
    --output ./data/merged_relations_v1.4.jsonl
"""

import argparse
import json
import os
import sys
from collections import defaultdict

# 「字段 → relation_type」只有一份权威定义，别在这里再抄一遍
# （V11.32 之前这里手抄的 6 项漏了 11 个字段）。导入失败必须响亮报错。
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from wordnet_fields import FIELD_TO_RELATION_TYPE as WORDNET_FIELD_MAPPING  # noqa: E402


def extract_wordnet_relations(wordnet_file):
    """从 WordNet 提取所有关系"""
    print(f"  从 WordNet 提取关系: {wordnet_file}")
    
    relations = []
    stats = defaultdict(int)
    
    # WordNet 关系字段映射 —— 唯一权威在 data_processing/wordnet_fields.py
    field_mapping = WORDNET_FIELD_MAPPING
    
    with open(wordnet_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                r = json.loads(line)
                word = r.get('word', '').lower().strip()
                if not word:
                    continue
                
                for field, rel_type in field_mapping.items():
                    targets = r.get(field, [])
                    if not targets:
                        continue
                    
                    for target in targets:
                        if isinstance(target, str):
                            target_word = target.lower().strip()
                        elif isinstance(target, dict):
                            target_word = target.get('word', '').lower().strip()
                        else:
                            continue
                        
                        if not target_word or target_word == word:
                            continue
                        
                        relations.append({
                            'word': word,
                            'target': target_word,
                            'relation_type': rel_type,
                            'tags': [],
                            'source': 'wordnet',
                        })
                        stats[rel_type] += 1
                
                if line_num % 20000 == 0:
                    print(f"    已处理 {line_num:,} 条，提取 {len(relations):,} 个关系")
                    
            except Exception as e:
                if line_num <= 5:
                    print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                continue
    
    print(f"    完成，共提取 {len(relations):,} 个关系")
    for rel_type, count in sorted(stats.items()):
        print(f"      {rel_type}: {count:,}")
    
    return relations


def merge_and_deduplicate(kaikki_relations_file, wordnet_relations, output_file):
    """合并 kaikki 和 WordNet 关系，去重后输出"""
    print(f"\n  合并关系并去重...")
    
    # 用集合去重：(word, target, relation_type) 作为唯一键
    seen = set()
    merged = []
    stats = defaultdict(int)
    duplicate_count = 0
    
    # 先读取 kaikki 的关系
    print(f"    读取 kaikki 关系: {kaikki_relations_file}")
    kaikki_count = 0
    with open(kaikki_relations_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                r = json.loads(line)
                word = r.get('word', '').lower().strip()
                target = r.get('target', '').lower().strip()
                rel_type = r.get('relation_type', '')
                
                if not word or not target or not rel_type:
                    continue
                
                key = (word, target, rel_type)
                if key not in seen:
                    seen.add(key)
                    # 确保有 source 字段
                    if 'source' not in r:
                        r['source'] = 'kaikki'
                    merged.append(r)
                    stats[rel_type] += 1
                else:
                    duplicate_count += 1
                
                kaikki_count += 1
                if kaikki_count % 200000 == 0:
                    print(f"      已读取 {kaikki_count:,} 条")
                    
            except Exception as e:
                continue
    
    print(f"    kaikki 关系: {kaikki_count:,} 条，去重后 {len(merged):,} 条")
    
    # 再加入 WordNet 的关系
    print(f"    加入 WordNet 关系: {len(wordnet_relations):,} 条")
    wordnet_new = 0
    for r in wordnet_relations:
        key = (r['word'], r['target'], r['relation_type'])
        if key not in seen:
            seen.add(key)
            merged.append(r)
            stats[r['relation_type']] += 1
            wordnet_new += 1
        else:
            duplicate_count += 1
    
    print(f"    WordNet 新增关系: {wordnet_new:,} 条（重复 {len(wordnet_relations) - wordnet_new:,} 条）")
    print(f"    总重复数: {duplicate_count:,}")
    
    # 输出合并后的关系
    print(f"\n  输出合并后的关系: {output_file}")
    with open(output_file, 'w', encoding='utf-8') as f:
        for r in merged:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    
    print(f"    完成，共 {len(merged):,} 条关系")
    print(f"\n  📊 合并后关系统计:")
    for rel_type, count in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"    {rel_type:20s}: {count:,}")
    
    return merged


def main():
    parser = argparse.ArgumentParser(description='WordNet 数据整合脚本')
    parser.add_argument('--wordnet', required=True, help='WordNet 数据文件 (jsonl)')
    parser.add_argument('--kaikki-relations', required=True, help='kaikki.org 关系文件 (jsonl)')
    parser.add_argument('--output', required=True, help='输出合并后的关系文件 (jsonl)')
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("🔗 WordNet 数据整合器")
    print("=" * 70)
    print(f"  WordNet 数据: {args.wordnet}")
    print(f"  kaikki 关系: {args.kaikki_relations}")
    print(f"  输出文件: {args.output}")
    print("=" * 70)
    
    # 第一步：从 WordNet 提取关系
    wordnet_relations = extract_wordnet_relations(args.wordnet)
    
    # 第二步：合并去重
    merged = merge_and_deduplicate(args.kaikki_relations, wordnet_relations, args.output)
    
    print("\n" + "=" * 70)
    print("✅ WordNet 整合完成！")
    print(f"   合并后关系总数: {len(merged):,}")
    print(f"   输出文件: {args.output}")
    print("=" * 70)


if __name__ == '__main__':
    main()
