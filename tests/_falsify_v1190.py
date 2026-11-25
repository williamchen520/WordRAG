#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_falsify_v1190.py —— V11.90 `sources` 形状守卫的假绿检验

判据（与 `_falsify_v1186` / `_v1187` / `_v1188` / `_v1189` 一致）：
  · 每个变异必须让 `check_word_payload.py` **退出码非 0**，且红的行里出现预期断言编号；
  · 跑完必须**还原**（逐字节比 md5）并复跑一次基线。

四个变异：
  A  `sources[source] = metadata`（改回赋值 = 每源只留最后一行，丢 6.09% 的行）
  B  只保留每个源的**第一**行（换一种写法丢行，防止判据只认字面量）
  C  条目串源（`metadata['source']` 写成固定值）
  D  `entries` 少 push 一条（两个视图不同源）

用法：
    ./venv_rag/Scripts/python.exe tests/_falsify_v1190.py
"""
from __future__ import annotations

import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

GUARD = os.path.join(ROOT, 'tests', 'check_word_payload.py')
# P2：`query_word_metadata` 已迁至 query_layer，靶文件跟着函数走。
# 留在 web_api.py 上，下面四个变异全都"改在空处"（replace 找不到锚点 → 变异静默没生效）。
WEBAPI = os.path.join(ROOT, 'web_service', 'query_graph.py')

_BACKUP = {}
HITS = []
MISSES = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new, count=1):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding='utf-8', newline='') as fh:
        s = fh.read()
    n = s.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s.replace(old, new))


def restore_all():
    for p, blob in list(_BACKUP.items()):
        with io.open(p, 'wb') as fh:
            fh.write(blob)
        assert read_bytes(p) == blob, '还原失败：%s' % p
    _BACKUP.clear()


def _emergency_restore(signum, frame):
    try:
        restore_all()
        print('\n[信号 %s] 已还原所有改动' % signum)
    finally:
        os._exit(130)


for _sig in (signal.SIGINT, getattr(signal, 'SIGTERM', None)):
    if _sig is not None:
        try:
            signal.signal(_sig, _emergency_restore)
        except (ValueError, OSError):
            pass


APPEND = "        result['sources'].setdefault(source, []).append(metadata)"


def mut_a():
    """改回覆盖赋值 —— 这一项的病根本身。"""
    replace_text(WEBAPI, APPEND, "        result['sources'][source] = metadata")


def mut_b():
    """只保留每个源的第一行 —— 换一种写法丢行，判据不许只认字面量。"""
    replace_text(WEBAPI, APPEND,
                 "        if source not in result['sources']:\n"
                 "            result['sources'][source] = [metadata]")


def mut_c():
    """条目串源：键是 A、条目里的 source 写成 B。

    ⚠️ 锚点必须带换行：靶文件是 CRLF，而 `'source': source,` 单行有**两处**
    （metadata 与 entry 各一个）—— 只按单行改会改到 entry，也测不出串源。
    """
    replace_text(WEBAPI,
                 "            'source': source,\r\n            'word': row['word'],",
                 "            'source': 'wordnet',\r\n            'word': row['word'],")


def mut_d():
    """两个视图不同源：entries 少一条。"""
    replace_text(WEBAPI,
                 "        result['entries'].append(entry)",
                 "        if source != 'kaikki':\n            result['entries'].append(entry)")


MUTATIONS = [
    ('A', '改回覆盖赋值', mut_a, ('§6.1', '§6.2')),
    ('B', '只留每源第一行', mut_b, ('§6.2', '§6.3')),
    ('C', '条目串源', mut_c, ('§6.4',)),
    ('D', 'entries 少一条', mut_d, ('§6.3',)),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=600)
    out = (r.stdout or b'').decode('utf-8', 'replace')
    return r.returncode, out


def main():
    rc, out = run_guard()
    tail = [l for l in out.splitlines() if l.startswith('PASS ')]
    print('基线：rc=%d  %s' % (rc, tail[-1:]))
    if rc != 0:
        print('!! 基线就是红的，先修好再谈假绿检验')
        for l in out.splitlines():
            if l.strip().startswith('✗'):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('✗')]
            hit = [e for e in expects if any(e in l for l in red)]
            if rc != 0 and hit:
                HITS.append(name)
                print('%s\n    rc=%d  命中 %s' % (line, rc, hit))
            else:
                MISSES.append(name)
                print('%s\n    !! rc=%d 期望 %s，实际红：%s'
                      % (line, rc, list(expects), red[:3]))
            for l in red[:2]:
                print('    %s' % l[:110])
        except Exception as e:                  # noqa: BLE001
            MISSES.append(name)
            print('%s\n    !! 变异本身出错：%s: %s'
                  % (line, type(e).__name__, str(e)[:120]))
        finally:
            restore_all()

    rc2, out2 = run_guard()
    tail2 = [l for l in out2.splitlines() if l.startswith('PASS ')]
    print('\n还原后：rc=%d  %s' % (rc2, tail2[-1:]))
    print('=' * 74)
    print('变异 %d 个：命中 %d，未命中 %d' % (len(MUTATIONS), len(HITS), len(MISSES)))
    print('=' * 74)
    return 0 if (rc2 == 0 and not MISSES) else 1


if __name__ == '__main__':
    sys.exit(main())
