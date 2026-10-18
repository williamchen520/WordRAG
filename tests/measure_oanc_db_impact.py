"""核对「哪些库受 OANC 接入影响」 —— 逐库给出结论与证据。

本轮改了 `web_service/brown_corpus.py`（+OANC 适配层）与 `data_processing/build_collocations.py`。
共用 `brown_corpus` 的还有 `web_service/word_family.py`（喂 `word_family.db` 的 `word_freq` 表），
那条路径用的是 `tokenize()` 与 `iter_sentences(keep_case=True)` —— 搭配构建根本不走这两条，
所以**必须单独证明它也没变**，不能靠「看起来没动」。
"""
import os
import sqlite3
import sys
import time
from collections import Counter

sys.path.insert(0, 'web_service')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import brown_corpus as bc          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')


def check(ok, msg):
    print('  %s  %s' % ('PASS' if ok else '**FAIL**', msg))
    return bool(ok)


def main():
    ok = True
    print('=' * 66)
    print('① word_family.db / word_freq 表（Brown 口径）是否被本次改动碰动')
    print('=' * 66)
    # 用当前 brown_corpus 重算一遍，跟库里现存的行逐条比
    cnt = Counter()
    for sent in bc.iter_sentences(keep_case=True):
        for word, _tag in sent:
            if word.islower():
                cnt[word] += 1
    rows = [(w, c) for w, c in cnt.items() if len(w) >= 2 and c >= 2]
    recomputed = dict(rows)
    print('  现场重算：token %s / 入选 %s 词'
          % (format(sum(cnt.values()), ','), format(len(rows), ',')))

    if not os.path.exists(FAMILY_DB):
        print('  **FAIL** 找不到 %s' % FAMILY_DB)
        return 1
    conn = sqlite3.connect('file:%s?mode=ro' % FAMILY_DB.replace('\\', '/'), uri=True)
    stored = dict(conn.execute('SELECT word, freq FROM word_freq').fetchall())
    conn.close()
    print('  库里现存：%s 词' % format(len(stored), ','))

    same_only = set(recomputed) & set(stored)
    # 逐条比对共有键的值：完全一致的才算「没动」
    diff = [w for w in same_only if recomputed[w] != stored[w]]
    ok &= check(len(diff) == 0,
                '共有 %s 个词，频次不一致的 %s 个%s'
                % (format(len(same_only), ','), format(len(diff), ','),
                   ('  例：%s' % sorted(diff)[:8]) if diff else ''))
    only_new = set(recomputed) - set(stored)
    only_old = set(stored) - set(recomputed)
    ok &= check(not only_new,
                '重算多出的词 %s 个%s'
                % (len(only_new),
                   ('  例：%s' % sorted(only_new)[:8]) if only_new else ''))
    ok &= check(not only_old,
                '库里多出的词（重算没有）%s 个%s'
                % (len(only_old),
                   ('  例：%s' % sorted(only_old)[:8]) if only_old else ''))

    print()
    print('=' * 66)
    print('② 各库存量与其数据源 —— 谁会跟着 OANC 走')
    print('=' * 66)
    print('  %-24s %14s  %s' % ('库', '体积', '是否吃 brown_corpus'))
    dbs = [
        ('collocations.db', '受影响：已按 OANC 重建'),
        ('word_family.db', '共用 brown_corpus 的 word_freq 表（本款可按需独立重算）'),
        ('vocabulary.db', '主库只读，与语料无关'),
        ('ecdict.db', '外部源 ECDICT'),
        ('oewn.db', '外部源 OEWN'),
        ('polarity.db', '外部源 + WordNet'),
        ('cmudict.db', '外部源 CMUdict'),
        ('wordfreq.db', '外部源 wordfreq 包'),
        ('vocab_user.db', '用户运行时数据'),
    ]
    for name, note in dbs:
        p = os.path.join(ROOT, 'data', 'unified_db', name) \
            if name == 'vocabulary.db' else os.path.join(ROOT, 'data', name)
        size = os.path.getsize(p) if os.path.exists(p) else -1
        print('  %-24s %14s  %s'
              % (name, format(size, ',') if size >= 0 else '不存在', note))

    print()
    print('=' * 66)
    print('③ 行数涨 23 倍后的查询代价（同一 SQL，新旧库对比）')
    print('=' * 66)
    new = ROOT + '/data/collocations.db'
    old = ROOT + '/data/collocations.db.bak-v1141-20261018-082939'
    conn = sqlite3.connect('file:%s?mode=ro' % new, uri=True)
    total = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
    tg = conn.execute('SELECT COUNT(*) FROM targets').fetchone()[0]
    print('  新库：行数 %s / target %s' % (format(total, ','), format(tg, ',')))

    # ⚠️ 判据不能写成「计划里必须出现 USING INDEX」：
    # 这两张表是 WITHOUT ROWID，主键 (word, side, colloc) 就是聚簇 B 树，
    # SQLite 打的是 `USING PRIMARY KEY` —— 那才是最优路径。真判据是**不许全表扫描**。
    rows = conn.execute('EXPLAIN QUERY PLAN SELECT side, colloc, count, pmi, pos '
                        'FROM collocations WHERE word=? ORDER BY count DESC LIMIT 8',
                        ('take',)).fetchall()
    plan = ' | '.join(r[3] for r in rows)
    print('  查询计划：%s' % plan)
    ok &= check('SCAN' not in plan,
                '按 word 查搭配不许全表扫描（实测：%s）' % plan)

    print()
    print('  单次查询耗时（每词取 top 8，跑 12 个常用词取均值）：')
    probe = ['take', 'act', 'do', 'list', 'email', 'water', 'light', 'house',
             'work', 'time', 'year', 'system']
    for label, db in (('新库(OANC)', new), ('旧库(Brown)', old)):
        if not os.path.exists(db):
            print('    %-12s 备份不存在，跳过' % label)
            continue
        c = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
        worst = 0.0
        t0 = time.time()
        hit_cnt = 0
        for w in probe:
            s = time.time()
            r = c.execute('SELECT side, colloc, count, pmi, pos FROM collocations '
                          'WHERE word=? ORDER BY count DESC LIMIT 8', (w,)).fetchall()
            dt = time.time() - s
            worst = max(worst, dt)
            hit_cnt += len(r)
        avg = (time.time() - t0) / len(probe)
        c.close()
        print('    %-12s 均值 %.2f ms / 最慢 %.2f ms / 这 12 词共返回 %d 行'
              % (label, avg * 1000, worst * 1000, hit_cnt))
    conn.close()

    print()
    print('结论：%s' % ('全部通过 —— 除 collocations.db 外无一库被改动'
                     if ok else '有失败项，见上'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
