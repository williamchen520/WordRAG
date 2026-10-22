# -*- coding: utf-8 -*-
"""量测：词库包的 `GetDataDir` 到底算出哪个目录（2026-10-22）。

**为什么要这个脚本**：`check_data_pack.py` 只能读 `.iss` 的**文本**（DefaultDirName 是不是
`{code:GetDataDir}`、有没有那两个分支），它读不懂 Pascal，也就证明不了「注册表里有程序
位置时会真的跟着走」。而这条逻辑一旦错，失败形态是**静默**的：用户以为装到 D 盘，
4.57 GB 还在 C 盘 —— 装完才发现，那时已经晚了。

所以这里把 `[Code]` 段**原样抽出来**（不是抄一份），塞进一个只有 1 KB 载荷的探针安装包里，
用 Inno 自己的运行时真跑四个场景：

| # | 场景 | 期望 |
|---|---|---|
| 1 | 没装过程序（注册表里没有 InstallLocation） | 兜底 `%LOCALAPPDATA%\\<AppName>` |
| 2 | 程序装在自定义目录 | **跟着走**，等于那个目录 |
| 3 | 程序装在默认的 `%LOCALAPPDATA%\\Programs\\...` | 兜底（默认装法行为不变） |
| 4 | 程序在自定义目录，但兜底位置**已经有主库** | 兜底（升级时不搬走老库） |

用**独立 AppId / 独立 AppName**，不碰真实的 EtymologyRAG 注册表项与目录；
每个场景装完立刻静默卸载，最后删干净探针自己的目录。

跑法：`./venv_rag/Scripts/python.exe tests/measure_data_landing.py`
退出码：0 全过 / 1 有失败 / 2 环境不全（找不到 ISCC）
"""

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import winreg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DISC = os.path.join(ROOT, 'build', 'windows', 'etymology_rag_data.iss')

PROBE_NAME = 'EtymologyRAG Probe'
PROBE_APPID = '{9A1B0C2D-1111-4222-8333-944444444444}'
UNINST = 'Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall'

PASS = 0
FAIL = 0


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % msg)
    else:
        FAIL += 1
        print('  FAIL %s' % msg)
    return bool(cond)


def find_iscc():
    for cand in (os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs',
                              'Inno Setup 6', 'ISCC.exe'),
                 os.path.join(os.environ.get('ProgramFiles(x86)', '') or 'x',
                              'Inno Setup 6', 'ISCC.exe')):
        if os.path.isfile(cand):
            return cand
    return None


def extract_code():
    """从真的 .iss 里**原样**取出 const … GetDataDir 的 end;（不抄、不改写逻辑）。"""
    # 用默认的通用换行读（\r\n → \n）：.iss 是 CRLF，而下面的锚点按 \n 写。
    # 写探针文件时再统一转回 CRLF，Inno 两种都吃。
    with io.open(DISC, encoding='utf-8') as fh:
        text = fh.read()
    i = text.index('  ProgUninstKey = ')
    start = text.rindex('const', 0, i)
    tail = '  Result := Prog;\nend;'
    j = text.index(tail)
    block = text[start:j + len(tail)]
    # 只换掉两个预处理变量：探针用自己的 AppId / AppName，其余一个字不动
    block = block.replace('{#ProgAppId}', PROBE_APPID)
    block = block.replace('{#MyAppName}', PROBE_NAME)
    return block


PROBE_ISS = '''[Setup]
AppId={appid}
AppName={name}
AppVersion=1.0
DefaultDirName={{code:GetDataDir}}
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={out}
OutputBaseFilename=probe
Compression=none
SolidCompression=no
WizardStyle=modern
Uninstallable=yes

[Files]
Source: "{payload}"; DestDir: "{{app}}"; Flags: ignoreversion

[Code]
{code}

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    SaveStringToFile('{tmp}\\landed.txt', ExpandConstant('{{app}}'), False);
end;
'''


def set_prog_location(loc):
    """写/删 `HKCU\\...\\Uninstall\\<探针 AppId>_is1` 的 InstallLocation。"""
    key = UNINST + '\\' + PROBE_APPID + '_is1'
    if loc is None:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as h:
        winreg.SetValueEx(h, 'InstallLocation', 0, winreg.REG_SZ, loc)


# ── 别让探针的崩溃弹窗打断测量 ─────────────────────────────────────────
# Inno 的卸载程序会把自身复制成 %TEMP%\_iuXXXX.tmp 再运行；它被超时杀掉或
# 目录被提前删掉时，Windows 会弹「…已停止工作 → 发送错误报告给 Microsoft」。
# 那是发给微软的诊断请求，和我们无关，但会卡住无人值守的测量。SetErrorMode
# 只影响本进程派生的子进程：崩溃直接返回错误码，不再弹框。
if os.name == 'nt':
    import ctypes
    SEM_FAILCRITICALERRORS, SEM_NOGPFAULTERRORBOX = 0x0001, 0x0002
    ctypes.windll.kernel32.SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX)


def run(cmd, timeout=180):
    """跑子进程；超时**显式终止并报出来**，不留孤儿进程（孤儿会被 WER 抓去弹窗）。"""
    try:
        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout)
    except subprocess.TimeoutExpired as e:
        print('    ！超时 %ss：%s —— 已放弃这一步，结果可能不完整' % (timeout, cmd[0]))
        raise e


def uninstall(directory):
    un = os.path.join(directory, 'unins000.exe')
    if os.path.isfile(un):
        try:
            run([un, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'])
        except subprocess.TimeoutExpired:
            # 卸载卡住时**不要**直接删目录：会把还在跑的 _iu*.tmp 惹崩并弹窗。
            # 留目录、留记录，人能看到是哪一档出的问题。
            print('    （卸载超时，保留 %s 供排查）' % directory)
            return
    if os.path.isdir(directory):
        for attempt in range(3):
            if not os.path.isdir(directory):      # 上一轮已经删干净
                return
            try:
                shutil.rmtree(directory)
                return
            except OSError as e:
                if attempt == 2:
                    print('    （清理 %s 失败：%s）' % (directory, e))
                else:
                    time.sleep(0.5)


def main():
    iscc = find_iscc()
    if not iscc:
        print('找不到 ISCC.exe（Inno Setup 6），跳过')
        return 2

    root = os.path.join(tempfile.gettempdir(), 'etym_data_landing')
    if os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root)
    payload = os.path.join(root, 'payload.txt')
    with io.open(payload, 'w', encoding='utf-8') as fh:
        fh.write('probe')

    code = extract_code()
    print('抽取的 [Code] 段：%d 字符，%d 行'
          % (len(code), code.count('\n') + 1))
    for must in ('HasMainDb(Fallback)', 'IsUnder(Prog', 'Result := Prog;',
                 'RegQueryStringValue(HKCU, ProgUninstKey'):
        ok(must in code, '抽取段里确实有 %r（证明没抽错地方）' % must)

    iss = os.path.join(root, 'probe.iss')
    with io.open(iss, 'w', encoding='utf-8', newline='\r\n') as fh:
        # AppId 在 [Setup] 里要写成 `{{GUID}`（Inno 用 `{{` 转义一个 `{`），
        # 而 [Code] 里的键名用的是裸 GUID —— 所以两处传的值不一样。
        fh.write(PROBE_ISS.format(appid='{' + PROBE_APPID, name=PROBE_NAME,
                                  out=root, payload=payload, code=code, tmp=root))
    r = run([iscc, iss])
    setup = os.path.join(root, 'probe.exe')
    if not ok(r.returncode == 0 and os.path.isfile(setup),
              '探针安装包编译成功（%s）' % (r.stdout or b'').decode('utf-8', 'replace')[-160:]):
        return 1

    local = os.environ['LOCALAPPDATA']
    fallback = os.path.join(local, PROBE_NAME)
    custom = os.path.join(root, 'custom_prog')      # 不在 ...\Programs 下 = 「自定义目录」
    default_prog = os.path.join(local, 'Programs', 'EtymologyRAG')
    landed = os.path.join(root, 'landed.txt')

    def case(no, desc, prog_loc, expect, precreate_db=False):
        print('\n[场景 %d] %s' % (no, desc))
        set_prog_location(prog_loc)
        if precreate_db:
            d = os.path.join(fallback, 'data', 'unified_db')
            os.makedirs(d, exist_ok=True)
            io.open(os.path.join(d, 'vocabulary.db'), 'w').close()
        if os.path.isfile(landed):
            os.remove(landed)
        rc = run([setup, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-'])
        got = ''
        if os.path.isfile(landed):
            got = io.open(landed, encoding='utf-8').read().strip()
        ok(rc.returncode == 0, '静默安装成功（rc=%d）' % rc.returncode)
        ok(bool(got), '探针报告了落点（%r）' % got)
        want = expect
        ok(os.path.normcase(got) == os.path.normcase(want),
           '落点 == 期望：%s（实际 %s）' % (want, got))
        # 清理：卸掉探针、删掉它装出来的目录
        uninstall(got)
        if got and os.path.normcase(got) == os.path.normcase(custom):
            pass
        if precreate_db:
            shutil.rmtree(os.path.join(fallback, 'data'), ignore_errors=True)

    case(1, '没装过程序（注册表没有 InstallLocation）', None, fallback)
    case(2, '程序装在自定义目录 → 词库跟着走', custom, custom)
    case(3, '程序装在默认的 ...\\Programs\\ 下 → 不跟随', default_prog, fallback)
    case(4, '程序在自定义目录，但兜底位置已有主库 → 不搬',
         custom, fallback, precreate_db=True)

    set_prog_location(None)
    for p in (fallback,):
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
    print('\n清理：探针目录 %s、探针注册表项、%s' % (root, fallback))

    print('\n' + '=' * 70)
    print('PASS %d / FAIL %d' % (PASS, FAIL))
    print('=' * 70)
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
