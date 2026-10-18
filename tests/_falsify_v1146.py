# -*- coding: utf-8 -*-
"""V11.46 假绿检验：把「模板表达式」守护的判据逐个改坏，确认断言**真的会红**。

这一版的失败形态最刺眼
----------------------
V11.27 少写一个 `]`，**整站白屏 19 个版本**，而所有机器检查全是绿的 ——
所以「守卫说 PASS」这件事本身没有任何说服力，必须证明它**能被改坏**。

用例怎么分组
------------
· A/B/C：**正向** —— 改坏 `index.html`，守卫必须报红且命中指定消息；
· D/E  ：**反向约束** —— 改坏的不是被测文件，而是**守卫自己的判据**（放宽成恒真），
         此时那条**具体的断言消息必须消失** —— 这才证明「红」来自那条判据本身。

⚠ D/E 各自要配 A/B 的坏源码：判据只在真出问题时才输出消息，不配坏源码就没有消息可消失。

⚠ 改坏形状（规则 27）：只动一个字符（删 `]`）、只换一个词（`collocCorpusLabel` → `Brown`）、
  只多一个 `)` —— 都不许用「让文件语法崩掉」来冒充 HIT。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（V11.46 把 `reverse_checks`
从 `_falsify_v1145.py` 提上来，两版共用一份实现）。

用法：python tests/_falsify_v1146.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

MY_FILES = {
    'page': ROOT + '/frontend/vue_latest/index.html',
    'guard': ROOT + '/tests/check_template_expressions.py',
}

GUARD = 'tests/check_template_expressions.py'

# ---------------------------------------------------------------- 改坏片段

# A：**历史原样** —— 把修复后的 `]` 再删掉（V11.27 的真实事故）
OLD_A = ':class="[\'cz-blank\', { revealed: quizAnswered }]"'
NEW_A = ':class="[\'cz-blank\', { revealed: quizAnswered }"'

# B：语料名写回字面量（V11.42 换语料后这句话就是假的）
OLD_B = '{{ collocCorpusLabel }} {{ (collocStats.corpus_tokens'
NEW_B = 'Brown {{ (collocStats.corpus_tokens'

# C：多一个右括号 —— 形状与 A 不同（不是缺失而是多余），验证扫描器两边都管
OLD_C = '{{ (collocStats.corpus_tokens / 10000).toFixed(0) }} 万词符'
NEW_C = '{{ (collocStats.corpus_tokens / 10000).toFixed(0)) }} 万词符'

# ---------------------------------------------------------------- 守卫判据

# D 反向：§2「不配对必须是 0 处」放宽成恒真
OLD_D = "    check(len(bad) == 0,"
NEW_D = "    check(True,"

# E 反向：§5「模板里不许写死 Brown」放宽成恒真
OLD_E = "    check('Brown {{' not in tpl,"
NEW_E = "    check(True,"


def run_guard():
    r = subprocess.run([PY, GUARD], cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.46 假绿检验（index.html 模板表达式）')
    print('=' * 74)

    print('\n⓪ 基线（干净源码）')
    code, out = run_guard()
    if code != 0:
        print('  !!  干净源码就是红的（退出码 %d），后面的判定没有意义' % code)
        for line in out.splitlines():
            if 'FAIL' in line or line.strip().startswith('·'):
                print('      → ' + line.strip())
        return 1
    ok_line = [l for l in out.splitlines() if l.startswith('PASS')]
    print('  OK  干净源码为绿：%s' % (ok_line[0] if ok_line else '（没有 PASS 行）'))

    print('\n① 正向：改坏 index.html，守卫必须报红且命中指定消息')
    checks = [
        ('A 删掉 cz-blank 的 ]（V11.27 原样）', 'page', OLD_A, NEW_A, '缺少 ]'),
        ('B 语料名写回字面量 Brown', 'page', OLD_B, NEW_B,
         '模板里还在把语料名写死成'),
        ('C 多一个右括号', 'page', OLD_C, NEW_C, '多了一个 )'),
    ]
    problems = run_checks(checks, MY_FILES, 'V11.46', runner=run_guard,
                          red_marker='FAIL')

    print('\n② 反向约束：把守卫判据放宽成恒真，对应消息必须消失')
    reverse = [
        ('D §2「不配对为 0」判据放宽（配 A 的坏源码）',
         [('page', OLD_A, NEW_A), ('guard', OLD_D, NEW_D)],
         '处表达式括号/引号不配对'),
        ('E §5「不许写死 Brown」判据放宽（配 B 的坏源码）',
         [('page', OLD_B, NEW_B), ('guard', OLD_E, NEW_E)],
         '模板里还在把语料名写死成'),
    ]
    problems += reverse_checks(reverse, MY_FILES, 'V11.46', runner=run_guard)

    print('\n' + '=' * 74)
    if problems:
        print('假绿检验有问题：%d 项' % problems)
        return 1
    print('假绿检验 5/5 全 HIT')
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    sys.exit(main())
