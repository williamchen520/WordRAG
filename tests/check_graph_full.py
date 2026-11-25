#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_graph_full.py —— 全图模式默认深度 ≤ 2（V11.98 图谱优化第一刀）

背景（2026-10-22 用户截图）：biology 的「全图模式」是一团毛球，画面一半是
collection / collect 那团橙色派生词。量过（tests/measure_graph_hub.py，真库全量）：

  - 全图 BFS 默认 max_depth=3：biology **509 节点**，其中**第 3 层 350 个 = 69%**，
    整个「远亲 flood」几乎全在第 3 层（collection 家族也在第 3 层才冒出来）。
  - 把深度压到 2：biology 509 → **159**（−69%）、dictionary 504 → 127、free 313 → 89、
    encyclopedia 411 → 63，而且 biology 的 collection 家族 **0 个**。

本守卫钉三件事（不许悄悄退回 depth=3）：
  §1 前端接线：GRAPH_CONFIG.fullNetworkMaxDepth 存在且 == 2；full_network 的 fetch
     真的带上了 max_depth（剥注释后查字符串，注释挡不住 —— 但「取到什么值」还得靠 §2）。
  §2 数字复算：6 个 hub 词在 depth=2 下全图节点数各自 < 300，且 biology 的
     collection 家族节点数为 0（flood 确实被挡掉）。
  §3 反向判据：biology 在 depth=3 下节点数必须 > depth=2 —— 证明这个旋钮真能改东西，
     判据不是恒真（深度改大却没反应 = 这里会红）。

判据来源：与 web_api.py 的 query_full_network **共用同一实现**（import，不复制 BFS）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_graph_full.py
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from console_io import make_console_safe  # noqa: E402

make_console_safe()

import web_api  # noqa: E402  只借 query_full_network
import measure_ctx_surface  # noqa: E402  复用 strip_noise（剥 JS 注释，同一实现）

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
JS_DIR = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')

HUBS = ('biology', 'dictionary', 'free', 'encyclopedia', 'science', 'water')
DEPTH_CAP = 2
NODE_BUDGET = 300  # depth=2 下每个 hub 的全图节点数上限（实测最大 biology 159，留足余量）
COLLECTION_MARKERS = ('collect', 'aggregation', 'accumulation', 'assemblage')

TAG = '[graph-full]'
ok = True


def check(cond, msg):
    global ok
    print('  %s %s' % ('PASS' if cond else 'FAIL', msg))
    if not cond:
        ok = False


def say(h):
    print('\n' + h)


def open_ro():
    c = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    c.row_factory = sqlite3.Row
    return c


def read(p):
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    global ok
    say('=== §1 前端接线：默认深度 == 2，且真传了 max_depth ===')

    cn = read(os.path.join(JS_DIR, 'constants.js'))
    m = re.search(r'fullNetworkMaxDepth\s*:\s*(\d+)', cn)
    check(m is not None, 'GRAPH_CONFIG.fullNetworkMaxDepth 存在')
    depth = int(m.group(1)) if m else -1
    check(depth == DEPTH_CAP, 'fullNetworkMaxDepth == %d（实际 %d）' % (DEPTH_CAP, depth))

    gm = measure_ctx_surface.strip_noise(read(os.path.join(JS_DIR, 'graph-module.js')))
    wired = ("'&max_depth=' + GRAPH_CONFIG.fullNetworkMaxDepth" in gm
             or '"&max_depth=" + GRAPH_CONFIG.fullNetworkMaxDepth' in gm)
    check(wired, 'full_network 的 fetch 真的拼上了 max_depth（剥注释后）')

    say('=== §2 数字复算：depth=%d 下 hub 词全图够小、collection 团消失 ===' % DEPTH_CAP)
    c = open_ro()
    for w in HUBS:
        net = web_api.query_full_network(c, w, max_depth=DEPTH_CAP,
                                          max_breadth=30, max_nodes=500)
        n = net['node_count']
        check(n < NODE_BUDGET, '%-14s depth=%d 全图 %d 节点 < %d' % (w, DEPTH_CAP, n, NODE_BUDGET))

    net = web_api.query_full_network(c, 'biology', max_depth=DEPTH_CAP,
                                     max_breadth=30, max_nodes=500)
    coll = [x['label'] for x in net['nodes']
            if any(k in x['label'].lower() for k in COLLECTION_MARKERS)]
    check(len(coll) == 0, 'biology 的 collection 家族节点 == 0（远亲 flood 被挡掉）')

    say('=== §3 反向判据：depth 旋钮真的会改东西（不许恒真） ===')
    d2 = web_api.query_full_network(c, 'biology', max_depth=2, max_breadth=30, max_nodes=500)['node_count']
    d3 = web_api.query_full_network(c, 'biology', max_depth=3, max_breadth=30, max_nodes=500)['node_count']
    check(d3 > d2, 'biology depth=3（%d）> depth=2（%d）—— 旋钮有效' % (d3, d2))
    c.close()

    print('\n结论：' + ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
