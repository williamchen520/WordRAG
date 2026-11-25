# -*- coding: utf-8 -*-
"""EtymologyRAG 桌面版入口（PyInstaller 的 `entry`）。

它**不碰任何业务逻辑**：只做“把环境摆对，然后按老路调 `web_api.main()`”。
`--db` 仍然是 `argparse` 的必填项，launcher 只是替用户填上，不绕过它。

## 它做的七件事（顺序有意义，不能换）

1. `_stream_shim.ensure_streams()` —— windowed 下 `sys.stdout is None`，必须最先修；
2. `crashlog.install()` —— V11.81：接上全局异常钩子。**必须在 `import web_api` 之前**，
   否则启动期（最容易死的那一段）的异常一条都留不下；
3. `os.environ['ETYMOLOGY_DATA_DIR'] = <找到的词库目录>` —— **必须在 import 任何
   `web_service` 业务模块之前**。设晚了不会崩，但所有词库都会 404，
   是打包版最像“程序坏了”的一种失败（见 docs/WINDOWS_PACKAGING_PLAN.md §8.1-1）。
   V11.85 起不再是写死「exe 旁边」：`data_candidates()` 依次试
   `exe 旁边` → `用户目录` → 老词库包的默认位置，谁有主库就接谁
   （MSIX 版程序目录只读且包里没有词库，只能落在用户目录）；
4. 检查主库在不在 —— 只装了程序包、没装词库包时给人话，而不是闪退；
5. 选端口（5099 起扫；端口上如果是**我们自己**，直接开浏览器并退出 = 单实例）；
6. 起守护线程轮询 `/`，就绪后开默认浏览器（不用固定 sleep）；
7. `import web_api; web_api.main()`（阻塞在 `app.run`）。

## 为什么在 `web_service/` 而不是 `build/windows/`

`web_api.py` 用的是 `import ai_helper` 这种**同目录顶层模块**写法，
放同目录才能源码模式直接跑；而且 `tests/check_paths.py` §1 只扫 `web_service/*.py`，
放这里就自动受“只有 `paths.py` 能读 `__file__`”这条管着 —— 本文件**零 `__file__`**。

## 支持的命令行

    EtymologyRAG.exe                  正常启动
    EtymologyRAG.exe --selftest       打印四根出口 + 主库是否可读 + 词库完整性，然后退出
    EtymologyRAG.exe --selftest --deep
                                      再做一遍 sha256（4.56 GB 约 96 秒），验内容而不只是字节数
    EtymologyRAG.exe --port 5100      指定端口（默认从 5099 起找空位）
    EtymologyRAG.exe --no-browser     起服务但不开浏览器（调试用）
    EtymologyRAG.exe --data-dir D:\\x  临时指定词库目录（覆盖 exe 旁边的 data\\）
    EtymologyRAG.exe --crash-test     故意抛一次异常，验证崩溃日志链路（诊断用，不对外）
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
import crashlog  # noqa: E402  （只依赖 paths，不碰业务）
import sysenv  # noqa: E402    （V11.81：系统版本 / 物理内存）
import watermark  # noqa: E402  （V11.82：作者签名；import 在这里 = 它一定会被收进产物）
import datacheck  # noqa: E402  （V11.86：词库完整性对账；纯 stdlib，不碰数据库）

PORT_START = 5099
PORT_END = 5200          # 开区间上界：5099…5199
BROWSER_TIMEOUT = 60.0


# ============================================================================
# 命令行（只有 4 个开关，不引入 argparse —— web_api 自己会再解析一次）
# ============================================================================

def _parse_cli(argv):
    opts = {'port': None, 'no_browser': False, 'selftest': False,
            'data_dir': None, 'crash_test': False, 'deep': False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--selftest':
            opts['selftest'] = True
            i += 1
        elif a == '--deep':
            # V11.86：只给 `--selftest` 用。单独出现必须报错 ——
            # 若让它隐式触发一份 96 秒的 sha256，等于在启动路径上埋一颗地雷。
            opts['deep'] = True
            i += 1
        elif a == '--no-browser':
            opts['no_browser'] = True
            i += 1
        elif a == '--crash-test':
            opts['crash_test'] = True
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
    if opts['deep'] and not opts['selftest']:
        _alert('参数错误', '--deep 只能和 --selftest 一起用（它会算 96 秒 sha256）')
        raise SystemExit(2)
    return opts


def _alert(title, text):
    """windowed 下没有控制台，错误必须弹窗，否则用户只看到“闪一下”。

    `ETYMOLOGY_NO_DIALOG=1` 时**只写 stderr**：自动化测试 / 无人值守跑打包版用。
    否则 `MessageBoxW` 会一直挂着等人点，脚本永远等不到返回。
    """
    if os.name == 'nt' and not os.environ.get('ETYMOLOGY_NO_DIALOG'):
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


# ── ③ 崩溃留遗言：**模块级**接上，早于 main() 里的任何一步 ───────────────────
#    放在这里（而不是文件顶部）是因为 notify 就是上面那个 `_alert`：
#    函数对象在运行时已经就绪，而 import 期的语句必须等它定义完才能引用。
#    `install()` 幂等，重复调用不会套两层 hook。
crashlog.install(notify=_alert)


# ============================================================================
# 环境
# ============================================================================

# V11.85：词库「可能在哪」的候选，按优先级排。第一个能让主库可读的就赢。
# 为什么需要多个：三种装法的词库位置完全不同 ——
#   · 便携版 / exe 安装版 → exe 旁边的 data\（原来就这一种）
#   · MSIX 包（V11.91 起**词库进包**）→ 词库就在 `<程序目录>\data`，正好是候选 0，
#     和 exe 安装版是同一条规则、同一段代码
#   · MSIX 包（旧装法，词库不在包内）→ 程序在 `WindowsApps`（只读），
#     词库只能放在用户目录；候选 0 永远不存在，命中的是候选 1
#   · MSIX + 用户已经把词库包装在老的默认位置（%LOCALAPPDATA%\Programs\…）
# ⚠️ 词库进包后 `data\` 是**只读**的（在 WindowsApps 里），所以可写的东西
#    （单词本 / 日志 / ai.json / translation_tm.db）一个都不许放进去 ——
#    `paths.user_db()` 的 legacy 分支指向 `data\`，那边不存在时才落到用户目录。
DATA_SUBDIR = 'data'

# 解析结果留在这里给 `--selftest` 用（不改变 `apply_data_dir()` 的返回值形状，
# 因为 `tests/check_defense.py` 按那一行原文定位「数据目录在哪一步定下来」）。
DATA_RESOLVE = {'source': None, 'candidates': []}


def data_candidates():
    """→ 候选词库目录列表（先去重、保持优先级）。"""
    cands = [os.path.join(paths.app_dir(), DATA_SUBDIR),
             os.path.join(paths.user_dir(), DATA_SUBDIR)]
    # 平台分支只在 paths.py（ARCH-005）：这里不再自己读 LOCALAPPDATA。
    legacy_root = paths.legacy_programs_dir()
    if legacy_root:
        legacy = os.path.join(legacy_root, DATA_SUBDIR)
        if all(os.path.normcase(legacy) != os.path.normcase(c) for c in cands):
            cands.append(legacy)
    return cands


def _has_main_db(root):
    return os.path.isfile(os.path.join(root, 'unified_db', 'vocabulary.db'))


def apply_data_dir(override=None):
    """把 `data_root()` 接到**真实存在**的那个词库目录上。

    优先级（命令行 > 环境变量 > 逐个探测候选 > 默认位置）：
    1. `--data-dir`：用户明确指定，必须绝对路径，**不再探测**（他要的就是这个）；
    2. 环境里已有 `ETYMOLOGY_DATA_DIR`（开发者手动改道 / 测试）：尊重它；
    3. 候选里第一个含主库的目录；
    4. 一个都没有：MSIX 装法给用户目录（错误提示指向正确的地方），
       其余给 `exe 旁边`（保持 V11.80 以来的行为，提示「请装词库包」）。
    """
    if override:
        if not os.path.isabs(override):
            _alert('参数错误', '--data-dir 必须是绝对路径，收到 %r' % override)
            raise SystemExit(2)
        target = os.path.normpath(override)
        DATA_RESOLVE.update(source='cli', candidates=[target])
    elif os.environ.get(paths.ENV_DATA_DIR):
        target = os.environ[paths.ENV_DATA_DIR]      # 开发者手动改道，尊重它
        DATA_RESOLVE.update(source='env', candidates=[target])
    else:
        cands = data_candidates()
        DATA_RESOLVE.update(candidates=cands)
        target = None
        for cand in cands:
            if _has_main_db(cand):
                target = cand
                DATA_RESOLVE['source'] = 'found'
                break
        if target is None:
            # 没找到：报错里给「最可能是用户想装的地方」。
            # MSIX 下程序目录只读，提示指向那里等于让人往墙里塞东西。
            packaged = os.path.normcase(paths.app_dir()).find('windowsapps') >= 0
            target = cands[1] if packaged else cands[0]
            DATA_RESOLVE['source'] = 'default-packaged' if packaged else 'default'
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

def selftest(deep=False):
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
    # V11.81：把崩溃日志的位置也打出来 —— 售后让用户发日志时，先让他跑这一条
    info['crash_log'] = crashlog.last_log_path()
    # V11.81：环境自检（Win10 / 内存）与「本地模型能不能开」的判据一起打出来
    info['win_text'] = sysenv.windows_text()
    info['win_ok'] = sysenv.windows_ok()
    info['mem_total_gb'] = sysenv.total_memory_gb()
    info['local_ai_allowed'] = sysenv.local_ai_allowed()
    # V11.82：签名 ID —— 售后拿到用户贴的这一行，就能判断「这是不是我们的包」。
    # 只报 ID（sha256 前 12 位），暗码本身不打印：打印出来就等于把它写进每一张截图。
    info['build'] = watermark.ID
    # V11.83：词库形态与密钥来源。售后三连问（「装的是加密版吗 / 密钥在哪 /
    # 找到没有」）看这两行就答完了。**只报来源，不报密钥本身。**
    try:
        import opendb
        info['db_kind'] = opendb.file_kind(main_db)
        key = opendb.dbkey.describe()
        info['db_key'] = key.get('source') or ('missing' if not key.get('present') else '?')
        info['db_driver'] = (opendb.describe().get('sqlcipher') or 'none')
    except Exception as e:                      # noqa: BLE001
        info['db_kind'] = 'error: %s' % e
    # V11.85：词库目录是怎么定下来的（哪一条候选命中 / 都没命中时给了谁）。
    # 售后最常问的一句就是「词库找不到」——这三行能直接回答「你车上到底装了没」。
    info['data_source'] = DATA_RESOLVE.get('source') or 'unresolved'
    info['data_candidates'] = ' | '.join(DATA_RESOLVE.get('candidates')
                                         or data_candidates())
    # V11.86：词库完整性对账。默认只比字节数（9 次 getsize，约 1 ms）；
    # `--deep` 才逐库算 sha256（4.56 GB 约 96 秒，所以每算完一个打一行进度）。
    # 判据是 `DATA_VERSION.json`（词库包带着它），没有清单时如实说「无法对账」。
    rep = datacheck.verify(paths.data_root(), deep=deep,
                           on_progress=(_deep_progress if deep else None))
    info['data_version'] = rep.get('data_version') or '-'
    info['data_integrity'] = datacheck.summarize(rep)
    info['data_total_bytes'] = rep.get('total_bytes') or 0
    info['data_db_present'] = '%d/%d' % (rep.get('present') or 0, rep.get('expected') or 0)
    for k in ('frozen', 'resource_root', 'data_root', 'user_dir', 'log_dir',
              'main_db', 'main_db_exists', 'main_db_bytes', 'data_root_inside_internal',
              'data_source', 'data_candidates',
              'data_version', 'data_integrity', 'data_db_present', 'data_total_bytes',
              'crash_log', 'win_text', 'win_ok', 'mem_total_gb', 'local_ai_allowed',
              'build', 'db_kind', 'db_key', 'db_driver'):
        print('%-26s %s' % (k, info[k]))
    # 明细只在有问题时打：正常安装不该看到 9 行噪声。
    detail = datacheck.detail_lines(rep)
    if detail:
        print('%-26s' % 'data_detail')
        for line in detail:
            print('  - %s' % line)
    print('%-26s %s' % ('DATA_DIR_OK',
                        'OK' if info['main_db_exists'] and not info['data_root_inside_internal']
                        else 'FAIL'))
    if not info['main_db_exists']:
        return 4
    # 词库「在、但短了一截」是最像程序坏了的一种失败（SQLite 只说 malformed）。
    # 退出码单独给一个，方便自动化区分「没装」与「装坏了」。
    if rep.get('truncated') or rep.get('missing'):
        return 6
    return 0


def _deep_progress(rel, done, total):
    """`--deep` 的进度行。4.56 GB 要 96 秒，中途一句话都不出会被当成卡死。"""
    print('  [%d/%d] sha256 %s' % (done, total, rel))


# ============================================================================

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = _parse_cli(argv)

    # V11.81：诊断开关 —— 主动抛一次，用来验证「钩子 → 写盘 → 弹窗」整条链路。
    # 必须放在最前面（连词库都不查）：它验的就是启动期死法有没有留下遗言。
    if opts['crash_test']:
        raise RuntimeError('--crash-test 主动抛出的异常（诊断用，不是程序坏了）')

    # V11.81：Win10 以下直接拒绝。与其装上一个「双击闪退」的包，不如当场说清楚。
    # `--selftest` **放行**：售后排查环境时最需要的恰恰是它。
    if not opts['selftest'] and not sysenv.windows_ok():
        _alert('系统版本过低',
               '本程序需要 Windows 10 或更高版本。\n\n'
               '当前系统：%s\n\n请升级系统后重试。' % sysenv.windows_text())
        return 5

    data_dir = apply_data_dir(opts.get('data_dir'))

    if opts['selftest']:
        print('data_dir(env)              %s' % data_dir)
        return selftest(deep=opts['deep'])

    main_db = find_main_db()
    if not os.path.isfile(main_db):
        # 提示里带上**所有**候选：MSIX 装法下程序目录在 WindowsApps（只读），
        # 只说「放到程序旁边的 data」会把人指到一个装不进去的地方。
        cands = DATA_RESOLVE.get('candidates') or data_candidates()
        _alert('词库未安装',
               '找不到词库。下列位置都没有 unified_db\\vocabulary.db：\n\n  %s\n\n'
               '请先安装 EtymologyRAG-Data（词库包），'
               '或把词库目录放到上面任意一个位置的 data 文件夹。'
               % '\n  '.join(cands))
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
    """构造传给 `web_api.main()` 的 argv（只去掉 launcher 自己的 6 个开关）。"""
    passthrough = []
    skip_next = False
    for a in argv:
        if skip_next:
            skip_next = False
            continue
        if a in ('--port', '--data-dir'):
            skip_next = True
            continue
        if a in ('--no-browser', '--selftest', '--crash-test', '--deep'):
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
        # V11.81：钩子已装时**只让 excepthook 弹一次窗**（它带日志绝对路径）。
        # 这里再弹一个「启动失败」就是两次窗口，用户点掉一个、另一个还在。
        if not crashlog.is_installed():
            import traceback
            _alert('启动失败', '启动时发生异常：\n\n%s' % traceback.format_exc()[-1200:])
        raise
