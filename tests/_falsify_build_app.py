# -*- coding: utf-8 -*-
"""假绿检验：`build/windows/build_app.py` 的产物体检**真会红**。

为什么需要：这条断言（`_internal` 里不许有 `ucrtbase.dll`）是 V11.90 那次
「包莫名其妙多了 711 KB / 40 个文件」唯一能自动发现的地方。如果它其实恒绿，
下次 PATH 再被污染时，产物会照样「体检通过」。

判据（全部用临时夹具，**不碰真实产物、不改源码**）：

1. 干净夹具 → PASS（证明不是恒红）
2. `_internal/ucrtbase.dll` → FAIL 且点名 ucrtbase
3. `_internal/api-ms-win-crt-*.dll` → FAIL（转发器同罪）
4. 缺 `frontend/vue_latest/index.html` → FAIL 且点名 frontend
5. 产物 mtime 早于开始时间 → FAIL 且点名 mtime（COLLECT 被拦的典型症状）

用法：

    ./venv_rag/Scripts/python.exe tests/_falsify_build_app.py
"""
from __future__ import print_function

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build', 'windows'))

import build_app                                            # noqa: E402

PASS, FAIL = [], []


def ok(cond, name, note=''):
    (PASS if cond else FAIL).append(name)
    print('  %s %s%s' % ('PASS' if cond else 'FAIL', name, ('  —— ' + note) if note else ''))


def make_fixture(exe=True, internal=True, frontend=True, poison=(), stamp=None):
    """搭一个最小的 onedir 夹具 → 目录路径。"""
    d = tempfile.mkdtemp(prefix='falsify_build_app_')
    app = os.path.join(d, 'EtymologyRAG')
    os.makedirs(os.path.join(app, '_internal'))
    if exe:
        open(os.path.join(app, 'EtymologyRAG.exe'), 'wb').close()
    if frontend:
        fe = os.path.join(app, '_internal', 'frontend', 'vue_latest')
        os.makedirs(fe)
        open(os.path.join(fe, 'index.html'), 'wb').close()
    for name in poison:
        open(os.path.join(app, '_internal', name), 'wb').close()
    if stamp is not None:
        os.utime(os.path.join(app, 'EtymologyRAG.exe'), (stamp, stamp))
    return app


def main():
    print('=== 1. 干净夹具 → 必须 PASS（防恒红）===')
    d = make_fixture()
    good, _ = build_app.health_check(d, quiet=True)
    ok(good is True, '§1 干净夹具体检通过')
    shutil.rmtree(d, ignore_errors=True)

    print('\n=== 2. PATH 污染 → 必须 FAIL 且点名 ucrtbase ===')
    d = make_fixture(poison=('ucrtbase.dll',))
    good, lines = build_app.health_check(d, quiet=True)
    hit = [l for l in lines if 'ucrtbase' in l and l.startswith('FAIL')]
    ok(good is False, '§2.1 有 ucrtbase.dll 时体检判红')
    ok(bool(hit), '§2.2 红行点名 ucrtbase', hit[0][:60] if hit else '没有红行')
    shutil.rmtree(d, ignore_errors=True)

    print('\n=== 3. CRT 转发器同罪 ===')
    d = make_fixture(poison=('api-ms-win-crt-runtime-l1-1-0.dll',))
    good, lines = build_app.health_check(d, quiet=True)
    ok(good is False, '§3 api-ms-win-crt-* 也被判红')
    shutil.rmtree(d, ignore_errors=True)

    print('\n=== 4. 前端资源缺失 → 必须 FAIL ===')
    d = make_fixture(frontend=False)
    good, lines = build_app.health_check(d, quiet=True)
    hit = [l for l in lines if 'frontend' in l and l.startswith('FAIL')]
    ok(good is False, '§4.1 缺 index.html 判红')
    ok(bool(hit), '§4.2 红行点名 frontend', hit[0][:60] if hit else '没有红行')
    shutil.rmtree(d, ignore_errors=True)

    print('\n=== 5. 产物比开始时间还老 → 必须 FAIL（COLLECT 被拦）===')
    d = make_fixture(stamp=time.time() - 3600)
    good, lines = build_app.health_check(d, started_at=time.time(), quiet=True)
    hit = [l for l in lines if 'mtime' in l and l.startswith('FAIL')]
    ok(good is False, '§5.1 旧产物判红')
    ok(bool(hit), '§5.2 红行点名 mtime', hit[0][:60] if hit else '没有红行')
    shutil.rmtree(d, ignore_errors=True)

    print('\n=== 6. PATH 消毒认得 Windows Performance Toolkit ===')
    saved = os.environ.get('PATH', '')
    try:
        fake = tempfile.mkdtemp(prefix='fake_wpt_')
        open(os.path.join(fake, 'ucrtbase.dll'), 'wb').close()
        os.environ['PATH'] = os.pathsep.join([fake, saved])
        hits = [p for p, _why in build_app.find_poison()]
        ok(any(os.path.normcase(p) == os.path.normcase(fake) for p in hits),
           '§6.1 含 ucrtbase.dll 的目录被认出', '命中 %d 个' % len(hits))
        dropped = build_app.sanitize_path(verbose=False)
        ok(any(os.path.normcase(d) == os.path.normcase(fake) for d, _ in dropped),
           '§6.2 sanitize_path 真的把它从 PATH 里剔了')
        ok(os.path.normcase(fake) not in
           [os.path.normcase(p) for p in os.environ['PATH'].split(os.pathsep)],
           '§6.3 剔完之后 PATH 里没有它了')

        # §6.4 回归：真实的污染源在 PATH 里是带尾随反斜杠的
        #      （`F:\Windows Performance Toolkit\`）。第一版 find_poison 存原始字符串、
        #      sanitize 用 normcase(abspath()) 查表 → 对不上 → 「剔了 0 个」，
        #      而 PyInstaller 照样从那里抓走 14 个 api-ms-win-crt-*（154 文件 / 37.1 MB）。
        os.environ['PATH'] = os.pathsep.join([fake + os.sep, saved])
        dropped = build_app.sanitize_path(verbose=False)
        ok(any(os.path.normcase(d.rstrip('\\/')) == os.path.normcase(fake)
               for d, _ in dropped),
           '§6.4 PATH 条目带尾随分隔符时也剔得掉', '剔除 %d 个' % len(dropped))
        ok(os.path.normcase(fake) not in
           [os.path.normcase(p.rstrip('\\/')) for p in os.environ['PATH'].split(os.pathsep)],
           '§6.5 带尾随分隔符的那条确实从 PATH 里消失了')
        shutil.rmtree(fake, ignore_errors=True)
    finally:
        os.environ['PATH'] = saved

    print('\n' + '=' * 60)
    print('假绿检验：PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
