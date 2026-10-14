#!/usr/bin/env python3
"""
统一查询引擎 v3.0（数据库版本，分层联合检索架构）

从 SQLite 数据库查询，不用加载整个 JSON 到内存，查询速度快。

功能：
1. 查询单词元数据（从 words 表）
2. 查询关系（从 relations 表）
3. 查询分类（从 relation_categories 表）
4. 按数据源分组，用各自分类槽展示

用法:
  python3 morpheme/unified_query_engine_db.py \
    --db ./data/unified_db/vocabulary.db \
    --word happy
"""

import argparse
import json
import sqlite3
import sys
import time
from collections import defaultdict


class UnifiedQueryEngineDB:
    """统一查询引擎（数据库版本）"""
    
    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = None
    
    def connect(self):
        """连接数据库"""
        print(f"[连接] 正在连接数据库: {self.db_path}")
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        print(f"[连接] 完成")
    
    def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()
    
    def query_word_metadata(self, word):
        """查询单词的完整元数据（从所有数据源取，合并）"""
        word = word.lower().strip()
        
        result = {
            'word': word,
            'sources': {},
            'merged': {
                'pos_list': [],
                'pronunciation': [],
                'definitions': [],
                'examples': [],
                'etymology_text': '',
            }
        }
        
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM words WHERE word = ?', (word,))
        rows = cursor.fetchall()
        
        for row in rows:
            source = row['source']
            metadata = {
                'source': source,
                'word': row['word'],
                'pos_list': json.loads(row['pos_list']) if row['pos_list'] else [],
                'pronunciation': json.loads(row['pronunciation']) if row['pronunciation'] else [],
                'definitions': json.loads(row['definitions']) if row['definitions'] else [],
                'examples': json.loads(row['examples']) if row['examples'] else [],
                'etymology_text': row['etymology_text'] or '',
                'etymology_detail': json.loads(row['etymology_detail']) if row['etymology_detail'] else {},
                'morphemes': json.loads(row['morphemes']) if row['morphemes'] else [],
                'cognates': json.loads(row['cognates']) if row['cognates'] else [],
            }
            
            result['sources'][source] = metadata
            
            # 合并到 merged
            for pos in metadata['pos_list']:
                if pos not in result['merged']['pos_list']:
                    result['merged']['pos_list'].append(pos)
            
            for p in metadata['pronunciation']:
                if p not in result['merged']['pronunciation']:
                    result['merged']['pronunciation'].append(p)
            
            for d in metadata['definitions']:
                if d not in result['merged']['definitions']:
                    result['merged']['definitions'].append(d)
            
            for e in metadata['examples']:
                if e not in result['merged']['examples']:
                    result['merged']['examples'].append(e)
            
            if not result['merged']['etymology_text'] and metadata['etymology_text']:
                result['merged']['etymology_text'] = metadata['etymology_text']
        
        return result
    
    def query_relations(self, word, relation_types=None):
        """查询单词的关系（扁平结构）"""
        word = word.lower().strip()
        
        cursor = self.conn.cursor()
        
        if relation_types:
            placeholders = ','.join(['?'] * len(relation_types))
            cursor.execute(
                f'SELECT * FROM relations WHERE word = ? AND relation_type IN ({placeholders})',
                [word] + list(relation_types)
            )
        else:
            cursor.execute('SELECT * FROM relations WHERE word = ?', (word,))
        
        rows = cursor.fetchall()
        
        result = defaultdict(list)
        for row in rows:
            rel_type = row['relation_type']
            sources = json.loads(row['sources']) if row['sources'] else []
            refs = json.loads(row['refs']) if row['refs'] else []
            
            result[rel_type].append({
                'target': row['target'],
                'sources': sources,
                'refs': refs,
            })
        
        return dict(result)
    
    def query_relations_by_source(self, word):
        """查询单词的关系，按数据源分组，用各自分类槽展示"""
        word = word.lower().strip()
        
        cursor = self.conn.cursor()
        
        # 查询关系 + 分类
        cursor.execute('''
            SELECT r.id, r.word, r.target, r.relation_type, r.sources,
                   c.source as cat_source, c.category, c.sub_category, c.detail_category, c.extra
            FROM relations r
            LEFT JOIN relation_categories c ON r.id = c.relation_id
            WHERE r.word = ?
            ORDER BY r.id
        ''', (word,))
        
        rows = cursor.fetchall()
        
        # 按数据源分组，每个数据源内按分类槽组织
        result = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
        
        for row in rows:
            sources = json.loads(row['sources']) if row['sources'] else []
            
            # 如果有分类信息，按分类组织
            if row['cat_source']:
                source = row['cat_source']
                cat = row['category'] or '未分类'
                sub_cat = row['sub_category'] or '未分类'
                detail_cat = row['detail_category'] or '未分类'
                
                result[source][cat][sub_cat][detail_cat].append({
                    'target': row['target'],
                    'relation_type': row['relation_type'],
                    'sources': sources,
                })
            else:
                # 没有分类信息，放到"未分类"
                for source in sources:
                    result[source]['未分类']['未分类']['未分类'].append({
                        'target': row['target'],
                        'relation_type': row['relation_type'],
                        'sources': sources,
                    })
        
        return dict(result)
    
    def query_network(self, word, max_depth=1, max_nodes=50):
        """查询单词网络（用于可视化）"""
        word = word.lower().strip()
        
        nodes = set()
        edges = []
        nodes.add(word)
        
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM relations WHERE word = ? LIMIT ?', (word, max_nodes))
        rows = cursor.fetchall()
        
        for row in rows:
            target = row['target']
            if target:
                nodes.add(target)
                edges.append({
                    'source': word,
                    'target': target,
                    'relation_type': row['relation_type'],
                    'sources': json.loads(row['sources']) if row['sources'] else [],
                })
        
        return {
            'nodes': list(nodes),
            'edges': edges,
            'node_count': len(nodes),
            'edge_count': len(edges),
        }
    
    def fuzzy_search(self, prefix, limit=10):
        """模糊搜索（前缀匹配）"""
        prefix = prefix.lower().strip()
        
        cursor = self.conn.cursor()
        cursor.execute(
            'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?',
            (prefix + '%', limit)
        )
        rows = cursor.fetchall()
        
        return [row['word'] for row in rows]
    
    def query_word_full(self, word):
        """查询单词的完整信息"""
        start = time.time()
        result = {
            'word': word,
            'metadata': self.query_word_metadata(word),
            'relations_by_source': self.query_relations_by_source(word),
            'relations_flat': self.query_relations(word),
        }
        result['query_time'] = time.time() - start
        return result


# ============================================================================
# 测试函数
# ============================================================================

def test_query(engine, word):
    """测试查询"""
    print("\n" + "=" * 70)
    print(f"🔍 查询单词: {word}")
    print("=" * 70)
    
    # 1. 单词元数据
    print(f"\n📌 第1步：单词元数据（解释界面）")
    start = time.time()
    metadata = engine.query_word_metadata(word)
    elapsed = time.time() - start
    
    merged = metadata.get('merged', {})
    print(f"  查询耗时: {elapsed*1000:.1f}ms")
    print(f"  数据源: {list(metadata.get('sources', {}).keys())}")
    print(f"  词性: {merged.get('pos_list', [])}")
    print(f"  音标: {merged.get('pronunciation', [])[:3]}")
    print(f"  定义数: {len(merged.get('definitions', []))}")
    for i, d in enumerate(merged.get('definitions', [])[:3]):
        print(f"    {i+1}. [{d.get('pos', '')}] {d.get('text', '')[:80]}...")
    print(f"  例句数: {len(merged.get('examples', []))}")
    for i, e in enumerate(merged.get('examples', [])[:2]):
        print(f"    {i+1}. {e[:80]}...")
    if merged.get('etymology_text'):
        print(f"  词源: {merged['etymology_text'][:100]}...")
    
    # 2. 关系查询（按数据源分组，用各自分类槽展示）
    print(f"\n📌 第2步：关系查询（按数据源分组，用各自分类槽展示）")
    start = time.time()
    relations_by_source = engine.query_relations_by_source(word)
    elapsed = time.time() - start
    
    print(f"  查询耗时: {elapsed*1000:.1f}ms")
    
    total_relations = 0
    for source, cats in relations_by_source.items():
        source_count = 0
        print(f"\n  📚 数据源: {source}")
        for cat, sub_cats in cats.items():
            print(f"    ├─ {cat}")
            for sub_cat, detail_cats in sub_cats.items():
                print(f"    │  ├─ {sub_cat}")
                for detail_cat, rels in detail_cats.items():
                    print(f"    │  │  ├─ {detail_cat} ({len(rels)} 个)")
                    source_count += len(rels)
                    total_relations += len(rels)
                    for r in rels[:3]:
                        print(f"    │  │  │  - {r['target']}")
        print(f"    └─ 小计: {source_count} 个关系")
    
    print(f"\n  总计: {total_relations} 个关系")
    
    # 3. 扁平关系查询
    print(f"\n📌 第3步：扁平关系查询（按关系类型分组）")
    start = time.time()
    relations_flat = engine.query_relations(word)
    elapsed = time.time() - start
    
    print(f"  查询耗时: {elapsed*1000:.1f}ms")
    total_flat = 0
    for rel_type, rels in sorted(relations_flat.items(), key=lambda x: -len(x[1])):
        print(f"  {rel_type:25s}: {len(rels):,} 个")
        total_flat += len(rels)
        for r in rels[:3]:
            sources = r.get('sources', [])
            print(f"    - {r['target']:30s} [来源: {', '.join(sources)}]")
    print(f"  总计: {total_flat:,} 个关系")
    
    # 4. 网络查询
    print(f"\n📌 第4步：单词网络查询")
    start = time.time()
    network = engine.query_network(word, max_depth=1, max_nodes=50)
    elapsed = time.time() - start
    
    print(f"  查询耗时: {elapsed*1000:.1f}ms")
    print(f"  节点数: {network['node_count']}")
    print(f"  边数: {network['edge_count']}")
    
    print("\n" + "=" * 70)
    print(f"✅ 查询完成: '{word}'")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description='统一查询引擎 v3.0（数据库版本）')
    parser.add_argument('--db', required=True, help='数据库文件路径')
    parser.add_argument('--word', help='要查询的单词')
    parser.add_argument('--test', action='store_true', help='运行测试查询')
    
    args = parser.parse_args()
    
    engine = UnifiedQueryEngineDB(args.db)
    engine.connect()
    
    try:
        if args.test:
            for word in ['happy', 'go', 'dog', 'tree', 'impossible']:
                test_query(engine, word)
        elif args.word:
            test_query(engine, args.word)
        else:
            print("❌ 错误：请指定 --word 或 --test")
            sys.exit(1)
    finally:
        engine.close()


if __name__ == '__main__':
    main()
