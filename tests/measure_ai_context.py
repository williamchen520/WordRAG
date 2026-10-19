#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_ai_context.py —— 量「AI 深度分析到底看得到什么」

问题：用户问「AI 分析一个词汇的深度，有没有改进空间」。本脚本不猜，只量三件事：

  A. **AI 层连得到几个库**（代码事实 + 运行时事实各量一遍）
  B. **喂给 AI 的 prompt 有多大、里面有多少条事实**（分层抽样 180 词）
  C. **6 个小库里有多少事实是 AI 永远看不到的**（同一批词，逐个库量命中率）

口径（与被测代码一致，不另造一套）：
  - AI 侧事实 = `AIHelper.query_word_info()` 真正返回的那些字段
    （释义 / 例句 / 关系 / 词素 / 词源），prompt 由 `AIHelper.build_context()` 生成。
  - 小库侧事实 = **直接调 web_service 下各查询模块的公开 getter**
    （`zipf.get_word` / `collocation.get_collocations` / `ecdict.get_reference` /
    `polarity.get_word` / `oewn.get_word` / `us_pron.get_word` / `word_family.get_family`），
    与 `/api/...` 走的是同一条代码路径 —— 不自己写 SQL 另立口径。

用法：
  ./venv_rag/Scripts/python.exe tests/measure_ai_context.py
  ./venv_rag/Scripts/python.exe tests/measure_ai_context.py --per-layer 80
"""
from __future__ import annotations

import argparse
import io
import os
import random
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web_service'))

from console_io import make_console_safe  # noqa: E402

make_console_safe()

import ai_helper  # noqa: E402
import zipf as zipf_q  # noqa: E402
import collocation as colloc_q  # noqa: E402
import ecdict as ecdict_q  # noqa: E402
import polarity as polarity_q  # noqa: E402
import oewn as oewn_q  # noqa: E402
import us_pron as uspron_q  # noqa: E402
import word_family as wf_q  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')

SEED = 20261018


def db(name):
    return os.path.join(DATA, name)


# --------------------------------------------------------------------------- 抽样
def build_sample(per_layer):
    """三层：常用 / 中等 / 生僻。固定 seed，可复现。"""
    rng = random.Random(SEED)

    zf = {}
    try:
        c = sqlite3.connect(db('wordfreq.db'))
        for w, z in c.execute('SELECT word, zipf FROM word_zipf'):
            zf[w] = z
        c.close()
    except Exception as e:  # 库不在也要如实报，不能静默
        print('  !! wordfreq.db 读不了：%s' % e)

    main = sqlite3.connect(MAIN_DB)
    # 只挑「主库里真有词条」的词，且限定为纯字母小写、长度 3-14
    cands = []
    for (w,) in main.execute('SELECT DISTINCT word FROM words'):
        if not w or not w.isascii() or not w.isalpha():
            continue
        lw = w.lower()
        if 3 <= len(lw) <= 14:
            cands.append(lw)
    cands = sorted(set(cands))
    main.close()

    s1 = [w for w in cands if zf.get(w, 0) >= 5.0]
    s2 = [w for w in cands if 3.5 <= zf.get(w, 0) < 4.5]
    s3 = [w for w in cands if zf.get(w, 0) < 2.0]

    out = []
    for name, pool in (('S1 常用', s1), ('S2 中等', s2), ('S3 生僻', s3)):
        if len(pool) > per_layer:
            pick = rng.sample(pool, per_layer)
        else:
            pick = list(pool)
        out.append((name, pick, len(pool)))
    return out


# ------------------------------------------------------------------- A. 连得到几个库
def section_a():
    print()
    print('=' * 78)
    print('A. AI 层连得到几个库')
    print('=' * 78)

    # A-1 代码事实：ai_helper 里出现的小库模块名 / 路径
    src = io.open(os.path.join(ROOT, 'web_service', 'ai_helper.py'),
                  encoding='utf-8').read()
    small = ['collocation', 'ecdict', 'polarity', 'zipf', 'oewn',
             'us_pron', 'word_family']
    print('  A-1  ai_helper.py 里 import 了哪些小库模块：')
    hit = [m for m in small if ('import %s' % m) in src or ('import %s as' % m) in src]
    if hit:
        for m in hit:
            print('        ✅ %s' % m)
    else:
        print('        ❌ 一个都没有（只 import 了 json/re/sqlite3/time/requests/os）')

    # A-2 运行时事实：AIHelper 实例身上有几个 db 路径
    helper = ai_helper.AIHelper(db_path=MAIN_DB)
    paths = [k for k in vars(helper) if k.endswith('db') or k.endswith('_db_path')]
    print('  A-2  AIHelper 实例上的库路径字段：%s' % (paths or '（无）'))
    for k in paths:
        print('        %s = %s' % (k, getattr(helper, k)))

    # A-3 启动参数：web_api 里 AIHelper 传了几个库
    apisrc = io.open(os.path.join(ROOT, 'web_service', 'web_api.py'),
                     encoding='utf-8').read()
    i = apisrc.find('AI_HELPER = AIHelper(')
    print('  A-3  web_api.py 里构造成 AIHelper 的参数：')
    print('        %s' % apisrc[i:i + 200].split(')')[0].replace('\n', ' ')[:180])
    return hit


# --------------------------------------------------------- B/C. prompt 与看不到的事实
AI_Q = '帮我深度分析一下这个单词：它的核心含义、常见搭配、使用频率和记忆方法。'


def count_visible(info):
    """AI 现在真正能看到的事实条数（与 build_context 能打印出来的字段一一对应）"""
    if not info or 'error' in info:
        return None
    md = info.get('metadata', {}) or {}
    rels = info.get('relations', {}) or {}
    return {
        'defs': len(md.get('definitions', []) or []),
        'examples': len(md.get('examples', []) or []),
        'rel_types': len([k for k, v in rels.items() if v]),
        'rel_pairs': sum(len(v) for v in rels.values()),
        'morph': 1 if (md.get('morphemes_by_source') or
                       md.get('etymology_detail_by_source')) else 0,
        'etym': 1 if md.get('etymology_text') else 0,
    }


def _unwrap(r):
    """小库 getter 有两种返回形状：Blueprint 那边包了 `data`，直接调用时是裸 dict。"""
    if isinstance(r, dict) and 'data' in r and isinstance(r['data'], dict):
        return r['data']
    return r if isinstance(r, dict) else {}


def count_hidden(word):
    """7 个小库模块里「AI 看不到」的事实条数。每个库用自己的公开 getter。

    ⚠️ 字段名必须照各 getter 的真实返回结构取，不能想当然：
       `collocation.get_collocations` 返回的是 `left/right × content/function`
       四段（**没有** `items` 这一层），`word_family.get_family` 返回裸 dict。
       第一版我按 `items` 取，于是「搭配命中 0%」—— 那是**测量脚本的字段名写错**，
       不是「库里没有」。空产出必须先怀疑自己的口径（空产出两层守卫）。
    """
    out = {}
    try:
        d = _unwrap(zipf_q.get_word(word))
        out['zipf'] = 1 if (d.get('zipf') is not None) else 0
    except Exception:
        out['zipf'] = 0
    try:
        d = _unwrap(colloc_q.get_collocations(word, limit=8))
        n = 0
        for side in ('left', 'right'):
            grp = d.get(side) or {}
            for g in ('content', 'function'):
                n += len(grp.get(g) or [])
        out['colloc'] = n
    except Exception:
        out['colloc'] = 0
    try:
        d = _unwrap(ecdict_q.get_reference(word))
        n = 0
        if d.get('translation'):
            n += 1
        n += len(d.get('tags') or [])
        n += len(d.get('inflections') or [])
        out['ecdict'] = n
    except Exception:
        out['ecdict'] = 0
    try:
        d = _unwrap(polarity_q.get_word(word))
        out['polarity'] = 1 if (d.get('score') is not None or d.get('polarity')) else 0
    except Exception:
        out['polarity'] = 0
    try:
        d = _unwrap(oewn_q.get_word(word))
        out['oewn'] = len(d.get('synsets') or d.get('senses') or [])
    except Exception:
        out['oewn'] = 0
    try:
        d = _unwrap(uspron_q.get_word(word))
        out['cmudict'] = 1 if (d.get('pron') or d.get('ipa')) else 0
    except Exception:
        out['cmudict'] = 0
    try:
        d = _unwrap(wf_q.get_family(word, limit=20))
        out['family'] = len(d.get('members') or [])
    except Exception:
        out['family'] = 0
    return out


# ------------------------------------------------------------------ 前置就绪检查
def check_ready():
    """空产出两层守卫第 1 层：任何一个小库没就绪就**大声说**，不许当成「命中 0%」。"""
    checks = [
        ('wordfreq (zipf)', zipf_q.is_ready()),
        ('collocations', colloc_q.is_ready()),
        ('ecdict', ecdict_q.is_ready()),
        ('polarity', polarity_q.is_ready()),
        ('oewn', oewn_q.is_ready()),
        ('cmudict', uspron_q.is_ready()),
    ]
    print()
    print('  小库就绪检查（未就绪 = 下面的命中率不可信）：')
    bad = 0
    for name, okv in checks:
        print('    %-20s %s' % (name, '✅ ready' if okv else '❌ NOT READY'))
        if not okv:
            bad += 1
    # word_family 没有 is_ready，用配置后的库路径是否存在来判断
    try:
        wf_q.set_main_db(MAIN_DB)
        wf_q.set_family_db(db('word_family.db'))
        probe = wf_q.get_family('happy', limit=5)
        fam_ok = bool((probe or {}).get('members'))
        print('    %-20s %s（探针 happy → %d 个同族词）'
              % ('word_family', '✅ ready' if fam_ok else '❌ NOT READY',
                 len((probe or {}).get('members') or [])))
        if not fam_ok:
            bad += 1
    except Exception as e:
        print('    %-20s ❌ 探针异常：%s' % ('word_family', e))
        bad += 1
    return bad


# ------------------------------------------------- D. prompt 里「空标题」与「假报已提供」
def section_d(helper, words):
    """量两个「prompt 自己骗自己」的形状：

    D-1 空标题：出现「词素切分（数据库形态学数据）：」但紧跟其后没有任何内容行。
    D-2 假报已提供：【数据边界】里没列「词素切分」，说明判据认为它有 ——
        但 D-1 说明它其实是空的。判据是
        `bool(morphemes_by_source or etymology_detail_by_source)`，
        而 `etymology_detail` 这一列几乎永远非空（哪怕是 `{"morphemes": []}`）。
    """
    print()
    print('=' * 78)
    print('D. prompt 里的「空标题 / 假报已提供」')
    print('=' * 78)

    empty_hdr = 0
    fake_present = 0
    kaikki_infl = 0
    n = 0
    samples = []
    for w in words:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        n += 1
        ctx = helper.build_context(AI_Q, [w], [info])
        lines = [l.rstrip() for l in ctx.split('\n')]

        # D-1 空标题
        for i, l in enumerate(lines):
            if l.strip() == '词素切分（数据库形态学数据）：':
                nxt = ''
                for j in range(i + 1, min(i + 5, len(lines))):
                    if lines[j].strip():
                        nxt = lines[j].strip()
                        break
                if not nxt.startswith(('  ', 'kaikki', 'morpholex', 'etymology_db')) \
                        or nxt.startswith('相关关系') or nxt.startswith('词源：'):
                    empty_hdr += 1
                    if len(samples) < 5:
                        samples.append((w, nxt[:40]))
                break

        # D-2 假报已提供：标题存在（即使空）+ 数据边界里不含「词素切分」
        has_hdr = any(l.strip() == '词素切分（数据库形态学数据）：' for l in lines)
        boundary = ''
        for l in lines:
            if '【数据边界】' in l:
                boundary = l
                break
        if has_hdr and boundary and '词素切分' not in boundary:
            fake_present += 1

        # D-3 「kaikki 词素」里混进屈折形式（Happys / takes / quixotics 之类）
        for l in lines:
            if l.strip().startswith('kaikki 词素：'):
                forms = l.strip()[len('kaikki 词素：'):].split(' + ')
                if forms and forms[0].lower() not in (w.lower(),) \
                        and not forms[0].startswith(w.lower()):
                    kaikki_infl += 1
                break

    print('  抽样 %d 个词：' % n)
    print('    D-1 「词素切分（数据库形态学数据）：」标题下**没有任何内容**的词：%d 个（%.1f%%）'
          % (empty_hdr, 100.0 * empty_hdr / max(n, 1)))
    for w, nxt in samples:
        print('        例：%-14s 标题后紧跟 → %r' % (w, nxt))
    print('    D-2 标题存在、但【数据边界】把「词素切分」当成**已提供**的词：%d 个（%.1f%%）'
          % (fake_present, 100.0 * fake_present / max(n, 1)))
    print('    D-3 「kaikki 词素：」第一项是**屈折形式**（不是词素）的词：%d 个（%.1f%%）'
          % (kaikki_infl, 100.0 * kaikki_infl / max(n, 1)))
    print()
    print('    → D-1/D-2 是同一个根因：`etymology_detail` 列几乎永远是「非空 JSON」，')
    print('      于是「有没有词素数据」被判成了「这一列有没有内容」。')


# ---------------------------------------------------------- E. 快捷提问的落点
def section_e(helper):
    print()
    print('=' * 78)
    print('E. 内置快捷提问 → 路由到哪种问题类型 / AI 有没有数据可用')
    print('=' * 78)
    qs = ['这个单词的词源故事是什么？', '帮我分析这个单词的构词法',
          '推荐几种记忆这个单词的方法', '用这个单词造几个例句',
          '帮我深度分析一下这个单词：它的核心含义、常见搭配、使用频率和记忆方法。']
    for q in qs:
        print('  %-46s → %s' % (q[:44], helper.detect_question_type(q)))
    print()
    print('  注（V11.61 起）：`detect_question_type` 改为 **`re.search` + 匹配跨度最长者胜**。')
    print('      V11.60 及以前用的是 `kw in question_lower`（子串），而 `question_types` 里')
    print('      有 4 条写成了正则（`讲一下.*故事`/`给我.*故事`/`给我.*句`/`什么意思.*上下文`）')
    print('      —— 子串匹配下它们**只有把 `.*` 原样打进问题才命中**，即**意图覆盖为 0**。')
    print('      （注意措辞：不是「实现为 0」—— 字面样本 4/4 都能命中，见')
    print('        `tests/measure_question_type.py` A-1。判据方向写错，结论就会说反。）')
    print('      现在：前 2 条保留（真的成正则）；`给我.*句` → `句子`（原正则要求句首是「给我」，')
    print('      「用 take 造几个句子」就漏了）；`什么意思.*上下文` → 双向（原方向把')
    print('      「这个上下文里什么意思」这种**上下文在前**的说法全漏掉）。')
    print('      ⚠️ 范围要说清：改前**也不影响**这四个内置按钮（它们靠 `故事`/`构词法`/')
    print('      `记忆`/`例句` 命中），但**自由提问**会漏 —— `给我几个句子`→general、')
    print('      `take 在这个上下文里什么意思`→definition（错类型）。')


# ------------------------------------------------- F. V11.49 接入之后：进了多少
def section_f(helper, words, sample=40):
    """V11.49 把 7 个补充库接进来之后，prompt 里到底多了多少东西。

    只报**可复算**的三个数：prompt 字符数的增量、每个来源在抽样里的命中率、
    以及「之前只能答『数据库中没有相关信息』、现在有数据了」的词数。
    """
    print()
    print('=' * 78)
    print('F. V11.49 接入补充库之后（同一批 %d 个词）' % min(sample, len(words)))
    print('=' * 78)
    # ⚠️ 不能取 `words[:sample]` —— `allwords` 是按层拼的，前 40 个正好全是 S1 常用层，
    #    常用词在哪儿都命中，量出来的命中率会虚高（等于拿最好的样本自我安慰）。
    #    等距跨层抽：三层各出三分之一。
    step = max(1, len(words) // sample)
    picks = words[::step][:sample]
    before = after = 0
    hits = {k: 0 for k in ('ecdict', 'zipf', 'colloc', 'family', 'oewn',
                           'cmudict', 'polarity')}
    gained = 0
    for w in picks:
        info = helper.query_word_info(w)
        if not info or 'error' in info:
            continue
        c0 = helper.build_context(AI_Q, [w], [info])
        ex = helper._query_extra_sources(w)     # noqa: SLF001 —— 测量脚本，就是要走内部
        c1 = helper.build_context(AI_Q, [w], [info], extras={w: ex})
        before += len(c0)
        after += len(c1)
        for k in hits:
            d = ex.get(k) or {}
            if not d.get('__error__') and (d.get('found') or
                                           (k == 'family' and d.get('members'))):
                hits[k] += 1
        # 「之前一个补充事实都没有、现在有了」的词
        if '【补充数据】（以下同样' in c1 and '【补充数据】（以下同样' not in c0:
            gained += 1
    n = max(len([w for w in picks]), 1)
    print('  prompt 字符：%d → %d（均值 +%d，+%.0f%%）'
          % (before // n, after // n, (after - before) // n,
             100.0 * (after - before) / max(before, 1)))
    print('  抽样里「补充数据这一节从无到有」的词：%d / %d' % (gained, len(picks)))
    print()
    print('  各来源命中率（与 §C 同源、同口径，可直接对账）：')
    for k in hits:
        print('    %-10s %3d / %-3d  %5.1f%%'
              % (k, hits[k], len(picks), 100.0 * hits[k] / max(len(picks), 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--per-layer', type=int, default=60)
    ap.add_argument('--with-extras', action='store_true',
                    help='额外量一节「V11.49 接入之后进了多少」（默认不跑，省时间）')
    args = ap.parse_args()

    print('=' * 78)
    print('measure_ai_context —— AI 深度分析「看得到什么 / 看不到什么」')
    print('=' * 78)
    print('主库：%s' % MAIN_DB)

    section_a()

    not_ready = check_ready()
    if not_ready:
        print()
        print('  !! 有 %d 个小库未就绪 —— 下面的命中率只代表「本次能读到多少」，'
              '不代表库里真没有。' % not_ready)

    layers = build_sample(args.per_layer)
    print()
    print('=' * 78)
    print('B. 抽样（seed=%d，每层 %d 词）' % (SEED, args.per_layer))
    print('=' * 78)
    for name, pick, pool in layers:
        print('  %s：池子 %d，取 %d' % (name, pool, len(pick)))

    helper = ai_helper.AIHelper(db_path=MAIN_DB)

    print()
    print('=' * 78)
    print('C. 喂给 AI 的事实  vs  库里存在但 AI 看不到的事实')
    print('=' * 78)

    hdr = ('%-9s' % '层') + ''.join('%9s' % k for k in
          ('词数', '释义', '例句', '关系对', '词素', '词源', 'prompt字符'))
    print('  ' + hdr)
    print('  ' + '-' * (len(hdr)))

    grand = {'n': 0, 'defs': 0, 'examples': 0, 'rel_pairs': 0, 'morph': 0,
             'etym': 0, 'chars': 0}
    hsum = {k: 0 for k in ('zipf', 'colloc', 'ecdict', 'polarity', 'oewn',
                           'cmudict', 'family')}
    hhit = {k: 0 for k in hsum}
    empty_ctx = 0

    for name, pick, _pool in layers:
        n = len(pick)
        vis = {k: 0 for k in ('defs', 'examples', 'rel_pairs', 'morph', 'etym')}
        chars = 0
        for w in pick:
            info = helper.query_word_info(w)
            v = count_visible(info)
            if v is None:
                continue
            for k in vis:
                vis[k] += v[k]
            ctx = helper.build_context(AI_Q, [w], [info])
            chars += len(ctx)
            if not v['defs'] and not v['examples'] and not v['rel_pairs']:
                empty_ctx += 1
            h = count_hidden(w)
            for k in hsum:
                hsum[k] += h[k]
                if h[k]:
                    hhit[k] += 1

        row = ('%-9s' % name) + ('%9d' % n) + ('%9.1f' % (vis['defs'] / max(n, 1))) \
            + ('%9.1f' % (vis['examples'] / max(n, 1))) \
            + ('%9.1f' % (vis['rel_pairs'] / max(n, 1))) \
            + ('%9.0f%%' % (100.0 * vis['morph'] / max(n, 1))) \
            + ('%9.0f%%' % (100.0 * vis['etym'] / max(n, 1))) \
            + ('%9d' % (chars // max(n, 1)))
        print('  ' + row)
        grand['n'] += n
        for k in vis:
            grand[k] += vis[k]
        grand['chars'] += chars

    g = grand
    print('  ' + '-' * (len(hdr)))
    print('  ' + ('%-9s' % '合计/均值') + ('%9d' % g['n'])
          + ('%9.1f' % (g['defs'] / max(g['n'], 1)))
          + ('%9.1f' % (g['examples'] / max(g['n'], 1)))
          + ('%9.1f' % (g['rel_pairs'] / max(g['n'], 1)))
          + ('%9.0f%%' % (100.0 * g['morph'] / max(g['n'], 1)))
          + ('%9.0f%%' % (100.0 * g['etym'] / max(g['n'], 1)))
          + ('%9d' % (g['chars'] // max(g['n'], 1))))

    print()
    print('  小库里「有数据但 AI 完全看不到」的量（同一批 %d 个词）：' % grand['n'])
    print('    %-12s %10s %12s %14s' % ('库', '命中词数', '命中率', '累计事实条数'))
    for k in ('zipf', 'colloc', 'ecdict', 'polarity', 'oewn', 'cmudict', 'family'):
        print('    %-12s %10d %11.1f%% %14d'
              % (k, hhit[k], 100.0 * hhit[k] / max(grand['n'], 1), hsum[k]))
    tot_hidden = sum(hsum.values())
    print()
    print('    ⚠️ 下面这个「占比」**只能当参考，不能当结论** —— 分子里「关系对」有 %d 条、'
          '占了绝大多数（主库 relations 表 494 万行），' % grand['rel_pairs'])
    print('       把「条数」混在一起比，会被关系对这一个类目稀释掉。'
          '真正的结论要看**维度**：')
    print()
    print('    AI 能说上话的维度（主库）：释义 / 例句 / 关系 / 词素切分 / 词源  = 5 类')
    print('    AI 完全看不见的维度（小库）：')
    print('      ① 语料词频档位（zipf）—— 「这个词常不常用」答不了')
    print('      ② 真实语料搭配（collocations）—— 「常见搭配是什么」答不了，')
    print('         而快捷提问里就有一条「用这个单词造几个例句」')
    print('      ③ 中文释义 / 标签 / 变形（ecdict）—— 回答用中文，却拿不到中文释义')
    print('      ④ 情感倾向（polarity）—— 「褒义还是贬义」答不了')
    print('      ⑤ WordNet 义项与语义域（oewn）')
    print('      ⑥ 音节数 / 美式发音（cmudict）')
    print('      ⑦ 同族词规模（word_family）—— 「记住一个带出一串」答不了')
    print('      = 7 类整类缺失，命中率见上表')
    print()
    print('    小库累计「有数据但 AI 看不到」的事实：%d 条' % tot_hidden)
    print('    主库里释义/例句/关系全空的词：%d / %d（这些词 AI 只能答「数据库中没有相关信息」）'
          % (empty_ctx, grand['n']))

    # 空产出两层守卫第 2 层：整列为 0 就点名，不许静默
    zero_cols = [k for k, v in hsum.items() if v == 0]
    if zero_cols:
        print()
        print('    !! 整列为 0 的库：%s' % '、'.join(zero_cols))
        print('       —— 这要么是库真没数据，要么是**测量脚本取错了返回结构的字段名**。'
              '必须二选一查清，不许当作「0%」报出去。')

    allwords = [w for _n, pick, _p in layers for w in pick]
    section_d(helper, allwords)
    section_e(helper)
    if args.with_extras:
        section_f(helper, allwords)


if __name__ == '__main__':
    main()
