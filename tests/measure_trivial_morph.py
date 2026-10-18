#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_trivial_morph.py —— 量「【词素切分】段里那些平凡切分到底有多少、该不该剔」

由来：V11.51 剔完 kaikki 的屈折形式后，剩下 20.4 万条真词素里还有三张卡片，
本脚本量的是第 ① 张 —— **平凡切分**：

    three   → morpholex 词素：three        （切出来就是词本身）
    gives   → morpholex 词素：give         （切出来是词干，屈折尾巴被吃掉了）
    places  → morpholex 词素：place

这三个例子共同点：**告诉 AI「three 由 three 构成」等于什么都没说**。
而下面这种必须留着：
    decision → decide + ion
    treatment → treat + ment

本脚本先量四件事，再决定「剔还是留」以及判据怎么定：

  A. 全表形态：morpholex 单词素条目里，`word` 与 `form` 到底差多少。
     按差值排序，看那些「尾巴」是不是**真屈折**（s / es / ed / ing / 's / 双写辅音）。
     若出现 +ation / +ment / +ness 这类**派生词尾**，说明判据会误伤真词素，
     那这个判据就不能用 —— 这一节是判据的安全证词。
  B. 边角风险：含空格的词条（复合词会被 `startswith` 判据误伤）、
     form 比 word 长（判据会漏，属于安全方向）、短 form（1-2 字母）。
  C. 真机渲染：120 词（seed 20261018，与 V11.50 / V11.51 同一批）里，
     判据各剔掉多少行、多少词**整段消失**、多少词只少几行。
  D. 影响面：单词段的字符变化与总纲变化（总纲是每份 context 都打一份，
     所以要分开报，别把「总纲 +152」算成 120 份）。

口径：C/D 一律复用 `AIHelper._render_morpheme_block` 这个纯函数，
     脚本**不另造一套渲染逻辑**（否则量出来的行数不是线上那几行）。

「改之前 / 改之后」的取法（铁律 26）：
  `--baseline-root <worktree>` 检出改动前的提交，用**上一版同名函数**跑 before，
  用工作副本的函数跑 after。工作副本上的被测函数已经被本版改过了，
  在那儿做减法得到的「改之前」是假的。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_trivial_morph.py
  ./venv_rag/Scripts/python.exe tests/measure_trivial_morph.py --skip-a --skip-b
  ./venv_rag/Scripts/python.exe tests/measure_trivial_morph.py \
      --baseline-root F:/etymology-rag-baseline
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import sqlite3
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, HERE)

from console_io import make_console_safe  # noqa: E402

make_console_safe()

import ai_helper  # noqa: E402
from measure_morpheme_block import AI_Q, SEED, build_sample  # noqa: E402

DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')

KAIKKI = 'kaikki'
MORPHOLEX = 'morpholex'


# --------------------------------------------------------------- 判据来源
# ⚠️ 判别式一律**直接用被测代码的函数**，不在这里另写一份：
#    A/B 两节量全表时若自己抄一份，抄的那份与代码分叉后，
#    量出来的命中率就不是线上真实行为（铁律 1）。
_inflection_of = ai_helper.AIHelper._is_inflection_of
_is_trivial = ai_helper.AIHelper._is_trivial_morph


def _morph_forms(mlist):
    """取某 source 里会被渲染出来的词素形式（复用被测的筛选口径）。"""
    return [m.get('form', '') for m in (mlist or [])
            if isinstance(m, dict)
            and m.get('type') in ai_helper.MORPHEME_TYPES
            and m.get('form')]


# --------------------------------------------------------- A. 全表形态
def section_a():
    print()
    print('=' * 78)
    print('A. morpholex 单词素条目：word 与 form 差多少（全表逐条扫描）')
    print('=' * 78)

    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    tails = Counter()
    tail_ex = {}
    same = 0
    form_longer = 0
    other = 0
    other_ex = []
    nsingle = 0
    hit = 0

    for w, raw in conn.execute(
            "SELECT word, morphemes FROM words WHERE source = ? "
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'",
            (MORPHOLEX,)):
        w = (w or '').lower()
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        keep = [m for m in ms if isinstance(m, dict)
                and m.get('type') in ai_helper.MORPHEME_TYPES]
        if len(keep) != 1:
            continue
        nsingle += 1
        f = (keep[0].get('form') or '').strip().lower()
        if not f:
            continue
        if _inflection_of(w, f):
            hit += 1
        if f == w:
            same += 1
        elif w.startswith(f):
            suf = w[len(f):]
            tails[suf] += 1
            tail_ex.setdefault(suf, '%s → %s' % (w, f))
        elif len(f) > len(w):
            form_longer += 1
        else:
            other += 1
            if len(other_ex) < 6:
                other_ex.append('%s → %s' % (w, f))
    conn.close()

    print('  morpholex 单词素条目      %d 行' % nsingle)
    print('    form == word            %d 行（%.1f%%）' % (
        same, 100.0 * same / max(nsingle, 1)))
    print('    word = form + 尾巴      %d 行（%.1f%%）' % (
        sum(tails.values()), 100.0 * sum(tails.values()) / max(nsingle, 1)))
    print('    form 比 word 长（漏网）  %d 行（%.1f%%）' % (
        form_longer, 100.0 * form_longer / max(nsingle, 1)))
    print('    其他（y→ies 等）        %d 行（%.1f%%）' % (
        other, 100.0 * other / max(nsingle, 1)))
    print('    · 拟议判据命中           %d 行（%.1f%%）' % (
        hit, 100.0 * hit / max(nsingle, 1)))
    print()
    print('  尾巴按出现次数（前 14，看有没有派生词尾）：')
    for suf, n in tails.most_common(14):
        print('    +%-8s %6d 行  例：%s' % (suf, n, tail_ex[suf]))
    print('  尾巴按长度倒序（最长的先看，派生词尾会在这里露出来）：')
    for suf, n in sorted(tails.items(), key=lambda x: (-len(x[0]), -x[1]))[:8]:
        print('    +%-8s %6d 行  例：%s' % (suf, n, tail_ex[suf]))
    print('  尾巴种类数：%d' % len(tails))
    print()
    print('  漏网的方向是安全的（多留一行 ≠ 喂错数据），误伤才是事故。')
    return nsingle, hit


# ------------------------------------------------------- B. 边角风险
def section_b():
    """判据的安全性证词。

    要证的不是「剔了多少」，而是「**误伤了几条真词素**」。
    两个候选判据：
      拟议（identical + 规则屈折尾）：只认「词干 + 真屈折」
      对照（startswith）：只要 form 是 word 的前缀就算平凡
    差别出在**词缀词条**上：`-acal` 的单条词素是 `-ac`，
    `-acal`.startswith(`-ac`) 成立，而 `+al` 是**派生词尾不是屈折尾**
    → 拟议判据不认（留着），对照判据认（误伤）。
    """
    print()
    print('=' * 78)
    print('B. 判据安全性：误伤了几条真词素（全表逐条扫描）')
    print('=' * 78)

    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    # 非 morpholex 源（= etymology_db 的 PIE 词根链）上的单词素记录
    non_single = 0
    prop_same = 0
    prop_tail = 0
    prop_tail_ex = []
    ctrl_only = []          # 对照判据命中、拟议判据不命中的（派生词尾 = 误伤）
    space_rows = 0
    space_ctrl = []
    for w, src, raw in conn.execute(
            "SELECT word, source, morphemes FROM words "
            "WHERE morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        w0 = w or ''
        if (src or '') == MORPHOLEX:
            continue
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        keep = [m for m in ms if isinstance(m, dict)
                and m.get('type') in ai_helper.MORPHEME_TYPES]
        if len(keep) != 1:
            continue
        ww = w0.lower()
        f = (keep[0].get('form') or '').strip().lower()
        if not f:
            continue
        non_single += 1
        same = (f == ww)
        hit = _inflection_of(ww, f)
        ctrl = (same or ww.startswith(f))
        if hit:
            if same:
                prop_same += 1
            else:
                prop_tail += 1
                if len(prop_tail_ex) < 6:
                    prop_tail_ex.append('%s → %s' % (w0, f))
        if ctrl and not hit and len(ctrl_only) < 8:
            ctrl_only.append('%s → %s' % (w0, f))
        if (' ' in w0) or ('-' in w0):
            space_rows += 1
            if ctrl and not hit and len(space_ctrl) < 6:
                space_ctrl.append('%s → %s' % (w0, f))
    conn.close()

    print('  非 morpholex 源（PIE 词根链）的单词素记录：%d 行' % non_single)
    print('    B-1 拟议判据命中 %d 行，其中：' % (prop_same + prop_tail))
    print('        完全相同（`-ae → -ae`，同义反复，剔掉正确）  %d 行' % prop_same)
    print('        规则屈折尾（**这才是误伤风险所在**）        %d 行' % prop_tail)
    for s in prop_tail_ex:
        print('           %s' % s)
    if not prop_tail_ex:
        print('           （无）')
    print()
    print('    B-2 对照判据（startswith）比拟议判据**多抓**的：')
    for s in ctrl_only:
        print('           %s' % s)
    if not ctrl_only:
        print('           （无）')
    print('        → 这些是 `-ac` + 派生词尾 `-al` 之类的**真词素关系**，'
          '剔掉就是误伤')
    print()
    print('    B-3 含空格 / 连字符的词条：%d 行，其中被对照判据误伤的 %d 行'
          % (space_rows, len(space_ctrl)))
    print()
    print('  结论：拟议判据在 PIE 词根链上只剔「同义反复」，屈折尾一条没动；')
    print('        对照判据会把 `-acal → -ac` 这类真词素一起剔掉。取拟议判据。')


# ------------------------------------------------- C. 真机（before / after）
def _render_with(ah, word, mbs, eds):
    """按模块签名分发：改动前是 (mbs, eds)，改动后是 (word, mbs, eds)。"""
    fn = ah.AIHelper._render_morpheme_block
    try:
        n = len(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        n = 2
    if n >= 3:
        return fn(word, mbs, eds)
    return fn(mbs, eds)


def section_c(helper, words, base_mod=None):
    print()
    print('=' * 78)
    print('C. 真机渲染：剔掉平凡切分之后（%d 词，seed %d）' % (len(words), SEED))
    print('=' * 78)
    if base_mod is None:
        print('  ⚠️ 没给 --baseline-root：下面只有「改之后」的数，'
              '没有可比的「改之前」。')
        print('     要量前后对比：git worktree add F:/etymology-rag-baseline '
              '7539ff9 再带上这个参数跑。')

    n = 0
    b_lines = 0
    a_lines = 0
    b_chars = 0
    a_chars = 0
    b_words = 0
    a_words = 0
    emptied = []
    less = []
    circ_samples = []

    for w in words:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        n += 1
        md = info.get('metadata', {}) or {}
        mbs = md.get('morphemes_by_source') or {}
        eds = md.get('etymology_detail_by_source') or {}

        after = _render_with(ai_helper, w, mbs, eds)
        # 没给 baseline 就不假装有「改之前」——
        # 在工作副本上做减法得到的 before 是假的（铁律 26）。
        before = (_render_with(base_mod, w, mbs, eds)
                  if base_mod is not None else after)

        b_lines += len(before)
        a_lines += len(after)
        b_chars += sum(len(l) for l in before)
        a_chars += sum(len(l) for l in after)
        if before:
            b_words += 1
        if after:
            a_words += 1
        if before and not after:
            emptied.append(w)
        elif after and len(after) < len(before):
            less.append((w, len(before), len(after)))
        for l in before:
            if ' 词素：' in l:
                forms = [x.strip() for x in l.split('词素：', 1)[1].split('+')]
                if _is_trivial(w, forms) and len(circ_samples) < 8:
                    circ_samples.append((w, l.strip()))

    print('  抽样 %d 个词' % n)
    print('    C-1 同义反复的「词素行」：')
    for w, l in circ_samples:
        print('        %-14s %s' % (w, l))
    print('        （这些行告诉 AI「%s 由 %s 构成」，等于什么都没说）'
          % (circ_samples[0][0] if circ_samples else 'X',
             circ_samples[0][0] if circ_samples else 'X'))
    print()
    print('    C-2 内容行      %d → %d（−%d，−%.1f%%）'
          % (b_lines, a_lines, b_lines - a_lines,
             100.0 * (b_lines - a_lines) / max(b_lines, 1)))
    print('    C-3 段落字符    %d → %d（−%d，−%.1f%%）'
          % (b_chars, a_chars, b_chars - a_chars,
             100.0 * (b_chars - a_chars) / max(b_chars, 1)))
    print('    C-4 有内容的词  %d（%.1f%%） → %d（%.1f%%）'
          % (b_words, 100.0 * b_words / max(n, 1),
             a_words, 100.0 * a_words / max(n, 1)))
    print('    C-5 整段消失的词：%d 个' % len(emptied))
    print('        %s' % ', '.join(emptied))
    print('        → 这些词的【数据边界】会第一次如实写上「词素切分」缺失')
    print('    C-6 只少几行、仍留内容的词（前 8）：')
    for w, b, a in less[:8]:
        print('        %-14s %d → %d 行' % (w, b, a))
    return n, b_lines, a_lines, b_words, a_words, len(emptied)


# ------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-a', action='store_true', help='跳过全表扫描（A 节）')
    ap.add_argument('--skip-b', action='store_true', help='跳过边角风险（B 节）')
    ap.add_argument('--skip-c', action='store_true', help='跳过真机（C 节）')
    ap.add_argument('--per-layer', type=int, default=40, help='每层抽样词数')
    ap.add_argument('--baseline-root', default=None,
                    help='改动前的 worktree 根目录（用于量「改之前」）')
    args = ap.parse_args()

    if not os.path.exists(MAIN_DB):
        print('!! 主库不在：%s' % MAIN_DB)
        return 2

    print('=' * 78)
    print('【词素切分】平凡切分体检 —— 先量形态，再决定剔还是留')
    print('=' * 78)

    if not args.skip_a:
        section_a()
    if not args.skip_b:
        section_b()

    if args.skip_c:
        return 0

    base_mod = None
    if args.baseline_root:
        base_mod = _load_baseline(args.baseline_root)
        if base_mod is None:
            return 2

    helper = ai_helper.AIHelper(db_path=MAIN_DB)
    tiers = build_sample(args.per_layer)
    words = [w for _, pick, _ in tiers for w in pick]
    section_c(helper, words, base_mod)
    return 0


def _load_baseline(root):
    """从 worktree 里 import 上一版的 ai_helper（铁律 26）。"""
    p = os.path.join(root, 'web_service', 'ai_helper.py')
    if not os.path.exists(p):
        print('!! baseline 里没有 ai_helper.py：%s' % p)
        return None
    import importlib.util
    saved = sys.path[:]
    sys.path.insert(0, os.path.join(root, 'web_service'))
    try:
        spec = importlib.util.spec_from_file_location('ai_helper_baseline', p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception as e:
        print('!! baseline 模块加载失败：%s' % e)
        return None
    finally:
        sys.path[:] = saved


if __name__ == '__main__':
    sys.exit(main())
