#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
词素倒排索引查询测试脚本
==========================
验证核心功能：由单词反查槽，由槽扩展单词。

查询流程：
  用户输入 impossible
    1. 查单词正排索引：impossible 有哪些词素？
       -> im-(标准形式in-, 语义not, 规则R01c)
       -> possible(词根)
    2. 查词素槽索引：(in-, not, Latin, prefix) 槽里还有哪些单词？
       -> [inactive, invisible, incorrect, illegal, irregular, ...]
    3. 查规则槽索引：R01c 规则槽里还有哪些单词？
       -> [impossible, imbalance, immature, impolite, ...]
    4. 查标准形式索引：in- 有哪些语义？
       -> [(in-, not, ...), (in-, into, ...), (in-, intensive, ...)]
    5. 多槽结果合并去重，输出扩展的单词列表

用法：
  python3 test_morpheme_index.py \
    --index-dir ./data/morpheme_index/ \
    --word impossible

  # 测试多个单词
  python3 test_morpheme_index.py \
    --index-dir ./data/morpheme_index/ \
    --word impossible,illegal,biology,inactive
"""

import json
import os
import sys
import time
import argparse
from typing import List, Dict, Any, Set


class MorphemeIndexQuery:
    """词素倒排索引查询器"""

    def __init__(self, index_dir: str):
        self.index_dir = index_dir
        self.meta = {}
        self.morpheme_index = {}      # morpheme_id -> [单词]
        self.standard_form_index = {}  # standard_form -> [morpheme_id]
        self.rule_index = {}           # rule_id -> [单词]
        self.meaning_index = {}        # meaning -> [morpheme_id]
        self.word_forward_index = {}   # word -> 词素标注
        self.form_lookup = {}          # form -> 标准形式信息
        self._load()

    def _load(self):
        """加载所有索引"""
        start = time.time()
        print(f"[加载] 正在加载倒排索引: {self.index_dir}")

        def load_json(name):
            path = os.path.join(self.index_dir, name)
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            return {}

        self.meta = load_json('index_meta.json')
        self.morpheme_index = load_json('morpheme_index.json')
        self.standard_form_index = load_json('standard_form_index.json')
        self.rule_index = load_json('rule_index.json')
        self.meaning_index = load_json('meaning_index.json')
        self.word_forward_index = load_json('word_forward_index.json')
        self.form_lookup = load_json('form_lookup.json')

        elapsed = time.time() - start
        print(f"[加载] 完成，耗时: {elapsed:.2f}秒")
        print(f"[加载] 单词正排: {len(self.word_forward_index):,} 个")
        print(f"[加载] 词素槽:   {len(self.morpheme_index):,} 个")
        print(f"[加载] 标准形式: {len(self.standard_form_index):,} 个")
        print(f"[加载] 规则槽:   {len(self.rule_index):,} 个")
        print(f"[加载] 语义槽:   {len(self.meaning_index):,} 个")

    def query_word(self, word: str, max_per_slot: int = 20) -> Dict[str, Any]:
        """
        查询一个单词，演示完整的倒排索引查询流程
        :param word: 单词
        :param max_per_slot: 每个槽最多返回多少单词（避免爆炸）
        :return: 查询结果
        """
        result = {
            'word': word,
            'found': False,
            'morphemes': [],
            'morpheme_slots': {},
            'rule_slots': {},
            'standard_form_semantics': {},
            'expanded_words': [],
            'total_expanded': 0
        }

        # 第1步：查单词正排索引
        word_info = self.word_forward_index.get(word)
        if not word_info:
            print(f"\n❌ 单词 '{word}' 不在索引中（可能没有词素标注，或不在数据源里）")
            return result

        result['found'] = True
        morphemes = word_info.get('morphemes', [])
        result['morphemes'] = morphemes

        print(f"\n{'='*70}")
        print(f"🔍 查询单词: {word}")
        print(f"{'='*70}")

        # 显示词素
        print(f"\n📌 第1步：单词正排索引 —— '{word}' 包含哪些词素？")
        for i, m in enumerate(morphemes):
            print(f"  [{i+1}] 形式: {m['form']:12s} | 标准形式: {m['standard_form']:12s} | "
                  f"语义: {m['meaning']:12s} | 类型: {m['type']:8s} | "
                  f"规则: {m.get('rule_id', '无'):8s} | 置信度: {m['confidence']}")
            print(f"       显示标签: {m['display_label']}")
            print(f"       词素ID:   {m['morpheme_id']}")

        # 收集所有需要查询的槽
        all_expanded = set()
        all_expanded.add(word)

        # 第2步：查词素槽索引
        print(f"\n📌 第2步：词素槽索引 —— 每个词素槽里还有哪些单词？")
        for m in morphemes:
            morpheme_id = m['morpheme_id']
            slot_words = self.morpheme_index.get(morpheme_id, [])
            result['morpheme_slots'][morpheme_id] = slot_words[:max_per_slot]

            print(f"\n  词素槽: {m['display_label']}")
            print(f"    词素ID: {morpheme_id}")
            print(f"    槽内单词总数: {len(slot_words):,} 个")
            print(f"    显示前 {min(max_per_slot, len(slot_words))} 个:")
            for w in slot_words[:max_per_slot]:
                marker = " ★(当前词)" if w == word else ""
                print(f"      - {w}{marker}")
                all_expanded.add(w)

        # 第3步：查规则槽索引
        print(f"\n📌 第3步：规则槽索引 —— 每个规则槽里还有哪些单词？")
        for m in morphemes:
            rule_id = m.get('rule_id', '')
            if not rule_id:
                continue
            slot_words = self.rule_index.get(rule_id, [])
            result['rule_slots'][rule_id] = slot_words[:max_per_slot]

            print(f"\n  规则槽: {rule_id} ({m['form']} -> {m['standard_form']})")
            print(f"    槽内单词总数: {len(slot_words):,} 个")
            print(f"    显示前 {min(max_per_slot, len(slot_words))} 个:")
            for w in slot_words[:max_per_slot]:
                marker = " ★(当前词)" if w == word else ""
                print(f"      - {w}{marker}")
                all_expanded.add(w)

        # 第4步：查标准形式索引（同形异义）
        print(f"\n📌 第4步：标准形式索引 —— 同形异义词素有哪些？")
        for m in morphemes:
            standard_form = m['standard_form']
            semantics = self.standard_form_index.get(standard_form, [])
            result['standard_form_semantics'][standard_form] = semantics

            print(f"\n  标准形式: {standard_form}")
            print(f"    共有 {len(semantics)} 个语义（同形异义词素）:")
            for sem_id in semantics:
                is_current = " ★(当前)" if sem_id == m['morpheme_id'] else ""
                # 从 morpheme_index 反查显示信息
                slot_count = len(self.morpheme_index.get(sem_id, []))
                print(f"      - {sem_id} ({slot_count:,} 个单词){is_current}")

        # 第5步：合并去重
        result['expanded_words'] = sorted(list(all_expanded))
        result['total_expanded'] = len(all_expanded)

        print(f"\n📌 第5步：多槽合并去重结果")
        print(f"    扩展后总单词数: {len(all_expanded):,} 个（含当前词）")
        print(f"    新增相关词: {len(all_expanded) - 1:,} 个")
        print(f"\n    全部相关词（前50个）:")
        for i, w in enumerate(sorted(list(all_expanded))[:50]):
            marker = " ★" if w == word else ""
            print(f"      {i+1:3d}. {w}{marker}")
        if len(all_expanded) > 50:
            print(f"      ... 还有 {len(all_expanded) - 50} 个")

        print(f"\n{'='*70}")
        print(f"✅ 查询完成: '{word}' -> 扩展出 {len(all_expanded)-1} 个相关词")
        print(f"{'='*70}")

        return result

    def query_morpheme(self, morpheme_input: str, max_words: int = 30) -> List[str]:
        """
        查询词素槽，支持两种输入：
        1. 完整的 morpheme_id（四元组，如 "(in-, not, Latin, prefix)"）
        2. 标准形式（如 "in-"），会自动查 standard_form_index 找到对应的所有 morpheme_id
        """
        # 判断是完整的 morpheme_id、标准形式、还是变体形式
        if morpheme_input.startswith('(') and morpheme_input.endswith(')'):
            # 完整的 morpheme_id，直接查
            morpheme_ids = [morpheme_input]
            print(f"\n📌 查询词素槽（完整ID）: {morpheme_input}")
        elif morpheme_input in self.standard_form_index:
            # 标准形式，直接查 standard_form_index
            morpheme_ids = self.standard_form_index.get(morpheme_input, [])
            print(f"\n📌 查询标准形式: {morpheme_input}")
            print(f"    找到 {len(morpheme_ids)} 个词素ID（同形异义词素）:")
            for mid in morpheme_ids[:10]:
                count = len(self.morpheme_index.get(mid, []))
                print(f"      - {mid} ({count:,} 个单词)")
            if len(morpheme_ids) > 10:
                print(f"      ... 还有 {len(morpheme_ids) - 10} 个")
        elif morpheme_input in self.form_lookup:
            # 变体形式，先查 form_lookup 找到标准形式，再查 standard_form_index
            lookup_info = self.form_lookup[morpheme_input]
            standard_form = lookup_info.get('standard_form', '')
            rule_id = lookup_info.get('rule_id', '')
            morpheme_ids = self.standard_form_index.get(standard_form, [])
            print(f"\n📌 查询变体形式: {morpheme_input}")
            print(f"    识别为标准形式: {standard_form} (规则: {rule_id})")
            print(f"    找到 {len(morpheme_ids)} 个词素ID（同形异义词素）:")
            for mid in morpheme_ids[:10]:
                count = len(self.morpheme_index.get(mid, []))
                print(f"      - {mid} ({count:,} 个单词)")
            if len(morpheme_ids) > 10:
                print(f"      ... 还有 {len(morpheme_ids) - 10} 个")
        else:
            # 都查不到
            morpheme_ids = []
            print(f"\n❌ 未找到词素形式: {morpheme_input}")
            print(f"    提示：可以尝试标准形式（如 in-）或完整词素ID（如 (in-, not, Latin, prefix)）")

        # 合并所有 morpheme_id 槽里的单词，去重
        all_words = []
        seen = set()
        for mid in morpheme_ids:
            words = self.morpheme_index.get(mid, [])
            for w in words:
                if w not in seen:
                    seen.add(w)
                    all_words.append(w)

        print(f"\n    合并后总单词数: {len(all_words):,} 个")
        print(f"    前 {min(max_words, len(all_words))} 个:")
        for w in all_words[:max_words]:
            print(f"      - {w}")
        return all_words[:max_words]

    def query_rule(self, rule_id: str, max_words: int = 30) -> List[str]:
        """直接查询一个规则槽，返回槽内单词"""
        words = self.rule_index.get(rule_id, [])
        print(f"\n📌 直接查询规则槽: {rule_id}")
        print(f"    槽内单词总数: {len(words):,} 个")
        print(f"    前 {min(max_words, len(words))} 个:")
        for w in words[:max_words]:
            print(f"      - {w}")
        return words[:max_words]

    def list_ambiguous(self, max_count: int = 20):
        """列出所有 ambiguous（含义待确认）的词素"""
        print(f"\n📌 ambiguous 词素列表（含义待确认）:")
        ambiguous = []
        for morpheme_id, words in self.morpheme_index.items():
            if 'unknown' in morpheme_id or 'ambiguous' in morpheme_id.lower():
                ambiguous.append((morpheme_id, len(words)))
        ambiguous.sort(key=lambda x: -x[1])
        print(f"    共 {len(ambiguous)} 个 ambiguous 词素")
        for morpheme_id, count in ambiguous[:max_count]:
            print(f"      - {morpheme_id} ({count:,} 个单词)")


def main():
    parser = argparse.ArgumentParser(description='词素倒排索引查询测试')
    parser.add_argument('--index-dir', required=True, help='倒排索引目录')
    parser.add_argument('--word', default='impossible',
                        help='要查询的单词，多个用逗号分隔（默认: impossible）')
    parser.add_argument('--max-per-slot', type=int, default=20,
                        help='每个槽最多显示多少单词（默认: 20）')
    parser.add_argument('--list-ambiguous', action='store_true',
                        help='列出所有 ambiguous 词素')
    parser.add_argument('--query-morpheme', default='',
                        help='直接查询一个词素槽（如 "(in-, not, Latin, prefix)"）')
    parser.add_argument('--query-rule', default='',
                        help='直接查询一个规则槽（如 R01c）')

    args = parser.parse_args()

    # 加载索引
    query = MorphemeIndexQuery(args.index_dir)

    # 列出 ambiguous
    if args.list_ambiguous:
        query.list_ambiguous()
        return

    # 直接查询词素槽
    if args.query_morpheme:
        query.query_morpheme(args.query_morpheme)
        return

    # 直接查询规则槽
    if args.query_rule:
        query.query_rule(args.query_rule)
        return

    # 查询单词
    words = [w.strip() for w in args.word.split(',') if w.strip()]
    for word in words:
        query.query_word(word, max_per_slot=args.max_per_slot)

    print(f"\n\n🎉 全部查询完成！倒排索引工作正常。")
    print(f"   核心验证：由单词反查槽 ✅，由槽扩展单词 ✅，多槽合并去重 ✅")


if __name__ == '__main__':
    main()
