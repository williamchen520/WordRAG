# -*- coding: utf-8 -*-
"""按 architecture/manifest.json 复算架构不变量，事实来自 codegraph.json。

分工（不许混）：
    manifest.json  人的意图        codegraph.json  机器算出的事实
    本脚本         比对两者，不一致即红

判定顺序（manifest 里 _precedence 写的那条，必须照做）：
    forbidden → allowed_extra → known_exceptions → may_depend_on
forbidden 永远压过 allowlist —— 否则在 may_depend_on 里放开一条被禁的边就能绕过。

自证（--selftest）：对每条规则构造一个违规样本，必须变红。构造不出来的规则，
说明它测的不是事实，而是我的想象 —— 那种规则要标 manual，不许留白。

用法：
    python tests/check_architecture.py
    python tests/check_architecture.py --selftest
    python tests/check_architecture.py --list
"""

import argparse
import ast
import io
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
sys.path.insert(0, ROOT)

from web_service.console_io import make_console_safe  # noqa: E402

MANIFEST = os.path.join(ROOT, 'architecture', 'manifest.json')
GRAPH = os.path.join(ROOT, 'architecture', 'codegraph.json')


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


# ------------------------------------------------------------------ 工具

def layer_index(man):
    pairs = []
    for layer in man['layers']:
        for prefix in layer['paths']:
            pairs.append((prefix, layer['id']))
    pairs.sort(key=lambda p: (-len(p[0]), p[0]))
    return pairs


def layer_of(path, index):
    hits, best = [], -1
    for prefix, lid in index:
        if path == prefix or path.startswith(prefix.rstrip('/') + '/') or path == prefix.rstrip('/'):
            if len(prefix) > best:
                best, hits = len(prefix), [lid]
            elif len(prefix) == best and lid not in hits:
                hits.append(lid)
    return (hits[0] if len(hits) == 1 else None), hits


def edges_sets(man):
    allow = {L['id']: set(L['may_depend_on']) for L in man['layers']}
    extra = {(e['from'], e['to']) for e in man['edges']['allowed_extra']}
    frozen = {(e['from'], e['to']) for e in man['edges']['known_exceptions']}
    forbid = {(e['from'], e['to']) for e in man['edges']['forbidden']}
    return allow, extra, frozen, forbid


def _match(pair, table):
    return pair in table or (pair[0], '*') in table or ('*', pair[1]) in table


# ------------------------------------------------------------------ 各条规则

def chk_layer_coverage(man, graph, root):
    """ARCH-002：每个模块必须恰好归一层。"""
    index = layer_index(man)
    out = []
    for f, meta in sorted(graph['modules'].items()):
        lay, hits = layer_of(f, index)
        if lay is None:
            out.append('%s：未归层或同时命中 %s' % (f, hits or '（无匹配）'))
        elif meta.get('layer') != lay:
            out.append('%s：图记 %s，manifest 现算 %s（图过期）' % (f, meta.get('layer'), lay))
    return out


def chk_layer_edges(man, graph, root):
    """ARCH-001：import 边必须落在允许集合内。"""
    index = layer_index(man)
    allow, extra, frozen, forbid = edges_sets(man)
    out = []
    for src, dst in graph['import_edges']:
        sl, _ = layer_of(src, index)
        dl, _ = layer_of(dst, index)
        if not sl or not dl or sl == dl:
            continue
        pair = (sl, dl)
        if _match(pair, forbid):
            out.append('%s → %s（%s → %s）被 edges.forbidden 禁止' % (src, dst, sl, dl))
        elif _match(pair, extra):
            continue
        elif _match(pair, frozen):
            continue
        elif dl in allow.get(sl, set()) or '*' in allow.get(sl, set()):
            continue
        else:
            out.append('%s → %s（%s → %s）不在 may_depend_on 内' % (src, dst, sl, dl))
    return out


def chk_legacy(man, graph, root):
    """ARCH-003：任何层都不许引用 archive/。"""
    out = []
    for f in list(graph['modules']) + [m['file'] for m in graph['frontend_modules']]:
        path = os.path.join(root, f)
        if not os.path.exists(path):
            continue
        for i, line in enumerate(read(path).splitlines(), 1):
            s = line.strip()
            if 'archive' in s and (s.startswith('import') or s.startswith('from')
                                   or 'require(' in s or 'src=' in s):
                out.append('%s:%d 引用了 archive/' % (f, i))
    return out


def _sqlite_connect_lines(src):
    """AST 找真正的 sqlite3.connect 调用。

    为什么不用 `'sqlite3.connect' in line`：本仓库有 3 个模块在**注释里**
    写 `sqlite3.connect(path)` 解释「为什么不能这么用」，字符断言会把
    这些说明判成违规 —— 假红比漏判更伤，因为人会开始不信门禁。
    """
    import ast
    tree = ast.parse(src)
    aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == 'sqlite3':
                    aliases.add(a.asname or 'sqlite3')
        elif isinstance(node, ast.ImportFrom) and node.module == 'sqlite3':
            for a in node.names:
                if a.name == 'connect':
                    aliases.add(a.asname or 'connect')
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr == 'connect':
            if isinstance(f.value, ast.Name) and f.value.id in aliases:
                out.append(node.lineno)
        elif isinstance(f, ast.Name) and f.id in aliases:
            out.append(node.lineno)
    return sorted(out)


def _env_platform_lines(src):
    """AST 找直接读平台环境变量的地方（含 os.getenv / expandvars）。"""
    import ast
    tree = ast.parse(src)
    out = []

    def lit_has_platform(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return 'APPDATA' in node.value.upper()
        return False

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = None
        if isinstance(f, ast.Attribute):
            name = f.attr
            if name in ('get', 'getenv', 'expandvars'):
                pass
            else:
                continue
        elif isinstance(f, ast.Name):
            name = f.id
        if name in ('getenv', 'expandvars') and node.args and lit_has_platform(node.args[0]):
            out.append(node.lineno)
        elif name == 'get' and node.args and lit_has_platform(node.args[0]):
            out.append(node.lineno)
        elif isinstance(f, ast.Attribute) and f.attr == 'get':
            pass
    # os.environ['APPDATA'] 这种下标访问
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and lit_has_platform(node.slice):
            out.append(node.lineno)
    return sorted(set(out))


def chk_sqlite_exit(man, graph, root):
    """ARCH-004：sqlite3.connect 只许出现在唯一出口（AST 判，注释不算）。"""
    rule = next((r for r in man['invariants'] if r['id'] == 'ARCH-004'), None)
    only = rule['params']['only_in'] if rule else ['web_service/opendb.py']
    out = []
    for f in sorted(graph['modules']):
        path = os.path.join(root, f)
        if not os.path.exists(path) or any(f == o or f.endswith(o) for o in only):
            continue
        for line in _sqlite_connect_lines(read(path)):
            out.append('%s:%d 绕过 opendb 直连 sqlite3' % (f, line))
    return out


def chk_paths_exit(man, graph, root):
    """ARCH-005：平台分支只许在 paths.py（AST 判，注释里的 %APPDATA% 不算）。"""
    out = []
    for f in sorted(graph['modules']):
        if f.endswith('paths.py'):
            continue
        path = os.path.join(root, f)
        if not os.path.exists(path):
            continue
        for line in _env_platform_lines(read(path)):
            out.append('%s:%d 直接读平台环境变量，应改走 paths.*' % (f, line))
    return out


def chk_console(man, graph, root):
    """ARCH-006：可执行入口必须在**模块级**调用 console 安全函数。

    V11.135：旧判据是 `name in src` —— 函数体里写一行注释、或者定义了
    `make_console_safe` 却没调用，都会假绿。改成 AST 只看模块级调用。
    """
    rule = next((r for r in man['invariants'] if r['id'] == 'ARCH-006'), None)
    entries = rule['params']['entry_points'] if rule else []
    need = rule['params']['require_any'] if rule else ['make_console_safe', 'ensure_streams']
    wanted = {n.split('.')[-1].replace('()', '') for n in need}
    out = []
    for e in entries:
        path = os.path.join(root, e)
        if not os.path.exists(path):
            out.append('%s 不存在（manifest 记的入口已改名？）' % e)
            continue
        try:
            tree = ast.parse(read(path), filename=e)
        except SyntaxError as exc:
            out.append('%s 无法解析：%s' % (e, exc))
            continue
        called = set()
        stack = list(tree.body)
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else (
                    fn.attr if isinstance(fn, ast.Attribute) else '')
                if name in wanted:
                    called.add(name)
            stack.extend(ast.iter_child_nodes(node))
        if not called:
            out.append('%s 没有在模块级调用 console 安全之一：%s' % (e, sorted(wanted)))
    return out


def chk_route_ns(man, graph, root):
    """ARCH-009：路由必须以 /api/ 开头，且声明在允许的层。"""
    rule = next((r for r in man['invariants'] if r['id'] == 'ARCH-009'), None)
    if not rule:
        return []
    prefix = rule['params']['prefix']
    exceptions = set(rule['params'].get('exception', []))
    layers = set(rule['params']['declared_by_layers'])
    out = []
    for r in graph['routes']:
        if r['path'] in exceptions or r['path'].startswith(prefix):
            pass
        else:
            out.append('%s:%d 路由 %s 不在 %s 命名空间' % (r['file'], r['line'], r['path'], prefix))
        if r['layer'] not in layers:
            out.append('%s:%d 路由 %s 声明在 %s 层，只许 %s'
                       % (r['file'], r['line'], r['path'], r['layer'], sorted(layers)))
    return out


def chk_loader_order(man, graph, root):
    """ARCH-010：加载顺序以 index.html 为准，最后一个必须是 app.js。"""
    rule = next((r for r in man['invariants'] if r['id'] == 'ARCH-010'), None)
    if not rule:
        return []
    last_must = rule['params'].get('last_must_be', 'js/app.js')
    order = graph['frontend_load_order']
    out = []
    if not order:
        out.append('index.html 里没有解析到任何 <script src>')
    elif order[-1] != last_must:
        out.append('加载顺序最后一个是 %s，应为 %s' % (order[-1], last_must))
    html = os.path.join(root, rule['params']['source'])
    if os.path.exists(html):
        import re
        live = re.findall(r'<script[^>]+src="([^"]+)"', read(html))
        if live != order:
            out.append('codegraph 的加载顺序与 index.html 不一致（图过期）')
    return out


def chk_graph_fresh(man, graph, root):
    """ARCH-011：图过期即红 —— 重新生成必须零差异。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'build_codegraph', os.path.join(root, 'tools', 'build_codegraph.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _, live = mod.build()
    if mod.dumps(live) != mod.dumps(graph):
        a, b = graph.get('stats', {}), live.get('stats', {})
        diff = ['%s: 图 %s → 现算 %s' % (k, a.get(k), b.get(k))
                for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        return ['图与代码不一致，需重跑 tools/build_codegraph.py'] + diff
    return []


def chk_diagram_fresh(man, graph, root):
    """ARCH-013：架构图 PNG 过期即红 —— 内容指纹必须与实时重算一致。"""
    import importlib.util
    meta_path = os.path.join(root, 'architecture', 'diagram_meta.json')
    if not os.path.exists(meta_path):
        return ['architecture/diagram_meta.json 不存在，需跑 '
                'python tools/build_architecture_diagram.py']
    spec = importlib.util.spec_from_file_location(
        'build_arch_diagram', os.path.join(root, 'tools', 'build_architecture_diagram.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _, _, digest, _ = mod.build()
    with io.open(meta_path, encoding='utf-8', errors='replace') as fh:
        disk = json.load(fh)
    if disk.get('fingerprint') != digest:
        return ['架构图与代码不一致（指纹 %s… → 现算 %s…），需跑 '
                'python tools/build_architecture_diagram.py'
                % (disk.get('fingerprint', '')[:12], digest[:12])]
    return []


def chk_fetch_exit(man, graph, root):
    """ARCH-012（warn）：前端 fetch 只许在 api.js。"""
    rule = next((r for r in man['invariants'] if r['id'] == 'ARCH-012'), None)
    if not rule:
        return []
    only = rule['params'].get('only_in', ['frontend/vue_latest/js/api.js'])
    bad = sorted({x['file'] for x in graph['frontend_fetch']
                  if not any(x['file'] == o for o in only)})
    return ['%s 直连 fetch（应走 api.js 门面）' % f for f in bad]


def chk_delegated(man, graph, root):
    """ARCH-007/008/014：真执行被委托的守卫并读 rc。

    V11.135：旧实现只 `os.path.exists()`，这三条 block 规则在单跑架构守卫时
    永远 PASS（ARCH-007 恰恰是实测过静默失效的事故守卫）。
    rc=0 通过；rc=2 = 该守卫声明本机缺数据、不算失败；其它 rc 一律报红。
    """
    out = []
    for rule in man['invariants']:
        if rule['kind'] != 'delegated_guard':
            continue
        target = rule['params'].get('delegate_to')
        if not target:
            out.append('%s 没有 delegate_to' % rule['id'])
            continue
        path = os.path.join(root, target)
        if not os.path.exists(path):
            out.append('%s 委托给 %s，但该文件不存在' % (rule['id'], target))
            continue
        try:
            proc = subprocess.run(
                [sys.executable, path], cwd=root,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=300,
            )
        except subprocess.TimeoutExpired:
            out.append('%s 委托守卫 %s 超时（300s）' % (rule['id'], target))
            continue
        except OSError as exc:
            out.append('%s 委托守卫 %s 无法执行：%s' % (rule['id'], target, exc))
            continue
        if proc.returncode not in (0, 2):
            tail = (proc.stdout or b'').decode('utf-8', 'replace').strip().splitlines()[-3:]
            out.append('%s 委托守卫 %s rc=%d：%s'
                       % (rule['id'], target, proc.returncode, ' | '.join(tail)))
    return out


CHECKS = [
    ('ARCH-002', 'layer_coverage', 'block', chk_layer_coverage),
    ('ARCH-001', 'layer_edge', 'block', chk_layer_edges),
    ('ARCH-003', 'legacy_isolation', 'block', chk_legacy),
    ('ARCH-004', 'unique_exit:sqlite', 'block', chk_sqlite_exit),
    ('ARCH-005', 'unique_exit:paths', 'block', chk_paths_exit),
    ('ARCH-006', 'entry_console', 'block', chk_console),
    ('ARCH-009', 'route_namespace', 'block', chk_route_ns),
    ('ARCH-010', 'loader_order', 'block', chk_loader_order),
    ('ARCH-011', 'graph_freshness', 'block', chk_graph_fresh),
    ('ARCH-013', 'diagram_freshness', 'block', chk_diagram_fresh),
    ('ARCH-012', 'unique_exit:fetch', 'warn', chk_fetch_exit),
    ('ARCH-007/008/014', 'delegated_guard', 'block', chk_delegated),
]


# ------------------------------------------------------------------ 自证

def selftest(man):
    """对每条规则造一个违规样本，必须变红。造不出来的，就是这条规则没在测事实。"""
    import copy
    import tempfile

    base_graph = {
        'modules': {'web_service/opendb.py': {'layer': 'infra', 'imports': []}},
        'import_edges': [],
        'routes': [],
        'frontend_load_order': [],
        'frontend_modules': [],
        'frontend_fetch': [],
        'stats': {},
    }

    # 一个只含「坏样本」的假仓库，专门喂给读源码的那几条规则
    tmp = tempfile.mkdtemp(prefix='archprobe_')
    os.makedirs(os.path.join(tmp, 'web_service'), exist_ok=True)
    os.makedirs(os.path.join(tmp, 'frontend', 'vue_latest', 'js'), exist_ok=True)
    fixtures = {
        'web_service/web_api.py': 'import archive.old\n',                      # ARCH-003 / 006
        'web_service/坏出口.py': 'import sqlite3\nc = sqlite3.connect("x.db")\n',  # ARCH-004
        'web_service/坏路径.py': 'import os\np = os.environ["APPDATA"]\n',      # ARCH-005
        'frontend/vue_latest/index.html': '<script src="js/x.js"></script>\n',  # ARCH-010
    }
    for name, body in fixtures.items():
        with io.open(os.path.join(tmp, name.replace('/', os.sep)), 'w', encoding='utf-8') as fh:
            fh.write(body)
    probe_graph = dict(base_graph)
    probe_graph.update({
        'modules': {'web_service/web_api.py': {'layer': 'service_entry', 'imports': []},
                    'web_service/坏出口.py': {'layer': 'infra', 'imports': []},
                    'web_service/坏路径.py': {'layer': 'infra', 'imports': []}},
        'frontend_load_order': ['js/x.js'],
    })

    def synth(rule):
        """返回 (违规样本图, root)，专门针对某条规则的合成样本。"""
        g = copy.deepcopy(base_graph)
        if rule == 'ARCH-002':
            g['modules']['web_service/没归层.py'] = {'layer': None, 'imports': []}
        elif rule == 'ARCH-001':
            g['import_edges'].append(['web_service/opendb.py', 'web_service/web_api.py'])
        elif rule == 'ARCH-009':
            g['routes'].append({'path': '/nope', 'methods': ['GET'], 'handler': 'x',
                                'file': 'web_service/web_api.py', 'line': 1,
                                'layer': 'service_entry'})
        elif rule == 'ARCH-010':
            g['frontend_load_order'] = ['js/app.js', 'js/x.js']
        elif rule == 'ARCH-012':
            g['frontend_fetch'].append({'file': 'frontend/vue_latest/js/坏模块.js',
                                        'target': '/api/ask', 'dynamic': False})
        elif rule == 'ARCH-011':
            g['stats'] = {'py_modules': 99999}
        return g

    fn_of = {c[0]: c[3] for c in CHECKS}

    cases = []
    for rid, label, root in (
            ('ARCH-002', '把一个模块标成未归层', ROOT),
            ('ARCH-001', '造一条 infra → service_entry 的边', ROOT),
            ('ARCH-009', '造一条不在 /api/ 下的路由', ROOT),
            ('ARCH-010', '把 app.js 挪到倒数第二', ROOT),
            ('ARCH-012', '让一个模块直连 fetch', ROOT),
            ('ARCH-011', '把图里的统计数字改错', ROOT)):
        cases.append((rid, label, fn_of[rid], synth(rid), root))

    for rid, label, fn in (
            ('ARCH-003', '源码：import archive.old', chk_legacy),
            ('ARCH-004', '源码：直连 sqlite3', chk_sqlite_exit),
            ('ARCH-005', '源码：读 APPDATA', chk_paths_exit),
            ('ARCH-006', '源码：入口没有 console 安全', chk_console)):
        cases.append((rid, label, fn, probe_graph, tmp))

    # ARCH-013 读的是 ROOT 下的真实 meta 文件，无法用假 root 隔离；
    # 做法：临时把磁盘 fingerprint 改成坏值 → 检测应变红 → 恢复原值。
    meta_path = os.path.join(ROOT, 'architecture', 'diagram_meta.json')
    cases.append(('ARCH-013', '篡改架构图指纹', chk_diagram_fresh, {}, ROOT))
    # 在真正执行前，把坏指纹写进 meta（由下方的临时篡改逻辑处理）

    fails, checked = [], 0
    for rid, label, fn, graph, root in cases:
        tampered = False
        if rid == 'ARCH-013':
            if os.path.exists(meta_path):
                with io.open(meta_path, encoding='utf-8') as fh:
                    orig = fh.read()
                try:
                    data = json.loads(orig)
                    data['fingerprint'] = 'deadbeef' * 8
                    with io.open(meta_path, 'w', encoding='utf-8', newline='\n') as fh:
                        fh.write(json.dumps(data, ensure_ascii=False))
                    tampered = True
                except Exception:
                    tampered = False
        try:
            out = fn(man, graph, root)
        except Exception as exc:
            fails.append('%s %s：执行异常 %r' % (rid, label, exc))
            if tampered:
                with io.open(meta_path, 'w', encoding='utf-8', newline='\n') as fh:
                    fh.write(orig)
            continue
        if tampered:
            # 恢复原值
            with io.open(meta_path, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(orig)
        checked += 1
        if not out:
            fails.append('%s %s：样本没被判红（假绿）' % (rid, label))

    print('自证：%d 条样本，%d 条未变红' % (checked, len(fails)))
    for f in fails:
        print('  FAIL  ' + f)
    return 0 if not fails else 1


# ------------------------------------------------------------------ 主流程

def main(argv=None):
    make_console_safe()
    ap = argparse.ArgumentParser(description='复算架构不变量')
    ap.add_argument('--selftest', action='store_true', help='造违规样本，证明规则会响')
    ap.add_argument('--list', action='store_true', help='列出规则清单')
    ap.add_argument('--strict', action='store_true', help='warn 也算失败')
    args = ap.parse_args(argv)

    man = json.loads(read(MANIFEST))

    if args.list:
        for rid, kind, sev, _ in CHECKS:
            print('%-14s %-22s %s' % (rid, kind, sev))
        return 0
    if args.selftest:
        return selftest(man)

    graph = json.loads(read(GRAPH))
    total_bad, total_warn = 0, 0
    print('%-14s %-24s %s' % ('规则', '判据', '结果'))
    print('-' * 78)
    for rid, kind, sev, fn in CHECKS:
        try:
            out = fn(man, graph, ROOT)
        except Exception as exc:
            print('%-14s %-24s ERROR %s' % (rid, kind, exc))
            total_bad += 1
            continue
        if not out:
            print('%-14s %-24s PASS' % (rid, kind))
        elif sev == 'warn':
            total_warn += len(out)
            print('%-14s %-24s WARN %d 处' % (rid, kind, len(out)))
            for item in out[:6]:
                print('      · ' + item)
        else:
            total_bad += len(out)
            print('%-14s %-24s FAIL %d 处' % (rid, kind, len(out)))
            for item in out[:12]:
                print('      · ' + item)

    print('-' * 78)
    print('block 违规 %d 处 / warn %d 处' % (total_bad, total_warn))
    if total_bad:
        print('修复提示见 manifest.json 各条 invariant 的 fix.hint')
        return 1
    if args.strict and total_warn:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
