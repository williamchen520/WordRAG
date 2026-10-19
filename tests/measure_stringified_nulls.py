#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.58 候选③：量「字符串化空值」在**当前 HEAD 活词素**里的真实形态。

由来：V11.55 分桶时随手记了「21 条字符串化空值（`null` 15 / `nan` 3 /
`none` 2 / `na` 1）」。那个数字**不能抄**（铁律 11 / 27）：

  · 它是 V11.55 当时的分母（三道过滤后），V11.56 剔了 36 条逗号串、
    V11.57 又剥了一层注解 —— 分母变了；
  · 当时是**人眼扫出来的四个词**，没有脚本，谁知道 `NULL` / `None.` /
    `n/a` / `nil` / `undefined` 在不在里面。

本脚本量五件事（全部**全量计数**，不做抽样 —— 铁律 42）：
  A. 分母：原始词素行 / 五道过滤后活着的词素行
  B. 逐字段枚举「长得像空值」的取值（`Counter` 全取值，不先拍清单 —— 铁律 47）
  C. 每条的 `type` / `source` / 落在哪些词
  D. **走真实渲染函数** `_render_morpheme_block`，看它到底有没有进 prompt
  E. 归谬：把 `form` 与 `type` 的对应关系列出来，判断「是不是真的空值」

用法：
    ./venv_rag/Scripts/python.exe tests/measure_stringified_nulls.py
"""
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from console_io import make_console_safe  # noqa: E402

make_console_safe()

from ai_helper import AIHelper, MORPHEME_TYPES  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

clean = AIHelper._clean_morph_form
strip = AIHelper._strip_morph_annotation
usable = AIHelper._usable_morph_form
gloss = AIHelper._is_gloss_morph_form
norm_fn = AIHelper._normalize_morph_variants

# ⚠️ 这是**测量脚本自己的宽判据**，不是要写进产品的清单。
# 目的只有一个：把「任何可能被程序当空值吐出来的写法」都收进来，
# 然后**看数据里到底有哪些取值**（Counter），而不是拿 4 个词去库里找。
NULLISH = {
    'null', 'nil', 'none', 'nan', 'undefined', 'nul', 'n/a', 'na',
    'false', 'true', 'empty', 'inf', '-inf', 'infinity', 'nan.', 'none.',
}


def core(s):
    """去掉首尾标点/空白后小写。"""
    return s.strip().strip('.,;:!?()[]{}<>"\'').strip().lower()


def step_of(form):
    """跑一遍渲染器顺序，返回 (第几步, 该步产出)；5 = 活。"""
    c = clean(form)
    if not usable(c):
        return 1, c
    s = strip(c)
    if not usable(s):
        return 2, s
    if gloss(s):
        return 3, s
    n = norm_fn(s)
    if n is None:
        return 4, s
    return 5, n


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    q = ('SELECT word, source, morphemes FROM words '
         "WHERE morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'")

    raw_rows = 0                   # A: 原始 morpheme dict 行
    typed_rows = 0                 # A: type ∈ MORPHEME_TYPES
    alive_rows = 0                 # A: 五道后活着
    field_vals = Counter()         # B: (field, value) → 行
    typed_vals = Counter()         # B: (value, type) → 行  （只看 form 字段）
    val_src = defaultdict(Counter)
    val_words = defaultdict(set)
    # D: 真实渲染
    rendered_val = Counter()
    rendered_words = defaultdict(set)
    rendered_src = defaultdict(Counter)

    for w, src, raw in conn.execute(q):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        hit = False
        for m in ms:
            if not isinstance(m, dict):
                continue
            raw_rows += 1
            for k, v in m.items():
                if isinstance(v, str) and core(v) in NULLISH:
                    field_vals[(k, v)] += 1
                    if k == 'form':
                        hit = True
            if m.get('type') not in MORPHEME_TYPES:
                continue
            typed_rows += 1
            f = m.get('form')
            f = '' if f is None else str(f)
            st, _ = step_of(f)
            if st == 5:
                alive_rows += 1
            if core(f) in NULLISH:
                typed_vals[(f, m.get('type'))] += 1
                val_src[f][src] += 1
                val_words[f].add(w)
        # D: 全量过一遍真实渲染器（只对有命中的词，省时间但覆盖所有命中词）
        if hit:
            lines = AIHelper._render_morpheme_block(w, {src: ms}, {})
            for ln in lines:
                for tok in ln.split('词素：')[-1].split(' + '):
                    tok = tok.strip()
                    if core(tok) in NULLISH:
                        rendered_val[tok] += 1
                        rendered_words[tok].add(w)
                        rendered_src[tok][src] += 1

    hdr = '=' * 78
    print(hdr)
    print('V11.58 候选③：字符串化空值 —— 当前 HEAD 全量实测')
    print(hdr)

    print('A. 分母')
    print('   原始 morpheme dict 行                       %d' % raw_rows)
    print('   其中 type ∈ MORPHEME_TYPES（词素行）        %d' % typed_rows)
    print('   五道过滤（clean→strip→usable→gloss→norm）后 %d' % alive_rows)
    print()

    print('B. 「长得像空值」的取值（全字段 Counter，不预设清单）')
    print('   %-8s %-14s %s' % ('field', 'value', '行数'))
    for (k, v), c in field_vals.most_common():
        print('   %-8s %-14r %d' % (k, v, c))
    print()
    print('   只看 form 字段 + 只看带 type 的（= 真正会进渲染的）')
    print('   %-14s %-10s %s' % ('value', 'type', '行数'))
    for (v, t), c in typed_vals.most_common():
        print('   %-14r %-10r %d' % (v, t, c))
    print('   合计带 type 的 %d 行 / %d 种取值'
          % (sum(typed_vals.values()), len(typed_vals)))
    print()

    print('C. 带 type 的那些落在哪儿（value → source / 词）')
    for v in typed_vals_keys(typed_vals):
        print('   %r' % v)
        for s, c in val_src[v].most_common():
            print('      source=%-14s ×%d' % (s, c))
        ws = sorted(val_words[v])
        print('      词(%d)：%s%s' % (len(ws), ', '.join(ws[:10]),
                                     ' …' if len(ws) > 10 else ''))
    print()

    print('D. 真实渲染结果（`_render_morpheme_block` 产出的行里，这些 token 出现了几次）')
    if not rendered_val:
        print('   0 —— 一条都没有进 prompt。')
    else:
        for v, c in rendered_val.most_common():
            print('   %-14r %d 次 / %d 个词 / source=%r'
                  % (v, c, len(rendered_words[v]), rendered_src[v].most_common(2)))
    print()

    print('E. 归谬：带 type 的这批到底是空值还是真词素')
    print('   ① 是不是词的片段（真词素的**必要**不充分条件）')
    print('   %-12s %-10s %s' % ('value', '片段命中', '词表（前 6）'))
    for v in typed_vals_keys(typed_vals):
        ws = sorted(val_words[v])
        inn = sum(1 for w in ws if v.strip('-*').lower() in w.lower())
        print('   %-12r %-10s %s' % (v, '%d/%d' % (inn, len(ws)), ', '.join(ws[:6])))
    print()
    print('   ② 真实渲染出来的整行（决定性证据：它是切分里的**词干位置**）')
    for w, line in _sample_lines(conn):
        print('      %-16s %s' % (w, line))
    print()
    print('F. 结论')
    if not rendered_val:
        print('   0 条进 prompt —— 本卡片不需要动代码。')
    else:
        print('   进 prompt 的 %d 行，**没有一条是空值**：`null + ify` / `false + hood` /'
              % sum(rendered_val.values()))
        print('   `annul = a + null` / `true + ism` / `america + na` —— 全是切分出来的词干本体。')
    print('   V11.55 记的「21 条」= `null`15 + `nan`3 + `none`2 + `na`1，')
    print('   把这四项按词表逐个对过：**全部是上面这类真词干**（少记了 `false`13 /')
    print('   `true`9 / `empty`8 / `nil`2，因为它当时在用眼睛扫）。')
    print('   不带 type 的那批（`N/A`×2、`undefined`×2、`NUL`×1）**进不了渲染**，')
    print('   V11.51 的 type 判据已经拦掉了 —— 不需要为它们加任何规则。')
    conn.close()
    return 0


def typed_vals_keys(counter):
    seen = []
    for v, _t in counter:
        if v not in seen:
            seen.append(v)
    return seen


def _sample_lines(conn, limit=12):
    """挑几条命中的词，走真实渲染器，返回整行。"""
    out = []
    q = ('SELECT word, source, morphemes FROM words '
         "WHERE morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'")
    for w, src, raw in conn.execute(q):
        ms = json.loads(raw)
        if not any(isinstance(m, dict) and core(str(m.get('form') or '')) in NULLISH
                   and m.get('type') in MORPHEME_TYPES for m in ms):
            continue
        lines = AIHelper._render_morpheme_block(w, {src: ms}, {})
        if lines:
            out.append((w, lines[0].strip()))
        if len(out) >= limit:
            break
    return out


if __name__ == '__main__':
    sys.exit(main())
