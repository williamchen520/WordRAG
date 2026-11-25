#!/usr/bin/env python3
"""
kaikki.org 英语词典数据提取器 v1.1
从 Wiktextract 格式的 JSONL 数据中提取：
1. 三大形态学网络 + 语义关系（关系数据）
2. 单词元数据（音标、定义、例句、词源）

输出两个文件：
- relations.jsonl：关系数据（用于构建索引）
- word_metadata.jsonl：单词元数据（用于展示单词详情）
"""

import json
import argparse
import re
from collections import defaultdict


class KaikkiDataExtractor:
    """kaikki.org 数据提取器"""

    def __init__(self):
        self.stats = defaultdict(int)
        self.relations = []
        self.word_metadata = []

    def is_valid_word(self, word):
        """判断是否是有效的单词（过滤短语、特殊字符等）"""
        if not word or not isinstance(word, str):
            return False
        if ' ' in word:
            return False
        if word.count('-') > 1:
            return False
        if word.startswith('-') or word.endswith('-'):
            return False
        if re.search(r'[^\w\-\']', word):
            return False
        if word.isdigit():
            return False
        return True

    def extract_word_metadata(self, record):
        """提取单词元数据（音标、定义、例句、词源）"""
        word = record.get('word', '')
        pos = record.get('pos', '')

        if not word:
            return

        # 提取音标（IPA）
        pronunciations = []
        sounds = record.get('sounds', [])
        for sound in sounds:
            if isinstance(sound, dict):
                ipa = sound.get('ipa', '')
                if ipa:
                    # 过滤掉音频文件，只保留 IPA 音标
                    if not ipa.endswith('.mp3') and not ipa.endswith('.ogg'):
                        pronunciations.append(ipa)

        # 去重
        pronunciations = list(dict.fromkeys(pronunciations))

        # 提取定义和例句
        definitions = []
        examples = []
        senses = record.get('senses', [])

        for sense in senses:
            if not isinstance(sense, dict):
                continue

            # 提取定义
            glosses = sense.get('glosses', [])
            for gloss in glosses:
                if gloss and isinstance(gloss, str):
                    definitions.append(gloss)

            # 提取例句
            sense_examples = sense.get('examples', [])
            for example in sense_examples:
                if isinstance(example, dict):
                    text = example.get('text', '')
                    if text and isinstance(text, str):
                        examples.append(text)
                elif isinstance(example, str):
                    examples.append(example)

        # 去重，限制数量
        definitions = list(dict.fromkeys(definitions))[:10]  # 最多10个定义
        examples = list(dict.fromkeys(examples))[:5]  # 最多5个例句

        # 提取词源文本
        etymology_text = record.get('etymology_text', '')

        metadata = {
            'word': word,
            'pos': pos,
            'pronunciation': pronunciations,
            'definitions': definitions,
            'examples': examples,
            'etymology_text': etymology_text[:500] if etymology_text else '',  # 限制词源长度
            'source': 'kaikki.org'
        }

        self.word_metadata.append(metadata)
        self.stats['word_metadata'] += 1

        if pronunciations:
            self.stats['with_pronunciation'] += 1
        if definitions:
            self.stats['with_definitions'] += 1
        if examples:
            self.stats['with_examples'] += 1

    def extract_inflection_relations(self, record):
        """提取屈折形态学关系（从 forms 字段）"""
        word = record.get('word', '')
        pos = record.get('pos', '')
        forms = record.get('forms', [])

        if not forms:
            return

        for form in forms:
            target = form.get('form', '')
            tags = form.get('tags', [])

            if not self.is_valid_word(target):
                continue

            # 过滤掉过时、不标准、替代形式
            skip_tags = ['obsolete', 'nonstandard', 'alternative', 'archaic',
                         'dialectal', 'rare', 'dated', 'humorous', 'vulgar',
                         'pronunciation-spelling']
            if any(tag in tags for tag in skip_tags):
                continue

            # 只保留有明确屈折变化标签的
            inflection_tags = ['present', 'past', 'participle', 'singular',
                              'plural', 'comparative', 'superlative', 'infinitive',
                              'imperative', 'subjunctive', 'conditional', 'gerund']
            if not any(tag in tags for tag in inflection_tags):
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'inflection',
                'target': target,
                'tags': tags,
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['inflection'] += 1

    def extract_derivation_relations(self, record):
        """提取派生形态学关系（从 derived 字段，保留单词和短语）"""
        word = record.get('word', '')
        pos = record.get('pos', '')
        derived = record.get('derived', [])

        if not derived:
            return

        for item in derived:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not target or not isinstance(target, str):
                continue
            if target.lower() == word.lower():
                continue

            # 判断是否是短语（包含空格）
            is_phrase = ' ' in target
            target_type = 'phrase' if is_phrase else 'word'

            # 短语不过滤特殊字符，单词才过滤
            if not is_phrase and not self.is_valid_word(target):
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'derivation',
                'target': target,
                'tags': [target_type],
                'is_phrase': is_phrase,
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['derivation'] += 1
            if is_phrase:
                self.stats['derivation_phrase'] += 1
            else:
                self.stats['derivation_word'] += 1

    def extract_morphophonology_relations(self, record):
        """提取形态音位学关系（从 etymology_templates 字段）"""
        word = record.get('word', '')
        pos = record.get('pos', '')
        templates = record.get('etymology_templates', [])

        if not templates:
            return

        for template in templates:
            name = template.get('name', '')
            args = template.get('args', {})

            # 处理前缀模板：{{prefix|en|un|happy}}
            if name == 'prefix':
                morphemes = []
                for key in sorted(args.keys()):
                    if key.isdigit() and int(key) > 1:
                        val = args[key]
                        if isinstance(val, str):
                            morphemes.append(val)
                        elif isinstance(val, dict):
                            morphemes.append(val.get('word', ''))

                for i, morpheme in enumerate(morphemes):
                    if not self.is_valid_word(morpheme):
                        continue
                    relation = {
                        'word': word,
                        'pos': pos,
                        'relation_type': 'morphophonology',
                        'target': morpheme,
                        'tags': ['prefix' if i == 0 else 'root'],
                        'source': 'kaikki.org'
                    }
                    self.relations.append(relation)
                    self.stats['morphophonology_prefix'] += 1

            # 处理后缀模板：{{suffix|en|happy|ness}}
            elif name == 'suffix':
                morphemes = []
                for key in sorted(args.keys()):
                    if key.isdigit() and int(key) > 1:
                        val = args[key]
                        if isinstance(val, str):
                            morphemes.append(val)
                        elif isinstance(val, dict):
                            morphemes.append(val.get('word', ''))

                for i, morpheme in enumerate(morphemes):
                    if not self.is_valid_word(morpheme):
                        continue
                    relation = {
                        'word': word,
                        'pos': pos,
                        'relation_type': 'morphophonology',
                        'target': morpheme,
                        'tags': ['root' if i == 0 else 'suffix'],
                        'source': 'kaikki.org'
                    }
                    self.relations.append(relation)
                    self.stats['morphophonology_suffix'] += 1

            # 处理复合词模板：{{compound|en|bio|logy}}
            elif name == 'compound':
                morphemes = []
                for key in sorted(args.keys()):
                    if key.isdigit() and int(key) > 1:
                        val = args[key]
                        if isinstance(val, str):
                            morphemes.append(val)
                        elif isinstance(val, dict):
                            morphemes.append(val.get('word', ''))

                for morpheme in morphemes:
                    if not self.is_valid_word(morpheme):
                        continue
                    relation = {
                        'word': word,
                        'pos': pos,
                        'relation_type': 'morphophonology',
                        'target': morpheme,
                        'tags': ['compound'],
                        'source': 'kaikki.org'
                    }
                    self.relations.append(relation)
                    self.stats['morphophonology_compound'] += 1

            # 处理 affix 模板：{{affix|en|un|happy}}
            elif name == 'affix':
                morphemes = []
                for key in sorted(args.keys()):
                    if key.isdigit() and int(key) > 1:
                        val = args[key]
                        if isinstance(val, str):
                            morphemes.append(val)
                        elif isinstance(val, dict):
                            morphemes.append(val.get('word', ''))

                for morpheme in morphemes:
                    if not self.is_valid_word(morpheme):
                        continue
                    relation = {
                        'word': word,
                        'pos': pos,
                        'relation_type': 'morphophonology',
                        'target': morpheme,
                        'tags': ['affix'],
                        'source': 'kaikki.org'
                    }
                    self.relations.append(relation)
                    self.stats['morphophonology_affix'] += 1

    def extract_semantic_relations(self, record):
        """提取语义关系（同义词、反义词、相关词）"""
        word = record.get('word', '')
        pos = record.get('pos', '')

        # 同义词
        synonyms = record.get('synonyms', [])
        for item in synonyms:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not self.is_valid_word(target):
                continue
            if target.lower() == word.lower():
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'synonym',
                'target': target,
                'tags': [],
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['synonym'] += 1

        # 反义词
        antonyms = record.get('antonyms', [])
        for item in antonyms:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not self.is_valid_word(target):
                continue
            if target.lower() == word.lower():
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'antonym',
                'target': target,
                'tags': [],
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['antonym'] += 1

        # 相关词
        related = record.get('related', [])
        for item in related:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not self.is_valid_word(target):
                continue
            if target.lower() == word.lower():
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'related',
                'target': target,
                'tags': [],
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['related'] += 1

        # 上位词（hypernyms）：更泛的词
        hypernyms = record.get('hypernyms', [])
        for item in hypernyms:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not self.is_valid_word(target):
                continue
            if target.lower() == word.lower():
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'hypernym',
                'target': target,
                'tags': [],
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['hypernym'] += 1

        # 下位词（hyponyms）：更具体的词
        hyponyms = record.get('hyponyms', [])
        for item in hyponyms:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not self.is_valid_word(target):
                continue
            if target.lower() == word.lower():
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'hyponym',
                'target': target,
                'tags': [],
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['hyponym'] += 1

        # 部分词（meronyms）：组成部分
        meronyms = record.get('meronyms', [])
        for item in meronyms:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not self.is_valid_word(target):
                continue
            if target.lower() == word.lower():
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'meronym',
                'target': target,
                'tags': [],
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['meronym'] += 1

        # 并列词（coordinate_terms）：同级词
        coordinate_terms = record.get('coordinate_terms', [])
        for item in coordinate_terms:
            if isinstance(item, dict):
                target = item.get('word', '')
            elif isinstance(item, str):
                target = item
            else:
                continue

            if not self.is_valid_word(target):
                continue
            if target.lower() == word.lower():
                continue

            relation = {
                'word': word,
                'pos': pos,
                'relation_type': 'coordinate',
                'target': target,
                'tags': [],
                'source': 'kaikki.org'
            }
            self.relations.append(relation)
            self.stats['coordinate'] += 1

    def process_record(self, record):
        """处理单条记录"""
        if record.get('lang') != 'English':
            return

        word = record.get('word', '')
        if not word:
            return

        self.stats['total_records'] += 1

        # 提取单词元数据
        self.extract_word_metadata(record)

        # 提取各类关系
        self.extract_inflection_relations(record)
        self.extract_derivation_relations(record)
        self.extract_morphophonology_relations(record)
        self.extract_semantic_relations(record)

    def process_file(self, input_file, relations_output, metadata_output, limit=None):
        """处理输入文件"""
        print(f"{'='*70}")
        print(f"🔧 kaikki.org 英语词典数据提取器 v1.1")
        print(f"{'='*70}")
        print(f"  输入文件: {input_file}")
        print(f"  关系输出: {relations_output}")
        print(f"  元数据输出: {metadata_output}")
        if limit:
            print(f"  处理限制: {limit:,} 条")
        print(f"{'='*70}")
        print()

        import time
        start_time = time.time()

        with open(input_file, 'r', encoding='utf-8') as f_in, \
             open(relations_output, 'w', encoding='utf-8') as f_rel, \
             open(metadata_output, 'w', encoding='utf-8') as f_meta:

            for i, line in enumerate(f_in):
                if limit and i >= limit:
                    break

                try:
                    record = json.loads(line)
                    self.process_record(record)

                    # 每10万条输出一次进度
                    if (i + 1) % 100000 == 0:
                        elapsed = time.time() - start_time
                        speed = (i + 1) / elapsed
                        print(f"  已处理 {i+1:,} 条, 关系数: {len(self.relations):,}, "
                              f"元数据: {len(self.word_metadata):,}, "
                              f"速度: {speed:,.0f} 条/秒, 耗时: {elapsed:.1f}秒")

                        # 批量写入
                        for rel in self.relations:
                            f_rel.write(json.dumps(rel, ensure_ascii=False) + '\n')
                        self.relations = []

                        for meta in self.word_metadata:
                            f_meta.write(json.dumps(meta, ensure_ascii=False) + '\n')
                        self.word_metadata = []

                except Exception as e:
                    self.stats['errors'] += 1
                    continue

            # 写入剩余的数据
            for rel in self.relations:
                f_rel.write(json.dumps(rel, ensure_ascii=False) + '\n')
            self.relations = []

            for meta in self.word_metadata:
                f_meta.write(json.dumps(meta, ensure_ascii=False) + '\n')
            self.word_metadata = []

        elapsed = time.time() - start_time

        # 输出统计
        print()
        print(f"{'='*70}")
        print(f"📊 提取结果统计")
        print(f"{'='*70}")
        print(f"  总处理记录数:      {self.stats['total_records']:,}")
        print(f"  错误数:            {self.stats['errors']:,}")
        print()
        print(f"  【单词元数据】")
        print(f"    总元数据:        {self.stats['word_metadata']:,}")
        print(f"    有音标:          {self.stats['with_pronunciation']:,}")
        print(f"    有定义:          {self.stats['with_definitions']:,}")
        print(f"    有例句:          {self.stats['with_examples']:,}")
        print()
        print(f"  【屈折形态学关系】")
        print(f"    总屈折关系:      {self.stats['inflection']:,}")
        print()
        print(f"  【派生形态学关系】")
        print(f"    总派生关系:      {self.stats['derivation']:,}")
        print(f"    单词派生词:      {self.stats.get('derivation_word', 0):,}")
        print(f"    短语派生词:      {self.stats.get('derivation_phrase', 0):,}")
        print()
        print(f"  【形态音位学关系】")
        print(f"    前缀关系:        {self.stats['morphophonology_prefix']:,}")
        print(f"    后缀关系:        {self.stats['morphophonology_suffix']:,}")
        print(f"    复合词关系:      {self.stats['morphophonology_compound']:,}")
        print(f"    词缀关系:        {self.stats['morphophonology_affix']:,}")
        print()
        print(f"  【语义关系】")
        print(f"    同义词关系:      {self.stats['synonym']:,}")
        print(f"    反义词关系:      {self.stats['antonym']:,}")
        print(f"    相关词关系:      {self.stats['related']:,}")
        print(f"    上位词关系:      {self.stats.get('hypernym', 0):,}")
        print(f"    下位词关系:      {self.stats.get('hyponym', 0):,}")
        print(f"    部分词关系:      {self.stats.get('meronym', 0):,}")
        print(f"    并列词关系:      {self.stats.get('coordinate', 0):,}")
        print()
        total_relations = sum(v for k, v in self.stats.items()
                             if k not in ['total_records', 'errors', 'word_metadata',
                                         'with_pronunciation', 'with_definitions', 'with_examples'])
        print(f"  总关系数:          {total_relations:,}")
        print()
        print(f"  总耗时:            {elapsed:.1f}秒")
        print(f"  处理速度:          {self.stats['total_records']/elapsed:,.0f} 条/秒")
        print(f"{'='*70}")
        print(f"✅ 提取完成！")
        print(f"  关系数据: {relations_output}")
        print(f"  元数据:   {metadata_output}")
        print(f"{'='*70}")


def main():
    parser = argparse.ArgumentParser(description='kaikki.org 英语词典数据提取器 v1.1')
    parser.add_argument('--input',
                        default='data/sources/kaikki.org-dictionary-English.jsonl',
                        help='输入文件（kaikki.org JSONL，默认已下载的源）')
    parser.add_argument('--relations-output', required=True, help='关系数据输出文件')
    parser.add_argument('--metadata-output', required=True, help='单词元数据输出文件')
    parser.add_argument('--limit', type=int, default=None, help='处理限制（条数）')
    args = parser.parse_args()

    extractor = KaikkiDataExtractor()
    extractor.process_file(args.input, args.relations_output, args.metadata_output, args.limit)


if __name__ == '__main__':
    main()
