#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""_falsify_skip_contract.py —— 证明 `tests/check_skip_contract.py` 会红

## 为什么要给它做假绿检验

`check_skip_contract` 审的是「**别的守卫**有没有把『没跑』写成『通过』」。
它自己要是判据写空了（比如把 AST 那段删了、或者 `judge()` 永远返回空列表），
结果就是**所有守卫一律合格** —— 一个永远绿的契约守卫比没有更糟：
它会让人以为这套口径已经有人看着了。

五个变异，每个都必须让守卫 rc=1：

  A `check_translate_ledger` 的 SKIP 分支 rc=2 → rc=0   → S1 + S3 各报一条
  B `check_db_switch` 的 SKIP 分支 rc=2 → rc=0          → 同上
  C 把 `check_warmup` 的 `[SKIP]` 前缀去掉              → 声明数 26 → 25，条数钉红
                                                          （证明「谁声明过」这件事
                                                           不是靠穷举字符串维护的）
  D 把 `check_question_type` 的入口从 `sys.exit(main())` 改回裸 `main()`
                                                        → S5 抓（`return 2` 出不去）
  E 把 `check_version_sync` 的模块级出口改成 `sys.exit(0)`
                                                        → S7 抓（退出码写死成永远绿）
  F 把 `check_us_syllables` 的最终出口换成一句 `print`
                                                        → S7 抓（该文件另一处「§0 不过就
                                                          `sys.exit(1)`」的早退成了唯一出口：
                                                          退出码恒定，判据红了也是 rc=0）

C 是最有价值的一条：它证明那个「至少 26 个」的钉**真的在数**，
而不是一句写在注释里的期望。
D 证明 S5 真的在**扫文件**，而不只是自测里那几段合成源码能跑。
E / F 是 S6/S7 的正题：这条以前没有任何判据 —— 模块级出口是 S5 管不到的第二条路，
写坏了（或干脆没有）跟「判据写得对不对」完全无关，进程一律 rc=0。

⚠️ `UNTRACKED`（两种出口都没有）没有真文件变异体：仓库里 68 个守卫全都有出口，
硬造一个得往 `tests/` 里写临时文件。这条分支由守卫内部的「结论分类自测」喂合成源码覆盖，
而它一旦写反（把空清单判红）每次跑都会红 —— 不会静默。

用法：python tests/_falsify_skip_contract.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import PY, AnchorMissing, mutated, verify_restored   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
GUARD = os.path.join(TESTS, 'check_skip_contract.py')
LEDGER = os.path.join(TESTS, 'check_translate_ledger.py')
SWITCH = os.path.join(TESTS, 'check_db_switch.py')
WARMUP = os.path.join(TESTS, 'check_warmup.py')
QTYPE = os.path.join(TESTS, 'check_question_type.py')
VSYNC = os.path.join(TESTS, 'check_version_sync.py')
USSYL = os.path.join(TESTS, 'check_us_syllables.py')

TAIL2 = ("        print('返回 2 = 本机缺前置数据（既不是 PASS，也不是 FAIL）。')\n"
         "        return 2")
TAIL2_ZERO = ("        print('返回 2 = 本机缺前置数据（既不是 PASS，也不是 FAIL）。')\n"
              "        return 0")

FORWARD = [
    ('A translate_ledger 的 SKIP 分支改成 rc=0', LEDGER, TAIL2, TAIL2_ZERO),
    ('B db_switch 的 SKIP 分支改成 rc=0', SWITCH, TAIL2, TAIL2_ZERO),
    ('C 去掉 warmup 的 [SKIP] 前缀', WARMUP,
     "print('[SKIP] 运行时用例未执行：本机没有安装 requests。')",
     "print('运行时用例未执行：本机没有安装 requests。')"),
    ('D question_type 入口改回裸 main()', QTYPE,
     "    # 交出去：裸 `main()` 会把 main 里任何 `return N` 一起丢掉（V11.132）"
     "\n    sys.exit(main())",
     "    main()"),
    ('E version_sync 的模块级出口写成永远绿', VSYNC,
     "sys.exit(0 if FAIL == 0 else 1)",
     "sys.exit(0)"),
    ('F us_syllables 的最终出口换成 print（只留早退常量出口）', USSYL,
     "sys.exit(0 if not FAIL else 1)",
     "print('done')"),
]


def run_guard():
    p = subprocess.run([PY, GUARD], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


results = []
for name, path, old, new in FORWARD:
    try:
        with mutated(path, old, new):
            rc, out = run_guard()
    except AnchorMissing:
        # 锚点过时 ≠ 命中：改坏没落上却报 HIT，是这个靶子最容易骗自己的方式
        print('  [skip] 锚点没命中：%s' % name)
        results.append((name, 'ANCHOR', ''))
        continue
    bad = [l.strip() for l in out.splitlines() if l.strip().startswith('✗')]
    hit = rc != 0 and bad
    results.append((name, 'HIT' if hit else 'MISS',
                    (bad[0][:70] if bad else 'rc=%d 且没有 ✗ 行' % rc)))

rc, out = run_guard()
reverse_ok = rc == 0

print('%-40s %-7s %s' % ('变异', '结果', '说明'))
print('-' * 104)
for name, verdict, detail in results:
    print('%-40s %-7s %s' % (name, verdict, detail))
print('%-40s %-7s %s' % ('R 不改任何东西（必须绿）',
                         'HIT' if reverse_ok else 'MISS', '守卫 rc=%d' % rc))
print('-' * 104)

ok = (all(v == 'HIT' for _n, v, _d in results) and reverse_ok
      and verify_restored())
print('\n%s（%d 条前向 + 1 条反向）'
      % ('PASS 全部符合预期' if ok else 'FAIL', len(results)))
sys.exit(0 if ok else 1)
