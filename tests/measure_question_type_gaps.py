#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""measure_question_type_gaps.py —— 两个「覆盖洞」该补什么词，先量再改（只读）

背景：`tests/measure_dead_regex.py` §3.4 量出两条提问一个关键词都没命中、
落到 `general`：

    'what are the derivatives of take'   → 期望 derivation
    'what does take mean'                → 期望 definition

洞里缺的是英文词：表里有 `派生词 / 衍生 / derivation / derive`，但 `derive`
**不是** `derivatives` 的子串（derive vs deriv-a-tive）；`meaning` 也不是
`mean` 的子串（方向反了）。

**这不是「加个词」那么简单**：判据是「匹配跨度最长者胜」，而英文关键词本身就
可能是用户要查的词。给 definition 加裸 `mean`，`mean 的同义词有哪些`
（同义词 跨度 3）就会输给 `mean`（跨度 4）→ **同义词问题被判成释义问题**。
所以本脚本要量的不是「加哪个词能修洞」，而是「加哪个词修洞且不制造新错判」。

⚠️ V11.75 之后：基线 = 现表**减去** V11.74 加的那两条（见 `APPLIED` / `strip_kw`），
所以本脚本仍然能量「加之前是什么样」。

三节：

  §1 基线：复现两个洞；并用独立复算（不调 `detect_question_type`）对整份语料
     跑一遍，与实现逐条比对 —— 一致才说明我的复算模型是忠实的，后面的对比才有意义。

  §2 候选对比：每个候选（definition × derivation 的笛卡尔积）都算三个数：
       fix   —— 两个洞修好几个
       flip  —— 46 条主语料里判定翻了几条（逐条列出）
       hijk  —— 14 条「英文关键词当查询词」探针里，被抢走几条（**这是关键**：
                `mean 的同义词` / `derivative 的意思` 这种，只要抢走一条就该否掉裸词）

  §3 定选：把选中的那一组的全部翻面逐条列出，并说明每一条为什么可接受。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_question_type_gaps.py
"""
from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                     # 安全：输出编码失败不该挡住量测
    pass

import ai_helper  # noqa: E402

_FAILS = []


def sec(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


def ok(cond, msg):
    print(('  PASS  ' if cond else '  FAIL  ') + msg)
    if not cond:
        _FAILS.append(msg)
    return bool(cond)


# ══════════════════════════════════════════════════ 语料
# 主语料 = measure_dead_regex.py 那 46 条（逐字相同，便于两处交叉核对）
CORPUS = [
    '这个单词的词源故事是什么？',
    '帮我分析这个单词的构词法',
    '推荐几种记忆这个单词的方法',
    '用这个单词造几个例句',
    'what is the history of this word',
    'the history of the word take',
    'what does take mean in this sentence',
    '这几个不同含义怎么分辨',
    'take 在这个上下文里什么意思',
    'take 在上下文中是什么意思',
    '给我几个 take 的句子',
    '用 take 造几个句子',
    'take 的同义词有哪些',
    'take 的反义词是什么',
    'take 的派生词有哪些',
    'take 是什么意思',
    'take 的用法有哪些',
    'take 和 grasp 有什么区别',
    'take 的词源是什么',
    '这个词有几种意思',
    'impossible 的前缀和后缀分别是什么',
    'happy 和 glad 的不同在哪',
    '这个单词怎么用',
    '给我讲讲 take 的由来',
    '这个词的近义词有哪些',
    '怎么记住 biological 这个词',
    'take 有几个意思',
    '这个单词的例句',
    '词根词缀怎么拆',
    '说一下 take 的词义消歧',
    '这两个词有歧义吗',
    '词源的故事能讲一下吗',
    'explain the etymology story of take',
    'what is the morphology of impossible',
    'what is the difference between take and grasp',
    'give me some examples of take',
    'how to use take in a sentence',
    'what is the origin of take',
    'what are the synonyms of take',
    'name the antonym of take',
    'what are the derivatives of take',
    'what does take mean',
    'how can i remember take',
    'tell me the word formation of impossible',
    'which meaning of take fits here',
    'is this word sense disambiguation needed',
]

# 「英文关键词自己就是查询词」探针 —— 补词最危险的一类回归。
# 期望：这些提问问的是**那个词本身**，判定不该被它的拼写抢走。
HIJACK_PROBES = [
    ('mean 的同义词有哪些', 'synonym'),
    ('mean 的反义词是什么', 'antonym'),
    ('mean 的词源是什么', 'etymology'),
    ('mean 的用法有哪些', 'usage'),
    ('mean 的派生词有哪些', 'derivation'),
    ('the etymology of mean', 'etymology'),
    ('take 和 mean 有什么区别', 'difference'),
    ('derivative 的意思是什么', 'definition'),
    ('derivative 的词源是什么', 'etymology'),
    ('the etymology of derivative', 'etymology'),
    ('derivative 的同义词', 'synonym'),
    ('derivatives 怎么记', 'memory'),
    ('what is the origin of mean', 'etymology'),
    ('what are the synonyms of mean', 'synonym'),
]

# 「带上下文」探针：既有 mean 又有上下文词，期望 **wsd**
# （`does .* mean` 的跨度会随句子变长，很容易压过 `in this sentence`(16) —— 必须量）
CONTEXT_PROBES = [
    ('what does take mean in this sentence', 'wsd'),
    ('what does the word take mean in this sentence', 'wsd'),
    ('what does take mean in this sentence?', 'wsd'),
    ('take 在上下文中是什么意思', 'wsd'),
]

# 基线本来就判不对的（**第三个**缺口，中英混写：`上下文` 认得、`mean` 不认得）。
# 只报不修 —— 本次只收清单里那两条，顺手扩大范围就成了另一张卡。
PRE_EXISTING_MISS = [
    ('what does take mean 在这个上下文里', 'wsd', 'general'),
]

# 洞的标准答案
HOLES = [
    ('what are the derivatives of take', 'derivation'),
    ('what does take mean', 'definition'),
]

# 洞的「长说法」：同一个意图、多几个词。修洞时顺带看一眼能吃下多少，
# 但**不能**为了收它而牺牲 CONTEXT_PROBES。
HOLES_LONG = [
    ('what does the word take mean', 'definition'),
    ('what does it mean', 'definition'),
]

# 候选：每个候选是「要追加到某个类型的关键词列表」
CANDIDATES = {
    'definition': {
        '裸词 mean': ['mean'],
        'does .* mean': ['does .* mean'],
        'does \\w+ mean': [r'does \w+ mean'],
        'does .+ mean 结尾': [r'does .+ mean\s*[?？!！。.]*$'],
        'does .+ mean[^\\w]*$': [r'does .+ mean[^\w]*$'],
        'do(?:es|) .* mean': [r'do(?:es)? .* mean'],
    },
    'derivation': {
        '裸词 derivative': ['derivative'],
        'derivatives? of': [r'derivatives? of'],
        '裸词 deriv': ['deriv'],
        'derivative + derived': ['derivative', 'derived'],
        'derivative of/from': [r'derivative[s]? (?:of|from)'],
    },
}


# ══════════════════════════════════════════════════ 独立复算模型
def winner(question, table):
    """「匹配跨度最长者胜、同跨度按表内先后」—— 独立实现，不调被测函数。"""
    ql = question.lower()
    best_span, best_type = -1, None
    for q_type, kws in table.items():
        for kw in kws:
            m = re.search(kw, ql)
            if not m:
                continue
            span = m.end() - m.start()
            if span > best_span:
                best_span, best_type = span, q_type
    return best_type or 'general'


def with_kw(base, q_type, kws):
    out = {t: list(v) for t, v in base.items()}
    out[q_type] = out[q_type] + list(kws)
    return out


# V11.74 已经落进 `question_types` 的那两条（重建基线用）。
# 不抄一份字面量表（V11.74 的教训：抄进脚本就是测脚本），而是从**活的表对象**里减。
APPLIED = {'definition': [r'does .+ mean[^\w]*$'], 'derivation': [r'derivatives? of']}


def strip_kw(base, added):
    out = {t: list(v) for t, v in base.items()}
    missing = []
    for q_type, kws in added.items():
        for kw in kws:
            if kw in out[q_type]:
                out[q_type].remove(kw)
            else:
                missing.append('%s / %r' % (q_type, kw))
    assert not missing, '基线重建失败：现表里没有这些条目 %s' % missing
    return out


# ══════════════════════════════════════════════════ §1 基线
def s1_baseline(h):
    sec('§1 基线：两个洞复现 + 复算模型忠实度')
    base = strip_kw(h.question_types, APPLIED)
    ok(len([k for v in base.values() for k in v]) + 2
       == len([k for v in h.question_types.values() for k in v]),
       '§1.0 基线重建可信：现表 = 基线 + V11.74 那 2 条')

    got = [(q, winner(q, base)) for q, _ in HOLES]
    for (q, expect), (_q, g) in zip(HOLES, got):
        ok(g == 'general', '§1.1 %-38r → %s（洞：一个关键词都没命中）' % (q, g))
        ok(h.detect_question_type(q) == winner(q, h.question_types),
           '§1.2 实现与复算在**当前表**上一致（%s）' % h.detect_question_type(q))

    bad = [(q, winner(q, h.question_types), h.detect_question_type(q)) for q in CORPUS
           if winner(q, h.question_types) != h.detect_question_type(q)]
    ok(not bad, '§1.3 复算模型与实现在 %d 条主语料上逐条一致 %s' % (len(CORPUS), bad or ''))

    bad2 = [(q, winner(q, base), e) for q, e in HIJACK_PROBES
            if winner(q, base) != e]
    ok(not bad2,
       '§1.4 %d 条「查询词就是关键词」探针**今天**全都判对（补词前的基线）%s'
       % (len(HIJACK_PROBES), bad2 or ''))

    bad3 = [(q, winner(q, base), e) for q, e in CONTEXT_PROBES
            if winner(q, base) != e]
    ok(not bad3,
       '§1.5 %d 条「带上下文」探针**今天**全都判 wsd（补词前的基线）%s'
       % (len(CONTEXT_PROBES), bad3 or ''))

    # 本脚本写于 V11.74，当时把第三个缺口（中英混写）**只报不修**；
    # V11.75 已修（`mean` 与中文上下文词绑定）。这里改成记录「已经修好了」。
    for q, e, g in PRE_EXISTING_MISS:
        ok(winner(q, h.question_types) == e,
           '§1.6 第三个缺口（中英混写）**已由 V11.75 修掉**：%r → %s（计划里是 %s）'
           % (q, winner(q, h.question_types), g))

    for q, e in HOLES_LONG:
        print('  §1.7 长说法 %-38r → %-10s（期望 %s）' % (q, winner(q, base), e))
    return base


# ══════════════════════════════════════════════════ §2 候选对比
def s2_candidates(base):
    sec('§2 候选对比：修洞 / 长说法 / 抢走探针 / 压低 wsd')
    print('  %-30s %-7s %-7s %-6s %-6s %-6s %s'
          % ('候选', '本侧洞', '长说法', 'flip', '抢走', '压wsd', '翻面明细'))
    print('  ' + '-' * 112)

    rows = []
    for side, cands in CANDIDATES.items():
        holes_side = [(q, e) for q, e in HOLES if e == side]
        long_side = [(q, e) for q, e in HOLES_LONG if e == side]
        for name, kws in cands.items():
            table = with_kw(base, side, kws)
            fixed = sum(1 for q, e in holes_side if winner(q, table) == e)
            long_ok = sum(1 for q, e in long_side if winner(q, table) == e)
            flips = [(q, winner(q, base), winner(q, table)) for q in CORPUS
                     if winner(q, base) != winner(q, table)]
            hij = [(q, winner(q, table)) for q, e in HIJACK_PROBES
                   if winner(q, table) != e]
            # 只算「基线是对的、补词后变错」—— 基线本来就不算它（那是旧缺口，另算）
            ctx = [(q, e, winner(q, table)) for q, e in CONTEXT_PROBES
                   if winner(q, base) == e and winner(q, table) != e]
            rows.append((side, name, kws, fixed, long_ok, flips, hij, ctx))
            detail = '; '.join('%r %s→%s' % (q[:24], a, b) for q, a, b in flips[:2])
            print('  %-30s %-7s %-7s %-6s %-6s %-6s %s'
                  % ('%s + %s' % (side[:10], name),
                     '%d/%d' % (fixed, len(holes_side)),
                     '%d/%d' % (long_ok, len(long_side)),
                     len(flips), len(hij), len(ctx), detail))
    print()

    # 判据（每侧各自成立）：本侧洞修满、抢走 0、压 wsd 0
    for side in CANDIDATES:
        holes_side = [(q, e) for q, e in HOLES if e == side]
        good = [r for r in rows if r[0] == side and r[3] == len(holes_side)
                and not r[6] and not r[7]]
        ok(bool(good), '§2.1 [%s] 有候选修满本侧洞且 0 抢走 / 0 压 wsd（%d 个：%s）'
           % (side, len(good), ' / '.join('%s %s' % (r[1], r[4]) for r in good)))

    # 反向：裸词必须被量出来有问题，否则说明探针没咬合
    naked = [r for r in rows if r[2] and r[2][0] == 'mean']
    ok(naked and naked[0][6],
       '§2.2 裸词 `mean` 抢走 %d 条探针（%s）→ 不能用'
       % (len(naked[0][6]) if naked else -1,
          '; '.join('%r→%s' % (q, g) for q, g in (naked[0][6][:3] if naked else []))))

    # 反向：无锚定的 `.*` 必须被量出会压 wsd，否则 §3 选锚定版就没理由
    loose = [r for r in rows if r[1] == 'does .* mean']
    ok(loose and loose[0][7],
       '§2.3 无锚定 `does .* mean` 压掉 %d 条 wsd 探针（%s）→ 不能用'
       % (len(loose[0][7]) if loose else -1,
          '; '.join('%r %s→%s' % (q, e, g) for q, e, g in (loose[0][7][:3] if loose else []))))
    return rows


# ══════════════════════════════════════════════════ §3 定选
# 量出来能同时满足「修洞 / 收长说法 / 不抢查询词 / 不压 wsd」的两条。
CHOICE = {
    'definition': r'does .+ mean[^\w]*$',
    'derivation': r'derivatives? of',
}


def s3_chosen(base):
    sec('§3 定选：两条正则（都不是裸词），逐条翻面核对')
    table = base
    for side, kw in CHOICE.items():
        table = with_kw(table, side, [kw])

    for q, expect in HOLES:
        got = winner(q, table)
        ok(got == expect, '§3.1 洞已修 %-38r → %-12s（期望 %s）' % (q, got, expect))

    for q, expect in HOLES_LONG:
        got = winner(q, table)
        ok(got == expect, '§3.2 长说法也收下 %-32r → %-12s（期望 %s）' % (q, got, expect))

    hij = [(q, winner(q, table), e) for q, e in HIJACK_PROBES
           if winner(q, table) != e]
    ok(not hij, '§3.3 %d 条「查询词就是关键词」探针一条都没被抢走 %s'
       % (len(HIJACK_PROBES), hij or ''))

    ctx = [(q, winner(q, table)) for q, e in CONTEXT_PROBES
           if winner(q, table) != e]
    ok(not ctx, '§3.4 %d 条「带上下文」探针仍是 wsd %s' % (len(CONTEXT_PROBES), ctx or ''))

    flips = [(q, winner(q, base), winner(q, table)) for q in CORPUS
             if winner(q, base) != winner(q, table)
             and q not in [h[0] for h in HOLES]]
    print('  §3.5 主语料翻面（两个洞之外）：%d 条' % len(flips))
    for q, a, b in flips:
        print('    · %-46r %s → %s' % (q, a, b))
    ok(len(flips) == 0,
       '§3.6 主语料 **两个洞之外 0 条翻面**（只补了从不命中的形状）')

    # 为什么要 `$` 锚定：无锚定的 `.*` 会随句子变长，压过 wsd 的 `in this sentence`(16)
    q = 'what does the word take mean in this sentence'
    m_wsd = re.search('in this sentence', q)
    span_wsd = m_wsd.end() - m_wsd.start()
    m_loose = re.search('does .* mean', q)
    span_loose = m_loose.end() - m_loose.start()
    m_anchor = re.search(CHOICE['definition'], q)
    print('  §3.7 跨度：`does .* mean`=%d / `in this sentence`=%d / 锚定版=%s'
          % (span_loose, span_wsd, '不命中' if m_anchor is None else '命中'))
    ok(span_loose > span_wsd,
       '§3.8 无锚定 `.*`(%d) 长于 wsd(%d) → 会判成 definition，不能用'
       % (span_loose, span_wsd))
    ok(m_anchor is None,
       '§3.9 锚定版对“还有后半句”的提问**不命中** → wsd 有机会赢')

    # 跨度实值：短问句里 definition 的跨度必须够长（否则被 `意思` 之类反超）
    q2 = 'what does take mean'
    m2 = re.search(CHOICE['definition'], q2)
    ok(m2 is not None and m2.end() - m2.start() == 14,
       '§3.10 `what does take mean` 的匹配跨度 = %s（14 = "does take mean"）'
       % (None if m2 is None else m2.end() - m2.start()))

    # 反向：把两条删掉，洞必须复现（证明「修好」是这两条带来的，不是别处顺带）
    for q, _expect in HOLES:
        ok(winner(q, base) == 'general',
           '§3.11 反向：删掉这两条 %-34r 立刻回到 general' % q[:32])


def main():
    print('=' * 74)
    print('measure_question_type_gaps —— 两个覆盖洞该补什么词（只读，不改码）')
    print('=' * 74)
    h = ai_helper.AIHelper()
    base = s1_baseline(h)
    s2_candidates(base)
    s3_chosen(base)

    print('\n' + '=' * 74)
    if _FAILS:
        print('FAIL  %d 项' % len(_FAILS))
        sys.exit(1)
    print('PASS  全部通过')
    sys.exit(0)


if __name__ == '__main__':
    main()
