"""修复前后对比：`n't` 与单字母碎片的清除效果，顺带确认 `don't` 合并成功。"""
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

NEW = os.path.join(ROOT, 'data', 'collocations.db')
OLD = os.path.join(ROOT, 'data', 'collocations.db.bak-oanc-dirty-20261018-091324')


def one(conn, sql, *a):
    return conn.execute(sql, a).fetchone()[0]


def main():
    new = sqlite3.connect('file:%s?mode=ro' % NEW.replace('\\', '/'), uri=True)
    old = sqlite3.connect('file:%s?mode=ro' % OLD.replace('\\', '/'), uri=True)

    print('%-24s %16s %16s' % ('指标', '修复前', '修复后'))
    print('-' * 60)
    pairs = [
        ('总行数', 'SELECT COUNT(*) FROM collocations'),
        ('target 数', 'SELECT COUNT(*) FROM targets'),
        ("n't 作为搭配词的行", "SELECT COUNT(*) FROM collocations WHERE colloc='n''t'"),
        ("don't 作为 target", "SELECT COUNT(*) FROM targets WHERE word='don''t'"),
        ("don't 的搭配行", "SELECT COUNT(*) FROM collocations WHERE word='don''t'"),
    ]
    for label, sql in pairs:
        print('%-24s %16s %16s'
              % (label, format(one(old, sql), ','), format(one(new, sql), ',')))

    print()
    print('单字母搭配词的行数（按字母）')
    print('-' * 60)
    print('   %-4s %14s %14s' % ('字母', '修复前', '修复后'))
    snap = 'SELECT colloc, COUNT(*) FROM collocations WHERE LENGTH(colloc)=1 GROUP BY colloc'
    o, n = dict(old.execute(snap)), dict(new.execute(snap))
    to = tn = 0
    for k in sorted(set(o) | set(n), key=lambda k: -o.get(k, 0)):
        print('   %-4s %14s %14s' % (k, format(o.get(k, 0), ','),
                                     format(n.get(k, 0), ',')))
        to += o.get(k, 0)
        tn += n.get(k, 0)
    print('   %-4s %14s %14s' % ('合计', format(to, ','), format(tn, ',')))
    print('   → 单字母行数下降 %.1f%%' % (100.0 * (to - tn) / max(to, 1)))

    print()
    print('抽样（修复后）')
    print('-' * 60)
    for w in ('act', 'email', 'take'):
        r = new.execute('SELECT side, colloc, count FROM collocations '
                        'WHERE word=? ORDER BY count DESC LIMIT 6', (w,)).fetchall()
        print('   %-8s %s' % (w, '  '.join('%s:%s(%d)' % t for t in r) or '（无）'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
