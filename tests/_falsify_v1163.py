# -*- coding: utf-8 -*-
"""V11.63 假绿检验：翻译三态必须真的门住请求、词性中文必须真的来自后端。

要证明的事（每条改坏都必须让对应守卫变红）：

  前端（tests/verify_frontend_headless.js 第 32 节）
  A handleSearch 里把闸门换回裸的 `translateDetailContent()`  —— 32.0 必须红
    （换词会绕开闸门；这正是 V11.3 ～ V11.62 的老形状）
  B 按需模式下点「翻译本词」不翻译（`if (false)`）             —— 32.1 必须红
  C 「关」模式点按钮后仍留在 off（不切回 ondemand）            —— 32.3 必须红

  后端（tests/check_word_payload.py 第 5 节）
  D `pos_labels` 改成直接把英文码当标签（[p for p in ...]）     —— §5.4 必须红

外加一条**反向约束**：
  E 坏源码（B）+ 删掉 §32.1 那条断言，'点「翻译本词」应翻 4 条' 必须消失 ——
    消息还在 = 红的是别处（铁律 34：按「那条消息消失」判，不按整体变绿）。
    这里用的是 `if (false)` 而不是删整段：删整段会让 `else if` 悬空（铁律 52 的坑）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1163.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

NODE = os.environ.get('NODE_BIN') or 'node'

FILES = {
    'fe': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js'),
    # V11.121 后：翻译三态从 app.js 拆到 translation-module.js
    'tm': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'translation-module.js'),
    # P2：`query_word_metadata` 已迁至 query_layer 的 query_graph.py
    'api': os.path.join(ROOT, 'web_service', 'query_graph.py'),
    'hl': os.path.join(ROOT, 'tests', 'verify_frontend_headless.js'),
}
PAYLOAD_GUARD = os.path.join(ROOT, 'tests', 'check_word_payload.py')

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
# ⚠️ A 这一改坏会让 §32.0 的**第二条**分支先命中（源码里出现了裸调用），
#    不是第一条「没挂上」。marker 必须写实际会打出来的那句（铁律 39）。
MSG_GATE = '仍有裸的 translateDetailContent()'
MSG_CLICK = '点「翻译本词」应翻 4 条'
MSG_OFF = '关闭模式点按钮后应切到 ondemand'
MSG_POS = '与 pos_label() 算出的'

# ---- A：闸门换回裸调用（老形状）。handleSearch 仍在 app.js，经 ctx 调 applyTranslateModeOnWordLoad ----
A_OLD = "                    ctx.applyTranslateModeOnWordLoad();\n"
A_BAD = "                    ctx.translateDetailContent();\n"

# ---- B：按需模式下点了也不翻（在 translation-module.js 的 onTranslateButton） ----
B_OLD = "        if (zhRequestedForWord.value) translateDetailContent();\n"
B_BAD = "        if (false) translateDetailContent();\n"

# ---- C：「关」模式不切回 ondemand（在 translation-module.js 的 onTranslateButton） ----
C_OLD = "            translateMode.value = 'ondemand';\n"
C_BAD = "            translateMode.value = 'off';\n"

# ---- D：把中文标签替换成英文码（视同「前端自己猜」/ 映射没生效） ----
D_OLD = "    result['merged']['pos_labels'] = [pos_label(p) for p in result['merged']['pos_list']]\n"
D_BAD = "    result['merged']['pos_labels'] = [p for p in result['merged']['pos_list']]\n"

FORWARD_FE = [
    ('A handleSearch 里换回裸的 translateDetailContent()（绕开闸门）', 'fe', A_OLD, A_BAD, MSG_GATE),
    ('B 按需模式点「翻译本词」不翻译', 'tm', B_OLD, B_BAD, MSG_CLICK),
    ('C 「关」模式点按钮后不切回 ondemand', 'tm', C_OLD, C_BAD, MSG_OFF),
]

FORWARD_API = [
    ('D pos_labels 直接把英文码当标签', 'api', D_OLD, D_BAD, MSG_POS),
]

# 反向约束：B + 把 §32.1 那条断言的入口条件关掉（`if (false)`，不删整段）。
GUARD_RELAX = "        if (first !== 4) {\n"
GUARD_RELAX_NEW = "        if (false) {\n"


def run_headless():
    r = subprocess.run([NODE, 'tests/verify_frontend_headless.js'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def run_payload():
    r = subprocess.run([PY, 'tests/check_word_payload.py'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.63 假绿检验：三态闸门 + 词性中文')
    print('=' * 74)

    problems = run_checks(FORWARD_FE, FILES, '第 32 节（翻译三态）',
                          runner=run_headless, red_marker='=== 无头运行时验证：发现问题')
    print()
    problems += run_checks(FORWARD_API, FILES, '载荷守卫 §5（词性中文）',
                           runner=run_payload, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('E 坏源码（B）+ 删掉 §32.1 那条断言', [
            ('tm', B_OLD, B_BAD),
            ('hl', GUARD_RELAX, GUARD_RELAX_NEW),
        ], MSG_CLICK)],
        dict(FILES), '第 32 节（反向约束）',
        runner=run_headless)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
