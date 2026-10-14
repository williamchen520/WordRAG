#!/usr/bin/env python3
"""
统计数据库中每个单词的分类标签数量，找出最多的单词，并分析交集

使用方法：
    python3 统计单词分类标签.py <数据库路径>

示例：
    python3 统计单词分类标签.py ./data/unified_db/vocabulary.db
"""

import sqlite3
import json
import sys
from collections import defaultdict, Counter

def get_word_categories(conn, word_id, word):
    """获取一个单词的所有分类标签"""
    cursor = conn.cursor()
    categories = set()
    
    # 1. 获取这个单词作为源词的所有关系的分类标签
    cursor.execute('''
        SELECT DISTINCT rc.category, rc.sub_category, rc.detail_category
        FROM relations r
        JOIN relation_categories rc ON r.id = rc.relation_id
        WHERE r.word_id = ?
    ''', (word_id,))
    
    for row in cursor.fetchall():
        cat, sub_cat, detail_cat = row
        if cat:
            categories.add(f"rel:{cat}")
        if sub_cat:
            categories.add(f"rel:{cat}/{sub_cat}")
        if detail_cat:
            categories.add(f"rel:{cat}/{sub_cat}/{detail_cat}")
    
    # 2. 获取这个单词作为目标词的所有关系的分类标签
    cursor.execute('''
        SELECT DISTINCT rc.category, rc.sub_category, rc.detail_category
        FROM relations r
        JOIN relation_categories rc ON r.id = rc.relation_id
        WHERE r.target_word_id = ?
    ''', (word_id,))
    
    for row in cursor.fetchall():
        cat, sub_cat, detail_cat = row
        if cat:
            categories.add(f"rel_target:{cat}")
        if sub_cat:
            categories.add(f"rel_target:{cat}/{sub_cat}")
    
    # 3. 获取这个单词包含的词素类型
    cursor.execute('''
        SELECT DISTINCT m.type, m.sub_type, m.detail_type
        FROM word_morphemes wm
        JOIN morphemes m ON wm.morpheme_id = m.id
        WHERE wm.word_id = ?
    ''', (word_id,))
    
    for row in cursor.fetchall():
        mtype, msubtype, mdetail = row
        if mtype:
            categories.add(f"morpheme:{mtype}")
        if msubtype:
            categories.add(f"morpheme:{mtype}/{msubtype}")
        if mdetail:
            categories.add(f"morpheme:{mtype}/{msubtype}/{mdetail}")
    
    # 4. 获取关系类型（relations表的relation_type字段）
    cursor.execute('''
        SELECT DISTINCT relation_type
        FROM relations
        WHERE word_id = ? OR target_word_id = ?
    ''', (word_id, word_id))
    
    for row in cursor.fetchall():
        rel_type = row[0]
        if rel_type:
            categories.add(f"relation_type:{rel_type}")
    
    return categories

def main():
    if len(sys.argv) < 2:
        print("使用方法: python3 统计单词分类标签.py <数据库路径>")
        print("示例: python3 统计单词分类标签.py ./data/unified_db/vocabulary.db")
        sys.exit(1)
    
    db_path = sys.argv[1]
    print(f"连接数据库: {db_path}")
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 获取所有单词
    print("获取所有单词...")
    cursor.execute('SELECT id, word FROM words ORDER BY id')
    words = cursor.fetchall()
    print(f"总单词数: {len(words):,}")
    
    # 统计每个单词的分类标签
    print("\n统计每个单词的分类标签...")
    word_categories = {}
    word_category_count = {}
    
    for i, (word_id, word) in enumerate(words):
        if i % 10000 == 0:
            print(f"  处理进度: {i:,}/{len(words):,}")
        
        categories = get_word_categories(conn, word_id, word)
        word_categories[word] = categories
        word_category_count[word] = len(categories)
    
    # 按分类标签数量排序
    sorted_words = sorted(word_category_count.items(), key=lambda x: x[1], reverse=True)
    
    # 输出前50个
    print("\n" + "="*80)
    print("分类标签最多的前50个单词")
    print("="*80)
    for i, (word, count) in enumerate(sorted_words[:50], 1):
        print(f"\n{i}. {word} - {count} 个分类标签")
        cats = sorted(word_categories[word])
        # 只显示前20个
        for cat in cats[:20]:
            print(f"   - {cat}")
        if len(cats) > 20:
            print(f"   ... 还有 {len(cats)-20} 个")
    
    # 分析前10个单词的交集
    print("\n" + "="*80)
    print("前10个单词的分类标签交集分析")
    print("="*80)
    
    top10_words = [w for w, c in sorted_words[:10]]
    top10_categories = [word_categories[w] for w in top10_words]
    
    # 计算所有交集
    all_intersection = set.intersection(*top10_categories)
    print(f"\n前10个单词的共同分类标签（交集）: {len(all_intersection)} 个")
    for cat in sorted(all_intersection):
        print(f"   - {cat}")
    
    # 计算并集
    all_union = set.union(*top10_categories)
    print(f"\n前10个单词的所有分类标签（并集）: {len(all_union)} 个")
    
    # 统计每个分类标签出现在多少个前10单词中
    category_frequency = Counter()
    for cats in top10_categories:
        for cat in cats:
            category_frequency[cat] += 1
    
    print(f"\n分类标签出现频率（前30个）:")
    for cat, freq in category_frequency.most_common(30):
        print(f"   {freq}/10 - {cat}")
    
    # 推荐的 few shot 单词
    print("\n" + "="*80)
    print("推荐的 few shot 单词（8个，覆盖最多分类标签 + 不同类型）")
    print("="*80)
    
    # 选择策略：
    # 1. 前3个分类标签最多的单词
    # 2. 再选5个和前面交集较小但分类标签也多的单词，增加覆盖度
    
    recommended = []
    selected_categories = set()
    
    # 先选分类标签最多的
    for word, count in sorted_words[:20]:
        if len(recommended) >= 8:
            break
        # 计算这个单词和已选单词的新增分类标签
        new_categories = word_categories[word] - selected_categories
        # 如果新增分类标签多，或者是前3个，就选
        if len(recommended) < 3 or len(new_categories) > 5:
            recommended.append((word, count, len(new_categories)))
            selected_categories.update(word_categories[word])
    
    print(f"\n推荐的8个单词（总共覆盖 {len(selected_categories)} 个不同分类标签）:")
    for i, (word, count, new_count) in enumerate(recommended, 1):
        print(f"\n{i}. {word}")
        print(f"   分类标签数: {count}")
        print(f"   新增分类标签: {new_count}")
        cats = sorted(word_categories[word])
        print(f"   分类标签（前15个）:")
        for cat in cats[:15]:
            print(f"      - {cat}")
        if len(cats) > 15:
            print(f"      ... 还有 {len(cats)-15} 个")
    
    # 保存结果到文件
    output_file = "单词分类标签统计结果.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("单词分类标签统计结果\n")
        f.write("="*80 + "\n\n")
        f.write(f"数据库: {db_path}\n")
        f.write(f"总单词数: {len(words):,}\n\n")
        
        f.write("分类标签最多的前100个单词:\n")
        f.write("-"*80 + "\n")
        for i, (word, count) in enumerate(sorted_words[:100], 1):
            f.write(f"{i}. {word} - {count} 个分类标签\n")
            cats = sorted(word_categories[word])
            for cat in cats[:10]:
                f.write(f"   - {cat}\n")
            if len(cats) > 10:
                f.write(f"   ... 还有 {len(cats)-10} 个\n")
            f.write("\n")
        
        f.write("\n推荐的 few shot 单词:\n")
        f.write("-"*80 + "\n")
        for i, (word, count, new_count) in enumerate(recommended, 1):
            f.write(f"{i}. {word} - {count} 个分类标签\n")
    
    print(f"\n结果已保存到: {output_file}")
    
    conn.close()

if __name__ == '__main__':
    main()
