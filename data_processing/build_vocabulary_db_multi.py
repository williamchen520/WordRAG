#!/usr/bin/env python3
"""
词汇大网络数据库构建器 v1.1（多数据库后端）
支持 SQLite 和 PostgreSQL，从 JSON 数据直接构建
"""

import json
import os
import time
import argparse
from collections import defaultdict


class VocabularyDBBuilderMulti:
    """词汇大网络数据库构建器（多数据库后端）"""

    def __init__(self, db_type='sqlite', **kwargs):
        self.db_type = db_type
        self.conn = None
        self.word_id_map = {}
        self.morpheme_id_map = {}
        self.next_word_id = 1
        self.next_morpheme_id = 1

        # 位图索引
        self.relation_bitmaps = defaultdict(lambda: defaultdict(set))

        # 数据库连接参数
        self.db_params = kwargs

        # 坏行统计（V11.135：不许静默 continue）
        self.stats = defaultdict(int)

    def _record_error(self, kind, line_num, exc):
        key = 'errors_%s' % kind
        self.stats[key] += 1
        if self.stats[key] <= 5:
            print(f"    ⚠️  {kind} 第 {line_num} 行解析失败: {exc}")

    def connect(self):
        """连接数据库"""
        if self.db_type == 'sqlite':
            import sqlite3
            db_path = self.db_params.get('db_path', 'vocabulary.db')
            if os.path.exists(db_path):
                os.remove(db_path)
            self.conn = sqlite3.connect(db_path)
            self.conn.row_factory = sqlite3.Row
            # 优化 SQLite 性能
            self.conn.execute('PRAGMA journal_mode=WAL')
            self.conn.execute('PRAGMA synchronous=OFF')
            self.conn.execute('PRAGMA cache_size=100000')
            print(f"  连接 SQLite: {db_path}")

        elif self.db_type == 'postgresql':
            import psycopg2
            from psycopg2.extras import RealDictCursor
            self.conn = psycopg2.connect(
                host=self.db_params.get('host', 'localhost'),
                port=self.db_params.get('port', 5432),
                user=self.db_params.get('user', 'postgres'),
                password=self.db_params.get('password', ''),
                dbname=self.db_params.get('dbname', 'vocabulary')
            )
            self.conn.cursor_factory = RealDictCursor
            # 设置 autocommit，避免事务中止问题
            self.conn.autocommit = True
            # 清空已有数据
            cursor = self.conn.cursor()
            cursor.execute('DROP TABLE IF EXISTS words, definitions, examples, relations, morphemes, word_morphemes CASCADE')
            print(f"  连接 PostgreSQL: {self.db_params.get('host')}:{self.db_params.get('port')}/{self.db_params.get('dbname')}")

        else:
            raise ValueError(f"不支持的数据库类型: {self.db_type}")

    def create_tables(self):
        """创建数据库表"""
        print("  创建数据库表...")
        cursor = self.conn.cursor()

        if self.db_type == 'sqlite':
            # SQLite 建表语句
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS words (
                    id INTEGER PRIMARY KEY,
                    word TEXT UNIQUE NOT NULL,
                    pos_list TEXT,
                    pronunciation TEXT,
                    etymology_text TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS definitions (
                    id INTEGER PRIMARY KEY,
                    word_id INTEGER,
                    pos TEXT,
                    definition TEXT,
                    FOREIGN KEY (word_id) REFERENCES words(id)
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS examples (
                    id INTEGER PRIMARY KEY,
                    word_id INTEGER,
                    example TEXT,
                    FOREIGN KEY (word_id) REFERENCES words(id)
                )
            ''')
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
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS morphemes (
                    id INTEGER PRIMARY KEY,
                    morpheme TEXT UNIQUE NOT NULL,
                    type TEXT,
                    standard_form TEXT,
                    semantic TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS word_morphemes (
                    id INTEGER PRIMARY KEY,
                    word_id INTEGER,
                    morpheme_id INTEGER,
                    FOREIGN KEY (word_id) REFERENCES words(id),
                    FOREIGN KEY (morpheme_id) REFERENCES morphemes(id)
                )
            ''')

        elif self.db_type == 'postgresql':
            # PostgreSQL 建表语句（去掉外键约束，提高批量插入性能，避免ID映射不一致问题）
            cursor.execute('''
                CREATE TABLE words (
                    id SERIAL PRIMARY KEY,
                    word TEXT UNIQUE NOT NULL,
                    pos_list TEXT,
                    pronunciation TEXT,
                    etymology_text TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE definitions (
                    id SERIAL PRIMARY KEY,
                    word_id INTEGER,
                    pos TEXT,
                    definition TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE examples (
                    id SERIAL PRIMARY KEY,
                    word_id INTEGER,
                    example TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE relations (
                    id SERIAL PRIMARY KEY,
                    word_id INTEGER,
                    target_word_id INTEGER,
                    relation_type TEXT,
                    tags TEXT,
                    is_phrase INTEGER DEFAULT 0
                )
            ''')
            cursor.execute('''
                CREATE TABLE morphemes (
                    id SERIAL PRIMARY KEY,
                    morpheme TEXT UNIQUE NOT NULL,
                    type TEXT,
                    standard_form TEXT,
                    semantic TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE word_morphemes (
                    id SERIAL PRIMARY KEY,
                    word_id INTEGER,
                    morpheme_id INTEGER
                )
            ''')

        self.conn.commit()
        print("    表创建完成")

    def create_indexes(self):
        """创建索引"""
        print("  创建索引...")
        cursor = self.conn.cursor()

        # 通用索引（SQLite 和 PostgreSQL 都支持）
        indexes = [
            'CREATE INDEX IF NOT EXISTS idx_words_word ON words(word)',
            'CREATE INDEX IF NOT EXISTS idx_relations_word ON relations(word_id)',
            'CREATE INDEX IF NOT EXISTS idx_relations_target ON relations(target_word_id)',
            'CREATE INDEX IF NOT EXISTS idx_relations_type ON relations(relation_type)',
            'CREATE INDEX IF NOT EXISTS idx_relations_word_type ON relations(word_id, relation_type)',
            'CREATE INDEX IF NOT EXISTS idx_definitions_word ON definitions(word_id)',
            'CREATE INDEX IF NOT EXISTS idx_examples_word ON examples(word_id)',
            'CREATE INDEX IF NOT EXISTS idx_morphemes_morpheme ON morphemes(morpheme)',
            'CREATE INDEX IF NOT EXISTS idx_word_morphemes_word ON word_morphemes(word_id)',
            'CREATE INDEX IF NOT EXISTS idx_word_morphemes_morpheme ON word_morphemes(morpheme_id)',
        ]

        for index_sql in indexes:
            cursor.execute(index_sql)

        self.conn.commit()
        print("    索引创建完成")

    def create_fts_index(self):
        """创建全文搜索索引"""
        print("  创建全文搜索索引...")
        cursor = self.conn.cursor()

        if self.db_type == 'sqlite':
            # SQLite FTS5
            cursor.execute('''
                CREATE VIRTUAL TABLE IF NOT EXISTS words_fts USING fts5(
                    word,
                    definition,
                    content='',
                    tokenize='unicode61'
                )
            ''')
            cursor.execute('''
                INSERT INTO words_fts(rowid, word, definition)
                SELECT w.id, w.word, GROUP_CONCAT(d.definition, ' ')
                FROM words w
                LEFT JOIN definitions d ON w.id = d.word_id
                GROUP BY w.id
            ''')

        elif self.db_type == 'postgresql':
            # PostgreSQL tsvector + GIN 索引
            cursor.execute('ALTER TABLE words ADD COLUMN IF NOT EXISTS search_vector tsvector')
            cursor.execute('''
                UPDATE words w
                SET search_vector = to_tsvector('english', w.word || ' ' || COALESCE(
                    (SELECT STRING_AGG(d.definition, ' ')
                     FROM definitions d
                     WHERE d.word_id = w.id), ''
                ))
            ''')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_words_search ON words USING GIN(search_vector)')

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
        """获取或创建词素ID（只用morpheme作为key，因为表的UNIQUE约束在morpheme字段上）"""
        key = morpheme.lower()
        if key in self.morpheme_id_map:
            return self.morpheme_id_map[key]

        morpheme_id = self.next_morpheme_id
        self.morpheme_id_map[key] = morpheme_id
        self.next_morpheme_id += 1
        return morpheme_id

    def batch_insert(self, table, columns, data, batch_size=1000):
        """批量插入数据"""
        if not data:
            return

        cursor = self.conn.cursor()
        placeholders = ','.join(['%s'] * len(columns)) if self.db_type == 'postgresql' else ','.join(['?'] * len(columns))
        columns_str = ','.join(columns)

        # PostgreSQL: 如果有id主键，用ON CONFLICT避免重复插入错误
        if self.db_type == 'postgresql' and 'id' in columns:
            insert_sql = f'INSERT INTO {table} ({columns_str}) VALUES ({placeholders}) ON CONFLICT (id) DO NOTHING'
        else:
            insert_sql = f'INSERT INTO {table} ({columns_str}) VALUES ({placeholders})'

        for i in range(0, len(data), batch_size):
            batch = data[i:i+batch_size]
            try:
                cursor.executemany(insert_sql, batch)
            except Exception as e:
                print(f"    ⚠️  批量插入 {table} 失败（第 {i}-{i+len(batch)} 条）: {e}")
                # 尝试逐条插入，找出具体哪条数据有问题
                if len(batch) <= 10:
                    for j, row in enumerate(batch):
                        try:
                            cursor.execute(insert_sql, row)
                        except Exception as e2:
                            print(f"      ❌ 第 {i+j} 条失败: {e2}")
                            print(f"         数据: {row}")
                else:
                    print(f"      批次太大，跳过详细排查")

        # SQLite 需要手动 commit，PostgreSQL 用 autocommit
        if self.db_type == 'sqlite':
            self.conn.commit()

    def import_metadata(self, metadata_file):
        """导入单词元数据"""
        print(f"  导入元数据: {metadata_file}")
        count = 0
        words_dict = {}  # 用字典去重，word_id -> 数据，避免批次内重复
        inserted_word_ids = set()  # 记录已插入的word_id，避免跨批次重复
        definitions_data = []
        examples_data = []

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

                    # 只加入未插入过的word_id，避免跨批次重复
                    if word_id not in inserted_word_ids:
                        words_dict[word_id] = (word_id, word, pos_list, pronunciation, etymology_text)

                    # 定义
                    definitions = meta.get('definitions', [])
                    for d in definitions:
                        if isinstance(d, dict):
                            pos = d.get('pos', '')
                            definition = d.get('text', '')
                        else:
                            pos = ''
                            definition = str(d)
                        if definition:
                            definitions_data.append((word_id, pos, definition))

                    # 例句
                    examples = meta.get('examples', [])
                    for e in examples:
                        if e:
                            examples_data.append((word_id, str(e)))

                    count += 1
                    if count % 100000 == 0:
                        words_data = list(words_dict.values())
                        self.batch_insert('words', ['id', 'word', 'pos_list', 'pronunciation', 'etymology_text'], words_data)
                        self.batch_insert('definitions', ['word_id', 'pos', 'definition'], definitions_data)
                        self.batch_insert('examples', ['word_id', 'example'], examples_data)
                        # 记录已插入的word_id
                        inserted_word_ids.update(words_dict.keys())
                        words_dict = {}
                        definitions_data = []
                        examples_data = []
                        print(f"    已导入 {count:,} 个单词元数据")

                except Exception as e:
                    self._record_error('word', count, e)
                    continue

        # 插入剩余数据
        words_data = list(words_dict.values())
        self.batch_insert('words', ['id', 'word', 'pos_list', 'pronunciation', 'etymology_text'], words_data)
        self.batch_insert('definitions', ['word_id', 'pos', 'definition'], definitions_data)
        self.batch_insert('examples', ['word_id', 'example'], examples_data)

        print(f"    完成，共导入 {count:,} 个单词元数据")
        return count

    def preload_words_from_relations(self, relations_file):
        """从关系数据中预加载所有单词到 words 表（避免外键约束错误）"""
        print(f"  预加载单词（从关系数据）...")
        new_words_dict = {}  # 用字典去重，word_id -> 数据
        new_word_count = 0

        with open(relations_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    rel = json.loads(line)
                    word = rel.get('word', '').lower()
                    target = rel.get('target', '').lower()

                    for w in [word, target]:
                        if w and w not in self.word_id_map:
                            word_id = self.get_or_create_word(w)
                            if word_id not in new_words_dict:
                                new_words_dict[word_id] = (word_id, w, '[]', '[]', '')
                                new_word_count += 1

                except Exception as e:
                    self._record_error('preload', new_word_count, e)
                    continue

        # 批量插入新单词
        new_words_data = list(new_words_dict.values())
        self.batch_insert('words', ['id', 'word', 'pos_list', 'pronunciation', 'etymology_text'], new_words_data)

        print(f"    完成，预加载 {new_word_count:,} 个新单词")
        return new_word_count

    def import_relations(self, relations_file):
        """导入关系数据"""
        print(f"  导入关系数据: {relations_file}")
        count = 0
        relations_data = []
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

                    relations_data.append((word_id, target_word_id, relation_type, tags, is_phrase))

                    # 更新位图索引
                    self.relation_bitmaps[relation_type][word_id].add(target_word_id)

                    count += 1
                    relation_counts[relation_type] += 1

                    if count % 200000 == 0:
                        self.batch_insert('relations', ['word_id', 'target_word_id', 'relation_type', 'tags', 'is_phrase'], relations_data)
                        relations_data = []
                        print(f"    已导入 {count:,} 条关系")

                except Exception as e:
                    self._record_error('relation', count, e)
                    continue

        # 插入剩余数据
        self.batch_insert('relations', ['word_id', 'target_word_id', 'relation_type', 'tags', 'is_phrase'], relations_data)

        print(f"    完成，共导入 {count:,} 条关系")
        for rel_type, cnt in sorted(relation_counts.items()):
            print(f"      {rel_type}: {cnt:,}")
        return count

    def import_morphophonology(self, relations_file):
        """从关系数据中导入形态音位学（词素）"""
        print("  导入形态音位学（词素）...")
        count = 0
        morphemes_data = []
        word_morphemes_data = []
        existing_morphemes = set()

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

                    # 只用morpheme作为key，因为表的UNIQUE约束在morpheme字段上
                    if morpheme not in existing_morphemes:
                        morphemes_data.append((morpheme_id, morpheme, morpheme_type, morpheme, ''))
                        existing_morphemes.add(morpheme)

                    word_morphemes_data.append((word_id, morpheme_id))

                    count += 1

                except Exception as e:
                    self._record_error('morpheme', count, e)
                    continue

        self.batch_insert('morphemes', ['id', 'morpheme', 'type', 'standard_form', 'semantic'], morphemes_data)
        self.batch_insert('word_morphemes', ['word_id', 'morpheme_id'], word_morphemes_data)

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

        if self.db_type == 'sqlite':
            self.db_params['db_path'] = os.path.join(output_dir, 'vocabulary.db')

        bitmap_path = os.path.join(output_dir, 'relation_bitmaps.json')

        start_time = time.time()

        # 1. 连接数据库
        self.connect()

        # 2. 创建表
        self.create_tables()

        # 3. 导入元数据
        self.import_metadata(metadata_file)

        # 3.5 预加载关系数据中的所有单词（避免外键约束错误）
        self.preload_words_from_relations(relations_file)

        # 4. 导入关系数据
        self.import_relations(relations_file)

        # 5. 导入形态音位学（词素）
        self.import_morphophonology(relations_file)

        # 6. 创建索引
        self.create_indexes()

        # 7. 创建全文搜索索引
        self.create_fts_index()

        # 8. 保存位图索引
        self.save_bitmaps(bitmap_path)

        elapsed = time.time() - start_time

        # 输出统计
        cursor = self.conn.cursor()
        cursor.execute('SELECT COUNT(*) as cnt FROM words')
        word_count = cursor.fetchone()['cnt']
        cursor.execute('SELECT COUNT(*) as cnt FROM relations')
        relation_count = cursor.fetchone()['cnt']
        cursor.execute('SELECT COUNT(*) as cnt FROM morphemes')
        morpheme_count = cursor.fetchone()['cnt']

        print()
        print(f"{'='*70}")
        print(f"📊 数据库构建完成 ({self.db_type.upper()})")
        print(f"{'='*70}")
        print(f"  数据库类型: {self.db_type}")
        if self.db_type == 'sqlite':
            print(f"  数据库文件: {self.db_params['db_path']}")
        else:
            print(f"  数据库: {self.db_params.get('host')}:{self.db_params.get('port')}/{self.db_params.get('dbname')}")
        print(f"  位图索引: {bitmap_path}")
        print(f"  单词数: {word_count:,}")
        print(f"  关系数: {relation_count:,}")
        print(f"  词素数: {morpheme_count:,}")
        errors = {k: v for k, v in self.stats.items() if k.startswith('errors_')}
        if errors:
            print("  坏行统计: " + " / ".join('%s=%s' % (k[7:], v) for k, v in sorted(errors.items())))
        print(f"  总耗时: {elapsed:.1f}秒")
        print(f"{'='*70}")

        self.conn.close()


def main():
    parser = argparse.ArgumentParser(description='词汇大网络数据库构建器 v1.1（多数据库后端）')
    parser.add_argument('--db-type', choices=['sqlite', 'postgresql'], default='sqlite', help='数据库类型')
    # V11.76：改为**必填**。原来默认 `./data/vocabulary.db`，而这个脚本是**输出**建库的
    # （`__init__` 里立刻 `sqlite3.connect(db_path)`），默认值意味着一条手滑的命令
    # 就会在 data/ 根下造一个新库 —— 若哪天主库搬回那个位置，还会直接覆盖 4.2 GB 语料。
    # 写库的路径不许有默认值。
    parser.add_argument('--db-path', required=True,
                        help='SQLite 数据库文件路径（必填：写库路径不设默认值）')
    parser.add_argument('--db-host', default='localhost', help='PostgreSQL 主机')
    parser.add_argument('--db-port', type=int, default=5432, help='PostgreSQL 端口')
    parser.add_argument('--db-user', default='postgres', help='PostgreSQL 用户名')
    parser.add_argument('--db-password', default='', help='PostgreSQL 密码')
    parser.add_argument('--db-name', default='vocabulary', help='PostgreSQL 数据库名')
    parser.add_argument('--metadata', required=True, help='单词元数据文件（JSONL）')
    parser.add_argument('--relations', required=True, help='关系数据文件（JSONL）')
    parser.add_argument('--output-dir', required=True, help='输出目录')
    args = parser.parse_args()

    if args.db_type == 'sqlite':
        builder = VocabularyDBBuilderMulti('sqlite', db_path=args.db_path)
    else:
        builder = VocabularyDBBuilderMulti(
            'postgresql',
            host=args.db_host,
            port=args.db_port,
            user=args.db_user,
            password=args.db_password,
            dbname=args.db_name
        )

    builder.build(args.metadata, args.relations, args.output_dir)


if __name__ == '__main__':
    main()
