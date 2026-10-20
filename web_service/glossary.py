#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""术语表层（`docs/TRANSLATION_PLAN.md` 的 **①** 层）：括号里的术语换成固定中文。

**它是滤镜，不是闸门。** 它不决定「要不要翻」，只决定「那个括号里写什么」：
`(law)` 永远是 `（法律）`，不因为模型当天心情不同变成「法律上而言」。
对照：①b 词条直查（`ecdict.lookup_translation`）是闸门，命中就整条返回、不生成。

---------------------------------------------------------------- 机制：为什么不是占位符

方案文档原本写的是「术语先换占位符，翻完还原」。**实测这条路在本项目的 MT 上不成立**
（`tests/probe_glossary_token.py`，8 条真实释义 × 6 种令牌形态，2026-10-20）：

    ⟦GLOS7_1⟧  4/8    GLOS7X1  5/8    <<GLOS7_1>>  4/8
    [[GLOS7_1]] 5/8   （罕用）  5/8    【罕用】      5/8

最好的也只有 62.5%，而且**丢失是静默的** —— 模型直接把令牌删掉，甚至把标签自己
改写进句子（`(rare)` → 「（罕见用法）」）。既然丢令牌时输出看起来完全正常，
「还原」这一步就永远等不到它要还的那个东西。

改成**确定性**做法（没有令牌，就没有令牌可丢）：

    1. 把 `(rare)` 整个删掉，剩下的英文整句送去翻（上下文完整，1 次调用）
    2. 把 `（罕用）` 按原位置类别拼回去：句首 → 前缀，其余 → 句末

为什么不做「按标签切段」（位置更准）——`tests/probe_glossary_splice.py` 实测 6 条里 4 条译坏：
`…mast, spar, or` 这种残句单独送翻，`plant` 被译成「植物」、`abroad` 原样漏出。
**位置准但词义错，比位置偏但句子通更糟。**

⚠️ 已知代价，写在这里不藏着：**句中标签会被移到句末**（全库 1,784 条里有 1,027 条，
57.6%，见 `tests/measure_glossary_terms.py` §7）。这是「固定译法」换「位置」，
方向与方案一致（① 的目的就是「同一术语永远同一译法」）。

---------------------------------------------------------------- 表存在哪

`web_service/glossary.json` —— **一个 JSON，进仓库、可审、可 diff**（方案 §3 的「存在哪」）。
两个区取值不同，理由写在那个文件的 `_readme` 里：`labels` 是模板层的白名单（V11.64，
不许动），`terms` 是术语表层额外收的。`def_template.LABELS` 从这里取，**全项目只有这一份表**。

自检：
    python web_service/glossary.py
"""

import json
import paths   # V11.77：路径唯一出口（本模块不再自己推 __file__）
import re

_PATH = paths.resource_path('web_service', 'glossary.json')

# 一个括号：`(law)` 这种。不允许嵌套（`(of a person)` 这类整串就是一个候选，
# 表里没有就原样不动 —— 它多半是**句子的一部分**，不是标签）。
_PAREN = re.compile(r'\(([^()]{1,40})\)')

# 句末标点：句末标签要插在它们**前面**（`…表格（罕用）。` 而不是 `…表格。（罕用）`）。
_END_PUNCT = u'\u3002\uff0e.!?\uff01\uff1f'


def _load(path=None):
    """读术语表。**读不到/格式不对就炸**，不许静默退化成空表。

    空表和「这个词真的没有固定译法」在输出上长得一样，那正是铁律 2 禁止的静默降级。
    """
    p = path or _PATH
    try:
        with open(p, 'rb') as f:
            raw = f.read().decode('utf-8')
    except (IOError, OSError) as e:
        raise RuntimeError('术语表读不到：%s（%s）' % (p, e))
    except UnicodeDecodeError as e:
        raise RuntimeError('术语表不是 UTF-8：%s（%s）' % (p, e))
    try:
        data = json.loads(raw)
    except ValueError as e:
        raise RuntimeError('术语表不是合法 JSON：%s（%s）' % (p, e))

    out = {}
    for section in ('labels', 'terms'):
        table = data.get(section)
        if not isinstance(table, dict) or not table:
            raise RuntimeError('术语表缺 %r 区或为空：%s' % (section, p))
        for k, v in table.items():
            if not isinstance(k, str) or not isinstance(v, str):
                raise RuntimeError('术语表 %s 里有非字符串条目：%r -> %r' % (section, k, v))
            if not k.strip() or k != k.strip().lower():
                raise RuntimeError('术语表 %s 的键必须是去空白的小写：%r' % (section, k))
            if not v.strip():
                raise RuntimeError('术语表 %s 的 %r 译文为空' % (section, k))
        out[section] = table

    # 两区同名 = 两份真相打架（`dict.update` 会静默覆盖），直接炸
    dup = set(out['labels']) & set(out['terms'])
    if dup:
        raise RuntimeError('术语表 labels 与 terms 键重复：%s' % '、'.join(sorted(dup)))
    return data


_DATA = _load()

#: 模板层（②）的白名单 —— 与 V11.64 完全一致，`def_template.py` 从这里取。
LABELS = _DATA['labels']

#: 术语表层（①）实际认的全部术语 = labels + terms。
TERMS = dict(LABELS)
TERMS.update(_DATA['terms'])


def plan(text):
    """看这段英文有没有**一个**可换的标签。

    返回 `None`（没有）或 dict：
        {'term': 小写键, 'zh': '（中文）', 'masked': 去掉标签的英文,
         'at_start': bool, 'dropped': 原始标签串}

    **只处理恰好一个标签的情形**。两个以上返回 None：两个括号要两个插入点，
    而本层的拼接只有「首 / 尾」两个位置 —— 硬拼会把它们叠在一起。
    多标签的条数由 `tests/measure_glossary_terms.py` §7 报数（不是「没有」，是「不做」）。
    """
    if not isinstance(text, str) or not text.strip():
        return None

    hits = []
    for m in _PAREN.finditer(text):
        key = m.group(1).strip().lower()
        if key in TERMS:
            hits.append((m, key))
    if len(hits) != 1:
        return None

    m, key = hits[0]
    bare = ' '.join((text[:m.start()] + ' ' + text[m.end():]).split())
    if not bare:
        # 整段只有一个括号（`(law)` 单独一条）：没有散文可翻，直接给固定中文
        return {'term': key, 'zh': u'\uff08%s\uff09' % TERMS[key],
                'masked': '', 'at_start': True, 'dropped': m.group(1).strip()}

    at_start = not text[:m.start()].strip()
    return {'term': key, 'zh': u'\uff08%s\uff09' % TERMS[key],
            'masked': bare, 'at_start': at_start, 'dropped': m.group(1).strip()}


def compose(plan_, translation):
    """把 `（中文）` 拼回译文。`masked` 为空（纯标签输入）时译文参数可以传空串。"""
    body = (translation or '').strip()
    if not body:
        return plan_['zh']
    if plan_['at_start']:
        return plan_['zh'] + body
    # 句末标签插在句末标点**之前**，否则中文里会出现「。（罕用）」
    if body[-1] in _END_PUNCT:
        return body[:-1] + plan_['zh'] + body[-1]
    return body + plan_['zh']


# ------------------------------------------------------------------ 自检
def _self_test():
    """几十行、不查库、不联网。守卫 `tests/check_glossary.py` 之外的最后一道手检。"""
    bad = []

    def eq(a, b, msg):
        if a != b:
            bad.append('%s\n    期望 %r\n    实得 %r' % (msg, b, a))

    p = plan('(law) A formal accusation against somebody.')
    eq(p['masked'], 'A formal accusation against somebody.', '句首标签要被剥掉')
    eq(p['at_start'], True, '句首标签要认出来')
    eq(compose(p, u'对某人的正式指控。'), u'（法律）对某人的正式指控。', '句首 → 前缀')

    p = plan('A planet; (figuratively) fate or luck.')
    eq(p['at_start'], False, '句中标号不是句首')
    eq(compose(p, u'一颗行星；命运或运气。'), u'一颗行星；命运或运气（比喻）。', '句末 → 插在句号前')

    p = plan('A crack or (rare) a plank.')
    eq(p['masked'], 'A crack or a plank.', '删标签后不能留双空格')

    eq(plan('the law of the land'), None, '句子中间的裸词不是标签（铁律：受控位置）')
    eq(plan('(richmonds on wikipedia) A place.'), None, '表外标签不动，交 MT')
    eq(plan('(law) a; (rare) b'), None, '两个标签本层不做')
    p = plan('(Law) A thing.')
    eq(p['term'], 'law', '键要归一化成小写')
    eq(p['zh'], u'（法律）', '大小写不影响取到的中文')

    if bad:
        print('自检失败 %d 项：' % len(bad))
        for b in bad:
            print('  - ' + b)
        return 1
    print('glossary 自检通过：标签 %d 条 / 术语表合计 %d 条' % (len(LABELS), len(TERMS)))
    return 0


if __name__ == '__main__':
    raise SystemExit(_self_test())
