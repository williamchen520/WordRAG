# -*- coding: utf-8 -*-
"""_falsify_js_guard_boot.py —— 假绿检验：证明 check_js_guard_boot.py 会红。

被检验的是「JS 守卫能不能跑起来」这件事本身，所以变异体要打两种不同的坏法：

  A **崩**：把某个守卫的沙盒换回手写的 `{ window, console }`。
    utils.js 加载期就用 `Vue.ref` → ReferenceError。§1 必须判红，
    且必须报成 crash（不是普通 fail）—— 这个区分是本守卫存在的理由：
    "守卫崩了"和"断言失败了"在旧巡检里长得一样。
  B **绕过**：换回手写沙盒，但那个模块用不到 Vue（family_tree 只做算术）。
    此时**不崩、照常通过**，只有 §2「沙盒必须从 _js_sandbox 构造」能抓住它。
    没有 B，A 的全红可能只是"崩了所以红"，§2 是否有效没被证明。
  C 反向：原件不动，必须仍然绿。

用法：python tests/_falsify_js_guard_boot.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
GUARD = os.path.join(TESTS, 'check_js_guard_boot.py')
PY = sys.executable

LEGEND = os.path.join(TESTS, 'check_graph_legend.js')     # 加载 utils.js（要用 Vue）
FAMILY = os.path.join(TESTS, 'check_family_tree.js')      # 纯算术（不用 Vue）


def run():
    return subprocess.run([PY, GUARD], capture_output=True, text=True, encoding='utf-8',
                          errors='replace')


def case(letter, name, path, old, new, marker):
    try:
        with mutated(path, old, new):
            r = run()
    except AnchorMissing:
        print('  [skip] %s 锚点没命中（靶子要重新定位）' % name)
        return False
    out = (r.stdout or '') + (r.stderr or '')
    hit = (marker in out)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[%s]=%s' % ('HIT ' if ok else 'MISS', letter + ' ' + name,
                                          r.returncode, marker, hit))
    return ok


def main():
    print('=== 假绿检验：check_js_guard_boot.py 会不会红 ===')
    results = []

    # A：沙盒退回手写 → utils.js 加载期 ReferenceError → §1 必须报 crash
    results.append(case(
        'A', '沙盒退回手写（加载期崩）', LEGEND,
        "const sandbox = require('./_js_sandbox')();",
        "const sandbox = { window: {}, console: console };", 'crash'))

    # B：沙盒退回手写，但模块不用 Vue → 不崩、照常绿 → 只有 §2 抓得住
    results.append(case(
        'B', '沙盒退回手写（不崩，靠 §2 抓）', FAMILY,
        "const sandbox = require('./_js_sandbox')({ Math: Math });",
        "const sandbox = { window: {}, console: console, Math: Math };",
        'vm 沙盒全部走统一构造器'))

    # C：反向
    r = run()
    ok_c = (r.returncode == 0)
    print('  %s C 原件不动必须仍绿  rc=%d' % ('HIT ' if ok_c else 'MISS', r.returncode))
    results.append(ok_c)

    hits = sum(1 for x in results if x)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 2                    # 没还原比没命中更严重：生产文件被留在改坏状态
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
