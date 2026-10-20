"""check_offline_assets.py —— 前端资源必须**离线自足**（V11.80）

为什么要有这个守卫：
  V11.80 之前 `index.html` 头两行是
      <script src="https://unpkg.com/vue@3/dist/vue.global.js"></script>
      <script src="https://unpkg.com/cytoscape@3.28.1/dist/cytoscape.min.js"></script>
  断网 / CDN 被墙 / 公司防火墙拦 CDN → **整站白屏**，而且**所有无头测试都发现不了**：
  `verify_frontend_headless.js` 用 vm 直接 require `js/*.js`，那两行它根本不执行。
  桌面安装版尤其致命 —— 用户双击图标看到白底，只会说「装了打不开」，
  而 `--windowed` 打包版**没有控制台**，连报错都看不到。

  这条缺陷运行期观察不到（要观察得先断网），所以只能**静态钉住**：

    ① `index.html` / `*.css` 里 **0 个外链**（`http://` `https://` `//`）。
    ② 每一个被引用的本地资源**真实存在**（不然还是白屏，只是原因不同）。
    ③ `vendor/` 下的文件与 `vendor/MANIFEST.json` **逐字节对上**（sha256 + 版本串）：
       防「下载到一张 HTML 错误页」、防「有人手工扔了个旧版本进来」。
    ④ **双向闭合**：登记了就必须被引用（否则白进安装包），引用了就必须登记。
    ⑤ 加载顺序：`vue` 必须排在 `cytoscape` 之前（顺序 = 依赖顺序，错一个就白屏）。
    ⑥ 换库必须连带换白名单：`verify_frontend_headless.js` 的 `CY_LIB_VERSION`
       必须与 MANIFEST 里登记的 cytoscape 版本一致（第 20 节的样式属性白名单是从
       那个 dist 里**提取**的，升级 bundle 却不重跑提取，会同时造出假红与假绿）。

⚠️ 本守卫必须**先剥 HTML 注释再扫**：`index.html` 里那段解释「以前用 unpkg」的注释
   本身含 `https://unpkg.com`。这个仓库已经被「守卫读到自己注释」咬过**三次**
   （V11.70 / V11.76 / V11.78），第四次不能在这里。

用法（仓库根目录）：退出码 0 = 通过；1 = 有问题。
    ./venv_rag/Scripts/python.exe tests/check_offline_assets.py
    ./venv_rag/Scripts/python.exe tests/check_offline_assets.py --only 1,3
"""
import hashlib
import io
import json
import os
import re
import sys
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND = os.path.join(ROOT, 'frontend', 'vue_latest')
INDEX = os.path.join(FRONTEND, 'index.html')
VENDOR = os.path.join(FRONTEND, 'vendor')
MANIFEST = os.path.join(VENDOR, 'MANIFEST.json')
HARNESS = os.path.join(ROOT, 'tests', 'verify_frontend_headless.js')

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


def read(path, newline=None):
    with io.open(path, encoding='utf-8', newline=newline) as fh:
        return fh.read()


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


# ---------------------------------------------------------------------------
# 剥离：注释里出现 URL 是**解释**，不是引用
# ---------------------------------------------------------------------------
def strip_html_comments(src):
    return re.sub(r'<!--.*?-->', '', src, flags=re.S)


def strip_css_comments(src):
    return re.sub(r'/\*.*?\*/', '', src, flags=re.S)


# ⚠️ 负向前瞻/后顾不能省：`index.html` 里有一个 Vue 绑定 `:src="tab.iconImg"`。
#    不加 `(?<![:.\-\w])` 就会把 `tab.iconImg` 当成"要检查的资源"，§2 直接假红。
REF_RE = re.compile(r'(?<![:.\-\w])(?:\bsrc|\bhref)\s*=\s*["\']([^"\']+)["\']', re.I)
CSS_URL_RE = re.compile(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)', re.I)
CSS_IMPORT_RE = re.compile(r'@import\s+(?:url\(\s*)?["\']([^"\']+)["\']', re.I)

# 这些不是「资源」，不参与存在性检查，但**外链检查照样要过**
NON_RESOURCE_PREFIX = ('#', 'data:', 'mailto:', 'javascript:', 'about:')
TEMPLATE_PREFIX = ('{{', '{%')


def is_external(url):
    u = url.strip()
    return u.startswith('http://') or u.startswith('https://') or u.startswith('//')


def is_local_ref(url):
    u = url.strip()
    if not u:
        return False
    if u.lower().startswith(NON_RESOURCE_PREFIX):
        return False
    if u.startswith(TEMPLATE_PREFIX):
        return False
    return True


def html_refs(src):
    """剥注释后的 `src=` / `href=` 取值（原样，含外链）。"""
    return [m.group(1) for m in REF_RE.finditer(strip_html_comments(src))]


def css_files():
    out = []
    for base, _dirs, names in os.walk(FRONTEND):
        if os.path.normcase(base).startswith(os.path.normcase(VENDOR)):
            continue
        for name in sorted(names):
            if name.lower().endswith('.css'):
                out.append(os.path.join(base, name))
    return out


def css_refs(src):
    body = strip_css_comments(src)
    return CSS_URL_RE.findall(body) + CSS_IMPORT_RE.findall(body)


def local_path(url):
    """把引用解析成磁盘路径；查询串 / 锚点先去掉。"""
    u = url.split('#', 1)[0].split('?', 1)[0]
    return os.path.join(FRONTEND, unquote(u).replace('/', os.sep))


# ---------------------------------------------------------------------------
# 哈希：必须先做 CRLF→LF 归一
#   本仓库 core.autocrlf=true，同一个文件在不同 clone 的工作区行尾可能不同，
#   但**内容**不变。不归一的话，守卫会在别人的机器上红，而代码其实一行没改。
# ---------------------------------------------------------------------------
def normalized_sha256(path):
    with open(path, 'rb') as fh:
        blob = fh.read()
    return hashlib.sha256(blob.replace(b'\r\n', b'\n')).hexdigest()


def normalized_len(path):
    with open(path, 'rb') as fh:
        return len(fh.read().replace(b'\r\n', b'\n'))


def load_manifest():
    with io.open(MANIFEST, encoding='utf-8') as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
def s1_no_external(sections):
    sec('§1  index.html / *.css 里 0 个外链（离线自足的第一条）')
    idx = read(INDEX)

    raw = [u for u in REF_RE.findall(idx) if is_external(u)]
    stripped = [u for u in html_refs(idx) if is_external(u)]
    ok(not stripped,
       '§1.1 index.html 剥掉注释后 0 个外链（命中 %d）%s'
       % (len(stripped), '' if not stripped else ' | ' + ', '.join(stripped[:4])))
    if raw and not stripped:
        say('        注：原始文本里另有 %d 处 URL 在注释里（解释历史用），已剥离' % len(raw))

    bad_css = []
    for path in css_files():
        for url in css_refs(read(path)):
            if is_external(url):
                bad_css.append('%s → %s' % (rel(path), url))
    ok(not bad_css,
       '§1.2 全部 %d 个 .css 里 0 个外链（命中 %d）%s'
       % (len(css_files()), len(bad_css),
          '' if not bad_css else ' | ' + '; '.join(bad_css[:3])))

    ok(not re.search(r'<script[^>]*\bsrc\s*=\s*["\']//', strip_html_comments(idx), re.I),
       '§1.3 没有协议相对的 <script src="//…">（同样依赖外网）')

    # ⚠️ 这条不是为了检查 CSS，是为了**防止 §1.2 变成恒真**：
    #    style.css 目前一个 url() 都没有，若哪天 css 目录扫不到（路径改错 / 目录搬家），
    #    §1.2 会以"0 个外链"的姿态**高兴地绿着**，而它什么也没检查。
    #    同样的假绿陷阱在 V11.69 的账本守恒律上踩过（兜底记错桶，总数照样相等）。
    ok(len(css_files()) >= 1,
       '§1.4 css 目录至少扫到 1 个文件（实为 %d 个）—— §1.2 的地基'
       % len(css_files()))


def s2_local_exist(sections):
    sec('§2  每一个被引用的本地资源都真实存在')
    missing = []
    checked = 0
    for url in html_refs(read(INDEX)):
        if not is_local_ref(url):
            continue
        checked += 1
        path = local_path(url)
        if not os.path.isfile(path):
            missing.append('index.html → %s' % url)
    ok(not missing,
       '§2.1 index.html 的 %d 个本地引用全部存在%s'
       % (checked, '' if not missing else ' | 缺：' + '; '.join(missing[:4])))

    miss_css = []
    n_css = 0
    for path in css_files():
        for url in css_refs(read(path)):
            if not is_local_ref(url):
                continue
            n_css += 1
            target = os.path.join(os.path.dirname(path),
                                  unquote(url.split('?')[0].split('#')[0]).replace('/', os.sep))
            if not os.path.exists(target):
                miss_css.append('%s → %s' % (rel(path), url))
    ok(not miss_css,
       '§2.2 全部 css 的 %d 个 url()/@import 目标都存在%s（命中 0 个时这条是兜底，'
       '但 §1.4 保证 css 目录真被扫到了）'
       % (n_css, '' if not miss_css else ' | 缺：' + '; '.join(miss_css[:4])))

    ok(os.path.isfile(INDEX), '§2.3 index.html 本身在 %s' % rel(INDEX))


def s3_manifest(sections):
    sec('§3  vendor/ 下的文件与 MANIFEST.json 逐字节对上')
    if not ok(os.path.isfile(MANIFEST), '§3.0 MANIFEST.json 存在（%s）' % rel(MANIFEST)):
        return
    man = load_manifest()
    entries = man.get('files') or []
    ok(len(entries) >= 2, '§3.1 MANIFEST 至少登记 2 个文件（实为 %d）' % len(entries))

    bad_sha, bad_ver, absent = [], [], []
    for entry in entries:
        name = entry.get('path') or ''
        path = os.path.join(VENDOR, name)
        if not os.path.isfile(path):
            absent.append(name)
            continue
        actual = normalized_sha256(path)
        if actual != entry.get('sha256'):
            # 头尾都印：只印前 8 位的话，"改了一位"的变异在输出里看起来**完全一样**
            declared = str(entry.get('sha256'))
            bad_sha.append('%s（登记 %s…%s 实为 %s…%s）'
                           % (name, declared[:6], declared[-6:], actual[:6], actual[-6:]))
        ver = entry.get('version')
        if ver and name.endswith('.js'):
            if ver not in read(path):
                bad_ver.append('%s（文件里找不到 3 段版本串 %s）' % (name, ver))
        size = entry.get('bytes')
        if isinstance(size, int) and size != normalized_len(path):
            bad_sha.append('%s（登记 %d 字节，实为 %d）' % (name, size, normalized_len(path)))

    ok(not absent, '§3.2 登记的文件都在磁盘上%s'
       % ('' if not absent else ' | 缺：' + ', '.join(absent)))
    ok(not bad_sha, '§3.3 每个文件的 sha256 与登记值一致%s'
       % ('' if not bad_sha else ' | ' + '; '.join(bad_sha[:3])))
    ok(not bad_ver, '§3.4 每个 .js 的版本串与登记版本一致%s'
       % ('' if not bad_ver else ' | ' + '; '.join(bad_ver[:3])))

    # vendor 里每个 js 都得有许可证文本：AGPL 项目分发 MIT 依赖必须随附声明
    lic_missing = [e['path'] for e in entries
                   if e.get('path', '').endswith('.js')
                   and not (e.get('license_file')
                            and os.path.isfile(os.path.join(VENDOR, e['license_file'])))]
    ok(not lic_missing, '§3.5 每个第三方库都随附了许可证文本%s'
       % ('' if not lic_missing else ' | 缺：' + ', '.join(lic_missing)))


def s4_closed_loop(sections):
    sec('§4  双向闭合：登记了必须被引用，引用了必须登记')
    man = load_manifest()
    entries = man.get('files') or []
    js_names = [e['path'] for e in entries if e.get('path', '').endswith('.js')]
    refs = [u.split('?')[0].replace('\\', '/') for u in html_refs(read(INDEX))]

    unref = [n for n in js_names if not any(r.endswith('vendor/' + n) for r in refs)]
    ok(not unref,
       '§4.1 MANIFEST 登记的 .js 全部被 index.html 引用%s'
       % ('' if not unref else ' | 白进包：' + ', '.join(unref)))

    vendor_js = sorted(n for n in os.listdir(VENDOR) if n.lower().endswith('.js'))
    stray = [n for n in vendor_js if n not in js_names]
    ok(not stray,
       '§4.2 vendor/ 里没有未登记的 .js%s'
       % ('' if not stray else ' | 未登记：' + ', '.join(stray)))

    vendor_refs = [r for r in refs if 'vendor/' in r]
    ok(bool(vendor_refs),
       '§4.3 index.html 确实引了 vendor/ 下的资源（%d 处）' % len(vendor_refs))


def s5_order(sections):
    sec('§5  vendor 的加载顺序：vue 必须排在 cytoscape 之前')
    body = strip_html_comments(read(INDEX))
    pos = {}
    for name in ('vendor/vue.global.prod.js', 'vendor/cytoscape.min.js'):
        pos[name] = body.find(name)
    missing = [n for n, p in pos.items() if p < 0]
    ok(not missing, '§5.1 两个库都被 <script> 直接引用（不是条件加载）%s'
       % ('' if not missing else ' | 没找到：' + ', '.join(missing)))
    if not missing:
        ok(pos['vendor/vue.global.prod.js'] < pos['vendor/cytoscape.min.js'],
           '§5.2 vue(%d) 在 cytoscape(%d) 之前 —— 顺序 = 依赖顺序'
           % (pos['vendor/vue.global.prod.js'], pos['vendor/cytoscape.min.js']))


def s6_report(sections):
    sec('§6  报告（不算失败）：这个占位符只给人看，不计入 PASS/FAIL')
    total = 0
    for name in sorted(os.listdir(VENDOR)):
        path = os.path.join(VENDOR, name)
        if os.path.isfile(path):
            total += os.path.getsize(path)
    say('  vendor/ 共 %d 个文件、%.1f KB'
        % (len(os.listdir(VENDOR)), total / 1024.0))
    for name in sorted(os.listdir(VENDOR)):
        path = os.path.join(VENDOR, name)
        if os.path.isfile(path):
            say('      %-26s %9d B' % (name, os.path.getsize(path)))


def s7_whitelist_binding(sections):
    sec('§7  换库必须连带换白名单：harness 的 CY_LIB_VERSION 与 MANIFEST 必须同版本')
    # 「样式属性白名单」是从 cytoscape 的 dist 里**提取**出来的（tests/extract_cy_style_whitelist.py）。
    # 升级仓库里的 bundle 而忘了重跑提取，白名单就变成「上一版库的属性表」——
    # 而这种漂移**不会**让任何测试变红：新属性只是不在白名单里（假红），
    # 被删的旧属性继续留在白名单里（假绿）。两边都看不见。
    man = load_manifest()
    cy_ver = None
    for entry in man.get('files') or []:
        if entry.get('path', '').endswith('cytoscape.min.js'):
            cy_ver = entry.get('version')
    ok(bool(cy_ver), '§7.1 MANIFEST 里登记了 cytoscape 的版本（%s）' % cy_ver)

    if not ok(os.path.isfile(HARNESS), '§7.2 无头 harness 存在（%s）' % rel(HARNESS)):
        return
    m = re.search(r"CY_LIB_VERSION\s*=\s*['\"]([^'\"]+)['\"]", read(HARNESS))
    ok(bool(m), '§7.3 harness 里能读到 CY_LIB_VERSION（%s）' % (m.group(1) if m else '没找到'))
    if m and cy_ver:
        ok(m.group(1) == cy_ver,
           '§7.4 两边版本一致（harness %s / MANIFEST %s）'
           % (m.group(1), cy_ver))


SECTIONS = [
    ('1', s1_no_external),
    ('2', s2_local_exist),
    ('3', s3_manifest),
    ('4', s4_closed_loop),
    ('5', s5_order),
    ('6', s6_report),
    ('7', s7_whitelist_binding),
]


def main():
    only = None
    argv = sys.argv[1:]
    if '--only' in argv:
        idx = argv.index('--only')
        if idx + 1 < len(argv):
            only = set(p.strip() for p in argv[idx + 1].split(','))
    for key, func in SECTIONS:
        if only and key not in only:
            continue
        func(SECTIONS)

    print('')
    print('=' * 74)
    print('PASS %d  FAIL %d' % (PASS[0], FAIL[0]))
    print('=' * 74)
    return 0 if FAIL[0] == 0 else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:                                  # pragma: no cover
        import traceback
        traceback.print_exc()
        print('!! 守卫本身崩了：%s' % exc)
        sys.exit(1)
