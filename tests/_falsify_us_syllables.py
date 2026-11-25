#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_us_syllables.py —— 假绿检验：check_us_syllables.py 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或断言写成了恒真）。

变异（都落在 web_service/us_pron.py）：
  A  ipa_of 另写一份切分（不再调 syllables_of）—— §0 源码级断言先拦下，提前退出
  B  把 NG 放进 ONSETS（ŋ 当音节首）—— §4 singer 切错，红
  C  stress 恒为 'none'（重音档位全丢，符号却还在）—— §3 个数/符号对不上，红
  D  ipa_from_syllables 用 '|' 连接（拼接与切分脱钩）—— §1 拼接不一致，红

CRLF 处理：仓库 core.autocrlf=true，工作区是 CRLF。锚点按 LF 写、读盘先归一成 LF
再比，改完按原换行符写回；还原用字节级备份（与 _falsify_v1188.py 同一套）。

用法：python tests/_falsify_us_syllables.py
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web_service', 'us_pron.py')
GUARD = os.path.join(ROOT, 'tests', 'check_us_syllables.py')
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
    print('=== 假绿检验：check_us_syllables.py 会不会红 ===')
    results = []

    # A. ipa_of 另写一份（不调 syllables_of）—— §0 源码级断言最先拦下
    results.append(mutate(
        'A ipa_of 另写一份切分',
        '    return ipa_from_syllables(syllables_of(tokens))',
        "    return '/' + ''.join(CONSONANTS.get(t.rstrip('012'), '?')"
        " for t in tokens) + '/'",
        '§0'))

    # B. NG 进 ONSETS —— §4 singer 切成 ˈsɪ / ŋɚ
    results.append(mutate(
        'B NG 当音节首',
        '    [(c,) for c in CONSONANTS if c != \'NG\'] + [',
        '    [(c,) for c in CONSONANTS] + [',
        '§4'))

    # C. stress 恒为 none —— §3 主/次重音个数对不上
    results.append(mutate(
        'C 重音档位全丢',
        "                stress = 'primary' if vowel_stress == '1' else 'secondary'",
        "                stress = 'none'",
        '§3'))

    # D. 拼接用 '|' 连接 —— §1.2 黄金值对不上（§1.1 自洽检查挡不住这个）
    results.append(mutate(
        'D 拼接用竖线连接',
        "    return '/' + ''.join(s['ipa'] for s in sylls) + '/'",
        "    return '/' + '|'.join(s['ipa'] for s in sylls) + '/'",
        '§1.2'))

    hits = sum(1 for r in results if r)
    total = len(results)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (total, hits, total - hits))
    return 0 if hits == total else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    finally:
        restore_all()
