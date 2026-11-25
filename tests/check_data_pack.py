# -*- coding: utf-8 -*-
"""词库包守卫（V11.85）。

钉住的是「**两条渠道能不能拿到同一份词库**」，以及几个只在用户机器上才炸的点：

| 段 | 防的是什么 | 真实失败长什么样 |
|---|---|---|
| §1 | 白名单漂移 | 加了第 10 个库却没进包（用户查不到词）；或通配符把用户单词本发出去（隐私事故） |
| §2 | 词库落点与 launcher 的候选表脱钩 | 装完启动就弹「词库未安装」，而词库明明装了 4.56 GB |
| §3 | 词库包装不上（要求先装程序） | MSIX 版程序不在注册表里 → 安装程序直接弹窗退出 |
| §4 | 「用户装的是哪版库」无从对账 | 报障时只能靠猜；清单与磁盘不一致也看不出来 |
| §5 | 压缩档被别人「顺手调高」 | 一次编译 11 小时，实际结果就是再没人重新构建过 |
| §6 | 产物是半成品（有产物才跑） | 831 MB 的文件其实是中断留下的 187 MB 残片 |
| §7 | 两个包互相踩 | 卸词库连带删程序；或版本资源里 File version 是空的 |

跑法：`venv_rag\\Scripts\\python.exe tests/check_data_pack.py`
"""

import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, 'build', 'windows')
SERVICE = os.path.join(ROOT, 'web_service')
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(BUILD, '_out', 'installer')

DATA_ISS = os.path.join(BUILD, 'etymology_rag_data.iss')
APP_ISS = os.path.join(BUILD, 'etymology_rag.iss')
MKVER = os.path.join(BUILD, 'make_data_version.py')
MANIFEST = os.path.join(DATA, 'DATA_VERSION.json')

for p in (SERVICE, BUILD):
    if p not in sys.path:
        sys.path.insert(0, p)

# 两个**用户自己写**的库：永远不进包（每个人都不一样，发出去就是隐私事故）
USER_DBS = ('vocab_user.db', 'translation_tm.db')

PASS = 0
FAIL = 0
SKIP = []          # 判不了的项：本机缺前置数据 —— 既不是通过，也不是失败


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % msg)
    else:
        FAIL += 1
        print('  FAIL %s' % msg)
    return bool(cond)


def skip(msg):
    """本机缺前置数据时记一笔。

    以前这里只 `print`：把「跳过了」说出来了，退出码却还是 **0** ——
    汇总表上它就是一条 PASS。判不了 ≠ 通过，也 ≠ 失败（V11.132）。
    """
    SKIP.append(msg)
    print('  SKIP %s' % msg)


def sect(name):
    print('\n=== %s' % name)


def read(path):
    with io.open(path, encoding='utf-8', errors='replace', newline='') as fp:
        return fp.read()


def strip_inno_comments(text):
    """去掉**整行**注释：`;`（全文件）和 `//`（`[Code]` 段）。

    守卫曾经被自己的注释打红过好几次（在注释里写了「不要写 X」，然后 grep X 命中）——
    这一版又踩了一次：`[Code]` 段里写着「这里故意没有 InitializeSetup」，
    于是「没有 InitializeSetup」这条直接判红。所以凡是「断言某个写法不存在」的检查，
    一律先剥注释再看。

    只剥**整行** `//`，不剥行内的：`AppPublisherURL=https://gitee.com/...` 里也有 `//`，
    按行内切会把 URL 截掉。
    """
    out = []
    for line in text.split('\n'):
        s = line.lstrip()
        if s.startswith(';') or s.startswith('//'):
            continue
        out.append(line)
    return '\n'.join(out)


def define(text, name):
    """取 `#define Name "value"` 的值（跳过注释行）。"""
    for line in text.split('\n'):
        s = line.strip()
        if not s or s.startswith(';'):
            continue
        m = re.match(r'^#define\s+%s\s+"([^"]*)"' % re.escape(name), s)
        if m:
            return m.group(1)
    return None


# ---------------------------------------------------------------------------
# §1 白名单：.iss / encrypt_data / data 目录三处必须一致
# ---------------------------------------------------------------------------

def s1_whitelist():
    sect('§1 白名单（9 个只读库）')
    text = read(DATA_ISS)
    code = strip_inno_comments(text)

    import encrypt_data
    wl = [rel for rel, _label in encrypt_data.READONLY_DBS]
    ok(len(wl) == 9, '§1.1 encrypt_data.READONLY_DBS 是 9 个（实际 %d）' % len(wl))
    ok(len(set(wl)) == len(wl), '§1.2 白名单无重复')

    srcs = re.findall(r'^\s*Source:\s*"\{#DataSrc\}\\([^"]+)"', code, re.M)
    ok(len(srcs) > 0, '§1.3 .iss 里能解析出 Source 行（%d 条）' % len(srcs))
    ok('DATA_VERSION.json' in srcs,
       '§1.4 .iss 会把 DATA_VERSION.json 一起带进包')
    src_dbs = [s.replace('\\', '/') for s in srcs if s.lower().endswith('.db')]

    ok(sorted(src_dbs) == sorted(wl),
       '§1.5 .iss 的 .db 清单 == encrypt_data 白名单（%d 条，差集 %s）'
       % (len(src_dbs), sorted(set(src_dbs) ^ set(wl)) or '无'))

    ok('*.db' not in code,
       '§1.6 .iss 里没有 "*.db" 通配（会把用户单词本一起发出去）')
    for name in USER_DBS:
        ok(not re.search(r'Source:\s*"[^"]*%s' % re.escape(name), code),
           '§1.7 .iss 的 Source 里没有 %s' % name)

    # data/ 下真实存在的 .db：白名单 ∪ 两个用户库，多一个都不行
    present = []
    for base in (DATA, os.path.join(DATA, 'unified_db')):
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if name.lower().endswith('.db'):
                rel = name if base == DATA else 'unified_db/' + name
                present.append(rel)
    expected = set(wl) | set(USER_DBS)
    # 「data/ 里真实有什么」的前提是那些文件真的在。本机没有主库时这 9 个库一个都没有，
    # 于是 §1.8 / §1.10 必然红 —— 红的是**环境**，不是打包清单。判不了就记 SKIP。
    miss = [r for r in sorted(expected)
            if not os.path.isfile(os.path.join(DATA, r.replace('/', os.sep)))]
    if miss:
        skip('§1.8 data/ 里的 .db == 白名单 + 2 个用户库：本机缺 %d 个（%s%s）—— 判不了'
             % (len(miss), ', '.join(miss[:4]), ' 等' if len(miss) > 4 else ''))
    else:
        ok(set(present) == expected,
           '§1.8 data/ 里的 .db == 白名单 + 2 个用户库（多出 %s / 缺少 %s）'
           % (sorted(set(present) - expected) or '无',
              sorted(expected - set(present)) or '无'))

    # 运行时字面量：凡是 data/ 下真有这个文件的，都必须被白名单覆盖
    lit = set()
    for dirpath, dirnames, filenames in os.walk(SERVICE):
        dirnames[:] = [d for d in dirnames if d != '__pycache__']
        for fn in filenames:
            if not fn.endswith('.py'):
                continue
            txt = read(os.path.join(dirpath, fn))
            for m in re.finditer(r'''['"]([A-Za-z0-9_./\\-]+\.db)['"]''', txt):
                lit.add(os.path.basename(m.group(1)).lower())
    real = set(os.path.basename(p).lower() for p in present)
    touched = lit & real
    ok(touched == real,
       '§1.9 代码里打开的每个 data/*.db 都在 data/ 里真实存在（缺 %s）'
       % (sorted(real - touched) or '无'))
    if miss:
        skip('§1.10 运行时会碰的 9 个库 == 白名单：本机缺那 %d 个库文件 → 差集算不出来'
             % len(miss))
    else:
        ok(touched - set(USER_DBS) == set(os.path.basename(p).lower() for p in wl),
           '§1.10 运行时会碰的 9 个库 == 白名单（差集 %s）'
           % (sorted((touched - set(USER_DBS))
                     ^ set(os.path.basename(p).lower() for p in wl)) or '无'))

    mkv = read(MKVER)
    ok('import encrypt_data' in mkv,
       '§1.11 make_data_version.py 从 encrypt_data 借清单，没有自己抄一份')
    ok(mkv.count("'unified_db/vocabulary.db'") == 0,
       '§1.12 make_data_version.py 里没有硬编码库名（抄一份就等于留了漂移门）')


# ---------------------------------------------------------------------------
# §2 落点：.iss 展开后必须正好是 launcher 候选表里的那一条
# ---------------------------------------------------------------------------

def _expand_local(s):
    """把 `{localappdata}` 展开成本机真实路径。

    用 lambda 而不是字符串替换：Windows 路径里的 `\\U` / `\\P` 在 re.sub 的
    替换串里是转义序列，会抛 "bad escape \\U"（第一次跑就踩到了）。
    """
    local = os.environ.get('LOCALAPPDATA') or os.path.join(
        os.path.expanduser('~'), 'AppData', 'Local')
    return re.sub(r'\{localappdata\}', lambda _m: local, s, flags=re.I)


def s2_landing():
    sect('§2 词库落点 == launcher 候选（真算，不拼字符串）')
    text = read(DATA_ISS)
    code = strip_inno_comments(text)

    m = re.search(r'^\s*DefaultDirName=(.+?)\s*$', code, re.M)
    ok(bool(m), '§2.1 .iss 有 DefaultDirName')
    if not m:
        return
    raw = m.group(1).strip()
    ok(raw.lower() == '{code:getdatadir}',
       '§2.2 DefaultDirName 交给 {code:GetDataDir} 算（实际 %r）' % raw)
    ok('function GetDataDir' in code,
       '§2.3 [Code] 里定义了 GetDataDir')

    app_name = define(text, 'MyAppName')
    ok(app_name is not None, '§2.4 能读到 #define MyAppName')
    fb_src = "ExpandConstant('{localappdata}\\{#MyAppName}')"
    ok(fb_src in code, '§2.5 兜底分支写的就是 %s' % fb_src)

    expanded = _expand_local('{localappdata}\\' + (app_name or ''))

    import paths
    import launcher
    want = os.path.join(paths.user_dir(), launcher.DATA_SUBDIR)
    ok(os.path.normcase(expanded) == os.path.normcase(paths.user_dir()),
       '§2.6 兜底 {app} 展开 == paths.user_dir()（%s）' % expanded)

    cands = launcher.data_candidates()
    keys = [os.path.normcase(c) for c in cands]

    ok(os.path.normcase(want) in keys,
       '§2.7 兜底落点在 launcher.data_candidates() 里（共 %d 条）' % len(cands))
    ok(keys[1] == os.path.normcase(want),
       '§2.8 它正好是候选表第 2 条（MSIX 版第 1 条必然落空，靠这条兜底）')

    ok(keys[0] == os.path.normcase(os.path.join(paths.app_dir(),
                                                 launcher.DATA_SUBDIR)),
       '§2.9 候选表第 1 条必须是 <程序目录>\\%s（跟随分支靠它命中）'
       % launcher.DATA_SUBDIR)
    gd = code[code.index('function GetDataDir'):]
    body = gd[:gd.index('\nend;')]
    assigns = [a.strip() for a in re.findall(r'Result\s*:=\s*([^;]+);', body)]
    ok(assigns == ['Fallback', 'Prog'],
       '§2.10 落点只可能是两个值：Fallback / Prog（实际 %s）'
       ' —— 多一个分支就多一个候选表外的位置' % assigns)
    ok('HasMainDb(Fallback)' in code,
       '§2.11 老位置已有词库就不再搬 —— 防一份 4.57 GB 变两份')
    ok('IsUnder(Prog' in code and '{localappdata}\\Programs' in code,
       '§2.12 只有「非默认目录」才跟随（默认装法行为不变）')

    # 每个 .db 的 DestDir 只能是 {app}\data 或 {app}\data\unified_db
    dests = set(re.findall(r'^\s*Source:\s*"[^"]*\.db"\s*;\s*DestDir:\s*"([^"]*)"',
                           code, re.M))
    ok(dests <= {'{app}\\data', '{app}\\data\\unified_db'},
       '§2.13 所有 .db 的 DestDir 只有两种（%s）' % sorted(dests))
    ok(any(d.lower().startswith('{app}\\data') for d in dests),
       '§2.14 DestDir 以 {app}\\data 开头')

    ok('DisableDirPage=yes' in code,
       '§2.15 仍然不显示目录页（自由选路径 = 落到候选表外面）')

    # 两个包**不能**共用一个安装目录，否则卸载互相牵连
    app_iss = read(APP_ISS)
    app_code = strip_inno_comments(app_iss)
    m2 = re.search(r'^\s*DefaultDirName=(.+?)\s*$', app_code, re.M)
    app_dir = _expand_local((m2.group(1) if m2 else '').replace(
        '{#MyAppName}', app_name or ''))
    ok(bool(m2) and os.path.normcase(app_dir) != os.path.normcase(expanded),
       '§2.16 词库兜底目录 ≠ 程序默认目录（%s）' % app_dir)
    if m2:
        ok('Programs' in m2.group(1),
           '§2.17 程序仍装在 %LOCALAPPDATA%\\Programs 下（不是词库目录）')

    a1 = re.search(r'^\s*AppId=(\S+)', code, re.M)
    a2 = re.search(r'^\s*AppId=(\S+)', app_code, re.M)
    ok(bool(a1) and bool(a2) and a1.group(1) != a2.group(1),
       '§2.18 两个 AppId 不同（两个独立卸载项）')


# ---------------------------------------------------------------------------
# §3 Code 段：不许有「先装程序」的前置检查
# ---------------------------------------------------------------------------

def s3_code():
    sect('§3 [Code] 段')
    text = read(DATA_ISS)
    code = strip_inno_comments(text)

    ok('InitializeSetup' not in code,
       '§3.1 没有 InitializeSetup（有它就会把 MSIX 用户挡在门外）')
    ok('ResolveProgramDir' not in code,
       '§3.2 没有「找不到程序就返回空、让后面崩」的残留')
    ok('InstallLocation' in code,
       '§3.3 会读 InstallLocation（唯一用途：算「词库跟不跟着程序走」）')
    ok('Abort' not in code,
       '§3.3b 读不到 InstallLocation 也不 Abort —— MSIX/未装程序都必须能继续')

    dts = [ln.strip() for ln in code.split('\n') if 'DelTree' in ln]
    ok(len(dts) == 1, '§3.4 DelTree 只有一处（%d）' % len(dts))
    for ln in dts:
        ok("{app}\\data" in ln,
           '§3.5 DelTree 只删 {app}\\data：%s' % ln[:70])
    ok("DelTree(ExpandConstant('{app}')" not in code,
       '§3.6 没有 DelTree({app}) —— {app} 里有用户的单词本/日志/ai.json')

    ok('CurUninstallStepChanged' in code, '§3.7 卸载钩子还在（要问一次才删）')
    ok('MB_DEFBUTTON2' in code,
       '§3.8 默认按钮是「否」（误按回车不该删 4.56 GB）')

    # 「词库跟着程序走」全靠注册表里那个 InstallLocation。键名写错了不会报错，
    # 只会静静地永远走兜底分支 —— 用户以为装到 D 盘了，4.57 GB 还在 C 盘。
    prog_id = define(text, 'ProgAppId')
    app_code = strip_inno_comments(read(APP_ISS))
    m2 = re.search(r'^\s*AppId=(.+?)\s*$', app_code, re.M)
    want_id = (m2.group(1).strip().replace('{{', '{') if m2 else '')
    ok(bool(prog_id) and prog_id == want_id,
       '§3.9 ProgAppId（%s）== 程序包的 AppId（%s）' % (prog_id, want_id))


# ---------------------------------------------------------------------------
# §4 DATA_VERSION.json 与生成脚本
# ---------------------------------------------------------------------------

def s4_manifest():
    sect('§4 DATA_VERSION.json / make_data_version.py')
    ok(os.path.isfile(MKVER), '§4.1 make_data_version.py 存在')
    if os.path.isfile(MKVER):
        r = subprocess.run([sys.executable, MKVER, '--help'],
                           cwd=ROOT, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=120)
        ok(r.returncode == 0, '§4.2 --help 能跑（rc=%d）' % r.returncode)
        help_txt = r.stdout.decode('utf-8', 'replace')
        ok('--check' in help_txt, '§4.3 提供 --check')

    import make_data_version as mdv
    iss_ver = define(read(DATA_ISS), 'DataVersion')
    got, err = mdv.iss_data_version()
    ok(err is None and got == iss_ver,
       '§4.4 版本号读自 .iss 的 DataVersion（%r）' % got)
    ok(bool(mdv.VERSION_RE.match('2026.10')), '§4.5 接受「年.月」')
    ok(not mdv.VERSION_RE.match('2026-10') and not mdv.VERSION_RE.match('26.10'),
       '§4.6 拒绝 2026-10 / 26.10')

    if os.path.isfile(MANIFEST):
        ok(True, '§4.7 data/DATA_VERSION.json 存在')
    else:
        skip('§4.7 data/DATA_VERSION.json 不存在 —— 本机没跑生成脚本（§4.8 / §4.9 一并未跑）。'
             '按 §7.5 的口径它是可选源，缺了不装也能编，所以这不是回归')
    if not os.path.isfile(MANIFEST):
        return
    raw = io.open(MANIFEST, 'rb').read()
    ok(b'\r\n' not in raw, '§4.8 清单是 LF 换行（跨平台可比）')
    ok(raw.endswith(b'\n'), '§4.9 清单末尾有换行')

    doc = json.loads(raw.decode('utf-8'))
    for key in ('schema', 'data_version', 'generated_at', 'db_count',
                'total_bytes', 'databases'):
        ok(key in doc, '§4.10 字段齐全：%s' % key)

    import encrypt_data
    wl = [rel for rel, _l in encrypt_data.READONLY_DBS]
    ok(doc['db_count'] == len(wl) == len(doc['databases']),
       '§4.11 db_count == 清单条数 == 白名单条数（%d）' % doc['db_count'])
    ok(sorted(d['path'] for d in doc['databases']) == sorted(wl),
       '§4.12 清单里的库 == 白名单')
    ok(all(re.match(r'^[0-9a-f]{64}$', d['sha256']) for d in doc['databases']),
       '§4.13 每个 sha256 都是 64 位小写十六进制')
    ok(all(isinstance(d['bytes'], int) and d['bytes'] > 0 for d in doc['databases']),
       '§4.14 每个 bytes 都是正整数')
    ok(doc['total_bytes'] == sum(d['bytes'] for d in doc['databases']),
       '§4.15 total_bytes == 各项之和')
    ok(doc['data_version'] == iss_ver,
       '§4.16 清单版本 == .iss 的 DataVersion（%s）' % doc['data_version'])

    # diff_manifest 的语义：改内容要报，改时间戳不许报
    tampered = json.loads(json.dumps(doc))
    tampered['databases'][0]['sha256'] = '0' * 64
    ok(len(mdv.diff_manifest(doc, tampered)) == 1,
       '§4.17 改一个 sha256 → 报出 1 条差异')
    reordered = json.loads(json.dumps(doc))
    reordered['generated_at'] = '1999-01-01T00:00:00'
    ok(len(mdv.diff_manifest(doc, reordered)) == 0,
       '§4.18 只改 generated_at → 0 条差异（时间戳不参与比较）')
    dropped = json.loads(json.dumps(doc))
    dropped['databases'] = dropped['databases'][1:]
    ok(len(mdv.diff_manifest(doc, dropped)) == 1,
       '§4.19 少一个库 → 报出 1 条差异')

    # 脚本**实际用的**清单必须就是那份白名单。
    # 少了这条，把 READONLY_DBS 改成自己抄一份的小清单不会让任何断言变红
    # —— 假绿检验的变异 K 就是这么抓出来的。
    ok(list(mdv.READONLY_DBS) == list(encrypt_data.READONLY_DBS),
       '§4.20 脚本实际用的清单 == encrypt_data 白名单（抄一份就会漏记库）')


# ---------------------------------------------------------------------------
# §5 压缩档
# ---------------------------------------------------------------------------

def s5_compression():
    sect('§5 压缩档（实测选出来的，不是抄模板）')
    code = strip_inno_comments(read(DATA_ISS))
    m = re.search(r'^\s*Compression=(\S+)\s*$', code, re.M)
    ok(bool(m), '§5.1 有 Compression 指令')
    if m:
        ok(m.group(1) == 'zip/9',
           '§5.2 Compression=zip/9（实际 %s；lzma2/max 实测 11 小时）' % m.group(1))
        ok(m.group(1) != 'lzma2/max', '§5.3 不是 lzma2/max')
    m = re.search(r'^\s*SolidCompression=(\S+)\s*$', code, re.M)
    ok(bool(m) and m.group(1) == 'no',
       '§5.4 SolidCompression=no（4.5 GB 单文件做 solid 会吃十几 GB 内存）')
    ok('lzma2/max' in read(DATA_ISS),
       '§5.5 注释里留了实测依据（为什么不用 max）')


# ---------------------------------------------------------------------------
# §6 产物（没有就 SKIP —— 干净 clone 上跑守卫不该红）
# ---------------------------------------------------------------------------

def s6_artifact():
    sect('§6 产物（有才校验）')
    ver = define(read(DATA_ISS), 'DataVersion')
    path = os.path.join(OUT, 'EtymologyRAG-Data-%s.exe' % ver)
    if not os.path.isfile(path):
        skip('§6 还没构建出 %s' % os.path.basename(path))
        return
    size = os.path.getsize(path)
    ok(size > 500 * 1024 * 1024,
       '§6.1 产物 %.0f MB > 500 MB（小于这个数就是中断的残片）' % (size / 1048576.0))
    ok(size < 1500 * 1024 * 1024,
       '§6.2 产物 %.0f MB < 1500 MB（不该比输入还大）' % (size / 1048576.0))
    head = io.open(path, 'rb').read(2)
    ok(head == b'MZ', '§6.3 是 PE 可执行文件（MZ 头）')


# ---------------------------------------------------------------------------
# §7 两个包互不踩
# ---------------------------------------------------------------------------

def s7_pair():
    sect('§7 与程序包的配合')
    app = strip_inno_comments(read(APP_ISS))
    dat = strip_inno_comments(read(DATA_ISS))

    ok(re.search(r'^\s*VersionInfoVersion=', app, re.M) is not None,
       '§7.1 程序包显式给了 VersionInfoVersion（否则资源管理器 File version 为空）')
    ok(re.search(r'^\s*VersionInfoVersion=', dat, re.M) is not None,
       '§7.2 词库包显式给了 VersionInfoVersion')

    ok('data\\*' in app or 'data\\*' in read(APP_ISS),
       '§7.3 程序包 Excludes 里有 data\\*（手滑拷进 _out 也打不进去）')
    app_src_dbs = re.findall(r'^\s*Source:\s*"[^"]*\.db"', app, re.M)
    ok(len(app_src_dbs) == 0,
       '§7.4 程序包的 [Files] 里没有 .db（%d 条）' % len(app_src_dbs))

    ok('skipifsourcedoesntexist' in read(DATA_ISS),
       '§7.5 DATA_VERSION.json 是可选源（老机器没跑生成脚本也能编）')
    ok('ignoreversion' in read(DATA_ISS),
       '§7.6 词库用 ignoreversion（数据版本与文件时间无关）')


def main():
    s1_whitelist()
    s2_landing()
    s3_code()
    s4_manifest()
    s5_compression()
    s6_artifact()
    s7_pair()
    print('\nPASS %d / FAIL %d / SKIP %d' % (PASS, FAIL, len(SKIP)))
    if FAIL:
        return 1
    if SKIP:
        print('返回 2 = 本机缺前置数据（既不是 PASS，也不是 FAIL）：')
        for m in SKIP:
            print('  · %s' % m)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
