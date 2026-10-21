# -*- coding: utf-8 -*-
"""量测：把「用户目录」重定向到别处（模拟 MSIX 的 LocalCache 重定向）之后，
程序还能不能正常工作、会不会往**只读的词库目录**里写东西。

## 为什么需要

MSIX 装的程序在 `C:\\Program Files\\WindowsApps\\…`（**只读**），而打包应用对
`%LOCALAPPDATA%` 的写入会被系统**重定向**到
`%LOCALAPPDATA%\\Packages\\<包族名>\\LocalCache\\Local\\…`。这两个事实合起来要求：

1. 所有**可写**数据（单词本 / 翻译记忆 / ai.json / consent / 日志）必须只认 `user_dir()`，
   且 `user_dir()` 必须能被整体改道；
2. 词库目录**一个字节都不许写**（否则 MSIX 下每次都会失败，或悄悄写到别处）。

这个脚本用「把 `ETYMOLOGY_USER_DIR` 指到一个 LocalCache 形状的临时目录」来检验第 1 条，
用「跑完整查询会话前后对比 `data/` 里 9 个库的 mtime + 大小」来检验第 2 条。
它**不是** MSIX 真装：真装那条只能装完再看（见 `docs/MSIX_BUILD_GUIDE.md` §7）。

## 用法

    ./venv_rag/Scripts/python.exe tests/measure_sandbox_paths.py
    ./venv_rag/Scripts/python.exe tests/measure_sandbox_paths.py --exe build\\windows\\_out\\EtymologyRAG\\EtymologyRAG.exe
    ./venv_rag/Scripts/python.exe tests/measure_sandbox_paths.py --port 5133
"""
from __future__ import print_function

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
DBS = ('unified_db/vocabulary.db', 'ecdict.db', 'collocations.db', 'word_family.db',
       'oewn.db', 'wordfreq.db', 'cmudict.db', 'polarity.db', 'degree_scale.db')

PASS, FAIL = [], []


def ok(cond, name, note=''):
    (PASS if cond else FAIL).append(name)
    print('  %s %s%s' % ('PASS' if cond else 'FAIL', name, ('  —— ' + note) if note else ''))


def snapshot(paths):
    """→ {rel: (size, mtime_ns)}：只 stat，不读内容（4.5 GB 读一遍毫无必要）。"""
    out = {}
    for rel in paths:
        p = os.path.join(DATA, rel.replace('/', os.sep))
        if os.path.isfile(p):
            st = os.stat(p)
            out[rel] = (st.st_size, st.st_mtime_ns)
    return out


def list_tree(root):
    found = []
    for dp, _dns, fns in os.walk(root):
        for f in fns:
            p = os.path.join(dp, f)
            found.append((os.path.relpath(p, root), os.path.getsize(p)))
    return sorted(found)


def http_get(url, timeout=5):
    req = urllib.request.Request(url)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 绕开本机代理
    with opener.open(req, timeout=timeout) as r:
        return r.status, r.read()


def wait_ready(port, timeout=40.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            st, _ = http_get('http://127.0.0.1:%d/' % port, timeout=2)
            if st == 200:
                return True
        except Exception:
            time.sleep(0.3)
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description='模拟 MSIX 用户目录重定向 + 词库只读')
    ap.add_argument('--exe', default=os.path.join(ROOT, 'build', 'windows', '_out',
                                                  'EtymologyRAG', 'EtymologyRAG.exe'))
    ap.add_argument('--port', type=int, default=5133)
    ap.add_argument('--keep', action='store_true', help='保留临时目录（排查用）')
    args = ap.parse_args(argv)

    exe = os.path.abspath(args.exe)
    if not os.path.isfile(exe):
        print('找不到 %s —— 先打包（build/windows/build_app.py）' % exe)
        return 2
    missing = [r for r in DBS if not os.path.isfile(os.path.join(DATA, r.replace('/', os.sep)))]
    if missing:
        print('词库不全，缺：%s' % ', '.join(missing))
        return 2

    tmp = tempfile.mkdtemp(prefix='sandbox_paths_')
    # MSIX 虚拟化后的形状：Packages\<包族>\LocalCache\Local\<应用名>
    user_dir = os.path.join(tmp, 'Packages', 'EtymologyRAG.Desktop_abc123', 'LocalCache',
                            'Local', 'EtymologyRAG')
    os.makedirs(user_dir)

    print('=== 夹具 ===')
    print('  程序      %s' % exe)
    print('  用户目录  %s' % user_dir)
    print('  词库目录  %s（应当一次写入都没有）' % DATA)

    before = snapshot(DBS)
    env = dict(os.environ)
    env['ETYMOLOGY_USER_DIR'] = user_dir
    env['ETYMOLOGY_DATA_DIR'] = DATA
    env.pop('PYTHONPATH', None)

    print('\n=== 启动（--no-browser，只看服务）===')
    t0 = time.time()
    proc = subprocess.Popen([exe, '--no-browser', '--port', str(args.port)],
                            env=env, cwd=tmp,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ready = wait_ready(args.port)
        ok(ready, '§1 重定向用户目录后服务正常起来', '%.1f 秒' % (time.time() - t0))
        if not ready:
            log = os.path.join(user_dir, 'logs', 'console.log')
            if os.path.isfile(log):
                print('    日志尾巴：')
                for line in open(log, encoding='utf-8', errors='replace').readlines()[-15:]:
                    print('      ' + line.rstrip())
            return 1

        print('\n=== 查询（走真实词库）===')
        st, body = http_get('http://127.0.0.1:%d/api/word/biology' % args.port, timeout=20)
        ok(st == 200, '§2 /api/word/biology 返回 200', 'HTTP %d / %d 字节' % (st, len(body)))
        try:
            payload = json.loads(body.decode('utf-8'))
            has_word = bool(payload.get('word') or payload.get('entries'))
            ok(has_word, '§3 响应里真的有词条内容（不是空壳）',
               '字段 %s' % ', '.join(sorted(payload.keys())[:6]))
        except Exception as e:                                  # noqa: BLE001
            ok(False, '§3 响应能解析成 JSON', repr(e)[:60])

        st2, body2 = http_get('http://127.0.0.1:%d/api/data-status' % args.port, timeout=20)
        try:
            ds = json.loads(body2.decode('utf-8'))
            summary = ds.get('summary') or ds.get('integrity') or ds
            ok(st2 == 200, '§4 /api/data-status 可用（售后第一问）',
               json.dumps(summary, ensure_ascii=False)[:110])
        except Exception as e:                                  # noqa: BLE001
            ok(False, '§4 /api/data-status 可用', repr(e)[:60])

        print('\n=== 可写数据落在哪 ===')
        time.sleep(0.5)
        files = list_tree(user_dir)
        ok(bool(files), '§5 用户目录里确实产生了文件', '%d 个' % len(files))
        for rel, size in files[:12]:
            print('    %-42s %d B' % (rel, size))
        # 注意：`console.log` 只在 sys.stdout 为 None 时才有（从开始菜单/资源管理器启动，
        # 没有继承任何控制台句柄）。这里用 subprocess 起、给了 DEVNULL，流不为 None，
        # 所以走的是 Flask 的 app_*.log。判据只能是「日志在 user_dir/logs 里」。
        logs = os.path.join(user_dir, 'logs')
        log_files = sorted(os.listdir(logs)) if os.path.isdir(logs) else []
        ok(bool(log_files), '§6 日志落在 user_dir/logs（不是程序目录）',
           ', '.join(log_files[:4]))
        stray = [f for f in files if f[0].startswith('..')]
        ok(not stray, '§7 没有文件跑到 user_dir 外面', ', '.join(s for s, _ in stray[:3]))

        print('\n=== 只绑本机（必须在进程还活着的时候查）===')
        out = subprocess.run(['netstat', '-ano'], capture_output=True, text=True,
                             errors='replace')
        lines = [l for l in out.stdout.splitlines()
                 if ':%d' % args.port in l and 'LISTEN' in l.upper()]
        ok(bool(lines), '§9 找到监听套接字', lines[0].strip()[:70] if lines else '没见过端口')
        if lines:
            ok('127.0.0.1:%d' % args.port in lines[0],
               '§10 只监听 127.0.0.1（不触发防火墙弹窗）', lines[0].strip()[:70])
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    print('\n=== 词库有没有被写（9 个库的 mtime + 大小）===')
    time.sleep(0.8)
    after = snapshot(DBS)
    changed = [k for k in before if before[k] != after.get(k)]
    ok(not changed, '§8 查询会话没往 data/ 写任何东西',
       '、'.join(changed[:3]) if changed else '9/9 未变')

    if not args.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print('\n临时目录保留：%s' % tmp)

    print('\n' + '=' * 60)
    print('沙盒路径模拟：PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
