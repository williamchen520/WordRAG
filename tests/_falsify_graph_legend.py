#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_legend.py —— 假绿检验：证明 check_graph_legend.js 会红。"""
import os
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_graph_legend.js')
# V11.103 补：不硬编码 Node 绝对路径（那会把个人用户名写进仓库，check_secrets §1 判红）。
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
CONSTANTS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')
HTML = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
GRAPH_MOD = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')
APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
REL_MOD = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'relation-module.js')


def read(p):
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def run():
    return subprocess.run([NODE, GUARD], capture_output=True, text=True, encoding='utf-8')


def mutate(name, path, old, new):
    try:
        with mutated(path, old, new):
            r = run()
    except AnchorMissing:
        # 锚点过时 ≠ 守卫没红。静默 skip 会让「靶子早就失效」看起来像「全绿」。
        print('  [skip] 锚点没命中（靶子需要重新定位）：%s' % name)
        return False
    hit = ('FAIL' in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d' % ('HIT ' if ok else 'MISS', name, r.returncode))
    return ok


def main():
    print('=== 假绿检验：check_graph_legend.js 会不会红 ===')
    results = []

    # A. 词源链绿被改成别的色（主链不再可辨 / 图例漂移）
    results.append(mutate(
        'A 词源链色改成灰',
        CONSTANTS,
        "etymology:  '#27ae60',  // 词源链（主链）：绿",
        "etymology:  '#888780',  // 词源链（主链）：绿"))

    # B. 删掉一条分组映射（antonym 成孤儿，静默落灰）
    results.append(mutate(
        'B 删掉 antonym 映射',
        CONSTANTS,
        "synonym: 'semantic', antonym: 'semantic',",
        "synonym: 'semantic',"))

    # C. 摘掉常驻图例的标记（渲染后图例消失）
    results.append(mutate(
        'C 摘掉常驻图例',
        HTML,
        'class="graph-legend graph-legend-persistent"',
        'class="graph-legend"'))

    # D. 主链边不再加粗
    results.append(mutate(
        'D 词源链边宽 2.5 → 1.2',
        GRAPH_MOD,
        "=== 'etymology' ? 2.5 : 1.2",
        "=== 'etymology' ? 1.2 : 1.2"))

    # E. 侧栏退回逐类色（与画布不一致）—— V11.121 后 getRelationColor 在 relation-module.js
    results.append(mutate(
        'E 侧栏退回逐类色',
        REL_MOD,
        'var g = NODE_GROUP_COLORS[typeGroup(type)];',
        'var g = NODE_COLORS[type];'))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 2            # 没还原比没命中更严重：生产文件被留在改坏状态

    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
