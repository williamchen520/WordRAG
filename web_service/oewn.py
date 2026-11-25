#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Open English WordNet 2025 查询层（V11.40）：`data/oewn.db` → 接口要的形状

配库由 `data_processing/build_oewn.py` 构建，本模块**只读**。

它补的是主库**结构上补不了**的一块：主库的反义 / 领域 / 例句全部挂在**词形文本**上
（`relations.word` / `relations.target`），所以 `buy` 的反义会拿到 `cheap`
（那是「便宜地买」这个副词义项的反义），而不是 `sell`（「购买」这个义项的反义）。
WordNet 的 synset 天生带义项边界，是这块唯一可用的锚点。

五条设计约束：

1. **offset 不是 ID，不许对外暴露。** `data.noun` 里的 offset 是**文件字节偏移**，
   OEWN 重新排版后数值就变了 —— 拿它跟 SentiWordNet 按 offset 对齐只中 **0.005%**
   （`docs/EXTERNAL_DATA_SOURCES.md` §3.3）。所以响应里只给
   `sense_key`（WordNet 官方稳定键，如 `buy%2:40:00::`）与 `sense_no`，
   **一个 offset 都不下发**。
2. **义项序号不是全局唯一的，head 必须一起给。** 形容词分「主体 synset（a）」与
   「卫星 synset（s）」两套独立编号，卫星再按 head concept 分组 ——
   实测 `cosy` / `green` / `sunny` 三个词各有两个 `sense_no = 1`
   （`cosy%5:00:00:comfortable:00` 与 `cosy%5:00:01:close:02`）。合并就是把
   三个不同义项折叠成一个，所以 `head` 随义项一起下发，前端必须能显示它。
3. **不做「主库义项 → synset」的对齐。** §3.4 已定：并列展示两份义项、各自标来源。
   本模块只回答「WordNet 说这个词有哪些义项」，不宣称「对应主库第几个释义」。
4. **词性中文标签只用 `pos_norm`**（唯一出处），本模块只做 `ss_type → 规范词性`
   的映射，不存第二份中文表。
5. **缺库不算错、查不到要说清是哪一类。** 库不存在 → `available: False`；
   词不在 OEWN → `found: False, reason: 'not-found'`（**不是**「这个词没有义项」，
   OEWN 只收 WordNet 的 12.7 万词形）。
"""
import json
import os
import paths   # V11.77：路径唯一出口
import sqlite3
import opendb

from pos_norm import pos_label
from db_switch import DbPath, is_down as _db_is_down, reason as _db_reason

# V11.60：三态（未设置 / **关闭** / 指定）—— 唯一实现在 `db_switch.py`。
# ⚠️ 以前这里是 `_DB = None` + `db_path() = _DB or _default_db()`，
#    `None` 同时表示「没设置」和「关闭」→ `--xxx-db off` **永远关不掉**（实测 6/6）。
_DB = DbPath(lambda: _default_db())   # lambda：_default_db 定义在下方

# WNDB ss_type → pos_norm 的规范词性。**只映射，不存中文**。
SS_TO_POS = {'n': 'noun', 'v': 'verb', 'a': 'adj', 's': 'adj', 'r': 'adv'}

# 词性排序权重：名词 → 动词 → 形容词 → 副词（与主库详情页的展示顺序一致，
# 但这里用固定次序而不是 pos_rank —— 因为 `s`（卫星）要跟 `a` 排在一起，
# 用 pos_rank 会把它们分开成两组）。
POS_ORDER = {'noun': 0, 'verb': 1, 'adj': 2, 'adv': 3}

DEFAULT_LIMIT = 30


def set_oewn_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def _default_db():
    return paths.data_path('oewn.db')


def db_path():
    # ⚠️ 关闭时返回 **None**，不是默认路径（以前那个 `or` 就是本版要修的 bug）。
    return _DB.path()


def is_ready(path=None):
    p = path or db_path()
    return bool(p) and os.path.exists(p)


def read_meta(conn):
    try:
        return {k: v for k, v in conn.execute('SELECT key, value FROM meta')}
    except opendb.DatabaseError:
        return {}


def _json(raw, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def domain_kinds(meta):
    """`{kind: {'label': 中文}}`。中文由 meta 下发（唯一出处），前端不许再抄。"""
    return _json((meta or {}).get('domain_kinds'), {})


def _pairs_clause(pairs, cols=('pos', 'off')):
    """`[(pos, off), ...]` → `((pos=? AND off=?) OR ...)`，最多 30 对（60 个变量）。"""
    frag = ' OR '.join('(%s=? AND %s=?)' % cols for _ in pairs)
    args = []
    for a, b in pairs:
        args.extend([a, b])
    return '(' + frag + ')', args


def _empty(word, reason, meta=None, available=False):
    return {
        'word': word,
        'available': bool(available),
        'found': False,
        'reason': reason,
        'source': (meta or {}).get('source'),
        'license': (meta or {}).get('license'),
        'version': (meta or {}).get('version'),
        'total': 0,
        'shown': 0,
        'senses': [],
        'stats': _stats(meta),
    }


def _stats(meta):
    def n(k):
        try:
            return int((meta or {}).get(k) or 0)
        except (TypeError, ValueError):
            return 0
    return {
        'synsets': n('synsets'),
        'lemmas': n('lemmas'),
        'senses': n('senses'),
        'antonyms': n('antonyms'),
        'examples': n('examples'),
        'domains': n('domains'),
        'built_at': (meta or {}).get('built'),
    }


def _open(path):
    """→ (conn, meta, err)。调用方负责 close。"""
    p = path or db_path()
    if not p or not os.path.exists(p):
        return None, None, _db_reason(p)
    conn = opendb.connect_ro(p, row=True)
    try:
        meta = read_meta(conn)
    except opendb.DatabaseError:
        return conn, {}, 'db-broken'
    if not meta.get('lemmas'):
        return conn, meta, 'meta-broken:lemmas'
    return conn, meta, None


def _norm_word(word):
    """查询键与库内键同口径（库内是 `physical entity`，不是 `physical_entity`）。

    ⚠ 这里**必须**做下划线替换：用户/其它模块完全可能拿 WordNet 的原始写法来查，
    而库里 56,643 个 lemma 行的原文都是下划线形态、入库时统一成了空格。
    不做这一步，97.30% 的命中会掉回 57.84%（见构建脚本的实测）。
    """
    return (word or '').strip().replace('_', ' ').lower()


def get_word(word, path=None, limit=DEFAULT_LIMIT):
    """一个词的全部 WordNet 义项（含同义词集合 / 例句 / 领域 / 义项级反义）。"""
    w = _norm_word(word)
    conn, meta, err = _open(path)
    if err:
        return _empty(w, err, meta, available=(not _db_is_down(err)))
    try:
        try:
            limit = max(1, min(int(limit), 60))
        except (TypeError, ValueError):
            limit = DEFAULT_LIMIT
        rows = conn.execute(
            'SELECT s.sense_key, s.pos, s.ss_type, s.sense_no, s.head, s.off, s.tag_cnt,'
            '       sy.gloss'
            '  FROM sense s JOIN synset sy ON sy.pos = s.pos AND sy.off = s.off'
            ' WHERE s.word = ?', (w,)).fetchall()
        if not rows:
            return _empty(w, 'not-found', meta, available=True)

        rows = sorted(rows, key=lambda r: (
            POS_ORDER.get(SS_TO_POS.get(r['ss_type'], ''), 9),
            r['ss_type'], r['head'], r['sense_no']))
        total = len(rows)
        shown = rows[:limit]
        syn_pairs = [(r['pos'], r['off']) for r in shown]

        want = _pairs_clause(syn_pairs)
        lemmas = {}
        for r in conn.execute(
                'SELECT pos, off, rank, word, raw FROM synset_word'
                ' WHERE %s ORDER BY pos, off, rank' % want[0], want[1]):
            lemmas.setdefault((r['pos'], r['off']), []).append(r['word'])
        examples = {}
        for r in conn.execute(
                'SELECT pos, off, idx, text FROM synset_example'
                ' WHERE %s ORDER BY pos, off, idx' % want[0], want[1]):
            examples.setdefault((r['pos'], r['off']), []).append(r['text'])
        domains = {}
        for r in conn.execute(
                'SELECT pos, off, kind, label FROM synset_domain'
                ' WHERE %s ORDER BY pos, off, kind, label' % want[0], want[1]):
            domains.setdefault((r['pos'], r['off']), []).append(r)
        # 义项级反义：**只取本义项这一侧**（同一个词在不同义项下的反义不同，
        # 这正是本功能存在的理由；拍平成词级就是主库现在的错法）。
        ants = {}
        for r in conn.execute(
                'SELECT pos, off, word, t_pos, t_off, t_word FROM antonym'
                ' WHERE %s AND word = ? ORDER BY t_pos, t_off' % want[0],
                want[1] + [w]):
            ants.setdefault((r['pos'], r['off']), []).append(r)

        # 反义目标侧补 sense_no：让前端能写「反义：sell（动词义项 1）」
        tgt_pairs = sorted({(r['t_pos'], r['t_off']) for lst in ants.values() for r in lst})
        tgt_sense = {}
        if tgt_pairs:
            tq = _pairs_clause(tgt_pairs)
            for r in conn.execute(
                    'SELECT word, pos, ss_type, sense_no, head, off FROM sense'
                    ' WHERE %s' % tq[0], tq[1]):
                key = (r['word'], r['pos'], r['off'])
                # 同词同 synset 只会有一条 sense（实测），保留最小 sense_no 兜底
                if key not in tgt_sense or r['sense_no'] < tgt_sense[key]['sense_no']:
                    tgt_sense[key] = {'sense_no': r['sense_no'], 'head': r['head'],
                                      'ss_type': r['ss_type']}
    finally:
        conn.close()

    kinds = domain_kinds(meta)
    out = []
    for r in shown:
        pos = SS_TO_POS.get(r['ss_type'], '')
        pair = (r['pos'], r['off'])
        dom = [{'kind': d['kind'],
                'kind_label': (kinds.get(d['kind']) or {}).get('label') or d['kind'],
                'label': d['label']} for d in domains.get(pair, [])]
        anti = []
        for a in ants.get(pair, []):
            tw = a['t_word']
            tinfo = tgt_sense.get((tw, a['t_pos'], a['t_off']), {})
            anti.append({
                'word': tw,
                'pos': SS_TO_POS.get(tinfo.get('ss_type') or a['t_pos'],
                                     SS_TO_POS.get(a['t_pos'], '')),
                'pos_label': pos_label(SS_TO_POS.get(a['t_pos'], a['t_pos'])),
                'sense_no': tinfo.get('sense_no'),
                'head': tinfo.get('head') or '',
                'satellite': (tinfo.get('ss_type') == 's'),
            })
        out.append({
            'sense_key': r['sense_key'],
            'pos': pos,
            'pos_label': pos_label(pos),
            'ss_type': r['ss_type'],
            'satellite': r['ss_type'] == 's',
            'sense_no': r['sense_no'],
            'head': r['head'] or '',
            'gloss': r['gloss'],
            'lemmas': lemmas.get(pair, []),
            'examples': examples.get(pair, []),
            'domains': dom,
            'antonyms': anti,
        })

    return {
        'word': w,
        'available': True,
        'found': True,
        'reason': 'ok',
        'source': meta.get('source'),
        'license': meta.get('license'),
        'version': meta.get('version'),
        'total': total,
        'shown': len(out),
        # 截断必须报数（规则 15「隐藏必须报数」）
        'truncated': total > len(out),
        'senses': out,
        'stats': _stats(meta),
        'id_note': meta.get('id_note'),
        'sense_no_note': meta.get('sense_no_note'),
        'word_normalization': meta.get('word_normalization'),
    }


EXAMPLES_MAX = 400


def _empty_examples(word, reason, meta=None, available=False):
    """空响应的**键集合**必须和成功时一样（与 `_empty` 同一条规矩）。"""
    out = _empty(word, reason, meta, available)
    out.pop('senses', None)
    out['examples'] = []
    out['truncated'] = False
    return out


def get_examples(word, path=None, limit=EXAMPLES_MAX):
    """一个词**全部义项**的例句，扁平成一串（V11.124 ⑤ 搭配例句用）。

    为什么不复用 `get_word`：那个按义项装在 `senses[i]['examples']` 里，还要顺带
    查 lemmas / domains / antonyms —— 只为了拿一句话却多扫三张表。搭配面板要的是
    「这个词在哪些句子里出现过」，不需要义项结构。

    返回与 `get_word` 同口径的三态（`available` / `found` / `reason`），并按
    `POS_ORDER` + `sense_no` + `idx` 排序 —— 与义项面板的顺序一致，用户不会觉得
    这是两套数据。

    ⚠️ **按 `text` 去重、保留最先出现的那条**：同一条句子可能被同一个词的两个义项
    共享（两个 synset 各带自己的例句，句子里那个词形相同）。不去重的话同一条搭配会
    在例句列表里出现两遍，看起来像「两个独立证据」。
    """
    w = _norm_word(word)
    conn, meta, err = _open(path)
    if err:
        return _empty_examples(w, err, meta, available=(not _db_is_down(err)))
    try:
        try:
            limit = max(1, min(int(limit), EXAMPLES_MAX))
        except (TypeError, ValueError):
            limit = EXAMPLES_MAX
        rows = conn.execute(
            'SELECT s.pos, s.ss_type, s.sense_no, s.head, sy.gloss, e.idx, e.text'
            '  FROM sense s'
            '  JOIN synset sy ON sy.pos = s.pos AND sy.off = s.off'
            '  JOIN synset_example e ON e.pos = s.pos AND e.off = s.off'
            ' WHERE s.word = ?', (w,)).fetchall()
        if not rows:
            # 「词不在库里」与「词在、但它的义项都没带例句」是两件事（后者很常见：
            # OEWN 只有 31.71% 的 synset 带例句），合并报会让用户以为查错了词。
            has_word = conn.execute(
                'SELECT 1 FROM sense WHERE word = ? LIMIT 1', (w,)).fetchone()
            return _empty_examples(w, 'no-examples' if has_word else 'not-found',
                                   meta, available=True)
    finally:
        conn.close()

    order = sorted(rows, key=lambda r: (
        POS_ORDER.get(SS_TO_POS.get(r['ss_type'], ''), 9),
        r['sense_no'], r['pos'], r['idx']))
    seen = set()
    uniq = []
    for r in order:
        t = (r['text'] or '').strip()
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        uniq.append(r)

    total = len(uniq)
    shown = uniq[:limit]
    out = []
    for r in shown:
        pos = SS_TO_POS.get(r['ss_type'], '')
        out.append({
            'pos': pos,
            'pos_label': pos_label(pos),
            'sense_no': r['sense_no'],
            'head': r['head'] or '',
            'gloss': r['gloss'],
            'text': (r['text'] or '').strip(),
        })
    return {
        'word': w,
        'available': True,
        'found': True,
        'reason': 'ok',
        'source': meta.get('source'),
        'license': meta.get('license'),
        'version': meta.get('version'),
        'total': total,
        'shown': len(out),
        # 截断必须报数（规则 15）
        'truncated': total > len(out),
        'examples': out,
        'stats': _stats(meta),
    }


def get_status(path=None):
    """库状态（判「这份库在不在、多大、哪版」，也给前端显示覆盖规模）。"""
    p = path or db_path()
    out = {'available': False, 'db': p, 'size': 0, 'reason': _db_reason(p)}
    conn, meta, err = _open(path)
    if err:
        out['reason'] = err
        if meta:
            out['source'] = meta.get('source')
        return out
    try:
        try:
            out['size'] = os.path.getsize(p)
        except OSError:
            out['size'] = 0
        out.update({
            'available': True,
            'reason': None,
            'source': meta.get('source'),
            'license': meta.get('license'),
            'version': meta.get('version'),
            'built_at': meta.get('built'),
            'stats': _stats(meta),
            'domain_kinds': domain_kinds(meta),
            'normalization': meta.get('word_normalization'),
            'id_note': meta.get('id_note'),
            'sense_no_note': meta.get('sense_no_note'),
            # V11.47：把索引清单也下发。原因是「库里的索引在不在」**没法从数据里看出来** ——
            # 少了 (pos,off) 索引，查询结果一模一样、只是慢 20 倍（全表扫）。
            # 探针/运维要能一眼判，所以这里如实报出来。
            'indexes': sorted(r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'")),
        })
    finally:
        conn.close()
    return out


if __name__ == '__main__':
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    st = get_status()
    print('库:', st['db'])
    print('可用:', st['available'], '大小:', format(st['size'], ','), 'B')
    if st['available']:
        print('规模:', st['stats'])
    for w in ('buy', 'physical_entity', 'cosy', 'zzznotaword'):
        d = get_word(w)
        print('\n%-16s found=%s reason=%s 义项=%s/%s' % (
            w, d['found'], d['reason'], d['shown'], d['total']))
        for s in d['senses'][:3]:
            print('   [%s %s%s] %s' % (
                s['pos_label'], s['sense_no'],
                (' head=%s' % s['head']) if s['head'] else '', s['gloss'][:60]))
            if s['lemmas']:
                print('      同义:', ', '.join(s['lemmas'][:6]))
            if s['antonyms']:
                print('      反义:', ', '.join(a['word'] for a in s['antonyms']))
