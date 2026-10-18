#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_morpheme_block.py —— 量「【词素切分】这个 prompt 段落到底装了什么」

由来：V11.49 体检（measure_ai_context.py 的 D 节）查出
  D-1 「词素切分（数据库形态学数据）：」标题下**没有任何内容** → 22.5%
  D-2 标题存在、但【数据边界】把「词素切分」当成**已提供**   → 45.8%
本脚本不猜根因，把两列的**真实形态**量出来，好决定是「补内容」还是「删标题」：

  A. 全表扫描：`words.morphemes` / `words.etymology_detail` 两列长什么样
     （非空行数、按 source 分布、entry 的 key 集合、JSON 值的类型）
     —— 若里面其实有内容只是字段名对不上，那应该**补渲染**而不是删标题
     （铁律 5：「库里没有 ≠ 源里没有」）。
  B. 真机渲染：走 `AIHelper.query_word_info` + `build_context`（与线上同一条代码路径），
     量「打了标题但渲染出 0 行」的词数与根因拆分。
  C. 影响面：改判据后 prompt 会掉多少字、多少词会第一次拿到正确的【数据边界】。

口径：B/C 一律走 `build_context()` 的真实输出字符串，不另造一套渲染逻辑。
      A 是直接读 SQL（原始形态分析，不涉及渲染判据）。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_morpheme_block.py
  ./venv_rag/Scripts/python.exe tests/measure_morpheme_block.py --per-layer 60
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web_service'))

from console_io import make_console_safe  # noqa: E402

make_console_safe()

import ai_helper  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')

SEED = 20261018
# 与被测代码共用同一个常量 —— 脚本里再写一份字符串就会分叉（铁律 1）。
HDR = ai_helper.MORPH_BLOCK_HEADER
AI_Q = '帮我深度分析一下这个单词：它的核心含义、常见搭配、使用频率和记忆方法。'


# --------------------------------------------------------------------------- 抽样
def build_sample(per_layer):
    """三层：常用 / 中等 / 生僻。固定 seed，可复现。

    ⚠️ 别用 `cands[:n]` —— 单词表按层拼的，切片会只拿到最好命中的那一层。
    """
    rng = random.Random(SEED)

    zf = {}
    try:
        c = sqlite3.connect(os.path.join(DATA, 'wordfreq.db'))
        for w, z in c.execute('SELECT word, zipf FROM word_zipf'):
            zf[w] = z
        c.close()
    except Exception as e:
        print('  !! wordfreq.db 读不了：%s' % e)

    main = sqlite3.connect(MAIN_DB)
    cands = []
    for (w,) in main.execute('SELECT DISTINCT word FROM words'):
        if not w or not w.isascii() or not w.isalpha():
            continue
        lw = w.lower()
        if 3 <= len(lw) <= 14:
            cands.append(lw)
    cands = sorted(set(cands))
    main.close()

    s1 = [w for w in cands if zf.get(w, 0) >= 5.0]
    s2 = [w for w in cands if 3.5 <= zf.get(w, 0) < 4.5]
    s3 = [w for w in cands if zf.get(w, 0) < 2.0]

    out = []
    for name, pool in (('S1 常用', s1), ('S2 中等', s2), ('S3 生僻', s3)):
        pick = rng.sample(pool, min(per_layer, len(pool))) if pool else []
        out.append((name, pick, len(pool)))
    return out


# ------------------------------------------------------- A. 两列的真实形态（全表）
def section_a(limit_print=6):
    print()
    print('=' * 78)
    print('A. words.morphemes / words.etymology_detail 两列长什么样（全表扫描）')
    print('=' * 78)

    conn = sqlite3.connect(MAIN_DB)
    conn.row_factory = sqlite3.Row

    total = 0
    m_nonempty = 0            # morphemes 列是「非空 JSON 且解出来是真列表」
    m_by_src = Counter()      # 有 morphemes 的行按 source 分布
    m_entry_keys = Counter()  # 每条 entry 的 key 集合（frozenset → 计数）
    m_entry_types = Counter()  # entry 本身的类型
    m_form_empty = 0          # entry 有 form 键但值是空串
    m_len_hist = Counter()

    e_nonempty = 0
    e_by_src = Counter()
    e_keys = Counter()        # etymology_detail 顶层 key 的使用次数
    e_val_types = Counter()

    m_samples, e_samples = [], []

    for row in conn.execute('SELECT word, source, morphemes, etymology_detail FROM words'):
        total += 1
        w, src = row['word'], (row['source'] or '?')

        # ---- morphemes
        raw = row['morphemes']
        if raw:
            try:
                ms = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                ms = None
            if isinstance(ms, list) and ms:
                m_nonempty += 1
                m_by_src[src] += 1
                m_len_hist[min(len(ms), 10)] += 1
                if len(m_samples) < limit_print:
                    m_samples.append((w, src, ms[:3]))
                for m in ms:
                    if isinstance(m, dict):
                        m_entry_keys[frozenset(m.keys())] += 1
                        m_entry_types['dict'] += 1
                        if 'form' in m and not (m.get('form') or ''):
                            m_form_empty += 1
                    else:
                        m_entry_types[type(m).__name__] += 1

        # ---- etymology_detail
        raw = row['etymology_detail']
        if raw:
            try:
                ed = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                ed = None
            if isinstance(ed, dict) and ed:
                e_nonempty += 1
                e_by_src[src] += 1
                for k, v in ed.items():
                    e_keys[k] += 1
                    e_val_types['%s:%s' % (k, type(v).__name__)] += 1
                if len(e_samples) < limit_print:
                    e_samples.append((w, src, ed))
    conn.close()

    print('  A-0  全表 words 行数：%d' % total)
    print()
    print('  A-1  morphemes 列「解出来是非空列表」的行：%d（%.2f%%）'
          % (m_nonempty, 100.0 * m_nonempty / max(total, 1)))
    print('       entry 的 Python 类型：%s'
          % (dict(m_entry_types) if m_entry_types else '（无）'))
    top_keys = m_entry_keys.most_common(5)
    for ks, cnt in top_keys:
        print('       entry key 集合 %-28s × %d' % (sorted(ks), cnt))
    if m_form_empty:
        print('       entry 有 form 键但值是空串：%d 条' % m_form_empty)
    for src, cnt in m_by_src.most_common():
        print('       source %-14s %d 行' % (src, cnt))
    for w, src, ms in m_samples[:3]:
        print('       例：%-14s %-12s %s' % (w, src, json.dumps(ms, ensure_ascii=False)[:110]))

    print()
    print('  A-2  etymology_detail 列「解出来是非空 dict」的行：%d（%.2f%%）'
          % (e_nonempty, 100.0 * e_nonempty / max(total, 1)))
    print('       顶层 key 使用次数（决定渲染能不能出内容）：')
    for k, cnt in e_keys.most_common():
        print('         %-18s × %-8d  值类型 %s'
              % (k, cnt, [t.split(':')[1] for t in e_val_types if t.split(':')[0] == k][:3]))
    for src, cnt in e_by_src.most_common():
        print('       source %-14s %d 行' % (src, cnt))
    for w, src, ed in e_samples[:3]:
        print('       例：%-14s %-12s %s' % (w, src, json.dumps(ed, ensure_ascii=False)[:110]))
    return m_nonempty, e_nonempty, e_keys


# ------------------------------------------------------------- B. 真机渲染的形状
def _parse_block(lines):
    """从 build_context 的输出里抠出「词素切分」段落：标题位置 + 内容行数。

    ⚠️ 内容行的判定 = 标题之后、下一个顶格段落之前的**缩进行**（渲染代码一律以
       两个空格开头），而不是「下一行非空」—— 【数据边界】也是顶格的，
       把边界行当成内容行会得出「标题非空」的假结论。
    """
    hdr_i = -1
    for i, l in enumerate(lines):
        if l.strip() == HDR:
            hdr_i = i
            break
    if hdr_i < 0:
        return None, []
    body = []
    for l in lines[hdr_i + 1:]:
        if not l.strip():
            continue
        if l.startswith('  '):
            body.append(l.strip())
        else:
            break  # 顶格 = 下一段（词源：/ 相关关系…/ 【数据边界】）
    return hdr_i, body


def section_b(helper, words):
    print()
    print('=' * 78)
    print('B. 真机 build_context：「词素切分」段落的实际产出')
    print('=' * 78)

    n = 0
    with_hdr = 0
    no_hdr = 0
    empty_hdr = 0
    fake_present = 0
    ok = 0
    lying_missing = 0
    honest_missing = 0
    reasons = Counter()
    empty_samples = []
    full_samples = []

    for w in words:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        n += 1
        ctx = helper.build_context(AI_Q, [w], [info])
        lines = [l.rstrip() for l in ctx.split('\n')]
        hdr_i, body = _parse_block(lines)

        boundary = ''
        for l in lines:
            if '【数据边界】' in l:
                boundary = l
                break
        listed_missing = '词素切分' in boundary

        if hdr_i is None:
            no_hdr += 1
            # 没打标题 → 边界必须如实写上「词素切分」缺失（否则 AI 以为默认有）
            if listed_missing:
                honest_missing += 1
            else:
                fake_present += 1
            continue

        with_hdr += 1
        if body:
            ok += 1
            if len(full_samples) < 8:
                full_samples.append((w, body[0][:52]))
            # 反向：有内容却被写进缺失 = 另一种撒谎
            if listed_missing:
                lying_missing += 1
        else:
            empty_hdr += 1
            # 有标题但没内容，且边界没列缺失 = 谎报「已提供」
            if not listed_missing:
                fake_present += 1
            # 根因拆分：看这个词的 metadata 到底有什么
            md = info.get('metadata', {}) or {}
            mbs = md.get('morphemes_by_source') or {}
            eds = md.get('etymology_detail_by_source') or {}
            has_m = bool(mbs)
            has_e = bool(eds)
            forms = 0
            for _src, mlist in mbs.items():
                forms += len([m for m in (mlist or [])
                              if isinstance(m, dict) and m.get('form')])
            bits = 0
            for _src, ed in eds.items():
                if isinstance(ed, dict):
                    bits += len([k for k in ('nmorph', 'prs_signature', 'segmentation')
                                 if ed.get(k) is not None and ed.get(k) != ''])
            if not has_m and not has_e:
                reasons['两个容器都是空的（标题却是靠旧判据打出来的）'] += 1
            elif has_m and forms == 0 and has_e and bits == 0:
                reasons['morphemes 无 form 且 etym_detail 无识别键'] += 1
            elif has_m and forms == 0:
                reasons['morphemes 有数据但无 form 键'] += 1
            elif has_e and bits == 0:
                reasons['只有 etymology_detail，且三个识别键全无'] += 1
            else:
                reasons['其它（渲染行被后续顶格行截断？）'] += 1
            if len(empty_samples) < 6:
                empty_samples.append((w, sorted(mbs.keys()), sorted(eds.keys())))

    print('  抽样 %d 个词：' % n)
    print('    B-0 打了「%s」标题：        %d 个（%.1f%%）'
          % (HDR, with_hdr, 100.0 * with_hdr / max(n, 1)))
    print('        没打标题（新判据）：      %d 个（%.1f%%）'
          % (no_hdr, 100.0 * no_hdr / max(n, 1)))
    print('    B-1 标题下**真的有内容行**：  %d 个（%.1f%%）' % (ok, 100.0 * ok / max(n, 1)))
    print('    B-2 标题下**一行内容都没有**：%d 个（%.1f%%）'
          % (empty_hdr, 100.0 * empty_hdr / max(n, 1)))
    for w, mbs, eds in empty_samples:
        print('        例：%-14s morphemes_by_source=%s etym_detail_by_source=%s'
              % (w, mbs or '{}', eds or '{}'))
    print('    · 有内容的词（守卫的正向夹具来源）：')
    for w, first in full_samples:
        print('        %-14s %s' % (w, first))
    print('    B-3 **谎报已提供**（没有内容、边界也没列「词素切分」缺失）：%d 个（%.1f%%）'
          % (fake_present, 100.0 * fake_present / max(n, 1)))
    print('    B-4 没标题、且边界**如实**写了「词素切分」缺失：%d 个（%.1f%%）'
          % (honest_missing, 100.0 * honest_missing / max(n, 1)))
    print('    B-5 反向：有内容却被写成缺失：%d 个（应为 0）' % lying_missing)
    print()
    print('    空标题根因拆分：')
    if reasons:
        for r, c in reasons.most_common():
            print('        %-46s %d' % (r, c))
    else:
        print('        （没有空标题）')
    return n, with_hdr, empty_hdr, fake_present


# ------------------------------------------------------- C. 改判据后的影响面
def section_c(helper, words):
    print()
    print('=' * 78)
    print('C. 若改成「渲染出几行才算有」：prompt 会变成什么样')
    print('=' * 78)

    n = 0
    saved_chars = 0
    lost_hdr = 0
    became_honest = 0
    ctx_len = 0
    for w in words:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        n += 1
        ctx = helper.build_context(AI_Q, [w], [info])
        ctx_len += len(ctx)
        lines = [l.rstrip() for l in ctx.split('\n')]
        hdr_i, _body = _parse_block(lines)

        # 旧判据：容器非空就打标题
        md = info.get('metadata', {}) or {}
        old_flag = bool(md.get('morphemes_by_source') or
                        md.get('etymology_detail_by_source'))
        if old_flag and hdr_i is None:
            lost_hdr += 1
            saved_chars += len(HDR) + 1

        boundary = ''
        for l in lines:
            if '【数据边界】' in l:
                boundary = l
                break
        if hdr_i is None and '词素切分' in boundary:
            became_honest += 1

    print('  抽样 %d 个词，prompt 总长 %d 字符' % (n, ctx_len))
    print('    C-1 旧判据会打、新判据**不打**的空标题：%d 个 → 省 %d 字符（%.2f%%）'
          % (lost_hdr, saved_chars, 100.0 * saved_chars / max(ctx_len, 1)))
    print('    C-2 这 %d 个词的【数据边界】**第一次**如实写上「词素切分」缺失' % became_honest)
    print()
    print('    → 省字符是小事；关键是这 %d 个词不再骗 AI「有词素数据」。' % became_honest)


# ------------------------------------------- D. 被渲染器忽略的键里，装的是不是真内容
def section_d(limit=4):
    """渲染器只认 `nmorph` / `prs_signature` / `segmentation` 三个键（都来自 morpholex）。

    其余 15 个键（kaikki 的模板、etymology_db 的语链、unimorph 的 schema、
    wordnet 的 morphemes 列表）**一条都渲染不出来**。
    但「渲染不出来」≠「没有价值」—— 铁律 5：「库里没有 ≠ 源里没有」。
    本节的唯一目的：判断该**补渲染**还是**删标题**。
    """
    print()
    print('=' * 78)
    print('D. 被忽略的键里装的是不是真内容（决定补渲染还是删标题）')
    print('=' * 78)

    conn = sqlite3.connect(MAIN_DB)
    conn.row_factory = sqlite3.Row
    for src in ('wordnet', 'unimorph', 'etymology_db', 'kaikki'):
        shown = 0
        for row in conn.execute(
                'SELECT word, etymology_detail FROM words '
                'WHERE source = ? AND etymology_detail IS NOT NULL', (src,)):
            try:
                ed = json.loads(row['etymology_detail'])
            except (json.JSONDecodeError, TypeError):
                continue
            if not isinstance(ed, dict) or not ed:
                continue
            keys = [k for k in ed.keys() if k not in ('nmorph', 'prs_signature', 'segmentation')]
            if not keys:
                continue
            print('  %-14s keys=%s' % (src, keys))
            for k in keys[:3]:
                v = ed[k]
                print('      %-20s %s' % (k, json.dumps(v, ensure_ascii=False)[:150]))
            print('      词：%s' % row['word'])
            shown += 1
            if shown >= limit:
                break
        if shown == 0:
            print('  %-14s （没有只含被忽略键的行）' % src)
    conn.close()

    # 光看前几行不能下结论（「等距抽样 ≠ 无偏抽样」的另一面：只看前几行会漏掉长尾）。
    # 逐个源数一遍：被忽略的键里，值**非空**的到底有几行。
    print()
    print('  被忽略的键，值非空的行数（全表，逐源）：')
    conn = sqlite3.connect(MAIN_DB)
    conn.row_factory = sqlite3.Row
    keys_of_interest = {
        'wordnet': ['morphemes'],
        'unimorph': ['unimorph_schemas', 'lemmas', 'inflection_count'],
        'etymology_db': ['etymology_type', 'origin_language', 'origin_forms',
                         'language_chain', 'pie_root', 'pie_roots',
                         'etymology_chain', 'etymology_relations'],
        'kaikki': ['etymology_templates', 'head_templates'],
    }
    for src, keys in keys_of_interest.items():
        total_src = 0
        filled = Counter()
        for row in conn.execute(
                'SELECT etymology_detail FROM words '
                'WHERE source = ? AND etymology_detail IS NOT NULL', (src,)):
            try:
                ed = json.loads(row['etymology_detail'])
            except (json.JSONDecodeError, TypeError):
                continue
            if not isinstance(ed, dict) or not ed:
                continue
            total_src += 1
            for k in keys:
                v = ed.get(k)
                if v in (None, '', [], {}):
                    continue
                filled[k] += 1
        print('    %-14s 有该列的行 %-8d 其中非空：%s'
              % (src, total_src, dict(filled) if filled else '（一个都没有）'))
    conn.close()
    print()
    print('    → 判读：wordnet 的 `morphemes` 若是真切分，则属于「补渲染」；')
    print('      若是别的东西，就属于别的问题，不该在这一项里顺手改。')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--per-layer', type=int, default=40,
                    help='每层抽样词数（默认 40 × 3 层 = 120）')
    ap.add_argument('--skip-a', action='store_true', help='跳过全表扫描（A 节）')
    ap.add_argument('--only-d', action='store_true', help='只跑 D 节')
    args = ap.parse_args()

    if not os.path.exists(MAIN_DB):
        print('!! 主库不在：%s' % MAIN_DB)
        return 2

    print('=' * 78)
    print('【词素切分】段落体检 —— 先量形态，再决定补内容还是删标题')
    print('=' * 78)

    if args.only_d:
        section_d()
        return 0

    if not args.skip_a:
        section_a()

    helper = ai_helper.AIHelper(db_path=MAIN_DB)
    layers = build_sample(args.per_layer)
    words = []
    for name, pick, pool in layers:
        words.extend(pick)
        print('  · %s 池 %d 个，抽 %d 个' % (name, pool, len(pick)))

    section_b(helper, words)
    section_c(helper, words)
    return 0


if __name__ == '__main__':
    sys.exit(main())
