#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.69 守卫：翻译链路账本（阶段 3「MT 收口」的可核对性）。

这一版**没有新功能**，只是给 `/api/translate` 已有的出口各记一个名字。所以它
能坏的地方全是「账本身算错」，而账算错比没有账更糟 —— 会得出反向结论：

 1. **桶拼错 / 静默建新桶**（§1）。`hit('tempalte')` 必须抛，不许悄悄多出一格。
    同时钉住：`snapshot()` 给的是拷贝，改它不许影响内部状态。
 2. **有出口没记账**（§2）。7 个出口逐一验：空输入 / 模板 / 词条 / 术语表 /
    TM / MT / 迷你词典 / 失败。少一个，那个出口的流量就凭空消失。
    另有一条独立的反向检查：**每个 `return` 前都必须有 `hit()`**（§7，走 AST，
    不做字符串窗口 —— V11.67 的教训：字符串窗口能被祖先链和间接引用绕过）。
 3. **守恒律**（§3）。`sum(桶) == requests`。分子是账本记的，分母由
    `after_request` 按路径独立累加 —— 两条独立的路子相等才叫对账。
 4. **分母被污染**（§4）。V11.69 之前 `'/api/translate' in path` 把
    `/api/translate/memory` 也算成一次翻译请求：**查一次账、账上的请求数就 +1**。
    这条修复是账本能成立的前提，必须钉住（正向：查账本不加；反向：真请求要加）。
 5. **异常路径静默**（§5）。视图抛异常 → 500，账本必须记 `unrecorded`。
    否则「守恒」在异常时永远成立，也就永远抓不到漏记。
 6. **MT 耗时只统计成功的调用**（§6）。超时/报错是真实占用，必须计入；
    而模板 / TM 命中的请求**一次都不能**进 MT 耗时，否则「MT 到底多贵」永远算不清。
 7. **隔离**（§8）。守卫自己不许写生产库（`tests/_isolation.py::tm_off()`）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_translate_ledger.py
"""
import ast
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))

import _isolation          # noqa: E402
import translate_ledger     # noqa: E402

WEB_SERVICE = os.path.join(ROOT, 'web_service')

PASS = [0]
FAIL = []
SKIP = []          # 判不了的项：本机缺前置条件 —— **既不是通过，也不是失败**


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)
        print('   x ' + msg)


def ok_if(ready, cond, msg):
    """前置条件不满足时**不判红**，只记一条 SKIP。

    为什么要它：`hood` 走不走词条直查取决于 `data/ecdict.db` 在不在。本机没这个库，
    请求就会退化到 MT —— 于是 §2.2 / §2.7 / §2.9 / §3.5 / §3.6 / §6.1~§6.5 这 9 条
    必然红，而它们红的原因是**没有数据**，不是账本算错。

    把环境报成回归，最贵的不是噪音（噪音顶多让人懒得看），而是**真回归会混在里面
    没人看**。所以这些项记 SKIP、整条守卫 rc=2 —— 与 `check_warmup` 缺 requests、
    `check_ecdict` 缺库同一口径：判不了就说判不了，不冒充通过。
    """
    if ready:
        ok(cond, msg)
    else:
        SKIP.append(msg)


_EC_READY = None


def ecdict_ready():
    """本机 `data/ecdict.db` 在不在 —— 决定「词条直查」相关的断言能不能判。"""
    global _EC_READY
    if _EC_READY is None:
        import ecdict as ecdict_query
        p = ecdict_query.db_path()
        _EC_READY = bool(p) and os.path.isfile(p)
    return _EC_READY


def sec(title):
    print('\n' + title)


class StubAI(object):
    """回显桩：把收到的文本原样当一个「中文」吐回去。够用来分辨「有没有调我」。"""

    model = 'guard-stub'

    def __init__(self):
        self.calls = []

    def translate(self, text, source_lang='en', target_lang='zh'):
        self.calls.append(text)
        return '译：' + text


def fresh_app():
    """起一个干净的 test_client，并把账本与分母**同时**清零。

    ⚠️ 必须一起清：只清账本会让 `conserved` 假红（分母还留着上一节的数），
    只清分母则会低估分子。这两个数是两套机制，重置也得成对。
    """
    import web_api
    translate_ledger.reset()
    web_api.request_stats['translate'] = 0
    web_api._TM_DOWN_WARNED.clear()
    return web_api, web_api.app.test_client()


# ---------------------------------------------------------------- §1
def check_module():
    sec('§1 模块自检：桶名受控、快照是拷贝、耗时口径分得开')
    translate_ledger.reset()
    for lyr in translate_ledger.LAYERS:
        translate_ledger.hit(lyr)
    snap = translate_ledger.snapshot()
    ok(snap['total'] == len(translate_ledger.LAYERS),
       '§1.1 每个桶各记一次后总数不是 %d（实为 %d）'
       % (len(translate_ledger.LAYERS), snap['total']))

    raised = False
    try:
        translate_ledger.hit('tempalte')
    except ValueError:
        raised = True
    ok(raised, '§1.2 拼错的层名没有抛异常 —— 会悄悄多出一个桶，和正牌桶分家')
    ok('tempalte' not in translate_ledger.snapshot()['layers'],
       '§1.3 拼错的层名被当成合法桶写进去了')

    translate_ledger.reset()
    translate_ledger.hit('mt')
    s1 = translate_ledger.snapshot()
    s1['layers']['mt'] = 999
    s1['total'] = 999
    s2 = translate_ledger.snapshot()
    ok(s2['layers']['mt'] == 1 and s2['total'] == 1,
       '§1.4 snapshot() 返回的是内部 dict 本体（外部改一下就污染了账本）')

    ok(s2['mt']['calls'] == 0 and s2['mt']['ms_avg'] is None,
       '§1.5 没调过模型时 mt.calls 应为 0、ms_avg 应为 None：%r' % s2['mt'])
    ok(s2['mt']['ms_min'] is None,
       '§1.6 没有样本时 ms_min 应为 None 而不是 0（0 会被当成「有一条只花 0 ms」）')

    translate_ledger.note_mt(120.0)
    translate_ledger.note_mt(80.0)
    s3 = translate_ledger.snapshot()
    ok(s3['mt']['calls'] == 2 and s3['mt']['ms_avg'] == 100.0,
       '§1.7 耗时统计不对：%r' % s3['mt'])
    ok(s3['mt']['ms_min'] == 80.0 and s3['mt']['ms_max'] == 120.0,
       '§1.8 耗时 min/max 不对：%r' % s3['mt'])
    ok(s3['layers']['mt'] == 1,
       '§1.9 note_mt() 不该改桶（桶与耗时是两件事）：%r' % s3['layers'])


# ---------------------------------------------------------------- §2
def check_each_exit():
    sec('§2 七个出口逐一记账（少记一个，那部分流量就凭空消失）')
    import db_switch
    import ecdict as ecdict_query
    import web_api

    ec = ecdict_ready()

    web_api, client = fresh_app()
    stub = StubAI()
    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = stub
    try:
        # 1 空输入
        j = client.post('/api/translate', json={'text': ''}).get_json()
        ok(j.get('source') == 'empty', '§2.0 空输入没走 empty（%r）' % j.get('source'))
        # 2 模板
        j = client.post('/api/translate', json={'text': 'plural of pie'}).get_json()
        ok(j.get('source') == 'template', '§2.1 模板句没命中模板层（%r）' % j.get('source'))
        # 3 词条直查（要 data/ecdict.db；缺库时它会退化到 MT，见 ok_if 的注释）
        j = client.post('/api/translate', json={'text': 'hood'}).get_json()
        ok_if(ec, j.get('source') == 'ecdict',
              '§2.2 `hood` 没走词条直查（%r）' % j.get('source'))
        # 4 术语表（整条只有一个标签）
        j = client.post('/api/translate', json={'text': '(law)'}).get_json()
        ok(j.get('source') == 'glossary',
           '§2.3 只有标签的输入没走术语表（%r）' % j.get('source'))
        # 5 MT
        sent = 'a sentence that no controlled layer can take'
        j = client.post('/api/translate', json={'text': sent}).get_json()
        ok(j.get('source') == 'ai_qwen', '§2.4 自由文本没走 MT（%r）' % j.get('source'))

        s = client.get('/api/translate/stats').get_json()
        L = s['layers']
        ok(L['empty'] == 1, '§2.5 empty 桶不是 1：%r' % L['empty'])
        ok(L['template'] == 1, '§2.6 template 桶不是 1：%r' % L['template'])
        ok_if(ec, L['ecdict'] == 1, '§2.7 ecdict 桶不是 1：%r' % L['ecdict'])
        ok(L['glossary'] == 1, '§2.8 glossary 桶不是 1：%r' % L['glossary'])
        ok_if(ec, L['mt'] == 1, '§2.9 mt 桶不是 1：%r' % L['mt'])
        ok(L['unrecorded'] == 0,
           '§2.10 正常请求出现了 unrecorded（有出口没记账）：%r' % L['unrecorded'])

        # 6 迷你词典兜底：ECDICT 关掉后 `happy` 才会落到它手上
        old_ec = ecdict_query.db_path()
        ecdict_query.set_ecdict_db(db_switch.OFF)
        web_api.AI_HELPER = None
        try:
            j = client.post('/api/translate', json={'text': 'happy'}).get_json()
            ok(j.get('source') == 'local_dictionary',
               '§2.11 迷你词典没接住 `happy`（%r）' % j.get('source'))
            # 7 失败：兜底也没有
            r = client.post('/api/translate', json={'text': 'zzzznotthere at all'})
            j = r.get_json()
            ok(r.status_code == 503 and j.get('source') == 'unavailable',
               '§2.12 全失败没返回 503/unavailable（%d / %r）'
               % (r.status_code, j.get('source')))
        finally:
            ecdict_query.set_ecdict_db(None if old_ec is None else old_ec)

        L = client.get('/api/translate/stats').get_json()['layers']
        ok(L['mini_dict'] == 1, '§2.13 mini_dict 桶不是 1：%r' % L['mini_dict'])
        ok(L['fail'] == 1, '§2.14 fail 桶不是 1：%r' % L['fail'])
    finally:
        web_api.AI_HELPER = old_ai


# ---------------------------------------------------------------- §3
def check_conservation():
    sec('§3 守恒律：各桶之和 == 独立累加的分母')
    ec = ecdict_ready()
    web_api, client = fresh_app()
    stub = StubAI()
    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = stub
    try:
        batch = ['', 'plural of pie', 'hood', '(law)',
                 'some free text that falls all the way through',
                 'another free sentence with nothing controlled in it']
        for _ in range(3):
            for t in batch:
                client.post('/api/translate', json={'text': t})
        s = client.get('/api/translate/stats').get_json()
        ok(s['total'] == len(batch) * 3,
           '§3.1 账本总数不是 %d（实为 %d）' % (len(batch) * 3, s['total']))
        ok(s['requests'] == s['total'],
           '§3.2 守恒被打破：桶和 %d ≠ 分母 %d（有出口漏记或重记）'
           % (s['total'], s['requests']))
        ok(s['conserved'] is True, '§3.3 conserved 标志没跟着算出 True')
        ok(s['layers']['unrecorded'] == 0,
           '§3.4 正常请求里出现了 unrecorded：%r' % s['layers']['unrecorded'])

        # 分布本身也要对：12 条里「真进模型」的应该只有自由文本那 2 类
        ok_if(ec, s['layers']['mt'] == 6,
              '§3.5 走 MT 的条数不是 6（实为 %d）—— 要么受控层漏接，要么桶记错'
              % s['layers']['mt'])
        ok_if(ec, s['mt_share'] == round(6.0 / (len(batch) * 3), 4),
              '§3.6 mt_share 不是 %r：%r'
              % (round(6.0 / (len(batch) * 3), 4), s['mt_share']))
    finally:
        web_api.AI_HELPER = old_ai


# ---------------------------------------------------------------- §4
def check_denominator():
    sec('§4 查账本不许把自己算成一次翻译（V11.69 修的分母 bug）')
    web_api, client = fresh_app()
    stub = StubAI()
    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = stub
    try:
        client.post('/api/translate', json={'text': 'one real translate call'})
        before = client.get('/api/translate/stats').get_json()
        ok(before['requests'] == 1, '§4.1 真实请求没进分母：%r' % before['requests'])

        client.get('/api/translate/stats')
        client.get('/api/translate/stats')
        client.get('/api/translate/memory')
        after = client.get('/api/translate/stats').get_json()
        ok(after['requests'] == 1,
           '§4.2 查账本污染了分母（1 → %d）：查一次账、账上的请求数就 +1'
           % after['requests'])
        ok(after['total'] == 1,
           '§4.3 查账本污染了账本本身（1 → %d）' % after['total'])
        ok(after['conserved'] is True, '§4.4 查账本之后守恒被自己打破')

        # 反向：真请求必须记账 —— 否则 §4.2 只要「什么都不记」就能过
        client.post('/api/translate', json={'text': 'second real translate call'})
        s = client.get('/api/translate/stats').get_json()
        ok(s['requests'] == 2, '§4.5 第二次真实请求没进分母：%r' % s['requests'])
        ok(s['layers']['mt'] == 2, '§4.6 第二次真实请求没进 mt 桶：%r' % s['layers']['mt'])
    finally:
        web_api.AI_HELPER = old_ai


# ---------------------------------------------------------------- §5
def check_exception_path():
    sec('§5 异常路径：视图抛异常时账本必须记 unrecorded（不许静默消失）')
    import def_template

    web_api, client = fresh_app()
    old_render = def_template.render
    def_template.render = lambda _t: (_ for _ in ()).throw(RuntimeError('guard-boom'))
    try:
        r = client.post('/api/translate', json={'text': 'anything at all'})
    finally:
        def_template.render = old_render
    s = client.get('/api/translate/stats').get_json()
    ok(r.status_code == 500, '§5.1 打桩抛异常后状态码不是 500（%d）' % r.status_code)
    ok(s['layers']['unrecorded'] == 1,
       '§5.2 异常请求没被记成 unrecorded（%r）—— 守恒会在异常时永远成立，'
       '也就永远抓不到漏记' % s['layers']['unrecorded'])
    ok(s['conserved'] is True,
       '§5.3 异常请求破坏了守恒（桶和 %d ≠ 分母 %d）' % (s['total'], s['requests']))


# ---------------------------------------------------------------- §6
def check_mt_timing():
    sec('§6 MT 耗时只统计真的调用了模型的那几条')
    ec = ecdict_ready()
    web_api, client = fresh_app()
    stub = StubAI()
    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = stub
    try:
        client.post('/api/translate', json={'text': 'plural of pie'})     # 模板
        client.post('/api/translate', json={'text': 'hood'})              # 词条
        client.post('/api/translate', json={'text': '(law)'})             # 术语表
        s = client.get('/api/translate/stats').get_json()
        ok_if(ec, s['mt']['calls'] == 0,
              '§6.1 受控层命中却记了 MT 耗时（calls=%r）—— 「MT 到底多贵」永远算不清'
              % s['mt']['calls'])
        ok_if(ec, len(stub.calls) == 0,
              '§6.2 受控层命中却真的调了模型（桩被调用 %d 次）' % len(stub.calls))

        client.post('/api/translate', json={'text': 'a genuinely free sentence'})
        s = client.get('/api/translate/stats').get_json()
        ok_if(ec, s['mt']['calls'] == 1, '§6.3 真调了一次模型但 calls=%r' % s['mt']['calls'])
        ok(s['mt']['ms_total'] >= 0, '§6.4 ms_total 缺失：%r' % s['mt'])

        # 反向：模型调用**抛异常**也要计入耗时（超时/报错是真实占用）
        class Boom:
            model = 'guard-boom'
            def translate(self, text, source_lang='en', target_lang='zh'):
                raise RuntimeError('boom')
        web_api.AI_HELPER = Boom()
        client.post('/api/translate', json={'text': 'this one will explode'})
        s = client.get('/api/translate/stats').get_json()
        ok_if(ec, s['mt']['calls'] == 2,
              '§6.5 模型抛异常的调用没计入耗时（calls=%r）—— 账本会只看成功的，永远好看'
              % s['mt']['calls'])
    finally:
        web_api.AI_HELPER = old_ai


# ---------------------------------------------------------------- §7
def _iter_returns(node):
    """产出 `(Return 节点, 同一 block 里它之前的语句列表)`。

    递归进 if/for/while/try/with 的每个 block —— 因为出口散在这些块里，
    只看函数顶层会漏掉全部受控层出口。**用 AST 而不是字符串窗口**：
    V11.67 的教训是窗口能被「祖先链」「间接引用」绕过，而账本漏记恰恰
    总是发生在嵌套块里。
    """
    def walk(stmts):
        for i, s in enumerate(stmts):
            if isinstance(s, ast.Return):
                yield s, stmts[:i]
            for attr in ('body', 'orelse', 'finalbody'):
                sub = getattr(s, attr, None)
                if isinstance(sub, list):
                    for x in walk(sub):
                        yield x
            for h in getattr(s, 'handlers', []) or []:
                for x in walk(h.body):
                    yield x
    return walk(node.body)


def _find_translate_func(tree):
    """按**路由装饰器**找视图函数，不按函数名 —— 名字改过一次（`translate` → `api_translate`），
    按名字找会让整节静默跳过（`_find` 返回 None 后 §7 只报一条「找不到」，
    看着像小毛病，其实这一节全没跑）。"""
    for n in ast.walk(tree):
        if not isinstance(n, ast.FunctionDef):
            continue
        for d in n.decorator_list:
            if not isinstance(d, ast.Call):
                continue
            f = d.func
            if not (isinstance(f, ast.Attribute) and f.attr == 'route'):
                continue
            for a in d.args:
                if isinstance(a, ast.Constant) and a.value == '/api/translate':
                    return n
    return None


def _backend_sources():
    """可能注册路由的模块：`web_api.py` + `routes/*.py`。

    这里**不再钉死 `web_api.py`**。P3b 把 `/api/translate` 的视图搬进了
    `routes/translate.py`，而 §7 还在读 `web_api.py` —— 于是 §7.1 报「找不到
    translate()」，看着像少一条断言的小毛病，实际是 §7 整节 4 条 AST 断言
    **一条都没跑**，而它们查的是「每个 return 出口前有没有记账」这件最要命的事。
    钉文件名的账在 P1~P4 里已经赔过一次（守卫按文件名找宿主 → 崩或假绿），
    这里是第二次：按**路由装饰器**在整个后端里找，文件搬去哪儿都跟着走。
    """
    files = [os.path.join(WEB_SERVICE, 'web_api.py')]
    files += sorted(glob.glob(os.path.join(WEB_SERVICE, 'routes', '*.py')))
    return [p for p in files if os.path.isfile(p)]


def check_static():
    sec('§7 静态：每个 return 出口前都必须有 hit()（走 AST，不靠行窗口）')
    files = _backend_sources()
    found = None
    for path in files:
        try:
            tree = ast.parse(open(path, encoding='utf-8').read())
        except SyntaxError as e:
            print('   i 跳过 %s（读不成 AST：%r）' % (os.path.relpath(path, ROOT), e))
            continue
        fn = _find_translate_func(tree)
        if fn is not None:
            found = (path, fn)
            break
    ok(found is not None,
       '§7.1 后端里找不到注册 `/api/translate` 的视图函数（扫了 %s）'
       % '、'.join(os.path.relpath(p, ROOT) for p in files))
    if found is None:
        return
    view_path, fn = found
    print('   i 视图函数：%s:%d `%s()`'
          % (os.path.relpath(view_path, ROOT), fn.lineno, fn.name))

    def is_hit(stmt):
        if not isinstance(stmt, ast.Expr):
            return False
        c = stmt.value
        if not isinstance(c, ast.Call):
            return False
        f = c.func
        return (isinstance(f, ast.Attribute) and f.attr == 'hit'
                and isinstance(f.value, ast.Name) and f.value.id == 'translate_ledger')

    returns = list(_iter_returns(fn))
    ok(len(returns) >= 8,
       '§7.2 translate() 只有 %d 个 return 出口（V11.69 时有 8 个，'
       '少到 8 以下说明有层被删了，先确认再改这个数）' % len(returns))
    missing = []
    for ret, prev in returns:
        window = prev[-2:]
        if not any(is_hit(s) for s in window):
            missing.append(getattr(ret, 'lineno', -1))
    ok(not missing,
       '§7.3 这些 return 出口前面没有 translate_ledger.hit()：行 %s'
       % (missing or '无'))

    n_hits = sum(1 for s in ast.walk(fn)
                 if isinstance(s, ast.Expr) and is_hit(s))
    ok(n_hits == len(returns),
       '§7.4 hit() 调用了 %d 次、return 出口 %d 个（多出来的是重复记账，'
       '少的是漏记）—— 两者都会让守恒律失效' % (n_hits, len(returns)))


# ---------------------------------------------------------------- §8
def check_isolation():
    sec('§8 隔离：守卫不许把假译文写进生产库')
    prod = os.path.join(ROOT, 'data', 'translation_tm.db')
    import tm_store
    ok(tm_store.db_path() is None,
       '§8.1 守卫跑完后翻译记忆不是关闭状态（db_path=%r）—— '
       '下一次谁跑测试就可能写进生产库' % tm_store.db_path())
    # 生产库可以存在（真实使用攒的），但守卫这 20 多条桩译文绝不能进去
    if os.path.exists(prod):
        import sqlite3
        try:
            conn = sqlite3.connect('file:%s?mode=ro' % prod, uri=True)
            n = conn.execute("SELECT COUNT(*) FROM translation_memory "
                             "WHERE translation LIKE '译：%'").fetchone()[0]
            conn.close()
        except sqlite3.Error as e:
            n = -1
            print('   i 读生产库失败（%r），跳过这一条' % e)
        if n >= 0:
            ok(n == 0, '§8.2 生产库里有 %d 条守卫桩的译文（`译：…`）' % n)


def main():
    _isolation.tm_off()          # 先关 TM：本守卫只测账本，不测缓存
    if not ecdict_ready():
        print('[SKIP] 本机没有 data/ecdict.db —— 依赖「词条直查」的断言判不了：')
        print('       `hood` 会退化到 MT，于是 ecdict / mt 两个桶的数必然对不上，')
        print('       这不是账本算错，是**没数据**。这些项记 SKIP，整条守卫 rc=2。')
    check_module()
    check_each_exit()
    check_conservation()
    check_denominator()
    check_exception_path()
    check_mt_timing()
    check_static()
    check_isolation()

    print()
    if FAIL:
        print('FAIL：%d 项不通过 / 共 %d 项' % (len(FAIL), PASS[0] + len(FAIL)))
        for m in FAIL:
            print('  - ' + m)
        return 1
    if SKIP:
        print('SKIP：%d 项判不了 / %d 项能判的全通过' % (len(SKIP), PASS[0]))
        for m in SKIP:
            print('  - ' + m)
        print('返回 2 = 本机缺前置数据（既不是 PASS，也不是 FAIL）。')
        return 2
    print('PASS：全部 %d 项通过' % PASS[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
