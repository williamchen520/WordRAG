# -*- coding: utf-8 -*-
"""从前端代码提取架构事实，生成 architecture/frontend_codegraph.json。

定位（与后端 tools/build_codegraph.py 完全同构，不许混）：
    frontend_manifest.json          人写的**意图**：前端分层、允许的边、唯一出口、债务
    frontend_codegraph.json         机器算出的**事实**：模块形态、全局符号依赖、ctx 契约、fetch
    tests/check_frontend_architecture.py  比对两者，不一致即红

为什么后端 codegraph.json 已经带了 frontend_load_order / frontend_modules /
frontend_fetch，还要单独一份前端码图：

    后端 codegraph 只把前端当「HTTP 消费方」看 —— factory 列表 + /api fetch 点 + 加载
    顺序，够 ARCH-010 / ARCH-012 用。但前端的**内部结构**（30 个 JS 模块之间怎么
    耦合、哪些文件级全局符号被谁引用、ctx 上帝对象的事实表面）它不碰。前端模块
    之间有第二种、第三种依赖形态，是后端 import 边这套抽象覆盖不到的：

      形态 A   ctx 键依赖      模块工厂间，经 ctx 读别人导出的键
      形态 B   文件级全局符号   constants.js / utils.js / api.js / radial-*.js 这类
                               非工厂文件，用顶层 `var X` 暴露，别的模块直接裸调用
      形态 C   HTTP fetch       经 api.js 门面（或有债：直连 /api）

    这三者正交，任何一套漂移都是真实的架构事故（已实测：switchTab 改名全绿；utils
    函数缩进包裹后其实仍是全局 var，被 7 个文件裸调用）。

设计约束（沿用后端踩过的三条坑）：

1. **图里不许有时间戳。** 否则「重新生成必须零差异」这条判据会变成每天必红。
2. **顺序必须确定。** 所有列表/字典排序、不写生成时间 —— 同一份代码两次生成必须
   逐字节相同，否则「零差异」判据本身失效。
3. **只记事实，不判断。** 这里不算违规；违规由 check_frontend_architecture.py 按
   frontend_manifest.json 判。

单一实现原则：ctx 契约的分析逻辑**不复制**，import tests.measure_ctx_surface，
同一件事只许一份实现（后端 check_ctx_contract.py 也是这么 import 的）。

用法：
    python tools/build_frontend_codegraph.py              # 生成并写盘
    python tools/build_frontend_codegraph.py --check      # 只比对，不一致退出 1
    python tools/build_frontend_codegraph.py --report     # 打印体量与可疑点
"""

import argparse
import io
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))  # 复用 measure_ctx_surface

from web_service.console_io import make_console_safe  # noqa: E402
import measure_ctx_surface as M  # noqa: E402

MANIFEST = os.path.join(ROOT, 'architecture', 'frontend_manifest.json')
GRAPH = os.path.join(ROOT, 'architecture', 'frontend_codegraph.json')
FE_HTML = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
FE_JS_DIR = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')

GRAPH_VERSION = 1

# 顶层 `var 名字`（文件级全局符号的「导出」面）。只认行首（0 缩进）的 var，
# 避免把工厂内部缩进的局部 var 算成全局 —— 但注意：utils.js 的约定是「缩进包裹、
# 实际仍是全局」，这是个已知例外（见 _GLOBAL_STYLE 处理）。
_VAR_DECL_RE = re.compile(r'^var\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?:=|;|\n)', re.M)

# 文件级全局符号的引用：整词 \bname\b，跨文件才算依赖。
def _word_re(name):
    return re.compile(r'\b' + re.escape(name) + r'\b')


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def _strip_noise(src):
    """复用 measure_ctx_surface 的去噪（注释换空格，字符串保留）。"""
    return M.strip_noise(src)


# ---------------------------------------------------------------- 模块形态

def classify_module(name, src):
    """把每个 JS 文件分进一个形态桶，桶名即前端分层的归属依据。

    形态（frontend_manifest.json 的 layers 会引用这些桶名）：
        app           app.js —— 唯一装配点，var ctx 上帝对象
        facade        api.js —— 唯一 HTTP 门面
        constants     constants.js —— 文件级常量
        globals       utils.js / radial-layout.js / radial-categories.js / family-tree.js —— 文件级全局函数
        composable    use-*.js —— setup 领域状态工厂（V11.136）
        factory       window.create<Name>Module(ctx) 工厂模块
    """
    if name == 'app.js':
        return 'app'
    if name == 'api.js':
        return 'facade'
    if name == 'constants.js':
        return 'constants'
    if name in ('utils.js', 'radial-layout.js', 'radial-categories.js', 'family-tree.js'):
        return 'globals'
    if name.startswith('use-') and re.search(r'window\.create[A-Za-z0-9_]*\s*=\s*function', src):
        return 'composable'
    if re.search(r'window\.create[A-Za-z0-9_]*Module\s*=\s*(?:function|\()', src):
        return 'factory'
    # 兜底：既不是已知全局库、也不是工厂 —— 需要人归类（守卫会判红）
    return 'unknown'


# ---------------------------------------------------------------- 全局符号依赖（形态 B）

# 允许作为「文件级全局符号提供方」的形态桶。factory 模块与 app.js 的顶层 var 是
# 它们的私有实现（如 app.js 的 `var computed = Vue.computed`、factory 里的局部绑定），
# 不该被当成跨文件的公共全局 API —— 否则 Vue 的 computed 会被 12 个文件误判成依赖。
# 与 frontend_manifest.json 的 edges.forbidden「文件级全局符号只许来自
# constants/globals/facade」互为表里：这里定义提供方，那边判依赖方向。
_GLOBAL_PROVIDER_KINDS = {'constants', 'globals', 'facade'}


def collect_global_symbols(files, modules):
    """文件级全局符号的「导出」与「引用」，跨文件匹配成依赖边。

    导出：仅限 kinds ∈ _GLOBAL_PROVIDER_KINDS 的基础库文件（constants/globals/facade）。
    行首 `var name`（0 缩进）。utils.js 例外 —— 它的函数带缩进，但脚本顶层执行仍是
    全局 var（真实被 7 个文件裸调用），所以对 utils.js 额外按 `var name = function`
    捞裸函数名。这个例外写死在代码里，因为它是既成事实，不是要推广的模式。

    引用：去噪后源码里的整词 `name`，且引用方 ≠ 定义方。字符串字面量仍会命中
    （上限口径，与 measure_ctx_surface 一致）。
    """
    decls = {}      # file -> [names]（只含基础库提供方）
    for f in files:
        if modules[f]['kind'] not in _GLOBAL_PROVIDER_KINDS:
            continue
        src = read(os.path.join(FE_JS_DIR, f))
        names = _VAR_DECL_RE.findall(src)
        if f == 'utils.js':
            # 缩进包裹但仍是全局：从去噪后的源码里捞「var name = function」形式的函数名。
            extra = re.findall(r'\bvar\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*function\b',
                               _strip_noise(src))
            names = sorted(set(names + extra))
        decls[f] = sorted(set(names))

    # owner: name -> set(files)（定义方）
    owner = {}
    for f, names in decls.items():
        for nm in names:
            owner.setdefault(nm, set()).add(f)

    # 引用：每个文件去噪后整词命中，跨文件成边
    deps = {}       # consumer -> {name: [provider files]}
    for f in files:
        src = _strip_noise(read(os.path.join(FE_JS_DIR, f)))
        edges = {}
        for nm, providers in sorted(owner.items()):
            if f in providers:
                continue  # 定义方自己不算依赖
            if _word_re(nm).search(src):
                edges[nm] = sorted(providers)
        if edges:
            deps[f] = edges
    return decls, deps


# ---------------------------------------------------------------- fetch（形态 C）

def collect_fetch(files):
    """/api 直连点。与后端 build_codegraph.scan_frontend 同一口径。"""
    fetches = []
    for f in files:
        src = read(os.path.join(FE_JS_DIR, f))
        for m in re.finditer(r'fetch\s*\(', src):
            tail = src[m.end():m.end() + 300]
            lits = re.findall(r"'([^']*)'|\"([^\"]*)\"",
                              tail[:tail.find(')') + 1 if ')' in tail else len(tail)])
            cand = [a or b for a, b in lits]
            target = next((c for c in cand if c.startswith('/api')), None)
            if not target:
                continue
            after = tail.find("'" + target + "'")
            dynamic = False
            if after >= 0:
                rest = tail[after + len(target) + 2:].lstrip()
                dynamic = rest.startswith('+')
            fetches.append({'file': f, 'target': target, 'dynamic': dynamic})
    fetches.sort(key=lambda x: (x['file'], x['target']))
    return fetches


# ---------------------------------------------------------------- 装配

def build():
    man = json.loads(read(MANIFEST)) if os.path.exists(MANIFEST) else None
    files = sorted(f for f in os.listdir(FE_JS_DIR) if f.endswith('.js'))

    # 加载顺序（index.html）
    order = []
    if os.path.exists(FE_HTML):
        for m in re.finditer(r'<script[^>]+src="([^"]+)"', read(FE_HTML)):
            order.append(m.group(1))
    order = [o for o in order if o.startswith('js/')]
    pos = {p: i for i, p in enumerate(order)}

    # 形态 + 行数
    modules = {}
    for f in files:
        src = read(os.path.join(FE_JS_DIR, f))
        modules[f] = {
            'kind': classify_module(f, src),
            'lines': src.count('\n') + 1,
            'factory': (re.search(r'window\.create([A-Za-z0-9_]*)Module', src) or [None, ''])[1],
            'load_index': pos.get('js/' + f),
        }

    # 形态 B：全局符号依赖
    decls, global_deps = collect_global_symbols(files, modules)

    # 形态 A：ctx 契约（复用单一实现）
    ctx = M.analyze()
    wiring = M.wiring()
    peer = {f: dict(sorted(d.items())) for f, d in sorted(ctx['peer'].items()) if d}
    hub = {f: dict(sorted(d.items())) for f, d in sorted(ctx['hub'].items()) if d}

    # 形态 C：fetch
    fetches = collect_fetch(files)

    # 全局符号被跨文件依赖最多的排行（事实上的公共 API）
    global_popularity = {}
    for f, edges in global_deps.items():
        for nm in edges:
            global_popularity[nm] = global_popularity.get(nm, 0) + 1

    graph = {
        'graph_version': GRAPH_VERSION,
        'generator': 'tools/build_frontend_codegraph.py',
        '_note': '机器生成的事实，不许手改。过期由 tests/check_frontend_architecture.py 判红。'
                 '不含时间戳（时间戳会让「重新生成」变成唯一解法）。三种依赖形态正交：'
                 'global_deps=文件级全局符号（形态 B），ctx_contract=模块工厂间经 ctx 的依赖（形态 A），'
                 'fetch=/api 直连点（形态 C）。',
        'limits': {
            'global_deps': '只认顶层 var 声明的文件级全局符号；utils.js 例外（缩进包裹但仍是全局）'
                           '按 var name = function 捞。字符串字面量里的同名仍会命中，属上限口径。',
            'ctx_contract': '来自 tests/measure_ctx_surface.py（单一实现）。读=去噪后 ctx.name；'
                            '提供=最后一个 return { 顶层键（app.js 另加 var ctx = { 键）。',
            'fetch': '只认以 /api 开头的字符串字面量；完全动态拼接的 URL 会漏。',
            'kind': 'unknown 表示既非已知全局库也非工厂，需人在 frontend_manifest.json 归类。',
        },
        'sources': {
            'html': 'frontend/vue_latest/index.html',
            'js': 'frontend/vue_latest/js/*.js',
        },
        'modules': modules,
        'load_order': order,
        'global_declarations': {f: decls[f] for f in sorted(decls)},
        'global_deps': global_deps,
        'global_popularity': global_popularity,
        'ctx_contract': {
            'peer': peer,
            'hub': hub,
            'dangling': ctx['dangling'],
            'wiring': wiring,
            'read_total': ctx['read_total'],
            'provided_total': ctx['provided_total'],
        },
        'fetch': fetches,
        'stats': {
            'js_files': len(files),
            'factory_modules': sum(1 for m in modules.values() if m['kind'] == 'factory'),
            'global_symbols': sum(len(v) for v in decls.values()),
            'global_dep_points': sum(len(v) for v in global_deps.values()),
            'ctx_peer_points': sum(len(v) for v in peer.values()),
            'ctx_hub_points': sum(len(v) for v in hub.values()),
            'fetch_calls': len(fetches),
        },
    }
    return man, graph


def dumps(graph):
    return json.dumps(graph, ensure_ascii=False, indent=2, sort_keys=True) + '\n'


def cmd_report(man, graph):
    s = graph['stats']
    print('=== 前端事实统计 ===')
    for k, v in s.items():
        print('  %-20s %s' % (k, v))
    print('\n=== 模块形态分布 ===')
    from collections import Counter
    c = Counter(m['kind'] for m in graph['modules'].values())
    for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])):
        print('  %-12s %d' % (k, v))
    print('\n=== 被跨文件裸调用最多的全局符号（事实上的公共 API）===')
    for nm, n in sorted(graph['global_popularity'].items(), key=lambda kv: (-kv[1], kv[0]))[:15]:
        print('  %-24s %d 个文件' % (nm, n))
    print('\n=== fetch 直连（应只在 api.js）===')
    outside = sorted({x['file'] for x in graph['fetch'] if x['file'] != 'api.js'})
    print('  %d 个文件：%s' % (len(outside), ', '.join(outside) or '无'))
    if graph['ctx_contract']['dangling']:
        print('\n=== ctx 悬空读 ===')
        for d in graph['ctx_contract']['dangling']:
            print('  ' + d)
    return 0


def _diff(old, new, limit=12):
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


def main(argv=None):
    make_console_safe()
    ap = argparse.ArgumentParser(description='生成 / 校验前端架构事实图')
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
        # 用 buffer 写，保证 LF（与磁盘一致），避免 Windows 文本模式把 \n 转成 \r\n。
        sys.stdout.buffer.write(text.encode('utf-8'))
        return 0
    if args.check:
        if not os.path.exists(GRAPH):
            print('FAIL  图不存在：%s' % rel(GRAPH))
            return 1
        if read(GRAPH) == text:
            s = graph['stats']
            print('PASS  前端码图与代码一致（%d 文件 / %d 工厂 / %d 全局符号依赖点 / '
                  '%d ctx peer 点 / %d fetch）'
                  % (s['js_files'], s['factory_modules'], s['global_dep_points'],
                     s['ctx_peer_points'], s['fetch_calls']))
            return 0
        print('FAIL  前端码图已过期，与代码不一致：')
        for line in _diff(read(GRAPH), text):
            print('  ' + line)
        print('\n修复：python tools/build_frontend_codegraph.py 然后复核差异（不要手改 json）')
        return 1

    with io.open(GRAPH, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    s = graph['stats']
    print('已写入 %s' % rel(GRAPH))
    print('  %d 文件 / %d 工厂 / %d 全局符号 / %d 全局依赖点 / %d ctx peer 点 / %d fetch'
          % (s['js_files'], s['factory_modules'], s['global_symbols'],
             s['global_dep_points'], s['ctx_peer_points'], s['fetch_calls']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
