# -*- coding: utf-8 -*-
"""从 architecture/codegraph.json + manifest.json 渲染分层架构图 PNG。

定位（与前两个产物分工，不许混）：
    manifest.json        人写的意图：层、允许的边、不变量、颜色、层序
    codegraph.json       机器算的事实：模块、import 边、路由、表读写
    architecture.png     本脚本用两者渲染出的**可视化**，纯派生，不含新事实
    diagram_meta.json    本脚本写的内容指纹，供过期检测（ARCH-013）

同步更新机制（跟 codegraph.json 的 ARCH-011 同一思路）：
    PNG 是二进制，无法直接 diff，所以渲染时同时写 diagram_meta.json 记录
    「我这张图是根据哪些事实 + 哪一版 manifest + 哪套渲染参数画出来的」。
    架构一变（模块/边/路由/表/stats/baseline 任一变化），重算的指纹就对不上，
    tests/check_architecture.py 的 ARCH-013 判红，提示重跑本脚本。

设计约束（照抄 codegraph 的三条）：
    1. 图里不许有「每次生成都变」的东西（时间戳、随机布局、文件 mtime）。
       spring_layout 之类跨进程不可复现（str 哈希种子），所以这里用**确定性的
       网格布局**：层按 manifest 顺序排，模块在层内按文件名排序。
    2. 输出必须确定：同一份 manifest + codegraph 两次渲染得到逐字节相同的 PNG
       （matplotlib 默认无时间戳；字体固定 SimHei）。
    3. 只可视化事实，不判断：违规仍由 check_architecture.py 判，这里照画。

用法：
    python tools/build_architecture_diagram.py            # 渲染并写 PNG + meta
    python tools/build_architecture_diagram.py --check    # 比对指纹，过期退出 1
    python tools/build_architecture_diagram.py --report   # 打印将画什么（不写盘）
"""

import argparse
import hashlib
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
sys.path.insert(0, ROOT)

from web_service.console_io import make_console_safe  # noqa: E402

MANIFEST = os.path.join(ROOT, 'architecture', 'manifest.json')
GRAPH = os.path.join(ROOT, 'architecture', 'codegraph.json')
PNG = os.path.join(ROOT, 'architecture', 'architecture.png')
META = os.path.join(ROOT, 'architecture', 'diagram_meta.json')

DIAGRAM_VERSION = 1

# 层颜色（十六进制，深色用于标题栏，浅色用于泳道底）。没写到的层用兜底灰。
LAYER_COLORS = {
    'frontend':      ('#4e9eff', '#eaf3ff'),
    'service_entry': ('#5b8def', '#eef3fd'),
    'service_domain':('#7b6ce0', '#f1effd'),
    'query_layer':   ('#2bb3a3', '#e6f8f5'),
    'ai':            ('#e08a3c', '#fdf1e6'),
    'infra':         ('#8a94a6', '#f2f4f7'),
    'build_time':    ('#c17bc0', '#f9eef9'),
    'guards':        ('#d6a72c', '#fbf4e2'),
    'legacy':        ('#9aa0aa', '#f0f1f3'),
}
_FALLBACK = ('#6c757d', '#f2f2f2')

# 层内布局：行高 / 节点高 / 列间距
NODE_H = 0.42
ROW_GAP = 0.62
COL_GAP = 0.35


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def load():
    """读 manifest + **实时重算** codegraph。

    为什么重算而不是读磁盘的 codegraph.json：架构图是 codegraph 的派生可视化，
    若直接读旧 json，当代码变了但 codegraph.json 还没重生成时，图会「假装最新」。
    重算让 PNG 与代码直接挂钩 —— 代码一变，指纹立刻变，ARCH-013 判红。
    （渲染出的图事实与 tools/build_codegraph.py 用同一套 build()，零额外维护。）
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'build_codegraph', os.path.join(ROOT, 'tools', 'build_codegraph.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    man, graph = mod.build()
    return man, graph


def fingerprint(man, graph):
    """内容指纹：只取影响「画出来长什么样」的事实 + 渲染参数。

    刻意**不含**：时间戳、绝对路径、PNG 字节数、matplotlib 版本（后两者会因
    环境不同而变，导致同一份代码在另一台机器上「假过期」）。
    刻意**含**：层清单与颜色（改了层或颜色，图必须重画）、模块集合与归属层、
    import 边、路由数、表数、stats、frontend 模块数。
    """
    layers = [(l['id'], LAYER_COLORS.get(l['id'], _FALLBACK)[0]) for l in man['layers']]
    modules = [(f, m.get('layer')) for f, m in sorted(graph['modules'].items())]
    edges = sorted(tuple(sorted(e)) for e in graph['import_edges'])
    routes = sorted((r['path'], r['file'], r['line']) for r in graph['routes'])
    tables = {f: (sorted(v['reads']), sorted(v['writes']))
              for f, v in sorted(graph['tables'].items())}
    payload = {
        'diagram_version': DIAGRAM_VERSION,
        'baseline': man.get('baseline'),
        'layers': layers,
        'modules': modules,
        'import_edges': edges,
        'routes': routes,
        'tables': tables,
        'stats': graph.get('stats', {}),
        'frontend_modules': sorted(m['file'] for m in graph.get('frontend_modules', [])),
        'frontend_load_order': graph.get('frontend_load_order', []),
    }
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')
    ).hexdigest()
    return digest, payload


def _node_label(f):
    """节点短标签：去掉 .py/.js 后缀与 __init__，只留最可读的名字。"""
    base = os.path.basename(f)
    if base == '__init__.py':
        base = os.path.basename(os.path.dirname(f)) + '/__init__'
    elif base.endswith('.py'):
        base = base[:-3]
    elif base.endswith('.js'):
        base = base[:-3]
    return base


def render(man, graph, path):
    """渲染 PNG。惰性导入 matplotlib：没装也不影响 --report / 指纹计算。"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
    from matplotlib.font_manager import FontProperties

    zh = FontProperties(family=['Microsoft YaHei', 'SimHei'])
    en = FontProperties(family=['Microsoft YaHei', 'SimHei'])

    # ---- 归层，并收集层序
    layer_order = [l['id'] for l in man['layers']]
    by_layer = {lid: [] for lid in layer_order}
    for f, meta in sorted(graph['modules'].items()):
        lid = meta.get('layer')
        if lid is None:
            lid = '(未归层)'
        by_layer.setdefault(lid, []).append(f)
    # frontend 层：py 扫描不含 js，用 frontend_modules 补（文件级去重）
    fe_files = []
    seen = set()
    for m in graph.get('frontend_modules', []):
        f = m.get('file')
        if f and f not in seen:
            seen.add(f)
            fe_files.append(f)
    by_layer.setdefault('frontend', []).extend(fe_files)
    # 未归层兜底到 layer_order 末尾
    for lid in list(by_layer):
        if lid not in layer_order:
            layer_order.append(lid)

    # ---- 层间边（聚合到层粒度，去重 + 计数）
    edge_count = {}

    def lid_of(path):
        m = graph['modules'].get(path, {})
        return m.get('layer') or '(未归层)'

    for src, dst in graph['import_edges']:
        a, b = lid_of(src), lid_of(dst)
        if a == b:
            continue
        edge_count[(a, b)] = edge_count.get((a, b), 0) + 1

    # ---- 计算画布尺寸（每层最多 8 列）
    COLS = 8
    n_rows = 0
    for lid in layer_order:
        n = len(by_layer.get(lid, []))
        n = n or 1
        import math
        n_rows += max(1, math.ceil(n / float(COLS)))
    total_h = n_rows * ROW_GAP + (len(layer_order) + 1) * 0.8 + 2.4
    fig_w = 14.0
    fig_h = max(9.0, total_h)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, fig_w)
    ax.set_ylim(0, fig_h)
    ax.axis('off')

    # 模块节点的列宽与列数（全局统一，便于跨层对齐）
    col_w = (fig_w - 1.0) / float(COLS)

    # ---- 逐层画泳道
    y_cursor = fig_h - 0.6
    layer_y = {}   # layer id -> 泳道中心 y

    for lid in layer_order:
        mods = by_layer.get(lid, [])
        head, bg = LAYER_COLORS.get(lid, _FALLBACK)
        n = len(mods)
        rows = max(1, math.ceil(n / float(COLS)))
        block_h = rows * ROW_GAP + 0.55
        top = y_cursor
        bottom = top - block_h

        rect = FancyBboxPatch(
            (0.15, bottom), fig_w - 0.3, block_h,
            boxstyle='round,pad=0.02,rounding_size=0.06',
            linewidth=0, facecolor=bg, zorder=1)
        ax.add_patch(rect)

        # 层标题（左列），空层给准确说明
        ax.text(0.35, top - 0.26, lid,
                fontproperties=zh, fontsize=11, fontweight='bold', color=head,
                va='center', zorder=3)
        if n:
            count_txt = '%d 模块' % n
        elif lid in ('build_time', 'guards', 'legacy'):
            count_txt = '（不在此图扫描范围）'
        else:
            count_txt = '（空）'
        ax.text(0.35, top - 0.60, count_txt,
                fontproperties=zh, fontsize=7.5, color='#777777',
                va='center', zorder=3)

        # 模块节点：第一列从 x=1.6 起，避开标题区
        node_x0 = 1.6
        y = top - 1.15
        for i, f in enumerate(mods):
            r, c = divmod(i, COLS)
            cx = node_x0 + c * col_w + (col_w - 0.12) / 2.0
            cy = y - r * ROW_GAP
            short = _node_label(f)
            w = col_w - 0.12
            node = FancyBboxPatch(
                (cx - w / 2.0, cy - NODE_H / 2.0), w, NODE_H,
                boxstyle='round,pad=0.02,rounding_size=0.05',
                linewidth=0.9, edgecolor=head, facecolor='white', zorder=2)
            ax.add_patch(node)
            ax.text(cx, cy, short,
                    fontproperties=en, fontsize=6.4, ha='center', va='center',
                    color='#222222', zorder=3)
        layer_y[lid] = (top + bottom) / 2.0
        y_cursor = bottom - 0.55

    # ---- 画层间边（按源层错开 x 通道，避免全部堆在一条竖线上）
    # 每条「源层→目标层」边分配一个横向通道，通道间距 = col_w
    channel_x = {}
    n_channels = 0
    for a, b in sorted(edge_count, key=lambda p: (p[0], p[1])):
        if a not in layer_y or b not in layer_y:
            continue
        channel_x[(a, b)] = n_channels
        n_channels += 1
    # 通道画在右半区，从中间往右铺开
    ch_x_base = fig_w / 2.0 + 0.4
    ch_step = 0.5
    max_ch = max(channel_x.values()) if channel_x else 0
    for (a, b), idx in channel_x.items():
        ya, yb = layer_y[a], layer_y[b]
        if abs(ya - yb) < 0.05:
            continue
        color = LAYER_COLORS.get(a, _FALLBACK)[0]
        cnt = edge_count[(a, b)]
        lw = 0.7 + min(3.0, 0.5 * cnt)
        x = ch_x_base + idx * ch_step
        arrow = FancyArrowPatch(
            (x, ya), (x, yb),
            arrowstyle='-|>', mutation_scale=11, color=color, linewidth=lw,
            alpha=0.6, zorder=1, shrinkA=2, shrinkB=2)
        ax.add_patch(arrow)
        mid = (ya + yb) / 2.0
        ax.text(x + 0.14, mid, str(cnt), fontproperties=en, fontsize=5.8,
                color=color, va='center', zorder=4, alpha=0.9)

    # ---- 标题与统计
    s = graph.get('stats', {})
    ax.text(0.15, fig_h - 0.15,
            'etymology-rag 架构图  ·  %s' % man.get('baseline', ''),
            fontproperties=zh, fontsize=13, fontweight='bold', color='#111111',
            va='top', zorder=5)
    stat_txt = ('%d 模块 · %d import 边 · %d 路由 / %d 唯一路径 · '
                '%d 表被读写 · %d 前端工厂（%d 模块 + %d composable）'
                % (s.get('py_modules', 0), s.get('import_edges', 0),
                   s.get('route_declarations', 0), s.get('unique_route_paths', 0),
                   s.get('tables_touched', 0), s.get('frontend_modules', 0),
                   s.get('frontend_modules', 0) - s.get('frontend_composables', 0),
                   s.get('frontend_composables', 0)))
    ax.text(0.15, fig_h - 0.45, stat_txt,
            fontproperties=zh, fontsize=8.5, color='#555555',
            va='top', zorder=5)

    ax.text(fig_w - 0.15, 0.12,
            '自动生成：tools/build_architecture_diagram.py · 不改动即与 codegraph 同步',
            fontproperties=zh, fontsize=6.5, color='#999999',
            ha='right', va='bottom', zorder=5)

    fig.savefig(path, dpi=200, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    return path


def build():
    """计算指纹并（可选）渲染。返回 (man, graph, digest, payload)。"""
    man, graph = load()
    digest, payload = fingerprint(man, graph)
    return man, graph, digest, payload


def dumps_meta(digest, payload):
    return json.dumps({'fingerprint': digest, 'content': payload},
                      ensure_ascii=False, indent=2, sort_keys=True) + '\n'


def cmd_report(man, graph, digest, payload):
    s = graph.get('stats', {})
    print('=== 将渲染的事实 ===')
    print('  baseline          %s' % man.get('baseline'))
    print('  层                %d 个：%s' % (len(man['layers']),
          ', '.join(l['id'] for l in man['layers'])))
    print('  模块              %d' % s.get('py_modules', 0))
    print('  import 边         %d' % s.get('import_edges', 0))
    print('  路由              %d 声明 / %d 唯一路径' % (
          s.get('route_declarations', 0), s.get('unique_route_paths', 0)))
    print('  表                %d 被读写' % s.get('tables_touched', 0))
    print('  前端工厂          %d（composable %d） / fetch %d' % (
          s.get('frontend_modules', 0), s.get('frontend_composables', 0),
          s.get('frontend_fetch_calls', 0)))
    print('  内容指纹 sha256    %s' % digest)
    return 0


def cmd_check(digest):
    if not os.path.exists(META):
        print('FAIL  diagram_meta.json 不存在，需先渲染一次')
        return 1
    disk = json.loads(read(META))
    if disk.get('fingerprint') != digest:
        print('FAIL  架构图已过期：meta 指纹 %s… 现算 %s…' % (
            disk.get('fingerprint', '')[:12], digest[:12]))
        print('      修复：python tools/build_architecture_diagram.py')
        return 1
    print('PASS  架构图与代码一致（指纹 %s）' % digest[:12])
    return 0


def main(argv=None):
    make_console_safe()
    ap = argparse.ArgumentParser(description='渲染架构图 PNG / 校验是否过期')
    ap.add_argument('--check', action='store_true', help='比对指纹，过期退出 1')
    ap.add_argument('--report', action='store_true', help='打印将画什么（不写盘）')
    ap.add_argument('--no-png', action='store_true', help='只写 meta 不画 PNG（无 matplotlib 时）')
    args = ap.parse_args(argv)

    man, graph, digest, payload = build()

    if args.report:
        return cmd_report(man, graph, digest, payload)
    if args.check:
        return cmd_check(digest)

    # 写 meta（先写，再画图；PNG 失败也不影响过期检测这条门禁）
    with io.open(META, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(dumps_meta(digest, payload))

    if args.no_png:
        print('已写 %s（跳过 PNG）' % rel(META))
        return 0

    render(man, graph, PNG)
    print('已渲染 %s' % rel(PNG))
    print('已写   %s（指纹 %s）' % (rel(META), digest[:12]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
