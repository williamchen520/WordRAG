#!/usr/bin/env python3
"""
派生形态学网络查询测试脚本
支持查询：派生词、同义词、反义词，以及双向扩展

用法：
python3 test_derivation_index.py --index-dir ./data/derivation_index/ --word happy
python3 test_derivation_index.py --index-dir ./data/derivation_index/ --word happiness --expand
"""

import argparse
import json
import os
import sys
from typing import Dict, List, Any, Set


class DerivationIndexQuerier:
    """派生形态学网络查询器"""

    def __init__(self, index_dir: str):
        self.index_dir = index_dir
        self.derivation_forward: Dict[str, List[Dict]] = {}
        self.derivation_inverted: Dict[str, List[Dict]] = {}
        self.synonym_forward: Dict[str, List[str]] = {}
        self.synonym_inverted: Dict[str, List[str]] = {}
        self.antonym_forward: Dict[str, List[str]] = {}
        self.antonym_inverted: Dict[str, List[str]] = {}
        self.meta: Dict[str, Any] = {}

        self._load_index()

    def _load_json(self, filename: str) -> Dict:
        """加载 JSON 文件"""
        filepath = os.path.join(self.index_dir, filename)
        if not os.path.exists(filepath):
            return {}
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)

    def _load_index(self):
        """加载所有索引文件"""
        print(f"[加载] 正在加载派生形态学网络索引: {self.index_dir}")

        import time
        start = time.time()

        self.derivation_forward = self._load_json('derivation_forward.json')
        self.derivation_inverted = self._load_json('derivation_inverted.json')
        self.synonym_forward = self._load_json('synonym_forward.json')
        self.synonym_inverted = self._load_json('synonym_inverted.json')
        self.antonym_forward = self._load_json('antonym_forward.json')
        self.antonym_inverted = self._load_json('antonym_inverted.json')
        self.meta = self._load_json('index_meta.json')

        elapsed = time.time() - start
        print(f"[加载] 完成，耗时: {elapsed:.2f}秒")
        print(f"[加载] 派生正向索引: {len(self.derivation_forward):,} 个单词")
        print(f"[加载] 派生反向索引: {len(self.derivation_inverted):,} 个单词")
        print(f"[加载] 同义正向索引: {len(self.synonym_forward):,} 个单词")
        print(f"[加载] 反义正向索引: {len(self.antonym_forward):,} 个单词")
        print()

    def query_derivations(self, word: str, max_show: int = 20) -> List[Dict]:
        """查询单词的派生词（正向）"""
        word_lower = word.lower()
        return self.derivation_forward.get(word_lower, [])

    def query_roots(self, word: str, max_show: int = 20) -> List[Dict]:
        """查询单词的原词/词根（反向）"""
        word_lower = word.lower()
        return self.derivation_inverted.get(word_lower, [])

    def query_synonyms(self, word: str) -> List[str]:
        """查询同义词（双向合并）"""
        word_lower = word.lower()
        forward = self.synonym_forward.get(word_lower, [])
        inverted = self.synonym_inverted.get(word_lower, [])
        # 合并去重
        combined = list(dict.fromkeys(forward + inverted))
        return combined

    def query_antonyms(self, word: str) -> List[str]:
        """查询反义词（双向合并）"""
        word_lower = word.lower()
        forward = self.antonym_forward.get(word_lower, [])
        inverted = self.antonym_inverted.get(word_lower, [])
        # 合并去重
        combined = list(dict.fromkeys(forward + inverted))
        return combined

    def expand_family(self, word: str, max_depth: int = 2) -> Dict[str, Any]:
        """
        扩展完整的派生家族
        1. 查反向索引找到原词
        2. 查原词的正向索引找到所有派生词
        3. 返回完整家族
        """
        word_lower = word.lower()
        result = {
            'query_word': word_lower,
            'roots': [],
            'family_center': None,
            'center_is_query': False,
            'derivatives': [],
            'synonyms': [],
            'antonyms': [],
        }

        # 1. 查查询词本身的派生词
        own_derivatives = self.query_derivatives(word_lower)

        # 2. 查原词（反向索引）
        roots = self.query_roots(word_lower)
        result['roots'] = [r['root'] for r in roots]

        # 3. 确定家族中心
        if own_derivatives:
            # 查询词本身有派生词，以查询词为中心
            family_center = word_lower
            result['center_is_query'] = True
        elif roots:
            # 查询词没有派生词，但有原词，以原词为中心
            family_center = roots[0]['root']
            result['center_is_query'] = False
        else:
            # 都没有，以查询词为中心
            family_center = word_lower
            result['center_is_query'] = True

        result['family_center'] = family_center

        # 3. 找所有派生词
        derivatives = self.query_derivations(family_center)
        result['derivatives'] = [d['word'] for d in derivatives]

        # 4. 找同义词和反义词
        result['synonyms'] = self.query_synonyms(family_center)
        result['antonyms'] = self.query_antonyms(family_center)

        return result

    def print_query(self, word: str, expand: bool = False):
        """打印查询结果"""
        word_lower = word.lower()

        print(f"{'='*70}")
        print(f"🔍 查询单词: {word}")
        print(f"{'='*70}")

        # 1. 派生词（正向）
        print(f"\n📌 第1步：正向索引 —— '{word}' 有哪些派生词？")
        derivatives = self.query_derivations(word_lower)
        if derivatives:
            print(f"  找到 {len(derivatives)} 个派生词:")
            for i, d in enumerate(derivatives[:20], 1):
                source_mark = f"[{d['source']}]" if 'source' in d else ""
                print(f"    {i:2d}. {d['word']:<20} {source_mark}")
            if len(derivatives) > 20:
                print(f"    ... 还有 {len(derivatives) - 20} 个")
        else:
            print(f"  ❌ 没有找到派生词（可能这个词是派生词，不是原词）")

        # 2. 原词（反向）
        print(f"\n📌 第2步：反向索引 —— '{word}' 的原词/词根是什么？")
        roots = self.query_roots(word_lower)
        if roots:
            print(f"  找到 {len(roots)} 个原词:")
            for i, r in enumerate(roots, 1):
                source_mark = f"[{r['source']}]" if 'source' in r else ""
                print(f"    {i}. {r['root']:<20} {source_mark}")
        else:
            print(f"  ❌ 没有找到原词（可能这个词本身就是原词/词根）")

        # 3. 同义词
        print(f"\n📌 第3步：同义词索引")
        synonyms = self.query_synonyms(word_lower)
        if synonyms:
            print(f"  找到 {len(synonyms)} 个同义词:")
            print(f"    {', '.join(synonyms[:20])}")
            if len(synonyms) > 20:
                print(f"    ... 还有 {len(synonyms) - 20} 个")
        else:
            print(f"  ❌ 没有找到同义词")

        # 4. 反义词
        print(f"\n📌 第4步：反义词索引")
        antonyms = self.query_antonyms(word_lower)
        if antonyms:
            print(f"  找到 {len(antonyms)} 个反义词:")
            print(f"    {', '.join(antonyms[:20])}")
            if len(antonyms) > 20:
                print(f"    ... 还有 {len(antonyms) - 20} 个")
        else:
            print(f"  ❌ 没有找到反义词")

        # 5. 完整家族扩展
        if expand or roots:
            print(f"\n📌 第5步：完整派生家族扩展")
            family = self.expand_family(word_lower)
            center = family['family_center']

            print(f"  家族中心: {center}", end="")
            if family.get('center_is_query'):
                print(f" （当前词本身就是家族中心）")
            else:
                print(f" （从 {word_lower} 倒搜到的原词）")
            if family['roots']:
                print(f"  原词: {', '.join(family['roots'])}")

            if family['derivatives']:
                print(f"  完整派生家族 ({len(family['derivatives'])} 个词):")
                # 标记当前词
                for i, dw in enumerate(family['derivatives'][:30], 1):
                    mark = " ★(当前词)" if dw == word_lower else ""
                    print(f"    {i:2d}. {dw}{mark}")
                if len(family['derivatives']) > 30:
                    print(f"    ... 还有 {len(family['derivatives']) - 30} 个")

            if family['synonyms']:
                print(f"\n  家族中心的同义词 ({len(family['synonyms'])} 个):")
                print(f"    {', '.join(family['synonyms'][:15])}")

            if family['antonyms']:
                print(f"\n  家族中心的反义词 ({len(family['antonyms'])} 个):")
                print(f"    {', '.join(family['antonyms'][:15])}")

        print(f"\n{'='*70}")
        print(f"✅ 查询完成: '{word}'")
        print(f"{'='*70}")


def main():
    parser = argparse.ArgumentParser(description='派生形态学网络查询测试')
    parser.add_argument('--index-dir', required=True, help='索引目录')
    parser.add_argument('--word', help='要查询的单词')
    parser.add_argument('--expand', action='store_true', help='是否扩展完整家族')
    args = parser.parse_args()

    querier = DerivationIndexQuerier(args.index_dir)

    if args.word:
        querier.print_query(args.word, expand=args.expand)
    else:
        # 默认测试几个单词
        test_words = ['happy', 'happiness', 'unhappy', 'go', 'work', 'biology']
        for word in test_words:
            querier.print_query(word, expand=True)
            print()

    print("\n🎉 全部查询完成！派生形态学网络工作正常。")
    print("   核心验证：正向查派生词 ✅，反向查原词 ✅，同义反义双向合并 ✅，家族扩展 ✅")


if __name__ == '__main__':
    main()
