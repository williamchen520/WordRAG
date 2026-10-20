#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""程度级阶查询层（V11.73，T10 第 9 项）：`data/degree_scale.db` → 接口要的形状

库由 `data_processing/build_degree_scale.py` 构建，本模块**只读**。

## 它回答什么

`big` 落在哪些「程度刻度」上、在每条刻度的哪一档、比它弱/强的同族词有哪些：

    sizeable < [big] / large < huge < colossal        （deMelo 2013，4 档）
    big < large < huge < enormous < gigantic          （Wilkinson 2018，5 档）

主库早就能通过 `synonym` 说「谁和谁同族」，这个库补的是**方向**：谁排在谁上面。

## 四条设计约束

1. **不合并三套源**。deMelo / Cocos / Wilkinson 的「半刻度怎么切」口径不同，
   合并等于造第四个口径。库里存 `source`，接口按源分组、原样并列。
2. **不用极名（pole）当界面标签**。文件名前缀 `XXA-B` / 后缀 `A-BXX` 看起来
   能推出「这条链属于哪一极」，但实测只有 **139 / 187（74.3%）** 的极词真在链里
   （`XXcomprehensive-incomprehensive` 的成员是 `thorough / complete / …`）。
   文件名是**标签不是证据**（铁律 8 的同一条道理），所以这里只把 `pole` 留作
   排查用，**不往界面送**；界面上说「链的两端是什么」—— 那是数据本身给的。
3. **档位顺序可以当依据**。187 条 scale 的 rank 全部是连续 `0..n-1`（实测 187/187），
   且三套源的定义都是「档位越大、该极程度越深」。这是**数据自身的排序**，
   不是从文件名猜的，所以可以写「从左到右程度依次加深」。
4. **缺库 / 关库不是错误**。`available: False` + `reason`（`db-missing` / `db-off`），
   由 `db_switch` 统一判，调用点不自己写 `== 'off'`（V11.72 的铁律 51）。

## 一条边界：**不并进 AI 深度分析**

另外 7 个小库都在 `EXTRA_DB_FOR_AI` 里，这个**故意不进**：AI 侧要真用上，
得先写一段【程度级阶】的 prompt 块；只把路径塞进去不写块，等于加了一条
「传了但没人读」的线（V11.62 把白传字段删掉的理由同源）。等这一版在界面上
跑一阵、确认有用，再决定要不要喂给 AI。
"""
import os
import sqlite3

from db_switch import DbPath, reason as _db_reason

# V11.60/V11.72 的三态：未设置 / **关闭** / 指定 —— 唯一实现在 `db_switch.py`。
_DB = DbPath(lambda: _default_db())

# 一个词最多回几条链（`fine` 实测落在 9 条里，全渲染会把面板撑成一堵墙）。
# 排序见 `get_chains()`：先长得信息量大的、再按源、再按名字 —— 确定性排序，
# 不依赖 SQL 的返回顺序（缺 ORDER BY 是静默缺陷）。
CHAIN_LIMIT = 3

# 源的中文名。**只放在后端**（铁律 12）：前端拿到 `source_label` 直接显示，
# 没机会把 `crowd` 写成 `demelo`。方法学词一律不写（不替数据源表态它怎么标的）。
SOURCE_LABELS = {
    'demelo': 'deMelo 2013',
    'crowd': 'Cocos 2018（众包）',
    'wilkinson': 'Wilkinson 2018',
}

# 面板上那句总说明（**句子在后端拼**，前端只管排版，铁律 12）。
NOTE = '档位从左到右程度依次加深；三套来源各自独立标注，切分口径不同，所以按源并列。'


def _default_db():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'degree_scale.db')


def set_degree_scale_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def db_path():
    """实际该连哪个库；**关闭时返回 None**（不是默认路径）。"""
    return _DB.path()


def is_ready(path=None):
    # `db_path()` 在关闭时是 None，不能喂给 `os.path.exists`（V11.60 的坑）。
    p = path or db_path()
    return bool(p) and os.path.exists(p)


def _connect(path=None):
    p = (path or db_path() or '').replace('\\', '/')
    conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def read_meta(conn):
    try:
        return {r['key']: r['value'] for r in conn.execute('SELECT key, value FROM meta')}
    except sqlite3.DatabaseError:
        return {}


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def get_chains(word, limit=CHAIN_LIMIT):
    """查一个词落在哪些刻度上。

    Returns:
        `(chains, total)` —— `chains` 最多 `limit` 条；`total` 是**不截断的总数**
        （界面要能说「另有 N 条」，否则用户以为这个词只有 3 条）。
        库不可用 / 词不在数据里 → `([], 0)`，不抛异常。
    """
    key = (word or '').strip().lower()
    if not key or not is_ready():
        return [], 0

    conn = _connect()
    try:
        total = conn.execute(
            'SELECT count(DISTINCT scale_id) FROM members WHERE form_key = ?',
            (key,)).fetchone()[0]
        if not total:
            return [], 0
        # 排序：链越长信息量越大 → 源 → 名字。**必须显式 ORDER BY**：
        # 少了它，LIMIT 3 取哪 3 条取决于 B-tree 顺序，换个库版本就换一批（静默）。
        rows = conn.execute(
            'SELECT s.id, s.source, s.name, s.n_levels FROM members m '
            'JOIN scales s ON s.id = m.scale_id '
            'WHERE m.form_key = ? '
            'GROUP BY s.id '
            'ORDER BY s.n_levels DESC, s.source, s.name '
            'LIMIT ?', (key, limit)).fetchall()
        if not rows:
            return [], total

        ids = [r['id'] for r in rows]
        ph = ','.join('?' * len(ids))
        members = {}
        for m in conn.execute(
                'SELECT scale_id, rank, variant_pos, form, form_key FROM members '
                'WHERE scale_id IN (%s) ORDER BY scale_id, rank, variant_pos' % ph, ids):
            members.setdefault(m['scale_id'], []).append(m)
    finally:
        conn.close()

    chains = []
    for r in rows:
        levels = []
        hit_index = None
        for m in members.get(r['id'], []):
            if not levels or levels[-1]['rank'] != m['rank']:
                levels.append({'rank': m['rank'], 'forms': [], 'is_self': False})
            levels[-1]['forms'].append(m['form'])
            if m['form_key'] == key:
                levels[-1]['is_self'] = True
                hit_index = len(levels) - 1
        if hit_index is None:                        # 理论上不会：查询就是从这词命中的
            continue
        chains.append({
            'source': r['source'],
            'source_label': SOURCE_LABELS.get(r['source'], r['source']),
            # ⚠️ 不下发 `name`（原始文件名 `XXbig-little` / `huge-broadXX`）：
            #    界面上不该出现这串内部记号，而「没有消费者的字段」正是 V11.62
            #    从载荷里删掉的那一类。要溯源直接查库（守卫就是这么做的）。
            'n_levels': r['n_levels'],
            'index': hit_index,
            # 中文句子在后端拼好（铁律 12）：前端不做「第 N 档」的算术，也不拼「共 M 档」
            'position_text': '第 %d 档 / 共 %d 档' % (hit_index + 1, r['n_levels']),
            'levels': levels,
        })
    return chains, total


def build_block(word, limit=CHAIN_LIMIT):
    """`/api/word/<w>` 里 `metadata.degree_scale` 的完整形状；**没数据返回 None**。

    ⚠️ 没数据时返回 `None` 而不是空对象：字段整个不出现，前端就不显示这一块
    （铁律 41 —— 「没有数据」和「数据是空的」不是一回事，前端不该去猜）。
    """
    if not is_ready():
        return None
    chains, total = get_chains(word, limit=limit)
    if not chains:
        return None
    return {
        'available': True,
        'note': NOTE,
        'count': len(chains),
        'total': total,
        # 「另有 N 条」由后端算好，前端不做减法（`total - count` 这种算式
        # 放在前端就会在 count 被截断时悄悄算错）
        'more_text': ('另有 %d 条' % (total - len(chains))) if total > len(chains) else '',
        'chains': chains,
    }


def status():
    """`/api/degree-scale/status` 的响应。缺库与关库**分开报**。"""
    p = db_path()
    base = {
        'available': False,
        'db': p,
        'reason': _db_reason(p) if not is_ready() else 'ok',
        'scales': 0,
        'forms': 0,
        'sources': {},
        'upstream': None,
        'license': None,
        'built_at': None,
        'rank_order': None,
        'limit': CHAIN_LIMIT,
    }
    if not is_ready():
        return base
    conn = _connect()
    try:
        meta = read_meta(conn)
        per_src = {r[0]: r[1] for r in conn.execute(
            'SELECT source, count(*) FROM scales GROUP BY source ORDER BY source')}
    except sqlite3.DatabaseError as e:
        base['reason'] = 'db-broken'
        base['error'] = str(e)[:200]
        return base
    finally:
        conn.close()
    base.update({
        'available': True,
        'reason': 'ok',
        'scales': _int(meta.get('n_scales')) or 0,
        'forms': _int(meta.get('n_forms')) or 0,
        'sources': per_src,
        'upstream': meta.get('upstream'),
        'license': meta.get('license'),
        'built_at': meta.get('built_at'),
        'rank_order': meta.get('rank_order'),
    })
    return base
