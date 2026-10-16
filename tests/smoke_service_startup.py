#!/usr/bin/env python3
"""
smoke_service_startup.py —— 服务启动冒烟测试（V11.16）

为什么需要它
------------
P1「服务启动即崩」的验收标准就是一句话：**按文档命令能把服务起起来**。
所以这个测试不看代码，只做一件事 —— 真的把服务启动一次，然后检查：

1. 进程活着，并且 HTTP 能应答
2. 启动日志里「分类槽规则: 已加载」（V11.15 补 rules/ 路径后应成立）
3. 启动日志里「已加载形态变化规则：N 个分类槽」（P1 的案发行，必须真的执行过）
4. 启动日志里「词族: ...（已建索引）」
5. 日志是合法 UTF-8，且**没有** UnicodeEncodeError

关键点：子进程的 stdout/stderr 指向**真实文件**，并且清掉 PYTHONIOENCODING、
关掉 UTF-8 模式。这样才等价于用户实际场景
（`python web_api.py > server.log`、后台任务、CI），也才能暴露 P1 那类编码缺陷。

用法：
    & f:/etymology-rag/venv_rag/Scripts/python.exe tests/smoke_service_startup.py
退出码：0 = 通过或跳过（缺主库时跳过）；1 = 失败
"""

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.join(ROOT, 'web_service')
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
PY = sys.executable

READY_TIMEOUT = 90     # 秒，等 HTTP 就绪
POLL_INTERVAL = 1.0


def free_port():
    """向系统要一个空闲端口（bind 0 再释放）。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def declared_version():
    """从 web_api.py 源码里读出 API_VERSION，避免测试里再硬编码一份版本号。"""
    with open(os.path.join(WS, 'web_api.py'), encoding='utf-8') as f:
        m = re.search(r"API_VERSION\s*=\s*'([^']+)'", f.read())
    return m.group(1) if m else '?'


def main():
    print('=' * 70)
    print('服务启动冒烟测试（V11.16 / P1 验收）')
    print('=' * 70)

    problems = []

    if not os.path.exists(DB):
        print('主库不存在，跳过：%s' % DB)
        print('\n结果：跳过（缺主库，属正常情况）')
        return 0

    port = free_port()
    tmpdir = tempfile.mkdtemp(prefix='wb_smoke_')
    log_path = os.path.join(tmpdir, 'service.log')

    env = dict(os.environ)
    # 复现真实环境：清掉 UTF-8 强制变量，让 Python 退回 locale 编码
    env.pop('PYTHONIOENCODING', None)
    env['PYTHONUTF8'] = '0'
    # 日志行要及时落盘，否则进程被 kill 时缓冲区内容丢失
    env['PYTHONUNBUFFERED'] = '1'

    cmd = [PY, 'web_api.py',
           '--db', DB,
           '--port', str(port),
           '--user-db', 'off',            # 不碰用户真实单词本库
           '--family-db', FAMILY_DB]

    print('Python  : %s' % PY)
    print('命令    : %s' % ' '.join(cmd[1:]))
    print('端口    : %d' % port)
    print('日志    : %s' % log_path)
    print('版本    : %s（源码声明）' % declared_version())
    print('-' * 70)

    proc = None
    with open(log_path, 'wb') as logf:
        proc = subprocess.Popen(cmd, cwd=WS, stdout=logf, stderr=subprocess.STDOUT, env=env)

        # ---- 等 HTTP 就绪 ----
        url = 'http://127.0.0.1:%d/api/stats' % port
        ready = False
        payload = None
        deadline = time.time() + READY_TIMEOUT
        while time.time() < deadline:
            if proc.poll() is not None:
                print('进程已退出，退出码 = %s（应为"未退出"）' % proc.returncode)
                break
            try:
                with urllib.request.urlopen(url, timeout=3) as resp:
                    payload = resp.read().decode('utf-8')
                    ready = True
                    break
            except Exception:
                time.sleep(POLL_INTERVAL)

    alive = proc.poll() is None
    print('HTTP 就绪 : %s' % ('是' if ready else '否'))
    if ready and payload:
        m = re.search(r'"version"\s*:\s*"([^"]+)"', payload)
        print('接口版本  : %s' % (m.group(1) if m else '?'))
    print('进程存活  : %s' % ('是' if alive else '否（退出码 %s）' % proc.returncode))

    # ---- 检查日志 ----
    raw = open(log_path, 'rb').read()
    try:
        log_text = raw.decode('utf-8')
        utf8_ok = True
    except UnicodeDecodeError as e:
        log_text = raw.decode('utf-8', errors='replace')
        utf8_ok = False
        print('日志解码  : 失败 -> %s' % e)

    print('\n--- 启动日志关键行 ---')
    for key in ['分类槽规则', '已加载形态变化规则', '词族:', 'AI 智能问答功能']:
        for line in log_text.splitlines():
            if key in line:
                print('  %s' % line.strip())
                break
    print('-' * 70)

    # ---- 判定 ----
    if not ready:
        problems.append('服务在 %d 秒内没有就绪' % READY_TIMEOUT)
    if not alive:
        problems.append('服务进程退出了（退出码 %s）—— "启动即崩"' % proc.returncode)
    if 'UnicodeEncodeError' in log_text:
        problems.append('日志里出现 UnicodeEncodeError')
    if not utf8_ok:
        problems.append('日志不是合法 UTF-8')
    if '分类槽规则: 已加载' not in log_text:
        problems.append('启动日志缺「分类槽规则: 已加载」')
    if '已加载形态变化规则' not in log_text:
        problems.append('启动日志缺「已加载形态变化规则」（P1 案发行未执行）')
    if '词族:' not in log_text:
        problems.append('启动日志缺「词族: ...」')

    # ---- 收尾：务必关掉自己起的进程 ----
    if alive:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
        print('\n已关闭测试服务进程（pid=%s）' % proc.pid)

    print('\n' + '=' * 70)
    if problems:
        print('结果：失败（%d 项）' % len(problems))
        for p in problems:
            print('  - %s' % p)
        print('=' * 70)
        return 1

    print('结果：通过 —— 服务按文档命令可正常启动，日志为可读 UTF-8')
    print('=' * 70)
    return 0


if __name__ == '__main__':
    sys.exit(main())
