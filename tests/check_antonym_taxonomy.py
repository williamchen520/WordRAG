#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""守卫：反义分类写进库里的结果，必须与权威模块**重算一遍**完全一致。

为什么要有它
------------
V11.33 把 23,689 条反义关系的分类槽（`sub_category` / `detail_category`）改写了一遍。
改写类的工作最容易出的错不是「改错」，而是：

  · 改了一半（干跑和真写不一致、某几条漏了）；
  · 后来有人又手工 UPDATE 过几行，和规则对不上了；
  · 前端隐藏名单与库里实际取值漂移 —— 于是「无效条目」在界面上照样露出来，
    或者反过来把正常反义一起藏了，而这两种都**不会让任何测试变红**。

所以这个守卫不信任任何手抄的清单，一律**从库里读、用规则重算、再对比**。

它盯五件事（每一件都能红）
------------------------
  §1 权威模块自洽：五个 kind 都有子类/细类/人话标签；前缀表无重叠且按长度降序；
     纯函数自检全过。
  §2 库里每一条反义关系都至少有一条分类行，且子类只能是四个合法值之一
     （老值 `antonym` / `antonyms` 必须已经不存在）。
  §3 **重算一致**：用 `classify()` 把 25,365 行重新算一遍，与库里逐行比对，
     必须 100% 相同 —— 这是「规则与数据没有漂移」的硬证据。
  §4 证据与 POS：`extra` 里必须能解析出 `antonym_taxonomy`；
     wordnet 行原有的 `pos` 一条都不许丢。
  §5 前端契约：`constants.js` 的隐藏名单 == 库里实际出现的「无效条目」子类；
     `app.js` 真的在用它（解析源码，不是看注释）。
     附反向约束：名单换成别的值时，比对必须失败。

用法：
    ./venv_rag/Scripts/python.exe tests/check_antonym_taxonomy.py
"""

import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

from antonym_taxonomy import (  # noqa: E402
    KINDS, KIND_TO_SUB, KIND_TO_DETAIL, KIND_TO_LABEL,
    NEGATION_PREFIXES, SUB_LEXICAL, SUB_DERIVED, SUB_COINED, SUB_INVALID,
    build_lexicon, classify, split_negation, _self_test,
)

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
CONST_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')
APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
REL_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'relation-module.js')

LEGAL_SUBS = {SUB_LEXICAL, SUB_DERIVED, SUB_COINED, SUB_INVALID}
FAILS = []


def check(cond, msg):
    if cond:
        print('  [ok ] %s' % msg)
    else:
        print('  [FAIL] %s' % msg)
        FAILS.append(msg)


def read_text(path):
    with open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def _mismatches(rows, verdict):
    """库里每一行 vs 规则重算，返回不一致的行说明。

    抽成独立函数是为了能被**反向约束**检验：故意塞一行错的进去，它必须报出来。
    （如果它永远返回空，「0 行不一致」就是假绿。）
    """
    out = []
    for _cat_id, source, sub, det, _extra, word, target in rows:
        v = verdict.get((word.lower(), target.lower()))
        if v is None:
            out.append('%s->%s %s: 规则里没有这一对' % (word, target, source))
        elif sub != v['sub_category'] or det != v['detail_category']:
            out.append('%s->%s %s: 库=%s/%s 规则=%s/%s'
                       % (word, target, source, sub, det,
                          v['sub_category'], v['detail_category']))
    return out


def _frontend_mismatch(js_list, db_invalid, sub_invalid):
    """前端隐藏名单 vs 库里实际取值 vs 权威模块常量，返回问题列表。

    同样抽出来，好让反向约束能把它放水后验证「比对真的在比」。
    """
    out = []
    if set(js_list) != set(db_invalid):
        out.append('隐藏名单与库里不一致：前端=%s 库=%s'
                   % (sorted(js_list), sorted(db_invalid)))
    if set(js_list) != {sub_invalid}:
        out.append('隐藏名单与权威模块不一致：前端=%s 常量=%s'
                   % (sorted(js_list), sub_invalid))
    return out


# ------------------------------------------------------------------ 1
def sec_authority():
    print('\n§1 权威模块自洽')
    check(set(KINDS) == set(KIND_TO_SUB) == set(KIND_TO_DETAIL) == set(KIND_TO_LABEL),
          '五个 kind 都有子类 / 细类 / 标签')
    check(len(set(KIND_TO_SUB.values())) >= 3,
          '子类至少有 3 个不同取值（否则细分退化成一种）')
    check(len(set(NEGATION_PREFIXES)) == len(NEGATION_PREFIXES), '前缀表无重复')
    lengths = [len(p) for p in NEGATION_PREFIXES]
    check(lengths == sorted(lengths, reverse=True),
          '前缀表按长度降序（否则 ant 会被 an 抢走）')
    check(split_negation('agonist', 'antagonist')[2] == 'ant',
          'ant 优先于 an（agonst 反例）')
    # 守卫自己不许崩：纯函数自检抛异常时，要报 FAIL 而不是把整轮打断
    try:
        n = _self_test()
    except Exception as e:                      # noqa: BLE001
        check(False, '纯函数自检抛异常：%s: %s' % (type(e).__name__, e))
    else:
        check(n == 0, '纯函数自检全部通过（不符 %d 项）' % n)


# ------------------------------------------------------------------ 2/3/4
def sec_db(conn):
    rows = conn.execute(
        'SELECT c.id, c.source, c.sub_category, c.detail_category, c.extra, r.word, r.target '
        'FROM relation_categories c JOIN relations r ON r.id=c.relation_id '
        "WHERE r.relation_type='antonym'").fetchall()
    conn_rows = conn.execute(
        "SELECT COUNT(*) FROM relations WHERE relation_type='antonym'").fetchone()[0]

    print('\n§2 覆盖与取值合法性（%d 条关系 / %d 条分类行）' % (conn_rows, len(rows)))
    orphan = conn.execute(
        'SELECT COUNT(*) FROM relations r WHERE r.relation_type=? AND NOT EXISTS ('
        "  SELECT 1 FROM relation_categories c WHERE c.relation_id=r.id)",
        ('antonym',)).fetchone()[0]
    check(orphan == 0, '没有「有关系但没分类行」的反义（漏 %d 条）' % orphan)

    subs = {r[2] for r in rows}
    check(subs <= LEGAL_SUBS, '子类取值全部合法：%s' % sorted(subs))
    stale = subs & {'antonym', 'antonyms'}
    check(not stale, '老值（英文字段名）已不存在：%s' % (sorted(stale) or '无'))

    print('\n§3 重算一致（规则与数据没有漂移）')
    pairs = sorted({(r[5].lower(), r[6].lower()) for r in rows})
    lex = build_lexicon(conn, pairs)
    verdict = {p: classify(p[0], p[1], lex) for p in pairs}
    mismatch = _mismatches(rows, verdict)
    check(not mismatch, '逐行重算与库里完全一致（不一致 %d 行）' % len(mismatch))
    for m in mismatch[:5]:
        print('      ' + m)
    # 反向约束：把一行故意改错，比对必须能抓到 —— 否则「0 行不一致」可能是假绿
    if rows:
        sample = [rows[0][:2] + ('假子类', '假细类') + rows[0][4:]]
        check(len(_mismatches(sample, verdict)) == 1,
              '§3 自测：故意改错一行必须被比对抓住')

    from collections import Counter
    dist = Counter(verdict[p]['kind'] for p in pairs)
    for k in KINDS:
        print('      %-10s %6d 条关系' % (k, dist[k]))
    check(sum(dist.values()) == conn_rows, '五个 kind 相加 = 全部反义关系数')

    print('\n§4 证据与 POS')
    bad_extra = 0
    lost_pos = 0
    for cat_id, source, sub, det, extra, word, target in rows:
        try:
            obj = json.loads(extra) if extra else {}
        except (TypeError, ValueError):
            bad_extra += 1
            continue
        if not isinstance(obj, dict) or 'antonym_taxonomy' not in obj:
            bad_extra += 1
        if source == 'wordnet' and 'pos' not in obj:
            lost_pos += 1
    check(bad_extra == 0, 'extra 都能解析且带证据（坏 %d 行）' % bad_extra)
    check(lost_pos == 0, 'wordnet 行的 pos 一条没丢（丢 %d 行）' % lost_pos)

    # 已知样例（回归时最先会坏的那几个）
    spot = {
        ('happy', 'unhappy'): SUB_DERIVED,
        ('abhorrent', 'nonabhorrent'): SUB_COINED,
        ('hot', 'cold'): SUB_LEXICAL,
        ('buy', 'sell'): SUB_LEXICAL,
    }
    bad = []
    for (w, t), want in spot.items():
        got = verdict.get((w, t), {}).get('sub_category')
        if got != want:
            bad.append('%s->%s 期望 %s 实际 %s' % (w, t, want, got))
    check(not bad, '已知样例分类正确：%s' % (bad or 'happy/abhorrent/hot/buy'))
    inval = conn.execute(
        "SELECT COUNT(*) FROM relation_categories c JOIN relations r ON r.id=c.relation_id "
        "WHERE r.relation_type='antonym' AND c.sub_category=?", (SUB_INVALID,)).fetchone()[0]
    check(inval > 0, '库里确实存在无效条目（%d 行）—— 否则隐藏逻辑是空转' % inval)
    return subs, inval


# ------------------------------------------------------------------ 5
def sec_frontend(conn, invalid_sub=SUB_INVALID):
    print('\n§5 前端契约（解析源码，不手抄）')
    const_src = read_text(CONST_JS)
    m = re.search(r'var\s+HIDDEN_RELATION_SUB_CATEGORIES\s*=\s*\[([^\]]*)\]', const_src)
    if not m:
        check(False, 'constants.js 里找不到 HIDDEN_RELATION_SUB_CATEGORIES')
        return
    js_list = re.findall(r"'([^']+)'", m.group(1))
    db_invalid = {r[0] for r in conn.execute(
        'SELECT DISTINCT sub_category FROM relation_categories c '
        'JOIN relations r ON r.id=c.relation_id '
        "WHERE r.relation_type='antonym' AND c.sub_category LIKE '%无效%'")}
    problems = _frontend_mismatch(js_list, db_invalid, invalid_sub)
    check(not problems, '隐藏名单 == 库里取值 == 权威常量（前端 %s / 库 %s）'
          % (js_list, sorted(db_invalid)))
    for p in problems:
        print('      ' + p)
    # 反向约束：名单换成别的值时，这个比对必须报错
    check(len(_frontend_mismatch(['反义关系·我自己编的'], db_invalid, invalid_sub)) == 2,
          '§5 自测：伪造名单必须被比对抓住（两项都应报）')

    # V11.121 后：关系面板从 app.js 拆到 relation-module.js，判据跟着搬。
    rel_src = read_text(REL_JS)
    check('HIDDEN_RELATION_SUB_CATEGORIES.indexOf(sub)' in rel_src,
          'relation-module.js 真的在读这份名单（不是只写注释）')
    check('hidden: isHiddenRelationSub(sub)' in rel_src,
          'relationItems 给每条打了 hidden 标记')
    check('if (it.hidden) continue;' in rel_src,
          'filteredRelationItems 真的跳过了 hidden')
    check('var hiddenRelationCount = Vue.computed' in rel_src,
          'hiddenRelationCount 存在（隐藏了多少条要能读出来）')
    html = read_text(os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html'))
    check('hiddenRelationCount' in html,
          'index.html 显示被隐藏的条数（降级不许静默）')


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    if not os.path.exists(DB):
        raise SystemExit('主库不存在：%s' % DB)
    sec_authority()
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    try:
        sec_db(conn)
        sec_frontend(conn)
    finally:
        conn.close()
    print('\n%s' % ('全部通过' if not FAILS else '失败 %d 项（见上）' % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == '__main__':
    raise SystemExit(main())
