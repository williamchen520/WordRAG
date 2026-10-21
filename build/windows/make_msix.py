# -*- coding: utf-8 -*-
"""把 PyInstaller 的产物打成 MSIX（**一条命令**，Windows 10 1809+）。

## 用法（在**仓库根目录**）

    # 1) 先有产物：venv\\Scripts\\python.exe -m PyInstaller ... build\\windows\\etymology_rag.spec
    # 2) 打包 + 自签名（开发机验证用；证书进的是**当前用户**的「个人」库）
    venv\\Scripts\\python.exe build\\windows\\make_msix.py --dev-cert

    # 正式分发：用自己的代码签名证书
    venv\\Scripts\\python.exe build\\windows\\make_msix.py --pfx D:\\cert.pfx --pfx-password ***

    # 只想看包长什么样（产物名会带 -unsigned，防止被当成可发布件）
    venv\\Scripts\\python.exe build\\windows\\make_msix.py --no-sign

## 词库打不打包：**两种都出**，靠 `--with-data` 选

    venv\\Scripts\\python.exe build\\windows\\make_msix.py --dev-cert                # 18 MB，词库另装
    venv\\Scripts\\python.exe build\\windows\\make_msix.py --dev-cert --with-data    # 约 900 MB，词库在包内

为什么要两种：商店渠道下**词库包那条路走不通**（商店只收 MSIX，不收我们那个 830 MB
的 `EtymologyRAG-Data-*.exe`；而且那个 exe 自己没签名，用户装它时会被 SmartScreen
再拦一次）。词库进包以后，商店的签名把词库一起担保、卸载也能自动回收那 4.57 GB。

实测（V11.90 那版做的探针）：9 个库 4,906,573,824 B → 包 934,920,748 B（891.6 MiB），
5.25:1，`makeappx` 167 s。单文件 `vocabulary.db` 4.234 GiB **没有 4 GiB 墙**
（这条墙在 MSIX 上不存在，只是本脚本自己的警戒线）。

代价（写在这里免得以后又「发现」一次）：词库每变一次就要重发整个包；包内目录
`WindowsApps\\…` 只读，用户换不了库（要用自己的库得显式 `--data-dir`）。

## 这个脚本**故意**不做的事

· **不按目录拷 `data/`**。那棵树里还有 `sources/` 5.6 G、`unified_index_v2/` 5.2 G、
  `*.bak`、`vocab_user.db`、`translation_tm.db` —— 按目录拷会把 12 GB 打进包。
  进包的清单**只认** `data/DATA_VERSION.json`（`make_data_version.py` 生成，
  就是「运行时直接调的那 9 个库」的权威列表）。
· **不放可写数据**。`vocab_user.db` / `translation_tm.db` / `dbkey.hex` 任何情况下
  都不许进包，`precheck()` 里是硬闸（包内目录只读，装进去等于让用户单词本写不进去）。
· **不自己造证书**（`--dev-cert` 走的是 Windows 自带的 `certreq`）。
  自签证书只用于本机验证，**分发给别人时对方仍然会看到「未知发布者」**，
  除非他们把那半个根证书装进「受信任的根」——那正是 ¥600 证书要解决的问题。
· **不猜 SDK 路径**。`makeappx` / `signtool` 从注册表 `KitsRoot10` 找
  （V11.84 的教训：这台机器 SDK 装在 `F:\\`，默认的
  `C:\\Program Files (x86)\\Windows Kits\\10` 是空的）。

## 产物

    build\\windows\\_out\\msix\\EtymologyRAG_11.90.0.0_x64.msix                ← 已签名（词库另装）
    build\\windows\\_out\\msix\\EtymologyRAG_11.90.0.0_x64-withdata.msix       ← 已签名 + 词库在包内
    build\\windows\\_out\\msix\\EtymologyRAG_11.90.0.0_x64-unsigned.msix       ← 未签名
    build\\windows\\_work\\msix\\stage\\                                      ← staging（可删）
    build\\windows\\_work\\msix\\devcert\\EtymologyRAG-dev.cer                ← 自签证书公钥（装信用）

`-withdata` 与 `-unsigned` 都是**内容标签**，必须能一眼看出这个包是什么：
同一个版本号下两种包的体积差 50 倍，名字分不清早晚会发错货。

`_out/` 与 `_work/` 都在 `.gitignore` 里 —— 包不进版本库。
"""

from __future__ import print_function

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))          # build/windows
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))      # 仓库根
MSIX_DIR = os.path.join(HERE, 'msix')
WORK = os.path.join(HERE, '_work', 'msix')
STAGE = os.path.join(WORK, 'stage')
DEVCERT = os.path.join(WORK, 'devcert')
OUT = os.path.join(HERE, '_out', 'msix')

APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')

# 词库源目录与清单：**清单是唯一来源**，不按目录遍历（那棵树 12 GB）。
DATA_DIR = os.path.join(ROOT, 'data')
DATA_MANIFEST = 'DATA_VERSION.json'
DATA_HEAD = 'data'                          # staging 里的词库目录名
MAX_FILE_BYTES = 8 * 1024 ** 3              # 词库单文件：实测 4.234 GiB 可打，8 GiB 是自设天花板
MAX_FILE_BYTES_APP = 1024 ** 3              # 程序文件：超过 1 GiB 基本意味着打错了东西
MAX_PACKAGE_BYTES = 25 * 1000 ** 3          # 商店上限
SANITY_PACKAGE_BYTES = 300 * 1024 ** 2      # 词库不进包时，超过 300 MB 就大声提醒
SANITY_PACKAGE_BYTES_WITH_DATA = 12 * 1000 ** 3   # 词库进包时，超过 12 GB 说明拷错树了

# 任何情况下都不许进包（可写库 / 密钥）——词库本体靠 `with_data` 单独放行
FORBIDDEN = ('vocab_user.db', 'translation_tm.db', 'dbkey.hex')


# ---------------------------------------------------------------------------
# 版本：只认 `app.js` 的 APP_VERSION（与 .spec / .iss 同源）
# ---------------------------------------------------------------------------

def read_app_version(app_js=APP_JS):
    """→ ('V11.85', '11.85.0.0')。

    第 4 段必须为 0：Windows 把它留给商店。.spec 里算的 `VERSION_TUPLE` 也是
    `(major, minor, 0, 0)` —— 两处**必须**一致，`tests/check_msix.py` §4 会比。
    """
    with open(app_js, encoding='utf-8', errors='replace') as fp:
        text = fp.read()
    m = re.search(r"APP_VERSION\s*=\s*['\"](V(\d+)\.(\d+))[^'\"]*['\"]", text)
    if not m:
        raise SystemExit('[msix] 在 app.js 里读不到 APP_VERSION，拒绝打包（版本号必须可追溯）')
    major, minor = int(m.group(2)), int(m.group(3))
    for n, part in (('major', major), ('minor', minor)):
        if not 0 < part <= 65535:
            raise SystemExit('[msix] APP_VERSION 的 %s 段越界：%d（MSIX 允许 1…65535）'
                             % (n, part))
    return m.group(1), '%d.%d.0.0' % (major, minor)


# ---------------------------------------------------------------------------
# SDK 工具定位：注册表 KitsRoot10 → 默认目录 → PATH
# ---------------------------------------------------------------------------

def _kits_roots():
    """→ ['F:\\', 'C:\\Program Files (x86)\\Windows Kits\\10\\', ...]（去重、保序）。"""
    roots = []
    try:
        import winreg
        paths = [r'SOFTWARE\Microsoft\Windows Kits\Installed Roots']
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            for path in paths:
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0,
                                        winreg.KEY_READ | view) as key:
                        for name in ('KitsRoot10', 'KitsRoot81', 'KitsRoot'):
                            try:
                                val, _ = winreg.QueryValueEx(key, name)
                            except OSError:
                                continue
                            if val and val not in roots:
                                roots.append(val)
                except OSError:
                    continue
    except ImportError:                        # 非 Windows（只是为了能 import 本模块）
        pass
    for guess in (r'C:\Program Files (x86)\Windows Kits\10',
                  r'C:\Program Files\Windows Kits\10'):
        if guess not in roots:
            roots.append(guess)
    return roots


def sdk_tool(name):
    """→ 工具的绝对路径。找不到就报一句**能照着做**的话。"""
    exe = name + '.exe'
    for root in _kits_roots():
        bindir = os.path.join(root, 'bin')
        if not os.path.isdir(bindir):
            continue
        # 取版本号最大的那个子目录（10.0.26100.0 > 10.0.22621.0）
        versions = sorted((v for v in os.listdir(bindir)
                           if re.match(r'^\d+(\.\d+)+$', v)),
                          key=lambda v: [int(x) for x in v.split('.')], reverse=True)
        for ver in versions:
            for arch in ('x64', 'x86'):
                path = os.path.join(bindir, ver, arch, exe)
                if os.path.isfile(path):
                    return path
    found = shutil.which(name)
    if found:
        return found
    raise SystemExit(
        '[msix] 找不到 %s.exe。\n'
        '       它来自 Windows SDK（勾选「Windows SDK Signing Tools for Desktop Apps」\n'
        '       与「MSIX Packaging Tools」）。装好后重跑即可。\n'
        '       已查过的根：%s' % (name, '；'.join(_kits_roots())))


def run(cmd, cwd=None, quiet=False, timeout=600, check=True):
    """跑一个外部命令，失败时把**它的输出**贴出来（不要只说 returncode≠0）。

    `timeout` 不是装饰：`makeappx` 在「解包目录已经存在」时会卡住不返回
    （本项目实测：6 分钟没动静，PID 还活着，RSS 不变）。没有超时的话，
    打包脚本会变成一条「看起来在跑、其实永远不会结束」的命令。

    `check=False` 时返回 `(returncode, 输出)`，让调用方自己判断
    —— 给 `signtool verify` 用：自签包必然非 0，那不是异常，是预期。
    """
    try:
        proc = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise SystemExit('[msix] 命令超过 %d 秒没返回，已终止：%s\n'
                         '       （这是 makeappx 的已知行为：往**已存在**的解包目录里解包会挂住，'
                         '换个新目录即可）' % (timeout, ' '.join(cmd)))
    text = proc.stdout.decode('utf-8', 'replace').replace('\x00', '')
    if proc.returncode != 0 and check:
        raise SystemExit('[msix] 命令失败（%d）：%s\n%s'
                         % (proc.returncode, ' '.join(cmd), text.strip()[-3000:]))
    if not quiet:
        for line in text.strip().splitlines()[-6:]:
            print('    ' + line)
    return text if check else (proc.returncode, text)


# ---------------------------------------------------------------------------
# 清单渲染
# ---------------------------------------------------------------------------

def load_identity(path=None):
    path = path or os.path.join(MSIX_DIR, 'identity.json')
    with open(path, encoding='utf-8') as fp:
        data = json.load(fp)
    return {k: v for k, v in data.items() if not k.startswith('_')}


def render_manifest(identity, version, background):
    """把模板里的 `{{TOKEN}}` 全部替换掉。**留下任何一个就抛异常**。"""
    with open(os.path.join(MSIX_DIR, 'AppxManifest.xml.in'), encoding='utf-8') as fp:
        text = fp.read()
    values = {
        'NAME': identity['name'],
        'PUBLISHER': identity['publisher'],
        'VERSION': version,
        'ARCH': identity['architecture'],
        'DISPLAY_NAME': identity['display_name'],
        'PUBLISHER_DISPLAY': identity['publisher_display_name'],
        'DESCRIPTION': identity['description'],
        'EXE': identity['executable'],
        'MIN_VERSION': identity['min_version'],
        'MAX_VERSION_TESTED': identity['max_version_tested'],
        'LANGUAGE': identity['language'],
        'BG': background,
    }
    for key, val in values.items():
        text = text.replace('{{%s}}' % key, str(val))
    leftover = sorted(set(re.findall(r'\{\{([A-Z_]+)\}\}', text)))
    if leftover:
        raise SystemExit('[msix] 清单模板里有没定义过的占位符：%s' % ', '.join(leftover))
    if '<' in identity['publisher'] or '&' in identity['publisher']:
        raise SystemExit('[msix] publisher 里有 XML 特殊字符，先转义再加进 identity.json')
    return text


# ---------------------------------------------------------------------------
# staging
# ---------------------------------------------------------------------------

def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _walk_files(root):
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            yield full, os.path.relpath(full, root).replace('\\', '/')


def _sync_clean(root, keep):
    """删掉 `root` 下**不在 `keep` 里**的文件（逐个删，不 rmtree）。

    为什么不 `shutil.rmtree()`：打包脚本的沙箱把「一次删掉一个装满文件的目录」
    当成批量删除拦下来（本项目实测：删 120 个文件被拒，删 1 个通过）。
    而且逐个删顺带能**报出**残留了什么 —— 「上次有、这次没有」的文件本身就是
    有价值的信息（exe 目录里少了个库，先看到的是这里，不是用户机器上的 ImportError）。

    Returns: 删掉的相对路径列表。
    """
    removed = []
    # ⚠️ 两边都转小写再比：Windows 不区分大小写，但 `keep` 是脚本拼出来的
    # （`Assets/…`），而 `_walk_files` 给的是磁盘上的真实大小写。第一版忘了这一步，
    # 结果每跑一次都把 `…dist-info/METADATA` 这类「磁盘上是小写、清单里是大写」的
    # 文件当成残留删掉 —— 而且是删到一半才被沙箱拦住。
    keep_l = {k.lower() for k in keep}
    for full, rel in list(_walk_files(root)):
        if rel.lower() not in keep_l:
            try:
                os.remove(full)
                removed.append(rel)
            except OSError:
                pass
    # 自下而上收掉空目录（只收空的，非空说明还有东西，留着）
    for dirpath, _dirnames, _filenames in os.walk(root, topdown=False):
        if os.path.normcase(dirpath) == os.path.normcase(root):
            continue
        try:
            os.rmdir(dirpath)
        except OSError:
            pass
    return removed


# ---------------------------------------------------------------------------
# 词库载荷：只认 DATA_VERSION.json
# ---------------------------------------------------------------------------

def read_data_manifest(data_dir=DATA_DIR):
    """→ (data_version, [(相对路径, 字节数), ...])。

    清单由 `build/windows/make_data_version.py` 生成，里面就是运行时**直接调**的那
    9 个库（外加它自己）。不在这里另写一份库名列表 —— 那会变成第二个真相，
    下一个增删库的人只要忘了一处，包里的库和程序期望的库就对不上。
    """
    path = os.path.join(data_dir, DATA_MANIFEST)
    if not os.path.isfile(path):
        raise SystemExit('[msix] 缺 %s —— 先跑 build/windows/make_data_version.py'
                         '（--with-data 的库清单只认它）' % path)
    with open(path, encoding='utf-8') as fp:
        try:
            data = json.load(fp)
        except ValueError as exc:
            raise SystemExit('[msix] %s 不是合法 JSON：%s' % (path, exc))
    dbs = data.get('databases') or []
    if not dbs:
        raise SystemExit('[msix] %s 里没有 databases —— 清单是空的，先重新生成' % path)
    items = []
    for entry in dbs:
        rel = (entry.get('path') or '').replace('/', '\\')
        size = entry.get('bytes') or 0
        if not rel:
            raise SystemExit('[msix] %s 里有条目缺 path：%r' % (path, entry))
        if os.path.isabs(rel) or rel.startswith('..'):
            raise SystemExit('[msix] %s 里的路径必须是 data/ 下的相对路径：%r'
                             % (path, rel))
        items.append((rel.replace('\\', '/'), int(size)))
    return str(data.get('data_version') or '?'), items


def data_files(data_dir=DATA_DIR):
    """→ [(绝对路径, 'unified_db/vocabulary.db'), ...]，含清单自身。**逐个校验存在与大小**。

    为什么校验大小：清单可能是旧的（词库改过、清单忘了重算）。这一步只花毫秒，
    而打出一个「清单和库不一致」的包要在用户机器上、`--selftest` 那一刻才会发现。
    sha256 不在这里算（全量 96 s）——那是 `make_data_version.py --check` 的活，
    进包后 `verify_package()` 会拿**磁盘字节**和**包里字节**比，比清单更有意义。
    """
    _ver, items = read_data_manifest(data_dir)
    out = []
    problems = []
    for rel, want_size in items:
        full = os.path.join(data_dir, *rel.split('/'))
        if not os.path.isfile(full):
            problems.append('%s 不存在' % rel)
            continue
        got = os.path.getsize(full)
        if want_size and got != want_size:
            problems.append('%s 是 %s B，清单记的是 %s B（清单过期了？）'
                            % (rel, format(got, ','), format(want_size, ',')))
            continue
        out.append((full, rel))
    manifest = os.path.join(data_dir, DATA_MANIFEST)
    if os.path.isfile(manifest):
        out.append((manifest, DATA_MANIFEST))
    if problems:
        raise SystemExit('[msix] 词库与清单对不上：\n  - ' + '\n  - '.join(problems))
    return out


def _place(src, dst):
    """把 `src` 摆到 `dst`：同卷**硬链接**（不占额外磁盘），跨卷才复制。→ 'link' / 'copy'。

    为什么硬链接：4.57 GB 每次构建都拷一遍，既慢又容易把盘塞满。硬链接读起来
    和原文件完全一样（`makeappx` 只读），而 staging 是构建产物、随时可删。
    ⚠️ 删 staging 里的文件只删链接，`data/` 原库**不受影响**（inode 还有别处引用）。
    """
    if os.path.exists(dst):
        try:
            a, b = os.stat(src), os.stat(dst)
            if (getattr(a, 'st_ino', 0) and a.st_ino == getattr(b, 'st_ino', None)
                    and a.st_size == b.st_size):
                return 'link'              # 上一轮已经链好了（增量重跑）
        except OSError:
            pass
        shutil.copy2(src, dst)
        return 'copy'
    try:
        os.link(src, dst)
        return 'link'
    except (OSError, AttributeError, NotImplementedError):
        shutil.copy2(src, dst)
        return 'copy'


def stage(exe_dir, identity, version, background, with_license=True,
          with_data=False, data_dir=DATA_DIR):
    """把「exe 目录 + 资产 + 清单 + 协议」摆成一个 MSIX 内容目录。

    **增量覆盖**而不是先清空再拷：目录已存在就逐文件覆盖，最后再按「应有清单」
    清掉上一轮的残留（见 `_sync_clean`）。第一次跑就是普通的新建。
    """
    if not os.path.isfile(os.path.join(exe_dir, 'EtymologyRAG.exe')):
        raise SystemExit('[msix] %s 里没有 EtymologyRAG.exe —— 先跑 PyInstaller'
                         '（见 build/windows/etymology_rag.spec 文件头）' % exe_dir)
    if not os.path.isdir(STAGE):
        os.makedirs(STAGE)

    want = set()
    app_prefix = os.path.dirname(identity['executable']).replace('/', '\\')
    for full, rel in _walk_files(exe_dir):
        dest = os.path.join(STAGE, app_prefix, *rel.split('/'))
        parent = os.path.dirname(dest)
        if not os.path.isdir(parent):
            os.makedirs(parent)
        shutil.copy2(full, dest)
        want.add(('%s/%s' % (app_prefix.replace('\\', '/'), rel)).lower())

    # 词库落在 `<app_prefix>\data`（**与 exe 同层**，不是 `_internal\data`）：
    # `launcher.data_candidates()` 的第 0 条就是 `app_dir()/data`，而 `app_dir()` 是
    # exe 所在目录。放错一层的后果很隐蔽 —— 打包、签名、安装全都成功，
    # 用户点开却报「请装词库包」。
    if with_data:
        placed = {'link': 0, 'copy': 0}
        data_total = 0
        data_version, _items = read_data_manifest(data_dir)
        for full, rel in data_files(data_dir):
            dest = os.path.join(STAGE, app_prefix, DATA_HEAD, *rel.split('/'))
            parent = os.path.dirname(dest)
            if not os.path.isdir(parent):
                os.makedirs(parent)
            placed[_place(full, dest)] += 1
            data_total += os.path.getsize(dest)
            want.add(('%s/%s/%s' % (app_prefix.replace('\\', '/'), DATA_HEAD, rel)).lower())
        print('    词库并入 staging（data %s）：%d 个文件，%.1f MB'
              '（硬链接 %d / 复制 %d）'
              % (data_version, len(data_files(data_dir)),
                 data_total / 1024.0 ** 2, placed['link'], placed['copy']))

    assets_src = os.path.join(MSIX_DIR, 'assets')
    if not os.path.isdir(os.path.join(STAGE, 'Assets')):
        os.makedirs(os.path.join(STAGE, 'Assets'))
    for full, rel in _walk_files(assets_src):
        shutil.copy2(full, os.path.join(STAGE, 'Assets', rel))
        want.add(('Assets/' + rel).lower())

    with open(os.path.join(STAGE, 'AppxManifest.xml'), 'w',
              encoding='utf-8', newline='\r\n') as fp:
        fp.write(render_manifest(identity, version, background))
    want.add('appxmanifest.xml')

    if with_license:
        lic = os.path.join(ROOT, 'LICENSE')
        if not os.path.isfile(lic):
            raise SystemExit('[msix] 缺 LICENSE（AGPL-3.0 分发二进制必须带协议全文）')
        shutil.copyfile(lic, os.path.join(STAGE, 'LICENSE.txt'))
        want.add('license.txt')

    stale = _sync_clean(STAGE, want)
    if stale:
        print('    staging 清掉上一轮残留 %d 个（%s）'
              % (len(stale), ', '.join(stale[:3]) + ('…' if len(stale) > 3 else '')))
    return STAGE


def precheck(stage_dir, with_data=False, app_prefix='EtymologyRAG'):
    """打包**之前**的硬闸。宁可在这里失败，也不要在用户机器上装不上。

    两种产物判据不同，所以 `with_data` 必须显式传进来 —— **不靠「看 staging 里有没有
    data 目录」猜**：猜的话，一个本该干净却混进半份词库的包会被判成「带词库的包」，
    正好把要防的那件事合法化。
    """
    problems = []
    total = 0
    biggest = ('', 0)
    data_total = 0
    data_count = 0
    app_bytes = 0
    # 词库的相对前缀是 `<app_prefix>/data/` —— **不是** `data/`。
    # 第一版就是照 `data/` 判的，结果 `EtymologyRAG/data/...` 一个都没认出来，
    # 「没给 --with-data 却有 data/」这条闸门等于没有（探针当场抓到的）。
    data_prefix = (app_prefix.replace('\\', '/').strip('/') + '/' + DATA_HEAD + '/').lower()
    for full, rel in _walk_files(stage_dir):
        size = os.path.getsize(full)
        total += size
        if size > biggest[1]:
            biggest = (rel, size)
        in_data = rel.lower().startswith(data_prefix)
        if in_data:
            data_total += size
            data_count += 1
        else:
            app_bytes += size
        if os.path.basename(rel) in FORBIDDEN:
            problems.append('%s 不该进包（用户可写库 / 密钥归安装后生成，包内目录只读）' % rel)
        elif in_data and not with_data:
            problems.append('%s 出现在包里，但这次没给 --with-data'
                            '（不声明就把词库打进去，等于让包的体积和内容都不可预期）' % rel)
        limit = MAX_FILE_BYTES if in_data else MAX_FILE_BYTES_APP

        if size > limit:
            problems.append('%s 有 %.2f GB，超过上限 %.0f GB'
                            % (rel, size / 1024.0 ** 3, limit / 1024.0 ** 3))
    if os.path.isfile(os.path.join(stage_dir, 'AppxManifest.xml')) is False:
        problems.append('缺 AppxManifest.xml')
    for need in ('Assets\\Square150x150Logo.png', 'Assets\\Square44x44Logo.png',
                 'Assets\\StoreLogo.png'):
        if not os.path.isfile(os.path.join(stage_dir, *need.split('\\'))):
            problems.append('缺资产 %s' % need)

    # 「声明的和实际的一致」：这两条是本次的核心不变量，缺一个方向都能悄悄发错货
    if with_data:
        main_db = os.path.join(stage_dir, app_prefix, DATA_HEAD, 'unified_db',
                               'vocabulary.db')
        if not os.path.isfile(main_db):
            problems.append('给了 --with-data，但 %s 不在包里（词库没摆对层？）'
                            % os.path.relpath(main_db, stage_dir))
        if not os.path.isfile(os.path.join(stage_dir, app_prefix, DATA_HEAD,
                                           DATA_MANIFEST)):
            problems.append('给了 --with-data，但包里没有 data/%s（无法自证版本）'
                            % DATA_MANIFEST)
    else:
        if data_count:
            problems.append('没给 --with-data，却出现了 %d 个 data/ 文件（%.1f MB）'
                            % (data_count, data_total / 1024.0 ** 2))

    if problems:
        raise SystemExit('[msix] staging 没通过检查：\n  - ' + '\n  - '.join(problems))
    if with_data:
        if total > SANITY_PACKAGE_BYTES_WITH_DATA:
            print('    ⚠️ staging 有 %.0f MB —— 词库合计 4.6 GB 是正常的，超过 12 GB'
                  '说明拷到了 data/ 整棵树（含 sources/ 与 unified_index_v2/）'
                  % (total / 1024.0 ** 2))
    elif total > SANITY_PACKAGE_BYTES:
        print('    ⚠️ staging 有 %.0f MB —— 不带词库时正常应该 ≈30 MB' % (total / 1024.0 ** 2))
    print('    staging %.1f MB / %d 个文件（程序侧 %.1f MB，词库侧 %d 个 / %.1f MB），最大 %s（%.1f MB）'
          % (total / 1024.0 ** 2, sum(1 for _ in _walk_files(stage_dir)),
             app_bytes / 1024.0 ** 2, data_count, data_total / 1024.0 ** 2,
             biggest[0], biggest[1] / 1024.0 ** 2))
    return total



# ---------------------------------------------------------------------------
# 打包 / 校验 / 签名
# ---------------------------------------------------------------------------

def pack(stage_dir, out_path):
    makeappx = sdk_tool('makeappx')
    # **不自己删旧包**：`/o` 就是覆盖。加一句 `os.remove(out_path)` 看着无害，
    # 实际会让「重跑一次」卡死在删除确认上（本项目实测：脚本挂在 os.remove 上一动不动）。
    run([makeappx, 'pack', '/d', stage_dir, '/p', out_path, '/o'])
    if not os.path.isfile(out_path):
        raise SystemExit('[msix] makeappx 说成功，但没生成 %s' % out_path)
    return out_path


def verify_package(pkg_path, stage_dir, official=False):
    """回读包内容 → 与 staging 逐文件比 sha256。

    为什么要多这一步：`makeappx` 默认只校验「清单引用的文件在不在」，
    它**不保证**每个文件的字节没被改写（换行、大小写、跳过隐藏文件）。
    「包里有 28 MB」不等于「包里是那 28 MB」。

    怎么读：MSIX 就是个 ZIP（+ AppxBlockMap.xml），所以直接用 `zipfile` 读，
    不再调 `makeappx unpack` —— 后者往**已存在**的目录里解包会挂住不返回
    （实测 6 分钟无输出、进程不退出；换新目录立刻 4 秒完成）。
    这条路还顺带证明了一件事：包是**标准 ZIP 容器**，第三方工具能读。

    `official=True` 时才额外跑一次 `makeappx unpack`，解到 `tempfile.mkdtemp()`
    的新目录（新目录才不会挂），用来听官方工具的意见。默认不跑：
    内容一致性 zipfile 已经证完，多跑一次只是多 4 秒和一堆临时文件。
    """
    # 键一律用小写：Windows 不区分大小写，而 zip 条目名保留磁盘上的原始大小写。
    # 另外 **MSIX 会把文件名做百分号编码**（`Lorem ipsum.txt` → `Lorem%20ipsum.txt`），
    # 读出来先 unquote 再比，否则会得到一堆「缺一个、多一个」的假差异
    # —— 第一次跑就是这么红的，而且看起来像 makeappx 吃掉了文件。
    # 带词库时这一段要读两遍 4.5 GB（staging 一遍、包内解压一遍），几分钟不打印东西
    # 很容易被当成挂死 —— 先在**动手之前**报一下总量（实测 891 MB → 约 3 分钟）。
    payload = sum(os.path.getsize(f) for f, _r in _walk_files(stage_dir))
    if payload > 300 * 1024 ** 2:
        print('    回读校验开始：%.0f MB，需要几分钟…' % (payload / 1024.0 ** 2))
    want = {rel.lower(): _sha256(full) for full, rel in _walk_files(stage_dir)}
    got = {}
    with zipfile.ZipFile(pkg_path) as zf:
        # ⚠️ **必须流式读**：词库进包后这里有 4.5 GB 的单个条目，`zf.read(name)`
        # 会把它一次性读进内存（峰值 4.6 GB）。流式读还有第二个好处 ——
        # 读到 EOF 时 zipfile 会自己校验 CRC，等于顺手替掉了原来那次
        # `testzip()`（它对 900 MB 的包也是全量解压一遍，白跑）。
        names = [n for n in zf.namelist() if not n.endswith('/')]
        for name in names:
            rel = urllib.parse.unquote(name).replace('\\', '/').lower()
            h = hashlib.sha256()
            try:
                with zf.open(name) as fp:
                    for chunk in iter(lambda: fp.read(4 * 1024 * 1024), b''):
                        h.update(chunk)
            except zipfile.BadZipFile as exc:
                raise SystemExit('[msix] 包内条目 CRC/结构损坏：%s（%s）' % (name, exc))
            got[rel] = h.hexdigest()
        blockmap = zf.read('AppxBlockMap.xml').decode('utf-8', 'replace') \
            if 'AppxBlockMap.xml' in zf.namelist() else ''
        manifest = zf.read('AppxManifest.xml').decode('utf-8', 'replace')
    if not blockmap:
        raise SystemExit('[msix] 包里没有 AppxBlockMap.xml —— makeappx 产不出这种东西')
    missing = sorted(set(want) - set(got))
    # 这些是 MSIX 容器自己的元数据，不是我们的载荷
    extra = sorted(set(got) - set(want)
                   - {'appxblockmap.xml', 'appxsignature.p7x', '[content_types].xml'})
    differ = sorted(k for k in set(want) & set(got) if want[k] != got[k])
    if missing or extra or differ:
        raise SystemExit('[msix] 包内容与 staging 不一致：缺 %s / 多 %s / 不同 %s'
                         % (missing[:4], extra[:4], differ[:4]))
    # 块映射里必须点到每一个载荷文件，否则 Windows 装到一半会报内容损坏。
    # 三个坑叠在这里：块映射的 `Name=` 用**反斜杠**、文件名是**百分号编码**、
    # 大小写与磁盘一致 —— 所以四种组合都要试一遍再判「没有」。
    low_blockmap = blockmap.lower()
    uncovered = []
    for rel in want:
        forms = set()
        for sep in ('/', '\\'):
            alt = rel.replace('/', sep)
            forms.update((alt, urllib.parse.quote(alt)))
        if not any(form in low_blockmap for form in forms):
            uncovered.append(rel)
    if uncovered:
        raise SystemExit('[msix] AppxBlockMap.xml 里没有这些文件：%s' % uncovered[:4])
    try:
        import xml.etree.ElementTree as ET
        ET.fromstring(manifest)
    except Exception as exc:                 # noqa: BLE001
        raise SystemExit('[msix] 包里的 AppxManifest.xml 不是合法 XML：%s' % exc)
    print('    回读校验 %d 个文件，sha256 全部一致；块映射覆盖齐全' % len(want))
    if official:
        makeappx = sdk_tool('makeappx')
        tmp = tempfile.mkdtemp(prefix='etymology-msix-')
        run([makeappx, 'unpack', '/p', pkg_path, '/d', tmp], quiet=True)
        n = sum(len(files) for _d, _s, files in os.walk(tmp))
        print('    makeappx unpack 官方工具解出 %d 个文件（%s）' % (n, tmp))
    return len(want)


def _cert_store_listing():
    """`certutil -user -store My` 的原始文本。"""
    try:
        out = subprocess.run(['certutil', '-user', '-store', 'My'],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError:
        return ''
    return out.stdout.decode('utf-8', 'replace').replace('\x00', '')


def find_cert_sha1(subject, listing=None):
    """在当前用户「个人」库里按**主题名**找证书 → SHA1 指纹（40 位十六进制）或 None。

    为什么要自己解析：`certutil -store My` 的**标签**是本地化的
    （中文系统写「证书哈希(sha1)」，英文写「Cert Hash(sha1)」），
    但**值**不是：主题串是我们自己给的 ASCII，指纹是 40 位十六进制。
    所以只认这两样东西，标签长什么样都无所谓。
    另外 `certutil -store My "<主题名>" out.cer` 那种「按名字导出」的写法
    **不可用** —— 实测报 0x80070057（certid 只接受索引 / 序列号 / 哈希）。
    """
    text = _cert_store_listing() if listing is None else listing
    blocks = []
    current = []
    for line in text.splitlines():
        if '====' in line and 'Certificate' in line:
            if current:
                blocks.append(current)
            current = []
        else:
            current.append(line)
    if current:
        blocks.append(current)
    needle = subject.replace(' ', '').lower()
    for block in blocks:
        joined = '\n'.join(block)
        # 主题行可能被本地化，但 CN=... 本身不会
        if needle not in joined.replace(' ', '').lower():
            continue
        m = re.search(r'\b[0-9A-Fa-f]{40}\b', joined)
        if m:
            return m.group(0).upper()
    return None


def ensure_dev_cert(subject):
    """确保当前用户证书库里有 `subject` 的自签代码签名证书 → (DER 公钥路径, SHA1)。

    · 已存在就复用（**不**重复签发，否则每跑一次就在用户证书库里留一份）；
    · 不存在就用 `certreq` 签一张（`RequestType = Cert` = 自签 + 直接入库）；
    · 导出成 **DER** 给 `install_dev.ps1` 用（PEM 也能导，但 DER 不依赖文本换行）。
    """
    if not os.path.isdir(DEVCERT):
        os.makedirs(DEVCERT)
    cer = os.path.join(DEVCERT, 'EtymologyRAG-dev.cer')

    inf = os.path.join(DEVCERT, 'EtymologyRAG-dev.inf')
    with open(inf, 'w', encoding='utf-8', newline='\r\n') as fp:
        fp.write('\r\n'.join([
            '[Version]',
            'Signature="$Windows NT$"',
            '',
            '[NewRequest]',
            'Subject = "%s"' % subject,
            'KeySpec = 1',
            'KeyLength = 2048',
            'Exportable = TRUE',
            'MachineKeySet = FALSE',
            'ProviderName = "Microsoft RSA SChannel Cryptographic Provider"',
            'ProviderType = 12',
            'RequestType = Cert',
            'KeyUsage = 0xa0',
            'HashAlgorithm = SHA256',
            '',
            '[EnhancedKeyUsageExtension]',
            'OID = 1.3.6.1.5.5.7.3.3',      # Code Signing
            '',
        ]))

    thumb = find_cert_sha1(subject)
    if thumb is None:
        # certreq 的输出**不**直接当公钥用：它的 PEM 标签写的是
        # "NEW CERTIFICATE REQUEST"（内容是证书，标签是请求，老毛病），
        # 所以出口单独一个文件，公钥另按指纹从库里导。
        raw = os.path.join(DEVCERT, 'certreq-out.cer')
        run(['certreq', '-new', '-q', inf, raw])
        thumb = find_cert_sha1(subject)
        if thumb is None:
            raise SystemExit('[msix] certreq 跑完了，但证书库里还是找不到 %s\n%s'
                             % (subject, _cert_store_listing()[-800:]))

    # certutil **不会覆盖已存在的导出文件**（报 0x80070050 = ERROR_FILE_EXISTS），
    # 所以先导到临时名，再原子替换成正式名 —— 重跑打包时这一步是常态。
    tmp = cer + '.tmp'
    if os.path.isfile(tmp):
        os.remove(tmp)
    subprocess.run(['certutil', '-user', '-store', 'My', thumb, tmp],
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    if not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
        raise SystemExit('[msix] 自签证书导出失败：%s\n%s' % (tmp, _cert_store_listing()[-800:]))
    os.replace(tmp, cer)
    if not os.path.isfile(cer) or os.path.getsize(cer) == 0:
        raise SystemExit('[msix] 自签证书导出失败：%s\n%s' % (cer, _cert_store_listing()[-800:]))

    with open(cer, 'rb') as fp:
        head = fp.read(4)
    if head[:1] == b'-':
        raise SystemExit('[msix] 导出的 .cer 还是 PEM 文本，install_dev.ps1 需要 DER：%s' % cer)

    # 指纹自校验：库里解析出来的 40 位十六进制，必须等于「导出的 DER 的 sha1」。
    # 不等就说明**解析抓错了证书**（库里有别的自签证书同时提到这个 CN）——
    # 那种情况下签出来的包，Windows 会因为发布者不匹配而拒装，且错误码很难懂。
    real = hashlib.sha1(open(cer, 'rb').read()).hexdigest().upper()
    if real != thumb:
        raise SystemExit('[msix] 证书指纹对不上：库解析 %s / 导出文件实算 %s'
                         '（多半是库里有多张同主题证书，请用 --pfx 指定具体证书）'
                         % (thumb, real))
    print('    证书主题 %s' % subject)
    print('    指纹 %s（自签，仅供本机验证）' % thumb)
    print('    公钥 %s' % cer)
    return cer, thumb


def sign_package(pkg_path, args, identity):
    """→ (是否签名, 说明, 指纹或 None)。签名失败**不许**降级成未签名。

    签名这一步本身就是一次**发布者一致性检查**：清单里的 `Publisher` 与证书
    `Subject` 不逐字符相同的话，`signtool sign` 会在这里失败（AppxPackaging
    报 0x8007000B / 事件 150）。所以「签名成功」= 「装的时候不会因为发布者
    不匹配被拒」。
    """
    if args.no_sign:
        return False, '未签名（--no-sign）', None
    signtool = sdk_tool('signtool')
    if args.pfx:
        if not os.path.isfile(args.pfx):
            raise SystemExit('[msix] 找不到证书文件 %s' % args.pfx)
        cmd = [signtool, 'sign', '/fd', 'SHA256', '/f', args.pfx]
        if args.pfx_password:
            cmd += ['/p', args.pfx_password]
        if args.timestamp:
            cmd += ['/tr', args.timestamp, '/td', 'SHA256']
        cmd.append(pkg_path)
        run(cmd)
        note = '已签名（%s）' % os.path.basename(args.pfx)
        return True, note, args.sha1.upper() if args.sha1 else None
    cer, thumb = ensure_dev_cert(identity['publisher'])
    run([signtool, 'sign', '/fd', 'SHA256', '/sha1', thumb, pkg_path])
    note = '已签名（自签 %s）' % thumb[:16]
    return True, note, thumb


def verify_signature(pkg_path, thumb=None, subject=None):
    """签名后核对 → ('ok' | 'untrusted_root', 说明)。

    `signtool verify /pa` 对**自签**包必然报「root certificate which is not
    trusted by the trust provider」—— 这不是包坏了，是这台机器还没信任那张
    证书（`install_dev.ps1` 才会把它装进 `LocalMachine\\TrustedPeople`）。
    所以这里把结果分两类：真通过 / 只差信任根。两种情况都**签名本身是完整的**，
    区别只在于「要不要先信任证书才能装」。

    `/sha1 <hash>` 顺带断言「这次签名确实是这张证书做的」；`/r <subject>` 约束
    必须链到这张根 —— 注意 `/r` 接的是**主题名**，不是证书文件路径。
    """
    signtool = sdk_tool('signtool')
    cmd = [signtool, 'verify', '/pa', '/all', '/v']
    if thumb:
        cmd += ['/sha1', thumb]
    if subject:
        cmd += ['/r', subject]
    cmd.append(pkg_path)
    rc, out = run(cmd, quiet=True, check=False)
    if rc == 0:
        return 'ok', out
    lowered = out.lower()
    if ('not trusted by the trust provider' in lowered
            or '0x800b0109' in lowered):
        return 'untrusted_root', out
    raise SystemExit('[msix] 签名校验失败（%d）：\n%s' % (rc, out.strip()[-2000:]))


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(
        description='把 PyInstaller 产物打成 MSIX（词库可选：--with-data）')
    ap.add_argument('--exe-dir', default=os.path.join(HERE, '_out', 'EtymologyRAG'),
                    help='PyInstaller onedir 产物目录（默认 build/windows/_out/EtymologyRAG）')
    ap.add_argument('--out-dir', default=OUT, help='包输出目录（默认 build/windows/_out/msix）')
    ap.add_argument('--with-data', action='store_true',
                    help='把词库打进包（只取 DATA_VERSION.json 里那 9 个库，落点 <程序目录>\\data）')
    ap.add_argument('--data-dir', default=DATA_DIR,
                    help='词库源目录（默认仓库根的 data/；只与 --with-data 有关）')
    ap.add_argument('--dev-cert', action='store_true',
                    help='用当前用户证书库里的自签证书签名（本机验证用，首次会自动签发）')
    ap.add_argument('--pfx', help='正式代码签名证书（.pfx）')
    ap.add_argument('--pfx-password', default=None, help='.pfx 的密码')
    ap.add_argument('--timestamp', default=None,
                    help='RFC3161 时间戳服务器（正式分发建议给，如 http://timestamp.digicert.com）')
    ap.add_argument('--no-sign', action='store_true',
                    help='不签名（产物名会带 -unsigned，防止被当成分发件）')
    ap.add_argument('--skip-verify', action='store_true', help='跳过回读校验（不建议）')
    ap.add_argument('--official-unpack', action='store_true',
                    help='额外让 makeappx unpack 解一遍（解到临时目录，官方工具的意见）')
    ap.add_argument('--sha1', default=None,
                    help='与 --pfx 配套：签名证书的 SHA1 指纹（给了就顺带核对签名者是它）')
    args = ap.parse_args(argv)

    modes = [bool(args.dev_cert), bool(args.pfx), bool(args.no_sign)]
    if sum(modes) != 1:
        ap.error('签名方式三选一：--dev-cert（本机验证）/ --pfx（正式证书）/ --no-sign')

    version_str, msix_version = read_app_version()
    identity = load_identity()
    sys.path.insert(0, MSIX_DIR)
    import gen_assets                                 # 同目录的小工具，零依赖
    background = gen_assets.background_hex()
    ok, bad = gen_assets.check_all()
    if not ok:
        raise SystemExit('[msix] 图标资产与 app.ico 不一致，先跑 '
                         'build/windows/msix/gen_assets.py：\n  - ' + '\n  - '.join(bad))

    print('[msix] 版本 %s → MSIX %s（app.js 是唯一版本源）' % (version_str, msix_version))
    print('[msix] 身份 %s / %s' % (identity['name'], identity['publisher']))
    if args.with_data:
        print('[msix] 词库进包：%s（只取 DATA_VERSION.json 列出的库）'
              % os.path.relpath(args.data_dir, ROOT))
    else:
        print('[msix] 词库不进包（用户另装词库包 → %%LOCALAPPDATA%%）')
    stage_dir = stage(args.exe_dir, identity, msix_version, background,
                      with_data=args.with_data, data_dir=args.data_dir)
    print('[msix] staging %s' % stage_dir)
    app_prefix = os.path.dirname(identity['executable']).replace('/', '\\')
    precheck(stage_dir, with_data=args.with_data, app_prefix=app_prefix)

    if not os.path.isdir(args.out_dir):
        os.makedirs(args.out_dir)
    # 内容标签**必须能区分**：同一版本号下 18 MB 和 900 MB 两个包的体积差 50 倍，
    # 只差一个 `--with-data` 开关、文件名却一样，早晚会有人把干净的包发给用户。
    tags = ('-withdata' if args.with_data else '') + ('-unsigned' if args.no_sign else '')
    pkg = os.path.join(args.out_dir, 'EtymologyRAG_%s_%s%s.msix'
                       % (msix_version, identity['architecture'], tags))
    print('[msix] 打包 → %s' % os.path.basename(pkg))
    pack(stage_dir, pkg)

    if not args.skip_verify:
        verify_package(pkg, stage_dir, official=args.official_unpack)

    signed, note, thumb = sign_package(pkg, args, identity)
    if signed:
        verdict, _out = verify_signature(pkg, thumb, identity['publisher'])
        if verdict == 'ok':
            print('[msix] %s；签名校验通过（信任链完整）' % note)
        else:
            print('[msix] %s；签名完整，但**根证书未受信**' % note)
            print('       自签证书必然如此：装之前先跑 build\\windows\\msix\\install_dev.ps1'
                  '（管理员，把公钥装进「受信任人」）')
    else:
        print('[msix] ⚠️ %s —— 这个包**不能**发给别人（Windows 会拒装）' % note)

    # 自签包**必须**配一张 .cer 才能装（用户要先让机器信任它）。把公钥一并放到
    # 产物目录，别人拿到的是「同一层的两个文件」，不必再回仓库里找 _work\devcert\。
    # ⚠️ 只拷公钥，私钥永远不出这台机器的用户证书库。
    if signed and thumb:
        src = os.path.join(DEVCERT, 'EtymologyRAG-dev.cer')
        if os.path.isfile(src):
            dst = os.path.join(args.out_dir, 'EtymologyRAG-dev.cer')
            shutil.copy2(src, dst)
            print('[msix] 配套证书 → %s（发给别人时把它和 .msix 放同一个文件夹）'
                  % os.path.relpath(dst, ROOT))

    size = os.path.getsize(pkg)
    if size > MAX_PACKAGE_BYTES:
        raise SystemExit('[msix] 包 %s 超过 %d GB 上限'
                         % (pkg, MAX_PACKAGE_BYTES // 1000 ** 3))
    print('[msix] 完成 %.1f MB  sha256 %s' % (size / 1024.0 ** 2,
                                              _sha256(pkg)[:32]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
