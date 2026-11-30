#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
词素提取器 (Morpheme Extractor)
================================
核心原则：只提取词典明确标注的词素，绝不推断陌生单词的词素构成。

支持的数据源：
1. wiktionary - 从 etymology_templates 提取（prefix/suffix/affix/compound 等模板）
2. etymology_db - 从关系字段提取（has_prefix/has_suffix/has_root/has_affix）

输出格式：
[
  {
    "form": "im-",           # 词素的原始形式（变体形式）
    "type": "prefix",         # prefix/suffix/root/affix/connecting_vowel
    "position": 0,            # 在单词中的位置（0=第一个词素）
    "source": "wiktionary",   # 数据来源
    "raw_template": {...},    # 原始模板/关系数据（保留完整信息）
    "stem": "possible",       # 剩余词干（如果有）
    "meaning_hint": "not",    # 词典给出的含义提示（如果有，如prefix模板第4参数）
    "language_hint": "Latin"  # 词典给出的来源语言提示（如果有）
  },
  ...
]
"""

import json
import os
import re
from typing import List, Dict, Any, Optional


class MorphemeExtractor:
    """词素提取器 - 从各数据源提取词典明确标注的词素"""

    def __init__(self, variant_rules_path: Optional[str] = None,
                 unbreakable_words_path: Optional[str] = None):
        self.variant_rules = None
        self.variant_lookup = {}  # 变体形式 -> (标准形式, 规则ID, 规则组)
        self.unbreakable_words = set()  # 不可拆词黑名单，防止语义污染
        if variant_rules_path:
            self._load_variant_rules(variant_rules_path)
        if unbreakable_words_path:
            self._load_unbreakable_words(unbreakable_words_path)

    def _load_unbreakable_words(self, path: str):
        """加载不可拆词黑名单"""
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        # 优先用扁平列表，没有的话从 categories 里收集
        if 'flat_word_list' in data:
            self.unbreakable_words = set(w.lower() for w in data['flat_word_list'])
        else:
            for cat_name, cat_data in data.get('categories', {}).items():
                for word in cat_data.get('words', {}).keys():
                    self.unbreakable_words.add(word.lower())

    def is_unbreakable(self, word: str) -> bool:
        """检查单词是否在不可拆词黑名单里"""
        return word.lower() in self.unbreakable_words

    def _get_stem_variants(self, stem: str) -> List[str]:
        """
        获取词根的常见变体形式（用于处理拉丁词根→英语词根的拼写变化）
        例如：possibilis → possibil, possibile, possible 等
        """
        variants = set()
        stem_lower = stem.lower().strip()
        if not stem_lower:
            return []

        variants.add(stem_lower)

        # 去掉拉丁词尾（-us, -um, -a, -is, -e, -es, -i, -o）
        latin_endings = ['us', 'um', 'a', 'is', 'e', 'es', 'i', 'o', 'io', 'ere', 'are', 'ire']
        for ending in latin_endings:
            if stem_lower.endswith(ending) and len(stem_lower) > len(ending) + 2:
                variants.add(stem_lower[:-len(ending)])

        # 常见拼写变化：c→s, t→s, i→y（拉丁词根→英语词根）
        base_variants = list(variants)
        for v in base_variants:
            if v.endswith('c'):
                variants.add(v[:-1] + 's')
            if v.endswith('t'):
                variants.add(v[:-1] + 's')
            if v.endswith('i') and len(v) > 2:
                variants.add(v[:-1] + 'y')
            # 双写辅音简化
            if len(v) >= 3 and v[-1] == v[-2] and v[-1] in 'bdfgklmnprst':
                variants.add(v[:-1])

        return list(variants)

    def _is_valid_affix_length(self, actual: str, template: str) -> bool:
        """检查实际词缀长度是否合理（不会比标准形式长太多，避免识别错误）"""
        if not actual:
            return False
        template_len = len(template.rstrip('-').lstrip('-'))
        actual_len = len(actual.rstrip('-').lstrip('-'))
        return 1 <= actual_len <= template_len + 4

    def _detect_actual_affix(self, word: str, stem: str, mtype: str,
                                template_affix_form: str) -> tuple:
        """
        从实际单词拼写中识别实际词缀形式（4层匹配）
        返回 (actual_affix_form, variant_detected, match_method)
        """
        if not word or not stem:
            return template_affix_form, False, 'none'

        word_lower = word.lower()
        stem_lower = stem.lower()
        template_clean = template_affix_form.rstrip('-').lstrip('-')

        # ===== 第1层：完全匹配 =====
        if mtype in ('prefix', 'affix') and word_lower.endswith(stem_lower):
            actual = word_lower[:-len(stem_lower)]
            # 如果实际前缀为空，说明单词就是词根，没有前缀，直接用模板形式
            if not actual:
                return template_affix_form, False, 'exact_match'
            if self._is_valid_affix_length(actual, template_affix_form):
                return actual, actual != template_clean, 'exact_match'

        if mtype == 'suffix' and word_lower.startswith(stem_lower):
            actual = word_lower[len(stem_lower):]
            if not actual:
                return template_affix_form, False, 'exact_match'
            if self._is_valid_affix_length(actual, template_affix_form):
                return actual, actual != template_clean, 'exact_match'

        # ===== 第2层：词根常见变体匹配（拉丁词根→英语词根） =====
        stem_variants = self._get_stem_variants(stem_lower)
        for variant in stem_variants:
            if not variant or len(variant) < 3:
                continue
            if mtype in ('prefix', 'affix') and word_lower.endswith(variant):
                actual = word_lower[:-len(variant)]
                if self._is_valid_affix_length(actual, template_affix_form):
                    return actual, actual != template_clean, 'stem_variant'
            if mtype == 'suffix' and word_lower.startswith(variant):
                actual = word_lower[len(variant):]
                if self._is_valid_affix_length(actual, template_affix_form):
                    return actual, actual != template_clean, 'stem_variant'

        # ===== 第3层：前缀长度启发式（尝试常见前缀长度，检查是否在变体表里） =====
        if mtype in ('prefix', 'affix'):
            # 模板前缀的首字母，用于限制启发式的误判
            template_first_char = template_clean[0] if template_clean else ''
            # 常见前缀长度：2-5个字母
            for prefix_len in range(2, 6):
                if prefix_len < len(word_lower):
                    actual = word_lower[:prefix_len]
                    # 首字母必须和模板前缀相同，减少误判
                    if template_first_char and actual[0] != template_first_char:
                        continue
                    actual_with_hyphen = actual + '-'
                    # 检查这个前缀是否在变体表里
                    if actual_with_hyphen in self.variant_lookup:
                        return actual, True, 'prefix_heuristic'
                    # 也检查不带连字符的形式
                    if actual in self.variant_lookup:
                        return actual, True, 'prefix_heuristic'

        # ===== 第4层：后缀长度启发式 =====
        if mtype == 'suffix':
            for suffix_len in range(2, 6):
                if suffix_len < len(word_lower):
                    actual = word_lower[-suffix_len:]
                    actual_with_hyphen = '-' + actual
                    if actual_with_hyphen in self.variant_lookup:
                        return actual, True, 'suffix_heuristic'
                    if actual in self.variant_lookup:
                        return actual, True, 'suffix_heuristic'

        # 都匹配不上，用模板给的形式
        return template_affix_form, False, 'fallback_template'

    def _load_variant_rules(self, path: str):
        """加载变体表，构建快速查找索引"""
        with open(path, 'r', encoding='utf-8') as f:
            self.variant_rules = json.load(f)

        # 构建变体形式 -> 标准形式的查找索引
        for category_name, category in self.variant_rules.get('categories', {}).items():
            for rule_name, rule in category.get('rules', {}).items():
                if 'variants' in rule:
                    for variant_form, variant_info in rule['variants'].items():
                        self.variant_lookup[variant_form] = {
                            'standard_form': rule['standard_form'],
                            'sub_rule': variant_info.get('sub_rule', ''),
                            'rule_group': rule.get('rule_group', ''),
                            'language': rule.get('language', ''),
                            'type': rule.get('type', ''),
                            'category': category_name
                        }

    def extract(self, record: Dict[str, Any], source: str) -> List[Dict[str, Any]]:
        """
        从一条记录中提取词素
        :param record: JSONL记录
        :param source: 数据源名称（wiktionary/etymology_db/ahd4等）
        :return: 词素列表
        """
        # 不可拆词黑名单检查：防止语义污染（如understand不拆成under+stand）
        word = record.get('word', '')
        if self.is_unbreakable(word):
            return []

        if source == 'wiktionary':
            return self._extract_from_wiktionary(record)
        elif source == 'etymology_db':
            return self._extract_from_etymology_db(record)
        elif source == 'ahd4':
            return self._extract_from_ahd4(record)
        else:
            # 通用提取：尝试从 morphemes 字段提取
            return self._extract_from_generic(record, source)

    def _extract_from_wiktionary(self, record: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从 wiktionary 的 etymology_templates 提取词素"""
        morphemes = []
        etymology = record.get('etymology', {})
        if not isinstance(etymology, dict):
            return morphemes

        templates = etymology.get('etymology_templates', [])
        word = record.get('word', '')

        position = 0
        for tmpl in templates:
            if not isinstance(tmpl, dict):
                continue
            name = tmpl.get('name', '').lower()
            args = tmpl.get('args', {})

            # {{prefix|en|in|legal|not}} - 前缀
            # {{af|en|im-|possible}} - 词缀（wiktionary 常用，结构和 prefix/affix 一样）
            if name == 'prefix':
                extracted = self._parse_affix_template(args, 'prefix', word, tmpl)
                for m in extracted:
                    m['position'] = position
                    position += 1
                morphemes.extend(extracted)

            # {{af|en|im-|possible}} / {{af|en|happy|-ness}}
            # ⚠️ `af` 不区分前后缀：旧实现一律按 prefix，`-ness` 被当成前缀。
            elif name == 'af':
                extracted = self._parse_af_template(args, word, tmpl)
                for m in extracted:
                    m['position'] = position
                    position += 1
                morphemes.extend(extracted)

            # {{suffix|en|happy|ness}} - 后缀
            elif name == 'suffix':
                extracted = self._parse_affix_template(args, 'suffix', word, tmpl)
                for m in extracted:
                    m['position'] = position
                    position += 1
                morphemes.extend(extracted)

            # {{affix|en|in|legal}} - 通用词缀
            elif name == 'affix':
                extracted = self._parse_affix_template(args, 'affix', word, tmpl)
                for m in extracted:
                    m['position'] = position
                    position += 1
                morphemes.extend(extracted)

            # {{compound|en|bio|logy}} - 复合词
            # {{com|en|bio|logy}} - 复合词（wiktionary 缩写形式）
            elif name in ('compound', 'com'):
                extracted = self._parse_compound_template(args, word, tmpl)
                for m in extracted:
                    m['position'] = position
                    position += 1
                morphemes.extend(extracted)

            # {{confix|en|...}} - 前后缀
            elif name == 'confix':
                extracted = self._parse_affix_template(args, 'confix', word, tmpl)
                for m in extracted:
                    m['position'] = position
                    position += 1
                morphemes.extend(extracted)

        # ===== 词源文本提取层（兜底）=====
        # 如果模板提取没有得到词素，尝试从词源文本里用正则提取构词法
        if not morphemes:
            etymology_text = etymology.get('etymology_text', '')
            if etymology_text:
                text_morphemes = self._extract_from_etymology_text(etymology_text, word)
                for m in text_morphemes:
                    m['position'] = position
                    position += 1
                morphemes.extend(text_morphemes)

        return morphemes

    def _extract_from_etymology_text(self, etymology_text: str, word: str) -> List[Dict[str, Any]]:
        """
        从词源文本里用正则提取构词法（兜底方案）
        只提取明显的、包含连字符的词缀模式，减少误判
        例如：
          - "equivalent to im- + possible" -> im- + possible
          - "from bio- + -logy" -> bio- + -logy
          - "composed of geo- + graphy" -> geo- + graphy
        """
        morphemes = []
        if not etymology_text or not word:
            return morphemes

        # 模式0：前缀 + 词根 + 后缀（三个词素），如 "un- + happy + -ness"
        # 优先匹配三个词素，避免被两个词素的模式先匹配到
        pattern0 = re.compile(r'([a-zA-Z]+-)\s*\+\s*([a-zA-Z]+)\s*\+\s*(-[a-zA-Z]+)')
        for match in pattern0.finditer(etymology_text):
            prefix_form = match.group(1)
            root_form = match.group(2)
            suffix_form = match.group(3)
            # 验证：前缀和后缀都在单词里出现（词根可能有拼写变化，所以不严格验证）
            if prefix_form.rstrip('-') in word.lower() and suffix_form.lstrip('-') in word.lower():
                morphemes.append({
                    'form': prefix_form,
                    'type': 'prefix',
                    'stem': root_form,
                    'meaning_hint': '',
                    'language_hint': '',
                    'word': word,
                    'source': 'etymology_text',
                    'match_method': 'etymology_text_regex',
                    'variant_detected': False
                })
                morphemes.append({
                    'form': root_form,
                    'type': 'root',
                    'stem': '',
                    'meaning_hint': '',
                    'language_hint': '',
                    'word': word,
                    'source': 'etymology_text',
                    'match_method': 'etymology_text_regex',
                    'variant_detected': None
                })
                morphemes.append({
                    'form': suffix_form,
                    'type': 'suffix',
                    'stem': root_form,
                    'meaning_hint': '',
                    'language_hint': '',
                    'word': word,
                    'source': 'etymology_text',
                    'match_method': 'etymology_text_regex',
                    'variant_detected': False
                })

        # 如果模式0（三词素）已经匹配到，直接返回，避免模式1/2/3重复提取
        if morphemes:
            return morphemes

        # 模式1：前缀 + 词根，如 "im- + possible"
        # 匹配：以连字符结尾的词 + 加号 + 任意词
        pattern1 = re.compile(r'([a-zA-Z]+-)\s*\+\s*([a-zA-Z]+)')
        for match in pattern1.finditer(etymology_text):
            prefix_form = match.group(1)
            root_form = match.group(2)
            # 验证：前缀必须是真正的前缀（长度<=4，或在常见前缀白名单里）
            # 防止把 happy- 这类基础词误判为前缀
            is_real_prefix = (len(prefix_form) <= 5 or 
                             prefix_form in self.COMMON_PREFIX_WHITELIST)
            if not is_real_prefix:
                continue
            # 验证：前缀和词根是否都在单词里出现（防止误判）
            if prefix_form.rstrip('-') in word.lower() and root_form in word.lower():
                morphemes.append({
                    'form': prefix_form,
                    'type': 'prefix',
                    'stem': root_form,
                    'meaning_hint': '',
                    'language_hint': '',
                    'word': word,
                    'source': 'etymology_text',
                    'match_method': 'etymology_text_regex',
                    'variant_detected': False
                })
                morphemes.append({
                    'form': root_form,
                    'type': 'root',
                    'stem': '',
                    'meaning_hint': '',
                    'language_hint': '',
                    'word': word,
                    'source': 'etymology_text',
                    'match_method': 'etymology_text_regex',
                    'variant_detected': None
                })

        # 模式2：词根 + 后缀，如 "happy + -ness"
        if not morphemes:
            pattern2 = re.compile(r'([a-zA-Z]+)\s*\+\s*(-[a-zA-Z]+)')
            for match in pattern2.finditer(etymology_text):
                root_form = match.group(1)
                suffix_form = match.group(2)
                # 验证：后缀在单词里出现（词根可能有拼写变化，如 happy->happi，所以不严格验证词根）
                if suffix_form.lstrip('-') in word.lower():
                    morphemes.append({
                        'form': root_form,
                        'type': 'root',
                        'stem': '',
                        'meaning_hint': '',
                        'language_hint': '',
                        'word': word,
                        'source': 'etymology_text',
                        'match_method': 'etymology_text_regex',
                        'variant_detected': None
                    })
                    morphemes.append({
                        'form': suffix_form,
                        'type': 'suffix',
                        'stem': root_form,
                        'meaning_hint': '',
                        'language_hint': '',
                        'word': word,
                        'source': 'etymology_text',
                        'match_method': 'etymology_text_regex',
                        'variant_detected': False
                    })

        # 模式3：前缀 + 后缀（没有明确词根），如 "bio- + -logy"
        if not morphemes:
            pattern3 = re.compile(r'([a-zA-Z]+-)\s*\+\s*(-[a-zA-Z]+)')
            for match in pattern3.finditer(etymology_text):
                prefix_form = match.group(1)
                suffix_form = match.group(2)
                # 验证：前缀必须是真正的前缀（长度<=5，或在常见前缀白名单里）
                # 防止把 happy- 这类基础词误判为前缀
                is_real_prefix = (len(prefix_form) <= 5 or 
                                 prefix_form in self.COMMON_PREFIX_WHITELIST)
                if not is_real_prefix:
                    continue
                # 验证：前缀和后缀都在单词里出现
                if prefix_form.rstrip('-') in word.lower() and suffix_form.lstrip('-') in word.lower():
                    morphemes.append({
                        'form': prefix_form,
                        'type': 'prefix',
                        'stem': '',
                        'meaning_hint': '',
                        'language_hint': '',
                        'word': word,
                        'source': 'etymology_text',
                        'match_method': 'etymology_text_regex',
                        'variant_detected': False
                    })
                    morphemes.append({
                        'form': suffix_form,
                        'type': 'suffix',
                        'stem': '',
                        'meaning_hint': '',
                        'language_hint': '',
                        'word': word,
                        'source': 'etymology_text',
                        'match_method': 'etymology_text_regex',
                        'variant_detected': False
                    })

        return morphemes

    def _parse_af_template(self, args: Dict, word: str,
                           raw_tmpl: Dict) -> List[Dict]:
        """`{{af|...}}` 按连字符位置判前后缀；判不出来就不猜。

        - `{{af|en|im-|possible}}` → 第一段以 `-` 结尾 → 前缀；
        - `{{af|en|happy|-ness}}` → 最后一段以 `-` 开头 → 后缀；
        - `{{af|en|un-|happy|-ness}}` → 两端都取；
        - `{{af|en|happy|ness}}`（裸词形）→ 返回空：不靠位置瞎猜。

        `_parse_affix_template` 仍负责变体识别和词根提取，这里只把
        `args['2']` / `args['3']` 换成真正的前缀或后缀 + 词干。
        """
        parts = []
        for key in sorted((k for k in args if k.isdigit() and k != '1'), key=int):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                parts.append(val.strip())
        if len(parts) < 2:
            return []

        def _call(mtype, affix, stem):
            sub = dict(args)
            sub['2'] = affix
            sub['3'] = stem
            return self._parse_affix_template(sub, mtype, word, raw_tmpl)

        out = []
        first, last = parts[0], parts[-1]
        if first.endswith('-'):
            out.extend(_call('prefix', first, parts[1]))
        if last.startswith('-') and last != first:
            out.extend(_call('suffix', last, parts[-2]))
        return out

    def _parse_affix_template(self, args: Dict, mtype: str, word: str,
                                raw_tmpl: Dict) -> List[Dict]:
        """
        解析 prefix/suffix/affix 模板
        模板格式：{{prefix|en|in|legal|not}}
          args["1"] = 目标语言 (en)
          args["2"] = 词缀形式 (in) —— 模板给的标准形式
          args["3"] = 词根/词干 (legal)
          args["4"] = 含义提示 (not) - 可选

        [增强] 从实际单词拼写中识别变体形式：
          模板给的是标准形式 in-，但实际单词是 impossible，实际前缀是 im-
          用实际形式 im- 去查变体表，得到标准形式 in- 和规则 R01c
        """
        result = []
        template_affix_form = args.get('2', '').strip()  # 模板给的标准形式
        stem = args.get('3', '').strip()
        meaning_hint = args.get('4', '').strip()

        if not template_affix_form:
            return result

        # ===== 增强：从实际单词拼写识别实际变体形式（4层匹配） =====
        actual_affix_form, variant_detected, match_method = self._detect_actual_affix(
            word, stem, mtype, template_affix_form
        )

        # 确保词缀形式带连字符（前缀带后连字符，后缀带前连字符）
        # 增加前缀验证：防止把基础词（如 happy）误判为前缀
        is_real_prefix = (len(actual_affix_form) <= 4 or 
                         actual_affix_form + '-' in self.COMMON_PREFIX_WHITELIST or
                         actual_affix_form in self.COMMON_PREFIX_WHITELIST)
        
        if mtype == 'prefix' and not is_real_prefix:
            # 不是真正的前缀，改成 root 类型，不加连字符
            mtype = 'root'
        elif mtype == 'affix' and not is_real_prefix and not actual_affix_form.startswith('-'):
            # affix 类型但不是真正的前缀，且不是后缀，改成 root
            mtype = 'root'
        
        if mtype in ('prefix',) and not actual_affix_form.endswith('-'):
            actual_affix_form = actual_affix_form + '-'
        elif mtype == 'suffix' and not actual_affix_form.startswith('-'):
            actual_affix_form = '-' + actual_affix_form
        # affix 类型保持原样（不加连字符，因为可能是前缀也可能是后缀）

        morpheme = {
            'form': actual_affix_form,  # 用实际形式（如 im-），不是模板给的标准形式（如 in-）
            'template_form': template_affix_form,  # 保留模板给的形式，用于对比和调试
            'variant_detected': variant_detected,  # 是否检测到了变体形式
            'match_method': match_method,  # 匹配方式：exact_match/stem_variant/prefix_heuristic/suffix_heuristic/fallback_template
            'type': mtype,
            'position': 0,
            'source': 'wiktionary',
            'raw_template': raw_tmpl,
            'stem': stem,
            'meaning_hint': meaning_hint,
            'language_hint': '',
            'word': word
        }
        result.append(morpheme)

        # 如果有词干，也作为词根提取
        if stem and mtype != 'suffix':
            stem_morpheme = {
                'form': stem,
                'type': 'root',
                'position': 1,
                'source': 'wiktionary',
                'raw_template': raw_tmpl,
                'stem': '',
                'meaning_hint': '',
                'language_hint': '',
                'word': word,
                'is_stem': True
            }
            result.append(stem_morpheme)

        return result

    def _parse_compound_template(self, args: Dict, word: str,
                                   raw_tmpl: Dict) -> List[Dict]:
        """
        解析 compound 模板
        模板格式：{{compound|en|bio|logy|...}}
          args["1"] = 目标语言
          args["2"], args["3"], ... = 组成部分
        """
        result = []
        # 收集所有组成部分（从 args["2"] 开始）
        parts = []
        for i in range(2, 10):
            part = args.get(str(i), '').strip()
            if part:
                parts.append(part)
            else:
                break

        for idx, part in enumerate(parts):
            morpheme = {
                'form': part,
                'type': 'root',
                'position': idx,
                'source': 'wiktionary',
                'raw_template': raw_tmpl,
                'stem': '',
                'meaning_hint': '',
                'language_hint': '',
                'word': word,
                'is_compound_part': True
            }
            result.append(morpheme)

        return result

    def _clean_morpheme_form(self, form: str) -> str:
        """
        清理词素形式：去掉 PIE 词根的 * 前缀和括号注释
        例如：*per- (fare) → per-
        """
        if not form:
            return form
        cleaned = form.strip()
        # 去掉开头的 *
        if cleaned.startswith('*'):
            cleaned = cleaned[1:].strip()
        # 去掉括号及括号内的内容（如 (fare)）
        import re
        cleaned = re.sub(r'\s*\([^)]*\)', '', cleaned).strip()
        return cleaned

    # 常见前缀白名单（不在此列表且长度>4的，大概率是词根而非前缀，如 happy-）
    COMMON_PREFIX_WHITELIST = {
        # 否定/反向
        'in-', 'im-', 'il-', 'ir-', 'un-', 'non-', 'dis-', 'dif-', 'di-',
        'a-', 'an-', 'anti-', 'ant-', 'contra-', 'counter-', 'mis-',
        'mal-', 'male-', 'pseudo-', 'quasi-',
        # 方向/位置
        're-', 'pre-', 'pro-', 'sub-', 'suc-', 'suf-', 'sug-', 'sum-',
        'sup-', 'sur-', 'sus-', 'ob-', 'oc-', 'of-', 'op-', 'ad-', 'ac-',
        'af-', 'ag-', 'al-', 'an-', 'ap-', 'ar-', 'as-', 'at-', 'ex-',
        'e-', 'ef-', 'com-', 'con-', 'col-', 'cor-', 'co-', 'syn-',
        'sym-', 'syl-', 'sys-', 'trans-', 'tra-', 'tres-', 'inter-',
        'intel-', 'super-', 'supr-', 'se-', 'sed-', 'seg-', 'sel-',
        'sen-', 'sep-', 'ser-', 'de-', 'circum-', 'extra-', 'infra-',
        'intra-', 'para-', 'peri-', 'post-', 'retro-', 'ultra-',
        # 数量/程度
        'semi-', 'demi-', 'hemi-', 'multi-', 'mono-', 'bi-', 'tri-',
        'quad-', 'penta-', 'hexa-', 'hepta-', 'octa-', 'nona-', 'deca-',
        'poly-', 'omni-', 'hyper-', 'hypo-', 'mega-', 'micro-', 'macro-',
        'mini-', 'maxi-', 'ultra-', 'super-', 'over-', 'under-', 'out-',
        'up-', 'down-', 'off-', 'with-', 'neo-', 'paleo-', 'proto-',
        'arch-', 'fore-', 'mid-', 'auto-', 'hetero-', 'homo-',
        # 学科/领域
        'bio-', 'geo-', 'hydro-', 'thermo-', 'chrono-', 'psycho-',
        'socio-', 'tele-', 'electro-', 'photo-', 'radio-', 'audio-',
        'video-', 'cyber-', 'nano-', 'techno-', 'socio-', 'eco-',
        'ethno-', 'linguo-', 'philo-', 'soph-', 'theo-', 'cosmo-',
        'astro-', 'aero-', 'agro-', 'biblio-', 'cardi-', 'cerebro-',
        'dermo-', 'gastro-', 'hemo-', 'hepato-', 'histo-', 'neuro-',
        'oculo-', 'osteo-', 'patho-', 'pedo-', 'phono-', 'physio-',
        'psych-', 'pneumo-', 'rhino-', 'somato-', 'tomo-', 'toxo-',
        'toxico-', 'vitro-', 'vivo-', 'xeno-', 'zoo-',
        # 语言/民族
        'anglo-', 'franco-', 'german-', 'italo-', 'iber-', 'slav-',
        'indo-', 'euro-', 'afro-', 'asi-', 'ameri-', 'austral-',
        'latin-', 'greek-', 'arab-', 'chinese-', 'japan-', 'korean-',
        'russian-', 'spanish-', 'french-', 'english-', 'german-',
        'italian-', 'portuguese-', 'dutch-', 'swedish-', 'norwegian-',
        'danish-', 'finnish-', 'polish-', 'czech-', 'hungarian-',
        'romanian-', 'bulgarian-', 'serbian-', 'croatian-', 'slovenian-',
        'slovak-', 'ukrainian-', 'belarusian-', 'georgian-', 'armenian-',
        'azerbaijani-', 'kazakh-', 'uzbek-', 'turkmen-', 'kyrgyz-',
        'tajik-', 'mongolian-', 'tibetan-', 'vietnamese-', 'thai-',
        'laotian-', 'cambodian-', 'malaysian-', 'indonesian-', 'filipino-',
        'burmese-', 'nepali-', 'sinhalese-', 'bangladeshi-', 'pakistani-',
        'indian-', 'sri lankan-', 'iranian-', 'iraqi-', 'syrian-',
        'lebanese-', 'jordanian-', 'saudi-', 'kuwaiti-', 'bahraini-',
        'qatari-', 'emirati-', 'omani-', 'yemeni-', 'egyptian-',
        'libyan-', 'tunisian-', 'algerian-', 'moroccan-', 'sudanese-',
        'ethiopian-', 'kenyan-', 'tanzanian-', 'ugandan-', 'nigerian-',
        'ghanaian-', 'senegalese-', 'ivorian-', 'cameroonian-', 'malian-',
        'burkinabe-', 'nigerien-', 'chadian-', 'central african-',
        'congolese-', 'gabonese-', 'equatorial guinean-', 'são toméan-',
        'angolan-', 'zambian-', 'malawian-', 'mozambican-', 'zimbabwean-',
        'botswanan-', 'namibian-', 'south african-', 'lesotho-', 'swazi-',
        'madagascan-', 'mauritian-', 'seychellois-', 'comoran-',
        'cape verdean-', 'guinea-bissauan-', 'guinean-', 'sierra leonean-',
        'liberian-', 'togolese-', 'beninese-', 'nigerien-', 'burkinabe-',
        'malian-', 'mauritanian-', 'gambian-', 'guinean-', 'bissau-guinean-',
        'cape verdean-', 'senegalese-', 'gambian-', 'guinean-',
        'sierra leonean-', 'liberian-', 'ivorian-', 'burkinabe-', 'malian-',
        'nigerien-', 'chadian-', 'central african-', 'cameroonian-',
        'equatorial guinean-', 'gabonese-', 'congolese-', 'angolan-',
        'zambian-', 'malawian-', 'mozambican-', 'zimbabwean-', 'botswanan-',
        'namibian-', 'south african-', 'lesotho-', 'swazi-', 'madagascan-',
        'mauritian-', 'seychellois-', 'comoran-',
    }

    def _detect_affix_type(self, form: str, original_type: str = '') -> str:
        """
        根据词素形式判断类型（prefix/suffix/root/affix）
        etymology-db 的 type 只有 root/affix，需要根据 form 区分
        增加常见前缀白名单，防止把词根误判为前缀（如 happy- 应该是 root）
        """
        if original_type == 'root':
            return 'root'
        form_clean = form.strip()
        if form_clean.endswith('-') and not form_clean.startswith('-'):
            # 以 - 结尾，可能是前缀，但需要检查是否在常见前缀白名单里
            # 如果不在白名单里且长度 > 4，大概率是词根（如 happy-、possible-）
            if form_clean in self.COMMON_PREFIX_WHITELIST or len(form_clean) <= 4:
                return 'prefix'
            else:
                return 'root'
        if form_clean.startswith('-') and not form_clean.endswith('-'):
            return 'suffix'
        if form_clean.startswith('-') and form_clean.endswith('-'):
            return 'affix'
        # 不带连字符的，根据原始类型判断
        return original_type if original_type else 'root'

    def _extract_from_etymology_db(self, record: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从 etymology-db 的 morphemes 字段提取词素"""
        morphemes = []
        word = record.get('word', '')
        raw_morphemes = record.get('morphemes', [])

        if not isinstance(raw_morphemes, list):
            return morphemes

        position = 0
        for raw_m in raw_morphemes:
            if not isinstance(raw_m, dict):
                continue

            raw_form = raw_m.get('form', '').strip()
            if not raw_form:
                continue

            original_type = raw_m.get('type', '').lower()
            source_language = raw_m.get('source_language', '')
            meaning = raw_m.get('meaning', '')

            # 清理词素形式（去掉 PIE 词根的 * 和括号注释）
            cleaned_form = self._clean_morpheme_form(raw_form)
            if not cleaned_form:
                continue

            # 判断类型
            mtype = self._detect_affix_type(cleaned_form, original_type)

            # 标准化词素形式：前缀加后连字符，后缀加前连字符
            # 这样才能和 wiktionary 的词素形式统一，合并到同一个槽里
            standardized_form = cleaned_form
            if mtype == 'prefix' and not standardized_form.endswith('-'):
                standardized_form = standardized_form + '-'
            elif mtype == 'suffix' and not standardized_form.startswith('-'):
                standardized_form = '-' + standardized_form

            morpheme = {
                'form': standardized_form,
                'raw_form': raw_form,  # 保留原始形式，用于调试
                'cleaned_form': cleaned_form,  # 保留清理后的形式（未加连字符），用于调试
                'type': mtype,
                'original_type': original_type,  # 保留原始类型，用于调试
                'position': position,
                'source': 'etymology_db',
                'raw_morpheme': raw_m,
                'stem': '',
                'meaning_hint': meaning,
                'language_hint': source_language,
                'word': word,
                'is_pie_root': source_language.lower() in ('proto-indo-european', 'pie') or raw_form.startswith('*')
            }
            morphemes.append(morpheme)
            position += 1

        return morphemes

    def _extract_from_ahd4(self, record: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从 ahd4 提取词素（尝试从词源文本和 morphemes 字段）"""
        morphemes = []
        # ahd4 的词素提取比较复杂，第一期先从 morphemes 字段取
        raw_morphemes = record.get('morphemes', [])
        if isinstance(raw_morphemes, list):
            for idx, m in enumerate(raw_morphemes):
                if isinstance(m, dict):
                    morpheme = {
                        'form': m.get('form', m.get('morpheme', '')),
                        'type': m.get('type', 'unknown'),
                        'position': idx,
                        'source': 'ahd4',
                        'raw_data': m,
                        'stem': '',
                        'meaning_hint': m.get('meaning', ''),
                        'language_hint': m.get('language', ''),
                        'word': record.get('word', '')
                    }
                    if morpheme['form']:
                        morphemes.append(morpheme)
        return morphemes

    def _extract_from_generic(self, record: Dict[str, Any],
                                source: str) -> List[Dict[str, Any]]:
        """通用提取：从 morphemes 字段提取"""
        morphemes = []
        raw_morphemes = record.get('morphemes', [])
        if isinstance(raw_morphemes, list):
            for idx, m in enumerate(raw_morphemes):
                if isinstance(m, dict):
                    morpheme = {
                        'form': m.get('form', m.get('morpheme', '')),
                        'type': m.get('type', 'unknown'),
                        'position': idx,
                        'source': source,
                        'raw_data': m,
                        'stem': '',
                        'meaning_hint': m.get('meaning', ''),
                        'language_hint': m.get('language', ''),
                        'word': record.get('word', '')
                    }
                    if morpheme['form']:
                        morphemes.append(morpheme)
        return morphemes

    def lookup_variant(self, form: str) -> Optional[Dict]:
        """
        查找变体形式对应的标准形式和规则
        :param form: 变体形式（如 'im-'）
        :return: {'standard_form': 'in-', 'sub_rule': 'R01c', 'rule_group': 'R01', ...} 或 None
        """
        return self.variant_lookup.get(form, None)


# ============ 快速测试 ============
if __name__ == '__main__':
    import sys

    extractor = MorphemeExtractor()

    # 测试1：wiktionary prefix 模板
    test_record1 = {
        'word': 'impossible',
        'etymology': {
            'etymology_templates': [
                {'name': 'prefix', 'args': {'1': 'en', '2': 'in', '3': 'possible', '4': 'not'}}
            ]
        }
    }
    result1 = extractor.extract(test_record1, 'wiktionary')
    print("=== 测试1: wiktionary prefix (impossible) ===")
    for m in result1:
        print(f"  form={m['form']}, type={m['type']}, meaning_hint={m['meaning_hint']}, stem={m['stem']}")

    # 测试2：wiktionary compound 模板
    test_record2 = {
        'word': 'biology',
        'etymology': {
            'etymology_templates': [
                {'name': 'compound', 'args': {'1': 'en', '2': 'bio', '3': 'logy'}}
            ]
        }
    }
    result2 = extractor.extract(test_record2, 'wiktionary')
    print("\n=== 测试2: wiktionary compound (biology) ===")
    for m in result2:
        print(f"  form={m['form']}, type={m['type']}, position={m['position']}")

    # 测试3：变体表查找
    # 规则表在仓库里只有一份（rules/），不要写死别的机器的绝对路径 ——
    # V11.15 正是漏了 rules/ 这条候选路径，导致 78 条形态规则一直加载不到。
    _rules_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               'rules', 'morpheme_variant_rules.json')
    extractor_with_rules = MorphemeExtractor(_rules_path)
    print("\n=== 测试3: 变体查找 ===")
    for form in ['im-', 'il-', 'ir-', 'in-', 'com-', 'col-', 'suc-']:
        result = extractor_with_rules.lookup_variant(form)
        if result:
            print(f"  {form} -> 标准形式: {result['standard_form']}, 规则: {result['sub_rule']}, 组: {result['rule_group']}")
        else:
            print(f"  {form} -> 未找到（不在变体表中）")

    print("\n✅ 词素提取器测试完成")
