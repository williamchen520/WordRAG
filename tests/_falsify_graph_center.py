#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_center.py —— 假绿检验：证明 check_graph_center.js 会红。"""
import os
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_graph_center.js')
# V11.103 补：不硬编码 Node 绝对路径（那会把个人用户名写进仓库，check_secrets §1 判红）。
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
GRAPH_MOD = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')
APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
CONSTANTS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')


def read(p):
    with open(p, 'r', encoding='utf-8', newline='') as fh:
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
    print('=== 假绿检验：check_graph_center.js 会不会红 ===')
    results = []

    # A. 全图加载处不再把 is_center 落成 center（回到 bug 状态）
    results.append(mutate(
        'A 摘掉 is_center 特判',
        GRAPH_MOD,
        "var nType = (n && n.is_center) ? 'center' : extractRelationType(n);",
        "var nType = extractRelationType(n);"))

    # B. 中文名表没有 center（表在 constants.js 的 RELATION_TYPE_NAMES，V11.113 起）
    results.append(mutate(
        'B 中文名表删 center',
        CONSTANTS,
        "center: '中心词',",
        ""))

    # C. 分组表把 center 归进 related（中心词不再是独立组）
    results.append(mutate(
        'C center 归进 related',
        CONSTANTS,
        "center: 'center',",
        "center: 'related',"))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 2            # 没还原比没命中更严重：生产文件被留在改坏状态

    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
