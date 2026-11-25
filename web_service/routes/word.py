#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词条类接口：/api/word/*、/api/search 与三个小库的状态端点（P3 从 web_api.py 拆出）。

这些接口的共同点：**一个词进去，一份只读载荷出来**。它们只经 `get_db()`（只读连接）
和四个独立小库（搭配 / 极性 / 词网 / 美音 / 程度级阶）取数，不写任何库。

为什么跟 graph / translate / ai 分开：这一组是主库的"读路径"，也是 12 个 handler
里唯一需要 `query_relations_*` 的地方。混在入口文件里时，`web_api.py` 同时装着
路由、SQL 编排和启动装配三件事（见 docs/REFACTOR-WEBAPI-PLAN.md §1）。
"""

import time

from flask import Blueprint, jsonify, request

import collocation as collocation_query
import confusables as confusables_query
import cooccurrence as cooccurrence_query
import degree_scale as degree_query
import ecdict as ecdict_query
import oewn as oewn_query
import polarity as polarity_query
import prefix_search
import us_pron as us_pron_query
from db_session import get_db
# P2 起 SQL 编排在 query_layer；这里只调，不拼 SQL
from query_graph import (
    query_relations_by_source, query_relations_flat, query_word_metadata,
)

bp = Blueprint('word', __name__)


# ============================================================================
# API 接口
# ============================================================================


@bp.route('/api/search')
def api_search():
    """模糊搜索单词（前缀匹配）

    V11.84：改走 `prefix_search.query_prefix`（区间扫描，走索引）。

    旧写法 `word LIKE ?` + `prefix + '%'` 有两个毛病，这次一起收掉：
      ① 计划是 **SCAN**（`LIKE` 默认大小写不敏感，用不上 BINARY 索引），
         238 万行整表扫，p95 1,209 ms；
      ② `%` / `_` 是 LIKE 的通配符，`q=%` 会返回 10 个与输入无关的词。
    现在两者都没了：`q=%` 只找真正以 `%` 开头的词（有 6,172 个非 a–z 开头的词，
    所以这不是空集合）。
    """
    prefix = request.args.get('q', '').lower().strip()
    # limit 以前直连 SQL：`limit=abc` 抛 ValueError（500）、`limit=1e8` 把全库吐出来。
    # 夹取放在 prefix_search（它是这条 SQL 的一部分），范围 [1, 200]。
    limit = prefix_search.clamp_limit(request.args.get('limit', prefix_search.DEFAULT_LIMIT))

    if not prefix:
        return jsonify({'words': []})

    conn = get_db()
    try:
        words = prefix_search.query_prefix(conn, prefix, limit)
    finally:
        conn.close()

    return jsonify({'words': words})


@bp.route('/api/word/<word>')
def api_word_full(word):
    """查询单词完整信息（元数据+关系+分类槽）"""
    word = word.lower().strip()
    start = time.time()

    conn = get_db()
    try:
        metadata = query_word_metadata(conn, word)
        relations_by_source = query_relations_by_source(conn, word)
        relations_flat = query_relations_flat(conn, word)
    finally:
        conn.close()

    return jsonify({
        'word': word,
        'metadata': metadata,
        'relations_by_source': relations_by_source,
        'relations_flat': relations_flat,
        'query_time': time.time() - start
    })


@bp.route('/api/word/<word>/metadata')
def api_word_metadata(word):
    """查询单词元数据"""
    word = word.lower().strip()
    conn = get_db()
    try:
        metadata = query_word_metadata(conn, word)
    finally:
        conn.close()
    return jsonify(metadata)


@bp.route('/api/word/<word>/relations')
def api_word_relations(word):
    """查询单词关系（按数据源分组，用各自分类槽展示）"""
    word = word.lower().strip()
    conn = get_db()
    try:
        relations = query_relations_by_source(conn, word)
    finally:
        conn.close()
    return jsonify(relations)


@bp.route('/api/word/<word>/collocations')
def api_word_collocations(word):
    """查询单词的搭配（V11.36，Brown 语料窗口共现）

    数据来自独立小库 `data/collocations.db`（`data_processing/build_collocations.py`
    构建），**不碰主库**。库不存在时返回 `available: false` 而不是报错 ——
    与词族索引同一种降级方式。
    """
    word = word.lower().strip()
    try:
        limit = int(request.args.get('limit', 8))
    except (TypeError, ValueError):
        limit = 8
    limit = max(1, min(limit, 30))
    data = collocation_query.get_collocations(word, limit, include_all=True)
    # `all_content` 是给语义韵算全量用的（未截断），**不下发给前端**：
    # 它和 `left`/`right` 里的条目重复，发出去只会让响应大一倍。
    all_content = data.pop('all_content', [])

    # 每条搭配标上极性。一次批量查完（不是 N 次建连接）。
    shown = []
    for side in ('left', 'right'):
        for group in ('content', 'function'):
            for item in data.get(side, {}).get(group, []) or []:
                shown.append(item['word'])
    polar = polarity_query.get_words(shown)
    for side in ('left', 'right'):
        for group in ('content', 'function'):
            for item in data.get(side, {}).get(group, []) or []:
                p = polar.get(item['word'].lower())
                # 只下发前端需要的字段；`polarity` 为 None 时前端必须按
                # `reason` 区分「客观 / 证据不足 / 未收录」（三件事，不许合并）。
                item['polarity'] = None if p is None else p['polarity']
                item['polarity_reason'] = None if p is None else p['reason']
                item['polarity_share'] = None if p is None else p['share']
                item['polarity_senses'] = (None if p is None
                                           else [p['n_polar'], p['n_senses']])

    # 语义韵：**只用实词**（介词/小品词没有褒贬），且用全量而不是前 8 条。
    data['prosody'] = polarity_query.compute_prosody(
        [(w, n) for w, n, _ in all_content])

    # V11.124 ⑤ 真共现例句：搭配库只有次数、没有原句，真句子只在 oewn 里。
    # **只认同一句里同时出现中心词与该搭配词**（规则见 collocation.EXAMPLE_RULE）——
    # 只含搭配词的是「搭配词自己的义项例句」，拿它冒充共现证据就是编。
    ex = oewn_query.get_examples(word)
    picked = []
    for side in ('left', 'right'):
        for group in ('content', 'function'):
            picked.extend(data.get(side, {}).get(group, []) or [])
    ex_stats = collocation_query.attach_examples(picked, word, ex.get('examples') or [])
    # 三态分开报，不许合成一个「无例句」：
    #   库不在/被关 → available=false；库在但这个词无例句 → oewn_reason='no-examples'；
    #   有候选句但一条都没同时含搭配词 → items_with_examples=0（这是「暂无」而非「没有」）。
    ex_stats['available'] = bool(ex.get('available'))
    ex_stats['oewn_reason'] = ('' if (ex.get('available') and ex.get('found'))
                               else (ex.get('reason') or ''))
    ex_stats['source'] = ex.get('source') or ''
    ex_stats['truncated_by_oewn'] = bool(ex.get('truncated'))
    data['example_stats'] = ex_stats
    return jsonify(data)


@bp.route('/api/word/<word>/cooccurrence')
def api_word_cooccurrence(word):
    """查询单词的**共现网络**（V11.45，T10 第 7 项）

    与上面的 `/collocations` **不是一件事**：
      `/collocations` 回答「这个词跟谁一起出现」（一阶，左右分侧）；
      这个接口回答「**它的那群搭配词，彼此之间谁跟谁抱团**」（语义场骨架）。

    数据源仍然是 `data/collocations.db`（**不新建库、不碰主库**），
    网络是查询时算出来的派生视图 —— 再存一份就是「一个概念两套存储」（铁律 1）。
    库不存在时返回 `available: false`，与搭配同一种降级方式。

    `nodes` 按与中心词的共现次数排序；`edges` 按 **PMI 降序**（边的次数会被词频带跑，
    实测端点平均 zipf 4.71 vs 5.10）。**边是派生的二次结论，PMI 与次数都下发**，
    前端必须能把「凭什么说它们抱团」显示出来。
    """
    word = word.lower().strip()

    def _int_arg(name, default, lo, hi):
        try:
            v = int(request.args.get(name, default))
        except (TypeError, ValueError):
            return default
        return max(lo, min(v, hi))

    nodes = _int_arg('max_nodes', cooccurrence_query.DEFAULT_MAX_NODES, 2, 40)
    edges = _int_arg('max_edges', cooccurrence_query.DEFAULT_MAX_EDGES, 1, 80)
    data = cooccurrence_query.get_cooccurrence(word, max_nodes=nodes,
                                               max_edges=edges)
    return jsonify(data)


@bp.route('/api/word/<word>/reference')
def api_word_reference(word):
    """查询单词的 ECDICT 补充信息（V11.37）

    数据来自独立小库 `data/ecdict.db`（`data_processing/build_ecdict.py` 构建），
    **不碰主库**。返回四类主库没有或极缺的信息：

      · `phonetic` —— ⚠ **英式混排记法**（`'dikʃənəri`：重音写作 `'`、长音写作 `:`，
        但**混入了 IPA 专用字符** `ʃ` / `ә` / `ɑ` —— 实测 69.59% 含这类字符，
        所以它既不是纯 ASCII 也不是标准 IPA）。**不是**主库
        `words.pronunciation` 的真 IPA（`/ˈdɪk.ʃə.nə.ɹi/`）；`phonetic_scheme`
        里写明了这一点，前端必须能标出来源，不许混在同一个字段里显示。
      · `infl.as_lemma` / `infl.as_form` —— 屈折变化（主库一张表都没有）：
        前者是「这个词的变形」，后者是「它是哪个词的变形」（查 `went` → `go`）。
      · `translation` —— 中文释义，翻译接口 503 时的离线兜底。
      · `tags` / `collins` / `oxford` / `ranks` —— 考试难度分层（纯新增）。

    库不存在时返回 `available: false`，与搭配库 / 词族索引同一种降级方式。
    """
    word = word.lower().strip()
    return jsonify(ecdict_query.get_reference(word))


@bp.route('/api/word/<word>/wordnet')
def api_word_wordnet(word):
    """查询单词的词网义项（V11.40）

    数据来自独立小库 `data/oewn.db`（`data_processing/build_oewn.py` 构建，
    Open English WordNet 2025，CC BY 4.0），**不碰主库**。

    它补的是主库**结构上补不了**的一块：主库的反义/领域/例句全挂在词形文本上，
    所以 `buy` 的反义会拿到 `cheap`（「便宜地买」那个副词义项），而不是 `sell`。
    WordNet 的 synset 天生带义项边界 —— 本接口把「反义 / 同义词集合 / 例句 / 领域」
    全部**挂在具体义项下**返回。

    ⚠ 两条不许含糊的地方：

      · **不下发 offset**。WNDB 的 offset 是文件字节偏移，OEWN 重排就变
        （与 SentiWordNet 按 offset 对齐只中 0.005%）。对外只给 `sense_key`
        （官方稳定键，`buy%2:40:00::`）与 `sense_no`。
      · **义项序号不是全局唯一的**。形容词主体(a)与卫星(s)各从 1 开始，
        卫星还按 head concept 分组 —— `cosy` 有两个 `sense_no = 1`。
        所以 `head` 随义项一起下发，前端必须能显示它。

    库不存在时返回 `available: false`，与搭配库 / ECDICT / 极性库同一种降级方式。
    """
    word = word.lower().strip()
    try:
        limit = int(request.args.get('limit', 30))
    except (TypeError, ValueError):
        limit = 30
    return jsonify(oewn_query.get_word(word, limit=limit))


@bp.route('/api/wordnet/status')
def api_wordnet_status():
    """词网库状态（V11.40）：判「库在不在 / 哪版 / 多大」，也供前端显示覆盖规模。"""
    return jsonify(oewn_query.get_status())


@bp.route('/api/word/<word>/pron-us')
def api_word_pron_us(word):
    """查询单词的**美式读音**（V11.41）

    数据来自独立小库 `data/cmudict.db`（`data_processing/build_cmudict.py` 构建，
    CMU Pronouncing Dictionary，BSD 式许可），**不碰主库**。

    它补的是音标这块的**第二套体系**：主库 `words.pronunciation` 只有 **5.88%**，
    ECDICT 那份（V11.37 `/reference`）以**英式**为主，CMUdict 是**美式**
    （源生 ARPAbet，`D IH1 K SH AH0 N EH2 R IY0`）。

    ⚠ 三条不许含糊的地方：

      · **只出转写后的 IPA，不出 ARPAbet**。ARPAbet 不是 IPA（`IH1` / `DH` / `ER0`），
        一旦进了响应，前端迟早会把它直接显示出来。转写实现在
        `web_service/us_pron.py`（唯一一份），包括「最大音节首」重音定位。
      · **转写是有损的**：三级重音照源、不标音节边界/闪音/浊化/长音；1,518 个复合词
        源里两个主重音，转写就出两个 `ˈ`（`/ˈaɪˈskɹim/`），**没有擅自降级**。
      · **一个词可能有多套读音**（`read` 现在时 `/ˈɹid/` / 过去式 `/ˈɹɛd/`，
        `the` 三套）。**全部下发**，`ipa` 只是第一条，`readings` 是全量 ——
        不许「只留第一条」的静默裁剪。

    与 `/reference` 的 `phonetic`（ECDICT 英式混排记法）是**两套体系、并列展示**，
    谁也不冒充谁；`scheme` 字段写明了这一点，前端必须标出来源。

    库不存在时返回 `available: false` + `reason: 'db-missing'`，与搭配库 /
    ECDICT / 极性库 / 词网库同一种降级方式。
    """
    word = word.lower().strip()
    return jsonify(us_pron_query.get_word(word))


@bp.route('/api/word/<word>/confusables')
def api_word_confusables(word):
    """查询单词的**易混词**（V11.126，三档⑧）：形近 / 音近。

    判据全部在 `web_service/confusables.py`（**唯一实现**），本路由只做转发。
    两条判据分开报，不揉成一个「相似度」：

      · **形近** = Damerau-Levenshtein ≤ 1（含相邻换位 —— 只算朴素编辑距离会漏
        `quiet`/`quite`，那恰恰是最经典的易混对之一）。
      · **音近** = ARPAbet **去重音**后音素序列编辑距离 ≤ 1，**0 也算**
        （`right`/`write` 音完全相同，正是要提示的那类）。
      · **`basis` 三档**：`both`（两类都像，最高置信）/ `form`（只拼写像，
        `form`/`from` 这种手误）/ `phon`（只读音像，`there`/`their` 这种同音异形）。
        只留 `both` 会漏掉后两类；三档混成一堆又让人分不清「长得像还是念得像」。

    **没有预生成索引库**：这是单点查询，「按长度分桶 + 音素变体哈希」之后
    每次只比几千个同长度候选，不存在全库两两比较。首查建索引约 0.3 秒，
    之后靠进程内缓存（按「库路径 + mtime」失效）。

    降级（铁律 10）：`cmudict.db` 不可用 → `available: false` + `reason`，
    **不拿词形编辑距离单独凑答案**（没有音标就判不了音近，也就没有易混词）；
    `wordfreq.db` 不可用不阻断，只把 `sort_by` 从 `zipf` 降成 `dist`。
    """
    return jsonify(confusables_query.get_confusables(word))


@bp.route('/api/confusables/status')
def api_confusables_status():
    """易混词库状态（V11.126）：判「音标库在不在 / 索引建了没 / 上限与口径」。

    这条接口存在的理由和 `/api/degree-scale/status` 一样：让「为什么查某个词
    没有易混词」有据可查 —— 可能是缺库、可能是词不在 cmudict、也可能是
    长度在 3~24 之外（口径不覆盖）。
    """
    return jsonify(confusables_query.get_status())


@bp.route('/api/pron-us/status')
def api_pron_us_status():
    """美式读音库状态（V11.41）：判「库在不在 / 多大 / 哪一版」，也供前端显示覆盖规模。"""
    return jsonify(us_pron_query.get_status())


@bp.route('/api/degree-scale/status')
def api_degree_scale_status():
    """程度级阶库状态（V11.73）：规模 / 三源条数 / 上游与许可 / 排序口径。

    「范围」比「可用」重要得多：这个库只覆盖 **447 个词形**，
    所以这一条接口存在的意义就是让「为什么随手查一个词看不到级阶」有据可查。
    """
    return jsonify(degree_query.status())
