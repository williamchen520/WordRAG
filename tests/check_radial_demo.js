/**
 * check_radial_demo.js —— 径向原型页**接线**的无头断言（V11.110）
 *
 * 为什么要这一步：`radial-state.js` 自身 41 项断言全绿，**不代表页面上点得动**。
 * V11.97 就吃过这个亏 —— 模块全对、ctx 有键、界面静默没变化（"接线三连"漏了第三步）。
 * 这里把 `radial-demo.html` 的内联脚本**真跑一遍**（假 DOM + 假 cytoscape + 假 fetch），
 * 断言「首屏画出中心词」「点节点换中心」「返回退回去」三件事在**页面这一层**成立。
 *
 * 不测几何好不好看（那是 check_radial_layout 的事），只测「有没有接上」。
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
        id: id,
        textContent: '',
        innerHTML: '',
        value: id === 'word' ? 'biology' : '',
        disabled: false,
        _on: {},
        addEventListener: function (ev, fn) { (this._on[ev] = this._on[ev] || []).push(fn); },
        fire: function (ev, arg) { (this._on[ev] || []).forEach(function (fn) { fn(arg || {}); }); },
        getAttribute: function () { return null; }
    };
}
const els = {};
['word', 'go', 'back', 'foldall', 'crumb', 'legend', 'cy', 'stat'].forEach(function (id) {
    els[id] = makeEl(id);
});
const docHandlers = {};
const document = {
    getElementById: function (id) { return els[id] || (els[id] = makeEl(id)); },
    addEventListener: function (ev, fn) { (docHandlers[ev] = docHandlers[ev] || []).push(fn); }
};

/* ---------- 假 cytoscape ---------- */
const tapHandlers = [];
let lastEls = null;
function fakeCytoscape() {
    return {
        on: function (ev, sel, fn) { if (ev === 'tap' && sel === 'node') tapHandlers.push(fn); },
        elements: function () { return { remove: function () { lastEls = null; } }; },
        add: function (list) { lastEls = (lastEls || []).concat(list); },
        layout: function () { return { run: function () {} }; },
        container: function () { return { clientWidth: 900, clientHeight: 700 }; }
    };
}

/* ---------- 假 fetch：按词返回不同关系 ---------- */
const FIXTURE = {
    biology: {
        etymology_relation: [{ target: 'bios' }, { target: 'logos' }],
        derivation: [{ target: 'biologist' }],
        synonym: [{ target: 'life science' }]
    },
    bios: { derivation: [{ target: 'biography' }] }
};
const fetched = [];
function fakeFetch(url) {
    const word = decodeURIComponent(String(url).split('/api/word/')[1] || '');
    fetched.push(word);
    const flat = FIXTURE[word] || {};
    return Promise.resolve({ json: function () { return Promise.resolve({ relations_flat: flat }); } });
}

/* ---------- 装配沙箱 ---------- */
const sandbox = {
    window: {}, console: console, Math: Math, JSON: JSON, Promise: Promise,
    Object: Object, Array: Array, String: String, Number: Number, Date: Date,
    document: document, fetch: fakeFetch, cytoscape: fakeCytoscape
};
vm.createContext(sandbox);
['constants.js', 'utils.js', 'radial-layout.js', 'radial-state.js'].forEach(function (f) {
    vm.runInContext(fs.readFileSync(path.join(JS, f), 'utf8'), sandbox, { filename: f });
});

const html = fs.readFileSync(PAGE, 'utf8');
const blocks = html.match(/<script>([\s\S]*?)<\/script>/g) || [];
if (!blocks.length) {
    console.log('!! radial-demo.html 里没找到内联 <script>');
    process.exit(1);
}
const inline = blocks[blocks.length - 1].replace(/^<script>/, '').replace(/<\/script>$/, '');

const flush = () => new Promise(function (r) { setTimeout(r, 0); });

(async function main() {
    console.log('=== §1 内联脚本能跑通（语法/依赖没缺） ===');
    try {
        vm.runInContext(inline, sandbox, { filename: 'radial-demo.html:inline' });
        ok(true, '脚本执行没有抛错');
    } catch (e) {
        ok(false, '脚本执行抛错：' + e.message);
        process.exit(1);
    }
    await flush();

    console.log('=== §2 首屏：中心词 + 扇区 + 图例 + 面包屑 ===');
    ok(fetched[0] === 'biology', '首屏去取 biology 的关系词（实际取了 ' + fetched[0] + '）');
    ok(els.crumb.innerHTML.indexOf('biology') !== -1, '面包屑写上了中心词');
    ok(els.stat.textContent.indexOf('画出') !== -1, '底部统计写出来了：' + els.stat.textContent.slice(0, 40));
    ok(els.legend.innerHTML.indexOf('词源链') !== -1 && els.legend.innerHTML.indexOf('构词') !== -1,
        '图例 chip 按组渲染（点它就是折叠整组）');
    ok(els.back.disabled === true, '首屏「返回」是灰的');
    ok(lastEls && lastEls.length >= 4, '元素真的加进了 cy（' + (lastEls ? lastEls.length : 0) + ' 个元素）');
    const centerEl = (lastEls || []).filter(function (e) { return e.data && e.data.kind === 'center'; })[0];
    ok(centerEl && centerEl.data.label === 'biology', '中心节点标签 = biology');

    console.log('=== §3 点节点 = 换中心（re-root 接线） ===');
    ok(tapHandlers.length === 1, '注册了一个 tap 处理器（实际 ' + tapHandlers.length + '）');
    const before = fetched.length;
    tapHandlers[0]({ target: { data: function () { return { id: 'bios', label: 'bios', kind: 'leaf' }; } } });
    await flush();
    ok(fetched.length === before + 1 && fetched[fetched.length - 1] === 'bios',
        '点了 bios 之后去取 bios 的关系词');
    ok(els.crumb.innerHTML.indexOf('bios') !== -1 && els.crumb.innerHTML.indexOf('biology') !== -1,
        '面包屑变成 biology → bios');
    ok(els.back.disabled === false, '「返回」亮了');
    const c2 = (lastEls || []).filter(function (e) { return e.data && e.data.kind === 'center'; })[0];
    ok(c2 && c2.data.label === 'bios', '画面中心换成了 bios');

    console.log('=== §4 点节点必须忽略中心词本身 ===');
    const n3 = fetched.length;
    tapHandlers[0]({ target: { data: function () { return { id: 'bios', label: 'bios', kind: 'center' }; } } });
    await flush();
    ok(fetched.length === n3, '点中心词不再发请求（否则点一下自己就转圈）');

    console.log('=== §5 返回：退回去且**不重新请求** ===');
    const n4 = fetched.length;
    els.back.fire('click');
    await flush();
    ok(fetched.length === n4, '返回没有发新请求（数据在历史快照里）');
    ok(els.crumb.innerHTML.indexOf('biology') !== -1 && els.crumb.innerHTML.indexOf('bios') === -1,
        '面包屑退回 biology');
    ok(els.back.disabled === true, '退到底了，「返回」又变灰');

    console.log('=== §6 Esc 也能返回 ===');
    tapHandlers[0]({ target: { data: function () { return { id: 'bios', label: 'bios', kind: 'leaf' }; } } });
    await flush();
    ok(els.back.disabled === false, '先再钻一层');
    (docHandlers.keydown || []).forEach(function (fn) { fn({ key: 'Escape' }); });
    await flush();
    ok(els.crumb.innerHTML.indexOf('bios') === -1, 'Esc 退回去了');

    console.log('=== §7 全折叠按钮 ===');
    els.foldall.fire('click');
    await flush();
    ok(els.stat.textContent.indexOf('折叠') !== -1, '全折叠后底部写出折叠了几组：' + els.stat.textContent.slice(0, 50));
    const leafCount = (lastEls || []).filter(function (e) { return e.data && e.data.kind === 'leaf'; }).length;
    ok(leafCount === 0, '全折叠后图上没有叶子节点（实际 ' + leafCount + '）');
    ok(els.legend.innerHTML.indexOf('class="lg off"') !== -1 || els.legend.innerHTML.indexOf('lg off') !== -1,
        '图例 chip 变成「已折叠」样式');

    console.log('\n======================================================================');
    console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
    process.exit(fail === 0 ? 0 : 1);
})().catch(function (e) {
    console.log('!! 验证段自己抛错：' + (e && e.stack || e));
    process.exit(1);
});
