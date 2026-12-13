#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""app.js setup 归属测量（V11.136）。

目的不是“拆得更多”，而是量清楚 composable 化之后 app.js 还剩什么：
  · 还有没有 ref / reactive 领域状态（应为 0）；
  · 剩余 computed 各自属于哪个领域；
  · 剩余方法（编排）各自属于哪个领域；
  · ctx / return 的键规模。

退出码：0 = 测量完成且“无领域状态回流”；1 = 发现 setup 里又出现 ref/reactive。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')

# 方法 -> 领域归属（人工复核；新增方法必须归类，否则显示“未归类”）
METHOD_DOMAIN = {
    'getMergedField': 'detail-adapter',
    'handleSearch': 'search-orchestration',
    'quickSearch': 'search-orchestration',
    'speakWord': 'local-ui-audio',
    'copyWord': 'local-ui-clipboard',
    'toggleVocabBook': 'vocab',
    'dismissLegacyFavNotice': 'local-ui',
    'readFileAsText': 'sync-import',
    'handleImportFile': 'sync-import',
    'onImportFileChange': 'sync-import',
    'onImportDrop': 'sync-import',
    'clearImportFile': 'sync-import',
    'confirmImport': 'sync-import',
    'translateWord': 'quick-translate',
}


def main():
    src = open(APP, encoding='utf-8').read()
    setup_start = src.find('setup: function()')
    ctx_start = src.find('var ctx = {')
    if setup_start < 0 or ctx_start < 0:
        print('FAIL 找不到 setup 或 ctx')
        return 1
    setup = src[setup_start:]

    refs = re.findall(r'var\s+(\w+)\s*=\s*ref\(', setup)
    reacts = re.findall(r'var\s+(\w+)\s*=\s*reactive\(', setup)
    computed = re.findall(r'var\s+(\w+)\s*=\s*computed\(', setup)
    methods = re.findall(r'var\s+(\w+)\s*=\s*function', setup)
    methods += re.findall(r'^\s{12}(\w+)\s*:\s*function\s*\(', setup, re.M)

    print('=== app.js setup 归属测量 ===')
    print('\n§1 领域状态（应为 0）')
    print('  ref:      %d %s' % (len(refs), refs or ''))
    print('  reactive: %d %s' % (len(reacts), reacts or ''))

    print('\n§2 computed（%d 个）' % len(computed))
    for name in computed:
        print('  - %s' % name)

    print('\n§3 方法 / 编排（%d 个）' % len(methods))
    unknown = []
    domains = {}
    for name in methods:
        d = METHOD_DOMAIN.get(name)
        if not d:
            unknown.append(name)
            d = '未归类'
        domains[d] = domains.get(d, 0) + 1
        print('  - %-24s %s' % (name, d))
    print('\n  领域汇总：')
    for d, n in sorted(domains.items(), key=lambda kv: (-kv[1], kv[0])):
        print('    %-22s %d' % (d, n))

    ctx_block = src[ctx_start:]
    ctx_end = ctx_block.find('\n        };')
    ctx_block = ctx_block[:ctx_end] if ctx_end > 0 else ctx_block
    ctx_keys = len(re.findall(r'^\s+\w+:', ctx_block, re.M))
    ret_start = src.find('return {', ctx_start)
    ret_block = src[ret_start:] if ret_start > 0 else ''
    ret_end = ret_block.find('\n        };')
    ret_block = ret_block[:ret_end] if ret_end > 0 else ret_block
    ret_keys = len(re.findall(r'^\s+\w+:', ret_block, re.M))

    print('\n§4 装配面')
    print('  ctx 键：%d' % ctx_keys)
    print('  return 键：%d' % ret_keys)
    print('  app.js 行数：%d' % (src.count('\n') + 1))

    ok = not refs and not reacts and not unknown
    print('\n结论：%s' % ('通过（setup 无领域状态；方法均已归类）' if ok else '需人工复核'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
