# -*- coding: utf-8 -*-
"""V11.49 假绿检验：AI 上下文接入 6 个小库 + 词族库。

要证明的事（缺一条，`check_ai_context.py` 那 146 条断言就只是打印）：
  A 接线会红     —— 摘掉 `web_api` 里传给 AIHelper 的 extra_db，
                    「AI 又退回只连主库」这件事必须被抓到（这正是 V11.49 要修的病）；
  B 开关会红     —— 让 `extra_source_enabled()` 无视 `off`，
                    「接口关了、AI 还在用」的静默不一致必须被抓到；
  C 报数会红     —— 把 `_note()` 改成恒返回空串，截断处立刻变成静默隐藏（铁律 2）；
  D 上限会红     —— 把搭配上限 6 放大到 999，§4 那条「共 20 条，显示前 6 条」必须消失；
  E 空标题会红   —— 让渲染层无条件打标题，§3「标题下面没有内容行」必须报出来
                    （主库「词素切分」22.5% 空标题就是这么漏的）；
  F 缺失边界会红 —— 摘掉【补充数据边界】，AI 就不知道哪些源没数据；
  G 情感五态会红 —— 删掉 objective 分支，「收录但全为 0」会被说成「中性」。

外加一条**反向约束**：坏源码 + 把对应判据放宽，那条具体消息必须消失。
消息还在 = 红的是别处，这条判据本来就是空转的。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1149.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ai': os.path.join(ROOT, 'web_service', 'ai_helper.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
}
GUARD = os.path.join(ROOT, 'tests', 'check_ai_context.py')

MSG_WIRED = 'web_api.py 没有把 extra_db 传给 AIHelper'
MSG_OFF = 'extra_db 把'
MSG_NOTE = '的搭配被截断了却没报数'
MSG_CAP = '共 20 条，显示前 6 条'
MSG_EMPTYHDR = '标题下面没有内容行'
MSG_BOUNDARY = 'prompt 里却没有【补充数据边界】'
MSG_OBJECTIVE = '必须写明「不是中性，是未标注」'

FORWARD = [
    (
        'A 摘掉传给 AIHelper 的 extra_db（AI 又退回只连主库）',
        'api',
        "            extra_db=EXTRA_DB_FOR_AI,      # V11.49：6 个小库 + 词族库\n",
        "            # （假绿检验：故意不传 extra_db）\n",
        MSG_WIRED,
    ),
    (
        'B 让 extra_source_enabled 无视 off（接口关了、AI 还在用）',
        'ai',
        "        if key in self.extra_db and self.extra_path(key) is None:\n"
        "            return False\n",
        "        # （假绿检验：故意无视关闭开关）\n",
        MSG_OFF,
    ),
    (
        'C 报数恒返回空串（截断又变成静默隐藏）',
        'ai',
        "                if total is not None and int(total) > int(shown):\n"
        "                    return f\"（共 {int(total)} 条，显示前 {int(shown)} 条）\"\n",
        "                if False:\n"
        "                    return ''\n",
        MSG_NOTE,
    ),
    (
        'D 搭配上限 6 放大到 999（上限失效）',
        'ai',
        "    'colloc': {'content': 6, 'function': 4},\n",
        "    'colloc': {'content': 999, 'function': 999},\n",
        MSG_CAP,
    ),
    (
        'E 无条件打印来源标题（空数据也会挂个空标题）',
        'ai',
        "            if block:\n"
        "                lines.append('【%s】' % EXTRA_SOURCE_LABEL[key])\n"
        "                lines.extend('  ' + b for b in block)\n",
        "            lines.append('【%s】' % EXTRA_SOURCE_LABEL[key])\n"
        "            if block:\n"
        "                lines.extend('  ' + b for b in block)\n",
        MSG_EMPTYHDR,
    ),
    (
        'F 摘掉【补充数据边界】（AI 不知道哪些源没数据）',
        'ai',
        "                    if extra_missing:\n",
        "                    if False:\n",
        MSG_BOUNDARY,
    ),
    (
        'G 删掉 objective 分支（「收录但全为 0」会被说成中性）',
        'ai',
        "                elif data.get('reason') == 'objective':\n"
        "                    block.append('情感倾向：该词在 SentiWordNet 中收录，'\n"
        "                                 '但所有义项极性均为 0（这不是「中性」，是「未标注」）')\n",
        "                elif False:\n"
        "                    block.append('（假绿检验：故意删掉 objective 分支）')\n",
        MSG_OBJECTIVE,
    ),
]


def run_ai_guard():
    """跑 AI 上下文守卫（本版唯一需要覆盖的回归）。"""
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.49 假绿检验：AI 上下文接入 7 个补充库（接线 / 报数 / 五态）')
    print('=' * 74)

    problems = 0
    problems += run_checks(FORWARD, FILES, 'check_ai_context', runner=run_ai_guard)

    print()
    problems += reverse_checks(
        [('H 坏源码（无视 off）+ 把「关掉必须生效」那条判据放宽', [
            ('ai',
             "        if key in self.extra_db and self.extra_path(key) is None:\n"
             "            return False\n",
             "        # （假绿检验：故意无视关闭开关）\n"),
            ('guard',
             "        check(not off.extra_source_enabled(k),\n"
             "              f'extra_db 把 {k} 关掉了，extra_source_enabled() 仍返回 True')\n",
             "        if False:\n"
             "            check(False, 'unreachable')\n"),
        ], MSG_OFF)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
