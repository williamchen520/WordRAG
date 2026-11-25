#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_shortest_path.py —— 假绿检验：check_shortest_path.py 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或断言写成了恒真）。

变异（都落在 query_graph.py 的 query_shortest_path）：
  A  去掉 `nbr in visited` 判重（源码级，§6 静态断言直接红）
  B  反向查询不标 reversed（§2「反向边 reversed=True」红）
  C  深度上限失效：max_depth+1 改成 max_depth+100（§5「depth-exceeded」红）
  D  target-absent 与 depth-exceeded 混成一个 reason（§3 红）

CRLF 处理：仓库 core.autocrlf=true，工作区是 CRLF。锚点按 LF 写、读盘先归一成 LF
再比，改完按原换行符写回；还原用字节级备份（与 _falsify_v1188.py 同一套）。

用法：python tests/_falsify_shortest_path.py
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web_service', 'query_graph.py')
GUARD = os.path.join(ROOT, 'tests', 'check_shortest_path.py')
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
    print('=== 假绿检验：check_shortest_path.py 会不会红 ===')
    results = []

    # A. 去掉 visited 判重 —— §0 源码级断言最先拦下（不跑 BFS，不会被拖死）
    results.append(mutate(
        'A 去掉 visited 判重',
        '                if not nbr or nbr in visited:',
        '                if not nbr:',
        '§0'))

    # B. 反向不标 reversed —— §2「反向边 reversed=True」红
    results.append(mutate(
        'B 反向不标 reversed',
        "                            'reversed': rev,",
        "                            'reversed': False,",
        '§2'))

    # C. 深度上限失效 —— §5「depth-exceeded」红（big→enormous 限 2 跳仍可达）
    results.append(mutate(
        'C 深度上限失效',
        '    for depth in range(1, max_depth + 1):',
        '    for depth in range(1, max_depth + 100):',
        '§5'))

    # D. target-absent 混成 depth-exceeded —— §3 红
    results.append(mutate(
        'D target-absent 混成超限',
        "        return {'reachable': False, 'reason': 'target-absent', 'depth': 0}",
        "        return {'reachable': False, 'reason': 'depth-exceeded', 'depth_exceeded': True, 'depth': 0}",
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
