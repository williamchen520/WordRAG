#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.65 守卫：翻译链第 ① 层「词条直查」（ECDICT 优先，数据库优先的那一半）。

这一层只有一句语义：**整条输入恰好是某个 ECDICT 词条键时，直接返回它的中文**。
看起来简单，但能坏的地方不少，守卫按「会怎么坏」分节：

 1. **归一化被越改越"聪明"**（§1）。今天是「小写 + 折叠空白 + 去尾部标点」三件事。
    哪天有人加上词形还原或剥冠词，`to no degree` 就会撞上 `degree` 的「学位」，
    用户看到的是**静默错译**。§1 用一批正反例把行为钉住：该折的折，不该动的
    一个字都不许动（`the tree` 不许变 `tree`、`holding` 不许变 `hold`）。
 2. **键不唯一**（§2）。`lookup_translation` 用 `fetchone()`；`entries.word` 一旦出现
    重复，结果就取决于行序（铁律 37：不报错的缺陷）。§2 直接查唯一性，0 重复才绿。
 3. **真命中不给中文**（§3）。命中却返回英文、空串、或把 key 当译文吐回去 ——
    那是 V11.19 修过的「英文翻译不出中文」原样复发。
 4. **句子被当成词条**（§4）。误伤比漏译糟：漏译用户还能看到英文，误伤看到的是错译。
 5. **门槛把真命中切掉了**（§5）。7 词门槛是量出来的（真实命中最多 6 词），
     §5 全库复算一遍：**没有任何一条真实命中超过门槛**，且与模板层重叠 0。
 6. **数据库优先被 MT 抢先**（§6）。把 `AI_HELPER.translate` 换成「一被调用就抛异常」
    的桩：词条命中必须 200 + `source='ecdict'`；同一节反向要求**自由文本必须仍走 MT**
    （这层不许把真句子吞掉）。这也顺手钉住「模板层仍排在词条层之前」。
 7. **迷你词典被悄悄顶替**（§7）。34 条现在只是「ECDICT 不可用」时的兜底，
     代码注释声称它们**全部**在 ECDICT 键里 —— 这句声明必须可验，否则就是空话。
 8. **库不在时静默降级**（§8）。`--ecdict-db off` 之后 `reason` 必须是 `db-off`
    而不是 `no-key`（「库关了」和「库里没有」不是一件事，V11.60 的教训）。
 9. **顺序被搬动**（§9）。行为断言之外再看一眼函数体：词条分支的源码位置必须在
     `AI_HELPER.translate` **之前**（铁律 51：看函数体，不钉字面）。

口径与代价：§5 全库扫 `words.definitions`（2,380,743 行 / 2,525,917 条，约 25 秒）。
用法：
    ./venv_rag/Scripts/python.exe tests/check_dict_layer.py
    ./venv_rag/Scripts/python.exe tests/check_dict_layer.py --skip-db   # 假绿检验用
"""
import argparse
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))

import db_switch          # noqa: E402
import def_template       # noqa: E402
import ecdict as ecdict_query   # noqa: E402

ECDICT_DB = os.path.join(ROOT, 'data', 'ecdict.db')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)
        print('   ✗ ' + msg)


def sec(title):
    print('\n' + '-' * 72)
    print(title)


def has_cjk(s):
    return any('\u4e00' <= ch <= '\u9fff' for ch in (s or ''))


# ---------------------------------------------------------------- §1
def check_normalize():
    sec('§1 归一化契约：只做三件事（小写 / 折叠空白 / 去尾部标点）')
    n = ecdict_query.normalize_lookup
    cases = [
        ('hood', 'hood', '原样'),
        ('Hood', 'hood', '大小写不敏感'),
        ('  give   up  ', 'give up', '折叠空白 + 去首尾'),
        ('hood.', 'hood', '去句号'),
        ('hood:', 'hood', '去冒号'),
        ('A surname.', 'a surname', '去句号同时小写'),
        ('  on the spur of the moment  ', 'on the spur of the moment', '多词原样'),
        # 反例：这三个是「不许动」的
        ('the tree', 'the tree', '**不剥冠词**（剥了就查不到 the tree 这个词条）'),
        ('holding', 'holding', '**不做词形还原**（holding ≠ hold）'),
        ('give-up', 'give-up', '连字符原样保留'),
        ('', '', '空输入'),
        (None, '', 'None 输入'),
    ]
    for src, want, why in cases:
        got = n(src)
        ok(got == want, '§1.1 normalize(%r) = %r，应为 %r（%s）' % (src, got, want, why))

    # 归一是幂等的（再折一次不变）——否则「先归一后查」与「查命中再归一」会分叉
    for src in ('  Hood. ', 'Give   Up', 'a surname from german'):
        once = n(src)
        ok(n(once) == once, '§1.2 normalize 不幂等：%r → %r → %r' % (src, once, n(once)))


# ---------------------------------------------------------------- §2
def check_keys_unique():
    sec('§2 entries.word 唯一性（fetchone 不依赖行序的前提）')
    conn = sqlite3.connect('file:%s?mode=ro' % ECDICT_DB, uri=True)
    try:
        rows = conn.execute('SELECT COUNT(*) FROM entries').fetchone()[0]
        uniq = conn.execute('SELECT COUNT(DISTINCT word) FROM entries').fetchone()[0]
        dup = conn.execute(
            'SELECT word, COUNT(*) c FROM entries GROUP BY word HAVING c > 1 '
            'ORDER BY c DESC LIMIT 3').fetchall()
    finally:
        conn.close()
    ok(rows > 0, '§2.1 entries 是空表（库没构建？）')
    ok(rows == uniq,
       '§2.2 entries.word 不唯一：%d 行 / %d 个 distinct，重复样例 %s '
       '—— lookup 用 fetchone 会随行序变化（铁律 37）' % (rows, uniq, dup))
    print('   %d 行 / %d 个 distinct' % (rows, uniq))


# ---------------------------------------------------------------- §3
def check_hits():
    sec('§3 真命中：整条是词条 → 必须给出中文（不是英文、不是空、不是 key）')
    cases = [
        ('hood', 'hood', '兜帽'),
        ('give up', 'give up', '放弃'),
        ('on the spur of the moment', 'on the spur of the moment', '冲动'),
        ('dictionary', 'dictionary', '词典'),
        ('Hood', 'hood', '兜帽'),
    ]
    for src, want_key, must in cases:
        entry, why = ecdict_query.lookup_translation(src)
        if not ok_bool(entry, '§3.1 %r 没有命中（reason=%s）' % (src, why)):
            continue
        ok(entry['key'] == want_key,
           '§3.2 %r 命中的 key 是 %r，应为 %r' % (src, entry['key'], want_key))
        ok(has_cjk(entry['translation']),
           '§3.3 %r 的译文里没有中文：%r（V11.19 的原样复发）'
           % (src, entry['translation'][:60]))
        ok(must in entry['translation'],
           '§3.4 %r 的译文里没有 %r：%r' % (src, must, entry['translation'][:60]))
        ok(entry['translation'].strip().lower() != entry['key'],
           '§3.5 %r 把 key 当成译文吐回来了' % src)
        ok(entry['lines'] and entry['translation'] == '\n'.join(entry['lines']),
           '§3.6 %r 的 translation 与 lines 不一致（前端只会用 translation）' % src)

    # 多行词条：translation 必须把**所有**义项带上，不许只留第一行（隐藏必报数）
    entry, _ = ecdict_query.lookup_translation('dictionary')
    if entry:
        ok(len(entry['lines']) >= 2,
           '§3.7 dictionary 只剩 %d 行义项（应有多条：`n. 字典…` / `[计] 词典`）'
           % len(entry['lines']))


def ok_bool(v, msg):
    ok(bool(v), msg)
    return bool(v)


# ---------------------------------------------------------------- §4
def check_free_text():
    sec('§4 反向约束：自由文本 / 句子一条都不许命中')
    free = [
        'a small garden tool with a curved blade',
        'of or relating to a house',
        'the act of making something',
        'a kind of tree',
        'plural forms are irregular',
        'an elderly man rented the big red house',
    ]
    for s in free:
        entry, why = ecdict_query.lookup_translation(s)
        ok(entry is None,
           '§4.1 自由文本被当成词条：%r → %r（误伤 = 错译）'
           % (s, (entry or {}).get('translation', '')[:50]))
        ok(why in ('no-key', 'too-long'),
           '§4.2 %r 的 reason 是 %r，应为 no-key / too-long' % (s, why))


# ---------------------------------------------------------------- §5
def check_threshold():
    sec('§5 门槛常量（不查库：--skip-db 时也生效）')
    ok(ecdict_query.MAX_LOOKUP_WORDS == 7,
       '§5.1 MAX_LOOKUP_WORDS 是 %r，不是文档里的 7（改了门槛必须同步本轮实测：'
       '真实命中最多 6 词、整句键从 8 词起）' % (ecdict_query.MAX_LOOKUP_WORDS,))


def check_cap(limit=0):
    sec('§5b 门槛与重叠：全库复算（真实命中不许超过门槛；与模板层重叠必须 0）')
    conn = sqlite3.connect('file:%s?mode=ro' % ECDICT_DB, uri=True)
    try:
        k7 = conn.execute(
            "SELECT word FROM entries WHERE LENGTH(word) - LENGTH(REPLACE(word,' ','')) = 6 "
            "AND translation IS NOT NULL AND translation != '' LIMIT 1").fetchone()
        k8 = conn.execute(
            "SELECT word FROM entries WHERE LENGTH(word) - LENGTH(REPLACE(word,' ','')) = 7 "
            "AND translation IS NOT NULL AND translation != '' LIMIT 1").fetchone()
        keys = {w for (w,) in conn.execute('SELECT word FROM entries')}
    finally:
        conn.close()

    if k7:
        entry, why = ecdict_query.lookup_translation(k7[0])
        ok(entry is not None, '§5.2 %d 词的真实键 %r 被门槛切掉了（reason=%s）'
           % (7, k7[0], why))
    else:
        ok(False, '§5.2 库里找不到 7 词的键（本节空转）')
    if k8:
        entry, why = ecdict_query.lookup_translation(k8[0])
        ok(entry is None and why == 'too-long',
           '§5.3 8 词的键 %r 没有被判成 too-long（reason=%s）' % (k8[0], why))
    else:
        ok(False, '§5.3 库里找不到 8 词的键（本节空转）')

    if limit:
        print('   ⚠️ --limit %d：下面的数只代表这一部分，不构成全库证据' % limit)
    sql = 'SELECT definitions FROM words'
    if limit:
        sql += ' LIMIT %d' % limit

    # 复算**不调 lookup_translation**（铁律 25：独立复算不许调用被测函数）——
    # 2,525,917 次调用意味着 250 万次 sqlite connect，跑不完；而且那样只是把
    # 被测代码跑一遍，证明不了任何事。这里用「键集合 + normalize」（normalize 的
    # 契约已被 §1 单独钉住）独立算一遍，再用 §5.7 抽样跟真函数对账。
    conn = sqlite3.connect('file:%s?mode=ro' % ECDICT_DB, uri=True)
    try:
        # 键集**只收有译文的键**：实测有 20 条键存在但 translation 为空，
        # `lookup_translation` 对它们返回 `no-translation`（不算命中）。
        # 第一版这里收的是全部键，于是复算出 36,683 而真函数只中 36,663 ——
        # 多出来的 20 条正是「有键无译文」，是**复算口径**错了，不是被测代码错了。
        keys = set()
        for w, t in conn.execute('SELECT word, translation FROM entries'):
            if w and ecdict_query._split_lines(t):
                keys.add(w)
    finally:
        conn.close()

    norm = ecdict_query.normalize_lookup
    mn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    total = hits = 0
    maxw = 0
    over = []
    tpl_overlap = []
    pool_hit = []
    pool_miss = []
    try:
        for (raw,) in mn.execute(sql):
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
                total += 1
                k = norm(t)
                if k not in keys:
                    if len(pool_miss) < 400:
                        pool_miss.append(t)
                    continue
                hits += 1
                n = len(k.split())
                maxw = max(maxw, n)
                if len(pool_hit) < 400:
                    pool_hit.append(t)
                if n > ecdict_query.MAX_LOOKUP_WORDS:
                    if len(over) < 5:
                        over.append((t[:50], k))
                if len(tpl_overlap) < 5 and def_template.render(t):
                    tpl_overlap.append(t[:50])
    finally:
        mn.close()

    # 对账样本要**铺开**（铁律 54）：只取前 20 条命中的话，全都来自字母序最前面那几行。
    sample_hit = pool_hit[::max(1, len(pool_hit) // 100)][:100] if pool_hit else []
    sample_miss = pool_miss[::max(1, len(pool_miss) // 50)][:50] if pool_miss else []

    ok(total > 0, '§5.4 一条释义都没扫到（库没挂上？）')
    ok(not over, '§5.5 有真实命中超过 %d 词（门槛在切真数据）：%s'
       % (ecdict_query.MAX_LOOKUP_WORDS, over))
    ok(not tpl_overlap,
       '§5.6 词条层与模板层重叠了（顺序假设失效，得重新排）：%s' % tpl_overlap)

    check_threshold()

    # 抽样对账：上面那套「键集合」口径必须和真函数一致，否则全库数就是自说自话
    bad_hit = [(t, ecdict_query.lookup_translation(t)[1]) for t in sample_hit
               if not ecdict_query.lookup_translation(t)[0]]
    bad_miss = [(t, ecdict_query.lookup_translation(t)[0]) for t in sample_miss
                if ecdict_query.lookup_translation(t)[0]]
    ok(not bad_hit, '§5.7 键集合说命中、lookup_translation 却说不命中：%s' % bad_hit[:3])
    ok(not bad_miss, '§5.8 键集合说没有、lookup_translation 却命中了：%s' % bad_miss[:3])

    print('   释义 %d 条 / 命中 %d（%.3f%%）/ 命中键最长 %d 词 / 模板层重叠 %d'
          % (total, hits, 100.0 * hits / max(total, 1), maxw, len(tpl_overlap)))
    print('   抽样对账：命中 %d 条、未命中 %d 条，两套口径一致'
          % (len(sample_hit), len(sample_miss)))


# ---------------------------------------------------------------- §6
def check_api():
    sec('§6 数据库优先：词条命中时 MT 不许被调用（API 层）')
    import web_api
    from _isolation import tm_off
    tm_off()          # 关掉翻译记忆：本节测的是词条闸门，不测「上一次谁跑过」

    calls = {'n': 0}

    class ExplodingAI:
        model = 'exploding-stub'

        def translate(self, text, source_lang='en', target_lang='zh'):
            calls['n'] += 1
            raise AssertionError('MT 被调用了：%r（库里有这条时不许调）' % text[:40])

    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = ExplodingAI()
    try:
        client = web_api.app.test_client()

        r1 = client.post('/api/translate', json={'text': 'hood'})
        j1 = r1.get_json() or {}
        ok(r1.status_code == 200, '§6.1 词条没返回 200，而是 %d' % r1.status_code)
        ok(j1.get('source') == 'ecdict',
           '§6.2 词条的 source 是 %r，应为 ecdict（说明没走库）' % j1.get('source'))
        ok(j1.get('key') == 'hood', '§6.3 没带 key 字段（没法追责）：%r' % j1.get('key'))
        ok(has_cjk(j1.get('translation')), '§6.4 词条译文不是中文：%r' % j1.get('translation'))
        ok(calls['n'] == 0, '§6.5 词条居然调了 MT %d 次（数据库优先失效）' % calls['n'])

        # 模板层仍排在词条层之前（两层重叠实测 0，但这是**顺序**的断言，不是数据的）
        r2 = client.post('/api/translate', json={'text': 'plural of pie'})
        j2 = r2.get_json() or {}
        ok(j2.get('source') == 'template',
           '§6.6 模板句的 source 变成 %r 了（词条层抢在模板层前面）' % j2.get('source'))

        # 语言对不是 en→zh 时不许套 ECDICT 的中文
        r3 = client.post('/api/translate', json={'text': 'hood', 'target_lang': 'ja'})
        ok(r3.status_code == 503,
           '§6.7 target_lang=ja 时词条层仍生效（%d）—— 会静默给出中文' % r3.status_code)

        # 反向约束：自由文本必须仍然走 MT（桩被调用 → 抛异常 → 503，且 calls 增加）
        before = calls['n']
        r4 = client.post('/api/translate', json={'text': 'a small garden tool with a curved blade'})
        ok(calls['n'] == before + 1,
           '§6.8 自由文本没有走 MT（calls %d → %d）—— 词条层把真句子吞了'
           % (before, calls['n']))
        ok(r4.status_code == 503, '§6.9 MT 抛异常时应 503（判据 4），实际 %d' % r4.status_code)
        j4 = r4.get_json() or {}
        ok(j4.get('success') is False and j4.get('source') == 'unavailable',
           '§6.10 失败时字段不诚实：success=%r source=%r'
           % (j4.get('success'), j4.get('source')))
    finally:
        web_api.AI_HELPER = old_ai


# ---------------------------------------------------------------- §7
def check_mini_dict():
    sec('§7 迷你词典的声明可验：哪些条目仍会真的兜底')
    import web_api
    words = sorted(web_api._MINI_TRANSLATIONS)
    ok(len(words) == 34,
       '§7.1 迷你词典是 %d 条，不是注释里写的 34 条（注释与代码必须一致）' % len(words))
    miss = []
    for w in words:
        entry, why = ecdict_query.lookup_translation(w)
        if not entry:
            miss.append((w, why))
    # 这 3 条是**已知**的缺口：派生词，ECDICT 没有词条，所以它们今天仍会落到迷你词典。
    # 期望值故意写死（不改由 len(words) 推出来）—— 新增一条「不在 ECDICT」的词
    # 必须让这里红一次，否则「只有这 3 条还会兜底」这句话就没人维护了。
    known = sorted({'mishappy', 'nonhappy', 'semihappy'})
    got = sorted(w for w, _ in miss)
    ok(got == known,
       '§7.2 「不在 ECDICT 里、仍会走迷你词典」的条目变了：实际 %s，文档写的是 %s'
       % (got, known))
    print('   %d 条中 %d 条由 ECDICT 先接走；仍可能兜底的：%s'
          % (len(words), len(words) - len(miss), ', '.join(got) or '无'))


# ---------------------------------------------------------------- §8
def check_db_down():
    sec('§8 库被关掉：reason 必须是 db-off，不是 no-key（降级不许说不清）')
    old = ecdict_query.db_path()
    ecdict_query.set_ecdict_db(db_switch.OFF)
    try:
        entry, why = ecdict_query.lookup_translation('hood')
        ok(entry is None, '§8.1 库关掉了还查到了词条：%r' % (entry,))
        ok(why == 'db-off',
           '§8.2 库关掉时 reason 是 %r，应为 db-off（否则日志会把「关了」说成「没有」）' % why)
        ok(db_switch.is_down(why), '§8.3 db_switch.is_down(%r) 不是 True —— 调用点就判不出「库不在」' % why)
    finally:
        ecdict_query.set_ecdict_db(None)
    ok(ecdict_query.db_path() == old, '§8.4 恢复默认路径失败：%r != %r'
       % (ecdict_query.db_path(), old))


# ---------------------------------------------------------------- §9
def check_static():
    sec('§9 结构（静态）：词条分支必须在 AI_HELPER.translate 之前（看函数体，不钉字面）')
    import inspect
    import web_api
    src = inspect.getsource(web_api.api_translate)
    i_dict = src.find('lookup_translation(')
    i_ai = max(src.find('AI_HELPER.translate('),
               src.find('state.ai_helper.translate('),
               src.find('ai_helper.translate('))
    ok(i_dict > 0, '§9.1 api_translate 里找不到 lookup_translation（本节失效）')
    ok(i_ai > 0, '§9.2 api_translate 里找不到 AI_HELPER.translate（本节失效）')
    if i_dict > 0 and i_ai > 0:
        ok(i_dict < i_ai,
           '§9.3 词条分支（@%d）排在 MT（@%d）之后 —— 数据库优先被搬走了' % (i_dict, i_ai))
    # 这层只在 en→zh 内生效：分支必须在那个 if 里（缩进 > 函数体一级）
    lines = src.splitlines()
    dict_line = next((i for i, ln in enumerate(lines) if 'lookup_translation(' in ln), -1)
    if dict_line > 0:
        ok(lines[dict_line].startswith('        '),
           '§9.4 词条分支的缩进是 %d 空格，不在 en→zh 的 if 块里（会静默给出中文）'
           % (len(lines[dict_line]) - len(lines[dict_line].lstrip())))


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-db', action='store_true',
                    help='跳过全库扫描（§1/§2/§3/§4/§6/§7/§8/§9 仍跑）')
    ap.add_argument('--limit', type=int, default=0, help='§5 只扫前 N 行')
    args = ap.parse_args()

    print('词条直查层守卫（V11.65）')
    print('  被测：web_service/ecdict.py 的 lookup_translation + /api/translate 的第 ① 层')

    check_normalize()
    check_keys_unique()
    check_hits()
    check_free_text()
    check_threshold()
    if args.skip_db:
        print('\n   ⚠️ --skip-db：§5b 全库复算**没有跑**，本次结果不构成覆盖率证据。')
    else:
        check_cap(args.limit)
    check_api()
    check_mini_dict()
    check_db_down()
    check_static()

    print('\n' + '=' * 72)
    if FAIL:
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('PASS %d 项，无 FAIL' % PASS[0])
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    sys.exit(main())
