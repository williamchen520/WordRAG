#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""量「英→中 翻译数据源」到底有什么（回答：库里/原始语料里有没有现成的中英对照）。

三个候选，分别量形态（不是量「表在不在」，铁律 28/42）：

  ① `data/ecdict.db` `entries.translation`  —— 词条级中文释义（ECDICT）
  ② `data/sources/wiktionary/kaikki…jsonl` `translations[]`（lang_code=zh）—— 义项级译词（Wiktionary）
  ③ 主库 `vocabulary.db` 里有没有中文（判据：CJK 字符出现率）

跑法：
    ./venv_rag/Scripts/python.exe tests/measure_translation_sources.py            # ①③ 快，② 慢（3.3 GB）
    ./venv_rag/Scripts/python.exe tests/measure_translation_sources.py --limit 200000   # ② 只抽前 N 行
"""
import argparse
import io
import json
import os
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KAIKKI = os.path.join(ROOT, 'data', 'sources', 'wiktionary', 'kaikki.org-dictionary-English.jsonl')
ECDICT = os.path.join(ROOT, 'data', 'ecdict.db')
MAIN = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

CJK = re.compile(r'[\u4e00-\u9fff]')
# Wiktionary 里「中文」的几种写法：zh 是标准码，cmn 是官话，其余是变体/脚本标记
ZH_CODES = {'zh', 'cmn', 'zh-cn', 'zh-hans', 'zh-tw', 'zh-hant', 'zh-hk', 'wuu', 'yue'}


def ro(path):
    return sqlite3.connect('file:%s?mode=ro' % path, uri=True)


def sec(t):
    print('\n' + '=' * 78)
    print(t)
    print('=' * 78)


# ------------------------------------------------------------------ ① ECDICT
def measure_ecdict():
    sec('① ECDICT `entries.translation`（词条级中文）')
    c = ro(ECDICT)
    total = c.execute('SELECT COUNT(*) FROM entries').fetchone()[0]
    nonempty = c.execute(
        "SELECT COUNT(*) FROM entries WHERE translation IS NOT NULL AND TRIM(translation) <> ''").fetchone()[0]
    has_cjk = c.execute(
        "SELECT COUNT(*) FROM entries WHERE translation GLOB '*[一-龥]*'").fetchone()[0]
    print('   总词条 %d / translation 非空 %d (%.2f%%) / 含中文 %d (%.2f%%)'
          % (total, nonempty, 100.0 * nonempty / total, has_cjk, 100.0 * has_cjk / total))

    # 翻译里是什么形状：换行分隔的多义项？带词性前缀？
    multi = c.execute(
        "SELECT COUNT(*) FROM entries WHERE translation LIKE '%\\n%' ESCAPE '\\'").fetchone()[0]
    print('   translation 含换行（多义项堆在一个字段）：%d (%.2f%%)'
          % (multi, 100.0 * multi / nonempty if nonempty else 0))
    print('   样例（真实行，未经加工）：')
    for w, t in c.execute(
            "SELECT word, translation FROM entries WHERE translation GLOB '*[一-龥]*' "
            "AND length(translation) BETWEEN 12 AND 90 ORDER BY frq_rank LIMIT 6"):
        print('     %-18s %s' % (w, t.replace('\n', ' / ')[:88]))
    # 高频词覆盖（回答「够不够给学习用」）
    for rank_col in ('frq_rank', 'bnc_rank'):
        for n in (10000, 20000, 50000):
            tot = c.execute("SELECT COUNT(*) FROM entries WHERE %s > 0 AND %s <= ?" % (rank_col, rank_col),
                            (n,)).fetchone()[0]
            hit = c.execute("SELECT COUNT(*) FROM entries WHERE %s > 0 AND %s <= ? "
                            "AND translation GLOB '*[一-龥]*'" % (rank_col, rank_col), (n,)).fetchone()[0]
            if tot:
                print('   前 %6d 高频词（按 %s）：有中文 %6d / %6d = %.2f%%'
                      % (n, rank_col, hit, tot, 100.0 * hit / tot))
    c.close()


# ------------------------------------------------- ② kaikki translations[zh]
def measure_kaikki(limit=0):
    sec('② Wiktionary `translations[]` 里 lang_code 属中文的那一支（义项级译词）')
    if not os.path.exists(KAIKKI):
        print('   ⚠️ 文件不存在：%s' % KAIKKI)
        return
    print('   文件 %.2f GB，逐行扫%s …'
          % (os.path.getsize(KAIKKI) / 1e9, ('（只扫前 %d 行）' % limit) if limit else ''))
    t0 = time.time()
    lines = 0
    with_tr = 0
    with_zh = 0
    zh_pairs = 0
    words_with_zh = set()
    samples = []
    pos_cnt = {}
    sense_texts = 0
    with io.open(KAIKKI, encoding='utf-8', errors='replace') as f:
        for line in f:
            lines += 1
            if limit and lines > limit:
                break
            if '"translations"' not in line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            tr = obj.get('translations')
            if not isinstance(tr, list) or not tr:
                continue
            with_tr += 1
            got = [t for t in tr if isinstance(t, dict)
                   and (t.get('code') in ZH_CODES or t.get('lang_code') in ZH_CODES)]
            if not got:
                continue
            with_zh += 1
            word = obj.get('word') or ''
            words_with_zh.add(word)
            zh_pairs += len(got)
            pos = obj.get('pos') or '?'
            pos_cnt[pos] = pos_cnt.get(pos, 0) + 1
            if any(t.get('sense') for t in got):
                sense_texts += 1
            if len(samples) < 8:
                samples.append((word, pos, [t.get('word') for t in got][:4],
                                (got[0].get('sense') or '')[:50]))
    print('   行数 %d / 带 translations 的条目 %d (%.2f%%) / 其中有中文 %d (%.2f%% / 全量 %.2f%%)'
          % (lines, with_tr, 100.0 * with_tr / max(lines, 1), with_zh,
             100.0 * with_zh / max(with_tr, 1), 100.0 * with_zh / max(lines, 1)))
    print('   中文译词条目数（一对一词条×译词）%d，distinct 英文词 %d' % (zh_pairs, len(words_with_zh)))
    print('   其中带 sense 说明的条目 %d（有 sense 才知道这个译词对应哪个义项）' % sense_texts)
    print('   按词性：%s' % dict(sorted(pos_cnt.items(), key=lambda x: -x[1])[:8]))
    print('   样例：')
    for w, p, zs, sense in samples:
        print('     %-20s [%-6s] %s    sense=%r' % (w, p, ' / '.join([x for x in zs if x]), sense))
    print('   耗时 %.1f s' % (time.time() - t0))


# ------------------------------------------------------- ③ 主库有没有中文
def measure_main_db():
    sec('③ 主库 `vocabulary.db` 里有没有中文（CJK 出现率）')
    c = ro(MAIN)
    n = c.execute('SELECT COUNT(*) FROM words').fetchone()[0]
    print('   words 行数 %d；逐列查 CJK：' % n)
    for col in ('word', 'definitions', 'examples', 'etymology_text'):
        hit = c.execute("SELECT COUNT(*) FROM words WHERE %s GLOB '*[一-龥]*'" % col).fetchone()[0]
        print('     %-16s 含中文 %8d (%.3f%%)' % (col, hit, 100.0 * hit / n))
    # 抽样看一条 definitions，确认结构里没有中文键
    raw, = c.execute("SELECT definitions FROM words WHERE word = 'dictionary' LIMIT 1").fetchone()
    try:
        items = json.loads(raw)
        keys = sorted({k for it in items if isinstance(it, dict) for k in it})
        print('   definitions 里的键：%s（没有 zh/translation 类键 = 后端没存中文）' % keys)
    except Exception as e:
        print('   解析失败：%s' % e)
    print('   translations 表：%s'
          % ('有' if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                              "AND name='translations'").fetchone() else '**没有**'))
    c.close()


# ------------------------------------------------- ④ TM 能不能「不靠点击」预灌
def measure_tm_preseed():
    """回答「阶段 2 是不是非得等真实点击数据」。

    TM（翻译记忆）的价值全在**复用**：同一条英文串第二次出现时直接查表、不再调 MT。
    所以关键不是「有没有用户点过」，而是「**高频串够不够集中**」—— 如果前 5,000 条
    去重串就覆盖了三成出现次数，那这张表可以在没有任何流量的情况下先灌满。
    """
    sec('④ TM 预灌可行性：按出现次数排序，前 N 条去重串覆盖多少')
    c = ro(MAIN)
    cnt = {}
    n_defs = 0
    for (raw,) in c.execute('SELECT definitions FROM words'):
        if not raw:
            continue
        try:
            items = json.loads(raw)
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for it in items:
            t = (it.get('text') if isinstance(it, dict) else it)
            if not t:
                continue
            n_defs += 1
            # 归一化只做**无损**的那部分：折叠空白、去首尾空格。
            # 大小写不折叠（`Plural of` 与 `plural of` 在模板层同义，但 MT 输出要用原大小写）。
            k = ' '.join(str(t).split())
            cnt[k] = cnt.get(k, 0) + 1
    c.close()
    uniq = len(cnt)
    print('   释义总数 %d / 去重后 %d（重复率 %.2f%%）'
          % (n_defs, uniq, 100.0 * (1 - uniq / max(n_defs, 1))))
    ordered = sorted(cnt.items(), key=lambda x: -x[1])
    print('   出现次数最多的一条：%r × %d' % (ordered[0][0][:60], ordered[0][1]))
    print('\n   %-10s %-10s %-12s %-8s %s' % ('前 N 条', '覆盖次数', '占全部释义', '累计串数', '≈MT 耗时(0.5 s/条)'))
    cum = 0
    for i, (k, v) in enumerate(ordered, 1):
        cum += v
        if i in (100, 500, 1000, 2000, 5000, 10000, 20000, 50000):
            print('   %-10d %-10d %-12s %-8d %s'
                  % (i, cum, '%.2f%%' % (100.0 * cum / n_defs), i,
                     '%.1f 分钟' % (i * 0.5 / 60)))
    # 反向：只灌 5,000 条，剩下的要多少小时
    cum5k = sum(v for _, v in ordered[:5000])
    rest = uniq - 5000
    print('\n   若预灌前 5,000 条：立刻命中 %.2f%% 的出现次数，TOD 剩 %d 条（全量预翻 ≈ %.0f 小时）'
          % (100.0 * cum5k / n_defs, rest, rest * 0.5 / 3600))
    print('   即：**TM 不必等真实点击** —— 只要接受「先灌高频」，表当场就有用；')
    print('       点击数据的真正作用是把长尾慢慢补上，而不是让表从 0 变 1。')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='kaikki 只扫前 N 行')
    ap.add_argument('--skip-kaikki', action='store_true', help='跳过 3.3 GB 那一节')
    a = ap.parse_args()
    measure_ecdict()
    measure_main_db()
    if not a.skip_kaikki:
        measure_kaikki(a.limit)


if __name__ == '__main__':
    main()
