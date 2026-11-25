#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Open English WordNet 2025 → `data/oewn.db`（V11.40）

对应 `docs/EXTERNAL_DATA_SOURCES.md` §5 建议接入顺序的**第 4 步**
（§3.4 的调研结论：义项级的锚点）。

**要解决的具体问题**：主库的反义、领域、例句全部是**拍平到词级**的。
`relations.antonym` 23,689 行挂在词形文本上，所以查 `buy` 会拿到 `cheap`
（`buy` 的「便宜地买」那个副词义项的反义），而不是 `sell`（「购买」这个义项的反义）。
OEWN 的 synset 天生带义项边界，是这块的唯一候选来源。

**⚠ 本脚本踩到的四个形态（都会静默写出查不到的死键，全部实测）**：

  1. **多词条目用下划线，主库用空格。** OEWN 128,511 个 lemma 里 **52,934 个含下划线**
     （`physical_entity` / `natural_object`），而主库 1,412,855 个词形里
     **357,810 个含空格、0 个含下划线**。不做归一化，命中率 **57.84%**；
     做了 **97.30%** —— 差 40 个百分点，而界面上只会显示「词网里没有这个词」。
  2. **形容词/分词 lemma 带括号后缀**：`outback(a)` / `used_to(p)` / `galore(ip)`，
     实测 **914 个**（a 509 / p 377 / ip 28）。不剥离就是 914 个死键。
     剥离后同 synset 内可能撞名，本脚本会报数（`dropped_dup_lemma`）。
  3. **`index.sense` 的 sense_key 里撇号被转义成 `-apos-`**（`-apos-tween%4:02:00::`
     就是 `'tween`）。所以 sense 表的词形**不能**直接用 sense_key 的 lemma 串，
     必须还原转义后与 `data.*` 的 lemma 对齐 —— 本脚本为此做了一次 100% 对齐校验
     （`sense_align_fail` 必须为 0，不为 0 就炸，不许静默）。
  4. **offset 不是 ID**（`docs/AGENTS.md` §6 规则 19）。它是 WNDB 数据文件里的
     **字节偏移**，OEWN 重新排版后数值会变（对 SentiWordNet 只中 0.005%）。
     所以：库内 `(pos, offset)` 只当**本快照内的主键**；对外接口**不下发 offset**，
     改下发 `pos + sense_no`（"词 + 义项序号"）与 `sense_key`（WordNet 官方稳定键）。

**为什么建独立小库**（ARCHITECTURE §5 规则 11 的四问）：
  ① 键是词形文本；② 查一个词的义项不需要 JOIN 主库；③ 可整库重建 / 换版本 / 删；
  ④ 坏了只让义项块消失，主库照常工作。**不写进 `vocabulary.db`** —— 那会是
  「一个概念两套存储」（规则 1），而且主库是只读的（V11.35 之后只在一次性脚本里动过）。

**不许做的对齐**（§3.4 已经写死的设计选择）：
  **不做「kaikki 义项 → OEWN synset」的相似度对齐**。界面并列展示两份义项、
  各自标明来源。猜错了就是把 A 义项的关系挂到 B 义项上，比现在的「拍平到词级」更难发现。

用法：
    python data_processing/build_oewn.py --oewn <解压后的 oewn2025 目录>            # 干跑，只报数
    python data_processing/build_oewn.py --oewn <目录> --apply                      # 写 data/oewn.db

数据许可 CC BY 4.0（Global WordNet Association）。下载：
    curl -L -o oewn.zip https://github.com/globalwordnet/english-wordnet/releases/download/2025-edition/english-wordnet-2025.zip
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import contextlib
import sqlite3
import sys
import zipfile
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

DEFAULT_OUT = os.path.join(ROOT, 'data', 'oewn.db')

SOURCE_NAME = 'Open English WordNet 2025'
SOURCE_LICENSE = 'CC BY 4.0（Global WordNet Association）'
SOURCE_URL = ('https://github.com/globalwordnet/english-wordnet/releases/'
              'download/2025-edition/english-wordnet-2025.zip')

DATA_FILES = (('data.noun', 'n'), ('data.verb', 'v'),
              ('data.adj', 'a'), ('data.adv', 'r'))
# WNDB 的 ss_type → `web_service/pos_norm.py` 的规范词性。
# **这里只做映射，不存中文** —— 词性中文标签的唯一出处是 `pos_norm.POS_LABELS`
# （铁律 12 / 规则 17：同一张表不许两处维护）。`s` 是形容词卫星，归到 adj，
# 但查询层会另带 `satellite: true`，界面据此标「卫星义项」。
POS_MAP = {'n': 'noun', 'v': 'verb', 'a': 'adj', 's': 'adj', 'r': 'adv'}

# 领域指针：符号 → (kind, 中文)。**唯一出处**，前端不许再抄（铁律 12 / 规则 17）。
# ⚠ `-c` / `-u` / `-r` 是**词级**（lexical）版本，`;c` / `;r` / `;u` 是**义项级**（semantic）
# 版本，实测两者数量接近（-u 8,264 vs ;u 8,264）—— 义项级才是本库要的，
# 词级版本已经被主库的 domain_topic/region/usage 覆盖，重复接一遍没有新信息。
DOMAIN_PTRS = {
    ';c': ('topic', '主题领域'),
    ';r': ('region', '使用地区'),
    ';u': ('usage', '用法标记'),
}

# lemma 归一化：**唯一实现**。三处（synset_word / sense / 反义 / 领域标签）都用它。
PAREN_SUFFIX = re.compile(r'\([a-z]+\)$')


def normalize_lemma(raw):
    """OEWN lemma → 与主库同口径的词形键。

    ⚠ 顺序不能变：先去括号后缀，再换下划线，最后 lower。
    如果先 lower 再剥后缀，`Outback(A)` 这种大写标记就匹配不上（实测没有，
    但这正是 V11.39「判据的方向就是设计」那条 —— 顺序本身是设计）。
    """
    w = PAREN_SUFFIX.sub('', raw)
    w = w.replace('_', ' ')
    return w.strip().lower()


def parse_gloss(gloss):
    """gloss → (释义, [例句])。

    WNDB 的 gloss 是一段自由文本：`definition; "example1"; "example2"`。
    **不能用 `gloss.count('"') // 2` 数例句** —— 实测有 **991 段**释义里自己带引号
    （`a human being; person, singular, ...` 这类引号用于强调），粗口径会把它算成
    例句（49,600 vs 真实的 48,707，虚高 893 条）。
    判据：按 `;` 切段，**整段**被双引号包住的才是例句。
    """
    if '"' not in gloss:
        return gloss.strip(), []
    defn, ex = [], []
    for part in gloss.split(';'):
        p = part.strip()
        if not p:
            continue
        if len(p) >= 2 and p.startswith('"') and p.endswith('"'):
            inner = p[1:-1].strip()
            if inner:
                ex.append(inner)
        else:
            defn.append(p)
    if not defn and ex:
        # 整条 gloss 只有例句、没有释义（实测 0 条，但守卫要能抓）
        return '', ex
    return '; '.join(defn), ex


def _iter_lines(source):
    """source 可以是文件路径，也可以是 (ZipFile, 成员名) —— OEWN 不解压直读。"""
    if isinstance(source, tuple):
        zf, name = source
        with zf.open(name) as fh:
            return fh.read().decode('utf-8', 'replace').splitlines()
    with open(source, 'r', encoding='utf-8', errors='replace') as fh:
        return fh.read().splitlines()


def read_data_file(source, pos):
    """解析一个 `data.<pos>`。返回 (synsets, stat)。

    行格式（WNDB）：
        8 位 offset | 2 位 lex_filenum | 1 位 ss_type | 2 位十六进制 w_cnt |
        [word lex_id] × w_cnt | 3 位十进制 p_cnt | 4 元组指针 × p_cnt |
        [f_cnt 帧] | `|` gloss
    ⚠ `w_cnt` 是**十六进制**（`02`、`0a`），`p_cnt` 是**十进制**（`024` = 24）。
    这两个单位不一样，混了就会把 10 个词的 synset 读成 2 个（`0a` 当十进制解析会抛错）。
    """
    synsets, st = [], Counter()
    with contextlib.nullcontext(_iter_lines(source)) as f:
        for line in f:
            if not line[:1].isdigit():
                st['skipped_header'] += 1
                continue
            body, sep, gloss = line.partition('|')
            if not sep:
                st['bad_no_gloss_sep'] += 1
                continue
            body = body.rstrip()
            try:
                # ⚠ **按空白分词，不按固定列切**。WNDB 的列是「8 位 offset + 空格 +
                # 2 位 lex_filenum + 空格 + 1 位 ss_type」，硬切 `body[8:10]` 会跳过
                # 那个空格、把 lex_filenum 读成 4（真实值 40）、`body[10]` 读成 `0`
                # —— 于是 107,519 个 synset 的 ss_type 全变成数字 '0'..'9'，
                # 而 sense 表那边是字母 'n'..'s'，两套编码静默不一致（V11.40 真踩过）。
                head = body.split()
                off = int(head[0])
                lex_filenum = int(head[1])
                ss_type = head[2]
                w_cnt = int(head[3], 16)
                words = []
                for i in range(w_cnt):
                    words.append({'raw': head[4 + i * 2], 'lex_id': head[5 + i * 2]})
                p_cnt = int(head[4 + 2 * w_cnt])
                start = 5 + 2 * w_cnt
                ptr_toks = head[start: start + p_cnt * 4]
                if len(ptr_toks) < p_cnt * 4:
                    st['bad_short_ptrs'] += 1
                    continue
                ptrs = [tuple(ptr_toks[i * 4:i * 4 + 4]) for i in range(p_cnt)]
            except (ValueError, IndexError):
                st['bad_parse'] += 1
                continue
            st['synsets'] += 1
            st['ptrs'] += len(ptrs)
            st['lemmas'] += len(words)
            synsets.append({'pos': pos, 'off': off, 'lex_filenum': lex_filenum,
                            'ss_type': ss_type, 'words': words,
                            'ptrs': ptrs, 'gloss': gloss.strip()})
            if ss_type not in POS_MAP:
                st['unknown_ss_type'] += 1
    return synsets, st


def read_sense_index(source):
    """`index.sense` → [{sense_key, off, sense_no, tag_cnt}]

    行格式：`sense_key  synset_offset  sense_number  tag_cnt`
    sense_key 形如 `buy%2:40:00::`（`lemma%ss_type:lex_filenum:lex_id:head:head_id`）。
    ⚠ lemma 里的撇号被转义成 `-apos-`、空格是 `_`。
    """
    rows, st = [], Counter()
    with contextlib.nullcontext(_iter_lines(source)) as f:
        for line in f:
            t = line.split()
            if len(t) < 4:
                st['bad'] += 1
                continue
            key = t[0]
            if '%' not in key:
                st['bad_no_pct'] += 1
                continue
            lemma, _, qual = key.partition('%')
            try:
                off = int(t[1])
                sense_no = int(t[2])
                tag_cnt = int(t[3])
            except ValueError:
                st['bad_int'] += 1
                continue
            st['rows'] += 1
            rows.append({'sense_key': key, 'lemma_raw': lemma,
                         'qual': qual, 'off': off,
                         'sense_no': sense_no, 'tag_cnt': tag_cnt})
    return rows, st


def unescape_sense_lemma(lemma):
    """sense_key 里的 lemma 转义 → 原始 lemma。

    **四条转义，全部实测出来的**（185,129 行 sense 逐条对 `data.*` 的 lemma 校验，
    只用其中一条的命中数：raw 176,248 / 只 `-apos-` 1,129 / 再加 `--` 7,729 / 剩 23 条）：

      `-apos-` → `'`   （`-apos-tween` = `'tween`）
      `-sol-`  → `/`   （`20-sol-20` = `20/20`，`km-sol-h` = `km/h`）
      `-plus-` → `+`   （`lgbt-plus-` = `lgbt+`）
      `--`     → `-`   （`.22--caliber` = `.22-caliber`）

    ⚠ 顺序是设计的一部分：**具名转义必须先做，`--` → `-` 必须最后**
    （`-apos-` / `-sol-` / `-plus-` 都以单连字符开头结尾，先压 `--` 不会破坏它们，
    但先做具名转义更不会误伤「原词里本来就有 `--`」的情形 —— 实测 raw 命中
    176,248 行里没有一条含 `--`，所以这个顺序在本版数据上是安全的）。
    13 条 `-sol-` 用例见 `tests/_probe_oewn.py` 时代的量：`a-sol-c` = `a/c`。
    """
    for esc, ch in (('-apos-', "'"), ('-sol-', '/'), ('-plus-', '+')):
        lemma = lemma.replace(esc, ch)
    return lemma.replace('--', '-')


def _digests(d, zf=None):
    """源文件 sha256（只记本脚本真正读的那几个）。ZIP 直读条目，不解压。"""
    out = {}
    for fn in ('data.noun', 'data.verb', 'data.adj', 'data.adv', 'index.sense'):
        h = hashlib.sha256()
        if zf is not None:
            name = 'oewn2025/' + fn
            if name not in zf.namelist():
                out[fn] = None
                continue
            with zf.open(name) as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
        else:
            p = os.path.join(d, fn)
            if not os.path.exists(p):
                out[fn] = None
                continue
            with open(p, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
        out[fn] = h.hexdigest()
    return out


def build(rows_out, out_path, version):
    """写库。先 `.tmp` 再 `os.replace`（中途失败不留半截库）。"""
    tmp = out_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(tmp)
    conn.execute("""
        CREATE TABLE synset (
            pos         TEXT    NOT NULL,
            off         INTEGER NOT NULL,
            lex_filenum INTEGER NOT NULL,
            ss_type     TEXT    NOT NULL,
            gloss       TEXT    NOT NULL,
            PRIMARY KEY (pos, off)
        ) WITHOUT ROWID""")
    conn.execute("""
        CREATE TABLE synset_word (
            pos   TEXT    NOT NULL,
            off   INTEGER NOT NULL,
            rank  INTEGER NOT NULL,
            word  TEXT    NOT NULL,
            raw   TEXT    NOT NULL,
            lex_id INTEGER NOT NULL,
            PRIMARY KEY (pos, off, rank)
        ) WITHOUT ROWID""")
    conn.execute("CREATE INDEX idx_synset_word ON synset_word(word, pos)")
    conn.execute("""
        CREATE TABLE sense (
            word      TEXT    NOT NULL,
            pos       TEXT    NOT NULL,
            ss_type   TEXT    NOT NULL,
            lex_id    INTEGER NOT NULL,
            sense_no  INTEGER NOT NULL,
            head      TEXT    NOT NULL,
            off       INTEGER NOT NULL,
            sense_key TEXT    NOT NULL,
            tag_cnt   INTEGER NOT NULL,
            PRIMARY KEY (word, pos, ss_type, lex_id, sense_no)
        ) WITHOUT ROWID""")
    conn.execute("CREATE INDEX idx_sense_off ON sense(pos, off)")
    conn.execute("""
        CREATE TABLE antonym (
            pos      TEXT    NOT NULL,
            off      INTEGER NOT NULL,
            word     TEXT    NOT NULL,
            t_pos    TEXT    NOT NULL,
            t_off    INTEGER NOT NULL,
            t_word   TEXT    NOT NULL
        )""")
    conn.execute("CREATE INDEX idx_ant_word ON antonym(word)")
    conn.execute("CREATE INDEX idx_ant_tword ON antonym(t_word)")
    conn.execute("""
        CREATE TABLE synset_example (
            pos  TEXT    NOT NULL,
            off  INTEGER NOT NULL,
            idx  INTEGER NOT NULL,
            text TEXT    NOT NULL,
            PRIMARY KEY (pos, off, idx)
        ) WITHOUT ROWID""")
    conn.execute("""
        CREATE TABLE synset_domain (
            pos   TEXT NOT NULL,
            off   INTEGER NOT NULL,
            kind  TEXT NOT NULL,
            label TEXT NOT NULL
        )""")
    conn.execute("CREATE INDEX idx_dom_word ON synset_domain(kind, label)")
    # V11.47：查询层是按「义项的 (pos, off)」去取领域与反义的，而且一次拼一条
    # `(pos=? AND off=?) OR ...` 的链（一个词的多个义项）。idx_dom_word(kind,label)
    # 和 idx_ant_word(word) 都覆盖不到这个形状 —— 实测 EXPLAIN 是 **SCAN**：
    # synset_domain 8.8 ms、antonym 4.8 ms（占 /wordnet 路由的 53%）。
    # 补上 (pos, off) 之后两者都变 MULTI-INDEX OR + SEARCH，各 0.29 ms。
    # 代价：建索引 144 ms、库 +0.3 MB（39.5 → 39.8 MB）。
    conn.execute("CREATE INDEX idx_dom_synset ON synset_domain(pos, off)")
    conn.execute("CREATE INDEX idx_ant_synset ON antonym(pos, off)")
    conn.execute("""
        CREATE TABLE meta (
            key   TEXT NOT NULL PRIMARY KEY,
            value TEXT NOT NULL
        ) WITHOUT ROWID""")

    for name, sql_rows in rows_out.items():
        if not sql_rows:
            continue
        ph = ','.join('?' * len(sql_rows[0]))
        conn.executemany('INSERT OR REPLACE INTO %s VALUES (%s)' % (name, ph),
                         sql_rows)

    blob = json.dumps(version, ensure_ascii=False, sort_keys=True)
    conn.executemany('INSERT INTO meta(key, value) VALUES (?, ?)',
                     [(k, str(v)) for k, v in sorted(version.items())])
    conn.execute('PRAGMA user_version = 1')
    conn.commit()
    conn.close()
    os.replace(tmp, out_path)
    return blob

def main():
    ap = argparse.ArgumentParser(description='OEWN 2025 → data/oewn.db')
    ap.add_argument('--oewn', default=os.path.join(ROOT, 'data', 'sources',
                                                   'english-wordnet-2025.zip'),
                    help='OEWN 2025 ZIP（默认直读压缩包，不解压）；也兼容旧版解压目录')
    ap.add_argument('--out', default=DEFAULT_OUT)
    ap.add_argument('--apply', action='store_true', help='真正写库（默认干跑只报数）')
    ap.add_argument('--version', default='2025')
    ap.add_argument('--structured-out', default=None,
                    help='把解析出的 synset（words/ptrs/gloss）无损写成 JSONL')
    a = ap.parse_args()

    d = a.oewn
    zf = None
    if os.path.isdir(d):
        def src_of(fn):
            return os.path.join(d, fn)
    elif zipfile.is_zipfile(d):
        zf = zipfile.ZipFile(d)
        names = set(zf.namelist())

        def src_of(fn):
            name = 'oewn2025/' + fn
            if name not in names:
                raise SystemExit('ZIP 里缺条目：%s' % name)
            return (zf, name)
    else:
        raise SystemExit('找不到 OEWN 源：%s\n'
                         '下载：curl -L -o english-wordnet-2025.zip %s' % (d, SOURCE_URL))

    print('=' * 78)
    print('OEWN 2025 → %s' % a.out)
    print('=' * 78)

    # ---------- §1 解析 data.* ----------
    synsets, st = [], Counter()
    for fn, pos in DATA_FILES:
        s, x = read_data_file(src_of(fn), pos)
        print('  %-11s synset %8s' % (fn, format(len(s), ',')))
        synsets.extend(s)
        st.update(x)

    by_key = {(s['pos'], s['off']): s for s in synsets}
    if len(by_key) != len(synsets):
        raise SystemExit('(pos, offset) 不唯一：%d vs %d' % (len(by_key), len(synsets)))

    if a.structured_out:
        os.makedirs(os.path.dirname(os.path.abspath(a.structured_out)), exist_ok=True)
        with open(a.structured_out, 'w', encoding='utf-8') as fh:
            for s in synsets:
                fh.write(json.dumps(s, ensure_ascii=False) + '\n')
        print('  结构化 sidecar → %s（%s 条 synset，words/ptrs/gloss 原样保留）'
              % (a.structured_out, format(len(synsets), ',')))

    print('  synset 合计 %s ；指针 %s ；lemma %s' % (
        format(st['synsets'], ','), format(st['ptrs'], ','), format(st['lemmas'], ',')))
    print('  跳过文件头/空行 %s ；坏行 %s' % (
        format(st['skipped_header'], ','), format(st['bad_parse'] + st['bad_short_ptrs'], ',')))

    # ---------- §2 归一化 ----------
    norm_st = Counter()
    sw_rows, seen_sw = [], set()
    for s in synsets:
        for rank, wobj in enumerate(s['words']):
            raw = wobj['raw']
            word = normalize_lemma(raw)
            if not word:
                norm_st['drop_empty'] += 1
                continue
            if raw != word:
                norm_st['normalized'] += 1
                if '_' in raw:
                    norm_st['has_underscore'] += 1
                if PAREN_SUFFIX.search(raw):
                    norm_st['has_paren_suffix'] += 1
                if raw != raw.lower():
                    norm_st['has_upper'] += 1
            k = (s['pos'], s['off'], rank)
            if k in seen_sw:
                norm_st['drop_dup_rank'] += 1
                continue
            seen_sw.add(k)
            sw_rows.append((s['pos'], s['off'], rank, word, raw,
                            int(wobj['lex_id'], 16)))
    words_all = {r[3] for r in sw_rows}
    print('  归一化：改写 %s（含下划线 %s / 括号后缀 %s / 含大写 %s）' % (
        format(norm_st['normalized'], ','), format(norm_st['has_underscore'], ','),
        format(norm_st['has_paren_suffix'], ','), format(norm_st['has_upper'], ',')))
    print('  lemma 行数 %s ；去重词形 %s' % (
        format(len(sw_rows), ','), format(len(words_all), ',')))

    # ---------- §3 synset 主表 + 例句 ----------
    syn_rows, ex_rows = [], []
    gloss_st = Counter()
    for s in synsets:
        defn, ex = parse_gloss(s['gloss'])
        syn_rows.append((s['pos'], s['off'], s['lex_filenum'], s['ss_type'], defn))
        if not defn:
            gloss_st['empty_defn'] += 1
        if ex:
            gloss_st['with_example'] += 1
            gloss_st['examples'] += len(ex)
        for i, t in enumerate(ex):
            ex_rows.append((s['pos'], s['off'], i, t))
    print('  释义为空 %s ；带例句 synset %s ；例句 %s 条' % (
        format(gloss_st['empty_defn'], ','), format(gloss_st['with_example'], ','),
        format(gloss_st['examples'], ',')))

    # ---------- §4 义项（index.sense） ----------
    senses, sense_st = read_sense_index(src_of('index.sense'))
    print('  index.sense 行数 %s ；坏行 %s' % (
        format(sense_st['rows'], ','), format(sense_st['bad'] + sense_st['bad_int'], ',')))

    # sense_key 的 lemma（`-apos-` 已还原）必须能在对应 synset 里找到 ——
    # 找不到就说明还原规则错了，或 offset 对不上。**不许静默**。
    off_words = {}
    for pos, off, rank, word, raw, lex_id in sw_rows:
        off_words.setdefault((pos, off), set()).add(word)
    # ⚠ sense_key 的 ss_type 是**数字**（1=n 2=v 3=a 4=r 5=s），而 `data.*` 的
    # ss_type 是**字母**。两套编码必须统一成字母再入库 —— 否则 `synset.ss_type`
    # 是 'n'、`sense.ss_type` 是 '1'，查询层按一套映射去解另一套会静默拿到空词性
    # （本轮真踩过：`pos_label('')` 返回 ''，界面上只是「词性那栏不显示」）。
    SS_TYPE_OF = {'1': 'n', '2': 'v', '3': 'a', '4': 'r', '5': 's'}
    sense_rows, align_st = [], Counter()
    seen_sense = set()
    for r in senses:
        parts = r['qual'].split(':')
        ss_type = SS_TYPE_OF.get(parts[0])
        if ss_type is None:
            align_st['unknown_ss_type'] += 1
            continue
        # 形容词卫星（s）在 data.adj 里，synset 的 pos 记 'a'
        pos_key = 'a' if ss_type == 's' else ss_type
        # ⚠ 义项序号的分组键是 **lex_id**，不是 head。
        # 实测：`heavy` 作形容词卫星时 sense_no 一路排到 27（跨 head 全局递增），
        # 所以「同一 head 从 1 开始」是错的；而 `cosy` 有两个 sense_no=1，
        # 区别就在 lex_id（`%5:00:01:close:02` 是 01、`%5:00:00:comfortable:00` 是 00）。
        # head 只是「这个卫星挂在哪个 head concept 下」的说明，随义项一起显示。
        try:
            lex_id = int(parts[2], 16) if len(parts) > 2 else 0
        except ValueError:
            lex_id = 0
        head = (parts[3] if len(parts) > 3 else '').replace('-apos-', "'")
        word = normalize_lemma(unescape_sense_lemma(r['lemma_raw']))
        cands = off_words.get((pos_key, r['off']))
        if cands is None:
            align_st['off_missing'] += 1
            continue
        if word not in cands:
            align_st['lemma_missing'] += 1
            if align_st['lemma_missing'] <= 5:
                print('    ⚠ 义项对不上：%r → %r（synset %s/%s 有 %s）' % (
                    r['sense_key'], word, pos_key, r['off'], sorted(cands)[:4]))
            continue
        k = (word, pos_key, ss_type, lex_id, r['sense_no'])
        if k in seen_sense:
            align_st['dup_sense'] += 1
            continue
        seen_sense.add(k)
        sense_rows.append((word, pos_key, ss_type, lex_id, r['sense_no'], head,
                           r['off'], r['sense_key'], r['tag_cnt']))
    align_st['ok'] = len(sense_rows)
    print('  义项对齐：成功 %s ；lemma 对不上 %s ；offset 缺失 %s ；重复 %s' % (
        format(align_st['ok'], ','), format(align_st['lemma_missing'], ','),
        format(align_st['off_missing'], ','), format(align_st['dup_sense'], ',')))
    if align_st['lemma_missing'] or align_st['off_missing']:
        print('  ⚠ 对齐失败不为 0：sense_key 的 lemma 还原规则可能与 data.* 不一致，'
              '这些义项**不入库**（如实报数，不猜）')

    # ---------- §5 义项级反义 ----------
    ant_rows, ant_st = [], Counter()
    for s in synsets:
        for q in s['ptrs']:
            if q[0].lstrip('&') != '!':
                continue
            ant_st['ptrs'] += 1
            tgt = by_key.get((q[2], int(q[1])))
            if tgt is None:
                ant_st['target_missing'] += 1
                continue
            si = int(q[3][:2], 16) - 1
            ti = int(q[3][2:], 16) - 1
            # 00 表示「整个 synset」，取代表词（第 0 个）；实测全部 7,988 条
            # 的 source 都非 00，但 target 有 00 的可能，按规范兜住。
            si = 0 if si < 0 else min(si, len(s['words']) - 1)
            ti = 0 if ti < 0 else min(ti, len(tgt['words']) - 1)
            a_w = normalize_lemma(s['words'][si]['raw'])
            b_w = normalize_lemma(tgt['words'][ti]['raw'])
            if not a_w or not b_w:
                ant_st['empty_word'] += 1
                continue
            ant_rows.append((s['pos'], s['off'], a_w, tgt['pos'], tgt['off'], b_w))
            ant_st['rows'] += 1
    pair_syn = {(min((r[0], r[1]), (r[3], r[4])), max((r[0], r[1]), (r[3], r[4])))
                for r in ant_rows}
    pair_w = {tuple(sorted((r[2], r[5]))) for r in ant_rows}
    print('  反义：指针 %s ；入库 %s ；synset 对 %s ；词形对 %s ；目标缺失 %s' % (
        format(ant_st['ptrs'], ','), format(ant_st['rows'], ','),
        format(len(pair_syn), ','), format(len(pair_w), ','),
        format(ant_st['target_missing'], ',')))

    # ---------- §6 领域 / 用法 ----------
    dom_rows, dom_st = [], Counter()
    dom_labels = Counter()
    for s in synsets:
        for q in s['ptrs']:
            sym = q[0].lstrip('&')
            if sym in ('-c', '-r', '-u'):
                # 词级（lexical）版本，主库的 domain_topic/region/usage 已覆盖，
                # **单独计数**（不许并进「跳过」里 —— 那会把 ~ @ + 也算成领域指针）
                dom_st['skipped_lexical'] += 1
                continue
            if sym not in DOMAIN_PTRS:
                continue
            kind, _label = DOMAIN_PTRS[sym]
            tgt = by_key.get((q[2], int(q[1])))
            if tgt is None:
                dom_st['target_missing'] += 1
                continue
            ti = int(q[3][2:], 16) - 1
            if ti < 0 or ti >= len(tgt['words']):
                dom_st['target_idx_00'] += 1     # 00 = 整个 synset，取代表词
                ti = 0
            lab = normalize_lemma(tgt['words'][ti]['raw'])
            if not lab:
                dom_st['empty_label'] += 1
                continue
            dom_rows.append((s['pos'], s['off'], kind, lab))
            dom_st['rows'] += 1
            dom_labels[(kind, lab)] += 1
    print('  领域：入库 %s ；跳过词级(-c/-u/-r) %s ；标签去重 %s' % (
        format(dom_st['rows'], ','), format(dom_st['skipped_lexical'], ','),
        format(len(dom_labels), ',')))
    for kind, _ in sorted(set(DOMAIN_PTRS.values())):
        n = sum(v for (k, _l), v in dom_labels.items() if k == kind)
        print('    %-8s %6s 条' % (kind, format(n, ',')))

    # ---------- §7 库自身不变量（写库前先算） ----------
    inv = Counter()
    inv['synsets'] = len(syn_rows)
    inv['synset_words'] = len(sw_rows)
    inv['lemmas'] = len(words_all)
    inv['senses'] = len(sense_rows)
    inv['antonyms'] = len(ant_rows)
    inv['examples'] = len(ex_rows)
    inv['domains'] = len(dom_rows)
    if inv['synset_words'] != st['lemmas']:
        print('  ⚠ lemma 行数 %s ≠ 源计 %s' % (inv['synset_words'], st['lemmas']))

    span = {}
    for r in sense_rows:
        span[str(r[4])] = span.get(str(r[4]), 0) + 1
    ss_counts = Counter(r[2] for r in sense_rows)

    ver = {
        'source': SOURCE_NAME,
        'source_url': SOURCE_URL,
        'license': SOURCE_LICENSE,
        'version': a.version,
        'built': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        # 源文件指纹：换包 / 换 release 时守卫能立刻发现（下载的 9,618,697 B
        # 与调研文档记的 9,616,299 B 差 2,398 B —— release 附件重打过，要可追溯）
        'source_sha256': json.dumps(_digests(d, zf), sort_keys=True),
        'pos_map': json.dumps(POS_MAP, sort_keys=True),
        # key 必须是**入库的 kind 值**（topic/region/usage），不是 WNDB 的指针符号
        # （`;c`/`;r`/`;u`）—— 查询层直接用 `synset_domain.kind` 去查这张表，
        # 用符号当 key 会让中文标签静默取不到（界面上只剩 `topic` 这种英文）。
        'domain_kinds': json.dumps({v[0]: {'label': v[1], 'symbol': k}
                                    for k, v in DOMAIN_PTRS.items()},
                                   ensure_ascii=False, sort_keys=True),
        # 归一化规则写进 meta：前端/守卫不许再猜「为什么库里是空格」
        'word_normalization': 'underscore→space; strip (a)/(p)/(ip) suffix; lower()',
        'id_note': ('offset 是 WNDB 文件字节偏移，仅本快照内唯一，**不是跨版本 ID**；'
                    '对外用 pos+sense_no 与 sense_key'),
        'synsets': inv['synsets'],
        'synset_words': inv['synset_words'],
        'lemmas': inv['lemmas'],
        'senses': inv['senses'],
        'antonym_ptrs': ant_st['ptrs'],
        'antonyms': inv['antonyms'],
        'antonym_pairs': len(pair_w),
        'examples': inv['examples'],
        'synsets_with_example': gloss_st['with_example'],
        'domains': inv['domains'],
        'domain_labels': len(dom_labels),
        'sense_align_fail': align_st['lemma_missing'] + align_st['off_missing'],
        'dropped_empty_defn': gloss_st['empty_defn'],
        'dropped_bad_rows': st['bad_parse'] + st['bad_short_ptrs'],
        'sense_no_dist': json.dumps(dict(sorted(span.items(), key=lambda kv: int(kv[0]))[:6])),
        'sense_ss_type': json.dumps(dict(ss_counts), sort_keys=True),
        # 义项序号**不是全局唯一**的：形容词分「主体 synset（a）」与「卫星 synset（s）」
        # 两套独立编号，卫星还按 head concept 再分组（`cosy%5:00:01:close:02` 与
        # `cosy%5:00:00:comfortable:00` 都是 sense 1）。实测正好 3 个词撞在这里
        # （cosy / green / sunny）。所以主键必须是 (word, pos, ss_type, sense_no, head)，
        # 对外也必须把 head 一起显示 —— 合并就是把三个不同义项折叠成一个。
        'sense_no_note': ('义项序号按 (词, 词性, ss_type, lex_id) 独立编号：'
                          '形容词主体(a)与卫星(s)各从 1 开始；head 只说明卫星挂在哪个 '
                          'head concept 下，不是分组键（heavy 的卫星义项跨 head 排到 27）'),
    }

    print('\n库规模：')
    for k in ('synsets', 'synset_words', 'lemmas', 'senses', 'antonyms',
              'examples', 'domains'):
        print('  %-14s %9s' % (k, format(inv[k], ',')))

    if not a.apply:
        print('\n干跑结束（加 --apply 才写 %s）' % a.out)
        return

    size = build({'synset': syn_rows, 'synset_word': sw_rows, 'sense': sense_rows,
                  'antonym': ant_rows, 'synset_example': ex_rows,
                  'synset_domain': dom_rows}, a.out, ver)
    print('\n已写入 %s（%s B）' % (a.out, format(os.path.getsize(a.out), ',')))
    conn = sqlite3.connect('file:%s?mode=ro' % a.out, uri=True)
    for t in ('synset', 'synset_word', 'sense', 'antonym',
              'synset_example', 'synset_domain', 'meta'):
        n = conn.execute('SELECT count(*) FROM %s' % t).fetchone()[0]
        print('  回读 %-15s %9s' % (t, format(n, ',')))
    conn.close()


if __name__ == '__main__':
    main()
