/**
 * check_radial_state.js —— 径向语义网**交互状态机**的无头断言（V11.110）
 *
 * 为什么要无头：re-root / 返回 / 折叠 最容易写成 `cy.on('tap', ...)` 里的一坨，
 * 状态藏在图里，只能手点。这里 `radial-state.js` 是纯函数，于是
 * 「点三次返回两次回到哪」「返回时折叠状态还在不在」「反复换中心会不会把栈撑爆」
 * 都能在 Node 里断言。
 *
 * 真跑 `constants.js` + `utils.js` + `radial-state.js`（不 mock typeGroup ——
 * mock 一份就等于把「关系类型 → 组」的映射抄一遍，抄错了两边一起错，守卫照样绿）。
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

const sandbox = { window: {}, console: console, Math: Math, document: {} };
vm.createContext(sandbox);
['constants.js', 'utils.js', 'radial-state.js'].forEach(f => {
    vm.runInContext(fs.readFileSync(path.join(JS, f), 'utf8'), sandbox, { filename: f });
});

const S = sandbox;
const need = ['createRadialState', 'radialSetGroups', 'radialToggleGroup', 'radialSetAllGroups',
    'radialReroot', 'radialGoBack', 'radialVisibleNodes', 'radialLayoutSpec',
    'radialHiddenSummary', 'radialBreadcrumb', 'canRadialGoBack', 'radialNodeWidth',
    'RADIAL_STATE_DEFAULTS'];
const missing = need.filter(k => (typeof S[k] === 'undefined'));
if (missing.length) {
    console.log('!! 没导出：' + missing.join(', '));
    process.exit(1);
}

// 一份够真实的 relations_flat：4 组都有，且故意让 'gene' 同时属于两类（考跨组去重）
function flatFixture() {
    return {
        etymology_relation: [{ target: 'bios' }, { target: 'logos' }, { target: 'gene' }],
        derivation: [{ target: 'biologist' }, { target: 'biological' }],
        synonym: [{ target: 'life science' }, { target: 'gene' }],   // gene 重复出现
        antonym: [{ target: 'physics' }],
        made_up_relation_xyz: [{ target: 'unknown thing' }]          // 未知类型 → related
    };
}

console.log('=== §1 初始状态 ===');
const s0 = S.createRadialState({ id: 'biology', label: 'biology' });
ok(s0.root.id === 'biology' && s0.root.label === 'biology', '中心词记下来了');
ok(Array.isArray(s0.history) && s0.history.length === 0, '新状态没有历史');
ok(S.canRadialGoBack(s0) === false, '新状态「返回」是灰的');
ok(s0.loaded === false && Object.keys(s0.groups).length === 0, '还没灌关系词：loaded=false、无分组');
const s0b = S.createRadialState('plain');
ok(s0b.root.id === 'plain' && s0b.root.label === 'plain', '传字符串也能当中心词（不用调用方包一层对象）');

console.log('=== §2 灌关系词：归类 / 跨组去重 / 截断 / 未知类型不丢 ===');
const s1 = S.radialSetGroups(s0, flatFixture());
ok(s1.groups.etymology && s1.groups.etymology.items.some(i => i.id === 'bios'),
    'etymology_relation 落在「词源链」组');
ok(s1.groups.morphology && s1.groups.morphology.items.some(i => i.id === 'biologist'),
    'derivation 落在「构词」组');
ok(s1.groups.semantic && s1.groups.semantic.items.some(i => i.id === 'life science'),
    'synonym 落在「语义」组');
const allIds = [];
Object.keys(s1.groups).forEach(k => s1.groups[k].items.forEach(i => allIds.push(i.id)));
const geneCount = allIds.filter(x => x === 'gene').length;
ok(geneCount === 1, '同一个词出现在两种关系里只画一次（跨组去重，实际 ' + geneCount + ' 次）');
ok(s1.groups.related && s1.groups.related.items.some(i => i.id === 'unknown thing'),
    '没见过的关系类型落 related 组 —— 绝不因为「不认识」就把词丢掉');
ok(s1.loaded === true, '灌完之后 loaded=true');
const order = Object.keys(s1.groups);
const wantOrder = S.RADIAL_STATE_DEFAULTS.groupOrder.filter(k => s1.groups[k]);
ok(JSON.stringify(order) === JSON.stringify(wantOrder),
    '组顺序固定 = groupOrder（不依赖对象键序）：' + order.join(' → '));

// 截断：造 13 个同组词，maxPerGroup=8
const many = { synonym: [] };
for (let i = 0; i < 13; i++) many.synonym.push({ target: 'w' + i });
const s2 = S.radialSetGroups(s0, many, { maxPerGroup: 8 });
ok(s2.groups.semantic.items.length === 8 && s2.groups.semantic.folded === 5,
    '每组只画前 8 个，另外 5 个记在 folded（可查，不静默丢）');
const s2b = S.radialSetGroups(s0, many, { maxPerGroup: 100 });
ok(s2b.groups.semantic.items.length === 13 && s2b.groups.semantic.folded === 0,
    'maxPerGroup 调大就全画（截断是参数，不是硬编码）');

console.log('=== §3 折叠语义 ===');
const s3 = S.radialToggleGroup(s1, 'etymology');
ok(s3.groups.etymology.collapsed === true, '折叠后该组 collapsed=true');
const vis3 = S.radialVisibleNodes(s3).map(n => n.id);
ok(vis3.indexOf('bios') === -1, '折叠的组，节点真的不画了');
ok(vis3.length === S.radialVisibleNodes(s1).length - s1.groups.etymology.items.length,
    '可见节点数正好少了这一组的 ' + s1.groups.etymology.items.length + ' 个');
const sum3 = S.radialHiddenSummary(s3);
ok(sum3.collapsedGroups === 1 && sum3.collapsedNodes === s1.groups.etymology.items.length,
    '折叠了多少个/组，界面上有数可写（' + sum3.collapsedNodes + ' 个 / ' + sum3.collapsedGroups + ' 组）');
const s3back = S.radialToggleGroup(s3, 'etymology');
ok(s3back.groups.etymology.collapsed === false &&
    s3back.groups.etymology.items.length === s1.groups.etymology.items.length,
    '再点一次展开，数据一个不少（折叠不等于删数据）');
const sAll = S.radialSetAllGroups(s1, true);
ok(S.radialVisibleNodes(sAll).length === 0 && Object.keys(sAll.groups).every(k => sAll.groups[k].collapsed),
    '一键全折叠：可见 0 个，所有组 collapsed');

console.log('=== §4 换中心（re-root）===');
const s4 = S.radialReroot(s3, { id: 'bios', label: 'bios' });
ok(s4.root.id === 'bios', '新中心生效');
ok(Object.keys(s4.groups).length === 0 && s4.loaded === false,
    '新中心的 groups 先清空（等调用方 fetch —— 状态机不发请求）');
ok(s4.history.length === 1 && s4.history[0].root.id === 'biology', '上一级压进历史');
ok(S.canRadialGoBack(s4) === true, '「返回」亮了');
const s4same = S.radialReroot(s4, 'bios');
ok(s4same === s4 && s4same.history.length === 1,
    '点的是当前中心 → 原样返回（不重复压栈，否则「返回」按下去像没反应）');

console.log('=== §5 返回：连折叠状态一起复原 ===');
const s5 = S.radialGoBack(s4);
ok(s5.root.id === 'biology', '返回到上一级中心');
ok(s5.history.length === 0, '历史出栈');
ok(s5.groups.etymology && s5.groups.etymology.collapsed === true,
    '回去时**当时折叠的组还是折叠的**（不是重新展开一遍）');
ok(s5.groups.etymology.items.length === s1.groups.etymology.items.length, '回去时节点数据完整（不重新请求）');
const s5empty = S.radialGoBack(s0);
ok(s5empty === s0, '空栈时返回 = 原样返回（不抛错、不把中心词清空）');

// 三级下钻再退两级：biology → bios → logos → gene
let deep = S.radialSetGroups(S.createRadialState('biology'), flatFixture());
deep = S.radialSetGroups(S.radialReroot(deep, 'bios'), { synonym: [{ target: 'life' }] });
deep = S.radialSetGroups(S.radialReroot(deep, 'logos'), { derivation: [{ target: 'logy' }] });
ok(S.radialBreadcrumb(deep).join('>') === 'biology>bios>logos',
    '面包屑 = ' + S.radialBreadcrumb(deep).join('>'));
const back1 = S.radialGoBack(deep);
const back2 = S.radialGoBack(back1);
ok(back2.root.id === 'biology' && S.radialBreadcrumb(back2).join('>') === 'biology',
    '连退两级回到 biology（顺序没乱）');
ok(back1.root.id === 'bios' && back1.groups.semantic && back1.groups.semantic.items[0].id === 'life',
    '退一级时把 bios 当时的数据也还原了（分组键是「组」不是「关系类型」）');

console.log('=== §5.5 任何操作产出的 state 字段一致（不许凭空多/少） ===');
// 这条是从一个真 bug 长出来的：初稿 radialSetGroups 多带了 totalWords，而 radialGoBack
// 从快照还原不出来 → 「返回」之后 state 少一个字段。没人读它所以界面看不出来。
const keyOf = (st) => Object.keys(st).sort().join(',');
const kFresh = keyOf(S.createRadialState('x'));
const kSet = keyOf(S.radialSetGroups(S.createRadialState('x'), flatFixture()));
const kTog = keyOf(S.radialToggleGroup(s1, 'etymology'));
const kAll = keyOf(S.radialSetAllGroups(s1, true));
const kBack = keyOf(S.radialGoBack(s4));
ok(kSet === kFresh && kTog === kFresh && kAll === kFresh && kBack === kFresh,
    '四类操作（灌数据/折叠/全折叠/返回）的字段集合都等于新建 state：' + kFresh
    + (kBack === kFresh ? '' : '（返回后是：' + kBack + '）'));

console.log('=== §6 历史有上限（不许无限长）===');
let h = S.createRadialState('w0');
for (let i = 1; i <= 35; i++) h = S.radialReroot(h, 'w' + i);
ok(h.history.length === S.RADIAL_STATE_DEFAULTS.maxHistory,
    '换 ' + 35 + ' 次中心后历史长度被夹在 ' + S.RADIAL_STATE_DEFAULTS.maxHistory);
ok(h.history[0].root.id === 'w' + (35 - S.RADIAL_STATE_DEFAULTS.maxHistory),
    '丢掉的是**最旧**的（现在最旧是 ' + h.history[0].root.id + '），近的还在');

console.log('=== §7 纯函数：不许改入参 ===');
const before = JSON.stringify(s1);
S.radialSetGroups(s1, { synonym: [{ target: 'x' }] });
S.radialToggleGroup(s1, 'etymology');
S.radialReroot(s1, 'bios');
S.radialGoBack(s1);
S.radialSetAllGroups(s1, true);
S.radialLayoutSpec(s1);
ok(JSON.stringify(s1) === before, '连调 6 个操作后，原 state 一个字节都没变');

console.log('=== §8 交给布局的输入 ===');
const spec = S.radialLayoutSpec(s3);
ok(spec.center.id === 'biology' && spec.center.width === S.radialNodeWidth('biology'),
    'center 的宽用同一个 radialNodeWidth 估（不和其它页面各写一份）');
ok(spec.groups.every(g => g.key !== 'etymology'),
    '折叠的组整个不进 layout spec（不是画上去再隐藏）');
ok(spec.groups.every(g => g.nodes.every(n => typeof n.width === 'number' && n.width >= 44)),
    '每个节点都带宽度（布局按宽度算弧长容量，缺了就放不下）');
const vis = S.radialVisibleNodes(s3);
ok(vis.length === spec.groups.reduce((a, g) => a + g.nodes.length, 0),
    'visibleNodes 与 layout spec 的节点数一致（' + vis.length + '）');

console.log('=== §9 确定性 ===');
const a1 = JSON.stringify(S.radialSetGroups(S.createRadialState('biology'), flatFixture()));
const a2 = JSON.stringify(S.radialSetGroups(S.createRadialState('biology'), flatFixture()));
ok(a1 === a2, '同输入两次结果逐位一致（没有随机/时间依赖）');

console.log('=== §10 从「主图谱已画出的节点」造径向输入（V11.111）===');
ok(typeof S.buildRadialSpecFromNodes === 'function', '导出了 buildRadialSpecFromNodes');
// 主图谱里的节点形状：{id,label,type}（label 可能是归一后的「主写法 +N」）
const cyNodes = [
    { id: 'biology', label: 'biology', type: 'center' },       // 中心词：必须被排除
    { id: 'bios', label: 'bios', type: 'etymology_relation' },
    { id: 'logos', label: 'logos', type: 'etymology_relation' },
    { id: 'biologist', label: 'biologist', type: 'derivation' },
    { id: 'life science', label: 'life science', type: 'synonym' },
    { id: 'bios', label: 'bios', type: 'synonym' }             // 同一个词两种关系：只留一次
];
const rspec = S.buildRadialSpecFromNodes('biology', cyNodes);
ok(rspec.center.id === 'biology' && rspec.center.width === S.radialNodeWidth('biology'),
    'center 用中心词 id 与其估宽');
const allSpecIds = [];
rspec.groups.forEach(g => g.nodes.forEach(n => allSpecIds.push(n.id)));
ok(allSpecIds.indexOf('biology') === -1, '中心词不出现在任何扇区里（它就是圆心）');
ok(allSpecIds.filter(x => x === 'bios').length === 1, '跨组去重：bios 只出现一次');
ok(rspec.groups.map(g => g.key).join(',') === 'etymology,morphology,semantic',
    '组顺序按 groupOrder（etymology → morphology → semantic）：' + rspec.groups.map(g => g.key).join(','));
ok(rspec.groups[0].nodes[0].label === 'bios' && typeof rspec.groups[0].nodes[0].width === 'number',
    '节点带 label 与估宽（布局按宽度算弧长容量）');
const manyNodes = [];
for (let i = 0; i < 13; i++) manyNodes.push({ id: 'w' + i, label: 'w' + i, type: 'synonym' });
const rspec2 = S.buildRadialSpecFromNodes('x', manyNodes, { maxPerGroup: 8 });
ok(rspec2.groups[0].nodes.length === 8 && rspec2.folded === 5,
    '截断 8 个、folded=5（与 radialSetGroups 同一套口径）');
const before10 = JSON.stringify(cyNodes);
S.buildRadialSpecFromNodes('biology', cyNodes);
ok(JSON.stringify(cyNodes) === before10, '不改入参（纯函数）');
ok(S.buildRadialSpecFromNodes('x', []).groups.length === 0, '没有节点 → 空 groups（不编造）');

console.log('=== §11 按关系类型造类别（三级拓扑的入口，V11.112）===');
ok(typeof S.buildRadialCategories === 'function', '导出了 buildRadialCategories');
// 真实形状：biology 的 10 种关系（数字来自 /api/word/biology 实测）
function bioFlat() {
    const mk = (n, tag) => { const a = []; for (let i = 0; i < n; i++) a.push({ target: tag + i }); return a; };
    return {
        hyponym: mk(83, 'hyp'), related: mk(80, 'rel'), meronym: mk(62, 'mer'),
        etymology_relation: mk(20, 'ety'), morphophonology: mk(10, 'mph'), hypernym: mk(8, 'hpr'),
        derivation: mk(6, 'drv'), synonym: mk(3, 'syn'), antonym: mk(2, 'ant'), inflection: mk(1, 'inf')
    };
}
const LABELS = { hyponym: '下位词', related: '其他/短语', meronym: '组成部分',
    etymology_relation: '词源关系', morphophonology: '形态音位', hypernym: '上位词',
    derivation: '派生词', synonym: '同义词', antonym: '反义词', inflection: '屈折变化' };
const built = S.buildRadialCategories(bioFlat(), { labelOf: (t) => LABELS[t] });
ok(built.categories.length === 10, '10 种关系 → 10 个类别方框（不是 5 个语义组）');
ok(built.categories[0].key === 'hyponym' && built.categories[0].label === '下位词',
    '类别名是**关系类别中文名**：' + built.categories[0].label);
ok(built.categories.every(c => c.nodes.length === Math.min(6, c.total)),
    '每类画 min(6, 该类词数) 个（用户选的默认 6；词本来就少的类不凑数）');
ok(built.categories[0].folded === 77 && built.categories[9].folded === 0,
    'folded = 该类的其余词数（下位词 83-6=77，屈折 1-6→0）');
ok(built.stats.drawn + built.stats.folded === built.stats.totalWords,
    '画出来的 ' + built.stats.drawn + ' + 折起的 ' + built.stats.folded + ' = ' + built.stats.totalWords + '（不丢词）');
// （这里原本有一条 `every((n,i) => i===0 || n <= counts[i-1] || true)` 的断言 ——
//  末尾那个 `|| true` 让它恒真，等于没测。删掉：判据恒真的守卫比没有守卫更坏，
//  因为它会让人以为这块测过了。）
ok(built.categories.map(c => c.key).slice(0, 3).join(',') === 'hyponym,related,meronym',
    '类别按词数降序（大的排前面，扇区才够大）');

// 跨类去重：同一个词同时属于两类，只算一次
const dup = S.buildRadialCategories({
    synonym: [{ target: 'gene' }, { target: 'life' }],
    antonym: [{ target: 'gene' }]
}, { labelOf: (t) => t });
const dupIds = dup.categories.reduce((a, c) => a.concat(c.nodes.map(n => n.id)), []);
ok(dupIds.filter(x => x === 'gene').length === 1, '跨类去重：gene 只出现一次（先到的类别赢）');

// 折叠：方框还在，叶子为 0，但 total/folded 保留
const fold1 = S.buildRadialCategories(bioFlat(), { labelOf: (t) => LABELS[t], collapsed: { hyponym: true } });
const fh = fold1.categories.filter(c => c.key === 'hyponym')[0];
ok(fh && fh.collapsed === true && fh.nodes.length === 0 && fh.total === 83 && fh.folded === 83,
    '折叠的类别：nodes=0，但 total=83 / folded=83 仍在（点方框才能展开）');

// onlyTypes 过滤（接多选筛选）
const only = S.buildRadialCategories(bioFlat(), { labelOf: (t) => LABELS[t], onlyTypes: ['synonym', 'antonym'] });
ok(only.categories.length === 2 && only.stats.types === 2,
    'onlyTypes 只保留指定类别（' + only.categories.map(c => c.key).join(',') + '）');

// 类别过多：超出的整个不画，但要报数
const manyT = {};
for (let i = 0; i < 20; i++) manyT['t' + i] = [{ target: 'w' + i }];
const capped = S.buildRadialCategories(manyT, { maxCategories: 14 });
ok(capped.categories.length === 14 && capped.stats.droppedTypes === 6,
    '类别超上限：只画 14 个，另外 6 个记在 droppedTypes（不静默消失）');

// labelOf 缺失时回退
const noLabel = S.buildRadialCategories({ hyponym: [{ target: 'bios' }] });
ok(noLabel.categories[0].label === 'hyponym', '没注入 labelOf 时回退成原始类型名（不崩）');

// 纯函数
const before11 = JSON.stringify(bioFlat());
S.buildRadialCategories(bioFlat(), { labelOf: (t) => LABELS[t] });
ok(JSON.stringify(bioFlat()) === before11, '不改入参');

console.log('\n======================================================================');
console.log((fail === 0 ? 'PASS  ' : 'FAIL  ') + pass + ' 项，' + fail + ' 项失败');
process.exit(fail === 0 ? 0 : 1);
