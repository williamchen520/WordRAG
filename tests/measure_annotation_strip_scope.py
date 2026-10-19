#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.57：量 `_strip_morph_annotation` 在**全表活词素**上的真实波及面。

为什么还要单独量一遍（配套脚本：`tests/measure_dirty_suffix_forms.py`）：
`measure_dirty_suffix_forms.py` 只量「**含空白**」那一桶（618 条），
但 `_strip_morph_annotation` 是挂在渲染循环里的，**对所有 form 都跑一遍** ——
锚点那刀不吃空白，`al-#etymology_2` 这种「锚点直接粘在词缀上」的形状
根本没有空白，压根不在那 618 条里。只看那一桶会把波及面**少报 22%**。

本脚本量四件事：
  1. 活词素总数（clean → usable → gloss 三道旧过滤后）
  2. 剥注解改动了多少条，按「原 form 含不含空白」分桶
  3. 剥完变空 / 被 `_usable_morph_form` 剔掉多少条（要报数，铁律 2）
  4. **零误伤的证据**：全表里含「内嵌括号」的活词素有多少条，
     其中被本函数碰到的有多少条（**必须是 0**，否则 s-mobile 记法被削了）

用法：
    ./venv_rag/Scripts/python.exe tests/measure_annotation_strip_scope.py
"""
import json
import os
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from console_io import make_console_safe  # noqa: E402

make_console_safe()

from ai_helper import AIHelper, MORPHEME_TYPES  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

clean = AIHelper._clean_morph_form
usable = AIHelper._usable_morph_form
gloss = AIHelper._is_gloss_morph_form
strip = AIHelper._strip_morph_annotation


def embedded_groups(form):
    """form 里**内嵌**的括号组 —— `(` 前面不是空白、也不是行首的那些。

    这是 s-mobile 记法（`*(s)ker-`）和行内缩写（`chlo(ro)-`、`-aci(ty)`）的形状，
    与「独立成 token 的 `(fold)`」是**两套记法**（铁律 50）。
    ⚠️ 判据不能写成「form 里有没有 `(`」—— 那会把本该剥掉的 ` (fold)` 也算成
       内嵌，于是「零误伤」这一列永远量不到 0（2026-10-19 第一版就栽在这）。
    """
    out = []
    i = 0
    n = len(form)
    while i < n:
        if form[i] == '(' and i > 0 and not form[i - 1].isspace():
            depth = 0
            j = i
            while j < n:
                if form[j] == '(':
                    depth += 1
                elif form[j] == ')':
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if j < n and depth == 0:
                out.append(form[i:j + 1])
                i = j + 1
                continue
        i += 1
    return out


def _iter_morphemes(conn):
    for _w, raw in conn.execute(
            'SELECT word, morphemes FROM words '
            "WHERE morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for m in ms:
            if not isinstance(m, dict) or m.get('type') not in MORPHEME_TYPES:
                continue
            c = clean(m.get('form'))
            if not usable(c) or gloss(c):
                continue
            yield c


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)

    total = changed = changed_ws = changed_nows = 0
    dropped = 0
    samples_ws, samples_nows = [], []
    forms = Counter()
    for c in _iter_morphemes(conn):
        total += 1
        forms[c] += 1
        s = strip(c)
        if s == c:
            continue
        changed += 1
        if not usable(s):
            dropped += 1
        if ' ' in c:
            changed_ws += 1
            if len(samples_ws) < 20:
                samples_ws.append((c, s))
        else:
            changed_nows += 1
            if len(samples_nows) < 20:
                samples_nows.append((c, s))

    # 内嵌括号（s-mobile / 行内缩写记法）：按**去重后的取值**数，别按行数。
    # 判据 = 「`(` 前面不是空白」的那一组有没有躲过这一刀。
    embedded = [f for f in forms if embedded_groups(f)]
    embedded_rows = sum(forms[f] for f in embedded)
    embedded_hit = [(f, g) for f in embedded
                    for g in embedded_groups(f) if g not in strip(f)]

    print('=' * 74)
    print('V11.57 剥注解：全表波及面（不去重，按词素行计）')
    print('=' * 74)
    print('活词素（clean → usable → gloss 三道旧过滤后）  %d' % total)
    print('  去重后不同取值                              %d' % len(forms))
    print()
    print('剥注解改动                                    %d' % changed)
    print('  其中原 form 含空白                          %d' % changed_ws)
    print('  其中原 form 不含空白                        %d  ← 锚点那刀不吃空白'
          % changed_nows)
    print('  剥完变空、被 _usable_morph_form 剔掉        %d  ← 要报数' % dropped)
    print()
    print('含空白的改动样本（最多 20）：')
    for a, b in samples_ws:
        print('   %-40r → %r' % (a, b))
    print()
    print('不含空白的改动样本（最多 20）：')
    for a, b in samples_nows:
        print('   %-40r → %r' % (a, b))
    print()
    print('零误伤证据：内嵌括号（`(` 前不是空白 → 是词根拼写的一部分）')
    print('  不同取值 / 行数                             %d / %d'
          % (len(embedded), embedded_rows))
    print('  内嵌括号组被本函数削掉的                    %d  ← 必须为 0'
          % len(embedded_hit))
    if embedded_hit:
        print('  ⚠️ 被误伤的（取值, 括号组）：%r' % (embedded_hit[:10],))
    else:
        print('  最常见的 10 种：%r'
              % (Counter({f: forms[f] for f in embedded}).most_common(10),))
    conn.close()
    return 0 if not embedded_hit else 1


if __name__ == '__main__':
    sys.exit(main())
