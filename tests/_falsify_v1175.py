#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""_falsify_v1175.py —— 对 V11.75 的守卫做假绿检验（跑完自动逐字还原 + md5 核对）

判据（铁律 34/46）两条都要满足，缺一条都算 MISS：
  ① 进程退出码 ≠ 0；
  ② 失败清单里**命中预期的那条断言**（不是"随便红了一条"——
     改坏把代码改崩了也会非 0，那不算守卫抓住）。

六处前向改坏：

  A `来自` 回退成裸词            → §12.3（表里不许有裸 `来自`）
  B wsd 的 `mean` 绑定拆掉        → §12.9（`用 X 在上下文里造句` 会被抢成 wsd）
  C 删掉英文 `in this context`    → §12.1（H3 洞必须判对）
  D 删掉同族 `怎么来的`           → §12.2（同族措辞必须判对）
  E `comes? from` 退化成 `come from` → §12.2（`comes from` 就是这么漏的）
  F 条数钉 95 → 93                → §2.2

  ⚠️ A / B / E 必须**同时**把守卫里的「集合钉」也改掉（EXPECTED_META、结构条数、
     关键词总数），否则 §4.4 / §12.4 / §2.2 会抢先红，看着像"抓住了"，
     其实目标断言的效力没被证明。这条是 V11.74 踩过的坑（当时的 C 项）。
     **要证明某条断言有独立效力，就得让其它断言都闭嘴。**

  ⚠️ 这些「集合钉」是**守卫里的常量**，守卫改了它们没跟着改，整个目标就变成
     「改坏没落上」—— 看着像 MISS，其实是脚本自己过期了。V11.75 写下时是
     92 / 3，V11.87 补 3 条关键词后变成 95 / 4；本次（V11.130）跟着重钉。

一处反向（**必须保持绿**）：
  G 在 etymology 内调换新增条目的位置 —— 同类型内顺序不影响任何判定，
    守卫若因此变红，说明它钉的是"顺序"而不是"行为"（过度约束）。

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1175.py
"""
import hashlib
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_VENV_PY = os.path.join(ROOT, 'venv_rag', 'Scripts', 'python.exe')
# venv_rag 不在就退回当前解释器：硬钉路径时，没建虚拟环境的机器上第一句
# subprocess 就 FileNotFoundError —— 而变异通常在它之前已经写盘了
# （V11.130：那条路径曾把 constants.js 的 maxDepth 永久留在改坏状态）。
PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable
AI = os.path.join(ROOT, 'web_service', 'ai_helper.py')
GUARD = os.path.join(ROOT, 'tests', 'check_question_type.py')

LAI = r"r'来自(?!\s*的)'"
COMES = r"r'\bcomes? from'"
WSD_CN = r"r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)'"
WSD_EN = r"r'(?:mean|meaning)\s+in this context'"

# (名字, [(文件, 原文, 改成), ...], 必须命中的断言标记)
FORWARD = [
    ('A 来自 回退成裸词',
     [(AI, LAI, "'来自'"),
      (GUARD, "    " + LAI + ",\n", ""),
      (GUARD, 'ok(len(et_meta) == 4', 'ok(len(et_meta) == 3')], '§12.3 表里**没有**裸 \'来自\''),
    ('B wsd 的 mean 绑定拆掉',
     [(AI, WSD_CN, "'在这个上下文里'"),
      (GUARD, "    " + WSD_CN + ",\n", "")], '§12.9'),
    ('C 删掉英文 in this context',
     [(AI, ", " + WSD_EN, ''),
      (GUARD, "    " + WSD_EN + ",\n", ""),
      (GUARD, 'ok(len(flat) == 95', 'ok(len(flat) == 94')], '§12.1'),
    ('D 删掉同族 怎么来的',
     [(AI, "'怎么来的', ", ''),
      (GUARD, 'ok(len(flat) == 95', 'ok(len(flat) == 94')], '§12.2'),
    ('E comes? from 退化成 come from',
     [(AI, COMES, "'come from'"),
      (GUARD, "    " + COMES + ",\n", ""),
      (GUARD, 'ok(len(et_meta) == 4', 'ok(len(et_meta) == 3')], '§12.2'),
    ('F 条数钉 95 → 93',
     [(GUARD, 'ok(len(flat) == 95', 'ok(len(flat) == 93')], '§2.2'),
]

# (名字, [(文件, 原文, 改成), ...]) —— 必须保持绿
REVERSE = [
    ('G 同类型内调换顺序',
     [(AI, "'history', " + LAI + ", r'借自(?!\\s*的)', '怎么来的', '起源于',",
       "'history', '起源于', '怎么来的', r'借自(?!\\s*的)', " + LAI + ",")]),
]


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def run_guard():
    p = subprocess.run([PY, GUARD], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def fails_of(out):
    return [ln.strip() for ln in out.splitlines() if ln.strip().startswith('✗')]


paths = (AI, GUARD)
before = {p: md5(p) for p in paths}
# 快照按**字节**存：文本模式读会把 CRLF 归一成 LF，写回去整个文件就换了行尾 ——
# 内容一样、diff 却像重写（V11.130 前这两个脚本每次跑都留下这种脏）。
snap = {p: open(p, 'rb').read() for p in paths}


def _emergency_restore(signum, _frame):
    """被外部信号打断时**必须先还原**。

    V11.75 踩到：把几个假绿脚本放进 `for f in ...; do ... done` 批量跑，
    跑到一半被 SIGTERM 杀掉 —— 那个脚本正处在「已改坏、还没还原」的窗口里，
    于是**改坏被留在生产代码里**（`if span > best_span` 变成了「第一个命中胜出」）。
    SIGTERM 的默认行为是立刻终止，`finally` 不会跑，所以只能靠信号处理器。
    """
    for path, text in snap.items():
        # snap 存的是**字节**（见下方注释），这里也必须按字节写回；
        # 文本模式写 bytes 会 TypeError —— 而这条路径只在收到信号时才走到，
        # 平时永远不执行，等于把"能还原"的承诺写成了一句空话。
        open(path, 'wb').write(text)
    print('\n被信号 %d 打断，已还原 %d 个文件' % (signum, len(snap)))
    sys.exit(3)


for _sig in (signal.SIGINT, signal.SIGTERM):
    try:
        signal.signal(_sig, _emergency_restore)
    except (ValueError, OSError):                    # 非主线程等场景
        pass


def apply(edits):
    """落改坏；任何一处原文找不到都返回 False（不许静默当成通过）。"""
    for path, old, new in edits:
        text = open(path, encoding='utf-8').read()
        if old not in text:
            return False
        open(path, 'w', encoding='utf-8', newline='').write(
            text.replace(old, new, 1))
    return True


results = []
for name, edits, marker in FORWARD:
    if not apply(edits):
        results.append((name, 'MISS（改坏没落上）', '找不到原文'))
        for p in paths:
            open(p, 'wb').write(snap[p])
        continue
    try:
        rc, out = run_guard()
        fails = fails_of(out)
        hit = [f for f in fails if marker in f]
        if rc != 0 and hit:
            results.append((name, 'HIT', hit[0][:78]))
        else:
            reasons = '; '.join(f[:60] for f in fails[:2]) or '没有失败项'
            results.append((name, 'MISS', '期望 %s，实红：%s' % (marker, reasons)))
    finally:
        for p in paths:
            open(p, 'wb').write(snap[p])

for name, edits in REVERSE:
    if not apply(edits):
        results.append((name, 'MISS（改坏没落上）', '找不到原文'))
        continue
    try:
        rc, out = run_guard()
        fails = fails_of(out)
        verdict = 'HIT' if (rc == 0 and not fails) else 'MISS'
        results.append((name, verdict,
                        '仍绿（等价改写不该红）' if verdict == 'HIT'
                        else '; '.join(f[:60] for f in fails[:2])))
    finally:
        for p in paths:
            open(p, 'wb').write(snap[p])

after = {p: md5(p) for p in paths}

print('%-32s %-6s %s' % ('改坏', '结果', '命中的断言'))
print('-' * 106)
for name, verdict, detail in results:
    print('%-32s %-6s %s' % (name, verdict, detail))
print('-' * 106)
for p in paths:
    print('md5 还原：%-24s %s → %s %s'
          % (os.path.basename(p), before[p], after[p],
             '一致' if before[p] == after[p] else '**不一致**'))

ok = (all(r[1] == 'HIT' for r in results)
      and all(before[p] == after[p] for p in paths))
print('\n%s' % ('PASS  %d 条全部符合预期' % len(results) if ok else 'FAIL'))
sys.exit(0 if ok else 1)
