#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""run_all_guards.py —— 一次跑完所有守卫，并把「跑不了」和「跑了但红」分开

## 为什么需要它

`tests/` 下有 67 个 `check_*.py` + 13 个 `check_*.js`。以前没有统一入口，后果是：

  · 本机缺 `data/` 的守卫**崩在 traceback** 上，和「断言红了」在终端里长得差不多；
  · 有人只跑自己记得的那几个，剩下的**没人知道还是不是绿的**；
  · 「0 PASS」看着像「断言少」，其实可能是**一条都没执行**。

## 六种结论，各有各的处置

| 结论 | 退出码 | 含义 | 该做什么 |
|---|---|---|---|
| PASS    | 0    | 跑了，全绿 | — |
| NODATA  | ≠0   | **本机缺数据/缺依赖**（输出里有 sqlite "打不开库"、`主库不存在`、缺 `sqlcipher3`） | 换有 `data/` 的机器 |
| SKIP    | 2    | 守卫**自己声明**跑不了（缺库 / 缺依赖 / 缺 node） | 同上 |
| FAIL    | 1    | 跑了，有断言红了（**没有** traceback 收尾） | 修 |
| CRASH   | ≠0   | 跑崩了（import 错 / 语法错 / 未捕获异常） | 修 —— 这类最容易被当成"红了"混过去 |
| **LIE** | **0**| **退出码 0 却打了失败项（`✗` 或 `x`）或 Traceback** | 守卫自己的 return 漏了，这是**假绿** |
| TIMEOUT | —    | 超时 | 查死循环 / 等输入 |

三个判断是这个脚本存在的主要理由：

1. **`LIE`**：退出码是唯一的机器判据，而它**可以是假的**。失败项认两种行首写法
   （`✗` 和 6 个守卫在用的 `x`）—— 只认一种，另一半的假绿就永远抓不到。
2. **`CRASH` vs `FAIL`**：Python 的未捕获异常也是退出码 **1**，和"断言红了"同一个数。
   判据是 **traceback 在不在输出末尾**，不是"输出里有没有 traceback"：
   `check_translate_ledger` §5 故意注入 `RuntimeError('guard-boom')` 测降级路径，
   Flask 会把整条 traceback 打出来，而它**继续跑完了**后面三节、打出 46 项结论。
   V11.130 第一次全量扫描就是被这条误判成 CRASH 的（"跑得好好的"记成"崩了"）。
3. **`rc=2` 不许掩护真红**：守卫声明"本机跑不了"，但它要是已经打出了失败项，
   那条失败比"跑不了"更该被看见 —— 所以 rc=2 也要先查失败项。

`NODATA` 也不是通过：这二十来条守卫在缺 `data/` 的机器上会崩在
`sqlite3.OperationalError: unable to open database file`。把它们单独标出来，
是为了让剩下的 FAIL **真的是**待查项，而不是混在一堆"本机没数据"里。
判据是**输出里的原文**（sqlite 自己的错误串 / 守卫自己写的 `主库不存在`），
不猜、也不改守卫本身 —— 想彻底分开得让那些守卫自己 `return 2`
（`check_ecdict` / `check_warmup` / 本版新改的 `check_translate_ledger` 已改）。

## 它不是什么

它**不是守卫**（没有断言，不参与 `check_*` 计数），只是把现有守卫跑一遍并如实归类。
它自己会不会假绿，由 `tests/_falsify_guard_runner.py` 负责（改坏分类器必须变红）。

用法：
  python tests/run_all_guards.py                    # 全跑
  python tests/run_all_guards.py --only check_ecdict check_version_sync
  python tests/run_all_guards.py --self-test        # 只验分类器，不跑任何守卫
  python tests/run_all_guards.py --timeout 600      # 单个守卫超时秒数
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
# 「本机有没有库」的事实：主库这一个文件在不在。
# 不用「data/ 目录在不在」当判据 —— 本机 `data/` 目录**是存在的**（里面只有 sources/），
# 而 4.53 GB 的 `data/unified_db/vocabulary.db` 早就没了，二十几条守卫卡的正是它。
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

# 失败项的标记，**行首**两种写法都要认：
#   `✗ …`  多数守卫
#   `x …`  check_translate_ledger / check_warmup / check_morph_rules /
#          check_rebuild_contract / check_tm_runaway / check_translation_memory
# 只认 `✗` 的话，这 6 个「打了 x 却 return 0」永远判不成 LIE —— 而 LIE 正是
# 这个脚本要抓的东西。`x` 后面紧跟 `=` 的不算（那是代码，不是标记）。
FAIL_MARK = re.compile(r'^\s*(?:✗|x\s[^\s=])', re.M)
TRACEBACK = 'Traceback (most recent call last)'

# 异常行的形状：`NameError: …` / `sqlite3.OperationalError: …` / 裸 `StopIteration`
EXC_LINE = re.compile(r'^[A-Za-z_][\w.]*(?:Error|Exception|Interrupt|Iteration)\b')


def traceback_at_tail(out):
    """traceback 是不是**输出末尾那一块** —— 也就是守卫到底有没有跑完。

    「输出里有没有 Traceback」这个判据会误判，而且误得很难看：
    `check_translate_ledger` §5 故意让视图抛 `RuntimeError('guard-boom')`（就是要测
    「渲染炸了接口怎么降级」），Flask 的 logger 把整条 traceback 打到 stderr，
    而守卫**继续跑完了** §6/§7/§8 并打出 46 项结论 —— V11.130 的第一次全量扫描
    就把它判成了 CRASH，等于把「跑得好好的」记成「崩了」。

    真崩溃的区别只有一条：**它后面再没有输出了**，异常行就是最后一句话。
    """
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines:
        return False
    last_tb = max((i for i, l in enumerate(lines) if TRACEBACK in l), default=-1)
    if last_tb < 0:
        return False
    return len(lines) - 1 > last_tb and bool(EXC_LINE.match(lines[-1].strip()))

# 「本机缺数据/缺依赖」的输出原文。全部来自 sqlite3 / 守卫自己的降级消息，
# **不猜**：宁可漏标（当 CRASH）也不误标（把真回归洗成"没数据"）。
NODATA_MARKS = (
    'unable to open database file',
    '主库不存在',
    '主库不可用',
    '找不到主库',
    "No module named 'sqlcipher3'",
)

# 第二条路：**主库不在**（`MAIN_DB`），而输出里提到了 `data/` 下的文件。
# 为什么需要它：缺库的报错措辞不止一种 —— `check_data_pack` 说「缺少 ['cmudict.db', …]」、
# `check_collocations` 直接 `FileNotFoundError: …\data\…\collocations.db`、
# `check_def_template` 说「找不到 <路径>」。靠穷举措辞迟早漏（措辞是守卫自己写的，
# 随时会改），而「主库在不在」是个**客观事实**，问一次就知道。
# ⚠️ 有主库但缺其中几个小库时**不算** NODATA —— 那正是守卫该报的红。
# ⚠️ 一个例外，宁可留在 FAIL 也不猜：`check_db_switch` 只打一句
#    「默认状态下共现网络应可用」，**输出里一个路径都没有**，靠字面判不出来。
DATA_PATH_RE = re.compile(r'[\\/ "]data[\\/]', re.I)


def make_console_safe() -> None:
    try:
        sys.path.insert(0, ROOT)
        from web_service.console_io import make_console_safe as _impl
        _impl()
    except Exception:
        try:
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass


# ── 分类器（唯一判据，自测和真跑共用这一份） ────────────────────────────────

def nodata_mark(out):
    """输出里有没有「本机缺数据」的原文；有就返回那一条（报告里要写出来）。"""
    for m in NODATA_MARKS:
        if m in out:
            return m
    return None


def classify(rc, out, db_ok=None):
    """把 (退出码, 输出) 判成一个结论。rc=None 表示超时。

    `db_ok` 是「本机主库在不在」，默认现问一次文件系统
    （自测里显式传，才能证明这条判据依赖的是**事实**而不是输出里的字）。

    次序是有讲究的，七条都不能挪：

    1. **rc=0 也要查输出** —— 「退出码 0 却打了 ✗ / Traceback」是假绿，最该抓；
    2. **rc=2 也要查输出** —— 守卫声明「本机跑不了」，但要是它已经打出了失败项，
       那条失败比「跑不了」更该被看见。以前顺序反着，`rc=2` 能一把掩护真红；
    3. **SKIP(2) 先于推断** —— 那是守卫**自己声明**的"跑不了"，比我下面推断出来的
       NODATA 更权威。排在推断之后，「已经写对 rc=2 的那几个」会被重新归类成
       NODATA，"谁声明过" 这件事就白做了；
    4. **NODATA 先于 CRASH** —— 缺数据崩掉的二十几条要先从"待查"里摘出去，
       否则真正的回归永远埋在一堆"打不开库"里；
    5. **主库不在 + 输出提到 data/ 下的文件 = NODATA** —— 见 DATA_PATH_RE 的注释；
    6. **CRASH 先于 FAIL** —— Python 未捕获异常也退 **1**，只看退出码分不开
       「崩了」和「断言红了」。但判据不能是"输出里有 Traceback"，
       得是"traceback 在末尾"（见 `traceback_at_tail`）；
    7. 剩下 rc=1 才是真正的 FAIL。
    """
    if rc is None:
        return 'TIMEOUT', '超过时限被终止（可能死循环或在等输入）'
    if rc == 0:
        if FAIL_MARK.search(out):
            first = next((l.strip() for l in out.splitlines()
                          if FAIL_MARK.match(l)), '')
            return 'LIE', '退出码 0，但打了失败项：%s' % first[:70]
        if traceback_at_tail(out):
            return 'LIE', '退出码 0，但打了 Traceback（异常被吞了）'
        return 'PASS', ''
    if rc == 2:
        if FAIL_MARK.search(out):
            first = next((l.strip() for l in out.splitlines()
                          if FAIL_MARK.match(l)), '')
            return 'FAIL', ('rc=2 说自己跑不了，可已经打出了失败项：%s'
                            % first[:70])
        return 'SKIP', 'rc=2：守卫自己声明本机跑不了'
    mark = nodata_mark(out)
    if mark:
        return 'NODATA', '缺数据/缺依赖（输出里有 %r）：这条**没验证**' % mark
    if db_ok is None:
        db_ok = os.path.isfile(MAIN_DB)
    if not db_ok and DATA_PATH_RE.search(out):
        return 'NODATA', ('主库不在（%s），而输出里提到了 data/ 下的文件：这条**没验证**'
                          % os.path.relpath(MAIN_DB, ROOT))
    if traceback_at_tail(out):
        return 'CRASH', ('rc=%d 且 traceback 在末尾：守卫没跑完，崩了'
                         '（不是断言失败）' % rc)
    if rc == 1:
        return 'FAIL', 'rc=1：有断言红了'
    return 'CRASH', 'rc=%d：崩了（不是断言失败）' % rc


BAD_VERDICTS = ('FAIL', 'CRASH', 'LIE', 'TIMEOUT', 'NODATA')

# 自测反向往返用的**独立**副本。不能从 BAD_VERDICTS 取（见 self_test 里的注释）。
MUST_BE_BAD = ('FAIL', 'CRASH', 'LIE', 'TIMEOUT', 'NODATA')


def summary_ok(rows):
    """全绿的定义：没有任何 BAD_VERDICTS。SKIP 允许（那是环境，不是代码）。"""
    return not any(v in BAD_VERDICTS for _n, v, _d in rows)


# ── 自测：喂合成输入给**真的那个** classify ────────────────────────────────
# (退出码, 输出, 期望结论)
# (退出码, 输出, 期望结论, 主库在不在 —— None = 现问文件系统)
SELF_CASES = [
    (0, '✓ 全部通过（132 条断言）', 'PASS', None),
    (0, '  PASS §1.1 形状对', 'PASS', None),
    (0, '  ✗ §1.1 形状不对', 'LIE', None),    # rc 撒谎
    # 6 个守卫用 `x ` 打失败项，只认 `✗` 会漏掉它们
    (0, '   x §1.1 形状不对', 'LIE', None),
    (0, '   x = 1\n全部通过', 'PASS', None),  # 代码里的 x= 不是标记
    (0, 'Traceback (most recent call last):\n  File "x.py", line 1\n'
        'ValueError: boom', 'LIE', None),
    (1, '  ✗ §1.1 形状不对', 'FAIL', None),
    (1, '', 'FAIL', None),                    # 红了但一个字不说，仍是 FAIL
    # Python 未捕获异常也退 1：只看退出码分不开「崩了」和「红了」
    (1, 'Traceback (most recent call last):\nZeroDivisionError: x', 'CRASH', None),
    # 反过来：traceback 在中间、后面还有结论 = 守卫跑完了，那 traceback 是它
    # **故意**打出来的（`check_translate_ledger` §5 注入 guard-boom 就是这种）
    (1, 'Traceback (most recent call last):\n  File "x.py", line 1\n'
        'RuntimeError: guard-boom\n\n§7 静态\n   x §7.1 找不到 translate()\n\n'
        'FAIL：1 项不通过 / 共 46 项', 'FAIL', None),
    (1, 'sqlite3.OperationalError: unable to open database file', 'NODATA', None),
    (1, 'Traceback (most recent call last):\nRuntimeError: 主库不存在：data/x.db',
     'NODATA', None),
    (1, "ModuleNotFoundError: No module named 'sqlcipher3'", 'NODATA', None),
    # 同一段输出，两种环境两种结论 —— 证明这条判据依赖的是主库在不在，
    # 不是输出里有没有"data"这个字
    (1, '  ✗ §1.8 缺少 data/unified_db/vocabulary.db', 'NODATA', False),
    (1, '  ✗ §1.8 缺少 data/unified_db/vocabulary.db', 'FAIL', True),
    (2, '[SKIP] 库不存在：data/ecdict.db', 'SKIP', None),
    # rc=2 不能掩护真红：声明跑不了、却已经打了失败项 → 那条失败更该被看见
    (2, '[SKIP] 库不存在：data/ecdict.db\n   x §2.2 没走词条直查', 'FAIL', None),
    (3, '', 'CRASH', None),
    (127, 'command not found', 'CRASH', None),
    (None, '', 'TIMEOUT', None),
]


def self_test():
    print('分类器自测（喂合成输入给真的 classify）')
    bad = 0
    for rc, out, expect, db_ok in SELF_CASES:
        got, why = classify(rc, out, db_ok)
        flag = 'ok ' if got == expect else 'BAD'
        if got != expect:
            bad += 1
        print('  %s rc=%-4s db=%-5s → %-7s（期望 %-7s）%s'
              % (flag, 'None' if rc is None else rc, 'None' if db_ok is None
                 else str(db_ok), got, expect,
                 ('  ← ' + why) if why else ''))

    # 反向：任何一种 BAD 结论都不许被 summary_ok 当成绿。
    # ⚠️ 这里遍历的是**写死的字面量**，不是 `BAD_VERDICTS` —— 从被测常量里取用例，
    # 等于「把 LIE 从 BAD_VERDICTS 里删掉」时连用例一起删掉，自测照样全绿。
    # （V11.130 实测：第一版就是 `for verdict in BAD_VERDICTS`，变异 C 判 MISS。）
    for verdict in MUST_BE_BAD:
        if summary_ok([('probe', verdict, '')]):
            bad += 1
            print('  BAD summary_ok 把 %s 判成了绿（必须红）' % verdict)
        else:
            print('  ok  summary_ok 对 %s 判红' % verdict)

    # 两个常量必须同集合：一边加/减、另一边忘了改，都算自测本身失联
    if set(BAD_VERDICTS) != set(MUST_BE_BAD):
        bad += 1
        print('  BAD BAD_VERDICTS %r ≠ 必须判红的集合 %r'
              % (BAD_VERDICTS, MUST_BE_BAD))
    else:
        print('  ok  BAD_VERDICTS 与「必须判红」的集合一致')

    # 正向：全 PASS + 若干 SKIP 必须判绿（否则「本机缺库」会让整天都红）
    if not summary_ok([('a', 'PASS', ''), ('b', 'SKIP', ''), ('c', 'PASS', '')]):
        bad += 1
        print('  BAD 全 PASS + SKIP 被判成了红（SKIP 不该阻塞）')
    else:
        print('  ok  全 PASS + SKIP 判绿')

    print('\n%s（%d 例）' % ('PASS 分类器自测' if bad == 0 else 'FAIL %d 例不符' % bad,
                            len(SELF_CASES) + len(MUST_BE_BAD) + 2))
    return 0 if bad == 0 else 1


# ── 收集 + 执行 ─────────────────────────────────────────────────────────────

def discover():
    """所有守卫：tests/check_*.py 与 tests/check_*.js（不含本脚本）。"""
    py = sorted(glob.glob(os.path.join(TESTS, 'check_*.py')))
    js = sorted(glob.glob(os.path.join(TESTS, 'check_*.js')))
    return py + js


def runner_for(path):
    if path.endswith('.js'):
        node = shutil.which('node')
        if not node:
            return None, 'node 不在 PATH 里'
        return [node, path], ''
    return [sys.executable, path], ''


def run_one(path, timeout):
    cmd, why = runner_for(path)
    if cmd is None:
        return 'SKIP', why
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace',
                           timeout=timeout, env=env,
                           stdin=subprocess.DEVNULL)   # 别让守卫等 stdin
    except subprocess.TimeoutExpired:
        return classify(None, '')
    return classify(p.returncode, (p.stdout or '') + (p.stderr or ''))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', nargs='*', default=None,
                    help='只跑这些（名字或路径，可省略 tests/ 前缀）')
    ap.add_argument('--timeout', type=int, default=300)
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    paths = discover()
    if args.only:
        want = set()
        for a in args.only:
            b = os.path.basename(a)
            if b.endswith('.py') or b.endswith('.js'):
                want.add(b)
            else:
                want.add(b + '.py')
                want.add(b + '.js')
        paths = [p for p in paths if os.path.basename(p) in want]
        if not paths:
            print('没有匹配的守卫：%s' % args.only)
            return 1

    print('守卫总览：%d 个（py %d / js %d），单个超时 %ds\n'
          % (len(paths),
             sum(1 for p in paths if p.endswith('.py')),
             sum(1 for p in paths if p.endswith('.js')),
             args.timeout))

    rows = []
    for p in paths:
        name = os.path.basename(p)[:-3]
        verdict, why = run_one(p, args.timeout)
        rows.append((name, verdict, why))
        print('  %-34s %-8s %s' % (name, verdict, why))

    print('\n' + '-' * 78)
    for name, verdict, _why in rows:
        if verdict in BAD_VERDICTS:
            print('  %-8s %s' % (verdict, name))
    skips = [n for n, v, _ in rows if v == 'SKIP']
    nodata = [n for n, v, _ in rows if v == 'NODATA']
    if skips:
        print('  %-8s %d 个：%s' % ('SKIP', len(skips), ', '.join(skips)))
    if nodata:
        print('  %-8s %d 个（本机缺数据，见 ⑥）：%s'
              % ('NODATA', len(nodata), ', '.join(nodata)))
    counts = {}
    for _n, v, _d in rows:
        counts[v] = counts.get(v, 0) + 1
    print('-' * 78)
    print('合计：%s' % ' / '.join('%s %d' % (k, counts[k]) for k in
                                 ('PASS', 'SKIP', 'NODATA', 'FAIL', 'CRASH',
                                  'LIE', 'TIMEOUT') if k in counts))
    # SKIP / NODATA 要显眼：它们不是绿，只是「这里量不了」。别让它们悄悄混进总数。
    if skips or nodata:
        print('\n⚠️ %d 个守卫在本机没跑（SKIP %d / NODATA %d）—— 这些**不能算通过**，'
              '只在有 `data/` 的机器上才有意义。'
              % (len(skips) + len(nodata), len(skips), len(nodata)))
    ok = summary_ok(rows)
    print('\n%s' % ('PASS 没有失败项' if ok else 'FAIL 见上面清单'))
    return 0 if ok else 1


if __name__ == '__main__':
    make_console_safe()
    sys.exit(main())
