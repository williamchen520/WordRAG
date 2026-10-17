#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词性归一：**唯一一份**别名表 + 中文标签 + 展示优先级。

为什么需要这个模块（V11.34 实测）：
- `words.pos_list` 里一共出现过 **31 种**词性字符串，同一个词性各源各写一套：
  `adj` 319,211 行 / `adjective` 21,479 行（后者**全部**来自 wordnet，kaikki 一律
  写 `adj`）；`adv` 51,551 / `adverb` 4,481 同理。
- 直接按原样分组 → `set` 会同时出现 `adj` 和 `adjective` 两个组，用户看到两个
  标签、其实是同一个词性。所以**归一是分组的前提**。

为什么标签也放在后端：前端（`frontend/vue_latest/js/`）没有构建步骤、也没有任何
词性中文表。如果前端再写一份，就变成「同一张表两处维护」—— 这正是 V11.32 的
事故根源（`docs/AGENTS.md` §6）。所以这里一次给全：`normalize_pos()` 归一、
`pos_label()` 中文标签、`pos_rank()` 排序权重，前端一律直接用 API 给的结果。

复现：
    python web_service/pos_norm.py        # 自检：别名/标签/排序/未知值

口径（都是实测，不是抄的）：
    31 种原值见 `tests/measure_polysemy_gap.py` §4。
"""

# 同一个词性的不同写法 → 统一写法。
# 只收**实测出现过**的（`web_service/../tests/measure_polysemy_gap.py` §4）+ 英文全称
# 这一类显然等价的写法；表里没有的值原样透传，**绝不猜**（铁律 15）。
POS_ALIASES = {
    'adjective': 'adj',
    'adverb': 'adv',
    'preposition': 'prep',
    'prepositional phrase': 'prep_phrase',
    'adverbial phrase': 'adv_phrase',
    'conjunction': 'conj',
    'pronoun': 'pron',
    'determiner': 'det',
    'numeral': 'num',
    'interjection': 'intj',
    'punctuation': 'punct',
}

# 中文标签。没有把握的值**不写**，由 pos_label() 原样返回（宁可不译，不许猜）。
POS_LABELS = {
    'noun': '名词',
    'verb': '动词',
    'adj': '形容词',
    'adv': '副词',
    'name': '专名',
    'prep': '介词',
    'prep_phrase': '介词短语',
    'adv_phrase': '副词短语',
    'pron': '代词',
    'conj': '连词',
    'det': '限定词',
    'num': '数词',
    'article': '冠词',
    'intj': '感叹词',
    'phrase': '短语',
    'proverb': '谚语',
    'contraction': '缩略式',
    'particle': '小品词',
    'postp': '后置词',
    'prefix': '前缀',
    'suffix': '后缀',
    'infix': '中缀',
    'interfix': '间缀',
    'circumfix': '环缀',
    'symbol': '符号',
    'punct': '标点',
    'character': '字符',
    'minor': '次要词类',
    'encl': '附词',
}

# 展示顺序：先实词、再虚词、最后专名与构词成分。
# `name`（专名，264,904 行）排最后 —— 查 `happy` 时最不需要看到「这是一个姓氏」。
POS_ORDER = [
    'noun', 'verb', 'adj', 'adv',
    'prep', 'prep_phrase', 'pron', 'conj', 'det', 'num', 'article',
    'intj', 'particle', 'postp', 'phrase', 'adv_phrase', 'contraction',
    'proverb', 'symbol', 'character', 'punct', 'minor',
    'prefix', 'suffix', 'infix', 'interfix', 'circumfix', 'encl',
    'name',
]

UNKNOWN_RANK = len(POS_ORDER)


def normalize_pos(raw):
    """把一个词性字符串归一。空值返回 ''；表里没有的原样返回（小写去空白）。"""
    if raw is None:
        return ''
    p = str(raw).strip().lower()
    if not p:
        return ''
    return POS_ALIASES.get(p, p)


def normalize_pos_list(seq):
    """归一 + 去重，保持首次出现顺序。"""
    out = []
    for p in (seq or []):
        n = normalize_pos(p)
        if n and n not in out:
            out.append(n)
    return out


def pos_label(pos):
    """中文标签；没有对应标签时返回归一后的原值（**不猜**）。"""
    p = normalize_pos(pos)
    if not p:
        return ''
    return POS_LABELS.get(p, p)


def pos_rank(pos):
    """排序权重，小的排前面；未知词性统一排在最后（彼此保持原顺序）。"""
    p = normalize_pos(pos)
    try:
        return POS_ORDER.index(p)
    except ValueError:
        return UNKNOWN_RANK


def pos_rank_of_list(seq):
    """一组词性的权重 = 其中最小（最靠前）的那个；空列表给 UNKNOWN_RANK。"""
    ranks = [pos_rank(p) for p in normalize_pos_list(seq)]
    return min(ranks) if ranks else UNKNOWN_RANK


# --------------------------------------------------------------------------
def _self_test():
    bad = []

    def eq(a, b, msg):
        if a != b:
            bad.append('%s: %r != %r' % (msg, a, b))

    eq(normalize_pos('adjective'), 'adj', 'adjective → adj')
    eq(normalize_pos('Adjective '), 'adj', '大小写与空白')
    eq(normalize_pos('ADVERB'), 'adv', 'adverb → adv')
    eq(normalize_pos('noun'), 'noun', '已归一的值不变')
    eq(normalize_pos('xyz'), 'xyz', '未知值原样透传')
    eq(normalize_pos(None), '', 'None → 空串')
    eq(normalize_pos_list(['adj', 'adjective', 'noun', None, 'noun']), ['adj', 'noun'],
       '归一去重保序')
    eq(pos_label('adjective'), '形容词', '标签走归一')
    eq(pos_label('xyz'), 'xyz', '未知词性不猜标签')
    eq(pos_rank('noun') < pos_rank('name'), True, '名词排在专名之前')
    eq(pos_rank('xyz'), UNKNOWN_RANK, '未知词性排最后')
    eq(pos_rank_of_list(['name', 'verb']), pos_rank('verb'), '取最靠前的那个')
    # 别名表里不许出现「归一后还要再归一」的链
    for k, v in POS_ALIASES.items():
        if POS_ALIASES.get(v):
            bad.append('别名链：%s → %s → %s' % (k, v, POS_ALIASES[v]))
        if k != k.lower().strip():
            bad.append('别名键未归一：%r' % k)
    # 标签表 / 排序表只许出现归一后的值
    for k in list(POS_LABELS) + POS_ORDER:
        if k != normalize_pos(k):
            bad.append('表里含未归一的键：%r' % k)
    if len(set(POS_ORDER)) != len(POS_ORDER):
        bad.append('POS_ORDER 有重复')

    if bad:
        print('自检失败 %d 项：' % len(bad))
        for b in bad:
            print('  -', b)
        return 1
    print('自检通过：%d 个别名 / %d 个标签 / %d 个排序位 / 5 类未知值行为'
          % (len(POS_ALIASES), len(POS_LABELS), len(POS_ORDER)))
    return 0


if __name__ == '__main__':
    raise SystemExit(_self_test())
