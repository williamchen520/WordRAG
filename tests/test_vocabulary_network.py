#!/usr/bin/env python3
"""
词汇大网络查询测试器 v1.0
测试三大形态学网络索引的查询效果
"""

import json
import argparse
import os


class VocabularyNetworkQuerier:
    """词汇大网络查询器"""

    def __init__(self, index_dir):
        self.index_dir = index_dir
        self.inflection = None
        self.derivation = None
        self.morphophonology = None
        self.semantic = None
        self.metadata = None

    def load_indexes(self):
        """加载所有索引"""
        print(f"[加载] 正在加载词汇大网络索引: {self.index_dir}")

        # 屈折形态学索引
        with open(f'{self.index_dir}/inflection_index.json', 'r', encoding='utf-8') as f:
            self.inflection = json.load(f)
        print(f"[加载] 屈折形态学: {len(self.inflection['forward']):,} 原形, {len(self.inflection['inverse']):,} 屈折形式")

        # 派生形态学索引
        with open(f'{self.index_dir}/derivation_index.json', 'r', encoding='utf-8') as f:
            self.derivation = json.load(f)
        print(f"[加载] 派生形态学: {len(self.derivation['forward']):,} 原词, {len(self.derivation['inverse']):,} 派生词")

        # 形态音位学索引
        with open(f'{self.index_dir}/morphophonology_index.json', 'r', encoding='utf-8') as f:
            self.morphophonology = json.load(f)
        print(f"[加载] 形态音位学: {len(self.morphophonology['forward']):,} 单词, {len(self.morphophonology['inverse']):,} 词素")

        # 语义关系索引
        with open(f'{self.index_dir}/semantic_index.json', 'r', encoding='utf-8') as f:
            self.semantic = json.load(f)
        print(f"[加载] 语义关系: 同义词 {len(self.semantic['synonym']):,}, 反义词 {len(self.semantic['antonym']):,}, 相关词 {len(self.semantic['related']):,}, 上位词 {len(self.semantic.get('hypernym', {})):,}, 下位词 {len(self.semantic.get('hyponym', {})):,}, 部分词 {len(self.semantic.get('meronym', {})):,}, 并列词 {len(self.semantic.get('coordinate', {})):,}")

        # 单词元数据索引
        with open(f'{self.index_dir}/word_metadata_index.json', 'r', encoding='utf-8') as f:
            self.metadata = json.load(f)
        print(f"[加载] 单词元数据: {len(self.metadata):,} 单词")

        print("[加载] 完成！")
        print()

    def query_word(self, word):
        """查询单词的完整信息"""
        word_lower = word.lower()

        print(f"{'='*70}")
        print(f"🔍 查询单词: {word}")
        print(f"{'='*70}")

        # 1. 单词元数据（解释界面）
        print(f"📌 第1步：单词元数据（解释界面）")
        if word_lower in self.metadata:
            meta = self.metadata[word_lower]
            # 显示所有词性
            pos_list = meta.get('pos_list', [])
            if pos_list:
                print(f"  词性: {', '.join(pos_list)}")
            else:
                print(f"  词性: {meta.get('primary_pos', '未知')}")

            if meta.get('pronunciation'):
                print(f"  音标: {', '.join(meta['pronunciation'][:3])}")
            if meta.get('definitions'):
                print(f"  定义（前5个）:")
                for i, d in enumerate(meta['definitions'][:5]):
                    if isinstance(d, dict):
                        pos_tag = f"[{d.get('pos', '')}] " if d.get('pos') else ''
                        print(f"    {i+1}. {pos_tag}{d.get('text', '')[:100]}...")
                    else:
                        print(f"    {i+1}. {d[:100]}...")
            if meta.get('examples'):
                print(f"  例句（前2个）:")
                for i, e in enumerate(meta['examples'][:2]):
                    print(f"    {i+1}. {e[:100]}...")
            if meta.get('etymology_text'):
                print(f"  词源: {meta['etymology_text'][:150]}...")
        else:
            print(f"  ❌ 未找到元数据")
        print()

        # 2. 屈折形态学（视图界面）
        print(f"📌 第2步：屈折形态学（时态、复数、比较级）")
        if word_lower in self.inflection['forward']:
            forms = self.inflection['forward'][word_lower]
            print(f"  原形 -> 屈折形式（{len(forms)} 个）:")
            for f in forms[:10]:
                print(f"    {f['form']:20s} tags: {f['tags']}")
        elif word_lower in self.inflection['inverse']:
            lemmas = self.inflection['inverse'][word_lower]
            print(f"  屈折形式 -> 原形（{len(lemmas)} 个）:")
            for l in lemmas[:10]:
                print(f"    {l['lemma']:20s} tags: {l['tags']}")
        else:
            print(f"  ❌ 未找到屈折变化")
        print()

        # 3. 派生形态学（视图界面）
        print(f"📌 第3步：派生形态学（派生词）")
        if word_lower in self.derivation['forward']:
            derived = self.derivation['forward'][word_lower]
            print(f"  原词 -> 派生词（{len(derived)} 个）:")
            for d in derived[:15]:
                print(f"    {d}")
        elif word_lower in self.derivation['inverse']:
            sources = self.derivation['inverse'][word_lower]
            print(f"  派生词 -> 原词（{len(sources)} 个）:")
            for s in sources[:10]:
                print(f"    {s}")
        else:
            print(f"  ❌ 未找到派生关系")
        print()

        # 4. 形态音位学（视图界面）
        print(f"📌 第4步：形态音位学（前缀、后缀、词根）")
        has_morpho = False

        # 正向：单词 -> 词素
        if word_lower in self.morphophonology['forward']:
            morphemes = self.morphophonology['forward'][word_lower]
            print(f"  单词 -> 词素（{len(morphemes)} 个）:")
            for m in morphemes[:10]:
                print(f"    {m['morpheme']:20s} type: {m['type']}")
            has_morpho = True

        # 反向：词素 -> 包含该词素的单词
        if word_lower in self.morphophonology['inverse']:
            words = self.morphophonology['inverse'][word_lower]
            print(f"  词素 -> 包含该词素的单词（{len(words)} 个）:")
            for w in words[:15]:
                print(f"    {w['word']:20s} type: {w['type']}")
            has_morpho = True

        if not has_morpho:
            print(f"  ❌ 未找到词素关系")
        print()

        # 5. 语义关系（视图界面）
        print(f"📌 第5步：语义关系（同义词、反义词、相关词、上下位词等）")
        if word_lower in self.semantic['synonym']:
            syns = self.semantic['synonym'][word_lower]
            print(f"  同义词（{len(syns)} 个）: {', '.join(syns[:10])}")
        else:
            print(f"  同义词: 无")

        if word_lower in self.semantic['antonym']:
            ants = self.semantic['antonym'][word_lower]
            print(f"  反义词（{len(ants)} 个）: {', '.join(ants[:10])}")
        else:
            print(f"  反义词: 无")

        if word_lower in self.semantic['related']:
            rels = self.semantic['related'][word_lower]
            print(f"  相关词（{len(rels)} 个）: {', '.join(rels[:10])}")
        else:
            print(f"  相关词: 无")

        if word_lower in self.semantic['hypernym']:
            hypers = self.semantic['hypernym'][word_lower]
            print(f"  上位词（更泛的词，{len(hypers)} 个）: {', '.join(hypers[:10])}")
        else:
            print(f"  上位词: 无")

        if word_lower in self.semantic['hyponym']:
            hypos = self.semantic['hyponym'][word_lower]
            print(f"  下位词（更具体的词，{len(hypos)} 个）: {', '.join(hypos[:10])}")
        else:
            print(f"  下位词: 无")

        if word_lower in self.semantic['meronym']:
            meros = self.semantic['meronym'][word_lower]
            print(f"  部分词（组成部分，{len(meros)} 个）: {', '.join(meros[:10])}")
        else:
            print(f"  部分词: 无")

        if word_lower in self.semantic['coordinate']:
            coords = self.semantic['coordinate'][word_lower]
            print(f"  并列词（同级词，{len(coords)} 个）: {', '.join(coords[:10])}")
        else:
            print(f"  并列词: 无")

        print()
        print(f"{'='*70}")
        print(f"✅ 查询完成: '{word}'")
        print(f"{'='*70}")
        print()


def main():
    parser = argparse.ArgumentParser(description='词汇大网络查询测试器 v1.0')
    parser.add_argument('--index-dir', required=True, help='索引目录')
    parser.add_argument('--word', required=True, help='要查询的单词')
    args = parser.parse_args()

    querier = VocabularyNetworkQuerier(args.index_dir)
    querier.load_indexes()
    querier.query_word(args.word)


if __name__ == '__main__':
    main()
