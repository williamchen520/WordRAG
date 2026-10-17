#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""wordfreq → `data/wordfreq.db`（V11.39）

对应 `docs/EXTERNAL_DATA_SOURCES.md` §5 建议接入顺序的**第 3 步**，
也就是 `docs/RELATION_ROADMAP.md` T10 的**第 8 项「词频/难度扩容」**。

**要解决的具体问题**（V11.39 开工时量出来的，不是估计）：
  词族排序（V11.18）的第一信号是 `word_family.db` 的 `word_freq` —— 21,569 个词形、
  语料是 **1961 年**的 Brown（100 万 token）。抽 400 个词族的 5,719 个成员，
  **5,486 个（95.93%）在 Brown 里频次为 0**：排序的第一信号对 96% 的成员根本不存在，
  它们实际上是在按「义项数」排 —— 而义项数跟常用度基本无关。
  wordfreq 的英语词表 321,180 个 token，主库 1,412,855 个词形里能查到 192,642（13.63%），
  按义项数排序的前 2 万词能覆盖 88.67%（Brown 只有 36.22%）。

**为什么建独立小库**（ARCHITECTURE §5 规则 11 的四问）：
  ① 键是词形文本，不是 `word_id`；② 查询「取一个词的当代频率」不需要 JOIN 主库；
  ③ 可整库重建 / 换版本 / 删除；④ 坏了只让排序退化，主库照常工作。
  **也不写进 `word_family.db` 的 `word_freq` 表** —— 一个概念不许两套存储（规则 1）。

**三个不许含糊的地方（都写进守卫 `tests/check_wordfreq.py`）**：

  1. **`zipf_frequency()` 会先分词再查，所以它给出的值可能不属于这个词。**
     实测 `zipf_frequency('e-mail') = 4.61`、`zipf_frequency('well-known') = 5.3`，
     可这两个词**都不在词表里** —— 那是 `mail` / `well` + `known` 拼出来的。同理
     `it's` 会被拆成 `it` + `s`。所以本脚本的口径是：**词表 `iter_wordlist` 是唯一白名单，
     只给「本身就是词表项」的词取 zipf**；先按 `^[a-z]+$` 过滤，再取值。顺序反了就会
     给不存在的条目编一个值。
  2. **`zipf == 0` 不是「很罕见」，是「查不到」。** 词表里最低的 zipf 是 **1.01**，
     一条 0 都没有。所以库里只存 `zipf > 0` 的行，查不到就是 `not-found`，
     绝不给 0 —— 用 0 冒充「罕见」和用 0 冒充「中性」是同一类错误（V11.38 的教训）。
  3. **Zipf 不是频次，也不是排名。** 它是 `log10(每十亿词出现次数)` 量级的对数值（0–8）。
     `word_freq.freq` 是 1961 年 Brown 的**次数**（整数）。两者**不许相加、不许互相赋值**。
     本库只提供 `zipf` 与 `band`（分档），排序时由调用方决定怎么用。

**分档（band）为什么存在**：Zipf 5.03 对用户没意义。档位阈值写进 `meta.band_edges`，
中文标签写进 `meta.band_labels` —— **前端不许再抄一份**（规则 17/19），接口下发。

用法：
    python data_processing/build_wordfreq.py --wordfreq-path /tmp/wf            # 干跑，只报数
    python data_processing/build_wordfreq.py --wordfreq-path /tmp/wf --apply    # 写 data/wordfreq.db

wordfreq 不是项目依赖（只在**建库时**需要）：`pip install --target /tmp/wf wordfreq==3.1.1`。
数据许可 CC BY-SA 4.0（各语料来源各自许可，需保留署名），代码 Apache-2.0。
"""
import argparse
import datetime
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

DEFAULT_OUT = os.path.join(ROOT, 'data', 'wordfreq.db')
WORD_RE = re.compile(r'[a-z]+')

# 分档阈值：**只在这里出现一次**，写进 meta 由接口下发。
# 与实测的「名次 → zipf」对照（#1=7.73 / #1,000=5.01 / #5,000=4.21 / #20,000=3.27 /
# #50,000=2.51 / #100,000=1.90）对齐，让档位能被一句话解释。
BANDS = [
    (5.0, 'very-common', '极常见'),
    (4.0, 'common', '常见'),
    (3.0, 'normal', '一般'),
    (2.0, 'rare', '少见'),
    (0.0, 'very-rare', '罕见'),
]

SOURCE_NAME = 'wordfreq (English)'
SOURCE_LICENSE = 'CC BY-SA 4.0（数据）'
CODE_LICENSE = 'Apache-2.0（代码）'


def band_of(zipf):
    """zipf → 档位代码。阈值的唯一出处是上面的 BANDS。"""
    for edge, code, _label in BANDS:
        if zipf >= edge:
            return code
    return BANDS[-1][1]


def load_wordfreq(pkg_path=None):
    """把临时安装目录塞进 sys.path 再导入 —— wordfreq 不是项目依赖。"""
    if pkg_path:
        sys.path.insert(0, os.path.abspath(pkg_path))
    try:
        import wordfreq
    except ImportError:
        raise SystemExit(
            '导入 wordfreq 失败。它只在**建库时**需要：\n'
            '  pip install --target /tmp/wf wordfreq==3.1.1\n'
            '  python data_processing/build_wordfreq.py --wordfreq-path /tmp/wf --apply')
    return wordfreq


def collect(wordfreq):
    """→ (rows[(word, zipf, band)], stat)。唯一白名单是 iter_wordlist 本身。"""
    stat = {
        'list_total': 0, 'kept': 0,
        'dropped_has_digit': 0, 'dropped_has_apostrophe': 0, 'dropped_has_dot': 0,
        'dropped_non_ascii': 0, 'dropped_ascii_other': 0, 'dropped_union': 0,
        'zipf_zero': 0,
    }
    words = list(wordfreq.iter_wordlist('en'))
    stat['list_total'] = len(words)

    rows = []
    for w in words:
        if not WORD_RE.fullmatch(w):
            # 分类**互不排斥**（`it's` 既是撇号也可能含非 ASCII），所以这里只累计、
            # 不 continue —— 相加会大于总丢弃数，对账要按并集（dropped_union）。
            stat['dropped_union'] += 1
            if any(c.isdigit() for c in w):
                stat['dropped_has_digit'] += 1
            if "'" in w:
                stat['dropped_has_apostrophe'] += 1
            if '.' in w:
                stat['dropped_has_dot'] += 1
            if any(ord(c) > 127 for c in w):
                stat['dropped_non_ascii'] += 1
            elif not WORD_RE.fullmatch(w):
                stat['dropped_ascii_other'] += 1
            continue
        z = wordfreq.zipf_frequency(w, 'en')
        if z <= 0:
            # 词表里应不出现（实测最低 1.01）；真出现就是源变了，**报数不静默**
            stat['zipf_zero'] += 1
            continue
        rows.append((w, round(float(z), 4), band_of(z)))
        stat['kept'] += 1
    return rows, stat


def build_db(rows, stat, out_path, version):
    if os.path.exists(out_path):
        os.remove(out_path)
    tmp = out_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)

    conn = sqlite3.connect(tmp)
    try:
        conn.execute('PRAGMA journal_mode=OFF')
        conn.execute('PRAGMA synchronous=OFF')
        conn.execute('CREATE TABLE word_zipf ('
                     'word TEXT PRIMARY KEY, zipf REAL NOT NULL, band TEXT NOT NULL'
                     ') WITHOUT ROWID')
        conn.execute('CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)'
                     ' WITHOUT ROWID')

        conn.executemany('INSERT INTO word_zipf (word, zipf, band) VALUES (?, ?, ?)', rows)

        bands = {}
        for _e, code, _l in BANDS:
            bands[code] = 0
        for _w, _z, b in rows:
            bands[b] += 1
        zipfs = [z for _w, z, _b in rows]

        meta = [
            ('source', SOURCE_NAME),
            ('package_version', version),
            ('license_data', SOURCE_LICENSE),
            ('license_code', CODE_LICENSE),
            ('list_total', stat['list_total']),
            ('kept', stat['kept']),
            ('dropped_union', stat['dropped_union']),
            ('dropped_has_digit', stat['dropped_has_digit']),
            ('dropped_has_apostrophe', stat['dropped_has_apostrophe']),
            ('dropped_has_dot', stat['dropped_has_dot']),
            ('dropped_non_ascii', stat['dropped_non_ascii']),
            ('dropped_ascii_other', stat['dropped_ascii_other']),
            ('zipf_zero', stat['zipf_zero']),
            ('zipf_min', min(zipfs) if zipfs else 0),
            ('zipf_max', max(zipfs) if zipfs else 0),
            ('distinct_zipf', len(set(zipfs))),
            ('band_edges', ','.join('%g' % e for e, _c, _l in BANDS)),
            ('band_labels', ','.join('%s:%s' % (c, l) for _e, c, l in BANDS)),
            ('band_counts', ','.join('%s:%d' % (c, bands[c]) for _e, c, _l in BANDS)),
            ('unit_note', 'zipf 不是频次也不是排名：zipf ≈ log10(每十亿词出现次数)；'
                          '0 表示查不到，不是罕见'),
            ('built', datetime.date.today().isoformat()),
        ]
        conn.executemany('INSERT INTO meta (key, value) VALUES (?, ?)',
                         [(k, str(v)) for k, v in meta])
        conn.commit()
    finally:
        conn.close()
    os.replace(tmp, out_path)
    return bands


def main():
    ap = argparse.ArgumentParser(description='构建当代词频库（V11.39，wordfreq）')
    ap.add_argument('--apply', action='store_true', help='真写库（默认干跑）')
    ap.add_argument('--wordfreq-path', default=None,
                    help='pip --target 装出来的目录（未装进环境时才需要）')
    ap.add_argument('--out', default=DEFAULT_OUT)
    a = ap.parse_args()

    wf = load_wordfreq(a.wordfreq_path)
    try:
        from importlib.metadata import version as _v
        version = _v('wordfreq')
    except Exception:
        version = getattr(wf, '__version__', '?')

    print('wordfreq 版本 %s' % version)
    rows, stat = collect(wf)

    print('\n【词表】总数 %s' % format(stat['list_total'], ','))
    print('  入册（纯 [a-z]+）%s = %.2f%%'
          % (format(stat['kept'], ','), stat['kept'] * 100.0 / max(1, stat['list_total'])))
    print('  丢弃 %s = %.2f%%（**下面各类有重叠，不能相加**：并集才是这个数）'
          % (format(stat['dropped_union'], ','),
             stat['dropped_union'] * 100.0 / max(1, stat['list_total'])))
    print('    含数字 %s / 含撇号 %s / 含点号 %s / 非 ASCII %s / 纯 ASCII 但非 [a-z] %s'
          % (format(stat['dropped_has_digit'], ','),
             format(stat['dropped_has_apostrophe'], ','),
             format(stat['dropped_has_dot'], ','),
             format(stat['dropped_non_ascii'], ','),
             format(stat['dropped_ascii_other'], ',')))
    if stat['zipf_zero']:
        print('  ⚠ 词表里有 zipf=0 的 %s 个（源变了？按「查不到」处理，不入库）'
              % format(stat['zipf_zero'], ','))

    zipfs = [z for _w, z, _b in rows]
    print('\n【Zipf】min %.2f / max %.2f / 不同取值 %s 个'
          % (min(zipfs), max(zipfs), format(len(set(zipfs)), ',')))
    from collections import Counter
    bc = Counter(b for _w, _z, b in rows)
    print('  分档：%s' % ' / '.join(
        '%s(%s) %s' % (code, label, format(bc[code], ',')) for _e, code, label in BANDS))

    print('\n【口径自检】')
    by_word = {r[0]: r for r in rows}
    for w in ('the', 'computer', 'abacus', 'internet', 'smartphone', 'zzznotaword'):
        hit = by_word.get(w)
        z = wf.zipf_frequency(w, 'en')
        print('  %-12s zipf %.2f  档位 %-10s %s'
              % (w, z, hit[2] if hit else '—',
                 '在库' if hit else '不在库（记 not-found，不给 0）'))

    if not a.apply:
        print('\n（干跑）未写库。加 --apply 写到 %s' % a.out)
        return 0

    bands = build_db(rows, stat, a.out, version)
    size = os.path.getsize(a.out)
    print('\n已写 %s（%s B / %.2f MB）' % (a.out, format(size, ','), size / 1e6))

    conn = sqlite3.connect('file:%s?mode=ro' % a.out.replace('\\', '/'), uri=True)
    try:
        n = conn.execute('SELECT COUNT(*) FROM word_zipf').fetchone()[0]
        m = conn.execute('SELECT COUNT(*) FROM meta').fetchone()[0]
        print('回读：word_zipf %s / meta %s —— %s'
              % (format(n, ','), m, '✓ 与入册数一致' if n == stat['kept'] else '✗ 不一致'))
    finally:
        conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
