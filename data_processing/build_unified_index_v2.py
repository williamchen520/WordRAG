#!/usr/bin/env python3
"""
统一索引构建器 v2.0（分层联合检索架构 - 索引层 + 分类槽）

在 v1.0 基础上增加：按各自词典特点做分类槽，不统一。
- kaikki（维基词典）：三种形态学分类（屈折、派生、形态音位），七八十个分类槽
- WordNet：语义关系分类 + 词性 + synset
- Etymology DB：词源关系分类 + 词素类型 + 语言分类

核心原则：
- 数据层保持独立，不做任何修改
- 索引层只存引用，不存完整数据
- 每个数据源在 sources 数组里有自己的分类信息，不统一
- 查询时按数据源分组，每个数据源用自己的分类槽展示

用法:
  python3 morpheme/build_unified_index_v2.py \
    --kaikki ./data/sources/kaikki.org-dictionary-English.jsonl \
    --wordnet ./data/sources/wordnet.jsonl \
    --etymology-db ./data/sources/etymology_db.jsonl \
    --output-dir ./data/unified_index_v2/
"""

import argparse
import json
import os
import sys
from collections import defaultdict

# wordnet 的「字段 → relation_type」与「relation_type → 分类槽」只有一份权威定义，
# 不许在这里再抄一遍（V11.32 之前这里手抄的 6 项漏了 11 个字段，源里约 30 万条
# 关系因此一条都没进库）。导入失败必须**响亮地报错**，不许静默退回旧表。
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from wordnet_fields import (  # noqa: E402
    FIELD_TO_RELATION_TYPE as WORDNET_FIELD_MAPPING,
    classify as wordnet_classify,
)
from morph_text import (  # noqa: E402
    clean_template_arg, is_morphophonology_form, is_placeholder_form,
)


# ============================================================================
# 分类器：按各自词典特点做分类
# ============================================================================

class KaikkiClassifier:
    """kaikki（维基词典）分类器：三种形态学分类"""
    
    @staticmethod
    def classify_infection(form):
        """屈折形态学分类"""
        tags = form.get('tags', []) if isinstance(form, dict) else []
        tags_set = set(tags)
        
        # 动词屈折
        if 'past' in tags_set and 'participle' not in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '动词-过去式'}
        if 'present' in tags_set and 'participle' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '动词-现在分词'}
        if 'past' in tags_set and 'participle' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '动词-过去分词'}
        if 'present' in tags_set and 'singular' in tags_set and 'third-person' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '动词-第三人称单数现在式'}
        if 'present' in tags_set and 'plural' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '动词-复数现在式'}
        
        # 名词屈折
        if 'plural' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '名词-复数'}
        if 'possessive' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '名词-所有格'}
        
        # 形容词/副词屈折
        if 'comparative' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '形容词/副词-比较级'}
        if 'superlative' in tags_set:
            return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '形容词/副词-最高级'}
        
        # 其他
        return {'category': '形态学', 'sub_category': '屈折形态学', 'detail_category': '其他屈折变化'}
    
    @staticmethod
    def classify_derivation(word, derived_word):
        """派生形态学分类"""
        word = word.lower()
        derived = derived_word.lower()
        
        # 前缀派生
        prefixes = ['un-', 're-', 'pre-', 'dis-', 'in-', 'im-', 'ir-', 'il-', 'over-', 'under-', 
                    'out-', 'up-', 'down-', 'mis-', 'anti-', 'auto-', 'co-', 'counter-', 'de-',
                    'ex-', 'extra-', 'hyper-', 'hypo-', 'inter-', 'intra-', 'macro-', 'micro-',
                    'mid-', 'mini-', 'mono-', 'multi-', 'non-', 'over-', 'post-', 'pro-', 'proto-',
                    'pseudo-', 'quasi-', 'semi-', 'sub-', 'super-', 'supra-', 'trans-', 'tri-',
                    'ultra-', 'uni-', 'with-', 'a-', 'ab-', 'ad-', 'ambi-', 'amphi-', 'ana-',
                    'ante-', 'apo-', 'arch-', 'bi-', 'cata-', 'circum-', 'com-', 'con-', 'contra-',
                    'crypto-', 'demi-', 'di-', 'dia-', 'dys-', 'en-', 'em-', 'epi-', 'eu-', 'exo-',
                    'hemi-', 'hetero-', 'homo-', 'hydro-', 'hypo-', 'iso-', 'meta-', 'neo-', 'omni-',
                    'ortho-', 'paleo-', 'para-', 'peri-', 'pleo-', 'poly-', 'preter-', 'retro-',
                    'se-', 'self-', 'step-', 'tele-', 'vice-']
        
        for prefix in prefixes:
            prefix_clean = prefix.rstrip('-')
            if derived.startswith(prefix_clean) and derived != word:
                # 检查去掉前缀后是否包含原词
                rest = derived[len(prefix_clean):]
                if rest == word or word.startswith(rest) or rest.startswith(word):
                    return {'category': '形态学', 'sub_category': '派生形态学', 'detail_category': f'前缀派生-{prefix}'}
        
        # 后缀派生
        suffixes = ['-ness', '-ly', '-tion', '-sion', '-ment', '-able', '-ible', '-ful', '-less',
                    '-ous', '-ive', '-al', '-ial', '-ic', '-ical', '-ist', '-ism', '-ity', '-ty',
                    '-ence', '-ance', '-er', '-or', '-ar', '-ist', '-eer', '-ize', '-ise', '-en',
                    '-fy', '-ify', '-ate', '-ish', '-like', '-y', '-ly', '-ward', '-wards', '-wise',
                    '-dom', '-hood', '-ship', '-age', '-ure', '-ture', '-ant', '-ent', '-ory', '-ary',
                    '-an', '-ian', '-ese', '-ite', '-esque', '-ish', '-oid', '-o', '-a', '-um', '-us',
                    '-on', '-ion', '-ation', '-ition', '-tion', '-sion', '-xion', '-ment', '-ness',
                    '-ity', '-ty', '-ence', '-ance', '-ancy', '-ency', '-itude', '-tude', '-ism',
                    '-ist', '-ite', '-ite', '-ary', '-ory', '-er', '-or', '-ar', '-ant', '-ent']
        
        for suffix in suffixes:
            suffix_clean = suffix.lstrip('-')
            if derived.endswith(suffix_clean) and derived != word:
                # 检查去掉后缀后是否包含原词
                rest = derived[:-len(suffix_clean)]
                if rest == word or word.startswith(rest) or rest.startswith(word):
                    return {'category': '形态学', 'sub_category': '派生形态学', 'detail_category': f'后缀派生-{suffix}'}
        
        # 词性转换（通过词缀判断）
        if derived.endswith('ness'):
            return {'category': '形态学', 'sub_category': '派生形态学', 'detail_category': '词性转换-名词化'}
        if derived.endswith('ly'):
            return {'category': '形态学', 'sub_category': '派生形态学', 'detail_category': '词性转换-副词化'}
        if derived.endswith('ize') or derived.endswith('ise') or derived.endswith('ify') or derived.endswith('fy'):
            return {'category': '形态学', 'sub_category': '派生形态学', 'detail_category': '词性转换-动词化'}
        if derived.endswith('ful') or derived.endswith('ous') or derived.endswith('ive') or derived.endswith('al') or derived.endswith('ic'):
            return {'category': '形态学', 'sub_category': '派生形态学', 'detail_category': '词性转换-形容词化'}
        
        # 其他派生
        return {'category': '形态学', 'sub_category': '派生形态学', 'detail_category': '其他派生词'}
    
    @staticmethod
    def classify_morphophonology(morpheme, template_name=''):
        """形态音位学分类"""
        morpheme = morpheme.lower()
        
        # 词根
        if morpheme.startswith('*') or 'root' in template_name.lower() or 'etymon' in template_name.lower():
            # 按语言分类
            if 'pie' in morpheme or 'proto-indo-european' in morpheme:
                return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词根-原始印欧语(PIE)'}
            if 'latin' in morpheme or morpheme.startswith('*latin'):
                return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词根-拉丁语'}
            if 'greek' in morpheme or morpheme.startswith('*greek'):
                return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词根-希腊语'}
            if 'germanic' in morpheme or 'old english' in morpheme or 'proto-germanic' in morpheme:
                return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词根-日耳曼语'}
            if 'french' in morpheme or 'middle french' in morpheme or 'old french' in morpheme:
                return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词根-法语'}
            return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词根-其他语言'}
        
        # 前缀
        if morpheme.endswith('-') or 'prefix' in template_name.lower():
            return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词缀-前缀'}
        
        # 后缀
        if morpheme.startswith('-') or 'suffix' in template_name.lower():
            return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词缀-后缀'}
        
        # 中缀
        if 'infix' in template_name.lower():
            return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '词缀-中缀'}
        
        # 复合词
        if 'compound' in template_name.lower():
            return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '复合词'}
        
        # 其他
        return {'category': '形态学', 'sub_category': '形态音位学', 'detail_category': '其他词素'}


class WordNetClassifier:
    """WordNet 分类器：语义关系分类 + 词性 + synset

    分类槽本体不在这里 —— 在 `wordnet_fields.RELATION_CATEGORIES`（唯一权威）。
    这里只是薄包装，免得同一张表又出现第二份实现（铁律 1）。
    """

    @staticmethod
    def classify_relation(relation_type, pos=''):
        """语义关系分类（委托给 wordnet_fields.classify）"""
        return wordnet_classify(relation_type, pos)


class EtymologyDBClassifier:
    """Etymology DB 分类器：词源关系分类 + 词素类型 + 语言分类"""
    
    @staticmethod
    def classify_morpheme(morpheme_type='', source_language=''):
        """词素分类"""
        # 词素类型
        type_map = {
            'root': {'category': '词源关系', 'sub_category': '词素类型', 'detail_category': '词根'},
            'prefix': {'category': '词源关系', 'sub_category': '词素类型', 'detail_category': '前缀'},
            'suffix': {'category': '词源关系', 'sub_category': '词素类型', 'detail_category': '后缀'},
            'infix': {'category': '词源关系', 'sub_category': '词素类型', 'detail_category': '中缀'},
            'circumfix': {'category': '词源关系', 'sub_category': '词素类型', 'detail_category': '前后缀'},
        }
        
        result = type_map.get(morpheme_type, {
            'category': '词源关系', 'sub_category': '词素类型', 'detail_category': '其他词素'
        })
        
        # 加上语言分类
        if source_language:
            result = result.copy()
            result['language'] = EtymologyDBClassifier._classify_language(source_language)
        
        return result
    
    @staticmethod
    def classify_etymology_relation(relation_type='', related_language=''):
        """词源关系分类"""
        relation_map = {
            'has_root': {'category': '词源关系', 'sub_category': '词源关系类型', 'detail_category': '有词根（has_root）'},
            'borrowed_from': {'category': '词源关系', 'sub_category': '词源关系类型', 'detail_category': '借自（borrowed_from）'},
            'inherited_from': {'category': '词源关系', 'sub_category': '词源关系类型', 'detail_category': '继承自（inherited_from）'},
            'derived_from': {'category': '词源关系', 'sub_category': '词源关系类型', 'detail_category': '派生自（derived_from）'},
            'etymologically_related_to': {'category': '词源关系', 'sub_category': '词源关系类型', 'detail_category': '词源相关（etymologically_related_to）'},
            'cognate': {'category': '词源关系', 'sub_category': '词源关系类型', 'detail_category': '同源词（cognate）'},
        }
        
        result = relation_map.get(relation_type, {
            'category': '词源关系', 'sub_category': '词源关系类型', 'detail_category': relation_type or '其他词源关系'
        })
        
        # 加上语言分类
        if related_language:
            result = result.copy()
            result['language'] = EtymologyDBClassifier._classify_language(related_language)
        
        return result
    
    @staticmethod
    def _classify_language(language):
        """语言分类"""
        language = language.lower()
        
        if 'proto-indo-european' in language or 'pie' in language:
            return '原始印欧语（PIE）'
        if 'proto-germanic' in language or 'germanic' in language:
            return '日耳曼语'
        if 'old english' in language or 'anglo-saxon' in language:
            return '古英语'
        if 'middle english' in language:
            return '中古英语'
        if 'old norse' in language or 'norse' in language:
            return '古诺斯语'
        if 'latin' in language:
            return '拉丁语'
        if 'greek' in language:
            return '希腊语'
        if 'french' in language:
            return '法语'
        if 'italian' in language:
            return '意大利语'
        if 'spanish' in language:
            return '西班牙语'
        if 'portuguese' in language:
            return '葡萄牙语'
        if 'german' in language:
            return '德语'
        if 'dutch' in language:
            return '荷兰语'
        if 'celtic' in language:
            return '凯尔特语'
        if 'slavic' in language:
            return '斯拉夫语'
        if 'indian' in language or 'sanskrit' in language:
            return '印度-伊朗语'
        if 'arabic' in language:
            return '阿拉伯语'
        if 'hebrew' in language:
            return '希伯来语'
        if 'chinese' in language:
            return '汉语'
        if 'japanese' in language:
            return '日语'
        
        return language


# ============================================================================
# 统一索引构建器
# ============================================================================

class UnifiedIndexBuilder:
    """统一索引构建器 v2.0（带分类槽）"""
    
    def __init__(self):
        # 统一索引：key = (word, target, relation_type), value = {sources: []}
        self.relations = {}
        self.stats = defaultdict(int)
        self.category_stats = defaultdict(lambda: defaultdict(int))  # 按数据源统计分类
    
    def _add_relation(self, word, target, relation_type, source, ref, categories=None, extra=None):
        """添加一个关系到统一索引
        
        extra: 该数据源自己的细节（tags/schema/morpheme_type/pos 等），
               会并入 categories 顶层，最终落到数据库 relation_categories.extra 列，
               供前端按标签过滤。
        """
        word = word.lower().strip()
        target = target.lower().strip()

        # 最后一道闸：任何路径（kaikki forms / etymology_db / 模板）都不许把
        # 占位符或未清洗的模板标记写成关系目标。
        if is_placeholder_form(target) or '<id:' in target:
            return

        if not word or not target or word == target:
            return
        
        key = (word, target, relation_type)
        is_new_relation = key not in self.relations
        
        if is_new_relation:
            self.relations[key] = {
                'word': word,
                'target': target,
                'relation_type': relation_type,
                'sources': []
            }
        
        # 检查这个来源是否已经存在
        source_exists = False
        for s in self.relations[key]['sources']:
            if s['source'] == source:
                source_exists = True
                break
        
        if not source_exists:
            # 合并分类槽 + 该源自己的细节标签（tags/schema/morpheme_type/pos...）
            merged_cat = None
            if categories or extra:
                merged_cat = dict(categories) if categories else {}
                if extra:
                    for k, v in extra.items():
                        if v not in (None, '', [], {}):
                            merged_cat[k] = v

            source_entry = {
                'source': source,
                'ref': ref
            }
            if merged_cat:
                source_entry['categories'] = merged_cat
            self.relations[key]['sources'].append(source_entry)
            
            # 统计分类
            if merged_cat:
                cat_key = f"{merged_cat.get('category', '')}/{merged_cat.get('sub_category', '')}/{merged_cat.get('detail_category', '')}"
                self.category_stats[source][cat_key] += 1

            # 只在**真的新增了一条关系**时计数。旧版按「新增一个 source」计数，
            # 多源重复命中时关系只保留一次、统计却每次加 → 多报 11.2%；改成
            # 按 key 首次出现计数，index_meta 才与 relations 行数守恒。
            if is_new_relation:
                self.stats[relation_type] += 1
    
    def extract_from_kaikki(self, filepath):
        """从 kaikki.org 提取关系（带分类）"""
        print(f"  从 kaikki.org 提取关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    # 1. 屈折形态学（forms 字段）
                    forms = r.get('forms', [])
                    for form in forms:
                        if isinstance(form, dict):
                            form_word = form.get('form', '').lower().strip()
                            if is_placeholder_form(form_word):
                                # 部分屈折表把「无此形态」写成 `-`；它不是词形
                                continue
                            if form_word and form_word != word:
                                categories = KaikkiClassifier.classify_infection(form)
                                self._add_relation(
                                    word, form_word, 'inflection', 'kaikki',
                                    {'line_num': line_num, 'tags': form.get('tags', [])},
                                    categories,
                                    extra={'tags': form.get('tags', [])}
                                )
                    
                    # 2. 派生形态学（derived 字段）
                    derived = r.get('derived', [])
                    for d in derived:
                        if isinstance(d, dict):
                            derived_word = d.get('word', '').lower().strip()
                            derived_tags = d.get('tags', [])
                        elif isinstance(d, str):
                            derived_word = d.lower().strip()
                            derived_tags = []
                        else:
                            continue
                        if derived_word and derived_word != word:
                            categories = KaikkiClassifier.classify_derivation(word, derived_word)
                            self._add_relation(
                                word, derived_word, 'derivation', 'kaikki',
                                {'line_num': line_num, 'tags': derived_tags},
                                categories,
                                extra={'tags': derived_tags}
                            )
                    
                    # 3. 形态音位学（etymology_templates 字段，提取词素）
                    etymology_templates = r.get('etymology_templates', [])
                    for t in etymology_templates:
                        if isinstance(t, dict):
                            args = t.get('args', {})
                            template_name = t.get('name', '')
                            for arg_key, arg_val in args.items():
                                form = clean_template_arg(arg_val)
                                if (form and len(form) < 50
                                        and is_morphophonology_form(form, template_name)):
                                    form = form.lower()
                                    categories = KaikkiClassifier.classify_morphophonology(
                                        form, template_name)
                                    self._add_relation(
                                        word, form, 'morphophonology', 'kaikki',
                                        {'line_num': line_num, 'template': template_name},
                                        categories,
                                        extra={'template': template_name}
                                    )
                    
                    # 4. 语义关系
                    # kaikki 的字段名和 wordnet 不完全一样（`related` 对 `related_words`、
                    # `coordinate_terms` 对无），所以这张「字段 → 类型」小表只能留在这里；
                    # 但右边的**类型**必须都是 `wordnet_fields.RELATION_CATEGORIES` 的键 ——
                    # 否则分类会落到「语义关系 / 其他」，前端按大类分组时会进「其他」。
                    # 这条由 tests/check_relation_names.py §1 守着。
                    semantic_fields = {
                        'synonyms': 'synonym',
                        'antonyms': 'antonym',
                        'hypernyms': 'hypernym',
                        'hyponyms': 'hyponym',
                        'meronyms': 'meronym',
                        'coordinate_terms': 'coordinate',
                        'related': 'related',
                    }
                    
                    for field, rel_type in semantic_fields.items():
                        items = r.get(field, [])
                        for item in items:
                            if isinstance(item, dict):
                                target_word = item.get('word', '').lower().strip()
                            elif isinstance(item, str):
                                target_word = item.lower().strip()
                            else:
                                continue
                            if target_word and target_word != word:
                                # 分类槽走唯一权威 `wordnet_fields.classify()`（V11.89）。
                                # 原来这里是 `{'category': '语义关系', 'sub_category': rel_type,
                                # 'detail_category': field}` —— 直接把**英文字段名**写进分类槽，
                                # 于是同一个界面里 kaikki 是 `related`、wordnet 是「相关关系」，
                                # 两套口径并存（库里 183,041 行）。V11.33 只回填了反义那一种，
                                # 生产者没改，等于重建一次索引就会把反义的中文也打回英文。
                                categories = wordnet_classify(rel_type)
                                self._add_relation(
                                    word, target_word, rel_type, 'kaikki',
                                    {'line_num': line_num},
                                    categories
                                )
                    
                    count += 1
                    if count % 100000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def extract_from_wordnet(self, filepath, only_types=None):
        """从 WordNet 提取关系（带分类）

        only_types: 只提取这些 relation_type（None = 全部 17 种）。
                    给增量回填用，好把内存压在「要补的那几种」上；
                    映射与分类仍然走同一条代码路径，不另写一套。
        """
        print(f"\n  从 WordNet 提取关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    pos = r.get('pos', '')
                    if not word:
                        continue
                    
                    # WordNet 关系字段映射 —— 唯一权威在 data_processing/wordnet_fields.py
                    for field, rel_type in WORDNET_FIELD_MAPPING.items():
                        if only_types is not None and rel_type not in only_types:
                            continue
                        targets = r.get(field, [])
                        if not targets:
                            continue
                        
                        for target in targets:
                            if isinstance(target, str):
                                target_word = target.lower().strip()
                            elif isinstance(target, dict):
                                target_word = target.get('word', '').lower().strip()
                            else:
                                continue
                            
                            if target_word and target_word != word:
                                categories = WordNetClassifier.classify_relation(rel_type, pos)
                                self._add_relation(
                                    word, target_word, rel_type, 'wordnet',
                                    {'line_num': line_num, 'pos': pos},
                                    categories
                                )
                    
                    count += 1
                    if count % 20000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def extract_from_etymology_db(self, filepath):
        """从 Etymology DB 提取关系（带分类）"""
        print(f"\n  从 Etymology DB 提取关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    # 1. 词素关系（morphemes 字段）
                    morphemes = r.get('morphemes', [])
                    for m in morphemes:
                        if isinstance(m, dict):
                            morpheme_form = m.get('form', '').lower().strip()
                            morpheme_type = m.get('type', 'root')
                            source_language = m.get('source_language', '')
                        elif isinstance(m, str):
                            morpheme_form = m.lower().strip()
                            morpheme_type = 'root'
                            source_language = ''
                        else:
                            continue

                        # etymology_db 是**旧产物**时也可能带未闭合的 <id:…；
                        # 在消费端再洗一次，别让它在重建主库时复活。
                        morpheme_form = clean_template_arg(morpheme_form)
                        if is_placeholder_form(morpheme_form):
                            continue
                        # WO-25/Q4=B：Etymology DB 没有模板名，只能靠 morpheme_type
                        # 判「中间连字符」；root 型的 `ine-pro` / `well-known` 一律不收。
                        if ('-' in morpheme_form
                                and not morpheme_form.startswith('-')
                                and not morpheme_form.endswith('-')
                                and morpheme_type not in ('prefix', 'suffix', 'affix')):
                            continue

                        if morpheme_form and morpheme_form != word:
                            categories = EtymologyDBClassifier.classify_morpheme(morpheme_type, source_language)
                            self._add_relation(
                                word, morpheme_form, 'morphophonology', 'etymology_db',
                                {
                                    'line_num': line_num,
                                    'morpheme_type': morpheme_type,
                                    'source_language': source_language
                                },
                                categories,
                                extra={'morpheme_type': morpheme_type,
                                       'source_language': source_language}
                            )
                    
                    # 2. 词源关系（etymology.etymology_relations 字段）
                    etym = r.get('etymology', {})
                    etym_relations = etym.get('etymology_relations', [])
                    for er in etym_relations:
                        if isinstance(er, dict):
                            rel_type = er.get('relation_type', '')
                            related_word = er.get('related_word', '').lower().strip()
                            related_language = er.get('related_language', '')
                            
                            if related_word and related_word != word:
                                categories = EtymologyDBClassifier.classify_etymology_relation(rel_type, related_language)
                                # 词源关系统一用 etymology_relation 类型
                                self._add_relation(
                                    word, related_word, 'etymology_relation', 'etymology_db',
                                    {
                                        'line_num': line_num,
                                        'relation_type': rel_type,
                                        'related_language': related_language
                                    },
                                    categories,
                                    extra={'etymology_relation_type': rel_type,
                                           'related_language': related_language}
                                )
                    
                    count += 1
                    if count % 50000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def extract_from_unimorph(self, filepath):
        """从 UniMorph 关系数据提取屈折形态（补充 kaikki 的 inflection）
        
        输入格式见 convert_unimorph_to_jsonl.py 产出：
        {word, target, relation_type: 'inflection', tags: [...], unimorph_schema}
        """
        print(f"\n  从 UniMorph 提取屈折关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    target = r.get('target', '').lower().strip()
                    if not word or not target or word == target:
                        continue
                    
                    tags = r.get('tags', [])
                    schema = r.get('unimorph_schema', '')
                    categories = KaikkiClassifier.classify_infection({'tags': tags})
                    self._add_relation(
                        word, target, 'inflection', 'unimorph',
                        {'line_num': line_num, 'tags': tags, 'schema': schema},
                        categories,
                        extra={'tags': tags, 'schema': schema}
                    )
                    
                    count += 1
                    if count % 100000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def extract_from_morpholex(self, filepath):
        """从 MorphoLex 词素数据提取形态音位学关系（补充词素覆盖）
        
        输入格式见 convert_morpholex_to_jsonl.py 产出：
        {word, pos, nmorph, prs_signature, segmentation,
         morphemes: [{form, type}], source: 'morpholex'}
        """
        print(f"\n  从 MorphoLex 提取词素关系: {filepath}")
        
        count = 0
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    for m in r.get('morphemes', []):
                        if isinstance(m, dict):
                            morpheme_form = m.get('form', '').lower().strip()
                            morpheme_type = m.get('type', 'root')
                        elif isinstance(m, str):
                            morpheme_form = m.lower().strip()
                            morpheme_type = 'root'
                        else:
                            continue
                        
                        if not morpheme_form or morpheme_form == word:
                            continue
                        
                        categories = EtymologyDBClassifier.classify_morpheme(morpheme_type, '')
                        self._add_relation(
                            word, morpheme_form, 'morphophonology', 'morpholex',
                            {'line_num': line_num, 'morpheme_type': morpheme_type,
                             'pos': r.get('pos', '')},
                            categories,
                            extra={'morpheme_type': morpheme_type,
                                   'pos': r.get('pos', ''),
                                   'prs_signature': r.get('prs_signature', '')}
                        )
                    
                    count += 1
                    if count % 50000 == 0:
                        print(f"    已处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
                        
                except Exception as e:
                    if line_num <= 5:
                        print(f"    ⚠️  第 {line_num} 行解析失败: {e}")
                    continue
        
        print(f"    完成，处理 {count:,} 条，索引关系 {len(self.relations):,} 个")
    
    def build_indexes(self, output_dir):
        """构建正向索引、倒排索引、位图索引、分类索引"""
        print(f"\n  构建索引...")
        
        os.makedirs(output_dir, exist_ok=True)
        
        # 1. 统一关系索引（完整的关系列表）
        print(f"    保存统一关系索引...")
        relations_list = list(self.relations.values())
        with open(os.path.join(output_dir, 'unified_relations.jsonl'), 'w', encoding='utf-8') as f:
            for r in relations_list:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
        
        # 2. 正向索引：word -> [relations]
        print(f"    构建正向索引...")
        forward_index = defaultdict(list)
        for r in relations_list:
            forward_index[r['word']].append(r)
        
        with open(os.path.join(output_dir, 'forward_index.json'), 'w', encoding='utf-8') as f:
            json.dump(forward_index, f, ensure_ascii=False)
        
        # 3. 倒排索引：target -> [relations]
        print(f"    构建倒排索引...")
        inverted_index = defaultdict(list)
        for r in relations_list:
            inverted_index[r['target']].append(r)
        
        with open(os.path.join(output_dir, 'inverted_index.json'), 'w', encoding='utf-8') as f:
            json.dump(inverted_index, f, ensure_ascii=False)
        
        # 4. 位图索引：relation_type -> {word: set of targets}
        print(f"    构建位图索引...")
        bitmap_index = defaultdict(lambda: defaultdict(set))
        for r in relations_list:
            bitmap_index[r['relation_type']][r['word']].add(r['target'])
        
        bitmap_serializable = {}
        for rel_type, word_map in bitmap_index.items():
            bitmap_serializable[rel_type] = {
                word: list(targets) for word, targets in word_map.items()
            }
        
        with open(os.path.join(output_dir, 'bitmap_index.json'), 'w', encoding='utf-8') as f:
            json.dump(bitmap_serializable, f, ensure_ascii=False)
        
        # 5. 分类索引：source -> category -> sub_category -> detail_category -> [relations]
        print(f"    构建分类索引...")
        category_index = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
        
        for r in relations_list:
            for source_info in r.get('sources', []):
                source = source_info.get('source', '')
                categories = source_info.get('categories', {})
                if categories:
                    cat = categories.get('category', '未分类')
                    sub_cat = categories.get('sub_category', '未分类')
                    detail_cat = categories.get('detail_category', '未分类')
                    category_index[source][cat][sub_cat][detail_cat].append({
                        'word': r['word'],
                        'target': r['target'],
                        'relation_type': r['relation_type']
                    })
        
        with open(os.path.join(output_dir, 'category_index.json'), 'w', encoding='utf-8') as f:
            json.dump(category_index, f, ensure_ascii=False)
        
        # 6. 索引元数据
        print(f"    保存索引元数据...")
        meta = {
            'total_relations': len(relations_list),
            'total_words': len(forward_index),
            'total_targets': len(inverted_index),
            'relation_types': dict(self.stats),
            'sources': ['kaikki', 'wordnet', 'etymology_db', 'unimorph', 'morpholex'],
            'category_stats': {k: dict(v) for k, v in self.category_stats.items()},
            'index_version': '2.0',
            'architecture': 'layered_unified_retrieval_with_categories',
            'category_principle': '按各自词典特点做分类槽，不统一'
        }
        
        with open(os.path.join(output_dir, 'index_meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        
        print(f"    完成！")
        print(f"\n  📊 索引统计:")
        print(f"    总关系数: {len(relations_list):,}")
        print(f"    总单词数: {len(forward_index):,}")
        print(f"    总目标词数: {len(inverted_index):,}")
        print(f"    关系类型分布:")
        for rel_type, count in sorted(self.stats.items(), key=lambda x: -x[1]):
            print(f"      {rel_type:25s}: {count:,}")
        
        print(f"\n  📂 分类槽统计（按数据源）:")
        for source, cats in self.category_stats.items():
            print(f"    [{source}]")
            for cat_key, count in sorted(cats.items(), key=lambda x: -x[1])[:10]:
                print(f"      {cat_key:60s}: {count:,}")


def main():
    parser = argparse.ArgumentParser(description='统一索引构建器 v2.0（带分类槽，按各自词典特点分类）')
    parser.add_argument('--kaikki', required=True, help='kaikki.org 数据文件 (jsonl)')
    parser.add_argument('--wordnet', required=True, help='WordNet 数据文件 (jsonl)')
    parser.add_argument('--etymology-db', required=True, help='Etymology DB 数据文件 (jsonl)')
    parser.add_argument('--unimorph', help='UniMorph 关系数据文件 (jsonl，可选)')
    parser.add_argument('--morpholex', help='MorphoLex 词素数据文件 (jsonl，可选)')
    parser.add_argument('--output-dir', required=True, help='索引输出目录')
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("🔗 统一索引构建器 v2.0（分层联合检索架构 + 分类槽）")
    print("=" * 70)
    print(f"  数据源:")
    print(f"    kaikki: {args.kaikki}")
    print(f"    wordnet: {args.wordnet}")
    print(f"    etymology_db: {args.etymology_db}")
    print(f"  输出目录: {args.output_dir}")
    print("=" * 70)
    print()
    print("  分类原则：按各自词典特点做分类槽，不统一")
    print("    - kaikki（维基词典）：三种形态学分类（屈折、派生、形态音位）")
    print("    - WordNet：语义关系分类 + 词性 + synset")
    print("    - Etymology DB：词源关系分类 + 词素类型 + 语言分类")
    print("=" * 70)
    
    builder = UnifiedIndexBuilder()
    
    # 从各个数据源提取关系
    builder.extract_from_kaikki(args.kaikki)
    builder.extract_from_wordnet(args.wordnet)
    builder.extract_from_etymology_db(args.etymology_db)
    if args.unimorph:
        builder.extract_from_unimorph(args.unimorph)
    if args.morpholex:
        builder.extract_from_morpholex(args.morpholex)
    
    # 构建索引
    builder.build_indexes(args.output_dir)
    
    print("\n" + "=" * 70)
    print("✅ 统一索引构建完成（v2.0，带分类槽）！")
    print(f"   输出目录: {args.output_dir}")
    print(f"   索引文件:")
    print(f"     - unified_relations.jsonl  (统一关系索引，带分类)")
    print(f"     - forward_index.json        (正向索引)")
    print(f"     - inverted_index.json       (倒排索引)")
    print(f"     - bitmap_index.json         (位图索引)")
    print(f"     - category_index.json       (分类索引，按数据源分组)")
    print(f"     - index_meta.json           (索引元数据)")
    print("=" * 70)


if __name__ == '__main__':
    main()
