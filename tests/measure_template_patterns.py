#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_template_patterns.py —— 阶段 1 开工前先量「句式到底长什么样」

为什么需要这一份（而不是直接照 `TRANSLATION_PLAN.md` 里那 7 个粗类写代码）：
    `measure_translation_templates.py` 只回答了「模板占 38.90%」，它把
    `plural of pie` / `third-person singular simple present indicative of eat` /
    `a surname from Spanish` 都归进几个**粗类**。粗类不能直接当模板用 ——
    一个模板必须能拆成「固定框 + 槽位」两部分，且槽位的位置和个数在同类里一致。
    不量清槽位就写规则，必然出现「A 句式被 B 规则截断」这种静默错译。

本脚本量的东西：
    §1 模板类释义按**框（frame）**分桶：把 `of` / `from` / `in` 之后的尾部换成 `<X>`，
       看每个框有多少条、尾部有几种、尾部是不是单个词（决定能不能原样保留英文）
    §2 `from <语言>/<地区>` 的尾部取值分布（决定术语表要多大才够）
    §3 前置标签（`(obsolete)` / `(transitive)` …）的取值分布（模板译文要不要带上它们）
    §4 尾部长度分布（单个词 / 两个词 / 一句话 —— 三种要分开处理）

数据源：vocabulary.db 的 words.definitions（只读）。
用法：
    ./venv_rag/Scripts/python.exe tests/measure_template_patterns.py
    ./venv_rag/Scripts/python.exe tests/measure_template_patterns.py --limit 200000
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')


def sec(t):
    print('\n' + '=' * 78)
    print(t)
    print('=' * 78)


# 与 measure_translation_templates.py **同一份**粗类判据：这里不复制正则，直接 import。
# V11.64：原来是整段抄过来的，于是那个 `inflection of` 的正则缺陷在两处同时存在 ——
# 抄一份就等于漏一次修正（铁律 1）。
import measure_translation_templates as _mtpl  # noqa: E402

LEAD_LABEL = _mtpl.LEAD_LABEL


def coarse(text):
    """返回粗类名（不是模板返回 None）。口径唯一一份，见 measure_translation_templates.py。"""
    name = _mtpl.classify(text)[0]
    return None if name == '自由文本' else name


def split_frame(low):
    """把模板句拆成 (框, 尾部)。

    「框」= `of` / `from` / `in` 之前的固定部分（含连接词），尾部单独返回。
    找不到连接词就整句当框、尾部为空（例如 `a surname`）。
    只用于**量分布**，不用于生产代码。
    """
    m = re.search(r'\b(of|from|in)\b', low)
    if m and m.end() < len(low):
        return low[:m.end()], low[m.end():].strip()
    return low, ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='只扫前 N 行（0 = 全库）')
    args = ap.parse_args()

    if not os.path.exists(DB):
        print('找不到 %s' % DB)
        return 2

    sec('§0 口径')
    print('  模板判据与 measure_translation_templates.py 完全一致（两个脚本的数必须能互相对账）')
    print('  框 = of/from/in 之前的固定部分；尾部 = 之后的部分（模板里要替换的槽位）')

    conn = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    sql = "SELECT definitions FROM words WHERE definitions IS NOT NULL AND definitions <> ''"
    if args.limit:
        sql += ' LIMIT %d' % args.limit

    t0 = time.time()
    rows = 0
    total = 0
    tpl = 0
    coarse_cnt = Counter()
    frame_cnt = Counter()          # 框 -> 条数
    frame_tails = {}               # 框 -> Counter(尾部)
    frame_coarse = {}              # 框 -> 粗类
    label_cnt = Counter()          # 前置标签 -> 条数
    tail_len = Counter()           # 尾部词数 -> 条数
    label_examples = {}

    for (raw,) in conn.execute(sql):
        rows += 1
        try:
            items = json.loads(raw)
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for it in items:
            if isinstance(it, dict):
                text = (it.get('text') or '').strip()
            elif isinstance(it, str):
                text = it.strip()
            else:
                continue
            if not text:
                continue
            total += 1
            c = coarse(text)
            if not c:
                continue
            tpl += 1
            coarse_cnt[c] += 1
            low = ' '.join(LEAD_LABEL.sub('', text).strip().rstrip('.').split()).lower()
            for lab in re.findall(r'\(([^)]{0,40})\)', text[:80]):
                label_cnt[lab.lower()] += 1
                if len(label_examples.get(lab.lower(), [])) < 1:
                    label_examples[lab.lower()] = text[:100]
            frame, tail = split_frame(low)
            frame_cnt[frame] += 1
            frame_coarse.setdefault(frame, c)
            frame_tails.setdefault(frame, Counter())[tail] += 1
            tail_len[len(tail.split()) if tail else 0] += 1
        if rows % 500000 == 0:
            print('   ... %d 行 / 模板 %d 条（%.0fs）' % (rows, tpl, time.time() - t0))
            sys.stdout.flush()

    conn.close()
    print('   扫完：%d 行 / %d 条释义 / 模板 %d 条（%.1fs）' % (rows, total, tpl, time.time() - t0))
    if not tpl:
        return 1

    sec('§1 按「框」分桶（覆盖率决定 top-N 要写几条规则）')
    print('   %-52s %9s %8s %9s' % ('框', '条数', '占模板', '尾部种数'))
    print('   ' + '-' * 82)
    cum = 0
    for i, (frame, n) in enumerate(frame_cnt.most_common(30), 1):
        cum += n
        print('   %2d %-49s %9d %7.2f%% %9d'
              % (i, frame[:49], n, 100.0 * n / tpl, len(frame_tails[frame])))
        if i == 10:
            print('   %-52s %9d %7.2f%%   <- top10 累计' % ('', cum, 100.0 * cum / tpl))
    print('   ' + '-' * 82)
    print('   框的总数：%d（长尾说明「框」不是靠枚举能收干净的）' % len(frame_cnt))

    sec('§2 `from` 类尾部的取值分布（决定术语表要多大）')
    from_frames = [f for f in frame_cnt if f.endswith('from')]
    for f in sorted(from_frames, key=lambda x: -frame_cnt[x])[:5]:
        tails = frame_tails[f]
        tot = sum(tails.values())
        print('   [%s] %d 条 / %d 种尾部' % (f[:46], tot, len(tails)))
        for t, n in tails.most_common(12):
            print('        %6d  %s' % (n, t[:46]))
        print('        前三名占 %.1f%%' % (100.0 * sum(n for _, n in tails.most_common(3)) / tot))

    sec('§3 前置标签取值（模板译文要不要带标签）')
    print('   带标签的模板条目：%d 条 / 标签取值 %d 种' % (sum(label_cnt.values()), len(label_cnt)))
    for lab, n in label_cnt.most_common(15):
        print('   %7d  (%s)' % (n, lab[:40]))

    sec('§4 尾部长度分布（1 词 = 可直接原样保留英文；>1 词要判是不是语言名/地名）')
    for k in sorted(tail_len):
        print('   %2d 词：%8d 条 %7.2f%%' % (k, tail_len[k], 100.0 * tail_len[k] / tpl))

    sec('§4b 尾部形状（决定「原样保留英文」这条规则能盖多宽）')
    shape = Counter()
    for frame, tails in frame_tails.items():
        if not frame.endswith(('of', 'from')):
            continue
        for t, n in tails.items():
            if not t:
                shape['空尾部'] += n
            elif re.search(r'[,;:]', t):
                shape['含逗号/分号/冒号（多半是列表或从句）'] += n
            elif '(' in t or ')' in t:
                shape['含括号'] += n
            elif len(t.split()) > 1:
                shape['多词（可能是语言名/专名短语）'] += n
            else:
                shape['单个词（可原样保留英文）'] += n
    sub = sum(shape.values())
    for k, n in shape.most_common():
        print('   %-38s %8d %7.2f%%' % (k, n, 100.0 * n / sub))
    print('   （分母 = of/from 结尾的框里的模板条数 %d，不是全部模板 %d）' % (sub, tpl))

    sec('§5 top10 框的样例尾部（写规则前先看真实取值）')
    for frame, n in frame_cnt.most_common(10):
        tails = frame_tails[frame]
        print('   [%s] %d 条 / 尾部 %d 种' % (frame[:46], n, len(tails)))
        for t, c in tails.most_common(4):
            print('        %6d  %s' % (c, t[:46]))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    sys.exit(main())
