/**
 * check_graph_legend.js —— 图谱颜色收敛 + 图例 + 主链加粗的**行为**检查（V11.99）
 *
 * 为什么要在源码级守卫之外再跑 vm：
 *   颜色是「取到什么值」的问题 —— 源码里写着 `NODE_GROUP_COLORS[typeGroup(type)]`，
 *   但 typeGroup 的映射写错一个键、或 getNodeColor 又退回 NODE_COLORS，静态 grep 都照不出来
 *   （这正是 V11.97 假绿变异 F「读错层级却全身而退」的同类 —— 注释/字符串会掩护）。
 *
 * 这里把 constants.js + utils.js 真跑起来，只看**取到的色值**：
 *   1. typeGroup：30 种关系类型 → 5 组，无一漏网；
 *   2. getNodeColor/getEdgeColor：词源链绿 / 构词橙 / 语义蓝 / 其他灰 / 中心红；
 *   3. 5 组颜色两两不同（主链「绿」必须与派生「橙」分得开）；
 *   4. index.html 常驻图例的颜色与这 5 组**逐字一致**（图例不许再漂）；
 *   5. graph-module.js 的词源链边加粗（2.5 vs 1.2）。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_graph_legend.js
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const JS = path.join(ROOT, 'frontend', 'vue_latest', 'js');
const HTML = path.join(ROOT, 'frontend', 'vue_latest', 'index.html');

let pass = 0;
let fail = 0;
function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

// ---- 最小沙盒：constants.js / utils.js 顶部只有 var 定义，无副作用 ----
// 沙盒（含 Vue 桩）走统一构造器：utils.js 在加载期就会用 Vue.ref，
// 自己手写 { window, console } 会在第一个断言之前崩掉（V11.130 修）。
const sandbox = require('./_js_sandbox')();
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(JS, 'constants.js'), 'utf8'), sandbox, { filename: 'constants.js' });
vm.runInContext(fs.readFileSync(path.join(JS, 'utils.js'), 'utf8'), sandbox, { filename: 'utils.js' });

const typeGroup = sandbox.typeGroup;
const getNodeColor = sandbox.getNodeColor;
const getEdgeColor = sandbox.getEdgeColor;
const GROUPS = sandbox.NODE_GROUP_COLORS;
const NODE_COLORS = sandbox.NODE_COLORS;
const RELATION_GROUPS = sandbox.RELATION_GROUPS;

if (typeof typeGroup !== 'function' || typeof getNodeColor !== 'function' || !GROUPS || !RELATION_GROUPS) {
    console.log('!! 沙盒里取不到 typeGroup / getNodeColor / NODE_GROUP_COLORS，后面无从谈起');
    process.exit(1);
}

console.log('=== 1) typeGroup：类型 → 5 组，无一漏网 ===');
const EXPECT_GROUP = {
    center: 'center',
    etymology: 'etymology', etymology_relation: 'etymology', root: 'etymology',
    pie_root: 'etymology', cognate: 'etymology',
    derivation: 'morphology', inflection: 'morphology', morphophonology: 'morphology',
    antonym: 'semantic', hypernym: 'semantic', hyponym: 'semantic',
    synonym: 'semantic', meronym: 'semantic',
    related: 'related', part: 'related', phrase_part: 'related'
};
for (const t in EXPECT_GROUP) {
    ok(typeGroup(t) === EXPECT_GROUP[t], 'typeGroup(' + t + ') == ' + EXPECT_GROUP[t]);
}
ok(typeGroup('nonexistent_type_xyz') === 'related', '未知类型落 related（灰）');

console.log('=== 2) 每个旧类型色都归进某组（不许有孤儿静默落灰） ===');
const orphans = Object.keys(NODE_COLORS).filter(k => k !== 'default' && !(k in RELATION_GROUPS));
ok(orphans.length === 0, 'NODE_COLORS 里 ' + Object.keys(NODE_COLORS).length +
    ' 个键全部有 RELATION_GROUPS 归宿（孤儿：' + (orphans.join(',') || '无') + '）');

console.log('=== 3) 取到的色值：五组各就各位 ===');
ok(getNodeColor('center') === '#e24b4a', '中心词 = 红 #e24b4a');
ok(getNodeColor('etymology') === '#27ae60', '词源链 = 绿 #27ae60');
ok(getNodeColor('derivation') === '#e67e22', '构词(derivation) = 橙 #e67e22');
ok(getNodeColor('antonym') === '#378add', '语义(antonym) = 蓝 #378add');
ok(getNodeColor('related') === '#888780', '其他 = 灰 #888780');
ok(getEdgeColor('etymology') === '#27ae60', '边：词源链 = 绿');

console.log('=== 4) 五组颜色两两不同（主链必须和派生分得开） ===');
const vals = Object.values(GROUPS);
ok(new Set(vals).size === 5, 'NODE_GROUP_COLORS 共 ' + vals.length + ' 组、' + new Set(vals).size + ' 个不同色');
ok(GROUPS.etymology !== GROUPS.morphology, '词源链绿 ≠ 构词橙（主链可辨）');

console.log('=== 5) index.html 常驻图例与这 5 色逐字一致 ===');
const html = fs.readFileSync(HTML, 'utf8');
const legendBlock = (html.match(/graph-legend-persistent[\s\S]*?<div id="cy-graph"/g) || [''])[0];
const wantColors = [GROUPS.center, GROUPS.etymology, GROUPS.morphology, GROUPS.semantic, GROUPS.related];
for (const c of wantColors) {
    ok(legendBlock.indexOf(c) !== -1, '常驻图例含 ' + c);
}
ok((html.match(/graph-legend-persistent/g) || []).length >= 1, '存在常驻图例（渲染后仍可见）');

console.log('=== 6) graph-module.js 词源链边加粗 ===');
function stripComments(src) {
    return src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/\/\/[^\n]*/g, ' ');
}
const gm = stripComments(fs.readFileSync(path.join(JS, 'graph-module.js'), 'utf8'));
ok(gm.indexOf("=== 'etymology' ? 2.5 : 1.2") !== -1, '边宽：词源链 2.5 / 其余 1.2（主链加粗）');

console.log('=== 7) 侧栏也走 5 组色（与画布一致）===');
// V11.121 后：getRelationColor 从 app.js 拆到 relation-module.js，判据跟着搬。
const relmod = fs.readFileSync(path.join(JS, 'relation-module.js'), 'utf8');
ok(relmod.indexOf('NODE_GROUP_COLORS[typeGroup(type)]') !== -1,
    'getRelationColor 走 typeGroup + NODE_GROUP_COLORS（侧栏与画布同色）');
ok(relmod.indexOf('return NODE_COLORS[type] || NODE_COLORS.default;') !== -1,
    '逐类 NODE_COLORS 只作为兜底保留（不是唯一来源）');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项全部通过' + (fail ? '' : '，' + fail + ' 项失败'));
process.exit(fail === 0 ? 0 : 1);
