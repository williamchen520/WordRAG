#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.68 守卫：翻译链第 ③ 层「翻译记忆」（TM 表 + 写回）。

它是四层里**唯一会写库**的一层，所以能坏的地方和滤镜/闸门都不同 ——
它坏在「存错了 / 存了不该存的 / 拿旧值盖掉该赢的 / 存不下来还装作存了」：

 1. **键归一化把两个词合成一个**（§1）。`Polish`（波兰的）和 `polish`（抛光）
    折叠成同一行 = 静默错译。实测折叠只能多认 0.56% 命中，不值得冒这个风险。
 2. **表结构 / 门槛与真实数据对不上**（§2）。`MAX_KEY_CHARS` 必须大于全库最长
    真实请求（例句 5,171 / 词源 3,888），否则「合法请求存不进去」且**没人会知道**。
    同一节还要钉住：**守卫自己不许写生产库**。
 3. **第二条把第一条盖掉**（§3）。第一行是权威（受控的字面含义）；模型后写的版本
    只能被忽略，不许 UPDATE。空译文 / 超长同样不许写。
 4. **命中还在生成**（§4）。第二次请求必须 `source='tm'` 且 MT 调用次数**不增加**；
    一个词页 7 条，第一遍 7 次 MT，第二遍 0 次。
 5. **TM 抢在受控层前面**（§5，判据 5 的延伸）。库里故意存一条**错**的
    `plural of pie` / `hood` 译文，请求必须仍然拿到模板 / ECDICT 的译法。
 6. **降级被写进库**（§6）。MT 失败（`⚠️`）和迷你词典兜底（V11.19）都不许写 ——
    降级一旦落库就变成永久（下次再也不重试真 MT）。
 7. **关掉 TM 把翻译一起关掉**（§7）。`--tm-db off` 只是不缓存，
    `/api/translate` 必须照常 200 + `ai_qwen`（判据 1：能力常驻）。
 8. **顺序被搬动 / 写回来源被改**（§8）。看函数体：`tm_store.lookup(` 必须在
    `AI_HELPER.translate(` 之前，`remember(` 在之后，且 source 字面量是 `ai_qwen`（铁律 51）。
 9. **写库失败拖垮翻译 / 静默吞掉**（§9）。库指到一个建不出来的路径：
    翻译必须仍 200，`stored: false`，且 reason 不是成功。
10. **账本口径混算**（§10）。`rows`/`hits` 是库里的累计，`runtime` 是本次进程的；
    混成一个就会得出「关了 TM 还有命中」这种自相矛盾的结论。

用法：
    ./venv_rag/Scripts/python.exe tests/check_translation_memory.py
    ./venv_rag/Scripts/python.exe tests/check_translation_memory.py --skip-db   # 假绿检验用
"""
import argparse
import inspect
import os
import shutil
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import db_switch            # noqa: E402
import tm_store             # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
PROD_TM = os.path.join(ROOT, 'data', 'translation_tm.db')

#: §2 的门槛与全库真实数据的对账值（`tests/measure_tm_scope.py`，2026-10-20）
EXPECT_MAX_EXAMPLE = 5171
EXPECT_MAX_ETYMOLOGY = 3888

#: §4 用的 7 条自由文本（一个词页的典型形状：4 释义 + 2 例句 + 1 词源）。
#: 全部故意挑**不会**被模板层 / 词条直查接走的句子。
PAGE = [
    'a small garden tool with a curved blade',
    'the quality of being pleasant and easy to like',
    'to move slowly and carefully so as not to be noticed',
    'a period of time spent doing something useful',
    'The committee reached a decision after three long meetings.',
    'She put the kettle on and waited for the water to boil.',
    'From Middle English, probably borrowed from an Old Norse compound.',
]

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)
        print('   x ' + msg)


def sec(title):
    print('\n' + title)


def has_cjk(s):
    return any(u'\u4e00' <= ch <= u'\u9fff' for ch in (s or ''))


def fresh_db(tag):
    d = tempfile.mkdtemp(prefix='tm_guard_%s_' % tag)
    p = os.path.join(d, 'tm.db')
    okk, why = tm_store.ensure_schema(p)
    return p, d, (okk, why)


# ---------------------------------------------------------------- §1
def check_norm():
    sec('§1 键归一化：只做无损的两件事（去首尾空白 + 折叠空白）')
    n = tm_store.normalize_key
    ok(n('  a   b  ') == 'a b', '§1.1 空白没折叠：%r' % n('  a   b  '))
    ok(n('A\nB\tC') == 'A B C', '§1.2 换行/制表符没当空白：%r' % n('A\nB\tC'))
    ok(n('a b') == n(' a b '), '§1.3 不幂等：%r vs %r' % (n('a b'), n(' a b ')))
    # ⚠️ 这条是本层的**核心反例**：折叠大小写会让两个词共用一行
    ok(n('Polish') != n('polish'),
       '§1.4 大小写被折了（`Polish`/`polish` 会共用一行 = 静默错译）')
    ok(n('A surname.') != n('a surname.'),
       '§1.5 首字母大小写被折了：%r / %r' % (n('A surname.'), n('a surname.')))
    ok(n(None) == '' and n('') == '' and n('   ') == '',
       '§1.6 空输入没归一成空串：%r / %r' % (n(None), n('   ')))
    ok(n('a\tb') == 'a b', '§1.7 制表符没折叠（会写进两行不同的键）')

    sec('§1b 归一化与写入共用同一个实现（不许各写一份）')
    p, d, _ = fresh_db('norm')
    try:
        tm_store.remember('  same   sentence  ', '同一句', 'ai_qwen', path=p)
        got, why = tm_store.lookup('same sentence', path=p)
        ok(got == '同一句' and why == 'hit',
           '§1b.1 写入与查询的归一化不一致：%r / %r' % (got, why))
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- §2
def check_table(skip_db):
    sec('§2 表结构与门槛（库必须真的建得出来、装得下真实数据）')
    p, d, (okk, why) = fresh_db('schema')
    try:
        ok(okk, '§2.1 建表失败：%r' % why)
        ok(tm_store.is_ready(p), '§2.2 建了表但 is_ready 不认（表名/列名对不上？）')
        conn = sqlite3.connect(p)
        try:
            cols = {r[1]: (r[2] or '').upper() for r in
                    conn.execute('PRAGMA table_info(%s)' % tm_store.TABLE)}
            sql = conn.execute(
                "SELECT sql FROM sqlite_master WHERE name = ?",
                (tm_store.TABLE,)).fetchone()[0].upper()
            idx = [r[1] for r in conn.execute('PRAGMA index_list(%s)' % tm_store.TABLE)]
        finally:
            conn.close()
        for c in ('key', 'translation', 'source', 'model', 'glossary',
                  'created_at', 'hits', 'last_hit_at'):
            ok(c in cols, '§2.3 缺列 %s（现在只有 %s）' % (c, sorted(cols)))
        ok(cols.get('key') == 'TEXT' and cols.get('translation') == 'TEXT',
           '§2.4 key/translation 不是 TEXT：%r' % {k: cols.get(k) for k in ('key', 'translation')})
        ok('PRIMARY KEY' in sql, '§2.5 key 不是主键（同一个键能写两行）')
        ok('WITHOUT ROWID' in sql,
           '§2.6 不是 WITHOUT ROWID（纯键值表多存一个 rowid，白占空间）')
        ok(len(idx) >= 1, '§2.7 主键没有落成索引（点查会全表扫）')
    finally:
        shutil.rmtree(d, ignore_errors=True)

    ok(tm_store.MAX_KEY_CHARS == 6000,
       '§2.8 MAX_KEY_CHARS 变成 %r 了 —— 改它必须重跑 measure_tm_scope 并更新本节'
       % (tm_store.MAX_KEY_CHARS,))

    if skip_db:
        print('   （--skip-db：§2.9/§2.10 的全库对账跳过）')
    else:
        conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
        try:
            # ⚠️ 必须量**单条例句**的长度，不能拿 `LENGTH(examples)`（整个 JSON 数组，
            #    31,116）当上界 —— 那与「一次请求有多长」不是同一个单位（铁律 16 / 43）。
            #    第一版就是这么写的，于是判据永远红，红的是判据不是代码。
            mx_e = conn.execute(
                'SELECT MAX(LENGTH(e.value)) FROM words, json_each(words.examples) AS e'
            ).fetchone()[0]
            mx_t = conn.execute('SELECT MAX(LENGTH(etymology_text)) FROM words').fetchone()[0]
        finally:
            conn.close()
        longest = max(mx_e, mx_t)
        ok(tm_store.MAX_KEY_CHARS > longest,
           '§2.9 MAX_KEY_CHARS(%d) 不大于最长真实请求（例句 %d / 词源 %d）'
           % (tm_store.MAX_KEY_CHARS, mx_e, mx_t))
        ok((mx_e, mx_t) == (EXPECT_MAX_EXAMPLE, EXPECT_MAX_ETYMOLOGY),
           '§2.10 全库最长请求变了（例句 %r / 词源 %r，期望 %d / %d）—— '
           '改数据源或重建库之后要重跑 measure_tm_scope 并更新门槛'
           % (mx_e, mx_t, EXPECT_MAX_EXAMPLE, EXPECT_MAX_ETYMOLOGY))

    sec('§2b 守卫自己不许写生产库')
    # 只记录生产库的行数，跑完在 §11 再比一次 —— 真正的判据在那里（不是这里的打印）。
    print('   i 生产库 %s：%s' % (PROD_TM, '存在' if os.path.exists(PROD_TM) else '不存在'))
    return prod_state()


def prod_state():
    if not os.path.exists(PROD_TM):
        return None
    try:
        conn = sqlite3.connect('file:%s?mode=ro' % PROD_TM, uri=True)
        try:
            return conn.execute('SELECT COUNT(*) FROM %s' % tm_store.TABLE).fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return None


# ---------------------------------------------------------------- §2c
def check_no_create_on_write():
    sec('§2c 写路径不建库（只有 main() 建）—— 否则测试的桩译文会落进生产库')
    d = tempfile.mkdtemp(prefix='tm_guard_nocreate_')
    try:
        p = os.path.join(d, 'not_created.db')
        ok(not os.path.exists(p), '§2c.1 夹具里库已经存在（后面的断言就没意义了）')
        w, why = tm_store.remember('a sentence', '译文', 'ai_qwen', path=p)
        ok(w is False and why == 'db-missing',
           '§2c.2 库不存在时 remember 没说 db-missing：%r/%r' % (w, why))
        # 这条是 V11.68 实测踩到的：第一版 create=True，于是**任何**没配过 TM 的
        # 地方（test_client、脚本 import）第一次翻译就建库 + 写入桩输出，
        # 后面三个守卫同时假红。
        ok(not os.path.exists(p),
           '§2c.3 写一次就把库建出来了 —— 测试/误用会把缓存建到生产位置')
        ok(tm_store.lookup('a sentence', path=p)[1] == 'db-missing',
           '§2c.4 库没建，lookup 却说不是 db-missing')
    finally:
        shutil.rmtree(d, ignore_errors=True)


class StubAI(object):
    """可控的 MT 桩：正常时返回带中文的假译文，`fail=True` 时返回错误提示串。"""

    model = 'guard-stub'

    def __init__(self):
        self.calls = []
        self.fail = False

    def translate(self, text, source_lang='en', target_lang='zh'):
        self.calls.append(text)
        if self.fail:
            return u'\u26a0\ufe0f 模型超时'
        return u'\u8bd1\uff1a' + text


def with_app(path, stub):
    import web_api
    old_ai, old_path = web_api.AI_HELPER, tm_store.db_path()
    web_api.AI_HELPER = stub
    tm_store.set_tm_db(path)
    web_api._TM_DOWN_WARNED.clear()
    return web_api, old_ai, old_path


def restore(web_api, old_ai, old_path):
    web_api.AI_HELPER = old_ai
    tm_store.set_tm_db(None if old_path is None else old_path)


# ---------------------------------------------------------------- §3
def check_discipline():
    sec('§3 写回纪律：第一条是权威，空/超长不许写，统计要分开')
    p, d, _ = fresh_db('disc')
    try:
        w1, r1 = tm_store.remember('a sentence worth keeping', '第一版译文', 'ai_qwen',
                                   model='m1', path=p)
        ok(w1 is True and r1 == '', '§3.1 第一条没写进去：%r/%r' % (w1, r1))
        s0 = tm_store.stats(p)
        ok(s0['rows'] == 1, '§3.2 库里不是 1 行而是 %d 行' % s0['rows'])
        ok(s0['hits'] == 0, '§3.3 刚写完就有命中：%r' % s0['hits'])
        ok(s0['never_hit'] == 1, '§3.4 刚写完的 never_hit 应为 1，实为 %r' % s0['never_hit'])
        w2, r2 = tm_store.remember('a sentence worth keeping', '模型后来又改的说法',
                                   'ai_qwen', model='m2', path=p)
        ok(w2 is False and r2 == 'exists',
           '§3.5 第二次写入没被拦（%r/%r）—— 模型会把自己的旧译文刷掉' % (w2, r2))
        got = tm_store.lookup('a sentence worth keeping', path=p)[0]
        ok(got == '第一版译文', '§3.6 第一条不是权威了（现在 %r）' % got)
        ok(tm_store.stats(p)['hits'] == 1, '§3.7 命中一次之后库里记的不是 1')

        ok(tm_store.remember('x y', '', 'ai_qwen', path=p) == (False, 'no-translation'),
           '§3.8 空译文被写进去了')
        ok(tm_store.remember('x y', '   ', 'ai_qwen', path=p) == (False, 'no-translation'),
           '§3.9 全是空白的译文被写进去了')
        ok(tm_store.remember('', '空键', 'ai_qwen', path=p) == (False, 'empty'),
           '§3.10 空键被写进去了')

        long_key = 'a ' * (tm_store.MAX_KEY_CHARS // 2 + 10)
        wl, rl = tm_store.remember(long_key, '超长', 'ai_qwen', path=p)
        ok(wl is False and rl == 'too-long', '§3.11 超长键没被拦：%r/%r' % (wl, rl))
        ok(tm_store.lookup(long_key, path=p)[1] == 'too-long', '§3.12 超长键仍被查询')
        ok(tm_store.stats(p)['runtime']['skipped_long'] >= 1,
           '§3.13 超长被跳过但没计数（隐藏必报数）')

        s = tm_store.stats(p)
        ok(s['rows'] == 1, '§3.14 空/超长被拒之后行数变了：%d' % s['rows'])
        ok(s['never_hit'] == 0, '§3.15 命中过之后 never_hit 还是 %r' % s['never_hit'])
        # ⚠️ runtime 计数是**整个进程**的（跨 §1–§3 累加），所以只能看增量 ——
        #    断言绝对值就是给守卫埋一个「跑的顺序一变就红」的雷（铁律 39 的近亲）。
        h0 = s['runtime']['hit']
        tm_store.lookup('a sentence worth keeping', path=p)
        tm_store.lookup('a sentence worth keeping', path=p)
        s2 = tm_store.stats(p)
        ok(s2['hits'] == 3, '§3.16 命中 3 次但库里记的是 %r' % s2['hits'])
        ok(s2['runtime']['hit'] - h0 == 2,
           '§3.17 本次进程的 hit 计数器没涨：%r → %r'
           % (h0, s2['runtime']['hit']))
        ok(s2['models'] == ['m1'], '§3.18 models 记错了：%r' % s2['models'])
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- §4
def check_api_hit():
    sec('§4 命中就不再生成：第二遍的 7 条必须一条 MT 都不调')
    p, d, _ = fresh_db('api')
    stub = StubAI()
    web_api, old_ai, old_path = with_app(p, stub)
    try:
        client = web_api.app.test_client()
        first = []
        for t in PAGE:
            r = client.post('/api/translate', json={'text': t})
            first.append((r.status_code, r.get_json() or {}))
        ok(all(s == 200 for s, _ in first), '§4.1 第一遍有非 200：%r' % [s for s, _ in first])
        ok(len(stub.calls) == len(PAGE),
           '§4.2 第一遍调了 %d 次 MT（应为 %d）' % (len(stub.calls), len(PAGE)))
        ok(all(j.get('source') == 'ai_qwen' for _, j in first),
           '§4.3 第一遍的 source 不全是 ai_qwen：%r' % [j.get('source') for _, j in first])
        ok(all(j.get('stored') is True for _, j in first),
           '§4.4 第一遍没有一条标 stored=true：%r' % [j.get('stored') for _, j in first])
        ok(all(has_cjk(j.get('translation')) for _, j in first),
           '§4.5 第一遍有译文不含中文')

        before = len(stub.calls)
        second = []
        for t in PAGE:
            r = client.post('/api/translate', json={'text': t})
            second.append((r.status_code, r.get_json() or {}))
        ok(all(s == 200 for s, _ in second), '§4.6 第二遍有非 200')
        ok(all(j.get('source') == 'tm' for _, j in second),
           '§4.7 第二遍的 source 不全是 tm：%r' % [j.get('source') for _, j in second])
        ok(len(stub.calls) == before,
           '§4.8 命中之后还调了 %d 次 MT（缓存等于没生效）' % (len(stub.calls) - before))
        ok([j.get('translation') for _, j in second] == [j.get('translation') for _, j in first],
           '§4.9 第二遍的译文和第一遍不一样（不是「原样返回」）')

        # 空白变体：同一句、多余空格 → 必须命中同一行
        r = client.post('/api/translate', json={'text': '  ' + PAGE[0].replace(' ', '   ') + ' '})
        j = r.get_json() or {}
        ok(j.get('source') == 'tm', '§4.10 多余空白的同一句没命中：%r' % j.get('source'))
        ok(j.get('translation') == first[0][1].get('translation'),
           '§4.11 空白变体的译文不是同一条')

        # 大小写不同 → 两条（§1.4 的行为面）
        r = client.post('/api/translate', json={'text': PAGE[0].capitalize()})
        j = r.get_json() or {}
        ok(j.get('source') != 'tm',
           '§4.12 首字母大写后仍命中了同一行（大小写被折叠）')
        ok(j.get('stored') is True, '§4.13 首字母大写那条没独立落库')
    finally:
        restore(web_api, old_ai, old_path)
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- §5
def check_controlled_first():
    sec('§5 受控层优先：库里存了错译文，模板/ECDICT 也必须赢（判据 5 的延伸）')
    p, d, _ = fresh_db('ctrl')
    stub = StubAI()
    web_api, old_ai, old_path = with_app(p, stub)
    try:
        # 故意往 TM 里塞**错**的译文 —— 这是「模型说过一次坏话」的真实形状
        tm_store.remember('plural of pie', '被模型带偏的一句', 'ai_qwen', path=p)
        tm_store.remember('a surname from German', '另一个被带偏的', 'ai_qwen', path=p)
        tm_store.remember('hood', '被带偏的词条', 'ai_qwen', path=p)

        client = web_api.app.test_client()
        j1 = (client.post('/api/translate', json={'text': 'plural of pie'}).get_json() or {})
        ok(j1.get('source') == 'template',
           '§5.1 模板句被 TM 抢了：source=%r' % j1.get('source'))
        ok(j1.get('translation') != '被模型带偏的一句', '§5.2 模板句返回了 TM 里的错译文')
        j2 = (client.post('/api/translate', json={'text': 'a surname from German'}).get_json() or {})
        ok(j2.get('source') == 'template',
           '§5.3 带语言名的姓氏句也被 TM 抢了：source=%r' % j2.get('source'))
        j3 = (client.post('/api/translate', json={'text': 'hood'}).get_json() or {})
        ok(j3.get('source') == 'ecdict',
           '§5.4 词条被 TM 抢了：source=%r（数据库优先失效）' % j3.get('source'))
        ok(j3.get('translation') != '被带偏的词条', '§5.5 词条返回了 TM 里的错译文')

        # 反向：自由文本必须仍走 MT 并写回（受控层不许把真句子吞掉）
        # ⚠️ 夹具不能写成 `plural of X` 的形状 —— 那本来就会被模板层接走，
        #    于是「没走 MT」红的是夹具而不是被测代码（铁律 43：正向夹具不许自相矛盾）。
        before = len(stub.calls)
        j4 = (client.post('/api/translate',
                          json={'text': 'A curved blade on a long handle, used for pruning.'}
                          ).get_json() or {})
        ok(len(stub.calls) == before + 1,
           '§5.6 自由文本没走 MT（受控层把真句子吞了）')
        ok(j4.get('source') == 'ai_qwen' and j4.get('stored') is True,
           '§5.7 自由文本没写回：source=%r stored=%r'
           % (j4.get('source'), j4.get('stored')))
    finally:
        restore(web_api, old_ai, old_path)
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- §6
def check_no_degrade_write():
    sec('§6 降级不许落库：MT 失败 / 迷你词典兜底都不写')
    p, d, _ = fresh_db('degrade')
    stub = StubAI()
    web_api, old_ai, old_path = with_app(p, stub)
    try:
        client = web_api.app.test_client()
        t = 'a sentence that the model will fail to translate'
        stub.fail = True
        r = client.post('/api/translate', json={'text': t})
        ok(r.status_code == 503, '§6.1 MT 失败时应 503，实际 %d' % r.status_code)
        j = r.get_json() or {}
        ok(j.get('success') is False, '§6.2 失败时 success 不是 false')
        ok(tm_store.stats(p)['rows'] == 0,
           '§6.3 MT 失败的那句被写进库了（%d 行）' % tm_store.stats(p)['rows'])
        stub.fail = False

        # 迷你词典兜底：临时塞一条，让 MT 失败后能命中「真译文」
        old_mini = dict(web_api._MINI_TRANSLATIONS)
        web_api._MINI_TRANSLATIONS.clear()
        web_api._MINI_TRANSLATIONS['fallback only phrase'] = u'\u4e34\u65f6\u515c\u5e95\u8bd1\u6587'
        stub.fail = True
        try:
            r2 = client.post('/api/translate', json={'text': 'fallback only phrase'})
            j2 = r2.get_json() or {}
            ok(j2.get('source') == 'local_dictionary',
               '§6.4 迷你词典兜底没生效（夹具坏了，不是被测代码的问题）：%r' % j2.get('source'))
            ok(tm_store.stats(p)['rows'] == 0,
               '§6.5 兜底译文被写进库了（降级固化成永久）')
        finally:
            web_api._MINI_TRANSLATIONS.clear()
            web_api._MINI_TRANSLATIONS.update(old_mini)
            stub.fail = False
    finally:
        restore(web_api, old_ai, old_path)
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- §7
def check_off():
    sec('§7 关掉 TM 只是不缓存：翻译能力照常在（判据 1）')
    p, d, _ = fresh_db('off')
    stub = StubAI()
    web_api, old_ai, old_path = with_app(p, stub)
    try:
        tm_store.set_tm_db(db_switch.OFF)
        ok(tm_store.db_path() is None, '§7.1 `off` 没让 db_path() 返回 None')
        ok(tm_store.lookup('anything at all')[1] == 'db-off', '§7.2 关掉后 lookup 理由不是 db-off')
        ok(tm_store.remember('anything at all', '译文', 'ai_qwen') == (False, 'db-off'),
           '§7.3 关掉后 remember 还说写成功了')
        client = web_api.app.test_client()
        r = client.post('/api/translate', json={'text': 'a sentence while memory is off'})
        j = r.get_json() or {}
        ok(r.status_code == 200, '§7.4 关掉 TM 之后翻译变 %d（能力被一起关了）' % r.status_code)
        ok(j.get('source') == 'ai_qwen', '§7.5 关掉 TM 后 source 是 %r' % j.get('source'))
        ok(has_cjk(j.get('translation')), '§7.6 关掉 TM 后没有中文译文')
        ok(j.get('stored') is False, '§7.7 关掉 TM 却标了 stored=true')
        # 再请求一次：仍然走 MT（没有缓存的假象）
        before = len(stub.calls)
        client.post('/api/translate', json={'text': 'a sentence while memory is off'})
        ok(len(stub.calls) == before + 1, '§7.8 关掉 TM 之后第二次请求没走 MT')
    finally:
        restore(web_api, old_ai, old_path)
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- §8
def check_structure():
    sec('§8 顺序与来源：lookup 在 translate 之前、remember 在之后、只从 ai_qwen 写（铁律 51）')
    import web_api
    src = inspect.getsource(web_api.api_translate)
    i_lookup = src.find('tm_store.lookup(')
    i_mt = max(src.find('AI_HELPER.translate('),
               src.find('state.ai_helper.translate('),
               src.find('ai_helper.translate('))
    i_remember = src.find('tm_store.remember(')
    ok(i_lookup > 0, '§8.1 api_translate 里找不到 `tm_store.lookup(`（这层被删了？）')
    ok(i_remember > 0, '§8.2 api_translate 里找不到 `tm_store.remember(`（写回被删了？）')
    ok(0 < i_lookup < i_mt, '§8.3 lookup 不在 translate 之前（缓存排在生成之后 = 永远不命中）')
    ok(i_remember > i_mt, '§8.4 remember 不在 translate 之后（写的是没生成的空译文？）')
    i_tpl = src.find('def_template.render(')
    i_ecdict = src.find('ecdict_query.lookup_translation(')
    i_gloss = src.find('glossary.plan(')
    ok(i_tpl >= 0 and i_tpl < i_lookup, '§8.5 TM 排在模板层之前（受控层会被盖）')
    ok(i_ecdict >= 0 and i_ecdict < i_lookup, '§8.6 TM 排在词条层之前（数据库优先失效）')
    ok(i_gloss >= 0 and i_gloss < i_lookup, '§8.7 TM 排在术语表之前（滤镜来不及生效）')

    # 写回那一次调用的实参跨了好几行，所以看的是 i_remember 后面一段，不是「那一行」
    # V11.135：source 不再写死 ai_qwen，而是 _ai_source()（本地 qwen 仍回 ai_qwen）
    ok("_ai_source()" in src[i_remember:i_remember + 300]
       or "'ai_qwen'" in src[i_remember:i_remember + 300],
       '§8.8 remember 的 source 不是 _ai_source()/ai_qwen：%r'
       % src[i_remember:i_remember + 120].replace('\n', ' '))
    # 写回必须用**拼好的** final，不是裸 MT 输出 —— 看实参，不看附近出现过什么词
    ok(', final,' in src[i_remember:i_remember + 300],
       '§8.9 写回的不是 final（术语表拼好的那个），而是裸 MT 输出：%r'
       % src[i_remember:i_remember + 160].replace('\n', ' '))

    ok("source': 'tm'" in src,
       '§8.10 响应里没有 source=\'tm\'（命中了也看不出来）')


# ---------------------------------------------------------------- §9
def check_failure():
    sec('§9 写库失败不拖垮翻译，但要说得出来')
    # 指向一个**不可能建库**的路径：父级是文件
    bad = os.path.join(ROOT, 'data', 'ecdict.db', 'tm.db')
    stub = StubAI()
    web_api, old_ai, old_path = with_app(bad, stub)
    try:
        okk, why = tm_store.ensure_schema(bad)
        ok(okk is False, '§9.1 不可能建的路径居然建成功了')
        ok(why in ('db-broken', 'db-missing'), '§9.2 失败原因不清楚：%r' % (why,))
        ok(tm_store.lookup('anything')[1] in ('db-broken', 'db-missing'),
           '§9.3 lookup 的失败原因不清楚')
        w, r = tm_store.remember('anything', '译文', 'ai_qwen')
        ok(w is False and r in ('db-broken', 'db-missing'),
           '§9.4 remember 失败没说清原因：%r/%r' % (w, r))
        ok(tm_store.stats()['runtime']['write_failed'] >= 1,
           '§9.5 写失败没计数（隐藏必报数）')

        client = web_api.app.test_client()
        r = client.post('/api/translate', json={'text': 'a sentence with a broken memory db'})
        j = r.get_json() or {}
        ok(r.status_code == 200, '§9.6 写库坏了把翻译也弄坏了（%d）' % r.status_code)
        ok(j.get('source') == 'ai_qwen', '§9.7 写库坏了之后的 source=%r' % j.get('source'))
        ok(j.get('stored') is False, '§9.8 明明没存却标了 stored=true（伪装成功）')
        ok(has_cjk(j.get('translation')), '§9.9 写库坏了连译文都没了')
    finally:
        restore(web_api, old_ai, old_path)


# ---------------------------------------------------------------- §10
def check_ledger():
    sec('§10 账本口径：库里的累计 与 本次进程的计数 必须分开')
    p, d, _ = fresh_db('ledger')
    stub = StubAI()
    web_api, old_ai, old_path = with_app(p, stub)
    try:
        client = web_api.app.test_client()
        r0 = tm_store.stats(p)['runtime']
        client.post('/api/translate', json={'text': PAGE[0]})
        client.post('/api/translate', json={'text': PAGE[0]})
        rt = (tm_store.stats(p)['runtime'])
        j = client.get('/api/translate/memory').get_json() or {}
        ok(j.get('available') is True, '§10.1 账本说库不可用：%r' % j.get('reason'))
        ok(j.get('rows') == 1, '§10.2 rows 应为 1，实为 %r' % j.get('rows'))
        ok(j.get('hits') == 1, '§10.3 hits 应为 1，实为 %r' % j.get('hits'))
        ok(j.get('never_hit') == 0, '§10.4 never_hit 应为 0，实为 %r' % j.get('never_hit'))
        ok(j.get('oldest') and j.get('newest'), '§10.5 没给时间范围（说不出「攒了多久」）')
        ok(j.get('models') == ['guard-stub'], '§10.6 models 不对：%r' % j.get('models'))
        rt = j.get('runtime') or {}
        ok(rt.get('written', 0) - r0['written'] == 1 and rt.get('hit', 0) - r0['hit'] == 1,
           '§10.7 runtime 计数不对（written %r→%r / hit %r→%r）'
           % (r0['written'], rt.get('written'), r0['hit'], rt.get('hit')))
        ok('version' in j, '§10.8 账本没带版本号')

        # 关掉之后账本必须说「关掉了」，不是「0 行」
        tm_store.set_tm_db(db_switch.OFF)
        j2 = client.get('/api/translate/memory').get_json() or {}
        ok(j2.get('available') is False and j2.get('reason') == 'db-off',
           '§10.9 关掉后账本没说清原因：%r/%r' % (j2.get('available'), j2.get('reason')))
    finally:
        restore(web_api, old_ai, old_path)
        shutil.rmtree(d, ignore_errors=True)


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-db', action='store_true', help='跳过全库扫描（§2.9/§2.10）')
    args = ap.parse_args()

    before = prod_state()
    print('=' * 74)
    print('V11.68 守卫：翻译记忆（TM 表 + 写回）')
    print('=' * 74)

    check_norm()
    check_table(args.skip_db)
    check_no_create_on_write()
    check_discipline()
    check_api_hit()
    check_controlled_first()
    check_no_degrade_write()
    check_off()
    check_structure()
    check_failure()
    check_ledger()

    sec('§11 守卫自己没写生产库')
    after = prod_state()
    ok(before == after, '§11.1 生产库行数从 %r 变成了 %r —— 守卫在写真实数据' % (before, after))

    print('\n' + '=' * 74)
    if FAIL:
        print('FAIL %d 项 / PASS %d 项' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  - ' + m)
        return 1
    print('PASS %d 项，全绿' % PASS[0])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
