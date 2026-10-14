#!/usr/bin/env python3
"""
词汇大网络数据库查询接口 v1.0
支持：单词详情查询、关系查询、模糊搜索、并行搜索、位图索引优化
"""

import json
import sqlite3
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed


class VocabularyDBQuery:
    """词汇大网络数据库查询接口"""

    def __init__(self, db_path, bitmap_path=None):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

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

            # 转换为 set 格式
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
        cursor.execute('SELECT id FROM words WHERE word = ?', (word.lower(),))
        row = cursor.fetchone()
        return row['id'] if row else None

    def get_word_detail(self, word):
        """获取单词详情（元数据、定义、例句、词源）"""
        word_lower = word.lower()
        cursor = self.conn.cursor()

        # 查询单词元数据
        cursor.execute('SELECT * FROM words WHERE word = ?', (word_lower,))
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
        cursor.execute('SELECT pos, definition FROM definitions WHERE word_id = ?', (word_row['id'],))
        for row in cursor.fetchall():
            result['definitions'].append({
                'pos': row['pos'],
                'definition': row['definition']
            })

        # 查询例句
        cursor.execute('SELECT example FROM examples WHERE word_id = ?', (word_row['id'],))
        for row in cursor.fetchall():
            result['examples'].append(row['example'])

        return result

    def get_relations(self, word, relation_type=None, use_bitmap=False):
        """获取单词的关系

        Args:
            word: 单词
            relation_type: 关系类型（None表示所有类型）
            use_bitmap: 是否使用位图索引（更快，但只返回目标单词ID列表）

        Returns:
            关系列表
        """
        word_id = self.get_word_id(word)
        if not word_id:
            return []

        # 使用位图索引（快速路径）
        if use_bitmap:
            return self._get_relations_bitmap(word_id, relation_type)

        # 使用数据库查询
        cursor = self.conn.cursor()

        if relation_type:
            cursor.execute('''
                SELECT r.*, w.word as target_word
                FROM relations r
                JOIN words w ON r.target_word_id = w.id
                WHERE r.word_id = ? AND r.relation_type = ?
                ORDER BY r.is_phrase, r.id
            ''', (word_id, relation_type))
        else:
            cursor.execute('''
                SELECT r.*, w.word as target_word
                FROM relations r
                JOIN words w ON r.target_word_id = w.id
                WHERE r.word_id = ?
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
        """使用位图索引获取关系（快速路径，只返回目标单词列表）"""
        if relation_type:
            target_ids = self.bitmaps.get(relation_type, {}).get(word_id, set())
        else:
            # 合并所有关系类型的位图
            target_ids = set()
            for rel_type in self.relation_types:
                target_ids.update(self.bitmaps.get(rel_type, {}).get(word_id, set()))

        # 转换为单词
        cursor = self.conn.cursor()
        placeholders = ','.join('?' * len(target_ids))
        cursor.execute(f'SELECT id, word FROM words WHERE id IN ({placeholders})', list(target_ids))

        return [{'target_word': row['word'], 'word_id': row['id']} for row in cursor.fetchall()]

    def get_relations_parallel(self, word, relation_types=None, min_parallel=4):
        """并行查询多种关系类型

        Args:
            word: 单词
            relation_types: 关系类型列表（None表示所有类型）
            min_parallel: 最少关系类型数才用并行（少于这个数用串行，避免线程开销）

        Returns:
            {relation_type: [relations]}
        """
        if relation_types is None:
            relation_types = self.relation_types

        # 关系类型少时用串行（避免线程创建和锁竞争开销）
        if len(relation_types) < min_parallel:
            results = {}
            for rel_type in relation_types:
                results[rel_type] = self.get_relations(word, relation_type=rel_type)
            return results

        # 关系类型多时用并行
        results = {}
        with ThreadPoolExecutor(max_workers=min(len(relation_types), 8)) as executor:
            future_to_type = {
                executor.submit(self.get_relations, word, rel_type): rel_type
                for rel_type in relation_types
            }

            for future in as_completed(future_to_type):
                rel_type = future_to_type[future]
                try:
                    results[rel_type] = future.result()
                except Exception as e:
                    results[rel_type] = []

        return results

    def search_words(self, query, limit=20, use_fts=False):
        """模糊搜索单词

        Args:
            query: 搜索关键词
            limit: 返回数量限制
            use_fts: 是否使用全文搜索（默认False，用LIKE前缀匹配更准确）

        Returns:
            匹配的单词列表
        """
        cursor = self.conn.cursor()

        if use_fts:
            # 使用 FTS5 全文搜索（可能不准确）
            cursor.execute('''
                SELECT w.word, w.pos_list
                FROM words_fts f
                JOIN words w ON f.rowid = w.id
                WHERE words_fts MATCH ?
                LIMIT ?
            ''', (f'"{query}"*', limit))
        else:
            # 使用前缀匹配（准确，且能用到索引）
            cursor.execute('''
                SELECT word, pos_list FROM words
                WHERE word LIKE ?
                ORDER BY word
                LIMIT ?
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
        """获取单词的完整网络（用于可视化）

        Args:
            word: 中心单词
            depth: 遍历深度（1=只查直接关系，2=查关系的关系）
            max_nodes: 最大节点数

        Returns:
            {nodes: [...], edges: [...]}
        """
        nodes = set()
        edges = []

        # BFS 遍历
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

            # 查询当前单词的所有关系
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
        """使用位图索引查询两个单词的关系交集

        例如：查询同时是 word1 和 word2 同义词的单词
        """
        word_id1 = self.get_word_id(word1)
        word_id2 = self.get_word_id(word2)

        if not word_id1 or not word_id2:
            return []

        set1 = self.bitmaps.get(relation_type, {}).get(word_id1, set())
        set2 = self.bitmaps.get(relation_type, {}).get(word_id2, set())

        intersection = set1 & set2

        # 转换为单词
        cursor = self.conn.cursor()
        placeholders = ','.join('?' * len(intersection))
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

    parser = argparse.ArgumentParser(description='词汇大网络数据库查询接口 v1.0')
    parser.add_argument('--db', required=True, help='数据库文件路径')
    parser.add_argument('--bitmap', default=None, help='位图索引文件路径')
    parser.add_argument('--word', default='happy', help='要查询的单词')
    args = parser.parse_args()

    print(f"连接数据库: {args.db}")
    query = VocabularyDBQuery(args.db, args.bitmap)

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
        if detail['etymology_text']:
            print(f"  词源: {detail['etymology_text'][:100]}...")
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
            for r in rels[:3]:
                print(f"    - {r['target_word']}")

    # 3. 模糊搜索
    print()
    start = time.time()
    search_results = query.search_words(args.word[:4], limit=5)
    elapsed = time.time() - start
    print(f"📌 模糊搜索 '{args.word[:4]}'（耗时: {elapsed*1000:.1f}ms）")
    for r in search_results:
        print(f"  - {r['word']} ({', '.join(r['pos_list'][:2])})")

    # 4. 位图索引查询
    if args.bitmap:
        print()
        start = time.time()
        bitmap_relations = query.get_relations(args.word, relation_type='synonym', use_bitmap=True)
        elapsed = time.time() - start
        print(f"📌 位图索引查询同义词（耗时: {elapsed*1000:.1f}ms）")
        print(f"  找到 {len(bitmap_relations)} 个同义词")

    query.close()


if __name__ == '__main__':
    main()
