#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tests/check_skip_contract.py —— 声明「本机跑不了」的守卫，必须以 rc=2 退出。

为什么需要这条守卫（V11.131）
------------------------------
`rc=2` 这套口径是 V11.130 才统一的（`check_ecdict` / `check_warmup`），V11.131 又给
`check_translate_ledger` / `check_db_switch` 补上。它们的共同点是：**判不了就说判不了**。
但这套口径有个反向风险，而且比它解决的问题更糟：

    守卫一旦既能打印 `[SKIP]` 又能 `return 0`，它就从「没验证」变成「**报告通过**」。

这种假绿比 `LIE`（rc=0 却打了失败项）更难抓 —— `run_all_guards` 的 LIE 判据看的是
「有没有失败项」，而 SKIP 按定义不是失败项。于是汇总表上它是一个干净的 PASS。
V11.128 那 7 个 JS 守卫死了整整一版没人知道，就是同一个模式的 JS 版：
**"没跑"和"跑绿了"在报告里长得一样**。

判据（都能被自证的变异体打红）
------------------------------
  S1 有「SKIP 声明」的守卫必须存在 rc=2 出口。
     「声明」用 AST 认两种结构，**不认文本**（否则本文件的文档字符串会把自己判红）：
       a) `print('... [SKIP] ...')` —— `check_ecdict` 那种写法
       b) `SKIP.append(...)`      —— 列表式，`check_translate_ledger` / `check_db_switch`
     ⚠️ `SKIP += 1` **不算**：那是报告里的计数（`check_dbkey` / `check_prefix_search`
        用它记"这一对跳过了"），不表示整条守卫没跑。
  S2 rc=2 必须伴随一句话：任何 body 里有 `return 2` / `sys.exit(2)` 的 `if`，
     必须在同一个 body 里 `print` 过。反例就是 V11.130 之前的 `check_ecdict`：
     `return 1` 早退、失败清单一句话都没打印 —— 红了但没理由，看日志的人只能猜。
  S3 不许自相矛盾：以 `SKIP` 为条件的 `if` 里不许 `return 0` / 裸 `return`。
  S4 自测：拿四段合成源码喂**真的那个** `judge()`，判错就红。
  S5 入口必须把 `main()` 的返回值交出去（`sys.exit(main())` / `raise SystemExit(main())`）。
     裸 `main()` 时，`return 2` 只是函数返回了一下 —— 进程照样 rc=0。
     V11.132 之前 `check_degree_scale` / `check_etymology_split` / `check_question_type`
     就是这么写的：**S1 检查得再严也白搭**，退出码根本出不去。
     这条是给 S1~S3 兜底的 —— 声明和退出码之间还隔着一个入口。

用法：python tests/check_skip_contract.py     （仓库根目录）
退出码 0 = 合格；1 = 有守卫不合格。
"""
import ast
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')

PASS = []
FAIL = []


def check(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print(('  ok   ' if cond else '  FAIL ') + msg)


def read(p):
    with io.open(p, encoding='utf-8', newline='') as fh:
        return fh.read()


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


# ---------- 纯函数：审一段源码，返回问题列表（自测喂合成源码给同一份判据） ----------

def _is_print_call(node):
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    return isinstance(f, ast.Name) and f.id == 'print'


def _prints_skip(node):
    """`print(...)` 的实参里有含 `[SKIP]` 的字面量 —— 面向人的「本机跑不了」声明。"""
    if not _is_print_call(node):
        return False
    for a in node.args:
        for n in ast.walk(a):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) \
                    and '[SKIP]' in n.value:
                return True
            # f-string / 拼接里也可能出现，按片段判
            if isinstance(n, ast.JoinedStr):
                for v in n.values:
                    if isinstance(v, ast.Constant) and isinstance(v.value, str) \
                            and '[SKIP]' in v.value:
                        return True
    return False


def _appends_skip(node):
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return False
    return (node.func.attr == 'append'
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == 'SKIP')


def _mentions_skip(node):
    return any(isinstance(n, ast.Name) and n.id == 'SKIP' for n in ast.walk(node))


def _exit_codes(stmt):
    """一条语句里出现的退出码：`return N` / `sys.exit(N)`。非字面量记 None。"""
    out = []
    for n in ast.walk(stmt):
        if isinstance(n, ast.Return):
            v = n.value
            out.append(v.value if isinstance(v, ast.Constant)
                       and isinstance(v.value, int) else None)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                and n.func.attr == 'exit':
            a = n.args[0] if n.args else None
            out.append(a.value if isinstance(a, ast.Constant)
                       and isinstance(a.value, int) else None)
    return out


def judge(src):
    """审一段源码，返回 (问题列表, 信息字典)。纯函数 —— 自测和真跑共用这一份。"""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return ['源码读不成 AST：%r' % (e,)], {}
    nodes = list(ast.walk(tree))
    declares = any(_prints_skip(n) or _appends_skip(n) for n in nodes)
    info = {'declares': declares, 'rc2_at': [], 'if_skip_at': []}

    problems = []
    if declares:
        rc2 = []
        for n in nodes:
            if isinstance(n, ast.Return) and isinstance(n.value, ast.Constant) \
                    and n.value.value == 2:
                rc2.append(n.lineno)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                    and n.func.attr == 'exit' and n.args \
                    and isinstance(n.args[0], ast.Constant) and n.args[0].value == 2:
                rc2.append(n.lineno)
        info['rc2_at'] = sorted(rc2)
        if not rc2:
            problems.append('声明了 SKIP，却没有 rc=2 出口 —— '
                            '「没跑」会在汇总表上伪装成 PASS')

    for n in nodes:
        if not isinstance(n, ast.If):
            continue
        codes = [c for s in n.body for c in _exit_codes(s)]
        if 2 in codes and not any(_is_print_call(x) for s in n.body for x in ast.walk(s)):
            problems.append('第 %d 行的 rc=2 分支一句话都没打印 —— 红了/跳了都没理由'
                            % n.lineno)
        if _mentions_skip(n.test):
            info['if_skip_at'].append(n.lineno)
            bad = [c for c in codes if c in (0, None)]
            if bad:
                problems.append('第 %d 行：以 SKIP 为条件却 return %r —— '
                                '「判不了」被写成了「通过」' % (n.lineno, bad[0]))
    return problems, info


def judge_entry(src):
    """入口有没有把 `main()` 的返回值交出去。返回 (结论, 说明)。

    结论三种：
      'NA'   没有 `if __name__ == '__main__':` 块（模块级 `sys.exit(...)` 的写法）——
             不是这套判据的事，跳过；
      'OK'   块里出现了 `sys.exit(...)` / `raise SystemExit(...)`；
      'BARE' 块里调了 `main()` 却没交给退出码 —— `return 2` 出不去。

    为什么单独一条：S1 只保证「有声明就有 rc=2 出口」，可那个 `return 2`
    要是落在裸 `main()` 里，进程的退出码永远是 0。声明、出口、入口少一环都白搭。
    """
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return 'NA', '源码读不成 AST：%r' % (e,)
    blk = None
    for n in tree.body:
        if isinstance(n, ast.If):
            t = n.test
            if (isinstance(t, ast.Compare) and isinstance(t.left, ast.Name)
                    and t.left.id == '__name__'):
                blk = n
    if blk is None:
        return 'NA', '没有 __main__ 块'
    calls_main = False
    hands_over = False
    # `sys.exit(...)` 在 AST 里是 Call(func=Attribute(Name('sys'), 'exit'))，
    # `raise SystemExit(...)` 是 Raise + Call(Name('SystemExit')) —— 两种都要认。
    for x in ast.walk(blk):
        if isinstance(x, ast.Call):
            f = x.func
            if isinstance(f, ast.Name) and f.id == 'main':
                calls_main = True
            elif isinstance(f, ast.Name) and f.id in ('exit', 'SystemExit'):
                hands_over = True
            elif isinstance(f, ast.Attribute) and f.attr == 'exit':
                hands_over = True
        if isinstance(x, ast.Raise):
            for y in ast.walk(x):
                if isinstance(y, ast.Name) and y.id == 'SystemExit':
                    hands_over = True
    if hands_over:
        return 'OK', 'sys.exit 接住了 main()' if calls_main else ''
    return 'BARE', ('第 %d 行的 __main__ 块调了 main() 却没交给 sys.exit() —— '
                    '`return 2` / `return 1` 都出不去，进程永远 rc=0' % blk.lineno)


def main():
    print('守卫 SKIP 契约（V11.131）—— 声明跑不了，就必须 rc=2，且不许 return 0')
    print('=' * 72)

    files = sorted(os.path.join(TESTS, f) for f in os.listdir(TESTS)
                   if f.startswith('check_') and f.endswith('.py'))
    decl = 0
    handed = 0
    bare = 0
    for path in files:
        name = os.path.basename(path)
        if name == os.path.basename(__file__):
            continue          # 不审自己：下面有专门的自测
        src = read(path)
        # S5 入口：`return 2` 只有被 sys.exit 接住才是退出码
        verdict, why = judge_entry(src)
        if verdict == 'OK':
            handed += 1
        elif verdict == 'BARE':
            bare += 1
            check(False, '%s：%s' % (name, why))
        problems, info = judge(src)
        if info.get('declares'):
            decl += 1
            print('\n%s' % name)
            print('   i 声明位置：SKIP 列表 / [SKIP] 打印；rc=2 在行 %s'
                  % (info['rc2_at'] or '无'))
            if info['if_skip_at']:
                print('   i 以 SKIP 为条件的 if：行 %s' % info['if_skip_at'])
        for p in problems:
            check(False, '%s：%s' % (name, p))
        if info.get('declares') and not problems:
            check(True, '%s：%d 处 rc=2，没有 return 0 的矛盾' % (name, len(info['rc2_at'])))

    print('\n' + '=' * 72)
    check(decl >= 26, '只有 %d 个守卫带 SKIP 声明（V11.132 时是 26 个）'
                      '—— 少到这个数以下说明有人把声明删了' % decl)
    # 这条钉防的是「judge_entry 永远返回 NA」：判据坏了要给 0 个 OK，而不是全绿
    check(handed >= 65, '只有 %d 个守卫的入口交出了退出码（V11.132 时是 65 个：'
                        '其余 2 个没有 __main__ 块，走模块级 sys.exit）' % handed)
    check(bare == 0, '有 %d 个守卫的入口是裸 main()（`return N` 出不去）' % bare)

    # ---- 自测：四段合成源码喂真的那个 judge() ----
    print('\n自测（合成源码 → 真 judge）')
    GOOD = (
        'SKIP = []\n'
        'def main():\n'
        '    if SKIP:\n'
        "        print('SKIP  %d 项判不了' % len(SKIP))\n"
        '        return 2\n'
        '    return 0\n')
    ZERO = (
        'SKIP = []\n'
        'def main():\n'
        '    if SKIP:\n'
        "        print('SKIP  %d 项判不了' % len(SKIP))\n"
        '        return 0\n'
        '    return 0\n')
    NOEXIT = (
        'SKIP = []\n'
        'def main():\n'
        "    print('[SKIP] 本机没库')\n"
        '    return 0\n')
    NOWORD = (
        'def main():\n'
        '    if True:\n'
        '        return 2\n')
    # (名字, 源码, 应该被判出几个问题)
    cases = [('合格：rc=2 + 说明', GOOD, 0),
             ('把 rc=2 写成 rc=0', ZERO, 1),
             ('声明了却没有 rc=2', NOEXIT, 1),
             ('rc=2 但一句话不说', NOWORD, 1)]
    for label, src, want in cases:
        problems, _info = judge(src)
        check(len(problems) == want,
              '自测「%s」：判出 %d 个问题（期望 %d）%s'
              % (label, len(problems), want,
                 ('：' + problems[0][:60]) if problems else ''))

    # ---- S5 自测：入口必须交出退出码（裸 main() 会让上面所有判据一起失效）----
    print('\n自测 S5（合成入口 → 真 judge_entry）')
    S5 = [
        ('sys.exit(main())', 'if __name__ == "__main__":\n    sys.exit(main())\n', 'OK'),
        ('raise SystemExit(main())',
         'if __name__ == "__main__":\n    raise SystemExit(main())\n', 'OK'),
        ('三元里也是 sys.exit', 'import sys\n'
                               'if __name__ == "__main__":\n'
                               "    sys.exit(selftest() if '--x' in sys.argv else main())\n",
         'OK'),
        ('裸 main()', 'if __name__ == "__main__":\n    main()\n', 'BARE'),
        ('没有 __main__ 块', 'sys.exit(0 if not FAIL else 1)\n', 'NA'),
    ]
    for label, src, want in S5:
        got, why = judge_entry(src)
        check(got == want, '自测 S5「%s」：判成 %s（期望 %s）%s'
                           % (label, got, want, ('：' + why) if why else ''))

    print('\n' + '=' * 72)
    if FAIL:
        print('PASS %d 项，FAIL %d 项' % (len(PASS), len(FAIL)))
        for m in FAIL:
            print('  ✗ %s' % m)
        return 1
    print('PASS %d 项，0 项失败（扫描守卫 %d 个，其中带 SKIP 声明 %d 个）'
          % (len(PASS), len(files) - 1, decl))
    return 0


if __name__ == '__main__':
    make_console_safe()
    sys.exit(main())
