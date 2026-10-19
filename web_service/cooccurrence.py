#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""共现网络查询层（V11.45，T10 第 7 项）：`data/collocations.db` → 网络形状

**它回答的不是「这个词跟谁一起出现」**（那是第 5 项搭配网络，V11.36 已做），
而是「**这个词的那一群搭配词，彼此之间谁跟谁抱团**」—— 也就是语义场的骨架。

    orchestra → 一阶：symphony, opera, chorus, metropolitan, conducted …
                边：metropolitan–opera(8.9) · chorus–metropolitan(8.7)
                    · opera–symphony(8.1) · chorus–conducted(6.3)
    goals     → 边：achieving–objectives(7.2) · objectives–strategic(6.7)
                    · accomplish–objectives(6.6) · achieve–objectives(6.5)

四条设计约束（每条都踩过或有测量支撑）：

1. **不新建库**。二阶共现是同一张表的派生视图，再存一份就是「一个概念两套存储」
   （铁律 1）。这里**查询时算**，九个库一条不改。
2. **判据不许自己造**。`CONTENT_POS` / `CONTENT_MIN_PMI` 用 `brown_corpus` 与
   `collocation` 里的现成常量；PMI 公式用 `brown_corpus.pmi`（V11.45 从构建脚本
   搬到共享模块，就为了这里能复用同一个函数）。
3. **隐藏必须报数**。`nodes_total` / `edges_total` / `dropped_low_pmi` 全返回，
   不允许悄悄截断（铁律 2）。
4. **缺库不算错**，与 `collocation.is_ready` 同一种降级方式。

⚠️ 两条数据形态上的坑（都是量出来的，不是猜的）：

  ① **表是定向的**：`(a,'L',b)` 与 `(b,'R',a)` 是**同一批事件**（实测
     `chorus L opera 5` ↔ `opera R chorus 5`）。无向边的次数 = **同一 `word`
     下两个 side 之和**；两边都取就是 ×2（第一版把 `had–time` 算成 624，真值 312）。
  ② **`word` 列全是 target，但 `colloc` 不一定**。所以一对词可能只有一侧有行。
     规则：对每个无序对，**优先取 `word` 是字母序在前那个的行，没有就用另一侧**，
     取到哪侧都一样（由 ① 的对称性保证），但**绝不能两侧都加**。
     另外表里有 **6,692 行自配对**（`had–had` / `time–time`，同一个词在窗口里
     出现两次），建边时必须排掉。
"""
import os
import sqlite3

import brown_corpus
import collocation
import db_switch      # V11.60：reason() —— 「关掉」与「没建」不许说成同一句

DEFAULT_MAX_NODES = 16      # 一阶搭配词取多少个当节点
DEFAULT_MAX_EDGES = 24      # 返回多少条边（超出报数）

# PMI 门槛**不在这里重新定义**（铁律 1）：与搭配词用的是同一把尺子。
MIN_PMI = collocation.CONTENT_MIN_PMI


def db_path():
    """与搭配库是同一个文件 —— 路径不许各写一份。"""
    return collocation.db_path()


def is_ready(path=None):
    """库在不在。复用 `collocation.is_ready`，不写第二份（铁律 1）。"""
    return collocation.is_ready(path)


def _empty(word, reason, meta=None):
    m = meta or {}
    return {
        'word': word,
        'available': bool(m),
        'found': False,
        'reason': reason,
        'nodes': [],
        'edges': [],
        'stats': {
            'nodes_total': 0, 'nodes_shown': 0,
            'edges_total': 0, 'edges_shown': 0, 'dropped_low_pmi': 0,
            'min_pmi': MIN_PMI,
            'window': int(m.get('window', 0) or 0),
            'corpus': m.get('corpus'),
            'corpus_tokens': int(m.get('corpus_tokens', 0) or 0),
            'built_at': m.get('built_at'),
        },
    }


def get_cooccurrence(word, max_nodes=DEFAULT_MAX_NODES,
                     max_edges=DEFAULT_MAX_EDGES, path=None):
    """取一个词的共现网络。

    `nodes` 是中心词的**一阶实词搭配词**（与搭配面板同源、同门槛、同排序）；
    `edges` 是这些节点之间的**无向共现**，按 **PMI 降序**、次数降序、词序做并列次序。

    ⚠️ **为什么边按 PMI 排，而搭配词按次数排**（这一条与 V11.36 的定论不同，
    是量出来的，不是随手改的）：
      搭配词问的是「**哪个搭配词最常用**」→ 次数；
      边问的是「**这两个搭配词有多抱团**」→ 次数会被词本身的频次带跑，
      `believes` 按次数排第一是 `many–people(529)`，按 PMI 排第一是
      `attitudes–knowledge(5.9)`。客观对照（200 个常用词 × 前 6 条）：
      **端点平均 zipf 4.71（按 PMI） vs 5.10（按次数）**，越低越具体；
      而平均证据仍有 148 次，不是只共现 2 次的噪声。
      PMI 门槛沿用同一个 `MIN_PMI`，没有新造阈值。
    """
    w = (word or '').strip().lower()
    p = path or db_path()
    if not w:
        return _empty(w, 'empty-word')
    # V11.60：`db_path()` 关闭时返回 None → 报 `db-off`，**不许说成「没建」**。
    if not p or not os.path.exists(p):
        return _empty(w, db_switch.reason(p))

    try:
        conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
    except sqlite3.Error:
        return _empty(w, 'db-broken')
    try:
        meta = collocation.read_meta(conn)
        n_tok = int(meta.get('corpus_tokens', 0) or 0)
        window = int(meta.get('window', 0) or 0)
        if not n_tok or not window:
            # meta 缺门槛键就拒绝用默认值猜（与极性库同一个规矩）
            return _empty(w, 'meta-broken', meta)

        # ---- 节点：复用搭配层的判据（content + PMI 门槛），不许在这里重写一遍 ----
        base = collocation.get_collocations(w, path=p, include_all=True)
        if not base.get('found'):
            return _empty(w, base.get('reason') or 'no-data', meta)

        merged = {}
        for c, cnt, pos in base.get('all_content') or []:
            if c == w:
                # 表里有 6,692 行自配对（同一个词在窗口里出现两次），中心词不当自己的邻居
                continue
            prev = merged.get(c)
            if prev is None or cnt > prev[0]:
                merged[c] = (cnt, pos)
        nodes_all = sorted(merged.items(), key=lambda kv: (-kv[1][0], kv[0]))
        nodes_total = len(nodes_all)
        picked = nodes_all[:max_nodes]
        node_words = [x for x, _ in picked]
        if len(node_words) < 2:
            return _empty(w, 'too-few-nodes', meta)

        # ---- 频次：PMI 要两端各自的语料频次 ----
        # `word` 列全是 target，所以 freq[w] 查 targets；`colloc` 可能不是 target，
        # 那种只能从行里的 `colloc_freq` 取（同源同值，不会是两个数）。
        ph = ','.join('?' * len(node_words))
        freqs = dict(conn.execute(
            'SELECT word, freq FROM targets WHERE word IN (%s)' % ph, node_words))
        nset = set(node_words)

        rows = conn.execute(
            'SELECT word, colloc, count, colloc_freq FROM collocations '
            'WHERE word IN (%s) AND colloc IN (%s)' % (ph, ph),
            node_words + node_words).fetchall()
    except sqlite3.Error:
        return _empty(w, 'db-broken', meta)
    finally:
        conn.close()

    for _wd, c, _cnt, cf in rows:
        freqs.setdefault(c, cf)

    # ---- 建边：对每个无序对**只取一侧**（坑 ①），并排掉自配对（坑 ②） ----
    agg = {}
    for a, b, c, _cf in rows:
        if a == b or b not in nset or a not in nset:
            continue
        x, y = (a, b) if a < b else (b, a)
        # 优先取 `word` == x 的行；x 那一侧没行就用 y 那一侧（由对称性，值相同）
        agg.setdefault((x, y), {})[a] = agg.setdefault((x, y), {}).get(a, 0) + c

    edges_total = len(agg)
    dropped = 0
    scored = []
    for (x, y), by_word in agg.items():
        total = by_word.get(x) if x in by_word else by_word.get(y)
        if not total:
            continue
        fa = freqs.get(x, 0)
        fb = freqs.get(y, 0)
        pmi_v = brown_corpus.pmi(total, fa, fb, n_tok, window)
        if pmi_v < MIN_PMI:
            dropped += 1
            continue
        scored.append((x, y, int(total), pmi_v))
    scored.sort(key=lambda r: (-r[3], -r[2], r[0], r[1]))
    shown = scored[:max_edges]

    nodes = [{
        'word': n,
        'count': int(cnt),
        'pos': pos,
        'pos_label': brown_corpus.pos_label(pos),
        'freq': int(freqs.get(n, 0) or 0),
    } for n, (cnt, pos) in picked]

    possible = len(node_words) * (len(node_words) - 1) // 2
    return {
        'word': w,
        'available': True,
        'found': True,
        'reason': '',
        'nodes': nodes,
        'edges': [{'source': x, 'target': y, 'count': c, 'pmi': round(p, 2)}
                  for x, y, c, p in shown],
        'stats': {
            'nodes_total': nodes_total,
            'nodes_shown': len(nodes),
            'edges_total': edges_total,
            'edges_shown': len(shown),
            'dropped_low_pmi': dropped,
            'density': round(edges_total / float(possible), 4) if possible else None,
            'min_pmi': MIN_PMI,
            'window': window,
            'corpus': meta.get('corpus'),
            'corpus_tokens': n_tok,
            'built_at': meta.get('built_at'),
        },
    }
