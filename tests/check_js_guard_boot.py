#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tests/check_js_guard_boot.py —— JS 守卫能不能**跑起来**（守守卫的守卫）。

为什么需要（V11.130）
--------------------
V11.128 在 `utils.js` 的模块加载期加了一行 `var todayRef = Vue.ref(getTodayStr())`。
`utils.js` 外层是立即执行的 IIFE，于是这行在**加载时**就跑。7 个 JS 守卫用 vm 沙盒
加载它，沙盒里只有 `{ window, console }`：

    check_graph_center / _legend / _tip / _variants
    check_radial_categories / _demo / _graph

→ 全部 `ReferenceError: Vue is not defined`，在第一个断言之前就退出。

为什么整整一版没人发现：
  ① `verify_frontend_headless.js` 自带 Vue 桩，它一直绿；
  ② 巡检只跑 `check_*.py`，**从没跑过 `check_*.js`**；
  ③ 崩掉的守卫输出是 "0 PASS"，看起来像"判据写得少"，不像"没跑起来"；
  ④ 挂在它们上面的 5 个靶子报 0/5、0/4 MISS，看起来像判据失效。
  四条同时成立，坏的东西看起来完全正常。

判据
----
  §1 每个 `tests/check_*.js` 都能跑完：**不崩**（无 uncaught Error）且 rc=0。
  §2 每个 vm 沙盒都从 `_js_sandbox` 构造 —— 不再允许"每个文件自己写一份沙盒"。
     这条是 ① 的结构性防复发：沙盒内容只有一处，前端模块多用一个全局时只改一处。
  §3 `_js_sandbox` 必须真的给 `Vue`（反向自证：把 Vue 拿掉，§2 的判据不能还是绿）。

用法：python tests/check_js_guard_boot.py
退出码 0 = 全通过；1 = 有守卫跑不起来。
"""
import io
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
NODE = os.environ.get('NODE_BIN') or 'node'

PASS = []
FAIL = []


def check(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print(('  ok   ' if cond else '  FAIL ') + msg)


# ---------- 纯函数：判定一个守卫的运行结果 ----------

# Node 的未捕获异常会把错误名打在行首（栈帧是缩进的 `    at ...`）。
# 守卫自己的失败信息一律带 `  FAIL ` / `!! ` 前缀，不会以错误名开头。
CRASH_RE = re.compile(
    r'^(?:ReferenceError|TypeError|SyntaxError|RangeError|EvalError|URIError|'
    r'AssertionError|Error)\b.*', re.M)
CRASH_EXTRA = ('Cannot find module', 'ERR_MODULE_NOT_FOUND', 'Unexpected token')


def classify(rc, out):
    """返回 ('crash'|'fail'|'ok', 说明)。纯函数，自证直接喂合成输出。"""
    for token in CRASH_EXTRA:
        if token in out:
            return 'crash', token
    m = CRASH_RE.search(out)
    if m:
        return 'crash', m.group(0)[:80]
    if rc != 0:
        return 'fail', 'rc=%s（有断言失败）' % rc
    return 'ok', ''


# ---------- 自证：合成输出必须判对 ----------

def selftest():
    print('=== 0) 自证：合成输出必须判对 ===')
    check(classify(0, 'PASS  36 项全部通过，0 项失败')[0] == 'ok',
          '正常收尾（rc=0）→ ok')
    check(classify(1, 'ReferenceError: Vue is not defined\n    at utils.js:94')[0] == 'crash',
          'ReferenceError 崩在加载期 → crash（不是 fail）')
    check(classify(1, 'node:internal/modules/cjs/loader\nError: Cannot find module \'./_vue_stub\'')[0] == 'crash',
          'Cannot find module → crash')
    check(classify(1, '  FAIL 词源链色应为主链绿\n\nPASS 35 项，1 项失败')[0] == 'fail',
          '有断言失败但跑完了 → fail（与 crash 分开）')


# ---------- §1 逐个跑 ----------

def run_guards():
    print('\n=== 1) 每个 check_*.js 都要跑得起来 ===')
    guards = sorted(f for f in os.listdir(TESTS)
                    if f.startswith('check_') and f.endswith('.js'))
    bad = []
    for f in guards:
        try:
            p = subprocess.run([NODE, os.path.join(TESTS, f)], capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=300)
        except subprocess.TimeoutExpired:
            bad.append((f, 'crash', 'timeout>300s'))
            print('  FAIL %-32s timeout>300s' % f)
            continue
        out = (p.stdout or '') + (p.stderr or '')
        verdict, why = classify(p.returncode, out)
        npass = len(re.findall(r'^\s*ok\s', out, re.M))
        if verdict != 'ok':
            bad.append((f, verdict, why))
            print('  FAIL %-32s %s：%s' % (f, verdict, why))
    check(not bad, 'JS 守卫 %d 个全部跑完且通过（崩 0 个）' % len(guards))
    return guards, bad


# ---------- §2 沙盒唯一入口 ----------

SANDBOX_RE = re.compile(r"vm\.createContext\s*\(")


def audit_sandbox(text):
    """返回问题列表：用了 vm.createContext 却没从 _js_sandbox 建沙盒。"""
    if not SANDBOX_RE.search(text):
        return []
    if "require('./_js_sandbox')" in text:
        return []
    return ['用了 vm.createContext 但沙盒不是从 _js_sandbox 构造的']


def audit_sandbox_dir():
    print('\n=== 2) vm 沙盒只许从 _js_sandbox 构造 ===')
    files = sorted(f for f in os.listdir(TESTS) if f.endswith('.js'))
    bad = []
    for f in files:
        with io.open(os.path.join(TESTS, f), encoding='utf-8', newline='') as fh:
            text = fh.read()
        for why in audit_sandbox(text):
            bad.append((f, why))
    check(not bad, 'tests/*.js 里 %d 处 vm 沙盒全部走统一构造器' % sum(
        1 for f in files
        if SANDBOX_RE.search(io.open(os.path.join(TESTS, f), encoding='utf-8').read())))
    for f, why in bad:
        print('       %-32s %s' % (f, why))


# ---------- §3 构造器真的给了 Vue ----------

def check_builder_provides_vue():
    print('\n=== 3) 构造器必须真的给 Vue（不是"看起来给了"） ===')
    p = subprocess.run(
        [NODE, '-e',
         "const s=require('./tests/_js_sandbox')();"
         "console.log(JSON.stringify({vue: typeof s.Vue, ref: typeof (s.Vue||{}).ref,"
         "win: typeof s.window, con: typeof s.console}));"],
        cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '').strip()
    check(p.returncode == 0, '沙盒构造器能被 require 并调用（rc=0）')
    for field, want, label in (('vue', '"object"', 'Vue 对象'),
                               ('ref', '"function"', 'Vue.ref 函数'),
                               ('win', '"object"', 'window'),
                               ('con', '"object"', 'console')):
        check('"%s":%s' % (field, want) in out, '构造出的沙盒里 %s 可用' % label)


def main():
    print('=== JS 守卫可运行性（守守卫的守卫） ===')
    if not shutil.which(NODE):
        print('[SKIP] 找不到 node（%s）—— 本机没跑 JS 守卫，不是通过也不是失败' % NODE)
        return 2
    selftest()
    guards, bad = run_guards()
    audit_sandbox_dir()
    check_builder_provides_vue()
    print('\n%s' % ('=' * 70))
    if FAIL:
        print('PASS %d 项，FAIL %d 项' % (len(PASS), len(FAIL)))
        for m in FAIL:
            print('  ✗ %s' % m)
        return 1
    print('PASS %d 项，0 项失败（JS 守卫 %d 个）' % (len(PASS), len(guards)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
