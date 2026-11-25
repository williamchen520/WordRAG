# -*- coding: utf-8 -*-
"""平台相关路径的**唯一实现**（V11.77）。

## 为什么要有这个文件

以前 13 个模块各自写一遍同一行：

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'xxx.db')

源码运行时这是对的（`__file__` 就在 `web_service/` 里），但它把**三件事**
绑死在「代码目录 = 资源目录 = 可写目录」这一个假设上：

  · **资源目录**（前端 / rules / 只读词库）—— 打包后 `__file__` 指向
    `_internal/`，再 `dirname` 两次就跑出安装目录了；
  · **用户可写目录**（单词本 / 翻译记忆 / 日志）—— 装到 `C:\\Program Files`
    下普通用户没有写权限，`makedirs` 直接抛异常（V11.76 把日志改成绝对路径后，
    这条从「写错地方」升级成「启动即失败」）；
  · **平台差异** —— 「用户数据放哪」在 Windows / macOS / Linux 是三个不同答案。

## 三根出口

| 函数 | 语义 | 可写 | 默认 |
|---|---|---|---|
| `resource_root()` | 程序自带的只读资源根 | 否 | 源码树根 / PyInstaller `_MEIPASS` |
| `data_root()` | 只读词库目录（`data/`） | 否 | `resource_root()/data` |
| `user_dir()` | 用户数据（配置 / 单词本 / 翻译记忆 / 日志） | 是 | 见下 |
| `log_dir()` | 日志 | 是 | `user_dir()/logs` |
| `user_db(name)` | 一个**可写**小库的完整路径 | 是 | `user_dir()/name` |

## 用户目录按平台

    Windows   %LOCALAPPDATA%\\EtymologyRAG
    macOS     ~/Library/Application Support/EtymologyRAG
    Linux     $XDG_DATA_HOME/etymology-rag   （默认 ~/.local/share/etymology-rag）

Windows 上刻意**不用** `%APPDATA%`（漫游）：4 GB 级词库与日志不该跟着域账户同步。

## 两个环境变量

只在本文件里认，给测试与便携部署用：

    ETYMOLOGY_USER_DIR   覆盖 user_dir()（日志、配置、两个可写库都跟着走）
    ETYMOLOGY_DATA_DIR   覆盖 data_root()（只读词库换地方）

## 一条硬约束

⚠️ **整个工程只允许本文件出现 `abspath(__file__)`。**
`tests/check_paths.py` 用 AST 钉死了这一条（改坏必红）—— 因为「多一处自己推路径」
就等于多一个只在打包后才炸的洞，而源码模式下它**永远看不出来**。
"""

import os
import sys

# 用户目录的目录名。改它会让人以为「数据丢了」（实际只是换了地方），
# 所以只在有迁移方案时才许动。
APP_DIR_NAME = 'EtymologyRAG'

ENV_USER_DIR = 'ETYMOLOGY_USER_DIR'
ENV_DATA_DIR = 'ETYMOLOGY_DATA_DIR'

# ============================================================================
# 唯一一处 `__file__` 推导
# ============================================================================
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))


def _frozen():
    """是不是被打包过（PyInstaller 会把 `sys.frozen` 置 True）。"""
    return bool(getattr(sys, 'frozen', False))


def resource_root():
    """程序自带的**只读**资源根。

    · 源码运行：仓库根（`paths.py` 在 `web_service/` 里，上一级就是根）
    · PyInstaller：`sys._MEIPASS`。onedir 下它是 `_internal/`，onefile 下是临时解包
      目录 —— 两者都是「datas 被放到的那个地方」，所以同一行就够，不用分情况。
    """
    if _frozen():
        meipass = getattr(sys, '_MEIPASS', None)
        if meipass:
            return os.path.abspath(meipass)
        # 理论到不了：frozen 却没有 _MEIPASS。退到 exe 所在目录，
        # 比抛异常好 —— 至少报错信息里能看到真实路径。
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(_THIS_DIR)


def service_dir():
    """`web_service/` 目录（找模块旁边的数据文件用，如 `glossary.json`）。"""
    if _frozen():
        return os.path.join(resource_root(), 'web_service')
    return _THIS_DIR


def app_dir():
    """**`EtymologyRAG.exe` 所在目录**（`_internal/` 的上一级）。

    源码运行时返回仓库根，方便 `python web_service/launcher.py` 直接跑。

    V11.80 新增：桌面版要把词库放在 exe 旁边（`{app}\\data`），而不是 `_internal` 里
    —— 这样换库不用重打 exe。launcher 用它算 `ETYMOLOGY_DATA_DIR`。
    本函数**不新增** `__file__` 推导：复用模块级 `_THIS_DIR` 与 `sys.executable`，
    所以 `check_paths.py` §1.2「全工程恰好 1 处 `abspath(__file__)`」不受影响。
    """
    if _frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(_THIS_DIR)


def resource_path(*parts):
    """在资源根下拼一个路径：`resource_path('rules', 'x.json')`。"""
    return os.path.join(resource_root(), *parts)


def data_root():
    """只读词库目录（主库 + 9 个小库 + `sources/`）。"""
    override = os.environ.get(ENV_DATA_DIR)
    if override:
        return _check_abs(override, ENV_DATA_DIR)
    return os.path.join(resource_root(), 'data')


def _check_abs(raw, name):
    """环境变量给的值必须是**绝对**路径。

    相对值一旦放过，`os.path.abspath()` 就会按**当前工作目录**把它补全 ——
    那正是本版要消灭的那种"行为跟着站在哪走"。宁可启动即报错。
    """
    if not os.path.isabs(raw):
        raise ValueError('%s 必须是绝对路径，收到相对值 %r'
                         '（相对值会按当前目录补全，正是本版要去掉的不确定性）'
                         % (name, raw))
    return os.path.normpath(raw)


def data_path(*parts):
    """在 `data/` 下拼一个路径：`data_path('unified_db', 'vocabulary.db')`。"""
    return os.path.join(data_root(), *parts)


def _platform_user_dir():
    """这台机器上「用户数据该放哪」——**只有这一处**认平台。"""
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA')
        if local:
            return os.path.join(local, APP_DIR_NAME)
        # LOCALAPPDATA 缺失（服务账户 / 精简环境）：退到家目录下的隐藏目录，
        # 仍然是可写的，只是不那么规范。
        return os.path.join(os.path.expanduser('~'), '.' + APP_DIR_NAME.lower())
    if sys.platform == 'darwin':
        return os.path.join(os.path.expanduser('~'), 'Library',
                            'Application Support', APP_DIR_NAME)
    xdg = os.environ.get('XDG_DATA_HOME')
    if xdg:
        return os.path.join(xdg, 'etymology-rag')
    return os.path.join(os.path.expanduser('~'), '.local', 'share', 'etymology-rag')


def legacy_programs_dir():
    """历史装法的程序根：`%LOCALAPPDATA%\\Programs\\<APP_DIR_NAME>`。

    MSIX 旧装法把程序放在只读的 `WindowsApps` 里，词库只能落在用户目录；
    老用户可能已经把它放在这里，需要探测一下。

    **放进 paths.py 的理由**：ARCH-005 规定「平台分支只在 paths.py」。
    launcher.py 原先自己读 `os.environ['LOCALAPPDATA']` 拼这段路径，
    等于在唯一出口旁边开了第二个入口。本函数把那次读取收回来。
    环境变量缺失时返回 None（调用方跳过该候选），与原先的 `if local:` 等价。
    """
    local = os.environ.get('LOCALAPPDATA')
    if not local:
        return None
    return os.path.join(local, 'Programs', APP_DIR_NAME)


def user_dir(create=False):
    """用户可写目录（配置 / 单词本 / 翻译记忆 / 日志的共同父目录）。

    `create=True` 时才 `makedirs` —— 纯查询路径（比如启动日志里打印一句
    「用户目录在哪」）不该顺手造目录。
    """
    override = os.environ.get(ENV_USER_DIR)
    base = _check_abs(override, ENV_USER_DIR) if override else _platform_user_dir()
    if create:
        os.makedirs(base, exist_ok=True)
    return base


def log_dir(create=False):
    """日志目录 = `user_dir()/logs`。

    V11.76 曾把它定成「项目根/logs」的绝对路径 —— 那修掉了「日志随 CWD 漂移」，
    但把位置钉到了**安装目录**上，装进 `Program Files` 会启动即失败。
    这里改成用户目录，三种部署（源码 / onedir / 装到 Program Files）都对。
    """
    path = os.path.join(user_dir(create=create), 'logs')
    if create:
        os.makedirs(path, exist_ok=True)
    return path


def user_db(name, legacy=None, create=True):
    """一个**可写**小库的完整路径（单词本 / 翻译记忆）。

    Args:
        name: 库文件名，如 `'vocab_user.db'`
        legacy: 老版本把它放在源码树 `data/` 下的那个路径。升级后不能
            「单词本凭空变空」，所以要搬一次 —— 但**只在目标还不存在时**搬。
            目标已存在（哪怕是空的）就不动：用户可能真的清空过。
        create: 是否保证父目录存在（默认 True —— 可写库的父目录建不出来才叫怪事）

    Returns:
        绝对路径。文件本身可能还不存在，由调用方建表（`ensure_schema` / `_init_db`）。
    """
    target = os.path.join(user_dir(create=create), name)
    if legacy and not os.path.exists(target):
        _adopt_legacy(target, legacy)
    return target


def _adopt_legacy(target, legacy):
    """把老位置的非空库复制到新位置（只复制，不删原文件）。

    复制失败**不抛**：库会在下次写入时按新路径重建，功能不中断。
    但要在 stderr 留一行 —— 静默丢 4 条翻译记忆也是静默。
    """
    try:
        if not os.path.exists(legacy) or os.path.getsize(legacy) <= 0:
            return False
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(legacy, 'rb') as src, open(target, 'wb') as dst:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                dst.write(chunk)
        return True
    except OSError as exc:                       # pragma: no cover - 权限/磁盘满
        sys.stderr.write('[paths] 老库接管失败（%s → %s）：%s\n'
                         % (legacy, target, exc))
        return False


def describe():
    """启动日志用：一次把三根出口打全，排查时不用再猜「库到底在哪」。"""
    return {
        'frozen': _frozen(),
        'resource_root': resource_root(),
        'data_root': data_root(),
        'user_dir': user_dir(),
        'log_dir': log_dir(),
    }
