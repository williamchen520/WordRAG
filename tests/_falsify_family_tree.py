#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_family_tree.py —— 假绿检验：词族树布局守卫 check_family_tree.js 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或者断言写成了恒真）。

变异：
  A  中心词坐标被改成 (1,1)                     → §1「中心词在 (0,0)」红
  B  单位又混了（像素弧长直接当弧度累加）        → §1「成员都在 memberRing 之外」/ §2 扇区断言红
  C  词根半径错（不落在 minRing 圆上）          → §2「词根都在 minRing」红
  D  查不到 zipf 的成员给了 0 半径              → §3「不当 0」红
  E  空词根时硬造一个成员节点                   → §4「只画中心词」红
  F  排序键去掉（确定性破坏）                   → §5「逐字节一致」红

用法：python tests/_falsify_family_tree.py
"""
import os
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
SRC = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'family-tree.js')
GUARD = os.path.join(ROOT, 'tests', 'check_family_tree.js')


def read(p):
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def run(guard):
    return subprocess.run([NODE, guard], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new):
    try:
        with mutated(SRC, old, new):
            r = run(GUARD)
    except AnchorMissing:
        # 锚点过时 ≠ 守卫没红。静默 skip 会让「靶子早就失效」看起来像「全绿」。
        print('  [skip] 锚点没命中（靶子需要重新定位）：%s' % name)
        return False
    hit = ('FAIL' in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d' % ('HIT ' if ok else 'MISS', name, r.returncode))
    return ok


def main():
    print('=== 假绿检验：check_family_tree.js 会不会红 ===')
    results = []

    # A. 中心词坐标被改成 (1,1) —— §1「中心词在 (0,0)」必须红
    results.append(mutate(
        'A 中心词离开原点',
        "nodes.push({ id: 'center', label: center, kind: 'center',\n                 x: 0, y: 0, radius: D.centerRadius, band: null });",
        "nodes.push({ id: 'center', label: center, kind: 'center',\n                 x: 1, y: 1, radius: D.centerRadius, band: null });"))

    # B. 单位混加：像素弧长直接当弧度（改回旧 bug）—— §1「成员都在 memberRing 之外」必须红
    results.append(mutate(
        'B 单位混加（像素当弧度）',
        '            var arc = arcPx / ring;                 // 换成角度（rad）',
        '            var arc = arcPx;                        // BUG：像素直接当弧度'))

    # C. 词根半径错（把 y 也换成 centerRadius，让距离真偏离 minRing）—— §2「词根都在 minRing 圆上」必须红
    results.append(mutate(
        'C 词根半径错',
        "            var y = D.minRing * Math.sin(a);",
        "            var y = D.centerRadius * Math.sin(a);"))

    # D. 查不到 zipf 给 0 半径 —— §3「不当 0」必须红
    results.append(mutate(
        'D 无词频给 0 半径',
        "var radius = D.memberBase + (score >= 0 ? score * D.memberStep : 0);",
        "var radius = (score >= 0 ? D.memberBase + score * D.memberStep : 0);"))

    # E. 空词根时硬造一个成员节点 —— §4「只画中心词」必须红
    results.append(mutate(
        'E 空词根硬造成员',
        "    if (!roots.length || !members.length) {\n        // 没有词根或没有成员：只画中心词，不硬造结构\n        return { nodes: nodes, edges: edges, viewport: { width: D.centerRadius * 4, height: D.centerRadius * 4 } };\n    }",
        "    if (!roots.length || !members.length) {\n        nodes.push({ id: 'member:ghost', label: 'ghost', kind: 'member', x: 200, y: 0, radius: 20, band: 0 });\n    }"))

    # F. 破坏确定性：给中心词 label 追加跨调用递增后缀（第二次调用输出必然不同）
    #    用 window 上的计数器（vm 沙箱里 window 是持久对象），不抛 ReferenceError。
    results.append(mutate(
        'F 确定性破坏',
        "    nodes.push({ id: 'center', label: center, kind: 'center',\n                 x: 0, y: 0, radius: D.centerRadius, band: null });",
        "    var _n = (typeof window !== 'undefined' && (window.__ftN = (window.__ftN || 0) + 1)) || 0;\n    nodes.push({ id: 'center', label: center + _n, kind: 'center',\n                 x: 0, y: 0, radius: D.centerRadius, band: null });"))

    hits = sum(1 for r in results if r)
    total = len(results)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (total, hits, total - hits))
    if not verify_restored():
        return 2            # 没还原比没命中更严重：生产文件被留在改坏状态

    return 0 if hits == total else 1


if __name__ == '__main__':
    sys.exit(main())
