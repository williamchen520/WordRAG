# -*- coding: utf-8 -*-
"""一键冻结：剔 PATH 污染 → 让位旧产物 → PyInstaller → 产物体检（唯一出口）。

## 为什么需要这个文件

V11.90 打包时出了一次事故，两种原因都不会报错、只会让产物**悄悄变形**：

1. **PyInstaller 顺着 `PATH` 解析 DLL 依赖。** 本机 `PATH` 上有
   `F:\\Windows Performance Toolkit`，那里有一份 `ucrtbase.dll`。PyInstaller 认为它
   「不是系统 DLL」→ 连同 39 个 `api-ms-win-crt-*.dll` 转发器一起塞进 `_internal`。
   后果两层：**不可复现**（同一个 commit，换台机器产物就不同）；**有运行时风险**
   （`_internal` 在冻结程序的 DLL 搜索路径上，这份外来 CRT 会顶掉系统自带的那个）。
   `check_runtime_deps` 抓不到它 —— 两次产物都是 16/0，因为没有「缺」依赖，只是多了东西。

2. **PyInstaller 的 COLLECT 会被编辑器的 bulk-delete 守卫拦下。** 日志照样写
   `Build complete`，`_out` 里却还是上一次的产物。只看日志 = 以为打成功了。

所以这个脚本把三件事固化成一条命令：**先消毒 `PATH`，先把旧产物改名让位，
打完立刻体检**（含「`_internal` 里不许有 `ucrtbase.dll`」这条硬断言）。

## 用法（在仓库任意目录都行，路径按脚本位置算）

    # 完整冻结（会自动把旧的 _out\\EtymologyRAG 改名到 _work\\old_EtymologyRAG_<ver>_<ts>）
    ./venv_rag/Scripts/python.exe build/windows/build_app.py

    # 只体检现有产物，不打包（改完守卫/换机器时先跑这个）
    ./venv_rag/Scripts/python.exe build/windows/build_app.py --check-only

    # 体检一个**别的**目录（假绿检验用：夹具里塞一个 ucrtbase.dll 应当判红）
    ./venv_rag/Scripts/python.exe build/windows/build_app.py --check-only --dist some\\dir

打完接着出包（两步是分开的，包的种类由 make_msix 决定）：

    ./venv_rag/Scripts/python.exe build/windows/make_msix.py --dev-cert
    ./venv_rag/Scripts/python.exe build/windows/make_msix.py --dev-cert --with-data   # 词库进包

## 边界

- **旧产物只改名、不删除**（`_work/old_EtymologyRAG_*`）。删掉就没法做「这一版和上一版
  差在哪」的对比；而且改名是可逆的，删不是。
- 体检**只断言两件确定的事**：产物是这一次打出来的（mtime）、`_internal` 里没有
  被 `PATH` 抓进来的 CRT。文件数与总字节只打印不判定 —— 它们会随版本正常变化，
  写死就变成「每版都要改的常量」。
"""
from __future__ import print_function

import argparse
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))            # build/windows
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))        # 仓库根
DIST = os.path.join(HERE, '_out', 'EtymologyRAG')
WORK = os.path.join(HERE, '_work')

# `PATH` 里出现这些文件名的目录 = 污染源（PyInstaller 会把它们当「非系统 DLL」打进包）
POISON_FILES = ('ucrtbase.dll',)
# 名字里带这些字样的目录，无论有没有 ucrtbase 都剔掉（历史上真踩过的）
POISON_TAGS = ('Windows Performance Toolkit',)
# 体检时 `_internal` 里**不许出现**的东西
FORBIDDEN_IN_INTERNAL = (r'^ucrtbase\.dll$', r'^api-ms-win-crt-.*\.dll$')


# ============================================================================
# 1. PATH 消毒
# ============================================================================
def _system_root():
    return os.path.normcase(os.environ.get('SystemRoot') or r'C:\Windows')


def _is_system_dir(path):
    """System32 / SysWOW64 / Windows 本身是 CRT 的**合法**来源，不能剔。"""
    p = os.path.normcase(os.path.abspath(path))
    root = _system_root()
    return p == root or p.startswith(root + os.sep)


def _norm_dir(path):
    """比较用的规范形式。

    ⚠️ 两处必须用**同一个**函数：第一版 `find_poison()` 存的是 `PATH` 里的原始字符串，
    `sanitize_path()` 却用 `normcase(abspath(p))` 去查表 —— 只要 `PATH` 那条带尾随
    反斜杠或大小写不同，就对不上，「找到了却剔不掉」，而日志会打印「剔除 0 个」。
    实测被抓到：重建后 `_internal` 多了 14 个 `api-ms-win-crt-*`（154 文件 / 37.1 MB
    vs 干净的 114 文件 / 35.1 MB）。
    """
    try:
        return os.path.normcase(os.path.abspath(path))
    except (OSError, ValueError):
        return os.path.normcase(path)


def poison_map():
    """→ {规范路径: (原始路径, 原因)}：`PATH` 上会污染打包的目录。"""
    hits = {}
    for p in os.environ.get('PATH', '').split(os.pathsep):
        if not p or not os.path.isdir(p):
            continue
        if _is_system_dir(p):
            continue
        low = p.lower()
        tagged = [t for t in POISON_TAGS if t.lower() in low]
        if tagged:
            hits[_norm_dir(p)] = (p, '命中已知污染源 %r' % tagged[0])
            continue
        for name in POISON_FILES:
            if os.path.exists(os.path.join(p, name)):
                hits[_norm_dir(p)] = (p, '目录里有 %s（会被当成非系统 DLL 打进包）' % name)
                break
    return hits


def find_poison():
    """→ [(原始路径, 原因)]：给日志和假绿检验用。"""
    return list(poison_map().values())


def sanitize_path(verbose=True):
    """剔掉污染目录，返回剔掉的列表。**只影响本进程的子进程环境**，不改机器设置。"""
    keep, dropped = [], []
    poison = poison_map()
    for p in os.environ.get('PATH', '').split(os.pathsep):
        if not p:
            continue
        key = _norm_dir(p) if os.path.isdir(p) else os.path.normcase(p)
        if key in poison:
            dropped.append(poison[key])
        else:
            keep.append(p)
    os.environ['PATH'] = os.pathsep.join(keep)
    if verbose:
        print('[build] PATH 条目 %d 个，剔除 %d 个' % (len(keep), len(dropped)))
        for p, why in dropped:
            print('        剔除 %s  （%s）' % (p, why))
        if not dropped:
            print('        （没有命中，这台机器的 PATH 是干净的）')
    return dropped


# ============================================================================
# 2. 旧产物让位（COLLECT 会被 bulk-delete 守卫拦，先改名最省事）
# ============================================================================
def read_app_version():
    """`APP_VERSION` 的唯一来源是 `app.js`（与 .spec / make_msix 同一条规则）。"""
    appjs = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
    with open(appjs, encoding='utf-8', errors='replace') as fp:
        m = re.search(r"APP_VERSION\s*=\s*['\"](V[\d.]+)", fp.read())
    if not m:
        raise SystemExit('[build] 在 app.js 里读不到 APP_VERSION，拒绝打包')
    return m.group(1)


def retire_old_dist(dist):
    """把上一次的产物**改名**到 `_work/old_EtymologyRAG_<ver>_<ts>`。→ 新路径 或 None。"""
    if not os.path.isdir(dist):
        return None
    if not os.path.isdir(WORK):
        os.makedirs(WORK)
    stamp = time.strftime('%H%M%S')
    try:
        ver = read_app_version()
    except SystemExit:
        ver = 'unknown'
    target = os.path.join(WORK, 'old_EtymologyRAG_%s_%s' % (ver, stamp))
    os.rename(dist, target)
    print('[build] 旧产物已让位 → %s' % os.path.relpath(target, ROOT))
    print('        （只改名不删除：删了就没法对比上一版差在哪）')
    return target


# ============================================================================
# 3. 产物体检
# ============================================================================
def _short(path):
    """打印用路径：同一盘给相对路径，跨盘给绝对路径（`relpath` 跨盘会抛 ValueError）。"""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return os.path.abspath(path)


def health_check(dist, started_at=None, quiet=False):
    """→ (ok, lines)。只断言确定的两件事：新鲜、无 PATH 污染。"""
    lines, fails = [], []

    def say(tag, text):
        lines.append('%s %s' % (tag, text))
        if not quiet:
            print('%s %s' % (tag, text))

    exe = os.path.join(dist, 'EtymologyRAG.exe')
    internal = os.path.join(dist, '_internal')
    if not os.path.isfile(exe):
        say('FAIL', '找不到 %s —— 打包没产出，或 --dist 指错了' % _short(exe))
        return False, lines
    say('PASS', '主程序存在：%s' % _short(exe))
    if not os.path.isdir(internal):
        say('FAIL', '找不到 _internal/ —— onedir 产物不完整')
        return False, lines

    # ① 新鲜度：mtime 早于开始时间 = 这次没真打（COLLECT 被拦的典型症状）
    if started_at is not None:
        mtime = os.path.getmtime(exe)
        age = started_at - mtime
        if age > 5:
            say('FAIL', '产物 mtime 比这次打包开始还早 %.0f 秒 —— PyInstaller 没真正覆盖产物'
                       '（看日志有没有 SAFE_DELETE_BULK_CONFIRM_REQUIRED）' % age)
            fails.append('stale')
        else:
            say('PASS', '产物是这次打出来的（mtime 差 %.1f 秒）' % (-age))

    # ② PATH 污染：`_internal` 里出现 CRT 私有副本 = 换台机器打出来就是另一个包
    poisoned = []
    for name in sorted(os.listdir(internal)):
        for pat in FORBIDDEN_IN_INTERNAL:
            if re.match(pat, name):
                poisoned.append(name)
    if poisoned:
        say('FAIL', '_internal 里有 %d 个本不该进包的 CRT 文件：%s'
                   % (len(poisoned), ', '.join(poisoned[:5])))
        say('     ', '→ 先看上面 [build] 那几行「剔除」：剔了 0 个却仍出现 = 污染源没被认出'
                     '（查 find_poison 的判据）；剔了却仍出现 = .spec 的 datas/binaries 里写死了')
        fails.append('poisoned')
    else:
        say('PASS', '_internal 里没有 ucrtbase / api-ms-win-crt-*（PATH 干净）')

    # ③ 规模：只打印，不判定（正常随版本变化，写死 = 每版都要改的常量）
    files = total = 0
    for dp, _dns, fns in os.walk(dist):
        for f in fns:
            p = os.path.join(dp, f)
            try:
                total += os.path.getsize(p)
                files += 1
            except OSError:
                pass
    say('INFO', '冻结目录 %d 个文件 / %d 字节（%.1f MiB）' % (files, total, total / 1048576.0))
    if not os.path.isfile(os.path.join(internal, 'frontend', 'vue_latest', 'index.html')):
        say('FAIL', '_internal 里没有 frontend/vue_latest/index.html —— datas 目标路径没复刻源码树')
        fails.append('frontend')
    else:
        say('PASS', '前端资源在 _internal/frontend/vue_latest/（断网可用的前提）')

    return (not fails), lines


# ============================================================================
# 4. 冻结
# ============================================================================
PYINSTALLER_ARGS = [
    '--noconfirm', '--clean',
    '--distpath', os.path.join(HERE, '_out'),
    '--workpath', WORK,
    os.path.join(HERE, 'etymology_rag.spec'),
]


def freeze():
    from PyInstaller.__main__ import run as pyinstaller_run
    pyinstaller_run(PYINSTALLER_ARGS)


def main(argv=None):
    ap = argparse.ArgumentParser(description='一键冻结（剔 PATH → 让位旧产物 → 打包 → 体检）')
    ap.add_argument('--check-only', action='store_true', help='只体检，不打包')
    ap.add_argument('--dist', default=DIST, help='体检/产物目录（默认 build/windows/_out/EtymologyRAG）')
    ap.add_argument('--no-retire', action='store_true',
                    help='不让位旧产物（默认会改名到 _work/old_EtymologyRAG_*，因为 COLLECT 会被删目录守卫拦）')
    args = ap.parse_args(argv)

    dist = os.path.abspath(args.dist)

    if args.check_only:
        ok, _ = health_check(dist, started_at=None)
        print('\n[build] 体检结论：%s' % ('PASS' if ok else 'FAIL'))
        return 0 if ok else 1

    print('[build] 版本 %s（app.js 是唯一版本源）' % read_app_version())
    sanitize_path()
    if not args.no_retire:
        retire_old_dist(dist)

    started = time.time()
    print('[build] PyInstaller 开始（失败时会抛在这里，不会静默成功）')
    try:
        freeze()
    except SystemExit as e:                     # PyInstaller 用 SystemExit 报错
        print('[build] PyInstaller 退出：%s' % e)
        return 1
    elapsed = time.time() - started

    print('\n[build] 体检（%.1f 秒）：' % elapsed)
    ok, _ = health_check(dist, started_at=started)
    print('\n[build] 结论：%s' % ('PASS，可以出包了' if ok else 'FAIL，先别出包'))
    if ok:
        print('        下一步：')
        print('          make_msix.py --dev-cert                （只装程序，词库另装）')
        print('          make_msix.py --dev-cert --with-data    （词库进包）')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
