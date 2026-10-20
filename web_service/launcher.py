# -*- coding: utf-8 -*-
"""EtymologyRAG 桌面版入口（PyInstaller 的 `entry`）。

它**不碰任何业务逻辑**：只做“把环境摆对，然后按老路调 `web_api.main()`”。
`--db` 仍然是 `argparse` 的必填项，launcher 只是替用户填上，不绕过它。

## 它做的六件事（顺序有意义，不能换）

1. `_stream_shim.ensure_streams()` —— windowed 下 `sys.stdout is None`，必须最先修；
2. `os.environ['ETYMOLOGY_DATA_DIR'] = <exe目录>\\data` —— **必须在 import 任何
   `web_service` 业务模块之前**。设晚了不会崩，但所有词库都会 404，
   是打包版最像“程序坏了”的一种失败（见 docs/WINDOWS_PACKAGING_PLAN.md §8.1-1）；
3. 检查主库在不在 —— 只装了程序包、没装词库包时给人话，而不是闪退；
4. 选端口（5099 起扫；端口上如果是**我们自己**，直接开浏览器并退出 = 单实例）；
5. 起守护线程轮询 `/`，就绪后开默认浏览器（不用固定 sleep）；
6. `import web_api; web_api.main()`（阻塞在 `app.run`）。

## 为什么在 `web_service/` 而不是 `build/windows/`

`web_api.py` 用的是 `import ai_helper` 这种**同目录顶层模块**写法，
放同目录才能源码模式直接跑；而且 `tests/check_paths.py` §1 只扫 `web_service/*.py`，
放这里就自动受“只有 `paths.py` 能读 `__file__`”这条管着 —— 本文件**零 `__file__`**。

## 支持的命令行

    EtymologyRAG.exe                  正常启动
    EtymologyRAG.exe --selftest       打印四根出口 + 主库是否可读，然后退出（打包后验路径用）
    EtymologyRAG.exe --port 5100      指定端口（默认从 5099 起找空位）
    EtymologyRAG.exe --no-browser     起服务但不开浏览器（调试用）
    EtymologyRAG.exe --data-dir D:\\x  临时指定词库目录（覆盖 exe 旁边的 data\\）
"""
from __future__ import print_function

import os
import socket
import sys
import threading
import time
import webbrowser

# ── ① stdout shim：必须是第一件事（web_api 在 import 期就会用 print） ──────────
import _stream_shim

_stream_shim.ensure_streams()

# ② 之后才允许 import 业务模块
import paths  # noqa: E402  （必须在 shim 之后，见文件头）

PORT_START = 5099
PORT_END = 5200          # 开区间上界：5099…5199
BROWSER_TIMEOUT = 60.0


# ============================================================================
# 命令行（只有 4 个开关，不引入 argparse —— web_api 自己会再解析一次）
# ============================================================================

def _parse_cli(argv):
    opts = {'port': None, 'no_browser': False, 'selftest': False, 'data_dir': None}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--selftest':
            opts['selftest'] = True
            i += 1
        elif a == '--no-browser':
            opts['no_browser'] = True
            i += 1
        elif a in ('--port', '--data-dir'):
            if i + 1 >= len(argv):
                _alert('参数错误', '%s 后面缺少值' % a)
                raise SystemExit(2)
            key = 'port' if a == '--port' else 'data_dir'
            opts[key] = argv[i + 1]
            i += 2
        else:
            # 其余参数（如 --ai / --warm-translate）原样交给 web_api
            i += 1
    if opts['port'] is not None:
        try:
            opts['port'] = int(opts['port'])
        except ValueError:
            _alert('参数错误', '--port 必须是整数，收到 %r' % opts['port'])
            raise SystemExit(2)
    return opts


def _alert(title, text):
    """windowed 下没有控制台，错误必须弹窗，否则用户只看到“闪一下”。"""
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)  # MB_ICONERROR
            return
        except Exception:
            pass
    try:
        sys.stderr.write('[%s] %s\n' % (title, text))
        sys.stderr.flush()
    except Exception:
        pass


# ============================================================================
# 环境
# ============================================================================

def apply_data_dir(override=None):
    """把 `data_root()` 接到 exe 旁边的 `data\\`（用户在环境里显式设过就不动）。"""
    if override:
        if not os.path.isabs(override):
            _alert('参数错误', '--data-dir 必须是绝对路径，收到 %r' % override)
            raise SystemExit(2)
        target = os.path.normpath(override)
    else:
        if os.environ.get(paths.ENV_DATA_DIR):
            return os.environ[paths.ENV_DATA_DIR]     # 开发者手动改道，尊重它
        target = os.path.join(paths.app_dir(), 'data')
    os.environ[paths.ENV_DATA_DIR] = target
    return target


def find_main_db():
    return paths.data_path('unified_db', 'vocabulary.db')


# ============================================================================
# 端口 / 单实例
# ============================================================================

def _port_free(port):
    """原生 bind 判空闲。

    ⚠️ 刻意**不设** `SO_REUSEADDR`：Windows 上它会让“端口被占”也 bind 成功，
    判断直接反过来（v11 系列踩过一次，别再加回去）。
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(('127.0.0.1', port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _is_our_instance(port, timeout=1.0):
    """端口上那个服务是不是我们自己 —— 看 `/api/stats` 的两个特征字段。

    用 `http.client` 而不是 `requests`/`urllib`：**绕开系统代理**。
    本机代理会拦 `127.0.0.1`（本仓库已经踩过两次，见 `ai/providers.py`）。
    """
    conn = None
    try:
        import http.client
        import json
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
        conn.request('GET', '/api/stats')
        resp = conn.getresponse()
        if resp.status != 200:
            return False
        data = json.loads(resp.read().decode('utf-8', 'replace'))
        return isinstance(data, dict) and 'version' in data and 'total_requests' in data
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def pick_port(preferred=None):
    """返回 (port, already_running)。

    - 有 `--port`：只用它，占着就报错退出（用户明确指定了，不要偷偷换）；
    - 没有：5099…5199 里找第一个空位；若某端口上是我们自己 → (port, True)。
    """
    if preferred is not None:
        if _port_free(preferred):
            return preferred, False
        if _is_our_instance(preferred):
            return preferred, True
        _alert('端口被占用',
               '端口 %d 已被其他程序占用。\n\n请关闭该程序，或用 --port 指定另一个端口。'
               % preferred)
        raise SystemExit(3)

    for port in range(PORT_START, PORT_END):
        if _port_free(port):
            return port, False
        if _is_our_instance(port):
            return port, True
    _alert('找不到可用端口',
           '端口 %d–%d 全部被占用。\n\n请关闭其他程序后重试。' % (PORT_START, PORT_END - 1))
    raise SystemExit(3)


def open_browser_when_ready(port, timeout=BROWSER_TIMEOUT):
    """轮询 `/` 直到 200 再开浏览器。

    不能写 `sleep(3)`：冷启动实测 2.1 s，但机械盘 + 首次杀软扫描可能 20 s+，
    固定 sleep 只会打开一个“无法连接”的白页，比不开更糟。
    """
    url = 'http://127.0.0.1:%d/' % port
    deadline = time.time() + timeout
    while time.time() < deadline:
        conn = None
        try:
            import http.client
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=1.0)
            conn.request('GET', '/')
            resp = conn.getresponse()
            resp.read()
            if resp.status == 200:
                webbrowser.open(url)
                return True
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        time.sleep(0.25)
    _alert('启动超时',
           '服务在 %.0f 秒内没有就绪。\n\n日志：%s\n请把该目录下的 console.log 一并反馈。'
           % (timeout, paths.log_dir(create=True)))
    return False


# ============================================================================
# 自检（打包后验“数据到底在哪”）
# ============================================================================

def selftest():
    main_db = find_main_db()
    info = paths.describe()
    info['main_db'] = main_db
    info['main_db_exists'] = os.path.isfile(main_db)
    try:
        info['main_db_bytes'] = os.path.getsize(main_db)
    except OSError:
        info['main_db_bytes'] = 0
    # 只有 frozen 时“data_root 落在 resource_root 里面”才是缺陷：
    # 源码模式 resource_root 就是仓库根，data/ 本来就在它下面。
    res = os.path.normcase(info['resource_root']).rstrip(os.sep) + os.sep
    data = os.path.normcase(info['data_root'])
    info['data_root_inside_internal'] = bool(info['frozen']) and data.startswith(res)
    for k in ('frozen', 'resource_root', 'data_root', 'user_dir', 'log_dir',
              'main_db', 'main_db_exists', 'main_db_bytes', 'data_root_inside_internal'):
        print('%-26s %s' % (k, info[k]))
    print('%-26s %s' % ('DATA_DIR_OK',
                        'OK' if info['main_db_exists'] and not info['data_root_inside_internal']
                        else 'FAIL'))
    return 0 if info['main_db_exists'] else 4


# ============================================================================

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = _parse_cli(argv)

    data_dir = apply_data_dir(opts.get('data_dir'))

    if opts['selftest']:
        print('data_dir(env)              %s' % data_dir)
        return selftest()

    main_db = find_main_db()
    if not os.path.isfile(main_db):
        _alert('词库未安装',
               '找不到词库：\n%s\n\n请先安装 EtymologyRAG-Data（词库包），\n'
               '或把词库目录放到程序旁边的 data 文件夹。' % main_db)
        return 4

    port, already = pick_port(opts.get('port'))
    if already:
        # 单实例：已经有一个在跑，直接把用户送到那个实例，本进程退出。
        if not opts['no_browser']:
            webbrowser.open('http://127.0.0.1:%d/' % port)
        return 0

    if not opts['no_browser']:
        threading.Thread(target=open_browser_when_ready, args=(port,), daemon=True).start()

    # 交给 web_api 的老路：仍走 argparse，只是替用户把必填项填上；
    # 其余参数（--ai / --ai-key / --ollama-url …）按白名单式转发，不灌手误参数。
    sys.argv = _forward_argv(argv, port, main_db)

    import web_api
    web_api.main()
    return 0


def _forward_argv(argv, port, main_db):
    """构造传给 `web_api.main()` 的 argv（只去掉 launcher 自己的 4 个开关）。"""
    passthrough = []
    skip_next = False
    for a in argv:
        if skip_next:
            skip_next = False
            continue
        if a in ('--port', '--data-dir'):
            skip_next = True
            continue
        if a in ('--no-browser', '--selftest'):
            continue
        passthrough.append(a)
    return (['EtymologyRAG', '--db', main_db, '--port', str(port),
             '--warm-translate', 'off'] + passthrough)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        import traceback
        _alert('启动失败', '启动时发生异常：\n\n%s' % traceback.format_exc()[-1200:])
        raise
