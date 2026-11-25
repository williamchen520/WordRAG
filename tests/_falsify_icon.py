#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_icon.py —— 假绿检验：证明 `check_icon.py` 会红。

每个变异对着守卫里**一条具体断言**：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或者断言写成了恒真）。

图标这套守卫有一个**别的守卫没有的坑**：它读的是**磁盘上的产物**，不是源码。
所以变异必须走「改 `make_icon.py` 的常数 → **重跑 make_icon.py 生成产物** → 跑守卫」
这三步；只改常数不重新生成，产物一个字节都没变，守卫当然还是绿的 —— 那不叫 MISS，
那叫变异没生效（这里特意把这一步写进流程，D1 就是靠它才真的红）。

同时要求：**变异后 rc≠0 且输出里真的有 `FAIL §`**。只有 rc≠0 但一个 FAIL 都没有 = MISS
（V11.116 踩过「守卫自己崩了，rc=1 但 0 个 FAIL」）。

变异清单（全部在 `build/windows/make_icon.py`）：
  D1 圆角 46 → 8                → §2.10（几何常数）该红
  D2 方块满版（inset 0）        → §2.5（画布上边该透明）该红
  D3 四瓣放大到 1.30            → §8（16px 蓝色占比掉出区间）该红
  D4 主色换成绿色               → §2.3 / §4.5 该红
  D5 少一帧（去掉 256）         → §1.2 该红
  D6 改常数但**不重跑**生成      → §6.1（产物过期）该红
  D7 SVG 的 scale 写死 0.5       → §4.6 该红（矢量与光栅不同源）

用法：./venv_rag/Scripts/python.exe tests/_falsify_icon.py
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
SRC = os.path.join(ROOT, 'build', 'windows', 'make_icon.py')
GEN = os.path.join(ROOT, 'build', 'windows', 'make_icon.py')
GUARD = os.path.join(ROOT, 'tests', 'check_icon.py')


def read(p):
    # newline='' 原样保留 CRLF：通用换行读会把 \r\n 归一成 \n，写回去整个文件就换了行尾
    # —— 内容一样、diff 却像重写（V11.130）。
    with open(p, 'r', encoding='utf-8', newline='') as fh:
        return fh.read()


def write(p, s):
    # 同理：写端也不能指定 newline='\n'，那是「每跑一次就把文件变 LF 一次」。
    with open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s)


def run_guard():
    return subprocess.run([PY, GUARD], capture_output=True, text=True, encoding='utf-8')


def regenerate():
    return subprocess.run([PY, GEN], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new, regen=True):
    s = read(SRC)
    if old not in s:
        print('  [skip] %-26s 锚点没命中' % name)
        return None
    try:
        write(SRC, s.replace(old, new, 1))
        if regen:
            g = regenerate()
            if g.returncode != 0:
                print('  [skip] %-26s 生成失败（变异让 make_icon.py 崩了）' % name)
                return None
        r = run_guard()
        out = (r.stdout or '') + (r.stderr or '')
    finally:
        write(SRC, s)                 # 无论如何先还原源码
        regenerate()                  # 再把产物恢复成正式几何
    fails = out.count('FAIL §')
    hit = r.returncode != 0 and fails > 0
    print('  %-6s %-26s rc=%d  FAIL 行 %2d' % ('HIT' if hit else 'MISS', name,
                                               r.returncode, fails))
    return hit


def main():
    base = run_guard()
    print('基线：rc=%d，PASS/FAIL → %s' % (base.returncode,
                                          (base.stdout or '').strip().splitlines()[-1]))
    if base.returncode != 0:
        print('基线就不绿，先修守卫再谈假绿')
        return 1

    print('\n变异：')
    results = [
        mutate('D1 圆角 46 → 8', 'RADIUS = 46', 'RADIUS = 8'),
        mutate('D2 方块满版 inset 0', 'INSET = 18', 'INSET = 0'),
        mutate('D3 四瓣放大 1.30', 'GLYPH = 0.92', 'GLYPH = 1.30'),
        mutate('D4 主色换绿色', 'BLUE = (78, 155, 240)', 'BLUE = (60, 180, 100)'),
        mutate('D5 少一帧（去掉 256）', 'SIZES = (16, 24, 32, 48, 64, 128, 256)',
               'SIZES = (16, 24, 32, 48, 64, 128)'),
        mutate('D6 改常数不重跑', 'RADIUS = 46', 'RADIUS = 44', regen=False),
        mutate('D7 SVG scale 写死 0.5', 's = 172.0 * GLYPH / 2.0 / HALF', 's = 0.5'),
    ]
    hits = sum(1 for r in results if r)
    total = sum(1 for r in results if r is not None)
    print('\n%d/%d 命中' % (hits, total))

    after = run_guard()
    print('还原后：rc=%d' % after.returncode)
    return 0 if hits == total and after.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
