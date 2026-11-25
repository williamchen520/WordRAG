# -*- coding: utf-8 -*-
"""_falsify_falsify_hygiene.py —— 假绿检验：证明 check_falsify_hygiene.py 会红。

为什么需要（V11.130）
--------------------
`check_falsify_hygiene.py` 判的是**别的靶子**的卫生。它自己要是瞎了，最坏情况是
"所有靶子都合格"这句话毫无意义 —— 而那正是这一版要根治的毛病（结论对、机制错）。
所以每条规则都要有一条**真实文件**上的变异体，证明它会红：

  A 删掉 `verify_restored()` 调用           → R4（导入了共享模块却不校验还原）
  B 写端 `newline=''` 改成 `newline='\\n'`   → R2（会把 CRLF 冲成 LF）
  C 两端 `newline=''` 都去掉                → R1（没有还原保证）
  D 删掉解释器回退                           → R3（写死 venv_rag）
  E 原件不动                                → 必须仍然绿（反向：别把合格判成不合格）

变异体本身用 `_falsify_io.mutated` —— 本脚本是那套「按字节还原」的第一号用户，
它要是不好用，这里第一个炸。

用法：python tests/_falsify_falsify_hygiene.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
GUARD = os.path.join(TESTS, 'check_falsify_hygiene.py')
PY = sys.executable

LEGEND = os.path.join(TESTS, '_falsify_graph_legend.py')
ICON = os.path.join(TESTS, '_falsify_icon.py')
FULL = os.path.join(TESTS, '_falsify_graph_full.py')


def run():
    return subprocess.run([PY, GUARD], capture_output=True, text=True, encoding='utf-8',
                          errors='replace')


def case(letter, name, path, old, new, rule, count=1):
    """改坏 path → 跑卫生守卫 → 期望 rc!=0 且输出里带 rule 号 → 还原。"""
    try:
        with mutated(path, old, new, count):
            r = run()
    except AnchorMissing:
        print('  [skip] %s 锚点没命中（靶子要重新定位）' % name)
        return False
    out = (r.stdout or '') + (r.stderr or '')
    hit = (rule in out)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[%s]=%s' % ('HIT ' if ok else 'MISS', letter + ' ' + name,
                                          r.returncode, rule, hit))
    return ok


def main():
    print('=== 假绿检验：check_falsify_hygiene.py 会不会红 ===')
    results = []

    # A：删掉 verify_restored() 调用（graph_legend 已迁到共享模块）
    results.append(case(
        'A', '删掉 verify_restored() 调用', LEGEND,
        '    if not verify_restored():', '    if False:', 'R4'))

    # B：写端 newline='' → newline='\n'（icon 自己按文本往返，靠的就是这两处）
    results.append(case(
        'B', "写端改成 newline='\\n'", ICON,
        "with open(p, 'w', encoding='utf-8', newline='') as fh:",
        "with open(p, 'w', encoding='utf-8', newline='\\n') as fh:", 'R2'))

    # C：两端 newline='' 都去掉 → 既没共享模块、也没字节往返、也没换行保真
    results.append(case(
        'C', "两端去掉 newline=''", ICON,
        "encoding='utf-8', newline='') as fh:", "encoding='utf-8') as fh:", 'R1', count=2))

    # D：删掉解释器回退（graph_full 的 PY 就是踩过这个坑的那一行）
    results.append(case(
        'D', '删掉 venv_rag 解释器回退', FULL,
        'PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable', 'PY = _VENV_PY', 'R3'))

    # E：反向 —— 什么都不改，必须全绿
    r = run()
    ok_e = (r.returncode == 0)
    print('  %s E 原件不动必须仍绿  rc=%d' % ('HIT ' if ok_e else 'MISS', r.returncode))
    results.append(ok_e)

    hits = sum(1 for x in results if x)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 2                    # 没还原比没命中更严重：生产文件被留在改坏状态
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
