# -*- coding: utf-8 -*-
"""V11.54 假绿检验：【词素切分】不许有内部标记（-er<id:occupation> → -er）。

要证明的事（每条改坏都必须让守卫变红）：
  A 不剥标记了（`_clean_morph_form` 直接返回原串）
                                  —— `-er<id:occupation>` 原样进 prompt；
  B 只剥一次、不循环              —— 嵌套模板 `<ety:der<la:-ārius<id:adjective>>>`
                                     剥不干净，留下半截标记；
  C 削不动时改成**硬截断**         —— `gaijin` 的 form
                                     'foreigner, outsider” < “non-relative' 里
                                     那个 `<` 是**真的小于号**（表示「源自」），
                                     截断就把一条真词源改成半句胡话；
  D 正则换成 `<.*?>`              —— 不排除内层 `<`，嵌套模板会被削坏；
  E 剥完不再过 `_usable_morph_form` —— 剥空的那条（`<alt:-el->`）会留下来；
  F 渲染前不调 `_clean_morph_form`  —— 判据与渲染分叉（铁律 1）；
  G **连坐到详情行**                —— morpholex 的 `切分={<pre<(sume)}` 里 `<` 是
                                     它自己的括号记法，连坐会把切分结构毁掉；
  H 删掉总纲第 9 条里「尖括号」那句 —— AI 会去解释库的义项 id。

外加一条**反向约束**：
  I 坏源码（A：不剥标记）+ 把守卫 §10.0 那条断言删掉，
    消息必须消失 —— 消息还在 = 红的是别处，这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1154.py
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

MSG_NOTSTRIP = '模板标记没剥干净'
MSG_OVERSTRIP = '不该剥的也被剥了'
MSG_EMPTYKEPT = '剥完变空的那条没剔掉'
MSG_WIRED = '渲染前没调 _clean_morph_form'
MSG_DETAIL = '的 morpholex 详情行里的 `<` 被连坐剥掉了'
MSG_RULE9 = '第 9 条没跟 AI 讲清「段内不该出现尖括号」'

# —— 改坏的目标（每处都必须**唯一**，否则改的不是那一处）
CLEAN_BODY = ("    s = '' if form is None else str(form)\n"
              "    while '<' in s:\n"
              "        stripped = MORPH_MARKUP.sub('', s)\n"
              "        if stripped == s:\n"
              "            break  # 还有 `<` 但配不成对 → 源数据残缺，原样返回\n"
              "        s = stripped\n"
              "    return s\n")
CLEAN_BODY_BAD = ("    s = '' if form is None else str(form)\n"
                  "    return s\n")
# ⚠️ B 的第一版写成「把 while 换成 if」—— 循环体里的 `break` 就跑到循环外了，
#    Python 直接 SyntaxError，守卫是**崩了**不是红了（退出码 1 但一条断言都没跑）。
#    那不是「改坏」，那是「改没了」（铁律 27：改坏要落在影响退出码的位置）。
#    真正的「只剥一次」得把整个函数体换成单次 sub。
CLEAN_BODY_ONCE = ("    s = '' if form is None else str(form)\n"
                   "    if '<' in s:\n"
                   "        s = MORPH_MARKUP.sub('', s)\n"
                   "    return s\n")
BREAK_OLD = ("        if stripped == s:\n"
             "            break  # 还有 `<` 但配不成对 → 源数据残缺，原样返回\n")
BREAK_BAD = ("        if stripped == s:\n"
             "            return s[:s.index('<')]\n")
RE_OLD = "MORPH_MARKUP = re.compile(r'<[^<>]*>')\n"
RE_BAD = "MORPH_MARKUP = re.compile(r'<.*?>')\n"
USABLE_OLD = ("                if not AIHelper._usable_morph_form(stripped):\n"
              "                    continue\n")
USABLE_BAD = "                pass  # （假绿检验：剥完不再复判占位符）\n"
CALL_OLD = "                cleaned = AIHelper._clean_morph_form(m.get('form'))\n"
CALL_BAD = "                cleaned = m.get('form') or ''\n"
DETAIL_OLD = '                    bits.append(f"{MORPH_DETAIL_LABEL[k]}={v}")\n'
DETAIL_BAD = ('                    bits.append('
              'f"{MORPH_DETAIL_LABEL[k]}={AIHelper._clean_morph_form(v)}")\n')
RULE9_OLD = ("   且**已经剥掉了库里的模板标记**（`-er<id:occupation>` 只显示 `-er`）——\n"
             "   段内不该出现尖括号，看见了也不要去解释它，那是库的**义项 id / 词源模板 /\n"
             "   异体 / 释义**等内部记号，不是词素怎么写。\n")

FORWARD = [
    ('A 不剥标记了（-er<id:occupation> 原样进 prompt）',
     'morph', CLEAN_BODY, CLEAN_BODY_BAD, MSG_NOTSTRIP),
    ('B 只剥一次不循环（嵌套模板 <ety:der<la:-ārius<id:adjective>>> 剥不干净）',
     'morph', CLEAN_BODY, CLEAN_BODY_ONCE, MSG_NOTSTRIP),
    ('C 削不动时改成硬截断（gaijin 的真小于号被削坏）',
     'morph', BREAK_OLD, BREAK_BAD, MSG_OVERSTRIP),
    ('D 正则换成 <.*?>（不排除内层 <，嵌套被削坏）',
     'morph', RE_OLD, RE_BAD, MSG_NOTSTRIP),
    ('E 剥完不再过 _usable_morph_form（剥空的 <alt:-el-> 留下来）',
     'ai', USABLE_OLD, USABLE_BAD, MSG_EMPTYKEPT),
    ('F 渲染前不调 _clean_morph_form（判据与渲染分叉）',
     'ai', CALL_OLD, CALL_BAD, MSG_WIRED),
    ('G 连坐到详情行（morpholex 切分=<im<{(regul)>ar>} 被剥坏）',
     'ai', DETAIL_OLD, DETAIL_BAD, MSG_DETAIL),
    ('H 删掉总纲第 9 条里「尖括号」那句（AI 会去解释库的 id）',
     'ai', RULE9_OLD, "", MSG_RULE9),
]

# 反向约束：坏源码 + 删掉**产生那条消息**的断言 → 消息必须消失。
GUARD_RELAX = (
    "    for raw, want in (\n"
    "        ('-er<id:occupation>', '-er'),\n"
    "        ('la:-a<id:nominal>', 'la:-a'),\n"
    "        ('grc:-α<id:o-grade>', 'grc:-α'),\n"
    "        ('la:-āris<t:of, pertaining to>', 'la:-āris'),\n"
    "        ('enm:-able<id:able to>', 'enm:-able'),\n"
    "        # 嵌套：Wiktionary 的 {{der}}/{{af}} 模板会一层套一层\n"
    "        ('enm:-an<ety:der<fro:-ain>>', 'enm:-an'),\n"
    "        ('enm:-arie<ety:der<la:-ārius<id:adjective>>>', 'enm:-arie'),\n"
    "        ('frm:-cide<ety:der<la:-cīdium>>', 'frm:-cide'),\n"
    "        # 一个 form 挂两个标记\n"
    "        ('-o-<id:connective><pos:interconsonantal interfix>', '-o-'),\n"
    "        (\"-n't<alt:-n’t>\", \"-n't\"),\n"
    "        # HTML 残留：标签剥掉、**内容**要留下（那是真的书写形式）\n"
    "        ('<i class=\"latn mention\" lang=\"egy\">ꜣḫ-n-jtn</i>', 'ꜣḫ-n-jtn'),\n"
    "        ('<hiero>ab-b-dw:o49</hiero>', 'ab-b-dw:o49'),\n"
    "        # 整条都是模板 → 剥完为空，交给 _usable_morph_form 剔掉\n"
    "        ('beetles<ety:af<beetle<id:insect>><-s<id:plural>>>', 'beetles'),\n"
    "        ('<alt:beatals><ety:af<beat all><-s<id:plural>>>', ''),\n"
    "    ):\n"
    "        got = clean(raw)\n"
    "        check(got == want,\n"
    "              '模板标记没剥干净：%r → %r，应为 %r' % (raw, got, want))\n")


def run_ai_guard():
    r = subprocess.run([PY, 'tests/check_ai_context.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.54 假绿检验：【词素切分】不许有内部标记'
          '（-er<id:occupation> → -er）')
    print('=' * 74)

    problems = 0
    # ⚠️ red_marker 要给准：默认值是「无头 harness 报红」那串字，跑守卫时它永远
    #    不出现，打印出来的「整体报红」就恒为 False —— 那一列看着像在观测，
    #    其实一直是假数字（跟「守卫不许空转判绿」是同一件事）。
    problems += run_checks(FORWARD, FILES, 'check_ai_context',
                           runner=run_ai_guard, red_marker='失败 ')

    print()
    problems += reverse_checks(
        [('I 坏源码（A：不剥标记）+ 删掉守卫 §10.0 那条断言', [
            ('morph', CLEAN_BODY, CLEAN_BODY_BAD),
            ('guard', GUARD_RELAX, "    # （假绿检验：故意放宽这条判据）\n"),
        ], MSG_NOTSTRIP)],
        dict(FILES, guard=GUARD), 'check_ai_context（反向约束）',
        runner=run_ai_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
