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
