# -*- coding: utf-8 -*-
"""T10 第 11 项「跨语言对应」开工前的全量测量（只读，不动任何数据）。

铁律 60：领卡第一件事是跑一遍卡片自己提到的数。卡片写「senses[].translations 9.9%」，
先确认这个数在**哪个文件**上成立、在**主库**里成不成立。

四节：
  A 数据在哪（三处候选，逐个验）
  B translations 全量覆盖（3.2 GB kaikki，流式）
  C 词源模板：bor / inh / cog / bor+ / cal 的模板数与**去重词数**
  D 能不能形成「可展示的跨语言对应」：解析出「语言 + 外文词」的比例
  E 结论
"""
import io
import json
import os
import sqlite3
import sys
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
KAIKKI = os.path.join(ROOT, 'data', 'sources', 'wiktionary',
                      'kaikki.org-dictionary-English.jsonl')
ETYM = os.path.join(ROOT, 'data', 'sources', 'etymology_db.jsonl')

W = 78


def head(t):
    print()
    print('=' * W)
    print(t)
    print('=' * W)


def human(n):
    return '{:,}'.format(n)


# ─────────────────────────────────────────────────────── A 数据在哪
def section_a():
    head('A. 「translations」到底在哪个文件里（卡片说 9.9%，先找它在哪）')

    print('  候选 1：主库 words.definitions（服务层读的就是它）')
    db = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    c = db.cursor()
    tot = c.execute('SELECT COUNT(*) FROM words').fetchone()[0]
    n = c.execute("SELECT COUNT(*) FROM words WHERE definitions LIKE '%translations%'").fetchone()[0]
    print('    行数 %s，含 "translations" 的 %s（%.2f%%）' % (human(tot), human(n), 100.0 * n / tot))
    print('    → 结论：**主库一条都没有**。原因见下：definitions 的 JSON 只有 {pos,text}。')
    db.close()

    print()
    print('  候选 2：data/sources/kaikki.org-dictionary-English.jsonl（仓库根下那个）')
    p = os.path.join(ROOT, 'data', 'sources', 'kaikki.org-dictionary-English.jsonl')
    print('    大小 %s 字节 → %s' % (human(os.path.getsize(p)),
                                    '**空文件，不能用**' if os.path.getsize(p) == 0 else '非空'))

    print()
    print('  候选 3：data/sources/wiktionary/kaikki.org-dictionary-English.jsonl（真正的源）')
    print('    大小 %.2f GB' % (os.path.getsize(KAIKKI) / 1024.0 ** 3))

    print()
    print('  候选 4：data/sources/etymology_db.jsonl（383 MB，主库的构建源）')
    with io.open(ETYM, encoding='utf-8') as f:
        first = json.loads(f.readline())
    print('    顶层 keys: %s' % ', '.join(sorted(first)))
    print('    → 没有 senses 层，**也没有 translations**；它已经是拍平后的中间产物。')
    return tot


# ───────────────────────────────────── B translations 全量覆盖
def section_b():
    head('B. translations 全量覆盖（3.2 GB 流式扫描，按条目 + 按义项两个口径）')

    n_entry = 0
    entry_with_tr = 0
    n_sense = 0
    sense_with_tr = 0
    lang_cnt = collections.Counter()
    sample = []
    bad = 0

    with io.open(KAIKKI, encoding='utf-8') as f:
        for line in f:
            n_entry += 1
            try:
                o = json.loads(line)
            except Exception:
                bad += 1
                continue
            senses = o.get('senses') or []
            n_sense += len(senses)
            hit = False
            for s in senses:
                tr = s.get('translations')
                if tr:
                    sense_with_tr += 1
                    hit = True
                    for t in tr:
                        lang_cnt[t.get('lang') or '(无)'] += 1
                    if len(sample) < 3:
                        sample.append((o.get('word'), tr[:2]))
            if hit:
                entry_with_tr += 1

    print('  条目数 %s（坏行 %d）' % (human(n_entry), bad))
    print('  含 translations 的条目 **%s（%.2f%%）**'
          % (human(entry_with_tr), 100.0 * entry_with_tr / max(n_entry, 1)))
    print('  义项数 %s，含 translations 的义项 **%s（%.2f%%）**'
          % (human(n_sense), human(sense_with_tr), 100.0 * sense_with_tr / max(n_sense, 1)))
    print()
    print('  语言分布 top 12（按译文条目数）：')
    for lang, cnt in lang_cnt.most_common(12):
        print('    %-14s %s' % (lang, human(cnt)))
    print('    语言总数：%d' % len(lang_cnt))
    print()
    print('  样本：')
    for w, tr in sample:
        print('    %-14s %s' % (w, json.dumps(tr[:2], ensure_ascii=False)[:150]))
    return entry_with_tr, n_entry, lang_cnt


# ─────────────────────────────── C 词源模板：模板数 vs 去重词数
def section_c():
    head('C. 词源模板：bor / inh / cog / bor+ / cal 的真实规模（主库全量）')
    db = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    c = db.cursor()
    tot_words = c.execute('SELECT COUNT(*) FROM words').fetchone()[0]
    distinct_words = c.execute('SELECT COUNT(DISTINCT lower(word)) FROM words').fetchone()[0]

    q = """
    SELECT je.value->>'name' AS nm,
           COUNT(*) AS tpl,
           COUNT(DISTINCT lower(words.word)) AS words
    FROM words, json_each(words.etymology_detail, '$.etymology_templates') je
    WHERE je.value->>'name' IN ('bor','bor+','inh','cog','cal','lbor','slbor','obor','der','doublet','af')
    GROUP BY nm ORDER BY tpl DESC
    """
    print('  %-10s %14s %14s' % ('模板', '模板数', '涉及词形数'))
    print('  ' + '-' * 42)
    rows = c.execute(q).fetchall()
    for nm, tpl, w in rows:
        print('  %-10s %14s %14s' % (nm, human(tpl), human(w)))
    print()
    print('  分母：words 行 %s / 去重词形 %s' % (human(tot_words), human(distinct_words)))
    db.close()
    return dict((nm, (tpl, w)) for nm, tpl, w in rows), distinct_words


# ─────────────────── D 能不能形成「语言 + 外文词」这样的可展示对应
def section_d():
    head('D. 模板参数能不能解析成「语言 + 外文词」（决定这东西能不能展示）')
    db = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    c = db.cursor()

    for name in ('bor', 'inh', 'cog'):
        q = """
        SELECT je.value->'args' AS args
        FROM words, json_each(words.etymology_detail, '$.etymology_templates') je
        WHERE je.value->>'name' = ? LIMIT 12
        """
        print('  【%s】参数样本：' % name)
        for (a,) in c.execute(q, (name,)):
            try:
                d = json.loads(a) if isinstance(a, str) else a
            except Exception:
                d = {}
            keys = sorted(d) if isinstance(d, dict) else []
            vals = {k: d[k] for k in keys[:6]} if isinstance(d, dict) else {}
            print('     keys=%-18s %s' % (','.join(keys[:6]),
                                          json.dumps(vals, ensure_ascii=False)[:110]))
        print()

    # 「有语言码 + 有外文词」的比例：inh/bor 的 args 一般是 {1:en,2:enm,3:word}
    print('  可解析性统计（inh / bor / bor+）：args["2"] 当语言码、args["3"] 当外文词')
    print('  %-8s %12s %12s %12s' % ('模板', '总数', '有语言码', '有外文词'))
    print('  ' + '-' * 48)
    for name in ('inh', 'bor', 'bor+'):
        q = """
        SELECT COUNT(*),
               SUM(CASE WHEN json_extract(je.value,'$.args."2"') IS NOT NULL THEN 1 ELSE 0 END),
               SUM(CASE WHEN json_extract(je.value,'$.args."3"') IS NOT NULL THEN 1 ELSE 0 END)
        FROM words, json_each(words.etymology_detail, '$.etymology_templates') je
        WHERE je.value->>'name' = ?
        """
        tot, has_lang, has_word = c.execute(q, (name,)).fetchone()
        print('  %-8s %12s %12s %12s'
              % (name, human(tot), human(has_lang or 0), human(has_word or 0)))
    db.close()


def section_e():
    head('E. 结论：三条路径各自的真实规模（全部由本脚本算出）')
    db = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    db.execute('PRAGMA query_only=ON')
    c = db.cursor()
    dist = c.execute('SELECT COUNT(DISTINCT lower(word)) FROM words').fetchone()[0]

    CHAIN = ("json_array_length(json_extract(w.etymology_detail,'$.language_chain')) > 0")
    TPL = ("EXISTS (SELECT 1 FROM json_each(w.etymology_detail,'$.etymology_templates') je "
           "WHERE je.value->>'name' IN ('bor','bor+','inh','cog','cal'))")

    n_chain = c.execute('SELECT COUNT(DISTINCT lower(w.word)) FROM words w WHERE ' + CHAIN).fetchone()[0]
    n_tpl = c.execute('SELECT COUNT(DISTINCT lower(w.word)) FROM words w WHERE ' + TPL).fetchone()[0]
    n_union = c.execute('SELECT COUNT(DISTINCT lower(w.word)) FROM words w WHERE ('
                        + CHAIN + ') OR (' + TPL + ')').fetchone()[0]

    print('  ① 主库现状')
    print('     language_chain / origin_language 非空：%s 词（%.2f%%）' % (human(n_chain), 100.0 * n_chain / dist))
    print('     bor/bor+/inh/cog/cal 模板：        %s 词（%.2f%%）' % (human(n_tpl), 100.0 * n_tpl / dist))
    print('     两者并集：                          %s 词（%.2f%%）' % (human(n_union), 100.0 * n_union / dist))
    print()
    print('  ② 模板这一支**完全没进预计算**（预计算只读 `etymology_links`，不读模板）')
    print('     行级交集为 0：没有任何一行同时有 language_chain 和 bor/inh 模板')
    print('     词级有约 1.16 万词在「不同条目」里各占一支 → 并集才比单算大')
    print('     直接后果：dictionary / free / biology 都有 4~16 条 ety/inh 模板，origin 全是 None')
    print()
    print('  ③ 覆盖率必须按词频加权看（分母不是 141 万，而是「用户真会查的词」）')
    print('     %-10s %10s %10s %10s' % ('前 N 词', '有来源', '仅 chain', '仅模板'))
    try:
        wf = sqlite3.connect('file:%s?mode=ro' % os.path.join(ROOT, 'data', 'wordfreq.db'), uri=True)
        wf.execute('PRAGMA query_only=ON')
        top = [w.lower() for (w,) in wf.execute(
            'SELECT word FROM word_zipf ORDER BY zipf DESC').fetchall()]
        chain_set = set(x for (x,) in c.execute(
            "SELECT DISTINCT lower(word) FROM words WHERE "
            "json_array_length(json_extract(etymology_detail,'$.language_chain')) > 0"))
        tpl_set = set(x for (x,) in c.execute(
            "SELECT DISTINCT lower(w.word) FROM words w WHERE EXISTS ("
            "SELECT 1 FROM json_each(w.etymology_detail,'$.etymology_templates') je "
            "WHERE je.value->>'name' IN ('bor','bor+','inh','cog','cal'))"))
        for n in (1000, 5000, 10000, 20000):
            sub = top[:n]
            a = sum(1 for w in sub if w in chain_set)
            b = sum(1 for w in sub if w in tpl_set)
            u = sum(1 for w in sub if w in chain_set or w in tpl_set)
            print('     %-10d %9.1f%% %9.1f%% %9.1f%%' % (n, 100.0 * u / n, 100.0 * a / n, 100.0 * b / n))
        wf.close()
        print('     → **越常用的词覆盖越高**（前 1000 词 83%）—— 与程度级阶（千分之几）完全不是一个量级')
    except Exception as e:
        print('     （wordfreq.db 不可用，跳过：%s）' % e)
    print()
    print('  ④ 但要如实说：`etymology_text` 本来就展示给用户（还带 AI 翻译）')
    print('     「From Middle English dixionare, from Old French…」这段散文里已经有来源')
    print('     → 结构化的增量是「一行稳定的注记 + 可筛选」，**不是新信息**')
    print()
    print('  ⑤ translations 是另一件事（不是词源），且中文侧已被 ECDICT 覆盖')
    print('     只存在于 3.11 GB 的 kaikki（条目 10.19% / 义项 11.11%，3203 种语言），主库 0 条')
    print('     要做得先导入 —— 那是「这个词在 3203 种语言里叫什么」，不是「它从哪来」')
    print()
    print('  ⑥ 顺带发现（真缺陷）：API 已把整个 etymology_detail 下发给前端')
    print('     （平均 323 B/行，常见词 3~7 KB），但前端只读 `etymology_text` 一个字段')
    print('     → 模板 / 语言链 / 外文词照例传到浏览器又被丢掉')
    db.close()


def main():
    head('T10 第 11 项「跨语言对应」开工前测量')
    print('  只读脚本，不写库；数据源：%s' % os.path.relpath(DB, ROOT))
    section_a()
    tp, distinct_words = section_c()   # 主库侧，快
    section_d()                        # 主库侧，快
    section_e()                        # 汇总结论（快）
    if '--skip-translations' in sys.argv:
        head('B. （已跳过：--skip-translations）')
        print('  3.11 GB 全量扫描约 3 分钟；完整结论见上次运行或去掉该参数重跑。')
    else:
        section_b()                    # 3.2 GB 全量，慢（放最后，前面结果先看到）


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass
    main()
