#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tests/_falsify_io.py —— 假绿靶子的「变异 + 还原」唯一实现。

为什么要有这个文件（V11.130）
------------------------------
一个靶子要证明守卫会红，必须先把生产文件改坏、跑守卫、再改回来。这件事原来每个
靶子各写一遍 read/write/mutate，于是同一个 bug 在 13 个文件里各长一份：

  ① **还原语句写在变异之后、没有 try/finally**。跑守卫那一步抛异常（解释器路径不存在、
     超时、Ctrl-C），还原就永远不执行 —— 被改坏的生产文件留在工作区。
     实测：`_falsify_graph_full` 把 `constants.js` 的 `fullNetworkMaxDepth` 永久留在 `3`
     （那是 V11.98 特意从 3 改成 2 的），而注释还写着「3 → 2」。谁跑谁中。

  ② **read 用通用换行、write 显式 `newline='\\n'`**。仓库 `core.autocrlf=true`，工作区
     是 CRLF，读进来变成 LF、写回去还是 LF —— 即使「还原成功」，文件也已经被整体换了行尾，
     `git diff` 看上去像重写了一遍（6 个靶子这么干过）。

这里给的保证是**按原始字节还原**：变异前把 `path` 的 bytes 存下来，finally 里原样写回。
不猜换行、不做替换、不依赖"再写一次同样的文本"。

用法
----
    from _falsify_io import PY, mutated, AnchorMissing, verify_restored

    def mutate(name, path, old, new):
        try:
            with mutated(path, old, new):
                r = run()
        except AnchorMissing:
            print('  [skip] 锚点没命中：%s' % name)
            return False
        ...
        # main() 结尾一定要调 verify_restored()：靶子自己也得证明"没弄脏工作区"

注意：`mutated()` 只还原**它自己改的那一次**；嵌套或并发改同一个文件不受支持
（靶子都是串行的，不需要）。
"""
import atexit
import os
import signal
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 解释器：venv_rag 存在就沿用（保持原行为），否则退回当前解释器。
# 硬钉 venv_rag 时，没建虚拟环境的机器上第一句 subprocess 就 FileNotFoundError ——
# 而那一步通常在变异之后，于是「靶子没跑成」变成了「生产文件被留在改坏状态」。
_VENV_PY = os.path.join(ROOT, 'venv_rag', 'Scripts', 'python.exe')
PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable

NODE = os.environ.get('NODE_BIN') or 'node'

# path -> 变异前的原始字节。verify_restored() 与 _emergency_restore() 都看它。
_ORIG = {}


class AnchorMissing(Exception):
    """锚点没命中 —— 说明被测文件的写法变了，靶子需要重新定位（不是"命中"）。"""


def read(path):
    """读文本，**保留原换行**（`newline=''`）。锚点里写 `\\n` 也能命中 CRLF 文件。"""
    with open(path, 'r', encoding='utf-8', newline='') as fh:
        return fh.read()


def write(path, text):
    """按文本原样写（`newline=''`：不做任何换行翻译）。"""
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        fh.write(text)


def _anchor(s, text):
    """锚点 `\\n` → 文件实际行尾。只在该文件是 CRLF 且锚点自身还是 LF 时转换。"""
    if '\r\n' in text and '\r\n' not in s:
        return s.replace('\n', '\r\n')
    return s


class _Mutation(object):
    def __init__(self, path, old, new, count):
        self.path = path
        self.old = old
        self.new = new
        self.count = count
        self.orig = None

    def __enter__(self):
        try:
            with open(self.path, 'rb') as fh:
                self.orig = fh.read()
        except OSError as e:
            raise AnchorMissing('读不到 %s：%s' % (self.path, e))
        _ORIG.setdefault(self.path, self.orig)

        text = self.orig.decode('utf-8')
        old = _anchor(self.old, text)
        new = _anchor(self.new, text)
        if old not in text:
            raise AnchorMissing(self.old[:60])
        if text.count(old) < self.count:
            raise AnchorMissing('%s（只出现 %d 次，需要 %d 次）'
                                % (self.old[:40], text.count(old), self.count))
        write(self.path, text.replace(old, new, self.count))
        return self

    def __exit__(self, *exc):
        # 无论正常返回、抛异常、还是被 KeyboardInterrupt 打断，都按原始字节写回。
        _restore_one(self.path)
        return False                        # 不吞异常：靶子该崩就崩，但要崩得干净


def _restore_one(path):
    orig = _ORIG.get(path)
    if orig is None:
        return
    try:
        with open(path, 'rb') as fh:
            if fh.read() == orig:
                return                      # 已经是原样就不动它（少一次写盘、少一次 mtime 变化）
    except OSError:
        pass
    with open(path, 'wb') as fh:
        fh.write(orig)


def _emergency_restore():
    """进程以任何方式结束时兜底（atexit + SIGTERM）。

    `finally` 挡得住异常与 Ctrl-C，但挡不住 SIGTERM（超时脚本、任务管理器结束进程）。
    实测踩过：用 SIGTERM 打断一个靶子，`ai_helper.py` 的 citation caps 就被留在
    字面量 `5/20` 上。所以这里再挂一层。
    """
    for p in list(_ORIG):
        _restore_one(p)


def _install_signal_guard():
    def _handler(signum, frame):
        _emergency_restore()
        sys.exit(128 + signum)
    for name in ('SIGTERM', 'SIGBREAK', 'SIGHUP'):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _handler)
        except (ValueError, OSError, RuntimeError):
            pass                            # 非主线程 / 平台不支持：退回 atexit


atexit.register(_emergency_restore)
_install_signal_guard()


def mutated(path, old, new, count=1):
    """改 `path`（把 `old` 换成 `new`）→ yield → 无论怎样都按原始字节还原。

        with mutated(CONSTANTS, 'maxDepth: 2,', 'maxDepth: 3,'):
            r = run()

    锚点没命中时抛 `AnchorMissing`（而不是静默 skip）——
    「锚点过时」和「守卫没红」是两件事，混在一起就分不清靶子到底有没有在工作。
    """
    return _Mutation(path, old, new, count)


def verify_restored(verbose=True):
    """确认本次跑过的文件都已回到原始字节。返回 True/False。

    靶子自己也要证明它没弄脏工作区：只报「命中 5/5」而不检查还原，
    等于把「守卫会不会红」和「工作区还干净吗」两件事混成了一件。
    """
    dirty = []
    for p, orig in _ORIG.items():
        try:
            with open(p, 'rb') as fh:
                if fh.read() != orig:
                    dirty.append(p)
        except OSError:
            dirty.append(p)
    if dirty:
        if verbose:
            print('\n  FAIL 跑完之后这些文件没还原（工作区已被污染）：')
            for p in dirty:
                print('       %s' % os.path.relpath(p, ROOT))
            print('       先 `git checkout -- <上面这些文件>`，再查是哪一步抛了异常。')
        return False
    if verbose and _ORIG:
        print('  还原校验：%d 个被变异的文件均已回到原始字节' % len(_ORIG))
    return True
