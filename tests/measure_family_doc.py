#!/usr/bin/env python3
"""给 WordFamily.docx 取真实数字（临时脚本，可删）。

为什么不用 memory 里抄的数字：抄来的数字会过期，文档里的每个数都要能当场复算。
"""
import sqlite3
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'web_service'))

DB = os.path.join(os.path.dirname(__file__), '..', 'data', 'word_family.db')


def q(sql, args=()):
    conn = sqlite3.connect(DB)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def main():
    print('db_bytes', os.path.getsize(DB))
    print('tables', [r[0] for r in q(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
    print('stems', q('SELECT COUNT(DISTINCT stem) FROM family_stems')[0][0])
    print('pairs', q('SELECT COUNT(*) FROM family_stems')[0][0])
    print('words', q('SELECT COUNT(DISTINCT word) FROM family_stems')[0][0])
    print('freq_rows', q('SELECT COUNT(*) FROM word_freq')[0][0])
    print('freq_sum', q('SELECT SUM(freq) FROM word_freq')[0][0])
    print('top_freq', q('SELECT word, freq FROM word_freq ORDER BY freq DESC LIMIT 8'))
    print('biggest_stems', q(
        'SELECT stem, COUNT(*) n FROM family_stems GROUP BY stem ORDER BY n DESC LIMIT 5'))

    # 词缀族（family_kind=affix）样本：词根全被判掉时的样子
    import word_family as wf
    main_db = os.path.join(os.path.dirname(__file__), '..', 'data',
                           'unified_db', 'vocabulary.db')
    wf.set_main_db(main_db)
    wf.set_family_db(DB)
    wf._FAMILY_DB = DB
    for w in ('portable', 'happiness', 'movement'):
        fam = wf.get_family(w, limit=10)
        print('---', w, '---')
        print('roots', fam.get('roots'), 'kind', fam.get('family_kind'),
              'ranking', (fam.get('signals') or {}).get('ranking'))
        for m in fam.get('members', [])[:10]:
            print('   ', m['word'], m['score'], m.get('shared'), m.get('zipf'), m.get('freq'))

    print('=== affix / none 样本 ===')
    for w in ('awareness', 'government', 'readability', 'zzzzq'):
        fam = wf.get_family(w, limit=6)
        print(w, '| kind=', fam.get('family_kind'),
              '| roots=', fam.get('roots'),
              '| ignored=', [(r['stem'], r.get('size'), r.get('reason'))
                             for r in fam.get('roots_ignored', [])][:4])
        for m in fam.get('members', [])[:6]:
            print('   ', m['word'], m.get('zipf'), m.get('freq'))


if __name__ == '__main__':
    main()
