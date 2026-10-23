#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_radial_layout.py —— 假绿检验：证明 check_radial_layout.js 会红。"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_radial_layout.js')
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
SRC = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'radial-layout.js')


def read(p):
    # 按通用换行读（统一成 \n）：checkout 后工作区是 CRLF，带 \n 的多行锚点会静默失配。
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(s)


def run():
    return subprocess.run([NODE, GUARD], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new):
    s = read(SRC)
    if old not in s:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    write(SRC, s.replace(old, new, 1))
    r = run()
    write(SRC, s)
    hit = ('FAIL' in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d' % ('HIT ' if ok else 'MISS', name, r.returncode))
    return ok


def main():
    print('=== 假绿检验：check_radial_layout.js 会不会红 ===')
    results = []

    # A. 角度不再受扇区约束（全按 2π 均分 → 节点跑到别人的扇区里）
    results.append(mutate(
        'A 角度不受扇区约束',
        'var angle = sp.start + sector * t;',
        'var angle = Math.PI * 2 * t;'))

    # B. 放不下的静默丢掉（不进 overflow）
    results.append(mutate(
        'B 溢出静默丢弃',
        'out.overflow.push({ id: remaining[oi].id, group: g.key });',
        'void 0;'))

    # C. 半径与环无关（每环都在同一个圈上）
    results.append(mutate(
        'C 半径不看环',
        'var r = radialRingRadius(ring, opt);',
        'var r = opt.baseRadius;'))

    # D. 掺随机扰动（不可复算）
    results.append(mutate(
        'D 掺随机',
        'var angle = sp.start + sector * t;',
        'var angle = sp.start + sector * t + (Math.random() - 0.5) * 1e-3;'))

    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
