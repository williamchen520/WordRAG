#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""搭配网络 前置测量（只读，不改任何数据）

RELATION_ROADMAP.md 第 5 项「搭配网络」的前置测量。路线图 §6.2 方案 D 写的是
「Brown → 窗口共现 → `collocations` 表（带 PMI + 频次门槛）」，§4 又写
「118 万词符 / 69,944 去重小写词型 / 503 个文本文件」。按本项目惯例，
这些前提要先量 —— 前四项已经连续量出路线图自己的数字不准。

要回答的五个问题：

1. **语料到底是什么格式**：`brown.zip` 是**带词性标注**的 Brown（`The/at Fulton/np-tl`），
   而现有的 `web_service/word_family.py::count_words()` 用 `[A-Za-z]+` 硬切 ——
   它会把词性标注也切成「单词」。要量：有多少个标签串被当成词写进了 `word_freq`。
2. **哪些文件算语料**：zip 里有 504 个条目，其中 `CONTENTS` / `cats.txt` / `README`
   是元数据（索引用词、授权声明），不是语料。
3. **词表交集有多大**：搭配表只对「两边都在主库里」的词有意义。
4. **门槛该给多少**：不同 freq / PMI 门槛下能覆盖多少词、存多少行。
   小语料的 PMI 极不稳（路线图 §4 自己承认），要给出噪声实况而不是只写一句「门槛给足」。
5. **和现有 `word_freq` 差多少**：它是词族排序的主信号（V11.18）。

用法：
    python tests/measure_collocation_gap.py                  # 全部 6 节
    python tests/measure_collocation_gap.py --section 3
    python tests/measure_collocation_gap.py --window 5

设计原则（与 measure_register_gap.py 一致）：
- 只读（主库 `mode=ro`），一条都不写。
- 每个百分比都同时打印分子/分母。
- **全量**一遍过，不抽样。
- 词性归一、token 切分、文件筛选都 `import` 自 `web_service/brown_corpus.py` ——
  **本脚本不抄第二份**（上一版这里曾内嵌过一份，等于给「两个实现」埋雷）。
- 共现对用整数键（`(target_id << 16) | colloc_id`）而不是字符串元组，
  否则 100 万词符 × 8 个位置会被 OOM 杀掉。
"""
import argparse
import math
import os
import re
import sqlite3
import sys
import zipfile
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                'web_service'))
import brown_corpus as bc  # noqa: E402  唯一实现：切词 / 词性归一 / 文件筛选

try:  # Windows 下重定向到文件时 locale 是 cp1252，中文会抛 UnicodeEncodeError
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BROWN_ZIP = os.path.join(ROOT, 'data', 'sources', 'brown.zip')
VOCAB_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')

# 三种「允许哪些词当搭配词」的规则。介词/小品词用 Brown 的词性判定，
# 不用手写停用词表（那会是第二个要维护的清单）。
# V11.36 之前的切词算法，**故意冻在这里当对照夹具**：生产代码里已经没有它了
# （`word_family.py` 已改成 import brown_corpus）。脚本要能同时复现「旧表为什么脏」
# 和「新表为什么干净」，所以旧算法必须留一个可执行的副本，且注明它不是实现。
_OLD_TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[a-z]+)?")


def _old_count_words(text):
    cnt = Counter()
    for tok in _OLD_TOKEN_RE.findall(text or ''):
        if tok.islower():
            cnt[tok] += 1
    return cnt


# 能当 target 的词性：开放类**普通**名词 / 动词 / 形容词。
# 为什么排除专名与副词：专名当 target 的搭配几乎全是「人名+人名」
# （实测 PMI 榜首是 `dolce→vita`、`lauro→bosis`），副词当 target 的搭配
# 几乎全是语法词（`most→of` 409 次）。这两类都不是「这个词怎么用」。
TARGET_POS = frozenset((
    'nn', 'nns', 'jj', 'jjr', 'jjs', 'jjt',
    'vb', 'vbd', 'vbg', 'vbn', 'vbz',
))

RULES = (
    ('实词', bc.CONTENT_POS),
    ('实词+介词/小品词', bc.CONTENT_POS | {'in', 'rp', 'to'}),
    ('全部', None),
)


def _pmi(c_pair, f_a, f_b, n_tok, window):
    """窗口共现的 PMI：P(a,b)=c/(N·2W)，P(a)=f_a/N。两边同单位。"""
    if c_pair <= 0 or f_a <= 0 or f_b <= 0:
        return 0.0
    p_ab = c_pair / float(n_tok * 2 * window)
    p_a = f_a / float(n_tok)
    p_b = f_b / float(n_tok)
    return math.log(p_ab / (p_a * p_b), 2)


# ------------------------------------------------------------------ §1 语料与分词
def sec_corpus(st):
    print('\n§1 语料格式与现有分词器的偏差')
    files = bc.corpus_files()
    meta = [n for n in bc.corpus_files(include_meta=True) if n not in files]
    with zipfile.ZipFile(BROWN_ZIP) as z:
        all_names = [n for n in z.namelist() if not n.endswith('/')]
        total = sum(z.getinfo(n).file_size for n in all_names)
        real = sum(z.getinfo(n).file_size for n in files)
    print('  zip 条目 %d；真实语料文件 **%d** 个（`ca01` 式命名），元数据 %d 个：%s'
          % (len(all_names) + 1, len(files), len(meta),
             ', '.join(m.rsplit('/', 1)[-1] for m in meta)))
    print('  未压缩字节：语料 %s / 元数据 %s / 合计 %s'
          % (format(real, ','), format(total - real, ','), format(total, ',')))
    st['files'] = len(files)

    for label, inc in (('真实语料', False), ('含元数据', True)):
        n = nl = 0
        with zipfile.ZipFile(BROWN_ZIP) as z:
            for name in bc.corpus_files(include_meta=inc):
                text = z.read(name).decode('latin-1', 'ignore')
                for raw in text.split():
                    n += 1
                    if '/' not in raw:
                        nl += 1
        print('  %s：whitespace token %s，其中无 `/` 标签 %s（%.2f%%）'
              % (label, format(n, ','), format(nl, ','), 100.0 * nl / n))
        if not inc:
            st['whitespace'] = n
            st['nolabel'] = nl

    # 标签词表与「被当成单词的碎片」
    tag_raw = Counter()
    with zipfile.ZipFile(BROWN_ZIP) as z:
        for name in files:
            for raw in z.read(name).decode('latin-1', 'ignore').split():
                if '/' in raw:
                    tag_raw[raw.rsplit('/', 1)[1]] += 1
    bases = {bc.norm_tag(t) for t in tag_raw}
    print('  原始标签 %d 种 → 归一后基础词性 %d 种；实词词性 %d 种'
          % (len(tag_raw), len(bases), len(bc.CONTENT_POS)))
    print('  归一后仍不在任何白名单里的（噪声标签）：%s'
          % ', '.join(sorted(b for b in bases if b not in bc.CONTENT_POS)[:20]))
    st['tag_raw'] = len(tag_raw)
    st['tag_base'] = len(bases)

    print('\n  --- 现有 `count_words()`（V11.35 及之前）的后果 ---')
    print('  它用 `[A-Za-z]+` 在**整行原文**上 findall，`Fulton/np-tl` 被切成 '
          'Fulton + np + tl；只保留全小写 token，于是 `np` / `tl` 全被留下了。')
    naive = Counter()
    with zipfile.ZipFile(BROWN_ZIP) as z:
        for name in bc.corpus_files(include_meta=True):   # 旧实现连元数据一起读
            naive.update(_old_count_words(z.read(name).decode('latin-1', 'ignore')))
    # 正确的词频（只读语料文件、按 word/tag 解析、去标点）
    good = Counter()
    for toks in bc.iter_sentences():
        for w, _ in toks:
            good[w] += 1
    tag_only = {w: c for w, c in naive.items() if w not in good}
    print('  只被旧实现数出来、正确解析后根本不存在的小写「词」：%d 种 / %s 次'
          % (len(tag_only), format(sum(tag_only.values()), ',')))
    print('    前 20：%s' % '  '.join('%s=%s' % (w, format(c, ','))
                                     for w, c in sorted(tag_only.items(),
                                                        key=lambda r: -r[1])[:20]))
    st['tag_only_kinds'] = len(tag_only)
    st['tag_only_occ'] = sum(tag_only.values())

    conn = sqlite3.connect('file:%s?mode=ro' % FAMILY_DB, uri=True)
    rows = dict(conn.execute('SELECT word, freq FROM word_freq').fetchall())
    conn.close()
    leaked = [(w, rows[w]) for w in tag_only if w in rows]
    leaked.sort(key=lambda r: -r[1])
    print('  当前 `word_freq`（%s 行）里，纯标签串 **%d 行 / %s 次**：'
          % (format(len(rows), ','), len(leaked), format(sum(c for _, c in leaked), ',')))
    print('    %s' % '  '.join('%s=%s' % (w, format(c, ',')) for w, c in leaked[:18]))
    st['leak_rows'] = len(leaked)
    st['leak_occ'] = sum(c for _, c in leaked)
    st['word_freq_rows'] = len(rows)


# ------------------------------------------------------------------ 主扫描
def scan(window=4):
    """两遍全量扫描：先词频与词性，再共现对。只保留聚合量。"""
    print('\n[扫描] 第 1 遍：词频 / 词性（只读 500 个语料文件）...')
    freq = Counter()
    pos_cnt = {}
    for toks in bc.iter_sentences():
        for w, t in toks:
            freq[w] += 1
            c = pos_cnt.get(w)
            if c is None:
                c = pos_cnt[w] = Counter()
            c[t] += 1
    pos_of = {w: c.most_common(1)[0][0] for w, c in pos_cnt.items()}
    n_tok = sum(freq.values())
    print('  词型 %s，token %s，基础词性 %d 种'
          % (format(len(freq), ','), format(n_tok, ','), len(set(pos_of.values()))))

    targets = sorted((w for w in freq if freq[w] >= 5 and pos_of[w] in TARGET_POS),
                     key=lambda w: (-freq[w], w))
    tid = {w: i for i, w in enumerate(targets)}
    collocs = sorted((w for w in freq if freq[w] >= 2), key=lambda w: (-freq[w], w))
    cid = {w: i for i, w in enumerate(collocs)}
    print('  target（普通名词/动词/形容词且频次≥5）：%s 个；候选搭配词（频次≥2）：%s 个'
          % (format(len(targets), ','), format(len(collocs), ',')))
    assert len(collocs) < 65536, '搭配词 id 超过 16 位，需要扩宽键'

    print('[扫描] 第 2 遍：窗口 ±%d 共现（句内，不跨行）...' % window)
    left = Counter()
    right = Counter()
    counted = 0
    for toks in bc.iter_sentences():
        n = len(toks)
        for i in range(n):
            ti = tid.get(toks[i][0])
            if ti is None:
                continue
            counted += 1
            for k in range(1, window + 1):
                if i - k >= 0:
                    ci = cid.get(toks[i - k][0])
                    if ci is not None:
                        left[(ti << 16) | ci] += 1
                if i + k < n:
                    ci = cid.get(toks[i + k][0])
                    if ci is not None:
                        right[(ti << 16) | ci] += 1
    print('  命中 target 的 token %s；去重共现对：左 %s / 右 %s'
          % (format(counted, ','), format(len(left), ','), format(len(right), ',')))
    return dict(freq=freq, pos_of=pos_of, targets=targets, tid=tid,
                collocs=collocs, cid=cid, left=left, right=right,
                n_tok=n_tok, window=window)


# ------------------------------------------------------------------ §2 词表交集
def sec_scale(st, sc):
    print('\n§2 词表交集：搭配网络到底能覆盖多少词')
    conn = sqlite3.connect('file:%s?mode=ro' % VOCAB_DB, uri=True)
    vocab = {r[0] for r in conn.execute('SELECT DISTINCT word FROM words')}
    conn.close()
    freq = sc['freq']
    types = set(freq)
    inter = types & vocab
    tok_in = sum(freq[w] for w in inter)
    n_tok = sum(freq.values())
    print('  语料词型 %s / 主库词形 %s / 交集 %s（占语料词型 %.1f%%）'
          % (format(len(types), ','), format(len(vocab), ','), format(len(inter), ','),
             100.0 * len(inter) / len(types)))
    print('  交集覆盖 token %s / %s = **%.2f%%** —— 这是「搭配能挂上词」的上限'
          % (format(tok_in, ','), format(n_tok, ','), 100.0 * tok_in / n_tok))
    print('  主库有、语料没有的词形 %s（%.1f%%）—— 它们永远不会有搭配数据'
          % (format(len(vocab - types), ','), 100.0 * len(vocab - types) / len(vocab)))
    only = sorted(types - vocab, key=lambda w: -freq[w])
    print('  语料有、主库没有的词型 %s（前 12：%s）'
          % (format(len(only), ','),
             ', '.join('%s(%d)' % (w, freq[w]) for w in only[:12])))
    st['types'] = len(types)
    st['tok_cov'] = 100.0 * tok_in / n_tok
    st['targets'] = len(sc['targets'])
    st['targets_in_db'] = sum(1 for w in sc['targets'] if w in vocab)

    print('\n  --- 候选 target 是否在主库 ---')
    print('  %10s %10s %10s' % ('门槛', '候选', '在主库'))
    for th in (2, 3, 5, 10, 20, 50):
        ws = [w for w in types if freq[w] >= th and sc['pos_of'][w] in TARGET_POS]
        print('  %10s %10s %10s' % ('≥%d' % th, format(len(ws), ','),
                                    format(sum(1 for w in ws if w in vocab), ',')))


# ------------------------------------------------------------------ §3 门槛与覆盖
def _iter_pairs(sc, side):
    """产出 (target, colloc, count, pmi, target_pos, colloc_pos)。"""
    freq, pos_of, targets, collocs = sc['freq'], sc['pos_of'], sc['targets'], sc['collocs']
    n_tok, W = sc['n_tok'], sc['window']
    for key, c in (sc['left'] if side == 'L' else sc['right']).items():
        a = targets[key >> 16]
        b = collocs[key & 0xFFFF]
        yield a, b, c, _pmi(c, freq[a], freq[b], n_tok, W), pos_of[a], pos_of[b]


def sec_threshold(st, sc):
    print('\n§3 门槛与覆盖（窗口 ±%d，句内，target = 实词且频次≥5）' % sc['window'])
    n_cand = len(sc['targets'])
    print('  候选 target %s 个（普通名词/动词/形容词）' % format(n_cand, ','))
    st['sub'] = {}
    for name, allowed in RULES:
        print('\n  --- 搭配词范围：%s ---' % name)
        print('  %6s %10s %10s %10s %10s' % ('count≥', '共现对', '覆盖 target', '占比', 'top8行长'))
        for th in (2, 3, 5, 10):
            pairs = 0
            per_t = Counter()
            for side in ('L', 'R'):
                for a, b, c, p, pa, pb in _iter_pairs(sc, side):
                    if c < th:
                        continue
                    if allowed is not None and pb not in allowed:
                        continue
                    pairs += 1
                    per_t[(a, side)] += 1
            cover = len({k[0] for k in per_t})
            rows8 = sum(min(8, v) for v in per_t.values())
            print('  %6d %10s %10s %9.1f%% %10s'
                  % (th, format(pairs, ','), format(cover, ','),
                     100.0 * cover / n_cand, format(rows8, ',')))
            if name == '实词+介词/小品词' and th == 3:
                st['sub'] = dict(pairs=pairs, cover=cover, rows8=rows8)


# ------------------------------------------------------------------ §4 噪声
def sec_noise(st, sc):
    print('\n§4 PMI 噪声实况')
    allowed = bc.CONTENT_POS | {'in', 'rp', 'to'}
    for side, label in (('R', '右侧'), ('L', '左侧')):
        rows = []
        for a, b, c, p, pa, pb in _iter_pairs(sc, side):
            if c < 3 or pb not in allowed:
                continue
            rows.append((p, c, a, b, pa, pb, sc['freq'][a], sc['freq'][b]))
        rows.sort(key=lambda r: -r[0])
        print('\n  --- %s，count≥3，PMI 最高的 12 对 ---' % label)
        for p, c, a, b, pa, pb, fa, fb in rows[:12]:
            print('    %7.2f  %4d  %-16s(%s,%d) → %-14s(%s,%d)'
                  % (p, c, a, pa, fa, b, pb, fb))
        if side == 'R':
            print('  --- %s，count≥3，频次最高的 12 对 ---' % label)
            for p, c, a, b, pa, pb, fa, fb in sorted(rows, key=lambda r: -r[1])[:12]:
                print('    %7.2f  %4d  %-16s(%s,%d) → %-14s(%s,%d)'
                      % (p, c, a, pa, fa, b, pb, fb))
            hi = [r for r in rows if r[0] >= 3]
            print('\n  PMI≥3 的 %s 对里，低频放大的比例：' % format(len(hi), ','))
            for lab, pred in (
                ('两端频次都 <20', lambda r: r[6] < 20 and r[7] < 20),
                ('至少一端 <20', lambda r: r[6] < 20 or r[7] < 20),
                ('至少一端 <50', lambda r: r[6] < 50 or r[7] < 50),
            ):
                k = sum(1 for r in hi if pred(r))
                print('    %-18s %8s（%.1f%%）' % (lab, format(k, ','), 100.0 * k / max(1, len(hi))))
            # 专名污染：任一端是专有名词
            k = sum(1 for r in hi if r[4] in ('np', 'nr', 'nps', 'nrs') or r[5] in ('np', 'nr', 'nps', 'nrs'))
            print('    %-18s %8s（%.1f%%）' % ('任一端是专有名词', format(k, ','),
                                               100.0 * k / max(1, len(hi))))


# ------------------------------------------------------------------ §5 词频对账
def sec_wordfreq(st, sc):
    print('\n§5 与现有 `word_freq` 对账（它是词族排序的主信号）')
    freq = sc['freq']
    conn = sqlite3.connect('file:%s?mode=ro' % FAMILY_DB, uri=True)
    old = dict(conn.execute('SELECT word, freq FROM word_freq').fetchall())
    fam = {}
    for stem, word in conn.execute('SELECT stem, word FROM family_stems'):
        fam.setdefault(stem, []).append(word)
    conn.close()
    new = {w: c for w, c in freq.items() if len(w) >= 2 and c >= 2}
    print('  旧表 %s 行 / 同阈值（长度≥2 且出现≥2）新算 %s 行'
          % (format(len(old), ','), format(len(new), ',')))
    gone = sorted(set(old) - set(new), key=lambda w: -old[w])
    print('  旧有新无 %s 行（= 纯标签串 + 元数据词）：%s'
          % (format(len(gone), ','),
             ', '.join('%s(%d)' % (w, old[w]) for w in gone[:15])))
    gain = sorted(set(new) - set(old), key=lambda w: -new[w])
    print('  新有旧无 %s 行（旧实现切坏后连词形都没了）：%s'
          % (format(len(gain), ','),
             ', '.join('%s(%d)' % (w, new[w]) for w in gain[:15])))

    common = set(old) & set(new)
    diffs = sorted(((w, old[w], new[w]) for w in common if old[w] != new[w]),
                   key=lambda r: -(r[1] - r[2]))
    print('  两边都有但频次不同 %s 个；被高估最多的 12 个：%s'
          % (format(len(diffs), ','),
             '  '.join('%s %d→%d' % r for r in diffs[:12])))
    st['wf_gone'] = len(gone)
    st['wf_gain'] = len(gain)
    st['wf_diff'] = len(diffs)

    print('\n  --- 对词族排序的实际影响（V11.18 记过的 port 案例）---')
    for stem in ('port', 'form', 'act', 'press'):
        members = fam.get(stem) or []
        if not members:
            print('    %-6s 无词族数据' % stem)
            continue
        old_rank = sorted(members, key=lambda w: (-old.get(w, 0), w))[:8]
        new_rank = sorted(members, key=lambda w: (-new.get(w, 0), w))[:8]
        same = sum(1 for a, b in zip(old_rank, new_rank) if a == b)
        print('    %-6s (%d 个同族词) 前 8 名重合 %d' % (stem, len(members), same))
        print('      旧：%s' % ', '.join('%s(%d)' % (w, old.get(w, 0)) for w in old_rank))
        print('      新：%s' % ', '.join('%s(%d)' % (w, new.get(w, 0)) for w in new_rank))


# ------------------------------------------------------------------ §6 样例
def sec_samples(st, sc):
    # ⚠️ 排序口径必须与**接口**一致（V11.36 定下的：两组都次数优先、PMI 做并列次序）。
    # 第一版这里按 PMI 排，样例里 `take` 右侧实词是 precedence(2) / vows(3)，
    # 而界面上是 place(34) / care(22) —— 同一份数据两种顺序，看样例会得出错误结论。
    print('\n§6 真实样例（count≥2；与接口同口径：次数优先、PMI 做并列次序）')
    allowed = bc.CONTENT_POS | {'in', 'rp', 'to'}
    per = {}
    for side in ('L', 'R'):
        for a, b, c, p, pa, pb in _iter_pairs(sc, side):
            if c < 2 or pb not in allowed:
                continue
            per.setdefault((a, side), []).append((c, p, b, pb))
    for w in ('run', 'set', 'bank', 'port', 'happy', 'take', 'money', 'tea', 'strong'):
        for side, label in (('L', '左'), ('R', '右')):
            lst = per.get((w, side))
            if not lst:
                print('  %-7s %s：**空**（没有满足门槛的搭配）' % (w, label))
                continue
            content = [x for x in lst if x[3] in bc.CONTENT_POS]
            func = [x for x in lst if x[3] not in bc.CONTENT_POS]
            content.sort(key=lambda r: (-r[0], -r[1], r[2]))
            func.sort(key=lambda r: (-r[0], -r[1], r[2]))
            print('  %-7s %s 实词：%s' % (w, label,
                                          ', '.join('%s %.1f(%d)' % (b, p, c)
                                                    for c, p, b, _ in content[:6]) or '无'))
            if func:
                print('  %-7s %s 介词/小品词：%s'
                      % ('', label, ', '.join('%s(%d)' % (b, c) for c, p, b, _ in func[:6])))
        print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--section', type=int, default=0)
    ap.add_argument('--window', type=int, default=4)
    a = ap.parse_args()

    print('搭配网络前置测量（只读）')
    print('语料：%s' % BROWN_ZIP)
    st = {}
    if a.section in (0, 1):
        sec_corpus(st)
    if a.section == 0 or a.section >= 2:
        sc = scan(a.window)
        if a.section in (0, 2):
            sec_scale(st, sc)
        if a.section in (0, 3):
            sec_threshold(st, sc)
        if a.section in (0, 4):
            sec_noise(st, sc)
        if a.section in (0, 5):
            sec_wordfreq(st, sc)
        if a.section in (0, 6):
            sec_samples(st, sc)

    print('\n\n测量完成。本次只读，一条都没写。')
    print('口径：只读 500 个 `ca01` 式语料文件（不含 CONTENTS / cats.txt / README）；')
    print('      token 按 `word/tag` 解析、去纯标点、词形小写；窗口默认 ±4、句内不跨行；')
    print('      「介词/小品词」由 Brown 词性判定（in / rp / to），不用手写停用词表。')


if __name__ == '__main__':
    main()
