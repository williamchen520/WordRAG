#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""当代词频查询层（V11.39）：`data/wordfreq.db` → 接口要的形状

库由 `data_processing/build_wordfreq.py` 构建（wordfreq 3.1.1），本模块**只读**。

⚠️ **模块名故意不叫 `wordfreq.py`**：PyPI 上有个同名的包（就是本库的数据来源），
建库环境里 `import wordfreq` 会拿到那个包而不是本项目模块 —— 谁先谁后取决于
`sys.path` 的顺序，这种「看起来一样、实际是两个东西」的坑查起来极费时间。
所以模块按**单位**命名（`zipf`），库按**来源**命名（`wordfreq.db`），两者不对撞。

**这个模块只回答一个问题**：这个词在**当代英语**里有多常用（Zipf 值 + 档位）。
它**不回答**「1961 年 Brown 里出现多少次」—— 那是 `word_family.db` 的 `word_freq` 表，
两套数据、两种单位、两个年份，混在一起就是 `docs/EXTERNAL_DATA_SOURCES.md` §6 第 2 条禁止的事。

三条设计约束（与 `polarity.py` / `collocation.py` 同构）：

1. **档位阈值从库里读**。`band_edges` / `band_labels` 写在 `wordfreq.db` 的 `meta` 表，
   这里照读，前端也不许再抄一份（铁律 1 / 规则 17）。缺键 → **不猜默认值**，
   把能力标成 `meta-broken`，因为猜一个阈值等于悄悄换口径。
2. **缺库不算错**：库不存在 → `available: False` + `reason='db-missing'`，排序自动退化到
   「Brown 词频 → 义项数」，功能照常（只是顺序变回 1961 年的口径）。
3. **`zipf = 0` 不是「很罕见」，是「查不到」**。词表里最低的 zipf 是 1.01，一条 0 都没有。
   所以查不到就返回 `zipf: None` + `reason='not-found'`，**绝不给 0** ——
   `0` 会被下一个读到它的人当成「极罕见」，这比不显示更糟（V11.38 用 0 冒充中性的同类错误）。
"""
import os
import sqlite3
from db_switch import DbPath, is_down as _db_is_down, reason as _db_reason

# V11.60：三态（未设置 / **关闭** / 指定）—— 唯一实现在 `db_switch.py`。
# ⚠️ 以前这里是 `_DB = None` + `db_path() = _DB or _default_db()`，
#    `None` 同时表示「没设置」和「关闭」→ `--xxx-db off` **永远关不掉**（实测 6/6）。
_DB = DbPath(lambda: _default_db())   # lambda：_default_db 定义在下方


def set_wordfreq_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def _default_db():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'wordfreq.db')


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


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def bands(meta):
    """从 meta 解析档位 → `[(edge, code, label), …]`（edge 降序）；不完整返回 None。

    `band_edges` = `"5,4,3,2"`、`band_labels` = `"very-common:极常见,common:常见,…"`。
    两个键必须**成对**且顺序一致，否则返回 None —— 半套阈值比没有阈值更危险。
    """
    raw_e = (meta or {}).get('band_edges')
    raw_l = (meta or {}).get('band_labels')
    if not raw_e or not raw_l:
        return None
    try:
        edges = [float(x) for x in raw_e.split(',')]
    except (TypeError, ValueError):
        return None
    pairs = []
    for item in raw_l.split(','):
        if ':' not in item:
            return None
        code, label = item.split(':', 1)
        if not code or not label:
            return None
        pairs.append((code, label))
    if len(edges) != len(pairs):
        return None
    out = [(edge, code, label) for edge, (code, label) in zip(edges, pairs)]
    out.sort(key=lambda t: -t[0])
    return out


def band_of(zipf, meta):
    """zipf → `(code, label)`；档位表不可用时返回 `(None, None)`（**不猜**）。"""
    table = bands(meta)
    if not table or zipf is None:
        return None, None
    for edge, code, label in table:
        if zipf >= edge:
            return code, label
    _e, code, label = table[-1]
    return code, label


def _base(word, meta, available):
    table = bands(meta) or []
    return {
        'word': word,
        'available': available,
        'found': False,
        'reason': None,
        'zipf': None,
        'band': None,
        'band_label': None,
        'unit': 'zipf',
        'bands': [{'code': c, 'label': l, 'min_zipf': e} for e, c, l in table],
        'meta': {
            'source': (meta or {}).get('source'),
            'package_version': (meta or {}).get('package_version'),
            'license': (meta or {}).get('license_data'),
            'rows': _int((meta or {}).get('kept')),
            'built_at': (meta or {}).get('built'),
        },
    }


def _empty(word, reason, meta=None, available=False):
    out = _base(word, meta, available)
    out['reason'] = reason
    return out


def _batch_rows(conn, words):
    """一次连接批量查 → `{word: (zipf, band)}`。

    单查与批量共用这一条路径（`get_word` 只是把它包成一条）。分成两套 SQL 就是
    「同一个判据写两遍」，改一处忘另一处时两边会给出不同答案（铁律 1）。
    SQLite 变量上限 999，分块。
    """
    out = {}
    uniq = sorted({w for w in words if w})
    for i in range(0, len(uniq), 900):
        chunk = uniq[i:i + 900]
        ph = ','.join('?' * len(chunk))
        for row in conn.execute(
                'SELECT word, zipf, band FROM word_zipf WHERE word IN (%s)' % ph, chunk):
            out[row[0]] = (row[1], row[2])
    return out


def _row_to_result(word, row, meta):
    out = _base(word, meta, True)
    if row is None:
        # **不在这里判 not-found 以外的状态**：词形可能是专名 / 极罕见 / 错拼，
        # 数据源分不清，我们也不许替它猜。
        out['reason'] = 'not-found'
        return out
    zipf, band = row
    code, label = band_of(zipf, meta)
    if code is not None and code != band:
        # 库里的 band 与 meta 阈值算出来的不一致 = 库自相矛盾，如实说，不悄悄用其中一个
        out['reason'] = 'band-mismatch'
        out['zipf'] = float(zipf)
        out['band'] = band
        out['band_label'] = label
        return out
    out.update(found=True, reason='ok', zipf=float(zipf), band=band, band_label=label)
    return out


def _open(path):
    """→ (conn, meta, err)。调用方负责 close。"""
    p = path or db_path()
    if not p or not os.path.exists(p):
        return None, None, _db_reason(p)
    conn = sqlite3.connect(p)
    try:
        meta = read_meta(conn)
    except sqlite3.DatabaseError:
        return conn, {}, 'db-broken'
    if bands(meta) is None:
        return conn, meta, 'meta-broken:band_edges/band_labels'
    return conn, meta, None


def get_word(word, path=None):
    word = (word or '').strip().lower()
    conn, meta, err = _open(path)
    try:
        if err:
            return _empty(word, err, meta, available=(not _db_is_down(err)))
        try:
            rows = _batch_rows(conn, [word])
        except sqlite3.DatabaseError:
            return _empty(word, 'db-broken', meta, available=True)
    finally:
        if conn:
            conn.close()
    return _row_to_result(word, rows.get(word), meta)


def get_words(words, path=None):
    """批量 → `{word: <同 get_word 的形状>}`。重复词只查一次。"""
    keys, seen = [], set()
    for w in words or []:
        k = (w or '').strip().lower()
        if k and k not in seen:
            seen.add(k)
            keys.append(k)
    conn, meta, err = _open(path)
    try:
        if err:
            return {k: _empty(k, err, meta, available=(not _db_is_down(err))) for k in keys}
        try:
            rows = _batch_rows(conn, keys)
        except sqlite3.DatabaseError:
            return {k: _empty(k, 'db-broken', meta, available=True) for k in keys}
    finally:
        if conn:
            conn.close()
    return {k: _row_to_result(k, rows.get(k), meta) for k in keys}


def coverage(words, path=None):
    """这批词里有多少能拿到当代词频 —— **覆盖率必须随接口下发**，不能只说「有」。

    返回 `{total, covered, missing, share, source, available, reason}`。
    缺库时 `available=False`、`share=None`（**不是 0**：0 会被读成「一个都查不到」）。
    """
    uniq = []
    seen = set()
    for w in words or []:
        k = (w or '').strip().lower()
        if k and k not in seen:
            seen.add(k)
            uniq.append(k)
    res = get_words(uniq, path=path)
    covered = [k for k, v in res.items() if v.get('found')]
    if uniq:
        first = res[uniq[0]]
        avail = bool(first.get('available'))
        reason = first.get('reason')
        source = first['meta'].get('source')
    else:
        avail, reason, source = is_ready(path), None, None
    return {
        'total': len(uniq),
        'covered': len(covered),
        'missing': len(uniq) - len(covered),
        'share': (len(covered) / len(uniq)) if uniq else None,
        'source': source,
        'available': bool(avail),
        'reason': reason,
    }
