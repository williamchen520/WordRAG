#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_app_ownership.py —— 证明 app.js setup 归属守卫真的会红。

A setup 里塞回一个 ref
B 塞一个未归类的方法

还原走 `_falsify_io`（原始字节 + 兜底）。
"""
import os
import subprocess
import sys

from _falsify_io import PY, AnchorMissing, mutated, verify_restored

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_app_ownership.py')
APP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
ANCHOR = '        var getMergedField = function(fieldName) {'


def mutate(name, new):
    try:
        with mutated(APP, ANCHOR, new + '\n' + ANCHOR):
            r = subprocess.run([PY, GUARD], capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=120)
    except AnchorMissing:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    except subprocess.TimeoutExpired:
        print('  MISS %s  rc=TIMEOUT' % name)
        return False
    hit = r.returncode != 0
    print('  %s %s  rc=%d' % ('HIT ' if hit else 'MISS', name, r.returncode))
    return hit


def main():
    print('=== 假绿检验：app.js setup 归属守卫 ===')
    results = [
        mutate('A setup 里塞回 ref', '        var __probe = ref(\'\');'),
        mutate('B setup 里塞未归类方法', '        var __unmapped = function() {};'),
    ]
    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 1
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
