#!/usr/bin/env python3
"""
词汇大网络索引构建器 v1.0
从 kaikki.org 提取的关系数据和元数据中，构建三大形态学网络的双向查询索引

输出：
- inflection_index.json：屈折形态学索引（原形 ↔ 屈折形式）
- derivation_index.json：派生形态学索引（原词 ↔ 派生词）
- morphophonology_index.json：形态音位学索引（单词 ↔ 词素）
- semantic_index.json：语义关系索引（同义词、反义词、相关词）
- word_metadata_index.json：单词元数据索引（音标、定义、例句）
- index_meta.json：索引元数据
"""

import json
import argparse
from collections import defaultdict


class VocabularyNetworkIndexBuilder:
    """词汇大网络索引构建器"""

    def __init__(self):
        # 屈折形态学索引
        self.inflection_forward = defaultdict(list)  # 原形 -> 屈折形式列表
        self.inflection_inverse = defaultdict(list)  # 屈折形式 -> 原形列表

        # 派生形态学索引
        self.derivation_forward = defaultdict(list)  # 原词 -> 派生词列表
        self.derivation_inverse = defaultdict(list)  # 派生词 -> 原词列表

        # 形态音位学索引
        self.morpho_forward = defaultdict(list)  # 单词 -> 词素列表
        self.morpho_inverse = defaultdict(list)  # 词素 -> 包含该词素的单词列表

        # 语义关系索引
        self.synonym_index = defaultdict(list)  # 同义词（双向）
        self.antonym_index = defaultdict(list)  # 反义词（双向）
        self.related_index = defaultdict(list)  # 相关词（双向）
        self.hypernym_index = defaultdict(list)  # 上位词（双向）
        self.hyponym_index = defaultdict(list)  # 下位词（双向）
        self.meronym_index = defaultdict(list)  # 部分词（双向）
        self.coordinate_index = defaultdict(list)  # 并列词（双向）

        # 单词元数据索引
        self.word_metadata = {}

        # 统计
        self.stats = defaultdict(int)

    def load_relations(self, relations_file):
        """加载关系数据"""
        print(f"  加载关系数据: {relations_file}")
        count = 0

        with open(relations_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    rel = json.loads(line)
                    self.process_relation(rel)
                    count += 1

                    if count % 100000 == 0:
                        print(f"    已处理 {count:,} 条关系")

                except Exception as e:
                    self.stats['bad_relations'] += 1
                    if self.stats['bad_relations'] <= 5:
                        print(f"    ⚠️  第 {count + 1} 条关系解析失败: {e}")
                    continue

        print(f"    完成，共处理 {count:,} 条关系；坏行 {self.stats['bad_relations']:,} 条")
        return count

    def process_relation(self, rel):
        """处理单条关系"""
        word = rel.get('word', '').lower()
        target = rel.get('target', '').lower()
        rel_type = rel.get('relation_type', '')
        tags = rel.get('tags', [])

        if not word or not target:
            return

        if rel_type == 'inflection':
            # 屈折形态学：原形 -> 屈折形式
            self.inflection_forward[word].append({
                'form': target,
                'tags': tags
            })
            self.inflection_inverse[target].append({
                'lemma': word,
                'tags': tags
            })
            self.stats['inflection'] += 1

        elif rel_type == 'derivation':
            # 派生形态学：原词 -> 派生词
            self.derivation_forward[word].append(target)
            self.derivation_inverse[target].append(word)
            self.stats['derivation'] += 1

        elif rel_type == 'morphophonology':
            # 形态音位学：单词 -> 词素
            morpheme_type = tags[0] if tags else 'unknown'
            self.morpho_forward[word].append({
                'morpheme': target,
                'type': morpheme_type
            })
            self.morpho_inverse[target].append({
                'word': word,
                'type': morpheme_type
            })
            self.stats[f'morpho_{morpheme_type}'] += 1

        elif rel_type == 'synonym':
            # 同义词（双向）
            if target not in self.synonym_index[word]:
                self.synonym_index[word].append(target)
            if word not in self.synonym_index[target]:
                self.synonym_index[target].append(word)
            self.stats['synonym'] += 1

        elif rel_type == 'antonym':
            # 反义词（双向）
            if target not in self.antonym_index[word]:
                self.antonym_index[word].append(target)
            if word not in self.antonym_index[target]:
                self.antonym_index[target].append(word)
            self.stats['antonym'] += 1

        elif rel_type == 'related':
            # 相关词（双向）
            if target not in self.related_index[word]:
                self.related_index[word].append(target)
            if word not in self.related_index[target]:
                self.related_index[target].append(word)
            self.stats['related'] += 1

        elif rel_type == 'hypernym':
            # 上位词（双向）
            if target not in self.hypernym_index[word]:
                self.hypernym_index[word].append(target)
            if word not in self.hyponym_index[target]:
                self.hyponym_index[target].append(word)
            self.stats['hypernym'] += 1

        elif rel_type == 'hyponym':
            # 下位词（双向）
            if target not in self.hyponym_index[word]:
                self.hyponym_index[word].append(target)
            if word not in self.hypernym_index[target]:
                self.hypernym_index[target].append(word)
            self.stats['hyponym'] += 1

        elif rel_type == 'meronym':
            # 部分词（双向）
            if target not in self.meronym_index[word]:
                self.meronym_index[word].append(target)
            if word not in self.meronym_index[target]:
                self.meronym_index[target].append(word)
            self.stats['meronym'] += 1

        elif rel_type == 'coordinate':
            # 并列词（双向）
            if target not in self.coordinate_index[word]:
                self.coordinate_index[word].append(target)
            if word not in self.coordinate_index[target]:
                self.coordinate_index[target].append(word)
            self.stats['coordinate'] += 1

    def load_metadata(self, metadata_file):
        """加载单词元数据（合并多词性）"""
        print(f"  加载元数据: {metadata_file}")
        count = 0

        with open(metadata_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    meta = json.loads(line)
                    word = meta.get('word', '').lower()
                    if not word:
                        continue

                    pos = meta.get('pos', '')
                    pronunciation = meta.get('pronunciation', [])
                    definitions = meta.get('definitions', [])
                    examples = meta.get('examples', [])
                    etymology_text = meta.get('etymology_text', '')

                    if word in self.word_metadata:
                        # 单词已存在，合并多词性信息
                        existing = self.word_metadata[word]

                        # 合并词性列表
                        if pos and pos not in existing['pos_list']:
                            existing['pos_list'].append(pos)

                        # 合并音标
                        for p in pronunciation:
                            if p not in existing['pronunciation']:
                                existing['pronunciation'].append(p)

                        # 合并定义（带上词性标签）
                        for d in definitions:
                            existing['definitions'].append({
                                'pos': pos,
                                'text': d
                            })

                        # 合并例句
                        for e in examples:
                            if e not in existing['examples']:
                                existing['examples'].append(e)

                        # 保留第一个非空的词源
                        if not existing['etymology_text'] and etymology_text:
                            existing['etymology_text'] = etymology_text

                    else:
                        # 新单词
                        self.word_metadata[word] = {
                            'pos_list': [pos] if pos else [],
                            'primary_pos': pos,
                            'pronunciation': list(pronunciation),
                            'definitions': [{'pos': pos, 'text': d} for d in definitions],
                            'examples': list(examples),
                            'etymology_text': etymology_text
                        }

                    count += 1

                    if count % 100000 == 0:
                        print(f"    已加载 {count:,} 个单词元数据（去重后 {len(self.word_metadata):,} 个）")

                except Exception as e:
                    self.stats['bad_metadata'] += 1
                    if self.stats['bad_metadata'] <= 5:
                        print(f"    ⚠️  第 {count + 1} 条元数据解析失败: {e}")
                    continue

        print(f"    完成，共加载 {count:,} 条元数据，去重后 {len(self.word_metadata):,} 个单词；"
              f"坏行 {self.stats['bad_metadata']:,} 条")
        return count

    def deduplicate_indexes(self):
        """去重索引"""
        print("  去重索引...")

        # 屈折形态学去重
        for word in self.inflection_forward:
            seen = set()
            unique = []
            for item in self.inflection_forward[word]:
                key = item['form']
                if key not in seen:
                    seen.add(key)
                    unique.append(item)
            self.inflection_forward[word] = unique

        for word in self.inflection_inverse:
            seen = set()
            unique = []
            for item in self.inflection_inverse[word]:
                key = item['lemma']
                if key not in seen:
                    seen.add(key)
                    unique.append(item)
            self.inflection_inverse[word] = unique

        # 派生形态学去重
        for word in self.derivation_forward:
            self.derivation_forward[word] = list(dict.fromkeys(self.derivation_forward[word]))
        for word in self.derivation_inverse:
            self.derivation_inverse[word] = list(dict.fromkeys(self.derivation_inverse[word]))

        # 形态音位学去重
        for word in self.morpho_forward:
            seen = set()
            unique = []
            for item in self.morpho_forward[word]:
                key = item['morpheme']
                if key not in seen:
                    seen.add(key)
                    unique.append(item)
            self.morpho_forward[word] = unique

        for morpheme in self.morpho_inverse:
            seen = set()
            unique = []
            for item in self.morpho_inverse[morpheme]:
                key = item['word']
                if key not in seen:
                    seen.add(key)
                    unique.append(item)
            self.morpho_inverse[morpheme] = unique

        print("    去重完成")

    def save_indexes(self, output_dir):
        """保存索引"""
        import os
        os.makedirs(output_dir, exist_ok=True)

        print(f"  保存索引到: {output_dir}")

        # 屈折形态学索引
        with open(f'{output_dir}/inflection_index.json', 'w', encoding='utf-8') as f:
            json.dump({
                'forward': dict(self.inflection_forward),
                'inverse': dict(self.inflection_inverse)
            }, f, ensure_ascii=False)
        print(f"    inflection_index.json: {len(self.inflection_forward):,} 原形, {len(self.inflection_inverse):,} 屈折形式")

        # 派生形态学索引
        with open(f'{output_dir}/derivation_index.json', 'w', encoding='utf-8') as f:
            json.dump({
                'forward': dict(self.derivation_forward),
                'inverse': dict(self.derivation_inverse)
            }, f, ensure_ascii=False)
        print(f"    derivation_index.json: {len(self.derivation_forward):,} 原词, {len(self.derivation_inverse):,} 派生词")

        # 形态音位学索引
        with open(f'{output_dir}/morphophonology_index.json', 'w', encoding='utf-8') as f:
            json.dump({
                'forward': dict(self.morpho_forward),
                'inverse': dict(self.morpho_inverse)
            }, f, ensure_ascii=False)
        print(f"    morphophonology_index.json: {len(self.morpho_forward):,} 单词, {len(self.morpho_inverse):,} 词素")

        # 语义关系索引
        with open(f'{output_dir}/semantic_index.json', 'w', encoding='utf-8') as f:
            json.dump({
                'synonym': dict(self.synonym_index),
                'antonym': dict(self.antonym_index),
                'related': dict(self.related_index),
                'hypernym': dict(self.hypernym_index),
                'hyponym': dict(self.hyponym_index),
                'meronym': dict(self.meronym_index),
                'coordinate': dict(self.coordinate_index)
            }, f, ensure_ascii=False)
        print(f"    semantic_index.json: 同义词 {len(self.synonym_index):,}, 反义词 {len(self.antonym_index):,}, 相关词 {len(self.related_index):,}, 上位词 {len(self.hypernym_index):,}, 下位词 {len(self.hyponym_index):,}, 部分词 {len(self.meronym_index):,}, 并列词 {len(self.coordinate_index):,}")

        # 单词元数据索引
        with open(f'{output_dir}/word_metadata_index.json', 'w', encoding='utf-8') as f:
            json.dump(self.word_metadata, f, ensure_ascii=False)
        print(f"    word_metadata_index.json: {len(self.word_metadata):,} 单词")

        # 索引元数据
        meta = {
            'version': 'v1.0',
            'total_relations': sum(self.stats.values()),
            'stats': dict(self.stats),
            'inflection_lemmas': len(self.inflection_forward),
            'inflection_forms': len(self.inflection_inverse),
            'derivation_sources': len(self.derivation_forward),
            'derivation_targets': len(self.derivation_inverse),
            'morpho_words': len(self.morpho_forward),
            'morpho_morphemes': len(self.morpho_inverse),
            'synonym_words': len(self.synonym_index),
            'antonym_words': len(self.antonym_index),
            'related_words': len(self.related_index),
            'hypernym_words': len(self.hypernym_index),
            'hyponym_words': len(self.hyponym_index),
            'meronym_words': len(self.meronym_index),
            'coordinate_words': len(self.coordinate_index),
            'metadata_words': len(self.word_metadata)
        }
        with open(f'{output_dir}/index_meta.json', 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        print(f"    index_meta.json: 索引元数据")

    def build(self, relations_file, metadata_file, output_dir):
        """构建索引"""
        print(f"{'='*70}")
        print(f"🔧 词汇大网络索引构建器 v1.0")
        print(f"{'='*70}")
        print(f"  关系数据: {relations_file}")
        print(f"  元数据:   {metadata_file}")
        print(f"  输出目录: {output_dir}")
        print(f"{'='*70}")
        print()

        import time
        start_time = time.time()

        # 加载数据
        print("── 第一步：加载数据 ──")
        self.load_relations(relations_file)
        print()
        self.load_metadata(metadata_file)
        print()

        # 去重
        print("── 第二步：去重索引 ──")
        self.deduplicate_indexes()
        print()

        # 保存
        print("── 第三步：保存索引 ──")
        self.save_indexes(output_dir)
        print()

        elapsed = time.time() - start_time

        # 统计
        print(f"{'='*70}")
        print(f"📊 索引构建结果")
        print(f"{'='*70}")
        print(f"  总关系数:            {sum(self.stats.values()):,}")
        print(f"  屈折形态学关系:      {self.stats['inflection']:,}")
        print(f"  派生形态学关系:      {self.stats['derivation']:,}")
        print(f"  形态音位学关系:      {self.stats.get('morpho_prefix', 0) + self.stats.get('morpho_suffix', 0) + self.stats.get('morpho_compound', 0) + self.stats.get('morpho_affix', 0):,}")
        print(f"    前缀:              {self.stats.get('morpho_prefix', 0):,}")
        print(f"    后缀:              {self.stats.get('morpho_suffix', 0):,}")
        print(f"    复合词:            {self.stats.get('morpho_compound', 0):,}")
        print(f"    词缀:              {self.stats.get('morpho_affix', 0):,}")
        print(f"  同义词关系:          {self.stats['synonym']:,}")
        print(f"  反义词关系:          {self.stats['antonym']:,}")
        print(f"  相关词关系:          {self.stats['related']:,}")
        print()
        print(f"  单词元数据:          {len(self.word_metadata):,}")
        print()
        print(f"  总耗时:              {elapsed:.1f}秒")
        print(f"{'='*70}")
        print(f"✅ 索引构建完成！输出目录: {output_dir}")
        print(f"{'='*70}")


def main():
    parser = argparse.ArgumentParser(description='词汇大网络索引构建器 v1.0')
    parser.add_argument('--relations', required=True, help='关系数据文件')
    parser.add_argument('--metadata', required=True, help='单词元数据文件')
    parser.add_argument('--output-dir', required=True, help='索引输出目录')
    args = parser.parse_args()

    builder = VocabularyNetworkIndexBuilder()
    builder.build(args.relations, args.metadata, args.output_dir)


if __name__ == '__main__':
    main()
