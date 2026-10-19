# -*- coding: utf-8 -*-
"""V11.64 假绿检验：受控翻译第 ② 层（释义模板）必须真的挡住 MT、必须真的不误伤。

要证明的事（每条改坏都必须让对应守卫变红）：

  A 删掉 `plural` 规则（占模板 37%，最容易被误删）   —— §1.2 必须红（规则集与期望不一致）
  B 把 `a surname from` 的框写成 `a surname`（短框遮蔽长框）
                                                    —— §1.9 必须红（顺序有遮蔽）
  C 译文里把尾部小写化（`Pie` → `pie`）              —— §1b 必须红（尾部必须原样）
  D 受控层短路（等价于「MT 先行」）                  —— §6.5 必须红（模板句调了 MT）
  E 没命中时兜底返回一句假译文（自由文本被吞）        —— §4.1 必须红（误伤 = 错译）

外加一条**反向约束**：
  F 坏源码（D）+ 把 §6.5 那条断言的条件改成恒真，
    '模板句居然调了 MT' 必须消失 —— 消息还在 = 红的是别处
    （铁律 34：按「那条消息消失」判，不按整体变绿）。

跑法分两种（全库扫描 2 分钟一趟，假绿检验不能每项都扫）：
  · A/B/C/D 用 `--skip-db`（§1/§1b/§6/§7 仍然生效，够抓这几处）；
  · E 必须查库（反向约束的对象就是**真实自由文本**），用 `--limit 200000` 抽样，
    抽 20 万行里自由文本仍有 ~20 万条，够用。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1164.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'tpl': os.path.join(ROOT, 'web_service', 'def_template.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'guard': os.path.join(ROOT, 'tests', 'check_def_template.py'),
}

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
MSG_RULE_SET = '§1.2 规则集与期望不一致'
MSG_SHADOW = '§1.9 规则顺序有遮蔽'
MSG_TAIL_CASE = "应为 'Pie 的复数'"
MSG_MT_CALLED = '§6.5 模板句居然调了 MT'
MSG_FREE = '§4.1 自由文本被当成模板'

# ---- A：删掉 plural 规则 ----
A_OLD = """    {'id': 'plural', 'kind': 'of',
     'pattern': 'plural of', 'zh': '{tail} 的复数'},
"""
A_BAD = """    # （假绿检验：故意删掉 plural 规则）
"""

# ---- B：短框写成和长框一样的框（遮蔽） ----
B_OLD = """     'pattern': 'a surname from', 'zh': '源自{lang}的姓氏'},
"""
B_BAD = """     'pattern': 'a surname', 'zh': '源自{lang}的姓氏'},
"""

# ---- C：尾部小写化 ----
C_OLD = "        return {'zh': prefix + rule['zh'].format(tail=tail), 'rule': rule['id'], 'tail': tail}\n"
C_BAD = ("        return {'zh': prefix + rule['zh'].format(tail=tail.lower()), "
         "'rule': rule['id'], 'tail': tail}\n")

# ---- D：受控层短路（MT 先行） ----
D_OLD = ("    if str(source_lang).lower().startswith('en') and "
         "str(target_lang).lower().startswith('zh'):\n")
D_BAD = "    if False:  # 假绿检验：受控层被短路（等价于 MT 先行）\n"

# ---- E：没命中时兜底返回假译文 ----
E_OLD = """        return {'zh': prefix + rule['zh'].format(tail=tail), 'rule': rule['id'], 'tail': tail}
    return None


def render_zh(text):"""
E_BAD = """        return {'zh': prefix + rule['zh'].format(tail=tail), 'rule': rule['id'], 'tail': tail}
    return {'zh': '兜底译文', 'rule': 'plural', 'tail': ''}


def render_zh(text):"""

FORWARD_FAST = [
    ('A 删掉 plural 规则', 'tpl', A_OLD, A_BAD, MSG_RULE_SET),
    ('B 短框遮蔽长框（a surname from → a surname）', 'tpl', B_OLD, B_BAD, MSG_SHADOW),
    ('C 译文里把尾部小写化', 'tpl', C_OLD, C_BAD, MSG_TAIL_CASE),
    ('D 受控层短路（等价于 MT 先行）', 'api', D_OLD, D_BAD, MSG_MT_CALLED),
]

FORWARD_DB = [
    ('E 没命中时兜底返回假译文（自由文本被吞）', 'tpl', E_OLD, E_BAD, MSG_FREE),
]

# 反向约束：把 §6.5 那条断言的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = "        ok(calls['n'] == 0, '§6.5 模板句居然调了 MT %d 次' % calls['n'])\n"
GUARD_RELAX_NEW = "        ok(True, '§6.5 模板句居然调了 MT %d 次' % calls['n'])\n"


def run_guard_fast():
    r = subprocess.run([PY, 'tests/check_def_template.py', '--skip-db'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def run_guard_sample():
    r = subprocess.run([PY, 'tests/check_def_template.py', '--limit', '200000'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.64 假绿检验：释义模板层（受控翻译第 ② 层）')
    print('=' * 74)

    problems = run_checks(FORWARD_FAST, FILES, '守卫 §1/§1b/§6（--skip-db）',
                          runner=run_guard_fast, red_marker='FAIL ')
    print()
    problems += run_checks(FORWARD_DB, FILES, '守卫 §4（--limit 200000）',
                           runner=run_guard_sample, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('F 坏源码（D）+ 把 §6.5 断言条件改成恒真', [
            ('api', D_OLD, D_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_MT_CALLED)],
        dict(FILES), '守卫 §6.5（反向约束）',
        runner=run_guard_fast)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
