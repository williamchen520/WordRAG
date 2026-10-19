# -*- coding: utf-8 -*-
"""V11.57 假绿检验：真词根后面不许挂注解（`*pel- (fold)` → `*pel-`）。

要证明的事（每条改坏都必须让守卫变红）：
  A 渲染前不剥注解                         —— `*pel- (fold)` 原样进 prompt；
  B 括号那刀退化成「有 `(` 就削」          —— `*(s)ker-` 被削成 `*ker-`
                                              （真库 1,217 行 s-mobile 记法全毁）；
  C 括号那刀退化成「配对不成也硬削」        —— `*pel- (fold` 被截断成假词根；
  D 锚点正则不吃尾部序号                    —— `-en#etymology 4` 剩一个光秃秃的 `4`；
  E 冒号那刀退化成「有 `:` 就剁」           —— `bꜣjr b-ba-a-y:r*z1-p1` 被剁成 `bꜣjr b-ba-a-y`；
  F 剥完不再过一遍 `_usable_morph_form`     —— `(fold)` 剥完是空串，空词素进词素行；
  G 剥注解排到 `_is_gloss_morph_form` 之后  —— 顺序反了，`-en#etymology 4` 先被当释义剔掉（丢真数据）；
  H 归一用的还是 `cleaned`（两步没串上）     —— `-ine, -o: forming diminutives` 归一不出 `-ine/-o`。

外加一条**反向约束**：
  I 坏源码（B：有括号就削）+ 把守卫 §13.1 那条「`*(s)ker-` 不许被剥」的断言删掉，
    那条消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1157.py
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

MSG_BRACKET = '括号释义在渲染路径上没剥'
# ⚠️ 反向约束的 marker 必须**只出现在那一条断言里**（铁律 39）。
#    's-mobile' 在守卫里出现 5 次（注释 2 次 + 断言 3 条），拿它当 marker 会永远「没消失」。
#    用 §13.1 那条 s-mobile 断言唯一的一句话：`括号是词根拼写的一部分`。
MSG_SMOBILE = '括号是词根拼写的一部分'
# B 的落点：括号那刀退化成「有 `(` 就削」后，`*(s)ker-` / `-aci(ty)` 这一批
# 会被削成假词根 → §13.1 第一段（s-mobile / 行内缩写）先响。
# ⚠️ E 走的是 §13.1 **第二段**（埃及学转写），两段的字面量必须分开写：
#    统一成 `'本不该被剥的 form 被改了（%s）' % why` 的话 `why` 是变量拼出来的、
#    grep 不到，B 与 E 会一起命中同一条消息（实测第一版就是这样 MISS 的）。
MSG_KEEP = '括号不是独立 token'
MSG_TRUNC = '括号配不成对'
MSG_ANCHOR = '锚点没剥干净'
MSG_COLON = '冒号后面是字母'
MSG_EMPTY = '整条都是注解的 source 还在出词素行/详情行'
MSG_ORDER = '剥注解必须排在 _is_gloss_morph_form **之前**'
MSG_PIPE = '两步没串上'

# —— 改坏的目标（每处都必须**唯一**）
# A：渲染循环里**不剥**（但 `stripped` 这个名字必须还在 → 否则后面那几行
#    NameError，守卫是**崩了**不是红了，退出码 1 但一条断言都没跑，铁律 52）。
#    ⚠️ V11.57 第一版就是直接删掉这三行 → A 项报 MISS 且「命中预期断言=False」。
CALL_OLD = ("                stripped = AIHelper._strip_morph_annotation(cleaned)\n"
            "                if not AIHelper._usable_morph_form(stripped):\n"
            "                    continue\n")
CALL_NOOP = ("                stripped = cleaned   # （假绿检验：不剥，但名字还在）\n"
             "                if not AIHelper._usable_morph_form(stripped):\n"
             "                    continue\n")
# B：括号那一刀的两个「独立 token」条件 —— 换成「有括号就削」
LOOP_OLD = ("        out = []\n"
            "        i = 0\n"
            "        n = len(t)\n"
            "        while i < n:\n"
            "            ch = t[i]\n"
            "            if ch == '(' and (i == 0 or t[i - 1].isspace()):\n")
LOOP_NAIVE = ("        out = []\n"
              "        i = 0\n"
              "        n = len(t)\n"
              "        while i < n:\n"
              "            ch = t[i]\n"
              "            if ch == '(':\n")
# C：配不成对时硬截断（不再是 return s）
UNPAIRED_OLD = ("                if j >= n or depth != 0:\n"
                "                    return s          # 配不成对 → 原样返回，不硬截断\n")
UNPAIRED_CUT = ("                if j >= n or depth != 0:\n"
                "                    return t[:i].strip()   # （假绿检验：硬截断）\n")
# D：锚点正则不吃尾部序号
ANCHOR_OLD = "    MORPH_ANCHOR_RE = re.compile(r'#[A-Za-z_][A-Za-z0-9_]*(?:\\s+\\d+)?')\n"
ANCHOR_BAD = "    MORPH_ANCHOR_RE = re.compile(r'#[A-Za-z_][A-Za-z0-9_]*')\n"
# E：冒号那刀退化成「有 `:` 就剁」
COLON_OLD = ("        m = re.search(r':\\s', t)\n"
             "        if m:\n"
             "            t = t[:m.start()]\n")
COLON_BAD = ("        m = re.search(r':', t)\n"
             "        if m:\n"
             "            t = t[:m.start()]\n")
# F：剥完不再过一遍占位符判据
USABLE_OLD = ("                if not AIHelper._usable_morph_form(stripped):\n"
              "                    continue\n")
# G：顺序反过来（先判释义、后剥注解）
ORDER_OLD = ("                stripped = AIHelper._strip_morph_annotation(cleaned)\n"
             "                if not AIHelper._usable_morph_form(stripped):\n"
             "                    continue\n"
             "                if AIHelper._is_gloss_morph_form(stripped):\n"
             "                    continue\n")
ORDER_BAD = ("                if AIHelper._is_gloss_morph_form(cleaned):\n"
             "                    continue\n"
             "                stripped = AIHelper._strip_morph_annotation(cleaned)\n"
             "                if not AIHelper._usable_morph_form(stripped):\n"
             "                    continue\n")
# H：归一用的还是 cleaned
PIPE_OLD = "                norm = AIHelper._normalize_morph_variants(stripped)\n"
PIPE_BAD = "                norm = AIHelper._normalize_morph_variants(cleaned)\n"

FORWARD = [
    ('A 渲染前不剥注解（`*pel- (fold)` 原样进 prompt）',
     'ai', CALL_OLD, CALL_NOOP, MSG_BRACKET),
    ('B 括号那刀退化成「有 `(` 就削」（`*(s)ker-` → `*ker-`）',
     'ai', LOOP_OLD, LOOP_NAIVE, MSG_KEEP),
    ('C 配不成对也硬截断（`*pel- (fold` → `*pel-`）',
     'ai', UNPAIRED_OLD, UNPAIRED_CUT, MSG_TRUNC),
    ('D 锚点正则不吃尾部序号（`-en#etymology 4` 剩 `-en\n4`）',
     'ai', ANCHOR_OLD, ANCHOR_BAD, MSG_ANCHOR),
    ('E 冒号那刀退化成「有 `:` 就剁」（埃及学转写被剁）',
     'ai', COLON_OLD, COLON_BAD, MSG_COLON),

    ('F 剥完不再过一遍 `_usable_morph_form`（`(fold)` 剥空后还进词素行）',
     'ai', USABLE_OLD, '', MSG_EMPTY),
    ('G 剥注解排到 `_is_gloss_morph_form` 之后（顺序反了）',
     'ai', ORDER_OLD, ORDER_BAD, MSG_ORDER),
    ('H 归一用的还是 `cleaned`（两步没串上）',
     'ai', PIPE_OLD, PIPE_BAD, MSG_PIPE),
]

# 反向约束：坏源码（B）+ 删掉 §13.1 里那条 s-mobile 断言 → 那条消息必须消失。
# ⚠️ marker 必须是那条断言特有的串（铁律 39）：'括号是词根拼写的一部分' 只出现在
#    §13.1 第一段那一条断言里（已 grep 确认），不在标题里、不在别的断言里。
# ⚠️ 被删的片段必须与守卫**现在**的形状逐字一致：13.1 第一版是
#    `keep = {...}` 字典 + 循环，V11.57 拆成三段字面量后字典没了，
#    旧片段对不上 → 预检直接报「脚本已过时」（本版真事，别指望它会自己适配）。
GUARD_RELAX = (
    "        check(got == raw,\n"
    "              '本不该被剥的 form 被改了（括号不是独立 token → s-mobile / 行内缩写）：'\n"
    "              '%r → %r' % (raw, got))\n")
GUARD_RELAX_NEW = "        pass  # （假绿检验：故意放宽这条判据）\n"


def run_ai_guard():
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.57 假绿检验：真词根后面不许挂注解（`*pel- (fold)` → `*pel-`）')
    print('=' * 74)

    # ⚠️ red_marker 要给准（铁律 48）：check_ai_context 的失败标志是 '失败 '。
    problems = run_checks(FORWARD, FILES, 'check_ai_context',
                          runner=run_ai_guard, red_marker='失败 ')

    print()
    problems += reverse_checks(
        [('I 坏源码（B：有括号就削）+ 删掉守卫 §13.1 那条 s-mobile 断言', [
            ('ai', LOOP_OLD, LOOP_NAIVE),
            ('guard', GUARD_RELAX, GUARD_RELAX_NEW),
        ], MSG_SMOBILE)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
