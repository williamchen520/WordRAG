#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_dirty_suffix_forms.py —— 量「【词素切分】段里 **真词根 + 脏后缀** 的 form」该怎么办

由来：V11.55 把「form 含空白」分成了三桶（铁律 53），其中第三桶是
**带词缀形态** —— 词根/词缀是真的，脏的是挂在它后面的那截东西：

    *pel- (fold)            括号里是**英文释义**
    -en#etymology 4         `#etymology N` 是 Wiktionary 的**页面锚点**
    -ese en                 结尾的 `en` 是**语言码**
    stem pod-               前缀的 `stem` 是**形态标注**
    -ine/-o: forming diminutives   冒号后面是**英文释义**（V11.56 归一后才显形）

当时记的是 **554 条**。⚠️ 那个数是**当时**的分母（铁律 11：不可复现的数字 = 负债）：
V11.55 自己的释义判据、V11.56 的逗号串归一**都改过筛子**，所以本脚本
**第一件事是重跑分布**，不沿用 554。

本版要回答三个问题：
  Q1 现在还剩多少条、长什么样（A 节 + B 节形状 Counter）？
  Q2 那截「脏后缀」是几种东西、各自多少（B 节分桶）？
  Q3 每一桶该**剥**还是该**剔**，剥完之后会不会造出假词素（C 节候选判据比误伤）？

⚠️ 分母一律是**当前 HEAD 四道过滤后还活着**的真词素（V11.54 剥标记 →
   V11.53 剔占位符 → V11.55 剔释义 → V11.56 逗号串归一）。
⚠️ 判别式一律**直接用被测代码里的函数**，不在本脚本抄第二份（铁律 1）。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_dirty_suffix_forms.py --only a
  ./venv_rag/Scripts/python.exe tests/measure_dirty_suffix_forms.py --only bcd
  ./venv_rag/Scripts/python.exe tests/measure_dirty_suffix_forms.py --only h --baseline-root F:/etymology-rag-baseline
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web_service'))

from console_io import make_console_safe  # noqa: E402

make_console_safe()

import ai_helper  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

MORPHEME_TYPES = ai_helper.MORPHEME_TYPES
_clean = ai_helper.AIHelper._clean_morph_form
_usable = ai_helper.AIHelper._usable_morph_form
_gloss = ai_helper.AIHelper._is_gloss_morph_form
_norm = ai_helper.AIHelper._normalize_morph_variants
_is_morph = ai_helper.AIHelper._is_morpheme_shape
# ⚠️ 拟议判据落地后就**直接用被测代码的那个函数**，不在本脚本抄第二份
#    （铁律 1；也是铁律 9：验证脚本的口径必须与被测代码一致）。
_strip = ai_helper.AIHelper._strip_morph_annotation

SEED = 20261019

# Wiktionary 的锚点形状：`#etymology 4`、`#Etymology_2`、`#english`
# ⚠️ 尾部的 ` \d+` 要一起吃掉，否则 `-en#etymology 4` 会剩一个光秃秃的 `4`
ANCHOR_RE = re.compile(r'#[A-Za-z_][A-Za-z0-9_]*(?:\s+\d+)?', re.UNICODE)


def strip_gloss_span(s):
    """【历史】拟议判据的副本 —— 落地后本脚本改调 `AIHelper._strip_morph_annotation`，
    这个函数**只留着做对照**（量「落地版」与「拟议版」有没有分叉），不再参与测量。

    三刀，每一刀都有**形状上的停手条件**（铁律 49）：

      1. `#anchor`（可带尾部序号）—— 锚点是**粘在**词素上的，直接删掉那一段；
      2. ` X: 释义` —— 只有 `:` **后面紧跟空白**才当作释义分隔符；
         `b-ba-a-y:r*z1-p1` 里那个 `:` 后面是字母，是转写的一部分，不动；
      3. `(...)` —— **只剥「独立成 token」的那一对**：`(` 前面是行首或空白、
         `)` 后面是行尾或空白。⚠️ 这一条是本版的命门：
         `*(s)ker-` 里的 `(s)` 是 **s-mobile 记法**，是词根拼写的一部分，
         剥掉它就把 `*sker-` 削成 `*ker-`（实测 33+ 条这样的）。

    配不成对的括号 → **原样返回**（铁律 49：削不动就原样返回，不许硬截断）。
    """
    if not s:
        return s
    t = ANCHOR_RE.sub('', s)
    # 冒号释义：`:` 后紧跟空白 → 从冒号起整段剁掉
    m = re.search(r':\s', t)
    if m:
        t = t[:m.start()]
    # 独立成 token 的括号对
    out = []
    i = 0
    n = len(t)
    while i < n:
        ch = t[i]
        if ch == '(' and (i == 0 or t[i - 1].isspace()):
            depth = 0
            j = i
            while j < n:
                if t[j] == '(':
                    depth += 1
                elif t[j] == ')':
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if j >= n or depth != 0:
                # 配不成对 → 整条原样返回（不许硬截断）
                return s
            if j + 1 >= n or t[j + 1].isspace():
                i = j + 1
                continue
            # `)` 后面不是空白也不是行尾 → 它是 token 的一部分，不剥
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    t = ''.join(out)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def _survived(form):
    """经过**当前 HEAD 四道过滤**后还活着的书写形式；被剔掉的返回 None。

    V11.54 剥模板标记 → V11.53 剔占位符 → V11.55 剔英文释义 → V11.56 逗号串归一。
    ⚠️ 顺序与 `_render_morpheme_block` 里的循环**逐条对齐**，不抄第二份（铁律 1）。
    """
    if form is None:
        return None
    s = _clean(str(form)).strip()
    if not _usable(s):
        return None
    if _gloss(s):
        return None
    s = _norm(s)
    if s is None:
        return None
    return s


def iter_morph_rows():
    """逐行扫 words 表，产出 (word, source, 存活的 form, type)。"""
    conn = sqlite3.connect(MAIN_DB)
    conn.row_factory = sqlite3.Row
    cur = conn.execute('SELECT word, source, morphemes FROM words')
    for r in cur:
        raw = r['morphemes']
        if not raw:
            continue
        try:
            morphs = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(morphs, list):
            continue
        for m in morphs:
            if isinstance(m, dict) and m.get('type') in MORPHEME_TYPES:
                s = _survived(m.get('form'))
                if s is not None:
                    yield r['word'], r['source'], s, m.get('type')
    conn.close()


# --------------------------------------------------------------------------
# A. 全表形态：现在还剩多少「带空白」的
# --------------------------------------------------------------------------

def section_a():
    print('=' * 74)
    print('A. 全表形态（分母 = 当前 HEAD 四道过滤后活着的真词素）')
    print('=' * 74)
    n = 0
    n_ws = 0
    src = Counter()
    src_ws = Counter()
    words_ws = set()
    samples = []
    for w, s, f, _t in iter_morph_rows():
        n += 1
        if ' ' in f or '\t' in f:
            n_ws += 1
            src_ws[s] += 1
            words_ws.add(w)
            samples.append((w, s, f))
        src[s] += 1
    print(f'  活着的真词素记录        {n:,} 条')
    print(f'  form **含空白**         {n_ws:,} 条（{n_ws * 100.0 / max(n, 1):.2f}%）')
    print(f'  受影响的不同词          {len(words_ws):,} 个')
    print('  来源分布（带空白的）    ', end='')
    print(' / '.join('%s %d' % (k or '?', v) for k, v in src_ws.most_common()))
    print('  来源分布（全部）        ', end='')
    print(' / '.join('%s %d' % (k or '?', v) for k, v in src.most_common()))
    if n_ws == 0:
        print('  ⚠️⚠️ 一条都没有 —— 先怀疑分母算错或过滤接错，别急着下结论')
    print()
    return samples


# --------------------------------------------------------------------------
# B. 分桶：那截「脏后缀」到底是几种东西
# --------------------------------------------------------------------------

def _shape_of(f):
    """按**出现的记号**给一条 form 打形状标记（可多条并存）。"""
    tags = []
    if '(' in f or ')' in f:
        tags.append('paren')
    if ANCHOR_RE.search(f):
        tags.append('anchor')
    if ':' in f:
        tags.append('colon')
    if re.search(r'#\d', f):
        tags.append('hashnum')
    if '/' in f:
        tags.append('slash')          # V11.56 归一出来的异体分隔符
    if '*' in f:
        tags.append('pie')
    return '+'.join(tags) or 'plain'


def section_b(samples=None):
    print('=' * 74)
    print('B. 分桶：脏的那一截是几种东西（按记号，不认任何词）')
    print('=' * 74)
    if samples is None:
        samples = [(w, s, f) for w, s, f, _t in iter_morph_rows() if ' ' in f or '\t' in f]
    shapes = Counter()
    by_shape = {}
    for w, s, f in samples:
        sh = _shape_of(f)
        shapes[sh] += 1
        by_shape.setdefault(sh, []).append((w, f))
    for sh, c in shapes.most_common():
        print(f'  {sh:<32} {c:>5} 条')
        ex = by_shape[sh][:3]
        for w, f in ex:
            print(f'        例：{w} → {f!r}')
    print()
    return samples, by_shape


def section_b2(samples):
    """把「剥掉括号 / 锚点 / 冒号释义之后」剩下的部分量一遍 ——
    这一步决定「剥」是不是安全（铁律 44：在**不该被伤**的那批上量）。"""
    print('=' * 74)
    print('B2. 剥掉脏后缀之后，剩下的还是不是词素形状')
    print('=' * 74)

    def strip_all(s):
        return _strip(s)

    # ⚠️ 误伤判据**不许**写成「词素 token 有没有减少」：
    #    `-en#etymology 4` → `-en` 里 token 本身被清洗了（锚点是粘上去的），
    #    按「token 没少」判会把它误算成被削坏 —— 第一版就是这样跑出 18 条假阳性
    #    （铁律 38：自己的测量脚本会造出假数字，而且看起来很可信）。
    #
    #    真正的风险只有一个：**括号**。所以直接把「剥所有括号」与「只剥独立成 token
    #    的括号」两版结果对撞，差出来的那批就是 naive 判据会削坏的真词根。

    def strip_all_parens(s):
        out, depth = [], 0
        for ch in s:
            if ch == '(':
                depth += 1
                continue
            if ch == ')':
                depth = max(0, depth - 1)
                continue
            if depth == 0:
                out.append(ch)
        return re.sub(r'\s+', ' ', ''.join(out)).strip()

    n_unchanged = 0
    n_changed = 0
    n_empty = 0
    n_no_morph = 0
    n_still_dirty = 0
    diff_naive = []
    changed_examples = []
    for w, _s, f in samples:
        t = strip_all(f)
        naive = strip_all_parens(f)
        if naive != t:
            diff_naive.append((w, f, t, naive))
        if t == f:
            n_unchanged += 1
            continue
        n_changed += 1
        if not t:
            n_empty += 1
            continue
        if not any(_is_morph(tok) for tok in t.split()):
            n_no_morph += 1
        elif not all(_is_morph(tok) for tok in t.split()):
            n_still_dirty += 1
        if len(changed_examples) < 30:
            changed_examples.append((w, f, t))
    print(f'  剥完完全没变               {n_unchanged:,} 条（这一桶不含那三种记号）')
    print(f'  剥完变了                   {n_changed:,} 条')
    print(f'  剥完变空                   {n_empty:,} 条（→ 整条剔，要报数）')
    print(f'  剥完一个词素 token 都不剩   {n_no_morph:,} 条（→ 整条剔，要报数）')
    print(f'  剥完**还混着非词素 token**  {n_still_dirty:,} 条（= `stem …` / `~` 那批，本版不处理，要报数）')
    print()
    # 更精确的一刀：**原串里有没有「内嵌括号」**（`(` 前面不是空白也不是行首）。
    # 有 → naive「剥所有括号」一定会削坏它。这才是误伤面的真数字。
    def has_embedded_paren(s):
        for i, ch in enumerate(s):
            if ch == '(' and i > 0 and not s[i - 1].isspace():
                return True
        return False

    embedded = [(w, f) for w, _s, f in samples if has_embedded_paren(f)]
    print(f'  ⚠️⚠️ 原串里有「**内嵌括号**」的 {len(embedded)} 条')
    print('      —— naive「剥所有括号」会把这批**真词根削坏**（`(s)` = s-mobile、`(kr)` 等）：')
    for w, f in embedded[:20]:
        print(f'    {w:<22} {f!r:<44} naive会削成 {strip_all_parens(f)!r}')
    print()
    print(f'  「剥所有括号」与形状版结果不同的 {len(diff_naive)} 条（含上面这批 + '
          f'naive 根本不剥锚点/冒号的那些）：')
    for w, f, t, nv in diff_naive[:10]:
        print(f'    {w:<22} {f!r:<44} 形状版→{t!r:<22} naive→{nv!r}')
    print()
    print(f'  被改动的 {n_changed} 条里抽 30 条逐条看（人工核对零误伤）：')
    for w, f, t in changed_examples:
        print(f'    {w:<22} {f!r:<44} → {t!r}')
    print()
    return diff_naive


def section_b3(samples):
    """`plain` 那 141 条（**一个记号都没有**）里，非词素 token 到底是什么。

    这一桶是判据的难点：没有括号/锚点/冒号可抓，只能看形态。
    先看 `Counter` 全取值（铁律 47：先全捞一遍再决定写规则还是写清单）。
    """
    print('=' * 74)
    print('B3. `plain` 桶（无任何记号）里的非词素 token 分布')
    print('=' * 74)
    toks = Counter()
    with_morph = 0
    without_morph = 0
    examples = {}
    for w, _s, f in samples:
        if _shape_of(f) != 'plain':
            continue
        parts = [t for t in f.split() if not _is_morph(t)]
        if not parts:
            continue
        if any(_is_morph(t) for t in f.split()):
            with_morph += 1
        else:
            without_morph += 1
        for t in parts:
            toks[t] += 1
            examples.setdefault(t, (w, f))
    print(f'  带至少一个词素 token 的   {with_morph:,} 条  ← 剥掉非词素那截即可')
    print(f'  一个词素 token 都没有的   {without_morph:,} 条  ← 整条都不是词素（多半是语言码）')
    print()
    print(f'  非词素 token 共 {len(toks)} 种，前 40 种：')
    for t, c in toks.most_common(40):
        w, f = examples[t]
        print(f'    {t!r:<18} {c:>4} 次   例：{w} → {f!r}')
    print()
    return toks


# --------------------------------------------------------------------------
# C. 候选判据：比的是「误伤了什么」，不是「命中几个」（铁律 44）
# --------------------------------------------------------------------------

def section_c(samples, lost):
    print('=' * 74)
    print('C. 候选判据（在「不该被伤」的那批上量误伤，不在目标批上数命中）')
    print('=' * 74)
    print('  判据 X：只剥**括号** `(...)`（不动 `#` 锚点、不动冒号）')
    print('  判据 Y：只剥 `#` **锚点**（不动括号）')
    print('  判据 Z：括号 + 锚点都剥（B2 用的那条）')
    print()
    print(f'  Z 的误伤面（剥完削出非词素或变空）  {len(lost):,} 条')
    print('  → 若这批里的「非词素」其实是**该丢的语言码**，那就不算误伤而是附带收益；')
    print('    若出现真词根被削掉，就必须给判据加停手条件（铁律 49：剥不动就原样返回）。')
    print()


# --------------------------------------------------------------------------
# D. 定向样本：按目标行反查词（铁律 54：抽样必须先确认碰得到被测对象）
# --------------------------------------------------------------------------

def section_d(samples, limit=40):
    print('=' * 74)
    print('D. 定向样本（按目标行反查词，不是固定 120 词抽样）')
    print('=' * 74)
    words = []
    seen = set()
    for w, _s, f in samples:
        if w in seen:
            continue
        seen.add(w)
        words.append(w)
    rnd = random.Random(SEED)
    # 两端各 12 + 中段随机，保证既看得见极端也看得见长尾
    pick = words[:12] + words[-12:]
    mid = words[12:-12]
    if mid:
        pick += rnd.sample(mid, min(limit - len(pick), len(mid)))
    print(f'  带空白的词共 {len(words):,} 个，定向样本取 {len(pick)} 个')
    for w in pick[:limit]:
        forms = [f for ww, _s, f in samples if ww == w][:3]
        print(f'    {w:<28} {forms}')
    print()
    return pick


def _load_baseline(root):
    """把上一版的 ai_helper 以**另一个模块名**加载进来（不覆盖当前版本）。"""
    import importlib.util
    p = os.path.join(root, 'web_service', 'ai_helper.py')
    if not os.path.exists(p):
        return None
    spec = importlib.util.spec_from_file_location('ai_helper_baseline', p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['ai_helper_baseline'] = mod
    spec.loader.exec_module(mod)
    return mod


def _render_with(mod, word, mbs, eds):
    """按**参数名**派发，不凭记忆写签名（V11.53 那次就是阈值写错崩的）。"""
    import inspect
    fn = mod.AIHelper._render_morpheme_block
    names = inspect.signature(fn).parameters
    if 'word' in names:
        return fn(word, mbs, eds)
    return fn(mbs, eds)


def section_h(baseline_root, limit=40):
    """H. 真机渲染前后对比（**定向样本**：按目标行反查词）

    ⚠️ 不许用固定 120 词抽样：V11.55 实测那批抽样**一个都没碰到**目标数据，
       `0 → 0` 看着像什么都没改（铁律 54）。这里从全表捞出真受影响的词
       （判据：form 剥注解前后**不一样**）。
    """
    print('=' * 74)
    print('H. 真机渲染前后对比（定向样本：全表捞出真受影响的词）')
    print('=' * 74)

    base_mod = None
    if baseline_root:
        base_mod = _load_baseline(baseline_root)
        if base_mod is None:
            print('  ⚠️ %s 下没有 web_service/ai_helper.py' % baseline_root)
    else:
        print('  ⚠️ 没给 --baseline-root：下面没有可比的「改之前」。')

    hit = []
    for w, _src, s, _t in iter_morph_rows():
        if _strip(s) != s:
            hit.append((w or '').lower())
    words = sorted(set(hit))[:limit]
    print(f'  全表受影响的词 {len(set(hit)):,} 个 → 定向样本取 {len(words)} 个')
    if not words:
        print('  ⚠️⚠️ 空转：一个受影响的词都没捞到，下面的对比全是假的')
        return

    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    qs = ','.join('?' * len(words))
    data = {}
    for w, src, m, ed in conn.execute(
            'SELECT word, source, morphemes, etymology_detail FROM words '
            'WHERE lower(word) IN (%s)' % qs, words):
        try:
            mbs = json.loads(m) if m else []
        except (json.JSONDecodeError, TypeError):
            mbs = []
        try:
            eds = json.loads(ed) if ed else None
        except (json.JSONDecodeError, TypeError):
            eds = None
        d = data.setdefault((w or '').lower(), {'mbs': {}, 'eds': {}})
        if isinstance(mbs, list) and mbs:
            d['mbs'].setdefault(src, []).extend(mbs)
        if isinstance(eds, dict) and eds:
            d['eds'][src] = eds
    conn.close()

    n_changed = n_empty = 0
    chars_before = chars_after = 0
    paren_before = paren_after = 0
    for w in words:
        d = data.get(w)
        if not d:
            continue
        bl = _render_with(base_mod, w, d['mbs'], d['eds']) if base_mod else []
        al = _render_with(ai_helper, w, d['mbs'], d['eds'])
        btxt = '\n'.join(bl)
        atxt = '\n'.join(al)
        chars_before += len(btxt)
        chars_after += len(atxt)
        paren_before += sum(l.count('(') for l in bl if ' 词素：' in l)
        paren_after += sum(l.count('(') for l in al if ' 词素：' in l)
        if btxt != atxt:
            n_changed += 1
        if atxt == '':
            n_empty += 1
        if btxt != atxt and n_changed <= 12:
            print(f'\n  --- {w} ---')
            print('    前：%s' % (btxt.replace('\n', ' | ') or '（空）'))
            print('    后：%s' % (atxt.replace('\n', ' | ') or '（空）'))
    print(f'\n  样本 {len(words)} 词：渲染变了的 {n_changed} 个、改完整段空的 {n_empty} 个')
    print(f'  段落字符 {chars_before:,} → {chars_after:,}')
    print(f'  词素行里的左括号 {paren_before} → {paren_after}')
    if n_changed == 0:
        print('  ⚠️⚠️ 一个都没变 —— 先怀疑样本没碰到被测对象，或改动没接上')
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='ab', help='要跑哪几节，如 a / b / b2 / b3 / c / d / h')
    ap.add_argument('--baseline-root', default=None,
                    help='上一版检出的工作树根（H 节用它跑「改之前」）')
    args = ap.parse_args()
    only = (args.only or 'ab').lower()

    samples = None
    if 'a' in only:
        samples = section_a()
    if 'b' in only:
        if samples is None:
            samples = [(w, s, f) for w, s, f, _t in iter_morph_rows() if ' ' in f or '\t' in f]
        samples, _by = section_b(samples)
    if 'b2' in only:
        if samples is None:
            samples = [(w, s, f) for w, s, f, _t in iter_morph_rows() if ' ' in f or '\t' in f]
        lost = section_b2(samples)
        if 'c' in only:
            section_c(samples, lost)
    if 'b3' in only:
        if samples is None:
            samples = [(w, s, f) for w, s, f, _t in iter_morph_rows() if ' ' in f or '\t' in f]
        section_b3(samples)
    if 'd' in only:
        if samples is None:
            samples = [(w, s, f) for w, s, f, _t in iter_morph_rows() if ' ' in f or '\t' in f]
        section_d(samples)
    if 'h' in only:
        section_h(args.baseline_root)


if __name__ == '__main__':
    main()
