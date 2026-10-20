#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_degree_scale.py —— 程度级阶小库（T10 第 9 项，V11.73）

从 `ainagari/scalar_adjs`（Garí Soler & Apidianaki 的三合一整理库）构建
`data/degree_scale.db`。**主库 `vocabulary.db` 一条不动**，延续
`collocations.db` / `polarity.db` / `wordfreq.db` / `oewn.db` / `cmudict.db` 的惯例。

数据不进仓库（14 MB），先拉：
    curl -sL -o /tmp/sa.tar.gz https://codeload.github.com/ainagari/scalar_adjs/tar.gz/refs/heads/master
    mkdir -p /tmp/scalar_adjs && tar xzf /tmp/sa.tar.gz -C /tmp/scalar_adjs --strip-components=1
    ./venv_rag/Scripts/python.exe data_processing/build_degree_scale.py

## 三套源与它们的差别

| 目录 | 出处 | 条数 | 特点 |
|---|---|---|---|
| `demelo` | de Melo & Bansal 2013 | 87 | 每条 scale 一极，档内可用 `||` 并多个异形 |
| `crowd`  | Cocos 2018 众包 | 79 | 同上，文件名全部带 `XX` 后缀 |
| `wilkinson` | Wilkinson 2018 半刻度 | 21 | 同上，链最短（多为 2–3 档） |

**口径不统一，所以不合并**：三套的「半刻度怎么切」不同，混成一张表等于造第四个口径。
库里保留 `source` 列，查询层按源分组展示。

## 两个「文件名里的标签不可信」的实测（本脚本只记录，不据此推断）

1. **极名（pole）不可信**：`XXbig-little` 是 big 那一极、`big-littleXX` 是 little 那一极
   —— 看起来 `XX` 前缀 = 前者、后缀 = 后者。但 187 条里只有 **139 条（74.3%）**
   能在链内找到那个极词（`XXcomprehensive-incomprehensive` 的成员是
   `thorough / complete / …`，本来就不含 `comprehensive`）。
   → 所以库里照存 `pole` 与 `pole_in_chain`，**但界面上不用它当标签**，
   改用「链的两端」这种**数据本身给的**说法（`sizeable → colossal`）。
2. **档位顺序可信**：187 条 scale 的 rank 全部是**连续 0..n-1**（实测 187/187），
   且三套源的定义都是「档位越大、该极程度越深」。这个可以当依据，因为它是
   **数据自身的排序**，不是从文件名猜的。

## 表结构

- `meta(key, value)` —— 构建时间 / 上游 commit / 许可 / 三个总数 / 排序口径
- `scales(id, source, name, pole, pole_in_chain, n_levels, n_forms)`
- `members(scale_id, rank, variant_pos, form, form_key)` —— 一行一种写法
  （`big || large` 是两行、同一 `rank`），`form_key` 是查表键（小写）
"""
from __future__ import annotations

import argparse
import collections
import glob
import os
import sqlite3
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                    # 安全：输出编码失败不该挡住构建
    pass

SOURCES = ('demelo', 'crowd', 'wilkinson')
DEFAULT_OUT = os.path.join(ROOT, 'data', 'degree_scale.db')
# ⚠️ 不能写死 `/tmp`：Windows 上的 Python 会把 `/tmp` 解析成「当前盘符:\tmp」，
#    而 Git Bash 的 `/tmp` 其实是 `C:\Users\<用户>\AppData\Local\Temp`
#    —— 同一台机器上两个路径，默认值永远找不到数据（本版实测踩到）。
DEFAULT_DATA_DIRS = (
    os.path.join(tempfile.gettempdir(), 'scalar_adjs', 'data'),
    os.path.join(tempfile.gettempdir(), 'scalar_adjs-master', 'data'),
    '/tmp/scalar_adjs/data',
    '/tmp/scalar_adjs-master/data',
)

UPSTREAM = 'https://github.com/ainagari/scalar_adjs'
LICENSE = ('MIT（整理库仓库）；三套原数据集的引用见 docs/DEGREE_SCALE_RESEARCH.md 附节')
RANK_ORDER = 'rank 升序 = 该极程度越深（三套源自身的排序口径；实测 187/187 连续 0..n-1）'

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE scales (
    id            INTEGER PRIMARY KEY,
    source        TEXT    NOT NULL,
    name          TEXT    NOT NULL,
    pole          TEXT,
    pole_in_chain INTEGER NOT NULL DEFAULT 0,
    n_levels      INTEGER NOT NULL,
    n_forms       INTEGER NOT NULL
);

CREATE TABLE members (
    scale_id    INTEGER NOT NULL,
    rank        INTEGER NOT NULL,
    variant_pos INTEGER NOT NULL,
    form        TEXT    NOT NULL,
    form_key    TEXT    NOT NULL
);

CREATE INDEX idx_members_key   ON members(form_key);
CREATE INDEX idx_members_scale ON members(scale_id, rank, variant_pos);
CREATE INDEX idx_scales_source ON scales(source);
"""


def find_data_dir(explicit):
    if explicit:
        if not os.path.isdir(explicit):
            sys.exit('数据目录不存在：%s' % explicit)
        return explicit
    for d in DEFAULT_DATA_DIRS:
        if os.path.isdir(d):
            return d
    sys.exit('找不到数据集。先按脚本头部两条 curl 命令下载，或用 --data-dir 指定。')


def split_variants(cell):
    """`big || large` → ['big', 'large']（同一档的异体/近义写法）。"""
    return [v.strip() for v in cell.split('||') if v.strip()]


def parse_name(name):
    """从文件名取 (pole, pole_in_chain 的候选词)。

    `XXbig-little`  → ('big',    'big')
    `big-littleXX`  → ('little', 'little')
    ⚠️ 这只是**文件名的形状**，不是标注证据 —— 见模块 docstring 第 1 条。
    """
    has_pre = name.startswith('XX')
    has_suf = name.endswith('XX')
    body = name[2:] if has_pre else name
    body = body[:-2] if has_suf else body
    parts = [p for p in body.split('-') if p]
    if not parts:
        return None, None
    if has_pre and not has_suf:
        return parts[0], parts[0]
    if has_suf and not has_pre:
        return parts[-1], parts[-1]
    return None, None                                # 两边都带 / 都不带：不猜


def load_scales(data_dir):
    """返回 [(source, name, pole, pole_word, [(rank, [form...]), ...])]。"""
    out = []
    for src in SOURCES:
        pattern = os.path.join(data_dir, src, 'gold_rankings', '*.rankings')
        for path in sorted(glob.glob(pattern)):
            name = os.path.basename(path)[:-len('.rankings')]
            levels = []
            with open(path, encoding='utf-8', errors='replace') as f:
                for line in f:
                    line = line.rstrip('\n').rstrip('\r')
                    if not line.strip():
                        continue
                    parts = line.split('\t')
                    if len(parts) < 2:
                        continue
                    try:
                        rank = int(parts[0].strip())
                    except ValueError:
                        continue
                    variants = split_variants(parts[1])
                    if variants:
                        levels.append((rank, variants))
            if not levels:
                continue
            levels.sort(key=lambda x: x[0])
            pole, pole_word = parse_name(name)
            out.append((src, name, pole, pole_word, levels))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-dir', default=None, help='scalar_adjs 的 data 目录')
    ap.add_argument('--out', default=DEFAULT_OUT, help='输出库路径')
    # 与其它 build_*.py 一致：**默认只看不写**，加 `--apply` 才落盘。
    # 这条不是洁癖：`data/` 不进仓库，误跑一次就会生成一个「看起来已经建好」的空/半库。
    ap.add_argument('--apply', action='store_true', help='真的写库（不加只做试算）')
    args = ap.parse_args()

    data_dir = find_data_dir(args.data_dir)
    scales = load_scales(data_dir)
    if not scales:
        sys.exit('一条 scale 都没解析出来 —— 检查 --data-dir 是否指向 scalar_adjs/data')

    if not args.apply:
        per_src = collections.Counter(s[0] for s in scales)
        print('（试算，不写库；加 --apply 才落盘）')
        print('  数据目录 : %s' % data_dir)
        print('  scale    : %d（%s）' % (len(scales),
                                        ' + '.join('%s %d' % (s, per_src[s]) for s in SOURCES)))
        print('  档位行   : %d' % sum(len(s[4]) for s in scales))
        print('  成员行   : %d' % sum(len(v) for s in scales for _, v in s[4]))
        print('  输出     : %s' % args.out)
        return

    os.makedirs(os.path.dirname(args.out) or '.', exist_ok=True)
    tmp = args.out + '.building'
    if os.path.exists(tmp):
        os.remove(tmp)

    conn = sqlite3.connect(tmp)
    conn.executescript(SCHEMA)

    per_src = collections.Counter()
    n_levels_total = 0
    forms = set()
    pole_hit = 0
    rows_scales = []
    rows_members = []

    for idx, (src, name, pole, pole_word, levels) in enumerate(scales, start=1):
        per_src[src] += 1
        n_levels_total += len(levels)
        scale_forms = []
        for rank, variants in levels:
            for pos, form in enumerate(variants):
                key = form.strip().lower()
                rows_members.append((idx, rank, pos, form, key))
                forms.add(key)
                scale_forms.append(key)
        in_chain = bool(pole_word) and pole_word.lower() in set(scale_forms)
        if in_chain:
            pole_hit += 1
        rows_scales.append((idx, src, name, pole, 1 if in_chain else 0,
                           len(levels), len(scale_forms)))

    conn.executemany(
        'INSERT INTO scales (id, source, name, pole, pole_in_chain, n_levels, n_forms) '
        'VALUES (?,?,?,?,?,?,?)', rows_scales)
    conn.executemany(
        'INSERT INTO members (scale_id, rank, variant_pos, form, form_key) '
        'VALUES (?,?,?,?,?)', rows_members)

    meta = {
        'built_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'upstream': UPSTREAM,
        'license': LICENSE,
        'rank_order': RANK_ORDER,
        'sources': ','.join(SOURCES),
        'n_scales': str(len(scales)),
        'n_levels': str(n_levels_total),
        'n_forms': str(len(forms)),
        'n_members': str(len(rows_members)),
        'pole_in_chain': str(pole_hit),
        'data_dir': data_dir,
    }
    for k, v in meta.items():
        conn.execute('INSERT INTO meta (key, value) VALUES (?, ?)', (k, v))
    conn.commit()

    # ---- 构建后自检：写进去的数与解析出来的数必须一致（不信任「写成功」） ----
    checks = [('scales', conn.execute('SELECT count(*) FROM scales').fetchone()[0], len(scales)),
              ('members', conn.execute('SELECT count(*) FROM members').fetchone()[0],
               len(rows_members)),
              ('levels', conn.execute('SELECT sum(n_levels) FROM scales').fetchone()[0],
               n_levels_total),
              ('forms', conn.execute('SELECT count(DISTINCT form_key) FROM members').fetchone()[0],
               len(forms))]
    bad = [(n, got, want) for n, got, want in checks if got != want]
    if bad:
        conn.close()
        os.remove(tmp)
        sys.exit('自检失败（库里的数与解析的数不一致）：%s' % bad)

    conn.execute('VACUUM')
    conn.close()
    if os.path.exists(args.out):
        os.remove(args.out)
    os.rename(tmp, args.out)

    size_kb = os.path.getsize(args.out) / 1024.0
    print('已构建 %s（%.1f KB）' % (args.out, size_kb))
    print('  数据目录 : %s' % data_dir)
    print('  scale    : %d（%s）' % (len(scales),
                                    ' + '.join('%s %d' % (s, per_src[s]) for s in SOURCES)))
    print('  档位行   : %d' % n_levels_total)
    print('  成员行   : %d（`big || large` 算两行）' % len(rows_members))
    print('  独立词形 : %d' % len(forms))
    print('  极词在链内: %d / %d（%.1f%%）—— 所以界面上不用极名当标签'
          % (pole_hit, len(scales), pole_hit * 100.0 / len(scales)))


if __name__ == '__main__':
    main()
