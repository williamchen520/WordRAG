#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""_falsify_guard_runner.py —— 证明 `tests/run_all_guards.py` 的分类器**会红**

## 为什么要给一个「跑守卫的脚本」做假绿检验

`run_all_guards.py` 自己不写断言，它的价值全押在一件事上：**结论判得对**。
判错了比没有它更糟 —— 它会用一张漂亮的汇总表把假绿洗成绿的。

九个变异各打一条判据，每条都必须让 `--self-test` 变红：

  A 删掉「rc=0 却打了 ✗ → LIE」这条          → LIE 那一例必需红
  B `rc == 2` 改判成 22（SKIP 不再是 SKIP）   → SKIP 那一例必需红
  C `BAD_VERDICTS` 里去掉 'LIE'               → 反向断言必需红
                                                （SELF_CASES 那条仍然对，
                                                 只有「summary_ok 不许放过 LIE」能抓它）
  D 废掉 NODATA 判据                          → 三条 NODATA 用例必需红
  F 废掉「主库不在 + 提到 data/ 路径」这条      → db= False 那一例必需红
  E 删掉「traceback 在末尾就算 CRASH」          → rc=1+traceback 那一例必需红
                                                （退回只看退出码 = 崩了和红了分不开）
  G 把「traceback 在末尾」退化成「输出里有」    → 「故意抛异常但跑完」那一例必需红
                                                （V11.130 就是这么误判 check_translate_ledger 的）
  H `FAIL_MARK` 只认 `✗`、不认 `x`             → 「x 打头的失败项」那一例必需红
  I `rc=2` 不再看失败项                        → 「rc=2 却打了失败项」那一例必需红

C 是关键：它证明**反向断言不是装饰**。没有 C，A 也能红，于是没人知道
「summary_ok 对 LIE 判红」这条到底有没有在起作用。
G / H / I 是 V11.131 补的 —— 三条都来自**真的误判过**或**真的漏判过**，
不是想出来的。

用法：python tests/_falsify_guard_runner.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import PY, AnchorMissing, mutated, verify_restored   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(ROOT, 'tests', 'run_all_guards.py')

FORWARD = [
    ('A 删掉 LIE 判据（rc=0 却有 ✗）',
     "        if FAIL_MARK.search(out):",
     "        if False:"),
    ('B SKIP 不再认 rc=2',
     "    if rc == 2:\n        if FAIL_MARK.search(out):",
     "    if rc == 22:\n        if FAIL_MARK.search(out):"),
    ('C summary_ok 放过 LIE',
     "BAD_VERDICTS = ('FAIL', 'CRASH', 'LIE', 'TIMEOUT', 'NODATA')",
     "BAD_VERDICTS = ('FAIL', 'CRASH', 'TIMEOUT', 'NODATA')"),
    ('D 废掉 NODATA 判据',
     "    if mark:\n        return 'NODATA',",
     "    if False:\n        return 'NODATA',"),
    ('E 删掉「traceback 在末尾就算 CRASH」',
     "    if traceback_at_tail(out):\n"
     "        return 'CRASH', ('rc=%d 且 traceback 在末尾：守卫没跑完，崩了'\n"
     "                         '（不是断言失败）' % rc)",
     "    if False:\n"
     "        return 'CRASH', ('rc=%d 且 traceback 在末尾：守卫没跑完，崩了'\n"
     "                         '（不是断言失败）' % rc)"),
    ('F 废掉「主库不在就是 NODATA」',
     "    if not db_ok and DATA_PATH_RE.search(out):",
     "    if False and DATA_PATH_RE.search(out):"),
    # ── V11.131 补的三条，都是真的出过事的方向 ────────────────────────────
    ('G 「traceback 在末尾」退化成「有 traceback」',
     "    return len(lines) - 1 > last_tb and bool(EXC_LINE.match(lines[-1].strip()))",
     "    return True"),
    ('H FAIL_MARK 只认 ✗、不认 x',
     "FAIL_MARK = re.compile(r'^\\s*(?:✗|x\\s[^\\s=])', re.M)",
     "FAIL_MARK = re.compile(r'^\\s*✗', re.M)"),
    ('I rc=2 不再看有没有失败项',
     "    if rc == 2:\n        if FAIL_MARK.search(out):",
     "    if rc == 2:\n        if False:"),
]


def run_self_test():
    p = subprocess.run([PY, RUNNER, '--self-test'], cwd=ROOT,
                       capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


results = []
for name, old, new in FORWARD:
    try:
        with mutated(RUNNER, old, new):
            rc, out = run_self_test()
    except AnchorMissing:
        # 锚点过时 ≠ 命中：必须单独报出来，否则「靶子失效」会被读成「守卫很稳」
        print('  [skip] 锚点没命中：%s' % name)
        results.append((name, 'ANCHOR', ''))
        continue
    bad = [l.strip() for l in out.splitlines() if l.strip().startswith('BAD')]
    hit = rc != 0 and bad
    results.append((name, 'HIT' if hit else 'MISS',
                    (bad[0][:70] if bad else 'rc=%d 且没有 BAD 行' % rc)))

# 反向：不改任何东西，自测必须是绿的（否则说明靶子把「本来就红」当成了命中）
rc, out = run_self_test()
reverse_ok = rc == 0

print('%-34s %-7s %s' % ('变异', '结果', '说明'))
print('-' * 104)
for name, verdict, detail in results:
    print('%-34s %-7s %s' % (name, verdict, detail))
print('%-34s %-7s %s' % ('R 不改任何东西（必须绿）',
                         'HIT' if reverse_ok else 'MISS',
                         '自测 rc=%d' % rc))
print('-' * 104)

ok = (all(v == 'HIT' for _n, v, _d in results) and reverse_ok
      and verify_restored())
print('\n%s（%d 条前向 + 1 条反向）'
      % ('PASS 全部符合预期' if ok else 'FAIL', len(results)))
sys.exit(0 if ok else 1)
