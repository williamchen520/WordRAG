#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_colloc_examples.py —— 假绿检验：check_colloc_examples.py 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或断言写成了恒真）。

变异（都落在 web_service/collocation.py）：
  A  去掉「先按中心词过滤」（head_hit = examples 原样全收）—— §0 源码级断言先拦下
  B  整词边界退化成裸子串（去掉左右 lookaround）—— §0 先拦，若绕过则 §3 红
  C  不按 per_item 截断（全量下发）—— §5.1/§5.2 隐藏报数对不上，红
  D  不去重（seen 判空）—— §6.1 重复句子被算成两条，红

CRLF 处理：仓库 core.autocrlf=true，工作区是 CRLF。锚点按 LF 写、读盘先归一成 LF
再比，改完按原换行符写回；还原用字节级备份（与 _falsify_v1188.py 同一套）。

用法：python tests/_falsify_colloc_examples.py
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web_service', 'collocation.py')
GUARD = os.path.join(ROOT, 'tests', 'check_colloc_examples.py')
_VENV_PY = ROOT + '/venv_rag/Scripts/python.exe'
PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable
TIMEOUT = 60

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
    print('=== 假绿检验：check_colloc_examples.py 会不会红 ===')
    results = []

    # A. 去掉「先按中心词过滤」—— 句子全收，§0 源码级断言最先拦下
    results.append(mutate(
        'A 不按中心词过滤',
        "    head_hit = [e for e in examples if (e.get('text') and head_re and head_re.search(e['text']))]",
        "    head_hit = list(examples)",
        '§0'))

    # B. 整词边界退化成裸子串 —— §0 的 lookaround 断言必红
    results.append(mutate(
        'B 整词边界退化成子串',
        "        r = re.compile(r'(?<![0-9A-Za-z])' + re.escape(phrase) + r'(?![0-9A-Za-z])',",
        "        r = re.compile(re.escape(phrase),",
        '§0'))

    # C. 不按 per_item 截断 —— §5.1 / §5.2 隐藏报数对不上
    results.append(mutate(
        'C 不按 per_item 截断',
        "        item['examples'] = uniq[:per_item]",
        "        item['examples'] = uniq",
        '§5'))

    # D. 不去重 —— §6.1 同一句被算成两条
    results.append(mutate(
        'D 不去重',
        '            if k in seen:\n                continue',
        '            if False:\n                continue',
        '§6'))

    hits = sum(1 for r in results if r)
    total = len(results)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (total, hits, total - hits))
    return 0 if hits == total else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    finally:
        restore_all()
