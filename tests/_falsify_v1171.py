# -*- coding: utf-8 -*-
"""V11.71 假绿检验：跨语言来源「借自 / 同源」—— 每处保证逐个改坏，守卫必须针对性红。

要证明的事（每条改坏都必须命中**对应**的断言）：

  A  去掉「词边界」判据（退回纯 find）      —— §1.4 必须红（短词咬掉语言名首字母）
  B  不剥英文引导语                        —— §2.1 必须红（显示「借自 Borrowed from …」）
  C  引导语剥离改成大小写敏感              —— §2.3 必须红（小写 `borrowed from` 漏网）
  D  去掉「词数上限」判据                   —— §2.10 必须红（整句被当成语言名）
  E  去掉「是已知语言名前缀」判据           —— §2.7 必须红（`Ger` / `Middle Engl`）
  F  伪语言表去掉 English                  —— §3.12 必须红（渲染「派生自 英语 -y」）
  G  关系优先级改成 der 优先               —— §3.1 必须红（继承被派生盖住）
  H  `cog` 的参数位置照抄别的模板           —— §3.9 必须红（同源全空）
  I  同源不跳过「英语自己」                —— §3.9 必须红
  J  同源不要求有外文词                    —— §3.9 必须红（出现「同源 冰岛语 -」）
  K  同源上限改 10                         —— §3.9 必须红
  L  db 支不排除 `origin_language`         —— §3.12 必须红
  M  web_api 不下发 origin                 —— §6.1 必须红
  N  web_api 把 None 也下发                —— §6.5 必须红（前端会显示空行）
  O  前端读错层级（少了 metadata）          —— §7.2 / §7.3 必须红
  P  词源区块的闸门少了 originHasContent    —— §7.9 必须红（只有同源的词整块消失）
  Q  同源那行去掉 v-if                     —— §7.8 必须红（空行露出来）
  R  前端塞进一个关系词字面量              —— §7.4 必须红（映射表跑到前端）
  S  app.js 不展开模块                     —— §7.11 必须红（模板拿不到）
  T  index.html 不加载新模块               —— §7.6 必须红

外加一条**反向约束**：A 坏源码 + 把 §1.4 断言改成恒真 → 那条消息必须消失
（铁律 34：按「那条消息消失」判，不按整体变绿）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1171.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'eo': os.path.join(ROOT, 'web_service', 'etymology_origin.py'),
    # P2：M/N 两个变异打在 `query_word_metadata` 的 origin 注入上，那个函数已迁至
    # query_layer 的 query_graph.py。靶文件跟着函数走。
    'api': os.path.join(ROOT, 'web_service', 'query_graph.py'),
    'mod': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'origin-module.js'),
    'app': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js'),
    'html': os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html'),
    'guard': os.path.join(ROOT, 'tests', 'check_origin_line.py'),
}

# marker：必须是那条断言**特有**的串（铁律 39）
MSG_BOUNDARY = '§1.4'
MSG_BOILER = '§2.1'
MSG_BOILER_CASE = '§2.3'
MSG_SENTENCE = '§2.10'
MSG_PREFIX = '§2.7'
MSG_PSEUDO = '§3.12'
MSG_ORDER = '§3.1'
MSG_COG = '§3.9'
MSG_API = '§6.1'
MSG_NONE = '§6.5'
MSG_LEVEL = '§7.2'
MSG_GATE = '§7.9'
MSG_VIF = '§7.8'
MSG_LEAK = '§7.4'
MSG_SPREAD = '§7.11'
MSG_SCRIPT = '§7.6'

# ---- A：去掉词边界判据（退回「首次出现就切」）
A_OLD = """    start = 0
    while True:
        i = exp.find(t, start)
        if i < 0:
            return ''                  # 定位不到 —— 不猜
        if i == 0:
            return ''                  # term 就在开头 → 前面没有语言名
        if exp[i - 1] == ' ':
            return exp[:i].strip()
        start = i + 1"""
A_BAD = """    i = exp.find(t)
    if i <= 0:
        return ''
    return exp[:i].strip()"""

# ---- B：不剥引导语
B_OLD = "    for pre in BOILERPLATE_PREFIXES:"
B_BAD = "    for pre in ():"

# ---- C：剥离清单改成大写开头（= 只认 `Borrowed from`，漏掉库里的小写 `borrowed from`）
# 第一版把 `low = n.lower()` 改成 `low = n` —— 那是**反方向**的坏：大小写都匹配不上了，
# §2.1 先红，§2.3 反而通过（它测的是小写那条）。改坏必须打在**那一条**判据上。
C_OLD = "    'borrowed from ',"
C_BAD = "    'Borrowed from ',"

# ---- D：去掉「词数上限」（整句被当成语言名）——
# 第一版把长度判据改成 `if False`：`E` 会被**前缀判据**（Estonian）继续挡住，守卫照样绿。
# 说明 §2.5 有冗余保护；真正单点无保护的是 §2.10「整句」。
D_OLD = """    if len(words) > 4:
        return False                   # `Middle High German` 3 个词，4 个已到顶"""
D_BAD = """    if False:
        return False"""

# ---- E：去掉前缀判据
E_OLD = """    for known in LANG_ZH:
        if known.lower().startswith(low):
            return False               # 不是已知名字、又是已知名字的前缀 → 截断了
    return True"""
E_BAD = """    return True"""

# ---- F：伪语言表去掉 english
F_OLD = "'uncertain', 'english'])"
F_BAD = "'uncertain'])"

# ---- G：关系优先级改成 der 优先
G_OLD = "DIRECT_ORDER = ('inherit', 'borrow', 'calque', 'derive')"
G_BAD = "DIRECT_ORDER = ('derive', 'inherit', 'borrow', 'calque')"

# ---- H：cog 的参数位置照抄别的模板
H_OLD = "        return args.get('1'), args.get('2')"
H_BAD = "        return args.get('2'), args.get('3')"

# ---- I：同源不跳过英语自己
I_OLD = "        if rel != 'cognate' or lang in seen or not _usable_lang(lang):"
I_BAD = "        if rel != 'cognate' or lang in seen:"

# ---- J：同源不要求有外文词
J_OLD = """        if not term or term in DASHES:
            continue          # 只有语言没有词（`take` 冰岛语 = "-"）→ 没有信息量"""
J_BAD = """        if False:
            continue"""

# ---- K：同源上限改 10
K_OLD = "MAX_COGNATES = 3"
K_BAD = "MAX_COGNATES = 10"

# ---- L：db 支不排除 English
L_OLD = "    if direct is None and _usable_lang(db_lang) and db_forms:"
L_BAD = "    if direct is None and db_lang and db_forms:"

# ---- M：web_api 不下发
M_OLD = """    if _origin:
        result['origin'] = _origin"""
M_BAD = """    if False:
        result['origin'] = _origin"""

# ---- N：None 也下发
N_OLD = """    if _origin:
        result['origin'] = _origin"""
N_BAD = """    if True:
        result['origin'] = _origin"""

# ---- O：前端读错层级
O_OLD = "        return (wi && wi.metadata && wi.metadata.origin) || {};"
O_BAD = "        return (wi && wi.origin) || {};"

# ---- P：闸门少了 originHasContent
P_OLD = 'v-if="etymologyText || originHasContent"'
P_BAD = 'v-if="etymologyText"'

# ---- Q：同源那行去掉 v-if
Q_OLD = '<p v-if="originCognateText" class="origin-line origin-cognate">{{ originCognateText }}</p>'
Q_BAD = '<p class="origin-line origin-cognate">{{ originCognateText }}</p>'

# ---- R：前端塞一个关系词字面量
R_OLD = "    var _origin = function() {"
R_BAD = "    var _leak = '继承';\n    var _origin = function() {"

# ---- S：app.js 不展开模块
S_OLD = "        ...originModule,        // V11.71：跨语言来源（借自 / 同源，句子由后端拼）\n"
S_BAD = ""

# ---- T：index.html 不加载模块
T_OLD = '    <script src="js/origin-module.js"></script>\n'
T_BAD = ""

FORWARD = [
    ('A 去掉词边界判据', 'eo', A_OLD, A_BAD, MSG_BOUNDARY),
    ('B 不剥英文引导语', 'eo', B_OLD, B_BAD, MSG_BOILER),
    ('C 引导语剥离大小写敏感', 'eo', C_OLD, C_BAD, MSG_BOILER_CASE),
    ('D 去掉整句判据（词数上限）', 'eo', D_OLD, D_BAD, MSG_SENTENCE),
    ('E 去掉前缀判据', 'eo', E_OLD, E_BAD, MSG_PREFIX),
    ('F 伪语言表去掉 English', 'eo', F_OLD, F_BAD, MSG_PSEUDO),
    ('G 关系优先级改成 der 优先', 'eo', G_OLD, G_BAD, MSG_ORDER),
    ('H cog 参数位置照抄别的模板', 'eo', H_OLD, H_BAD, MSG_COG),
    ('I 同源不跳过英语自己', 'eo', I_OLD, I_BAD, MSG_COG),
    ('J 同源不要求有外文词', 'eo', J_OLD, J_BAD, MSG_COG),
    ('K 同源上限改 10', 'eo', K_OLD, K_BAD, MSG_COG),
    ('L db 支不排除 origin_language=English', 'eo', L_OLD, L_BAD, MSG_PSEUDO),
    ('M web_api 不下发 origin', 'api', M_OLD, M_BAD, MSG_API),
    ('N web_api 把 None 也下发', 'api', N_OLD, N_BAD, MSG_NONE),
    ('O 前端读错层级（少了 metadata）', 'mod', O_OLD, O_BAD, MSG_LEVEL),
    ('P 区块闸门少了 originHasContent', 'html', P_OLD, P_BAD, MSG_GATE),
    ('Q 同源那行去掉 v-if', 'html', Q_OLD, Q_BAD, MSG_VIF),
    ('R 前端塞进关系词字面量', 'mod', R_OLD, R_BAD, MSG_LEAK),
    ('S app.js 不展开模块', 'app', S_OLD, S_BAD, MSG_SPREAD),
    ('T index.html 不加载新模块', 'html', T_OLD, T_BAD, MSG_SCRIPT),
]

# 反向约束：把 §1.4 断言的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = "    ok(f('Alemannic German a', 'a') == 'Alemannic German',"
GUARD_RELAX_NEW = "    ok(True or f('Alemannic German a', 'a') == 'Alemannic German',"


def run_guard():
    r = subprocess.run([PY, 'tests/check_origin_line.py'], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.71 假绿检验：跨语言来源「借自 / 同源」')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫（§1–§8）',
                          runner=run_guard, red_marker='守卫未通过')

    print()
    problems += reverse_checks(
        [('A 坏源码 + 把 §1.4 断言改成恒真', [
            ('eo', A_OLD, A_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_BOUNDARY)],
        dict(FILES), '守卫 §1.4（反向约束）',
        runner=run_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass
    sys.exit(main())
