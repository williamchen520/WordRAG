# -*- coding: utf-8 -*-
"""临时：量「共现网络的边」到底有没有用 —— 决定门槛与排序。

上一份脚本（measure_cooccurrence_net.py）已经定了形状：
  形状 A（一阶搭配词之间的共现子图）有信号；形状 B（二阶扩展）救不回来
  （90% 的二阶词 support=1，投票后排出来还是通用词）。

这一份只解决**边**的三件事：

  E1 无向边的权重 = 两侧之和（对称性已实测：`chorus L opera 5` ↔ `opera R chorus 5`）。
     但表里还有**自配对**（`had–had` 281 / `time–time` 197 —— 同一个词在窗口里出现两次），
     必须先证它存在、再排掉。
  E2 PMI 门槛能不能把通用对滤掉？`had–time` 两侧合计 312 次（数量上最强），
     但它的 PMI 只有约 0.46；`chorus–opera` 只有 5 次，PMI 7.53。
     若门槛有效，「语义场骨架」才立得住 —— 否则最强的边永远是虚词互搭。
  E3 过了门槛还剩多少边？（太少 = 网络是空的；太多 = 没有结构）

用法（只读）：
    python tests/measure_cooc_edges.py
"""
import math
import os
import random
import sqlite3
import sys
import time

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
import brown_corpus                      # noqa: E402
import collocation                       # noqa: E402

COLLOC_DB = os.path.join(ROOT, 'data', 'collocations.db')
ZIPF_DB = os.path.join(ROOT, 'data', 'wordfreq.db')

SAMPLE = 200
TOP1 = 16
MIN_PMI = collocation.CONTENT_MIN_PMI


def pmi(c_pair, f_a, f_b, n_tok, window):
    """与 `build_collocations.pmi` 同一条公式（这里是**独立复算**，不许 import 它）。"""
    if c_pair <= 0 or f_a <= 0 or f_b <= 0:
        return 0.0
    return math.log((c_pair / float(n_tok * 2 * window)) /
                    ((f_a / float(n_tok)) * (f_b / float(n_tok))), 2)


def first_order(conn, w):
    by = {}
    for c, cnt, pmi_v, pos in conn.execute(
            'SELECT colloc, count, pmi, pos FROM collocations WHERE word = ?', (w,)):
        if pos not in brown_corpus.CONTENT_POS or pmi_v < MIN_PMI:
            continue
        if c == w:
            continue
        prev = by.get(c)
        if prev is None or cnt > prev[0]:
            by[c] = (cnt, pmi_v, pos)
    return sorted(by.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]))


def sep(t):
    print('\n' + '=' * 74)
    print(t)
    print('=' * 74)


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % COLLOC_DB, uri=True)
    zf = sqlite3.connect('file:%s?mode=ro' % ZIPF_DB, uri=True)
    try:
        meta = dict(conn.execute('SELECT key, value FROM meta').fetchall())
        n_tok = int(meta.get('corpus_tokens', 0) or 0)
        window = int(meta.get('window', 0) or 0)
        print('meta: corpus_tokens=%s window=%s' % (format(n_tok, ','), window))
        if not n_tok or not window:
            print('meta 缺 corpus_tokens/window —— 算不了 PMI，先修库')
            return

        common = [r[0] for r in zf.execute(
            'SELECT word FROM word_zipf WHERE zipf >= 4 ORDER BY zipf DESC')]
        targets = {r[0] for r in conn.execute('SELECT word FROM targets')}
        cand = [w for w in common if w in targets]
        random.seed(20261018)
        random.shuffle(cand)
        words = cand[:SAMPLE]

        # E1：自配对存在吗
        self_pairs = conn.execute(
            'SELECT COUNT(*) FROM collocations WHERE word = colloc').fetchone()[0]
        tot_rows = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
        print()
        print('【E1】自配对（word = colloc，同一个词在窗口里出现两次）：%s 行（占 %.2f%%）'
              % (format(self_pairs, ','), 100.0 * self_pairs / tot_rows))
        print('       → 做无向边时**必须排掉**，否则每个节点都有一条连自己的边')

        freq = dict(conn.execute('SELECT word, freq FROM targets'))
        edges_all = 0
        edges_pass = 0
        edges_ge2 = 0
        words_ok = 0
        t = 0.0
        samples = []
        dropped_generic = 0

        for w in words:
            first = first_order(conn, w)
            f16 = [x for x, _ in first[:TOP1]]
            if len(f16) < 3:
                continue
            t0 = time.perf_counter()
            ph = ','.join('?' * len(f16))
            rows = conn.execute(
                'SELECT word, colloc, count, pmi FROM collocations '
                'WHERE word IN (%s) AND colloc IN (%s)' % (ph, ph),
                f16 + f16).fetchall()
            t += time.perf_counter() - t0
            fset = set(f16)
            agg = {}
            for a, b, c, p in rows:
                if a == b or b not in fset:
                    continue
                # ⚠️ **只取 word < colloc 的那半**：`(a,L,b)` 与 `(b,R,a)` 是同一批事件，
                #    两边都加就是×2（第一版把 had–time 算成 624，真值 312）。
                #    取一半后再**把该 word 的两个 side 相加**，才是无向共现次数。
                if a > b:
                    continue
                prev = agg.get((a, b))
                if prev is None:
                    agg[(a, b)] = [c, p]
                else:
                    prev[0] += c
                    if p > prev[1]:
                        prev[1] = p
            edges_all += len(agg)
            passed = []
            for k, (c, _p) in agg.items():
                fa = freq.get(k[0], 0)
                fb = freq.get(k[1], 0)
                if fa <= 0 or fb <= 0:
                    continue
                p_total = pmi(c, fa, fb, n_tok, window)
                if c >= 2:
                    edges_ge2 += 1
                if p_total >= MIN_PMI:
                    edges_pass += 1
                    passed.append((k[0], k[1], c, p_total))
                else:
                    dropped_generic += 1
            if passed:
                words_ok += 1
            if len(samples) < 8 and len(passed) >= 4:
                passed.sort(key=lambda x: (-x[2], x[0]))
                samples.append((w, passed[:6], len(agg)))

        print()
        print('【E2/E3】PMI 门槛（≥ %.1f）滤掉了什么、留下了什么' % MIN_PMI)
        print('  无向边总数              ：%s（%d 个词）' % (format(edges_all, ','), len(words)))
        print('  共现 ≥2 次              ：%s（%.1f%%）'
              % (format(edges_ge2, ','), 100.0 * edges_ge2 / max(1, edges_all)))
        print('  **过 PMI 门槛**          ：%s（%.1f%%）'
              % (format(edges_pass, ','), 100.0 * edges_pass / max(1, edges_all)))
        print('  被门槛滤掉（多半是通用词互搭）：%s（%.1f%%）'
              % (format(dropped_generic, ','),
                 100.0 * dropped_generic / max(1, edges_all)))
        print('  至少留下 1 条边的词      ：%d / %d（%.1f%%）'
              % (words_ok, len(words), 100.0 * words_ok / max(1, len(words))))
        print('  单条 IN+IN 取数          ：%.2f ms/次' % (t / max(1, len(words)) * 1000))

        print()
        print('  留下来的最强几条（看像不像「语义场骨架」）：')
        for w, ps, n_all in samples:
            print('    %-12s(%d 条边里留 %d) %s'
                  % (w, n_all, len(ps),
                     ', '.join('%s–%s(%d,%.1f)' % (a, b, c, p) for a, b, c, p in ps)))

        # ---- 排序口径之争：V11.36 定的是「PMI 当门槛、次数当排序」，
        #      但那是为**搭配词**（要「多典型」）定的；**边**要的是「这两词有多抱团」，
        #      次数排序会让通用词互搭霸榜（had–time 624）。三种口径摆一起对看。
        sep('【E4】边怎么排：次数 还是 PMI')
        ord_samples = []
        gate_hi = 0
        for w in words:
            first = first_order(conn, w)
            f16 = [x for x, _ in first[:TOP1]]
            if len(f16) < 3:
                continue
            ph = ','.join('?' * len(f16))
            rows = conn.execute(
                'SELECT word, colloc, count FROM collocations '
                'WHERE word IN (%s) AND colloc IN (%s)' % (ph, ph),
                f16 + f16).fetchall()
            fset = set(f16)
            agg = {}
            for a, b, c in rows:
                if a == b or b not in fset or a > b:
                    continue
                agg[(a, b)] = agg.get((a, b), 0) + c
            scored = []
            for (a, b), c in agg.items():
                fa, fb = freq.get(a, 0), freq.get(b, 0)
                if fa <= 0 or fb <= 0:
                    continue
                scored.append((a, b, c, pmi(c, fa, fb, n_tok, window)))
            passed = [s for s in scored if s[3] >= MIN_PMI]
            gate_hi += sum(1 for s in passed if s[3] >= 3.0)
            if len(ord_samples) < 8 and len(passed) >= 4:
                by_cnt = sorted(passed, key=lambda s: (-s[2], s[0]))[:6]
                by_pmi = sorted(passed, key=lambda s: (-s[3], s[0]))[:6]
                ord_samples.append((w, by_cnt, by_pmi))
        print('  过 PMI≥1 的边里，PMI≥3 的还有 %d 条（门槛抬高到 3 也不会空）' % gate_hi)
        print()
        for w, bc, bp in ord_samples:
            print('    %-12s 按次数: %s' % (w, ', '.join('%s–%s(%d,%.1f)' % s for s in bc)))
            print('    %-12s 按 PMI : %s' % ('', ', '.join('%s–%s(%d,%.1f)' % s for s in bp)))

        # ---- 眼球会骗人，补一个客观指标：端点越「通用」（zipf 越高），边越没信息量。
        #      `many–people` 这种端点 zipf 都在 6 以上；`attitudes–knowledge` 在 4 上下。
        zmap = dict(zf.execute('SELECT word, zipf FROM word_zipf'))
        acc = {'count': [0.0, 0.0, 0, 0], 'pmi': [0.0, 0.0, 0, 0]}
        for w in words:
            first = first_order(conn, w)
            f16 = [x for x, _ in first[:TOP1]]
            if len(f16) < 3:
                continue
            ph = ','.join('?' * len(f16))
            rows = conn.execute(
                'SELECT word, colloc, count FROM collocations '
                'WHERE word IN (%s) AND colloc IN (%s)' % (ph, ph),
                f16 + f16).fetchall()
            fset = set(f16)
            agg = {}
            for a, b, c in rows:
                if a == b or b not in fset or a > b:
                    continue
                agg[(a, b)] = agg.get((a, b), 0) + c
            scored = []
            for (a, b), c in agg.items():
                fa, fb = freq.get(a, 0), freq.get(b, 0)
                if fa <= 0 or fb <= 0:
                    continue
                p = pmi(c, fa, fb, n_tok, window)
                if p >= MIN_PMI:
                    scored.append((a, b, c, p))
            if len(scored) < 6:
                continue
            for tag, lst in (('count', sorted(scored, key=lambda s: (-s[2], s[0]))[:6]),
                             ('pmi', sorted(scored, key=lambda s: (-s[3], s[0]))[:6])):
                zs = [zmap.get(s[0]) for s in lst] + [zmap.get(s[1]) for s in lst]
                zs = [z for z in zs if z is not None]
                acc[tag][0] += sum(zs) / max(1, len(zs))
                acc[tag][1] += sum(s[2] for s in lst) / 6.0
                acc[tag][2] += sum(1 for s in lst if s[2] <= 2)   # 证据只有 2 次的边
                acc[tag][3] += 1
        print()
        print('  客观对照（两种排序各取前 6 条，跨全部样本词取平均）：')
        print('    %-10s %14s %14s %16s' % ('排序', '端点平均 zipf', '平均共现次数', '证据≤2 次的边'))
        for tag, label in (('count', '按次数'), ('pmi', '按 PMI')):
            n = max(1, acc[tag][3])
            print('    %-10s %14.2f %14.1f %16.1f'
                  % (label, acc[tag][0] / n, acc[tag][1] / n, acc[tag][2] / n))
        print('    → 端点 zipf **越低越具体**（信号），证据≤2 次**越少越稳**（不是噪声）')
        print()
    finally:
        conn.close()
        zf.close()


if __name__ == '__main__':
    main()
