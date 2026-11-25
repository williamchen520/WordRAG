/**
 * check_radial_graph.js —— 主图谱「径向模式」接线与行为的无头断言（V11.111 起 / V11.112 改成三级）
 *
 * 两层：
 *   §A 行为层：拿**假 ctx + 有状态的假 cytoscape** 真调 `createGraphModule(ctx)` 之后暴露的
 *      `applyRadialLayout()` / `toggleRadialCategory()`，看它是不是真建出了
 *      **中心 → 类别方框 → 词** 这个三段结构、真按扇区摆、真折叠、真报数。
 *   §B 结构层：几处只能读代码才能确认的东西（分支顺序、双击分支、压栈顺序、返回不请求、
 *      方框点击不许弹信息框）。与 check_graph_filter.py 同一套做法。
 *
 * 假 cy 是**有状态**的：`add()` 真往表里塞、`elements().remove()` 真清空，
 * 否则「建了哪些元素、边连到谁」根本断言不了（V11.111 那版假 cy 只记了个数组）。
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

/* ================= 有状态的假 cytoscape ================= */
function makeCy() {
    const nodes = {};   // id -> {data, x, y, display}
    const edges = [];   // {id, source, target, data}
    const tap = [];
    // V11.117：视口状态。`fit()` 会把它重置成全图（像真 cytoscape 一样），
    // 于是「折叠一次会不会把 zoom 打回去」才有东西可断言。
    let view = { zoom: 0.55, pan: { x: 0, y: 0 } };
    let fits = 0;

    function nodeEl(id) {
        const rec = nodes[id];
        if (!rec) return { length: 0 };
        return {
            length: 1,
            id: () => id,
            data: (k) => (k === undefined ? rec.data : rec.data[k]),
            style: (k, v) => {
                if (k === 'display' && v !== undefined) rec.display = v;
                return k === 'display' ? (rec.display || 'element') : undefined;
            },
            hasClass: () => false,
            neighborhood: () => ({ length: 0, forEach: () => {} }),
            position: (p) => { if (p) { rec.x = p.x; rec.y = p.y; } return { x: rec.x, y: rec.y }; },
            width: () => 100,
            // V11.114：updateGraphStats 靠它区分「画出来的」与「被藏起来的」——
            // 假 cy 少了这个方法，测的就是假的「统计没问题」。
            visible: () => rec.display !== 'none'
        };
    }

    return {
        _nodes: nodes,
        _edges: edges,
        on: (ev, sel, fn) => { if (ev === 'tap' && sel === 'node') tap.push(fn); },
        _tap: tap,
        nodes: () => ({
            length: Object.keys(nodes).length,
            forEach: (cb) => Object.keys(nodes).forEach(id => cb(nodeEl(id))),
            style: () => {}
        }),
        edges: () => ({
            length: edges.length,
            forEach: (cb) => edges.forEach(e => cb({
                data: (k) => (k === undefined ? e.data : e.data[k]),
                visible: () => true
            }))
        }),
        getElementById: (id) => nodeEl(id),
        add: (list) => {
            (Array.isArray(list) ? list : [list]).forEach(el => {
                if (el.group === 'edges') {
                    edges.push({ id: el.data.id, source: el.data.source, target: el.data.target, data: el.data });
                } else {
                    nodes[el.data.id] = {
                        data: Object.assign({}, el.data),
                        x: el.position ? el.position.x : 0,
                        y: el.position ? el.position.y : 0,
                        display: 'element'
                    };
                }
            });
        },
        elements: () => ({
            remove: () => {
                Object.keys(nodes).forEach(k => delete nodes[k]);
                edges.length = 0;
            },
            length: Object.keys(nodes).length + edges.length
        }),
        fit: () => { fits += 1; view = { zoom: 0.55, pan: { x: 0, y: 0 } }; },
        layout: () => ({ run: () => {} }),
        zoom: (v) => {
            if (v && typeof v === 'object' && typeof v.level === 'number') view.zoom = v.level;
            else if (typeof v === 'number') view.zoom = v;
            return view.zoom;
        },
        pan: (p) => { if (p) view.pan = { x: p.x, y: p.y }; return { x: view.pan.x, y: view.pan.y }; },
        _fits: () => fits,
        container: () => ({ clientWidth: 900, clientHeight: 700 })
    };
}

const ref = (v) => ({ value: v });

// 真实形状：biology 的 10 种关系（数字来自 /api/word/biology 实测）
function bioFlat() {
    const mk = (n, tag) => { const a = []; for (let i = 0; i < n; i++) a.push({ target: tag + i }); return a; };
    return {
        hyponym: mk(83, 'hyp'), related: mk(80, 'rel'), meronym: mk(62, 'mer'),
        etymology_relation: mk(20, 'ety'), morphophonology: mk(10, 'mph'), hypernym: mk(8, 'hpr'),
        derivation: mk(6, 'drv'), synonym: mk(3, 'syn'), antonym: mk(2, 'ant'), inflection: mk(1, 'inf')
    };
}

const LABELS = {
    hyponym: '下位词', related: '其他/短语', meronym: '组成部分',
    etymology_relation: '词源关系', morphophonology: '形态音位', hypernym: '上位词',
    derivation: '派生词', synonym: '同义词', antonym: '反义词', inflection: '屈折变化',
    center: '中心词'
};

function makeCtx(cy) {
    return {
        displayDepth: ref(2), edgeFocusMode: ref(false), edgeStyle: ref('normal'),
        error: ref(''), filterRelationType: ref('all'), fisheyeEnabled: ref(false),
        fullNetworkMode: ref(false), graphReady: ref(true),
        graphExportMsg: ref(''), graphExportErr: ref(false),
        loading: ref(false), nodeInfoLoading: ref(false), nodeInfoVisible: ref(false),
        physicsEnabled: ref(false), searchWord: ref('biology'),
        selectedRelationTypes: ref([]), filterActive: ref(false),
        wordInfo: ref({ word: 'biology', relations_flat: bioFlat() }),
        radialMode: ref(true), radialCanGoBack: ref(false), radialCrumb: ref(''),
        relationTypeName: (t) => LABELS[t] || t,
        graphStats: { ringHidden: 0 },
        graphRelationTypes: ref([]),
        cy: cy,
        currentCenterWord: 'biology',
        expandedNodeSet: new Set(['biology']),
        nodeDepthMap: { biology: 0 },
        nodeInfoData: ref({ word: '' })
    };
}

/* ================= 装配 ================= */
// 沙盒（含 Vue 桩）走统一构造器：utils.js 在加载期就会用 Vue.ref，
// 自己手写沙盒会在第一个断言之前崩掉（V11.130 修）。
const sandbox = require('./_js_sandbox')({
    Math: Math, JSON: JSON, Promise: Promise,
    Object: Object, Array: Array, String: String, Number: Number, Date: Date,
    document: {
        getElementById: () => null,
        createElement: () => ({ style: {}, appendChild: () => {} }),
        body: { appendChild: () => {}, removeChild: () => {} },
        addEventListener: () => {}
    },
    setTimeout: setTimeout, clearTimeout: clearTimeout
});
vm.createContext(sandbox);
['constants.js', 'utils.js', 'radial-layout.js', 'radial-categories.js'].forEach(f => {
    vm.runInContext(fs.readFileSync(path.join(JS, f), 'utf8'), sandbox, { filename: f });
});
vm.runInContext(fs.readFileSync(path.join(JS, 'graph-module.js'), 'utf8'), sandbox, { filename: 'graph-module.js' });
if (typeof sandbox.window.createGraphModule !== 'function') {
    console.log('!! graph-module.js 没导出 createGraphModule');
    process.exit(1);
}

/* ================= §A 行为层（三级拓扑） ================= */
console.log('=== §A1 三级拓扑：中心 → 类别方框 → 词（不许叶子直连圆心）===');
const cy1 = makeCy();
const ctx1 = makeCtx(cy1);
const ex1 = sandbox.window.createGraphModule(ctx1);
const applied = ex1.applyRadialLayout();
ok(applied === true, 'applyRadialLayout() 返回 true（真的建了图，不是空转）');

const ids = Object.keys(cy1._nodes);
const hubIds = ids.filter(id => id.indexOf('__hub__') === 0);
ok(hubIds.length === 10, '建出 10 个类别方框（biology 有 10 种关系）');
ok(cy1._nodes.biology && cy1._nodes.biology.x === 0 && cy1._nodes.biology.y === 0,
    '中心词在原点 (0,0)');

// 核心：拓扑！中心只连方框，词只连自己的方框
const fromCenter = cy1._edges.filter(e => e.source === 'biology');
ok(fromCenter.length === 10 && fromCenter.every(e => e.target.indexOf('__hub__') === 0),
    '中心发出的 ' + fromCenter.length + ' 条边**全部**连到方框（一条都不直连具体的词）');
const centerLeaf = cy1._edges.filter(e => e.source === 'biology' && e.data.kind === 'leafedge');
ok(centerLeaf.length === 0, '没有任何「中心 → 词」的边（这正是上一版被否掉的结构）');
const leafEdges = cy1._edges.filter(e => e.data.kind === 'leafedge');
ok(leafEdges.length > 0 && leafEdges.every(e => e.source.indexOf('__hub__') === 0),
    '叶子边共 ' + leafEdges.length + ' 条，源端点**全部**是方框');
ok(leafEdges.every(e => cy1._nodes[e.target] && cy1._nodes[e.source]),
    '每条叶子边的两端都真实存在于图里（没有悬空边）');

console.log('=== §A2 方框在同一圈、叶子在各自扇区的外圈、方框写中文类别名 ===');
const hubPos = hubIds.map(id => ({ id, r: Math.hypot(cy1._nodes[id].x, cy1._nodes[id].y) }));
const hubR = hubPos[0].r;
ok(hubPos.every(h => Math.abs(h.r - hubR) < 1e-6), '10 个方框都在半径 ' + Math.round(hubR) + 'px 的同一圈上');
const leafIds = ids.filter(id => id.indexOf('__hub__') !== 0 && id !== 'biology');
ok(leafIds.length === 48, '叶子 ' + leafIds.length + ' 个（每类前 6：6×7=42 + 3 + 2 + 1）');
const minLeafR = Math.min.apply(null, leafIds.map(id => Math.hypot(cy1._nodes[id].x, cy1._nodes[id].y)));
ok(minLeafR > hubR, '所有叶子都在方框圈的外面（最近 ' + Math.round(minLeafR) + ' > ' + Math.round(hubR) + '）');
ok(cy1._nodes[hubIds[0]].data.label.indexOf('下位词') === 0,
    '方框标签是关系类别中文名：' + cy1._nodes[hubIds[0]].data.label);
ok(/\+/.test(cy1._nodes[hubIds[0]].data.label),
    '画不满的类别在方框上标 +N：' + cy1._nodes[hubIds[0]].data.label);

console.log('=== §A3 点方框 = 折叠这一类（方框还在，扇形收起）===');
const before = Object.keys(cy1._nodes).length;
ex1.toggleRadialCategory('hyponym');
const afterNodes = Object.keys(cy1._nodes);
ok(afterNodes.indexOf('__hub__hyponym') !== -1, '折叠后**方框仍然在**（否则用户就找不到这一类了）');
const hypoLeaves = afterNodes.filter(id => cy1._nodes[id].data.hubKey === 'hyponym' && id.indexOf('__hub__') !== 0);
ok(hypoLeaves.length === 0, '折叠后该类的叶子全部撤掉（0 个）');
ok(afterNodes.length < before, '节点总数变少（' + before + ' → ' + afterNodes.length + '）');
ok(/83/.test(cy1._nodes['__hub__hyponym'].data.label),
    '折叠后仍然报出这一类有多少个：' + cy1._nodes['__hub__hyponym'].data.label);
const otherLeaf = afterNodes.filter(id => cy1._nodes[id].data.hubKey === 'related' && id.indexOf('__hub__') !== 0);
ok(otherLeaf.length > 0, '别的类别不受影响（related 仍有 ' + otherLeaf.length + ' 个词）');

console.log('=== §A4 筛选 = 只看这几类（扇区按可见类别重算）===');
const cy2 = makeCy();
const ctx2 = makeCtx(cy2);
ctx2.filterActive.value = true;
ctx2.selectedRelationTypes.value = ['synonym', 'antonym'];
const ex2 = sandbox.window.createGraphModule(ctx2);
ex2.applyRadialLayout();
const hubs2 = Object.keys(cy2._nodes).filter(id => id.indexOf('__hub__') === 0);
ok(hubs2.length === 2, '只勾了两类 → 只建出 2 个方框（' + hubs2.map(h => h.replace('__hub__', '')).join(',') + '）');
ok(cy2._edges.filter(e => e.source === 'biology').length === 2, '中心只连这 2 个方框');

console.log('=== §A5 关掉径向：清空换中心历史 ===');
// 这里故意用「还没建画布」的 ctx（cy = null）：开关与历史的复位不该依赖画布存在
// （用户可能在图还没画出来时就点了按钮）。「关模式会重建标准图」在 §B 用结构断言覆盖。
const ctx3 = makeCtx(null);
const ex3 = sandbox.window.createGraphModule(ctx3);
ctx3.radialCanGoBack.value = true;
ex3.toggleRadialMode();      // true -> false
ok(ctx3.radialMode.value === false, '开关被切到 false（没有画布也不崩）');
ok(ctx3.radialCanGoBack.value === false, '关掉后「上一级」变灰（历史已清）');

console.log('=== §A6 顶栏统计：径向口径（几类 / 画了几个 / 折了几个）===');
// 这一节存在的理由：V11.113 之前 `graphStats.radial` 算好了却没人读，
// 顶栏一直显示标准图的「节点/边/深度」—— 而径向图里深度恒为 2、节点数被「每类前 6」砍过，
// 那三个数字在径向模式下是**看不懂也读不对**的。
const cy4 = makeCy();
const ctx4 = makeCtx(cy4);
const ex4 = sandbox.window.createGraphModule(ctx4);
ex4.applyRadialLayout();
const st = ctx4.graphStats.radial;
ok(!!st, 'applyRadialLayout 之后 graphStats.radial 有值（不是只算了不写）');
ok(st.keptTypes === 10 && st.perCategory === 6, '10 类、每类前 6（用户定的默认值）');
ok(st.drawn === 48, '画出来 48 个词（6×7=42 + 3 + 2 + 1）');
ok(st.folded === 227 && st.drawn + st.folded === st.totalWords,
    '折起 ' + st.folded + ' 个，画+折 = ' + st.totalWords + '（一个词都不许凭空消失）');
ok(st.droppedTypes === 0, 'biology 只有 10 类，没到 14 类上限 → droppedTypes 0');

// 关键：顶栏的数字必须等于**画布上真实的元素数**（数字和画面打架正是 V11.48 要防的）
ok(ctx4.graphStats.nodes === Object.keys(cy4._nodes).length,
    '顶栏节点数 ' + ctx4.graphStats.nodes + ' == 画布上真实节点数 ' + Object.keys(cy4._nodes).length);
ok(ctx4.graphStats.edges === cy4._edges.length,
    '顶栏边数 ' + ctx4.graphStats.edges + ' == 画布上真实边数 ' + cy4._edges.length);
ok(ctx4.graphStats.depth === 2, '深度 2（中心 → 方框 → 词，正好三级）');
ok(cy4._edges.every(e => e.data.relation === e.data.type),
    '每条边都带 relation（少了它，多选面板从边上收不到类型，选项会被清空）');

// 折叠一类：数字要跟着动，而且仍然和画布一致
ex4.toggleRadialCategory('hyponym');
const st2 = ctx4.graphStats.radial;
ok(st2.drawn === 42 && st2.folded === 233, '折叠「下位词」后：画 42、折 233');
ok(ctx4.graphStats.nodes === Object.keys(cy4._nodes).length
   && ctx4.graphStats.edges === cy4._edges.length,
    '折叠后顶栏数字仍然等于画布真实元素数（' + ctx4.graphStats.nodes + ' / ' + ctx4.graphStats.edges + '）');

// 径向模式下**不许**用「图上那几条边」重写关系类型清单（那会把没画的类型抹掉）
ctx4.graphRelationTypes.value = ['hyponym', 'related', 'meronym'];
ex4.updateGraphStats();
ok(ctx4.graphRelationTypes.value.join(',') === 'hyponym,related,meronym',
    '径向模式下 updateGraphStats 不动类型清单（否则一进径向就丢类型、再也勾不回来）');
ctx4.radialMode.value = false;
ex4.updateGraphStats();
ok(ctx4.graphRelationTypes.value.length === 10,
    '关掉径向后照旧从边重算（' + ctx4.graphRelationTypes.value.length + ' 种）—— 跳过只发生在径向模式下');

// 布局没能建起来时必须把径向数字清掉（否则顶栏挂着上一轮的假数字）
const ctx5 = makeCtx(makeCy());
const ex5 = sandbox.window.createGraphModule(ctx5);
ctx5.wordInfo.value = { word: 'biology', relations_flat: {} };   // 一条关系都没有
ex5.runLayout();
ok(ctx5.graphStats.radial === null || ctx5.graphStats.radial === undefined,
    '建不出径向图时不等残留上一轮的径向统计（radial = null，模板回落标准口径）');

console.log('=== §A6b 环容量不够时：「画」必须是**真的落到画布上**的个数 ===');
// 真实数据里这一条是会被踩到的：biology 进类别 48 个词、实际只落位 34 个，
// 其余 14 个进 overflow 被藏起来。顶栏若报 48，屏幕上是 34 —— 数字和画面打架。
// 这里造一个 14 类 × 6 的夹具（扇区被切得很窄，必然放不下），断言「报的数 == 画布上的数」。
// ⚠️ 夹具的标签必须像**真词**：上一稿用 `hyp0` / `whole1` 这种 4~6 字符的假标签，
// 按 `radialNodeWidth = max(44, 字符数*6+20)` 算只有 44px，扇区里塞得下 → 溢出 0，
// 于是「有没有溢出」这条根本测不到。真实词库里的词是 `photosynthesis` 这个长度（110px）。
// 这是本项目第四次被「夹具不像真实数据」坑到。
const LONG_WORDS = ['photosynthesis', 'biotechnology', 'microorganism',
    'biogeography', 'biochemistry', 'bioinformatics'];
function longFlat(base, extraTypes) {
    const f = {};
    Object.keys(base).forEach((t, ti) => {
        f[t] = (base[t] || []).slice(0, 6).map((_, i) => ({
            target: LONG_WORDS[(i + ti) % LONG_WORDS.length]
        }));
    });
    // 每个词的 id 不能重复（跨类去重会把重名的吃掉），加个类前缀
    Object.keys(f).forEach(t => { f[t] = f[t].map((x, i) => ({ target: t.slice(0, 2) + '-' + x.target + '-' + i })); });
    (extraTypes || []).forEach(t => {
        f[t] = LONG_WORDS.slice(0, 6).map((w, i) => ({ target: t + '-' + w + '-' + i }));
    });
    return f;
}
const wideFlat = longFlat(bioFlat(), ['holonym', 'coordinate', 'attribute', 'similar_to']);
const cy6 = makeCy();
const ctx6 = makeCtx(cy6);
ctx6.wordInfo.value = { word: 'biology', relations_flat: wideFlat };
const ex6 = sandbox.window.createGraphModule(ctx6);
const ok6 = ex6.applyRadialLayout();
const st3 = ctx6.graphStats.radial;
ok(ok6 === true && st3 && st3.keptTypes === 14, '14 类全部进图（' + (st3 && st3.keptTypes) + '）');
ok(st3.overflow > 0, '这一组确实放不下（溢出了 ' + st3.overflow + ' 个词）—— 没有溢出就测不到这条');
const visibleLeaves6 = Object.keys(cy6._nodes)
    .filter(id => cy6._nodes[id].data.kind === 'leaf' && cy6._nodes[id].display !== 'none').length;
ok(st3.drawn === visibleLeaves6,
    '「画」' + st3.drawn + ' == 画布上真正看得见的叶子 ' + visibleLeaves6 + '（不是「进了类别的词数」）');
ok(st3.drawn + st3.folded === st3.totalWords,
    '画 ' + st3.drawn + ' + 折 ' + st3.folded + ' = 总词数 ' + st3.totalWords + '（画的折的加起来必须是全部）');
const visibleNodes6 = Object.keys(cy6._nodes).filter(id => cy6._nodes[id].display !== 'none').length;
ok(ctx6.graphStats.nodes === visibleNodes6,
    '顶栏节点数 ' + ctx6.graphStats.nodes + ' == 画布上没被藏起来的节点数 ' + visibleNodes6);
ok(ctx6.graphStats.ringHidden === st3.overflow, 'ringHidden ' + ctx6.graphStats.ringHidden + ' 与溢出数一致（两处报的是同一个数）');

console.log('=== §A7 折叠 / 筛选保留视口，只有换中心词才 fit（V11.117）===');
// 用户的原话是「有缩放就够了」。那就不能让折叠把缩放吃掉 —— 实测（CDP 真跑）：
// 入场 zoom 0.546 → 用户放大到 1.0 并 pan(100,60) → 点一个方框折叠 → zoom 0.589、pan 回中。
const cy7 = makeCy();
const ctx7 = makeCtx(cy7);
const ex7 = sandbox.window.createGraphModule(ctx7);
ex7.applyRadialLayout();
ok(cy7._fits() === 1, '首次进入径向 fit 一次（不 fit 的话图可能根本不在视野里）');

cy7.zoom({ level: 1.0 });
cy7.pan({ x: 123, y: 45 });
ok(cy7.zoom() === 1.0 && cy7.pan().x === 123, '假设用户放大到 1.0 并拖到 (123,45)');

ex7.toggleRadialCategory('hyponym');       // 折叠
ok(cy7._fits() === 1, '折叠一类**不再** fit');
ok(cy7.zoom() === 1.0 && cy7.pan().x === 123 && cy7.pan().y === 45,
    '折叠后 zoom / pan 逐位不变（实际 zoom ' + cy7.zoom() + '，pan ' + JSON.stringify(cy7.pan()) + '）');

ex7.toggleRadialCategory('hyponym');       // 展开
ok(cy7._fits() === 1 && cy7.zoom() === 1.0, '展开回来也不 fit（视口一路留在用户手上）');

ctx7.filterRelationType.value = 'synonym'; // 等价于「侧栏点一个关系类型」
ex7.runLayout();
ok(cy7._fits() === 1 && cy7.zoom() === 1.0,
    '改筛选（径向 = 只看这几类）也保留视口（实际 fit 次数 ' + cy7._fits() + '）');

// 换中心词**必须** fit：新词的图可能整个在屏幕外
ctx7.currentCenterWord = 'bios';
ctx7.wordInfo.value = { word: 'bios', relations_flat: bioFlat() };
ex7.applyRadialLayout();
ok(cy7._fits() === 2, '中心词变了 → 重新 fit（实际 ' + cy7._fits() + ' 次）');
ok(cy7.zoom() === 0.55, '换中心后视口被重置成全图（0.55 是假 cy 里 fit 的返回值）');

// 换词搜索（resetRadialHistory）之后，再进径向也要重新 fit
ctx7.currentCenterWord = 'biology';
ex7.resetRadialHistory();
ex7.applyRadialLayout();
ok(cy7._fits() === 3, '换词后重新 fit（resetRadialHistory 把「已 fit 的词」清掉了，实际 ' + cy7._fits() + ' 次）');

/* ================= §B 结构层 ================= */
console.log('=== §B 接线：分支顺序与关键调用 ===');
const srcGraph = fs.readFileSync(path.join(JS, 'graph-module.js'), 'utf8').replace(/\r\n/g, '\n');
const srcCats = fs.readFileSync(path.join(JS, 'radial-categories.js'), 'utf8').replace(/\r\n/g, '\n');
const srcTpl = fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'index.html'), 'utf8').replace(/\r\n/g, '\n');

const iRun = srcGraph.indexOf('var runLayout = function()');
const iReset = srcGraph.indexOf("style('display', 'element');\n            if (ctx.graphStats) ctx.graphStats.ringHidden = 0;");
const iStar = srcGraph.indexOf('var hubId = starHubId();');
const iRadial = (iReset >= 0) ? srcGraph.indexOf('radialMode.value', iReset) : -1;
ok(iRun >= 0 && iReset > iRun && iRadial > iReset && iStar > iRadial,
    'runLayout 顺序：复位 display → 径向分支 → 星形环（径向优先）');

const iTap = srcGraph.indexOf("on('tap', 'node'");
const iTapHub = srcGraph.indexOf("node.data('kind') === 'hub'", iTap);
const iTapInfo = srcGraph.indexOf('showNodeInfo(nodeId, node);', iTap);
ok(iTap >= 0 && iTapHub > iTap && iTapInfo > iTapHub,
    '单击：先判「方框」→ 折叠该类别并 return，**不会**对方框弹释义框');

const iDbl = srcGraph.indexOf("on('dbltap', 'node'");
const iDblExpand = srcGraph.indexOf('expandNode(nodeId);', iDbl);
const dblSeg = (iDbl >= 0 && iDblExpand > iDbl) ? srcGraph.slice(iDbl, iDblExpand) : '';
ok(iDbl >= 0 && dblSeg.indexOf("kind') === 'hub'") > 0 && dblSeg.indexOf('radialMode.value') > 0,
    '双击：方框走折叠、径向下的词走换中心（都不会去 expandNode）');

const iCenter = srcGraph.indexOf('var setRadialCenter = function(nodeId)');
const iPush = srcGraph.indexOf('radialHistory.push(', iCenter);
const iRender = srcGraph.indexOf('renderGraph(nodeId, data);', iCenter);
ok(iPush > iCenter && iRender > iPush, '换中心：先压历史再重画（顺序反了「返回」就丢当前这一级）');
ok(srcGraph.indexOf("indexOf('__hub__') === 0", iCenter) > iCenter,
    '换中心前挡住方框 id（不然会去查「__hub__hyponym」这个词）');

const iBack = srcGraph.indexOf('var radialBack = function()');
const iBackSeg = srcGraph.slice(iBack, iBack + 600);
ok(iBackSeg.indexOf('radialHistory.pop()') > 0, '返回：从历史栈里取（pop）');
ok(iBackSeg.indexOf('renderGraph(prev.word, prev.data)') > 0, '返回：用缓存的 data 重画');
ok(iBackSeg.indexOf('WordAPI') === -1, '返回这条路上没有 WordAPI 调用（确实不发请求）');

const iToggle = srcGraph.indexOf('var toggleRadialMode = function()');
const iToggleSeg = srcGraph.slice(iToggle, iToggle + 700);
ok(iToggleSeg.indexOf('renderGraph(ctx.currentCenterWord, lastGraphData)') > 0,
    '关模式时重建标准图，且用的是缓存的 lastGraphData（不重新查库）');

const iFit = srcGraph.indexOf('if (ctx.currentCenterWord !== radialFittedWord) {');
ok(iFit > 0 && srcGraph.indexOf('radialFittedWord = ctx.currentCenterWord;', iFit) > iFit,
    'applyRadialLayout 只在「中心词变了」时 fit（否则折叠一次就把用户的缩放打回去）');
ok(srcGraph.indexOf('var radialFittedWord = null;') > 0, '有 radialFittedWord 这个「视口是为谁 fit 的」状态');
const iResetR = srcGraph.indexOf('var resetRadialHistory = function()');
ok(srcGraph.slice(iResetR, iResetR + 400).indexOf('radialFittedWord = null') > 0,
    'resetRadialHistory（换词）会把 radialFittedWord 清掉 → 下次进径向重新 fit');

ok(srcGraph.indexOf('res.overflow.forEach') > 0 && srcGraph.indexOf("el.style('display', 'none')") > 0,
    '环里放不下的会被藏起来（不藏就全叠在圆心，看着像毛球）');
ok(srcGraph.indexOf("var hubId = '__hub__' + c.key") > 0, '方框 id 有固定前缀 __hub__（可识别、可挡住）');
ok(srcGraph.indexOf("kind: 'hubedge'") > 0 && srcGraph.indexOf("kind: 'leafedge'") > 0,
    '两种边分开（中心→方框 / 方框→词），样式才能分开');
ok(srcGraph.indexOf('buildRadialCategories(') > 0 && srcCats.indexOf('var buildRadialCategories') > 0,
    '类别由 buildRadialCategories 造（按关系类型，不是 5 个语义组）');
// 只判**这个函数体内**没有回到 5 组映射 —— 文件里别处还有 5 组的老路径（往原型页那条），
// 整文件判「没有 radialGroupOf」等于要求删旧代码，那不是这一版的事。
const iCat = srcCats.indexOf('var buildRadialCategories = function');
const catBody = (iCat >= 0) ? srcCats.slice(iCat, srcCats.indexOf('var ', iCat + 40)) : '';
ok(iCat > 0 && catBody.indexOf('radialGroupOf') === -1,
    'buildRadialCategories 里**不再**按 5 个语义组归类（按关系类型分）');

// V11.114：顶栏统计
const iRunSeg = srcGraph.slice(srcGraph.indexOf('var runLayout = function()'),
                               srcGraph.indexOf('var hubId = starHubId();'));
ok(iRunSeg.indexOf('ctx.graphStats.radial = null') > 0,
    'runLayout 每轮先把径向统计清空（布局退回标准图时不能留着上一轮的数）');
const iStats = srcGraph.indexOf('var updateGraphStats = function()');
const statsBody = srcGraph.slice(iStats, iStats + 2200);
ok(iStats > 0 && statsBody.indexOf('radialMode.value) return') > 0
   && statsBody.indexOf('radialMode.value) return') < statsBody.indexOf('tset'),
    'updateGraphStats：径向模式下在重写类型清单之前就返回（跳过，而不是清空）');
ok(srcGraph.indexOf('ctx.graphStats.nodes = 1 + res.hubs.length + res.leaves.length') > 0
   && srcGraph.indexOf('ctx.graphStats.edges = res.hubs.length + res.leaves.length') > 0,
    '径向的节点/边数按「实际画出来的」算（不沿用标准图的数字）');

ok(srcTpl.indexOf('@click="toggleRadialMode"') > 0, '工具栏有径向开关');
ok(srcTpl.indexOf('radialMode && graphStats.radial') > 0
   && srcTpl.indexOf('graphStats.radial.keptTypes') > 0
   && srcTpl.indexOf('graphStats.radial.drawn') > 0
   && srcTpl.indexOf('graphStats.radial.folded') > 0,
    '顶栏模板有径向口径（类别 / 画 / 折），且由 radialMode 控制');
ok(srcTpl.indexOf('graphStats.radial.perCategory') > 0 && srcTpl.indexOf('graphStats.radial.droppedTypes') > 0,
    '模板写出「每类前 N 个」与「另有 N 类未画」（数字不写死、也不藏起来）');
ok(srcTpl.indexOf('@click="radialBack"') > 0 && srcTpl.indexOf(':disabled="!radialCanGoBack"') > 0,
    '有「上一级」按钮，且栈空时禁用');
ok(srcTpl.indexOf('radialCrumb') > 0, '有面包屑');
ok(srcTpl.indexOf('@click="setRadialCenter(nodeInfoData.word)"') > 0,
    '节点信息框里有「以它为中心」按钮（双击之外的第二条路）');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
