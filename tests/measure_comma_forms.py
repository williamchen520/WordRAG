#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_comma_forms.py —— 量「【词素切分】段里逗号串起来的 form」到底该怎么办

由来：V11.55 剔英文释义 form 时**先把「含空白」分成了三桶**（铁律 53），其中一桶是
**逗号串** —— 整格挤了不止一个书写形式：

    -andly  → `-andly, -andlike`      同一个后缀的两个异体
    -āx     → `-āx, -ācis`            拉丁后缀的主格 / 属格
    *-istaz → `*-istaz, *-ōstaz`      两条并列的重建形式

当时被判成「是真词素，该拆不该删」，**本版才动它**。但「拆」有两种截然不同的含义，
方向错了就是新造一个假词素（铁律 8：判据的方向本身就是设计）：

  方向 A：**拆成多条词素** → 渲染成 `-andly + -andlike`
          问题是 `+` 在这个段里表示「组合」，而这两个是**同一个后缀的异体**，
          写成 `+` 等于告诉 AI「这个词由 -andly 加 -andlike 构成」—— 假的。
  方向 B：**归一分隔符**（`, ` → `/`）→ 渲染成 `-andly/-andlike`
          保住两个形式，但不谎报组合关系。
  方向 C：**只留第一个** → 丢掉 `-andlike`（丢数据，能不丢就不丢，铁律 2）

**选哪个取决于数据本身**：如果绝大多数逗号串的成员是「同一词素的异体」，就该 B；
如果是「这个词真的含有两个不同的词素」，就该 A。本脚本就是去量这件事。

⚠️ 分母必须是**当前 HEAD 三道过滤后还活着**的真词素（V11.55 改过筛子，
   759 这个数不能直接沿用上一版脚本的输出 —— 铁律 11：不可复现的数字 = 负债）。

⚠️ 判别式一律**直接用被测代码里的函数**，不在本脚本抄第二份（铁律 1）。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_comma_forms.py --only a
  ./venv_rag/Scripts/python.exe tests/measure_comma_forms.py --only bcd
"""
from __future__ import annotations

import argparse
import json
import os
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

SEED = 20261019


def _survived(form):
    """经过**当前 HEAD 三道过滤**后还活着的书写形式；被剔掉的返回 None。

    V11.54 剥模板标记 → V11.53 剔占位符 → V11.55 剔英文释义。
    ⚠️ 顺序与 `_render_morpheme_block` 里的循环**逐条对齐**，不抄第二份。
    """
    if form is None:
        return None
    s = _clean(str(form)).strip()
    if not _usable(s):
        return None
    if _gloss(s):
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
# 成员形态分类（纯形状，不认任何词）
# --------------------------------------------------------------------------

def member_shape(tok):
    """一个成员 token 的形状分类。"""
    if not tok:
        return 'empty'
    if '*' in tok:
        return 'pie'                      # PIE 重建形式
    if tok.startswith('-') or tok.endswith('-'):
        return 'affix'                    # 词缀书写形式
    if any(ch.isdigit() for ch in tok):
        return 'digit'
    return 'plain'                        # 光秃秃的一个词


def split_members(s):
    """按逗号切成员。返回 (成员列表, 切法标记)。"""
    if ';' in s:
        parts = [p.strip() for p in s.split(';')]
        return [p for p in parts if p], 'semicolon'
    if ',' in s:
        parts = [p.strip() for p in s.split(',')]
        return [p for p in parts if p], 'comma'
    return [s], 'none'


def _lcp(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def common_prefix_len(members):
    """剥掉开头的 `-` / `*` 后，成员两两之间的**公共前缀**长度（取最小值）。"""
    stripped = [m.lstrip('-*').rstrip('-') for m in members]
    stripped = [s for s in stripped if s]
    if len(stripped) < 2:
        return 0
    best = None
    for i in range(len(stripped)):
        for j in range(i + 1, len(stripped)):
            n = _lcp(stripped[i], stripped[j])
            best = n if best is None else min(best, n)
    return best or 0


def section_a():
    print('=' * 74)
    print('A. 复算分母：当前 HEAD 三道过滤后还活着的真词素')
    print('=' * 74)

    total = 0
    n_ws = 0                 # 含空白
    n_comma = 0              # 含逗号（本版靶子）
    n_semi = 0               # 含分号
    by_source = Counter()
    src_total = Counter()
    words_ws = set()
    words_comma = set()

    for word, src, s, _mtype in iter_morph_rows():
        total += 1
        src_total[src] += 1
        if ' ' not in s and '\t' not in s:
            continue
        n_ws += 1
        by_source[src] += 1
        w = (word or '').lower()
        words_ws.add(w)
        if ';' in s:
            n_semi += 1
        if ',' in s:
            n_comma += 1
            words_comma.add(w)

    print(f'  活着的真词素总数           : {total:,}')
    print(f'  其中含空白                 : {n_ws:,}  ({n_ws / total * 100:.2f}%)')
    print(f'  其中含逗号（本版靶子）     : {n_comma:,}  ({n_comma / total * 100:.2f}%)')
    print(f'  其中含分号                 : {n_semi:,}')
    print(f'  受影响的词（含空白 / 含逗号）: {len(words_ws):,} / {len(words_comma):,}')
    print('  按 source 分布（含空白）:')
    for src, n in by_source.most_common():
        print(f'      {src:<16} {n:>7,}  （该源真词素 {src_total[src]:,}）')

    # ⚠️ 空转自检：这一版必须真的碰到逗号串，否则后面全是 0（铁律 54）
    if n_comma == 0:
        print('  ⚠️⚠️ 空转：当前过滤后一条逗号串都没有，B/C/D 的数字全是假的')
    print()
    return n_comma


def section_b():
    print('=' * 74)
    print('B. 逗号串的形状：成员几个、都是什么形态、像不像「同一词素的异体」')
    print('=' * 74)

    rows = []
    for word, src, s, _mtype in iter_morph_rows():
        if ',' not in s and ';' not in s:
            continue
        members, sep = split_members(s)
        if len(members) < 2:
            continue
        rows.append((word, src, s, members, sep))

    n = len(rows)
    print(f'  能切成 ≥2 个成员的         : {n:,}')

    cnt_members = Counter(len(m[3]) for m in rows)
    print('  成员个数分布:')
    for k in sorted(cnt_members):
        print(f'      {k} 个 : {cnt_members[k]:>6,}  ({cnt_members[k] / n * 100:.1f}%)')

    cnt_sep = Counter(m[4] for m in rows)
    print(f'  分隔符形态: {dict(cnt_sep)}')

    # 成员形态：整条**所有**成员都是词缀 / 都含 PIE / 混着
    shape_all = Counter()
    shape_any_plain = 0
    shape_any_digit = 0
    for _w, _s, _f, members, _sep in rows:
        shapes = [member_shape(m) for m in members]
        shape_all['+'.join(sorted(set(shapes)))] += 1
        if 'plain' in shapes:
            shape_any_plain += 1
        if 'digit' in shapes:
            shape_any_digit += 1
    print('  成员形态组合（去重后的集合）:')
    for k, v in shape_all.most_common():
        print(f'      {k:<28} {v:>6,}  ({v / n * 100:.1f}%)')
    print(f'  含「光秃秃一个词」成员的    : {shape_any_plain:,}  ({shape_any_plain / n * 100:.1f}%)')
    print(f'  含数字成员的                : {shape_any_digit:,}')

    # 关键判据：成员是不是「同一词素的异体」——看公共前缀
    pfx = Counter()
    for _w, _s, _f, members, _sep in rows:
        L = common_prefix_len(members)
        pfx[min(L, 5)] += 1
    print('  成员两两公共前缀长度（剥掉 -* 后，5 = ≥5）:')
    for k in sorted(pfx):
        print(f'      {k}（{"≥5" if k == 5 else k}）: {pfx[k]:>6,}  ({pfx[k] / n * 100:.1f}%)')

    # 宿主词是词缀/词根页（以 - 或 * 开头）还是普通词
    host_affix = sum(1 for r in rows if (r[0] or '').startswith(('-', '*')))
    print(f'  宿主词本身是词缀/词根页    : {host_affix:,}  ({host_affix / n * 100:.1f}%)')
    print(f'  宿主词是普通词             : {n - host_affix:,}  ({(n - host_affix) / n * 100:.1f}%)')

    # 抽样：最长 / 最短 / 随机
    import random
    rows_sorted = sorted(rows, key=lambda r: len(r[2]))
    print('\n  --- 最短 12 条 ---')
    for w, _s, f, members, _sep in rows_sorted[:12]:
        print(f'      {w:<22} {f!r:<40} → {members}')
    print('  --- 最长 12 条 ---')
    for w, _s, f, members, _sep in rows_sorted[-12:]:
        print(f'      {w:<22} {f!r:<44} → {members}')
    rng = random.Random(SEED)
    mid = [rows[i] for i in rng.sample(range(len(rows)), min(30, len(rows)))]
    print(f'  --- 中段随机 30 条（seed {SEED}）---')
    for w, _s, f, members, _sep in mid:
        print(f'      {w:<22} {f!r:<44} → {members}')
    print()
    return rows


def section_c(rows):
    print('=' * 74)
    print('C. 三种候选动作的代价（在「不该被伤的那批」上量，铁律 44）')
    print('=' * 74)

    n = len(rows)
    # A：拆成多条用 ` + ` 连 —— 谎报组合关系的那批 = 成员是同一词素的异体
    #    判据（保守）：成员两两公共前缀 ≥ 2，或成员数 > 2（一个词很少同时含 3 个词素）
    a_lie = 0
    b_keep_all = 0
    c_lost = 0
    for _w, _s, _f, members, _sep in rows:
        if common_prefix_len(members) >= 2 or len(members) > 2:
            a_lie += 1
        # B：归一分隔符，全部保住
        if all(member_shape(m) in ('affix', 'pie') for m in members):
            b_keep_all += 1
        # C：只留第一个，丢掉 len-1 个成员
        c_lost += len(members) - 1

    print(f'  方向 A 拆成 ` + ` 连 → 会谎报「组合」的 : {a_lie:,} / {n:,}  ({a_lie / n * 100:.1f}%)')
    print(f'  方向 B 归一成 `/`    → 能全保住的       : {b_keep_all:,} / {n:,}  ({b_keep_all / n * 100:.1f}%)')
    print(f'  方向 C 只留第一个    → 丢掉的成员数     : {c_lost:,}')
    print()
    print('  ⚠️ 方向 A 的代价是「造出一个读得通但是假的切分」，')
    print('     方向 C 的代价是「丢真数据」（铁律 2：能标就不删）。')
    print('     两者都比 B 差，除非 B 保不住的那批另有说法。')

    # B 保不住的那批长什么样
    not_keep = [r for r in rows if not all(member_shape(m) in ('affix', 'pie') for m in r[3])]
    print(f'\n  B 保不住的那批（成员里有光秃秃的词/数字/空）: {len(not_keep):,} 条')
    for w, _s, f, members, _sep in not_keep[:20]:
        print(f'      {w:<22} {f!r}')
    print()


def section_e():
    """E. 反向复核：V11.55 剔掉的「英文释义」里，有没有**其实是逗号串真词素**的。

    V11.55 的判据第 ③ 条是「没有任何 token 以 `-` 开头或结尾才算释义」。
    逗号串 `ab, abs`（拉丁前缀的两个异体，不带连字符）**不满足第 ③ 条**吗？
    它**满足**——因为没有任何 token 带 `-`，于是会被当释义剔掉。
    这一节就是去量「这种误伤到底有多少条」，顺带复核 V11.55 的判据有没有漏网。

    ⚠️ 这是**给上一版做体检**，不是给本版找活干：如果误伤为真，
      那是上一版的缺陷，要单独开一张卡（不许混进本版，用户规矩）。
    """
    print('=' * 74)
    print('E. 反向复核：被 V11.55 当成「英文释义」剔掉的里面，有没有逗号串真词素')
    print('=' * 74)

    conn = sqlite3.connect(MAIN_DB)
    conn.row_factory = sqlite3.Row
    cur = conn.execute('SELECT word, source, morphemes FROM words')

    removed_comma = []       # 被剔 + 含逗号
    removed_total = 0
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
            if not (isinstance(m, dict) and m.get('type') in MORPHEME_TYPES):
                continue
            s = _clean(str(m.get('form') or '')).strip()
            if not _usable(s):
                continue                      # 被更早的过滤剔的，不归 V11.55
            if not _gloss(s):
                continue                      # 活着，也不是本节的关心对象
            removed_total += 1
            if ',' in s or ';' in s:
                removed_comma.append((r['word'], s))
    conn.close()

    print(f'  被 V11.55 判成释义剔掉的      : {removed_total:,}')
    print(f'  其中含逗号/分号的             : {len(removed_comma):,}')
    print('  逐条看过再下结论（不做批量判断）：')
    for w, s in removed_comma[:60]:
        print(f'      {w:<26} {s!r}')
    if len(removed_comma) > 60:
        print(f'      … 还有 {len(removed_comma) - 60} 条')
    print()


def _collect():
    """把逗号/分号串收集成 (word, form, members, 形状列表)。"""
    rows = []
    for word, src, s, _mtype in iter_morph_rows():
        if ',' not in s and ';' not in s:
            continue
        members, _sep = split_members(s)
        if len(members) < 2:
            continue
        shapes = [member_shape(m) for m in members]
        rows.append((word, s, members, shapes))
    return rows


def section_f():
    """F. 分桶 + 候选判据比误伤（铁律 53 + 铁律 44）

    B 节已经证明「逗号串」不止一种东西，这一节把它分成三桶，
    并对**每一桶**分别问「该保什么、该丢什么」。
    """
    print('=' * 74)
    print('F. 分桶与候选判据：每一桶分别问「保什么 / 丢什么」')
    print('=' * 74)

    rows = _collect()
    n = len(rows)

    def kind(shapes):
        s = set(shapes)
        if s <= {'affix', 'pie'}:
            return 'F1 全是词缀/PIE 形式'
        if 'plain' in s or 'digit' in s:
            if s & {'affix', 'pie'}:
                return 'F2 词缀/PIE + 光秃秃的词（多半混了释义）'
            return 'F3 全是光秃秃的词'
        return 'F4 其它'

    buckets = {}
    for r in rows:
        buckets.setdefault(kind(r[3]), []).append(r)
    print(f'  合计 {n:,} 条：')
    for k in sorted(buckets):
        print(f'      {k:<44} {len(buckets[k]):>5,}  ({len(buckets[k]) / n * 100:.1f}%)')

    # ---- F2：混了释义的那桶，是「多字」还是「单字」 ----
    f2 = buckets.get('F2 词缀/PIE + 光秃秃的词（多半混了释义）', [])
    multi = 0
    single = 0
    single_examples = []
    for word, s, members, shapes in f2:
        plain_multi = any((' ' in m) for m, sh in zip(members, shapes) if sh == 'plain')
        if plain_multi:
            multi += 1
        else:
            single += 1
        for m, sh in zip(members, shapes):
            if sh == 'plain':
                single_examples.append((word, s, m, ' ' in m))
    print(f'\n  F2 内部：含「多字」释义成员的 {multi:,} 条 / 全是「单字」成员的 {single:,} 条')
    print('  F2 里所有 plain 成员（单字的逐条列出，这些是判据的真正难点）：')
    seen = set()
    for word, s, m, has_space in single_examples:
        key = (m, has_space)
        if key in seen:
            continue
        seen.add(key)
        tag = '多字' if has_space else '单字'
        print(f'      [{tag}] {m!r:<34} 例：{word} → {s!r}')

    # ---- F3：全是光秃秃的词 ----
    f3 = buckets.get('F3 全是光秃秃的词', [])
    print(f'\n  F3（{len(f3)} 条）逐条列出 —— 语言码和真形式混在这里：')
    for word, s, members, _sh in f3:
        print(f'      {word:<24} {s!r:<46} → {members}')

    # ---- 候选判据比误伤 ----
    print('\n  --- 候选判据（在 F1 那桶「不该被伤」的上量）---')
    f1 = buckets.get('F1 全是词缀/PIE 形式', [])
    # 判据 X：只保留「以 - 开头或结尾 / 含 *」的成员
    x_hurt = 0
    x_examples = []
    for word, s, members, _sh in f1:
        keep = [m for m in members if m.startswith('-') or m.endswith('-') or '*' in m]
        if len(keep) < len(members):
            x_hurt += 1
            if len(x_examples) < 15:
                x_examples.append((word, s, members, keep))
    print(f'  判据 X「只留连字符/星号形态」会削掉成员的 : {x_hurt:,} / {len(f1):,} 条')
    for word, s, members, keep in x_examples:
        print(f'      {word:<20} {s!r:<40} 削后 {keep}')

    # 判据 Y：只丢「含空白」的成员
    y_hurt = 0
    for _w, s, members, _sh in rows:
        keep = [m for m in members if ' ' not in m]
        if len(keep) < len(members):
            y_hurt += 1
    print(f'  判据 Y「只丢含空白的成员」会削掉成员的   : {y_hurt:,} / {n:,} 条')
    print()


def _keep_members(members):
    """候选规则：逐成员只留「像词素书写形式」的 —— 以 `-` 开头/结尾，或含 `*`。

    ⚠️ 这正是 V11.55 `_is_gloss_morph_form` 第 ③ 条那个「词缀形态」测试的**取反**：
       同一套形态概念，不新造判据（铁律 1）。
    """
    return [m for m in members if m.startswith('-') or m.endswith('-') or '*' in m]


def _apply_rule(s):
    """候选规则整体：逗号/分号 → 切成员 → 逐成员筛 → `/` 归一。返回 None = 整条剔。"""
    if ',' not in s and ';' not in s:
        return s
    members, _sep = split_members(s)
    if len(members) < 2:
        return s
    keep = _keep_members(members)
    if not keep:
        return None
    return '/'.join(keep)


def section_g():
    """G. 候选规则全表模拟：削掉多少、剔掉多少、报数用得上多少。"""
    print('=' * 74)
    print('G. 候选规则全表模拟（削成员 → `/` 归一 → 一条不剩就剔）')
    print('=' * 74)

    total = 0
    n_sep = 0            # 含逗号/分号
    n_trimmed = 0        # 成员被削过
    n_dropped = 0        # 整条被剔
    n_members_before = 0
    n_members_after = 0
    words_trimmed = set()
    words_dropped = set()
    # 整源静默：按 (word, source) 统计「这个 source 一条词素都不剩」
    src_forms = {}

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
        out_forms = []
        for m in morphs:
            if not (isinstance(m, dict) and m.get('type') in MORPHEME_TYPES):
                continue
            s = _survived(m.get('form'))
            if s is None:
                continue
            total += 1
            after = _apply_rule(s)
            if ',' in s or ';' in s:
                n_sep += 1
                members, _sep = split_members(s)
                n_members_before += len(members)
                if after is None:
                    n_dropped += 1
                    words_dropped.add((r['word'] or '').lower())
                else:
                    k = len(_keep_members(members))
                    n_members_after += k
                    if k < len(members):
                        n_trimmed += 1
                        words_trimmed.add((r['word'] or '').lower())
                    out_forms.append(after)
            else:
                out_forms.append(s)
        if out_forms:
            src_forms.setdefault((r['word'] or '').lower(), set()).add(r['source'])
    conn.close()

    print(f'  活着的真词素总数               : {total:,}')
    print(f'  含逗号/分号的（本版靶子）      : {n_sep:,}')
    print(f'  成员被削过的                   : {n_trimmed:,}')
    print(f'  整条被剔的（一个成员都不剩）   : {n_dropped:,}')
    print(f'  受影响的词（被削 / 被剔）      : {len(words_trimmed):,} / {len(words_dropped):,}')
    print(f'  成员总数 前 → 后               : {n_members_before:,} → {n_members_after:,}'
          f'  （丢掉 {n_members_before - n_members_after:,} 个）')
    print()
    print(f'  ⚠️ 报数用：丢掉的成员 {n_members_before - n_members_after:,} 个、'
          f'整条剔 {n_dropped:,} 条 —— 写进总纲第 9 条（铁律 2：隐藏必须报数）')
    print()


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
    """H. 真机渲染前后对比（**定向样本**）

    ⚠️ 不许用固定 120 词抽样：V11.55 实测那批抽样**一个都没碰到**目标数据，
       `0 → 0` 看着像什么都没改（铁律 54）。这里从全表捞出真受影响的词。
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

    # 定向样本：全表扫一遍，捞「有逗号/分号 form」的词
    hit = []
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    for w, src, s, _t in iter_morph_rows():
        if ',' in s or ';' in s:
            hit.append((w or '').lower())
    conn.close()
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
    comma_before = comma_after = 0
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
        comma_before += sum(l.count(',') for l in bl if ' 词素：' in l)
        comma_after += sum(l.count(',') for l in al if ' 词素：' in l)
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
    print(f'  词素行里的逗号 {comma_before} → {comma_after}')
    if n_changed == 0:
        print('  ⚠️⚠️ 一个都没变 —— 先怀疑样本没碰到被测对象，或改动没接上')
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='abc', help='要跑哪几节，如 a / b / c / e / f / g / h')
    ap.add_argument('--baseline-root', default=None,
                    help='上一版检出的工作树根（H 节用它跑「改之前」）')
    args = ap.parse_args()
    only = (args.only or 'abc').lower()

    rows = []
    if 'a' in only:
        section_a()
    if 'b' in only:
        rows = section_b()
    if 'c' in only:
        if not rows:
            rows = [(w, s, f, split_members(f)[0], 'comma')
                    for w, s, f, _t in iter_morph_rows() if ',' in f or ';' in f]
        section_c(rows)
    if 'e' in only:
        section_e()
    if 'f' in only:
        section_f()
    if 'g' in only:
        section_g()
    if 'h' in only:
        section_h(args.baseline_root)


if __name__ == '__main__':
    main()
