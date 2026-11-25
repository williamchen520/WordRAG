# -*- coding: utf-8 -*-
"""V11.77 守卫：平台路径收敛到 `web_service/paths.py`（唯一实现）。

## 这一版修的是什么

13 个模块各自写一遍同一行：

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'xxx.db')

源码运行时**永远看不出错** —— `__file__` 就在 `web_service/` 里，`dirname` 两次
正好是仓库根。错只在两种场合暴露：

  · **打包后**：`__file__` 在 `_internal/` 里，再 `dirname` 两次就跑出安装目录；
  · **装进 Program Files**：那里普通用户不可写，写日志 / 写单词本直接抛异常。

所以本守卫的核心**不是**「13 个文件改对了吗」，而是两条可执行判据：

  1. 全工程**只有 paths.py 能读 `__file__`**（多任何一处 = 又一个只在打包后才炸的洞）；
  2. **可写的东西（日志 / 两个可写库）不在 resource_root() 之下** ——
     这条在源码模式下也成立，所以它现在就能红。

## 8 节

§1 `__file__` 只在 `paths.py` 出现（AST；注释和 docstring 不算）
§2 运行期字符串里 0 处盘符（`C:\\` / `D:/`）—— docstring 里写例子是允许的
§3 三根出口的语义：绝对路径 / 包含关系 / 可写根不在资源根下
§4 两个环境变量能改道（子进程实测；测试与便携部署的唯一开关）
§5 老库接管：搬一次 / 目标已存在不覆盖 / 空库不搬
§6 各模块的默认库各落对的根（7 只读 → data_root / 2 可写 → user_dir / 资源 → resource_root）
§7 真起一次进程：日志落 `user_dir/logs`，**资源目录的 logs/ 一个新文件都不许多**
§8 反向约束：环境变量给相对值必须报错（不许按 CWD 补全）

用法：./venv_rag/Scripts/python.exe tests/check_paths.py
"""
import ast
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import tokenize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, 'web_service')

# ⚠️ **先改道再 import**：`web_api` 在 import 期就算 `DEFAULT_LOG_DIR = paths.log_dir()`，
#    而 `vocab_sync._default_db()` 会真的往用户目录复制老库。守卫必须一行都不写进
#    真实用户目录，否则「跑一次测试 = 改一次用户数据」。
_TMP = tempfile.mkdtemp(prefix='check_paths_')
os.environ['ETYMOLOGY_USER_DIR'] = os.path.join(_TMP, 'user')

sys.path.insert(0, SERVICE)

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                        # pragma: no cover
    pass

import paths          # noqa: E402
import web_api        # noqa: E402

PY = sys.executable
ENTRY = os.path.join(SERVICE, 'web_api.py')

PASS = []
FAIL = []
SKIP = []          # 判不了的项：本机缺前置数据 —— **既不是通过，也不是失败**


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def skip_item(msg):
    """前置条件不满足（本机没那个库）时记 SKIP，不判红。

    与 `check_db_switch` 的 `check_if` 同一口径：判不了就说判不了 ——
    报成红是**把环境问题当回归**，真回归会混在里面没人看（V11.132）。
    """
    SKIP.append(msg)


def sec(title):
    print('\n' + '-' * 74)
    print(title)
    print('-' * 74)


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fp:
        return fp.read()


def under(child, parent):
    """child 是否在 parent 之下（realpath + normcase，避开大小写/短名差异）。"""
    c = os.path.normcase(os.path.realpath(child))
    p = os.path.normcase(os.path.realpath(parent))
    return c == p or c.startswith(p + os.sep)


# ============================================================================
# §1  __file__ 只在 paths.py
# ============================================================================
def dunder_file_names(src):
    """→ [行号]：源码里 `__file__` 的**名字引用**（注释 / docstring 天然不算）。"""
    hits = []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return hits
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == '__file__':
            hits.append(node.lineno)
    return hits


def abspath_file_calls(src):
    """→ [行号]：`os.path.abspath(__file__)` 这类**调用**。"""
    hits = []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return hits
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ('abspath', 'resolve', 'absolute')):
            continue
        for a in node.args:
            if isinstance(a, ast.Name) and a.id == '__file__':
                hits.append(node.lineno)
    return hits


def sec1():
    sec('§1  全工程只有 paths.py 能读 __file__')
    offenders = {}
    total = 0
    files = 0
    for name in sorted(os.listdir(SERVICE)):
        if not name.endswith('.py'):
            continue
        files += 1
        src = read(os.path.join(SERVICE, name))
        names = dunder_file_names(src)
        calls = abspath_file_calls(src)
        total += len(calls)
        if names and name != 'paths.py':
            offenders[name] = names
    ok(not offenders, '§1.1 除 paths.py 外 0 处引用 __file__（扫了 %d 个模块；违规：%s）'
       % (files, offenders or '无'))
    ok(total == 1, '§1.2 全工程 abspath/absolute/resolve(__file__) 恰好 1 处（实际 %d）' % total)
    own = abspath_file_calls(read(os.path.join(SERVICE, 'paths.py')))
    ok(len(own) == 1, '§1.3 那 1 处在 paths.py（行号 %s）' % own)

    # 反向：不许用「dirname 套两次」的等价写法绕过去
    nest = []
    for name in sorted(os.listdir(SERVICE)):
        if not name.endswith('.py') or name == 'paths.py':
            continue
        src = read(os.path.join(SERVICE, name))
        if re.search(r'dirname\s*\(\s*dirname\s*\(', src):
            nest.append(name)
    ok(not nest, '§1.4 没有「dirname(dirname(...))」式的等价绕法（%s）' % (nest or '无'))


# ============================================================================
# §2  运行期字符串里 0 处盘符
# ============================================================================
def docstring_positions(tree):
    """→ {(行, 列)}：所有 docstring 的起始位置（tokenize 坐标从 1 开始）。"""
    out = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
            continue
        body = getattr(node, 'body', None) or []
        if body and isinstance(body[0], ast.Expr) \
                and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            out.add((body[0].value.lineno, body[0].value.col_offset))
    return out


DRIVE = re.compile(r'^[A-Za-z]:[\\/]')


def code_strings(src):
    """→ [(lineno, value)]：**运行期字符串**（排除 docstring）。

    盘符检查必须走这条：`paths.py` 的文档里写着 `C:\\Program Files` 是**解释**，
    不是代码里真有这个路径。**守卫红了的第一个反应不该是删注释。**
    """
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    skip = docstring_positions(tree)
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type != tokenize.STRING:
            continue
        if (tok.start[0], tok.start[1]) in skip:
            continue
        try:
            val = ast.literal_eval(tok.string)
        except Exception:
            continue
        if isinstance(val, str):
            out.append((tok.start[0], val))
    return out


def sec2():
    sec('§2  运行期字符串里没有写死的 Windows 盘符')
    bad = []
    scanned = 0
    for name in sorted(os.listdir(SERVICE)):
        if not name.endswith('.py'):
            continue
        for lineno, val in code_strings(read(os.path.join(SERVICE, name))):
            scanned += 1
            if DRIVE.match(val):
                bad.append('%s:%d %r' % (name, lineno, val[:40]))
    ok(not bad, '§2.1 web_service/*.py 运行期字符串 0 处盘符（扫了 %d 条；%s）'
       % (scanned, bad[:3] or '干净'))

    js_bad = []
    js_dir = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')
    js_re = re.compile(r'["\'][A-Za-z]:[\\/]')
    if os.path.isdir(js_dir):
        for name in sorted(os.listdir(js_dir)):
            if not name.endswith('.js'):
                continue
            for i, line in enumerate(read(os.path.join(js_dir, name)).splitlines(), 1):
                s = line.strip()
                if s.startswith('//') or s.startswith('*'):
                    continue
                if js_re.search(line):
                    js_bad.append('%s:%d' % (name, i))
    ok(not js_bad, '§2.2 前端 js 也 0 处盘符（%s）' % (js_bad[:3] or '干净'))


# ============================================================================
# §3  三根出口的语义
# ============================================================================
def sec3():
    sec('§3  三根出口：绝对路径 / 包含关系 / 可写根不在资源根下')
    rr, dr, ud, ld = (paths.resource_root(), paths.data_root(),
                      paths.user_dir(), paths.log_dir())
    ok(os.path.isabs(rr) and os.path.isdir(rr),
       '§3.1 resource_root() 是绝对路径且存在：%s' % rr)
    ok(os.path.isabs(ud), '§3.2 user_dir() 是绝对路径：%s' % ud)
    ok(os.path.isabs(ld) and under(ld, ud), '§3.3 log_dir() 在 user_dir() 之下：%s' % ld)
    ok(not under(ud, rr),
       '§3.4 ⭐ user_dir() **不在** resource_root() 之下（否则装 Program Files 就写不进去）')
    ok(not under(ld, rr),
       '§3.5 ⭐ log_dir() **不在** resource_root() 之下（V11.76 那条副作用的直接判据）')
    ok(under(dr, rr), '§3.6 data_root() 在 resource_root() 之下（只读库跟着程序走）')

    saved = os.environ.pop('ETYMOLOGY_DATA_DIR', None)
    try:
        ok(paths.data_root() == os.path.join(rr, 'data'),
           '§3.7 不设环境变量时 data_root() == resource_root()/data')
    finally:
        if saved is not None:
            os.environ['ETYMOLOGY_DATA_DIR'] = saved

    ok(paths.user_db('x.db') == os.path.join(paths.user_dir(), 'x.db'),
       '§3.8 user_db(name) == user_dir()/name（可写库的唯一入口）')
    ok(paths.resource_path('rules', 'a.json') == os.path.join(rr, 'rules', 'a.json'),
       '§3.9 resource_path(*parts) == resource_root()/parts')


# ============================================================================
# §4  两个环境变量能改道
# ============================================================================
PROBE = r'''
import json, os, sys
sys.path.insert(0, r"%s")
import paths
print(json.dumps({
    'user': paths.user_dir(),
    'log': paths.log_dir(),
    'data': paths.data_root(),
    'resource': paths.resource_root(),
}))
'''


def _probe(env):
    p = subprocess.run([PY, '-c', PROBE % SERVICE], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env, timeout=60)
    data = {}
    if p.returncode == 0:
        try:
            data = json.loads(p.stdout.strip().splitlines()[-1])
        except Exception:
            pass
    return p, data


def sec4():
    sec('§4  ETYMOLOGY_USER_DIR / ETYMOLOGY_DATA_DIR 能改道（子进程实测）')
    env = dict(os.environ)
    target_u = os.path.join(_TMP, 'u2')
    target_d = os.path.join(_TMP, 'd2')
    env['ETYMOLOGY_USER_DIR'] = target_u
    env['ETYMOLOGY_DATA_DIR'] = target_d
    p, got = _probe(env)
    ok(p.returncode == 0, '§4.1 子进程正常退出（%s）'
       % ((p.stderr or '').strip().splitlines()[-1:] or '无 stderr'))
    ok(got.get('user', '').startswith(target_u),
       '§4.2 user_dir 跟着环境变量走：%s' % got.get('user'))
    ok(got.get('log', '').startswith(target_u),
       '§4.3 log_dir 跟着 user_dir 走：%s' % got.get('log'))
    ok(got.get('data', '').startswith(target_d),
       '§4.4 data_root 跟着环境变量走：%s' % got.get('data'))
    ok(got.get('resource') == paths.resource_root(),
       '§4.5 环境变量**不影响** resource_root（资源跟着程序，不跟着用户）')


# ============================================================================
# §5  老库接管
# ============================================================================
def make_db(path, rows=1):
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE t (v TEXT)')
    for i in range(rows):
        conn.execute('INSERT INTO t VALUES (?)', ('row%d' % i,))
    conn.commit()
    conn.close()


def rows_of(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute('SELECT count(*) FROM t').fetchone()[0]
    finally:
        conn.close()


def sec5():
    sec('§5  可写库从老位置接管：搬一次 / 不覆盖 / 空库不搬')
    d = os.path.join(_TMP, 'adopt')
    os.makedirs(d, exist_ok=True)

    legacy = os.path.join(d, 'legacy.db')
    make_db(legacy, rows=3)
    target = paths.user_db('adopt1.db', legacy=legacy)
    ok(os.path.exists(target), '§5.1 老库存在时目标被建出来：%s' % os.path.basename(target))
    ok(os.path.exists(target) and rows_of(target) == 3,
       '§5.2 ⭐ 3 行全搬过来了 —— 升级不该让单词本变空')
    ok(os.path.exists(legacy), '§5.3 老文件**没有被删**（只复制，可回滚）')

    # 目标已存在（哪怕只有 1 行）→ 绝不覆盖。
    # ⚠️ 这里必须**先手工建目标**再调 user_db：先调 user_db 会触发接管，
    #    目标已经有 3 行，再 CREATE TABLE 就是 `table t already exists`（第一版就踩了）。
    tgt2 = os.path.join(paths.user_dir(), 'adopt2.db')
    make_db(tgt2, rows=1)
    paths.user_db('adopt2.db', legacy=legacy)
    ok(rows_of(tgt2) == 1,
       '§5.4 目标已存在时不覆盖（实际 %d 行，期望 1）—— 用户可能真清空过' % rows_of(tgt2))

    empty = os.path.join(d, 'empty.db')
    open(empty, 'wb').close()
    tgt3 = paths.user_db('adopt3.db', legacy=empty)
    ok(not os.path.exists(tgt3), '§5.5 0 字节老库不搬（目标仍不存在）')


# ============================================================================
# §6  各模块的默认库各落对的根
# ============================================================================
READONLY = [
    ('collocation', 'collocations.db'),
    ('degree_scale', 'degree_scale.db'),
    ('ecdict', 'ecdict.db'),
    ('oewn', 'oewn.db'),
    ('polarity', 'polarity.db'),
    ('zipf', 'wordfreq.db'),
    ('us_pron', 'cmudict.db'),
]
WRITABLE = [('tm_store', 'translation_tm.db'), ('vocab_sync', 'vocab_user.db')]


def sec6():
    sec('§6  各模块的默认库各落对的根（只读 → data_root / 可写 → user_dir）')
    bad = []
    for mod_name, fname in READONLY:
        got = __import__(mod_name)._default_db()
        if not under(got, paths.data_root()) or os.path.basename(got) != fname:
            bad.append('%s → %s' % (mod_name, got))
    ok(not bad, '§6.1 7 个只读小库都在 data_root() 下（%s）' % (bad or '全部对'))

    bad = []
    for mod_name, fname in WRITABLE:
        got = __import__(mod_name)._default_db()
        if not under(got, paths.user_dir()) or os.path.basename(got) != fname:
            bad.append('%s → %s' % (mod_name, got))
        if under(got, paths.resource_root()):
            bad.append('%s 还在资源根里' % mod_name)
    ok(not bad, '§6.2 ⭐ 2 个**可写**库都在 user_dir() 下（%s）' % (bad or '全部对'))

    import glossary
    ok(under(glossary._PATH, paths.resource_root())
       and os.path.basename(glossary._PATH) == 'glossary.json',
       '§6.3 glossary.json 从资源根出发：%s' % glossary._PATH)

    import word_family
    wf = [word_family._default_zipf_db(), word_family.default_family_db(),
          word_family._default_brown_zip()]
    ok(all(under(x, paths.data_root()) for x in wf),
       '§6.4 词族的三个默认路径都在 data_root() 下')

    import brown_corpus
    ok(under(brown_corpus.default_zip(), paths.data_root()),
       '§6.5 brown.zip 从 data_root() 出发')

    ok(under(web_api.FRONTEND_DIR, paths.resource_root())
       and os.path.isdir(web_api.FRONTEND_DIR),
       '§6.6 FRONTEND_DIR 在资源根下且真实存在：%s'
       % os.path.relpath(web_api.FRONTEND_DIR, paths.resource_root()))

    rules = paths.resource_path('rules', 'morpheme_variant_rules.json')
    ok(os.path.exists(rules), '§6.7 rules/morpheme_variant_rules.json 在资源根下命中：%s' % rules)


# ============================================================================
# §7  真起进程：日志落用户目录，资源目录不再新增
# ============================================================================
def snapshot(dirpath):
    out = {}
    if not os.path.isdir(dirpath):
        return out
    for name in os.listdir(dirpath):
        p = os.path.join(dirpath, name)
        if os.path.isfile(p):
            st = os.stat(p)
            out[name] = (st.st_size, int(st.st_mtime))
    return out


def sec7():
    sec('§7  真起一次进程：日志写进 user_dir/logs，资源目录的 logs/ 不变')
    repo_logs = os.path.join(paths.resource_root(), 'logs')
    before = snapshot(repo_logs)
    user_logs = os.path.join(os.environ['ETYMOLOGY_USER_DIR'], 'logs')
    shutil.rmtree(user_logs, ignore_errors=True)

    db = paths.data_path('unified_db', 'vocabulary.db')
    if not os.path.exists(db):                       # pragma: no cover
        skip_item('§7.0 本机没有主库，起不了服务（§7 整节没跑）：%s' % db)
        return

    # ⚠️ 输出**落文件**，不用 subprocess.PIPE：Windows 管道约 4 KB，
    #    服务 banner 一超就把子进程卡死在 write 上，永远到不了 app.run()。
    out_path = os.path.join(_TMP, 'service_out.txt')
    with open(out_path, 'wb') as sink:
        proc = subprocess.Popen([PY, ENTRY, '--db', db, '--port', '5197'],
                                cwd=ROOT, stdout=sink, stderr=subprocess.STDOUT)
        try:
            deadline = time.time() + 90
            seen = None
            while time.time() < deadline:
                if os.path.isdir(user_logs):
                    files = sorted(f for f in os.listdir(user_logs) if f.startswith('app_'))
                    if files:
                        seen = files
                        break
                if proc.poll() is not None:
                    break
                time.sleep(0.5)
            ok(bool(seen), '§7.1 日志出现在 user_dir/logs（%s）' % (seen or '没出现'))
            ok(os.path.isdir(user_logs), '§7.2 user_dir/logs 被自动建出来（不需要预建）')
            if not seen:
                print('    —— 子进程输出尾部 ——')
                for line in read(out_path).splitlines()[-8:]:
                    print('    ' + line[:120])
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:        # pragma: no cover
                proc.kill()

    after = snapshot(repo_logs)
    added = sorted(set(after) - set(before))
    changed = sorted(k for k in after if k in before and after[k] != before[k])
    ok(not added, '§7.3 ⭐ 资源目录 logs/ 没新增文件（%s）' % (added or '无'))
    ok(not changed, '§7.4 资源目录 logs/ 里已有文件没被改写（%s）' % (changed or '无'))


# ============================================================================
# §8  反向约束
# ============================================================================
def sec8():
    sec('§8  反向约束：相对值必须报错 / 资源根必须真的是仓库根')
    for var in ('ETYMOLOGY_USER_DIR', 'ETYMOLOGY_DATA_DIR'):
        env = dict(os.environ)
        env[var] = 'relative_dir'
        p = subprocess.run([PY, '-c', PROBE % SERVICE], capture_output=True,
                           text=True, encoding='utf-8', errors='replace',
                           env=env, timeout=60)
        ok(p.returncode != 0 and '必须是绝对路径' in (p.stderr or ''),
           '§8.1 %s 给相对值 → 报错拒绝（exit=%d）' % (var, p.returncode))

    ok(os.path.normcase(paths.resource_root()) == os.path.normcase(os.path.dirname(SERVICE)),
       '§8.2 源码模式下 resource_root() == web_service 的父目录（仓库根）')
    ok(os.path.basename(os.path.normpath(paths.resource_root())) != 'web_service',
       '§8.3 resource_root() 不是 web_service/ 自己（少一次 dirname 的经典错）')


# ============================================================================
SECTIONS = (sec1, sec2, sec3, sec4, sec5, sec6, sec7, sec8)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    only = None
    if '--only' in argv:
        # `--only 1,6` 只跑指定章节。给假绿检验用：改坏某一处后，
        # **只跑该负责的章节**才能证明"是这一节抓住了它"，而不是别的节顺手抓到。
        only = {int(x) for x in argv[argv.index('--only') + 1].split(',') if x.strip()}

    print('=' * 74)
    print('check_paths —— V11.77 平台路径收敛守卫')
    print('临时用户目录: %s' % os.environ['ETYMOLOGY_USER_DIR'])
    if only:
        print('只跑章节: %s' % sorted(only))
    print('=' * 74)

    for idx, fn in enumerate(SECTIONS, 1):
        if only and idx not in only:
            continue
        try:
            fn()
        except Exception as exc:                     # 守卫自己崩了也要算红
            import traceback
            traceback.print_exc()
            ok(False, '%s 抛异常：%r' % (fn.__name__, exc))

    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d  SKIP %d' % (len(PASS), len(FAIL), len(SKIP)))
    for f in FAIL:
        print('  ✗ %s' % f)
    for m in SKIP:
        print('  · %s' % m)
    print('=' * 74)
    shutil.rmtree(_TMP, ignore_errors=True)
    if FAIL:
        return 1
    if SKIP:
        print('返回 2 = 本机缺前置数据（既不是 PASS，也不是 FAIL）。')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
