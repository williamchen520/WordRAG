#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""探针：术语占位符在**真模型**上到底活不活得下来。

背景：`docs/TRANSLATION_PLAN.md` §3 把 ① 术语表定义成「术语先换占位符，翻完还原」。
但「换进去的令牌模型会不会原样吐回来」是个**经验问题**，不能猜（铁律 5）。
首轮实测（2026-10-20，qwen2.5 本地 Ollama）已经看到三种结局：
  · 句中并列两个令牌  → 原样保留
  · 句首单个令牌      → **整段删掉**
  · `; (label) specifically` → **整段删掉**
也就是说「静默丢失」是常态之一，所以必须量存活率，不能假设。

本探针拿 8 条**真实带标签释义**，对 4 种令牌形态各跑一遍，数：
  存活（输出里找得到核心串）/ 被改包装 / 被整段删掉

跑法（需要 5099 上的服务在跑，约 2 分钟）：
    ./venv_rag/Scripts/python.exe tests/probe_glossary_token.py
    ./venv_rag/Scripts/python.exe tests/probe_glossary_token.py --variants A,B
"""
from __future__ import print_function

import argparse
import json
import os
import re
import sys
import urllib.request

URL = 'http://127.0.0.1:5099/api/translate'

# 真实语料（`tests/measure_glossary_terms.py` §6 抽出来的那批），覆盖句首/句中/结尾。
# 第三列是「这条标签的固定中文」—— E/F 两种形态要用它，A–D 只用令牌。
TEXTS = [
    ("A device used for performing arithmetical calculations; (rare) a table on which loose counters are placed.",
     'rare', u'\u7f55\u7528'),
    ("(law) A formal accusation against somebody (often in a court of law).",
     'law', u'\u6cd5\u5f8b'),
    ("To lower in price or value; (law) specifically, of a bequest in a will.",
     'law', u'\u6cd5\u5f8b'),
    ("A planet thought to influence one's fate; (figuratively) fate or luck.",
     'figuratively', u'\u6bd4\u55bb'),
    ("Allied by blood; kindred by birth; specifically (law) related on the mother's side.",
     'law', u'\u6cd5\u5f8b'),
    ("An assembly plant in Mexico, (by extension) any similar plant abroad.",
     'by extension', u'\u5f15\u7533'),
    ("A crack which has sprung up in a mast, spar, or (rare) a plank or seam.",
     'rare', u'\u7f55\u7528'),
    ("Without binding future decisions; (law) used to allow a court to depart from precedent.",
     'law', u'\u6cd5\u5f8b'),
]

# 令牌形态：核心串都用 `GLOS7_1`，只有包装不同（B 没有包装，测「不带壳更稳不稳」）
VARIANTS = {
    'A': (u'\u27e6GLOS7_1\u27e7', re.compile(r'GLOS7_1')),       # ⟦GLOS7_1⟧
    'B': (u'GLOS7X1', re.compile(r'GLOS7X1')),                     # 裸词，无括号
    'C': (u'<<GLOS7_1>>', re.compile(r'GLOS7_1')),                 # ASCII 双尖括号
    'D': (u'[[GLOS7_1]]', re.compile(r'GLOS7_1')),                 # 双中括号
    # E/F：不换令牌，**直接把中文标签写进去**（目标是中文，模型通常不动目标语言片段）
    'E': (u'\uff08\u7f55\u7528\uff09', re.compile(u'\uff08?\\s*\u7f55\u7528\\s*\uff09?')),  # （罕用）
    'F': (u'\u3010\u7f55\u7528\u3011', re.compile(u'\u7f55\u7528')),                       # 【罕用】
}


def _opener():
    # 本地代理会拦 127.0.0.1（见 AGENTS §6），必须显式绕过
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def translate(text, timeout=150):
    body = json.dumps({'text': text, 'source_lang': 'en', 'target_lang': 'zh'}).encode('utf-8')
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json'})
    with _opener().open(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variants', default='A,B,C,D')
    args = ap.parse_args()
    want = [v.strip().upper() for v in args.variants.split(',') if v.strip()]

    print('令牌存活率探针：%d 条真实释义 × %d 种形态' % (len(TEXTS), len(want)))
    for key in want:
        token, core = VARIANTS[key]
        kept = changed = lost = other = 0
        print('\n=== 形态 %s  token=%r' % (key, token))
        for text, label, zh_label in TEXTS:
            if key in ('E', 'F'):
                # 不换令牌：把这条标签的**固定中文**直接写进去
                repl = u'\uff08%s\uff09' % zh_label if key == 'E' else u'\u3010%s\u3011' % zh_label
            else:
                repl = token
            masked = re.sub(r'\(%s\)' % re.escape(label), repl, text, count=1)
            try:
                out = translate(masked)
            except Exception as e:
                print('  [异常] %s: %s' % (type(e).__name__, str(e)[:80]))
                other += 1
                continue
            zh = out.get('translation') or ''
            src = out.get('source')
            has_core = core.search(zh)
            has_exact = repl in zh
            if has_exact:
                kept += 1
                flag = '原样'
            elif has_core:
                changed += 1
                flag = '核心在、包装被改'
            else:
                # 别把「MT 没被调用」误判成「令牌被丢」（铁律 52 的同类问题）
                flag = '丢失（source=%s）' % src
                if src == 'ai_qwen':
                    lost += 1
                else:
                    other += 1
            print('  %-22s %s' % (flag, zh[:70]))
        n = len(TEXTS)
        print('  → 原样 %d / 包装被改 %d / 丢失 %d / 其它 %d（共 %d）'
              % (kept, changed, lost, other, n))


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    main()
