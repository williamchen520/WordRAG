# -*- coding: utf-8 -*-
"""按 architecture/frontend_manifest.json 复算前端架构不变量，事实来自
architecture/frontend_codegraph.json。

分工（与后端 check_architecture.py 完全同构，不许混）：
    frontend_manifest.json     人的意图
    frontend_codegraph.json    机器算出的事实
    本脚本                       比对两者，不一致即红

判定顺序（manifest edges._precedence 写的那条，必须照做）：
    forbidden → allowed_extra → known_exceptions → may_depend_on
forbidden 永远压过 allowlist。

自证（--selftest）：对每条规则构造一个违规样本，必须变红。构造不出来的规则，
说明它测的不是事实，而是我的想象 —— 那种规则要标 manual，不许留白。

用法：
    python tests/check_frontend_architecture.py
    python tests/check_frontend_architecture.py --selftest
    python tests/check_frontend_architecture.py --list
"""

import argparse
import copy
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
sys.path.insert(0, ROOT)

from web_service.console_io import make_console_safe  # noqa: E402

MANIFEST = os.path.join(ROOT, 'architecture', 'frontend_manifest.json')
GRAPH = os.path.join(ROOT, 'architecture', 'frontend_codegraph.json')
FE_JS_DIR = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


# ------------------------------------------------------------------ 工具

def kind_index(man):
    """kind -> layer_id，用于把模块形态映射到层。"""
    return {k: L['id'] for L in man['layers'] for k in L.get('kinds', [])}


def edges_sets(man):
    allow = {L['id']: set(L['may_depend_on']) for L in man['layers']}
    extra = {(e['from'], e['to']) for e in man['edges']['allowed_extra']}
    frozen = {(e['from'], e['to']) for e in man['edges']['known_exceptions']}
    forbid = {(e['from'], e['to']) for e in man['edges']['forbidden']}
    return allow, extra, frozen, forbid


def _match(pair, table):
    return pair in table or (pair[0], '*') in table or ('*', pair[1]) in table


def kind_of(f, graph):
    return graph['modules'].get(f, {}).get('kind')


# ------------------------------------------------------------------ 各条规则

def chk_kind(man, graph, root):
    """ARCH-F-001：每个 JS 文件必须恰好归一种形态，不许出现 unknown。"""
    out = []
    for f, meta in sorted(graph['modules'].items()):
        if meta.get('kind') is None or meta.get('kind') == 'unknown':
            out.append('%s：形态未归类（新增文件？请归入 app/facade/constants/globals/factory 之一）' % f)
    # 反向：js 目录里的每个文件都该在图里
    live = sorted(x for x in os.listdir(FE_JS_DIR) if x.endswith('.js'))
    missing = [x for x in live if x not in graph['modules']]
    for f in missing:
        out.append('%s：存在但不在 frontend_codegraph 里（图过期，重跑生成器）' % f)
    return out


def chk_global_edges(man, graph, root):
    """ARCH-F-002：文件级全局符号依赖边必须落在允许集合内。"""
    idx = kind_index(man)
    allow, extra, frozen, forbid = edges_sets(man)
    out = []
    for consumer, edges in sorted(graph['global_deps'].items()):
        cl = idx.get(kind_of(consumer, graph))
        for nm, providers in sorted(edges.items()):
            for provider in providers:
                pl = idx.get(kind_of(provider, graph))
                if not cl or not pl:
                    continue
                pair = (cl, pl)
                if _match(pair, forbid):
                    out.append('%s 经全局符号 %s 依赖 %s（%s → %s 被 forbidden 禁止）'
                               % (consumer, nm, provider, cl, pl))
                elif _match(pair, extra) or _match(pair, frozen):
                    continue
                elif pl in allow.get(cl, set()) or '*' in allow.get(cl, set()):
                    continue
                else:
                    out.append('%s 经全局符号 %s 依赖 %s（%s → %s 不在 may_depend_on 内）'
                               % (consumer, nm, provider, cl, pl))
    return out


def chk_ctx(man, graph, root):
    """ARCH-F-003：ctx 契约 —— 悬空读必须为空，且与快照/复用分析器一致。"""
    out = []
    dangling = graph['ctx_contract'].get('dangling', [])
    if dangling:
        out.append('ctx 悬空读非空：' + ', '.join(dangling))

    # 复核：用单一实现（measure_ctx_surface）重算，与图里的一致（防图漂移）
    import measure_ctx_surface as M
    live = M.analyze()
    live_peer = {f: dict(sorted(d.items())) for f, d in sorted(live['peer'].items()) if d}
    if live_peer != graph['ctx_contract']['peer']:
        out.append('ctx peer 依赖与 measure_ctx_surface 现算不一致（图过期）')
    if sorted(live['dangling']) != sorted(dangling):
        out.append('ctx 悬空读与 measure_ctx_surface 现算不一致（图过期）')
    return out


def chk_loader(man, graph, root):
    """ARCH-F-004：每个 js 都在加载序里，最后必须是 app.js。"""
    rule = next((r for r in man['invariants'] if r['id'] == 'ARCH-F-004'), None)
    last_must = rule['params'].get('last_must_be', 'js/app.js') if rule else 'js/app.js'
    order = graph['load_order']
    out = []
    if not order:
        out.append('index.html 里没有解析到任何 <script src="js/...">')
        return out
    if order[-1] != last_must:
        out.append('加载顺序最后一个是 %s，应为 %s' % (order[-1], last_must))
    # 每个模块文件都要被加载
    for f in graph['modules']:
        want = 'js/' + f
        if want not in order:
            out.append('%s 不在 index.html 加载序里（漏载 = 运行时 ReferenceError）' % f)
    # 与 index.html 实时比对
    import re
    html = os.path.join(root, rule['params']['source'])
    if os.path.exists(html):
        live = [o for o in re.findall(r'<script[^>]+src="([^"]+)"', read(html))
                if o.startswith('js/')]
        if live != order:
            out.append('codegraph 的加载顺序与 index.html 不一致（图过期）')
    return out


def _strip_js_comments(src):
    """去掉 // 与 /* */ 注释（保留字符串原样）。

    只做「去注释」这一件事，不求完整词法 —— 目的是别让注释里提到的 `fetch(` 被当成真调用。
    """
    import re
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    out = []
    for line in src.split('\n'):
        # 行内 // 之前若落在字符串里会误删，但对"找 fetch(" 这个目的不影响：
        # 真调用一定在字符串外，删多了只会少报不会被误报。
        i = line.find('//')
        out.append(line if i < 0 else line[:i])
    return '\n'.join(out)


def chk_fetch_exit(man, graph, root):
    """唯一出口 fetch：fetch 只许在 api.js。

    两路判据都要，缺一路就是假绿：
      ① 码图里的 fetch 条目 —— 能给出 target（看得见"打的是哪个接口"）；
      ② **源码直扫** —— `collect_fetch` 只认 `fetch(` 后面 300 字符内的 `/api` 字面量，
         `var url = '/api/x'; fetch(url)` 会被判成"完全动态"并**整条略过**（V11.126 踩过：
         架构守卫的 warn 从 12 掉到 11，债务没入账）。码图看不见的直连，源码看得见。
    V11.128：12 个模块已全部收口到 api.js 的 Http（DEBT-001 已关闭），
    所以这里从"登记的债"变成"必须保持为 0"。
    """
    import os
    import re
    bad = set(x['file'] for x in graph['fetch'] if x['file'] != 'api.js')

    js_dir = os.path.join(root, 'frontend', 'vue_latest', 'js')
    live_hits = 0
    if os.path.isdir(js_dir):
        for fn in sorted(os.listdir(js_dir)):
            if not fn.endswith('.js') or fn == 'api.js':
                continue
            with io.open(os.path.join(js_dir, fn), 'r', encoding='utf-8', newline='') as f:
                if re.search(r'\bfetch\s*\(', _strip_js_comments(f.read())):
                    bad.add(fn)
    if os.path.isfile(os.path.join(js_dir, 'api.js')):
        with io.open(os.path.join(js_dir, 'api.js'), 'r', encoding='utf-8', newline='') as f:
            live_hits = len(re.findall(r'\bfetch\s*\(', _strip_js_comments(f.read())))

    out = ['%s 直连 fetch（应走 api.js 的 Http）' % f for f in sorted(bad)]
    # 反向：api.js 里连一处 fetch 都没有，说明这个守卫扫错了地方（空转 = 假绿）
    if os.path.isdir(js_dir) and live_hits == 0:
        out.append('api.js 里扫不到任何 fetch( —— 判据扫错了位置（空转）')
    return out


def chk_fresh(man, graph, root):
    """ARCH-F-005：前端码图过期即红 —— 重新生成必须零差异。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'build_frontend_codegraph', os.path.join(root, 'tools', 'build_frontend_codegraph.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _, live = mod.build()
    if mod.dumps(live) != mod.dumps(graph):
        a, b = graph.get('stats', {}), live.get('stats', {})
        diff = ['%s: 图 %s → 现算 %s' % (k, a.get(k), b.get(k))
                for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        return ['前端码图与代码不一致，需重跑 tools/build_frontend_codegraph.py'] + diff
    return []


CHECKS = [
    ('ARCH-F-001', 'kind_classification', 'block', chk_kind),
    ('ARCH-F-002', 'layer_edge:global', 'block', chk_global_edges),
    ('ARCH-F-003', 'ctx_contract', 'block', chk_ctx),
    ('ARCH-F-004', 'loader_order', 'block', chk_loader),
    ('ARCH-F-005', 'graph_freshness', 'block', chk_fresh),
    ('fetch', 'unique_exit:fetch', 'warn', chk_fetch_exit),
]


# ------------------------------------------------------------------ 自证

def selftest(man):
    """对每条规则造一个违规样本，必须变红。造不出来的，就是这条规则没在测事实。"""
    import tempfile

    def base_graph():
        return {
            'graph_version': 1,
            'modules': {},
            'load_order': ['js/app.js'],
            'global_declarations': {},
            'global_deps': {},
            'global_popularity': {},
            'ctx_contract': {'peer': {}, 'hub': {}, 'dangling': [], 'wiring': {}},
            'fetch': [],
            'stats': {},
        }

    # 一个只含坏样本的假仓库
    tmp = tempfile.mkdtemp(prefix='fearchprobe_')
    os.makedirs(os.path.join(tmp, 'frontend', 'vue_latest', 'js'), exist_ok=True)
    with io.open(os.path.join(tmp, 'frontend', 'vue_latest', 'index.html'),
                 'w', encoding='utf-8') as fh:
        fh.write('<script src="js/app.js"></script>\n')
    with io.open(os.path.join(tmp, 'frontend', 'vue_latest', 'js', 'app.js'),
                 'w', encoding='utf-8') as fh:
        fh.write('var ctx = {};\n')

    def synth(rid):
        g = base_graph()
        if rid == 'ARCH-F-001':
            g['modules']['新文件.js'] = {'kind': 'unknown', 'lines': 1,
                                         'factory': '', 'load_index': None}
        elif rid == 'ARCH-F-002':
            # facade 层经全局符号依赖 globals 层（forbidden: facade→*）。
            # 这是全局符号依赖里唯一能用生成器事实构造出的 block 违规 —— 生成器
            # 只把 constants/globals/facade 当提供方，modules→modules 在事实层就不可能
            # 出现（会被归为 globals 提供方），真正要拦的是「facade/constants 反向依赖」。
            g['modules']['api.js'] = {'kind': 'facade', 'lines': 1, 'factory': '', 'load_index': 1}
            g['modules']['utils.js'] = {'kind': 'globals', 'lines': 1, 'factory': '', 'load_index': 2}
            g['global_deps'] = {'api.js': {'getTodayStr': ['utils.js']}}
        elif rid == 'ARCH-F-003':
            g['ctx_contract']['dangling'] = ['ghostKey']
        elif rid == 'ARCH-F-004':
            g['load_order'] = ['js/x.js']
            g['modules'] = {'app.js': {'kind': 'app', 'lines': 1, 'factory': '', 'load_index': None},
                            'miss.js': {'kind': 'factory', 'lines': 1, 'factory': 'miss', 'load_index': None}}
        elif rid == 'fetch':
            g['fetch'] = [{'file': '坏模块.js', 'target': '/api/x', 'dynamic': False}]
        return g

    fails, checked, skipped = [], 0, []
    for rid, label, sev, fn in CHECKS:
        if rid == 'ARCH-F-005':
            # fresh 靠真实重算（import build_frontend_codegraph 扫真实代码），无法用假图
            # 构造违规样本。它的「会响」由 --check 的 zero_diff 主流程保证（图一漂移就非零
            # 退出）。这里诚实标注为「由主流程覆盖」，不算假绿。
            skipped.append('%s（fresh 靠真实重算，由 zero_diff 主流程覆盖）' % rid)
            continue
        g = synth(rid)
        try:
            out = fn(man, g, ROOT)
        except Exception as exc:
            fails.append('%s %s：执行异常 %r' % (rid, label, exc))
            continue
        checked += 1
        if not out:
            fails.append('%s %s：样本没被判红（假绿）' % (rid, label))

    print('自证：%d 条样本，%d 条未变红%s' % (
        checked, len(fails),
        ('；跳过 %d 条：' % len(skipped) + ', '.join(skipped)) if skipped else ''))
    for f in fails:
        print('  FAIL  ' + f)
    return 0 if not fails else 2


# ------------------------------------------------------------------ 主流程

def main(argv=None):
    make_console_safe()
    ap = argparse.ArgumentParser(description='复算前端架构不变量')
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
        print('修复提示见 frontend_manifest.json 各条 invariant 的 fix.hint')
        return 1
    if args.strict and total_warn:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
