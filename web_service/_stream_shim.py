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

- **只在 `None` 时替换**：源码模式下 `python launcher.py` 有真控制台，不动它
  （否则开发者会看不到任何 print，反而更难查）。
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


def ensure_streams():
    """`sys.stdout` / `sys.stderr` 为 None 时换成写日志文件的 UTF-8 流。

    Returns:
        True  = 做了替换（说明是 windowed 构建）
        False = 没动（有真流，或连日志文件都开不出来）
    """
    if sys.stdout is not None and sys.stderr is not None:
        return False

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
