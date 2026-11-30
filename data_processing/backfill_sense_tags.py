#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 kaikki 的**义项标签**（语域 / 主题）回填成 `word_sense_tags`（RELATION_ROADMAP 第 4 项）

做的是什么
----------
库里 `words` 表**没有 tags 列** —— `build_unified_db.py:161-166` 只取了
`sense['glosses']`，`sense['tags']` / `sense['topics']` 整段被丢掉。
所以语域与主题是「源里有、库里 0」。本脚本新增一张表把它们补进去：

    word_sense_tags(word_id, def_index, kind, tag, rank)
        kind = 'register' → tag 是 14 个语域标签之一（见 web_service/register_taxonomy.py）
        kind = 'topic'    → tag 是原始 topic（'chemistry'），rank 越小越具体
        def_index         → 指向该 `words` 行 `definitions` 数组的下标

为什么按 `def_index` 而不是按词
------------------------------
标签是**义项级**的。实测：带语域标签的条目里，**19.93%（29,014 个）只有部分义项带标签**
（`bank` 的「Money; profit.」是俚语，但同一行的「银行」不是）。
按词打标会把整词说成俚语 —— 那是把猜测写成事实（铁律 2）。

`def_index` 怎么对得上
---------------------
`build_unified_db.py` 是「按 sense 顺序、把每个非空 gloss 追加进 definitions」，
所以**源里的第 k 个非空 gloss == 库里的第 k 条释义**。本脚本**逐行校验**这件事：
`非空 gloss 数 != json_array_length(definitions)` 就**立刻中止**（不是跳过、不是猜）——
因为一旦下标错位，标签会挂到错误的释义上，而且界面看起来一切正常。

「最具体的那一个主题」
--------------------
`topics` 是层级累积的（一个化学义项同时带 organic-chemistry / chemistry /
physical-sciences / sciences / natural-sciences 五层，实测平均 3.65 个/义项）。
`rank` 按**全表 topic 频次升序**编号：越具体挂的词越少 → rank 0 就是叶子。
这条判据只依赖「可测量的事实」，没有用任何层级先验。同频按字典序，保证可复现。

写入纪律
--------
- 默认**干跑**，只打印会写多少行；`--apply` 才真写。
- 写前备份（默认 `vocabulary.db.pre_sense_tags.bak`），单个事务。
- 写后证明「旧表一条没变」：`words` / `relations` / `relation_categories` 的
  行数 + Σid + 列长签名前后一致。
- 幂等：先 `DELETE FROM word_sense_tags` 再全量写入，重复跑行数不变。

用法
----
    # 干跑（默认）
    ./venv_rag/Scripts/python.exe data_processing/backfill_sense_tags.py

    # 真正写入
    ./venv_rag/Scripts/python.exe data_processing/backfill_sense_tags.py --apply
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_ROOT, 'web_service')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from register_taxonomy import (  # noqa: E402
    REGISTER_ORDER, REGISTER_TAGS, TOPIC_LABELS, registers_of_raw,
)

DEFAULT_DB = os.path.join(_ROOT, 'data', 'unified_db', 'vocabulary.db')
# 真实落点是 data/sources/kaikki.org-dictionary-English.jsonl（见
# build_etymology_db_from_kaikki.py 文件头）；旧默认多一层 wiktionary/，必失败。
DEFAULT_SRC = os.path.join(_ROOT, 'data', 'sources',
                           'kaikki.org-dictionary-English.jsonl')

SCHEMA_SQL = '''
CREATE TABLE IF NOT EXISTS word_sense_tags (
    word_id   INTEGER NOT NULL,
    def_index INTEGER NOT NULL,
    kind      TEXT    NOT NULL,
    tag       TEXT    NOT NULL,
    rank      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (word_id, def_index, kind, tag)
)
'''

BATCH = 20000


def fmt(n):
    return format(n, ',')


def pct(n, d):
    return '%s/%s = %.2f%%' % (fmt(n), fmt(d), (100.0 * n / d) if d else 0.0)


# ---------------------------------------------------------------------------
# 1. 一遍：全表 topic 频次（算 rank 用，必须全表才能定「谁更具体」）
# ---------------------------------------------------------------------------
def scan_topic_freq(src):
    freq = Counter()
    lines = 0
    with open(src, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            lines += 1
            try:
                d = json.loads(line)
            except Exception:
                continue
            senses = d.get('senses')
            if not isinstance(senses, list):
                continue
            for s in senses:
                if not isinstance(s, dict):
                    continue
                for t in s.get('topics') or []:
                    if isinstance(t, str):
                        freq[t] += 1
            if lines % 400000 == 0:
                print('    pass1 已扫 %s 行…' % fmt(lines))
                sys.stdout.flush()
    return freq, lines


# ---------------------------------------------------------------------------
# 2. 快照：证明旧表一条没变
# ---------------------------------------------------------------------------
def snapshot(conn):
    cur = conn.cursor()
    snap = {
        'words_total': cur.execute('SELECT COUNT(*) FROM words').fetchone()[0],
        'rels_total': cur.execute('SELECT COUNT(*) FROM relations').fetchone()[0],
        'cats_total': cur.execute('SELECT COUNT(*) FROM relation_categories').fetchone()[0],
    }
    snap['words_sig'] = _sig(conn, 'words',
                             "COALESCE(SUM(id),0)",
                             "COALESCE(SUM(LENGTH(COALESCE(word,'')) + LENGTH(COALESCE(definitions,'')) "
                             "+ LENGTH(COALESCE(pos_list,''))),0)")
    snap['rels_sig'] = _sig(conn, 'relations',
                            "COALESCE(SUM(id),0)",
                            "COALESCE(SUM(LENGTH(COALESCE(word,'')) + LENGTH(COALESCE(target,''))),0)")
    snap['cats_sig'] = _sig(conn, 'relation_categories',
                            "COALESCE(SUM(id),0)",
                            "COALESCE(SUM(LENGTH(COALESCE(category,'')) + LENGTH(COALESCE(sub_category,'')) "
                            "+ LENGTH(COALESCE(detail_category,'')) + LENGTH(COALESCE(extra,''))),0)")
    return snap


def _sig(conn, table, sum_a, sum_b):
    row = conn.execute('SELECT COUNT(*), %s, %s FROM %s' % (sum_a, sum_b, table)).fetchone()
    raw = '%d|%d|%d' % (row[0], row[1], row[2])
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:16], raw


def diff_snapshot(before, after):
    problems = []
    for k in ('words_total', 'rels_total', 'cats_total'):
        if before[k] != after[k]:
            problems.append('%s 变了：%s → %s' % (k, fmt(before[k]), fmt(after[k])))
    for k in ('words_sig', 'rels_sig', 'cats_sig'):
        if before[k] != after[k]:
            problems.append('%s 变了：%s → %s' % (k, before[k][1], after[k][1]))
    return problems


# ---------------------------------------------------------------------------
# 3. 逐行对齐 + 生成行
# ---------------------------------------------------------------------------
def load_line_index(conn):
    """line_num → (word_id, definitions 数组长度)。用 array 而不是 dict：
    149 万条 dict 约 100 MB，array 只要 12 MB（这个项目被 OOM 杀过两次）。"""
    from array import array
    rows = conn.execute(
        "SELECT id, line_num, json_array_length(definitions) FROM words "
        "WHERE source='kaikki'").fetchall()
    max_line = max(r[1] for r in rows) if rows else 0
    ids = array('q', bytes(8 * (max_line + 1)))   # 'q' 保证 8 字节；Windows 上 'l' 是 4 字节
    cnt = array('i', bytes(4 * (max_line + 1)))
    dup = 0
    for wid, ln, n in rows:
        if ids[ln]:
            dup += 1
        ids[ln] = wid
        cnt[ln] = n or 0
    return ids, cnt, len(rows), dup


def build_rows(src, ids, cnt, topic_freq, topic_label_keys):
    """流式扫源，产出 (word_id, def_index, kind, tag, rank) 行。**不攒全量**。"""
    stats = {
        'lines': 0, 'skipped_no_db': 0, 'mismatch': [],
        'rows_register': 0, 'rows_topic': 0,
        'defs_total': 0, 'defs_with_register': 0, 'defs_with_topic': 0,
        'topic_outside_table': Counter(), 'topic_label_unused': Counter(topic_label_keys),
        'register_tags': Counter(), 'words_tagged': set(),
        'reg_scope_all': 0, 'reg_scope_part': 0,
    }
    t_order = {t: i for i, t in enumerate(REGISTER_ORDER)}
    out = []
    with open(src, 'r', encoding='utf-8', errors='replace') as f:
        for line_no, line in enumerate(f, 1):
            stats['lines'] += 1
            try:
                d = json.loads(line)
            except Exception:
                continue
            wid = ids[line_no] if line_no < len(ids) else 0
            if not wid:
                # 导入时 word 为空被跳过 → 库里没有这一行，跳过是**有理由的**，要报数
                stats['skipped_no_db'] += 1
                continue

            senses = d.get('senses')
            if not isinstance(senses, list):
                senses = []

            defs = []          # [(register_raw_list, topic_list)]
            for s in senses:
                if not isinstance(s, dict):
                    continue
                tags = s.get('tags') or []
                topics = s.get('topics') or []
                regs = registers_of_raw(tags if isinstance(tags, list) else [])
                # 必须**先去重再排名**：同一个 topic 在源里重复出现时，
                # INSERT OR IGNORE 会吞掉一行，rank 就出现空洞（0,2 没有 1）。
                tops = sorted({t for t in (topics if isinstance(topics, list) else [])
                               if isinstance(t, str)})
                glosses = [g for g in (s.get('glosses') or [])
                           if isinstance(g, str) and g]
                for _g in glosses:
                    defs.append((regs, tops))

            if len(defs) != cnt[line_no]:
                stats['mismatch'].append((line_no, d.get('word'), len(defs), cnt[line_no]))
                if len(stats['mismatch']) >= 10:
                    break
                continue

            if any(r or t for r, t in defs):
                stats['words_tagged'].add(wid)
                reg_defs = sum(1 for r, _t in defs if r)
                if reg_defs == len(defs):
                    stats['reg_scope_all'] += 1
                elif reg_defs:
                    stats['reg_scope_part'] += 1

            for di, (regs, tops) in enumerate(defs):
                stats['defs_total'] += 1
                if regs:
                    stats['defs_with_register'] += 1
                    for raw in regs:
                        stats['register_tags'][raw] += 1
                        stats['rows_register'] += 1
                        out.append((wid, di, 'register', raw, t_order.get(raw, 999)))
                if tops:
                    stats['defs_with_topic'] += 1
                    ranked = sorted(tops, key=lambda t: (topic_freq.get(t, 1 << 30), t))
                    for rk, t in enumerate(ranked):
                        if t in stats['topic_label_unused']:
                            del stats['topic_label_unused'][t]
                        if t not in topic_label_keys:
                            stats['topic_outside_table'][t] += 1
                        stats['rows_topic'] += 1
                        out.append((wid, di, 'topic', t, rk))
                if len(out) >= BATCH:
                    yield out, stats
                    out = []
            if line_no % 400000 == 0:
                print('    pass2 已扫 %s 行…' % fmt(line_no))
                sys.stdout.flush()
    if out or stats is not None:
        yield out, stats


# ---------------------------------------------------------------------------
# 4. 写入
# ---------------------------------------------------------------------------
def apply_rows(conn, gen):
    conn.isolation_level = None
    cur = conn.cursor()
    cur.execute('BEGIN')
    t0 = time.time()
    inserted = 0
    stats = None
    try:
        cur.execute(SCHEMA_SQL)
        cur.execute('DELETE FROM word_sense_tags')
        for chunk, stats in gen:
            cur.executemany(
                'INSERT OR IGNORE INTO word_sense_tags '
                '(word_id, def_index, kind, tag, rank) VALUES (?,?,?,?,?)', chunk)
            inserted += len(chunk)
            if inserted % 200000 < BATCH:
                print('    已写 %s 行…（%.0fs）' % (fmt(inserted), time.time() - t0))
                sys.stdout.flush()
        if stats is None:
            # 生成器在产出任何 stats 之前就结束 = 无法证明对齐成功。
            # 不能把「没拿到结论」当成「没问题」提交空表。
            cur.execute('ROLLBACK')
            raise SystemExit(3)
        if stats.get('mismatch'):
            # 下标错位 = 标签会挂到错误的释义上。必须**回滚**，不能提交半成品。
            cur.execute('ROLLBACK')
            raise SystemExit(2)
        cur.execute('COMMIT')
    except Exception:
        cur.execute('ROLLBACK')
        raise
    return inserted, stats, time.time() - t0


# ---------------------------------------------------------------------------
# 5. 写后不变量
# ---------------------------------------------------------------------------
def check_invariants(conn, topic_label_keys):
    cur = conn.cursor()
    problems = []
    checks = {}

    checks['total'] = cur.execute('SELECT COUNT(*) FROM word_sense_tags').fetchone()[0]
    checks['register'] = cur.execute(
        "SELECT COUNT(*) FROM word_sense_tags WHERE kind='register'").fetchone()[0]
    checks['topic'] = cur.execute(
        "SELECT COUNT(*) FROM word_sense_tags WHERE kind='topic'").fetchone()[0]
    checks['words'] = cur.execute(
        'SELECT COUNT(DISTINCT word_id) FROM word_sense_tags').fetchone()[0]

    # ① kind 只有两种
    bad = cur.execute("SELECT COUNT(*) FROM word_sense_tags "
                      "WHERE kind NOT IN ('register','topic')").fetchone()[0]
    if bad:
        problems.append('kind 有 %d 行非法' % bad)

    # ② 语域标签必须是收敛表里的（表外的不许进库）
    seen = {r[0] for r in cur.execute(
        "SELECT DISTINCT tag FROM word_sense_tags WHERE kind='register'")}
    extra = seen - set(REGISTER_TAGS)
    if extra:
        problems.append('库里有表外语域标签：%s' % sorted(extra))

    # ③ def_index 不能越界（下标错位会让标签挂到别的释义上）
    bad = cur.execute(
        'SELECT COUNT(*) FROM word_sense_tags t JOIN words w ON w.id = t.word_id '
        'WHERE t.def_index >= json_array_length(w.definitions)').fetchone()[0]
    if bad:
        problems.append('%d 行的 def_index 越界（下标错位）' % bad)

    # ④ 只有 kaikki 行能有标签
    bad = cur.execute(
        "SELECT COUNT(*) FROM word_sense_tags t JOIN words w ON w.id = t.word_id "
        "WHERE w.source != 'kaikki'").fetchone()[0]
    if bad:
        problems.append('%d 行挂在了非 kaikki 源上' % bad)

    # ⑤ topics 的 rank 0 必须唯一（每条释义只有一个「最具体」）
    bad = cur.execute(
        "SELECT COUNT(*) FROM (SELECT word_id, def_index FROM word_sense_tags "
        "WHERE kind='topic' AND rank=0 GROUP BY 1,2 HAVING COUNT(*) > 1)").fetchone()[0]
    if bad:
        problems.append('%d 条释义有多个 rank=0 的 topic' % bad)

    # ⑥ rank 必须从 0 连续（不能跳号）
    bad = cur.execute(
        "SELECT COUNT(*) FROM (SELECT word_id, def_index, COUNT(*) c, MAX(rank) m "
        "FROM word_sense_tags WHERE kind='topic' GROUP BY 1,2 HAVING m != c-1)").fetchone()[0]
    if bad:
        problems.append('%d 条释义的 topic rank 不连续' % bad)

    # ⑦ 收敛表里登记的主题至少命中过一次（否则是抄错了名字）
    hit = {r[0] for r in cur.execute(
        "SELECT DISTINCT tag FROM word_sense_tags WHERE kind='topic'")}
    unused = set(topic_label_keys) - hit
    checks['topic_label_unused'] = sorted(unused)
    if unused:
        problems.append('收敛表里有 %d 个主题在数据里从未出现：%s'
                        % (len(unused), sorted(unused)[:8]))

    return checks, problems


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description='回填义项级语域 / 主题标签')
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--src', default=DEFAULT_SRC)
    ap.add_argument('--apply', action='store_true', help='真正写入（默认干跑）')
    ap.add_argument('--no-backup', action='store_true', help='写入前不备份（不建议）')
    args = ap.parse_args()

    if not os.path.exists(args.db):
        raise SystemExit('主库不存在：%s' % args.db)
    if not os.path.exists(args.src):
        raise SystemExit('kaikki 源不存在：%s' % args.src)

    print('=' * 74)
    print('回填 word_sense_tags（义项级语域 / 主题）  %s' % ('**写入模式**' if args.apply else '干跑'))
    print('=' * 74)

    conn = sqlite3.connect(('file:%s?mode=ro' % args.db.replace('\\', '/'))
                           if not args.apply else args.db, uri=not args.apply)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA cache_size=-200000')

    print('\n[1/4] 全表 topic 频次（决定 rank：越罕见越具体）…')
    t0 = time.time()
    topic_freq, total_lines = scan_topic_freq(args.src)
    print('      源 %s 行；topic 词表 %d 种；耗时 %.0fs'
          % (fmt(total_lines), len(topic_freq), time.time() - t0))

    ids, cnt, rows_kaikki, dup = load_line_index(conn)
    print('      库内 kaikki 行 %s 条（line_num 重复 %d）' % (fmt(rows_kaikki), dup))
    if dup:
        raise SystemExit('line_num 有重复 → 无法用它做 1:1 锚点，中止')

    print('\n[2/4] 逐行对齐并生成行（非空 gloss 数必须等于 definitions 条数）…')
    t0 = time.time()
    gen = build_rows(args.src, ids, cnt, topic_freq, list(TOPIC_LABELS))
    # 干跑也要把生成器跑完，才知道准确行数
    holder = {}

    def counting_gen():
        for chunk, stats in gen:
            holder['stats'] = stats
            for row in chunk:
                yield row

    if not args.apply:
        n = 0
        for _row in counting_gen():
            n += 1
        stats = holder.get('stats', {})
        print('      生成 %s 行；耗时 %.0fs' % (fmt(n), time.time() - t0))
    if args.apply:
        before = snapshot(conn)

    if args.apply:
        if args.no_backup:
            print('\n[3/4] 跳过备份（--no-backup）')
        else:
            bak = args.db + '.pre_sense_tags.bak'
            t1 = time.time()
            shutil.copy2(args.db, bak)
            print('\n[3/4] 已备份 → %s（%.1fs, %s B）'
                  % (bak, time.time() - t1, fmt(os.path.getsize(bak))))
        t1 = time.time()
        # ⚠️ 必须传**原生成器** `gen`（它 yield (chunk, stats)）。
        # 干跑用的 counting_gen() 是逐行包装器，只 yield 单个行 —— 2026-10-17 传错过一次，
        # 事务回滚后库没变，但白跑了两遍全表扫描。
        inserted, stats, spent = apply_rows(conn, gen)
        print('      写入 %s 行（%.0fs）' % (fmt(inserted), spent))
    else:
        stats = holder.get('stats', {})
        inserted = 0

    # ---------- 报告 ----------
    print('\n' + '=' * 74)
    print('结果')
    print('=' * 74)
    if stats:
        if stats.get('mismatch'):
            print('  ⚠️ 对齐失败 %d 行（下标会错位）—— 中止，不写库' % len(stats['mismatch']))
            for ln, w, a, b in stats['mismatch']:
                print('     line %s %s：源内非空 gloss %d / 库内 %d' % (ln, w, a, b))
            raise SystemExit(2)
        print('  源内有库行的行数        : %s' % fmt(stats['lines'] - stats['skipped_no_db']))
        print('  库里没有对应行（空词）  : %s' % fmt(stats['skipped_no_db']))
        print('  释义条数                : %s' % fmt(stats['defs_total']))
        print('  带语域标签的释义        : %s' % pct(stats['defs_with_register'], stats['defs_total']))
        print('  带主题标签的释义        : %s' % pct(stats['defs_with_topic'], stats['defs_total']))
        print('  被标到的 words 行数     : %s' % fmt(len(stats['words_tagged'])))
        print('  语域行 / 主题行         : %s / %s' % (fmt(stats['rows_register'] or 0),
                                                      fmt(stats['rows_topic'] or 0)))
        print('  带语域的条目：全部义项带 / 仅部分带 : %s / %s'
              % (fmt(stats['reg_scope_all']), fmt(stats['reg_scope_part'])))
        print('\n  语域标签分布（按行）：')
        for t, c in stats['register_tags'].most_common():
            print('    %-14s %s' % (t, fmt(c)))
        if stats['topic_outside_table']:
            print('\n  不在收敛表里的 topic（存库但不展示）%d 种，Top 10：'
                  % len(stats['topic_outside_table']))
            for t, c in stats['topic_outside_table'].most_common(10):
                print('    %-30s %s' % (t, fmt(c)))

    if args.apply:
        print('\n[4/4] 不变量检查…')
        checks, problems = check_invariants(conn, list(TOPIC_LABELS))
        print('      表内行数 %s（register %s / topic %s），覆盖 %s 个 words 行'
              % (fmt(checks['total']), fmt(checks['register']),
                 fmt(checks['topic']), fmt(checks['words'])))
        after = snapshot(conn)
        problems += diff_snapshot(before, after) if before else []
        if problems:
            print('\n  ✗ 检查失败：')
            for p in problems:
                print('    - %s' % p)
            raise SystemExit(1)
        print('      ✓ 旧表签名前后一致（words / relations / relation_categories 一条没动）')
        print('      ✓ 下标不越界、kind / tag 合法、rank 唯一且连续')
        print('\n完成：%s 行，%.0fs' % (fmt(inserted), time.time() - t0))
    else:
        print('\n干跑结束，未写库。加 --apply 才写入。')


if __name__ == '__main__':
    main()
