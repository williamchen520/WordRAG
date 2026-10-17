#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""搭配表构建（V11.36）：Brown 窗口共现 → `data/collocations.db`

对应 `docs/RELATION_ROADMAP.md` 第 5 项「搭配网络」的方案 D。

**为什么建独立小库而不是往主库加表**（ARCHITECTURE §5 规则 11 的四问）：
  ① 它的键是**词形文本**（`word` / `colloc`），不是 `word_id` —— 查询路径
     「用户查一个词 → 取它的搭配」完全不需要与 `words` 表逐行 JOIN；
  ② 所以不满足「必须与主库同键」的例外条件，按「派生数据优先建独立小库」办；
  ③ 独立库可以整库重建 / 删除 / 换语料，完全不碰 4.5 GB 的主库 —— 风险最低。

**门槛与词性范围都是量出来的**（`tests/measure_collocation_gap.py`）：
  - target 只取**普通**名词 / 动词 / 形容词（含专名会把 `dolce→vita` 这类
    「人名+人名」顶到 PMI 榜首；含副词会让 `most→of` 占满频次榜）；
  - 搭配词允许「实词 + 介词/小品词」：只留实词时覆盖率只有 **70.6%**，
    加进介词/小品词后到 **94.2%**（`happy with`、`set up`、`take over` 全靠它们）；
  - `min_count=2`：count≥3 只剩 **74.0%** 的词有数据；
  - 窗口 ±4、**句内不跨行**（跨句共现不是搭配）。

用法：
    python data_processing/build_collocations.py               # 干跑，只报数
    python data_processing/build_collocations.py --apply       # 真写 data/collocations.db
    python data_processing/build_collocations.py --apply --out data/collocations.db

只读 `brown.zip`，写只写 `--out` 指定的新库（先写临时文件再 `os.replace`，
中途失败不会留下半个库）。
"""
import argparse
import datetime
import math
import os
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
import brown_corpus as bc  # noqa: E402  语料读取的唯一实现

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# 能当 target 的词性：开放类普通名词 / 动词 / 形容词（判据见模块文档）
TARGET_POS = frozenset((
    'nn', 'nns', 'jj', 'jjr', 'jjs', 'jjt',
    'vb', 'vbd', 'vbg', 'vbn', 'vbz',
))
# 允许当搭配词的词性：实词 + 介词 / 小品词（`in` 介词、`rp` 小品词、`to` 不定式标记）
COLLOC_POS = bc.CONTENT_POS | frozenset(('in', 'rp', 'to'))

MIN_TARGET_FREQ = 5      # target 至少在语料里出现 5 次，否则搭配没法看
MIN_COUNT = 2            # 共现至少 2 次
WINDOW = 4               # 左右各 4 个 token，句内不跨行

DDL = """
CREATE TABLE IF NOT EXISTS collocations (
    word        TEXT    NOT NULL,   -- target 的小写词形
    side        TEXT    NOT NULL,   -- 'L' 左 / 'R' 右
    colloc      TEXT    NOT NULL,   -- 搭配词的小写词形
    count       INTEGER NOT NULL,   -- 共现次数（窗口内）
    pmi         REAL    NOT NULL,   -- 点互信息（bit）
    pos         TEXT    NOT NULL,   -- 搭配词的 Brown 基础词性
    colloc_freq INTEGER NOT NULL,   -- 搭配词在全语料的频次（守卫要用它独立复算 PMI）
    PRIMARY KEY (word, side, colloc)
) WITHOUT ROWID;

-- target 的语料频次也存下来：守卫才能独立验证
-- 「共现次数不可能超过两端各自的语料频次」与「PMI 能重算出来」，
-- 而不是拿生成它的那份代码自己证明自己。
CREATE TABLE IF NOT EXISTS targets (
    word TEXT PRIMARY KEY,
    freq INTEGER NOT NULL,
    pos  TEXT    NOT NULL
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def pmi(c_pair, f_a, f_b, n_tok, window):
    """窗口共现的 PMI（bit）。P(a,b)=c/(N·2W)，P(a)=f_a/N —— 两边同单位。"""
    if c_pair <= 0 or f_a <= 0 or f_b <= 0:
        return 0.0
    return math.log((c_pair / float(n_tok * 2 * window)) /
                    ((f_a / float(n_tok)) * (f_b / float(n_tok))), 2)


def collect(zip_path=None, window=WINDOW, verbose=True):
    """两遍流式扫描，返回 (freq, pos_of, targets, pairs)。"""
    if verbose:
        print('[1/2] 统计词频与词性 ...')
    freq = Counter()
    pos_cnt = {}
    for toks in bc.iter_sentences(zip_path):
        for w, t in toks:
            freq[w] += 1
            c = pos_cnt.get(w)
            if c is None:
                c = pos_cnt[w] = Counter()
            c[t] += 1
    pos_of = {w: c.most_common(1)[0][0] for w, c in pos_cnt.items()}
    n_tok = sum(freq.values())

    targets = sorted((w for w in freq
                      if freq[w] >= MIN_TARGET_FREQ and pos_of[w] in TARGET_POS),
                     key=lambda w: (-freq[w], w))
    tid = {w: i for i, w in enumerate(targets)}
    colloc_list = sorted(freq, key=lambda w: (-freq[w], w))
    cid = {w: i for i, w in enumerate(colloc_list)}
    assert len(cid) < 65536, '搭配词 id 超过 16 位，需要扩宽键'
    if verbose:
        print('      token %s / 词型 %s / target %s'
              % (format(n_tok, ','), format(len(freq), ','), format(len(targets), ',')))

    if verbose:
        print('[2/2] 统计窗口 ±%d 共现（句内）...' % window)
    left = Counter()
    right = Counter()
    for toks in bc.iter_sentences(zip_path):
        n = len(toks)
        for i in range(n):
            ti = tid.get(toks[i][0])
            if ti is None:
                continue
            for k in range(1, window + 1):
                if i - k >= 0:
                    ci = cid.get(toks[i - k][0])
                    if ci is not None:
                        left[(ti << 16) | ci] += 1
                if i + k < n:
                    ci = cid.get(toks[i + k][0])
                    if ci is not None:
                        right[(ti << 16) | ci] += 1
    if verbose:
        print('      去重共现对：左 %s / 右 %s'
              % (format(len(left), ','), format(len(right), ',')))
    return dict(freq=freq, pos_of=pos_of, targets=targets, colloc_list=colloc_list,
                left=left, right=right, n_tok=n_tok)


def build_rows(data, min_count=MIN_COUNT):
    """把共现对变成入库行；词性不在允许范围内的直接丢（并报数）。"""
    freq, pos_of, targets = data['freq'], data['pos_of'], data['targets']
    colloc_list = data['colloc_list']
    n_tok = data['n_tok']
    rows = []
    dropped = Counter()
    for side, pairs in (('L', data['left']), ('R', data['right'])):
        for key, c in pairs.items():
            if c < min_count:
                dropped['count'] += 1
                continue
            a = targets[key >> 16]
            b = colloc_list[key & 0xFFFF]
            pb = pos_of.get(b, '?')
            if pb not in COLLOC_POS:
                dropped['pos:' + pb] += 1
                continue
            rows.append((a, side, b, c, pmi(c, freq[a], freq[b], n_tok, WINDOW), pb,
                         freq[b]))
    rows.sort(key=lambda r: (r[0], r[1], -r[3], r[2]))
    return rows, dropped


def write_db(rows, out_path, data, min_count=MIN_COUNT, window=WINDOW):
    tmp = out_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(tmp)
    try:
        conn.executescript(DDL)
        conn.executemany(
            'INSERT OR REPLACE INTO collocations '
            '(word, side, colloc, count, pmi, pos, colloc_freq) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)', rows)
        conn.executemany(
            'INSERT OR REPLACE INTO targets (word, freq, pos) VALUES (?, ?, ?)',
            [(w, data['freq'][w], data['pos_of'][w]) for w in data['targets']])
        meta = {
            'built_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'corpus': 'brown.zip',
            'corpus_files': str(len(bc.corpus_files())),
            'corpus_tokens': str(data['n_tok']),
            'window': str(window),
            'min_count': str(min_count),
            'min_target_freq': str(MIN_TARGET_FREQ),
            'targets': str(len(data['targets'])),
            'rows': str(len(rows)),
        }
        conn.executemany('INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)',
                         sorted(meta.items()))
        conn.commit()
        conn.execute('ANALYZE')
        conn.commit()
    finally:
        conn.close()
    os.replace(tmp, out_path)


def main():
    ap = argparse.ArgumentParser(description='构建搭配表（V11.36）')
    ap.add_argument('--apply', action='store_true', help='真写库（默认干跑）')
    ap.add_argument('--out', default=os.path.join(ROOT, 'data', 'collocations.db'))
    ap.add_argument('--zip', default=None)
    ap.add_argument('--window', type=int, default=WINDOW)
    ap.add_argument('--min-count', type=int, default=MIN_COUNT)
    a = ap.parse_args()

    data = collect(a.zip, a.window)
    rows, dropped = build_rows(data, a.min_count)

    words = {r[0] for r in rows}
    sides = Counter(r[1] for r in rows)
    groups = Counter('实词' if r[5] in bc.CONTENT_POS else '介词/小品词' for r in rows)
    print('\n候选行 %s（覆盖 %s 个 target）' % (format(len(rows), ','), format(len(words), ',')))
    print('  左 %s / 右 %s' % (format(sides['L'], ','), format(sides['R'], ',')))
    print('  实词 %s / 介词·小品词 %s' % (format(groups['实词'], ','),
                                          format(groups['介词/小品词'], ',')))
    print('  丢掉：共现次数 < %d 的 %s 对；词性不合格的 %s 对'
          % (a.min_count, format(dropped['count'], ','),
             format(sum(v for k, v in dropped.items() if k != 'count'), ',')))
    print('  每个 target 平均 %d 行' % (len(rows) // max(1, len(words))))

    if not a.apply:
        print('\n[干跑] 没有写任何文件。加 --apply 才写 %s' % a.out)
        return 0

    write_db(rows, a.out, data, a.min_count, a.window)
    size = os.path.getsize(a.out)
    print('\n已写入 %s（%s B）' % (a.out, format(size, ',')))

    conn = sqlite3.connect('file:%s?mode=ro' % a.out, uri=True)
    n = conn.execute('SELECT COUNT(*) FROM collocations').fetchone()[0]
    print('回读：%s 行；meta %d 条'
          % (format(n, ','), conn.execute('SELECT COUNT(*) FROM meta').fetchone()[0]))
    for w in ('take', 'set', 'bank'):
        got = conn.execute('SELECT side, colloc, count FROM collocations WHERE word=? '
                           'ORDER BY side, count DESC LIMIT 4', (w,)).fetchall()
        print('  %-6s %s' % (w, got))
    conn.close()
    assert n == len(rows), '写入行数与候选行数不一致：%d != %d' % (n, len(rows))
    print('✓ 行数自洽')
    return 0


if __name__ == '__main__':
    sys.exit(main())
