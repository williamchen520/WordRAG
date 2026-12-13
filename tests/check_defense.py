"""check_defense.py —— 面向「小白用户」的防御层（V11.81 起）

这个守卫盯的不是功能，而是**出事后还能不能查**：

  §1 崩溃日志的接线（静态）：钩子装在哪、装几次、和 `import web_api` 的先后、
     `web_api` 的 500 钩子有没有偷偷改响应形状。
  §2 崩溃日志的行为（真跑）：同堆栈去重、超限轮转、`SystemExit` 放过、
     写盘失败不抛异常。
  §3 启动环境自检：Win10 判据、内存门禁**失败要放行**、阈值只有一处、
     前端不许自己算内存。
  §4 首次启动的免责声明：判据是「accepted **且** 版本相同」、写盘失败不抛、
     遮罩没有关闭按钮且 z-index 压过 AI 设置、条款正文含商店版必须写明的四件事。
  §5 帮助与常见问题：路径**只能**来自 `/api/sysinfo`（零写死）、开目录只送键、
     帮助页只读、三条必答 FAQ 在，且正文里的路径/原因是后端给的那一份。

为什么这几条必须**静态 + 行为**两道一起钉：
  - 只看代码看不出「`install()` 被放在了 `import web_api` 之后」——启动期异常
    恰恰是最常见的一类，而那一类**一条都不会进日志**（这个仓库第 N 次踩
    「配置写了但没生效」）。
  - 只跑行为看不出「钩子装了两层」——两层会弹两个窗，用户点掉一个还有一个，
    以为程序坏了。

⚠️ 行为测试**必须先把 `ETYMOLOGY_USER_DIR` 改道到临时目录，再 import**：
   否则会往真实的 `%LOCALAPPDATA%\\EtymologyRAG\\logs\\crash.log` 里写测试垃圾
   （本仓库的 V11.68 就是「测试的桩写进生产库」）。
   所以这一节用**子进程**跑，不污染本进程。

用法（仓库根目录）：退出码 0 = 通过；1 = 有问题。
    ./venv_rag/Scripts/python.exe tests/check_defense.py
    ./venv_rag/Scripts/python.exe tests/check_defense.py --only 1
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, 'web_service')
CRASHLOG = os.path.join(SERVICE, 'crashlog.py')
LAUNCHER = os.path.join(SERVICE, 'launcher.py')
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

SYSENV = os.path.join(SERVICE, 'sysenv.py')
CONSENT = os.path.join(SERVICE, 'consent.py')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
AI_SETTINGS_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'ai-settings-module.js')
CONSENT_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'consent-module.js')
HELP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'help-module.js')
APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
CSS = os.path.join(ROOT, 'frontend', 'vue_latest', 'css', 'style.css')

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


def read(path):
    # newline='' 保真：这些文件是 CRLF，别让文本模式把 \r 抹掉影响行号计算
    with open(path, 'r', encoding='utf-8', newline='') as fh:
        return fh.read()


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def _uses_name(src, name):
    """AST 判「代码里真的读了某个名字」——注释/文档串里的同名字不算。"""
    import ast
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return True                      # 解析不了就当作"有问题"，别给假绿
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == name:
            return True
        if isinstance(node, ast.Attribute) and node.attr == name:
            return True
    return False


def _line_of(src, pattern):
    """返回**代码行**（整行匹配）的行号，找不到回 -1。

    ⚠️ 不能用 `src.find('import web_api')`：本文件的**文档注释里**就写着
       「`import web_api; web_api.main()`」，`find()` 会命中那句话，
       于是「先后顺序」这条断言变成拿两个注释位置在比 —— 永远绿（已踩）。
       整行匹配 (`^\\s*import web_api\\s*$`) 只认真正的代码行。
    """
    import re
    for i, line in enumerate(src.splitlines(), 1):
        if re.match(pattern, line):
            return i
    return -1


# ============================================================================
# §1 崩溃日志的接线（静态）
# ============================================================================

def s1_crashlog_wiring(sections):
    say('=== §1 崩溃日志接线（静态） ===')
    if not ok(os.path.isfile(CRASHLOG), '§1.1 crashlog.py 存在（%s）' % rel(CRASHLOG)):
        return
    src = read(CRASHLOG)

    ok('sys.excepthook = ' in src,
       '§1.2 接管了 sys.excepthook（主线程未捕获异常）')
    ok('threading.excepthook = ' in src,
       '§1.3 接管了 threading.excepthook（子线程异常；3.8+ 才有，代码里要 hasattr 把关）')
    ok('hasattr(threading, \'excepthook\')' in src or 'hasattr(threading, "excepthook")' in src,
       '§1.4 threading.excepthook 的赋值有 hasattr 守卫（低版本 Python 不许直接 AttributeError）')
    ok('SystemExit' in src and 'KeyboardInterrupt' in src,
       '§1.5 SystemExit / KeyboardInterrupt 被放过（--selftest 的返回码不能被当崩溃记）')
    ok('DEDUP_WINDOW' in src and '_seen_recently' in src,
       '§1.6 有同堆栈去重（启动即崩的循环会几秒写满磁盘）')
    ok('MAX_BYTES' in src and '_rotate' in src,
       '§1.7 有大小上限与轮转（不会无限长）')

    # 零 __file__：路径只许来自 paths（check_paths.py §1 的铁律）
    # ⚠️ 必须用 **AST** 判，不能用 `'__file__' not in src`：本文件的文档里就写着
    #    「零 `__file__`」这四个字，字符串匹配会把**解释这个规则的注释**当成违规。
    #    这个仓库已经被「守卫读到自己注释」咬过四次，这里是第五次的前置防线。
    ok(not _uses_name(src, '__file__'),
       '§1.8 零 __file__（路径全部走 paths，check_paths §1 的同一根线）')
    ok('paths.log_dir(' in src,
       '§1.9 落盘目录来自 paths.log_dir()（不是自己拼 %APPDATA%）')

    # launcher：install 必须早于 import web_api
    # ⚠️ 一律用**整行匹配**取行号，理由见 _line_of() 的注释（文档里也有这两个词）
    ls = read(LAUNCHER)
    i_install = _line_of(ls, r'\s*crashlog\.install\(')
    i_api = _line_of(ls, r'\s*import web_api\s*$')
    ok(i_install > 0, '§1.10 launcher 里调用了 crashlog.install()（第 %d 行）' % i_install)
    ok(i_install > 0 and i_api > 0 and i_install < i_api,
       '§1.11 install() 在 import web_api 之前（启动期异常才留得下；第 %d 行 < 第 %d 行）'
       % (i_install, i_api))
    ok('notify=_alert' in ls,
       '§1.12 install() 的弹窗回调接的是 launcher._alert（windowed 下唯一能看见的输出）')

    # 崩溃路径不许出现「两次弹窗」：__main__ 的兜底要先问 is_installed()
    ok('crashlog.is_installed()' in ls,
       '§1.13 __main__ 的兜底先问 is_installed()，避免和 excepthook 各弹一次窗')

    # web_api：500 钩子只记录、不改响应
    ws = read(WEB_API)
    ok('@app.errorhandler(500)' in ws,
       '§1.14 web_api 注册了 500 钩子（Flask 请求内的异常不会走 sys.excepthook）')
    ok("where='http-500'" in ws,
       '§1.15 500 记录带了来源标记 http-500')
    # ⚠️ 必须匹配 `return err.get_response()` 这条**语句**：文档里也写着
    #    「`err.get_response()` 返回的仍是 Flask 原本那份」，纯 `in` 检查永远绿。
    import re as _re
    ok(bool(_re.search(r'return\s+err\.get_response\(\)', ws)),
       '§1.16 500 钩子 return 的就是 err.get_response()（保留 Flask 原响应，不改形状）')

    # 诊断开关：没有它，这条链路只能靠「真的崩一次」来验
    ok('--crash-test' in ls,
       '§1.17 launcher 有 --crash-test 诊断开关（可复现地验整条链路）')


# ============================================================================
# §2 崩溃日志的行为（子进程真跑，用户目录先改道）
# ============================================================================

CHILD = r'''
import os, sys, io
sys.path.insert(0, r"%(service)s")
import crashlog

out = {}

def boom():
    raise ValueError("boom-dedup-marker")

# ① 同堆栈连续两次 -> 只有第一次真写
try:
    boom()
except Exception:
    t, v, tb = sys.exc_info()
    p1 = crashlog.record(t, v, tb, where="test")
    p2 = crashlog.record(t, v, tb, where="test")
out["first"] = bool(p1)
out["second_deduped"] = (p2 is None)

# ② SystemExit 不许记
try:
    raise SystemExit(3)
except SystemExit:
    t, v, tb = sys.exc_info()
    out["systemexit_skipped"] = (crashlog.record(t, v, tb, where="test") is None)

path = crashlog.log_path()
text = io.open(path, encoding="utf-8", errors="replace").read()
# 数「记录条数」而不是数异常字符串：异常类型+消息在**同一条记录里会出现两次**
# （抬头那行「异常 ValueError: ...」+ 堆栈末行），拿它当计数会永远得到 2，
# 这条断言就会变成「恒假」——恒假的断言和没写一样，只会教人忽略它。
out["record_count"] = text.count("来源      test")
out["marker_count"] = text.count("ValueError: boom-dedup-marker")
out["has_paths_block"] = ("log_dir = " in text)
out["has_os_line"] = ("系统      " in text)

# ③ 轮转：把日志撑到 1 MB 以上，再记一次
with io.open(path, "w", encoding="utf-8") as fh:
    fh.write("x" * (crashlog.MAX_BYTES + 4096))
try:
    boom()
except Exception:
    t, v, tb = sys.exc_info()
    crashlog.record(t, v, tb, where="rotate")
out["rotated"] = os.path.isfile(path + ".1")
out["new_size"] = os.path.getsize(path)

for k in sorted(out):
    print("RESULT %%s = %%s" %% (k, out[k]))
print("LOG_PATH = " + path)
'''


def s2_crashlog_behavior(sections):
    say('=== §2 崩溃日志行为（子进程，用户目录已改道） ===')
    tmp = tempfile.mkdtemp(prefix='etym_crashlog_')
    try:
        code = CHILD % {'service': SERVICE}
        env = dict(os.environ)
        env['ETYMOLOGY_USER_DIR'] = tmp            # ← 必须先改道，再起子进程
        env['PYTHONIOENCODING'] = 'utf-8'
        proc = subprocess.run([sys.executable, '-c', code], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120)
        out = proc.stdout.decode('utf-8', 'replace')
        err = proc.stderr.decode('utf-8', 'replace')
        if not ok(proc.returncode == 0,
                  '§2.0 子进程正常结束（rc=%d）%s'
                  % (proc.returncode, '' if proc.returncode == 0 else ' | ' + err[-300:])):
            return
        res = {}
        for line in out.splitlines():
            if line.startswith('RESULT '):
                k, _, v = line[len('RESULT '):].partition(' = ')
                res[k.strip()] = v.strip()

        ok(res.get('first') == 'True', '§2.1 第一次记录成功写盘')
        ok(res.get('second_deduped') == 'True',
           '§2.2 同堆栈 60 秒内第二次被去重（返回 None）')
        ok(res.get('marker_count') == '2',
           '§2.3 那条异常在日志里出现 2 次（抬头 + 堆栈末行），说明**只写了 1 条记录**')
        ok(res.get('record_count') == '1',
           '§2.3b 去重后只剩 1 条记录（按 `来源` 行数数，本次 %s）' % res.get('record_count'))
        ok(res.get('systemexit_skipped') == 'True',
           '§2.4 SystemExit 不记（否则 --selftest 的退出码会被写成崩溃）')
        ok(res.get('has_paths_block') == 'True',
           '§2.5 日志里带四根路径（log_dir / data_root …，售后第一条要看的就是它）')
        ok(res.get('has_os_line') == 'True',
           '§2.6 日志里带系统版本行')
        ok(res.get('rotated') == 'True',
           '§2.7 超限后轮转出 crash.log.1')
        try:
            new_size = int(res.get('new_size') or -1)
        except ValueError:
            new_size = -1
        ok(0 < new_size < 1024 * 1024,
           '§2.8 轮转后新文件从零开始（%s 字节，< 1 MiB）' % res.get('new_size'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ============================================================================
# §3 启动环境自检（Windows 版本 / 内存门禁）
# ============================================================================

def s3_sysenv(sections):
    say('=== §3 启动环境自检（静态 + node 行为） ===')
    if not ok(os.path.isfile(SYSENV), '§3.1 sysenv.py 存在（%s）' % rel(SYSENV)):
        return
    se = read(SYSENV)
    ok(bool(re.search(r'^MIN_LOCAL_AI_GB\s*=\s*16\s*$', se, re.M)),
       '§3.2 阈值只有一个出处（sysenv.MIN_LOCAL_AI_GB = 16）')
    ok('WIN10_RTM_BUILD' in se and '10240' in se,
       '§3.3 Win10 判据用 build 号（10240），不是"版本号看起来像"')
    ok(bool(re.search(r'if\s+major\s+is\s+None:\s*\n\s*return\s+True', se)),
       '§3.4 版本检测失败时**放行**（检测不出来 ≠ 不满足）')
    ok(bool(re.search(r'if\s+gb\s+is\s+None:\s*\n\s*return\s+True', se)),
       '§3.5 内存检测失败时**放行**')
    ok('GlobalMemoryStatusEx' in se and 'psutil' not in se,
       '§3.6 内存走 ctypes 的 GlobalMemoryStatusEx（不引 psutil，少一个打包依赖）')
    ok('ETYMOLOGY_FAKE_MEM_GB' in se and 'ETYMOLOGY_FAKE_WIN_BUILD' in se,
       '§3.7 两个注入点存在（否则低配分支永远测不到：本机 63.9 GB / build 19045）')

    ls = read(LAUNCHER)
    i_gate = _line_of(ls, r'\s*if not opts\[.selftest.\] and not sysenv\.windows_ok\(\):')
    i_data = _line_of(ls, r'\s*data_dir = apply_data_dir\(')
    ok(i_gate > 0, '§3.8 launcher 有系统版本闸门（第 %d 行）' % i_gate)
    ok(i_gate > 0 and i_data > i_gate,
       '§3.9 闸门在装载数据目录之前（第 %d 行 < 第 %d 行）' % (i_gate, i_data))
    ok(bool(re.search(r'return\s+5', ls)),
       '§3.10 拒绝运行时返回专用退出码 5（不是含糊的 -1）')
    ok("sysenv.windows_text()" in ls and "sysenv.total_memory_gb()" in ls,
       '§3.11 --selftest 会把系统版本与内存打出来（售后第一步）')

    ws = backend_src()
    ok("'/api/sysinfo'" in ws, '§3.12 后端有 /api/sysinfo（前端不许自己判断内存）')
    ok("'/api/app/open-folder'" in ws, '§3.13 后端有 /api/app/open-folder（帮助页用）')
    ok("'log': paths.log_dir(" in ws and "'user': paths.user_dir(" in ws,
       '§3.14 打开目录只认白名单键（不接受前端传任意路径）')
    ok("if which not in targets:" in ws,
       '§3.15 非白名单键直接 400 —— 本地服务也不能变成"打开任意目录"的入口')

    idx = read(INDEX)
    ok(':disabled="!localAiAllowed"' in idx,
       '§3.16 前端把「本地模型」绑到 localAiAllowed（不是自己算内存）')
    ok('aiPresetsAvailable' in idx,
       '§3.17 预设下拉用的是过滤后的列表（禁用了就不显示本地那条）')
    mod = read(AI_SETTINGS_JS)
    ok('var localAiAllowed = Vue.computed(' in mod,
       '§3.18 门禁 computed 在 ai-settings-module.js 里')
    ok('|| 16' not in mod and '||16' not in mod,
       '§3.19 前端**没有再写一份 16**（阈值只从后端来）')

    # 行为：直接跑 node 脚本（弹窗默认关着，浏览器截图验不了这一段）
    node = os.environ.get('NODE_BIN') or shutil.which('node')
    if not ok(bool(node), '§3.20 找得到 node（用来跑测试件）'):
        return
    gate = os.path.join(ROOT, 'tests', 'check_ai_gate.js')
    if not ok(os.path.isfile(gate), '§3.21 check_ai_gate.js 存在'):
        return
    proc = subprocess.run([node, gate], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=120)
    out = (proc.stdout or b'').decode('utf-8', 'replace')
    ok(proc.returncode == 0, '§3.22 门禁行为测试全过（rc=%d）' % proc.returncode)
    for line in out.splitlines():
        if 'FAIL' in line:
            say('        ' + line.strip()[:110])


# ============================================================================
# §4 首次启动的免责声明（consent.json + 全屏遮罩）
# ============================================================================
# 这一节最容易写成"看着有就行"：模板里有个遮罩、后端有个路由，就绿了。
# 但真正会出事的是三处**语义**：
#   ① 判据必须是「accepted 且版本相同」——只记 true 等于替老用户同意新条款；
#   ② 写盘失败必须是 200 + persisted:false，而不是 500 —— 前端要能据此
#      放出「仍然进入（本次不记录）」，不然用户被一个关不掉的弹窗锁死；
#   ③ 遮罩的 z-index 必须压过 AI 设置弹窗，否则首次启动时用户能绕过条款去点别处。

CHILD_CONSENT = r'''
import io, json, os, sys
sys.path.insert(0, r"%(service)s")
import paths, consent

out = {}
out["doc_version"] = consent.DOC_VERSION
out["needs_before"] = consent.needs_consent()

rec, persisted, err = consent.accept()
out["persisted"] = persisted
out["err"] = err
out["record_version"] = rec.get("version")
out["needs_after"] = consent.needs_consent()
out["file_exists"] = os.path.isfile(consent.consent_path())
# ⚠️ 不要把整份 json 打进 RESULT 行：RESULT 是「一行一个值」，
#    多行值会被解析器截断成第一行，断言就变成永远假（本次已踩）。
if out["file_exists"]:
    txt = io.open(consent.consent_path(), encoding="utf-8").read().lower()
else:
    txt = ""
out["txt_has_accepted"] = ('"accepted": true' in txt)

# ① 坏文件（半截 / 手改成乱码）→ 当作没同意过，且不许抛
with io.open(consent.consent_path(), "w", encoding="utf-8") as fh:
    fh.write("{ this is not json")
out["needs_corrupt"] = consent.needs_consent()

# ② 旧版本的同意 → 必须重弹（这正是"按版本号记"的意义）
with io.open(consent.consent_path(), "w", encoding="utf-8") as fh:
    json.dump({"accepted": True, "version": "0.9", "accepted_at": "x"}, fh)
out["needs_old_version"] = consent.needs_consent()

# ③ accepted 是个"看起来像真"的字符串 → 也不能算同意
with io.open(consent.consent_path(), "w", encoding="utf-8") as fh:
    json.dump({"accepted": "yes", "version": consent.DOC_VERSION}, fh)
out["needs_truthy_string"] = consent.needs_consent()

# ④ 写盘失败：不许抛异常，且不许留下 .tmp 半截文件
real_replace = os.replace

def boom(src, dst):
    raise OSError("disk full (simulated)")

os.replace = boom
try:
    rec2, p2, e2 = consent.accept()
finally:
    os.replace = real_replace
out["fail_persisted"] = p2
out["fail_err"] = e2
out["tmp_left"] = os.path.isfile(consent.consent_path() + ".tmp")

for k in sorted(out):
    print("RESULT %%s = %%s" %% (k, out[k]))
print("CONSENT_PATH = " + consent.consent_path())
'''


def _js_code(src):
    """去掉 JS 注释，只留代码（**本仓库第 7 次**栽在「守卫读到自己注释」）。

    §4.7 / §4.8 的判据是「前端不碰 consent.json」「前端不写第二份版本号」，
    而模块的文件头注释里**正面解释了这两件事**（"记录由后端落盘 <用户目录>/consent.json"、
    "版本号在后端 DOC_VERSION"）—— 不剥注释，守卫就会把解释当成违规。

    只剥 `/* … */` 和**整行** `// …`：不碰行尾的 `//` —— 正文里有
    `https://gitee.com/...`，一刀切会把字符串里的 URL 也削掉。
    """
    out = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    return re.sub(r'(?m)^[ \t]*//.*$', '', out)


def _zindex(css, selector):
    m = re.search(re.escape(selector) + r'\s*\{[^}]*?z-index:\s*(\d+)', css, re.S)
    return int(m.group(1)) if m else -1


def s4_consent(sections):
    say('=== §4 首次启动免责声明（静态 + 后端行为 + 前端状态机） ===')
    if not ok(os.path.isfile(CONSENT), '§4.1 consent.py 存在（%s）' % rel(CONSENT)):
        return
    cs = read(CONSENT)

    m = re.search(r"^DOC_VERSION\s*=\s*'(\d+\.\d+)'", cs, re.M)
    ok(bool(m), '§4.2 DOC_VERSION 是模块级常量（%s）'
       % (m.group(1) if m else '没找到'))
    ok('accepted_version == DOC_VERSION' in cs,
       '§4.3 判据是「accepted 且版本相同」—— 只记 true 就等于替老用户同意新条款')
    ok('os.replace(' in cs,
       '§4.4 用 os.replace 原子替换（断电时不会留下半截 JSON）')
    ok('except OSError as exc:' in cs and 'return record, False' in cs,
       '§4.5 写盘失败返回 persisted=False，**不抛异常**（抛了就是 500 + 关不掉的弹窗）')
    ok("except (ValueError, OSError):" in cs,
       '§4.6 load() 对坏 JSON 容错（半截文件 / 权限不足都当「没同意过」）')

    js = read(CONSENT_JS) if os.path.isfile(CONSENT_JS) else ''
    js_code = _js_code(js)
    ok('consent.json' not in js_code,
       '§4.7 前端**不碰文件**（路径由后端给；打包后前端猜出来的路径一定是错的）')
    ok('DOC_VERSION' not in js_code,
       '§4.8 前端不写第二份版本号（否则会出现「界面 1.0、文件 1.1」）')

    ws = backend_src()
    ok("'/api/app/firstrun'" in ws, '§4.9 后端有 GET /api/app/firstrun')
    ok("'/api/app/consent'" in ws, '§4.10 后端有 POST /api/app/consent')
    ok("if body.get('accepted') is not True:" in ws,
       '§4.11 只认 `accepted is True`（"true"/1/真值串一律 400）')
    ok("body.get('version')" not in ws,
       '§4.12 版本号**不采信客户端**（旧页面不能把旧条款记成新版的同意）')
    ok('if not persisted:' in ws and "'persisted': persisted" in ws,
       '§4.13 写盘失败仍是 200 + persisted 字段（前端据此放行，而不是被 500 卡死）')

    idx = read(INDEX)
    ok('class="consent-mask" v-if="consent.needs"' in idx,
       '§4.14 遮罩由 consent.needs 控制（v-if，不是 v-show —— 关掉就不该留在 DOM 里）')
    i = idx.find('class="consent-mask"')
    block = idx[i:i + 6000] if i >= 0 else ''
    ok('consent-head-title' in block,
       '§4.15 取到的是遮罩那一段（防「切片切错位置 → 下面几条恒真」）')
    ok('✕' not in block and 'closeConsent' not in block,
       '§4.16 遮罩里**没有关闭按钮**（加个 ✕ 等于把免责声明做成随手能点掉的横幅）')
    ok(':disabled="!consentCanEnter"' in block,
       '§4.17 没勾选时「进入」是禁用态')
    ok('acceptConsent(true)' in block and 'consent.overridable' in block,
       '§4.18 写不进去时给一条**显式**的「仍然进入（本次不记录）」，且只在失败后出现')

    css = read(CSS)
    z_consent = _zindex(css, '.consent-mask')
    z_ai = _zindex(css, '.ai-settings-mask')
    ok(z_consent > 0 and z_ai > 0 and z_consent > z_ai,
       '§4.19 遮罩压过 AI 设置弹窗（z-index %d > %d）—— 否则首次启动能绕过条款' % (z_consent, z_ai))

    app = read(APP_JS)
    shell = read(os.path.join(os.path.dirname(APP_JS), 'use-shell-session.js'))
    j = shell.find('var consent = Vue.reactive({')
    head = shell[j:j + 400] if j >= 0 else ''
    ok('needs: false' in head,
       '§4.20 reactive 的 needs 初值 false（初值 true 会让无头回归平白多出遮罩）')
    ok('consent: consent,' in app, '§4.21 ctx 里有 consent（模板要看得见）')
    ok('window.createConsentModule(ctx)' in app and '...consentModule,' in app,
       '§4.22 模块创建并展开进 setup 的返回值')
    ok('ctx.loadConsent()' in app,
       '§4.23 onMounted 真的会问一次（写了模块却不调用 = 永远不弹）')

    # ---- 后端行为：子进程，用户目录先改道 ----
    tmp = tempfile.mkdtemp(prefix='etym_consent_')
    try:
        env = dict(os.environ)
        env['ETYMOLOGY_USER_DIR'] = tmp
        env['PYTHONIOENCODING'] = 'utf-8'
        proc = subprocess.run([sys.executable, '-c', CHILD_CONSENT % {'service': SERVICE}],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120)
        out = proc.stdout.decode('utf-8', 'replace')
        err = proc.stderr.decode('utf-8', 'replace')
        if not ok(proc.returncode == 0,
                  '§4.24 子进程正常结束（rc=%d）%s'
                  % (proc.returncode, '' if proc.returncode == 0 else ' | ' + err[-300:])):
            return
        res = {}
        for line in out.splitlines():
            if line.startswith('RESULT '):
                k, _, v = line[len('RESULT '):].partition(' = ')
                res[k.strip()] = v.strip()

        ok(res.get('needs_before') == 'True', '§4.25 第一次启动：needs_consent=True')
        ok(res.get('persisted') == 'True', '§4.26 accept() 写盘成功')
        ok(res.get('record_version') == res.get('doc_version'),
           '§4.27 文件里记的是**后端的**版本号（%s）' % res.get('record_version'))
        ok(res.get('needs_after') == 'False', '§4.28 记录之后 needs_consent=False')
        ok(res.get('txt_has_accepted') == 'True',
           '§4.29 consent.json 里真的写了 accepted: true')
        ok(res.get('needs_corrupt') == 'True',
           '§4.30 文件被改成乱码 → 仍要求同意（fail-closed）')
        ok(res.get('needs_old_version') == 'True',
           '§4.31 同意过 **旧版本** → 必须重弹（这条就是「按版本号记」的意义）')
        ok(res.get('needs_truthy_string') == 'True',
           '§4.32 accepted 是字符串 "yes" → 不算同意（布尔判断不做隐式转换）')
        ok(res.get('fail_persisted') == 'False',
           '§4.33 写盘失败时返回 persisted=False')
        ok(bool(res.get('fail_err')), '§4.34 失败原因不为空（%s）' % (res.get('fail_err') or '')[:60])
        ok(res.get('tmp_left') == 'False',
           '§4.35 失败后不留下 .tmp 半截文件（下次启动会被 load 当成坏文件）')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # ---- 前端状态机：vm 里跑（遮罩只在首启出现，截图验不算回归）----
    node = os.environ.get('NODE_BIN') or shutil.which('node')
    if not ok(bool(node), '§4.36 找得到 node（用来跑前端状态机）'):
        return
    gate = os.path.join(ROOT, 'tests', 'check_consent_gate.js')
    if not ok(os.path.isfile(gate), '§4.37 check_consent_gate.js 存在'):
        return
    proc = subprocess.run([node, gate], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=120)
    out = (proc.stdout or b'').decode('utf-8', 'replace')
    ok(proc.returncode == 0, '§4.38 前端状态机 30 项全过（rc=%d）' % proc.returncode)
    for line in out.splitlines():
        if 'FAIL' in line:
            say('        ' + line.strip()[:110])


# ============================================================================
# §5 帮助与常见问题（帮助页 = 用户唯一的自助出口）
# ============================================================================
# 这一节盯的是**别把帮助页写成一张骗人的海报**：
#   ① 路径必须从 `/api/sysinfo` 来（打包后用户目录可被改道，写死就是指错路）；
#   ② 「打开文件夹」只能送键（log/user/data），非法键**一个请求都不发**；
#   ③ 帮助页**只读**：不写配置、不记 localStorage、不自己算阈值；
#   ④ 三条必答的 FAQ（API Key / 闪退日志 / 本地模型）真的在，且正文里的
#      路径与原因**是后端给的那一份**（这条只有跑状态机能验）。

def s5_help(sections):
    say('=== §5 帮助与常见问题（静态 + 前端状态机） ===')
    if not ok(os.path.isfile(HELP_JS), '§5.1 help-module.js 存在（%s）' % rel(HELP_JS)):
        return
    raw = read(HELP_JS)
    js = _js_code(raw)          # ⚠️ 文件头注释里**正面写着** %LOCALAPPDATA% 与 16 GB，
                                #    不剥注释，下面 §5.3/§5.5 会拿自己的解释当违规（第 8 次）

    ok('window.createHelpModule = function(ctx)' in js,
       '§5.2 导出 window.createHelpModule(ctx)')
    ok('localStorage' not in js and 'sessionStorage' not in js and 'document.cookie' not in js,
       '§5.3 帮助页不往本地存储写任何东西（只读模块）')
    ok('%LOCALAPPDATA%' not in js and '%APPDATA%' not in js,
       '§5.4 **零写死路径** —— 路径只能来自 /api/sysinfo（打包后可改道）')
    ok('16 GB' not in js and '>= 16' not in js and '|| 16' not in js,
       '§5.5 前端不写第二份内存阈值（只用后端 mem.reason 的原话）')
    ok('fetch(' not in js and 'XMLHttpRequest' not in js,
       '§5.6 只走 api.js 的封装（帮助页不自己拼请求，出网面只有一处）')
    ok(bool(re.search(r"FOLDER_KEYS\s*=\s*\['log',\s*'user',\s*'data'\]", js)),
       '§5.7 目录白名单与后端同名：log / user / data')
    ok(bool(re.search(r"FOLDER_KEYS\.indexOf\(which\)\s*<\s*0\)\s*\{.*?return;", js, re.S)),
       '§5.8 非法键**先 return 再发请求**（纵深第一道）')
    ok('SysInfoAPI.openFolder(which)' in js,
       '§5.9 打开目录只送键（which），不送路径')
    ok('/api/app/open-folder' not in js,
       '§5.10 前端不自己拼 /api/app/open-folder（契约在 api.js 里只有一份）')

    idx = read(INDEX)
    ok('@click="openHelp()"' in idx, '§5.11 顶栏有帮助入口（按钮 openHelp()）')
    ok('class="help-mask" v-if="help.open"' in idx,
       '§5.12 弹窗由 help.open 控制（v-if，关掉就不留在 DOM 里）')
    i = idx.find('class="help-mask"')
    block = idx[i:i + 8000] if i >= 0 else ''
    ok('help-env-row' in block and 'help-faq-item' in block,
       '§5.13 取到的是帮助弹窗那一段（防切片切错 → 下面几条恒真）')
    ok('%LOCALAPPDATA%' not in block and '%APPDATA%' not in block,
       '§5.14 模板里也没有写死路径（正文里的路径全靠 {{token}} 填）')
    ok('openHelpFolder(row.which)' in block and 'openHelpFolder(act.which)' in block,
       '§5.15 环境表与 FAQ 的「打开」都是送键')
    ok('helpOpenAISettings()' in block and 'helpOpenAISettings' in js,
       '§5.16 「打开 AI 设置」是转手调用，不是在帮助页里改配置')

    j_ai = idx.find('src="js/ai-settings-module.js"')
    j_help = idx.find('src="js/help-module.js"')
    j_app = idx.find('src="js/app.js"')
    ok(j_ai > 0 and j_help > j_ai and j_app > j_help,
       '§5.17 脚本顺序 ai-settings → help → app.js（help 要转调 ctx.openAISettings）')

    css = read(CSS)
    z_help = _zindex(css, '.help-mask')
    z_ai = _zindex(css, '.ai-settings-mask')
    z_consent = _zindex(css, '.consent-mask')
    ok(z_help > z_ai, '§5.18 帮助压过 AI 设置（%d > %d）—— 从设置里点「看帮助」要能看见' % (z_help, z_ai))
    ok(z_help < z_consent, '§5.19 帮助低于免责声明（%d < %d）—— 没同意条款时不能被帮助盖住' % (z_help, z_consent))

    app = read(APP_JS)
    shell = read(os.path.join(os.path.dirname(APP_JS), 'use-shell-session.js'))
    j = shell.find('var help = Vue.reactive({')
    head = shell[j:j + 400] if j >= 0 else ''
    ok('sys: null' in head, '§5.20 sys 初值 null（空对象会把路径显示成空字符串，像"路径是空的"）')
    ok('help: help,' in app, '§5.21 ctx 里有 help（模板要看得见）')
    ok('window.createHelpModule(ctx)' in app and '...helpModule,' in app,
       '§5.22 模块创建并展开进 setup 的返回值')

    ws = backend_src()
    ok("'crash_log': crashlog.last_log_path()" in ws,
       '§5.23 /api/sysinfo 里给了 crash_log 的绝对路径（帮助页正文要用它）')
    ok("'log': paths.log_dir(create=True)" in ws,
       '§5.24 open-folder 的 log 键会把目录建出来（日志目录可能还不存在）')

    # ---- 前端状态机：路径「是不是后端给的那一份」只有跑起来才能验 ----
    node = os.environ.get('NODE_BIN') or shutil.which('node')
    if not ok(bool(node), '§5.25 找得到 node（用来跑帮助页状态机）'):
        return
    gate = os.path.join(ROOT, 'tests', 'check_help_gate.js')
    if not ok(os.path.isfile(gate), '§5.26 check_help_gate.js 存在'):
        return
    proc = subprocess.run([node, gate], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=120)
    out = (proc.stdout or b'').decode('utf-8', 'replace')
    ok(proc.returncode == 0, '§5.27 帮助页状态机 45 项全过（rc=%d）' % proc.returncode)
    for line in out.splitlines():
        if 'FAIL' in line:
            say('        ' + line.strip()[:110])


SECTIONS = [
    ('1', s1_crashlog_wiring),
    ('2', s2_crashlog_behavior),
    ('3', s3_sysenv),
    ('4', s4_consent),
    ('5', s5_help),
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
