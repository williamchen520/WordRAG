#!/usr/bin/env python3
"""
删掉 collocations.db 里残留的单字母行（`P & G` 的 P/G、`a k a` 的 a/k、《T cells》的 T）。

为什么能删：
    单字母碎片与真词 `a` / `I` **形态上无法区分**（都是「一个字母 + 前后空白」），
    所以缩写残渣的清洗判据（字符邻接）到这里就失效了，只能按名单删。
    但**实测 Brown 里 a/i 一个都没有**（`tests/measure_single_letter_rows.py`）：
    Brown 里 a 的标签是 `at`、OANC 里是 `DT`，两者都不在内容词的词性表里，
    压根进不了 target / colloc 名单。OANC 会把句首 `I` 标成 `np`，所以
    OANC 建库时可能混进 a/I；它们仍是冠词/代词，不是搭配层要的内容词，
    按单字母策略一并删，不保留「只是缩写残渣」这一前提。

代价既然是 0，就不再保留「上界 12,000」的写法：守卫改成必须为 0，
改坏了会当场红（见 tests/check_collocations.py §4）。

用法（默认干跑，只报数不写）：
    python data_processing/clean_collocations_single_letter.py
    python data_processing/clean_collocations_single_letter.py --apply

写库协议（与项目其它写库脚本一致）：
    备份 → 单事务 → **证明保留下来的行一条没变**（逐行 md5）→ 重算待更新 0。
"""
import argparse
import hashlib
import os
import shutil
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, 'data', 'collocations.db')

# 会被删掉的行：target 或 colloc 任意一侧是单字母
WHERE_BAD = 'LENGTH(word) = 1 OR LENGTH(colloc) = 1'


def _scan_hash(conn, drop_bad):
    """按主键序逐行哈希 —— WITHOUT ROWID 的物理顺序就是主键序，不用 ORDER BY。

    `drop_bad=True` 时跳过待删行，于是「删之前的保留集」与「删之后的全表」
    可以直接比 md5：相等即证明只有该删的行没了，其余一条没动。
    """
    h = hashlib.md5()
    n = 0
    for w, s, c, cnt, pmi, pos, cf in conn.execute(
            'SELECT word, side, colloc, count, pmi, pos, colloc_freq '
            'FROM collocations'):
        if drop_bad and (len(w) == 1 or len(c) == 1):
            continue
        h.update(('%s|%s|%s|%d|%r|%s|%d\n' % (w, s, c, cnt, pmi, pos, cf)).encode())
        n += 1
    return h.hexdigest(), n


def _count(conn, sql):
    return conn.execute(sql).fetchone()[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description='删除 collocations.db 里的单字母行')
    ap.add_argument('--apply', action='store_true', help='真写库（默认干跑）')
    ap.add_argument('--db', default=DEFAULT_DB)
    a = ap.parse_args(argv or sys.argv[1:])

    db = a.db
    if not os.path.exists(db):
        print('库不存在：%s' % db)
        return 1
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row

    n_all = _count(conn, 'SELECT COUNT(*) FROM collocations')
    n_bad = _count(conn, 'SELECT COUNT(*) FROM collocations WHERE ' + WHERE_BAD)
    n_bad_t = _count(conn, 'SELECT COUNT(*) FROM targets WHERE LENGTH(word) = 1')
    n_t = _count(conn, 'SELECT COUNT(*) FROM targets')
    print('库：%s（%.1f MB）' % (os.path.basename(db), os.path.getsize(db) / 1048576.0))
    print('总行数 %s / 待删单字母行 %s（target 侧 %s，colloc 侧 %s）'
          % (format(n_all, ','), format(n_bad, ','),
             format(_count(conn, 'SELECT COUNT(*) FROM collocations '
                                 'WHERE LENGTH(word) = 1'), ','),
             format(_count(conn, 'SELECT COUNT(*) FROM collocations '
                                 'WHERE LENGTH(colloc) = 1'), ',')))
    print('targets %s 个 / 待删单字母 target %s 个'
          % (format(n_t, ','), format(n_bad_t, ',')))

    # 删之前先看被删的行里有没有 a/i。OANC 会把句首 `I` 标成 `np`，
    # 所以它们可能真的混进来；但搭配层只收内容词，a/I 是冠词/代词，
    # 按单字母策略一并删是预期行为（不是「删真词」）。
    ai = _count(conn, "SELECT COUNT(*) FROM collocations WHERE word IN ('a','i') "
                      "OR colloc IN ('a','i')")
    print('其中 a/I 单字母行：%s（按单字母策略一并删；搭配层不收冠词/代词）'
          % format(ai, ','))

    print()
    print('== 待删样本（共现次数最高的 10 行）==')
    for r in conn.execute('SELECT word, side, colloc, count, pos FROM collocations '
                          'WHERE %s ORDER BY count DESC LIMIT 10' % WHERE_BAD):
        print('   %-12s %s %-12s %6d  %s' % (r['word'], r['side'], r['colloc'],
                                             r['count'], r['pos']))
    print('== 待删的 %d 个 target ==' % n_bad_t)
    print('   %s' % ', '.join(r['word'] for r in conn.execute(
        'SELECT word FROM targets WHERE LENGTH(word) = 1 ORDER BY word')))

    if not a.apply:
        h, n_keep = _scan_hash(conn, drop_bad=True)
        print()
        print('[干跑] 保留集的逐行 md5 = %s（%s 行）' % (h, format(n_keep, ',')))
        print('[干跑] 加 --apply 才真删')
        conn.close()
        return 0

    # ---------------------------------------------------------------- 写
    stamp = time.strftime('%Y%m%d-%H%M%S')
    bak = '%s.bak-single-letter-%s' % (db, stamp)
    print()
    print('备份 → %s' % os.path.basename(bak))
    conn.close()
    try:
        shutil.copy2(db, bak)
    except Exception as e:
        print('备份失败，不写库：%s' % e)
        return 1

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    h_before, n_before = _scan_hash(conn, drop_bad=True)
    conn.commit()
    conn.execute('BEGIN')
    conn.execute('DELETE FROM collocations WHERE ' + WHERE_BAD)
    conn.execute('DELETE FROM targets WHERE LENGTH(word) = 1')
    # meta 记录的是「建库时的规模」，删行之后必须跟着改 —— 守卫会拿它对账
    n_now = _count(conn, 'SELECT COUNT(*) FROM collocations')
    t_now = _count(conn, 'SELECT COUNT(*) FROM targets')
    conn.executemany('INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)', [
        ('rows', str(n_now)),
        ('targets', str(t_now)),
        ('cleaned_single_letter_rows', str(n_bad)),
        ('cleaned_single_letter_targets', str(n_bad_t)),
    ])
    conn.commit()

    # ---------------------------------------------------------------- 验
    h_after, n_after = _scan_hash(conn, drop_bad=False)
    left = _count(conn, 'SELECT COUNT(*) FROM collocations WHERE ' + WHERE_BAD)
    left_t = _count(conn, 'SELECT COUNT(*) FROM targets WHERE LENGTH(word) = 1')
    meta_rows = conn.execute("SELECT value FROM meta WHERE key = 'rows'").fetchone()[0]
    meta_t = conn.execute("SELECT value FROM meta WHERE key = 'targets'").fetchone()[0]
    bad_ai = _count(conn, "SELECT COUNT(*) FROM collocations WHERE word IN ('a','i') "
                          "OR colloc IN ('a','i')")

    print('删完：%s 行（原 %s，删 %s）' % (format(n_now, ','), format(n_all, ','),
                                          format(n_bad, ',')))
    fails = []
    if h_before != h_after:
        fails.append('保留行被改了（md5 %s → %s）' % (h_before[:8], h_after[:8]))
    if n_after != n_before:
        fails.append('保留行数不对：%d ≠ %d' % (n_after, n_before))
    if n_after != n_all - n_bad:
        fails.append('行数对不上：%d ≠ %d - %d' % (n_after, n_all, n_bad))
    if left:
        fails.append('还剩 %d 行单字母' % left)
    if left_t:
        fails.append('还剩 %d 个单字母 target' % left_t)
    if int(meta_rows) != n_now or int(meta_t) != t_now:
        fails.append('meta 与实表对不上：%s/%s vs %d/%d'
                     % (meta_rows, meta_t, n_now, t_now))
    if bad_ai:
        fails.append('删出真词了：a/I 有 %d 行' % bad_ai)

    print()
    for line in ('保留行逐行 md5 一致：%s（%s 行）' % (h_before == h_after,
                                                      format(n_after, ',')),
                 '单字母行剩余：%d' % left,
                 '单字母 target 剩余：%d' % left_t,
                 'meta.rows / meta.targets：%s / %s' % (meta_rows, meta_t),
                 '真词 a/I 行数：%d' % bad_ai):
        print('  ' + line)
    if fails:
        print()
        print('!! 校验失败，回滚到备份：')
        for f in fails:
            print('   - %s' % f)
        conn.close()
        shutil.copy2(bak, db)
        print('   已还原 %s' % os.path.basename(bak))
        return 1
    print()
    print('OK  %s 行 / %s 个 target 已删除，备份在 %s'
          % (format(n_bad, ','), format(n_bad_t, ','), os.path.basename(bak)))
    conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
