#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""relation_label.py —— `relations.target` 的**显示标签**清理（V11.118）

为什么单独一份：`/api/word/<w>` 把 `relations` 表的 `target` 原样交给前端，前端
直接拿它当节点标签画。而 `morphophonology` 这一类的 target 是 Wiktionary 模板
原文，本来就不是给眼睛看的：

    la-new:biologia<id:biology>     ← 27 字符 ≈ 212px，V11.115 里一个标签把整类挤成
                                      「每环 1 个」（径向布局真瓶颈，不是环数不够）
    -ly<id:adverbial>               ← 标记比词素本身还长（3,968 行）
    bio-, life                      ← 词素 + 英文释义被 ` + ` 切在了同一格
    -                               ← 纯语法分隔符（15,922 行，全是切分残留）

V11.54/55/56 在 **AI 上下文**那条路上已经把这件事量完了，判据现在住在
`morph_shape.py`（`clean_morph_form` / `normalize_morph_variants` /
`usable_morph_form` / `is_gloss_morph_form`；量法见
`tests/measure_internal_markers.py`、`tests/measure_comma_forms.py` 的 F1/F2/F3 三桶）。
本模块**不写第二份实现**（铁律 1），只做两件事：

  ① 把那一套搬到**显示层**：`display_label(rel_type, target)`；
  ② 补一条只属于显示层的判据 —— **去掉语言码前缀**（`la-new:biologia` → `biologia`）。

⚠️ 为什么语言码前缀只在显示层去掉：AI 上下文里 `la:` 是有用信息（告诉模型
   「这是拉丁语形式」），所以那边 B-3 量到 3,000+ 条**故意保留**。而画在节点上
   的 `la-new:` 只是噪声 —— **同一个字符串、两个消费者、两种读法**，别把显示层的
   取舍倒灌回 AI 上下文（那会让 `check_ai_context.py` §10 直接红）。

⚠️ 不改库。主库是 4.2 GB 只读语料，脏的是**提取时的切分**（` + ` 把模板切碎），
   不是这一行本身该被删 —— 所以清理只发生在出接口这一刻，`target_raw` 一并带出去，
   谁要原文谁拿原文。
"""
from __future__ import annotations

import re

# ⚠️ DEBT-004：这里曾经 import 的是 `ai_helper`（只为借 4 个私有静态方法），
#    于是 `query_layer → ai` 与 `ai → query_layer` 构成层间环，ai_helper 一挂
#    整个显示层跟着挂。判据下沉到 morph_shape 之后环已断开 —— 别为了省事 import 回去
#    （architecture/manifest.json 的 ARCH-001 会直接红）。
import morph_shape

# 只有这两类的 target 必须是「词素的书写形式」。其余（`hyponym` / `related` / …）
# 的 target 本来就是词或短语，原样返回 —— 拿形态判据去筛它们会误杀真关系
# （`evolutionary developmental biology` 含空格、`*pel- (fold)` 含括号）。
MORPHEME_RELATION_TYPES = frozenset(['morphophonology', 'inflection'])

# 语言码前缀：`la:` / `grc:` / `ine-pro:` / `la-new:` / `gmw-cfr:`。
# 判据是**形状**不是白名单（清单不会自己长）：2–7 个小写字母，可带 `-段`，后面跟冒号。
# ⚠️ 必须要求冒号前全是小写字母 —— `baris → bꜣjr b-ba-a-y:r*z1-p1` 那种转写里的
#    冒号后面跟的是字母，不属于本判据（V11.56 在 AI 那条路上已经踩过）。
_LANG_PREFIX = re.compile(r'^[a-z]{2,7}(?:-[a-z0-9]+)*:')


def is_morpheme_relation(rel_type):
    """这一类关系的 target 是不是「必须是词素书写形式」。"""
    return rel_type in MORPHEME_RELATION_TYPES


def display_label(rel_type, target):
    """把一条 `target` 变成人能看的标签。

    Returns:
        str  —— 显示用标签；
        None —— 这条里剥完一个字母数字都没有（`-` / `+` / `<alt:…>`），调用方应丢弃。
    """
    if target is None:
        return None
    raw = str(target).strip()
    if not raw:
        return None
    if rel_type not in MORPHEME_RELATION_TYPES:
        return raw

    # ① 剥 `<…>`（含嵌套模板，从内往外循环剥；配不成对的 `<` 原样保留）
    s = morph_shape.clean_morph_form(raw)

    # ② 逗号/分号串归一：`bio-, life` → `bio-`、`-logy, branch of study, to speak` → `-logy`；
    #    一个词素形态都没有的（`gmw-cfr,lb` 这种纯语言码串）返回 None → 整条剔。
    if ',' in s or ';' in s:
        s = morph_shape.normalize_morph_variants(s)
        if not s:
            return None

    # ③ 去语言码前缀（只在这一层做，见模块头注释）
    s = _LANG_PREFIX.sub('', s).strip()

    # ④ 剥完是空的 / 只剩标点 → 占位符，不是词素
    if not morph_shape.usable_morph_form(s):
        return None

    # ⑤ 还是**英文释义**的整条剔掉（`the mating call of a tokay gecko`、
    #    `verb-forming suffix`、`from corvid-referent origins` —— 实测 2,462 条）。
    #    判据用 V11.55 那个量过的（含空白 + 无 `*` + 没有一个 token 是词缀形态），
    #    那次抽两端各 12 + 中段 30 条人工核对过，零误伤 —— **不在这里另写一条**。
    #    不剔的话它们就是图上 300px 的「标签」，跟脏标记一样把整类挤成每环 1 个。
    if morph_shape.is_gloss_morph_form(s):
        return None
    return s


def clean_targets(rel_type, targets):
    """批量清理 + 去重（保序）。返回 [(label, raw), …]。

    ⚠️ 去重按 `casefold()`：`Bio-` 和 `bio-` 画出来是两个节点，但它们是同一个词素 ——
       不去重的话径向的「每类前 6」会被同形异体占掉名额（实测 biology 的
       morphophonology 10 行里 `bio-` 出现 2 次、`-logy` 出现 2 次）。
    """
    out = []
    seen = set()
    for t in targets:
        label = display_label(rel_type, t)
        if label is None:
            continue
        key = label.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append((label, t))
    return out
