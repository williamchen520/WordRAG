#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_variants.py —— 假绿检验：证明 check_graph_variants.js 会红。"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_graph_variants.js')
# V11.103 补：不硬编码 Node 绝对路径（那会把个人用户名写进仓库，check_secrets §1 判红）。
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
UTILS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'utils.js')
GRAPH_MOD = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')


def read(p):
    with open(p, 'r', encoding='utf-8', newline='') as fh:
        return fh.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s)


def run():
    return subprocess.run([NODE, GUARD], capture_output=True, text=True, encoding='utf-8')


def mutate(name, path, old, new):
    s = read(path)
    if old not in s:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    write(path, s.replace(old, new, 1))
    r = run()
    write(path, s)  # 还原
    hit = ('FAIL' in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d' % ('HIT ' if ok else 'MISS', name, r.returncode))
    return ok


def main():
    print('=== 假绿检验：check_graph_variants.js 会不会红 ===')
    results = []

    # A. 希腊转写表缺 λ（λόγος 转不成 logos）
    results.append(mutate(
        'A 转写表删 λ→l',
        UTILS,
        "'κ': 'k', 'λ': 'l', 'μ': 'm'",
        "'κ': 'k', 'μ': 'm'"))

    # B. 不再去组合附标（βίος / βῐ́ος 合不了）
    results.append(mutate(
        'B 不剥组合附标',
        UTILS,
        "s = s.replace(/\\p{M}/gu, '');",
        "s = s;"))

    # C. addGraphEdge 的源端不再走 resolveVariant
    results.append(mutate(
        'C 边源端不解析变体',
        GRAPH_MOD,
        'var s = resolveVariant(source);',
        'var s = source;'))

    # D. 去掉自环保护（合并后画出自环）
    results.append(mutate(
        'D 去掉自环保护',
        GRAPH_MOD,
        'if (s === t) return;                       // 合并后成了自环 → 不画（否则一根从节点指向自己的线）',
        'if (false) return;'))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
