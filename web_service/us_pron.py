#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""美式读音查询层（V11.41）：`data/cmudict.db` → 接口要的形状

配库由 `data_processing/build_cmudict.py` 构建，本模块**只读**。

它补的是**音标的第二套体系**（第一套是 ECDICT 的英式混排记法，V11.37）：
主库 `words.pronunciation` 只有 **5.88%**，ECDICT 那份以英式为主，而且 ECDICT 有音标的
218,065 条里只有 **23.13%** 能在 CMUdict 找到 —— 两份**互为补充，谁也不是谁的超集**。
CMUdict 源生是**美式 ARPAbet**（`D IH1 K SH AH0 N EH2 R IY0`），必须转写成 IPA 才能给人看。

六条设计约束：

1. **ARPAbet 不是 IPA，接口只出转写后的 IPA**。原始 ARPAbet 不进响应 —— 一旦进了，
   前端迟早会把它直接显示出来。转换表与音首表**本文件是唯一出处**（铁律 1）。
2. **转写是有损的，而且要在界面上说出来**。CMUdict 只标三级重音（1 主 / 2 次 / 0 弱），
   不标音节边界、不标闪音/浊化、不标长音。本模块按**最大音节首（maximal onset）**
   把重音符号放到音节首（`/ˈdɪkʃənˌɛri/`），而不是贴着元音写（`/dˈɪkʃənˌɛri/`）——
   后者不是通行写法，看起来就是错字。音首表见 `ONSETS`。
3. **双主重音照源保留**。1,789 条复合词（`ice-cream`）源里两个都是 `1`，
   转写出来就是两个 `ˈ`；**不擅自把它降成 `ˌ`** —— 那是改源数据，不是转写。
4. **词形原样，不做归一化**。源已全小写、连字符写法与主库一致；实测「连字符→空格」
   反而少命中所 206 个词（主库多词词形用的是连字符）。只做输入侧归一化：
   strip + 小写 + 弯引号 `’` → `'`（手机键盘会这么打）。
5. **一个词可能有多套读音**（`read` 现在时/过去式）。**全部下发**，不做「只留第一条」
   的静默裁剪；`ipa` 是第一条（源文件的顺序），`readings` 是全量。
6. **缺库不算错**：库不存在 → `available: False` + `reason: 'db-missing'`，
   前端显示「还没构建」，不伪装成「这个词没有美式音标」。

⚠ 模块名不叫 `cmudict.py`：PyPI 上就有 `cmudict` 这个包（与 V11.39 的
`zipf.py` 不叫 `wordfreq.py` 同一条理由）。命名分工：**模块按「单位」命名**
（`us_pron.py` = 提供美式读音的查询层），**库按「来源」命名**（`data/cmudict.db`）。
"""
import os
import sqlite3
from db_switch import DbPath, reason as _db_reason

# V11.60：三态（未设置 / **关闭** / 指定）—— 唯一实现在 `db_switch.py`。
# ⚠️ 以前这里是 `_DB = None` + `db_path() = _DB or _default_db()`，
#    `None` 同时表示「没设置」和「关闭」→ `--xxx-db off` **永远关不掉**（实测 6/6）。
_DB = DbPath(lambda: _default_db())   # lambda：_default_db 定义在下方

# ── 15 个元音：ARPAbet 基符 → (重读时的 IPA, 弱读时的 IPA 或 None)
# 只有 AH / ER 在弱读时换符号（ʌ→ə、ɝ→ɚ），其余靠重音符号区分。
VOWELS = {
    'AA': ('ɑ', None),
    'AE': ('æ', None),
    'AH': ('ʌ', 'ə'),
    'AO': ('ɔ', None),
    'AW': ('aʊ', None),
    'AY': ('aɪ', None),
    'EH': ('ɛ', None),
    'ER': ('ɝ', 'ɚ'),
    'EY': ('eɪ', None),
    'IH': ('ɪ', None),
    'IY': ('i', None),
    'OW': ('oʊ', None),
    'OY': ('ɔɪ', None),
    'UH': ('ʊ', None),
    'UW': ('u', None),
}

# ── 24 个辅音。`G` 转成 `ɡ`（U+0261，IPA 正确字形），与主库 IPA 里的 `ɹ` 同一套风格。
CONSONANTS = {
    'B': 'b', 'CH': 'tʃ', 'D': 'd', 'DH': 'ð', 'F': 'f', 'G': 'ɡ', 'HH': 'h',
    'JH': 'dʒ', 'K': 'k', 'L': 'l', 'M': 'm', 'N': 'n', 'NG': 'ŋ', 'P': 'p',
    'R': 'ɹ', 'S': 's', 'SH': 'ʃ', 'T': 't', 'TH': 'θ', 'V': 'v', 'W': 'w',
    'Y': 'j', 'Z': 'z', 'ZH': 'ʒ',
}

# ── 合法音节首（ARPAbet 元组）。`NG` 不在里面 —— 英语里 ŋ 从不做音节首
# （`singer` 必须是 /ˈsɪŋɚ/，不是 /ˈsɪ.ŋɚ/）。这是「最大音节首」规则的唯一数据表。
ONSETS = frozenset(
    [(c,) for c in CONSONANTS if c != 'NG'] + [
        ('P', 'R'), ('B', 'R'), ('T', 'R'), ('D', 'R'), ('K', 'R'), ('G', 'R'),
        ('F', 'R'), ('TH', 'R'), ('SH', 'R'),
        ('P', 'L'), ('B', 'L'), ('K', 'L'), ('G', 'L'), ('F', 'L'), ('S', 'L'),
        ('S', 'P'), ('S', 'T'), ('S', 'K'), ('S', 'M'), ('S', 'N'), ('S', 'F'),
        ('S', 'W'), ('T', 'W'), ('D', 'W'), ('K', 'W'), ('G', 'W'),
        ('P', 'Y'), ('B', 'Y'), ('K', 'Y'), ('G', 'Y'), ('F', 'Y'), ('V', 'Y'),
        ('M', 'Y'), ('N', 'Y'), ('HH', 'Y'), ('L', 'Y'),
        ('S', 'P', 'R'), ('S', 'T', 'R'), ('S', 'K', 'R'),
        ('S', 'P', 'L'), ('S', 'K', 'L'), ('S', 'K', 'W'),
        ('S', 'P', 'Y'), ('S', 'T', 'Y'), ('S', 'K', 'Y'),
    ]
)

# 全部合法 token（69 = 15 元音 × 3 重音 + 24 辅音）。构建脚本 import 它做形态校验。
ARPABET_TOKENS = frozenset(
    [b + s for b in VOWELS for s in ('0', '1', '2')] + list(CONSONANTS))

STRESS_PRIMARY = 'ˈ'
STRESS_SECONDARY = 'ˌ'

SCHEME = 'CMUdict 美式 IPA（ARPAbet 转写：三级重音，不标音节点/闪音/长音）'
SCHEME_SHORT = '美式'

STRESS_NOTE = ('源里两个都标主重音（1）的复合词会显示两个 ˈ —— 例如 ice-cream。'
               '这是照源保留，没有擅自降成次重音；弱读元音 AH0/ER0 转成 ə/ɚ。')


def set_cmudict_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def _default_db():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'cmudict.db')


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
            return conn.execute('SELECT COUNT(*) FROM pron').fetchone()[0] > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def read_meta(conn):
    try:
        return dict(conn.execute('SELECT key, value FROM meta').fetchall())
    except sqlite3.Error:
        return {}


def _norm_word(word):
    """输入侧归一化：小写 + 去空白 + 弯引号转直引号。

    **只做这三件**。不做「去标点 / 连字符转空格 / 去结尾点」——
    实测那三种都会**减少**命中（连字符→空格少 206 个），因为主库多词词形用的就是连字符。
    """
    if not word:
        return ''
    w = word.strip().lower()
    return w.replace('\u2019', "'").replace('\u02bc', "'")


def ipa_of(tokens):
    """ARPAbet token 序列 → IPA 串（带斜杠）。**转写只此一份实现。**

    tokens 例：`['D', 'IH1', 'K', 'SH', 'AH0', 'N', 'EH2', 'R', 'IY0']`
    返回：`'/ˈdɪkʃənˌɛri/'`

    未知 token 直接抛 `ValueError` —— 宁可炸，也不许静默吐半个音标
    （半截 IPA 比没有 IPA 更糟：用户看不出来它缺了）。
    """
    seq = []
    for t in tokens:
        if t[-1:].isdigit():
            base, stress = t[:-1], t[-1]
        else:
            base, stress = t, ''
        if base in VOWELS:
            seq.append((base, stress, True))
        elif base in CONSONANTS:
            seq.append((base, '', False))
        else:
            raise ValueError('unknown ARPAbet token: %r' % (t,))
    if not seq:
        raise ValueError('empty pronunciation')

    # 给每个重读/次重读元音找音节首：从它往左走辅音，直到上一个元音；
    # 然后在**这段辅音里取最长的、合法音节首的后缀**（最大音节首原则）。
    marks = {}
    prev_vowel = -1
    for i, (_b, _s, is_v) in enumerate(seq):
        if not is_v:
            continue
        run_start = i
        j = i - 1
        while j > prev_vowel and not seq[j][2]:
            run_start = j
            j -= 1
        onset = i
        for k in range(i - run_start, 0, -1):
            if tuple(p[0] for p in seq[i - k:i]) in ONSETS:
                onset = i - k
                break
        stress = seq[i][1]
        if stress in ('1', '2'):
            marks[onset] = STRESS_PRIMARY if stress == '1' else STRESS_SECONDARY
        prev_vowel = i

    out = []
    for idx, (base, stress, is_v) in enumerate(seq):
        if idx in marks:
            out.append(marks[idx])
        if is_v:
            sym, reduced = VOWELS[base]
            out.append(sym if (stress != '0' or not reduced) else reduced)
        else:
            out.append(CONSONANTS[base])
    return '/' + ''.join(out) + '/'


def _stats(meta):
    return {
        'words': int(meta.get('words', 0) or 0),
        'entries': int(meta.get('entries', 0) or 0),
        'variants': int(meta.get('variants', 0) or 0),
        'dual_primary': int(meta.get('dual_primary', 0) or 0),
        'no_stress': int(meta.get('no_stress', 0) or 0),
        'arpabet_tokens': int(meta.get('arpabet_tokens', 0) or 0),
        'source': meta.get('source'),
        'license': meta.get('license'),
        'source_sha256': meta.get('source_sha256'),
        'built_at': meta.get('built_at'),
    }


def _empty(word, reason, meta=None, available=False):
    """空响应的形状必须和成功时**一样**，否则前端每处都要多写一层判断。"""
    return {
        'word': word,
        'available': available,
        'found': False,
        'reason': reason,
        'scheme': SCHEME,
        'scheme_short': SCHEME_SHORT,
        'ipa': '',
        'readings': [],
        'count': 0,
        'stress_note': STRESS_NOTE,
        'stats': _stats(meta or {}),
    }


def get_word(word, path=None):
    """取一个词的美式读音（全部变体）。"""
    w = _norm_word(word)
    p = path or db_path()
    if not w:
        return _empty(w, 'empty-word')
    if not p or not os.path.exists(p):
        return _empty(w, _db_reason(p))

    conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
    try:
        meta = read_meta(conn)
        rows = conn.execute(
            'SELECT variant, arpabet FROM pron WHERE word = ? ORDER BY variant',
            (w,)).fetchall()
    except sqlite3.Error:
        return _empty(w, 'db-broken')
    finally:
        conn.close()

    if not rows:
        return _empty(w, 'no-entry', meta, available=True)

    readings = []
    for variant, arpabet in rows:
        try:
            ipa = ipa_of(arpabet.split())
        except ValueError:
            # 坏行不许伪装成「没有读音」：整条跳过并报 reason，前端能看到
            return _empty(w, 'bad-row', meta, available=True)
        readings.append({'variant': int(variant), 'ipa': ipa})

    return {
        'word': w,
        'available': True,
        'found': True,
        'reason': '',
        'scheme': SCHEME,
        'scheme_short': SCHEME_SHORT,
        'ipa': readings[0]['ipa'],
        'readings': readings,
        'count': len(readings),
        'stress_note': STRESS_NOTE,
        'stats': _stats(meta),
    }


def get_status(path=None):
    """库状态：判「库在不在 / 多大 / 哪一版」，也供前端显示规模。"""
    p = path or db_path()
    out = {
        'available': False,
        'db': p,
        'size': 0,
        'words': 0,
        'entries': 0,
        'variants': 0,
        'arpabet_tokens': 0,
        'license': None,
        'source': None,
        'built_at': None,
        'scheme': SCHEME,
    }
    if not p or not os.path.exists(p):
        return out
    try:
        out['size'] = os.path.getsize(p)
        conn = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
        try:
            meta = read_meta(conn)
            n = conn.execute('SELECT COUNT(*) FROM pron').fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return out
    out.update({
        'available': n > 0,
        'words': int(meta.get('words', 0) or 0),
        'entries': n,
        'variants': int(meta.get('variants', 0) or 0),
        'arpabet_tokens': int(meta.get('arpabet_tokens', 0) or 0),
        'license': meta.get('license'),
        'source': meta.get('source'),
        'built_at': meta.get('built_at'),
    })
    return out
