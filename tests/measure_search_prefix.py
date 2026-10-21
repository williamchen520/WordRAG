# -*- coding: utf-8 -*-
"""前缀搜索量测：`LIKE 'p%'` vs 区间扫描（**只读，不改任何生产代码**）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_search_prefix.py
    ./venv_rag/Scripts/python.exe tests/measure_search_prefix.py --skip-slow   # 跳过大前缀的整表计时

为什么要有它：V11.83 量加密时顺手发现 `/api/search` 冷启动 254–529 ms，
一查执行计划是 **SCAN**（整表扫 238 万行）。本次要回答四件事，都要数字：

  ① 计划到底是什么？   —— 四种写法各自的 `EXPLAIN QUERY PLAN`，
                          以及「为什么 LIKE 用不上索引」的**直接证据**
                          （同一库打开 `case_sensitive_like` 就变 SEARCH）。
  ② 快多少？           —— A/B **交错**跑，取中位数与 p95。
  ③ 结果一样吗？       —— 这是换写法唯一真正的风险：词数、词表、顺序必须逐条相同。
  ④ 边界呢？           —— 单字符 / `z` 尾 / 通配符 / 引号 / 非 ASCII / 超长前缀。

结论落在 `report_search_prefix.json`（同目录，**产物不进库**），文档里的数字从这里抄。

口径（铁律 60）：
  · A/B 交错执行（A1 B1 A2 B2 …），不「先跑完 A 再跑 B」——否则后跑的吃热缓存。
  · 延迟取**中位数**并给 p95；「最快那一次」只反映页缓存命中，不进结论。
  · 词数是 `count(DISTINCT word)`，不是行数：words 表 238 万行 / 141 万词。
"""
from __future__ import print_function

import argparse
import io
import json
import os
import sqlite3
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe   # noqa: E402
    make_console_safe()
except Exception:                              # noqa: BLE001
    pass

import prefix_search                            # noqa: E402

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
# 产物单独一个文件名：`measure_sqlcipher.py` 也写 `report.json`，两个脚本
# 共用同一个路径会互相覆盖（V11.84 第一次跑就把它冲掉了 —— 可再生，但没必要）。
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   'report_search_prefix.json')

# 前缀样本：单字母 / 双字母 / 三字母 / 长前缀 / 冷门 / 尾部字母
PREFIXES = ['a', 'r', 's', 'ru', 'pre', 'un', 'con', 'dis', 'qu', 'th',
            'z', 'xyz', 'etymo']
# 单字母前缀要扫大半个索引，整表 LIKE 计时只挑 3 个，其余只比结果不比秒数
SLOW_PREFIXES = {'a', 'r', 's', 'z'}

LIKE_SQL = 'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?'
RANGE_SQL = prefix_search.PREFIX_SQL


def connect():
    return sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)


def sect(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


def plan(conn, sql, args=()):
    return [r[3] for r in conn.execute('EXPLAIN QUERY PLAN ' + sql, args)]


def timeit(conn, sql, args, reps=1):
    best = None
    for _ in range(reps):
        t0 = time.perf_counter()
        rows = conn.execute(sql, args).fetchall()
        dt = (time.perf_counter() - t0) * 1000.0
        if best is None or dt < best:
            best = dt
    return best, rows


def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    k = min(len(s) - 1, int(round((len(s) - 1) * q)))
    return s[k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rounds', type=int, default=3, help='A/B 交错轮数（默认 3）')
    ap.add_argument('--skip-slow', action='store_true', help='跳过单字母的整表计时')
    args = ap.parse_args()

    if not os.path.exists(DB):
        print('找不到主库：%s' % DB)
        return 2

    conn = connect()
    report = {'db': DB, 'db_mb': round(os.path.getsize(DB) / 1048576.0, 1),
              'sqlite': sqlite3.sqlite_version, 'rounds': args.rounds}

    # ------------------------------------------------------------------ §0
    sect('§0 数据不变量（区间判据依赖「word 全小写」）')
    rows, words = (conn.execute('SELECT count(*), count(DISTINCT word) FROM words')
                   .fetchone())
    print('  行数 %s / 不同词 %s / 库 %.1f MB'
          % (format(rows, ','), format(words, ','), report['db_mb']))

    upper_any = conn.execute(
        "SELECT count(DISTINCT word) FROM words WHERE word GLOB '*[A-Z]*'").fetchone()[0]
    upper_first = conn.execute(
        "SELECT count(DISTINCT word) FROM words WHERE word >= 'A' AND word < '['").fetchone()[0]
    non_az = conn.execute(
        "SELECT count(DISTINCT word) FROM words WHERE NOT (word >= 'a' AND word < '{')"
    ).fetchone()[0]
    print('  含大写字母的词  : %d' % upper_any)
    print('  大写开头的词    : %d' % upper_first)
    print('  不以 a–z 开头的词: %s' % format(non_az, ','))
    report['rows'] = rows
    report['distinct_words'] = words
    report['words_with_upper'] = upper_any
    report['words_upper_first'] = upper_first
    report['words_non_az'] = non_az
    if upper_any:
        print('  ⚠ 词库里有大写字母 —— 区间扫描是区分大小写的字节比较，')
        print('    下游 `query_prefix` 只 lower 入参，会静默漏词。必须先决定口径。')

    # ------------------------------------------------------------------ §1
    sect('§1 执行计划（为什么 LIKE 用不上索引）')
    p = 'ru'
    lo, hi = prefix_search.bounds(p)
    cases = [
        ('LIKE（默认，大小写不敏感）', LIKE_SQL, (p + '%', 10)),
        ('区间（本版采用）', RANGE_SQL, (lo, hi, 10)),
    ]
    report['plans'] = {}
    for label, sql, a in cases:
        pl = plan(conn, sql, a)
        report['plans'][label] = pl
        print('  %-26s %s' % (label, pl[0] if pl else '(' + '无' + ')'))

    # 直接证据：同一个库、同一条 SQL，只把连接级开关打开
    conn.execute('PRAGMA case_sensitive_like=ON')
    pl_cs = plan(conn, LIKE_SQL, (p + '%', 10))
    conn.execute('PRAGMA case_sensitive_like=OFF')
    report['plan_like_case_sensitive'] = pl_cs
    print('  %-26s %s' % ('LIKE + case_sensitive_like', pl_cs[0] if pl_cs else '无'))
    print('  → LIKE 本身没有变，变的是「比较是否按字节」；'
          'BINARY 索引只服务字节比较。')
    print('  → 我们**不打开**这个开关：它是连接级的，会连带改掉')
    print('     oewn.py 里 `name LIKE \'idx_%\'` 那类查询的语义。')

    # ------------------------------------------------------------------ §2
    sect('§2 延迟（A/B 交错，中位数 / p95）')
    like_ms, range_ms = [], []
    for p in PREFIXES:
        if args.skip_slow and p in SLOW_PREFIXES:
            print('  - %-8s 跳过' % p)
            continue
        lo, hi = prefix_search.bounds(p)
        a_list, b_list = [], []
        for _ in range(args.rounds):
            dt_a, rows_a = timeit(conn, LIKE_SQL, (p + '%', 10))
            dt_b, rows_b = timeit(conn, RANGE_SQL, (lo, hi, 10))
            a_list.append(dt_a)
            b_list.append(dt_b)
        ma, mb = statistics.median(a_list), statistics.median(b_list)
        like_ms.append(ma)
        range_ms.append(mb)
        print('  %-8s LIKE %9.2f ms   RANGE %7.2f ms   ×%6.1f'
              % (p, ma, mb, (ma / mb) if mb else 0))

    report['like_median_ms'] = round(statistics.median(like_ms), 2)
    report['range_median_ms'] = round(statistics.median(range_ms), 2)
    report['like_p95_ms'] = round(pct(like_ms, 0.95), 2)
    report['range_p95_ms'] = round(pct(range_ms, 0.95), 2)
    report['speedup_median'] = round(statistics.median(like_ms) /
                                     statistics.median(range_ms), 1)
    report['speedup_p95'] = round(pct(like_ms, 0.95) / pct(range_ms, 0.95), 1)
    report['per_prefix'] = [
        {'prefix': p, 'like_ms': round(a, 2), 'range_ms': round(b, 2)}
        for p, a, b in zip(PREFIXES, like_ms, range_ms)]
    print('  中位：LIKE %.2f ms → RANGE %.2f ms（×%.1f）'
          % (report['like_median_ms'], report['range_median_ms'],
             report['speedup_median']))
    print('  p95 ：LIKE %.2f ms → RANGE %.2f ms（×%.1f）'
          % (report['like_p95_ms'], report['range_p95_ms'], report['speedup_p95']))

    # ------------------------------------------------------------------ §3
    sect('§3 结果等价（词数 / 词表 / 顺序）')
    bad = 0
    for p in PREFIXES:
        lo, hi = prefix_search.bounds(p)
        n_like = conn.execute(
            'SELECT count(DISTINCT word) FROM words WHERE word LIKE ?',
            (p + '%',)).fetchone()[0]
        n_range = conn.execute(
            'SELECT count(*) FROM (SELECT DISTINCT word FROM words '
            'WHERE word >= ? AND word < ?)', (lo, hi)).fetchone()[0]
        # 大前缀（单字母）不整表比对：词表几十万条，比前 500 条 + 总词数足够
        take = 500 if n_like > 50000 else 2000000
        scope = '前 %d 条' % take if take != 2000000 else '全表'
        l_rows = [r[0] for r in conn.execute(
            'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?',
            (p + '%', take))]
        r_rows = [r[0] for r in conn.execute(RANGE_SQL, (lo, hi, take))]
        same = l_rows == r_rows
        if not (n_like == n_range and same):
            bad += 1
        print('  %-8s 词数 LIKE %8s / RANGE %8s   %s  %s'
              % (p, format(n_like, ','), format(n_range, ','), scope,
                 'ok' if (n_like == n_range and same) else '✗ 不一致'))
    report['equivalence_bad'] = bad
    print('  不一致的前缀：%d 个（必须 0）' % bad)

    # ------------------------------------------------------------------ §4
    sect('§4 边界（含「预期差异」与「非预期差异」的区分）')
    # 第三列 = 预期：'same' 必须逐条相同；'diff' 是**已知的行为变化**（通配符按字面处理）。
    edges = [
        ('单字符 r', 'r', 'same'),
        ('词就是前缀 ru', 'ru', 'same'),
        ('尾部字母 z', 'z', 'same'),
        ('不存在 xyz', 'xyz', 'same'),
        ('通配符 %', '%', 'diff'),
        ('通配符 _', '_', 'diff'),
        ('下划线前缀 r_', 'r_', 'diff'),
        ('引号 r\'u', "r'u", 'same'),
        ('大写 RU（应等价 ru）', 'RU', 'same'),
        ('两端空白 "  ru "', '  ru  ', 'same'),
        ('非 ASCII ü', '\u00fc', 'same'),
        ('中文 词', '\u8bcd', 'same'),
        ('emoji', '\U0001f600', 'same'),
        ('超长前缀', 'r' * 300, 'same'),
        ('空串', '', 'diff'),
    ]
    report['edges'] = {}
    unexpected = 0
    for label, p, expect in edges:
        lo = prefix_search.bounds(p)
        got = prefix_search.query_prefix(conn, p, 5)
        like = [r[0] for r in conn.execute(LIKE_SQL,
                                           (prefix_search.normalize(p) + '%', 5))]
        same = got[:5] == like
        report['edges'][label] = {'range': got[:5], 'like': like,
                                  'expect': expect, 'same': same}
        if expect == 'same' and not same:
            unexpected += 1
            tag = '✗ 非预期差异'
        elif expect == 'diff' and same:
            tag = '? 预期有差异但相同'
        elif expect == 'diff':
            tag = '（预期差异：通配符/空串按字面）'
        else:
            tag = 'ok'
        print('  %-22s RANGE=%-3d LIKE=%-3d %s %s'
              % (label, len(got), len(like), tag, (got[:3] if got else '')))
    report['edges_unexpected'] = unexpected
    print('  非预期差异：%d 个（必须 0；`%s` / `_` / 空串的差异见模块 docstring）'
          % (unexpected, '%'))

    # 上界函数本身的边界：U+10FFFF 结尾给不出上界 → 必须返回 None
    top = prefix_search.upper_bound('a' + chr(0x10FFFF))
    report['upper_bound_top'] = top
    print('  upper_bound("a\\U0010FFFF") = %r（必须是 None，调用方退回 LIKE）' % (top,))
    db_bound = prefix_search.upper_bound('a' + chr(0xD7FF))
    print('  upper_bound("a\\uD7FF") = %r（跳过代理区）' % (db_bound,))

    conn.close()
    with io.open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print('\n报告：%s' % OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
