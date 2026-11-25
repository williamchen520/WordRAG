#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tests/check_concurrency.py —— 后端并发守卫：模块级可变全局必须登记并发策略（V11.132）

为什么需要它（V11.132）
-----------------------
V11.121 审计时记下的一条：「后端没有并发守卫（`vocab_sync._TOKENS` / `collocation._RE_CACHE`
都无锁）」。查下去发现，**「无锁」本身不一定是 bug**：

  · `_TOKENS` 在请求线程里只做单键 `get` / `pop` / `[]=`，没有一处遍历 ——
    CPython 的 dict 单键操作在 GIL 下是原子的，所以今天不会炸；
  · `collocation._RE_CACHE` 当时同样只做 `get` + 单键写入（**V11.133 已换掉**，
    见下）；
  · `glossary.TERMS` 在 import 期建好，之后**只读**；
  · `ai/providers.py::_PROBE_CACHE` 是**真加了锁**的（`_PROBE_LOCK` 懒创建）。

真正的问题是**没有人看着这件事**：前三个全局的「安全性」全靠当前这几行代码恰好只做原子
操作。哪天有人在 `_TOKENS` 上加一句 `for t, rec in _TOKENS.items()` 做过期清理
（一个非常自然的改动），立刻就是 `RuntimeError: dictionary changed size during iteration` ——
而且**偶发**，本地跑一千次都不一定撞上，线上在并发请求里炸。

所以这条守卫不要求全部加锁，它要求：**每一个模块级可变全局都有明确的并发策略，并且
这个策略被机器复核**。

  §1 普查：`web_service/**/*.py`（递归，含 `routes/` 与 `ai/`）的模块级 dict / list / set
     必须全部出现在 `POLICY` 里。新增一个全局缓存 = **必须表态** ——
     这是唯一能发现「有人悄悄加了个缓存」的机制。
  §1b 看不见的那种缓存（V11.133）：`functools.cache` 与 `lru_cache(maxsize=None)` 与裸
     dict 一样**无上限**，但它们不是模块级容器 —— §1 的普查扫不到。不专门认一下，
     「把无界 dict 换成 `@cache`」就会从一张红牌变成没人看见。
  §2 复核：按策略机器验证用法形态 ——
       `atomic-keys`            只许单键 get/set/pop；出现遍历 / clear / update /
                                setdefault / 解包 / 函数内整容器替换就判红；
       `read-only-after-init`  函数体里不许出现任何写；
       `locked`                函数里每一次访问都必须发生在 `with <锁>:` 里面，
                                且模块级确实有那个锁对象。
  §3 压测：8 线程 × 若干词并发打真实现（`_phrase_re` 与 `_TOKENS` 的单键读写），
     断言无异常、`_phrase_re` 确实挂着**有上限**的 `lru_cache` —— 「当前实现确实只做
     原子操作」的**运行时**证据。
  §4 自测：合成源码喂**真的那个** `judge()`，五种形态各一条。

⚠️ 这条守卫不检查「锁用得对不对」（有没有死锁、锁的粒度），只检查「有没有」。
   它是一张**看得见的登记表**，不是并发正确性的证明。

用法：python tests/check_concurrency.py     （仓库根目录）
退出码 0 = 合格；1 = 有模块级全局没登记 / 用法超出了它声明的策略。
"""
import ast
import io
import os
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, 'web_service')

PASS = []
FAIL = []


def check(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print(('  ✓ ' if cond else '  ✗ ') + msg)


def make_console_safe():
    try:
        sys.path.insert(0, ROOT)
        from web_service.console_io import make_console_safe as _impl
        _impl()
    except Exception:
        try:
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass


def read(p):
    with io.open(p, encoding='utf-8', newline='') as fh:
        return fh.read()


# ---------------------------------------------------------------------------
# 登记表：模块级可变全局 → (策略, 为什么安全 / 边界在哪)
# 键是 `相对 web_service 的路径::变量名`。§1 拿实际普查结果和它比，多一个少一个都红。
# ---------------------------------------------------------------------------
POLICY = {
    'vocab_sync.py::_TOKENS': (
        'atomic-keys',
        '请求线程只做单键 get / pop / [] =。**不许遍历** —— 遍历时别的线程 pop 一下就是 '
        'RuntimeError: dictionary changed size during iteration'),
    # ⚠️ V11.133：`collocation.py::_RE_CACHE` 从这张表里**删掉了** —— 不是因为它不重要，
    #    而是因为那个模块级 dict 已经不存在了：换成 `functools.lru_cache(maxsize=1024)`
    #    （原来登记的理由里写着「无上限（known debt）」，现在这条债还掉了）。
    #    它的有界性由 §1b + §3 量，而不是由「模块级容器」这条普查看住 ——
    #    lru_cache 的状态在装饰器闭包里，普查看不见。**这也正是 §1b 存在的原因。**
    'glossary.py::TERMS': (
        'read-only-after-init',
        'import 期 `dict(LABELS)` + `update(_DATA[...])` 建好，之后只读'),
    'ai/providers.py::_PROBE_CACHE': (
        'locked',
        '探活结果缓存，10s TTL；读写都套在 `_PROBE_LOCK` 里（懒创建，便于纯函数测试）'),
    'routes/translate.py::_TM_DOWN_WARNED': (
        'atomic-keys',
        '「这条原因已经提示过」的集合：`in` 判一下 + `add`。单键原子；两个线程同时 miss '
        '只会多打一行日志，不会崩也不会错数据'),
}

# 单键操作：在 GIL 下原子，允许
ATOMIC_ATTRS = {'get', 'pop'}
# 非原子的「整容器」操作：遍历 / 清空 / 批量改写
WHOLE_ATTRS = {'items', 'keys', 'values', 'clear', 'update', 'setdefault',
               'popitem', 'copy', '__iter__', '__len__'}


def _parent_map(tree):
    parent = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parent[child] = node
    return parent


def module_globals(src):
    """模块级可变容器：`X = {}` / `X = []` / `X = set()` 之类。"""
    tree = ast.parse(src)
    out = []
    for n in tree.body:
        if not (isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name)):
            continue
        v = n.value
        empty = ((isinstance(v, ast.Dict) and not v.keys)
                 or (isinstance(v, ast.List) and not v.elts))
        ctor = (isinstance(v, ast.Call) and isinstance(v.func, ast.Name)
                and v.func.id in ('dict', 'list', 'set', 'defaultdict', 'OrderedDict'))
        if empty or ctor:
            out.append((n.targets[0].id, n.lineno))
    return out


def has_lock_object(src):
    """模块级有没有一个「锁」对象（`_LOCK` / `_PROBE_LOCK` / `LOCK = Lock()` …）。"""
    tree = ast.parse(src)
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 \
                and isinstance(n.targets[0], ast.Name) \
                and 'lock' in n.targets[0].id.lower():
            return True
    return False


def unbounded_caches(src):
    """模块里**无上限**的缓存装饰器 → [(行号, 写法)]。

    三类写法要分开看：
      · `@functools.cache` —— 就等于 `lru_cache(maxsize=None)`，名字好听而已，**无上限**；
      · `@lru_cache(maxsize=None)` / `@lru_cache(None)` —— 显式声明「永不淘汰」，**无上限**；
      · 裸 `@lru_cache`（默认 `maxsize=128`）与 `@lru_cache(maxsize=N)` —— 有上限，放过。

    ⚠️ 为什么要单独一条：这几种缓存的状态都在装饰器的闭包里，**不是模块级容器**，
    所以 §1 的普查永远看不见它们。把 `_RE_CACHE` 换成 `@cache` 就能让 `POLICY` 里的
    一条红牌凭空消失，而内存照样只涨不落 —— 那才是真正难发现的假绿。
    """
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    imported = set()
    for n in tree.body:
        if isinstance(n, ast.ImportFrom) and (n.module or '').split('.')[0] == 'functools':
            for a in n.names:
                imported.add(a.asname or a.name)
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for d in n.decorator_list:
            target = d.func if isinstance(d, ast.Call) else d
            name = None
            if isinstance(target, ast.Attribute) and target.attr in ('cache', 'lru_cache'):
                name = target.attr          # functools.cache / functools.lru_cache
            elif isinstance(target, ast.Name) and target.id in ('cache', 'lru_cache') \
                    and target.id in imported:
                name = target.id            # from functools import cache / lru_cache
            if name is None:
                continue
            if name == 'cache':
                out.append((n.lineno, '@cache（= lru_cache(maxsize=None)）'))
                continue
            maxsize = None                  # 裸装饰器 = 默认 128，算有上限
            if isinstance(d, ast.Call):
                if len(d.args) >= 1:
                    maxsize = d.args[0]
                for kw in d.keywords:
                    if kw.arg == 'maxsize':
                        maxsize = kw.value
            if isinstance(maxsize, ast.Constant) and maxsize.value is None:
                out.append((n.lineno, '@lru_cache(maxsize=None)'))
    return out


def _in_function(node, parent):
    cur = node
    while cur in parent:
        cur = parent[cur]
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return cur
    return None


def _is_lock_expr(node):
    for x in ast.walk(node):
        if isinstance(x, ast.Name) and 'lock' in x.id.lower():
            return True
        if isinstance(x, ast.Attribute) and 'lock' in x.attr.lower():
            return True
    return False


def _inside_lock(node, parent):
    cur = node
    while cur in parent:
        cur = parent[cur]
        if isinstance(cur, ast.With) and any(_is_lock_expr(i.context_expr)
                                             for i in cur.items):
            return True
    return False


def judge(src, var, kind):
    """按策略审一个全局的用法，返回问题列表。纯函数 —— 自测和真跑共用这一份。"""
    tree = ast.parse(src)
    parent = _parent_map(tree)
    problems = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Name) and node.id == var):
            continue
        p = parent.get(node)
        fn = _in_function(node, parent)

        # 模块级那行定义本身（`_TOKENS = {}`）不是「用法」，任何策略都跳过
        if fn is None and isinstance(p, ast.Assign) \
                and any(t is node for t in p.targets):
            continue

        # ---- read-only-after-init：函数体里任何写都算违规 ----
        if kind == 'read-only-after-init':
            if fn is None:
                continue                      # import 期写入是允许的
            if isinstance(p, ast.Assign) and any(t is node for t in p.targets):
                problems.append('第 %d 行在函数里重新绑定 %s（import 期之后只读）'
                                % (node.lineno, var))
            elif isinstance(p, ast.Subscript) and isinstance(parent.get(p),
                                                             (ast.Assign, ast.AugAssign)):
                problems.append('第 %d 行在函数里写 %s[...]（import 期之后只读）'
                                % (node.lineno, var))
            elif isinstance(p, ast.Attribute) and p.attr in WHOLE_ATTRS:
                problems.append('第 %d 行在函数里调 %s.%s()（import 期之后只读）'
                                % (node.lineno, var, p.attr))
            elif isinstance(p, ast.AugAssign):
                problems.append('第 %d 行在函数里对 %s 做增量赋值' % (node.lineno, var))
            continue

        # ---- locked：函数里每一次访问都要在 `with <锁>:` 里面 ----
        if kind == 'locked':
            if fn is not None and not _inside_lock(node, parent):
                problems.append('第 %d 行访问 %s 时没持锁（策略是 locked）'
                                % (node.lineno, var))
            continue

        # ---- atomic-keys：单键可以，整容器不行 ----
        if isinstance(p, ast.Attribute) and p.attr in WHOLE_ATTRS \
                and p.attr not in ATOMIC_ATTRS:
            problems.append('第 %d 行对 %s 调 .%s() —— 这条全局只声明了「单键原子」，'
                            '整容器操作不是原子的' % (node.lineno, var, p.attr))
        elif isinstance(p, (ast.For, ast.AsyncFor)) and p.iter is node:
            problems.append('第 %d 行遍历 %s —— 并发下会 RuntimeError: '
                            'dictionary changed size during iteration' % (node.lineno, var))
        elif isinstance(p, ast.comprehension) and p.iter is node:
            problems.append('第 %d 行的推导式遍历了 %s（同上）' % (node.lineno, var))
        elif isinstance(p, ast.Starred):
            problems.append('第 %d 行把 %s 解包（等价遍历）' % (node.lineno, var))
        elif fn is not None and isinstance(p, (ast.Assign, ast.AugAssign)) \
                and any(t is node for t in getattr(p, 'targets', [])):
            # ⚠️ 只认**函数体内**的重新绑定：模块级那行是定义本身
            problems.append('第 %d 行在函数里重新绑定 %s（整容器替换：会丢并发写入）'
                            % (node.lineno, var))
        elif fn is not None and isinstance(p, ast.Compare) \
                and any(t is node for t in (p.left, *p.comparators)) \
                and any(isinstance(op, (ast.Eq, ast.NotEq)) for op in p.ops):
            # 只抓**整容器相等比较**（`_TOKENS == {}`）。`x in _TOKENS` 是单键哈希查找，
            # 在 GIL 下原子 —— 把它也判红的话，「见过就跳过」这种写法就没法用了
            # （`routes/translate.py::_TM_DOWN_WARNED` 正是这么写的）。
            problems.append('第 %d 行在函数里把 %s 整体比较（等价读整个容器）'
                            % (node.lineno, var))
    return problems


def stress():
    """真多线程压测：证明「只做单键操作」这句话在运行时成立。"""
    sys.path.insert(0, SERVICE)
    import collocation          # noqa: E402
    import vocab_sync           # noqa: E402

    phrases = ['bank account', 'take off', 'well-known', "bank's", 'give up',
               'look after', 'in spite of', 'run out of']
    errors = []

    def worker():
        for _ in range(60):
            for ph in phrases:
                try:
                    r = collocation._phrase_re(ph)
                    if not getattr(r, 'pattern', ''):
                        errors.append('_phrase_re(%r) 返回了非正则' % ph)
                        return
                    vocab_sync._TOKENS[ph] = {'user_id': 1, 'name': ph, 'ts': 0.0}
                    if vocab_sync._TOKENS.get(ph) is None:
                        errors.append('_TOKENS 并发写过就读不到：%r' % ph)
                        return
                    vocab_sync._TOKENS.pop(ph, None)
                except Exception as exc:                     # noqa: BLE001
                    errors.append('%s: %r' % (type(exc).__name__, exc))
                    return

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    check(not errors, '8 线程 × 60 轮：并发打 _phrase_re / _TOKENS 没有异常（%s）'
                      % (errors[:2] or '无'))
    info = collocation._phrase_re.cache_info()
    check(info.maxsize == collocation.RE_CACHE_MAX and info.maxsize is not None,
          'V11.133：「%s」挂着**有上限**的 lru_cache（maxsize=%r，约定 %r）—— '
          '不再是只涨不落的 dict' % ('_phrase_re', info.maxsize,
                                     collocation.RE_CACHE_MAX))
    check(info.currsize == len(phrases) and info.hits >= 1,
          '并发打完：缓存里有 %d 条、命中 %d 次（同一短语只编译一次）'
          % (info.currsize, info.hits))
    same = all(collocation._phrase_re(p) is collocation._phrase_re(p) for p in phrases)
    check(same, '同一个短语并发编译后只留一个正则对象（不会每线程各造一份）')


def main():
    print('后端并发守卫（V11.132）—— 模块级可变全局必须有登记过的并发策略')
    print('=' * 74)

    found = {}
    srcs = {}
    nfiles = 0
    for dirpath, dirnames, filenames in os.walk(SERVICE):
        dirnames[:] = [d for d in dirnames if d != '__pycache__']
        for f in sorted(filenames):
            if not f.endswith('.py'):
                continue
            full = os.path.join(dirpath, f)
            rel = os.path.relpath(full, SERVICE).replace(os.sep, '/')
            nfiles += 1
            try:
                src = read(full)
                srcs[rel] = src
                for var, lineno in module_globals(src):
                    found['%s::%s' % (rel, var)] = lineno
            except SyntaxError as exc:
                check(False, '%s 读不成 AST：%r' % (rel, exc))

    print('\n§1 普查与登记表对账（递归扫 %d 个模块）' % nfiles)
    for key in sorted(found):
        check(key in POLICY, '%s（第 %d 行）在 POLICY 里登记了并发策略'
                             % (key, found[key]))
    for key in sorted(POLICY):
        check(key in found, 'POLICY 里的 %s 仍然存在（登记表没过期）' % key)

    print('\n§1b 无上限的缓存装饰器（在 §1 普查里看不见，但一样只涨不落）')
    sites = [(rel, ln, how) for rel in sorted(srcs)
             for ln, how in unbounded_caches(srcs[rel])]
    for rel, ln, how in sites:
        check(False, '%s:%d 用了 %s —— 无上限缓存，满了不会淘汰' % (rel, ln, how))
    check(not sites, '无上限的缓存装饰器 %d 处（`functools.cache` / `lru_cache(maxsize=None)`；'
                     '扫了 %d 个模块）' % (len(sites), len(srcs)))

    print('\n§2 按策略复核用法形态')
    for key in sorted(POLICY):
        if key not in found:
            continue
        mod, var = key.split('::')
        kind, why = POLICY[key]
        src = read(os.path.join(SERVICE, mod))
        if kind == 'locked':
            check(has_lock_object(src), '%s 声明 locked，模块里确实有锁对象' % key)
        problems = judge(src, var, kind)
        check(not problems, '%s 的用法符合 `%s` %s'
                            % (key, kind,
                               '' if not problems else '：' + problems[0]))
        for extra in problems[1:]:
            check(False, '%s：%s' % (key, extra))

    print('\n§3 运行时压测（真多线程）')
    stress()

    print('\n§4 自测（合成源码 → 真 judge）')
    ATOMIC_OK = (
        '_TOKENS = {}\n'
        'def f(t):\n'
        '    _TOKENS[t] = 1\n'
        '    _TOKENS.pop(t, None)\n'
        '    return _TOKENS.get(t)\n')
    ATOMIC_COPY = (
        '_TOKENS = {}\n'
        'def sweep():\n'
        '    for k in list(_TOKENS):\n'
        '        _TOKENS.pop(k, None)\n')
    ATOMIC_BAD = (
        '_TOKENS = {}\n'
        'def sweep():\n'
        '    for k in _TOKENS.items():\n'
        '        pass\n')
    RO_OK = ('TERMS = {}\n'
             "TERMS.update({'a': 1})\n"
             'def g(k):\n'
             '    return TERMS.get(k)\n')
    RO_BAD = ('TERMS = {}\n'
              'def g(k):\n'
              "    TERMS.update({'b': 2})\n"
              '    return TERMS.get(k)\n')
    LOCK_OK = ('_C = {}\n'
               '_LOCK = None\n'
               'def f(k):\n'
               '    with _LOCK:\n'
               '        return _C.get(k)\n')
    LOCK_BAD = ('_C = {}\n'
                '_LOCK = None\n'
                'def f(k):\n'
                "    _C['x'] = 1\n"
                '    with _LOCK:\n'
                '        return _C.get(k)\n')
    MEMBER_OK = ('_SEEN = set()\n'
                 'def f(k):\n'
                 '    if k in _SEEN:\n'
                 '        return\n'
                 '    _SEEN.add(k)\n')
    MEMBER_BAD = ('_SEEN = set()\n'
                  'def f(other):\n'
                  '    return _SEEN == other\n')
    cases = [
        ('atomic-keys：单键读写', ATOMIC_OK, 'atomic-keys', '_TOKENS', 0),
        ('atomic-keys：先 list() 再遍历（安全写法）', ATOMIC_COPY, 'atomic-keys',
         '_TOKENS', 0),
        ('atomic-keys：直接遍历 .items()', ATOMIC_BAD, 'atomic-keys', '_TOKENS', 1),
        ('atomic-keys：in + add（成员判断是单键查找）', MEMBER_OK, 'atomic-keys',
         '_SEEN', 0),
        ('atomic-keys：整容器相等比较', MEMBER_BAD, 'atomic-keys', '_SEEN', 1),
        ('read-only-after-init：import 期建表 + 只读', RO_OK,
         'read-only-after-init', 'TERMS', 0),
        ('read-only-after-init：函数里 update', RO_BAD,
         'read-only-after-init', 'TERMS', 1),
        ('locked：都在 with 里', LOCK_OK, 'locked', '_C', 0),
        ('locked：有一处裸写', LOCK_BAD, 'locked', '_C', 1),
    ]
    for label, src, kind, var, want in cases:
        got = judge(src, var, kind)
        check(len(got) == want, '自测「%s」：判出 %d 个问题（期望 %d）%s'
                                % (label, len(got), want,
                                   ('：' + got[0][:60]) if got else ''))

    # ---- §1b 自测：无上限缓存装饰器（这几种在 §1 普查里完全看不见）----
    print('\n自测 §1b（合成装饰器 → 真 unbounded_caches）')
    CACHE_CASES = [
        ('functools.cache（= maxsize=None）',
         'import functools\n@functools.cache\ndef f(x):\n    return x\n', 1),
        ('from functools import cache',
         'from functools import cache\n@cache\ndef f(x):\n    return x\n', 1),
        ('lru_cache(maxsize=None)',
         'from functools import lru_cache\n@lru_cache(maxsize=None)\n'
         'def f(x):\n    return x\n', 1),
        ('lru_cache 位置参数 None',
         'from functools import lru_cache\n@lru_cache(None)\ndef f(x):\n    return x\n', 1),
        ('裸 lru_cache（默认 128，有上限）',
         'from functools import lru_cache\n@lru_cache\ndef f(x):\n    return x\n', 0),
        ('lru_cache(maxsize=N)（这正是 collocation 的写法）',
         'import functools\n@functools.lru_cache(maxsize=1024)\n'
         'def f(x):\n    return x\n', 0),
        ('同名但不是 functools 的（没 import 就别乱认）',
         'from somewhere import cache\n@cache\ndef f(x):\n    return x\n', 0),
    ]
    for label, src, want in CACHE_CASES:
        got = unbounded_caches(src)
        check(len(got) == want, '自测 §1b「%s」：判出 %d 处（期望 %d）%s'
                                % (label, len(got), want,
                                   ('：' + got[0][1]) if got else ''))

    print('\n' + '=' * 74)
    if FAIL:
        print('PASS %d 项，FAIL %d 项' % (len(PASS), len(FAIL)))
        for m in FAIL:
            print('  ✗ %s' % m)
        return 1
    print('PASS %d 项，0 项失败（扫描 %d 个模块，登记 %d 个模块级可变全局）'
          % (len(PASS), nfiles, len(POLICY)))
    return 0


if __name__ == '__main__':
    make_console_safe()
    sys.exit(main())
