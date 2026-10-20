#!/usr/bin/env python3
"""
词汇大网络数据库查询接口 v1.1（多数据库后端）
支持 SQLite 和 PostgreSQL，功能：单词详情、关系查询、模糊搜索、并行搜索、位图索引
"""

import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed


class VocabularyDBQueryMulti:
    """词汇大网络数据库查询接口（多数据库后端）"""

    def __init__(self, db_type='sqlite', bitmap_path=None, **kwargs):
        self.db_type = db_type
        self.conn = None
        self.placeholder = '?' if db_type == 'sqlite' else '%s'

        # 连接数据库
        if db_type == 'sqlite':
            import os
            import sqlite3
            db_path = kwargs.get('db_path', 'vocabulary.db')
            # V11.76：只读 + 存在性校验。裸 `sqlite3.connect` 是 **create 模式**：
            # 路径写错不会报错，只会静默造出一个 0 字节空库，然后每条查询都
            # `no such table: words`。仓库里那个 `data/vocabulary.db` 空壳
            # （0 字节，2026-10-19）就是这类调用留下的。
            if not os.path.exists(db_path):
                raise FileNotFoundError(
                    'SQLite 库不存在：%s（--db-path 必须指向已建好的库；'
                    '写库路径不会被自动创建）' % db_path)
            self.conn = sqlite3.connect(
                'file:%s?mode=ro' % db_path.replace('\\', '/'),
                uri=True, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            print(f"  连接 SQLite（只读）: {db_path}")

        elif db_type == 'postgresql':
            import psycopg2
            from psycopg2.extras import RealDictCursor
            self.conn = psycopg2.connect(
                host=kwargs.get('host', 'localhost'),
                port=kwargs.get('port', 5432),
                user=kwargs.get('user', 'postgres'),
                password=kwargs.get('password', ''),
                dbname=kwargs.get('dbname', 'vocabulary')
            )
            self.conn.cursor_factory = RealDictCursor
            print(f"  连接 PostgreSQL: {kwargs.get('host')}:{kwargs.get('port')}/{kwargs.get('dbname')}")

        else:
            raise ValueError(f"不支持的数据库类型: {db_type}")

        # 加载位图索引
        self.bitmaps = {}
        if bitmap_path:
            self.load_bitmaps(bitmap_path)

        # 关系类型列表
        self.relation_types = [
            'inflection', 'derivation', 'morphophonology',
            'synonym', 'antonym', 'related',
            'hypernym', 'hyponym', 'meronym', 'coordinate'
        ]

    def load_bitmaps(self, bitmap_path):
        """加载位图索引"""
        print(f"  加载位图索引: {bitmap_path}")
        try:
            with open(bitmap_path, 'r', encoding='utf-8') as f:
                raw_bitmaps = json.load(f)

            for rel_type, word_map in raw_bitmaps.items():
                self.bitmaps[rel_type] = {}
                for word_id_str, target_list in word_map.items():
                    self.bitmaps[rel_type][int(word_id_str)] = set(target_list)

            print(f"    完成，共 {len(self.bitmaps)} 种关系类型的位图")
        except Exception as e:
            print(f"    位图索引加载失败: {e}")

    def get_word_id(self, word):
        """获取单词ID"""
        cursor = self.conn.cursor()
        cursor.execute(f'SELECT id FROM words WHERE word = {self.placeholder}', (word.lower(),))
        row = cursor.fetchone()
        return row['id'] if row else None

    def get_word_detail(self, word):
        """获取单词详情（元数据、定义、例句、词源）"""
        word_lower = word.lower()
        cursor = self.conn.cursor()

        cursor.execute(f'SELECT * FROM words WHERE word = {self.placeholder}', (word_lower,))
        word_row = cursor.fetchone()

        if not word_row:
            return None

        result = {
            'word': word_row['word'],
            'pos_list': json.loads(word_row['pos_list']) if word_row['pos_list'] else [],
            'pronunciation': json.loads(word_row['pronunciation']) if word_row['pronunciation'] else [],
            'etymology_text': word_row['etymology_text'] or '',
            'definitions': [],
            'examples': []
        }

        # 查询定义
        cursor.execute(f'SELECT pos, definition FROM definitions WHERE word_id = {self.placeholder}', (word_row['id'],))
        for row in cursor.fetchall():
            result['definitions'].append({
                'pos': row['pos'],
                'definition': row['definition']
            })

        # 查询例句
        cursor.execute(f'SELECT example FROM examples WHERE word_id = {self.placeholder}', (word_row['id'],))
        for row in cursor.fetchall():
            result['examples'].append(row['example'])

        return result

    def get_relations(self, word, relation_type=None, use_bitmap=False):
        """获取单词的关系"""
        word_id = self.get_word_id(word)
        if not word_id:
            return []

        # 使用位图索引（快速路径）
        if use_bitmap:
            return self._get_relations_bitmap(word_id, relation_type)

        # 使用数据库查询
        cursor = self.conn.cursor()

        if relation_type:
            cursor.execute(f'''
                SELECT r.*, w.word as target_word
                FROM relations r
                JOIN words w ON r.target_word_id = w.id
                WHERE r.word_id = {self.placeholder} AND r.relation_type = {self.placeholder}
                ORDER BY r.is_phrase, r.id
            ''', (word_id, relation_type))
        else:
            cursor.execute(f'''
                SELECT r.*, w.word as target_word
                FROM relations r
                JOIN words w ON r.target_word_id = w.id
                WHERE r.word_id = {self.placeholder}
                ORDER BY r.relation_type, r.is_phrase, r.id
            ''', (word_id,))

        results = []
        for row in cursor.fetchall():
            results.append({
                'target_word': row['target_word'],
                'relation_type': row['relation_type'],
                'tags': json.loads(row['tags']) if row['tags'] else [],
                'is_phrase': bool(row['is_phrase'])
            })

        return results

    def _get_relations_bitmap(self, word_id, relation_type=None):
        """使用位图索引获取关系（快速路径）"""
        if relation_type:
            target_ids = self.bitmaps.get(relation_type, {}).get(word_id, set())
        else:
            target_ids = set()
            for rel_type in self.relation_types:
                target_ids.update(self.bitmaps.get(rel_type, {}).get(word_id, set()))

        # 转换为单词
        cursor = self.conn.cursor()
        placeholders = ','.join([self.placeholder] * len(target_ids))
        if target_ids:
            cursor.execute(f'SELECT id, word FROM words WHERE id IN ({placeholders})', list(target_ids))
            return [{'target_word': row['word'], 'word_id': row['id']} for row in cursor.fetchall()]

        return []

    def get_relations_parallel(self, word, relation_types=None, min_parallel=4):
        """并行查询多种关系类型"""
        if relation_types is None:
            relation_types = self.relation_types

        # 关系类型少时用串行（避免线程开销）
        if len(relation_types) < min_parallel:
            results = {}
            for rel_type in relation_types:
                results[rel_type] = self.get_relations(word, relation_type=rel_type)
            return results

        # 关系类型多时用并行
        results = {}
        with ThreadPoolExecutor(max_workers=min(len(relation_types), 8)) as executor:
            future_to_type = {
                executor.submit(self.get_relations, word, relation_type=rel_type): rel_type
                for rel_type in relation_types
            }

            for future in as_completed(future_to_type):
                rel_type = future_to_type[future]
                try:
                    results[rel_type] = future.result()
                except Exception as e:
                    results[rel_type] = []

        return results

    def search_words(self, query, limit=20):
        """模糊搜索单词"""
        cursor = self.conn.cursor()

        if self.db_type == 'sqlite':
            # SQLite: LIKE 前缀匹配
            cursor.execute(f'''
                SELECT word, pos_list FROM words
                WHERE word LIKE {self.placeholder}
                ORDER BY word
                LIMIT {self.placeholder}
            ''', (f'{query}%', limit))

        elif self.db_type == 'postgresql':
            # PostgreSQL: ILIKE 前缀匹配（不区分大小写）
            cursor.execute(f'''
                SELECT word, pos_list FROM words
                WHERE word ILIKE {self.placeholder}
                ORDER BY word
                LIMIT {self.placeholder}
            ''', (f'{query}%', limit))

        results = []
        for row in cursor.fetchall():
            pos_list = json.loads(row['pos_list']) if row['pos_list'] else []
            results.append({
                'word': row['word'],
                'pos_list': pos_list
            })

        return results

    def get_word_network(self, word, depth=1, max_nodes=100):
        """获取单词的完整网络（用于可视化）"""
        nodes = set()
        edges = []

        queue = [(word.lower(), 0)]
        visited = set()

        while queue and len(nodes) < max_nodes:
            current_word, current_depth = queue.pop(0)

            if current_word in visited:
                continue
            visited.add(current_word)
            nodes.add(current_word)

            if current_depth >= depth:
                continue

            relations = self.get_relations(current_word)

            for rel in relations:
                target = rel['target_word'].lower()
                edges.append({
                    'source': current_word,
                    'target': target,
                    'relation_type': rel['relation_type'],
                    'is_phrase': rel['is_phrase']
                })

                if target not in visited and len(nodes) < max_nodes:
                    queue.append((target, current_depth + 1))

        return {
            'nodes': list(nodes),
            'edges': edges
        }

    def query_intersection(self, word1, word2, relation_type='synonym'):
        """使用位图索引查询两个单词的关系交集"""
        word_id1 = self.get_word_id(word1)
        word_id2 = self.get_word_id(word2)

        if not word_id1 or not word_id2:
            return []

        set1 = self.bitmaps.get(relation_type, {}).get(word_id1, set())
        set2 = self.bitmaps.get(relation_type, {}).get(word_id2, set())

        intersection = set1 & set2

        cursor = self.conn.cursor()
        placeholders = ','.join([self.placeholder] * len(intersection))
        if intersection:
            cursor.execute(f'SELECT word FROM words WHERE id IN ({placeholders})', list(intersection))
            return [row['word'] for row in cursor.fetchall()]

        return []

    def close(self):
        """关闭数据库连接"""
        self.conn.close()


def main():
    """测试查询接口"""
    import argparse

    parser = argparse.ArgumentParser(description='词汇大网络数据库查询接口 v1.1（多数据库后端）')
    parser.add_argument('--db-type', choices=['sqlite', 'postgresql'], default='sqlite', help='数据库类型')
    parser.add_argument('--db-path', default='./data/unified_db/vocabulary.db',
                        help='SQLite 数据库文件路径（默认现役主库；V11.76 之前是已废弃的 ./data/vocabulary.db）')
    parser.add_argument('--db-host', default='localhost', help='PostgreSQL 主机')
    parser.add_argument('--db-port', type=int, default=5432, help='PostgreSQL 端口')
    parser.add_argument('--db-user', default='postgres', help='PostgreSQL 用户名')
    parser.add_argument('--db-password', default='', help='PostgreSQL 密码')
    parser.add_argument('--db-name', default='vocabulary', help='PostgreSQL 数据库名')
    parser.add_argument('--bitmap', default=None, help='位图索引文件路径')
    parser.add_argument('--word', default='happy', help='要查询的单词')
    args = parser.parse_args()

    if args.db_type == 'sqlite':
        query = VocabularyDBQueryMulti('sqlite', bitmap_path=args.bitmap, db_path=args.db_path)
    else:
        query = VocabularyDBQueryMulti(
            'postgresql',
            bitmap_path=args.bitmap,
            host=args.db_host,
            port=args.db_port,
            user=args.db_user,
            password=args.db_password,
            dbname=args.db_name
        )

    print()
    print(f"{'='*70}")
    print(f"🔍 查询单词: {args.word}")
    print(f"{'='*70}")

    # 1. 单词详情
    start = time.time()
    detail = query.get_word_detail(args.word)
    elapsed = time.time() - start
    if detail:
        print(f"📌 单词详情（耗时: {elapsed*1000:.1f}ms）")
        print(f"  词性: {', '.join(detail['pos_list'])}")
        if detail['pronunciation']:
            print(f"  音标: {', '.join(detail['pronunciation'][:3])}")
        print(f"  定义数: {len(detail['definitions'])}")
        print(f"  例句数: {len(detail['examples'])}")
    else:
        print("  ❌ 未找到单词")

    # 2. 并行查询所有关系
    print()
    start = time.time()
    all_relations = query.get_relations_parallel(args.word)
    elapsed = time.time() - start
    print(f"📌 所有关系（并行查询，耗时: {elapsed*1000:.1f}ms）")
    for rel_type, rels in sorted(all_relations.items()):
        if rels:
            print(f"  {rel_type}: {len(rels)} 个")

    # 3. 模糊搜索
    print()
    start = time.time()
    search_results = query.search_words(args.word[:4], limit=5)
    elapsed = time.time() - start
    print(f"📌 模糊搜索 '{args.word[:4]}'（耗时: {elapsed*1000:.1f}ms）")
    for r in search_results:
        print(f"  - {r['word']}")

    query.close()


if __name__ == '__main__':
    main()
