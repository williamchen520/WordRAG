#!/usr/bin/env python3
"""
Etymology DB 数据整合脚本
从 Etymology DB 提取词素关系和词源补充信息，与现有数据合并去重。

用法:
  python3 morpheme/integrate_etymology_db.py \
    --etymology-db ./data/sources/etymology_db.jsonl \
    --existing-relations ./data/merged_relations_v1.4.jsonl \
    --relations-output ./data/merged_relations_v1.5.jsonl \
    --etymology-output ./data/etymology_supplement.jsonl
"""

import argparse
import json
import sys
from collections import defaultdict


def extract_morpheme_relations(etymology_db_file):
    """从 Etymology DB 提取词素关系"""
    print(f"  从 Etymology DB 提取词素关系: {etymology_db_file}")
    
    relations = []
    stats = defaultdict(int)
    
    with open(etymology_db_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                r = json.loads(line)
                word = r.get('word', '').lower().strip()
                if not word:
                    continue
                
                morphemes = r.get('morphemes', [])
                if not morphemes:
                    continue
                
                for m in morphemes:
                    if isinstance(m, dict):
                        morpheme_form = m.get('form', '').lower().strip()
                        morpheme_type = m.get('type', 'root')
                        source_language = m.get('source_language', '')
                    elif isinstance(m, str):
                        morpheme_form = m.lower().strip()
                        morpheme_type = 'root'
                        source_language = ''
                    else:
                        continue
                    
                    if not morpheme_form or morpheme_form == word:
                        continue
                    
                    relations.append({
                        'word': word,
                        'target': morpheme_form,
                        'relation_type': 'morphophonology',
                        'tags': [morpheme_type],
                        'source': 'etymology_db',
                        'source_language': source_language,
                    })
                    stats[morpheme_type] += 1
                
                if line_num % 50000 == 0:
                    print(f"    已处理 {line_num:,} 条，提取 {len(relations):,} 个词素关系")
                    
            except Exception as e:
                if line_num <= 5:
                    print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                continue
    
    print(f"    完成，共提取 {len(relations):,} 个词素关系")
    for mtype, count in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"      {mtype}: {count:,}")
    
    return relations


def extract_etymology_supplement(etymology_db_file):
    """从 Etymology DB 提取词源补充信息"""
    print(f"\n  从 Etymology DB 提取词源补充信息...")
    
    supplements = []
    has_chain = 0
    has_pie = 0
    has_language_chain = 0
    
    with open(etymology_db_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                r = json.loads(line)
                word = r.get('word', '').lower().strip()
                if not word:
                    continue
                
                etym = r.get('etymology', {})
                if not etym or not etym.get('has_etymology'):
                    continue
                
                supplement = {
                    'word': word,
                    'etymology_text': etym.get('etymology_text', ''),
                    'etymology_type': etym.get('etymology_type', ''),
                    'origin_language': etym.get('origin_language', ''),
                    'origin_forms': etym.get('origin_forms', []),
                    'language_chain': etym.get('language_chain', []),
                    'pie_root': etym.get('pie_root', ''),
                    'pie_roots': etym.get('pie_roots', []),
                    'etymology_chain': etym.get('etymology_chain', []),
                    'etymology_relations': etym.get('etymology_relations', []),
                    'source': 'etymology_db',
                }
                
                if supplement['etymology_chain']:
                    has_chain += 1
                if supplement['pie_roots']:
                    has_pie += 1
                if supplement['language_chain']:
                    has_language_chain += 1
                
                supplements.append(supplement)
                
                if line_num % 50000 == 0:
                    print(f"    已处理 {line_num:,} 条，提取 {len(supplements):,} 个词源补充")
                    
            except Exception as e:
                if line_num <= 5:
                    print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                continue
    
    print(f"    完成，共提取 {len(supplements):,} 个词源补充")
    print(f"      有词源链: {has_chain:,}")
    print(f"      有 PIE 词根: {has_pie:,}")
    print(f"      有语言链: {has_language_chain:,}")
    
    return supplements


def merge_and_deduplicate(existing_relations_file, new_relations, output_file):
    """合并现有关系和新词素关系，去重后输出"""
    print(f"\n  合并关系并去重...")
    
    seen = set()
    merged = []
    stats = defaultdict(int)
    duplicate_count = 0
    
    # 先读取现有关系
    print(f"    读取现有关系: {existing_relations_file}")
    existing_count = 0
    with open(existing_relations_file, 'r', encoding='utf-8') as f:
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
                    if 'source' not in r:
                        r['source'] = 'kaikki'
                    merged.append(r)
                    stats[rel_type] += 1
                else:
                    duplicate_count += 1
                
                existing_count += 1
                if existing_count % 200000 == 0:
                    print(f"      已读取 {existing_count:,} 条")
                    
            except Exception as e:
                continue
    
    print(f"    现有关系: {existing_count:,} 条，去重后 {len(merged):,} 条")
    
    # 再加入新词素关系
    print(f"    加入新词素关系: {len(new_relations):,} 条")
    new_count = 0
    for r in new_relations:
        key = (r['word'], r['target'], r['relation_type'])
        if key not in seen:
            seen.add(key)
            merged.append(r)
            stats[r['relation_type']] += 1
            new_count += 1
        else:
            duplicate_count += 1
    
    print(f"    新增词素关系: {new_count:,} 条（重复 {len(new_relations) - new_count:,} 条）")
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


def save_etymology_supplement(supplements, output_file):
    """保存词源补充信息"""
    print(f"\n  保存词源补充信息: {output_file}")
    with open(output_file, 'w', encoding='utf-8') as f:
        for s in supplements:
            f.write(json.dumps(s, ensure_ascii=False) + '\n')
    print(f"    完成，共 {len(supplements):,} 条词源补充")


def main():
    parser = argparse.ArgumentParser(description='Etymology DB 数据整合脚本')
    parser.add_argument('--etymology-db', required=True, help='Etymology DB 数据文件 (jsonl)')
    parser.add_argument('--existing-relations', required=True, help='现有关系文件 (jsonl)')
    parser.add_argument('--relations-output', required=True, help='合并后关系输出文件 (jsonl)')
    parser.add_argument('--etymology-output', required=True, help='词源补充信息输出文件 (jsonl)')
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("🔬 Etymology DB 数据整合器")
    print("=" * 70)
    print(f"  Etymology DB: {args.etymology_db}")
    print(f"  现有关系: {args.existing_relations}")
    print(f"  关系输出: {args.relations_output}")
    print(f"  词源输出: {args.etymology_output}")
    print("=" * 70)
    
    # 第一步：提取词素关系
    morpheme_relations = extract_morpheme_relations(args.etymology_db)
    
    # 第二步：提取词源补充信息
    etymology_supplements = extract_etymology_supplement(args.etymology_db)
    
    # 第三步：合并关系并去重
    merged = merge_and_deduplicate(args.existing_relations, morpheme_relations, args.relations_output)
    
    # 第四步：保存词源补充信息
    save_etymology_supplement(etymology_supplements, args.etymology_output)
    
    print("\n" + "=" * 70)
    print("✅ Etymology DB 整合完成！")
    print(f"   合并后关系总数: {len(merged):,}")
    print(f"   词源补充信息: {len(etymology_supplements):,}")
    print(f"   关系文件: {args.relations_output}")
    print(f"   词源文件: {args.etymology_output}")
    print("=" * 70)


if __name__ == '__main__':
    main()
