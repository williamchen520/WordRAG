#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""美式读音库（CMUdict，V11.41）守卫

为什么要有这个守卫：**转写错了不会报错，只会显示一个像模像样的错音标** ——
`/dˈɪkʃənˌɛɹi/` 和 `/ˈdɪkʃəˌnɛɹi/` 差一个符号位置，用户看不出来，但它是错的。
所以「有数据」不算通过，必须钉住三件事：**音素表完整（69 种）**、
**重音落在音节首而不是元音上**、**源里的注释词没有混进音素里**。

  正向：`dictionary` = `/ˈdɪkʃəˌnɛɹi/`（不是 `/dˈɪk.../`）；`about` = `/əˈbaʊt/`；
        `computer` = `/kəmˈpjutɚ/`（pj 是音节首）；`singer` = `/ˈsɪŋɚ/`（ŋ 不做音节首）；
        `the` 三套 / `read` 两套**全都在**（多读音不许裁剪）。
  反向：`schedule` 必须是**美式** `/ˈskɛdʒʊl/`，不许出现英式 `ʃ`；
        响应里**不许出现任何 ARPAbet token**（`IH1` / `DH` / `ER0`）；
        `arpabet` 字段不许出现在接口里；
        主库 / `ecdict.db` 不许出现 `pron` 表（一个概念一套存储）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_cmudict.py     # 6 节

设计原则与前几个守卫一致：
- 表结构 / 计数 / 说明文字**从真库读**，不手抄；
- 不变量用**独立 SQL + 独立正则**复算，不复用 `us_pron.ipa_of()` 做校验；
- 判据用**外部英语事实**当锚（`dictionary` 的 IPA 是词典事实，不是「我们的脚本这么算」）；
- 判据本身也自检（§4）：放水成恒真的判据必须在这里被抓住；
- API 的读音数必须能被守卫自己 sqlite3 查库复算，**不许调 `us_pron.get_word()`** 验证它自己。
"""
import json
import os
import re
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import us_pron  # noqa: E402

DB = os.path.join(ROOT, 'data', 'cmudict.db')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
ECDICT_DB = os.path.join(ROOT, 'data', 'ecdict.db')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')

TABLES = {'pron', 'meta'}
META_KEYS = {
    'built_at', 'source', 'source_url', 'license', 'source_size', 'source_sha256',
    'entries', 'words', 'variants', 'inline_comment_lines', 'dropped_bad_rows',
    'dual_primary', 'no_stress', 'arpabet_tokens', 'arpabet_vowels',
    'arpabet_consonants', 'onsets', 'scheme', 'stress_note', 'variant_note',
    'normalization_note', 'ipa_note',
}
# 69 = 15 元音 × 3 重音 + 24 辅音。**这是形态判据**：不剥 `#` 注释会变成 84 种。
TOKEN_RE = re.compile(r'^([A-Z]{1,2})([012])?$')
VOWEL_BASES = set(us_pron.VOWELS)
CONSONANT_BASES = set(us_pron.CONSONANTS)
# 源文件行内注释里出现过的词。混进音素就说明 `#` 没剥干净。
COMMENT_WORDS = {'FRENCH', 'DANISH', 'DUTCH', 'FINNISH', 'FOREIGN', 'GERMAN',
                 'IRISH', 'NAME', 'OLD', 'PLACE,', 'TITLE,', 'ORG,', 'ABBREV',
                 'ENGLISH', 'SPANISH', 'ITALIAN', 'LATIN', 'JAPANESE', 'CHINESE'}

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


def connect(path=None):
    p = path or DB
    if not os.path.exists(p):
        return None
    return sqlite3.connect('file:%s?mode=ro' % p.replace('\\', '/'), uri=True)


def meta_of(conn):
    return {k: v for k, v in conn.execute('SELECT key, value FROM meta')}


def cols(conn, table):
    return [r[1] for r in conn.execute('PRAGMA table_info(%s)' % table)]


def one(conn, sql, args=()):
    r = conn.execute(sql, args).fetchone()
    return r[0] if r else None


def tables_of(path):
    try:
        c = sqlite3.connect('file:%s?mode=ro' % path.replace('\\', '/'), uri=True)
        try:
            return {r[0] for r in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            c.close()
    except sqlite3.Error:
        return set()


# ---------------------------------------------------------------- §1

def sec_schema(conn):
    says('§1 表结构 / 计数 / 说明文字（全部从真库读，不手抄）')
    tabs = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    # ANALYZE 会建 sqlite_stat1 —— 系统表不算业务表
    tabs = {t for t in tabs if not t.startswith('sqlite_')}
    check(tabs == TABLES, '表集合应 %r，实际 %r' % (sorted(TABLES), sorted(tabs)))

    pc = cols(conn, 'pron')
    check(pc == ['word', 'variant', 'arpabet', 'phones'],
          'pron 列名应 [word, variant, arpabet, phones]，实际 %r' % (pc,))
    check(cols(conn, 'meta') == ['key', 'value'], 'meta 列名应 [key, value]')
    sql_pron = one(conn, "SELECT sql FROM sqlite_master WHERE name = 'pron'")
    check('WITHOUT ROWID' in (sql_pron or ''), 'pron 应 WITHOUT ROWID（只有主键访问）')
    check('PRIMARY KEY (word, variant)' in (sql_pron or '').replace('\n', ' '),
          'pron 主键必须是 (word, variant)')

    meta = meta_of(conn)
    check(set(meta) == META_KEYS,
          'meta 键应 %d 个，实际 %d（缺 %r / 多 %r）' % (
              len(META_KEYS), len(meta),
              sorted(META_KEYS - set(meta)), sorted(set(meta) - META_KEYS)))

    check('BSD' in (meta.get('license') or ''), 'license 应写明 BSD 式（CMU）')
    check('CMU' in (meta.get('source') or ''), 'source 应写明 CMU Pronouncing Dictionary')
    check('cmudict.dict' in (meta.get('source_url') or ''), 'source_url 应指向 cmudict.dict')
    check(len(meta.get('source_sha256') or '') == 64, 'source_sha256 应是 64 位十六进制')
    check(int(meta.get('source_size') or 0) == 3618488,
          '源文件应 3,618,488 B（实际 %s）' % meta.get('source_size'))

    # 方案与说明：必须写清「ARPAbet 转写」「有损」「照源保留双主重音」
    sch = meta.get('scheme') or ''
    check('美式' in sch, 'scheme 应写明「美式」')
    check('ARPAbet' in sch, 'scheme 应写明「ARPAbet 转写」')
    check('重音' in sch, 'scheme 应写明重音口径')
    check('ˈ' in (meta.get('stress_note') or ''), 'stress_note 应解释两个 ˈ 的来历')
    check('连字符' in (meta.get('normalization_note') or ''),
          'normalization_note 应写明「连字符不转空格」这个实测结论')
    check('us_pron' in (meta.get('ipa_note') or ''),
          'ipa_note 应指明转写实现在 web_service/us_pron.py（唯一一份）')

    # 六项计数与真行数对账
    n_rows = one(conn, 'SELECT COUNT(*) FROM pron')
    n_words = one(conn, 'SELECT COUNT(DISTINCT word) FROM pron')
    n_var = one(conn, 'SELECT COUNT(*) FROM pron WHERE variant > 0')
    check(int(meta['entries']) == n_rows,
          'meta.entries %s != 真行数 %d' % (meta['entries'], n_rows))
    check(int(meta['words']) == n_words,
          'meta.words %s != 真词形数 %d' % (meta['words'], n_words))
    check(int(meta['variants']) == n_var,
          'meta.variants %s != 真变体行 %d' % (meta['variants'], n_var))
    check(n_words + n_var == n_rows,
          '词形 %d + 变体 %d 应等于行数 %d（变体是「同一词的另一种读音」，不另算词）'
          % (n_words, n_var, n_rows))
    check(int(meta['arpabet_tokens']) == 69,
          'meta.arpabet_tokens 应 69（15 元音×3 + 24 辅音），实际 %s'
          % meta['arpabet_tokens'])
    check(int(meta['arpabet_vowels']) == 15, '元音应 15 个')
    check(int(meta['arpabet_consonants']) == 24, '辅音应 24 个')
    check(int(meta['dropped_bad_rows']) == 0,
          'dropped_bad_rows 应 0（源里没有坏行），实际 %s' % meta['dropped_bad_rows'])
    check(int(meta['inline_comment_lines']) == 22,
          'inline_comment_lines 应 22（`# foreign french` 这类），实际 %s'
          % meta['inline_comment_lines'])

    # 规模下界：挡住「只下了半个文件」这类事故
    check(n_words >= 120000, '词形下界 12 万，实际 %d' % n_words)
    check(n_rows >= 130000, '行数下界 13 万，实际 %d' % n_rows)

    # 反向：一个概念一套存储
    main_tabs = tables_of(MAIN_DB) if os.path.exists(MAIN_DB) else set()
    check('pron' not in main_tabs, '主库不许出现 pron 表（美式读音只许住在 cmudict.db）')
    ecd_tabs = tables_of(ECDICT_DB) if os.path.exists(ECDICT_DB) else set()
    check(not (ecd_tabs & {'pron', 'arpabet', 'us_pron'}),
          'ecdict.db 不许出现 pron / arpabet 表（英式与美式是两套，不并表）')
    check('entries' not in tabs, 'cmudict.db 不许有 entries 表（那是 ECDICT 的形状）')
    print('  表 %d 张 / meta %d 键 / 行数 %s / 词形 %s / 变体 %s'
          % (len(tabs), len(meta), format(n_rows, ','), format(n_words, ','),
             format(n_var, ',')))


# ---------------------------------------------------------------- §2

def sec_invariants(conn):
    says('§2 全库不变量（独立 SQL + 独立正则复算，不调 ipa_of）')

    # 1) 主键唯一
    dup = one(conn, 'SELECT COUNT(*) FROM (SELECT word, variant FROM pron '
                    'GROUP BY word, variant HAVING COUNT(*) > 1)')
    check(dup == 0, '(word,variant) 有 %d 组重复' % dup)

    # 2) 词形形态：全小写、无空格、字符集受限
    n_upper = one(conn, "SELECT COUNT(*) FROM pron WHERE word <> LOWER(word)")
    check(n_upper == 0, '有 %d 行词形含大写（源文件是小写，构建脚本不该放大写进去）' % n_upper)
    n_space = one(conn, "SELECT COUNT(*) FROM pron WHERE word LIKE '% %'")
    check(n_space == 0, '有 %d 行词形含空格（CMUdict 只有单词；归一化成空格会掉命中）' % n_space)
    # ⚠ 不许要求「首字符必须是字母」：`'bout` / `'cause` / `'em` 是 CMUdict 的真实条目
    bad_char = [r[0] for r in conn.execute(
        "SELECT DISTINCT word FROM pron WHERE word GLOB '*[^a-z''.-]*'")]
    check(not bad_char, '词形字符越界 %d 个，样例 %r' % (len(bad_char), bad_char[:5]))

    # 3) 变体编号：每个词从 0 开始、连续到 n-1
    gaps = one(conn, 'SELECT COUNT(*) FROM (SELECT word, COUNT(*) c, MAX(variant) m '
                     'FROM pron GROUP BY word HAVING c <> m + 1 OR MIN(variant) <> 0)')
    check(gaps == 0, '有 %d 个词变体编号不连续 / 不从 0 开始' % gaps)
    check(one(conn, 'SELECT MIN(variant) FROM pron') == 0, 'variant 最小值应为 0')

    # 4) phones 列必须等于 arpabet 的音素个数（独立算：空格数 + 1）
    bad_phones = one(conn, "SELECT COUNT(*) FROM pron WHERE phones <> "
                           "(LENGTH(arpabet) - LENGTH(REPLACE(arpabet, ' ', '')) + 1)")
    check(bad_phones == 0, '有 %d 行 phones 列与实际音素个数不符' % bad_phones)

    # 5) 音素 token 形态：`[A-Z]{1,2}` + 可选 0/1/2；元音必须带重音位
    bad_tok, no_stress_vowel, comment_hit = [], [], []
    n_tok = 0
    for word, arpabet in conn.execute('SELECT word, arpabet FROM pron'):
        for t in arpabet.split():
            n_tok += 1
            m = TOKEN_RE.match(t)
            if not m:
                if len(bad_tok) < 5:
                    bad_tok.append('%s:%r' % (word, t))
                continue
            base, digit = m.group(1), m.group(2)
            if base in VOWEL_BASES and not digit:
                if len(no_stress_vowel) < 5:
                    no_stress_vowel.append('%s:%r' % (word, t))
            elif base in CONSONANT_BASES and digit:
                if len(bad_tok) < 5:
                    bad_tok.append('%s:%r(辅音带重音)' % (word, t))
            elif base not in VOWEL_BASES and base not in CONSONANT_BASES:
                if len(bad_tok) < 5:
                    bad_tok.append('%s:%r(非音素)' % (word, t))
            if base in COMMENT_WORDS:
                if len(comment_hit) < 5:
                    comment_hit.append('%s:%r' % (word, t))
    check(not bad_tok, '音素 token 形态越界 %d 处，样例 %r' % (len(bad_tok), bad_tok))
    check(not no_stress_vowel, '元音缺重音位 %d 处，样例 %r'
          % (len(no_stress_vowel), no_stress_vowel))
    check(not comment_hit, '音素里混进了 `#` 注释词 %d 处，样例 %r（剥注释失败）'
          % (len(comment_hit), comment_hit))

    # 6) 无元音读音：源里确实有 8 条（成音节辅音 `hmm` = HH M），
    #    必须**正好是那 8 个词**，多一个就说明转写会吐出半截音标
    VOWELLESS = {'fs', 'hm', 'hmm', 'hmmm', 'mm', 'sh', 'shh', 'ths'}
    no_vowel = set()
    for word, arpabet in conn.execute('SELECT word, arpabet FROM pron'):
        if not any(TOKEN_RE.match(t) and TOKEN_RE.match(t).group(1) in VOWEL_BASES
                   for t in arpabet.split()):
            no_vowel.add(word)
    check(no_vowel == VOWELLESS,
          '无元音读音应正好是 %r（源里成音节辅音），实际多出 %r / 缺少 %r'
          % (sorted(VOWELLESS), sorted(no_vowel - VOWELLESS), sorted(VOWELLESS - no_vowel)))

    # 7) 双主重音 / 无重音数字：meta 必须与独立复算一致
    meta = meta_of(conn)
    # ⚠ 不能用 `REPLACE(arpabet, ' 1', '')` 数主重音：token 是 `IH1`，前面没有空格，
    #    那样数出来恒为 0（第一版就是这么写的，被 §2 自己抓出来了）。独立 Python 复算。
    dual = 0
    for (arpabet,) in conn.execute('SELECT arpabet FROM pron WHERE variant = 0'):
        if sum(1 for t in arpabet.split() if t.endswith('1')) > 1:
            dual += 1
    check(int(meta['dual_primary']) == dual,
          'meta.dual_primary %s != 独立复算 %s' % (meta['dual_primary'], dual))
    nosts = sum(
        1 for (arpabet,) in conn.execute('SELECT arpabet FROM pron WHERE variant = 0')
        if not any(t[-1:].isdigit() for t in arpabet.split()))
    check(int(meta['no_stress']) == nosts,
          'meta.no_stress %s != 独立复算 %s' % (meta['no_stress'], nosts))
    check(dual > 0 and nosts > 0, '双主重音 %d / 无重音 %d 应都非零（两种形态都真实存在）'
          % (dual, nosts))

    # 8) 覆盖率下界（对主库词形）：归一化失效会让它掉到很低
    if os.path.exists(MAIN_DB):
        m = sqlite3.connect('file:%s?mode=ro' % MAIN_DB.replace('\\', '/'), uri=True)
        try:
            m.execute("ATTACH 'file:%s?mode=ro' AS c" % DB.replace('\\', '/'))
            total = one(m, 'SELECT COUNT(DISTINCT word) FROM words')
            hit = one(m, 'SELECT COUNT(*) FROM (SELECT DISTINCT word FROM words) '
                         'WHERE word IN (SELECT word FROM c.pron)')
        finally:
            m.close()
        pct = hit * 100.0 / max(1, total)
        check(pct >= 6.0, '对主库词形覆盖 %.2f%%（下界 6%%，低于此说明词形被错误归一化）' % pct)
        print('  对主库 %s 个词形命中 %s = %.2f%%（下界 6%%）'
              % (format(total, ','), format(hit, ','), pct))
    print('  音素 token %s 个全部合形态；注释词 0 处；变体编号连续' % format(n_tok, ','))


# ---------------------------------------------------------------- §3

def sec_facts():
    says('§3 外部英语事实（判据是词典事实，不是「我们的脚本这么算」）')
    cases = [
        # word, 期望 IPA, 说明
        ('dictionary', '/ˈdɪkʃəˌnɛɹi/', '重音落在音节首（d 前），不是 dˈɪk'),
        ('about', '/əˈbaʊt/', '首个弱读音节 ə，重音在 baʊt'),
        ('computer', '/kəmˈpjutɚ/', 'pj 整体是音节首；词尾 ER0 → ɚ'),
        ('water', '/ˈwɔtɚ/', 'AO1 → ɔ；词尾 ɚ'),
        ('car', '/ˈkɑɹ/', '美式卷舌 ɹ 必须显形'),
        ('extra', '/ˈɛkstɹə/', '最大音节首：stɹ 整体做音节首'),
        ('singer', '/ˈsɪŋɚ/', 'ŋ 不做音节首（不是 sɪ.ŋɚ）'),
        ('strength', '/ˈstɹɛŋkθ/', '三辅音音节首 stɹ；源里带插入音 k（不是我们加的）'),
        ('the', '/ðə/', '冠词在 CMUdict 里（与 WordNet 相反）'),
        ('schedule', '/ˈskɛdʒʊl/', '美式是 s 开头，不许出现英式 ʃ'),
        ('tomato', '/təˈmeɪˌtoʊ/', '美式第一读音是 eɪ，不是 ɑ'),
    ]
    for word, want, why in cases:
        d = us_pron.get_word(word)
        check(d['found'], '%s 应在库里（%s）' % (word, why))
        check(d['ipa'] == want, '%s 的 IPA 应 %r，实际 %r（%s）'
              % (word, want, d['ipa'], why))

    # 多读音不许裁剪
    read = us_pron.get_word('read')
    ipas = [r['ipa'] for r in read['readings']]
    check(read['count'] == 2, 'read 应有 2 套读音，实际 %d' % read['count'])
    check('/ˈɹɛd/' in ipas and '/ˈɹid/' in ipas,
          'read 的两套（过去式 ɹɛd / 现在时 ɹid）必须都在，实际 %r' % ipas)
    the = us_pron.get_word('the')
    check(the['count'] == 3, 'the 应有 3 套读音（ðə / ðʌ / ði），实际 %d' % the['count'])
    check('/ði/' in [r['ipa'] for r in the['readings']], 'the 应有 /ði/ 那套')
    either = us_pron.get_word('either')
    check([r['ipa'] for r in either['readings']] == ['/ˈiðɚ/', '/ˈaɪðɚ/'],
          'either 两套应是 /ˈiðɚ/ 与 /ˈaɪðɚ/，实际 %r'
          % [r['ipa'] for r in either['readings']])

    # 输入归一化：弯引号（手机键盘）必须能查到，大小写不敏感
    check(us_pron.get_word('don\u2019t')['found'], '弯引号 don’t 应能查到（输入归一化）')
    check(us_pron.get_word('  DICTIONARY  ')['ipa'] == '/ˈdɪkʃəˌnɛɹi/',
          '首尾空白 + 大写应能查到同一个词')
    # 查不到要说清是「库里没有」，不是「没有读音」
    miss = us_pron.get_word('zzznotaword')
    check(miss['found'] is False and miss['reason'] == 'no-entry',
          '查不到应 found=False / reason=no-entry，实际 %r' % miss['reason'])
    check(miss['ipa'] == '' and miss['readings'] == [],
          '查不到时不许编一个空音标或空 readings 之外的东西')

    # 与 ECDICT（英式）**必须是不同的串**：两套体系不许撞成一个
    if os.path.exists(ECDICT_DB):
        c = sqlite3.connect('file:%s?mode=ro' % ECDICT_DB.replace('\\', '/'), uri=True)
        try:
            rows = dict(c.execute(
                "SELECT word, phonetic FROM entries WHERE word IN "
                "('dictionary','water','tomato','schedule') AND phonetic IS NOT NULL"))
        finally:
            c.close()
        check(len(rows) == 4, 'ECDICT 应有这 4 个词的音标，实际 %d' % len(rows))
        for w in rows:
            check(rows[w] != us_pron.get_word(w)['ipa'],
                  '%s 的 ECDICT 音标不应等于美式 IPA（两套记法）' % w)
    print('  11 个词的 IPA 逐个钉死；read 2 套 / the 3 套 / either 2 套都在')


# ---------------------------------------------------------------- §4

SELFTEST_DDL = """
CREATE TABLE pron (word TEXT NOT NULL, variant INTEGER NOT NULL,
  arpabet TEXT NOT NULL, phones INTEGER NOT NULL, PRIMARY KEY (word, variant)) WITHOUT ROWID;
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
"""


def sec_judge_selftest():
    says('§4 判据自检（把 6 类坏行塞进临时库，判据必须自己抓住）')
    path = os.path.join(tempfile.gettempdir(), '_bad_cmudict_selftest.db')
    if os.path.exists(path):
        os.remove(path)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SELFTEST_DDL)
        conn.executemany('INSERT INTO pron VALUES (?,?,?,?)', [
            ('good', 0, 'G UH1 D', 3),                 # 干净行
            ('UPPER', 0, 'AH1 P ER0', 3),              # 1) 词形大写
            ('two words', 0, 'T UW1', 2),              # 2) 词形含空格
            ('badphone', 0, 'B AE1 D Q', 4),           # 3) 非音素 Q
            ('comment', 0, 'K AA1 M EH0 N T FRENCH', 7),  # 4) 注释词混进音素
            ('gap', 2, 'G AE1 P', 3),                  # 5) 变体编号跳号
            ('badphones', 0, 'B AE1 D', 9),            # 6) phones 列不符
        ])
        conn.commit()

        n_upper = one(conn, 'SELECT COUNT(*) FROM pron WHERE word <> LOWER(word)')
        check(n_upper == 1, '自检：大写词形应被抓住（实际 %d）' % n_upper)
        n_space = one(conn, "SELECT COUNT(*) FROM pron WHERE word LIKE '% %'")
        check(n_space == 1, '自检：含空格词形应被抓住（实际 %d）' % n_space)

        bad_tok = 0
        for (arpabet,) in conn.execute('SELECT arpabet FROM pron'):
            for t in arpabet.split():
                m = TOKEN_RE.match(t)
                if not m or (m.group(1) not in VOWEL_BASES
                             and m.group(1) not in CONSONANT_BASES):
                    bad_tok += 1
        # 两个：`Q`（形态像音素但不是）与 `FRENCH`（形态越界）。后者同时会被下面那条抓。
        check(bad_tok == 2, '自检：非音素 Q + 越界的 FRENCH 应被抓住（各 1，实际 %d）'
              % bad_tok)

        cmt = 0
        for (arpabet,) in conn.execute('SELECT arpabet FROM pron'):
            cmt += sum(1 for t in arpabet.split() if t in COMMENT_WORDS)
        check(cmt == 1, '自检：注释词 FRENCH 应被抓住（实际 %d）' % cmt)

        gaps = one(conn, 'SELECT COUNT(*) FROM (SELECT word, COUNT(*) c, MAX(variant) m '
                         'FROM pron GROUP BY word HAVING c <> m + 1 OR MIN(variant) <> 0)')
        check(gaps == 1, '自检：变体跳号应被抓住（实际 %d）' % gaps)

        bad_phones = one(conn, "SELECT COUNT(*) FROM pron WHERE phones <> "
                              "(LENGTH(arpabet) - LENGTH(REPLACE(arpabet, ' ', '')) + 1)")
        check(bad_phones == 1, '自检：phones 列不符应被抓住（实际 %d）' % bad_phones)

        # ⚠ 聚合判据：上面六条各自成立才算「判据不是空转」。
        # 少了这一条，谁把某条判据放水成恒真，改坏检验就无从察觉（V11.38 / V11.40 的 H 项）。
        caught = sum([n_upper == 1, n_space == 1, bad_tok == 2,
                      cmt == 1, gaps == 1, bad_phones == 1])
        check(caught == 6, '判据漏掉了 %d 类坏行（6 类应全部被抓住）' % (6 - caught))
    finally:
        conn.close()
        os.remove(path)

    # 转写器遇到未知音素必须炸，不许吐半个音标
    try:
        us_pron.ipa_of(['D', 'IH1', 'Q'])
        check(False, 'ipa_of 遇到未知音素必须抛 ValueError')
    except ValueError:
        check(True, 'ipa_of 未知音素抛 ValueError（不静默吐半截）')
    try:
        us_pron.ipa_of([])
        check(False, 'ipa_of 空读音必须抛 ValueError')
    except ValueError:
        check(True, 'ipa_of 空读音抛 ValueError')
    print('  6 类坏行全部被抓住；转写器对未知音素 / 空读音都炸')


# ---------------------------------------------------------------- §5

ARPA_IN_TEXT = re.compile(r'\b(?:[A-Z]{2}[012])\b')


def sec_api():
    says('§5 接口（Flask test_client；读音数由守卫自己查库复算）')
    os.chdir(os.path.join(ROOT, 'web_service'))
    from web_api import app  # noqa: E402

    us_pron.set_cmudict_db(DB)
    c = app.test_client()

    st = c.get('/api/pron-us/status').get_json()
    check(st['available'] is True, 'status.available 应 True')
    check(st['size'] > 4000000, 'status.size 应 > 4 MB，实际 %s' % st['size'])
    check(st['words'] == 126052, 'status.words 应 126,052，实际 %s' % st['words'])
    check(st['entries'] == 135166, 'status.entries 应 135,166，实际 %s' % st['entries'])
    check(st['arpabet_tokens'] == 69, 'status.arpabet_tokens 应 69')
    check('BSD' in (st['license'] or ''), 'status.license 应写明 BSD')

    d = c.get('/api/word/dictionary/pron-us').get_json()
    check(d['ipa'] == '/ˈdɪkʃəˌnɛɹi/', '接口 dictionary 的 IPA 应为 /ˈdɪkʃəˌnɛɹi/，实际 %r'
          % d['ipa'])
    check(d['scheme_short'] == '美式', 'scheme_short 应为「美式」，实际 %r' % d['scheme_short'])
    check('ARPAbet' in d['scheme'] and '美式' in d['scheme'],
          'scheme 应同时写明美式与 ARPAbet')

    # 读音数必须能被守卫自己查库复算（不调 get_word 自证）
    conn = connect()
    try:
        for w in ('read', 'the', 'a', 'either'):
            want = one(conn, 'SELECT COUNT(*) FROM pron WHERE word = ?', (w,))
            got = c.get('/api/word/%s/pron-us' % w).get_json()
            check(got['count'] == want and len(got['readings']) == want,
                  '%s 的读音数接口 %s != 库里 %s' % (w, got['count'], want))
            check([r['variant'] for r in got['readings']] == list(range(want)),
                  '%s 的 variant 应从 0 连续，实际 %r'
                  % (w, [r['variant'] for r in got['readings']]))
    finally:
        conn.close()

    # ⚠ 关键反向约束：读数里一个 ARPAbet token 都不许出。
    # 判据落在**每个 readings 元素**上，不是整段 JSON 文本上 ——
    # 整段扫会把 `stats.arpabet_tokens`（计数）和 `stress_note`（解释 AH0/ER0）误伤，
    # 而它们本来就应该存在。
    for w in ('dictionary', 'read', 'the', 'strength', 'ice-cream'):
        d = c.get('/api/word/%s/pron-us' % w).get_json()
        check(set(d) == {'word', 'available', 'found', 'reason', 'scheme',
                         'scheme_short', 'ipa', 'readings', 'count',
                         'stress_note', 'stats', 'syllables', 'stress_labels',
                         'syllable_count', 'syllable_note'},
              '%s 的顶层字段变了：%r' % (w, sorted(d)))
        for r in d['readings']:
            # V11.123 起每个读音多带 syllables（音节边界），这是给前端着色用的
            check(set(r) == {'variant', 'ipa', 'syllables'},
                  '%s 的读音元素只许有 variant/ipa/syllables，实际 %r' % (w, sorted(r)))
            # IPA 里出现大写 ASCII 就说明 ARPAbet 漏出来了（IPA 串没有大写字母）
            check(not re.search(r'[A-Z]', r['ipa']),
                  '%s 的 IPA %r 里出现了大写字母（ARPAbet token 漏出来了）'
                  % (w, r['ipa']))
        check(all(r['ipa'].startswith('/') and r['ipa'].endswith('/')
                  for r in d['readings']), '%s 的 IPA 必须带斜杠' % w)

    # 缺库降级：不伪装成「没有读音」
    us_pron.set_cmudict_db(os.path.join(ROOT, 'data', '_no_such_cmudict.db'))
    miss = c.get('/api/word/dictionary/pron-us').get_json()
    us_pron.set_cmudict_db(DB)
    check(miss['available'] is False and miss['reason'] == 'db-missing',
          '缺库应 available=False / reason=db-missing，实际 %r' % miss['reason'])
    check(miss['found'] is False and miss['ipa'] == '', '缺库时不许给空串之外的假音标')
    check(c.get('/api/word/zzznotaword/pron-us').get_json()['reason'] == 'no-entry',
          '查不到应 reason=no-entry')
    print('  4 个词的读音数与库一致；5 个词的 readings 里 0 个大写字母（无 ARPAbet）')


# ---------------------------------------------------------------- §6

def strip_js_comments(src):
    """去掉 JS 的 `//` 行注释与 `/* */` 块注释，只留真正会跑的代码。

    §6 的两条判据（不许出现 IPA 字符 / ARPAbet token）必须落在**代码**上：
    文件头注释里解释「ARPAbet 不是 IPA」时举了例子，连注释一起扫会把
    「不许转写」误判成「悄悄转写了」。字符串字面量里的内容保留（那才是要抓的）。
    """
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    out = []
    for line in src.split('\n'):
        cut = line.find('//')
        while cut != -1:
            # 找引号外（或不在成对引号里）的 `//`：粗判「前面双引号/单引号个数为偶数」
            head = line[:cut]
            if head.count('"') % 2 == 0 and head.count("'") % 2 == 0:
                line = head
                break
            cut = line.find('//', cut + 2)
        out.append(line)
    return '\n'.join(out)


def sec_frontend():
    says('§6 前端（名字 / 不许有音素表 / 模板锚点 / 样式）')
    mod = os.path.join(FRONT, 'js', 'uspron-module.js')
    html = os.path.join(FRONT, 'index.html')
    css = os.path.join(FRONT, 'css', 'style.css')

    src = open(mod, encoding='utf-8').read()
    names = ['loadUsPron', 'resetUsPron', 'usPronMatchesWord', 'usPronAvailable',
             'usPronFound', 'usPronIpa', 'usPronOthers', 'usPronCount',
             'usPronScheme', 'usPronSchemeShort', 'usPronStressNote',
             'usPronHasContent', 'usPronEmptyReason', 'usPronStats']
    for n in names:
        check(src.count(n) >= 2, '前端名字 %s 出现次数 %d（应 ≥2：定义 + 导出）'
              % (n, src.count(n)))

    # ⚠ 前端**一个音素表都不许有**：出现 IPA 专用字符就说明它在自己转写。
    # 判据落在**代码**上而不是注释上 —— 文件头注释里举了 `/ˈɹid/` 与
    # `D IH1 K SH AH0 N EH2 R IY0` 做例子（解释「不许转写」本身必须能举例），
    # 连注释一起扫就成了「不许解释」，会把人逼去删注释（V11.40 假绿 E 项同款教训）。
    code = strip_js_comments(src)
    # ⚠ 反向约束：判据不许空转。剥注释若把代码也剥没了（或函数被放水成 return ''），
    # 下面「0 个 IPA 字符」会恒绿 —— 那等于没查（V11.38 / V11.40 的 H 项同款陷阱）。
    check(len(code) > 500 and 'usPronIpa' in code,
          '剥注释后只剩 %d 字符、且找不到 usPronIpa —— 判据空转会恒绿' % len(code))
    ipa_chars = [ch for ch in ('ɪ', 'ʃ', 'ɹ', 'ɚ', 'ʌ', 'ˈ', 'ˌ', 'ŋ', 'θ', 'ð', 'ɔ')
                 if ch in code]
    check(not ipa_chars, '前端代码里不许出现 IPA 字符 %r（转写只许在后端 us_pron.py）'
          % ipa_chars)
    arpa = set(ARPA_IN_TEXT.findall(code))
    check(not arpa, '前端代码里不许出现 ARPAbet token %r' % sorted(arpa)[:5])
    check('126052' not in src and '135166' not in src,
          '前端不许写死库规模（应由 stats 下发）')
    check('usPronOthers' in src and '.filter(' in src,
          '多读音必须过滤 variant > 0（不许按下标猜）')

    h = open(html, encoding='utf-8').read()
    for frag in ('uspron-module.js', 'usPronIpa', 'usPronOthers.length',
                 'usPronSchemeShort', 'usPronStressNote', 'usPronEmptyReason',
                 'usPronStats.words'):
        check(frag in h, 'index.html 缺 %r' % frag)
    check(h.count('uspron-row') == 1, '`uspron-row` 应只有一处，实际 %d 处'
          % h.count('uspron-row'))

    css_src = open(css, encoding='utf-8').read()
    for cls in ('.uspron-row', '.uspron-label', '.uspron-ipa', '.uspron-alt',
                '.uspron-alt-ipa'):
        check(cls in css_src, 'style.css 缺样式 %r' % cls)
    print('  %d 个名字 / 前端 0 个 IPA 字符 / 模板 7 处锚点 / CSS 5 个类'
          % len(names))


# ---------------------------------------------------------------- main

def main():
    conn = connect()
    if conn is None:
        print('缺库：%s（先跑 data_processing/build_cmudict.py --apply）' % DB)
        return 2
    try:
        sec_schema(conn)
        sec_invariants(conn)
    finally:
        conn.close()
    sec_facts()
    sec_judge_selftest()
    sec_api()
    sec_frontend()

    print('\n' + '=' * 74)
    if FAIL:
        print('失败 %d 条 / 通过 %d 条' % (len(FAIL), PASS[0]))
        for i, m in enumerate(FAIL, 1):
            print('  %2d. %s' % (i, m))
        return 1
    print('全部通过：%d 条断言' % PASS[0])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
