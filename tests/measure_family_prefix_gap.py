# -*- coding: utf-8 -*-
"""词族「前缀缺口」测量（V11.30 前置分析，只读，不改任何数据）。

## 为什么有这个脚本

T3 卡上留了一条没关的口子：`export` / `support` 查不出 `port` 这一族。
实测根因**不是数据脏，也不是排序问题**（T3 卡原先记的「数据缺口」不准）：

    export  → 主库只有词源 target `exportare` → stem_of() = `export`   ✗ 归不出 port
    support → 主库只有 target `supportō`/`supporten` → 归出 `support`    ✗
    import  → target 里含 `portō`                        → 归出 `port`    ✓
    report  → target 里含 `portāre`                       → 归出 `port`    ✓

即：**词源链里只给了「带前缀的拉丁形态」**（`exportare` = ex+portare、
`supportō` = sub+portare），没有裸词根形态，所以剥不出 `port`。

## 两种口径（`--mode`）—— 差别全在「怎么判断剥完剩下的东西是真词根」

- `strip`（**已被否掉**）：只要「剩下的词干」是语料里已有的合法词根、且**字面出现在词里**就接。
  宽口径（56 前缀）实测**噪音太大**：新增 **43,619 对 / 影响 36,689 词（9.20%）** ——
  接上的头号「词根」竟是 `mun` +768（例词 `autoimmune` / `anticommunism`），
  还有把 `counter*` 全吸走的 `unter` +754、`tomy` +321，**纯字母巧合**。
  加守卫后（starved-only + alpha-only + root-min=20）仍有 `adespota→spot`、
  `africa→ric`、`acadia→cad` 这类**「词根只是碰巧出现在词里某处」**的误接。
  **结论：字母层面的前缀剥离不可用。**
  （对照：`chain` 口径是 33,189 对 / 29,746 词 = 7.46%，仍远大于真正落库的 5,145 对。）

⚠️ 本脚本的数字随**索引状态**变化：`chain` 的候选数与库无关，但 `strip` 与末段
   「去重后净新增」都要读 `family_stems` —— 索引重建后再跑会变小（边已经进库了）。
   上面那组数字对应 `python web_service/word_family.py --build` 建出的索引（确定性、可重建）。

- `chain`（**当前推荐**）：剥掉前缀后剩下的形态，必须**本身就是语料里某个词的词源 target**
  （`exportare` 剥 `ex` → `portare`，而 `portare` 正是 `report` 的 target）。
  这是**数据驱动**的信号，比字符串巧合强得多，也和 `stem_of()` 的「剥屈折后缀」思路一致：
  我们不是在猜前缀，而是在问「语料自己有没有承认这个形态」。

## 口径细目（`chain` 模式）

- **候选** = 对某个 target，剥一个候选前缀，剩下的 normalized 形态 `r`；
  要求 `r` 长度 >= 4、且 `r` 出现在**全量 target 形态集合**里（第一遍扫描建）。
- **接上的词根** = `stem_of(r)`，并要求 `1 <= size <= MAX_ROOT_FAMILY`、不在 `AFFIX_STEMS`、
  **字面出现在该词里**（与 `get_family()` 同一条过滤）。
- **不发明新词根**：只会把词接到语料里**已经存在**的词根上（守铁律 #9）。

## 用法

    ./venv_rag/Scripts/python.exe tests/measure_family_prefix_gap.py --mode chain
    ./venv_rag/Scripts/python.exe tests/measure_family_prefix_gap.py --mode chain --samples
    ./venv_rag/Scripts/python.exe tests/measure_family_prefix_gap.py --mode strip   # 对照（已知不可用）
"""
import argparse
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
import word_family as wf          # noqa: E402

FAMILY_DB = os.path.join(ROOT, 'data', 'word_family.db')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

# 拉丁/罗曼前缀候选。⚠️ 这是**测量用的宽口径**，不是最终写进代码的表 ——
# 最终保留哪些由本脚本产出的「每个前缀的样例」来定。
CANDIDATE_PREFIXES = (
    'ex', 'ef', 'ec',
    'in', 'im', 'il', 'ir',
    're', 'de', 'dis', 'di',
    'sub', 'sup', 'sus', 'suc', 'suf', 'sug', 'sum', 'sur',
    'trans', 'tra',
    'pre', 'prae', 'pro', 'per',
    'ad', 'ac', 'af', 'ag', 'al', 'ap', 'ar', 'as', 'at',
    'com', 'con', 'col', 'cor', 'co',
    'ob', 'oc', 'of', 'op',
    'inter', 'intro', 'contra', 'circum', 'extra', 'post', 'ante', 'retro',
    'se', 'ab', 'abs', 'ambi', 'circu',
)
# 长的优先，避免 'co' 抢在 'com'/'con' 前面把 'com...' 剥错
CANDIDATE_PREFIXES = tuple(sorted(CANDIDATE_PREFIXES, key=len, reverse=True))

# 「前缀形体」全集（**含同化形**）：用来做反向守卫 ——
# 剥出来的词根**不许本身是前缀**（否则 `expert` 会接上 `per`(699)、`trans*` 接上 `trans`）。
# 这不是「停用词表」，而是「这些串本身是前缀，不能同时充当词根」这一句事实。
PREFIX_LIKE = frozenset(CANDIDATE_PREFIXES) | frozenset((
    'sup', 'sus', 'suc', 'suf', 'sug',
    'im', 'il', 'ir',
    'com', 'col', 'cor',
    'ef', 'ag', 'af', 'ap', 'ar', 'as', 'at', 'al', 'an', 'em', 'en',
    'sub', 'ob', 'oc', 'op', 'of', 'per', 'pro', 'pre', 'post', 'ante',
    'intro', 'retro', 'contra', 'circum', 'circu', 'extra', 'ambi',
))


def _ro(path):
    return sqlite3.connect('file:%s?mode=ro' % path.replace('\\', '/'), uri=True)


def stem_sizes(conn):
    return {r['stem']: r['n'] for r in
            conn.execute('SELECT stem, COUNT(*) AS n FROM family_stems GROUP BY stem')}


def is_legit_root(stem, sizes):
    n = sizes.get(stem, 0)
    return 0 < n <= wf.MAX_ROOT_FAMILY and stem not in wf.AFFIX_STEMS


def strip_variants(target):
    """`strip` 口径：原样词干 + 各前缀剥出的词干。"""
    s = wf.normalize(target)
    base = wf.stem_of(target)
    out, seen = [], {base}
    for p in CANDIDATE_PREFIXES:
        if len(s) <= len(p) + wf._MIN_KEEP or not s.startswith(p):
            continue
        st = wf.stem_of(s[len(p):])
        if st and st not in seen:
            seen.add(st)
            out.append((p, st))
    return base, out


def chain_variants(target, forms, form_min=1):
    """`chain` 口径：剩下的形态必须**本身是语料的 target**，且出现次数 >= form_min。

    form_min 是**「这个形态是不是真的基形」**的判据：真拉丁基形（portare / adaptare）
    会被很多词的词源链引用，而字母巧合撞出来的形态（aspota / achean）通常只出现一两次。
    """
    s = wf.normalize(target)
    base = wf.stem_of(target)
    out, seen = [], {base}
    for p in CANDIDATE_PREFIXES:
        if len(s) <= len(p) or not s.startswith(p):
            continue
        r = s[len(p):]
        if len(r) < wf._MIN_STEM or forms.get(r, 0) < form_min:
            continue
        st = wf.stem_of(r)
        if st and st not in seen:
            seen.add(st)
            out.append((p, st))
    return base, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=('strip', 'chain'), default='chain')
    ap.add_argument('--samples', action='store_true')
    ap.add_argument('--limit', type=int, default=40)
    ap.add_argument('--root-min', type=int, default=1)
    ap.add_argument('--starved-only', action='store_true')
    ap.add_argument('--alpha-only', action='store_true')
    ap.add_argument('--align', action='store_true',
                    help='正字法对齐：词根必须**正好从被剥前缀的位置开始**'
                         '（export 剥 ex 后 port 就在开头）')
    ap.add_argument('--form-min', type=int, default=1,
                    help='剥出的形态至少要作为 target 出现过几次（真基形判据）')
    ap.add_argument('--prefixes', default='',
                    help='逗号分隔，覆盖候选前缀表（用于按证据裁剪）')
    args = ap.parse_args()

    global CANDIDATE_PREFIXES
    if args.prefixes:
        CANDIDATE_PREFIXES = tuple(sorted(
            [p.strip() for p in args.prefixes.split(',') if p.strip()],
            key=len, reverse=True))

    fconn = _ro(FAMILY_DB)
    fconn.row_factory = sqlite3.Row
    sizes = stem_sizes(fconn)

    mconn = _ro(MAIN_DB)
    mconn.row_factory = sqlite3.Row

    forms = None
    if args.mode == 'chain':
        forms = {}
        for (t,) in mconn.execute(
                "SELECT target FROM relations WHERE relation_type='etymology_relation'"):
            f = wf.normalize(t)
            if len(f) >= wf._MIN_STEM:
                forms[f] = forms.get(f, 0) + 1
        print('=== target 形态词典（chain 口径的地基）===')
        print('  不同 target 形态数 : %d' % len(forms))
        print('  出现 >= %d 次的形态 : %d' % (args.form_min,
              sum(1 for v in forms.values() if v >= args.form_min)))
        print()

    print('=== 语料现状 ===')
    print('  family_stems 里不同词干 : %d' % len(sizes))
    print('  其中合法词根            : %d' % sum(1 for s in sizes if is_legit_root(s, sizes)))
    print('  本轮口径: mode=%s root-min=%d starved-only=%s alpha-only=%s'
          % (args.mode, args.root_min, args.starved_only, args.alpha_only))
    print()

    added, per_prefix, words_seen, words_affected = [], {}, set(), set()
    cur = mconn.execute(
        "SELECT word, target FROM relations WHERE relation_type='etymology_relation'")
    var = (strip_variants if args.mode == 'strip'
           else (lambda t: chain_variants(t, forms, args.form_min)))
    while True:
        chunk = cur.fetchmany(50000)
        if not chunk:
            break
        for r in chunk:
            w = (r['word'] or '').strip().lower()
            if not w or ' ' in w or '-' in w:
                continue
            if args.alpha_only and not w.isalpha():
                continue
            words_seen.add(w)
            base, vs = var(r['target'])
            if args.starved_only and is_legit_root(base, sizes) and sizes[base] >= 20:
                continue
            for p, st in vs:
                if st in PREFIX_LIKE:            # 词根不许本身是前缀形体
                    continue
                if not is_legit_root(st, sizes) or st not in w:
                    continue
                if sizes[st] < args.root_min:
                    continue
                if args.align and not (w.startswith(p) and w[len(p):].startswith(st)):
                    continue
                added.append((w, st, base, p))
                words_affected.add(w)
                per_prefix[p] = per_prefix.get(p, 0) + 1

    print('=== 前缀归一后能多接上的连接 ===')
    print('  扫描到有词源的词      : %d' % len(words_seen))
    print('  会新增 (词, 词根) 对  : %d' % len(added))
    print('  受影响的词            : %d （占 %.2f%%）'
          % (len(words_affected), 100.0 * len(words_affected) / max(1, len(words_seen))))

    # 与「建索引实测增量」对齐口径：第一遍已经存在的边会被 UNIQUE 索引 IGNORE 掉，
    # 所以**真实新增 = 上面这个数 - 重复边**。不去重就解释不了 6.5k vs 5.1k 的差。
    uniq = set((st, w) for w, st, base, p in added)
    stem_set = set(st for st, _ in uniq)
    have = set()
    for s in stem_set:
        for r in fconn.execute('SELECT word FROM family_stems WHERE stem = ?', (s,)):
            have.add((s, r['word']))
    dup = sum(1 for k in uniq if k in have)
    print('  去重后预计真实新增    : %d （其中 %d 对是第一遍已有的边，会被忽略）'
          % (len(uniq) - dup, dup))
    print()

    print('=== 每个前缀贡献多少 ===')
    for p, n in sorted(per_prefix.items(), key=lambda kv: -kv[1]):
        print('  %-8s %5d' % (p, n))
    print()

    ex_of = {}
    for w, st, base, p in added:
        ex_of.setdefault(p, [])
        if len(ex_of[p]) < 4 and ('%s→%s' % (w, st)) not in ex_of[p]:
            ex_of[p].append('%s→%s' % (w, st))
    print('=== 每个前缀的样例（Top 25，用来判断真归一 vs 字母巧合）===')
    for p, n in sorted(per_prefix.items(), key=lambda kv: -kv[1])[:25]:
        print('  %-7s %5d   %s' % (p, n, '  '.join(ex_of.get(p, []))))
    print()

    print('=== 被接上的词根 Top 20 ===')
    gain = {}
    for w, st, base, p in added:
        gain.setdefault(st, set()).add(w)
    for st, ws in sorted(gain.items(), key=lambda kv: -len(kv[1]))[:20]:
        print('  %-10s +%-5d 现有 size=%d 例: %s'
              % (st, len(ws), sizes.get(st, 0), ', '.join(sorted(ws)[:8])))
    print()

    print('=== 目标词核查（T3 那条口子）===')
    for w in ('export', 'support', 'import', 'report', 'transport', 'expect',
              'expert', 'important', 'consist', 'describe', 'inspect', 'protect'):
        rows = mconn.execute(
            "SELECT target FROM relations WHERE word=? AND relation_type='etymology_relation'",
            (w,)).fetchall()
        base, vs, seen = None, [], set()
        for r in rows:
            b, v = var(r['target'])
            if base is None:
                base = b
            for p, st in v:
                if is_legit_root(st, sizes) and st in w and st not in seen:
                    seen.add(st)
                    vs.append('%s(剥%s,%d)' % (st, p, sizes[st]))
        print('  %-10s base=%-16s 可接词根=%s' % (w, base, ', '.join(vs) or '—'))
    print()

    if args.samples:
        import random
        random.seed(1130)
        print('=== 抽样：新增连接（--limit %d）===' % args.limit)
        for w, st, base, p in random.sample(added, min(args.limit, len(added))):
            print('  %-18s -> %-10s (剥 %-7s; 原词干 %s)' % (w, st, p, base or '—'))

    mconn.close()
    fconn.close()


if __name__ == '__main__':
    main()
