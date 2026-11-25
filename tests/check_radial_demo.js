/**
 * check_radial_demo.js —— 径向原型页的**接线**断言（V11.110 起，V11.113 改成三级拓扑）
 *
 * 为什么要这一层：`radial-categories.js` / `radial-layout.js` 全绿**不代表页面上点得动**
 * （V11.97 吃过「模块全对、接线漏一步、界面静默没变化」）。这里把
 * `radial-demo.html` 的内联脚本用假 DOM + **有状态的假 cytoscape** + 假 fetch 真跑一遍。
 *
 * 假 cy 有状态（add 真入表、remove 真清空），否则「建了哪些元素、边连到谁」断言不了。
 *
 * 退出码 0 = 全过；1 = 有失败。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const JS = path.join(ROOT, 'frontend', 'vue_latest', 'js');
const PAGE = path.join(ROOT, 'frontend', 'vue_latest', 'radial-demo.html');

let pass = 0;
let fail = 0;
function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

/* ---------- 假 DOM ---------- */
function makeEl(id) {
    return {
        id: id, textContent: '', innerHTML: '', value: id === 'word' ? 'biology' : '',
        disabled: false, _on: {},
        addEventListener: function (ev, fn) { (this._on[ev] = this._on[ev] || []).push(fn); },
        fire: function (ev, arg) { (this._on[ev] || []).forEach(function (fn) { fn(arg || {}); }); }
    };
}
const els = {};
['word', 'go', 'back', 'crumb', 'cy', 'stat'].forEach(id => { els[id] = makeEl(id); });
const docHandlers = {};
const document = {
    getElementById: (id) => els[id] || (els[id] = makeEl(id)),
    addEventListener: (ev, fn) => { (docHandlers[ev] = docHandlers[ev] || []).push(fn); }
};

/* ---------- 有状态的假 cytoscape ---------- */
function makeCy() {
    const nodes = {};
    const edges = [];
    const tap = [];
    const elOf = (id) => {
        const rec = nodes[id];
        if (!rec) return { length: 0 };
        return {
            length: 1, id: () => id,
            data: (k) => (k === undefined ? rec.data : rec.data[k]),
            style: () => 'element', hasClass: () => false,
            position: (p) => { if (p) { rec.x = p.x; rec.y = p.y; } return { x: rec.x, y: rec.y }; },
            width: () => 100
        };
    };
    return {
        _nodes: nodes, _edges: edges, _tap: tap,
        on: (ev, sel, fn) => { if (ev === 'tap' && sel === 'node') tap.push(fn); },
        add: (list) => {
            (Array.isArray(list) ? list : [list]).forEach(el => {
                if (el.group === 'edges') {
                    edges.push({ id: el.data.id, source: el.data.source, target: el.data.target, data: el.data });
                } else {
                    nodes[el.data.id] = {
                        data: Object.assign({}, el.data),
                        x: el.position ? el.position.x : 0,
                        y: el.position ? el.position.y : 0
                    };
                }
            });
        },
        elements: () => ({
            remove: () => { Object.keys(nodes).forEach(k => delete nodes[k]); edges.length = 0; },
            length: Object.keys(nodes).length + edges.length
        }),
        nodes: () => ({
            length: Object.keys(nodes).length,
            forEach: (cb) => Object.keys(nodes).forEach(id => cb(elOf(id)))
        }),
        getElementById: elOf,
        fit: () => {},
        layout: () => ({ run: () => {} })
    };
}
let CY = makeCy();

/* ---------- 假 fetch：biology 10 类（真实分布），bios 一类 ---------- */
function mk(n, tag) { const a = []; for (let i = 0; i < n; i++) a.push({ target: tag + i }); return a; }
const FIXTURE = {
    biology: {
        hyponym: mk(83, 'hyp'), related: mk(80, 'rel'), meronym: mk(62, 'mer'),
        etymology_relation: mk(20, 'ety'), morphophonology: mk(10, 'mph'), hypernym: mk(8, 'hpr'),
        derivation: mk(6, 'drv'), synonym: mk(3, 'syn'), antonym: mk(2, 'ant'), inflection: mk(1, 'inf')
    },
    bios: { derivation: [{ target: 'biography' }, { target: 'biologic' }] }
};
const fetched = [];
function fakeFetch(url) {
    const w = decodeURIComponent(String(url).split('/api/word/')[1] || '');
    fetched.push(w);
    return Promise.resolve({ json: () => Promise.resolve({ relations_flat: FIXTURE[w] || {} }) });
}

/* ---------- 装配 ---------- */
// 沙盒（含 Vue 桩）走统一构造器：utils.js 在加载期就会用 Vue.ref，
// 自己手写沙盒会在第一个断言之前崩掉（V11.130 修）。
const sandbox = require('./_js_sandbox')({
    Math: Math, JSON: JSON, Promise: Promise,
    Object: Object, Array: Array, String: String, Number: Number, Date: Date,
    document: document, fetch: fakeFetch, cytoscape: () => CY,
    setTimeout: setTimeout
});
vm.createContext(sandbox);
['constants.js', 'utils.js', 'radial-layout.js', 'radial-categories.js'].forEach(f => {
    vm.runInContext(fs.readFileSync(path.join(JS, f), 'utf8'), sandbox, { filename: f });
});

const html = fs.readFileSync(PAGE, 'utf8');
const blocks = html.match(/<script>([\s\S]*?)<\/script>/g) || [];
if (!blocks.length) { console.log('!! 页面里没找到内联 <script>'); process.exit(1); }
const inline = blocks[blocks.length - 1].replace(/^<script>/, '').replace(/<\/script>$/, '');
const flush = () => new Promise(r => setTimeout(r, 0));

(async function main() {
    console.log('=== §1 内联脚本能跑通 ===');
    try {
        vm.runInContext(inline, sandbox, { filename: 'radial-demo.html:inline' });
        ok(true, '脚本执行没有抛错');
    } catch (e) {
        ok(false, '脚本执行抛错：' + e.message);
        process.exit(1);
    }
    await flush();

    console.log('=== §2 首屏：三级拓扑（中心 → 方框 → 词）===');
    ok(fetched[0] === 'biology', '首屏取 biology 的关系词');
    const ids = Object.keys(CY._nodes);
    const hubs = ids.filter(id => id.indexOf('__hub__') === 0);
    ok(hubs.length === 10, '建出 10 个类别方框（biology 有 10 种关系），实际 ' + hubs.length);
    ok(CY._nodes.biology && CY._nodes.biology.x === 0 && CY._nodes.biology.y === 0, '中心词在原点');
    const fromCenter = CY._edges.filter(e => e.source === 'biology');
    ok(fromCenter.length === 10 && fromCenter.every(e => e.target.indexOf('__hub__') === 0),
        '中心发出的 ' + fromCenter.length + ' 条边**全部**连到方框（不直连具体的词）');
    ok(CY._edges.filter(e => e.source === 'biology' && e.data.kind === 'leafedge').length === 0,
        '没有任何「中心 → 词」的边');
    const leafEdges = CY._edges.filter(e => e.data.kind === 'leafedge');
    ok(leafEdges.length === 48 && leafEdges.every(e => e.source.indexOf('__hub__') === 0),
        '叶子边 ' + leafEdges.length + ' 条，源端点全部是方框');
    ok(CY._nodes[hubs[0]].data.label.indexOf('下位词') === 0,
        '方框上是关系类别中文名：' + CY._nodes[hubs[0]].data.label);
    ok(els.crumb.innerHTML.indexOf('biology') !== -1, '面包屑写上了中心词');
    ok(els.back.disabled === true, '首屏「返回」是灰的');
    ok(els.stat.textContent.indexOf('类别 10') !== -1, '底部统计写出类别数：' + els.stat.textContent.slice(0, 40));

    console.log('=== §3 点方框 = 折叠这一类 ===');
// 先断言「处理器真的注册上了」——否则下面的点击全是空转（V11.97 的教训：
// 接线断了的时候，守卫不能靠「反正点什么都没反应」通过）
ok(CY._tap.length === 1, '注册了一个 tap 处理器（实际 ' + CY._tap.length + '）');
const tapNode = (d) => { if (CY._tap[0]) CY._tap[0]({ target: { data: () => d } }); };
    const before = Object.keys(CY._nodes).length;
    tapNode({ kind: 'hub', hubKey: 'hyponym' });
    await flush();
    const after = Object.keys(CY._nodes);
    ok(after.indexOf('__hub__hyponym') !== -1, '折叠后**方框还在**');
    ok(after.filter(id => CY._nodes[id].data.hubKey === 'hyponym' && id.indexOf('__hub__') !== 0).length === 0,
        '该类叶子全撤（0 个）');
    ok(after.length < before, '节点变少（' + before + ' → ' + after.length + '）');

    console.log('=== §4 点词 = 换中心（三级结构跟着换）===');
    const n0 = fetched.length;
    tapNode({ kind: 'leaf', id: 'biography' });
    await flush();
    ok(fetched.length === n0 + 1 && fetched[fetched.length - 1] === 'biography', '点了 biography 就去取它的关系词');
    ok(els.crumb.innerHTML.indexOf('biography') !== -1 && els.crumb.innerHTML.indexOf('biology') !== -1,
        '面包屑 biology → biography');
    ok(els.back.disabled === false, '「返回」亮了');
    const hubs2 = Object.keys(CY._nodes).filter(id => id.indexOf('__hub__') === 0);
    ok(hubs2.length === 0, 'biography 没有关系数据 → 没有方框（不编造）');
    ok(CY._nodes.biography && CY._nodes.biography.x === 0, '中心换成 biography');

    console.log('=== §5 返回：不重新请求 ===');
    const n1 = fetched.length;
    els.back.fire('click');
    await flush();
    ok(fetched.length === n1, '返回没有发新请求（数据在历史里）');
    ok(els.crumb.innerHTML.indexOf('biology') !== -1, '面包屑退回 biology');
    ok(Object.keys(CY._nodes).filter(id => id.indexOf('__hub__') === 0).length === 10, '10 个方框回来了');
    ok(els.back.disabled === true, '退到底，「返回」又变灰');

    console.log('=== §6 Esc 也能返回 ===');
    tapNode({ kind: 'leaf', id: 'biography' });
    await flush();
    ok(els.back.disabled === false, '先再钻一层');
    (docHandlers.keydown || []).forEach(fn => fn({ key: 'Escape' }));
    await flush();
    ok(els.crumb.innerHTML.indexOf('biography') === -1, 'Esc 退回去了');

    console.log('=== §7 换词 = 新的一轮（历史清空）===');
    tapNode({ kind: 'leaf', id: 'biography' });
    await flush();
    els.word.value = 'bios';
    els.go.fire('click');
    await flush();
    ok(fetched[fetched.length - 1] === 'bios', '换词去取 bios');
    ok(els.back.disabled === true, '换词后历史清空（返回变灰）');
    ok(els.crumb.innerHTML.indexOf('biography') === -1, '面包屑从 bios 重新开始');

    console.log('\n======================================================================');
    console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
    process.exit(fail === 0 ? 0 : 1);
})().catch(e => {
    console.log('!! 验证段自己抛错：' + (e && e.stack || e));
    process.exit(1);
});
