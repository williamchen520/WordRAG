#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.69 真服务实测：账本能不能如实反映「一页里几条真的进了模型」。

用真服务（5099）+ 真模型，**不用桩** —— 桩只能证明「逻辑分支对了」，
证明不了「账本上的数字和真实开销对得上」。

同一个词页打两遍：
  第一遍：受控层能接的接走，剩下的进模型；
  第二遍：同一批必须**全部**从 TM 回来，`mt` 桶不能再涨。

这两遍的差值就是阶段 3 唯一能给出的承诺：**受控的层越多，重复越少花钱**。

用法（先起服务）：
    ./venv_rag/Scripts/python.exe tests/probe_translate_ledger.py
"""
import json
import os
import sys
import time
import urllib.request

BASE = 'http://127.0.0.1:5099'
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# 一个词页的真实形状：受控层各一条 + 自由文本
PAGE = [
    'plural of pie',                                  # 模板层
    'hood',                                           # 词条直查
    '(law) A formal accusation brought by a grand jury',   # 术语表（滤镜，仍要翻）
    'a small garden tool with a curved blade used for pruning',   # MT
    'The committee reached a decision after three long meetings.',  # MT
    'From Middle English, probably borrowed from an Old Norse compound.',  # MT
]


def post(path, payload):
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={'Content-Type': 'application/json'})
    t0 = time.time()
    with _OPENER.open(req, timeout=300) as r:
        return json.loads(r.read().decode('utf-8')), time.time() - t0


def get(path):
    with _OPENER.open(BASE + path, timeout=60) as r:
        return json.loads(r.read().decode('utf-8'))


def main():
    print('打一页 %d 条，两遍' % len(PAGE))
    for rnd in (1, 2):
        print('\n--- 第 %d 遍 ---' % rnd)
        wall = 0.0
        for t in PAGE:
            j, dt = post('/api/translate', {'text': t})
            wall += dt
            print('  %-11s %6.2fs  %s' % (j.get('source'), dt, t[:46]))
        s = get('/api/translate/stats')
        print('  账本: layers=%s' % json.dumps(s['layers'], ensure_ascii=False))
        print('        total=%d requests=%d conserved=%s mt_share=%s'
              % (s['total'], s['requests'], s['conserved'], s['mt_share']))
        print('        mt: calls=%d avg=%s max=%s min=%s'
              % (s['mt']['calls'], s['mt']['ms_avg'], s['mt']['ms_max'], s['mt']['ms_min']))
        print('  这一遍墙钟 %.1fs' % wall)

    s = get('/api/translate/stats')
    print('\n=== 汇总 ===')
    print('受控层接走: template=%d ecdict=%d glossary=%d tm=%d'
          % (s['layers']['template'], s['layers']['ecdict'],
             s['layers']['glossary'], s['layers']['tm']))
    print('真进模型  : mt=%d（共 %d 次请求，占 %.1f%%）'
          % (s['layers']['mt'], s['total'], 100.0 * s['mt_share']))
    print('守恒       : %s' % s['conserved'])
    mem = get('/api/translate/memory')
    print('TM 账本    : rows=%d hits=%d' % (mem['rows'], mem['hits']))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
