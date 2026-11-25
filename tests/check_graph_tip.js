/**
 * check_graph_tip.js —— 图谱悬停卡片的行为检查（V11.101+，E）
 *
 * 悬停卡片用 innerHTML 渲染，而词形来自词库 —— **转义是这条改动唯一的事故面**
 * （一个带尖括号的词形就能往页面里塞 HTML）。所以这里用 vm 真跑 buildHoverTipHtml，
 * 喂进恶意 fixture，断言它一定被转义；同时钉住「卡片里有什么」。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_graph_tip.js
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

// 沙盒（含 Vue 桩）走统一构造器：utils.js 在加载期就会用 Vue.ref，
// 自己手写 { window, console } 会在第一个断言之前崩掉（V11.130 修）。
const sandbox = require('./_js_sandbox')();
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(JS, 'constants.js'), 'utf8'), sandbox, { filename: 'constants.js' });
vm.runInContext(fs.readFileSync(path.join(JS, 'utils.js'), 'utf8'), sandbox, { filename: 'utils.js' });

const tip = sandbox.buildHoverTipHtml;
const esc = sandbox.escapeHtml;
if (typeof tip !== 'function') {
    console.log('!! 沙盒里取不到 buildHoverTipHtml（utils.js 没导出？）');
    process.exit(1);
}

const NAME = { etymology: '词源关系', derivation: '派生词' };
const nameOf = (t) => NAME[t] || t;
const node = (d) => ({ isNode: () => true, data: (k) => d[k] });
const edge = (d) => ({ isNode: () => false, data: (k) => d[k] });

console.log('=== §1 节点卡片：词形 / 关系 / 层级 / 色点 ===');
const h1 = tip(node({ label: 'λόγος', type: 'etymology', depth: 1 }), nameOf);
ok(h1.indexOf('λόγος') !== -1, '含词形 λόγος');
ok(h1.indexOf('词源关系') !== -1, '含关系类型中文名');
ok(h1.indexOf('第 1 层') !== -1, '含层级「第 1 层」');
ok(h1.indexOf('#27ae60') !== -1, '色点用词源链组色 #27ae60（与 V11.99 的颜色收敛一致）');
ok(h1.indexOf('单击看释义') !== -1, '带「单击看释义」提示（引导到详情）');

console.log('=== §2 变体：有 variants 时列出全部写法 ===');
const h2 = tip(node({ label: '-λογία +1', type: 'etymology', depth: 1, variants: ['-λογία', '-logia'] }), nameOf);
ok(h2.indexOf('-λογία') !== -1 && h2.indexOf('-logia') !== -1, '两种写法都列出');
ok(h2.indexOf('写法') !== -1, '有「写法：」行');

console.log('=== §3 XSS：恶意词形必须被转义 ===');
const evil = '<script>alert(1)</script>';
const h3 = tip(node({ label: evil, type: 'etymology', depth: 0 }), nameOf);
ok(h3.indexOf('<script>') === -1, '没有裸 <script> 标签');
ok(h3.indexOf('&lt;script&gt;') !== -1, '被转义成 &lt;script&gt;');
ok(esc('a&b"c\'d<e>') === 'a&amp;b&quot;c&#39;d&lt;e&gt;', 'escapeHtml 五个字符全覆盖');

console.log('=== §4 边卡片：关系类型 + 组色 ===');
const h4 = tip(edge({ relation: 'derivation' }), nameOf);
ok(h4.indexOf('派生词') !== -1, '含边的关系类型');
ok(h4.indexOf('#e67e22') !== -1, '边色点用构词组色 #e67e22');

console.log('=== §5 接线（剥注释后的源码）===');
function stripComments(src) {
    return src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/\/\/[^\n]*/g, ' ');
}
const gm = stripComments(fs.readFileSync(path.join(JS, 'graph-module.js'), 'utf8'));
ok(gm.indexOf('tooltipEl.innerHTML = buildHoverTip(ele)') !== -1, 'tooltip 用 innerHTML 渲染（配转义）');
ok(gm.indexOf('buildHoverTipHtml(ele, ctx.relationTypeName)') !== -1, 'buildHoverTip 委托给 buildHoverTipHtml');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'css', 'style.css'), 'utf8');
ok(css.indexOf('.cy-tip-word') !== -1 && css.indexOf('.cy-tip-dot') !== -1, 'CSS 有卡片结构样式');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
