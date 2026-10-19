#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""极性查询层（V11.38）：`data/polarity.db` → 接口要的形状

库由 `data_processing/build_polarity.py` 构建，本模块**只读**。

**这个模块回答两个不同的问题，别混**（混了用户会读反）：

1. `get_word(word)` → **这个词自己是褒是贬**（`polarity`，-1..1）。
   数据源是 SentiWordNet 的义项极性，按「非零义项 + 义项序号 1/N 加权」聚合。
2. `compute_prosody(items)` → **这个词喜欢跟褒义词还是贬义词一起出现**。
   它把每条搭配词的 `polarity` 按共现次数加权平均。
   ⚠️ **语义韵接近 0 不代表这个词中性**：`bad` 的语义韵 ≈ +0.03，
   因为它最高频的搭配是 `good`（`good or bad` 对举）。界面上必须写清
   「搭配倾向」，不能写「褒贬」。

三条设计约束（与 `collocation.py` 同构）：

1. **门槛不在代码里写死，而是从库里读**。构建脚本把 `share_min` /
   `prosody_min_tokens` / `prosody_min_share` 写进 `polarity.db` 的 `meta` 表；
   这里照读。两边各写一份数字就是「两个实现」（铁律 1）。
   ⚠️ 万一 `meta` 缺键，**不猜默认值**，直接把这个能力标成不可用
   （`reason='meta 缺 …'`）—— 猜一个默认值等于悄悄换口径。
2. **缺库不算错**。库不存在 / 没构建 → `available: False`，前端显示「还没构建」。
3. **0 不许冒充中性**。词形在词典里但义项全为 0（`the` / `table`）→
   `reason='objective'`，`polarity=None`；share 不够（`bank` 1/18）→
   `reason='low-share'`。前端显示分数的地方必须能区分这两种，否则
   「这个词中性」和「这个词典没给它标极性」会被读成同一件事。
"""
import os
import sqlite3
from db_switch import DbPath, is_down as _db_is_down, reason as _db_reason

# V11.60：三态（未设置 / **关闭** / 指定）—— 唯一实现在 `db_switch.py`。
# ⚠️ 以前这里是 `_DB = None` + `db_path() = _DB or _default_db()`，
#    `None` 同时表示「没设置」和「关闭」→ `--xxx-db off` **永远关不掉**（实测 6/6）。
_DB = DbPath(lambda: _default_db())   # lambda：_default_db 定义在下方

# 参与「语义韵」计算的搭配词最多回传几个（用于「分数是怎么来的」的可解释性）。
DRIVER_LIMIT = 5


def set_polarity_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def _default_db():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'polarity.db')


def db_path():
    # ⚠️ 关闭时返回 **None**，不是默认路径（以前那个 `or` 就是本版要修的 bug）。
    return _DB.path()


def is_ready(path=None):
    # V11.60：`db_path()` 在**关闭**时返回 None（三态 `DbPath`），不能喂给 `os.path.exists`。
    p = path or db_path()
    return bool(p) and os.path.exists(p)


def read_meta(conn):
    try:
        return {k: v for k, v in conn.execute('SELECT key, value FROM meta')}
    except sqlite3.DatabaseError:
        return {}


def _thresholds(meta):
    """三个门槛从 meta 读；缺键返回 None（**不猜默认值**）。"""
    out = {}
    for key in ('share_min', 'prosody_min_tokens', 'prosody_min_share'):
        raw = meta.get(key)
        if raw is None:
            return None, key
        try:
            out[key] = float(raw)
        except (TypeError, ValueError):
            return None, key
    return out, None


def _empty(word, reason, meta=None, available=False):
    thr = None
    if meta:
        t, _ = _thresholds(meta)
        thr = t
    return {
        'word': word,
        'available': available,
        'found': False,
        'reason': reason,
        'polarity': None,
        'n_senses': 0,
        'n_polar': 0,
        'share': 0.0,
        'usable': False,
        'threshold': thr,
        'meta': {
            'source': (meta or {}).get('source'),
            'license': (meta or {}).get('license'),
            'rows': _int((meta or {}).get('rows')),
            'built_at': (meta or {}).get('built_at'),
        },
    }


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _batch_rows(conn, words):
    """一次连接批量查 → `({word: (polarity, n_senses, n_polar, share)}, {objective words})`。

    **单查与批量共用这一条路径**（`get_word` 只是把它包成一条）。分成两套 SQL
    就是「同一个判据写两遍」，改一处忘另一处时两边会给出不同的答案（铁律 1）。
    SQLite 的变量上限默认 999，所以分块。
    """
    pol = {}
    obj = set()
    uniq = sorted({w for w in words if w})
    for i in range(0, len(uniq), 900):
        chunk = uniq[i:i + 900]
        ph = ','.join('?' * len(chunk))
        for row in conn.execute(
                'SELECT word, polarity, n_senses, n_polar, share '
                'FROM word_polarity WHERE word IN (%s)' % ph, chunk):
            pol[row[0]] = row[1:]
        for (w,) in conn.execute(
                'SELECT word FROM objective_word WHERE word IN (%s)' % ph, chunk):
            obj.add(w)
    return pol, obj


def _row_to_result(word, row, is_objective, meta, thr):
    """把「一行」变成接口形状。**状态分五种，不许合并**：

      `ok`          有极性且 share 够 → `polarity` 有值
      `low-share`   有极性但 share 不够（`bank` 1/18）→ `polarity=None`，`polarity_raw` 保留
      `objective`   词典收录、但所有义项极性为 0（`people`）→ **不是「中性」，是「没标」**
      `not-found`   词典根本没这个词（`zzznotaword`）
      （另外 `db-missing` / `meta-broken` / `db-broken` 在更外层返回）

    前三种在界面上必须能区分：写「中性」是错的，写「未收录」也是错的。
    """
    common = {
        'word': word,
        'available': True,
        'threshold': thr,
        'meta': {
            'source': meta.get('source'),
            'license': meta.get('license'),
            'rows': _int(meta.get('rows')),
            'built_at': meta.get('built_at'),
        },
    }
    if row is None:
        out = dict(common, found=is_objective,
                   reason='objective' if is_objective else 'not-found',
                   polarity=None, polarity_raw=None, n_senses=0, n_polar=0,
                   share=0.0, usable=False)
        return out
    pol, n_senses, n_polar, share = row
    usable = share >= thr['share_min']
    return dict(common, found=True, reason='ok' if usable else 'low-share',
                polarity=pol if usable else None, polarity_raw=pol,
                n_senses=n_senses, n_polar=n_polar, share=round(share, 4),
                usable=usable)


def _open(path):
    """→ (conn, meta, thr, 错误结果)。调用方必须自己 close。"""
    p = path or db_path()
    if not p or not os.path.exists(p):
        return None, None, None, _db_reason(p)
    conn = sqlite3.connect(p)
    try:
        meta = read_meta(conn)
    except sqlite3.DatabaseError:
        return conn, {}, None, 'db-broken'
    thr, missing = _thresholds(meta)
    if thr is None:
        return conn, meta, None, 'meta-broken:' + str(missing)
    return conn, meta, thr, None


def get_word(word, path=None):
    """单个词的极性（字段含义见 `_row_to_result`）。"""
    word = (word or '').strip().lower()
    conn, meta, thr, err = _open(path)
    try:
        if err:
            return _empty(word, err, meta, available=(not _db_is_down(err)))
        try:
            pol, obj = _batch_rows(conn, [word])
        except sqlite3.DatabaseError:
            return _empty(word, 'db-broken', meta, available=True)
    finally:
        if conn:
            conn.close()
    return _row_to_result(word, pol.get(word), word in obj, meta, thr)


def get_words(words, path=None):
    """批量版 `get_word` → `{word: <同 get_word 的形状>}`。

    接口给每条搭配标极性时用（一次连接查完，不是 N 次建连接）。
    重复词只查一次；输入里没出现的词不会出现在输出里（调用方负责对齐）。
    """
    keys = []
    seen = set()
    for w in words or []:
        k = (w or '').strip().lower()
        if k and k not in seen:
            seen.add(k)
            keys.append(k)
    conn, meta, thr, err = _open(path)
    try:
        if err:
            return {k: _empty(k, err, meta, available=(not _db_is_down(err))) for k in keys}
        try:
            pol, obj = _batch_rows(conn, keys)
        except sqlite3.DatabaseError:
            return {k: _empty(k, 'db-broken', meta, available=True) for k in keys}
    finally:
        if conn:
            conn.close()
    return {k: _row_to_result(k, pol.get(k), k in obj, meta, thr) for k in keys}


def compute_prosody(items, path=None, driver_limit=DRIVER_LIMIT):
    """把一组搭配词聚合成「语义韵」。

    `items` = `[(colloc_text, count), ...]`（只该传实词搭配，调用方负责过滤）。
    返回：
      `score`             Σ(count × polarity) / Σcount，只对**可用**的搭配词求和
      `evidence_tokens`   参与计算的次数
      `total_tokens`      传进来的总次数
      `evidence_share`    evidence / total
      `usable`            证据量够不够（两个门槛都要过）
      `reason`            `ok` / `db-missing` / `meta-broken:…` / `no-evidence` / `thin-evidence`
      `drivers`           贡献最大的搭配词（可解释性：让用户看出分数来自哪几个词）
      `min_tokens` / `min_share`  门槛，随响应下发（前端不存数字）

    ⚠️ **分母是「有极性的次数」而不是「总次数」** —— 用总次数当分母等于把
    「没标注的词」当成 0（中性），就是 `docs/EXTERNAL_DATA_SOURCES.md` §6 第 3 条禁止的事。
    证据代表性由 `evidence_share` 单独表达，并由门槛把关。
    """
    items = list(items or [])
    total = sum(int(n) for _, n in items)
    p = path or db_path()
    base = {
        'score': None,
        'evidence_tokens': 0,
        'total_tokens': total,
        'evidence_share': 0.0,
        'usable': False,
        'reason': None,
        'drivers': [],
        'min_tokens': None,
        'min_share': None,
        'covered_words': 0,      # 参与计算的搭配词数（按词型）
        'thin_words': 0,         # 有极性但 share 不够，被门槛挡掉
        'objective_words': 0,    # 词典收录但义项全客观
        'unknown_words': 0,      # 词典根本没有
    }
    if not p or not os.path.exists(p):
        base['reason'] = _db_reason(p)
        return base
    conn = sqlite3.connect(p)
    try:
        meta = read_meta(conn)
        thr, missing = _thresholds(meta)
        if thr is None:
            base['reason'] = 'meta-broken:' + str(missing)
            return base
        # 次数是整数，虽然 meta 里存成字符串、读出来是 float
        base['min_tokens'] = int(thr['prosody_min_tokens'])
        base['min_share'] = thr['prosody_min_share']
        # 与 `get_word` / `get_words` 共用 `_batch_rows`（同一条查询路径）
        pol_rows, objective = _batch_rows(conn, [w for w, _ in items if w])
        rows = {w: (v[0], v[3]) for w, v in pol_rows.items()}   # (polarity, share)
    finally:
        conn.close()

    num = den = 0.0
    per_word = {}          # 按词合并：同一个词可能在 left/right 各出现一次
    for word, n in items:
        key = (word or '').lower()
        row = rows.get(key)
        if row is None:
            # 「词典说它没有褒贬」（objective）与「词典不认识它」（unknown）
            # 不是一回事，分开报数；两者都不参与计算。
            if key in objective:
                base['objective_words'] += 1
            else:
                base['unknown_words'] += 1
            continue
        pol, share = row
        if share < thr['share_min']:
            # 有极性但证据太薄（`bank` 1/18）→ 单独一类
            base['thin_words'] += 1
            continue
        base['covered_words'] += 1
        num += n * pol
        den += n
        cur = per_word.get(key)
        if cur is None:
            per_word[key] = [word, pol, n]
        else:
            cur[2] += n

    if total <= 0 or den <= 0:
        base['reason'] = 'no-evidence'
        return base

    score = num / den
    ev_share = den / total
    usable = (den >= thr['prosody_min_tokens'] and ev_share >= thr['prosody_min_share'])
    # 「分数是怎么来的」：按 |极性 × 次数| 排，让用户看出是哪几个词在主导
    ranked = sorted(per_word.values(), key=lambda x: abs(x[1] * x[2]), reverse=True)
    base.update({
        'score': round(score, 4),
        'evidence_tokens': int(den),
        'evidence_share': round(ev_share, 4),
        'usable': usable,
        'reason': 'ok' if usable else 'thin-evidence',
        'drivers': [
            {'word': w, 'polarity': round(pol, 4), 'count': int(n)}
            for w, pol, n in ranked[:driver_limit]
        ],
    })
    return base
