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
import os
import sqlite3
import sys
import json
import zipfile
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


# ⚠️ `pmi` **不在这里定义了**（V11.45 搬到 `web_service/brown_corpus.py`）：
# 共现网络要在查询时算 PMI，查询层不该依赖 `data_processing/`。
# 这里统一走 `bc.pmi(...)` —— 建库与查询必须是同一个函数，
# 否则「库里的 PMI」和「网络边上的 PMI」会是两个数（铁律 1）。


def target_tag_of(pos_cnt, min_freq=MIN_TARGET_FREQ):
    """**单个语料内部**判断这个词当不当 target：看它**在本语料里的优势词性**。
    返回够格的那个词性，不够格返回 `None`。

    Brown 时代就是这条规则（`freq>=5 且优势词性 ∈ TARGET_POS`），现在把「单个语料」
    这四个字挑明，因为**跨语料取优势词性是错的**：两套标签体系不可直接比。
    实测 OANC 的标注把普通名词大量标成 NNP（`act`：Brown `nn` 209/`vb` 74，
    OANC `np` **1,680**/`nn` 623），一合并，`act` 的优势词性就翻成 `np`，
    于是 `act`/`academy`/`administrator` 这批正经词**凭空失去 target 资格**（282 个）。

    另外两件事（都是量出来的，不是想出来的）：
      · 门槛用的是**这个语料自己**的频次而不是全语料频次。不这样就是让一个语料拿
        零星 3 次出现去投票（实测会让 Brown 侧投出 24,913 票，远超它自己建库时的
        11,282 个 target）；「没见够 5 次的语料不投票」也才对称。
      · ⚠️ **试过、并已否决**的「更宽松」版本：「只要有任一 target 词性出现够 5 次就算」。
        看着宽容，实测在 Brown 上就崩：`a`（23,195 次）因为偶被标成 `nn`（"an A"）
        而够格，一次性灌入 **11,414 行**垃圾（同理 `i` 1,739 行 / `will` 1,384 / `can` 929），
        同时反而丢掉 407 个低频正经词。**「更宽松」不等于「更好」。**
    """
    if sum(pos_cnt.values()) < min_freq:
        return None
    tag, _cnt = pos_cnt.most_common(1)[0]
    return tag if tag in TARGET_POS else None


def collect_sentences(sents_factory, window=WINDOW, verbose=True):
    """单个语料：等价于 `collect_corpora([('corpus', factory)])`。

    留着它是因为 `collect(zip_path)` 这条老调用链路要保证**逐项可复现**
    （Brown 必须还是 `targets 11,282 / rows 149,123`）。
    """
    return collect_corpora([('corpus', sents_factory)], window, verbose)


def collect_corpora(corpora, window=WINDOW, verbose=True):
    """多个语料分别数一套词性，再合成一张共现表。

    `corpora` = `[(名字, 工厂函数)]`。**target 资格由每个语料各投一票**（见
    `target_tag_of` 的注释：跨语料取优势词性会把 `act` 这类词判死）。
    票之间是「或」的关系 —— 于是有一条硬性质：**加语料永远不会减少 target**，
    不像「合并后再算优势词性」那样会凭空丢掉 282 个词。

    共现计数与 PMI 仍用**合并后**的频次（分布就该按整个语料算），
    只有「谁有资格当 target」这一步是分开投票的。
    """
    if verbose:
        print('[1/2] 统计词频与词性（按语料分别记账）...')
    freq = Counter()
    pos_all = {}
    per = [(name, f, {}) for name, f in corpora]
    for name, factory, bag in per:
        for toks in factory():
            for w, t in toks:
                freq[w] += 1
                c = pos_all.get(w)
                if c is None:
                    c = pos_all[w] = Counter()
                c[t] += 1
                pc = bag.get(w)
                if pc is None:
                    pc = bag[w] = Counter()
                pc[t] += 1
    pos_of = {w: c.most_common(1)[0][0] for w, c in pos_all.items()}
    n_tok = sum(freq.values())

    # 投票：任一语料肯它就够格；记录它凭哪个语料的哪个词性够格（写库与报数都要）
    targets = []
    target_pos = {}
    target_src = {}
    for w in sorted(freq, key=lambda w: (-freq[w], w)):
        if len(w) == 1:
            # 单字母（a / I / 句首 I 被标成 np 的残渣）不进 target；
            # 搭配层只收内容词，功能词由词性过滤兜，但 OANC 的 np 标注会漏。
            continue
        for name, _factory, bag in per:
            pc = bag.get(w)
            if not pc:
                continue
            t = target_tag_of(pc)
            if t:
                targets.append(w)
                target_pos[w] = t
                target_src[w] = name
                break
    tid = {w: i for i, w in enumerate(targets)}
    colloc_list = [w for w in sorted(freq, key=lambda w: (-freq[w], w))
                   if len(w) > 1]
    cid = {w: i for i, w in enumerate(colloc_list)}
    # 打包方式：`ti * base + ci`（**不是** `(ti << 16) | ci`）。
    # 16 位打包是 Brown 时期的遗留假设：那时搭配词表 46,695 < 65,536 恰好装得下，
    # 换了 21 万个词形的语料直接把 `assert` 打红 —— 这种「换规模才暴露」的假设最阴。
    # 改成乘加之后宽度只受 Python int 限制，不必再猜上限。
    #
    # ⚠️ **不许拿「这个搭配词只出现 1 次、它肯定凑不出 2 次共现」去裁剪 `colloc_list`** ——
    # 我试过，Brown 少了 72 行。因为共现次数的上界是 `min(fa,fb)×2W` 而不是 `freq[b]`：
    # `af laue af` 里 `laue` 全语料就这一次，但左右各站一个 `af`，count 就是 2。
    base = len(colloc_list) + 1
    if verbose:
        print('      token %s / 词型 %s / 可当搭配词 %s / target %s'
              % (format(n_tok, ','), format(len(freq), ','),
                 format(len(cid), ','), format(len(targets), ',')))

    if verbose:
        print('[2/2] 统计窗口 ±%d 共现（句内）...' % window)
    left = Counter()
    right = Counter()
    def second_pass():
        for _nm, f, _b in per:
            for toks in f():
                yield toks

    for toks in second_pass():
        n = len(toks)
        for i in range(n):
            ti = tid.get(toks[i][0])
            if ti is None:
                continue
            for k in range(1, window + 1):
                if i - k >= 0:
                    ci = cid.get(toks[i - k][0])
                    if ci is not None:
                        left[ti * base + ci] += 1
                if i + k < n:
                    ci = cid.get(toks[i + k][0])
                    if ci is not None:
                        right[ti * base + ci] += 1
    if verbose:
        print('      去重共现对：左 %s / 右 %s'
              % (format(len(left), ','), format(len(right), ',')))
    return dict(freq=freq, pos_of=pos_of, targets=targets, target_pos=target_pos,
                target_src=target_src, corpora=[nm for nm, _f, _b in per],
                colloc_list=colloc_list, left=left, right=right, n_tok=n_tok,
                base=base)


def collect(zip_path=None, window=WINDOW, verbose=True):
    """只扫 Brown —— V11.36 的原入口，语义不变（`--apply` 前的数字必须能复现）。"""
    return collect_sentences(lambda: bc.iter_sentences(zip_path), window, verbose)


def corpora_factory(oanc_zip=None, written_only=False, brown_zip=None,
                    no_brown=False):
    """`[(语料名, 工厂函数)]` —— `collect_corpora` 的输入。

    ⚠️ 拿多个语料「拼成一个句子流」是不够的：那会让 target 资格由**合并后**的优势词性
    决定，而 Brown 与 OANC 是两套标签体系，不可直接比（见 `target_tag_of` 的注释）。
    必须分语料记账、分语料投票。
    """
    out = []
    if not no_brown:
        out.append(('brown', lambda: bc.iter_sentences(brown_zip)))
    if oanc_zip:
        out.append(('oanc', lambda: bc.iter_sentences_oanc(oanc_zip,
                                                           written_only=written_only)))
    if not out:
        raise SystemExit('至少要有一个语料：去掉 --no-brown 或指定 --oanc')
    return out


def build_rows(data, min_count=MIN_COUNT, window=WINDOW):
    """把共现对变成入库行；词性不在允许范围内的直接丢（并报数）。

    `window` 必须与 collect_corpora 用的窗口一致 —— PMI 的分母是
    `n_tok * 2 * window`，用常量 WINDOW 会让 `--window 6` 的库出现
    「count 按 ±6 算、pmi 按 ±4 算」，而 meta.window 又写 6。
    """
    freq, pos_of, targets = data['freq'], data['pos_of'], data['targets']
    colloc_list = data['colloc_list']
    n_tok = data['n_tok']
    base = data['base']
    rows = []
    dropped = Counter()
    for side, pairs in (('L', data['left']), ('R', data['right'])):
        for key, c in pairs.items():
            if c < min_count:
                dropped['count'] += 1
                continue
            a = targets[key // base]
            b = colloc_list[key % base]
            # ⚠️ `pos_of.get(b, '?')` 是不够的：默认值只在**键不存在**时生效，
            # 而 PTB→Brown 的表外标签会让 `pos_of[w]` 真的等于 `None`（Brown 体系里
            # 不存在 DT/PRP/MD 这类词的对应词性）。Brown alone 时一个这样的词都没有，
            # 所以这行在 V11.36 里藏了很久，一换语料就炸在字符串拼接上。
            pb = pos_of.get(b) or '?'
            if pb not in COLLOC_POS:
                dropped['pos:' + pb] += 1
                continue
            rows.append((a, side, b, c, bc.pmi(c, freq[a], freq[b], n_tok, window), pb,
                         freq[b]))
    rows.sort(key=lambda r: (r[0], r[1], -r[3], r[2]))
    return rows, dropped


def write_db(rows, out_path, data, min_count=MIN_COUNT, window=WINDOW,
             corpus_meta=None):
    corpus_meta = dict(corpus_meta or {})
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
            # ⚠️ pos 写的是**使它当上 target 的那个词性**（`target_pos`），不是优势词性。
            # 写成优势词性的话，`act` 这类词的 pos 会是 `np` —— 而 `np` 根本不在
            # TARGET_POS 里，表就自相矛盾了。
            [(w, data['freq'][w], data['target_pos'][w]) for w in data['targets']])
        # 纯 OANC（--no-brown，brown.zip 未下载）时不能去开 brown.zip：
        # corpus_files 改记 OANC 文档篇数；混合/Brown 口径仍记 Brown 语料文件数。
        # 先存 oanc_only —— 下面 meta 里会 pop('corpus')，取过就没了。
        oanc_only = corpus_meta.get('corpus') == 'OANC'
        meta = {
            'built_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'corpus': corpus_meta.pop('corpus'),
            'corpora': '+'.join(corpus_meta.pop('corpora')),
            'corpus_files': str(corpus_meta.get('oanc_documents', '0') if oanc_only
                                else len(bc.corpus_files())),
            'corpus_files_kind': ('oanc_documents' if oanc_only else 'brown_corpus_files'),
            'corpus_tokens': str(data['n_tok']),
            'window': str(window),
            'min_count': str(min_count),
            'min_target_freq': str(MIN_TARGET_FREQ),
            # target 怎么定：**不再看优势词性**（两套标签体系合并会把 `act` 这类词挤出去），
            # 而是「在某一个 target 词性上出现够 min_target_freq 次」。写在 meta 里，
            # 否则守卫将来拿优势词性复算会得出另一个答案。
            'target_rule': 'any-target-pos-with-%d-occurrences' % MIN_TARGET_FREQ,
            'targets': str(len(data['targets'])),
            'rows': str(len(rows)),
        }
        # 语料来源的细节：谁读了多少篇、跳过了几篇、词性从哪套标签转来的。
        # **「跳过」必须落在这里**：一篇 OANC 文档缺 `-hepple.xml` 就读不了，
        # 但少读几篇不能只体现在「行数变少了」里（铁律 2：隐藏必须报数）。
        meta.update(corpus_meta)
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
    ap.add_argument('--oanc', default=os.path.join(ROOT, 'data', 'sources',
                                                   'OANC-1.0.1-UTF8.zip'),
                    help='把 OANC（XCES zip）并进语料；默认就是已下载的 OANC')
    ap.add_argument('--no-brown', action='store_true',
                    help='跳过 Brown（brown.zip 未下载，nltk 支链缺失时用）')
    ap.add_argument('--oanc-written-only', action='store_true',
                    help='只接 written_* 体裁（丢掉 3.2M 词口语转写）')
    ap.add_argument('--structured-out', default=None,
                    help='把 OANC 文档级结构（genre / 配套标注 / 缺件）写成 JSONL')
    a = ap.parse_args()

    corpus_meta = {}
    if a.oanc:
        miss = bc.oanc_missing(a.oanc)
        corpus_meta.update({
            'corpora': (['OANC-1.0.1-UTF8.zip'] if a.no_brown
                        else ['brown.zip', 'OANC-1.0.1-UTF8.zip']),
            'oanc_documents': str(len(bc.oanc_documents(a.oanc))),
            'oanc_missing': str(len(miss)),
            'oanc_mode': 'written-only' if a.oanc_written_only else 'all',
            # 有损转写必须写进 meta —— PTB 里没有 Brown 的 do/be/hv 专属标签，
            # 这层区分在换算时丢掉了（规则 30：不许悄悄过去）
            'tagset': 'brown+ptb2brown',
            'ptb_mapping_lossy': 'VBP->vb（do/have/be 的 Brown 专属标签在 PTB 里无对应）',
        })
        if miss:
            print('  ⚠ OANC 缺标注文件 %d 篇（读了就 `.txt` 没有 `-hepple.xml` 的那几篇）：'
                  % len(miss))
            for n, why in miss[:5]:
                print('     %s  ← 缺 %s' % (n, why))
    else:
        corpus_meta.update({'corpora': ['brown.zip'], 'tagset': 'brown'})
    corpus_meta['corpus'] = ('OANC' if a.no_brown else
                             ('brown.zip+OANC' if a.oanc else 'brown.zip'))

    if a.structured_out and a.oanc and os.path.exists(a.oanc):
        with zipfile.ZipFile(a.oanc) as z:
            names = set(z.namelist())
        docs = bc.oanc_documents(a.oanc)
        os.makedirs(os.path.dirname(os.path.abspath(a.structured_out)), exist_ok=True)
        with open(a.structured_out, 'w', encoding='utf-8') as fh:
            for txt in docs:
                stem = txt[:-len('.txt')]
                fh.write(json.dumps({
                    'txt': txt,
                    'genre': list(bc.oanc_genre_of(txt) or ()),
                    'hepple_xml': stem + '-hepple.xml',
                    'sentence_xml': stem + '-s.xml',
                    'hepple_present': (stem + '-hepple.xml') in names,
                    'sentence_present': (stem + '-s.xml') in names,
                }, ensure_ascii=False) + '\n')
        print('  文档级结构化 sidecar → %s（%s 篇）'
              % (a.structured_out, format(len(docs), ',')))

    factory = corpora_factory(a.oanc, a.oanc_written_only, a.zip,
                              no_brown=a.no_brown)
    data = collect_corpora(factory, a.window)
    rows, dropped = build_rows(data, a.min_count, a.window)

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
    # 新口径的副作用要报到明处：**主导用法不是 target 词性**的那些词
    weak = sorted(w for w in data['targets']
                  if data['pos_of'][w] not in TARGET_POS)
    if weak:
        print('  其中 %d 个 target 的**主导词性并不是 target 词性**（靠次要用法够格）：%s'
              % (len(weak), ', '.join(weak[:8])))

    if not a.apply:
        print('\n[干跑] 没有写任何文件。加 --apply 才写 %s' % a.out)
        return 0

    write_db(rows, a.out, data, a.min_count, a.window, corpus_meta)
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
