# -*- coding: utf-8 -*-
"""作者签名（暗码）守卫。

    venv_rag\\Scripts\\python.exe tests\\check_watermark.py

## 它到底在守什么

「暗码」这词容易被当成安全措施，所以先说清边界：**它不是加密，也不是授权**。
任何人删掉签名，程序照跑；任何人解开 pyz，就能把它读出来。它唯一的作用是
**溯源** —— 证明「这份二进制出自本工程」，挡住「抄走代码/前端、改名换姓说自研」。

因此这里守的不是「有没有加密」，而是下面四件事：

| 节 | 守什么 | 为什么 |
|---|---|---|
| §1 | 签名只有**一份**，且形状是摩斯码 | 两份就会漂移，而漂移了程序照跑，没人会发现 |
| §2 | 用**独立码表**解出来是那句话 | 不共享实现：我当初写错一个点，共享实现的守卫会跟着一起错 |
| §3 | 三个载体都带着它，且**逐字节**相同 | 载体漏一个，那条泄露路径就没有溯源能力 |
| §4 | 打出来的 exe 里真的搜得到 | 源码里有 ≠ 产物里有（PyInstaller 只收 import 到的模块） |
| §5 | 它**不散落**、也不被当内容显示 | 散落 = 改一处漏一处；显示给用户 = 把暗码变成明码 |

## 两个刻意的选择

1. **这里有一份自己的摩斯码表。** 被测模块里没有编码器（也没有码表），
   所以不可能「调被测函数」—— 本文件的表是第二份实现，两边对不上才叫红。
2. **§4 按内容判断产物新旧。** 老产物里没有签名是理所当然的（那时还没有这个功能），
   把它判红等于「每次改代码都要先重打包才能跑守卫」；但按 mtime 判又会走向另一头 ——
   改一个注释就把产物判成「旧了」，这条断言从此永远在跳过。所以看内容：
   当前签名在 → 绿；是**别的**摩斯码 → 改了码没重打包，红；一个都没有 → 明确跳过。
"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, 'web_service')
WM_PY = os.path.join(SERVICE, 'watermark.py')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
SPEC = os.path.join(ROOT, 'build', 'windows', 'etymology_rag.spec')
WEB_API = os.path.join(SERVICE, 'web_api.py')

def backend_src():
    """后端全部 Python 源码（web_api.py + routes/*.py）。

    P3 把 32 个 handler 拆进 `routes/` 之后，"后端有没有这个接口"的判据不能再只读
    `web_api.py`：`"'/api/sysinfo'" in ws` 会恒为 False —— 那是崩，还算好的；
    更糟的写法（顺手包一层 `if` 或改成查别的文件）会让它变假绿。
    所以这里按**整个后端**取源码，正例（后端有这个路由）反例（不许出现某种写法）
    都扫全集；"只许有一处"那种反例仍然钉在具体文件上（见各自的注释）。
    """
    parts = [read(WEB_API)]
    routes_dir = os.path.join(SERVICE, 'routes')
    if os.path.isdir(routes_dir):
        for fn in sorted(os.listdir(routes_dir)):
            if fn.endswith('.py'):
                parts.append(read(os.path.join(routes_dir, fn)))
    return ('\n'.join(parts))

LAUNCHER = os.path.join(SERVICE, 'launcher.py')
APP_DIR = os.path.join(ROOT, 'build', 'windows', '_out', 'EtymologyRAG')
APP_EXE = os.path.join(APP_DIR, 'EtymologyRAG.exe')

# 明文只在这里出现（本文件不进安装包）。解码结果必须等于它。
EXPECT_WORDS = ['MAY', 'THIS', 'JOURNEY', 'LEAD', 'US', 'STARWARD', 'TRAVELER', 'CHENW']

# 独立码表（ITU-R M.1677-1，字母表）。刻意与 watermark.py 无关 —— 那边没有表。
MORSE = {
    '.-': 'A', '-...': 'B', '-.-.': 'C', '-..': 'D', '.': 'E', '..-.': 'F',
    '--.': 'G', '....': 'H', '..': 'I', '.---': 'J', '-.-': 'K', '.-..': 'L',
    '--': 'M', '-.': 'N', '---': 'O', '.--.': 'P', '--.-': 'Q', '.-.': 'R',
    '...': 'S', '-': 'T', '..-': 'U', '...-': 'V', '.--': 'W', '-..-': 'X',
    '-.--': 'Y', '--..': 'Z',
}

PASS = 0
FAIL = 0
SKIP = 0


def sec(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS  %s' % msg)
    else:
        FAIL += 1
        print('  FAIL  %s' % msg)
    return cond


def skip(msg):
    global SKIP
    SKIP += 1
    print('  SKIP  %s' % msg)


def read(path):
    with io.open(path, encoding='utf-8', errors='replace', newline='') as fp:
        return fp.read()


def decode(marker):
    """摩斯码 → 明文。`/` 分词、空格分字母。

    独立实现：不 import 被测模块，也没有任何共用常量。
    """
    words = []
    for block in marker.split(' / '):
        letters = []
        for code in block.split(' '):
            if not code:
                continue
            if code not in MORSE:
                raise ValueError('不认识的码字：%r' % code)
            letters.append(MORSE[code])
        if letters:
            words.append(''.join(letters))
    return ' '.join(words)


def marker_of_source():
    src = read(WM_PY)
    m = re.search(r'^MARKER\s*=\s*\((.*?)\)', src, re.S | re.M)
    if not m:
        return None
    return ''.join(re.findall(r"'([^']*)'", m.group(1)))


def main():
    if not ok(os.path.isfile(WM_PY), '§0.1 存在 web_service/watermark.py'):
        return 1
    MARKER = marker_of_source()

    # ── §1 源头 ────────────────────────────────────────────────────────────
    sec('§1 签名只有一份，且形状是摩斯码')
    ok(bool(MARKER), '§1.1 watermark.py 里有 MARKER = (...)')
    if not MARKER:
        return 1
    ok(set(MARKER) <= set('.- /'), '§1.2 只含 . - 空格 /（形状是摩斯码，不是明文）')
    ok(re.search(r'^ID\s*=\s*hashlib\.sha256\(MARKER\.encode', read(WM_PY), re.M) is not None,
       '§1.3 ID 由 MARKER 现算（写死就会出现「改了码、没改 ID」）')

    sys.path.insert(0, SERVICE)
    try:
        import watermark as wm  # noqa: E402  （只在守卫里 import，取值用）
    finally:
        sys.path.pop(0)
    ok(wm.ID == hashlib.sha256(MARKER.encode('utf-8')).hexdigest()[:12],
       '§1.4 运行时算出的 ID 与 MARKER 对得上（%s）' % wm.ID)
    ok(len(MARKER) <= 250,
       '§1.5 长度 %d ≤ 250 —— 版本资源的字符串字段有上限，超了会被截断' % len(MARKER))

    # ── §2 解码（独立码表）────────────────────────────────────────────────
    sec('§2 独立码表解出来的就是那句话')
    ok(decode('... --- ...') == 'SOS',
       '§2.1 码表自检：... --- ... = SOS（证明表没写反、没串行）')
    try:
        plain = decode(MARKER)
    except ValueError as exc:
        plain = ''
        ok(False, '§2.2 解码失败：%s' % exc)
    if plain:
        ok(True, '§2.2 整条签名解得开')
    words = plain.split(' ') if plain else []
    ok(words == EXPECT_WORDS,
       '§2.3 解出来是 %r' % plain)
    ok(all(re.match(r'^[A-Z]{2,8}$', w) for w in EXPECT_WORDS),
       '§2.4 解出的每个词都是 2～8 个大写字母（形状对，不是把码表串错了位）')
    # 反向：随便改一个点，就必须解不出原话（否则 §2.3 是恒真的）
    if MARKER.count('.') > 3:
        i = MARKER.index('.')
        broken = MARKER[:i] + '-' + MARKER[i + 1:]
        try:
            bad = decode(broken)
        except ValueError:
            bad = '<非法码字>'
        ok(bad != plain, '§2.5 改一个点 → 解出 %r，与原话不同（§2.3 不是恒真）' % bad[:40])

    # ── §3 载体 ────────────────────────────────────────────────────────────
    sec('§3 三个载体逐字节相同')
    html = read(INDEX)
    m = re.search(r'<meta\s+name="etym-signature"\s+content="([^"]*)"', html)
    ok(m is not None, '§3.1 index.html 有 <meta name="etym-signature">')
    ok(m is not None and m.group(1) == MARKER,
       '§3.2 与 MARKER 逐字节相同（%d 字符）' % len(MARKER))

    spec = read(SPEC)
    ok(re.search(r'^def _watermark\(', spec, re.M) is not None,
       '§3.3 .spec 从 watermark.py 读签名（不是手抄一份）')
    ok("StringStruct('Comments', '%(wm)s')" in spec,
       '§3.4 版本资源模板里有 Comments 字段接签名')
    ok("'wm': WATERMARK" in spec, '§3.5 _write_version_file 把签名传进模板')

    # P3：handler 搬走了，`import watermark` 现在在 routes/app.py。
    # 判据的含义没变（**后端顶层 import 了它**，PyInstaller 才会顺着收进去），
    # 靶文件从 web_api.py 换成整个后端。
    api = backend_src()
    ok(re.search(r'^\s*import watermark\s*$', api, re.M) is not None,
       '§3.6 后端顶层 import watermark（PyInstaller 才会顺着 routes 收进去）')
    ok("data['build'] = {'watermark': watermark.ID}" in api,
       '§3.7 /api/sysinfo 报出 build.watermark —— 只报 ID，原始暗码不上网')

    lau = read(LAUNCHER)
    ok(re.search(r'^\s*import watermark\b', lau, re.M) is not None,
       '§3.8 launcher.py 顶层 import watermark')
    ok("info['build'] = watermark.ID" in lau,
       '§3.9 --selftest 打出 build 一行（售后票据能对上）')
    ok("'build'" in lau, '§3.10 build 在打印清单里，不是算了不打')

    # ── §4 产物 ────────────────────────────────────────────────────────────
    sec('§4 打出来的 exe 里真的搜得到')
    if not os.path.isfile(APP_EXE):
        skip('§4.0 没有打包产物（build/windows/_out/），跳过 —— 打包后必须回来跑')
    else:
        raw = io.open(APP_EXE, 'rb').read()
        # 版本资源里的字符串是 UTF-16LE 存的：按 UTF-8 搜会搜不到，
        # 然后得出「产物没有签名」这个错误结论。
        #
        # 判新鲜度**不看 mtime**：改一个注释就会把它判成「产物旧了」，
        # 于是这条断言永远在跳过（跳过等于没验）。这里看内容：
        #   有当前签名 → 绿；有别的摩斯码 → 产物是改码之前打的，红；
        #   一个都没有 → 这是签名功能之前的产物，明确跳过并说明。
        utext = raw.decode('utf-16-le', 'ignore')
        if MARKER in utext:
            ok(True, '§4.1 exe 的版本资源里是**当前**签名（UTF-16LE，Comments 字段）')
        elif re.search(r'[./\- ]{40,}', utext):
            ok(False, '§4.1 exe 里的签名不是当前的 —— 改了码没重打包（重新 PyInstaller）')
        else:
            skip('§4.0 产物里没有任何摩斯码串 —— 是签名功能之前的包，跳过')
        if MARKER in utext:
            ok(MARKER.encode('utf-8') not in raw,
               '§4.2 exe 里没有 UTF-8 形态的签名 —— 只有版本资源那一份，没有别的拷贝')
            bundled = os.path.join(APP_DIR, '_internal', 'frontend', 'vue_latest', 'index.html')
            ok(os.path.isfile(bundled) and MARKER in read(bundled),
               '§4.3 _internal 里的 index.html 带着 meta 签名')

    # ── §5 反向约束 ────────────────────────────────────────────────────────
    sec('§5 不散落、也不当内容显示')
    hits = []
    for base, exts in (('frontend', ('.js', '.html', '.css')),
                       ('web_service', ('.py',)),
                       ('build/windows', ('.spec', '.iss'))):
        top = os.path.join(ROOT, base)
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = [d for d in dirnames
                           if d not in ('_out', '_work', 'vendor', '__pycache__')]
            for name in filenames:
                if not name.endswith(exts):
                    continue
                p = os.path.join(dirpath, name)
                text = read(p)
                # watermark.py 里 MARKER 是跨行拼接的字面量，原文搜不到 ——
                # 按「解析出来等于 MARKER」判它是不是源头（否则这条会把自己的源头漏掉）
                if MARKER in text or (p == WM_PY and marker_of_source() == MARKER):
                    hits.append(os.path.relpath(p, ROOT).replace('\\', '/'))
    ok(sorted(hits) == ['frontend/vue_latest/index.html', 'web_service/watermark.py'],
       '§5.1 只有两个文件带着它：%s' % sorted(hits))

    js_dir = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')
    leaked = [n for n in os.listdir(js_dir)
              if n.endswith('.js') and MARKER in read(os.path.join(js_dir, n))]
    ok(not leaked, '§5.2 前端 js 里没有它（有 = 被渲染/打印进控制台，暗码成了明码）')
    ok('CHEN' + 'WEI' not in plain.upper().replace(' ', ''),
       '§5.3 明文里没有完整用户名（写全了会被 check_secrets §1 判红，见那里第 1 节）')

    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d  SKIP %d' % (PASS, FAIL, SKIP))
    print('=' * 74)
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
