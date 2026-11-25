#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""极性库构建（V11.38）：SentiWordNet 3.0 → `data/polarity.db`

对应 `docs/EXTERNAL_DATA_SOURCES.md` §5 第 2 步，也就是 `RELATION_ROADMAP.md`
第 6 项「语义韵」的数据基础。

**先说清这个库回答的是什么问题**（说错了整个功能就错了）：
它给的是**每个词的褒贬倾向**（`polarity`，范围 -1..1），用来标注「搭配词」。
语义韵分则是把 target 的搭配词按次数加权平均 —— 它回答的是
「**这个词喜欢跟褒义词还是贬义词一起出现**」，**不是「这个词自己是褒是贬」**。
`bad` 的语义韵接近 0 是**正确结论**（它最高频的搭配是 `good`，`good or bad` 对举），
不是 bug。前端文案必须按这个说法写，否则用户会读反。

**为什么建独立小库**（ARCHITECTURE §5 规则 11 的四问）：
  ① 键是**词形文本**，不与 `words` 表逐行 JOIN；
  ② 不满足「必须与主库同键」的例外条件 → 按「派生数据优先建独立小库」办；
  ③ 可整库重建 / 删除 / 换词典，完全不碰 4.5 GB 主库。

**三个量出来的口径决定**（`tests/_probe_sw_shapes*.py`，数字见 `meta`）：

1. **只用「非零义项」做聚合**。全表 **76.33%** 的 synset 极性为 0（纯客观），
   把它们算进平均等于「用 0 冒充中性」，会把 `kill` 稀释成 **+0.000**
   （实测：全平均 `kill` +0.000 / 非零平均 -0.238）。本项目的第 3 条纪律明文禁止。
2. **按义项序号 `1/N` 加权**。SentiWordNet 的 `#N` 是该词在该词性下的常用度序号，
   `#1` 是核心义项。等权平均会让 18 个义项里唯一的那个冷僻义项和核心义项同权 ——
   实测 `bank` 等权 +0.375（1/18 义项有极性），加权后仍 +0.375，但 `make`
   从等权 +0.480 降到合理区间。
3. **`share = n_polar / n_senses` 做可用性门槛**（默认 **0.25**，写进 `meta`）。
   只有 1/18 个义项带极性的词（`bank`），它的「词级极性」没有意义 ——
   那不是这个词的倾向，是某个冷僻义项的属性。门槛值**只在本文件出现一次**，
   查询层从 `meta` 读，代码里不许有第二份（铁律 19）。

**丢掉什么**（都要报数，不静默）：
  - **多词表达**（`ready_to_hand`，**64,188** 个 = 43.57%）：单词搭配永远匹配不上，
    入库只会让「词形数」虚高；
  - **含数字词形**（`2-dimensional`、纯数字 `0`..`9`）：同上；
  - 文件末尾那行 `\\t\\t\\t\\t#\\t`（6 列但分值列为空）—— 上游脚本用 try/except 静默吞掉过。

用法：
    python data_processing/build_polarity.py               # 干跑，只报数
    python data_processing/build_polarity.py --apply       # 真写 data/polarity.db
    python data_processing/build_polarity.py --apply --out data/polarity.db

只读 `--src` 指定的文本，写只写 `--out`（先写 `.tmp` 再 `os.replace`，
中途失败不会留下半个库）。
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SRC = os.path.join(ROOT, 'data', 'sources', 'SentiWordNet_3.0.0.txt')
DEFAULT_OUT = os.path.join(ROOT, 'data', 'polarity.db')

SOURCE_NAME = 'SentiWordNet 3.0.0'
SOURCE_LICENSE = 'CC BY-SA 4.0'
SOURCE_HOMEPAGE = 'https://sentiwordnet.isti.cnr.it/'
# 基于 WordNet 3.0 的 synset；这个库**不做** synset 对齐（见 §3.2 实测：按 offset
# 对齐只命中 0.005%，按「词+义项序号」80.48%，错位部分没逐条分类）→ 只做词级。

# ---- 三个门槛：**只在这里出现一次**，全部写进 meta ----
SHARE_MIN = 0.25            # 词级：有极性义项 / 总义项 >= 此值才认为「这是词的倾向」
PROSODY_MIN_TOKENS = 10     # 语义韵：参与计算的搭配次数 >= 此值才算「有足够证据」
PROSODY_MIN_SHARE = 0.15    # 语义韵：参与次数 / 总次数 >= 此值才算「证据有代表性」

DDL = """
CREATE TABLE word_polarity (
    word      TEXT PRIMARY KEY,      -- 小写词形，单个 token
    polarity  REAL NOT NULL,         -- 非零义项按 1/N 加权平均，范围 -1..1
    n_senses  INTEGER NOT NULL,      -- 该词形在 SentiWordNet 里的总义项数（跨 POS）
    n_polar   INTEGER NOT NULL,      -- 其中极性非零的义项数
    share     REAL NOT NULL          -- n_polar / n_senses，冗余存储供独立复算
) WITHOUT ROWID;

CREATE TABLE objective_word (
    word TEXT PRIMARY KEY             -- 词典里有、但**所有义项极性都为 0** 的词形
) WITHOUT ROWID;                      -- 存它是为了把「客观」与「查无此词」分开报

CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;
"""


def sha256_of(path):
    h = hashlib.sha256()
    with io.open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def parse(path):
    """扫一遍源文件，返回 (词形 -> [(sense_num, val), ...], 计数器)。

    `val = PosScore - NegScore`，落在 [-1, 1]。同一词形的义项**跨 POS 汇总**
    （`good` 既是形容词又是名词，词级极性本来就该合并）。
    """
    senses = defaultdict(list)
    stat = Counter()
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        for line in f:
            if line.startswith('#'):
                stat['注释行'] += 1
                continue
            if not line.strip():
                stat['空行'] += 1
                continue
            parts = line.rstrip('\r\n').split('\t')
            # 文件末尾有一行 `\t\t\t\t#\t`：6 列但 PosScore/NegScore 为空。
            # **报数，不静默跳过**（上一轮的测量脚本用 try/except 吞掉过它）。
            if len(parts) < 6 or not parts[2].strip() or not parts[3].strip():
                stat['坏行（结构残缺）'] += 1
                continue
            try:
                val = float(parts[2]) - float(parts[3])
            except ValueError:
                stat['坏行（分值不可解析）'] += 1
                continue
            stat['数据行'] += 1
            if val == 0:
                stat['纯客观 synset'] += 1
            stat['synset:' + parts[0]] += 1
            for term in parts[4].split():
                w, _, sn = term.rpartition('#')
                stat['term 总数'] += 1
                if not w:
                    stat['term 缺词形'] += 1
                    continue
                # 两个标记**非互斥**地记：`y2k_compliant` 既是多词表达又含数字，
                # 按 `continue` 链先算哪个会让两个数加起来对不上（第一版就是这样：
                # 「含数字」报 355，而独立数一遍是 634）。入库条件是「或」，
                # 所以两个数各自独立统计，读的人能逐项对账。
                if '_' in w:
                    stat['多词表达 term'] += 1
                if any(ch.isdigit() for ch in w):
                    stat['含数字 term'] += 1
                if '_' in w or any(ch.isdigit() for ch in w):
                    stat['不适单词搭配 term'] += 1
                    continue
                k = int(sn) if sn.isdigit() and int(sn) > 0 else 1
                senses[w.lower()].append((k, val))
                stat['入册 term'] += 1
    return senses, stat


def aggregate(senses):
    """[(sense_num, val)] → (polarity, n_senses, n_polar, share)。

    **只用非零义项**；权重 `1 / sense_num`（`#1` 权重 1.0、`#2` 权重 0.5 …）。
    全部义项都是 0 时返回 `(None, n, 0, 0.0)` —— 调用方据此不入库，
    而不是写一个 0 进去冒充「中性」。
    """
    n_senses = len(senses)
    num = den = 0.0
    n_polar = 0
    for k, val in senses:
        if val == 0:
            continue
        num += val / k
        den += 1.0 / k
        n_polar += 1
    if den <= 0:
        return None, n_senses, 0, 0.0
    return num / den, n_senses, n_polar, n_polar / n_senses


def build_rows(senses, stat):
    """→ (polarity 行, 纯客观词形)。前者只含「有至少一个非零义项」的词形。

    纯客观词形（`the` / `table`）**不进 polarity 表**（不写 0 冒充中性），
    但进 `objective_word` 表 —— 否则「词典里有这个词、只是没标极性」与
    「词典根本没这个词」在接口上会长得一模一样，用户无法判断该信谁。
    """
    rows = []
    objective = []
    for w, ss in senses.items():
        pol, n_senses, n_polar, share = aggregate(ss)
        if pol is None:
            stat['纯客观词形'] += 1
            objective.append((w,))
            continue
        rows.append((w, pol, n_senses, n_polar, share))
        if share >= SHARE_MIN:
            stat['达门槛词形'] += 1
    rows.sort(key=lambda r: r[0])
    objective.sort()
    if len({r[0] for r in rows}) != len(rows):
        raise SystemExit('词形撞键：不能 INSERT OR REPLACE 静默丢')
    stat['有极性词形'] = len(rows)
    stat['纯客观词形'] = len(objective)
    return rows, objective


def write_db(rows, objective, out_path, stat, src_path):
    meta = {
        'source': SOURCE_NAME,
        'source_homepage': SOURCE_HOMEPAGE,
        'license': SOURCE_LICENSE,
        'source_sha256': sha256_of(src_path),
        'source_bytes': str(os.path.getsize(src_path)),
        'rows': str(len(rows)),
        'objective_words': str(len(objective)),
        'synsets': str(stat['数据行']),
        'objective_synsets': str(stat['纯客观 synset']),
        'bad_lines': str(stat['坏行（结构残缺）'] + stat['坏行（分值不可解析）']),
        'multitoken_dropped': str(stat['多词表达 term']),
        'digit_dropped': str(stat['含数字 term']),
        'unusable_terms': str(stat['不适单词搭配 term']),
        'objective_words_dropped': str(stat['纯客观词形']),
        'share_min': str(SHARE_MIN),
        'prosody_min_tokens': str(PROSODY_MIN_TOKENS),
        'prosody_min_share': str(PROSODY_MIN_SHARE),
        'polarity_kind': 'word-level（非零义项按义项序号 1/N 加权平均）',
        'note': '本库不做 synset 对齐；语义韵 = 搭配词极性按次数加权，不含 PMI',
        'built_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    tmp = out_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(tmp)
    try:
        conn.executescript(DDL)
        conn.executemany('INSERT INTO word_polarity VALUES (?,?,?,?,?)', rows)
        conn.executemany('INSERT INTO objective_word VALUES (?)', objective)
        conn.executemany('INSERT INTO meta VALUES (?,?)', sorted(meta.items()))
        conn.commit()
    finally:
        conn.close()
    os.replace(tmp, out_path)
    return meta


def emit_structured(src_path, out_path):
    """SentiWordNet 每个 synset 的 6 列结构（含 terms[] / gloss）无损写成 JSONL。"""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    n = 0
    with io.open(src_path, 'r', encoding='utf-8', newline='') as f, \
            io.open(out_path, 'w', encoding='utf-8') as out:
        for line in f:
            if line.startswith('#') or not line.strip():
                continue
            parts = line.rstrip('\r\n').split('\t')
            if len(parts) < 6 or not parts[2].strip() or not parts[3].strip():
                continue
            terms = []
            for term in parts[4].split():
                w, _, sn = term.rpartition('#')
                terms.append({'word': w.lower(),
                              'sense_no': int(sn) if sn.isdigit() else None,
                              'raw': term})
            rec = {'pos': parts[0], 'synset_offset': parts[1],
                   'pos_score': float(parts[2]), 'neg_score': float(parts[3]),
                   'terms': terms, 'gloss': parts[5]}
            out.write(json.dumps(rec, ensure_ascii=False) + '\n')
            n += 1
    print('  结构化 sidecar → %s（%s 个 synset，terms[]/gloss 原样保留）'
          % (out_path, format(n, ',')))
    return n


def main():
    ap = argparse.ArgumentParser(description='构建极性库（V11.38）')
    ap.add_argument('--src', default=DEFAULT_SRC, help='SentiWordNet_3.0.0.txt 路径')
    ap.add_argument('--out', default=DEFAULT_OUT, help='输出库路径')
    ap.add_argument('--apply', action='store_true', help='真写库（默认干跑）')
    ap.add_argument('--structured-out', default=None,
                    help='把 synset 级 6 列结构无损写成 JSONL')
    a = ap.parse_args()
    if a.structured_out:
        emit_structured(a.src, a.structured_out)

    if not os.path.exists(a.src):
        raise SystemExit('缺源文件：%s\n下载命令见 docs/EXTERNAL_DATA_SOURCES.md §7' % a.src)

    print('【源】%s' % a.src)
    print('      %s B  sha256 %s' % (format(os.path.getsize(a.src), ','),
                                     sha256_of(a.src)[:16] + '…'))
    senses, stat = parse(a.src)

    print('\n【synset】数据行 %s / 纯客观（Pos=Neg=0）%s = %.2f%% / 坏行 %s'
          % (format(stat['数据行'], ','), format(stat['纯客观 synset'], ','),
             stat['纯客观 synset'] * 100.0 / max(1, stat['数据行']),
             format(stat['坏行（结构残缺）'] + stat['坏行（分值不可解析）'], ',')))
    for pos in sorted(k[len('synset:'):] for k in stat if k.startswith('synset:')):
        print('      POS %s  %s' % (pos, format(stat['synset:' + pos], ',')))

    print('\n【term】总数 %s → 入册 %s'
          % (format(stat['term 总数'], ','), format(stat['入册 term'], ',')))
    print('      不适单词搭配（多词表达 %s 或 含数字 %s，两者有重叠）合计 %s'
          % (format(stat['多词表达 term'], ','), format(stat['含数字 term'], ','),
             format(stat['不适单词搭配 term'], ',')))
    print('      缺词形 %s（报数不静默）' % format(stat['term 缺词形'], ','))

    rows, objective = build_rows(senses, stat)
    print('\n【词形】去重单单词 %s'
          % format(len(senses), ','))
    print('      至少一个非零义项（入库）%s = %.2f%%'
          % (format(len(rows), ','), len(rows) * 100.0 / max(1, len(senses))))
    print('      纯客观、不进 polarity 表 %s = %.2f%%（**不写 0 冒充中性**，'
          '另存 objective_word 以便区分「客观」与「查无此词」）'
          % (format(stat['纯客观词形'], ','),
             stat['纯客观词形'] * 100.0 / max(1, len(senses))))
    print('      share >= %.2f（可当词级倾向用）%s = %.2f%%'
          % (SHARE_MIN, format(stat['达门槛词形'], ','),
             stat['达门槛词形'] * 100.0 / max(1, len(senses))))

    print('\n【口径自检】拿外部英语事实当判据（不是从数据里推的）')
    tbl = {r[0]: r for r in rows}
    checks = [('good', +1), ('excellent', +1), ('nasty', -1), ('awful', -1),
              ('kill', -1), ('bad', -1), ('bank', None)]
    for w, want in checks:
        r = tbl.get(w)
        if r is None:
            print('      %-10s 不在库里' % w)
            continue
        ok = '—'
        if want is not None:
            ok = '✓' if (r[1] > 0.05 if want > 0 else r[1] < -0.05) else '✗'
        print('      %-10s %+.3f  义项 %d/%d（share %.2f）%s'
              % (w, r[1], r[3], r[2], r[4], ok))

    if not a.apply:
        print('\n[干跑] 没有写任何文件。加 --apply 才写 %s' % a.out)
        return 0

    meta = write_db(rows, objective, a.out, stat, a.src)
    conn = sqlite3.connect(a.out)
    try:
        n_w = conn.execute('SELECT COUNT(*) FROM word_polarity').fetchone()[0]
        n_o = conn.execute('SELECT COUNT(*) FROM objective_word').fetchone()[0]
        n_m = conn.execute('SELECT COUNT(*) FROM meta').fetchone()[0]
    finally:
        conn.close()
    print('\n已写入 %s（%s B）' % (a.out, format(os.path.getsize(a.out), ',')))
    print('回读：word_polarity %s / objective_word %s / meta %s —— %s'
          % (format(n_w, ','), format(n_o, ','), format(n_m, ','),
             '✓ 行数自洽' if (n_w == len(rows) and n_o == len(objective)
                               and n_m == len(meta)) else '✗ 行数不符'))
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
