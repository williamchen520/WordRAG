/**
 * check_family_tree.js —— 词族树布局（中心 → 词根 → 成员）的无头断言
 *
 * 可复算的性质：
 *   · 中心词恒在 (0,0)，且是唯一 kind='center' 的节点
 *   · 词根节点都在 minRing 半径的圆上（多词根时）
 *   · 成员都在 memberRing 及更外的环上，不压住词根圈
 *   · 成员半径随 zipf 档位单调：zipf 越高半径越大；查不到 zipf 的给最小半径
 *   · 同一词根的成员落在同一扇区（多词根时）
 *   · 空成员/空词根时只画中心词，不硬造结构
 *   · 确定性：同输入两次输出逐字节一致
 *
 * 退出码 0 = 全过；1 = 有失败。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const SRC = path.join(ROOT, 'frontend', 'vue_latest', 'js', 'family-tree.js');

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
vm.runInContext(fs.readFileSync(SRC, 'utf8'), sandbox, { filename: 'family-tree.js' });

const layout = sandbox.computeFamilyTreeLayout;
const D = sandbox.FAMILY_TREE_DEFAULTS;
if (typeof layout !== 'function') {
    console.log('!! 没导出 computeFamilyTreeLayout');
    process.exit(1);
}

const EPS = 1e-6;

// 真实数据形态：成员含 word / zipf / zipf_band / shared（与 word_family.get_family 一致）
const mkMember = (word, zipf, shared) => ({ word: word, zipf: zipf, zipf_band: null, freq: 0, shared: shared || [] });

// ---- 1. 单词根：中心 → 成员直连 ----
{
    const spec = {
        center: 'port',
        roots: ['port'],
        members: [
            mkMember('import', 5.2, ['port']),
            mkMember('export', 4.8, ['port']),
            mkMember('transport', 4.2, ['port']),
            mkMember('report', 3.9, ['port']),
        ],
    };
    const r = layout(spec);
    const kinds = {};
    r.nodes.forEach(n => { kinds[n.kind] = (kinds[n.kind] || 0) + 1; });
    ok(kinds.center === 1, '单词根：恰好一个 center 节点');
    ok(kinds.member === 4, '单词根：4 个 member 节点');
    ok(kinds.root === undefined, '单词根：不画中间层 root 节点');
    const center = r.nodes.find(n => n.kind === 'center');
    ok(Math.abs(center.x) < EPS && Math.abs(center.y) < EPS, '中心词在 (0,0)');

    // 成员都在 memberRing 之外
    const minDist = r.nodes.filter(n => n.kind === 'member')
        .map(n => Math.sqrt(n.x * n.x + n.y * n.y));
    ok(minDist.every(d => d >= D.minRing - EPS), '成员都在 memberRing 之外，不压住中心');
}

// ---- 2. 多词根：中心 → 词根 → 成员三级 ----
{
    const spec = {
        center: 'dictionary',
        roots: ['dict', 'ary'],
        members: [
            mkMember('dictate', 4.0, ['dict']),
            mkMember('predict', 4.3, ['dict']),
            mkMember('contrary', 3.5, ['ary']),
            mkMember('primary', 4.1, ['ary']),
        ],
    };
    const r = layout(spec);
    const roots = r.nodes.filter(n => n.kind === 'root');
    ok(roots.length === 2, '多词根：2 个 root 节点');
    // 词根都在 minRing 圆上
    const rootDists = roots.map(n => Math.sqrt(n.x * n.x + n.y * n.y));
    ok(rootDists.every(d => Math.abs(d - D.minRing) < EPS), '词根都在 minRing 半径的圆上');

    // 同一词根的成员落在同一扇区（共享 dict 的两个成员在同一半区）
    const angleOf = (x, y) => Math.atan2(y, x);
    const dictMembers = r.nodes.filter(n => n.kind === 'member' && ['dictate', 'predict'].includes(n.label));
    const aryMembers = r.nodes.filter(n => n.kind === 'member' && ['contrary', 'primary'].includes(n.label));
    // 词根 dict / ary 分别位于不同角度；成员角度应接近各自词根角度
    const dictRoot = roots.find(n => n.label === 'dict');
    const aryRoot = roots.find(n => n.label === 'ary');
    const dictAngles = dictMembers.map(n => angleOf(n.x, n.y));
    const aryAngles = aryMembers.map(n => angleOf(n.x, n.y));
    const dictRootAng = angleOf(dictRoot.x, dictRoot.y);
    const aryRootAng = angleOf(aryRoot.x, aryRoot.y);
    ok(dictAngles.every(a => Math.abs(a - dictRootAng) < Math.PI / 2),
       '多词根：dict 成员都靠近 dict 词根扇区');
    ok(aryAngles.every(a => Math.abs(a - aryRootAng) < Math.PI / 2),
       '多词根：ary 成员都靠近 ary 词根扇区');
}

// ---- 3. 词频驱动半径：zipf 越高半径越大；查不到给最小 ----
{
    const spec = {
        center: 'x',
        roots: ['x'],
        members: [
            mkMember('verycommon', 6.5, ['x']),
            mkMember('common', 4.0, ['x']),
            mkMember('rare', 2.0, ['x']),
            mkMember('unknown', null, ['x']),   // zipf 查不到
        ],
    };
    const r = layout(spec);
    const byWord = {};
    r.nodes.filter(n => n.kind === 'member').forEach(n => { byWord[n.label] = n; });
    ok(byWord.verycommon.radius > byWord.common.radius, 'zipf 6.5 的半径 > zipf 4.0');
    ok(byWord.common.radius > byWord.rare.radius, 'zipf 4.0 的半径 > zipf 2.0');
    ok(byWord.rare.radius >= D.memberBase, '罕见词半径 >= memberBase');
    // 「查不到」给最小半径，且不小于罕见词的基础半径（不许当 0）
    ok(byWord.unknown.radius >= D.memberBase, 'zipf 查不到的成员也有基础半径，不当 0');
}

// ---- 4. 空词根/空成员：只画中心词 ----
{
    const r = layout({ center: 'solo', roots: [], members: [] });
    ok(r.nodes.length === 1 && r.nodes[0].kind === 'center', '空词根空成员：只画中心词');
    ok(r.edges.length === 0, '空词根空成员：无边');
}

// ---- 5. 确定性：同输入两次输出一致 ----
{
    const spec = {
        center: 'port',
        roots: ['port', 'ation'],
        members: [
            mkMember('import', 5.2, ['port']),
            mkMember('transportation', 4.0, ['port', 'ation']),
            mkMember('relation', 4.5, ['ation']),
        ],
    };
    const a = JSON.stringify(layout(spec));
    const b = JSON.stringify(layout(spec));
    ok(a === b, '确定性：同输入两次输出逐字节一致');
}

console.log('');
console.log('词族树布局守卫：' + pass + ' PASS / ' + fail + ' FAIL');
process.exit(fail ? 1 : 0);
