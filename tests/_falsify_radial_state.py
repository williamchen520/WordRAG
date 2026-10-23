#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_radial_state.py —— 假绿检验：证明径向视图的两层守卫都会红。

两层：
  · `check_radial_state.js`  —— 状态机（`js/radial-state.js`）
  · `check_radial_demo.js`   —— 原型页接线（`radial-demo.html` 的内联脚本）

每个变异都对着守卫里**一条具体断言**：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或者断言写成了恒真）。

用法：./venv_rag/Scripts/python.exe tests/_falsify_radial_state.py
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = os.environ.get('NODE_BIN') or shutil.which('node') or 'node'
STATE_SRC = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'radial-state.js')
DEMO_SRC = os.path.join(ROOT, 'frontend', 'vue_latest', 'radial-demo.html')
GRAPH_SRC = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')
STATE_GUARD = os.path.join(ROOT, 'tests', 'check_radial_state.js')
DEMO_GUARD = os.path.join(ROOT, 'tests', 'check_radial_demo.js')
GRAPH_GUARD = os.path.join(ROOT, 'tests', 'check_radial_graph.js')
TREE_SRC = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'radial-layout.js')
TREE_GUARD = os.path.join(ROOT, 'tests', 'check_radial_tree.js')


def read(p):
    # 按通用换行读（统一成 \n）：checkout 后工作区是 CRLF，带 \n 的多行锚点会静默失配。
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(s)


def run(guard):
    return subprocess.run([NODE, guard], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new, src=STATE_SRC, guard=STATE_GUARD):
    s = read(src)
    if old not in s:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    write(src, s.replace(old, new, 1))
    r = run(guard)
    write(src, s)   # 还原（无论红绿都还原）
    hit = ('FAIL' in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d' % ('HIT ' if ok else 'MISS', name, r.returncode))
    return ok


def main():
    print('=== 假绿检验 A：check_radial_state.js（状态机）会不会红 ===')
    results = []

    # A1. 跨组不去重（同一个词画两次）—— §2 那条「gene 只出现 1 次」必须红
    results.append(mutate(
        'A1 跨组不去重',
        '        if (seen[id]) return;',
        '        if (false) return;'))

    # A2. 整组 related 不组装（= 未知关系类型的词被丢掉）—— §2「未知类型不丢」必须红
    #     注：早先试图改 `radialGroupOf` 的兜底 return 'related'，结果 MISS ——
    #     因为 `typeGroup` 自己就把未知类型兜底成 'related'，那行对这类输入走不到。
    #     变异要打在**真的会执行的路径**上，这也是一次「锚点选错 = 白测」的教训。
    results.append(mutate(
        'A2 未知类型丢掉',
        "        if (!arr || !arr.length) return;",
        "        if (!arr || !arr.length || k === 'related') return;"))

    # A3. 换中心不压栈 —— §4「上一级压进历史」与 §5「返回」全红
    results.append(mutate(
        'A3 re-root 不压栈',
        '    history.push({',
        '    void ({'))

    # A4. 返回时不复原当时的 groups —— §5「回去时节点数据完整」必须红
    results.append(mutate(
        'A4 返回丢数据',
        '    next.groups = radialCloneGroups(last.groups);',
        '    next.groups = {};'))

    # A5. 历史不封顶 —— §6「历史长度被夹在 30」必须红
    results.append(mutate(
        'A5 历史不封顶',
        '    while (history.length > RADIAL_STATE_DEFAULTS.maxHistory) history.shift();',
        '    void 0;'))

    # A6. 直接改入参（不再 clone）—— §7「原 state 一个字节都没变」必须红
    results.append(mutate(
        'A6 改入参',
        '    next.groups[key].collapsed = !next.groups[key].collapsed;',
        '    state.groups[key].collapsed = !state.groups[key].collapsed;'))

    # A7. radialCarry 多带一个字段，但 radialGoBack 不走它
    #     —— 复现初稿那个真 bug（totalWords 在「返回」后凭空消失）。§5.5 必须红。
    results.append(mutate(
        'A7 返回后少字段',
        '    next.loaded = state.loaded;\n    return next;\n}',
        '    next.loaded = state.loaded;\n    next.totalWords = 0;\n    return next;\n}'))

    hits = sum(1 for r in results if r)

    print('\n=== 假绿检验 B：check_radial_demo.js（页面接线）会不会红 ===')
    results2 = []

    # B1. tap 处理器挂错事件（接线断了）—— §2/§3 全红
    results2.append(mutate(
        'B1 点节点没接上',
        "cy.on('tap', 'node', function (e) {",
        "cy.on('tapx', 'node', function (e) {",
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B2. 方框不再走折叠（点到方框就当成词去换中心）—— §3 必须红
    results2.append(mutate(
        'B2 方框不当方框',
        "            if (d.kind === 'hub') { toggleCategory(d.hubKey); return; }",
        "            if (d.kind === 'hub') { drillTo(d.hubKey); return; }",
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B3. 返回不真的出栈 —— §5「面包屑退回 biology」必须红
    results2.append(mutate(
        'B3 返回没生效',
        "        var prev = history.pop();",
        "        var prev = history[0];",
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B4. 「返回」按钮永远亮着 —— §2「首屏返回是灰的」必须红
    results2.append(mutate(
        'B4 返回按钮恒亮',
        "        document.getElementById('back').disabled = history.length === 0;",
        "        document.getElementById('back').disabled = false;",
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B5. 折叠后不重画（点了没反应）—— §3「节点变少」必须红
    results2.append(mutate(
        'B5 折叠后不重画',
        "        collapsed[key] = !collapsed[key];\n        render();",
        "        collapsed[key] = !collapsed[key];",
        src=DEMO_SRC, guard=DEMO_GUARD))

    hits2 = sum(1 for r in results2 if r)

    print('\n=== 假绿检验 C：check_radial_graph.js（主图谱接线）会不会红 ===')
    results3 = []

    # C1. runLayout 不再走径向分支（开关变成摆设）—— §B 的分支顺序断言必须红
    results3.append(mutate(
        'C1 径向分支摘掉',
        'if (radialMode && radialMode.value) {\n                if (applyRadialLayout()) return;',
        'if (false) {\n                if (applyRadialLayout()) return;',
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C2. 中心**直连叶子**（退回到被需求否掉的两级拓扑）—— §A1 必须红
    results3.append(mutate(
        'C2 退回两级拓扑',
        # 锚点只取「中心 → 方框」那一个端点（V11.114 把 data 拆成两行，长锚点会失配）
        "source: word, target: hubId,",
        "source: word, target: (c.nodes.length ? c.nodes[0].id : hubId),",
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C3. 放不下的不藏（留在原位装成「画上了」）—— §A4 必须红
    results3.append(mutate(
        'C3 溢出装看不见',
        "            res.overflow.forEach(function(o) {\n"
        "                var el = ctx.cy.getElementById(o.id);\n"
        "                if (el && el.length) el.style('display', 'none');\n"
        "            });",
        "            void 0;",
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C4. 换中心：先重画再压历史（顺序反了「返回」就丢当前这一级）—— §B 必须红
    results3.append(mutate(
        'C4 先重画后压栈',
        "                if (prevWord) radialHistory.push({ word: prevWord, data: prevData });\n"
        "                radialCollapsed = {};                    // 新中心 = 新的一套类别\n"
        "                radialSig = '';\n"
        "                renderGraph(nodeId, data);",
        "                renderGraph(nodeId, data);\n"
        "                if (prevWord) radialHistory.push({ word: prevWord, data: prevData });\n"
        "                radialCollapsed = {};\n"
        "                radialSig = '';",
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C5. 双击不再判径向（变成「径向模式下双击去展开」）—— §B 必须红
    results3.append(mutate(
        'C5 双击没走径向',
        'if (radialMode && radialMode.value) {\n                    setRadialCenter(nodeId);\n                    return;',
        'if (false) {\n                    setRadialCenter(nodeId);\n                    return;',
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C6. 返回时重新请求（而不是用缓存）—— §B「返回这条路上没有 WordAPI」必须红
    results3.append(mutate(
        'C6 返回重新请求',
        '            renderGraph(prev.word, prev.data);           // 数据在历史里，不重新请求',
        '            WordAPI.getWordInfo(prev.word).then(function(d2) { renderGraph(prev.word, d2); });',
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C7. 径向统计只算不写（用户看不见）—— §A6「radial 有值」必须红
    results3.append(mutate(
        'C7 统计算了不写',
        '                ctx.graphStats.radial = stR;',
        '                void stR;',
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C8. 径向模式下照旧从「画出来的边」重写类型清单 —— §A6「不动类型清单」必须红
    results3.append(mutate(
        'C8 径向也重写类型清单',
        '            if (radialMode && radialMode.value) return;\n            var tset = {};',
        '            var tset = {};',
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C9. 边不带 relation —— §A6「每条边都带 relation」必须红
    results3.append(mutate(
        'C9 边丢了 relation',
        "type: c.key, relation: c.key, kind: 'leafedge'",
        "type: c.key, kind: 'leafedge'",
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C10. 节点/边数沿用标准图的旧数字 —— §A6「顶栏 == 画布真实元素数」必须红
    results3.append(mutate(
        'C10 数字不跟画面',
        '                ctx.graphStats.nodes = 1 + res.hubs.length + res.leaves.length;',
        '                ctx.graphStats.nodes = 0;',
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    # C11. 「画」用「进了类别的词数」而不是「真正落位的个数」——
    #      §A6b「画 == 画布上看得见的叶子」必须红（biology 实测：进 48、落 34）
    results3.append(mutate(
        'C11 画数不实',
        '                stR.drawn = res.leaves.length;',
        '                stR.drawn = built.stats.drawn;',
        src=GRAPH_SRC, guard=GRAPH_GUARD))

    hits3 = sum(1 for r in results3 if r)

    print('\n=== 假绿检验 D：check_radial_tree.js（三级几何 / 容量）会不会红 ===')
    results4 = []

    # D1. 环数改回 3 —— §10「48 个全落位」必须红（真实宽度下 3 环只落得下 43 个）
    results4.append(mutate(
        'D1 环数退回 3',
        '    maxRings: 4,\n    maxPerRing: 30,',
        '    maxRings: 3,\n    maxPerRing: 30,',
        src=TREE_SRC, guard=TREE_GUARD))

    # D2. 占位只算间距、不算标签宽（容量虚高）—— §10「相邻不重叠」必须红
    results4.append(mutate(
        'D2 不算标签宽',
        '                acc += wNext;',
        '                acc += opt.leafGap;',
        src=TREE_SRC, guard=TREE_GUARD))

    # D3. 扇区权重退回「词数」（不看弧长需求）—— §10「全落位」/「超长标签那类」必须红
    results4.append(mutate(
        'D3 权重退回词数',
        '        weights.push(sw);',
        '        weights.push(ns0.length || 1);',
        src=TREE_SRC, guard=TREE_GUARD))

    hits4 = sum(1 for r in results4 if r)

    total = len(results) + len(results2) + len(results3) + len(results4)
    hit_all = hits + hits2 + hits3 + hits4
    print('\n变异 %d + %d + %d + %d = %d 个：命中 %d，未命中 %d'
          % (len(results), len(results2), len(results3), len(results4), total, hit_all, total - hit_all))
    return 0 if hit_all == total else 1


if __name__ == '__main__':
    sys.exit(main())
