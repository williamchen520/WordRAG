#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""measure_question_type_gaps3.py —— 最后三个覆盖洞该补什么（只读，不改码）

背景：V11.75 修完两批洞之后，`check_question_type.py` §7 里**如实钉着**三条仍未修的，
本脚本要量的是「怎么修才不伤人」：

    H1  'take 是从哪来的'                → 期望 etymology，实际 general（表里认 `怎么来的`，不认 `从…来的`）
    H2  '这个词在上下文里指什么'          → 期望 wsd，实际 general（`在上下文里` 没进表）
    H3  'what does take mean here'        → 期望 wsd，实际 general（英文的 `here` 当上下文标记没进表）

**为什么不能「加个词」了事**：判据是「匹配跨度最长者胜」。`here` 和 `mean` 一样，
本身可能就是用户要查的那个词；`在上下文里` 会被「用 X 在上下文里造句」蹭到。
V11.74 量过裸 `mean` 抢走 6 条探针，V11.75 量过裸 `在这个上下文里` 把一条 example 翻面。
所以这一版仍然只收**结构**，且结构必须真的量出来才收。

四节：

  §1 基线：三个洞复现 + 独立复算与实现逐条比对 + 探针基线。
  §2 候选对比：每个候选算四个数 —— 本侧修好几条 / 洞外翻面 / 抢走探针 / 压坏相邻。
  §3 定选：逐条核对选中那一组，并做反向（删掉 → 三个洞必须复现）。
  §4 反向约束：裸词候选**必须**被量出会伤人（否则说明探针没咬合，结论不可信）。

用法（改码前跑一遍，改码后再跑一遍，两次结论必须一致）：
    ./venv_rag/Scripts/python.exe tests/measure_question_type_gaps3.py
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
    print('\n' + '=' * 78)
    print(title)
    print('=' * 78)


def ok(cond, msg):
    print(('  PASS  ' if cond else '  FAIL  ') + msg)
    if not cond:
        _FAILS.append(msg)
    return bool(cond)


# ══════════════════════════════════════════════════ 三个洞
HOLES = [
    ('take 是从哪来的', 'etymology', 'H1 认 `怎么来的`，不认 `从…来的`'),
    ('这个词在上下文里指什么', 'wsd', 'H2 `在上下文里` 没进表（`在这个上下文里` 认）'),
    ('what does take mean here', 'wsd', 'H3 英文 `here` 当上下文标记没进表'),
]

# 洞的同族说法：同一意图的变体。**只报数，不判** —— 不为收它们牺牲探针。
HOLES_FAMILY = [
    ('这个词是从哪儿来的', 'etymology'),
    ('这个词从何而来', 'etymology'),
    ('这个说法从哪来的', 'etymology'),
    ('take 是从哪里来的', 'etymology'),
    ('这个词的来历是什么', 'etymology'),
    ('这词打哪儿来的', 'etymology'),
    ('这个词在上下文里是什么意思', 'wsd'),
    ('在上下文里这个词指什么', 'wsd'),
    ('上下文里它指什么意思', 'wsd'),
    ('what does take mean here in this sentence', 'wsd'),
    ('what does take mean in here', 'wsd'),
    ('so what does take mean here', 'wsd'),
]

# 主语料 = gaps2 那 54 条（逐字相同，便于交叉核对）+ 本版新增的相邻形状。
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
    'take 在这个上下文里是什么意思',
    '用 take 在这个上下文里造个句子',
    '这个例句来自哪里',
    '这个词源于哪里',
    '这个词的由来是什么',
    'what is the origin of this word',
    'how do i use take in this context',
    # ── 本版新增：与三个洞相邻、但**不该被改**的形状 ──
    '用 take 在上下文里造个句子',            # 期望 example —— 这是「裸 在上下文里」的杀伤点
    '在上下文里用 take 造句',                # 期望 example
    'here 有几个意思',                       # 期望 wsd/definition —— 查 here 这个词本身
    'take 从这里开始是什么意思',             # 期望 definition（`从` 不是意图）
    '这个例句是从哪来的',                    # 期望 ??? 见 §1.7 观察项
]

# 「关键词自己就是查询词」探针 —— 补词最危险的一类回归
HIJACK_PROBES = [
    ('mean 的同义词有哪些', 'synonym'),
    ('mean 的词源是什么', 'etymology'),
    ('derivative 的意思是什么', 'definition'),
    ('take 和 mean 有什么区别', 'difference'),
    ('来自 的意思是什么', 'definition'),
    ('来自 的同义词有哪些', 'synonym'),
    ('上下文 的意思是什么', 'definition'),
    ('context 的同义词有哪些', 'synonym'),
    ('the meaning of context', 'definition'),
    # 本版新增：`here` 这个词本身
    ('here 的意思是什么', 'definition'),
    ('here 的同义词有哪些', 'synonym'),
    ('what does here mean', 'definition'),
    ('the meaning of here', 'definition'),
    # 本版新增：`从哪来` 这几个字本身
    ('来的 意思是什么', 'definition'),
    ('哪来的 是什么意思', 'definition'),
]

# 相邻类型保护探针：今天判对，补词后必须仍判对
GUARD_PROBES = [
    ('用 take 造几个例句', 'example'),
    ('给我几个 take 的句子', 'example'),
    ('give me some examples of take', 'example'),
    ('用 take 在这个上下文里造个句子', 'example'),
    ('用 take 在上下文里造个句子', 'example'),
    ('take 的用法有哪些', 'usage'),
    ('how to use take in a sentence', 'usage'),
    ('take 的词源是什么', 'etymology'),
    ('这个单词的词源故事是什么？', 'etymology_story'),
    ('take 的派生词有哪些', 'derivation'),
    ('take 的同义词有哪些', 'synonym'),
    ('take 是什么意思', 'definition'),
]

# 候选：{侧: {名字: [要追加的关键词]}}。**英文一律小写**（实现先 lower 再匹配）。
CANDIDATES = {
    'etymology': {
        '裸词 从哪来的': ['从哪来的'],
        '裸词 哪来的': ['哪来的'],
        r'从哪(?:儿|里)?来的': [r'从哪(?:儿|里)?来的'],
        r'从哪(?:儿|里)?来的?（的 可省）': [r'从哪(?:儿|里)?来的?'],
        r'(?:是)?从哪(?:儿|里)?来的?': [r'(?:是)?从哪(?:儿|里)?来的?'],
        r'从(?:哪|何)(?:儿|里)?来': [r'从(?:哪|何)(?:儿|里)?来'],
        '从哪来族 + 从何而来': [r'从(?:哪|何)(?:儿|里)?来', '从何而来'],
        '从哪来族 + 来历': [r'从(?:哪|何)(?:儿|里)?来', '来历'],
        # 「同上，但要求**主语是被查的那个词**」—— 这是本轮量出来的关键区分：
        # `这个例句是从哪来的` 问的是例句的来历，不该被判成词源。
        r'subject=latin 词 + 从哪来': [r'\b[a-z]{2,}\s*是?从(?:哪|何)(?:儿|里)?来'],
        r'subject=词/说法 + 从哪来': [r'(?:词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?来'],
        r'subject 合并 + 从哪来': [r'(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?来'],
        r'subject 合并 + 从何(而)来': [r'(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来'],
    },
    'wsd': {
        '裸词 在上下文里': ['在上下文里'],
        '裸词 here': ['here'],
        r'\bmean\s+here\b': [r'\bmean\s+here\b'],
        r'\b(?:mean|meaning)\s+here\b': [r'\b(?:mean|meaning)\s+here\b'],
        r'\bmean(?:s|ing)? here\b': [r'\bmean(?:s|ing)?\s+here\b'],
        '在上下文里 + 指/是/什么意思（结构）': [
            r'在上下文里\s*(?:指|是|表示|什么意思)'],
        '在上下文里(?:指|表示)': [r'在上下文里(?:指|表示)'],
        '(?:在|这个)上下文里(?:指|表示|是)': [r'(?:在|这个)上下文里(?:指|表示|是)'],
        '上下文里(?:指|表示)': [r'上下文里(?:指|表示)'],
        # 两条合起来（本侧有 2 个洞，候选要能一起修满）
        r'结构(上下文里指) + \bmean here\b': [
            r'在上下文里(?:指|表示|是)', r'\bmean\s+here\b'],
        r'结构(上下文里指) + \b(?:mean|meaning) here\b': [
            r'在上下文里(?:指|表示|是)', r'\b(?:mean|meaning)\s+here\b'],
        r'结构(上下文里指) + 裸 here': [
            r'在上下文里(?:指|表示|是)', 'here'],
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


def strip_kw(base, added):
    """基线 = 现表**减去**本版加的那几条。

    不抄一份字面量表进脚本（V11.74 的教训：那等于测脚本）；也不能直接用现表当基线
    （会把「洞已经修好」当既定事实，§1 的复现就成空的）。
    所以从**活的表对象**里减，减不到就立刻说出来 —— 配置漂移必须可见。
    """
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


# 本版落进 `ai_helper.question_types` 的那几条（重建基线用）。
# **改码前跑量测时这里是空的**；落码之后填上，§1 就能从现表减回基线、把三个洞重新复现出来。
APPLIED = {
    'etymology': [r'(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来'],
    'wsd': [r'在上下文里(?:指|表示|是)', r'\bmean\s+here\b'],
}


# ══════════════════════════════════════════════════ §1 基线
def s1_baseline(h):
    sec('§1 基线：三个洞复现 + 复算忠实度 + 探针基线')
    base = strip_kw(h.question_types, APPLIED) if APPLIED else \
        {t: list(v) for t, v in h.question_types.items()}

    n_all = len([k for v in h.question_types.values() for k in v])
    n_add = len([k for v in APPLIED.values() for k in v])
    n_base = len([k for v in base.values() for k in v])
    ok(n_base + n_add == n_all,
       '§1.0 基线可重建：现表 %d 条 = 基线 %d 条 + 本版 %d 条' % (n_all, n_base, n_add))

    for q, expect, why in HOLES:
        got = winner(q, base)
        ok(got == 'general', '§1.1 %-30r → %-9s（洞：期望 %s / %s）' % (q[:28], got, expect, why))
        ok(h.detect_question_type(q) == winner(q, h.question_types),
           '§1.2 实现与复算在**当前表**上一致（%s）' % h.detect_question_type(q))

    bad = [(q, winner(q, h.question_types), h.detect_question_type(q)) for q in CORPUS
           if winner(q, h.question_types) != h.detect_question_type(q)]
    ok(not bad, '§1.3 复算模型与实现在 %d 条主语料上逐条一致 %s' % (len(CORPUS), bad or ''))

    bad2 = [(q, winner(q, base), e) for q, e in HIJACK_PROBES if winner(q, base) != e]
    ok(not bad2, '§1.4 %d 条「查询词就是关键词」探针今天全对 %s' % (len(HIJACK_PROBES), bad2 or ''))

    bad3 = [(q, winner(q, base), e) for q, e in GUARD_PROBES if winner(q, base) != e]
    ok(not bad3, '§1.5 %d 条「相邻类型」保护探针今天全对 %s' % (len(GUARD_PROBES), bad3 or ''))

    print('\n  §1.6 同族说法的今天（只报，不判）：')
    for q, expect in HOLES_FAMILY:
        mark = '' if winner(q, base) == expect else '   ← 不是期望的 %s' % expect
        print('    %-42r → %-10s%s' % (q[:40], winner(q, base), mark))

    print('\n  §1.7 观察项（今天 → 补词后要有交代）：')
    for q in ['这个例句是从哪来的', '在上下文里用 take 造句', 'here 有几个意思',
              'take 从这里开始是什么意思']:
        print('    %-42r → %-12s' % (q[:40], winner(q, base)))
    return base


# ══════════════════════════════════════════════════ §2 候选对比
def s2_candidates(base):
    sec('§2 候选对比：修洞 / 洞外翻面 / 抢走探针 / 压坏相邻')
    print('  %-44s %-7s %-7s %-7s %-6s %s'
          % ('候选', '本侧修', '洞外翻', '抢探针', '压相邻', '明细'))
    print('  ' + '-' * 120)

    rows = []
    for side, cands in CANDIDATES.items():
        holes_side = [(q, e) for q, e, _w in HOLES if e == side]
        for name, kws in cands.items():
            table = with_kw(base, side, kws)
            fixed = sum(1 for q, e in holes_side if winner(q, table) == e)
            flips = [(q, winner(q, base), winner(q, table)) for q in CORPUS
                     if winner(q, base) != winner(q, table)
                     and q not in [x[0] for x in HOLES]]
            hij = [(q, winner(q, table), e) for q, e in HIJACK_PROBES
                   if winner(q, table) != e]
            brk = [(q, winner(q, table), e) for q, e in GUARD_PROBES
                   if winner(q, table) != e]
            rows.append((side, name, kws, fixed, len(holes_side), flips, hij, brk))
            detail = '; '.join('%r %s→%s' % (q[:20], a, b) for q, a, b in (hij + brk + flips)[:2])
            print('  %-44s %-7s %-7s %-7s %-6s %s'
                  % ('%s + %s' % (side[:9], name),
                     '%d/%d' % (fixed, len(holes_side)),
                     len(flips), len(hij), len(brk), detail))
    print()

    for side in CANDIDATES:
        n = len([x for x in HOLES if x[1] == side])
        good = [r for r in rows if r[0] == side and r[3] == n and not r[6] and not r[7]]
        ok(bool(good),
           '§2.1 [%s] 有候选修满本侧 %d 个洞且 0 抢探针 / 0 压相邻（%d 个：%s）'
           % (side, n, len(good), ' / '.join(r[1] for r in good)))
    return rows


# ══════════════════════════════════════════════════ §3 定选
def s3_chosen(base, rows):
    sec('§3 定选')
    table = base
    for side, kws in CHOICE.items():
        table = with_kw(table, side, kws)
    print('  CHOICE = %s\n' % CHOICE)

    for q, expect, _why in HOLES:
        got = winner(q, table)
        ok(got == expect, '§3.1 洞已修 %-30r → %-11s（期望 %s）' % (q[:28], got, expect))

    for q, expect in HOLES_FAMILY:
        got = winner(q, table)
        print('  §3.2 同族 %-42r → %-11s%s'
              % (q[:40], got, '' if got == expect else '   ← 期望 %s' % expect))

    hij = [(q, winner(q, table), e) for q, e in HIJACK_PROBES if winner(q, table) != e]
    ok(not hij, '§3.3 %d 条探针一条都没被抢走 %s' % (len(HIJACK_PROBES), hij or ''))

    brk = [(q, winner(q, table), e) for q, e in GUARD_PROBES if winner(q, table) != e]
    ok(not brk, '§3.4 %d 条相邻类型保护探针全对 %s' % (len(GUARD_PROBES), brk or ''))

    flips = [(q, winner(q, base), winner(q, table)) for q in CORPUS
             if winner(q, base) != winner(q, table)
             and q not in [x[0] for x in HOLES]]
    print('  §3.5 主语料洞外翻面：%d 条' % len(flips))
    for q, a, b in flips:
        print('    · %-46r %s → %s' % (q[:44], a, b))
    ok(len(flips) == 0, '§3.6 主语料**洞外 0 条翻面**')

    # 定选必须与 §2 的结论对得上：这一组要在 §2 表里以「修满 + 0 抢 + 0 压」出现过
    found = False
    for side, name, kws, fixed, total, _f, h_, b_ in rows:
        if side in CHOICE and sorted(kws) == sorted(CHOICE[side]) and fixed == total \
                and not h_ and not b_:
            found = True
    ok(found, '§3.7 定选的这一组在 §2 表里对得上（不是事后拍脑袋）')

    # 跨度实值：定选的每条到底多长 —— 这是「为什么会赢」的依据
    for side, kws in CHOICE.items():
        for kw in kws:
            m = re.search(kw, ' '.join([q for q, _e, _w in HOLES]).lower())
            print('  §3.8 [%s] %-34r 在洞上匹配跨度 %s'
                  % (side, kw, (m.end() - m.start()) if m else '—'))

    # 反向：删掉这几条，三个洞必须立刻复现（证明修好是它们带来的）
    for q, _e, _w in HOLES:
        ok(winner(q, base) == 'general',
           '§3.9 反向：删掉定选 %-30r 立刻回到 general' % q[:28])


def s4_bare_words_hurt(rows):
    sec('§4 反向约束：裸词**必须**被量出会伤人，否则说明探针没咬合')
    want = [
        ('etymology', '裸词 哪来的'),
        ('wsd', '裸词 here'),
        ('wsd', '裸词 在上下文里'),
    ]
    for side, name in want:
        row = [r for r in rows if r[0] == side and r[1] == name]
        ok(bool(row), '§4.1 候选表里有 %r' % name)
        if not row:
            continue
        _s, _n, _k, fixed, total, flips, hij, brk = row[0]
        ok(bool(hij or brk or flips),
           '§4.2 裸词 %-14r 抢探针 %d / 压相邻 %d / 洞外翻面 %d → 不能用'
           % (name, len(hij), len(brk), len(flips)))
        print('      明细：%s' % ('; '.join(
            ['抢 %r→%s' % (q[:18], a) for q, a, _e in hij]
            + ['压 %r→%s' % (q[:18], a) for q, a, _e in brk]
            + ['翻 %r %s→%s' % (q[:18], a, b) for q, a, b in flips][:3]) or '（无）'))


def main():
    print('=' * 78)
    print('measure_question_type_gaps3 —— 最后三个覆盖洞该补什么（只读，不改码）')
    print('=' * 78)
    h = ai_helper.AIHelper()
    base = s1_baseline(h)
    rows = s2_candidates(base)
    s3_chosen(base, rows)
    s4_bare_words_hurt(rows)

    print('\n' + '=' * 78)
    if _FAILS:
        print('FAIL  %d 项' % len(_FAILS))
        sys.exit(1)
    print('PASS  全部通过')
    sys.exit(0)


# ══════════════════════════════════════════════════ 定选（§2 结论回填）
# 回填值必须能在 §2 表里找到同一行，§3.7 会核对 —— 不许事后拍脑袋加词。
CHOICE = {
    'etymology': [r'(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来'],
    'wsd': [r'在上下文里(?:指|表示|是)', r'\bmean\s+here\b'],
}

if __name__ == '__main__':
    main()
