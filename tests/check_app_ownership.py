#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""app.js setup 归属守卫（V11.136）。

`measure_app_ownership.py` 负责量；本守卫负责把它接进全量回归：
  · setup 段出现 `ref(...)` / `reactive(...)` → 红；
  · 出现未归类的方法 → 红（防止新编排悄悄长回来）。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEASURE = os.path.join(ROOT, 'tests', 'measure_app_ownership.py')


def main():
    print('=== app.js setup 归属守卫 ===')
    if not os.path.exists(MEASURE):
        print('  FAIL 缺少 tests/measure_app_ownership.py')
        return 1
    r = subprocess.run([sys.executable, MEASURE], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=120)
    if r.stdout:
        print(r.stdout.rstrip())
    if r.stderr:
        print(r.stderr.rstrip())
    if r.returncode != 0:
        print('\n结论：FAIL（setup 又出现领域状态 / 未归类方法）')
        return 1
    print('\n结论：通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
