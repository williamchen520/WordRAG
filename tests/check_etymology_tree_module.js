/**
 * check_etymology_tree_module.js —— 词源树折叠模块的**行为**检查（V11.97）
 *
 * 为什么还要这一个（python 守卫 `check_etymology_split.py` 之外）：
 *   那个守卫 §5 是**源码级**的，而源码级检查有个天生的漏洞 ——
 *   模块头部的注释里写着 `metadata.merged` 这个正确的层级，于是
 *   `'metadata.merged' in js` 就算把代码改成读错层级也照样绿。
 *   （假绿检验 `_falsify_etymology_split.py` 的变异 F 正是这样**全身而退**的，
 *   rc=0、一条没红 —— 守卫自己骗过了自己。）
 *
 * 所以这里用 `vm` 把模块真跑起来（与 `check_ai_gate.js` 同一套做法），只看**取到了什么值**：
 *   1. 层级：字段放在 `metadata.merged` 里才取得到；放在顶层必须是取不到（这是静默 bug）；
 *   2. 降级：切不出来（两个字段都空）时，显示文本与翻译源必须**等于原文** —— 不许更差；
 *   3. 翻译源：有散文时送散文，**不许把整棵树送进模型**（V11.95 biology 复读事故）；
 *   4. 行数：折叠标题上的 N = 树块行数（不是散文行数、不是 0）。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_etymology_tree_module.js
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const SRC = path.join(ROOT, 'frontend', 'vue_latest', 'js', 'etymology-tree-module.js');

let pass = 0;
let fail = 0;

function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

// ---- 最小 Vue 替身：模块只用到 Vue.computed ----
const sandbox = {
    window: {},
    console: console,
    Vue: {
        computed: function (fn) {
            return { get value() { return fn(); } };
        }
    }
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(SRC, 'utf8'), sandbox, { filename: SRC });

if (typeof sandbox.window.createEtymologyTreeModule !== 'function') {
    console.log('!! 模块没有导出 window.createEtymologyTreeModule，后面的断言无从谈起');
    process.exit(1);
}

const RAW = 'Etymology tree\nProto-Italic *deikō\nLatin dīcō\nEnglish dictionary\n'
    + 'From Middle English dixionare, a learned borrowing from Medieval Latin dictiōnārium.';
const TREE = 'Proto-Italic *deikō\nLatin dīcō\nEnglish dictionary';
const PROSE = 'From Middle English dixionare, a learned borrowing from Medieval Latin dictiōnārium.';
const PROSE_ONLY = 'From Middle English fre, from Old English frēo (“free”).';

/**
 * @param {object} merged  放进 metadata.merged 的东西
 * @param {object} top     放进 metadata 顶层的东西（用来证明「放错层级就取不到」）
 */
function makeModule(merged, top, raw) {
    const ctx = {
        wordInfo: { value: { metadata: Object.assign({}, top || {}, { merged: merged || {} }) } },
        etymologyText: { value: raw === undefined ? RAW : raw }
    };
    return sandbox.window.createEtymologyTreeModule(ctx);
}

// ---- §1 层级：字段在 merged 里才取得到 ----
(function () {
    const m = makeModule({ etymology_tree: TREE, etymology_prose: PROSE });
    ok(m.etymologyTreeText.value === TREE, '§1.1 读得到 metadata.merged.etymology_tree');
    ok(m.etymologyProseText.value === PROSE, '§1.2 读得到 metadata.merged.etymology_prose');
    ok(m.etymologyTreeLines.value === 3, '§1.3 行数 = 树块行数（3），实际 ' + m.etymologyTreeLines.value);
    ok(m.hasEtymologyTree.value === true, '§1.4 有树时折叠块出现');
    ok(m.etymologyDisplayText.value === PROSE, '§1.5 有散文时正文显示散文（不是整段原文）');
    ok(m.etymologyTranslationSource.value === PROSE,
        '§1.6 翻译源 = 散文（整棵树不许进模型），实际 ' + JSON.stringify(m.etymologyTranslationSource.value.slice(0, 40)));
})();

// ---- §2 放错层级必须取不到（这是「静默 bug」，只能靠跑一遍抓） ----
(function () {
    const m = makeModule({}, { etymology_tree: TREE, etymology_prose: PROSE });
    ok(m.etymologyTreeText.value === '', '§2.1 字段在 metadata 顶层时取到的是空串（读错层级 = 永不出现）');
    ok(m.etymologyProseText.value === '', '§2.2 同上（etymology_prose）');
    ok(m.hasEtymologyTree.value === false, '§2.3 读错层级时折叠块不出现（而不是显示一棵空树）');
    // 取不到就要退回原文，用户看到的与改版前一模一样
    ok(m.etymologyDisplayText.value === RAW,
        '§2.4 取不到时显示文本退回原文（降级不许更差）');
})();

// ---- §3 切不出来：两个字段都空 ----
(function () {
    const m = makeModule({ etymology_tree: '', etymology_prose: '' });
    ok(m.hasEtymologyTree.value === false, '§3.1 切不出来 → 折叠块不出现');
    ok(m.etymologyTreeLines.value === 0, '§3.2 切不出来 → 行数为 0（不是 NaN / 1）');
    ok(m.etymologyDisplayText.value === RAW, '§3.3 切不出来 → 正文 = 原文（与改版前一致）');
    ok(m.etymologyTranslationSource.value === RAW, '§3.4 切不出来 → 翻译源 = 原文');

    // 纯散文的词（库里 90.2% 是这种）：字段干脆不存在
    const m2 = makeModule({}, {}, PROSE_ONLY);
    ok(m2.etymologyDisplayText.value === PROSE_ONLY, '§3.5 纯散文的词：正文原样');
    ok(m2.etymologyTranslationSource.value === PROSE_ONLY, '§3.6 纯散文的词：翻译源原样');
})();

// ---- §4 字段缺失 / wordInfo 为空：不许崩、不许显示 undefined ----
(function () {
    const empty = sandbox.window.createEtymologyTreeModule({
        wordInfo: { value: null },
        etymologyText: { value: '' }
    });
    ok(empty.etymologyTreeText.value === '', '§4.1 wordInfo 为空 → 树文本为空串');
    ok(empty.hasEtymologyTree.value === false, '§4.2 wordInfo 为空 → 折叠块不出现');
    ok(empty.etymologyDisplayText.value === '', '§4.3 wordInfo 为空 → 显示文本为空（不是 undefined）');

    const noMeta = sandbox.window.createEtymologyTreeModule({
        wordInfo: { value: {} },
        etymologyText: { value: PROSE_ONLY }
    });
    ok(noMeta.etymologyDisplayText.value === PROSE_ONLY, '§4.4 没有 metadata → 退回原文');
})();

// ---- §5 翻译源里不许出现树行（V11.95 复读事故的回归闸） ----
(function () {
    const m = makeModule({ etymology_tree: TREE, etymology_prose: PROSE });
    const src = m.etymologyTranslationSource.value;
    ok(src.indexOf('Proto-Italic') === -1 && src.indexOf('Etymology tree') === -1,
        '§5.1 翻译源里没有树行（有散文时）');
    // 切不出来时送原文，那里面**当然**有树 —— 这时靠 MT 复读防护拦，不靠这里
    const m2 = makeModule({ etymology_tree: '', etymology_prose: '' });
    ok(m2.etymologyTranslationSource.value === RAW,
        '§5.2 切不出来时送原文（此时树在里面是已知的，由 V11.95 的复读闸兜底）');
})();

console.log('');
console.log('='.repeat(70));
if (fail) {
    console.log('FAIL  ' + fail + ' 项未通过（PASS ' + pass + '）');
    process.exit(1);
}
console.log('PASS  ' + pass + ' 项全部通过');
