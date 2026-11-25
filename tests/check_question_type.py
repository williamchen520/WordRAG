# -*- coding: utf-8 -*-
"""V11.61 守卫：`detect_question_type` 的判据与配置必须是真的。

背景（卡片 ⑦ / V11.49「已知未修 ⑤」）：

    `detect_question_type` 用**子串匹配**，而 `question_types` 里有 4 条写成了正则
    （`讲一下.*故事` / `给我.*故事` / `给我.*句` / `什么意思.*上下文`）→ **永远匹配不上**。

实测（`tests/measure_question_type.py`）订正了两处：

  ① 「永远匹配不上」**不成立** —— 字面打出 `.*` 三个字符照样命中（4/4）。
     准确说法是「**意图覆盖为 0**」。判据方向写错，结论就会写成「实现坏了」（其实没坏）。
  ② 卡片没提的更严重问题：**跨类型遮蔽 12 对**（3 对真遮蔽）。
     `story` ⊂ `history`、`sentence` ⊂ `in this sentence`、`不同` ⊂ `不同含义`，
     而判据是「第一个命中胜出」→ **谁在 dict 里靠前谁赢**，不是「谁更具体」。
     24 条无争议样本错判 **7/24**。

V11.61 改法：`re.search` + **匹配跨度最长者胜**（跨度相同按表里先后稳定择一）。

V11.74 补了两个英文覆盖洞（`what does take mean` / `what are the derivatives of take`
以前一个关键词都不命中、落到 general），见 §11。⚠️ 那两条**不许退回裸词**：
判据是「跨度最长者胜」，裸 `mean` 会把 `mean 的同义词有哪些` 抢成 definition
（实测抢走 6/14 条探针，见 `tests/measure_question_type_gaps.py`）。

本守卫 11 节：形状 / 预编译 / 判据两个方向 / 独立复算 / 已知缺口报数 / 性能 / 两个英文覆盖洞。

用法：./venv_rag/Scripts/python.exe tests/check_question_type.py
"""
import inspect
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                        # pragma: no cover
    pass

import ai_helper  # noqa: E402

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))


def sec(title):
    print('\n' + '-' * 74)
    print(title)
    print('-' * 74)


def new_helper():
    return ai_helper.AIHelper()


# ══════════════════════════════════════════════════════════════ §1 判据形状
def s1_source_shape():
    sec('§1 detect_question_type 的源码形状：不许退回子串 + 第一个命中')
    src = inspect.getsource(ai_helper.AIHelper.detect_question_type)
    code = '\n'.join(l for l in src.split('\n')
                     if l.strip() and not l.strip().startswith('#'))
    body = code.split('"""')[-1] if '"""' in code else code

    ok('kw in question_lower' not in body,
       '§1.1 代码里没有 `kw in question_lower`（子串判据已移除）')
    ok('pattern.search' in body,
       '§1.2 用的是 `pattern.search`（正则，不是 `in`）')
    ok('m.end() - m.start()' in body,
       '§1.3 用 `m.end() - m.start()` 算跨度（判据是「最具体者胜」）')
    ok('span > best_span' in body,
       '§1.4 用严格的 `span > best_span`（跨度平局时保留先出现的那条，稳定）')
    ok('return best_type or' in body,
       '§1.5 没有命中时返回 general（不是 None）')

    # 反向：注释里可以出现旧写法（说明历史），但代码行不许
    ok(code.count('for q_type, keywords in self.question_types.items()') == 0,
       '§1.6 不再按 `question_types.items()` 边遍历边 return（旧的双层循环）')


# ══════════════════════════════════════════════════════════════ §2 预编译表
def s2_patterns(helper):
    sec('§2 预编译表必须与 question_types 一一对应')
    flat = [(t, kw) for t, kws in helper.question_types.items() for kw in kws]
    pats = helper._question_patterns
    ok(len(pats) == len(flat),
       '§2.1 `_question_patterns` 条数 = 关键词总数（%d / %d）' % (len(pats), len(flat)))
    ok(len(flat) == 95, '§2.2 关键词总数仍是 **95**（%d；V11.75 补 10 条 = 8 条词源措辞 + 2 条 wsd 结构，'
                        'V11.87 补 3 条 = 1 条带主语约束的词源结构 + 2 条把上下文标记绑在动词上的结构）'
                        % len(flat))
    ok(len(helper.question_types) == 12,
       '§2.3 类型数仍是 **12**（%d）' % len(helper.question_types))
    same_order = all(pats[i][0] == flat[i][0] and pats[i][1] == flat[i][1]
                     for i in range(min(len(pats), len(flat))))
    ok(same_order, '§2.4 顺序完全一致（类型顺序 → 类型内顺序），跨度平局靠它稳定')
    ok(all(hasattr(p, 'search') for _t, _k, p in pats),
       '§2.5 每条都是编译好的正则（有 `.search`）')


# ══════════════════════════════════════════════════════════════ §3 非法正则不许炸
def s3_fallback():
    sec('§3 非法正则不许炸服务，也不许静默（走**真实**的编译函数，不自己模拟）')
    h = ai_helper.AIHelper()
    ok(h.question_pattern_fallback == [],
       '§3.1 当前表里没有非法正则（fallback 列表为空）')

    # 喂一条真的非法正则给**被测的那个函数**（`_compile_question_patterns`）
    pats, fb = ai_helper._compile_question_patterns({'_probe': ['C++(unclosed', '正常词']})
    ok(len(pats) == 2, '§3.2 非法正则不会让编译中断（2 条都还在：%d）' % len(pats))
    ok(len(fb) == 1 and fb[0][0] == '_probe',
       '§3.3 失败的那条被记进 fallback，且带类型名（%r）' % (fb,))
    ok(fb and fb[0][1] == 'C++(unclosed', '§3.4 记录里带原始关键词（事后查得到是谁）')
    ok(fb and fb[0][2], '§3.5 记录里带错误原因（不是空字符串）')

    # 退回后仍能按**字面**匹配（不是彻底丢掉这条配置）
    probe_q = 'what about C++(unclosed here'
    hit = [t for t, _k, p in pats if p.search(probe_q)]
    ok(hit == ['_probe'], '§3.6 退回 re.escape 后仍能按字面命中（%s）' % hit)

    # 正常词不受影响
    ok('正常词' in probe_q or any(p.search('这是正常词') for _t, k, p in pats if k == '正常词'),
       '§3.7 同表里的正常关键词照常工作')

    # 源码断言：兜底那两行必须真的在函数里
    src = inspect.getsource(ai_helper._compile_question_patterns)
    ok('except re.error' in src, '§3.8 编译器里真的有 `except re.error`（不是别的异常）')
    ok('re.escape(kw)' in src, '§3.9 兜底用的是 `re.escape`（退回字面语义，不炸）')
    init_src = inspect.getsource(ai_helper.AIHelper.__init__)
    ok('_compile_question_patterns(self.question_types)' in init_src,
       '§3.10 `__init__` 真的调了它（不是另写一份编译逻辑，铁律 1）')


# ══════════════════════════════════════════════════════════════ §4 表形状
def s4_table(helper):
    sec('§4 关键词表的形状约束')
    flat = [(t, kw) for t, kws in helper.question_types.items() for kw in kws]

    lower_bad = [(t, kw) for t, kw in flat if kw != kw.lower()]
    ok(not lower_bad, '§4.1 关键词全小写（问题已被 lower，大写条目永远匹配不上）%s' % lower_bad)

    empty_bad = []
    for t, _kw, pat in helper._question_patterns:
        if pat.search(''):
            empty_bad.append((t, pat.pattern))
    ok(not empty_bad, '§4.2 没有能匹配空串的正则（否则跨度 0 会污染比较）%s' % empty_bad)

    dup = []
    for t, kws in helper.question_types.items():
        seen = set()
        for kw in kws:
            if kw in seen:
                dup.append((t, kw))
            seen.add(kw)
    ok(not dup, '§4.3 同一类型内没有重复关键词 %s' % dup)

    # V11.74：从「≤4 条」的松上界改成**精确集合**。
    # 松上界只防「表变成正则汤」，防不住「多一条正则偷偷进来」——
    # 而每多一条 `.*` 类正则，都可能靠跨度把别的类型吃掉（V11.74 就是量这个才放弃裸词）。
    meta = [kw for _t, kw in flat if _re_meta(kw)]
    ok(set(meta) == set(EXPECTED_META),
       '§4.4 含正则元字符的条目**正好是这 %d 条**（多一条少一条都红）\n'
       '         实际：%s\n         期望：%s'
       % (len(EXPECTED_META), meta, EXPECTED_META))


def _re_meta(kw):
    return bool(re.search(r'[.\\^$*+?{}\[\]|()]', kw))


# V11.74 把「≤4 条」改成精确集合，这份清单就是判据本身。
EXPECTED_META = [
    '讲一下.*故事',
    '给我.*故事',
    '(?:什么意思.*上下文|上下文.*什么意思)',
    'derivatives? of',
    r'does .+ mean[^\w]*$',
    # V11.75：两条「mean 与上下文词绑定」+ 两条「来自/借自 不接『的』」+ 一条词源英文
    r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)',
    r'(?:mean|meaning)\s+in this context',
    r'来自(?!\s*的)',
    r'借自(?!\s*的)',
    r'\bcomes? from',
    # V11.87：三条，仍然全是结构（一条带主语约束，两条把上下文标记绑在动词上）
    r'(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来',
    r'在上下文里(?:指|表示|是)',
    r'\bmean\s+here\b',
]


# ══════════════════════════════════════════════════════════════ §5 两个方向
def s5_both_directions(helper):
    sec('§5 判据的两个方向：该红的要红，不该红的不能红')

    # 5A 该红的：跨类型遮蔽必须消失
    red = [
        ('what is the history of this word', 'etymology', 'story ⊂ history'),
        ('the history of the word take', 'etymology', '同上'),
        ('what does take mean in this sentence', 'wsd', 'sentence ⊂ in this sentence'),
        ('这几个不同含义怎么分辨', 'wsd', '不同 ⊂ 不同含义'),
        ('take 在这个上下文里什么意思', 'wsd', '上下文在 什么意思 之前（原正则方向反了）'),
        ('take 在上下文中是什么意思', 'wsd', '同上'),
        ('给我几个 take 的句子', 'example', '原 `给我.*句` 子串下必死'),
        ('用 take 造几个句子', 'example', '同上，且句首不是「给我」'),
    ]
    for q, expect, why in red:
        got = helper.detect_question_type(q)
        ok(got == expect, '§5.1 [%s] %r → %s（期望 %s）' % (why, q[:34], got, expect))

    # 5B 不该红的：内置 5 条 + 常规样本仍对
    green = [
        ('这个单词的词源故事是什么？', 'etymology_story'),
        ('帮我分析这个单词的构词法', 'morphology'),
        ('推荐几种记忆这个单词的方法', 'memory'),
        ('用这个单词造几个例句', 'example'),
        ('take 的同义词有哪些', 'synonym'),
        ('take 的反义词是什么', 'antonym'),
        ('take 的派生词有哪些', 'derivation'),
        ('take 是什么意思', 'definition'),
        ('take 的用法有哪些', 'usage'),
        ('take 和 grasp 有什么区别', 'difference'),
        ('take 的词源是什么', 'etymology'),
        ('这个词有几种意思', 'wsd'),
    ]
    for q, expect in green:
        got = helper.detect_question_type(q)
        ok(got == expect, '§5.2 %-38r → %-16s（期望 %s）' % (q[:36], got, expect))


# ══════════════════════════════════════════════════════════════ §6 独立复算
def s6_recompute(helper):
    sec('§6 独立复算：最大跨度必须等于它的选择（不调用被测函数，铁律 25）')
    probes = ['what is the history of this word',
              'what does take mean in this sentence',
              '这几个不同含义怎么分辨',
              'take 在这个上下文里什么意思',
              '给我几个 take 的句子',
              '用 take 造几个例句',
              'take 的用法和意思',
              # V11.74 补的两个洞 + 它们的邻居（长说法 / 查询词就是关键词 / 带上下文）
              'what does take mean',
              'what does the word take mean',
              'what are the derivatives of take',
              'what does the word take mean in this sentence',
              'mean 的同义词有哪些',
              'derivative 的意思是什么']

    def recompute(q):
        ql = q.lower()
        best = None                                  # (span, -order, type)
        flat = [(t, kw) for t, kws in helper.question_types.items() for kw in kws]
        for order, (t, kw) in enumerate(flat):
            import re
            m = re.search(kw, ql)
            if not m:
                continue
            key = (m.end() - m.start(), -order)
            if best is None or key > best[0]:
                best = (key, t)
        return best[1] if best else 'general'

    bad = []
    for q in probes:
        a = recompute(q)
        b = helper.detect_question_type(q)
        if a != b:
            bad.append((q, a, b))
    ok(not bad, '§6.1 %d 条样本独立复算与实现一致 %s' % (len(probes), bad or ''))

    # 跨度的具体值：必须真的是「越长越具体」，不是巧合
    import re
    m1 = re.search('story', 'what is the history of this word')
    m2 = re.search('history', 'what is the history of this word')
    ok(m2.end() - m2.start() > m1.end() - m1.start(),
       '§6.2 `history`(%d) 跨度 > `story`(%d) → etymology 才该赢'
       % (m2.end() - m2.start(), m1.end() - m1.start()))


# ══════════════════════════════════════════════════════════════ §7 已知缺口报数
def s7_known_gaps(helper):
    sec('§7 已知缺口：如实报数（V11.87 起为 **0 条**，判据在 §13）')

    # V11.75 之前的两个缺口（`来自` 与中英混写）**已修**，判据在 §12。
    # V11.87 把最后三条也修了（`从哪来的` / `在上下文里` / `mean here`），判据在 §13。
    # 本节保留「报数」职责：**只要还剩一条就是红**，不许悄悄把清单缩短了事。
    still = [
        ('take 是从哪来的', 'etymology'),
        ('这个词在上下文里指什么', 'wsd'),
        ('what does take mean here', 'wsd'),
    ]
    left = [(q, helper.detect_question_type(q)) for q, _e in still
            if helper.detect_question_type(q) == 'general']
    ok(not left, '§7.1 已知缺口现在是 **0** 条（仍是 general 的：%s）' % (left or '无'))

    # 反向：既然号称「修完了」，就不许靠「把词塞进表里但表里连裸词也没有」来敷衍 ——
    # 表里仍然不许出现这三条的**裸词**形式（那会靠跨度抢走别的问题类型，见 §13.6）。
    flat = [kw for kws in helper.question_types.values() for kw in kws]
    for kw in ['从哪来的', '在上下文里', 'here', '哪来的']:
        ok(kw not in flat,
           '§7.2 表里仍然**没有**裸 %r（修法是结构，不是加词）' % kw)

    q = 'take 在这句话里是什么意思'
    ok(helper.detect_question_type(q) == 'wsd',
       '§7.3 「在这句话里」(wsd 活配置) 仍生效 → %s' % helper.detect_question_type(q))


# ══════════════════════════════════════════════════════════════ §11 两个英文覆盖洞
def s11_holes_fixed(helper):
    sec('§11 V11.74：两个英文覆盖洞已修，且**没有**用裸词去修')

    holes = [
        ('what are the derivatives of take', 'derivation', 'derive ≠ deriv-a-tive，以前一个都不中'),
        ('what does take mean', 'definition', 'meaning 不是 mean 的超串，方向反了'),
        ('what does the word take mean', 'definition', '长说法（中间多两个词）也要收下'),
        ('what does it mean', 'definition', '短说法'),
    ]
    for q, expect, why in holes:
        got = helper.detect_question_type(q)
        ok(got == expect, '§11.1 [%s] %r → %s（期望 %s）' % (why, q[:32], got, expect))

    # 反向约束（这才是本节的要点）：不许退回裸词。
    # 裸 `mean` / `derivative` 会把「问这个字本身」的提问抢跑（跨度最长者胜）。
    def_flat = helper.question_types['definition']
    der_flat = helper.question_types['derivation']
    ok('mean' not in def_flat,
       '§11.2 definition 里**没有**裸 `mean`（否则 `mean 的同义词` 会被判成释义）')
    ok('derivative' not in der_flat,
       '§11.3 derivation 里**没有**裸 `derivative`（否则 `derivative 的意思` 会被判成派生）')

    # 探针：这些问的是 mean / derivative 这两个词本身，判定必须保持原样
    probes = [
        ('mean 的同义词有哪些', 'synonym'),
        ('mean 的反义词是什么', 'antonym'),
        ('mean 的词源是什么', 'etymology'),
        ('mean 的用法有哪些', 'usage'),
        ('mean 的派生词有哪些', 'derivation'),
        ('the etymology of mean', 'etymology'),
        ('take 和 mean 有什么区别', 'difference'),
        ('what is the origin of mean', 'etymology'),
        ('what are the synonyms of mean', 'synonym'),
        ('derivative 的意思是什么', 'definition'),
        ('derivative 的词源是什么', 'etymology'),
        ('the etymology of derivative', 'etymology'),
        ('derivative 的同义词', 'synonym'),
        ('derivatives 怎么记', 'memory'),
    ]
    bad = [(q, helper.detect_question_type(q), e) for q, e in probes
           if helper.detect_question_type(q) != e]
    ok(not bad, '§11.4 %d 条「查询词就是关键词」探针全对 %s' % (len(probes), bad or ''))

    # `$` 锚定是量出来的，不是审美：去掉它，长问句会被 definition 吃掉
    ctx = [
        ('what does take mean in this sentence', 'wsd'),
        ('what does the word take mean in this sentence', 'wsd'),
        ('what does take mean in this sentence?', 'wsd'),
        ('take 在上下文中是什么意思', 'wsd'),
    ]
    bad2 = [(q, helper.detect_question_type(q), e) for q, e in ctx
            if helper.detect_question_type(q) != e]
    ok(not bad2, '§11.5 %d 条「带上下文」仍是 wsd（`$` 锚定保住的）%s'
       % (len(ctx), bad2 or ''))

    # 跨度与锚定必须量**真实在用的那条**（从编译表里取，不抄字面量 —— 铁律 1）。
    # 第一版这里写死了 `r'does .+ mean[^\w]*$'`，于是把配置改成不带 $ 时它照样绿：
    # 测的是脚本里那个字符串，不是生产配置（_falsify_v1174 的 C 就是这么抓出来的）。
    # 也不许按 `'mean' in 模式` 找 —— `meaning` 里也有 mean（这正是第一版的第二个错）。
    def_pats = [p for t, kw, p in helper._question_patterns
                if t == 'definition' and _re_meta(kw)]
    ok(len(def_pats) == 1,
       '§11.6 definition 里**正好 1 条**正则结构（%d 条；含糊词就是裸词，会被 §11.2 拦）'
       % len(def_pats))
    pat = def_pats[0] if len(def_pats) == 1 else re.compile(r'(?!)')
    m = pat.search('what does take mean')
    ok(m is not None and m.end() - m.start() == 14,
       '§11.7 实际配置在短问句上的跨度 = %s（14 = "does take mean"，必须够长才压得住 `意思`）'
       % (None if m is None else m.end() - m.start()))
    ok(pat.search('what does the word take mean in this sentence') is None,
       '§11.8 实际配置对「还有后半句」的提问**不命中**（否则 wsd 永远输）')


# ══════════════════════════════════════════════════════════════ §12 剩下三个洞
def s12_holes_fixed(helper):
    sec('§12 V11.75：剩下三个洞已修，且**没有**用裸词去修')

    holes = [
        ('这个词来自哪里', 'etymology', 'H1 表里只有 来源/由来/词源，没有 来自'),
        ('what does take mean 在这个上下文里', 'wsd', 'H2 中英混写：mean 与中文上下文词各说各话'),
        ('what does take mean in this context', 'wsd', 'H3 英文只有 in this sentence'),
    ]
    for q, expect, why in holes:
        got = helper.detect_question_type(q)
        ok(got == expect, '§12.1 [%s] %r → %s（期望 %s）' % (why, q[:34], got, expect))

    family = [
        ('take 来自哪里', 'etymology'),
        ('这个词借自哪里', 'etymology'),
        ('这个词怎么来的', 'etymology'),
        ('这个词起源于哪里', 'etymology'),
        ('这个词借用自什么语言', 'etymology'),
        ('what language does take come from', 'etymology'),
        ('this word comes from where', 'etymology'),   # comes ≠ come，这就是「子串」那个坑
        ('what does the word take mean in this context', 'wsd'),
        ('what does take mean 在这句话里', 'wsd'),
    ]
    bad = [(q, helper.detect_question_type(q), e) for q, e in family
           if helper.detect_question_type(q) != e]
    ok(not bad, '§12.2 同族措辞 %d 条全对 %s' % (len(family), bad or ''))

    # 反向约束（本节的要点）：**不许退回裸词**。
    flat = [kw for kws in helper.question_types.values() for kw in kws]
    for kw in ['来自', '借自', '在这个上下文里', 'in this context', '上下文']:
        ok(kw not in flat,
           '§12.3 表里**没有**裸 %r（裸词靠跨度会抢走别的问题类型）' % kw)

    # `来自` 必须带 `(?!的)`：`X 的…` 里 X 是被查的那个词，不是意图。
    # 判据从**编译表**里取实际在用的那条（V11.74 的教训：抄字面量就是测脚本）。
    et_meta = [(kw, p) for t, kw, p in helper._question_patterns
               if t == 'etymology' and _re_meta(kw)]
    ok(len(et_meta) == 4,
       '§12.4 etymology 里正好 4 条结构（来自 / 借自 / comes? from / V11.87 那条主语约束），当前 %d 条' % len(et_meta))
    lai = [(kw, p) for kw, p in et_meta if '来自' in kw]
    ok(len(lai) == 1, '§12.5 其中「来自」那条唯一（%d 条）' % len(lai))
    if len(lai) == 1:
        kw_lai, pat_lai = lai[0]
        ok(pat_lai.search('这个词来自哪里') is not None,
           '§12.6 实际配置命中 `这个词来自哪里`')
        ok(pat_lai.search('来自 的意思是什么') is None,
           '§12.7 实际配置**不命中** `来自 的意思是什么`（话题在前，不是意图）')
        ok(pat_lai.pattern == kw_lai,
           '§12.8 取到的就是表里那条（不是脚本里另一个字符串）')

    # 「mean 与上下文词绑定」的收益：没有 mean 的提问完全不受影响
    ok(helper.detect_question_type('用 take 在这个上下文里造个句子') == 'example',
       '§12.9 `用 take 在这个上下文里造个句子` 仍是 example'
       '（裸加 `在这个上下文里` 会把它抢成 wsd → 这就是绑定的理由）→ %s'
       % helper.detect_question_type('用 take 在这个上下文里造个句子'))
    ok(helper.detect_question_type('这个例句来自哪里') == 'example',
       '§12.10 `这个例句来自哪里` 仍是 example（例句 与 来自 跨度持平，按表内先后）→ %s'
       % helper.detect_question_type('这个例句来自哪里'))
    ok(helper.detect_question_type('how do i use take in this context') != 'wsd',
       '§12.11 没有 `mean` 的 `... in this context` 不被 wsd 抢（现状 %s）'
       % helper.detect_question_type('how do i use take in this context'))



# ══════════════════════════════════════════════════════════════ §13 最后三个洞
def s13_holes_fixed(helper):
    sec('§13 V11.87：最后三个洞已修，仍然**没有**一条裸词')

    holes = [
        ('take 是从哪来的', 'etymology', 'H1 只认 `怎么来的`，不认 `从…来的`'),
        ('这个词在上下文里指什么', 'wsd', 'H2 `在上下文里` 没进表（`在这个上下文里` 认）'),
        ('what does take mean here', 'wsd', 'H3 英文的 `here` 当上下文标记没进表'),
    ]
    for q, expect, why in holes:
        got = helper.detect_question_type(q)
        ok(got == expect, '§13.1 [%s] %r → %s（期望 %s）' % (why, q[:30], got, expect))

    family = [
        ('这个词是从哪儿来的', 'etymology'),
        ('这个说法从哪来的', 'etymology'),
        ('take 是从哪里来的', 'etymology'),
        ('这个词从何而来', 'etymology'),                       # `(?:而)?` 收的就是这个
        ('what does take mean here in this sentence', 'wsd'),
        ('so what does take mean here', 'wsd'),
    ]
    bad = [(q, helper.detect_question_type(q), e) for q, e in family
           if helper.detect_question_type(q) != e]
    ok(not bad, '§13.2 同族措辞 %d 条全对 %s' % (len(family), bad or ''))

    # 反向约束（本节要点）：三条都必须是**结构**，不许是裸词。
    # 裸 `here` 与 V11.74 的裸 `mean` 是同一类错误：`here` 本身可能就是被查的词。
    flat = [kw for kws in helper.question_types.values() for kw in kws]
    for kw in ['here', '在上下文里', '从哪来的', '哪来的']:
        ok(kw not in flat, '§13.3 表里**没有**裸 %r' % kw)

    # 从**编译表**里取实际在用的那条（V11.74 的教训：抄字面量就是测脚本）
    def hits(q_type, probe):
        return [(kw, p) for t, kw, p in helper._question_patterns
                if t == q_type and p.search(probe)]

    et_hit = hits('etymology', 'take 是从哪来的')
    ok(len(et_hit) == 1,
       '§13.4 etymology 里只有**一条**命中 `take 是从哪来的`（%d 条）' % len(et_hit))
    if len(et_hit) == 1:
        kw_et, pat_et = et_hit[0]
        ok(_re_meta(kw_et), '§13.5 它是结构不是裸词（%r）' % kw_et)

    # 这一版最关键的一条取舍：加了主语约束之后，**例句的来历不再被当成词源**
    ok(helper.detect_question_type('这个例句是从哪来的') == 'example',
       '§13.6 `这个例句是从哪来的` 仍是 example'
       '（不带主语约束的版本会判成 etymology —— 量出来的唯一一条洞外翻面）→ %s'
       % helper.detect_question_type('这个例句是从哪来的'))
    ok(helper.detect_question_type('这个例句来自哪里') == 'example',
       '§13.7 `这个例句来自哪里` 仍是 example（V11.75 起就如此）→ %s'
       % helper.detect_question_type('这个例句来自哪里'))

    # wsd 两条：把上下文标记绑在「指/表示/是」与 `mean` 上，所以下面两条不受影响
    ok(helper.detect_question_type('用 take 在上下文里造个句子') == 'example',
       '§13.8 `用 take 在上下文里造个句子` 仍是 example'
       '（裸加 `在上下文里` 会抢成 wsd）→ %s'
       % helper.detect_question_type('用 take 在上下文里造个句子'))
    for q, expect in [('here 的意思是什么', 'definition'),
                      ('here 的同义词有哪些', 'synonym'),
                      ('what does here mean', 'definition')]:
        got = helper.detect_question_type(q)
        ok(got == expect,
           '§13.9 查 `here` 这个词本身 %r → %s（期望 %s；裸 `here` 会抢成 wsd）'
           % (q[:24], got, expect))

    # 量测脚本与配置不许漂移：定选那一组必须真的进了表
    sys.path.insert(0, os.path.join(ROOT, 'tests'))
    import measure_question_type_gaps3 as m3
    chosen = [kw for kws in m3.CHOICE.values() for kw in kws]
    miss = [kw for kw in chosen if kw not in flat]
    ok(not miss, '§13.10 量测定选 %d 条全部在表里 %s' % (len(chosen), miss or ''))
    applied = [kw for kws in m3.APPLIED.values() for kw in kws]
    ok(sorted(applied) == sorted(chosen),
       '§13.11 量测脚本的 APPLIED 与 CHOICE 一致（基线可重建）')



# ══════════════════════════════════════════════════════════════ §8 兜底
def s8_default(helper):
    sec('§8 无命中必须落到 general，不许抛错')
    for q in ['', '   ', 'hello world', '12345', 'asdfghjkl']:
        try:
            got = helper.detect_question_type(q)
            bad = got != 'general'
        except Exception as e:
            got = 'EXC:%s' % type(e).__name__
            bad = True
        ok(not bad, '§8.1 %r → %s' % (q, got))


# ══════════════════════════════════════════════════════════════ §9 性能
def s9_perf(helper):
    sec('§9 性能：95 条正则 × 每次提问，不能成为瓶颈')
    qs = ['take 这个词的词源故事是什么', 'what is the difference between prefix and suffix',
          '帮我分析一下这个词的构词法', 'take 在这个上下文里什么意思'] * 25
    t0 = time.time()
    for q in qs:
        helper.detect_question_type(q)
    elapsed = (time.time() - t0) / len(qs) * 1000
    ok(elapsed < 5.0, '§9.1 单次检测平均 **%.3f ms**（上界 5 ms，共 %d 次）' % (elapsed, len(qs)))


# ══════════════════════════════════════════════════════════════ §10 文档订正
def s10_docs():
    sec('§10 顺手订正的过时自述')
    p = os.path.join(ROOT, 'tests', 'measure_ai_context.py')
    t = open(p, encoding='utf-8').read()
    ok('三条写成了正则' not in t,
       '§10.1 `measure_ai_context.py` 不再写「三条」（它自己列了 4 条）')
    ok('4 条写成了正则' in t,
       '§10.2 改成了「4 条写成了正则」')
    ok('当前不影响四个内置按钮' not in t.replace('只对四个内置按钮成立', ''),
       '§10.3 不再笼统说「当前不影响」—— 范围要说清（内置按钮 / 自由提问）')


def main():
    print('=' * 74)
    print('V11.61 守卫（V11.87 扩到 13 节）：detect_question_type （正则 + 匹配跨度最长者胜）')
    print('=' * 74)
    helper = new_helper()
    s1_source_shape()
    s2_patterns(helper)
    s3_fallback()
    s4_table(helper)
    s5_both_directions(helper)
    s6_recompute(helper)
    s7_known_gaps(helper)
    s8_default(helper)
    s9_perf(helper)
    s10_docs()
    s11_holes_fixed(helper)
    s12_holes_fixed(helper)
    s13_holes_fixed(helper)

    print('\n' + '=' * 74)
    if FAIL:
        print('FAIL  %d 项失败 / 共 %d 项' % (len(FAIL), len(PASS) + len(FAIL)))
        for m in FAIL:
            print('   ✗ %s' % m)
        sys.exit(1)
    print('PASS  %d 项全部通过' % len(PASS))


if __name__ == '__main__':
    # 交出去：裸 `main()` 会把 main 里任何 `return N` 一起丢掉（V11.132）
    sys.exit(main())
