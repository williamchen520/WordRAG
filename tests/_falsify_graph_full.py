#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_full.py —— 假绿检验：证明 check_graph_full.py 会红。

变异三处，各自独立：改坏 → 跑守卫 → 应 rc!=0 → 还原。若某处 rc==0 说明守卫瞎了。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_graph_full.py')
PY = os.path.join(ROOT, 'venv_rag', 'Scripts', 'python.exe')
CONSTANTS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')
GRAPH_MOD = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')
GUARD_SRC = os.path.join(ROOT, 'tests', 'check_graph_full.py')


def read(p):
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(s)


def run():
    return subprocess.run([PY, GUARD], capture_output=True, text=True, encoding='utf-8')


def mutate(name, path, old, new, expect_section):
    s = read(path)
    if old not in s:
        print('  [skip] 锚点没命中，变异没生效：%s' % name)
        return False
    write(path, s.replace(old, new, 1))
    r = run()
    write(path, s)  # 还原
    hit = (expect_section in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[%s]=%s'
          % ('HIT ' if ok else 'MISS', name, r.returncode, expect_section, hit))
    return ok


def main():
    print('=== 假绿检验：check_graph_full.py 会不会红 ===')
    results = []

    # A. 深度旋回 3（最危险的回归）
    results.append(mutate(
        'A 深度改回 3',
        CONSTANTS,
        'fullNetworkMaxDepth: 2,',
        'fullNetworkMaxDepth: 3,',
        '§1'))

    # B. fetch 不再拼 max_depth（接线断掉）
    results.append(mutate(
        'B 摘掉 max_depth 参数',
        GRAPH_MOD,
        " + '&max_depth=' + GRAPH_CONFIG.fullNetworkMaxDepth",
        '',
        '§1'))

    # C. 预算阈值收紧到 50（数字守卫生效）
    results.append(mutate(
        'C 预算阈值 300 → 50',
        GUARD_SRC,
        'NODE_BUDGET = 300',
        'NODE_BUDGET = 50',
        '§2'))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
