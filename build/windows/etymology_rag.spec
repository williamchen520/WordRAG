# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包描述（onedir）。

用法（在**仓库根目录**执行）：

    venv\\Scripts\\python.exe -m PyInstaller --noconfirm --clean ^
        --distpath build\\windows\\_out ^
        --workpath build\\windows\\_work ^
        build\\windows\\etymology_rag.spec

产物：

    build\\windows\\_out\\EtymologyRAG\\EtymologyRAG.exe    ← 引导器
    build\\windows\\_out\\EtymologyRAG\\_internal\\           ← Python + Flask + 前端

## 三条不能改的硬约束（改之前先读 docs/WINDOWS_PACKAGING_PLAN.md）

1. **`datas` 里不许出现 `data/`。**
   词库（4.9 GB）由「词库包」装到 `{app}\\data`，运行时靠 `ETYMOLOGY_DATA_DIR` 接过去
   （`launcher.py` 负责设这个变量）。打进来 = 换库要重打 exe，且安装包翻 100 倍。
2. **`pathex` 必须包含 `web_service/`。**
   `web_api.py` 用的是 `import ai_helper` / `from vocab_sync import bp` 这种
   **同目录顶层模块**写法（靠「脚本所在目录在 sys.path[0]」生效），不是包内相对导入。
   不给 pathex，PyInstaller 静态分析找不到这 20 个模块，产物一启动就 ImportError。
3. **`datas` 的目标路径必须复刻源码树。**
   `paths.resource_path('frontend', 'vue_latest')` 在 frozen 下就是
   `_internal/frontend/vue_latest`，压平或改名 = 打包后 404。
"""
import os
import re
import sys

# ---------------------------------------------------------------------------
# 路径：SPECPATH 是 PyInstaller 注入的「本 .spec 所在目录」
# ---------------------------------------------------------------------------
HERE = os.path.abspath(SPECPATH)                       # build/windows
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))  # 仓库根
SERVICE = os.path.join(ROOT, 'web_service')


def _app_version():
    """从 `app.js` 读 APP_VERSION（**唯一版本源**，见 AGENTS.md §1 规则 3）。

    六处版本号同步里，exe 的版本资源最容易忘。这里不手抄常量：
    打出来的 exe 版本号永远等于 `grep "APP_VERSION = " frontend/vue_latest/js/app.js`。
    """
    appjs = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
    with open(appjs, encoding='utf-8', errors='replace') as fp:
        m = re.search(r"APP_VERSION\s*=\s*['\"](V(\d+)\.(\d+))[^'\"]*['\"]", fp.read())
    if not m:
        raise SystemExit('[spec] 在 app.js 里找不到 APP_VERSION，拒绝打包（版本号必须可追溯）')
    major, minor = int(m.group(2)), int(m.group(3))
    return m.group(1), (major, minor, 0, 0)


VERSION_STR, VERSION_TUPLE = _app_version()


def _watermark():
    """从 `web_service/watermark.py` 读作者签名（暗码），塞进 exe 的版本资源。

    为什么不在 .spec 里再抄一份：暗码只有一份才有意义。抄一份 = 改一处忘一处 =
    同一个版本的两个载体写着两段码，而程序照跑，谁都不会发现（守卫能发现，
    但那要靠人去跑）。这里解析失败就**拒绝打包**，不给「悄悄不带签名」的机会。
    """
    path = os.path.join(SERVICE, 'watermark.py')
    with open(path, encoding='utf-8', errors='replace') as fp:
        src = fp.read()
    m = re.search(r'^MARKER\s*=\s*\((.*?)\)', src, re.S | re.M)
    if not m:
        raise SystemExit('[spec] 在 watermark.py 里找不到 MARKER = (...)，拒绝打包（签名必须可追溯）')
    literal = ''.join(re.findall(r"'([^']*)'", m.group(1)))
    if not literal or set(literal) - set('.- /'):
        raise SystemExit('[spec] MARKER 解析结果不像摩斯码：%r' % literal[:40])
    return literal


WATERMARK = _watermark()

_VERSION_INFO_TEMPLATE = """\
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=%(tup)s, prodvers=%(tup)s, mask=0x3f, flags=0x0,
    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'EtymologyRAG contributors'),
      StringStruct('FileDescription', 'EtymologyRAG - English etymology reading assistant'),
      StringStruct('FileVersion', '%(ver)s'),
      StringStruct('InternalName', 'EtymologyRAG'),
      StringStruct('LegalCopyright', 'AGPL-3.0-or-later'),
      StringStruct('Comments', '%(wm)s'),
      StringStruct('OriginalFilename', 'EtymologyRAG.exe'),
      StringStruct('ProductName', 'EtymologyRAG'),
      StringStruct('ProductVersion', '%(ver)s')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def _write_version_file():
    out_dir = os.path.join(HERE, '_work')
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'version_info.txt')
    with open(path, 'w', encoding='utf-8') as fp:
        fp.write(_VERSION_INFO_TEMPLATE % {'tup': str(VERSION_TUPLE),
                                           'ver': VERSION_STR.lstrip('V'),
                                           'wm': WATERMARK})
    print('[spec] 版本资源：%s  ←  app.js 的 %s' % (path, VERSION_STR))
    print('[spec] 签名（暗码）：%d 字符，写进 Comments 字段' % len(WATERMARK))
    return path


# ---------------------------------------------------------------------------
# datas：**白名单**，只有三条（词库不在这里，见文件头第 1 条）
# ---------------------------------------------------------------------------
DATAS = [
    (os.path.join(ROOT, 'frontend', 'vue_latest'), 'frontend/vue_latest'),
    (os.path.join(ROOT, 'rules'), 'rules'),
    (os.path.join(SERVICE, 'glossary.json'), 'web_service'),
]

# 反向约束：任何人往 datas 里加 data/ 都会在**打包前**炸掉，而不是打完才发现包胖了 100 倍。
for _src, _dst in DATAS:
    if os.path.normcase(os.path.basename(_src.rstrip('\\/'))) == 'data' or _dst.startswith('data'):
        raise SystemExit('[spec] datas 里不许出现 data/：词库由词库包装到 {app}\\data'
                         '（见 docs/WINDOWS_PACKAGING_PLAN.md §3.3）')

# 建库脚本的重包：运行时一个都不 import，混进来只让产物变胖还会牵进 lua 动态库。
EXCLUDES = [
    'nltk', 'wiktextract', 'wikitextprocessor', 'lupa', 'joblib', 'cloudpickle',
    'rapidfuzz', 'Levenshtein', 'regex',
    'tkinter', 'unittest', 'pydoc', 'doctest', 'test',
    'pytest', 'IPython', 'matplotlib', 'numpy', 'pandas', 'sqlalchemy',
]

ICON = os.path.join(HERE, 'app.ico')

a = Analysis(
    [os.path.join(SERVICE, 'launcher.py')],
    pathex=[SERVICE],                 # ← 文件头第 2 条
    binaries=[],
    datas=DATAS,                      # ← 文件头第 1、3 条
    # P4：`server_main` 是 `web_api.__getattr__('main')` 里**惰性** import 的。
    # 分析器其实扫得到函数体内的 import，但把它显式列出来更稳 —— 少了它，
    # 打包产物会在「第一次调 main」时才 ImportError，而那已经是用户点开 exe 的那一刻。
    hiddenimports=['flask_cors', 'server_main'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EtymologyRAG',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                        # UPX 会被杀软误报，桌面版不值得
    console=False,                    # ← 没有控制台：launcher 的 stdout shim 是必需品
    disable_windowed_traceback=False,
    icon=ICON if os.path.exists(ICON) else None,
    version=_write_version_file(),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='EtymologyRAG',
)
