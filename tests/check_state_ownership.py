# -*- coding: utf-8 -*-
"""状态收口守卫（P1）：6 个启动期值只许有一份，且旧写法必须真的穿透。

## 它在防什么

`web_api.py` 里原有 6 个模块级可变全局（DB_PATH / USER_DB_PATH /
FAMILY_DB_PATH / AI_HELPER / AI_CONFIG / AI_CONFIG_PATH）。P1 把它们搬进
`app_state.py`，并在 `web_api` 末尾装了一个兼容层，让仓库里 16 个测试、
47 处 `web_api.DB_PATH = ...` 继续生效。

搬家这件事有三种坏结局，而且都不报错：

1. **搬了一半**。某处仍是裸名 `DB_PATH`，模块级却已经删了 → 运行时 NameError
   （还算好的）；或者反过来，模块级又加回一个 `DB_PATH = None`，于是有了
   **第二份**状态：handler 读 app_state、外部写模块属性，两边各说各话。
2. **只做读代理**。`web_api.DB_PATH = '<tmp>'` 变成一个没人读的模块属性。
   测试照旧"通过"，实际跑的是生产库、真 AI —— 本项目最怕的假绿。
3. **兼容层悄悄少一项**。改映射表时漏掉一个名字，只有那个名字失效，
   而它对应的恰好是 14 个用例在用的 `AI_HELPER`。

## 判据

| 编号 | 判据 | 它红起来的形状 |
|---|---|---|
| SO-01 | `web_api.__dict__` 里没有这 6 个名字 | 有人把模块级全局加回来了（第二份状态） |
| SO-02 | `web_api.X` 读到的就是 `app_state.state.X` | 只做了写代理、没做读代理 |
| SO-03 | `web_api.X = v` 真的写进 `app_state.state.X` | 只做读代理（47 处旧测试静默失效） |
| SO-04 | `web_api.py` 里不出现 `state.x = ...` | 绕过 `set_*()` 直接赋（半收口） |
| SO-05 | `web_api.py` 里不出现这 6 个裸名、也不 `global` 它们 | 改了一半 |
| SO-06 | `app_state.py` 不 import 任何项目模块 | 又造出一个环 |
| SO-07 | 指纹基线必须覆盖 `main`（一个 `文件::main` 锚点，且该文件里真有 `def main`） | 用"跳过重名"把最该盯的函数放走 |
| SO-08 | `set_*()` 必须落在存在的对象上（实例 vs 模块别搞混） | 把实例 setter 写成模块函数（真踩过，冒烟看不见，跑 `main()` 才炸） |
| SO-09 | 转发名不许被任何函数 `global` 写 | 函数内 global 赋值绕过 `__setattr__` → 开关写进副本，**静默失效且冒烟看不出** |
| SO-10 | 转发名不许有本地副本，写要落到属主模块、回读一致 | import 一份字符串进来当缓存（两个真相，没有守卫能看出分叉） |

`--boot` 是另一种判据：**真跑一遍 `main()`**（不监听端口），验 8 个写点都接上了。
接口冒烟永远看不见启动装配，而那正是 P1 改的地方。

SO-01~SO-03 要真 import `web_api`（需要 flask），缺依赖时判 **2（环境不满足）**，
不判绿 —— 跳过的门禁等于没有。

自证（`--selftest`）不跑真模块：给每个判据喂**人造违规**，看它是否判红。
"永远不会红的判据"和"永远绿的判据"是同一种东西。

用法::

    python tests/check_state_ownership.py            # 需要 flask 环境
    python tests/check_state_ownership.py --selftest # 只验判定逻辑
"""

import argparse
import ast
import io
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

WEB_API = os.path.join(ROOT, 'web_service', 'web_api.py')
APP_STATE = os.path.join(ROOT, 'web_service', 'app_state.py')
BASELINE = os.path.join(ROOT, 'architecture', 'ast_baseline.json')

# 契约：这 6 个名字是**外部世界**（16 个测试 / 脚本）在用、且兼容层必须支持的。
# 它不是从代码里读出来的 —— 读出来就变成"代码支持什么就查什么"，漏项查不出。
EXPECTED = {
    'DB_PATH': 'db_path',
    'USER_DB_PATH': 'user_db_path',
    'FAMILY_DB_PATH': 'family_db_path',
    'AI_HELPER': 'ai_helper',
    'AI_CONFIG': 'ai_config',
    'AI_CONFIG_PATH': 'ai_config_path',
}


def _read(path):
    with open(path, encoding='utf-8', newline='') as fh:
        return fh.read()


# ── 判据实现（纯函数，便于喂人造输入做自证）──────────────────────────────

def check_names_absent(module_dict, expected=EXPECTED):
    """SO-01：模块自己的命名空间里不许再有这 6 个名字。"""
    left = sorted(set(expected) & set(module_dict))
    if left:
        return ['SO-01 模块里又出现了 %s —— 第二份状态：外部写它、handler 读 app_state'
                % ' / '.join(left)]
    return []


def probe_roundtrip(read, write, mapping, state_obj, expected=EXPECTED):
    """SO-02/03：对每个名字做一次「写进去 / 读回来」。

    `read(name)` 对应 `getattr(web_api, name)`；`write(name, v)` 对应
    `setattr(web_api, name, v)`。两个都用哨兵对象比**身份**，不用等值 ——
    值相等可能只是"恰好都是 None"，那正是这次最容易糊过去的地方。
    """
    problems = []
    missing = sorted(set(expected) - set(mapping))
    extra = sorted(set(mapping) - set(expected))
    if missing:
        problems.append('SO-03 映射表少了 %s —— 这些名字的旧写法会变成死赋值' % ' / '.join(missing))
    if extra:
        problems.append('SO-03 映射表多了 %s —— 契约外的名字不该有兼容入口' % ' / '.join(extra))

    for name, attr in sorted(mapping.items()):
        if not hasattr(state_obj, attr):
            problems.append('SO-03 映射到不存在的字段 app_state.state.%s' % attr)
            continue
        old = getattr(state_obj, attr)
        sentinel = object()
        try:
            try:
                write(name, sentinel)
            except Exception as exc:                 # noqa: BLE001 —— 任何异常都算不穿透
                problems.append('SO-03 写 %s 抛了 %s（旧测试会当场报错）'
                                % (name, type(exc).__name__))
                continue
            if getattr(state_obj, attr) is not sentinel:
                problems.append('SO-03 写 %s 没有落到 app_state.state.%s（旧测试会静默失效）'
                                % (name, attr))
            try:
                got = read(name)
            except Exception as exc:                 # noqa: BLE001
                problems.append('SO-02 读 %s 抛了 %s（外部 `web_api.%s` 会 AttributeError）'
                                % (name, type(exc).__name__, name))
                continue
            if got is not sentinel:
                problems.append('SO-02 读 %s 拿到的不是 app_state 里那份' % name)
        finally:
            setattr(state_obj, attr, old)
    return problems


def check_no_direct_store(src, expected=EXPECTED):
    """SO-04：`web_api.py` 里不许出现 `state.x = ...` / `app_state.state.x = ...`。"""
    tree = ast.parse(src)
    bad = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for tgt in targets:
            for t in ast.walk(tgt):
                if isinstance(t, ast.Attribute) and isinstance(t.ctx, ast.Store):
                    owner = t.value
                    if isinstance(owner, ast.Name) and owner.id in ('state', 'app_state'):
                        bad.append('SO-04 第 %d 行直接给 `state.%s` 赋值 —— 走 set_*()'
                                   % (node.lineno, t.attr))
    return bad


def check_setters_exist(src, app_state_mod):
    """SO-08：`state.set_*()` / `app_state.set_*()` 必须真的落在**存在的对象**上。

    这条是补出来的，而且第一版写错过：当时只查了「方法名在 AppState 上存不存在」，
    于是把 `state.set_ai_config(...)` 误写成 `app_state.set_ai_config(...)`
    （setter 是**实例方法**，模块上没有）照样判绿 —— 后台真踩到 AttributeError，
    还是跑 `main()` 才发现的。所以查的是「**谁**在调」，不只是「调的名字」。
    """
    tree = ast.parse(src)
    bad = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)):
            continue
        owner = fn.value.id
        if owner == 'app_state':
            target, where = app_state_mod, '模块 app_state'
        elif owner == 'state':
            target, where = app_state_mod.state, '实例 state'
        else:
            continue
        if fn.attr.startswith('set_') and not hasattr(target, fn.attr):
            bad.append('SO-08 第 %d 行调用 `%s.%s()`，但%s 上没有这个方法'
                       % (node.lineno, owner, fn.attr, where))
    return bad


def check_no_bare_names(src, expected=EXPECTED):
    """SO-05：不许再出现这 6 个裸名，也不许 `global` 它们。"""
    tree = ast.parse(src)
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in expected:
            bad.append('SO-05 第 %d 行还有裸名 %s（搬到 app_state 后它已经不存在）'
                       % (node.lineno, node.id))
        elif isinstance(node, ast.Global):
            left = sorted(set(node.names) & set(expected))
            if left:
                bad.append('SO-05 第 %d 行还 %s 声明 %s'
                           % (node.lineno, 'global', ' / '.join(left)))
    return bad


def check_no_project_imports(src):
    """SO-06：`app_state.py` 除了标准库什么都不许 import（否则又是一个环）。"""
    local = set()
    for folder in (ROOT, os.path.join(ROOT, 'web_service')):
        for name in os.listdir(folder):
            if name.endswith('.py'):
                local.add(name[:-3])
    tree = ast.parse(src)
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split('.')[0]
                if root in local:
                    bad.append('SO-06 第 %d 行 import 了项目模块 %s（会成环）'
                               % (node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                bad.append('SO-06 第 %d 行用了相对导入（相对导入会把它绑死在包结构上）'
                           % node.lineno)
            elif (node.module or '').split('.')[0] in local:
                bad.append('SO-06 第 %d 行 from %s import ...（会成环）'
                           % (node.lineno, node.module))
    return bad


def check_baseline_covers_main(data):
    """SO-07：指纹基线必须覆盖 `main`（按「文件::函数」限定，不许按名字混过去）。

    P4 把 main 搬到了 `server_main.py`，锚点键跟着搬（`文件::函数` 表示「只在该文件
    里找」）。所以这里不再钉死 `web_api.py::main` 这一条字面量 —— 那只会让搬家
    顺带把判据弄红，而红的原因跟「main 进了盲区」毫无关系。
    改判「名字以 `::main` 结尾的锚点恰好一个，且它指向的文件里**真的**定义着 main」：
    搬家只换文件，判据的含义不变；而被 skip 掉（裸名、无 `::`）照样判红。
    """
    recs = [f for f in data.get('functions') or [] if f['name'].split('::')[-1] == 'main']
    if not recs:
        return ['SO-07 指纹基线里没有 main 的锚点 —— 400 行启动装配又进了盲区'
                '（别用"跳过重名"绕过，那正是这一条要防的）']
    if len(recs) > 1:
        return ['SO-07 基线里有 %d 个 main 锚点（%s）—— 同一件事长了两份'
                % (len(recs), '、'.join(r['name'] for r in recs))]
    key = recs[0]['name']
    if '::' not in key:
        return ['SO-07 main 的锚点没按「文件::函数」限定（%r）—— 别处的同名 main '
                '会把它变成歧义条目被跳过' % key]
    path = os.path.join(ROOT, key.split('::')[0])
    if not os.path.isfile(path):
        return ['SO-07 锚点指向的 %s 不存在 —— 基线与代码脱节了' % key.split('::')[0]]
    try:
        with io.open(path, encoding='utf-8') as fh:
            tree = ast.parse(fh.read())
    except SyntaxError as exc:
        return ['SO-07 读不了锚点文件 %s：%s' % (key.split('::')[0], exc)]
    if not any(isinstance(n, ast.FunctionDef) and n.name == 'main' for n in tree.body):
        return ['SO-07 锚点写着 %s，但那份文件里没有顶层 def main —— 锚点指错了地方'
                % key]
    return []


def _switch_names(src):
    """从源码里读 `_SWITCH_ALIASES` 的键（不导入模块也能知道名字）。"""
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == '_SWITCH_ALIASES':
                    if isinstance(node.value, ast.Dict):
                        return {k.value for k in node.value.keys
                                if isinstance(k, ast.Constant)}
    return set()


def check_no_global_forwarded(src, names):
    """SO-09：转发名（住在本模块之外的名字）不许被本模块的函数用 `global` 写。

    为什么这条必须单独存在：`global X` + `X = v` **直接写模块 `__dict__`**，模块类的
    `__setattr__` 根本不会被调用。P3 把 `WARM_TRANSLATE` 的唯一存储搬到 `warmup.py`
    时正踩在这上面 —— `main()` 里那句 `global WARM_TRANSLATE` 不改的话，
    `--warm-translate off` 会写进 web_api 的副本，而 `warmup.start_warmup()` 读的是
    自己那份 'on'。后果不是报错，是**开关静默失效**；冒烟也测不出来，因为默认值就是 on。
    所以这条按源码文本判，不靠运行期读数。
    """
    bad = []
    for node in ast.parse(src).body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for sub in ast.walk(node):
            if not isinstance(sub, ast.Global):
                continue
            for n in sub.names:
                if n in names:
                    bad.append('SO-09 第 %d 行 `global %s` —— 函数内 global 赋值绕过 '
                               '__setattr__，会写进本模块副本而不是属主模块' % (sub.lineno, n))
    return bad


def check_forward_roundtrip(read, write, mapping, exports, modules):
    """SO-10：转发名的读/写都要落在属主模块上，且本模块不许留副本。"""
    problems = []
    for name, target in mapping.items():
        mod_name, attr = target
        mod = modules.get(mod_name)
        if mod is None:
            problems.append('SO-10 转发目标模块 %s 不存在' % mod_name)
            continue
        if not hasattr(mod, attr):
            problems.append('SO-10 %s.%s 不存在（映射写错或那边改名了）' % (mod_name, attr))
            continue
        if name in exports:
            problems.append('SO-10 `%s` 在 web_api 命名空间里有本地副本 —— 两个真相' % name)
        old = getattr(mod, attr)
        sentinel = '__probe_%s__' % name
        try:
            write(name, sentinel)
            if getattr(mod, attr) != sentinel:
                problems.append('SO-10 写 `web_api.%s` 没落到 %s.%s（旧写法成了死赋值）'
                                % (name, mod_name, attr))
            elif read(name) != sentinel:
                problems.append('SO-10 写 `web_api.%s` 后读回来不是刚写的值' % name)
        finally:
            setattr(mod, attr, old)
    return problems


# ── 真实输入下的运行 ─────────────────────────────────────────────────────

def static_checks():
    problems = []
    problems += check_no_direct_store(_read(WEB_API))
    problems += check_no_bare_names(_read(WEB_API))
    problems += check_no_project_imports(_read(APP_STATE))
    with open(BASELINE, encoding='utf-8') as fh:
        problems += check_baseline_covers_main(json.load(fh))
    # app_state 只依赖标准库，静态阶段可以直接导入它来核对 setter 名字
    import app_state as _as
    problems += check_setters_exist(_read(WEB_API), _as)
    problems += check_no_global_forwarded(_read(WEB_API), _switch_names(_read(WEB_API)))
    return problems


def runtime_checks():
    """导入真模块，验 SO-01~SO-03。缺 flask 抛 ImportError 给调用方。"""
    import app_state
    import web_api

    mapping = getattr(web_api, '_STATE_ALIASES', None)
    if not isinstance(mapping, dict):
        return ['SO-03 web_api 里找不到兼容映射表 _STATE_ALIASES']
    problems = check_names_absent(vars(web_api))
    problems += probe_roundtrip(lambda n: getattr(web_api, n),
                                lambda n, v: setattr(web_api, n, v),
                                mapping, app_state.state)
    problems += check_forward_roundtrip(lambda n: getattr(web_api, n),
                                        lambda n, v: setattr(web_api, n, v),
                                        getattr(web_api, '_SWITCH_ALIASES', {}) or {},
                                        vars(web_api), dict(sys.modules))
    return problems


# ── 自证 ────────────────────────────────────────────────────────────────

def selftest():
    """给每条判据喂人造违规，看它是否判红。返回 (失败清单, 实际跑的条数)。"""
    fails = []
    ran = 0

    def expect(label, problems, want_red=True, tag=''):
        nonlocal ran
        ran += 1
        red = bool(problems)
        if red != want_red:
            fails.append('自证失败：%s 应判%s，实际%s' % (label, '红' if want_red else '绿',
                                                     '红' if red else '绿'))
        elif want_red and tag and not any(tag in p for p in problems):
            fails.append('自证失败：%s 红了，但不是这个原因（%s）' % (label, problems[0]))

    # SO-01
    expect('名字回到模块命名空间', check_names_absent({'DB_PATH': None}), tag='SO-01')
    expect('干净的命名空间', check_names_absent({'app': 1}), want_red=False)

    # SO-03：造一个只做读代理、不拦写的假模块
    st = types.SimpleNamespace(**{v: None for v in EXPECTED.values()})
    mapping = dict(EXPECTED)

    def make_mod(mp):
        mod = types.ModuleType('probe')
        mod.__dict__['_MAP'] = mp

        def _getattr(name, _mp=mp):
            if name in _mp:
                return getattr(st, _mp[name])
            raise AttributeError(name)

        class _M(types.ModuleType):
            def __setattr__(self, name, value, _mp=mp):
                if name in _mp:
                    setattr(st, _mp[name], value)
                    return
                super().__setattr__(name, value)

        mod.__getattr__ = _getattr
        mod.__class__ = _M
        return mod

    good = make_mod(mapping)
    expect('正常的兼容层',
           probe_roundtrip(lambda n: getattr(good, n), lambda n, v: setattr(good, n, v),
                           mapping, st), want_red=False)

    half = make_mod(mapping)
    half.__class__ = types.ModuleType        # 去掉 __setattr__ 拦截 = 只做读代理
    expect('只做读代理不拦写',
           probe_roundtrip(lambda n: getattr(half, n), lambda n, v: setattr(half, n, v),
                           mapping, st), tag='SO-03')

    nop = make_mod(mapping)
    del nop.__getattr__                      # 去掉读代理
    expect('只拦写不做读代理',
           probe_roundtrip(lambda n: getattr(nop, n), lambda n, v: setattr(nop, n, v),
                           mapping, st), tag='SO-02')

    short = dict(mapping)
    short.pop('AI_HELPER')
    short_mod = make_mod(short)
    expect('映射表漏一个名字',
           probe_roundtrip(lambda n: getattr(short_mod, n),
                           lambda n, v: setattr(short_mod, n, v), short, st), tag='SO-03')

    # SO-04
    expect('直接给 state 赋值',
           check_no_direct_store('import app_state\nstate = app_state.state\n'
                                 'def f():\n    state.db_path = 1\n'), tag='SO-04')
    expect('走 setter',
           check_no_direct_store('import app_state\ndef f():\n'
                                 '    app_state.set_main_db(1)\n'), want_red=False)

    # SO-05
    expect('裸名残留', check_no_bare_names('def f():\n    return DB_PATH\n'), tag='SO-05')
    expect('global 残留', check_no_bare_names('def f():\n    global AI_HELPER\n'), tag='SO-05')

    # SO-06
    expect('import 项目模块', check_no_project_imports('import db_guard\n'), tag='SO-06')
    expect('相对导入', check_no_project_imports('from . import x\n'), tag='SO-06')
    expect('只 import 标准库', check_no_project_imports('import os\nimport sys\n'),
           want_red=False)

    # SO-08
    import app_state as _as
    expect('setter 名字打错',
           check_setters_exist('def f():\n    state.set_bogus(1)\n', _as), tag='SO-08')
    expect('setter 落在模块而不是实例上（真踩过的 bug）',
           check_setters_exist('def f():\n    app_state.set_main_db(1)\n', _as), tag='SO-08')
    expect('setter 正确',
           check_setters_exist('def f():\n    state.set_main_db(1)\n', _as), want_red=False)

    # SO-09
    expect('用 global 写转发名',
           check_no_global_forwarded('def f():\n    global WARM_TRANSLATE\n'
                                     '    WARM_TRANSLATE = "off"\n', {'WARM_TRANSLATE'}),
           tag='SO-09')
    expect('只读不写转发名（合法）',
           check_no_global_forwarded('def f():\n    return WARM_TRANSLATE\n',
                                     {'WARM_TRANSLATE'}), want_red=False)

    # SO-10
    owner = types.ModuleType('probe_owner')
    owner.SW = 'on'
    mods = dict(sys.modules)
    mods['probe_owner'] = owner
    fwd = {'SW': ('probe_owner', 'SW')}

    def _w_ok(name, value):
        setattr(owner, name, value)

    local = {}

    def _w_local(name, value):          # 只写本地副本，属主模块没动
        local[name] = value

    expect('转发正确',
           check_forward_roundtrip(lambda n: getattr(owner, n), _w_ok, fwd, {}, mods),
           want_red=False)
    expect('只写本地副本',
           check_forward_roundtrip(lambda n: local[n], _w_local, fwd, {}, mods), tag='SO-10')
    expect('命名空间里留了副本',
           check_forward_roundtrip(lambda n: getattr(owner, n), _w_ok, fwd, {'SW': 'on'}, mods),
           tag='SO-10')
    expect('转发目标不存在',
           check_forward_roundtrip(lambda n: None, _w_ok, {'SW': ('nope', 'SW')}, {}, mods),
           tag='SO-10')

    # SO-07
    # P4：锚点键跟着 main 搬去 server_main.py；正例必须指向**真的定义着 main** 的文件。
    expect('基线缺 main', check_baseline_covers_main(
        {'functions': [{'name': '_ai_model'}]}), tag='SO-07')
    expect('基线有 main（当前位置）', check_baseline_covers_main(
        {'functions': [{'name': 'web_service/server_main.py::main'}]}),
        want_red=False, tag='SO-07')
    expect('main 只写了裸名（不限定文件）', check_baseline_covers_main(
        {'functions': [{'name': 'main'}]}), tag='SO-07')
    expect('锚点指向的文件里没有 main（指错地方）', check_baseline_covers_main(
        {'functions': [{'name': 'web_service/flask_app.py::main'}]}), tag='SO-07')
    expect('同一件事两个锚点', check_baseline_covers_main(
        {'functions': [{'name': 'web_service/server_main.py::main'},
                       {'name': 'web_service/web_api.py::main'}]}), tag='SO-07')

    return fails, ran


def boot_check(data_dir):
    """真跑 `main()` 的启动装配（不发请求、不监听端口）。跑两遍。

    为什么必须跑真的：8 处写点全在 `main()` 里，而夹具冒烟只打接口、从不走启动。
    P1 改的正是这些写点 —— 只靠静态检查，把 `set_ai_config` 写成模块级函数
    也查不出来（真实踩过）。

    第二遍专为 P3 加：`--warm-translate off`，**且不 patch `start_warmup`**。
    原因是 P3 把 `WARM_TRANSLATE` 的唯一存储搬到 `warmup.py`，而 `main()` 里原来是
    `global WARM_TRANSLATE`（绕过 `__setattr__`）。这一遍要是开关没真传过去，
    `warmup` 会看到 'on'，日志打「已启用」而不是「已关闭」—— 静态检查看不出来，
    第一遍也不看（第一遍 patch 掉了 start_warmup）。
    """
    import tempfile

    db = os.path.join(data_dir, 'unified_db', 'vocabulary.db')
    if not os.path.isfile(db):
        return ['BOOT 找不到夹具主库 %s（先跑 tests/make_fixture_db.py）' % db]

    problems = []
    for extra, patch_warmup in ((['--ai', 'off'], True),
                                (['--ai', 'off', '--warm-translate', 'off'], False)):
        ok, detail = _run_main_once(db, data_dir, extra, patch_warmup, tempfile)
        if not ok:
            problems.append(detail)
            continue
        snap, warm = detail
        for field in ('db_path', 'user_db_path', 'family_db_path',
                      'ai_config', 'ai_config_path'):
            if not snap[field]:
                problems.append('BOOT%s 启动后 %s 仍是空 —— 那个 set_*() 没接上'
                                % ('' if patch_warmup else '[off]', field))
        if not snap['ai_helper']:
            problems.append('BOOT%s 启动后 ai_helper 仍是空'
                            '（--ai off 只是模式，实例要建）' % ('' if patch_warmup else '[off]'))
        # 第二遍的核心判据：开关真的进了 warmup.py
        if not patch_warmup:
            import warmup
            if warmup.WARM_TRANSLATE != 'off':
                problems.append('BOOT[off] `--warm-translate off` 没到 warmup.py'
                                '（warmup.WARM_TRANSLATE=%r）—— 开关写进了副本'
                                % warmup.WARM_TRANSLATE)
            if warm['switch'] != 'off' or warm['state'] != 'off':
                problems.append('BOOT[off] 预热状态机没按 off 落定（switch=%r / state=%r）'
                                % (warm['switch'], warm['state']))
        else:
            # 第一遍是**桩**（start_warmup = lambda）。桩没生效的话，预热状态机要么被
            # 真跑一次、要么整段没走到 —— 两种都会让第二遍的判据失真，所以这里先钉住：
            # 「打过桩的那一遍，状态机必须**一点没动**（仍是 reset 的 switch=on / state=off）」。
            # 没有这条，patch 打到别的模块上时（P4 就这么发生过一次）第一遍会静默变成
            # 「真的起了预热」，而第二遍又会因为快照被污染而恒真/恒假 —— 全是假信号。
            if warm['switch'] != 'on' or warm['state'] != 'off':
                problems.append('BOOT 第一遍的打桩没生效（switch=%r / state=%r）'
                                '—— start_warmup 的 patch 打到别的模块上了'
                                % (warm['switch'], warm['state']))
    return problems


def _run_main_once(db, data_dir, extra, patch_warmup, tempfile):
    """跑一次 main()。→ (成功?, snapshot+warmup 快照 | 错误说明)。"""
    old_argv = sys.argv
    old_env = {k: os.environ.get(k) for k in ('ETYMOLOGY_DATA_DIR', 'ETYMOLOGY_USER_DIR')}
    os.environ['ETYMOLOGY_DATA_DIR'] = os.path.abspath(data_dir)
    os.environ['ETYMOLOGY_USER_DIR'] = tempfile.mkdtemp(prefix='state_boot_')
    sys.argv = ['web_api.py', '--db', db, '--port', '5199'] + list(extra)
    try:
        import app_state
        import warmup
        import web_api
        # P4：main() 搬进了 server_main.py，它用 `from web_api import ...` 取装配结果 ——
        # 那是一次**快照**。所以桩必须打在 server_main 上：
        #   · 打 web_api.start_warmup 只在「server_main 还没被导入」时碰巧生效
        #     （第一次 `web_api.main` 会触发 __getattr__ 里的惰性 import，那时才取快照）；
        #   · 一旦 server_main 已导入，第二遍那个「恢复真身」的赋值就**静默失效**，
        #     桩永远是那个 lambda —— 于是「预热状态机按 off 落定」这条判据变成恒真。
        # 显式 import 再打桩，去掉这层偶然性。
        import server_main

        app_state.state.reset()
        warmup.reset_warmup()
        warmup.WARM_TRANSLATE = 'on'                   # 每遍都从默认值起
        web_api.app.run = lambda *a, **kw: None        # 不真监听（app 是同一个对象）
        if patch_warmup:
            server_main.start_warmup = lambda: None    # 第一遍不启后台线程
        else:
            server_main.start_warmup = warmup.start_warmup  # 第二遍要它真读开关
        web_api.main()
        return True, (app_state.state.snapshot(), warmup.warmup_snapshot())
    except SystemExit as exc:                          # argparse 出错会 sys.exit
        return False, 'BOOT 启动装配中途退出（exit %s）—— 看上面的报错' % exc.code
    finally:
        sys.argv = old_argv
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def main():
    ap = argparse.ArgumentParser(description='状态收口守卫（P1）')
    ap.add_argument('--selftest', action='store_true', help='只验判定逻辑本身')
    ap.add_argument('--boot', action='store_true',
                    help='额外真跑一遍 main() 的启动装配（需要夹具库 + flask）')
    ap.add_argument('--data', default=os.path.join(ROOT, '.tmp_fixture', 'data'),
                    help='夹具库目录（--boot 用）')
    args = ap.parse_args()

    if args.selftest:
        fails, ran = selftest()
        if fails:
            print('FAIL 自证 %d 条：' % len(fails))
            for line in fails:
                print('  ' + line)
            return 3
        print('OK 自证 %d/%d：每条判据都喂过人造违规并判红' % (ran, ran))
        return 0

    problems = static_checks()
    try:
        problems += runtime_checks()
    except ImportError as exc:
        print('SKIP 运行时判据（SO-01~SO-03）跑不了：%s' % exc)
        print('     需要 flask；用 .tmp_refactor/venv/Scripts/python.exe 跑。'
              '静态判据（SO-04~SO-08）结果如下：')
        if problems:
            for line in problems:
                print('  FAIL  ' + line)
            return 1
        print('OK 静态判据 SO-04~SO-08 全通过')
        return 2

    if args.boot:
        problems += boot_check(args.data)

    if problems:
        print('FAIL 违规 %d 条：' % len(problems))
        for line in problems:
            print('  ' + line)
        return 1
    print('OK 状态只有一份：web_api 命名空间干净 / 旧写法读写都穿透 / 无裸名 / '
          'app_state 零项目依赖 / 指纹覆盖 main%s'
          % (' / 启动装配跑通' if args.boot else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
