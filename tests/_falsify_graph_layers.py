#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_layers.py —— 假绿检验：证明无头第 37 节（分层布局）会红。"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADLESS = os.path.join(ROOT, 'tests', 'verify_frontend_headless.js')
# V11.103 补：不硬编码 Node 绝对路径（那会把个人用户名写进仓库，check_secrets §1 判红）。
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
GRAPH_MOD = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')


def read(p):
    # V11.104：按通用换行读（统一成 \n）。checkout 后工作区是 CRLF，
    # 而变异 A 的锚点是带 \n 的多行串 —— 保留原行尾会让它静默失配。
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s)


def run():
    return subprocess.run([NODE, HEADLESS], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new):
    s = read(GRAPH_MOD)
    if old not in s:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    write(GRAPH_MOD, s.replace(old, new, 1))
    r = run()
    write(GRAPH_MOD, s)  # 还原
    hit = ('=== 37)' in r.stdout and 'FAIL' in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d' % ('HIT ' if ok else 'MISS', name, r.returncode))
    return ok


def main():
    print('=== 假绿检验：无头第 37 节（分层布局）会不会红 ===')
    results = []

    # A. 时间轴反了（老在右、新在左）
    results.append(mutate(
        'A 时间轴反向',
        'var colLeft = {};\n            var xCursor = totalW;\n            for (var d = 0; d <= maxDepth; d++) {\n                colLeft[d] = xCursor - colW[d];',
        'var colLeft = {};\n            var xCursor = totalW;\n            for (var d = maxDepth; d >= 0; d--) {\n                colLeft[d] = xCursor - colW[d];'))

    # B. 同 depth 节点 X 错开（不再同一列）
    results.append(mutate(
        'B 同 depth 错开 X',
        'positions.push({ id: col[j].id, x: colLeft[d], y: y0 + j * (nodeH + rowGap) });',
        'positions.push({ id: col[j].id, x: colLeft[d] + j * 7, y: y0 + j * (nodeH + rowGap) });'))

    # C. 同列垂直重叠（行距压到 4px）
    results.append(mutate(
        'C 同列垂直重叠',
        'y: y0 + j * (nodeH + rowGap)',
        'y: y0 + j * 4'))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
