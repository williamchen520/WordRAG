#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ECDICT 查询层（V11.37）：`data/ecdict.db` → 接口要的形状

配库由 `data_processing/build_ecdict.py` 构建，本模块**只读**。

它补的是主库的四个缺口（数字见 `docs/EXTERNAL_DATA_SOURCES.md` §3.1）：
音标（主库只有 5.88%）、屈折变化（主库一张表都没有）、中文释义（翻译接口 503
时的离线兜底）、考试难度分层（纯新增）。

五条设计约束：

1. **音标不许冒充**。主库 `words.pronunciation` 是 **JSON 数组 + 真 IPA**（`/ˈdɪk.ʃə.nə.ɹi/`），
   ECDICT 是**英式 ASCII 记法**（`'æd` / `'i:miə`，`'` 是重音、`:` 是长音）。
   两者不是同一种东西，所以字段名分开（`phonetic` vs `words.pronunciation`），
   并随结果下发 `phonetic_scheme`，前端必须能显示「这是英式音标」。
2. **排名不许当频次**。`bnc` / `frq` 是**排名**（越小越常见，截断在 50,000 / 47,062），
   与 `word_freq.count` 单位不同。字段名就叫 `bnc_rank` / `frq_rank`。
3. **标签映射只此一处**。`INFLECTION_KINDS` / `EXAM_TAGS` 是唯一出处，前端不许再抄
   （V11.35 规则 17、V11.36 规则 19 的延续）。
4. **缺库不算错**。库不存在 → `available: False`，前端显示「还没构建」。
5. **查不到变形要说清是哪一类查不到**：`entries` 里没有、`inflections` 里也没有、
   还是库根本没有 —— 三种 `reason` 不能混成一句「无数据」。
"""
import os
import sqlite3
from db_switch import DbPath, reason as _db_reason

# V11.60：三态（未设置 / **关闭** / 指定）—— 唯一实现在 `db_switch.py`。
# ⚠️ 以前这里是 `_DB = None` + `db_path() = _DB or _default_db()`，
#    `None` 同时表示「没设置」和「关闭」→ `--xxx-db off` **永远关不掉**（实测 6/6）。
_DB = DbPath(lambda: _default_db())   # lambda：_default_db 定义在下方

# 屈折类型：编码 → 中文（**唯一出处**）。ECDICT 的 `exchange` 列用这套单字母编码，
# 实际出现的键只有这 8 个（`f` 是不规则复数，如 `DJs` / `courts-martial` / `frescos`，
# 调研文档第一版漏了它，实测 5 条 —— 见 docs/EXTERNAL_DATA_SOURCES.md 的订正）。
INFLECTION_KINDS = {
    'p': '过去式',
    'd': '过去分词',
    'i': '现在分词',
    '3': '第三人称单数',
    's': '复数',
    'f': '不规则复数',
    'r': '比较级',
    't': '最高级',
}

# 考试标签：编码 → 展示名（**唯一出处**）。实测全表只有这 8 种取值。
EXAM_TAGS = {
    'zk': '中考',
    'gk': '高考',
    'cet4': '四级',
    'cet6': '六级',
    'ky': '考研',
    'toefl': '托福',
    'ielts': '雅思',
    'gre': 'GRE',
}

# 音标体系：必须随结果下发，否则前端会把它当 IPA 显示。
# ⚠ 实测（218,065 条有音标的条目）**不是纯 ASCII**：69.59% 含 IPA 专用字符
# （`ə` / `ʊ` / `ɑ` / `ɡ`），28.28% 全 ASCII，2.13% 是 `eid` 这种简化写法 ——
# 但重音一律写作 `'`、长音一律写作 `:`。所以它是**混排记法**，既不是标准 IPA，
# 也不是纯 ASCII。第一版这里写成「ASCII 记法」，是**错的**，已订正。
PHONETIC_SCHEME = "ECDICT 英式音标（重音写作 '、长音写作 :，与主库 IPA 不同一套）"


def set_ecdict_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def _default_db():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'ecdict.db')


def db_path():
    # ⚠️ 关闭时返回 **None**，不是默认路径（以前那个 `or` 就是本版要修的 bug）。
    return _DB.path()


def is_ready(path=None):
    p = path or db_path()
    if not p or not os.path.exists(p):
        return False
    try:
        conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
        try:
            return conn.execute('SELECT COUNT(*) FROM entries').fetchone()[0] > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def read_meta(conn):
    try:
        return dict(conn.execute('SELECT key, value FROM meta').fetchall())
    except sqlite3.Error:
        return {}


def kind_label(code):
    """编码 → 中文；表外返回 None（**不猜**，与 `brown_corpus.pos_label` 同一种约定）。"""
    return INFLECTION_KINDS.get(code)


def tag_label(code):
    return EXAM_TAGS.get(code)


def _split_lines(text):
    """ECDICT 的 `translation` / `definition` 用**字面量 `\\n`**（反斜杠+n 两个字符）
    分隔义项 —— 实测全表 0 行含真换行。这里按字面量切，顺便去掉首尾空白与空行。"""
    if not text:
        return []
    parts = text.replace('\r\n', '\n').split('\\n')
    return [p.strip() for p in parts if p and p.strip()]


def _int_or_none(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def is_raw_phonetic(text):
    """这条音标是不是**没规范化的原始串**。

    实测只有 23 条（16 条带 `/`、7 条带 `[`/`]`），形态是别的词典条目被整段
    抓进来：`'/ˈkə:rmədi:/'`（整串被斜杠包着）、`'英 [bəˈru:k] 美 [ˈbɛrək'`
    （连「英 / 美」中文标注一起）、`'ĭnʹkrĭməns, IPA: /ˈɪnkɹɪməns/'`。

    **不清洗**：清洗规则一写就得覆盖 `'ɑ:md /ˈsɜːvɪsis/'` 这种「斜杠是真内容」
    的情况，越洗越容易改错。正确做法是把「这条是原始串」如实标出来。
    """
    if not text:
        return False
    return ('/' in text) or ('[' in text) or (']' in text) or ('IPA:' in text)


def _empty(word, reason, meta=None, available=False):
    return {
        'word': word,
        'available': available,
        'found': False,
        'reason': reason,
        'phonetic': '',
        'phonetic_scheme': PHONETIC_SCHEME,
        'phonetic_raw': False,
        'translation': [],
        'definition': [],
        'ranks': {'bnc': None, 'frq': None},
        'collins': None,
        'oxford': False,
        'tags': [],
        'infl': {'as_lemma': [], 'as_form': []},
        'stats': {
            'rows': int((meta or {}).get('rows', 0) or 0),
            'inflections': int((meta or {}).get('inflections', 0) or 0),
            'dangling': int((meta or {}).get('dangling', 0) or 0),
            'phonetic_raw': int((meta or {}).get('phonetic_raw', 0) or 0),
            'source': (meta or {}).get('source'),
            'source_sha256': (meta or {}).get('source_sha256'),
            'built_at': (meta or {}).get('built_at'),
        },
    }


# ---------------------------------------------------------------- 词条直查（V11.65）
# `/api/translate` 的第 **①b** 层（`docs/TRANSLATION_PLAN.md` 的编号；运行时排在模板层之后）：
# 「术语表 / 词表」那一格里**能查到的部分**。语义只有一句：整条输入**恰好是某个 ECDICT
# 词条键**时，直接返回它的中文。
#
# 门槛的形状全部是量出来的（`tests/measure_dict_layer.py`），不是拍的：
# - `entries.word` **唯一**（770,611 行 / 770,611 个 distinct，重复 0）→ `fetchone()`
#   不会随行序变。守卫 §2 钉住这一条：哪天它不再唯一，本层结果就成了掷骰子（铁律 37）。
# - 主库 2,525,917 条释义里「整条恰好等于某个键」只有 **36,663 条 = 1.451%**（去重 17,534），
#   命中的键**最长 6 词 / 25 字符**（`on the spur of the moment`）；1 词 13,763、2 词 3,043。
# - 8 词以上的键只有 **214** 个：33 个是 `[网络]`（机器抓的），其余 181 个**一半是成语、
#   一半是语料整句** —— `a friend in need is a friend in deed`（成语）与
#   `an elderly man rented the big red house`（整句）**形态上分不开**。
#   所以门槛定 7 词：真实命中最多 6 词，8 词以上一律不查，中间正好一条缝。
#   代价：约 302 个 8 词以上的长短语（`a default in the payment of a loan`）也交给 MT，明知而为之。
# - 与 V11.64 模板层的重叠实测 **0 条**：模板认「A of B」这种框，本层认「整条等于某个键」，
#   两套判据天然不相交（所以顺序怎么排结果都一样；仍然排模板在前，因为它更"确定"）。
MAX_LOOKUP_WORDS = 7


def normalize_lookup(text):
    """把输入折成查询键：**小写 + 折叠空白 + 去尾部标点**，别的都不做。

    不做词形还原、不剥冠词、不拆连字符。理由：本层的语义是「整条输入恰好是某个词条」，
    任何推测性改写都会让 `to no degree` 撞上 `degree` 的词条，把「没有学位」当成
    「绝不」的译文 —— 那是**静默错译**，比不译糟得多。
    """
    return ' '.join(str(text or '').lower().split()).rstrip('.:;,!?、。')


def lookup_translation(text, path=None):
    """整条输入是 ECDICT 词条时返回它的中文。

    返回 `(entry, reason)`。`entry` 为 None 时 `reason` 说明**为什么没有**，
    不许把「库没有这个词」和「库不在」混成一句（铁律 2）：

        ''                命中
        'empty'           输入为空
        'too-long'        超过 `MAX_LOOKUP_WORDS` 词 → 当句子处理，不查
        'db-off'          被 `--ecdict-db off` 显式关掉
        'db-missing'      库没构建
        'db-broken'       库在但打不开 / 表缺失
        'no-key'          库正常，但没有这个键
        'no-translation'  有键但没有中文译文

    前三个是「本层不适用」，中间三个是「库不在」，最后一个是「查了没有」。
    调用点只用 `db_switch.is_down()` 判后者，不自己写 `== 'off'`（V11.60 的教训）。
    """
    key = normalize_lookup(text)
    if not key:
        return None, 'empty'
    if len(key.split()) > MAX_LOOKUP_WORDS:
        return None, 'too-long'
    p = path or db_path()
    if not p or not os.path.exists(p):
        return None, _db_reason(p)
    try:
        conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
        try:
            row = conn.execute(
                'SELECT word, translation FROM entries WHERE word = ? LIMIT 1',
                (key,)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return None, 'db-broken'
    if not row:
        return None, 'no-key'
    lines = _split_lines(row[1])
    if not lines:
        return None, 'no-translation'
    return {
        'key': row[0],
        'translation': '\n'.join(lines),
        'lines': lines,
    }, ''


def get_reference(word, path=None):
    """取一个词的 ECDICT 补充信息（音标 / 中文 / 排名 / 考试标签 / 屈折）。

    `infl.as_lemma` = 「这个词的变形」（`go → went/gone/going/goes`）
    `infl.as_form`  = 「这个词是哪个词的变形」（`went → go 的过去式`）

    两者都要给：查 `go` 的人想看变形表，查 `went` 的人需要被送回 `go`。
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
        row = conn.execute(
            'SELECT phonetic, translation, definition, bnc_rank, frq_rank, '
            'collins, oxford, tag FROM entries WHERE word = ?', (w,)).fetchone()
        as_lemma = conn.execute(
            'SELECT form, kind FROM inflections WHERE lemma = ? '
            'ORDER BY kind, form', (w,)).fetchall()
        as_form = conn.execute(
            'SELECT lemma, kind FROM inflections WHERE form = ? '
            'ORDER BY lemma, kind', (w,)).fetchall()
    except sqlite3.Error:
        return _empty(w, 'db-broken')
    finally:
        conn.close()

    if not row and not as_lemma and not as_form:
        return _empty(w, 'no-entry', meta, available=True)

    tags = []
    if row:
        for code in (row[7] or '').split():
            label = tag_label(code)
            # 表外编码不静默丢：照原样下发，label 为 None 让前端能显示「未知标签」
            tags.append({'code': code, 'label': label})

    return {
        'word': w,
        'available': True,
        'found': True,
        'reason': '' if row else 'inflection-only',
        'phonetic': (row[0] or '').strip() if row else '',
        'phonetic_scheme': PHONETIC_SCHEME,
        'phonetic_raw': is_raw_phonetic(row[0] if row else ''),
        'translation': _split_lines(row[1]) if row else [],
        'definition': _split_lines(row[2]) if row else [],
        'ranks': {
            'bnc': _int_or_none(row[3]) if row else None,
            'frq': _int_or_none(row[4]) if row else None,
        },
        'collins': _int_or_none(row[5]) if row else None,
        'oxford': bool(row and _int_or_none(row[6])),
        'tags': tags,
        'infl': {
            'as_lemma': [{'form': f, 'kind': k, 'label': kind_label(k)} for f, k in as_lemma],
            'as_form': [{'lemma': lm, 'kind': k, 'label': kind_label(k)} for lm, k in as_form],
        },
        'stats': {
            'rows': int(meta.get('rows', 0) or 0),
            'inflections': int(meta.get('inflections', 0) or 0),
            'dangling': int(meta.get('dangling', 0) or 0),
            'phonetic_raw': int(meta.get('phonetic_raw', 0) or 0),
            'source': meta.get('source'),
            'source_sha256': meta.get('source_sha256'),
            'built_at': meta.get('built_at'),
        },
    }
