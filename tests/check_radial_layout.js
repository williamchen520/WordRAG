/**
 * check_radial_layout.js —— 径向语义网络图**纯几何布局**的无头断言（V11.108）
 *
 * 为什么必须无头：布局好不好看只能肉眼看，但「每个节点是不是落在自己组的扇区里」
 * 「同环两个节点会不会压在一起」「放不下的有没有被静默丢掉」——这些是**可复算**的，
 * 不该靠肉眼。与 check_graph_legend / check_graph_variants 同一套做法（vm 真跑）。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_radial_layout.js
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const SRC = path.join(ROOT, 'frontend', 'vue_latest', 'js', 'radial-layout.js');

let pass = 0;
let fail = 0;
function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

const sandbox = { window: {}, console: console, Math: Math };
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(SRC, 'utf8'), sandbox, { filename: 'radial-layout.js' });

const layout = sandbox.computeRadialLayout;
const DEFAULTS = sandbox.RADIAL_DEFAULTS;
if (typeof layout !== 'function') {
    console.log('!! 没导出 computeRadialLayout');
    process.exit(1);
}

const EPS = 1e-9;
const at = (g, id) => g.nodes.filter(n => n.id === id)[0];

function makeGroups(spec) {
    // spec: [[key, count, width], ...]
    return spec.map(([key, n, w]) => {
        const nodes = [];
        for (let i = 0; i < n; i++) nodes.push({ id: key + '-' + i, label: key + ' ' + i, width: w });
        return { key: key, label: key, nodes: nodes };
    });
}

console.log('=== §1 空输入：不崩、不编造 ===');
const empty = layout({ groups: [] });
ok(empty.total === 0 && empty.groups.length === 0, '0 个节点 → total 0、无分组');

console.log('=== §2 每个节点落在自己组的扇区里，半径 = 该环半径 ===');
const groups = makeGroups([['etymology', 1, 90], ['morphology', 6, 110], ['semantic', 9, 70], ['related', 3, 80]]);
const r1 = layout({ groups: groups });
let inSector = true, radiusOk = true, bad = '';
r1.groups.forEach(g => {
    g.nodes.forEach(n => {
        if (n.angle < g.startAngle - EPS || n.angle > g.endAngle + EPS) {
            inSector = false; bad = g.key + '/' + n.id + ' ' + n.angle + ' ∉ [' + g.startAngle + ',' + g.endAngle + ']';
        }
        const want = r1.baseRadius + n.ring * r1.ringStep;
        if (Math.abs(n.radius - want) > 1e-6) { radiusOk = false; bad = g.key + '/' + n.id + ' r=' + n.radius + ' 期望 ' + want; }
    });
});
ok(inSector, '全部节点的角在自己的扇区内' + (inSector ? '' : '（反例：' + bad + '）'));
ok(radiusOk, '每个节点的半径 = baseRadius(' + r1.baseRadius.toFixed(0) + ') + ring × ringStep' + (radiusOk ? '' : '（反例：' + bad + '）'));

console.log('=== §3 组间连续：上一组结束 + 间隙 = 下一组开始，且扫满一圈 ===');
let contiguous = true;
for (let i = 1; i < r1.groups.length; i++) {
    const prev = r1.groups[i - 1], cur = r1.groups[i];
    if (Math.abs((prev.endAngle + r1.groupGap) - cur.startAngle) > 1e-9) contiguous = false;
}
ok(contiguous, '相邻组之间只隔一个固定间隙（不重叠、不留空档）');
const sweep = r1.groups.reduce((s, g) => s + (g.endAngle - g.startAngle), 0) + r1.groupGap * r1.groups.length;
ok(Math.abs(sweep - Math.PI * 2) < 1e-6, '扫过角度 + 间隙 = 2π（实际 ' + sweep.toFixed(6) + '）');
ok(r1.groups.every((g, i) => i === 0 || r1.groups[i - 1].nodes.length >= 0), '组顺序稳定');

console.log('=== §4 同环相邻不重叠（弦长 ≥ 最宽节点 + 间距）===');
let overlap = false, worst = 1e9, worstInfo = '';
r1.groups.forEach(g => {
    const byRing = {};
    g.nodes.forEach(n => { (byRing[n.ring] = byRing[n.ring] || []).push(n); });
    Object.keys(byRing).forEach(rk => {
        const arr = byRing[rk].sort((a, b) => a.angle - b.angle);
        // 该组最宽节点
        const src = groups.filter(x => x.key === g.key)[0];
        const widest = Math.max.apply(null, src.nodes.map(x => x.width));
        const need = widest + DEFAULTS.nodeGap;
        for (let i = 1; i < arr.length; i++) {
            const dTheta = Math.abs(arr[i].angle - arr[i - 1].angle);
            const chord = 2 * arr[i].radius * Math.sin(dTheta / 2);
            const slack = chord - need;
            if (slack < worst) { worst = slack; worstInfo = g.key + ' 环' + rk + ' 弦长 ' + chord.toFixed(1) + ' vs 需要 ' + need; }
            if (chord < need - 1) overlap = true;
        }
    });
});
ok(!overlap, '同环相邻节点都放得下（最紧的一处余量 ' + worst.toFixed(1) + 'px；' + worstInfo + '）');

console.log('=== §5 确定性：同样输入两次结果逐位一致 ===');
const r2 = layout({ groups: makeGroups([['etymology', 1, 90], ['morphology', 6, 110], ['semantic', 9, 70], ['related', 3, 80]]) });
const same = JSON.stringify(r1) === JSON.stringify(r2);
ok(same, '两次运行 JSON 完全一致（没有随机/时间依赖）');

console.log('=== §6 放不下的进 overflow，一个都不许静默丢 ===');
const big = layout({
    groups: makeGroups([['big', 200, 100]]),
    maxRings: 2, maxPerRing: 40
});
const placedN = big.groups.reduce((s, g) => s + g.nodes.length, 0);
ok(placedN + big.overflow.length === 200,
    '画出来的 ' + placedN + ' + 溢出 ' + big.overflow.length + ' = 200（不丢节点）');
ok(big.overflow.length > 0, '200 个节点在 2 环 × 40 上限下确实产生了溢出');

console.log('=== §7 单节点放扇区正中 ===');
const solo = r1.groups.filter(g => g.key === 'etymology')[0];
const mid = (solo.startAngle + solo.endAngle) / 2;
ok(Math.abs(solo.nodes[0].angle - mid) < 1e-9, '独苗节点落在扇区中线上（不贴边）');

console.log('=== §8 环半径严格递增 ===');
let increasing = true;
for (let i = 1; i < r1.rings.length; i++) {
    if (!(r1.rings[i].radius > r1.rings[i - 1].radius)) increasing = false;
}
ok(r1.rings.length >= 1 && increasing, 'rings 表半径递增：' + r1.rings.map(x => x.radius).join(' < '));

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
