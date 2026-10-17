#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""美式读音（CMUdict，V11.41）覆盖率测量 —— **文档里每个数字都由这条命令复现**

量的是「这一项到底补了多少」，不是「库有多大」。所以分成四层：

  ① 源自身：条目 / 词形 / 变体 / 注释行 / 音素种类
  ② 对主库：1,412,855 个词形的命中率（按词形 / 按行），以及反过来
  ③ 与 ECDICT（英式音标）的关系：**谁也不是谁的超集**
  ④ 常用词：按 ECDICT 的当代语料排名取前 1 万 / 2 万 / 5 万

用法：
    ./venv_rag/Scripts/python.exe tests/measure_cmudict_coverage.py

⚠ 口径说明（与守卫一致）：
- 主库词形 = `SELECT DISTINCT word FROM words`，**不是行数**（`words` 一行是
  「词 + 词性 + 词源组」条目，`bank` 有 13 行）；
- 主库「有音标」= `pronunciation` 非空且不是 `[]` / `null` 字面量（98,797 个词形）；
- ECDICT「有音标」= `phonetic` 非空（218,065 个词形）；
- CMUdict 词形**不做归一化**（源已全小写，连字符与主库一致 —— 实测「连字符→空格」
  反而少命中 206 个词形）。
"""
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CMU_DB = os.path.join(ROOT, 'data', 'cmudict.db')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
ECDICT_DB = os.path.join(ROOT, 'data', 'ecdict.db')


def ro(path):
    return sqlite3.connect('file:%s?mode=ro' % path.replace('\\', '/'), uri=True)


def pct(a, b):
    return a * 100.0 / b if b else 0.0


def main():
    for p in (CMU_DB, MAIN_DB):
        if not os.path.exists(p):
            print('缺文件：%s' % p)
            return 2

    c = ro(CMU_DB)
    meta = dict(c.execute('SELECT key, value FROM meta'))
    words = {r[0] for r in c.execute('SELECT DISTINCT word FROM pron')}
    n_rows = c.execute('SELECT COUNT(*) FROM pron').fetchone()[0]
    c.close()

    print('【① 源自身】')
    print('  条目 %s / 词形 %s / 变体行 %s / 行内注释 %s 行'
          % (format(n_rows, ','), format(len(words), ','),
             meta['variants'], meta['inline_comment_lines']))
    print('  音素 %s 种（15 元音×3 + 24 辅音）/ 音节首组合 %s 种'
          % (meta['arpabet_tokens'], meta['onsets']))
    print('  双主重音 %s 个词 / 一个重音数字都没有 %s 个词'
          % (meta['dual_primary'], meta['no_stress']))

    m = ro(MAIN_DB)
    try:
        total_forms = m.execute('SELECT COUNT(DISTINCT word) FROM words').fetchone()[0]
        total_rows = m.execute('SELECT COUNT(*) FROM words').fetchone()[0]
        forms = {r[0] for r in m.execute('SELECT DISTINCT word FROM words')}
        pron = {r[0] for r in m.execute(
            "SELECT DISTINCT word FROM words WHERE pronunciation IS NOT NULL "
            "AND TRIM(pronunciation) NOT IN ('', '[]', 'null')")}
        if not os.path.exists(ECDICT_DB):
            print('\n缺 %s：③④ 跳过' % ECDICT_DB)
            return 0
        e = ro(ECDICT_DB)
        ecd_ph = {r[0] for r in e.execute(
            "SELECT word FROM entries WHERE phonetic IS NOT NULL AND TRIM(phonetic) <> ''")}
        ranks = {lim: {r[0] for r in e.execute(
            'SELECT word FROM entries WHERE frq_rank IS NOT NULL AND frq_rank > 0 '
            'AND frq_rank <= ?', (lim,))} for lim in (10000, 20000, 50000)}
        e.close()

        print('\n【② 对主库】')
        hit_forms = len(words & forms)
        print('  主库词形 %s / 行 %s' % (format(total_forms, ','), format(total_rows, ',')))
        print('  命中词形 %s = %.2f%%（反向：CMUdict 词形里主库也有 %.2f%%）'
              % (format(hit_forms, ','), pct(hit_forms, total_forms),
                 pct(hit_forms, len(words))))
        print('  主库有音标词形 %s = %.2f%%（这一项要补的就是剩下的）'
              % (format(len(pron), ','), pct(len(pron), total_forms)))

        print('\n【③ 与 ECDICT（英式音标）的关系】')
        both = words & ecd_ph
        print('  ECDICT 有音标 %s 个词形' % format(len(ecd_ph), ','))
        print('  CMUdict ∩ ECDICT 音标 = %s（只占 ECDICT 的 %.2f%%）→ **谁也不是谁的超集**'
              % (format(len(both), ','), pct(len(both), len(ecd_ph))))
        print('  CMUdict 在主库上、但 ECDICT 没音标 = %s（相对 ECDICT 的新增）'
              % format(len((words & forms) - ecd_ph), ','))
        print('  主库没音标 且 ECDICT 也没音标 且 CMUdict 有 = %s（**真正补上的缺口**）'
              % format(len((words & forms) - pron - ecd_ph), ','))
        print('  主库已有音标 且 CMUdict 也有 = %s（可做英式/美式并排）'
              % format(len((words & forms) & pron), ','))

        print('\n【④ 常用词（ECDICT 当代语料排名）】')
        for lim in (10000, 20000, 50000):
            ws = ranks[lim]
            c_hit = len(ws & words)
            e_hit = len(ws & ecd_ph)
            print('  frq_rank<=%-6s 词数 %-6s CMUdict %-6s=%.2f%%  ECDICT %-6s=%.2f%%'
                  % (format(lim, ','), format(len(ws), ','),
                     format(c_hit, ','), pct(c_hit, len(ws)),
                     format(e_hit, ','), pct(e_hit, len(ws))))
        print('  ⚠ 到 5 万这一段 ECDICT 反而更全（它收了屈折与派生形），'
              'CMUdict 的强项是**常用词**与**美式对照**，不是长尾覆盖。')
    finally:
        m.close()
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
