#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_falsify_v1191.py —— V11.91「词库进包」守卫的假绿检验

判据（与 `_v1186` … `_v1190` 一致）：
  · 每个变异必须让 `check_msix.py` **退出码非 0**，且红的行里出现预期断言编号；
  · 跑完必须**还原**（逐字节比）并复跑一次基线。

八个变异 —— 每一个都对应「这条断言如果不存在，会漏掉哪种真事故」：

  A  `data_files()` 改回 `os.walk(词库目录)`（会连 sources/ 12 GB、*.bak 一起打进包）
  B  落点改到 `_internal\\data`（打包/签名/安装全成功，用户点开报「请装词库包」）
  C  文件名去掉 `-withdata`（同版本下 18 MB 与 900 MB 两个包名字一样）
  D  precheck 的词库判定退回裸 `data/`（`EtymologyRAG/data/...` 一个都认不出）
  E  `--with-data` 时放行 `vocab_user.db`（单词本写进只读目录，用户一存词就崩）
  F  删掉「声明了 --with-data 但包里没有词库」这条闸（发出去的是个点不开的包）
  G  清单与磁盘字节数不符也照打（包会自证一个错误的 data_version）
  H  清单里允许 `../`（能借清单把任意文件塞进包）

用法：
    ./venv_rag/Scripts/python.exe tests/_falsify_v1191.py

⚠️ 一条一条跑：脚本被信号杀在半路会留下「已改坏、未还原」的源码
（V11.75 真发生过）。本脚本用 `_emergency_restore` 接管 SIGINT/SIGTERM。
"""
from __future__ import annotations

import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

GUARD = os.path.join(ROOT, 'tests', 'check_msix.py')
MAKE = os.path.join(ROOT, 'build', 'windows', 'make_msix.py')

_BACKUP = {}
HITS = []
MISSES = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new, count=1):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding='utf-8', newline='') as fh:
        s = fh.read()
    n = s.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s.replace(old, new))


def restore_all():
    for p, blob in list(_BACKUP.items()):
        with io.open(p, 'wb') as fh:
            fh.write(blob)
        assert read_bytes(p) == blob, '还原失败：%s' % p
    _BACKUP.clear()


def _emergency_restore(signum, frame):
    try:
        restore_all()
        print('\n[信号 %s] 已还原所有改动' % signum)
    finally:
        os._exit(130)


for _sig in (signal.SIGINT, getattr(signal, 'SIGTERM', None)):
    if _sig is not None:
        try:
            signal.signal(_sig, _emergency_restore)
        except (ValueError, OSError):
            pass


# ⚠️ make_msix.py 是 **CRLF**：多行锚点必须带 \r\n，否则命中 0 次
#    （V11.90 的变异 C 就是这么空转的）。

def mut_a():
    """按目录遍历词库 —— 这条线唯一的失控方式。"""
    replace_text(MAKE,
                 '    _ver, items = read_data_manifest(data_dir)',
                 '    _ver, items = read_data_manifest(data_dir)\n'
                 '    for _f, _r in os.walk(data_dir):\n        pass')


def mut_b():
    """落点改到 _internal\\data：能打包、能签名、能装，就是找不到。"""
    replace_text(MAKE,
                 "os.path.join(STAGE, app_prefix, DATA_HEAD, *rel.split('/'))",
                 "os.path.join(STAGE, app_prefix, '_internal', DATA_HEAD, *rel.split('/'))")


def mut_c():
    """去掉内容标签：两种体积差 50 倍的包同名。"""
    replace_text(MAKE, "('-withdata' if args.with_data else '')", "''")


def mut_d():
    """precheck 的词库判定退回裸 data/（V11.91 第一版就是这个 bug）。"""
    replace_text(MAKE,
                 "    data_prefix = (app_prefix.replace('\\\\', '/').strip('/') + '/' "
                 "+ DATA_HEAD + '/').lower()",
                 "    data_prefix = DATA_HEAD + '/'")


def mut_e():
    """--with-data 时连可写库也放行。"""
    replace_text(MAKE,
                 '        if os.path.basename(rel) in FORBIDDEN:',
                 '        if os.path.basename(rel) in FORBIDDEN and not in_data:')


def mut_f():
    """删掉「声明了词库但包里没有」这条闸（两行锚点，避开另外两处 if with_data:）。"""
    replace_text(MAKE,
                 '    if with_data:\r\n        main_db = os.path.join(',
                 '    if False:\r\n        main_db = os.path.join(')


def mut_g():
    """清单与磁盘不符也照打。"""
    replace_text(MAKE,
                 '        if want_size and got != want_size:',
                 '        if False and want_size and got != want_size:')


def mut_h():
    """清单里允许 ../。"""
    replace_text(MAKE,
                 "        if os.path.isabs(rel) or rel.startswith('..'):",
                 '        if False:')


MUTATIONS = [
    ('A', 'data_files 改回 os.walk(词库目录)', mut_a, ('§4.17',)),
    ('B', '落点改到 _internal\\data', mut_b, ('§4.20', '§4.25')),
    ('C', '文件名去掉 -withdata', mut_c, ('§4.22',)),
    ('D', '词库判定退回裸 data/', mut_d, ('§4.21', '§4.29')),
    ('E', '--with-data 时放行 vocab_user.db', mut_e, ('§4.31',)),
    ('F', '删掉「声明了却没词库」的闸', mut_f, ('§4.30',)),
    ('G', '清单字节数不符也照打', mut_g, ('§4.32',)),
    ('H', '清单允许 ../', mut_h, ('§4.33',)),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=900)
    out = (r.stdout or b'').decode('utf-8', 'replace')
    return r.returncode, out


def main():
    rc, out = run_guard()
    tail = [l for l in out.splitlines() if l.startswith('PASS ')]
    print('基线：rc=%d  %s' % (rc, tail[-1:]))
    if rc != 0:
        print('!! 基线就是红的，先修好再谈假绿检验')
        for l in out.splitlines():
            if l.strip().startswith('✗'):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('FAIL ')]
            hit = [e for e in expects if any(e in l for l in red)]
            if rc != 0 and hit:
                HITS.append(name)
                print('%s\n    rc=%d  命中 %s' % (line, rc, hit))
            else:
                MISSES.append(name)
                print('%s\n    !! rc=%d 期望 %s，实际红：%s'
                      % (line, rc, list(expects), red[:3]))
            for l in red[:2]:
                print('    %s' % l[:110])
        except Exception as e:                  # noqa: BLE001
            MISSES.append(name)
            print('%s\n    !! 变异本身出错：%s: %s'
                  % (line, type(e).__name__, str(e)[:120]))
        finally:
            restore_all()

    rc2, out2 = run_guard()
    tail2 = [l for l in out2.splitlines() if l.startswith('PASS ')]
    print('\n还原后：rc=%d  %s' % (rc2, tail2[-1:]))
    print('=' * 74)
    print('变异 %d 个：命中 %d，未命中 %d' % (len(MUTATIONS), len(HITS), len(MISSES)))
    print('=' * 74)
    return 0 if (rc2 == 0 and not MISSES) else 1


if __name__ == '__main__':
    sys.exit(main())
