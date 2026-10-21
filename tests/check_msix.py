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

    ok("FORBIDDEN = ('vocab_user.db'" in src,
       '§4.1 FORBIDDEN 钉的是可写库与密钥（词库本体改由 --with-data 显式放行）')
    ok('dbkey.hex' in src and 'translation_tm.db' in src,
       '§4.1b 密钥与翻译记忆库同样永不进包')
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

    # ── V11.91：词库进包从「禁止项」变成「受约束的选项」──────────────────────
    #    下面这些不是抄一遍源码，而是**每条都对应一种已经发生过或差一点发生的错**
    ok("'--with-data'" in src and "'--data-dir'" in src,
       '§4.15 词库进包必须显式声明（--with-data），没有别的路径能把它塞进去')
    ok('DATA_MANIFEST' in src and "'DATA_VERSION.json'" in src,
       '§4.16 进包清单只认 data/DATA_VERSION.json（按目录拷会把 sources/ 等 12 GB 打进去）')

    tree = ast.parse(src)
    # 反面：不许出现「walk(data_dir)」这种按目录遍历词库的写法。
    #   按目录遍历是这条线唯一的失控方式 —— 它会连 *.bak、vocab_user.db 一起带走。
    bad_walks = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == 'walk' and isinstance(node.func.value, ast.Name)
                and node.func.value.id == 'os' and node.args):
            continue
        first = node.args[0]
        name = getattr(first, 'id', None) or getattr(first, 'attr', '')
        if name in ('data_dir', 'DATA_DIR'):
            bad_walks.append(getattr(node, 'lineno', 0))
    ok(not bad_walks, '§4.17 打包脚本里没有 os.walk(词库目录)（清单是唯一来源，第 %s 行）'
       % (bad_walks or '—'))

    ok('_place' in src and 'os.link' in src,
       '§4.18 词库用硬链接进 staging（4.57 GB 每次拷一遍太慢，且容易塞满盘）')
    ok('return \'link\'' in src or "return 'link'" in src,
       '§4.19 _place 会报告到底链了还是拷了（跨卷时静默复制 4.5 GB 是灾难）')

    # 落点：`<app_prefix>\data`，与 exe **同层**。放到 `_internal\data` 会全绿但用户打不开
    ok('app_prefix, DATA_HEAD' in src,
       '§4.20 词库落在 <程序目录>\\data（与 exe 同层，launcher 候选 0 才拼得到）')
    m_dp = re.search(r'data_prefix\s*=\s*([^\n\r]+)', src)
    ok(bool(m_dp) and 'app_prefix' in m_dp.group(1) and 'DATA_HEAD' in m_dp.group(1)
       and 'startswith(data_prefix)' in src,
       '§4.21 precheck 判词库按 <app_prefix>/data 而不是裸 data/'
       '（按裸 data/ 判，`EtymologyRAG/data/...` 一个都认不出来，闸门等于不存在）')
    ok("'-withdata'" in src,
       '§4.22 带词库的包文件名有 -withdata（同版本下 18 MB 与 900 MB 名字必须能区分）')

    calls = {(getattr(n.func.value, 'id', ''), n.func.attr) for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    ok(('zf', 'testzip') not in calls,
       '§4.23 不再用 testzip 全量解压一遍（流式 sha256 读到 EOF 时 zipfile 自己校验 CRC）')
    ok(('zf', 'open') in calls,
       '§4.24 包内大条目走 zf.open 流式读（zf.read 4.534 GiB 会一次性进内存）')

    s4b_withdata_fixture()


def s4b_withdata_fixture():
    """用**假目录**跑一遍 stage/precheck：真词库 4.5 GB，拿它当夹具跑不起。"""
    import hashlib
    import json as _json
    import shutil
    import tempfile

    import make_msix

    base = tempfile.mkdtemp(prefix='msix-fixture-')
    old_stage = make_msix.STAGE
    make_msix.STAGE = os.path.join(base, 'stage')
    ident = {
        'name': 'Fixture.App', 'publisher': 'CN=Fixture', 'publisher_display_name': 'F',
        'display_name': 'F', 'description': 'F',
        'executable': 'EtymologyRAG\\EtymologyRAG.exe', 'architecture': 'x64',
        'min_version': '10.0.17763.0', 'max_version_tested': '10.0.22621.0',
        'language': 'en-us',
    }
    try:
        exe = os.path.join(base, 'exe')
        data = os.path.join(base, 'data')
        os.makedirs(os.path.join(exe, '_internal'))
        os.makedirs(os.path.join(data, 'unified_db'))
        with open(os.path.join(exe, 'EtymologyRAG.exe'), 'wb') as fp:
            fp.write(b'MZ' + b'\0' * 200)
        with open(os.path.join(exe, '_internal', 'python312.dll'), 'wb') as fp:
            fp.write(b'\0' * 1024)
        body = b'SQLite format 3\x00' + b'\x11' * 8192
        with open(os.path.join(data, 'unified_db', 'vocabulary.db'), 'wb') as fp:
            fp.write(body)
        manifest = os.path.join(data, 'DATA_VERSION.json')
        with open(manifest, 'w', encoding='utf-8') as fp:
            _json.dump({'data_version': '2099.01',
                        'databases': [{'path': 'unified_db/vocabulary.db',
                                       'bytes': len(body),
                                       'sha256': hashlib.sha256(body).hexdigest()}]}, fp)

        stage = make_msix.stage(exe, ident, '99.99.0.0', '000000', with_license=False,
                                with_data=True, data_dir=data)
        main_db = os.path.join(stage, 'EtymologyRAG', 'data', 'unified_db', 'vocabulary.db')
        ok(os.path.isfile(main_db), '§4.25 stage 把词库摆到 <app>\\data\\unified_db\\')
        ok(os.path.isfile(os.path.join(stage, 'EtymologyRAG', 'data',
                                       'DATA_VERSION.json')),
           '§4.26 清单跟着进包（包里能自证数据版本）')
        ok(os.stat(main_db).st_nlink > 1, '§4.27 同卷用硬链接（nlink=%d），不复制 4.57 GB'
           % os.stat(main_db).st_nlink)
        try:
            total = make_msix.precheck(stage, with_data=True, app_prefix='EtymologyRAG')
            passed = True
        except SystemExit:
            passed, total = False, 0
        ok(passed and total > 0, '§4.28 声明与内容一致时 precheck 通过（%.0f KB）'
           % (total / 1024.0))

        # 反向 A：声明没给，staging 里却有词库 → 必须红
        try:
            make_msix.precheck(stage, with_data=False, app_prefix='EtymologyRAG')
            red = False
        except SystemExit as exc:
            red = 'data/' in str(exc)
        ok(red, '§4.29 没给 --with-data 却有词库 → precheck 必须红（否则包的内容不可预期）')

        # 反向 B：声明给了，staging 里却没有词库 → 必须红
        empty = os.path.join(base, 'empty')
        os.makedirs(empty)
        shutil.copyfile(os.path.join(exe, 'EtymologyRAG.exe'),
                        os.path.join(empty, 'EtymologyRAG.exe'))
        try:
            make_msix.precheck(empty, with_data=True, app_prefix='EtymologyRAG')
            red = False
        except SystemExit as exc:
            red = '--with-data' in str(exc)
        ok(red, '§4.30 给了 --with-data 但包里没有词库 → precheck 必须红')

        # 反向 C：可写库混进 data/ —— **故意绕过 stage 直接塞**，
        #   因为 data_files() 只认清单，靠 stage 永远塞不进去（那样测等于没测）
        shutil.copyfile(os.path.join(data, 'unified_db', 'vocabulary.db'),
                        os.path.join(stage, 'EtymologyRAG', 'data', 'vocab_user.db'))
        try:
            make_msix.precheck(stage, with_data=True, app_prefix='EtymologyRAG')
            red = False
        except SystemExit as exc:
            red = 'vocab_user.db' in str(exc)
        ok(red, '§4.31 vocab_user.db 混进包 → 必须红（声明了 --with-data 也不行）')
        os.remove(os.path.join(stage, 'EtymologyRAG', 'data', 'vocab_user.db'))

        # 反向 D：清单与磁盘大小不符（清单过期）→ 拒绝打包
        with open(manifest, 'w', encoding='utf-8') as fp:
            _json.dump({'data_version': '2099.01',
                        'databases': [{'path': 'unified_db/vocabulary.db',
                                       'bytes': 123456789}]}, fp)
        try:
            make_msix.data_files(data)
            red = False
        except SystemExit as exc:
            red = '清单' in str(exc)
        ok(red, '§4.32 清单记的字节数与磁盘不符 → 拒绝（打出来的包会自证错误版本）')

        # 反向 E：清单里出现 ../ → 拒绝（不然能借清单把任意文件打进包）
        with open(manifest, 'w', encoding='utf-8') as fp:
            _json.dump({'data_version': '2099.01',
                        'databases': [{'path': '../exe/EtymologyRAG.exe', 'bytes': 202}]}, fp)
        try:
            make_msix.read_data_manifest(data)
            red = False
        except SystemExit:
            red = True
        ok(red, '§4.33 清单里出现 .. 路径 → 拒绝（清单不许指到 data/ 外面）')
    finally:
        make_msix.STAGE = old_stage
        shutil.rmtree(base, ignore_errors=True)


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

    # V11.91：一个版本号下有**两族**产物（词库在包内 / 不在包内），
    # 所以按族各取最新的一个来查。判据一律从**文件名**推：名字说什么，内容就必须是什么。
    for family in ('withdata', 'plain'):
        pool = [p for p in pkgs if ('-withdata' in os.path.basename(p)) == (family == 'withdata')]
        signed = [p for p in pool if '-unsigned' not in p]
        cand = signed or pool
        if not cand:
            skip('§5.* 还没有「%s」这一族的包' % family)
            continue
        pkg = max(cand, key=os.path.getmtime)
        s5_one(pkg, msix_version, family, has_signed=bool(signed))


def s5_one(pkg, msix_version, family, has_signed=True):
    import make_msix
    name = os.path.basename(pkg)
    arch = make_msix.load_identity()['architecture']
    want_tags = ('-withdata' if family == 'withdata' else '') + \
                ('' if '-unsigned' not in name else '-unsigned')
    ok(pkg.endswith('_%s_%s%s.msix' % (msix_version, arch, want_tags)),
       '§5.1 最新包的文件名带当前版本与内容标签（%s）' % name)

    size = os.path.getsize(pkg)
    if family == 'withdata':
        ok(400 * 1024 ** 2 < size < 3 * 1024 ** 3,
           '§5.2 带词库的包 %.0f MB 在 400 MB…3 GB 之间（实测 891 MB）' % (size / 1024.0 ** 2))
    else:
        ok(size < 300 * 1024 * 1024,
           '§5.2 不带词库的包 %.1f MB < 300 MB（词库没被打进来）' % (size / 1024.0 ** 2))

    ident = make_msix.load_identity()
    app_dir = os.path.dirname(ident['executable']).replace('\\', '/')
    _ver, items = make_msix.read_data_manifest()
    want_data = {('%s/data/%s' % (app_dir, rel)).lower() for rel, _s in items}
    want_data.add(('%s/data/DATA_VERSION.json' % app_dir).lower())

    with zipfile.ZipFile(pkg) as zf:
        names = [n.replace('\\', '/') for n in zf.namelist()]
        low = [n.lower() for n in names]
        ok('AppxManifest.xml' in names, '§5.3 包内有 AppxManifest.xml')
        ok('AppxBlockMap.xml' in names, '§5.4 包内有 AppxBlockMap.xml（否则装到一半报损坏）')
        manifest = zf.read('AppxManifest.xml').decode('utf-8', 'replace')
        ok(('Version="%s"' % msix_version) in manifest,
           '§5.5 包内清单的版本是 %s' % msix_version)
        data_names = [n for n in low if '/data/' in n or n.startswith('data/')]
        writable = [n for n in low
                    if 'vocab_user' in n or 'translation_tm' in n or 'dbkey.hex' in n]
        ok(not writable, '§5.6 包里没有可写库 / 密钥（%s）' % (writable[:3] or '无'))
        if family == 'withdata':
            ok(set(data_names) == want_data,
               '§5.7 带词库的包：data/ 下恰好是清单那 %d 个库 + 清单自身（多 %s / 少 %s）'
               % (len(items),
                  sorted(set(data_names) - want_data)[:3] or '无',
                  sorted(want_data - set(data_names))[:3] or '无'))
            sizes = {n.lower(): zf.getinfo(n).file_size for n in names}
            total = sum(sizes.get(k, 0) for k in want_data)
            ok(total == sum(s for _r, s in items) + os.path.getsize(
                   os.path.join(ROOT, 'data', 'DATA_VERSION.json')),
               '§5.8 包内词库原始字节 %.3f GiB，与清单合计一致' % (total / 1024.0 ** 3))
        else:
            ok(not data_names, '§5.7 不带词库的包里一个 data/ 文件都没有（%s）'
               % (data_names[:3] or '无'))
        exe_rel = ident['executable'].replace('\\', '/')
        ok(exe_rel in names, '§5.9 包内有 %s' % exe_rel)
        has_sig = 'AppxSignature.p7x' in names
    if '-unsigned' in name:
        ok(not has_sig, '§5.10 未签名包里没有 AppxSignature.p7x（名实相符）')
    elif '-unsigned' not in name:
        ok(has_sig, '§5.11 已签名包里有 AppxSignature.p7x')
    if not has_signed:
        skip('§5.12 这一族还没有已签名的包（只跑过 --no-sign）')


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
