#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_shortest_path.py —— 假绿检验：check_shortest_path.py 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或断言写成了恒真）。

变异（都落在 query_graph.py 的 query_shortest_path）：
  A  去掉 `nbr in visited` 判重（源码级，§6 静态断言直接红）
  B  反向查询不标 reversed（§2「反向边 reversed=True」红）
  C  深度上限失效：max_depth+1 改成 max_depth+100（§5「depth-exceeded」红）
  D  target-absent 与 depth-exceeded 混成一个 reason（§3 红）

V11.135 / WO-26：还原统一走 `_falsify_io`（原始字节 + finally + atexit/SIGTERM 兜底），
不再自己维护一份 `_BACKUP`。锚点按 LF 写，`_falsify_io` 会按文件实际行尾对齐。

用法：python tests/_falsify_shortest_path.py
"""
import os
import subprocess
import sys

from _falsify_io import PY, AnchorMissing, mutated, verify_restored

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web_service', 'query_graph.py')
GUARD = os.path.join(ROOT, 'tests', 'check_shortest_path.py')
TIMEOUT = 30


def run():
    try:
        r = subprocess.run([PY, GUARD], capture_output=True, text=True,
                           encoding='utf-8', timeout=TIMEOUT)
        return r, False
    except subprocess.TimeoutExpired:
        return None, True


def mutate(name, old, new, expect_section):
    try:
        with mutated(SRC, old, new):
            r, timed_out = run()
    except AnchorMissing:
        print('  [skip] 锚点没命中，变异没生效：%s' % name)
        return False
    if timed_out:
        print('  MISS %s  rc=TIMEOUT（改坏后拖死，守卫没干净地红）' % name)
        return False
    hit = (expect_section in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[%s]=%s'
          % ('HIT ' if ok else 'MISS', name, r.returncode, expect_section, hit))
    return ok


def main():
    print('=== 假绿检验：check_shortest_path.py 会不会红 ===')
    results = []

    # A. 去掉 visited 判重 —— §0 源码级断言最先拦下（不跑 BFS，不会被拖死）
    results.append(mutate(
        'A 去掉 visited 判重',
        '                if not nbr or nbr in visited:',
        '                if not nbr:',
        '§0'))

    # B. 反向不标 reversed —— §2「反向边 reversed=True」红
    results.append(mutate(
        'B 反向不标 reversed',
        "                            'reversed': rev,",
        "                            'reversed': False,",
        '§2'))

    # C. 深度上限失效 —— §5「depth-exceeded」红（big→enormous 限 2 跳仍可达）
    results.append(mutate(
        'C 深度上限失效',
        '    for depth in range(1, max_depth + 1):',
        '    for depth in range(1, max_depth + 100):',
        '§5'))

    # D. target-absent 混成 depth-exceeded —— §3 红
    results.append(mutate(
        'D target-absent 混成超限',
        "        return {'reachable': False, 'reason': 'target-absent', 'depth': 0}",
        "        return {'reachable': False, 'reason': 'depth-exceeded', 'depth_exceeded': True, 'depth': 0}",
        '§3'))

    hits = sum(1 for r in results if r)
    total = len(results)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (total, hits, total - hits))
    if not verify_restored():
        return 1
    return 0 if hits == total else 1


if __name__ == '__main__':
    sys.exit(main())
