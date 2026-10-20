# -*- coding: utf-8 -*-
"""T10 第 11 项「跨语言对应」落地前的量测（只读，不写任何库）。

路线图 §17 已经量完了「有没有数据」（并集 132,583 词 = 9.38%，前 1000 词 83.3%）。
这一份量的是**另一件事**：数据能不能被解析成「一行能读的注记」。

§17 没量、而落地时必须知道的：
  A 模板的参数位置（`cog` 与 `inh` 的 args 位置不同，`doublet` 根本不是跨语言）
  B 语言名从哪来（`expansion` 只有 36–71% 以 term 结尾；语言码有 23,342 个，
    手写映射不可能）—— 本脚本试「用已知 term 在 expansion 里定位前缀」
  C 各支的去重语言名分布 → 中文映射表需要写多少条才能覆盖绝大多数
  D 三种展示（直接来源 / 同源 / 语言链）各自的词级覆盖，含词频加权
  E 渲染样本（top 40 常用词，人眼读一遍才算过）
  F 体积增量（对照整条响应）

用法：
    ./venv_rag/Scripts/python.exe tests/measure_origin_line.py
    ./venv_rag/Scripts/python.exe tests/measure_origin_line.py --quick   # 跳过词频加权
"""
import collections
import json
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
WORDfreq = os.path.join(ROOT, 'data', 'wordfreq.db')

W = 78

# ── 模板 → 关系。这是**唯一**一张「哪些模板算跨语言来源」的清单 ────────────
# 被排除的，各有具体理由（不是漏了）：
#   doublet   「Doublet of pica and speight」—— 同语言内部的同源双式词，
#             args["2"] 是**词**不是语言码（实测 code=pica/verb/August），
#             当成来源会渲染出「借自 pica」这种错话。
#   af        词缀（affix）拼装，不是「从哪种语言来」。
#   etymon     词源树模板，expansion 是多行树（13,844 条里只有 5 条能被解析），
#             信息已在 `inh`/`der` 里，重复。
#   der        **保留但降权**：它只说「派生自」，103,473 条里大量是
#             「Latin dīcō + -tiō」这种构词，不代表借词。
TEMPLATE_REL = {
    'inh': ('inherit', '继承'),
    'bor': ('borrow', '借自'),
    'bor+': ('borrow', '借自'),
    'lbor': ('borrow', '借自'),      # learned borrowing 学术借词
    'slbor': ('borrow', '借自'),     # semi-learned
    'obor': ('borrow', '借自'),      # orthographic
    'cal': ('calque', '仿译'),
    'der': ('derive', '派生自'),
    'cog': ('cognate', '同源'),
}
# 直接来源按这个优先级取（第一顺位命中即止）
DIRECT_ORDER = ['inherit', 'borrow', 'calque', 'derive']

GLOSS_OPEN = '（(“"\''


def head(t):
    print()
    print('=' * W)
    print(t)
    print('=' * W)


def human(n):
    return '{:,}'.format(n)


# ── 按模板名取 (语言码, 外文词)。**位置不同是实测的，不是猜的** ──────────
def template_code_term(name, args):
    if not isinstance(args, dict):
        return None, None
    if name == 'cog':
        # {1: 语言码, 2: 词, t: 释义}  —— args["1"] 是**对方**语言
        return args.get('1'), args.get('2')
    # inh / bor / bor+ / cal / der / lbor...：{1: 本语言, 2: 来源语言, 3: 词}
    return args.get('2'), args.get('3')


def split_lang_name(expansion, term):
    """从 `expansion` 里切出语言名。

    `expansion` 的形状是 `<语言名> <词>[(转写, "释义")]`，例如
        Middle English dixionare
        Hindi पाई (pāī, “low-denomination coin”)
        Middle English                      ← term 为 "-"（只有语言，没有词）

    **不能用「以 term 结尾」判**：带转写括号的（Hindi / Yiddish / Gothic 全是）
    会全部失败，实测只 36–71% 命中。用「term 在 expansion 里出现的位置」切前缀，
    对这些形状都对。
    """
    if not expansion:
        return ''
    exp = str(expansion).strip()
    t = (term or '').strip()
    if t and t not in ('-', '—'):
        i = exp.find(t)
        if i > 0:
            return exp[:i].strip()
        if exp == t:
            return ''
        return ''          # 定位不到就不猜（宁可丢，不出错名）
    # 没有外文词：整串就是语言名（"Middle English"）
    return exp


# ─────────────────────────────────────── 全表扫一遍，攒两支
def scan():
    db = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    db.execute('PRAGMA query_only=ON')

    by_word = collections.defaultdict(lambda: {'tpl': [], 'db': None})
    tpl_name_cnt = collections.Counter()
    tpl_parsed = collections.Counter()
    tpl_total = collections.Counter()
    code_cnt = collections.Counter()
    name_cnt = collections.Counter()          # 模板支切出来的语言名
    db_name_cnt = collections.Counter()       # etymology_db 支的 origin_language
    bad_rows = 0

    t0 = time.time()
    for word, source, det in db.execute(
            'SELECT word, source, etymology_detail FROM words '
            'WHERE etymology_detail IS NOT NULL'):
        if not det:
            continue
        try:
            o = json.loads(det)
        except Exception:
            bad_rows += 1
            continue
        if not isinstance(o, dict):
            continue
        key = (word or '').lower()

        if source == 'etymology_db':
            ol = (o.get('origin_language') or '').strip()
            forms = o.get('origin_forms') or []
            if ol:
                db_name_cnt[ol] += 1
            # ⚠️ 只留 origin_language / origin_forms。`language_chain` 只统计不采用 ——
            # 它的顺序不可靠（`school` = Proto-West Germanic → Proto-Indo-European 倒着走，
            # `email` 十条乱序），且与直接来源高度重叠，§D 会量出它只多 1.5pp。
            if ol:
                slot = by_word[key]['db']
                if slot is None or not slot['lang']:
                    by_word[key]['db'] = {'lang': ol, 'forms': forms}
            continue

        # kaikki / 其它源：模板
        for tp in (o.get('etymology_templates') or []):
            nm = tp.get('name')
            if nm not in TEMPLATE_REL:
                continue
            tpl_name_cnt[nm] += 1
            tpl_total[nm] += 1
            code, term = template_code_term(nm, tp.get('args') or {})
            if code:
                code_cnt[code] += 1
            name = split_lang_name(tp.get('expansion'), term)
            if not code or not name:
                continue
            tpl_parsed[nm] += 1
            name_cnt[name] += 1
            rel = TEMPLATE_REL[nm][0]
            by_word[key]['tpl'].append((rel, name, str(term or '').strip()))

    print('  全表扫描 %.1fs，坏 JSON %d 行；有数据的词形 %s'
          % (time.time() - t0, bad_rows, human(len(by_word))))
    db.close()
    return (by_word, tpl_name_cnt, tpl_parsed, tpl_total,
            code_cnt, name_cnt, db_name_cnt)


# ─────────────────────────────────────── A/B 解析可行性
def section_ab(pack):
    by_word, tpl_name_cnt, tpl_parsed, tpl_total, code_cnt, name_cnt, db_name_cnt = pack

    head('A. 模板名分布（哪些算跨语言来源，哪些必须排除）')
    print('  %-10s %12s %14s %10s' % ('模板', '条数', '解析出语言名', '占比'))
    print('  ' + '-' * 50)
    for nm, n in tpl_name_cnt.most_common():
        rel, zh = TEMPLATE_REL[nm]
        p = tpl_parsed[nm]
        print('  %-10s %12s %14s %9.1f%%   → %s'
              % (nm, human(n), human(p), 100.0 * p / max(n, 1), zh))
    print()
    print('  被排除的：doublet（args["2"] 是词不是语言码，会渲染成「借自 pica」）、')
    print('            af（词缀拼装）、etymon（词源树，13,844 条只有 5 条可解析）')

    head('B. 语言名从哪来：`expansion` 切前缀（已知 term，不猜后缀）')
    tot = sum(tpl_total.values())
    ok = sum(tpl_parsed.values())
    print('  可解析 %s / %s = **%.2f%%**（分母 = 上面九种模板的条数）'
          % (human(ok), human(tot), 100.0 * ok / max(tot, 1)))
    print('  语言码去重 %s 个（比语言名多一个数量级 —— 手写码表不可行）'
          % human(len(code_cnt)))
    print('  切出的语言名去重 %s 个' % human(len(name_cnt)))
    print()
    print('  模板支语言名 top 20：')
    for nm, n in name_cnt.most_common(20):
        print('    %-26s %8s' % (nm, human(n)))
    print()
    print('  etymology_db 支 `origin_language` 去重 %d 个；top 12：'
          % len(db_name_cnt))
    for nm, n in db_name_cnt.most_common(12):
        print('    %-26s %8s' % (nm, human(n)))
    print()
    for topn in (30, 60, 100, 200):
        a = sum(v for _k, v in name_cnt.most_common(topn)) / max(sum(name_cnt.values()), 1)
        b = sum(v for _k, v in db_name_cnt.most_common(topn)) / max(sum(db_name_cnt.values()), 1)
        print('  top %-4d 覆盖：模板支 %5.1f%% / db 支 %5.1f%%' % (topn, 100 * a, 100 * b))


# ─────────────────────────────────────── D 三种展示的覆盖
def build_origin(info):
    """把一支词的所有行合成一条 origin。**纯函数**，与落地代码同逻辑。

    三条来自实测的取舍（见 §H/§I/§J/§K）：
      · 引导语必须剥（5.3% 的语言名带「Borrowed from」）；
      · term 为 "-" 的 6.5% 必须丢（`take` 会渲染成「同源 Icelandic -」）；
      · **词源链不展示**：`language_chain` 顺序不可靠（`school` = Proto-West Germanic
        → Proto-Indo-European 是倒着走的，`email` 十条乱序），而且它与直接来源高度重叠
        （前 1000 词：直接来源 83.1% / 三行并集 84.6%，链只多 1.5pp）。展示一条顺序错的
        「链」比不展示更糟。
    """
    tpl = []
    for rel, name, term in (info['tpl'] or []):
        clean = strip_boilerplate(name)[0]
        t = (term or '').strip()
        if not clean or t in ('', '-', '—', '–'):
            continue
        tpl.append((rel, clean, t))
    db = info['db'] or {}

    direct = None
    for rel in DIRECT_ORDER:
        for r, name, term in tpl:
            if r == rel:
                direct = {'rel': rel, 'lang': name, 'term': term}
                break
        if direct:
            break

    # db 支兜底：origin_language == English 的**弃用**
    # （40.7% 是这个值，语义是「英语内部派生」—— `happy` 会渲染成「借自 英语 -y」）
    if direct is None and db.get('lang') and db['lang'] != 'English':
        forms = [f for f in (db.get('forms') or []) if f and f.strip() not in ('-', '—', '–')]
        if forms:
            direct = {'rel': 'derive', 'lang': db['lang'], 'term': forms[0]}

    # 同源：只取 cog，按语言去重，跳过「英语自己」，最多 3 条
    cognates, seen = [], set()
    for r, name, term in tpl:
        if r != 'cognate' or name in seen or name == 'English':
            continue
        seen.add(name)
        cognates.append({'lang': name, 'term': term})
        if len(cognates) >= 3:
            break

    return {'direct': direct, 'cognates': cognates}


def section_d(by_word):
    head('D. 展示内容的词级覆盖（词形 = lower(word) 去重）')
    dist = len(by_word)
    n_direct = n_cog = n_any = 0
    via = collections.Counter()
    names = collections.Counter()
    for w, info in by_word.items():
        o = build_origin(info)
        if o['direct']:
            n_direct += 1
            via[o['direct']['rel']] += 1
            names[o['direct']['lang']] += 1
        if o['cognates']:
            n_cog += 1
            for c in o['cognates']:
                names[c['lang']] += 1
        if o['direct'] or o['cognates']:
            n_any += 1
    print('  有数据的词形 %s' % human(dist))
    print('  · 直接来源 %s（%.2f%%）  按关系：%s'
          % (human(n_direct), 100.0 * n_direct / dist, dict(via)))
    print('  · 同源     %s（%.2f%%）' % (human(n_cog), 100.0 * n_cog / dist))
    print('  · 至少一行 %s（%.2f%%）' % (human(n_any), 100.0 * n_any / dist))
    print()
    print('  会显示出来的语言名去重 %s 个；top 40：' % human(len(names)))
    tot = sum(names.values())
    for nm, n in names.most_common(40):
        print('    %-28s %8s' % (nm, human(n)))
    for topn in (30, 60, 100):
        print('  top %-4d 覆盖显示次数 %.1f%%'
              % (topn, 100.0 * sum(v for _k, v in names.most_common(topn)) / tot))

    if '--quick' in sys.argv:
        print('\n  （--quick：跳过词频加权）')
        return
    try:
        wf = sqlite3.connect('file:%s?mode=ro' % WORDfreq, uri=True)
        wf.execute('PRAGMA query_only=ON')
        top = [w.lower() for (w,) in wf.execute(
            'SELECT word FROM word_zipf ORDER BY zipf DESC')]
        wf.close()
    except Exception as e:
        print('  （wordfreq 不可用：%s）' % e)
        return
    print()
    print('  %-8s %9s %9s %9s' % ('前 N 词', '直接来源', '同源', '至少一行'))
    for n in (1000, 5000, 10000, 20000):
        sub = top[:n]
        a = b = c = 0
        for w in sub:
            info = by_word.get(w)
            if not info:
                continue
            o = build_origin(info)
            a += bool(o['direct'])
            b += bool(o['cognates'])
            c += bool(o['direct'] or o['cognates'])
        print('  %-8d %8.1f%% %8.1f%% %8.1f%%'
              % (n, 100.0 * a / n, 100.0 * b / n, 100.0 * c / n))


# ─────────────────────────────────────── E 渲染样本
# ─────────────────────────────────────── H 名称卫生
# `expansion` 里 `bor` 的渲染是「Borrowed from New Latin biologia」——
# 语言名前面带一句英文引导语。第一轮量测里 `biology` 被渲染成
# 「借自 Borrowed from New Latin biologia」，必须先剥掉。
BOILERPLATE = (
    'Learned borrowing from ', 'Semi-learned borrowing from ',
    'Orthographic borrowing from ', 'Borrowed from ', 'Inherited from ',
    'Derived from ', 'Calque of ', 'Adapted borrowing of ', 'From ',
    'Unadapted borrowing from ', 'Doublet of ',
)


def strip_boilerplate(name):
    n = (name or '').strip()
    for pre in BOILERPLATE:          # 长的在前，避免「Borrowed from」先吃掉
        if n.startswith(pre):
            return n[len(pre):].strip(), pre.strip()
    return n, ''


def section_h(by_word):
    head('H. 名称卫生：引导语 / 空词 / 循环 / 脏字符（第一轮样本暴露的四个坑）')
    raw_names = collections.Counter()
    boiler = collections.Counter()
    term_dash = 0
    term_empty = 0
    circular = collections.Counter()
    dirty = collections.Counter()
    total = 0
    for w, info in by_word.items():
        for rel, name, term in info['tpl']:
            total += 1
            raw_names[name] += 1
            clean, pre = strip_boilerplate(name)
            if pre:
                boiler[pre] += 1
            t = (term or '').strip()
            if t in ('-', '—', '–'):
                term_dash += 1
            elif not t:
                term_empty += 1
            elif t.lower() == w:
                circular[rel] += 1
            if any(ch in t for ch in '<>:[]'):
                dirty[rel] += 1
    print('  模板条数 %s' % human(total))
    print('  带英文引导语的语言名 %s 条（%.1f%%）：%s'
          % (human(sum(boiler.values())), 100.0 * sum(boiler.values()) / total,
             dict(boiler.most_common(6))))
    print('  term 为 "-" 的 %s 条（%.1f%%）—— 只有语言，没有外文词'
          % (human(term_dash), 100.0 * term_dash / total))
    print('  term 为空 %s 条' % human(term_empty))
    print('  **term == 本词**（循环）%s 条：%s'
          % (human(sum(circular.values())), dict(circular.most_common())))
    print('  term 含 < > : [ ] 的 %s 条：%s'
          % (human(sum(dirty.values())), dict(dirty.most_common())))
    print()
    print('  引导语 top 6：%s' % dict(boiler.most_common(6)))


# ─────────────────────────────────────── I 一词多源
def section_i(by_word):
    head('I. 一词多源：一个词形有几个**不同**的直接来源（决定要不要多行）')
    dist = collections.Counter()
    multi = []
    for w, info in by_word.items():
        seen = []
        for rel, name, term in info['tpl']:
            if rel not in ('inherit', 'borrow', 'calque'):
                continue
            key = (strip_boilerplate(name)[0], (term or '').lower())
            if key not in seen:
                seen.append(key)
        dist[len(seen)] += 1
        if len(seen) > 1 and len(multi) < 8:
            multi.append((w, seen[:4]))
    print('  按 inherit/borrow/calque 计（不含 der —— 它太泛，§K 单量）：')
    for k in sorted(dist):
        print('    %d 个不同来源：%s 词' % (k, human(dist[k])))
    print()
    print('  多于一个的样本：')
    for w, seen in multi:
        print('    %-14s %s' % (w, ' / '.join('%s %s' % x for x in seen)))


# ─────────────────────────────────────── J 同源排序
def section_j(by_word):
    head('J. 同源排序：主要语言在 cog 列表里排第几（决定要不要重排）')
    MAJOR = {'German': 'de', 'Dutch': 'nl', 'French': 'fr', 'Latin': 'la',
             'Ancient Greek': 'grc', 'Italian': 'it', 'Spanish': 'es',
             'Old English': 'ang', 'Middle English': 'enm'}
    pos = collections.defaultdict(list)
    n_cog = 0
    lens = collections.Counter()
    for w, info in by_word.items():
        cogs = [(name, term) for rel, name, term in info['tpl'] if rel == 'cognate']
        if not cogs:
            continue
        n_cog += 1
        lens[min(len(cogs), 8)] += 1
        seen = []
        for name, term in cogs:
            if name not in seen:
                seen.append(name)
        for i, name in enumerate(seen[:6], 1):
            if name in MAJOR:
                pos[name].append(i)
    print('  有 cog 的词 %s；每条 cog 数分布（8 表示 ≥8）：%s'
          % (human(n_cog), dict(sorted(lens.items()))))
    print()
    print('  %-16s %8s %10s' % ('语言', '出现词数', '中位位置'))
    for name in MAJOR:
        lst = sorted(pos[name])
        if not lst:
            continue
        print('  %-16s %8d %10s' % (name, len(lst), lst[len(lst) // 2]))
    print()
    print('  → 前 3 位被苏格兰语/弗里西语系占满（`free` = Scots / North Frisian /')
    print('    Saterland Frisian），德语荷兰语在很后面。源序不是「对中文读者有用的序」。')


# ─────────────────────────────────────── K der 的质量
def section_k(by_word):
    head('K. `der`（派生自）的质量：43% 的直接来源来自它，但它最泛')
    n = ok = 0
    circ = 0
    same_lang = collections.Counter()
    for w, info in by_word.items():
        for rel, name, term in info['tpl']:
            if rel != 'derive':
                continue
            n += 1
            clean = strip_boilerplate(name)[0]
            same_lang[clean] += 1
            if (term or '').lower() == w:
                circ += 1
    print('  der 条数 %s；其中 term == 本词（自己派生自己）%s（%.1f%%）'
          % (human(n), human(circ), 100.0 * circ / max(n, 1)))
    print('  der 的语言 top 8：%s' % dict(same_lang.most_common(8)))
    print('  → 若循环率高，说明 der 大量是「同语言内部构词」，展示成「派生自 X」会误导。')


SAMPLES = ['dictionary', 'free', 'biology', 'happy', 'telephone', 'computer',
           'knight', 'window', 'flower', 'money', 'coffee', 'tea', 'music',
           'school', 'beautiful', 'strong', 'water', 'night', 'book', 'run',
           'take', 'love', 'great', 'small', 'light', 'friend', 'church',
           'bank', 'garden', 'war', 'peace', 'science', 'medicine', 'piano',
           'shampoo', 'robot', 'email', 'internet', 'train', 'doctor']


def section_e(by_word):
    head('E. 渲染样本（top 40 常用词，人眼读一遍才算过）')
    miss = []
    for w in SAMPLES:
        info = by_word.get(w)
        if not info:
            miss.append(w)
            continue
        o = build_origin(info)
        parts = []
        if o['direct']:
            d = o['direct']
            rel_zh = dict((v[0], v[1]) for v in TEMPLATE_REL.values())[d['rel']]
            parts.append('%s %s%s' % (rel_zh, d['lang'],
                                      (' ' + d['term']) if d['term'] else ''))
        if o['cognates']:
            parts.append('同源 ' + ' · '.join(
                '%s %s' % (c['lang'], c['term']) for c in o['cognates']))
        print('  %-12s %s' % (w, '　｜　'.join(parts) if parts else '(空)'))
    print()
    print('  没有数据的样本：%s' % (', '.join(miss) if miss else '(无)'))


# ─────────────────────────────────────── F 体积
def section_f(by_word):
    head('F. 体积（落地后每个词条多下发的字节）')
    sizes = []
    for w, info in by_word.items():
        o = build_origin(info)
        if not (o['direct'] or o['cognates']):
            continue
        sizes.append(len(json.dumps(o, ensure_ascii=False).encode('utf-8')))
    if not sizes:
        print('  （没有可展示的 origin）')
        return
    sizes.sort()
    n = len(sizes)
    print('  有 origin 的词 %s；每条约 %.0f B（中位 %d / p95 %d / 最大 %d）'
          % (human(n), sum(sizes) / n, sizes[n // 2],
             sizes[int(n * 0.95)], sizes[-1]))
    print('  对照：V11.62 实测 12 个常用词整条响应 2,430 KB（均 202 KB/词），')
    print('        `etymology_detail` 原为 64.5 KB = 2.7%。origin 比它小一个量级。')


def main():
    head('T10 第 11 项「跨语言对应」落地前量测（只读）')
    print('  库：%s' % os.path.relpath(DB, ROOT))
    pack = scan()
    section_ab(pack)
    section_h(pack[0])
    section_i(pack[0])
    section_j(pack[0])
    section_k(pack[0])
    section_d(pack[0])
    section_e(pack[0])
    section_f(pack[0])
    head('G. 结论')
    print('  ① 解析路线：`expansion` 切前缀（已知 term），不是「以 term 结尾」—— 后者只有 36–71%。')
    print('  ② 语言码 23,342 个 → 不做码表；直接用 expansion 里的语言名。')
    print('  ③ `origin_language == "English"` 必须弃用（40.7%），否则渲染「借自 英语 -y」。')
    print('  ④ `doublet` / `af` / `etymon` 排除，理由见 A 节。')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass
    main()
