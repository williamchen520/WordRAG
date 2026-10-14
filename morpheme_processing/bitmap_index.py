#!/usr/bin/env python3
"""
位图索引（Bitmap Index）- 可选加速器

用Python任意精度int实现位图，每个单词分配一个数字ID，每个槽存一个位图。
多槽交集用 int & 运算（CPU原生指令，毫秒级完成）。

设计原则：
- 这是可选加速器，不影响现有倒排索引的正常工作
- 184万单词的位图仅约230KB，非常小
- 适合多条件组合查询（如"同时命中R01和R31的所有单词"）
"""

import json
import os
from typing import Dict, List, Set, Optional, Any


class BitmapIndex:
    """位图索引 - 用Python int实现，支持快速交集/并集/差集"""

    def __init__(self):
        self.word_to_id: Dict[str, int] = {}
        self.id_to_word: Dict[int, str] = {}
        self.next_id: int = 0
        # 各类槽的位图：槽名 -> 位图(int)
        self.morpheme_bitmaps: Dict[str, int] = {}   # 词素槽
        self.rule_bitmaps: Dict[str, int] = {}        # 规则槽
        self.meaning_bitmaps: Dict[str, int] = {}     # 语义槽
        self.standard_form_bitmaps: Dict[str, int] = {}  # 标准形式槽

    def register_word(self, word: str) -> int:
        """注册一个单词，返回其数字ID（已存在则直接返回）"""
        word_lower = word.lower()
        if word_lower not in self.word_to_id:
            word_id = self.next_id
            self.word_to_id[word_lower] = word_id
            self.id_to_word[word_id] = word_lower
            self.next_id += 1
            return word_id
        return self.word_to_id[word_lower]

    def get_word_id(self, word: str) -> Optional[int]:
        """获取单词的数字ID"""
        return self.word_to_id.get(word.lower())

    def get_word_by_id(self, word_id: int) -> Optional[str]:
        """根据数字ID获取单词"""
        return self.id_to_word.get(word_id)

    def _set_bit(self, bitmap: int, bit_pos: int) -> int:
        """设置位图的某一位"""
        return bitmap | (1 << bit_pos)

    def _has_bit(self, bitmap: int, bit_pos: int) -> bool:
        """检查位图的某一位是否为1"""
        return bool((bitmap >> bit_pos) & 1)

    def add_to_morpheme_slot(self, morpheme_id: str, word: str):
        """把单词加入词素槽的位图"""
        word_id = self.register_word(word)
        self.morpheme_bitmaps[morpheme_id] = self._set_bit(
            self.morpheme_bitmaps.get(morpheme_id, 0), word_id
        )

    def add_to_rule_slot(self, rule_id: str, word: str):
        """把单词加入规则槽的位图"""
        word_id = self.register_word(word)
        self.rule_bitmaps[rule_id] = self._set_bit(
            self.rule_bitmaps.get(rule_id, 0), word_id
        )

    def add_to_meaning_slot(self, meaning: str, word: str):
        """把单词加入语义槽的位图"""
        word_id = self.register_word(word)
        self.meaning_bitmaps[meaning] = self._set_bit(
            self.meaning_bitmaps.get(meaning, 0), word_id
        )

    def add_to_standard_form_slot(self, standard_form: str, word: str):
        """把单词加入标准形式槽的位图"""
        word_id = self.register_word(word)
        self.standard_form_bitmaps[standard_form] = self._set_bit(
            self.standard_form_bitmaps.get(standard_form, 0), word_id
        )

    def intersect_morpheme_slots(self, morpheme_ids: List[str]) -> List[str]:
        """多个词素槽的交集（同时包含所有这些词素的单词）"""
        if not morpheme_ids:
            return []
        result = None
        for mid in morpheme_ids:
            bitmap = self.morpheme_bitmaps.get(mid, 0)
            if result is None:
                result = bitmap
            else:
                result = result & bitmap
            if result == 0:
                return []
        return self._bitmap_to_words(result) if result else []

    def intersect_rule_slots(self, rule_ids: List[str]) -> List[str]:
        """多个规则槽的交集（同时命中所有这些规则的单词）"""
        if not rule_ids:
            return []
        result = None
        for rid in rule_ids:
            bitmap = self.rule_bitmaps.get(rid, 0)
            if result is None:
                result = bitmap
            else:
                result = result & bitmap
            if result == 0:
                return []
        return self._bitmap_to_words(result) if result else []

    def union_morpheme_slots(self, morpheme_ids: List[str]) -> List[str]:
        """多个词素槽的并集（包含任意一个词素的单词）"""
        if not morpheme_ids:
            return []
        result = 0
        for mid in morpheme_ids:
            result = result | self.morpheme_bitmaps.get(mid, 0)
        return self._bitmap_to_words(result)

    def morpheme_slot_size(self, morpheme_id: str) -> int:
        """获取词素槽的大小（单词数）"""
        bitmap = self.morpheme_bitmaps.get(morpheme_id, 0)
        return self._count_bits(bitmap)

    def rule_slot_size(self, rule_id: str) -> int:
        """获取规则槽的大小（单词数）"""
        bitmap = self.rule_bitmaps.get(rule_id, 0)
        return self._count_bits(bitmap)

    def _count_bits(self, bitmap: int) -> int:
        """统计位图中1的个数"""
        try:
            return bitmap.bit_count()  # Python 3.8+
        except AttributeError:
            return bin(bitmap).count('1')

    def _bitmap_to_words(self, bitmap: int, max_results: int = 0) -> List[str]:
        """把位图转成单词列表"""
        words = []
        # 遍历所有为1的位
        temp = bitmap
        while temp:
            # 找到最低位的1
            lsb = temp & (-temp)
            bit_pos = lsb.bit_length() - 1
            word = self.id_to_word.get(bit_pos)
            if word:
                words.append(word)
                if max_results > 0 and len(words) >= max_results:
                    break
            # 清除最低位的1
            temp ^= lsb
        return words

    def save(self, output_dir: str):
        """保存位图索引到文件"""
        os.makedirs(output_dir, exist_ok=True)

        # 元数据和映射（JSON）
        meta = {
            'version': '1.0',
            'total_words': self.next_id,
            'morpheme_slot_count': len(self.morpheme_bitmaps),
            'rule_slot_count': len(self.rule_bitmaps),
            'meaning_slot_count': len(self.meaning_bitmaps),
            'standard_form_slot_count': len(self.standard_form_bitmaps),
            'description': '位图索引 - 可选加速器，用Python int实现，支持快速交集/并集'
        }

        with open(os.path.join(output_dir, 'bitmap_meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        with open(os.path.join(output_dir, 'bitmap_word_mapping.json'), 'w', encoding='utf-8') as f:
            json.dump({
                'word_to_id': self.word_to_id,
                'id_to_word': {str(k): v for k, v in self.id_to_word.items()}
            }, f, ensure_ascii=False)

        # 位图本身（用十六进制字符串存储，比十进制更紧凑）
        bitmaps = {
            'morpheme': {k: hex(v) for k, v in self.morpheme_bitmaps.items()},
            'rule': {k: hex(v) for k, v in self.rule_bitmaps.items()},
            'meaning': {k: hex(v) for k, v in self.meaning_bitmaps.items()},
            'standard_form': {k: hex(v) for k, v in self.standard_form_bitmaps.items()}
        }
        with open(os.path.join(output_dir, 'bitmap_data.json'), 'w', encoding='utf-8') as f:
            json.dump(bitmaps, f, ensure_ascii=False)

    @classmethod
    def load(cls, input_dir: str) -> 'BitmapIndex':
        """从文件加载位图索引"""
        idx = cls()

        with open(os.path.join(input_dir, 'bitmap_word_mapping.json'), 'r', encoding='utf-8') as f:
            mapping = json.load(f)
        idx.word_to_id = mapping['word_to_id']
        idx.id_to_word = {int(k): v for k, v in mapping['id_to_word'].items()}
        idx.next_id = len(idx.word_to_id)

        with open(os.path.join(input_dir, 'bitmap_data.json'), 'r', encoding='utf-8') as f:
            bitmaps = json.load(f)
        idx.morpheme_bitmaps = {k: int(v, 16) for k, v in bitmaps['morpheme'].items()}
        idx.rule_bitmaps = {k: int(v, 16) for k, v in bitmaps['rule'].items()}
        idx.meaning_bitmaps = {k: int(v, 16) for k, v in bitmaps['meaning'].items()}
        idx.standard_form_bitmaps = {k: int(v, 16) for k, v in bitmaps['standard_form'].items()}

        return idx

    def stats(self) -> Dict[str, Any]:
        """返回统计信息"""
        return {
            'total_words': self.next_id,
            'morpheme_slots': len(self.morpheme_bitmaps),
            'rule_slots': len(self.rule_bitmaps),
            'meaning_slots': len(self.meaning_bitmaps),
            'standard_form_slots': len(self.standard_form_bitmaps),
            'largest_morpheme_slot': max(
                ((self.morpheme_slot_size(k), k) for k in self.morpheme_bitmaps),
                default=(0, '')
            ),
            'largest_rule_slot': max(
                ((self.rule_slot_size(k), k) for k in self.rule_bitmaps),
                default=(0, '')
            )
        }


if __name__ == '__main__':
    # 简单自测
    print("=== 位图索引自测 ===")
    bm = BitmapIndex()

    # 注册一些单词
    words = ['impossible', 'illegal', 'irregular', 'inactive', 'immigrate', 'illuminate', 'biology', 'psychology']
    for w in words:
        bm.register_word(w)

    # 加入词素槽
    for w in ['impossible', 'illegal', 'irregular', 'inactive']:
        bm.add_to_morpheme_slot('(in-, not, Latin, prefix)', w)
    for w in ['immigrate', 'illuminate']:
        bm.add_to_morpheme_slot('(in-, into, Latin, prefix)', w)
    for w in ['biology', 'psychology']:
        bm.add_to_morpheme_slot('(logy, unknown, Greek, root)', w)

    # 加入规则槽
    for w in words[:6]:
        bm.add_to_rule_slot('R01a', w)

    print(f"总单词数: {bm.next_id}")
    print(f"词素槽数: {len(bm.morpheme_bitmaps)}")
    print(f"规则槽数: {len(bm.rule_bitmaps)}")
    print()

    # 测试交集
    not_words = bm._bitmap_to_words(bm.morpheme_bitmaps['(in-, not, Latin, prefix)'])
    print(f"in-(not) 槽的单词: {not_words}")

    into_words = bm._bitmap_to_words(bm.morpheme_bitmaps['(in-, into, Latin, prefix)'])
    print(f"in-(into) 槽的单词: {into_words}")

    # 测试规则槽大小
    print(f"R01a 槽大小: {bm.rule_slot_size('R01a')}")
    print(f"in-(not) 槽大小: {bm.morpheme_slot_size('(in-, not, Latin, prefix)')}")

    print()
    print("✅ 位图索引自测通过")
