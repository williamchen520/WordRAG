#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 measure_dead_regex.py 做三处改坏（A 编译失败 / B 空字符类清单 / C 复算判据），确认它会红（跑完自动逐字还原 + md5 核对）。"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = os.path.join(ROOT, 'tests', 'measure_dead_regex.py')
_VENV_PY = os.path.join(ROOT, 'venv_rag', 'Scripts', 'python.exe')
# venv_rag 不在就退回当前解释器：硬钉路径时，没建虚拟环境的机器上第一句
# subprocess 就 FileNotFoundError —— 而变异通常在它之前已经写盘了
# （V11.130：那条路径曾把 constants.js 的 maxDepth 永久留在改坏状态）。
PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable

orig = open(TARGET, 'rb').read()
md5_before = hashlib.md5(orig).hexdigest()
text = orig.decode('utf-8')

MUTATIONS = [
    ('A 编译失败也判「不是死的」',
     "    except re.error as e:\n        return '编译失败：%s' % e\n",
     "    except re.error as e:\n        return None\n"),
    ('B 空字符类清单少一项',
     "EMPTY_CLASSES = ('[^\\\\s\\\\S]', '[^\\\\S\\\\s]',",
     "EMPTY_CLASSES = ('[^\\\\S\\\\s]',"),
    ('C 复算判据改成「跨度最短者胜」',
     "            if best is None or cand[:2] > best[:2]:\n"
     "                best = cand\n"
     "        return 'general' if best is None else best[2]",
     "            if best is None or cand[:2] < best[:2]:\n"
     "                best = cand\n"
     "        return 'general' if best is None else best[2]"),
]

results = []
for name, old, new in MUTATIONS:
    if old not in text:
        results.append((name, 'MISS（改坏没落上）', ''))
        continue
    open(TARGET, 'wb').write(text.replace(old, new, 1).encode('utf-8'))
    try:
        p = subprocess.run([PY, TARGET], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        hit = [ln for ln in out.splitlines() if ln.strip().startswith('FAIL')]
        results.append((name, 'HIT' if (p.returncode != 0 and hit) else 'MISS',
                        '; '.join(h.strip()[:74] for h in hit[:2])))
    finally:
        open(TARGET, 'wb').write(orig)

md5_after = hashlib.md5(open(TARGET, 'rb').read()).hexdigest()
print('%-32s %-6s %s' % ('改坏', '结果', '命中的断言'))
print('-' * 100)
for name, verdict, hit in results:
    print('%-32s %-6s %s' % (name, verdict, hit))
print('-' * 100)
print('md5 还原：%s → %s' % (md5_before, md5_after))
sys.exit(0 if all(r[1] == 'HIT' for r in results) and md5_before == md5_after else 1)
