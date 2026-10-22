#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_filter.py —— 假绿检验：证明 check_graph_filter.py 会红。"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_graph_filter.py')
PY = sys.executable
GRAPH = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
CONSTANTS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')


def read(p):
    with open(p, 'r', encoding='utf-8', newline='') as fh:
        return fh.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s)


def run():
    return subprocess.run([PY, GUARD], capture_output=True, text=True, encoding='utf-8')


def mutate(name, path, old, new):
    s = read(path)
    if old not in s:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    write(path, s.replace(old, new, 1))
    r = run()
    write(path, s)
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

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
