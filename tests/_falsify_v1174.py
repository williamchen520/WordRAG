#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""_falsify_v1174.py —— 对 V11.74 的守卫做假绿检验（跑完自动逐字还原 + md5 核对）

判据（铁律 34/46）两条都要满足，缺一条都算 MISS：
  ① 进程退出码 ≠ 0；
  ② 失败清单里**命中预期的那条断言**（不是"随便红了一条"——
     改坏把代码改崩了也会非 0，那不算守卫抓住）。

六处前向改坏（每处可能同时改两处文件，见 `edits`）：

  A 把结构正则换回裸词 `mean`      → §11.2（definition 里不许有裸 mean）
  B 把 `derivatives? of` 换回裸词  → §11.3（derivation 里不许有裸 derivative）
  C 去掉 `$` 锚定                   → §11.7（锚定版不该命中"还有后半句"的提问）
  D 整条删掉 `derivatives? of`     → §11.1（洞必须判对）
  E 守卫里条数钉 92 → 80            → §2.2
  F 守卫里 EXPECTED_META 少一项     → §4.4

  ⚠️ C 必须**同时**把守卫里 EXPECTED_META 的那一项改成不带锚的样子。
     否则 §4.4 会抢先红（集合对不上），看着像"抓住了"，其实 §11.7 的效力没被证明 ——
     这条是本脚本第一版踩到的：C 报 MISS，红在 §4.4。
     **要证明某条断言有独立效力，就得让其它断言都闭嘴。**

一处反向（**必须保持绿**）：
  G 同类型内调换 `derivatives? of` 的位置 —— 同类型顺序不影响任何判定，
    守卫若因此变红，说明它钉的是"顺序"而不是"行为"（过度约束）。

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1174.py
"""
import hashlib
import os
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

DEF_RE = r"r'does .+ mean[^\w]*$'"
DER_RE = r"r'derivatives? of'"

# (名字, [(文件, 原文, 改成), ...], 必须命中的断言标记)
FORWARD = [
    ('A 裸词 mean 顶替结构正则',
     [(AI, DEF_RE, "'mean'")], '§11.2'),
    ('B 裸词 derivative 顶替结构',
     [(AI, DER_RE, "'derivative'")], '§11.3'),
    ('C 去掉 $ 锚定（同时改集合钉）',
     [(AI, DEF_RE, r"r'does .+ mean'"),
      (GUARD, "    r'does .+ mean[^\\w]*$',\n", "    r'does .+ mean',\n")], '§11.8'),
    ('D 整条删掉 derivatives? of',
     [(AI, ", " + DER_RE, '')], '§11.1'),
    # V11.130：锚点从 92 重定位到 95 —— V11.87 把关键词总数钉改成了 95（92 → 95），
    # 靶子却一直按 92 找，于是 E 从那时起就静默"MISS（改坏没落上）"。
    ('E 条数钉 95 → 80',
     [(GUARD, 'ok(len(flat) == 95', 'ok(len(flat) == 80')], '§2.2'),
    ('F EXPECTED_META 少一项',
     [(GUARD, "    'derivatives? of',\n", "")], '§4.4'),
]

# (名字, [(文件, 原文, 改成), ...]) —— 必须保持绿
REVERSE = [
    ('G 同类型内调换顺序',
     [(AI, "'derivation': ['派生词', '衍生', 'derivation', 'derive', " + DER_RE + "]",
       "'derivation': [" + DER_RE + ", '派生词', '衍生', 'derivation', 'derive']")]),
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

print('%-30s %-6s %s' % ('改坏', '结果', '命中的断言'))
print('-' * 104)
for name, verdict, detail in results:
    print('%-30s %-6s %s' % (name, verdict, detail))
print('-' * 104)
for p in paths:
    print('md5 还原：%-24s %s → %s %s'
          % (os.path.basename(p), before[p], after[p],
             '一致' if before[p] == after[p] else '**不一致**'))

ok = (all(r[1] == 'HIT' for r in results)
      and all(before[p] == after[p] for p in paths))
print('\n%s' % ('PASS  %d 条全部符合预期' % len(results) if ok else 'FAIL'))
sys.exit(0 if ok else 1)
