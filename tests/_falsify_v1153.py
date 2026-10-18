# -*- coding: utf-8 -*-
"""V11.53 假绿检验：【词素切分】不许有占位符 form（decision → … + -、rickshaw → -）。

要证明的事（每条改坏都必须让守卫变红）：
  A 判据恒 True                     —— 占位符全部回来，`rickshaw 词素：-` 又在 prompt 里；
  B 判据恒 False                    —— 真词素（`-er` / `ine-pro`）被整源剔掉；
  C 判据换成 ASCII/Latin 正则        —— `-ский` / `ἀ-` / `*板橋` 这 455 条真词素被误剔
                                      （**这是本版真实发生过的 bug**，第一版就这么错的）；
  D 丢掉 `if not form` 那道空值判断  —— `str(None)` = 'None' 有字母，None 会被当词素讲；
  E 只剔词素行、留详情行              —— 只剩占位符的 source 还挂着「词素数=1」；
  F 渲染前不调判据了                  —— 判据与渲染分叉（铁律 1）；
  G 删掉总纲第 9 条                  —— 剔掉的东西没跟 AI 报备（隐藏必须报数）；
  H 第 9 条里删掉「占位符」那句        —— AI 会以为漏了数据。

外加一条**反向约束**：
  I 坏源码（C：判据换成 Latin-only 正则）+ 把守卫 §9.0 那条非拉丁断言删掉，
    消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1153.py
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

MSG_STILL = '占位符没剔掉'
MSG_REALKILLED = '真词素被当成占位符剔了'
MSG_NONE = '占位符被当成词素了：None'
MSG_ONLYPH = '只剩占位符的 source 还在出词素行/详情行'
MSG_WIRED = '渲染前没调 _usable_morph_form'
MSG_RULE9 = '总纲里没有第 9 条'
MSG_PHNOTE = '第 9 条没跟 AI 讲清「占位符不在该段」'

# —— 改坏的目标（每处都必须**唯一**，否则改的不是那一处）
USABLE_OLD = ("        if not form:\n"
              "            return False\n"
              "        return any(ch.isalnum() for ch in str(form))\n")
USABLE_RET_OLD = "        return any(ch.isalnum() for ch in str(form))\n"
NONE_OLD = ("        if not form:\n"
            "            return False\n")
SILENT_OLD = ("            if not forms:\n"
              "                silent.add(m_src)\n"
              "                continue\n")
CALL_OLD = "                     and AIHelper._usable_morph_form(m.get('form'))]\n"
RULE9_OLD = ("9. **【词素切分】段只列真正的构词成分**：段内每条都带 root / prefix / suffix 标注。\n")
PHNOTE_OLD = ("   · 占位符 —— 一个字母/数字都没有的形式\n"
              "     （`decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`、`rickshaw → -`）；\n")

FORWARD = [
    (
        'A 判据恒 True（占位符全部回来，rickshaw 词素：-）',
        'ai',
        USABLE_OLD,
        "        if not form:\n"
        "            return False\n"
        "        return True\n",
        MSG_STILL,
    ),
    (
        'B 判据恒 False（真词素 -er / ine-pro 被整源剔掉）',
        'ai',
        USABLE_OLD,
        "        if not form:\n"
        "            return False\n"
        "        return False\n",
        MSG_REALKILLED,
    ),
    (
        'C 判据换成 ASCII/Latin 正则（-ский / ἀ- / *板橋 被误剔 —— 第一版真这么错）',
        'ai',
        USABLE_RET_OLD,
        "        import re\n"
        "        return bool(re.search(r'[0-9A-Za-z]', str(form)))\n",
        MSG_REALKILLED,
    ),
    (
        'D 丢掉 if not form 那道空值判断（str(None) = "None" 有字母 → 被当词素）',
        'ai',
        NONE_OLD,
        "",
        MSG_NONE,
    ),
    (
        'E 只剔词素行、留详情行（只剩占位符的 source 还挂着「词素数=1」）',
        'ai',
        SILENT_OLD,
        "            if not forms:\n"
        "                continue\n",
        MSG_ONLYPH,
    ),
    (
        'F 渲染前不调判据了（判据与渲染分叉）',
        'ai',
        CALL_OLD,
        "                     and m.get('form')]\n",
        MSG_WIRED,
    ),
    (
        'G 删掉总纲第 9 条（剔掉的东西没跟 AI 报备）',
        'ai',
        RULE9_OLD,
        "",
        MSG_RULE9,
    ),
    (
        'H 第 9 条里删掉「占位符」那句（AI 会以为漏了数据）',
        'ai',
        PHNOTE_OLD,
        "",
        MSG_PHNOTE,
    ),
]

# 反向约束：坏源码 + 删掉**产生那条消息**的断言 → 消息必须消失。
# ⚠️ 删别的断言没用：那样消息还在，说明红的是别处，这条判据本来就在空转。
GUARD_RELAX = (
    "    for f in ('-er', '-in-', 'bio-', '*kh₂eyd-', 'ine-pro',\n"
    "              'ἀ-', '-ский', '*板橋', 'ভোট-জলকীয়া', '*𐌲𐌿𐍄𐌰', 'ꝓ-', 'अ-'):\n"
    "        check(usable(f),\n"
    "              '真词素被当成占位符剔了：%r（这条专门盯着「不许写 Latin-only 字符区间」）'\n"
    "              % (f,))\n")


def run_ai_guard():
    """跑 AI 上下文守卫（本版唯一需要覆盖的回归）。"""
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.53 假绿检验：【词素切分】不许有占位符 form'
          '（decision → … + -、rickshaw → -）')
    print('=' * 74)

    problems = 0
    # ⚠️ red_marker 要给准：默认值是「无头 harness 报红」那串字，跑守卫时它永远
    #    不出现，打印出来的「整体报红」就恒为 False —— 那一列看着像在观测，
    #    其实一直是假数字（跟「守卫不许空转判绿」是同一件事）。
    problems += run_checks(FORWARD, FILES, 'check_ai_context',
                           runner=run_ai_guard, red_marker='失败 ')

    print()
    problems += reverse_checks(
        [('I 坏源码（C：判据换成 Latin-only 正则）+ 删掉守卫 §9.0 非拉丁断言', [
            ('ai', USABLE_RET_OLD,
             "        import re\n"
             "        return bool(re.search(r'[0-9A-Za-z]', str(form)))\n"),
            ('guard', GUARD_RELAX, "    # （假绿检验：故意放宽这条判据）\n"),
        ], MSG_REALKILLED)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
