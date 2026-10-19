# -*- coding: utf-8 -*-
"""V11.58 前后对比：结构化词源链进 prompt 之后，AI 上下文的字符数与命中率。

⚠️ **不许与假绿检验并发跑**（铁律 55：假绿会改写源码，并发量到的是中间态）。
跑之前确认 `tests/_falsify_v1158.py` 已经结束。

口径：
  · 固定 120 词分层抽样（seed 20261019），三层：常用（zipf ≥ 5）/ 中频 / 长尾，
    每层 40 词 —— 与 `tests/measure_ai_context.py` 同一个抽样函数，不另写一份。
  · 「有词源链」= `_render_etymology_chain` 返回非空。
  · 字符数只量【单词数据】那一段里**词源相关**的部分，不量整个 prompt
    （整个 prompt 里还有系统指令，与本版无关）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_etymology_prompt.py
"""
import json
import os
import random
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from console_io import make_console_safe  # noqa: E402

make_console_safe()

from ai_helper import AIHelper  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
WORDFREQ_DB = os.path.join(ROOT, 'data', 'wordfreq.db')
SEED = 20261019


def sample_words(conn, wf_conn, n_per_layer=40):
    """三层抽样：zipf ≥ 5 / 3 ≤ zipf < 5 / 其余。每层 n_per_layer 个。"""
    layers = {'high': [], 'mid': [], 'low': []}
    have = set()
    if wf_conn:
        try:
            for w, z in wf_conn.execute(
                    'SELECT word, zipf FROM word_zipf WHERE zipf > 0'):
                have.add(w)
                if z >= 5:
                    layers['high'].append(w)
                elif z >= 3:
                    layers['mid'].append(w)
                else:
                    layers['low'].append(w)
        except sqlite3.Error:
            pass
    rnd = random.Random(SEED)
    out = []
    for k in ('high', 'mid', 'low'):
        pool = sorted(set(layers[k]))
        if len(pool) > n_per_layer:
            pool = rnd.sample(pool, n_per_layer)
        out.extend((k, w) for w in pool)
    return out


def load_detail(conn, word):
    by_src = {}
    for src, raw in conn.execute(
            'SELECT source, etymology_detail FROM words WHERE word=?', (word,)):
        try:
            ed = json.loads(raw) if raw else None
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(ed, dict):
            by_src[src] = ed
    return by_src


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    wf = None
    if os.path.exists(WORDFREQ_DB):
        wf = sqlite3.connect('file:%s?mode=ro' % WORDFREQ_DB, uri=True)

    words = sample_words(conn, wf)
    chain = AIHelper._render_etymology_chain

    n = hit = 0
    chars_chain = 0
    per_layer = {'high': [0, 0], 'mid': [0, 0], 'low': [0, 0]}
    samples = []
    for layer, w in words:
        ed = load_detail(conn, w)
        lines = chain(ed)
        n += 1
        per_layer[layer][0] += 1
        if lines:
            hit += 1
            per_layer[layer][1] += 1
            c = sum(len(x) + 1 for x in lines)
            chars_chain += c
            if len(samples) < 10:
                samples.append((w, lines))

    hdr = '=' * 78
    print(hdr)
    print('V11.58 结构化词源链：进入 prompt 后的命中率与体积')
    print(hdr)
    print('抽样 %d 词（seed %d，三层各 40）' % (n, SEED))
    print('有词源链的 %d 词（%.1f%%）' % (hit, 100.0 * hit / max(n, 1)))
    for k in ('high', 'mid', 'low'):
        tot, h = per_layer[k]
        print('   %-5s %2d / %-2d （%.0f%%）' % (k, h, tot, 100.0 * h / max(tot, 1)))
    print()
    print('有链的那些词：平均 %.0f 字符/词（新增到 prompt 的量）'
          % (chars_chain / max(hit, 1)))
    print()
    print('样本：')
    for w, lines in samples:
        print('   %s' % w)
        for l in lines:
            print('   %s' % l)
    print()
    print('⚠️ 全表真值见 `tests/measure_etymology_fields.py`（不抽样）。'
          '本脚本只回答「常用词碰到的概率」。')
    conn.close()
    if wf:
        wf.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
