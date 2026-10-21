# -*- coding: utf-8 -*-
"""V11.85（词库包落点）的假绿检验：每个变异必须让 `check_data_pack.py` 变红，
且打中**该红的那条**断言。

这一版要防的失败全在用户机器上：装了 831 MB 的词库包，程序却说「词库未安装」。
本机既没管理员权限也不装包，所以「守卫绿了」必须能被证伪，否则等于没验。

十二个变异，覆盖六类失效：
  · 落点脱钩（兜底回到程序旁边 / 允许改路径 / 默认装法也跟着走 / 老用户的库被搬第二份）
  · 注册表键名写错（静默装回 C 盘，用户以为省了 C 盘）
  · 白名单漂移（通配符 / 多塞一个库）
  · 把 MSIX 用户挡在门外（InitializeSetup 回流）
  · 卸载误删（DelTree 打到 {app} / 默认按钮是「是」）
  · 压缩档被调高（一次 11 小时 = 再没人重建）
  · 对账凭据失真（版本正则放宽 / db_count 对不上 / 清单不再来自白名单）

（2026-10-22 加 M/N/O 三个，对应「词库跟随程序目录」那条新分支。）

跑法：./venv_rag/Scripts/python.exe tests/_falsify_data_pack.py
"""
from __future__ import print_function

import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

GUARD = os.path.join(ROOT, 'tests', 'check_data_pack.py')
DISS = os.path.join(ROOT, 'build', 'windows', 'etymology_rag_data.iss')
MKVER = os.path.join(ROOT, 'build', 'windows', 'make_data_version.py')
MANIFEST = os.path.join(ROOT, 'data', 'DATA_VERSION.json')

_BACKUP = {}
HITS = []
MISSES = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new, count=1, encoding='utf-8'):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding=encoding, newline='') as fh:
        s = fh.read()
    n = s.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    with io.open(p, 'w', encoding=encoding, newline='') as fh:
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


# ---------------------------------------------------------------------------
# 变异（锚点全部取**单行**：.iss 是 CRLF，跨行锚点里的 `\n` 对不上）
# ---------------------------------------------------------------------------

def mut_a():
    """兜底落点改成 ...\\Programs\\ —— MSIX 版的程序目录只读，装不进去。"""
    replace_text(DISS, "ExpandConstant('{localappdata}\\{#MyAppName}')",
                 "ExpandConstant('{localappdata}\\Programs\\{#MyAppName}')")


def mut_b():
    """把 InitializeSetup 加回来 —— MSIX 用户一运行就被弹窗拒绝。

    锚点选 GetDataDir 的结尾，插进去的代码仍能编译；不能只写 `[Code]`，
    注释里也提到它，会命中 3 次。
    """
    replace_text(DISS, '  Result := Prog;\r\nend;',
                 '  Result := Prog;\r\nend;\r\n\r\n'
                 'function InitializeSetup(): Boolean;\r\n'
                 'begin\r\n  Result := True;\r\nend;')


def mut_c():
    """压缩档调到 lzma2 —— 本机实测 11 小时，等于「没人会重新构建」。"""
    replace_text(DISS, 'Compression=zip/9', 'Compression=lzma2/normal')


def mut_d():
    """白名单里混进 vocab_user.db —— 把开发者的单词本发给所有用户。"""
    replace_text(DISS, 'Source: "{#DataSrc}\\ecdict.db";',
                 'Source: "{#DataSrc}\\vocab_user.db"; DestDir: "{app}\\data"; '
                 'Flags: ignoreversion\r\nSource: "{#DataSrc}\\ecdict.db";')


def mut_e():
    """一个库的 DestDir 改到别处 —— 装完 8 个库在，1 个库不在。"""
    replace_text(DISS, 'Source: "{#DataSrc}\\ecdict.db";       DestDir: "{app}\\data"',
                 'Source: "{#DataSrc}\\ecdict.db";       DestDir: "{app}\\lib"')


def mut_f():
    """允许改安装路径 —— 改完就落到候选表外面，装完照样找不到。"""
    replace_text(DISS, 'DisableDirPage=yes', 'DisableDirPage=no')


def mut_g():
    """卸载时 DelTree 打到 {app} —— 用户目录里的单词本、日志、ai.json 一起没了。"""
    replace_text(DISS, "DelTree(ExpandConstant('{app}\\data'), True, True, True);",
                 "DelTree(ExpandConstant('{app}'), True, True, True);")


def mut_h():
    """卸载确认框默认按钮改成「是」—— 误按回车删掉 4.56 GB。"""
    replace_text(DISS, 'MB_DEFBUTTON2', 'MB_DEFBUTTON1')


def mut_i():
    """清单里的 db_count 写错（9 个库记成 8 个）—— 对账凭据本身不可信。"""
    replace_text(MANIFEST, '"db_count": 9', '"db_count": 8')


def mut_j():
    """版本正则放宽到也收 2026-10 —— 两种格式混着来，.iss 与清单迟早对不上。"""
    replace_text(MKVER, r"VERSION_RE = re.compile(r'^[0-9]{4}\.[0-9]{2}$')",
                 r"VERSION_RE = re.compile(r'^[0-9]{4}[-.][0-9]{2}$')")


def mut_k():
    """清单不再来自白名单，改成自己抄一个小清单 —— 加了第 10 个库也不会被记。"""
    replace_text(MKVER, 'READONLY_DBS = encrypt_data.READONLY_DBS',
                 "READONLY_DBS = [('cmudict.db', 'cmudict.db')]")


def mut_l():
    """词库包的 VersionInfoVersion 去掉 —— 资源管理器 File version 又变空。"""
    replace_text(DISS, 'VersionInfoVersion={#DataVersion}',
                 '; VersionInfoVersion 被拿掉了')


def mut_m():
    """连默认装法也跟着程序目录走 —— 默认装在 ...\\Programs 下，
    等于把老用户的 4.57 GB 从 %LOCALAPPDATA%\\EtymologyRAG 再拷一份。"""
    replace_text(DISS,
                 "if (Prog = '') or IsUnder(Prog, ExpandConstant('{localappdata}\\Programs')) then",
                 "if (Prog = '') then")


def mut_n():
    """去掉「已经有词库就别搬」的早退 —— 升级时把 4.57 GB 拷第二份。"""
    replace_text(DISS, '  if HasMainDb(Fallback) then\r\n    exit;\r\n', '')


def mut_o():
    """ProgAppId 写错一个字符 —— 注册表读不到，永远走兜底，静默装回 C 盘。"""
    replace_text(DISS, '#define ProgAppId "{7E1C4B2A-5D3F-4A8B-9C21-8F0E6D4A1B77}"',
                 '#define ProgAppId "{7E1C4B2A-5D3F-4A8B-9C21-8F0E6D4A1B99}"')


MUTATIONS = [
    ('A', '兜底落点改到 Programs 下', mut_a, ('§2.5', '§2.6')),
    ('B', 'InitializeSetup 回流', mut_b, ('§3.1',)),
    ('C', '压缩档调到 lzma2', mut_c, ('§5.2',)),
    ('D', '白名单混进 vocab_user', mut_d, ('§1.5', '§1.7')),
    ('E', '一个库 DestDir 跑偏', mut_e, ('§2.13',)),
    ('F', '允许改安装路径', mut_f, ('§2.15',)),
    ('G', 'DelTree 打到 {app}', mut_g, ('§3.5', '§3.6')),
    ('H', '卸载默认按钮改成是', mut_h, ('§3.8',)),
    ('I', '清单 db_count 写错', mut_i, ('§4.11',)),
    ('J', '版本正则放宽', mut_j, ('§4.6',)),
    ('K', '清单自己抄一份库表', mut_k, ('§4.20',)),
    ('L', '去掉 VersionInfoVersion', mut_l, ('§7.2',)),
    ('M', '默认装法也跟着程序走', mut_m, ('§2.12',)),
    ('N', '去掉「已有词库别搬」早退', mut_n, ('§2.11',)),
    ('O', 'ProgAppId 写错一个字符', mut_o, ('§3.9',)),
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
            if l.strip().startswith('FAIL'):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('FAIL')]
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
