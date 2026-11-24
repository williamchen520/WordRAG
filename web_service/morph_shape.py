#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""morph_shape.py —— 「词素的书写形式」判据的**唯一实现**（DEBT-004 下沉）

为什么单独一个文件：

  这套判据（剥模板标记 / 判占位符 / 判词缀形态 / 判英文释义 / 归一逗号异体）
  本来长在 `AIHelper` 里，因为最早是 V11.54–V11.57 在 **AI 上下文**那条路上量出来的。
  V11.118 做 `relation_label`（显示层）时按铁律 1「不写第二份实现」直接复用了它们 ——
  于是 `query_layer` 反向 import `ai`，与 `ai → query_layer` 的依赖构成**层间环**
  （`architecture/manifest.json` 的 DEBT-004）。

  判据本身跟 AI 一点关系都没有：它只回答「这个字符串是不是一个词素的写法」。
  所以把它下沉成一个**纯函数模块**（只 import `re`，无 IO、无状态、不读库），
  两条路径各自 import 它 —— 环自然断开，而实现仍然只有一份。

⚠️ 本模块**不是** `AIHelper` 的副本：`ai_helper.py` 里那几个 `_xxx` 现在只是
   `staticmethod` **别名**（见那边的注释），`inspect.getsource()` 拿到的仍是这里
  的真函数体 —— 守卫「判据没分叉」那几条因此继续有效，不是空转。

⚠️ 留在 `ai_helper.py` 的那两个（`_strip_morph_annotation` / `MORPH_ANCHOR_RE`）
  是**故意**没搬的：它们只在 AI 渲染循环里用（`-en#etymology 4` 这类页面锚点），
  显示层不需要，也没有第二条路径要用。等真有第二个消费者再下沉，别提前搬。
"""
from __future__ import annotations

import re

# 词素 form 里的**模板标记**。Wiktionary 用 `<…>` 装义项 id、词源模板、异体、
# 释义、语言码；库里还残留 HTML（`<i class=…>` / `<hiero>`）—— 同一类东西：
# 都**不是词素怎么写**，只是给程序看的元数据。
# 判据是形态（见到 `<…>` 就剥），**不是**「哪些 key 要剥」的清单 —— 清单不会自己长。
MORPH_MARKUP = re.compile(r'<[^<>]*>')


def clean_morph_form(form):
    """剥掉 form 里的模板 / HTML 标记，只留词素的**书写形式**。

    实测真词素 319,072 条里有 **15,672 条（4.91%）**带尖括号，形状 **20 种**：

        -er<id:occupation>                  la:-a<id:nominal>
        grc:-α<id:o-grade>                  la:-āris<t:of, pertaining to>
        enm:-an<ety:der<fro:-ain>>          -n't<alt:-n’t>
        -o-<id:connective><pos:interconsonantal interfix>
        <i class="latn mention" lang="egy">ꜣḫ-n-jtn</i>
        <hiero>ab-b-dw:o49</hiero>

    尖括号里没有一个字是词素的写法，所以对 AI 来说 `-er<id:occupation>`
    和 `grammer 由 -er<id:occupation> 构成` 一样是句废话 —— 它连
    「这是个后缀」都得靠猜。剥完剩下的 `-er` / `la:-āris` / `grc:-α` 才是词素。

    ⚠️ 嵌套的必须**从内往外循环剥**：`enm:-arie<ety:der<la:-ārius<id:adjective>>>`
       只跑一次 `<[^<>]*>` 会把最外层削成 `enm:-arie<id:adjective>>>`。
       循环到「再也削不动」为止；最后若还剩配不成对的 `<`（源数据残缺），
       **原样返回**，不擅自截断 —— 截断会造出一个看着像词素的假词。

    ⚠️ 剥完可能变空（`<alt:beatals><ety:af<beat all><-s<id:plural>>>`），
       交给 `usable_morph_form` 复判，不在本函数里顺手判一次（铁律 1）。
    """
    s = '' if form is None else str(form)
    while '<' in s:
        stripped = MORPH_MARKUP.sub('', s)
        if stripped == s:
            break  # 还有 `<` 但配不成对 → 源数据残缺，原样返回
        s = stripped
    return s


def usable_morph_form(form):
    """这条 form 能不能当词素讲 —— 占位符（`decision → … + -`）不算。

    判据是**形态**不是白名单：form 里一个字母/数字都没有 → 它是占位符。

    ⚠️ 不许写成「form is in ('-', '?', '')」这种清单：
       实测库里共有 **7 种**占位符取值，其中 5 种（`-'` / `-&` / `->` / `*(` /
       `*\\n*(*`）是写清单时谁都想不到的 —— 清单不会自己补全，
       而这条形态规则对**没见过**的占位符同样成立。
       （tests/measure_placeholder_forms.py A-4 用 KNOWN_PLACEHOLDERS 当对照量过：
       白名单确实漏掉这 7 条。）

    ⚠️ 更不许写**正则字符区间**（这是个真事故）：第一版用了
       `[0-9A-Za-z\\u00C0-\\u024F\\u0370-\\u03FF]`，结果把 `-ский`（西里尔）/
       `ἀ-`（古希腊）/ `*板橋`（汉字）/ `ভোট-জলকীয়া`（孟加拉）共 **455 条真词素**
       误判成占位符 —— 它们自己是好数据，只是不在那几个 Unicode 段里。
       判「有没有字母数字」必须走 Unicode 属性 `str.isalnum()`。
    """
    if not form:
        return False
    return any(ch.isalnum() for ch in str(form))


def is_affix_shape(tok):
    """这个 token 是不是**词缀的写法**：以 `-` 开头或结尾（`-able`、`pod-`）。

    ⚠️ 这是「词缀形态」这一条形态概念的**唯一实现**：V11.55 的
       `is_gloss_morph_form` 用它判「有没有一个 token 像词缀」。
       V11.56 的 `normalize_morph_variants` 用的是 `is_morpheme_shape`。
    """
    if not tok:
        return False
    return tok.startswith('-') or tok.endswith('-')


def is_morpheme_shape(tok):
    """这个 token 像不像一个词素的**书写形式**：词缀写法**或** PIE 重建形式。

    ⚠️ 只在 `is_affix_shape` 之上加一条「含 `*`」，**不许把 `*` 并进
       `is_affix_shape`** —— 并进去的话，V11.55 的 `is_gloss_morph_form`
       就等于有了**双重保护**：它自己那条「含 `*` 就不算释义」被删掉时，
       循环里的判据会替它兜住 `*-istaz, *-ōstaz`，**删与不删一个样**
       → 假绿检验 B 项失去鉴别力（2026-10-19 实测就是这个 MISS）。
    """
    if not tok:
        return False
    return '*' in tok or is_affix_shape(tok)


def normalize_morph_variants(form):
    """把**逗号/分号串起来**的 form 拆成成员，只留像词素的那几个，用 `/` 归一。

    Returns:
        str | None: `None` = 这条里一个词素书写形式都没有 → **整条剔**；
                    没有逗号/分号的原样返回（不该由本函数处理）。

    由来（`tests/measure_comma_forms.py` 量的，别凭印象重做）：
      当前 HEAD 三道过滤后还剩 **303 条**逗号串（不是上一版记的 759 ——
      那一版判据已经顺手吃掉了 503 条）。它**不是一类东西，是三桶**：
        F1 **156** 条全是词缀/PIE 形式 —— `-āx, -ācis`（拉丁后缀主格/属格）、
           `*bʰerw-, *bʰrew-`、`-ize, -ise`、`-ar, -ary`：
           **同一词素的几个异体**，一个都不该丢；
        F2 **111** 条词缀 + 混进来的英文释义 —— `bio-, life`、`un-, not`、
           `-logy, branch of study, to speak`：剥掉释义，保住词缀
           （连带的 `salmō, salmōn-` 里留下的是**词干** `salmōn-`，正是构词要用那个）；
        F3 **36** 条一个词素形态都没有 —— 多数**根本不是词素，是语言码**
           （`gmw-cfr,lb` / `nds-de,lb` / `ar,fa-cls`），整条剔。

    ⚠️ **方向是「归一」不是「拆成多条」**：段里 ` + ` 表示「组合」，
       把 `-āx, -ācis` 拆成 `-āx + -ācis` 等于告诉 AI「这词由两者相加构成」，
       而它们其实是同一个后缀的两个形式 —— 用 `/` 才不撒谎。
    """
    s = '' if form is None else str(form)
    if ',' not in s and ';' not in s:
        return s
    parts = [p.strip() for p in s.replace(';', ',').split(',')]
    parts = [p for p in parts if p]
    if len(parts) < 2:
        return s
    keep = [p for p in parts if is_morpheme_shape(p)]
    if not keep:
        return None
    return '/'.join(keep)


def is_gloss_morph_form(form):
    """这条 form 是不是**英文释义**而不是词素（`agent-noun suffix`、`110-year old`）。

    判据是**形态**不是词典：本函数**不认识** "suffix" / "singular" / "old" 这些词，
    只认「这个 token 像不像一个词缀 / 词根的书写形式」。三条同时成立才算释义：
      ① 含空白（一个词素不会有空格）；
      ② 不含 `*`（PIE 重建形式的标志）；
      ③ **没有任何一个** token 以 `-` 开头或结尾（词缀形态）。

    ⚠️ 反过来那三类**不许**判成释义 —— 它们是**真词素**，是 B 节量出来的：
       · `-āx, -ācis`        逗号串，token 都以 `-` 开头 → 多个真词干
       · `*-istaz, *-ōstaz`  含 `*`
       · `*pel- (fold)`      PIE 词根 + 括号释义（词根是真的，括号里的脏东西
                             是**下一版**的事，本版不许顺手连坐）
       「含空白就剔」这条一刀切会连坐掉 **876 条**上面这种真词素
       （tests/measure_phrase_forms.py C-2 实测）。

    ⚠️ 判据不是拍的：被它判成释义的 3,075 条，抽**两端各 12 条 + 中段随机 30 条**
       （seed 20261019）逐条人工核对过，**零误伤**。
    """
    s = '' if form is None else str(form)
    if ' ' not in s and '\t' not in s:
        return False
    if '*' in s:
        return False
    for tok in s.replace(',', ' ').split():
        # V11.56：这条形态判据抽成了 `is_affix_shape`，不许在这里再写一遍。
        if is_affix_shape(tok):
            return False
    return True
