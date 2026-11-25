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
| SO-07 | 指纹基线必须覆盖 `web_api.py::main` | 用"跳过重名"把最该盯的函数放走 |
| SO-08 | `set_*()` 必须落在存在的对象上（实例 vs 模块别搞混） | 把实例 setter 写成模块函数（真踩过，冒烟看不见，跑 `main()` 才炸） |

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
    """SO-07：指纹基线必须有 `web_api.py::main`。"""
    keys = {f['name'] for f in data.get('functions') or []}
    want = 'web_service/web_api.py::main'
    if want not in keys:
        return ['SO-07 指纹基线里没有 %s —— 400 行启动装配又进了盲区'
                '（别用"跳过重名"绕过，那正是这一条要防的）' % want]
    return []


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

    # SO-07
    expect('基线缺 main', check_baseline_covers_main(
        {'functions': [{'name': '_ai_model'}]}), tag='SO-07')
    expect('基线有 main', check_baseline_covers_main(
        {'functions': [{'name': 'web_service/web_api.py::main'}]}), want_red=False)

    return fails, ran


def boot_check(data_dir):
    """真跑一遍 `main()` 的启动装配（不发请求、不监听端口）。

    为什么要这一步：8 处写点全在 `main()` 里，而夹具冒烟只打接口、从不走启动。
    P1 改的正是这些写点 —— 只靠静态检查，把 `set_ai_config` 写成模块级函数
    也查不出来（真实踩过）。
    """
    import tempfile

    db = os.path.join(data_dir, 'unified_db', 'vocabulary.db')
    if not os.path.isfile(db):
        return ['BOOT 找不到夹具主库 %s（先跑 tests/make_fixture_db.py）' % db]

    old_argv = sys.argv
    old_env = {k: os.environ.get(k) for k in ('ETYMOLOGY_DATA_DIR', 'ETYMOLOGY_USER_DIR')}
    os.environ['ETYMOLOGY_DATA_DIR'] = os.path.abspath(data_dir)
    os.environ['ETYMOLOGY_USER_DIR'] = tempfile.mkdtemp(prefix='state_boot_')
    sys.argv = ['web_api.py', '--db', db, '--port', '5199', '--ai', 'off']
    try:
        import app_state
        import web_api

        app_state.state.reset()
        web_api.app.run = lambda *a, **kw: None        # 不真监听
        web_api.start_warmup = lambda: None            # 不启后台线程
        web_api.main()
        snap = app_state.state.snapshot()
    finally:
        sys.argv = old_argv
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    problems = []
    for field in ('db_path', 'user_db_path', 'family_db_path',
                  'ai_config', 'ai_config_path'):
        if not snap[field]:
            problems.append('BOOT 启动后 %s 仍是空 —— 那个 set_*() 没接上' % field)
    if not snap['ai_helper']:
        problems.append('BOOT 启动后 ai_helper 仍是空（--ai off 只是模式，实例要建）')
    return problems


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
