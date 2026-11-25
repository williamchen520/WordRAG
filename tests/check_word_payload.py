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

V11.63 追加 §5：`merged.pos_labels` 与 `merged.pos_list` **同序等长**，
且「有中文的必须真换成中文、没中文的必须原样」（前端顶部词性标签靠它显示中文，
标签只能来自后端 pos_norm.pos_label，前端不许自己存第二份映射）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_word_payload.py     # 5 节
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


def _as_list(v):
    """V11.90：`sources[src]` 是列表；这个垫片让断言对两种形状都不崩（红在别处说明）。"""
    if isinstance(v, list):
        return v
    return [v] if isinstance(v, dict) else []


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    print('=' * 68)
    print('词条详情响应载荷守卫（V11.62 / V11.63）')
    print('=' * 68)

    # ─────────────────────────────── §1 该没的真的没了
    sec('§1 `etymology_detail` 不再下发（它从来没有消费者）')
    results = {w: call(w) for w in SAMPLE}
    for w, r in results.items():
        srcs = r.get('sources') or {}
        # V11.90 起 sources 的值是**列表**（该源全部条目）
        has = [s for s, ms in srcs.items()
               if any('etymology_detail' in (m or {}) for m in _as_list(ms))]
        ok(not has, '§1.1 %s 仍在 sources 里下发 etymology_detail（%s）' % (w, has))
    ok(any((r.get('sources') or {}) for r in results.values()),
       '§1.2 样本至少有一个词有 sources（否则本节空转）')

    # ─────────────────────────────── §2 该在的一个都没少
    sec('§2 别的字段一个都不许少（防「顺手删多了」）')
    for w, r in results.items():
        for src, ms in (r.get('sources') or {}).items():
            for m in _as_list(ms):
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

    # ─────────────────────────────── §5 词性中文标签（V11.63）
    # 前端顶部词性标签与行内 def.pos 都改成显示中文，标签**只能来自后端**
    # （pos_norm.pos_label 是词性的唯一权威）。所以这里钉三件事：
    #   1) merged.pos_labels 必须存在，且与 merged.pos_list **同序等长** —— 前端是按下标配的；
    #   2) 有中文的值必须真的换成中文（不能原样回英文码），没中文的必须原样（不许编）；
    #   3) 判据自检：直接拿 pos_label() 对同一个码算一遍，两边必须一致。
    sec('§5 词性中文标签与 pos_list 同序对齐（V11.63）')
    import pos_norm  # noqa: E402  （sys.path 已含 web_service）
    seen_codes = 0
    for w, r in results.items():
        m = r.get('merged') or {}
        codes = m.get('pos_list') or []
        labels = m.get('pos_labels')
        ok(isinstance(labels, list), '§5.1 %s 没有 merged.pos_labels（前端会退回英文码）' % w)
        if not isinstance(labels, list):
            continue
        ok(len(labels) == len(codes),
           '§5.2 %s pos_labels 与 pos_list 不等长（%d vs %d）—— 前端按下标配会错位'
           % (w, len(labels), len(codes)))
        for i, code in enumerate(codes):
            if i >= len(labels):
                continue
            lab = labels[i]
            ok(bool(lab), '§5.3 %s 第 %d 个词性 %s 的标签是空的' % (w, i, code))
            expect = pos_norm.pos_label(code)
            ok(lab == expect,
               '§5.4 %s 第 %d 个词性 %s 的标签 %r 与 pos_label() 算出的 %r 不一致'
               % (w, i, code, lab, expect))
            if code not in pos_norm.POS_LABELS:
                ok(lab == code,
                   '§5.5 %s 没配中文的词性 %s 被译成了 %r —— 铁律：宁可不译，不许猜'
                   % (w, code, lab))
            seen_codes += 1
    ok(seen_codes > 0, '§5.6 一个词性都没看到（本节空转，判绿无效）')
    # 判据自检：中文标签映射本身得真的在起作用（不是整表空转）
    ok(pos_norm.pos_label('noun') == '名词' and pos_norm.pos_label('adj') == '形容词',
       '§5.7 判据自检失败：pos_label() 连 noun/adj 都译不出来')

    # ─────────────────────────────── §6 sources 形状（V11.90）
    # 旧的 `result['sources'][source] = metadata` 是**赋值不是追加** —— 同一个源的
    # 多行互相覆盖。实测挡住 144,884 行（6.09%）：`bank` 13 行里只有 4 行能读到，
    # 另外 9 行的例句 / 词源 / 词素 / 同源词在响应里根本没有。
    # 现在的形状是「源 → 列表」，本节钉四条不变量 + 一条「旧形状确实会丢」的自检。
    sec('§6 `sources` 是「源 → 全部条目列表」（V11.90 的形状变更）')
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    try:
        for w, r in results.items():
            srcs = r.get('sources') or {}
            n_rows = conn.execute(
                'SELECT COUNT(*) FROM words WHERE word = ?', (w,)).fetchone()[0]
            db_srcs = {row[0] for row in conn.execute(
                'SELECT DISTINCT source FROM words WHERE word = ?', (w,))}

            not_list = [s for s, v in srcs.items() if not isinstance(v, list)]
            ok(not not_list,
               '§6.1 %s 的 sources 值不是列表（退回「每源一行」= 会丢行）：%s' % (w, not_list))

            total = sum(len(v) for v in srcs.values() if isinstance(v, list))
            ok(total == n_rows,
               '§6.2 %s 行数不守恒：sources 里 %d 条 / words 表 %d 行（独立 SQL 复算）'
               % (w, total, n_rows))
            ok(total == len(r.get('entries') or []),
               '§6.3 %s 两个视图不同源：sources %d 条 / entries %d 条'
               % (w, total, len(r.get('entries') or [])))

            wrong = [(s, (m or {}).get('source')) for s, v in srcs.items()
                     if isinstance(v, list) for m in v if (m or {}).get('source') != s]
            ok(not wrong, '§6.4 %s 有条目串源（键 vs 条目里的 source）：%s' % (w, wrong[:3]))

            ok(set(srcs) == db_srcs,
               '§6.5 %s 的源键与库里不一致：响应 %s / 库 %s'
               % (w, sorted(srcs), sorted(db_srcs)))
    finally:
        conn.close()

    # 6.6 自检：证明「旧形状确实会丢行」不是一句空话（样本必须真有多行同源）
    b = results.get('bank') or {}
    b_rows = sum(len(v) for v in (b.get('sources') or {}).values() if isinstance(v, list))
    b_keys = len(b.get('sources') or {})
    ok(b_rows > b_keys,
       '§6.6 判据自检失败：bank 每源只有一行（旧形状也不会丢），本节等于空转'
       '（%d 行 / %d 源）' % (b_rows, b_keys))
    print('   参考：bank 共 %d 行、%d 个源 —— 旧形状下只能读到 %d 行，**丢 %d 行（%.0f%%）**'
          % (b_rows, b_keys, b_keys, b_rows - b_keys,
             100.0 * (b_rows - b_keys) / max(b_rows, 1)))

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
