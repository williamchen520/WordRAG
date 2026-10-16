# -*- coding: utf-8 -*-
"""V11.28 假绿检验：把「词根 / 词缀判定」的每一处修复逐个改坏，确认断言**真的会红**。

这一版和 V11.26 / V11.27 有个区别：**被检验的代码一半在后端（Python）**。
所以这里显式传 runner=run_py_family_suite 跑 `tests/test_word_family.py`，
前端那两项仍走 node 无头 harness。驱动器本身复用 _falsify_v1126.py 的 run_checks，
不抄第二份。

另外这一版特意加了一项「**反向约束**」检验（D）：
把真词根 `sum` 误加进词缀表 —— 用来证明「不许把前缀清单当停用表」那条断言**确实会红**。
只钉正向（改坏了会红）不够：还要钉住「改错方向也会红」，否则断言可能只是摆设。

用法：python tests/_falsify_v1128.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import FILES, run_checks, run_py_family_suite  # noqa: E402

CHECKS = [
    (
        'A 撤掉词根/词缀判定（词缀又变回「词根」）',
        'family',
        """        if s in AFFIX_STEMS:
            ignored.append({'stem': s, 'size': n, 'reason': 'affix'})
        elif n > MAX_ROOT_FAMILY:
            ignored.append({'stem': s, 'size': n, 'reason': 'too_common'})
        else:
            usable.append(s)
""",
        """        usable.append(s)     # （假绿检验：撤销判定，后缀又冒充词根）
""",
        # ⚠️ 这里**不能**写 'FAIL 混合时…' —— test_word_family.py 的 check() 打印格式是
        # `[FAIL] 名字`，'FAIL' 和名字之间隔着 '] '。写成 'FAIL xxx' 会永远 MATCH 不上，
        # 把「真命中了」误报成 MISS（V11.28 第一次跑就踩了，4 项假 MISS）。
        '混合时只摘掉词缀，真词根留下',
    ),
    (
        'B 把规模上限放到无穷（判据①失效）',
        'family',
        'MAX_ROOT_FAMILY = 1400',
        'MAX_ROOT_FAMILY = 10 ** 9    # （假绿检验：上限失效）',
        '规模超上限 -> 判为非词根',
    ),
    (
        'C 清空词缀表（判据②失效，-ment 又变词根）',
        'family',
        """AFFIX_STEMS = frozenset({
    'hood', 'ment', 'ship', 'som',          # 派生后缀 -hood / -ment / -ship / -some
    'ical', 'ability', 'acioun',            # 派生后缀 -ical / -ability / -ation 的中古拼法
    'iser', 'isen', 'ist',                  # 动词/名词派生后缀
    'trans', 'under', 'counter', 'poly',    # 前缀 trans- / under- / counter- / poly-
})""",
        """AFFIX_STEMS = frozenset()   # （假绿检验：词缀表清空）""",
        '在词缀表里 -> 判为词缀',
    ),
    (
        'D 【反向约束】把真词根 sum 误当词缀（证明「不许一刀切丢前缀」那条断言会红）',
        'family',
        "    'hood', 'ment', 'ship', 'som',          # 派生后缀 -hood / -ment / -ship / -some",
        "    'sum', 'hood', 'ment', 'ship', 'som',   # （假绿检验：把 sum 这一族真词根误丢）",
        "'sum' 不在词缀表里",
    ),
    (
        'E 撤掉 roots_ignored（前端就没法解释词根为什么变少）',
        'family',
        """    return {'word': w, 'roots': usable, 'roots_ignored': ignored,
            'family_kind': family_kind, 'members': members}""",
        """    return {'word': w, 'roots': usable, 'roots_ignored': [],
            'family_kind': family_kind, 'members': members}   # （假绿检验：不报被排除的词根）""",
        'portable 的 roots_ignored 非空且含 abl',
    ),
    (
        'F 前端不接 family_kind / roots_ignored（判定结果到不了界面）',
        'fammod',
        """                    familyKind.value = data.family_kind || 'root';
                    familyIgnored.value = data.roots_ignored || [];
""",
        """                    // （假绿检验：判定结果不落 ref）
""",
        'FAIL familyKind 应为 root',
    ),
    (
        'G 换词时不清判定状态（上一个词的「已排除」跟到下一个词）',
        'fammod',
        """        familyLimit.value = PAGE_SIZE;
        familyKind.value = '';
        familyIgnored.value = [];
    };""",
        """        familyLimit.value = PAGE_SIZE;
    };""",
        'FAIL 换词后 familyKind / familyIgnored 没清干净',
    ),
]


def main():
    # 后端 5 项走 Python 回归；它失败时会打印带 [FAIL] 的行，作为「整套报红」的观测标志
    backend = CHECKS[:5]
    frontend = CHECKS[5:]
    rc1 = run_checks(backend, FILES, 'V11.28 后端（词族判定）',
                     runner=run_py_family_suite, red_marker='[FAIL]')
    rc2 = run_checks(frontend, FILES, 'V11.28 前端（词族界面）',
                     runner=None, red_marker='=== 无头运行时验证：发现问题')
    return 1 if (rc1 or rc2) else 0


if __name__ == '__main__':
    sys.exit(main())
