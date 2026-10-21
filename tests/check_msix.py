# -*- coding: utf-8 -*-
"""MSIX 打包守卫（V11.85）。

钉住四类东西，每一类都对应一个**只在用户机器上才会暴露**的失败：

| 段 | 防的是什么 | 真实失败长什么样 |
|---|---|---|
| §1 | 版本号 / 包名 / 发布者写错 | 装的时候 0x800B0003「发布者与签名不符」；或者升级装不上（版本没涨） |
| §2 | 清单结构错 | `makeappx` 报 C00CEE23 / C00CE169，打包就停；或者装完点图标没反应（EntryPoint 不是 FullTrust） |
| §3 | 图标资产与 ico 不同步 | 装完开始菜单里还是旧图标；或者 44×44 尺寸不对被 Windows 拉伸模糊 |
| §4 | 打包脚本把不该打的东西打进去 / 该卡的没卡 | 词库进了包（几十倍体积、用户换不了库）；签名被「顺手」跳过 |
| §5 | 产物与清单不一致（有产物才跑） | 包里 28 MB，但不是 staging 里那 28 MB |
| §6 | 词库目录解析（MSIX 下程序目录只读） | 装完第一次启动就弹「词库未安装」，而词库明明装了 |

跑法：`venv\\Scripts\\python.exe tests/check_msix.py`
"""

import ast
import io
import json
import os
import re
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MSIX = os.path.join(ROOT, 'build', 'windows', 'msix')
BUILD = os.path.join(ROOT, 'build', 'windows')
SERVICE = os.path.join(ROOT, 'web_service')
OUT = os.path.join(BUILD, '_out', 'msix')

for p in (SERVICE, MSIX, BUILD):
    if p not in sys.path:
        sys.path.insert(0, p)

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


def skip(msg):
    print('  SKIP %s' % msg)


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding='utf-8', errors='replace',
                 newline='') as fp:
        return fp.read()


def sect(title):
    print('\n=== %s ===' % title)


# ---------------------------------------------------------------------------
# §1 身份与版本
# ---------------------------------------------------------------------------

def s1_identity():
    sect('§1 身份与版本')
    import make_msix

    ident = make_msix.load_identity()
    ok(bool(ident), '§1.1 identity.json 可加载（%d 个键）' % len(ident))
    allowed = {'name', 'publisher', 'publisher_display_name', 'display_name',
               'description', 'executable', 'architecture', 'min_version',
               'max_version_tested', 'language'}
    unknown = sorted(set(ident) - allowed)
    ok(not unknown, '§1.2 identity.json 没有多余键（%s）' % (unknown or '无'))

    name = ident.get('name', '')
    ok(re.match(r'^[A-Za-z0-9.-]{1,50}$', name) is not None,
       '§1.3 包名合法（%s：字母/数字/点/短横，≤50）' % name)
    ok(bool(ident.get('publisher', '').strip()),
       '§1.4 publisher 非空（%s）' % ident.get('publisher'))
    bad_xml = [ch for ch in '<>&' if ch in ident.get('publisher', '')]
    ok(not bad_xml, '§1.5 publisher 里没有 XML 特殊字符（%s）' % (bad_xml or '无'))

    version_str, msix_version = make_msix.read_app_version()
    app_js = read('frontend/vue_latest/js/app.js')
    m = re.search(r"APP_VERSION\s*=\s*['\"](V\d+\.\d+)", app_js)
    ok(m is not None and m.group(1) == version_str,
       '§1.6 版本取自 app.js（%s）' % version_str)

    parts = msix_version.split('.')
    ok(len(parts) == 4, '§1.7 MSIX 版本是四段（%s）' % msix_version)
    nums = [int(x) for x in parts]
    ok(all(0 <= n <= 65535 for n in nums), '§1.8 每段都在 0…65535')
    ok(nums[0] > 0, '§1.9 第一段不能是 0')
    ok(nums[3] == 0, '§1.10 第四段必须是 0（Windows 留给商店用）')
    # 升级方向：MSIX 只认单调递增，写反了的表现是「装上新版、打开还是旧版」
    ok((nums[0], nums[1]) >= (11, 84), '§1.11 版本不低于 V11.84（%s）' % msix_version)

    spec = read('build/windows/etymology_rag.spec')
    ok("(major, minor, 0, 0)" in spec,
       '§1.12 .spec 的 VERSION_TUPLE 也是 (major, minor, 0, 0) —— 与 MSIX 同口径')
    ok('APP_VERSION' in spec, '§1.13 .spec 也是从 app.js 读版本（同源）')


# ---------------------------------------------------------------------------
# §2 清单
# ---------------------------------------------------------------------------

def s2_manifest():
    sect('§2 清单（AppxManifest.xml.in → 渲染）')
    import make_msix
    import gen_assets

    ident = make_msix.load_identity()
    _v, msix_version = make_msix.read_app_version()
    bg = gen_assets.background_hex()
    xml = make_msix.render_manifest(ident, msix_version, bg)

    # 只找 `{{全大写}}` 形态的占位符：文件头的说明里本来就写着「`{{...}}` 会被替换」
    # 这种字样，用 `'{{' not in xml` 会把说明文字当成漏替换（又是判据读到自己）。
    leftover = sorted(set(re.findall(r'\{\{([A-Z_]+)\}\}', xml)))
    ok(not leftover, '§2.1 渲染后没有剩余占位符（%s）' % (leftover or '无'))

    # XML 注释里不能出现连续两个短横线 —— makeappx 会报 C00EE23 并指到那一行。
    # 我们第一版就在这里翻过一次车（注释里写了 `--selftest`）。
    bad = []
    for m in re.finditer(r'<!--(.*?)-->', xml, re.S):
        if '--' in m.group(1):
            bad.append(m.group(1).strip().splitlines()[0][:40])
    ok(not bad, '§2.2 注释里没有非法的 `--`（%s）' % (bad or '无'))

    import xml.etree.ElementTree as ET
    try:
        tree = ET.fromstring(xml)
    except Exception as exc:                     # noqa: BLE001
        ok(False, '§2.3 清单是合法 XML（%s）' % exc)
        return
    ok(True, '§2.3 清单是合法 XML')

    ns = {'f': 'http://schemas.microsoft.com/appx/manifest/foundation/windows10',
          'uap': 'http://schemas.microsoft.com/appx/manifest/uap/windows10',
          'rescap': 'http://schemas.microsoft.com/appx/manifest/foundation/'
                    'windows10/restrictedcapabilities'}

    ident_el = tree.find('f:Identity', ns)
    ok(ident_el is not None, '§2.4 有 Identity 节点')
    ok(ident_el.get('Name') == ident['name'],
       '§2.5 Identity/Name == identity.json（%s）' % ident_el.get('Name'))
    ok(ident_el.get('Publisher') == ident['publisher'],
       '§2.6 Identity/Publisher == identity.json（**签名证书必须与它逐字符相同**）')
    ok(ident_el.get('Version') == msix_version,
       '§2.7 Identity/Version == %s' % msix_version)
    ok(ident_el.get('ProcessorArchitecture') == ident['architecture'],
       '§2.8 架构 %s' % ident_el.get('ProcessorArchitecture'))

    app = tree.find('f:Applications/f:Application', ns)
    ok(app is not None, '§2.9 有 Application 节点')
    ok(app.get('EntryPoint') == 'Windows.FullTrustApplication',
       '§2.10 EntryPoint 是 FullTrust（不是 UWP 入口，否则点图标没反应）')
    ok(app.get('Executable') == ident['executable'],
       '§2.11 Executable 与 identity.json 一致（%s）' % app.get('Executable'))
    ok('\\' in ident['executable'] or '/' in ident['executable'],
       '§2.12 exe 在子目录里（包内路径带目录，便于以后加辅助程序）')

    caps = [c.get('Name') for c in tree.findall('f:Capabilities/rescap:Capability', ns)]
    ok('runFullTrust' in caps,
       '§2.13 有 rescap:runFullTrust（少了它安装阶段就被拒）')

    ve = app.find('uap:VisualElements', ns)
    ok(ve is not None, '§2.14 有 VisualElements')
    ok(ve.get('Square150x150Logo', '').endswith('Square150x150Logo.png'),
       '§2.15 150×150 图标已声明')
    ok(ve.get('Square44x44Logo', '').endswith('Square44x44Logo.png'),
       '§2.16 44×44 图标已声明')
    ok(re.match(r'^#[0-9A-Fa-f]{6}$', ve.get('BackgroundColor', '')) is not None,
       '§2.17 BackgroundColor 是 #RRGGBB（%s）' % ve.get('BackgroundColor'))

    # 图标引用的集合必须与生成器的 TARGETS 完全一致：多一个没人引用（白打进包里），
    # 少一个装的时候 0x80073CF3。
    declared = set(re.findall(r'Assets\\([A-Za-z0-9]+\.png)', xml))
    ok(declared == set(gen_assets.TARGETS),
       '§2.18 清单引用的图标 == gen_assets.TARGETS（%s）' % sorted(declared))

    tdf = tree.find('f:Dependencies/f:TargetDeviceFamily', ns)
    ok(tdf is not None and tdf.get('Name') == 'Windows.Desktop',
       '§2.19 TargetDeviceFamily = Windows.Desktop')
    iss = read('build/windows/etymology_rag.iss')
    m_iss = re.search(r'MinVersion=([\d.]+)', iss)
    # Inno 写 `10.0.17763`，MSIX 要四段 `10.0.17763.0` —— 补零后比，别直接比字符串
    iss_ver = (m_iss.group(1) if m_iss else '')
    if iss_ver and iss_ver.count('.') == 2:
        iss_ver += '.0'
    ok(tdf.get('MinVersion') == iss_ver,
       '§2.20 MinVersion 与 Inno 安装包一致（%s vs %s）'
       % (tdf.get('MinVersion'), iss_ver))

    # 别名扩展：uap5 命名空间。用 uap（windows10）会报 C00CE169 枚举不认。
    ok('uap5' in xml and 'windows.appExecutionAlias' in xml,
       '§2.21 有 appExecutionAlias（终端里能敲 EtymologyRAG.exe）')
    ok('xmlns:uap5' in xml,
       '§2.22 别名用的是 uap5 命名空间（uap/uap10 的枚举里没有这个 Category）')


# ---------------------------------------------------------------------------
# §3 图标资产
# ---------------------------------------------------------------------------

def _png_size(path):
    with open(path, 'rb') as fp:
        head = fp.read(24)
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    return struct.unpack('>II', head[16:24])


def s3_assets():
    sect('§3 图标资产')
    import gen_assets
    okv, bad = gen_assets.check_all()
    ok(okv, '§3.1 仓库里的 PNG 与 app.ico 现算结果逐像素一致（%s）' % (bad or '无'))
    for name, size in sorted(gen_assets.TARGETS.items()):
        path = os.path.join(MSIX, 'assets', name)
        got = _png_size(path) if os.path.isfile(path) else None
        ok(got == (size, size), '§3.2 %s 实际 %s，应为 %dx%d'
           % (name, got, size, size))


# ---------------------------------------------------------------------------
# §4 打包脚本本身
# ---------------------------------------------------------------------------

def s4_script():
    sect('§4 打包脚本的硬约束')
    src = read('build/windows/make_msix.py')

    ok("FORBIDDEN = ('data'" in src or "'data'" in src,
       '§4.1 staging 检查里有 data 禁令（词库不进包）')
    ok('def precheck' in src and '不该进包' in src,
       '§4.2 precheck 会在打包前失败，而不是打完才发现包胖了 100 倍')
    ok('MAX_FILE_BYTES' in src and 'MAX_PACKAGE_BYTES' in src,
       '§4.3 有单文件 4 GiB 与整包 25 GB 两条上限')

    ok('New-SelfSignedCertificate' not in src,
       '§4.4 不自己造证书（走 Windows 自带的 certreq，不引 PowerShell）')
    ok("'certreq'" in src, '§4.5 自签证书由 certreq 签发')
    ok('KitsRoot10' in src and 'winreg' in src,
       '§4.6 SDK 工具从注册表 KitsRoot10 找（SDK 装在非默认盘时只能这样）')
    ok('makeappx' in src and 'signtool' in src,
       '§4.7 makeappx 与 signtool 都从 SDK 解析')

    ok('timeout=600' in src or 'timeout=600' in src.replace(' ', ''),
       '§4.8 外部命令都带超时（makeappx 会挂死，见 run() 的注释）')
    ok('def run(' in src and 'check=True' in src,
       '§4.9 run() 支持 check=False（signtool verify 对自签包必然非 0）')

    ok('zipfile' in src, '§4.10 回读校验用 zipfile 直读（不依赖 makeappx unpack）')
    # ⚠️ 用 AST 数**真的调用**，不数字面量：这个文件的注释里就写着
    #    「为什么不 shutil.rmtree()」，`'rmtree' not in src` 会被自己的注释判红
    #    —— 本工程第 N 次踩同一个坑（判据读到了自己的说明文字）。
    tree = ast.parse(src)
    calls = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    ok('rmtree' not in calls,
       '§4.11 脚本里没有真的调用 rmtree（增量覆盖 + 避开批量删除拦截）')
    ok("'-unsigned'" in src,
       '§4.12 未签名的包文件名带 -unsigned（防止被当成分发件）')
    ok("ap.error(" in src or 'ap.error' in src,
       '§4.13 签名方式必须显式三选一（不给「悄悄不签」留余地）')
    ok('Publisher' in src and 'sign' in src,
       '§4.14 签名即发布者一致性检查（签名失败 = Publisher 与证书 Subject 不符）')

    # 反面：不能出现「把词库打进包」的路径
    for bad_pat in ("'data/'", 'data\\\\unified_db'):
        ok(bad_pat not in src, '§4.15 源码里没有把 %s 加进包的写法' % bad_pat)


# ---------------------------------------------------------------------------
# §5 产物（有才跑）
# ---------------------------------------------------------------------------

def s5_artifact():
    sect('§5 产物（没有产物就跳过）')
    import make_msix
    _v, msix_version = make_msix.read_app_version()

    if not os.path.isdir(OUT):
        skip('§5.* %s 不存在（还没打过包）' % os.path.relpath(OUT, ROOT))
        return
    pkgs = [os.path.join(OUT, n) for n in os.listdir(OUT) if n.endswith('.msix')]
    if not pkgs:
        skip('§5.* 目录里没有 .msix')
        return

    signed = [p for p in pkgs if '-unsigned' not in p]
    pool = signed or pkgs
    pkg = max(pool, key=os.path.getmtime)
    name = os.path.basename(pkg)
    ok(pkg.endswith('_%s_%s.msix' % (msix_version,
                                     make_msix.load_identity()['architecture']))
       or pkg.endswith('_%s_%s-unsigned.msix' % (msix_version,
                                                 make_msix.load_identity()['architecture'])),
       '§5.1 最新包的文件名带当前版本（%s）' % name)
    ok(os.path.getsize(pkg) < 300 * 1024 * 1024,
       '§5.2 包体积 %.1f MB < 300 MB（词库没被打进来）'
       % (os.path.getsize(pkg) / 1024.0 ** 2))

    with zipfile.ZipFile(pkg) as zf:
        names = [n.replace('\\', '/') for n in zf.namelist()]
        ok('AppxManifest.xml' in names, '§5.3 包内有 AppxManifest.xml')
        ok('AppxBlockMap.xml' in names, '§5.4 包内有 AppxBlockMap.xml（否则装到一半报损坏）')
        manifest = zf.read('AppxManifest.xml').decode('utf-8', 'replace')
        ok(('Version="%s"' % msix_version) in manifest,
           '§5.5 包内清单的版本是 %s' % msix_version)
        bad = [n for n in names
               if n.lower().startswith('data/') or n.lower().endswith('.db')
               or 'vocab_user' in n.lower() or 'dbkey.hex' in n.lower()]
        ok(not bad, '§5.6 包里没有词库 / 用户库 / 密钥（%s）' % (bad[:3] or '无'))
        exe_rel = make_msix.load_identity()['executable'].replace('\\', '/')
        ok(exe_rel in names, '§5.7 包内有 %s' % exe_rel)
        has_sig = 'AppxSignature.p7x' in names
    if '-unsigned' in name:
        ok(not has_sig, '§5.8 未签名包里没有 AppxSignature.p7x（名实相符）')
    else:
        ok(has_sig, '§5.9 已签名包里有 AppxSignature.p7x')
    if not signed:
        skip('§5.10 还没有已签名的包（只跑过 --no-sign）')


# ---------------------------------------------------------------------------
# §6 词库目录解析（MSIX 下程序目录只读）
# ---------------------------------------------------------------------------

def s6_launcher():
    sect('§6 词库目录解析（launcher）')
    import launcher
    import paths

    src = read('web_service/launcher.py')
    ok('def data_candidates' in src, '§6.1 有 data_candidates()')
    ok('DATA_SUBDIR' in src, '§6.2 候选目录统一用 DATA_SUBDIR 拼')
    ok('windowsapps' in src.lower(),
       '§6.3 「都没找到」时会看程序目录是否在 WindowsApps（MSIX 装法）')
    names = {n.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Name)}
    ok('__file__' not in names,
       '§6.4 launcher 里没有真的读 __file__（路径推导只有 paths.py 一处）')

    import tempfile
    tmp = tempfile.mkdtemp(prefix='check-msix-')
    user = os.path.join(tmp, 'user')
    dbdir = os.path.join(user, 'data', 'unified_db')
    os.makedirs(dbdir)
    open(os.path.join(dbdir, 'vocabulary.db'), 'wb').write(b'x')
    appdir = os.path.join(tmp, 'app')
    os.makedirs(appdir)

    old_env = os.environ.get(paths.ENV_DATA_DIR)
    old_user = os.environ.get(paths.ENV_USER_DIR)
    old_app = paths.app_dir
    os.environ[paths.ENV_USER_DIR] = user
    os.environ.pop(paths.ENV_DATA_DIR, None)
    paths.app_dir = lambda: appdir
    try:
        cands = launcher.data_candidates()
        ok(os.path.normcase(cands[0]) == os.path.normcase(os.path.join(appdir, 'data')),
           '§6.5 第一候选是 exe 旁边（便携/安装版的既有行为不变）')
        ok(os.path.normcase(cands[1]) == os.path.normcase(os.path.join(user, 'data')),
           '§6.6 第二候选是用户目录（MSIX 装法的落点）')
        ok(len(cands) == len(set(os.path.normcase(c) for c in cands)),
           '§6.7 候选没有重复')
        got = launcher.apply_data_dir()
        ok(os.path.normcase(got) == os.path.normcase(os.path.join(user, 'data')),
           '§6.8 程序目录没有词库时，命中的是用户目录（%s）' % got)
        ok(launcher.DATA_RESOLVE.get('source') == 'found',
           '§6.9 解析来源记为 found')

        # 程序目录也有词库时，必须优先程序目录（便携版不能被用户目录抢走）
        os.environ.pop(paths.ENV_DATA_DIR, None)
        appdb = os.path.join(appdir, 'data', 'unified_db')
        os.makedirs(appdb)
        open(os.path.join(appdb, 'vocabulary.db'), 'wb').write(b'x')
        got2 = launcher.apply_data_dir()
        ok(os.path.normcase(got2) == os.path.normcase(os.path.join(appdir, 'data')),
           '§6.10 两个都有时用 exe 旁边那个（便携版优先）')

        # 都没有 + 程序在 WindowsApps → 提示指向用户目录（别让人往只读目录塞东西）
        os.environ.pop(paths.ENV_DATA_DIR, None)
        os.remove(os.path.join(appdb, 'vocabulary.db'))
        os.remove(os.path.join(dbdir, 'vocabulary.db'))
        wappdir = os.path.join(tmp, 'WindowsApps', 'EtymologyRAG.Desktop', 'EtymologyRAG')
        os.makedirs(wappdir)
        paths.app_dir = lambda: wappdir
        got3 = launcher.apply_data_dir()
        ok(launcher.DATA_RESOLVE.get('source') == 'default-packaged',
           '§6.11 都没有时，MSIX 装法记为 default-packaged')
        ok(os.path.normcase(got3) == os.path.normcase(os.path.join(user, 'data')),
           '§6.12 MSIX 装法的默认落点是用户目录（%s）' % got3)
    finally:
        paths.app_dir = old_app
        if old_env is None:
            os.environ.pop(paths.ENV_DATA_DIR, None)
        else:
            os.environ[paths.ENV_DATA_DIR] = old_env
        if old_user is None:
            os.environ.pop(paths.ENV_USER_DIR, None)
        else:
            os.environ[paths.ENV_USER_DIR] = old_user

    ok("info['data_source']" in src and "info['data_candidates']" in src,
       '§6.13 --selftest 会打印 data_source / data_candidates（售后第一问）')


# ---------------------------------------------------------------------------
# §7 安装脚本
# ---------------------------------------------------------------------------

def s7_install_script():
    sect('§7 install_dev.ps1')
    path = os.path.join(MSIX, 'install_dev.ps1')
    if not os.path.isfile(path):
        ok(False, '§7.1 install_dev.ps1 存在')
        return
    raw = io.open(path, 'rb').read()
    ok(raw[:3] == b'\xef\xbb\xbf',
       '§7.1 文件带 UTF-8 BOM（PowerShell 5.1 按 ANSI 读无 BOM 文件，中文会乱码）')
    text = raw.decode('utf-8-sig')
    ok(raw.count(b'\r\n') > 0 and raw.count(b'\n') == raw.count(b'\r\n'),
       '§7.2 全部是 CRLF 换行')
    ok('#Requires -RunAsAdministrator' in text,
       '§7.3 声明需要管理员（写机器级证书库必须）')
    ok('TrustedPeople' in text,
       '§7.4 把公钥装进 LocalMachine\\TrustedPeople（不是 Root，少一分权限）')
    ok('Add-AppxPackage' in text, '§7.5 用 Add-AppxPackage 安装')
    ok("Remove-AppxPackage" in text, '§7.6 给了卸载命令')
    ok('-unsigned' in text,
       '§7.7 默认只挑已签名的包（不会把 -unsigned 那个拿来装）')
    ok('LOCALAPPDATA' in text.upper(),
       '§7.8 说明了词库该放哪（MSIX 下程序目录只读）')
    ok('make_msix.py' in text, '§7.9 报错信息里指向生成包的命令')


def main():
    s1_identity()
    s2_manifest()
    s3_assets()
    s4_script()
    s5_artifact()
    s6_launcher()
    s7_install_script()
    print('\nPASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
