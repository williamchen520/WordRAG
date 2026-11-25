/**
 * check_radial_categories.js —— 径向**类别整形**的无头断言（V11.116）
 *
 * 这个守卫是从已删除的 `check_radial_state.js` §11 里长出来的：那套文件装的是
 * 两级布局配套的**交互状态机**（re-root / 折叠 / 历史栈），V11.112 改成三级之后
 * 一个消费者都没有了，状态机连同它的大半守卫一起删了；剩下真正在用的只有
 * `buildRadialCategories`（按关系类型分类）+ `radialNodeWidth`（标签估宽）。
 *
 * 这里钉住的都是「错了界面会骗人」的性质：
 *   · 一个关系类型 = 一个类别，方框上是**中文类别名**（注入的 labelOf，不是原始类型名）
 *   · 每类只画前 N 个，其余 `folded` **可查**，且 `画 + 折 = 总词数`（一个词都不许凭空消失）
 *   · 跨类去重（同一个词出现在两类里只画一次，先到先得）
 *   · 折叠的类别：叶子 0 个，但 total / folded 仍在（点方框才能展开）
 *   · 类别超过上限：整个不画，但要报 `droppedTypes`（**绝不静默消失**）
 *   · 排序确定（词多的在前，同数按类型名）——否则每次搜索扇区位置都在跳
 *
 * 退出码 0 = 全过；1 = 有失败。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const JS = path.join(ROOT, 'frontend', 'vue_latest', 'js');
const SRC = path.join(JS, 'radial-categories.js');

let pass = 0;
let fail = 0;
function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

// 沙盒（含 Vue 桩）走统一构造器：utils.js 在加载期就会用 Vue.ref，
// 自己手写沙盒会在第一个断言之前崩掉（V11.130 修）。
const sandbox = require('./_js_sandbox')({
    Math: Math, JSON: JSON,
    Object: Object, Array: Array, String: String, isFinite: isFinite
});
vm.createContext(sandbox);
// 真跑 constants.js + utils.js（`radialNodeWidth` 的口径要与主图谱一致）
['constants.js', 'utils.js', 'radial-categories.js'].forEach(f => {
    vm.runInContext(fs.readFileSync(path.join(JS, f), 'utf8'), sandbox, { filename: f });
});

const build = sandbox.buildRadialCategories;
const widthOf = sandbox.radialNodeWidth;
if (typeof build !== 'function' || typeof widthOf !== 'function') {
    console.log('!! 没导出 buildRadialCategories / radialNodeWidth');
    process.exit(1);
}

// 真实形状：biology 的 10 种关系（数字来自 /api/word/biology 实测）。
// 故意把**最小的类别放在最前面**（antonym 2 个），这样「按词数排序」才是可观测的 ——
// 如果把这个夹具按大小排好，排序坏了也看不出来。
function bioFlat() {
    const mk = (n, tag) => { const a = []; for (let i = 0; i < n; i++) a.push({ target: tag + i }); return a; };
    return {
        antonym: mk(2, 'ant'), inflection: mk(1, 'inf'),
        synonym: mk(3, 'syn'), derivation: mk(6, 'drv'),
        hypernym: mk(8, 'hpr'), morphophonology: mk(10, 'mph'),
        etymology_relation: mk(20, 'ety'), meronym: mk(62, 'mer'),
        related: mk(80, 'rel'), hyponym: mk(83, 'hyp')
    };
}
const LABELS = {
    hyponym: '下位词', related: '其他/短语', meronym: '组成部分',
    etymology_relation: '词源关系', morphophonology: '形态音位', hypernym: '上位词',
    derivation: '派生词', synonym: '同义词', antonym: '反义词', inflection: '屈折变化'
};
const labelOf = (t) => LABELS[t] || t;

console.log('=== §1 一个关系类型 = 一个类别，方框写中文类别名 ===');
const b1 = build(bioFlat(), { labelOf: labelOf });
ok(b1.categories.length === 10, '10 种关系 → 10 个类别（实际 ' + b1.categories.length + '）');
ok(b1.categories[0].key === 'hyponym' && b1.categories[0].label === '下位词',
    '词最多的排最前、标签是中文类别名：' + b1.categories[0].label + '（' + b1.categories[0].total + ' 个）');
ok(b1.categories.every(c => c.label !== c.key || !LABELS[c.key]),
    '每个类别都有中文名（没有漏映射的）');

console.log('=== §2 每类只画前 N 个，其余 folded 可查 ===');
ok(b1.categories.every(c => c.nodes.length === Math.min(6, c.total)),
    '每类画 min(6, 该类词数) 个（用户定的 6）');
ok(b1.categories[0].folded === 77, '下位词折起 77 个（83 - 6），实际 ' + b1.categories[0].folded);
const inflectionCat = b1.categories.filter(c => c.key === 'inflection')[0];
ok(inflectionCat && inflectionCat.nodes.length === 1 && inflectionCat.folded === 0,
    '只有 1 个词的类别不凑数（画 1、折 0）');
ok(b1.stats.drawn + b1.stats.folded === b1.stats.totalWords,
    '画 ' + b1.stats.drawn + ' + 折 ' + b1.stats.folded + ' = 总词数 ' + b1.stats.totalWords + '（一个词都不许凭空消失）');
ok(b1.stats.perCategory === 6 && b1.stats.keptTypes === 10 && b1.stats.droppedTypes === 0,
    'stats 报出 perCategory / keptTypes / droppedTypes');

console.log('=== §3 跨类去重（先到先得）===');
const dup = build({ synonym: [{ target: 'gene' }, { target: 'life' }], antonym: [{ target: 'gene' }] },
                  { labelOf: (t) => t });
const dupIds = dup.categories.reduce((a, c) => a.concat(c.nodes.map(n => n.id)), []);
ok(dupIds.filter(x => x === 'gene').length === 1, 'gene 同时属于两类，只画一次');
ok(dup.categories.filter(c => c.key === 'synonym')[0].nodes.length === 2,
    '去重是「先到先得」：先出现的 synonym 保留 gene');

console.log('=== §4 折叠的类别：叶子 0，但账还在 ===');
const fold1 = build(bioFlat(), { labelOf: labelOf, collapsed: { hyponym: true } });
const fh = fold1.categories.filter(c => c.key === 'hyponym')[0];
ok(fh && fh.collapsed === true && fh.nodes.length === 0, '折叠后该类的叶子为 0');
ok(fh.total === 83 && fh.folded === 83, '但 total 83 / folded 83 仍在（点方框才能展开）');
ok(fold1.stats.drawn + fold1.stats.folded === fold1.stats.totalWords,
    '折叠不影响「画 + 折 = 总」这个恒等式');

console.log('=== §5 onlyTypes（接多选筛选）===');
const only = build(bioFlat(), { labelOf: labelOf, onlyTypes: ['synonym', 'antonym'] });
ok(only.categories.length === 2 && only.stats.types === 2,
    '只保留勾选的类别（' + only.categories.map(c => c.key).join(',') + '）');
ok(build(bioFlat(), { labelOf: labelOf, onlyTypes: [] }).categories.length === 0,
    '显式传空数组 = 一个类别都不画（「全不选」不是「全选」）');

console.log('=== §6 类别超上限：不画，但要报数 ===');
const many = {};
for (let i = 0; i < 20; i++) many['t' + i] = [{ target: 'w' + i }];
const capped = build(many, { maxCategories: 14 });
ok(capped.categories.length === 14 && capped.stats.droppedTypes === 6,
    '只画 14 个，另外 6 个记在 droppedTypes');
ok(capped.stats.drawn + capped.stats.folded === capped.stats.totalWords,
    '被丢掉的 6 类也算进 folded/totalWords（' + capped.stats.drawn + ' + '
    + capped.stats.folded + ' = ' + capped.stats.totalWords + '）');
// 上面那条「画 + 折 = 总」在两边同时漏算时仍然成立（20 类里丢了 6 类，两边都少 6），
// 所以还要钉**绝对数**：20 类各 1 个词，一句话都不能少。
ok(capped.stats.totalWords === 20 && capped.stats.folded === 6,
    '总词数 20（20 类 × 1 个）、折起 6（被丢的 6 类）—— 实际 '
    + capped.stats.totalWords + ' / ' + capped.stats.folded);

console.log('=== §7 排序确定（词多的在前，同数按类型名）===');
const sameCount = build({ zeta: [{ target: 'z1' }], alpha: [{ target: 'a1' }] }, { labelOf: (t) => t });
ok(sameCount.categories.map(c => c.key).join(',') === 'alpha,zeta',
    '词数相同时按类型名升序（不然每次搜索扇区位置都在跳）：' + sameCount.categories.map(c => c.key).join(','));
const b2 = build(bioFlat(), { labelOf: labelOf });
ok(JSON.stringify(b2.categories.map(c => c.key)) === JSON.stringify(b1.categories.map(c => c.key)),
    '同一份输入两次结果逐位一致（确定性）');

console.log('=== §8 边角：空数据 / 缺 labelOf / 不改入参 ===');
ok(build({}, {}).categories.length === 0 && build(null, {}).categories.length === 0,
    '空 relations_flat / 传 null → 0 类（不抛错、不编造）');
const noLabel = build({ hyponym: [{ target: 'bios' }] });
ok(noLabel.categories[0].label === 'hyponym', '没注入 labelOf 时回退成原始类型名（不崩）');
const flat0 = bioFlat();
const before = JSON.stringify(flat0);
build(flat0, { labelOf: labelOf });
ok(JSON.stringify(flat0) === before, '不改入参（纯函数）');
ok(build({ synonym: [{ target: '' }, { word: '  ' }, { target: 'ok' }] }, {}).categories[0].nodes.length === 1,
    '空串 / 纯空白的词被跳过（不当成一个节点）');

console.log('=== §9 估宽口径（与主图谱同一份）===');
ok(widthOf('bios') === 44, 'bios（4 字符）取下限 44');
const longW = 'photosynthesis';
ok(widthOf(longW) === longW.length * 6 + 20,
    longW + '（' + longW.length + ' 字符）按 字符数*6+20 估宽 = ' + widthOf(longW));
ok(widthOf(null) === 44 && widthOf('') === 44, '空标签也不炸（44）');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
