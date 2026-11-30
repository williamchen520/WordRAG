#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""换词票据守卫（V11.135 / WO-06 的第一版）。

背景：V11.127 宣称「换词竞态统一收口」，但 WO-03/04/05 证明这句话没有守卫
兜底 —— 按钮触发的五个加载器要么没有票，要么 reset 只清状态不作废票。
本守卫不试图解析全部 JS，只钉住这批已确认、可静态识别的调用点：

  · 有网络请求的 load* 必须在 .then 里验票（isStale）；
  · 换词/关闭面板的 reset* 必须调用 _seq.next()；
  · 面板要导出 xxxMatchesWord 门卫。

新增模块如果也走同一模式，请把它加进 TARGETS；不要为了让本守卫变绿而删判据。
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')

PASS = 0
FAIL = 0


def ok(cond, label):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % label)
    else:
        FAIL += 1
        print('  FAIL %s' % label)


def read(name):
    path = os.path.join(JS, name)
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def func_body(src, name):
    """粗取 `var name = function (...) { ... };` 或 `function name(...) { ... }`。"""
    m = re.search(
        r'(?:var\s+%s\s*=\s*function\s*\([^)]*\)\s*\{|function\s+%s\s*\([^)]*\)\s*\{)'
        % (re.escape(name), re.escape(name)), src)
    if not m:
        return ''
    i = m.end() - 1
    depth = 0
    for j in range(i, len(src)):
        if src[j] == '{':
            depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0:
                return src[i:j + 1]
    return ''


def main():
    global PASS, FAIL
    targets = [
        # 文件, load 函数, reset 函数, 门卫名
        ('morphology-module.js', 'loadMorphologyAnalysis', 'resetMorphologyAnalysis', 'morphologyMatchesWord'),
        ('family-module.js', 'loadWordFamily', 'resetWordFamily', 'familyMatchesWord'),
        ('confusables-module.js', 'loadConfusables', 'resetConfusables', None),
        ('path-module.js', 'findPath', 'resetPath', None),
        ('etymology-story-module.js', 'askEtymologyStory', 'resetEtymologyStory', None),
    ]
    for fname, load_name, reset_name, guard_name in targets:
        src = read(fname)
        load = func_body(src, load_name)
        reset = func_body(src, reset_name)
        print('\n== %s ==' % fname)
        ok(bool(load), '%s 函数存在' % load_name)
        ok('_seq.next()' in load, '%s 领票' % load_name)
        ok('_seq.isStale(ticket)' in load, '%s 迟到响应验票' % load_name)
        ok(bool(reset), '%s 函数存在' % reset_name)
        ok('_seq.next()' in reset, '%s 换词/关闭时作废在途票' % reset_name)
        if guard_name:
            ok(('var %s = Vue.computed' % guard_name) in src,
               '导出 %s 门卫' % guard_name)

    print('\n' + '=' * 60)
    print('换词票据守卫：PASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
