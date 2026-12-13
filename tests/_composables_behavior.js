#!/usr/bin/env node
/**
 * 10 个 composable 的**行为级**测试（V11.136）。
 *
 * 这一层不看返回键，而是真的调用工厂，验证：
 *   · 搜索历史的去重 / 上限 / 清空 / 读坏提示；
 *   · AI 消息 200 条上限、apiKey 不回显、默认模式；
 *   · shell 的提示追加 / 关闭、标签页数量、免责/帮助初值；
 *   · graph 的深度初值、筛选语义、统计零值；
 *   · vocab / quiz / lookup / sync / detail / local-ui 的初值形状。
 *
 * 不加载真实 Vue：用最小 stub（ref / reactive / watch）驱动工厂。
 * 由 tests/check_composables_behavior.py 调用。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const JS_DIR = path.join(ROOT, 'frontend', 'vue_latest', 'js');

let pass = 0;
let fail = 0;
function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS ' + msg); }
    else { fail += 1; console.log('  FAIL ' + msg); }
}
function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

// ---- 最小 Vue / 浏览器桩 ----
const watchers = [];
const Vue = {
    ref: function(v) { return { value: v }; },
    reactive: function(o) { return o; },
    watch: function(src, cb, opts) { watchers.push({ src: src, cb: cb, opts: opts }); }
};

const writes = {};
let storeResult = { value: [], status: 'ok' };
let lastProblem = '';
const localStorage = { removed: [], removeItem: function(k) { this.removed.push(k); } };

const sandbox = {
    window: { Vue: Vue, localStorage: localStorage },
    Vue: Vue,
    console: console,
    localStorage: localStorage,
    GRAPH_CONFIG: { maxDepth: 2 },
    VOCAB_SETTINGS_DEFAULTS: { wordsPerDay: 10, reviewLimit: 50 },
    readStoreJson: function() { return storeResult; },
    writeStoreJson: function(k, v) { writes[k] = JSON.parse(JSON.stringify(v)); },
    storeProblemText: function() { return lastProblem; }
};
sandbox.window.localStorage = localStorage;

const FILES = [
    'use-search-session.js', 'use-ai-session.js', 'use-shell-session.js',
    'use-graph-session.js', 'use-vocab-session.js', 'use-quiz-session.js',
    'use-lookup-session.js', 'use-sync-session.js', 'use-detail-session.js',
    'use-local-ui-session.js'
];
for (const f of FILES) {
    const src = fs.readFileSync(path.join(JS_DIR, f), 'utf8');
    vm.runInNewContext(src, sandbox, { filename: f });
}

// ---- 1. 搜索 ----
console.log('\n§1 use-search-session');
const notices = [];
let s = sandbox.window.createSearchSession({ addStorageNotice: function(t) { notices.push(t); } });
ok(s.searchWord.value === '' && s.loading.value === false && s.wordInfo.value === null,
    '初值：空词 / 未加载 / 无词条');
s.addToHistory('alpha');
s.addToHistory('alpha');
ok(eq(s.searchHistory.value, ['alpha']), '历史去重（同词只留一条）');
for (let i = 0; i < 60; i += 1) s.addToHistory('w' + i);
ok(s.searchHistory.value.length === 50, '历史上限 50 条');
ok(writes['vue_demo_history'] && writes['vue_demo_history'].length === 50,
    '写入 localStorage 的也是 50 条');
s.clearHistory();
ok(eq(s.searchHistory.value, []) && localStorage.removed.indexOf('vue_demo_history') >= 0,
    '清空历史同时删 localStorage');
storeResult = { value: [], status: 'corrupt' };
lastProblem = 'STORE_PROBLEM';
const s2 = sandbox.window.createSearchSession({ addStorageNotice: function(t) { notices.push(t); } });
ok(notices.indexOf('STORE_PROBLEM') >= 0, '读坏时把提示交给 addStorageNotice');

// ---- 2. AI ----
console.log('\n§2 use-ai-session');
const ai = sandbox.window.createAISession();
ok(ai.aiEnabled.value === false && ai.aiStatus.value === '检查中...', 'AI 初值：未启用 / 检查中');
ok(ai.aiSettings.mode === 'auto' && ai.aiSettings.apiKey === '' && ai.aiSettings.keySet === false,
    'AI 设置默认 auto / key 空 / 不回显');
ok(ai.aiSettings.sys === null, 'sysinfo 初值 null（不限制本地模型）');
for (let i = 0; i < 201; i += 1) ai.aiMessages.value.push({ i: i });
watchers.forEach(function(w) { w.cb(ai.aiMessages.value); });
ok(ai.aiMessages.value.length === 200, '消息 watcher 截到最近 200 条');

// ---- 3. shell ----
console.log('\n§3 use-shell-session');
const sh = sandbox.window.createShellSession();
sh.addStorageNotice('A');
sh.addStorageNotice('B');
ok(sh.storageNotice.value === 'A  B', '存储故障提示用两个空格拼接');
sh.dismissStorageNotice();
ok(sh.storageNotice.value === '', 'dismiss 清空提示');
ok(sh.tabs.length === 4 && sh.tabs[0].id === 'word', '四个标签页，首项 word');
ok(sh.consent.needs === false && sh.help.sys === null, '免责 needs=false / 帮助 sys=null');

// ---- 4. graph ----
console.log('\n§4 use-graph-session');
const gr = sandbox.window.createGraphSession();
ok(gr.maxDepth.value === 2, 'maxDepth 取 GRAPH_CONFIG.maxDepth');
ok(gr.filterActive.value === false && eq(gr.selectedRelationTypes.value, []),
    '筛选初值：未显式选择');
ok(gr.graphStats.nodes === 0 && gr.graphStats.ringHidden === 0, '图谱统计零值');
ok(gr.relationTypeOptions.length === 16, '关系类型选项 16 条');

// ---- 5. vocab ----
console.log('\n§5 use-vocab-session');
const vo = sandbox.window.createVocabSession();
ok(eq(vo.vocabWords.value, {}), '单词本初值空对象');
ok(vo.vocabSettings.value.wordsPerDay === 10, '设置取 VOCAB_SETTINGS_DEFAULTS');
ok(vo.vocabActiveTab.value === 'today' && vo.reportTab.value === 'overview', '默认标签 today / overview');
ok(vo.planFormDailyNew.value === 30 && vo.planMsg.value === '', '每日计划初值 30 / 无提示');

// ---- 6. quiz ----
console.log('\n§6 use-quiz-session');
const qz = sandbox.window.createQuizSession();
ok(qz.quizActive.value === false && qz.quizIndex.value === 0, '测验未开始 / 索引 0');
ok(qz.quizFinished.value === false && eq(qz.quizResults.value, []), '未结束 / 无结果');
ok(qz.clozeProgress.value.done === 0 && qz.clozeProgress.value.total === 0, '挖空进度 0/0');

// ---- 7. lookup ----
console.log('\n§7 use-lookup-session');
const lk = sandbox.window.createLookupSession();
ok(eq(lk.collocations.value, {}) && eq(lk.wordnet.value, {}) && eq(lk.usPron.value, {}),
    '六组面板初值都是空对象');
ok(lk.familyLimit.value === 20 && lk.familyViewMode.value === 'list', '词族默认 20 / list');

// ---- 8. sync ----
console.log('\n§8 use-sync-session');
const sy = sandbox.window.createSyncSession();
ok(sy.syncStatus.value === 'off' && sy.syncUser.value === '', '同步默认 off / 无用户');
ok(sy.showImportPanel.value === false && sy.importBlockedReason.value === '',
    '导入面板关闭 / 无拒绝理由');

// ---- 9. detail ----
console.log('\n§9 use-detail-session');
const de = sandbox.window.createDetailSession();
ok(de.definitionGroupsExpanded.value === false, '释义分组默认折叠');
ok(de.morphologyLoading.value === false && de.morphologyTime.value === 0, '构词法未加载 / 耗时 0');
ok(de.translatedText.value === '' && de.isTranslating.value === false, '整词翻译初值空 / 未翻译');

// ---- 10. local UI ----
console.log('\n§10 use-local-ui-session');
const lu = sandbox.window.createLocalUiSession();
ok(lu.soundEnabled.value === true, '音效默认开');
ok(lu.isSearchRecording.value === false && lu.isAIRecording.value === false, '两路录音默认关');
ok(lu.examplesExpanded.value === false && lu.legacyFavNotice.value === '', '例句折叠 / 旧收藏提示初值');

console.log('\n' + '='.repeat(60));
console.log('PASS ' + pass + ' / FAIL ' + fail);
process.exit(fail === 0 ? 0 : 1);
