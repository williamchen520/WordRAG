#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查询编排层：词条载荷 / 关系 / 网络（P2 从 `web_api.py` 整块搬来）。

为什么有这个文件
----------------
`web_api.py` 装着三件不同的事（见 `docs/REFACTOR-WEBAPI-PLAN.md` §1）：
路由 handler、查询编排、启动装配。按 `architecture/manifest.json` 的层意图，
**SQL 编排属于 `query_layer`，不属于 `service_entry`** —— entry 层只该做参数校验与转出。
本模块就是那 574 行编排的落点。

纯搬运的证据
------------
函数体一个字符都没动（连注释、空行都原样）。判据不是"看起来一样"，
是 `python tools/ast_fingerprint.py --check`：它按函数名跨模块核对 AST 哈希，
搬完会打印 `info <函数> 已迁至 web_service/query_graph.py（逻辑未变）`，
而其它函数的哈希必须一个都不变。

依赖闭包是**逼出来的，不是按行数挑的**
------------------------------------
计划里先只点了 6 个函数，实际搬运时发现它们各自带着私有助手：

  · `query_word_metadata` → `_definition_key` / `_fetch_sense_tags` /
    `_sort_registers` / `_merge_def_tags` / `_finalize_def_tags`
  · `query_network`       → `lemmatize`（+ 模块常量 `_NETWORK_SQL`）

把这些留在 `web_api.py` 只有两种结果：新模块反向 `from web_api import …`
（造出 query_layer → service_entry 的 forbidden 边，ARCH-001 直接判红），
或者复制一份（DEBT-004 的形态：同一判据两份实现）。所以它们跟着走。
这也正是计划里「`lemmatize` / `_finalize_def_tags` 的归属看依赖，不看行数」的字面执行。

只读
----
所有函数都收外部传入的 `conn`（由 `web_api.get_db()` 经 `db_guard.connect_ro()`
打的只读连接）。本模块**自己不建连接、不写库**，也不 import `sqlite3`
（唯一出口是 `opendb`，ARCH-004）。
"""

import json
import logging
from collections import defaultdict, deque

# V11.73：程度级阶（独立小库、只读、三态开关）
import degree_scale as degree_query
# V11.71：跨语言对应（「借自 / 同源」），纯函数、不查库
import etymology_origin
# V11.97：把词源散文里压平的「Etymology tree」切出来
import etymology_split
# V11.83：库的唯一打开入口（这里只借 OperationalError 做「缺表不许静默」）
import opendb
# V11.118：`relations.target` 的模板原文清洗（判据唯一一份，见 relation_label.py）
import relation_label
# V11.34：词性别名/中文标签/排序权重**唯一一份**（前端不另留表）
from pos_norm import normalize_pos, normalize_pos_list, pos_label, pos_rank_of_list
# V11.35：语域/主题的收敛表**唯一一份**（前端同样不另留表）
from register_taxonomy import (
    REGISTER_ORDER, TOPIC_DISPLAY_LIMIT, register_group_rank, register_of, topic_label,
)

logger = logging.getLogger(__name__)


def _json_field(raw, default, field, word=''):
    """JSON 列容错：坏一行按空值降级并 warning，不让整条词条 500。"""
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError) as exc:
        logger.warning('词条 %r 的 %s JSON 解析失败（%s）—— 按空值降级',
                       word, field, exc)
        return default


# ============================================================================
# 数据库查询函数
# ============================================================================

def _definition_key(d):
    """释义项的去重键。

    口径必须与 `d not in merged`（Python 的 dict 内容全等）一致：
    两个 dict 相等 ⇔ 排序后的 JSON 相同。**不能只挑 pos/text 两个键**，
    少比一个键，拍平后的条数就会比用户实际看到的少。
    """
    if isinstance(d, dict):
        try:
            return json.dumps(d, sort_keys=True, ensure_ascii=False)
        except (TypeError, ValueError):
            return repr(d)
    return repr(d)


def _fetch_sense_tags(conn, word_ids):
    """一次把整词的义项标签取出来。

    返回 `(map, available)`：
      map: `word_id -> {def_index: {'register': [原始标签…], 'topic': [原始 topic…]}}`
           两个列表都已按 rank 排好（register 按展示顺序，topic 按**从具体到笼统**）。
      available: 表在不在。**缺表不许静默** —— 由 API 报 `tag_stats.available=false`，
                 而不是让界面「看起来没有语域」和「这个词真的没有语域」长得一样。
    """
    out = {}
    if not word_ids:
        return out, True
    sql = ('SELECT word_id, def_index, kind, tag, rank FROM word_sense_tags '
           'WHERE word_id IN (%s)' % ','.join('?' * len(word_ids)))
    try:
        rows = conn.execute(sql, list(word_ids)).fetchall()
    except opendb.OperationalError:
        return {}, False

    raw = {}
    for r in rows:
        slot = raw.setdefault(r['word_id'], {}).setdefault(
            r['def_index'], {'register': [], 'topic': []})
        key = 'register' if r['kind'] == 'register' else 'topic'
        slot[key].append((r['rank'], r['tag']))
    for wid, defs in raw.items():
        for di, slot in defs.items():
            for key in ('register', 'topic'):
                slot[key] = [t for _r, t in sorted(slot[key])]
        out[wid] = defs
    return out, True


def _sort_registers(raws):
    """原始标签 → 去重后的 `{code,label,group}` 列表，按「组 → 组内固定顺序」排。

    排序位来自收敛表（`REGISTER_ORDER`），**前端不自己定顺序**。
    """
    got = {}
    for r in raws:
        info = register_of(r)
        if info and info['code'] not in got:
            got[info['code']] = info
    order = {c: i for i, c in enumerate(REGISTER_ORDER)}
    return sorted(got.values(),
                  key=lambda x: (register_group_rank(x['group']), order.get(x['code'], 999)))


def _merge_def_tags(store, idx, tagmap):
    """把一行的第 j 条释义的标签并到**合并后**的释义下标 idx 上。

    同一句释义可能被多行重复收录（跨源重复）。这里取**并集**：
    只要有任何一行给这句释义标了某个标签，就保留 —— 因为「哪一行先出现」
    是行序的偶然结果，不是判断依据。
    """
    slot = store.setdefault(idx, {'register': [], 'topic': []})
    for raw in tagmap.get('register') or []:
        if raw not in slot['register']:
            slot['register'].append(raw)
    for raw in tagmap.get('topic') or []:
        if raw not in slot['topic']:
            slot['topic'].append(raw)


def query_word_metadata(conn, word):
    """查询单词元数据（从所有数据源取，合并去重）

    V11.34 新增 `entries`：**逐条目**的视图。

    `words` 表一行不是一个「词」，而是一个「词 + 词性 + 词源组」条目
    （`bank` 有 13 行：银行·名 / 银行·动 / 河岸·名 / 倾斜·动 / 堆·名 / 专名 ×2
    + wordnet 2 + etymology_db 1 + unimorph 1 + morpholex 1）。
    `merged` 把这些行按行序拍平成**一个**列表，前端只显示前 5 条 ——
    实测 26,097 个词超过 5 条，其中 **12,732 个的前 5 条全部来自第一个条目**，
    而它们恰好是 run / set / take / draw / break 这类最高频的词。

    `entries[i]['def_indices']` 指向 `merged['definitions']` 的下标，
    所以释义文本在响应里**只有一份**（不复制），前端按索引分组即可。

    注意 `sources` 的形状（**V11.90 变了**）：
      · 以前是 `sources[source] = metadata` —— 赋值不是追加，同一个源的多行互相覆盖，
        实测挡住 **144,884 行（6.09%）**；
      · 现在是 `sources[source] = [metadata, ...]`，**该源的全部条目按行序**都在里面。
        不变量：`sum(len(v) for v in sources.values()) == len(entries) == words 表里该词的行数`
        （由 `tests/check_word_payload.py` §6 独立复算）。
        ⚠️ 这是一次**破坏性变更**（对象 → 列表），仓库内 0 处读者；外部若有消费者读
        `sources[x]['definitions']`，改成 `sources[x][0]['definitions']` 即可。
    """
    result = {
        'word': word,
        'sources': {},
        'merged': {
            'pos_list': [],
            # V11.63：与 pos_list **同序对齐**的中文标签（pos_list 归一后去重，这里按同一个
            # 列表生成）。前端顶部词性标签与行内 `def.pos` 都靠它显示中文，**不再自己存一份
            # 英文→中文映射**（铁律 1：词性唯一权威仍是 pos_norm.pos_label）。
            'pos_labels': [],
            'pronunciation': [],
            'definitions': [],
            'examples': [],
            'etymology_text': '',
        },
        'entries': [],
        # V11.35：义项级语域 / 主题（key 是 merged.definitions 的下标字符串）
        'definition_tags': {},
        'tag_stats': {},
    }

    cursor = conn.cursor()
    cursor.execute('SELECT * FROM words WHERE word = ?', (word,))
    rows = cursor.fetchall()

    # V11.71：跨语言来源（「借自 新拉丁语 biologia」/「同源 德语 frei」）。
    # **不额外查库**：用的是上面这条 SELECT 已经取到的 `etymology_detail` 列。
    # 数据不足时 `build_origin` 返回 None → 这个字段完全不出现（不是空对象）：
    # 「没有来源数据」和「来源是空的」是两件事，前端不该去猜（铁律 41）。
    # ⚠️ 字段名**不叫** `etymology_detail`：V11.62 把那一坨白传删掉了，
    # `check_word_payload` §1.1/§3.1 会拦住它复活；这里只下发合成好的两句话。
    _origin = etymology_origin.build_origin(
        [r['etymology_detail'] for r in rows])
    if _origin:
        result['origin'] = _origin

    # V11.122：词源「涉及语言 + PIE 形式」条带（一档功能 ③）。
    # 与 `origin` 同源同列（`etymology_detail`），但读的是 etymology_db 那一支的
    # `language_chain` / `pie_roots`。无数据时整个字段不出现（与 origin 同一纪律）。
    _chain = etymology_origin.build_etymology_chain(
        [r['etymology_detail'] for r in rows])
    if _chain:
        result['etymology_chain'] = _chain

    # V11.73：程度级阶（「sizeable < big/large < huge < colossal」）。
    # 数据在独立小库 `data/degree_scale.db`（447 个词形 / 187 条刻度），
    # **不并进主库**。绝大多数词在这里是 None → 字段整个不出现（铁律 41：
    # 「没有级阶数据」和「级阶是空的」不是一回事，前端不该去猜）。
    _degree = degree_query.build_block(word)
    if _degree:
        result['degree_scale'] = _degree

    # V11.35：整词一次取完，不在释义循环里逐条查（`bank` 有 13 行）
    tags_by_row, tags_available = _fetch_sense_tags(conn, [r['id'] for r in rows])

    merged_defs = result['merged']['definitions']
    def_tags = {}           # merged 下标 → {'register': [...], 'topic': [...]}
    def_index = {}          # 释义项键 → 在 merged_defs 里的下标
    claimed = set()         # 已被某个条目「认领」的下标（同一个释义只归第一个条目）

    for row in rows:
        source = row['source']
        # V11.62：**不再下发 `etymology_detail`**。
        # 实测（tests/check_word_payload.py，12 个常用词）：
        #   · 整个响应 2,430 KB，其中 etymology_detail 只有 64.5 KB = **2.7%**
        #     （模板部分 15.7 KB = 0.6%）—— 它不是载荷大头，大头是 relations（60% + 40%）；
        #   · 前端 **一次都没读过** 这个字段（`grep etymology_detail frontend/vue_latest` 零命中），
        #     只读 `etymology_text`；
        #   · AI 上下文是服务端直接从库里读的（`ai_helper`），不经过这个响应。
        # 所以它是纯白传：删掉不减少任何可见信息。数据仍在 `words.etymology_detail` 列里，
        # 将来要用（例如 T10 第 11 项要渲染「借自 …」）再**按需**加最小字段，别整块搬。
        metadata = {
            'source': source,
            'word': row['word'],
            'pos_list': _json_field(row['pos_list'], [], 'pos_list', row['word']),
            'pronunciation': _json_field(row['pronunciation'], [], 'pronunciation', row['word']),
            'definitions': _json_field(row['definitions'], [], 'definitions', row['word']),
            'examples': _json_field(row['examples'], [], 'examples', row['word']),
            'etymology_text': row['etymology_text'] or '',
            'morphemes': _json_field(row['morphemes'], [], 'morphemes', row['word']),
            'cognates': _json_field(row['cognates'], [], 'cognates', row['word']),
        }

        # V11.90：`sources[source]` 是**该源全部条目**的列表。
        # 以前这里是 `result['sources'][source] = metadata`（赋值不是追加）→ 同一个源
        # 的多行互相覆盖，实测**挡住 144,884 行（6.09%）**：`bank` 有 13 行，
        # 而 `sources` 里只有 4 个源各一行，另外 9 行的例句 / 词源 / 词素 / 同源词
        # 在响应里根本读不到（`entries` 只有行级的 pos 与 def_indices，不带正文）。
        # 形状因此从「源 → 对象」变成「源 → 列表」——**这是一次有意的破坏性变更**，
        # 仓库内没有读者（前端只读 `merged` / `entries`），并配了
        # `check_word_payload.py` §6 的四条不变量（行数守恒 / 与 entries 同源 / 不串源）。
        result['sources'].setdefault(source, []).append(metadata)

        # V11.34：逐条目视图（行序 = id 升序，与上面这条 SELECT 一致）
        pos_norm = normalize_pos_list(metadata['pos_list'])
        entry = {
            'source': source,
            'pos': pos_norm,
            'pos_labels': [pos_label(p) for p in pos_norm],
            'pos_rank': pos_rank_of_list(pos_norm),
            'definition_count': len(metadata['definitions']),
            'def_indices': [],
        }

        # 合并到 merged（去重）
        # `def_indices` 是**归属**：同一个释义项被多个条目重复收录时（跨源重复、
        # 同一条目内部的重复），只算给**第一次出现**的那个条目。这样
        #   sum(len(e['def_indices'])) == len(merged['definitions'])
        #  且所有下标正好是 0..n-1 —— 前端按组渲染时不会把同一句释义印两遍。
        row_tagmap = tags_by_row.get(row['id']) or {}
        for j, d in enumerate(metadata['definitions']):
            key = _definition_key(d)
            if key not in def_index:
                def_index[key] = len(merged_defs)
                merged_defs.append(d)
            idx = def_index[key]
            if idx not in claimed:
                claimed.add(idx)
                entry['def_indices'].append(idx)
            # V11.35：标签是**义项级**的 —— 必须挂到这一行的第 j 条释义上，
            # 再随它映射到 merged 的下标。按词打标会把整词说成俚语（实测 19.93%
            # 的条目只有部分义项带语域标签）。
            tagmap = row_tagmap.get(j)
            if tagmap:
                _merge_def_tags(def_tags, idx, tagmap)
        result['entries'].append(entry)

        for pos in metadata['pos_list']:
            # V11.34：词性归一后再进 merged —— 不改的话同一个词性会出现两次
            # （wordnet 写 adjective / adv 写 adverb，其余源写 adj / adv）
            p = normalize_pos(pos)
            if p and p not in result['merged']['pos_list']:
                result['merged']['pos_list'].append(p)

        for p in metadata['pronunciation']:
            if p not in result['merged']['pronunciation']:
                result['merged']['pronunciation'].append(p)

        for e in metadata['examples']:
            if e not in result['merged']['examples']:
                result['merged']['examples'].append(e)

        if not result['merged']['etymology_text'] and metadata['etymology_text']:
            result['merged']['etymology_text'] = metadata['etymology_text']

    # V11.97：词源散文里可能压着一棵树（首行 `Etymology tree`，后面每行是「语言 + 词形」）。
    # 直接当散文渲染 = 用户看到一团「Proto-Indo-European *deyḱ- Proto-Italic *deikō …」。
    # 这里**不改 `etymology_text`**，只额外下发切好的两段，让前端把树收进折叠块。
    # 切不出来就都是空串，前端退回「原样显示」——**降级不许比原来更差**。
    _ety = result['merged'].get('etymology_text') or ''
    _tree, _prose = etymology_split.split_tree(_ety)
    result['merged']['etymology_tree'] = _tree
    result['merged']['etymology_prose'] = _prose

    # V11.63：词性中文标签（与 pos_list 同序）。`pos_label()` 对没把握的值**原样返回**，
    # 所以前端拿到的可能是 'encl' 这种码 —— 那是「宁可不译，不许猜」，不是漏配。
    result['merged']['pos_labels'] = [pos_label(p) for p in result['merged']['pos_list']]
    _finalize_def_tags(result, def_tags, tags_available)
    return result


def _finalize_def_tags(result, def_tags, available):
    """把 `def_tags` 整理成对外形状，并算出**必须报出来的隐藏数**。

    `topics_hidden` 是这个项目的一条硬规则（铁律 10：降级不许静默）：
    收敛表里没有的主题**存库但不展示**，所以必须告诉前端「还有几个没显示」，
    否则用户会以为这个词只属于显示出来的那几个领域。
    """
    out = {}
    reg_defs = 0
    topic_defs = 0
    shown_defs = 0
    all_topics = set()
    shown_topics = set()

    for idx in sorted(def_tags):
        slot = def_tags[idx]
        item = {}

        regs = _sort_registers(slot['register'])
        if regs:
            item['registers'] = regs
            reg_defs += 1

        topics = slot['topic']          # 已按「具体 → 笼统」排好
        if topics:
            topic_defs += 1
            all_topics.update(topics)
        shown = []
        for raw in topics:
            label = topic_label(raw)    # 表外 → None，**不展示**
            if not label:
                continue
            shown.append({'raw': raw, 'label': label})
            if len(shown) >= TOPIC_DISPLAY_LIMIT:
                break
        if shown:
            item['topics'] = shown
            shown_defs += 1
            for t in shown:
                shown_topics.add(t['raw'])

        if item:
            out[str(idx)] = item

    result['definition_tags'] = out
    result['tag_stats'] = {
        'available': bool(available),
        'register_defs': reg_defs,
        'topic_defs': topic_defs,
        'topics_total': len(all_topics),
        'topics_shown': len(shown_topics),
        'topics_hidden': len(all_topics - shown_topics),
    }

    # 条目级：把该条目名下释义的语域并起来（组标题上显示「本组有俚语义项」）
    for entry in result['entries']:
        bag = []
        for idx in entry['def_indices']:
            bag.extend((out.get(str(idx)) or {}).get('registers') or [])
        regs = _sort_registers([r['code'] for r in bag])
        if regs:
            entry['registers'] = regs


def query_relations_flat(conn, word):
    """查询扁平关系（按关系类型分组）

    V11.118：`morphophonology` / `inflection` 的 `target` 是 Wiktionary 模板原文，
    不是给人看的（`la-new:biologia<id:biology>` / `-ly<id:adverbial>` / `-`）。
    出接口前过一次 `relation_label.display_label`：
      剥 `<…>` → 逗号串归一 → 去语言码前缀 → 剔占位符 → 剔英文释义（整条丢）。
    清洗只发生在**这一层**，`relations` 表一个字没动；原文与显示不同时多给
    `target_raw`，谁要原文谁拿原文。
    """
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM relations WHERE word = ?', (word,))
    rows = cursor.fetchall()

    result = defaultdict(list)
    seen = defaultdict(set)
    for row in rows:
        rel_type = row['relation_type']
        raw = row['target']
        label = relation_label.display_label(rel_type, raw)
        if label is None:
            continue          # 整条剔：占位符 / 纯释义，画出来只是噪声
        if relation_label.is_morpheme_relation(rel_type):
            # 词素类按 label 去重（`bio-` 与 `bio-, life` 清洗后是同一个词素，
            # 不去重就两根重叠边 + 两个坐标打架，还白占「每类前 6」的名额）
            key = label.casefold()
            if key in seen[rel_type]:
                continue
            seen[rel_type].add(key)
        sources = _json_field(row['sources'], [], 'sources')
        refs = _json_field(row['refs'], [], 'refs')

        item = {
            'target': label,
            'sources': sources,
            'refs': refs,
        }
        if label != raw:
            item['target_raw'] = raw
        result[rel_type].append(item)

    return dict(result)


def query_relations_by_source(conn, word):
    """查询关系，按数据源分组，用各自分类槽展示

    每个关系条目同时返回：
    - refs：各数据源的原始引用（行号、tags、schema 等）
    - extra：分类槽的附加标签（tags/pos/morpheme_type/language...），供前端按标签过滤
    """
    cursor = conn.cursor()

    cursor.execute('''
        SELECT r.id, r.word, r.target, r.relation_type, r.sources, r.refs,
               c.source as cat_source, c.category, c.sub_category, c.detail_category, c.extra
        FROM relations r
        LEFT JOIN relation_categories c ON r.id = c.relation_id
        WHERE r.word = ?
        ORDER BY r.id
    ''', (word,))

    rows = cursor.fetchall()

    # 按数据源分组，每个数据源内按分类槽组织（4层：source -> category -> sub_category -> detail_category）
    result = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))

    # V11.118：与 `query_relations_flat` 同一套清洗（同一个 `relation_label`）。
    # 两条路都给前端喂 target，只清一条会出现「主图干净、词条页还是 `-ly<id:…>`」。
    deduped = set()
    for row in rows:
        sources = _json_field(row['sources'], [], 'sources')
        refs = _json_field(row['refs'], [], 'refs')
        try:
            extra = _json_field(row['extra'], {}, 'extra')
        except (TypeError, ValueError):
            extra = {}

        raw = row['target']
        label = relation_label.display_label(row['relation_type'], raw)
        if label is None:
            continue          # 占位符 / 纯释义，不进界面
        if relation_label.is_morpheme_relation(row['relation_type']):
            key = (row['cat_source'] or '', row['category'] or '', row['sub_category'] or '',
                   row['detail_category'] or '', label.casefold())
            if key in deduped:
                continue
            deduped.add(key)

        item = {
            'target': label,
            'relation_type': row['relation_type'],
            'sources': sources,
            'refs': refs,
            'extra': extra,
        }
        if label != raw:
            item['target_raw'] = raw

        if row['cat_source']:
            source = row['cat_source']
            cat = row['category'] or '未分类'
            sub_cat = row['sub_category'] or '未分类'
            detail_cat = row['detail_category'] or '未分类'

            result[source][cat][sub_cat][detail_cat].append(item)
        else:
            # 没有分类信息，放到"未分类"
            for source in sources:
                result[source]['未分类']['未分类']['未分类'].append(item)

    return dict(result)


def query_shortest_path(conn, a, b, max_depth=6, max_neighbors=200):
    """两词在语义关系图上的最短路径（BFS，限深度 + 限邻接数，防大图爆炸）。

    语义关系在 `relations` 里是**有向**的（`word` → `target`），但「两词有没有
    语义联系」这件事**与方向无关** —— `happy` 的 antonym 边写着 `happy→sad`，
    从 `sad` 出发找 `happy` 也必须能走通。所以邻接要**双向**取：
      正向 `WHERE word = ?`（走 `idx_relations_word`）
      反向 `WHERE target = ?`（走 `idx_relations_target`）
    两条索引都在（见 schema 契约），BFS 全程索引查询，不整图加载。

    返回形状（三态，不许合并）：
      · 走通：`{'reachable': true, 'path': [a, …, b], 'edges': [...], 'depth': n}`
      · 无路径（在深度上限内确认不可达）：`{'reachable': false, 'depth': 上限}`
      · 深度超限（还没确认不可达就到顶）：`{'reachable': false,
         'depth_exceeded': true, 'depth': 上限}`

    ⚠️ `path` 是**词**序列，`edges[i]` 是 `path[i] → path[i+1]` 的那条关系
       （`relation_type` + 清洗后的 `target` 标签）。`visited` 集合是**本判据的
       核心**：漏判 `in visited` 会在有环图里死循环 / 返回非最短路径 —— 假绿脚本
       专门改坏它，必须变红。
    """
    a = (a or '').lower().strip()
    b = (b or '').lower().strip()

    if not a or not b:
        return {'reachable': False, 'reason': 'empty-word', 'depth': 0}
    if a == b:
        return {'reachable': True, 'path': [a], 'edges': [], 'depth': 0}

    # 目标词是否真的在库里有关系行：没有的话，BFS 扫到上限也是白扫。
    # 先判一次（走 target / word 两条索引），既省一次必然失败的扫描，也让
    # 「无路径」与「深度超限」两种结论分得更干净。
    has_b = conn.execute(
        'SELECT 1 FROM relations WHERE word = ? OR target = ? LIMIT 1',
        (b, b)).fetchone()
    if not has_b:
        return {'reachable': False, 'reason': 'target-absent', 'depth': 0}

    cursor = conn.cursor()
    # 邻居 SQL：同一张表两种方向各查一次，UNION 去重。
    # 只取 `word / target / relation_type`，不带 sources/refs —— 路径上动辄几十条
    # 关系，全带引用会让响应无谓膨胀；谁要看某条边的细节，再点开词条即可。
    _NEIGH = (
        'SELECT target AS nbr, relation_type, 0 AS rev FROM relations WHERE word = ? '
        'UNION '
        'SELECT word AS nbr, relation_type, 1 AS rev FROM relations WHERE target = ?'
    )

    # BFS：`prev` 记每个词是从哪个词、经哪条关系走到的，用于回溯最短路径。
    visited = {a}
    prev = {}
    frontier = [a]
    neighbors_truncated = False
    for depth in range(1, max_depth + 1):
        nxt = []
        for node in frontier:
            rows = cursor.execute(_NEIGH, (node, node)).fetchall()
            if len(rows) > max_neighbors:
                neighbors_truncated = True
            for r in rows[:max_neighbors]:
                nbr = r['nbr']
                if not nbr or nbr in visited:
                    continue
                visited.add(nbr)
                # `rev` = 这条邻接是「target 反向查出来的」，即库里的边是 nbr→node。
                prev[nbr] = (node, r['relation_type'], bool(r['rev']))
                if nbr == b:
                    # 回溯路径
                    path = [b]
                    edges = []
                    cur = b
                    while cur != a:
                        parent, rtype, rev = prev[cur]
                        path.append(parent)
                        edges.append({
                            'from': parent, 'to': cur,
                            'relation_type': rtype,
                            # 反着走时，库里那条边的「字面方向」是 cur→parent，
                            # 前端画箭头若照 from/to 画就会画反 —— 显式标出来。
                            'reversed': rev,
                            'stored_from': cur if rev else parent,
                            'stored_to': parent if rev else cur,
                        })
                        cur = parent
                    path.reverse()
                    edges.reverse()
                    return {
                        'reachable': True,
                        'path': path,
                        'edges': edges,
                        'depth': depth,
                    }
                nxt.append(nbr)
        frontier = nxt
        if not frontier:
            break

    # 循环走完没到 b：深度上限内确认不可达（frontier 空 = 图连通分量走完了）。
    if not frontier:
        return {'reachable': False, 'reason': 'unreachable', 'depth': depth,
                'neighbors_truncated': neighbors_truncated}
    # frontier 非空但到顶了：还没确认不可达，只是深度不够。
    return {'reachable': False, 'reason': 'depth-exceeded', 'depth_exceeded': True,
            'depth': max_depth, 'neighbors_truncated': neighbors_truncated}


def lemmatize(word):
    """词形还原：返回可能的原形列表（按优先级排序）
    处理：复数→单数、过去式→原形、现在分词→原形、比较级/最高级→原级
    """
    word = word.lower().strip()
    candidates = []

    # 不规则变化字典（常见的）
    irregular = {
        # 复数不规则
        'men': 'man', 'women': 'woman', 'children': 'child',
        'feet': 'foot', 'teeth': 'tooth', 'mice': 'mouse',
        'geese': 'goose', 'oxen': 'ox', 'lice': 'louse',
        # 过去式不规则
        'ran': 'run', 'went': 'go', 'came': 'come', 'saw': 'see',
        'ate': 'eat', 'took': 'take', 'gave': 'give', 'made': 'make',
        'said': 'say', 'got': 'get', 'found': 'find', 'told': 'tell',
        'thought': 'think', 'knew': 'know', 'put': 'put', 'cut': 'cut',
        'hit': 'hit', 'let': 'let', 'set': 'set', 'read': 'read',
        'wrote': 'write', 'spoke': 'speak', 'broke': 'break',
        'chose': 'choose', 'forgot': 'forget', 'began': 'begin',
        'drank': 'drink', 'sang': 'sing', 'swam': 'swim',
        'flew': 'fly', 'grew': 'grow', 'threw': 'throw',
        'drew': 'draw', 'showed': 'show',
        'felt': 'feel', 'kept': 'keep', 'slept': 'sleep',
        'left': 'leave', 'lost': 'lose', 'meant': 'mean',
        'met': 'meet', 'paid': 'pay', 'sent': 'send',
        'spent': 'spend', 'stood': 'stand', 'understood': 'understand',
        'won': 'win', 'brought': 'bring', 'bought': 'buy',
        'caught': 'catch', 'fought': 'fight', 'taught': 'teach',
        'sought': 'seek', 'worked': 'work',
    }

    # 1. 先查不规则变化
    if word in irregular:
        candidates.append(irregular[word])

    # 2. 复数 → 单数
    if word.endswith('ies') and len(word) > 3:
        candidates.append(word[:-3] + 'y')  # flies → fly
    if word.endswith('ves') and len(word) > 3:
        candidates.append(word[:-3] + 'f')   # knives → knif (可能不对，先加)
        candidates.append(word[:-3] + 'fe')  # knives → knife
    if word.endswith('es') and len(word) > 2:
        # 以 s, x, z, ch, sh 结尾的加 es
        if word[-3] in 'sxz' or word[-4:-2] in ('ch', 'sh'):
            candidates.append(word[:-2])  # boxes → box, watches → watch
    if word.endswith('s') and len(word) > 1 and not word.endswith('ss'):
        candidates.append(word[:-1])  # weapons → weapon

    # 3. 过去式 → 原形
    if word.endswith('ied') and len(word) > 3:
        candidates.append(word[:-3] + 'y')  # studied → study
    if word.endswith('ed') and len(word) > 2:
        candidates.append(word[:-2])  # walked → walk
        # 双写辅音字母的情况：stopped → stop
        if len(word) > 3 and word[-3] == word[-4]:
            candidates.append(word[:-3])  # stopped → stop

    # 4. 现在分词 → 原形
    if word.endswith('ying') and len(word) > 4:
        candidates.append(word[:-4] + 'y')  # studying → study
    if word.endswith('ing') and len(word) > 3:
        candidates.append(word[:-3])  # walking → walk
        # 双写辅音字母的情况：running → run
        if len(word) > 4 and word[-4] == word[-5]:
            candidates.append(word[:-4])  # running → run

    # 5. 比较级/最高级 → 原级
    if word.endswith('ier') and len(word) > 3:
        candidates.append(word[:-3] + 'y')  # happier → happy
    if word.endswith('iest') and len(word) > 4:
        candidates.append(word[:-4] + 'y')  # happiest → happy
    if word.endswith('er') and len(word) > 2:
        candidates.append(word[:-2])  # faster → fast
    if word.endswith('est') and len(word) > 3:
        candidates.append(word[:-3])  # fastest → fast

    # 去重，保持顺序，排除和原词一样的
    seen = set()
    result = []
    for c in candidates:
        if c and c != word and c not in seen:
            seen.add(c)
            result.append(c)

    return result


# V11.44：1 跳邻居的**轮转口径**（每个关系类型轮流露面，而不是先到先得）
#
# 为什么必须改：原来写成 `WHERE word = ? LIMIT ?`，**没有 `ORDER BY`**。
#   SQLite 返回的是物理顺序 = 插入顺序 =「按类型分批导入」的先后，
#   于是先导入的 `etymology_relation` / `derivation` 垄断了前 50 行，
#   后导入的 `synonym` / `hyponym` 一条都挤不进来。
#   实测（300 个常用词，`tests/measure_next_candidates.py` 可复现）：
#     `synonym` 可见率 **12.1%**、`hyponym` **10.7%**，而 `derivation` 51.3%。
#   「补了 30 万条关系但用户在网络里看不见」—— 补数据等于白补。
#
# ⚠️ 与 `query_full_network` 里的 `type_priority` 是**两个不同判据，不许共用**：
#   - 那边是**全图**（max_nodes=500、深度 3），节点必然过多 → 必须按**价值**截断，
#     而它认为词源/词素（3.0）最值钱、派生/同义（2.0）次之；
#   - 这边是**1 跳**（max_nodes=50），要的是**多样性** —— 若照搬那份优先级，
#     `etymology` 还是排最前面，本缺陷**修了等于没修**。
#   两边解决的是不同的问题，共用一份只会让其中一个变错。
#
# 轮转的实现：内层给每个类型内部编号 `rn`（第几条），外层按 `rn` 排序 ——
#   第 1 轮 = 每个类型的第 1 条，第 2 轮 = 每个类型的第 2 条……
#   这样 50 个名额会**先铺满所有类型**再进入下一轮，任何类型都不会被饿死。
#   内层 `rn <= ?` 是给扫描行数加上界（每类型最多取 max_nodes 条，绝不会全表扫）。
#
# 外层为什么多取一倍（`LIMIT` 取 2×max_nodes，但凑满 max_nodes 个节点就停）：
#   轮转之后**同一个 target 会通过多种关系出现**（`time–clock` 同时是 synonym 与
#   derivation），而下游按 target 去重 → 取 50 行只凑得出约 47 个节点（实测 -5.1%）。
#   那 3 个节点是真信息，丢了就是退工。多取一倍让去重后仍能凑满 max_nodes；
#   耗时几乎不变 —— 真正的成本在内层扫该词的全部关系行，与外层取多少行无关。
#
# ⚠️ 用到了窗口函数，**要求 SQLite ≥ 3.25**（仓库实测 3.49.1；守卫会钉这一条）。
# 两处都带上 `id`：内层要用它编号、外层要用它做**同轮次内的 tie-break**
# （少了它结果就不确定，同一个词两次查出来的邻居顺序可能不同，守卫没法判）。
# `id` 只是排序用的，调用方按列名取数，多带一列不碍事。
_NETWORK_SQL = (
    'SELECT word, target, relation_type, sources, refs, id FROM ('
    '  SELECT word, target, relation_type, sources, refs, id,'
    '         ROW_NUMBER() OVER (PARTITION BY relation_type ORDER BY id) AS rn'
    '  FROM relations WHERE word = ?{flt}'
    ') WHERE rn <= ? ORDER BY rn, id LIMIT ?'
)


def query_network(conn, word, max_nodes=50, relation_types=''):
    """查询单词网络（探索模式，1跳邻居，用于点击节点增量扩展）
    支持短语自动拆分：如果 word 是短语（含空格）且精确查询不到，
    自动拆分成单词，优先用最后一个单词（英语核心词通常在最后）查询。

    V11.44：取邻居改用**轮转口径**（见 `_NETWORK_SQL`），保证每种关系类型都露面。
    """
    nodes = {}
    edges = []
    used_word = word  # 实际查询的单词（可能是短语拆分后的）
    is_phrase_fallback = False  # 是否触发了短语拆分回退

    def do_query(query_word):
        """执行单次查询，返回是否查到了关系"""
        cursor = conn.cursor()
        types = [t.strip() for t in (relation_types or '').split(',') if t.strip()]
        if types:
            placeholders = ','.join(['?'] * len(types))
            flt = f' AND relation_type IN ({placeholders})'
            params = [query_word] + types
        else:
            flt, params = '', [query_word]
        # 多取一倍（见 `_NETWORK_SQL`）：轮转后同一个 target 会跨类型重复，
        # 去重会吃掉几个名额，多取才能让「凑满 max_nodes 个节点」这件事成立。
        cursor.execute(_NETWORK_SQL.format(flt=flt),
                       params + [max_nodes, max_nodes * 2])
        rows = cursor.fetchall()

        found = False
        for row in rows:
            target = row['target']
            if target and target not in nodes:
                if len(nodes) >= max_nodes:
                    break       # 够了就停，不再吞后面的行
                found = True
                rel_type = row['relation_type']
                sources = _json_field(row['sources'], [], 'sources')

                nodes[target] = {
                    'id': target,
                    'label': target,
                    'type': rel_type,
                    'sources': sources,
                    'is_center': False,
                    'depth': 1
                }

                edges.append({
                    'source': query_word,
                    'target': target,
                    'relation_type': rel_type,
                    'sources': sources,
                })
        return found

    # 第一步：先精确查询原词
    found = do_query(word)
    is_lemmatized = False  # 是否触发了词形还原

    # 第二步：如果没查到，且不是短语（不含空格），尝试词形还原
    if not found and ' ' not in word:
        lemma_candidates = lemmatize(word)
        for candidate in lemma_candidates:
            nodes.clear()
            edges.clear()
            found = do_query(candidate)
            if found:
                used_word = candidate
                is_lemmatized = True
                break  # 查到了就停止

    # 第三步：如果没查到，且是短语（含空格），按空格拆分
    if not found and ' ' in word:
        words = word.split()
        if len(words) >= 2:
            # 最多拆3个单词（从最后一个开始取，因为英语核心词通常在最后）
            # 2个单词的短语拆2个，3个及以上的短语也只拆3个
            max_parts = 3
            # 取最后 max_parts 个单词
            words_to_split = words[-max_parts:] if len(words) > max_parts else words

            # 先给每个拆分出来的单词都加节点和边（短语包含关系）
            # 这样即使某个单词查不到关系，也能看到它
            phrase_parts = []
            for w in words_to_split:
                w = w.strip()
                if w and w != word:
                    phrase_parts.append(w)
                    nodes[w] = {
                        'id': w,
                        'label': w,
                        'type': 'phrase_part',
                        'sources': ['phrase_split'],
                        'is_center': False,
                        'depth': 1
                    }
                    edges.append({
                        'source': word,
                        'target': w,
                        'relation_type': 'phrase_part',
                        'sources': ['phrase_split'],
                    })

            # 然后从最后一个单词开始依次往前尝试，第一个查到关系的作为核心词
            for i in range(len(phrase_parts) - 1, -1, -1):
                candidate = phrase_parts[i]
                # 临时保存当前的 nodes 和 edges，避免查询失败时污染
                temp_nodes = dict(nodes)
                temp_edges = list(edges)
                found = do_query(candidate)
                if found:
                    used_word = candidate
                    is_phrase_fallback = True
                    # 把核心词标记为中心节点
                    if used_word in nodes:
                        nodes[used_word]['is_center'] = True
                        nodes[used_word]['depth'] = 0
                    break  # 查到了就停止
                else:
                    # 查询失败，恢复之前的 nodes 和 edges
                    nodes = temp_nodes
                    edges = temp_edges

    # 中心节点（用实际查询的单词）
    center_node = {
        'id': used_word,
        'label': used_word,
        'type': 'word',
        'is_center': True,
        'depth': 0
    }
    # 如果触发了短语拆分，在中心节点里标记原始短语
    if is_phrase_fallback:
        center_node['original_phrase'] = word
        center_node['phrase_fallback'] = True

    # 确保中心节点在最前面
    result_nodes = [center_node] + [n for n in nodes.values() if n['id'] != used_word]

    return {
        'nodes': result_nodes,
        'edges': edges,
        'node_count': len(result_nodes),
        'edge_count': len(edges),
        'used_word': used_word,  # 实际查询的单词
        'is_phrase_fallback': is_phrase_fallback,  # 是否触发了短语拆分
        'is_lemmatized': is_lemmatized,  # 是否触发了词形还原
        'original_word': word,  # 用户原始查询的词
    }


def query_full_network(conn, word, max_depth=3, max_breadth=30, max_nodes=500, relation_types=''):
    """查询完整网络（全图模式，BFS广度优先搜索，多跳扩展，一键生成全图）
    动态权重截断：按关系价值分排序，只取高价值的前 max_breadth 个邻居
    """
    nodes = {}
    edges = []
    visited = set()

    # 关系类型优先级（词源/词素 > 派生词/同义词 > 相关词）
    type_priority = {
        'etymology': 3.0, 'etymology_relation': 3.0, 'cognate': 3.0,
        'root': 3.0, 'pie_root': 3.0, 'prefix': 2.5, 'suffix': 2.5,
        'morpheme': 2.5, 'morphophonology': 2.5,
        'derivation': 2.0, 'synonym': 2.0, 'antonym': 2.0,
        'hypernym': 1.5, 'hyponym': 1.5, 'meronym': 1.5,
        'coordinate': 1.0, 'inflection': 1.0, 'related': 0.5,
    }

    def calc_relation_score(rel_type, sources):
        """计算关系价值分：类型优先级 + 数据源数量加分"""
        base = type_priority.get(rel_type, 1.0)
        source_bonus = len(sources) * 0.3 if sources else 0
        return base + source_bonus

    # 中心节点
    nodes[word] = {
        'id': word,
        'label': word,
        'type': 'word',
        'depth': 0,
        'is_center': True
    }
    visited.add(word)

    # BFS队列：(word, depth)。deque.popleft() 是 O(1)；旧 list.pop(0) 每步搬整表
    queue = deque([(word, 0)])

    cursor = conn.cursor()
    truncated = False  # 是否因为达到上限被截断

    while queue and len(nodes) < max_nodes:
        current_word, depth = queue.popleft()

        if depth >= max_depth:
            continue

        # 查询当前节点的所有邻居（不限制数量，后面按价值分排序截断）
        types = [t.strip() for t in (relation_types or '').split(',') if t.strip()]
        if types:
            placeholders = ','.join(['?'] * len(types))
            cursor.execute(
                f'SELECT * FROM relations WHERE word = ? AND relation_type IN ({placeholders})',
                [current_word] + types
            )
        else:
            cursor.execute(
                'SELECT * FROM relations WHERE word = ?',
                (current_word,)
            )

        rows = cursor.fetchall()

        # 动态权重截断：计算每个关系的价值分，按分排序，取前 max_breadth 个
        scored_rows = []
        for row in rows:
            target = row['target']
            if target and target not in visited:
                rel_type = row['relation_type']
                sources = _json_field(row['sources'], [], 'sources')
                score = calc_relation_score(rel_type, sources)
                scored_rows.append((score, row, sources))

        # 按价值分降序排序，取前 max_breadth 个
        scored_rows.sort(key=lambda x: x[0], reverse=True)
        top_rows = scored_rows[:max_breadth]

        for score, row, sources in top_rows:
            # 上限必须在**内层**也判：旧版只在 while 入口判一次，于是一次
            # 就把 max_breadth 个邻居全加进去 —— 实测 `max_nodes=2` 返回
            # 31 个节点（2 + 30 - 1），参数语义失效。
            if len(nodes) >= max_nodes:
                truncated = True
                break
            target = row['target']
            if target and target not in visited:
                visited.add(target)
                rel_type = row['relation_type']

                nodes[target] = {
                    'id': target,
                    'label': target,
                    'type': rel_type,
                    'depth': depth + 1,
                    'sources': sources,
                    'is_center': False
                }

                edges.append({
                    'source': current_word,
                    'target': target,
                    'relation_type': rel_type,
                    'sources': sources,
                })

                # 如果还没到最大深度，加入队列继续扩展
                if depth + 1 < max_depth and len(nodes) < max_nodes:
                    queue.append((target, depth + 1))
                elif len(nodes) >= max_nodes:
                    truncated = True

    return {
        'nodes': list(nodes.values()),
        'edges': edges,
        'node_count': len(nodes),
        'edge_count': len(edges),
        'max_depth': max_depth,
        'max_breadth': max_breadth,
        'truncated': truncated,  # 是否因为达到上限被截断
    }
