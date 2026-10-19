# -*- coding: utf-8 -*-
"""
候选⑤ 测量：`_build_citations` 的静默截断 —— 丢了什么、丢了多少、影响谁。

⚠️ **先证伪上一版的记述，再动手。** V11.58 交接单上写的是
    「引用数据上限 20 条（`take` 有 927 条关系）没在 prompt 里报数」
这句话里有**两处**靠不住：

  1. 「927 条」是 **`query_network` 那个 1 跳接口**的报数（V11.44 的探针），
     不是 `_build_citations` 吃的那份数据。两份数据来自**两个不同的查询**。
  2. `_build_citations` 吃的是 `query_word_info()` 造出来的 `relations`
     （`ai_helper.py:771–802`），而那里有**一个上一版没注意到的放大**：
     一行 `relations` 若 `sources` 是 `["kaikki","etymonline"]`，会被**展开成两条**
     （`for i, src in enumerate(sources_list)`）。所以「条数」既不是行数，
     也不是 20 —— 得按展开后的条目数算。

本脚本**不 import ai_helper**（铁律 25：独立复算不许调用被测函数），
自己从 `vocabulary.db` 把同一份数据按同一套规则重放，再和被测函数对账。

三条规则必须**分开报**，混在一起就会把数放大：
    · per-type 上限 5  —— 每个 `relation_type` 只取前 5 条（按字典遍历顺序，不是价值顺序）
    · total  上限 20   —— 一满就 `return`（在**内层**循环里，后面的类型/词/源全部不再看）
    · `seen` 去重      —— 同一 `(src, slot, word, target, rel_type)` 只留一次；
                          而 `slot` 恒等于 `f"{src} / {rel_type}"`，所以**它几乎永远不生效**

运行：
    ./venv_rag/Scripts/python.exe tests/measure_citation_truncation.py
"""
import io
import json
import os
import sqlite3
import sys
from collections import Counter, OrderedDict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

CAP_PER_TYPE = 5
CAP_TOTAL = 20


def head(title):
    print()
    print('=' * 78)
    print(title)
    print('=' * 78)


def pct(a, b):
    return 0.0 if not b else 100.0 * a / b


def expand(conn, word):
    """复刻 query_word_info() 的展开：一行 → 每个 source 一条。返回 OrderedDict[type] -> [entry]"""
    out = OrderedDict()
    for row in conn.execute(
            'SELECT relation_type, target, sources FROM relations WHERE word = ?', (word,)):
        rel_type = row['relation_type'] or 'unknown'
        target = row['target'] or ''
        raw = row['sources']
        try:
            srcs = json.loads(raw) if raw else []
        except (ValueError, TypeError):
            srcs = []
        if not srcs:
            srcs = ['未知']
        for src in srcs:
            out.setdefault(rel_type, []).append({
                'target': target,
                'source': src,
                'slot': '%s / %s' % (src, rel_type),
            })
    return out


def replay(types, word, cap_per_type=CAP_PER_TYPE, cap_total=CAP_TOTAL):
    """
    严格照 `_build_citations` 的循环写（含那个在**内层** `return` 的坑）。
    返回 dict：kept / unlimited / drop_per_type / drop_total / types_seen / types_zero / dup
    """
    seen = set()
    kept = 0
    drop_pt = 0
    drop_total = 0
    unlimited = 0
    dup = 0
    got = Counter()
    hit_total = False
    for rel_type, rel_list in types.items():
        count = 0
        for r in rel_list:
            src, slot, target = r['source'], r['slot'], r['target']
            key = (src, slot, word, target, rel_type)
            if key in seen:
                dup += 1
                continue
            seen.add(key)
            unlimited += 1
            if count >= cap_per_type:
                drop_pt += 1
                continue
            if hit_total:
                drop_total += 1
                continue
            count += 1
            kept += 1
            got[rel_type] += 1
            if kept >= cap_total:
                hit_total = True
    return {
        'kept': kept, 'unlimited': unlimited,
        'drop_per_type': drop_pt, 'drop_total': drop_total, 'dup': dup,
        'types_seen': len(types),
        'types_zero': sum(1 for t in types if got.get(t, 0) == 0),
        'got': got,
    }


def main():
    if not os.path.exists(DB):
        print('找不到库：%s' % DB)
        return 1
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # ------------------------------------------------------------------ A
    head('A. 先证伪「927 条」：喂进 _build_citations 的到底是什么量级')
    n_rows = conn.execute('SELECT COUNT(*) FROM relations').fetchone()[0]
    lens = Counter()
    for (s,) in conn.execute('SELECT sources FROM relations'):
        try:
            lens[len(json.loads(s)) if s else 0] += 1
        except (ValueError, TypeError):
            lens['坏 JSON'] += 1
    n_multi = sum(v for k, v in lens.items() if isinstance(k, int) and k > 1)
    n_expanded = sum(k * v for k, v in lens.items() if isinstance(k, int))
    print('relations 行数                : %s' % format(n_rows, ','))
    print('sources 数组长度分布          : %s'
          % ', '.join('%s->%s' % (k, format(lens[k], ','))
                      for k in sorted([x for x in lens if isinstance(x, int)])))
    print('多源行（会展开成 >1 条）      : %s（%.2f%%）'
          % (format(n_multi, ','), pct(n_multi, n_rows)))
    print('展开后的「条目数」            : %s'
          % format(n_expanded, ','))
    print()
    print('⚠️ 所以「条数」有三种口径，抄错了就差一倍：')
    print('   行数 %s → 展开后条目 %s → 进入 citations 的 %s'
          % (format(n_rows, ','), format(n_expanded, ','), '≤20'))

    # ------------------------------------------------------------------ B
    head('B. 样本：取「关系数最多的前 300 个词」（最坏情况，不是平均值）')
    top = conn.execute(
        'SELECT word, COUNT(*) c FROM relations GROUP BY word ORDER BY c DESC LIMIT 300'
    ).fetchall()
    print('这些词的 relations 行数：min=%d / median=%d / max=%d'
          % (top[-1]['c'], top[len(top) // 2]['c'], top[0]['c']))
    print('⚠️ 故意取最坏情况：截断在长尾里根本看不见，取平均会把问题平均掉（铁律 38）')

    # ------------------------------------------------------------------ C
    head('C. 按 _build_citations 的三条规则重放（独立实现，不 import 被测代码）')
    tot = Counter()
    capped_words = 0
    zero_type_words = 0
    per_word = []
    for row in top:
        w = row['word']
        types = expand(conn, w)
        r = replay(types, w)
        per_word.append((w, r))
        for k in ('kept', 'unlimited', 'drop_per_type', 'drop_total', 'dup',
                  'types_seen', 'types_zero'):
            tot[k] += r[k]
        if r['drop_per_type'] or r['drop_total']:
            capped_words += 1
        if r['types_zero']:
            zero_type_words += 1

    n = len(top)
    print('300 个词合计：')
    print('  展开后可引用的条目           : %s（平均每词 %.1f）'
          % (format(tot['unlimited'], ','), tot['unlimited'] / n))
    print('  实际进入 citations 的        : %s（平均每词 %.1f）'
          % (format(tot['kept'], ','), tot['kept'] / n))
    print('  被 per-type 上限 5 砍掉的    : %s' % format(tot['drop_per_type'], ','))
    print('  被 total  上限 20 砍掉的     : %s' % format(tot['drop_total'], ','))
    print('  被 seen 去重吃掉的（不是截断）: %s' % format(tot['dup'], ','))
    print()
    lost = tot['drop_per_type'] + tot['drop_total']
    print('  真截断总量                   : %s / %s  = %.1f%%'
          % (format(lost, ','), format(tot['kept'] + lost, ','),
             pct(lost, tot['kept'] + lost)))
    print('  被截断过的词                 : %d / %d（%.1f%%）'
          % (capped_words, n, pct(capped_words, n)))
    print('  「至少一个类型 0 条」的词    : %d / %d（%.1f%%）'
          % (zero_type_words, n, pct(zero_type_words, n)))

    # ------------------------------------------------------------------ D
    head('D. total 上限 20 的「饿死」：一个词就能把 20 条吃满吗')
    # 20 一满就 return，而遍历顺序是 词→类型→条目，所以**同一个词的后面那些类型先被饿死**。
    full_by_first = 0
    first_type_killed = Counter()
    for w, r in per_word[:60]:
        types = expand(conn, w)
        # 只看第一个词自己：按同样规则跑到 20
        acc = 0
        killed_at = None
        for rel_type, rel_list in types.items():
            if acc >= CAP_TOTAL:
                break
            for i, e in enumerate(rel_list):
                if i >= CAP_PER_TYPE or acc >= CAP_TOTAL:
                    break
                acc += 1
                if acc >= CAP_TOTAL:
                    killed_at = rel_type
                    break
            if killed_at:
                break
        if killed_at:
            full_by_first += 1
            first_type_killed[killed_at] += 1
    print('前 60 个词里，**一个词自己的关系**就能凑满 20 条的：%d 个（%.1f%%）'
          % (full_by_first, pct(full_by_first, 60)))
    print('凑满时正走到哪个类型（= 它后面的类型全部饿死）：')
    for t, c in first_type_killed.most_common(8):
        print('  %-28s %d 词' % (t, c))
    print()
    print('⚠️ 也就是说：单词本里同时问两个词时，**第二个词在 total 满之后一条都进不来**。')

    # ------------------------------------------------------------------ E
    head('E. per-type 上限 5 按「什么顺序」取 —— 不是价值顺序')
    # query_word_info 用的是 `SELECT * FROM relations WHERE word = ?`，**没有 ORDER BY**。
    # 实测走 `idx_relations_word_type(word, relation_type)` → 返回顺序是
    # **relation_type 的字母序**（不是物理顺序、也不是任何价值序）。
    # 这一点很关键：`derivation` 在字母序里排第 2，而它的条数往往最多
    # （`time` 有 1,182 条）→ 它稳定地占满 per-type 的 5 个名额，并先吃掉 total 配额。
    plan = conn.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM relations WHERE word = 'take'").fetchall()
    print('查询计划：')
    for r in plan:
        print('  ', tuple(r)[-1])
    idx_sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name='idx_relations_word_type'").fetchone()
    print('索引定义：', idx_sql[0] if idx_sql else '（不存在）')
    seq = [r[0] for r in conn.execute(
        "SELECT relation_type FROM relations WHERE word='take'")]
    print('`take` 的返回顺序（前 12 个类型）：', seq[:12])
    print('类型首次出现顺序（= 字母序）：', list(dict.fromkeys(seq)))
    print()
    print('⚠️ 这是**字母序**，不是价值序：`antonym` 永远排第一、`derivation` 永远第 2、')
    print('   `synonym` / `verb_group` 永远最后 —— 与「哪种关系更有信息量」无关。')
    print()
    print('抽样 3 个词，看「前 5 条」落在哪个源上（这决定 AI 只能看到谁的引用）：')
    for w in ('take', 'time', 'run'):
        types = expand(conn, w)
        print('  [%s]' % w)
        for rel_type, rel_list in list(types.items())[:4]:
            first5 = rel_list[:5]
            srcs = Counter(e['source'] for e in first5)
            print('    %-22s 前5条的源: %s   （该类型共 %d 条）'
                  % (rel_type, dict(srcs), len(rel_list)))

    # ------------------------------------------------------------------ F
    head('F. 类型覆盖率：20 条里还剩几个类型有代表')
    ratio = []
    for w, r in per_word[:60]:
        if r['types_seen']:
            ratio.append(pct(r['types_seen'] - r['types_zero'], r['types_seen']))
    ratio.sort()
    if ratio:
        print('前 60 词，类型覆盖率：min=%.1f%% / median=%.1f%% / max=%.1f%%'
              % (ratio[0], ratio[len(ratio) // 2], ratio[-1]))
        print('  覆盖率 < 50%% 的词：%d / %d'
              % (sum(1 for x in ratio if x < 50), len(ratio)))

    # ------------------------------------------------------------------ G
    head('G. seen 去重是不是空转（slot 恒等于 源/类型）')
    dup_total = sum(r['dup'] for _, r in per_word)
    print('去重吃掉的条数（300 词合计）: %s' % format(dup_total, ','))
    print('⚠️ slot 恒等于 f"{src} / {rel_type}"，而 key 里已经有 (src, rel_type)，')
    print('   所以去重只能抓到「同一 target 同一源同一类型出现两次」—— 那是数据本身的重复，')
    print('   不是跨类型重复。它**不该被算成截断**，本脚本单列就是为了不把它混进去。')

    # ------------------------------------------------------------------ H
    head('H. 结论')
    print('要改的是「不报数」，不是「不截断」：')
    print('  · 20 条上限有理由（prompt 体积），但**必须把「砍了多少」说出来**；')
    print('  · per-type 5 条按 **relation_type 的字母序**取（见 §E：`antonym` 永远第一、')
    print('    `derivation` 永远第二、`synonym` 永远最后），不是价值顺序 —— 边界里要说；')
    print('  · 「截断」与「去重」必须分两个数报，混在一起会虚报损失。')
    conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
