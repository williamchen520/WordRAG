# -*- coding: utf-8 -*-
"""V11.76 守卫：主库只读 + 启动校验 + 参数收口。

## 这一版修的是什么（四个都是"静默"故障）

| # | 缺陷 | 静默的方式 |
|---|---|---|
| 1 | `--db` 只查"传没传"，连库一律 create 模式 | 路径写错 → 静默造 0 字节空库 → 服务照常启动 → 第一条查询才 500 |
| 2 | `--host` 默认 `0.0.0.0` | 装在家用机上 = 无鉴权的 4.2 GB 词库 API 挂到局域网 |
| 3 | `--api-key` 空转（自 V11.1 起 0 处使用） | 传了就报 `api_key_configured=true`，其实什么也没配 |
| 4 | 日志目录 `'logs'`（CWD 相对） | 从 `web_service/` 起服务，日志写进 `web_service/logs/`，"日志在哪"取决于站在哪 |

四个共同点：**都不报错**。所以守卫不能只断言"修好了"，必须能证明**改坏必红** ——
配套 `tests/_falsify_v1176.py` 逐个改回去，看本脚本的退出码是否翻转。

## 9 节

§1 `validate()` 五道闸门（存在 / 非空 / SQLite / 有 words 表 / 行数 > 0）
§2 真起进程：坏库必须 `exit(2)`，且**不许留下新文件**（证明 create 模式真的没了）
§3 只读连接：`connect_ro` 写入必抛错 + `get_db()` 不许再出现裸 `sqlite3.connect`
§4 `--host` 默认 `127.0.0.1`（且 `0.0.0.0` 只能出现在 help 文本里）
§5 日志目录是绝对路径，默认值不再是 `'logs'`
§6 `/api/ai/status` 不再报 `api_key_configured`，改报 `auth_required`
§7 `--api-key` 在运行期代码/当前文档里 0 命中（历史文档 `VERSION_HISTORY.md` 除外）
§8 五条失败原因必须互不相同（防"一个 `if False` 让五道闸门全红"）
§9 目录卫生：`data/` 下不许有 0 字节 `.db`

用法：./venv_rag/Scripts/python.exe tests/check_startup_guards.py
"""
import ast
import io
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import tokenize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                        # pragma: no cover
    pass

sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs     # noqa: E402  本机跑不了的统一声明（V11.132）
import db_guard   # noqa: E402
import web_api    # noqa: E402

PY = sys.executable
ENTRY = os.path.join(ROOT, 'web_service', 'web_api.py')
# P4：`main()`（--host 的默认值、setup_logging 的调用、以及「有没有裸 connect」）
# 整块搬进 server_main.py。ENTRY 仍是子进程入口（`python web_api.py` 照旧能跑），
# 但**源码文本**判据要覆盖两个文件 —— 只读 web_api.py 会让 §4.1 变成「找不到」，
# 而找不到很容易被顺手放宽成 `if re.search(...)`，那这条就废了。
MAIN_ENTRY = os.path.join(ROOT, 'web_service', 'server_main.py')

PASS = []
SKIP = []          # 判不了的项：本机缺前置依赖 —— 既不是通过，也不是失败
FAIL = []


def ok_if(ready, cond, msg):
    """前置依赖不满足时记 SKIP，不判红。

    §1.5 用的是同一个坏文件，可「被拒的理由」取决于本机有没有 sqlcipher3：
    装了 → 理由是「不是 SQLite」；没装 → 理由是「环境不支持加密库」。
    后者**不能算通过**（那条判据没被验证），也不能算失败（不是回归）。
    """
    if ready:
        ok(cond, msg)
    else:
        SKIP.append(msg)


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))


def sec(title):
    print('\n' + '-' * 74)
    print(title)
    print('-' * 74)


# ---------------------------------------------------------------------------
# 文本判据的**去噪**工具
#
# ⚠️ 这一版踩到的第一个坑：第一版 §3.3/§3.4/§5.4 直接在源码文本里找子串，
#    结果被**自己的注释和 docstring** 打红 —— `get_db` 的文档里写了
#    "不再由 `sqlite3.connect` 的 create 模式静默造空库"，于是它"含有
#    sqlite3.connect"，守卫判 FAIL。测试代码的本意是"没有这种**调用**"，
#    不是"没有这串字"。**注释不是代码**，判据必须去噪。
# ---------------------------------------------------------------------------
def strip_py(src):
    """把注释、字符串字面量（含 docstring）抹成空格，只留**代码形状**。

    用 `tokenize` 而不是正则：三引号跨行、字符串里的 `#`、f-string，
    正则全都会判错（本项目在 V11.x 已经因此误报过一次）。
    """
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (tokenize.TokenError, IndentationError):
        return src
    buf = [list(line) for line in src.splitlines(keepends=True)]
    for tok in toks:
        if tok.type not in (tokenize.STRING, tokenize.COMMENT):
            continue
        (sr, sc), (er, ec) = tok.start, tok.end
        for ln in range(sr, er + 1):
            if ln - 1 >= len(buf):
                break
            row = buf[ln - 1]
            start = sc if ln == sr else 0
            end = ec if ln == er else len(row)
            for i in range(start, min(end, len(row))):
                if row[i] not in '\r\n':
                    row[i] = ' '
    return ''.join(''.join(line) for line in buf)


def bare_connects(src):
    """→ [(lineno, 参数字符串)]，列出所有 `sqlite3.connect(...)` **调用**。"""
    out = []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == 'connect'
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == 'sqlite3'):
            continue
        arg = node.args[0] if node.args else None
        text = ast.get_source_segment(src, arg) if arg is not None else '<无参>'
        out.append((node.lineno, text or '?'))
    return out


def logging_calls_with_literal(src, literal='logs'):
    """→ 行号列表：`setup_logging(log_dir='logs')` 这种**显式传字面量**的调用。"""
    bad = []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return bad
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == 'setup_logging'):
            continue
        for kw in node.keywords:
            if kw.arg == 'log_dir' and isinstance(kw.value, ast.Constant) \
                    and kw.value.value == literal:
                bad.append(node.lineno)
    return bad


# ---------------------------------------------------------------------------
# 夹具：五种库
# ---------------------------------------------------------------------------
def build_fixtures(tmp):
    """→ dict[name] = path。每个夹具只坏一件事。"""
    f = {}

    good = os.path.join(tmp, 'good.db')
    c = sqlite3.connect(good)
    c.execute('CREATE TABLE words (word TEXT)')
    c.execute("INSERT INTO words VALUES ('take')")
    c.commit()
    c.close()
    f['good'] = good

    nowords = os.path.join(tmp, 'nowords.db')
    c = sqlite3.connect(nowords)
    c.execute('CREATE TABLE other (x INTEGER)')
    c.commit()
    c.close()
    f['nowords'] = nowords

    emptyw = os.path.join(tmp, 'emptywords.db')
    c = sqlite3.connect(emptyw)
    c.execute('CREATE TABLE words (word TEXT)')
    c.commit()
    c.close()
    f['emptywords'] = emptyw

    junk = os.path.join(tmp, 'junk.db')
    with open(junk, 'wb') as fp:
        fp.write(b'\x00\x01not a database' * 256)
    f['junk'] = junk

    zero = os.path.join(tmp, 'zero.db')
    open(zero, 'wb').close()
    f['zero'] = zero

    f['missing'] = os.path.join(tmp, 'nope', 'never.db')
    return f


def run_entry(db_path, port=5095, extra=None):
    """真起一次入口脚本。返回 (returncode, stdout+stderr)。"""
    cmd = [PY, ENTRY, '--db', db_path, '--port', str(port)]
    if extra:
        cmd += extra
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True,
                           encoding='utf-8', errors='replace', timeout=30)
    except subprocess.TimeoutExpired:
        # 没退出 = 校验没拦住 = 它真的把服务跑起来了（正是要防的"假服务"）
        return None, 'TIMEOUT: 进程没有退出（说明校验没生效）'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    tmp = tempfile.mkdtemp(prefix='guard_v1176_')
    fx = build_fixtures(tmp)

    # ---------------------------------------------------------------- §1
    sec('§1  validate() 五道闸门')
    ok(db_guard.REQUIRED_TABLE == 'words', "§1.1 必需表是 'words'")

    r, d = db_guard.validate(fx['good'])
    ok(r is True and '1 行' in d, '§1.2 正常库通过且回报行数：%s' % d)

    r, d = db_guard.validate(fx['missing'])
    ok(r is False and '不存在' in d, '§1.3 不存在的路径被拒：%s' % d)

    r, d = db_guard.validate(fx['zero'])
    ok(r is False and '0 字节' in d, '§1.4 0 字节空壳被拒：%s' % d)

    r, d = db_guard.validate(fx['junk'])
    ok_if(_needs.module('sqlcipher3') is None,
          r is False and ('SQLite' in d or 'sqlite' in d),
          '§1.5 非 SQLite 文件被拒：%s' % d)

    r, d = db_guard.validate(fx['nowords'])
    ok(r is False and 'words' in d, '§1.6 缺 words 表被拒：%s' % d)

    r, d = db_guard.validate(fx['emptywords'])
    ok(r is False and '空' in d, '§1.7 words 空表被拒：%s' % d)

    # ---------------------------------------------------------------- §2
    sec('§2  真起进程：坏库 exit(2)，且不许造出文件')
    rc, out = run_entry(fx['missing'])
    ok(rc == 2, '§2.1 不存在的路径 → exit 2（实际 %r）' % rc)
    first = (out.splitlines() or [''])[0][:80]
    ok('拒绝启动' in out, '§2.2 报错里有"拒绝启动"：%s' % first)
    ok(not os.path.exists(fx['missing']),
       '§2.3 没有把不存在的路径"创建"出来（create 模式已关）')

    rc, out = run_entry(fx['zero'])
    ok(rc == 2, '§2.4 0 字节库 → exit 2（实际 %r）' % rc)
    ok(os.path.getsize(fx['zero']) == 0, '§2.5 空壳没被写大（validate 没碰它）')

    rc, out = run_entry(fx['junk'])
    ok(rc == 2, '§2.6 非 SQLite → exit 2（实际 %r）' % rc)

    # ---------------------------------------------------------------- §3
    sec('§3  只读连接')
    conn = db_guard.connect_ro(fx['good'])
    err = ''
    try:
        conn.execute("INSERT INTO words VALUES ('x')")
        wrote = True
    except sqlite3.OperationalError as e:
        wrote = False
        err = str(e)
    finally:
        conn.close()
    ok(wrote is False, '§3.1 只读连接写入必抛错（%s）' % (err if not wrote else '竟然写成功了'))

    src = __import__('inspect').getsource(web_api.get_db)
    ok('db_guard.connect_ro' in src,
       '§3.2 get_db 走 db_guard.connect_ro'
       + ('' if 'db_guard.connect_ro' in src else '（实际：%s）' % src.strip()[:60]))

    with open(ENTRY, encoding='utf-8') as fp:
        whole = fp.read()
    with open(MAIN_ENTRY, encoding='utf-8') as fp:
        whole += '\n' + fp.read()          # P4：main() 在那边，文本判据要一起看
    calls = bare_connects(whole)
    ok(not calls,
       '§3.3 入口两个文件里没有任何裸 sqlite3.connect **调用**（%s）' % (calls or '无'))

    # ---------------------------------------------------------------- §4
    sec('§4  --host 默认 127.0.0.1')
    ok(re.search(r"--host',\s*default='127\.0\.0\.1'", whole) is not None,
       '§4.1 --host 的 default 字面量是 127.0.0.1')
    ok(re.search(r"--host',\s*default='0\.0\.0\.0'", whole) is None,
       '§4.2 没有把默认值改回 0.0.0.0')
    ok(whole.count("default='0.0.0.0'") == 0,
       '§4.3 全文没有 default=0.0.0.0（0.0.0.0 只出现在 help 文本里）')

    # ---------------------------------------------------------------- §5
    sec('§5  日志目录绝对化')
    ok(os.path.isabs(web_api.DEFAULT_LOG_DIR),
       '§5.1 DEFAULT_LOG_DIR 是绝对路径：%s' % web_api.DEFAULT_LOG_DIR)
    ok(web_api.DEFAULT_LOG_DIR.rstrip('\\/').endswith('logs'),
       '§5.2 仍然落在 logs/ 下')
    sig = __import__('inspect').signature(web_api.setup_logging)
    ok(sig.parameters['log_dir'].default is None,
       '§5.3 setup_logging 的 log_dir 默认是 None（不是 CWD 相对的 "logs"）')
    lit = logging_calls_with_literal(whole)
    ok(not lit, '§5.4 没有 setup_logging(log_dir="logs") 这种显式字面量调用（%s）'
       % (lit or '无'))

    # ---------------------------------------------------------------- §6
    sec('§6  /api/ai/status 不再谎报鉴权状态')
    with web_api.app.test_client() as cli:
        resp = cli.get('/api/ai/status')
        payload = resp.get_json() or {}
    ok(resp.status_code == 200, '§6.1 状态端点 200')
    ok('api_key_configured' not in payload,
       '§6.2 不再返回 api_key_configured（死参数的可视化残留）')
    ok(payload.get('auth_required') is False,
       '§6.3 改报 auth_required=false（Ollama 本机无鉴权）')

    # ---------------------------------------------------------------- §7
    sec('§7  --api-key 从运行期代码与当前文档里清干净')

    def scan_text(path):
        """读文件并**抹掉注释**（.py 用 tokenize，.js 用两条正则）。"""
        with open(path, encoding='utf-8', errors='replace') as fp:
            text = fp.read()
        if path.endswith('.py'):
            return strip_py(text)
        if path.endswith('.js'):
            text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
            text = re.sub(r'(?m)^\s*//.*$', '', text)
            text = re.sub(r'(?m)\s//\s.*$', '', text)
            return text
        return text

    scanned = [
        ('web_service', ('.py',)),
        ('frontend/vue_latest/js', ('.js',)),
        ('data_processing', ('.py',)),
        ('tools', ('.py',)),
        ('config', ('.py', '.sh')),
    ]
    hits = []
    for sub, exts in scanned:
        base = os.path.join(ROOT, sub)
        for dirpath, dirnames, files in os.walk(base):
            dirnames[:] = [d for d in dirnames if d != '__pycache__']
            for name in files:
                if not name.endswith(exts):
                    continue
                p = os.path.join(dirpath, name)
                for i, line in enumerate(scan_text(p).splitlines(), 1):
                    if '--api-key' in line:
                        hits.append('%s:%d' % (os.path.relpath(p, ROOT), i))
    ok(not hits, '§7.1 运行期代码 0 处**使用** --api-key（注释/docstring 不算；命中：%s）'
       % (hits[:4] or '无'))

    # 文档：允许"说明它已删除"的散文，**不许**出现"照着敲"的命令
    for doc in ('docs/ai_usage.md', 'README.md', 'docs/README_full_project.md'):
        p = os.path.join(ROOT, doc)
        if not os.path.exists(p):
            continue
        bad = []
        with open(p, encoding='utf-8', errors='replace') as fp:
            for i, line in enumerate(fp, 1):
                low = line.lower()
                if '--api-key' in line and ('python' in low or 'web_api.py' in line):
                    bad.append('%s:%d' % (doc, i))
        ok(not bad, '§7.2 %s 不再教用户敲 --api-key（%s）' % (doc, bad or '0 处'))

    # ---------------------------------------------------------------- §8
    sec('§8  五条失败原因必须互不相同')
    details = []
    for k in ('missing', 'zero', 'junk', 'nowords', 'emptywords'):
        _, d = db_guard.validate(fx[k])
        details.append(d)
    ok(len(set(details)) == 5, '§8.1 五种坏库给出 5 种不同原因（%d 种）' % len(set(details)))
    ok(all(d.strip() for d in details), '§8.2 没有空原因')

    # ---------------------------------------------------------------- §9
    sec('§9  data/ 下不许有 0 字节 .db')
    zeros = []
    for dirpath, dirnames, files in os.walk(os.path.join(ROOT, 'data')):
        dirnames[:] = [d for d in dirnames if d not in ('sources', '__pycache__')]
        for name in files:
            if not name.endswith('.db'):
                continue
            p = os.path.join(dirpath, name)
            if os.path.getsize(p) == 0:
                zeros.append(os.path.relpath(p, ROOT))
    ok(not zeros, '§9.1 没有 0 字节库文件（%s）' % (zeros or '无'))

    # ---------------------------------------------------------------- 汇总
    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d  SKIP %d' % (len(PASS), len(FAIL), len(SKIP)))
    for f in FAIL:
        print('  ✗ %s' % f)
    for m in SKIP:
        print('  · %s' % m)
    print('=' * 74)
    if FAIL:
        return 1
    if SKIP:
        print('返回 2 = 本机缺前置依赖（既不是 PASS，也不是 FAIL）。')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
