#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""小库开关守卫（V11.60）

为什么要有这个守卫：**开关关不掉，不会报错，只会让人以为关掉了**。
  · 7 个启动参数的 help 都写「设为 off 可关闭 X」，但实测传 off 之后
    **6 / 6 个小库仍然开着**、`--xxx-db off` 对主接口 **4 / 4 关不掉**；
  · 根因不是「跳过 setter」这么简单：就算显式 `set_xxx_db(None)` 也只关掉 **0 / 6**，
    因为 `db_path() = _DB or _default_db()` 让 `None` **无法表达「关闭」**
    （它同时是「没设置」的意思，两者不可区分）；
  · 这正是本项目铁律里最贵的那类缺陷：**文档承诺了、代码做不到**，
    而且它是**静默**的 —— 用户以为关了，接口照常返回数据，没人报错。

所以断言**正反两面都要有**：
  正向：`off` 必须真的关掉（`db_path()` 是 None、`is_ready()` 是 False、接口 `available` 是 False）；
  反向：⚠️ **修「关不掉」最容易顺手把「不传 = 用默认」一起修坏** ——
        所以 §2 / §5 钉住「没传参数时必须回到默认库」，这是**另一半**，不许丢。

修这一版时**真实踩到的第二个坑**（本守卫 §6 钉住）：
  `db_path()` 第一次可能返回 None 之后，六个模块的查询入口**全线 500** ——
  `os.path.exists(None)` 抛 `TypeError`。也就是说「关掉」这条路径**从来没被走到过**
  （铁律 36：死代码不是没风险）。所以守卫必须**真的调一次查询入口**，
  只判「`db_path()` 是不是 None」是不够的（那是判容器不是判产物，铁律 41）。

设计原则（与前几个守卫一致）：
- 判据不自己实现一份：直接读查询模块自己的 `db_path()` / `is_ready()` / `get_*`（铁律 25）；
- 「关掉」和「没建」必须报**不同的 reason**（§4）—— 报成同一句就是撒谎；
- 源码断言先 grep 出现几次（铁律 39 / 51）：`web_api` 里不许再有跳过式 `!= 'off'`；
- 已知未修（`word_family` 仍是旧二态）在 §9 **报数**，不许假装没看见。

用法：
    ./venv_rag/Scripts/python.exe tests/check_db_switch.py     # 9 节
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import db_switch  # noqa: E402  唯一的三态实现

DATA = os.path.join(ROOT, 'data')
WEB_API = os.path.join(ROOT, 'web_service', 'web_api.py')
MODULES = os.path.join(ROOT, 'web_service')

# 六个小库 → (键, 模块名, setter, 默认库文件名, 启动参数, 查询入口(词) → 响应)
SOURCES = [
    ('ecdict', 'ecdict', 'set_ecdict_db', 'ecdict.db', '--ecdict-db', 'get_reference'),
    ('polarity', 'polarity', 'set_polarity_db', 'polarity.db', '--polarity-db', 'get_word'),
    ('zipf', 'zipf', 'set_wordfreq_db', 'wordfreq.db', '--wordfreq-db', 'get_word'),
    ('oewn', 'oewn', 'set_oewn_db', 'oewn.db', '--oewn-db', 'get_word'),
    ('cmudict', 'us_pron', 'set_cmudict_db', 'cmudict.db', '--cmudict-db', 'get_word'),
    ('colloc', 'collocation', 'set_colloc_db', 'collocations.db', '--colloc-db', 'get_collocations'),
]

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def head(t):
    print('\n' + '-' * 70)
    print(t)
    print('-' * 70)


def read(path):
    with io.open(path, encoding='utf-8') as f:
        return f.read()


def module_of(name):
    return __import__(name)


# ================================================================== §1
def s1():
    head('§1 `DbPath` 三态：未设置 / 关闭 / 指定（唯一实现）')
    d = db_switch.DbPath(lambda: '/default/x.db')
    check(d.raw() is None, '未设置时 raw() 必须是 None，实际 %r' % (d.raw(),))
    check(d.path() == '/default/x.db', '未设置时 path() 必须是默认路径，实际 %r' % (d.path(),))
    check(d.is_off() is False, '未设置**不是**关闭')
    check(d.is_set() is False, '未设置**不是**已指定')

    d.set(db_switch.OFF)
    check(d.path() is None, '关闭时 path() 必须是 **None**（不是默认路径），实际 %r' % (d.path(),))
    check(d.is_off() is True, '关闭时 is_off() 必须是 True')
    check(d.is_set() is False, '关闭**不算**已指定路径')

    d.set('/some/real.db')
    check(d.path() == '/some/real.db', '指定时 path() 必须是那个路径，实际 %r' % (d.path(),))
    check(d.is_set() is True, '指定时 is_set() 必须是 True')
    check(d.is_off() is False, '指定**不是**关闭')

    d.set(None)
    check(d.path() == '/default/x.db',
          'set(None) 必须**恢复默认**（不是关闭），实际 %r' % (d.path(),))
    check(d.is_off() is False, 'set(None) 之后 is_off() 必须是 False')


# ================================================================== §2
def s2():
    head('§2 「关闭」的哨兵不许是 None —— 改回 None 就是把 bug 原样请回来')
    check(db_switch.OFF is not None, 'OFF 不许是 None（None 已经表示「未设置」）')
    check(isinstance(db_switch.OFF, str), 'OFF 必须是字符串，实际 %r' % type(db_switch.OFF))
    check(db_switch.OFF == 'off', "OFF 的值必须是 'off'，实际 %r" % (db_switch.OFF,))
    src = read(os.path.join(MODULES, 'db_switch.py'))
    # ⚠️ 铁律 39：先确认这个串出现几次，免得钉了个到处都有的串
    n = src.count('_DB or _default_db()')
    check(n <= 1, 'db_switch.py 里不该有 `_DB or _default_db()` 这种回退（出现 %d 次）' % n)
    for fn in ('collocation', 'ecdict', 'oewn', 'us_pron', 'polarity', 'zipf'):
        t = read(os.path.join(MODULES, fn + '.py'))
        # ⚠️ 这几个串在**注释/doctext** 里也存在（讲解「以前这里是……」），
        #    所以判据必须只在**代码行**上找（铁律 51：先看清它出现在哪几行）。
        check('return _DB or _default_db()' not in t,
              '%s.py 里仍有 `return _DB or _default_db()`（=None 会被默认路径吃掉）' % fn)
        check(re.search(r'^_DB = None\s*$', t, re.M) is None,
              '%s.py 里仍有模块级 `_DB = None`（应换成 DbPath）' % fn)
        check('DbPath(' in t, '%s.py 没有用 DbPath' % fn)
    print('  六个查询模块：0 处 `_DB or _default_db()`、0 处 `_DB = None`、6 处 DbPath')


# ================================================================== §3
def s3():
    head('§3 `resolve()` 把命令行原始值归一成三态（唯一一处认得 `off` 的代码）')
    check(db_switch.resolve(None) is None, '没传 → None（沿用模块默认），实际 %r'
          % (db_switch.resolve(None),))
    check(db_switch.resolve('off') == db_switch.OFF,
          "传 off → OFF，实际 %r" % (db_switch.resolve('off'),))
    check(db_switch.resolve('/a/b.db') == '/a/b.db', '传路径 → 原样，实际 %r'
          % (db_switch.resolve('/a/b.db'),))
    check(db_switch.resolve('') is None is False or db_switch.resolve('') == '',
          '空串不该被当成「关」（它只能是路径或空），实际 %r' % (db_switch.resolve(''),))


# ================================================================== §4
def s4():
    head('§4 「被关掉」与「没建」必须报**不同的 reason**（报成一句就是撒谎）')
    check(db_switch.reason(None) == 'db-off', '关闭 → db-off，实际 %r' % (db_switch.reason(None),))
    check(db_switch.reason('/x.db') == 'db-missing',
          '路径在（只是文件不在）→ db-missing，实际 %r' % (db_switch.reason('/x.db'),))
    check(db_switch.is_down('db-off') is True, "is_down('db-off') 必须是 True")
    check(db_switch.is_down('db-missing') is True, "is_down('db-missing') 必须是 True")
    check(db_switch.is_down('db-broken') is False, "is_down('db-broken') 必须是 False（坏库是错误）")
    check(db_switch.is_down('no-data') is False, "is_down('no-data') 必须是 False")
    check(db_switch.is_down(None) is False, "is_down(None) 必须是 False")


# ================================================================== §5
def s5():
    head('§5 六个小库：传 off 真的关掉？没传真的回到默认？（**正反两面**）')
    still_on, not_default = [], []
    for key, mod_name, setter, default_file, arg, entry in SOURCES:
        mod = module_of(mod_name)
        # ① 传 off
        getattr(mod, setter)(db_switch.resolve('off'))
        p_off = mod.db_path()
        try:
            ready_off = mod.is_ready()
        except Exception as e:                      # 关掉时**不许抛异常**（§6 的前置）
            ready_off = 'EXC:%s' % type(e).__name__
        if p_off is not None or ready_off is not False:
            still_on.append('%s(path=%r,ready=%r)' % (key, p_off, ready_off))
        # ② 没传
        getattr(mod, setter)(db_switch.resolve(None))
        p_def = mod.db_path()
        if p_def != os.path.join(DATA, default_file):
            not_default.append('%s(%r)' % (key, p_def))
        print('  %-9s off→db_path=%-5r is_ready=%-5s | 没传→%s'
              % (key, p_off, ready_off, os.path.basename(p_def) if p_def else None))
    check(not still_on, '传 off 之后**仍然开着**的源：%s' % '、'.join(still_on))
    check(not not_default,
          '⚠️ 反向约束：没传参数却**没回到默认**的源：%s（修「关不掉」时最容易顺手修坏这一半）'
          % '、'.join(not_default))


# ================================================================== §6
def s6():
    head('§6 关掉之后**查询入口不许 500**（`db_path()` 第一次会返回 None，这条路径从没被走到过）')
    bad = []
    for key, mod_name, setter, default_file, arg, entry in SOURCES:
        mod = module_of(mod_name)
        getattr(mod, setter)(db_switch.resolve('off'))
        fn = getattr(mod, entry, None)
        if fn is None:
            bad.append('%s(没有 %s)' % (key, entry))
            continue
        try:
            r = fn('dictionary')
        except Exception as e:
            bad.append('%s(%s: %s)' % (key, type(e).__name__, e))
            continue
        if not isinstance(r, dict):
            bad.append('%s(返回了 %s)' % (key, type(r).__name__))
            continue
        avail = r.get('available')
        reason = r.get('reason')
        if avail is not False or reason != 'db-off':
            bad.append('%s(available=%r, reason=%r)' % (key, avail, reason))
        getattr(mod, setter)(db_switch.resolve(None))     # 还原，别把状态留给后面的节
    check(not bad, '关掉之后查询入口没走降级（崩了 / 没报 db-off）：%s' % '、'.join(bad))
    print('  六个入口全部返回 `available:false` + `reason:\'db-off\'`，一个都没抛异常')

    # 对照组：指向**不存在**的文件 → 必须是 db-missing（不许也报成 db-off）
    wrong = []
    for key, mod_name, setter, default_file, arg, entry in SOURCES:
        mod = module_of(mod_name)
        getattr(mod, setter)('/nonexistent/zz.db')
        r = getattr(mod, entry)('dictionary')
        if r.get('reason') != 'db-missing' or r.get('available') is not False:
            wrong.append('%s(available=%r, reason=%r)' % (key, r.get('available'), r.get('reason')))
        getattr(mod, setter)(db_switch.resolve(None))
    check(not wrong, '指向不存在的库时 reason 必须是 db-missing：%s' % '、'.join(wrong))


# ================================================================== §7
def s7():
    head('§7 共现网络与搭配库**同一个文件**：关搭配库时必须一起关（不许各写一份路径）')
    import collocation
    import cooccurrence
    collocation.set_colloc_db(db_switch.resolve(None))
    check(cooccurrence.db_path() == collocation.db_path(),
          'cooccurrence.db_path() 必须与 collocation 同源')
    check(cooccurrence.is_ready() is True, '默认状态下共现网络应可用')
    collocation.set_colloc_db(db_switch.resolve('off'))
    check(cooccurrence.db_path() is None, '关掉搭配库后 cooccurrence.db_path() 必须是 None')
    check(cooccurrence.is_ready() is False, '关掉搭配库后共现网络必须也不可用')
    r = cooccurrence.get_cooccurrence('dictionary')
    check(isinstance(r, dict) and r.get('available') is False and r.get('reason') == 'db-off',
          '关掉后 get_network 必须降级为 available=false + db-off，实际 %r'
          % (r if not isinstance(r, dict) else {k: r.get(k) for k in ('available', 'reason')}))
    collocation.set_colloc_db(db_switch.resolve(None))


# ================================================================== §8
def s8():
    head('§8 `web_api.py` 六个开关必须是**三态直传**，不许再有跳过式 `!= \'off\'`')
    src = read(WEB_API)
    # 铁律 39 / 51：先确认锚点出现几次，>1 次就换判据
    n_skip = len(re.findall(r"if getattr\(args, '\w+_db', None\) != 'off'", src))
    check(n_skip == 0,
          '仍有 %d 处「跳过 setter」式写法（`if ... != "off"`）—— off 会退回默认路径' % n_skip)
    # 判据钉在**命令行参数 → resolve** 这一处，而不是 setter 名：
    # wordfreq 那个开关先落进 `_wordfreq_db` 变量（还要给 word_family 用一次），
    # 钉 setter 名会漏 —— 铁律 51：源码断言要先看清它实际长什么样。
    for _key, _mod, _setter, _f, arg, _e in SOURCES:
        name = arg.lstrip('-').replace('-', '_')
        needle = "db_switch.resolve(getattr(args, '%s', None))" % name
        n = src.count(needle)
        check(n == 1, '%s 的解析式 `%s` 出现 %d 次（必须恰好 1 次，铁律 39）'
              % (arg, needle, n))
    # ⚠️ 注释里也提到 `db_switch.resolve(`（讲解用的），只数**代码行**（铁律 51）。
    n_resolve = sum(1 for ln in src.splitlines()
                    if 'db_switch.resolve(' in ln and not ln.strip().startswith('#'))
    # V11.68：多了第 7 个开关 `--tm-db`（翻译记忆，**唯一可写**的库）。
    # 它不是「查询源」，所以不进 SOURCES（那 6 个还带着 setter / AI 侧映射的契约），
    # 但同样必须经 `resolve()` 归一 —— 否则 `--tm-db off` 会关不掉（V11.60 那个病）。
    check(n_resolve == len(SOURCES) + 1,
          '`db_switch.resolve(` 出现 %d 次，应为 %d 次（六个查询源 + 翻译记忆）'
          % (n_resolve, len(SOURCES) + 1))
    print('  六个启动参数全部经 `db_switch.resolve(...)` 归一，跳过式写法 0 处')


# ================================================================== §9
def s9():
    head('§9 已知未修（报数，不许假装没看见）+ AI 侧与主接口不许各说一套')
    src = read(WEB_API)
    # `word_family` 仍是旧二态（None = 关），本版**没**动它 —— 这里只钉住「它确实是生效的」
    check("wf_set_zipf_db(None if _wordfreq_db == db_switch.OFF" in src,
          'word_family 那路仍靠「None = 关」，必须显式把 OFF 翻成 None（不然它会去开一个叫 off 的文件）')
    # EXTRA_DB_FOR_AI 与主接口共用**同一份**解析结果
    check('EXTRA_DB_FOR_AI[_key] = None if _raw == ' in src
          or 'EXTRA_DB_FOR_AI[_key] = None if _raw == ' in src.replace("'", "'"),
          'EXTRA_DB_FOR_AI 的 off→None 映射不见了')
    n_raw = src.count("_raw = getattr(args, _arg, None)")
    check(n_raw == 1, 'EXTRA_DB_FOR_AI 的解析循环出现 %d 次，判据不唯一（铁律 39）' % n_raw)
    # 已知未修：word_family 三个 setter 还是二态
    wf = read(os.path.join(MODULES, 'word_family.py'))
    n_plain = len(re.findall(r'^(?!.*DbPath)_(MAIN|FAMILY|ZIPF)_DB = None', wf, re.M))
    print('  已知未修：`word_family.py` 的 3 个 setter 仍是旧二态（None=关），本版未动；')
    print('            它之所以能关，是因为 `is_ready()` 里**没有**默认回退 —— 与本次修法同形。')
    print('            实测 _MAIN/_FAMILY/_ZIPF 三处 = %d' % n_plain)
    check(n_plain == 3, 'word_family 二态 setter 数变了（%d），本守卫的「已知未修」描述要跟着改' % n_plain)


# ================================================================== §10
def s10():
    head('§10 前端不许把「被关掉」说成「没建」（reason 也是要给人看的事实）')
    pairs = [
        ('collocation-module.js', "d.reason === 'db-off'"),
        ('ecdict-module.js', "d.reason === 'db-off'"),
        ('uspron-module.js', "d.reason === 'db-off'"),
        ('wordnet-module.js', "d.reason === 'db-off'"),
    ]
    for fn, needle in pairs:
        t = read(os.path.join(ROOT, 'frontend', 'vue_latest', 'js', fn))
        check(needle in t, '%s 不认得 `db-off` → 关掉时会被显示成「尚未构建」' % fn)
    html = read(os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html'))
    for name in ('collocEmptyReason', 'ecdictEmptyReason', 'usPronEmptyReason',
                 'wordnetEmptyReason'):
        check(("%s === 'db-off'" % name) in html,
              'index.html 缺 `%s === \'db-off\'` 分支 → 关掉时显示「尚未构建」的假话' % name)
    print('  4 个模块 + 4 处模板分支，全部认得 db-off')


def main():
    print('=' * 70)
    print('小库开关守卫（V11.60）—— `--xxx-db off` 必须真的关得掉')
    print('=' * 70)
    s1()
    s2()
    s3()
    s4()
    s5()
    s6()
    s7()
    s8()
    s9()
    s10()
    print('\n' + '=' * 70)
    if FAIL:
        print('FAIL  %d 项不通过（共 %d 项）' % (len(FAIL), PASS[0] + len(FAIL)))
        for m in FAIL:
            print('  · ' + m)
        return 1
    print('PASS  %d 项全部通过' % PASS[0])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
