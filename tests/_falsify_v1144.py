# -*- coding: utf-8 -*-
"""V11.44 假绿检验：把「1 跳邻居改轮转口径」的判据逐个改坏，确认断言**真的会红**。

这一版是典型的安静失败
----------------------
`SELECT * FROM relations WHERE word = ? LIMIT ?` 少了 `ORDER BY`，
图谱**照样画得出来、节点照样五十个、一个报错都没有** —— 只是用户永远看不到
`synonym`（可见率 0.8%）。所以守卫必须能被改坏，否则「PASS 22 项」只是一张收据。

用例怎么分组
------------
· A/B/C/D：**正向** —— 改坏 `web_api.py`，守卫必须**报红且命中指定消息**；
· E/F    ：**反向约束** —— 改坏的不是被测代码，是**守卫自己的判据**（放宽成恒真），
           此时那条**具体的断言消息必须消失** —— 这才证明「红」来自那条判据本身，
           而不是被 §1 或其它连带失败顶红的（规则 31.6 / 33）。

⚠ 反向约束按「消息消失」判，不按「整体变绿」判：
  把 A 的坏源码配上被放宽的判据后，§7 内建自测可能仍然红，整体还是非 0；
  只有盯住**那一条自己的消息**才能证明这条判据没空转。

⚠ 改坏形状的选择（规则 27）：一律保留参数个数与语法，
  不许用「让 SQL 直接报错」来冒充 HIT —— 崩溃导致的红不是判据抓到的红。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。

用法：python tests/_falsify_v1144.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, md5, run_checks  # noqa: E402

MY_FILES = {
    # P2：`query_network` / `_NETWORK_SQL` 已迁至 query_layer 的 query_graph.py。
    # 四个变异（A/B/C/D）全打在这个函数体里，靶文件必须跟着函数走。
    'api': ROOT + '/web_service/query_graph.py',
    'guard': ROOT + '/tests/check_network.py',
}

# ---------------------------------------------------------------- 改坏片段

# A：去掉「按类型分区编号」—— rn 恒为 1，轮转的前提没了，退化成先到先得
OLD_A = """    '  SELECT word, target, relation_type, sources, refs, id,'
    '         ROW_NUMBER() OVER (PARTITION BY relation_type ORDER BY id) AS rn'
    '  FROM relations WHERE word = ?{flt}'"""
NEW_A = """    '  SELECT word, target, relation_type, sources, refs, id,'
    '         1 AS rn'
    '  FROM relations WHERE word = ?{flt}'"""

# B：分区还在，但排序退回按 id（插入顺序）—— 先导入的类型照样垄断视野
OLD_B = "') WHERE rn <= ? ORDER BY rn, id LIMIT ?'"
NEW_B = "') WHERE rn <= ? ORDER BY id LIMIT ?'"

# C：去掉 2 倍冗余 —— 去重会吃掉名额，节点数掉到旧口径以下（退工）
OLD_C = 'params + [max_nodes, max_nodes * 2])'
NEW_C = 'params + [max_nodes, max_nodes])'

# D：去掉「凑满就停」—— 100 行全收，节点数冲破 max_nodes
OLD_D = """                if len(nodes) >= max_nodes:
                    break       # 够了就停，不再吞后面的行
"""
NEW_D = ''

# ---------------------------------------------------------------- 守卫判据

# E 反向：§2 多样性判据放宽成恒真
OLD_E = '    check(nt >= ot * 2,'
NEW_E = '    check(True,'

# F 反向：§7 内建自测判据放宽成恒真
OLD_F = '    check(n_bbb >= 4,'
NEW_F = '    check(True,'


# ---------------------------------------------------------------- 工具

def run_guard():
    r = subprocess.run([PY, 'tests/check_network.py'], cwd=ROOT,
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
    print('V11.44 假绿检验（1 跳邻居 · 轮转口径）')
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
    n_pass = [l for l in out.splitlines() if l.startswith('PASS')]
    print('  OK  干净源码为绿：%s' % (n_pass[0] if n_pass else 'PASS'))

    # -------- A/B/C/D：正向（改坏被测代码 → 必须红） --------
    print('\n① 正向：改坏 web_api.py，守卫必须报红且命中指定消息')
    checks = [
        ('A 去掉「按类型分区编号」（rn 恒为 1）', 'api', OLD_A, NEW_A,
         '轮转没生效'),
        ('B 排序退回按 id（插入顺序）', 'api', OLD_B, NEW_B,
         '轮转没生效'),
        ('C 去掉 2 倍冗余（去重吃掉名额）', 'api', OLD_C, NEW_C,
         '轮转把本来能看见的节点挤掉了'),
        ('D 去掉「凑满就停」（节点冲破上限）', 'api', OLD_D, NEW_D,
         '截断没生效'),
    ]
    problems = run_checks(checks, MY_FILES, 'V11.44', runner=run_guard,
                          red_marker='FAIL')

    # -------- E/F：反向约束（放宽判据 → 那条消息必须消失） --------
    print('\n② 反向约束：把守卫判据放宽成恒真，对应消息必须消失')
    # ⚠️ marker 必须是**只在那条断言里出现**的字符串。
    #    第一版用「轮转失效」，而它同时是 §7 标题里的字 → 标题还在，
    #    消息就永远"没消失"，反向约束恒 MISS（这条约束自己空转了）。
    for label, api_o, api_n, g_o, g_n, marker in (
            ('E §2 多样性判据放宽（配 A 的坏源码）',
             OLD_A, NEW_A, OLD_E, NEW_E, '轮转没生效'),
            ('F §7 内建自测判据放宽（配 B 的坏源码）',
             OLD_B, NEW_B, OLD_F, NEW_F, '小库里后插入的 bbb 只露出'),
    ):
        problems += reverse_case(label, api_o, api_n, g_o, g_n, marker)

    print('\n' + '=' * 74)
    if problems:
        print('假绿检验有问题：%d 项' % problems)
        return 1
    print('假绿检验 6/6 全 HIT')
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
