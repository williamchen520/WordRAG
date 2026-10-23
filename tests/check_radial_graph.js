/**
 * check_radial_graph.js —— 「主图谱里的径向模式」接线与行为的无头断言（V11.111）
 *
 * 两层：
 *   §A 行为层：拿**假 ctx + 假 cytoscape** 真调 `createGraphModule(ctx)` 之后暴露的
 *      `applyRadialLayout()`，看它是不是真把节点摆成环、真跳过被过滤的节点、
 *      真把放不下的藏起来并报数。状态机那 51 项只保证「算得对」，
 *      保证不了「主图谱这条胶水粘对了」。
 *   §B 结构层：几处只能读代码才能确认的东西（runLayout 的分支顺序、双击分支、
 *      换中心压历史、换词清历史）—— 与 check_graph_filter.py 同一套做法。
 *
 * 退出码 0 = 全过；1 = 有失败。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const JS = path.join(ROOT, 'frontend', 'vue_latest', 'js');

let pass = 0;
let fail = 0;
function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

/* ================= 假 cytoscape ================= */
let displayState = null;     // id -> 'element' | 'none'
let positions = null;        // id -> {x,y}
let fitted = 0;

function makeNode(id, data, display) {
    return {
        id: () => id,
        data: (k) => (k === undefined ? data : data[k]),
        style: (k, v) => {
            if (k === 'display' && v !== undefined) displayState[id] = v;
            return (k === 'display') ? (displayState[id] || display || 'element') : undefined;
        },
        hasClass: () => false,
        neighborhood: () => ({ length: 0, forEach: () => {} }),
        position: (p) => { if (p) positions[id] = p; return positions[id]; },
        width: () => (data.__w || 100)
    };
}

function makeCy(nodes) {
    const byId = {};
    nodes.forEach(n => { byId[n.id()] = n; });
    return {
        nodes: () => ({ forEach: (cb) => nodes.forEach(cb), length: nodes.length, style: () => {} }),
        getElementById: (id) => (byId[id] ? Object.assign({ length: 1 }, byId[id]) : { length: 0 }),
        elements: () => ({ remove: () => {}, length: nodes.length }),
        fit: () => { fitted += 1; },
        layout: () => ({ run: () => {} }),
        zoom: () => 1,
        container: () => ({ clientWidth: 900, clientHeight: 700 }),
        animate: () => {},
        on: () => {}
    };
}

const ref = (v) => ({ value: v });

function makeCtx(cy) {
    return {
        displayDepth: ref(2), edgeFocusMode: ref(false), edgeStyle: ref('normal'),
        error: ref(''), filterRelationType: ref('all'), fisheyeEnabled: ref(false),
        fullNetworkMode: ref(false), graphReady: ref(true),
        graphExportMsg: ref(''), graphExportErr: ref(false),
        loading: ref(false), nodeInfoLoading: ref(false), nodeInfoVisible: ref(false),
        physicsEnabled: ref(false), searchWord: ref('biology'),
        selectedRelationTypes: ref([]), filterActive: ref(false),
        wordInfo: ref({ word: 'biology' }),
        radialMode: ref(true), radialCanGoBack: ref(false), radialCrumb: ref(''),
        relationTypeName: (t) => t,
        graphStats: { ringHidden: 0 },
        cy: cy,
        currentCenterWord: 'biology',
        expandedNodeSet: new Set(['biology']),
        nodeDepthMap: { biology: 0 },
        nodeInfoData: ref({ word: '' })
    };
}

/* ================= 装配 ================= */
const sandbox = {
    window: {}, console: console, Math: Math, JSON: JSON, Promise: Promise,
    Object: Object, Array: Array, String: String, Number: Number, Date: Date,
    document: { getElementById: () => null, createElement: () => ({ style: {}, appendChild: () => {} }), body: { appendChild: () => {}, removeChild: () => {} }, addEventListener: () => {} },
    setTimeout: setTimeout, clearTimeout: clearTimeout
};
vm.createContext(sandbox);
['constants.js', 'utils.js', 'radial-layout.js', 'radial-state.js'].forEach(f => {
    vm.runInContext(fs.readFileSync(path.join(JS, f), 'utf8'), sandbox, { filename: f });
});
vm.runInContext(fs.readFileSync(path.join(JS, 'graph-module.js'), 'utf8'), sandbox, { filename: 'graph-module.js' });

if (typeof sandbox.window.createGraphModule !== 'function') {
    console.log('!! graph-module.js 没导出 createGraphModule');
    process.exit(1);
}

function buildScene() {
    displayState = {};
    positions = {};
    fitted = 0;
    const nodes = [
        makeNode('biology', { label: 'biology', type: 'center', __w: 110 }),
        makeNode('bios', { label: 'bios', type: 'etymology_relation' }),
        makeNode('logos', { label: 'logos', type: 'etymology_relation' }),
        makeNode('biologist', { label: 'biologist', type: 'derivation' }),
        makeNode('life science', { label: 'life science', type: 'synonym' }),
        makeNode('physics', { label: 'physics', type: 'antonym' })
    ];
    return { nodes: nodes, cy: makeCy(nodes) };
}

/* ================= §A 行为层 ================= */
console.log('=== §A1 打开径向：中心在原点、每个关系词都落在环上 ===');
const sc1 = buildScene();
const ex1 = sandbox.window.createGraphModule(makeCtx(sc1.cy));
const applied = ex1.applyRadialLayout();
ok(applied === true, 'applyRadialLayout() 返回 true（真的摆了，不是空转）');
ok(positions.biology && positions.biology.x === 0 && positions.biology.y === 0,
    '中心词摆在原点 (0,0)');
const leaves = ['bios', 'logos', 'biologist', 'life science', 'physics'];
const allOnRing = leaves.every(id => positions[id] && Math.abs(Math.hypot(positions[id].x, positions[id].y) - 0) > 1);
ok(allOnRing, '所有关系词都被赋予了非原点坐标（真的排了）');
const radii = leaves.map(id => Math.round(Math.hypot(positions[id].x, positions[id].y)));
ok(radii.every(r => r > 150 && r < 700), '半径在合理区间（200~460 自适应）：' + radii.join('/'));
ok(fitted >= 1, '摆完调用了 fit()（不然图会跑出视野）');

console.log('=== §A2 落位 == 布局输出（胶水不许自己发挥）===');
// 判据不是「同组角度差很小」—— 同组只有 2 个词时布局会把它们放在扇区两端（差 2.35 rad），
// 那是对的（扇区按节点数加权）。真正的胶水性质是：**画布上的坐标 == computeRadialLayout 的输出**。
const spec1 = sandbox.buildRadialSpecFromNodes('biology', sc1.nodes
    .filter(n => n.id() !== 'biology')
    .map(n => ({ id: n.id(), label: n.data('label'), type: n.data('type') })));
const res1 = sandbox.computeRadialLayout(spec1);
let glueOk = true, worst = '';
res1.groups.forEach(g => {
    g.nodes.forEach(nd => {
        const p = positions[nd.id];
        if (!p || Math.abs(p.x - nd.x) > 1e-6 || Math.abs(p.y - nd.y) > 1e-6) {
            glueOk = false;
            worst = g.key + '/' + nd.id + ' 画在 ' + JSON.stringify(p) + ' 期望 ' + nd.x.toFixed(2) + ',' + nd.y.toFixed(2);
        }
    });
});
ok(glueOk, '每个节点的坐标与布局输出逐位一致' + (glueOk ? '' : '（反例：' + worst + '）'));
// 再确认「每个节点确实落在自己组的扇区里」（拿布局输出反查组的角区间）
let inSector = true;
res1.groups.forEach(g => {
    g.nodes.forEach(nd => {
        if (nd.angle < g.startAngle - 1e-9 || nd.angle > g.endAngle + 1e-9) inSector = false;
    });
});
ok(inSector, '每个节点落在自己语义组的扇区里（etymology/morphology/semantic 各占一段）');
ok(res1.groups.length === 3, '三组都进了布局（etymology / morphology / semantic）：' + res1.groups.map(g => g.key).join(','));

console.log('=== §A2b 同组聚在同一扇区、组与组之间有间隔 ===');
const groupOf = (id) => sandbox.typeGroup(
    (sc1.nodes.filter(n => n.id() === id)[0].data('type')));
const angles = {};
leaves.forEach(id => { angles[id] = Math.atan2(positions[id].y, positions[id].x); });
const gBios = groupOf('bios'), gLogos = groupOf('logos'), gDer = groupOf('biologist');
ok(gBios === gLogos && gBios !== gDer, '同类（bios/logos）与异类（biologist）确实分在不同组');
const sectOf = (key) => res1.groups.filter(g => g.key === key)[0];
ok(!!sectOf(gBios) && !!sectOf(gDer) && sectOf(gBios).endAngle <= sectOf(gDer).startAngle + 1e-9,
    '两个组的扇区不重叠、且按 groupOrder 排列（etymology 在 morphology 之前）');
ok(Math.abs(angles.biologist - angles.bios) > 0.2,
    '异组的角度差明显（' + Math.abs(angles.biologist - angles.bios).toFixed(2) + ' rad），扇区被分开了');

console.log('=== §A3 被过滤（display:none）的节点不占角度 ===');
const sc2 = buildScene();
sc2.nodes.filter(n => n.id() === 'physics')[0].style('display', 'none');   // 模拟多选筛选把它藏了
positions = {};
const ex2 = sandbox.window.createGraphModule(makeCtx(sc2.cy));
ex2.applyRadialLayout();
ok(positions.physics === undefined, '被藏起来的节点没有拿到新坐标（不参与布角度）');
ok(positions.bios && positions.logos, '其余节点照常摆放');
// 少了 1 个节点 → 环上密度更低 → 至少不和「含 physics」时一模一样
console.log('=== §A4 放不下的必须藏起来并报数（不许留在原位装样子）===');
const sc3 = buildScene();
for (let i = 0; i < 60; i++) {
    sc3.nodes.push(makeNode('w' + i, { label: 'word' + i, type: 'synonym' }));
}
const cy3 = makeCy(sc3.nodes);
positions = {};
displayState = {};
const ctx3 = makeCtx(cy3);
const ex3 = sandbox.window.createGraphModule(ctx3);
ex3.applyRadialLayout();
const hiddenIds = Object.keys(displayState).filter(k => displayState[k] === 'none');
ok(ctx3.graphStats.ringHidden === hiddenIds.length,
    '报出的 ringHidden(' + ctx3.graphStats.ringHidden + ') = 真被藏起来的个数(' + hiddenIds.length + ')');
ok(hiddenIds.length > 0, '61 个关系词在 2 环上限下确实放不下（藏了 ' + hiddenIds.length + ' 个）');
ok(Object.keys(positions).length + hiddenIds.length >= 61,
    '放下的 + 藏起来的 >= 61（一个都没有凭空消失）');

console.log('=== §A5 开关：关掉径向就把历史清空（避免「返回」跨模式乱跳）===');
const sc4 = buildScene();
const ctx4 = makeCtx(sc4.cy);
const ex4 = sandbox.window.createGraphModule(ctx4);
ctx4.radialCanGoBack.value = true;
ex4.toggleRadialMode();      // true -> false
ok(ctx4.radialMode.value === false, '开关被切到 false');
ok(ctx4.radialCanGoBack.value === false, '关掉后「上一级」变灰（历史已清）');

/* ================= §B 结构层 ================= */
console.log('=== §B 接线：分支顺序与关键调用 ===');
const srcGraph = fs.readFileSync(path.join(JS, 'graph-module.js'), 'utf8').replace(/\r\n/g, '\n');
const srcApp = fs.readFileSync(path.join(JS, 'app.js'), 'utf8').replace(/\r\n/g, '\n');
const srcTpl = fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'index.html'), 'utf8').replace(/\r\n/g, '\n');

const iRun = srcGraph.indexOf('var runLayout = function()');
const iReset = srcGraph.indexOf("style('display', 'element');\n            if (ctx.graphStats) ctx.graphStats.ringHidden = 0;");
const iStar = srcGraph.indexOf('var hubId = starHubId();');
// 判「复位与星形环之间确实有径向分支」，不判那几行的缩进长什么样
// （判字符串形状的话，改个缩进守卫就红，等于用守卫禁止重构）。
const iRadial = (iReset >= 0) ? srcGraph.indexOf('radialMode.value', iReset) : -1;
ok(iRun >= 0 && iReset > iRun && iRadial > iReset && iStar > iRadial,
    'runLayout 顺序：复位 display → 径向分支 → 星形环（径向优先，且不复位就排会带着旧隐藏）');

const iDbl = srcGraph.indexOf("on('dbltap', 'node'");
const iDblExpand = srcGraph.indexOf('expandNode(nodeId);', iDbl);
const dblSeg = (iDbl >= 0 && iDblExpand > iDbl) ? srcGraph.slice(iDbl, iDblExpand) : '';
ok(iDbl >= 0 && dblSeg.indexOf('radialMode.value') > 0 && dblSeg.indexOf('setRadialCenter(nodeId)') > 0,
    '双击处理器里：在 expandNode 之前先判 radialMode 并换中心（不是无脑展开）');

const iCenter = srcGraph.indexOf('var setRadialCenter = function(nodeId)');
const iPush = srcGraph.indexOf('radialHistory.push(', iCenter);
const iRender = srcGraph.indexOf('renderGraph(nodeId, data);', iCenter);
ok(iPush > iCenter && iRender > iPush, '换中心：先压历史再重画（顺序反了「返回」就丢当前这一级）');

const iBack = srcGraph.indexOf('var radialBack = function()');
const iBackSeg = srcGraph.slice(iBack, iBack + 500);
ok(iBackSeg.indexOf('radialHistory.pop()') > 0, '返回：从历史栈里取（pop）');
ok(iBackSeg.indexOf('renderGraph(prev.word, prev.data)') > 0, '返回：用缓存的 data 重画（不重新请求）');
ok(iBackSeg.indexOf('WordAPI') === -1, '返回这条路上没有 WordAPI 调用（确实不发请求）');

ok(srcGraph.indexOf("if (n.style('display') === 'none') return;") > 0,
    '布角度前跳过 display:none 的节点');
ok(srcGraph.indexOf("n.hasClass('hidden')") > 0, '也跳过带 hidden 类的节点（多选筛选走的是这个）');

const iToggle = srcApp.indexOf('var radialMode = ref(false);');
ok(iToggle > 0, 'app.js 里有 radialMode ref');
ok(/ctx\.radialMode = |radialMode: radialMode,/.test(srcApp), 'radialMode 进了 ctx');
ok(srcApp.indexOf('if (resetRadialHistory) resetRadialHistory();') > 0,
    '换词时清空换中心历史（否则「返回」会退回上一个搜索词）');

ok(srcTpl.indexOf('@click="toggleRadialMode"') > 0, '工具栏有径向开关');
ok(srcTpl.indexOf('@click="radialBack"') > 0 && srcTpl.indexOf(':disabled="!radialCanGoBack"') > 0,
    '有「上一级」按钮，且栈空时禁用');
ok(srcTpl.indexOf('radialCrumb') > 0, '有面包屑');
ok(srcTpl.indexOf('@click="setRadialCenter(nodeInfoData.word)"') > 0,
    '节点信息框里有「以它为中心」按钮（双击之外的第二条路，不用猜）');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
