#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""反义分类回填的小库验证（真库 DDL，假数据）

为什么先跑这个
--------------
回填要改 25,365 条分类槽，目标是 4.4 GB 的主库。在碰它之前，先用**从主库抄来的
真实 DDL** 建一个几十行的临时库，把每条判据、每个"不许变"的约束都验一遍。
V11.32 那次也是这么做的（`check_wordnet_backfill.py`），所以敢一次写成功。

它验九件事（每一件都能红）
----------------------
  §1 五种 kind 各判对（derived / coined / gradable / lexical / inval）
  §2 多词目标：是词条的（definite article）**不许**被判成无效条目
  §3 `extra` 合并：wordnet 行原有的 `pos` 必须保留，同时多出 `antonym_taxonomy`
  §4 一条关系有两个来源行（kaikki + wordnet）时，两行都改、判定一致
  §5 relations 行数、relation_categories 行数**前后一模一样**
  §6 非反义分类行（synonym 那条）一个字都没动
  §7 幂等：写入后重跑，需要更新的行数 = 0
  §8 `diff_snapshot` 真的能抓到「非反义行被改了」（反向约束）
  §9 覆盖率：库里每一条反义关系都至少有一个分类行被改成目标子类

用法：
    ./venv_rag/Scripts/python.exe tests/check_antonym_backfill.py
"""

import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

from antonym_taxonomy import (  # noqa: E402
    SUB_LEXICAL, SUB_DERIVED, SUB_COINED, SUB_INVALID,
    DETAIL_GRADABLE, DETAIL_LEXICAL, DETAIL_DERIVED, DETAIL_COINED, DETAIL_INVALID,
)
import backfill_antonym_taxonomy as BT  # noqa: E402

EXTRA_KEY = BT.EXTRA_KEY
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FAILS = []


def check(cond, msg):
    if cond:
        print('  [ok ] %s' % msg)
    else:
        print('  [FAIL] %s' % msg)
        FAILS.append(msg)


def real_ddl():
    """从主库抄 DDL（只读）。主库不在时抛错，不静默跳过。"""
    if not os.path.exists(DB):
        raise SystemExit('主库不存在，无法取 DDL：%s' % DB)
    src = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    try:
        out = {}
        for name in ('words', 'relations', 'relation_categories'):
            row = src.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)
            ).fetchone()
            if not row:
                raise SystemExit('主库里没有表 %s' % name)
            out[name] = row[0]
        idx = [r[0] for r in src.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL")]
    finally:
        src.close()
    return out, idx


def build_temp_db(ddl):
    conn = sqlite3.connect(':memory:')
    for name in ('words', 'relations', 'relation_categories'):
        conn.execute(ddl[name])
    conn.execute('CREATE INDEX idx_words_word_source ON words(word, source)')

    # 词条库：只放判定需要的
    for w in ('happy', 'unhappy', 'abhorrent', 'free', 'unfree',
              'hot', 'cold', 'buy', 'sell', 'absolute', 'die',
              'definite article'):
        conn.execute('INSERT INTO words (word, source) VALUES (?,?)', (w, 'wordnet'))
    # 多词词条只来自 kaikki。注意 `indefinite article` 也必须是词条 ——
    # 否则它会因为「多词且不是词条」被判成无效条目，§2 的反向约束就测不到了。
    conn.execute("INSERT INTO words (word, source) VALUES ('definite article','kaikki')")
    conn.execute("INSERT INTO words (word, source) VALUES ('indefinite article','kaikki')")

    def rel(word, target, rtype='antonym'):
        cur = conn.execute(
            'INSERT INTO relations (word, target, relation_type, sources, refs) '
            'VALUES (?,?,?,?,?)',
            (word, target, rtype, json.dumps(['kaikki']), json.dumps([{'line_num': 1}])))
        return cur.lastrowid

    def cat(rid, source, sub, det, extra=None):
        conn.execute(
            'INSERT INTO relation_categories '
            '(relation_id, source, category, sub_category, detail_category, extra) '
            'VALUES (?,?,?,?,?,?)',
            (rid, source, '语义关系', sub, det,
             json.dumps(extra or {}, ensure_ascii=False)))

    # 判定需要的「可分级性」证据：hot / cold 有比较级屈折
    for w in ('hot', 'cold'):
        gid = rel(w, w + 'er', 'inflection')
        cat(gid, 'kaikki', '屈折形态学', '形容词/副词-比较级')

    # 非反义对照行（§6 要证明它一个字都没动）
    sid = rel('big', 'large', 'synonym')
    cat(sid, 'kaikki', 'synonym', 'synonyms')

    cases = []

    def add(word, target, sub='antonym', det='antonyms', extra=None, second_source=False):
        rid = rel(word, target)
        cat(rid, 'kaikki', sub, det, extra)
        if second_source:
            cat(rid, 'wordnet', '反义关系', '反义词', {'pos': 'adjective'})
        cases.append((rid, word, target))
        return rid

    add('happy', 'unhappy')                                    # derived
    add('abhorrent', 'nonabhorrent')                            # coined
    add('hot', 'cold')                                          # gradable
    add('buy', 'sell')                                          # lexical
    add('absolute', 'antonym(s) of')                            # inval
    add('die', 'come back to life')                             # inval（多词非词条）
    add('definite article', 'indefinite article')               # coined（但不是 inval）
    add('free', 'unfree', second_source=True)                   # 两来源行

    conn.commit()
    return conn, cases, sid


EXPECT = {
    ('happy', 'unhappy'): (SUB_DERIVED, DETAIL_DERIVED),
    ('abhorrent', 'nonabhorrent'): (SUB_COINED, DETAIL_COINED),
    ('hot', 'cold'): (SUB_LEXICAL, DETAIL_GRADABLE),
    ('buy', 'sell'): (SUB_LEXICAL, DETAIL_LEXICAL),
    ('absolute', 'antonym(s) of'): (SUB_INVALID, DETAIL_INVALID),
    ('die', 'come back to life'): (SUB_INVALID, DETAIL_INVALID),
    ('definite article', 'indefinite article'): (SUB_COINED, DETAIL_COINED),
    ('free', 'unfree'): (SUB_DERIVED, DETAIL_DERIVED),
}


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    ddl, _idx = real_ddl()
    conn, cases, sid = build_temp_db(ddl)

    before = BT.snapshot(conn)
    cat_rows = BT.load_rows(conn)
    updates, unchanged, dist, lex = BT.plan(conn, cat_rows)
    print('\n小库：%d 条反义分类行，需更新 %d 行' % (len(cat_rows), len(updates)))

    print('\n§1/§2 每种 kind 判对，且多词词条不被误判为无效条目')
    verdicts = {}
    for rid, word, target in cases:
        sub, det, _, _, _ = _classify_one(conn, word, target)
        want = EXPECT[(word, target)]
        verdicts[(word, target)] = (sub, det)
        check((sub, det) == want, '%-16s -> %-20s 判为 %s / %s'
              % (word, target, sub, det))

    check(verdicts[('die', 'come back to life')][0] == SUB_INVALID,
          '多词且非词条 → 无效条目')
    check(verdicts[('definite article', 'indefinite article')][0] != SUB_INVALID,
          '多词但**是**词条 → 不许判成无效条目（反向约束）')

    BT.apply_updates(conn, updates)

    print('\n§3 extra 合并：wordnet 行的 pos 不许丢')
    rows = conn.execute(
        'SELECT c.source, c.sub_category, c.detail_category, c.extra '
        'FROM relation_categories c JOIN relations r ON r.id=c.relation_id '
        "WHERE r.word='free' AND r.target='unfree' AND r.relation_type='antonym'").fetchall()
    check(len(rows) == 2, '两个来源各一行（实际 %d）' % len(rows))
    for source, sub, det, raw in rows:
        extra = json.loads(raw)
        check(EXTRA_KEY in extra, '%s 行写入了 %s' % (source, EXTRA_KEY))
        if source == 'wordnet':
            check(extra.get('pos') == 'adjective', 'wordnet 行保留了 pos')

    print('\n§4 两个来源行判定一致')
    subs = {r[1] for r in rows}
    check(subs == {SUB_DERIVED}, '两行 sub_category 相同且为「否定派生」')

    print('\n§5 行数前后一模一样')
    after = BT.snapshot(conn)
    check(before['relations_total'] == after['relations_total'],
          'relations %d → %d' % (before['relations_total'], after['relations_total']))
    check(before['categories_total'] == after['categories_total'],
          'relation_categories %d → %d'
          % (before['categories_total'], after['categories_total']))

    print('\n§6 非反义分类行一个字都没动')
    srow = conn.execute(
        'SELECT sub_category, detail_category FROM relation_categories WHERE relation_id=?',
        (sid,)).fetchone()
    check(srow == ('synonym', 'synonyms'), 'synonym 行仍是 synonym / synonyms')
    problems = BT.diff_snapshot(before, after)
    check(problems == [], 'diff_snapshot 无差异（%s）' % (problems or '通过'))

    print('\n§7 幂等：重跑需要更新 0 行')
    u2, u2_ok, _, _ = BT.plan(conn, BT.load_rows(conn))
    check(len(u2) == 0, '第二次 plan 的更新数 = %d' % len(u2))
    check(u2_ok == len(cat_rows), '第二次全部判为「已是目标值」（%d/%d）'
          % (u2_ok, len(cat_rows)))

    print('\n§8 反向约束：diff_snapshot 真的能抓到非反义行被改')
    conn.execute("UPDATE relation_categories SET detail_category='被我改了' "
                 "WHERE relation_id=?", (sid,))
    after2 = BT.snapshot(conn)
    problems2 = BT.diff_snapshot(before, after2)
    check(len(problems2) > 0, '改坏非反义行后 diff 报错（%d 条）' % len(problems2))
    conn.execute("UPDATE relation_categories SET detail_category='synonyms' "
                 "WHERE relation_id=?", (sid,))
    check(BT.diff_snapshot(before, BT.snapshot(conn)) == [], '还原后 diff 又为空')

    print('\n§9 覆盖率：每条反义关系至少一条分类行被改成非空子类')
    bad = conn.execute(
        'SELECT COUNT(*) FROM relations r WHERE r.relation_type=? AND NOT EXISTS ('
        '  SELECT 1 FROM relation_categories c WHERE c.relation_id=r.id '
        '  AND c.sub_category IS NOT NULL AND c.sub_category != ?)',
        ('antonym', '')).fetchone()[0]
    check(bad == 0, '没有漏标的反义关系（漏 %d 条）' % bad)

    print('\n%s' % ('全部通过' if not FAILS else '失败 %d 项' % len(FAILS)))
    return 1 if FAILS else 0


def _classify_one(conn, word, target):
    """独立复算一次（用回填脚本同一套 build_lexicon + classify）。"""
    from antonym_taxonomy import build_lexicon, classify
    lex = build_lexicon(conn, [(word, target)])
    v = classify(word, target, lex)
    return v['sub_category'], v['detail_category'], v['kind'], v['evidence'], lex


if __name__ == '__main__':
    raise SystemExit(main())
