# -*- coding: utf-8 -*-
"""
measure_retrieval_cost.py —— **回答「检索层要不要优化」之前先量事实**（铁律 5/11）。

本脚本只读不写，不改任何服务代码，退出码 0/1（1 = 自己量崩了 / 空转）。

量三件事：
  ① 每个路由**平均耗时**（多次取中位数，避开冷启动）
  ② 每个路由**现开了几个 sqlite 连接**、分别是哪个库 —— 用来判断「是不是每次请求
     都在重复 open 同一批 145 MB / 81 MB 的库」
  ③ 「一次查词」前端到底打了几枪、总耗时多少 —— 单点再快，加总也可能慢

用法：
    cd web_service && python ../tests/measure_retrieval_cost.py
    cd web_service && python ../tests/measure_retrieval_cost.py --repeats 5
"""
from __future__ import print_function

import argparse
import os
import sqlite3
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVC = os.path.join(ROOT, 'web_service')
DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')

sys.path.insert(0, SVC)
# 服务代码的相对路径依赖 cwd == web_service（与 `python web_api.py` 的启动方式一致）
os.chdir(SVC)

# ---------------------------------------------------------------- 连接计数
_real_connect = sqlite3.connect
CONNECTS = []


def _counting_connect(*args, **kwargs):
    target = args[0] if args else kwargs.get('database', '?')
    CONNECTS.append(str(target))
    return _real_connect(*args, **kwargs)


def short_db(p):
    """只保留库文件名，方便读。"""
    s = str(p).replace('\\', '/')
    if '?' in s:
        s = s.split('?')[0]
    return s.rsplit('/', 1)[-1] or s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repeats', type=int, default=3)
    ap.add_argument('--words', default='take,radio,orchestra,photosynthesis,zymurgy')
    args = ap.parse_args()

    lines, ok = _measure(args.repeats, [w.strip() for w in args.words.split(',') if w.strip()])
    for line in lines:
        print(line)
    return 0 if ok else 1


def _measure(repeats, words):
    out = []
    go = out.append
    fails = []

    sqlite3.connect = _counting_connect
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
            ('/api/word/{w}', '主查询（词条 + 派生 + 分类）'),
            ('/api/word/{w}/metadata', '元数据'),
            ('/api/word/{w}/relations', '关系'),
            ('/api/word/{w}/collocations', '搭配'),
            ('/api/word/{w}/cooccurrence', '共现网络'),
            ('/api/word/{w}/wordnet', '词网义项'),
            ('/api/word/{w}/pron-us', '美式读音'),
            ('/api/word/{w}/network', '词源网络'),
            ('/api/word/{w}/reference', '参考'),
        ]

        go('=' * 78)
        go('① 每个路由：中位耗时 + 开了几个 sqlite 连接')
        go('=' * 78)
        go('%-26s %10s %8s   %s' % ('路由', '中位(ms)', '连接数', '连了哪些库'))
        go('-' * 78)

        table = {}
        for tmpl, desc in routes:
            lat, conns = [], []
            for w in words:
                url = tmpl.format(w=w)
                CONNECTS[:] = []
                t0 = time.time()
                try:
                    # 预热一次，避开 sqlite 页缓存 / OS 文件缓存的冷启动
                    client.get(url)
                    CONNECTS[:] = []
                    t1 = time.time()
                    r = client.get(url)
                    lat.append((time.time() - t1) * 1000.0)
                    conns.append(list(CONNECTS))
                    if r.status_code >= 500:
                        fails.append('%s -> HTTP %d' % (url, r.status_code))
                except Exception as e:  # noqa: BLE001
                    fails.append('%s -> %s' % (url, e))
            if not lat:
                go('%-26s   ** 全部失败 **' % tmpl)
                continue
            med = statistics.median(lat)
            nconn = statistics.median([len(c) for c in conns])
            dbs = sorted({short_db(x) for c in conns for x in c})
            table[tmpl] = (med, nconn, dbs)
            go('%-26s %10.1f %8.0f   %s' % (tmpl, med, nconn, ','.join(dbs) or '-'))

        go('')
        go('样本词：%s（各 %d 次取中位）' % (', '.join(words), repeats))

        total_med = sum(v[0] for v in table.values())
        total_conn = sum(v[1] for v in table.values())
        all_dbs = sorted({d for v in table.values() for d in v[2]})
        go('')
        go('-' * 78)
        go('② 「一次查词」前端打的全套枪：中位合计 **%.0f ms**、现开 **%.0f 个连接**、'
           '摸到 **%d 个库**' % (total_med, total_conn, len(all_dbs)))
        go('   库清单：%s' % ', '.join(all_dbs))
        go('   ⚠️ 这些串行发生（浏览器并发有限），用户实际等待 ≥ 合计值。')
        go('')
        go('③ 慢的三个路由（占合计的比例）')
        ranked = sorted(table.items(), key=lambda kv: -kv[1][0])
        for tmpl, (med, nconn, dbs) in ranked[:3]:
            go('   %-26s %8.1f ms  %5.1f%%  (%d 连接)'
               % (tmpl, med, med * 100.0 / max(total_med, 1e-9), nconn))
        if len(ranked) > 3:
            go('   其余 %d 个合计 %.1f ms（%.1f%%）'
               % (len(ranked) - 3, sum(v[0] for _, v in ranked[3:]),
                  sum(v[0] for _, v in ranked[3:]) * 100.0 / max(total_med, 1e-9)))

        go('')
        go('④ 同一库在一次请求里被重复打开的次数（== 可以合并的连接）')
        per_req = {}
        for tmpl, (_m, _n, _d) in table.items():
            url = tmpl.format(w=words[0])
            CONNECTS[:] = []
            client.get(url)
            seq = [short_db(x) for x in CONNECTS]
            for i, d in enumerate(seq):
                per_req.setdefault(tmpl, []).append(d)
        dup = 0
        for tmpl, seq in per_req.items():
            if len(seq) != len(set(seq)):
                dup += 1
                seen = {}
                order = []
                for d in seq:
                    seen[d] = seen.get(d, 0) + 1
                    if d not in order:
                        order.append(d)
                rep = ', '.join('%s×%d' % (d, seen[d]) for d in order if seen[d] > 1)
                if rep:
                    go('   %-26s %s' % (tmpl, rep))
        if dup == 0:
            go('   无重复（每个路由里同一库至多开一次）')
    finally:
        sqlite3.connect = _real_connect

    if fails:
        go('')
        go('!! 失败的请求：')
        for f in fails[:10]:
            go('   ' + f)
    ok = bool(out) and len(out) >= 8 and not fails
    if not ok:
        out.append('**NG** 产出太少或有请求失败，脚本大概率空转')
    return out, ok


if __name__ == '__main__':
    sys.exit(main())
