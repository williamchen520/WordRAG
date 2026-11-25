/**
 * check_radial_tree.js —— 三级径向布局（中心词 → 类别方框 → 扇形分叉）的无头断言（V11.112）
 *
 * 为什么要单独一个守卫：这一版把拓扑从**两级**改成**三级**（需求里明确否掉「叶子直连圆心」）。
 * 可复算的性质就那么几条，全在这里钉住：
 *   · 方框落在**自己扇区的中线**、半径 = hubRadius
 *   · 叶子落在**自己类别的扇区里**、半径 ≥ hubRadius + hubRingStep（不许压住方框）
 *   · 每个类别的扇区够放下自己的方框（哪怕这一类只有 1 个词 / 0 个可见词）
 *   · 扇区扫满 2π（不重叠、不留空档）
 *   · 放不下的进 overflow，一个都不许静默丢
 *   · 确定性
 *
 * 退出码 0 = 全过；1 = 有失败。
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

// 沙盒（含 Vue 桩）走统一构造器：本守卫只用算术，但沙盒形状必须跟其他守卫一致，
// 否则「沙盒里有什么」又变成每个文件一份（V11.130 修）。
const sandbox = require('./_js_sandbox')({ Math: Math });
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(SRC, 'utf8'), sandbox, { filename: 'radial-layout.js' });

const tree = sandbox.computeRadialTreeLayout;
const D = sandbox.RADIAL_TREE_DEFAULTS;
if (typeof tree !== 'function') {
    console.log('!! 没导出 computeRadialTreeLayout');
    process.exit(1);
}

const EPS = 1e-9;
const deg = (d) => d * Math.PI / 180;

// 造一个类别：key + 词数 + 词宽。
// 词宽默认用**真实估算**（radialNodeWidth = max(44, 字符数*6+20)，见 radial-categories.js）——
// 一开始统一写 110 的悲观值，结果 51 个词放不下、守卫报红，而真实数据是放得下的：
// 用假宽度当夹具，测的就是夹具不是实现。
const estW = (label) => Math.max(44, String(label).length * 6 + 20);
// 方框上的字是**中文类别名**（下位词/组成部分/…），宽度照中文算；
// 一开始统一按 96px 估，把整图撑到 1700px —— 又是「夹具不像真实数据」。
const HUB_LABEL = {
    hyponym: '下位词', related: '其他/短语', meronym: '组成部分',
    etymology_relation: '词源关系', morphophonology: '形态音位', hypernym: '上位词',
    derivation: '派生词', synonym: '同义词', antonym: '反义词', inflection: '屈折变化',
    big: '大类', oneword: '只有一个', folded: '折叠', huge: '超大', solo: '独苗'
};
// 叶子 label 必须是**真词**，不能用 `key + 序号` —— 「etymology_relation0」19 个字符，
// 按字符估宽就是 134px（真词 bios/biologist 才 44~74px），于是「6 个放不下」是夹具造成的假象。
// 本版第三次被夹具坑到；但凡跟宽度有关的断言，夹具的 label 就得像真的。
const WORD_POOL = ['biology', 'bios', 'logos', 'biologist', 'life', 'science', 'nature',
    'organism', 'cell', 'gene', 'species', 'evolution', 'plant', 'animal', 'human', 'earth'];
function cat(key, n, w, folded) {
    const nodes = [];
    for (let i = 0; i < n; i++) {
        const label = WORD_POOL[i % WORD_POOL.length];
        nodes.push({ id: key + ':' + label, label: label, width: w || estW(label) });
    }
    const hl = HUB_LABEL[key] || key;
    return { key: key, label: hl, width: estW(hl), nodes: nodes, folded: folded || 0 };
}

console.log('=== §1 空输入不崩、不编造 ===');
const empty = tree({ categories: [] });
ok(empty.hubs.length === 0 && empty.leaves.length === 0 && empty.total === 0,
    '没有类别 → 三个数组都是空（不编造方框）');

console.log('=== §2 方框：落在自己扇区中线、半径 = hubRadius ===');
// 真实形状：biology 10 类，最大类 6 个（每类上限 6）
const bio = [
    cat('hyponym', 6, 0, 77), cat('related', 6, 0, 74), cat('meronym', 6, 0, 56),
    cat('etymology_relation', 6, 0, 14), cat('morphophonology', 6, 0, 4),
    cat('hypernym', 6, 0, 2), cat('derivation', 6, 0, 0), cat('synonym', 3, 0, 0),
    cat('antonym', 2, 0, 0), cat('inflection', 1, 0, 0)
];
const r1 = tree({ center: { id: 'biology', label: 'biology', width: 110 }, categories: bio });
ok(r1.hubs.length === 10, '10 个类别 → 10 个方框（每一类都有一个，不许合并）');
ok(r1.leaves.length === 48 && r1.overflow.length === 0,
    '叶子 48 个全放得下（6×7=42 + 3 + 2 + 1；实际 ' + r1.leaves.length + '，溢出 ' + r1.overflow.length + '）');
const hubOk = r1.hubs.every(h => Math.abs(h.angle - (h.startAngle + h.endAngle) / 2) < EPS);
ok(hubOk, '每个方框的角 = 自己扇区的中线');
const hubR = r1.hubs.every(h => Math.abs(h.radius - r1.hubRadius) < EPS &&
    Math.abs(Math.hypot(h.x, h.y) - r1.hubRadius) < 1e-6);
ok(hubR, '所有方框都在半径 ' + Math.round(r1.hubRadius) + 'px 的同一圈上（中心 → 方框 = 一级）');

console.log('=== §3 叶子：在自己类别的扇区里、且不压住方框 ===');
let inSector = true, aboveHub = true, bad = '';
r1.leaves.forEach(lf => {
    const h = r1.hubs.filter(x => x.key === lf.hub)[0];
    if (!h) { inSector = false; bad = lf.id + ' 的 hub 不存在'; return; }
    if (lf.angle < h.startAngle - 1e-6 || lf.angle > h.endAngle + 1e-6) {
        inSector = false; bad = lf.id + ' 角 ' + lf.angle.toFixed(3) + ' ∉ [' + h.startAngle.toFixed(3) + ',' + h.endAngle.toFixed(3) + ']';
    }
    if (lf.radius < r1.hubRadius + D.hubRingStep - 1e-6) {
        aboveHub = false; bad = lf.id + ' 半径 ' + lf.radius.toFixed(0) + ' < hubRadius+hubRingStep';
    }
});
ok(inSector, '每个叶子都落在**自己类别的**扇区里' + (inSector ? '' : '（反例：' + bad + '）'));
ok(aboveHub, '叶子半径 ≥ hubRadius + hubRingStep（不许叠在方框上）');

console.log('=== §4 扇区扫满一圈（含间隙），互不重叠 ===');
let contiguous = true;
for (let i = 1; i < r1.hubs.length; i++) {
    if (Math.abs((r1.hubs[i - 1].endAngle + r1.hubGap) - r1.hubs[i].startAngle) > 1e-9) contiguous = false;
}
ok(contiguous, '相邻类别之间只隔一个固定间隙（不重叠、不留空档）');
const sweep = r1.hubs.reduce((s, h) => s + (h.endAngle - h.startAngle), 0) + r1.hubGap * r1.hubs.length;
ok(Math.abs(sweep - Math.PI * 2) < 1e-6, '扇区 + 间隙 = 2π（实际 ' + sweep.toFixed(6) + '）');

console.log('=== §5 每类的扇区够放下自己的方框（1 个词 / 0 个可见词也要有份）===');
const tiny = tree({
    categories: [cat('big', 6, 110), cat('oneword', 1, 110), { key: 'folded', label: '折叠', width: 96, nodes: [], folded: 40 }]
});
ok(tiny.hubs.length === 3, '折叠成 0 个可见词的类别**仍然有方框**（否则用户看不到它）');
const foldedHub = tiny.hubs.filter(h => h.key === 'folded')[0];
ok(foldedHub && foldedHub.folded === 40 && foldedHub.count === 0,
    '折叠的方框上报出 folded=40 / count=0（点它才能展开）');
const spanOf = (h) => h.endAngle - h.startAngle;
ok(spanOf(tiny.hubs.filter(h => h.key === 'oneword')[0]) >= deg(D.minSectorDeg) - 1e-9,
    '只有 1 个词的类别，扇区仍 ≥ minSectorDeg（' + (spanOf(tiny.hubs.filter(h => h.key === 'oneword')[0]) * 180 / Math.PI).toFixed(1) + '°）');
ok(spanOf(tiny.hubs.filter(h => h.key === 'big')[0]) > spanOf(tiny.hubs.filter(h => h.key === 'oneword')[0]),
    '词多的类别扇区更大（按可见词数加权，不是平均分）');

console.log('=== §6 放不下的进 overflow，一个都不丢 ===');
const huge = tree({ categories: [cat('huge', 120, 0)] });
const placed = huge.leaves.length;
ok(placed + huge.overflow.length === 120,
    '画出来 ' + placed + ' + 溢出 ' + huge.overflow.length + ' = 120（不丢节点）');
ok(huge.overflow.length > 0, '120 个宽标签在 ' + D.maxRings + ' 环上限下确实放不下');

console.log('=== §7 类别特别多时：缩到均分，但绝不重叠 ===');
const manyCats = [];
for (let i = 0; i < 20; i++) manyCats.push(cat('c' + i, 2, 110));
const r7 = tree({ categories: manyCats });
let overlap7 = false;
for (let i = 1; i < r7.hubs.length; i++) {
    if (r7.hubs[i].startAngle < r7.hubs[i - 1].endAngle - 1e-9) overlap7 = true;
}
ok(!overlap7, '20 个类别（2 × minSectorDeg 撑不下）自动缩到均分，扇区仍不重叠');
ok(Math.abs(r7.hubGap * 20 + r7.hubs.reduce((s, h) => s + (h.endAngle - h.startAngle), 0) - Math.PI * 2) < 1e-6,
    '缩过之后仍然扫满 2π');

console.log('=== §8 确定性 + 单点可读 ===');
const r8 = tree({ center: { id: 'biology', label: 'biology', width: 110 }, categories: bio });
ok(JSON.stringify(r1) === JSON.stringify(r8), '同输入两次结果逐位一致');
const single = tree({ categories: [cat('solo', 1, 100)] });
ok(Math.abs(single.leaves[0].angle - (single.hubs[0].startAngle + single.hubs[0].endAngle) / 2) < 1e-9,
    '独苗叶子落在扇区中线上（正对方框，不贴边）');

console.log('=== §9 半径尺度（决定要不要缩放）===');
console.log('   短标签夹具（10 类 × 每类 6）：hubRadius ' + Math.round(r1.hubRadius) + 'px，画布 '
    + Math.round(r1.width) + 'px，叶子最外环 '
    + Math.round(Math.max.apply(null, r1.leaves.map(l => l.radius))) + 'px');
ok(r1.width > 0 && r1.width < 4000, '画布尺寸在可用范围内（' + Math.round(r1.width) + 'px）');

console.log('=== §10 容量：真实宽度形态（10 类 × 每类 6）必须 48 个全落位 ===');
// 为什么单独一节：这个仓库已经五次被「夹具不像真实数据」坑到 —— 上面那组短标签
// （44~74px）三环就全放下了，而**真实** biology 一个也放不下（各类最宽 68~212px）。
// 下面的宽度是 2026-10-23 从 `/api/word/biology` 实测的每类 6 个词的真实估宽。
const REAL_KEYS = ['hyponym', 'related', 'meronym', 'etymology_relation', 'morphophonology',
    'hypernym', 'derivation', 'synonym', 'antonym', 'inflection'];
const REAL_WIDTHS = [
    [98, 86, 86, 110, 104, 92],   // 下位词
    [92, 74, 74, 44, 74, 50],     // 其他/短语
    [62, 86, 128, 110, 86, 68],   // 组成部分
    [68, 44, 50, 44, 56, 50],     // 词源关系
    [182, 56, 44, 80, 212, 44],   // 形态音位（含一个 212px 的 la-new:biologia<id:biology>）
    [62, 92, 80, 80, 86, 92],     // 上位词
    [74, 86, 80, 68, 80, 74],     // 派生词
    [68, 128, 50], [68, 80], [74]
];
function realCat(key, widths) {
    const nodes = widths.map((w, i) => ({ id: key + '#' + i, label: key + i, width: w }));
    return { key: key, label: HUB_LABEL[key] || key, width: estW(HUB_LABEL[key] || key),
             nodes: nodes, folded: 0 };
}
const real = tree({
    center: { id: 'biology', label: 'biology', width: 110 },
    categories: REAL_KEYS.map((k, i) => realCat(k, REAL_WIDTHS[i]))
});
ok(real.leaves.length === 48 && real.overflow.length === 0,
    '48 个词全部落位、0 溢出（V11.114 是 34 落位 / 14 溢出）：实际落 ' + real.leaves.length);
const morpho = real.leaves.filter(l => l.hub === 'morphophonology').length;
ok(morpho === 6, '含 212px 超长标签的那一类也 6 个全放下（实际 ' + morpho
    + '）—— 老算法按「本类最宽」算每格，被那一个长标签拖到 2 个');
// 容量是按**各自宽度**累加算的，所以「放得下」必须等于「不重叠」
const W = {};
REAL_KEYS.forEach((k, i) => REAL_WIDTHS[i].forEach((w, j) => { W[k + '#' + j] = w; }));
const byRingHub = {};
real.leaves.forEach(l => { const k = l.hub + '#' + l.ring; (byRingHub[k] = byRingHub[k] || []).push(l); });
let worst = Infinity, worstDesc = '';
Object.keys(byRingHub).forEach(k => {
    const arr = byRingHub[k].slice().sort((a, b) => a.angle - b.angle);
    for (let i = 1; i < arr.length; i++) {
        const arc = (arr[i].angle - arr[i - 1].angle) * arr[i].radius;
        const need = (W[arr[i].id] || 0) / 2 + (W[arr[i - 1].id] || 0) / 2;
        if (arc - need < worst) {
            worst = arc - need;
            worstDesc = arr[i - 1].label + ' / ' + arr[i].label
                + '：弧长 ' + Math.round(arc) + 'px，需要 ' + Math.round(need) + 'px';
        }
    }
});
ok(worst >= 0, '同环同类相邻标签不重叠（最紧一组 ' + worstDesc + '，余量 ' + Math.round(worst) + 'px）');
ok(Math.round(real.width) <= 1500,
    '画布不失控（' + Math.round(real.width) + 'px，4 环的代价也就是这个）');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
