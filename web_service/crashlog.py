# -*- coding: utf-8 -*-
"""全局崩溃日志 —— 「留遗言」（V11.81 第 1/5 项）。

## 为什么需要它

灰色商店版卖的是「双击就能用」，用户不会看控制台，也说不清「点了没反应」是哪一步。
没有崩溃日志，售后只能靠猜；有了它，用户发来一个文件就能定位。

## 三处都要接，缺一处就等于没接

| 位置 | 抓什么 | 不接的后果 |
|---|---|---|
| `sys.excepthook` | 主线程未捕获异常（启动期绝大部分死法） | 窗口闪一下，什么都没留下 |
| `threading.excepthook`（3.8+） | 子线程异常（预热线程 / 健康检查） | 日志里一片安静，功能默默不工作 |
| Flask 500 钩子 | 请求处理里的异常（`web_api` 里注册） | 浏览器上是个 500，磁盘上没有痕迹 |

**抓不到的**：原生崩溃（`0xc0000005`）、显存/驱动的 abort、被任务管理器结束。
那几种只能看 Windows 事件查看器 —— 这一点必须对用户说清楚，别让人以为「有日志就全能查」。

## 写在哪

`paths.log_dir()/crash.log`，即 `%LOCALAPPDATA%\\EtymologyRAG\\logs\\crash.log`。

**刻意不用 `%APPDATA%`（漫游）**：
1. `paths.py` 顶部已经说明为什么整套可写数据都放 LOCALAPPDATA —— 4 GB 级的东西
   不该跟着域账户同步，日志同理会把漫游配置撑爆；
2. 单词本 `vocab_user.db`、翻译记忆 `translation_tm.db`、`ai.json` 全在
   `%LOCALAPPDATA%\\EtymologyRAG`，日志另开一棵树会让「备份哪个目录」变成两个答案。
3. 弹窗里写的是**绝对路径**，不是环境变量 —— 让用户去 `Win+R` 敲 `%APPDATA%` 等于没说。

## 三条铁律

1. **写日志本身绝不许抛异常**。崩溃处理器里抛异常 = 把进程再崩一次，
   用户看到的是「错误提示也没了」。所以每一处都 `try/except Exception: pass`。
2. **同一堆栈 60 秒内只记一次**。启动即崩的循环（比如词库路径配错）会在几秒内
   反复走到 excepthook，不去重就是几秒写满磁盘 —— 磁盘写满后连正常启动都会坏。
3. **`SystemExit` / `KeyboardInterrupt` 放过**。前者是正常退出（`--selftest` 返回 4
   就是靠它），后者是用户按了 Ctrl+C，都不该污染崩溃日志。

## 边界

- **零 `__file__`**：路径全部来自 `paths`（`check_paths.py` §1 钉死了这条）。
- 只在 `install()` 之后生效；`install()` 幂等，重复调用不会套两层 hook。
"""
from __future__ import unicode_literals

import io
import os
import sys
import threading
import time
import traceback

MAX_BYTES = 1024 * 1024            # 1 MB 后滚到 crash.log.1（只留一代）
LOG_NAME = 'crash.log'
DEDUP_WINDOW = 60.0                # 同一堆栈 60 秒内只记一次
MAX_TB_CHARS = 20000               # 单个堆栈最多记这么多字符（防御性截断）
CONSOLE_TAIL_CHARS = 4000          # 附上 console.log 末尾这么多字符

_installed = False
_lock = threading.Lock()
_last_sig = None                   # (签名, 时间戳)
_last_path = None                  # 最近一次写成的文件（弹窗要用真实路径）


# ============================================================================
# 路径 / 轮转
# ============================================================================

def _fallback_dir():
    """`paths` 都不可用时的最后退路（连用户目录都建不出来）。"""
    import tempfile
    return tempfile.gettempdir()


def log_path():
    """崩溃日志的绝对路径。**只用于显示与写盘，不缓存**（用户目录可能被改道）。"""
    global _last_path
    try:
        import paths
        p = os.path.join(paths.log_dir(create=True), LOG_NAME)
    except Exception:
        p = os.path.join(_fallback_dir(), 'EtymologyRAG-' + LOG_NAME)
    _last_path = p
    return p


def last_log_path():
    """上一次解析出来的路径（弹窗用；还没解析过就先解析一次）。"""
    return _last_path or log_path()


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


# ============================================================================
# 去重
# ============================================================================

def _signature(exc_type, tb):
    """堆栈指纹：异常类型 + 最后 3 帧的 `文件名:行号`。

    只取尾部几帧：用户在同一个函数里反复触发同一个错，前缀可能因为调用方不同
    而变长，但**出错的那几帧是稳定的** —— 这正是"同一个 bug"的判据。
    """
    frames = []
    try:
        for fr in traceback.extract_tb(tb)[-3:]:
            frames.append('%s:%s' % (os.path.basename(fr.filename or '?'), fr.lineno))
    except Exception:
        pass
    name = getattr(exc_type, '__name__', str(exc_type))
    return '%s|%s' % (name, '/'.join(frames))


def _seen_recently(sig):
    """同签名在 DEDUP_WINDOW 内第二次出现就跳过（返回 True）。"""
    global _last_sig
    now = time.time()
    if _last_sig and _last_sig[0] == sig and (now - _last_sig[1]) < DEDUP_WINDOW:
        return True
    _last_sig = (sig, now)
    return False


# ============================================================================
# 上下文
# ============================================================================

def _os_text():
    """系统版本一行（Windows 上带 build，判断 Win10/Win11 就看它）。"""
    try:
        if hasattr(sys, 'getwindowsversion'):
            v = sys.getwindowsversion()
            return 'Windows %d.%d build %d' % (v.major, v.minor, v.build)
        import platform
        return '%s %s' % (platform.system(), platform.release())
    except Exception:
        return 'unknown'


def _console_tail():
    """附上 console.log 末尾一段 —— 崩溃前最后几句 print 往往就是线索。

    按字节 seek 到尾部读，**不整文件读进来**（console.log 上限 10 MB）。
    """
    try:
        import paths
        p = os.path.join(paths.log_dir(), 'console.log')
        if not os.path.isfile(p):
            return ''
        size = os.path.getsize(p)
        start = max(0, size - CONSOLE_TAIL_CHARS)
        with io.open(p, 'rb') as fh:
            fh.seek(start)
            raw = fh.read()
        text = raw.decode('utf-8', 'replace')
        return text[-CONSOLE_TAIL_CHARS:]
    except Exception:
        return ''


def _paths_text():
    try:
        import paths
        info = paths.describe()
        return '\n'.join('%s = %s' % (k, info[k]) for k in sorted(info))
    except Exception:
        return '(paths.describe() 不可用)'


# ============================================================================
# 记录
# ============================================================================

def record(exc_type, exc, tb, where='main'):
    """把一次异常写进 crash.log。

    Args:
        exc_type / exc / tb: `sys.exc_info()` 那三件套（`threading.excepthook`
            给的 `args.exc_type/exc_value/exc_traceback` 形状一致）。
        where: 来源标记（`main` / `thread:<name>` / `http-500`），排查时先看这个。

    Returns:
        str  = 写成的日志绝对路径
        None = 被去重跳过，或写盘失败（**不抛异常**）
    """
    try:
        if exc_type is not None and (
                issubclass(exc_type, SystemExit) or issubclass(exc_type, KeyboardInterrupt)):
            return None
    except Exception:
        pass

    sig = _signature(exc_type, tb)
    try:
        with _lock:
            if _seen_recently(sig):
                return None
    except Exception:
        pass

    try:
        path = log_path()
        _rotate(path)

        try:
            tb_text = ''.join(traceback.format_exception(exc_type, exc, tb))
        except Exception:
            tb_text = '(堆栈格式化失败)'
        if len(tb_text) > MAX_TB_CHARS:
            tb_text = tb_text[:MAX_TB_CHARS] + '\n…（已截断，原长 %d 字符）' % len(tb_text)

        lines = [
            '',
            '=' * 78,
            '时间      %s' % time.strftime('%Y-%m-%d %H:%M:%S'),
            '来源      %s' % where,
            '异常      %s: %s' % (getattr(exc_type, '__name__', str(exc_type)), exc),
            '进程      pid=%d  frozen=%s  argv=%s'
            % (os.getpid(), bool(getattr(sys, 'frozen', False)), sys.argv),
            'Python    %s' % sys.version.replace('\n', ' '),
            '系统      %s' % _os_text(),
            '线程      %s' % (threading.current_thread().name if threading else '?'),
            '-' * 78,
            '路径：',
            _paths_text(),
            '-' * 78,
            '堆栈：',
            tb_text.rstrip(),
        ]
        tail = _console_tail()
        if tail:
            lines += ['-' * 78, 'console.log 末尾（%d 字符）：' % CONSOLE_TAIL_CHARS,
                      tail.rstrip()]
        lines.append('=' * 78)

        with io.open(path, 'a', encoding='utf-8', errors='replace') as fh:
            fh.write('\n'.join(lines) + '\n')
        return path
    except Exception:
        # 写不进盘也绝不能抛：崩溃处理器再崩一次，用户连提示都看不到
        return None


# ============================================================================
# 弹窗
# ============================================================================

def _default_notify(title, text):
    """没有传入 notify 时的退路：写 stderr（有控制台就能看见）。"""
    try:
        sys.stderr.write('[%s] %s\n' % (title, text))
        sys.stderr.flush()
    except Exception:
        pass


def _dialog_text(path):
    return (
        '程序遇到意外错误。\n\n'
        '错误详情已记录到：\n%s\n\n'
        '请把这个文件发给开发者（它能定位问题）。\n'
        '请勿反复尝试以免数据丢失。\n\n'
        '如果程序完全打不开，可运行程序目录下的\n'
        'EtymologyRAG.exe --selftest 并把输出一并附上。' % path
    )


# ============================================================================
# 安装
# ============================================================================

def install(notify=None, where='main'):
    """接上 `sys.excepthook` 与 `threading.excepthook`。

    Args:
        notify: `callable(title, text)`，用于弹窗。`launcher._alert` 正好是这个签名。
            不传就只写日志（源码模式下够用）。
        where: 记录用的来源标记。

    Returns:
        True = 本次安装成功（首次）；False = 之前已装过（幂等，不重复套）。
    """
    global _installed
    if _installed:
        return False

    notifier = notify if callable(notify) else _default_notify

    def _excepthook(exc_type, exc, tb):
        path = record(exc_type, exc, tb, where=where)
        if path:
            try:
                notifier('程序遇到意外错误', _dialog_text(path))
            except Exception:
                pass
        # 保留默认语义：非零退出、并把堆栈也打到 stderr（进 console.log）
        try:
            sys.__excepthook__(exc_type, exc, tb)
        except Exception:
            pass

    def _thread_excepthook(args):
        name = getattr(getattr(args, 'thread', None), 'name', '?')
        record(getattr(args, 'exc_type', None),
               getattr(args, 'exc_value', None),
               getattr(args, 'exc_traceback', None),
               where='thread:%s' % name)

    try:
        sys.excepthook = _excepthook
        if hasattr(threading, 'excepthook'):
            threading.excepthook = _thread_excepthook
        _installed = True
        return True
    except Exception:
        return False


def is_installed():
    return _installed
