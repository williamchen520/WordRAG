#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""搭配查询层（V11.36）：`data/collocations.db` → 接口要的形状

配表由 `data_processing/build_collocations.py` 构建，本模块**只读**。

三条设计约束：

1. **门槛不在代码里写死，而是从库里读**。构建脚本把 `window` / `min_count` /
   `min_target_freq` / 语料规模写进 `collocations.db` 的 `meta` 表；这里照读。
   如果两边各写一份数字，改了一处忘另一处就是「两个实现」（铁律 1）。
2. **缺库不算错**。库不存在 → `available: False`，前端显示「还没构建」而不是报错，
   与词族索引（`word_family.is_ready`）同一种降级方式。
3. **隐藏必须报数**。每侧每组的 `total` 与 `shown` 都返回，前端才能说
   「另有 N 条」；不允许悄悄截断（铁律：降级/隐藏必须报数）。
"""
import os
import sqlite3

import brown_corpus
from db_switch import DbPath, reason as _db_reason

# V11.60：三态（未设置 / **关闭** / 指定）—— 唯一实现在 `db_switch.py`。
# ⚠️ 以前这里是 `_DB = None` + `db_path() = _DB or _default_db()`，
#    `None` 同时表示「没设置」和「关闭」→ `--xxx-db off` **永远关不掉**（实测 6/6）。
_DB = DbPath(lambda: _default_db())   # lambda：_default_db 定义在下方

DEFAULT_LIMIT = 8

# 实词搭配的 PMI 下限（bit）。**为什么需要它**：小语料上 count=2 的生僻对 PMI 极高，
# 按 PMI 排序会把 `take ← hetman` / `set ← hereunto` 顶到第一屏；但完全按次数排序
# 又会把 `people` / `thing` 这种通用高频词带进来（它们与任何动词都「共现多」）。
# 实测（1.01M 词符）：PMI≥1 只滤掉 8% 的实词对（84,054 → 76,621），
# **覆盖的 target 一个不少（8,031）**，而 `take` 的首屏从 `hetman` 变成
# `place(34) / time(23) / care(22)`。所以：**PMI 当门槛、次数当排序**。
CONTENT_MIN_PMI = 1.0


def set_colloc_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def _default_db():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'collocations.db')


def db_path():
    # ⚠️ 关闭时返回 **None**，不是默认路径（以前那个 `or` 就是本版要修的 bug）。
    return _DB.path()


def is_ready(path=None):
    """库存在且 `collocations` 表非空。"""
    p = path or db_path()
    if not p or not os.path.exists(p):
        return False
    try:
        conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
        try:
            n = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
        finally:
            conn.close()
        return n > 0
    except sqlite3.Error:
        return False


def read_meta(conn):
    try:
        return dict(conn.execute('SELECT key, value FROM meta').fetchall())
    except sqlite3.Error:
        return {}


def _empty(word, reason, meta=None, available=False):
    return {
        'word': word,
        'available': available,
        'found': False,
        'reason': reason,
        'left': {'content': [], 'function': []},
        'right': {'content': [], 'function': []},
        'stats': {
            'pairs_total': 0, 'shown': 0,
            'content_total': 0, 'function_total': 0, 'dropped_low_pmi': 0,
            'limit': DEFAULT_LIMIT,
            'window': int((meta or {}).get('window', 0) or 0),
            'min_count': int((meta or {}).get('min_count', 0) or 0),
            'corpus': (meta or {}).get('corpus'),
            'corpus_files': int((meta or {}).get('corpus_files', 0) or 0),
            'corpus_tokens': int((meta or {}).get('corpus_tokens', 0) or 0),
            'built_at': (meta or {}).get('built_at'),
        },
    }


def _item(col, count, pmi_v, pos):
    group = 'content' if pos in brown_corpus.CONTENT_POS else 'function'
    return {
        'word': col,
        'count': int(count),
        'pmi': round(float(pmi_v), 2),
        'pos': pos,
        'pos_label': brown_corpus.pos_label(pos),
        'group': group,
    }


def get_collocations(word, limit=DEFAULT_LIMIT, path=None, include_all=False):
    """取一个词的左右搭配。

    返回 `left` / `right`，各含 `content`（实词）与 `function`（介词 / 小品词）
    两个列表。两组都是**共现次数优先、PMI 只做并列次序** —— 实词组的可信度靠
    `CONTENT_MIN_PMI` 当门槛保证，而不是靠排序（按 PMI 排会把 count=2 的生僻词
    顶到最前：`take ← hetman`）。理由见 CONTENT_MIN_PMI 的注释。

    `include_all=True` 时额外返回 `all_content`：**全部**实词搭配 `(word, count, pos)`，
    **未截断**。语义韵（V11.38）必须用全量算 —— 只拿前 8 条算出来的分不是「这个词的
    语义韵」，是「第一屏 8 个词的倾向」。之所以在这里给而不是让接口层自己再查一遍，
    是为了让 `CONTENT_MIN_PMI` / `CONTENT_POS` 这套判据**只存在一份**（铁律 1）。
    """
    w = (word or '').strip().lower()
    p = path or db_path()
    if not w:
        return _empty(w, 'empty-word')
    if not p or not os.path.exists(p):
        return _empty(w, _db_reason(p))
    conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
    try:
        meta = read_meta(conn)
        rows = conn.execute(
            'SELECT side, colloc, count, pmi, pos FROM collocations WHERE word = ?',
            (w,)).fetchall()
    except sqlite3.Error:
        return _empty(w, 'db-broken')
    finally:
        conn.close()

    if not rows:
        # 库在、表也在，只是这个词在语料里没有够门槛的搭配 —— 这是**正常状态**
        # （主库 141 万词形里 97.1% 在 Brown 里根本没出现，见测量 §2）
        return _empty(w, 'no-data', meta, available=True)

    buckets = {'L': {'content': [], 'function': []}, 'R': {'content': [], 'function': []}}
    dropped_low_pmi = 0
    for side, col, count, pmi_v, pos in rows:
        item = _item(col, count, pmi_v, pos)
        if item['group'] == 'content' and pmi_v < CONTENT_MIN_PMI:
            dropped_low_pmi += 1
            continue
        buckets[side][item['group']].append(item)
    # 实词：**次数优先**、PMI 做并列次序（理由见 CONTENT_MIN_PMI 的注释）；
    # 介词/小品词：次数优先（它们的 PMI 天生很低 —— `of` 出现 36,412 次，
    # 任何词与它共现的 PMI 都接近 0，按 PMI 排会把真正有用的介词全排到最后）
    for side in ('L', 'R'):
        buckets[side]['content'].sort(key=lambda x: (-x['count'], -x['pmi'], x['word']))
        buckets[side]['function'].sort(key=lambda x: (-x['count'], -x['pmi'], x['word']))

    all_content = []
    if include_all:
        for side in ('L', 'R'):
            for item in buckets[side]['content']:
                all_content.append((item['word'], item['count'], item['pos']))

    n_content = sum(len(buckets[s]['content']) for s in ('L', 'R'))
    n_func = sum(len(buckets[s]['function']) for s in ('L', 'R'))
    shown = 0
    for side in ('L', 'R'):
        for g in ('content', 'function'):
            lst = buckets[side][g]
            total = len(lst)
            # 每侧每组各留 limit 条；超出部分报数（不静默截断）
            buckets[side][g] = lst[:limit]
            shown += len(buckets[side][g])
            buckets[side][g + '_total'] = total
    stats = {
        'pairs_total': len(rows) - dropped_low_pmi, 'shown': shown,
        'dropped_low_pmi': dropped_low_pmi,
        'content_total': n_content, 'function_total': n_func,
        'limit': limit,
        'window': int(meta.get('window', 0) or 0),
        'min_count': int(meta.get('min_count', 0) or 0),
        'corpus': meta.get('corpus'),
        'corpus_files': int(meta.get('corpus_files', 0) or 0),
        'corpus_tokens': int(meta.get('corpus_tokens', 0) or 0),
        'built_at': meta.get('built_at'),
    }
    out = {
        'word': w,
        'available': True,
        'found': True,
        'reason': '',
        'left': buckets['L'],
        'right': buckets['R'],
        'stats': stats,
    }
    if include_all:
        out['all_content'] = all_content
    return out
