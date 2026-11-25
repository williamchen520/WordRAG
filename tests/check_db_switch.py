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
# P4：`main()`（argparse + 十个 `--*-db` 的三态归一）整块搬进 server_main.py。
# §8/§9 断的是**启动参数**的接线，靶文件必须跟着走 —— 继续读 web_api.py 只会
# 得到「开关数 0 个」「解析式出现 0 次」这种集体崩，而那种红很容易被顺手放宽。
MAIN_SRC = os.path.join(ROOT, 'web_service', 'server_main.py')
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
SKIP = []          # 判不了的项：本机缺前置数据 —— **既不是通过，也不是失败**


def check_if(ready, cond, msg):
    """前置条件不满足时记 SKIP，不判红。

    「默认状态下 XX 应可用」这类断言依赖 `data/` 里的那个库在不在。本机没有库文件时
    它必然红，而原因**不是开关坏了，是没有数据** —— 与 `check_translate_ledger` 的
    `ok_if` 同一口径：判不了就说判不了，整条守卫 rc=2，不冒充通过也不冒充失败。
    """
    if ready:
        check(cond, msg)
    else:
        SKIP.append(msg)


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


def _code_tokens(path):
    """把源码切成「只有代码」的 token 串（丢掉注释、文档字符串、空白）。

    ⚠️ 为什么不能用 `'xxx' in src`：本版在 `word_family.py` 的**注释和文档字符串**里
    写了「以前这里是 `_ZIPF_DB or _default_zipf_db()`」这句历史说明 ——
    字符串判据会把**教训本身**当成缺陷，于是守卫逼人去删注释（铁律 51 的反面）。
    """
    import io as _io
    import tokenize
    out = []
    with _io.open(path, 'rb') as f:
        for t in tokenize.tokenize(f.readline):
            if t.type in (tokenize.COMMENT, tokenize.STRING,
                          tokenize.NL, tokenize.NEWLINE,
                          tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING):
                continue
            out.append(t.string)
    return out


def _has_seq(toks, seq):
    """token 串里有没有连续出现 `seq` 这一段。"""
    n = len(seq)
    return any(toks[i:i + n] == list(seq) for i in range(len(toks) - n + 1))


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

    # V11.72：`is_closed()` 是「关闭」的**唯一**判据（`ai_helper` 以前自己写 `v == 'off'`）。
    check(db_switch.is_closed(db_switch.OFF) is True, 'is_closed(OFF) 必须是 True')
    check(db_switch.is_closed(None) is True, 'is_closed(None) 必须是 True（表里「明确关闭」的旧写法）')
    check(db_switch.is_closed(False) is True, 'is_closed(False) 必须是 True（AI 侧历史上用过布尔）')
    check(db_switch.is_closed('/real/x.db') is False, 'is_closed(路径) 必须是 False')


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
    check_if(os.path.isfile(collocation.db_path() or ''),
             cooccurrence.is_ready() is True, '默认状态下共现网络应可用')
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
    head('§8 `server_main.py` 十个开关必须是**三态直传**，不许再有跳过式 `!= \'off\'`')
    src = read(MAIN_SRC)
    # P4：启动参数搬走之后，web_api.py 里**不该**再出现解析式（出现了就是第二份）。
    # ⚠️ 只数**代码行**：这个文件的注释里就在解释 `db_switch.resolve()` 是什么
    #    （铁律 51 —— 本项目已经栽过 11 次「守卫读到自己写的说明」）。
    api_src = read(WEB_API)
    api_code = [ln for ln in api_src.splitlines() if not ln.strip().startswith('#')]
    n_api_resolve = sum(1 for ln in api_code if 'db_switch.resolve(' in ln)
    check(n_api_resolve == 0,
          'web_api.py 里还有 %d 行 `db_switch.resolve(` —— 启动参数不该在装配层出现第二份'
          % n_api_resolve)
    n_api_args = sum(1 for ln in api_code if 'add_argument(' in ln)
    check(n_api_args == 0,
          'web_api.py 里还有 %d 行 `add_argument(` —— argparse 只许住在 server_main.py'
          % n_api_args)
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
    # V11.72：`--user-db` / `--family-db` 也并进来了 → 开关总数 7 → **9**。
    # V11.73：新增第 10 个 `--degree-scale-db`（程度级阶）→ **10**。
    # 判据改成「**从 argparse 数出来**再和 resolve 对上」，并且把 10 这个数字**钉死**：
    # 以后谁再加一个 `--xxx-db`，这里必红，逼他顺手接上三态（铁律 39）。
    # ⚠️ 字符类必须带 `-`：V11.73 的 `--degree-scale-db` 里带连字符，
    #    用 `[a-z_]+-db` 数出来只有 9 个 —— 会漏掉新开关却报「应为 9」，
    #    于是「新增开关必须接三态」这条网就漏了（本版实测踩到）。
    flags = re.findall(r"add_argument\('--([a-z][a-z-]*-db)'", src)
    check(len(flags) == 10,
          '`--*-db` 开关数变成 %d 个（应为 10）—— 新增开关必须同时接上 `db_switch.resolve()`，'
          '并更新本守卫与量测脚本' % len(flags))
    check(n_resolve == len(flags),
          '`db_switch.resolve(` 出现 %d 次，而开关有 %d 个 —— 有开关没走唯一实现'
          % (n_resolve, len(flags)))
    print('  十个启动参数全部经 `db_switch.resolve(...)` 归一，跳过式写法 0 处')


# ================================================================== §9
def s9():
    head('§9 已知未修已清零：词族 / 单词本也走同一个三态（V11.72）')
    src = read(MAIN_SRC)          # P4：这些接线都在 main() 里，靶文件跟着函数走
    wf = read(os.path.join(MODULES, 'word_family.py'))
    vs = read(os.path.join(MODULES, 'vocab_sync.py'))

    # ① 词频开关**直传**给词族，不许再把 OFF 翻成 None
    check('wf_set_zipf_db(_wordfreq_db)' in src,
          '词频开关没直传给词族（应为 `wf_set_zipf_db(_wordfreq_db)`）')
    check('None if _wordfreq_db' not in src,
          '词族那路又把 OFF 翻成了 None —— 它会被 `_ZIPF_DB or _default_zipf_db()` '
          '接回默认库（半关：主接口关了、词族排序照常在用）')

    # ② AI 侧与主接口**同一份**归一结果，且不许二次比较 off
    check('EXTRA_DB_FOR_AI[_key] = _val' in src,
          'EXTRA_DB_FOR_AI 没存归一后的值（AI 侧与主接口会各算一遍）')
    check('resolve(getattr(args, _arg' not in src,
          'AI 侧又自己调了一次 `resolve()` —— 它该直接读主接口那几个**具名变量**')
    n_tbl = src.count('for _key, _val in (')
    check(n_tbl == 1, 'EXTRA_DB_FOR_AI 的表格出现 %d 处（应恰好 1，铁律 39）' % n_tbl)

    # ③ word_family 三个路径必须是 DbPath，且「关闭被默认接走」必须绝迹
    for name in ('_MAIN_DB', '_FAMILY_DB', '_ZIPF_DB'):
        check(re.search(r'^%s = DbPath\(' % name, wf, re.M) is not None,
              '`word_family.py` 的 %s 还不是 `DbPath`（仍是「None = 关」的二态）' % name)
    wf_toks = _code_tokens(os.path.join(MODULES, 'word_family.py'))
    check(not _has_seq(wf_toks, ['_ZIPF_DB', 'or', '_default_zipf_db', '(', ')']),
          '词族里又出现 `_ZIPF_DB or _default_zipf_db()` —— 这行会把「关闭」变回默认库')
    check(_has_seq(wf_toks, ['zpath', '=', '_ZIPF_DB', '.', 'path', '(', ')']),
          '词族 `/status` 没走三态（应为 `zpath = _ZIPF_DB.path()`）')

    # 行为约束：关掉词频之后，词族的批量取词频必须**真的返回空表**。
    # 只判 `/status` 是不够的：排序走的是 `_zipf_map`，两处各写一遍回退就会「状态说关了、排序还在用」。
    import word_family as _wf_mod
    _wf_mod.set_zipf_db(db_switch.OFF)
    check(_wf_mod._zipf_map(['the']) == {},
          '关掉词频后 `_zipf_map` 仍返回数据 —— 关闭被下游的默认回退接走了')
    _wf_mod.set_zipf_db(None)          # 恢复默认（`None` = 未设置 → 默认路径）

    # 反向约束：「没传 `--family-db`」的历史语义是**用默认库**，不是关闭。
    check('_family_db if _family_db is not None else wf_default_family_db()' in src,
          '「没传 --family-db」必须回到默认库 —— 否则词族默认被关掉（本版真踩过：'
          '`DbPath(None)` 让「未设置」等于「关闭」）')

    # ④ 单词本：状态机 + 路由闸门
    check('_DB = DbPath(' in vs, '`vocab_sync.py` 没换成 `DbPath`（关闭仍表达不出来）')
    check('def _require_db():' in vs, '`vocab_sync.py` 缺 `_require_db()` 闸门（关掉会 500）')
    n_gate = vs.count('_gone = _require_db()')
    check(n_gate == 4, '`_require_db()` 只挂在 %d 条路由上（应为 4 条数据路由）' % n_gate)

    # ⑤ 唯一实现之外，谁也不许再比较 `'off'`。
    # ⚠️ 用 AST 不用正则：`ecdict.py` 的文档字符串里就写着这句教训，
    #    正则会把「教训」算成「缺陷」，于是守卫逼人去改文档（铁律 51）。
    import ast
    bad = []
    for fn in sorted(os.listdir(MODULES)):
        if not fn.endswith('.py') or fn == 'db_switch.py':
            continue
        try:
            tree = ast.parse(read(os.path.join(MODULES, fn)))
        except SyntaxError:
            bad.append('%s(语法错，查不了)' % fn)
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                for v in [node.left] + list(node.comparators):
                    if isinstance(v, ast.Constant) and v.value == 'off':
                        bad.append('%s:%s' % (fn, getattr(node, 'lineno', '?')))
                        break
    check(not bad, '唯一实现之外还有 %d 处自己比较 `off`：%s'
          % (len(bad), '、'.join(bad)))
    print('  九个开关 → 同一个 `resolve()`；词族/单词本三态就位；`off` 比较处 0（文档字符串不算）')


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


# ================================================================== §11
def s11():
    head('§11 关掉之后**不许 500**：单词本 6 条路由（V11.72）')
    import shutil
    import tempfile

    import vocab_sync
    try:
        from web_api import app
    except Exception as e:                                  # noqa: BLE001
        check(False, 'web_api 导入失败（%s: %s）—— §11 无法执行' % (type(e).__name__, e))
        return
    c = app.test_client()
    cases = [
        ('GET', '/api/vocab/status', None),
        ('POST', '/api/vocab/auth/register', {'name': 'guard_x', 'pass': 'abcd'}),
        ('POST', '/api/vocab/auth/login', {'name': 'guard_x', 'pass': 'abcd'}),
        ('GET', '/api/vocab/state', None),
        ('POST', '/api/vocab/sync', {'token': 'nope', 'decks': []}),
        ('POST', '/api/vocab/logout', {'token': 'nope'}),
    ]
    # ⚠️ 「关闭」必须传 `OFF`：三态里 `None` 是**回到默认库**，
    #    用 None 当关闭会拿生产库 `data/vocab_user.db` 做实验（V11.72 真踩过）。
    vocab_sync.set_db_path(db_switch.OFF)
    crashers = []
    for m, ep, body in cases:
        r = c.open(ep, method=m, json=body) if body is not None else c.open(ep, method=m)
        # 判 **500**，不是 `>= 500`：503 是带 reason 的降级，是要的样子（判粗了会造出假红）
        if r.status_code == 500:
            crashers.append('%s %s' % (m, ep))
    check(not crashers, '关掉之后仍 500 的路由：%s' % '、'.join(crashers))

    st = c.get('/api/vocab/status').get_json() or {}
    check(st.get('enabled') is False, '关掉时 status.enabled 应为 False，实际 %r' % (st.get('enabled'),))
    check(st.get('reason') == 'db-off', '关掉时 status.reason 应为 db-off，实际 %r' % (st.get('reason'),))
    check(st.get('db') is None, '关掉时 status.db 必须是 None，实际 %r' % (st.get('db'),))

    # 反向约束：给一个**临时**库就必须全部可用（绝不许碰 data/vocab_user.db）
    tmp = tempfile.mkdtemp(prefix='guard_vocab_')
    try:
        vocab_sync.set_db_path(os.path.join(tmp, 'v.db'))
        st = c.get('/api/vocab/status').get_json() or {}
        check(st.get('enabled') is True and st.get('reason') == 'ok',
              '指向真库时 status 必须 enabled=True / reason=ok，实际 %r' % (st,))
        r = c.post('/api/vocab/auth/register', json={'name': 'guard_x', 'pass': 'abcd'})
        check(r.status_code == 200, '指向真库时注册应 200，实际 %d' % r.status_code)
    finally:
        vocab_sync.set_db_path(db_switch.OFF)      # 收尾指回关闭，绝不指回生产库
        shutil.rmtree(tmp, ignore_errors=True)
    print('  关掉 → 6 条路由 0 个 500；status 说 db-off；给真库 → 200（反向约束）')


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
    s11()
    print('\n' + '=' * 70)
    if FAIL:
        print('FAIL  %d 项不通过（共 %d 项）' % (len(FAIL), PASS[0] + len(FAIL)))
        for m in FAIL:
            print('  · ' + m)
        return 1
    if SKIP:
        print('SKIP  %d 项判不了 / %d 项能判的全通过'
              % (len(SKIP), PASS[0]))
        for m in SKIP:
            print('  · ' + m)
        print('返回 2 = 本机缺前置数据（既不是 PASS，也不是 FAIL）。')
        return 2
    print('PASS  %d 项全部通过' % PASS[0])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
