# -*- coding: utf-8 -*-
"""V11.55 假绿检验：【词素切分】不许有英文释义 form（agent-noun suffix 剔出去）。

要证明的事（每条改坏都必须让守卫变红）：
  A 判据恒 False（不剔释义了）      —— `agent-noun suffix` 原样进 prompt；
  B 删掉「含 `*` 就不算释义」        —— PIE 重建形式 `*pel- (fold)` 被连坐；
  C 删掉「token 像词缀就不算释义」   —— 逗号串真词素 `-āx, -ācis` 被连坐；
  D 删掉「没空白就不算释义」的前置   —— 单 token 词素 `ine-pro` 被连坐；
  E 判据退化成「含空白就剔」         —— 一刀切，连坐 876 条真词素
                                      （这是测量 C-2 实测否掉的那条候选 B）；
  F 渲染前不调 `_is_gloss_morph_form` —— 判据与渲染分叉（铁律 1）；
  G 剔完不把 source 标 silent        —— 整源只剩释义时详情行还挂着
                                      （`切分=…` 是换个写法的同一句废话）；
  H 删掉总纲第 9 条里「英文释义」那句 —— AI 会去解释它。

外加一条**反向约束**：
  I 坏源码（A：不剔释义）+ 把守卫 §11.0 那条断言删掉，
    消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1155.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ai': os.path.join(ROOT, 'web_service', 'ai_helper.py'),
    # DEBT-004：「词素书写形式」判据的实现搬到 morph_shape.py 了（显示层也用同一份）
    'morph': os.path.join(ROOT, 'web_service', 'morph_shape.py'),
}
GUARD = os.path.join(ROOT, 'tests', 'check_ai_context.py')

MSG_ISGLOSS = '英文释义没被判出来'
MSG_NOTGLOSS = '真词素被当成英文释义剔掉了'
MSG_SILENT = '只剩英文释义的 source 还在出词素行/详情行'
MSG_WIRED = '渲染前没调 _is_gloss_morph_form'
MSG_RULE9 = '第 9 条没跟 AI 讲清「英文说明文字不是词素」'

# —— 改坏的目标（每处都必须**唯一**，否则改的不是那一处）
# ⚠️ 2026-10-19 V11.56 把「token 像词缀」这条形态判据抽成了共享的
#    `_is_morpheme_shape`，下面的字面片段**必须跟着源码更新** ——
#    钉字面写法在代码换形状时会失效（铁律 51），而失效的表现是
#    「预检未通过」而不是「假绿」，所以这里改完要立刻重跑本脚本确认 8/8。
GLOSS_BODY = ("    s = '' if form is None else str(form)\n"
              "    if ' ' not in s and '\\t' not in s:\n"
              "        return False\n"
              "    if '*' in s:\n"
              "        return False\n"
              "    for tok in s.replace(',', ' ').split():\n"
              "        # V11.56：这条形态判据抽成了 `is_affix_shape`，不许在这里再写一遍。\n"
              "        if is_affix_shape(tok):\n"
              "            return False\n"
              "    return True\n")
# A：判据恒 False
GLOSS_FALSE = ("    s = '' if form is None else str(form)\n"
               "    return False\n")
# B：删掉「含 `*` 就不算释义」
STAR_OLD = ("    if '*' in s:\n        return False\n")
# C：删掉「token 像词缀就不算释义」
TOK_OLD = ("    for tok in s.replace(',', ' ').split():\n"
           "        # V11.56：这条形态判据抽成了 `is_affix_shape`，不许在这里再写一遍。\n"
           "        if is_affix_shape(tok):\n"
           "            return False\n")
# D：删掉「没空白就不算释义」的前置判断
BLANK_OLD = ("    if ' ' not in s and '\\t' not in s:\n"
             "        return False\n")
# E：退化成「含空白就剔」（B + C 一起删）
GLOSS_BLANK = ("    s = '' if form is None else str(form)\n"
               "    if ' ' not in s and '\\t' not in s:\n"
               "        return False\n"
               "    return True\n")
# F：渲染前不调判据
CALL_OLD = ("                if AIHelper._is_gloss_morph_form(stripped):\n"
            "                    continue\n")
# G：剔完不标 silent
SILENT_OLD = ("            if not forms:\n"
              "                silent.add(m_src)\n"
              "                continue\n")
SILENT_BAD = ("            if not forms:\n"
              "                continue\n")
# H：总纲第 9 条里「英文释义」那句
RULE9_OLD = ("   · 英文释义 —— 整串是英文说明文字而不是一个词形\n"
             "     （`agent-noun suffix`、`third-person singular`、`110-year old`）；\n")

FORWARD = [
    ('A 判据恒 False（agent-noun suffix 原样进 prompt）',
     'morph', GLOSS_BODY, GLOSS_FALSE, MSG_ISGLOSS),
    ('B 删掉「含 `*` 就不算释义」（PIE 重建 *pel- (fold) 被连坐）',
     'morph', STAR_OLD, '', MSG_NOTGLOSS),
    ('C 删掉「token 像词缀就不算释义」（逗号串 -āx, -ācis 被连坐）',
     'morph', TOK_OLD, '', MSG_NOTGLOSS),
    ('D 删掉「没空白就不算释义」的前置（单 token ine-pro 被连坐）',
     'morph', BLANK_OLD, '', MSG_NOTGLOSS),
    ('E 判据退化成「含空白就剔」（一刀切，连坐 876 条真词素）',
     'morph', GLOSS_BODY, GLOSS_BLANK, MSG_NOTGLOSS),
    ('F 渲染前不调 _is_gloss_morph_form（判据与渲染分叉）',
     'ai', CALL_OLD, '', MSG_WIRED),
    ('G 剔完不把 source 标 silent（只剩释义时详情行还挂着）',
     'ai', SILENT_OLD, SILENT_BAD, MSG_SILENT),
    ('H 删掉总纲第 9 条里「英文释义」那句（AI 会去解释它）',
     'ai', RULE9_OLD, '', MSG_RULE9),
]

# 反向约束：坏源码 + 删掉**产生那条消息**的断言 → 消息必须消失。
GUARD_RELAX = (
    "    for raw in ('agent-noun suffix', 'descriptor-form nominal suffix',\n"
    "                'third-person singular', 'verb-forming suffix',\n"
    "                'adjective-forming suffix', 'abstract noun-forming suffix',\n"
    "                '110-year old', '2-step garage', 'a curling-iron',\n"
    "                'from bed-related origins', 'from sacrifice-referent origins',\n"
    "                'probably from bottom-referent origins', '12 ce', '570 bce',\n"
    "                'β-adrenoceptor antagonist', 'common business-oriented language',\n"
    "                'active matrix organic light-emitting diode',\n"
    "                'object-source lighting', 'albert-lászló barabási',\n"
    "                'half-digested stomach contents; faeces; manure',\n"
    "                'the mating call of a tokay gecko (fuck-you gecko)',\n"
    "                'left (-hand) path; left-handed attainment'):\n"
    "        check(gloss(raw), '英文释义没被判出来：%r' % (raw,))\n")


def run_ai_guard():
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.55 假绿检验：【词素切分】不许有英文释义 form'
          '（agent-noun suffix、110-year old 剔出去）')
    print('=' * 74)

    problems = 0
    # ⚠️ red_marker 要给准：默认值是「无头 harness 报红」那串字，跑守卫时它永远
    #    不出现，打印出来的「整体报红」就恒为 False —— 那一列看着像在观测，
    #    其实一直是假数字（跟「守卫不许空转判绿」是同一件事）。
    problems += run_checks(FORWARD, FILES, 'check_ai_context',
                           runner=run_ai_guard, red_marker='失败 ')

    print()
    problems += reverse_checks(
        [('I 坏源码（A：不剔释义）+ 删掉守卫 §11.0 那条断言', [
            ('morph', GLOSS_BODY, GLOSS_FALSE),
            ('guard', GUARD_RELAX, "    # （假绿检验：故意放宽这条判据）\n"),
        ], MSG_ISGLOSS)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
