#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""measure_question_type_gaps2.py —— 剩下三个覆盖洞该补什么（只读，不改码）

背景：V11.74 修了两个英文洞（`what does take mean` / `what are the derivatives of take`），
但守卫 `check_question_type` §7 里还**如实钉着**两个缺口，另外本脚本量出第三个：

    H1  '这个词来自哪里'                      → 期望 etymology，实际 general（表里只有 来源/由来/词源）
    H2  'what does take mean 在这个上下文里'   → 期望 wsd，实际 general（`mean` 与中文上下文词各说各话）
    H3  'what does take mean in this context'  → 期望 wsd，实际 general（表里只有 in this sentence）

**为什么不能「加个词」了事**：判据是「匹配跨度最长者胜」。中文关键词的跨度
（`在这个上下文里` = 8）远长于英文（`sentence` = 8 也够），一条放错位置就会把
别的类型整类吃掉 —— V11.74 就是量这个才放弃裸 `mean`（抢走 6/14 条探针）。

本节要量的是：**哪一组候选能修满三个洞，同时 0 抢走探针、0 压坏相邻类型**。

三节：

  §1 基线：复现三个洞；独立复算（不调 `detect_question_type`）与实现逐条比对；
     把「今天本来就对」的探针钉成基线，后面任何一条被压坏都算回归。
  §2 候选对比：每个候选算四个数 —— fix / flip（洞之外的翻面）/ hijack（被抢走的探针）/
     break（相邻类型被压坏的条数，逐条列出）。
  §3 定选：把选中的那一组逐条核对，并做反向（删掉 → 三个洞必须复现）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_question_type_gaps2.py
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
    ('这个词来自哪里', 'etymology', 'H1 缺 `来自`（表里只有 来源/由来/词源）'),
    ('what does take mean 在这个上下文里', 'wsd', 'H2 中英混写：`mean` 与中文上下文词各说各话'),
    ('what does take mean in this context', 'wsd', 'H3 英文只有 in this sentence，没有 in this context'),
]

# 洞的「同族说法」：同一个意图的变体。修洞时顺手看一眼能吃下多少，
# 但**不许**为了收它而牺牲下面的探针。
HOLES_FAMILY = [
    ('take 来自哪里', 'etymology'),
    ('这个词借自哪里', 'etymology'),
    ('这个词怎么来的', 'etymology'),
    ('这个词起源于哪里', 'etymology'),
    ('这个词借用自什么语言', 'etymology'),
    ('what language does take come from', 'etymology'),
    ('what does take mean 在这句话里', 'wsd'),
    ('what does take mean in this sentence', 'wsd'),
    ('what does the word take mean in this context', 'wsd'),
]

# 主语料 = V11.74 那 46 条（逐字相同，便于交叉核对）+ 本版新增的相邻形状。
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
    # ── 本版新增：与本版三个洞相邻、但**不该被改**的形状 ──
    'take 在这个上下文里是什么意思',        # 已经是 wsd（中文双向交替那条在管）
    '用 take 在这个上下文里造个句子',        # 期望 example —— 上下文词不该压过「造句」
    '这个例句来自哪里',                    # 期望 example？还是 etymology？见 §2 观察项
    '这个词源于哪里',                      # 今天是 etymology（`词源` 蹭到了「词-源」）
    '这个词的由来是什么',
    'what is the origin of this word',
    'how do i use take in this context',   # 期望 usage
]

# 「关键词自己就是查询词」探针 —— 补词最危险的一类回归（V11.74 的教训）
HIJACK_PROBES = [
    ('mean 的同义词有哪些', 'synonym'),
    ('mean 的词源是什么', 'etymology'),
    ('derivative 的意思是什么', 'definition'),
    ('take 和 mean 有什么区别', 'difference'),
    # 本版新增：查「来自」「上下文」这两个词本身
    ('来自 的意思是什么', 'definition'),
    ('来自 的同义词有哪些', 'synonym'),
    ('上下文 的意思是什么', 'definition'),
    ('context 的同义词有哪些', 'synonym'),
    ('the meaning of context', 'definition'),
]

# 相邻类型保护探针：今天判对，补词后必须仍判对
GUARD_PROBES = [
    ('用 take 造几个例句', 'example'),
    ('给我几个 take 的句子', 'example'),
    ('give me some examples of take', 'example'),
    ('take 的用法有哪些', 'usage'),
    ('how to use take in a sentence', 'usage'),
    ('take 的词源是什么', 'etymology'),
    ('这个单词的词源故事是什么？', 'etymology_story'),
    ('take 的派生词有哪些', 'derivation'),
]

# 候选：{侧: {名字: [要追加的关键词]}}
CANDIDATES = {
    'etymology': {
        '裸词 来自': ['来自'],
        '裸词 借自': ['借自'],
        '来自 + 借自': ['来自', '借自'],
        '来自|借自 (正则)': [r'来自|借自'],
        '源自|来自|借自': ['源自', '来自', '借自'],
        # 「X 不接 的」：`来自 的意思是什么` 里 `来自` 是**话题**（被查的那个词），
        # 不是意图。负向预查把这种形状排除掉，跨度仍是 2（不动别的判定）。
        '来自(?! 的)': [r'来自(?!\s*的)'],
        '来自(?! 的) + 借自(?! 的)': [r'来自(?!\s*的)', r'借自(?!\s*的)'],
        '来自(?:哪里|哪儿|什么|哪个)': [r'来自(?:哪里|哪儿|什么|哪个)'],
        # 同族措辞（`这个词怎么来的` / `起源于` / `借用自` / `come from`）——
        # 同一个意图的变体。本侧只用它们做**候选对比**，能不能进表看 §2 的数。
        '同族：怎么来的': ['怎么来的'],
        '同族：起源于': ['起源于'],
        '同族：借用自/借来的/借词': ['借用自', '借来的', '借词'],
        '同族：come from': ['come from'],
        '来自(?! 的) + 借自(?! 的) + 同族全部': [r'来自(?!\s*的)', r'借自(?!\s*的)',
                                          '怎么来的', '起源于', '借用自', '借来的', '借词', r'\bcomes? from'],
    },
    'wsd': {
        '裸词 在这个上下文里': ['在这个上下文里'],
        '裸词 上下文': ['上下文'],
        'in this context': ['in this context'],
        '中文短语 + 英文短语': ['在这个上下文里', 'in this context'],
        '结构正则 mean 后接中文上下文': [r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)'],
        '结构正则 + in this context': [r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)',
                                    'in this context'],
        # 「mean/meaning + 上下文」——把英文的 mean 与上下文词**绑在一起**，
        # 这样 `用 take 在这个上下文里造个句子` 这种没有 mean 的提问完全不受影响。
        '(?:mean|meaning) + in this context': [r'(?:mean|meaning)\s+in this context'],
        '两条结构正则': [r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)',
                    r'(?:mean|meaning)\s+in this context'],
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

    不抄一份字面量表（V11.74 的教训：抄进脚本就是测脚本）；也不能直接用现表当基线
    （那会把「洞已经修好」当既定事实，§1 的复现就成空的）。
    所以从**活的表对象**里减，并且减不到就说出来 —— 配置漂移要立刻可见。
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


# 本版已经落进 `ai_helper.question_types` 的那几条（重建基线用）
APPLIED = {
    'etymology': [r'来自(?!\s*的)', r'借自(?!\s*的)',
                  '怎么来的', '起源于', '借用自', '借来的', '借词', r'\bcomes? from'],
    'wsd': [r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)',
            r'(?:mean|meaning)\s+in this context'],
}


# ══════════════════════════════════════════════════ §1 基线
def s1_baseline(h):
    sec('§1 基线：三个洞复现 + 复算模型忠实度 + 探针基线')
    # 基线 = 现表减去本版已加的那几条（见 APPLIED / strip_kw）
    base = strip_kw(h.question_types, APPLIED)
    ok(len([k for v in base.values() for k in v]) + len([k for v in APPLIED.values() for k in v])
       == len([k for v in h.question_types.values() for k in v]),
       '§1.0 基线重建可信：现表 %d 条 = 基线 %d 条 + 本版 %d 条'
       % (len([k for v in h.question_types.values() for k in v]),
          len([k for v in base.values() for k in v]),
          len([k for v in APPLIED.values() for k in v])))

    for q, expect, why in HOLES:
        got = winner(q, base)
        ok(got == 'general', '§1.1 %-38r → %-9s（洞：期望 %s / %s）' % (q[:36], got, expect, why))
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
        print('    %-44r → %-10s%s' % (q[:42], winner(q, base), mark))

    # 「观察项」：这些今天判什么，补词后若变了要说清楚得失（不是硬判据）
    print('\n  §1.7 观察项（今天 → 补词后要有交代）：')
    for q in ['用 take 在这个上下文里造个句子', '这个例句来自哪里', '这个词源于哪里']:
        print('    %-44r → %-12s' % (q[:42], winner(q, base)))
    return base


# ══════════════════════════════════════════════════ §2 候选对比
def s2_candidates(base):
    sec('§2 候选对比：修洞 / 洞外翻面 / 抢走探针 / 压坏相邻')
    print('  %-38s %-8s %-7s %-7s %-6s %s'
          % ('候选', '本侧修', '洞外翻', '抢探针', '压相邻', '明细'))
    print('  ' + '-' * 118)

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
            detail = '; '.join('%r %s→%s' % (q[:22], a, b) for q, a, b in (flips + brk)[:2])
            print('  %-38s %-8s %-7s %-7s %-6s %s'
                  % ('%s + %s' % (side[:9], name),
                     '%d/%d' % (fixed, len(holes_side)),
                     len(flips), len(hij), len(brk), detail))
    print()

    for side in CANDIDATES:
        n = len([x for x in HOLES if x[1] == side])
        good = [r for r in rows if r[0] == side and r[3] == n and not r[6] and not r[7]]
        ok(bool(good),
           '§2.1 [%s] 有候选修满本侧洞且 0 抢探针 / 0 压相邻（%d 个：%s）'
           % (side, len(good), ' / '.join(r[1] for r in good)))

    # 反向：裸词 `上下文` 必须被量出会抢/压，否则说明探针没咬合
    bare = [r for r in rows if r[1] == '裸词 上下文']
    ok(bare and (bare[0][6] or bare[0][7]),
       '§2.2 裸词 `上下文` 抢走 %d / 压坏 %d → 不能用（否则探针没咬合）'
       % (len(bare[0][6]) if bare else -1, len(bare[0][7]) if bare else -1))
    return rows


# ══════════════════════════════════════════════════ §3 定选
# 与 §2 的结论同步：**先跑 §2，再回填这里**（回填值必须能在 §2 表里找到同行）。
CHOICE = {
    # 「来自」不接「的」：把「X 的…」这种话题在前的形状排除掉，
    # 否则 `来自 的意思是什么` 会被判成 etymology（跨度持平，按表内先后 etymology 在前）
    'etymology': [r'来自(?!\s*的)', r'借自(?!\s*的)',
                  '怎么来的', '起源于', '借用自', '借来的', '借词', r'\bcomes? from'],
    # 两条都把英文 `mean` 与上下文词**绑在一起**，`用 take 在这个上下文里造个句子` 不受影响
    'wsd': [r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)',
            r'(?:mean|meaning)\s+in this context'],
}


def s3_chosen(base):
    sec('§3 定选：%s' % CHOICE)
    table = base
    for side, kws in CHOICE.items():
        table = with_kw(table, side, kws)

    for q, expect, _why in HOLES:
        got = winner(q, table)
        ok(got == expect, '§3.1 洞已修 %-38r → %-11s（期望 %s）' % (q[:36], got, expect))

    for q, expect in HOLES_FAMILY:
        got = winner(q, table)
        print('  §3.2 同族 %-44r → %-11s%s'
              % (q[:42], got, '' if got == expect else '   ← 期望 %s' % expect))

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

    # 跨度实值：中文短语必须比英文长得多 —— 这是「放哪一侧」的依据
    for kw in ['在这个上下文里', 'in this context', '上下文', 'in this sentence']:
        print('  §3.7 关键词 %-18r 跨度 %d' % (kw, len(kw)))

    # 反向：删掉这几条，三个洞必须立刻复现（证明修好是它们带来的）
    for q, _e, _w in HOLES:
        ok(winner(q, base) == 'general',
           '§3.8 反向：删掉这几条 %-36r 立刻回到 general' % q[:34])


def main():
    print('=' * 78)
    print('measure_question_type_gaps2 —— 剩下三个覆盖洞该补什么（只读，不改码）')
    print('=' * 78)
    h = ai_helper.AIHelper()
    base = s1_baseline(h)
    s2_candidates(base)
    s3_chosen(base)

    print('\n' + '=' * 78)
    if _FAILS:
        print('FAIL  %d 项' % len(_FAILS))
        sys.exit(1)
    print('PASS  全部通过')
    sys.exit(0)


if __name__ == '__main__':
    main()
