#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""跨语言来源「借自 / 同源」守卫（V11.71，T10 第 11 项）

为什么这一版特别需要守卫：**它的失败方式全是「静默」**。

  · 语言名切错，页面就显示「继承 E」「继承 Middle Engl」—— 不报错、不缺字段，
    看起来只是「数据有点怪」；
  · 前端读错层级（`wordInfo.origin` 而不是 `wordInfo.metadata.origin`），
    两行**永不出现**，控制台一片安静；
  · 引导语没剥掉，显示「借自 Borrowed from New Latin biologia」；
  · 语言码当名字用，显示「继承 enm」。

这四种都不会让任何既有守卫变红，所以本文件按「解析 → 卫生 → 判定 → 真库 →
接口 → 前端 → 性能」七层钉住。**每一条都能被改坏验证**（`_falsify_v1171.py`）。

不做「覆盖率必须 >= X%」这种脆断言：样本一换就假红。覆盖率只**打印**，
判定用「确切的词 → 确切的字符串」（§4）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_origin_line.py
"""
import collections
import os
import re
import sqlite3
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import etymology_origin as eo   # noqa: E402
import web_api                  # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
WORDFREQ = os.path.join(ROOT, 'data', 'wordfreq.db')
FRONTEND = os.path.join(ROOT, 'frontend', 'vue_latest')

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def sec(t):
    print('\n' + t)
    print('-' * 68)


def conn():
    c = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    c.row_factory = sqlite3.Row
    return c


def details(c, word):
    """该词所有行的 `etymology_detail` 原文（与线上 SELECT * 同源）。"""
    return [r[0] for r in c.execute(
        'SELECT etymology_detail FROM words WHERE word = ?', (word,))]


def origin_of(c, word):
    return eo.build_origin(details(c, word))


def tpl(name, code, term, expansion):
    """造一条 kaikki 模板（形状照抄库里真实行）。

    ⚠️ `cog` 的参数位置和别的模板**不同**：`{1: 对方语言码, 2: 词}`
    （`inh`/`bor` 是 `{1: 本语言, 2: 来源语言, 3: 词}`）。夹具也必须照这个来，
    否则夹具自己就是错的 —— 第一版这里统一写成 `{1:'en', 2:code, 3:term}`，
    `cog` 的 term 变成语言码，整条被解析器丢掉，§3 直接崩。
    """
    if name == 'cog':
        args = {'1': code, '2': term}
    else:
        args = {'1': 'en', '2': code, '3': term}
    return {'name': name, 'args': args, 'expansion': expansion}


def detail(*templates):
    return {'etymology_templates': list(templates), 'head_templates': []}


# ─────────────────────────────── §1 语言名怎么切
def section1():
    sec('§1 `split_lang_name`：按词边界切，不是按「以 term 结尾」判')
    f = eo.split_lang_name

    # 三种正常形状
    ok(f('Middle English dixionare', 'dixionare') == 'Middle English',
       '§1.1 语言名 + 词 没切对：%r' % f('Middle English dixionare', 'dixionare'))
    ok(f('Hindi पाई (pāī, “low-denomination coin”)', 'पाई') == 'Hindi',
       '§1.2 带转写括号的印度语没切对（「以 term 结尾」判会在这里失败）')
    ok(f('Middle English', '-') == 'Middle English',
       '§1.3 term 为 "-" 时应整串当语言名')

    # ⚠️ 本版最容易复发的一条：短词出现在语言名内部
    ok(f('Alemannic German a', 'a') == 'Alemannic German',
       '§1.4 短词 `a` 咬掉了 Alemannic 的首字母（词边界判据丢了）：%r'
       % f('Alemannic German a', 'a'))
    ok(f('West Frisian is', 'is') == 'West Frisian',
       '§1.5 短词 `is` 咬掉了 Frisian（切出 %r）' % f('West Frisian is', 'is'))
    ok(f('Yola a', 'a') == 'Yola', '§1.6 `Yola a` 切成 %r' % f('Yola a', 'a'))
    ok(f('Saterland Frisian an', 'an') == 'Saterland Frisian',
       '§1.7 `Saterland Frisian an` 切成 %r' % f('Saterland Frisian an', 'an'))
    ok(f('Middle English is', 'is') == 'Middle English',
       '§1.8 `Middle English is` 切成 %r（is 在 English 里也出现）'
       % f('Middle English is', 'is'))

    # 定位不到就不猜
    ok(f('Middle English mon(e)th', 'moneth') == '',
       '§1.9 定位不到 term 时必须返回空串（不拿整串冒充语言名）')
    ok(f('', 'x') == '' and f(None, 'x') == '',
       '§1.10 空 expansion 必须返回空串')


# ─────────────────────────────── §2 名称卫生
def section2():
    sec('§2 名称卫生：引导语 / 伪语言 / 截断 / 多语言拼接 / 整句')
    b = eo._strip_boilerplate
    ok(b('Borrowed from New Latin biologia')[0] == 'New Latin biologia',
       '§2.1 `Borrowed from` 没剥掉')
    ok(b('Learned borrowing from Latin textus')[0] == 'Latin textus',
       '§2.2 `Learned borrowing from` 没剥掉（它必须先于 `Borrowed from` 匹配）')
    ok(b('borrowed from Latin')[0] == 'Latin',
       '§2.3 小写 `borrowed from` 没剥掉（守卫要大小写不敏感）')
    ok(b('Latin') == ('Latin', ''), '§2.4 干净的的名字不该被改动')

    p = eo.plausible_lang_name
    ok(not p('E'), '§2.5 单字母 `E` 被当成语言名（截断兜底失败）')
    ok(not p('Middle Engl'), '§2.6 `Middle Engl`（截断）被放过')
    ok(not p('Ger'), '§2.7 `Ger`（German 截断）被放过')
    ok(not p('Saterland Frisian and West Frisian'),
       '§2.8 多语言拼接（`args["2"] = "stq,fy"`）被放过')
    ok(not p('Middle English around,'), '§2.9 整句被当成语言名')
    ok(not p('Middle English it may be'),
       '§2.10 五个词的整句被当成语言名（词数上限失效）')
    # 正向：真语言名不许被误杀（否则「全拒绝」也能让上面全绿）
    for good in ('Middle English', 'Proto-West Germanic', 'West Saxon Old English',
                 'Norwegian Nynorsk', 'Old High German', 'Yola', 'Latin'):
        ok(p(good), '§2.11 真语言名 %r 被误杀' % good)

    # 伪语言：留着就会渲染出「借自 跨语言 X」
    for bad in ('translingual', 'taxonomic name', 'English', ''):
        ok(not eo._usable_lang(bad), '§2.12 伪语言 %r 没被挡住' % bad)
    ok(eo._usable_lang('Middle English'), '§2.13 `Middle English` 被误当伪语言')


# ─────────────────────────────── §3 关系判定
def section3():
    sec('§3 关系判定：优先级 / 标签 / 同源上限')
    # 继承优先于派生（同一个词两个模板都在时）
    o = eo.build_origin([detail(
        tpl('der', 'la', 'dictiō', 'Latin dictiō'),
        tpl('inh', 'enm', 'dixionare', 'Middle English dixionare'))])
    ok(o['direct']['rel'] == 'inherit',
       '§3.1 同词同时有 der 与 inh 时必须取 inh（实际 %r）' % o['direct']['rel'])
    ok(o['direct']['rel_label'] == '继承', '§3.2 rel_label 不是「继承」')
    ok(o['direct_text'] == '继承 中古英语 dixionare',
       '§3.3 direct_text 拼错：%r' % o['direct_text'])

    # 借自
    o = eo.build_origin([detail(tpl('bor', 'la', 'biologia', 'Borrowed from New Latin biologia'))])
    ok(o['direct']['rel'] == 'borrow' and o['direct']['lang'] == 'New Latin',
       '§3.4 借自没解析出 New Latin：%r' % o['direct'])
    ok(o['direct_text'] == '借自 新拉丁语 biologia',
       '§3.5 借自那句拼错：%r' % o['direct_text'])

    # 仿译 / bor+ 也算借
    o = eo.build_origin([detail(tpl('cal', 'la', 'x', 'Calque of Latin x'))])
    ok(o['direct']['rel'] == 'calque' and o['direct_text'].startswith('仿译'),
       '§3.6 calque 没识别成仿译')
    o = eo.build_origin([detail(tpl('bor+', 'fr', 'y', 'Borrowed from French y'))])
    ok(o['direct']['rel'] == 'borrow', '§3.7 bor+ 必须算借自')

    # 被排除的模板
    for name in ('doublet', 'af', 'etymon'):
        o = eo.build_origin([detail(tpl(name, 'pica', 'speight',
                                       'Doublet of pica and speight'))])
        ok(o is None, '§3.8 模板 %r 必须被排除（实际产出 %r）' % (name, o))

    # 同源：去重 / 跳过英语自己 / 上限 3 / 只有语言没词的要丢
    # ⚠️ 「没有词的那条」放在**第一位**：放最后会被上限 3 先截掉，
    # 于是「丢不丢无词条目」这条判据永远测不到（假绿 B 项同款陷阱）。
    o = eo.build_origin([detail(
        tpl('cog', 'is', '-', 'Icelandic'),           # 没有词 → 丢
        tpl('cog', 'de', 'frei', 'German frei'),
        tpl('cog', 'de', 'frey', 'German frey'),      # 同语言重复 → 去重
        tpl('cog', 'en', 'free', 'English free'),     # 英语自己 → 跳过
        tpl('cog', 'nl', 'vrij', 'Dutch vrij'),
        tpl('cog', 'fy', 'frij', 'West Frisian frij'),
        tpl('cog', 'sv', 'fri', 'Swedish fri'))       # 第 4 个 → 超上限
    ])
    # ⚠️ 先断言「不是 None」再取键：解析器如果被改坏到「同源全丢」，`o` 会是 None，
    #    直接取 `o['cognates']` 会让守卫**崩在 TypeError 上**（退出码 1、却没有 §3.9 那句话），
    #    假绿检验里就会表现为「改坏了但没有对应断言红」——V11.71 实测踩到。
    ok(o is not None, '§3.9 build_origin 返回 None（同源全被丢了）')
    langs = [c['lang'] for c in (o or {}).get('cognates') or []]
    ok(langs == ['German', 'Dutch', 'West Frisian'],
       '§3.9 同源列表不对（去重/跳英语/上限/无词）：%r' % langs)
    ok(eo.MAX_COGNATES == 3, '§3.10 同源上限被改成了 %r' % eo.MAX_COGNATES)
    ok((o or {}).get('cognate_text')
       == '同源 德语 frei · 荷兰语 vrij · 西弗里西亚语 frij',
       '§3.11 cognate_text 拼错：%r' % (o or {}).get('cognate_text'))

    # 语言字段支：origin_language == English 必须弃用（否则「派生自 英语 -y」）
    o = eo.build_origin([{'origin_language': 'English', 'origin_forms': ['-y'],
                          'language_chain': ['Old English']}])
    ok(o is None, '§3.12 `origin_language == English` 必须弃用（实际 %r）' % o)
    o = eo.build_origin([{'origin_language': 'Latin', 'origin_forms': ['biologia'],
                          'language_chain': ['Latin']}])
    ok(o and o['direct_text'] == '派生自 拉丁语 biologia',
       '§3.13 语言字段支兜底失效：%r' % (o and o['direct_text']))

    # 没有数据 → None（不是空对象）
    ok(eo.build_origin([]) is None, '§3.14 空输入必须返回 None，不是空 dict')
    ok(eo.build_origin(['not json', '{}', None]) is None,
       '§3.15 坏 JSON 必须安静地返回 None（不能抛）')

    # 纯函数：同一输入两次同结果，且不改入参
    d = detail(tpl('bor', 'fr', 'mot', 'Borrowed from French mot'))
    before = repr(d)
    a, b = eo.build_origin([d]), eo.build_origin([d])
    ok(a == b and repr(d) == before, '§3.16 build_origin 不是纯函数（改了入参或结果不稳定）')


# ─────────────────────────────── §4 真实库：确定的词 → 确定的句子
def section4():
    sec('§4 真实库：8 个词的确切输出（样本一换就假红的阈值断言，这里不用）')
    want = {
        'dictionary': ('继承 中古英语 dixionare', ''),
        'biology': ('借自 新拉丁语 biologia', '同源 希腊语 βιολογία · 法语 biologie'),
        'robot': ('借自 捷克语 robot', '同源 波兰语 robotnik · 俄语 работник'),
        'tea': ('借自 荷兰语 thee', '同源 马来语 teh'),
        'free': ('继承 中古英语 fre', '同源 苏格兰语 fre · 北弗里西亚语 frai · 萨特兰弗里西亚语 fräi'),
        'computer': (None, None),      # 库里没有来源数据
    }
    c = conn()
    try:
        for w, (dt, ct) in want.items():
            o = origin_of(c, w)
            if dt is None:
                ok(o is None, '§4 %r 应当没有 origin（实际 %r）' % (w, o))
                continue
            ok(o is not None, '§4 %r 没有 origin（数据或解析退化了）' % w)
            if not o:
                continue
            ok(o['direct_text'] == dt,
               '§4 %r 的直接来源是 %r，应为 %r' % (w, o['direct_text'], dt))
            ok(o['cognate_text'] == ct,
               '§4 %r 的同源是 %r，应为 %r' % (w, o['cognate_text'], ct))

        # 脏数据现场：这三个词最容易被短词咬坏
        for w, must in (('a', '中古英语'), ('is', '中古英语'), ('on', '中古英语')):
            o = origin_of(c, w)
            ok(o and must in o['direct_text'],
               '§4 %r 的语言名不是「%s」：%r' % (w, must, o and o['direct_text']))
        # 语言码绝不能出现在文本里（enm / ang / gmw-pro 这类）
        bad = 0
        for w in ('a', 'is', 'on', 'free', 'bank', 'knight', 'school'):
            o = origin_of(c, w)
            if not o:
                continue
            txt = o['direct_text'] + o['cognate_text']
            if re.search(r'\b(enm|ang|gmw-pro|gem-pro|ine-pro|la|fr|de|nl)\b', txt):
                bad += 1
        ok(bad == 0, '§4 有 %d 个词的文本里出现了语言码（应显示语言名）' % bad)
    finally:
        c.close()


# ─────────────────────────────── §5 真实库：覆盖率只打印，不顺带判死
def section5():
    sec('§5 覆盖率（只打印；判定在 §4。分母 = 前 1000 常用词）')
    c = conn()
    wf = sqlite3.connect('file:%s?mode=ro' % WORDFREQ, uri=True)
    try:
        top = [x.lower() for (x,) in wf.execute(
            'SELECT word FROM word_zipf ORDER BY zipf DESC LIMIT 1000')]
        have = shown = 0
        miss = collections.Counter()
        for w in top:
            o = origin_of(c, w)
            if not o:
                continue
            have += 1
            for it in ([o['direct']] if o['direct'] else []) + o['cognates']:
                shown += 1
                if not it['lang_zh']:
                    miss[it['lang']] += 1
        print('  前 1000 词里有来源行：%d / 1000 = %.1f%%' % (have, have / 10.0))
        print('  显示出来的语言名：%d 次，未收录中文名 %d 次（%.1f%%）'
              % (shown, sum(miss.values()),
                 100.0 * sum(miss.values()) / max(shown, 1)))
        if miss:
            print('  未收录 top 5：%s' % dict(miss.most_common(5)))
        ok(have >= 600, '§5 前 1000 词只有 %d 个能出来源行（数据结构变了？）' % have)
        ok(sum(miss.values()) <= shown * 0.10,
           '§5 未收录语言名占比 %.1f%% 超过 10%%（中文表退化了）'
           % (100.0 * sum(miss.values()) / max(shown, 1)))
    finally:
        c.close()
        wf.close()


# ─────────────────────────────── §6 接口集成（不经 HTTP，直接调真函数）
def section6():
    sec('§6 接口集成：`metadata.origin` 在、`etymology_detail` 不在')
    c = conn()
    try:
        md = web_api.query_word_metadata(c, 'biology')
    finally:
        c.close()
    ok('origin' in md, '§6.1 metadata 里没有 origin（web_api 没接上）')
    ok(md.get('origin', {}).get('direct_text') == '借自 新拉丁语 biologia',
       '§6.2 origin 内容不对：%r' % (md.get('origin'),))
    ok('etymology_detail' not in md,
       '§6.3 etymology_detail 又被下发了（V11.62 删掉的纯白传复活）')
    for src, m in (md.get('sources') or {}).items():
        ok('etymology_detail' not in m,
           '§6.4 sources[%r] 里又出现了 etymology_detail' % src)
    # 没有数据的词：字段**不存在**，不是空对象
    c = conn()
    try:
        md2 = web_api.query_word_metadata(c, 'computer')
    finally:
        c.close()
    ok('origin' not in md2,
       '§6.5 没有来源数据的词也下发了 origin（会让前端显示空行）：%r'
       % (md2.get('origin'),))

    # 第二处调用点（/api/word/<w>/metadata）走的是同一个函数
    # ⚠️ P2 起 `query_word_metadata` 住在 `web_service/query_graph.py`；
    #    这里必须同时盯两个文件：只查老文件会变成"永远 0 处"（假绿），
    #    只查新文件则漏掉"哪天有人把注入点复制回 web_api"。
    def _count(rel):
        with open(os.path.join(ROOT, rel), encoding='utf-8') as fh:
            return fh.read().count('etymology_origin.build_origin(')

    n_graph = _count(os.path.join('web_service', 'query_graph.py'))
    n_api = _count(os.path.join('web_service', 'web_api.py'))
    ok(n_graph == 1 and n_api == 0,
       '§6.6 build_origin 只许在 query_word_metadata 里调一次'
       '（query_graph %d 处 / web_api %d 处）' % (n_graph, n_api))


# ─────────────────────────────── §7 前端
def section7():
    sec('§7 前端：读对层级、模板有闸门、一处映射表都没有')
    mod_p = os.path.join(FRONTEND, 'js', 'origin-module.js')
    ok(os.path.exists(mod_p), '§7.1 origin-module.js 不存在')
    mod = open(mod_p, encoding='utf-8').read()

    # 层级：必须穿过 metadata 那一层
    code7 = re.sub(r'/\*.*?\*/', '', mod, flags=re.S)
    code7 = re.sub(r'//[^\n]*', '', code7)
    ok(re.search(r'\.\s*metadata\s*\.\s*origin', code7) is not None,
       '§7.2 模块没有从 `...metadata.origin` 取数据（层级写错 = 两行永不出现）')
    # 不许少了 metadata 那层（`wi.origin` / `value.origin`）
    ok(re.search(r'\b(wi|value)\s*\.\s*origin\b', code7) is None,
       '§7.3 模块里出现 `wi.origin` / `value.origin`（少了 metadata 那一层）')

    # 前端不许有中文映射表：去掉注释后再看引号里的字符串
    code = re.sub(r'/\*.*?\*/', '', mod, flags=re.S)
    code = re.sub(r'//[^\n]*', '', code)
    labels = ('继承', '借自', '仿译', '派生自', '同源')
    leaked = [w for w in labels if ("'%s" % w) in code or ('"%s' % w) in code]
    ok(not leaked, '§7.4 前端代码里出现关系词字面量 %r（映射表必须在后端，铁律 12）' % leaked)
    zh_langs = [k for k in ('中古英语', '拉丁语', '法语', '德语') if k in code]
    ok(not zh_langs, '§7.5 前端代码里出现语言中文名字面量 %r（应只显示后端下发的字符串）' % zh_langs)

    # 模块必须被 index.html 加载，且在 app.js 之前
    html = open(os.path.join(FRONTEND, 'index.html'), encoding='utf-8').read()
    ok('js/origin-module.js' in html, '§7.6 index.html 没有加载 origin-module.js')
    # ⚠️ 用 find 不用 index：模块标签被删掉时 index() 抛 ValueError，
    #    守卫会崩在 Traceback 上（没有 §7.7 那句话）—— 假绿检验抓不到这条。
    pos_mod = html.find('js/origin-module.js')
    pos_app = html.find('js/app.js')
    ok(pos_mod >= 0 and pos_app >= 0 and pos_mod < pos_app,
       '§7.7 origin-module.js 必须排在 app.js 之前（顺序 = 依赖顺序；当前 %d vs %d）'
       % (pos_mod, pos_app))

    # 模板：两行都要有 v-if，且区块闸门包含 originHasContent
    for expr in ('v-if="originDirectText"', 'v-if="originCognateText"'):
        ok(expr in html, '§7.8 模板缺 %s（没有闸门 = 空行会显示出来）' % expr)
    ok('v-if="etymologyText || originHasContent"' in html,
       '§7.9 词源区块的闸门没有包含 originHasContent（只有散文为空、注记非空时不显示）')

    # app.js 必须实例化并展开
    app = open(os.path.join(FRONTEND, 'js', 'app.js'), encoding='utf-8').read()
    ok('window.createOriginModule(ctx)' in app, '§7.10 app.js 没有实例化 origin 模块')
    ok('...originModule' in app, '§7.11 app.js 没有把模块展开进 setup 的返回（模板拿不到）')

    # 静态检查：模板表达式必须配平（in-DOM 模板坏一个表达式 = 整站白屏，且不算报错）
    try:
        sys.path.insert(0, os.path.join(ROOT, 'tests'))
        import check_template_expressions as cte
        total, bad = cte.scan(html)
        print('  模板表达式扫描：%d 条，坏的 %d 条' % (total, len(bad)))
        ok(not bad, '§7.12 模板里有坏表达式（会整站白屏）：%r' % (bad[:2],))
    except Exception as e:
        ok(False, '§7.12 模板表达式检查跑不起来：%s' % e)


# ─────────────────────────────── §8 性能与不改库
def section8():
    sec('§8 热路径增量与「只读」')
    c = conn()
    wf = sqlite3.connect('file:%s?mode=ro' % WORDFREQ, uri=True)
    try:
        words = [x.lower() for (x,) in wf.execute(
            'SELECT word FROM word_zipf ORDER BY zipf DESC LIMIT 120')]
        t = []
        for w in words:
            rows = details(c, w)
            t0 = time.perf_counter()
            eo.build_origin(rows)
            t.append((time.perf_counter() - t0) * 1000)
    finally:
        c.close()
        wf.close()
    med = statistics.median(t)
    print('  build_origin：中位 %.2f ms / p95 %.2f ms / max %.2f ms（120 个常用词）'
          % (med, sorted(t)[int(len(t) * 0.95)], max(t)))
    ok(med <= 15.0, '§8.1 build_origin 中位 %.1f ms，热路径上太贵了' % med)

    # 只读：模块源码里不许出现写库动作
    src = open(os.path.join(ROOT, 'web_service', 'etymology_origin.py'),
               encoding='utf-8').read()
    for bad in ('INSERT', 'UPDATE ', 'DELETE', 'sqlite3', 'connect('):
        ok(bad not in src, '§8.2 etymology_origin.py 里出现 %r（本模块必须是纯函数）' % bad)


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    print('=' * 70)
    print('跨语言来源「借自 / 同源」守卫（V11.71）')
    print('=' * 70)
    section1()
    section2()
    section3()
    section4()
    section5()
    section6()
    section7()
    section8()
    print('\n' + '=' * 70)
    print('通过 %d 项；失败 %d 项' % (PASS[0], len(FAIL)))
    if FAIL:
        for m in FAIL:
            print('  FAIL ' + m)
        print('守卫未通过')
        return 1
    print('守卫通过')
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass
    sys.exit(main())
