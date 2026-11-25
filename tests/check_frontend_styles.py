"""check_frontend_styles.py —— 模板类名必须有样式归属（V11.128）

为什么要有这个守卫（不是"多写一个测试"）：
  V11.125 写「词源故事」按钮时用了 `class="btn btn-sm etymology-story-btn"`，
  而 `.btn` / `.btn-sm` / `.btn-xs` 在任何 CSS 文件里都**不存在**（单 CSS 文件，
  无跨文件定义）。结果是：`.etymology-story-btn` 只给了背景/边框/字色，
  padding、圆角、cursor 全落空 → 按钮一直是**浏览器原生外观**，
  紧挨着 V11.126 的 `.confusable-btn`（自足胶囊）并排，一新一旧特别扎眼。

  这类缺陷在运行期**不会报错**，也不会让任何测试变红 —— 它只是"看着有、其实没样式"。
  唯一能钉住它的办法是静态比对：模板里每个静态类名，CSS 里必须有对应规则，
  或者明确登记为「纯包裹 / 无需样式」并写清理由。

判据（三件事必须同时成立，缺一个就是假绿）：
  ① 模板静态 class 里的 token，CSS（**剥掉注释后**）要有 `.token` 规则；
  ② 白名单里登记的项，必须**真的仍然没有样式** —— 否则白名单过期，
     会永久掩蔽新出现的同类 bug（白名单自己也得被检查）；
  ③ 反向约束：往模板里注入 `class="btn btn-sm"` 必须被判据抓住。

  ★ 注释必须剥掉再收类名：把 `.btn` 写进 CSS 注释里，不能让 §1 以为它"有定义"。
    这是 `check_schema_contract.py` SC-05 的同一个教训 —— 用正则扫源码时，
    `/* ... .btn ... */` 会被当成真规则，而"重抽再比"的守卫用同一个解析器，
    同错两次照样绿。

用法（仓库根目录）：退出码 0 = 通过；1 = 有问题。
    python tests/check_frontend_styles.py
    python tests/check_frontend_styles.py --only 1
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')
INDEX = os.path.join(FRONT, 'index.html')
CSS_DIR = os.path.join(FRONT, 'css')

PASS = [0]
FAIL = [0]

# 登记为「无需样式」的类。**每一条都要写清为什么**，否则下一个人没法判断能否删。
# 判据 §2 会反过来核验：这里的每一项都必须真的仍然没有样式。
ALLOW_UNSTYLED = {
    'ai-settings-btn-icon': '纯 emoji 图标 span（⚙️），无尺寸/颜色需求',
    'confusable-body': '纯包裹，子元素 .confusable-basis-* / .confusable-chip 自带样式',
    'morph-body': '纯包裹，子元素 .morph-verb / .morph-noun 等自带样式',
    'quiz-entry': '纯包裹，子元素 .quiz-entry-title / .quiz-entry-desc 自带样式',
    'quiz-question': '纯包裹，子元素 .cz-question / .quiz-* 自带样式',
    'tip-body': '纯包裹，内文由 v-html 注入，文字样式由 .tip-* 给',
    'wordnet-body': '纯包裹，子元素 .wordnet-sense 自带样式',
}


def say(msg=''):
    print(msg)


def ok(cond, msg):
    if cond:
        PASS[0] += 1
        say('  PASS  %s' % msg)
    else:
        FAIL[0] += 1
        say('  FAIL  %s' % msg)


def sec(title):
    say('')
    say('=' * 74)
    say(title)
    say('=' * 74)


def read(path):
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read()


# ---------------------------------------------------------------------------
# 采集
# ---------------------------------------------------------------------------
def strip_css_comments(text):
    """去掉 /* ... */ —— 不剥注释，注释里提到 `.btn` 就会被当成"已定义"。

    ★ 注释内容换成**等量换行**，不是直接删掉：直接删会让后面所有行号往前缩，
      §6 报出来的行号全错（拿错误行号去删声明，会删到别的规则里的 font-size）。
      2026-11-25 实测：26 条死声明只定位到 3 条，其余行号全偏。
    """
    return re.sub(r'/\*.*?\*/', lambda m: '\n' * m.group(0).count('\n'), text, flags=re.S)


def css_class_names(css_text):
    """剥注释 + 去掉 url(...) 后取所有 `.class` 名。"""
    body = strip_css_comments(css_text)
    body = re.sub(r'url\([^)]*\)', '', body)
    # 属性选择器里可能出现 `[class~="x"]` 之类，先摘掉方括号内容
    body = re.sub(r'\[[^\]]*\]', '', body)
    return set(re.findall(r'\.([A-Za-z_][\w-]*)', body))


def template_tags(html):
    """产出 (起始偏移, 标签文本)。认引号，避免 `v-if="a > b"` 把标签截断。

    ★ 引号只在**属性值位置**才算引号（紧跟在 `=` 之后）。旧版对任何位置的
      `'` / `"` 都开引号：模板正文里一个撇号（`don't`、`'pn-'` 之外的文本）
      就会让扫描器卡在引号里，之后所有 `>` 都不认，**整个文件后半段的标签
      全部丢失**（2026-11-25 实测：12.4 万字节之后的 label / div 一个都没收到，
      §1 照样绿 —— 少收类名不会让它红，就是这么静默）。
    """
    i, n = 0, len(html)
    while i < n:
        lt = html.find('<', i)
        if lt < 0:
            return
        j = lt + 1
        if j < n and html[j] == '/':
            j += 1
        if j >= n or not (html[j].isalpha() or html[j] == '!'):
            i = lt + 1
            continue
        quote = None
        after_eq = False
        while j < n:
            ch = html[j]
            if quote:
                if ch == quote:
                    quote = None
            elif ch in ('"', "'"):
                if after_eq:
                    quote = ch
            elif ch == '=':
                after_eq = True
            elif ch == '>':
                break
            elif not ch.isspace():
                after_eq = False
            j += 1
        yield lt, html[lt:j + 1]
        i = j + 1


def static_class_tokens(html):
    """模板**静态** class 属性里的 token。`:class` / `v-bind:class` 是动态的，跳过。"""
    tokens = {}
    for off, tag in template_tags(html):
        for m in re.finditer(r'''(?<![\w:.-])class\s*=\s*"([^"]*)"''', tag):
            for cls in m.group(1).split():
                if '{' in cls or '}' in cls or '{{' in cls:
                    continue           # 动态拼接（:class="{ a: b }"）不算静态
                line = html[:off].count('\n') + 1
                tokens.setdefault(cls, line)
    return tokens


def all_css():
    names = set()
    files = []
    for fn in sorted(os.listdir(CSS_DIR)):
        if fn.endswith('.css'):
            files.append(fn)
            names |= css_class_names(read(os.path.join(CSS_DIR, fn)))
    return names, files


# ---------------------------------------------------------------------------
# §1 模板用到的类必须 CSS 有定义（或白名单）
# ---------------------------------------------------------------------------
def find_unstyled(html, defined):
    """返回「用了但 CSS 没定义、且没登记」的类名列表。

    单独抽出来是因为 §3 / §5 的变异测试要在**注入**的模板上跑同一条判据 ——
    但它们期望的是"被抓到"，不能计进 FAIL（否则变异测试自己把守卫弄红）。
    """
    tokens = static_class_tokens(html)
    missing = sorted(set(tokens) - set(defined))
    return ['%s(L%d)' % (c, tokens[c]) for c in missing if c not in ALLOW_UNSTYLED]


def sec1():
    sec('§1  模板静态类名必须有样式归属（否则是「看着有、其实没样式」）')
    html = read(INDEX)
    defined, files = all_css()
    tokens = static_class_tokens(html)

    ok(len(tokens) > 500, '§1.0 模板里收到 %d 个静态类名（太少说明扫描坏了）' % len(tokens))
    ok(len(defined) > 500, '§1.1 CSS（%s）剥注释后收到 %d 个类名' % ('/'.join(files), len(defined)))

    bad = find_unstyled(html, defined)
    total_missing = len(set(tokens) - defined)
    ok(not bad,
       '§1.2 模板没有「用了但没样式」的新类（共 %d 个无样式，其中已登记 %d 个；未登记 %r）'
       % (total_missing, total_missing - len(bad), bad[:6]))


# ---------------------------------------------------------------------------
# §2 白名单不能过期（过期的白名单会永久掩蔽新 bug）
# ---------------------------------------------------------------------------
def sec2(defined=None):
    sec('§2  白名单自证：登记为「无需样式」的类必须真的仍然没有样式')
    defined, _files = all_css() if defined is None else (defined, [])
    stale = sorted(c for c in ALLOW_UNSTYLED if c in defined)
    ok(not stale,
       '§2.1 白名单里没有「其实已经有样式」的过期项（过期项 %r —— 该删掉，否则会掩蔽同类新 bug）'
       % (stale[:6],))
    ok(len(ALLOW_UNSTYLED) >= 5,
       '§2.2 白名单 %d 项，每项都带理由（空字典会让 §1.2 变成橡皮章）' % len(ALLOW_UNSTYLED))


# ---------------------------------------------------------------------------
# §3 反向约束：注入 `class="btn btn-sm"` 必须被抓
# ---------------------------------------------------------------------------
def sec3():
    sec('§3  反向约束：往模板里注入 `class="btn btn-sm"` 必须被判据抓住')
    html = read(INDEX)
    ok('btn btn-sm' not in html, '§3.0 模板里确实没有 `btn btn-sm`（P2 已清理）')
    # 判据必须是 **token 边界**（空白分隔），不能用 \bbtn\b ——
    # `ai-settings-btn` 的 `-btn` 也满足 \b，会误判成"模板里还有 btn"。
    ok(re.search(r'''class\s*=\s*"(?:[^"]*\s)?btn(?:\s[^"]*)?"''', html) is None,
       '§3.1 模板里没有任何独立 `btn` token（「靠基类」的写法已清零）')

    injected = html.replace('<body>', '<body>\n<div class="btn btn-sm probe-only"></div>', 1)
    ok(injected != html, '§3.2 注入点存在（<body>）—— 否则这条反向约束是空转')
    defined, _ = all_css()
    bad = find_unstyled(injected, defined)
    hit = any(c.startswith('btn(') for c in bad)
    ok(hit, '§3.3 注入后被 §1 判红（命中 %r）—— 说明判据不是恒真' % (bad[:3] or ''))


# ---------------------------------------------------------------------------
# §4 注释不算定义（SC-05 的同一个教训）
# ---------------------------------------------------------------------------
def sec4():
    sec('§4  CSS 注释里提到的类名不算「已定义」')
    raw = read(os.path.join(CSS_DIR, 'style.css'))
    hit_raw = '.btn' in raw
    hit_stripped = '.btn' in strip_css_comments(raw)
    ok(hit_raw, '§4.0 style.css 原文里确实出现 `.btn`（只在我的 P2 说明注释里）')
    ok(not hit_stripped,
       '§4.1 剥掉注释后 `.btn` 不再出现 —— 注释骗不过 §1（不剥就会重演 SC-05 的同错两次）')
    # 直接证明：把一句"看起来像规则"的注释塞进去，不能改变类名集合
    probe = '/* .zzz-probe { color: red } */\n' + raw
    ok('zzz-probe' in probe and 'zzz-probe' not in css_class_names(probe),
       '§4.2 注释里写 `.zzz-probe { ... }` 也不会被收成类名')


# ---------------------------------------------------------------------------
# §5 判据不是「只查白名单」：删掉一个真实定义必须被抓
# ---------------------------------------------------------------------------
def sec5():
    sec('§5  判据不是只查白名单：把一个真实定义删掉必须被抓')
    html = read(INDEX)
    defined, _ = all_css()
    ok('section' in defined, '§5.0 `.section` 本来有定义（作为反例的靶子）')
    reduced = set(defined) - {'section'}
    bad = find_unstyled(html, reduced)
    ok(any(c.startswith('section(') for c in bad),
       '§5.1 删掉 `.section` 定义后 §1 判红（命中 %r）' % (bad[:3] or ''))


# ---------------------------------------------------------------------------
# §6 按钮字号必须带 !important —— 否则被全局 `button` 规则压掉
# ---------------------------------------------------------------------------
# `button { font-size: 14px !important }` 是 (0,0,1) + !important：
# 任何不带 !important 的 `.xxx-btn { font-size: 12px }` 都**永远不会生效**。
# 这类声明运行期不报错、不白屏，只是"改了没用"—— 与 §1 是同一类隐缺陷
# （看着写了、其实不生效），只是方向相反：§1 抓"没样式"，§6 抓"有样式但被压"。
GLOBAL_FONT_OWNERS = {'button', 'input', 'textarea', 'select'}


def css_rules(css_text):
    """产出 (行号, 选择器, 声明体)。只认不含嵌套的简单规则块。"""
    body = strip_css_comments(css_text)
    for m in re.finditer(r'([^{}();]+)\{([^{}]*)\}', body):
        yield body[:m.start()].count('\n') + 1, ' '.join(m.group(1).split()), m.group(2)


def class_hosts(html):
    """类名 → 宿主标签集合。用 template_tags 按**整个标签**取，class 写多行也认。"""
    out = {}
    for off, tag in template_tags(html):
        t = re.match(r'<\s*([A-Za-z][\w-]*)', tag)
        if not t:
            continue
        for m in re.finditer(r'''(?<![\w:.-])class\s*=\s*"([^"]*)"''', tag):
            for cls in m.group(1).split():
                if '{' in cls or '{' in cls:
                    continue
                out.setdefault(cls, set()).add(t.group(1).lower())
    return out


def find_dead_font_size(css_text, hosts):
    """返回「字号被全局规则压掉」的规则：[(行号, 选择器, 值)]。

    只判宿主**全部**落在 GLOBAL_FONT_OWNERS 里的规则 ——
    `.import-file-btn` 挂在 `<label>` 上、`.help-btn-icon` 挂在 `<span>` 上，
    它们的 font-size 是真生效的，不许误伤。

    ★ 只取选择器**最后一段**：`.filter-select option { font-size: 12px }` 作用在
      `<option>` 上，而全局 `input, textarea, select` 规则管不到 option ——
      按前面的 `.filter-select` 去判，会把一条**生效**的声明判成死声明。
    """
    dead = []
    for line, sel, body in css_rules(css_text):
        m = re.search(r'font-size\s*:\s*([^;]+)', body)
        if not m or '!important' in m.group(1):
            continue
        last = sel.split()[-1] if sel.split() else ''
        last = re.sub(r'::?[\w-]+(\([^)]*\))?', '', last)      # 去掉伪类
        classes = re.findall(r'\.([A-Za-z_][\w-]*)', last)
        if not classes:
            continue                       # 裸选择器 / 标签后代选择器不在本判据范围
        owners = set()
        for c in classes:
            owners |= hosts.get(c, set())
        if owners and owners <= GLOBAL_FONT_OWNERS:
            dead.append((line, sel, m.group(1).strip()))
    return dead


def sec6():
    sec('§6  按钮字号不带 !important 就是死声明（被全局 button 规则压掉）')
    html = read(INDEX)
    css = read(os.path.join(CSS_DIR, 'style.css'))
    hosts = class_hosts(html)

    # §6.0 宿主表本身要可用：button 类必须能被认出来
    ok(hosts.get('search-btn') == {'button'},
       '§6.0 宿主表可用：`.search-btn` → %r' % (sorted(hosts.get('search-btn', [])),))
    ok(hosts.get('import-file-btn') == {'label'},
       '§6.1 宿主表能认出例外：`.import-file-btn` → %r（label，不受 button 规则约束）'
       % (sorted(hosts.get('import-file-btn', [])),))

    dead = find_dead_font_size(css, hosts)
    ok(not dead,
       '§6.2 没有带死字号的按钮规则（实得 %d 条：%r）' % (len(dead), dead[:4]))

    # §6.3 反向：注入一条死声明必须被抓
    probe = css + '\n.zz-probe-btn {\n    font-size: 13px;\n    padding: 4px;\n}\n'
    probe_hosts = dict(hosts)
    probe_hosts['zz-probe-btn'] = {'button'}
    hit = find_dead_font_size(probe, probe_hosts)
    ok(any(s == '.zz-probe-btn' for _, s, _ in hit),
       '§6.3 注入 `.zz-probe-btn { font-size: 13px }` 被抓（命中 %r）'
       % ([x for x in hit if x[1] == '.zz-probe-btn'][:1],))

    # §6.4 反向：同一规则加 !important 后不该被抓（判据不能一棍子打死所有声明）
    probe2 = css + '\n.zz-probe-btn2 {\n    font-size: 13px !important;\n}\n'
    probe_hosts['zz-probe-btn2'] = {'button'}
    ok(not [x for x in find_dead_font_size(probe2, probe_hosts) if x[1] == '.zz-probe-btn2'],
       '§6.4 带 !important 的同类声明不被判红（那不是死声明，是例外）')


SECTIONS = [sec1, sec2, sec3, sec4, sec5, sec6]


def main(argv):
    only = None
    if '--only' in argv:
        raw = argv[argv.index('--only') + 1]
        only = set(int(x) for x in raw.split(',') if x.strip())
    say('前端样式归属守卫（V11.128）  前端目录：%s' % os.path.relpath(FRONT, ROOT))
    for idx, fn in enumerate(SECTIONS, 1):
        if only and idx not in only:
            continue
        try:
            fn()
        except Exception as e:                     # 抛异常 = 这一节红，不中断其余
            FAIL[0] += 1
            say('  FAIL  §%d 抛异常：%s' % (idx, e))
    say('')
    say('=' * 74)
    say('%s  PASS %d  FAIL %d' % ('PASS' if FAIL[0] == 0 else 'FAIL', PASS[0], FAIL[0]))
    say('=' * 74)
    return 0 if FAIL[0] == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
