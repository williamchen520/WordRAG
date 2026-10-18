# -*- coding: utf-8 -*-
"""
measure_route_sql_profile.py —— **回答「慢在哪」**：把每个路由里的 SQL 逐条计时。

上一支脚本（`measure_retrieval_cost.py`）量到「一次查词合计约 130 ms、12 个连接」，
而本脚本的前提先自立：开满 8 个库只要 **3.5 ms**（连一边执行一次 `select 1` 的中位），
所以**连接池的上限 ≈ 4%**，不值得做。真正的成本必须在 SQL 里找。

做法：给 `sqlite3.connect` 套一层壳，让返回的连接的 `execute()` 记录耗时与 SQL 文本；
每个路由单独取一次，把「占该路由耗时比例最高」的几条语句打出来。

只读不改任何服务代码。用法：
    cd web_service && python ../tests/measure_route_sql_profile.py
"""
from __future__ import print_function

import os
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVC = os.path.join(ROOT, 'web_service')
DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')

sys.path.insert(0, SVC)
os.chdir(SVC)

_real_connect = sqlite3.connect
RECORDS = []
_ENABLE = [False]


class _CursorProxy(object):
    """⚠️ V11.47 踩坑：第一版少了 `__setattr__` 转发，服务代码里的
    `cur.row_factory = sqlite3.Row` 被设到代理对象上、真游标毫不知情 →
    行变成 tuple → `/api/word/take` 直接 500，而脚本照样打出「23.9 ms」这种假数字。
    **探针改变了被测行为**，属于「失败伪装成成功」。故此处必须转发属性写入，
    且下面每条路由都要显式断言 HTTP 200。"""

    def __init__(self, cur, dbname):
        object.__setattr__(self, '_cur', cur)
        object.__setattr__(self, '_db', dbname)

    def execute(self, sql, *a, **k):
        if not _ENABLE[0]:
            return self._cur.execute(sql, *a, **k)
        t0 = time.time()
        try:
            return self._cur.execute(sql, *a, **k)
        finally:
            RECORDS.append((self._db, (time.time() - t0) * 1000.0, str(sql)))

    def executemany(self, sql, *a, **k):
        return self._cur.executemany(sql, *a, **k)

    def __setattr__(self, name, value):
        setattr(self._cur, name, value)

    def __getattr__(self, name):
        return getattr(self._cur, name)

    def __iter__(self):
        return iter(self._cur)


class _ConnProxy(object):
    def __init__(self, conn, dbname):
        object.__setattr__(self, '_conn', conn)
        object.__setattr__(self, '_db', dbname)

    def execute(self, sql, *a, **k):
        if not _ENABLE[0]:
            return self._conn.execute(sql, *a, **k)
        t0 = time.time()
        try:
            return self._conn.execute(sql, *a, **k)
        finally:
            RECORDS.append((self._db, (time.time() - t0) * 1000.0, str(sql)))

    def cursor(self, *a, **k):
        return _CursorProxy(self._conn.cursor(*a, **k), self._db)

    def __setattr__(self, name, value):
        setattr(self._conn, name, value)

    def __getattr__(self, name):
        return getattr(self._conn, name)


def _patched_connect(*args, **kwargs):
    target = args[0] if args else kwargs.get('database', '?')
    s = str(target).replace('\\', '/')
    dbname = (s.split('?')[0]).rsplit('/', 1)[-1] if '/' in s else s
    return _ConnProxy(_real_connect(*args, **kwargs), dbname)


def short_sql(sql, n=88):
    return re.sub(r'\s+', ' ', ' '.join(sql.split()))[:n]


def main():
    lines = []
    go = lines.append
    NG = []

    sqlite3.connect = _patched_connect
    try:
        import web_api
        import word_family as wf
        import collocation as collocation_query
        import ecdict as ecdict_query
        import polarity as polarity_query
        import zipf as zipf_query
        import oewn as oewn_query
        import us_pron as us_pron_query

        web_api.DB_PATH = MAIN_DB
        web_api.USER_DB_PATH = os.path.join(DATA, 'vocab_user.db')
        web_api.FAMILY_DB_PATH = os.path.join(DATA, 'word_family.db')
        wf.set_main_db(MAIN_DB)
        wf.set_family_db(web_api.FAMILY_DB_PATH)
        wf.set_zipf_db(os.path.join(DATA, 'wordfreq.db'))
        collocation_query.set_colloc_db(os.path.join(DATA, 'collocations.db'))
        ecdict_query.set_ecdict_db(os.path.join(DATA, 'ecdict.db'))
        polarity_query.set_polarity_db(os.path.join(DATA, 'polarity.db'))
        zipf_query.set_wordfreq_db(os.path.join(DATA, 'wordfreq.db'))
        oewn_query.set_oewn_db(os.path.join(DATA, 'oewn.db'))
        us_pron_query.set_cmudict_db(os.path.join(DATA, 'cmudict.db'))

        client = web_api.app.test_client()
        routes = [
            ('/api/word/{w}', 'take'),
            ('/api/word/{w}/collocations', 'take'),
            ('/api/word/{w}/cooccurrence', 'take'),
            ('/api/word/{w}/wordnet', 'take'),
        ]

        go('=' * 96)
        go('每个路由内部的 SQL 开销（同一个词 `take`，取多次中位数）')
        go('=' * 96)

        route_tot = {}
        for tmpl, w in routes:
            url = tmpl.format(w=w)
            client.get(url)          # 预热
            best = None
            best_status = [0]
            for _ in range(3):
                RECORDS[:] = []
                _ENABLE[0] = True
                t0 = time.time()
                resp = client.get(url)
                wall = (time.time() - t0) * 1000.0
                _ENABLE[0] = False
                recs = list(RECORDS)
                if best is None or wall < best[0]:
                    best = (wall, recs)
                    best_status[0] = resp.status_code
            wall, recs = best
            _ENABLE[0] = False
            if best_status[0] != 200:
                NG.append('%s -> HTTP %d（探针/服务有问题，下面的数字无效）'
                          % (url, best_status[0]))
            # 同一条 SQL 在同一路由里出现多次 → 归并
            agg = {}
            for db, ms, sql in recs:
                key = (db, short_sql(sql, 60))
                a = agg.setdefault(key, [0.0, 0])
                a[0] += ms
                a[1] += 1
            sql_total = sum(v[0] for v in agg.values())
            route_tot[url] = (wall, sql_total, len(recs))
            go('')
            go('■ %s   端到端 %.1f ms | SQL 合计 %.1f ms（占 %.0f%%）| %d 次 execute'
               % (url, wall, sql_total, sql_total * 100.0 / max(wall, 1e-9), len(recs)))
            ranked = sorted(agg.items(), key=lambda kv: -kv[1][0])[:5]
            for (db, sql), (ms, cnt) in ranked:
                go('    %6.2f ms  ×%d  [%s]  %s' % (ms, cnt, db, short_sql(sql, 74)))
            if len(agg) > 5:
                go('    …… 其余 %d 种语句合计 %.2f ms'
                   % (len(agg) - 5, sum(v[0] for _, v in ranked[5:] if True) or
                      sum(v[0] for k, v in agg.items() if k not in {r[0] for r in ranked})))

        go('')
        go('-' * 96)
        go('小结：端到端 − SQL = 「路由自己的 Python 开销」（拼 JSON / 归一化 / 排序）')
        go('%-34s %10s %10s %12s' % ('路由', '端到端', 'SQL', 'Python'))
        for url, (wall, sql_total, n) in route_tot.items():
            go('%-34s %9.1f %9.1f %11.1f' % (url, wall, sql_total, wall - sql_total))
    finally:
        sqlite3.connect = _real_connect
        _ENABLE[0] = False

    if NG:
        lines.append('')
        lines.append('**NG** 以下路由没拿到 200，数字不成立：')
        for x in NG:
            lines.append('   ' + x)
    ok = bool(route_tot) and not NG
    for line in lines:
        print(line)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
