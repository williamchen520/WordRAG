#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""受控翻译第 ② 层：释义模板（`plural of pie` → 「pie 的复数」）。

为什么要有这一层（`docs/TRANSLATION_PLAN.md` 阶段 1）：
- 全库 **982,537 条**释义是模板句（占 2,525,917 条的 **38.90%**），
  它们本来就该是一对一固定译法。
- 交给 MT 的后果是**同一句每次措辞都可能不同**，而且实测错法很稳定：
  `Old French` → 「旧法语」（应为「古法语」）、`"tree" or "wood"` → 「"树"或"森林"」
  （引号被吃掉）。模板层一旦命中，**MT 不得覆盖**（判据 5）。

为什么不在这层翻译尾部：
  `plural of pie` 的尾部 `pie` 是**被指向的词条本身**，不是句子成分。
  原样保留英文，用户看到「pie 的复数」能立刻明白该查 `pie`；
  译成中文反而要猜是哪个词（`pie` 馅饼 / `pie` 喜鹊，两个义项）。
  所以本层只译**框**，尾部一律原样输出。

覆盖哪些框是**量出来**的，不是想出来的
  （`tests/measure_template_patterns.py` 全库 2,380,743 行 / 79.7 s）：

  | 框 | 条数 | 占模板 | 本层 |
  |---|---|---|---|
  | plural of | 368,968 | 37.55% | ✅ |
  | alternative form of | 82,700 | 8.42% | ✅ |
  | third-person singular simple present indicative of | 53,007 | 5.39% | ✅ |
  | present participle and gerund of | 51,124 | 5.20% | ✅ |
  | simple past and past participle of | 48,857 | 4.97% | ✅ |
  | synonym of | 47,928 | 4.88% | ✅ |
  | a surname | 36,251 | 3.69% | ✅ |
  | a surname from | 33,900 | 3.45% | ✅（语言名在表里才认） |
  | initialism of | 27,272 | 2.78% | ✅ |
  | alternative spelling of | 24,347 | 2.48% | ✅ |
  | a number of / a village in / a town in … | 45,000+ | 4.6%+ | ❌ 尾部是**开放地名集**，本层不碰 |

  `a number of places in the United States:` 这类尾部里是地名列表，
  译它需要一张比语言表大两个数量级的地区表 —— 本层**直接放弃**（返回 None），
  让它落到 MT / 人工。**放弃要能看见**：`render()` 返回 None，不是返回半句中文。

反向约束（本模块最重要的一条）：**自由文本一个都不能匹配**。
  模板层的价值在于精确；误伤一条真句子（把 `a kind of tree` 当模板）比漏掉十条更糟，
  因为用户看到的是错译而不是没译。守卫见 `tests/check_def_template.py` §4。

自检：
    python web_service/def_template.py
"""

import re

# ---------------------------------------------------------------- 前置标签
# 释义开头可能有 `(obsolete)` / `(transitive)` 这类语域标签。
# 实测全库模板条目里带标签的只占 2.14%，且标签取值有 13,966 种
# （很多根本不是标签：`(s)`、`(“language”)`、`(without a council)`）——
# 所以这里**只认一张白名单**，白名单外的标签一律不认、整条返回 None（交 MT）。
# 宁可漏，不许猜（铁律 15）。
LABELS = {
    'obsolete': '废弃',
    'archaic': '古旧',
    'dated': '过时',
    'historical': '历史',
    'rare': '罕用',
    'uncommon': '罕用',
    'nonstandard': '非标准',
    'informal': '口语',
    'colloquial': '口语',
    'slang': '俚语',
    'transitive': '及物',
    'intransitive': '不及物',
    'figurative': '比喻',
    'figuratively': '比喻',
    'literally': '字面上',
    'by extension': '引申',
    'chiefly': '主要用于',
    'dialectal': '方言',
    'poetic': '诗歌',
    'humorous': '诙谐',
    'derogatory': '贬义',
    'offensive': '冒犯',
    'vulgar': '粗俗',
    'euphemistic': '委婉',
    'medicine': '医学',
    'law': '法律',
    'nautical': '航海',
    'military': '军事',
    'chemistry': '化学',
    'biology': '生物学',
    'computing': '计算机',
    'grammar': '语法',
}

# ---------------------------------------------------------------- 语言名
# 只收 `tests/measure_template_patterns.py` §2 里**实测出现**的语言名，
# 按出现频次排序（前 12 名覆盖 `a surname from` 的 66.0%）。
# 表里没有的尾部 → render() 返回 None，不猜音译（「古法语」不能写成「旧法语」）。
LANGUAGES = {
    'german': '德语', 'italian': '意大利语', 'french': '法语', 'irish': '爱尔兰语',
    'spanish': '西班牙语', 'polish': '波兰语', 'japanese': '日语',
    'old english': '古英语', 'armenian': '亚美尼亚语', 'dutch': '荷兰语',
    'scottish gaelic': '苏格兰盖尔语', 'arabic': '阿拉伯语', 'middle english': '中古英语',
    'hebrew': '希伯来语', 'latin': '拉丁语', 'ancient greek': '古希腊语', 'greek': '希腊语',
    'chinese': '汉语', 'sanskrit': '梵语', 'russian': '俄语', 'portuguese': '葡萄牙语',
    'welsh': '威尔士语', 'old french': '古法语', 'turkish': '土耳其语', 'swedish': '瑞典语',
    'norwegian': '挪威语', 'danish': '丹麦语', 'czech': '捷克语', 'hungarian': '匈牙利语',
    'finnish': '芬兰语', 'persian': '波斯语', 'korean': '朝鲜语', 'vietnamese': '越南语',
    'hindi': '印地语', 'urdu': '乌尔都语', 'yiddish': '意第绪语', 'old norse': '古诺尔斯语',
    'icelandic': '冰岛语', 'romanian': '罗马尼亚语', 'ukrainian': '乌克兰语',
    'bengali': '孟加拉语', 'tamil': '泰米尔语', 'esperanto': '世界语', 'nahuatl': '纳瓦特尔语',
    'hawaiian': '夏威夷语', 'maori': '毛利语', 'quechua': '克丘亚语', 'zulu': '祖鲁语',
    'afrikaans': '南非荷兰语', 'catalan': '加泰罗尼亚语', 'basque': '巴斯克语',
    'albanian': '阿尔巴尼亚语', 'bulgarian': '保加利亚语', 'croatian': '克罗地亚语',
    'serbian': '塞尔维亚语', 'slovak': '斯洛伐克语', 'slovenian': '斯洛文尼亚语',
    'lithuanian': '立陶宛语', 'latvian': '拉脱维亚语', 'estonian': '爱沙尼亚语',
    'georgian': '格鲁吉亚语', 'mongolian': '蒙古语', 'tibetan': '藏语', 'thai': '泰语',
    'burmese': '缅甸语', 'khmer': '高棉语', 'malay': '马来语', 'indonesian': '印度尼西亚语',
    'tagalog': '他加禄语', 'telugu': '泰卢固语', 'malayalam': '马拉雅拉姆语',
    'punjabi': '旁遮普语', 'gujarati': '古吉拉特语', 'marathi': '马拉地语', 'nepali': '尼泊尔语',
    'sinhala': '僧伽罗语', 'scots': '苏格兰语', 'galician': '加利西亚语', 'frisian': '弗里斯兰语',
    'breton': '布列塔尼语', 'cornish': '康沃尔语', 'manx': '马恩语', 'faroese': '法罗语',
    'luxembourgish': '卢森堡语', 'macedonian': '马其顿语', 'belarusian': '白俄罗斯语',
    'bosnian': '波斯尼亚语', 'kazakh': '哈萨克语', 'uzbek': '乌兹别克语',
    'azerbaijani': '阿塞拜疆语', 'kurdish': '库尔德语', 'pashto': '普什图语',
    'swahili': '斯瓦希里语', 'javanese': '爪哇语', 'kannada': '卡纳达语',
    'old irish': '古爱尔兰语', 'middle french': '中古法语', 'old high german': '古高地德语',
    'middle high german': '中古高地德语', 'old church slavonic': '古教会斯拉夫语',
}

# ---------------------------------------------------------------- 规则表
# `kind`：
#   'of'   —— `框 + 空格 + 尾部`，尾部是**被指向的词条**，原样保留英文
#   'lang' —— 尾部必须是 LANGUAGES 里的语言名，输出中文语言名
#   'fixed'—— 整句固定（`a surname` / `a placename:`），没有槽位
#
# 顺序 = 匹配顺序：**更长的框必须排在它的前缀之前**
# （`alternative form of` 不能落在 `a form of` 前面；`simple past and past participle of`
#  不能被 `past participle of` 抢先）。守卫 §2 会独立复算这件事。
# 删掉的规则（V11.64 全库实测：**一条都不命中**，加回来就是死配置）：
#   `antonym of` / `hypernym of` / `hyponym of` —— 全库只有 2/2/6 次，且**全部**出现在
#   句子中间（`… serve as the antonym of …`），没有一条是释义开头；
#   `alternative capitalization of`（3 次）/ `past participle form of`（1 次）同理，
#   都是 `plural of caesarean, an alternative capitalization of Caesarean.` 这种**从句内部**；
#   `superlative of`（23 次）全是 `Forms the superlative of many adjectives.` 后缀条目释义。
#   同反义那一族真实存在的只有 `synonym of`（47,928 条，已收）。
#
# 另一批「命中太少、不值得维护」的（同样删掉，实测命中数）：
#   `past tense of` 1 / `comparative form of` 1 / `comparative of` 1 /
#   `superlative form of` 2 / `gerund of` 79 / `inflection of` 10 /
#   `a given name from` 1 / `a given name` 5。
#   `comparative form of` 这三条不是没数据（3,321 条），是**尾巴带冒号释义**：
#   `comparative form of able: more able` —— 冒号后面是它自己给的屈折形式，
#   本层不拆这种「A: B」结构（拆错就是错译）。它们按自由文本走 MT。
RULES = [
    # ---- 屈折类（最长优先）
    {'id': 'third_person_singular', 'kind': 'of',
     'pattern': 'third-person singular simple present indicative of', 'zh': '{tail} 的现在时第三人称单数'},
    {'id': 'second_person_singular', 'kind': 'of',
     'pattern': 'second-person singular simple present indicative of', 'zh': '{tail} 的现在时第二人称单数'},
    {'id': 'present_participle_gerund', 'kind': 'of',
     'pattern': 'present participle and gerund of', 'zh': '{tail} 的现在分词兼动名词'},
    {'id': 'simple_past_past_participle', 'kind': 'of',
     'pattern': 'simple past and past participle of', 'zh': '{tail} 的过去式和过去分词'},
    {'id': 'past_participle', 'kind': 'of',
     'pattern': 'past participle of', 'zh': '{tail} 的过去分词'},
    {'id': 'simple_past', 'kind': 'of',
     'pattern': 'simple past of', 'zh': '{tail} 的过去式'},
    {'id': 'plural', 'kind': 'of',
     'pattern': 'plural of', 'zh': '{tail} 的复数'},
    {'id': 'singular', 'kind': 'of',
     'pattern': 'singular of', 'zh': '{tail} 的单数'},
    {'id': 'a_form_of', 'kind': 'of',
     'pattern': 'a form of', 'zh': '{tail} 的一种形式'},
    # ---- 变体类（`alternative letter-case form of` 必须排在 `alternative form of` 之前）
    {'id': 'letter_case', 'kind': 'of',
     'pattern': 'alternative letter-case form of', 'zh': '{tail} 的大小写变体'},
    {'id': 'alternative_form', 'kind': 'of',
     'pattern': 'alternative form of', 'zh': '{tail} 的异体形式'},
    {'id': 'alternative_spelling', 'kind': 'of',
     'pattern': 'alternative spelling of', 'zh': '{tail} 的另一种拼法'},
    {'id': 'obsolete_form', 'kind': 'of',
     'pattern': 'obsolete form of', 'zh': '{tail} 的废弃形式'},
    {'id': 'obsolete_spelling', 'kind': 'of',
     'pattern': 'obsolete spelling of', 'zh': '{tail} 的废弃拼法'},
    {'id': 'archaic_form', 'kind': 'of',
     'pattern': 'archaic form of', 'zh': '{tail} 的古旧形式'},
    {'id': 'misspelling', 'kind': 'of',
     'pattern': 'misspelling of', 'zh': '{tail} 的错拼'},
    # ---- 缩略/构词类
    {'id': 'initialism', 'kind': 'of',
     'pattern': 'initialism of', 'zh': '{tail} 的首字母缩略词'},
    {'id': 'abbreviation', 'kind': 'of',
     'pattern': 'abbreviation of', 'zh': '{tail} 的缩写'},
    {'id': 'acronym', 'kind': 'of',
     'pattern': 'acronym of', 'zh': '{tail} 的首字母缩略词'},
    {'id': 'contraction', 'kind': 'of',
     'pattern': 'contraction of', 'zh': '{tail} 的缩略式'},
    {'id': 'clipping', 'kind': 'of',
     'pattern': 'clipping of', 'zh': '{tail} 的截短形式'},
    {'id': 'diminutive', 'kind': 'of',
     'pattern': 'diminutive of', 'zh': '{tail} 的指小形式'},
    # ---- 语义关系类（这几个尾部也是词条，原样保留）
    {'id': 'synonym', 'kind': 'of',
     'pattern': 'synonym of', 'zh': '{tail} 的同义词'},
    # ---- 专名（固定 + 语言名）
    {'id': 'surname_from', 'kind': 'lang',
     'pattern': 'a surname from', 'zh': '源自{lang}的姓氏'},
    {'id': 'male_given_name_from', 'kind': 'lang',
     'pattern': 'a male given name from', 'zh': '源自{lang}的男性名字'},
    {'id': 'female_given_name_from', 'kind': 'lang',
     'pattern': 'a female given name from', 'zh': '源自{lang}的女性名字'},
    {'id': 'surname', 'kind': 'fixed', 'pattern': 'a surname', 'zh': '姓氏'},
    {'id': 'placename', 'kind': 'fixed', 'pattern': 'a placename', 'zh': '地名'},
    {'id': 'place_name', 'kind': 'fixed', 'pattern': 'a place name', 'zh': '地名'},
    {'id': 'male_given_name', 'kind': 'fixed', 'pattern': 'a male given name', 'zh': '男性名字'},
    {'id': 'female_given_name', 'kind': 'fixed', 'pattern': 'a female given name', 'zh': '女性名字'},
]

# 尾部的**形态**约束：被指向的词条，允许字母数字 + 空格 + 连字符 + 撇号。
# 逗号/分号/冒号/括号/句点一律不认 —— 那些是列表或从句（实测 61,114 条含这些符号），
# 说明这条释义已经不是「A of B」那么简单，交给 MT。
_TAIL_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 '’\-]{0,48}$")

# 前置标签：`(obsolete) (transitive) plural of X`
_LABEL_LEAD = re.compile(r'^\s*\(([^)]{0,40})\)\s*')

MAX_LEN = 140   # 模板句都很短；超过这个长度一定不是模板（实测最长的那类 60 字符内）

_BY_ID = {r['id']: r for r in RULES}


def rule_ids():
    """给守卫用：规则表是唯一一份，守卫照着它逐条断言，不许手抄。"""
    return [r['id'] for r in RULES]


def _strip_labels(text):
    """剥掉开头的前置标签，返回 (标签中文列表, 剩余正文)。标签不认 → None。"""
    labels = []
    rest = text
    while True:
        m = _LABEL_LEAD.match(rest)
        if not m:
            break
        raw = m.group(1).strip().lower()
        zh = []
        for part in raw.split(','):
            part = part.strip()
            if part not in LABELS:
                return None, rest
            zh.append(LABELS[part])
        labels.append('、'.join(zh))
        rest = rest[m.end():]
    return labels, rest


def render(text):
    """英文释义 → 受控中文。命中返回 dict，不命中返回 None。

    返回：{'zh': 译文, 'rule': 规则 id, 'tail': 槽位原文或 ''}
    `zh` 里**只可能是**规则表里写死的框 + 原样尾部 + 标签中文，不含任何模型输出。
    """
    if not isinstance(text, str):
        return None
    raw = ' '.join(text.split())
    if not raw or len(raw) > MAX_LEN:
        return None

    labels, rest = _strip_labels(raw)
    if labels is None:
        return None
    core = rest.strip()
    if core.endswith(':'):
        core = core[:-1].rstrip()
    if core.endswith('.'):
        core = core[:-1].rstrip()
    if not core:
        return None

    prefix = ('（%s）' % '，'.join(labels)) if labels else ''

    for rule in RULES:
        pat = rule['pattern']
        if not core[:len(pat)].lower() == pat:
            continue
        tail = core[len(pat):].strip()
        kind = rule['kind']
        if kind == 'fixed':
            if tail:
                continue
            return {'zh': prefix + rule['zh'], 'rule': rule['id'], 'tail': ''}
        if not tail or not _TAIL_OK.match(tail):
            continue
        if kind == 'lang':
            lang = LANGUAGES.get(tail.lower())
            if not lang:
                continue          # 语言名不在表里 → 不猜，交 MT
            return {'zh': prefix + rule['zh'].format(lang=lang), 'rule': rule['id'],
                    'tail': tail}
        return {'zh': prefix + rule['zh'].format(tail=tail), 'rule': rule['id'], 'tail': tail}
    return None


def render_zh(text):
    """便捷入口：只要中文（不命中返回 None）。"""
    hit = render(text)
    return hit['zh'] if hit else None


def _selfcheck():
    cases = [
        # (原文, 期望中文)
        ('plural of pie', 'pie 的复数'),
        ('plural of pie.', 'pie 的复数'),
        ('Third-person singular simple present indicative of eat', 'eat 的现在时第三人称单数'),
        ('alternative form of colour', 'colour 的异体形式'),
        ('alternative letter-case form of Apple', 'Apple 的大小写变体'),
        ('simple past and past participle of tell', 'tell 的过去式和过去分词'),
        ('(obsolete) plural of wyf', '（废弃）wyf 的复数'),
        ('(obsolete, transitive) plural of wyf', '（废弃、及物）wyf 的复数'),
        ('a surname', '姓氏'),
        ('a surname from German', '源自德语的姓氏'),
        ('a surname from Klingon', None),          # 不在语言表 → 不猜
        ('a placename:', '地名'),
        ('alternative form of everybody and his brother', 'everybody and his brother 的异体形式'),
        ('a surname from German, common in Bavaria', None),   # 带逗号 → 不是纯槽位
        ('a small garden tool with a curved blade', None),    # 自由文本
        ('plural of pie (the food)', None),                   # 带括号
        ('(s) plural of pie', None),                          # 标签不认
        ('', None),
        (None, None),
    ]
    bad = 0
    for src, want in cases:
        got = render_zh(src)
        ok = (got == want)
        if not ok:
            bad += 1
        print('   %s %-58r -> %r' % ('OK  ' if ok else 'FAIL', src, got))
    # 反向约束：自由文本一个都不能命中（这里只是抽样自检，全库守卫在 tests/）
    free = ['a kind of tree', 'the state of being happy', 'to move quickly',
            'plural forms are irregular', 'of or relating to the sea']
    for f in free:
        if render_zh(f) is not None:
            bad += 1
            print('   FAIL 自由文本被当成模板: %r -> %r' % (f, render_zh(f)))
    print('\n   规则 %d 条 / 语言 %d 种 / 标签 %d 种 / 失败 %d'
          % (len(RULES), len(LANGUAGES), len(LABELS), bad))
    return 1 if bad else 0


if __name__ == '__main__':
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    sys.exit(_selfcheck())
