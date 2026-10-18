# -*- coding: utf-8 -*-
"""V11.52 假绿检验：【词素切分】不许有平凡切分（three → three、gives → give）。

要证明的事（每条改坏都必须让守卫变红）：
  A 判据恒 False                   —— 同义反复全部回来，`three 词素：three` 又在 prompt 里；
  B 判据恒 True                    —— 真切分（decide + ion）也被整源剔掉；
  C 只剔词素行、留详情行           —— `切分={(three)}` 换个写法又混回来；
  D 屈折清单里塞进派生词尾 'er'    —— `helper → help` 会被误剔（清单被守卫钉死）；
  E 双写清单里删掉 'ings'          —— `wettings → wet` 漏判（这条是 §8.0 抓出来的）；
  F 删掉双写那段循环               —— `zipping → zip`、`wetted → wet` 全漏；
  G 删掉总纲第 9 条                —— 剔掉的东西没跟 AI 报备（隐藏必须报数）；
  H 第 9 条里删掉「平凡记录」那句  —— AI 会以为漏了数据。

外加一条**反向约束**：
  I 坏源码（A：同义反复回来）+ 把守卫 §8.2 那条断言注释掉，
    消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1152.py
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

MSG_NOTFILTERED = '平凡切分没剔干净（词素行或详情行还留着）'
MSG_STILL = '%s 只剩平凡切分，prompt 里却还有【词素切分】段'
MSG_REALKILLED = '真切分被当成平凡剔掉了'
MSG_UNRELATED = '与查询词无关的词素被当成平凡剔掉了'
MSG_TAILSLIST = 'INFLECTION_TAILS 变成'
MSG_DOUBLINGLIST = 'DOUBLING_TAILS 变成'
MSG_WETTINGS = 'wettings → wet 明明是「词干 + 规则屈折」'
MSG_ZIPPING = 'zipping → zip 明明是「词干 + 规则屈折」'
MSG_RULE9 = '总纲里没有第 9 条'
MSG_TRIVNOTE = '第 9 条没跟 AI 讲清「平凡记录不在该段」'

# —— 改坏的目标（每处都必须**唯一**，否则改的不是那一处）
TRIVIAL_OLD = ("        return len(forms) == 1 "
               "and AIHelper._is_inflection_of(word, forms[0])\n")
DETAIL_OLD = ("        for m_src, ed in (etym_detail_by_source or {}).items():\n"
              "            if not isinstance(ed, dict) or m_src in trivial:\n"
              "                continue\n")
DOUBLING_OLD = (
    "        for suf in DOUBLING_TAILS:\n"
    "            if w.endswith(suf):\n"
    "                stem = w[:-len(suf)]\n"
    "                if len(stem) >= 2 and stem[-1] == stem[-2] and stem[:-1] == f:\n"
    "                    return True\n")
TAILS_OLD = ("INFLECTION_TAILS = ('ings', 'ing', 'ed', 'es', 's', \"'s\", 'd')\n")
DOUBLINGS_OLD = "DOUBLING_TAILS = ('ings', 'ing', 'ed')\n"
RULE9_OLD = (
    "9. **【词素切分】段只列真正的构词成分**：段内每条都带 root / prefix / suffix 标注。\n")
TRIVNOTE_OLD = (
    "   · 平凡记录 —— 单词素且就是该词本身或其词干\n"
    "     （`three → three`、`gives → give`、`places → place`）；\n")

FORWARD = [
    (
        'A 判据恒 False（three 词素：three 全部回来）',
        'ai',
        TRIVIAL_OLD,
        "        return len(forms) == 1 and False\n",
        MSG_NOTFILTERED,
    ),
    (
        'B 判据丢了屈折判断（与查询词无关的词素也被剔）',
        'ai',
        TRIVIAL_OLD,
        "        return len(forms) == 1 and True\n",
        MSG_UNRELATED,
    ),
    (
        'B2 判据丢了「单词素」这条（decide + ion 这种真切分被整源剔掉）',
        'ai',
        TRIVIAL_OLD,
        "        return True\n",
        MSG_REALKILLED,
    ),
    (
        'C 只剔词素行、留详情行（切分={(three)} 换个写法混回来）',
        'ai',
        DETAIL_OLD,
        "        for m_src, ed in (etym_detail_by_source or {}).items():\n"
        "            if not isinstance(ed, dict):\n"
        "                continue\n",
        MSG_NOTFILTERED,
    ),
    (
        "D 屈折清单里塞进派生词尾 'er'（helper → help 会被误剔）",
        'ai',
        TAILS_OLD,
        "INFLECTION_TAILS = ('ings', 'ing', 'ed', 'es', 's', \"'s\", 'd', 'er')\n",
        MSG_TAILSLIST,
    ),
    (
        "E 双写清单里删掉 'ings'（wettings → wet 漏判）",
        'ai',
        DOUBLINGS_OLD,
        "DOUBLING_TAILS = ('ing', 'ed')\n",
        MSG_WETTINGS,
    ),
    (
        'F 删掉双写那段循环（zipping → zip、wetted → wet 全漏）',
        'ai',
        DOUBLING_OLD,
        "",
        MSG_ZIPPING,
    ),
    (
        'G 删掉总纲第 9 条（剔掉的东西没跟 AI 报备）',
        'ai',
        RULE9_OLD,
        "",
        MSG_RULE9,
    ),
    (
        'H 第 9 条里删掉「平凡记录」那句（AI 会以为漏了数据）',
        'ai',
        TRIVNOTE_OLD,
        "",
        MSG_TRIVNOTE,
    ),
]

# 反向约束：坏源码 + 删掉**产生那条消息**的断言 → 消息必须消失。
# ⚠️ 删别的断言没用：那样消息还在，说明红的是别处，这条判据本来就在空转。
GUARD_RELAX = (
    "    got = render('three', triv_src, triv_det)\n"
    "    check(got == [], '平凡切分没剔干净（词素行或详情行还留着）：%r' % (got,))\n")


def run_ai_guard():
    """跑 AI 上下文守卫（本版唯一需要覆盖的回归）。"""
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.52 假绿检验：【词素切分】不许有平凡切分'
          '（three → three、gives → give）')
    print('=' * 74)

    problems = 0
    problems += run_checks(FORWARD, FILES, 'check_ai_context', runner=run_ai_guard)

    print()
    problems += reverse_checks(
        [('I 坏源码（A：同义反复回来）+ 删掉守卫 §8.1 那条断言', [
            ('ai', TRIVIAL_OLD, "        return len(forms) == 1 and False\n"),
            ('guard', GUARD_RELAX, "    # （假绿检验：故意放宽这条判据）\n"),
        ], MSG_NOTFILTERED)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
