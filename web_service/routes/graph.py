#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图谱类接口：/api/layout + 网络扩展（P3 从 web_api.py 拆出）。

三个 handler 都围绕"节点与边"：
  · `/api/word/<word>/network`      一跳邻居（点节点增量扩展）
  · `/api/word/<word>/full_network` 全图 BFS 多跳
  · `/api/layout`                   力导向布局坐标（NetworkX）

`/api/layout` 的坐标**跨进程不可复现**（`spring_layout(seed=42)` 受 PYTHONHASHSEED 影响，
实测同进程内两次一致、两个进程差 10~20 px），所以夹具冒烟对它只比结构不比坐标。
这条不是新发现，`tests/run_fixture_smoke.py` 的注释里也写着。
"""

import math
import random
import time

from flask import Blueprint, jsonify, request

from db_session import get_db
from query_graph import query_full_network, query_network, query_shortest_path

bp = Blueprint('graph', __name__)


def _int_arg(name, default, lo, hi):
    """Query 里的整数参数：坏值退回默认，越界夹取。

    旧版三个网络接口直接 `int(request.args.get(...))`：`?max_nodes=abc`
    抛 ValueError → 500；`?max_nodes=100000000` 又会把上限放大到几乎无界。
    `/api/search` 早已有 `clamp_limit`，这里把同一判据补到图接口。
    """
    try:
        v = int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(lo, min(v, hi))


@bp.route('/api/word/<word>/network')
def api_word_network(word):
    """查询单词网络（探索模式，1跳邻居，用于点击节点增量扩展）"""
    word = word.lower().strip()
    max_nodes = _int_arg('max_nodes', 50, 1, 200)
    relation_types = request.args.get('relation_types', '')

    conn = get_db()
    try:
        network = query_network(conn, word, max_nodes=max_nodes,
                               relation_types=relation_types)
    finally:
        conn.close()

    return jsonify(network)


@bp.route('/api/word/<word>/full_network')
def api_word_full_network(word):
    """查询完整网络（全图模式，BFS多跳扩展，一键生成全图）"""
    word = word.lower().strip()
    # 四个参数都夹取：BFS 的深度/宽度/节点数任意一个无界，单请求就能把
    # 494 万边的图扫成整连通分量（本机 4.2GB 主库，线程会被占住几分钟）。
    max_depth = _int_arg('max_depth', 3, 1, 5)
    max_breadth = _int_arg('max_breadth', 30, 1, 100)
    max_nodes = _int_arg('max_nodes', 500, 1, 1000)
    relation_types = request.args.get('relation_types', '')

    conn = get_db()
    try:
        network = query_full_network(
            conn, word,
            max_depth=max_depth,
            max_breadth=max_breadth,
            max_nodes=max_nodes,
            relation_types=relation_types
        )
    finally:
        conn.close()

    return jsonify(network)


@bp.route('/api/word/<a>/path/<b>')
def api_word_path(a, b):
    """两词之间的语义最短路径（一档功能 ②，V11.122）。

    语义关系是**有向存储、无向可达**：`happy→sad`（antonym）与 `sad→happy`
    都该走通，所以 BFS 双向取邻接（`query_shortest_path` 里走 word/target 两条索引）。

    三个 Query 参数都夹取到安全范围，`max_depth` 上限 10、`max_neighbors` 上限 500，
    防大图爆炸 —— 语义关系图是 494 万边，裸 BFS 不加深度上限会退化成整连通分量扫描。
    """
    a = a.lower().strip()
    b = b.lower().strip()

    max_depth = _int_arg('max_depth', 6, 1, 10)
    max_neighbors = _int_arg('max_neighbors', 200, 10, 500)

    conn = get_db()
    try:
        result = query_shortest_path(conn, a, b,
                                     max_depth=max_depth,
                                     max_neighbors=max_neighbors)
    finally:
        conn.close()

    result['from'] = a
    result['to'] = b
    result['max_depth'] = max_depth
    return jsonify(result)


# ============================================================================
# 布局计算接口（用 NetworkX 计算布局，同类型节点自动聚类）
# ============================================================================


@bp.route('/api/layout', methods=['POST'])
def api_calculate_layout():
    """
    计算图谱布局坐标
    接收节点和边数据，用 NetworkX 力导向布局计算坐标
    同类型节点之间加虚拟边（高权重），实现自动聚类效果
    """
    import networkx as nx

    data = request.get_json()
    if not data or not isinstance(data, dict):
        return jsonify({'error': 'No data provided'}), 400

    nodes = data.get('nodes', [])
    edges = data.get('edges', [])
    layout_type = data.get('layout_type', 'force')  # force / cluster / circular

    # V11.135：坏输入 400 化 + 节点上限。
    # 旧实现 `node['id']` 缺键直接 500；5 万节点 + 800 次迭代会占住一个线程数分钟。
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return jsonify({'error': 'nodes / edges 必须是数组'}), 400
    if len(nodes) > 1000:
        return jsonify({'error': '节点数超过上限 1000'}), 400
    for node in nodes:
        if not isinstance(node, dict) or not str(node.get('id') or '').strip():
            return jsonify({'error': '每个节点必须有非空 id'}), 400
    if layout_type not in ('force', 'cluster', 'circular'):
        return jsonify({'error': 'layout_type 只支持 force / cluster / circular'}), 400

    if not nodes:
        return jsonify({'positions': {}})

    start = time.time()

    # 构建 NetworkX 图
    G = nx.Graph()

    # 添加节点
    node_types = {}
    node_depths = {}
    center_node = None
    for node in nodes:
        nid = node['id']
        ntype = node.get('type', node.get('nodeType', 'unknown'))
        ndepth = node.get('depth', 1)
        is_center = node.get('is_center', False)
        G.add_node(nid)
        node_types[nid] = ntype
        node_depths[nid] = ndepth
        if is_center:
            center_node = nid

    # 添加真实边
    for edge in edges:
        source = edge.get('source')
        target = edge.get('target')
        if source and target and source in G and target in G:
            G.add_edge(source, target, weight=1.0, real=True)

    # 分层聚类：只给同一层(depth) + 同一类型(type)的节点加虚拟边
    # 不同层之间不加虚拟边，只有真实边连接，层间互不干扰聚类
    if layout_type == 'cluster':
        # 按 (depth, type) 分组
        layer_type_groups = {}
        for nid in node_types:
            ntype = node_types[nid]
            ndepth = node_depths[nid]
            key = (ndepth, ntype)
            if key not in layer_type_groups:
                layer_type_groups[key] = []
            layer_type_groups[key].append(nid)

        # 给同一层 + 同一类型的节点之间加虚拟边（高权重，吸引力强）
        for (depth, ntype), group_nodes in layer_type_groups.items():
            if len(group_nodes) > 1 and ntype != 'word':  # 中心词不加虚拟边
                for i in range(len(group_nodes)):
                    for j in range(i + 1, len(group_nodes)):
                        # 虚拟边权重高，让同层同类型节点聚在一起
                        G.add_edge(group_nodes[i], group_nodes[j], weight=8.0, real=False)

    # 计算布局
    try:
        # 根据节点数量自适应布局参数（节点越多，间距越大，迭代越多）
        node_count = len(nodes)
        if node_count <= 100:
            # 小规模：紧凑布局
            layout_k = 2.5
            layout_iterations = 300
            layer_radius_base = 150
            layer_radius_step = 130
        elif node_count <= 300:
            # 中等规模：平衡布局
            layout_k = 3.0
            layout_iterations = 500
            layer_radius_base = 180
            layer_radius_step = 160
        else:
            # 大规模（全图模式）：松散布局，减少重叠
            layout_k = 4.0
            layout_iterations = 800
            layer_radius_base = 220
            layer_radius_step = 200

        if layout_type == 'circular':
            # 环形布局
            pos = nx.circular_layout(G, scale=400)
        else:
            # 力导向布局（spring layout）
            # 中心词固定在中心
            fixed_nodes = [center_node] if center_node else None
            pos = nx.spring_layout(
                G,
                k=layout_k,             # 节点之间的理想距离（根据节点数量自适应）
                iterations=layout_iterations,   # 迭代次数（根据节点数量自适应）
                seed=42,          # 随机种子，保证结果可复现
                weight='weight',  # 使用权重
                fixed=fixed_nodes,
                pos={center_node: (0, 0)} if center_node else None,
            )

        # 手动缩放坐标到合适范围，并按 depth 分层（每一层分布在不同半径的圈层上）
        # 先找到最大距离
        max_dist = 0.001  # 避免除零
        for nid, (x, y) in pos.items():
            dist = (x**2 + y**2) ** 0.5
            if dist > max_dist:
                max_dist = dist
        # 缩放到半径 400px
        scale_factor = 400.0 / max_dist

        # 按 depth 设置目标半径（每一层分布在不同圈层上，层间距离根据节点数量自适应）
        # depth=0/1（中心词）→ 半径0
        # depth=2 → 半径 layer_radius_base
        # depth=3 → 半径 layer_radius_base + layer_radius_step
        # 以此类推
        def get_target_radius(depth):
            if depth <= 1:
                return 0
            return layer_radius_base + (depth - 2) * layer_radius_step

        positions = {}
        for nid, (x, y) in pos.items():
            # 先缩放到基础范围
            sx = float(x) * scale_factor
            sy = float(y) * scale_factor

            # 计算当前半径和角度
            current_r = (sx**2 + sy**2) ** 0.5
            if current_r < 0.001:
                # 已经在中心，不用调整
                positions[nid] = {'x': sx, 'y': sy}
                continue

            angle = math.atan2(sy, sx)

            # 按 depth 设置目标半径（保持角度不变，只调整半径）
            ndepth = node_depths.get(nid, 1)
            target_r = get_target_radius(ndepth)

            # 中心词固定在原点
            if nid == center_node:
                positions[nid] = {'x': 0.0, 'y': 0.0}
            else:
                # 保持角度，调整到目标半径（加一点随机扰动，避免同层节点完全重叠）
                # V11.135：局部 Random，不再 `random.seed()` 污染全局随机状态
                jitter = random.Random(hash(nid) % 10000).uniform(-30, 30)  # 半径方向的小扰动
                final_r = target_r + jitter
                positions[nid] = {
                    'x': final_r * math.cos(angle),
                    'y': final_r * math.sin(angle)
                }

        elapsed = time.time() - start
        return jsonify({
            'positions': positions,
            'node_count': len(nodes),
            'edge_count': len(edges),
            'layout_type': layout_type,
            'elapsed_ms': round(elapsed * 1000, 2)
        })

    except Exception as e:
        return jsonify({'error': f'Layout calculation failed: {str(e)}'}), 500
