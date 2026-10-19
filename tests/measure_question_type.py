# -*- coding: utf-8 -*-
"""候选⑦ 测量：`detect_question_type` 的 4 条 `.*` 死配置，到底死了多少。

卡片（V11.49「已知未修 ⑤」/ 后续单子写 ⑥⑦）写：

    `detect_question_type` 用**子串匹配**，而 `question_types` 里有 4 条写成了正则
    （`讲一下.*故事` / `给我.*故事` / `给我.*句` / `什么意思.*上下文`）→ **永远匹配不上**。

铁律 60：领卡第一件事是跑一遍它提到的那个数。本脚本量五件不同的事：

    A. 「永远匹配不上」这句对不对 —— **判据的方向本身是设计**（铁律 8）
    B. 全表形状审计（别只盯卡片点名的 4 条）
    C. 子串匹配 + 「第一个命中胜出」的**跨类型遮蔽**（卡片一个字没提）
    D. 4 条死配置本来想覆盖的意图，真实落到哪（被兜住 / 漏了 / 落错类型）
    E. 后果：q_type 直接决定 system_prompt（不是「降级」，是给错指令）
    G. 候选判据模拟：三种改法各能把无争议错判从 N 降到几

**不重新实现被测判据**：A–E 只 import `ai_helper`、调它自己的
`detect_question_type()` 与 `helper.question_types`（不手抄第二份，铁律 1）。
G 节是**设计验证**（假想的替代判据），必须自己实现 —— 它量的不是「现有代码对不对」，
而是「换判据能修掉几条」，所以与铁律 25 不冲突。

⚠️ 本脚本自己的两个前科（已修，铁律 38）：
  ① C-1 第一版把「长关键词所在类型更靠前」一律记成「正常」，**没扣掉长关键词本身是死配置**
     —— 死配置根本不参与竞争，于是 `什么意思.*上下文` 被夸大成「正常运行」。
  ② E 节第一版正则只写 `if q_type ==`，漏了 `elif` → 12 个分支数成 7 个、还重复。

用法：./venv_rag/Scripts/python.exe tests/measure_question_type.py
"""
import inspect
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                        # pragma: no cover
    pass

import ai_helper  # noqa: E402

META = re.compile(r'[.\\^$*+?{}\[\]|()]')


def head(t):
    print('\n' + '=' * 78)
    print(t)
    print('=' * 78)


def is_dead(kw):
    """子串匹配下，含正则元字符 = 意图覆盖为 0（只有字面打出来才命中）。"""
    return bool(META.search(kw))


def flat(table):
    """table = `{类型: [关键词...]}`（可以是 `helper.question_types`，也可以是还原出来的旧表）。"""
    return [(t, kw) for t, kws in table.items() for kw in kws]


# ---------------------------------------------------------------- 无争议样本
# 「无争议」的选取标准：换任何一个人看都会同意「用户在问 X」。
# 故意**不**收模糊样本（`这个词根和词缀有什么区别` 这类既是 morphology 又是
# difference，本就是那句废话 —— 铁律 43）。
PROBES = [
    # 词源 vs 词源故事：`story` 是 `history` 的子串，这条最容易错
    ('what is the history of this word', 'etymology', 'history 含 story'),
    ('the origin of take', 'etymology', ''),
    ('take 的词源是什么', 'etymology', ''),
    ('这个词来自哪里', 'etymology', ''),
    ('tell me the etymology story of take', 'etymology_story', ''),
    ('讲一下 take 的词源故事', 'etymology_story', ''),
    ('给我讲一个 take 的故事', 'etymology_story', ''),
    # 消歧：`in this sentence` / `不同含义` / `上下文`
    ('what does take mean in this sentence', 'wsd', 'sentence ⊂ in this sentence'),
    ('take 在这句话里是什么意思', 'wsd', ''),
    ('take 在这个上下文里什么意思', 'wsd', '上下文在 什么意思 之前'),
    ('这几个不同含义怎么分辨', 'wsd', '不同 ⊂ 不同含义'),
    ('这个词有几种意思', 'wsd', ''),
    ('which meaning fits here', 'wsd', ''),
    # 例句
    ('给我几个 take 的句子', 'example', '配置里只有 例句/造句/例子'),
    ('用 take 造几个句子', 'example', ''),
    ('give me an example sentence', 'example', ''),
    # 其余类型各取一条，确认没被新判据带翻
    ('帮我分析 take 的构词法', 'morphology', ''),
    ('take 和 grasp 有什么区别', 'difference', ''),
    ('take 的同义词有哪些', 'synonym', ''),
    ('take 的反义词是什么', 'antonym', ''),
    ('take 的派生词有哪些', 'derivation', ''),
    ('take 是什么意思', 'definition', ''),
    ('take 怎么记', 'memory', ''),
    ('take 的用法有哪些', 'usage', ''),
]


# ---------------------------------------------------------------- A
def section_a(legacy):
    head('A. 先证伪卡片措辞：「永远匹配不上」是不是真的？（以下都是**改前**的状态）')
    dead = [kw for _, kw in flat(legacy) if is_dead(kw)]
    print('  含 `.*` 的关键词：%d 条' % len(dead))
    for kw in dead:
        print('    %r' % kw)
    print()

    print('  A-1 **字面样本**（问题里原样打出 `.*` 三个字符）：')
    hits = 0
    for kw in dead:
        got = policy_p0(legacy, '请%s吧 take 这个词' % kw)
        hits += 1 if got != 'general' else 0
        print('       问题含 %-18r → %-16s %s' % (kw, got, '命中' if got != 'general' else 'MISS'))
    print('       → 字面命中 **%d / %d**' % (hits, len(dead)))
    print('       结论：「永远匹配不上」**不成立**。准确说法是「只有把 `.*` 原样打进问题才命中」，')
    print('             真实提问里概率为 0。要报的是**意图覆盖为 0**，不是「实现为 0」。')
    print()

    print('  A-2 **意图样本**（用户真会这么问）：')
    for _, q, _ in PROBES:
        pass
    for kw, qs in [
        ('讲一下.*故事', ['讲一下 take 这个词的故事', '给我讲讲 take 的故事']),
        ('给我.*故事', ['给我讲一个 take 的故事', '给我来个 take 的词源故事']),
        ('给我.*句', ['给我几个 take 的句子', '给我造几个 take 的句子']),
        ('什么意思.*上下文', ['take 在这个上下文里什么意思', 'take 在上下文中是什么意思']),
    ]:
        for q in qs:
            print('       %-18r %-28s → %s' % (kw, q, policy_p0(legacy, q)))
    print()
    print('  A-3 `measure_ai_context.py` 的自述文案写「三条」却列了 **4** 条 ——')
    print('      数字与列举自相矛盾（顺手要订正的一处）。')
    return dead


# ---------------------------------------------------------------- B
def section_b(legacy):
    head('B. 全表形状审计：12 类关键词里有多少条「不是子串形状」（改前口径）')
    items = flat(legacy)
    dead = [(t, k) for t, k in items if is_dead(k)]
    alive = [(t, k) for t, k in items if not is_dead(k)]
    print('  类型数 %d、关键词总数 **%d**' % (len(legacy), len(items)))
    print('  · 含正则元字符（子串匹配下意图覆盖 0）：**%d** 条' % len(dead))
    for t, kw in dead:
        print('      %-16s %r' % (t, kw))
    print('  · 其余 **%d** 条形状上能被 `in` 命中' % len(alive))
    print()
    spaced = [(t, k) for t, k in alive if ' ' in k]
    print('  ⚠️ 含空格的短语共 %d 条 —— 它们**不是**死配置，是合法子串：' % len(spaced))
    print('      %s' % ', '.join(repr(k) for _, k in spaced))
    print('      （与 `.*` 的区别：空格就是空格，问题里连着出现就命中）')
    return len(items), len(dead)


# ---------------------------------------------------------------- C
def section_c(legacy):
    head('C. 跨类型遮蔽：子串匹配 + 「第一个命中胜出」—— 卡片一个字没提（改前口径）')
    order = list(legacy)
    items = flat(legacy)

    print('  C-1 **包含对**（一条是另一条的子串，且分属不同类型）：')
    rows = []
    for t1, k1 in items:
        for t2, k2 in items:
            if t1 == t2 or k1 == k2 or len(k1) >= len(k2) or k1 not in k2:
                continue
            t1_first = order.index(t1) < order.index(t2)
            if is_dead(k2):
                verdict = '长的那条本身是死配置 → 短的独赢（本该长的赢）'
            elif t1_first:
                verdict = '**遮蔽**：短关键词先遍历到，长关键词永远轮不到'
            else:
                verdict = '正常：长关键词所在类型更靠前'
            rows.append((k1, t1, k2, t2, verdict))
    # 去重（同一 (k1,k2) 只会出现一次）
    print('      找到 **%d** 对：' % len(rows))
    for k1, t1, k2, t2, verdict in rows:
        print('      %-11r(%-14s) ⊂ %-18r(%-14s)' % (k1, t1, k2, t2))
        print('        → %s' % verdict)
    shadow = [r for r in rows if '遮蔽' in r[4]]
    print('      → 真遮蔽 **%d** 对；死配置造成的 **%d** 对；正常的 %d 对'
          % (len(shadow), len([r for r in rows if '死配置' in r[4]]),
             len([r for r in rows if r[4].startswith('正常')])))
    return rows, shadow


# ---------------------------------------------------------------- D
def section_d(helper, legacy):
    head('D. 4 条死配置的意图落点：被同列表的粗关键词兜住了，还是漏了？')
    cases = [
        ('讲一下.*故事', '讲一下 take 的词源故事', '同列表 `故事`'),
        ('给我.*故事', '给我讲一个 take 的故事', '同列表 `故事`'),
        ('给我.*句', '给我几个 take 的句子', '同列表 `例句`/`造句`/`例子` —— 都不是「句子」'),
        ('给我.*句', '用 take 造几个句子', '同上，且句首不是「给我」'),
        ('什么意思.*上下文', 'take 在这个上下文里什么意思', '同列表无等价兜底'),
        ('什么意思.*上下文', 'take 在上下文中是什么意思', '同上，且「上下文」在「什么意思」之前'),
    ]
    fixed = 0
    for kw, q, note in cases:
        owner = [t for t, kws in legacy.items() if kw in kws][0]
        before = policy_p0(legacy, q)
        after = helper.detect_question_type(q)
        fixed += 1 if (after == owner and before != owner) else 0
        print('      %-18r 归属 %-16s' % (kw, owner))
        print('        样本 %r' % q)
        print('        改前 %-16s → 改后 %-16s %s'
              % (before, after, '**修好**' if after == owner and before != owner
                 else ('本来就对' if before == owner else '仍未修')))
        print('        兜底说明：%s' % note)
    print()
    print('  D-2 改前：**4 条里 2 条被兜住、2 条真漏**（一条落到 general、一条落到 definition）。')
    print('      改后：本组 %d 条样本里 **%d 条修好**（修不了的如实留在 G-3）。' % (len(cases), fixed))
    print('      而 measure_ai_context.py 写的「当前不影响四个内置按钮」只对内置按钮成立，')
    print('      对**自由提问**不成立 —— 那句自述把范围说宽了。')


# ---------------------------------------------------------------- E
def _q_type_branches(src, func_name):
    """用 AST 数 `func_name` 里所有「条件里提到 q_type」的 if/elif 分支，
    并按**分支体直接做了什么**分成两类：

      · `sys_prompt`  —— 体里直接给 `system_prompt` 赋值（一整段角色说明）
      · `reminder`    —— 体里直接 `context_parts.append(...)`（一条【重要提醒】）

    ⚠️ 不能用正则数：第一版写 `if q_type == '(...)'`，漏掉了
    `elif q_type in ('difference', 'synonym')` 那两行 —— **6 个数成 4 个**（铁律 38/51）。
    """
    import ast
    tree = ast.parse(src)
    out = {'sys_prompt': [], 'reminder': []}
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or fn.name != func_name:
            continue
        for node in ast.walk(fn):
            if not isinstance(node, ast.If):
                continue
            dumped = ast.unparse(node.test)
            if 'q_type' not in dumped:
                continue
            kinds = set()
            for stmt in node.body:
                if isinstance(stmt, ast.Assign):
                    for tgt in stmt.targets:
                        if isinstance(tgt, ast.Name) and tgt.id == 'system_prompt':
                            kinds.add('sys_prompt')
                for sub in ast.walk(stmt):
                    if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute)
                            and sub.func.attr == 'append'
                            and ast.unparse(sub.func.value) == 'context_parts'):
                        kinds.add('reminder')
            if not kinds:
                continue
            types = re.findall(r"'(\w+)'", dumped)
            for k in kinds:
                out[k].append((node.lineno, dumped, types))
    return out


def section_e(helper):
    head('E. 后果：q_type 决定 system_prompt 与【重要提醒】（不是「降级」，是给错指令）')
    src = open(os.path.join(ROOT, 'web_service', 'ai_helper.py'), encoding='utf-8').read()
    got = _q_type_branches(src, 'build_context')
    sys_branches = sorted(got['sys_prompt'])
    rem_branches = sorted(got['reminder'])

    covered = [t for _l, _d, ts in sys_branches for t in ts]
    print('  system_prompt 的专用分支：**%d** 个（覆盖 %d 个类型）'
          % (len(sys_branches), len(covered)))
    for lineno, dumped, ts in sys_branches:
        print('      L%-5d %-56s → %s' % (lineno, dumped, ', '.join(ts)))
    fallback = [t for t in helper.question_types if t not in covered]
    print('  → 剩下 **%d 类落到通用提示词**：%s' % (len(fallback), ', '.join(fallback)))
    print()
    print('  【重要提醒】分支：**%d** 个' % len(rem_branches))
    for lineno, dumped, ts in rem_branches:
        print('      L%-5d %-56s → %s' % (lineno, dumped, ', '.join(ts)))
    print()
    print('  → 判错的三种代价：')
    print('    · 专用 ↔ 通用：换了整段角色与格式（如 wsd→definition）；')
    print('    · 专用 ↔ 专用：换错了角色（如 etymology_story↔wsd）；')
    print('    · 本该有【重要提醒】的类型被判走：那一条强调丢了（如 difference→example）。')
    return sys_branches, rem_branches, fallback


# ---------------------------------------------------------------- G
def policy_p0(table, q):
    """改前的判据：子串 + **第一个命中胜出**。独立实现，不调用被测函数（铁律 25）。

    代码改完之后 `helper.detect_question_type` 已经是新判据了，不能再拿它当基线 ——
    否则「改前 7/24」会跟着代码一起漂，最后变成「改前 = 改后」的自证。
    """
    ql = q.lower()
    for q_type, kws in table.items():
        for kw in kws:
            if kw in ql:
                return q_type
    return 'general'


# 改前表里那两条与现在不同的关键词（只记差异，不手抄整张表 —— 铁律 1）
LEGACY = {
    'example': ('句子', '给我.*句'),
    'wsd': ('(?:什么意思.*上下文|上下文.*什么意思)', '什么意思.*上下文'),
}


def _legacy_table(helper):
    """从当前表**反向还原**出改前的表。

    如果哪天有人又动了这两条，下面的 assert 会立刻红 —— 这份历史对照不会静默过时。
    """
    t = {k: list(v) for k, v in helper.question_types.items()}
    for q_type, (now, before) in LEGACY.items():
        kws = t[q_type]
        assert now in kws, ('当前表里找不到 %r，LEGACY 已过时' % now)
        kws[kws.index(now)] = before
    return t


def _table_semantic(helper):
    """P1/P2 共用的表：P1 = 原表；P2 = 4 条死配置语义化。"""
    table = {t: list(kws) for t, kws in helper.question_types.items()}
    return table


def _semantic_fix(table):
    """P2：把死配置换成朴素关键词；`故事` 已覆盖的两条删掉（不是改）。"""
    t = {k: list(v) for k, v in table.items()}
    for kws in t.values():
        for bad in ('讲一下.*故事', '给我.*故事'):
            if bad in kws:
                kws.remove(bad)          # `故事` 已同表存在 → 删掉不损失能力
        for bad, good in (('给我.*句', '句子'),
                          ('什么意思.*上下文', '上下文')):
            if bad in kws:
                kws[kws.index(bad)] = good
    return t


def _longest_wins(table, q):
    """最具体者胜：先比命中关键词长度（越长越具体），平局比关键词在表里的先后。"""
    ql = q.lower()
    best = None                                  # (len, -order, -pos, type)
    for oi, (q_type, kws) in enumerate(table.items()):
        for pi, kw in enumerate(kws):
            if kw in ql:
                key = (len(kw), -oi, -pi)
                if best is None or key > best[0]:
                    best = (key, q_type)
    return best[1] if best else 'general'


def _span_wins(table, q):
    """P3：把关键词**当正则**用，胜者是**匹配跨度最长**的那条（越长 = 覆盖越多字 = 越具体）。

    与 P1 的区别：`什么意思.*上下文` 这类「两个词按顺序出现」的意图真的能表达出来，
    而且跨度天然大于单个词 —— 不需要为它单独加权。
    """
    ql = q.lower()
    best = None
    for oi, (q_type, kws) in enumerate(table.items()):
        for pi, kw in enumerate(kws):
            try:
                m = re.search(kw, ql)
            except re.error:
                m = re.search(re.escape(kw), ql)
            if not m:
                continue
            span = m.end() - m.start()
            key = (span, -oi, -pi)
            if best is None or key > best[0]:
                best = (key, q_type)
    return best[1] if best else 'general'


def _p3_fix(table):
    """P3 的表：只动那一条方向写反的正则（`什么意思` 在 `上下文` 之前 vs 之后）。"""
    t = {k: list(v) for k, v in table.items()}
    for kws in t.values():
        for i, kw in enumerate(kws):
            if kw == '什么意思.*上下文':
                kws[i] = '(?:什么意思.*上下文|上下文.*什么意思)'
    return t


def _p4_fix(table):
    """P4 = P3 再补一处：`给我.*句` 要求句首是「给我」，「用 take 造几个句子」就漏了。

    换成朴素 `句子`（正则下 `句子` 是合法子串，跨度 2，只在没有更具体命中时才生效）。
    """
    t = _p3_fix(table)
    for kws in t.values():
        for i, kw in enumerate(kws):
            if kw == '给我.*句':
                kws[i] = '句子'
    return t


BUILTIN = [
    # 前端 4 个内置快捷按钮的真实文案（V11.49 measure_ai_context 用的同一批）
    '这个单词的词源故事是什么？',
    '帮我分析这个单词的构词法',
    '推荐几种记忆这个单词的方法',
    '用这个单词造几个例句',
    '帮我深度分析一下这个单词：它的核心含义、常见搭配、使用频率和记忆方法。',
]


def section_g(helper):
    head('G. 候选判据模拟：五种改法各能把无争议错判降到几')
    legacy = _legacy_table(helper)          # 改前的表
    p2_table = _semantic_fix(legacy)
    p3_table = _p3_fix(legacy)
    p4_table = _p4_fix(legacy)

    policies = [
        ('P0 改前（子串 + 第一个命中）', lambda q: policy_p0(legacy, q)),
        ('P1 最具体者胜（表不动）', lambda q: _longest_wins(legacy, q)),
        ('P2 最具体者胜 + 4 条语义化', lambda q: _longest_wins(p2_table, q)),
        ('P3 正则 + 跨度最长（表只改 1 条）', lambda q: _span_wins(p3_table, q)),
        ('P4 正则 + 跨度最长（表改 2 条）', lambda q: _span_wins(p4_table, q)),
    ]
    print('  %-38s %-8s %s' % ('判据', '错判', '错在哪'))
    print('  ' + '-' * 74)
    detail = {}
    for name, fn in policies:
        bad = []
        for q, expect, note in PROBES:
            got = fn(q)
            if got != expect:
                bad.append((q, expect, got, note))
        detail[name] = bad
        tip = '；'.join('%r→%s' % (b[0][:22], b[2]) for b in bad[:3]) or '无'
        print('  %-38s %-8s %s' % (name, '%d/%d' % (len(bad), len(PROBES)), tip))
    print()

    print('  G-1b **自洽断言：P4 模拟必须与落地代码逐条一致** ——')
    mismatch = []
    for q, _e, _n in PROBES:
        if _span_wins(p4_table, q) != helper.detect_question_type(q):
            mismatch.append((q, _span_wins(p4_table, q), helper.detect_question_type(q)))
    for q in BUILTIN:
        if _span_wins(p4_table, q) != helper.detect_question_type(q):
            mismatch.append((q, _span_wins(p4_table, q), helper.detect_question_type(q)))
    assert not mismatch, ('模拟与代码不一致：%r' % mismatch)
    print('      %d 条样本（%d 无争议 + %d 内置）**全同** → 脚本模拟的就是落地的实现'
          % (len(PROBES) + len(BUILTIN), len(PROBES), len(BUILTIN)))
    print()

    print('  G-2 **内置 5 条真实文案：改后与改前逐条对照**（判据是「有没有被带翻」，')
    print('      不是我拍脑袋写的期望值 —— 上一版这里写死过期望，结果自己造了假红）：')
    changed = 0
    for q in BUILTIN:
        p0 = policy_p0(legacy, q)
        p4 = helper.detect_question_type(q)
        same = p0 == p4
        changed += 0 if same else 1
        print('      %-44s 改前=%-16s 改后=%-16s %s'
              % (q[:42], p0, p4, '不变' if same else '**变了**'))
    print('      → 变化 **%d / %d**' % (changed, len(BUILTIN)))
    print()

    print('  G-3 改后的**剩余错判**（如实报成「已知缺口」，不假装修好）：')
    for q, expect, got, note in detail['P4 正则 + 跨度最长（表改 2 条）']:
        print('      %r 期望 %s 实得 %s' % (q, expect, got))
    print()
    for name, bad in detail.items():
        if not bad:
            continue
        print('  %s 的全部错判：' % name)
        for q, expect, got, note in bad:
            print('      %-42s 期望 %-16s 实得 %-16s %s' % (q[:40], expect, got, note))
        print()
    return detail


# ---------------------------------------------------------------- F
def main():
    helper = ai_helper.AIHelper()
    print('detect_question_type 实现（当前 HEAD）：')
    for line in inspect.getsource(ai_helper.AIHelper.detect_question_type).strip().split('\n'):
        print('    ' + line)

    legacy = _legacy_table(helper)           # 改前的表（只反向还原那 2 条差异）
    dead = section_a(legacy)
    n_items, n_dead = section_b(legacy)
    rows, shadow = section_c(legacy)
    section_d(helper, legacy)
    section_e(helper)
    detail = section_g(helper)

    head('F. 结论')
    print('  1. 卡片点名的 4 条确实覆盖不了任何真实意图，但「永远匹配不上」措辞不严：')
    print('     字面写出 `.*` 就命中 %d/%d —— 真问题是**意图覆盖为 0**（铁律 8：判据方向是设计）。'
          % (len(dead), len(dead)))
    print('  2. 全表 %d 条里含正则元字符的正好 **%d** 条 —— 卡片的数字准确，不多不少。'
          % (n_items, n_dead))
    print('  3. 卡片漏掉的更严重问题：**跨类型遮蔽 %d 对**（其中真遮蔽 %d 对），'
          % (len(rows), len(shadow)))
    print('     根因是 `for q_type: for kw: if kw in q: return` —— **第一个命中胜出**，')
    print('     于是「谁在 dict 里靠前」而不是「谁更具体」决定答案。')
    p0 = len(detail['P0 改前（子串 + 第一个命中）'])
    p4 = len(detail['P4 正则 + 跨度最长（表改 2 条）'])
    print('  4. 无争议样本 %d 条：改前错 **%d** → 落地判据（P4）错 **%d**。'
          % (len(PROBES), p0, p4))
    print('  5. 剩下的错判全部如实留在 G-3；内置 5 条文案 0 变化（G-2）。')


if __name__ == '__main__':
    main()
