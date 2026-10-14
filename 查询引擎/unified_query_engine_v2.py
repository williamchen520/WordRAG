#!/usr/bin/env python3
"""
统一查询引擎 v2.0（分层联合检索架构 - 查询层 + 分类槽展示）

在 v1.0 基础上增加：
1. 加载分类索引（category_index.json）
2. 查询时按数据源分组，每个数据源用自己的分类槽展示
3. 增加按分类槽查询的接口

核心原则：
- 按各自词典特点做分类槽，不统一
- 查询时按数据源分组，每个数据源用自己的分类槽展示
- 保留来源信息，用户可以看到每个关系来自哪个数据源、属于哪个分类槽

用法:
  python3 morpheme/unified_query_engine_v2.py \
    --index-dir ./data/unified_index_v2/ \
    --kaikki ./data/sources/kaikki.org-dictionary-English.jsonl \
    --wordnet ./data/sources/wordnet.jsonl \
    --etymology-db ./data/sources/etymology_db.jsonl \
    --word happy
"""

import argparse
import json
import os
import sys
import time
from collections import defaultdict


# ============================================================================
# 数据源适配器（和 v1.0 一样）
# ============================================================================

class BaseAdapter:
    """数据源适配器基类"""
    
    def __init__(self, filepath):
        self.filepath = filepath
        self._line_cache = {}
        self._word_index = None
        self._cache_size = 10000
    
    def _read_line(self, line_num):
        if line_num in self._line_cache:
            return self._line_cache[line_num]
        
        if len(self._line_cache) > self._cache_size:
            keys = list(self._line_cache.keys())[:self._cache_size // 2]
            for k in keys:
                del self._line_cache[k]
        
        try:
            with open(self.filepath, 'r', encoding='utf-8') as f:
                for i, line in enumerate(f, 1):
                    if i == line_num:
                        data = json.loads(line)
                        self._line_cache[line_num] = data
                        return data
        except Exception as e:
            print(f"    ⚠️  读取 {self.filepath} 第 {line_num} 行失败: {e}")
        
        return None
    
    def _build_word_index(self):
        if self._word_index is not None:
            return
        
        print(f"    构建单词索引: {self.filepath}")
        self._word_index = defaultdict(list)
        
        with open(self.filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if word:
                        self._word_index[word].append(line_num)
                except:
                    continue
        
        print(f"    完成，共 {len(self._word_index):,} 个单词")
    
    def get_word_metadata(self, word):
        raise NotImplementedError
    
    def get_relation_details(self, word, target, relation_type, ref):
        raise NotImplementedError


class KaikkiAdapter(BaseAdapter):
    """kaikki.org 数据源适配器"""
    
    def __init__(self, filepath):
        super().__init__(filepath)
        self.source_name = 'kaikki'
    
    def get_word_metadata(self, word):
        self._build_word_index()
        word = word.lower().strip()
        if word not in self._word_index:
            return None
        
        line_nums = self._word_index[word]
        metadata = {
            'source': 'kaikki',
            'word': word,
            'pos_list': [],
            'pronunciation': [],
            'definitions': [],
            'examples': [],
            'etymology_text': '',
        }
        
        for line_num in line_nums[:5]:
            data = self._read_line(line_num)
            if not data:
                continue
            
            pos = data.get('pos', '')
            if pos:
                metadata['pos_list'].append(pos)
            
            sounds = data.get('sounds', [])
            for s in sounds:
                if isinstance(s, dict) and s.get('ipa'):
                    metadata['pronunciation'].append(s['ipa'])
            
            senses = data.get('senses', [])
            for sense in senses[:3]:
                if isinstance(sense, dict):
                    glosses = sense.get('glosses', [])
                    for gloss in glosses[:2]:
                        if gloss:
                            metadata['definitions'].append({'pos': pos, 'text': gloss})
                    examples = sense.get('examples', [])
                    for ex in examples[:2]:
                        if isinstance(ex, dict) and ex.get('text'):
                            metadata['examples'].append(ex['text'])
                        elif isinstance(ex, str):
                            metadata['examples'].append(ex)
            
            if not metadata['etymology_text']:
                metadata['etymology_text'] = data.get('etymology_text', '')
        
        return metadata
    
    def get_relation_details(self, word, target, relation_type, ref):
        line_num = ref.get('line_num') if isinstance(ref, dict) else None
        if not line_num:
            return {}
        data = self._read_line(line_num)
        if not data:
            return {}
        details = {'source': 'kaikki', 'line_num': line_num}
        if relation_type == 'inflection' and isinstance(ref, dict) and ref.get('tags'):
            details['tags'] = ref['tags']
        return details


class WordNetAdapter(BaseAdapter):
    """WordNet 数据源适配器"""
    
    def __init__(self, filepath):
        super().__init__(filepath)
        self.source_name = 'wordnet'
    
    def get_word_metadata(self, word):
        self._build_word_index()
        word = word.lower().strip()
        if word not in self._word_index:
            return None
        
        line_nums = self._word_index[word]
        metadata = {
            'source': 'wordnet',
            'word': word,
            'pos_list': [],
            'definitions': [],
            'examples': [],
        }
        
        for line_num in line_nums[:5]:
            data = self._read_line(line_num)
            if not data:
                continue
            
            pos = data.get('pos', '')
            if pos:
                metadata['pos_list'].append(pos)
            
            definition = data.get('definition', '')
            if definition:
                defs = definition.split(' | ') if ' | ' in definition else [definition]
                for d in defs[:3]:
                    metadata['definitions'].append({'pos': pos, 'text': d.strip()})
            
            examples = data.get('examples', [])
            for ex in examples[:3]:
                if isinstance(ex, str):
                    metadata['examples'].append(ex)
                elif isinstance(ex, dict) and ex.get('text'):
                    metadata['examples'].append(ex['text'])
        
        return metadata
    
    def get_relation_details(self, word, target, relation_type, ref):
        line_num = ref.get('line_num') if isinstance(ref, dict) else None
        if not line_num:
            return {}
        data = self._read_line(line_num)
        if not data:
            return {}
        return {'source': 'wordnet', 'line_num': line_num, 'pos': data.get('pos', '')}


class EtymologyDBAdapter(BaseAdapter):
    """Etymology DB 数据源适配器"""
    
    def __init__(self, filepath):
        super().__init__(filepath)
        self.source_name = 'etymology_db'
    
    def get_word_metadata(self, word):
        self._build_word_index()
        word = word.lower().strip()
        if word not in self._word_index:
            return None
        
        line_nums = self._word_index[word]
        data = self._read_line(line_nums[0])
        if not data:
            return None
        
        etym = data.get('etymology', {})
        return {
            'source': 'etymology_db',
            'word': word,
            'pos': data.get('pos', ''),
            'definition': data.get('definition', ''),
            'etymology_text': etym.get('etymology_text', ''),
            'etymology_type': etym.get('etymology_type', ''),
            'origin_language': etym.get('origin_language', ''),
            'origin_forms': etym.get('origin_forms', []),
            'language_chain': etym.get('language_chain', []),
            'pie_root': etym.get('pie_root', ''),
            'pie_roots': etym.get('pie_roots', []),
            'etymology_chain': etym.get('etymology_chain', []),
            'etymology_relations': etym.get('etymology_relations', []),
            'morphemes': data.get('morphemes', []),
            'cognates': data.get('cognates', []),
        }
    
    def get_relation_details(self, word, target, relation_type, ref):
        line_num = ref.get('line_num') if isinstance(ref, dict) else None
        if not line_num:
            return {}
        data = self._read_line(line_num)
        if not data:
            return {}
        details = {'source': 'etymology_db', 'line_num': line_num}
        if relation_type == 'morphophonology' and isinstance(ref, dict):
            details['morpheme_type'] = ref.get('morpheme_type', '')
            details['source_language'] = ref.get('source_language', '')
        return details


# ============================================================================
# 统一查询引擎 v2.0（带分类槽展示）
# ============================================================================

class UnifiedQueryEngineV2:
    """统一查询引擎 v2.0（带分类槽展示）"""
    
    def __init__(self, index_dir, adapters):
        self.index_dir = index_dir
        self.adapters = adapters
        self.forward_index = None
        self.inverted_index = None
        self.bitmap_index = None
        self.category_index = None
        self.index_meta = None
    
    def load_indexes(self):
        """加载索引（包括分类索引）"""
        print(f"[加载] 正在加载统一索引: {self.index_dir}")
        start = time.time()
        
        # 正向索引
        forward_path = os.path.join(self.index_dir, 'forward_index.json')
        if os.path.exists(forward_path):
            with open(forward_path, 'r', encoding='utf-8') as f:
                self.forward_index = json.load(f)
            print(f"[加载] 正向索引: {len(self.forward_index):,} 个单词")
        
        # 倒排索引
        inverted_path = os.path.join(self.index_dir, 'inverted_index.json')
        if os.path.exists(inverted_path):
            with open(inverted_path, 'r', encoding='utf-8') as f:
                self.inverted_index = json.load(f)
            print(f"[加载] 倒排索引: {len(self.inverted_index):,} 个目标词")
        
        # 位图索引
        bitmap_path = os.path.join(self.index_dir, 'bitmap_index.json')
        if os.path.exists(bitmap_path):
            with open(bitmap_path, 'r', encoding='utf-8') as f:
                self.bitmap_index = json.load(f)
            print(f"[加载] 位图索引: {len(self.bitmap_index)} 种关系类型")
        
        # 分类索引（新增）
        category_path = os.path.join(self.index_dir, 'category_index.json')
        if os.path.exists(category_path):
            with open(category_path, 'r', encoding='utf-8') as f:
                self.category_index = json.load(f)
            # 统计分类槽数量
            total_categories = 0
            for source, cats in self.category_index.items():
                for cat, sub_cats in cats.items():
                    for sub_cat, detail_cats in sub_cats.items():
                        total_categories += len(detail_cats)
            print(f"[加载] 分类索引: {len(self.category_index)} 个数据源，共 {total_categories:,} 个分类槽")
        
        # 索引元数据
        meta_path = os.path.join(self.index_dir, 'index_meta.json')
        if os.path.exists(meta_path):
            with open(meta_path, 'r', encoding='utf-8') as f:
                self.index_meta = json.load(f)
        
        elapsed = time.time() - start
        print(f"[加载] 完成，耗时: {elapsed:.2f}秒")
    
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
        
        for source_name, adapter in self.adapters.items():
            try:
                metadata = adapter.get_word_metadata(word)
                if metadata:
                    result['sources'][source_name] = metadata
                    if 'pos_list' in metadata:
                        for pos in metadata['pos_list']:
                            if pos not in result['merged']['pos_list']:
                                result['merged']['pos_list'].append(pos)
                    if 'pronunciation' in metadata:
                        for p in metadata['pronunciation']:
                            if p not in result['merged']['pronunciation']:
                                result['merged']['pronunciation'].append(p)
                    if 'definitions' in metadata:
                        for d in metadata['definitions']:
                            if d not in result['merged']['definitions']:
                                result['merged']['definitions'].append(d)
                    if 'examples' in metadata:
                        for e in metadata['examples']:
                            if e not in result['merged']['examples']:
                                result['merged']['examples'].append(e)
                    if not result['merged']['etymology_text'] and metadata.get('etymology_text'):
                        result['merged']['etymology_text'] = metadata['etymology_text']
            except Exception as e:
                print(f"    ⚠️  从 {source_name} 获取元数据失败: {e}")
        
        return result
    
    def query_relations_by_source(self, word):
        """查询单词的关系，按数据源分组，每个数据源用自己的分类槽展示"""
        word = word.lower().strip()
        
        if not self.forward_index or word not in self.forward_index:
            return {}
        
        relations = self.forward_index[word]
        
        # 按数据源分组，每个数据源内按分类槽组织
        result = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
        
        for rel in relations:
            for source_info in rel.get('sources', []):
                source = source_info.get('source', '')
                categories = source_info.get('categories', {})
                
                cat = categories.get('category', '未分类')
                sub_cat = categories.get('sub_category', '未分类')
                detail_cat = categories.get('detail_category', '未分类')
                
                result[source][cat][sub_cat][detail_cat].append({
                    'target': rel.get('target', ''),
                    'relation_type': rel.get('relation_type', ''),
                    'ref': source_info.get('ref', {}),
                    'categories': categories,
                })
        
        return dict(result)
    
    def query_relations_flat(self, word, relation_types=None):
        """查询单词的关系（扁平结构，和 v1.0 一样）"""
        word = word.lower().strip()
        if not self.forward_index or word not in self.forward_index:
            return {}
        
        relations = self.forward_index[word]
        result = defaultdict(list)
        
        for rel in relations:
            rel_type = rel.get('relation_type', '')
            if relation_types and rel_type not in relation_types:
                continue
            
            details_by_source = {}
            for source_info in rel.get('sources', []):
                source_name = source_info.get('source', '')
                ref = source_info.get('ref', {})
                if source_name in self.adapters:
                    try:
                        details = self.adapters[source_name].get_relation_details(
                            word, rel.get('target', ''), rel_type, ref
                        )
                        if details:
                            details_by_source[source_name] = details
                    except:
                        pass
            
            result[rel_type].append({
                'target': rel.get('target', ''),
                'sources': [s.get('source', '') for s in rel.get('sources', [])],
                'details': details_by_source,
            })
        
        return dict(result)
    
    def query_word_full(self, word):
        """查询单词的完整信息（元数据 + 按数据源分组的关系）"""
        start = time.time()
        result = {
            'word': word,
            'metadata': self.query_word_metadata(word),
            'relations_by_source': self.query_relations_by_source(word),
            'relations_flat': self.query_relations_flat(word),
        }
        result['query_time'] = time.time() - start
        return result
    
    def query_network(self, word, max_depth=1, max_nodes=50):
        """查询单词网络（用于可视化）"""
        word = word.lower().strip()
        nodes = set()
        edges = []
        nodes.add(word)
        
        if self.forward_index and word in self.forward_index:
            for rel in self.forward_index[word][:max_nodes]:
                target = rel.get('target', '')
                if target:
                    nodes.add(target)
                    edges.append({
                        'source': word,
                        'target': target,
                        'relation_type': rel.get('relation_type', ''),
                        'sources': [s.get('source', '') for s in rel.get('sources', [])],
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
        if not self.forward_index:
            return []
        results = []
        for word in self.forward_index.keys():
            if word.startswith(prefix):
                results.append(word)
                if len(results) >= limit:
                    break
        return results


# ============================================================================
# 测试函数（带分类槽展示）
# ============================================================================

def test_query_v2(engine, word):
    """测试查询 v2（按数据源分组，用各自分类槽展示）"""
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
                    # 显示前3个
                    for r in rels[:3]:
                        print(f"    │  │  │  - {r['target']}")
        print(f"    └─ 小计: {source_count} 个关系")
    
    print(f"\n  总计: {total_relations} 个关系")
    
    # 3. 扁平关系查询（用于对比）
    print(f"\n📌 第3步：扁平关系查询（按关系类型分组）")
    start = time.time()
    relations_flat = engine.query_relations_flat(word)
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
    parser = argparse.ArgumentParser(description='统一查询引擎 v2.0（带分类槽展示）')
    parser.add_argument('--index-dir', required=True, help='统一索引目录')
    parser.add_argument('--kaikki', help='kaikki.org 数据文件')
    parser.add_argument('--wordnet', help='WordNet 数据文件')
    parser.add_argument('--etymology-db', help='Etymology DB 数据文件')
    parser.add_argument('--word', help='要查询的单词')
    parser.add_argument('--test', action='store_true', help='运行测试查询')
    
    args = parser.parse_args()
    
    adapters = {}
    if args.kaikki:
        adapters['kaikki'] = KaikkiAdapter(args.kaikki)
    if args.wordnet:
        adapters['wordnet'] = WordNetAdapter(args.wordnet)
    if args.etymology_db:
        adapters['etymology_db'] = EtymologyDBAdapter(args.etymology_db)
    
    if not adapters:
        print("❌ 错误：至少需要指定一个数据源")
        sys.exit(1)
    
    engine = UnifiedQueryEngineV2(args.index_dir, adapters)
    engine.load_indexes()
    
    if args.test:
        for word in ['happy', 'go', 'dog', 'tree', 'impossible']:
            test_query_v2(engine, word)
    elif args.word:
        test_query_v2(engine, args.word)
    else:
        print("❌ 错误：请指定 --word 或 --test")
        sys.exit(1)


if __name__ == '__main__':
    main()
