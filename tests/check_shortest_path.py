#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""两词语义最短路径（一档功能 ②）守卫 —— 自包含，不依赖 4.2GB 真库。

为什么自包含：本机没有 `data/`（4.2GB 主库），像 check_network.py §1~§6 那样
对真库采样跑不动。所以本守卫在**内存 SQLite** 上喂一张刻意构造的关系图，
直接调 `query_graph.query_shortest_path`（真函数，不复制它的 BFS 逻辑），
验证六件事：

  §1 正向可达：同义/派生链 a→b 能找到最短路径，且路径是**最短**的（不绕远）；
  §2 反向可达：库里的边是有向的（`happy→sad`），但「sad→happy」必须也走通
     （语义关系无向可达），且边带 `reversed=True`；
  §3 三态分开：无路径（target-absent / unreachable）与深度超限（depth-exceeded）
     是三种**不同**结论，不许都退化成一句「没找到」；
  §4 有环不炸：图里有环时 visited 必须拦重复入队，否则死循环 / 返回非最短；
  §5 深度上限生效：max_depth 夹住后，太远的词返回 depth-exceeded 而不是空；
  §6 自证：改坏 visited 判定（去掉 `in visited`），守卫必须红 —— 这是 BFS 的核心。

用法：
    python tests/check_shortest_path.py            # 本机可跑（不依赖真库）
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import query_graph  # noqa: E402

QUERY_GRAPH = os.path.join(ROOT, 'web_service', 'query_graph.py')

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def sec(t):
    print('\n' + t)
    print('-' * 68)


def make_graph():
    """一张刻意的小关系图（有向存、无向查）。

    图（边 = word→target）：
        happy → sad           (antonym)
        sad   → sorrowful     (synonym)
        sorrowful → unhappy   (synonym)
        big → large → huge → enormous   (synonym 链)
        cat → dog → pet  (synonym 链，用于测不可达)
    """
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.execute('CREATE TABLE relations ('
                 ' id INTEGER PRIMARY KEY AUTOINCREMENT, word TEXT NOT NULL,'
                 ' target TEXT NOT NULL, relation_type TEXT NOT NULL,'
                 ' sources TEXT, refs TEXT, created_at TIMESTAMP)')
    rows = [
        ('happy', 'sad', 'antonym'),
        ('sad', 'sorrowful', 'synonym'),
        ('sorrowful', 'unhappy', 'synonym'),
        ('big', 'large', 'synonym'),
        ('large', 'huge', 'synonym'),
        ('huge', 'enormous', 'synonym'),
        ('cat', 'dog', 'synonym'),
        ('dog', 'pet', 'synonym'),
    ]
    conn.executemany('INSERT INTO relations (word, target, relation_type) VALUES (?,?,?)',
                     rows)
    return conn


def main():
    sec('§0 自证（源码级）：visited 判重必须在，且最先判')
    # ⚠️ 放在最前：visited 判重被改坏后，§1 起的有环图（双向邻接让链也成环）会
    #    在 BFS 里指数爆炸。源码断言先拦下，改坏时干净地红，而不是拖死守卫。
    src = open(QUERY_GRAPH, encoding='utf-8', newline='').read().replace('\r\n', '\n')
    body = src[src.index('def query_shortest_path('):]
    ok('visited = {a}' in body, 'query_shortest_path 应初始化 visited={a}')
    ok('nbr in visited' in body, 'query_shortest_path 应有 `nbr in visited` 判重')
    ok('visited.add(nbr)' in body, 'query_shortest_path 应 visited.add(nbr)')
    if FAIL:
        # 源码已被改坏（例如去掉判重），继续跑 BFS 会拖死 —— 直接判红退出。
        print('   visited 判重缺失，后续 BFS 会爆炸，提前判红')
        print('\n' + '=' * 68)
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('   visited={a} / `nbr in visited` / `visited.add(nbr)` 都在')

    sec('§1 正向最短路径（happy → unhappy，3 跳，不绕远）')
    conn = make_graph()
    r = query_graph.query_shortest_path(conn, 'happy', 'unhappy', max_depth=6)
    ok(r['reachable'] is True, 'happy→unhappy 应可达，实际 %r' % r.get('reachable'))
    ok(r['path'] == ['happy', 'sad', 'sorrowful', 'unhappy'],
       '路径应为 happy→sad→sorrowful→unhappy，实际 %r' % r.get('path'))
    ok(r['depth'] == 3, '深度应为 3，实际 %r' % r.get('depth'))
    ok(all('relation_type' in e for e in r['edges']), '每条边都应带 relation_type')
    print('   %r 深度 %d' % (r['path'], r['depth']))

    sec('§2 反向可达（sad → happy，库里边是 happy→sad）')
    r2 = query_graph.query_shortest_path(conn, 'sad', 'happy', max_depth=6)
    ok(r2['reachable'] is True, 'sad→happy 应可达（无向），实际 %r' % r2.get('reachable'))
    ok(r2['path'] == ['sad', 'happy'], '反向路径应为 [sad, happy]，实际 %r' % r2.get('path'))
    ok(r2['edges'] and r2['edges'][0]['reversed'] is True,
       '反向走的那条边应标 reversed=True，实际 %r' % (r2['edges'] or [{}])[0].get('reversed'))
    ok(r2['edges'][0]['stored_from'] == 'happy',
       'reversed 边应报 stored_from=happy（库里的字面方向），实际 %r'
       % r2['edges'][0].get('stored_from'))
    print('   %r（边 reversed=True，stored happy→sad）' % r2['path'])

    sec('§3 三态分开：不可达 vs 深度超限 vs 目标无数据')
    # 目标词在库里根本没有关系行 → target-absent
    r_a = query_graph.query_shortest_path(conn, 'happy', 'zzzznone', max_depth=6)
    ok(r_a['reachable'] is False and r_a.get('reason') == 'target-absent',
       '目标词无关系数据应报 target-absent，实际 %r' % (r_a.get('reason'),))
    # 连通分量内确认不可达 → unreachable（happy 与 big 不在同一分量）
    r_u = query_graph.query_shortest_path(conn, 'happy', 'big', max_depth=6)
    ok(r_u['reachable'] is False and r_u.get('reason') == 'unreachable',
       'happy↔big 不在同一分量应报 unreachable，实际 %r' % (r_u.get('reason'),))
    # 深度不够 → depth-exceeded（big→enormous 要 3 跳，限 1 跳）
    r_d = query_graph.query_shortest_path(conn, 'big', 'enormous', max_depth=1)
    ok(r_d['reachable'] is False and r_d.get('depth_exceeded') is True,
       '深度上限内没走到应报 depth-exceeded，实际 %r' % (r_d.get('reason'),))
    # 两个都空 → empty-word
    r_e = query_graph.query_shortest_path(conn, '', 'big', max_depth=6)
    ok(r_e.get('reason') == 'empty-word', '空词应报 empty-word，实际 %r' % (r_e.get('reason'),))
    # 自己到自己 → 直达
    r_s = query_graph.query_shortest_path(conn, 'big', 'big', max_depth=6)
    ok(r_s['reachable'] is True and r_s['path'] == ['big'] and r_s['depth'] == 0,
       '同词应直达 depth=0，实际 %r' % (r_s.get('path'),))
    print('   target-absent / unreachable / depth-exceeded / empty-word / 同词 五态分明')

    sec('§4 有环不炸：visited 拦住重复入队')
    # 造一个环：a→b→c→a，a 到 d 在环外不可达，必须在深度内正常返回
    conn4 = sqlite3.connect(':memory:')
    conn4.row_factory = sqlite3.Row
    conn4.execute('CREATE TABLE relations (id INTEGER PRIMARY KEY, word TEXT, '
                  'target TEXT, relation_type TEXT, sources TEXT, refs TEXT)')
    conn4.executemany('INSERT INTO relations (word,target,relation_type) VALUES (?,?,?)',
                      [('a', 'b', 'synonym'), ('b', 'c', 'synonym'),
                       ('c', 'a', 'synonym'), ('a', 'z', 'synonym')])
    r_loop = query_graph.query_shortest_path(conn4, 'a', 'z', max_depth=6)
    ok(r_loop['reachable'] is True and r_loop['depth'] == 1,
       '环内 a→z 应 1 跳直达（不能绕 a→b→c→a），实际 %r' % (r_loop.get('path'),))
    print('   a→b→c→a 环内，a→z 仍 1 跳直达：%r' % r_loop['path'])

    sec('§5 深度上限生效（长链 max_depth 夹住）')
    # big→enormous 3 跳；max_depth=2 时应 depth-exceeded，max_depth=3 时应可达
    r_2 = query_graph.query_shortest_path(conn, 'big', 'enormous', max_depth=2)
    ok(r_2['reachable'] is False and r_2.get('depth_exceeded') is True,
       'max_depth=2 时 3 跳目标应 depth-exceeded，实际 %r' % r_2.get('reachable'))
    r_3 = query_graph.query_shortest_path(conn, 'big', 'enormous', max_depth=3)
    ok(r_3['reachable'] is True and r_3['depth'] == 3,
       'max_depth=3 时应可达且深度 3，实际 %r' % (r_3.get('reachable'),))
    print('   max_depth=2 → 超限；max_depth=3 → 3 跳可达')
    conn.close()

    sec('§6 收尾：visited 判重是 BFS 正确性的核心（已由 §0 源码级先拦）')
    # visited 判重的存在性已由 §0 在 BFS 之前判过；§4 的「环内 1 跳直达」是它的
    # **逻辑级**印证：若无视 visited，环 a→b→c→a 会让 a 重复入队、深度被环污染，
    # §4 那条「depth == 1」就会变成更大的数。两者互为表里，改坏任一处都红。
    print('   §0 源码级判存在性 + §4 逻辑级判行为，两层都守 visited')

    print('\n' + '=' * 68)
    if FAIL:
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('PASS %d 项，无 FAIL' % PASS[0])
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
