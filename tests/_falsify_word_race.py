#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_word_race.py —— 假绿检验：无头 §39 会不会红。

§39 测的是「换词竞态」：迟到的旧响应不许覆盖新词。这类守卫最容易写成恒真 ——
把 `if (isStale) return` 删掉，用例照样绿，那就等于没测。所以每个变异都对着
守卫里一条具体断言：变异 → §39 里必须出现 FAIL。

变异：
  A  isStale 恒返回 false（票据永不过期）        → 39.2 bank 覆盖 bunk 红
  B  ecdict 去掉成功分支的验票                  → 39.2 红
  C  ecdict 去掉失败分支的验票                  → 39.3 红（旧请求的错写成新词的）
  D  搭配与共现共用一张票                        → 39.5 红（并行链互相作废）
  E  app.js 去掉主查询的验票                    → 39.6 红（搜 bunk 显示 bank）
  F  词源故事退回「一律防连点」                  → 39.7 红（换词点不动）
  G  path 去掉验票                              → 39.8 红（旧端点结果覆盖新端点）
  H  confusables 去掉验票                        → 39.9 红

CRLF 处理：仓库 core.autocrlf=true，工作区是 CRLF，而新模块是 LF。锚点按 LF 写、
读盘先归一成 LF 再比，改完按**该文件原本**的换行符写回；还原用字节级备份。

用法：python tests/_falsify_word_race.py
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')
GUARD = os.path.join(ROOT, 'tests', 'verify_frontend_headless.js')
NODE = 'node'
TIMEOUT = 300

_BACKUP = {}


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding='utf-8', newline='') as fh:
        s = fh.read()
    crlf = '\r\n' in s
    norm = s.replace('\r\n', '\n')
    if old not in norm:
        return False
    patched = norm.replace(old, new, 1)
    if crlf:
        patched = patched.replace('\n', '\r\n')
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(patched)
    return True


def restore_all():
    for p, blob in list(_BACKUP.items()):
        with io.open(p, 'wb') as fh:
            fh.write(blob)
    _BACKUP.clear()


def section_39(stdout):
    """只取 §39 那一段 —— 别的段红不算命中（变异可能连带弄坏别处）。"""
    i = stdout.find('=== 39)')
    return stdout[i:] if i >= 0 else ''


def run():
    try:
        r = subprocess.run([NODE, GUARD], capture_output=True, text=True,
                           encoding='utf-8', timeout=TIMEOUT)
        return r, False
    except subprocess.TimeoutExpired:
        return None, True


def mutate(name, path, old, new):
    if not replace_text(path, old, new):
        print('  [skip] 锚点没命中，变异没生效：%s' % name)
        return False
    try:
        r, timed_out = run()
    finally:
        restore_all()   # 无论红绿/超时都还原
    if timed_out:
        print('  MISS %s  rc=TIMEOUT（改坏后拖死，守卫没干净地红）' % name)
        return False
    sec = section_39(r.stdout)
    hit = 'FAIL' in sec
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[§39]=%s' % ('HIT ' if ok else 'MISS', name, r.returncode, hit))
    return ok


def main():
    print('=== 假绿检验：无头 §39（换词竞态）会不会红 ===')
    results = []

    # A. 票据永不过期 —— 所有丢弃逻辑一起失效
    results.append(mutate(
        'A isStale 恒 false', os.path.join(JS, 'utils.js'),
        '                isStale: function(t) { return t !== seq; }',
        '                isStale: function(t) { return false; }'))

    # B. 成功分支不验票 —— 旧词数据直接落地
    results.append(mutate(
        'B ecdict 成功分支不验票', os.path.join(JS, 'ecdict-module.js'),
        '                if (_seq.isStale(ticket)) return null;   // 迟到的旧响应：不写任何状态\n',
        ''))

    # C. 失败分支不验票 —— 旧请求的失败写成新词的错误
    results.append(mutate(
        'C ecdict 失败分支不验票', os.path.join(JS, 'ecdict-module.js'),
        '                if (_seq.isStale(ticket)) return null;   // 旧请求的失败不许写成新词的错误\n',
        ''))

    # D. 搭配与共现共用一张票 —— 并行链互相作废
    results.append(mutate(
        'D 搭配/共现共用一张票', os.path.join(JS, 'collocation-module.js'),
        '    var _collocSeq = createSeqTicket();\n    var _coocSeq = createSeqTicket();',
        '    var _collocSeq = createSeqTicket();\n    var _coocSeq = _collocSeq;'))

    # E. 主查询不验票 —— 「搜了 bunk 却显示 bank」
    results.append(mutate(
        'E 主查询不验票', os.path.join(JS, 'app.js'),
        '                    if (wordSeq.isStale(ticket)) return;\n                    wordInfo.value = data;',
        '                    wordInfo.value = data;'))

    # F. 词源故事退回一律防连点 —— 换词点不动，旧词叙事挂到新词下面
    results.append(mutate(
        'F 词源故事退回一律防连点', os.path.join(JS, 'etymology-story-module.js'),
        '        if (etymologyStoryLoading.value && w === _askedWord) return Promise.resolve(false);',
        '        if (etymologyStoryLoading.value) return Promise.resolve(false);'))

    # G. 路径不验票 —— 旧端点结果覆盖新端点
    results.append(mutate(
        'G path 不验票', os.path.join(JS, 'path-module.js'),
        '                if (_seq.isStale(ticket)) return false;   // 迟到的旧响应：不写任何状态\n',
        ''))

    # H. 易混词不验票 —— 旧词的易混词挂到新词下面（会让人认错词）
    results.append(mutate(
        'H confusables 不验票', os.path.join(JS, 'confusables-module.js'),
        '                if (_seq.isStale(ticket)) return;   // 迟到的旧响应：不写任何状态\n',
        ''))

    hit = sum(1 for x in results if x)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hit, len(results) - hit))
    return 0 if hit == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
