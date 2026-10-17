# -*- coding: utf-8 -*-
"""外部数据源「能不能补上」的对账（只读）：候选清单不能凭印象，得拿主库逐词对一遍。

为什么要有它：`docs/EXTERNAL_DATA_SOURCES.md` 里每个「覆盖率」数字都必须能被一条命令复现。
本脚本只量 **ECDICT**（`skywind3000/ECDICT`，MIT，76 万词条基础版）——
选它先量，是因为它同时提供**音标 / 中文释义 / 屈折变化 / BNC+COCA 词频排名 / 考试标签**，
正好对上主库已经量出来的四个缺口（音标 5.88%、例句 13.74%、无语义极性、词频靠 1961 年 Brown）。

口径（每一条都写在输出里，别凭记忆改）：
  · 主库「词形」= `select distinct lower(word) from words`。**不是**条目数（`words` 一行是「词+词性+词源组」）。
  · ECDICT「词形」= `word` 列 `lower()`。**含多词条目**（`'tween decks`），不做分词。
  · 两边只做**字符串精确比对**，不做词形归一 —— 所以本脚本给出的覆盖率是**下界**。
  · 「主库缺音标」= 该词形在所有条目里**没有一条** `pronunciation` 是非空 JSON 数组。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_external_coverage.py \
      --ecdict C:/Users/chenwei/AppData/Local/Temp/ecdict_probe/ecdict.csv

不改任何文件、不建库、不联网（数据文件要先自己下）。
"""
import argparse
import csv
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
DEFAULT_FAMILY = os.path.join(ROOT, 'data', 'word_family.db')
DEFAULT_ECDICT = os.path.join(ROOT, 'data', 'sources', 'ecdict.csv')
CORE_RE = re.compile(r'^[a-z]+$')

# ECDICT 列顺序（13 列，见其 README「数据格式」一节）
COL = ('word', 'phonetic', 'definition', 'translation', 'pos', 'collins',
       'oxford', 'tag', 'bnc', 'frq', 'exchange', 'detail', 'audio')

F_PHON, F_TRANS, F_EXCH, F_BNC, F_FRQ, F_TAG = 1, 2, 4, 8, 16, 32


def hr(title):
    print('\n' + '=' * 78)
    print(title)
    print('=' * 78)


def read_ecdict(path):
    """返回 (word_lower -> 位掩码, word_lower -> exchange 原始串, 统计, 表头)。

    只保留掩码与 exchange 串，不保留整行，省内存。
    ⚠️ exchange 必须在**这一遍**就收下来：§5 若按词回头再扫 66 MB 的 CSV，
    就是「循环里跑全表查询」（AGENTS §6 第 6 条），77 万次扫描等于跑不完。
    """
    mask = {}
    exch = {}
    stat = Counter()
    seen_rows = 0
    with open(path, 'r', encoding='utf-8', newline='') as f:
        rd = csv.reader(f)
        header = next(rd)
        if tuple(header[:13]) != COL:
            raise SystemExit('ECDICT 表头与预期不符：%r' % (header,))
        for row in rd:
            seen_rows += 1
            if len(row) < 11:
                stat['坏行（列数不足）'] += 1
                continue
            w = (row[0] or '').strip().lower()
            if not w:
                stat['空词形'] += 1
                continue
            m = mask.get(w, 0)
            if row[1].strip():
                m |= F_PHON
            if row[3].strip():
                m |= F_TRANS
            if row[10].strip():
                m |= F_EXCH
                exch[w] = row[10]
            try:
                if int((row[8] or '0').strip() or 0) > 0:
                    m |= F_BNC
            except ValueError:
                stat['bnc 非整数'] += 1
            try:
                if int((row[9] or '0').strip() or 0) > 0:
                    m |= F_FRQ
            except ValueError:
                stat['frq 非整数'] += 1
            if row[7].strip():
                m |= F_TAG
            mask[w] = m
            stat['行数'] += 1
    stat['seen_rows'] = seen_rows
    return mask, exch, stat, header


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ecdict', default=DEFAULT_ECDICT)
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--family', default=DEFAULT_FAMILY)
    ap.add_argument('--sample', type=int, default=6, help='每个缺口打印几个样例')
    a = ap.parse_args()

    if not os.path.exists(a.ecdict):
        raise SystemExit('找不到 ECDICT 数据：%s\n'
                         '先下：curl -L -o data/sources/ecdict.csv '
                         'https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv'
                         % a.ecdict)
    for p in (a.db, a.family):
        if not os.path.exists(p):
            raise SystemExit('找不到库：%s' % p)

    # ---------- 语料侧 ----------
    mask, exch, stat, header = read_ecdict(a.ecdict)
    n_word = len(mask)

    hr('§1 ECDICT 自身画像（口径：word 列 lower() 去重；含多词条目）')
    print('原始行数            %s' % format(stat['行数'], ','))
    print('坏行 / 空词形       %d / %d' % (stat['坏行（列数不足）'], stat['空词形']))
    print('去重词形            %s' % format(n_word, ','))
    n_phrase = sum(1 for w in mask if ' ' in w)
    print('其中含空格（词组）  %s（%.2f%%）' % (format(n_phrase, ','), n_phrase * 100.0 / n_word))
    print('列顺序核对          %s' % ('✓ 与 README 一致' if tuple(header[:13]) == COL else '✗ 不一致'))
    for label, bit in (('phonetic 音标', F_PHON), ('translation 中文释义', F_TRANS),
                       ('exchange 屈折变化', F_EXCH), ('tag 考试标签', F_TAG),
                       ('bnc 排名', F_BNC), ('frq 当代排名', F_FRQ)):
        n = sum(1 for m in mask.values() if m & bit)
        print('%-22s%s  %5.2f%%' % (label, format(n, ',').rjust(10), n * 100.0 / n_word))

    # ---------- 主库侧 ----------
    conn = sqlite3.connect('file:%s?mode=ro' % a.db.replace('\\', '/'), uri=True)
    main_words = {r[0] for r in conn.execute('select distinct lower(word) from words')}
    ipa_words = {r[0] for r in conn.execute(
        "select distinct lower(word) from words "
        "where pronunciation is not null and json_valid(pronunciation) "
        "and json_array_length(pronunciation) > 0")}
    n_rows = conn.execute('select count(*) from words').fetchone()[0]

    hr('§2 与主库词形对账（字符串精确比对，故为下界）')
    print('主库条目数          %s（一行 = 词 + 词性 + 词源组，不是「一个词」）' % format(n_rows, ','))
    print('主库去重词形        %s' % format(len(main_words), ','))
    both = main_words & mask.keys()
    print('交集（两边都有）    %s  = 主库的 %.2f%%' % (format(len(both), ','), len(both) * 100.0 / len(main_words)))
    print('只在主库            %s  = 主库的 %.2f%%' % (format(len(main_words - mask.keys()), ','),
                                                (len(main_words) - len(both)) * 100.0 / len(main_words)))
    print('只在 ECDICT         %s' % format(len(mask.keys() - main_words), ','))
    miss = sorted(main_words - mask.keys())[:a.sample]
    print('  只在主库的样例    %s' % (miss,))

    # 分母里混着大量**不是英文单词**的东西（标点、带引号的短语、外来词、拼写残留）。
    # 拿它们算覆盖率会把结论压低好几倍 —— 所以必须再按「纯字母单词形」量一遍。
    core = {w for w in main_words if CORE_RE.match(w)}
    core_both = core & mask.keys()
    core_noidx = core - ipa_words
    core_fill = {w for w in core_noidx if mask.get(w, 0) & F_PHON}
    hr('§2b 口径订正：把分母换成「纯字母单词形」（^[a-z]+$，排除标点/词组/带数字外来词）')
    print('纯字母单词形        %s  = 主库去重词形的 %.2f%%' % (format(len(core), ','), len(core) * 100.0 / len(main_words)))
    print('ECDICT 覆盖到        %s  = 纯字母词的 %.2f%%' % (format(len(core_both), ','), len(core_both) * 100.0 / len(core)))
    print('ECDICT 单词（无空格）%s' % format(sum(1 for w in mask if ' ' not in w), ','))
    print('纯字母词缺音标       %s  = 纯字母词的 %.2f%%' % (format(len(core_noidx), ','), len(core_noidx) * 100.0 / len(core)))
    print('  ECDICT 能补        %s  = 该缺口的 %.2f%%' % (format(len(core_fill), ','), len(core_fill) * 100.0 / max(1, len(core_noidx))))
    print('  补完仍缺           %s  = 纯字母词的 %.2f%%' % (format(len(core_noidx) - len(core_fill), ','),
                                                  (len(core_noidx) - len(core_fill)) * 100.0 / len(core)))
    print('  只在主库的样例      %s' % (sorted(core - mask.keys())[:a.sample],))

    # 覆盖率低不等于没用：只在主库的那 100 多万词形里混着大量边缘条目（`aaaai` 这种）。
    # 真正决定体验的是「用户会去查的词」，取一个可复现的代理：按义项总数排序的前 N 个词。
    hr('§2c 换一个分母：按义项总数排序的前 N 个词（近似「用户真会查的词」）')
    rows = conn.execute(
        "select lower(word) as w, sum(json_array_length(definitions)) as d "
        "from words where json_valid(definitions) group by w order by d desc limit 100000"
    ).fetchall()
    for n in (20000, 50000, 100000):
        head = {r[0] for r in rows[:n]}
        hit = head & mask.keys()
        print('前 %-8s 词：ECDICT 覆盖 %-8s = %5.2f%%  | 其中有中文 %5.2f%%  有音标 %5.2f%%  有词频排名 %5.2f%%'
              % (format(n, ','), format(len(hit), ','), len(hit) * 100.0 / len(head),
                 len({w for w in hit if mask[w] & F_TRANS}) * 100.0 / len(head),
                 len({w for w in hit if mask[w] & F_PHON}) * 100.0 / len(head),
                 len({w for w in hit if mask[w] & (F_BNC | F_FRQ)}) * 100.0 / len(head)))

    hr('§3 音标缺口：ECDICT 能补多少（主库现状 139,948 行 / 5.88%）')
    no_ipa = main_words - ipa_words
    fillable = {w for w in no_ipa if mask.get(w, 0) & F_PHON}
    print('主库缺音标词形      %s  = 主库的 %.2f%%' % (format(len(no_ipa), ','), len(no_ipa) * 100.0 / len(main_words)))
    print('其中 ECDICT 有音标  %s  = 缺口的 %.2f%%' % (format(len(fillable), ','), len(fillable) * 100.0 / max(1, len(no_ipa))))
    print('补完后仍缺          %s  = 主库的 %.2f%%' % (format(len(no_ipa) - len(fillable), ','),
                                                (len(no_ipa) - len(fillable)) * 100.0 / len(main_words)))
    print('  样例（将被补上）  %s' % (sorted(fillable)[:a.sample],))

    hr('§4 词频缺口：ECDICT 的排名能覆盖到多少（现词频源 Brown 1961）')
    fam = sqlite3.connect('file:%s?mode=ro' % a.family.replace('\\', '/'), uri=True)
    try:
        freq = {r[0] for r in fam.execute('select word from word_freq')}
    except sqlite3.OperationalError as e:
        raise SystemExit('word_freq 表读不到（%s）—— 空库不当作 0 覆盖' % e)
    print('现 word_freq 词形    %s  = 主库的 %.2f%%' % (format(len(freq), ','), len(freq & main_words) * 100.0 / len(main_words)))
    with_bnc = {w for w in main_words if mask.get(w, 0) & F_BNC}
    with_frq = {w for w in main_words if mask.get(w, 0) & F_FRQ}
    with_either = with_bnc | with_frq
    print('ECDICT 有 bnc 排名   %s  = 主库的 %.2f%%' % (format(len(with_bnc), ','), len(with_bnc) * 100.0 / len(main_words)))
    print('ECDICT 有 frq 排名   %s  = 主库的 %.2f%%' % (format(len(with_frq), ','), len(with_frq) * 100.0 / len(main_words)))
    print('两者至少有一个       %s  = 主库的 %.2f%%' % (format(len(with_either), ','), len(with_either) * 100.0 / len(main_words)))
    print('两源并集             %s  = 主库的 %.2f%%' % (format(len((with_either | freq) & main_words), ','),
                                                len((with_either | freq) & main_words) * 100.0 / len(main_words)))
    print('⚠ 口径警告：`bnc`/`frq` 是**排名**（越小越常见），`word_freq` 是**频次**。')
    print('  两者不能直接比较大小，接进来必须单独建一列 rank，不许冒充 count（否则重演 V11.36 那类事故）。')

    hr('§5 屈折变化：exchange 能给出多少条 (原形 → 变形) 边')
    # ⚠️ 这里**直接复用** `data_processing/build_ecdict.py` 的实现（单一实现铁律）：
    #    本脚本第一版自己另写了一份，把 `0:`/`1:` 当成边、还把 `pd`/`s3` 整串当类型码，
    #    量出 196,391 条 —— 真值 81,177。（`0:`/`1:` 是元数据，`1:` 是拼接串）
    sys.path.insert(0, os.path.join(ROOT, 'data_processing'))
    import build_ecdict as be      # noqa: E402
    fwd, bwd, est = be.edges_from_exchange(exch)
    edges, gone = be.dedupe_edges(fwd, bwd, set(mask))
    per_code = Counter(k for _lm, _fm, k in edges)
    n_exch = len(exch)
    print('带 exchange 的词形   %s  = %.2f%%' % (format(n_exch, ','), n_exch * 100.0 / n_word))
    print('原形侧 / 变形侧       %s / %s' % (format(len(fwd), ','), format(len(bwd), ',')))
    print('两侧重复             %s  = 两侧合计的 %.2f%%'
          % (format(gone['两侧重复'], ','),
             gone['两侧重复'] * 100.0 / max(1, len(fwd) + len(bwd))))
    print('**去重后边数**       %s（这才是能入库的条数）' % format(gone['去重后'], ','))
    print('复合类型码           %s 条（`pd`/`s3`/`3s`/`s3d`/`ip`，必须按字符拆）'
          % format(est.get('复合类型码', 0), ','))
    print('原形指针不存在       %s 个（保留入库并报数，不静默丢）' % format(gone['dangling'], ','))
    for c, n in per_code.most_common():
        print('   %-2s %-12s %s' % (c, be.ec.INFLECTION_KINDS.get(c, '?'), format(n, ',')))

    hr('§6 中文释义与考试标签：主库能覆盖到多少')
    n_trans = sum(1 for w in both if mask[w] & F_TRANS)
    print('交集里有中文释义     %s  = 交集的 %.2f%%' % (format(n_trans, ','), n_trans * 100.0 / max(1, len(both))))
    n_tag = sum(1 for w in both if mask[w] & F_TAG)
    print('交集里有考试标签     %s  = 交集的 %.2f%%' % (format(n_tag, ','), n_tag * 100.0 / max(1, len(both))))
    tag_cnt = Counter()
    with open(a.ecdict, 'r', encoding='utf-8', newline='') as f:
        rd = csv.reader(f)
        next(rd)
        for row in rd:
            if len(row) > 7 and row[0].strip().lower() in both:
                for t in row[7].split():
                    tag_cnt[t] += 1
    print('标签分布（交集内）   %s' % (', '.join('%s=%s' % (k, format(v, ',')) for k, v in tag_cnt.most_common(10)),))

    hr('结论口径')
    print('· 以上所有百分比都是**下界**：只做字符串精确比对，没有做词形归一/单复数合并。')
    print('· 「主库去重词形」%s 是分母。文档里引用任何覆盖率都必须同时写分母。' % format(len(main_words), ','))
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
