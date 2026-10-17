"""临时：在 OANC 上「预演一遍搭配构建」，只为回答 §3.7 的覆盖率问题（不改生产代码）。

为什么要预演：`target`（词频≥5 的内容词）只是**上限**，真正决定「界面上有没有东西」的是
「这个词能不能凑出 ≥1 条 (count≥2 且 PMI≥1) 的搭配」。Brown 上这两个数是 11,282 vs 10,628，
差 654；但换了语料，这个差可能大得多 —— 不实测就不知道。

判据与 `data_processing/build_collocations.py` **逐项对齐**（不然数字不可比）：
  WINDOW=4（句内 ±4）、MIN_COUNT=2、PMI≥1.0、内容词 POS ∈ CONTENT_POS ∪ {in, rp, to}、
  target 需 freq≥5。PMI 公式也照抄（`c/(N·2W)` 对 `(fa/N)(fb/N)`）。

唯一的**新增**是 `PTB2BROWN`：OANC/MASC 用 Penn Treebank 标签，而 `brown_corpus.py` 的
`CONTENT_POS` / `COLLOC_POS` 是 Brown 标签（小写）。这张表就是「接 OANC 必须付的代价」，
本脚本把它写在一处，正好用来量「映射表要做多大」。

用法：
    python tests/_pseudo_build_oanc.py --zip F:/tmp/anc37/OANC-1.0.1-UTF8.zip \\
        --main-db data/unified_db/vocabulary.db --ecdict data/ecdict.db
"""

import argparse
import bisect
import math
import os
import re
import sys
import time
import zipfile
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure_anc_corpus import norm  # noqa: E402

WINDOW = 4
MIN_COUNT = 2
MIN_PMI = 1.0
MIN_TARGET_FREQ = 5

# Penn Treebank → Brown 基础词性（只登记「会进 CONTENT_POS / COLLOC_POS」的那些）
PTB2BROWN = {
    'NN': 'nn', 'NNS': 'nns', 'NNP': 'np', 'NNPS': 'nps',
    'VB': 'vb', 'VBD': 'vbd', 'VBG': 'vbg', 'VBN': 'vbn', 'VBP': 'vb', 'VBZ': 'vbz',
    'JJ': 'jj', 'JJR': 'jjr', 'JJS': 'jjs',
    'RB': 'rb', 'RBR': 'rbr', 'RBS': 'rbt',
    'IN': 'in', 'TO': 'to', 'RP': 'rp',
}
# ⚠️ 这是 `build_collocations.TARGET_POS` 的原文（不含专名 np/nps、不含副词 rb）——
# 别照 `brown_corpus.CONTENT_POS` 抄：那边是「能当搭配词」的集合，比 target 宽。
TARGET_POS = frozenset(('nn', 'nns', 'jj', 'jjr', 'jjs', 'jjt',
                        'vb', 'vbd', 'vbg', 'vbn', 'vbz'))
# 「能当搭配词」= brown_corpus.CONTENT_POS ∪ {in, rp, to}（PTB 里没有 nr/ql，映射不到就自然缺席）
COLLOC_POS = frozenset(('nn', 'nns', 'np', 'nps', 'jj', 'jjr', 'jjs',
                        'vb', 'vbd', 'vbg', 'vbn', 'vbz', 'rb', 'rbr', 'rbt',
                        'in', 'rp', 'to'))

TOK_RE = re.compile(r'<struct type="tok" from="(\d+)" to="(\d+)">(.*?)</struct>', re.S)
BASE_RE = re.compile(r'name="base"\s+value="([^"]*)"')
MSD_RE = re.compile(r'name="msd"\s+value="([^"]*)"')
SENT_RE = re.compile(r'<struct type="([su])" from="(\d+)" to="(\d+)">')


def is_word(s):
    return bool(s) and any(ch.isalpha() for ch in s)


def docs(zf):
    for n in sorted(zf.namelist()):
        if n.endswith('.txt'):
            yield n, n[:-4]


def load_doc(zf, txt_name, stem):
    text = zf.read(txt_name).decode('utf-8', 'replace')
    hx = zf.read(stem + '-hepple.xml').decode('utf-8', 'replace')
    sx = zf.read(stem + '-s.xml').decode('utf-8', 'replace')
    spans = sorted((int(a), int(b)) for _t, a, b in SENT_RE.findall(sx))
    toks = []
    for a, b, body in TOK_RE.findall(hx):
        a, b = int(a), int(b)
        m = MSD_RE.search(body)
        toks.append((a, b, text[a:b], m.group(1) if m else ''))
    return toks, spans


def pass1(zf, verbose=True):
    freq = Counter()
    posc = {}
    n_tok = 0
    punct = 0
    docs_done = 0
    t0 = time.time()
    for txt_name, stem in docs(zf):
        if stem + '-hepple.xml' not in zf.NameToInfo:
            continue
        toks, _spans = load_doc(zf, txt_name, stem)
        for _a, _b, surface, ptb in toks:
            n_tok += 1
            if not is_word(surface):
                punct += 1
                continue
            w = norm(surface)
            freq[w] += 1
            b = PTB2BROWN.get(ptb)
            if b:
                posc.setdefault(w, Counter())[b] += 1
        docs_done += 1
        if verbose and docs_done % 2000 == 0:
            print('  [pass1] %d 篇 / %d token / %.0fs' % (docs_done, n_tok, time.time() - t0),
                  flush=True)
    pos_of = {w: c.most_common(1)[0][0] for w, c in posc.items()}
    n_words = sum(freq.values())          # ⚠️ PMI 的 N 是「词数」，不是「token 数」（标点不算）
    content = sum(1 for w in freq if is_word(w) and pos_of.get(w, '') in TARGET_POS)
    print('[pass1] 文档 %d / token %d（标点 %d = %.2f%%）/ 词型 %d / 有内容词性的词型 %d / %.0fs'
          % (docs_done, n_tok, punct, 100.0 * punct / max(n_tok, 1), len(freq), content,
             time.time() - t0), flush=True)
    print('[pass1] 真词 %d（= PMI 的 N）' % n_words, flush=True)
    return freq, pos_of, n_words


def pass2(zf, freq, pos_of, n_tok, keep_targets, verbose=True):
    """只统计「target 参与的」共现对，省内存。返回 (left, right, sent_cover, docs)。"""
    tid = {w: i for i, w in enumerate(sorted(keep_targets))}
    cid = {}
    for w, c in freq.items():
        if c >= 2:
            cid[w] = len(cid)
    assert len(cid) < (1 << 20), '搭配词 id 超过 20 位'
    print('[pass2] target %d / 词表(≥2 次) %d' % (len(tid), len(cid)), flush=True)

    left = Counter()
    right = Counter()
    in_sent = 0
    total = 0
    docs_done = 0
    t0 = time.time()
    base = 1 << 20
    for txt_name, stem in docs(zf):
        if stem + '-hepple.xml' not in zf.NameToInfo:
            continue
        toks, spans = load_doc(zf, txt_name, stem)
        if not spans:
            continue
        starts = [s for s, _e in spans]
        seqs = {}
        for a, _b, surface, ptb in toks:
            total += 1
            i = bisect.bisect_right(starts, a) - 1
            if i < 0 or a >= spans[i][1]:
                continue
            in_sent += 1
            if not is_word(surface):
                continue
            w = norm(surface)
            seqs.setdefault(i, []).append(w)
        for i, seq in seqs.items():
            n = len(seq)
            for k in range(n):
                tk = tid.get(seq[k])
                if tk is None:
                    continue
                lo = max(0, k - WINDOW)
                hi = min(n, k + WINDOW + 1)
                for j in range(lo, k):
                    cj = cid.get(seq[j])
                    if cj is not None:
                        left[tk * base + cj] += 1
                for j in range(k + 1, hi):
                    cj = cid.get(seq[j])
                    if cj is not None:
                        right[tk * base + cj] += 1
        docs_done += 1
        if verbose and docs_done % 2000 == 0:
            print('  [pass2] %d 篇 / 左 %d 右 %d / %.0fs'
                  % (docs_done, len(left), len(right), time.time() - t0), flush=True)
    print('[pass2] 文档 %d / token %d（落在句内 %.2f%%）/ 左 %d 右 %d / %.0fs'
          % (docs_done, total, 100.0 * in_sent / max(total, 1), len(left), len(right),
             time.time() - t0), flush=True)
    return left, right, in_sent, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', required=True)
    ap.add_argument('--ecdict', required=True)
    ap.add_argument('--main-db', default=None)
    ap.add_argument('--topn', type=int, default=50000)
    args = ap.parse_args()

    import sqlite3
    e = sqlite3.connect('file:%s?mode=ro' % args.ecdict, uri=True)
    ranks = [(w, r) for w, r in e.execute(
        'select word, frq_rank from entries where frq_rank>0 order by frq_rank')]
    top = {}
    for w, r in ranks:
        if r <= args.topn:
            top[w.lower()] = r

    zf = zipfile.ZipFile(args.zip)
    freq, pos_of, n_tok = pass1(zf)

    all_targets = set(w for w in freq if freq[w] >= MIN_TARGET_FREQ
                      and pos_of.get(w) in TARGET_POS)
    keep = all_targets & set(top)
    print('[目标] 全语料 target %d / 其中落在前 %d 常用词里 %d'
          % (len(all_targets), args.topn, len(keep)), flush=True)

    left, right, in_sent, total = pass2(zf, freq, pos_of, n_tok, all_targets)

    # 按 build_rows 的口径筛行，统计「至少有 1 条搭配」的 target
    base = 1 << 20
    words = sorted(all_targets)
    idx = {w: i for i, w in enumerate(words)}
    # cid→word 的顺序必须与 pass2 里建 cid 时完全一致（同一个 freq 字典、同一遍 items()）
    cid_list = [w for w, c in freq.items() if c >= 2]
    has = set()
    has_pmi = set()
    n_rows = 0
    n_drop_cnt = 0
    n_drop_pos = 0
    for pairs in (left, right):
        for key, c in pairs.items():
            if c < MIN_COUNT:
                n_drop_cnt += 1
                continue
            a = words[key // base]
            b = cid_list[key % base]
            if pos_of.get(b, '?') not in COLLOC_POS:
                n_drop_pos += 1
                continue
            n_rows += 1
            has.add(a)
            p = math.log((c / float(n_tok * 2 * WINDOW)) /
                         ((freq[a] / float(n_tok)) * (freq[b] / float(n_tok))), 2)
            if p >= MIN_PMI:
                has_pmi.add(a)

    print('\n' + '=' * 72)
    print('OANC 预演构建（WINDOW=4 / MIN_COUNT=2 / PMI>=1）')
    print('=' * 72)
    print('真词 %d / 全语料 target（freq>=5，target 词性）%d' % (n_tok, len(all_targets)))
    print('有 >=1 条搭配（count>=2 且搭档词性允许）%d / 其中 PMI>=1（界面上真会显示的）%d'
          % (len(has), len(has_pmi)))
    print('丢弃：共现次数不足 %d 对 / 搭档词性不允许 %d 对 / 最终入库行 %d'
          % (n_drop_cnt, n_drop_pos, n_rows))
    for N in (10000, 20000, 50000):
        sub = [w for w, r in top.items() if r <= N]
        t = sum(1 for w in sub if w in all_targets)
        h = sum(1 for w in sub if w in has)
        hp = sum(1 for w in sub if w in has_pmi)
        print('  前 %5d 常用词：target %5d（%.2f%%）/ 有搭配 %5d（%.2f%%）/ 有 PMI≥1 搭配 %5d（%.2f%%）'
              % (N, t, 100.0 * t / len(sub), h, 100.0 * h / len(sub),
                 hp, 100.0 * hp / len(sub)))
    if args.main_db:
        conn = sqlite3.connect('file:%s?mode=ro' % args.main_db, uri=True)
        main = set(norm(w) for (w,) in conn.execute('select distinct word from words') if w)
        conn.close()
        hit = len(set(freq) & main)
        print('对主库词形覆盖 %d / %d = %.2f%%' % (hit, len(main), 100.0 * hit / len(main)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
