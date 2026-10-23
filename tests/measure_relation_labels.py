#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""measure_relation_labels.py —— 量「关系 target 当节点标签」这件脏事（V11.118 先量后改）

由来（可复算）：V11.115 加第 4 环只把 48 个词里的 43 个放下，继续查才发现真瓶颈是
容量算法按「本类最宽标签」—— `morphophonology` 里一个 27 字符的
`la-new:biologia<id:biology>`（`radialNodeWidth` = 27*6+20 = **182px**）把整类挤成
「每环 1 个」，其余 5 个 44~56px 的短词白溢。这条脏标签不是孤例，所以先量清楚：

  A. `morphophonology` 全表：多少行会被改写 / 多少行该丢 / 去重后还剩多少
  B. biology 逐条前后对比（这是用户看见的那一屏）
  C. 标签宽度分布（用前端 `radialNodeWidth` 的同一公式，别在脚本里另造一份）
  D. 抽样 N 个词：每类条目数变化、整类消失的词有多少（静默必须报数）
  E. 判据安全性：被丢的抽样是不是都是占位符；被改写的抽样有没有把真词素改坏

⚠️ 判据一律**直接调被测代码**（`web_service/relation_label.py`），不在脚本里抄第二份（铁律 1）。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_relation_labels.py
  ./venv_rag/Scripts/python.exe tests/measure_relation_labels.py --sample 400
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

from console_io import make_console_safe  # noqa: E402

make_console_safe()

import db_guard  # noqa: E402
import paths  # noqa: E402
import relation_label  # noqa: E402

SEED = 20261023          # 与 V11.50~V11.117 同一条抽样谱系


def node_width(label):
    """**前端公式的镜像**：`frontend/vue_latest/js/radial-categories.js` 的
    `radialNodeWidth = max(44, len*6 + 20)`。守卫会断言两处一致（改一处忘另一处 = 假绿）。"""
    s = '' if label is None else str(label)
    return max(44, len(s) * 6 + 20)


def connect():
    return db_guard.connect_ro(paths.data_path('unified_db', 'vocabulary.db'))


def section_a(conn):
    print('=' * 78)
    print('A. morphophonology 全表：本改动会动到多少行')
    print('=' * 78)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM relations")
    total_all = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM relations WHERE relation_type='morphophonology'")
    total = c.fetchone()[0]

    changed = dropped = kept_same = 0
    per_word = defaultdict(lambda: {'before': 0, 'after': 0, 'labels': set()})
    drop_examples, change_examples = [], []
    c.execute("SELECT word, target FROM relations WHERE relation_type='morphophonology'")
    for word, target in c.fetchall():
        raw = '' if target is None else str(target)
        label = relation_label.display_label('morphophonology', raw)
        per_word[word]['before'] += 1
        if label is None:
            dropped += 1
            if len(drop_examples) < 10:
                drop_examples.append(raw)
            continue
        if label != raw:
            changed += 1
            if len(change_examples) < 10:
                change_examples.append((raw, label))
        else:
            kept_same += 1
        key = label.casefold()
        if key not in per_word[word]['labels']:
            per_word[word]['labels'].add(key)
            per_word[word]['after'] += 1

    before_rows = total
    after_rows = sum(v['after'] for v in per_word.values())
    print('  relations 总行数            %s' % format(total_all, ','))
    print('  morphophonology 行数        %s' % format(before_rows, ','))
    print('  A-1 标签被改写              %s（%.1f%%）'
          % (format(changed, ','), 100.0 * changed / max(before_rows, 1)))
    print('  A-2 整条丢弃（占位符/空）    %s（%.1f%%）'
          % (format(dropped, ','), 100.0 * dropped / max(before_rows, 1)))
    print('  A-3 原样保留                %s（%.1f%%）'
          % (format(kept_same, ','), 100.0 * kept_same / max(before_rows, 1)))
    print('  A-4 去重后还剩              %s 行（−%s，−%.1f%%）'
          % (format(after_rows, ','), format(before_rows - after_rows, ','),
             100.0 * (before_rows - after_rows) / max(before_rows, 1)))
    print()
    print('  改写抽样：')
    for raw, label in change_examples:
        print('    %-46r → %r' % (raw[:46], label))
    print('  丢弃抽样（应当全是占位符 / 空标记）：')
    for raw in drop_examples:
        print('    %r' % raw)
    return per_word, total


def section_b(conn):
    print()
    print('=' * 78)
    print('B. biology 逐条前后对比（用户看见的那一屏）')
    print('=' * 78)
    c = conn.cursor()
    c.execute("SELECT target FROM relations WHERE word='biology' AND relation_type='morphophonology' ORDER BY id")
    raws = [r[0] for r in c.fetchall()]
    print('  改前 %d 行：' % len(raws))
    for r in raws:
        print('    %-40s %3dpx' % (r, node_width(r)))
    out = relation_label.clean_targets('morphophonology', raws)
    print('  改后 %d 条（去重后）：' % len(out))
    for label, raw in out:
        print('    %-40s %3dpx%s' % (label, node_width(label), '' if label == raw else '   ← 原 %r' % raw))
    wb = max([node_width(r) for r in raws] or [0])
    wa = max([node_width(l) for l, _ in out] or [0])
    print('  该类别最宽标签：%dpx → %dpx' % (wb, wa))


def section_c(per_word):
    print()
    print('=' * 78)
    print('C. 全表标签宽度分布（公式 = 前端 radialNodeWidth）')
    print('=' * 78)
    c = connect().cursor()
    c.execute("SELECT target FROM relations WHERE relation_type='morphophonology'")
    before = [node_width(r[0]) for r in c.fetchall()]
    after = []
    for v in per_word.values():
        after.extend(node_width(x) for x in v['labels'])
    for name, xs in (('改前', before), ('改后', after)):
        if not xs:
            continue
        xs = sorted(xs)
        n = len(xs)
        print('  %s  n=%s  P50=%dpx  P90=%dpx  P99=%dpx  max=%dpx  >120px=%d 条'
              % (name, format(n, ','), xs[n // 2], xs[int(n * 0.9)], xs[int(n * 0.99)],
                 xs[-1], sum(1 for x in xs if x > 120)))


def section_d(conn, per_word, sample=200):
    print()
    print('=' * 78)
    print('D. 抽样 %d 个词：每类条目数与「整类消失」（seed %d）' % (sample, SEED))
    print('=' * 78)
    c = conn.cursor()
    c.execute("SELECT DISTINCT word FROM relations WHERE relation_type='morphophonology'")
    words = [r[0] for r in c.fetchall()]
    random.seed(SEED)
    pick = random.sample(words, min(sample, len(words)))
    silent = [w for w in pick if per_word.get(w, {}).get('after', 0) == 0]
    before_avg = sum(per_word.get(w, {}).get('before', 0) for w in pick) / max(len(pick), 1)
    after_avg = sum(per_word.get(w, {}).get('after', 0) for w in pick) / max(len(pick), 1)
    print('  有 morphophonology 的词        %s' % format(len(words), ','))
    print('  D-1 抽中 %d 个，平均条目数     %.2f → %.2f' % (len(pick), before_avg, after_avg))
    print('  D-2 整类消失（一条都没剩）     %d 个（%.1f%%）'
          % (len(silent), 100.0 * len(silent) / max(len(pick), 1)))
    if silent:
        print('      %s' % ', '.join(silent[:12]))
        print('      ⚠️ 这些词的关系在图上会少一个类别 —— 界面上有「折 N 个」兜着，')
        print('         但**不能静默**：验收时要看「折」数有没有跟着降。')
    # 全表口径（不是抽样）：整类消失的词有多少
    all_silent = sum(1 for v in per_word.values() if v['after'] == 0)
    print('  D-3 全表整类消失的词           %d / %d（%.2f%%）'
          % (all_silent, len(per_word), 100.0 * all_silent / max(len(per_word), 1)))


def section_e(conn, sample=300):
    print()
    print('=' * 78)
    print('E. 判据安全性：改写有没有把真词素改坏（抽 %d 条改写样本）' % sample)
    print('=' * 78)
    c = conn.cursor()
    c.execute("SELECT target FROM relations WHERE relation_type='morphophonology'")
    rows = [r[0] for r in c.fetchall()]
    random.seed(SEED + 1)
    changed = []
    for raw in rows:
        label = relation_label.display_label('morphophonology', raw)
        if label is not None and label != raw:
            changed.append((raw, label))
    pick = random.sample(changed, min(sample, len(changed)))
    # 改写后「丢掉全部字母数字」= 把词素改没了（只有这一类才算改坏）
    bad = [(r, l) for r, l in pick if not any(ch.isalnum() for ch in l)]
    # 改写后长度反增（不该发生：剥标记只会变短，除逗号串归一）
    longer = [(r, l) for r, l in pick if len(l) > len(r)]
    print('  改写总数 %s，抽 %d 条' % (format(len(changed), ','), len(pick)))
    print('  E-1 改写后一个字母数字都不剩  %d 条（应为 0）' % len(bad))
    for r, l in bad[:5]:
        print('      %r → %r' % (r, l))
    print('  E-2 改写后变长（归一化成 a/b 形式）  %d 条（可为正，需人眼抽查）' % len(longer))
    for r, l in longer[:6]:
        print('      %r → %r' % (r, l))
    kinds = Counter()
    for r, l in pick:
        if '<' in r:
            kinds['含 <…> 标记'] += 1
        if ',' in r:
            kinds['逗号串'] += 1
        if l.startswith('-') or l.endswith('-'):
            kinds['词缀形态'] += 1
    print('  E-3 抽样构成：%s' % dict(kinds))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sample', type=int, default=200)
    args = ap.parse_args()
    conn = connect()
    per_word, _total = section_a(conn)
    section_b(conn)
    section_c(per_word)
    section_d(conn, per_word, args.sample)
    section_e(conn)
    conn.close()


if __name__ == '__main__':
    main()
