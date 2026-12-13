#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""composable 行为级守卫（V11.136）。

`check_composables.py` 只钉返回键与加载顺序；这里真的调用 10 个工厂，
验证历史去重/上限、AI 消息截断、提示追加、筛选初值、各面板空态等**行为**。

Node 不可用时返回 2（SKIP），不伪装成通过。
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HARNESS = os.path.join(ROOT, 'tests', '_composables_behavior.js')


def main():
    print('=== Composables 行为级守卫 ===')
    if not os.path.exists(HARNESS):
        print('  FAIL 缺少 tests/_composables_behavior.js')
        return 1
    node = shutil.which('node')
    if not node:
        print('  [SKIP] 本机找不到 node，无法执行 composable 行为测试')
        return 2
    r = subprocess.run([node, HARNESS], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=120)
    if r.stdout:
        print(r.stdout.rstrip())
    if r.stderr:
        print(r.stderr.rstrip())
    if r.returncode != 0:
        print('\n结论：FAIL（行为断言未通过，见上）')
        return 1
    print('\n结论：通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
