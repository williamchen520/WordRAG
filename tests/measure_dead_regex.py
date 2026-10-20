#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""measure_dead_regex.py —— 仓库里现在还有没有「死正则」（只读审计，不建库、不改码）

背景：`docs/HANDOFF.md` 的「已知未修」清单里长期挂着一条
「`detect_question_type` 4 条死正则」。那条**已于 V11.61 修完**（`check_question_type.py`
59 项全绿），但清单没跟着改，于是它一路被复制到后来的交接里，看着像还没做。

所以本脚本要回答的不是「V11.61 修没修」，而是**「今天还有没有」** —— 换个时点重问一次，
而不是读文档里的旧结论（铁律 60：数字以量测为准）。

四节：

  §1 **清点**：AST 扫生产代码（`web_service/`），把每一处「正则真的被用上」的地方数出来。
     只认两种形状：`re.compile(<常量>)`、以及 `re.search/match/fullmatch/findall/
     finditer/sub/subn/split(<常量>, ...)`。**不数字符串里长得像正则的东西**。

  §2 **可证明的死**（不是「可疑」，是「一定命中不了」）：
       a. 编译就失败 —— 每次调用都会走 fallback 或被 500；
       b. 空字符类 `[^\\s\\S]` / `[^\\w\\W]` / `[^\\d\\D]` —— 全集取补 = 空集；
       c. `\\A` / `\\Z` 出现在不合法的位置（`\\A` 之后回到开头、`\\Z` 之后还要吃字符）；
       d. 非 raw 字符串里的 `\\\\` 双写（`'\\\\.'` 到了 re 手里是 `\.`，与作者的 `.` 意图不同）。

  §3 **关键词表里「从不胜出」的条目**：`question_types` 是决策表，判据是
     「匹配跨度最长者胜、同跨度按表内先后」。对语料逐条跑：
       - **独立复算**胜者（不调用 `detect_question_type`，铁律 25），再与它比对 —— 不一致就是 bug；
       - 统计每个关键词作为胜者出现的次数，**0 次的列出来**。
     注意：0 次 ≠ 死。它只说明「这批语料没让它赢过」，删它是行为变更、不是清理。
     本脚本**只报不删**，并且把「同类型内被更短关键词包含」的关系一并列出 —— 那是
     同类型冗余的唯一来源（同类型下长短只影响跨类型比跨度，不影响本类型当选）。

  §4 **检测器自检**：往 §2 塞 3 条**真死**、2 条**活**的正则，5 条必须全判对。
     否则「0 条死正则」这个结论毫无意义（假绿）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_dead_regex.py
"""
from __future__ import annotations

import ast
import collections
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

SCAN_DIR = os.path.join(ROOT, 'web_service')
RE_FUNCS = {'compile', 'search', 'match', 'fullmatch', 'findall', 'finditer',
            'sub', 'subn', 'split'}


def sec(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


_FAILS = []


def ok(cond, msg):
    print(('  PASS  ' if cond else '  FAIL  ') + msg)
    if not cond:
        _FAILS.append(msg)                            # ⚠️ 只打印不改退出码 = 假绿（本脚本第一版就这么错的）
    return bool(cond)


# ══════════════════════════════════════════════════════════════ §1 清点
def s1_inventory():
    sec('§1 清点：生产代码里真正在用正则的地方（AST，不靠 grep 猜）')

    sites = []                                        # (文件, 行, 模式, 调用名)
    unresolved = []                                   # 首参不是字面量、也不是可解析的模块级常量
    files = 0
    for dirpath, _dirnames, filenames in os.walk(SCAN_DIR):
        for fn in sorted(filenames):
            if not fn.endswith('.py'):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, ROOT).replace('\\', '/')
            try:
                src = open(path, encoding='utf-8').read()
                tree = ast.parse(src, filename=path)
            except SyntaxError as e:
                ok(False, '§1.0 %s 语法解析失败：%s' % (rel, e))
                continue
            files += 1

            # 模块级 `NAME = '字面量'`：把「正则写成常量再用」的那些也解析出来
            consts = {}
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                        and isinstance(node.targets[0], ast.Name) \
                        and isinstance(node.value, ast.Constant) \
                        and isinstance(node.value.value, str):
                    consts[node.targets[0].id] = node.value.value

            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                f = node.func
                if not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                        and f.value.id == 're' and f.attr in RE_FUNCS):
                    continue
                if not node.args:
                    unresolved.append((rel, node.lineno, f.attr, '<无参>'))
                    continue
                a0 = node.args[0]
                if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                    sites.append((rel, node.lineno, a0.value, f.attr))
                elif isinstance(a0, ast.Name) and a0.id in consts:
                    sites.append((rel, node.lineno, consts[a0.id], f.attr))
                else:
                    unresolved.append((rel, node.lineno, f.attr, '变量/拼接'))

    print('  扫了 %d 个 .py；**可解析**的正则使用点 **%d** 处；去重后 **%d** 个不同模式'
          % (files, len(sites), len({s[2] for s in sites})))
    print('  另有 **%d** 处首参不是字面量/模块级常量（变量、拼接、f-string），'
          '本脚本不展开' % len(unresolved))
    ok(len(sites) > 0, '§1.1 清点非空（%d 处）—— 0 处说明扫描本身坏了' % len(sites))

    by_call = collections.Counter(s[3] for s in sites)
    print('  按调用：' + ' / '.join('%s %d' % (k, v) for k, v in by_call.most_common()))
    if unresolved:
        print('  未展开的按调用：' + ' / '.join(
            '%s %d' % (k, v) for k, v in collections.Counter(u[2] for u in unresolved).most_common()))
    top = collections.Counter(s[2] for s in sites).most_common(5)
    print('  用得最多：')
    for pat, n in top:
        print('    %2d×  %r' % (n, pat[:70]))
    return sites


# ══════════════════════════════════════════════════════════════ §2 可证明的死
EMPTY_CLASSES = ('[^\\s\\S]', '[^\\S\\s]', '[^\\w\\W]', '[^\\W\\w]',
                 '[^\\d\\D]', '[^\\D\\d]',
                 '[^\\x00-\\U0010ffff]', '[^\\x00-\\U0010FFFF]')


def dead_reason(pat):
    """返回「一定能证明这条正则命中不了任何串」的理由；证明不了就返回 None。

    **只放可证明的**：编译失败 / 空字符类 / `\\A`\\Z` 位置非法 / 非 raw 的 `\\\\` 双写。
    绝不放「在语料里没命中」—— 那叫覆盖率低，不叫死。
    """
    try:
        re.compile(pat)
    except re.error as e:
        return '编译失败：%s' % e

    for cls in EMPTY_CLASSES:
        if cls in pat:
            return '空字符类 %s（全集取补 = 空集）' % cls

    # \A 只可能在位置 0（否则要先回到开头再往前走，永不成立）；
    # \Z / \z 之后不许再有必吃字符的分支（这里只抓最直白的一种：\Z 后面还有字面量）
    i = pat.find('\\A')
    if i > 0:
        return '`\\A` 出现在位置 %d（只允许在开头）' % i
    j = pat.rfind('\\Z')
    if j >= 0 and j + 2 < len(pat):
        tail = pat[j + 2:]
        if re.search(r'[^)?*|]', tail):
            return '`\\Z` 之后还有必吃内容 %r' % tail
    return None


def nonraw_double_escape(pat_source):
    """非 raw 字符串里的 `\\\\.` 之类：作者大概想写正则的 `\\.`，实际到了 re 手里只剩 `.`。"""
    return '\\\\' in pat_source and not pat_source.startswith('r')


def s2_provable_dead(sites):
    sec('§2 可证明的死正则（编译失败 / 空字符类 / 位置非法的 \\A \\Z）')

    seen = {}
    for rel, line, pat, call in sites:
        seen.setdefault(pat, []).append('%s:%d(%s)' % (rel, line, call))

    dead = []
    for pat, where in seen.items():
        why = dead_reason(pat)
        if why:
            dead.append((pat, why, where))

    ok(not dead, '§2.1 没有可证明命中不了的正则（%d 个模式里 %d 条）'
       % (len(seen), len(dead)))
    for pat, why, where in dead:
        print('    ✗ %r  → %s' % (pat, why))
        print('      用在 ' + ', '.join(where[:4]))

    # 非 raw 的 `\\` 双写：只报出用点，让人看
    ds = [(p, w) for p, w in seen.items() if nonraw_double_escape(p)]
    print('  §2.2 非 raw 字符串里含 `\\\\` 的模式：%d 条%s'
          % (len(ds), '' if not ds else '（需人眼确认是不是写错了）'))
    for p, w in ds[:6]:
        print('    ? %r  @ %s' % (p[:60], w[0]))
    return dead


# ══════════════════════════════════════════════════════════════ §3 关键词表
# 语料 = 前端 4 个快捷建议（app.js 的 aiSuggestions）+ 守卫里的红/绿样本
#        + 中文自由提问 + 英文自由提问（两种语言都要有，否则「0 次胜出」只是语料偏向的产物）
CORPUS = [
    # ── 前端 4 个按钮（app.js 的 aiSuggestions，逐字） ──
    '这个单词的词源故事是什么？',
    '帮我分析这个单词的构词法',
    '推荐几种记忆这个单词的方法',
    '用这个单词造几个例句',
    # ── check_question_type.py §5.1 八条「该红的」 ──
    'what is the history of this word',
    'the history of the word take',
    'what does take mean in this sentence',
    '这几个不同含义怎么分辨',
    'take 在这个上下文里什么意思',
    'take 在上下文中是什么意思',
    '给我几个 take 的句子',
    '用 take 造几个句子',
    # ── 中文自由提问 ──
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
    # ── 英文自由提问（每个类型至少一条） ──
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


def s3_keyword_table():
    sec('§3 关键词表：哪些条目在这批语料里「从不胜出」（0 次 ≠ 死，只报不删）')

    from ai_helper import AIHelper
    helper = AIHelper(db_path=None)
    flat = [(t, kw, pat) for t, kw, pat in helper._question_patterns]
    print('  关键词 %d 条 / 类型 %d 个 / 语料 %d 条'
          % (len(flat), len(helper.question_types), len(CORPUS)))

    def recompute(q):
        """独立复算：跨度最长者胜；同跨度按表内先后（铁律 25，不调被测函数）。"""
        ql = q.lower()
        best = None
        for order, (t, _kw, pat) in enumerate(flat):
            m = pat.search(ql)
            if not m:
                continue
            span = m.end() - m.start()
            cand = (span, -order, t)
            if best is None or cand[:2] > best[:2]:
                best = cand
        return 'general' if best is None else best[2]

    win = collections.Counter()
    disagree = []
    for q in CORPUS:
        got = helper.detect_question_type(q)
        mine = recompute(q)
        if got != mine:
            disagree.append((q, got, mine))
        ql = q.lower()
        best = None
        for order, (t, kw, pat) in enumerate(flat):
            m = pat.search(ql)
            if not m:
                continue
            span = m.end() - m.start()
            cand = (span, -order, t, kw)
            if best is None or cand[:2] > best[:2]:
                best = cand
        if best:
            win[best[3]] += 1

    ok(not disagree, '§3.1 独立复算与 detect_question_type 完全一致（%d 条语料，%d 处分歧）'
       % (len(CORPUS), len(disagree)))
    for q, got, mine in disagree[:5]:
        print('    ✗ %r：实现 %s / 复算 %s' % (q[:36], got, mine))

    never = [(t, kw) for t, kw, _p in flat if win[kw] == 0]
    print('\n  §3.2 在这批语料里**从未作为胜者**的条目：%d / %d'
          % (len(never), len(flat)))
    by_type = collections.OrderedDict()
    for t, kw in never:
        by_type.setdefault(t, []).append(kw)
    for t, kws in by_type.items():
        print('    %-16s %s' % (t, ' / '.join(kws)))

    # 同类型内「被另一个更短关键词包含」：同类型下这不改变结果，只是多余的跨度
    def meta(s):
        return bool(re.search(r'[.\\^$*+?{}\[\]|()]', s))

    contained = []
    for t, kws in helper.question_types.items():
        lits = [k for k in kws if not meta(k)]
        for long_kw in lits:
            for short_kw in lits:
                if long_kw != short_kw and short_kw in long_kw:
                    contained.append((t, long_kw, short_kw))
    print('\n  §3.3 同类型内被更短关键词包含（不改变结果，只影响跨类型比跨度）：%d 组'
          % len(contained))
    for t, a, b in contained:
        print('    %-16s %-12r ⊆ %r' % (t, a, b))
    print('  → 这些**不删**：它们唯一的作用是让本类型在跨类型跨度比较里赢下更长的片段，')
    print('    删掉是行为变更（不是清理），要删得先有「跨类型比跨度」的替代方案。')

    # 一个关键词都没命中的提问：**这是覆盖洞，不是死正则**（两条要分开，别混成一件事）
    general = [q for q in CORPUS if recompute(q) == 'general']
    print('\n  §3.4 一个关键词都没命中、落到 general 的提问：%d / %d'
          % (len(general), len(CORPUS)))
    for q in general:
        print('    · %r' % q)
    if general:
        print('  → 覆盖洞（缺关键词），与「正则死了」是两件事；补关键词是行为变更，本脚本不动。')

    # §3.5 正面回答「那 4 条还在不在」：不只看它们能编译、能命中，要看**删掉它判定会不会变**
    print('\n  §3.5 曾经的 4 条死配置（现 3 个模式）：删掉它，判定会不会变？')
    probes = [
        ('给我讲个故事说说构词法', 'etymology_story', '给我.*故事'),
        ('讲一下这个故事里的构词法', 'etymology_story', '讲一下.*故事'),
        ('take 在上下文中是什么意思', 'wsd', '(?:什么意思.*上下文|上下文.*什么意思)'),
        ('take 在这个上下文里什么意思', 'wsd', '(?:什么意思.*上下文|上下文.*什么意思)'),
        ('给我几个 take 的句子', 'example', '句子'),
    ]
    for q, want_type, keep in probes:
        got = recompute(q)
        # 把这一条从表里摘掉，再复算一次
        saved = list(flat)
        try:
            flat[:] = [x for x in saved if x[1] != keep]
            without = recompute(q)
        finally:
            flat[:] = saved
        load_bearing = (without != got)
        detail = ('摘掉 %r 后变成 %s' % (keep, without)) if load_bearing else \
                 ('摘掉 %r 后仍是 %s —— 它在这条语料上是可省的' % (keep, without))
        ok(got == want_type and load_bearing,
           '§3.5 %-24r → %-16s（%s）' % (q, got, detail))
    return never, contained


# ══════════════════════════════════════════════════════════════ §4 检测器自检
def s4_selftest():
    sec('§4 检测器自检：3 条真死必须抓住，1 条活的必须不误报')

    cases = [
        (r'[^\s\S]', True, '空字符类（全集取补）'),
        (r'foo\Abar', True, '\\A 不在开头'),
        (r'ab(', True, '编译失败'),
        (r'词源故事', False, '活的正则（字面量）'),
        (r'(?:什么意思.*上下文|上下文.*什么意思)', False, '活的正则（双向交替）'),
    ]
    bad = []
    for pat, should_die, why in cases:
        got = dead_reason(pat) is not None
        if got != should_die:
            bad.append((pat, why, should_die, got))
    ok(not bad, '§4.1 %d 条探针全部判对（真死 %d / 活 %d）'
       % (len(cases), sum(1 for c in cases if c[1]), sum(1 for c in cases if not c[1])))
    for pat, why, want, got in bad:
        print('    ✗ %r（%s）期望死=%s 实际死=%s' % (pat, why, want, got))


def main():
    sites = s1_inventory()
    s2_provable_dead(sites)
    s3_keyword_table()
    s4_selftest()
    print('\n' + '=' * 74)
    if _FAILS:
        print('FAIL  %d 项不通过：' % len(_FAILS))
        for m in _FAILS:
            print('  - ' + m)
        return 1
    print('PASS  全部通过　｜　结论：可证明命中不了的正则见 §2.1；'
          '关键词表里从不胜出的条目见 §3.2（只报不删）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
