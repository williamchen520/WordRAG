#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_internal_markers.py —— 量「【词素切分】段里的内部标记 form」到底占多少

由来：V11.51 剔 kaikki 屈折、V11.52 剔平凡切分、V11.53 剔占位符之后，
剩下的一类废话是**内部标记 form** —— 带 `type`、含字母（所以形态规则盖不住），
但值是**给程序看的 id，不是给 AI 看的词素**：

    -er<id:occupation>              库内部的「义项级」消歧标记
    grc:-α<id:o-grade>              语言码 + 词根 + 内部 id
    biology（整条释义被拼进 form）   把「释义」当成词素塞进来

跟前三版是同一类问题：这一行告诉 AI「X 由 <id:occupation> 构成」，
AI 拿到后要么照抄、要么瞎猜，没有第三条路。

本脚本照样**先量后改**（铁律 5），回答四个问题：
  A. 全表：带内部标记的 form 有多少条、按 source 分布、**标记种类**频谱
     —— 别猜「内部标记就是 `<id:…>`」，先把**所有**形状列出来（铁律 21）。
  B. 剔掉这些 form 之后，所在条目还剩几条真词素
     —— 决定「只剔这一条」还是「整源一起剔」。
  C. 判据安全性：这条判据在**不该被剔**的那批上会不会误伤
     —— V11.52 教过的：两条候选判据在目标分布上一样准，
        差别只在非目标分布上才看得见（铁律 44）。
  D. 真机渲染前后对比（120 词，seed 20261018，与 V11.50/51/52/53 同一批）。

⚠️ 判别式一律**直接用被测代码里的函数/常量**，不在本脚本抄第二份（铁律 1）。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_internal_markers.py
  ./venv_rag/Scripts/python.exe tests/measure_internal_markers.py \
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

# 形如 <id:xxx> 的尖括号内部标记。先按「能想到的形状」列一份**对照**，
# 真正采用的判据在 ai_helper 里（形态规则，见下）。
ANGLE_MARKER = re.compile(r'<[^>]*>')


def iter_morph_rows():
    """逐行扫 words 表，产出 (word, source, form, type)。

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
                yield r['word'], r['source'], m.get('form'), m.get('type')
    conn.close()


def section_a():
    print('=' * 74)
    print('A. 全表：带内部标记的 form')
    print('=' * 74)

    total = 0
    by_source = Counter()
    # 每种「标记形状」的计数：把形如 <...> 的内容抽成模式
    marker_kinds = Counter()
    marker_examples = defaultdict(list)
    # 语言码前缀（grc: / ine-pro: / la: …）
    lang_prefixed = Counter()
    lang_examples = defaultdict(list)
    # 长得像整句释义的超长 form
    long_forms = []
    # 命中总数
    hit_rows = 0

    for word, src, form, mtype in iter_morph_rows():
        total += 1
        if form is None:
            continue
        s = str(form)
        hit = False

        for mk in ANGLE_MARKER.findall(s):
            hit = True
            # 把 <id:occupation> 归一成 <id:*>；<lang:xx> 归一成 <lang:*>
            if ':' in mk:
                head = mk[1:].split(':', 1)[0]
                pattern = '<%s:*>' % head
            else:
                pattern = '<*>'
            marker_kinds[pattern] += 1
            if len(marker_examples[pattern]) < 3:
                marker_examples[pattern].append(s)

        # 语言码前缀：^([a-z]{2,7}(-[a-z0-9]+)?):  后面还有东西
        m = re.match(r'^([a-z]{2,7}(?:-[a-z0-9]+)*):(.+)$', s)
        if m and m.group(2).strip():
            hit = True
            lang_prefixed[m.group(1)] += 1
            if len(lang_examples[m.group(1)]) < 3:
                lang_examples[m.group(1)].append(s)

        # 超长（>24 字符）且含空格 → 多半是整句释义被拼进 form
        if len(s) > 24 and ' ' in s:
            hit = True
            long_forms.append((word, src, s))

        if hit:
            hit_rows += 1
            by_source[src] += 1

    print('  真词素总条数：%s' % format(total, ','))
    print('  命中内部标记的：%s（%.2f%%）' % (format(hit_rows, ','),
                                       100.0 * hit_rows / total if total else 0.0))
    print()
    print('  A-1 按 source 分布：')
    for src, n in by_source.most_common():
        print('      %-16s %s' % (src, format(n, ',')))
    print()
    print('  A-2 尖括号标记种类（Counter 全取值，铁律 21）：')
    for pat, n in marker_kinds.most_common(20):
        ex = marker_examples[pat][:2]
        print('      %-14s %7s   例：%s' % (pat, format(n, ','), ' | '.join(ex)))
    print()
    print('  A-3 语言码前缀（前 12）：')
    for lang, n in lang_prefixed.most_common(12):
        ex = lang_examples[lang][:2]
        print('      %-10s %7s   例：%s' % (lang, format(n, ','), ' | '.join(ex)))
    print()
    print('  A-4 超长且含空格（疑似整句释义被拼进 form）：共 %s 条' % format(len(long_forms), ','))
    for w, src, s in long_forms[:8]:
        print('      %-14s %-12s %r' % (w, src, s[:70]))
    print()
    return total, hit_rows, marker_kinds, lang_prefixed, long_forms


def _load_baseline(root):
    """从**检出的上一版**加载同名模块（铁律 26：不许在工作副本上做减法当「改之前」）。"""
    path = os.path.join(root, 'web_service', 'ai_helper.py')
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location('ai_helper_baseline', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['ai_helper_baseline'] = mod
    spec.loader.exec_module(mod)
    return mod


def _render_with(mod, word, mbs, eds):
    """调**被测版本**的渲染器。

    ⚠️ 别数 co_argcount 之后凭感觉写阈值：V11.52 把 `_render_morpheme_block`
       从 2 参改成 3 参，写死的阈值一跑就崩。用 `inspect.signature` 按**参数名**派发。
    """
    import inspect
    fn = mod.AIHelper._render_morpheme_block
    names = list(inspect.signature(fn).parameters)
    if 'word' in names:
        return fn(word, mbs, eds)
    return fn(mbs, eds)


def section_b():
    print()
    print('=' * 74)
    print('B. 剥掉 `<…>` 之后变成什么')
    print('=' * 74)

    clean = ai_helper.AIHelper._clean_morph_form
    usable = ai_helper.AIHelper._usable_morph_form

    changed = 0
    total = 0
    dropped = []
    keeps_lang = 0
    residual_bad = []          # 剥完还残留 `<` / `>`（源数据残缺）
    gloss_lost = Counter()     # 被剥掉的**释义性**内容（对照用，不进生产判据）
    words_silent = set()       # 因本改动整源静默的词

    for word, src, form, mtype in iter_morph_rows():
        total += 1
        if form is None:
            continue
        raw = str(form)
        if '<' not in raw:
            continue
        changed += 1
        # 对照：被剥掉的释义性标记（t / gloss / lit / pos）
        # ⚠️ 这份清单只在**测量脚本**里当对照，生产判据是形态规则（见到 `<…>` 就剥），
        #    不认 key —— 清单不会自己长（铁律 47）。
        for head, val in re.findall(r'<(t|gloss|lit|pos):([^<>]*)>', raw):
            gloss_lost[head] += 1
        new = clean(raw)
        if new != raw:
            pass
        if '<' in new or '>' in new:
            residual_bad.append((word, src, raw, new))
        if not usable(new):
            dropped.append((word, src, raw, new))
        elif re.match(r'^[a-z]{2,7}(?:-[a-z0-9]+)*:', new):
            keeps_lang += 1

    print('  真词素总条数：%s' % format(total, ','))
    print('  B-1 带 `<…>`、会被本改动动到的：%s' % format(changed, ','))
    print('  B-2 剥完**变成不可用**被剔掉的：%s' % format(len(dropped), ','))
    for w, s, r, n in dropped[:8]:
        print('        %-14s %-12s %r → %r' % (w, s, r[:44], n))
    print('  B-3 剥完仍带语言码前缀（`la:` / `grc:` / `enm:`…）：%s' % format(keeps_lang, ','))
    print('  B-4 剥完**仍残留** `<` 或 `>`（源数据残缺，按规矩原样保留）：%s'
          % format(len(residual_bad), ','))
    for w, s, r, n in residual_bad[:6]:
        print('        %-14s %-12s %r → %r' % (w, s, r[:44], n))
    print('  B-5 被剥掉的**释义性**内容（主动丢掉的信息，隐藏必须报数）：')
    for k, n in gloss_lost.most_common():
        print('        <%s:…>  %s' % (k, format(n, ',')))
    print('        合计 %s 条' % format(sum(gloss_lost.values()), ','))


def section_c():
    print()
    print('=' * 74)
    print('C. 判据安全性：两个候选各误伤多少')
    print('=' * 74)
    print('  候选 A（采用）：见到 `<…>` 就**剥掉标记**，留下书写形式（`-er<id:…>` → `-er`）')
    print('  候选 B（对照）：见到 `<` 就**整条丢掉**（连 `-er` 一起没了）')
    print()
    print('  ⚠️ 两条在「目标分布」上都 100% 命中；差别只在**它们波及的好数据**上 ——')
    print('     V11.52 教过：判据要按误伤代价选，不按命中数选。')

    clean = ai_helper.AIHelper._clean_morph_form
    usable = ai_helper.AIHelper._usable_morph_form

    a_kept = 0
    a_lost = 0
    b_lost = 0
    # 候选 B 会不会让更多「词 × source」整源静默
    src_forms = defaultdict(lambda: {'a': 0, 'b': 0})
    for word, src, form, mtype in iter_morph_rows():
        if form is None:
            continue
        raw = str(form)
        key = (word, src)
        if '<' not in raw:
            src_forms[key]['a'] += 1
            src_forms[key]['b'] += 1
            continue
        new = clean(raw)
        if usable(new):
            a_kept += 1
            src_forms[key]['a'] += 1
        else:
            a_lost += 1
        b_lost += 1

    silent_a = sum(1 for v in src_forms.values() if v['a'] == 0)
    silent_b = sum(1 for v in src_forms.values() if v['b'] == 0)
    print()
    print('  C-1 候选 A 留下来的书写形式：%s 条（这些是**真词素**，候选 B 会全丢）'
          % format(a_kept, ','))
    print('      例：`-er<id:occupation>` → `-er`、`la:-āris<t:of, pertaining to>` → `la:-āris`')
    print('  C-2 候选 A 也会剔掉的（剥完就空了）：%s 条' % format(a_lost, ','))
    print('  C-3 候选 B 会剔掉的：%s 条' % format(b_lost, ','))
    print('  C-4 因此整源静默的「词 × source」：候选 A **%s** / 候选 B **%s**'
          % (format(silent_a, ','), format(silent_b, ',')))
    print('      → 候选 B 多毁掉 %s 个还能说话的 source' % format(silent_b - silent_a, ','))


def section_d(baseline_root, per_layer=40):
    print()
    print('=' * 74)
    print('D. 真机渲染前后对比（%d 词，seed %d，与 V11.50/51/52/53 同一批）'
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
    # ⚠️ 只看**词素行**：详情行里的 `<` 是 morpholex 自己的括号记法
    #    （`切分={<pre<(sume)}`，`<` 表示前缀边界），跟 Wiktionary 的模板标记
    #    是**两套记法** → 不许连坐（V11.42 同一个教训：同一套符号可能是两套记法）。
    #    第一版这里写成了「任何行含 `<` 就算漏」，把 5 个词的详情行全判成残留。
    bad = [w for w in words
           if any('<' in x for x in per_after[w] if ' 词素：' in x)]
    print('    D-6 改完**词素行**还带尖括号的词：%d（应为 0）' % len(bad))
    if bad:
        print('        %s' % ', '.join(bad[:10]))
    keep_detail = [w for w in words
                   if any('<' in x for x in per_after[w] if ' 词素：' not in x)]
    print('    D-7 详情行仍保留 morpholex 括号记法的词：%d（**不该**被连坐）'
          % len(keep_detail))
    for w in keep_detail[:4]:
        ln = [x for x in per_after[w] if ' 词素：' not in x and '<' in x]
        print('        %-14s %r' % (w, ln[0].strip() if ln else ''))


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
