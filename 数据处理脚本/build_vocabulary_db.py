#!/usr/bin/env python3
"""
词汇大网络数据库构建器 v1.0
将 JSON 索引数据导入 SQLite，并创建索引和位图索引
"""

import json
import sqlite3
import os
import time
import argparse
from collections import defaultdict


class VocabularyDBBuilder:
    """词汇大网络数据库构建器"""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = None
        self.word_id_map = {}  # word -> id
        self.morpheme_id_map = {}  # morpheme -> id
        self.next_word_id = 1
        self.next_morpheme_id = 1

        # 位图索引：relation_type -> {word_id: set(target_word_ids)}
        self.relation_bitmaps = defaultdict(lambda: defaultdict(set))

    def create_tables(self):
        """创建数据库表"""
        print("  创建数据库表...")

        cursor = self.conn.cursor()

        # 单词表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY,
                word TEXT UNIQUE NOT NULL,
                pos_list TEXT,
                pronunciation TEXT,
                etymology_text TEXT
            )
        ''')

        # 定义表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS definitions (
                id INTEGER PRIMARY KEY,
                word_id INTEGER,
                pos TEXT,
                definition TEXT,
                FOREIGN KEY (word_id) REFERENCES words(id)
            )
        ''')

        # 例句表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS examples (
                id INTEGER PRIMARY KEY,
                word_id INTEGER,
                example TEXT,
                FOREIGN KEY (word_id) REFERENCES words(id)
            )
        ''')

        # 关系表（统一存储所有关系类型）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS relations (
                id INTEGER PRIMARY KEY,
                word_id INTEGER,
                target_word_id INTEGER,
                relation_type TEXT,
                tags TEXT,
                is_phrase INTEGER DEFAULT 0,
                FOREIGN KEY (word_id) REFERENCES words(id),
                FOREIGN KEY (target_word_id) REFERENCES words(id)
            )
        ''')

        # 词素表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS morphemes (
                id INTEGER PRIMARY KEY,
                morpheme TEXT UNIQUE NOT NULL,
                type TEXT,
                standard_form TEXT,
                semantic TEXT
            )
        ''')

        # 单词-词素关系表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS word_morphemes (
                id INTEGER PRIMARY KEY,
                word_id INTEGER,
                morpheme_id INTEGER,
                FOREIGN KEY (word_id) REFERENCES words(id),
                FOREIGN KEY (morpheme_id) REFERENCES morphemes(id)
            )
        ''')

        self.conn.commit()
        print("    表创建完成")

    def create_indexes(self):
        """创建索引"""
        print("  创建索引...")
        cursor = self.conn.cursor()

        # 单词索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_words_word ON words(word)')

        # 关系索引（关键！）
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_word ON relations(word_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_target ON relations(target_word_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_type ON relations(relation_type)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_word_type ON relations(word_id, relation_type)')

        # 定义和例句索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_definitions_word ON definitions(word_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_examples_word ON examples(word_id)')

        # 词素索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_morphemes_morpheme ON morphemes(morpheme)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_word_morphemes_word ON word_morphemes(word_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_word_morphemes_morpheme ON word_morphemes(morpheme_id)')

        self.conn.commit()
        print("    索引创建完成")

    def create_fts_index(self):
        """创建全文搜索索引（FTS5）"""
        print("  创建全文搜索索引（FTS5）...")
        cursor = self.conn.cursor()

        # 创建 FTS5 虚拟表
        cursor.execute('''
            CREATE VIRTUAL TABLE IF NOT EXISTS words_fts USING fts5(
                word,
                definition,
                content='',
                tokenize='unicode61'
            )
        ''')

        # 导入数据到 FTS
        cursor.execute('''
            INSERT INTO words_fts(rowid, word, definition)
            SELECT w.id, w.word, GROUP_CONCAT(d.definition, ' ')
            FROM words w
            LEFT JOIN definitions d ON w.id = d.word_id
            GROUP BY w.id
        ''')

        self.conn.commit()
        print("    全文搜索索引创建完成")

    def get_or_create_word(self, word):
        """获取或创建单词ID"""
        word_lower = word.lower()
        if word_lower in self.word_id_map:
            return self.word_id_map[word_lower]

        word_id = self.next_word_id
        self.word_id_map[word_lower] = word_id
        self.next_word_id += 1
        return word_id

    def get_or_create_morpheme(self, morpheme, morpheme_type='unknown'):
        """获取或创建词素ID"""
        key = (morpheme.lower(), morpheme_type)
        if key in self.morpheme_id_map:
            return self.morpheme_id_map[key]

        morpheme_id = self.next_morpheme_id
        self.morpheme_id_map[key] = morpheme_id
        self.next_morpheme_id += 1
        return morpheme_id

    def import_metadata(self, metadata_file):
        """导入单词元数据"""
        print(f"  导入元数据: {metadata_file}")
        cursor = self.conn.cursor()
        count = 0

        with open(metadata_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    meta = json.loads(line)
                    word = meta.get('word', '').lower()
                    if not word:
                        continue

                    word_id = self.get_or_create_word(word)

                    # 确保 pos_list 是列表格式
                    pos_list_raw = meta.get('pos_list', meta.get('pos', []))
                    if isinstance(pos_list_raw, str):
                        pos_list_raw = [pos_list_raw]
                    elif not isinstance(pos_list_raw, list):
                        pos_list_raw = []
                    pos_list = json.dumps(pos_list_raw)

                    pronunciation = json.dumps(meta.get('pronunciation', []))
                    etymology_text = meta.get('etymology_text', '')

                    # 插入或更新单词
                    cursor.execute('''
                        INSERT OR REPLACE INTO words (id, word, pos_list, pronunciation, etymology_text)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (word_id, word, pos_list, pronunciation, etymology_text))

                    # 插入定义
                    definitions = meta.get('definitions', [])
                    for d in definitions:
                        if isinstance(d, dict):
                            pos = d.get('pos', '')
                            definition = d.get('text', '')
                        else:
                            pos = ''
                            definition = str(d)

                        if definition:
                            cursor.execute('''
                                INSERT INTO definitions (word_id, pos, definition)
                                VALUES (?, ?, ?)
                            ''', (word_id, pos, definition))

                    # 插入例句
                    examples = meta.get('examples', [])
                    for e in examples:
                        if e:
                            cursor.execute('''
                                INSERT INTO examples (word_id, example)
                                VALUES (?, ?)
                            ''', (word_id, str(e)))

                    count += 1
                    if count % 100000 == 0:
                        self.conn.commit()
                        print(f"    已导入 {count:,} 个单词元数据")

                except Exception as e:
                    continue

        self.conn.commit()
        print(f"    完成，共导入 {count:,} 个单词元数据")
        return count

    def import_relations(self, relations_file):
        """导入关系数据"""
        print(f"  导入关系数据: {relations_file}")
        cursor = self.conn.cursor()
        count = 0
        relation_counts = defaultdict(int)

        with open(relations_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    rel = json.loads(line)
                    word = rel.get('word', '').lower()
                    target = rel.get('target', '').lower()
                    relation_type = rel.get('relation_type', '')
                    tags = json.dumps(rel.get('tags', []))
                    is_phrase = 1 if rel.get('is_phrase', False) else 0

                    if not word or not target or not relation_type:
                        continue

                    word_id = self.get_or_create_word(word)
                    target_word_id = self.get_or_create_word(target)

                    # 插入关系
                    cursor.execute('''
                        INSERT INTO relations (word_id, target_word_id, relation_type, tags, is_phrase)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (word_id, target_word_id, relation_type, tags, is_phrase))

                    # 更新位图索引
                    self.relation_bitmaps[relation_type][word_id].add(target_word_id)

                    count += 1
                    relation_counts[relation_type] += 1

                    if count % 200000 == 0:
                        self.conn.commit()
                        print(f"    已导入 {count:,} 条关系")

                except Exception as e:
                    continue

        self.conn.commit()
        print(f"    完成，共导入 {count:,} 条关系")
        for rel_type, cnt in sorted(relation_counts.items()):
            print(f"      {rel_type}: {cnt:,}")
        return count

    def import_morphophonology(self, relations_file):
        """从关系数据中导入形态音位学（词素）"""
        print("  导入形态音位学（词素）...")
        cursor = self.conn.cursor()
        count = 0

        with open(relations_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    rel = json.loads(line)
                    relation_type = rel.get('relation_type', '')

                    if relation_type != 'morphophonology':
                        continue

                    word = rel.get('word', '').lower()
                    morpheme = rel.get('target', '').lower()
                    tags = rel.get('tags', [])
                    morpheme_type = tags[0] if tags else 'unknown'

                    if not word or not morpheme:
                        continue

                    word_id = self.get_or_create_word(word)
                    morpheme_id = self.get_or_create_morpheme(morpheme, morpheme_type)

                    # 插入词素（如果不存在）
                    cursor.execute('''
                        INSERT OR IGNORE INTO morphemes (id, morpheme, type, standard_form, semantic)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (morpheme_id, morpheme, morpheme_type, morpheme, ''))

                    # 插入单词-词素关系
                    cursor.execute('''
                        INSERT INTO word_morphemes (word_id, morpheme_id)
                        VALUES (?, ?)
                    ''', (word_id, morpheme_id))

                    count += 1

                except Exception as e:
                    continue

        self.conn.commit()
        print(f"    完成，共导入 {count:,} 条词素关系")
        return count

    def save_bitmaps(self, output_file):
        """保存位图索引到文件"""
        print(f"  保存位图索引: {output_file}")

        bitmaps_data = {}
        for rel_type, word_map in self.relation_bitmaps.items():
            bitmaps_data[rel_type] = {}
            for word_id, target_set in word_map.items():
                bitmaps_data[rel_type][str(word_id)] = list(target_set)

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(bitmaps_data, f, ensure_ascii=False)

        print(f"    完成，共 {len(bitmaps_data)} 种关系类型的位图")

    def build(self, metadata_file, relations_file, output_dir):
        """构建数据库"""
        os.makedirs(output_dir, exist_ok=True)
        db_path = os.path.join(output_dir, 'vocabulary.db')
        bitmap_path = os.path.join(output_dir, 'relation_bitmaps.json')

        # 如果数据库已存在，先删除
        if os.path.exists(db_path):
            os.remove(db_path)

        self.conn = sqlite3.connect(db_path)

        start_time = time.time()

        # 1. 创建表
        self.create_tables()

        # 2. 导入元数据
        self.import_metadata(metadata_file)

        # 3. 导入关系数据
        self.import_relations(relations_file)

        # 4. 导入形态音位学（词素）
        self.import_morphophonology(relations_file)

        # 5. 创建索引
        self.create_indexes()

        # 6. 创建全文搜索索引
        self.create_fts_index()

        # 7. 保存位图索引
        self.save_bitmaps(bitmap_path)

        elapsed = time.time() - start_time

        # 输出统计
        cursor = self.conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM words')
        word_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM relations')
        relation_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM morphemes')
        morpheme_count = cursor.fetchone()[0]

        print()
        print(f"{'='*70}")
        print(f"📊 数据库构建完成")
        print(f"{'='*70}")
        print(f"  数据库文件: {db_path}")
        print(f"  位图索引: {bitmap_path}")
        print(f"  单词数: {word_count:,}")
        print(f"  关系数: {relation_count:,}")
        print(f"  词素数: {morpheme_count:,}")
        print(f"  总耗时: {elapsed:.1f}秒")
        print(f"{'='*70}")

        self.conn.close()


def main():
    parser = argparse.ArgumentParser(description='词汇大网络数据库构建器 v1.0')
    parser.add_argument('--metadata', required=True, help='单词元数据文件（JSONL）')
    parser.add_argument('--relations', required=True, help='关系数据文件（JSONL）')
    parser.add_argument('--output-dir', required=True, help='输出目录')
    args = parser.parse_args()

    builder = VocabularyDBBuilder(args.output_dir)
    builder.build(args.metadata, args.relations, args.output_dir)


if __name__ == '__main__':
    main()
