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

    # B1. tap 处理器挂错事件（接线断了）—— §3「注册了一个 tap 处理器」必须红
    results2.append(mutate(
        'B1 点节点没接上',
        "cy.on('tap', 'node', function (e) {",
        "cy.on('tapx', 'node', function (e) {",
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B2. 点节点不判 kind（点中心词也会换中心）—— §4 必须红
    results2.append(mutate(
        'B2 点中心词也换中心',
        "            if (d.kind !== 'leaf') return;",
        '            void 0;',
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B3. 返回不真的出栈 —— §5「面包屑退回 biology」必须红
    results2.append(mutate(
        'B3 返回没生效',
        '        state = radialGoBack(state);',
        '        state = state;',
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B4. 「返回」按钮永远亮着 —— §2「首屏返回是灰的」必须红
    results2.append(mutate(
        'B4 返回按钮恒亮',
        "        document.getElementById('back').disabled = !canRadialGoBack(state);",
        "        document.getElementById('back').disabled = false;",
        src=DEMO_SRC, guard=DEMO_GUARD))

    # B5. 折叠不重画（点了没反应）—— §7「全折叠后没有叶子节点」必须红
    results2.append(mutate(
        'B5 折叠后不重画',
        "    document.getElementById('foldall').addEventListener('click', function () {\n"
        "        var allFolded = Object.keys(state.groups).length > 0 &&\n"
        "            Object.keys(state.groups).every(function (k) { return state.groups[k].collapsed; });\n"
        "        state = radialSetAllGroups(state, !allFolded);\n"
        "        render();\n"
        "    });",
        "    document.getElementById('foldall').addEventListener('click', function () {\n"
        "        var allFolded = Object.keys(state.groups).length > 0 &&\n"
        "            Object.keys(state.groups).every(function (k) { return state.groups[k].collapsed; });\n"
        "        state = radialSetAllGroups(state, !allFolded);\n"
        "    });",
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
        "source: word, target: hubId, type: c.key, kind: 'hubedge'",
        "source: word, target: c.nodes.length ? c.nodes[0].id : hubId, type: c.key, kind: 'leafedge'",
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

    hits3 = sum(1 for r in results3 if r)

    total = len(results) + len(results2) + len(results3)
    hit_all = hits + hits2 + hits3
    print('\n变异 %d + %d + %d = %d 个：命中 %d，未命中 %d'
          % (len(results), len(results2), len(results3), total, hit_all, total - hit_all))
    return 0 if hit_all == total else 1


if __name__ == '__main__':
    sys.exit(main())
