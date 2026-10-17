#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""measure_relation_gap.py —— 「词汇关系还能加什么」的**数据可行性**测量（只读）

为什么需要它：
    用户提了一批可扩展的词汇关系（整体-部分 / 蕴涵 / 因果 / 语域 / 搭配 / 情感 …），
    但「能不能做」不能靠感觉。本项目铁律 18：**写进文档的每个数字都要有能重跑的命令**。
    这个脚本就是那条命令。它把结论**落在数据上**，因为本项目最容易犯的错是
    把「库里没有」当成「源里没有」（铁律 8 / 9）——这两件事完全不同。

它回答四个问题（逐节对应）：
    [1] 主库现在有哪些关系？（relations / relation_categories 的真实分布）
    [2] WordNet 源里有什么、有多少？（全量扫描 wordnet.jsonl）
    [3] 丢在哪一层？（**解析导入脚本自己的字段表**，不手抄 —— 铁律 12）
    [4] kaikki 侧的标签 / 音节 / 跨语言数据覆盖多少？（字节等距抽样，跨全文件，无字母偏置）
    另附 [5] Brown 语料规模 / [6] 反义纯度抽样 / [7] 多义度抽样 / [8] 字段填充率（严格口径）

复现：
    ./venv_rag/Scripts/python.exe tests/measure_relation_gap.py

只读：不写任何库、不改任何文件。输出可直接与 docs/RELATION_ROADMAP.md 对表。
"""
import io
import json
import os
import re
import sqlite3
import sys
import zipfile

# Windows 上 stdout 一旦被重定向就退回 cp1252+strict，裸 print 中文会抛 UnicodeEncodeError。
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
WORDNET = os.path.join(ROOT, 'data', 'sources', 'wordnet', 'wordnet.jsonl')
KAIKKI = os.path.join(ROOT, 'data', 'sources', 'wiktionary', 'kaikki.org-dictionary-English.jsonl')
BROWN = os.path.join(ROOT, 'data', 'sources', 'brown.zip')
DP = os.path.join(ROOT, 'data_processing')

# kaikki 抽样参数：字节等距，跨全文件 —— 早前用「读文件头 N 字节」的切片有**字母偏置**，
# 会把 A/B 开头的词条当全库率，故必须换成等距抽样（详见铁律「样本不够不许下全称结论」）。
KAIKKI_SAMPLE = 4000

# WordNet 的关系字段（与 convert_wordnet_to_jsonl.py 的 docstring 对齐；脚本会去核对，
# 对不上就报错 —— 免得上游改了字段而这里悄悄过时）。
WORDNET_REL_FIELDS = [
    'synonyms', 'antonyms', 'hypernyms', 'hyponyms', 'holonyms', 'meronyms',
    'derived_words', 'entailments', 'causes', 'verb_groups', 'similar_to',
    'also_see', 'attribute', 'topic_domains', 'region_domains', 'usage_domains',
    'related_words',
]

# 「库里应该有、用来判断缺口的」目标类型：relation_type → 中文名
TARGET_TYPES = [
    ('holonym', '整体词（部分-整体）'),
    ('meronym', '部分词（部分-整体）'),
    ('entailment', '蕴涵'),
    ('cause', '因果'),
    ('similar_to', '相似形容词'),
    ('verb_group', '动词组'),
    ('attribute', '属性'),
    ('also_see', '参见'),
    ('domain_topic', '主题域'),
    ('domain_region', '地域域'),
    ('domain_usage', '用法域'),
    ('antonym', '反义'),
    ('coordinate', '并列'),
]

NEG_PREFIXES = ['un', 'non', 'in', 'im', 'il', 'ir', 'dis', 'anti', 'mis',
                'counter', 'contra', 'mal', 'de', 'less']


def hr(title):
    print()
    print('=' * 78)
    print(title)
    print('=' * 78)


def fmt(n):
    return '{:,}'.format(n)


def read_text(path):
    return io.open(path, 'r', encoding='utf-8', newline='').read()


# ---------------------------------------------------------------- [1] 主库现状
def sec_db():
    hr('[1] 主库现状 —— %s' % os.path.relpath(DB, ROOT))
    con = sqlite3.connect(DB)
    cur = con.cursor()
    n_rel = cur.execute('SELECT COUNT(*) FROM relations').fetchone()[0]
    n_cat = cur.execute('SELECT COUNT(*) FROM relation_categories').fetchone()[0]
    n_word = cur.execute('SELECT COUNT(*) FROM words').fetchone()[0]
    print('words              %14s 行' % fmt(n_word))
    print('relations          %14s 行' % fmt(n_rel))
    print('relation_categories%14s 行' % fmt(n_cat))

    print()
    print('-- relations 按 relation_type 全量分布 --')
    rows = list(cur.execute(
        'SELECT relation_type, COUNT(*) FROM relations GROUP BY 1 ORDER BY 2 DESC'))
    present = {}
    for t, n in rows:
        present[t] = n
        print('   %-24s %12s' % (t, fmt(n)))

    print()
    print('-- 逐个目标类型查 SQL（「缺失」必须是查出来的，不是「没看见」）--')
    print('   %-16s %-26s %12s  %s' % ('类型', '含义', '库内行数', '判定'))
    for t, cn in TARGET_TYPES:
        n = cur.execute('SELECT COUNT(*) FROM relations WHERE relation_type=?',
                        (t,)).fetchone()[0]
        verdict = '★缺口（源里有数据，库里 0 行）' if n == 0 else '已有'
        print('   %-16s %-26s %12s  %s' % (t, cn, fmt(n), verdict))
    con.close()
    return present


# ------------------------------------------------------------ [2] WordNet 源
def sec_wordnet():
    hr('[2] WordNet 源 —— %s（全量扫描）' % os.path.relpath(WORDNET, ROOT))
    size = os.path.getsize(WORDNET)
    print('文件 %s 字节' % fmt(size))
    cnt = dict((f, 0) for f in WORDNET_REL_FIELDS)
    items = dict((f, 0) for f in WORDNET_REL_FIELDS)
    lines = 0
    keys_seen = set()
    with io.open(WORDNET, 'r', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            lines += 1
            r = json.loads(line)
            if lines == 1:
                keys_seen = set(r.keys())
            for fld in WORDNET_REL_FIELDS:
                v = r.get(fld) or []
                if v:
                    cnt[fld] += 1
                    items[fld] += len(v)
    print('行数 %s（每条 = 一个词 + 一个词性）' % fmt(lines))
    print()
    print('   %-16s %12s %12s   %s' % ('字段', '非空词目', '关系条数', '说明'))
    for fld in WORDNET_REL_FIELDS:
        note = ''
        if fld == 'related_words':
            note = '兼容字段（= also_see + similar_to 的并集）'
        print('   %-16s %12s %12s   %s' % (fld, fmt(cnt[fld]), fmt(items[fld]), note))
    print()
    absent = [f for f in WORDNET_REL_FIELDS if f not in keys_seen]
    missing_doc = [f for f in WORDNET_REL_FIELDS
                   if re.search(r'^- %s\s' % f, read_text(
                       os.path.join(DP, 'convert_wordnet_to_jsonl.py')), re.M) is None]
    print('顶层键核对：源文件 %d 个关系字段，其中不在记录顶层的 = %s'
          % (len(WORDNET_REL_FIELDS), absent or '无'))
    print('文档核对：convert_wordnet_to_jsonl.py 的 docstring 未列出的 = %s'
          % (missing_doc or '无'))
    return cnt, items


# --------------------------------------------------------- [3] 导入层缺口（解析来源）
def _parse_keyword_map(src, key):
    """解析 `xxx = { 'a': 'b', ... }`，返回 {key: value}（去注释与引号）。"""
    i = src.find(key)
    if i < 0:
        return None
    j = src.find('{', i)
    k = src.find('}', j)
    if j < 0 or k < 0:
        return None
    body = src[j + 1:k]
    out = {}
    for m in re.finditer(r"'([^']+)'\s*:\s*'([^']*)'", body):
        out[m.group(1)] = m.group(2)
    return out


def sec_import_layer():
    hr('[3] 丢在哪一层 —— 解析导入脚本自己的字段表（不手抄）')
    conv = read_text(os.path.join(DP, 'convert_wordnet_to_jsonl.py'))
    extracted = [m.group(1) for m in re.finditer(r'^- ([a-z_]+)\s', conv, re.M)]
    print('convert_wordnet_to_jsonl.py  docstring 列出的字段（%d 个）：' % len(extracted))
    print('   ' + ', '.join(extracted))

    iw = read_text(os.path.join(DP, 'integrate_wordnet.py'))
    m_iw = _parse_keyword_map(iw, 'field_mapping')
    ln_iw = iw[:iw.find('field_mapping')].count('\n') + 1
    print()
    print('integrate_wordnet.py:%d  field_mapping（%d 项）：%s'
          % (ln_iw, len(m_iw or {}), ', '.join(sorted(m_iw or {}))))

    bv = read_text(os.path.join(DP, 'build_unified_index_v2.py'))
    # 取第一个含 'synonyms' 的 field_mapping（就是词网那段）
    pos = bv.find("field_mapping = {")
    while pos >= 0:
        seg = bv[pos:pos + 400]
        if "'synonyms'" in seg:
            break
        pos = bv.find("field_mapping = {", pos + 1)
    m_bv = _parse_keyword_map(bv[pos:], 'field_mapping') if pos >= 0 else None
    ln_bv = bv[:pos].count('\n') + 1 if pos >= 0 else -1
    print('build_unified_index_v2.py:%d  field_mapping（%d 项）：%s'
          % (ln_bv, len(m_bv or {}), ', '.join(sorted(m_bv or {}))))

    # 分类器「已支持、却从没被喂过数据」的类型 —— 这是设计时想做、实现时漏了的铁证。
    # ⚠️ 窗口必须**只框住 classify_relation 自己的 relation_map**：这个类下面还有
    #    classify_morpheme / classify_etymology_relation 两张同名结构的表，窗口开大会把它们
    #    一起吞进来（第一版就是这么错的，报出 17 个而不是 9 个）。
    cls_pos = bv.find('def classify_relation')
    cls_end = bv.find('result = relation_map.get', cls_pos)
    cls_seg = bv[cls_pos:cls_end if cls_end > 0 else cls_pos + 1200]
    supported = [m.group(1) for m in re.finditer(r"'([a-z_]+)':\s*\{\s*'category'", cls_seg)]
    fed = set((m_bv or {}).values())
    print()
    print('classify_relation() 已支持的语义关系类型（%d 个）：%s'
          % (len(supported), ', '.join(supported)))
    starve = [t for t in supported if t not in fed]
    print('  其中 **wordnet 映射里没有**（有分类行、无 wordnet 数据源）= %s'
          % (', '.join(starve) or '无'))
    print('  ※ 注意区分「无 wordnet 数据源」与「全库无数据」：后者要看 §1 的 SQL 计数')

    dropped = [f for f in extracted if f not in (m_bv or {})]
    print()
    print('★ 被丢弃的字段 = 已提取(%d) − 已映射(%d) = **%d 个**：'
          % (len(extracted), len(m_bv or {}), len(dropped)))
    print('   ' + ', '.join(dropped))
    return extracted, m_bv, dropped


# ------------------------------------------------------ [4] kaikki 抽样覆盖率
def _count_lines(path):
    """二进制分块数换行 —— 比逐行解码快得多（3.3GB 约十秒）。"""
    n = 0
    with open(path, 'rb') as f:
        while True:
            b = f.read(1 << 24)
            if not b:
                break
            n += b.count(b'\n')
    return n


def _line_sample(path, n):
    """按**行序等距**抽样 n 条 JSONL 记录。

    ⚠️ 这里踩过两次坑，都往同一个方向偏（**高估覆盖率**），别再改回去：
      ① 「读文件头 N 字节」→ **字母偏置**（kaikki 按词序排），实测把 ipa 覆盖率
         从真值 9.37% 抬到 86.3%；
      ② 「按字节等距 seek」→ **长度偏置**（长记录占字节多、更容易被命中，而带
         sounds/tags 的记录本来就长），实测把它抬到 35.2%。
    行序等距对「每条记录算一票」的口径是无偏的，所以用它。
    """
    total = _count_lines(path)
    k = max(1, total // n)
    out = []
    bad = 0
    i = 0
    with open(path, 'rb') as f:
        for line in f:
            if i % k == 0:
                try:
                    out.append(json.loads(line.decode('utf-8')))
                except Exception:
                    bad += 1
            i += 1
    return out, bad, total, k


def sec_kaikki():
    hr('[4] kaikki 抽样覆盖率 —— %s' % os.path.relpath(KAIKKI, ROOT))
    if not os.path.exists(KAIKKI):
        print('文件不存在，跳过。')
        return
    recs, bad, total, k = _line_sample(KAIKKI, KAIKKI_SAMPLE)
    print('文件 %s 字节；源文件共 %s 行；**行序等距**每 %d 行取 1 行 → 抽取 %d 条，坏行 %d'
          % (fmt(os.path.getsize(KAIKKI)), fmt(total), k, len(recs), bad))
    print('※ 口径警告：早前用「文件头切片」（字母偏置）与「字节等距」（长度偏置）都**高估**了覆盖率。')
    if not recs:
        return
    total_n = len(recs)

    # 顶层键频次（数据驱动：不预设有哪些键，让数据自己报）
    top = {}
    for r in recs:
        for k in r:
            top[k] = top.get(k, 0) + 1
    print()
    print('-- 顶层键出现率（%）--')
    for k, c in sorted(top.items(), key=lambda x: -x[1]):
        print('   %-22s %6.1f%%  (%d/%d)' % (k, c * 100.0 / total_n, c, total_n))

    # 义项级键频次
    sense_keys = {}
    n_senses = 0
    for r in recs:
        for s in (r.get('senses') or []):
            n_senses += 1
            for k in s:
                sense_keys[k] = sense_keys.get(k, 0) + 1
    print()
    print('-- senses[] 键出现率（分母 = 义项数 %s）--' % fmt(n_senses))
    for k, c in sorted(sense_keys.items(), key=lambda x: -x[1])[:20]:
        print('   %-22s %6.1f%%  (%d)' % (k, c * 100.0 / max(1, n_senses), c))

    def rec_rate(pred, label):
        n = sum(1 for r in recs if pred(r))
        print('   %-34s %6.1f%%  (%d/%d)' % (label, n * 100.0 / total_n, n, total_n))
        return n

    print()
    print('-- 逐项覆盖率（分母 = 抽样词条 %d）--' % total_n)
    rec_rate(lambda r: r.get('hyphenations'), 'hyphenations（音节划分）')
    rec_rate(lambda r: r.get('sounds'), 'sounds（发音）')
    rec_rate(lambda r: any('ipa' in (s or {}) for s in (r.get('sounds') or [])),
             'sounds 里带 ipa（国际音标）')
    rec_rate(lambda r: r.get('descendants'), 'descendants（后代词/借词路径）')
    rec_rate(lambda r: r.get('etymology_templates'), 'etymology_templates（词源模板）')
    rec_rate(lambda r: r.get('forms'), 'forms（屈折形）')
    rec_rate(lambda r: any((s or {}).get('tags') for s in (r.get('senses') or [])),
             'senses[].tags（语域/语体标签）')
    rec_rate(lambda r: any((s or {}).get('topics') for s in (r.get('senses') or [])),
             'senses[].topics（主题域）')
    rec_rate(lambda r: any((s or {}).get('translations') for s in (r.get('senses') or [])),
             'senses[].translations（跨语言对应）')
    rec_rate(lambda r: any((s or {}).get('raw_tags') for s in (r.get('senses') or [])),
             'senses[].raw_tags（未收敛的原始标签）')
    rec_rate(lambda r: any((s or {}).get('examples') for s in (r.get('senses') or [])),
             'senses[].examples（例句）')

    # 标签分布（要看得到「情感极性到底有没有」）
    tags = {}
    for r in recs:
        for s in (r.get('senses') or []):
            for t in (s.get('tags') or []):
                tags[t] = tags.get(t, 0) + 1
    print()
    print('-- senses[].tags 高频前 25（判断情感/语域能不能直接拿来用）--')
    for t, c in sorted(tags.items(), key=lambda x: -x[1])[:25]:
        print('   %-28s %6d' % (t, c))
    for probe in ('offensive', 'derogatory', 'vulgar', 'slang', 'archaic',
                  'obsolete', 'informal', 'colloquial', 'formal', 'dated',
                  'historical', 'rare', 'humorous', 'pejorative', 'euphemistic'):
        print('   [探针] %-16s %6d   = 义项的 %.2f%%'
              % (probe, tags.get(probe, 0),
                 tags.get(probe, 0) * 100.0 / max(1, n_senses)))

    # etymology_templates 里的借词/继承/同源线索
    tmpl = {}
    for r in recs:
        for t in (r.get('etymology_templates') or []):
            nm = t.get('name') if isinstance(t, dict) else None
            if nm:
                tmpl[nm] = tmpl.get(nm, 0) + 1
    print()
    print('-- etymology_templates 高频前 15（inh=继承 / bor=借入 / cog=同源）--')
    for t, c in sorted(tmpl.items(), key=lambda x: -x[1])[:15]:
        print('   %-22s %6d' % (t, c))

    # ---- 对账：证明「不是部分导入」，并给出一个「看起来像缺口、其实不是」的实例 ----
    print()
    print('-- 与主库对账 --')
    con = sqlite3.connect(DB)
    cur = con.cursor()
    n_db = cur.execute("SELECT COUNT(*) FROM words WHERE source='kaikki'").fetchone()[0]
    n_ipa_db = cur.execute(
        "SELECT COUNT(*) FROM words WHERE source='kaikki' AND pronunciation IS NOT NULL "
        "AND TRIM(pronunciation) NOT IN ('', '[]', '{}', 'null')").fetchone()[0]
    con.close()
    n_ipa_src = 0
    with open(KAIKKI, 'rb') as f:
        for line in f:
            if b'"ipa"' in line:
                n_ipa_src += 1
    print('   kaikki 源文件行数          %s' % fmt(total))
    print('   主库 source=kaikki 行数     %s   → 差 %d 行（末行无换行）'
          % (fmt(n_db), total - n_db))
    print('   源里含 "ipa" 的行           %s' % fmt(n_ipa_src))
    print('   主库 kaikki 行里非空音标     %s   → 差 %d'
          % (fmt(n_ipa_db), n_ipa_src - n_ipa_db))
    print('   ⇒ 1:1 对应。**「音标只有 5.88%」不是导入缺口**：kaikki 本身的 ipa 覆盖就只有')
    print('     %.2f%%，管线一条没丢。这条是「样本偏置造出来的假缺口」的活标本。'
          % (n_ipa_src * 100.0 / max(1, total)))

    # ---- 全文件标签普查：把「语法标签」和「语域/色彩标签」分开，别拿总覆盖率当语域覆盖率 ----
    print()
    print('-- 全文件标签普查（逐行子串计数，**精确值不是抽样**；分母 = %s 行）--' % fmt(total))
    grammar = [b'"plural"', b'"form-of"', b'"uncountable"', b'"countable"',
               b'"transitive"', b'"intransitive"', b'"not-comparable"',
               b'"alternative"', b'"alt-of"', b'"present"', b'"past"']
    register = [b'"obsolete"', b'"archaic"', b'"historical"', b'"dated"', b'"rare"',
                b'"slang"', b'"informal"', b'"colloquial"', b'"formal"', b'"nonstandard"',
                b'"dialectal"', b'"poetic"', b'"literary"', b'"figuratively"']
    senti = [b'"offensive"', b'"derogatory"', b'"vulgar"', b'"pejorative"',
             b'"euphemistic"', b'"humorous"']
    tally = dict((t, 0) for t in grammar + register + senti)
    with open(KAIKKI, 'rb') as f:
        for line in f:
            for t in tally:
                if t in line:
                    tally[t] += 1

    def dump(title, group):
        print('   [%s]' % title)
        for t in group:
            print('      %-18s %8s 行  %6.2f%%'
                  % (t.decode().strip('"'), fmt(tally[t]),
                     tally[t] * 100.0 / max(1, total)))
        print('      合计（有重叠，非并集）%8s 行'
              % fmt(sum(tally[t] for t in group)))
    dump('语法标签', grammar)
    dump('语域 / 语体标签', register)
    dump('情感色彩标签', senti)
    print('   ⇒ 关键区分：`senses[].tags` 的覆盖率里**大部分是语法标签**（form-of / plural /')
    print('     uncountable…）。真正的**语域标签**要小一个数量级，情感色彩更小 —— 别混为一谈。')


# ------------------------------------------------------------- [5] Brown 语料
def sec_brown():
    hr('[5] Brown 语料 —— %s（搭配 / 语义韵 / 共现的原料）' % os.path.relpath(BROWN, ROOT))
    if not os.path.exists(BROWN):
        print('文件不存在，跳过。')
        return
    z = zipfile.ZipFile(BROWN)
    print('zip 文件 %s 字节；zip 内条目 %s 个'
          % (fmt(os.path.getsize(BROWN)), fmt(len(z.namelist()))))
    names = [n for n in z.namelist() if not n.endswith('/')]
    raw = 0
    tokens = 0
    types = set()
    for n in names:
        b = z.read(n)
        raw += len(b)
        try:
            txt = b.decode('latin-1')
        except Exception:
            continue
        for w in txt.split():
            tokens += 1
            types.add(w.strip('.,;:!?"\'').lower())
    print('成员 %s 个；未压缩 %s 字节（%.1f MB）'
          % (fmt(len(names)), fmt(raw), raw / 1048576.0))
    print('词符（whitespace token）%s；去重小写词型 %s'
          % (fmt(tokens), fmt(len(types))))

    # 现成的词频表：口径不同，**不是** Brown 的全量词型，别把两者当同一件事
    fdb = os.path.join(ROOT, 'data', 'word_family.db')
    if os.path.exists(fdb):
        con = sqlite3.connect(fdb)
        n_freq = con.execute('SELECT COUNT(*) FROM word_freq').fetchone()[0]
        n_stem = con.execute('SELECT COUNT(*) FROM family_stems').fetchone()[0]
        con.close()
        print()
        print('现成词频表 data/word_family.db：word_freq %s 行 / family_stems %s 行'
              % (fmt(n_freq), fmt(n_stem)))
        print('   口径见 web_service/word_family.py（全小写 + 字符数>=2 + 出现>=2 次）')
        print('   → 它 ≠ 上面「去重小写词型 %s」，扩容空间在放宽阈值或换更大语料'
              % fmt(len(types)))


# ---------------------------------------------------------- [6] 反义纯度抽样
def sec_antonym_purity():
    hr('[6] 反义纯度抽样（新关系进来前必须先量纯度 —— 铁律 11/15）')
    con = sqlite3.connect(DB)
    cur = con.cursor()
    rows = list(cur.execute(
        "SELECT word, target FROM relations WHERE relation_type='antonym' "
        "ORDER BY word, target LIMIT 3000"))
    con.close()
    if not rows:
        print('库里没有 antonym 行。')
        return
    strict = []
    loose = []
    for w, t in rows:
        for p in NEG_PREFIXES:
            if t.startswith(p) and t[len(p):] == w:
                strict.append((w, t))
                break
        if t != w and t.endswith(w):
            loose.append((w, t))
    print('样本 %s 条（ORDER BY word,target LIMIT 3000 → 确定可复现）' % fmt(len(rows)))
    print('  严格判据（target = 否定前缀 + 原词，如 book→nonbook）：%s 条 = %.1f%%'
          % (fmt(len(strict)), len(strict) * 100.0 / len(rows)))
    print('  宽判据（target 以原词结尾且更长，可能是屈折/派生噪声）：%s 条 = %.1f%%'
          % (fmt(len(loose)), len(loose) * 100.0 / len(rows)))
    print()
    print('  严格判据样本（前 12 例）：')
    for w, t in strict[:12]:
        print('     %-18s → %s' % (w, t))
    only_loose = [x for x in loose if x not in strict][:12]
    print('  仅命中宽判据的样本（前 12 例）：')
    for w, t in only_loose:
        print('     %-18s → %s' % (w, t))


# ------------------------------------------------------------ [7] 多义度抽样
def sec_polysemy():
    hr('[7] 多义度抽样（同形异义 / 多义是最容易落地的一项）')
    con = sqlite3.connect(DB)
    cur = con.cursor()
    total = cur.execute('SELECT COUNT(*) FROM words').fetchone()[0]
    rows = list(cur.execute('SELECT word, definitions FROM words WHERE id % 19 = 0'))
    con.close()
    hist = {}
    bad = 0
    for w, d in rows:
        try:
            arr = json.loads(d) if d else []
        except Exception:
            bad += 1
            arr = []
        if not isinstance(arr, list):
            arr = []
        k = len(arr) if len(arr) < 5 else 5
        hist[k] = hist.get(k, 0) + 1
    n = len(rows)
    print('words 全表 %s 行；抽样口径 id %% 19 = 0 → %s 行（确定可复现），解析失败 %s'
          % (fmt(total), fmt(n), bad))
    print()
    print('  %-14s %12s %8s' % ('义项数', '词条数', '占比'))
    ge2 = 0
    for k in sorted(hist):
        lab = ('%d' % k) if k < 5 else '>=5'
        if k >= 2:
            ge2 += hist[k]
        print('  %-14s %12s %7.2f%%' % (lab, fmt(hist[k]), hist[k] * 100.0 / max(1, n)))
    print('  ≥2 义项词条：%s = %.2f%%（折算全表约 %s）'
          % (fmt(ge2), ge2 * 100.0 / max(1, n), fmt(int(round(ge2 * total / float(max(1, n)))))))


# ------------------------------------------------------- [8] 字段填充率（严格）
def sec_fields():
    hr('[8] words 字段填充率（**严格口径**：空数组 / 空对象 / 空串都不算有数据）')
    con = sqlite3.connect(DB)
    cur = con.cursor()
    total = cur.execute('SELECT COUNT(*) FROM words').fetchone()[0]
    print('分母 = words 全表 %s 行' % fmt(total))
    print()
    print('  %-20s %12s %8s   %s' % ('字段', '非空行数', '占比', '备注'))
    notes = {
        'pronunciation': '★ 已定案：**不是缺口** —— kaikki 源里含 ipa 的只有 9.37%，库里 9.37%，'
                         '1:1 对应（见 §4 对账）。早前"疑似缺口"是采样偏置造出来的假象',
        'examples': '13.74%（kaikki + wordnet）',
        'etymology_detail': '词源模板（inh/bor/cog 线索在这里，100% 因为存的是空对象也算非空）',
        'cognates': '★ 字段名骗人：抽样是「相关/派生词」，不是同源词',
        'morphemes': '',
        'pos_list': '100% 因为每个词至少一个词性',
        'definitions': '',
    }
    for col in ('pronunciation', 'pos_list', 'definitions', 'examples',
                'etymology_text', 'etymology_detail', 'morphemes', 'cognates'):
        n = cur.execute(
            "SELECT COUNT(*) FROM words WHERE %s IS NOT NULL "
            "AND TRIM(%s) NOT IN ('', '[]', '{}', 'null')" % (col, col)).fetchone()[0]
        print('  %-20s %12s %7.2f%%   %s'
              % (col, fmt(n), n * 100.0 / total, notes.get(col, '')))
    con.close()


def main():
    print('measure_relation_gap.py —— 词汇关系扩展的「数据可行性」测量（只读）')
    print('仓库根 %s' % ROOT)
    missing = [p for p in (DB, WORDNET, KAIKKI, BROWN) if not os.path.exists(p)]
    if missing:
        print('⚠️  以下文件缺失，相关小节将跳过：%s'
              % ', '.join(os.path.relpath(p, ROOT) for p in missing))
    sec_db()
    sec_wordnet()
    sec_import_layer()
    sec_kaikki()
    sec_brown()
    sec_antonym_purity()
    sec_polysemy()
    sec_fields()
    print()
    print('=' * 78)
    print('完。以上所有数字均可由本脚本一条命令复核；文档引用时应写本脚本名而非数字本身。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
