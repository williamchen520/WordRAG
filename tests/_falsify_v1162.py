# -*- coding: utf-8 -*-
"""V11.62 假绿检验：词条详情「不该下发的字段必须真的不下发」。

要证明的事（每条改坏都必须让 `check_word_payload.py` 变红）：

  A 把 `etymology_detail` 加回 `metadata`      —— §1.1 必须红（白传复活）；
  B 删掉 `metadata['cognates']`                —— §2.1 必须红（证明「该在的必须在」不是空话）；
  C 前端加一处 `etymology_detail` 引用          —— §3.1 必须红（引用 = 字段得恢复）。

外加一条**反向约束**：
  D 坏源码（A）+ 删掉守卫 §1.1 那条断言，消息必须消失 ——
    消息还在 = 红的是别处（铁律 34：按「那条消息消失」判，不按整体变绿）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1162.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    # P2：`query_word_metadata` 已迁至 query_layer 的 query_graph.py（A/B 两个变异都打在它身上）
    'api': os.path.join(ROOT, 'web_service', 'query_graph.py'),
    'fe': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js'),
}
GUARD = os.path.join(ROOT, 'tests', 'check_word_payload.py')

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
MSG_DETAIL = '仍在 sources 里下发 etymology_detail'
MSG_COGNATES = '少了字段 cognates'
MSG_FE = '前端引用了 etymology_detail'

# ---- A：把 etymology_detail 加回去 ----
# 锚点带上前一行，保证唯一；末尾不加 `#` 注释（铁律 52 的反面教材：注释吃掉括号）
A_OLD = "            'etymology_text': row['etymology_text'] or '',\n"
A_BAD = (A_OLD +
         "            'etymology_detail': json.loads(row['etymology_detail']) "
         "if row['etymology_detail'] else {},\n")

# ---- B：删掉一个该在的字段（`cognates` 在 web_api 里没有下游使用 → 删掉不会崩）----
B_OLD = "            'cognates': json.loads(row['cognates']) if row['cognates'] else [],\n"
B_BAD = ""

# ---- C：前端加一处引用（用文件头注释当锚点，稳定）----
C_OLD = " * 集成 Cytoscape.js 知识图谱可视化\n"
C_BAD = " * 集成 Cytoscape.js 知识图谱可视化（假绿检验：etymology_detail）\n"

FORWARD = [
    ('A 把 `etymology_detail` 加回响应（白传复活）', 'api', A_OLD, A_BAD, MSG_DETAIL),
    ('B 删掉 `metadata["cognates"]`（该在的字段少了）', 'api', B_OLD, B_BAD, MSG_COGNATES),
    ('C 前端加一处 `etymology_detail` 引用', 'fe', C_OLD, C_BAD, MSG_FE),
]

# 反向约束：坏源码（A）+ 删掉守卫 §1.1 那条断言。
# ⚠️ 被删的片段必须与守卫现在的形状逐字节一致；删完循环体里还剩 `has = ...`，不会变空块。
GUARD_RELAX = ("        ok(not has, '§1.1 %s 仍在 sources 里下发 etymology_detail（%s）' % (w, has))\n")
GUARD_RELAX_NEW = "        pass  # （假绿检验：故意放宽这条判据）\n"


def run_guard():
    r = subprocess.run([PY, 'tests/check_word_payload.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.62 假绿检验：不该下发的字段必须真的不下发')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, 'check_word_payload',
                          runner=run_guard, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('D 坏源码（A）+ 删掉守卫 §1.1 那条断言', [
            ('api', A_OLD, A_BAD),
            ('guard', GUARD_RELAX, GUARD_RELAX_NEW),
        ], MSG_DETAIL)],
        dict(FILES, guard=GUARD), 'check_word_payload（反向约束）',
        runner=run_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
