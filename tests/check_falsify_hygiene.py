#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tests/check_falsify_hygiene.py —— 靶子自身的卫生守则。

为什么需要这个守卫（V11.130）
----------------------------
靶子的工作是「把生产文件改坏 → 跑守卫 → 改回」。它自己出错时**没人看着**：

  · `_falsify_graph_full` 的 `PY` 写死指到一个不存在的 venv_rag，`run()` 抛
    FileNotFoundError；而还原语句排在变异之后、没有 try/finally ——
    `constants.js` 的 `fullNetworkMaxDepth` 被永久留在 `3`（V11.98 特意改成 2 的），
    注释还写着「3 → 2」。**谁跑谁中**，而且看起来只是"靶子没通过"。
  · 6 个靶子 read 走通用换行、write 显式 `newline='\\n'`：即使"还原成功"，
    整个文件的 CRLF 也已经被冲成 LF，`git diff` 像重写了一遍。

这两件事都不报错、不崩、不影响「命中 N/N」的结论 —— 正是最该被守的那类。

判据（每条都能被自证的变异体打红）
----------------------------------
  R1 写文件的靶子必须有**可靠的还原保证**，三选一：
       a) `from _falsify_io import ...`（共享实现：变异前存原始字节，finally 原样写回）
       b) 自己按字节往返：有 `'rb'` 读 且 有 `'wb'` 写
       c) 自己按文本往返但两端都带 `newline=''`（不做换行翻译）
     三条都不占 → 它的"还原"靠"跑到那一句才执行"，而那一句经常跑不到。
  R2 不许出现 `newline='\\n'` 的写回 —— 那等于每跑一次就把文件变 LF 一次。
  R3 不许把 venv_rag 下的 python.exe 写死成唯一解释器（同文件必须 `os.path.isfile` 回退）。
  R4 用了共享模块的，必须真的调用 `verify_restored()` —— 只换写法不校验，
     等于把"还原了吗"这件事继续交给运气。

用法：python tests/check_falsify_hygiene.py     （仓库根目录）
退出码 0 = 全通过；1 = 有靶子不合格。
"""
import io
import os
import re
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


# ---------- 纯函数：审一段源码，返回问题列表 ----------

WRITE_RE = re.compile(r"open\([^)]*['\"]w")
RB_RE = re.compile(r"open\([^)]*['\"]rb['\"]")
WB_RE = re.compile(r"open\([^)]*['\"]wb['\"]")
NL_EMPTY_RE = re.compile(r"newline\s*=\s*''")
NL_LF_RE = re.compile(r"newline\s*=\s*'\\n'")
VENV_RE = re.compile(r"^\s*\w+\s*=.*venv_rag.*python\.exe", re.M)


def strip_comments(text):
    """去掉 `#` 注释再判据（**原地挖掉**，其余字符一个不动）。

    SC-05 的教训：注释里提到同一段代码，正则会当成"代码还在"。这里尤其致命 ——
    本文件自己的注释就写着 `newline='\\n'`，不剥注释会把自己判红
    （第一版就是这样：`_falsify_icon` 明明已经改好，却因为新加的注释被 R2 抓住）。

    不能把 token 拼回去：那样 `open(p, 'w')` 会变成 `open\\n(\\np\\n,\\n'w'\\n)`，
    R1 的正则全部失配，判据静默失效。所以按 token 的行列位置在原文上挖。
    """
    import tokenize
    lines = text.splitlines(keepends=True)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type != tokenize.COMMENT:
                continue
            sr, sc = tok.start
            er, ec = tok.end
            if sr != er or sr - 1 >= len(lines):
                continue
            line = lines[sr - 1]
            lines[sr - 1] = line[:sc] + line[ec:]
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text                       # 剥不动就按原文判（宁可多判，不可漏判）
    return ''.join(lines)


def audit(text):
    """返回 [(规则号, 说明)]；空列表 = 合格。纯函数，自证直接喂合成源码。"""
    bad = []
    text = strip_comments(text)

    if 'from _falsify_io import' in text and 'verify_restored()' not in text:
        bad.append(('R4', '用了 _falsify_io 却没调 verify_restored()'))

    if WRITE_RE.search(text):
        shared = 'from _falsify_io import' in text
        bin_rt = bool(RB_RE.search(text)) and bool(WB_RE.search(text))
        txt_rt = len(NL_EMPTY_RE.findall(text)) >= 2
        if not (shared or bin_rt or txt_rt):
            bad.append(('R1', '写文件的靶子没有可靠的还原保证（既不按字节往返，也没用共享模块）'))
    if NL_LF_RE.search(text):
        bad.append(('R2', "写回指定了 newline='\\n'（会把 CRLF 冲成 LF）"))
    if VENV_RE.search(text) and 'isfile' not in text:
        bad.append(('R3', '写死 venv_rag 解释器且没有 isfile 回退'))
    return bad


# ---------- 自证：合成源码必须判对 ----------

GOOD_SHARED = (
    "import sys\n"
    "from _falsify_io import AnchorMissing, mutated, verify_restored\n"
    "def mutate(path, old, new):\n"
    "    with mutated(path, old, new):\n"
    "        r = run()\n"
    "    return verify_restored()\n"
)
GOOD_BINARY = (
    "def read(p):\n"
    "    return open(p, 'rb').read()\n"
    "def write(p, b):\n"
    "    open(p, 'wb').write(b)\n"
)
GOOD_TEXT = (
    "def read(p):\n"
    "    with open(p, 'r', encoding='utf-8', newline='') as fh:\n"
    "        return fh.read()\n"
    "def write(p, s):\n"
    "    with open(p, 'w', encoding='utf-8', newline='') as fh:\n"
    "        fh.write(s)\n"
)
BAD_NO_GUARANTEE = (
    "def read(p):\n"
    "    with open(p, 'r', encoding='utf-8') as fh:\n"
    "        return fh.read()\n"
    "def write(p, s):\n"
    "    with open(p, 'w', encoding='utf-8') as fh:\n"
    "        fh.write(s)\n"
)
BAD_LF = (
    "def read(p):\n"
    "    return open(p, 'rb').read()\n"
    "def write(p, s):\n"
    "    with open(p, 'w', encoding='utf-8', newline='\\n') as fh:\n"
    "        fh.write(s)\n"
)
BAD_VENV = "PY = os.path.join(ROOT, 'venv_rag', 'Scripts', 'python.exe')\n" + GOOD_BINARY
BAD_SHARED_NO_VERIFY = (
    "from _falsify_io import mutated\n"
    "def mutate(path, old, new):\n"
    "    with mutated(path, old, new):\n"
    "        run()\n"
)


def selftest():
    print('=== 0) 自证：合成源码必须判对 ===')
    check(audit(GOOD_SHARED) == [], '共享模块 + verify_restored → 合格')
    check(audit(GOOD_BINARY) == [], '自己按字节往返（rb/wb）→ 合格')
    check(audit(GOOD_TEXT) == [], "自己按文本往返但两端 newline='' → 合格")
    check(any(r == 'R1' for r, _ in audit(BAD_NO_GUARANTEE)),
          '文本模式读写、无共享模块 → R1 判红')
    check(any(r == 'R2' for r, _ in audit(BAD_LF)),
          "写端 newline='\\n' → R2 判红")
    check(any(r == 'R3' for r, _ in audit(BAD_VENV)),
          '写死 venv_rag 解释器、无 isfile → R3 判红')
    check(any(r == 'R4' for r, _ in audit(BAD_SHARED_NO_VERIFY)),
          '导入了共享模块但不校验还原 → R4 判红')
    # 反向：只读不写的靶子不该被 R1 误伤
    check(audit("def run():\n    return 1\n") == [], '不写文件的靶子 → 合格（不误伤）')


def scan():
    print('\n=== 1) 逐个靶子审卫生守则 ===')
    files = sorted(f for f in os.listdir(TESTS)
                   if f.startswith('_falsify') and f.endswith('.py'))
    bad_files = []
    for f in files:
        bad = audit(read(os.path.join(TESTS, f)))
        if bad:
            bad_files.append((f, bad))
    check(not bad_files,
          '靶子 %d 个全部符合 R1~R4' % len(files))
    for f, bad in bad_files:
        for rule, why in bad:
            print('       %-30s %s %s' % (f, rule, why))
    return len(files), bad_files


def scan_shared_module():
    print('\n=== 2) 共享模块本身：按字节还原、异常也还原 ===')
    import tempfile
    sys.path.insert(0, TESTS)
    import _falsify_io as io_

    # 造一个 CRLF 文件，变异后正常结束 → 必须回到原始字节（含 CRLF）
    fd, p = tempfile.mkstemp(suffix='.txt')
    os.close(fd)
    orig = b'line1\r\nline2\r\nline3\r\n'
    try:
        with open(p, 'wb') as fh:
            fh.write(orig)
        with io_.mutated(p, 'line2', 'MUTATED'):
            check(open(p, 'rb').read() == orig.replace(b'line2', b'MUTATED'),
                  '变异已落到文件上（且 CRLF 未被翻译）')
        check(open(p, 'rb').read() == orig, '正常结束时按原始字节还原')

        # 变异后抛异常 → 也必须还原
        def boom():
            with io_.mutated(p, 'line3', 'X'):
                raise RuntimeError('模拟守卫崩溃')
        try:
            boom()
            check(False, '异常应当继续抛出（不吞异常）')
        except RuntimeError:
            check(True, '异常继续抛出（不吞异常）')
        check(open(p, 'rb').read() == orig, '变异中途抛异常也按原始字节还原')

        # 锚点没命中 → 抛 AnchorMissing，而不是静默 skip
        try:
            with io_.mutated(p, '不存在的锚点', 'X'):
                pass
            check(False, '锚点没命中应当抛 AnchorMissing')
        except io_.AnchorMissing:
            check(True, '锚点没命中抛 AnchorMissing（不静默 skip）')
        check(open(p, 'rb').read() == orig, '锚点没命中时文件未被改动')

        # 解释器回退
        check(io_.PY == sys.executable or os.path.isfile(io_.PY),
              'PY 指向一个真实存在的解释器（venv_rag 不在时回退 sys.executable）')
    finally:
        os.unlink(p)


def main():
    print('=== 假绿靶子的卫生守则 ===')
    selftest()
    n, _ = scan()
    scan_shared_module()
    print('\n%s' % ('=' * 70))
    if FAIL:
        print('PASS %d 项，FAIL %d 项' % (len(PASS), len(FAIL)))
        for m in FAIL:
            print('  ✗ %s' % m)
        return 1
    print('PASS %d 项，0 项失败（扫描靶子 %d 个）' % (len(PASS), n))
    return 0


if __name__ == '__main__':
    sys.exit(main())
