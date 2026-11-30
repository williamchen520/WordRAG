#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
前置词源路由器 (Semantic Router)
================================
职责：给每个词素判定 meaning/language/type，区分同形异义词素。
核心原则：形态规则只管拼写变形，语义归属靠词源溯源。

五层判定优先级（逐层降级）：
  第1层：词典结构化标注（最可靠）
    - wiktionary prefix模板第4参数（如 "not", "into"）
    - etymology-db 词素本身的词源记录
  第2层：词源文本关键词匹配
    - 从 etymology_text 提取 not/into/again/down 等关键词
  第3层：词干词性二次验证（启发式辅助）
    - 形容词词干 -> 否定前缀
    - 动词/名词词干 -> 方向前缀
    - 特例白名单直接标记
  第4层：高频同形异义词素人工表
    - 20-30个常见词素的语义列表 + 例词匹配
  第5层：保守兜底
    - 标记为 ambiguous，不合并，单独显示

输出格式：
  {
    "form": "im-",
    "standard_form": "in-",
    "meaning": "not",
    "language": "Latin",
    "type": "prefix",
    "confidence": "high",        # high/medium/low/ambiguous
    "confidence_layer": 1,        # 命中第几层
    "rule_id": "R01c",            # 形态规则ID
    "rule_group": "R01",
    "morpheme_id": "(in-, not, Latin, prefix)",  # 四元组唯一标识
    "display_label": "in-（不，拉丁语）"
  }
"""

import json
import os
import re
from typing import List, Dict, Any, Optional, Tuple


# WO-25：`on` / `to` / `in` 这类短关键词必须按**独立词**匹配。
# 旧实现 `kw in context` 会把 `Proto-Indo-European` 里的 `to`、`dictionary` 里的
# `on` 全算成命中；实测抽 2 万词，旧命中 114,787、词边界命中 37,342。
_BOUNDARY_CACHE = {}


def _word_boundary_re(keyword):
    """两侧都不是 ASCII 字母 —— 比 `\\b` 更适合带连字符的词缀（`un-`）。

    词缀关键词自己带连字符时，那一侧不要求边界：`un-` 要能命中 `un-happy`，
    `-ness` 要能命中 `happiness`（前者由调用方 rstripe 后使用）。
    """
    rx = _BOUNDARY_CACHE.get(keyword)
    if rx is None:
        left = '' if keyword.startswith('-') else r'(?<![A-Za-z])'
        right = '' if keyword.endswith('-') else r'(?![A-Za-z])'
        rx = re.compile(r'%s%s%s' % (left, re.escape(keyword), right))
        _BOUNDARY_CACHE[keyword] = rx
    return rx


def _has_keyword(context_lower, context, keyword):
    if keyword.isascii():
        return _word_boundary_re(keyword).search(context_lower) is not None
    return keyword in context


# ============ 已知语义白名单 ============
# 这些是常见的、合法的词素语义，不在此列表中的"长单词"会被怀疑是噪声
KNOWN_SEMANTIC_WHITELIST = {
    'not', 'into', 'intensive', 'again', 'back', 'down', 'together',
    'under', 'against', 'to', 'out', 'apart', 'remove', 'reverse',
    'hand', 'foot', 'child', 'agent', 'comparative', 'iterative',
    'male_human', 'female_human', 'kill', 'eat', 'speak', 'write',
    'read', 'see', 'hear', 'feel', 'think', 'know', 'love', 'hate',
    'good', 'bad', 'big', 'small', 'new', 'old', 'high', 'low',
    'first', 'last', 'one', 'two', 'three', 'many', 'few', 'all',
    'none', 'self', 'other', 'same', 'different', 'true', 'false',
    'positive', 'negative', 'active', 'passive', 'cause', 'become',
    'make', 'do', 'go', 'come', 'give', 'take', 'put', 'get',
    'of', 'in', 'on', 'at', 'by', 'for', 'with', 'from', 'about',
    'before', 'after', 'between', 'among', 'through', 'across',
    'beyond', 'behind', 'beside', 'near', 'far', 'up', 'off',
    'over', 'under', 'above', 'below', 'inside', 'outside',
    'within', 'without', 'along', 'around', 'against', 'towards',
    'forward', 'backward', 'upward', 'downward', 'inward', 'outward',
    'north', 'south', 'east', 'west', 'left', 'right', 'middle',
    'center', 'edge', 'top', 'bottom', 'front', 'back', 'side',
    'water', 'fire', 'earth', 'air', 'sun', 'moon', 'star', 'sky',
    'day', 'night', 'year', 'time', 'life', 'death', 'birth', 'blood',
    'bone', 'flesh', 'skin', 'hair', 'eye', 'ear', 'nose', 'mouth',
    'tooth', 'tongue', 'head', 'heart', 'mind', 'soul', 'body',
    'god', 'man', 'woman', 'people', 'nation', 'city', 'land',
    'sea', 'river', 'mountain', 'forest', 'field', 'road', 'way',
    'word', 'name', 'book', 'letter', 'number', 'law', 'rule',
    'war', 'peace', 'work', 'play', 'food', 'drink', 'sleep',
    'unknown'
}

# ============ 常见单词后缀模式 ============
# 如果 meaning 以这些后缀结尾，且不在白名单里，就怀疑是单词形式（噪声）
WORD_SUFFIX_PATTERNS = [
    'tion', 'sion', 'ment', 'ness', 'able', 'ible', 'al', 'ous',
    'ive', 'ing', 'ed', 'er', 'or', 'ist', 'ism', 'ity', 'ty',
    'ence', 'ance', 'ure', 'age', 'dom', 'ship', 'hood', 'ful',
    'less', 'ly', 'ward', 'wise', 'fy', 'ize', 'ise', 'ate',
    'en', 'ify', 'esque', 'ish', 'like', 'proof', 'worthy',
    'mania', 'phobia', 'phile', 'philia', 'genesis', 'genic',
    'trophic', 'tropism', 'meter', 'metry', 'graph', 'graphy',
    'logy', 'logist', 'cracy', 'crat', 'archy', 'itis', 'ectomy',
    'stomy', 'tomy', 'scopy', 'scope', 'some', 'th', 'nd', 'rd'
]


# ============ 第2层：词源文本关键词表 ============
SEMANTIC_KEYWORDS = {
    'not': {
        'keywords': ['not', 'opposite', 'negative', 'without', 'lack of', 'un-', 'non-'],
        'keywords_cn': ['不', '非', '无', '否定', '相反', '缺乏'],
        'meaning': 'not',
        'meaning_cn': '不'
    },
    'into': {
        'keywords': ['into', 'within', 'towards', 'inward', 'enter', 'on', 'upon'],
        'keywords_cn': ['向内', '进入', '在...内', '朝向', '在...上'],
        'meaning': 'into',
        'meaning_cn': '向内'
    },
    'intensive': {
        'keywords': ['intensive', 'emphatic', 'thoroughly', 'completely', 'intensify'],
        'keywords_cn': ['强调', '加强', '彻底', '完全'],
        'meaning': 'intensive',
        'meaning_cn': '强调'
    },
    'again': {
        'keywords': ['again', 'back', 'repeat', 'return', 're-'],
        'keywords_cn': ['再', '重新', '回', '反复', '返回'],
        'meaning': 'again',
        'meaning_cn': '再'
    },
    'down': {
        'keywords': ['down', 'away', 'off', 'remove', 'de-'],
        'keywords_cn': ['向下', '去除', '离开', '下降'],
        'meaning': 'down',
        'meaning_cn': '向下'
    },
    'together': {
        'keywords': ['together', 'with', 'com-', 'con-', 'syn-'],
        'keywords_cn': ['一起', '共同', '和'],
        'meaning': 'together',
        'meaning_cn': '共同'
    },
    'under': {
        'keywords': ['under', 'below', 'sub-'],
        'keywords_cn': ['在...下', '低于', '下面'],
        'meaning': 'under',
        'meaning_cn': '在下'
    },
    'against': {
        'keywords': ['against', 'ob-', 'opposite'],
        'keywords_cn': ['反对', '对抗', '相对'],
        'meaning': 'against',
        'meaning_cn': '反对'
    },
    'to': {
        'keywords': ['to', 'toward', 'ad-'],
        'keywords_cn': ['向', '朝', '到'],
        'meaning': 'to',
        'meaning_cn': '朝向'
    },
    'out': {
        'keywords': ['out', 'ex-', 'e-', 'ef-'],
        'keywords_cn': ['出', '外', '向外'],
        'meaning': 'out',
        'meaning_cn': '向外'
    },
    'apart': {
        'keywords': ['apart', 'dis-', 'dif-', 'di-'],
        'keywords_cn': ['分开', '分离', '否定'],
        'meaning': 'apart',
        'meaning_cn': '分离'
    }
}


# ============ 第4层：高频同形异义词素人工表 ============
HIGH_FREQUENCY_AMBIGUOUS_MORPHEMES = {
    'in-': [
        {'meaning': 'not', 'language': 'Latin', 'type': 'prefix',
         'examples': ['inactive', 'invisible', 'incorrect', 'illegal', 'impossible', 'irregular']},
        {'meaning': 'into', 'language': 'Latin', 'type': 'prefix',
         'examples': ['input', 'insert', 'intake', 'illuminate', 'immigrate', 'irrupt']},
        {'meaning': 'intensive', 'language': 'Latin', 'type': 'prefix',
         'examples': ['inflate', 'intoxicate', 'invigorate', 'inflame']}
    ],
    're-': [
        {'meaning': 'again', 'language': 'Latin', 'type': 'prefix',
         'examples': ['redo', 'rebuild', 'return', 'review', 'repeat']},
        {'meaning': 'back', 'language': 'Latin', 'type': 'prefix',
         'examples': ['reflect', 'recede', 'retreat', 'revert', 'retract']},
        {'meaning': 'intensive', 'language': 'Latin', 'type': 'prefix',
         'examples': ['refine', 'relent', 'rejoice']}
    ],
    'un-': [
        {'meaning': 'not', 'language': 'Germanic', 'type': 'prefix',
         'examples': ['unhappy', 'unable', 'unclear', 'unfair']},
        {'meaning': 'reverse', 'language': 'Germanic', 'type': 'prefix',
         'examples': ['undo', 'unlock', 'unpack', 'unwrap']}
    ],
    'dis-': [
        {'meaning': 'not', 'language': 'Latin', 'type': 'prefix',
         'examples': ['disagree', 'disappear', 'dislike', 'dishonest']},
        {'meaning': 'apart', 'language': 'Latin', 'type': 'prefix',
         'examples': ['disconnect', 'disperse', 'dissolve', 'distract']}
    ],
    'de-': [
        {'meaning': 'down', 'language': 'Latin', 'type': 'prefix',
         'examples': ['decrease', 'decline', 'descend', 'depress']},
        {'meaning': 'remove', 'language': 'Latin', 'type': 'prefix',
         'examples': ['deforest', 'debug', 'decode', 'deactivate']},
        {'meaning': 'intensive', 'language': 'Latin', 'type': 'prefix',
         'examples': ['declare', 'declaim', 'defy']}
    ],
    'a-': [
        {'meaning': 'not', 'language': 'Greek', 'type': 'prefix',
         'examples': ['atypical', 'amoral', 'asexual', 'atheist']},
        {'meaning': 'on', 'language': 'Germanic', 'type': 'prefix',
         'examples': ['aboard', 'aside', 'away', 'afoot']},
        {'meaning': 'intensive', 'language': 'Latin', 'type': 'prefix',
         'examples': ['arise', 'awake', 'await']}
    ],
    'man': [
        {'meaning': 'hand', 'language': 'Latin', 'type': 'root',
         'examples': ['manual', 'manuscript', 'manufacture', 'manage', 'manicure']},
        {'meaning': 'male_human', 'language': 'Germanic', 'type': 'root',
         'examples': ['manly', 'manhood', 'mankind', 'sportsman', 'chairman']}
    ],
    'ped': [
        {'meaning': 'foot', 'language': 'Latin', 'type': 'root',
         'examples': ['pedal', 'pedestrian', 'centipede', 'expedite', 'impede']},
        {'meaning': 'child', 'language': 'Greek', 'type': 'root',
         'examples': ['pediatric', 'pedagogy', 'encyclopedia', 'pedophile']}
    ],
    '-er': [
        {'meaning': 'agent', 'language': 'Germanic', 'type': 'suffix',
         'examples': ['teacher', 'writer', 'driver', 'worker']},
        {'meaning': 'comparative', 'language': 'Germanic', 'type': 'suffix',
         'examples': ['bigger', 'faster', 'stronger', 'older']},
        {'meaning': 'iterative', 'language': 'Germanic', 'type': 'suffix',
         'examples': ['chatter', 'glitter', 'flutter', 'whisper']}
    ]
}


# ============ 第3层：特例白名单（已知容易错的，直接硬编码） ============
EXCEPTION_WHITELIST = {
    'inflame': {'prefix_meaning': 'intensive', 'note': 'flame是名词，但in-是强调义（使进入燃烧状态）'},
    'insult': {'prefix_meaning': 'into', 'note': 'sult是动词词根（跳），in-是方向义（跳向→侮辱）'},
    'inspire': {'prefix_meaning': 'into', 'note': 'spire是动词词根（吹），in-是方向义（吹入→激励）'},
    'invalid': {'prefix_meaning': 'not', 'note': 'valid是形容词，in-是否定义'},
    'invaluable': {'prefix_meaning': 'not', 'note': 'valuable是形容词，in-是否定义（无价的，注意语义特殊）'},
    'illuminate': {'prefix_meaning': 'into', 'note': 'lumin是词根（光），in-是方向义（向内发光→照亮）'},
    'immigrate': {'prefix_meaning': 'into', 'note': 'migrate是动词（迁移），in-是方向义（向内迁移）'},
    'impossible': {'prefix_meaning': 'not', 'note': 'possible是形容词，in-是否定义'},
    'irregular': {'prefix_meaning': 'not', 'note': 'regular是形容词，in-是否定义'},
    'illegal': {'prefix_meaning': 'not', 'note': 'legal是形容词，in-是否定义'}
}


class SemanticRouter:
    """前置词源路由器 - 给词素判定语义，区分同形异义词素"""

    def __init__(self, variant_rules_path: Optional[str] = None):
        self.variant_lookup = {}
        self.rule_set_version = "unknown"  # 规则集版本号，防止规则迭代时数据混乱
        if variant_rules_path:
            self._load_variant_rules(variant_rules_path)

    def _load_variant_rules(self, path: str):
        """加载变体表，构建变体查找索引"""
        with open(path, 'r', encoding='utf-8') as f:
            rules = json.load(f)
        # 读取规则集版本号
        self.rule_set_version = rules.get('rule_set_version', rules.get('version', 'unknown'))
        for category_name, category in rules.get('categories', {}).items():
            for rule_name, rule in category.get('rules', {}).items():
                if 'variants' in rule:
                    for variant_form, variant_info in rule['variants'].items():
                        self.variant_lookup[variant_form] = {
                            'standard_form': rule['standard_form'],
                            'sub_rule': variant_info.get('sub_rule', ''),
                            'rule_group': rule.get('rule_group', ''),
                            'language': rule.get('language', ''),
                            'type': rule.get('type', '')
                        }

    def resolve(self, morpheme: Dict[str, Any], word_record: Optional[Dict] = None,
                stem_pos: Optional[str] = None) -> Dict[str, Any]:
        """
        给一个词素判定语义
        :param morpheme: 提取器输出的词素
        :param word_record: 完整的单词记录（用于查词源文本等）
        :param stem_pos: 词干词性（用于第3层验证）
        :return: 带语义标注的词素
        """
        form = morpheme.get('form', '')
        mtype = morpheme.get('type', 'unknown')
        word = morpheme.get('word', '')
        meaning_hint = morpheme.get('meaning_hint', '')
        language_hint = morpheme.get('language_hint', '')
        stem = morpheme.get('stem', '')

        # 先查变体表，得到标准形式和规则ID
        variant_info = self.variant_lookup.get(form, {})
        standard_form = variant_info.get('standard_form', form)
        rule_id = variant_info.get('sub_rule', '')
        rule_group = variant_info.get('rule_group', '')
        variant_language = variant_info.get('language', language_hint)

        # 逐层判定语义
        meaning = None
        confidence = 'ambiguous'
        confidence_layer = 5

        # ===== 第1层：词典结构化标注 =====
        if meaning_hint:
            # wiktionary prefix模板第4参数直接给了含义
            normalized = self._normalize_meaning(meaning_hint)
            if normalized:  # 只有过滤后非空才采用，否则继续到下一层
                meaning = normalized
                confidence = 'high'
                confidence_layer = 1

        # ===== 第2层：词源文本关键词匹配 =====
        if meaning is None and word_record:
            etymology_text = self._extract_etymology_text(word_record)
            if etymology_text:
                # 在词素附近的上下文里找关键词
                context = self._get_morpheme_context(etymology_text, form, standard_form)
                matched = self._match_keywords(context)
                if matched:
                    meaning = matched
                    confidence = 'medium'
                    confidence_layer = 2

        # ===== 第3层：词干词性二次验证 =====
        # 注意：这个启发式只针对 in- 前缀（形容词词干->否定，动词/名词词干->方向）
        # 其他前缀（如 re-/un-/dis-）不适用此启发式，直接跳到第4层人工表
        if meaning is None and stem_pos and mtype == 'prefix' and standard_form == 'in-':
            # 先查特例白名单
            if word in EXCEPTION_WHITELIST:
                meaning = EXCEPTION_WHITELIST[word]['prefix_meaning']
                confidence = 'high'
                confidence_layer = 3
            else:
                # 形容词词干 -> 大概率否定
                if stem_pos in ('adjective', 'adj', 'a'):
                    meaning = 'not'
                    confidence = 'low'
                    confidence_layer = 3
                # 动词/名词词干 -> 大概率方向
                elif stem_pos in ('verb', 'v', 'noun', 'n'):
                    meaning = 'into'
                    confidence = 'low'
                    confidence_layer = 3

        # ===== 第4层：高频同形异义词素人工表 =====
        if meaning is None:
            matched = self._match_manual_table(standard_form, word)
            if matched:
                meaning = matched
                confidence = 'low'
                confidence_layer = 4

        # ===== 第5层：保守兜底 =====
        if meaning is None:
            meaning = 'unknown'
            confidence = 'ambiguous'
            confidence_layer = 5

        # 确定来源语言
        language = variant_language or language_hint or self._infer_language(standard_form, mtype)

        # 构建四元组唯一标识
        morpheme_id = f"({standard_form}, {meaning}, {language}, {mtype})"

        # 构建显示标签
        display_label = self._build_display_label(standard_form, meaning, language, confidence)

        return {
            'form': form,
            'standard_form': standard_form,
            'meaning': meaning,
            'language': language,
            'type': mtype,
            'confidence': confidence,
            'confidence_layer': confidence_layer,
            'rule_id': rule_id,
            'rule_group': rule_group,
            'rule_version': self.rule_set_version,  # 规则集版本号，防止规则迭代时数据混乱
            'morpheme_id': morpheme_id,
            'display_label': display_label,
            'word': word,
            'stem': stem,
            'is_ambiguous': confidence == 'ambiguous'
        }

    def _normalize_meaning(self, meaning_hint: str) -> str:
        """
        把词典给的含义提示标准化
        先过滤噪声（词缀形式、特殊标记、过长短语等），再标准化
        """
        if not meaning_hint:
            return ''

        hint = meaning_hint.strip()

        # ===== 噪声过滤 =====
        # 1. 以 - 开头或结尾的（明显是词缀形式，不是语义）
        if hint.startswith('-') or hint.endswith('-'):
            return ''

        # 2. 包含 wiktionary 特殊标记的（<id:>、< > 等）
        if '<id:' in hint or '<' in hint or '>' in hint:
            return ''

        # 3. 包含冒号的（通常是 lang:word 格式，不是语义）
        if ':' in hint:
            return ''

        # 4. 长度超过 30 的（可能是短语或句子，不是单个语义）
        if len(hint) > 30:
            return ''

        # 5. 包含空格且长度超过 15 的（可能是短语，不是单个语义）
        if ' ' in hint and len(hint) > 15:
            return ''

        # ===== 标准化 =====
        hint_lower = hint.lower()
        mapping = {
            'not': 'not', 'negative': 'not', 'negation': 'not',
            'opposite': 'not', 'without': 'not', 'un-': 'not',
            'into': 'into', 'in': 'into', 'within': 'into', 'towards': 'into',
            'inward': 'into', 'enter': 'into', 'on': 'into', 'upon': 'into',
            'intensive': 'intensive', 'emphatic': 'intensive', 'intensify': 'intensive',
            'again': 'again', 're-': 'again', 'repeat': 'again', 'back': 'back',
            'return': 'back', 'down': 'down', 'de-': 'down', 'away': 'down',
            'together': 'together', 'com-': 'together', 'con-': 'together',
            'under': 'under', 'sub-': 'under', 'below': 'under',
            'against': 'against', 'ob-': 'against', 'opposite': 'against',
            'to': 'to', 'ad-': 'to', 'toward': 'to',
            'out': 'out', 'ex-': 'out', 'e-': 'out', 'ef-': 'out',
            'apart': 'apart', 'dis-': 'apart', 'dif-': 'apart', 'di-': 'apart'
        }
        normalized = mapping.get(hint_lower, hint_lower)

        # ===== 单词形式语义过滤（第2层噪声过滤） =====
        # 如果标准化后的语义不在白名单里，且看起来像一个单词形式，就设为 unknown
        if normalized and normalized not in KNOWN_SEMANTIC_WHITELIST:
            # 规则1：以常见单词后缀结尾
            ends_with_word_suffix = any(
                normalized.endswith(suffix) and len(normalized) > len(suffix) + 1
                for suffix in WORD_SUFFIX_PATTERNS
            )
            # 规则2：长度>=5（常见语义通常1-4个字母，不在白名单里且>=5的大概率是单词形式）
            too_long = len(normalized) >= 5
            # 规则3：包含连字符（可能是复合词形式）
            has_hyphen = '-' in normalized and normalized not in ('un-', 're-', 'de-', 'sub-', 'ob-', 'ad-', 'ex-', 'dis-', 'com-', 'con-', 'syn-', 'in-', 'pre-', 'pro-', 'trans-', 'inter-', 'super-', 'anti-', 'se-', 'non-')

            if ends_with_word_suffix or too_long or has_hyphen:
                return ''  # 过滤掉，继续到下一层判定

        return normalized

    def _extract_etymology_text(self, word_record: Dict) -> str:
        """从单词记录中提取词源文本"""
        etymology = word_record.get('etymology', {})
        if isinstance(etymology, dict):
            return etymology.get('etymology_text', '')
        elif isinstance(etymology, str):
            return etymology
        return ''

    def _get_morpheme_context(self, etymology_text: str, form: str,
                                standard_form: str) -> str:
        """获取词素在词源文本中的上下文（前后100字符）"""
        text_lower = etymology_text.lower()
        search_forms = [form.lower().rstrip('-'), standard_form.lower().rstrip('-')]
        for sf in search_forms:
            if sf and len(sf) >= 2:
                # 定位词素也要独立词：`in` 不能定位到 `dictionary` 的中间
                m = _word_boundary_re(sf).search(text_lower)
                idx = m.start() if m else -1
                if idx >= 0:
                    start = max(0, idx - 100)
                    end = min(len(etymology_text), idx + len(sf) + 100)
                    return etymology_text[start:end]
        return etymology_text[:300]  # 没找到就返回前300字符

    def _match_keywords(self, context: str) -> Optional[str]:
        """在上下文中匹配语义关键词"""
        context_lower = context.lower()
        best_match = None
        best_score = 0
        for meaning_key, info in SEMANTIC_KEYWORDS.items():
            score = 0
            for kw in info['keywords']:
                if _has_keyword(context_lower, context, kw):
                    score += 2 if len(kw) > 3 else 1
            for kw in info['keywords_cn']:
                if kw in context:
                    score += 2
            if score > best_score:
                best_score = score
                best_match = meaning_key
        return best_match if best_score >= 2 else None

    def _match_manual_table(self, standard_form: str, word: str) -> Optional[str]:
        """在高频同形异义词素人工表中匹配"""
        lookup_form = standard_form.rstrip('-') if standard_form.endswith('-') else standard_form
        lookup_form = lookup_form.lstrip('-') if lookup_form.startswith('-') else lookup_form

        for key, entries in HIGH_FREQUENCY_AMBIGUOUS_MORPHEMES.items():
            key_clean = key.rstrip('-').lstrip('-')
            if key_clean == lookup_form:
                # 用例词做最近邻匹配
                word_lower = word.lower()
                best_match = None
                best_score = 0
                for entry in entries:
                    score = 0
                    for ex in entry.get('examples', []):
                        # 简单的字符串相似度：共同前缀长度
                        ex_lower = ex.lower()
                        common = 0
                        for i in range(min(len(word_lower), len(ex_lower))):
                            if word_lower[i] == ex_lower[i]:
                                common += 1
                            else:
                                break
                        score = max(score, common)
                    if score > best_score:
                        best_score = score
                        best_match = entry['meaning']
                if best_match and best_score >= 2:
                    return best_match
        return None

    def _infer_language(self, form: str, mtype: str) -> str:
        """根据词素形式推断来源语言"""
        latin_prefixes = ['in-', 'com-', 'con-', 'sub-', 'ob-', 'ad-', 'dis-', 'ex-',
                          'de-', 'pre-', 'pro-', 're-', 'per-', 'trans-', 'inter-',
                          'super-', 'ultra-', 'anti-', 'semi-']
        greek_prefixes = ['a-', 'syn-', 'sym-', 'hyper-', 'hypo-', 'meta-', 'para-',
                          'peri-', 'dia-', 'cata-', 'ana-', 'auto-', 'homo-', 'hetero-']
        germanic_prefixes = ['un-', 'mis-', 'over-', 'under-', 'out-', 'up-', 'down-',
                             'fore-', 'hind-', 'mid-', 'off-', 'on-']

        if form in latin_prefixes:
            return 'Latin'
        elif form in greek_prefixes:
            return 'Greek'
        elif form in germanic_prefixes:
            return 'Germanic'
        return 'unknown'

    def _build_display_label(self, form: str, meaning: str, language: str,
                              confidence: str) -> str:
        """构建显示标签"""
        meaning_cn_map = {
            'not': '不', 'into': '向内', 'intensive': '强调', 'again': '再',
            'back': '回', 'down': '向下', 'together': '共同', 'under': '在下',
            'against': '反对', 'to': '朝向', 'out': '向外', 'apart': '分离',
            'remove': '去除', 'reverse': '反向', 'hand': '手', 'male_human': '男人',
            'foot': '脚', 'child': '儿童', 'agent': '施事者', 'comparative': '比较级',
            'iterative': '反复', 'unknown': '含义待确认'
        }
        meaning_cn = meaning_cn_map.get(meaning, meaning)

        if confidence == 'ambiguous':
            return f"{form}（含义待确认）"
        else:
            lang_cn = {'Latin': '拉丁语', 'Greek': '希腊语', 'Germanic': '日耳曼语',
                       'Old_French': '古法语', 'unknown': ''}.get(language, language)
            if lang_cn:
                return f"{form}（{meaning_cn}，{lang_cn}）"
            else:
                return f"{form}（{meaning_cn}）"


# ============ 快速测试 ============
if __name__ == '__main__':
    # 规则表在仓库里只有一份（rules/），不要写死别的机器的绝对路径。
    _rules_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               'rules', 'morpheme_variant_rules.json')
    router = SemanticRouter(_rules_path)

    test_cases = [
        # (词素, 词干词性, 期望语义)
        ({'form': 'im-', 'type': 'prefix', 'word': 'impossible',
          'meaning_hint': 'not', 'stem': 'possible', 'language_hint': 'Latin'}, None, 'not'),
        ({'form': 'im-', 'type': 'prefix', 'word': 'immigrate',
          'meaning_hint': 'into', 'stem': 'migrate', 'language_hint': 'Latin'}, None, 'into'),
        ({'form': 'il-', 'type': 'prefix', 'word': 'illegal',
          'meaning_hint': 'not', 'stem': 'legal', 'language_hint': 'Latin'}, None, 'not'),
        ({'form': 'in-', 'type': 'prefix', 'word': 'inflame',
          'meaning_hint': '', 'stem': 'flame', 'language_hint': 'Latin'}, 'noun', 'intensive'),
        ({'form': 're-', 'type': 'prefix', 'word': 'redo',
          'meaning_hint': '', 'stem': 'do', 'language_hint': 'Latin'}, 'verb', 'again'),
    ]

    print("=== 前置词源路由器测试 ===\n")
    for morpheme, stem_pos, expected in test_cases:
        result = router.resolve(morpheme, stem_pos=stem_pos)
        status = "✅" if result['meaning'] == expected else "❌"
        print(f"{status} {morpheme['word']}: {result['form']} -> "
              f"标准形式={result['standard_form']}, 语义={result['meaning']} "
              f"(期望={expected}), 置信度={result['confidence']}(第{result['confidence_layer']}层), "
              f"规则={result['rule_id']}, 标签={result['display_label']}")

    print("\n✅ 前置词源路由器测试完成")
