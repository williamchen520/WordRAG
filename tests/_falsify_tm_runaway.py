# -*- coding: utf-8 -*-
"""V11.95（MT 复读）的假绿检验：每个变异必须让 `check_tm_runaway.py` 变红，
且打中**该红的那条**断言。

`biology` 那次事故的修复有两道闸：`remember()` 拦入库、`api_translate` 拦展示。
两道闸都写得出来，也都可能**写了却没接上** —— 所以「守卫绿了」必须能被证伪，
否则等于没验（本仓库反复踩过的那条）。

四个变异，覆盖四类失效：
  · 阈值放宽（比值 1.8 → 50）—— 事故不再被判红，但守卫照样「绿」
  · 窗口判据失效（命中次数门槛 → 999）—— 长度不变但打转的复读漏过去
  · 写入口没接上（删掉 remember() 里的判据）—— 坏译文照样进库
  · 调用点没接上（把 web_api 的判断改成恒真）—— 用户照样看到一屏重复

跑法：./venv_rag/Scripts/python.exe tests/_falsify_tm_runaway.py
"""
from __future__ import print_function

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

GUARD = os.path.join(ROOT, 'tests', 'check_tm_runaway.py')
TM = os.path.join(ROOT, 'web_service', 'tm_store.py')
# P3b：`/api/translate` handler 已从 web_api.py 拆进 routes/translate.py，变异 D 靶点跟着搬。
API = os.path.join(ROOT, 'web_service', 'routes', 'translate.py')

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
    # 与共享驱动器 _falsify_v1126.run_checks 一致：锚点按 LF 写，盘上可能是 CRLF
    # （core.autocrlf=true）。先归一成 LF 再比，改完按原换行符写回。
    crlf = '\r\n' in s
    norm = s.replace('\r\n', '\n')
    n = norm.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    patched = norm.replace(old, new, 1)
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
# 变异（锚点全部取单行，避免 CRLF 跨行对不上）
# ---------------------------------------------------------------------------

def mut_a():
    """比值阈值放宽到 50 —— 事故（2.44）不再被判红，而守卫依然可能「绿」。"""
    replace_text(TM, 'RUNAWAY_RATIO = 1.8', 'RUNAWAY_RATIO = 50.0')


def mut_b():
    """窗口命中门槛提到 999 —— 长度不变但打转的复读全部漏过去。"""
    replace_text(TM, 'RUNAWAY_WIN_HITS = 4', 'RUNAWAY_WIN_HITS = 999')


def mut_c():
    """删掉 remember() 里的判据 —— 坏译文照样进库（这次事故的原始形态）。"""
    replace_text(TM,
                 '    if looks_runaway(zh, key):\n'
                 "        _STATS['skipped_runaway'] += 1\n"
                 "        return False, 'runaway'\n",
                 '')


def mut_d():
    """把调用点的判断改成恒真 —— 不再重试、也不再按失败处理。"""
    replace_text(API, 'if not tm_store.looks_runaway(translation, mt_input):',
                 'if True:')


MUTATIONS = [
    ('A', '比值阈值 1.8 → 50（事故判不出来）', mut_a, ['§1.4', '§5.1']),
    ('B', '窗口命中门槛 4 → 999（打转的复读漏过去）', mut_b, ['§1.5b', '§5.2']),
    ('C', '删掉 remember() 里的判据（坏译文进库）', mut_c, ['§2.1', '§2.3', '§3.2']),
    ('D', '调用点判断改成恒真（用户照样看到一屏重复）', mut_d, ['§4.1', '§4.2']),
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
            if l.strip().startswith('- '):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('- §')]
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
        except Exception as e:                      # noqa: BLE001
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
