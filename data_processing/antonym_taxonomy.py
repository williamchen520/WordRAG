#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""反义关系分类的唯一权威（RELATION_ROADMAP 第 2 项）

为什么需要这个模块
------------------
反义这 23,689 行里混了三种完全不同的东西：

  1. `happy -> sad`           词级反义，最该教的
  2. `happy -> unhappy`       反义，但同时也是**否定词缀派生**（构词关系）
  3. `abhorrent -> nonabhorrent`
     `absolute -> antonym(s) of “independent of references`
                              **不是反义**：前者是凑出来的否定形，后者是
                              Wiktionary 模板没解析干净、把注解当成了词

如果只按「有没有否定前缀」判断（路线图 §5.1 最初就是这么写的），
第 2 类会被当成噪声一起删掉 —— 那恰好是学生最需要的反义词。
所以判据必须落在**数据侧**：这个词在不在 WordNet 的人工编目词表里。

判据（每条都能复现，见 tests/measure_antonym_quality.py）
------------------------------------------------------
| 情形 | 判定 | 依据 |
|---|---|---|
| 含非词字符 / 多词且不是词条 | `inval` 无效条目 | 结构上不可能是词形 |
| 带前缀侧**不在** WordNet 词表 | `coined` 生造形 | 派生形没有词条（nonabhorrent） |
| 带前缀侧**在** WordNet 词表 | `derived` 否定派生 | 两侧都是词（happy/unhappy） |
| 两侧都有比较级/最高级屈折 | `gradable` 等级反义 | 可分级性有数据证据 |
| 其余 | `lexical` 词汇反义 | 默认 |

⚠️ **不做「互补/等级/关系」三分**。实测（测量脚本 §4）：POS 只有 30% 的行有，
「两侧都可分级」只占 29%，而「互补 vs 关系」**没有任何数据源**（WordNet 的
antonym 指针不分类型）。硬做三分就是把猜测写成事实（铁律 2 / 15）。

写在哪一层
----------
- `sub_category` —— **可见层**。前端 `relationsByCategory` 只按 category→sub_category
  建树，detail_category 只进 tooltip。所以要让「生造形」在界面上自成一格，
  必须写进 sub_category。
- `detail_category` —— 细类（等级反义 / 词汇反义 …），只进 tooltip、供查询。
- `extra` —— 证据 JSON（用了哪个前缀、两侧是否在词条里），供以后复核。

唯一实现
--------
分类规则只在这里写一份。回填脚本 `backfill_antonym_taxonomy.py` 与测量脚本
`tests/measure_antonym_quality.py` 都 import 本模块，不各抄一套（铁律 1）。
"""

import re
import sqlite3

# ---------------------------------------------------------------- 前缀表
# 判据是**纯字符串拼接**：prefixed == prefix + base。不做词形还原、不做词源推断。
#
# STRICT：现代英语里能产性最高的否定前缀。
# ASSIMILATED：拉丁/希腊来源的变体（in- 的同化 im-/il-/ir-），以及 ab-/an-/ant-
#              这类只出现在特定词族里的形式（abnormal / anaerobic / antagonist）。
# 两张表分开只是为了让测量能分别报数，分类时合并使用。
NEGATION_PREFIXES_STRICT = (
    'un', 'non', 'in', 'im', 'il', 'ir', 'dis', 'anti', 'de',
    'mal', 'mis', 'counter', 'contra',
)
NEGATION_PREFIXES_ASSIMILATED = (
    'ant', 'ab', 'an', 'a', 'extra', 'sub', 'super', 'under', 'over', 'out', 'self',
)
# 匹配时按**长度降序**，先长后短：`ant` 要抢在 `an` 前面，
# 否则 `antagonist` 会被拆成 `an` + `tagonist`。
NEGATION_PREFIXES = tuple(sorted(
    set(NEGATION_PREFIXES_STRICT) | set(NEGATION_PREFIXES_ASSIMILATED),
    key=lambda p: (-len(p), p),
))

# 目标里出现这些字符 → 不可能是一个词形（模板/注解泄漏）
# 连字符 - 与撇号 ' 是合法词形的一部分（non-regular / ice-cold / aren't），不列入。
JUNK_CHARS = frozenset('()[]{}";:,!?<>|=+*/\\`\u201c\u201d\u2018\u2019\u2026\u00a0')
# 已知的解析泄漏片段。只留结构性特征，不做语义猜测 ——
# 曾把 'negative' 写进来，误伤 `north pole -> negative pole`（合法术语）。
JUNK_MARKERS = ('antonym(s) of',)

# 子类（写进 sub_category，前端按它建树 → 这四个字符串**用户能看见**）
SUB_LEXICAL = '反义关系'
SUB_DERIVED = '反义关系·否定派生'
SUB_COINED = '反义关系·生造形'
SUB_INVALID = '反义关系·无效条目'

# 细类（写进 detail_category）
DETAIL_GRADABLE = '等级反义'
DETAIL_LEXICAL = '词汇反义'
DETAIL_DERIVED = '否定派生'
DETAIL_COINED = '生造否定形'
DETAIL_INVALID = '结构非法'

# 分类结果（按**优先级**排列，先命中先返回）
KINDS = ('inval', 'coined', 'derived', 'gradable', 'lexical')

KIND_TO_SUB = {
    'inval': SUB_INVALID,
    'coined': SUB_COINED,
    'derived': SUB_DERIVED,
    'gradable': SUB_LEXICAL,
    'lexical': SUB_LEXICAL,
}
KIND_TO_DETAIL = {
    'inval': DETAIL_INVALID,
    'coined': DETAIL_COINED,
    'derived': DETAIL_DERIVED,
    'gradable': DETAIL_GRADABLE,
    'lexical': DETAIL_LEXICAL,
}

KIND_TO_LABEL = {
    'inval': '无效条目（模板/注解泄漏）',
    'coined': '生造形（带前缀侧无词条）',
    'derived': '否定派生（两侧都是词）',
    'gradable': '等级反义（两侧可分级）',
    'lexical': '词汇反义',
}


# ---------------------------------------------------------------- 纯函数
def split_negation(word, target, prefixes=NEGATION_PREFIXES):
    """判断 (word,target) 是不是「基形 + 否定前缀」。

    :return: (base, prefixed, prefix) 或 None
             base 是不带前缀的那一侧，prefixed 是带前缀的那一侧。
    """
    for p in prefixes:
        if target == p + word:
            return word, target, p
        if word == p + target:
            return target, word, p
    return None


def is_structurally_invalid(target, multiword_headwords):
    """目标不可能是词形。两条判据，都不靠语义猜测：

    1. 含标点/引号等非词字符（`antonym(s) of`、`10/10`、`shortsightedness (1,2)`）；
    2. 多词目标且**不是**词条 —— `by choice` / `come back to life` 是义项注解，
       而 `definite article` / `for-pay` 是正常词条，必须留下。

    :param multiword_headwords: 含空格且确实是 kaikki 词条的目标集合（小，几百到几千）
    """
    if any(ch in JUNK_CHARS for ch in target):
        return True
    if any(m in target.lower() for m in JUNK_MARKERS):
        return True
    if ' ' in target and target not in multiword_headwords:
        return True
    return False


def classify(word, target, lexicon):
    """给一条反义关系分类。

    :param word: 关系的 word（已 lower）
    :param target: 关系的 target（已 lower）
    :param lexicon: Lexicon 实例（三张集合）
    :return: dict(sub_category, detail_category, kind, evidence)
             evidence 会被写进 relation_categories.extra，供以后复核。
    """
    ev = {}

    if is_structurally_invalid(target, lexicon.multiword_headwords):
        return _result('inval', ev)

    neg = split_negation(word, target)
    if neg:
        base, prefixed, prefix = neg
        base_ok = base in lexicon.wordnet_lemmas
        pref_ok = prefixed in lexicon.wordnet_lemmas
        ev.update({'prefix': prefix, 'base_in_wordnet': base_ok,
                   'prefixed_in_wordnet': pref_ok})
        # 判据只看**带前缀那一侧**：它是不是一个立得住的词条。
        # 不看基形 —— `finity/infinity`、`abled/disabled`、`scathed/unscathed`
        # 的基形都不是独立词条（逆构/黏着形），但派生形是，这些是真反义。
        return _result('derived' if pref_ok else 'coined', ev)

    if word in lexicon.gradable_words and target in lexicon.gradable_words:
        ev['gradable_both'] = True
        return _result('gradable', ev)

    return _result('lexical', ev)


def _result(kind, ev):
    return {
        'kind': kind,
        'sub_category': KIND_TO_SUB[kind],
        'detail_category': KIND_TO_DETAIL[kind],
        'evidence': ev,
    }


# ---------------------------------------------------------------- 词表装载
class Lexicon(object):
    """判定所需的三张集合。全部走 SQL 分批查询，**不把整库读进内存**。

    ⚠️ 曾经把 136 万条 kaikki 词条读进 Python set，直接把整个进程组 OOM 杀掉
    （连父 shell 一起没了，`echo` 都没执行）。所以这里一律「只查需要的词」。
    """
    __slots__ = ('wordnet_lemmas', 'multiword_headwords', 'gradable_words')

    def __init__(self, wordnet_lemmas=(), multiword_headwords=(), gradable_words=()):
        self.wordnet_lemmas = set(wordnet_lemmas)
        self.multiword_headwords = set(multiword_headwords)
        self.gradable_words = set(gradable_words)

    def stats(self):
        return ('wordnet_lemmas=%d multiword_headwords=%d gradable_words=%d'
                % (len(self.wordnet_lemmas), len(self.multiword_headwords),
                   len(self.gradable_words)))


# `words` 表的所有词条都是小写（实测 0 条非小写），且有 idx_words_word_source，
# 所以这里用精确 IN 查询走索引，不用 lower() 包裹（那会让索引失效）。
_IN_CHUNK = 400


def _membership(conn, source, words):
    """words 里属于 source 这个词条库的子集。分批 IN，每批 400 个。"""
    out = set()
    ws = sorted({w for w in words if w})
    for i in range(0, len(ws), _IN_CHUNK):
        part = ws[i:i + _IN_CHUNK]
        sql = ('SELECT DISTINCT word FROM words WHERE source=? AND word IN (%s)'
               % ','.join('?' * len(part)))
        out |= {w for (w,) in conn.execute(sql, [source] + part)}
    return out


# 比较级/最高级的 detail_category 精确值。写成 LIKE '%比较级%' 会对 516 万
# 分类行做全表子查询 —— 实测 OOM 被杀。精确值取自 sub_category='屈折形态学'。
_GRADABLE_DETAILS = ('形容词/副词-比较级', '形容词/副词-最高级')


def build_lexicon(conn, pairs):
    """为这些 (word,target) 构造判定用的三张集合。

    :param conn: vocabulary.db 连接（只读即可）
    :param pairs: 可迭代的 (word, target)，已经是小写
    """
    pairs = [(w.lower(), t.lower()) for w, t in pairs]
    words = set()
    for w, t in pairs:
        words.add(w)
        words.add(t)
        neg = split_negation(w, t)
        if neg:
            words.add(neg[0])
            words.add(neg[1])

    wordnet_lemmas = _membership(conn, 'wordnet', words)
    multiword = [t for _, t in pairs if ' ' in t]
    multiword_headwords = _membership(conn, 'kaikki', multiword)

    gradable = set()
    cur = conn.execute(
        "SELECT DISTINCT r.word FROM relations r WHERE r.id IN ("
        "  SELECT relation_id FROM relation_categories WHERE detail_category IN (%s))"
        % ','.join('?' * len(_GRADABLE_DETAILS)), _GRADABLE_DETAILS
    )
    for (w,) in cur:
        gradable.add(w.lower())

    return Lexicon(wordnet_lemmas, multiword_headwords, gradable)


# ---------------------------------------------------------------- 自检
def _self_test():
    """纯函数自检：不连库，跑几条判据对不对。"""
    lex = Lexicon(
        wordnet_lemmas={'happy', 'unhappy', 'free', 'unfree', 'hot', 'cold',
                        'infinity', 'scathed', 'unscathed', 'imitable', 'inimitable'},
        multiword_headwords={'definite article'},
        gradable_words={'hot', 'cold', 'happy', 'unhappy'},
    )
    cases = [
        # (word, target, 期望 kind, 说明)
        ('happy', 'unhappy', 'derived', '两侧都是词 → 否定派生（不是噪声）'),
        ('abhorrent', 'nonabhorrent', 'coined', '带前缀侧无词条 → 生造形'),
        ('hot', 'cold', 'gradable', '两侧可分级 → 等级反义'),
        ('finity', 'infinity', 'derived', '基形非词条但派生形是 → 仍是真反义'),
        ('scathed', 'unscathed', 'derived', '同上（逆构基形）'),
        ('absolute', 'antonym(s) of', 'inval', '模板泄漏 → 无效条目'),
        ('lose', 'gain, put on', 'inval', '含逗号 → 无效条目'),
        ('die', 'come back to life', 'inval', '多词且不是词条 → 无效条目'),
        ('buy', 'sell', 'lexical', '普通词级反义'),
    ]
    bad = 0
    for w, t, want, why in cases:
        got = classify(w, t, lex)['kind']
        ok = 'ok ' if got == want else 'FAIL'
        if got != want:
            bad += 1
        print('  [%s] %-16s -> %-20s %s（%s）' % (ok, w, t, got, why))

    # 前缀匹配顺序：ant 必须先于 an
    assert split_negation('agonist', 'antagonist')[2] == 'ant', 'ant 未优先于 an'
    assert split_negation('aerobic', 'anaerobic')[2] == 'an'
    # 反向也要认（库里两个方向都存）
    assert split_negation('unfree', 'free') == ('free', 'unfree', 'un')
    # 不是前缀对
    assert split_negation('hot', 'cold') is None
    print('  [ok ] 前缀匹配顺序与双向识别')
    return bad


if __name__ == '__main__':
    print('反义分类自检：')
    n = _self_test()
    print('\n%s' % ('全部通过' if n == 0 else '%d 项不符' % n))
    raise SystemExit(1 if n else 0)
