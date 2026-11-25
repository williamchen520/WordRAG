#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_confusables.py —— 假绿检验：check_confusables.py 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或断言写成了恒真）。

变异：
  A  near_form 去掉「相邻换位」分支        → §1 quiet/quite 红
  B  near_form 同词返回 True              → §1 abc/abc 红（自己不算自己的易混词）
  C  长度桶只取同长度（不取 L±1）          → §0 限缩断言红
  D  near_phon 同音返回 False              → §2 同音那条红（right/write 那类会漏）
  E  basis 全塞 both（不做三档组合）        → §0 三档组合断言红
  F  空响应去掉 reason_text                → §0 降级三键断言红
  G  前端自己拼排序文案（不走后端 sort_text）→ §0.10 文案归后端断言红

CRLF 处理：仓库 core.autocrlf=true，工作区是 CRLF。锚点按 LF 写、读盘先归一成 LF
再比，改完按原换行符写回；还原用字节级备份。

用法：python tests/_falsify_confusables.py
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web_service', 'confusables.py')
JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'confusables-module.js')
GUARD = os.path.join(ROOT, 'tests', 'check_confusables.py')
_VENV_PY = ROOT + '/venv_rag/Scripts/python.exe'
PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable
TIMEOUT = 120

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


def run():
    try:
        r = subprocess.run([PY, GUARD], capture_output=True, text=True,
                           encoding='utf-8', timeout=TIMEOUT)
        return r, False
    except subprocess.TimeoutExpired:
        return None, True


def mutate(name, path, old, new, expect_section):
    if not replace_text(path, old, new):
        print('  [skip] 锚点没命中，变异没生效：%s' % name)
        return False
    try:
        r, timed_out = run()
    finally:
        restore_all()   # 还原（无论红绿/超时都还原）
    if timed_out:
        print('  MISS %s  rc=TIMEOUT（改坏后拖死，守卫没干净地红）' % name)
        return False
    hit = (expect_section in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[%s]=%s'
          % ('HIT ' if ok else 'MISS', name, r.returncode, expect_section, hit))
    return ok


def main():
    print('=== 假绿检验：check_confusables.py 会不会红 ===')
    results = []

    # A. 去掉相邻换位 —— quiet/quite 这类最经典的易混对会漏
    results.append(mutate(
        'A 去掉相邻换位分支', SRC,
        '        if (len(diff) == 2 and diff[1] == diff[0] + 1\n'
        '                and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]):\n'
        '            return True                  # 相邻换位（quiet / quite）\n'
        '        return False',
        '        return False',
        '§1'))

    # B. 同词算自己 —— 每个词的第一条「易混词」都会是它自己
    results.append(mutate(
        'B 同词返回 True', SRC,
        '    if a == b:\n'
        '        return False                     # 自己不是自己的易混词',
        '    if a == b:\n'
        '        return True',
        '§1'))

    # C. 长度桶不取 L±1 —— 插入/删除整类（knight/night）全漏
    results.append(mutate(
        'C 长度桶只取同长度', SRC,
        '    for L in (len(w) - 1, len(w), len(w) + 1):',
        '    for L in (len(w),):',
        '§0'))

    # D. 同音判成不近 —— right/write、there/their 全漏
    results.append(mutate(
        'D 同音返回 False', SRC,
        '    if p == q:\n'
        '        return True',
        '    if p == q:\n'
        '        return False',
        '§2'))

    # E. 三档退化成单一档 —— 「长得像还是念得像」分不出来
    results.append(mutate(
        'E basis 全塞 both', SRC,
        "        if fd is not None and pd is not None:\n"
        "            basis = 'both'\n"
        "        elif fd is not None:\n"
        "            basis = 'form'\n"
        "        else:\n"
        "            basis = 'phon'",
        "        basis = 'both'",
        '§0'))

    # F. 空响应不带 reason_text —— 用户只看到一句空的「没有易混词」
    results.append(mutate(
        'F 去掉 reason_text', SRC,
        "        'reason_text': REASON_LABELS.get(reason, reason),\n",
        '',
        '§0'))

    # G. 前端自己拼排序文案 —— 后端加档位时前端会静默说错话
    results.append(mutate(
        'G 前端自拼排序文案', JS,
        "        return d.sort_text || '';",
        "        return d.sort_by === 'zipf' ? '按常用度' : '按差异度';",
        '§0'))

    hits = sum(1 for r in results if r)
    total = len(results)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (total, hits, total - hits))
    return 0 if hits == total else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    finally:
        restore_all()
