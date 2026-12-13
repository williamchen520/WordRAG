#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_graph_filter.py —— 图谱「多选筛选」的类型清单必须完整（V11.104，B 方案）

出问题的不是「筛选逻辑」，是**面板自己抄了一份类型表**：
  relationTypeOptions 手抄 15 条 → 8 条库里根本不存在（root/prefix/suffix/morpheme/affix/
  morph/part/etymology），又漏掉 14 种真实类型 —— 含全库最大的 `etymology_relation`
  （1,530,274 行 = 31%）。合计 **2,145,791 行 = 43.4% 的关系选不到**，
  而且「全选」也抄同一份 → 选完词源链反而消失。

B 方案：面板清单**从当前图现算**（cy.edges 的 relation 去重），按 5 个语义组分组。
本守卫钉四件事：
  §1 库↔前端：库里每种真实类型都必须在 RELATION_GROUPS 里有归宿（否则分组落到「其他」看不出）
  §2 模板：面板用 relationGroupOptions（组标题 + 组内类型），不再用 relationTypeOptions
  §3 接线：graph-module 从 ctx.cy.edges() 写 ctx.graphRelationTypes；selectAllRelations 用它
  §4 反向：旧的硬编码 15 条清单必须彻底消失（再抄一份 = 下次照样漂）

用法：./venv_rag/Scripts/python.exe tests/check_graph_filter.py
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
CONSTANTS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')
APPJS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
GRAPH = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'graph-module.js')
RELATION = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'relation-module.js')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')

ok_all = True


def ok(cond, msg):
    global ok_all
    print('  %s %s' % ('PASS' if cond else 'FAIL', msg))
    if not cond:
        ok_all = False


def sect(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


def read(p):
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def rel_group_keys():
    """从 constants.js 的 RELATION_GROUPS 里抽 key（不执行 JS）。"""
    s = read(CONSTANTS)
    m = re.search(r'var RELATION_GROUPS\s*=\s*\{(.*?)\n\};', s, re.S)
    assert m, '找不到 RELATION_GROUPS'
    return set(re.findall(r"([A-Za-z_][\w]*)\s*:\s*'", m.group(1)))


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    sect('§1 库↔前端：库里每种真实类型都要有分组归宿')
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    rows = conn.execute(
        'SELECT relation_type, COUNT(*) FROM relations GROUP BY relation_type ORDER BY 2 DESC').fetchall()
    conn.close()
    total = sum(n for _, n in rows)
    keys = rel_group_keys()
    missing = [(t, n) for t, n in rows if t not in keys]
    ok(len(rows) >= 20, '库里关系类型 %d 种（≥20）' % len(rows))
    ok(not missing, '全部有 RELATION_GROUPS 归宿（缺：%s）'
       % (', '.join('%s(%d)' % (t, n) for t, n in missing) or '无'))
    big = [t for t, n in rows if n == max(x[1] for x in rows)][0]
    ok(big == 'etymology_relation', '最大的类型确实是 etymology_relation（%d 行 = %.1f%%）'
       % (dict(rows)[big], 100.0 * dict(rows)[big] / total))

    sect('§2 模板：按组渲染，不再用 relationTypeOptions')
    html = read(INDEX)
    ok('v-for="g in relationGroupOptions"' in html, '面板 v-for 走 relationGroupOptions')
    ok('relationTypeOptions.filter' not in html, '面板不再用 relationTypeOptions.filter（旧清单）')
    ok('filter-group-header' in html, '有组标题（可点 = 整组切换）')
    ok('toggleGroupFilter(' in html, '组标题接了 toggleGroupFilter')
    ok('{{ t.name }}' in html, '组内类型显示中文名')

    sect('§3 接线：清单从 cy.edges() 现算，全选用它')
    g = read(GRAPH)
    ok('if (ctx.graphRelationTypes) ctx.graphRelationTypes.value = Object.keys(tset);' in g,
       'updateGraphStats 里真的把 cy.edges() 的 relation 去重写回 graphRelationTypes（不是藏在死分支里）')
    ok('ctx.cy.edges().forEach' in g, '确实扫的是 cy.edges()')
    ok('var all = (ctx.graphRelationTypes && ctx.graphRelationTypes.value) || [];' in g,
       'selectAllRelations 用 graphRelationTypes（不再手抄）')

    sect('§4 反向：旧的硬编码 15 条必须彻底消失')
    legacy = "'root', 'prefix', 'suffix'"
    ok(legacy not in g.replace(' ', ' ').replace("'root','prefix'", "'root', 'prefix'"),
       'graph-module 里不再有旧的 root/prefix/suffix 硬编码串')
    ok("'morpheme', 'affix'" not in g, '也不再有 morpheme/affix 硬编码串')

    sect('§5 app.js / graph composable：ref + 按组 computed')
    a = read(APPJS)
    gs = read(APPJS.replace('app.js', 'use-graph-session.js'))
    ok('var graphRelationTypes = Vue.ref([])' in gs or 'var graphRelationTypes = ref([])' in gs,
       'graphRelationTypes 是 ref（V11.136 起在 use-graph-session.js）')
    # V11.128 起 relationGroupOptions 搬进 relation-module.js（模块自己的 computed）
    rel = read(RELATION)
    ok('relationGroupOptions = Vue.computed(' in rel,
       'relationGroupOptions 是 computed（relation-module）')
    ok('typeGroup(t)' in rel, '分组走 typeGroup()（与画布同源）')
    ok('NODE_GROUP_COLORS[' in rel, '组色取 NODE_GROUP_COLORS（与画布同源）')

    sect('§6 勾选语义（V11.106）：勾上=显示、取消=隐藏，空≠全显示')
    ok('var filterActive = Vue.ref(false)' in gs or 'var filterActive = ref(false)' in gs,
       'filterActive 是 ref（V11.136 起在 use-graph-session.js）')
    ok('if (!filterActive || !filterActive.value) return true;' in g,
       'isRelationSelected 走 filterActive，不再用 length===0 判全显示')
    ok('var materializeFilter = function()' in g,
       '有 materializeFilter：第一次改筛选时把「全显示」物化成显式列表')
    ok('var toggleRelationFilter = function(type) {\n            materializeFilter();' in g,
       'toggle 先物化、再对该项取反（否则第一次取消勾选会把其余全藏掉）')
    ok('if (cur.indexOf(type) === -1) {' in g, 'toggle 是「加 = 显示 / 减 = 隐藏」')
    ok('if (!filterActive || !filterActive.value) {' in g,
       'applyMultiRelationFilter 按 filterActive 早退 —— 空列表 = 全隐藏（不是全显示）')
    ok('filterActive.value = false;' in g, '换词时复位 filterActive（新词从「全显示」开始）')
    ok('filterActive ? ' in html, '模板的筛选徽标按 filterActive 显示')
    ok("!filterActive ? '当前显示全部关系类型'" in html, '模板提示按 filterActive 区分文案')

    sect('§7 没勾选的类型：节点必须直接消失（V11.107）')
    ok("if (selectedTypes.indexOf(nodeType) === -1) {\n                    node.addClass('hidden');" in g,
       '按节点 type 直接隐藏（中心词除外）')
    ok('hasVisibleEdge' not in g,
       '旧的「有可见边就留着」例外已删除 —— 否则未勾选的节点会赖在图上')

    print('\n结论：' + ('PASS' if ok_all else 'FAIL'))
    return 0 if ok_all else 1


if __name__ == '__main__':
    sys.exit(main())
