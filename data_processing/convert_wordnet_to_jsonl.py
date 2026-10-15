#!/usr/bin/env python3
"""
WordNet 官方数据库 → wordnet.jsonl 转换器

通过 NLTK 读取 WordNet，遍历所有 synset，聚合到 (word, pos) 粒度，
每行一个 JSON 对象。

字段（下游 integrate_wordnet.py / build_unified_index_v2.py 依赖前6个关系字段）：
- word, pos(noun/verb/adjective/adverb), definition, examples
- synonyms        同 synset 的其他 lemma
- antonyms        反义词
- hypernyms       上位词
- hyponyms        下位词
- holonyms        整体词（part/member/substance holonyms 合并）
- meronyms        部分词（part/member/substance meronyms 合并）
- derived_words   派生词（derivationally_related_forms）
- entailments     蕴涵（动词）
- causes          因果（动词）
- verb_groups     动词组
- similar_to      相似形容词
- also_see        参见
- attribute       属性
- topic_domains   主题域
- region_domains  地域域
- usage_domains   用法域
- related_words   兼容字段：also_see + similar_to 的并集（下游 field_mapping 用它生成 related 关系）

用法:
  python convert_wordnet_to_jsonl.py --output ./data/sources/wordnet/wordnet.jsonl
"""

import argparse
import json
import os
import time
from collections import defaultdict

import nltk


POS_MAP = {
    'n': 'noun',
    'v': 'verb',
    'a': 'adjective',
    's': 'adjective',  # satellite adjective 归入形容词
    'r': 'adverb',
}

# 需要单独存列表的关系字段
RELATION_FIELDS = [
    'synonyms', 'antonyms', 'hypernyms', 'hyponyms', 'holonyms', 'meronyms',
    'derived_words', 'entailments', 'causes', 'verb_groups', 'similar_to',
    'also_see', 'attribute', 'topic_domains', 'region_domains', 'usage_domains',
]


def ensure_wordnet_downloaded():
    """确保 WordNet 数据已下载"""
    try:
        from nltk.corpus import wordnet as wn
        wn.synsets('test')
        print("[OK] WordNet 数据已存在")
        return
    except LookupError:
        pass

    print("[下载] 正在通过 NLTK 下载 WordNet...")
    nltk.download('wordnet', quiet=True)
    nltk.download('omw-1.4', quiet=True)
    # 再次验证
    from nltk.corpus import wordnet as wn
    wn.synsets('test')
    print("[OK] WordNet 下载完成")


def synset_lemma_names(synsets):
    """取一组 synset 的所有 lemma 名（去重、小写）"""
    names = []
    seen = set()
    for s in synsets:
        for name in s.lemma_names():
            name = name.lower().replace('_', ' ')
            if name not in seen:
                seen.add(name)
                names.append(name)
    return names


def convert(output_file):
    from nltk.corpus import wordnet as wn

    ensure_wordnet_downloaded()

    def make_entry():
        return {
            'definitions': [],
            'examples': [],
            'relations': defaultdict(list),  # field -> [words]（保持顺序去重）
            'rel_seen': defaultdict(set),
        }

    # 按 (word, pos) 聚合：word -> pos -> 累积器
    agg = defaultdict(lambda: defaultdict(make_entry))

    def add_rel(entry, field, words):
        for w in words:
            w = w.lower().strip()
            if w and w not in entry['rel_seen'][field]:
                entry['rel_seen'][field].add(w)
                entry['relations'][field].append(w)

    all_synsets = list(wn.all_synsets())
    print(f"[遍历] 共 {len(all_synsets):,} 个 synset")

    for syn in all_synsets:
        pos = POS_MAP.get(syn.pos(), syn.pos())
        syn_lemmas = [l for l in syn.lemmas()]
        syn_lemma_names = [l.name().lower().replace('_', ' ') for l in syn_lemmas]

        # 该 synset 的各种关系目标 synset → 词名
        def rel_synsets(*methods):
            result = []
            for m in methods:
                result.extend(getattr(syn, m)())
            return result

        field_synsets = {
            'hypernyms': rel_synsets('hypernyms', 'instance_hypernyms'),
            'hyponyms': rel_synsets('hyponyms', 'instance_hyponyms'),
            'holonyms': rel_synsets('part_holonyms', 'member_holonyms', 'substance_holonyms'),
            'meronyms': rel_synsets('part_meronyms', 'member_meronyms', 'substance_meronyms'),
            'entailments': rel_synsets('entailments'),
            'causes': rel_synsets('causes'),
            'verb_groups': rel_synsets('verb_groups'),
            'similar_to': rel_synsets('similar_tos'),
            'also_see': rel_synsets('also_sees'),
            'attribute': rel_synsets('attributes'),
            'topic_domains': rel_synsets('topic_domains'),
            'region_domains': rel_synsets('region_domains'),
            'usage_domains': rel_synsets('usage_domains'),
        }

        # 预计算每个字段的词名列表（对每个 lemma 共用）
        field_words = {f: synset_lemma_names(ss) for f, ss in field_synsets.items()}

        for lemma in syn_lemmas:
            word = lemma.name().lower().replace('_', ' ')
            if not word:
                continue
            entry = agg[word][pos]

            # 定义与例句
            definition = syn.definition()
            if definition and definition not in entry['definitions']:
                entry['definitions'].append(definition)
            for ex in syn.examples():
                if ex and ex not in entry['examples']:
                    entry['examples'].append(ex)

            # synonyms：同 synset 的其他词
            others = [n for n in syn_lemma_names if n != word]
            add_rel(entry, 'synonyms', others)

            # antonyms：lemma 级反义词
            antonyms = [a.name().lower().replace('_', ' ')
                        for a in lemma.antonyms()]
            add_rel(entry, 'antonyms', antonyms)

            # derived_words：派生形式（lemma 级）
            derived = [d.name().lower().replace('_', ' ')
                       for d in lemma.derivationally_related_forms()]
            add_rel(entry, 'derived_words', derived)

            # synset 级关系
            for field, words in field_words.items():
                words = [w for w in words if w != word]
                add_rel(entry, field, words)

    # 写出 JSONL
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    start = time.time()
    count = 0
    stats = defaultdict(int)

    with open(output_file, 'w', encoding='utf-8') as f:
        for word in sorted(agg.keys()):
            for pos in sorted(agg[word].keys()):
                entry = agg[word][pos]
                relations = entry['relations']

                # 兼容字段：related_words = also_see + similar_to
                related = []
                seen = set()
                for fld in ('also_see', 'similar_to'):
                    for w in relations.get(fld, []):
                        if w not in seen:
                            seen.add(w)
                            related.append(w)

                obj = {
                    'word': word,
                    'pos': pos,
                    'definition': ' | '.join(entry['definitions']),
                    'examples': entry['examples'][:10],
                    'related_words': related,
                }
                for field in RELATION_FIELDS:
                    obj[field] = relations.get(field, [])

                f.write(json.dumps(obj, ensure_ascii=False) + '\n')
                count += 1
                for field in RELATION_FIELDS:
                    if obj[field]:
                        stats[field] += len(obj[field])

    elapsed = time.time() - start
    print()
    print("=" * 60)
    print(f"✅ WordNet → JSONL 转换完成")
    print(f"  输出文件: {output_file}")
    print(f"  文件大小: {os.path.getsize(output_file) / 1024 / 1024:.1f} MB")
    print(f"  词条数（word × pos）: {count:,}")
    print(f"  耗时: {elapsed:.1f}秒")
    print("-" * 60)
    print("  各关系类型词数统计:")
    for field in RELATION_FIELDS + ['related_words']:
        if field in stats:
            print(f"    {field:18s}: {stats[field]:,}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description='WordNet → wordnet.jsonl 转换器')
    parser.add_argument('--output', default='./data/sources/wordnet/wordnet.jsonl',
                        help='输出文件路径')
    args = parser.parse_args()
    convert(args.output)


if __name__ == '__main__':
    main()
