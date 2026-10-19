#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""量「把 ECDICT 接进 /api/translate」这件事的边界（V11.65）。

要回答四个问题，答案决定这一层怎么写：

1. `entries.word` 唯一吗？`get_reference()` 用 `WHERE word = ?` + `fetchone()`，
   重复键会让结果**取决于行序**（铁律 37 的同类问题）。
2. 主库释义里有多少条**整条就是 ECDICT 的词条键**？这些命中是「真覆盖」还是
   「单个单词的同义释义碰巧也是键」？
3. 命中的译文质量如何？ECDICT 有一批 `[网络]` 条目是机器抓的
   （`there may be insufficient system resources…` → `可能系统资源不足或者网络已经下载`），
   如果释义句正好撞上这种键，就会把一句坏译文当成「库里有」返回。
4. 这层会不会抢走 V11.64 的模板层？两层的判据重叠多少？

用法：
    python tests/measure_dict_layer.py            # 全库（约 1 分钟）
    python tests/measure_dict_layer.py --limit 200000
"""
import argparse
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import def_template   # noqa: E402
import ecdict as ecdict_query   # noqa: E402

ECDICT = os.path.join(ROOT, 'data', 'ecdict.db')
MAIN = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')


# 归一化**不在这里写第二份**（铁律 1）：直接用被测模块的那一份。
# 量测脚本自己抄一份的下场，V11.64 刚踩过（`inflection of` 的正则缺陷在两处同时存在）。
norm = ecdict_query.normalize_lookup


def sec(title):
    print('\n' + '=' * 72)
    print(title)
    print('=' * 72)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='只扫前 N 行主库')
    args = ap.parse_args()

    ec = sqlite3.connect('file:%s?mode=ro' % ECDICT, uri=True)

    sec('§1 ECDICT 键的唯一性')
    rows = ec.execute('SELECT COUNT(*) FROM entries').fetchone()[0]
    uniq = ec.execute('SELECT COUNT(DISTINCT word) FROM entries').fetchone()[0]
    print('   entries 行 %d / distinct word %d / 重复 %d' % (rows, uniq, rows - uniq))
    dup = ec.execute(
        'SELECT word, COUNT(*) c FROM entries GROUP BY word HAVING c > 1 '
        'ORDER BY c DESC LIMIT 5').fetchall()
    print('   重复最多的键：%s' % (dup or '无',))

    sec('§2 译文前缀分布（决定「库里有」是不是真有用）')
    pref = {}
    for (t,) in ec.execute("SELECT translation FROM entries WHERE translation IS NOT NULL AND translation != ''"):
        p = (t or '').lstrip()
        p = p[:p.index(']') + 1] if p.startswith('[') and ']' in p[:12] else '（无标记）'
        pref[p] = pref.get(p, 0) + 1
    for k, v in sorted(pref.items(), key=lambda x: -x[1])[:8]:
        print('   %-10s %8d' % (k, v))

    sec('§3 主库释义整条命中 ECDICT 键的情况')
    keys = {}
    for w, t in ec.execute('SELECT word, translation FROM entries'):
        if w and t:
            keys.setdefault(w, t)
    print('   可用于 exact 命中的键（有译文）：%d' % len(keys))

    sql = 'SELECT word, definitions FROM words'
    if args.limit:
        sql += ' LIMIT %d' % args.limit
    total = 0
    hit = 0
    hit_net = 0      # 命中而且译文是 `[网络]` 机器条目
    hit_tpl = 0      # 命中而且模板层也认（= 两层重叠）
    hit_long = 0     # 命中而且译文很长（>60 字符，说明是整段解释而非词义）
    samples_net = []
    samples_plain = []
    words_hit = set()
    mn = sqlite3.connect('file:%s?mode=ro' % MAIN, uri=True)
    for w, raw in mn.execute(sql):
        if not raw:
            continue
        try:
            items = json.loads(raw)
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for it in items:
            t = (it.get('text') if isinstance(it, dict) else it)
            if not t:
                continue
            total += 1
            k = norm(t)
            tr = keys.get(k)
            if not tr:
                continue
            hit += 1
            words_hit.add(k)
            if tr.lstrip().startswith('[网络]'):
                hit_net += 1
                if len(samples_net) < 6:
                    samples_net.append((k, tr[:70]))
            if len(tr) > 60:
                hit_long += 1
            if def_template.render(t):
                hit_tpl += 1
            if len(samples_plain) < 8 and not tr.lstrip().startswith('[网络]'):
                samples_plain.append((k, tr[:60]))

    print('   主库释义 %d 条 / 整条命中 %d（%.3f%%）/ 去重命中 %d'
          % (total, hit, 100.0 * hit / max(total, 1), len(words_hit)))
    print('   命中里译文是 `[网络]`：%d（%.2f%%）' % (hit_net, 100.0 * hit_net / max(hit, 1)))
    print('   命中里译文 >60 字符：%d（%.2f%%）' % (hit_long, 100.0 * hit_long / max(hit, 1)))
    print('   命中里**模板层也认**：%d（%.2f%%）→ 两层重叠率' % (hit_tpl, 100.0 * hit_tpl / max(hit, 1)))
    print('\n   命中样例（非 [网络]）：')
    for k, tr in samples_plain:
        print('      %-28s → %s' % (k[:28], tr))
    if samples_net:
        print('\n   命中样例（[网络]，这批是质量风险）：')
        for k, tr in samples_net:
            print('      %-28s → %s' % (k[:28], tr))

    sec('§4 输入长度：什么形状的输入才可能命中')
    import collections
    wc = collections.Counter()
    for (w,) in ec.execute('SELECT word FROM entries'):
        wc[len((w or '').split())] += 1
    for k in sorted(wc)[:8]:
        print('   %2d 词：%8d 个键' % (k, wc[k]))
    print('   8 词以上：%d 个键（这批是整句/长定义，不该参与「查词」）'
          % sum(v for k, v in wc.items() if k >= 8))
    long_keys = ec.execute(
        "SELECT COUNT(*) FROM entries WHERE LENGTH(word) > 60").fetchone()[0]
    print('   键长 >60 字符：%d 个' % long_keys)

    mn.close()
    ec.close()


if __name__ == '__main__':
    main()
