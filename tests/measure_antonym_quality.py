#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""反义关系纯度测量（只读，不改任何数据）

RELATION_ROADMAP.md 第 2 项「反义清洗 + 细分」的前置测量。
路线图里只写了一个基线数字（13.0% 是「给原词加否定词缀」），
但「清洗」要清什么、「细分」能分出什么，必须先把各类噪声分开量。

用法：
    python tests/measure_antonym_quality.py            # 全部 8 节
    python tests/measure_antonym_quality.py --section 3

设计原则（都是本项目踩过的坑）：
- 只读。`mode=ro` 打开主库，绝不写。
- 每个百分比都同时打印**分子/分母**，不给孤零零的百分数。
- 分类规则**不在这里再写一遍**，一律 import `data_processing/antonym_taxonomy.py`
  （铁律 1）。所以本脚本报出来的四类分布，就是回填脚本会写进库的那四类。
- 判据落在**数据侧**：一个词「是不是词条」看它在不在 WordNet 词条库
  （人工编目、147,306 个），不看字符串像不像。
- 查询走索引、分批 IN。第一版把 136 万条 kaikki 词条读进 Python set，
  直接把整个进程组 OOM 杀掉（连父 shell 一起）；第二版用 `LIKE '%比较级%'`
  对 516 万分类行做全表子查询，同样被杀。
"""
import argparse
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

from antonym_taxonomy import (  # noqa: E402
    JUNK_CHARS, JUNK_MARKERS, NEGATION_PREFIXES, NEGATION_PREFIXES_STRICT,
    NEGATION_PREFIXES_ASSIMILATED, KINDS, KIND_TO_LABEL,
    build_lexicon, classify, is_structurally_invalid, split_negation,
    _membership,
)

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')


def connect():
    if not os.path.exists(DB):
        raise SystemExit('主库不存在：%s' % DB)
    return sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)


def load_antonyms(conn):
    """(id, word, target, sources)"""
    return conn.execute(
        "SELECT id, word, target, sources FROM relations WHERE relation_type='antonym'"
    ).fetchall()


def pct(n, d):
    return '%d/%d = %.2f%%' % (n, d, (100.0 * n / d) if d else 0.0)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


# ------------------------------------------------------------------ 1
def sec_overview(conn):
    says('§1 总量与形态：这些行到底是什么')
    rows = load_antonyms(conn)
    pairs = {(r[1], r[2]) for r in rows}
    undirected = {tuple(sorted(p)) for p in pairs}
    mirrored = sum(1 for w, t in pairs if (t, w) in pairs)
    print('行数                        %d' % len(rows))
    print('不重复的 (word,target)      %d' % len(pairs))
    print('不重复的无向对 {A,B}        %d' % len(undirected))
    print('镜像行（A->B 且 B->A 都有） %s' % pct(mirrored, len(pairs)))
    print('出现过的词形数              %d' % len({r[1] for r in rows}))

    print('\n按来源：')
    for s, n in conn.execute(
        "SELECT sources, count(*) FROM relations WHERE relation_type='antonym' "
        "GROUP BY 1 ORDER BY 2 DESC"
    ):
        print('  %-22s %d' % (s, n))

    print('\n每个词挂了多少个反义词（前 12）：')
    for w, n in Counter(r[1] for r in rows).most_common(12):
        print('  %-14s %d' % (w, n))
    print('\n读法：镜像行占一半以上**不是**缺陷 —— 反义是对称关系，按 `WHERE word=?`')
    print('查询时两个方向都得有，否则 hot 会看不到 cold。要查的是**同一个词下挂的那一串**')
    print('是不是都成立（见 §3、§5）。')


# ------------------------------------------------------------------ 2
def sec_structural_junk(conn):
    says('§2 结构非法：目标根本不是词形（模板/注解泄漏）')
    rows = load_antonyms(conn)
    multi = sorted({r[2].lower() for r in rows if ' ' in r[2]})
    multi_ok = _membership(conn, 'kaikki', multi)

    punct = [r for r in rows if any(ch in JUNK_CHARS for ch in r[2])]
    marker = [r for r in rows if any(m in r[2].lower() for m in JUNK_MARKERS)]
    multi_notlemma = [r for r in rows if ' ' in r[2] and r[2].lower() not in multi_ok]
    invalid = [r for r in rows
               if is_structurally_invalid(r[2].lower(), multi_ok)]

    print('含非词字符（括号/引号/冒号…）  %s' % pct(len(punct), len(rows)))
    for _, w, t, s in punct[:10]:
        print('   %-26s -> %r' % (w, t))
    print('\n含已知模板片段              %s' % pct(len(marker), len(rows)))
    for _, w, t, s in marker[:8]:
        print('   %-26s -> %r' % (w, t))
    print('\n多词目标                    %s' % pct(len(multi), len(rows)))
    print('  其中是多词词条            %s  ← 合法（definite article / for-pay）'
          % pct(len(multi_ok), len(multi)))
    print('  其中不是词条              %d  ← 义项注解被当成词' % len(multi_notlemma))
    for _, w, t, s in multi_notlemma[:10]:
        print('   %-26s -> %r' % (w, t))
    print('\n合计判为无效条目            %s' % pct(len(invalid), len(rows)))
    print('\n⚠️ 判据只说「结构上不可能是词形」，不判语义对错 ——')
    print('   `buy -> cheap` 结构完全合法，是义项拍平问题（见 §5），这里不碰。')


# ------------------------------------------------------------------ 3
def sec_negation(conn):
    says('§3 否定词缀派生：**派生 ≠ 噪声**（本节推翻了路线图的基线）')
    rows = load_antonyms(conn)
    pairs = [(r[1].lower(), r[2].lower()) for r in rows]
    lex = build_lexicon(conn, pairs)
    print('判据落点：一个词是不是**词条**，取 WordNet 词条库。')
    print('本次判定涉及的 wordnet 词条 %d 个（全库 147,306 个，人工编目）。'
          % len(lex.wordnet_lemmas))
    print('⚠️ 不能用 kaikki 判：它 1.36M 词条，连 `nonabhorrent` 都收，判不出来。')

    for label, pl in (('严格表（%d 个现代否定前缀）' % len(NEGATION_PREFIXES_STRICT),
                       NEGATION_PREFIXES_STRICT),
                      ('放宽表（+ 同化/词源变体，共 %d 个）' % len(NEGATION_PREFIXES),
                       NEGATION_PREFIXES)):
        hits = [split_negation(w, t, pl) for w, t in pairs]
        hits = [h for h in hits if h]
        # 单向计数 = 只看 target 侧带前缀（路线图基线就是这个口径）
        one_dir = sum(1 for w, t in pairs if any(t == p + w for p in pl))
        print('\n%s' % label)
        print('  命中（双向）%s' % pct(len(hits), len(rows)))
        print('  命中（单向，仅 target 带前缀）%s  ← 路线图 §5.1 的 13.0%% 是这个口径'
              % pct(one_dir, len(rows)))

        buckets = Counter()
        for base, pre, _ in hits:
            b_in = base in lex.wordnet_lemmas
            p_in = pre in lex.wordnet_lemmas
            if b_in and p_in:
                buckets['两侧都是词条（真反义，happy/unhappy）'] += 1
            elif b_in and not p_in:
                buckets['带前缀侧不是词条（词表未收，nonabhorrent）'] += 1
            elif p_in and not b_in:
                buckets['基形不是词条（逆构/黏着基形，finity/infinity）'] += 1
            else:
                buckets['两侧都不是词条（冷僻，unhittable）'] += 1
        for k, v in buckets.most_common():
            print('   %-44s %s' % (k, pct(v, len(rows))))
        per = Counter(h[2] for h in hits)
        print('   按前缀 top8：' + ', '.join('%s=%d' % kv for kv in per.most_common(8)))

    print('\n[结论] 「否定词缀派生」是**构词方式**，不是**噪声标签**。')
    print('       路线图 §5.1 把整个 13.0% 当成噪声，是**口径过宽**：')
    print('       其中大部分是 happy/unhappy、possible/impossible 这类真反义。')
    print('       真正的噪声只是「带前缀那一侧根本没有词条」的那一桶。')


# ------------------------------------------------------------------ 4
def sec_pos_and_gradability(conn):
    says('§4 语义细分（互补/等级/关系）到底能不能机械判定')
    rows = load_antonyms(conn)
    print('反义行 %d 条，逐条看判定依据是否可得：' % len(rows))

    # 4.1 POS：只有 wordnet 侧的分类槽带 pos
    pos_by_rel = {}
    for rid, extra in conn.execute(
        "SELECT relation_id, extra FROM relation_categories "
        "WHERE relation_id IN (SELECT id FROM relations WHERE relation_type='antonym')"
    ):
        if not extra or 'pos' not in extra:
            continue
        m = re.search(r'"pos"\s*:\s*"([^"]+)"', extra)
        if m:
            pos_by_rel.setdefault(rid, set()).add(m.group(1))
    print('\n[4.1] 有 POS 的反义行  %s' % pct(len(pos_by_rel), len(rows)))
    for p, n in Counter(p for s in pos_by_rel.values() for p in s).most_common():
        print('   %-12s %d' % (p, n))

    # 4.2 可分级性：库里有比较级/最高级屈折的词，才算可分级
    lex = build_lexicon(conn, [(r[1].lower(), r[2].lower()) for r in rows])
    print('\n[4.2] 库里有比较级/最高级屈折的词  %d 个' % len(lex.gradable_words))
    both = sum(1 for r in rows
               if r[1].lower() in lex.gradable_words
               and r[2].lower() in lex.gradable_words)
    either = sum(1 for r in rows
                 if r[1].lower() in lex.gradable_words
                 or r[2].lower() in lex.gradable_words)
    print('   反义对两侧**都**可分级   %s  ← 有证据判为「等级反义」'
          % pct(both, len(rows)))
    print('   至少一侧可分级           %s' % pct(either, len(rows)))

    print('\n[4.3] 判定结论：')
    print('   「等级反义」有数据侧证据（两侧都有比较级）→ 可判定，只覆盖上面那一批。')
    print('   「互补反义」「关系反义」**没有任何**可机械引用的数据：')
    print('     - WordNet 的 antonym 指针不分类型，源里就没有这个标签；')
    print('     - 互补与否要看「有没有中间态」，那是语义知识，库里没有；')
    print('     - 关系反义（buy/sell、parent/child）要看「同一关系反着说」，同样没有数据源。')
    print('   → 硬做三分 = 把猜测写成事实。本项只输出**有证据**的标签，')
    print('     拿不到证据的标 `词汇反义`，并在文档里写明为什么（铁律 2 / 10 / 15）。')


# ------------------------------------------------------------------ 5
def sec_sense_flattening(conn):
    says('§5 义项拍平：义项级反义被当成词级反义')
    rows = load_antonyms(conn)
    by_word = {}
    for rid, w, t, s in rows:
        by_word.setdefault(w.lower(), []).append((t, s))
    dist = Counter(len(v) for v in by_word.values())
    print('每个词挂的反义词个数分布（前 8）：')
    for n, c in sorted(dist.items())[:8]:
        print('   %d 个: %d 个词' % (n, c))
    print('   ≥5 个: %d 个词' % sum(c for n, c in dist.items() if n >= 5))
    suspects = [(w, v) for w, v in by_word.items()
                if len(v) >= 6 and all('kaikki' in s for _, s in v)]
    print('\n全部来自 kaikki 且 ≥6 个反义词的词：%d 个' % len(suspects))
    for w, v in sorted(suspects, key=lambda x: -len(x[1]))[:6]:
        print('   %-12s %s' % (w, [t for t, _ in v][:9]))
    print('\n⚠️ 判定：这一类每一对**单看都可能是对的**（对某个罕见义项），')
    print('   但库里没有义项 id 可引用，无法机械区分「词级反义」与「某义项的反义」。')
    print('   本项不清洗，只如实记录。')


# ------------------------------------------------------------------ 6
def sec_derivation_overlap(conn):
    says('§6 同一对词是否已经作为 derivation 存在（重复展示）')
    ant = {(r[1].lower(), r[2].lower()) for r in load_antonyms(conn)}
    der = {(w.lower(), t.lower()) for w, t in conn.execute(
        "SELECT word, target FROM relations WHERE relation_type='derivation'")}
    both = ant & der
    print('antonym 对            %d' % len(ant))
    print('derivation 对         %d' % len(der))
    print('两边都有的对          %s' % pct(len(both), len(ant)))
    print('例：')
    for w, t in sorted(both)[:10]:
        print('   %s -> %s' % (w, t))
    print('\n读法：「同一对词既是反义又是派生」不矛盾（happy/unhappy 就是），')
    print('但它决定了清洗规则**不能**用「能在 derivation 里找到」当噪声判据 ——')
    print('那会把 happy/unhappy 一起杀掉。')


# ------------------------------------------------------------------ 7
def sec_consumer(conn):
    says('§7 前端/后端怎么消费这些行（决定细分写在哪一层）')
    print('后端 `query_relations_by_source()` 把结果按 4 层分组：')
    print('   source -> category -> sub_category -> detail_category')
    print('   （web_service/web_api.py:550 附近）')
    print('前端 `relationsByCategory` 只按 **category -> sub_category** 建树，')
    print('   detail_category 只进 tooltip（app.js:712 附近，index.html:549）')
    print('   → **细分必须写进 sub_category 才看得见**。')
    print('\n当前反义行的分类槽实况：')
    for s, cat, sub, det, n in conn.execute(
        "SELECT c.source, c.category, c.sub_category, c.detail_category, count(*) "
        "FROM relation_categories c JOIN relations r ON r.id=c.relation_id "
        "WHERE r.relation_type='antonym' GROUP BY 1,2,3,4 ORDER BY 5 DESC"
    ):
        print('   %-9s %-6s %-10s %-10s %d' % (s, cat, sub, det, n))
    print('\n⚠️ kaikki 侧的 sub_category 是**英文字段名**（antonym / antonyms），')
    print('   而 wordnet 侧是中文（反义关系 / 反义词）→ 同一个界面两套口径。')
    print('   这个缺陷不止反义：kaikki 的语义关系全部如此（related 92,805 /')
    print('   synonym 41,816 / hyponym 34,735 / coordinate 5,433 / meronym 4,719…）。')
    print('   本项只统一反义（细分正好要改这一列），其余另记一项。')


# ------------------------------------------------------------------ 8
def sec_matrix(conn):
    says('§8 汇总：每一类到底多少条（用**回填脚本同一套**分类函数算）')
    rows = load_antonyms(conn)
    n = len(rows)
    pairs = [(r[1].lower(), r[2].lower()) for r in rows]
    lex = build_lexicon(conn, pairs)
    print('词表规模：%s' % lex.stats())
    counts = Counter()
    for w, t in pairs:
        counts[classify(w, t, lex)['kind']] += 1
    print('\n| kind | 子类（写进 sub_category，用户可见） | 条数 | 占全部 |')
    print('|---|---|---:|---:|')
    for k in KINDS:
        print('| `%s` | %s | %d | %.2f%% |'
              % (k, KIND_TO_LABEL[k], counts[k], 100.0 * counts[k] / n))
    print('| | **合计** | **%d** | **%.2f%%** |'
          % (sum(counts.values()), 100.0 * sum(counts.values()) / n))
    print('\n互斥且穷尽：五类相加正好等于全部反义行，没有第五种可能。')
    print('（上一版是逐类单独算、彼此有交集，那一版的百分比不能相加 —— 已改。）')


SECTIONS = {
    1: sec_overview, 2: sec_structural_junk, 3: sec_negation,
    4: sec_pos_and_gradability, 5: sec_sense_flattening,
    6: sec_derivation_overlap, 7: sec_consumer, 8: sec_matrix,
}


def main():
    ap = argparse.ArgumentParser(description='反义关系纯度测量（只读）')
    ap.add_argument('--section', type=int, action='append',
                    help='只跑指定节（可重复），不传则全跑')
    args = ap.parse_args()
    conn = connect()
    try:
        for k in sorted(SECTIONS):
            if args.section and k not in args.section:
                continue
            SECTIONS[k](conn)
    finally:
        conn.close()
    print('\n完成（本次运行未写入任何数据）。')


if __name__ == '__main__':
    main()
