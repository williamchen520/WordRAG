#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_layers.py —— 假绿检验：证明无头第 37 节（分层布局）会红。"""
import os
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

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


def run():
    return subprocess.run([NODE, HEADLESS], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new):
    try:
        with mutated(GRAPH_MOD, old, new):
            r = run()
    except AnchorMissing:
        # 锚点过时 ≠ 守卫没红。静默 skip 会让「靶子早就失效」看起来像「全绿」。
        print('  [skip] 锚点没命中（靶子需要重新定位）：%s' % name)
        return False
    hit = ('=== 37)' in r.stdout and 'FAIL' in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d' % ('HIT ' if ok else 'MISS', name, r.returncode))
    return ok


def main():
    print('=== 假绿检验：无头第 37 节（分层布局）会不会红 ===')
    results = []

    # A. 不按长宽比选行数（总选最少的行 → 摊成一条超宽横条）
    results.append(mutate(
        'A 不按长宽比',
        'var score = Math.abs(Math.log((wCand / hCand) / targetAspect));',
        'var score = rowsCand;'))

    # B. 列内垂直间距压到 4px（节点压在一起）
    results.append(mutate(
        'B 列内重叠',
        'y: y0 + ni * hUnit',
        'y: y0 + ni * 4'))

    # C. 层带顺序反了（新在左、老在右）
    results.append(mutate(
        'C 层带反序',
        'for (var li2 = 0; li2 < layers.length; li2++) {',
        'for (var li2 = layers.length - 1; li2 >= 0; li2--) {'))

    # D. 掺随机（不可复算）
    results.append(mutate(
        'D 掺随机',
        'x: x,',
        'x: x + Math.random(),'))

    # E. 目标长宽比退回硬编码 1.7（配置项配了没人读 —— §37.4 必须抓到这个）
    results.append(mutate(
        'E 长宽比写死',
        '? spec.targetAspect : (GRAPH_CONFIG.layerTargetAspect || 1.7);',
        '? spec.targetAspect : 1.7;'))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 2            # 没还原比没命中更严重：生产文件被留在改坏状态

    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
