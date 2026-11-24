# -*- coding: utf-8 -*-
"""V11.56 假绿检验：【词素切分】不许有逗号串 form（`-āx, -ācis` → `-āx/-ācis`）。

要证明的事（每条改坏都必须让守卫变红）：
  A 判据退化成恒等（不切成员）        —— `-āx, -ācis` 原样进 prompt；
  B 归一成 ` + `（拆成多条）          —— 谎报组合关系，AI 会讲成「由两者相加构成」；
  C 只留第一个成员                    —— 丢真数据（铁律 2：能标就不删）；
  D 丢掉「只留像词素的成员」这条筛选   —— `bio-, life` 会保留成 `bio-/life`，
                                        英文释义照样混在词素行里；
  E 一个成员都不剩时不标 silent       —— 只剩语言码时详情行还挂着
                                        （`切分=…` 是换个写法的同一句废话）；
  F 渲染前不调 `_normalize_morph_variants` —— 判据与渲染分叉（铁律 1）；
  G 删掉总纲第 9 条里「`/` 是异体」那句 —— AI 会把 `-āx/-ācis` 当成两个成分；
  H 把共享形态判据抄一份写死在拆成员处 —— 「一份实现」被拆成两份（铁律 1），
                                        且 12.5 那条专门盯它。

外加一条**反向约束**：
  I 坏源码（A：不切成员）+ 把守卫 §12.0 那条断言删掉，
    消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1156.py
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

MSG_NOTNORM = 'F1 逗号串没被正确归一'
MSG_JOIN = 'F1 逗号串渲染错了'
MSG_FEW = 'F1 归一后成员少了'
MSG_GLOSS = 'F2 词缀+释义没剥干净'
MSG_SILENT = '只剩语言码的 source 还在出词素行/详情行'
MSG_WIRED = '渲染前没调 _normalize_morph_variants'
MSG_RULE9 = '第 9 条没跟 AI 讲清'
MSG_SHARED = '_normalize_morph_variants 没走共享的 _is_morpheme_shape'

# —— 改坏的目标（每处都必须**唯一**，否则改的不是那一处）
# `keep` 那一段：挑成员 + 归一
KEEP_OLD = ("    keep = [p for p in parts if is_morpheme_shape(p)]\n"
            "    if not keep:\n"
            "        return None\n"
            "    return '/'.join(keep)\n")
# A：恒等返回（逗号串原样进 prompt）
KEEP_IDENTITY = "    return s\n"
# B：归一成 ` + `（谎报组合关系）
KEEP_PLUS = ("    keep = [p for p in parts if is_morpheme_shape(p)]\n"
             "    if not keep:\n"
             "        return None\n"
             "    return ' + '.join(keep)\n")
# C：只留第一个成员（丢真数据）
KEEP_FIRST = ("    keep = [p for p in parts if is_morpheme_shape(p)]\n"
              "    if not keep:\n"
              "        return None\n"
              "    return keep[0]\n")
# D：丢掉「只留像词素的成员」这条筛选
KEEP_ALL = ("    if not parts:\n"
            "        return None\n"
            "    return '/'.join(parts)\n")
# H：把共享判据抄一份写死（一份实现被拆成两份）
KEEP_INLINED = ("    keep = [p for p in parts\n"
                "            if p.startswith('-') or p.endswith('-') or '*' in p]\n"
                "    if not keep:\n"
                "        return None\n"
                "    return '/'.join(keep)\n")
# F：渲染前不调判据
CALL_OLD = ("                norm = AIHelper._normalize_morph_variants(stripped)\n"
            "                if norm is None:\n"
            "                    continue\n"
            "                forms.append(norm)\n")
# E：一个成员都不剩时不标 silent
SILENT_OLD = ("            if not forms:\n"
              "                silent.add(m_src)\n"
              "                continue\n")
SILENT_BAD = ("            if not forms:\n"
              "                continue\n")
# G：总纲第 9 条里「`/` 是异体」那句
RULE9_OLD = ("   段内一格若出现 `/`（如 `-āx/-ācis`、`-ize/-ise`），那是**同一个词素的几个异体写法**，\n"
             "   不是两个成分相加 —— 只有 ` + ` 才表示「由这几个成分构成」。\n")

FORWARD = [
    ('A 判据退化成恒等（`-āx, -ācis` 原样进 prompt）',
     'morph', KEEP_OLD, KEEP_IDENTITY, MSG_NOTNORM),
    ('B 归一成 ` + `（拆成多条，谎报组合关系）',
     'morph', KEEP_OLD, KEEP_PLUS, MSG_JOIN),
    ('C 只留第一个成员（丢真数据）',
     'morph', KEEP_OLD, KEEP_FIRST, MSG_FEW),
    ('D 丢掉「只留像词素的成员」（`bio-, life` → `bio-/life`）',
     'morph', KEEP_OLD, KEEP_ALL, MSG_GLOSS),
    ('E 一个成员都不剩时不标 silent（只剩语言码时详情行还挂着）',
     'ai', SILENT_OLD, SILENT_BAD, MSG_SILENT),
    ('F 渲染前不调 _normalize_morph_variants（判据与渲染分叉）',
     'ai', CALL_OLD, '', MSG_WIRED),
    ('G 删掉总纲第 9 条里「`/` 是异体」那句（AI 会当成两个成分）',
     'ai', RULE9_OLD, '', MSG_RULE9),
    ('H 把共享形态判据抄一份写死在拆成员处（一份实现被拆成两份）',
     'morph', KEEP_OLD, KEEP_INLINED, MSG_SHARED),
]

# 反向约束：坏源码 + 删掉**产生那条消息**的断言 → 消息必须消失。
# ⚠️ marker 必须是那条断言特有的串（铁律 39）：'F1 逗号串没被正确归一'
#    在守卫源码里只出现一次（已 grep 确认）。
GUARD_RELAX = (
    "    for raw, want in f1.items():\n"
    "        got = norm(raw)\n"
    "        check(got == want, 'F1 逗号串没被正确归一：%r → %r（要 %r）' % (raw, got, want))\n")


def run_ai_guard():
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.56 假绿检验：【词素切分】不许有逗号串 form'
          '（`-āx, -ācis` → `-āx/-ācis`）')
    print('=' * 74)

    problems = 0
    # ⚠️ red_marker 要给准：默认值是「无头 harness 报红」那串字，跑守卫时它永远
    #    不出现，打印出来的「整体报红」就恒为 False —— 那一列看着像在观测，
    #    其实一直是假数字（铁律 48）。check_ai_context 的失败标志是 '失败 '。
    problems += run_checks(FORWARD, FILES, 'check_ai_context',
                           runner=run_ai_guard, red_marker='失败 ')

    print()
    problems += reverse_checks(
        [('I 坏源码（A：不切成员）+ 删掉守卫 §12.0 那条断言', [
            ('morph', KEEP_OLD, KEEP_IDENTITY),
            ('guard', GUARD_RELAX, "    # （假绿检验：故意放宽这条判据）\n"),
        ], MSG_NOTNORM)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
