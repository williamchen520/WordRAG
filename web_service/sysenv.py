# -*- coding: utf-8 -*-
"""启动环境自检：Windows 版本 + 物理内存（V11.81 第 2/5 项）。

## 两个问题，两种处置

| 检测 | 不满足时 | 为什么 |
|---|---|---|
| Windows 版本 < Win10 | **拒绝运行**（launcher 弹窗 + 退出码 5） | Win7/8 上本工程的依赖（Python 3.12、WebView、SQLite 版本）压根装不起来；放进去只会变成「双击闪退」的售后 |
| 物理内存 < 16 GiB | **不禁用程序，只禁用「本地模型」这一项** | 查词/词源/搭配这些核心功能跟内存没关系；但本地大模型在 8 GB 机器上会慢到用户以为卡死 |

## 为什么用「物理内存总量」而不是「可用内存」

可用内存随开着的浏览器/微信浮动，同一台机器隔十分钟结论就可能翻面 ——
那种门禁用户复现不了，我们也解释不清。总量是硬件属性，说一不二。

## 检测失败怎么办：**一律放行**

`GlobalMemoryStatusEx` 失败、`sys.getwindowsversion()` 异常、跑在非 Windows 上 ——
全部返回「满足」。理由：**「检测不出来」不等于「不满足」**，
把不确定当否会把少数正常用户挡在门外，而他们恰恰是最不会反馈的那批人。

## 两个测试注入点（只用于验证低配分支，不要写进用户文档）

    ETYMOLOGY_FAKE_MEM_GB=8        假装只有 8 GB 物理内存
    ETYMOLOGY_FAKE_WIN_BUILD=7601  假装是 Win7 SP1（build 7601）

本机实测 63.9 GiB / build 19045，正常路径**永远走不到**低配分支 ——
没有注入点，那两条断言就只能靠「读代码相信它」，那是假绿。
"""
from __future__ import unicode_literals

import os
import sys

# 「本地 AI 至少要多少内存」的**唯一**出处。
# 前端不许再写一个 16：两边各写一份，改一处忘一处，用户就会看到
# 「界面说能开、后端说不行」或者反过来。
MIN_LOCAL_AI_GB = 16

# Win10 RTM 的 build 号。Win11 是 22000+，但同样是 major=10，所以只需要卡 major。
WIN10_RTM_BUILD = 10240

ENV_FAKE_MEM = 'ETYMOLOGY_FAKE_MEM_GB'
ENV_FAKE_WIN_BUILD = 'ETYMOLOGY_FAKE_WIN_BUILD'


# ============================================================================
# Windows 版本
# ============================================================================

def windows_version():
    """返回 (major, minor, build)；拿不到就 (None, None, None)。"""
    fake = os.environ.get(ENV_FAKE_WIN_BUILD)
    if fake:
        try:
            build = int(fake)
            # 7601 这类老 build 是**真的 Win7 SP1**，major 该报 6 而不是 10 ——
            # 报成 10.0 会让人误以为「检测到了 Win10」，排查时更糊涂。
            return (6, 1, build) if build < WIN10_RTM_BUILD else (10, 0, build)
        except ValueError:
            pass
    try:
        if not hasattr(sys, 'getwindowsversion'):
            return None, None, None
        v = sys.getwindowsversion()
        return int(v.major), int(v.minor), int(v.build)
    except Exception:
        return None, None, None


def windows_ok():
    """是不是 Win10 及以上。**检测失败 = True**（见文件头「一律放行」）。"""
    major, _minor, build = windows_version()
    if major is None:
        return True
    if major < 10:
        return False
    # major == 10 但 build 很早：那是 Win10 预览版之前的内部版本，按不支持处理。
    # Win11 也是 major 10，build 22000+，这里的判据不会误伤。
    if major == 10 and build is not None and build < WIN10_RTM_BUILD:
        return False
    return True


def windows_text():
    major, minor, build = windows_version()
    if major is None:
        return '%s %s（非 Windows 或检测失败）' % (sys.platform, os.name)
    return 'Windows %d.%d build %d' % (major, minor, build)


# ============================================================================
# 内存
# ============================================================================

def total_memory_gb():
    """物理内存总量（GiB）。**拿不到返回 None**，不返回 0。

    ⚠️ 返回 0 会让「< 16 GB」恒真，把所有人都判成低配 —— 这正是本项目
       「上游没给字段 ≠ 值是 0」那条坑（Ollama 的 `load_ms` 静默变 0）。
    """
    fake = os.environ.get(ENV_FAKE_MEM)
    if fake:
        try:
            return float(fake)
        except ValueError:
            pass
    if os.name != 'nt':
        return None
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ('dwLength', ctypes.c_ulong),
                ('dwMemoryLoad', ctypes.c_ulong),
                ('ullTotalPhys', ctypes.c_ulonglong),
                ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong),
                ('ullAvailPageFile', ctypes.c_ulonglong),
                ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong),
                ('ullAvailExtendedVirtual', ctypes.c_ulonglong),
            ]

        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return None
        return round(st.ullTotalPhys / float(1024 ** 3), 1)
    except Exception:
        return None


def local_ai_allowed():
    """内存够不够跑本地大模型。拿不到内存时**放行**（见文件头）。"""
    gb = total_memory_gb()
    if gb is None:
        return True
    return gb >= MIN_LOCAL_AI_GB


def local_ai_reason():
    """给界面用的一句话（不需要解释时返回空串）。"""
    gb = total_memory_gb()
    if local_ai_allowed():
        return ''
    return ('当前机器物理内存 %.1f GB，低于本地大模型建议的 %d GB。'
            '请使用在线 AI 或「无 AI」模式；其余查词功能不受影响。'
            % (gb, MIN_LOCAL_AI_GB))


# ============================================================================
# 汇总
# ============================================================================

def snapshot():
    """`/api/sysinfo` 的完整内容（也是 `--selftest` 里那几行）。"""
    gb = total_memory_gb()
    return {
        'os': {
            'platform': sys.platform,
            'major': windows_version()[0],
            'build': windows_version()[2],
            'ok': windows_ok(),
            'text': windows_text(),
            'min_build': WIN10_RTM_BUILD,
        },
        'mem': {
            'total_gb': gb,
            'min_local_ai_gb': MIN_LOCAL_AI_GB,
            'local_ai_allowed': local_ai_allowed(),
            'reason': local_ai_reason(),
        },
        'frozen': bool(getattr(sys, 'frozen', False)),
    }
