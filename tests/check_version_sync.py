# -*- coding: utf-8 -*-
"""版本号同步守卫（V11.88）。

钉住的是「**改一次版本号，六处声明必须一起走**」。这条待办从 V11.35 就挂在 AGENTS §6，
挂了五十多个版本没做，中间已经真错过三次：

| 事故 | 现象 |
|---|---|
| V11.34 | `app.js` 的 `APP_VERSION` 仍是 `V11.33`，而四份文档全写 V11.34 —— **四份文档互相校对过，没有一份去读代码** |
| V11.85 / V11.86 | 交接板 §0 的「版本」行停在 V11.84，两版没往上推（只在日志里留了记录） |
| V11.87 | `AGENTS.md` 的规模行盖着 `V11.86 实测`，数字却是 V11.87 量出来的（本守卫第一次跑就抓到了） |

| 段 | 防的是什么 |
|---|---|
| §1 | **单一来源**：整体号只许 `app.js` 一份、后端号只许 `web_api.py` 一份；后端号不许跑到整体号前面 |
| §2 | **六处文档声明**必须都等于整体号（锚点都是「这一版是谁」，不是文件里出现过的历史版本号） |
| §3 | 版本历史**结构**：头部「最新版本」、本章节存在、章节里的「本版三数」与**当场上算**的一致 |
| §4 | **次第**（第 N 次）两份文档必须同时改，且数要相同 |
| §5 | **两套号分开**必须写在文档里（分开本身合法，偷偷分开不合法） |
| §6 | **规模数字**与 `measure_code_size.py` 实跑一致（不抄第二份，直接调那个脚本） |
| §7 | **内建自测**：把判据喂进做坏的输入，必须判红 —— 防「守卫自己恒真」 |

为什么不做「扫描文件里所有 V11.x 然后要求全等」：文档里躺着 150 多个历史版本号（演进史、
「上一版是…」、反例引用），那种写法只有两种结局 —— 要么永远红，要么被迫把判据放宽到恒真。

跑法：`venv_rag\\Scripts\\python.exe tests/check_version_sync.py`
"""

import ast
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

APPJS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
WEBAPI = os.path.join(ROOT, 'web_service', 'web_api.py')
README = os.path.join(ROOT, 'README.md')
AGENTS = os.path.join(ROOT, 'AGENTS.md')
ARCH = os.path.join(ROOT, 'docs', 'ARCHITECTURE.md')
VH = os.path.join(ROOT, 'docs', 'VERSION_HISTORY.md')
HANDOFF = os.path.join(ROOT, 'docs', 'HANDOFF.md')
MSIXDOC = os.path.join(ROOT, 'docs', 'MSIX_PACKAGING.md')
MEASURE = os.path.join(HERE, 'measure_code_size.py')

# 只认「V11.88」这种两段式；三段的 11.88.0.0 是交付层资源号，另由 check_msix.py 管
VER_RE = re.compile(r'^V\d+\.\d+$')

CODE_DIRS = ('web_service', 'frontend/vue_latest/js', 'data_processing',
             'morpheme_processing', 'tools')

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


def sect(name):
    print('\n=== %s' % name)


def read(path):
    with io.open(path, encoding='utf-8', errors='replace', newline='') as fp:
        return fp.read()


# ══════════════════════════════════════════════════════════════ 纯判据（§7 直接测它们）


def ver_tuple(v):
    """'V11.88' → (11, 88)；不合法返回 None。"""
    if not v or not VER_RE.match(v):
        return None
    major, minor = v[1:].split('.')
    return (int(major), int(minor))


CN_DIGITS = {'零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
             '六': 6, '七': 7, '八': 8, '九': 9}
CN_UNITS = {'十': 10, '百': 100}


def cn2int(s):
    """'第五十次' 里的「五十」→ 50。只处理 0–999，够用且不猜。"""
    if not s:
        return None
    if s.isdigit():
        return int(s)
    total, cur = 0, 0
    for ch in s:
        if ch in CN_DIGITS:
            cur = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            total += (cur or 1) * CN_UNITS[ch]
            cur = 0
        else:
            return None
    return total + cur


def find_claims(text, pattern):
    """按锚点捞「当前版本」声明，返回 [(行号, 命中值)]。"""
    out = []
    for m in re.finditer(pattern, text, re.M):
        out.append((text[:m.start()].count('\n') + 1, m.group(1)))
    return out


def judge_claim(text, pattern, want, norm=None):
    """→ (是否通过, 说明, 命中列表)。

    判据三条：① 至少命中一处（锚点没命中 = 有人改了措辞，声明就此失联）；
    ② 所有命中值都等于 want（有一处停留旧版就是漂移）；
    ③ norm 负责把「11.88」补成「V11.88」这类形态差异。
    """
    hits = find_claims(text, pattern)
    if not hits:
        return False, '锚点没命中（声明失联）', hits
    vals = []
    for line, raw in hits:
        v = norm(raw) if norm else raw
        vals.append((line, raw, v))
    bad = [t for t in vals if t[2] != want]
    if bad:
        return False, '；'.join('第 %d 行是 %s' % (ln, raw) for ln, raw, _v in bad), hits
    return True, '第 %s 行 = %s' % (', '.join(str(t[0]) for t in vals), want), hits


def recompute_stats(text):
    """版本历史的三个数，按文档里自己写的口径现算。"""
    uniq = len(set(re.findall(r'V\d+\.\d+(?:\.\d+)?', text)))
    heads = re.findall(r'^### .*$', text, re.M)
    with_sec = len(set(re.findall(r'V11\.\d+', '\n'.join(heads))))
    title_lines = len([h for h in heads if 'V11' in h])
    return uniq, with_sec, title_lines


def latest_iter(text, pattern):
    """从「第N次 …Vx」的多次出现里取 N 最大的那条 → (N, 'Vx')。

    取最大而不是取最后一处：文档是追加式历史，某一段里「第N次」后面紧跟的号可能是
    别的版本号，靠位置取容易取错；靠「次第最大」这个语义取不会错。
    """
    best = None
    for m in re.finditer(pattern, text):
        n = cn2int(m.group(1))
        if n is None:
            continue
        if best is None or n > best[0]:
            best = (n, m.group(2))
    return best


def count_sections(text, ver):
    """含该版本号的 `### ` 标题有几处（区间式标题如「（V10.1 - V10.9）」不含 V11.x，天然不算）。"""
    pat = r'^### .*?\b' + re.escape(ver) + r'\b(?!\d)'
    return len(re.findall(pat, text, re.M))


# ══════════════════════════════════════════════════════════════ 取代码侧版本（单一来源）

app_src = read(APPJS)
web_src = read(WEBAPI)

app_hits = re.findall(r"^var APP_VERSION = '([^']+)';", app_src, re.M)
APP = app_hits[0] if app_hits else None

api_vals = []
try:
    tree = ast.parse(web_src)
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for tgt in node.targets:
            if isinstance(tgt, ast.Name) and tgt.id == 'API_VERSION':
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    api_vals.append((node.lineno, node.value.value))
except SyntaxError as exc:                                   # 源码都读不了，后面全没意义
    print('源码解析失败：%s' % exc)
    sys.exit(2)

API = api_vals[0][1] if api_vals else None

sect('§1 单一版本源：整体号在 app.js，后端号在 web_api.py，各只有一份')
ok(len(app_hits) == 1,
   '§1.1 `frontend/vue_latest/js/app.js` 里 `var APP_VERSION` 恰好一处（当前 %d 处）' % len(app_hits))
ok(bool(APP) and bool(ver_tuple(APP)),
   '§1.2 整体号格式合法：%r' % APP)
ok(len(api_vals) == 1,
   '§1.3 `web_service/web_api.py` 模块级 `API_VERSION` 恰好一处（当前 %d 处）' % len(api_vals))
ok(bool(API) and bool(ver_tuple(API)),
   '§1.4 后端号格式合法：%r' % API)

# 全仓库的「定义」只许这两处（用行首锚点，嵌在字符串里的副本不算）
stray = []
for sub in CODE_DIRS:
    base = os.path.join(ROOT, sub.replace('/', os.sep))
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in ('__pycache__', 'vendor')]
        for fn in filenames:
            if not fn.endswith(('.py', '.js')):
                continue
            p = os.path.join(dirpath, fn)
            txt = read(p)
            for m in re.finditer(r'^(?:var )?(APP_VERSION|API_VERSION) = ', txt, re.M):
                stray.append('%s:%d' % (os.path.relpath(p, ROOT).replace(os.sep, '/'),
                                        txt[:m.start()].count('\n') + 1))
norm_stray = sorted(set(stray))
ok(len(norm_stray) == 2,
   '§1.5 代码目录里 `APP_VERSION` / `API_VERSION` 定义共 2 处（当前 %d 处：%s）'
   % (len(norm_stray), ', '.join(norm_stray) or '无'))
ok(all(s.startswith('frontend/vue_latest/js/app.js:') or s.startswith('web_service/web_api.py:')
       for s in norm_stray),
   '§1.6 那 2 处就在这两个文件里，没有第三个副本替它们做决定')

if APP and API:
    ta, ti = ver_tuple(APP), ver_tuple(API)
    ok(ti[0] == ta[0] and ti[1] <= ta[1],
       '§1.7 后端号不许跑到整体号前面：API %s / APP %s' % (API, APP))

# ══════════════════════════════════════════════════════════════ §2 六处文档声明
sect('§2 六处「当前版本」声明必须都等于整体号 %s' % APP)

ANCHORS = [
    ('§2.1', README, r'^> 当前版本：\*\*(V\d+\.\d+)\*\*', None, 'README 顶部'),
    ('§2.2', VH, r'^> 最新版本：(V\d+\.\d+)', None, '版本历史头部'),
    ('§2.3', HANDOFF, r'^\| 版本 \| \*\*(V\d+\.\d+)\*\*', None, '交接板状态表「版本」行'),
    ('§2.4', MSIXDOC, r'当前产物 (\d+\.\d+)', lambda s: 'V' + s, 'MSIX 文档标题'),
]

doc_src = {}
for tag, path, pattern, norm, label in ANCHORS:
    text = doc_src.get(path) or read(path)
    doc_src[path] = text
    good, why, hits = judge_claim(text, pattern, APP, norm)
    ok(good, '%s %s 的当前版本声明 = %s（%s）' % (tag, label, APP, why))

ok(len(doc_src[MSIXDOC]) > 0 and '<' not in (doc_src[MSIXDOC].split('\n')[0] or ''),
   '§2.5 MSIX 文档标题能读出行首（H1 没被写坏）')

# ─────────────────────────────────────────── §2.6 用户文档里的「产物指针」
# V11.96 加的：**一天里漂移了两次**。11.94 / 11.95 / 11.96 升完号，
# `INSTALL_AND_USAGE.md` 与 `MSIX_INSTALL_WALKTHROUGH.md` 仍写着
# `Setup-11.94.0.0.exe` / `..._11.94.0.0_x64-withdata.msix`，而 `_out` 里那几个文件
# 早被移进 `_work/superseded-*` 了 —— 用户照文档找文件会扑空，
# 而这两份恰恰是**给不懂命令行的人看的**（他们没法自己猜「大概是新版本吧」）。
#
# 只查**版本号一致性**，不查文件是否存在：`_out` 不在 git 里，新克隆的仓库上
# 「产物不存在」是正常态（存在性由 `check_msix` 负责，它有自己的跳过规则）。
USER_DOCS = [os.path.join(ROOT, 'docs', 'INSTALL_AND_USAGE.md'),
             os.path.join(ROOT, 'docs', 'MSIX_INSTALL_WALKTHROUGH.md')]
ART_PATTERNS = [re.compile(r'Setup-(\d+\.\d+)\.0\.0'),
                re.compile(r'_(\d+\.\d+)\.0\.0_x64')]
for _p in USER_DOCS:
    _text = read(_p)
    _found = sorted({v for _pat in ART_PATTERNS for v in _pat.findall(_text)})
    ok(bool(_found) and all('V' + _v == APP for _v in _found),
       '§2.6 %s 里的产物文件名版本 = %s（文档写的是 %s）'
       % (os.path.basename(_p), APP, _found or '没找到任何产物文件名'))

# ══════════════════════════════════════════════════════════════ §3 版本历史结构
sect('§3 版本历史：本章节存在，且「三个数」是当场上算的，不是抄的')

vh_src = doc_src[VH]
ok(count_sections(vh_src, APP) == 1,
   '§3.1 版本历史里 %s 的 `###` 章节恰好一处（当前 %d 处）' % (APP, count_sections(vh_src, APP)))

uniq, with_sec, title_lines = recompute_stats(vh_src)
m_stats = re.search(r'本版（(V\d+\.\d+)）三个数 \*\*(\d+) / (\d+) / (\d+)\*\*', vh_src)
ok(bool(m_stats), '§3.2 找得到「本版（Vx）三个数 **a / b / c**」这一行（否则声明失联）')
if m_stats:
    stamp, s_uniq, s_sec, s_len = m_stats.group(1), int(m_stats.group(2)), int(m_stats.group(3)), int(m_stats.group(4))
    ok(stamp == APP, '§3.3 统计行的版本戳 = %s（当前 %s）' % (APP, stamp))
    ok((s_uniq, s_sec, s_len) == (uniq, with_sec, title_lines),
       '§3.4 三个数与现算一致：写 %d / %d / %d，算 %d / %d / %d'
       % (s_uniq, s_sec, s_len, uniq, with_sec, title_lines))
    ok(s_uniq >= s_sec and s_sec <= s_len,
       '§3.5 三个数不打架：唯一号 ≥ 带章节数 ≤ 标题行数（%d ≥ %d ≤ %d）'
       % (s_uniq, s_sec, s_len))

# ══════════════════════════════════════════════════════════════ §4 次第
sect('§4 次第（第 N 次）：两份文档必须同时改，且数要相同')

arch_src = read(ARCH)
agents_src = read(AGENTS)

m_arch = re.search(r'最新一次是 (V\d+\.\d+)（自 V11\.19 起第([零一二三四五六七八九十百]+)次）', arch_src)
# AGENTS 里五十多条都写成「第N次，两者同步到 Vx」；两套号分开那一版写的是
# 「第N次（`APP_VERSION` = Vx、`API_VERSION` 仍停在 Vy…）」，所以锚点放宽成
# 「第N次 + 后面紧邻的第一个版本号」，再按**次第最大**取最新那条。
agents_iter = latest_iter(agents_src, r'第([零一二三四五六七八九十百]+)次[^。\n]{0,24}?(V\d+\.\d+)')

ok(bool(m_arch), '§4.1 架构文档里有「最新一次是 Vx（自 V11.19 起第N次）」')
if m_arch:
    ok(m_arch.group(1) == APP,
       '§4.2 架构文档的次第版本 = %s（当前 %s）' % (APP, m_arch.group(1)))
ok(bool(agents_iter), '§4.3 AGENTS 里有「第N次 … Vx」的次第记录（按次第最大取最新一条）')
if agents_iter:
    ok(agents_iter[1] == APP,
       '§4.4 AGENTS 最新一条次第指向 %s（当前 %s，第 %d 次）'
       % (APP, agents_iter[1], agents_iter[0]))
if m_arch and agents_iter:
    a_n = cn2int(m_arch.group(2))
    ok(a_n is not None and a_n == agents_iter[0],
       '§4.5 两处「第 N 次」是同一个数：架构 %s(%s) / AGENTS 第 %d 次'
       % (m_arch.group(2), a_n, agents_iter[0]))

# ══════════════════════════════════════════════════════════════ §5 两套号分开要留痕
sect('§5 两套号分开本身合法，偷偷分开不合法')

if API == APP:
    ok(True, '§5.1 这一版两套号相同（%s），不需要分开声明' % APP)
else:
    # 文档是追加式历史，老的分开记录也在文件里。**不能简单取最后一处** ——
    # 次第段是新→旧倒序写的，取最后一处等于取「最老的那条分开记录」。
    # V11.91 之前这个 bug 一直没暴露，纯粹因为最近两条分开记录的值恰好相同
    # （V11.88 与 V11.89 都写 V11.87）—— 一旦新那条的 API 号跟老那条不同（V11.90 vs
    # V11.87），取末尾就会读到老记录、把正确的文档判红。改成：先定位「最新一次是 Vx」，
    # 再取**它之后的第一处**声明（那就是本条次第自己写的）。
    m_latest = re.search(r'最新一次是 (V\d+\.\d+)', arch_src)
    base = m_latest.end() if m_latest else 0
    m_split = re.search(r'`API_VERSION`\s*仍停在\s*\*{0,2}(V\d+\.\d+)', arch_src[base:])
    ok(bool(m_split),
       '§5.1 两套号分开了（APP %s / API %s），架构文档必须写「`API_VERSION` 仍停在 Vx」'
       % (APP, API))
    if m_split:
        ok(m_split.group(1) == API,
           '§5.2 最新那条声明里的后端号 = 实际 %s（文档写的是 %s）' % (API, m_split.group(1)))
        pos = base + m_split.start()
        line_no = arch_src[:pos].count('\n') + 1
        window = '\n'.join(arch_src.split('\n')[max(0, line_no - 6):line_no + 2])
        ok(('`APP_VERSION` = %s' % APP) in window,
           '§5.3 同一段里点出了整体号 %s（分开必须成对出现，不许只写一个）' % APP)

# ══════════════════════════════════════════════════════════════ §6 规模数字
sect('§6 规模数字：不许手抄第二份，直接跟 measure_code_size.py 对账')

num_agents = re.search(r'约 [\d.]+ 万行（([\d,]+)）', agents_src)
# tools 行数会随工具增减变化（V11.121 后 tools 656 → 2,790），不许把它钉死，
# 只钉「tools N = **总数**」这个形状。
num_arch = re.search(r'tools [\d,]+ = \*\*([\d,]+)\*\*', arch_src)
ok(bool(num_agents) and bool(num_arch),
   '§6.1 两处都找得到规模数字（AGENTS %s / 架构 %s）'
   % (num_agents.group(1) if num_agents else '无', num_arch.group(1) if num_arch else '无'))
if num_agents and num_arch:
    ok(num_agents.group(1) == num_arch.group(1),
       '§6.2 两处数字相同：%s' % num_agents.group(1))

stamp_agents = re.search(r'（(\d{4}-\d{2}-\d{2}) (V\d+\.\d+) 实测', agents_src)
stamp_arch = re.search(r'（(\d{4}-\d{2}-\d{2}) (V\d+\.\d+) 实测', arch_src)
ok(bool(stamp_agents), '§6.3 AGENTS 规模行带「日期 + 版本 实测」戳')
if stamp_agents:
    ok(stamp_agents.group(2) == APP,
       '§6.4 AGENTS 规模行的实测版本戳 = %s（当前 %s）' % (APP, stamp_agents.group(2)))
ok(bool(stamp_arch), '§6.5 架构文档规模行带「日期 + 版本 实测」戳')
if stamp_arch:
    ok(stamp_arch.group(2) == APP,
       '§6.6 架构文档规模行的实测版本戳 = %s（当前 %s）' % (APP, stamp_arch.group(2)))

try:
    proc = subprocess.run([sys.executable, MEASURE], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    out = proc.stdout.decode('utf-8', errors='replace')
    m_total = re.search(r'合计\s+([\d,]+) 行', out)
    real_total = m_total.group(1) if m_total else None
except Exception as exc:                                       # 量测脚本自己挂了也要说出来
    real_total = None
    out = '运行失败：%s' % exc
ok(bool(real_total), '§6.7 measure_code_size.py 能跑出「合计 N 行」（%s）' % (real_total or '无'))
if real_total:
    ok(num_agents and num_agents.group(1) == real_total,
       '§6.8 AGENTS 的规模数字 = 实测 %s（写的是 %s）'
       % (real_total, num_agents.group(1) if num_agents else '无'))
    ok(num_arch and num_arch.group(1) == real_total,
       '§6.9 架构文档的规模数字 = 实测 %s（写的是 %s）'
       % (real_total, num_arch.group(1) if num_arch else '无'))

# ══════════════════════════════════════════════════════════════ §7 内建自测
sect('§7 内建自测：把判据喂进做坏的输入，必须判红（否则守卫是恒真的）')

# 7.1 版本号解析
ok(ver_tuple('V11.88') == (11, 88) and ver_tuple('11.88') is None and ver_tuple('V11.88.0') is None,
   '§7.1 ver_tuple 只认两段式带 V：V11.88 ✓ / 11.88 ✗ / V11.88.0 ✗')

# 7.2 中文数字
ok((cn2int('五十'), cn2int('十'), cn2int('九'), cn2int('一百零五'), cn2int('二十三')) == (50, 10, 9, 105, 23),
   '§7.2 cn2int：五十=50 / 十=10 / 九=9 / 一百零五=105 / 二十三=23')

# 7.3 声明判据：陈旧必须红
fake_stale = '> 当前版本：**V11.80**\n'
good, why, _h = judge_claim(fake_stale, r'^> 当前版本：\*\*(V\d+\.\d+)\*\*', 'V11.88')
ok(not good, '§7.3 陈旧声明（V11.80）被判红：%s' % why)

# 7.4 声明判据：一致必须绿
fake_ok = '> 当前版本：**V11.88**\n'
good, why, _h = judge_claim(fake_ok, r'^> 当前版本：\*\*(V\d+\.\d+)\*\*', 'V11.88')
ok(good, '§7.4 一致声明被判绿：%s' % why)

# 7.5 锚点失联（措辞被改）必须红，不许「没找到就算过」
good, why, _h = judge_claim('当前版本是 V11.88\n', r'^> 当前版本：\*\*(V\d+\.\d+)\*\*', 'V11.88')
ok(not good and '失联' in why, '§7.5 锚点没命中判红（不许静默放过）：%s' % why)

# 7.6 一旧一新两处声明必须红（半更新是最常见形态）
fake_half = '| 版本 | **V11.87**\n| 版本 | **V11.88**\n'
good, why, _h = judge_claim(fake_half, r'^\| 版本 \| \*\*(V\d+\.\d+)\*\*', 'V11.88')
ok(not good, '§7.6 半更新（一处旧一处新）判红：%s' % why)

# 7.7 统计三数现算：喂进的假文本要被数对
fake_vh = ('### 📦 V11.1 - a\n### 📦 V11.2 - b\n### 小标题\n'
           '见 V11.1 与 V10.5，还有 V11.1 重复\n')
ok(recompute_stats(fake_vh) == (3, 2, 2),
   '§7.7 recompute_stats 数得对（唯一号 3 / 带章节 2 / 标题行 2）：%s'
   % (recompute_stats(fake_vh),))

# 7.8 区间式标题不许被当成本版章节
ok(count_sections('### 早期（V10.1 - V10.9）\n### 📦 V11.88 - x\n', 'V11.88') == 1,
   '§7.8 count_sections 只数本版，区间式标题不算')

# 7.9 数字前缀不许误命中（V11.8 不是 V11.88）
ok(count_sections('### 📦 V11.8 - x\n', 'V11.88') == 0,
   '§7.9 count_sections 不许把 V11.8 当成 V11.88')

print('\n%s' % ('-' * 62))
print('版本同步守卫：PASS %d / FAIL %d' % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)
