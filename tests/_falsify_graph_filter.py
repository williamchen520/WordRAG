#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_filter.py —— 假绿检验：证明 check_graph_filter.py 会红。"""
import os
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_graph_filter.py')
PY = sys.executable
GRAPH = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
CONSTANTS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')


def read(p):
    # 按通用换行读（统一成 \n）：checkout 后工作区是 CRLF，带 \n 的多行锚点会静默失配。
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def run():
    return subprocess.run([PY, GUARD], capture_output=True, text=True, encoding='utf-8')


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
    print('=== 假绿检验：check_graph_filter.py 会不会红 ===')
    results = []

    # A. 全选改回硬编码
    results.append(mutate(
        'A 全选改回硬编码',
        GRAPH,
        'var all = (ctx.graphRelationTypes && ctx.graphRelationTypes.value) || [];',
        "var all = ['derivation', 'root', 'prefix', 'suffix', 'morpheme', 'affix'];"))

    # B. 模板改回 relationTypeOptions
    results.append(mutate(
        'B 模板回到旧清单',
        INDEX,
        'v-for="g in relationGroupOptions"',
        'v-for="g in relationTypeOptions"'))

    # C. 不再从 cy.edges() 现算
    results.append(mutate(
        'C 不写回 graphRelationTypes',
        GRAPH,
        'if (ctx.graphRelationTypes) ctx.graphRelationTypes.value = Object.keys(tset);',
        'if (false) ctx.graphRelationTypes.value = Object.keys(tset);'))

    # D. 分组表漏一个真实类型（库里最多的那类之一）
    results.append(mutate(
        'D 删掉 meronym 分组',
        CONSTANTS,
        "meronym: 'semantic',",
        ""))

    # E. 勾选语义退回「空 = 全显示」（取消勾选会变成只剩这一项）
    results.append(mutate(
        'E 语义退回空=全显示',
        GRAPH,
        'if (!filterActive || !filterActive.value) return true;',
        'if (selectedRelationTypes.value.length === 0) return true;'))

    # F. 不再物化「全显示」（第一次取消勾选会把其余全藏掉）
    results.append(mutate(
        'F 去掉物化调用',
        GRAPH,
        'var toggleRelationFilter = function(type) {\n            materializeFilter();',
        'var toggleRelationFilter = function(type) {'))

    # G. 节点退回「有可见边就留着」（未勾选的节点会赖在图上）
    results.append(mutate(
        'G 节点退回有边就留',
        GRAPH,
        "if (selectedTypes.indexOf(nodeType) === -1) {\n                    node.addClass('hidden');",
        "if (selectedTypes.indexOf(nodeType) === -1 && node.connectedEdges().filter(function(e) { return !e.hasClass('hidden'); }).length === 0) {\n                    node.addClass('hidden');"))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 2            # 没还原比没命中更严重：生产文件被留在改坏状态

    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
