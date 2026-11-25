# -*- coding: utf-8 -*-
"""词库完整性对账守卫（V11.86）。

钉住的是「**装坏了能不能看出来**」。词库最现实的坏法不是没装（那种情况
`launcher` 早就弹窗了），而是装到一半：

| 段 | 防的是什么 | 真实失败长什么样 |
|---|---|---|
| §1 | 对账模块越界 | 读了 `__file__`（打包后算错路径）；或偷偷写盘 / 建库连接 |
| §2 | 清单三态判错 | 没有清单被判红（每个开发者天天看红字）；坏清单被当正常放过 |
| §3 | 字节数判据反了/漏了 | 截断的主库被当成好的 → 用户只看到 `database disk image is malformed` |
| §4 | 清单里的路径被直接信任 | `../../` 让对账跑到词库目录外面去 |
| §5 | 结论话术两处各写一套 | `--selftest` 说好了、接口说坏了 |
| §6 | 真实词库对不上账 | 9 个库装齐了却报缺；或只比字节数却慢到几百毫秒 |
| §7 | 接线断了 | `--deep` 在启动路径上触发 96 秒 sha256；或接口偷偷算 sha256 |
| §8 | 端到端退出码 | 装坏了 `--selftest` 仍返回 0（自动化看不出区别） |

## 一个刻意的取舍：夹具不删

全部夹具建在系统临时目录（`%TEMP%\\etym_check_*`），**跑完保留**，不删。
原因不是懒：本机环境里每次 `os.remove` 都要过一层 safe-delete 守卫，删 ~30 个
小文件能把一次 30 秒的跑变成 4 分钟，而且守卫自己会撞 `state lock timeout`。
于是改用「每个用例一个独立子目录、一次都不删」——用例之间本来就不该共享状态，
这比先擦干净再写更接近「每段自带夹具」。

要换落点：`ETYMOLOGY_TEST_TMP=D:\\tmp`。想清理就自己删那个前缀目录。

跑法：`venv_rag\\Scripts\\python.exe tests/check_datacheck.py`
"""

import ast
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SERVICE = os.path.join(ROOT, 'web_service')
BUILD = os.path.join(ROOT, 'build', 'windows')
DATA = os.path.join(ROOT, 'data')

DK = os.path.join(SERVICE, 'datacheck.py')
LAUNCHER = os.path.join(SERVICE, 'launcher.py')
WEBAPI = os.path.join(SERVICE, 'web_api.py')
ROUTES = os.path.join(SERVICE, 'routes')
MKVER = os.path.join(BUILD, 'make_data_version.py')

PY = sys.executable

if SERVICE not in sys.path:
    sys.path.insert(0, SERVICE)

import datacheck  # noqa: E402

PASS = 0
FAIL = 0
TMP = None          # main() 里建，各段共用


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % msg)
    else:
        FAIL += 1
        print('  FAIL %s' % msg)
    return bool(cond)


def sect(name):
    print('\n=== %s' % name)


def read(path):
    with io.open(path, encoding='utf-8', errors='replace', newline='') as fp:
        return fp.read()


# ── 按函数名找宿主文件 ──────────────────────────────────────────────────────
#
# P3 把 32 个路由函数从 web_api.py 搬进了 routes/*.py。这类「读源码文本再断言」
# 的守卫如果钉死文件名，搬家后只有两种结局：
#   · 崩 —— 找不到 `@app.route('/api/data-status')`，看起来像真问题；
#   · 绿 —— 断言恒真（比如 `'xxx' not in body` 而 body 是空串），假绿比崩危险。
# 所以这里按**函数名**定位宿主，找不到或多处定义都判红，由 `_find_handler` 的
# 调用方决定怎么报。

def backend_files():
    """后端可能放着路由的全部文件：web_api.py + routes/*.py。"""
    files = [WEBAPI]
    if os.path.isdir(ROUTES):
        for name in sorted(os.listdir(ROUTES)):
            if name.endswith('.py'):
                files.append(os.path.join(ROUTES, name))
    return [p for p in files if os.path.isfile(p)]


def find_handler(fn_name):
    """返回 [(相对路径, 源码, AST 节点)]，只认**模块顶层**定义。"""
    hits = []
    for path in backend_files():
        src = read(path)
        try:
            tree = ast.parse(src)
        except SyntaxError as exc:      # 语法错不该被当成「找不到」吞掉
            print('  WARN 无法解析 %s：%s' % (os.path.basename(path), exc))
            continue
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == fn_name:
                rel = os.path.relpath(path, ROOT).replace('\\', '/')
                hits.append((rel, src, node))
    return hits


def function_source(src, node):
    """取函数源码（含装饰器），按行切，避开 AST 行列与 CRLF 的换算。"""
    lines = src.splitlines()
    start = min([node.lineno] + [d.lineno for d in node.decorator_list])
    return '\n'.join(lines[start - 1:node.end_lineno])


def route_paths(node):
    """`@app.route('/x')` / `@bp.route('/x')` 里的路径字面量。"""
    out = []
    for dec in node.decorator_list:
        if not isinstance(dec, ast.Call) or getattr(dec.func, 'attr', None) != 'route':
            continue
        if dec.args and isinstance(dec.args[0], ast.Constant) \
                and isinstance(dec.args[0].value, str):
            out.append(dec.args[0].value)
    return out


# ── 夹具 ────────────────────────────────────────────────────────────────────

def write_fixture(case, payloads, version='2026.10', count=None, sha_override=None,
                  manifest=True, drop=(), bad_manifest=None):
    """造一个「词库目录 + DATA_VERSION.json」，返回 (目录, 清单 doc)。

    payloads: [(相对路径, 内容 bytes)]
    manifest=False               只造库、不造清单（源码模式的样子）
    drop=('oewn.db',)            清单里照列，但**磁盘上不放**（模拟缺库）
    bad_manifest='...'           用这段字符串覆盖清单（模拟坏清单）
    刻意**不**调 `make_data_version.collect()`：守卫自己算 sha256 才有意义，
    调被测方的生成函数等于「用被测对象证明被测对象」。
    """
    root = os.path.join(TMP, case)
    dbs = []
    total = 0
    for rel, blob in payloads:
        total += len(blob)
        dbs.append({'path': rel, 'bytes': len(blob),
                    'sha256': hashlib.sha256(blob).hexdigest()})
        if rel in drop:
            continue
        p = os.path.join(root, rel.replace('/', os.sep))
        d = os.path.dirname(p)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with open(p, 'wb') as fh:
            fh.write(blob)
    if not manifest:
        return root, None
    if sha_override:
        for d in dbs:
            if d['path'] in sha_override:
                d['sha256'] = sha_override[d['path']]
    doc = {
        'schema': 1,
        'data_version': version,
        'generated_by': 'tests/check_datacheck.py',
        'generated_at': '2026-10-21T00:00:00',
        'data_dir_name': 'data',
        'db_count': len(dbs) if count is None else count,
        'total_bytes': total,
        'databases': dbs,
    }
    if not os.path.isdir(root):
        os.makedirs(root)
    with io.open(os.path.join(root, datacheck.MANIFEST_NAME), 'w',
                 encoding='utf-8', newline='\n') as fh:
        if bad_manifest is not None:
            fh.write(bad_manifest)
        else:
            fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
    return root, doc


GOOD = [('unified_db/vocabulary.db', b'M' * 4096),
        ('cmudict.db', b'c' * 512),
        ('oewn.db', b'o' * 256)]


# ── §1 结构 ─────────────────────────────────────────────────────────────────

def s1_structure():
    sect('§1 对账模块的结构约束')
    src = read(DK)
    tree = ast.parse(src)

    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    ok('__file__' not in names,
       '§1.1 零 __file__（路径只许 paths.py 认，打包后才不会算错）')

    bad_write = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        fn = n.func
        # 只看 `os.X(...)` —— 写成 `X(...)` 会把 `str.replace` / `bytes.replace`
        # 这种纯内存操作也算成写盘（守卫被自己判红是这项目的老毛病）。
        if not (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)
                and fn.value.id == 'os'):
            continue
        if fn.attr in ('remove', 'unlink', 'replace', 'rename', 'mkdir', 'makedirs',
                       'rmtree', 'chmod', 'copytree'):
            bad_write.append('os.' + fn.attr)
    ok(not bad_write, '§1.2 不写盘：没有 os.remove/replace/mkdir/rmtree（%s）'
                      % (bad_write or '干净'))

    write_modes = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            name = getattr(n.func, 'id', None) or getattr(n.func, 'attr', None)
            if name == 'open' and len(n.args) >= 2:
                m = n.args[1]
                if isinstance(m, ast.Constant) and isinstance(m.value, str):
                    if any(c in m.value for c in 'wax+'):
                        write_modes.append(m.value)
    ok(not write_modes, '§1.3 没有以写模式 open()（%s）' % (write_modes or '干净'))

    ok('sqlite3' not in names and 'connect' not in {n.attr for n in ast.walk(tree)
                                                    if isinstance(n, ast.Attribute)},
       '§1.4 不碰数据库：主库坏掉时它必须还能回答')
    ok('flask' not in src.lower(),
       '§1.5 不依赖 Flask（launcher 在 import web_api 之前就要它）')

    m = re.search(r"^MANIFEST_NAME = '([^']+)'", src, re.M)
    ok(bool(m) and m.group(1) == 'DATA_VERSION.json',
       '§1.6 MANIFEST_NAME 就是生成脚本写的那个文件名')
    mv = read(MKVER)
    hit = re.findall(r"OUT_PATH = os\.path\.join\(DATA_DIR, '([^']+)'\)", mv)
    ok(hit and hit[0] == (m.group(1) if m else ''),
       '§1.7 与 make_data_version 的 OUT_PATH 字面一致（%s）' % (hit or '没找到'))

    mk = ast.parse(mv)
    keys = set()
    for n in ast.walk(mk):
        if isinstance(n, ast.Dict) and len(n.keys) >= 5:
            ks = [k.value for k in n.keys
                  if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            if 'databases' in ks and 'schema' in ks:
                keys |= set(ks)
    need = {'schema', 'data_version', 'db_count', 'databases'}
    ok(need <= keys, '§1.8 生成方确实写出了本模块读的字段（%s）' % sorted(need))


# ── §2 清单三态 ─────────────────────────────────────────────────────────────

def s2_manifest_states():
    sect('§2 清单三态：有 / 没有 / 坏了')
    root, _ = write_fixture('states_ok', GOOD)
    rep = datacheck.verify(root)
    ok(rep['manifest'] == datacheck.M_OK and rep['ok'],
       '§2.1 正常清单 → manifest=ok 且 ok=True')
    ok(rep['expected'] == 3 and rep['present'] == 3, '§2.2 数得对（3/3）')
    ok(rep['data_version'] == '2026.10', '§2.3 报出词库版本 2026.10')
    ok(rep['total_bytes'] == 4096 + 512 + 256, '§2.4 字节数合计准确')

    root, _ = write_fixture('states_nomanifest', GOOD, manifest=False)
    rep = datacheck.verify(root)
    ok(rep['manifest'] == datacheck.M_MISSING and rep['ok'],
       '§2.5 没有清单 → 不算缺陷（源码模式本来就没有）')
    ok('无法对账' in datacheck.summarize(rep),
       '§2.6 没有清单时话术是「无法对账」，不是「坏了」')

    root, _ = write_fixture('states_badjson', GOOD, bad_manifest='{ this is not json')
    rep = datacheck.verify(root)
    ok(rep['manifest'] == datacheck.M_INVALID and not rep['ok'],
       '§2.7 清单是坏 JSON → invalid 且 ok=False（安装包解压坏了）')

    root, _ = write_fixture('states_notobject', GOOD, bad_manifest='[1, 2, 3]')
    rep = datacheck.verify(root)
    ok(rep['manifest'] == datacheck.M_INVALID, '§2.8 顶层不是对象 → invalid')

    root, _ = write_fixture('states_empty', GOOD,
                            bad_manifest=json.dumps({'schema': 1, 'databases': []}))
    rep = datacheck.verify(root)
    ok(rep['manifest'] == datacheck.M_INVALID,
       '§2.9 databases 为空 → invalid（0 个库没有意义）')

    root, _ = write_fixture('states_nopath', GOOD,
                            bad_manifest=json.dumps({'schema': 1,
                                                     'databases': [{'path': None}]}))
    rep = datacheck.verify(root)
    ok(rep['expected'] == 0 and rep['unlisted'],
       '§2.10 条目没有 path → 记进 unlisted，不当正常')

    rep = datacheck.verify(os.path.join(TMP, 'no-such-dir'))
    ok(rep['manifest'] == datacheck.M_MISSING and rep['ok'],
       '§2.11 目录根本不存在也不抛异常（宁可少报，不许崩）')


# ── §3 按字节数对账 ─────────────────────────────────────────────────────────

def s3_sizes():
    sect('§3 字节数对账')
    root, doc = write_fixture('sizes_ok', GOOD)
    rep = datacheck.verify(root)
    ok(rep['ok'] and not rep['size_mismatch'] and not rep['truncated'],
       '§3.1 三个库尺寸都对 → ok')

    # 截断：清单说 4096，磁盘上只有 2048（最现实的坏法 —— 4.56 GB 拷贝被中断）
    root, doc = write_fixture('sizes_trunc', GOOD)
    doc['databases'][0]['bytes'] = 4096
    p = os.path.join(root, 'unified_db', 'vocabulary.db')
    with open(p, 'wb') as fh:                       # 只写一半，等于「拷贝被中断」
        fh.write(b'M' * 2048)
    rep = datacheck.verify(root)
    ok(not rep['ok'], '§3.2 主库被截断 → ok=False')
    ok(rep['truncated'] == ['unified_db/vocabulary.db'],
       '§3.3 精确指出是哪个库被截断（且用清单里的正斜杠写法）')
    sm = rep['size_mismatch'][0]
    ok(sm['expect'] == 4096 and sm['actual'] == 2048,
       '§3.4 两个数字都给出来（应 4096 / 实际 2048）')
    line = datacheck.summarize(rep)
    ok('truncated 1' in line and 'vocabulary.db' in line,
       '§3.5 单行结论里直接写 truncated + 库名')

    root, _ = write_fixture('sizes_missing', GOOD, drop=('oewn.db',))
    rep = datacheck.verify(root)
    ok(rep['missing'] == ['oewn.db'] and not rep['ok'], '§3.6 缺库 → missing 指名道姓')
    ok(rep['present'] == 2 and rep['expected'] == 3, '§3.7 2/3 的计数对')

    # 偏大：用户装的是更新一版词库、程序还没升 —— 记下来但**不是截断**
    root, _ = write_fixture('sizes_grow', GOOD)
    with open(os.path.join(root, 'cmudict.db'), 'ab') as fh:
        fh.write(b'x' * 100)
    rep = datacheck.verify(root)
    ok(not rep['ok'] and rep['size_mismatch'] and not rep['truncated'],
       '§3.8 偏大 → 记为 size_mismatch，但**不**进 truncated')
    ok('size 1' in datacheck.summarize(rep), '§3.9 结论里区分「偏大」与「截断」')

    # 同尺寸不同内容：默认放行，deep 才抓
    root, _ = write_fixture('sizes_hash', GOOD)
    with open(os.path.join(root, 'cmudict.db'), 'wb') as fh:
        fh.write(b'Z' * 512)
    rep = datacheck.verify(root)
    ok(rep['ok'] and not rep['hash_checked'],
       '§3.10 同尺寸换内容 → 默认（只比字节数）看不出来，这是**已知口径**')
    rep = datacheck.verify(root, deep=True)
    ok(not rep['ok'] and rep['hash_mismatch'] == ['cmudict.db'],
       '§3.11 --deep 抓到内容被换过（sha256 对不上）')
    ok(rep['hash_checked'] == 3, '§3.12 deep 只对存在且读得出的库算 sha256')

    calls = []
    datacheck.verify(root, deep=True,
                     on_progress=lambda rel, i, n: calls.append((rel, i, n)))
    ok(len(calls) == 3 and calls[-1][1] == calls[-1][2] == 3,
       '§3.13 deep 模式给每个库一次进度回调（96 秒不能一声不吭）')


# ── §4 清单是数据，不是代码 ─────────────────────────────────────────────────

def s4_untrusted_paths():
    sect('§4 清单里的路径不许逃出词库目录')
    root, doc = write_fixture('paths_escape', GOOD)
    doc['databases'].append({'path': '../../evil.db', 'bytes': 1, 'sha256': 'x'})
    doc['databases'].append({'path': 'C:/Windows/System32/config', 'bytes': 1,
                             'sha256': 'x'})
    with io.open(os.path.join(root, datacheck.MANIFEST_NAME), 'w',
                 encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
    rep = datacheck.verify(root)
    ok(len(rep['unlisted']) == 2, '§4.1 ../ 与盘符都被拒（%d 条）' % len(rep['unlisted']))
    ok(not rep['ok'], '§4.2 有被拒路径 → ok=False（清单被人动过）')
    ok('bad-path 2' in datacheck.summarize(rep), '§4.3 结论里点名 bad-path')

    root, doc = write_fixture('paths_count', GOOD, count=9)
    rep = datacheck.verify(root)
    ok(not rep['ok'] and any('自相矛盾' in s for s in rep['notes']),
       '§4.4 db_count 与 databases 条数不符 → 判清单自相矛盾')


# ── §5 话术只有一套 ─────────────────────────────────────────────────────────

def s5_summary():
    sect('§5 结论话术')
    root, _ = write_fixture('sum_ok', GOOD)
    good = datacheck.summarize(datacheck.verify(root))
    ok(good.startswith('ok(3/3') and 'data=2026.10' in good,
       '§5.1 正常：ok(3/3, …, data=2026.10)')
    deep = datacheck.summarize(datacheck.verify(root, deep=True))
    ok('sha256 3 个' in deep, '§5.2 deep 的结论会写出「验了几个 sha256」')

    root, _ = write_fixture('sum_nomanifest', GOOD, manifest=False)
    mk = datacheck.summarize(datacheck.verify(root))
    ok(mk.startswith('unknown'), '§5.3 无清单 → unknown 开头（与 FAIL 明确区分）')

    root, _ = write_fixture('sum_invalid', GOOD, bad_manifest='nope')
    bad = datacheck.summarize(datacheck.verify(root))
    ok(bad.startswith('invalid'), '§5.4 坏清单 → invalid 开头')

    ok(len(bad.split('\n')) == 1, '§5.5 结论永远是一行（--selftest 按行读）')


# ── §6 真实词库 ─────────────────────────────────────────────────────────────

def s6_real_data():
    sect('§6 真实词库对账')
    mp = os.path.join(DATA, datacheck.MANIFEST_NAME)
    if not os.path.isfile(mp):
        print('  SKIP §6 没有 %s（先跑 make_data_version.py）' % mp)
        return
    doc = json.load(io.open(mp, encoding='utf-8'))
    rep = datacheck.verify(DATA)
    ok(rep['expected'] == len(doc['databases']) == 9,
       '§6.1 清单里 9 个库，对账也数 9 个')
    ok(rep['ok'], '§6.2 真实 data/ 通过字节数对账（%s）' % datacheck.summarize(rep))
    ok(rep['data_version'] == doc['data_version'],
       '§6.3 报出的版本与清单一致（%s）' % rep['data_version'])
    ok(rep['total_bytes'] == doc['total_bytes'],
       '§6.4 合计字节数与清单一致（%d）' % rep['total_bytes'])
    ok(rep['elapsed_ms'] < 500,
       '§6.5 只比字节数，4.56 GB 也是毫秒级（%d ms，不能是 96 秒）' % rep['elapsed_ms'])


# ── §7 接线 ─────────────────────────────────────────────────────────────────

def s7_wiring():
    sect('§7 接线：selftest / 接口 / 开关')
    ls = read(LAUNCHER)
    ok('datacheck.verify(' in ls and 'datacheck.summarize(' in ls,
       '§7.1 launcher 用 datacheck 的结论，不另写一套判据')
    ok("'data_version', 'data_integrity'" in ls,
       '§7.2 --selftest 一定打印 data_version 与 data_integrity 两行')
    ok('--deep 只能和 --selftest 一起用' in ls,
       '§7.3 --deep 单独出现要报错（不许在启动路径上偷偷扫 96 秒）')
    ok("'--crash-test', '--deep'" in ls,
       '§7.4 --deep 不转发给 web_api（它不认识，会当成未知参数）')
    ok('def _deep_progress' in ls, '§7.5 deep 模式有进度行（96 秒不能一声不吭）')

    hits = find_handler('api_data_status')
    if not ok(len(hits) == 1,
              '§7.6 后端恰好一处定义 api_data_status（实际 %d 处：%s）'
              % (len(hits), [h[0] for h in hits])):
        return
    host, wa, fn_node = hits[0]
    body = function_source(wa, fn_node)
    ok('/api/data-status' in route_paths(fn_node),
       '§7.7 %s 注册了 /api/data-status（实际 %r）'
       % (host, route_paths(fn_node)))
    ok('datacheck.verify(' in body, '§7.8 路由走 datacheck.verify()')

    # 「路由里不算 sha256」只能看 AST：这条路由的注释里**就在解释**为什么不调
    # sha256_file，用字符串匹配会被那句解释判红（本项目第 11 次踩同一个坑）。
    heavy = []
    for n in ast.walk(fn_node):
        if isinstance(n, ast.Call):
            nm = getattr(n.func, 'id', None) or getattr(n.func, 'attr', None)
            if nm == 'sha256_file':
                heavy.append('sha256_file()')
            for kw in n.keywords:
                if kw.arg == 'deep':
                    heavy.append('verify(deep=…)' if nm == 'verify' else 'deep=')
    ok(not heavy, '§7.9 路由里**不**算 sha256（%s）—— 一个请求线程占 96 秒不允许'
                  % (heavy or '干净'))
    ok("'hash_verified': False" in body,
       '§7.10 路由自证 hash_verified=False（没验内容就不许暗示验过）')
    # 这里原本钉的是字面量 `'db_path': DB_PATH`。V11.9x 把 DB_PATH 收进
    # `app_state.state` 之后，代码写的是 `state.db_path`，这条就一直红着
    # （P3 之前就红，不是搬家弄的）。判据改成「字段在、且绑的是运行时状态」，
    # 两种拼写都接受 —— 字段被删掉仍然判红。
    m_db = re.search(r"'db_path':\s*([A-Za-z_][\w.]*)", body)
    ok(bool(m_db) and m_db.group(1) in ('state.db_path', 'DB_PATH'),
       '§7.11 路由同时报出实际在用的主库路径（%s）'
       % (m_db.group(1) if m_db else '没有这个字段'))
    ok('detail_lines(' in body, '§7.12 detail=1 时给多行明细')
    ok('verify(paths.data_root()' in body,
       '§7.13 对账的是**运行时真实的**词库目录，不是仓库里那个')


# ── §8 端到端退出码 ─────────────────────────────────────────────────────────

def _run_launcher(args, timeout=180):
    env = dict(os.environ)
    env['ETYMOLOGY_NO_DIALOG'] = '1'
    env.pop('ETYMOLOGY_DATA_DIR', None)
    p = subprocess.run([PY, 'launcher.py'] + args, cwd=SERVICE, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout)
    return (p.returncode, (p.stdout or b'').decode('utf-8', 'replace'),
            (p.stderr or b'').decode('utf-8', 'replace'))


def s8_exit_codes():
    sect('§8 端到端：退出码要说真话')
    root, _ = write_fixture('e2e', GOOD)
    rc, out, err = _run_launcher(['--selftest', '--data-dir', root])
    ok(rc == 0, '§8.1 词库完好 → --selftest 返回 0（收到 %d）' % rc)
    ok('ok(3/3' in out, '§8.2 输出里有 data_integrity 的 ok 结论')
    ok('data=2026.10' in out, '§8.3 输出里有词库版本')

    with open(os.path.join(root, 'unified_db', 'vocabulary.db'), 'wb') as fh:
        fh.write(b'M' * 1024)                       # 清单说 4096，实际 1024
    rc, out, err = _run_launcher(['--selftest', '--data-dir', root])
    ok(rc == 6, '§8.4 主库被截断 → 返回 6（不是 0，也不是「没装」的 4；收到 %d）' % rc)
    ok('truncated 1' in out, '§8.5 输出里直接写 truncated')

    empty = os.path.join(TMP, 'e2e_empty')
    if not os.path.isdir(empty):
        os.makedirs(empty)
    rc, out, err = _run_launcher(['--selftest', '--data-dir', empty])
    ok(rc == 4, '§8.6 完全没有主库 → 返回 4（与「装坏了」区分；收到 %d）' % rc)

    rc, out, err = _run_launcher(['--deep'])
    ok(rc == 2, '§8.7 --deep 裸用 → 返回 2（收到 %d）' % rc)
    ok('--selftest' in (err + out), '§8.8 报错信息里说明了该怎么用')


def s9_console_encoding():
    """§9 诊断输出不能因为编码把自己搞崩。

    V11.86 实跑冻结 exe 时抓到的**真缺陷**：windowed 构建把 stdout 重定向到文件后，
    `sys.stdout` 是按系统区域打开的 `TextIOWrapper`（本机 cp1252），
    于是 `print('sha256 9 个')` 抛 `UnicodeEncodeError` —— 恰好炸在
    `--selftest --deep` 要给出结论的那一行。用户拿到的是一堆崩溃日志，
    而诊断工具本来的用途正是「告诉我哪儿坏了」。
    """
    sect('§9 诊断输出的编码加固')
    shim_path = os.path.join(SERVICE, '_stream_shim.py')
    src = read(shim_path)
    ok('def _harden(' in src, '§9.1 `_stream_shim` 有 _harden()')
    m = re.search(r'def ensure_streams\(\):(.*)', src, re.S)
    body = m.group(1) if m else ''
    ok('_harden(' in body,
       '§9.2 ensure_streams() 对**已有**的流也加固（不只是替换 None）')

    import _stream_shim

    # ① 非终端（重定向）：编码应被改成 UTF-8，中文不再抛
    #    ⚠️ 这一段里 `sys.stdout` 是假的，所以**结论必须在还原之后再打**
    #    （否则 PASS 行会写进 BytesIO，守卫看起来像少跑了断言）。
    saved_out = sys.stdout
    raw = io.BytesIO()
    fake = io.TextIOWrapper(raw, encoding='cp1252', newline='')
    changed = False
    enc = ''
    crashed = None
    try:
        sys.stdout = fake
        changed = _stream_shim.ensure_streams()
        enc = (getattr(sys.stdout, 'encoding', '') or '').lower().replace('-', '')
        try:
            print('sha256 9 个')
            crashed = False
        except UnicodeEncodeError:
            crashed = True
    finally:
        sys.stdout = saved_out
        try:
            fake.close()
        except Exception:                       # noqa: BLE001
            pass

    ok(changed and enc in ('utf8', 'utf8mb4'),
       '§9.3 重定向出去的流被加固成 UTF-8（实际 %r）' % enc)
    ok(crashed is False, '§9.4 加固后 print 中文不再抛 UnicodeEncodeError')

    # ② 终端：保留原编码，只换错误处理器（否则 cp936 下中文会变成 ?）
    class _Tty(object):
        encoding = 'cp936'

        def __init__(self):
            self.calls = []

        def isatty(self):
            return True

        def reconfigure(self, **kw):
            self.calls.append(kw)
            if 'encoding' in kw:
                self.encoding = kw['encoding']

    tty = _Tty()
    _stream_shim._harden(tty)
    ok(len(tty.calls) == 1 and 'encoding' not in tty.calls[0]
       and tty.calls[0].get('errors') == 'replace',
       '§9.5 终端只换 errors=replace，不改编码（%r）' % (tty.calls,))

    utf8_stream = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
    ok(_stream_shim._harden(utf8_stream) is False,
       '§9.6 已经是 UTF-8 的流动都不动（幂等）')
    utf8_stream.close()


def main():
    global TMP
    base = os.environ.get('ETYMOLOGY_TEST_TMP') or tempfile.gettempdir()
    if not os.path.isdir(base):
        os.makedirs(base)
    TMP = tempfile.mkdtemp(prefix='etym_check_', dir=base)
    print('夹具目录（跑完保留）：%s' % TMP)
    s1_structure()
    s2_manifest_states()
    s3_sizes()
    s4_untrusted_paths()
    s5_summary()
    s6_real_data()
    s7_wiring()
    s8_exit_codes()
    s9_console_encoding()
    print('\nPASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
