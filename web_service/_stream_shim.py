# -*- coding: utf-8 -*-
"""windowed 构建下的 `sys.stdout` / `sys.stderr` 兜底。

## 为什么需要这个文件

PyInstaller 的 `--windowed`（= `.spec` 里 `console=False`）启动时，
**`sys.stdout` 与 `sys.stderr` 都是 `None`**。而本工程有 70 多处裸 `print()`。

`console_io.make_console_safe()` 救不了它：那个函数对 `stream is None` 的处理是
**跳过（continue）** —— 在「本来就没有输出」时是合理的，但它**留下的是 None**，
于是之后任何一句 `print()` 都会抛
`AttributeError: 'NoneType' object has no attribute 'write'`，
进程在 `app.run()` 之前就死了，而 windowed 下**连报错窗口都没有**（用户看到的是
「双击闪一下没了」）。

所以必须在 `import web_api` **之前**把两个流换成真实文件对象。

## 用法

    import _stream_shim
    _stream_shim.ensure_streams()      # ← 必须是 launcher 的第一件事

## 边界

- **只在 `None` 时替换**（源码模式下 `python launcher.py` 有真控制台，不动它）
  （否则开发者会看不到任何 print，反而更难查）。
- **已有流也要「加固」**（V11.86）：windowed 构建的 stdout 被**重定向到文件**时
  `sys.stdout` 不是 None，而是按**系统区域**编码的 `TextIOWrapper` ——
  本机实测是 **cp1252**。此时 `print('…9 个')` 会抛
  `UnicodeEncodeError: 'charmap' codec can't encode character '\u4e2a'`，
  而且死在 `--selftest` **正要给出结论**的那一刻（用户拿到的是一堆崩溃日志，
  而不是「哪个库坏了」）。所以非 None 的流也统一改成
  「不是终端 → UTF-8；是终端 → 保留编码但 `errors='replace'`」，
  两边都不再可能因为一个汉字把诊断打断。
- **不读 `__file__`**：路径一律走 `paths.log_dir()`，`check_paths.py` §1 钉死了这条。
- 日志写 `user_dir()/logs/console.log`，10 MB 滚动一份；编码固定 UTF-8 +
  `errors='replace'`，避免 cp936 控制台下 `print("中文")` 抛 UnicodeEncodeError。
"""
from __future__ import unicode_literals

import io
import os
import sys
import time

MAX_BYTES = 10 * 1024 * 1024          # 10 MB 后滚到 console.log.1
LOG_NAME = 'console.log'


def _fallback_dir():
    """`paths` 不可用时的最后退路（比如用户目录都建不出来）。"""
    import tempfile
    return tempfile.gettempdir()


def _log_path():
    try:
        import paths
        return os.path.join(paths.log_dir(create=True), LOG_NAME)
    except Exception:
        return os.path.join(_fallback_dir(), 'EtymologyRAG-' + LOG_NAME)


def _rotate(path):
    """超过 MAX_BYTES 就滚一份 `.1`（只留一代，不做无限备份）。"""
    try:
        if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
            bak = path + '.1'
            if os.path.exists(bak):
                os.remove(bak)
            os.replace(path, bak)
    except OSError:
        pass


def _encoding_of(stream):
    return (getattr(stream, 'encoding', '') or '').lower().replace('-', '').replace('_', '')


def _harden(stream):
    """让**已经存在**的流不会因为编码问题崩掉。→ True 表示动过。

    为什么需要（V11.86 实测）：windowed 的 exe 把 stdout **重定向到文件**时，
    `sys.stdout` 不是 `None`，而是按系统区域打开的 `TextIOWrapper`（本机是 cp1252）。
    那时 `print('sha256 9 个')` 直接抛 `UnicodeEncodeError`，而且恰好炸在
    `--selftest` 要给出结论的那一行 —— 诊断工具本身成了故障源。

    两条策略，按「有没有人在看」分：

    * **不是终端**（重定向到文件 / 管道）：改成 **UTF-8 + replace**。用户接下来
      多半会把这份输出贴给我们，`?` 会把信息吃掉，所以要 UTF-8。
    * **是终端**：保留原编码（cp936 下中文本来就能显示），只把错误处理器换成
      `replace` —— 万一终端真显示不了，出 `?` 而不是崩。
    """
    if stream is None:
        return False
    if _encoding_of(stream) in ('utf8', 'utf8mb4'):
        return False                       # 已经是 UTF-8，不动
    try:
        reconfigure = getattr(stream, 'reconfigure', None)
        if reconfigure is None:
            return False                   # StringIO 之类，本来就不会崩
        isatty = getattr(stream, 'isatty', None)
        tty = bool(isatty()) if callable(isatty) else False
        if tty:
            reconfigure(errors='replace')
        else:
            reconfigure(encoding='utf-8', errors='replace')
        return True
    except Exception:                      # noqa: BLE001
        # 加固失败不该影响启动：最坏情况退回到「可能抛 UnicodeEncodeError」的老样子
        return False


def ensure_streams():
    """`sys.stdout` / `sys.stderr` 为 None 时换成写日志文件的 UTF-8 流；
    不为 None 时也把编码**加固**一遍（见 `_harden`）。

    Returns:
        True  = 做了替换或加固（说明这次动过输出层）
        False = 没动（流本来就 UTF-8，或连日志文件都开不出来）
    """
    if sys.stdout is not None and sys.stderr is not None:
        # V11.86：重定向到文件时 encoding 可能是 cp1252，中文结论会直接抛异常
        changed = _harden(sys.stdout)
        changed = _harden(sys.stderr) or changed
        return changed

    path = _log_path()
    _rotate(path)
    try:
        stream = io.open(path, 'a', encoding='utf-8', errors='replace', buffering=1)
    except OSError:
        return False

    try:
        frozen = bool(getattr(sys, 'frozen', False))
        stream.write('\n%s === EtymologyRAG 启动 (frozen=%s, pid=%d) ===\n'
                     % (time.strftime('%Y-%m-%d %H:%M:%S'), frozen, os.getpid()))
    except Exception:
        pass

    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream
    return True
