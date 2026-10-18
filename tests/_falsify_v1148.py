# -*- coding: utf-8 -*-
"""V11.48 假绿检验：图谱改为「椭圆环」布局。

要证明的四件事（缺一条，那套断言就只是打印）：
  A 判据会红     —— 让重叠判据恒返回 0（等于不判），守卫必须报出「N 对重叠」；
  B 报数会红     —— 把 hidden 恒写成 0，守卫必须报「账对不上」（铁律 2 的守卫）；
  C 宽度真的参与 —— 判重叠时把宽度换成常量，窄容器那条必须报「全放得下」；
  D 接线会红     —— 摘掉 runLayout 里的星形分支 / 重排前的 display 复位 / 模板里的报数，
                    三种「看起来无关紧要的删除」都必须各自变红。

外加一条**反向约束**：坏源码 + 把对应判据放宽成 `if (false)`，那条消息必须消失。
消息还在 = 红的是别处，这条判据本来就是空转的。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1148.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'graph': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js'),
    'html': os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html'),
}
GUARD = os.path.join(ROOT, 'tests', 'verify_frontend_headless.js')

MSG_OVERLAP = '对重叠'
MSG_ACCOUNT = '账对不上'
# ⚠️ C 的火点不是「全放得下」那条分支：把宽度换成常量后窄容器算出的 k 是 8（不是 20），
#    k<20 依然成立，真正被撞破的是「保留下来的这几个还重叠」—— 所以盯这条。
MSG_WIDTH = '窄容器里保留下来的'
MSG_TPL = '模板里没报 ringHidden'
MSG_RESET = '重排前没有把上一轮'
MSG_WIRED = 'runLayout 里没有走星形环布局'


FORWARD = [
    (
        'A 重叠判据恒返回 0（等于不判重叠）',
        'graph',
        """                var n = 0;
                for (var p = 0; p < boxes.length; p++) {
""",
        """                var n = 0;
                if (n === 0) return 0;
                for (var p = 0; p < boxes.length; p++) {
""",
        MSG_OVERLAP,
    ),
    (
        'B 把「被藏了几个」恒写成 0（又开始静默隐藏）',
        'graph',
        "                hidden: leaves.length - chosen.length\n",
        "                hidden: 0\n",
        MSG_ACCOUNT,
    ),
    (
        'C 判重叠时把节点宽度换成常量（宽度不再参与）',
        'graph',
        "                        w: leaves[i].width || minW, h: nodeH\n",
        "                        w: minW, h: nodeH\n",
        MSG_WIDTH,
    ),
    (
        'D 摘掉模板里的报数（被藏的节点没人提）',
        'html',
        '                    <span v-if="graphStats.ringHidden > 0" class="graph-ring-note">\n',
        '                    <span v-if="false" class="graph-ring-note">\n',
        MSG_TPL,
    ),    (
        'E 摘掉重排前的 display 复位（换词后节点在图里但看不见）',
        'graph',
        "            ctx.cy.nodes().style('display', 'element');\n"
        "            if (ctx.graphStats) ctx.graphStats.ringHidden = 0;\n"
        "\n            var hubId = starHubId();\n",
        "            var hubId = starHubId();\n",
        MSG_RESET,
    ),
    (
        'F 摘掉 runLayout 里的星形分支（改动等于没接上）',
        'graph',
        "            if (hubId && applyStarRingLayout(hubId)) return;\n",
        "            if (false) return;\n",
        MSG_WIRED,
    ),
]


def main():
    print('=' * 74)
    print('V11.48 假绿检验：图谱椭圆环布局（重叠 / 报数 / 接线）')
    print('=' * 74)

    problems = 0
    problems += run_checks(FORWARD, FILES, '前端 §31（环布局）')

    print()
    problems += reverse_checks(
        [('G 坏源码（宽度不参与）+ 把「还有重叠」那条判据放宽成 if (false)', [
            ('graph', "                        w: leaves[i].width || minW, h: nodeH\n",
             "                        w: minW, h: nodeH\n"),
            ('guard',
             "    } else if (countOverlap(r3.positions, wide.slice(0, r3.k).map(w => w.width), hub, GAP) !== 0) {",
             "    } else if (false) {"),
        ], MSG_WIDTH)],
        dict(FILES, guard=GUARD), '前端 §31（反向约束）')

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
