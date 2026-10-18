# -*- coding: utf-8 -*-
"""临时：给「OANC 接全量（A）还是只接书面（B）」提供**能决定**的数字。

上一轮调研（`docs/ANC_RESEARCH.md`）已经证明「接」是值的（前 1 万覆盖 64.71% → 88.25%），
没回答的是**接多少**。口语（Switchboard 电话转写 3.13M 词）里 `uh` 83,104 /
`yeah` 45,925 / `um` 37,134 —— 这批词到底是「污染了搭配表」还是「根本进不来」，
**必须数出来再说**，不能凭印象。

本脚本对两个场景各跑一遍**生产口径**（`build_collocations.collect_sentences` +
`build_rows`，门槛/窗口/PMI 公式一行都不重写），除了规模还要回答三件事：

1. **覆盖与产出**：target / 有搭配 / PMI≥1 / 行数 / 前 N 常用词覆盖。
2. **口径变了**：PTB 没有 Brown 的专属标签（`do` / `be`* / `hv`* / `ql` / `ap` / `md`），
   所以一批在 Brown 里被压住的高频词会重新变成 target。**这个增量不等于「学到了新词」**，
   必须单独列出来 —— 否则「target 涨了 3 倍」是一句会误导的话。
3. **口语污染的实际形状**：`uh`/`um`/`yeah`/`you know` 这类词到底有没有混进搭配行。
   判据不是「语感」，是「它有没有出现在 rows 里、以什么词性」。

用法（约 20–40 分钟，两个场景各两遍全扫描）：
    python tests/measure_oanc_scenarios.py --zip F:/tmp/anc37/OANC-1.0.1-UTF8.zip
"""
import argparse
import os
import sqlite3
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

import brown_corpus as bc                       # noqa: E402
import build_collocations as builder            # noqa: E402

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

TARGET_POS = builder.TARGET_POS
MIN_TARGET_FREQ = builder.MIN_TARGET_FREQ

# 口语转写里最典型的噪声 —— 「这些词污染了搭配库」这句指控要能被它们证实或证否
NOISE = ('uh', 'um', 'yeah', 'okay', 'yep', 'mm', 'hmm', 'oh', 'well', 'gonna')


def scan_sentences(factory):
    """拿某句子流的 (频次, 优势标签)。小，用来做分解。"""
    freq = Counter()
    posc = {}
    for toks in factory():
        for w, t in toks:
            freq[w] += 1
            c = posc.get(w)
            if c is None:
                c = posc[w] = Counter()
            c[t] += 1
    return freq, {w: c.most_common(1)[0][0] for w, c in posc.items()}


def run(name, corpora, top, dict_words):
    """跑一个场景，**只留摘要**。

    ⚠️ 千万**别把 `data` 整体返回**：它里面装着 `left` / `right` 两张共现表。
    Brown 只有 150 万对、随手留着没事；OANC 是 1400 万词，两个场景都留 = 几十 GB，
    进程会被杀在一个看上去毫无征兆的地方。这里只保留后面还要用的字段。
    """
    t0 = time.time()
    data = builder.collect_corpora(corpora, verbose=False)
    rows, dropped = builder.build_rows(data)
    has = set(r[0] for r in rows)
    has_pmi = set(r[0] for r in rows if r[4] >= 1.0)
    summary = dict(
        name=name, rows=rows, has=has, has_pmi=has_pmi, dropped=dropped,
        n_tok=data['n_tok'], freq=data['freq'], pos_of=data['pos_of'],
        target_src=data['target_src'], corpora=list(data['corpora']),
        targets=data['targets'], targets_set=set(data['targets']),
        dropped_pairs=(len(data['left']), len(data['right'])))
    print('  [%s] 词[%s] target %s / 有行 %s / PMI>=1 %s / 行 %s / %.0fs'
          % (name, format(data['n_tok'], ','),
             format(len(data['targets']), ','), format(len(has), ','),
             format(len(has_pmi), ','), format(len(rows), ','), time.time() - t0),
          flush=True)
    del data, rows
    return summary


def coverage(top, s, N):
    sub = [w for w, r in top.items() if r <= N]
    if not sub:
        return None
    t = sum(1 for w in sub if w in s['targets_set'])
    h = sum(1 for w in sub if w in s['has'])
    hp = sum(1 for w in sub if w in s['has_pmi'])
    return len(sub), t, h, hp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', default=None, help='OANC zip；不指定就用默认路径')
    ap.add_argument('--ecdict', default=os.path.join(ROOT, 'data', 'ecdict.db'))
    ap.add_argument('--main-db',
                    default=os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db'))
    ap.add_argument('--skip-b', action='store_true', help='只跑场景 A')
    ap.add_argument('--only-b', action='store_true', help='只跑场景 B（书面）')
    args = ap.parse_args()

    oanc = args.zip or bc.default_oanc_zip()
    if not os.path.exists(oanc):
        print('找不到 OANC zip：%s' % oanc)
        return 2

    e = sqlite3.connect('file:%s?mode=ro' % args.ecdict, uri=True)
    top = {w.lower(): r for w, r in e.execute(
        'select word, frq_rank from entries where frq_rank>0 and frq_rank<=50000')}
    dict_words = set(w.lower() for (w,) in e.execute('select word from entries'))
    e.close()

    # ---------- 基线：Brown alone ----------
    print('\n[S0] Brown 基线（必须与现库 meta 逐项相等，否则下面的数都别读）', flush=True)
    base = run('brown', [('brown', lambda: bc.iter_sentences())],
                 top, dict_words)
    assert len(base['targets']) == 11282, 'target 没复现：%d' % len(
        base['targets'])
    assert len(base['rows']) == 149123, 'rows 没复现：%d' % len(base['rows'])
    assert len(base['has']) == 10628, '有行 target 没复现：%d' % len(base['has'])
    print('  ✓ 复现（targets 11,282 / rows 149,123 / 有行 10,628）', flush=True)

    print('\n[S1] 单独扫一遍 Brown 的频次与优势标签（分解增量要用）', flush=True)
    f_br, p_br = scan_sentences(lambda: bc.iter_sentences())

    out = {'brown': base}

    # ---------- 场景 A / B ----------
    scenarios = [('A Brown+OANC全量', False)]
    if args.only_b:
        scenarios = [('B Brown+OANC书面', True)]
    elif not args.skip_b:
        scenarios.append(('B Brown+OANC书面', True))
    for name, written_only in scenarios:
        print('\n[场景 %s]' % name, flush=True)
        miss = bc.oanc_missing(oanc)
        print('  OANC 文档 %s / 缺件 %d' % (format(len(bc.oanc_documents(oanc)), ','),
                                        len(miss)), flush=True)
        s = run(name, builder.corpora_factory(oanc, written_only),
                 top, dict_words)
        s['targets_set'] = set(s['targets'])
        out[name] = s

    base['targets_set'] = set(base['targets'])

    # ---------- 报表 ----------
    print('\n' + '=' * 92)
    print('规模对比（同一判据：±4 / count≥2 / target freq≥5）')
    print('=' * 92)
    print('%-20s %12s %9s %9s %9s %12s' % ('场景', '真词', 'target', '有行', 'PMI≥1', '行数'))
    for k in list(out):
        s = out[k]
        print('%-20s %12s %9s %9s %9s %12s'
              % (s['name'], format(s['n_tok'], ','),
                 format(len(s['targets']), ','), format(len(s['has']), ','),
                 format(len(s['has_pmi']), ','), format(len(s['rows']), ',')))

    print('\n前 N 常用词覆盖（分母 = ECDICT 有 frq_rank 的词）')
    for k in list(out):
        s = out[k]
        cells = []
        for N in (10000, 20000, 50000):
            r = coverage(top, s, N)
            if not r:
                continue
            nsub, t, h, hp = r
            cells.append('前%d %d/%d/%d (%.1f/%.1f/%.1f%%)'
                         % (N, t, h, hp, 100.0 * t / nsub, 100.0 * h / nsub,
                            100.0 * hp / nsub))
        print('  %-20s %s' % (s['name'], ' | '.join(cells)))

    # ---------- 口径变更：Target 增量从哪来 ----------
    for name, _wo in scenarios:
        s = out[name]
        gained = sorted(s['targets_set'] - base['targets_set'])
        lost = sorted(base['targets_set'] - s['targets_set'])
        # 多语料时 target 由「各语料分头投票」决定（见 build_collocations.target_tag_of）
        soc = Counter(s['target_src'].get(w, '?') for w in s['targets'])
        print('   target 的投票来源：%s'
              % ', '.join('%s=%d' % kv for kv in soc.most_common()))
        print('\n' + '-' * 92)
        print('【%s】target 增量分解：净增 %s / 掉出去 %s'
              % (name, format(len(gained), ','), format(len(lost), ',')))
        bucket = Counter()
        bytag = Counter()
        for w in gained:
            fb = f_br.get(w, 0)
            tb = p_br.get(w, '?')
            if fb == 0:
                bucket['① Brown 里压根没出现'] += 1
            elif tb in TARGET_POS:
                bucket['② Brown 已是同词性，纯粹是频次被拉过门槛的补集'] += 1
            elif fb >= MIN_TARGET_FREQ:
                bucket['③ Brown 频次够但优势标签不同 → 被 PTB 释放'] += 1
                bytag[tb] += 1
            else:
                bucket['④ Brown 罕见（<5 次），靠 OANC 推过门槛'] += 1
        for k, v in bucket.most_common():
            print('   %s：%s' % (k, format(v, ',')))
        if bytag:
            print('   ③ 这批词在 Brown 里的原标签：%s'
                  % ', '.join('%s=%d' % kv for kv in bytag.most_common(12)))
            top_gained = sorted((w for w in gained if p_br.get(w) in bytag),
                                key=lambda w: -f_br[w])[:15]
            print('   ③ 里 Brown 频次最高的 15 个：%s'
                  % ', '.join('%s(%d,%s→%s)' % (w, f_br[w], p_br.get(w),
                                                s['pos_of'].get(w))
                              for w in top_gained))
        if lost:
            print('   掉出去的例子（Brown 是 target、合并后优势词性变了）：%s'
                  % ', '.join(lost[:15]))
        ind = sum(1 for w in gained if w in dict_words)
        print('   净增里 ECDICT 收录 %s / 未收录（缩写、拼写变体、术语）%s'
              % (format(ind, ','), format(len(gained) - ind, ',')))

    # ---------- 口语噪声到底有没有混进来 ----------
    print('\n' + '-' * 92)
    print('口语噪声的实际形状（`uh`/`um` 那批：它们是 target 吗？它们出现在搭配行里吗？）')
    print('%-8s %10s %10s %8s %10s' % ('词', 'A频次', 'B频次', 'A是target?', 'A出现在行里?'))
    rowsA = out[scenarios[0][0]]['rows']
    popA = Counter()
    for r in rowsA:
        popA[r[2]] += 1
    noise_rows = {r[2] for r in rowsA}
    for w in NOISE:
        fa = out[scenarios[0][0]]['freq'].get(w, 0)
        fb = (out[scenarios[1][0]]['freq'].get(w, 0)
              if len(scenarios) > 1 else 0)
        print('%-8s %10s %10s %8s %10s'
              % (w, format(fa, ','), format(fb, ','),
                 '是' if w in out[scenarios[0][0]]['targets_set'] else '否',
                 '是(%d)' % popA[w] if w in noise_rows else '否'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
