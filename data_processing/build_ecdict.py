#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ECDICT → `data/ecdict.db`（V11.37）

对应 `docs/EXTERNAL_DATA_SOURCES.md` §5 建议接入顺序的**第 1 步**。
一块数据补四个缺口：音标、屈折变化、中文释义离线兜底、考试难度分层。

**为什么建独立小库而不是往主库加表**（ARCHITECTURE §5 规则 11 的四问）：
  ① 键是**词形文本**（`word` / `lemma` / `form`），不是 `word_id`；
  ② 查询路径「用户查一个词 → 取它的音标/屈折」不需要与 4.5 GB 的 `words` 逐行 JOIN；
  ③ 可整库重建 / 换源 / 删除，完全不碰主库；
  ④ 坏了只影响「补充信息」这一块，主库照常工作。

**屈折边为什么要去重**（这是第一版文档算错的地方，实测订正）：
  ECDICT 的 `exchange` 列有两个方向：
    · 原形侧：`go` → `p:went/d:gone/i:going/3:goes`（79,141 条）
    · 变形侧：`went` → `0:go/1:p`（58,625 条，`0` 指原形、`1` 指它自己是哪种变形）
  其中 **45,178 条是同一个事实的两侧写法**（77.06%）。`0:` / `1:` 是**元数据**
  不是边 —— 第一版文档把 196,391（含 58,625 个 `0:` 与 58,625 个 `1:`）当成边数，
  去重后的真值是 **81,177 条**（把 `1:` 的复合码 `pd` / `s3` / `s3d` 拆成单类型后，
  与原形侧的重合度到 97.12%；不拆则多出 11,416 条假边）。

**三条硬规矩**（都写进守卫 `tests/check_ecdict.py`）：
  1. `bnc` / `frq` 是**排名**，列名就是 `bnc_rank` / `frq_rank`，绝不进 `word_freq.count`；
  2. `0:` 指向的原形有 **1,371 个不在 entries 里**（`abacuse` / `accustome` 这类古语条目）——
     不丢弃、不静默，写进 `meta.dangling` 并报数；
  3. 音标里的**前导 `'` 是重音符号，不是引号**，不许当脏数据清掉；
     真正要清的是 23 条被 `"` / `[]` 包裹的。

用法：
    python data_processing/build_ecdict.py                       # 干跑，只报数
    python data_processing/build_ecdict.py --apply                # 写 data/ecdict.db
    python data_processing/build_ecdict.py --csv /tmp/ecdict.csv --apply

只读 `--csv` 指定的 ECDICT 导出文件，写只写 `--out`（先写 `.tmp` 再 `os.replace`）。
ECDICT 不随仓库分发（`data/` 已被 .gitignore），下载命令见 docs/EXTERNAL_DATA_SOURCES.md §7。
"""
import argparse
import csv
import datetime
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
import ecdict as ec  # noqa: E402  屈折类型 / 考试标签的唯一出处

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

DEFAULT_CSV = os.path.join(ROOT, 'data', 'sources', 'ecdict.csv')

# `0` = 原形指针、`1` = 变形类型（这两个是元数据，不是边）；其余是真正的屈折类型
META_CODES = frozenset(('0', '1'))

# 音标被 `"` / `[]` 包裹（23 条脏数据的形态）；**不碰前导 `'`**，那是重音符号
_WRAPPED_PHON = re.compile(r'^["\[\]]+|["\[\]]+$')

DDL = """
CREATE TABLE entries (
    word        TEXT PRIMARY KEY,
    phonetic    TEXT,
    translation TEXT,
    definition  TEXT,
    bnc_rank    INTEGER,
    frq_rank    INTEGER,
    collins     INTEGER,
    oxford      INTEGER,
    tag         TEXT
) WITHOUT ROWID;

CREATE TABLE inflections (
    lemma TEXT NOT NULL,
    form  TEXT NOT NULL,
    kind  TEXT NOT NULL,
    PRIMARY KEY (lemma, form, kind)
) WITHOUT ROWID;

CREATE INDEX idx_inflections_form ON inflections(form);

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
"""


def _int_or_none(v):
    try:
        n = int((v or '').strip())
    except (AttributeError, TypeError, ValueError):
        return None
    return n if n > 0 else None


def parse_exchange(ex):
    """`exchange` → {code: [values]}。空串返回 {}。"""
    out = {}
    for seg in (ex or '').split('/'):
        code, sep, val = seg.partition(':')
        if not sep:
            continue
        code = code.strip()
        val = val.strip()
        if code and val:
            out.setdefault(code, []).append(val)
    return out


def edges_from_exchange(ex_by_word):
    """`{词形: exchange 原始串}` → `(fwd, bwd, stat)`。

    **这是「exchange → 边」的唯一实现**：`read_csv()` 与
    `tests/measure_external_coverage.py` §5 都调它 —— 第一版测量脚本自己另写了一份，
    把 `0:`/`1:` 当成了边、还按整串当类型码，于是量出 196,391 条（真值 81,177）。
    """
    fwd = set()          # (lemma, form, kind)  原形侧
    bwd = set()          # (lemma, form, kind)  变形侧（0:/1: 还原）
    stat = Counter()
    for w, raw in ex_by_word.items():
        m = parse_exchange(raw)
        if m:
            stat['有 exchange'] += 1
        # 变形侧：0:原形 + 1:类型。
        # ⚠ `1:` 的值是**单字母类型码的拼接串**，不是单个类型：实测 13 种取值，
        #   其中 `pd`/`dp`（过去式+过去分词同形，如 `cut`）、`s3`/`3s`（复数+三单同形）、
        #   `s3d`、`ip` 共 12,006 条是复合码。不拆开就会把 `pd` 当成一个不存在的类型，
        #   而且与原形侧的 `d:`/`p:` 边对不上、去重失效。
        if m.get('0') and m.get('1'):
            lemma = m['0'][0].lower()
            combo = m['1'][0].strip()
            if combo:
                stat['复合类型码'] += 1 if len(combo) > 1 else 0
                for code in combo:
                    if code not in ec.INFLECTION_KINDS:
                        stat['未知屈折编码:' + code] += 1
                        continue
                    bwd.add((lemma, w, code))
                    stat['变形侧边'] += 1
        # 原形侧：每个非元数据编码展开成一条边
        for code, vals in m.items():
            if code in META_CODES:
                continue
            if code not in ec.INFLECTION_KINDS:
                stat['未知屈折编码:' + code] += 1
                continue
            for v in vals:
                form = v.strip().lower()
                if form:
                    fwd.add((w, form, code))
                    stat['原形侧边'] += 1
    return fwd, bwd, stat


def read_csv(path):
    """一遍扫完 CSV，返回 (entries 行列表, fwd, bwd, 统计)。

    边在这个函数里只做**收集**，「去重」在 `dedupe_edges` 里做 —— 因为要等两侧都读完
    才知道哪条是重复的（不能边读边猜）。
    """
    entries = []
    ex_by_word = {}
    stat = Counter()
    header = None
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        rd = csv.reader(f)
        header = next(rd)
        need = ('word', 'phonetic', 'definition', 'translation', 'collins',
                'oxford', 'tag', 'bnc', 'frq', 'exchange')
        missing = [c for c in need if c not in header]
        if missing:
            raise SystemExit('ECDICT 表头缺列：%r（实际 %r）' % (missing, header))
        ix = {k: i for i, k in enumerate(header)}
        for row in rd:
            if len(row) <= ix['exchange']:
                stat['坏行（列数不足）'] += 1
                continue
            word = (row[ix['word']] or '').strip()
            if not word:
                stat['空词形'] += 1
                continue
            w = word.lower()
            stat['行数'] += 1

            phon = (row[ix['phonetic']] or '').strip()
            if phon:
                cleaned = _WRAPPED_PHON.sub('', phon).strip()
                if cleaned != phon:
                    stat['音标去包裹'] += 1
                phon = cleaned
            if phon:
                stat['有音标'] += 1
                if ec.is_raw_phonetic(phon):
                    stat['音标原始串'] += 1

            trans = (row[ix['translation']] or '').strip()
            if trans:
                stat['有中文'] += 1
            tag = (row[ix['tag']] or '').strip()
            if tag:
                stat['有考试标签'] += 1

            entries.append((
                w, phon, trans, (row[ix['definition']] or '').strip(),
                _int_or_none(row[ix['bnc']]), _int_or_none(row[ix['frq']]),
                _int_or_none(row[ix['collins']]), _int_or_none(row[ix['oxford']]),
                tag,
            ))
            ex_by_word[w] = row[ix['exchange']] or ''

    fwd, bwd, estat = edges_from_exchange(ex_by_word)
    stat.update(estat)
    return entries, fwd, bwd, stat


def dedupe_edges(fwd, bwd, known_words):
    """两侧合并去重，并统计三种来源。返回 (边列表, 统计)。

    `known_words` 用来判「原形指针指向不存在的条目」（dangling）——
    **不丢弃**，照原样入库并报数，否则查 `abacuse` 的变形会静默查不到。
    """
    both = fwd & bwd
    only_fwd = fwd - bwd
    only_bwd = bwd - fwd
    edges = sorted(fwd | bwd)
    dangling = sorted({lm for lm, _f, _k in edges if lm not in known_words})
    return edges, {
        '原形侧': len(fwd),
        '变形侧': len(bwd),
        '两侧重复': len(both),
        '只在原形侧': len(only_fwd),
        '只在变形侧': len(only_bwd),
        '去重后': len(edges),
        'dangling': len(dangling),
    }


def sha256_of(path):
    h = hashlib.sha256()
    with io.open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def write_db(entries, edges, out_path, meta):
    tmp = out_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(tmp)
    try:
        conn.executescript(DDL)
        conn.executemany(
            'INSERT OR REPLACE INTO entries (word, phonetic, translation, definition, '
            'bnc_rank, frq_rank, collins, oxford, tag) VALUES (?,?,?,?,?,?,?,?,?)',
            entries)
        conn.executemany(
            'INSERT OR REPLACE INTO inflections (lemma, form, kind) VALUES (?,?,?)',
            edges)
        conn.executemany('INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)',
                         sorted(meta.items()))
        conn.commit()
        conn.execute('ANALYZE')
        conn.commit()
    finally:
        conn.close()
    os.replace(tmp, out_path)


def emit_structured(csv_path, out_path):
    """ECDICT 13 列 + 拆分后的义项数组 + exchange 映射，无损写成 JSONL。"""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    n = 0
    with io.open(csv_path, 'r', encoding='utf-8', newline='') as f, \
            io.open(out_path, 'w', encoding='utf-8') as out:
        rd = csv.reader(f)
        header = next(rd)
        for row in rd:
            if len(row) < len(header):
                continue
            d = dict(zip(header, row))

            def split_senses(v):
                # ECDICT 用**字面量** 反斜杠+n 分隔义项，不是真实换行
                return [x.strip() for x in (v or '').split('\\n') if x.strip()]

            exch = {}
            for seg in (d.get('exchange') or '').split('/'):
                if ':' in seg:
                    k, v = seg.split(':', 1)
                    exch.setdefault(k.strip(), []).append(v.strip())
            rec = {
                'columns': d,
                'senses': {
                    'definition': split_senses(d.get('definition')),
                    'translation': split_senses(d.get('translation')),
                },
                'exchange_map': exch,
                'has_literal_newline': ('\\n' in (d.get('definition') or '')
                                        or '\\n' in (d.get('translation') or '')),
            }
            out.write(json.dumps(rec, ensure_ascii=False) + '\n')
            n += 1
    print('  结构化 sidecar → %s（%s 行：13 列 + 义项数组 + exchange 映射）'
          % (out_path, format(n, ',')))
    return n


def main():
    ap = argparse.ArgumentParser(description='构建 ECDICT 补充库（V11.37）')
    ap.add_argument('--apply', action='store_true', help='真写库（默认干跑）')
    ap.add_argument('--csv', default=DEFAULT_CSV,
                    help='ECDICT 导出文件（默认 data/sources/ecdict.csv）')
    ap.add_argument('--out', default=os.path.join(ROOT, 'data', 'ecdict.db'))
    ap.add_argument('--structured-out', default=None,
                    help='把 13 列 + 义项数组 + exchange 映射无损写成 JSONL')
    a = ap.parse_args()
    if a.structured_out:
        emit_structured(a.csv, a.structured_out)

    if not os.path.exists(a.csv):
        raise SystemExit('找不到 %s\n下载：curl -L -o data/sources/ecdict.csv '
                         'https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv'
                         % a.csv)

    print('读 %s（%s B）' % (a.csv, format(os.path.getsize(a.csv), ',')))
    entries, fwd, bwd, stat = read_csv(a.csv)
    known = {e[0] for e in entries}
    edges, est = dedupe_edges(fwd, bwd, known)
    # `entries.word` 是主键：如果两行 lower 后撞键，`INSERT OR REPLACE` 会静默少一行。
    # 实测 0 组（91,257 行含大写，但小写版本不在表里），仍然要挡 —— 静默丢行是铁律 2。
    if len(known) != len(entries):
        raise SystemExit('lower() 后撞键：%d 行 → %d 个键，差 %d 行；'
                         '需要先决定保留哪一行，不能 INSERT OR REPLACE 静默丢'
                         % (len(entries), len(known), len(entries) - len(known)))

    print('\n【entries】%s 行 → 去重小写 %s 个'
          % (format(stat['行数'], ','), format(len(known), ',')))
    print('  有音标 %s（%.2f%%）/ 有中文 %s（%.2f%%）/ 有考试标签 %s（%.2f%%）'
          % (format(stat['有音标'], ','), stat['有音标'] * 100.0 / max(1, stat['行数']),
             format(stat['有中文'], ','), stat['有中文'] * 100.0 / max(1, stat['行数']),
             format(stat['有考试标签'], ','), stat['有考试标签'] * 100.0 / max(1, stat['行数'])))
    print('  音标去掉引号/方括号包裹：%s 条（前导 \' 是重音符号，未动）' % format(stat['音标去包裹'], ','))
    print('  音标仍是**未规范化原始串**：%s 条（含 / 或 [ ] 或 IPA:，不清洗，如实标出）'
          % format(stat['音标原始串'], ','))
    bad = {k: v for k, v in stat.items() if k.startswith('未知屈折编码')}
    if bad:
        print('  ⚠ 未知屈折编码（保留计数，不入库）：%s' % bad)

    print('\n【inflections】去重后 %s 条边' % format(est['去重后'], ','))
    print('  原形侧 %s / 变形侧 %s → 两侧重复 %s（%.2f%%）'
          % (format(est['原形侧'], ','), format(est['变形侧'], ','),
             format(est['两侧重复'], ','),
             est['两侧重复'] * 100.0 / max(1, est['变形侧'])))
    print('  只在原形侧 %s / 只在变形侧 %s'
          % (format(est['只在原形侧'], ','), format(est['只在变形侧'], ',')))
    print('  ⚠ 原形指针指向不存在的条目：%s 个（**保留入库并报数**，不静默丢）'
          % format(est['dangling'], ','))
    by_kind = Counter(k for _l, _f, k in edges)
    print('  按类型：%s' % ', '.join(
        '%s(%s) %s' % (k, ec.INFLECTION_KINDS.get(k, '?'), format(n, ','))
        for k, n in sorted(by_kind.items())))

    if not a.apply:
        print('\n[干跑] 没有写任何文件。加 --apply 才写 %s' % a.out)
        return 0

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    meta = {
        'built_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'source': 'ECDICT (github.com/skywind3000/ECDICT) ecdict.csv',
        'source_license': 'MIT',
        'source_size': str(os.path.getsize(a.csv)),
        'source_sha256': sha256_of(a.csv),
        'rows': str(len(entries)),
        'words': str(len(known)),
        'inflections': str(len(edges)),
        'dangling': str(est['dangling']),
        'phonetic_raw': str(stat['音标原始串']),
        'phonetic_scheme': ec.PHONETIC_SCHEME,
    }
    write_db(entries, edges, a.out, meta)
    print('\n已写入 %s（%s B）' % (a.out, format(os.path.getsize(a.out), ',')))

    conn = sqlite3.connect('file:%s?mode=ro' % a.out, uri=True)
    try:
        n_e = conn.execute('SELECT COUNT(*) FROM entries').fetchone()[0]
        n_i = conn.execute('SELECT COUNT(*) FROM inflections').fetchone()[0]
        n_m = conn.execute('SELECT COUNT(*) FROM meta').fetchone()[0]
    finally:
        conn.close()
    print('回读：entries %s / inflections %s / meta %d'
          % (format(n_e, ','), format(n_i, ','), n_m))
    assert n_e == len(entries), 'entries 行数不符：%d != %d' % (n_e, len(entries))
    assert n_i == len(edges), 'inflections 行数不符：%d != %d' % (n_i, len(edges))
    print('✓ 行数自洽')
    return 0


if __name__ == '__main__':
    sys.exit(main())
