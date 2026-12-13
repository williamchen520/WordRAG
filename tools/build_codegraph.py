# -*- coding: utf-8 -*-
"""从代码提取架构事实，生成 architecture/codegraph.json。

定位（与 manifest.json 的分工，不许混）：
    manifest.json   人写的**意图**：层、允许的边、唯一出口、不变量
    codegraph.json  机器算出的**事实**：模块、import 边、路由、表读写、前端顺序
    tests/check_architecture.py  比对两者，不一致即红

三条设计约束，都是踩过的坑：

1. **图里不许有时间和行数。** 否则改一行代码图就过期，ARCH-011「图过期即红」
   会变成每天必红一次，人就会去关掉它。行数放进 `--report` 的实时输出。
2. **顺序必须确定。** 所有列表排序、键排序、不写生成时间 —— 同一份代码两次生成
   必须逐字节相同，否则「零差异」这个判据本身失效。
3. **只记事实，不判断。** 这里不算违规；违规由 check_architecture.py 按 manifest 判。
   把判断写进生成器，就等于让生成器自己说自己对。

用法：
    python tools/build_codegraph.py              # 生成并写盘
    python tools/build_codegraph.py --check      # 只比对，不一致退出 1
    python tools/build_codegraph.py --report     # 打印体量与可疑点
"""

import argparse
import ast
import io
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
sys.path.insert(0, ROOT)

from web_service.console_io import make_console_safe  # noqa: E402

MANIFEST = os.path.join(ROOT, 'architecture', 'manifest.json')
GRAPH = os.path.join(ROOT, 'architecture', 'codegraph.json')
FE_HTML = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
FE_JS_DIR = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')

GRAPH_VERSION = 1

# SQL 里 FROM 后面不可能是表名的词（只列真会撞上的，不追求完备）
_SQL_STOP = {
    'select', 'where', 'and', 'or', 'not', 'null', 'set', 'values', 'as', 'on',
    'using', 'group', 'order', 'by', 'limit', 'offset', 'union', 'all', 'distinct',
    'case', 'when', 'then', 'else', 'end', 'exists', 'in', 'is', 'like', 'glob',
    'json_each', 'json_tree', 'pragma', 'begin', 'commit', 'rollback', 'table',
}


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


# ---------------------------------------------------------------- manifest

def load_manifest():
    return json.loads(read(MANIFEST))


def build_layer_index(man):
    """返回 [(prefix, layer_id)]，按前缀长度降序 —— 最长前缀优先。"""
    pairs = []
    for layer in man['layers']:
        for prefix in layer['paths']:
            pairs.append((prefix.rstrip('/') + ('/' if prefix.endswith('/') else ''), layer['id']))
            if not prefix.endswith('/'):
                pairs.append((prefix, layer['id']))
    pairs.sort(key=lambda p: (-len(p[0]), p[0], p[1]))
    return pairs


def layer_of(path, index):
    """最长前缀匹配。同时命中两层不同 id 视为配置缺陷，返回 None 并给出候选。"""
    hits, best = [], -1
    for prefix, lid in index:
        if path == prefix or path.startswith(prefix):
            if len(prefix) > best:
                best, hits = len(prefix), [lid]
            elif len(prefix) == best and lid not in hits:
                hits.append(lid)
    return hits[0] if len(hits) == 1 else None, hits


# ---------------------------------------------------------------- modules

def collect_py_files():
    out = []
    for base in ('web_service',):
        for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, base)):
            dirnames[:] = [d for d in sorted(dirnames) if d != '__pycache__']
            for name in sorted(filenames):
                if name.endswith('.py'):
                    out.append(rel(os.path.join(dirpath, name)))
    return sorted(out)


def build_module_map(files):
    """模块名 → 仓库相对路径，用于把 import 解析成边。"""
    m = {}
    for f in files:
        stem = os.path.splitext(os.path.basename(f))[0]
        m.setdefault(stem, f)
        # web_service.ai.providers 这种全路径名
        dotted = f[:-3].replace('/', '.')
        m[dotted] = f
    return m


def resolve_import(name, level, cur_file, modmap):
    """把 import 名解析成仓库内路径；解析不到返回 None（外部包）。"""
    if level and level > 0:
        # 相对 import：以当前文件所在目录为基准
        base = os.path.dirname(cur_file)
        for _ in range(level - 1):
            base = os.path.dirname(base)
        tail = name.replace('.', '/') if name else ''
        cand = (base + '/' + tail) if tail else base
        cand = cand.rstrip('/') + '.py'
        if os.path.exists(os.path.join(ROOT, cand)):
            return cand
        return None
    if not name:
        return None
    if name in modmap:
        return modmap[name]
    head = name.split('.')[0]
    return modmap.get(head)


def scan_python(files, index, modmap):
    modules, import_edges = {}, set()
    routes, tables = [], {}
    for f in files:
        tree = ast.parse(read(os.path.join(ROOT, f)))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    t = resolve_import(a.name, 0, f, modmap)
                    if t and t != f:
                        imports.add(t)
            elif isinstance(node, ast.ImportFrom):
                t = resolve_import(node.module or '', node.level, f, modmap)
                if t and t != f:
                    imports.add(t)
                # from . import a, b
                if node.level and not node.module:
                    for a in node.names:
                        t2 = resolve_import(a.name, node.level, f, modmap)
                        if t2 and t2 != f:
                            imports.add(t2)
        lay, _ = layer_of(f, index)
        modules[f] = {'layer': lay, 'imports': sorted(imports)}
        for t in imports:
            import_edges.add((f, t))

        # ---- 路由：函数装饰器
        for node in tree.body if isinstance(tree, ast.Module) else []:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                    continue
                attr = dec.func.attr
                if attr not in ('route', 'get', 'post', 'put', 'delete', 'patch'):
                    continue
                if not dec.args:
                    continue
                first = dec.args[0]
                if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                    continue
                if attr == 'route':
                    methods = ['GET']
                    for kw in dec.keywords:
                        if kw.arg == 'methods' and isinstance(kw.value, (ast.List, ast.Tuple)):
                            methods = [e.value for e in kw.value.elts
                                       if isinstance(e, ast.Constant)]
                else:
                    methods = [attr.upper()]
                routes.append({
                    'path': first.value,
                    'methods': sorted(set(methods)),
                    'handler': node.name,
                    'file': f,
                    'line': node.lineno,
                    'layer': lay,
                })
            # ---- 表读写：函数体里的 SQL 字面量
            for sub in ast.walk(node):
                if not (isinstance(sub, ast.Constant) and isinstance(sub.value, str)):
                    continue
                sql = sub.value
                if not re.search(r'\b(SELECT|INSERT|UPDATE|DELETE)\b', sql, re.I):
                    continue
                reads, writes = sql_tables(sql)
                if reads or writes:
                    slot = tables.setdefault(f, {'reads': set(), 'writes': set()})
                    slot['reads'] |= reads
                    slot['writes'] |= writes

    tables = {k: {'reads': sorted(v['reads']), 'writes': sorted(v['writes'])}
              for k, v in tables.items()}
    return modules, sorted(import_edges), routes, tables


def sql_tables(sql):
    reads, writes = set(), set()
    for m in re.finditer(r'\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)', sql, re.I):
        t = m.group(1).lower()
        if t not in _SQL_STOP:
            reads.add(t)
    for m in re.finditer(r'\bINSERT\s+(?:OR\s+\w+\s+)?INTO\s+([A-Za-z_][A-Za-z0-9_]*)', sql, re.I):
        writes.add(m.group(1).lower())
    for m in re.finditer(r'\bUPDATE\s+([A-Za-z_][A-Za-z0-9_]*)', sql, re.I):
        t = m.group(1).lower()
        if t not in _SQL_STOP:
            writes.add(t)
    for m in re.finditer(r'\bDELETE\s+FROM\s+([A-Za-z_][A-Za-z0-9_]*)', sql, re.I):
        writes.add(m.group(1).lower())
    return reads, writes


# ---------------------------------------------------------------- frontend

def scan_frontend():
    order = []
    if os.path.exists(FE_HTML):
        for m in re.finditer(r'<script[^>]+src="([^"]+)"', read(FE_HTML)):
            order.append(m.group(1))
    modules, fetches = [], []
    seen_factories = set()
    if os.path.isdir(FE_JS_DIR):
        for name in sorted(os.listdir(FE_JS_DIR)):
            if not name.endswith('.js'):
                continue
            path = os.path.join(FE_JS_DIR, name)
            src = read(path)
            relpath = rel(path)
            # 只认**定义**（window.createXModule / createXSession = function / = (ctx) =>），
            # 不认引用：app.js 里 24 处 create*Module( 是调用，不是定义。
            # V11.136：composable 的工厂叫 createXSession，也要进图，否则架构图会漏掉状态层。
            for m in re.finditer(
                    r'window\.create([A-Za-z0-9_]*)(Module|Session)\s*=\s*(?:function|\()', src):
                kind = 'composable' if m.group(2) == 'Session' else 'module'
                key = ('create%s%s' % (m.group(1), m.group(2)), relpath)
                if key not in seen_factories:
                    seen_factories.add(key)
                    modules.append({'factory': key[0], 'file': relpath, 'kind': kind})
            for m in re.finditer(r'fetch\s*\(', src):
                tail = src[m.end():m.end() + 300]
                lits = re.findall(r"'([^']*)'|\"([^\"]*)\"", tail[:tail.find(')') + 1 if ')' in tail else len(tail)])
                cand = [a or b for a, b in lits]
                target = next((c for c in cand if c.startswith('/api')), None)
                if not target:
                    continue
                # 动态拼接：字面量后面紧跟 + 号
                after = tail.find("'" + target + "'")
                dynamic = False
                if after >= 0:
                    rest = tail[after + len(target) + 2:].lstrip()
                    dynamic = rest.startswith('+')
                fetches.append({'file': relpath, 'target': target, 'dynamic': dynamic})
    modules.sort(key=lambda x: (x['file'], x['factory']))
    fetches.sort(key=lambda x: (x['file'], x['target']))
    return order, modules, fetches


# ---------------------------------------------------------------- assemble

def build():
    man = load_manifest()
    index = build_layer_index(man)
    files = collect_py_files()
    modmap = build_module_map(files)
    modules, edges, routes, tables = scan_python(files, index, modmap)
    order, fe_modules, fe_fetch = scan_frontend()

    unlayered = sorted(f for f, v in modules.items() if v['layer'] is None)
    route_paths = sorted({r['path'] for r in routes})
    owners = {}
    for r in routes:
        owners.setdefault(r['path'], set()).add(r['file'])
    writers = {}
    for f, v in tables.items():
        for t in v['writes']:
            writers.setdefault(t, set()).add(f)

    graph = {
        'graph_version': GRAPH_VERSION,
        'generator': 'tools/build_codegraph.py',
        '_note': '机器生成的事实，不许手改。过期由 tests/check_architecture.py 的 ARCH-011 判红。'
                 '不含时间戳（时间戳会让「重新生成」变成唯一解法），但**含行号** ——'
                 '行号是 ARCH-001 违规定位用的（`file:line`）。代价要说清楚：**任何让行号位移的'
                 '编辑都会让图过期**（加一个空行也算），所以这条门禁的跑法是「提交前重生成 + 复核差异」，'
                 '不是「每敲一行都要绿」。P2 实测过：删掉 3 个空行 → 6 处 line 差异 → 判红。',
        'limits': {
            'tables': '只统计字面量 SQL 里的表名；f-string 拼出来的表名、'
                      '以及经变量拼装的语句会漏。所以 tables 是下界，不是全集 —— '
                      '判「某表被谁写」时不要拿它当完整证据。',
            'imports': '只解析仓库内 web_service/ 下的目标；外部包不计边。',
            'frontend': 'factory 只认 window.createXModule = function 形式；'
                        'fetch 只认以 /api 开头的字符串字面量，完全动态拼接的 URL 会漏。',
        },
        'sources': {
            'python': 'web_service/**/*.py',
            'frontend_load_order': 'frontend/vue_latest/index.html',
            'frontend_js': 'frontend/vue_latest/js/*.js',
        },
        'modules': modules,
        'import_edges': [list(e) for e in edges],
        'routes': sorted(routes, key=lambda r: (r['path'], r['file'], r['line'])),
        'route_paths': route_paths,
        'route_owners': {k: sorted(v) for k, v in sorted(owners.items())},
        'tables': tables,
        'table_writers': {k: sorted(v) for k, v in sorted(writers.items())},
        'unlayered': unlayered,
        'frontend_load_order': order,
        'frontend_modules': fe_modules,
        'frontend_fetch': fe_fetch,
        'stats': {
            'py_modules': len(modules),
            'import_edges': len(edges),
            'route_declarations': len(routes),
            'unique_route_paths': len(route_paths),
            'tables_touched': len({t for v in tables.values() for t in v['reads'] + v['writes']}),
            'frontend_modules': len(fe_modules),
            'frontend_composables': sum(1 for m in fe_modules if m.get('kind') == 'composable'),
            'frontend_fetch_calls': len(fe_fetch),
        },
    }
    return man, graph


def dumps(graph):
    return json.dumps(graph, ensure_ascii=False, indent=2, sort_keys=True) + '\n'


def cmd_report(man, graph):
    print('=== 事实统计 ===')
    for k, v in graph['stats'].items():
        print('  %-24s %s' % (k, v))
    print('\n=== 各层模块数 ===')
    counts = {}
    for f, v in graph['modules'].items():
        counts[v['layer'] or '(未归层)'] = counts.get(v['layer'] or '(未归层)', 0) + 1
    for k in sorted(counts, key=lambda x: (-counts[x], x)):
        print('  %-16s %d' % (k, counts[k]))
    print('\n=== 单文件体量（>500 行标 ⚠，>1000 行标 ✗）===')
    rows = []
    for f in graph['modules']:
        with io.open(os.path.join(ROOT, f), encoding='utf-8', errors='replace') as fh:
            n = sum(1 for _ in fh)
        rows.append((n, f))
    for n, f in sorted(rows, reverse=True)[:12]:
        mark = '✗' if n > 1000 else ('⚠' if n > 500 else ' ')
        print('  %s %5d  %s' % (mark, n, f))
    print('\n=== 同一张表被多个模块写（可能是「每个蓝图只碰自己的库」被破坏）===')
    multi = {k: v for k, v in graph['table_writers'].items() if len(v) > 1}
    if multi:
        for k, v in sorted(multi.items()):
            print('  %-24s %s' % (k, ', '.join(v)))
    else:
        print('  无')
    print('\n=== 前端直连 fetch（应只在 api.js）===')
    outside = sorted({x['file'] for x in graph['frontend_fetch']
                      if not x['file'].endswith('js/api.js')})
    print('  %d 个文件：%s' % (len(outside), ', '.join(os.path.basename(p) for p in outside) or '无'))
    if graph['unlayered']:
        print('\n=== 未归层 ===')
        for f in graph['unlayered']:
            print('  ' + f)
    return 0


def main(argv=None):
    make_console_safe()
    ap = argparse.ArgumentParser(description='生成 / 校验架构事实图')
    ap.add_argument('--check', action='store_true', help='与磁盘上的图比对，有差异退出 1')
    ap.add_argument('--report', action='store_true', help='打印体量与可疑点（不写盘）')
    ap.add_argument('--stdout', action='store_true', help='只打印，不写盘')
    args = ap.parse_args(argv)

    man, graph = build()
    text = dumps(graph)

    if args.report:
        cmd_report(man, graph)
        return 0
    if args.stdout:
        sys.stdout.write(text)
        return 0
    if args.check:
        if not os.path.exists(GRAPH):
            print('FAIL  图不存在：%s' % rel(GRAPH))
            return 1
        disk = read(GRAPH)
        if disk == text:
            s = graph['stats']
            print('PASS  图与代码一致（%d 模块 / %d 边 / %d 路由 / %d 唯一路径）'
                  % (s['py_modules'], s['import_edges'], s['route_declarations'],
                     s['unique_route_paths']))
            return 0
        print('FAIL  图已过期，与代码不一致：')
        for line in _diff(read(GRAPH), text):
            print('  ' + line)
        print('\n修复：python tools/build_codegraph.py 然后复核差异（不要手改 json）')
        return 1

    with io.open(GRAPH, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    s = graph['stats']
    print('已写入 %s' % rel(GRAPH))
    print('  %d 模块 / %d import 边 / %d 路由声明 / %d 唯一路径 / %d 前端模块 / %d 前端 fetch'
          % (s['py_modules'], s['import_edges'], s['route_declarations'],
             s['unique_route_paths'], s['frontend_modules'], s['frontend_fetch_calls']))
    if graph['unlayered']:
        print('  ⚠ 未归层 %d 个：%s' % (len(graph['unlayered']), ', '.join(graph['unlayered'])))
    return 0


def _diff(old, new, limit=12):
    """给出「新增/删除的键路径」，比逐行 diff 更适合 JSON。"""
    import difflib
    a, b = old.splitlines(), new.splitlines()
    out = []
    for line in difflib.unified_diff(a, b, 'disk', 'code', lineterm='', n=0):
        if line.startswith(('---', '+++', '@@')):
            continue
        if len(out) >= limit:
            out.append('…')
            break
        out.append(line)
    return out or ['（内容不同但行级无差异，可能是键顺序）']


if __name__ == '__main__':
    sys.exit(main())
