#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_translation_templates.py —— 「受控翻译」到底有多少空间？

要回答的问题（用户在 2026-10-19 提的）：
    「如果我们要做一个**自己控制**的翻译功能，是不是必须用这个语料库的方法，
      或者做自己的语料库？」

口径先说清楚（这是本脚本存在的理由）：
    · 「翻译语料库」有三种完全不同的东西，混在一起谈就会得出错结论：
        ① 词级对译表（word -> 某个语言的词）      —— kaikki `translations` 就是这个，10.19% 覆盖
        ② 句级翻译记忆（TM：原文 -> 译文，可复用）—— 需要**自己攒**，没人现成给
        ③ 术语表（glossary：受控词 -> 固定译法）  —— 小、精、人工可维护
    · 真正让翻译「受控」的是 ③ + ②，不是 ①。
    · 本脚本量的是：**我们的释义里，有多少是模板句**（可规则化，100% 受控）、
      有多少是**完全重复的句子**（可进 TM，命中即 100% 一致）、
      剩下的才是必须交给 MT 的自由文本。

数据源：`vocabulary.db` 的 `words.definitions`（JSON 数组，元素 {"pos","text"}）。
        只读，不开写事务。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_translation_templates.py
    ./venv_rag/Scripts/python.exe tests/measure_translation_templates.py --limit 200000   # 抽样快跑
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


# ---------------------------------------------------------------- 模板判据
# 只收「构词/屈折说明」这类**结构性**句子。判据写得窄一点：
# 宁可漏（算进自由文本），不要误（把真句子当模板）。
LEAD_LABEL = re.compile(r'^(?:\([^)]{0,40}\)\s*)+')          # 去掉 "(obsolete) " 这类前置标签

TEMPLATES = [
    # 注意：`[^.]{0,60}` 而不是 20 —— 真实句式会长到
    # "third-person singular simple present indicative of eat"（中间 25 个字符），
    # 卡 20 会把最长的那类漏掉（这类恰恰是 MT 最容易翻错的）。
    # V11.64 修正：这里原来写的是 `inflection of`，而这条正则的模式是
    # `(?:…|inflection of)\b[^.]{0,60}?\bof\b` —— 交替项自己吃掉了那个 `of`，
    # 后面还要求再有一个 `of`，于是 `inflection of be able to:` 这类**真模板**
    # 一条都进不了模板类、被算成自由文本（实测 41 条）。改成 `inflection`。
    ('屈折-of',      re.compile(
        r'^(?:plural|singular|comparative|superlative|past|past participle|present participle|'
        r'third-person singular|first-person singular|second-person singular|third-person plural|'
        r'first-person plural|simple past|simple past tense|past tense|past participle form|'
        r'present participle form|gerund|inflection)\b[^.]{0,60}?\bof\b', re.I)),
    ('变体-of',      re.compile(
        r'^(?:alternative form|alternative spelling|alternative letter-case form|obsolete form|'
        r'obsolete spelling|archaic form|archaic spelling|misspelling|eye dialect|'
        r'pronunciation spelling|nonstandard form|nonstandard spelling|informal form|'
        r'standard spelling|rare form|rare spelling|uncommon form)\b[^.]{0,60}?\bof\b', re.I)),
    ('缩写-of',      re.compile(
        r'^(?:abbreviation|acronym|initialism|contraction|clipping|shortening|diminutive|'
        r'augmentative|feminine|masculine|neuter)\b[^.]{0,60}?\bof\b', re.I)),
    ('同反义-of',    re.compile(r'^(?:synonym|antonym|hypernym|hyponym)\b[^.]{0,60}?\bof\b', re.I)),
    # 专名释义：`a surname` / `a placename:` / `a female given name` ——
    # 看着像自由文本，其实是**表格化的**（首轮扫描里出现最多的 15 条全是这一类，
    # 光 "a surname" 就 36,251 次）。规则不用 20 条就能全覆盖。
    ('专名',         re.compile(
        r'^(?:a|an)\s+(?:surname|given name|female given name|male given name|place name|placename|'
        r'place|number of places|village|town|city|river|municipality|hamlet|parish|county|'
        r'province|state|island|lake|mountain|genus|species|company|brand|'
        r'unincorporated community|neighborhood|district)\b', re.I)),
    ('X form of Y',  re.compile(r'^[a-z][a-z -]{0,24}\b(?:form|spelling|plural|variant)\s+of\b', re.I)),
    ('参见/用法标签', re.compile(
        r'^(?:used to|used in|used as|used attributively|used only in|only used in|'
        r'see|compare|alternative capitalization of)\b', re.I)),
]


def classify(text):
    """返回 (类别, 归一化文本)。归一化只用于重复率统计，不改原文。"""
    t = LEAD_LABEL.sub('', text).strip()
    t = t.rstrip('.')
    low = ' '.join(t.split()).lower()
    for name, rx in TEMPLATES:
        if rx.match(low):
            return name, low
    return '自由文本', low


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='只扫前 N 行（0 = 全库）')
    args = ap.parse_args()

    if not os.path.exists(DB):
        print('找不到 %s' % DB)
        return 2

    sec('§0 口径')
    print('  释义来源：words.definitions（JSON 数组，元素 {"pos","text"}）')
    print('  「模板」= 构词/屈折说明类句式，可用「槽位 + 固定译法」100% 受控地生成译文')
    print('  「重复」= 归一化后完全相同的字符串，可进翻译记忆（TM），命中即与上次一字不差')

    conn = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    sql = "SELECT definitions FROM words WHERE definitions IS NOT NULL AND definitions <> ''"
    if args.limit:
        sql += ' LIMIT %d' % args.limit

    sec('§1 扫描')
    t0 = time.time()
    rows = 0
    total = 0
    bad_json = 0
    cat = Counter()
    uniq = Counter()            # 归一化文本 -> 次数
    cat_uniq = {}               # 归一化文本 -> 类别
    template_examples = {}

    for (raw,) in conn.execute(sql):
        rows += 1
        try:
            items = json.loads(raw)
        except Exception:
            bad_json += 1
            continue
        if not isinstance(items, list):
            bad_json += 1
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
            c, norm = classify(text)
            cat[c] += 1
            if norm not in cat_uniq:
                cat_uniq[norm] = c
                if c != '自由文本' and len(template_examples.get(c, [])) < 3:
                    template_examples.setdefault(c, []).append(text[:110])
            uniq[norm] += 1
        if rows % 500000 == 0:
            print('   ... %d 行 / %d 条释义（%.0fs）' % (rows, total, time.time() - t0))
            sys.stdout.flush()

    conn.close()
    dt = time.time() - t0
    print('   扫完：%d 行 / %d 条释义 / %d 条归一化去重 / 坏 JSON %d（%.1fs）'
          % (rows, total, len(uniq), bad_json, dt))
    if total == 0:
        print('   没有释义，无法继续')
        return 1

    sec('§2 模板占比（按出现次数 —— 用户实际要翻的量）')
    tpl_total = total - cat['自由文本']
    print('   %-14s %10s %8s' % ('类别', '条数', '占比'))
    print('   ' + '-' * 36)
    for name, n in cat.most_common():
        print('   %-14s %10d %7.2f%%' % (name, n, 100.0 * n / total))
    print('   ' + '-' * 36)
    print('   模板合计       %10d %7.2f%%   <- 这一块可以「槽位 + 固定译法」，不经过 MT'
          % (tpl_total, 100.0 * tpl_total / total))
    print('   自由文本       %10d %7.2f%%   <- 这一块才需要 MT / 人工' % (cat['自由文本'],
                                                                      100.0 * cat['自由文本'] / total))

    sec('§3 重复率（翻译记忆能省多少）')
    dup_occurrences = total - len(uniq)
    print('   去重后 %d 条，重复出现 %d 次 → 若建成 TM，**%.2f%%** 的翻译请求可在本地直接命中'
          % (len(uniq), dup_occurrences, 100.0 * dup_occurrences / total))
    top = uniq.most_common(15)
    print('\n   出现最多的 15 条（归一化后，截断显示）：')
    for text, n in top:
        print('   %7d  [%s]  %s' % (n, cat_uniq[text], text[:70]))

    sec('§4 去重后的构成（口径不同，结论也不同）')
    u_total = len(uniq)
    u_cat = Counter(cat_uniq.values())
    for name, n in u_cat.most_common():
        print('   %-14s %10d %7.2f%%' % (name, n, 100.0 * n / u_total))
    print('   -> 注意：模板句在「出现次数」里占比高，在「去重后」里占比低 ——')
    print('      两个数都对，但一个决定**译多少条**，一个决定**要写多少条规则/记忆**。')

    sec('§5 模板样例（每类前 3 条，原文）')
    for name, _ in TEMPLATES:
        ex = template_examples.get(name)
        if not ex:
            continue
        print('   [%s]' % name)
        for e in ex:
            print('      - %s' % e)

    sec('§6 结论（由上面的数直接读出来）')
    tpl_pct = 100.0 * tpl_total / total
    dup_pct = 100.0 * dup_occurrences / total
    free_pct = 100.0 * cat['自由文本'] / total
    print('   1. 模板类释义 %.2f%%（按次数）—— 这部分不需要「翻译语料库」，需要的是**一张术语表 +' % tpl_pct)
    print('      十几个句式模板**；它们本来就该是一对一固定译法（"plural of X" 永远译成「X 的复数」），')
    print('      交给 MT 反而每次措辞都可能不同。')
    print('   2. 完全重复的字符串占 %.2f%% —— 这部分是**翻译记忆**的天然内容，但要自己攒' % dup_pct)
    print('      （每次翻译结果落库，下次命中），没有任何公开语料库会替我们攒这一份。')
    print('   3. 剩下 %.2f%% 是自由文本 —— 只有这块需要 MT；受控的做法是「MT 只做初稿，' % free_pct)
    print('      译文落库、可改、改一次全局生效」，而不是每次现场调模型。')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    sys.exit(main())
