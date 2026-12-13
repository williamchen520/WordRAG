#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_composables_behavior.py —— 证明行为级守卫真的会红。

A 搜索历史上限 50 → 60
B AI 消息上限 200 → 300
C 音效默认 true → false

还原走 `_falsify_io`（原始字节 + 兜底）。
"""
import os
import subprocess
import sys

from _falsify_io import PY, AnchorMissing, mutated, verify_restored

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_composables_behavior.py')
SEARCH = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-search-session.js')
AI = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-ai-session.js')
UI = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-local-ui-session.js')


def mutate(name, path, old, new):
    try:
        with mutated(path, old, new):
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
    print('=== 假绿检验：composables 行为级守卫 ===')
    results = [
        mutate('A 搜索历史上限 50→60', SEARCH,
               'if (searchHistory.value.length > 50) searchHistory.value.pop();',
               'if (searchHistory.value.length > 60) searchHistory.value.pop();'),
        mutate('B AI 消息上限 200→300', AI,
               'if (v && v.length > 200) aiMessages.value = v.slice(-200);',
               'if (v && v.length > 300) aiMessages.value = v.slice(-300);'),
        mutate('C 音效默认 true→false', UI,
               'var soundEnabled = Vue.ref(true);',
               'var soundEnabled = Vue.ref(false);'),
    ]
    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 1
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
