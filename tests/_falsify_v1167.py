# -*- coding: utf-8 -*-
"""V11.67 假绿检验：判据 6 的**祖先链 / 间接引用**守卫必须真的能红。

背景：V11.64 的 §7.1~§7.5 只查「元素上方 4 行」和「ECDICT 同一行」。
V11.67 补了两种能绕过去的写法，本节证明补的那部分**不是空转**：

  A 远处祖先：闸门挂在 `.def-text` 上方 20 行的容器上（行窗口看不见）
                —— `§7.9 .def-text` 必须红
  B 间接引用：gate 引用的是 `translateButtonLabel`（一个 computed，
                它自己用了 translateMode）—— 名字对不上，字符串搜不到
                —— `§7.9 .def-text` 必须红（证明依赖闭包真的展开了）
  C ECDICT 锚点：`.ecdict-body` 自身的 `v-else-if` 混进闸门
                —— `§7.9 .ecdict-body` 必须红
                （旧守卫 §7.5 也会红，但它红的是另一条消息；用 §7.9 的 marker
                 才能区分「新机制覆盖了 ECDICT」，见铁律 39）

外加一条**反向约束**：
  D 坏源码（A）+ 把 §7.9 的断言条件改成恒真，
    '§7.9 .def-text 的祖先链上有翻译闸门' 必须消失 —— 消息还在 = 红的是别处
    （铁律 34：按「那条消息消失」判，不按整体变绿）。

全部用 `--skip-db` 跑（这几条都不依赖全库扫描，单跑约 2 秒）。
全库扫描（§2~§5）在正向回归里跑，这里只证明「能红」。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1167.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'html': os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html'),
    'guard': os.path.join(ROOT, 'tests', 'check_def_template.py'),
}

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
MSG_DEF = '§7.9 .def-text 的祖先链上有翻译闸门'
MSG_ECD = '§7.9 .ecdict-body 的祖先链上有翻译闸门'

# ---- A：远处祖先（20 行外，§7.3 的 4 行窗口看不见）----
A_OLD = '                                <div v-if="definitionsList.length > 0">\n'
A_BAD = ('                                <div v-if="definitionsList.length > 0'
         ' && !showBilingual">\n')

# ---- B：间接引用（translateButtonLabel 自己 computed 里用了 translateMode）----
B_BAD = ('                                <div v-if="definitionsList.length > 0'
         ' && !translateButtonLabel">\n')

# ---- C：ECDICT 卡片自身挂闸门 ----
C_OLD = '<div v-else-if="ecdictHasContent" class="ecdict-body">'
C_BAD = '<div v-else-if="ecdictHasContent && !showBilingual" class="ecdict-body">'

FORWARD = [
    ('A 远处祖先（行窗口看不见，祖先链要抓）', 'html', A_OLD, A_BAD, MSG_DEF),
    ('B 间接引用（gate 用的是 computed 名）', 'html', A_OLD, B_BAD, MSG_DEF),
    ('C ECDICT 卡片自身挂闸门', 'html', C_OLD, C_BAD, MSG_ECD),
]

# 反向约束：把 §7.9 的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = ("        ok(not hits, '§7.9 .%s 的祖先链上有翻译闸门 %r"
                   " —— off 时这块会消失' % (a, hits[:3]))")
GUARD_RELAX_NEW = ("        ok(True, '§7.9 .%s 的祖先链上有翻译闸门 %r"
                   " —— off 时这块会消失' % (a, hits[:3]))")


def run_guard_fast():
    r = subprocess.run([PY, 'tests/check_def_template.py', '--skip-db'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.67 假绿检验：判据 6 的祖先链 / 间接引用守卫')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫 --skip-db（§7.6~§7.9）',
                          runner=run_guard_fast, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('D 坏源码（A）+ 把 §7.9 断言条件改成恒真', [
            ('html', A_OLD, A_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_DEF)],
        dict(FILES), '守卫 §7.9（反向约束）',
        runner=run_guard_fast)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
