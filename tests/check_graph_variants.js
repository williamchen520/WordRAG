/**
 * check_graph_variants.js —— 图谱「同形归一」的**行为**检查（V11.100+，D）
 *
 * 归一函数 `variantKey` 是这一刀唯一的智能所在，也是最容易「合并过头、编出事实」的地方。
 * 所以用 vm 把 utils.js 真跑起来，按夹具逐条断言：
 *   该合的必须合（附标 / 希腊转写），**不该合的一条都不许合**（重建形 / 词缀 / 不同词形）。
 *
 * §1 归一表（真跑 variantKey）
 * §2 接线（源码级，剥注释后）：addGraphNode 走 variantKey、addGraphEdge 走 resolveVariant、
 *    三处清空点都 resetVariants()
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_graph_variants.js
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

// ---- 最小沙盒：utils.js 顶部只有 var 定义，无副作用 ----
// 沙盒（含 Vue 桩）走统一构造器：utils.js 在加载期就会用 Vue.ref，
// 自己手写 { window, console } 会在第一个断言之前崩掉（V11.130 修）。
const sandbox = require('./_js_sandbox')();
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(JS, 'constants.js'), 'utf8'), sandbox, { filename: 'constants.js' });
vm.runInContext(fs.readFileSync(path.join(JS, 'utils.js'), 'utf8'), sandbox, { filename: 'utils.js' });

const variantKey = sandbox.variantKey;
if (typeof variantKey !== 'function') {
    console.log('!! 沙盒里取不到 variantKey（utils.js 没导出？）');
    process.exit(1);
}

console.log('=== §1 该合的必须合（附标 / 希腊转写）===');
const MERGE_GROUPS = [
    [['βίος', 'βῐ́ος', 'bios'], 'bios'],
    [['-λογία', '-logia', '-λογῐ́ᾱ'], '-logia'],
    [['biologia', 'βιολογία'], 'biologia'],
    [['ion', 'ἰόν', 'ἴων', 'ión'], 'ion'],
    [['ἀντι-', 'anti-'], 'anti-'],
    [['λόγος', 'lógos'], 'logos'],
    [['-ia', '-ῐ́ᾱ'], '-ia']
];
for (const [group, want] of MERGE_GROUPS) {
    const keys = group.map(g => variantKey(g));
    const sameKey = keys.every(k => k === keys[0]);
    ok(sameKey && keys[0] === want,
        group.join(' / ') + ' → ' + want + '（实际 ' + JSON.stringify(keys) + '）');
}

console.log('=== §2 不该合的一条都不许合（重建形 / 词缀 / 不同词形）===');
const SPLIT_PAIRS = [
    ['λόγος', '*lógos', '重建形 * 不许并进实际词形'],
    ['-logy', '-logia', '不同语言的词形（-logy vs -logia）不许硬合'],
    ['con-', 'com-', '不同词缀不许合'],
    ['collect', 'collection', '不同词不许合'],
    ['bio-', 'bios', '词缀与词不许合'],
    ['-λογία', 'λόγια', '带 - 与不带 - 不许合']
];
for (const [a, b, why] of SPLIT_PAIRS) {
    ok(variantKey(a) !== variantKey(b),
        why + '（' + a + '=' + variantKey(a) + ' vs ' + b + '=' + variantKey(b) + '）');
}

console.log('=== §3 接线（源码级，剥注释）===');
function stripComments(src) {
    return src.replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/\/\/[^\n]*/g, ' ');
}
const gm = stripComments(fs.readFileSync(path.join(JS, 'graph-module.js'), 'utf8'));
ok(gm.indexOf('var key = variantKey(label)') !== -1, 'addGraphNode 用 variantKey 算归一键');
ok(gm.indexOf('mergeVariantInto(canon, label)') !== -1, '命中同形时调用 mergeVariantInto（记变体）');
ok(gm.indexOf('var s = resolveVariant(source)') !== -1 && gm.indexOf('var t = resolveVariant(target)') !== -1,
    'addGraphEdge 两端都走 resolveVariant（边跟着合并后的节点走）');
ok(gm.indexOf('if (s === t) return;') !== -1, '合并后自环不画');
const resets = (gm.match(/resetVariants\(\)/g) || []).length;
ok(resets >= 3, 'resetVariants() 至少 3 处（renderGraph / resetGraph / full_network，实际 ' + resets + '）');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
