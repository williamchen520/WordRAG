#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_falsify_v1188.py —— 版本号同步守卫的假绿检验（把每个落点逐个弄回旧版）

判据（与 `_falsify_v1186.py` / `_falsify_v1187.py` 一致）：
  · 每个变异必须让 `check_version_sync.py` **退出码非 0**，且红的行里出现预期断言编号
    —— 光「红了」不算：可能是变异把文件写坏了、守卫自己崩了；
  · 跑完必须**还原**（逐字节比 md5）并复跑一次基线，基线还红就说明还原失败。

十一个变异：
  A–E  六处声明里的五处各自落后一版（app.js / README / 版本历史头部 / 交接板 / MSIX 文档）
  F–G  次第（第 N 次）两份文档各落后一次
  H    两套号分开了，但架构文档没把后端号写对
  I    「本版三数」写错一个（手抄而不是现算）
  J    规模数字落后（不做与 measure_code_size.py 的对账）
  K    反向约束：把守卫自己的 `cn2int` 改成常数 → 内建自测 §7.2 必须红

⚠️ 锚点跟着版本号走：升一版（APP_VERSION 变化）就要把 A~J 的锚点 rebase 到新版本。
   K 的锚点是守卫源码里的 `cn2int` 代码，不随版本号变，但**跨行**（依赖 replace_text
   的 CRLF→LF 归一，否则 CRLF 盘上匹配不到 LF 锚点）。

用法：
    ./venv_rag/Scripts/python.exe tests/_falsify_v1188.py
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

GUARD = os.path.join(ROOT, 'tests', 'check_version_sync.py')
APPJS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
README = os.path.join(ROOT, 'README.md')
VH = os.path.join(ROOT, 'docs', 'VERSION_HISTORY.md')
HANDOFF = os.path.join(ROOT, 'docs', 'HANDOFF.md')
MSIXDOC = os.path.join(ROOT, 'docs', 'MSIX_PACKAGING.md')
ARCH = os.path.join(ROOT, 'docs', 'ARCHITECTURE.md')
AGENTS = os.path.join(ROOT, 'AGENTS.md')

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
    # 锚点按 LF 写（跨行锚点 mut_k 就是两行），但盘上可能是 CRLF
    # （core.autocrlf=true）。先把内容归一到 LF 再比，改完按原换行符写回。
    # 与 _falsify_v1189.py 的 replace_text 同一套处理。
    crlf = '\r\n' in s
    norm = s.replace('\r\n', '\n')
    n = norm.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    patched = norm.replace(old, new)
    if crlf:
        patched = patched.replace('\n', '\r\n')
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(patched)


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
# 变异（锚点全是单行，避免 CRLF / LF 混用时跨行对不上）
# ---------------------------------------------------------------------------


def mut_a():
    """`app.js` 落后一版 —— 整体号是唯一来源，改它等于「代码没改、文档改了」。"""
    replace_text(APPJS, "var APP_VERSION = 'V11.121';", "var APP_VERSION = 'V11.120';")


def mut_b():
    """README 顶部落后一版 —— V11.34 那次事故的原样复现。"""
    replace_text(README, '> 当前版本：**V11.121**', '> 当前版本：**V11.120**')


def mut_c():
    """版本历史头部落后一版。"""
    replace_text(VH, '> 最新版本：V11.121', '> 最新版本：V11.120')


def mut_d():
    """交接板状态行落后一版 —— V11.85 / V11.86 那两次事故的形态。"""
    replace_text(HANDOFF, '| 版本 | **V11.121**', '| 版本 | **V11.120**')


def mut_e():
    """MSIX 文档标题落后一版。"""
    replace_text(MSIXDOC, '当前产物 11.121', '当前产物 11.120')


def mut_f():
    """架构文档的次第落后一次（版本与次第一起退）。"""
    replace_text(ARCH,
                 '最新一次是 V11.121（自 V11.19 起第八十四次）',
                 '最新一次是 V11.120（自 V11.19 起第八十三次）')


def mut_g():
    """AGENTS 的次第落后一次 —— 两处次第不同数必须能发现。"""
    replace_text(AGENTS,
                 '第八十四次（`APP_VERSION` = V11.121',
                 '第八十三次（`APP_VERSION` = V11.120')


def mut_h():
    """两套号分开了，但架构文档里的后端号写错 —— 声明与事实不符。

    锚点必须带上「= V11.121、」前缀：`API_VERSION` 仍停在 V11.118 在架构文档里
    出现 3 次（V11.119 / V11.120 / V11.121 三版都没动 web_service，后端号都停在
    V11.118），不带前缀就命中 3 处、replace 断言炸掉。语义是「最新一条」分开
    声明写错，所以只改最新那条。
    """
    replace_text(ARCH,
                 '= V11.121、`API_VERSION` 仍停在 **V11.118**',
                 '= V11.121、`API_VERSION` 仍停在 **V11.117**')


def mut_i():
    """「本版三数」写错一个 —— 手抄数字而不是当场上算。"""
    replace_text(VH, '**186 / 122 / 123**', '**185 / 122 / 123**')


def mut_j():
    """规模数字落后 —— 不与 measure_code_size.py 对账就发现不了。"""
    replace_text(AGENTS, '（124,705）', '（124,204）')


def mut_k():
    """反向约束：把守卫自己的 `cn2int` 改成常数 → 内建自测 §7.2 必须红。"""
    replace_text(GUARD,
                 '    total, cur = 0, 0\n    for ch in s:',
                 '    return 50\n    total, cur = 0, 0\n    for ch in s:')


MUTATIONS = [
    ('A', 'app.js 落后一版', mut_a, ('§2.1', '§2.2', '§2.3', '§2.4')),
    ('B', 'README 落后一版', mut_b, ('§2.1',)),
    ('C', '版本历史头部落后', mut_c, ('§2.2',)),
    ('D', '交接板落后一版', mut_d, ('§2.3',)),
    ('E', 'MSIX 标题落后', mut_e, ('§2.4',)),
    ('F', '架构次第落后', mut_f, ('§4.2',)),
    ('G', 'AGENTS 次第落后', mut_g, ('§4.4', '§4.5')),
    ('H', '分开声明写错后端号', mut_h, ('§5.2',)),
    ('I', '本版三数写错', mut_i, ('§3.4',)),
    ('J', '规模数字落后', mut_j, ('§6.8', '§6.9')),
    ('K', 'cn2int 变常数（反向）', mut_k, ('§7.2',)),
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
