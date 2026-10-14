#!/usr/bin/env python3
"""
词汇大网络数据库测试脚本 v1.0
验证功能和性能：单词详情、关系查询、并行搜索、模糊搜索、位图索引
"""

import json
import time
import argparse
from vocabulary_db_query import VocabularyDBQuery


def test_word_detail(query, word):
    """测试单词详情查询"""
    print(f"{'='*70}")
    print(f"📌 测试1: 单词详情查询 - '{word}'")
    print(f"{'='*70}")

    start = time.time()
    detail = query.get_word_detail(word)
    elapsed = time.time() - start

    if detail:
        print(f"  ✅ 查询成功（耗时: {elapsed*1000:.1f}ms）")
        print(f"  词性: {', '.join(detail['pos_list'])}")
        if detail['pronunciation']:
            print(f"  音标: {', '.join(detail['pronunciation'][:3])}")
        print(f"  定义数: {len(detail['definitions'])}")
        if detail['definitions']:
            for i, d in enumerate(detail['definitions'][:3]):
                pos_tag = f"[{d['pos']}] " if d['pos'] else ''
                print(f"    {i+1}. {pos_tag}{d['definition'][:80]}...")
        print(f"  例句数: {len(detail['examples'])}")
        if detail['examples']:
            for i, e in enumerate(detail['examples'][:2]):
                print(f"    {i+1}. {e[:80]}...")
        if detail['etymology_text']:
            print(f"  词源: {detail['etymology_text'][:100]}...")
    else:
        print(f"  ❌ 未找到单词")

    print()
    return elapsed


def test_relations_serial(query, word):
    """测试串行关系查询"""
    print(f"{'='*70}")
    print(f"📌 测试2: 串行关系查询 - '{word}'")
    print(f"{'='*70}")

    relation_types = ['inflection', 'derivation', 'synonym', 'antonym', 'hypernym', 'hyponym']

    start = time.time()
    all_relations = {}
    for rel_type in relation_types:
        rels = query.get_relations(word, relation_type=rel_type)
        all_relations[rel_type] = rels
    elapsed = time.time() - start

    print(f"  ✅ 串行查询完成（耗时: {elapsed*1000:.1f}ms）")
    total = 0
    for rel_type, rels in all_relations.items():
        if rels:
            print(f"  {rel_type}: {len(rels)} 个")
            for r in rels[:2]:
                phrase_tag = " [短语]" if r['is_phrase'] else ""
                print(f"    - {r['target_word']}{phrase_tag}")
            total += len(rels)
    print(f"  总计: {total} 个关系")

    print()
    return elapsed


def test_relations_parallel(query, word):
    """测试并行关系查询"""
    print(f"{'='*70}")
    print(f"📌 测试3: 并行关系查询 - '{word}'")
    print(f"{'='*70}")

    relation_types = ['inflection', 'derivation', 'synonym', 'antonym', 'hypernym', 'hyponym']

    start = time.time()
    all_relations = query.get_relations_parallel(word, relation_types=relation_types)
    elapsed = time.time() - start

    print(f"  ✅ 并行查询完成（耗时: {elapsed*1000:.1f}ms）")
    total = 0
    for rel_type, rels in sorted(all_relations.items()):
        if rels:
            print(f"  {rel_type}: {len(rels)} 个")
            total += len(rels)
    print(f"  总计: {total} 个关系")

    print()
    return elapsed


def test_bitmap_query(query, word):
    """测试位图索引查询"""
    print(f"{'='*70}")
    print(f"📌 测试4: 位图索引查询 - '{word}'")
    print(f"{'='*70}")

    if not query.bitmaps:
        print("  ⚠️  未加载位图索引，跳过测试")
        print()
        return None

    # 测试同义词查询
    start = time.time()
    synonyms = query.get_relations(word, relation_type='synonym', use_bitmap=True)
    elapsed_bitmap = time.time() - start

    start = time.time()
    synonyms_db = query.get_relations(word, relation_type='synonym', use_bitmap=False)
    elapsed_db = time.time() - start

    print(f"  ✅ 位图查询完成")
    print(f"  位图索引耗时: {elapsed_bitmap*1000:.1f}ms")
    print(f"  数据库查询耗时: {elapsed_db*1000:.1f}ms")
    print(f"  加速比: {elapsed_db/elapsed_bitmap:.1f}x" if elapsed_bitmap > 0 else "  加速比: N/A")
    print(f"  找到 {len(synonyms)} 个同义词（位图）vs {len(synonyms_db)} 个（数据库）")

    print()
    return elapsed_bitmap


def test_fuzzy_search(query, keyword):
    """测试模糊搜索"""
    print(f"{'='*70}")
    print(f"📌 测试5: 模糊搜索 - '{keyword}'")
    print(f"{'='*70}")

    start = time.time()
    results = query.search_words(keyword, limit=10)
    elapsed = time.time() - start

    print(f"  ✅ 搜索完成（耗时: {elapsed*1000:.1f}ms）")
    print(f"  找到 {len(results)} 个匹配:")
    for r in results:
        pos_str = ', '.join(r['pos_list'][:3]) if r['pos_list'] else ''
        print(f"    - {r['word']} ({pos_str})")

    print()
    return elapsed


def test_word_network(query, word):
    """测试单词网络查询（用于可视化）"""
    print(f"{'='*70}")
    print(f"📌 测试6: 单词网络查询 - '{word}'")
    print(f"{'='*70}")

    start = time.time()
    network = query.get_word_network(word, depth=1, max_nodes=50)
    elapsed = time.time() - start

    print(f"  ✅ 网络查询完成（耗时: {elapsed*1000:.1f}ms）")
    print(f"  节点数: {len(network['nodes'])}")
    print(f"  边数: {len(network['edges'])}")

    # 按关系类型统计
    from collections import Counter
    edge_types = Counter(e['relation_type'] for e in network['edges'])
    print(f"  关系类型分布:")
    for rel_type, count in edge_types.most_common():
        print(f"    {rel_type}: {count}")

    print()
    return elapsed


def test_performance_comparison(query, words):
    """性能对比测试"""
    print(f"{'='*70}")
    print(f"📌 测试7: 性能对比（多单词平均）")
    print(f"{'='*70}")

    # 串行查询
    serial_times = []
    for word in words:
        start = time.time()
        for rel_type in ['inflection', 'derivation', 'synonym', 'antonym']:
            query.get_relations(word, relation_type=rel_type)
        serial_times.append(time.time() - start)

    # 并行查询
    parallel_times = []
    for word in words:
        start = time.time()
        query.get_relations_parallel(word, relation_types=['inflection', 'derivation', 'synonym', 'antonym'])
        parallel_times.append(time.time() - start)

    avg_serial = sum(serial_times) / len(serial_times) * 1000
    avg_parallel = sum(parallel_times) / len(parallel_times) * 1000

    print(f"  测试单词: {', '.join(words)}")
    print(f"  串行查询平均耗时: {avg_serial:.1f}ms")
    print(f"  并行查询平均耗时: {avg_parallel:.1f}ms")
    print(f"  并行加速比: {avg_serial/avg_parallel:.1f}x" if avg_parallel > 0 else "  并行加速比: N/A")

    print()
    return avg_serial, avg_parallel


def main():
    parser = argparse.ArgumentParser(description='词汇大网络数据库测试脚本 v1.0')
    parser.add_argument('--db', required=True, help='数据库文件路径')
    parser.add_argument('--bitmap', default=None, help='位图索引文件路径')
    parser.add_argument('--word', default='happy', help='测试单词')
    args = parser.parse_args()

    print(f"连接数据库: {args.db}")
    if args.bitmap:
        print(f"加载位图索引: {args.bitmap}")
    print()

    query = VocabularyDBQuery(args.db, args.bitmap)

    # 运行所有测试
    test_word_detail(query, args.word)
    serial_time = test_relations_serial(query, args.word)
    parallel_time = test_relations_parallel(query, args.word)
    test_bitmap_query(query, args.word)
    test_fuzzy_search(query, args.word[:4])
    test_word_network(query, args.word)

    # 性能对比
    test_words = ['happy', 'go', 'dog', 'tree', 'impossible']
    test_performance_comparison(query, test_words)

    # 总结
    print(f"{'='*70}")
    print(f"📊 测试总结")
    print(f"{'='*70}")
    print(f"  串行查询耗时: {serial_time*1000:.1f}ms")
    print(f"  并行查询耗时: {parallel_time*1000:.1f}ms")
    print(f"  并行加速比: {serial_time/parallel_time:.1f}x" if parallel_time > 0 else "  并行加速比: N/A")
    print(f"{'='*70}")

    query.close()


if __name__ == '__main__':
    main()
