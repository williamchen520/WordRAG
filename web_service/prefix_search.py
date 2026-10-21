# -*- coding: utf-8 -*-
"""前缀搜索的唯一出口：把 `LIKE 'p%'` 换成**能走索引的区间扫描**（V11.84）。

为什么必须换（`tests/measure_search_prefix.py` 可复现，数字以脚本为准）：

    SELECT DISTINCT word FROM words WHERE word LIKE 'ru%' LIMIT 10
      → SCAN words USING COVERING INDEX idx_words_word          1,017 ms
    SELECT DISTINCT word FROM words WHERE word >= 'ru' AND word < 'rv' LIMIT 10
      → SEARCH words USING COVERING INDEX (word>? AND word<?)      3.5 ms

**根因不是「LIKE 慢」，是 LIKE 默认大小写不敏感、用不上 BINARY 排序的索引。**
同一个库打开 `PRAGMA case_sensitive_like=ON` 之后，`LIKE 'ru%'` 立刻变成 SEARCH——
也就是说这条 SQL 一直是整表扫（238 万行 / 141 万不同词），只是没人量过。

**但不要用那个全局开关**：它是**连接级**的，一开就改了所有 LIKE 的语义
（`oewn.py` 里 `name LIKE 'idx_%'` 这种本来不关心大小写的地方会跟着变），
而且我们不是 LIKE 的所有者。正确做法是**在 SQL 这一侧写成区间**。

两条铁律：
  ① 入参一律 `lower()` 之后再进区间。区间比较是**区分大小写**的字节比较，
     而词库的 `word` 全小写（§0 在 141 万词上验过：0 个含大写字母）。
     哪天词库真出现大写，这里会**静默漏词** —— 所以 `check_prefix_search.py`
     §2 用「暴力枚举」把区间判据与 `startswith` 逐个对齐，不靠这条例外。
  ② 除这里之外不许再自己拼 `LIKE 'p%'`。`ai_helper.query_same_slot_words`
     的**前缀**分支已改走本模块；**后缀**分支（`LIKE '%x'`）改不了 ——
     没有倒排索引，后缀匹配天生是 SCAN，且 `LIMIT` 会让它在常见后缀上提前收工。

与旧写法的唯一行为差异（是修，不是退）：
  `%` 与 `_` 在 LIKE 里是通配符，旧写法会把用户输入的 `q=%` 当成「匹配全部」，
  返回 10 个与输入毫无关系的词；区间扫描把它们当**普通字符**，`q=%` 返回空。
"""
from __future__ import print_function

DEFAULT_LIMIT = 10
MAX_LIMIT = 200          # 上限：limit 原来没有任何夹取，`limit=1e8` 能把 141 万词全吐出来

# 单条 SQL 在这里写死，别在下游再拼 —— §1 的守卫按 AST 数这个文件里的 SQL 条数。
PREFIX_SQL = ('SELECT DISTINCT word FROM words '
              'WHERE word >= ? AND word < ? LIMIT ?')

# 退回路径：**只有一种前缀走到这里** —— 以 U+10FFFF 结尾的（最后一个码位，
# 没有「下一个码位」可当开区间上界）。真实词库里不存在，写它是为了让
# `query_prefix` 对所有输入都**正确**，而不是对所有输入都**快**。
FALLBACK_SQL = 'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?'

# 后缀分支没法走区间：没有倒排索引。
SUFFIX_NOTE = ("后缀匹配（LIKE '%x'）没有索引可用，只能 SCAN；"
               "LIMIT 让它在常见后缀上提前收工，冷门后缀会扫全表。")


def clamp_limit(value, default=DEFAULT_LIMIT):
    """把 limit 夹到 [1, MAX_LIMIT]。

    旧写法把 `int(request.args.get('limit'))` 的结果直接塞进 SQL：
    `limit=abc` 抛 ValueError（500），`limit=100000000` 返回全库。
    夹取放在本模块，因为它是这条 SQL 的一部分。
    """
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    if n < 1:
        return 1
    if n > MAX_LIMIT:
        return MAX_LIMIT
    return n


def normalize(prefix):
    """入参归一：非字符串当空、去首尾空白、转小写。"""
    if not isinstance(prefix, str):
        return ''
    return prefix.strip().lower()


def _increment(ch):
    """取 `ch` 的「下一个码位」；到顶（U+10FFFF）返回 None。

    跳过代理区：`chr(0xD800)` 不是合法字符，UTF-8 编不出来，绑到 SQLite 会
    直接抛 UnicodeEncodeError。跳过它不改变判据 —— 代理区里没有合法字符。
    """
    cp = ord(ch) + 1
    if 0xD800 <= cp <= 0xDFFF:
        cp = 0xE000
    if cp > 0x10FFFF:
        return None
    return chr(cp)


def upper_bound(prefix):
    """前缀的**开区间上界**：`p[:-1] + chr(ord(p[-1]) + 1)`。

    判据（`check_prefix_search.py` §2 用暴力枚举验，不是推导）：
        s.startswith(p)  ⟺  p <= s < upper_bound(p)
    成立的前提是「比较按码位、且 UTF-8 的字节序与码位序一致」—— 两者都成立，
    所以这套界在非 BMP 字符（emoji、罕见汉文）上也对。

    返回 None 表示「没法给出上界」—— `query_prefix` 会退回 `FALLBACK_SQL`
    （目前只有 `p` 以 U+10FFFF 结尾这一种情况）。**不要用 `p + '\uffff'` 这种土办法**：
    它在 `p` 后面还有字的时候会把 `p\uffff` 之外的词一起圈进来。
    """
    if not prefix:
        return None
    nxt = _increment(prefix[-1])
    if nxt is None:
        return None
    return prefix[:-1] + nxt


def bounds(prefix):
    """→ (lo, hi)；给不出上界时返回 None（调用方退回 LIKE）。"""
    p = normalize(prefix)
    if not p:
        return None
    hi = upper_bound(p)
    if hi is None:
        return None
    return (p, hi)


def query_prefix(conn, prefix, limit=DEFAULT_LIMIT):
    """→ 以 `prefix` 开头的词（去重、按词序、最多 limit 个）。

    正常路径走索引：
      `SEARCH words USING COVERING INDEX idx_words_word (word>? AND word<?)`
    只有「没有上界」的前缀退回 `LIKE`（见 `FALLBACK_SQL`，正确但慢）。
    连接可以是明文也可以是 SQLCipher —— 这里只发 SQL，不碰加密。
    """
    p = normalize(prefix)
    if not p:
        return []
    n = clamp_limit(limit)
    hi = upper_bound(p)
    cur = conn.cursor()
    if hi is None:
        cur.execute(FALLBACK_SQL, (p + '%', n))
    else:
        cur.execute(PREFIX_SQL, (p, hi, n))
    rows = cur.fetchall()
    return [r[0] for r in rows if r and r[0]]
