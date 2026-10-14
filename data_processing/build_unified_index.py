#!/usr/bin/env python3
"""
统一索引构建器（分层联合检索架构 - 索引层）

从各个数据源提取关系，生成统一索引（只存引用，不存完整数据），
构建正向索引、倒排索引、位图索引。

核心原则：
- 数据层保持独立，不做任何修改
- 索引层只存引用（word, target, relation_type, sources[]）
- 同一个关系在多个数据源都有，合并到 sources 数组里
- 查询时根据引用去原始数据取完整信息

用法:
  python3 morpheme/build_unified_index.py \
    --kaikki ./data/sources/kaikki.org-dictionary-English.jsonl \
    --wordnet ./data/sources/wordnet.jsonl \
    --etymology-db ./data/sources/etymology_db.jsonl \
    --output-dir ./data/unified_index/
"""

import argparse
import json
import os
import sys
from collections import defaultdict


class UnifiedIndexBuilder:
    """统一索引构建器"""
    
    def __init__(self):
        # 统一索引：key = (word, target, relation_type), value = {sources: []}
        self.relations = {}
        self.stats = defaultdict(int)
    
    def _add_relation(self, word, target, relation_type, source, ref):
        """添加一个关系到统一索引"""
        word = word.lower().strip()
        target = target.lower().strip()
        
        if not word or not target or word == target:
            return
        
        key = (word, target, relation_type)
        
        if key not in self.relations:
            self.relations[key] = {
                'word': word,
                'target': target,
                'relation_type': relation_type,
                'sources': []
            }
        
        # 检查这个来源是否已经存在
        source_exists = False
        for s in self.relations[key]['sources']:
            if s['source'] == source:
                source_exists = True
                break
        
        if not source_exists:
            self.relations[key]['sources'].append({
                'source': source,
                'ref': ref
            })
        
        self.stats[relation_type] += 1
    
    def extract_from_kaikki(self, filepath):
        """从 kaikki.org 提取关系"""
        print(f"  从 kaikki.org 提取关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    # 1. 屈折形态学（forms 字段）
                    forms = r.get('forms', [])
                    for form in forms:
                        if isinstance(form, dict):
                            form_word = form.get('form', '').lower().strip()
                            tags = form.get('tags', [])
                            if form_word and form_word != word:
                                self._add_relation(
                                    word, form_word, 'inflection', 'kaikki',
                                    {'line_num': line_num, 'tags': tags}
                                )
                    
                    # 2. 派生形态学（derived 字段）
                    derived = r.get('derived', [])
                    for d in derived:
                        if isinstance(d, dict):
                            derived_word = d.get('word', '').lower().strip()
                        elif isinstance(d, str):
                            derived_word = d.lower().strip()
                        else:
                            continue
                        if derived_word and derived_word != word:
                            self._add_relation(
                                word, derived_word, 'derivation', 'kaikki',
                                {'line_num': line_num}
                            )
                    
                    # 3. 形态音位学（etymology_templates 字段，提取词素）
                    etymology_templates = r.get('etymology_templates', [])
                    for t in etymology_templates:
                        if isinstance(t, dict):
                            args = t.get('args', {})
                            # 提取词素（通常在 args 里）
                            for arg_key, arg_val in args.items():
                                if isinstance(arg_val, str) and arg_val and len(arg_val) < 50:
                                    # 简单的词素提取逻辑（前缀、后缀、词根）
                                    if arg_val.startswith('*') or '-' in arg_val or arg_val.endswith('-'):
                                        self._add_relation(
                                            word, arg_val.lower().strip(), 'morphophonology', 'kaikki',
                                            {'line_num': line_num, 'template': t.get('name', '')}
                                        )
                    
                    # 4. 语义关系
                    semantic_fields = {
                        'synonyms': 'synonym',
                        'antonyms': 'antonym',
                        'hypernyms': 'hypernym',
                        'hyponyms': 'hyponym',
                        'meronyms': 'meronym',
                        'coordinate_terms': 'coordinate',
                        'related': 'related',
                    }
                    
                    for field, rel_type in semantic_fields.items():
                        items = r.get(field, [])
                        for item in items:
                            if isinstance(item, dict):
                                target_word = item.get('word', '').lower().strip()
                            elif isinstance(item, str):
                                target_word = item.lower().strip()
                            else:
                                continue
                            if target_word and target_word != word:
                                self._add_relation(
                                    word, target_word, rel_type, 'kaikki',
                                    {'line_num': line_num}
                                )
                    
                    count += 1
                    if count % 100000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def extract_from_wordnet(self, filepath):
        """从 WordNet 提取关系"""
        print(f"\n  从 WordNet 提取关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    # WordNet 关系字段映射
                    field_mapping = {
                        'synonyms': 'synonym',
                        'antonyms': 'antonym',
                        'hypernyms': 'hypernym',
                        'hyponyms': 'hyponym',
                        'derived_words': 'derivation',
                        'related_words': 'related',
                    }
                    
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
                            
                            if target_word and target_word != word:
                                self._add_relation(
                                    word, target_word, rel_type, 'wordnet',
                                    {'line_num': line_num, 'pos': r.get('pos', '')}
                                )
                    
                    count += 1
                    if count % 20000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def extract_from_etymology_db(self, filepath):
        """从 Etymology DB 提取关系"""
        print(f"\n  从 Etymology DB 提取关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    # 1. 词素关系（morphemes 字段）
                    morphemes = r.get('morphemes', [])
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
                        
                        if morpheme_form and morpheme_form != word:
                            self._add_relation(
                                word, morpheme_form, 'morphophonology', 'etymology_db',
                                {
                                    'line_num': line_num,
                                    'morpheme_type': morpheme_type,
                                    'source_language': source_language
                                }
                            )
                    
                    count += 1
                    if count % 50000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def build_indexes(self, output_dir):
        """构建正向索引、倒排索引、位图索引"""
        print(f"\n  构建索引...")
        
        os.makedirs(output_dir, exist_ok=True)
        
        # 1. 统一关系索引（完整的关系列表）
        print(f"    保存统一关系索引...")
        relations_list = list(self.relations.values())
        with open(os.path.join(output_dir, 'unified_relations.jsonl'), 'w', encoding='utf-8') as f:
            for r in relations_list:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
        
        # 2. 正向索引：word -> [relations]
        print(f"    构建正向索引...")
        forward_index = defaultdict(list)
        for r in relations_list:
            forward_index[r['word']].append(r)
        
        with open(os.path.join(output_dir, 'forward_index.json'), 'w', encoding='utf-8') as f:
            json.dump(forward_index, f, ensure_ascii=False)
        
        # 3. 倒排索引：target -> [relations]
        print(f"    构建倒排索引...")
        inverted_index = defaultdict(list)
        for r in relations_list:
            inverted_index[r['target']].append(r)
        
        with open(os.path.join(output_dir, 'inverted_index.json'), 'w', encoding='utf-8') as f:
            json.dump(inverted_index, f, ensure_ascii=False)
        
        # 4. 位图索引：relation_type -> {word: set of targets}
        print(f"    构建位图索引...")
        bitmap_index = defaultdict(lambda: defaultdict(set))
        for r in relations_list:
            bitmap_index[r['relation_type']][r['word']].add(r['target'])
        
        # 转换为可序列化的格式
        bitmap_serializable = {}
        for rel_type, word_map in bitmap_index.items():
            bitmap_serializable[rel_type] = {
                word: list(targets) for word, targets in word_map.items()
            }
        
        with open(os.path.join(output_dir, 'bitmap_index.json'), 'w', encoding='utf-8') as f:
            json.dump(bitmap_serializable, f, ensure_ascii=False)
        
        # 5. 索引元数据
        print(f"    保存索引元数据...")
        meta = {
            'total_relations': len(relations_list),
            'total_words': len(forward_index),
            'total_targets': len(inverted_index),
            'relation_types': dict(self.stats),
            'sources': ['kaikki', 'wordnet', 'etymology_db'],
            'index_version': '1.0',
            'architecture': 'layered_unified_retrieval'
        }
        
        with open(os.path.join(output_dir, 'index_meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        
        print(f"    完成！")
        print(f"\n  📊 索引统计:")
        print(f"    总关系数: {len(relations_list):,}")
        print(f"    总单词数: {len(forward_index):,}")
        print(f"    总目标词数: {len(inverted_index):,}")
        print(f"    关系类型分布:")
        for rel_type, count in sorted(self.stats.items(), key=lambda x: -x[1]):
            print(f"      {rel_type:20s}: {count:,}")


def main():
    parser = argparse.ArgumentParser(description='统一索引构建器（分层联合检索架构）')
    parser.add_argument('--kaikki', required=True, help='kaikki.org 数据文件 (jsonl)')
    parser.add_argument('--wordnet', required=True, help='WordNet 数据文件 (jsonl)')
    parser.add_argument('--etymology-db', required=True, help='Etymology DB 数据文件 (jsonl)')
    parser.add_argument('--output-dir', required=True, help='索引输出目录')
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("🔗 统一索引构建器（分层联合检索架构）")
    print("=" * 70)
    print(f"  数据源:")
    print(f"    kaikki: {args.kaikki}")
    print(f"    wordnet: {args.wordnet}")
    print(f"    etymology_db: {args.etymology_db}")
    print(f"  输出目录: {args.output_dir}")
    print("=" * 70)
    print()
    print("  架构说明:")
    print("    - 数据层：各个数据源保持独立，不做任何修改")
    print("    - 索引层：统一索引，只存引用，不存完整数据")
    print("    - 查询层：根据索引，从各个数据源取完整数据")
    print("    - 展示层：合并展示，去重，标注来源")
    print("=" * 70)
    
    builder = UnifiedIndexBuilder()
    
    # 从各个数据源提取关系
    builder.extract_from_kaikki(args.kaikki)
    builder.extract_from_wordnet(args.wordnet)
    builder.extract_from_etymology_db(args.etymology_db)
    
    # 构建索引
    builder.build_indexes(args.output_dir)
    
    print("\n" + "=" * 70)
    print("✅ 统一索引构建完成！")
    print(f"   输出目录: {args.output_dir}")
    print(f"   索引文件:")
    print(f"     - unified_relations.jsonl  (统一关系索引)")
    print(f"     - forward_index.json        (正向索引)")
    print(f"     - inverted_index.json       (倒排索引)")
    print(f"     - bitmap_index.json         (位图索引)")
    print(f"     - index_meta.json           (索引元数据)")
    print("=" * 70)


if __name__ == '__main__':
    main()
