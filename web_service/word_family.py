#!/usr/bin/env python3
"""
word_family.py（V11.15）—— 词族学习路径：学会一个词根，一次带走一整族单词

解决的问题：
    词源数据里其实已经有完整的同根关系，但它藏在 460 万行的 relations 表里，
    而且指向的是拉丁语/古希腊语的中间形态（portō / portāre / portātor / portābilis），
    直接按字符串反查是查不出词族的：
        - 用 'port' 反查只能得到 airport / carport / heliport（"港口"这一族）
        - import / export / transport / report 指向的是 portō / portāre，串不起来
    本模块把这些形态**归一到同一个词干**（都变成 port），建成一张小反查表，
    于是查 portable 可以直接给出 port 家族的全部成员。

为什么用独立的小库（data/word_family.db）而不是在主库里加索引：
    1. 主库 4GB、是构建产物，改它有风险；派生表放在独立文件里，随时可删可重建
    2. 与 vocab_sync 的做法一致（单词本也是独立库）
    3. 主库缺 (target, relation_type) 复合索引，按 target 反查要 2.9 秒全表扫；
       建成反查表后查询是毫秒级

离线建索引（约 20-30 秒，只需跑一次）：
    venv_rag/Scripts/python.exe web_service/word_family.py --build

对外接口（Blueprint，挂载在 /api/word-family）：
    GET /api/word-family/status                  -> {ready, stems, pairs, db}
    GET /api/word-family/<word>?limit=20         -> {word, roots, roots_ignored, family_kind, members}
                                                    family_kind: root(同族) / affix(只剩词缀词根，
                                                    已如实降级标注) / none
    GET /api/word-family/<word>/roots            -> 该词自己的词干列表（调试用）
"""

# ---------------------------------------------------------------------------
# 控制台输出安全化（V11.16 修 P1「服务启动即崩」）
# 本模块既被 web_api 导入，也可单独跑（python word_family.py --build），
# 建索引时会把中文进度打到 stdout —— 一旦输出被重定向就会崩，所以自己保证安全。
# 详见 console_io.py 顶部。
# ---------------------------------------------------------------------------
from console_io import make_console_safe

make_console_safe()

import argparse
import json
import logging
import os
import paths   # V11.77：路径唯一出口
import re
import sqlite3
import opendb
import sys
import time
import unicodedata
from collections import Counter

from flask import Blueprint, jsonify, request

import brown_corpus  # 语料读取的唯一实现（V11.36）
import zipf as zipf_query  # 当代词频的唯一查询路径（V11.39）
from db_switch import DbPath  # 三态开关的唯一实现（V11.72 补上本模块）

LOG = logging.getLogger(__name__)

# V11.72：三个库路径统一成 `db_switch` 的三态（未设置 / **关闭** / 指定）。
# ⚠️ 以前是裸的 `_MAIN_DB = None` + 各处 `if not _FAMILY_DB` ——
#    「关掉」和「没设置」是同一个值，与 V11.60 修的那 6 个源同一个病。
#    本模块还有个**独有的**变体：`_ZIPF_DB or _default_zipf_db()` 会把「关闭」
#    **悄悄变回默认路径** → `--wordfreq-db off` 只关了主接口、词族排序照常在用，
#    而且 `/api/word-family/status` 还报 `zipf_available: True`（半关 + 谎报）。
_MAIN_DB = DbPath(None)      # 主库（大，只读）—— 默认 None：CLI 必须显式给
_FAMILY_DB = DbPath(None)    # 派生反查库（小，可重建）—— 默认 None：不猜路径
_BROWN_ZIP = None    # 词频语料（可选；缺失时排序退化为「义项数优先」）
_OANC_ZIP = None     # 现代语料（V11.43；可选，缺了就退回 Brown 一家）
# `_ZIPF_DB` 的默认值保留旧契约（不设就用 `data/wordfreq.db`），但 **关闭时不回落**。
_ZIPF_DB = DbPath(lambda: _default_zipf_db())  # lambda：函数定义在下方
_READY = None

# ---------------------------------------------------------------- 词干归一

# 拉丁语 / 古希腊语常见屈折后缀。只剥"能让同族词收敛到同一词干"的那些，
# 不去碰真正的词根本体（因此要求剥完之后长度 >= 3）。
_ENDINGS = [
    'abilitatis', 'abilitatum', 'abilitatibus', 'abilitatem', 'abilitate',
    'abilium', 'abilitas', 'abilis', 'abilem', 'abili', 'abilia', 'abile',
    'ationis', 'ationem', 'atione', 'ationes', 'ationum', 'atio',
    'atoris', 'atorem', 'atore', 'atores', 'atorum', 'ator',
    'antis', 'antem', 'antia', 'antium', 'antes', 'ans',
    'entis', 'entem', 'entia', 'entium', 'entes', 'ens',
    'andi', 'ando', 'andum', 'andus', 'anda', 'andae', 'andam',
    'ibus', 'iorum', 'iarum', 'ium', 'iis', 'ia', 'ii', 'io', 'is', 'os', 'on',
    'are', 'ari', 'atus', 'atum', 'ata', 'ate',
    'ere', 'eri', 'iri', 'itus', 'itum', 'ita', 'ire',
    'us', 'um', 'ae', 'em', 'en', 'es', 'a', 'o', 'e', 'i',
]
_ENDINGS = sorted(set(_ENDINGS), key=len, reverse=True)   # 长后缀优先

_MIN_STEM = 4     # 词干最短长度：用来滤掉 re- / -er / in 这类词缀
_MIN_KEEP = 3     # 剥后缀后至少要剩下这么长


# ---------------------------------------------------------------- 词根 / 词缀判定（V11.28）

# 为什么需要这一层：词缀一旦被当成词根，它就会**冒充「同族关系」**。
#   happiness 的词根里有个 ness（一张 1.08 万词的「家族」），于是它的「同族词」
#   被排成 business / darkness / weakness / consciousness…，真正的 happy 被挤到第 2 位；
#   portable 的词根里有 abl，于是「同族词」成了 available / able / considerable / reasonable。
#   实测（tests/measure_family_quality.py）：写死的 40 个词里 **11 个（28%）** 中招，
#   movement / development / hopeless / readable / careless 全在内。
#
# 两条判据 —— **都是量出来的，不是拍脑袋**：
#   ① 规模上限：82 个真词根样本实测最大是 pseud=1292，
#      而词缀/重构形最小是 bil=1451 / azi=1452 / likaz=1467 ——
#      [1292, 1451] 这一段是**空的**，1400 就落在这条缝里。
#      上限还能一次兜住**没法枚举**的东西：PGmc/PIE 重构形 yet(6217) / idd(3081) /
#      atjan(2675) / assuz(2674) / ehyet(1863)…，没人能把它们列全，但规模都很大。
#   ② 词缀表：**只补 674–1394 这一段**。这一段词缀与真词根混在一起、规模本身分不开
#      （hood 674 是后缀，可 phot 1181、form 665 都是真词根）。
#      超过上限的那批（ness / lik / abl / less / ant / alis / ally…）不必再逐个列，判据①已覆盖。
#
# ⚠️ **不要把 rules/morpheme_variant_rules.json 直接当停用表**：它列的是**前缀**变体，
#   实测绝大多数规模很小、其实是**合法的具体词根** —— sum(91) 的成员是
#   absume / assume / assumption / consumable（拉丁 sumere「取」这一族），
#   por(103) 是 pore 族、com(68) 是 come 族、con(86) 是 cone 族。
#   一刀切丢掉会**毁掉真词族**。它 15 组前缀里只有 super / inter / trans 三组规模 >800，
#   而这三个都已经落在判据①的上限里了（量出来的结论见 measure_family_quality.py）。
MAX_ROOT_FAMILY = 1400

AFFIX_STEMS = frozenset({
    'hood', 'ment', 'ship', 'som',          # 派生后缀 -hood / -ment / -ship / -some
    'ical', 'ability', 'acioun',            # 派生后缀 -ical / -ability / -ation 的中古拼法
    'iser', 'isen', 'ist',                  # 动词/名词派生后缀
    'trans', 'under', 'counter', 'poly',    # 前缀 trans- / under- / counter- / poly-
})


# ---------------------------------------------------------------- 拉丁前缀归一（V11.30）

# 为什么需要这一层：**词源链里只给了「带前缀的拉丁形态」的词，归不出词根**。
#   import 的词源里有 portō        -> 归出 port ✓
#   report 的词源里有 portāre      -> 归出 port ✓
#   export 的词源里**只有 exportare** -> 归出 export ✗（port 丢了）
#   support 的词源里**只有 supportō**  -> 归出 support ✗
# 于是查 port 这一族时，export / support 这两个高频词永远不出现（T3 卡上挂了很久的一条口子）。
#
# ⚠️ **不能拿一张前缀表做字符串剥离**（铁律 #9）。实测教训：
#   宽口径前缀表（56 个）+ 只要求「剥完的词干是已有词根且字面在词里」时，
#   新增 6.3 万对、覆盖 11.8% 的词，接上的头号词根竟是 `jan` +2677（例词 `abandonedness`）
#   —— 全是字母巧合。即使再加「只救没族的词 + 纯字母词 + 词根规模>=20」，
#   仍有 `adespota→spot`、`africa→ric`、`acadia→cad` 这类误接。
#
# 三条**量出来的**判据（见 tests/measure_family_prefix_gap.py）：
#   ① **chain**：剥掉前缀后剩下的形态，必须**本身就是语料的某个 target**
#      （`exportare` 剥 `ex` → `portare`，而 `portare` 正是 `report` 的词源 target）。
#      这不猜前缀，而是问「语料自己承不承认这个形态」。
#   ② **对齐**：词根必须**正好从被剥前缀的位置开始**（`export` 剥 `ex` 后 `port` 就在开头）。
#      只要求「字面在词里某处」时，`adespota` 会被 `de` 剥出 `spot`。
#   ③ **不准接前缀形体**：剥出来的词根不许本身是前缀（否则 `expert` 会接上 `per`(699)）。
#   前缀表只保留样例复核后干净的 17 个 —— 同化形（im-/com-/ac-/col-/cor-…）噪音明显，
#   只留 `sup`（`support` 必需）。
PREFIX_STEMS = ('trans', 'inter', 'dis', 'pre', 'per', 'pro', 'sub', 'sup',
                'ex', 'de', 'in', 're', 'co', 'ec', 'ob', 'ab', 'ac')

# 前缀形体全集（**含同化形**）：用来做判据 ③ 的反向守卫。
# 这不是「停用词表」，而是一句事实：这些串本身是前缀，不能同时充当词根。
PREFIX_LIKE = frozenset(PREFIX_STEMS) | frozenset((
    'sup', 'sus', 'suc', 'suf', 'sug',
    'im', 'il', 'ir',
    'com', 'col', 'cor',
    'ef', 'ag', 'af', 'ap', 'ar', 'as', 'at', 'al', 'an', 'em', 'en',
    'sub', 'ob', 'oc', 'op', 'of', 'post', 'ante',
    'intro', 'retro', 'contra', 'circum', 'circu', 'extra', 'ambi',
))

PREFIX_ROOT_MIN = 20   # 被接上的词根最小规模（`pect`(13) 太小、`port`(191) 够格）


def _stem_sizes(stems):
    """批量取词干规模（该词干在 family_stems 里挂着多少个词）—— 判词缀/词根的唯一信号。"""
    out = {}
    stems = [s for s in stems if s]
    if not stems:
        return out
    conn = _family_conn()
    try:
        for i in range(0, len(stems), 500):
            chunk = stems[i:i + 500]
            marks = ','.join('?' * len(chunk))
            for r in conn.execute(
                    'SELECT stem, COUNT(*) AS n FROM family_stems WHERE stem IN (%s) '
                    'GROUP BY stem' % marks, chunk):
                out[r['stem']] = r['n']
    finally:
        conn.close()
    return out


def classify_roots(roots, sizes=None):
    """把词根分成「能当词根用」与「其实是词缀 / 太泛滥」两拨。

    返回 (usable, ignored)。ignored 的每项是 {'stem','size','reason'}，
    reason ∈ {'affix'（在派生词缀表里）, 'too_common'（规模超上限）}。

    为什么把「被判掉的理由」也返回：前端要能说明白「为什么这族看起来变少了」，
    静默丢词根和静默污染一样不可接受。
    """
    if sizes is None:
        sizes = _stem_sizes(roots)
    usable, ignored = [], []
    for s in roots:
        n = sizes.get(s, 0)
        if s in AFFIX_STEMS:
            ignored.append({'stem': s, 'size': n, 'reason': 'affix'})
        elif n > MAX_ROOT_FAMILY:
            ignored.append({'stem': s, 'size': n, 'reason': 'too_common'})
        else:
            usable.append(s)
    return usable, ignored


def normalize(target):
    """去掉附加符号与标记：portāre -> portare，*per- -> per，-able -> able"""
    s = unicodedata.normalize('NFKD', str(target))
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace('*', '').strip().strip('-')
    return re.sub(r'[^a-z]', '', s)      # 顺带去掉 *terh₂- 里的下标数字


def _stem_norm(s):
    """已经过 normalize() 的串 -> 词干。过短（词缀）或剥完不成词的返回空串。"""
    if len(s) < _MIN_STEM:
        return ''
    for e in _ENDINGS:
        if len(s) - len(e) >= _MIN_KEEP and s.endswith(e):
            return s[:-len(e)]
    return s


def stem_of(target):
    """归一到词干：portō / portāre / portātor / portābilis / portus -> port
    过短（词缀）或剥完不成词的返回空串，由调用方丢弃。"""
    return _stem_norm(normalize(target))


def _prefix_variants_norm(s, forms):
    """判据①②的候选产出（s 必须是 normalize() 之后的串）。返回 [(prefix, stem), ...]。"""
    out, seen = [], set()
    for p in PREFIX_STEMS:
        if len(s) <= len(p) or not s.startswith(p):
            continue
        r = s[len(p):]
        if len(r) < _MIN_STEM or r not in forms:
            continue
        st = _stem_norm(r)
        if st and st not in seen:
            seen.add(st)
            out.append((p, st))
    return out


def prefix_variants(target, forms):
    """剥拉丁前缀后「落回语料自己承认的形态」的候选词根（纯函数，供单测）。

    forms = {normalize(target): 出现次数}，由 build_index 第一遍扫描产出；
    传入空 dict 就恒返回 []（= 关闭这一层）。
    """
    return _prefix_variants_norm(normalize(target), forms)


def prefix_link_ok(stem, word, prefix, sizes):
    """前缀归一连接的**准入判据**（纯函数，便于单测与反向约束）。

    sizes = {stem: 规模}。六条缺一不可：
      · 词根不许本身是前缀形体（PREFIX_LIKE）
      · 必须是「能当词根用」的（规模 <= MAX_ROOT_FAMILY 且不在 AFFIX_STEMS）
      · 规模 >= PREFIX_ROOT_MIN
      · 字面出现在词里
      · 正字法对齐：正好从被剥前缀的位置开始
    """
    if stem in PREFIX_LIKE:
        return False
    n = sizes.get(stem, 0)
    if not (0 < n <= MAX_ROOT_FAMILY) or stem in AFFIX_STEMS:
        return False
    if n < PREFIX_ROOT_MIN:
        return False
    if stem not in word:
        return False
    if not (word.startswith(prefix) and word[len(prefix):].startswith(stem)):
        return False
    return True


# ---------------------------------------------------------------- 库路径

def set_main_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（回到默认，本模块是 None）。"""
    _MAIN_DB.set(path)


def set_family_db(path):
    """路径三态；`OFF` 时 `is_ready()` 必须是 False 且 `status.db` 不许是字符串 `'off'`。"""
    global _READY
    _FAMILY_DB.set(path)
    _READY = None


def set_brown_zip(path):
    """词频语料（Brown 语料 zip）。不设则用仓库自带路径；文件缺失时自动降级。"""
    global _BROWN_ZIP
    _BROWN_ZIP = path


def set_oanc_zip(path):
    """现代语料（OANC 的 XCES zip）。不设则用仓库自带路径；文件缺失时只留 Brown。"""
    global _OANC_ZIP
    _OANC_ZIP = path


def set_zipf_db(path):
    """当代词频库（`data/wordfreq.db`）。三态：路径 / `OFF`（关闭）/ `None`（回到默认）。

    **不把它并进 `_FAMILY_DB`**：两个库两个来源、两种单位（Zipf 值 vs 语料次数），
    并进一张表就等于给「两个信号怎么并用」埋一个说不清的默认值。

    ⚠️ 关闭**不许回落默认路径** —— 以前 `_ZIPF_DB or _default_zipf_db()` 就是这么
    把 `--wordfreq-db off` 变成「只关了主接口」（V11.72）。
    """
    _ZIPF_DB.set(path)


def main_db_path():
    """主库实际路径；未设置 / 关闭时是 None。"""
    return _MAIN_DB.path()


def family_db_path():
    """词族库实际路径；**关闭时是 None**（不是默认路径，也不是字符串 `'off'`）。"""
    return _FAMILY_DB.path()


def zipf_db_path():
    """词频库实际路径；**关闭时是 None**。"""
    return _ZIPF_DB.path()


def _default_zipf_db():
    return paths.data_path('wordfreq.db')


def default_family_db():
    """默认词族库路径（`data/word_family.db`）—— **只给「命令行没传这个开关」时用**。

    ⚠️ 为什么不把它写成 `_FAMILY_DB` 的默认值：那会让「导入模块」本身就等于
    「默认开了词族」，库/守卫里 `is_ready()` 会突然变 True（行为变化）。
    三态里 **未设置 ≠ 默认** 这条区分必须留在调用方：
    `web_api` 明确地「没传 → 用默认」，库则「没设置 → 就是没配」。
    """
    return paths.data_path('word_family.db')


def _default_brown_zip():
    return paths.data_path('sources', 'brown.zip')


def _main_conn():
    p = _MAIN_DB.path()
    if not p or not os.path.exists(p):
        raise RuntimeError('主库未配置或不存在：%s' % p)
    return opendb.connect_ro(p, row=True)


def _family_conn():
    p = _FAMILY_DB.path()
    if not p:
        raise RuntimeError('词族库未配置或已关闭（--family-db off）')
    return opendb.connect_ro(p, row=True)


def _family_conn_rw():
    """建索引专用：可写连接。

    查询路径必須只读；但 `--build` 要 DROP/CREATE/INSERT，用 `connect_ro`
    会得到「unable to open database file」（文件还不存在）或
    「attempt to write a readonly database」（文件已存在）。
    """
    p = _FAMILY_DB.path()
    if not p:
        raise RuntimeError('词族库未配置或已关闭（--family-db off）')
    return opendb.connect_rw(p, row=True)


# ---------------------------------------------------------------- 建索引

def _add_prefix_links(conn, forms, batch=50000, verbose=True):
    """第二遍扫描：把「词源只给了带前缀的拉丁形态」的词接回已知词根。

    产出形如 (port, export) 的边写进 family_stems，与第一遍的边同一个表 ——
    这样 `get_roots()` / `get_family()` 两条通路**共用一份事实**，不需要各自再算一遍。

    ⚠️ 这一层**永远不发明新词根**：`prefix_link_ok()` 要求落点必须已经是语料里
    存在的合法词根（规模 >= PREFIX_ROOT_MIN），所以它只会「把词接到已有词根上」，
    不会凭空造出 `jan` 这种假词根（这正是宽口径剥离首轮翻车的方式）。

    返回新增的对数。
    """
    # 规模以**第一遍**的结果为准（确定性）：否则第二遍边加边变，判据会随扫描顺序漂移。
    sizes = {r[0]: r[1] for r in
             conn.execute('SELECT stem, COUNT(*) AS n FROM family_stems GROUP BY stem')}

    src = _main_conn()
    rows, written = [], 0
    try:
        cur = src.execute(
            "SELECT word, target FROM relations WHERE relation_type = 'etymology_relation'")
        while True:
            chunk = cur.fetchmany(batch)
            if not chunk:
                break
            for r in chunk:
                w = (r['word'] or '').strip().lower()
                if not w or ' ' in w or '-' in w or not w.isalpha():
                    continue          # 第二遍额外要求纯字母：`'cept` / `/b/tard` 这类伪词条不算词
                for p, st in _prefix_variants_norm(normalize(r['target']), forms):
                    if not prefix_link_ok(st, w, p, sizes):
                        continue
                    rows.append((st, w))
            if len(rows) >= batch:
                before = conn.total_changes
                conn.executemany(
                    'INSERT OR IGNORE INTO family_stems (stem, word) VALUES (?, ?)', rows)
                conn.commit()
                written += conn.total_changes - before      # 只算真正插入的（被 IGNORE 的不算）
                rows = []
        if rows:
            before = conn.total_changes
            conn.executemany(
                'INSERT OR IGNORE INTO family_stems (stem, word) VALUES (?, ?)', rows)
            conn.commit()
            written += conn.total_changes - before
    finally:
        src.close()
    if verbose:
        print('  前缀归一：新增 %d 对（词源只给带前缀形态的词接回已知词根）…' % written)
    return written


def build_index(batch=50000, verbose=True):
    """扫描 relations 里的 etymology_relation，建 (stem, word) 反查表。

    幂等：每次重建都是先 DROP 再 CREATE。
    返回 (词干数, 记录对数, 用时秒)。
    """
    if not family_db_path():
        raise RuntimeError('请先调用 set_family_db()')
    d = os.path.dirname(os.path.abspath(family_db_path()))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)

    t0 = time.time()
    conn = _family_conn_rw()
    try:
        conn.execute('DROP TABLE IF EXISTS family_stems')
        conn.execute('''CREATE TABLE family_stems (
                            stem TEXT NOT NULL,
                            word TEXT NOT NULL
                        )''')
        conn.commit()
    finally:
        pass

    seen = set()
    forms = {}          # normalize(target) -> 出现次数（第二遍判「真基形」用）
    rows = []
    written = 0
    src = _main_conn()
    try:
        cur = src.execute(
            "SELECT word, target FROM relations WHERE relation_type = 'etymology_relation'"
        )
        while True:
            chunk = cur.fetchmany(batch)
            if not chunk:
                break
            for r in chunk:
                w = (r['word'] or '').strip().lower()
                if not w or ' ' in w or '-' in w:
                    continue                      # 丢掉短语与带连字符的
                f = normalize(r['target'])
                if len(f) >= _MIN_STEM:
                    forms[f] = forms.get(f, 0) + 1
                s = _stem_norm(f)
                if not s:
                    continue
                key = (s, w)
                if key in seen:
                    continue
                seen.add(key)
                rows.append(key)
            if len(rows) >= batch:
                conn.executemany('INSERT INTO family_stems (stem, word) VALUES (?, ?)', rows)
                conn.commit()
                written += len(rows)
                if verbose:
                    print('  已写入 %d 对…' % written)
                rows = []
        if rows:
            conn.executemany('INSERT INTO family_stems (stem, word) VALUES (?, ?)', rows)
            conn.commit()
            written += len(rows)
    finally:
        src.close()

    # ---------------------------------------------------------- 第二遍：拉丁前缀归一（V11.30）
    # 必须先建 UNIQUE 索引：第二遍产出的边可能与第一遍重合
    # （report 本来就有一条 (port, report)，前缀归一会再算出一条同样的），靠 INSERT OR IGNORE 去重。
    # 只在「前缀边」这里用它；第一遍的写入路径（含去重集合）一字未动。
    conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_family_pair ON family_stems(stem, word)')
    conn.commit()
    n_extra = _add_prefix_links(conn, forms, batch, verbose)

    conn.execute('CREATE INDEX IF NOT EXISTS idx_family_stem ON family_stems(stem)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_family_word ON family_stems(word)')
    conn.commit()
    n_stems = conn.execute('SELECT COUNT(DISTINCT stem) FROM family_stems').fetchone()[0]

    # 词频表是排序信号，和反查表同批建；语料缺失只会降级，不会让建索引失败
    n_freq = build_freq_table(conn, verbose=verbose)
    conn.close()

    global _READY
    _READY = True
    dt = time.time() - t0
    if verbose:
        print('建索引完成：%d 个词干 / %d 对基础关系 + 前缀归一新增 %d 对 = %d 对，用时 %.1fs'
              % (n_stems, written, n_extra, written + n_extra, dt))
    return n_stems, written, dt


def is_ready():
    """反查表是否已建好（结果缓存，避免每次请求都去查库）"""
    global _READY
    if _READY is True:
        return True
    _p = family_db_path()          # V11.72：关闭时是 None，不是字符串 'off'
    if not _p or not os.path.exists(_p):
        _READY = False
        return False
    try:
        conn = _family_conn()
        n = conn.execute('SELECT COUNT(*) FROM family_stems').fetchone()[0]
        conn.close()
        _READY = n > 0
    except Exception:
        _READY = False
    return _READY


# ---------------------------------------------------------------- 词频表（排序信号）


def count_words(text):
    """把一段英文文本切成词形并计数 —— **只算小写形式**。

    为什么只算小写：语料里地名/人名只会以大写出现（Newport、Portland、Brown），
    而普通名词在句中必然有小写形式（"the port of Boston"）。所以「出现过全小写形式」
    本身就是一条便宜又有效的「这不是专有名词」证据 —— 补上了主库 pos_list 只标 `noun`
    而漏标 `name` 的那个缺口（oporto 被标了 name，newport 却没标）。

    V11.36 起切词交给 `brown_corpus.tokenize()`（唯一实现）：`brown.zip` 是**带词性
    标注**的 Brown（`The/at Fulton/np-tl`），旧实现用 `[A-Za-z]+` 直接硬切，会把
    `np`/`tl`/`nn` 这些标签当成单词数进去（`word_freq` 里频次第一曾是 `nn` 的
    169,970 次）。纯文本调用的语义**保持不变**（`tests/test_word_family.py` 第 7 节）。"""
    cnt = Counter()
    for word, _tag in brown_corpus.tokenize(text or ''):
        if word.islower():
            cnt[word] += 1
    return cnt


def _brown_zip_path(zip_path=None):
    return zip_path or _BROWN_ZIP or _default_brown_zip()


def _oanc_zip_path(zip_path=None):
    """OANC 路径 —— 指定了就不猜，没指定就用默认位置（`union_sources` 会验存在）。"""
    return zip_path or _OANC_ZIP or brown_corpus.default_oanc_zip()


def build_freq_table(conn, zip_path=None, oanc_zip=None, written_only=True,
                     verbose=True):
    """把语料词频灌进 `word_freq` 表 —— 词族排序的第二信号（第一信号是 Zipf）。

    为什么需要它：没有词频时只能靠「词短优先」当次序，结果 `port` 的词族排在最前的是
    aport / porta / porty（冷僻、单义项），而 transport 掉到第 122 名、portable 第 67 名，
    全被 limit 截掉 —— 学习者要的恰好是那批常用词。

    语料缺失不算错误：建一张空表，排序自动退化为「义项数优先」。
    返回写入的词条数。

    V11.36 起**读哪些文件、怎么切 token 都交给 `brown_corpus`**：旧实现在
    `z.namelist()` 上无脑遍历，把 `CONTENTS` / `cats.txt` / `README` 三个元数据文件
    也当语料数了（`words` / `quotes` / `permission` / `typographical` 凭空多出几百次）。

    V11.43 起语料从「1961 年 Brown 一家（1M token）」换成「Brown + OANC 书面
    （10.6M token）」，与搭配库（V11.42）同一口径 —— **哪些语料、怎么切，问
    `brown_corpus.union_sources`，这里不抄第二份清单**（规则 1）。
    换的收益是覆盖率：随机 4,000 个词族成员，命中率 3.77% → 8.68%；
    出镜最多的前 2 万个成员 18.89% → 34.74%（`tests/measure_family_freq_oanc.py`）。
    """
    conn.execute('DROP TABLE IF EXISTS word_freq')
    conn.execute('CREATE TABLE word_freq (word TEXT PRIMARY KEY, freq INTEGER NOT NULL)')
    conn.commit()

    sources = brown_corpus.union_sources(_brown_zip_path(zip_path),
                                         _oanc_zip_path(oanc_zip),
                                         written_only, keep_case=True)
    names = '+'.join(nm for nm, _f in sources)
    if not sources:
        if verbose:
            print('词频语料一个都没有（Brown=%s / OANC=%s）——排序退化为「义项数优先」'
                  % (zip_path, oanc_zip))
        return 0

    cnt = Counter()
    for name, factory in sources:
        n_sent = 0
        for sent in factory():
            for word, _tag in sent:
                if word.islower():  # 只数全小写形式（专有名词判据，见 count_words）
                    cnt[word] += 1
            n_sent += 1
        if verbose:
            print('  %s：%s 句' % (name, format(n_sent, ',')))
    if verbose:
        print('语料：%s / %s 个 token（小写）' % (names, format(sum(cnt.values()), ',')))

    # 只留出现 >= 2 次的词：语料里一次性出现的多半是拼写变体，噪声不值得占表
    rows = [(w, c) for w, c in cnt.items() if len(w) >= 2 and c >= 2]
    conn.executemany('INSERT OR REPLACE INTO word_freq (word, freq) VALUES (?, ?)', rows)
    conn.commit()
    if verbose:
        print('词频表已建：%d 个词（语料 %s）' % (len(rows), names))
    return len(rows)


def _freq_map(words):
    """批量取词频。老库没有 word_freq 表时返回空 dict（调用方自动降级）。"""
    out = {}
    if not words:
        return out
    conn = _family_conn()
    try:
        for i in range(0, len(words), 500):
            chunk = words[i:i + 500]
            marks = ','.join('?' * len(chunk))
            try:
                cur = conn.execute('SELECT word, freq FROM word_freq WHERE word IN (%s)' % marks,
                                   chunk)
            except opendb.OperationalError:
                return {}          # 表不存在 = 索引是旧版建的，降级
            for r in cur.fetchall():
                out[r['word']] = r['freq']
    finally:
        conn.close()
    return out


def _zipf_map(words):
    """批量取**当代**词频（Zipf 值 + 档位）。库不在时返回空 dict（调用方降级）。

    ⚠️ 与 `_freq_map` 是**两个不同的信号**，不许合并成一个数：
      `word_freq.freq`  书面语料（Brown+OANC）里的**次数**（整数，67,331 个词形）
      `zipf`            wordfreq 的 **Zipf 值**（浮点 0–8，289,023 个词形）
    切换的理由是覆盖率：抽样 400 个词族的 5,719 个成员里，**5,486 个（95.93%）
    在 1961 年的 Brown 里频次为 0** —— 旧的第一信号对 96% 的成员根本不存在，
    它们实际是在按「义项数」排。
    """
    p = _ZIPF_DB.path()
    if not p:
        # 关闭 = **没有**词频信号，排序退回「语料词频 → 义项数」。
        # 不能只传 path=None 就走人：`zipf_query` 那边会回落到它自己的默认库，
        # 于是「关掉」被下游悄悄接回去（V11.72 量到的半关就是这里）。
        return {}
    return zipf_query.get_words(words, path=p)


def _count_senses(raw):
    """义项数。definitions 列是 JSON 数组，元素数即义项数 —— 词频缺位时的第二信号。"""
    if not raw:
        return 0
    try:
        arr = json.loads(raw)
        return len(arr) if isinstance(arr, list) else 1
    except Exception:
        return 1


def _rank_key(cand, shared_stems, zipf=0.0, freq=0, senses=0):
    """排序键（越小越靠前）：**常用词优先**。

    依次比：当代词频（Zipf）-> 1961 Brown 次数 -> 义项数 -> 共享词干数 -> 词长 -> 词形。

    **为什么 Zipf 排第一、语料次数排第二（而不是反过来、也不是把两者相加）**：
      ① 覆盖率：**同一批**随机 4,000 个词族成员，语料频次为 0 的比例
         96.2%（旧 Brown 口径）→ 91.3%（Brown+OANC）—— 词族的长尾是派生词，
         10M 级语料也只多盖住 5 个百分点，所以语料次数打头依然会让多数成员没有信号；
      ② 时代：wordfreq 是 Wikipedia + 字幕 + 新闻 + Twitter 的当代语料，
         正好补上 `internet` / `smartphone` 这类词；
      ③ **两者单位不同，不许相加**（Zipf 是对数值 0–8，语料次数是整数）：所以这里
         只做**字典序**比较，量纲不一致的两项永远不会被加到一起；
      ④ 语料次数仍然有用 —— Zipf 只有 **562 个不同取值**，长尾里几千个词并列
         （zipf 1.01 上就有 3,507 个词），此时用语料次数做次级判据比用义项数更贴近
         「有多常用」。语料变大（1M → 10.6M token）之后，这一档能分开的词更多了。
    ⑤ 两者都没有时，退化路径与 V11.18 完全一致（义项数 -> 共享词干数 -> 词长），
       所以缺库不会让排序随机化，只是回到旧口径。
    """
    return (-zipf, -freq, -senses, -len(shared_stems), len(cand), cand)


def _candidate_meta(words):
    """批量取候选词的音标 / 首条释义 / 义项数 / 是否专有名词（按词聚合多行）。

    一个词在主库里可能有多行（来自 kaikki / wordnet / unimorph 等不同源），
    义项数取各源最大值而不是累加 —— 否则多源词会被自己的重复计数抬高。
    """
    out = {}
    proper_only = set()
    if not words:
        return out
    src = _main_conn()
    try:
        for i in range(0, len(words), 400):
            chunk = words[i:i + 400]
            marks = ','.join('?' * len(chunk))
            rows = src.execute(
                "SELECT word, pronunciation, definitions, pos_list FROM words "
                "WHERE word IN (%s) AND definitions IS NOT NULL AND definitions != ''" % marks,
                chunk).fetchall()
            for r in rows:
                w = r['word']
                if _is_proper_noun(r['pos_list']):
                    proper_only.add(w)          # 只要还有一行非专有，这个词就留下
                    continue
                proper_only.discard(w)
                n = _count_senses(r['definitions'])
                cur = out.get(w)
                if cur is None:
                    out[w] = {
                        'phonetic': _first_phonetic(r['pronunciation']),
                        'meaning': _first_definition(r['definitions']),
                        'senses': n,
                    }
                else:
                    cur['senses'] = max(cur['senses'], n)
    finally:
        src.close()
    for w in proper_only - set(out):
        out[w] = {'proper': True, 'phonetic': '', 'meaning': '', 'senses': 0}
    return out


# ---------------------------------------------------------------- 查询

def _first_definition(raw):
    """definitions 列是 JSON 数组：[{"pos":"noun","text":"..."}]，取第一条释义"""
    if not raw:
        return ''
    try:
        arr = json.loads(raw)
        if isinstance(arr, list) and arr:
            for it in arr:
                if isinstance(it, dict) and it.get('text'):
                    return '%s%s' % (('[%s] ' % it['pos']) if it.get('pos') else '', it['text'])
    except Exception:
        return str(raw)[:80]
    return ''


def _first_phonetic(raw):
    if not raw:
        return ''
    try:
        arr = json.loads(raw)
        if isinstance(arr, list) and arr:
            return arr[0] if isinstance(arr[0], str) else ''
        if isinstance(arr, str):
            return arr
    except Exception:
        return str(raw)[:40]
    return ''


def get_roots(word):
    """某词自己的词干（用于展示"这个词由哪些词根构成"）"""
    w = (word or '').strip().lower()
    if not w:
        return []
    conn = _main_conn()
    try:
        rows = conn.execute(
            "SELECT target FROM relations WHERE word = ? AND relation_type = 'etymology_relation'",
            (w,)
        ).fetchall()
    finally:
        conn.close()
    out, seen = [], set()
    for r in rows:
        s = stem_of(r['target'])
        if s and s not in seen:
            seen.add(s)
            out.append(s)

    # 【拉丁前缀归一（V11.30）】把索引里属于这个词的额外词根并进来。
    # 例如 export -> {export, port}：`port` 这条边是 build_index 第二遍算出来的。
    # 这里**不重算前缀逻辑**，只读索引 —— 单一实现，避免两处判据漂移。
    if is_ready():
        fconn = _family_conn()
        try:
            for r in fconn.execute('SELECT stem FROM family_stems WHERE word = ?', (w,)):
                s = r['stem']
                if s and s not in seen:
                    seen.add(s)
                    out.append(s)
        finally:
            fconn.close()
    return out


def _has_freq_table():
    """语料词频表在不在。**别用 `bool(freq)` 判**：那一族的候选可能一个都不在语料里
    （`crypt` 族 184 个成员命中 0 个），于是「信号有没有」会被读成「这一族有没有命中」，
    同一个库在不同词族上给出不同的 ranking 代码。"""
    try:
        conn = _family_conn()
    except Exception:
        return False
    try:
        conn.execute('SELECT 1 FROM word_freq LIMIT 1').fetchone()
        return True
    except opendb.OperationalError:
        return False
    finally:
        conn.close()


def _make_signals(cands, freq):
    """这一族的两个词频信号各覆盖了多少 —— **降级/缺数据必须报数**（铁律 10）。

    `cands` 是**排序后的全部候选**（不是截断后的前 20 个）：覆盖率描述的是这一族，
    不是「第一屏」。`freq` 是语料的次数表；`zipf` 覆盖率由查询层自己算。

    V11.43：`ranking` 代码里的 `brown` 改成 `corpus` —— 语料早就不止 Brown 一家了，
    接口字段继续叫 brown 就是在撒谎（`word_freq` 的键同步改名）。
    """
    _zp = _ZIPF_DB.path()
    _zipf_off = _zp is None
    if _zipf_off:
        zcov = {'available': False, 'reason': 'db-off',
                'total': len(cands), 'covered': 0,
                'missing': len(cands), 'share': None}
    else:
        zcov = zipf_query.coverage(cands, path=_zp)
    ccov = sum(1 for c in cands if freq.get(c))
    has_z, has_c = bool(zcov.get('available')), _has_freq_table()
    if has_z and has_c:
        code, text = 'zipf+corpus', '当代词频 → 书面语料词频 → 义项数'
    elif has_z:
        code, text = 'zipf', '当代词频 → 义项数（书面语料词频不可用）'
    elif has_c:
        # ⚠️ 「关掉」不许说成「没构建」（与 V11.60 的 `db-off` / `db-missing` 同一条规则）
        code = 'corpus-freq'
        text = ('当代词频已关闭（--wordfreq-db off）→ 书面语料词频 → 义项数'
                if _zipf_off else
                '书面语料词频 → 义项数（当代词频库未构建）')
    else:
        code, text = 'senses-only', '义项数 → 共享词干数（两个词频信号都不可用）'
    return {
        'ranking': code,
        # 排序规则的中文说明**由接口下发**：前端不许自己存「代码 → 文案」的映射表
        # （规则 17）。否则后端退化到 corpus-freq 时，界面还在说「按当代词频排」。
        'ranking_text': text,
        'zipf': {
            'available': bool(zcov.get('available')),
            'total': zcov.get('total', 0),
            'covered': zcov.get('covered', 0),
            'missing': zcov.get('missing', 0),
            'share': zcov.get('share'),
            'source': zcov.get('source'),
            'reason': zcov.get('reason'),
        },
        'corpus': {
            'available': has_c,
            'total': len(cands),
            'covered': ccov,
            'missing': len(cands) - ccov,
            'share': (ccov / len(cands)) if cands else None,
        },
    }


def get_family(word, limit=20):
    """返回同族词。members 按「常用度」降序：语料词频 -> 义项数 -> 共享词干数 -> 词长。"""
    w = (word or '').strip().lower()
    if not w:
        return {'word': w, 'roots': [], 'roots_ignored': [], 'family_kind': 'none',
                'members': [], 'signals': _make_signals([], {})}

    roots = get_roots(w)

    # 【关键过滤 2】只保留"字面出现在查询词里"的词根再去匹配。
    # 不加这条时 dictionary 会带出 aria / arian / aries —— 因为它的词源里有个 ari 词干，
    # 而 "dictionary" 本身并不含 ari。要求词根必须是查询词的子串，这类噪音就断了根。
    roots = [s for s in roots if s in w]

    if not roots:
        # 【黏着词根退路】spect / ject / scrib 这类词根本身不是常用词，词源关系里
        # 拿不到可用词干，直接查会返回 0 个同族词 —— 可这恰恰是"学会一个词根拿下一串词"
        # 最该支持的场景（索引里 stem='spect' 有 30 个词：expect / inspect / prospect /
        # respect / retrospect / spectacle…）。所以退一步：把查询词自己当词干试一次。
        s = stem_of(w)
        if s and s in w:
            roots = [s]

    if not roots:
        return {'word': w, 'roots': [], 'roots_ignored': [], 'family_kind': 'none',
                'members': [], 'signals': _make_signals([], {})}

    # 【词根 / 词缀判定（V11.28）】词缀不许冒充词根。
    # 没有这一层时 happiness 的词根是 happ + ness，而 ness 那张 1.08 万词的「家族」
    # 会把 business / darkness / weakness 顶到最前面，真正的 happy 反而排不上号。
    usable, ignored = classify_roots(roots)
    family_kind = 'root'
    if not usable:
        # 全部词根都判成了词缀 —— **不静默**：照常给结果，但如实标成「同缀」，
        # 并仍然拿全部词根去查。宁可给出「带说明的结果」，也不要凭空少掉一个词族。
        usable, ignored, family_kind = roots, [], 'affix'

    conn = _family_conn()
    try:
        # 每个词干 -> 共享这个词干的所有词
        raw_shared = {}      # word -> set(stem)
        for s in usable:
            q = 'SELECT word FROM family_stems WHERE stem = ?'
            for r in conn.execute(q, (s,)).fetchall():
                cand = r['word']
                if cand == w:
                    continue
                raw_shared.setdefault(cand, set()).add(s)
    finally:
        conn.close()

    # 【关键过滤】共享的词干必须是该词字面上的子串。
    # 没有这条，port 会把 ford / firth / fjord / malta / part / posho 全拉进来 ——
    # 它们只是共享更上层的 PIE 词源（*per-，与"搬运"无关）或纯属地名，对学习者毫无价值。
    # 有这条之后，import / deport / sport / transportable 留下，ford 这类出局。
    shared = {}
    for cand, stems in raw_shared.items():
        # ⚠️ 这里的局部名**不要**叫 usable —— 外层那个 usable 是「能当词根用的词根」，
        # 名字撞上会在循环里被最后一次迭代的值覆盖掉（V11.28 写这层时差点踩到）。
        ok_stems = set(s for s in stems if s in cand)
        if ok_stems:
            shared[cand] = ok_stems

    if not shared:
        return {'word': w, 'roots': usable, 'roots_ignored': ignored,
                'family_kind': family_kind, 'members': [], 'signals': _make_signals([], {})}

    # 先取元数据、先滤专有名词，**最后才截断**。
    # 历史教训（V11.17 修）：早先的顺序是「先排序截断、再取元数据、再滤专有名词」，
    # 于是 porth / oporto 这类地名先占掉名额、随后又被丢掉 —— limit=20 实际只返回 17 条，
    # 而且真正该出现的常用词根本挤不进候选。顺序错了，两个毛病一起犯。
    cands = sorted(shared)
    meta = _candidate_meta(cands)
    freq = _freq_map(cands)
    zipf_rows = _zipf_map(cands)

    ranked = [(c, s) for c, s in shared.items()
              if meta.get(c) and not meta[c].get('proper')]
    ranked.sort(key=lambda kv: _rank_key(kv[0], kv[1],
                                         zipf_rows.get(kv[0], {}).get('zipf') or 0.0,
                                         freq.get(kv[0], 0),
                                         meta[kv[0]]['senses']))
    picked = ranked[:max(1, min(int(limit), 100))]

    members = []
    for cand, stems in picked:
        m = meta[cand]
        z = zipf_rows.get(cand) or {}
        members.append({
            'word': cand,
            'phonetic': m['phonetic'],
            'meaning': m['meaning'],
            'shared': sorted(stems),
            'score': len(stems),
            'freq': freq.get(cand, 0),          # 1961 Brown 次数（保留，但不再是第一信号）
            'zipf': z.get('zipf'),              # 当代 Zipf；查不到就是 None，**不给 0**
            'zipf_band': z.get('band'),
            'zipf_band_label': z.get('band_label'),
            'senses': m['senses'],
        })

    signals = _make_signals([c for c, _s in ranked], freq)
    return {'word': w, 'roots': usable, 'roots_ignored': ignored,
            'family_kind': family_kind, 'members': members, 'signals': signals}


def _is_proper_noun(pos_list_raw):
    """pos_list 形如 ["name"] / ["noun","name"]，含 name 就当专有名词丢掉"""
    if not pos_list_raw:
        return False
    try:
        arr = json.loads(pos_list_raw)
        return isinstance(arr, list) and 'name' in arr
    except Exception:
        return 'name' in str(pos_list_raw)


# ---------------------------------------------------------------- Blueprint

bp = Blueprint('word_family', __name__)


def _not_ready():
    """「不可用」的三种原因分开说 —— 被关掉不许说成没建。

    V11.60 已经给六个小库定了 `db-off` 口径；词族这里一直只回
    「尚未构建 + 去跑 --build」，于是用户主动 `--family-db off` 也会被
    劝去花 100 秒重建一个自己关掉的功能。
    """
    reason = family_unavailable_reason()
    if reason == 'db-off':
        return jsonify({
            'ok': False,
            'reason': 'db-off',
            'error': '词族功能已关闭（--family-db off）',
        }), 503
    return jsonify({
        'ok': False,
        'reason': reason or 'db-missing',
        'error': '词族索引尚未构建',
        'hint': '运行：python web_service/word_family.py --build（约 100 秒，只需一次）',
    }), 503


def family_unavailable_reason():
    """词族不可用的原因：db-off / db-missing / db-empty / None（可用）。"""
    p = family_db_path()
    if not p:
        return 'db-off'
    if not os.path.exists(p):
        return 'db-missing'
    return None if is_ready() else 'db-empty'


@bp.route('/api/word-family/status')
def api_family_status():
    ready = is_ready()
    info = {'ok': True, 'ready': ready, 'db': family_db_path(),
            'reason': None if ready else family_unavailable_reason()}
    # 当代词频库不在也**不算错**：排序会自动退化，接口照常工作。
    # 但「退化到哪一档」必须能一眼看出来 —— 否则用户以为看到的是当代词频。
    #
    # ⚠️ V11.72：这里以前是 `_ZIPF_DB or _default_zipf_db()` —— 于是
    # `--wordfreq-db off` 时**关闭被悄悄改回默认路径**：主接口关了、词族排序照常在用，
    # 而本接口还报 `zipf_available: True` + 词表行数（半关 + 谎报）。
    zpath = _ZIPF_DB.path()
    info['zipf_db'] = zpath
    info['zipf_reason'] = 'ok' if zpath else 'db-off'
    if not zpath:
        # 关掉就不该去问查询层（它会回落到自己的默认库）—— 直接说「不可用 + 为什么」
        info['zipf_available'] = False
        info['zipf_words'] = 0
        info['zipf_version'] = None
    else:
        try:
            zres = zipf_query.get_word('the', path=zpath)
            info['zipf_available'] = bool(zres.get('available'))
            info['zipf_words'] = zres['meta'].get('rows') or 0
            info['zipf_version'] = zres['meta'].get('package_version')
        except Exception:                               # 坏库 / 缺表都不许 500
            info['zipf_available'] = False
            info['zipf_words'] = 0
            info['zipf_version'] = None
    if ready:
        conn = _family_conn()
        try:
            info['stems'] = conn.execute('SELECT COUNT(DISTINCT stem) FROM family_stems').fetchone()[0]
            info['pairs'] = conn.execute('SELECT COUNT(*) FROM family_stems').fetchone()[0]
            # 排序信号是否在位。语料缺失时排序逐级退化，接口照常工作，
            # 所以这个字段只是让前端/运维一眼看出「排出来的顺序凭什么」。
            # V11.39 起第一信号换成当代词频，取值有三种组合 + 全缺：
            #   zipf+corpus / zipf / corpus-freq / senses-only
            #   （V11.43：名字里的 brown 改成 corpus，语料已是 Brown+OANC）
            try:
                n = conn.execute('SELECT COUNT(*) FROM word_freq').fetchone()[0]
                info['freq_words'] = n
            except opendb.OperationalError:
                n = 0
                info['freq_words'] = 0
            z = bool(info.get('zipf_available'))
            if z and n:
                info['ranking'] = 'zipf+corpus'
            elif z:
                info['ranking'] = 'zipf'
            elif n:
                info['ranking'] = 'corpus-freq'
            else:
                info['ranking'] = 'senses-only'
        finally:
            conn.close()
    return jsonify(info)


@bp.route('/api/word-family/<word>')
def api_family(word):
    if not is_ready():
        return _not_ready()
    try:
        limit = int(request.args.get('limit', 20))
    except ValueError:
        limit = 20
    return jsonify({'ok': True, 'data': get_family(word, limit)})


@bp.route('/api/word-family/<word>/roots')
def api_roots(word):
    return jsonify({'ok': True, 'word': word, 'roots': get_roots(word)})


# ---------------------------------------------------------------- CLI

def main(argv=None):
    argv = argv or sys.argv[1:]
    ap = argparse.ArgumentParser(description='词族索引构建与查询')
    ap.add_argument('--build', action='store_true', help='构建 / 重建词族反查表')
    ap.add_argument('--freq-only', action='store_true',
                    help='只重建词频表（约 5 秒），不动反查表')
    ap.add_argument('--main-db', default=None, help='主库路径（默认 data/unified_db/vocabulary.db）')
    ap.add_argument('--family-db', default=None, help='词族库路径（默认 data/word_family.db）')
    ap.add_argument('--brown', default=None,
                    help='Brown 语料 zip（默认 data/sources/brown.zip）')
    ap.add_argument('--oanc', default=None,
                    help='把 OANC（XCES zip）并进词频语料；不指定就用默认路径下的 OANC，'
                         '两个都不在则退化为义项数排序')
    ap.add_argument('--oanc-all', action='store_true',
                    help='连 OANC 的口语体裁也数进去（默认只数 written_*）')
    ap.add_argument('--query', default=None, help='建完顺手查一个词，例如 --query portable')
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)-7s | %(message)s')

    set_main_db(a.main_db or paths.data_path('unified_db', 'vocabulary.db'))
    set_family_db(a.family_db or paths.data_path('word_family.db'))
    set_brown_zip(a.brown or _default_brown_zip())
    set_oanc_zip(a.oanc)

    if a.build:
        print('主库: %s' % main_db_path())
        print('词族库: %s' % family_db_path())
        print('词频语料: %s' % '+'.join(
            nm for nm, _f in brown_corpus.union_sources(
                a.brown, a.oanc, not a.oanc_all, True)) or '（无）')
        build_index(verbose=True)

    if a.freq_only:
        if not family_db_path() or not os.path.exists(family_db_path()):
            print('词族库不存在，请先 --build：%s' % family_db_path())
            return 1
        conn = _family_conn()
        try:
            print('词频语料: %s' % '+'.join(
                nm for nm, _f in brown_corpus.union_sources(
                    a.brown, a.oanc, not a.oanc_all, True)) or '（无）')
            build_freq_table(conn, zip_path=a.brown, oanc_zip=a.oanc,
                             written_only=not a.oanc_all)
        finally:
            conn.close()

    if a.query:
        if not is_ready():
            print('索引未就绪，请先 --build')
            return 1
        d = get_family(a.query)
        print('\n%s 的词根: %s   [%s]' % (d['word'], ', '.join(d['roots']), d.get('family_kind')))
        if d.get('roots_ignored'):
            print('   已忽略的词根: %s' % ', '.join(
                '%s(%d, %s)' % (x['stem'], x['size'], x['reason']) for x in d['roots_ignored']))
        print('%s 的同族词（共 %d）:' % (d['word'], len(d['members'])))
        print('   %-18s %-7s %-6s %-18s %s' % ('word', 'freq', '义项', '音标', '释义'))
        for m in d['members'][:20]:
            print('   %-18s %-7d %-6d %-18s %s   [共享 %s]' %
                  (m['word'], m.get('freq', 0), m.get('senses', 0), m['phonetic'][:16],
                   m['meaning'][:40], ','.join(m['shared'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
