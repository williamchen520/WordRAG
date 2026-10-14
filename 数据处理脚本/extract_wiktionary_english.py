#!/usr/bin/env python3
"""
Wiktionary 原始 XML 英语词条提取器
从 enwiktionary-latest-pages-articles.xml 中提取完整的英语词条信息，输出为 JSONL

提取内容：
- 基本信息：word, pos, definitions
- 词源：etymology_text, etymology_templates
- 词形变化：verb(时态), noun(复数), adjective(比较级), adverb(比较级)
- 词素：前缀、后缀、词根、词缀
- 派生词、同义词、反义词、相关词
- 发音：IPA 音标（不含音频）
- 例句、用法说明

用法：
python3 extract_wiktionary_english.py \
  --input ./data/enwiktionary-latest-pages-articles.xml \
  --output ./data/sources/wiktionary_full.jsonl
"""

import argparse
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from typing import Dict, List, Any, Optional, Tuple

# 尝试导入 mwparserfromhell，没有则用正则兜底
try:
    import mwparserfromhell
    HAS_MWPARSER = True
except ImportError:
    HAS_MWPARSER = False
    print("[警告] mwparserfromhell 未安装，将使用正则表达式兜底解析。")
    print("[提示] 安装命令: pip install mwparserfromhell")
    print()


class WiktionaryEnglishExtractor:
    """Wiktionary 英语词条提取器"""

    def __init__(self):
        self.stats = {
            'total_pages': 0,
            'english_pages': 0,
            'pages_with_etymology': 0,
            'pages_with_inflection': 0,
            'pages_with_morphemes': 0,
            'pages_with_derived': 0,
            'pages_with_synonyms': 0,
            'pages_with_antonyms': 0,
            'errors': 0,
        }

    def extract_page(self, page_elem: ET.Element) -> Optional[Dict[str, Any]]:
        """提取一个 page 的英语词条信息"""
        # 获取 title
        title_elem = page_elem.find('{*}title')
        if title_elem is None or not title_elem.text:
            return None
        title = title_elem.text.strip()

        # 跳过非主命名空间（如 Wiktionary:, Template:, Category: 等）
        ns_elem = page_elem.find('{*}ns')
        if ns_elem is not None and ns_elem.text and ns_elem.text != '0':
            return None

        # 跳过含冒号的标题（通常是命名空间页面）
        if ':' in title and not title.startswith(' Appendix:'):
            return None

        self.stats['total_pages'] += 1

        # 获取 text
        revision = page_elem.find('{*}revision')
        if revision is None:
            return None
        text_elem = revision.find('{*}text')
        if text_elem is None or not text_elem.text:
            return None
        full_text = text_elem.text

        # 检查是否有英语部分
        if '==English==' not in full_text:
            return None

        self.stats['english_pages'] += 1

        try:
            # 提取英语部分
            english_text = self._extract_english_section(full_text)
            if not english_text:
                return None

            # 解析词条
            entry = self._parse_english_entry(title, english_text)
            return entry

        except Exception as e:
            self.stats['errors'] += 1
            if self.stats['errors'] <= 10:
                print(f"[错误] 解析 {title} 时出错: {e}", file=sys.stderr)
            return None

    def _extract_english_section(self, full_text: str) -> str:
        """提取 ==English== 部分的文本"""
        # 匹配 ==English== 到下一个 ==Language== 之间的内容
        pattern = r'==English==\n(.*?)(?=\n==[A-Z][a-zA-Z]+==|\Z)'
        match = re.search(pattern, full_text, re.DOTALL)
        if match:
            return match.group(1)
        return ''

    def _parse_english_entry(self, word: str, text: str) -> Dict[str, Any]:
        """解析英语词条"""
        entry = {
            'word': word,
            'pos': [],
            'definitions': [],
            'etymology': {},
            'inflection': {},
            'morphemes': [],
            'derived_words': [],
            'synonyms': [],
            'antonyms': [],
            'related_words': [],
            'pronunciation': [],
            'examples': [],
            'usage_notes': [],
            'source': 'wiktionary_raw',
        }

        # 解析所有模板
        templates = self._parse_templates(text)

        # 按子标题分段
        sections = self._split_sections(text)

        # 1. 提取词性和定义
        pos_list, definitions = self._extract_pos_and_definitions(sections)
        entry['pos'] = pos_list
        entry['definitions'] = definitions

        # 2. 提取词源
        etymology = self._extract_etymology(sections, templates)
        if etymology:
            entry['etymology'] = etymology
            self.stats['pages_with_etymology'] += 1

        # 3. 提取词形变化
        inflection = self._extract_inflection(templates)
        if inflection:
            entry['inflection'] = inflection
            self.stats['pages_with_inflection'] += 1

        # 4. 提取词素
        morphemes = self._extract_morphemes(templates)
        if morphemes:
            entry['morphemes'] = morphemes
            self.stats['pages_with_morphemes'] += 1

        # 5. 提取派生词、同义词、反义词、相关词
        derived = self._extract_relation_words(sections, 'Derived terms')
        if derived:
            entry['derived_words'] = derived
            self.stats['pages_with_derived'] += 1

        synonyms = self._extract_relation_words(sections, 'Synonyms')
        if synonyms:
            entry['synonyms'] = synonyms
            self.stats['pages_with_synonyms'] += 1

        antonyms = self._extract_relation_words(sections, 'Antonyms')
        if antonyms:
            entry['antonyms'] = antonyms
            self.stats['pages_with_antonyms'] += 1

        related = self._extract_relation_words(sections, 'Related terms')
        if related:
            entry['related_words'] = related

        # 6. 提取发音（IPA）
        pronunciation = self._extract_pronunciation(sections, templates)
        if pronunciation:
            entry['pronunciation'] = pronunciation

        # 7. 提取例句
        examples = self._extract_examples(sections)
        if examples:
            entry['examples'] = examples

        # 8. 提取用法说明
        usage_notes = self._extract_usage_notes(sections)
        if usage_notes:
            entry['usage_notes'] = usage_notes

        return entry

    def _parse_templates(self, text: str) -> List[Dict[str, Any]]:
        """解析 wikitext 中的所有模板"""
        templates = []

        if HAS_MWPARSER:
            try:
                wikicode = mwparserfromhell.parse(text)
                for template in wikicode.filter_templates():
                    t_name = str(template.name).strip()
                    t_params = {}
                    for param in template.params:
                        param_name = str(param.name).strip()
                        param_value = str(param.value).strip()
                        t_params[param_name] = param_value
                    templates.append({
                        'name': t_name,
                        'params': t_params,
                        'original': str(template),
                    })
                return templates
            except Exception:
                pass  # 解析失败，用正则兜底

        # 正则兜底：匹配 {{template|param1|param2|...}}
        # 注意：这个简单正则不能处理嵌套模板，但能处理大部分情况
        pattern = r'\{\{([^{}|]+)(\|[^{}]+)?\}\}'
        for match in re.finditer(pattern, text):
            t_name = match.group(1).strip()
            params_str = match.group(2)
            t_params = {}
            if params_str:
                # 去掉开头的 |
                params_str = params_str[1:]
                # 分割参数（简单分割，不处理嵌套）
                parts = params_str.split('|')
                for i, part in enumerate(parts):
                    if '=' in part:
                        key, value = part.split('=', 1)
                        t_params[key.strip()] = value.strip()
                    else:
                        t_params[str(i + 1)] = part.strip()
            templates.append({
                'name': t_name,
                'params': t_params,
                'original': match.group(0),
            })

        return templates

    def _split_sections(self, text: str) -> Dict[str, str]:
        """按 ===Section=== 子标题分段"""
        sections = {}
        # 匹配 ===Section=== 到下一个 ===Section=== 或 ==Language==
        pattern = r'===([^=]+)===\n(.*?)(?=\n===|\n==|\Z)'
        for match in re.finditer(pattern, text, re.DOTALL):
            section_name = match.group(1).strip()
            section_content = match.group(2).strip()
            sections[section_name] = section_content
        return sections

    def _extract_pos_and_definitions(self, sections: Dict[str, str]) -> Tuple[List[str], List[str]]:
        """提取词性和定义"""
        pos_list = []
        definitions = []

        # 常见词性标题
        pos_titles = {
            'Noun': 'noun',
            'Verb': 'verb',
            'Adjective': 'adjective',
            'Adverb': 'adverb',
            'Pronoun': 'pronoun',
            'Preposition': 'preposition',
            'Conjunction': 'conjunction',
            'Interjection': 'interjection',
            'Article': 'article',
            'Determiner': 'determiner',
            'Numeral': 'numeral',
            'Particle': 'particle',
        }

        for section_name, section_content in sections.items():
            # 检查是否是词性部分
            for title, pos in pos_titles.items():
                if section_name == title or section_name.startswith(title + ' '):
                    if pos not in pos_list:
                        pos_list.append(pos)
                    # 提取定义（以 # 开头的行）
                    for line in section_content.split('\n'):
                        line = line.strip()
                        if line.startswith('# ') and not line.startswith('#*') and not line.startswith('#:'):
                            # 去掉 wiki 标记，提取纯文本
                            definition = self._clean_wikitext(line[2:])
                            if definition and len(definition) > 2:
                                definitions.append(definition)
                    break

        return pos_list, definitions

    def _extract_etymology(self, sections: Dict[str, str], templates: List[Dict]) -> Dict[str, Any]:
        """提取词源信息"""
        etymology = {}

        # 词源文本
        if 'Etymology' in sections:
            etymology_text = self._clean_wikitext(sections['Etymology'])
            if etymology_text:
                etymology['etymology_text'] = etymology_text

        # 词源模板
        etymology_templates = []
        etymology_template_names = {
            'inh', 'inh+', 'derived', 'derived+', 'borrowed', 'borrowed+',
            'cognate', 'cognate+', 'affix', 'af', 'prefix', 'suffix', 'confix',
            'root', 'compound', 'blend', 'back-formation', 'back-form',
            'calque', 'calque+', 'onomatopoeic', 'onomatopoeia',
            'uncertain', 'unknown', 'etyl', 'PIE root',
        }

        for template in templates:
            t_name = template['name'].lower()
            if t_name in etymology_template_names or t_name.startswith('inh') or t_name.startswith('derived'):
                etymology_templates.append({
                    'name': template['name'],
                    'args': template['params'],
                })

        if etymology_templates:
            etymology['etymology_templates'] = etymology_templates

        return etymology

    def _extract_inflection(self, templates: List[Dict]) -> Dict[str, Any]:
        """提取词形变化"""
        inflection = {}

        for template in templates:
            t_name = template['name'].lower()
            params = template['params']

            # 动词：{{en-verb|goes|went|gone|going}}
            if t_name == 'en-verb' or t_name == 'en-verb+':
                verb_inflection = {}
                # 位置参数：1=第三人称单数, 2=过去式, 3=过去分词, 4=现在分词
                if '1' in params:
                    verb_inflection['third_person_singular'] = params['1']
                if '2' in params:
                    verb_inflection['past_tense'] = params['2']
                if '3' in params:
                    verb_inflection['past_participle'] = params['3']
                if '4' in params:
                    verb_inflection['present_participle'] = params['4']
                # 命名参数
                if '3sg' in params:
                    verb_inflection['third_person_singular'] = params['3sg']
                if 'pres' in params:
                    verb_inflection['present_participle'] = params['pres']
                if 'past' in params:
                    verb_inflection['past_tense'] = params['past']
                if 'pp' in params:
                    verb_inflection['past_participle'] = params['pp']
                if verb_inflection:
                    inflection['verb'] = verb_inflection

            # 名词：{{en-noun|cats}} 或 {{en-noun|pl=children}}
            elif t_name == 'en-noun' or t_name == 'en-noun+':
                noun_inflection = {}
                if '1' in params:
                    noun_inflection['plural'] = params['1']
                if 'pl' in params:
                    noun_inflection['plural'] = params['pl']
                if 'pl2' in params:
                    noun_inflection['plural_alt'] = params['pl2']
                if noun_inflection:
                    inflection['noun'] = noun_inflection

            # 形容词：{{en-adj|happier|happiest}}
            elif t_name == 'en-adj' or t_name == 'en-adj+':
                adj_inflection = {}
                if '1' in params:
                    adj_inflection['comparative'] = params['1']
                if '2' in params:
                    adj_inflection['superlative'] = params['2']
                if 'comp' in params:
                    adj_inflection['comparative'] = params['comp']
                if 'sup' in params:
                    adj_inflection['superlative'] = params['sup']
                if adj_inflection:
                    inflection['adjective'] = adj_inflection

            # 副词：{{en-adv|better|best}}
            elif t_name == 'en-adv' or t_name == 'en-adv+':
                adv_inflection = {}
                if '1' in params:
                    adv_inflection['comparative'] = params['1']
                if '2' in params:
                    adv_inflection['superlative'] = params['2']
                if adv_inflection:
                    inflection['adverb'] = adv_inflection

        return inflection

    def _extract_morphemes(self, templates: List[Dict]) -> List[Dict[str, Any]]:
        """提取词素（前缀、后缀、词根、词缀）"""
        morphemes = []
        seen = set()

        for template in templates:
            t_name = template['name'].lower()
            params = template['params']

            morpheme = None

            # 词缀：{{af|en|im-|possible}}
            if t_name in ('af', 'affix', 'af+'):
                if '2' in params and '3' in params:
                    morpheme = {
                        'form': params['2'],
                        'type': 'affix',
                        'base': params['3'],
                    }

            # 前缀：{{prefix|en|un-|happy}}
            elif t_name in ('prefix', 'prefix+'):
                if '2' in params and '3' in params:
                    morpheme = {
                        'form': params['2'],
                        'type': 'prefix',
                        'base': params['3'],
                    }

            # 后缀：{{suffix|en|happy|-ness}}
            elif t_name in ('suffix', 'suffix+'):
                if '2' in params and '3' in params:
                    morpheme = {
                        'form': params['3'],
                        'type': 'suffix',
                        'base': params['2'],
                    }

            # 复合词：{{compound|en|bio|logy}}
            elif t_name in ('compound', 'compound+'):
                if '2' in params:
                    morpheme = {
                        'form': params['2'],
                        'type': 'root',
                    }
                if '3' in params:
                    morpheme2 = {
                        'form': params['3'],
                        'type': 'root',
                    }
                    key = (morpheme2['form'], morpheme2['type'])
                    if key not in seen:
                        seen.add(key)
                        morphemes.append(morpheme2)

            if morpheme:
                key = (morpheme['form'], morpheme['type'])
                if key not in seen:
                    seen.add(key)
                    morphemes.append(morpheme)

        return morphemes

    def _extract_relation_words(self, sections: Dict[str, str], section_name: str) -> List[str]:
        """从指定部分提取相关词（派生词、同义词、反义词等）"""
        words = []
        seen = set()

        # 查找匹配的部分（可能有多个，如 "Derived terms 1", "Derived terms 2"）
        for name, content in sections.items():
            if name == section_name or name.startswith(section_name + ' '):
                # 提取 wikilink [[word]] 或 {{l|en|word}}
                # 匹配 [[word]]
                for match in re.finditer(r'\[\[([^\]|]+)(?:\|[^\]]+)?\]\]', content):
                    word = match.group(1).strip()
                    # 去掉冒号开头（如 :Category:）
                    if word and not word.startswith(':') and not word.startswith('Category:'):
                        # 去掉 # 后面的部分
                        if '#' in word:
                            word = word.split('#')[0]
                        if word and word.lower() not in seen:
                            seen.add(word.lower())
                            words.append(word)

                # 匹配 {{l|en|word}} 或 {{m|en|word}}
                for match in re.finditer(r'\{\{(?:l|m|link)\|en\|([^|}]+)', content):
                    word = match.group(1).strip()
                    if word and word.lower() not in seen:
                        seen.add(word.lower())
                        words.append(word)

        return words

    def _extract_pronunciation(self, sections: Dict[str, str], templates: List[Dict]) -> List[Dict[str, str]]:
        """提取发音（IPA 音标，不含音频）"""
        pronunciation = []

        # 从 Pronunciation 部分提取 IPA
        if 'Pronunciation' in sections:
            content = sections['Pronunciation']
            # 匹配 IPA：{{IPA|en|/ɡəʊ/}} 或 {{IPA-en|/ɡəʊ/}}
            for match in re.finditer(r'\{\{IPA(?:-en)?\|(?:en\|)?/?([^|}/]+)/?\}\}', content):
                ipa = match.group(1).strip()
                if ipa:
                    pronunciation.append({'type': 'IPA', 'value': '/' + ipa + '/'})

            # 匹配 /音标/ 格式
            for match in re.finditer(r'/(?:[^/\s]+)/', content):
                ipa = match.group(0)
                if ipa and len(ipa) > 2:
                    # 避免重复
                    if not any(p['value'] == ipa for p in pronunciation):
                        pronunciation.append({'type': 'IPA', 'value': ipa})

        return pronunciation

    def _extract_examples(self, sections: Dict[str, str]) -> List[str]:
        """提取例句"""
        examples = []

        for section_name, section_content in sections.items():
            # 只从词性部分提取例句
            if section_name in ('Noun', 'Verb', 'Adjective', 'Adverb') or \
               section_name.startswith(('Noun ', 'Verb ', 'Adjective ', 'Adverb ')):
                # 匹配 #* 或 #: 开头的例句行
                for line in section_content.split('\n'):
                    line = line.strip()
                    if line.startswith('#*') or line.startswith('#:'):
                        example = self._clean_wikitext(line[2:])
                        if example and len(example) > 5:
                            examples.append(example)

        return examples[:20]  # 最多保留 20 个例句

    def _extract_usage_notes(self, sections: Dict[str, str]) -> List[str]:
        """提取用法说明"""
        usage_notes = []

        if 'Usage notes' in sections:
            content = sections['Usage notes']
            # 提取纯文本段落
            for line in content.split('\n'):
                line = line.strip()
                if line and not line.startswith('*') and not line.startswith('#'):
                    note = self._clean_wikitext(line)
                    if note and len(note) > 5:
                        usage_notes.append(note)

        return usage_notes

    def _clean_wikitext(self, text: str) -> str:
        """清理 wikitext 标记，提取纯文本"""
        if not text:
            return ''

        # 去掉 [[link|text]] 或 [[link]]，保留 text 或 link
        text = re.sub(r'\[\[([^\]|]+)\|([^\]]+)\]\]', r'\2', text)
        text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)

        # 去掉 {{template|...}}，保留最后一个参数或空
        text = re.sub(r'\{\{[^}]+\}\}', '', text)

        # 去掉 ''italic'' 和 '''bold'''
        text = re.sub(r"'''([^']+)'''", r'\1', text)
        text = re.sub(r"''([^']+)''", r'\1', text)

        # 去掉 HTML 标签
        text = re.sub(r'<[^>]+>', '', text)

        # 去掉行首标记
        text = re.sub(r'^[#*:;\s]+', '', text)

        # 去掉多余空格
        text = re.sub(r'\s+', ' ', text).strip()

        return text


def main():
    parser = argparse.ArgumentParser(description='Wiktionary 原始 XML 英语词条提取器')
    parser.add_argument('--input', required=True, help='输入 XML 文件路径')
    parser.add_argument('--output', required=True, help='输出 JSONL 文件路径')
    parser.add_argument('--limit', type=int, default=0, help='限制处理的页数（0=不限制）')
    args = parser.parse_args()

    print(f"{'='*70}")
    print(f"🔧 Wiktionary 英语词条提取器")
    print(f"{'='*70}")
    print(f"  输入文件: {args.input}")
    print(f"  输出文件: {args.output}")
    if args.limit > 0:
        print(f"  限制页数: {args.limit}")
    print(f"  解析引擎: {'mwparserfromhell' if HAS_MWPARSER else '正则表达式（兜底）'}")
    print(f"{'='*70}")
    print()

    extractor = WiktionaryEnglishExtractor()
    start_time = time.time()
    count = 0
    english_count = 0

    with open(args.output, 'w', encoding='utf-8') as out_f:
        # 流式解析 XML
        context = ET.iterparse(args.input, events=('end',))
        for event, elem in context:
            if elem.tag.endswith('page'):
                count += 1

                # 进度显示
                if count % 10000 == 0:
                    elapsed = time.time() - start_time
                    speed = count / elapsed if elapsed > 0 else 0
                    print(f"  已处理 {count:,} 页, 英语词条: {english_count:,}, "
                          f"速度: {speed:,.0f} 页/秒, 耗时: {elapsed:.1f}秒")

                # 提取英语词条
                entry = extractor.extract_page(elem)
                if entry:
                    english_count += 1
                    out_f.write(json.dumps(entry, ensure_ascii=False) + '\n')

                # 限制页数
                if args.limit > 0 and count >= args.limit:
                    break

                # 清理元素以释放内存
                elem.clear()

    elapsed = time.time() - start_time
    speed = count / elapsed if elapsed > 0 else 0

    print()
    print(f"{'='*70}")
    print(f"📊 提取结果统计")
    print(f"{'='*70}")
    print(f"  总处理页数:          {count:,}")
    print(f"  英语词条数:          {english_count:,} ({english_count/count*100:.1f}%)" if count > 0 else "")
    print(f"  有词源的词条:        {extractor.stats['pages_with_etymology']:,}")
    print(f"  有词形变化的词条:    {extractor.stats['pages_with_inflection']:,}")
    print(f"  有词素的词条:        {extractor.stats['pages_with_morphemes']:,}")
    print(f"  有派生词的词条:      {extractor.stats['pages_with_derived']:,}")
    print(f"  有同义词的词条:      {extractor.stats['pages_with_synonyms']:,}")
    print(f"  有反义词的词条:      {extractor.stats['pages_with_antonyms']:,}")
    print(f"  解析错误数:          {extractor.stats['errors']:,}")
    print(f"  总耗时:              {elapsed:.1f}秒")
    print(f"  处理速度:            {speed:,.0f} 页/秒")
    print(f"{'='*70}")
    print(f"✅ 提取完成！输出文件: {args.output}")
    print(f"   测试命令: python3 morpheme/check_extracted.py --input {args.output} --word go")


if __name__ == '__main__':
    main()
