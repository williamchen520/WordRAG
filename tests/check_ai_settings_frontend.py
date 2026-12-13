"""check_ai_settings_frontend.py —— 「AI 设置」前端的三条安全边界（V11.79）

为什么要有这个守卫（不是"多写一个测试"）：
  V11.78 把后端做成了四态（`off / local / online / auto`），V11.79 给它加了个界面。
  界面一旦写歪，**不会报错**，只会静默地把用户的 key 泄漏出去，或者绕过后端直接
  连第三方 —— 这两件事在运行期都**看不出来**。所以边界必须是**静态**钉住的：

    ① **前端不直连第三方**：所有出网请求的目标只能是本机 `/api/*`。
       （真正的出网只有后端 `ai/providers.py` 一处，见 `check_ai_modes.py` §8）
    ② **key 只在内存里过一手**：随 POST 发给本机后端，存完立刻清空；
       **不写 localStorage / sessionStorage / cookie**，也不许写进模板回显。
    ③ **只显示固定掩码**：后端只回 `key_set`，前端**没有真 key 可截**
       —— 所以出现 `slice/substring` 处理掩码 = 有人在脑中假设"前端拿到过 key"。

本脚本只做静态检查（读源码）；运行期行为（真的发了什么 body、关窗有没有清空）
由 `tests/verify_frontend_headless.js` 第 35 节负责。两边都要，缺一半就会漏。

用法（仓库根目录）：退出码 0 = 通过；1 = 有问题。
    ./venv_rag/Scripts/python.exe tests/check_ai_settings_frontend.py
    ./venv_rag/Scripts/python.exe tests/check_ai_settings_frontend.py --only 2,7
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS_DIR = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
MODULE = os.path.join(JS_DIR, 'ai-settings-module.js')
API_JS = os.path.join(JS_DIR, 'api.js')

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


def read(path):
    with io.open(path, encoding='utf-8', newline='') as fh:
        return fh.read()


def js_files():
    return [os.path.join(JS_DIR, n) for n in sorted(os.listdir(JS_DIR))
            if n.endswith('.js')]


def strip_js_comments(src):
    """去掉 // 与 /* */ 注释，**字符串内部不动**。

    ⚠️ 这个项目已经因为"守卫把注释当代码"红过三次（V11.70/76/78）。
    这次不能再犯：直接在源码里找 `fetch('http` 会把**解释这句话的注释**也算进去。
    实现是一个小状态机：进字符串就整段照抄（含转义），只在字符串外认注释。
    """
    out = []
    i = 0
    n = len(src)
    quote = None
    while i < n:
        ch = src[i]
        if quote:
            out.append(ch)
            if ch == '\\' and i + 1 < n:
                out.append(src[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'", '`'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == '/' and i + 1 < n and src[i + 1] == '/':
            while i < n and src[i] != '\n':
                i += 1
            continue
        if ch == '/' and i + 1 < n and src[i + 1] == '*':
            i += 2
            while i + 1 < n and not (src[i] == '*' and src[i + 1] == '/'):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return ''.join(out)


def call_args(src, name):
    """取出所有 `name(...)` 的**第一个实参原文**（按括号配平，认字符串）。

    用它而不是正则：`fetch(API_BASE + '/api/x/' + encodeURIComponent(w))`
    里有两层括号，正则会在第一个 `)` 就断掉，看到的是半截表达式。
    """
    args = []
    idx = 0
    needle = name + '('
    while True:
        i = src.find(needle, idx)
        if i < 0:
            return args
        j = i + len(needle)
        depth = 1
        quote = None
        start = j
        end = None
        comma = None
        while j < len(src):
            ch = src[j]
            if quote:
                if ch == '\\':
                    j += 2
                    continue
                if ch == quote:
                    quote = None
                j += 1
                continue
            if ch in ('"', "'", '`'):
                quote = ch
                j += 1
                continue
            if ch in '([{':
                depth += 1
            elif ch in ')]}':
                depth -= 1
                if depth == 0:
                    end = j
                    break
            elif ch == ',' and depth == 1 and comma is None:
                comma = j
            j += 1
        if end is None:
            return args
        args.append(src[start:end if comma is None else comma].strip())
        idx = end + 1


def function_body(src, name):
    """取 `var NAME = function(...) {` 的函数体（花括号配平，认字符串）。

    找不到就返回空串 —— 由调用方断言「函数必须存在」，别让"找不到"变成"检查通过"。
    """
    m = re.search(r'var\s+' + re.escape(name) + r'\s*=\s*function\s*\([^)]*\)\s*\{', src)
    if not m:
        return ''
    i = m.end()
    depth = 1
    quote = None
    while i < len(src):
        ch = src[i]
        if quote:
            if ch == '\\':
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'", '`'):
            quote = ch
            i += 1
            continue
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return src[m.end():i]
        i += 1
    return ''


# ============================================================================
# §1 出网目标只能是本机 /api/*
# ============================================================================
def sec1():
    sec('§1  出网目标：fetch / sendBeacon / WebSocket / XHR 的实参里不许有外网地址')
    offenders = []
    channels = 0
    for path in js_files():
        src = strip_js_comments(read(path))
        name = os.path.basename(path)
        for call in ('fetch', 'sendBeacon', 'WebSocket', 'XMLHttpRequest'):
            for arg in call_args(src, call):
                channels += 1
                if re.search(r'https?://|\bwss?://', arg):
                    offenders.append('%s: %s(%s)' % (name, call, arg[:60]))
    ok(channels > 0, '§1.0 扫到了 %d 个出网调用点（为 0 说明扫描本身坏了）' % channels)
    ok(not offenders,
       '§1.1 没有一处出网调用带绝对地址（命中 %r）—— 外网只能由后端发' % (offenders[:3] or ''))

    # 反向约束：确认真有一条带外网地址的调用能被这条判据抓住
    fake = "fetch('https://api.openai.com/v1/chat/completions')"
    fake_hit = [a for a in call_args(fake, 'fetch')
                if re.search(r'https?://', a)]
    ok(bool(fake_hit), '§1.2 反向约束：`fetch(\'https://…\')` 这种写法**会**被判据抓住')


# ============================================================================
# §2 前端不许拼模型接口路径
# ============================================================================
def sec2():
    sec('§2  模型接口路径不许出现在前端（/api/chat、/api/tags、/v1/chat/completions …）')
    tokens = ('/api/chat', '/api/tags', '/api/generate',
              '/v1/chat/completions', '/v1/models', '/api/embeddings')
    hits = []
    for path in js_files():
        raw = strip_js_comments(read(path))
        for tok in tokens:
            if tok in raw:
                hits.append('%s 里出现 %s' % (os.path.basename(path), tok))
    ok(not hits, '§2.1 前端 0 处模型接口路径（命中 %r）—— 它只该拼 /api/ai/*' % (hits[:3] or ''))


# ============================================================================
# §3 厂商域名只许出现在预设表里
# ============================================================================
VENDORS = ('openai.com', 'dashscope', 'moonshot', 'deepseek', 'bigmodel',
           'volces', 'qianfan', 'hunyuan', 'anthropic')


def _preset_span(src):
    """PRESETS 数组在源码里的行号区间（1 基）。找不到返回 (0, 0)。"""
    i = src.find('var PRESETS = [')
    if i < 0:
        return (0, 0)
    depth = 0
    j = src.find('[', i)
    k = j
    quote = None
    while k < len(src):
        ch = src[k]
        if quote:
            if ch == '\\':
                k += 2
                continue
            if ch == quote:
                quote = None
            k += 1
            continue
        if ch in ('"', "'", '`'):
            quote = ch
            k += 1
            continue
        if ch == '[':
            depth += 1
        elif ch == ']':
            depth -= 1
            if depth == 0:
                return (src[:i].count('\n') + 1, src[:k].count('\n') + 1)
        k += 1
    return (0, 0)


def sec3():
    sec('§3  厂商域名只许出现在「预设表」里（它只是填表用的文本，不参与任何请求）')
    lo, hi = _preset_span(strip_js_comments(read(MODULE)))
    ok(lo > 0, '§3.0 能在 ai-settings-module.js 里定位 PRESETS 数组（第 %d–%d 行）' % (lo, hi))

    outside = []
    for path in js_files():
        name = os.path.basename(path)
        raw = strip_js_comments(read(path))
        for ln, line in enumerate(raw.split('\n'), 1):
            low = line.lower()
            if not any(v in low for v in VENDORS):
                continue
            if name == 'ai-settings-module.js' and lo <= ln <= hi:
                continue
            outside.append('%s:%d' % (name, ln))
    ok(not outside,
       '§3.1 预设表之外 0 处厂商域名（命中 %r）—— 否则就是「第二份端点清单」' % (outside[:3] or ''))

    # 预设里出现的地址必须是 https（本地那个除外），且不能是半截路径
    raw = read(MODULE)
    bases = re.findall(r"base:\s*'([^']*)'", raw)
    ok(len(bases) >= 2, '§3.2 预设表里读到了 %d 个 base（太像空了）' % len(bases))
    bad = [b for b in bases if b and not (b.startswith('https://')
                                          or b.startswith('http://127.0.0.1'))]
    ok(not bad, '§3.3 预设里的地址要么 https，要么本机 127.0.0.1（异常 %r）' % (bad[:3] or ''))


# ============================================================================
# §4 key 不落地：localStorage / sessionStorage / cookie / 示例字面量
# ============================================================================
def sec4():
    sec('§4  key 不落地：不写本地存储、不写 cookie、代码里没有示例 key')
    hits = []
    for path in js_files():
        name = os.path.basename(path)
        raw = strip_js_comments(read(path))
        for call in ('setItem',):
            for arg in call_args(raw, call):
                # ⚠️ 只认 **AI 的 key**。`vocab-sync.js` 里有 `setItem(TOKEN_KEY, …)`
                # —— 那是云同步的登录 token，与模型 key 是两件事；把 `token` 一律算进来
                # 会变成"这条判据永远红"，然后大家把它关掉（V11.34 的老毛病）。
                if re.search(r'api[_-]?key|apikey|ai[_-]?key', arg, re.I):
                    hits.append('%s: %s(%s)' % (name, call, arg[:50]))
        if re.search(r'document\.cookie\s*=', raw):
            hits.append('%s: 出现 document.cookie =' % name)
    ok(not hits, '§4.1 没有把 key 写进 localStorage / cookie（命中 %r）' % (hits[:3] or ''))

    # 反向约束：判据本身得能红
    fake = "localStorage.setItem('ai_api_key', 'sk-x')"
    fake_hit = [a for a in call_args(fake, 'setItem')
                if re.search(r'api[_-]?key|apikey|ai[_-]?key', a, re.I)]
    ok(bool(fake_hit), '§4.2 反向约束：`setItem(\'ai_api_key\', …)` 会被抓住')

    sk = []
    for path in js_files():
        raw = strip_js_comments(read(path))
        if re.search(r"['\"]sk-[A-Za-z0-9]", raw):
            sk.append(os.path.basename(path))
    ok(not sk, '§4.3 代码里没有 `sk-…` 形式的示例 key（命中 %r）' % (sk[:3] or ''))

    # 承载 key 的只有一个字段：aiSettings.apiKey（且它只在模块里出现）
    holders = []
    for path in js_files():
        name = os.path.basename(path)
        raw = strip_js_comments(read(path))
        if name in ('app.js', 'ai-settings-module.js', 'api.js', 'use-ai-session.js'):
            continue
        if 'apiKey' in raw:
            holders.append(name)
    ok(not holders, '§4.4 key 只在 app.js / 模块 / api.js / use-ai-session.js 四处出现（别处 %r）'
       % (holders[:3] or ''))


# ============================================================================
# §5 模板：掩码显示，不回显
# ============================================================================
def _key_input_tag(html):
    """把 key 输入框那**一个** `<input …>` 标签原文取出来。

    ⚠️ 第一版这两条写的是「html 里有 `type="password"`」，结果**假绿**：
    云同步面板里也有一个密码框（`v-model="syncPass"`），把 AI 那个改成明文，
    判据照样绿。判据必须落在**这一个标签**上，不能落在"全文里有没有这个串"上。
    """
    hit = html.find('v-model="aiSettings.apiKey"')
    if hit < 0:
        return ''
    start = html.rfind('<input', 0, hit)
    end = html.find('>', hit)
    if start < 0 or end < 0:
        return ''
    return html[start:end + 1]


def sec5():
    sec('§5  模板层：只显示掩码；key 只能用 v-model 绑，不能 {{ }} 回显')
    html = read(INDEX)
    ok('{{ aiSettings.apiKey }}' not in html,
       '§5.1 模板里没有 `{{ aiSettings.apiKey }}`（那会把 key 画到页面上）')
    ok('v-model="aiSettings.apiKey"' in html,
       '§5.2 key 输入框用 v-model 绑定（只有这条路才能把值送进 POST）')
    tag = _key_input_tag(html)
    ok(bool(tag), '§5.3 能定位到 key 输入框那一个 <input> 标签')
    ok('type="password"' in tag,
       '§5.4 key 输入框是 type=password（不给人和录屏看；只查这一个标签，不查全文）')
    ok('autocomplete="off"' in tag, '§5.5 key 输入框关掉浏览器自动填充')
    ok('aiSettingsSummary.keyText' in html, '§5.6 状态区显示的是掩码字段（keyText），不是 key')
    ok('aiMask' in html, '§5.7 掩码常量也进模板（placeholder 用）')


# ============================================================================
# §6 模块里 0 处 fetch —— 必须走 api.js 的 AIConfigAPI
# ============================================================================
def sec6():
    sec('§6  ai-settings-module.js 自己不发请求，全部走 api.js 的 AIConfigAPI')
    src = strip_js_comments(read(MODULE))
    ok('fetch(' not in src, '§6.1 模块里 0 处 fetch（否则"只打 /api"就没人保证了）')
    ok('AIConfigAPI.getConfig' in src and 'AIConfigAPI.saveConfig' in src,
       '§6.2 读配置与写配置都经 AIConfigAPI')
    api = strip_js_comments(read(API_JS))
    ok('var AIConfigAPI' in api, '§6.3 api.js 里定义了 AIConfigAPI')
    ai_urls = re.findall(r"'(/api/ai/[^']*)'", api)
    ok(len(ai_urls) >= 2, '§6.4 api.js 里的 AI 地址至少有 status 与 config 两条（实际 %r）'
       % (ai_urls,))
    bad = [u for u in ai_urls if not u.startswith('/api/ai/')]
    ok(not bad, '§6.5 AIConfigAPI 只打 /api/ai/*（异常 %r）' % (bad[:3] or ''))


# ============================================================================
# §7 掩码是常量，不是"从真 key 上切一段"
# ============================================================================
def sec7():
    sec('§7  掩码是固定常量：前端拿不到真 key，任何 slice/substring 都是假想')
    src = strip_js_comments(read(MODULE))
    m = re.search(r"var\s+MASK\s*=\s*'([^']*)'", src)
    ok(bool(m), '§7.1 模块里有掩码常量 MASK')
    if m:
        mask = m.group(1)
        ok(len(mask) >= 6, '§7.2 掩码长度够（%d 个字符）' % len(mask))
        ok(not re.search(r'[A-Za-z0-9]', mask),
           '§7.3 掩码里不含字母数字（%r）—— 掩码不许"透露字符类别"' % mask)
    ok('slice(' not in src and 'substring(' not in src and 'substr(' not in src,
       '§7.4 模块里没有 slice/substring/substr（前端没有真 key 可切）')


# ============================================================================
# §8 测试连接必须 persist:false（不许偷偷写盘）
# ============================================================================
def sec8():
    sec('§8  「测试连接」必须 persist:false —— 测一下不等于保存')
    src = strip_js_comments(read(MODULE))
    body = function_body(src, 'testAIConnection')
    ok(bool(body), '§8.1 找得到 testAIConnection 的函数体')
    ok('persist' in body and 'false' in body,
       '§8.2 测试连接里显式写了 persist:false（实测：漏了就等于偷偷保存）')
    ok('saveConfig' in body, '§8.3 测试连接走的是 saveConfig（后端没有独立的探活接口）')
    ok('testApplied' in body,
       '§8.4 测试后置了 testApplied —— 界面才有「已临时生效、未写盘」那行提醒')
    ok('临时生效' in body or '未写盘' in body,
       '§8.5 测试结果里明说「临时生效 / 未写盘」（措辞是给用户看的，别只剩技术话）')

    save = function_body(src, 'saveAISettings')
    ok('persist' not in save or 'false' not in function_body(src, 'saveAISettings').split('persist')[1][:20],
       '§8.6 「保存」没有把 persist 写成 false（存就该存）')

    # 反向约束：把 persist:false 去掉，判据必须红
    fake = body.replace('body.persist = false', '')
    ok(fake != body and ('persist' not in fake or 'false' not in fake),
       '§8.7 反向约束：删掉 persist:false 之后这条判据会红')


# ============================================================================
# §9 「清除配置」只清 key + 模式，不夹带地址
# ============================================================================
def sec9():
    sec('§9  「清除配置」只发 clear_key + mode，不夹带地址/模型')
    src = strip_js_comments(read(MODULE))
    body = function_body(src, 'clearAISettings')
    ok(bool(body), '§9.1 找得到 clearAISettings 的函数体')
    ok('clear_key' in body, '§9.2 清除配置带 clear_key')
    ok("mode: 'auto'" in body or 'mode:"auto"' in body.replace(' ', ''),
       '§9.3 清除配置把模式收回 auto')
    ok('online:' not in body.replace(' ', '') and 'local:' not in body.replace(' ', ''),
       '§9.4 清除配置不构造 local / online（那会变成「改配置」而不是「清除」）')
    ok('api_key' not in body, '§9.5 清除配置不夹带 api_key')


# ============================================================================
# §10 模板锚点齐全（少一个 = 按钮点了没反应 / 整站白屏）
# ============================================================================
def sec10():
    sec('§10  模板锚点：入口按钮、弹窗、四个模式、六组动作、测试结果')
    html = read(INDEX)
    need = [
        ('@click="openAISettings"', '顶栏入口按钮'),
        ('v-if="aiSettings.open"', '弹窗开关'),
        ('@click.self="closeAISettings"', '点遮罩关闭'),
        ('@click="closeAISettings"', '关闭按钮'),
        ('v-model="aiSettings.mode"', '模式选择（v-model）'),
        ('value="auto"', '模式：auto'),
        ('value="local"', '模式：local'),
        ('value="online"', '模式：online'),
        ('value="off"', '模式：off'),
        ('v-model="aiSettings.preset"', '服务商预设下拉'),
        ('@click="applyAISettingPreset"', '套用预设'),
        ('v-model="aiSettings.localBase"', '本地 Base URL'),
        ('v-model="aiSettings.localModel"', '本地模型名'),
        ('v-model="aiSettings.onlineBase"', '在线 Base URL'),
        ('v-model="aiSettings.onlineModel"', '在线模型名'),
        ('@click="testAIConnection"', '测试连接'),
        ('@click="saveAISettings"', '保存'),
        ('@click="clearAISettings"', '清除配置'),
        ('v-for="row in aiSettings.testChain"', '逐后端测试结果'),
        ('aiSettingsSummary.modeText', '当前状态：模式'),
        ('aiSettingsSummary.activeText', '当前状态：实际在用'),
        ('aiSettingsSummary.degraded', '当前状态：降级提示'),
    ]
    missing = [(a, why) for a, why in need if a not in html]
    ok(not missing, '§10.1 %d 个模板锚点齐全（缺：%r）'
       % (len(need), [m[1] for m in missing] or ''))

    ok('<script src="js/ai-settings-module.js"></script>' in html,
       '§10.2 index.html 加载了 ai-settings-module.js')
    order = html.find('js/ai-settings-module.js')
    app = html.find('js/app.js')
    ok(order > 0 and app > order, '§10.3 模块在 app.js 之前加载（否则工厂不存在）')

    # div 配平：查**整份** index.html。
    # ⚠️ 为什么不是只查新块：切块边界靠注释字符串，切歪一点就会把 `#app` 的收尾 div
    # 算进来（第一版就是这么假的：33 开 / 34 闭）。整份配平不受切法影响 ——
    # 新块少一个 `</div>` 时整份就不平衡，照样红。
    opens = len(re.findall(r'<div\b', html))
    closes = len(re.findall(r'</div>', html))
    ok(opens == closes,
       '§10.4 index.html 的 div 配平（开 %d / 闭 %d）' % (opens, closes))


SECTIONS = [sec1, sec2, sec3, sec4, sec5, sec6, sec7, sec8, sec9, sec10]


def main(argv):
    only = None
    if '--only' in argv:
        raw = argv[argv.index('--only') + 1]
        only = set(int(x) for x in raw.split(',') if x.strip())
    say('AI 设置前端守卫（V11.79）  前端目录：%s' % os.path.relpath(JS_DIR, ROOT))
    for idx, fn in enumerate(SECTIONS, 1):
        if only and idx not in only:
            continue
        try:
            fn()
        except Exception as e:                        # 抛异常 = 这一节红，不中断其余
            FAIL[0] += 1
            say('  FAIL  §%d 抛异常：%s' % (idx, e))
    say('')
    say('=' * 74)
    say('%s  PASS %d  FAIL %d' % ('PASS' if FAIL[0] == 0 else 'FAIL', PASS[0], FAIL[0]))
    say('=' * 74)
    return 0 if FAIL[0] == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
