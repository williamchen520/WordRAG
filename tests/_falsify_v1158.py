# -*- coding: utf-8 -*-
"""V11.58 假绿检验：【词源】段不能只有 `etymology_text`，结构化词源链要进去。

要证明的事（每条改坏都必须让守卫 §14 变红）：
  A 渲染里不调词源链                        —— 整段消失，AI 又回到只有自由文本；
  B 涉及语言那行画 `→`                       —— language_chain 是**出现顺序去重**
                                                不是年代顺序，画箭头等于断言方向；
  C 把 `language_chain` 叫回「演变脉络」      —— 同一个谎言换个名字；
  D PIE 那行自称「词根」                     —— 78% 的元素其实是词缀形状；
  E 超过上限不报数                            —— 静默截断（铁律 2）；
  F `pie_roots` 缺失时不退回 `pie_root`      —— 只有单字段的那批词丢数据；
  G 标题判据换回 `bool(etym_detail_by_source)`—— 那列 100% 非空 → 空标题回来
                                                （V11.50 的原事故）；
  H 【数据边界】不与标题共用判据              —— 标题与边界分叉（铁律 1）。

外加一条**反向约束**：
  I 坏源码（B：画箭头）+ 删掉守卫 §14.2 那条「不许有方向箭头」的断言，
    那条消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1158.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ai': os.path.join(ROOT, 'web_service', 'ai_helper.py'),
}
GUARD = os.path.join(ROOT, 'tests', 'check_ai_context.py')

# A 的落点是**上一条**：渲染被换成空列表后，正则就配不上那两行 →
# §14.6 的「找不到那两行」先响（G 改的是判据变量，落在「判据不是 chain_lines」）。
MSG_NOCALL = '找不到「先渲染、再用返回值判标题」那两行'
# G 的落点：判据变量换了名字 → 「判的不是 chain_lines」这条先响。
MSG_TITLE = '标题判据判的不是 chain_lines'
MSG_ARROW = '涉及语言那条行里出现了方向箭头'
MSG_LABEL = '标签不是「涉及语言」'
MSG_PIE = 'PIE 那行丢了「重建形式」这个说法'
# ⚠️ 定点用唯一串（铁律 39）：语言 / PIE / 直接来源三条都含「超过上限没报数」，
#    E 改的只是语言那一条 → marker 取更长的 '语言超过上限没报数'（实测唯一）。
MSG_COUNT = '语言超过上限没报数'
MSG_ROOT_FALLBACK = '只有 pie_root（没有 pie_roots）时不认了'
MSG_BOUNDARY = '【数据边界】判的不是 chain_lines'
MSG_SRCNAME = '写死了来源名 etymology_db'

# ⚠️ marker 必须**唯一**（铁律 39）。挑之前先 `grep -c`，见文件末尾的核对注释。

# A：渲染时不调用（但 `chain_lines` 这个名字必须还在 → 否则后面 NameError，
#    守卫是**崩了**不是红了，退出码 1 一条断言没跑 —— 铁律 52）。
CALL_OLD = ("                chain_lines = self._render_etymology_chain("
            "etym_detail_by_source)\n")
CALL_NOOP = ("                chain_lines = []   "
             "# （假绿检验：不调，但名字还在）\n")
# B：涉及语言那行画箭头（把 list 当成年代顺序）
SEP_OLD = ("                        lines.append('  涉及语言：%s%s'\n"
           "                                     % ('、'.join(shown), tail))\n")
SEP_BAD = ("                        lines.append('  涉及语言：%s%s'\n"
           "                                     % (' → '.join(shown), tail))\n")
# C：把「涉及语言」改回「演变脉络」
LABEL_OLD = "                        lines.append('  涉及语言：%s%s'\n"
LABEL_BAD = "                        lines.append('  演变脉络：%s%s'\n"
# D：PIE 那行自称「词根」
PIE_OLD = ("                    lines.append('  PIE 重建形式：%s%s'"
           " % (' / '.join(shown), tail))\n")
PIE_BAD = ("                    lines.append('  PIE 词根：%s%s'"
           " % (' / '.join(shown), tail))\n")
# E：语言超过上限不报数
COUNT_OLD = ("                        tail = ('（另有%d个）' "
             "% (len(parts) - len(shown))\n"
             "                                ) if len(parts) > len(shown) else ''\n")
COUNT_BAD = ("                        tail = ''   "
             "# （假绿检验：超了也不报数）\n")
# F：`pie_roots` 缺失时不退回 `pie_root`
FALLBACK_OLD = ("            if not isinstance(roots, (list, tuple)) or not roots:\n"
                "                one = ed.get('pie_root')\n"
                "                roots = [one] if one else []\n")
FALLBACK_BAD = ("            if not isinstance(roots, (list, tuple)):\n"
                "                roots = []\n"
                "            # （假绿检验：不再退回 pie_root）\n")
# G：标题判据换回「容器非空」（V11.50 的原始事故）
BOOL_OLD = "                if chain_lines:\n"
BOOL_BAD = "                if etym_detail_by_source:\n"
# H：【数据边界】不共用判据
BOUND_OLD = "                                      bool(chain_lines)),\n"
BOUND_BAD = "                                      bool(etym_detail_by_source)),\n"

FORWARD = [
    ('A 渲染里不调词源链（AI 又只剩自由文本）',
     'ai', CALL_OLD, CALL_NOOP, MSG_NOCALL),
    ('B 涉及语言那行画 `→`（language_chain 不是年代顺序）',
     'ai', SEP_OLD, SEP_BAD, MSG_ARROW),
    ('C 把「涉及语言」叫回「演变脉络」',
     'ai', LABEL_OLD, LABEL_BAD, MSG_LABEL),
    ('D PIE 那行自称「词根」（78% 的元素其实是词缀）',
     'ai', PIE_OLD, PIE_BAD, MSG_PIE),
    ('E 超过上限不报数（语言那条静默截断）',
     'ai', COUNT_OLD, COUNT_BAD, MSG_COUNT),
    ('F `pie_roots` 缺失时不退回 `pie_root`',
     'ai', FALLBACK_OLD, FALLBACK_BAD, MSG_ROOT_FALLBACK),
    ('G 标题判据换回 `bool(etym_detail_by_source)`（V11.50 空标题事故）',
     'ai', BOOL_OLD, BOOL_BAD, MSG_TITLE),
    ('H 【数据边界】不与标题共用判据',
     'ai', BOUND_OLD, BOUND_BAD, MSG_BOUNDARY),
]

MSG_ARROW_ASSERT = '涉及语言那条行里出现了方向箭头'
# 反向约束：坏源码（B）+ 删掉守卫 §14.2 那条「不许有箭头」的断言。
# ⚠️ 被删的片段必须与守卫**现在**的形状逐字一致。
GUARD_RELAX = (
    "    check('→' not in joined and '->' not in joined and '›' not in joined,\n"
    "          '涉及语言那条行里出现了方向箭头 —— language_chain 不是年代顺序，'\n"
    "          '画箭头等于断言演变方向：%r' % (joined,))\n")
GUARD_RELAX_NEW = "    pass  # （假绿检验：故意放宽这条判据）\n"


def run_ai_guard():
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.58 假绿检验：【词源】的结构化词源链要进 prompt')
    print('=' * 74)

    # ⚠️ red_marker 要给准（铁律 48）：check_ai_context 的失败标志是 '失败 '。
    problems = run_checks(FORWARD, FILES, 'check_ai_context',
                          runner=run_ai_guard, red_marker='失败 ')

    print()
    problems += reverse_checks(
        [('I 坏源码（B：画箭头）+ 删掉守卫 §14.2 那条「不许有方向箭头」断言', [
            ('ai', SEP_OLD, SEP_BAD),
            ('guard', GUARD_RELAX, GUARD_RELAX_NEW),
        ], MSG_ARROW_ASSERT)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
