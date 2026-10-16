# -*- coding: utf-8 -*-
"""V11.31 假绿检验：把「图谱样式表合法性守卫」（无头回归第 20 节）逐个改坏，确认它**真的会红**。

为什么要有这一节 · 说明：cytoscape 的错法本身就是「错得不响」——
非法属性名只是 console 里一句警告，非法选择器更是**静默降级**。`node:hover` /
`edge:hover` 就带着这两个毛病跑了几个版本，把「边默认淡化」和「点节点→其他边淡化」
两个设计悄悄废掉，19 节机验全绿一点都照不出来（本回归用的是 cytoscape 桩，
从不解析样式表）。所以第 20 节是**唯一的机器防线** —— 那它自己必须先被证明有牙。

驱动器复用 _falsify_v1126.py 的 run_checks（同一份实现，不抄第二份）。
run_checks 的默认 red_marker 就是无头套件的失败标志串，这里正好适用。

五项反向约束里三项是「反向约束」：它们改坏的不是被测代码，而是**守卫自己**
（撤回捕获 / 给白名单放水），证明「守卫空转」或「守卫被放水」也会被抓住 ——
否则把白名单改成 `['*']`，第 20 节照样全绿。

用法：python tests/_falsify_v1131.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import FILES, run_checks  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MY_FILES = dict(FILES)
MY_FILES['graph'] = ROOT + '/frontend/vue_latest/js/graph-module.js'
MY_FILES['harness'] = ROOT + '/tests/verify_frontend_headless.js'

# harness 里第 20 节报告的写法，节选出来当预期断言（改坏后必须出现在输出里）
PSEUDO_MSG = 'FAIL 非法伪类选择器（cytoscape 会**静默降级**成类型选择器） #8 `node:hover`'
PROP_MSG = 'FAIL 非法样式属性（cytoscape 不认，会被丢弃或告警） #5 `edge` → `tooltip`'

CHECKS = [
    (
        'A 把 node.hovering 改回当年的 node:hover（最原始的病根）',
        'graph',
        "                    {\n                        selector: 'node.hovering',",
        "                    {\n                        selector: 'node:hover',   // （假绿检验：把病根放回去）",
        PSEUDO_MSG,
    ),
    (
        'B 把无效的 tooltip 属性放回 edge 规则',
        'graph',
        "                            'opacity': 0.35\n",
        "                            'opacity': 0.35,\n"
        "                            'tooltip': function (ele) { return ''; }   // （假绿检验）\n",
        PROP_MSG,
    ),
    (
        'C 【反向约束】撤掉样式表的捕获 —— 证明守卫不会「空转还判绿」',
        'harness',
        '    if (opts && opts.style) cyStyleCaptured = opts.style;',
        '    if (false) { cyStyleCaptured = opts.style; }   // （假绿检验：不再捕获）',
        'FAIL 没抓到样式表（initGraph 没跑？还是 cytoscape() 的入参改了写法）',
    ),
    (
        'D 【反向约束】给属性白名单放水（把 tooltip 加进去）—— 自测样例必须抓住',
        'harness',
        'const CY_ALLOWED_PROPS = CY_STYLE_PROPS.concat(CY_STYLE_ARROWS, CY_STYLE_ALIASES);',
        "const CY_ALLOWED_PROPS = CY_STYLE_PROPS.concat(CY_STYLE_ARROWS, CY_STYLE_ALIASES, ['tooltip']);",
        'FAIL 样例里的非法属性 tooltip 没被拦下（守卫失灵）',
    ),
    (
        'E 【反向约束】给伪类白名单放水（加进 :hover）',
        'harness',
        "':unselected', ':visible'\n];",
        "':unselected', ':visible', ':hover'\n];   // （假绿检验：放水）",
        'FAIL 样例里的非法伪类 :hover 没被拦下（守卫失灵）',
    ),
    (
        'F CDN 版本与白名单的提取版本不一致 —— 必须提醒重新提取，不能继续放行',
        'harness',
        "const CY_LIB_VERSION = '3.28.1';",
        "const CY_LIB_VERSION = '3.28.0';",
        '跑 tests/extract_cy_style_whitelist.py 重新提取并更新本节常量',
    ),
]

if __name__ == '__main__':
    sys.exit(run_checks(CHECKS, MY_FILES, 'V11.31 '))
