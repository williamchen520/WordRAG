#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.66 守卫：翻译链第 ① 层「术语表」（括号里的术语换成固定中文）。

它是**滤镜**：不决定「要不要翻」，只决定括号里写什么。所以能坏的地方和闸门不同 ——
闸门坏在「该拦没拦」，滤镜坏在「换错了位置 / 换错了对象 / 把真词当标签」：

 1. **表本身不合法**（§1）。键没归一化、译文是空的、两区键重复（`dict.update` 会
    静默覆盖，等于两份真相打架）—— 都在这里挡掉。
 2. **模板层的白名单被顺手放宽**（§2）。`labels` 与 `terms` 共用一个文件，很容易
    图省事把 `terms` 的条目也算进模板层。那会改变 V11.64 已测的覆盖（798,616 条 /
    81.28%），而 V11.64 的守卫看不出「多了几条」这件事。§2 用**指纹**钉住这 32 条。
 3. **把真词当标签**（§3）。`the law of the land` 里的 `law` 不是标签。本层只认
    **括号内整串等于表键**，§3 用一批正反例把这条钉住 —— 这是 `tests/measure_
    glossary_terms.py` §6 人眼核对 30 条 `(law)` 之后定下的判据。
 4. **拼回去的位置错**（§4）。句首 → 前缀；句末要插在句末标点**之前**，
    否则中文里会出现「。（罕用）」。纯标签输入（`(law)` 一条）不许产出空串。
 5. **受控层被 MT 覆盖**（§5，判据 5）。用**回显桩**：桩把收到的英文原样吐回来。
    如果标签没被剥掉就送进去了，响应里就会出现 `law` 这个英文词。反向约束：
    没有标签的句子，桩收到的必须是**原文**（滤镜不许改写无关输入）。
 6. **全库对账**（§6）。独立复算（不调 `plan()`），把「恰好一个标签」的释义数、
    句首/句末分布重新算一遍，与 `docs/VERSION_HISTORY.md` V11.66 的数对账。
 7. **死配置**（§7）。表里有、全库 0 命的条目要报出来（`vulgar` 就是）。
    只报数、不删 —— `labels` 是模板层共用的，删它会动 V11.64。
 8. **顺序被搬动**（§8）。看函数体：`glossary.plan(...)` 必须在
    `AI_HELPER.translate(` **之前**，且送进去的是 `gplan['masked']`（铁律 51）。
 9. **失败伪装成功**（§9）。MT 失败时必须 503 + `success=false`，
    **不许**把「（法律）」这一个标签当译文返回（那是把残缺当完整）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_glossary.py
    ./venv_rag/Scripts/python.exe tests/check_glossary.py --skip-db    # 假绿检验用（§6 不跑）
"""
import argparse
import hashlib
import inspect
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import def_template       # noqa: E402
import glossary           # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

#: V11.64 那 32 条的指纹。**改 `glossary.json` 的 labels 区就要改这个数**，
#: 并且必须重新跑 `tests/check_def_template.py`（覆盖数会变）。
LABELS_FINGERPRINT = '7dda7a5a488f41d6d474f6d34d05d0ab'

#: §6 对账的期望值（`tests/measure_glossary_terms.py` §7 全库实测，2026-10-20）
EXPECT_TOTAL = 2514246       # V11.134 重建后实测（旧值 2525917）
EXPECT_ONE_LABEL = 4871      # V11.134 重建后实测（旧值 5156）
EXPECT_AT_START = 2453       # V11.134 重建后实测（旧值 2775）
EXPECT_MULTI = 82            # V11.134 重建后实测（旧值 75）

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
def check_table():
    sec('§1 表形状：键归一化 / 译文非空且是中文 / 两区不许重复')

    data = glossary._load()
    ok(set(data) >= {'labels', 'terms'}, '§1.1 JSON 缺 labels/terms 区：%r' % sorted(data))
    ok(isinstance(data.get('_readme'), list), '§1.2 表里没有 _readme（可审性没了）')

    for section in ('labels', 'terms'):
        table = data[section]
        bad_key = [k for k in table if k != k.strip().lower()]
        ok(not bad_key, '§1.3 %s 区有未归一化的键：%r' % (section, bad_key[:5]))
        empty = [k for k, v in table.items() if not (v or '').strip()]
        ok(not empty, '§1.4 %s 区有空译文：%r' % (section, empty[:5]))
        ascii_bad = [k for k, v in table.items()
                     if re.search(r'[A-Za-z0-9]', v or '')]
        ok(not ascii_bad, '§1.5 %s 区译文里混了 ASCII 字母数字：%r' % (section, ascii_bad[:5]))
        nocjk = [k for k, v in table.items() if not has_cjk(v)]
        ok(not nocjk, '§1.6 %s 区译文不是中文：%r' % (section, nocjk[:5]))
        paren = [k for k, v in table.items() if '(' in v or '\uff08' in v]
        ok(not paren, '§1.7 %s 区译文自带括号（会拼出「（（废弃））」）：%r' % (section, paren[:5]))

    dup = set(data['labels']) & set(data['terms'])
    ok(not dup, '§1.8 labels 与 terms 键重复（dict.update 会静默覆盖）：%r' % sorted(dup)[:5])

    ok(len(glossary.TERMS) == len(data['labels']) + len(data['terms']),
       '§1.9 TERMS 不是两区之和：%d vs %d'
       % (len(glossary.TERMS), len(data['labels']) + len(data['terms'])))
    # 同义不同键是**允许**的（`rare`/`uncommon` 都是「罕用」），但值必须真的能重复出现
    ok(len(set(glossary.TERMS.values())) < len(glossary.TERMS),
       '§1.10 71 条术语没有一个同义（说明表结构可能被改成了一键一值）')

    # 读不到就要炸，不许退化成空表（空表和「没有固定译法」长得一样）
    try:
        glossary._load(os.path.join(ROOT, 'web_service', 'no_such_glossary.json'))
        ok(False, '§1.11 表文件不存在时 _load 居然没报错（静默降级）')
    except RuntimeError:
        ok(True, '')
    except Exception as e:
        ok(False, '§1.11 表文件不存在时抛了 %s，应为 RuntimeError' % type(e).__name__)


# ---------------------------------------------------------------- §2
def check_single_source():
    sec('§2 单一来源：模板层的 32 条不许被顺手放宽')
    fp = hashlib.md5(json.dumps(glossary.LABELS, sort_keys=True,
                                ensure_ascii=False).encode('utf-8')).hexdigest()
    ok(fp == LABELS_FINGERPRINT,
       '§2.1 模板层标签表变了（指纹 %s ≠ %s）—— 会改变 V11.64 已测覆盖，'
       '改了就重跑 check_def_template 并更新这个指纹' % (fp[:8], LABELS_FINGERPRINT[:8]))
    ok(len(glossary.LABELS) == 32, '§2.2 模板层标签不是 32 条：%d' % len(glossary.LABELS))
    ok(len(glossary.TERMS) > len(glossary.LABELS),
       '§2.3 术语表没有比模板层多收任何条目（terms 区是空的？）')

    # 模板层必须**真的**在用这份表，而不是自己留了一份
    ok(def_template.LABELS is glossary.LABELS,
       '§2.4 def_template.LABELS 不是 glossary.LABELS 同一个对象（又抄了一份？）')
    src = inspect.getsource(def_template)
    leaked = re.findall(r"'obsolete':\s*'废弃'|'by extension':\s*'引申'", src)
    ok(not leaked,
       '§2.5 def_template.py 里又出现了标签字面量：%r（表必须只在 glossary.json 里）' % leaked[:2])
    ok('from glossary import LABELS' in src,
       '§2.6 def_template.py 没有从 glossary 导入 LABELS')


# ---------------------------------------------------------------- §3
def check_plan():
    sec('§3 plan()：只认「括号内整串等于表键」这个受控位置')
    p = glossary.plan('(law) A formal accusation against somebody.')
    ok(p is not None, '§3.1 句首标签没认出来')
    ok(p['masked'] == 'A formal accusation against somebody.',
       '§3.2 没把标签剥干净：%r' % p['masked'])
    ok(p['at_start'] is True, '§3.3 句首没标成 at_start')
    ok(p['zh'] == u'\uff08\u6cd5\u5f8b\uff09', '§3.4 固定中文不对：%r' % p['zh'])
    ok(p['term'] == 'law', '§3.5 命中键不对：%r' % p['term'])

    p = glossary.plan('A planet; (figuratively) fate or luck.')
    ok(p is not None and p['at_start'] is False, '§3.6 句中标签被判成句首了')
    ok(p['masked'].endswith('fate or luck.') and '(figuratively)' not in p['masked'],
       '§3.7 句中标签没剥掉：%r' % p['masked'])

    p = glossary.plan('A crack or (rare) a plank.')
    ok(p['masked'] == 'A crack or a plank.' if p else False,
       '§3.8 剥完留了双空格：%r' % (p or {}).get('masked'))

    # ---- 反例：这些**不许**被当成标签（误伤比漏换糟）
    negatives = [
        ('the law of the land', '句子中间的裸词（不是括号）'),
        ('(laws) Regulations.', '括号里是另一个词（复数形式）'),
        ('(richmonds on wikipedia) A place.', '括号里是表外内容'),
        ('(born in germany) A person.', '括号里是注释，不是标签'),
        ('(something) A thing.', '括号里是配价占位符'),
        ('(law) a; (rare) b', '两个标签：本层不做，交 MT'),
        ('', '空串'),
        ('   ', '纯空白'),
        (None, 'None'),
        ('(law', '括号没闭合'),
    ]
    for text, why in negatives:
        ok(glossary.plan(text) is None, '§3.9 反例被误认成标签：%r（%s）' % (text, why))

    # 大小写与空格不影响取值，但影响输出里绑定的是同一条
    for text, want in [('(Law) A thing.', 'law'),
                       ('( LAW ) A thing.', 'law'),
                       ('(By Extension) A thing.', 'by extension')]:
        p = glossary.plan(text)
        ok(p is not None and p['term'] == want,
           '§3.10 %r 的键应为 %r，实得 %r' % (text, want, (p or {}).get('term')))

    # 纯标签输入：没有散文可翻
    p = glossary.plan('(law)')
    ok(p is not None and p['masked'] == '',
       '§3.11 纯标签输入应得到 masked=""，实得 %r' % (p or {}).get('masked'))

    # 表里每一条都要能被 plan 认出来（表键与匹配口径不许错位）
    broken = []
    for k in glossary.TERMS:
        if glossary.plan('(%s) A thing.' % k) is None:
            broken.append(k)
    ok(not broken, '§3.12 表里的键 plan() 认不出来（键格式与匹配口径错位）：%r' % broken[:5])


# ---------------------------------------------------------------- §4
def check_compose():
    sec('§4 compose()：前缀 / 句末插在标点前 / 纯标签')
    p = glossary.plan('(law) A formal accusation.')
    ok(glossary.compose(p, u'\u5bf9\u67d0\u4eba\u7684\u6b63\u5f0f\u6307\u63a7\u3002')
       == u'\uff08\u6cd5\u5f8b\uff09\u5bf9\u67d0\u4eba\u7684\u6b63\u5f0f\u6307\u63a7\u3002',
       '§4.1 句首标签没拼到前面')

    p = glossary.plan('A planet; (figuratively) fate or luck.')
    got = glossary.compose(p, u'\u4e00\u9897\u884c\u661f\uff1b\u547d\u8fd0\u6216\u8fd0\u6c14\u3002')
    ok(got == u'\u4e00\u9897\u884c\u661f\uff1b\u547d\u8fd0\u6216\u8fd0\u6c14\uff08\u6bd4\u55bb\uff09\u3002',
       '§4.2 句末标签应插在句号**前**，实得 %r' % got)
    ok(u'\u3002\uff08' not in got, '§4.3 出现了「。（」这种中间断句：%r' % got)

    # 没有句末标点时直接接在末尾
    p = glossary.plan('A planet; (figuratively) fate')
    ok(glossary.compose(p, u'\u547d\u8fd0') == u'\u547d\u8fd0\uff08\u6bd4\u55bb\uff09',
       '§4.4 无句末标点时应直接拼接')

    # 纯标签：译文为空也要给出固定中文，不许空串
    p = glossary.plan('(law)')
    ok(glossary.compose(p, '') == u'\uff08\u6cd5\u5f8b\uff09', '§4.5 纯标签输入拼出了空串')
    ok(glossary.compose(p, None) == u'\uff08\u6cd5\u5f8b\uff09', '§4.6 译文为 None 时拼出了空串')

    # 幂等性：拼好的中文里不许再出现原始英文标签
    p = glossary.plan('(obsolete) A word.')
    out = glossary.compose(p, u'\u4e00\u4e2a\u8bcd\u3002')
    ok('obsolete' not in out, '§4.7 拼完还带着原始英文标签：%r' % out)


# ---------------------------------------------------------------- §5
def check_api():
    sec('§5 判据 5：受控层不许被 MT 覆盖（回显桩）')
    import web_api
    from _isolation import tm_off
    tm_off()          # 关掉翻译记忆：本节测的是滤镜，不测「上一次谁跑过」

    seen = []

    class EchoAI:
        """把收到的英文**原样**吐回来。标签若没被剥掉，译文里就会有 `law`。"""
        model = 'echo-stub'

        def translate(self, text, source_lang='en', target_lang='zh'):
            seen.append(text)
            return text

    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = EchoAI()
    try:
        client = web_api.app.test_client()

        r = client.post('/api/translate', json={'text': '(law) A formal accusation.'})
        j = r.get_json() or {}
        ok(r.status_code == 200, '§5.1 带标签的句子没返回 200，而是 %d' % r.status_code)
        ok(j.get('source') == 'ai_qwen', '§5.2 source 应为 ai_qwen，实得 %r' % j.get('source'))
        ok(j.get('glossary') == ['law'], '§5.3 响应没报出用了哪条术语：%r' % j.get('glossary'))
        ok(u'\uff08\u6cd5\u5f8b\uff09' in (j.get('translation') or ''),
           '§5.4 译文里没有固定中文「（法律）」：%r' % j.get('translation'))
        ok('law' not in (j.get('translation') or ''),
           '§5.5 译文里还留着英文 `law` —— 标签没剥就送 MT 了：%r' % j.get('translation'))
        ok(seen and '(law)' not in seen[-1],
           '§5.6 送进 MT 的文本仍带标签：%r' % (seen[-1] if seen else None))
        ok(seen and seen[-1].strip() == 'A formal accusation.',
           '§5.7 送进 MT 的不是剥掉标签后的句子：%r' % (seen[-1] if seen else None))

        # 反向约束：没有标签的句子，桩必须收到**原文**（滤镜不许改写无关输入）
        before = len(seen)
        r2 = client.post('/api/translate', json={'text': 'a small garden tool with a curved blade'})
        j2 = r2.get_json() or {}
        ok(len(seen) == before + 1, '§5.8 无标签句子没走 MT')
        ok(seen[-1] == 'a small garden tool with a curved blade',
           '§5.9 无标签句子送进 MT 的文本被改写了：%r' % seen[-1])
        ok('glossary' not in j2, '§5.10 无标签句子却报了 glossary 字段：%r' % j2.get('glossary'))

        # 纯标签输入：MT 一次都不许调（判据 5 的边界情形）
        class ExplodingAI:
            model = 'exploding-stub'

            def translate(self, text, source_lang='en', target_lang='zh'):
                raise AssertionError('MT 被调用了：%r（整条只有一个括号）' % text[:30])

        web_api.AI_HELPER = ExplodingAI()
        r3 = client.post('/api/translate', json={'text': '(law)'})
        j3 = r3.get_json() or {}
        ok(r3.status_code == 200, '§5.11 纯标签输入没返回 200，而是 %d' % r3.status_code)
        ok(j3.get('source') == 'glossary', '§5.12 纯标签输入 source 应为 glossary，实得 %r'
           % j3.get('source'))
        ok(j3.get('translation') == u'\uff08\u6cd5\u5f8b\uff09',
           '§5.13 纯标签输入的译文不对：%r' % j3.get('translation'))
        web_api.AI_HELPER = EchoAI()

        # 语言对不是 en→zh 时不许套中文标签
        r4 = client.post('/api/translate', json={'text': '(law) A formal accusation.',
                                                 'target_lang': 'ja'})
        j4 = r4.get_json() or {}
        ok(j4.get('glossary') is None,
           '§5.14 target_lang=ja 时仍套了中文标签（静默错译）：%r' % j4.get('glossary'))
        ok(seen and '(law)' in seen[-1],
           '§5.15 target_lang=ja 时标签被剥掉了（不该动）：%r' % (seen[-1] if seen else None))
    finally:
        web_api.AI_HELPER = old_ai


# ---------------------------------------------------------------- §6
def check_full_scan():
    """一次扫描同时供 §6（对账）与 §7（死配置）用 —— 库大，别扫两遍。"""
    sec('§6 全库对账：独立复算（不调 plan()）')
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    total = one = at_start = multi = 0
    paren = re.compile(r'\(([^()]{1,40})\)')
    terms = glossary.TERMS
    counts = {}
    try:
        for (raw,) in conn.execute(
                'SELECT definitions FROM words WHERE definitions IS NOT NULL'):
            try:
                defs = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(defs, list):
                continue
            for d in defs:
                t = d.get('text') if isinstance(d, dict) else d
                if not isinstance(t, str) or not t.strip():
                    continue
                total += 1
                hits = [(m.start(), m.group(1).strip().lower())
                        for m in paren.finditer(t)]
                hits = [(p, k) for p, k in hits if k in terms]
                if not hits:
                    continue
                for _p, k in hits:
                    counts[k] = counts.get(k, 0) + 1
                if len(hits) > 1:
                    multi += 1
                    continue
                one += 1
                if not t[:hits[0][0]].strip():
                    at_start += 1
    finally:
        conn.close()

    print('   释义 %d / 恰好一个标签 %d（句首 %d）/ 多标签 %d'
          % (total, one, at_start, multi))
    ok(total == EXPECT_TOTAL,
       '§6.1 释义总数 %d ≠ 期望 %d（库变了？文档里的数要一起改）' % (total, EXPECT_TOTAL))
    ok(one == EXPECT_ONE_LABEL,
       '§6.2 可处理释义 %d ≠ 期望 %d' % (one, EXPECT_ONE_LABEL))
    ok(at_start == EXPECT_AT_START,
       '§6.3 句首标签 %d ≠ 期望 %d' % (at_start, EXPECT_AT_START))
    ok(multi == EXPECT_MULTI, '§6.4 多标签 %d ≠ 期望 %d' % (multi, EXPECT_MULTI))
    ok(one + multi <= total, '§6.5 分子比总数还大（口径错了）')
    # 覆盖率上限：这是**滤镜**，它贡献的不是命中率，别拿它冒充覆盖
    print('   覆盖率 %.3f%%（这不是命中率 —— 滤镜不决定要不要翻）'
          % (100.0 * one / total))

    # 抽样交叉核对：独立判据 与 plan() 必须同结论（铁律 25 的抽样版）
    print('   §6.6 抽样交叉核对（独立判据 vs plan()）')
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    pool = []
    step = max(1, (total or 1) // 400)
    try:
        i = 0
        for (raw,) in conn.execute(
                'SELECT definitions FROM words WHERE definitions IS NOT NULL'):
            i += 1
            if i % step:
                continue
            try:
                defs = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(defs, list):
                continue
            for d in defs:
                t = d.get('text') if isinstance(d, dict) else d
                if isinstance(t, str) and len(pool) < 200:
                    pool.append(t)
    finally:
        conn.close()

    mismatch = []
    for t in pool:
        hits = [k for k in (m.group(1).strip().lower() for m in paren.finditer(t))
                if k in terms]
        want = (len(hits) == 1)
        if (glossary.plan(t) is not None) != want:
            mismatch.append((t[:60], hits))
    ok(not mismatch,
       '§6.6 plan() 与独立判据不一致 %d 条：%r' % (len(mismatch), mismatch[:3]))
    ok(len(pool) >= 100, '§6.7 抽样只抽到 %d 条（夹具不够，这条断言会空转）' % len(pool))
    return counts


# ---------------------------------------------------------------- §7
def check_dead_terms(counts):
    sec('§7 死配置报数（只报不删 —— labels 是模板层共用的）')
    miss = sorted(k for k in glossary.TERMS if k not in counts)
    print('   一次没命中的条目 %d 条：%s' % (len(miss), '、'.join(miss) or '（无）'))
    low = sorted((v, k) for k, v in counts.items() if v < 20)
    print('   命中 < 20 次的条目 %d 条（V11.64 的口径：算半死配置）' % len(low))
    for v, k in low[:10]:
        print('      %-18s %d' % (k, v))
    # 不断言「0 命中就算死」—— `labels` 的命中数取决于模板层，删它要动 V11.64
    ok(True, '')
    ok(len(glossary.TERMS) - len(miss) > len(glossary.TERMS) // 2,
       '§7.1 过半条目一次没命中（表已经和语料脱节）')


# ---------------------------------------------------------------- §8
def check_static():
    sec('§8 结构：滤镜必须在 MT 之前，且送进去的是剥掉标签的文本')
    src = inspect.getsource(web_api_translate())
    i_plan = src.find('glossary.plan(')
    i_mt = max(src.find('AI_HELPER.translate('),
               src.find('state.ai_helper.translate('),
               src.find('ai_helper.translate('))
    i_mask = src.find("gplan['masked']")
    ok(i_plan >= 0, '§8.1 api_translate 里找不到 glossary.plan(...) 调用')
    ok(i_mt >= 0, '§8.2 api_translate 里找不到 AI_HELPER.translate(...) 调用')
    ok(0 <= i_plan < i_mt, '§8.3 glossary.plan 不在 MT 之前（%d vs %d）' % (i_plan, i_mt))
    ok(i_mask >= 0 and i_mask < i_mt,
       '§8.4 送进 MT 的不是 gplan["masked"]（滤镜可能只算不生效）')
    ok(src.find("startswith('en')") >= 0 and src.find("startswith('zh')") >= 0,
       '§8.5 找不到 en→zh 守卫（标签会套到别的语言对上）')


def web_api_translate():
    import web_api
    return web_api.api_translate


# ---------------------------------------------------------------- §9
def check_fail_visible():
    sec('§9 失败可见：MT 挂了不许把「（法律）」冒充完整译文')
    import web_api

    class BadAI:
        model = 'warning-stub'

        def translate(self, text, source_lang='en', target_lang='zh'):
            return '\u26a0\ufe0f 翻译超时'

    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = BadAI()
    try:
        client = web_api.app.test_client()
        r = client.post('/api/translate', json={'text': '(law) A formal accusation.'})
        j = r.get_json() or {}
        ok(r.status_code == 503, '§9.1 MT 失败时应 503，实际 %d' % r.status_code)
        ok(j.get('success') is False, '§9.2 失败时 success 不是 False：%r' % j.get('success'))
        ok(not j.get('translation'),
           '§9.3 失败时 translation 非空（%r）—— 把半个答案当完整答案'
           % j.get('translation'))
    finally:
        web_api.AI_HELPER = old_ai


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-db', action='store_true',
                    help='跳过 §6/§7 全库扫描（§1–§5/§8/§9 仍跑）')
    args = ap.parse_args()

    print('术语表层守卫（V11.66）')
    print('  被测：web_service/glossary.json + glossary.py 的 plan/compose + /api/translate 的 ① 层')

    check_table()
    check_single_source()
    check_plan()
    check_compose()
    check_api()
    if args.skip_db:
        print('\n   ⚠️ --skip-db：§6 全库对账 / §7 死配置**没有跑**，本次结果不构成覆盖率证据。')
    else:
        check_dead_terms(check_full_scan())
    check_static()
    check_fail_visible()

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
