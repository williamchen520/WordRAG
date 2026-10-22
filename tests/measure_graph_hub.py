#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""量：hub 词在图谱里到底铺多大、是哪种关系在灌水（**真库全量口径，不抽样**）。

背景（2026-10-22 用户截图）：biology 的「全图模式」是一团毛球 —— 画面一半是
collection / collect / aggregation 那一大团橙色派生词。它们不是 biology 的派生词，
是同一个 PIE 词根 *leg- 经拉丁语 colligō 下来的**远房亲戚**。

本脚本不猜，把数摆出来：
  A. 深度 1（探索模式的初始邻居）：relations_flat 每类几条、都是什么
  B. 全图模式（query_full_network 的 BFS）：节点数 / 边数 / 是否截断
  C. 全图节点按关系类型分布 —— 哪几类占了画面大头
  D. 重建形（label 以 * 开头）与非 ASCII（希腊/拉丁变体）节点数 —— 「远亲」的占比
  E. 全图节点的深度分布 —— 3 层 BFS 铺到第几层

判据来源：与 web_api.py 的 query_relations_flat / query_full_network **共用同一实现**
（直接 import，不复制 BFS —— 同一件事只许一份实现）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_graph_hub.py
"""
import os
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from console_io import make_console_safe  # noqa: E402

make_console_safe()

import web_api  # noqa: E402  只借 query_relations_flat / query_full_network

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
HUBS = ('biology', 'dictionary', 'free', 'encyclopedia', 'science', 'water')


def open_ro():
    c = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    c.row_factory = sqlite3.Row
    return c


def is_reconstructed(label):
    return label.startswith('*')


def is_non_ascii(label):
    return any(ord(ch) > 127 for ch in label)


def head(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


def main():
    c = open_ro()
    for w in HUBS:
        head('hub 词：%s' % w)

        # A. 深度 1
        flat = web_api.query_relations_flat(c, w)
        print('A) 深度1（探索模式初始邻居）relations_flat 每类条数:')
        if not flat:
            print('   （库里没有该词的关系）')
        for t in sorted(flat, key=lambda t: -len(flat[t])):
            targets = [x['target'] for x in flat[t]]
            print('   %-18s %3d  %s' % (t, len(flat[t]), ', '.join(targets[:8])))

        # B / C / D / E. 全图
        net = web_api.query_full_network(c, w, max_depth=3, max_breadth=30, max_nodes=500)
        nodes = net['nodes']
        type_cnt = Counter(n['type'] for n in nodes if not n.get('is_center'))
        depth_cnt = Counter(n['depth'] for n in nodes)
        recon = sum(1 for n in nodes if is_reconstructed(n['label']))
        nonascii = sum(1 for n in nodes if is_non_ascii(n['label']))
        print('B) 全图模式: %d 节点 / %d 边  截断=%s' % (
            net['node_count'], net['edge_count'], net['truncated']))
        print('C) 全图节点按关系类型分布（降序，不含中心词）:')
        for t, n in type_cnt.most_common(15):
            print('   %-18s %4d' % (t, n))
        print('D) 重建形(*开头) %d / 非ASCII(希腊·拉丁变体) %d  （占 %d 节点的 %.0f%% / %.0f%%）'
              % (recon, nonascii, net['node_count'],
                 100.0 * recon / net['node_count'] if net['node_count'] else 0,
                 100.0 * nonascii / net['node_count'] if net['node_count'] else 0))
        print('E) 深度分布: ' + ', '.join('第%d层=%d' % (d, depth_cnt[d])
              for d in sorted(depth_cnt)))

    c.close()


if __name__ == '__main__':
    main()
