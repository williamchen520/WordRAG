# -*- coding: utf-8 -*-
"""临时：给「共现网络（T10 第 7 项）」定形状 —— 量出三个必须决定的问题。

第 5 项（搭配网络）已经给了「词 → 搭配词」的一阶表。第 7 项要的是**网络**，
但「网络」有两种可能的形状，做错一种就是白做：

  【形状 A｜内部边】一阶搭配词**彼此**之间共现吗？
      `fire` 的一阶词是 blaze/smoke/burn/flame —— 它们互相共现吗？
      如果答案是「几乎不」，那「网络」就是一堆孤立点，只有一阶表有价值。
  【形状 B｜二阶扩展】`W → c → c 的搭配词`，带出一阶里没有的词。

真问题不是能不能跑，是**跑出来的到底是什么**。三个必须量清的：

  Q1 内部边密度：一阶词之间到底有没有边？（决定形状 A 值不值得做）
     ⚠️ 第一版把「无向对」当分母、却按「两端各算一次」当分子，口径混了。
        更要紧的是：**密度高不等于有用** —— 全连通的团是一坨没有结构的blob，
        有价值的是**边的强弱**。所以这里同时量权重分布。
  Q2 二阶「新词」里有多少是**假新**—— 它其实是中心词的直接搭配词，
     只是排在一阶截断线之外。把它标成「二阶」就是说谎。
  Q3 二阶噪声的形状：屈折变形（use/used/using）与专名各占多少。
     **屈折变形要靠 `word_family.db` 的 stem 判**（量可以；做成实现就得先把
     「跨库依赖」这件事想清楚，不许顺手再写一套词干规则 —— 铁律 1）。

用法（只读，不写任何库）：
    python tests/measure_cooccurrence_net.py
"""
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
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
ZIPF_DB = os.path.join(ROOT, 'data', 'wordfreq.db')

SAMPLE = 200
TOP1 = 16          # 一阶取多少个（接口要显示的量级）
TOP2 = 20          # 每个一阶词再取多少个
CONTENT_MIN_PMI = collocation.CONTENT_MIN_PMI   # 不许自己再写一把尺子（铁律 1）


def sep(t):
    print('\n' + '=' * 74)
    print(t)
    print('=' * 74)


def first_order(conn, w):
    """与 `collocation.get_collocations` 同口径：实词 + PMI 门槛 + 次数排序。"""
    rows = conn.execute(
        'SELECT colloc, count, pmi, pos FROM collocations WHERE word = ?',
        (w,)).fetchall()
    out = []
    by_word = {}
    for c, cnt, pmi_v, pos in rows:
        if pos not in brown_corpus.CONTENT_POS:
            continue
        if pmi_v < CONTENT_MIN_PMI:
            continue
        # 同一个词可能左右两侧都有行：取次数大的那侧（与前端看到的一致）
        prev = by_word.get(c)
        if prev is None or cnt > prev[1]:
            by_word[c] = (c, cnt, pmi_v, pos)
    out = sorted(by_word.values(), key=lambda x: (-x[1], -x[2], x[0]))
    return out


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % COLLOC_DB, uri=True)
    fam = sqlite3.connect('file:%s?mode=ro' % FAMILY_DB, uri=True)
    zf = sqlite3.connect('file:%s?mode=ro' % ZIPF_DB, uri=True)
    try:
        # 夹具：常用词 ∩ 搭配库里有 target 的（不许抽「关系最多的词」——教训 28）
        common = [r[0] for r in zf.execute(
            'SELECT word FROM word_zipf WHERE zipf >= 4 ORDER BY zipf DESC')]
        targets = {r[0] for r in conn.execute('SELECT word FROM targets')}
        cand = [w for w in common if w in targets]
        random.seed(20261018)
        random.shuffle(cand)
        words = cand[:SAMPLE]
        print('夹具：zipf≥4 的常用词 ∩ 搭配库 target，随机取 %d 个（池子 %s）'
              % (len(words), format(len(cand), ',')))

        n_internal = 0      # 内部**无向边**条数（形状 A）
        n_possible = 0      # 内部边可能总数（作为密度分母）
        words_with_edge = 0
        # 权重分布：密度高不等于有用（全连通的团没有结构），要看强弱
        wt = {'count>=2': 0, 'count>=5': 0, 'count>=10': 0, 'pmi>=2': 0}
        edge_samples = []

        sec_total = 0       # 二阶词（去重后）
        sec_fake = 0        # 假新：其实是中心词的直接搭配词
        sec_true = 0        # 真新
        sec_infl = 0        # 与已有词同词族（屈折/派生重复）
        sec_proper = 0      # 疑似专名（Brown 标 np / 大写专名词性）

        rows_fetched = 0
        t_first = t_second = 0.0
        samples = []

        for w in words:
            t0 = time.perf_counter()
            first = first_order(conn, w)
            t_first += time.perf_counter() - t0
            if not first:
                continue
            f16 = [r[0] for r in first[:TOP1]]
            fall = {r[0] for r in first}
            fset = set(f16)

            # 形状 A：一阶词之间的边
            # ⚠️ **无向对**才是对的口径：一条边只在 (i<j) 时记一次，
            #    否则「两端各算一次」会让密度最高能到 200%。
            t0 = time.perf_counter()
            edges = {}
            for c in f16:
                cs = {r[0] for r in conn.execute(
                    'SELECT colloc FROM collocations WHERE word = ?', (c,))}
                rows_fetched += len(cs)
                for x in cs & fset:
                    if x != c:
                        edges[(c, x)] = True
            t_second += time.perf_counter() - t0
            # 无向去重：把 (a,b) 与 (b,a) 归一成一条
            und = {tuple(sorted(p)) for p in edges}
            n_internal += len(und)
            n_possible += len(f16) * (len(f16) - 1) // 2
            if und:
                words_with_edge += 1

            # 权重：对每条无向边取两端共现次数的**较小值**（保守口径：
            # 两侧计数不等时按弱的算，不许取大的把弱边说成强边）
            if und:
                wmap = {}
                for c in f16:
                    for cc, cnt in conn.execute(
                            'SELECT colloc, count FROM collocations WHERE word = ?',
                            (c,)):
                        if cc in fset and cc != c:
                            k = tuple(sorted((c, cc)))
                            v = wmap.get(k)
                            if v is None or cnt < v:
                                wmap[k] = cnt
                for k in und:
                    c = wmap.get(k, 0)
                    if c >= 2:
                        wt['count>=2'] += 1
                    if c >= 5:
                        wt['count>=5'] += 1
                    if c >= 10:
                        wt['count>=10'] += 1
                if len(edge_samples) < 6 and len(wmap) >= 5:
                    top = sorted(wmap.items(), key=lambda x: -x[1])[:5]
                    edge_samples.append((w, top))

            # 形状 B：二阶
            seen2 = {}
            for c in f16:
                for c2, cnt2, pmi2, pos2 in conn.execute(
                        'SELECT colloc, count, pmi, pos FROM collocations '
                        'WHERE word = ? ORDER BY count DESC LIMIT ?', (c, TOP2)):
                    if c2 == w or c2 in fset:
                        continue
                    if pos2 not in brown_corpus.CONTENT_POS or pmi2 < CONTENT_MIN_PMI:
                        continue
                    if c2 not in seen2:
                        seen2[c2] = (pos2, cnt2)
            sec_total += len(seen2)
            for c2 in seen2:
                if c2 in fall:
                    sec_fake += 1
                else:
                    sec_true += 1
                if seen2[c2][0] in ('np', 'nps', 'np$'):
                    sec_proper += 1

            # 屈折重复：与中心词或一阶词同词族（只读 word_family 的 stem，不写规则）
            if seen2:
                pool = list(seen2.keys()) + [w] + f16
                q = ','.join('?' * len(pool))
                stems = {}
                for wd, st in fam.execute(
                        'SELECT word, stem FROM family_stems WHERE word IN (%s)' % q,
                        pool):
                    stems.setdefault(wd, set()).add(st)
                base = set()
                for x in ([w] + f16):
                    base |= stems.get(x, set())
                for c2 in seen2:
                    if stems.get(c2, set()) & base:
                        sec_infl += 1

            if len(samples) < 8 and len(seen2) >= 6:
                samples.append((w, f16[:8], sorted(seen2)[:10]))

        sep('【Q1】形状 A：一阶搭配词彼此共现吗（网络成不成立）')
        print('样本 %d 个词，每个取前 %d 个一阶实词' % (len(words), TOP1))
        print('  理论可能的边数：%s' % format(n_possible, ','))
        print('  实际存在的边数：%s（密度 %.2f%%）'
              % (format(n_internal, ','), 100.0 * n_internal / max(1, n_possible)))
        print('  至少有一条内部边的词：%d / %d（%.1f%%）'
              % (words_with_edge, len(words), 100.0 * words_with_edge / max(1, len(words))))
        print('  → 密度接近 0 = 「网络」是一堆孤立点，形状 A 不值得做')
        print()
        print('  但**密度高不等于有用**（全连通的一坨没有结构），所以看强弱：')
        if n_internal:
            for k in ('count>=2', 'count>=5', 'count>=10'):
                print('    共现 ≥%-8s 的边：%6s 条（占无向边 %.1f%%）'
                      % (k.split('>=')[1], format(wt[k], ','),
                         100.0 * wt[k] / n_internal))
        print()
        print('  每个词最强的 5 条内部边（看它们像不像「该词的语义场骨架」）：')
        for w, top in edge_samples:
            print('    %-12s %s' % (w, ', '.join('%s–%s(%d)' % (a, b, c)
                                                for (a, b), c in top)))

        sep('【Q2】形状 B：二阶「新词」有多少是假新')
        print('  去重后二阶词：%s 个（平均每个中心词 %.1f 个）'
              % (format(sec_total, ','), sec_total / max(1, len(words))))
        if sec_total:
            print('  其中**其实是一阶直接搭配词**（排在截断线外）：%s 个（%.1f%%）'
                  % (format(sec_fake, ','), 100.0 * sec_fake / sec_total))
            print('  真新（一阶里压根没有）          ：%s 个（%.1f%%）'
                  % (format(sec_true, ','), 100.0 * sec_true / sec_total))
            print('  → 假新占大头的话，把它标成「二阶」就是说谎，'
                  '必须按 order=1 标或干脆不动它')

        sep('【Q3】二阶噪声的形状')
        if sec_total:
            print('  与中心词/一阶词**同词族**（use/used/using 这类）：%s 个（%.1f%%）'
                  % (format(sec_infl, ','), 100.0 * sec_infl / sec_total))
            print('  词性是专名（np 系）                          ：%s 个（%.1f%%）'
                  % (format(sec_proper, ','), 100.0 * sec_proper / sec_total))
            print('  → 屈折重复高的话，界面上会看到同一个词的三种形态，'
                  '去重就得依赖词族库（跨库依赖要想清楚，不许再写一套词干规则）')

        sep('【Q5】形状 B 能不能救：按「几个一阶词把它带出来」投票')
        # 二阶的脏，根因是**每个一阶词都会带来自己的通用高频搭配**
        # （`association` / `area` / `been`）。一个词如果被 5 个不同的
        # 一阶词都带出来，它多半真在语义场里；只被 1 个带出来的多半是那个词的私货。
        # 这与 V11.42 给 OANC target 用的「每语料各投一票」是同一条思路。
        sup_total = {}      # support -> 词数
        by_sup = {}         # support -> [词]
        sup_samples = []
        for w in words:
            first = first_order(conn, w)
            f16 = [r[0] for r in first[:TOP1]]
            if not f16:
                continue
            fall = {r[0] for r in first}
            sup = {}
            cnt = {}
            for c in f16:
                for c2, cnt2, pmi2, pos2 in conn.execute(
                        'SELECT colloc, count, pmi, pos FROM collocations '
                        'WHERE word = ? ORDER BY count DESC LIMIT ?', (c, TOP2)):
                    if c2 == w or c2 in f16:
                        continue
                    if pos2 not in brown_corpus.CONTENT_POS or pmi2 < CONTENT_MIN_PMI:
                        continue
                    sup[c2] = sup.get(c2, 0) + 1
                    if cnt2 > cnt.get(c2, 0):
                        cnt[c2] = cnt2
            for c2, s in sup.items():
                sup_total[s] = sup_total.get(s, 0) + 1
                by_sup.setdefault(s, []).append((w, c2))
            if len(sup_samples) < 8:
                top_sup = [x for x, _ in sorted(sup.items(),
                                                key=lambda kv: (-kv[1], kv[0]))[:10]]
                top_cnt = [x for x, _ in sorted(cnt.items(),
                                                key=lambda kv: (-kv[1], kv[0]))[:10]]
                if len(top_sup) >= 6:
                    sup_samples.append((w, top_sup, top_cnt))

        tot = sum(sup_total.values())
        print('  二阶词的 support 分布（被几个一阶词带出来）：')
        for s in sorted(sup_total):
            print('    support=%-2d  %6s 个词（%.1f%%）'
                  % (s, format(sup_total[s], ','), 100.0 * sup_total[s] / tot))
        print('  → support=1 占大头 = 确实是「某个一阶词的私货」，投票能压住')
        print()
        print('  同一批词，**按 support 排** vs **按共现次数排**（肉眼对比）：')
        for w, ts, tc in sup_samples:
            print('    %-12s 按票: %s' % (w, ', '.join(ts)))
            print('    %-12s 按次: %s' % ('', ', '.join(tc)))

        sep('【Q6】形状 A 的节点里有多少是「同一个词的两种形态」')
        dup = 0
        nodes_n = 0
        dup_samples = []
        for w in words:
            first = first_order(conn, w)
            f16 = [r[0] for r in first[:TOP1]]
            if not f16:
                continue
            nodes_n += len(f16)
            q = ','.join('?' * len(f16))
            st = {}
            for wd, s in fam.execute(
                    'SELECT word, stem FROM family_stems WHERE word IN (%s)' % q, f16):
                st.setdefault(wd, set()).add(s)
            seen = {}
            for x in f16:
                for s in st.get(x, ()):
                    if s in seen:
                        dup += 1
                        if len(dup_samples) < 6:
                            dup_samples.append((w, seen[s], x))
                        break
                for s in st.get(x, ()):
                    seen[s] = x
        print('  一阶节点共 %s 个，其中与前面某个节点**同词族**：%s 个（%.1f%%）'
              % (format(nodes_n, ','), format(dup, ','), 100.0 * dup / max(1, nodes_n)))
        for w, a, b in dup_samples:
            print('    %-14s %s / %s' % (w, a, b))
        print('  → 这个数字决定要不要靠词族库折叠（折叠=跨库读取，'
              '不是新写一套词干规则，但会引入依赖）')

        sep('【性能】')
        print('  一阶取数（Python 侧过滤）：%.2f ms/次' % (t_first / max(1, len(words)) * 1000))
        print('  一阶词的取数合计        ：%.2f ms/次（含形状 A 的扫描）'
              % (t_second / max(1, len(words)) * 1000))
        print('  平均每个词扫到的搭配行  ：%s 行' % format(rows_fetched // max(1, len(words)), ','))

        sep('【Q4】取数策略：一阶词的搭配怎么拿最省')
        # 三种写法比一下 —— 形状 A/B 都要「拿 16 个词的搭配」，写法决定代价。
        # ① 逐词查（现在的做法）② 单条 `IN (...) AND colloc IN (...)` ③ 窗口函数取每组 top-N
        import itertools
        sub = words[:30]
        t1 = t2 = t3 = 0.0
        n1 = n2 = n3 = 0
        for w in sub:
            first = first_order(conn, w)
            f16 = [r[0] for r in first[:TOP1]]
            if not f16:
                continue
            ph = ','.join('?' * len(f16))

            t0 = time.perf_counter()
            for c in f16:
                n1 += len(conn.execute(
                    'SELECT colloc FROM collocations WHERE word = ?', (c,)).fetchall())
            t1 += time.perf_counter() - t0

            t0 = time.perf_counter()
            n2 += len(conn.execute(
                'SELECT word, colloc FROM collocations WHERE word IN (%s) '
                'AND colloc IN (%s)' % (ph, ph), f16 + f16).fetchall())
            t2 += time.perf_counter() - t0

            t0 = time.perf_counter()
            n3 += len(conn.execute(
                'SELECT word, colloc FROM (SELECT word, colloc, '
                'ROW_NUMBER() OVER (PARTITION BY word ORDER BY count DESC) rn '
                'FROM collocations WHERE word IN (%s)) WHERE rn <= ?' % ph,
                f16 + [TOP2]).fetchall())
            t3 += time.perf_counter() - t0

        m = max(1, len(sub))
        print('  %-34s %10s %12s' % ('写法', '总行(30词)', 'ms/次'))
        print('  %-34s %10s %12.2f' % ('① 逐词查全部（现状）', format(n1, ','), t1 / m * 1000))
        print('  %-34s %10s %12.2f' % ('② 单条 IN+IN（只拿内部边）', format(n2, ','), t2 / m * 1000))
        print('  %-34s %10s %12.2f' % ('③ 窗口函数取每组 top-%d' % TOP2, format(n3, ','), t3 / m * 1000))
        print('  → ② 只够形状 A（内部边），形状 B 必须用 ③；'
              '③ 顺带解决「每组取多少」不许在代码里各写一份')

        sep('【样例】肉眼看语义场对不对')
        for w, f16, s2 in samples:
            print('  %-12s 一阶: %s' % (w, ', '.join(f16)))
            print('  %-12s 二阶: %s' % ('', ', '.join(s2)))
        print()
    finally:
        conn.close()
        fam.close()
        zf.close()


if __name__ == '__main__':
    main()
