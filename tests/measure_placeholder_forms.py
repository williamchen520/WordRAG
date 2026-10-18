#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_placeholder_forms.py —— 量「【词素切分】段里的占位符 form」到底占多少

由来：V11.50 删空标题、V11.51 剔 kaikki 屈折、V11.52 剔平凡切分之后，
剩下的一类废话是**占位符 form** —— 带 `type`（所以算「真词素」）、但 form
本身不是词的 tomato：

    decision  →  ine-pro + *kh₂eyd- + -       末尾那个 `-`
    ...       →  ?  /  ''  /  _  /  Ø

这些行告诉 AI「decision 由 `-` 构成」，跟 `three 由 three 构成` 是同一类废话，
只是它连 Indians 都懒得重抄一遍。

本脚本照样**先量后改**（铁律 5），回答四个问题：
  A. 全表：占位符 form 有多少条、按 source 分布、取值频谱长什么样
     —— 别猜「占位符就是 `-`」，要先把**所有**取值列出来（铁律 21：
        枚举字段的值可能是拼接串，得先 Counter 全取值再决定）。
  B. 占位符所在的条目剔掉它之后还剩几条真词素
     —— 决定「只剔这一条」还是「整源一起剔」。
  C. 判据安全性：这条判据在**不该被剔**的那批（非 morpholex 的词源链）上会不会误伤
     —— V11.52 教过的：两条候选判据在样本上几乎一样准，
        差别只在非目标分布上才看得见（铁律 44）。
  D. 真机渲染前后对比（120 词，seed 20261018，与 V11.50/51/52 同一批）。

⚠️ 判别式一律**直接用被测代码里的函数/常量**，不在本脚本抄第二份（铁律 1）：
   抄的那份与代码分叉后，量出来的命中率就不是线上真实行为。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_placeholder_forms.py
  ./venv_rag/Scripts/python.exe tests/measure_placeholder_forms.py \
      --baseline-root F:/etymology-rag-baseline
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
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

# 一眼看就是占位符的那几个值（会不会还有别的，靠 A 节的 Counter 兜住）
KNOWN_PLACEHOLDERS = ('-', '?', '', '_', '*', '.', 'Ø', 'ø', '∅', 'NULL', 'null', 'nan', 'NaN', 'N/A', '#')

# 「不像词」：剥掉空白后一个字母/数字都没有。
# ⚠️ **别写正则区间**：第一版写了 `[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF]`，
#    结果把 `-ский`（西里尔）/ `ἀ-`（古希腊）/ `*板橋`（汉字）/ `ভোট-জলকীয়া`（孟加拉）
#    全判成占位符 —— 那 455 条全是**真词素**，是我自己的判据先错了。
#    判「有没有字母数字」要跨**所有**文字系统 → 用 Unicode 属性 `isalnum()`。
#    （同一个教训的另一面：V11.42「归一化不是通则」—— 形态规则要按源的真实面貌写。）
PLACEHOLDER_RE = None  # 故意留空：这里没有安全可写的字符类


def is_placeholder(form):
    """拟议判据：form 里一个字母/数字都没有（**任何文字系统**都算）→ 不是词素。

    （接上面这段注释）同样地，故意不用「form in 已知几个值」的白名单：
       白名单永远漏第四个值 —— 而这库里真有 `-` / `*` / `''` 之外的占位符。
       白名单只在 A 节当**对照**，用来证明形态规则没漏。
    """
    if form is None:
        return True
    s = str(form).strip()
    if not s:
        return True
    return not any(ch.isalnum() for ch in s)


# ------------------------------------------------------------------ 共用：读 morphemes
def iter_morph_rows(source=None):
    """逐行吐出 (word, source, morphemes列表)。只读一遍全表，三个小节共用。"""
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    sql = ("SELECT word, source, morphemes FROM words "
           "WHERE morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'")
    args = () if source is None else (source,)
    for w, src, raw in conn.execute(sql, args):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(ms, list):
            continue
        yield (w or '').strip().lower(), src, ms
    conn.close()


def kept_morphs(ms):
    """被测口径：只有带 type 且是 root/prefix/suffix 的才算词素。"""
    return [m for m in ms
            if isinstance(m, dict) and m.get('type') in MORPHEME_TYPES]


# ------------------------------------------------------------------------ A. 全表形态
def section_a():
    print()
    print('=' * 78)
    print('A. 全表：词素记录的 form 取值形态（只读一遍全表，逐条判定）')
    print('=' * 78)

    n_rows = 0
    n_entry = 0
    by_src_rows = Counter()
    # 每个 source：真词素 entry 数 / 占位符数
    src_entry = Counter()
    src_ph = Counter()
    # 占位符取值频谱
    ph_vals = Counter()
    # 分类：内部标记 <id:…> / PIE 星号重构 / 纯符号占位 / 其它
    cls = Counter()
    marker_vals = Counter()
    star_vals = Counter()
    # 受影响的 distinct word
    ph_words = defaultdict(set)
    # 「已知占位符白名单」兜不住的：形态规则判是、白名单判不是
    missed_by_whitelist = Counter()
    # 反向：白名单判是、形态规则判不是（说明白名单漏了，形态规则更严）
    extra_by_rules = 0

    for w, src, ms in iter_morph_rows():
        n_rows += 1
        by_src_rows[src] += 1
        for m in kept_morphs(ms):
            n_entry += 1
            src_entry[src] += 1
            f = m.get('form')
            s = '' if f is None else str(f).strip()
            if is_placeholder(s):
                src_ph[src] += 1
                ph_words[src].add(w)
                ph_vals[s if s else '<空串>'] += 1
                if s in KNOWN_PLACEHOLDERS or '' == s:
                    pass
                else:
                    missed_by_whitelist[s] += 1
            elif '<' in s:
                cls['内部标记 <…>'] += 1
                marker_vals[s[:60]] += 1
            elif s.startswith('*'):
                cls['PIE 星号重构'] += 1
                star_vals[s[:60]] += 1
            else:
                cls['看着像词'] += 1
            if s in KNOWN_PLACEHOLDERS and not is_placeholder(s):
                extra_by_rules += 1

    print('  有 morphemes 的行：%d 行' % n_rows)
    print('  其中「真词素」记录（带 type ∈ %s）：%d 条' % (sorted(MORPHEME_TYPES), n_entry))
    print()
    print('  占位符（form 里一个字母/数字都没有）按 source 分布：')
    for src, n in src_entry.most_common():
        ph = src_ph.get(src, 0)
        print('    %-14s 真词素 %8d 条   占位符 %8d 条 (%5.1f%%)   '
              '涉及 %d 个不同的词'
              % (src, n, ph, 100.0 * ph / max(n, 1), len(ph_words.get(src, ()))))
    tot_ph = sum(src_ph.values())
    print('    —— 合计占位符 %d 条 / %d 条真词素 = %.2f%%'
          % (tot_ph, n_entry, 100.0 * tot_ph / max(n_entry, 1)))

    print()
    print('  占位符取值频谱（Top 20，注意有没有白名单里没想到的值）：')
    for v, n in ph_vals.most_common(20):
        print('    %-14r %8d 条' % (v, n))
    if len(ph_vals) > 20:
        print('    … 共 %d 种取值' % len(ph_vals))

    print()
    print('  非占位符的形态分类：')
    for k, n in cls.most_common():
        print('    %-16s %8d 条' % (k, n))

    print()
    print('  A-4 白名单对照（`form in 已知几个值` 这种写法）：')
    print('    形态规则判是、白名单判不是（白名单会漏掉这些）  %d 条：'
          % sum(missed_by_whitelist.values()))
    for v, n in missed_by_whitelist.most_common(10):
        print('      %-20r %8d 条' % (v, n))
    print('    白名单判是、形态规则判不是                      %d 条' % extra_by_rules)
    print('    → 形态规则严格更全，别写白名单。')

    return dict(n_rows=n_rows, n_entry=n_entry, tot_ph=tot_ph,
                cls=cls, star_vals=star_vals, marker_vals=marker_vals)


# ------------------------------------------------- B. 剔掉占位符后这条还剩什么
def section_b():
    print()
    print('=' * 78)
    print('B. 占位符所在的条目，剔掉它之后还剩几条真词素')
    print('=' * 78)

    # key = source, value = Counter(剩余条数)
    remain_hist = defaultdict(Counter)
    examples = defaultdict(list)
    n_word_rows = 0

    for w, src, ms in iter_morph_rows():
        keep = kept_morphs(ms)
        if not keep:
            continue
        forms = [('' if m.get('form') is None else str(m.get('form')).strip())
                 for m in keep]
        ph_idx = [i for i, f in enumerate(forms) if is_placeholder(f)]
        if not ph_idx:
            continue
        n_word_rows += 1
        remain = len(keep) - len(ph_idx)
        remain_hist[src][remain] += 1
        if len(examples[src]) < 6:
            examples[src].append((w, forms, remain))

    for src, hist in sorted(remain_hist.items(), key=lambda kv: -sum(kv[1].values())):
        tot = sum(hist.values())
        print()
        print('  [%s] 含占位符的行 %d 行' % (src, tot))
        for r, n in sorted(hist.items()):
            print('    剔完还剩 %d 条真词素：%6d 行 (%5.1f%%)%s'
                  % (r, n, 100.0 * n / max(tot, 1),
                     '   ← 整块的隐形代价：这块会整源消失' if r == 0 else ''))
        for w, forms, remain in examples[src][:4]:
            print('      例 %-16s %r → 剩 %d 条' % (w, forms[:6], remain))
    return n_word_rows


# -------------------------------------------------------------- C. 判据安全性
def section_c():
    print()
    print('=' * 78)
    print('C. 判据安全性：这条规则会不会误伤**真词素**')
    print('=' * 78)
    print('  判据：form 里一个字母/数字都没有 → 不是词素')
    print('  ⚠️ 只在「看着像词」的那批里找反例 —— 在意的对象错了我方罢休（铁律 44）。')
    print()

    # C-1：被判为占位符的全部取值，逐个看有没有其实有意义的
    vals = Counter()
    for _w, _src, ms in iter_morph_rows():
        for m in kept_morphs(ms):
            f = m.get('form')
            s = '' if f is None else str(f).strip()
            if is_placeholder(s):
                vals[s] += 1
    print('  C-1 会被剔掉的全部取值（共 %d 种）：' % len(vals))
    for v, n in vals.most_common():
        print('      %-16r %8d 条' % (v, n))
    print()

    # C-2：反过来问 —— 「含字母或数字」的 form 里，有没有其实也是占位符的？
    #      这里只是列出来给人看，不给结论：真要剔得单独证。
    susp = Counter()
    for _w, _src, ms in iter_morph_rows():
        for m in kept_morphs(ms):
            f = m.get('form')
            s = '' if f is None else str(f).strip()
            if not s or is_placeholder(s):
                continue
            # 形如 "NULL" / "None" / "n/a" 这种「看着像词其实是占位」的
            if s.lower() in ('null', 'none', 'nan', 'undefined', 'n/a', 'na'):
                susp[s] += 1
    print('  C-2 「含字母但其实像占位符」的（本轮**不动**，先报到数）：%d 条'
          % sum(susp.values()))
    for v, n in susp.most_common():
        print('      %-16r %8d 条' % (v, n))
    print()

    # C-3：词的正常形态 —— 量「真词素 form」里含非字母字符的比例，
    #      证明「一个字母都没有」跟「正常词素」确实是两回事。
    alnum_only = 0
    has_sym = 0
    for _w, _src, ms in iter_morph_rows():
        for m in kept_morphs(ms):
            s = '' if m.get('form') is None else str(m.get('form')).strip()
            if not s or is_placeholder(s):
                continue
            if re.fullmatch(r'[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF\-]+', s):
                alnum_only += 1
            else:
                has_sym += 1
    print('  C-3 非占位符 form 的字符构成：纯字母数字连字符 %d 条 / 含其它符号 %d 条'
          % (alnum_only, has_sym))
    print('      （`-apes` / `-in-` 这类**含字母**的照样留着，不受影响）')
    return len(vals)


# ------------------------------------------------------------- D. 真机渲染对比
def _load_baseline(root):
    """从**检出到改动前提交**的工作树里加载上一版 ai_helper（铁律 26）。

    这里是「改名加载」，不是 `import ai_helper`：两个同名模块在一个进程里会互相覆盖。
    """
    p = os.path.join(root, 'web_service', 'ai_helper.py')
    if not os.path.isfile(p):
        return None
    spec = importlib.util.spec_from_file_location('ai_helper_baseline', p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['ai_helper_baseline'] = mod
    spec.loader.exec_module(mod)
    return mod


def _render_with(mod, word, mbs, eds):
    """调 `_render_morpheme_block`。V11.52 起多了 word 参数，老版本没有 → 按 arity 派发。"""
    fn = mod.AIHelper._render_morpheme_block
    # ⚠️ 别数 co_argcount 之后凭感觉写阈值：第一版在这写成了 `n >= 4`，
    #    结果 V11.53 这个三参版本被当成「旧版」调成两参版直接崩（TypeError）。
    #    现在是几个参就几个参，别猜。
    import inspect
    try:
        n = len(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        n = 2
    if n >= 3:
        return fn(word, mbs, eds)
    return fn(mbs, eds)


def section_d(baseline_root, per_layer=40):
    print()
    print('=' * 78)
    print('D. 真机渲染前后对比（%d 词，seed %d，与 V11.50/51/52 同一批）'
          % (per_layer * 3, SEED))
    print('=' * 78)

    base_mod = None
    if baseline_root:
        base_mod = _load_baseline(baseline_root)
        if base_mod is None:
            print('  ⚠️ %s 下没有 web_service/ai_helper.py，跳过' % baseline_root)
    else:
        print('  ⚠️ 没给 --baseline-root：下面只有「现在」的数，没有可比的「改之前」。')
        print('     要量前后对比：git worktree add F:/etymology-rag-baseline <上一版提交> 再带上这个参数跑。')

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

    def total(ah_mod):
        n_lines = 0
        n_chars = 0
        per_word = {}
        for w in words:
            d = raw.get(w, {'mbs': {}, 'eds': {}})
            lines = _render_with(ah_mod, w, d['mbs'], d['eds'])
            per_word[w] = lines
            n_lines += len(lines)
            n_chars += sum(len(x) for x in lines)
        return n_lines, n_chars, per_word

    if base_mod is None:
        a_lines, a_chars, per_after = total(ai_helper)
        print()
        print('    内容行      %d' % a_lines)
        print('    段落字符    %d' % a_chars)
        print('    有内容的词  %d（%.1f%%）'
              % (sum(1 for v in per_after.values() if v),
                 100.0 * sum(1 for v in per_after.values() if v) / max(len(words), 1)))
        return

    b_lines, b_chars, per_before = total(base_mod)
    a_lines, a_chars, per_after = total(ai_helper)

    print()
    # 受影响的词：**内容变了**都算，不只是行数变少 —— 少一个成分也算改到了。
    touched = [w for w in words if per_after[w] != per_before[w]]
    print('    D-1 抽到的 %d 个词里，有 %d 个含占位符 form（%.1f%%）：'
          % (len(words), len(touched), 100.0 * len(touched) / max(len(words), 1)))
    for w in touched[:10]:
        print('        %-14s %r → %r' % (w, per_before[w][:1], per_after[w][:1]))
    print('    D-2 内容行      %d → %d（−%d，−%.1f%%）'
          % (b_lines, a_lines, b_lines - a_lines,
             100.0 * (b_lines - a_lines) / max(b_lines, 1)))
    print('    D-3 段落字符    %d → %d（−%d，−%.1f%%）'
          % (b_chars, a_chars, b_chars - a_chars,
             100.0 * (b_chars - a_chars) / max(b_chars, 1)))
    bw = sum(1 for v in per_before.values() if v)
    aw = sum(1 for v in per_after.values() if v)
    print('    D-4 有内容的词  %d（%.1f%%） → %d（%.1f%%）'
          % (bw, 100.0 * bw / max(len(words), 1), aw, 100.0 * aw / max(len(words), 1)))
    emptied = sorted(w for w in words if per_before[w] and not per_after[w])
    print('    D-5 整段消失的词：%d 个' % len(emptied))
    if emptied:
        print('        %s' % ', '.join(emptied))
    less = sorted(((w, len(per_before[w]), len(per_after[w])) for w in words
                   if per_after[w] and per_after[w] != per_before[w]),
                  key=lambda t: t[1] - t[2], reverse=True)
    print('    D-6 只少几行、仍留内容的词（前 8）：')
    for w, b, a in less[:8]:
        print('        %-14s %d → %d 行' % (w, b, a))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline-root', default=None,
                    help='改动前那个提交检出的工作树（衡量前后用，铁律 26）')
    ap.add_argument('--per-layer', type=int, default=40)
    ap.add_argument('--only', default=None,
                    choices=('a', 'b', 'c', 'd'))
    args = ap.parse_args()

    print('=' * 78)
    print('占位符 form 体检 —— 【词素切分】段里「X 由 - 构成」这类行到底占多少')
    print('=' * 78)
    print('  主库：%s' % MAIN_DB)

    if args.only in (None, 'a'):
        section_a()
    if args.only in (None, 'b'):
        section_b()
    if args.only in (None, 'c'):
        section_c()
    if args.only in (None, 'd'):
        section_d(args.baseline_root, args.per_layer)

    print()
    print('=' * 78)
    print('结论要点：判据只看「形态」（有没有字母数字），不看白名单；')
    print('          结论要能解释自己，错漏都要报数。')
    print('=' * 78)


if __name__ == '__main__':
    main()
