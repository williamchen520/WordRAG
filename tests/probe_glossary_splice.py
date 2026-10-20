#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""探针：术语表的**拼接**机制在真模型上译得对不对。

占位符路线已被 `probe_glossary_token.py` 否掉（六种形态上限 62.5%，且丢失是静默的）。
剩下确定性路线只有两条，差别在**译文质量**：

  H1 「整段去标签」：把 `(rare)` 删掉，整句翻（1 次调用，上下文完整），
      再把 `（罕用）` 补到句首/句末 —— 位置会丢（句中标签被挪到末尾）。
  H2 「按标签切段」：标签两侧各翻一次（2 次调用），位置精确 ——
      但左侧常是**残句**（`…mast, spar, or`），很可能译坏。

两条都是「没有令牌可丢」，所以比的不是可靠性而是**可读性**。本探针把两条的
真输出并排打出来，人眼判；数字只用来确认调用次数。

跑法（需要 5099 上的服务在跑，约 40 s）：
    ./venv_rag/Scripts/python.exe tests/probe_glossary_splice.py
"""
from __future__ import print_function

import argparse
import json
import re
import sys
import urllib.request

URL = 'http://127.0.0.1:5099/api/translate'

TEXTS = [
    ("A device used for performing arithmetical calculations; (rare) a table on which loose counters are placed.",
     'rare', u'\u7f55\u7528'),
    ("(law) A formal accusation against somebody (often in a court of law).",
     'law', u'\u6cd5\u5f8b'),
    ("A crack which has sprung up in a mast, spar, or (rare) a plank or seam.",
     'rare', u'\u7f55\u7528'),
    ("A planet thought to influence one's fate; (figuratively) fate or luck.",
     'figuratively', u'\u6bd4\u55bb'),
    ("An assembly plant in Mexico, (by extension) any similar plant abroad.",
     'by extension', u'\u5f15\u7533'),
    ("Allied by blood; kindred by birth; specifically (law) related on the mother's side.",
     'law', u'\u6cd5\u5f8b'),
]

_LABEL = re.compile(r'\(([^()]{1,40})\)')


def _opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def translate(text, timeout=150):
    body = json.dumps({'text': text, 'source_lang': 'en', 'target_lang': 'zh'}).encode('utf-8')
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json'})
    with _opener().open(req, timeout=timeout) as r:
        d = json.loads(r.read().decode('utf-8'))
    return d.get('translation') or '', d.get('source')


def h1(text, label, zh):
    """整段去标签 + 位置规则（句首→前缀；其余→后缀）。1 次调用。"""
    at_start = re.match(r'^\s*\(%s\)' % re.escape(label), text) is not None
    bare = re.sub(r'\(%s\)' % re.escape(label), '', text, count=1).strip()
    out, src = translate(bare)
    fixed = u'\uff08%s\uff09' % zh
    return (fixed + out) if at_start else (out + fixed), src, 1


def h2(text, label, zh):
    """按标签切段，逐段翻。2 次调用，位置精确。"""
    m = _LABEL.search(text)
    left, right = text[:m.start()].strip(), text[m.end():].strip()
    parts = []
    calls = 0
    for seg in (left, right):
        if not seg:
            continue
        out, src = translate(seg)
        calls += 1
        parts.append(out)
    # 左侧译文中常以「，」「；」结尾，中文不需要再接空格
    return (u'\uff08%s\uff09' % zh).join(parts), 'ai_qwen', calls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='', help='只跑第 N 条（1 起）')
    args = ap.parse_args()
    for i, (text, label, zh) in enumerate(TEXTS, 1):
        if args.only and str(i) != args.only:
            continue
        print('\n=== %d) %s' % (i, text))
        a, sa, ca = h1(text, label, zh)
        b, sb, cb = h2(text, label, zh)
        print('  H1 整段去标签(%d 调用, %s): %s' % (ca, sa, a))
        print('  H2 按标签切段(%d 调用, %s): %s' % (cb, sb, b))


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    main()
