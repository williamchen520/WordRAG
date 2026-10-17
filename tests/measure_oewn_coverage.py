# -*- coding: utf-8 -*-
"""Open English WordNet 2025 与主库的对账（只读）：量「义项级」这件事到底能不能做。

为什么要有它：路线图 §10.4 记着一条「解决不了」的缺陷 —— 主库的反义是**拍平到词级**的
（`buy → cheap`），因为 `relations` 表里没有义项 id。OEWN 是**义项级**的（synset 之间 / lemma 之间），
所以它是候选补丁；但「候选」两个字不算证据，得拿主库逐词对一遍。

口径：
  · OEWN 用官方 WNDB 包（`english-wordnet-2025.zip`，CC-BY 4.0，9,616,299 B）。
  · 反义在 WNDB 里是 `!` 指针，**成对出现两次**（A→B 与 B→A），本脚本除以 2 报**对数**。
  · 例句 = gloss 里带引号的那一段（WNDB 没有独立的例句字段）。
  · 领域关系 = `;c`(topic) / `;r`(region) / `;u`(usage) 指针。
  · 主库侧一律 `select distinct lower(word)`：**是词形，不是条目**。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_oewn_coverage.py \
      --oewn C:/Users/chenwei/AppData/Local/Temp/ecdict_probe/oewn/oewn2025

只读、不建库、不联网。
"""
import argparse
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
DEFAULT_OEWN = os.path.join(ROOT, 'data', 'sources', 'oewn2025')
DATA_FILES = ('data.noun', 'data.verb', 'data.adj', 'data.adv')
POS_OF = {'data.noun': 'n', 'data.verb': 'v', 'data.adj': 'a', 'data.adv': 'r'}
DOMAIN_PTRS = (';c', ';r', ';u')


def hr(title):
    print('\n' + '=' * 78)
    print(title)
    print('=' * 78)


def parse_data(path, pos):
    """逐行解析 WNDB 数据文件，返回 (synsets, 统计)。"""
    syn = []
    st = Counter()
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            if not line[:1].isdigit():
                continue                      # 文件头是许可声明，以两个空格开头
            body, _, gloss = line.partition('|')
            try:
                w_cnt = int(body[14:16], 16)
                toks = body[16:].split()
                words = [toks[i * 2] for i in range(w_cnt)]
                p_cnt = int(toks[2 * w_cnt])
                ptrs = toks[2 * w_cnt + 1: 2 * w_cnt + 1 + p_cnt * 4]
            except (ValueError, IndexError):
                st['坏行'] += 1
                continue
            syms = ptrs[0::4]
            syn.append({
                'off': int(body[:8]),
                'pos': pos,
                'words': words,
                'ptrs': set(syms),
                'ant': syms.count('!'),
                'dom': sum(1 for s in syms if s in DOMAIN_PTRS),
                'ex': gloss.count('"') // 2,
            })
            st['synsets'] += 1
            st['ptrs'] += p_cnt
            st['ant_ptr'] += syms.count('!')
            st['dom_ptr'] += sum(1 for s in syms if s in DOMAIN_PTRS)
            st['ex'] += gloss.count('"') // 2
            if gloss.count('"') >= 2:
                st['synsets_with_ex'] += 1
    return syn, st


def read_index(path):
    """index.<pos>：lemma → 义项数。返回 {word_lower: n_senses}。

    ⚠️ index 文件的每一行**以 lemma 开头**（不像 data.* 以 8 位 offset 开头），
    文件头是 29 行以两个空格起头的许可声明 —— 所以判据必须是「前两个字符是空格就跳过」，
    拿 `line[:1].isdigit()` 过滤会只剩 294 行（V11.36 前刚踩过「判据方向错」的坑）。
    """
    out = {}
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('  ') or not line.strip():
                continue
            parts = line.split()
            if len(parts) < 3:
                continue
            w = parts[0].lower()
            try:
                n = int(parts[2])
            except ValueError:
                continue
            out[w] = out.get(w, 0) + n
    return out


def read_index_offsets(oewn_dir):
    """index.<pos>：lemma → **按义项序号排好**的 synset 偏移列表（用于 §5 的序号对齐）。"""
    out = {}
    for pos in ('noun', 'verb', 'adj', 'adv'):
        p = os.path.join(oewn_dir, 'index.' + pos)
        if not os.path.exists(p):
            continue
        letter = {'noun': 'n', 'verb': 'v', 'adj': 'a', 'adv': 'r'}[pos]
        with open(p, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                if line.startswith('  ') or not line.strip():
                    continue
                t = line.split()
                if len(t) < 5:
                    continue
                try:
                    nsyn, pcnt = int(t[2]), int(t[3])
                    offs = [int(x) for x in t[4 + pcnt + 2: 4 + pcnt + 2 + nsyn]]
                except (ValueError, IndexError):
                    continue
                out[(t[0].lower(), letter)] = offs
    return out


def count_exc(path):
    n = 0
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.strip() and not line.startswith(' '):
                n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--oewn', default=DEFAULT_OEWN)
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--sample', type=int, default=6)
    ap.add_argument('--sentiwordnet', default='',
                    help='可选：SentiWordNet_3.0.0.txt 路径，给了就多跑一节 §5 验 offset 对齐')
    a = ap.parse_args()

    if not os.path.isdir(a.oewn):
        raise SystemExit('找不到 OEWN 目录：%s\n'
                         '先下：curl -L -o oewn.zip https://en-word.net/static/english-wordnet-2025.zip'
                         % a.oewn)
    if not os.path.exists(a.db):
        raise SystemExit('找不到主库：%s' % a.db)

    syn_all, st = [], Counter()
    by_pos = {}
    for fn in DATA_FILES:
        p = os.path.join(a.oewn, fn)
        if not os.path.exists(p):
            raise SystemExit('缺文件：%s（这不像 WNDB 包）' % p)
        syn, s = parse_data(p, POS_OF[fn])
        by_pos[fn] = len(syn)
        syn_all.extend(syn)
        st.update(s)

    lemma = {}
    for pos in ('noun', 'verb', 'adj', 'adv'):
        p = os.path.join(a.oewn, 'index.' + pos)
        if os.path.exists(p):
            for w, n in read_index(p).items():
                lemma[w] = lemma.get(w, 0) + n
    exc = 0
    for pos in ('noun', 'verb', 'adj', 'adv'):
        p = os.path.join(a.oewn, pos + '.exc')
        if os.path.exists(p):
            exc += count_exc(p)

    hr('§1 OEWN 2025 自身画像（WNDB 包，CC-BY 4.0）')
    for fn in DATA_FILES:
        print('%-11s synset %8s' % (fn, format(by_pos[fn], ',')))
    print('synset 合计        %s' % format(st['synsets'], ','))
    print('lemma 词形（index） %s' % format(len(lemma), ','))
    print('指针总数            %s' % format(st['ptrs'], ','))
    print('义项级反义对        %s（`!` 指针 %s 条，成对出现故 ÷2）'
          % (format(st['ant_ptr'] // 2, ','), format(st['ant_ptr'], ',')))
    print('带例句的 synset     %s  = %.2f%%（例句总数 %s）'
          % (format(st['synsets_with_ex'], ','), st['synsets_with_ex'] * 100.0 / st['synsets'],
             format(st['ex'], ',')))
    print('领域指针 ;c/;r/;u   %s 条' % format(st['dom_ptr'], ','))
    print('屈折例外表 *.exc     %s 行' % format(exc, ','))

    # ---------- 主库侧 ----------
    conn = sqlite3.connect('file:%s?mode=ro' % a.db.replace('\\', '/'), uri=True)
    main_words = {r[0] for r in conn.execute('select distinct lower(word) from words')}
    both = main_words & lemma.keys()

    hr('§2 与主库词形对账（字符串精确比对，故为下界）')
    print('主库去重词形        %s' % format(len(main_words), ','))
    print('OEWN lemma 覆盖到    %s  = %.2f%%' % (format(len(both), ','), len(both) * 100.0 / len(main_words)))
    rows = conn.execute(
        "select lower(word) as w, sum(json_array_length(definitions)) as d "
        "from words where json_valid(definitions) group by w order by d desc limit 100000"
    ).fetchall()
    for n in (20000, 50000, 100000):
        head = {r[0] for r in rows[:n]}
        print('前 %-8s 词：OEWN 覆盖 %-8s = %5.2f%%'
              % (format(n, ','), format(len(head & lemma.keys()), ','), len(head & lemma.keys()) * 100.0 / n))

    # ---------- 义项级反义 ----------
    ant_words = set()
    ant_syn = 0
    for s in syn_all:
        if s['ant']:
            ant_syn += 1
            ant_words.update(s['words'])
    cur = conn.execute("select count(*) from relations where relation_type = 'antonym'").fetchone()[0]
    cur_w = conn.execute("select count(distinct lower(word)) from relations "
                         "where relation_type = 'antonym'").fetchone()[0]

    hr('§3 义项级反义：OEWN 能不能替掉主库那套「拍平到词级」的')
    print('OEWN 有反义的 synset %s（占 %.2f%%）' % (format(ant_syn, ','), ant_syn * 100.0 / st['synsets']))
    print('OEWN 涉及的反义词形  %s' % format(len(ant_words), ','))
    print('其中主库也有         %s  = %.2f%%' % (format(len(ant_words & main_words), ','),
                                            len(ant_words & main_words) * 100.0 / len(ant_words)))
    print('主库现状（词级）     relations 反义 %s 行 / %s 个词形' % (format(cur, ','), format(cur_w, ',')))
    print('⚠ 主库行数受「一词多义拍平」影响，不能与 OEWN 的「对数」直接比 —— 单位不同。')
    print('  可比的只有「涉及多少个词形」：OEWN %s vs 主库 %s。' % (format(len(ant_words), ','), format(cur_w, ',')))
    samples = sorted(ant_words & main_words)[:a.sample]
    print('  交集样例           %s' % (samples,))

    hr('§4 其他能补的能力（按主库现状逐条对）')
    print('· 义项级例句       OEWN %s 个 synset 有例句（%.2f%%）—— 主库 examples 现覆盖 13.74%% 的**条目**'
          % (format(st['synsets_with_ex'], ','), st['synsets_with_ex'] * 100.0 / st['synsets']))
    print('· 领域/主题        %s 条 ;c/;r/;u 指针 —— 主库语域/主题现覆盖 9.76%% 的**条目**'
          % format(st['dom_ptr'], ','))
    print('· 屈折例外         %s 行 *.exc（如 geese→goose）—— 主库**没有**屈折表' % format(exc, ','))
    print('· 派生/上下位等    见 §1 指针总数；主库已有 WordNet 的 11 个关系字段（V11.32）')

    hr('结论口径')
    print('· 覆盖率为**下界**：只做字符串精确比对，未做词形归一。')
    print('· OEWN 的价值不在「多覆盖几个词」，在「同一批词有了 synset 编号」—— 义项级的关系、例句、')
    print('  情感极性（SentiWordNet 按 WordNet 3.0 offset 索引）都要靠它当锚点。')

    if a.sentiwordnet and os.path.exists(a.sentiwordnet):
        hr('§5 SentiWordNet 3.0 与 OEWN 的对齐：offset 能不能直接用？（两条路都试）')
        syn_by_off = {(s['pos'], s['off']): set(s['words']) for s in syn_all}
        idx = read_index_offsets(a.oewn)
        pos_of = {'n': 'n', 'v': 'v', 'a': 'a', 's': 'a', 'r': 'r'}
        total = by_off = by_num = oov = 0
        with open(a.sentiwordnet, encoding='utf-8', errors='replace') as f:
            for line in f:
                if line.startswith('#') or not line.strip():
                    continue
                p = line.split('\t')
                if len(p) < 5 or not p[1].strip().isdigit():
                    continue
                pos = pos_of.get(p[0], p[0])
                word, _, num = p[4].split()[0].partition('#')
                word = word.lower()
                total += 1
                if word in syn_by_off.get((pos, int(p[1])), ()):      # 路 A：按 offset
                    by_off += 1
                offs = idx.get((word, pos))                            # 路 B：按义项序号
                if not offs:
                    oov += 1
                    continue
                try:
                    n = int(num)
                except ValueError:
                    continue
                if 1 <= n <= len(offs) and word in syn_by_off.get((pos, offs[n - 1]), ()):
                    by_num += 1
        print('SentiWordNet 行数        %s' % format(total, ','))
        print('路 A 按 offset 直接命中   %s  = %.3f%%  ← **不能用**：WNDB 的 offset 是文件内字节偏移，'
              % (format(by_off, ','), by_off * 100.0 / total))
        print('                                       OEWN 重新排版后数值全变了')
        print('路 B 按义项序号命中       %s  = %.2f%%  ← 可用，但仍有 %s 个 lemma 不在 OEWN（%.2f%%）'
              % (format(by_num, ','), by_num * 100.0 / total, format(oov, ','), oov * 100.0 / total))
        print('⚠ 结论：要接义项级极性，必须走「词 + 义项序号」，且**剩余错位要逐条报数**，')
        print('  不许把没对上的静默当成「中性」（铁律 2 / 10）。')
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
