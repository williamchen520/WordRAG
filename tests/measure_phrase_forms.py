#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_phrase_forms.py —— 量「【词素切分】段里形如英文短语的 form」到底占多少

由来：V11.51 剔屈折、V11.52 剔平凡切分、V11.53 剔占位符、V11.54 剥内部标记之后，
剩下的一类废话是**短语型 form** —— 带 `type`、含字母、不含尖括号
（所以前四版的形态规则全都盖不住它），但值是**英文说明文字，不是词素**：

    -bie    → `descriptor-form nominal suffix`     一条英文释义
    -dilol  → `β-adrenoceptor antagonist`          同上
    -andly  → `-andly, -andlike`                   逗号串起来的两个形式

这一行告诉 AI「X 由 `descriptor-form nominal suffix` 构成」，
AI 拿到后要么照抄、要么瞎猜，没有第三条路 —— 跟前四版是同一类问题。

本脚本照样**先量后改**（铁律 5），回答四个问题：
  A. 全表：经过前四版过滤后还活着的 form 里，**带空白**的有多少条、按 source 分布、
     取值频谱 —— 别猜「短语型就是英文释义」，先把**所有**形状列出来（铁律 21）。
  B. 这些值**长什么样**：按「含逗号 / 含空格 / 其它」分桶抽样，逐条给人看。
  C. 判据安全性：候选判据在**不该被剔**的那批上会不会误伤
     —— V11.52 教过：两条候选在目标分布上一样准，差别只在非目标分布上（铁律 44）。
  D. 真机渲染前后对比（120 词，seed 20261018，与 V11.50/51/52/53/54 同一批）。

⚠️ 判别式一律**直接用被测代码里的函数**，不在本脚本抄第二份（铁律 1）。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_phrase_forms.py --only a
  ./venv_rag/Scripts/python.exe tests/measure_phrase_forms.py \
      --baseline-root F:/etymology-rag-baseline --only d
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web_service'))

from console_io import make_console_safe  # noqa: E402

make_console_safe()

import ai_helper  # noqa: E402
from measure_morpheme_block import AI_Q, SEED, build_sample  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')
WS = os.path.join(ROOT, 'web_service')

MORPHEME_TYPES = ai_helper.MORPHEME_TYPES
_clean = ai_helper.AIHelper._clean_morph_form
_usable = ai_helper.AIHelper._usable_morph_form


def _survived(form):
    """经过前四版过滤后还活着的书写形式；被剔掉的返回 None。"""
    if form is None:
        return None
    s = _clean(str(form)).strip()
    if not _usable(s):
        return None
    return s


def iter_morph_rows():
    """逐行扫 words 表，产出 (word, source, 存活的 form, type)。

    ⚠️ 全表 238 万行，逐行 json.loads 会慢 —— 但这是**唯一**能拿到
    「form 与 type 的配对」的办法（morphemes 是一列 JSON，没有独立的表）。
    """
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


def section_a():
    print('=' * 74)
    print('A. 全表：活下来的 form 里带空白的有多少')
    print('=' * 74)

    total = 0
    hit = 0
    by_source = Counter()
    src_total = Counter()
    # 分桶：含逗号 / 只含空格（不含逗号）
    n_comma = 0
    n_space_only = 0
    # 词数（按 word 去重）—— 只用「受影响的行数」会夸大，用户关心的是**多少词受影响**
    words_hit = set()
    examples_comma = []
    examples_space = []
    # 取值频谱：短语型的实际取值重复率低，先看**长度分布**与高频词
    len_hist = Counter()
    token_freq = Counter()

    for word, src, s, mtype in iter_morph_rows():
        total += 1
        src_total[src] += 1
        if ' ' not in s and '\t' not in s:
            continue
        hit += 1
        by_source[src] += 1
        words_hit.add((word or '').lower())
        len_hist[min(len(s) // 10 * 10, 60)] += 1
        if ',' in s:
            n_comma += 1
            if len(examples_comma) < 12:
                examples_comma.append((word, s))
        else:
            n_space_only += 1
            if len(examples_space) < 12:
                examples_space.append((word, s))
        for tk in s.lower().replace(',', ' ').split():
            token_freq[tk] += 1

    print()
    print('  A-1 前四版过滤后活着的真词素：%s 条' % format(total, ','))
    print('  A-2 其中**带空白**的：%s 条（%.2f%%）'
          % (format(hit, ','), 100.0 * hit / max(total, 1)))
    print('  A-3 按 source 分布：')
    for src, n in by_source.most_common():
        print('        %-16s %6s / %8s（%.2f%%）'
              % (src, format(n, ','), format(src_total[src], ','),
                 100.0 * n / max(src_total[src], 1)))
    print('  A-4 受影响的**不同的词**：%s 个' % format(len(words_hit), ','))
    print('  A-5 分桶：含逗号 %s 条 / 只含空格 %s 条'
          % (format(n_comma, ','), format(n_space_only, ',')))
    print('  A-6 长度分布（字符数，按 10 分桶）：')
    for k in sorted(len_hist):
        print('        %3d–%3d  %6s' % (k, k + 9, format(len_hist[k], ',')))
    print('  A-7 高频 token（前 15，看是不是「英文说明文字」）：')
    for tk, n in token_freq.most_common(15):
        print('        %-16s %s' % (tk, format(n, ',')))
    print()
    print('  A-8 含逗号的样本（前 12）：')
    for w, s in examples_comma:
        print('        %-16s %r' % (w, s))
    print('  A-9 只含空格的样本（前 12）：')
    for w, s in examples_space:
        print('        %-16s %r' % (w, s))


def section_b():
    print()
    print('=' * 74)
    print('B. 这些值长什么样：按「像不像词形」分三类')
    print('=' * 74)
    print('  三类：')
    print('    (1) 纯英文说明文字 —— 每个词都是普通英文单词，没有连字符词缀形态')
    print('    (2) 逗号串 —— 多个形式用逗号连起来（`-andly, -andlike`）')
    print('    (3) 有连字符/非拉丁字母的（可能真是词素，只能人眼判）')

    buckets = {'desc': [], 'comma': [], 'other': []}
    for word, src, s, mtype in iter_morph_rows():
        if ' ' not in s and '\t' not in s:
            continue
        toks = [t for t in s.replace(',', ' ').split() if t]
        # 连字符词缀形态：以 - 开头或结尾（`-bie` / `-er` / `pre-`）
        affixy = sum(1 for t in toks if t.startswith('-') or t.endswith('-'))
        if ',' in s:
            buckets['comma'].append((word, s))
        elif affixy == 0:
            buckets['desc'].append((word, s))
        else:
            buckets['other'].append((word, s))

    for name in ('desc', 'comma', 'other'):
        rows = buckets[name]
        print()
        print('  B-%s 「%s」共 %s 条' % (
            {'desc': '1', 'comma': '2', 'other': '3'}[name],
            {'desc': '纯英文说明文字', 'comma': '逗号串',
             'other': '有词缀形态/非拉丁'}[name],
            format(len(rows), ',')))
        for w, s in rows[:15]:
            print('        %-16s %r' % (w, s))


def looks_like_gloss(s):
    """拟议判据（候选 A）：含空白、且**没有任何一个 token 像词缀**、且不含 `*` → 是英文释义。

    反过来的三类**不许**判成释义（B 节量出来的真词素）：
      · `-āx, -ācis`        逗号串，每个 token 都以 `-` 开头 → 多个真词素
      · `*-istaz, *-ōstaz`  含 `*`（PIE 重建形式）
      · `*pel- (fold)`      PIE 词根 + 括号释义（词根是真的，括号里的脏东西留给下一版）
    ⚠️ 判据是**形态**不是词典：不认识「suffix」「singular」这些词，
       只认「这个 token 像不像一个词缀/词根的书写形式」。
    """
    if ' ' not in s and '\t' not in s:
        return False
    if '*' in s:
        return False
    toks = [t for t in s.replace(',', ' ').split() if t]
    if not toks:
        return False
    for t in toks:
        if t.startswith('-') or t.endswith('-'):
            return False
    return True


def section_c():
    print()
    print('=' * 74)
    print('C. 判据安全性：候选 A（形态判据）vs 候选 B（含空白就剔）')
    print('=' * 74)
    print('  候选 A（拟采用）：含空白 + 无一个 token 像词缀 + 不含 `*` → 判为英文释义')
    print('  候选 B（对照）  ：含空白就整条剔掉')
    print()
    print('  ⚠️ V11.52 教过：两条候选在目标分布上一样准，'
          '差别只在**它们波及的好数据**上（铁律 44）。')

    # 关键：看**被判成短语**的那批里，有没有其实能用的词素（误伤）
    n_a = n_b = 0
    b_extra = []
    a_cut = []
    # 候选 A 剔掉后，所在「词 × source」会不会整源静默
    src_forms = defaultdict(lambda: {'a': 0, 'all': 0})
    for word, src, s, mtype in iter_morph_rows():
        key = (word, src)
        src_forms[key]['all'] += 1
        gloss = looks_like_gloss(s)
        blank = (' ' in s or '\t' in s)
        if gloss:
            n_a += 1
            a_cut.append((len(s), word, s))
        else:
            src_forms[key]['a'] += 1
        if blank:
            n_b += 1
            if not gloss:
                b_extra.append((word, s))
    silent_a = sum(1 for v in src_forms.values() if v['a'] == 0 and v['all'] > 0)
    print()
    print('  C-1 候选 A 剔掉的：%s 条' % format(n_a, ','))
    print('  C-2 候选 B 剔掉的：%s 条 → **多毁 %s 条**' % (format(n_b, ','),
                                                          format(n_b - n_a, ',')))
    print('      B 多剔的那批（前 12）全是**真词素**，B 一刀切会把它们连坐：')
    for w, s in b_extra[:12]:
        print('        %-16s %r' % (w, s))
    print('  C-3 候选 A 因此整源静默的「词 × source」：%s 个' % format(silent_a, ','))
    print('  C-4 A 剔掉的最长的几条（人工核对有没有误伤真词素）：')
    for ln, w, s in sorted(a_cut, reverse=True)[:12]:
        print('        %3d 字符  %-16s %r' % (ln, w, s[:90]))
    print('  C-5 A 剔掉的最短/最可疑的几条（有没有把真词素当释义）：')
    for ln, w, s in sorted(a_cut)[:12]:
        print('        %3d 字符  %-16s %r' % (ln, w, s[:90]))
    # C-4 / C-5 只看两端，中间那批（10–40 字符，占 92%）**没被看过** ——
    # 铁律 21：抽样要看全，两端干净不代表中间干净。固定种子抽 30 条。
    import random
    rnd = random.Random(20261019)
    pick = rnd.sample(a_cut, min(30, len(a_cut)))
    print('  C-6 A 剔掉的中段随机 30 条（seed 20261019，逐条人工核对）：')
    for ln, w, s in pick:
        print('        %3d 字符  %-18s %r' % (ln, w, s[:88]))


def _load_baseline(root):
    p = os.path.join(root, 'web_service', 'ai_helper.py')
    if not os.path.exists(p):
        return None
    spec = importlib.util.spec_from_file_location('ai_helper_baseline', p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['ai_helper_baseline'] = mod
    spec.loader.exec_module(mod)
    return mod


def _render_with(mod, word, mbs, eds):
    """上一版 `_render_morpheme_block` 是 (mbs, eds) 两个参，这一版还是两个参 ——
    但**不许凭记忆写**（V11.53 那次就是阈值写错崩的）→ 按名字数派发。"""
    import inspect
    fn = mod.AIHelper._render_morpheme_block
    names = inspect.signature(fn).parameters
    if 'word' in names:
        return fn(word, mbs, eds)
    return fn(mbs, eds)


def section_d(baseline_root, per_layer=40):
    print()
    print('=' * 74)
    print('D. 真机渲染前后对比（%d 词，seed %d，与 V11.50/51/52/53/54 同一批）'
          % (per_layer * 3, SEED))
    print('=' * 74)

    base_mod = None
    if baseline_root:
        base_mod = _load_baseline(baseline_root)
        if base_mod is None:
            print('  ⚠️ %s 下没有 web_service/ai_helper.py，跳过' % baseline_root)
    else:
        print('  ⚠️ 没给 --baseline-root：下面只有「现在」的数，没有可比的「改之前」。')

    tiers = build_sample(per_layer)
    words = [w for _name, pick, _n in tiers for w in pick]
    for name, pick, pool in tiers:
        print('    %s：抽 %d / 池 %d' % (name, len(pick), pool))

    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    qs = ','.join('?' * len(words))
    raw = {}
    for w, src, m, ed in conn.execute(
            'SELECT word, source, morphemes, etymology_detail FROM words '
            'WHERE lower(word) IN (%s)' % qs, words):
        raw.setdefault((w or '').lower(), {'mbs': {}, 'eds': {}})
        try:
            raw[(w or '').lower()]['mbs'][src] = json.loads(m) if m else []
        except (json.JSONDecodeError, TypeError):
            pass
        try:
            raw[(w or '').lower()]['eds'][src] = json.loads(ed) if ed else {}
        except (json.JSONDecodeError, TypeError):
            pass
    conn.close()

    def total(mod):
        n_lines = n_chars = 0
        per_word = {}
        for w in words:
            d = raw.get(w, {'mbs': {}, 'eds': {}})
            lines = _render_with(mod, w, d['mbs'], d['eds'])
            per_word[w] = lines
            n_lines += len(lines)
            n_chars += sum(len(x) for x in lines)
        return n_lines, n_chars, per_word

    if base_mod is None:
        a_lines, a_chars, per_after = total(ai_helper)
        print()
        print('    内容行      %d' % a_lines)
        print('    段落字符    %d' % a_chars)
        print('    有内容的词  %d' % sum(1 for v in per_after.values() if v))
        return

    b_lines, b_chars, per_before = total(base_mod)
    a_lines, a_chars, per_after = total(ai_helper)

    touched = [w for w in words if per_after[w] != per_before[w]]
    print()
    print('    D-1 %d 个词里有 %d 个渲染变了（%.1f%%）：'
          % (len(words), len(touched), 100.0 * len(touched) / max(len(words), 1)))
    for w in touched[:10]:
        print('        %-14s %r' % (w, (per_before[w][:1] or [''])[0].strip()))
        print('        %-14s %r' % ('→', (per_after[w][:1] or [''])[0].strip()))
    emptied = [w for w in words if per_before[w] and not per_after[w]]
    print('    D-2 整段消失的词：%d 个' % len(emptied))
    if emptied:
        print('        %s' % ', '.join(emptied))
    print('    D-3 内容行      %d → %d（%d）' % (b_lines, a_lines, a_lines - b_lines))
    print('    D-4 段落字符    %d → %d（%d，%+.1f%%）'
          % (b_chars, a_chars, a_chars - b_chars,
             100.0 * (a_chars - b_chars) / max(b_chars, 1)))
    print('    D-5 有内容的词  %d → %d'
          % (sum(1 for v in per_before.values() if v),
             sum(1 for v in per_after.values() if v)))
    if len(touched) == 0:
        # ⚠️ 抽样碰不到本版的目标数据 —— D-1..D-5 全是**空转数字**，
        #    看着像「这一版什么都没改」。铁律 31：观测口径必须能碰到被测对象。
        #    补一个**定向样本**：从全表里捞出真受影响的词来量。
        print()
        print('    ⚠️ 120 词抽样**一个都没碰到**本版的目标数据 —— '
              '上面 D-1..D-5 是空转，改看下面的定向样本。')
        targeted = _sample_affected(base_mod, limit=40)
        print()
        print('    D-6 定向样本（全表捞出 %d 个真受影响的词）：' % len(targeted))
        if not targeted:
            print('        ⚠️ 一个都没捞到 —— 判据在真库上没生效')
            return
        ch_before = ch_after = 0
        emptied2 = []
        for w, mbs, eds in targeted:
            bl = _render_with(base_mod, w, mbs, eds)
            al = _render_with(ai_helper, w, mbs, eds)
            ch_before += sum(len(x) for x in bl)
            ch_after += sum(len(x) for x in al)
            if bl and not al:
                emptied2.append(w)
        print('        段落字符    %d → %d（%d，%+.1f%%）'
              % (ch_before, ch_after, ch_after - ch_before,
                 100.0 * (ch_after - ch_before) / max(ch_before, 1)))
        print('        整段消失的词：%d 个 → %s'
              % (len(emptied2), ', '.join(emptied2[:12])))
        for w, mbs, eds in targeted[:6]:
            bl = _render_with(base_mod, w, mbs, eds)
            al = _render_with(ai_helper, w, mbs, eds)
            print('        %-16s %r' % (w, (bl[:1] or [''])[0].strip()[:78]))
            print('        %-16s %r' % ('→', (al[:1] or ['(空)'])[0].strip()[:78]))


def _sample_affected(baseline_mod, limit=40):
    """从全表捞出「本版真受影响」的词（含英文释义 form 的），最多 limit 个。"""
    out = []
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    cur = conn.execute('SELECT word, source, morphemes, etymology_detail '
                       'FROM words WHERE morphemes IS NOT NULL '
                       "AND morphemes != '' AND morphemes != '[]'")
    agg = {}
    for w, src, m, ed in cur:
        try:
            ms = json.loads(m)
        except (json.JSONDecodeError, TypeError):
            continue
        hit = False
        for it in ms:
            if not isinstance(it, dict) or it.get('type') not in MORPHEME_TYPES:
                continue
            c = _survived(it.get('form'))
            if c is not None and looks_like_gloss(c):
                hit = True
                break
        if not hit:
            continue
        d = agg.setdefault(w, {'mbs': {}, 'eds': {}})
        d['mbs'][src] = ms
        try:
            d['eds'][src] = json.loads(ed) if ed else {}
        except (json.JSONDecodeError, TypeError):
            pass
        if len(agg) >= limit:
            break
    conn.close()
    for w, d in agg.items():
        out.append((w, d['mbs'], d['eds']))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='abcd')
    ap.add_argument('--baseline-root', default=None)
    args = ap.parse_args()

    if 'a' in args.only:
        section_a()
    if 'b' in args.only:
        section_b()
    if 'c' in args.only:
        section_c()
    if 'd' in args.only:
        section_d(args.baseline_root)


if __name__ == '__main__':
    main()
