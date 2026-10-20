#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""量「术语表层（glossary，① 正体）」到底有多少对象可以作用。

`docs/TRANSLATION_PLAN.md` §3 把 ① 定义成**滤镜**（术语先换占位符，翻完还原），
并估「100–300 条（未量，是估的）」。估数目不等于估**对象**：表写 300 行，全库
只有 1,784 条释义能被它作用，这一层就不值得建。所以先量对象（铁律 5 / 20 / 32）。

四个口径，分开量，不许混：

  §1 句首括号标签     `(obsolete) A ...`      —— 受控位置，替换不会误伤
  §2 句中括号标签     `...; (countable) an ...` —— 同样受控（括号内恰好是表里的词）
  §3 开放集括号       `(something)` / `(law of tort)` / `(1608–1763)`
                      —— 93,609 种取值，**不碰**（铁律 47：白名单不会自己长）
  §4 候选术语**裸词**  句子中间出现的 `obsolete` / `transitive` / `plural`
                      —— 这里替换会误伤真句子（`the law of the land`），量出来再决定

另量两件容易想当然的事：

  §5 带标签的条目里，有多少其实**已经被模板层吃掉**（render() != None）—— 
     同一批数据被两层争，先看清谁在管
  §6 `(law)` 这种括号，抽 30 条人眼核对：是语域标签，还是「法律」这个真词

跑法（只读，约 90 s）：
    ./venv_rag/Scripts/python.exe tests/measure_glossary_terms.py
    ./venv_rag/Scripts/python.exe tests/measure_glossary_terms.py --limit 200000   # 只扫前 N 行
"""
from __future__ import print_function

import argparse
import collections
import io
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import def_template                      # noqa: E402  LABELS / LANGUAGES / RULES / render
import glossary                          # noqa: E402  TERMS（本层实际用的全表）

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

_LEAD = re.compile(r'^\s*\(([^()]{1,40})\)')
_ANY = re.compile(r'\(([^()]{1,40})\)')
_WORD = re.compile(r"[a-z][a-z'\-]{1,30}")

# §4 的候选：语域/语法词（都用名词或形容词单数形态，不做词形还原 —— 铁律 30）
CANDIDATES = sorted(def_template.LABELS) + [
    'countable', 'uncountable', 'usually', 'chiefly', 'mostly', 'especially',
    'plural', 'singular', 'verb', 'noun', 'adjective', 'adverb', 'pronoun',
    'gerund', 'participle', 'infinitive', 'spelling', 'form', 'synonym',
    'antonym', 'abbreviation', 'initialism', 'acronym',
]


def iter_defs(limit):
    conn = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    n = 0
    try:
        for (raw,) in conn.execute(
                'SELECT definitions FROM words WHERE definitions IS NOT NULL'):
            n += 1
            if limit and n > limit:
                return
            try:
                defs = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(defs, list):
                continue
            for d in defs:
                t = d.get('text') if isinstance(d, dict) else d
                if isinstance(t, str) and t.strip():
                    yield t
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='只扫前 N 行 words（调试用）')
    ap.add_argument('--show', type=int, default=30, help='§6 人眼抽样条数')
    args = ap.parse_args()

    total = 0
    lead_hit = 0
    any_hit = 0
    both = 0
    lead_labels = collections.Counter()
    other_paren = collections.Counter()
    bare = collections.Counter()
    bare_any = 0
    tagged_texts = []          # 带白名单标签的原文（供 §5 / §6）
    labelled_lawish = collections.defaultdict(list)
    # §2b / §7：术语表层**实际**用的表（LABELS + terms，71 条）
    terms_hit = 0
    one_label = 0
    multi_label = 0
    at_start = 0
    not_start = 0
    term_counts = collections.Counter()

    for t in iter_defs(args.limit):
        total += 1
        low = t.lower()
        has_lead = False
        m = _LEAD.match(t)
        if m:
            lab = m.group(1).strip().lower()
            lead_labels[lab] += 1
            if lab in def_template.LABELS:
                has_lead = True
        has_any = False
        for m2 in _ANY.finditer(t):
            inner = m2.group(1).strip().lower()
            if inner in def_template.LABELS:
                has_any = True
            else:
                other_paren[inner] += 1
        if has_lead:
            lead_hit += 1
        if has_any or has_lead:
            any_hit += 1
            if len(tagged_texts) < 4000:
                tagged_texts.append(t)
            ml = _ANY.search(t)
            if ml:
                labelled_lawish[ml.group(1).strip().lower()].append(t)
        if has_lead and has_any:
            both += 1

        # §2b / §7：用**本层实际认的全表**（71 条）再数一遍。
        # 口径与 glossary.plan() 保持一致：只有**恰好一个**标签才处理。
        thits = [(m3.start(), m3.group(1).strip().lower()) for m3 in _ANY.finditer(t)]
        thits = [(pos, k) for pos, k in thits if k in glossary.TERMS]
        if thits:
            terms_hit += 1
            for _pos, k in thits:
                term_counts[k] += 1
            if len(thits) == 1:
                one_label += 1
                if not t[:thits[0][0]].strip():
                    at_start += 1
                else:
                    not_start += 1
            else:
                multi_label += 1

        words = set(_WORD.findall(low))
        if words:
            inter = words.intersection(CANDIDATES)
            if inter:
                bare_any += 1
                for w in inter:
                    bare[w] += 1

    print('释义总数 %d' % total)
    print()
    print('§1 句首括号标签命中（白名单内） %d = %.3f%%' % (lead_hit, 100.0 * lead_hit / total))
    print('§2 任意位置白名单括号标签   %d = %.3f%%' % (any_hit, 100.0 * any_hit / total))
    print('    其中句首+句中同时出现     %d' % both)
    print()
    print('§2b 本层实际认的全表（%d 条 = labels %d + terms %d）'
          % (len(glossary.TERMS), len(glossary.LABELS), len(glossary.TERMS) - len(glossary.LABELS)))
    print('     命中释义 %d = %.3f%%' % (terms_hit, 100.0 * terms_hit / total))
    print('§7 位置与多标签分布（决定本层能处理多少）：')
    print('     恰好 1 个标签 → 本层处理   %d（%.1f%%）'
          % (one_label, 100.0 * one_label / max(1, terms_hit)))
    print('         · 句首 → 前缀          %d' % at_start)
    print('         · 其余 → 拼到句末      %d  ← **位置会丢，这是已知代价**' % not_start)
    print('     >=2 个标签 → 本层不做     %d（%.1f%%）'
          % (multi_label, 100.0 * multi_label / max(1, terms_hit)))
    miss_terms = [k for k in glossary.TERMS if k not in term_counts]
    if miss_terms:
        print('     表里有、全库一次没命中   %d 条：%s'
              % (len(miss_terms), '、'.join(sorted(miss_terms))))
    print('§3 非白名单括号取值种类     %d（不碰）' % len(other_paren))
    print()
    print('§3 top 25（非白名单，看开放集长什么样）')
    for k, v in other_paren.most_common(25):
        print('    %-30s %d' % (k, v))

    # §3b 开放集里「长得像标签」的那批到底多大 —— 决定表以后能长多少
    # 形态判据只用来**圈候选**，不用来决定收录（铁律 47：形态规则≠白名单，
    # 真实反例就在这批里：`something` / `oh` / `s` 都符合形态，都不是标签）。
    shape = re.compile(r'^[a-z][a-z \-]{1,24}$')
    shaped = [(k, v) for k, v in other_paren.items() if shape.match(k)]
    shaped.sort(key=lambda kv: -kv[1])
    shaped_occ = sum(v for _, v in shaped)
    print('§3b 开放集里形态像标签的：%d 种 / %d 次 = %.3f%%（上限，仍需人工筛）'
          % (len(shaped), shaped_occ, 100.0 * shaped_occ / total))
    for k, v in shaped[:15]:
        print('    %-26s %d' % (k, v))
    print()
    print('§4 裸词候选：命中释义 %d = %.2f%%' % (bare_any, 100.0 * bare_any / total))
    for k, v in bare.most_common(20):
        print('    %-20s %d' % (k, v))

    # §5 带标签的这批里，模板层已经在管多少
    already = 0
    miss = []
    for t in tagged_texts:
        try:
            r = def_template.render(t)
        except Exception:
            r = None
        if r:
            already += 1
        elif len(miss) < 12:
            miss.append(t)
    print()
    print('§5 带白名单标签的样本 %d 条里，模板层已能译 %d 条 = %.1f%%'
          % (len(tagged_texts), already, 100.0 * already / max(1, len(tagged_texts))))
    print('    模板层吃不下的样例：')
    for t in miss:
        print('      -', t[:100])

    # §6 (law) 这类到底是不是标签
    print()
    print('§6 `(law)` 抽样 %d 条（判断括号里是语域标签还是真词）：' % args.show)
    for t in labelled_lawish.get('law', [])[:args.show]:
        print('      -', t[:110])


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    main()
