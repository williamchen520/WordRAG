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
import functools
import os
import re
import paths   # V11.77：路径唯一出口
import sqlite3
import opendb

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
    return paths.data_path('collocations.db')


def db_path():
    # ⚠️ 关闭时返回 **None**，不是默认路径（以前那个 `or` 就是本版要修的 bug）。
    return _DB.path()


def is_ready(path=None):
    """库存在且 `collocations` 表非空。"""
    p = path or db_path()
    if not p or not os.path.exists(p):
        return False
    try:
        conn = opendb.connect_ro(p)
        try:
            n = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
        finally:
            conn.close()
        return n > 0
    except opendb.Error:
        return False


def read_meta(conn):
    try:
        return dict(conn.execute('SELECT key, value FROM meta').fetchall())
    except opendb.Error:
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
    conn = opendb.connect_ro(p)
    try:
        meta = read_meta(conn)
        rows = conn.execute(
            'SELECT side, colloc, count, pmi, pos FROM collocations WHERE word = ?',
            (w,)).fetchall()
    except opendb.Error:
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


# ---------------- V11.124 ⑤：真共现例句 ----------------
#
# 搭配库**只存共现次数，没有语料原句**（`collocations` 表的列就是
# word / side / colloc / count / pmi / pos / colloc_freq）。要显示一句真话，
# 就得去 WordNet 借句子 —— 但 WordNet 的例句是**挂在义项上**的，不一定含这个词，
# 更不一定含那条搭配词。
#
# 于是这版的产品决定（比覆盖率重要）：**只认「同一句里同时出现中心词与该搭配词」
# 的句子**。只含搭配词、不含中心词的句子是「搭配词自己的义项例句」，拿它冒充
# 这对搭配的共现证据，就是在编 —— 用户点开搭配面板想看的是「bank 和 account
# 怎么一起用」，不是「account 是什么意思」。宁可如实报「暂无例句」。
EXAMPLE_RULE = '同一句内同时出现中心词与该搭配词（整词匹配、不分大小写）'
EXAMPLES_PER_ITEM = 2       # 每条搭配最多挂几句（再多面板就没法看了）

#: 已编译短语正则的缓存上限。
#:
#: V11.133：原来是模块级 `_RE_CACHE = {}`，**没有上限** —— 键是中心词和每条搭配词，
#: 查过的词越多 dict 越大，长跑的进程只涨不落（V11.132 的并发普查把它登记成 known debt）。
#: 换成 `functools.lru_cache` 后：同一个 `phrase` 仍然只编译一次、并发下仍是同一个对象，
#: 但满了会淘汰最早用的那条 —— 代价只是偶尔重编译一次（微秒级），换内存不随访问词表增长。
#: ⚠️ 1024 够用：一次 `/collocations` 请求只用「1 个中心词 + 十几条搭配词」那么多条。
RE_CACHE_MAX = 1024


@functools.lru_cache(maxsize=RE_CACHE_MAX)
def _phrase_re(phrase):
    """整词匹配的正则（不分大小写）。

    为什么不用 `\\b`：`\\b` 的边界定义跟着 Python 的 `re.UNICODE` 走，遇到
    `bank's` / `well-known` 这类带标点、连字符的写法时松紧不一致。这里显式用
    「左右都不是 ASCII 字母数字」做边界，口径唯一。

    ⚠️ **不认屈折**（`banks` / `banking` 都不算命中 `bank`）。加一条屈折规则就要
    为「`banker` 算不算 `bank`」辩护一次，而判断一旦松，`items_with_examples`
    这个数就不再等于「真的有共现证据的搭配数」。少而真是这个功能的前提。
    """
    return re.compile(r'(?<![0-9A-Za-z])' + re.escape(phrase) + r'(?![0-9A-Za-z])',
                      re.IGNORECASE)


def attach_examples(items, head, examples, per_item=EXAMPLES_PER_ITEM):
    """给每条搭配挂「真共现例句」（原地写入 `examples`）。

    `items`：`/collocations` 已筛好、要下发的条目（每项至少有 `word`）。
    `head`：查询的中心词。
    `examples`：`oewn.get_examples()` 的 `examples` 列表（`[{text, pos, ...}]`）。

    每项写入：
      - `examples`：命中句子的**文本**列表（`<= per_item` 条）
      - `examples_hidden`：命中了但被 `per_item` 截掉的条数（隐藏必须报数）
    返回统计字典（`example_stats`）：扫描了多少句、多少条搭配拿到例句、为什么没有。

    ⚠️ `head` 与某条搭配词相同时（自搭配，语料里常见于 `had had`），只查一次就够，
    不要去重成空 —— 但也别把它算成两条证据。
    """
    items = items or []
    examples = examples or []
    head_re = _phrase_re(head) if head else None
    # 先按中心词过滤一次：不含中心词的句子，对**所有**搭配都不可能是共现证据。
    # 这一步把 O(搭配数 × 句数) 降到 O(搭配数 × 含中心词的句数)，下面再逐条匹配。
    head_hit = [e for e in examples if (e.get('text') and head_re and head_re.search(e['text']))]

    stats = {
        'rule': EXAMPLE_RULE,
        'sentences_scanned': len(examples),
        'sentences_with_head': len(head_hit),
        'items_total': len(items),
        'items_with_examples': 0,
        'examples_shown': 0,
        'hidden': 0,
        'per_item': per_item,
    }
    for item in items:
        phrase = (item.get('word') or '').strip()
        if not phrase:
            item['examples'] = []
            item['examples_hidden'] = 0
            continue
        rx = _phrase_re(phrase)
        hits = [e['text'].strip() for e in head_hit
                if e.get('text') and rx.search(e['text'])]
        # 同一条句子可能在多个义项下重复（oewn.get_examples 已按 text 去重，
        # 这里再保一道 —— 这个函数也被单测直接调，别假设上游一定去过重）
        seen = set()
        uniq = []
        for t in hits:
            k = t.lower()
            if k in seen:
                continue
            seen.add(k)
            uniq.append(t)
        item['examples'] = uniq[:per_item]
        item['examples_hidden'] = max(0, len(uniq) - per_item)
        if item['examples']:
            stats['items_with_examples'] += 1
            stats['examples_shown'] += len(item['examples'])
        stats['hidden'] += item['examples_hidden']
    return stats
