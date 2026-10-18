#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_kaikki_morph.py —— 量「【词素切分】段里那 58 万行 kaikki 数据到底是什么」

由来：V11.50 体检（measure_morpheme_block.py）在修完空标题后留了第 ① 张卡片：
  kaikki 的 `morphemes` 列其实是**屈折形式**（`happy → Happys`、`take → takes`），
  占比 25.0%。也就是说 prompt 里写着「词素切分」，喂给 AI 的却是变位表。

本脚本先量三件事，再决定是「删」「改名」还是「留」：

  A. 全表形态：`words.morphemes` 各 source 的条目到底长什么样。
     判别式候选 = **条目带 `type`（root/prefix/suffix）→ 真词素；
     只有 `form` + `tags` 没有 `type` → 屈折 / 异体形式**。
     要量的是：这条判别式在三个 source 上是不是 100% 干净，
     （若 kaikki 里有 3% 带 type，那就不能整源剔，得逐条筛）。
  B. 真机渲染：120 词（seed 20261018，与 V11.50 同一批）里，
     【词素切分】的行来自 kaikki / 真词素各多少，多少词**只有 kaikki**。
  C. 影响面：按候选判别式过滤后重渲染，多少词会整段消失（→ 如实报缺失）、
     prompt 掉多少字。
  D. 冗余度：kaikki 那些形式，ecdict 的 `inflections` 表是不是**已经给过一遍**
     （`dictionary → dictionaries` 两边都有）——
     若是，则「同一概念两份存储」，该剔的是 kaikki（铁律 1），
     不是再给它开一段【屈折形式】（那就成了第二份）。
  E. 顺手卡片：真词素里的**平凡切分**（单词素且 form == 词本身，如 `alf → alf`）
     与占位符 form（`-`、`-er<id:occupation>`）各占多少。

口径：B/C 一律复用 `AIHelper._render_morpheme_block` 这个纯函数，
     脚本**不另造一套渲染逻辑**（否则量出来的行数不是线上那几行）。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_kaikki_morph.py
  ./venv_rag/Scripts/python.exe tests/measure_kaikki_morph.py --skip-a --per-layer 30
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
ECDICT_DB = os.path.join(DATA, 'ecdict.db')

# 判别式直接引用被测代码里的常量 —— 脚本里再写一份清单必然分叉（铁律 1）。
PROPOSED_TYPES = ai_helper.MORPHEME_TYPES

KAIKKI = 'kaikki'


# ------------------------------------------------------- A. 全表形态（逐条扫描）
def section_a():
    print()
    print('=' * 78)
    print('A. words.morphemes 逐条形态（全表扫描）')
    print('=' * 78)

    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    rows = Counter()          # source -> 有 morphemes 的行数
    entries = Counter()       # source -> 条目数
    with_type = Counter()     # source -> 带 type 的条目数
    type_vals = Counter()     # (source, type) -> n
    no_type = Counter()       # source -> 不带 type 的条目数
    tag_vals = Counter()      # (source, tag) -> n
    src_in_kaikki_with_type = []
    src_notype_other = []     # 非 kaikki 源里竟然没 type 的条目（判别式若用它就有误伤）

    for w, src, raw in conn.execute(
            "SELECT word, source, morphemes FROM words "
            "WHERE morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        s = src or '?'
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(ms, list) or not ms:
            continue
        rows[s] += 1
        for m in ms:
            if not isinstance(m, dict):
                continue
            entries[s] += 1
            t = m.get('type')
            if t:
                with_type[s] += 1
                type_vals[(s, t)] += 1
                if s == KAIKKI and len(src_in_kaikki_with_type) < 5:
                    src_in_kaikki_with_type.append((w, t, m.get('form')))
            else:
                no_type[s] += 1
                if s != KAIKKI and len(src_notype_other) < 5:
                    src_notype_other.append((w, s, m.get('form')))
            for tag in (m.get('tags') or []):
                tag_vals[(s, tag)] += 1
    conn.close()

    print('  每个 source 的条目构成：')
    for s in sorted(entries, key=lambda k: -entries[k]):
        tot = entries[s]
        wt = with_type[s]
        print('    %-14s 行 %-7d 条目 %-8d 带type %-8d（%.2f%%） 无type %-8d（%.2f%%）'
              % (s, rows[s], tot, wt, 100.0 * wt / max(tot, 1),
                 no_type[s], 100.0 * no_type[s] / max(tot, 1)))
    print()
    print('    type 取值分布：')
    for (s, t), n in sorted(type_vals.items(), key=lambda x: -x[1]):
        print('        %-14s %-8s %d' % (s, t, n))
    if src_in_kaikki_with_type:
        print('    ⚠️ kaikki 里也带 type 的条目（判别式按条目筛时会留住它们）：')
        for w, t, f in src_in_kaikki_with_type:
            print('        %-14s type=%-8s form=%s' % (w, t, f))
    else:
        print('    · kaikki 里**一条**带 type 的都没有（0 条）→ 整源剔与逐条筛等价')
    if src_notype_other:
        print('    ⚠️ 非 kaikki 源里竟然有无 type 的条目（会被判别式误伤）：')
        for w, s, f in src_notype_other:
            print('        %-14s src=%-12s form=%s' % (w, s, f))
    else:
        print('    · morpholex / etymology_db 里**一条**无 type 的都没有 → 判别式零误伤')

    print()
    print('    kaikki 的 tags（前 12）：')
    for (s, tag), n in sorted(tag_vals.items(), key=lambda x: -x[1])[:12]:
        if s == KAIKKI:
            print('        %-16s %d' % (tag, n))
    return entries, with_type


# ------------------------------------------------------------- B/C. 真机 + 影响面
def load_baseline(path):
    """加载**上一版**的 ai_helper（从 git worktree 检出）。

    铁律 26：核对「上一版是多少」必须检出上一版再跑，
    在工作副本上做减法是假的（工作副本里的被测函数已经被本版改过了）。
    """
    import importlib.util
    p = os.path.join(path, 'web_service', 'ai_helper.py')
    if not os.path.exists(p):
        return None
    saved = list(sys.path)
    sys.path.insert(0, os.path.join(path, 'web_service'))
    try:
        spec = importlib.util.spec_from_file_location('ai_helper_baseline', p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception as e:
        print('  !! 上一版 ai_helper 加载失败：%s' % e)
        return None
    finally:
        sys.path[:] = saved


def _per_source_lines(ah, word, mbs, eds):
    """按 source 拆开各渲染几行，**直接问两个版本的被测纯函数**。

    口径一致的关键：脚本不另写渲染逻辑 ——
    「改之前」问 baseline 模块的 `_render_morpheme_block`（它内部不筛 type），
    「改之后」问当前模块的同名函数（它内部自己筛）。

    ⚠️ 签名按版本分发：V11.51 是 `(mbs, eds)`，V11.52 起是 `(word, mbs, eds)`
    （多了查询词，用来剔 `three → three` 那种平凡切分）。
    **本脚本记录的 93→80 / 285→204 是 V11.51 当时的数**；现在再跑，
    「改之后」那一侧会连 V11.52 的平凡切分一起剔，数字会更小 —— 那是对的，
    两个版本叠在一起才是线上真实行为。
    """
    render = ah.AIHelper._render_morpheme_block
    try:
        nargs = len(inspect.signature(render).parameters)
    except (TypeError, ValueError):
        nargs = 2
    if nargs >= 3:
        out = {}
        for src, mlist in (mbs or {}).items():
            out[src] = render(word, {src: mlist}, {})
        for src, ed in (eds or {}).items():
            out[src] = out.get(src, []) + render(word, {}, {src: ed})
        return out
    out = {}
    for src, mlist in (mbs or {}).items():
        out[src] = render({src: mlist}, {})
    for src, ed in (eds or {}).items():
        out[src] = out.get(src, []) + render({}, {src: ed})
    return out


def section_bc(helper, base_mod, words):
    print()
    print('=' * 78)
    print('B/C. 真机渲染：改之前 vs 改之后（%d 词，seed %d）' % (len(words), SEED))
    print('=' * 78)

    if base_mod is None:
        print('  !! 没给 --baseline-root，量不出「改之前」，只能出绝对值。')
        print('     用法：git worktree add F:/etymology-rag-baseline <上一版哈希>')
        print('          ./venv_rag/Scripts/python.exe tests/measure_kaikki_morph.py'
              ' --baseline-root F:/etymology-rag-baseline')

    # 上一版的 AIHelper 实例：只用来跑 build_context（info 是纯数据，两边共用），
    # 这样 120 个词的 query_word_info 只跑一次，不用两边各查一遍库。
    base_helper = base_mod.AIHelper(db_path=MAIN_DB) if base_mod else None
    # 两个版本的总纲文本（一次性输出，与词数无关，单独报）
    global RULE_BEFORE, RULE_AFTER
    RULE_AFTER = ai_helper.DEEP_ANALYSIS_RULE_V115
    RULE_BEFORE = (base_mod.DEEP_ANALYSIS_RULE_V115 if base_mod else RULE_AFTER)

    n = 0
    before_words = after_words = 0
    before_lines = after_lines = 0
    kaikki_lines = real_lines = 0
    before_chars = after_chars = 0
    ctx_before = ctx_after = 0
    only_kaikki = 0
    examples = []
    still = []

    for w in words:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        n += 1
        md = info.get('metadata', {}) or {}
        mbs = md.get('morphemes_by_source') or {}
        eds = md.get('etymology_detail_by_source') or {}

        if base_helper is not None:
            before = _per_source_lines(base_mod, w, mbs, eds)
            b_all = [l for ls in before.values() for l in ls]
            before_lines += len(b_all)
            before_chars += sum(len(l) for l in b_all)
            for src, ls in before.items():
                if src == KAIKKI:
                    kaikki_lines += len(ls)
                else:
                    real_lines += len(ls)
            before_words += 1 if b_all else 0
            # ⚠️ 总纲是**每个 context 都会打一份**的，这里把 120 份加总时
            #    会把「总纲变长了多少」也乘 120 倍，那是口径错误：
            #    线上一次问答只打一份总纲，总纲长短与词数无关。
            #    所以分两个口径报：**单词段**（= 总长 − 总纲）与**总纲**本身。
            ctx_before += len(base_helper.build_context(AI_Q, [w], [info])) - len(RULE_BEFORE)

        after = _per_source_lines(ai_helper, w, mbs, eds)
        a_all = [l for ls in after.values() for l in ls]
        after_lines += len(a_all)
        after_chars += sum(len(l) for l in a_all)
        ctx_after += len(helper.build_context(AI_Q, [w], [info])) - len(RULE_AFTER)

        if a_all:
            after_words += 1
            if len(still) < 8:
                still.append((w, a_all[0][:56]))
        if base_helper is not None and b_all and not a_all:
            only_kaikki += 1
            if len(examples) < 8:
                examples.append((w, b_all[0][:64]))

    print('  抽样 %d 个词：' % n)
    if base_helper is not None:
        print('    B-1 改之前【词素切分】有内容的词：      %d 个（%.1f%%）'
              % (before_words, 100.0 * before_words / max(n, 1)))
        print('    B-2 那些内容行里 来自 kaikki：          %d 行（%.1f%%）'
              % (kaikki_lines, 100.0 * kaikki_lines / max(before_lines, 1)))
        print('                       来自真词素源：      %d 行（%.1f%%）'
              % (real_lines, 100.0 * real_lines / max(before_lines, 1)))
        print('    B-3 内容是「只有 kaikki」的词：          %d 个'
              '（这些词改后会**整段消失**，靠 V11.50 的空标题守卫如实报缺失）'
              % only_kaikki)
        print('        例：')
        for w, l in examples:
            print('        %-14s %s' % (w, l))
        print()
        print('    C-1 改之后还有内容的词：                %d 个（%.1f%%）'
              '（−%d 个，即 %.1f%% 的词不再被喂假词素）'
              % (after_words, 100.0 * after_words / max(n, 1),
                 before_words - after_words,
                 100.0 * (before_words - after_words) / max(before_words, 1)))
        print('    C-2 内容行：%d → %d 行（−%d，−%.1f%%）'
              % (before_lines, after_lines, before_lines - after_lines,
                 100.0 * (before_lines - after_lines) / max(before_lines, 1)))
        print('    C-3 段落字符：%d → %d（−%d，−%.1f%%）'
              % (before_chars, after_chars, before_chars - after_chars,
                 100.0 * (before_chars - after_chars) / max(before_chars, 1)))
        print('    C-4 单词段总长（120 份，已扣掉总纲）：%d → %d（−%d，−%.2f%%）'
              % (ctx_before, ctx_after, ctx_before - ctx_after,
                 100.0 * (ctx_before - ctx_after) / max(ctx_before, 1)))
        dg = len(RULE_AFTER) - len(RULE_BEFORE)
        print('    C-5 总纲本身：%d → %d 字符（%+d，一次性、与词数无关）'
              % (len(RULE_BEFORE), len(RULE_AFTER), dg))
        print('    C-6 **单个词的真实收支**：总纲 %+d，词素段 %+d → 净 %+d 字符'
              % (dg, -(before_chars - after_chars) // max(n, 1),
                 dg - (before_chars - after_chars) // max(n, 1)))
    else:
        print('    C-1 【词素切分】有内容的词：            %d 个（%.1f%%）'
              % (after_words, 100.0 * after_words / max(n, 1)))
        print('    C-2 内容行 %d 行 / %d 字符' % (after_lines, after_chars))
        print('    C-4 单词段总长（120 份，已扣掉总纲）%d 字符' % ctx_after)
    print('    · 改之后仍留存的（守卫正向夹具来源）：')
    for w, l in still:
        print('        %-14s %s' % (w, l))
    return n, before_words, after_words, only_kaikki


# ------------------------------------------------- D. kaikki 形式 vs ecdict 屈折
def section_d(helper, words):
    print()
    print('=' * 78)
    print('D. kaikki 那些形式，ecdict 是不是已经给过一遍了')
    print('=' * 78)

    if not os.path.exists(ECDICT_DB):
        print('  !! ecdict.db 不在，D 节跳过')
        return
    try:
        import ecdict as _ec
    except ImportError:
        print('  !! ecdict 模块导入不了，D 节跳过')
        return

    n = 0
    with_kaikki = 0
    k_forms = 0
    covered = 0
    ec_forms = 0
    ec_has_any = 0
    both = 0
    samples = []

    for w in words:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        n += 1
        mbs = (info.get('metadata', {}) or {}).get('morphemes_by_source') or {}
        kk = mbs.get(KAIKKI) or []
        kset = set()
        for m in kk:
            f = (m.get('form') or '').strip().lower() if isinstance(m, dict) else ''
            if f:
                kset.add(f)
        if kset:
            with_kaikki += 1

        r = _ec.get_reference(w)
        d = r.get('data', r) if isinstance(r, dict) else {}
        infl = d.get('infl') or {}
        eset = set()
        for it in (infl.get('as_lemma') or []):
            f = (it.get('form') or '').strip().lower()
            if f:
                eset.add(f)
        if eset:
            ec_has_any += 1
        ec_forms += len(eset)
        k_forms += len(kset)
        inter = kset & eset
        covered += len(inter)
        if kset and eset:
            both += 1
        if kset and len(samples) < 8:
            samples.append((w, sorted(kset)[:4], sorted(eset)[:4], sorted(inter)))

    print('  抽样 %d 个词：' % n)
    print('    D-1 有 kaikki 形式的词：                %d 个（%.1f%%），共 %d 个不同形式'
          % (with_kaikki, 100.0 * with_kaikki / max(n, 1), k_forms))
    print('    D-2 ecdict 有屈折表的词：               %d 个（%.1f%%），共 %d 个形式'
          % (ec_has_any, 100.0 * ec_has_any / max(n, 1), ec_forms))
    print('    D-3 kaikki 形式里 ecdict 也给了的：      %d / %d（%.1f%%）'
          % (covered, k_forms, 100.0 * covered / max(k_forms, 1)))
    print('    D-4 两边都有的词：                      %d 个 → 屈折形式这个概念'
          '在【补充数据】里已有 ecdict 一份（还带中文标签）' % both)
    print()
    print('    · 逐词对照（kaikki / ecdict / 交集）：')
    for w, k, e, i in samples:
        print('        %-12s k=%s' % (w, k))
        print('        %-12s e=%s' % ('', e))
        print('        %-12s ∩=%s' % ('', i))
    return n, k_forms, covered


# ------------------------------------ D-5 没被 ecdict 覆盖的那些形式，是宝还是噪声
def section_d5(helper, words):
    """D-3 说 63.5% 的 kaikki 形式 ecdict 没有。

    ⚠️ 这个数字**不能直接当成「必须保留」的证据**：
       `told → tolds`、`likely → likelys`、`three → free/t'ree/thre` 这类
       形式 ecdict 也没有，但**根本不是因为它们有价值**。
    所以逐个形式按 tag 分类，量清楚「没被覆盖的」里有多少是：
      · 平凡屈折（就是词 + s / es / ed / ing，AI 不需要数据库也知道）
      · 异体拼写（alternative / obsolete / archaic，ecdict 确实没有）
      · 其它
    """
    print()
    print('-' * 78)
    print('D-5 那 63.5% 没被 ecdict 覆盖的形式，到底是宝还是噪声（逐个形式分类）')
    print('-' * 78)

    try:
        import ecdict as _ec
    except ImportError:
        print('  !! ecdict 模块导入不了，D-5 节跳过')
        return

    INFLECT_TAGS = {'plural', 'singular', 'past', 'present', 'participle',
                    'third-person', 'comparative', 'superlative'}
    ALT_TAGS = {'alternative', 'obsolete', 'archaic', 'canonical',
                'misspelling', 'pronunciation-spelling'}

    kind = Counter()
    kind_uncovered = Counter()
    trivial = 0
    trivial_uncovered = 0
    total_forms = 0
    junk_samples = []

    for w in words:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        mbs = (info.get('metadata', {}) or {}).get('morphemes_by_source') or {}
        r = _ec.get_reference(w)
        d = r.get('data', r) if isinstance(r, dict) else {}
        eset = set()
        for it in ((d.get('infl') or {}).get('as_lemma') or []):
            f = (it.get('form') or '').strip().lower()
            if f:
                eset.add(f)

        lw = w.lower()
        for m in (mbs.get(KAIKKI) or []):
            if not isinstance(m, dict):
                continue
            f = (m.get('form') or '').strip()
            if not f:
                continue
            total_forms += 1
            tags = set(m.get('tags') or [])
            if tags & INFLECT_TAGS:
                k = '屈折（plural/past/participle/…）'
            elif tags & ALT_TAGS:
                k = '异体拼写（alternative/obsolete/…）'
            else:
                k = '其它（tag=%s）' % (sorted(tags)[:2] or '无')
            kind[k] += 1
            fl = f.lower()
            is_trivial = (fl == lw + 's' or fl == lw + 'es' or fl == lw + 'ed'
                          or fl == lw + 'ing' or fl == lw)
            if is_trivial:
                trivial += 1
            if fl not in eset:
                kind_uncovered[k] += 1
                if is_trivial:
                    trivial_uncovered += 1
                elif len(junk_samples) < 10:
                    junk_samples.append((w, f, sorted(tags)[:3]))

    print('  逐个形式（共 %d 个）按 tag 分类：' % total_forms)
    for k, c in kind.most_common():
        un = kind_uncovered.get(k, 0)
        print('    %-32s %4d 个   其中 ecdict 没有 %4d 个（%.1f%%）'
              % (k, c, un, 100.0 * un / max(c, 1)))
    print()
    print('    平凡形式（== 词 / 词+s / 词+es / 词+ed / 词+ing）：%d / %d（%.1f%%）'
          % (trivial, total_forms, 100.0 * trivial / max(total_forms, 1)))
    print('    → 这 %.1f%% 无论 ecdict 有没有，AI 都不需要数据库也知道。'
          % (100.0 * trivial / max(total_forms, 1)))
    uncov = sum(kind_uncovered.values())
    print('    未被 ecdict 覆盖的形式：%d 个，其中平凡的 %d 个（%.1f%%）'
          % (uncov, trivial_uncovered,
             100.0 * trivial_uncovered / max(uncov, 1)))
    if junk_samples:
        print('    · 剩下那些「非平凡且 ecdict 没有」的（真可能被剔掉的东西）：')
        for w, f, tg in junk_samples:
            print('        %-14s → %-22s tag=%s' % (w, f, tg))


# ------------------------------------------------------- E. 真词素里的平凡 / 占位
def section_e():
    print()
    print('=' * 78)
    print('E. 顺手卡片：留下来的真词素里，有多少是「平凡切分」或占位符')
    print('=' * 78)

    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    tot = Counter()
    trivial = Counter()      # 单词素且 form.lower() == word.lower()
    single = Counter()       # 只有一个条目
    holder = 0               # form 是 `-` 之类占位符
    markup = 0               # form 里含 `<id:` 这类内部标记
    mark_samples = []
    seen = set()

    for w, src, raw in conn.execute(
            "SELECT word, source, morphemes FROM words "
            "WHERE morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        s = src or '?'
        if s == KAIKKI:
            continue
        if (w, s) in seen:
            continue
        seen.add((w, s))
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(ms, list) or not ms:
            continue
        keep = [m for m in ms if isinstance(m, dict) and m.get('type') in PROPOSED_TYPES]
        if not keep:
            continue
        tot[s] += 1
        forms = [(m.get('form') or '').strip() for m in keep]
        if len(keep) == 1:
            single[s] += 1
            if forms[0].lower() == (w or '').strip().lower():
                trivial[s] += 1
        for f in forms:
            if f in ('-', '', '?'):
                holder += 1
            if '<id:' in f:
                markup += 1
                if len(mark_samples) < 5:
                    mark_samples.append((w, s, f))
    conn.close()

    print('  逐词去重后，真词素非空的行：')
    for s in sorted(tot, key=lambda k: -tot[k]):
        print('    %-14s %-8d 行   单词素 %-8d（%.1f%%） 其中平凡（== 词本身）%-8d（%.1f%%）'
              % (s, tot[s], single[s], 100.0 * single[s] / max(tot[s], 1),
                 trivial[s], 100.0 * trivial[s] / max(tot[s], 1)))
    print('    form 是占位符（`-` / 空 / `?`）的条目：  %d' % holder)
    print('    form 里带内部标记 `<id:` 的条目：        %d' % markup)
    for w, s, f in mark_samples:
        print('        例：%-16s %-14s %s' % (w, s, f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--per-layer', type=int, default=40,
                    help='每层抽样词数（默认 40 × 3 层 = 120）')
    ap.add_argument('--skip-a', action='store_true', help='跳过全表扫描（A 节）')
    ap.add_argument('--skip-d', action='store_true', help='跳过 ecdict 对照（D 节）')
    ap.add_argument('--baseline-root', default=None,
                    help='上一版的 git worktree 路径（量「改之前」用，见 B/C 节）')
    args = ap.parse_args()

    if not os.path.exists(MAIN_DB):
        print('!! 主库不在：%s' % MAIN_DB)
        return 2

    print('=' * 78)
    print('kaikki 的 morphemes 到底是词素还是屈折形式 —— 先量形态，再决定删/改名/留')
    print('=' * 78)

    if not args.skip_a:
        section_a()

    helper = ai_helper.AIHelper(db_path=MAIN_DB)
    layers = build_sample(args.per_layer)
    words = []
    for name, pick, pool in layers:
        words.extend(pick)
        print('  · %s 池 %d 个，抽 %d 个' % (name, pool, len(pick)))

    base_mod = load_baseline(args.baseline_root) if args.baseline_root else None
    section_bc(helper, base_mod, words)
    if not args.skip_d:
        section_d(helper, words)
        section_d5(helper, words)
    section_e()
    return 0


if __name__ == '__main__':
    sys.exit(main())
