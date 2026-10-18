# -*- coding: utf-8 -*-
"""V11.45 假绿检验：把「共现网络」的判据逐个改坏，确认断言**真的会红**。

这一版是典型的安静失败
----------------------
共现网络的四个错误**全都不会报错**：
  · 边把两侧都加起来 → 次数翻倍，PMI 只差 1 bit，图谱照画；
  · 不排自配对 → 每个节点多一条连自己的边，看起来像「这个词跟自己很抱团」；
  · PMI 门槛失效 → 第一屏全是 `many–people` 这种通用词互搭，看起来「数据很丰富」；
  · 排序退回按次数 → 网络照样有边有节点，只是变得不好用。
所以守卫必须能被改坏，否则「PASS 283 项」只是一张收据。

用例怎么分组
------------
· A/B/C/D：**正向** —— 改坏 `web_service/cooccurrence.py`，守卫必须**报红且命中指定消息**；
· E/F    ：**反向约束** —— 改坏的不是被测代码，是**守卫自己的判据**（放宽成恒真），
           此时那条**具体的断言消息必须消失** —— 这才证明「红」来自那条判据本身，
           而不是被 §1 或其它连带失败顶红的（规则 31.6 / 33）。

⚠ 反向约束按「消息消失」判，不按「整体变绿」判：
  把 A 的坏源码配上被放宽的判据后，§6 内建自测可能仍然红，整体还是非 0；
  只有盯住**那一条自己的消息**才能证明这条判据没空转。

⚠ 改坏形状的选择（规则 27）：一律保留参数个数与语法，
  不许用「让代码直接报错」来冒充 HIT —— 崩溃导致的红不是判据抓到的红。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。

用法：python tests/_falsify_v1145.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, md5, run_checks  # noqa: E402

MY_FILES = {
    'api': ROOT + '/web_service/cooccurrence.py',
    'guard': ROOT + '/tests/check_cooccurrence.py',
}

# ---------------------------------------------------------------- 改坏片段

# A：**两侧都加** —— 无向边的次数翻倍（`had–time` 312 → 624）。
#    对称性实测过：`(a,'L',b)` 与 `(b,'R',a)` 是同一批事件。
OLD_A = """        agg.setdefault((x, y), {})[a] = agg.setdefault((x, y), {}).get(a, 0) + c

    edges_total = len(agg)
    dropped = 0
    scored = []
    for (x, y), by_word in agg.items():
        total = by_word.get(x) if x in by_word else by_word.get(y)"""
NEW_A = """        agg[(x, y)] = agg.get((x, y), 0) + c

    edges_total = len(agg)
    dropped = 0
    scored = []
    for (x, y), by_word in agg.items():
        total = by_word"""

# B：不排自配对 —— 表里 6,692 行 `word = colloc`
OLD_B = "        if a == b or b not in nset or a not in nset:"
NEW_B = "        if b not in nset or a not in nset:"

# C：PMI 门槛换成假值 —— 弱边不再被滤（第一屏变成通用词互搭）
OLD_C = "        if pmi_v < MIN_PMI:"
NEW_C = "        if pmi_v < -99.0:"

# D：排序退回按次数（V11.36 给搭配词定的口径，但**边**不是同一个问题）
OLD_D = "    scored.sort(key=lambda r: (-r[3], -r[2], r[0], r[1]))"
NEW_D = "    scored.sort(key=lambda r: (-r[2], -r[3], r[0], r[1]))"

# ---------------------------------------------------------------- 守卫判据

# E 反向：§2「次数与独立复算一致」放宽成恒真
OLD_E = "    check(mism_cnt == 0,"
NEW_E = "    check(True,"

# F 反向：§6 内建自测「a–b 必须是 12」放宽成恒真
OLD_F = "            check(e_ab['count'] == 12,"
NEW_F = "            check(True,"


# ---------------------------------------------------------------- 工具

def run_guard():
    r = subprocess.run([PY, 'tests/check_cooccurrence.py'], cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def reverse_case(label, api_old, api_new, guard_old, guard_new, marker):
    """反向约束：坏源码 + 被放宽的判据 → 那条**具体消息必须消失**。

    消息还在 = 红的是别处，这条判据本来就是空转的。
    """
    paths = [MY_FILES['api'], MY_FILES['guard']]
    originals = [open(p, 'rb').read() for p in paths]
    befores = [md5(p) for p in paths]
    try:
        for p, o, (old, new) in zip(paths, originals,
                                    [(api_old, api_new), (guard_old, guard_new)]):
            text = o.decode('utf-8')
            if old not in text:
                print('  MISS %s（片段不在源码里：脚本过时，未改动任何文件）' % label)
                return 1
            with open(p, 'wb') as f:
                f.write(text.replace(old, new, 1).encode('utf-8'))
        _code, out = run_guard()
    finally:
        ok = True
        for p, o, b in zip(paths, originals, befores):
            with open(p, 'wb') as f:
                f.write(o)
            if md5(p) != b:
                print('       **还原 md5 不一致**：%s' % p)
                ok = False
    if not ok:
        return 1
    gone = marker not in out
    print('  %s %s' % ('HIT ' if gone else 'MISS', label))
    print('       判据放宽后「%s」%s'
          % (marker, '不再出现 → 原来确实是它抓的' if gone else '照样出现 → 判据空转'))
    if not gone:
        for line in out.splitlines():
            if marker in line:
                print('       → ' + line.strip())
    return 0 if gone else 1


# ---------------------------------------------------------------- main

def main():
    print('=' * 74)
    print('V11.45 假绿检验（共现网络）')
    print('=' * 74)

    # -------- ⓪ 基线：干净源码必须是绿的 --------
    print('\n⓪ 基线（干净源码）')
    code, out = run_guard()
    if code != 0:
        print('  !!  干净源码就是红的（退出码 %d），后面的判定没有意义' % code)
        for line in out.splitlines():
            if 'FAIL' in line:
                print('      → ' + line.strip())
        return 1
    n_pass = [l for l in out.splitlines() if l.startswith('通过')]
    print('  OK  干净源码为绿：%s' % (n_pass[0] if n_pass else '通过'))

    # -------- A/B/C/D：正向（改坏被测代码 → 必须红） --------
    print('\n① 正向：改坏 cooccurrence.py，守卫必须报红且命中指定消息')
    checks = [
        ('A 无向边两侧都加（次数翻倍）', 'api', OLD_A, NEW_A,
         '条边的次数与独立复算不一致'),
        ('B 不排自配对（word = colloc）', 'api', OLD_B, NEW_B,
         '条自配对边'),
        ('C PMI 门槛换成假值（弱边不滤）', 'api', OLD_C, NEW_C,
         '必须被门槛滤掉'),
        ('D 排序退回按次数', 'api', OLD_D, NEW_D,
         '个词的边也满足次数降序'),
    ]
    problems = run_checks(checks, MY_FILES, 'V11.45', runner=run_guard,
                          red_marker='FAIL')

    # -------- E/F：反向约束（放宽判据 → 那条消息必须消失） --------
    print('\n② 反向约束：把守卫判据放宽成恒真，对应消息必须消失')
    # ⚠️ marker 必须是**只在那条断言里出现**的字符串（V11.44 踩过：
    #    用了同时出现在标题里的字，结果这条约束自己恒 MISS）。
    for label, api_o, api_n, g_o, g_n, marker in (
            ('E §2 次数复算判据放宽（配 A 的坏源码）',
             OLD_A, NEW_A, OLD_E, NEW_E, '条边的次数与独立复算不一致'),
            ('F §6 内建自测「a–b=12」判据放宽（配 A 的坏源码）',
             OLD_A, NEW_A, OLD_F, NEW_F, 'a–b 的次数应为 12'),
    ):
        problems += reverse_case(label, api_o, api_n, g_o, g_n, marker)

    print('\n' + '=' * 74)
    if problems:
        print('假绿检验有问题：%d 项' % problems)
        return 1
    print('假绿检验 6/6 全 HIT')
    return 0


if __name__ == '__main__':
    sys.exit(main())
