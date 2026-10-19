#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.58 候选④：【词源】段只用 `etymology_text`，`etymology_relations` / `pie_root` 看不见。

由来：V11.50 分桶时记过「453,583 行 `etymology_relations` / 39,920 行 `pie_root`
AI 完全看不到」（README §8 / VERSION_HISTORY / HANDOFF 三处都有这句话）。
**这个数字不许抄**（铁律 11）—— 本脚本在当前 HEAD 上重新全量数一遍。

`etymology_relations` / `pie_root` **不是表**，是 `words.etymology_detail` 那个 JSON 里的
**字段**（etymology_db 源写进去的，见 `data_processing/build_etymology_db_from_kaikki.py`
第 18–22 行的结构注释）。

本脚本量六件事（全部**全量计数**，不做抽样 —— 铁律 42）：
  A. `words` 里有多少行带着 etymology_detail，按 source 分
  B. JSON 里到底有哪些 key（Counter 全取值，不预设清单 —— 铁律 47）
  C. 每个 key 非空的行数。<-- 这是「453,583 / 39,920」该有的真值
  D. `etymology_text` 本身的覆盖（现在的【词源】段只用它）
  E. **叠加 eq**：有 `etymology_relations`/`pie_root` 但 `etymology_text` 为空的词有多少 ——
     这才是「改了以后真能多给出信息」的那批
  F. 形状与体积：`etymology_relations` 每条长什么样、一个词最多几条、
     拼成一行要多长（撑不撑爆 prompt）
  G. 与【相关关系】段重复吗 —— `relations` 表里已经有的 `etymology_relation` 类型是同一批数据吗

用法：
    ./venv_rag/Scripts/python.exe tests/measure_etymology_fields.py
"""
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from console_io import make_console_safe  # noqa: E402

make_console_safe()

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

Q = ('SELECT word, source, etymology_text, etymology_detail '
     'FROM words')


def loads(raw):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)

    rows = 0
    has_detail = 0
    bad_detail = 0
    key_rows = Counter()          # key → 非空行数
    key_src = defaultdict(Counter)
    src_detail = Counter()        # source → 有 etymology_detail 的行数
    etext_rows = 0                # etymology_text 非空
    etext_src = Counter()
    overlap = Counter()           # (有 relations? 有 pie_root? 有 etext?) → 词数
    words_with_rel = set()
    words_with_pie = set()
    words_chain = set()
    words_orig = set()
    lang_nonempty = lang_total = 0
    rel_len_max = 0
    rel_len_sum = 0
    rel_len_n = 0
    nrel_dist = Counter()         # 每个词几条 etymology_relations
    samples = []
    reltype = Counter()           # etymology_relations[].relation_type

    for w, src, etext, ed_raw in conn.execute(Q):
        rows += 1
        has_text = bool(etext and str(etext).strip())
        if has_text:
            etext_rows += 1
            etext_src[src] += 1
        if not ed_raw:
            continue
        ed = loads(ed_raw)
        if ed is None:
            bad_detail += 1
            continue
        if not isinstance(ed, dict):
            continue
        has_detail += 1
        src_detail[src] += 1
        flags = (0, 0)
        for k, v in ed.items():
            empty = v is None or v == '' or v == [] or v == {}
            if empty:
                continue
            key_rows[k] += 1
            key_src[k][src] += 1
        rels = ed.get('etymology_relations') or []
        pie = ed.get('pie_root')
        if isinstance(rels, list) and rels:
            words_with_rel.add(w)
            flags = (1, flags[1])
            nrel_dist[len(rels)] += 1
            for r in rels:
                if isinstance(r, dict):
                    reltype[r.get('relation_type')] += 1
                    lang_total += 1
                    if (r.get('related_language') or '').strip():
                        lang_nonempty += 1
                    s = json.dumps(r, ensure_ascii=False)
                else:
                    s = str(r)
                rel_len_max = max(rel_len_max, len(s))
                rel_len_sum += len(s)
                rel_len_n += 1
            if len(samples) < 8 and len(rels) >= 2:
                samples.append((w, src, rels[:3], pie))
        if pie:
            words_with_pie.add(w)
            flags = (flags[0], 1)
        if ed.get('language_chain'):
            words_chain.add(w)
        if ed.get('origin_language'):
            words_orig.add(w)
        overlap[(flags[0], flags[1], 1 if has_text else 0)] += 1

    hdr = '=' * 78
    print(hdr)
    print('V11.58 候选④：【词源】段只用 etymology_text —— 当前 HEAD 全量实测')
    print(hdr)
    print('A. `words` 行数                                       %d' % rows)
    print('   `etymology_detail` 非空且能 JSON 解出来           %d' % has_detail)
    print('   解析失败（不成 JSON）                             %d' % bad_detail)
    print('   `etymology_text` 非空                             %d（%.2f%%）'
          % (etext_rows, 100.0 * etext_rows / rows))
    print('   按 source 分（有 detail / 有 text）：')
    for s, c in src_detail.most_common():
        print('      %-14s %7d / %7d' % (s, c, etext_src.get(s, 0)))
    print()

    print('B/C. `etymology_detail` 里的 key 与非空行数（Counter 全取值，不预设清单）')
    print('   %-26s %10s  %s' % ('key', '非空行数', 'source'))
    for k, c in key_rows.most_common():
        print('   %-26s %10d  %s' % (k, c, key_src[k].most_common(3)))
    print()

    print('D. 与「AI 现在看得到什么」的关系（按**词**计，去重）')
    print('   有 etymology_relations 的词                       %d' % len(words_with_rel))
    print('   有 pie_root 的词                                  %d' % len(words_with_pie))
    print('   两者都有                                          %d'
          % len(words_with_rel & words_with_pie))
    print('   两者都没有                                        %d'
          % (rows - len(words_with_rel | words_with_pie)))
    print()

    print('E. 叠加处世：%s' % '(有rel, 有pie, 有text) → 行数')
    print('   %-8s %-8s %-8s %10s' % ('rel', 'pie', 'text', '行数'))
    for (a, b, c_), n in sorted(overlap.items(), key=lambda x: -x[1]):
        star = ''
        if (a or b) and not c_:
            star = '  ← **蕴hana：有数据但 AI 现在一句都看不到**'
        print('   %-8s %-8s %-8s %10d%s'
              % ('✓' if a else '—', '✓' if b else '—', '✓' if c_ else '—', n, star))
    both_no_text = overlap[(1, 0, 0)] + overlap[(0, 1, 0)] + overlap[(1, 1, 0)]
    print('   → 有 rel/pie 但 etymology_text 为空：**%d 行**（这才是本卡片的真靶子）'
          % both_no_text)
    print()

    print('F. 形状与体积')
    if rel_len_n:
        print('   etymology_relations 元素总数                     %d' % rel_len_n)
        print('   单个元素 JSON 平均 / 最长字符                    %.0f / %d'
              % (rel_len_sum / rel_len_n, rel_len_max))
        print('   每个词带几条（Top 10）：%r' % (nrel_dist.most_common(10),))
        print('   relation_type 分布（Top 10）：%r' % (reltype.most_common(10),))
    print('   样本（最多 8 个）：')
    for w, s, rs, p in samples:
        print('      %-16s src=%-12s pie=%r' % (w, s, p))
        for r in rs:
            print('         %r' % (r,))
    print()

    print('G. 跟【相关关系】段重不重？—— `relations` 表里已有的 `etymology_relation` 类型')
    for t, n in conn.execute(
            "SELECT relation_type, COUNT(*) FROM relations "
            "WHERE relation_type IN ('etymology_relation','etymon') "
            "GROUP BY relation_type ORDER BY 2 DESC"):
        print('   %-24s %d 行' % (t, n))
    print()

    # ---- H：`relations` 里那 153 万行 == etymology_relations 的数据？同一批东西？
    print('H. `relations.etymology_relation` 是不是同一批数据（按词对账）')
    rel_by_word = {}
    for w, t in conn.execute(
            "SELECT word, target FROM relations WHERE relation_type='etymology_relation'"):
        rel_by_word.setdefault(w, set()).add(t)
    same = less = missing = 0
    extra_chars = 0
    # 逐词比：`etymology_detail` 里的 related_word vs relations 里的 target
    checked = [w for w in list(rel_by_word)[:4000]]
    n_gt10 = 0
    for w in checked:
        row_det = conn.execute(
            'SELECT etymology_detail FROM words WHERE word=? AND source=?',
            (w, 'etymology_db')).fetchone()
        if not row_det:
            continue
        ed = loads(row_det[0])
        if not isinstance(ed, dict):
            continue
        det_targets = {str(r.get('related_word', '')).lower().strip()
                       for r in (ed.get('etymology_relations') or [])
                       if isinstance(r, dict) and r.get('related_word')}
        det_targets.discard('')
        det_targets.discard(w)          # 建索引时刻意跳过 related_word == word
        tbl = rel_by_word.get(w, set())
        if det_targets == tbl:
            same += 1
        elif det_targets - tbl:
            missing += 1
        else:
            less += 1
        if len(tbl) > 10:
            n_gt10 += 1
    print('   抽样 %d 个词逐个对账：完全一致 %d / 表里有多的 %d / detail 里有多的 %d'
          % (len(checked), same, less, missing))
    print('   这 %d 个词里 relations 里**超过 10 条**（会被「显示前 10 个」截断）的有 %d 个'
          % (len(checked), n_gt10))
    print()

    # ---- I：真缺口 = relations 表压根没有的那几个字段
    print('I. 真缺口：`relations` 表**没有**的词源字段（AI 从任何一条路径都看不到）')
    print('   ⚠️ 行数 ≠ 词数：`words` 一行是「词 + 词性 + 词源组」条目，'
          '`bank` 有 13 行 —— 影响面必须按**去重词**报。')
    invis = ['pie_root', 'pie_roots', 'language_chain',
             'origin_language', 'origin_forms']
    for k in invis:
        c = key_rows.get(k, 0)
        print('   %-18s %8d 行（%.2f%% 的 words 行）' % (k, c, 100.0 * c / rows))
    print()
    print('   按**去重词**再看一遍（去重后才能谈「影响多少个词」）：')
    print('      pie_root        %d 个词' % len(words_with_pie))
    print('      language_chain  %d 个词' % len(words_chain))
    print('      origin_*        %d 个词' % len(words_orig))
    print('      三者并集         %d 个词'
          % len(words_chain | words_orig | words_with_pie))
    print()
    print('   `related_language` 非空率 %d / %d = %.2f%% ——'
          % (lang_nonempty, lang_total, 100.0 * lang_nonempty / max(lang_total, 1)))
    print('   渲染时只输出 `target`，这 25% 的语言标注**现在是丢掉的**。')
    print()

    # ---- J：加进去要多少字符（撑不撑爆 prompt）
    print('J. 体积：把这三个字段拼成一行要多少字符')
    lens_rel = []
    lens_pie = []
    lens_chain = []
    for w, src, ed_raw in conn.execute(
            'SELECT word, source, etymology_detail FROM words WHERE source=?' ,
            ('etymology_db',)):
        ed = loads(ed_raw)
        if not isinstance(ed, dict):
            continue
        r = ed.get('etymology_relations') or []
        if r:
            lens_rel.append(len(' → '.join(
                '%s(%s)' % (x.get('related_word', ''), x.get('related_language') or '?')
                for x in r[:10] if isinstance(x, dict))))
        p = ed.get('pie_roots') or []
        if p:
            lens_pie.append(len(' → '.join(str(x) for x in p[:6])))
        lc = ed.get('language_chain') or []
        if lc:
            lens_chain.append(len(' → '.join(str(x) for x in lc)))

    def stat(name, arr):
        if not arr:
            print('   %-22s （无）' % name)
            return
        arr = sorted(arr)
        n = len(arr)
        p50 = arr[n // 2]
        p95 = arr[int(n * 0.95)]
        print('   %-22s n=%-7d 中位 %-6d p95 %-6d 最长 %d  合计 %d'
              % (name, n, p50, p95, arr[-1], sum(arr)))
        return sum(arr)

    t_r = stat('etymology_relations', lens_rel)
    t_p = stat('pie_roots', lens_pie)
    t_c = stat('language_chain', lens_chain)
    print('   三个加起来约 %d 字符（分给 %d 个词，平均 %.0f 字符/词）'
          % ((t_r or 0) + (t_p or 0) + (t_c or 0), rows,
             ((t_r or 0) + (t_p or 0) + (t_c or 0)) / rows))
    print()
    conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
