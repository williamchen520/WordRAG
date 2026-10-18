# -*- coding: utf-8 -*-
"""临时：给「下一步做什么」提供能决定的数字，而不是凭印象排序候选。

讨论阶段就有两个候选，本脚本把它们的**收益与代价**数出来：

【A】`/api/word/<w>/network` 的 `LIMIT` 没有 `ORDER BY`（既存缺陷，路线图标「低难度/高价值」）
    判据不是「语法上不规范」，是**用户实际少看到了什么**：
      ① 有多少个常用词的 relations 行数 > max_nodes（= 真的被截断）；
      ② 被截掉的那批行里，V11.32 补进来的 11 种新类型占几成 ——
         如果截掉的全是新类型，那「补了 30 万条关系」对网络视野等于没补；
      ③ 物理顺序 = 插入顺序（id 升序）这一假设本身也要验（不许猜）。

【B】共现网络（T10 第 7 项，与第 5 项搭配网络同一条管线）
    第 5 项已经给了「词 → 搭配词」的一阶表。第 7 项要的是**二阶扩展**：
    「fire → blaze → ?」。真问题不是能不能跑，是**跑出来的是噪声还是信号**：
      ① 二阶能带来多少一阶里没有的新词（数量）；
      ② 这些新词跟中心词的关系有多远（三手共现的语义漂移）；
      ③ 噪声形状：低频词/高频虚词各占多少。

用法（只读，不写任何库）：
    python tests/measure_next_candidates.py
"""
import os
import sqlite3
import sys
import random

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

MAIN_DB = 'data/unified_db/vocabulary.db'
COLLOC_DB = 'data/collocations.db'

# V11.32 从 WordNet 源补进来的 11 个关系字段（小体量的那批）
# ⚠️ 这份名单是**枚举值**，不是猜的：上面先跑一次 Counter 拿到全部 21 种，
#    这里只是把「V11.32 新增」标出来用于分类统计。
NEW_TYPES = {
    'domain_topic', 'domain_region', 'verb_group', 'coordinate',
    'domain_usage', 'also_see', 'attribute', 'entailment', 'cause',
}

SAMPLE_WORDS = 300       # A 的样本量
SAMPLE_B = 200           # B 的样本量
MAX_NODES = 50           # query_network 的默认 max_nodes
TOP1 = 20                # 一阶取多少个搭配词
TOP2 = 20                # 每个一阶词再取多少个


def sep(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


def part_a(conn):
    sep('【A】network 的 LIMIT 无 ORDER BY：用户实际少看到了什么')

    # ① 先验证「物理顺序 = id 升序」这个假设（不许猜）
    #    取一个行数最多的词，看不加 ORDER BY 的前 N 行 id 是不是递增的
    w = conn.execute(
        'SELECT word, COUNT(*) n FROM relations GROUP BY word '
        'ORDER BY n DESC LIMIT 1').fetchone()
    ids = [r[0] for r in conn.execute(
        'SELECT id FROM relations WHERE word = ? LIMIT 200', (w[0],))]
    monotonic = all(ids[i] < ids[i + 1] for i in range(len(ids) - 1))
    print('物理顺序假设：%s 的前 200 行 id%s（%s）'
          % (w[0], '递增' if monotonic else '**不递增**',
             '假设成立 → 截断掉的就是最后插入的' if monotonic else '**假设不成立，下面结论作废**'))
    if not monotonic:
        return

    # ⚠️ 夹具不许选极端值（教训 28）：第一版抽的是「关系最多的 4000 个词」，
    #    它们必然 100% 被截断 —— 那个数字是抽样造出来的，不是缺陷的规模。
    #    真实使用分布 = **用户会查的常用词**，所以从 wordfreq 的 zipf ≥ 4 里抽，
    #    再取交集「relations 里确实有关系的」。
    zf = sqlite3.connect('data/wordfreq.db')
    try:
        common = [r[0] for r in zf.execute(
            'SELECT word FROM word_zipf WHERE zipf >= 4 ORDER BY zipf DESC')]
    finally:
        zf.close()
    random.seed(20261018)
    random.shuffle(common)
    words = []
    for wd in common:
        if len(words) >= SAMPLE_WORDS:
            break
        n = conn.execute(
            'SELECT COUNT(*) FROM relations WHERE word = ?', (wd,)).fetchone()[0]
        if n > 0:
            words.append(wd)
    print('夹具：wordfreq zipf≥4 的常用词里随机取在 relations 有关系的 %d 个' % len(words))

    truncated = 0
    total_rows = 0
    seen_rows = 0
    new_in_all = 0        # 全部行里的新类型条数
    new_in_seen = 0       # 前 50 行（可见）里的新类型条数
    types_all = {}
    types_seen = {}
    words_with_new_hidden = 0   # 「有新类型但一个都没露出来」的词数
    words_with_new = 0

    for wd in words:
        rows = conn.execute(
            'SELECT relation_type FROM relations WHERE word = ?', (wd,)).fetchall()
        n = len(rows)
        total_rows += n
        if n > MAX_NODES:
            truncated += 1
        seen = rows[:MAX_NODES]
        seen_rows += len(seen)
        for r in rows:
            types_all[r[0]] = types_all.get(r[0], 0) + 1
            if r[0] in NEW_TYPES:
                new_in_all += 1
        nw_all = sum(1 for r in rows if r[0] in NEW_TYPES)
        nw_seen = 0
        for r in seen:
            types_seen[r[0]] = types_seen.get(r[0], 0) + 1
            if r[0] in NEW_TYPES:
                new_in_seen += 1
                nw_seen += 1
        if nw_all > 0:
            words_with_new += 1
            if nw_seen == 0:
                words_with_new_hidden += 1

    print()
    print('样本 %d 个词（每个词库里 > 8 条关系）' % len(words))
    print('  真的被截断（行数 > %d）的词：%d 个（%.1f%%）'
          % (MAX_NODES, truncated, 100.0 * truncated / len(words)))
    print('  全部关系行 %s 条，可见 %s 条（可见率 %.1f%%）'
          % (format(total_rows, ','), format(seen_rows, ','),
             100.0 * seen_rows / total_rows))

    print()
    print('新类型（V11.32 补的 11 种）在视野里的占比：')
    print('  库里全部：%s 条（占 %.2f%%）'
          % (format(new_in_all, ','), 100.0 * new_in_all / total_rows))
    print('  用户可见：%s 条（占 %.2f%%）'
          % (format(new_in_seen, ','), 100.0 * new_in_seen / seen_rows))
    if new_in_all:
        rate = 100.0 * new_in_seen / new_in_all
        print('  → **漏看率 %.1f%%**：库里每 %d 条新类型关系，用户只看得到 1 条'
              % (100 - rate, max(1, round(new_in_all / max(1, new_in_seen)))))

    print()
    print('有新增类型的词 %d 个，其中**一个都没露出来**的：%d 个（%.1f%%）'
          % (words_with_new, words_with_new_hidden,
             100.0 * words_with_new_hidden / max(1, words_with_new)))

    print()
    print('可见 vs 全部的类型分布（前 8 行，按全部条数排）：')
    print('  %-22s %10s %10s %8s' % ('类型', '库里全部', '用户可见', '可见率'))
    for t, n in sorted(types_all.items(), key=lambda x: -x[1])[:8]:
        s = types_seen.get(t, 0)
        print('  %-22s %10s %10s %7.1f%%'
              % (t, format(n, ','), format(s, ','), 100.0 * s / n))

    print()
    print('  ↑ 若「可见率」明显偏低的那几行恰好都是 V11.32 的新类型，'
          '这个缺陷就是真的（补了数据但看不见），值得修。')


def part_b(conn):
    sep('【B】共现网络（二阶扩展）：带来的是信号还是噪声')

    # 抽样：collocations 里有搭配的 target
    words = [r[0] for r in conn.execute(
        'SELECT word, COUNT(*) n FROM collocations GROUP BY word '
        'ORDER BY n DESC LIMIT 3000 OFFSET 300')]
    random.seed(20261018)
    words = random.sample(words, min(SAMPLE_B, len(words)))

    # ⚠️ 判据不许空转（教训 6）：第一版用「colloc_freq ≤ 5」判噪声，实测 0%，
    #    因为表里每个 colloc 都是过了门槛的 target，频次本来就不低 —— 那是判了个恒真。
    #    真噪声是**虚词**（API 自己就是按 content/function 分组的，
    #    口径与 `collocation.py::_item` 一致，不许自己另造一把尺子）。
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   '..', 'web_service'))
    import brown_corpus
    CONTENT_POS = brown_corpus.CONTENT_POS

    new_total = 0
    n_content = 0
    n_function = 0
    samples = []
    first_order_total = 0

    for wd in words:
        # 一阶：左右都算，排序与 API 一致（count DESC，教训 9：口径必须相同）
        first = [r for r in conn.execute(
            'SELECT colloc, count, pmi, pos FROM collocations '
            'WHERE word = ? ORDER BY count DESC LIMIT ?', (wd, TOP1 * 2))]
        first_order_total += conn.execute(
            'SELECT COUNT(*) FROM collocations WHERE word = ?', (wd,)).fetchone()[0]
        fset = {r[0] for r in first}

        # 二阶：对每个一阶词再取它的搭配词
        seen2 = {}      # word -> pos
        for r in first[:TOP1]:
            for r2 in conn.execute(
                    'SELECT colloc, count, pmi, pos FROM collocations '
                    'WHERE word = ? ORDER BY count DESC LIMIT ?', (r[0], TOP2)):
                c = r2[0]
                if c == wd or c in fset or c in seen2:
                    continue
                seen2[c] = r2[3]
                new_total += 1
                if r2[3] in CONTENT_POS:
                    n_content += 1
                else:
                    n_function += 1
        if len(samples) < 6 and len(seen2) > 8:
            cont = [w for w, p in seen2.items() if p in CONTENT_POS]
            fn = [w for w, p in seen2.items() if p not in CONTENT_POS]
            samples.append((wd, sorted(cont)[:10], sorted(fn)[:6]))

    print('样本 %d 个词（每个都有一阶搭配）' % len(words))
    print()
    print('一阶：平均每个词 %s 条搭配行（这是现在已经有的）'
          % format(first_order_total // max(1, len(words)), ','))
    print('二阶扩展出来的新词：%s 个（平均每个中心词 %s 个）'
          % (format(new_total, ','), new_total // max(1, len(words))))
    print()
    if new_total:
        print('二阶新词的成分（content/function 口径 = API 自己的分组）：')
        print('  实词（有信息量）：%s 个（%.1f%%）'
              % (format(n_content, ','), 100.0 * n_content / new_total))
        print('  虚词（噪声）    ：%s 个（%.1f%%）'
              % (format(n_function, ','), 100.0 * n_function / new_total))
        print('  → 若虚词占大头，二阶 = 把「共现窗口里什么词都有」放大成答案')

    print()
    print('样例（肉眼看「实词那一列像不像同一语义场、虚词那一列是不是废话」）：')
    for wd, cont, fn in samples:
        print('  %-14s 实词: %s' % (wd, ', '.join(cont)))
        print('  %-14s 虚词: %s' % ('', ', '.join(fn)))


def main():
    a = sqlite3.connect(MAIN_DB)
    a.row_factory = None
    try:
        part_a(a)
    finally:
        a.close()

    b = sqlite3.connect(COLLOC_DB)
    try:
        part_b(b)
    finally:
        b.close()

    print()


if __name__ == '__main__':
    main()
