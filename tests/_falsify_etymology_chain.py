#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_etymology_chain.py —— 假绿检验：check_etymology_chain.py 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或断言写成了恒真）。

变异（都落在 etymology_origin.py 的 build_etymology_chain）：
  A  语言链反转（reverse）              → §1「保序」红（倒序链被反转）
  B  语言链按年代 sort                  → §1「不排序」红
  C  PIE 用 → 拼接成串                  → §5「无 → 拼接」红
  D  超限不报 hidden                    → §3「报数」红

用法：python tests/_falsify_etymology_chain.py
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web_service', 'etymology_origin.py')
GUARD = os.path.join(ROOT, 'tests', 'check_etymology_chain.py')
_VENV_PY = ROOT + '/venv_rag/Scripts/python.exe'
PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable
TIMEOUT = 30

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


def mutate(name, old, new, expect_section):
    if not replace_text(SRC, old, new):
        print('  [skip] 锚点没命中，变异没生效：%s' % name)
        return False
    try:
        r, timed_out = run()
    finally:
        restore_all()
    if timed_out:
        print('  MISS %s  rc=TIMEOUT' % name)
        return False
    hit = (expect_section in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[%s]=%s'
          % ('HIT ' if ok else 'MISS', name, r.returncode, expect_section, hit))
    return ok


def main():
    print('=== 假绿检验：check_etymology_chain.py 会不会红 ===')
    results = []

    # A. 语言链反转 —— §1「保序」红
    results.append(mutate(
        'A 语言链反转',
        '    zh, lang_hidden = _zh_langs(languages)',
        '    zh, lang_hidden = _zh_langs(list(reversed(languages)))',
        '§1'))

    # B. 语言链按年代 sort —— §1「不排序」红（sort 会打乱收录顺序）
    results.append(mutate(
        'B 语言链排序',
        '    zh, lang_hidden = _zh_langs(languages)',
        '    zh, lang_hidden = _zh_langs(sorted(languages))',
        '§5'))

    # C. PIE 用 → 拼接 —— §5「无 → 拼接」红
    results.append(mutate(
        'C PIE 用 → 拼接',
        "        'pie_forms': pie_shown,",
        "        'pie_forms': [' → '.join(pie_shown)],",
        '§5'))

    # D. 超限不报 hidden —— §3「报数」红
    results.append(mutate(
        'D 超限不报 hidden',
        "        'languages_hidden': lang_hidden,",
        "        'languages_hidden': 0,",
        '§3'))

    hits = sum(1 for r in results if r)
    total = len(results)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (total, hits, total - hits))
    return 0 if hits == total else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    finally:
        restore_all()
