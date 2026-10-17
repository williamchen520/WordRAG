#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""多义拆分（同形异义）前置测量（只读，不改任何数据）

RELATION_ROADMAP.md 第 3 项「多义拆分」的前置测量。
路线图只写了一句「`definitions` 本就逐义项存，只需在查询/展示层拆」——
这句话有两处需要先量清楚，否则「拆」会拆错：

1. **一行 = 一个「词 + 词性 + 词源组」条目**，不是「一个词」。`bank` 在库里是
   12 行（kaikki 7 行：名词银行 / 动词银行 / 名词河岸 / 动词倾斜 / 名词堆 /
   专名 ×2，wordnet 2 行，etymology_db 1 行，morpholex 1 行）。
   后端 `query_word_metadata()` 把这些行的释义**按行序拍平**成一个列表，
   而前端只显示前 5 条 → 前 5 条几乎一定全部来自**第一个条目**。
2. **词性字符串各源不统一**（kaikki 写 `adj`，wordnet 写 `adjective`）。
   不归一则「按词性分组」会凭空多出一组。

用法：
    python tests/measure_polysemy_gap.py              # 全部 7 节
    python tests/measure_polysemy_gap.py --section 3

设计原则：
- 只读（`mode=ro`）。
- 每个百分比都同时打印**分子/分母**，不给孤零零的百分数。
- **全量**一遍过（2,380,743 行），不抽样 —— 抽样偏差在这个项目上已经吃过亏
  （见 AGENTS.md「等距抽样 ≠ 无偏抽样」）。一遍流式扫描，只保留聚合量，
  不在内存里攒全库（攒 238 万行会被 OOM 杀掉）。
- 拍平逻辑**与后端逐行对齐**：`SELECT * FROM words WHERE word=?` 的行序
  （rowid 升序）+ `if d not in merged` 去重。这里改一处，量出来的就不是
  用户看到的东西了。
"""
import argparse
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

try:  # Windows 下重定向到文件时 locale 是 cp1252，中文/emoji 会抛 UnicodeEncodeError
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

# 前端 index.html 里 `definitionsList.slice(0, 5)` 的那个 5
UI_DEF_LIMIT = 5


def connect():
    if not os.path.exists(DB):
        raise SystemExit('主库不存在：%s' % DB)
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    conn.execute('PRAGMA cache_size=-200000')
    return conn


def pct(n, d):
    return '%d/%d = %.2f%%' % (n, d, (100.0 * n / d) if d else 0.0)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


def _loads(raw, default):
    if not raw:
        return default
    try:
        v = json.loads(raw)
    except Exception:
        return default
    return v if isinstance(v, type(default)) else default


# --------------------------------------------------------------------------
# 一遍流式扫描，把 7 节要的数字全部收集起来
# --------------------------------------------------------------------------
def collect(conn):
    st = {
        'rows': 0,
        'words': 0,
        'src_rows': Counter(),          # 每源行数
        'rows_per_word': Counter(),     # 每个词几行
        'rows_per_word_src': Counter(), # 每个 (词,源) 几行
        'pos_row': Counter(),           # pos_list 里的词性（行级去重前）
        'pos_def': Counter(),           # 释义项里的 pos
        'def_item_types': Counter(),    # dict / str / other
        'def_schema': Counter(),        # 释义项 dict 的键集合（确认只有 pos/text）
        'def_total': 0,                 # 所有释义项
        'def_dup_in_row': 0,            # 同一行内的重复释义项
        'def_dup_across_row': 0,        # 拍平时被跨行去重掉的
        'merged_hist': Counter(),       # 每词拍平后义项数
        'merged_total': 0,
        'multi_entry_words': 0,
        'over_limit': 0,                # 拍平后 > 5 条
        'over_limit_single_entry': 0,   # 且前 5 条全来自同一个条目
        'hidden_entries': 0,            # 前 5 条覆盖不到的条目数（累计）
        'entries_total': 0,
        'etym_empty_rows': 0,
        'zero_def_rows': 0,
        'examples': [],                 # 拍平最严重的样本
    }

    cur = conn.execute(
        'SELECT word, source, pos_list, definitions, etymology_text FROM words '
        'ORDER BY word, id')
    cur_word = None
    entries = []       # [(source, pos_list, [defs...], etym)]

    def flush(word):
        if word is None:
            return
        st['words'] += 1
        st['rows_per_word'][len(entries)] += 1
        if len(entries) > 1:
            st['multi_entry_words'] += 1
        st['entries_total'] += len(entries)
        # 每个 (词,源) 几行 —— 后端 sources 字典会按源覆盖，这里量覆盖规模
        for _s, c in Counter(e[0] for e in entries).items():
            st['rows_per_word_src'][c] += 1

        # 与后端 query_word_metadata() 逐行对齐地拍平
        merged = []
        seen = set()           # 用序列化后的 (pos,text) 做 O(1) 判等
        first_entry_of = []    # merged 下标 → 条目序号
        for ei, (_src, _pos, defs, _etym) in enumerate(entries):
            for d in defs:
                key = _def_key(d)
                if key is None:
                    continue
                if key in seen:
                    st['def_dup_across_row'] += 1
                    continue
                seen.add(key)
                merged.append(d)
                first_entry_of.append(ei)

        n = len(merged)
        st['merged_total'] += n
        st['merged_hist'][n if n < 200 else 200] += 1
        if n > UI_DEF_LIMIT:
            st['over_limit'] += 1
            visible = set(first_entry_of[:UI_DEF_LIMIT])
            if len(visible) == 1:
                st['over_limit_single_entry'] += 1
            for ei in range(len(entries)):
                if ei not in visible:
                    st['hidden_entries'] += 1
            # 记样本：条目多、拍平后义项多、且前 5 条只覆盖一个条目
            if len(visible) == 1 and len(entries) >= 4 and n >= 20:
                st['examples'].append((n, len(entries), word,
                                       len(merged[:UI_DEF_LIMIT])))

    for word, source, pos_list, defs_raw, etym in cur:
        if word != cur_word:
            flush(cur_word)
            cur_word = word
            entries = []
        st['rows'] += 1
        st['src_rows'][source] += 1
        pos_list = _loads(pos_list, [])
        for p in pos_list:
            st['pos_row'][p] += 1
        defs = _loads(defs_raw, [])
        if not defs:
            st['zero_def_rows'] += 1
        if not (etym or '').strip():
            st['etym_empty_rows'] += 1
        keys = set()
        for d in defs:
            st['def_total'] += 1
            if isinstance(d, dict):
                st['def_item_types']['dict'] += 1
                st['def_schema'][','.join(sorted(d.keys()))] += 1
                if d.get('pos'):
                    st['pos_def'][d['pos']] += 1
            elif isinstance(d, str):
                st['def_item_types']['str'] += 1
            else:
                st['def_item_types'][type(d).__name__] += 1
            k = _def_key(d)
            if k is not None:
                if k in keys:
                    st['def_dup_in_row'] += 1
                keys.add(k)
        entries.append((source, pos_list, defs, etym))

    flush(cur_word)
    return st


def _def_key(d):
    """后端 `if d not in merged` 的判等键。

    Python 的 dict `==` 比的是**内容全等**（忽略键序、不比对象身份），
    所以这里也必须按全部键值比，不能只挑 pos/text —— 少比一个键，
    量出来的「去重后条数」就比用户看到的少。
    """
    if isinstance(d, dict):
        try:
            return ('d', tuple(sorted(d.items())))
        except TypeError:  # 值里有不可哈希的东西（本库没有，防御）
            return ('d', json.dumps(d, sort_keys=True, ensure_ascii=False))
    if isinstance(d, str):
        return ('s', d)
    return None


# ------------------------------------------------------------------ 1
def sec_shape(st):
    says('§1 结构：一行到底是「一个词」还是「一个词+词性+词源组」')
    print('words 表行数（条目数）            %d' % st['rows'])
    print('不同词形数                       %d' % st['words'])
    print('平均每个词形几行                 %.2f' % (st['rows'] / st['words']))
    print('\n每个词形有几行：')
    for k in sorted(st['rows_per_word']):
        if k <= 5 or k >= 10:
            print('  %2d 行 -> %8d 个词形' % (k, st['rows_per_word'][k]))
    print('\n每个 (词,源) 有几行（>1 的行会被后端 sources 字典覆盖掉）：')
    for k in sorted(st['rows_per_word_src']):
        if k <= 4 or k >= 10:
            print('  %2d 行 -> %8d 个 (词,源)' % (k, st['rows_per_word_src'][k]))
    print('\n按来源（行数）：')
    for s, n in st['src_rows'].most_common():
        print('  %-14s %8d' % (s, n))
    print('\n释义项总条数                     %d' % st['def_total'])
    print('释义项的形态：%s' % dict(st['def_item_types']))
    print('释义项 dict 的键集合：')
    for k, n in st['def_schema'].most_common(5):
        print('  %-18s %8d' % (k or '(空)', n))
    print('没有任何释义的行                 %s' % pct(st['zero_def_rows'], st['rows']))
    print('词源文本为空的行                 %s' % pct(st['etym_empty_rows'], st['rows']))
    print('\n读法：**一个词形平均 %.1f 行**，多出来的行不是重复 —— 是不同词性'
          % (st['rows'] / st['words']))
    print('和不同词源（`bank` = 银行 / 河岸 / 堆 / 专名）。前端把它们的释义拍平成')
    print('一个列表，等于把「同形异义」这个事实抹掉了。')


# ------------------------------------------------------------------ 2
def sec_merged(st):
    says('§2 拍平后的规模：用户实际面对多少条释义')
    hist = st['merged_hist']
    total = st['words']
    print('拍平后释义总数                   %d' % st['merged_total'])
    print('拍平时被跨行去重掉的             %d' % st['def_dup_across_row'])
    print('同一行内部的重复释义项           %d' % st['def_dup_in_row'])
    for label, lo, hi in (('=0 条', 0, 0), ('1-5 条', 1, 5), ('6-10 条', 6, 10),
                          ('11-20 条', 11, 20), ('21-50 条', 21, 50),
                          ('51+ 条', 51, 199), ('200+ 条（截尾）', 200, 200)):
        n = sum(hist.get(i, 0) for i in range(lo, hi + 1))
        print('  %-16s %9d  %s' % (label, n, pct(n, total)))

    # 分位数（用直方图算，避免存全部）
    def quantile(q):
        target = total * q
        acc = 0
        for k in sorted(hist):
            acc += hist[k]
            if acc >= target:
                return k
        return max(hist) if hist else 0
    print('\n每词拍平后义项数：P50=%d  P90=%d  P99=%d  最大(截尾)=%d'
          % (quantile(.5), quantile(.9), quantile(.99), quantile(1)))
    print('超过 UI 上限 %d 条的词           %s'
          % (UI_DEF_LIMIT, pct(st['over_limit'], total)))
    print('\n读法：一半以上的词只有 1 条释义，问题不在这里；问题在长尾 ——')
    print('%d 个词形的前 %d 条根本装不下它们的义项。' % (st['over_limit'], UI_DEF_LIMIT))


# ------------------------------------------------------------------ 3
def sec_truncation(st):
    says('§3 截断缺陷：前 5 条到底显示的是谁的释义')
    print('超过上限的词形                   %d' % st['over_limit'])
    print('其中「前 5 条全部来自同一个条目」 %s'
          % pct(st['over_limit_single_entry'], st['over_limit']))
    print('被前 5 条完全挡住的（条目×词）   %d 个（总条目 %d，%s）'
          % (st['hidden_entries'], st['entries_total'],
             pct(st['hidden_entries'], st['entries_total'])))
    print('\n举例（按条目数排序，前 12 个）：')
    for n, ne, w, vis in sorted(st['examples'], reverse=True)[:12]:
        print('  %-10s 拍平 %3d 条 / %d 个条目 → 只显示 %d 条，全来自第 1 个条目'
              % (w, n, ne, vis))
    print('\n读法：这不是「释义太多所以截断」，是**截断口径错了**。')
    print('按行序取前 5 条 = 只展示第一个词性/第一个词源组的释义，')
    print('其余词性在界面上**没有任何入口**（只有一句「还有 N 条释义...」）。')


# ------------------------------------------------------------------ 4
def sec_pos(st):
    says('§4 词性字符串：各源各写一套，不归一则分组会凭空多一组')
    print('pos_list 里出现过的词性值（按行数）：')
    for p, n in st['pos_row'].most_common():
        print('  %-12r %8d' % (p, n))
    dup = {'adj': st['pos_row'].get('adjective', 0),
           'adv': st['pos_row'].get('adverb', 0)}
    print('\n同一个词性被写成两种值的规模：')
    for short, long_ in (('adj', 'adjective'), ('adv', 'adverb')):
        print('  %-9s %8d  /  %-11s %8d' % (short, st['pos_row'].get(short, 0),
                                            long_, st['pos_row'].get(long_, 0)))
    print('\n释义项里的 pos 与 pos_list 是否同源：')
    for p, n in st['pos_def'].most_common(8):
        print('  %-12r %8d' % (p, n))
    print('\n读法：`adjective`/`adverb` 只来自 wordnet（kaikki 一律 `adj`/`adv`）。')
    print('按原样分组 → 同一个词会同时出现 `adj` 和 `adjective` 两个分组。')


# ------------------------------------------------------------------ 5
def sec_homograph(st, conn):
    says('§5 同形异义组：同名同词性的多行，到底是不是「同形异义」')
    # ⚠️ 这一节**单独扫一遍**，而且只读 word/source/pos_list/etymology_text
    # （不解析 definitions，67 秒）。上一版把它塞进大扫描里、按「词性」聚合，
    # 把「不同来源各有一行」也算成了同形组 —— 那个 712,214 是错的，
    # 其中 702,556 组只是同一个词被 5 个来源各收了一次。
    cross = 0          # 跨源同词性多行：不同来源，不是同形异义
    same = 0           # 同源同词性多行：真同形组候选
    same_etym = 0      # 其中词源文本能区分开
    sizes = Counter()
    cur_w = None
    rows = []          # [(source, pos_tuple, etym)]

    def flush(word):
        if word is None:
            return 0, 0, 0
        c_cross = c_same = c_etym = 0
        by_all = defaultdict(list)
        by_src = defaultdict(list)
        for src, pos, etym in rows:
            for p in pos:
                by_all[p].append(src)
                by_src[(src, p)].append(etym)
        for p, srcs in by_all.items():
            if len(srcs) > 1 and len(set(srcs)) > 1:
                c_cross += 1
        for _k, etyms in by_src.items():
            if len(etyms) > 1:
                c_same += 1
                sizes[len(etyms)] += 1
                if len({e for e in etyms if e}) > 1:
                    c_etym += 1
        return c_cross, c_same, c_etym

    for word, source, pos_list, etym in conn.execute(
            'SELECT word, source, pos_list, etymology_text FROM words ORDER BY word, id'):
        if word != cur_w:
            if cur_w is not None:
                a, b, c2 = flush(cur_w)
                cross += a
                same += b
                same_etym += c2
            cur_w = word
            rows = []
        rows.append((source, tuple(_loads(pos_list, [])), etym or ''))
    if cur_w is not None:
        a, b, c2 = flush(cur_w)
        cross += a
        same += b
        same_etym += c2

    print('跨源同词性多行（同一词被多源收录）  %d 组' % cross)
    print('同源同词性多行（真同形组候选）      %d 组' % same)
    print('  组大小分布（前 6）：%s' % dict(sorted(sizes.items())[:6]))
    print('其中词源文本能区分开的              %s' % pct(same_etym, same))
    print('\n读法（这条把上一版的结论改掉了）：')
    print('`bank` 的名词确实是 3 组（银行 / 河岸 / 堆），但**只有 35% 的同源同词性组')
    print('词源文本不同** —— 剩下 65% 连词源都区分不开。所以界面上的组标签**不能**')
    print('印词源，只能印「词性 + 序号」，再让下面的释义自己说话。')


# ------------------------------------------------------------------ 6
def sec_consumer(st, conn):
    says('§6 消费链：后端 sources 字典「同源只留最后一行」')
    multi = {k: v for k, v in st['rows_per_word_src'].items() if k > 1}
    pairs = sum(multi.values())
    blocked = sum((k - 1) * v for k, v in multi.items())
    print('(词,源) 组合里有多行的            %d 组' % pairs)
    print('这些组一共挡住了多少行            %d 行' % blocked)
    print('占全部 %d 行的                    %s'
          % (st['rows'], pct(blocked, st['rows'])))
    print('\n读法：`result[\'sources\'][source] = metadata` 是**赋值不是追加**，')
    print('同源第二行开始全部覆盖掉 → `bank` 的 12 行里 sources 只剩 4 行（每源 1 行）。')
    print('前端目前只读 `merged`，所以还没造成可见错误；但任何想按条目展示的改动')
    print('都必须先修这里，否则拆出来的是「每源一行」的假分组。')


# ------------------------------------------------------------------ 7
def sec_samples(conn):
    says('§7 采样：几个典型词，用户现在实际看到什么')
    for w in ('bank', 'set', 'run', 'happy', 'buy'):
        rows = conn.execute(
            'SELECT source, pos_list, definitions FROM words WHERE word=? ORDER BY id',
            (w,)).fetchall()
        merged = []
        seen = set()
        per_entry = []
        for src, pl, defs_raw in rows:
            defs = _loads(defs_raw, [])
            texts = []
            for d in defs:
                k = _def_key(d)
                if k is None or k in seen:
                    continue
                seen.add(k)
                merged.append(d)
                texts.append((d.get('pos', '') if isinstance(d, dict) else '') + ':' +
                             (d.get('text', '') if isinstance(d, dict) else str(d)))
            per_entry.append((src, _loads(pl, []), texts))
        print('\n%s —— %d 行 / 拍平 %d 条' % (w, len(rows), len(merged)))
        for src, pl, texts in per_entry:
            if not texts:
                continue
            print('  [%s %s] %d 条：%s' % (src, ','.join(pl), len(texts),
                                           (texts[0][:70] + '…') if len(texts[0]) > 70 else texts[0]))
        print('  → 界面只显示前 %d 条：' % UI_DEF_LIMIT)
        for i, d in enumerate(merged[:UI_DEF_LIMIT]):
            t = d.get('text', '') if isinstance(d, dict) else str(d)
            print('     %d. %s' % (i + 1, (t[:70] + '…') if len(t) > 70 else t))


SECTIONS = {
    1: lambda st, conn: sec_shape(st),
    2: lambda st, conn: sec_merged(st),
    3: lambda st, conn: sec_truncation(st),
    4: lambda st, conn: sec_pos(st),
    5: sec_homograph,
    6: sec_consumer,
    7: lambda st, conn: sec_samples(conn),
}

# 需要大扫描（解析 definitions）的节
NEEDS_COLLECT = {1, 2, 3, 4}


def main():
    ap = argparse.ArgumentParser(description='多义拆分前置测量（只读）')
    ap.add_argument('--section', type=int, action='append',
                    help='只跑指定节（可重复），不传则全跑')
    ap.add_argument('--no-collect', action='store_true',
                    help='跳过全量扫描（只跑 §5/§6/§7 这类自带查询的节）')
    args = ap.parse_args()

    conn = connect()
    try:
        st = None
        need = set(args.section) if args.section else set(SECTIONS)
        if not args.no_collect and (need & NEEDS_COLLECT):
            print('扫描 words 表（%d 行，一遍过，只留聚合量）…'
                  % conn.execute('SELECT COUNT(*) FROM words').fetchone()[0])
            st = collect(conn)
            print('扫描完成。')
        for k in sorted(need):
            SECTIONS[k](st, conn)
    finally:
        conn.close()
    print('\n完成（本次运行未写入任何数据）。')


if __name__ == '__main__':
    main()
