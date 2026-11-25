#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_graph_tip.py —— 假绿检验：证明 check_graph_tip.js 会红。"""
import os
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_graph_tip.js')
# V11.103 补：不硬编码 Node 绝对路径（那会把个人用户名写进仓库，check_secrets §1 判红）。
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
UTILS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'utils.js')


def read(p):
    with open(p, 'r', encoding='utf-8', newline='') as fh:
        return fh.read()


def run():
    return subprocess.run([NODE, GUARD], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new):
    try:
        with mutated(UTILS, old, new):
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
    print('=== 假绿检验：check_graph_tip.js 会不会红 ===')
    results = []

    # A. escapeHtml 变成恒等（XSS 洞）
    results.append(mutate(
        'A escapeHtml 不转义',
        "return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', \"'\": '&#39;' }[c];",
        "return c;"))

    # B. 卡片不再画色点
    results.append(mutate(
        'B 摘掉色点',
        "<span class=\"cy-tip-dot\" style=\"background:' + color + '\"></span>",
        "<span></span>"))

    # C. 卡片不再写层级
    results.append(mutate(
        'C 摘掉层级',
        "'<div class=\"cy-tip-row cy-tip-meta\">第 ' + escapeHtml(depth) + ' 层 · 单击看释义</div>'",
        "'<div class=\"cy-tip-row cy-tip-meta\">单击看释义</div>'"))

    # D. 不再列写法
    results.append(mutate(
        'D 不列变体',
        'if (variants.length > 1) {',
        'if (false) {'))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 2            # 没还原比没命中更严重：生产文件被留在改坏状态

    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
