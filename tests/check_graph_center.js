/**
 * check_graph_center.js —— 中心词必须落成 type=center（V11.103）
 *
 * 背景（真 bug）：全图模式走的是 `/full_network`，API 给的中心节点是
 * `{type:'word', is_center:true}`。前端如果直接 `extractRelationType(n)`，会拿到 `'word'`：
 *   · 中心词按「其他/灰」上色（不是红）——V11.99 把中心词定为红色，这里却被绕过了；
 *   · 悬停卡片 / 节点信息框的「关系类型」显示英文 `word`。
 *
 * 钉三处：
 *   1. 全图加载处把 `is_center` 显式落成 `center`（剥注释后的源码级接线）；
 *   2. `relationTypeName()` 有 `center: '中心词'`（否则中文名缺 key，回退成英文）；
 *   3. 真跑 utils：中心词取到的是红色 `#e24b4a`。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_graph_center.js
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
function stripComments(src) {
    return src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/\/\/[^\n]*/g, ' ');
}
// ⚠️ 这里**不剥注释**：app.js / graph-module.js 里有字符串含 `/*`，朴素的「正则剥注释」
//    会把后面几十 KB 全部当成注释吃掉（实测 stripped 63KB vs raw 112KB），断言随即假红。
//    这两条判据是「接线在不在」，注释里正面写出同一表达式的概率极低；真正的兜底由
//    `_falsify_graph_center.py` 提供（删掉真代码必须变红）。
function read(p) {
    return fs.readFileSync(p, 'utf8');
}

console.log('=== 1) 全图加载处：is_center → center ===');
const gm = read(path.join(JS, 'graph-module.js'));
ok(gm.indexOf("(n && n.is_center) ? 'center'") !== -1,
    'full_network 加载处把 is_center 落成 center（否则中心词是灰色、不是红色）');
ok(gm.indexOf('extractRelationType(n)') !== -1, '非中心节点仍走 extractRelationType（没有被一刀切）');

console.log('=== 2) 中文名表：center → 中心词 ===');
// V11.113：这张表搬到 constants.js 的 RELATION_TYPE_NAMES 了（原型页也要用同一份），
// 所以判据跟着表走；同时判 relationTypeName 的宿主**不再**留第二份拷贝 ——
// 两处映射表迟早改一处忘一处。
// V11.121 后：relationTypeName 从 app.js 拆到 relation-module.js，判据跟着搬。
const consts = read(path.join(JS, 'constants.js'));
const relmod = read(path.join(JS, 'relation-module.js'));
ok(consts.indexOf("center: '中心词'") !== -1,
    'RELATION_TYPE_NAMES 有 center → 中心词（否则显示英文 center）');
ok(relmod.indexOf("center: '中心词'") === -1 && relmod.indexOf('RELATION_TYPE_NAMES') !== -1,
    'relation-module.js 里没有第二份中文名表（relationTypeName 只查表 + 兜底）');

console.log('=== 3) 真跑 utils：中心词取到红色 ===');
// 沙盒（含 Vue 桩）走统一构造器：utils.js 在加载期就会用 Vue.ref，
// 自己手写 { window, console } 会在第一个断言之前崩掉（V11.130 修）。
const sandbox = require('./_js_sandbox')();
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(JS, 'constants.js'), 'utf8'), sandbox, { filename: 'constants.js' });
vm.runInContext(fs.readFileSync(path.join(JS, 'utils.js'), 'utf8'), sandbox, { filename: 'utils.js' });
ok(sandbox.getNodeColor('center') === '#e24b4a', 'getNodeColor(center) === #e24b4a（V11.99 的中心红）');
ok(sandbox.typeGroup('center') === 'center', 'typeGroup(center) === center（不被归进 related）');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
