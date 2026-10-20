# -*- coding: utf-8 -*-
"""check_runtime_deps.py —— 「这套包里到底依赖哪些非系统 DLL」（V11.81 第 5/5 项）

## 为什么要**量**，而不是照着经验写一段安装脚本

商店版面向的是普通用户，装完打不开 = 一次退款 + 一条差评。传统答案有两句，
两句在这个工程里都站不住：

  * 「Python 程序要先装 VC++ 运行库」——PyInstaller 会把 `VCRUNTIME140.dll` /
    `VCRUNTIME140_1.dll` 一起打进 `_internal\\`。**带了就不必再装**，而"再装一次"
    需要管理员权限，与本安装包的 `PrivilegesRequired=lowest` 直接冲突（要提权
    就等于给小白用户再加一道门）。
  * 「反正系统里有」——那是**开发机**的事实，不是目标机的事实。Win10 原版镜像
    里 `vcruntime140.dll` 不一定在（很多机器是某个软件顺手装上的 redist）。

唯一可信的做法是**读 PE 导入表**：产物里每个 `.exe/.dll/.pyd` 说自己要加载哪些
DLL，逐个核对「随包带了 / 系统自带 / 谁都没提供」。第三类就是「装完打不开」的
根因，必须在打包前发现，而不是等用户报错。

## 三条判据

  §1 **零缺口**：每个二进制导入的 DLL，要么随包在 `_internal\\`，要么在系统 DLL
     白名单里（`api-ms-win-*` / `kernel32` / `msvcrt` 这一类 Windows 自己的）。
     有缺口 → 这条包在干净机器上必然起不来。
  §2 **清单不是手抄的**：`build/windows/runtime_deps.json` 由本脚本 `--freeze`
     生成，`.iss` 里的检测项从它派生；`check` 模式逐字比对。手抄一份到安装脚本里，
     升一次 Python 版本就会过期，而过期的检测比没有检测更糟（它会说"没问题"）。
  §3 **安装包不许静默装 redist**：`PrivilegesRequired=lowest` 下装 redist 必然失败
     或要求提权；`.iss` 里不许出现 `vc_redist` / `ShellExec(...runas)` 之类。
     真缺东西应该**随包带 DLL**（app-local），不是让用户去装。

⚠️ 本解析器只读 **导入表（Import Directory）**，不读 delay-load：
   延迟加载的 DLL 是"用到才加载"，缺了也只在用到那一条功能时才炸，
   不属于"装完打不开"。这个取舍写在 §1 的判据里，不是遗漏。

用法（仓库根目录）：
    ./venv_rag/Scripts/python.exe tests/check_runtime_deps.py            # 校验
    ./venv_rag/Scripts/python.exe tests/check_runtime_deps.py --report   # 只报清单
    ./venv_rag/Scripts/python.exe tests/check_runtime_deps.py --freeze   # 生成/更新 json
没有构建产物（没跑过 PyInstaller）时 **跳过并说明**，不算失败 ——
这个守卫要在任何机器上都能跑，不能让"没打包"变成红。
"""
import io
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'build', 'windows')
APP_DIR = os.path.join(BUILD, '_out', 'EtymologyRAG')
INTERNAL = os.path.join(APP_DIR, '_internal')
SNAPSHOT = os.path.join(BUILD, 'runtime_deps.json')
ISS = os.path.join(BUILD, 'etymology_rag.iss')

BINARY_EXT = ('.exe', '.dll', '.pyd')

# Windows 自己就有的 DLL（大小写不敏感）。判据是「装完 Windows 10 就有」，
# 不是「我的机器上有」。刻意**只有这几类**：多写一个，就等于替一台干净机器
# 掩盖一次"缺库"。
SYSTEM_PREFIXES = (
    'api-ms-win-', 'ext-ms-', 'ucrtbase', 'kernel32', 'kernelbase', 'user32',
    'gdi32', 'advapi32', 'shell32', 'shlwapi', 'ole32', 'oleaut32', 'ws2_32',
    'wsock32', 'crypt32', 'bcrypt', 'ncrypt', 'secur32', 'userenv', 'netapi32',
    'iphlpapi', 'dnsapi', 'mswsock', 'winmm', 'version', 'psapi', 'pdh',
    'comctl32', 'comdlg32', 'imm32', 'winspool.drv', 'winspool', 'setupapi',
    'cfgmgr32', 'dbghelp', 'rpcrt4', 'msvcrt', 'msvcr', 'ntdll', 'powrprof',
    'uxtheme', 'dwmapi', 'wtsapi32', 'mpr', 'wldap32', 'authz', 'normaliz',
    'sechost', 'profapi', 'gdiplus', 'opengl32', 'glu32', 'd3d9', 'd3d11',
    'dxgi', 'dwrite', 'd2d1', 'winhttp', 'wininet', 'urlmon', 'oleacc',
    'propsys', 'wintrust', 'imagehlp', 'certcli', 'msimg32', 'winusb',
    'hid', 'bthprops.cpl', 'wevtapi', 'dnsapi', 'netutils', 'mstask',
    'credui', 'sspicli', 'samcli', 'logoncli', 'dsrole', 'fltlib',
)

PASS = [0]
FAIL = [0]


def say(msg=''):
    print(msg)


def ok(cond, msg):
    if cond:
        PASS[0] += 1
        say('  PASS  %s' % msg)
    else:
        FAIL[0] += 1
        say('  FAIL  %s' % msg)
    return bool(cond)


def sec(title):
    say('')
    say('=' * 74)
    say(title)
    say('=' * 74)


# ---------------------------------------------------------------------------
# PE 导入表（最小实现：DOS 头 → PE 头 → 节表 → Import Directory）
# ---------------------------------------------------------------------------
def _u16(b, off):
    return struct.unpack_from('<H', b, off)[0]


def _u32(b, off):
    return struct.unpack_from('<I', b, off)[0]


def pe_imports(path):
    """返回 (imports, machine_arch)；不是 PE 文件返回 ([], None)。

    imports 是**原样大小写的 DLL 名**列表（去重、保持出现顺序）。
    """
    with io.open(path, 'rb') as fh:
        blob = fh.read()
    if len(blob) < 0x40 or blob[:2] != b'MZ':
        return [], None
    pe_off = _u32(blob, 0x3C)
    if blob[pe_off:pe_off + 4] != b'PE\0\0':
        return [], None
    machine = _u16(blob, pe_off + 4)
    n_sections = _u16(blob, pe_off + 6)
    opt_size = _u16(blob, pe_off + 20)
    opt_off = pe_off + 24
    magic = _u16(blob, opt_off)
    if magic == 0x20b:            # PE32+
        dd_off = opt_off + 112
    elif magic == 0x10b:          # PE32
        dd_off = opt_off + 96
    else:
        return [], machine
    try:
        imp_rva = _u32(blob, dd_off + 8)
        imp_size = _u32(blob, dd_off + 12)
    except struct.error:
        return [], machine
    if not imp_rva or not imp_size:
        return [], machine

    sec_off = opt_off + opt_size
    sections = []
    for i in range(n_sections):
        base = sec_off + i * 40
        if base + 40 > len(blob):
            break
        vsize = _u32(blob, base + 8)
        vaddr = _u32(blob, base + 12)
        raw_size = _u32(blob, base + 16)
        raw_ptr = _u32(blob, base + 20)
        sections.append((vaddr, max(vsize, raw_size), raw_ptr))

    def rva_to_off(rva):
        for vaddr, size, raw_ptr in sections:
            if vaddr <= rva < vaddr + size:
                return raw_ptr + (rva - vaddr)
        return None

    out = []
    seen = set()
    off = rva_to_off(imp_rva)
    if off is None:
        return [], machine
    while off + 20 <= len(blob):
        # IMAGE_IMPORT_DESCRIPTOR: OriginalFirstThunk, TimeDateStamp,
        # ForwarderChain, Name, FirstThunk
        name_rva = _u32(blob, off + 12)
        first_thunk = _u32(blob, off + 16)
        if name_rva == 0 and first_thunk == 0:
            break
        name_off = rva_to_off(name_rva)
        if name_off is None:
            break
        end = blob.find(b'\0', name_off)
        if end < 0:
            break
        name = blob[name_off:end].decode('ascii', 'replace')
        low = name.lower()
        if low and low not in seen:
            seen.add(low)
            out.append(name)
        off += 20
    return out, machine


def is_system_dll(name):
    low = name.lower()
    return any(low.startswith(p) for p in SYSTEM_PREFIXES)


# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------
def scan():
    """返回 {相对路径: [导入的 DLL…]}（只含非系统依赖，已排序）。"""
    shipped = set()
    for base, _dirs, names in os.walk(APP_DIR):
        for name in names:
            shipped.add(name.lower())

    result = {}
    binaries = []
    for base, _dirs, names in os.walk(APP_DIR):
        for name in sorted(names):
            if name.lower().endswith(BINARY_EXT):
                binaries.append(os.path.join(base, name))
    missing_any = {}
    for path in binaries:
        imports, _machine = pe_imports(path)
        need = []
        for dll in imports:
            low = dll.lower()
            if is_system_dll(dll):
                continue
            if low in shipped:
                continue
            need.append(dll)
            missing_any.setdefault(low, []).append(os.path.relpath(path, APP_DIR))
        if need:
            result[os.path.relpath(path, APP_DIR).replace('\\', '/')] = sorted(need)
    return result, missing_any, len(binaries), shipped


def freeze(payload):
    with io.open(SNAPSHOT, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write('\n')


def iss_code(src):
    """只留 .iss 的**代码**，去掉整行的 `//` 与 `;` 注释。

    ⚠️ 本文件第 8 次栽在同一件事上：§3 的判据是「安装包里没有 vc_redist」，
       而那段说明里**正面写着**「为什么不静默安装 vc_redist.exe」——
       不剥注释，守卫就会把自己的解释当违规。
       只剥**整行**注释，不碰行尾：`#define MyAppUrl "https://gitee.com/..."`
       里的 `//` 是 URL 的一部分，一刀切会削掉它。
    """
    out = []
    for line in src.splitlines():
        stripped = line.lstrip()
        if stripped.startswith('//') or stripped.startswith(';'):
            continue
        out.append(line)
    return '\n'.join(out)


def main():
    argv = sys.argv[1:]
    if not os.path.isdir(APP_DIR):
        say('（没有构建产物 %s —— 跳过；这个守卫只在打包前后有意义）'
            % os.path.relpath(APP_DIR, ROOT))
        say('')
        say('PASS %d  FAIL %d' % (PASS[0], FAIL[0]))
        return 0

    missing, missing_any, n_bin, shipped = scan()

    if '--report' in argv:
        say('扫了 %d 个二进制；随包带了的 DLL 共 %d 个' % (n_bin, len(shipped)))
        if not missing_any:
            say('零缺口：所有非系统依赖都在 _internal\\ 里。')
        for dll in sorted(missing_any):
            say('缺 %-28s 被这些二进制需要：%s'
                % (dll, ', '.join(sorted(set(missing_any[dll]))[:4])))
        return 0

    sec('§1 零缺口（缺一个，干净机器上就起不来）')
    ok(n_bin > 0, '§1.1 扫到了 %d 个二进制（.exe/.dll/.pyd）' % n_bin)

    # ⚠️ 先证明**解析器真的读到了东西**。不然「零缺口」可能只是「每条导入都
    #    没读出来」—— 这是本仓库最熟悉的那类假绿（判据恒真）。
    exe_imports, exe_arch = pe_imports(os.path.join(APP_DIR, 'EtymologyRAG.exe'))
    ok(exe_arch == 0x8664,
       '§1.2 EtymologyRAG.exe 是 x64 PE（machine=0x%x）' % (exe_arch or 0))
    ok(any(d.lower() == 'kernel32.dll' for d in exe_imports),
       '§1.3 从 exe 里读到了导入表（%d 条，含 KERNEL32.dll）' % len(exe_imports))
    edges = 0
    saw_vcruntime = False
    for base, _dirs, names in os.walk(APP_DIR):
        for name in names:
            if name.lower().endswith(BINARY_EXT):
                imps, _arch = pe_imports(os.path.join(base, name))
                edges += len(imps)
                if any(d.lower() == 'vcruntime140.dll' for d in imps):
                    saw_vcruntime = True
    ok(edges >= 100,
       '§1.4 全包导入边 %d 条（≥100 才说明不是只读到了几个壳）' % edges)
    ok(saw_vcruntime,
       '§1.5 确实有二进制在导入 VCRUNTIME140.dll（所以「要不要装 VC++」是真问题）')
    ok('vcruntime140.dll' in shipped,
       '§1.6 而它随包带了（_internal\\VCRUNTIME140.dll）—— 这就是不必要求用户装 redist 的依据')
    ok(not missing_any,
       '§1.7 没有「谁都没提供」的依赖%s'
       % ('' if not missing_any else '：' + ', '.join(sorted(missing_any))))
    if missing_any:
        for dll in sorted(missing_any):
            say('        缺 %s ← %s' % (dll, ', '.join(sorted(set(missing_any[dll]))[:3])))

    sec('§2 清单不是手抄的（runtime_deps.json 与实测一致）')
    payload = {
        'generated_by': 'tests/check_runtime_deps.py --freeze',
        'note': '打包产物的非系统 DLL 依赖实测结果。.iss 的检测项从这里派生，不许手抄。',
        'binaries_scanned': n_bin,
        'missing': {k: v for k, v in sorted(missing.items())},
        'shipped_runtime': sorted(d for d in shipped
                                  if d.startswith(('vcruntime', 'msvcp', 'concrt'))),
    }
    if '--freeze' in argv:
        freeze(payload)
        say('  已写出 %s' % os.path.relpath(SNAPSHOT, ROOT))
    elif os.path.isfile(SNAPSHOT):
        with io.open(SNAPSHOT, encoding='utf-8') as fh:
            old = json.load(fh)
        ok(old.get('missing') == payload['missing'],
           '§2.1 缺口清单与快照逐字一致（快照 %d 项 / 实测 %d 项）'
           % (len(old.get('missing') or {}), len(payload['missing'])))
        ok(old.get('shipped_runtime') == payload['shipped_runtime'],
           '§2.2 随包运行库清单一致（%s）' % ', '.join(payload['shipped_runtime']))
    else:
        ok(False, '§2.1 缺少快照 %s —— 先跑一次 --freeze 并提交'
           % os.path.relpath(SNAPSHOT, ROOT))

    sec('§3 安装包不许静默装 redist（与 PrivilegesRequired=lowest 冲突）')
    if ok(os.path.isfile(ISS), '§3.1 找到 %s' % os.path.relpath(ISS, ROOT)):
        with io.open(ISS, encoding='utf-8-sig', newline='') as fh:
            iss = iss_code(fh.read())
        low = iss.lower()
        ok('privilegesrequired=lowest' in low,
           '§3.2 仍是按用户安装（PrivilegesRequired=lowest）')
        ok('vc_redist' not in low and 'vcredist' not in low,
           '§3.3 没有把 vc_redist 塞进安装包（装它要提权）')
        ok('runas' not in low,
           '§3.4 没有 runas 提权调用（那等于偷偷要管理员）')
        # 检测项必须点名**实测出来的**运行库，而不是"随便查一个 dll"
        for dll in payload['shipped_runtime']:
            ok(dll in low,
               '§3.5 安装包的检测清单里有 %s（来自 runtime_deps.json）' % dll)

        # ISPP 把「行首的 #」当预处理指令：续行以 #13#10 开头会直接编译失败
        # （本次真踩：Error on line 129: Unknown preprocessor directive）。
        # 只抓 `#数字` 这一种写法 —— `#define` / `#if` / `#endif` 是正常指令。
        import re
        bad = [i for i, line in enumerate(iss.splitlines(), 1)
               if re.match(r'\s*#\d', line)]
        ok(not bad,
           '§3.6 没有「行首 #13#10」的续行（ISPP 会当指令；本次踩过，行号 %s）'
           % (bad[:3] or '-'))

    if '--compile' in argv:
        sec('§4 真编译一次（有 Inno Setup 时）')
        iscc = None
        for cand in (os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs',
                                  'Inno Setup 6', 'ISCC.exe'),
                     os.path.join(os.environ.get('ProgramFiles(x86)', '') or 'x',
                                  'Inno Setup 6', 'ISCC.exe')):
            if os.path.isfile(cand):
                iscc = cand
                break
        ok(bool(iscc), '§4.1 找到 ISCC.exe（没找到就只跑静态那几节）')
        if iscc:
            import subprocess
            r = subprocess.run([iscc, ISS], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=900)
            out = (r.stdout or b'').decode('utf-8', 'replace')
            errs = [l.strip() for l in out.splitlines() if 'Error' in l][:2]
            ok(r.returncode == 0,
               '§4.2 安装包编译通过（rc=%d）%s'
               % (r.returncode, '' if r.returncode == 0 else ' | ' + ' / '.join(errs)))

    say('')
    say('=' * 74)
    say('PASS %d  FAIL %d' % (PASS[0], FAIL[0]))
    say('=' * 74)
    return 0 if FAIL[0] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
