# -*- coding: utf-8 -*-
"""
measure_panel_coverage.py —— **回答「前端这些面板，各自配不配占一个位」**。

前提：面板该留还是该砍，不取决于它「技术上有没有内容」，而取决于
**用户真的查一个词时，它有多大概率给出东西、给出多少**（铁律 20：
「覆盖率低先看分母是不是垃圾」—— 所以分母必须是**用户会查的词**，不是全库 238 万行）。

分层抽样（固定种子，可复现）：
    S1 常用词  —— zipf 最高的前 5000 里随机
    S2 中等词  —— zipf 落在正常区段
    S3 生僻词  —— 主库里有词条、但 zipf 查不到或很低

对每七个喂ս前端的接口记：命中率 / 中位响应字节 / 中位条目数，
并额外算「关系数据下发了多少、页面最多显示多少」（页面上限每类型 30 条）。

只读。用法：
    cd web_service && python ../tests/measure_panel_coverage.py
    cd web_service && python ../tests/measure_panel_coverage.py --per-stratum 60
"""
from __future__ import print_function

import argparse
import json
import os
import random
import sqlite3
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVC = os.path.join(ROOT, 'web_service')
DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')

sys.path.insert(0, SVC)
os.chdir(SVC)

SEED = 20261018
TOP_ZIPF = 5000


def pick_words(n_each):
    """返回 [('常用词', [w...]), ('中等词', [...]), ('生僻词', [...])]。"""
    rnd = random.Random(SEED)

    zf = sqlite3.connect(os.path.join(DATA, 'wordfreq.db'))
    rows = zf.execute('SELECT word, zipf FROM word_zipf ORDER BY zipf DESC LIMIT ?',
                      (TOP_ZIPF,)).fetchall()
    common_pool = [w for w, _z in rows]
    mid_pool = [w for w, z in zf.execute(
        'SELECT word, zipf FROM word_zipf WHERE zipf >= ? AND zipf < ?',
        (3.5, 4.5)).fetchall()]
    zf.close()

    main = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    have_zipf = {w for (w,) in zf.execute('SELECT word FROM word_zipf')} if False else None
    # 生僻词：主库有条目，但不在 wordfreq 表里（或 zipf < 3.0）
    zc = sqlite3.connect(os.path.join(DATA, 'wordfreq.db'))
    lowzipf = {w for (w,) in zc.execute('SELECT word FROM word_zipf WHERE zipf < 3.0')}
    known = set()
    for (w,) in zc.execute('SELECT word FROM word_zipf'):
        known.add(w)
    zc.close()

    max_rowid = main.execute('SELECT MAX(rowid) FROM words').fetchone()[0]
    rare = []
    tries = 0
    while len(rare) < n_each and tries < n_each * 60:
        tries += 1
        rid = rnd.randint(1, max_rowid)
        row = main.execute('SELECT word FROM words WHERE rowid = ?', (rid,)).fetchone()
        if not row:
            continue
        w = row[0]
        if not w or len(w) < 3 or ' ' in w or '-' in w:
            continue
        if w not in known or w in lowzipf:
            rare.append(w)
    main.close()

    def sample(pool, n):
        pool = [w for w in pool if w and (' ' not in w) and ('-' not in w)]
        if len(pool) <= n:
            return pool
        return rnd.sample(pool, n)

    return [('S1 常用词', sample(common_pool, n_each)),
            ('S2 中等词', sample(mid_pool, n_each)),
            ('S3 生僻词', rare[:n_each])]


PANELS = [
    ('/api/word/{w}', '释义+关系', lambda d: (
        len((d.get('metadata') or {}).get('entries') or []) > 0 or
        bool(d.get('relations_flat')),
        len(json.dumps(d, ensure_ascii=False)))),
    ('/api/word/{w}/collocations', '搭配', lambda d: (
        d.get('found') is True and bool(d.get('left') or d.get('right')),
        len(json.dumps(d, ensure_ascii=False)))),
    ('/api/word/{w}/cooccurrence', '共现网络', lambda d: (
        bool(d.get('edges')), len(json.dumps(d, ensure_ascii=False)))),
    ('/api/word/{w}/reference', 'ECDICT参考', lambda d: (
        d.get('found') is True, len(json.dumps(d, ensure_ascii=False)))),
    ('/api/word/{w}/pron-us', '美式读音', lambda d: (
        d.get('found') is True, len(json.dumps(d, ensure_ascii=False)))),
    ('/api/word/{w}/wordnet', '词网义项', lambda d: (
        bool(d.get('senses')), len(json.dumps(d, ensure_ascii=False)))),
    # ⚠️ V11.47 踩坑：词族 BluePrint 的响应是 `{ok, data:{...}}` 包着的（与 `/api/word/*`
    # 那些直接返回裸对象的路由**形状不同**），而之前的版本我直接取顶层 `members` →
    # 180 个词全部判成「没内容」，命中率 0%。看起来像「词族完全没用」，其实是判据错了。
    # **验证脚本的口径必须与被测代码一致**（铁律 9），故这里先剥 `data` 再判。
    ('/api/word-family/{w}', '词族', lambda d: (
        (lambda body: bool((body.get('members') or [])) or bool((body.get('roots') or [])))(
            d.get('data') or {}),
        len(json.dumps(d, ensure_ascii=False)))),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--per-stratum', type=int, default=60)
    args = ap.parse_args()

    import web_api
    import word_family as wf
    import collocation as collocation_query
    import ecdict as ecdict_query
    import polarity as polarity_query
    import zipf as zipf_query
    import oewn as oewn_query
    import us_pron as us_pron_query

    web_api.DB_PATH = MAIN_DB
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

    strata = pick_words(args.per_stratum)
    out = []
    go = out.append
    ng = []

    go('=' * 92)
    go('每类词上「七个面板」的命中率 / 中位字节（各层 %d 词，种子 %d）'
       % (args.per_stratum, SEED))
    go('=' * 92)

    grand = {}
    for label, words in strata:
        if not words:
            ng.append('%s 抽到 0 个词' % label)
            continue
        go('')
        go('■ %s（%d 词）' % (label, len(words)))
        go('  %-12s %8s %10s %8s' % ('面板', '命中率', '中位字节', '中位条目'))
        go('  ' + '-' * 46)
        for tmpl, name, probe in PANELS:
            hits, sizes, lat = [], [], []
            for w in words:
                t0 = time.time()
                r = client.get(tmpl.format(w=w))
                lat.append((time.time() - t0) * 1000.0)
                if r.status_code != 200:
                    ng.append('%s %s -> %d' % (name, w, r.status_code))
                    continue
                try:
                    d = json.loads(r.get_data(as_text=True))
                except Exception:  # noqa: BLE001
                    ng.append('%s %s -> JSON 解析失败' % (name, w))
                    continue
                ok, size = probe(d)
                hits.append(1 if ok else 0)
                sizes.append(size)
            if not sizes:
                go('  %-12s   ** 无有效样本 **' % name)
                continue
            rate = 100.0 * sum(hits) / len(hits)
            key = (label, name)
            grand.setdefault(name, []).append((label, rate, statistics.median(sizes)))
            go('  %-12s %7.0f%% %10d %8s' % (name, rate, statistics.median(sizes),
                                             '命中' if sum(hits) else '0'))

    # 关系数据的「下发 vs 显示」浪费
    go('')
    go('-' * 92)
    go('关系数据：下发多少 vs 页面最多显示多少（页面上限 = 每类型 30 条）')
    go('  %-12s %10s %10s %10s %10s' % ('层', '下发关系', '页面显示', '未显示', '显示率'))
    for label, words in strata:
        sent, shown = [], []
        for w in words:
            r = client.get('/api/word/' + w)
            if r.status_code != 200:
                continue
            flat = json.loads(r.get_data(as_text=True)).get('relations_flat') or {}
            nsent = nshown = 0
            for _t, v in flat.items():
                c = len(v)
                nsent += c
                nshown += min(30, c)
            sent.append(nsent)
            shown.append(nshown)
        if not sent:
            continue
        a, b = statistics.mean(sent), statistics.mean(shown)
        go('  %-12s %10.0f %10.0f %10.0f %9.0f%%' % (label, a, b, a - b, b * 100.0 / max(a, 1e-9)))

    go('')
    go('-' * 92)
    go('跨层小结（每面板在三层上的命中率）')
    go('  %-12s %10s %10s %10s' % ('面板', '常用词', '中等词', '生僻词'))
    for name, lst in grand.items():
        cells = []
        for want in ('S1 常用词', 'S2 中等词', 'S3 生僻词'):
            got = [x for x in lst if x[0] == want]
            cells.append('%9.0f%%' % got[0][1] if got else '       n/a')
        go('  %-12s %s' % (name, ' '.join(cells)))

    if ng:
        go('')
        go('!! 异常 %d 条（前 5）：' % len(ng))
        for x in ng[:5]:
            go('   ' + x)

    ok = bool(grand) and len(ng) <= 5
    if not ok:
        out.append('**NG** 样本不足或异常过多')
    for line in out:
        print(line)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
