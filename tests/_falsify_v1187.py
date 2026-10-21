#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_falsify_v1187.py —— V11.87 的假绿检验（把关键改动逐个改坏，看守卫会不会红）

判据（与 `_falsify_v1186.py` 一致）：
  · 每个变异都必须让 `check_question_type.py` **退出码非 0**，且红的行里
    出现预期的那条断言编号 —— 光「红了」不算，可能是变异让代码崩了；
  · 跑完必须**还原**并复跑一次基线，基线还红就说明还原失败。

八个变异分两类：
  A–F 改 `ai_helper.py`（词表结构与内容）
  G–H 改 `tests/measure_question_type_gaps3.py`（量测与配置的漂移）

用法：
    ./venv_rag/Scripts/python.exe tests/_falsify_v1187.py
"""
from __future__ import annotations

import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

GUARD = os.path.join(ROOT, 'tests', 'check_question_type.py')
AIH = os.path.join(ROOT, 'web_service', 'ai_helper.py')
MEASURE = os.path.join(ROOT, 'tests', 'measure_question_type_gaps3.py')

_BACKUP = {}
HITS = []
MISSES = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new, count=1, encoding='utf-8'):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding=encoding, newline='') as fh:
        s = fh.read()
    n = s.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    with io.open(p, 'w', encoding=encoding, newline='') as fh:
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


# ---------------------------------------------------------------------------
# 变异（锚点全是**单行**，避免 CRLF / LF 混用时跨行对不上）
# ---------------------------------------------------------------------------

ET_SUBJECT = "(?:\\b[a-z]{2,}|词|说法|字)\\s*是?从"
CTX_STRUCT = "r'在上下文里(?:指|表示|是)'"
HERE_STRUCT = "r'\\bmean\\s+here\\b'"


def mut_a():
    """去掉主语约束 —— `这个例句是从哪来的` 会被判成词源（量出来的唯一一条翻面）。"""
    # 锚点带上 `r'` 前缀：不带的话注释里那句「结构长什么样」也会被算进来
    replace_text(AIH, "r'" + ET_SUBJECT, "r'从")


def mut_b():
    """`在上下文里(指|表示|是)` 退成裸词 —— `用 take 在上下文里造个句子` 被抢成 wsd。"""
    replace_text(AIH, CTX_STRUCT, "'在上下文里'")


def mut_c():
    """`\\bmean\\s+here\\b` 退成裸 `here` —— 查 `here` 这个词本身的提问被抢。"""
    replace_text(AIH, HERE_STRUCT, "'here'")


def mut_d():
    """三条整个删掉 —— 三个洞回到 general（「修好了」不能只是文档里的话）。"""
    replace_text(AIH, ", " + CTX_STRUCT, '')
    replace_text(AIH, ", " + HERE_STRUCT, '')
    replace_text(AIH, ", r'" + ET_SUBJECT + "(?:哪|何)(?:儿|里)?(?:而)?来'", '')


def mut_e():
    """去掉 `(?:而)?` —— `这个词从何而来` 这个同族说法就漏了。"""
    # 同样带 `r'` 前缀：`(?:儿|里)?(?:而)?来` 这串在注释里也有一份
    replace_text(AIH,
                 "r'" + ET_SUBJECT + "(?:哪|何)(?:儿|里)?(?:而)?来'",
                 "r'" + ET_SUBJECT + "(?:哪|何)(?:儿|里)?来'")


def mut_f():
    """把裸 `here` 混进表（模拟「图省事加个词」的修法）—— 必须被 §7.2 / §13.3 拦住。"""
    replace_text(AIH, HERE_STRUCT + '],', HERE_STRUCT + ", 'here'],")


def mut_g():
    """量测脚本的定选里多一条**没落码**的 —— 量测与配置漂移必须可发现。"""
    replace_text(MEASURE, 'CHOICE = {', "CHOICE = {\n    'wsd_extra': ['没进表的条目'],")


def mut_h():
    """量测脚本的 APPLIED 与 CHOICE 不一致 —— 基线就重建不出来了。"""
    replace_text(MEASURE, 'APPLIED = {', "APPLIED = {\n    'wsd_extra': ['漂移条目'],")


MUTATIONS = [
    ('A', '去掉主语约束', mut_a, ('§13.6',)),
    ('B', '上下文结构退裸词', mut_b, ('§13.8',)),
    ('C', 'here 结构退裸词', mut_c, ('§13.9',)),
    ('D', '三条全删', mut_d, ('§7.1', '§13.1')),
    ('E', '去掉 (而)', mut_e, ('§13.2',)),
    ('F', '裸 here 混进表', mut_f, ('§7.2', '§13.3')),
    ('G', 'CHOICE 加未落码条目', mut_g, ('§13.10',)),
    ('H', 'APPLIED 与 CHOICE 漂移', mut_h, ('§13.11',)),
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
            if l.strip().startswith('FAIL'):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('FAIL')]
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
