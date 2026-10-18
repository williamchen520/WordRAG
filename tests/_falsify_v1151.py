# -*- coding: utf-8 -*-
"""V11.51 假绿检验：【词素切分】段只认真词素，kaikki 的屈折形式不许混进来。

要证明的事（每条改坏都必须让守卫变红）：
  A 判别式里删掉 type 检查   —— kaikki 的 81 行屈折形式全部回来，
                               `three → free/t'ree/thre` 又被当成词素；
  B 判别式倒过来             —— 只留假词素，真词素（root/prefix/suffix）全丢；
  C 渲染跳过整个 morphemes 循环 —— 有真词素的词也整段消失；
  D 清单里塞进 'stem'        —— 「不在清单里就剔除」这条反向约束失效；
  E 清单缩成只有 'root'      —— suffix / prefix 类型的词素被静默吞掉；
  F form 空串也照渲染        —— 凭空的词素混进 prompt；
  G 删掉总纲第 9 条           —— 剔掉的东西没跟 AI 报备（隐藏必须报数）；
  H 第 9 条删掉 ECDICT 指引  —— AI 被问屈折变化时会直接答「数据库中没有」。

外加一条**反向约束**：
  I 坏源码（A：kaikki 行回来）+ 把守卫里那条「不许出现 kaikki 行」注释掉，
    消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1151.py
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

MSG_KAIKKI = '的【词素切分】里还留着 kaikki 行'
MSG_ROOT = "type=root 的真词素被剔掉了"
MSG_NOMORPHLINE = '连一条「X 词素：……」都没有了'
MSG_STEM = "type=stem 不在 MORPHEME_TYPES 里却渲染出来了"
MSG_PREFIX = "type=prefix 的真词素被剔掉了"
MSG_FORMEMPTY = 'type 对但 form 是空串，却渲染出了内容行'
MSG_RULE9 = '总纲里没有第 9 条'
MSG_ECDICT = '第 9 条没告诉 AI 去【补充数据】找屈折形式'

# 判别式的三行（改坏的目标）
FILTER_OLD = ("            forms = [m.get('form', '') for m in mlist\n"
              "                     if isinstance(m, dict)\n"
              "                     and m.get('type') in MORPHEME_TYPES\n"
              "                     and m.get('form')]\n")
TYPES_OLD = "MORPHEME_TYPES = ('root', 'prefix', 'suffix')\n"
LOOP_OLD = "        for m_src, mlist in (morphemes_by_source or {}).items():\n"
RULE9_OLD = (
    "9. **【词素切分】段只列词素**：段内每条都带 root / prefix / suffix 标注。\n"
    "   库中另有一批屈折与异体形式（如 `take → takes`），它们**不是词素**，\n"
    "   **不会出现在该段**，别当成词素去讲；"
    "要讲屈折变化，用【补充数据】里 ECDICT 的变形。\n")

FORWARD = [
    (
        'A 判别式里删掉 type 检查（kaikki 的屈折形式全回来）',
        'ai',
        FILTER_OLD,
        "            forms = [m.get('form', '') for m in mlist\n"
        "                     if isinstance(m, dict)\n"
        "                     and m.get('form')]\n",
        MSG_KAIKKI,
    ),
    (
        'B 判别式倒过来（只留假词素，真词素全丢）',
        'ai',
        FILTER_OLD,
        "            forms = [m.get('form', '') for m in mlist\n"
        "                     if isinstance(m, dict)\n"
        "                     and m.get('type') not in MORPHEME_TYPES\n"
        "                     and m.get('form')]\n",
        MSG_ROOT,
    ),
    (
        'C 渲染跳过整个 morphemes 循环（有真词素的词也整段消失）',
        'ai',
        LOOP_OLD,
        "        for m_src, mlist in ({} or {}).items():\n",
        MSG_NOMORPHLINE,
    ),
    (
        "D 清单里塞进 'stem'（反向约束失效：不在清单里的也渲染）",
        'ai',
        TYPES_OLD,
        "MORPHEME_TYPES = ('root', 'prefix', 'suffix', 'stem')\n",
        MSG_STEM,
    ),
    (
        "E 清单缩成只有 'root'（suffix / prefix 词素被静默吞掉）",
        'ai',
        TYPES_OLD,
        "MORPHEME_TYPES = ('root',)\n",
        MSG_PREFIX,
    ),
    (
        'F form 空串也照渲染（凭空的词素混进 prompt）',
        'ai',
        FILTER_OLD,
        "            forms = [m.get('form', '') for m in mlist\n"
        "                     if isinstance(m, dict)\n"
        "                     and m.get('type') in MORPHEME_TYPES]\n",
        MSG_FORMEMPTY,
    ),
    (
        'G 删掉总纲第 9 条（剔掉的东西没跟 AI 报备）',
        'ai',
        RULE9_OLD,
        "",
        MSG_RULE9,
    ),
    (
        'H 第 9 条里删掉 ECDICT 指引（AI 会答「数据库中没有」）',
        'ai',
        "要讲屈折变化，用【补充数据】里 ECDICT 的变形。\n",
        "",
        MSG_ECDICT,
    ),
]


def run_ai_guard():
    """跑 AI 上下文守卫（本版唯一需要覆盖的回归）。"""
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.51 假绿检验：【词素切分】只认真词素，kaikki 屈折形式不许混进来')
    print('=' * 74)

    problems = 0
    problems += run_checks(FORWARD, FILES, 'check_ai_context', runner=run_ai_guard)

    print()
    problems += reverse_checks(
        [('I 坏源码（A：kaikki 行回来）+ 把守卫里那条判据注释掉', [
            ('ai',
             FILTER_OLD,
             "            forms = [m.get('form', '') for m in mlist\n"
             "                     if isinstance(m, dict)\n"
             "                     and m.get('form')]\n"),
            ('guard',
             "        check(not any(l.startswith('kaikki') for l in body),\n"
             "              '%s 的【词素切分】里还留着 kaikki 行：%r' % (w, body[:1]))\n",
             "        # （假绿检验：故意放宽这条判据）\n"),
        ], MSG_KAIKKI)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
