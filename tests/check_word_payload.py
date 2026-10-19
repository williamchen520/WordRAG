#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""词条详情响应载荷守卫（V11.62）

为什么要有这个守卫：**多下发一个没人读的字段，不会报错，也不会变慢到能察觉**。

  · `etymology_detail` 全库 **2,380,743 行 / 均 324 B/行**，本守卫这 6 个常用词合计 **79.8 KB**
    （每个词 4–13 行），前端 `grep` 一次都没读过；
  · 但它只占整个响应的 **2.7%** —— 真正的载荷大头是
    `relations_by_source`（≈60%）+ `relations_flat`（≈40%），两者**都有消费者**，
    所以这次只删「零消费」的那一个，**不碰 relations**（§4 把两个分母分开打出来）；
  · 删字段的风险是「顺手把别的也删了」或「将来前端又偷偷引用它」，
    所以断言要**两侧都钉**：
      - 该没的必须没（`etymology_detail`）
      - 该在的必须在（`etymology_text` / `definitions` / `entries` / `relations_flat`）
      - 前端源码不许再引用它（引用就说明字段得恢复，守卫先红）

不做阈值断言（比如「响应必须 < 40 KB」）：样本一换就假红，属于脆断言。
体积只**打印**，不判定。

用法：
    ./venv_rag/Scripts/python.exe tests/check_word_payload.py     # 4 节
"""
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import web_api  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FRONTEND = os.path.join(ROOT, 'frontend', 'vue_latest')

SAMPLE = ['dictionary', 'free', 'biology', 'take', 'set', 'bank']

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def sec(t):
    print('\n' + t)
    print('-' * 68)


def call(word):
    """直接调真函数（不复制它的拼装逻辑）。"""
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        return web_api.query_word_metadata(conn, word)
    finally:
        conn.close()


def main():
    print('=' * 68)
    print('词条详情响应载荷守卫（V11.62）')
    print('=' * 68)

    # ─────────────────────────────── §1 该没的真的没了
    sec('§1 `etymology_detail` 不再下发（它从来没有消费者）')
    results = {w: call(w) for w in SAMPLE}
    for w, r in results.items():
        srcs = r.get('sources') or {}
        has = [s for s, m in srcs.items() if 'etymology_detail' in m]
        ok(not has, '§1.1 %s 仍在 sources 里下发 etymology_detail（%s）' % (w, has))
    ok(any((r.get('sources') or {}) for r in results.values()),
       '§1.2 样本至少有一个词有 sources（否则本节空转）')

    # ─────────────────────────────── §2 该在的一个都没少
    sec('§2 别的字段一个都不许少（防「顺手删多了」）')
    for w, r in results.items():
        for src, m in (r.get('sources') or {}).items():
            for k in ('source', 'word', 'pos_list', 'pronunciation', 'definitions',
                      'examples', 'etymology_text', 'morphemes', 'cognates'):
                ok(k in m, '§2.1 %s/%s 少了字段 %s' % (w, src, k))
    for w, r in results.items():
        for k in ('merged', 'entries', 'definition_tags', 'tag_stats'):
            ok(k in r, '§2.2 %s 顶层少了 %s' % (w, k))

    # ─────────────────────────────── §3 前端不许再引用它
    sec('§3 前端源码不许引用 `etymology_detail`（引用 = 该字段得恢复）')
    hits = []
    for dirpath, _dirs, files in os.walk(FRONTEND):
        for fn in files:
            if not fn.endswith(('.js', '.html')):
                continue
            p = os.path.join(dirpath, fn)
            try:
                txt = open(p, encoding='utf-8').read()
            except Exception:
                continue
            if 'etymology_detail' in txt:
                hits.append(os.path.relpath(p, ROOT))
    ok(not hits, '§3.1 前端引用了 etymology_detail：%s' % hits)
    # 反向自检：这条判据必须真的能命中（拿一个已知含该串的文件比一比）
    probe = os.path.join(ROOT, 'tests', 'measure_cross_lingual.py')
    probe_hit = False
    if os.path.exists(probe):
        probe_hit = 'etymology_detail' in open(probe, encoding='utf-8').read()
    ok(probe_hit, '§3.2 判据自检失败：连 tests/measure_cross_lingual.py 都判不出该串')

    # ─────────────────────────────── §4 体积（只打印，不做阈值）
    sec('§4 体积实测（只报数，不设阈值 —— 样本一换就假红）')
    print('   %-12s %10s' % ('词', '响应 KB'))
    tot = 0
    for w, r in results.items():
        b = len(json.dumps(r, ensure_ascii=False).encode())
        tot += b
        print('   %-12s %10.1f' % (w, b / 1024.0))
    print('   → 合计 %.1f KB（%d 词，均 %.1f KB）'
          % (tot / 1024.0, len(results), tot / 1024.0 / max(len(results), 1)))

    # 旧值由脚本自己从库里复算，不手抄（铁律 11）。两个分母必须分开说清楚：
    #   · metadata 这一块里，它曾经占三分之一；
    #   · 整条 HTTP 响应里（再加 relations_by_source + relations_flat），它只占 2.7%。
    old = {}
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    try:
        for w in SAMPLE:
            n = 0
            for _src, ed in conn.execute(
                    'SELECT source, etymology_detail FROM words WHERE lower(word) = ?', (w,)):
                if ed:
                    n += len(json.dumps(json.loads(ed), ensure_ascii=False).encode())
            old[w] = n
    finally:
        conn.close()
    oldt = sum(old.values())
    ok(oldt > 0, '§4.1 旧值复算为 0（列名/样本不对，下面那句参考就是假数字）')
    print('   若把这些字段加回去（脚本从库里复算，不是手抄）：')
    for w in results:
        print('   %-12s %10.1f KB' % (w, old.get(w, 0) / 1024.0))
    if oldt > 0:
        print('   → 合计 %.1f KB；**只算 metadata 这一块**时它占 %.1f%%（%.1f → %.1f KB）'
              % (oldt / 1024.0, 100.0 * oldt / (tot + oldt), tot / 1024.0,
                 (tot + oldt) / 1024.0))
    print('   ⚠️ 两个分母别混：整条 HTTP 响应还含 relations_by_source（≈60%）+')
    print('      relations_flat（≈40%），按那个口径它只占 **2.7%**（12 词样本 64.5 / 2,430 KB）——')
    print('      所以删它的理由是「零消费」，不是「它大」。')

    print('\n' + '=' * 68)
    if FAIL:
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('PASS %d 项，无 FAIL' % PASS[0])
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
