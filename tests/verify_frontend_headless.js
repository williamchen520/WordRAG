// verify_frontend_headless.js —— 前端无头运行时验证（T1 的自动化部分）
//
// 来源：CodeBuddy 在 2026-10-16 03:00 临时写的 _verify_v1114.js（211 行），
//       因被 Undo 误删而丢失，此处抢救为正式文件。原作者的验证思路保留不变。
//
// 目的：不加浏览器、不用人眼，也能抓到 ReferenceError / "xxx is not a function"
//       这类会在浏览器里表现为**整站白屏**的问题，并真实执行 setup() 之后
//       注入合成数据，检查曲线 / 测验 / 报告 / 词表 / txt 解析的真实产出。
//
// 用法（在仓库根目录）：
//     node tests/verify_frontend_headless.js
//   退出码：0 = 全通过；1 = 发现问题
//
// 注意：本脚本只做「运行时能不能跑通」，不做「长得好不好看」。
//       视觉渲染（SVG 到底画没画出来、布局有没有错位）仍须浏览器实机确认。

const fs = require('fs');
const vm = require('vm');
const path = require('path');

const D = path.join(__dirname, '..', 'frontend', 'vue_latest', 'js');
const noop = () => {};

// 「今天」一律按**本地时区**算，与前端 utils.js 的 getTodayStr() 同口径。
// ⚠️ 千万别用 toISOString() —— 它给的是 UTC：在东八区的 00:00–08:00 之间会比本地日期
//    早一天，注入的日期全成「昨天」，第 15 节（每日计划）整段误红
//    （2026-10-17 00:02 实测踩到，见 AGENTS §6）。
const isoLocal = (d) => {
    const p = (n) => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
};
const el = () => ({
    style: {}, appendChild: noop, removeChild: noop, setAttribute: noop,
    removeEventListener: noop, addEventListener: noop, remove: noop,
    classList: { add: noop, remove: noop, contains: () => false },
    getBoundingClientRect: () => ({ width: 800, height: 600, top: 0, left: 0 }),
    children: [], childNodes: [], innerHTML: '', textContent: '', value: ''
});

global.window = global;
// V11.20：initGraph 在末尾注册 window resize 监听（graph-module.js:281）。
// 因为 global.window === global，补上这两个桩，initGraph 才能真跑完 ——
// 否则只能像以前那样「跳过 onMounted」。
global.addEventListener = noop;
global.removeEventListener = noop;
global.document = {
    querySelector: () => el(), querySelectorAll: () => [], getElementById: () => el(),
    createElement: () => el(), body: { appendChild: noop, removeChild: noop },
    addEventListener: noop, removeEventListener: noop, documentElement: el()
};
global.localStorage = {
    _d: {},
    getItem(k) { return this._d[k] === undefined ? null : this._d[k]; },
    setItem(k, v) { this._d[k] = String(v); },
    removeItem(k) { delete this._d[k]; }
};
// V11.31：记下**真正**传给 cytoscape() 的样式表，交给第 20 节做合法性校验。
// 动机：本回归用的是 cytoscape 桩，**从不解析样式表**。于是 `node:hover` 这种非法选择器
//       被 cytoscape 静默降级成 `node`、命中全部元素，把「边默认淡化」整个设计盖掉，
//       而 19 节全绿一点都照不出来（见 AGENTS §6）。这类错必须单独钉一遍。
let cyStyleCaptured = null;
const cyStub = (opts) => {
    if (opts && opts.style) cyStyleCaptured = opts.style;
    return {
        add: noop, remove: noop, layout: () => ({ run: noop, stop: noop }),
        nodes: () => ({ length: 0, forEach: noop, map: () => [], filter: () => [] }),
        edges: () => ({ length: 0, forEach: noop, filter: () => [] }),
        getElementById: () => ({ length: 0, data: noop }),
        on: noop, off: noop, zoom: noop, fit: noop, center: noop, destroy: noop,
        batch: () => ({ end: noop }), elements: () => ({ length: 0, forEach: noop })
    };
};
global.cytoscape = cyStub;
global.fetch = () => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({}) });
global.navigator = { userAgent: 'node', language: 'zh-CN', onLine: true };
global.alert = noop; global.confirm = () => true; global.prompt = () => null;
global.setTimeout = setTimeout; global.clearTimeout = clearTimeout;
global.setInterval = noop; global.clearInterval = noop;
global.requestAnimationFrame = noop;
global.SpeechSynthesisUtterance = function () {};
global.speechSynthesis = { speak: noop, cancel: noop };
global.AudioContext = function () { return { createGain: noop, destination: {}, currentTime: 0, sampleRate: 44100 }; };
global.webkitAudioContext = global.AudioContext;
global.SpeechRecognition = undefined;
global.webkitSpeechRecognition = undefined;
global.URL = URL; global.Blob = function () {}; global.FileReader = function () {};
global.TextDecoder = TextDecoder; global.TextEncoder = TextEncoder;

// Vue 桩：捕获 createApp options 以便手动跑 setup；computed 用惰性 getter 更接近真实行为
//
// ⚠️ watch 必须真的去调回调。这里原来写的是 `watch: () => noop` ——
//    于是**所有靠 watch 驱动的行为在无头环境里完全是瞎的**，而测试照样全绿。
//    V11.22 交付后自查时踩到：用下拉框切词表要同步「每日计划」输入框，修法是挂 watcher，
//    第一版 15.9 断言因此在桩里永远绿（假绿），查了半天才发现是桩的问题。
//    近似之处：只认「整个 .value 被换掉」这一层，不做深层 proxy 追踪（deep: true 也只看这一层）。
let captured = null;
const mounted = [];
const refState = new WeakMap();          // ref 对象 -> { v, subs }，用 WeakMap 避免改动 ref 自身的形状
const makeRef = (v) => {
    const st = { v: v, subs: [] };
    const r = {};
    Object.defineProperty(r, 'value', {
        get() { return st.v; },
        set(nv) {
            const old = st.v;
            st.v = nv;
            if (old === nv) return;
            for (const w of st.subs.slice()) {
                if (w.sync) w.cb(nv, old);
                else Vue.nextTick(() => w.cb(nv, old));
            }
        },
        enumerable: true,
        configurable: true
    });
    refState.set(r, st);
    return r;
};
const makeWatch = (src, cb, opts) => {
    const w = { sync: !!(opts && opts.flush === 'sync'), cb: cb };
    const list = Array.isArray(src) ? src : [src];
    list.forEach((s) => { const st = refState.get(s); if (st) st.subs.push(w); });
    return () => list.forEach((s) => {
        const st = refState.get(s);
        if (!st) return;
        const i = st.subs.indexOf(w);
        if (i >= 0) st.subs.splice(i, 1);
    });
};
global.Vue = {
    ref: makeRef,
    reactive: (o) => o,
    computed: (fn) => ({ get value() { try { return fn(); } catch (e) { return null; } } }),
    watch: makeWatch,
    nextTick: (f) => (f && f()),
    onMounted: (fn) => mounted.push(fn),
    // V11.128：加了 `directive` —— app.js 现在在 mount 前注册 v-press，
    // 桩里没有这个方法就会在启动时抛 TypeError，整轮回归变成"白屏"而不是"某节失败"。
    createApp: (opts) => { captured = opts; return { mount: () => ({}), use: noop, component: noop, config: {}, directive: noop }; }
};

// V11.29：FILES 不再手抄一份 —— 直接从 index.html 解析（顺序 = 依赖顺序）。
// 原来这里手抄了同样的 17 个文件、index.html 里再写一遍，两份谁都不校验谁：
// 顺序错在浏览器里是 ReferenceError 白屏，而本回归**照样全绿**（它按自己那份手抄的顺序跑）。
// 这是「同一件事只许一份实现」的直接违例 —— 所以现在 index.html 是唯一来源。
const INDEX_HTML = path.join(__dirname, '..', 'frontend', 'vue_latest', 'index.html');
const HTML = fs.readFileSync(INDEX_HTML, 'utf8');
const FILES = (HTML.match(/<script\s+src="js\/[^"]+"><\/script>/g) || [])
    .map((t) => t.replace(/^<script\s+src="js\//, '').replace(/"\s*><\/script>$/, ''));

let ok = true;
const say = (...a) => console.log(...a);

say('=== 1) 加载 ' + FILES.length + ' 个模块（顺序取自 index.html） ===');
if (!FILES.length) {
    say('  FAIL 没能从 index.html 解析出任何 js/ 脚本（选择器或写法变了？）'); ok = false;
} else if (FILES[FILES.length - 1] !== 'app.js') {
    say('  FAIL 最后一个必须是 app.js（唯一调度者，它要在所有模块之后再执行），实际是 '
        + FILES[FILES.length - 1]); ok = false;
} else {
    const onDisk = fs.readdirSync(D).filter((f) => f.endsWith('.js')).sort();
    const missing = onDisk.filter((f) => FILES.indexOf(f) < 0);
    const ghost = FILES.filter((f) => onDisk.indexOf(f) < 0);
    if (missing.length) {
        say('  FAIL js/ 下这些文件没被 index.html 加载（新模块会静默不生效）: ' + missing.join(', ')); ok = false;
    } else if (ghost.length) {
        say('  FAIL index.html 引用了不存在的文件: ' + ghost.join(', ')); ok = false;
    } else {
        say('  OK   顺序: ' + FILES.join(' → '));
        say('  OK   js/ 下 ' + onDisk.length + ' 个 .js 与 index.html 完全对应（无孤儿、无幽灵）');
    }
}
for (const f of FILES) {
    try {
        vm.runInThisContext(fs.readFileSync(path.join(D, f), 'utf8'), { filename: f });
        say('  OK   ' + f);
    } catch (e) {
        say('  FAIL ' + f + ' : ' + e.message); ok = false;
    }
}

say('\n=== 2) 工厂函数（按 index.html 顺序）===');
const FACTORIES = ['createVocabModule', 'createAnkiModule', 'createSpeechModule', 'createAIModule',
    'createMorphologyModule', 'createSenseTagModule', 'createGraphModule', 'createClozeModule', 'createQuizModule',
    'createReportModule',
    'createPlanModule', 'createAIAdviceModule'];
for (const n of FACTORIES) {
    const has = typeof global[n] === 'function';
    if (!has) ok = false;
    say('  ' + (has ? 'OK  ' : 'FAIL') + ' ' + n);
}
const syncKeys = ['createVocabSyncModule']
    .filter(k => typeof global[k] === 'function');
if (!syncKeys.length) ok = false;
say('  ' + (syncKeys.length ? 'OK  ' : 'FAIL') + ' createVocabSyncModule（vocab-sync.js 的导出名）');

const familyFactories = ['createFamilyModule'].filter(k => typeof global[k] === 'function');
if (!familyFactories.length) ok = false;
say('  ' + (familyFactories.length ? 'OK  ' : 'FAIL') + ' createFamilyModule（family-module.js 的导出名）');

const collocFactories = ['createCollocationModule'].filter(k => typeof global[k] === 'function');
if (!collocFactories.length) ok = false;
say('  ' + (collocFactories.length ? 'OK  ' : 'FAIL') + ' createCollocationModule（collocation-module.js 的导出名）');

// V11.79：AI 设置弹窗（只打 /api/ai/*，不新建 ref）
const aiSettingsFactories = ['createAISettingsModule'].filter(k => typeof global[k] === 'function');
if (!aiSettingsFactories.length) ok = false;
say('  ' + (aiSettingsFactories.length ? 'OK  ' : 'FAIL') + ' createAISettingsModule（ai-settings-module.js 的导出名）');

say('\n=== 3) 真实执行 setup() ===');
if (!captured || typeof captured.setup !== 'function') {
    say('  FAIL 未捕获到 setup'); ok = false;
} else {
    try {
        const t0 = Date.now();
        const ex = captured.setup();
        global.__EX = ex;
        say('  OK   setup() 通过，' + (Date.now() - t0) + 'ms，暴露 ' + Object.keys(ex).length + ' 个名字');
        say('  appVersion = ' + ex.appVersion);

        const need = ['toggleVocabBook', 'isInVocabBook', 'addToVocabBook', 'getForgettingCurve',
            'getWordProgressList', 'getVocabStats', 'markWordReviewed', 'getTodayNewWords',
            'getTodayReviewWords', 'importWordsFromText', 'parseWordList', 'changeStage',
            'getStudyReport', 'getQuizStats', 'startQuiz', 'currentQuestion',
            'submitAnswer', 'nextQuestion',
            // V11.17 词族：模板里出现的名字（漏一个就是整站白屏）
            'loadWordFamily', 'loadMoreFamily', 'toggleFamilyPick', 'setFamilyPickAll',
            'addPickedFamily', 'openFamilyWord', 'checkFamilyIndex', 'familyWord',
            'familyRoots', 'familyMembers', 'familyLoading', 'familyError',
            'familyIndexReady', 'familyIndexHint', 'familyIndexStats', 'familyPicked',
            'familyPickedCount', 'familyAddMsg', 'familyLimit',
            // V11.28：词根/词缀判定（词缀不许冒充词根）
            'familyKind', 'familyIgnored',
            // V11.19 双语翻译失败态 + 重试（模板里绑了 click，漏一个整站白屏）
            'isTranslationFailed', 'retryFailedTranslations',
            // V11.20 图谱导出（模板里绑了 click / v-if，漏一个整站白屏）
            'exportGraphPNG', 'exportGraphJSON', 'graphExportMsg', 'graphExportErr',
            // V11.21 AI 建议 / 记忆提示 / 错词分析（同样绑了 click / v-if / v-html）
            'openStudyAdvice', 'openWrongAnalysis', 'rerunAdvice', 'closeAdvice',
            'askMemoryTip', 'closeMemoryTip', 'formatAIAnswer',
            'adviceOpen', 'adviceKind', 'adviceLoading', 'adviceText', 'adviceError',
            'adviceScope', 'advicePrompt', 'tipWord', 'tipLoading', 'tipText', 'tipError',
            // V11.22 每日计划（模板里绑了 click / v-if / v-model，漏一个整站白屏）
            'getStudyPlan', 'getDailyPlan', 'saveStudyPlan', 'applyTargetDailyNew',
            'resetStudyPlan', 'syncPlanForm', 'planFormDailyNew', 'planMsg', 'planErr',
            // V11.22 口径修正：两个今日计数器（计划页与「今日新词」共用）
            'countNewLearnedToday', 'countReviewedToday',
            // V11.24 收藏并入单词本（模板里绑了 click / v-if / {{ }}，漏一个整站白屏）
            'inVocabBook', 'vocabBookCount', 'legacyFavNotice', 'dismissLegacyFavNotice',
            'migrateLegacyFavorites',
            // V11.25 词表导入导出（模板里绑了 click / v-if，漏一个整站白屏）
            'exportVocab', 'ankiExportMsg', 'ankiExportErr',
            'parseVocabText', 'buildAnkiTsv', 'buildCsv', 'describeVocabFile',
            'wordsInActiveDeck',
            // V11.26 本地存储形态加固（顶部横幅绑了 v-if / click，漏一个整站白屏）
            'storageNotice', 'dismissStorageNotice',
            // V11.27 例句挖空（模板里绑了 click / v-if / v-for / {{ }}，漏一个整站白屏）
            'startClozeQuiz', 'clozeItems', 'clozeLoading', 'clozeProgress', 'clozeSkipped',
            'clozeHintUsed', 'clozeMsg', 'clozeErr', 'showClozeHint', 'exportClozeAnki',
            'pickClozeSentence', 'buildClozeItem', 'clozeAnswerMatches', 'splitSentences',
            'isUsableClozeSentence', 'fetchClozeSentences',
            'buildAnkiClozeTsv', 'ankiFileName', 'clozeRejectReason', 'importBlockedReason',
            // 云同步面板（V11.11）绑定的名字：模块用 ...spread 进 return，
            // **光读 app.js 看不出来缺没缺** —— 必须靠运行期点名，否则按钮会变成静默失效的死按钮。
            // （V11.26 加进来时先验了一遍，11 个名字当时都在；列出来是防以后被删。）
            'syncInit', 'syncRegister', 'syncLogin', 'syncLogout', 'syncPull', 'syncPush',
            'syncNow', 'scheduleSync', 'isLoggedIn', 'syncUser', 'syncPass', 'syncStatus',
            'syncMessage', 'syncLastAt', 'syncPanelOpen',
            // V11.29 补齐：这 4 个名字**被别的模块跨模块读取**，却一直不在本清单里 ——
            // 清单只钉「模板引用的名字」（防白屏），不钉「模块↔模块调用」。
            // 已实测漏网的后果：把 switchTab 改名，整轮回归 exit 0 / 全绿，一点不报错
            //（消费方是 `if (ctx.switchTab)` 守卫调用 → 静默失败）。契约自此覆盖跨模块调用。
            // 与 tests/check_ctx_contract.py 的关系：那边管「谁依赖谁」（自动生成、防漂移），
            // 这边管「这个名字运行期真的存在」（手写、防白屏），两者互补。
            'switchTab', 'getDailyQuota', 'saveVocab',
            // V11.35 义项级语域/主题标签（模板里绑了 v-for / v-if / {{ }}，漏一个整站白屏）
            'definitionTags', 'tagStats', 'registerSummary', 'showTagSummary',
            'tagMismatch', 'defRegisters', 'defTopics',
            // V11.36 搭配网络（模板里绑了 v-if / v-for / {{ }} / :title，漏一个整站白屏）
            'collocStats', 'collocLoading', 'collocError', 'collocEmptyReason', 'collocWord',
            'collocFound', 'collocLeft', 'collocRight', 'collocHidden', 'collocStrength',
            'loadCollocations', 'resetCollocations', 'collocMatchesWord', 'collocAvailable',
            // V11.124 ⑤ 语境例句（模板里绑了 v-if / v-for / :class / {{ }}）
            'collocHasExamples', 'collocExampleList', 'collocExampleCaption',
            'collocExampleHiddenText', 'collocExampleReasonText',
            'currentScopeName',
            // V11.79 AI 设置弹窗（模板里绑了 click / v-if / v-for / v-model / :class，
            // 漏一个就是整站白屏；key 只显示掩码，所以 aiMask 也必须在）
            'aiSettings', 'aiSettingsSummary', 'aiPresets', 'aiMask',
            'openAISettings', 'closeAISettings', 'loadAIConfig', 'applyAISettingPreset',
            'testAIConnection', 'saveAISettings', 'clearAISettings'];
        const miss = need.filter(k => ex[k] === undefined);
        const dup = need.filter((k, i) => need.indexOf(k) !== i);
        if (dup.length) { say('  !! 清单里有重复项（会虚报总数）: ' + dup.join(', ')); ok = false; }
        if (miss.length) { say('  !! 模板需要但未暴露: ' + miss.join(', ')); ok = false; }
        else say('  OK   ' + need.length + ' 项关键接口全部暴露');

        // ---- 注入合成数据，验证各功能真实产出 ----
        const today = new Date();
        const iso = (d) => isoLocal(d);
        const yst = new Date(today.getTime() - 86400000);
        // 测验答题会调用 markWordReviewed 把词推进未来，污染后续用例。
        // 所以把造数据抽成 seed()，需要干净状态的地方重新调用一次。
        const seed = () => {
            ex.vocabWords.value = {
                apple: { word: 'apple', meaning: '苹果', addedDate: iso(yst), reviewCount: 2, mastered: false,
                         nextReviewDate: iso(yst), lastReviewDate: iso(yst), ef: 2.5, interval: 6, repetition: 2,
                         history: [{ date: iso(yst), quality: 'good' }, { date: iso(today), quality: 'hard' }] },
                banana: { word: 'banana', meaning: '香蕉', addedDate: iso(today), reviewCount: 0, mastered: false,
                          nextReviewDate: iso(today), lastReviewDate: null, ef: 2.5, interval: 0, repetition: 0, history: [] },
                cherry: { word: 'cherry', meaning: '樱桃', addedDate: iso(yst), reviewCount: 6, mastered: true,
                          nextReviewDate: iso(today), lastReviewDate: iso(today), ef: 1.4, interval: 45, repetition: 5,
                          history: [{ date: iso(today), quality: 'forgot' }] }
            };
        };
        seed();

        say('\n=== 4) 学习曲线数据（对应验收项 1）===');
        const c = ex.getForgettingCurve();
        const pts = p => (p.match(/L/g) || []).length + 1;
        say('  不复习 forgetPath 点数 = ' + pts(c.forgetPath));
        say('  间隔复习 reviewPath 点数 = ' + pts(c.reviewPath));
        say('  两条线是否不同 = ' + (c.forgetPath !== c.reviewPath));
        say('  复习点标记数 = ' + c.markers.length + '，间隔 = [' + c.intervals.join(', ') + ']');
        say('  纵轴刻度 = ' + c.gridY.map(g => g.label).join('/') + '，横轴刻度 = ' + c.gridX.map(g => g.label).join('/'));
        const coords = (p) => (p.match(/-?\d+\.?\d*/g) || []).map(Number);
        const fv = coords(c.forgetPath), rv = coords(c.reviewPath);
        const badFv = fv.filter(v => !isFinite(v)).length, badRv = rv.filter(v => !isFinite(v)).length;
        say('  坐标中含 NaN/Infinity 的个数: forget=' + badFv + ' review=' + badRv);
        if (badFv || badRv || c.forgetPath === c.reviewPath) ok = false;

        say('\n=== 5) 每词进度（对应验收项 1 下半）===');
        const pg = ex.getWordProgressList();
        say('  词数 = ' + pg.length);
        pg.forEach(p => say('    ' + p.word + '  ' + p.reviewCount + '/' + p.total +
            '  ' + p.percent + '%  掌握=' + p.mastered + ' 待复习=' + p.due));
        if (pg.length !== 3 || !pg.some(p => p.mastered)) ok = false;

        say('\n=== 6) 测验（对应验收项 2）===');
        // 注意：接口真名是 currentQuestion() / submitAnswer() / nextQuestion()，
        // 不是 currentQuizQuestion / answerQuiz（最初版本的验证器猜错了名字，
        // 导致这里报出「未生成题目」的假阴性）。
        try {
            for (const s of ['choice', 'spell']) {
                ex.startQuiz(s);
                const q = ex.currentQuestion();
                if (!q) { say('  [' + s + '] FAIL 未生成题目'); ok = false; continue; }
                const opts = q.options || [];
                say('  [' + s + '] 题目=' + JSON.stringify(q.word || q.prompt) +
                    '  选项数=' + opts.length + '  答案=' + JSON.stringify(q.answer));

                if (s === 'choice') {
                    if (opts.length < 2) { say('         FAIL 选项不足 2 个'); ok = false; continue; }
                    const hasAns = opts.indexOf(q.answer) >= 0;
                    say('        选项含正确答案 = ' + hasAns);
                    if (!hasAns) ok = false;
                    ex.submitAnswer(q.answer);                 // 故意答对
                    const st = ex.getQuizStats();
                    say('        答对后 总题=' + st.total + ' 正确=' + st.correct +
                        ' 正确率=' + st.accuracy + '%');
                    if (st.total !== 1 || st.correct !== 1) {
                        say('         FAIL 答对未被正确计入'); ok = false;
                    }
                    ex.nextQuestion();
                } else {
                    ex.submitAnswer('__definitely_wrong__');   // 故意答错
                    const st = ex.getQuizStats();
                    say('        答错后 总题=' + st.total + ' 错题数=' + st.wrong.length +
                        ' 正确率=' + st.accuracy + '%');
                    if (st.total !== 1 || st.wrong.length !== 1) {
                        say('         FAIL 答错未被正确计入'); ok = false;
                    }
                }
            }
        } catch (e) { say('  FAIL 测验调用抛错: ' + e.message); ok = false; }

        say('\n=== 7) 学习报告（对应验收项 3）===');
        try {
            const r = ex.getStudyReport();
            say('  顶层字段: ' + Object.keys(r).join(', '));
        } catch (e) { say('  FAIL getStudyReport 抛错: ' + e.message); ok = false; }

        say('\n=== 8) txt 解析 / GBK（对应验收项 5）===');
        const samples = ['apple 苹果\nbanana\t香蕉\n# 注释\ncherry, 樱桃',
                         '1. apple /ˈæpl/ 苹果\n2. banana 香蕉'];
        samples.forEach((s, i) => {
            try { const w = ex.parseWordList(s); say('  用例' + (i + 1) + ' -> ' + JSON.stringify(w)); }
            catch (e) { say('  用例' + (i + 1) + ' 抛错: ' + e.message); ok = false; }
        });
        try {
            const gbkBytes = Buffer.from([0xC6, 0xBB, 0xB9, 0xFB]);            // "苹果" in GBK
            const asUtf8 = new TextDecoder('utf-8').decode(gbkBytes);
            const asGbk = new TextDecoder('gbk').decode(gbkBytes);
            say('  GBK 字节 UTF-8 解出 = ' + JSON.stringify(asUtf8) + '（应含替换符 U+FFFD）');
            say('  GBK 字节 GBK  解出 = ' + JSON.stringify(asGbk) + '（应为 苹果）');
            if (asGbk !== '苹果') { say('  !! TextDecoder(gbk) 在本环境不可用'); }
        } catch (e) { say('  TextDecoder(gbk) 不可用: ' + e.message); }

        say('\n=== 9) 词表 Deck 与隔离（对应验收项 4）===');
        try {
            const before = (ex.getDeckList() || []).length;
            const d = ex.createDeck('验证用临时词表', 'manual', 30);
            const list = ex.getDeckList();
            say('  建表：' + before + ' -> ' + list.length);
            if (list.length !== before + 1) { say('  FAIL 词表未创建'); ok = false; }
            else {
                say('  词表 id=' + d.id + ' 计划天数=' + d.planDays + ' 目标日=' + d.targetDate);
                // 把 3 个词划进该表，验证「切表后只看到表内的词」
                seed();   // 抹掉上一节测验答题造成的推进
                // apple / banana 划进词表；durian 故意留在表外，用来证伪隔离
                ex.vocabWords.value.apple.deckId = d.id;
                ex.vocabWords.value.banana.deckId = d.id;
                ex.vocabWords.value.durian = {
                    word: 'durian', meaning: '榴莲', addedDate: iso(yst), reviewCount: 1, mastered: false,
                    nextReviewDate: iso(yst), lastReviewDate: iso(yst), ef: 2.5, interval: 1,
                    repetition: 1, history: [], deckId: ''
                };
                // refreshDeckTotal 只在模块内部（加词/导入后）自动调用，模板不用它，
                // 因此不要求暴露；这里能调就调，调不到也不算失败。
                if (typeof ex.refreshDeckTotal === 'function') ex.refreshDeckTotal(d.id);

                ex.setActiveDeck(d.id);
                const inDeck = ex.getTodayNewWords().length + ex.getTodayReviewWords().length;
                say('  切到该表: 今日新词+复习 = ' + inDeck + '（表内有 apple/banana）');

                ex.setActiveDeck('');
                const all = ex.getTodayNewWords().length + ex.getTodayReviewWords().length;
                say('  切回全部: 今日新词+复习 = ' + all + '（多了表外的 durian）');

                // 隔离成立的判据：全部模式一定比词表模式多（否则表外的词压根没被算进来）
                if (!(all > inDeck)) {
                    say('  FAIL 隔离失效：切回全部后数量没变多'); ok = false;
                } else {
                    say('  OK   隔离成立（' + inDeck + ' -> ' + all + '）');
                }

                ex.setActiveDeck(d.id);
                const rep = ex.getStudyReport();
                say('  词表内报告: 总词=' + (rep.overview && rep.overview.total) +
                    ' 已掌握=' + (rep.overview && rep.overview.mastered) +
                    ' 范围=' + JSON.stringify(rep.scope));
                ex.setActiveDeck('');
                ex.deleteDeck(d.id, false);
                say('  已清理临时词表');
            }
        } catch (e) { say('  FAIL: ' + e.message); ok = false; }

        say('\n=== 10) onMounted 回调 ===');
        say('  注册数 = ' + mounted.length + '（未执行：依赖 DOM/cytoscape）');
    } catch (e) {
        say('  FAIL setup() 抛错: ' + e.message); ok = false;
        say('  ' + (e.stack || '').split('\n').slice(1, 4).join('\n  '));
    }
}

// 导出真实暴露的名字清单，供模板全量比对
if (global.__EX) {
    const out = path.join(__dirname, '_exposed.json');
    fs.writeFileSync(out, JSON.stringify(Object.keys(global.__EX).sort(), null, 0));
    say('\n已写出 tests/_exposed.json（' + Object.keys(global.__EX).length + ' 个名字）');
}

// ==================== V11.17：词族学习路径 ====================
// loadWordFamily 是异步的（先问索引状态、再查词族），所以这一节用 async 收尾。
// 关键点：这里**不连后端**，用可控的 fetch 桩把服务端三种状态都演一遍 ——
// 正常 / 索引未建(ready=false) / 查询途中返回 503。
async function checkWordFamily() {
    say('\n=== 11) 词族学习路径（V11.17）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const calls = [];
    const jsonResp = (status, body) => Promise.resolve({
        ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body)
    });
    const routeFetch = (router) => {
        global.fetch = (url) => { calls.push(String(url)); return router(String(url)); };
    };

    const FAM = {
        ok: true,
        data: {
            word: 'port',
            roots: ['port'],
            // V11.28：后端把「其实是词缀」的词根摘出来了，必须一起送回来
            roots_ignored: [{ stem: 'abl', size: 4208, reason: 'too_common' }],
            family_kind: 'root',
            members: [
                { word: 'import', phonetic: 'ɪmˈpɔːt', meaning: '[verb] 进口；输入', shared: ['port'], score: 1 },
                { word: 'export', phonetic: 'ekˈspɔːt', meaning: '[verb] 出口；输出', shared: ['port'], score: 1 },
                { word: 'apple', phonetic: 'ˈæpl', meaning: '苹果', shared: ['port'], score: 1 }
            ]
        }
    };

    // ---- 11.1 正常路径：索引就绪 -> 取到同族词；已在单词本的词不预选 ----
    try {
        ex.vocabWords.value = { apple: { word: 'apple', meaning: '苹果', deckId: '' } };
        ex.wordInfo.value = { word: 'port' };
        calls.length = 0;
        routeFetch(u => u.indexOf('/status') >= 0
            ? jsonResp(200, { ok: true, ready: true, stems: 192037, pairs: 888220 })
            : jsonResp(200, FAM));

        const r1 = await ex.loadWordFamily();
        say('  请求序列: ' + JSON.stringify(calls));
        say('  返回=' + r1 + '  词根=' + JSON.stringify(ex.familyRoots.value) +
            '  规模=' + JSON.stringify(ex.familyIndexStats.value));
        say('  同族词: ' + ex.familyMembers.value.map(m => m.word + '[' + m.shared.join(',') + ']').join(', '));
        say('  预选=' + ex.familyPickedCount.value + ' 勾选=' + JSON.stringify(Object.keys(ex.familyPicked.value)));
        say('  familyWord=' + ex.familyWord.value + ' error=' + JSON.stringify(ex.familyError.value));
        // V11.28：被排除的词根也要落到 ref 上（不落 = 界面无法解释「为什么词根少了」）
        say('  familyKind=' + ex.familyKind.value +
            ' familyIgnored=' + JSON.stringify(ex.familyIgnored.value));

        if (r1 !== true) { say('  FAIL 查询未成功'); ok = false; }
        if (calls.length !== 2) { say('  FAIL 请求数应为 2（status + 词族），实际 ' + calls.length); ok = false; }
        if (ex.familyMembers.value.length !== 3) { say('  FAIL 同族词数不为 3'); ok = false; }
        if (ex.familyWord.value !== 'port') { say('  FAIL familyWord 未回填'); ok = false; }
        if (ex.familyKind.value !== 'root') { say('  FAIL familyKind 未回填'); ok = false; }
        if (ex.familyIgnored.value.length !== 1 || ex.familyIgnored.value[0].stem !== 'abl') {
            say('  FAIL roots_ignored 未回填（界面就没法解释词根为什么变少）'); ok = false;
        }
        // apple 已在单词本 -> 不预选；import / export 预选。预选数错 = 一键加入会重复加词
        if (ex.familyPickedCount.value !== 2) {
            say('  FAIL 预选数应为 2（apple 已在单词本，不该被预选）'); ok = false;
        }
        if (ex.familyPicked.value.apple) { say('  FAIL 已在单词本的 apple 被预选了'); ok = false; }
    } catch (e) { say('  FAIL 11.1 抛错: ' + e.message); ok = false; }

    // ---- 11.2 勾选 + 批量加入当前词表（对应验收项 2）----
    try {
        const deck = ex.createDeck('词族验证用词表', 'manual', 30);
        ex.setActiveDeck(deck.id);
        ex.vocabWords.value = {};              // 清空，纯看批量加入的效果

        ex.toggleFamilyPick('apple');          // 手动把 apple 也勾上
        say('  手动勾选后 count=' + ex.familyPickedCount.value);

        const added = ex.addPickedFamily();
        const keys = Object.keys(ex.vocabWords.value).sort();
        const im = ex.vocabWords.value['import'] || {};
        say('  加入 ' + added + ' 个 -> 单词本: ' + JSON.stringify(keys));
        say('  反馈: ' + ex.familyAddMsg.value);
        say('  import 落库: 音标=' + JSON.stringify(im.phonetic) + ' 释义=' + JSON.stringify(im.meaning) +
            ' deckId=' + JSON.stringify(im.deckId) + ' 下次复习=' + im.nextReviewDate);

        if (added !== 3) { say('  FAIL 应加入 3 个（import/export/apple）'); ok = false; }
        if (keys.join(',') !== 'apple,export,import') { say('  FAIL 单词本内容不符'); ok = false; }
        if (im.deckId !== deck.id) { say('  FAIL deckId 没带上（批量加入没归入当前词表）'); ok = false; }
        if (!im.phonetic || !im.meaning) { say('  FAIL 音标/释义没从词族数据带进单词本'); ok = false; }
        if (ex.familyPickedCount.value !== 0) {
            say('  FAIL 加入后预选应重算为 0（三个词都已在单词本）'); ok = false;
        }
        ex.setActiveDeck('');
        ex.deleteDeck(deck.id, false);
    } catch (e) { say('  FAIL 11.2 抛错: ' + e.message); ok = false; }

    // ---- 11.3 索引未构建：只提示，且**不发第二个请求**（对应验收项 3）----
    try {
        const ex3 = captured.setup();          // 全新实例（模块内的状态查询缓存要清）
        ex3.wordInfo.value = { word: 'port' };
        calls.length = 0;
        routeFetch(u => u.indexOf('/status') >= 0
            ? jsonResp(200, { ok: true, ready: false,
                              hint: '运行：python web_service/word_family.py --build（约 100 秒，只需一次）' })
            : jsonResp(503, { ok: false, error: '这条不该被请求到' }));

        const r3 = await ex3.loadWordFamily();
        say('  请求序列: ' + JSON.stringify(calls));
        say('  返回=' + r3 + ' ready=' + ex3.familyIndexReady.value +
            ' hint=' + JSON.stringify(ex3.familyIndexHint.value));
        if (r3 !== false) { say('  FAIL 未就绪时应返回 false'); ok = false; }
        if (calls.length !== 1) { say('  FAIL 未就绪时不该发第二个请求（实际 ' + calls.length + ' 次）'); ok = false; }
        if (ex3.familyIndexReady.value !== false) { say('  FAIL ready 标记不对'); ok = false; }
        if (!ex3.familyIndexHint.value) { say('  FAIL 没给出补救提示'); ok = false; }
        if (ex3.familyLoading.value !== false) { say('  FAIL loading 没复位（界面会一直转圈）'); ok = false; }
        if (ex.familyMembers.value.length !== 3) { say('  FAIL 旧实例状态被串改'); ok = false; }
    } catch (e) { say('  FAIL 11.3 抛错: ' + e.message); ok = false; }

    // ---- 11.4 边界：没搜索过词 / 空词族 / 「显示更多」 ----
    try {
        const ex4 = captured.setup();
        ex4.wordInfo.value = null; ex4.searchWord.value = '';
        const r4 = await ex4.loadWordFamily();
        say('  空词: 返回=' + r4 + ' error=' + JSON.stringify(ex4.familyError.value));
        if (r4 !== false || !ex4.familyError.value) { say('  FAIL 空词应给提示而不是发请求'); ok = false; }

        ex4.wordInfo.value = { word: 'zyzzyva' };
        routeFetch(u => u.indexOf('/status') >= 0
            ? jsonResp(200, { ok: true, ready: true, stems: 1, pairs: 1 })
            : jsonResp(200, { ok: true, data: { word: 'zyzzyva', roots: [], members: [] } }));
        const r5 = await ex4.loadWordFamily();
        say('  空词族: 返回=' + r5 + ' members=' + ex4.familyMembers.value.length +
            ' roots=' + JSON.stringify(ex4.familyRoots.value));
        if (r5 !== true || ex4.familyMembers.value.length !== 0) { say('  FAIL 空词族应正常返回'); ok = false; }

        // 满页 20 个 -> 「显示更多」把窗口放大到 40 再查
        const many = [];
        for (let i = 0; i < 20; i++) {
            many.push({ word: 'wordfamily' + i, phonetic: '', meaning: '义' + i, shared: ['port'], score: 1 });
        }
        calls.length = 0;
        routeFetch(u => u.indexOf('/status') >= 0
            ? jsonResp(200, { ok: true, ready: true })
            : jsonResp(200, { ok: true, data: { word: 'port', roots: ['port'], members: many } }));
        await ex4.loadWordFamily('port');
        const limBefore = ex4.familyLimit.value;
        await ex4.loadMoreFamily();
        const lastUrl = calls[calls.length - 1] || '';
        say('  满页(' + ex4.familyMembers.value.length + ' 个): limit ' + limBefore + ' -> ' + ex4.familyLimit.value +
            '  末次请求=' + lastUrl);
        if (limBefore !== 20 || ex4.familyLimit.value !== 40) { say('  FAIL limit 未按 20 递增'); ok = false; }
        if (!/limit=40/.test(lastUrl)) { say('  FAIL 追加查询没带 limit=40'); ok = false; }
    } catch (e) { say('  FAIL 11.4 抛错: ' + e.message); ok = false; }

    // ---- 11.5 点同族词跳转查询 + 换词清空（对应验收项 1）----
    try {
        const ex5 = captured.setup();
        routeFetch(u => {
            if (u.indexOf('/status') >= 0) return jsonResp(200, { ok: true, ready: true });
            if (u.indexOf('/api/word-family/') >= 0) return jsonResp(200, FAM);
            if (u.indexOf('/api/word/') >= 0) {
                return jsonResp(200, { word: decodeURIComponent(u.split('/api/word/')[1] || ''),
                                       metadata: { merged: {} } });
            }
            return jsonResp(200, {});
        });

        ex5.wordInfo.value = { word: 'port' };
        await ex5.loadWordFamily();
        say('  跳转前: familyWord=' + ex5.familyWord.value + ' members=' + ex5.familyMembers.value.length);

        const n0 = calls.length;
        ex5.openFamilyWord('transport');
        say('  openFamilyWord("transport") -> searchWord=' + JSON.stringify(ex5.searchWord.value));
        const hit = calls.slice(n0).filter(u => u.indexOf('/api/word/transport') >= 0);
        say('  触发的查询请求: ' + JSON.stringify(hit));

        if (ex5.searchWord.value !== 'transport') { say('  FAIL 没改写 searchWord'); ok = false; }
        if (!hit.length) { say('  FAIL 没真正触发查询（点同族词应走 handleSearch）'); ok = false; }

        // handleSearch 内部的换词重置是异步的（在 .then 里），等一拍再看
        await new Promise(r => setTimeout(r, 20));
        say('  换词后: familyWord=' + JSON.stringify(ex5.familyWord.value) +
            ' members=' + ex5.familyMembers.value.length +
            ' familyLimit=' + ex5.familyLimit.value);
        if (ex5.familyWord.value !== '' || ex5.familyMembers.value.length !== 0) {
            say('  FAIL 换词后词族面板没清空（上一个词的词族留在界面上会误导）'); ok = false;
        }
    } catch (e) { say('  FAIL 11.5 抛错: ' + e.message); ok = false; }

    // ---- 11.6 索引中途被删（查询返回 503）→ 「重新检查」必须真的重查 ----
    // 这里钉的是一个真出现过的坑：状态 Promise 被缓存后，
    // 503 分支如果不把缓存清掉，「重新检查」会拿到当年那个已 resolve 成 true 的旧 Promise，
    // 按了等于没按。
    try {
        const ex6 = captured.setup();
        let statusCalls = 0;
        calls.length = 0;
        routeFetch(u => {
            if (u.indexOf('/status') >= 0) {
                statusCalls++;
                // 第二次问状态时索引已经回来了
                return jsonResp(200, { ok: true, ready: true, stems: 10, pairs: 20 });
            }
            return jsonResp(503, { ok: false, error: '词族索引尚未构建',
                                   hint: '运行：python web_service/word_family.py --build' });
        });

        ex6.wordInfo.value = { word: 'port' };
        const r7 = await ex6.loadWordFamily();
        say('  503 路径: 返回=' + r7 + ' ready=' + ex6.familyIndexReady.value +
            ' status 请求数=' + statusCalls + ' loading=' + ex6.familyLoading.value);
        if (r7 !== false) { say('  FAIL 503 时应返回 false'); ok = false; }
        if (ex6.familyIndexReady.value !== false) { say('  FAIL ready 应置 false'); ok = false; }
        if (ex6.familyLoading.value !== false) { say('  FAIL loading 没复位'); ok = false; }

        const before = statusCalls;
        const re = await ex6.checkFamilyIndex();
        say('  「重新检查」-> 返回=' + re + ' ready=' + ex6.familyIndexReady.value +
            ' 新增 status 请求数=' + (statusCalls - before));
        if (statusCalls - before !== 1) {
            say('  FAIL 「重新检查」没有真的重查后端（缓存没清）'); ok = false;
        }
        if (re !== true) { say('  FAIL 索引已恢复，重新检查应返回 true'); ok = false; }
    } catch (e) { say('  FAIL 11.6 抛错: ' + e.message); ok = false; }

    // ---- 11.7 ★词根/词缀判定：词缀不许冒充词根，降级必须如实标注（V11.28）----
    // 起因：happiness 的词根里有 ness（一张 1.08 万词的「家族」），于是它的「同族词」
    // 被排成 business / darkness / weakness，真正的 happy 反而排不上。后端已按
    // 「规模上限 + 词缀表」把这类词根摘出去；前端这边必须保证两件事：
    //   1. 被判掉的词根要落到 ref 上（否则界面没法解释词根为什么变少）
    //   2. 整族只剩词缀时要标成 affix —— 不标就等于把「同缀」当「同源」讲
    try {
        const ex7 = captured.setup();

        // ① 正常：有可用词根 + 一个被排除的词缀
        const WITHIGN = { ok: true, data: {
            word: 'happiness', roots: ['happ'],
            roots_ignored: [{ stem: 'ness', size: 10848, reason: 'too_common' }],
            family_kind: 'root',
            members: [{ word: 'happy', phonetic: '', meaning: '[adj] 高兴的', shared: ['happ'], score: 1 }]
        }};
        routeFetch(u => u.indexOf('/status') >= 0
            ? jsonResp(200, { ok: true, ready: true, stems: 192037, pairs: 888220 })
            : jsonResp(200, WITHIGN));
        ex7.wordInfo.value = { word: 'happiness' };
        await ex7.loadWordFamily();
        say('  正常+排除: kind=' + ex7.familyKind.value +
            ' 词根=' + JSON.stringify(ex7.familyRoots.value) +
            ' 已排除=' + JSON.stringify(ex7.familyIgnored.value.map(x => x.stem)));
        if (ex7.familyKind.value !== 'root') { say('  FAIL familyKind 应为 root'); ok = false; }
        if (ex7.familyRoots.value.join(',') !== 'happ') { say('  FAIL 词根应只剩 happ'); ok = false; }
        if (ex7.familyIgnored.value.length !== 1 || ex7.familyIgnored.value[0].stem !== 'ness') {
            say('  FAIL 被排除的词根没落到 familyIgnored（界面就没法解释）'); ok = false;
        }
        if (ex7.familyMembers.value[0] && ex7.familyMembers.value[0].word !== 'happy') {
            say('  FAIL 首位应是 happy（不是 business）'); ok = false;
        }

        // ② 降级：整族只剩词缀词根 —— 照给结果，但必须如实标成 affix
        const AFFIXY = { ok: true, data: {
            word: 'hopeless', roots: ['less'],
            roots_ignored: [], family_kind: 'affix',
            members: [{ word: 'careless', phonetic: '', meaning: '[adj] 粗心的', shared: ['less'], score: 1 }]
        }};
        routeFetch(u => u.indexOf('/status') >= 0
            ? jsonResp(200, { ok: true, ready: true })
            : jsonResp(200, AFFIXY));
        await ex7.loadWordFamily();
        say('  降级: 返回 ok kind=' + ex7.familyKind.value +
            ' members=' + ex7.familyMembers.value.length);
        if (ex7.familyKind.value !== 'affix') { say('  FAIL 只剩词缀时必须标成 affix（否则会把同缀当同源）'); ok = false; }
        if (ex7.familyMembers.value.length !== 1) { say('  FAIL 降级时仍应给出结果，不该变空'); ok = false; }

        // ③ 换词必须把判定状态一起清掉，否则上一个词的「已排除」会跟到下一个词
        ex7.resetWordFamily();
        say('  换词后: kind=' + JSON.stringify(ex7.familyKind.value) +
            ' ignored=' + JSON.stringify(ex7.familyIgnored.value));
        if (ex7.familyKind.value !== '' || ex7.familyIgnored.value.length !== 0) {
            say('  FAIL 换词后 familyKind / familyIgnored 没清干净'); ok = false;
        }
    } catch (e) { say('  FAIL 11.7 抛错: ' + e.message); ok = false; }
}

// ==================== V11.19：双语翻译失败态 + 重试 ====================
// 用户报的现象：「英文翻译不出中文」。根因在后端（AI 失败时把英文原文当译文
// 返回、HTTP 还是 200），前端这边要保证两件事：
//   1. 后端返回失败（503）时，中文栏里**绝不能出现英文原文**，必须明确标失败
//   2. 标了失败之后，点一下要能只重试失败的那些条目，不用整页重查
async function checkTranslationFailure() {
    say('\n=== 12) 双语翻译失败态与重试（V11.19）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const calls = [];
    const jsonResp = (status, body) => Promise.resolve({
        ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body)
    });

    const DEF = 'Having a feeling arising from a consciousness of well-being.';
    const EXA = 'Music makes me feel happy.';
    const ETY = 'Etymology tree\nProto-Germanic *hampą';

    // 造一个词条，让释义/例句/词源三处都有内容可翻
    const seedWord = () => {
        ex.wordInfo.value = {
            word: 'happy',
            metadata: { merged: {
                definitions: [{ pos: 'adj', text: DEF }],
                examples: [EXA],
                etymology_text: ETY
            } }
        };
    };

    const tick = () => new Promise(r => setTimeout(r, 10));
    let translateMode = 'ok';     // ok | fail
    global.fetch = (url) => {
        const u = String(url);
        calls.push(u);
        if (u.indexOf('/api/translate') < 0) return jsonResp(404, {});
        if (translateMode === 'fail') {
            // 后端 V11.19 的失败形态：503 + translation 为空
            return jsonResp(503, { original: '', translation: '', source: 'unavailable', success: false });
        }
        return jsonResp(200, { translation: '【中文】', source: 'ai_qwen', success: true });
    };

    // ---- 12.1 正常：三处都翻出中文 ----
    try {
        seedWord();
        translateMode = 'ok';
        calls.length = 0;
        ex.resetDetailTranslation();
        await ex.translateDetailContent();
        await tick();
        const d = ex.getDefTranslation(0);
        const e = ex.getExampleTranslation(0);
        const t = ex.translatedEtymology.value;
        say('  正常: def=' + JSON.stringify(d) + ' ex=' + JSON.stringify(e) + ' ety=' + JSON.stringify(t) +
            ' 请求数=' + calls.length);
        if (d !== '【中文】') { say('  FAIL 释义未翻出中文'); ok = false; }
        if (e !== '【中文】') { say('  FAIL 例句未翻出中文'); ok = false; }
        if (t !== '【中文】') { say('  FAIL 词源未翻出中文'); ok = false; }
        if (ex.isTranslationFailed(d)) { say('  FAIL 成功时不该判为失败'); ok = false; }
    } catch (e) { say('  FAIL 12.1 抛错: ' + e.message); ok = false; }

    // ---- 12.2 后端失败：中文栏不得出现英文原文，必须标失败 ----
    try {
        seedWord();
        translateMode = 'fail';
        calls.length = 0;
        ex.resetDetailTranslation();
        await ex.translateDetailContent();
        await tick();
        const d = ex.getDefTranslation(0);
        const e = ex.getExampleTranslation(0);
        const t = ex.translatedEtymology.value;
        say('  失败: def=' + JSON.stringify(d) + ' ex=' + JSON.stringify(e) + ' ety=' + JSON.stringify(t));
        if (d === DEF || e === EXA || t === ETY) {
            say('  FAIL 英文原文被当成译文渲染进中文栏（这就是用户报的现象）'); ok = false;
        }
        if (!ex.isTranslationFailed(d)) { say('  FAIL 释义未标失败态'); ok = false; }
        if (!ex.isTranslationFailed(e)) { say('  FAIL 例句未标失败态'); ok = false; }
        if (!ex.isTranslationFailed(t)) { say('  FAIL 词源未标失败态'); ok = false; }
    } catch (e) { say('  FAIL 12.2 抛错: ' + e.message); ok = false; }

    // ---- 12.3 点一下重试：只补翻失败的那些，成功后退回中文 ----
    try {
        const before = calls.length;
        translateMode = 'ok';
        ex.retryFailedTranslations();
        await tick();
        await tick();
        const d = ex.getDefTranslation(0);
        say('  重试: 新增请求数=' + (calls.length - before) + ' def=' + JSON.stringify(d) +
            ' 还判失败=' + ex.isTranslationFailed(d));
        if (calls.length - before !== 3) {
            say('  FAIL 重试应重发 3 个请求（1释义+1例句+1词源），实际 ' + (calls.length - before)); ok = false;
        }
        if (d !== '【中文】') { say('  FAIL 重试后仍未拿到中文'); ok = false; }
        if (ex.isTranslationFailed(d)) { say('  FAIL 重试成功后仍标失败'); ok = false; }
    } catch (e) { say('  FAIL 12.3 抛错: ' + e.message); ok = false; }

    // ---- 12.4 没有失败条目时点重试：不应产生任何请求（防误触） ----
    try {
        const before = calls.length;
        ex.retryFailedTranslations();
        await tick();
        await tick();
        say('  无失败时点重试: 新增请求数=' + (calls.length - before));
        if (calls.length !== before) { say('  FAIL 没有失败条目却发了请求'); ok = false; }
    } catch (e) { say('  FAIL 12.4 抛错: ' + e.message); ok = false; }

    // ---- 12.5 换词必须清掉上一次的失败标记 ----
    try {
        translateMode = 'fail';
        seedWord();
        ex.resetDetailTranslation();
        await ex.translateDetailContent();
        await tick();
        const failedBefore = ex.isTranslationFailed(ex.getDefTranslation(0));
        ex.resetDetailTranslation();
        const afterReset = ex.getDefTranslation(0);
        say('  换词: 之前失败=' + failedBefore + ' reset 后 def=' + JSON.stringify(afterReset));
        if (!failedBefore) { say('  FAIL 前置条件不成立'); ok = false; }
        if (afterReset !== '') { say('  FAIL 换词后旧译文没清掉'); ok = false; }
        if (ex.isTranslationFailed(afterReset)) { say('  FAIL 换词后仍残留失败标记'); ok = false; }
    } catch (e) { say('  FAIL 12.5 抛错: ' + e.message); ok = false; }
}

// ==================== V11.20：图谱导出 PNG / JSON ====================
// 旧版 layout-utils.js 有 exportPNG / exportJSON，换 Vue 架构时整块丢了（T4 盘点 ①）。
// 这一节验三件事：
//   13.1 还没 initGraph 时点导出 —— 只提示「尚未初始化」，不炸、不生成空文件
//   13.2 图谱已建但为空 —— 提示「为空」，同样不生成文件
//   13.3 有数据 —— JSON 内容正确、文件名带当前词并清洗过非法字符、PNG 也生成
// 导出动作本身依赖 DOM（Blob + a.click），所以这里把 createElement('a') 换成一个能
// 记录下载的桩，只对**数据组装**和**是否真的触发下载**做真断言。
function checkGraphExport() {
    say('\n=== 13) 图谱导出 PNG / JSON（V11.20）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const downloads = [];
    const realCreateElement = document.createElement;
    const realCytoscape = global.cytoscape;
    document.createElement = (tag) => {
        const e = el();
        if (tag === 'a') e.click = () => downloads.push({ name: e.download, href: e.href });
        return e;
    };
    URL.createObjectURL = () => 'blob:stub';
    URL.revokeObjectURL = noop;

    // ---- 13.1 onMounted 之前（ctx.cy 还是 Vue ref 对象）：只提示，不炸 ----
    try {
        downloads.length = 0;
        const r = ex.exportGraphJSON();
        const msg = ex.graphExportMsg.value;
        say('  未初始化: 返回=' + r + ' 提示=' + JSON.stringify(msg) + ' 下载数=' + downloads.length);
        if (r !== false) { say('  FAIL 未初始化时应返回 false'); ok = false; }
        if (downloads.length) { say('  FAIL 未初始化时不该生成文件'); ok = false; }
        if (!/尚未初始化|为空/.test(msg)) { say('  FAIL 未初始化时没给出可读原因'); ok = false; }
        if (!ex.graphExportErr.value) { say('  FAIL 失败态没置位（界面不会变红）'); ok = false; }
        if (!ex.graphExportMsg.value) { say('  FAIL 提示没写进 graphExportMsg'); ok = false; }
    } catch (e) { say('  FAIL 13.1 抛出异常（应走守卫分支）: ' + e.message); ok = false; }

    // ---- 13.2 图谱已建、但一个节点都没有 ----
    try {
        global.cytoscape = cyStub;              // 空图：nodes() 返回 {length:0}
        ex.initGraph();
        downloads.length = 0;
        const r = ex.exportGraphPNG();
        say('  空图谱: 返回=' + r + ' 提示=' + JSON.stringify(ex.graphExportMsg.value) + ' 下载数=' + downloads.length);
        if (r !== false) { say('  FAIL 空图谱时应返回 false'); ok = false; }
        if (downloads.length) { say('  FAIL 空图谱时不该生成文件'); ok = false; }
        if (!/为空/.test(ex.graphExportMsg.value)) { say('  FAIL 空图谱的提示不对'); ok = false; }
    } catch (e) { say('  FAIL 13.2 抛错: ' + e.message); ok = false; }

    // ---- 13.3 有数据：JSON 内容 + 文件名清洗 + PNG ----
    try {
        const n = (d) => ({ id: () => d.id, data: (k) => d[k] });
        const fakeNodes = [n({ id: 'happy', label: 'happy', type: 'center', depth: 0 }),
                           n({ id: 'unhappy', label: 'unhappy', type: 'derived', depth: 1 })];
        const fakeEdges = [n({ source: 'happy', target: 'unhappy', relation: 'antonym' })];
        global.cytoscape = (opts) => Object.assign(cyStub(opts), {
            nodes: () => fakeNodes,          // 数组自带 length 与 forEach
            edges: () => fakeEdges,
            png: () => 'data:image/png;base64,STUB'
        });
        ex.initGraph();

        ex.searchWord.value = 'happy test';   // 带空格，验文件名清洗
        const p = ex.buildGraphExport();
        say('  数据组装: word=' + JSON.stringify(p.word) + ' 节点=' + p.node_count + ' 边=' + p.edge_count);
        say('            首节点=' + JSON.stringify(p.nodes[0]) + ' 首边=' + JSON.stringify(p.edges[0]));
        if (p.node_count !== 2 || p.edges.length !== 1) { say('  FAIL 节点/边数量不对'); ok = false; }
        if (!p.nodes[0] || p.nodes[0].label !== 'happy' || p.nodes[0].depth !== 0) { say('  FAIL 节点字段不对'); ok = false; }
        if (!p.edges[0] || p.edges[0].relation !== 'antonym' || p.edges[0].target !== 'unhappy') { say('  FAIL 边字段不对'); ok = false; }
        if (p.word !== 'happy test') { say('  FAIL 导出的 word 应是当前搜索词'); ok = false; }
        if (!p.export_time) { say('  FAIL 缺少 export_time'); ok = false; }

        downloads.length = 0;
        const rj = ex.exportGraphJSON();
        say('  JSON 导出: 返回=' + rj + ' 文件=' + JSON.stringify(downloads.map((d) => d.name)));
        if (rj !== true) { say('  FAIL 有数据时 JSON 导出应成功'); ok = false; }
        if (downloads.length !== 1) { say('  FAIL 应触发 1 次下载，实际 ' + downloads.length); ok = false; }
        if (!downloads[0] || !/\.json$/.test(downloads[0].name)) { say('  FAIL 文件名不是 .json'); ok = false; }
        if (/[\s:*?"<>|]/.test(downloads[0].name)) { say('  FAIL 文件名里残留非法字符: ' + downloads[0].name); ok = false; }
        if (downloads[0].name.indexOf('happy_test') < 0) { say('  FAIL 文件名没带上当前词: ' + downloads[0].name); ok = false; }
        if (ex.graphExportErr.value) { say('  FAIL 成功后不该是失败态'); ok = false; }

        downloads.length = 0;
        const rp = ex.exportGraphPNG();
        say('  PNG 导出: 返回=' + rp + ' 文件=' + JSON.stringify(downloads.map((d) => d.name)));
        if (rp !== true || downloads.length !== 1) { say('  FAIL PNG 导出应成功并触发 1 次下载'); ok = false; }
        if (!downloads[0] || !/\.png$/.test(downloads[0].name)) { say('  FAIL 文件名不是 .png'); ok = false; }

        ex.searchWord.value = '';
    } catch (e) { say('  FAIL 13.3 抛错: ' + e.message); ok = false; }
    finally {
        document.createElement = realCreateElement;
        global.cytoscape = realCytoscape;
    }
}

// ==================== V11.21：AI 学习建议 / 记忆提示 / 错词分析 ====================
// T4 盘点 ⑤：后端 /api/ask 一直可用，缺的是前端接线。
// 这一节的核心不是"能拿到 AI 的回答"（那是后端的事），而是**前端喂给 AI 的数据对不对**，
// 以及**失败时有没有伪装成成功**：
//   14.1 组装出的 prompt 必须带上真实的统计数字（不是空模板、不是假的 difficulty 字段）
//   14.2 正常：一次请求、内容渲染、透明展示所发数据
//   14.3/14.4/14.5 后端 500 / 网络异常 / 没有 answer —— 必须进 error，且 adviceText 必为空
//   14.6 AI 未启用、14.7 单词本为空、14.8 没有错词 —— 前置拦下，**一个请求都不许发**
//   14.9 记忆提示：prompt 带词、防连点不重发
//   14.10 错词分析走的是另一套 prompt
//   14.11 收起要清干净
function checkAIAdvice() {
    say('\n=== 14) AI 学习建议 / 记忆提示 / 错词分析（V11.21）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const calls = [];
    let sentBody = null;
    let askMode = 'ok';
    const jsonResp = (status, body) => Promise.resolve({
        ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body)
    });
    global.fetch = (url, opts) => {
        const u = String(url); calls.push(u);
        if (u.indexOf('/api/ask') < 0) return jsonResp(404, {});
        try { sentBody = JSON.parse(opts.body); } catch (e) { sentBody = null; }
        if (askMode === 'http500') return jsonResp(500, { error: 'AI 问答失败: 模型加载超时' });
        if (askMode === 'noanswer') return jsonResp(200, { keywords: ['alpha'], query_time: 0.9 });
        if (askMode === 'reject') return Promise.reject(new Error('network down'));
        return jsonResp(200, { answer: '## 一、学习现状评估\n每天 2 词的节奏偏慢。', query_time: 1.1, model: 'qwen2.5' });
    };
    const tick = () => new Promise(r => setTimeout(r, 10));

    const today = new Date();
    const iso = (d) => isoLocal(d);
    const yst = new Date(today.getTime() - 86400000);
    const fwd = new Date(today.getTime() + 30 * 86400000);
    const seedAdvice = () => {
        ex.activeDeckId.value = '';
        ex.vocabDecks.value = { d1: { id: 'd1', name: '测试词表', total: 4, planDays: 30,
            wordsPerDay: 2, createdAt: iso(yst), targetDate: iso(fwd) } };
        ex.vocabWords.value = {
            alpha: { word: 'alpha', meaning: '第一个', addedDate: iso(yst), reviewCount: 3, mastered: false,
                     nextReviewDate: iso(yst), lastReviewDate: iso(today), ef: 1.6, interval: 3, repetition: 2,
                     deckId: 'd1', history: [{ date: iso(today), quality: 'forgot' }, { date: iso(today), quality: 'good' }] },
            beta:  { word: 'beta', meaning: '第二个', addedDate: iso(yst), reviewCount: 2, mastered: false,
                     nextReviewDate: iso(today), lastReviewDate: iso(today), ef: 2.1, interval: 6, repetition: 2,
                     deckId: 'd1', history: [{ date: iso(today), quality: 'hard' }] },
            gamma: { word: 'gamma', meaning: '第三个', addedDate: iso(yst), reviewCount: 8, mastered: true,
                     nextReviewDate: iso(today), lastReviewDate: iso(today), ef: 2.6, interval: 60, repetition: 6,
                     history: [{ date: iso(today), quality: 'good' }] },
            delta: { word: 'delta', meaning: '第四个', addedDate: iso(today), reviewCount: 0, mastered: false,
                     nextReviewDate: iso(today), lastReviewDate: null, ef: 2.5, interval: 0, repetition: 0,
                     deckId: 'd1', history: [] }
        };
        ex.quizResults.value = [
            { word: 'alpha', correct: false, mode: 'choice' },
            { word: 'beta', correct: true, mode: 'choice' },
            { word: 'epsilon', correct: false, mode: 'spell' }
        ];
        ex.aiEnabled.value = true;
    };
    const clear = () => { ex.closeAdvice(); ex.closeMemoryTip(); calls.length = 0; sentBody = null; };

    // ---- 14.1 prompt 组装：数字必须是真的，且不产生任何请求 ----
    try {
        seedAdvice();
        askMode = 'ok';
        clear();
        const snap = ex.collectAdviceSnapshot();
        say('  取数: 总词=' + snap.total + ' 已掌握=' + snap.mastered + ' 难词=' + snap.hardTotal +
            ' 错题=' + JSON.stringify(snap.quizWrong) + ' 范围=' + JSON.stringify(snap.scope));
        if (snap.total !== 4) { say('  FAIL 总词数不对'); ok = false; }
        if (snap.hardTotal !== 2) { say('  FAIL 难词数应为 2（alpha/beta，gamma 已掌握、delta 未学）'); ok = false; }
        if (snap.hardWords.length && snap.hardWords[0].word !== 'alpha') { say('  FAIL 难词应按答错次数优先排序'); ok = false; }
        if (snap.quizWrong.join(',') !== 'alpha,epsilon') { say('  FAIL 测验错题提取不对'); ok = false; }

        const sp = ex.buildStudyPrompt(snap);
        const wp = ex.buildWrongPrompt(snap);
        const mp = ex.buildMemoryTipPrompt('alpha');
        say('  学习建议 prompt 长度=' + sp.length + '；错词分析=' + wp.length + '；记忆提示=' + mp.length);
        if (sp.indexOf('总词数：4') < 0) { say('  FAIL 学习建议 prompt 缺总词数'); ok = false; }
        if (sp.indexOf('- alpha') < 0 || sp.indexOf('答错 1 次') < 0) { say('  FAIL 学习建议 prompt 没带上难词明细'); ok = false; }
        if (sp.indexOf('【记忆强度分布】') < 0 || sp.indexOf('## 四、下一阶段目标') < 0) { say('  FAIL 学习建议 prompt 结构缺失'); ok = false; }
        if (sp.indexOf('测试词表') < 0) { say('  FAIL 学习建议 prompt 没带上词表进度'); ok = false; }
        if (wp.indexOf('epsilon') < 0 || wp.indexOf('## 一、错词规律分析') < 0) { say('  FAIL 错词分析 prompt 没带上错题或结构'); ok = false; }
        if (mp.indexOf('"alpha"') < 0) { say('  FAIL 记忆提示 prompt 没带上单词'); ok = false; }
        if (calls.length) { say('  FAIL 只组装 prompt 不该发请求，实际 ' + calls.length); ok = false; }
    } catch (e) { say('  FAIL 14.1 抛错: ' + e.message); ok = false; }

    return Promise.resolve().then(async () => {
        // ---- 14.2 正常：一次请求、内容到位、透明展示所发数据 ----
        try {
            seedAdvice(); askMode = 'ok'; clear();
            const r = await ex.openStudyAdvice();
            await tick();
            const ans = ex.adviceText.value;
            say('  学习建议: 返回=' + r + ' 请求数=' + calls.length + ' 内容=' + JSON.stringify(ans.slice(0, 24)) +
                ' loading=' + ex.adviceLoading.value + ' kind=' + ex.adviceKind.value);
            if (r !== true) { say('  FAIL 正常流程应返回 true'); ok = false; }
            if (calls.length !== 1) { say('  FAIL 应只发 1 次请求，实际 ' + calls.length); ok = false; }
            if (!ans) { say('  FAIL 没拿到建议内容'); ok = false; }
            if (ex.adviceError.value) { say('  FAIL 成功时不该有错误提示'); ok = false; }
            if (ex.adviceLoading.value) { say('  FAIL loading 没复位'); ok = false; }
            if (!sentBody || sentBody.question.indexOf('总词数：4') < 0) { say('  FAIL 发出去的 question 不是组装好的 prompt'); ok = false; }
            if (ex.advicePrompt.value !== sentBody.question) { say('  FAIL advicePrompt 与实际请求不一致（透明性失效）'); ok = false; }
            if (ex.adviceScope.value !== '全部单词') { say('  FAIL 统计范围没记下来'); ok = false; }
            if (ex.formatAIAnswer(ans).indexOf('<h4>') < 0) {
                say('  FAIL AI 回答没有被格式化成 HTML'); ok = false;
            }
        } catch (e) { say('  FAIL 14.2 抛错: ' + e.message); ok = false; }

        // ---- 14.3 后端 500：必须进 error，且不得留下任何"内容" ----
        try {
            seedAdvice(); askMode = 'http500'; clear();
            const r = await ex.openStudyAdvice();
            await tick();
            say('  后端500: 返回=' + r + ' 提示=' + JSON.stringify(ex.adviceError.value) +
                ' 内容=' + JSON.stringify(ex.adviceText.value));
            if (r !== false) { say('  FAIL 后端失败时应返回 false'); ok = false; }
            if (!/HTTP 500/.test(ex.adviceError.value)) { say('  FAIL 没报出 HTTP 状态'); ok = false; }
            if (ex.adviceError.value.indexOf('模型加载超时') < 0) { say('  FAIL 后端给的错误原因没透出来'); ok = false; }
            if (ex.adviceText.value) { say('  FAIL 失败却留了内容 —— 失败伪装成了成功'); ok = false; }
            if (ex.adviceLoading.value) { say('  FAIL loading 没复位'); ok = false; }
        } catch (e) { say('  FAIL 14.3 抛错: ' + e.message); ok = false; }

        // ---- 14.4 网络异常 ----
        try {
            seedAdvice(); askMode = 'reject'; clear();
            const r = await ex.openStudyAdvice();
            await tick();
            say('  断网: 返回=' + r + ' 提示=' + JSON.stringify(ex.adviceError.value));
            if (r !== false) { say('  FAIL 网络异常应返回 false'); ok = false; }
            if (ex.adviceError.value.indexOf('请求失败') < 0) { say('  FAIL 没报出请求失败'); ok = false; }
            if (ex.adviceText.value) { say('  FAIL 失败却留了内容'); ok = false; }
        } catch (e) { say('  FAIL 14.4 抛错: ' + e.message); ok = false; }

        // ---- 14.5 后端 200 但没有 answer ----
        try {
            seedAdvice(); askMode = 'noanswer'; clear();
            const r = await ex.openStudyAdvice();
            await tick();
            say('  无answer: 返回=' + r + ' 提示=' + JSON.stringify(ex.adviceError.value));
            if (r !== false) { say('  FAIL 没有 answer 应返回 false'); ok = false; }
            if (ex.adviceError.value.indexOf('未收到有效回答') < 0) { say('  FAIL 提示不对'); ok = false; }
            if (ex.adviceText.value) { say('  FAIL 没有 answer 却渲染了内容'); ok = false; }
        } catch (e) { say('  FAIL 14.5 抛错: ' + e.message); ok = false; }

        // ---- 14.6 AI 未启用：前置拦下，一个请求都不许发 ----
        try {
            seedAdvice(); askMode = 'ok'; clear();
            ex.aiEnabled.value = false;
            const r = await ex.openStudyAdvice();
            await tick();
            say('  AI未启用: 返回=' + r + ' 请求数=' + calls.length + ' 提示=' + JSON.stringify(ex.adviceError.value));
            if (r !== false) { say('  FAIL 应返回 false'); ok = false; }
            if (calls.length) { say('  FAIL AI 未启用却发了请求'); ok = false; }
            if (ex.adviceError.value.indexOf('未启用') < 0) { say('  FAIL 没说明 AI 未启用'); ok = false; }
            ex.aiEnabled.value = true;
        } catch (e) { say('  FAIL 14.6 抛错: ' + e.message); ok = false; }

        // ---- 14.7 单词本为空 ----
        try {
            seedAdvice(); clear();
            ex.vocabWords.value = {};
            ex.vocabDecks.value = {};
            const r = await ex.openStudyAdvice();
            await tick();
            say('  空单词本: 返回=' + r + ' 请求数=' + calls.length + ' 提示=' + JSON.stringify(ex.adviceError.value));
            if (r !== false) { say('  FAIL 应返回 false'); ok = false; }
            if (calls.length) { say('  FAIL 空数据却发了请求（会让 AI 编故事）'); ok = false; }
            if (ex.adviceError.value.indexOf('空的') < 0) { say('  FAIL 没说明单词本是空的'); ok = false; }
            if (ex.adviceScope.value !== '全部单词') { say('  FAIL 空数据时也应说明统计范围'); ok = false; }
        } catch (e) { say('  FAIL 14.7 抛错: ' + e.message); ok = false; }

        // ---- 14.8 错词分析：没有难词也没有错题 ----
        try {
            seedAdvice(); clear();
            ex.vocabWords.value = {
                delta: { word: 'delta', meaning: '第四个', addedDate: iso(today), reviewCount: 0, mastered: false,
                         nextReviewDate: iso(today), lastReviewDate: null, ef: 2.5, interval: 0, repetition: 0, history: [] }
            };
            ex.vocabDecks.value = {};
            ex.quizResults.value = [];
            const r = await ex.openWrongAnalysis();
            await tick();
            say('  无错词: 返回=' + r + ' 请求数=' + calls.length + ' 提示=' + JSON.stringify(ex.adviceError.value));
            if (r !== false) { say('  FAIL 应返回 false'); ok = false; }
            if (calls.length) { say('  FAIL 没有错词却发了请求'); ok = false; }
            if (ex.adviceError.value.indexOf('没有难词') < 0) { say('  FAIL 提示没点明"没有难词"'); ok = false; }
        } catch (e) { say('  FAIL 14.8 抛错: ' + e.message); ok = false; }

        // ---- 14.9 记忆提示：带词、防连点 ----
        try {
            seedAdvice(); askMode = 'ok'; clear();
            const p = ex.askMemoryTip('alpha');
            const second = ex.askMemoryTip('beta');       // 立刻再点一次：必须被挡下
            await p; await tick();
            say('  记忆提示: 首请求=' + JSON.stringify(sentBody && sentBody.question.slice(0, 28)) +
                ' 请求数=' + calls.length + ' 连点返回=' + second +
                ' 词=' + JSON.stringify(ex.tipWord.value) + ' 内容=' + JSON.stringify(ex.tipText.value.slice(0, 12)));
            if (second !== false) { say('  FAIL 加载中重复点击应被挡下'); ok = false; }
            if (calls.length !== 1) { say('  FAIL 应只发 1 次请求，实际 ' + calls.length); ok = false; }
            if (!sentBody || sentBody.question.indexOf('"alpha"') < 0) { say('  FAIL 记忆提示的 question 没带上单词'); ok = false; }
            if (ex.tipWord.value !== 'alpha') { say('  FAIL tipWord 不对（应锁定第一次点的词）'); ok = false; }
            if (!ex.tipText.value) { say('  FAIL 没拿到记忆提示内容'); ok = false; }
            if (ex.tipError.value) { say('  FAIL 成功时不该有错误'); ok = false; }
            if (ex.tipLoading.value) { say('  FAIL tipLoading 没复位'); ok = false; }
        } catch (e) { say('  FAIL 14.9 抛错: ' + e.message); ok = false; }

        // ---- 14.10 记忆提示失败：不得伪装 ----
        try {
            seedAdvice(); askMode = 'http500'; clear();
            const r = await ex.askMemoryTip('alpha');
            await tick();
            say('  提示失败: 返回=' + r + ' 错误=' + JSON.stringify(ex.tipError.value) +
                ' 内容=' + JSON.stringify(ex.tipText.value));
            if (r !== false) { say('  FAIL 应返回 false'); ok = false; }
            if (!/HTTP 500/.test(ex.tipError.value)) { say('  FAIL 没报出 HTTP 状态'); ok = false; }
            if (ex.tipText.value) { say('  FAIL 失败却渲染了内容'); ok = false; }
        } catch (e) { say('  FAIL 14.10 抛错: ' + e.message); ok = false; }

        // ---- 14.11 错词分析走另一套 prompt；收起要清干净 ----
        try {
            seedAdvice(); askMode = 'ok'; clear();
            const r = await ex.openWrongAnalysis();
            await tick();
            say('  错词分析: 返回=' + r + ' kind=' + ex.adviceKind.value +
                ' 请求数=' + calls.length + ' 提示语含错词规律=' +
                (sentBody && sentBody.question.indexOf('## 一、错词规律分析') >= 0));
            if (r !== true || ex.adviceKind.value !== 'wrong') { say('  FAIL 错词分析状态不对'); ok = false; }
            if (!sentBody || sentBody.question.indexOf('## 一、错词规律分析') < 0) { say('  FAIL 发的不是错词分析 prompt'); ok = false; }

            ex.closeAdvice();
            say('  收起后: open=' + ex.adviceOpen.value + ' 内容=' + JSON.stringify(ex.adviceText.value) +
                ' 提示=' + JSON.stringify(ex.advicePrompt.value) + ' 错误=' + JSON.stringify(ex.adviceError.value));
            if (ex.adviceOpen.value) { say('  FAIL 收起后 adviceOpen 仍为 true'); ok = false; }
            if (ex.adviceText.value || ex.adviceError.value || ex.advicePrompt.value) {
                say('  FAIL 收起后没清干净（下次打开会看到上一次的内容）'); ok = false;
            }
            ex.askMemoryTip('alpha');
            await tick();
            ex.closeMemoryTip();
            if (ex.tipWord.value || ex.tipText.value || ex.tipError.value) { say('  FAIL 记忆提示没清干净'); ok = false; }
        } catch (e) { say('  FAIL 14.11 抛错: ' + e.message); ok = false; }
    });
}

// ---- 15) 每日学习计划（V11.22）----
//   15.1 取数与两条恒等式：目标 = 已完成 + 待完成（新词/复习各一条）
//   15.2 ★「今日新词」真的是**一天**的配额（V11.22 修的就是这里，假绿检验的靶子）
//   15.3 保存计划：改每日量要反推计划天数与目标日
//   15.4 保存校验：非法输入必须报错，且**一个字段都不许动**
//   15.5 空数据：不编数字、也不编建议
//   15.6 「全部单词」范围：只改全局档位，不许误写到词表上
//   15.7 按目标日调整 / 恢复默认
//   15.8 提示规则的边界：断更、逾期、学完、掌握率
function checkDailyPlan() {
    say('\n=== 15) 每日学习计划（V11.22）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const base = new Date();
    const iso = (d) => isoLocal(d);
    const day = (n) => iso(new Date(base.getTime() + n * 86400000));
    const today = iso(base);

    // 造一份**自洽**的数据：history 条数 == reviewCount。
    // （不自洽时「今天是不是首次学习」会走保守分支，那是另一条断言该管的边界）
    const seedPlan = () => {
        ex.activeDeckId.value = 'd1';
        ex.vocabDecks.value = {
            d1: { id: 'd1', name: '计划词表', source: 'manual', total: 6, createdAt: day(-20),
                  planDays: 10, wordsPerDay: 2, targetDate: day(-10) }
        };
        ex.vocabWords.value = {
            // 今天新学 1 个
            fresh1: { word: 'fresh1', meaning: '今日已学', addedDate: day(-1), reviewCount: 1, mastered: false,
                      nextReviewDate: day(1), lastReviewDate: today, deckId: 'd1',
                      ef: 2.5, interval: 1, repetition: 1, history: [{ date: today, quality: 'good' }] },
            // 还没开始学的新词 ×2（配额 2，今天已学 1 -> 列表里只剩 1 个）
            new1: { word: 'new1', meaning: '待学1', addedDate: day(-1), reviewCount: 0, mastered: false,
                    nextReviewDate: day(1), lastReviewDate: null, deckId: 'd1',
                    ef: 2.5, interval: 0, repetition: 0, history: [] },
            new2: { word: 'new2', meaning: '待学2', addedDate: today, reviewCount: 0, mastered: false,
                    nextReviewDate: day(1), lastReviewDate: null, deckId: 'd1',
                    ef: 2.5, interval: 0, repetition: 0, history: [] },
            // 逾期 5 天
            late: { word: 'late', meaning: '逾期词', addedDate: day(-30), reviewCount: 3, mastered: false,
                    nextReviewDate: day(-5), lastReviewDate: day(-8), deckId: 'd1',
                    ef: 2.0, interval: 6, repetition: 2,
                    history: [{ date: day(-30), quality: 'good' }, { date: day(-16), quality: 'hard' },
                              { date: day(-8), quality: 'good' }] },
            // 今天复习过的旧词（首学不是今天）
            done: { word: 'done', meaning: '今日已复习', addedDate: day(-30), reviewCount: 2, mastered: false,
                    nextReviewDate: day(6), lastReviewDate: today, deckId: 'd1',
                    ef: 2.4, interval: 6, repetition: 2,
                    history: [{ date: day(-10), quality: 'good' }, { date: today, quality: 'hard' }] },
            // 今天到期、未逾期
            due: { word: 'due', meaning: '今日待复习', addedDate: day(-20), reviewCount: 2, mastered: false,
                   nextReviewDate: today, lastReviewDate: day(-6), deckId: 'd1',
                   ef: 2.2, interval: 6, repetition: 2,
                   history: [{ date: day(-20), quality: 'good' }, { date: day(-6), quality: 'hard' }] },
            // 表外的词：任何一项统计都不该把它算进来
            outside: { word: 'outside', meaning: '表外', addedDate: day(-1), reviewCount: 0, mastered: false,
                       nextReviewDate: day(1), lastReviewDate: null, deckId: '',
                       ef: 2.5, interval: 0, repetition: 0, history: [] }
        };
        ex.vocabSettings.value.streak = 1;
        ex.vocabSettings.value.lastStudyDate = today;
        ex.vocabSettings.value.totalReviews = 100;
        ex.vocabSettings.value.wordsPerDay = 30;
        ex.planMsg.value = '';
        ex.planErr.value = '';
    };
    const wordsOf = (list) => list.map(w => w.word).join(',');

    // ---- 15.1 取数与恒等式 ----
    try {
        seedPlan();
        const p = ex.getDailyPlan();
        say('  范围=' + p.scope + ' 总词=' + p.total + ' 已学=' + p.learned + ' 未开始=' + p.freshRemain +
            '（表外的 outside 必须不在内）');
        if (p.total !== 6) { say('  FAIL 总词数应为 6（表外词不该计入）'); ok = false; }
        if (p.freshRemain !== 2) { say('  FAIL 未开始学的新词应为 2'); ok = false; }
        if (wordsOf(p.today.newList).indexOf('outside') >= 0 ||
            wordsOf(p.today.reviewList).indexOf('outside') >= 0) {
            say('  FAIL 表外的词混进了计划清单'); ok = false;
        }

        say('  今日新词: 目标=' + p.today.newTarget + ' 已完成=' + p.today.newDone +
            ' 待完成=' + p.today.newList.length + ' -> ' + wordsOf(p.today.newList));
        if (p.today.newDone !== 1) { say('  FAIL 今日已学新词应为 1（fresh1）'); ok = false; }
        if (p.today.newTarget !== 2) { say('  FAIL 今日新词目标应为 2（词表配额）'); ok = false; }
        if (p.today.newList.length !== 1) { say('  FAIL 今日新词待完成应为 1（配额 2 - 已学 1）'); ok = false; }
        if (p.today.newDone + p.today.newList.length !== p.today.newTarget) {
            say('  FAIL 恒等式破了：新词 已完成 + 待完成 ≠ 目标'); ok = false;
        }

        say('  今日复习: 目标=' + p.today.reviewTarget + ' 已完成=' + p.today.reviewDone +
            ' 待完成=' + p.today.reviewList.length + ' 逾期=' + p.today.overdueCount +
            '（最久 ' + p.today.maxOverdueDays + ' 天）-> ' + wordsOf(p.today.reviewList));
        if (p.today.reviewList.length !== 2) { say('  FAIL 今日待复习应为 2（late / due）'); ok = false; }
        if (p.today.reviewDone !== 1) { say('  FAIL 今日已复习应为 1（done）'); ok = false; }
        if (p.today.reviewDone + p.today.reviewList.length !== p.today.reviewTarget) {
            say('  FAIL 恒等式破了：复习 已完成 + 待完成 ≠ 目标'); ok = false;
        }
        if (p.today.overdueCount !== 1 || p.today.maxOverdueDays !== 5) {
            say('  FAIL 逾期统计应为 1 个 / 最久 5 天'); ok = false;
        }
        if (p.today.reviewList[0].word !== 'late') { say('  FAIL 逾期最久的词应排最前'); ok = false; }
        if (p.today.load !== p.today.newList.length + p.today.reviewList.length) {
            say('  FAIL 「还剩多少」与两个清单之和对不上'); ok = false;
        }

        say('  预测: 还需 ' + p.progress.estDays + ' 天（' + p.progress.estDate + '）目标日 ' +
            p.plan.targetDate + ' 落后 ' + p.progress.behindDays + ' 天 建议每天 ' + p.progress.suggestDailyNew);
        if (p.progress.estDays !== 1 || p.progress.estDate !== day(1)) { say('  FAIL 预计学完一遍的天数不对'); ok = false; }
        if (p.progress.onTrack !== false || p.progress.behindDays !== 11) { say('  FAIL 应判为落后 11 天'); ok = false; }
        if (p.progress.suggestDailyNew !== 2) { say('  FAIL 按目标日的建议每日量应为 2'); ok = false; }
        if (!p.tips.some(t => t.level === 'warn' && t.text.indexOf('逾期') >= 0)) { say('  FAIL 缺逾期提示'); ok = false; }
        if (!p.tips.some(t => t.level === 'warn' && t.text.indexOf('晚 11 天') >= 0)) { say('  FAIL 缺落后提示'); ok = false; }

        const sp = ex.getStudyPlan();
        if (sp.scope !== '计划词表' || sp.dailyNew !== 2 || sp.planDays !== 10) {
            say('  FAIL getStudyPlan 的计划设置不对'); ok = false;
        }
    } catch (e) { say('  FAIL 15.1 抛错: ' + e.message); ok = false; }

    // ---- 15.2 ★今日新词是「一天」的配额，不是「一批」的配额 ----
    try {
        seedPlan();
        const before = ex.getTodayNewWords().length;
        const statsBefore = ex.getVocabStats().newToday;
        say('  学之前: 今日新词列表=' + before + ' 个，顶部「今日待学」=' + statsBefore);

        // 再学 1 个（配额正好用满）
        ex.markWordReviewed('new1', 'good');
        const after = ex.getTodayNewWords().length;
        const statsAfter = ex.getVocabStats().newToday;
        say('  学满配额后: 今日新词列表=' + after + ' 个，顶部「今日待学」=' + statsAfter +
            '，今日已学=' + ex.countNewLearnedToday());
        if (ex.countNewLearnedToday() !== 2) { say('  FAIL 今日已学应为 2'); ok = false; }
        if (after !== 0) {
            say('  FAIL 学满「每天 ' + ex.getDailyQuota() + ' 个」后清单还留着 ' + after +
                ' 个 —— 「每日配额」退化成了「每批配额」'); ok = false;
        }
        if (statsAfter !== 0) { say('  FAIL 顶部的「今日待学」没跟着清零，与列表口径不一致'); ok = false; }
        if (statsBefore !== before) { say('  FAIL 顶部「今日待学」与「今日新词」列表长度不一致'); ok = false; }

        // 学满之后恒等式还要成立：此时 freshRemain 只剩 1，而目标仍是 2。
        // 若目标写成 min(配额, 未开始) 就会变成 1 —— 和「已完成 2」自相矛盾。
        const p2 = ex.getDailyPlan();
        say('  学满后恒等式: 已完成 ' + p2.today.newDone + ' + 待完成 ' + p2.today.newList.length +
            ' = 目标 ' + p2.today.newTarget + '（未开始=' + p2.freshRemain + '）');
        if (p2.today.newDone + p2.today.newList.length !== p2.today.newTarget) {
            say('  FAIL 学满配额后恒等式破了：目标被「剩余未开始」带偏了'); ok = false;
        }

        // 边界：未开始的新词数**正好等于**今天已学数。
        // 这是区分「目标 = min(配额, 未开始 + 已学)」与「目标 = min(配额, 未开始)」的唯一形状 ——
        // 少了这个用例，把 +newDone 删掉（再靠「目标不得小于已完成」兜底）也能蒙混过关。
        seedPlan();
        delete ex.vocabWords.value.new2;      // 未开始 1 个、今日已学 1 个、配额 2
        const p3 = ex.getDailyPlan();
        say('  未开始=已学=1 的边界: 已完成 ' + p3.today.newDone + ' + 待完成 ' + p3.today.newList.length +
            ' = 目标 ' + p3.today.newTarget + '（未开始=' + p3.freshRemain + '）');
        if (p3.today.newTarget !== 2) {
            say('  FAIL 目标应为配额 2（今天该学 2 个，不是 1 个）'); ok = false;
        }
        if (p3.today.newDone + p3.today.newList.length !== p3.today.newTarget) {
            say('  FAIL 恒等式在「未开始 == 已学」的边界上破了'); ok = false;
        }
    } catch (e) { say('  FAIL 15.2 抛错: ' + e.message); ok = false; }

    // ---- 15.3 保存计划 ----
    try {
        seedPlan();
        const r = ex.saveStudyPlan({ dailyNew: 3 });
        const deck = ex.vocabDecks.value.d1;
        say('  保存每天 3 个: 返回=' + r + ' wordsPerDay=' + deck.wordsPerDay +
            ' planDays=' + deck.planDays + ' 目标日=' + deck.targetDate +
            ' 输入框=' + ex.planFormDailyNew.value);
        if (r !== true) { say('  FAIL 保存应成功'); ok = false; }
        if (deck.wordsPerDay !== 3) { say('  FAIL wordsPerDay 没写进去'); ok = false; }
        if (deck.planDays !== 2) { say('  FAIL 计划天数应由 6 词 / 每天 3 个反推为 2 天'); ok = false; }
        if (deck.targetDate !== day(-18)) { say('  FAIL 目标日应由创建日 + 计划天数重算'); ok = false; }
        if (ex.planFormDailyNew.value !== 3) { say('  FAIL 输入框没同步成新值'); ok = false; }
        if (!ex.planMsg.value || ex.planErr.value) { say('  FAIL 成功时应只有成功提示'); ok = false; }
    } catch (e) { say('  FAIL 15.3 抛错: ' + e.message); ok = false; }

    // ---- 15.4 保存校验：非法输入不许改动任何字段 ----
    try {
        seedPlan();
        const before = ex.vocabDecks.value.d1.wordsPerDay;
        const bad = ['0', '201', 'abc', '2.5', '-1', ''];
        let allRejected = true, leaked = 0;
        for (const v of bad) {
            const r = ex.saveStudyPlan({ dailyNew: v });
            if (r !== false || !ex.planErr.value || ex.planMsg.value) allRejected = false;
            if (ex.vocabDecks.value.d1.wordsPerDay !== before) leaked++;
        }
        say('  非法输入 ' + JSON.stringify(bad) + ': 全部拒绝=' + allRejected + ' 被写坏的次数=' + leaked);
        if (!allRejected) { say('  FAIL 非法输入没有被拒 / 报错 / 或误报了成功'); ok = false; }
        if (leaked) { say('  FAIL 校验失败时仍然改动了计划'); ok = false; }
    } catch (e) { say('  FAIL 15.4 抛错: ' + e.message); ok = false; }

    // ---- 15.5 空数据不编数字 ----
    try {
        seedPlan();
        ex.vocabWords.value = {};
        ex.vocabDecks.value = {};
        ex.activeDeckId.value = '';
        const p = ex.getDailyPlan();
        say('  空单词本: empty=' + p.empty + ' 总词=' + p.total + ' 建议条数=' + p.tips.length +
            ' 还剩=' + p.today.load);
        if (!p.empty) { say('  FAIL 应标记为空'); ok = false; }
        if (p.tips.length !== 0) { say('  FAIL 没有数据就不该给建议（会编）'); ok = false; }
        if (p.today.load !== 0 || p.today.newTarget !== 0 || p.today.reviewTarget !== 0) {
            say('  FAIL 空数据下各项应为 0'); ok = false;
        }
    } catch (e) { say('  FAIL 15.5 抛错: ' + e.message); ok = false; }

    // ---- 15.6 「全部单词」范围：别把全局设置误写进词表 ----
    try {
        seedPlan();
        const deckBefore = ex.vocabDecks.value.d1.wordsPerDay;
        ex.activeDeckId.value = '';
        const sp = ex.getStudyPlan();
        say('  全部单词范围: hasDeck=' + sp.hasDeck + ' 计划天数=' + sp.planDays +
            ' 目标日=' + JSON.stringify(sp.targetDate));
        if (sp.hasDeck) { say('  FAIL 未选词表时 hasDeck 应为 false'); ok = false; }
        if (sp.planDays !== 0 || sp.targetDate !== '') { say('  FAIL 「全部单词」不该凭空有计划天数/目标日'); ok = false; }

        const r = ex.saveStudyPlan({ dailyNew: 7 });
        say('  保存每天 7 个: 返回=' + r + ' 全局档位=' + ex.vocabSettings.value.wordsPerDay +
            ' 词表档位=' + ex.vocabDecks.value.d1.wordsPerDay + '（应保持 ' + deckBefore + ' 不变）');
        if (r !== true) { say('  FAIL 保存应成功'); ok = false; }
        if (ex.vocabSettings.value.wordsPerDay !== 7) { say('  FAIL 全局档位没写进去'); ok = false; }
        if (ex.vocabDecks.value.d1.wordsPerDay !== deckBefore) {
            say('  FAIL 全部单词范围下把值误写进了词表 —— 静默改错对象'); ok = false;
        }
    } catch (e) { say('  FAIL 15.6 抛错: ' + e.message); ok = false; }

    // ---- 15.7 按目标日调整 / 恢复默认 ----
    try {
        seedPlan();
        ex.vocabDecks.value.d1.wordsPerDay = 1;      // 故意落后：每天 1 个赶不上目标日
        const r = ex.applyTargetDailyNew();
        const deck = ex.vocabDecks.value.d1;
        say('  按目标日调整: 返回=' + r + ' wordsPerDay=' + deck.wordsPerDay +
            ' planDays=' + deck.planDays + ' 提示=' + JSON.stringify(ex.planMsg.value));
        if (r !== true) { say('  FAIL 应调整成功'); ok = false; }
        if (deck.wordsPerDay !== 2) { say('  FAIL 应改成建议值 2'); ok = false; }
        if (ex.planMsg.value.indexOf('目标日') < 0) { say('  FAIL 提示里应说明是按目标日调整'); ok = false; }

        seedPlan();
        const r2 = ex.resetStudyPlan();
        say('  恢复默认: 返回=' + r2 + ' wordsPerDay=' + ex.vocabDecks.value.d1.wordsPerDay);
        if (r2 !== true) { say('  FAIL 恢复默认应成功'); ok = false; }
        if (ex.vocabDecks.value.d1.wordsPerDay !== 1) { say('  FAIL 6 词 / 30 天应为每天 1 个'); ok = false; }

        // 没落后就不该调整：直接调用也得给说法，不能默默把计划改小
        seedPlan();
        ex.vocabDecks.value.d1.targetDate = day(5);
        ex.planFormDailyNew.value = 2;
        const keep = ex.vocabDecks.value.d1.wordsPerDay;
        const r3 = ex.applyTargetDailyNew();
        say('  未落后时调整: 返回=' + r3 + ' 提示=' + JSON.stringify(ex.planErr.value) +
            ' wordsPerDay=' + ex.vocabDecks.value.d1.wordsPerDay + '（应保持 ' + keep + ' 不变）');
        if (r3 !== false) { say('  FAIL 没落后时不该「成功」'); ok = false; }
        if (!ex.planErr.value) { say('  FAIL 没落后时应说明原因'); ok = false; }
        if (ex.vocabDecks.value.d1.wordsPerDay !== keep) { say('  FAIL 没落后却改动了计划'); ok = false; }
    } catch (e) { say('  FAIL 15.7 抛错: ' + e.message); ok = false; }

    // ---- 15.8 提示规则的边界 ----
    try {
        seedPlan();
        ex.vocabSettings.value.lastStudyDate = day(-3);
        let tips = ex.getDailyPlan().tips;
        say('  断更 3 天: ' + JSON.stringify(tips.map(t => t.level)) +
            ' 含断更提示=' + tips.some(t => t.text.indexOf('3 天没有学习记录') >= 0));
        if (!tips.some(t => t.level === 'warn' && t.text.indexOf('3 天没有学习记录') >= 0)) {
            say('  FAIL 断更应该提示'); ok = false;
        }

        seedPlan();
        ex.vocabSettings.value.lastStudyDate = null;
        ex.vocabSettings.value.totalReviews = 0;
        tips = ex.getDailyPlan().tips;
        if (!tips.some(t => t.text.indexOf('还没有任何学习记录') >= 0)) {
            say('  FAIL 从未学习过的提示缺失'); ok = false;
        }
        say('  从未学习过: 含「还没有任何学习记录」=true');

        seedPlan();
        delete ex.vocabWords.value.new1;
        delete ex.vocabWords.value.new2;         // 新词全部开始学了
        const p = ex.getDailyPlan();
        say('  新词学完: 未开始=' + p.freshRemain + ' 提醒=' +
            JSON.stringify(p.tips.filter(t => t.level === 'good').map(t => t.text.slice(0, 18))));
        if (p.freshRemain !== 0) { say('  FAIL 未开始学的新词应为 0'); ok = false; }
        if (!p.tips.some(t => t.level === 'good' && t.text.indexOf('全部开始学习') >= 0)) {
            say('  FAIL 学完后应给正面反馈'); ok = false;
        }

        seedPlan();
        ['fresh1', 'late', 'done', 'due'].forEach(w => { ex.vocabWords.value[w].mastered = true; });
        tips = ex.getDailyPlan().tips;
        say('  掌握率 4/6=67%: 含掌握率提示=' + tips.some(t => t.text.indexOf('掌握率') >= 0));
        if (tips.some(t => t.text.indexOf('掌握率') >= 0)) {
            say('  FAIL 掌握率 67% 还不到 80%，不该出现掌握率提示'); ok = false;
        }

        // 正面：超过 80% 必须出现（只测否定会把「永不出现」也当通过）
        delete ex.vocabWords.value.new1;
        delete ex.vocabWords.value.new2;
        tips = ex.getDailyPlan().tips;
        say('  掌握率 4/4=100%: 含掌握率提示=' + tips.some(t => t.text.indexOf('掌握率') >= 0));
        if (!tips.some(t => t.level === 'good' && t.text.indexOf('掌握率') >= 0)) {
            say('  FAIL 掌握率 100% 却没有掌握率提示'); ok = false;
        }
    } catch (e) { say('  FAIL 15.8 抛错: ' + e.message); ok = false; }

    // ---- 15.9 ★切表路径：直接改 activeDeckId 也必须同步输入框 ----
    // 模板里的 <select v-model="activeDeckId"> 就是直接改这个 ref，不经过 setActiveDeck()。
    // 只包一层 setActiveDeck 会漏掉这条路：输入框留着上一个范围的数字，
    // 一点保存就把这个数字写进了另一张表（V11.22 交付后自查时实测到，见 VERSION_HISTORY）。
    // 这里**故意不走 setActiveDeck**，模拟下拉框那条路。
    try {
        seedPlan();
        ex.vocabDecks.value.d2 = { id: 'd2', name: '第二张表', source: 'manual', total: 4,
                                  createdAt: day(-3), planDays: 4, wordsPerDay: 5, targetDate: day(1) };
        ex.planFormDailyNew.value = 9;              // 用户在 d1 上敲了一半的数字（草稿）
        ex.activeDeckId.value = 'd2';               // ← 等价于下拉框切换，绕过 setActiveDeck
        say('  下拉框切到 d2: 输入框=' + ex.planFormDailyNew.value +
            '（d2 的实际每日量=5，草稿 9 必须被换掉）');
        if (ex.planFormDailyNew.value !== 5) {
            say('  FAIL 直接改 activeDeckId 后输入框没跟上（下拉框切表这条路会写错表）');
            ok = false;
        }

        // 顺着再点一次保存：必须写 d2 的真实值，且不能把 d1 的草稿 9 带过去
        ex.saveStudyPlan();
        say('  切表后保存: d2.wordsPerDay=' + ex.vocabDecks.value.d2.wordsPerDay +
            ' d1.wordsPerDay=' + ex.vocabDecks.value.d1.wordsPerDay +
            ' 输入框=' + ex.planFormDailyNew.value);
        if (ex.vocabDecks.value.d2.wordsPerDay !== 5) {
            say('  FAIL 下拉框切表后一保存就把输入框里的旧数字写进了新表'); ok = false;
        }
        if (ex.vocabDecks.value.d1.wordsPerDay !== 2) {
            say('  FAIL 不该动到原来那张表'); ok = false;
        }

        // 反向：切回 d1，输入框要变回 2
        ex.activeDeckId.value = 'd1';
        if (ex.planFormDailyNew.value !== 2) {
            say('  FAIL 切回 d1 后输入框应回到 2，实际 ' + ex.planFormDailyNew.value); ok = false;
        }

        // 切到「全部单词」：应取全局档位，而不是某张表的
        ex.vocabSettings.value.wordsPerDay = 12;
        ex.activeDeckId.value = '';
        say('  切到「全部单词」: 输入框=' + ex.planFormDailyNew.value + '（全局档位=12）');
        if (ex.planFormDailyNew.value !== 12) {
            say('  FAIL 切到「全部单词」后输入框应取全局档位 12，实际 ' + ex.planFormDailyNew.value);
            ok = false;
        }
    } catch (e) { say('  FAIL 15.9 抛错: ' + e.message); ok = false; }
}

// ---- 16) 收藏并入单词本（V11.24）----
//   16.1 ★迁移：旧版「⭐ 收藏」（vue_demo_vocab）必须**搬进单词本**，而不是被丢掉；原数据留备份
//   16.2 幂等：跑第二次不许重复加词
//   16.3 同名词不覆盖：单词本里已有的词，迁移不许动它的释义 / 音标 / 复习进度 / 词表归属
//   16.4 字段落位：音标带过去；SM-2 字段被初始化
//   16.5 畸形数据不崩：非 JSON / 非数组 —— 既不许抛错（会整站白屏），也不许销毁不认识的形态
//   16.6 ★角标口径：标签页角标必须**等于单词本词数**
//        （旧版角标数的是另一份列表，于是「角标变了但标签页里的单词本一个词都没多」）
//   16.7 按钮状态与动作同口径：inVocabBook 必须跟着 toggleVocabBook 的真实返回值走
function checkFavoritesMerge() {
    say('\n=== 16) 收藏并入单词本（V11.24）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const iso = (d) => isoLocal(d);
    const today = iso(new Date());
    const LEGACY = 'vue_demo_vocab', BAK = 'vue_demo_vocab.migrated';

    // ---- 16.1 迁移 + 16.4 字段落位 ----
    try {
        ex.vocabWords.value = {};
        localStorage.setItem(LEGACY, JSON.stringify([
            { word: 'Port', phonetic: '/pɔːrt/', addedAt: '2026-09-01T00:00:00.000Z' },
            { word: 'view', phonetic: '/vjuː/', addedAt: '2026-09-02T00:00:00.000Z' },
            { word: '', phonetic: '/x/', addedAt: '2026-09-03T00:00:00.000Z' }   // 空词：该被跳过
        ]));
        const n = ex.migrateLegacyFavorites();
        const keys = Object.keys(ex.vocabWords.value);
        say('  迁入 ' + n + ' 条 -> 单词本=[' + keys.join(',') + ']');
        if (n !== 2) { say('  FAIL 应迁入 2 条（空词跳过）'); ok = false; }
        if (keys.indexOf('port') < 0 || keys.indexOf('view') < 0) { say('  FAIL 词没进单词本'); ok = false; }
        if (keys.length !== 2) { say('  FAIL 单词本词数应为 2'); ok = false; }
        if (localStorage.getItem(LEGACY) !== null) {
            say('  FAIL 原键没清掉 —— 下次启动会重复迁移'); ok = false;
        }
        const bak = JSON.parse(localStorage.getItem(BAK) || 'null');
        if (!bak || bak.length !== 3) {
            say('  FAIL 备份不完整（原数据必须留着，不能销毁）'); ok = false;
        } else say('  OK   原数据留了备份（' + bak.length + ' 条）');

        const p = ex.vocabWords.value.port;   // 大小写应被归一成小写
        say('  port: 音标=' + p.phonetic + ' 下次复习=' + p.nextReviewDate +
            ' 词表=' + JSON.stringify(p.deckId) + ' 复习次数=' + p.reviewCount);
        if (p.phonetic !== '/pɔːrt/') { say('  FAIL 音标没带过来'); ok = false; }
        if (!p.nextReviewDate) { say('  FAIL 下次复习日没初始化（SM-2 走不下去）'); ok = false; }
        if (p.reviewCount !== 0 || (p.history || []).length !== 0) {
            say('  FAIL 迁入的词不该带复习记录'); ok = false;
        }
    } catch (e) { say('  FAIL 16.1 抛错: ' + e.message); ok = false; }

    // ---- 16.2 幂等 ----
    try {
        const before = Object.keys(ex.vocabWords.value).length;
        const n2 = ex.migrateLegacyFavorites();
        const after = Object.keys(ex.vocabWords.value).length;
        say('  再跑一次: 返回=' + n2 + ' 词数 ' + before + ' -> ' + after);
        if (n2 !== 0) { say('  FAIL 第二次应迁入 0 条'); ok = false; }
        if (after !== before) { say('  FAIL 幂等性破了'); ok = false; }
    } catch (e) { say('  FAIL 16.2 抛错: ' + e.message); ok = false; }

    // ---- 16.3 同名词不覆盖 ----
    try {
        ex.vocabWords.value = {
            port: { word: 'port', phonetic: '/pɔːrt/', meaning: '港口（用户填过的释义）', addedDate: today,
                    reviewCount: 3, mastered: false, nextReviewDate: today, lastReviewDate: today,
                    ef: 2.5, interval: 5, repetition: 3,
                    history: [{ date: today, quality: 'good' }], deckId: 'd9' }
        };
        localStorage.setItem(LEGACY, JSON.stringify([{ word: 'port', phonetic: '/OLD/', addedAt: today }]));
        const n3 = ex.migrateLegacyFavorites();
        const w = ex.vocabWords.value.port;
        say('  同名词: 迁入=' + n3 + ' 词数=' + Object.keys(ex.vocabWords.value).length +
            ' 释义=' + JSON.stringify(w.meaning) + ' 词表=' + JSON.stringify(w.deckId) +
            ' 复习次数=' + w.reviewCount);
        if (n3 !== 0) { say('  FAIL 已存在的词不该被再次迁入'); ok = false; }
        if (Object.keys(ex.vocabWords.value).length !== 1) { say('  FAIL 出现了重复词条'); ok = false; }
        if (w.meaning !== '港口（用户填过的释义）') { say('  FAIL 用户的释义被迁移覆盖了'); ok = false; }
        if (w.phonetic !== '/pɔːrt/') { say('  FAIL 音标被旧数据覆盖了'); ok = false; }
        if (w.reviewCount !== 3 || w.deckId !== 'd9') { say('  FAIL 复习进度或词表归属被清掉了'); ok = false; }
    } catch (e) { say('  FAIL 16.3 抛错: ' + e.message); ok = false; }

    // ---- 16.5 畸形数据 ----
    try {
        const cases = [
            ['不是 JSON', 'not json at all', true],       // 原键该留着：压根解析不了，不动它
            ['是 JSON 但非数组', '{"a":1}', true],          // 原键该留着：形态不认识，不动它
            ['空数组', '[]', false]                         // 空 = 旧收藏本来就是空的，清掉键
        ];
        let crashed = false;
        for (const [label, raw, keepKey] of cases) {
            localStorage.setItem(LEGACY, raw);
            ex.vocabWords.value = {};
            let r;
            try { r = ex.migrateLegacyFavorites(); }
            catch (e) { crashed = true; say('  抛错(' + label + '): ' + e.message); }
            const stillThere = localStorage.getItem(LEGACY) !== null;
            say('  ' + label + ': 返回=' + r + ' 单词本=' + Object.keys(ex.vocabWords.value).length +
                ' 原键还在=' + stillThere);
            if (r !== 0) { say('  FAIL ' + label + ' 应返回 0'); ok = false; }
            if (stillThere !== keepKey) {
                say('  FAIL ' + label + ' 原键处理不对（应以 ' + keepKey + ' 为准）'); ok = false;
            }
        }
        if (crashed) { say('  FAIL 畸形数据把迁移弄崩了（在浏览器里就是整站白屏）'); ok = false; }
        localStorage.removeItem(LEGACY);
    } catch (e) { say('  FAIL 16.5 抛错: ' + e.message); ok = false; }

    // ---- 16.6 角标口径 ----
    try {
        ex.vocabWords.value = {};
        say('  空单词本: 角标=' + ex.vocabBookCount.value);
        if (ex.vocabBookCount.value !== 0) { say('  FAIL 空单词本角标应为 0'); ok = false; }
        ex.vocabWords.value = { a: { word: 'a' }, b: { word: 'b' }, c: { word: 'c' } };
        say('  3 个词: 角标=' + ex.vocabBookCount.value +
            ' 单词本键数=' + Object.keys(ex.vocabWords.value).length);
        if (ex.vocabBookCount.value !== Object.keys(ex.vocabWords.value).length) {
            say('  FAIL 角标与单词本词数不一致 —— 「角标变了但标签页里没变」的老毛病'); ok = false;
        }
        if (ex.vocabBookCount.value !== 3) { say('  FAIL 角标应为 3'); ok = false; }
    } catch (e) { say('  FAIL 16.6 抛错: ' + e.message); ok = false; }

    // ---- 16.7 按钮状态跟着动作走 ----
    try {
        ex.vocabWords.value = {};
        ex.wordInfo.value = { word: 'port' };
        const before = ex.inVocabBook.value;
        const on = ex.toggleVocabBook();
        const mid = ex.inVocabBook.value;
        const off = ex.toggleVocabBook();
        const after = ex.inVocabBook.value;
        say('  点前=' + before + ' -> 点一下: 返回=' + on + ' 状态=' + mid +
            ' -> 再点: 返回=' + off + ' 状态=' + after);
        if (before !== false) { say('  FAIL 初始应为 false'); ok = false; }
        if (on !== true || mid !== true) { say('  FAIL 加进单词本后按钮应显示「已在单词本」'); ok = false; }
        if (off !== false || after !== false) { say('  FAIL 再点应移出单词本'); ok = false; }
        if (Object.keys(ex.vocabWords.value).length !== 0) { say('  FAIL 移出后单词本应为空'); ok = false; }
    } catch (e) { say('  FAIL 16.7 抛错: ' + e.message); ok = false; }
}

// ==================== V11.25：词表导入导出（T5）====================
// 这一节只钉一件事：**同一份文件，预览时数出几个词，真正导入就得是几个**。
// 所以断言分两层：
//   ① 解析器认得 Anki 的写法（文件头 / 引号字段 / HTML / 标签列），且不认识的部分
//      老老实实当注释跳过（旧版 V11.9 的纯词表写法一个都不能改坏）；
//   ② 导出 → 再导回来，词 / 音标 / 释义逐字一致（round-trip）。这一条会同时证明
//      「导出时的转义」和「导入时的还原」是配对的 —— 只测一边都会漏掉不对称。
function checkVocabIO() {
    say('\n=== 17) 词表导入导出 Anki / CSV（V11.25）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    // ---- 17.1 纯词表写法没被改坏（V11.9 的兼容底线）----
    try {
        const plain = [
            'biology 生物学',
            'happy\t快乐的',
            'sad,伤心的',
            '1. angry 生气的',
            '- calm 平静的',
            '# 这行是注释',
            '// 这行也是注释',
            'biology 重复的应被丢掉',
            '###123 乱码词',
            ''
        ].join('\n');
        const r = ex.parseVocabText(plain);
        const words = r.rows.map((x) => x.word);
        say('  纯词表: ' + r.rows.length + ' 个 -> ' + JSON.stringify(words));
        say('          格式判定=' + JSON.stringify(r.formatLabel));
        if (r.rows.length !== 5) { say('  FAIL 纯词表应解析出 5 个（去重后）'); ok = false; }
        if (words.join(',') !== 'biology,happy,sad,angry,calm') {
            say('  FAIL 纯词表的词或顺序不对'); ok = false;
        }
        if (!/纯词表/.test(r.formatLabel)) { say('  FAIL 应判定为纯词表'); ok = false; }
        const byWord = {};
        r.rows.forEach((x) => { byWord[x.word] = x; });
        if (byWord.happy.meaning !== '快乐的') { say('  FAIL Tab 分隔的释义不对'); ok = false; }
        if (byWord.sad.meaning !== '伤心的') { say('  FAIL 逗号分隔的释义不对'); ok = false; }
        if (byWord.biology.meaning !== '生物学') { say('  FAIL 重复词应保留第一次出现的释义'); ok = false; }
    } catch (e) { say('  FAIL 17.1 抛错: ' + e.message); ok = false; }

    // ---- 17.2 音标三种位置 ----
    try {
        const r = ex.parseVocabText([
            'port /pɔːrt/ n. 港口',            // 空格分隔，音标独占一列
            'view\t/vjuː/\tn. 视角',           // Tab 分隔，音标独占一列
            'quote\t/kwəʊt/ v. 引用',          // Tab 分隔，音标并在释义开头
            'plain\t朴素的'                    // 没有音标
        ].join('\n'));
        const m = {};
        r.rows.forEach((x) => { m[x.word] = x; });
        say('  音标: ' + JSON.stringify(r.rows.map((x) => [x.word, x.phonetic, x.meaning])));
        if (m.port.phonetic !== 'pɔːrt' || m.port.meaning !== 'n. 港口') { say('  FAIL 空格写法音标没提取'); ok = false; }
        if (m.view.phonetic !== 'vjuː' || m.view.meaning !== 'n. 视角') { say('  FAIL 独立列音标没提取'); ok = false; }
        // 旧版这里是「丢掉音标」，V11.25 起保留 —— 否则自家导出的文件再导回来会掉音标
        if (m.quote.phonetic !== 'kwəʊt' || m.quote.meaning !== 'v. 引用') { say('  FAIL 释义开头的音标应提取而非丢弃'); ok = false; }
        if (m.plain.phonetic !== '' || m.plain.meaning !== '朴素的') { say('  FAIL 无音标时不该瞎猜'); ok = false; }
    } catch (e) { say('  FAIL 17.2 抛错: ' + e.message); ok = false; }

    // ---- 17.3 Anki TSV：文件头被认出，且不被当成数据 ----
    try {
        const anki = ['#separator:Tab', '#html:false', '#columns:单词\t释义',
            '#deck:我的词表', '#tags:imported',
            'port\tn. 港口', 'view\tn. 视角'].join('\n');
        const r = ex.parseVocabText(anki);
        say('  Anki TSV: ' + r.rows.length + ' 个, 格式=' + JSON.stringify(r.formatLabel) +
            ', separator=' + JSON.stringify(r.meta.separator) + ', deck=' + JSON.stringify(r.meta.deck));
        if (r.rows.length !== 2) { say('  FAIL 头部行被当成数据了（应为 2 个词）'); ok = false; }
        if (r.meta.separator !== '\t') { say('  FAIL 没认出 #separator:Tab'); ok = false; }
        if (!r.meta.isAnki) { say('  FAIL 应判定为 Anki 格式'); ok = false; }
        if (!/Anki/.test(r.formatLabel)) { say('  FAIL 格式说明里应出现 Anki'); ok = false; }
        if (r.rows[0].meaning !== 'n. 港口') { say('  FAIL 释义不对'); ok = false; }
    } catch (e) { say('  FAIL 17.3 抛错: ' + e.message); ok = false; }

    // ---- 17.4 #tags column：标签列不许混进释义 ----
    try {
        const anki = ['#separator:Tab', '#html:false', '#tags column:3',
            'port\tn. 港口\t单词本 核心词', 'view\tn. 视角\t'].join('\n');
        const r = ex.parseVocabText(anki);
        say('  标签列: ' + JSON.stringify(r.rows.map((x) => [x.word, x.meaning, x.tags])));
        if (r.rows[0].meaning !== 'n. 港口') { say('  FAIL 标签被混进释义了'); ok = false; }
        if (r.rows[0].tags !== '单词本 核心词') { say('  FAIL 标签列没归到 tags'); ok = false; }
        if (r.rows[1].meaning !== 'n. 视角') { say('  FAIL 空标签时也不该把空白算进释义'); ok = false; }
    } catch (e) { say('  FAIL 17.4 抛错: ' + e.message); ok = false; }

    // ---- 17.5 #html:true：剥标签与实体 ----
    try {
        const anki = ['#separator:Tab', '#html:true',
            'port\t<b>n.</b> 港口<br>港口城市',
            'amp\tA &amp; B'].join('\n');
        const r = ex.parseVocabText(anki);
        say('  HTML: ' + JSON.stringify(r.rows.map((x) => [x.word, x.meaning])));
        const m = {}; r.rows.forEach((x) => { m[x.word] = x; });
        if (m.port.meaning !== 'n. 港口\n港口城市') { say('  FAIL <br> 应变成换行、标签应剥掉'); ok = false; }
        if (m.amp.meaning !== 'A & B') { say('  FAIL &amp; 应还原成 &'); ok = false; }
        // 关掉 html 时不许动手 —— 用户可能要的就是字面文本
        const raw = ex.parseVocabText(['#separator:Tab', '#html:false', 'amp\tA &amp; B'].join('\n'));
        if (raw.rows[0].meaning !== 'A &amp; B') { say('  FAIL #html:false 时不该做实体还原'); ok = false; }
    } catch (e) { say('  FAIL 17.5 抛错: ' + e.message); ok = false; }

    // ---- 17.6 引号字段：含分隔符的释义不许被劈开 ----
    try {
        const csv = ['#separator:Comma', '#html:false',
            'port,"n. 港口, 港口城市"',
            'quote,"v. 引用""引号""测试"'].join('\n');
        const r = ex.parseVocabText(csv);
        const m = {}; r.rows.forEach((x) => { m[x.word] = x; });
        say('  引号: ' + JSON.stringify(r.rows.map((x) => [x.word, x.meaning])));
        if (r.rows.length !== 2) { say('  FAIL 被引号包住的逗号不该切开字段'); ok = false; }
        if (m.port.meaning !== 'n. 港口, 港口城市') { say('  FAIL 引号内逗号没保住'); ok = false; }
        if (m.quote.meaning !== 'v. 引用"引号"测试') { say('  FAIL 两个引号应还原成一个'); ok = false; }
    } catch (e) { say('  FAIL 17.6 抛错: ' + e.message); ok = false; }

    // 下面三条要借 DOM 桩截获「下载」
    const realCreateElement = document.createElement;
    const realBlob = global.Blob;
    const realCreateObjectURL = URL.createObjectURL;
    const realRevokeObjectURL = URL.revokeObjectURL;
    const downloads = [];
    const blobs = [];
    document.createElement = (tag) => {
        const e = el();
        if (tag === 'a') e.click = () => downloads.push({ name: e.download, href: e.href });
        return e;
    };
    global.Blob = function (parts, opts) { blobs.push({ parts: parts, type: opts && opts.type }); };
    URL.createObjectURL = () => 'blob:stub';
    URL.revokeObjectURL = noop;

    const deck = {
        port: { word: 'port', phonetic: 'pɔːrt', meaning: 'n. 港口，港口城市', deckId: '' },
        happy: { word: 'happy', phonetic: '', meaning: 'adj. 快乐的, 高兴的', deckId: '' },
        quote: { word: 'quote', phonetic: 'kwəʊt', meaning: 'v. 引用"引号"测试', deckId: '' },
        // 释义**以**引号开头 —— 最容易把导出/导入的引号规则试歪的一种
        quoted: { word: 'quoted', phonetic: '', meaning: '"引号开头" 测试', deckId: '' }
    };

    try {
        // ---- 17.7 CSV 导出：BOM + 头部 + 转义 ----
        ex.vocabWords.value = Object.assign({}, deck);
        ex.activeDeckId.value = '';
        downloads.length = 0; blobs.length = 0;
        const okCsv = ex.exportVocab('csv');
        const csv = blobs.length ? String(blobs[0].parts[0]) : '';
        say('  CSV 导出: 返回=' + okCsv + ' 文件=' + JSON.stringify(downloads.map((d) => d.name)));
        say('            首行=' + JSON.stringify(csv.slice(0, 46)));
        if (okCsv !== true || downloads.length !== 1) { say('  FAIL CSV 导出应成功并触发 1 次下载'); ok = false; }
        if (csv.charCodeAt(0) !== 0xFEFF) { say('  FAIL CSV 缺 UTF-8 BOM（Excel 会乱码）'); ok = false; }
        if (csv.indexOf('#separator:Comma') < 0) { say('  FAIL CSV 缺 #separator 头'); ok = false; }
        if (csv.indexOf('#separator:Comma') > csv.indexOf('#columns:')) { say('  FAIL #separator 必须写在 #columns 之前'); ok = false; }
        if (!/\.csv$/.test(downloads[0].name)) { say('  FAIL 文件名不是 .csv'); ok = false; }
        if (/[\s:*?"<>|]/.test(downloads[0].name)) { say('  FAIL 文件名含非法字符: ' + downloads[0].name); ok = false; }
        if (csv.indexOf('"adj. 快乐的, 高兴的"') < 0) { say('  FAIL 含逗号的释义没加引号'); ok = false; }
        if (csv.indexOf('引用""引号""测试') < 0) { say('  FAIL 释义里的引号没写成两个'); ok = false; }
        if (ex.ankiExportErr.value) { say('  FAIL 成功后不该是失败态'); ok = false; }

        // ---- 17.8 Anki TSV 导出 ----
        downloads.length = 0; blobs.length = 0;
        const okTsv = ex.exportVocab('anki');
        const tsv = blobs.length ? String(blobs[0].parts[0]) : '';
        const tsvLines = tsv.split('\n').filter((s) => s !== '');
        say('  TSV 导出: 返回=' + okTsv + ' 行数=' + tsvLines.length +
            ' 文件=' + JSON.stringify(downloads.map((d) => d.name)));
        say('            头部=' + JSON.stringify(tsvLines.slice(0, 3)));
        if (okTsv !== true || downloads.length !== 1) { say('  FAIL TSV 导出应成功并触发 1 次下载'); ok = false; }
        if (!/\.txt$/.test(downloads[0].name)) { say('  FAIL Anki 导出应为 .txt（Anki 只认文本文件）'); ok = false; }
        if (tsvLines.length !== 5 + 4) { say('  FAIL TSV 应是 5 行头 + 4 行数据'); ok = false; }
        if (tsv.indexOf('#separator:Tab') !== 0) { say('  FAIL TSV 第一行应为 #separator:Tab'); ok = false; }
        if (tsv.indexOf('#separator:Tab') > tsv.indexOf('#columns:')) { say('  FAIL #separator 必须在 #columns 之前'); ok = false; }
        if (tsv.indexOf('port\t/pɔːrt/ n. 港口，港口城市') < 0) { say('  FAIL TSV 里音标应并进释义（两列才好映射 Front/Back）'); ok = false; }
        if (tsv.indexOf('"""引号开头"" 测试"') < 0) { say('  FAIL TSV 里以引号开头的释义没加引号，Anki 会把引号吃掉'); ok = false; }

        // ---- 17.9 往返：导出 → 再导入，逐字一致 ----
        [['csv', csv], ['anki', tsv]].forEach(([kind, content]) => {
            const back = ex.parseVocabText(content);
            const got = {}; back.rows.forEach((x) => { got[x.word] = x; });
            const want = ['port', 'happy', 'quote', 'quoted'];
            let bad = [];
            want.forEach((w) => {
                const a = deck[w], b = got[w];
                if (!b) { bad.push(w + '(丢了)'); return; }
                if (a.phonetic !== b.phonetic) bad.push(w + '.音标 ' + a.phonetic + '≠' + b.phonetic);
                if (a.meaning !== b.meaning) bad.push(w + '.释义 ' + a.meaning + '≠' + b.meaning);
            });
            say('  往返(' + kind + '): 回来 ' + back.rows.length + ' 个 ' +
                (bad.length ? ('不一致 -> ' + bad.join(' | ')) : '全部一致'));
            if (back.rows.length !== 4) { say('  FAIL 往返(' + kind + ') 数量不对'); ok = false; }
            if (bad.length) { say('  FAIL 往返(' + kind + ') 内容变了 —— 导出/导入的转义没配对'); ok = false; }
        });
    } catch (e) { say('  FAIL 17.7–17.9 抛错: ' + e.message); ok = false; }

    // ---- 17.10 空的时候不出文件 ----
    try {
        ex.vocabWords.value = {};
        downloads.length = 0; blobs.length = 0;
        const r1 = ex.exportVocab('anki');
        const r2 = ex.exportVocab('csv');
        say('  空范围: anki=' + r1 + ' csv=' + r2 + ' 下载数=' + downloads.length +
            ' 提示=' + JSON.stringify(ex.ankiExportMsg.value));
        if (r1 !== false || r2 !== false) { say('  FAIL 空范围应返回 false'); ok = false; }
        if (downloads.length || blobs.length) { say('  FAIL 空范围不该生成任何文件'); ok = false; }
        if (!ex.ankiExportMsg.value) { say('  FAIL 空范围应给出可读提示'); ok = false; }
        if (!ex.ankiExportErr.value) { say('  FAIL 空范围应置失败态（界面才会变红）'); ok = false; }
        if (!/还没有单词/.test(ex.ankiExportMsg.value)) { say('  FAIL 空范围提示文案不对'); ok = false; }
    } catch (e) { say('  FAIL 17.10 抛错: ' + e.message); ok = false; }
    finally {
        document.createElement = realCreateElement;
        global.Blob = realBlob;
        URL.createObjectURL = realCreateObjectURL;
        URL.revokeObjectURL = realRevokeObjectURL;
        ex.vocabWords.value = {};
        ex.activeDeckId.value = '';
    }
}

// ==================== V11.26：本地存储形态加固 ====================
// 钉的是「**外部数据不许直接塞进状态**」：localStorage 三键 + 搜索历史 + 云端响应。
//
// 为什么值得单独成节：这类故障不报错、不白屏（只有搜索历史那一处会白屏）、机验也不会喊，
// 表现只是「我的单词本空了」或「加的词刷新就没了」，用户根本不会想到是数据形态问题。
// 两个方向都要测，缺一个都会写出错误的修法：
//   ① 坏数据不许进状态（数组 / 字符串 / 数字 / null / 坏 JSON）；
//   ② 好数据不许被连坐 —— 合法值要原样保住，脏值才回落到默认（一刀切清空同样是丢数据）。
async function checkStoreShape() {
    say('\n=== 18) 本地存储形态加固（V11.26）===');    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const appSrc = fs.readFileSync(path.join(D, 'app.js'), 'utf8');
    const realWarn = console.warn;
    const realSetItem = localStorage.setItem;
    const warns = [];
    console.warn = (...a) => { warns.push(a.join(' ')); };

    // 用真实入口重启一次应用：app.js 顶层用的是 var，同一 context 里可以重复执行，
    // createApp 会把新的 options 重新交给 captured。
    // 走这条路才能真正证明「坏数据下应用还能起来」——
    // 而不是绕过 setup 直接调 loadVocab（那恰好会漏掉搜索历史那处白屏）。
    const bootWith = (store) => {
        localStorage._d = {};
        Object.keys(store || {}).forEach((k) => { localStorage._d[k] = String(store[k]); });
        vm.runInThisContext(appSrc, { filename: 'app.js' });
        return captured.setup();
    };

    try {
        // ---- 18.1 形态表：只有「字典」算 ok，别的全不许进状态 ----
        const cases = [
            ['{"a":1}', 'ok', '合法字典'],
            ['[]', 'bad-shape', '空数组'],
            ['["a"]', 'bad-shape', '非空数组'],
            ['"hi"', 'bad-shape', '字符串'],
            ['7', 'bad-shape', '数字'],
            ['true', 'bad-shape', '布尔'],
            ['null', 'bad-shape', 'null'],
            ['{坏', 'bad-json', '坏 JSON'],
            ['', 'missing', '空串（等于没存过）']
        ];
        const got = [];
        cases.forEach(([raw, want, label]) => {
            localStorage._d = {};
            if (raw !== '') localStorage._d['probe'] = raw;
            const r = global.readStoreJson('probe');
            got.push(label + '=' + r.status);
            if (r.status !== want) { say('  FAIL 形态表 ' + label + ' 应为 ' + want + '，实际 ' + r.status); ok = false; }
            if (r.status !== 'ok' && r.value && typeof r.value === 'object' &&
                Object.keys(r.value).length) {
                say('  FAIL 形态表 ' + label + ' 不该塞进任何数据'); ok = false;
            }
        });
        say('  形态表: ' + got.join(' | '));
        if (typeof global.readStoreJson('不存在') !== 'object' ||
            global.readStoreJson('不存在').status !== 'missing') {
            say('  FAIL 缺键应报 missing'); ok = false;
        }

        // ---- 18.2 数组形态的单词本：加词 -> 重启 -> 词还在 ----
        // 这是本次要修的那个真 bug：「数组形态会让复习静默失效」。
        // 旧行为下 addToVocabBook 看着成功（返回 true），实际写在了数组的非索引属性上，
        // JSON.stringify 直接丢掉 —— 刷新就没了，而且全程不报错。
        try {
            const ex1 = bootWith({ vue_vocab_words: '[]' });
            const shapeAfterBoot = Array.isArray(ex1.vocabWords.value) ? '数组' : typeof ex1.vocabWords.value;
            const added = ex1.addToVocabBook('port', 'pɔːrt', 'n. 港口');
            const rawStored = localStorage.getItem('vue_vocab_words');
            const ex2 = bootWith({ vue_vocab_words: rawStored });
            const survived = !!(ex2.vocabWords.value && ex2.vocabWords.value.port);
            say('  数组形态单词本: 启动后形态=' + shapeAfterBoot + '，加词返回=' + added +
                '，落盘=' + rawStored + '，重启后还在=' + survived);
            if (shapeAfterBoot !== 'object') { say('  FAIL 数组形态应被换成空字典再启动'); ok = false; }
            if (added !== true) { say('  FAIL 加词应成功'); ok = false; }
            if (!survived) { say('  FAIL 加的词重启后丢了（这就是「刷新就没了」）'); ok = false; }
            if (ex2.vocabWords.value.port.meaning !== 'n. 港口') { say('  FAIL 词的释义没留住'); ok = false; }
        } catch (e) { say('  FAIL 18.2 抛错: ' + e.message); ok = false; }

        // ---- 18.3 词表（decks）数组形态 ----
        try {
            const ex3 = bootWith({ vue_vocab_decks: '[]', vue_vocab_words: '{"port":{"word":"port"}}' });
            let listErr = '';
            let list = null;
            try { list = ex3.getDeckList(); } catch (e) { listErr = e.message; }
            say('  词表数组形态: 启动后形态=' + (Array.isArray(ex3.vocabDecks.value) ? '数组' : '字典') +
                '，词表数=' + (list ? list.length : '抛错:' + listErr));
            if (Array.isArray(ex3.vocabDecks.value)) { say('  FAIL 数组不该被当成词表集合'); ok = false; }
            if (listErr) { say('  FAIL getDeckList 不该抛错'); ok = false; }
        } catch (e) { say('  FAIL 18.3 抛错: ' + e.message); ok = false; }

        // ---- 18.4 settings 数组形态：下标键不许灌进设置 ----
        // 旧行为是 Object.assign(settings, ["a","b"]) -> 设置里多出 0/1 两个键。
        try {
            const ex4 = bootWith({ vue_vocab_settings: '["senior","cet6"]' });
            const s = ex4.vocabSettings.value;
            const keys = Object.keys(s).sort().join(',');
            say('  settings 数组形态: stage=' + s.stage + '，键=[' + keys + ']');
            if (s['0'] !== undefined || s['1'] !== undefined) {
                say('  FAIL 数组下标被灌进了设置'); ok = false;
            }
            if (s.stage !== 'senior' || s.wordsPerDay !== 30) { say('  FAIL 应回落到默认设置'); ok = false; }
            if (keys !== 'lastStudyDate,stage,streak,totalReviews,wordsPerDay') {
                say('  FAIL 设置的键集合不对'); ok = false;
            }
        } catch (e) { say('  FAIL 18.4 抛错: ' + e.message); ok = false; }

        // ---- 18.5 值级脏值：只落到默认，合法值一个都不许动 ----
        try {
            const ex5 = bootWith({ vue_vocab_settings: JSON.stringify({
                stage: 'cet6', wordsPerDay: 'abc', totalReviews: null, streak: 7, lastStudyDate: 123
            }) });
            const s = ex5.vocabSettings.value;
            say('  脏值设置: stage=' + s.stage + ' wordsPerDay=' + s.wordsPerDay +
                ' totalReviews=' + s.totalReviews + ' streak=' + s.streak +
                ' lastStudyDate=' + JSON.stringify(s.lastStudyDate));
            if (s.stage !== 'cet6') { say('  FAIL 合法的 stage 不该被重置（一刀切同样是丢数据）'); ok = false; }
            if (s.wordsPerDay !== 30) { say('  FAIL wordsPerDay 是字符串应落回默认 30'); ok = false; }
            if (s.totalReviews !== 0) { say('  FAIL totalReviews 为 null 应落回默认 0'); ok = false; }
            if (s.streak !== 7) { say('  FAIL streak 是合法数字应原样保住'); ok = false; }
            if (s.lastStudyDate !== null) { say('  FAIL lastStudyDate 是数字应落回 null'); ok = false; }
        } catch (e) { say('  FAIL 18.5 抛错: ' + e.message); ok = false; }

        // ---- 18.6 搜索历史坏 JSON：应用必须还能起来（旧行为是 setup 期抛错 = 整站白屏）----
        try {
            let ex6 = null, threw = '';
            try { ex6 = bootWith({ vue_demo_history: '{坏 JSON' }); } catch (e) { threw = e.message; }
            if (threw) {
                say('  FAIL 历史坏 JSON 让 setup 抛错（真实浏览器里就是整站白屏）: ' + threw); ok = false;
            } else {
                const h = ex6.searchHistory.value;
                const notice = ex6.storageNotice.value;
                say('  历史坏 JSON: 启动成功，历史=' + JSON.stringify(h) +
                    '，提示=' + JSON.stringify(notice.slice(0, 40) + '…'));
                if (!Array.isArray(h) || h.length) { say('  FAIL 坏历史应退化成空数组'); ok = false; }
                if (!notice) { say('  FAIL 静默重置了历史却没提示用户'); ok = false; }
                if (notice.indexOf('搜索历史') < 0) { say('  FAIL 提示里没说清是哪一份数据'); ok = false; }
                if (notice.indexOf('vue_demo_history__bak') < 0) {
                    say('  FAIL 提示里没告诉用户备份在哪'); ok = false;
                }
                if (localStorage.getItem('vue_demo_history__bak') !== '{坏 JSON') {
                    say('  FAIL 坏数据没有备份（等于把用户的东西删了）'); ok = false;
                }
            }

            // 两处同时坏：提示必须**累加**而不是互相覆盖 ——
            // 后一条盖掉前一条，等于把一半事实藏起来（用户以为只有一处有问题）
            const ex6b = bootWith({ vue_demo_history: '{坏', vue_vocab_words: '[]' });
            const both = ex6b.storageNotice.value;
            say('  两处同时坏: ' + JSON.stringify(both));
            if (both.indexOf('搜索历史') < 0 || both.indexOf('单词本') < 0) {
                say('  FAIL 两处都坏却只报了一处（提示被覆盖）'); ok = false;
            }
        } catch (e) { say('  FAIL 18.6 抛错: ' + e.message); ok = false; }

        // ---- 18.7 历史数组里混进非字符串：过滤掉（渲染成 [object Object] 比没有更糟）----
        try {
            const ex7 = bootWith({ vue_demo_history: JSON.stringify(['port', 7, '', '  ', { a: 1 }, 'view']) });
            const h = ex7.searchHistory.value;
            say('  历史清洗: ' + JSON.stringify(h));
            if (h.join(',') !== 'port,view') { say('  FAIL 应只留下非空字符串'); ok = false; }
        } catch (e) { say('  FAIL 18.7 抛错: ' + e.message); ok = false; }

        // ---- 18.8 合法数据照旧读：别把好数据也当坏的清掉 ----
        try {
            const store = {
                vue_vocab_words: JSON.stringify({ port: { word: 'port', meaning: '港口', reviewCount: 2, history: [] } }),
                vue_vocab_decks: JSON.stringify({ d1: { id: 'd1', name: '我的词表', planDays: 10, wordsPerDay: 1, createdAt: '2026-10-01' } }),
                vue_vocab_settings: JSON.stringify({ stage: 'ielts', wordsPerDay: 60, streak: 3, totalReviews: 99, lastStudyDate: '2026-10-15' }),
                vue_demo_history: JSON.stringify(['port', 'view'])
            };
            const ex8 = bootWith(store);
            const w = ex8.vocabWords.value, d = ex8.vocabDecks.value, s = ex8.vocabSettings.value;
            say('  合法数据: 词=' + Object.keys(w).join(',') + ' 词表=' + Object.keys(d).join(',') +
                ' stage=' + s.stage + ' wordsPerDay=' + s.wordsPerDay + ' streak=' + s.streak +
                ' 历史=' + JSON.stringify(ex8.searchHistory.value) + ' 提示=' + JSON.stringify(ex8.storageNotice.value));
            if (!w.port || w.port.meaning !== '港口') { say('  FAIL 合法单词丢了'); ok = false; }
            if (!d.d1 || d.d1.name !== '我的词表') { say('  FAIL 合法词表丢了'); ok = false; }
            if (s.stage !== 'ielts' || s.wordsPerDay !== 60 || s.streak !== 3 || s.totalReviews !== 99) {
                say('  FAIL 合法设置被改动'); ok = false;
            }
            if (s.lastStudyDate !== '2026-10-15') { say('  FAIL 合法日期被改动'); ok = false; }
            if (ex8.searchHistory.value.join(',') !== 'port,view') { say('  FAIL 合法历史丢了'); ok = false; }
            if (ex8.storageNotice.value) { say('  FAIL 数据全好却弹了告警（狼来了会让人忽略真告警）'); ok = false; }
        } catch (e) { say('  FAIL 18.8 抛错: ' + e.message); ok = false; }

        // ---- 18.9 单条记录的脏字段：复习流程必须自愈而不是抛错 ----
        try {
            const ex9 = bootWith({});
            ex9.vocabWords.value = {
                port: { word: 'port', meaning: '港口', reviewCount: '3', history: null, mastered: 'false' }
            };
            let err = '';
            try { ex9.markWordReviewed('port', 'good'); } catch (e) { err = e.message; }
            const w = ex9.vocabWords.value.port;
            say('  脏字段复习: 抛错=' + JSON.stringify(err) + ' reviewCount=' + w.reviewCount +
                ' history是数组=' + Array.isArray(w.history) + ' 条数=' + (w.history || []).length +
                ' mastered=' + w.mastered + ' interval=' + w.interval);
            if (err) { say('  FAIL history 不是数组时复习直接抛错（按钮点了没反应）'); ok = false; }
            if (w.reviewCount !== 4) { say("  FAIL 字符串 '3' 应被当成 3，复习后为 4"); ok = false; }
            if (!Array.isArray(w.history) || w.history.length !== 1) { say('  FAIL 历史没被补成数组并记下这次复习'); ok = false; }
            if (w.mastered !== false) { say("  FAIL 字符串 'false' 被当成了已掌握（不能拿 !! 一刀切）"); ok = false; }
            if (typeof w.interval !== 'number' || !isFinite(w.interval)) { say('  FAIL 间隔该被补成数字'); ok = false; }
        } catch (e) { say('  FAIL 18.9 抛错: ' + e.message); ok = false; }

        // ---- 18.10 写不进去（配额满 / 隐私模式）：不许抛，且必须让人看见 ----
        try {
            const ex10 = bootWith({});
            localStorage.setItem = function() {
                const e = new Error('quota'); e.name = 'QuotaExceededError'; throw e;
            };
            let threw = '';
            let ret = null;
            try { ret = global.writeStoreJson('whatever', { a: 1 }); } catch (e) { threw = e.message; }
            ex10.addToVocabBook('zzz', '', '释义');
            const notice = ex10.storageNotice.value;
            say('  写入失败: 抛错=' + JSON.stringify(threw) + ' 返回=' + ret +
                '，界面提示=' + JSON.stringify(notice.slice(0, 30) + '…'));
            if (threw) { say('  FAIL 存储写满不该把异常抛给调用方'); ok = false; }
            if (ret !== false) { say('  FAIL 写失败应返回 false，不许当成功'); ok = false; }
            if (!notice || notice.indexOf('保存失败') < 0) {
                say('  FAIL 没存住却没有任何提示（用户以为存住了，刷新才发现白学）'); ok = false;
            }
        } catch (e) { say('  FAIL 18.10 抛错: ' + e.message); ok = false; }
        finally {
            localStorage.setItem = realSetItem;
        }

        // ---- 18.11 云端响应的形态：数组不许覆盖本地（第三个入口）----
        // 「外部数据」不只是 localStorage —— 后端返回的形态同样不归前端管。
        // 旧代码是 `vocabWords.value = data.words || {}`：服务端给个 `[]` 就把本地好数据覆盖成数组，
        // 而且云端同步是「服务端为准」，覆盖后连恢复的机会都没有。
        try {
            const ex11 = bootWith({
                vue_vocab_words: JSON.stringify({ port: { word: 'port', meaning: '港口' } })
            });
            localStorage._d['vue_vocab_token'] = 'tk';   // 有 token 才算已登录，syncPull 才会真发请求
            const realFetch = global.fetch;
            let r = null;
            try {
                global.fetch = () => Promise.resolve({
                    ok: true, status: 200,
                    json: () => Promise.resolve({ ok: true, words: [], decks: [], settings: [] })
                });
                r = await ex11.syncPull();
            } finally {
                global.fetch = realFetch;
            }
            const w = ex11.vocabWords.value;
            say('  云端数组形态: 返回=' + r + ' 本地词数=' + Object.keys(w).length +
                ' 形态=' + (Array.isArray(w) ? '数组' : typeof w) +
                ' 消息=' + JSON.stringify(ex11.syncMessage.value));
            if (Array.isArray(w)) { say('  FAIL 云端返回数组，把本地单词本覆盖成了数组'); ok = false; }
            if (!w.port) { say('  FAIL 云端坏数据覆盖了本地数据（应原样保留）'); ok = false; }
            if (r !== false) { say('  FAIL 云端形态不对应算失败'); ok = false; }
            if (!/形态不对/.test(ex11.syncMessage.value)) { say('  FAIL 应说明是形态问题'); ok = false; }
        } catch (e) { say('  FAIL 18.11 抛错: ' + e.message); ok = false; }

        // 故障是否留下了日志痕迹（出问题时得能在控制台查）
        const shapeWarns = warns.filter((w) => w.indexOf('[store]') === 0).length;
        say('  console.warn 的 [store] 记录数 = ' + shapeWarns + '（' + warns.length + ' 条 warn 总计）');
        if (shapeWarns < 5) { say('  FAIL 形态问题应留下日志痕迹，便于排查'); ok = false; }
    } finally {
        // 恢复现场：后续/终端逻辑不该受本节影响
        console.warn = realWarn;
        localStorage.setItem = realSetItem;
        localStorage._d = {};
        global.__EX = ex;
    }
}

// ==================== V11.27：例句挖空 ====================
// 钉的是「**例句不能拿来就出题**」：原始例句里混着多句一坨、不含目标词、古体排印、
// 编者省略号、被缩写词切断的半截句 —— 任何一条漏掉，用户就会遇到无解或看不懂的题。
// 以及一条更硬的：**0 题时不许显示成「测验完成 0/0」**（失败不能伪装成成功）。
async function checkCloze() {
    say('\n=== 19) 例句挖空（V11.27）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    try {
        // ---- 19.1 切句：一整段 / 对白换行 / 缩写词不误切 ----
        const s1 = ex.splitSentences('He was given free rein. Quickly, spirit! Thou shalt ere long be free.');
        const s2 = ex.splitSentences('Antonio: What impossible matter will he make easy next?\nSebastian: I think he will carry this island home in his pocket and give it his son for an app.');
        // 这一条是现场实拍到的真 bug：`St.` 后面跟大写会被当句末，切出「… a tripeman in St.」
        const s3 = ex.splitSentences('George Sims, a tripeman in St. Louis was there. Then he left.');
        say('  切句: 多句=' + s1.length + ' 对白=' + s2.length + ' 含缩写=' + s3.length);
        say('    含缩写 -> ' + JSON.stringify(s3));
        if (s1.length !== 3) { say('  FAIL 一整段应切成 3 句'); ok = false; }
        if (s2.length !== 2) { say('  FAIL 对白应切成 2 句'); ok = false; }
        if (s3.length !== 2) { say('  FAIL St. 被误当句末（会切出半截句）'); ok = false; }
        if (s3[0] && s3[0].indexOf('Louis') < 0) { say('  FAIL 含缩写的句子被截断了'); ok = false; }

        // ---- 19.2 过滤：每条规则各给一个反例（都是库里真实出现过的形态）----
        // 下面这四条是**逐条读真实导出文件时**才发现的（机验全绿也照样漏）：
        // 编者的方括号插入语、被截断的半截引文、诗句换行、以及一句露骨内容。
        const good = 'Sex refers to a person\'s biological status and is typically assigned at birth.';
        const cases = [
            [good, 'biological', true, '正常整句'],
            ['She told me she was, quote, "too hot for you."', 'quote', true, '引号成对（对照组）'],
            ['Port city.', 'port', false, '太短（<15）'],
            ['Music makes me feel happy', 'happy', false, '没有句末标点'],
            ['It was impo\u017f\u017fible that the queen of France should not be deeply affected by a conte\u017ft.',
             'impossible', false, '古体长 s'],
            ['and the water continuing in the caverns[\u2026]caused the emotion or earthquake',
             'emotion', false, '编者省略号'],
            ['Music makes me feel happy.'.padEnd(200, 'x'), 'happy', false, '太长'],
            ['[They] export honour from a man, and make him a return in envy.',
             'export', false, '编者插入语（方括号）'],
            ['"Historians, you think," said Miss Tilney, "are not happy in their flights of fancy.',
             'happy', false, '引号不成对（半截引文）'],
            ['[An eagle] soaring through his wide empire of the air / To weather his broad sails.',
             'weather', false, '诗句换行'],
            ['He examined the genitalia of the insect in careful anatomical detail.',
             'genitalia', false, '露骨内容'],
        ];
        let bad = 0;
        cases.forEach(([s, w, want, label]) => {
            const got = ex.isUsableClozeSentence(s, w);
            if (got !== want) { say('  FAIL 过滤[' + label + '] 应为 ' + want + '，实际 ' + got); ok = false; bad++; }
        });
        say('  过滤逐条: ' + (cases.length - bad) + '/' + cases.length + ' 符合预期');

        // ---- 19.3 整词边界：kaikki 里真的混着不含该词的例句 ----
        const b1 = ex.countWord('This is important.', 'port');
        const b2 = ex.countWord('A port is a place.', 'port');
        const b3 = ex.countWord('Port and port.', 'port');
        say('  整词边界: important->' + b1 + '  单次->' + b2 + '  两次->' + b3);
        if (b1 !== 0) { say('  FAIL port 不该匹配 important'); ok = false; }
        if (b2 !== 1 || b3 !== 2) { say('  FAIL 整词计数不对'); ok = false; }
        const notContain = 'He draws eclectically on studies of baboons and the fossil record.';
        if (ex.isUsableClozeSentence(notContain, 'biological')) {
            say('  FAIL 不含该词的句子不该通过（这就是无解的题）'); ok = false;
        }
        // 屈折形式（quotes vs quote）也要拒 —— 否则答案是 quote、句子里却是 quotes，用户必错
        if (ex.isUsableClozeSentence('She loved reading quotes of famous people.', 'quote')) {
            say('  FAIL 屈折形式不该通过（答案会对不上句子里的词）'); ok = false;
        }

        // ---- 19.4 择优必须确定性 ----
        const pool = [
            'He draws eclectically on studies of baboons and the fossil record.',
            'Sex refers to a person\'s biological status and is typically assigned at birth.',
            'Transgender rights advocates argue that strict definitions can miss biological nuances.',
        ];
        const p1 = ex.pickClozeSentence(pool, 'biological');
        const p2 = ex.pickClozeSentence(pool, 'biological');
        say('  择优: ' + JSON.stringify(p1));
        if (!p1 || p1 !== p2) { say('  FAIL 择优结果不稳定'); ok = false; }
        if (!ex.isUsableClozeSentence(p1, 'biological')) { say('  FAIL 选中的句子自己不合格'); ok = false; }
        if (ex.pickClozeSentence(['nothing here at all.'], 'port') !== '') {
            say('  FAIL 没有可用句时应返回空串'); ok = false;
        }

        // ---- 19.5 造题面 ----
        const item = ex.buildClozeItem('happy', 'Music makes me feel happy, and happy songs help.');
        say('  题面 parts=' + JSON.stringify(item.parts) + '  空=' + item.blankCount + ' 提示=' + item.hint);
        if (!item || item.blankCount !== 2) { say('  FAIL 句中两处该词都要挖掉'); ok = false; }
        const texts = item.parts.filter(p => !p.blank).map(p => p.t).join('');
        if (texts !== 'Music makes me feel , and  songs help.') {
            say('  FAIL 挖空后句子被改动（少了空格或标点）: ' + JSON.stringify(texts)); ok = false;
        }
        if (item.hint !== 'h\u00b7\u00b7\u00b7\u00b7') { say('  FAIL 提示格式不对: ' + item.hint); ok = false; }
        if (ex.buildClozeItem('port', 'This sentence has no such word.') !== null) {
            say('  FAIL 句里没有该词时应返回 null（不许造无解的空题）'); ok = false;
        }

        // ---- 19.6 判卷容错 ----
        const marks = [
            ['happy', 'happy', true], ['  Happy ', 'happy', true], ['happy.', 'happy', true],
            ['happpy', 'happy', false], ['', 'happy', false], ['don\u2019t', "don't", true],
        ];
        let mbad = 0;
        marks.forEach(([a, b, want]) => {
            if (ex.clozeAnswerMatches(a, b) !== want) {
                say('  FAIL 判卷 ' + JSON.stringify(a) + ' vs ' + JSON.stringify(b)); ok = false; mbad++;
            }
        });
        say('  判卷: ' + (marks.length - mbad) + '/' + marks.length + ' 符合预期');

        // ==================== 端到端：造假后端，走完整出题流程 ====================
        const realFetch = global.fetch;
        const FAIL_WORDS = ['broken'];
        const EXAMPLES = {
            port: ['A port is a place where ships dock and cargo is loaded.'],
            happy: ['Music makes me feel happy.', 'Happy is that people that is in such a case: yea, happy is that people.'],
            quote: ['She loved reading quotes of famous people.'],          // 屈折 -> 拒
            nonsense: ['He draws eclectically on studies of baboons.'],     // 不含该词 -> 拒
            archaic: ['It was impo\u017f\u017fible that the queen of France should not be deeply affected.'],
        };
        global.fetch = (url) => {
            const m = String(url).match(/\/api\/word\/([^\/?]+)/);
            const w = m ? decodeURIComponent(m[1]) : '';
            if (FAIL_WORDS.indexOf(w) >= 0) return Promise.reject(new Error('模拟后端 500'));
            const exs = EXAMPLES[w] || [];
            return Promise.resolve({
                ok: true, status: 200,
                json: () => Promise.resolve({ word: w, metadata: { merged: { examples: exs } } })
            });
        };

        const todayStr = ex.getTodayStr ? ex.getTodayStr() : isoLocal(new Date());
        const mkWord = (word, meaning) => ({
            word: word, phonetic: '/' + word + '/', meaning: meaning,
            addedDate: todayStr, reviewCount: 0, nextReviewDate: todayStr,
            lastReviewDate: null, mastered: false, history: [], deckId: ''
        });
        const realWords = ex.vocabWords.value;
        const realDeck = ex.activeDeckId.value;
        ex.vocabWords.value = {
            port: mkWord('port', 'n. 港口'),
            happy: mkWord('happy', 'adj. 快乐的'),
            quote: mkWord('quote', 'v. 引用'),
            nonsense: mkWord('nonsense', 'n. 胡说'),
            archaic: mkWord('archaic', 'adj. 古体的'),
            broken: mkWord('broken', 'adj. 坏的'),
        };
        ex.activeDeckId.value = '';

        // ---- 19.7 出题：可用/跳过/失败三种结果必须分开 ----
        ex.resetClozeCache();
        const n = await ex.startClozeQuiz();
        const got = ex.quizQuestions.value.map(q => q.word).sort();
        const skipped = ex.clozeSkipped.value.slice().sort();
        say('  出题: ' + n + ' 题 = ' + JSON.stringify(got));
        say('    跳过=' + JSON.stringify(skipped) + '  提示=' + JSON.stringify(ex.clozeMsg.value));
        if (n !== 2) { say('  FAIL 应出 2 题（port / happy）'); ok = false; }
        if (got.join(',') !== 'happy,port') { say('  FAIL 出题的词不对'); ok = false; }
        if (skipped.join(',') !== 'archaic,nonsense,quote') { say('  FAIL 跳过名单不对'); ok = false; }
        // 查询失败的词必须与「查到了但没例句」分开 —— 混在一起会让用户以为是自己词表的问题
        if (ex.clozeMsg.value.indexOf('查询失败 1 个') < 0) {
            say('  FAIL 查询失败应与「跳过」分开上报: ' + ex.clozeMsg.value); ok = false;
        }
        const q0 = ex.currentQuestion();
        if (!q0 || q0.mode !== 'cloze' || !Array.isArray(q0.parts) || !q0.answer) {
            say('  FAIL 挖空题结构不对'); ok = false;
        }
        if (!q0.parts.some(p => p.blank)) { say('  FAIL 题面里没有空格'); ok = false; }
        if (!/_____/.test(ex.clozeBlankText)) { say('  FAIL 空格占位符异常'); ok = false; }
        if (ex.clozeLoading.value) { say('  FAIL 出题完成后加载态应关闭'); ok = false; }
        if (!ex.quizStartedAt.value) { say('  FAIL 计时应在第一题出现时开始（不能把取句等待算进用时）'); ok = false; }

        // ---- 19.8 答题：结果进 SM-2 统计 ----
        ex.submitAnswer(q0.answer);
        ex.nextQuestion();
        const q1 = ex.currentQuestion();
        ex.submitAnswer('__definitely_wrong__');
        const st = ex.getQuizStats();
        say('  答题: 总题=' + st.total + ' 正确=' + st.correct + ' 错题=' + JSON.stringify(st.wrong));
        if (st.total !== 2 || st.correct !== 1 || st.wrong.length !== 1) {
            say('  FAIL 挖空答题未正确计入统计'); ok = false;
        }
        if (st.wrong[0] !== q1.word) { say('  FAIL 错题记录的不是刚答错的那个词'); ok = false; }
        // 答对拉长间隔：被答对的词 reviewCount 应该涨了
        const answeredOk = (q0.word === realWords.port || q0.word === realWords.happy) ? q0.word : null;
        const okRec = answeredOk ? ex.vocabWords.value[answeredOk] : null;
        if (okRec && !(okRec.reviewCount > 0)) {
            say('  FAIL 答对后没有反馈给间隔算法'); ok = false;
        }

        // ---- 19.10 导出：有题才产文件 ----
        const realCreateElement = document.createElement;
        const realBlob = global.Blob;
        const realCreateObjectURL = URL.createObjectURL;
        const realRevokeObjectURL = URL.revokeObjectURL;
        const downloads = [], blobs = [];
        document.createElement = (tag) => {
            const el2 = el();
            if (tag === 'a') el2.click = () => downloads.push({ name: el2.download });
            return el2;
        };
        global.Blob = function (parts, opts) { blobs.push({ parts: parts, type: opts && opts.type }); };
        URL.createObjectURL = () => 'blob:stub';
        URL.revokeObjectURL = noop;
        try {
            // 先验空导出：没有挖空题时**不许产文件**（失败不能伪装成成功）
            const keepItems = ex.clozeItems.value;
            ex.clozeItems.value = [];
            ex.ankiExportErr.value = false;
            const okEmpty = ex.exportClozeAnki();
            const dEmpty = downloads.length;
            ex.clozeItems.value = keepItems;
            say('  空导出: 返回=' + okEmpty + ' 下载数=' + dEmpty +
                ' 提示=' + JSON.stringify(ex.ankiExportMsg.value.slice(0, 18) + '…'));
            if (okEmpty !== false) { say('  FAIL 没有挖空题时导出应返回 false'); ok = false; }
            if (dEmpty !== 0) { say('  FAIL 没有挖空题时不该产文件'); ok = false; }
            if (!ex.ankiExportErr.value) { say('  FAIL 空导出应置失败态（界面才会变红）'); ok = false; }

            const okExport = ex.exportClozeAnki();
            const content = blobs.length ? String(blobs[blobs.length - 1].parts[0]) : '';
            say('  导出: 返回=' + okExport + ' 文件=' + JSON.stringify(downloads.map(d => d.name)) +
                ' 字节=' + content.length);
            if (!okExport || downloads.length !== 1) { say('  FAIL 有题时应导出 1 个文件'); ok = false; }
            if (content.indexOf('#notetype:Cloze') < 0) { say('  FAIL 挖空卡缺 #notetype:Cloze'); ok = false; }
            const headerLines = content.split('\n').filter(l => l.charAt(0) === '#');
            if (headerLines[0].indexOf('#separator') !== 0) {
                say('  FAIL #separator 必须排在第一位（Anki 按它拆 #columns）'); ok = false;
            }
            if (headerLines.indexOf('#columns:Text') < 0) { say('  FAIL 挖空卡应为单列 Text'); ok = false; }
            if (!/\{\{c1::[a-z]+\}\}/.test(content)) { say('  FAIL 正文缺少 {{c1::…}} 标记'); ok = false; }
            if ((content.match(/^#/gm) || []).length < 4) { say('  FAIL 文件头不全'); ok = false; }
            // 格式层自己也要拦空内容：只有表头的文件导进 Anki 会变成「0 张卡」，
            // 用户白跑一趟还以为导成功了。这里与调用方的拦截是**两道独立的防线**。
            const emptyTsv = ex.buildAnkiClozeTsv([{ word: 'x' }]);
            say('  空内容 TSV = ' + JSON.stringify(emptyTsv));
            if (emptyTsv !== '') { say('  FAIL 无内容的挖空卡不该产出只有表头的文件'); ok = false; }

            // ---- 19.11 挖空卡不能被当词表导入 ----
            const reason = ex.clozeRejectReason(content);
            const doc = ex.parseVocabText(content);
            say('  挖空卡导入守卫: 拒绝理由=' + JSON.stringify(reason.slice(0, 24) + '…') +
                ' meta.isCloze=' + doc.meta.isCloze + ' rows=' + doc.rows.length);
            if (!reason) { say('  FAIL 挖空卡应给拒绝理由'); ok = false; }
            if (!doc.meta.isCloze) { say('  FAIL 没识别成挖空卡'); ok = false; }
            if (doc.rows.length) { say('  FAIL 挖空卡不该解析出任何词（否则会导进垃圾）'); ok = false; }
            const before = Object.keys(ex.vocabWords.value).length;
            ex.importBlockedReason.value = '';
            const nImp = ex.importWordsFromText(content, '');
            const after = Object.keys(ex.vocabWords.value).length;
            say('    实际导入: 返回=' + nImp + ' 词数 ' + before + '->' + after +
                ' 拦截原因=' + JSON.stringify(ex.importBlockedReason.value.slice(0, 20) + '…'));
            if (nImp !== 0 || after !== before) { say('  FAIL 挖空卡导进了词表'); ok = false; }
            if (!ex.importBlockedReason.value) { say('  FAIL 拦截了却没给原因'); ok = false; }
        } finally {
            document.createElement = realCreateElement;
            global.Blob = realBlob;
            URL.createObjectURL = realCreateObjectURL;
            URL.revokeObjectURL = realRevokeObjectURL;
        }

        // ---- 19.9 全无可用例句：必须说清原因，绝不显示成「测验完成 0/0」----
        ex.vocabWords.value = {
            nonsense: mkWord('nonsense', 'n. 胡说'),
            quote: mkWord('quote', 'v. 引用'),
        };
        ex.resetClozeCache();
        const n0 = await ex.startClozeQuiz();
        say('  空结果: 题数=' + n0 + ' quizActive=' + ex.quizActive.value +
            ' quizFinished=' + ex.quizFinished.value);
        say('    原因=' + JSON.stringify(ex.clozeMsg.value.slice(0, 46) + '…'));
        if (n0 !== 0) { say('  FAIL 应出 0 题'); ok = false; }
        if (ex.quizFinished.value) {
            say('  FAIL 0 题却被标记为「已完成」—— 那就是把失败伪装成成功'); ok = false;
        }
        if (!ex.quizActive.value) { say('  FAIL 应留在面板里给用户一个说法'); ok = false; }
        if (!ex.clozeMsg.value || !ex.clozeErr.value) { say('  FAIL 空结果必须给出可读原因并置失败态'); ok = false; }
        if (ex.clozeMsg.value.indexOf('例句') < 0) { say('  FAIL 原因里该提「例句」而不是含糊其辞'); ok = false; }
        // 一个词都没有时，不能去发请求（也不能报成「例句不够」）
        ex.vocabWords.value = {};
        ex.resetClozeCache();
        const nEmpty = await ex.startClozeQuiz();
        say('  无词可测: 题数=' + nEmpty + ' 原因=' + JSON.stringify(ex.clozeMsg.value.slice(0, 24) + '…'));
        if (nEmpty !== 0) { say('  FAIL 词表为空时应出 0 题'); ok = false; }
        if (ex.clozeMsg.value.indexOf('例句') >= 0) {
            say('  FAIL 词表空时应说「还没有单词」，不该说成例句不够'); ok = false;
        }

        // 恢复现场
        ex.vocabWords.value = realWords;
        ex.activeDeckId.value = realDeck;
        ex.resetClozeCache();
        global.fetch = realFetch;
    } catch (e) {
        say('  FAIL 19 抛错: ' + e.message + '\n' + (e.stack || ''));
        ok = false;
    }
}

// ==================== V11.31：图谱样式表合法性守卫 ====================
// 为什么要单开这一节 —— 它是一个「机验照不出的坑」的实例：
//   cytoscape 对**非法属性名**只在真正解析时打一条 console 警告；对**非法选择器**更糟，
//   **静默降级**：`node:hover` 被砍成 `node`、命中**全部**元素，把排在它前面的规则全盖掉。
//   两类都不抛异常，而本回归用的是 cytoscape 桩、**从不解析样式表** —— 19 节全绿也看不见。
//   事实：`graph-module.js` 就带着 `node:hover` / `edge:hover` 与无效的 `tooltip`、`cursor`
//   属性跑了几个版本，「边默认淡化」和「点节点→其他边淡化」两个设计从未生效过。
// 白名单**不许手抄**：
//   python tests/extract_cy_style_whitelist.py frontend/vue_latest/vendor/cytoscape.min.js
//   （V11.80 起 bundle 就在仓库里，别再 curl ——「白名单依据的那份库」必须是
//    「页面真正加载的那份库」。两边版本不一致由 tests/check_offline_assets.py §7 钉住。）
const CY_LIB_VERSION = '3.28.1';
const CY_STYLE_PROPS = [
    'label', 'text-rotation', 'text-margin-x', 'text-margin-y', 'source-label',
    'source-text-rotation', 'source-text-margin-x', 'source-text-margin-y',
    'source-text-offset', 'target-label', 'target-text-rotation',
    'target-text-margin-x', 'target-text-margin-y', 'target-text-offset',
    'font-family', 'font-style', 'font-weight', 'font-size', 'text-transform',
    'text-wrap', 'text-overflow-wrap', 'text-max-width', 'text-outline-width',
    'line-height', 'text-valign', 'text-halign', 'color', 'text-outline-color',
    'text-outline-opacity', 'text-background-color', 'text-background-opacity',
    'text-background-padding', 'text-border-opacity', 'text-border-color',
    'text-border-width', 'text-border-style', 'text-background-shape',
    'text-justification', 'events', 'text-events', 'display', 'visibility', 'opacity',
    'text-opacity', 'min-zoomed-font-size', 'z-compound-depth', 'z-index-compare',
    'z-index', 'overlay-padding', 'overlay-color', 'overlay-opacity', 'overlay-shape',
    'underlay-padding', 'underlay-color', 'underlay-opacity', 'underlay-shape',
    'transition-property', 'transition-duration', 'transition-delay',
    'transition-timing-function', 'height', 'width', 'shape', 'shape-polygon-points',
    'background-color', 'background-fill', 'background-opacity', 'background-blacken',
    'background-gradient-stop-colors', 'background-gradient-stop-positions',
    'background-gradient-direction', 'padding', 'padding-relative-to',
    'bounds-expansion', 'border-color', 'border-opacity', 'border-width',
    'border-style', 'outline-color', 'outline-opacity', 'outline-width',
    'outline-style', 'outline-offset', 'background-image',
    'background-image-crossorigin', 'background-image-opacity',
    'background-image-containment', 'background-image-smoothing',
    'background-position-x', 'background-position-y', 'background-width-relative-to',
    'background-height-relative-to', 'background-repeat', 'background-fit',
    'background-clip', 'background-width', 'background-height', 'background-offset-x',
    'background-offset-y', 'position', 'compound-sizing-wrt-labels', 'min-width',
    'min-width-bias-left', 'min-width-bias-right', 'min-height', 'min-height-bias-top',
    'min-height-bias-bottom', 'line-style', 'line-color', 'line-fill', 'line-cap',
    'line-opacity', 'line-dash-pattern', 'line-dash-offset',
    'line-gradient-stop-colors', 'line-gradient-stop-positions', 'curve-style',
    'haystack-radius', 'source-endpoint', 'target-endpoint', 'control-point-step-size',
    'control-point-distances', 'control-point-weights', 'segment-distances',
    'segment-weights', 'taxi-turn', 'taxi-turn-min-distance', 'taxi-direction',
    'edge-distances', 'arrow-scale', 'loop-direction', 'loop-sweep',
    'source-distance-from-node', 'target-distance-from-node', 'ghost',
    'ghost-offset-x', 'ghost-offset-y', 'ghost-opacity', 'selection-box-color',
    'selection-box-opacity', 'selection-box-border-color',
    'selection-box-border-width', 'active-bg-color', 'active-bg-opacity',
    'active-bg-size', 'outside-texture-bg-color', 'outside-texture-bg-opacity',
    'pie-size', 'arrow-shape', 'arrow-color', 'arrow-fill', 'arrow-width'
];

// 箭头属性是 cytoscape 用 arrowPrefixes × arrow-* 循环拼出来的名字，
// 静态正则抓不到 `target-arrow-color` 这种，所以单独补一列。
const CY_STYLE_ARROWS = [
    'source-arrow-shape', 'source-arrow-color', 'source-arrow-fill',
    'source-arrow-width', 'mid-source-arrow-shape', 'mid-source-arrow-color',
    'mid-source-arrow-fill', 'mid-source-arrow-width', 'target-arrow-shape',
    'target-arrow-color', 'target-arrow-fill', 'target-arrow-width',
    'mid-target-arrow-shape', 'mid-target-arrow-color', 'mid-target-arrow-fill',
    'mid-target-arrow-width'
];

const CY_STYLE_ALIASES = [
    'content', 'control-point-distance', 'control-point-weight', 'edge-text-rotation',
    'padding-left', 'padding-right', 'padding-top', 'padding-bottom'
];

const CY_PSEUDO_CLASSES = [
    ':active', ':animated', ':backgrounding', ':child', ':childless', ':compound',
    ':free', ':grabbable', ':grabbed', ':hidden', ':inactive', ':inside', ':locked',
    ':loop', ':nonbackgrounding', ':nonorphan', ':orphan', ':parent', ':removed',
    ':selectable', ':selected', ':simple', ':transparent', ':unanimated',
    ':ungrabbable', ':unlocked', ':unselectable', ':unselected', ':visible'
];
const CY_ALLOWED_PROPS = CY_STYLE_PROPS.concat(CY_STYLE_ARROWS, CY_STYLE_ALIASES);

// 把一套规则过一遍，返回两类问题（拿样例跑一遍即可自测这条守卫还有没有牙）
const cyStyleProblems = (ss) => {
    const badProp = [], badPseudo = [], broken = [];
    ss.forEach((r, i) => {
        const tag = '#' + i + ' `' + r.selector + '`';
        if (!r || typeof r.selector !== 'string' || !r.selector.trim() || !r.style) {
            broken.push(tag + ' → 选择器为空或缺 style');
            return;
        }
        Object.keys(r.style).forEach((k) => {
            if (CY_ALLOWED_PROPS.indexOf(k) < 0) badProp.push(tag + ' → `' + k + '`');
        });
        (String(r.selector).match(/:[a-z][a-z-]*/g) || []).forEach((p) => {
            if (CY_PSEUDO_CLASSES.indexOf(p) < 0) badPseudo.push(tag + ' → `' + p + '`');
        });
    });
    return { badProp: badProp, badPseudo: badPseudo, broken: broken };
};

function checkCyStyleSheet() {
    say('\n=== 20) 图谱样式表合法性（V11.31：属性名 + 伪类白名单）===');

    // 20.1 版本核对：版本一升白名单就可能过期 —— 必须报错提醒重新提取，
    //      不能拿着旧名单继续放行（「假装还在校验」比不校验更糟）。
    // V11.80：版本来源从「index.html 里的 CDN URL」改成 vendor/MANIFEST.json ——
    //      页面现在加载的是仓库里的固定副本，那份 URL 里已经没有版本号了。
    //      ⚠️ 解析不到时**不许跳过**这条断言：宁可红，也不能拿着来路不明的白名单放行。
    let ver = null;
    try {
        const man = JSON.parse(fs.readFileSync(path.join(
            __dirname, '..', 'frontend', 'vue_latest', 'vendor', 'MANIFEST.json'), 'utf8'));
        const entry = (man.files || []).filter((f) => /cytoscape\.min\.js$/.test(f.path || ''))[0];
        ver = entry ? String(entry.version) : null;
    } catch (e) {
        ver = null;
    }
    if (ver !== CY_LIB_VERSION) {
        say('  FAIL 白名单是按 cytoscape@' + CY_LIB_VERSION + ' 提取的，vendor/MANIFEST.json 登记的是 '
            + (ver || '（解析不到）')
            + ' —— 跑 tests/extract_cy_style_whitelist.py frontend/vue_latest/vendor/cytoscape.min.js 重新提取并更新本节常量');
        ok = false;
    } else {
        say('  OK   vendor/ 里那份 cytoscape@' + ver + ' 与白名单提取版本一致');
    }

    // 20.2 必须真的抓到东西 —— 抓不到说明这条守卫在空转
    if (!cyStyleCaptured || !cyStyleCaptured.length) {
        say('  FAIL 没抓到样式表（initGraph 没跑？还是 cytoscape() 的入参改了写法）—— 抓不到等于没校验');
        ok = false;
        return;
    }
    say('  OK   抓到真实传给 cytoscape() 的样式表：' + cyStyleCaptured.length + ' 条规则');

    // 20.3 逐条校验
    const p = cyStyleProblems(cyStyleCaptured);
    p.broken.forEach((s) => { say('  FAIL 规则形态不对 ' + s); ok = false; });
    p.badProp.forEach((s) => {
        say('  FAIL 非法样式属性（cytoscape 不认，会被丢弃或告警） ' + s); ok = false;
    });
    p.badPseudo.forEach((s) => {
        say('  FAIL 非法伪类选择器（cytoscape 会**静默降级**成类型选择器） ' + s); ok = false;
    });
    if (!p.badProp.length && !p.badPseudo.length && !p.broken.length) {
        say('  OK   ' + cyStyleCaptured.length + ' 条规则的属性名与选择器全部合法');
    }

    // 20.4 反向约束：守卫得真有牙 —— 拿一段已知含错的例子过一遍，必须报出来。
    //      （否则把白名单改成通配符，这一节照样全绿。）
    const sample = [{ selector: 'node:hover', style: { tooltip: () => '', width: 3 } }];
    const q = cyStyleProblems(sample);
    if (q.badProp.length !== 1 || q.badProp[0].indexOf('tooltip') < 0) {
        say('  FAIL 样例里的非法属性 tooltip 没被拦下（守卫失灵）'); ok = false;
    }
    if (q.badPseudo.length !== 1 || q.badPseudo[0].indexOf(':hover') < 0) {
        say('  FAIL 样例里的非法伪类 :hover 没被拦下（守卫失灵）'); ok = false;
    }
    if (ok) { say('  OK   反向约束：非法属性 / 伪类样例都被拦下'); }
}

// ==== 21) 反义无效条目的隐藏与告知（V11.33）====================
// 反义里有一类条目根本不是词形（Wiki 模板/义项注解泄漏，如 `antonym(s) of`、
// `by choice`）。它们不该出现在关系词里，但**不许静默消失** ——
// 隐藏了多少条要能读到（hiddenRelationCount），界面会显示出来。
//
// 这里的反向约束很关键：只证明「无效条目被藏了」不够，还要证明
// 「正常条目没被一起藏掉」、以及「隐藏是由 sub_category 驱动的」。
function checkAntonymTaxonomy() {
    say('\n=== 21) 反义无效条目的隐藏与告知（V11.33）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    // 21.0 名单本身必须在（只在 constants.js 一份）
    if (typeof global.HIDDEN_RELATION_SUB_CATEGORIES === 'undefined') {
        say('  FAIL constants.js 没有导出 HIDDEN_RELATION_SUB_CATEGORIES（app.js 会整段失效）');
        ok = false;
    } else if (!global.HIDDEN_RELATION_SUB_CATEGORIES.length) {
        say('  FAIL HIDDEN_RELATION_SUB_CATEGORIES 是空名单 —— 这一节会退化成什么都没测');
        ok = false;
    } else {
        say('  OK   隐藏名单来自 constants.js：' + JSON.stringify(global.HIDDEN_RELATION_SUB_CATEGORIES));
    }

    const seed = (bySub) => {
        const subs = {};
        bySub.forEach(function (pair) {
            const sub = pair[0], targets = pair[1];
            if (!subs[sub]) subs[sub] = {};
            subs[sub]['专类'] = targets.map(function (t) {
                return { target: t, relation_type: 'antonym', sources: ['kaikki'], refs: [] };
            });
        });
        return { word: 'absolute', relations_by_source: { kaikki: { '语义关系': subs } } };
    };

    // 21.1 正常 + 无效混在一起：无效的藏、正常的留
    ex.wordInfo.value = seed([
        ['反义关系', ['relative', 'finite']],
        ['反义关系·无效条目', ['antonym(s) of', 'by choice']]
    ]);
    const items = ex.relationItems.value;
    // ⚠️ computed 桩把异常吞成 null。若 HIDDEN_RELATION_SUB_CATEGORIES 没定义，
    //    relationItems 会静默变 null —— 这里必须显式拦住，否则后面全是假绿。
    if (!Array.isArray(items)) {
        say('  FAIL relationItems 求值为 null（computed 抛错被吞了，多半是常量未定义）');
        ok = false; return;
    }
    const visible = ex.filteredRelationItems.value;
    const hiddenN = ex.hiddenRelationCount.value;
    const total = ex.relationsCount.value;
    const tree = ex.relationsByCategory.value;

    if (items.length !== 4) { say('  FAIL 扁平项应为 4 条，实际 ' + items.length); ok = false; }
    if (hiddenN !== 2) { say('  FAIL hiddenRelationCount 应为 2，实际 ' + hiddenN); ok = false; }
    if (total !== 2) { say('  FAIL relationsCount 应为 2（已扣除隐藏），实际 ' + total); ok = false; }
    if (visible.length !== 2) { say('  FAIL 可见项应为 2 条，实际 ' + visible.length); ok = false; }

    const names = visible.map(function (v) { return v.target; }).join(',');
    if (names !== 'relative,finite') {
        say('  FAIL 留下的应该是 relative,finite，实际 ' + names); ok = false;
    }
    if (visible.some(function (v) { return v.hidden; })) {
        say('  FAIL 可见列表里还混着 hidden 项'); ok = false;
    }
    // 树视图（用户真正看到的那一层）不能有「无效条目」这一组
    const subKeys = (tree['语义关系'] && tree['语义关系']._sub) || {};
    if (Object.keys(subKeys).indexOf('反义关系·无效条目') !== -1) {
        say('  FAIL 关系树里仍然出现了「反义关系·无效条目」分组'); ok = false;
    }
    if (!subKeys['反义关系']) {
        say('  FAIL 正常的那一组被一起弄没了（反向约束）'); ok = false;
    }
    if (ok) {
        say('  OK   无效条目被隐藏（2 条）、正常条目保留（2 条），树里无该分组');
    }

    // 21.2 反向约束：同样的两个「怪」目标，只要子类改成正常值就必须**看得见**
    //      —— 证明隐藏是由 sub_category 驱动的，不是「反正就少两条」。
    ex.wordInfo.value = seed([['反义关系', ['antonym(s) of', 'by choice']]]);
    const v2 = ex.filteredRelationItems.value;
    const h2 = ex.hiddenRelationCount.value;
    if (h2 !== 0 || !Array.isArray(v2) || v2.length !== 2) {
        say('  FAIL 子类改成正常后仍被隐藏（hidden=' + h2 + '，可见='
            + (Array.isArray(v2) ? v2.length : 'null') + '）'); ok = false;
    } else {
        say('  OK   反向约束：子类为「反义关系」时，同样的目标全部可见');
    }

    // 21.3 兜底路径（接口没给分类槽、退回 relations_flat）不许被误判为隐藏
    ex.wordInfo.value = { word: 'x', relations_flat: { antonym: ['a', 'b'] } };
    const v3 = ex.filteredRelationItems.value;
    const h3 = ex.hiddenRelationCount.value;
    if (h3 !== 0 || !Array.isArray(v3) || v3.length !== 2) {
        say('  FAIL relations_flat 兜底路径被误隐藏（hidden=' + h3 + '）'); ok = false;
    } else {
        say('  OK   兜底路径（无分类槽）不被隐藏');
    }

    ex.wordInfo.value = null;
}

// V11.34：多义 / 同形异义 —— 释义按「条目」拆分，前 5 条不再被第一个条目独占
async function checkPolysemyGroups() {
    say('\n=== 22) 释义按条目分组（多义 / 同形异义，V11.34）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    // 造释义：text 里带序号，方便断言「展开后补翻的是哪一条」
    const mkDefs = (n, pos) => {
        const out = [];
        for (let i = 0; i < n; i++) out.push({ pos: pos, text: pos + ' sense ' + (i + 1) });
        return out;
    };
    const wrap = (dlist, entries) => ({
        word: 'x',
        metadata: { merged: { definitions: dlist, pos_list: [] }, entries: entries }
    });
    const idxsOf = (visibleGroups) => {
        const out = [];
        visibleGroups.forEach((g) => g.items.forEach((it) => out.push(it.index)));
        return out;
    };

    // ---- 22.1 三个条目（名词 3 + 动词 2 + wordnet 名词 1）：按条目拆开 ----
    const d3 = mkDefs(3, 'noun').concat(mkDefs(2, 'verb')).concat(mkDefs(1, 'noun'));
    ex.wordInfo.value = wrap(d3, [
        { source: 'kaikki', pos: ['noun'], pos_labels: ['名词'], pos_rank: 0, def_indices: [0, 1, 2] },
        { source: 'kaikki', pos: ['verb'], pos_labels: ['动词'], pos_rank: 1, def_indices: [3, 4] },
        { source: 'wordnet', pos: ['noun'], pos_labels: ['名词'], pos_rank: 0, def_indices: [5] }
    ]);
    const gs = ex.definitionGroups.value;
    // ⚠️ computed 桩把异常吞成 null —— 必须显式拦，否则后面全是假绿
    if (!Array.isArray(gs)) {
        say('  FAIL definitionGroups 求值为 null（computed 抛错被吞了）'); ok = false; return;
    }
    if (gs.length !== 3) { say('  FAIL 应拆成 3 组，实际 ' + gs.length); ok = false; }
    // 同名组必须带序号，否则三组「名词」用户分不清
    const labels = gs.map((g) => g.label).join(',');
    if (labels !== '名词①,名词②,动词') {
        say('  FAIL 组标签/顺序不对（应为 名词①,名词②,动词）：' + labels); ok = false;
    }
    // 分区不变量：所有组的条目加起来正好覆盖全部释义，不多不少
    const allIdx = [];
    gs.forEach((g) => g.items.forEach((it) => allIdx.push(it.index)));
    const uniq = allIdx.slice().sort((a, b) => a - b).join(',');
    if (uniq !== '0,1,2,3,4,5') {
        say('  FAIL 分组没有正好覆盖 0..5（实际 ' + uniq + '）—— 有释义被漏掉或被印两遍'); ok = false;
    }

    // ---- 22.2 默认只露 2 组、每组 2 条，其余一律报数 ----
    const vg = ex.visibleDefinitionGroups.value;
    if (ex.hasMultipleDefinitionGroups.value !== true) {
        say('  FAIL hasMultipleDefinitionGroups 应为 true'); ok = false;
    }
    if (vg.length !== 2) { say('  FAIL 默认应露 2 组，实际 ' + vg.length); ok = false; }
    const hidGroups = ex.hiddenDefinitionGroupsCount.value;
    const hidSenses = ex.hiddenDefinitionGroupsSenses.value;
    if (hidGroups !== 1 || hidSenses !== 2) {
        say('  FAIL 应报「还有 1 组（2 条）」，实际 ' + hidGroups + ' 组 / ' + hidSenses + ' 条'); ok = false;
    }
    if (idxsOf(vg).join(',') !== '0,1,5') {
        say('  FAIL 默认可见下标应为 0,1,5（第二组只有 1 条），实际 ' + idxsOf(vg).join(',')); ok = false;
    }
    if (!ok) {
        say('  （上面失败时后面的断言仍会跑，便于一次定位）');
    } else {
        say('  OK   3 个条目 → 3 组（名词①/名词②/动词）；默认露 2 组 × 2 条，报「还有 1 组（2 条）」');
    }

    // ---- 22.3 展开单组：该组隐藏数归零 ----
    ex.toggleDefinitionGroup('e0');
    const g0 = ex.visibleDefinitionGroups.value[0];
    if (!g0 || g0.hidden !== 0 || g0.items.length !== 3) {
        say('  FAIL 展开第一组后应为 3 条 / 隐藏 0，实际 '
            + (g0 ? g0.items.length + ' 条 / 隐藏 ' + g0.hidden : 'null')); ok = false;
    }
    ex.toggleDefinitionGroup('e0');
    if (ex.visibleDefinitionGroups.value[0].items.length !== 2) {
        say('  FAIL 收起第一组后应回到 2 条'); ok = false;
    } else {
        say('  OK   单组展开/收起：3 条 ↔ 2 条，隐藏数跟着变');
    }

    // ---- 22.4 展开全部组：报数归零；再点复原 ----
    ex.toggleAllDefinitionGroups();
    if (ex.hiddenDefinitionGroupsCount.value !== 0
        || ex.visibleDefinitionGroups.value.length !== 3) {
        say('  FAIL 展开全部后应 3 组全露且不报数，实际 '
            + ex.visibleDefinitionGroups.value.length + ' 组 / 报数 '
            + ex.hiddenDefinitionGroupsCount.value); ok = false;
    }
    ex.toggleAllDefinitionGroups();
    if (ex.visibleDefinitionGroups.value.length !== 2) {
        say('  FAIL 收起后应回到 2 组'); ok = false;
    } else {
        say('  OK   展开全部/收起全部：3 组 ↔ 2 组，报数归零再回来');
    }

    // ---- 22.5 单组词：不加组标题，仍是老口径 5 条 ----
    const d12 = mkDefs(12, 'noun');
    ex.wordInfo.value = wrap(d12, [{
        source: 'kaikki', pos: ['noun'], pos_labels: ['名词'], pos_rank: 0,
        def_indices: d12.map((_, i) => i)
    }]);
    const single = ex.visibleDefinitionGroups.value;
    if (ex.hasMultipleDefinitionGroups.value !== false) {
        say('  FAIL 只有一个条目却被判成多组'); ok = false;
    }
    if (single.length !== 1 || single[0].items.length !== 5 || single[0].hidden !== 7) {
        say('  FAIL 单组词应 1 组 / 露 5 条 / 隐藏 7 条，实际 '
            + single.length + ' 组 / ' + (single[0] ? single[0].items.length + ' 条 / 隐藏 ' + single[0].hidden : 'null'));
        ok = false;
    } else {
        say('  OK   单组词保持 V11.3 的扁平口径：1 组、露 5 条、报「还有 7 条」');
    }

    // ---- 22.6 这条是本项的核心回归：旧口径「前 5 条」只来自第一个条目 ----
    const dBig = mkDefs(10, 'noun').concat(mkDefs(5, 'verb'));
    ex.wordInfo.value = wrap(dBig, [
        { source: 'kaikki', pos: ['noun'], pos_labels: ['名词'], pos_rank: 0,
          def_indices: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9] },
        { source: 'kaikki', pos: ['verb'], pos_labels: ['动词'], pos_rank: 1,
          def_indices: [10, 11, 12, 13, 14] }
    ]);
    const core = idxsOf(ex.visibleDefinitionGroups.value);
    if (core.join(',') !== '0,1,10,11') {
        say('  FAIL 可见下标应为 0,1,10,11，实际 ' + core.join(',')
            + '（若变成 0,1,2,3,4 就是退回「只显示第一个条目」的老 bug）'); ok = false;
    }
    if (core.indexOf(10) === -1) {
        say('  FAIL 动词条目一条都看不见 —— 正是 V11.3 起的老缺陷'); ok = false;
    } else {
        say('  OK   前 5 条不再被第一个条目独占：名词 2 条 + 动词 2 条');
    }

    // ---- 22.7 兜底：响应里没有 entries（后端还是老版本）→ 按释义项自带 pos 分组 ----
    ex.wordInfo.value = {
        word: 'x',
        metadata: { merged: { definitions: [
            { pos: 'noun', text: 'n1' }, { pos: 'noun', text: 'n2' }, { pos: 'verb', text: 'v1' }
        ] } }
    };
    const fb = ex.definitionGroups.value;
    if (!Array.isArray(fb) || fb.length !== 2) {
        say('  FAIL 没有 entries 时应按 pos 兜底分成 2 组，实际 '
            + (Array.isArray(fb) ? fb.length : 'null')); ok = false;
    } else {
        say('  OK   没有 entries 时按 pos 兜底分组（不退化成一组）');
    }

    // ---- 22.8 展开后要补翻新露出来的释义（不再写死「前 5 条」） ----
    const bodies = [];
    global.fetch = (url, opts) => {
        const body = opts && opts.body ? JSON.parse(opts.body) : {};
        if (String(url).indexOf('/api/translate') !== -1) bodies.push(body.text);
        return Promise.resolve({
            ok: true, status: 200,
            json: () => Promise.resolve({ translation: 'zh:' + body.text, success: true })
        });
    };
    ex.translatedDefs.value = {};
    ex.pendingDefs.value = {};
    ex.wordInfo.value = wrap(dBig, [
        { source: 'kaikki', pos: ['noun'], pos_labels: ['名词'], pos_rank: 0,
          def_indices: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9] },
        { source: 'kaikki', pos: ['verb'], pos_labels: ['动词'], pos_rank: 1,
          def_indices: [10, 11, 12, 13, 14] }
    ]);
    // 初始可见 0,1,10,11 —— 先按可见集合翻一遍
    await ex.translateVisibleDefinitions();
    const before = bodies.length;
    // V11.63：补翻只在「正在显示中文」时发生 —— 按需模式下点「展开释义」不该偷偷发请求
    // （这是本版的核心改动之一）。所以这里显式把模式置成 always，本节测的是「补翻」本身。
    ex.translateMode.value = 'always';
    await ex.toggleAllDefinitionGroups();      // 展开全部 → 12,13,14 变可见
    await new Promise((r) => setTimeout(r, 0));
    const after = bodies.slice(before);
    if (before !== 4) {
        say('  FAIL 初始应只翻 4 条（0,1,10,11），实际 ' + before + '：' + bodies.join('|')); ok = false;
    }
    // 「展开全部」会把第一组也一起展开（10 条名片 3..10 也才露出来），
    // 所以新增的应是 noun 3..10 + verb 3..5 共 11 条 —— 一条不多、一条不重。
    if (after.length !== 11 || after.indexOf('verb sense 5') === -1) {
        say('  FAIL 展开后应补翻 11 条（noun 3..10 + verb 3..5），实际 ' + after.length
            + ' 条：' + after.join('|')); ok = false;
    }
    if (new Set(bodies).size !== bodies.length) {
        say('  FAIL 有释义被重复翻译了：' + bodies.length + ' 次请求 / '
            + new Set(bodies).size + ' 条不同文本'); ok = false;
    } else {
        say('  OK   展开后补翻新露出的 11 条（按原始下标补，已翻过的不重翻）');
    }
    if (ex.isDefTranslationPending(0) || ex.isDefTranslationPending(14)) {
        say('  FAIL 翻译完成后 pendingDefs 没清干净'); ok = false;
    }
    ex.translateMode.value = 'ondemand';       // 复位：后面的小节回到默认「按需」

    // ---- 22.9 异常输入：wordInfo 为空不许抛（computed 吞错会变成 null） ----
    ex.wordInfo.value = null;
    if (!Array.isArray(ex.definitionGroups.value) || ex.definitionGroups.value.length !== 0) {
        say('  FAIL wordInfo 为空时 definitionGroups 应为 []，实际 '
            + JSON.stringify(ex.definitionGroups.value)); ok = false;
    }
    if (!Array.isArray(ex.visibleDefinitionGroups.value)) {
        say('  FAIL wordInfo 为空时 visibleDefinitionGroups 应为 []'); ok = false;
    }
    ex.wordInfo.value = null;
}

async function checkSenseTags() {
    say('\n=== 23) 义项级语域 / 主题标签（V11.35）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    // 造一个「第 0 条是俚语、第 5 条是商业、第 1 条什么标签都没有」的词
    const mkMeta = (tags, stats) => ({
        word: 'x',
        metadata: {
            merged: { definitions: [], pos_list: [] },
            entries: [],
            definition_tags: tags,
            tag_stats: stats
        }
    });
    const reg = (code, label, group) => ({ code: code, label: label, group: group });

    ex.wordInfo.value = mkMeta({
        '0': { registers: [reg('slang', '俚语', '口语')],
               topics: [{ raw: 'business', label: '商业' }] },
        '5': { registers: [reg('obsolete', '已废弃', '古旧'), reg('slang', '俚语', '口语')] },
        '9': { topics: [{ raw: 'law', label: '法律' }] }
    }, { available: true, register_defs: 2, topic_defs: 2,
         topics_total: 9, topics_shown: 2, topics_hidden: 7 });

    // ---- 23.1 标签必须挂在**那一条释义**上，不能按词平摊 ----
    const r0 = ex.defRegisters(0);
    const r1 = ex.defRegisters(1);
    if (!Array.isArray(r0) || r0.length !== 1 || r0[0].code !== 'slang') {
        say('  FAIL 第 0 条应有 1 个俚语标签，实际 ' + JSON.stringify(r0)); ok = false;
    }
    if (!Array.isArray(r1) || r1.length !== 0) {
        say('  FAIL 第 1 条不该有语域标签（按词打标就会在这里露馅），实际 ' + JSON.stringify(r1));
        ok = false;
    }
    const t5 = ex.defTopics(5);
    if (!Array.isArray(t5) || t5.length !== 0) {
        say('  FAIL 第 5 条没有主题，实际 ' + JSON.stringify(t5)); ok = false;
    }
    const t9 = ex.defTopics(9);
    if (!Array.isArray(t9) || t9.length !== 1 || t9[0].label !== '法律') {
        say('  FAIL 第 9 条应有「法律」主题，实际 ' + JSON.stringify(t9)); ok = false;
    }
    if (!ok) { say('  （上面失败时后面的断言仍会跑，便于一次定位）'); }
    else { say('  OK   标签按 def.index 挂在义项上（0 俚语 / 1 空 / 9 法律），不是按词平摊'); }

    // ---- 23.2 第 5 条有两个语域：顺序必须是后端给的顺序，前端不重排 ----
    const r5 = ex.defRegisters(5).map((r) => r.code).join(',');
    if (r5 !== 'obsolete,slang') {
        say('  FAIL 第 5 条语域顺序应保持后端给的 obsolete,slang，实际 ' + r5); ok = false;
    } else {
        say('  OK   一条释义多个语域时保持后端顺序（前端不重排）');
    }

    // ---- 23.3 整词汇总：按 code 计数，次数 = 出现在几条释义上 ----
    const sum = ex.registerSummary.value;
    if (!Array.isArray(sum)) {
        say('  FAIL registerSummary 求值为 null（computed 抛错被吞了）'); ok = false; return;
    }
    const sumMap = {};
    sum.forEach((r) => { sumMap[r.code] = r.count; });
    if (sum.length !== 2 || sumMap.slang !== 2 || sumMap.obsolete !== 1) {
        say('  FAIL 汇总应为 2 个语域（slang×2 / obsolete×1），实际 ' + JSON.stringify(sumMap));
        ok = false;
    } else {
        say('  OK   整词汇总：俚语 ×2（0 与 5 两条）、已废弃 ×1');
    }

    // ---- 23.4 隐藏必须报数：topics_hidden 要原样透出，不能被归零 ----
    const st = ex.tagStats.value;
    if (!st || st.topics_hidden !== 7 || st.topics_total !== 9 || st.topics_shown !== 2) {
        say('  FAIL tag_stats 透传不对（应 hidden 7 / total 9 / shown 2），实际 '
            + JSON.stringify(st)); ok = false;
    }
    if (ex.showTagSummary.value !== true) {
        say('  FAIL showTagSummary 应为 true（有语域 + 有隐藏领域）'); ok = false;
    } else {
        say('  OK   隐藏的领域标签原样报数（9 个里只显示 2 个，报 7 个未显示）');
    }

    // ---- 23.5 只有隐藏领域、没有语域时：汇总条也要出现（否则「少了东西」没人说） ----
    ex.wordInfo.value = mkMeta({}, { available: true, register_defs: 0, topic_defs: 3,
                                     topics_total: 4, topics_shown: 0, topics_hidden: 4 });
    if (ex.showTagSummary.value !== true) {
        say('  FAIL 没有语域但有隐藏领域时，汇总条仍应出现'); ok = false;
    }
    if (ex.registerSummary.value.length !== 0) {
        say('  FAIL 没有语域时 registerSummary 应为空'); ok = false;
    }

    // ---- 23.6 没有 tags 的词：一律空、且不抛 ----
    ex.wordInfo.value = mkMeta(undefined, undefined);
    const stEmpty = ex.tagStats.value;
    if (!stEmpty || stEmpty.available !== false || stEmpty.topics_hidden !== 0) {
        say('  FAIL 缺 tag_stats 时应 available=false / 全 0，实际 ' + JSON.stringify(stEmpty));
        ok = false;
    }
    if (ex.defRegisters(0).length !== 0 || ex.defTopics(0).length !== 0) {
        say('  FAIL 缺 definition_tags 时应返回空数组'); ok = false;
    }
    if (ex.showTagSummary.value !== false) {
        say('  FAIL 什么都没有时汇总条不该出现'); ok = false;
    } else {
        say('  OK   缺字段 / 空词：全空且不抛，available=false 明确表示「没有」而不是「出错」');
    }

    // ---- 23.7 形态不对（数组 / 字符串 / 数字）不许炸，也不许当对象用 ----
    ex.wordInfo.value = { word: 'x', metadata: { definition_tags: [1, 2, 3], tag_stats: 'oops' } };
    if (!Array.isArray(ex.defRegisters(0)) || ex.defRegisters(0).length !== 0) {
        say('  FAIL definition_tags 是数组时应按「没有」处理'); ok = false;
    }
    if (ex.tagStats.value.available !== false) {
        say('  FAIL tag_stats 是字符串时应按「没有」处理'); ok = false;
    }

    // ---- 23.8 自相矛盾要暴露：后端说有条目带语域，前端一条都取不到 ----
    ex.wordInfo.value = mkMeta({}, { available: true, register_defs: 4, topic_defs: 0,
                                     topics_total: 0, topics_shown: 0, topics_hidden: 0 });
    if (ex.tagMismatch.value !== true) {
        say('  FAIL register_defs=4 但 definition_tags 为空时，tagMismatch 必须为 true'
            + '（否则「数据在、渲染断了」会静默显示成「这个词没有语域」）'); ok = false;
    } else {
        say('  OK   数据与渲染自相矛盾时显式报警（tagMismatch）');
    }

    // ---- 23.9 下标是字符串键：模板传的是数字 def.index ----
    ex.wordInfo.value = mkMeta({ '12': { registers: [reg('formal', '正式', '书面')] } },
                               { available: true, register_defs: 1, topic_defs: 0,
                                 topics_total: 0, topics_shown: 0, topics_hidden: 0 });
    if (ex.defRegisters(12).length !== 1) {
        say('  FAIL 数字下标 12 应能取到字符串键 "12" 的标签'); ok = false;
    }
    if (ex.defRegisters('12').length !== 1) {
        say('  FAIL 字符串下标 "12" 也应能取到'); ok = false;
    }

    ex.wordInfo.value = null;
}

async function checkCollocations() {
    say('\n=== 24) 搭配网络（V11.36）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const it = (w, count, pmi, pos, group) => ({
        word: w, count: count, pmi: pmi, pos: pos, pos_label: pos, group: group
    });
    const side = (content, func) => ({
        content: content, function: func,
        content_total: content.length, function_total: func.length
    });
    const mk = (left, right, stats) => ({
        word: 'take', available: true, found: true, reason: '',
        left: left, right: right,
        stats: stats
    });
    const stats = {
        pairs_total: 100, shown: 16, content_total: 60, function_total: 40,
        dropped_low_pmi: 7, limit: 8, window: 4, min_count: 2,
        corpus: 'brown.zip', corpus_files: 500, corpus_tokens: 1013319,
        built_at: '2026-10-17 14:27:00'
    };

    // ---- 24.1 两组必须分开：实词与介词不许混在一起 ----
    ex.collocations.value = mk(
        side([it('let', 16, 3.1, 'verb', 'content')], [it('to', 230, 0.9, 'in', 'function')]),
        side([it('place', 34, 3.6, 'nn', 'content'), it('care', 22, 4.8, 'nn', 'content')],
             [it('of', 97, -0.9, 'in', 'function')]),
        stats
    );
    const L = ex.collocLeft.value;
    if (!L || !Array.isArray(L.content) || !Array.isArray(L.function)) {
        say('  FAIL collocLeft 求值为 null（computed 抛错被吞了）'); ok = false; return;
    }
    if (L.content.length !== 1 || L.content[0].word !== 'let'
        || L.function.length !== 1 || L.function[0].word !== 'to') {
        say('  FAIL 左侧两组应分别为 [let] 与 [to]，实际 ' + JSON.stringify(L)); ok = false;
    } else {
        say('  OK   实词与介词/小品词分成两组，不混排');
    }

    // ---- 24.2 顺序原样透传：后端按「次数优先」排好，前端不许按 PMI 重排 ----
    const R = ex.collocRight.value;
    const order = R.content.map((c) => c.word).join(',');
    if (order !== 'place,care') {
        say('  FAIL 右侧实词顺序应保持后端给的 place,care（按次数 34/22），实际 ' + order);
        ok = false;
    } else {
        say('  OK   保序：后端按次数排（place 34 > care 22），前端没有按 PMI 重排（care 的 PMI 更高）');
    }

    // ---- 24.3 隐藏必须报数：pairs_total - shown ----
    if (ex.collocHidden.value !== 84) {
        say('  FAIL 未显示条数应为 100-16=84，实际 ' + ex.collocHidden.value); ok = false;
    } else {
        say('  OK   未显示条数原样报出（100 条里显示 16 条 → 报 84 条未显示）');
    }

    // ---- 24.4 库没建：available=false，必须是「db-missing」而不是「没有搭配」 ----
    ex.collocations.value = { word: 'take', available: false, found: false, reason: 'db-missing',
                              left: side([], []), right: side([], []),
                              stats: { pairs_total: 0, shown: 0, window: 0, min_count: 0 } };
    if (ex.collocEmptyReason.value !== 'db-missing') {
        say('  FAIL 缺库时应报 db-missing，实际 ' + ex.collocEmptyReason.value); ok = false;
    } else if (ex.collocAvailable.value !== false) {
        say('  FAIL 缺库时 collocAvailable 应为 false'); ok = false;
    } else {
        say('  OK   缺库 → db-missing（提示怎么建库），与「这个词没有搭配」区分开');
    }

    // ---- 24.5 库在、词没有数据：available=true + found=false ----
    ex.collocations.value = { word: 'zyzzyva', available: true, found: false, reason: 'no-data',
                              left: side([], []), right: side([], []),
                              stats: { pairs_total: 0, shown: 0, window: 4, min_count: 2,
                                       corpus_tokens: 1013319 } };
    if (ex.collocEmptyReason.value !== 'no-data' || ex.collocAvailable.value !== true) {
        say('  FAIL 有库无数据时应 available=true / reason=no-data，实际 '
            + JSON.stringify([ex.collocAvailable.value, ex.collocEmptyReason.value])); ok = false;
    } else {
        say('  OK   有库无数据 → no-data，不误报成「库没建」');
    }

    // ---- 24.6 网络失败必须报错，不许静默成「没有搭配」 ----
    const realFetch = global.fetch;
    ex.collocations.value = {};
    ex.collocError.value = '';
    ex.searchWord.value = 'take';
    global.fetch = () => Promise.reject(new Error('boom'));
    await ex.loadCollocations('take').catch(() => {});
    global.fetch = realFetch;
    if (!ex.collocError.value) {
        say('  FAIL 请求失败时 collocError 必须非空（否则界面显示成「没有搭配」）'); ok = false;
    } else {
        say('  OK   请求失败 → collocError 有内容（不静默当成「无数据」）');
    }

    // ---- 24.7 防串台：数据属于哪个词要和当前搜索词一致 ----
    ex.collocations.value = { word: 'bank', available: true, found: true, left: side([], []),
                              right: side([], []), stats: stats };
    ex.searchWord.value = 'take';
    const mism = ex.collocMatchesWord.value;
    ex.searchWord.value = 'bank';
    const match = ex.collocMatchesWord.value;
    if (mism !== false || match !== true) {
        say('  FAIL 防串台判据应分别是 false / true，实际 ' + JSON.stringify([mism, match]));
        ok = false;
    } else {
        say('  OK   防串台：collocMatchesWord 只在数据属于当前词时为 true');
    }

    // ---- 24.8 坏形态：null / 字符串也不能让模板炸 ----
    ex.collocations.value = null;
    const L2 = ex.collocLeft.value;
    if (!L2 || !Array.isArray(L2.content) || L2.content.length !== 0) {
        say('  FAIL collocations=null 时 collocLeft 应给空侧对象，实际 ' + JSON.stringify(L2));
        ok = false;
    }
    ex.collocations.value = 'oops';
    const R2 = ex.collocRight.value;
    if (!R2 || !Array.isArray(R2.function) || R2.function.length !== 0) {
        say('  FAIL collocations 是字符串时应给空侧对象，实际 ' + JSON.stringify(R2)); ok = false;
    } else {
        say('  OK   坏形态兜底：null / 字符串都退回空侧对象，模板不炸');
    }

    // ---- 24.9 可信度分档（只影响配色，不改数据） ----
    const st3 = [ex.collocStrength(20), ex.collocStrength(5), ex.collocStrength(2)];
    if (st3.join(',') !== 'strong,mid,weak') {
        say('  FAIL collocStrength 分档应为 strong/mid/weak，实际 ' + st3.join(',')); ok = false;
    } else {
        say('  OK   共现次数分档：≥20 strong / ≥5 mid / 其余 weak');
    }

    // ---- V11.124 ⑤ 语境例句：只显示真命中，四种空状态分开说 ----
    const exStats = (o) => Object.assign({
        rule: '同一句内同时出现中心词与该搭配词（整词匹配、不分大小写）',
        sentences_scanned: 2, sentences_with_head: 2, items_total: 3,
        items_with_examples: 1, examples_shown: 1, hidden: 0, per_item: 2,
        available: true, oewn_reason: '', source: 'oewn', truncated_by_oewn: false
    }, o || {});
    const withEx = (w, exs) => ({ word: w, count: 10, pmi: 3.0, pos: 'nn', pos_label: '名词',
                                  group: 'content', examples: exs, examples_hidden: 0 });

    ex.collocations.value = {
        word: 'bank', available: true, found: true,
        left: side([withEx('river', [])], []),                      // 没命中 → 不该出现
        right: side([withEx('account', ['he opened a bank account at the branch'])], []),
        stats: stats, example_stats: exStats()
    };
    const exList = ex.collocExampleList.value;
    if (!ex.collocHasExamples.value) {
        say('  FAIL 24.10 有 1 条搭配拿到例句，collocHasExamples 应为 true'); ok = false;
    } else if (exList.length !== 1 || exList[0].word !== 'account') {
        say('  FAIL 24.10 例句列表只含真有例句的条目，实际 ' + JSON.stringify(exList.map(e => e.word)));
        ok = false;
    } else if (exList[0].side !== 'right' || exList[0].side_label !== '右') {
        say('  FAIL 24.10 例句条目要标左右侧，实际 ' + JSON.stringify([exList[0].side, exList[0].side_label]));
        ok = false;
    } else {
        say('  OK   24.10 例句列表只列真命中的搭配，并标清左/右侧（空数组的条目被排除）');
    }
    if (!ex.collocExampleCaption.value.includes('1/3')) {
        say('  FAIL 24.11 caption 必须含覆盖数「1/3 条搭配找到共现句」，实际 '
            + ex.collocExampleCaption.value); ok = false;
    } else if (!ex.collocExampleCaption.value.includes('整词匹配')) {
        say('  FAIL 24.11 caption 必须含后端下发的 rule 文案（前端不写第二份口径）'); ok = false;
    } else {
        say('  OK   24.11 caption 同时给「口径」和「覆盖数」（1/3 条），不夸大');
    }

    // 四种空状态：文案必须两两不同（合并成一个「无例句」就分不清该做什么）
    const say4 = (o) => {
        ex.collocations.value = { word: 'bank', available: true, found: true,
            left: side([], []), right: side([], []), stats: stats,
            example_stats: exStats(Object.assign({ items_with_examples: 0, examples_shown: 0 }, o)) };
        return ex.collocExampleReasonText.value;
    };
    const tDb = say4({ available: false });
    const tNf = say4({ oewn_reason: 'not-found' });
    const tNe = say4({ oewn_reason: 'no-examples' });
    const tNm = say4({});
    const texts4 = [tDb, tNf, tNe, tNm];
    if (texts4.some(t => !t)) {
        say('  FAIL 24.12 四种空状态都必须有文案，实际 ' + JSON.stringify(texts4)); ok = false;
    } else if (new Set(texts4).size !== 4) {
        say('  FAIL 24.12 四种空状态文案必须两两不同（库不可用/未收录/义项无例句/没匹配上），实际 '
            + JSON.stringify(texts4)); ok = false;
    } else if (tNm.indexOf('如实留空') < 0) {
        say('  FAIL 24.12 「没匹配上」必须说清这是严格口径、没拿义项例句充数'); ok = false;
    } else {
        say('  OK   24.12 四种空状态分开说：库不可用 / 词没收录 / 义项无例句 / 有句但没匹配上');
    }

    // 截断报数（铁律 2）
    ex.collocations.value = { word: 'bank', available: true, found: true,
        left: side([], []), right: side([], []), stats: stats,
        example_stats: exStats({ hidden: 3, per_item: 2 }) };
    if (!ex.collocExampleHiddenText.value.includes('3')) {
        say('  FAIL 24.13 被截掉的例句数必须报出来，实际 ' + ex.collocExampleHiddenText.value);
        ok = false;
    } else {
        say('  OK   24.13 截断报数：另有 3 条例句未显示（每条最多 2 句）');
    }

    ex.collocations.value = {};
    ex.searchWord.value = '';
}


// ---- 24-bis) 共现网络（V11.45）----
// 为什么要单开一节：它和搭配共用一张表，但**不是同一件事**
// （搭配 = 跟谁一起出现；共现网络 = 搭配词之间谁跟谁抱团）。
// 前端最容易写错的三处：①把 PMI 当次数显示（两者不成比例是常态）
// ②只显示 PMI 不显示次数（看不出证据量）③隐藏不报数。
async function checkCooccurrence() {
    say('\n=== 24-bis) 共现网络（V11.45）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const mkd = (nodes, edges, stats) => ({
        word: 'orchestra', available: true, found: true, reason: '',
        nodes: nodes, edges: edges, stats: stats
    });
    const nd = (w, count, pos) => ({ word: w, count: count, pos: pos, pos_label: pos, freq: 0 });
    const ed = (a, b, count, pmi) => ({ source: a, target: b, count: count, pmi: pmi });

    // 刻意造一个「PMI 与次数不成比例」的样本：
    //   metropolitan–opera 30 次 / PMI 8.9（又多又抱团）
    //   bbc–tv              3 次 / PMI 9.5（少但极抱团）→ **按 PMI 排应该在前**
    //   times–york       2489 次 / PMI 6.2（多但不那么抱团）→ 按次数排会在前
    const stats = {
        nodes_total: 55, nodes_shown: 4, edges_total: 25, edges_shown: 3,
        dropped_low_pmi: 4, density: 0.2083, min_pmi: 1.0, window: 4,
        corpus: 'brown+oanc', corpus_tokens: 11601053, built_at: '2026-10-18 10:00:00'
    };
    ex.searchWord.value = 'orchestra';
    ex.cooccurrence.value = mkd(
        [nd('metropolitan', 30, 'nn'), nd('opera', 9, 'nn'),
         nd('tv', 4, 'nn'), nd('times', 40, 'nn')],
        [ed('bbc', 'tv', 3, 9.5), ed('metropolitan', 'opera', 30, 8.9),
         ed('times', 'york', 2489, 6.2)],
        stats
    );

    // ---- 1 顺序由后端给（PMI 降序），前端不许按次数重排 ----
    const order = ex.coocEdges.value.map((e) => e.source + '–' + e.target).join(' ');
    if (order !== 'bbc–tv metropolitan–opera times–york') {
        say('  FAIL 边的顺序应保持后端给的 PMI 降序，实际 ' + order); ok = false;
    } else {
        say('  OK   保序：bbc–tv(3 次/PMI 9.5) 排在 times–york(2489 次/PMI 6.2) 前面'
            + ' —— 前端没有按次数重排');
    }

    // ---- 2 只连着边的节点才列出来（孤立点会让「网络」变成一张词表）----
    const linked = ex.coocLinkedNodes.value.map((n) => n.word).sort().join(',');
    // 边里出现的词：bbc / tv / metropolitan / opera / times / york；
    // 节点里只有 tv / metropolitan / opera / times 存在 → 孤立点（比如 york 不在节点里）
    if (linked !== 'metropolitan,opera,times,tv') {
        say('  FAIL 只该列出有边的节点，实际 ' + linked); ok = false;
    } else {
        say('  OK   孤立节点不列（只列 metropolitan/opera/times/tv）');
    }

    // ---- 3 隐藏必须报数 ----
    const hid = ex.coocHiddenText.value;
    if (hid.indexOf('55') < 0 || hid.indexOf('25') < 0 || hid.indexOf('4') < 0) {
        say('  FAIL 隐藏报数应含节点 55 / 边 25 / 滤掉 4 条弱边，实际 ' + JSON.stringify(hid));
        ok = false;
    } else {
        say('  OK   隐藏报数：' + hid);
    }

    // ---- 4 PMI 与次数都必须出现在 tooltip（只有 PMI 看不出证据量）----
    const tip = ex.coocEdgeTitle({ source: 'bbc', target: 'tv', count: 3, pmi: 9.5 });
    if (tip.indexOf('3') < 0 || tip.indexOf('9.5') < 0) {
        say('  FAIL 边的 tooltip 必须同时给出次数与 PMI，实际 ' + JSON.stringify(tip));
        ok = false;
    } else {
        say('  OK   tooltip 同时给出「共现 3 次」与「PMI 9.5」');
    }

    // ---- 5 空态分档：缺库 / 缺词 / 数据不足 三种文案不许合并 ----
    ex.cooccurrence.value = { available: false, found: false, reason: 'db-missing' };
    const t1 = ex.coocEmptyText.value;
    ex.cooccurrence.value = { available: true, found: false, reason: 'no-data', word: 'zzz' };
    const t2 = ex.coocEmptyText.value;
    ex.cooccurrence.value = { available: true, found: false, reason: 'too-few-nodes', word: 'zzz' };
    const t3 = ex.coocEmptyText.value;
    if (t1 === t2 || t2 === t3 || !t1 || !t2 || !t3) {
        say('  FAIL 三种空态文案必须不同：' + JSON.stringify([t1, t2, t3])); ok = false;
    } else {
        say('  OK   空态分三档：库没建 / 词不在库里 / 搭配词不足 2 个');
    }

    // ---- 6 坏形态兜底 ----
    ex.cooccurrence.value = null;
    if (ex.coocEdges.value.length !== 0 || ex.coocFound.value !== false) {
        say('  FAIL cooccurrence=null 应给空边且 found=false'); ok = false;
    } else {
        say('  OK   坏形态兜底：null 退回空边、found=false，模板不炸');
    }

    ex.cooccurrence.value = {};
    ex.searchWord.value = '';
}


async function checkEcdict() {
    say('\n=== 25) ECDICT 补充信息（V11.37）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    // 后端响应形状的工厂：只覆盖本段要动的字段，其余用真接口的默认值
    const mk = (o) => Object.assign({
        word: 'go', available: true, found: true, reason: '',
        phonetic: '', phonetic_raw: false,
        phonetic_scheme: "ECDICT 英式音标（重音写作 '、长音写作 :，与主库 IPA 不同一套）",
        translation: [], definition: [], ranks: { bnc: null, frq: null },
        collins: null, oxford: false, tags: [],
        infl: { as_lemma: [], as_form: [] },
        stats: { rows: 770611, inflections: 81177, dangling: 1260, phonetic_raw: 23,
                 source: 'ECDICT', source_sha256: '', built_at: '' }
    }, o || {});

    // ---- 25.1 音标必须单独一块，且体系说明随结果下发 ----
    ex.ecdict.value = mk({ phonetic: 'gou' });
    const ph = ex.ecdictPhonetic.value;
    if (ph === null || ph === undefined) {
        say('  FAIL ecdictPhonetic 求值为 null（computed 抛错被吞了）'); ok = false; return;
    }
    if (ph !== 'gou' || !ex.ecdictPhoneticScheme.value) {
        say('  FAIL 音标/体系说明没取到：' + JSON.stringify([ph, ex.ecdictPhoneticScheme.value]));
        ok = false;
    } else {
        say('  OK   音标与体系说明分成两块（不会被当成主库那套 IPA）');
    }

    // ---- 25.2 查变形词：要说出「它是谁的什么形式」 ----
    ex.ecdict.value = mk({
        word: 'went',
        infl: { as_lemma: [], as_form: [{ lemma: 'go', kind: 'p', label: '过去式' }] }
    });
    const from = ex.ecdictInflectedFrom.value;
    if (!from || from.lemma !== 'go' || from.label !== '过去式') {
        say('  FAIL went 应提示「go 的过去式」，实际 ' + JSON.stringify(from)); ok = false;
    } else if (ex.ecdictAsLemma.value.length !== 0) {
        say('  FAIL went 自己不该有「它的变形」'); ok = false;
    } else {
        say('  OK   反查命中：went →「go 的过去式」，且不把 went 当成原形');
    }

    // ---- 25.3 原形词的屈折表原样透传（顺序由后端定，前端不重排） ----
    ex.ecdict.value = mk({
        infl: { as_lemma: [
            { form: 'goes', kind: '3', label: '第三人称单数' },
            { form: 'going', kind: 'i', label: '现在分词' },
            { form: 'gone', kind: 'd', label: '过去分词' },
            { form: 'went', kind: 'p', label: '过去式' }], as_form: [] }
    });
    const forms = ex.ecdictAsLemma.value.map((x) => x.form).join(',');
    if (forms !== 'goes,going,gone,went') {
        say('  FAIL 屈折顺序应保持后端给的顺序，实际 ' + forms); ok = false;
    } else {
        say('  OK   屈折表保序（goes,going,gone,went），标签全部由后端下发');
    }

    // ---- 25.4 三种空状态必须能分开（模板各有分支） ----
    ex.ecdict.value = mk({ available: false, found: false, reason: 'db-missing' });
    const r1 = ex.ecdictEmptyReason.value;
    ex.ecdict.value = mk({ available: true, found: false, reason: 'no-entry' });
    const r2 = ex.ecdictEmptyReason.value;
    ex.ecdict.value = mk({ reason: 'inflection-only' });
    const r3 = ex.ecdictEmptyReason.value;
    ex.ecdict.value = mk({ phonetic: 'gou' });
    const r4 = ex.ecdictEmptyReason.value;
    if (r1 !== 'db-missing' || r2 !== 'no-entry' || r3 !== 'inflection-only' || r4 !== '') {
        say('  FAIL 空状态分不清：' + JSON.stringify([r1, r2, r3, r4])); ok = false;
    } else {
        say('  OK   三种空状态分开（db-missing / no-entry / inflection-only），正常态为空串');
    }

    // ---- 25.5 只有屈折、没有正文：hasContent 靠自己那半也要为 true ----
    ex.ecdict.value = mk({
        reason: 'inflection-only',
        infl: { as_lemma: [{ form: 'abacuses', kind: 's', label: '复数' }], as_form: [] }
    });
    if (ex.ecdictHasContent.value !== true) {
        say('  FAIL 只有屈折时 ecdictHasContent 应为 true'); ok = false;
    } else {
        say('  OK   只有屈折没有正文时照样显示（不为空就不藏）');
    }

    // ---- 25.6 排名不是频次：文案必须带 # 且千分位，方向不能反 ----
    ex.ecdict.value = mk({ ranks: { bnc: 3332, frq: null } });
    const t = ex.ecdictRankText(3332);
    const t0 = ex.ecdictRankText(null);
    if (t !== '#3,332' || t0 !== '') {
        say('  FAIL 排名文案应为 #3,332 / 空串，实际 ' + JSON.stringify([t, t0])); ok = false;
    } else {
        say('  OK   排名文案 #3,332（带 #，不会被当成出现次数），空值不出文案');
    }

    // ---- 25.7 原始串音标要能被标出来（否则用户会以为是规范音标） ----
    ex.ecdict.value = mk({ phonetic: "/'klæsis/", phonetic_raw: true });
    if (ex.ecdictRawPhonetic.value !== true) {
        say('  FAIL phonetic_raw=true 时 ecdictRawPhonetic 应为 true'); ok = false;
    } else {
        say('  OK   未规范化音标被标出（原始串不清洗，但必须承认它是原始串）');
    }

    // ---- 25.8 难度分层：标签/星星/牛津 3000 各走各的 ----
    ex.ecdict.value = mk({
        tags: [{ code: 'gk', label: '高考' }, { code: 'cet4', label: '四级' }],
        collins: 5, oxford: true
    });
    const tg = ex.ecdictTags.value.map((x) => x.label).join('/');
    if (tg !== '高考/四级' || ex.ecdictCollins.value !== 5 || ex.ecdictOxford.value !== true) {
        say('  FAIL 难度字段没取到：' + JSON.stringify([tg, ex.ecdictCollins.value, ex.ecdictOxford.value]));
        ok = false;
    } else {
        say('  OK   考试标签用后端下发的中文（高考/四级），柯林斯 5 星与牛津 3000 独立');
    }

    // ---- 25.9 防串台：数据属于上一个词时不许当成本词的数据 ----
    ex.ecdict.value = mk({ word: 'go', phonetic: 'gou' });
    ex.searchWord.value = 'run';
    if (ex.ecdictMatchesWord.value !== false) {
        say('  FAIL 数据属于 go 而当前词是 run 时，ecdictMatchesWord 应为 false'); ok = false;
    } else {
        ex.searchWord.value = 'go';
        if (ex.ecdictMatchesWord.value !== true) {
            say('  FAIL 词一致时 ecdictMatchesWord 应为 true'); ok = false;
        } else {
            say('  OK   防串台：只有数据属于当前词时才认为匹配');
        }
    }

    // ---- 25.10 坏形态兜底：null / 字符串不许让模板炸 ----
    ex.ecdict.value = null;
    const a = ex.ecdictTrans.value, b = ex.ecdictTags.value, c = ex.ecdictAsLemma.value;
    ex.ecdict.value = 'broken';
    const d = ex.ecdictRanks.value;
    if (!Array.isArray(a) || !Array.isArray(b) || !Array.isArray(c)
        || !d || typeof d !== 'object') {
        say('  FAIL 坏响应没被兜成空结构：' + JSON.stringify([a, b, c, d])); ok = false;
    } else {
        say('  OK   坏响应兜底：null / 字符串都退回空数组 / 默认 ranks');
    }

    ex.ecdict.value = {};
    ex.searchWord.value = '';
}


async function checkProsody() {
    say('\n=== 26) 极性 + 语义韵（V11.38）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    // 后端响应形状的工厂：只覆盖本段要动的字段
    const mk = (p, o) => Object.assign({
        word: 'good', available: true, found: true, reason: '',
        left: { content: [], function: [], content_total: 0, function_total: 0 },
        right: { content: [], function: [], content_total: 0, function_total: 0 },
        stats: { pairs_total: 10, shown: 4, content_total: 4, function_total: 0,
                 dropped_low_pmi: 0, limit: 8, window: 4, min_count: 2,
                 corpus: 'brown', corpus_files: 500, corpus_tokens: 998360, built_at: '' },
        prosody: Object.assign({
            score: 0.1486, evidence_tokens: 264, total_tokens: 500, evidence_share: 0.528,
            usable: true, reason: 'ok',
            drivers: [{ word: 'good', polarity: 0.6485, count: 22 },
                      { word: 'bad', polarity: -0.5556, count: 12 }],
            min_tokens: 10, min_share: 0.15,
            covered_words: 66, thin_words: 15, objective_words: 34, unknown_words: 30
        }, p || {})
    }, o || {});

    // ---- 26.1 可用时：分数带符号、三位小数 ----
    ex.collocations.value = mk();
    ex.searchWord.value = 'good';
    const txt = ex.collocProsodyText.value;
    const lbl = ex.collocProsodyLabel.value;
    if (txt === null || txt === undefined) {
        say('  FAIL collocProsodyText 求值为 null（computed 抛错被吞了）'); ok = false; return;
    }
    if (txt !== '+0.149' || lbl !== '接近中性') {
        say('  FAIL 分数/档位不对：' + JSON.stringify([txt, lbl])); ok = false;
    } else {
        say('  OK   语义韵分数 +0.149，档位「接近中性」（|分|<0.15）');
    }

    // ---- 26.2 负分与档位 ----
    ex.collocations.value = mk({ score: -0.42 });
    if (ex.collocProsodyText.value !== '-0.420'
        || ex.collocProsodyLabel.value !== '偏贬') {
        say('  FAIL 负分档位不对：' + JSON.stringify(
            [ex.collocProsodyText.value, ex.collocProsodyLabel.value])); ok = false;
    } else {
        say('  OK   负分写成 -0.420 并标「偏贬」');
    }

    // ---- 26.3 **反向约束**：不可用时绝不给数字（不许用 0 冒充） ----
    ex.collocations.value = mk({ usable: false, reason: 'thin-evidence',
                                 score: 0.9, evidence_tokens: 3 });
    const bad = ex.collocProsodyText.value;
    if (bad !== '') {
        say('  FAIL 不可用时 collocProsodyText 必须是空串 —— 给数字就是把「证据不足」'
            + '读成结论，实际 ' + JSON.stringify(bad)); ok = false;
    } else if (ex.collocProsodyLabel.value !== '') {
        say('  FAIL 不可用时不许给档位，实际 ' + JSON.stringify(ex.collocProsodyLabel.value));
        ok = false;
    } else {
        say('  OK   不可用（thin-evidence）时不给分数也不给档位，哪怕后端带了 score');
    }

    // ---- 26.4 四种不可用原因必须是四句不同的话，且 thin 要报数字 ----
    const reasons = ['db-missing', 'no-evidence', 'thin-evidence', 'db-broken'];
    const texts = reasons.map(function (r) {
        ex.collocations.value = mk({ usable: false, reason: r, evidence_tokens: 4 });
        return ex.collocProsodyReasonText.value;
    });
    if (texts.some(function (t) { return !t; })) {
        say('  FAIL 有原因没给文案：' + JSON.stringify(texts)); ok = false;
    } else if (new Set(texts).size !== reasons.length) {
        say('  FAIL 四种原因给了重复文案（用户分不清是哪一种）：' + JSON.stringify(texts));
        ok = false;
    } else if (texts[2].indexOf('4') < 0) {
        say('  FAIL thin-evidence 要报出实际证据次数，实际 ' + JSON.stringify(texts[2]));
        ok = false;
    } else {
        say('  OK   四种不可用原因文案互不相同，thin-evidence 带实际次数');
    }

    // ---- 26.5 证据量随响应下发（前端不自己算） ----
    ex.collocations.value = mk();
    const ev = ex.collocProsodyEvidence.value;
    if (!ev || ev.tokens !== 264 || ev.total !== 500 || ev.minTokens !== 10
        || ev.objective !== 34 || ev.unknown !== 30) {
        say('  FAIL 证据量没从响应取：' + JSON.stringify(ev)); ok = false;
    } else {
        say('  OK   证据量 / 门槛 / 未计入计数全部取自响应（前端不存阈值）');
    }

    // ---- 26.6 drivers：主导搭配词要能显示（可解释性） ----
    const dv = ex.collocProsodyDrivers.value;
    if (!Array.isArray(dv) || dv.length !== 2 || dv[0].word !== 'good') {
        say('  FAIL drivers 没取到：' + JSON.stringify(dv)); ok = false;
    } else {
        say('  OK   主导搭配词按后端顺序下发（good +0.65 ×22 / bad -0.56 ×12）');
    }

    // ---- 26.7 单条极性分五档（pos/neg/mid/none/thin/空） ----
    const cls = [
        ex.collocPolarityClass({ polarity: 0.65, polarity_reason: 'ok' }),
        ex.collocPolarityClass({ polarity: -0.56, polarity_reason: 'ok' }),
        ex.collocPolarityClass({ polarity: 0.05, polarity_reason: 'ok' }),
        ex.collocPolarityClass({ polarity: null, polarity_reason: 'objective' }),
        ex.collocPolarityClass({ polarity: null, polarity_reason: 'low-share' }),
        ex.collocPolarityClass({ polarity: null, polarity_reason: 'not-found' })
    ];
    if (cls.join(',') !== 'pol-pos,pol-neg,pol-mid,pol-none,pol-thin,') {
        say('  FAIL 极性分档不对：' + cls.join(',')); ok = false;
    } else {
        say('  OK   极性六种档位分开（褒/贬/弱/客观/义项太薄/未收录=无类）');
    }

    // ---- 26.8 只在该给数字时给数字 ----
    if (ex.collocPolarityText({ polarity: 0.6485 }) !== '+0.65'
        || ex.collocPolarityText({ polarity: null, polarity_reason: 'objective' }) !== ''
        || ex.collocPolarityText(null) !== '') {
        say('  FAIL 单条极性文字不对：' + JSON.stringify([
            ex.collocPolarityText({ polarity: 0.6485 }),
            ex.collocPolarityText({ polarity: null, polarity_reason: 'objective' }),
            ex.collocPolarityText(null)])); ok = false;
    } else {
        say('  OK   有极性才给 +0.65；客观/缺失一律空串（不写 0.00）');
    }

    // ---- 26.9 tooltip 要说清「为什么没数」 ----
    const h1 = ex.collocPolarityHint({ polarity: 0.6485, polarity_senses: [23, 27] });
    const h2 = ex.collocPolarityHint({ polarity: null, polarity_reason: 'low-share',
                                      polarity_senses: [1, 18] });
    const h3 = ex.collocPolarityHint({ polarity: null, polarity_reason: 'objective' });
    if (!h1 || h1.indexOf('23/27') < 0) {
        say('  FAIL 有极性时 tooltip 应报义项比，实际 ' + JSON.stringify(h1)); ok = false;
    } else if (!h2 || h2.indexOf('1/18') < 0) {
        say('  FAIL low-share 时 tooltip 应报「1/18 义项」，实际 ' + JSON.stringify(h2));
        ok = false;
    } else if (!h3 || h3.indexOf('没给它标') < 0) {
        say('  FAIL objective 时 tooltip 应说「词典没标褒贬」，实际 ' + JSON.stringify(h3));
        ok = false;
    } else {
        say('  OK   tooltip 三种情况各自说清原因（不是一句「无数据」了事）');
    }

    // ---- 26.10 坏响应兜底：prosody 缺失 / 是字符串 ----
    ex.collocations.value = { word: 'x', available: true, found: true };
    const p1 = ex.collocProsody.value;
    const e1 = ex.collocProsodyEvidence.value;
    const r1 = ex.collocProsodyReasonText.value;
    const d1 = ex.collocProsodyDrivers.value;
    ex.collocations.value = { word: 'x', prosody: 'broken' };
    const p2 = ex.collocProsodyDrivers.value;
    // 兜底结构里 score 本来就是 null（「算不出来」），不能要求它是 number ——
    // 要的是「结构在、usable 是 false」，不是「有个假分数」。
    if (!p1 || typeof p1 !== 'object' || p1.usable !== false || !e1 || !r1
        || !Array.isArray(d1) || !Array.isArray(p2)) {
        say('  FAIL 坏响应没被兜成空结构：' + JSON.stringify([p1, e1, r1])); ok = false;
    } else if (ex.collocProsodyUsable.value !== false) {
        say('  FAIL prosody 是字符串时 usable 必须是 false'); ok = false;
    } else {
        say('  OK   坏响应兜底：prosody 缺失 / 字符串都退回空结构，模板不炸');
    }

    ex.collocations.value = {};
    ex.searchWord.value = '';
}

async function checkWordFreq() {
    say('\n=== 27) 当代词频与两套信号（V11.39）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const mkMember = (o) => Object.assign({
        word: 'cryptography', phonetic: '', meaning: '', shared: ['crypt'],
        score: 1, freq: 0, zipf: null, zipf_band: null, zipf_band_label: null, senses: 2
    }, o || {});

    // ---- 27.1 排序说明必须来自接口，不许前端自己拼 ----
    ex.familySignals.value = {
        ranking: 'zipf+corpus',
        ranking_text: '当代词频 → 书面语料词频 → 义项数',
        zipf: { available: true, total: 184, covered: 25, missing: 159, share: 0.1359 },
        corpus: { available: true, total: 184, covered: 0, missing: 184, share: 0 }
    };
    if (ex.familyRankingText.value !== '当代词频 → 书面语料词频 → 义项数') {
        say('  FAIL 排序说明没取自接口：' + JSON.stringify(ex.familyRankingText.value));
        ok = false;
    } else {
        say('  OK   排序说明由接口下发（前端不存「ranking → 文案」映射表）');
    }

    // ---- 27.2 覆盖率必须报数（这一族 184 个词，只有 25 个有当代词频）----
    const sum1 = ex.familySignalSummary.value;
    if (sum1 !== '共 184 个词 · 当代词频覆盖 25 个') {
        say('  FAIL 覆盖率摘要不对：' + JSON.stringify(sum1)); ok = false;
    } else {
        say('  OK   覆盖率如实报数：' + sum1);
    }

    // ---- 27.3 有 zipf：两位小数 + 档位标签（标签来自响应）----
    const m1 = mkMember({ word: 'cryptography', zipf: 2.91,
                          zipf_band: 'rare', zipf_band_label: '少见' });
    if (ex.familyZipfBadge(m1) !== '2.91' || ex.familyZipfBand(m1) !== '少见') {
        say('  FAIL zipf 徽标不对：' + JSON.stringify(
            [ex.familyZipfBadge(m1), ex.familyZipfBand(m1)])); ok = false;
    } else {
        say('  OK   zipf 2.91 写成「当代 2.91 少见」');
    }
    const t1 = ex.familyZipfTitle(m1);
    if (!/Zipf 2\.91/.test(t1) || t1.indexOf('少见') < 0 || t1.indexOf('不等于出现次数') < 0) {
        say('  FAIL zipf tooltip 说不清口径：' + JSON.stringify(t1)); ok = false;
    } else {
        say('  OK   tooltip 说明 Zipf 不是出现次数');
    }

    // ---- 27.4 **反向约束**：查不到绝不给 0 —— 也不许给 0.00 ----
    const m2 = mkMember({ word: 'cryptozoic', zipf: null });
    const m2z = mkMember({ word: 'cryptozoic', zipf: 0 });      // 后端万一写成 0
    if (ex.familyZipfBadge(m2) !== '' || ex.familyZipfBadge(m2z) !== '') {
        say('  FAIL 查不到/为 0 时不许渲染数字：' + JSON.stringify(
            [ex.familyZipfBadge(m2), ex.familyZipfBadge(m2z)])); ok = false;
    } else {
        say('  OK   查不到（null）与 0 都不渲染数字，不会把「没有」读成「极罕见」');
    }
    if (ex.familyZipfTitle(m2).indexOf('不等于') < 0) {
        say('  FAIL 查不到时的 tooltip 没说「不等于罕见」'); ok = false;
    } else {
        say('  OK   查不到时 tooltip 明确写「不等于罕见」');
    }

    // ---- 27.5 语料次数单独一块，零次不渲染 ----
    //      V11.43：徽标上的「1961」撤掉了（语料已是 Brown+OANC），
    //      但「0 次不渲染」这条不变量没变 —— 不许渲染成「语料 0 次」。
    if (ex.familyBrownBadge(mkMember({ freq: 48 })) !== '48'
        || ex.familyBrownBadge(mkMember({ freq: 0 })) !== '') {
        say('  FAIL 语料徽标不对：' + JSON.stringify(
            [ex.familyBrownBadge(mkMember({ freq: 48 })),
             ex.familyBrownBadge(mkMember({ freq: 0 }))])); ok = false;
    } else {
        say('  OK   48 次渲染成「语料 48 次」，0 次不渲染（不是「语料 0 次」）');
    }
    // 口径必须在 tooltip 里说清是哪个语料，不许留着「1961 年 Brown」的旧说法
    var bt = ex.familyBrownTitle(mkMember({ freq: 48 }));
    if (bt.indexOf('1961') >= 0 || bt.indexOf('OANC') < 0) {
        say('  FAIL 语料 tooltip 还在说 1961 / 没说 OANC：' + JSON.stringify(bt));
        ok = false;
    } else {
        say('  OK   语料 tooltip 写明 Brown+OANC，不再说 1961');
    }

    // ---- 27.6 两个信号都缺时才写「无词频信号」----
    if (ex.familyHasFreq(mkMember({})) !== false
        || ex.familyHasFreq(mkMember({ freq: 3 })) !== true
        || ex.familyHasFreq(mkMember({ zipf: 2.0 })) !== true) {
        say('  FAIL familyHasFreq 判据不对'); ok = false;
    } else {
        say('  OK   两套信号都缺才算「无词频信号」');
    }

    // ---- 27.7 缺库降级：说「未构建」，不许假装覆盖 ----
    ex.familySignals.value = {
        ranking: 'corpus-freq',
        ranking_text: '书面语料词频 → 义项数（当代词频库未构建）',
        zipf: { available: false, total: 184, covered: 0, missing: 184, share: null },
        corpus: { available: true, total: 184, covered: 12, missing: 172, share: 0.0652 }
    };
    const sum2 = ex.familySignalSummary.value;
    if (sum2.indexOf('未构建') < 0 || sum2.indexOf('语料词频覆盖 12 个') < 0) {
        say('  FAIL 缺库时的摘要不对：' + JSON.stringify(sum2)); ok = false;
    } else {
        say('  OK   缺库时摘要说「当代词频库未构建」，并报出语料词频覆盖 12 个');
    }
    // 反向约束：老接口只给 `brown` 键时（V11.42 及更早），这一句必须整个不显示，
    // 不许退化成「语料词频覆盖 0 个」—— 否则「没数据」会被读成「覆盖 0 个」。
    ex.familySignals.value = {
        ranking: 'zipf+brown',
        ranking_text: '当代词频 → 语料词频 → 义项数',
        zipf: { available: true, total: 184, covered: 25, missing: 159, share: 0.1359 },
        brown: { available: true, total: 184, covered: 12, missing: 172, share: 0.0652 }
    };
    const sum3 = ex.familySignalSummary.value;
    if (sum3 !== '共 184 个词 · 当代词频覆盖 25 个') {
        say('  FAIL 老接口（键名 brown）的摘要不该补出语料覆盖：' + JSON.stringify(sum3));
        ok = false;
    } else {
        say('  OK   老接口的 brown 键不再被当成 corpus，摘要不凭空多一段');
    }

    // ---- 27.8 坏响应兜底：signals 缺失 / 字符串都不许让模板炸 ----
    ex.familySignals.value = null;
    if (ex.familyRankingText.value !== '' || ex.familySignalSummary.value !== '') {
        say('  FAIL signals 为空时仍给出文案：' + JSON.stringify(
            [ex.familyRankingText.value, ex.familySignalSummary.value])); ok = false;
    } else {
        say('  OK   signals 缺失时两块文案都为空，模板不炸');
    }
    ex.familySignals.value = 'oops';
    if (ex.familySignalSummary.value !== '') {
        say('  FAIL signals 是字符串时摘要没兜住：' + JSON.stringify(ex.familySignalSummary.value));
        ok = false;
    } else {
        say('  OK   signals 是字符串时兜住（不取 .zipf 直接抛）');
    }
}

async function checkWordNet() {
    say('\n=== 28) 词网义项与义项级反义（V11.40）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const mkSense = (o) => Object.assign({
        sense_key: 'buy%2:40:00::', pos: 'verb', pos_label: '动词', ss_type: 'v',
        satellite: false, sense_no: 1, head: '', gloss: 'obtain by purchase',
        lemmas: ['buy', 'purchase'], examples: [], domains: [], antonyms: []
    }, o || {});

    // ---- 28.1 列表 key 必须用 sense_key（不是自增序号，更不是 offset）----
    const k1 = ex.wordnetSenseKey(mkSense({}));
    if (k1 !== 'buy%2:40:00::') {
        say('  FAIL 列表 key 不是 sense_key：' + JSON.stringify(k1)); ok = false;
    } else {
        say('  OK   列表 key 用 sense_key（不用 offset —— 那是文件字节偏移，跨版本会变）');
    }

    // ---- 28.2 词性中文取自接口，卫星另加标记 ----
    const p1 = ex.wordnetPosText(mkSense({}));
    const p2 = ex.wordnetPosText(mkSense({ ss_type: 's', satellite: true, pos_label: '形容词' }));
    if (p1 !== '动词' || p2 !== '形容词（卫星）') {
        say('  FAIL 词性文案不对：' + JSON.stringify([p1, p2])); ok = false;
    } else {
        say('  OK   词性中文取接口 pos_label；卫星义项另标「（卫星）」');
    }

    // ---- 28.3 三个「义项 1」必须能互相区分（cosy：名词 + 两个卫星）----
    const n1 = ex.wordnetSenseNoText(mkSense({ sense_no: 1, head: '' }));
    const n2 = ex.wordnetSenseNoText(mkSense({ sense_no: 1, head: 'close', ss_type: 's' }));
    const h2 = ex.wordnetHeadText(mkSense({ sense_no: 1, head: 'close' }));
    if (n1 !== '义项 1' || n2 !== '义项 1' || h2 !== '（close 组）') {
        say('  FAIL 义项序号/head 文案不对：' + JSON.stringify([n1, n2, h2])); ok = false;
    } else {
        say('  OK   head 非空时显示成「义项 1（close 组）」，两组不会混成一行');
    }

    // ---- 28.4 反义文案 + **反向约束**：缺义项号时不许编一个数字 ----
    const a1 = ex.wordnetAntText({ word: 'sell', pos_label: '动词', sense_no: 1 });
    const a2 = ex.wordnetAntText({ word: 'sell', pos_label: '动词', sense_no: null });
    if (a1 !== 'sell · 动词 · 义项 1') {
        say('  FAIL 反义文案不对：' + JSON.stringify(a1)); ok = false;
    } else if (a2 !== 'sell · 动词') {
        say('  FAIL 缺义项号时不许编数字：' + JSON.stringify(a2)); ok = false;
    } else {
        say('  OK   反义写成「sell · 动词 · 义项 1」；义项号缺失时就不写（不编 0）');
    }

    // ---- 28.5 截断必须报数 ----
    ex.wordnet.value = { word: 'buy', available: true, found: true, total: 6, shown: 2,
                         truncated: true, senses: [mkSense({}), mkSense({})], stats: {} };
    if (ex.wordnetTruncated.value !== true || ex.wordnetTotal.value !== 6
        || ex.wordnetShown.value !== 2) {
        say('  FAIL 截断没报数：' + JSON.stringify(
            [ex.wordnetTruncated.value, ex.wordnetTotal.value, ex.wordnetShown.value]));
        ok = false;
    } else {
        say('  OK   截断时如实报「共 6 个义项，本次只显示前 2 个」');
    }

    // ---- 28.6 三种空状态互不相同（库没建 / 没收录 / 正常）----
    ex.wordnet.value = { word: 'x', available: false, found: false, reason: 'db-missing' };
    const e1 = ex.wordnetEmptyReason.value;
    ex.wordnet.value = { word: 'x', available: true, found: false, reason: 'not-found' };
    const e2 = ex.wordnetEmptyReason.value;
    ex.wordnet.value = { word: 'buy', available: true, found: true, senses: [mkSense({})] };
    const e3 = ex.wordnetEmptyReason.value;
    if (e1 !== 'db-missing' || e2 !== 'not-found' || e3 !== '') {
        say('  FAIL 空状态没区分：' + JSON.stringify([e1, e2, e3])); ok = false;
    } else {
        say('  OK   库没建 / 词网没收录 / 正常 三种状态分开（不是一句「无数据」）');
    }

    // ---- 28.7 wordnetHasContent 判据 ----
    if (ex.wordnetHasContent.value !== true) {
        say('  FAIL 有义项时 hasContent 应为 true'); ok = false;
    } else {
        ex.wordnet.value = { word: 'buy', available: true, found: false, senses: [] };
        if (ex.wordnetHasContent.value !== false) {
            say('  FAIL 没查到时 hasContent 应为 false'); ok = false;
        } else {
            say('  OK   hasContent 只在 found 且义项非空时为 true');
        }
    }

    // ---- 28.8 坏响应兜底：字符串 / senses 不是数组都不许让模板炸 ----
    ex.wordnet.value = 'oops';
    let bad = '';
    try {
        bad = JSON.stringify([ex.wordnetSenses.value, ex.wordnetTotal.value,
                              ex.wordnetEmptyReason.value, ex.wordnetHasContent.value]);
    } catch (e) { bad = 'THROW:' + e.message; }
    if (bad !== '[0,0,"",false]' && bad !== '[[],0,"",false]') {
        say('  FAIL 字符串响应没兜住：' + bad); ok = false;
    } else {
        say('  OK   wordnet 是字符串时退回空结构（senses=[] total=0），模板不炸');
    }
    ex.wordnet.value = { word: 'buy', available: true, found: true, senses: 'oops', stats: null };
    if (JSON.stringify(ex.wordnetSenses.value) !== '[]'
        || ex.wordnetStats.value.synsets !== 0) {
        say('  FAIL senses 不是数组 / stats 为空时没兜住'); ok = false;
    } else {
        say('  OK   senses 不是数组、stats 缺失时都兜住');
    }

    // ---- 28.9 模板与模块：两套体系并列、不存映射表 ----
    const html = fs.readFileSync(INDEX_HTML, 'utf8');
    const mod = fs.readFileSync(path.join(D, 'wordnet-module.js'), 'utf8');
    // ⚠ 必须钉界面上那句完整文案：'不做对齐' 四个字在 840 行的 HTML 注释里也有，
    // 只查这四个字的话，把界面上那句删掉守卫照样绿（V11.41 假绿 E 项踩过）
    const need = ['按词性并列、<b>不做对齐</b>', '两套体系', 'wordnetSenses',
                  'wordnetAntText(a)', 'wordnetTruncated', 'wordnetEmptyReason'];
    const miss = need.filter(x => html.indexOf(x) < 0);
    if (miss.length) {
        say('  FAIL index.html 缺：' + JSON.stringify(miss)); ok = false;
    } else {
        say('  OK   模板写明「两套体系 / 不做对齐」，义项块 6 个锚点齐全');
    }
    // ---- 28.10 前端不存词性中文 / 领域中文 / 库规模 ----
    // 只查**字符串字面量**：注释里解释「形容词分主体/卫星」是必要的，
    // 不许出现的是把它写成前端自己的文案（`'名词'` 这种硬编码）
    const banned = ["'名词'", '"名词"', "'动词'", '"动词"', "'形容词'", '"形容词"',
                    "'主题领域'", '"主题领域"', "'使用地区'", '107519', '185129'];
    const leak = banned.filter(x => mod.indexOf(x) >= 0);
    if (leak.length) {
        say('  FAIL 前端写死了后端该下发的东西：' + JSON.stringify(leak)); ok = false;
    } else {
        say('  OK   词性/领域/库规模一律由接口下发（前端 0 处硬编码）');
    }
}



async function checkUsPron() {
    say('\n=== 29) 美式读音（CMUdict，V11.41）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const mk = (o) => Object.assign({
        word: 'read', available: true, found: true, reason: '',
        scheme: 'CMUdict 美式 IPA（ARPAbet 转写：三级重音，不标音节点/闪音/长音）',
        scheme_short: '美式', ipa: '/ˈɹɛd/', stress_note: '双主重音照源保留',
        readings: [{ variant: 0, ipa: '/ˈɹɛd/' }, { variant: 1, ipa: '/ˈɹid/' }],
        count: 2, stats: { words: 126052 }
    }, o || {});

    // ---- 29.1 IPA 直接取接口，前端不自己拼 ----
    ex.usPron.value = mk({});
    if (ex.usPronIpa.value !== '/ˈɹɛd/') {
        say('  FAIL 首读音没取接口字段：' + JSON.stringify(ex.usPronIpa.value)); ok = false;
    } else {
        say('  OK   首读音直接取接口 ipa（前端不做任何 ARPAbet → IPA 转写）');
    }

    // ---- 29.2 多读音：只留 variant > 0 的，顺序与内容都对 ----
    const others = ex.usPronOthers.value.map(r => r.ipa);
    if (JSON.stringify(others) !== JSON.stringify(['/ˈɹid/'])) {
        say('  FAIL 其他读法不对：' + JSON.stringify(others)); ok = false;
    } else {
        say('  OK   read 的第二套 /ˈɹid/ 被收进「另有 1 种读法」（不裁剪成一套）');
    }

    // ---- 29.3 **反向约束**：缺 variant 时不许把首读音重复当成「另一种读法」 ----
    ex.usPron.value = mk({ readings: [{ ipa: '/əˈbaʊt/' }, { ipa: '/əˈbaʊt/' }] });
    const dup = ex.usPronOthers.value.length;
    if (dup !== 0) {
        say('  FAIL 缺 variant 时把首读音重复算成了其他读法（' + dup + ' 条）'); ok = false;
    } else {
        say('  OK   读数缺 variant 时不算「其他读法」（不按下标猜，按 variant > 0 判）');
    }

    // ---- 29.4 hasContent：found 但没有 ipa 不算有内容 ----
    ex.usPron.value = mk({ ipa: '' });
    const hc1 = ex.usPronHasContent.value;
    ex.usPron.value = mk({});
    if (hc1 !== false || ex.usPronHasContent.value !== true) {
        say('  FAIL hasContent 判据不对：' + JSON.stringify([hc1, ex.usPronHasContent.value]));
        ok = false;
    } else {
        say('  OK   hasContent 只在 found 且 ipa 非空时为 true（空串不冒充有读音）');
    }

    // ---- 29.5 三种空状态互不相同 ----
    ex.usPron.value = mk({ available: false, found: false, reason: 'db-missing', ipa: '' });
    const e1 = ex.usPronEmptyReason.value;
    ex.usPron.value = mk({ found: false, reason: 'no-entry', ipa: '', readings: [] });
    const e2 = ex.usPronEmptyReason.value;
    ex.usPron.value = mk({ found: false, reason: 'bad-row', ipa: '', readings: [] });
    const e3 = ex.usPronEmptyReason.value;
    ex.usPron.value = mk({});
    const e4 = ex.usPronEmptyReason.value;
    if (e1 !== 'db-missing' || e2 !== 'no-entry' || e3 !== 'bad-row' || e4 !== '') {
        say('  FAIL 空状态没区分：' + JSON.stringify([e1, e2, e3, e4])); ok = false;
    } else {
        say('  OK   库没建 / 词不在库里 / 坏行 / 正常 四种状态分开（不是一句「无数据」）');
    }

    // ---- 29.6 坏响应兜底：字符串 / readings 不是数组都不许炸 ----
    ex.usPron.value = 'oops';
    let bad = '';
    try {
        bad = JSON.stringify([ex.usPronOthers.value.length, ex.usPronCount.value,
                              ex.usPronHasContent.value, ex.usPronEmptyReason.value]);
    } catch (e) { bad = 'THROW:' + e.message; }
    if (bad !== '[0,0,false,""]') {
        say('  FAIL 字符串响应没兜住：' + bad); ok = false;
    } else {
        say('  OK   响应是字符串时退回空结构（others=[] count=0），模板不炸');
    }
    ex.usPron.value = mk({ readings: 'oops', stats: null });
    if (ex.usPronOthers.value.length !== 0 || ex.usPronStats.value.words !== 0) {
        say('  FAIL readings 不是数组 / stats 为空时没兜住'); ok = false;
    } else {
        say('  OK   readings 不是数组、stats 缺失时都兜住');
    }

    // ---- 29.7 模板锚点：与 ECDICT 那行**并列**，不合并 ----
    const html = fs.readFileSync(INDEX_HTML, 'utf8');
    const need = ['uspron-module.js', 'usPronIpa', 'usPronOthers.length',
                  'usPronSchemeShort', 'usPronStressNote', 'usPronEmptyReason'];
    const miss = need.filter(x => html.indexOf(x) < 0);
    if (miss.length) {
        say('  FAIL index.html 缺：' + JSON.stringify(miss)); ok = false;
    } else if (html.split('uspron-row').length - 1 !== 1) {
        say('  FAIL uspron-row 应只有一处'); ok = false;
    } else {
        say('  OK   美式读音自成一「行」，与 ECDICT 的英式音标并列、不合并成一个字段');
    }

    // ---- 29.8 前端代码里 0 个 IPA 字符 / 0 个 ARPAbet token ----
    // 只查代码，不查注释：文件头注释举了 `/ˈɹid/` 与 `D IH1 K ...` 做例子，
    // 连注释一起查等于「不许解释」（V11.40 假绿 E 项同款教训）
    // V11.122：归一化行尾再剥注释 —— 工作区是 CRLF（core.autocrlf），而 JS 里
    // `.` 不匹配 \r，`//.*$` 会吃不到 \r 前的注释尾，注释里的 `ˈ` 泄漏成假 FAIL。
    const mod = fs.readFileSync(path.join(D, 'uspron-module.js'), 'utf8')
        .replace(/\r\n/g, '\n')
        .replace(/\/\*[\s\S]*?\*\//g, '')
        .split('\n').map(l => l.replace(/\/\/.*$/, '')).join('\n');
    const ipaLeak = ['ɪ', 'ʃ', 'ɹ', 'ɚ', 'ʌ', 'ˈ', 'ˌ', 'ŋ', 'θ', 'ð', 'ɔ'].filter(c => mod.indexOf(c) >= 0);
    const arpaLeak = (mod.match(/\b[A-Z]{2}[012]\b/g) || []);
    const numLeak = ['126052', '135166'].filter(x => mod.indexOf(x) >= 0);
    if (ipaLeak.length || arpaLeak.length || numLeak.length) {
        say('  FAIL 前端代码里有音素表/写死的规模：'
            + JSON.stringify([ipaLeak, arpaLeak.slice(0, 5), numLeak]));
        ok = false;
    } else {
        say('  OK   前端代码里 0 个 IPA 字符 / 0 个 ARPAbet token / 0 个写死的库规模');
    }

    // ---- 29.9 中文与体系名一律由接口下发 ----
    const lit = ["'美式'", '"美式"', "'英式'", '"英式"'].filter(x => mod.indexOf(x) >= 0);
    if (lit.length) {
        say('  FAIL 前端写死了体系名（应由 scheme_short 下发）：' + JSON.stringify(lit));
        ok = false;
    } else {
        say('  OK   体系名（美式/英式）由接口 scheme_short 下发，前端 0 处硬编码');
    }

    // ---- 29.10 V11.123：音节切分原样透传 + 档位文案由后端下发 ----
    ex.usPron.value = mk({
        syllables: [{ ipa: 'ˈɹɛd', stress: 'primary' }],
        syllable_count: 1,
        stress_labels: { primary: '主重音', secondary: '次重音', none: '弱读' },
        syllable_note: '按 ARPAbet 元音位置切分'
    });
    const sylLen = ex.usPronSyllables.value.length;
    const sylCnt = ex.usPronSyllableCount.value;
    const labelP = ex.usPronStressLabel('primary');
    const noteOk = ex.usPronSyllableNote.value === '按 ARPAbet 元音位置切分';
    if (sylLen !== 1 || sylCnt !== 1 || labelP !== '主重音' || !noteOk) {
        say('  FAIL 音节透传/档位文案不对：' + JSON.stringify([sylLen, sylCnt, labelP, noteOk]));
        ok = false;
    } else {
        say('  OK   音节原样透传（前端不切分）；档位中文由 stress_labels 下发');
    }

    // ---- 29.11 反向约束：没有 stress_labels 时退回语义 token，**不许前端自己编中文** ----
    ex.usPron.value = mk({ syllables: [{ ipa: 'ˈɹɛd', stress: 'primary' }] });
    const labelFallback = ex.usPronStressLabel('primary');
    if (labelFallback !== 'primary') {
        say('  FAIL 缺 stress_labels 时没退回 token（说明前端存了文案表）：'
            + JSON.stringify(labelFallback));
        ok = false;
    } else {
        say('  OK   缺 stress_labels 时退回 token primary —— 前端确实没有文案表');
    }

    // ---- 29.12 坏响应兜底：syllables 不是数组时不炸 ----
    ex.usPron.value = mk({ syllables: 'oops', syllable_count: null, stress_labels: 'oops' });
    let sylBad = '';
    try {
        sylBad = JSON.stringify([ex.usPronSyllables.value.length,
                                 ex.usPronSyllableCount.value,
                                 ex.usPronStressLabel('none')]);
    } catch (e) { sylBad = 'THROW:' + e.message; }
    if (sylBad !== '[0,0,"none"]') {
        say('  FAIL syllables/stress_labels 是字符串时没兜住：' + sylBad); ok = false;
    } else {
        say('  OK   syllables 非数组、stress_labels 非对象时都退回空结构');
    }

    // ---- 29.13 模板锚点：音节条真在 index.html 里 ----
    const sylNeed = ['uspron-syllables', 'usPronSyllables', 'usPronStressLabel',
                     'usPronSyllableCount', 'usPronSyllableNote'];
    const sylMiss = sylNeed.filter(x => html.indexOf(x) < 0);
    if (sylMiss.length) {
        say('  FAIL index.html 缺音节条锚点：' + JSON.stringify(sylMiss)); ok = false;
    } else {
        say('  OK   音节条（着色 + 重音提示）已挂进模板');
    }
}

async function checkOriginLine() {
    say('\n=== 33) 跨语言来源两行（V11.71，T10 第 11 项）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    // ---- 33.1 正常：两行都取到，路径必须穿过 metadata 那一层 ----
    ex.wordInfo.value = { word: 'biology', metadata: { origin: {
        direct_text: '借自 新拉丁语 biologia',
        cognate_text: '同源 希腊语 βιολογία · 法语 biologie'
    } } };
    if (ex.originDirectText.value !== '借自 新拉丁语 biologia') {
        say('  FAIL 直接来源没取到：' + JSON.stringify(ex.originDirectText.value)); ok = false;
    } else if (ex.originCognateText.value !== '同源 希腊语 βιολογία · 法语 biologie') {
        say('  FAIL 同源那行没取到：' + JSON.stringify(ex.originCognateText.value)); ok = false;
    } else {
        say('  OK   两行都从 metadata.origin 取到（层级正确，未错取到顶层）');
    }

    // ---- 33.2 没有 origin 字段：两行都空、整块不显示 ----
    ex.wordInfo.value = { word: 'computer', metadata: {} };
    if (ex.originDirectText.value !== '' || ex.originCognateText.value !== ''
        || ex.originHasContent.value !== false) {
        say('  FAIL 没有 origin 时没退回空：'
            + JSON.stringify([ex.originDirectText.value, ex.originCognateText.value,
                              ex.originHasContent.value]));
        ok = false;
    } else {
        say('  OK   没有 origin 字段 → 两行都空、originHasContent=false（区块不显示）');
    }

    // ---- 33.3 **反向约束**：只有同源、没有直接来源时，整块仍要显示 ----
    // 实测 12,685 个词形只有 cog 一支；若闸门写成「必须有直接来源」，这批会全部消失
    ex.wordInfo.value = { word: 'x', metadata: { origin: {
        direct_text: '', cognate_text: '同源 德语 frei' } } };
    if (ex.originHasContent.value !== true) {
        say('  FAIL 只有同源那行时整块被判定为空（这批词会全部不显示）'); ok = false;
    } else {
        say('  OK   只有同源一行时 originHasContent 仍为 true（不要求必须有直接来源）');
    }

    // ---- 33.4 响应形状异常不许炸 ----
    let bad = '';
    try {
        ex.wordInfo.value = null;
        bad = JSON.stringify([ex.originDirectText.value, ex.originCognateText.value,
                              ex.originHasContent.value]);
        ex.wordInfo.value = 'oops';
        bad += '|' + String(ex.originDirectText.value);
        ex.wordInfo.value = { metadata: { origin: 'oops' } };
        bad += '|' + String(ex.originCognateText.value);
    } catch (e) { bad = 'THROW:' + e.message; }
    if (bad !== '["","",false]||') {
        say('  FAIL 响应形状异常时没兜住：' + bad); ok = false;
    } else {
        say('  OK   wordInfo 为 null / 字符串 / origin 为字符串时都退回空串，模板不炸');
    }

    // ---- 33.5 模板锚点 ----
    const html = fs.readFileSync(INDEX_HTML, 'utf8');
    const need = ['origin-module.js', 'originDirectText', 'originCognateText',
                  'originHasContent'];
    const miss = need.filter(x => html.indexOf(x) < 0);
    if (miss.length) {
        say('  FAIL index.html 缺：' + JSON.stringify(miss)); ok = false;
    } else if (html.split('class="origin-line').length - 1 !== 2) {
        say('  FAIL origin-line 应恰好两处（直接来源 / 同源）'); ok = false;
    } else {
        say('  OK   两行各自一个 origin-line，各带 v-if（空行不会露出来）');
    }
}

async function checkDegreeScale() {
    say('\n=== 34) 程度级阶面板（V11.73，T10 第 9 项）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const chain = (self) => ({
        source: 'wilkinson', source_label: 'Wilkinson 2018',
        n_levels: 5, index: self, position_text: '第 ' + (self + 1) + ' 档 / 共 5 档',
        levels: [
            { rank: 0, forms: ['big'], is_self: self === 0 },
            { rank: 1, forms: ['large'], is_self: false },
            { rank: 2, forms: ['huge'], is_self: false },
            { rank: 3, forms: ['enormous'], is_self: false },
            { rank: 4, forms: ['gigantic'], is_self: false }
        ]
    });

    // ---- 34.1 正常：3 条链、说明与「另有 N 条」直接透传 ----
    ex.wordInfo.value = { word: 'big', metadata: { degree_scale: {
        available: true, note: '档位从左到右程度依次加深；三套来源各自独立标注',
        count: 3, total: 6, more_text: '另有 3 条',
        chains: [chain(0), chain(1), chain(2)]
    } } };
    if (ex.degreeScaleChains.value.length !== 3) {
        say('  FAIL 应取到 3 条链，实际 ' + ex.degreeScaleChains.value.length); ok = false;
    } else if (ex.degreeScaleHasContent.value !== true) {
        say('  FAIL 有链时 degreeScaleHasContent 应为 true'); ok = false;
    } else if (ex.degreeScaleMoreText.value !== '另有 3 条') {
        say('  FAIL 「另有 N 条」没透传：' + JSON.stringify(ex.degreeScaleMoreText.value)); ok = false;
    } else if (ex.degreeScaleNote.value.indexOf('档位') < 0) {
        say('  FAIL 总说明没透传（note 应由后端给）'); ok = false;
    } else {
        say('  OK   3 条链 + note + 「另有 3 条」全部从 metadata.degree_scale 取到');
    }

    // ---- 34.2 没有这个字段：不显示（绝大多数词都是这样，库只覆盖 447 个词形）----
    ex.wordInfo.value = { word: 'computer', metadata: {} };
    if (ex.degreeScaleChains.value.length !== 0 || ex.degreeScaleHasContent.value !== false
        || ex.degreeScaleMoreText.value !== '') {
        say('  FAIL 没有 degree_scale 时没退回空：'
            + JSON.stringify([ex.degreeScaleChains.value.length,
                              ex.degreeScaleHasContent.value, ex.degreeScaleMoreText.value]));
        ok = false;
    } else {
        say('  OK   没有 degree_scale 字段 → 空链、区块不显示（不写「暂无」）');
    }

    // ---- 34.3 **反向约束**：available=true 但 chains 为空，也不许显示空壳 ----
    ex.wordInfo.value = { word: 'x', metadata: { degree_scale: {
        available: true, count: 0, total: 0, more_text: '', chains: [] } } };
    if (ex.degreeScaleHasContent.value !== false) {
        say('  FAIL chains 为空时仍判定有内容（会露一个空面板）'); ok = false;
    } else {
        say('  OK   chains 为空 → 判定无内容（闸门看的是链、不是 available）');
    }

    // ---- 34.4 形状异常不许炸（`chains` 是字符串时 `|| []` 兜不住）----
    let bad = '';
    try {
        ex.wordInfo.value = null;
        bad = String(ex.degreeScaleHasContent.value);
        ex.wordInfo.value = 'oops';
        bad += '|' + String(ex.degreeScaleChains.value.length);
        ex.wordInfo.value = { metadata: { degree_scale: 'oops' } };
        bad += '|' + String(ex.degreeScaleHasContent.value);
        ex.wordInfo.value = { metadata: { degree_scale: { chains: 'oops' } } };
        bad += '|' + String(ex.degreeScaleChains.value.length)
             + '|' + String(ex.degreeScaleHasContent.value);
    } catch (e) { bad = 'THROW:' + e.message; }
    if (bad !== 'false|0|false|0|false') {
        say('  FAIL 形状异常时没兜住：' + bad); ok = false;
    } else {
        say('  OK   wordInfo 为 null / 字符串 / degree_scale 为字符串 / chains 为字符串都不炸');
    }

    // ---- 34.5 点自己不发请求（同名短路）----
    ex.wordInfo.value = { word: 'big', metadata: { degree_scale: { chains: [chain(0)] } } };
    try {
        ex.searchWord.value = 'big';
        ex.openDegreeWord('big');
        if (ex.searchWord.value !== 'big') {
            say('  FAIL 点自己把查询词改掉了：' + JSON.stringify(ex.searchWord.value)); ok = false;
        } else {
            say('  OK   点链上就是当前词时短路（不重复发一次 handleSearch）');
        }
    } catch (e) { say('  FAIL 34.5 抛错: ' + e.message); ok = false; }

    // ---- 34.6 **铁律 12**：源名映射表不许出现在前端 ----
    // ⚠️ 先把**注释**剥掉再查：本模块头部正举着 `deMelo 2013` / `Cocos 2018（众包）`
    //    当例子说明「源名在后端」。不剥注释，这条守卫会把讲解当成违规
    //    （V11.72 的 `_ZIPF_DB or …` 就是这个假红，那次是改成 token 级匹配）。
    const mod = fs.readFileSync(path.join(D, 'degree-scale-module.js'), 'utf8')
        .replace(/\/\*[\s\S]*?\*\//g, '')
        .replace(/^\s*\/\/.*$/gm, '');
    const leaks = ['demelo', 'crowd', 'wilkinson'].filter(x => mod.toLowerCase().indexOf(x) >= 0);
    if (leaks.length) {
        say('  FAIL 前端出现源名（应由后端 source_label 下发）：' + JSON.stringify(leaks));
        ok = false;
    } else if (mod.indexOf('total -') >= 0 || mod.indexOf('- count') >= 0) {
        say('  FAIL 前端自己算「另有 N 条」（截断时会算错，应由后端 more_text 下发）');
        ok = false;
    } else if (mod.indexOf('handleSearch') < 0) {
        say('  FAIL 点击跳转没接 handleSearch'); ok = false;
    } else {
        say('  OK   源名与「另有 N 条」全在后端，前端 0 处映射表 / 0 处减法（已剥注释）');
    }

    // ---- 34.7 模板锚点 ----
    const html = fs.readFileSync(INDEX_HTML, 'utf8');
    const need = ['degree-scale-module.js', 'degreeScaleChains', 'degreeScaleHasContent',
                  'degreeScaleNote', 'degreeScaleMoreText', 'openDegreeWord'];
    const miss = need.filter(x => html.indexOf(x) < 0);
    if (miss.length) {
        say('  FAIL index.html 缺：' + JSON.stringify(miss)); ok = false;
    } else if (html.indexOf('degree-levels') < 0 || html.indexOf("'degree-level'") < 0) {
        // 外层容器是 `class="degree-levels"`、每一档是 `:class="['degree-level', …]"` ——
        // 一个是静态 class、一个是绑定数组里的字面量，不能用同一种写法数
        say('  FAIL 档位缺两层 class（外层 degree-levels / 每档 degree-level）'); ok = false;
    } else {
        say('  OK   模板锚点齐全，档位两层 class 都在');
    }
}

async function checkRelationTruncation() {
    say('\n=== 30) 关系列表的分页与报数（V11.47）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const mk = (count) => {
        const arr = [];
        for (let i = 0; i < count; i++) {
            arr.push({ target: 'w' + i, relation_type: 'derivation', sources: ['kaikki'], refs: [] });
        }
        return { word: 'x', relations_by_source: { kaikki: { '语义关系': { '派生': { '专类': arr } } } } };
    };

    // ---- 30.1 默认每类只渲染 30 条，**但必须把剩下的条数算出来** ----
    ex.wordInfo.value = mk(45);
    const got = ex.getRelationItems('derivation').length;
    if (got !== 45) {
        say('  FAIL 扁平项应为 45 条，实际 ' + got); ok = false;
    } else if (ex.relationLimitOf('derivation') !== 30) {
        say('  FAIL 默认上限应为 30，实际 ' + ex.relationLimitOf('derivation')); ok = false;
    } else if (ex.relationHiddenCount('derivation') !== 15) {
        say('  FAIL 被隐藏的条数应为 15，实际 ' + ex.relationHiddenCount('derivation')); ok = false;
    } else {
        say('  OK   45 条里先渲染 30 条，并报出「还剩 15 条」（不再是静默截断）');
    }

    // ---- 30.2 展开后必须真的全放出来，且隐藏数归零 ----
    ex.expandRelationType('derivation');
    if (ex.relationLimitOf('derivation') !== 45) {
        say('  FAIL 展开后上限应为 45，实际 ' + ex.relationLimitOf('derivation')); ok = false;
    } else if (ex.relationHiddenCount('derivation') !== 0) {
        say('  FAIL 展开后不该再有隐藏条数，实际 ' + ex.relationHiddenCount('derivation')); ok = false;
    } else {
        say('  OK   展开后上限 = 全量 45，隐藏数归零');
    }

    // ---- 30.3 上限必须**按类型**独立：展开派生词不该把别的类型也撑开 ----
    if (ex.relationLimitOf('synonym') !== 30) {
        say('  FAIL 未展开的类型仍应是 30，实际 ' + ex.relationLimitOf('synonym')); ok = false;
    } else {
        say('  OK   上限按 relation_type 独立（展开一个类型不影响另一个）');
    }

    // ---- 30.4 模板层：三处视图都必须走同一对函数，且**任何**数字字面量截断都不许留 ----
    const tpl = fs.readFileSync(INDEX_HTML, 'utf8');
    const literal = tpl.match(/\.slice\(0,\s*\d+\)/g) || [];
    const nLimit = (tpl.match(/relationLimitOf\(/g) || []).length;
    const nHidden = (tpl.match(/relationHiddenCount\(/g) || []).length;
    if (literal.length) {
        say('  FAIL 模板里仍有数字字面量截断 ' + JSON.stringify(literal) + '（上限应由 relationLimitOf 下发）');
        ok = false;
    } else if (tpl.indexOf('relationHiddenCount(type)') < 0) {
        say('  FAIL 「按类型」视图没有报出被隐藏的条数（铁律 2：隐藏必须报数）'); ok = false;
    } else if (nLimit < 3 || nHidden < 3) {
        // 三个视图（category / type / source）各要一处 —— 只修一个视图，
        // 换个视图照样静默少一截（V11.47 第一版就漏了另外两个）。
        say('  FAIL 只有 ' + nLimit + ' 处取上限 / ' + nHidden + ' 处报数，三个视图没覆盖全');
        ok = false;
    } else {
        say('  OK   三个视图（大类/类型/数据源）都用 relationLimitOf 取上限、都报出剩余条数，'
            + '模板 0 处数字字面量截断');
    }
}

// ==================== V11.48：图谱椭圆环布局 ====================
// 钉的是「图谱不再竖着长成一条」这件事。实测：take 图 51 个节点，cose 收敛出 820×2056
// 的竖条（长宽比 0.40），面板 761×411（1.85），fit 后 zoom 0.171、字号 ≈2.9px、
// 横向只用掉 15.8%。改法是星形图按容器长宽比摆椭圆环，k 取「放得下的最大个数」，
// 放不下的只隐藏并报数。
//
// ⚠️ 这里的重叠是**独立复算**的（只用返回的坐标 + 相同宽度重新判一遍），
//    不调用被测函数内部那套判据 —— 否则判据本身写错时，两边一起错、一起绿。
function checkGraphRingLayout() {
    say('\n=== 31) 图谱椭圆环布局（V11.48）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return false; }
    if (typeof ex.computeRingLayout !== 'function') {
        say('  FAIL 没暴露 computeRingLayout —— 布局判定不可复算，只能在浏览器里肉眼看'); ok = false;
        return false;
    }

    const NODE_H = (typeof GRAPH_CONFIG !== 'undefined' && GRAPH_CONFIG.nodeHeight) || 32;
    const GAP = (typeof GRAPH_CONFIG !== 'undefined' && GRAPH_CONFIG.ringGap) || 0;
    const CW = 761, CH = 411, PAD = 30;
    const CONT_AR = CW / CH;

    // 独立复算重叠：不碰被测函数的判据，只拿坐标和宽度重算一遍
    const countOverlap = (positions, widths, hub, gap) => {
        const boxes = [{ x: 0, y: 0, w: hub.width, h: hub.height }];
        for (let i = 0; i < positions.length; i++) {
            boxes.push({ x: positions[i].x, y: positions[i].y, w: widths[i], h: NODE_H });
        }
        let n = 0;
        for (let i = 0; i < boxes.length; i++) {
            for (let j = i + 1; j < boxes.length; j++) {
                const A = boxes[i], B = boxes[j];
                // 独立复算时**不留 gap**：只要真的压上了就必须算重叠（比被测判据更严）
                if (Math.abs(A.x - B.x) < (A.w + B.w) / 2
                    && Math.abs(A.y - B.y) < (A.h + B.h) / 2) n++;
            }
        }
        return n;
    };
    const bboxOf = (positions, widths, hub) => {
        let x1 = -hub.width / 2, x2 = hub.width / 2, y1 = -hub.height / 2, y2 = hub.height / 2;
        for (let i = 0; i < positions.length; i++) {
            x1 = Math.min(x1, positions[i].x - widths[i] / 2);
            x2 = Math.max(x2, positions[i].x + widths[i] / 2);
            y1 = Math.min(y1, positions[i].y - NODE_H / 2);
            y2 = Math.max(y2, positions[i].y + NODE_H / 2);
        }
        return { w: x2 - x1, h: y2 - y1 };
    };
    const fitZoom = (bb) => Math.min((CW - 2 * PAD) / bb.w, (CH - 2 * PAD) / bb.h);

    // ---- 31.1 真实形状：50 个叶子，宽度按实测分布（最长三条是习语，440/370/310，
    //          其余 60~180 循环）。三条宽节点**故意错开**放 —— 现实里它们分属不同类型的
    //          关系，不会全挤在一个角度上；连号摆反而是个人造的最坏情况，不该拿来当基准。
    const widths = [];
    const cycle = [60, 90, 110, 130, 150, 170];
    for (let i = 0; i < 50; i++) widths.push(cycle[i % cycle.length]);
    widths[3] = 440; widths[21] = 370; widths[40] = 310;
    const hub = { width: 120, height: NODE_H + 10 };
    const r1 = ex.computeRingLayout({
        width: CW, height: CH, pad: PAD, hub,
        leaves: widths.map((w, i) => ({ id: 'L' + i, width: w }))
    });
    const placedW1 = widths.slice(0, r1.k);
    const ov1 = countOverlap(r1.positions, placedW1, hub, GAP);
    const bb1 = bboxOf(r1.positions, placedW1, hub);
    const z1 = fitZoom(bb1);

    if (!(r1.k >= 10)) {
        say('  FAIL 真实形状只画出 ' + r1.k + ' 个节点 —— 「至少 10 个」是这条改动的存在意义'
            + '（再少不如不做图，直接看关系列表）'); ok = false;
    } else if (r1.hidden !== 50 - r1.k) {
        say('  FAIL 账对不上：共 50 个，画了 ' + r1.k + ' 个，却报 hidden=' + r1.hidden); ok = false;
    } else if (ov1 !== 0) {
        say('  FAIL 画出来的 ' + r1.k + ' 个节点里有 ' + ov1 + ' 对重叠（环上摆不下就该少画几个）'); ok = false;
    } else if (z1 < 0.6) {
        say('  FAIL 拟合后 zoom 只有 ' + z1.toFixed(3) + '（要求 ≥0.60；旧 cose 是 0.171，'
            + '这条断言的意义就是「别再退回那条竖线」）'); ok = false;
    } else if (bb1.w / bb1.h < CONT_AR * 0.7 || bb1.w / bb1.h > CONT_AR * 1.5) {
        say('  FAIL 内容长宽比 ' + (bb1.w / bb1.h).toFixed(2) + ' 离面板 ' + CONT_AR.toFixed(2)
            + ' 太远 —— 又变成竖条/横条了'); ok = false;
    } else {
        say('  OK   真实形状：画 ' + r1.k + '/50 个、0 重叠、长宽比 ' + (bb1.w / bb1.h).toFixed(2)
            + '（面板 ' + CONT_AR.toFixed(2) + '）、zoom ' + z1.toFixed(3));
    }

    // ---- 31.2 反方向的约束：小图 + 窄节点时**一个都不许藏** ----
    const small = [];
    for (let i = 0; i < 8; i++) small.push({ id: 'S' + i, width: 100 });
    const r2 = ex.computeRingLayout({ width: CW, height: CH, pad: PAD, hub, leaves: small });
    if (r2.k !== 8 || r2.hidden !== 0) {
        say('  FAIL 8 个 100px 的窄节点本来放得下，却画了 ' + r2.k + ' 个、hidden=' + r2.hidden
            + '（「少画几个」不能变成默认行为）'); ok = false;
    } else if (countOverlap(r2.positions, small.map(s => s.width), hub, GAP) !== 0) {
        say('  FAIL 窄节点算例里也出现了重叠'); ok = false;
    } else {
        say('  OK   窄节点小图：8/8 全画，0 重叠（不会为了好看而无故藏数据）');
    }

    // ---- 31.3 容器被压窄时必须真的少画（钉住「它确实在判重叠」） ----
    const wide = [];
    for (let i = 0; i < 20; i++) wide.push({ id: 'W' + i, width: 200 });
    const r3 = ex.computeRingLayout({ width: 240, height: 160, pad: PAD, hub, leaves: wide });
    if (r3.k >= 20) {
        say('  FAIL 240×160 的容器放 20 个 200px 节点，居然判成「全放得下」——'
            + '重叠判据没起作用，等于把整条逻辑空转了'); ok = false;
    } else if (r3.k < 1) {
        say('  FAIL 一个都没画（画白板比略微溢出更糟）'); ok = false;
    } else if (countOverlap(r3.positions, wide.slice(0, r3.k).map(w => w.width), hub, GAP) !== 0) {
        say('  FAIL 窄容器里保留下来的 ' + r3.k + ' 个仍有重叠'); ok = false;
    } else {
        say('  OK   窄容器：20 个只画 ' + r3.k + ' 个（确实在按宽度判重叠，不是无脑全画）');
    }

    // V11.111：按**位置**判「复位在布局之前」，不按相邻三行判（见下面那段注释）。
    function resetBeforeLayout(src) {
        const rs = src.indexOf('var runLayout = function()');
        const disp = src.indexOf("style('display', 'element');\n"
            + "            if (ctx.graphStats) ctx.graphStats.ringHidden = 0;");
        const hub = src.indexOf('var hubId = starHubId();');
        return rs >= 0 && disp > rs && hub > disp;
    }

    // ---- 31.4 被藏的节点必须真的报出来，且每次重排要先复位 ----
    const tpl = fs.readFileSync(INDEX_HTML, 'utf8');
    // V11.104：归一化行尾再比对 —— 本节的判据是**带 \n 的多行精确锚点**，
    // 而 checkout 之后工作区是 CRLF（core.autocrlf），不归一的话「新克隆一份」这条必红。
    const src = fs.readFileSync(path.join(__dirname, '..', 'frontend/vue_latest/js/graph-module.js'), 'utf8')
        .replace(/\r\n/g, '\n');
    if (tpl.indexOf('graphStats.ringHidden > 0') < 0) {
        say('  FAIL 模板里没报 ringHidden —— 被藏起来的关系词就成了静默隐藏（铁律 2）'); ok = false;
    } else if (src.indexOf('ctx.graphStats.ringHidden = res.hidden') < 0) {
        say('  FAIL graph-module 没把 hidden 写进 ringHidden'); ok = false;
    } else if (!resetBeforeLayout(src)) {
        // V11.111：原来这里钉的是「复位那两行 + 空行 + var hubId = starHubId()」**紧挨着**。
        // 那是把「格式化」当成了「性质」—— 中间插一行别的布局分支（径向）就打碎了，
        // 于是守卫开始禁止 runLayout 长脑子。改成判**顺序**：复位必须在任何布局分支之前。
        say('  FAIL 重排前没有把上一轮 display:none 的节点复位 —— 换词后它们会「在图里但看不见」');
        ok = false;
    } else if (src.indexOf('applyStarRingLayout(hubId)') < 0) {
        say('  FAIL runLayout 里没有走星形环布局（改动被摘掉了？）'); ok = false;
    } else {
        say('  OK   顶栏报出未画的个数；重排前复位 display，星形环布局确实挂在 runLayout 上');
    }

    return true;
}

// ==================== V11.63：翻译三态与请求闸门 ====================
// 动机：V11.3 起 `showBilingual` 只是**显示开关** —— 换词时 translateDetailContent()
// 是无条件调用的，把它关掉只是把中文藏起来，请求照发（实测每换一次词 7 条：
// 4 条可见释义 + 2 条例句 + 1 条词源）。V11.63 把「显示」与「请求」拆开。
// 本节钉住：
//   32.1 按需（默认）：换词 0 请求；点「翻译本词」才请求；收起 / 再展开不重复请求
//   32.2 总是：换词即请求
//   32.3 关：不请求不显示，但按钮一次点击就回到「按需」并立刻翻译（能力常驻）
//   32.4 模式落 localStorage；非法值不许改状态
//   32.5 词性中文来自后端 pos_labels，查不到就原样显示那个码（不猜）
async function checkTranslateMode() {
    say('\n=== 32) 翻译三态与请求闸门（V11.63）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const KEY = 'etymology_translate_mode';
    const sent = [];
    const json = (body) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });

    const wordPayload = () => ({
        word: 'happy',
        metadata: {
            merged: {
                pos_list: ['adj'],
                pos_labels: ['形容词'],
                definitions: [
                    { pos: 'adj', text: 'Feeling pleasure and enjoyment.' },
                    { pos: 'adj', text: 'Fortunate; lucky.' }
                ],
                examples: ['She was happy to see him.'],
                etymology_text: 'From Middle English happy.'
            },
            entries: [{ source: 'kaikki', pos: ['adj'], pos_labels: ['形容词'],
                        pos_rank: 0, def_indices: [0, 1] }]
        },
        sources: {},
        relations_by_source: {},
        relations_flat: {}
    });

    // 空壳响应：handleSearch 还会顺手拉搭配 / 共现 / ECDICT，给它们一个合法空形状，
    // 免得本节被不相干的模块报错干扰（本节只数 /api/translate）。
    const emptyOk = () => ({
        success: true, items: [], data: [], relations: [], sources: {}, stats: {},
        meta: {}, total: 0, relations_by_source: {}, relations_flat: {}
    });

    global.fetch = (url, opts) => {
        const u = String(url);
        if (u.indexOf('/api/translate') !== -1) {
            const text = (opts && opts.body) ? JSON.parse(opts.body).text : '';
            sent.push(text);
            return json({ translation: 'zh:' + text, success: true, source: 'stub' });
        }
        if (u.indexOf('/api/word/') !== -1) return json(wordPayload());
        return json(emptyOk());
    };

    const settle = async () => { for (let i = 0; i < 8; i++) await new Promise((r) => setTimeout(r, 0)); };
    // 「换一次词」= 换上词条 + 复位缓存 + 走闸门。这三步就是 handleSearch 里跟翻译相关的
    // 全部动作；handleSearch 后面还牵着图谱渲染（无头里是桩），所以这里直接调闸门函数，
    // 「闸门确实挂在 handleSearch 上」由 32.0 静态钉住（行为 + 位置两头都验）。
    const load = async () => {
        sent.length = 0;
        ex.wordInfo.value = wordPayload();
        ex.resetDetailTranslation();
        ex.applyTranslateModeOnWordLoad();
        await settle();
    };

    // ---- 32.0 闸门必须真的挂在 handleSearch 上（位置断言） ----
    try {
        const src = fs.readFileSync(path.join(__dirname, '..', 'frontend/vue_latest/js/app.js'), 'utf8');
        const i = src.indexOf('var handleSearch = function');
        const j = i >= 0 ? src.indexOf('\n        };', i) : -1;
        const seg = (i >= 0 && j > i) ? src.slice(i, j) : '';
        if (!seg) {
            say('  FAIL 找不到 handleSearch 的函数体（源码改了形状？）'); ok = false;
        } else if (seg.indexOf('applyTranslateModeOnWordLoad()') < 0) {
            say('  FAIL handleSearch 没调 applyTranslateModeOnWordLoad() —— 闸门没挂上换词路径');
            ok = false;
        } else if (seg.indexOf('translateDetailContent()') >= 0) {
            say('  FAIL handleSearch 里仍有裸的 translateDetailContent() —— 换词会绕开闸门');
            ok = false;
        } else {
            say('  OK   闸门挂在 handleSearch 上（且没有裸调用绕过它）');
        }
    } catch (e) { say('  FAIL 32.0 抛错: ' + e.message); ok = false; }

    // ---- 32.1 按需：换词不请求；点了才请求；收起/再开不重复请求 ----
    try {
        ex.setTranslateMode('ondemand');
        await load();
        if (sent.length !== 0) {
            say('  FAIL 按需模式换词就发了 ' + sent.length + ' 条翻译请求（闸门没生效）'); ok = false;
        } else if (ex.showBilingual.value !== false) {
            say('  FAIL 按需模式没点就显示了中文栏'); ok = false;
        } else {
            say('  OK   按需：换词 0 请求，中文栏默认不显示');
        }

        ex.onTranslateButton();
        await settle();
        const first = sent.length;
        if (first !== 4) {
            say('  FAIL 点「翻译本词」应翻 4 条（2 释义 + 1 例句 + 1 词源），实际 ' + first); ok = false;
        } else if (ex.showBilingual.value !== true) {
            say('  FAIL 点了之后中文栏仍未显示'); ok = false;
        } else {
            say('  OK   按需：点一下翻 4 条，中文栏出现');
        }

        ex.onTranslateButton();       // 收起
        await settle();
        if (sent.length !== first) {
            say('  FAIL 收起中文时又发了 ' + (sent.length - first) + ' 条请求'); ok = false;
        }
        if (ex.showBilingual.value !== false) {
            say('  FAIL 收起后中文栏仍显示'); ok = false;
        }
        ex.onTranslateButton();       // 再展开（译文已缓存）
        await settle();
        if (sent.length !== first) {
            say('  FAIL 再展开时重复请求了 ' + (sent.length - first) + ' 条（缓存没起作用）'); ok = false;
        } else {
            say('  OK   按需：收起 / 再展开都不重复请求（缓存有效）');
        }
    } catch (e) { say('  FAIL 32.1 抛错: ' + e.message); ok = false; }

    // ---- 32.2 总是：换词即请求 ----
    try {
        ex.setTranslateMode('always');
        await load();
        if (sent.length !== 4) {
            say('  FAIL 总是模式换词后应翻 4 条，实际 ' + sent.length); ok = false;
        } else if (ex.showBilingual.value !== true) {
            say('  FAIL 总是模式换词后中文栏没显示'); ok = false;
        } else {
            say('  OK   总是：换词即翻 4 条');
        }
    } catch (e) { say('  FAIL 32.2 抛错: ' + e.message); ok = false; }

    // ---- 32.3 关：不请求不显示；但一次点击就能回到可用 ----
    try {
        ex.setTranslateMode('off');
        await load();
        if (sent.length !== 0) {
            say('  FAIL 关闭模式仍发了 ' + sent.length + ' 条请求'); ok = false;
        } else if (ex.showBilingual.value !== false) {
            say('  FAIL 关闭模式仍显示了中文栏'); ok = false;
        } else {
            say('  OK   关：换词 0 请求、中文栏不显示');
        }
        ex.onTranslateButton();
        await settle();
        if (ex.translateMode.value !== 'ondemand') {
            say('  FAIL 关闭模式点按钮后应切到 ondemand，实际 ' + ex.translateMode.value); ok = false;
        } else if (sent.length === 0) {
            say('  FAIL 关闭模式点按钮后没有立刻翻译（能力被「关」死了）'); ok = false;
        } else if (ex.showBilingual.value !== true) {
            say('  FAIL 关闭模式点按钮后中文栏仍不显示'); ok = false;
        } else {
            say('  OK   关 ≠ 删除：一次点击回到按需并立刻翻译 ' + sent.length + ' 条');
        }
    } catch (e) { say('  FAIL 32.3 抛错: ' + e.message); ok = false; }

    // ---- 32.4 模式落 localStorage；非法值不许改状态 ----
    try {
        ex.setTranslateMode('always');
        const stored = global.localStorage.getItem(KEY);
        ex.setTranslateMode('bogus-not-a-mode');
        if (stored !== 'always') {
            say('  FAIL 模式没写进 localStorage，实际 ' + JSON.stringify(stored)); ok = false;
        } else if (ex.translateMode.value !== 'always') {
            say('  FAIL 非法模式值把状态改成了 ' + ex.translateMode.value); ok = false;
        } else {
            say('  OK   模式落盘（' + KEY + '=' + stored + '），非法值被忽略');
        }
    } catch (e) { say('  FAIL 32.4 抛错: ' + e.message); ok = false; }

    // ---- 32.5 词性中文：来自后端 pos_labels，查不到原样显示 ----
    try {
        const zh = ex.posZh('adj');
        const unknown = ex.posZh('encl');
        if (zh !== '形容词') {
            say('  FAIL 词性 adj 应显示「形容词」，实际 ' + JSON.stringify(zh)); ok = false;
        } else if (unknown !== 'encl') {
            say('  FAIL 没有中文标签的词性应原样显示，实际 ' + JSON.stringify(unknown)); ok = false;
        } else {
            say('  OK   词性中文来自后端（adj → 形容词），没有标签就原样显示');
        }
    } catch (e) { say('  FAIL 32.5 抛错: ' + e.message); ok = false; }

    // 复位到默认，别把模式漏给后面
    ex.setTranslateMode('ondemand');
}

// ============================================================================
// 35) AI 设置弹窗（V11.79）
// ----------------------------------------------------------------------------
// 这一节只验**前端行为**（后端契约变化由 tests/check_ai_modes.py 管）：
//   35.1 打开即读配置：GET /api/ai/config，表单被填上，**apiKey 始终为空**
//   35.2 key 不回填：后端说 key_set=true 时页面只显示**固定掩码**，拿不到真 key
//   35.3 保存：POST 只带非空字段 + 敲了才带 api_key；保存后 apiKey 清空、keySet=true
//   35.4 在线留空时 body 里**不出现 online**（后端拒绝空 model，发了就 400）
//   35.5 测试连接：persist=false（**不许写盘**），结果逐后端翻译成行，且 testApplied=true
//   35.6 清除配置：只发 {mode:'auto', clear_key:true}（不夹带 key、不夹带地址）
//   35.7 关窗即清空 apiKey（不留夜）
//   35.8 全流程 0 次非 /api/ 请求 + localStorage 里没有 key
async function checkAISettings() {
    say('\n=== 35) AI 设置弹窗（V11.79）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }
    if (!ex.aiSettings) { say('  FAIL 没有暴露 aiSettings（模板绑不上 → 整站白屏）'); ok = false; return; }

    const calls = [];
    const realFetch = global.fetch;          // 段尾必须还原，否则后面所有节都在用这个桩
    const json = (body) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
    const chain = (localReady, onlineReady) => ([
        { name: 'local', label: '本地模型（Ollama）', base_url: 'http://127.0.0.1:11434',
          model: 'qwen2.5', ready: localReady, reason: localReady ? null : 'model-missing',
          detail: localReady ? '本地模型可用' : 'Ollama 在运行，但没有模型 qwen2.5',
          ms: 12.3, cached: false },
        { name: 'online', label: '在线服务', base_url: '', model: null,
          ready: onlineReady, reason: 'not-configured', detail: '在线服务未配置', ms: 0, cached: false }
    ]);
    const statusOf = (active, degraded) => ({
        mode: 'auto', mode_source: 'file', active: active, enabled: active !== 'off',
        model: active === 'local' ? 'qwen2.5' : null, backend: active === 'local' ? 'local' : null,
        degraded: !!degraded, degrade_reason: degraded ? '本地 Ollama 连不上，已退到无 AI' : null,
        chain: chain(active === 'local', false), notes: ['测试备注'],
        probe: { cached: false, at: 123 }, warmup: { state: 'idle' }
    });
    // 「服务端」状态：第一次 GET 说没配 key，保存之后说配了
    let keySetOnServer = false;
    let cfgMode = 'auto';
    let cfgOnline = { base_url: '', model: '', configured: false, key_set: false, timeout: 180 };

    const configPayload = () => ({
        mode: cfgMode, mode_source: 'file',
        local: { base_url: 'http://127.0.0.1:11434', model: 'qwen2.5', configured: true },
        online: Object.assign({}, cfgOnline, { key_set: keySetOnServer }),
        notes: [], config_path: '/home/u/ai.json',
        status: statusOf('local', false)
    });

    global.fetch = (url, opts) => {
        const u = String(url);
        const method = (opts && opts.method) || 'GET';
        calls.push({ url: u, method: method, body: opts && opts.body ? JSON.parse(opts.body) : null });
        if (u.indexOf('/api/ai/config') !== -1) {
            if (method === 'GET') return json(configPayload());
            const b = (opts && opts.body) ? JSON.parse(opts.body) : {};
            if (b.mode) cfgMode = b.mode;
            if (b.clear_key) keySetOnServer = false;
            else if (b.online && b.online.api_key) keySetOnServer = true;
            if (b.online) {
                cfgOnline = {
                    base_url: b.online.base_url || cfgOnline.base_url,
                    model: b.online.model || cfgOnline.model,
                    configured: !!(b.online.base_url || cfgOnline.base_url),
                    key_set: keySetOnServer,
                    timeout: 180
                };
            }
            const out = configPayload();
            out.saved_to = b.persist === false ? null : '/home/u/ai.json';
            return json(out);
        }
        if (u.indexOf('/api/ai/status') !== -1) {
            return json(statusOf('local', false));
        }
        return json({ success: true });
    };
    const settle = async () => { for (let i = 0; i < 8; i++) await new Promise((r) => setTimeout(r, 0)); };
    const lastPost = () => {
        for (let i = calls.length - 1; i >= 0; i--) if (calls[i].method === 'POST') return calls[i];
        return null;
    };

    // ---- 35.1 打开即读配置 ----
    try {
        calls.length = 0;
        ex.openAISettings();
        await settle();
        const get = calls.filter((c) => c.method === 'GET' && c.url.indexOf('/api/ai/config') === 0)[0];
        const s = ex.aiSettings;
        if (!s.open) {
            say('  FAIL 点开之后 open 仍是 false'); ok = false;
        } else if (!get) {
            say('  FAIL 打开弹窗没有 GET /api/ai/config（表单会一直是空的）'); ok = false;
        } else if (s.mode !== 'auto' || s.localModel !== 'qwen2.5'
                   || s.localBase.indexOf('11434') < 0) {
            say('  FAIL 表单没被后端配置填上：mode=' + s.mode + ' model=' + s.localModel); ok = false;
        } else if (s.apiKey !== '') {
            say('  FAIL 打开时 apiKey 不是空串（拿什么回填的？前端不该有 key）'); ok = false;
        } else if (s.keySet !== false) {
            say('  FAIL keySet 应为 false（后端说没配 key）'); ok = false;
        } else {
            say('  OK   打开即读配置：mode / local 地址 / 模型都来自后端，apiKey 空、keySet=false');
        }
    } catch (e) { say('  FAIL 35.1 抛错: ' + e.message); ok = false; }

    // ---- 35.2 key 不回填：只能显示固定掩码 ----
    try {
        keySetOnServer = true;
        calls.length = 0;
        ex.loadAIConfig();
        await settle();
        const s = ex.aiSettings;
        const sum = ex.aiSettingsSummary.value;
        if (s.apiKey !== '') {
            say('  FAIL key_set=true 时 apiKey 被填了值：' + JSON.stringify(s.apiKey).slice(0, 20));
            ok = false;
        } else if (s.keySet !== true) {
            say('  FAIL key_set=true 没有传到 keySet'); ok = false;
        } else if (sum.keyText !== ex.aiMask) {
            say('  FAIL 掩码不是固定常量：' + JSON.stringify(sum.keyText)); ok = false;
        } else if (ex.aiMask !== '••••••••') {
            say('  FAIL 掩码常量本身变了：' + JSON.stringify(ex.aiMask)); ok = false;
        } else {
            say('  OK   key_set=true → 只显示固定掩码 ••••••••，输入框仍为空（后端从不回传 key）');
        }
    } catch (e) { say('  FAIL 35.2 抛错: ' + e.message); ok = false; }

    // ---- 35.3 保存：只带非空字段，敲了才带 key ----
    try {
        calls.length = 0;
        const s = ex.aiSettings;
        s.onlineBase = 'https://api.example.com/v1';
        s.onlineModel = 'demo-model';
        s.apiKey = 'sk-typed-once';
        ex.saveAISettings();
        await settle();
        const post = lastPost();
        const body = post && post.body;
        if (!post) {
            say('  FAIL 保存没有发 POST'); ok = false;
        } else if (post.url.indexOf('/api/ai/config') !== 0) {
            say('  FAIL 保存打到了 ' + post.url + '（必须只打本机 /api/ai/config）'); ok = false;
        } else if (!body || body.online.api_key !== 'sk-typed-once') {
            say('  FAIL 用户敲的 key 没随保存发出去（那就永远存不上）'); ok = false;
        } else if (s.apiKey !== '') {
            say('  FAIL 保存成功后 apiKey 没清空（key 留在页面上过夜）'); ok = false;
        } else if (s.keySet !== true) {
            say('  FAIL 保存成功后 keySet 应为 true'); ok = false;
        } else if (!/已保存/.test(s.msg) || s.msgErr) {
            say('  FAIL 保存后的提示不对：' + JSON.stringify(s.msg)); ok = false;
        } else {
            say('  OK   保存：POST /api/ai/config 带 key；回来之后 apiKey 立刻清空、keySet=true');
        }
    } catch (e) { say('  FAIL 35.3 抛错: ' + e.message); ok = false; }

    // ---- 35.4 在线留空 → body 里不出现 online（否则后端 400） ----
    try {
        calls.length = 0;
        const s = ex.aiSettings;
        s.onlineBase = '';
        s.onlineModel = '';
        s.apiKey = '';
        ex.saveAISettings();
        await settle();
        const body = (lastPost() || {}).body || {};
        if (!body.mode) {
            say('  FAIL 保存时没带 mode'); ok = false;
        } else if (body.online !== undefined) {
            say('  FAIL 在线留空却发了 online 字段（后端会 400：model 不能为空）'); ok = false;
        } else if (body.local && body.local.model === '') {
            say('  FAIL 本地模型被清空了还发出去（后端会 400）'); ok = false;
        } else {
            say('  OK   空字段不发：在线留空就不出现 online（不会触发后端的非空校验，也就不会 400）');
        }
    } catch (e) { say('  FAIL 35.4 抛错: ' + e.message); ok = false; }

    // ---- 35.5 测试连接：persist=false + 逐后端结果 ----
    try {
        calls.length = 0;
        const s = ex.aiSettings;
        s.apiKey = '';
        ex.testAIConnection();
        await settle();
        const post = lastPost();
        const body = post && post.body;
        if (!post) {
            say('  FAIL 测试连接没有发请求'); ok = false;
        } else if (!body || body.persist !== false) {
            say('  FAIL 测试连接没带 persist:false —— 会**写盘**，等于偷偷保存了'); ok = false;
        } else if (!s.testChain.length) {
            say('  FAIL 测试结果没有逐后端行'); ok = false;
        } else if (!s.testChain[0].ok || s.testChain[0].label.indexOf('本地') < 0) {
            say('  FAIL 第一行应是可用的本地后端：' + JSON.stringify(s.testChain[0])); ok = false;
        } else if (!s.testApplied) {
            say('  FAIL testApplied 没置位（界面上就不会提醒「已临时生效」）'); ok = false;
        } else if (!/临时生效/.test(s.msg)) {
            say('  FAIL 测试结果里没说明「临时生效、未写盘」：' + JSON.stringify(s.msg)); ok = false;
        } else {
            say('  OK   测试连接：persist=false（不写盘）+ 逐后端真探活结果 + 明说「临时生效」');
        }
    } catch (e) { say('  FAIL 35.5 抛错: ' + e.message); ok = false; }

    // ---- 35.6 清除配置：只发 mode + clear_key ----
    try {
        calls.length = 0;
        ex.clearAISettings();
        await settle();
        const body = (lastPost() || {}).body;
        if (!body) {
            say('  FAIL 清除配置没有发请求'); ok = false;
        } else if (body.clear_key !== true) {
            say('  FAIL 清除配置没带 clear_key:true'); ok = false;
        } else if (body.mode !== 'auto') {
            say('  FAIL 清除配置应把模式收回 auto，实际 ' + body.mode); ok = false;
        } else if (body.online !== undefined || body.local !== undefined) {
            say('  FAIL 清除配置夹带了地址/模型（那不是「清除」，是「改配置」）'); ok = false;
        } else if (ex.aiSettings.keySet !== false) {
            say('  FAIL 清除后 keySet 应回 false'); ok = false;
        } else {
            say('  OK   清除配置：只发 {mode:auto, clear_key:true}，回来后 keySet=false');
        }
    } catch (e) { say('  FAIL 35.6 抛错: ' + e.message); ok = false; }

    // ---- 35.7 关窗即清空 ----
    try {
        ex.aiSettings.apiKey = 'sk-should-be-gone';
        ex.closeAISettings();
        await settle();
        if (ex.aiSettings.open) {
            say('  FAIL 关窗后 open 仍为 true'); ok = false;
        } else if (ex.aiSettings.apiKey !== '') {
            say('  FAIL 关窗后 apiKey 没清空（key 留在内存里）'); ok = false;
        } else {
            say('  OK   关窗即清空 apiKey');
        }
    } catch (e) { say('  FAIL 35.7 抛错: ' + e.message); ok = false; }

    // ---- 35.8 全流程 0 次非 /api/ 请求 + localStorage 里没有 key ----
    try {
        const outbound = calls.filter((c) => c.url.indexOf('/api/') !== 0);
        const dump = JSON.stringify(global.localStorage._d || {});
        if (outbound.length) {
            say('  FAIL 出现了非 /api/ 的请求（前端不许直连第三方）：'
                + outbound.map((c) => c.url).join(', ')); ok = false;
        } else if (/sk-/.test(dump)) {
            say('  FAIL localStorage 里出现了 sk- 开头的值（key 被写进本地存储）'); ok = false;
        } else {
            say('  OK   全流程 ' + calls.length + ' 次请求全部打 /api/（0 次第三方），'
                + 'localStorage 里没有 key');
        }
    } catch (e) { say('  FAIL 35.8 抛错: ' + e.message); ok = false; }

    // ---- 35.9 状态文案：降级必须说出来 ----
    try {
        ex.aiSettings.status = statusOf('off', true);
        const sum = ex.aiSettingsSummary.value;
        if (!sum.degraded || !sum.degradeText) {
            say('  FAIL 降级时 summary 没报出来（degraded=' + sum.degraded + '）'); ok = false;
        } else if (sum.activeText.indexOf('无') < 0) {
            say('  FAIL active=off 时「实际在用」应说明不调用模型，实际 ' + sum.activeText); ok = false;
        } else {
            say('  OK   降级在弹窗里也说出来：' + sum.activeText + ' / ' + sum.degradeText);
        }
    } catch (e) { say('  FAIL 35.9 抛错: ' + e.message); ok = false; }

    // 复位：关窗 + 恢复默认 fetch
    ex.aiSettings.open = false;
    ex.aiSettings.apiKey = '';
    global.fetch = realFetch;
}


// ── 36) 词源树折叠（V11.97）：树进折叠块、正文只显散文、**翻译只送散文** ──
// 单独配套：tests/check_etymology_tree_module.js（模块隔离跑）与
// tests/check_etymology_split.py（后端切分 + 真库数字）。本节补的是第三条：
// **app.js 里到底接没接上** —— 模块写对了却没接，界面上什么都不会变。
async function checkEtymologyTree() {
    say('\n=== 36) 词源树折叠（V11.97）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    const RAW = 'Etymology tree\nProto-Italic *deiko\nLatin dico\nEnglish dictionary\n'
        + 'From Middle English dixionare, a learned borrowing from Medieval Latin dictionarium.';
    const TREE = 'Proto-Italic *deiko\nLatin dico\nEnglish dictionary';
    const PROSE = 'From Middle English dixionare, a learned borrowing from Medieval Latin dictionarium.';

    if (!ex.hasEtymologyTree || !ex.etymologyDisplayText || !ex.etymologyTranslationSource) {
        say('  FAIL ctx 里没有词源树那三个键（模块没接进 app.js → 界面不会有任何变化）');
        ok = false;
        return;
    }

    // ---- 36.1 有树：折叠出现、行数 = 树行数、正文只显散文 ----
    ex.wordInfo.value = { word: 'dictionary', metadata: { merged: {
        etymology_text: RAW, etymology_tree: TREE, etymology_prose: PROSE } } };
    if (ex.hasEtymologyTree.value !== true || ex.etymologyTreeLines.value !== 3
        || ex.etymologyDisplayText.value !== PROSE) {
        say('  FAIL 有树时形状不对：' + JSON.stringify([ex.hasEtymologyTree.value,
            ex.etymologyTreeLines.value, ex.etymologyDisplayText.value]));
        ok = false;
    } else {
        say('  OK   有树 → 折叠出现、标题 3 行、正文只显散文');
    }

    // ---- 36.2 切不出来（两字段空串）→ 退回原文，与改版前一模一样 ----
    ex.wordInfo.value = { word: 'water', metadata: { merged: {
        etymology_text: RAW, etymology_tree: '', etymology_prose: '' } } };
    if (ex.hasEtymologyTree.value !== false || ex.etymologyDisplayText.value !== RAW) {
        say('  FAIL 切不出来时没退回原文：' + JSON.stringify([ex.hasEtymologyTree.value,
            ex.etymologyDisplayText.value]));
        ok = false;
    } else {
        say('  OK   切不出来 → 折叠不出现、正文 = 原文（降级不许更差）');
    }

    // ---- 36.3 真正送进 /api/translate 的必须是散文，不是整棵树 ----
    // （V11.95 的 biology 复读事故就是整棵树进模型触发的）
    const bodies = [];
    const realFetch = global.fetch;
    global.fetch = (url, opts) => {
        const body = opts && opts.body ? JSON.parse(opts.body) : {};
        if (String(url).indexOf('/api/translate') !== -1) bodies.push(String(body.text || ''));
        return Promise.resolve({ ok: true, status: 200,
            json: () => Promise.resolve({ translation: 'zh', success: true }) });
    };
    ex.wordInfo.value = { word: 'dictionary', metadata: { merged: {
        etymology_text: RAW, etymology_tree: TREE, etymology_prose: PROSE } } };
    ex.translatedEtymology.value = '';
    ex.translateMode.value = 'always';
    try {
        await ex.translateDetailContent();
    } catch (e) {
        say('  FAIL translateDetailContent 抛错：' + e.message); ok = false;
    }
    global.fetch = realFetch;

    const dirty = bodies.filter(function (t) {
        return t.indexOf('Etymology tree') !== -1 || t.indexOf('Proto-Italic *deiko') !== -1;
    });
    if (!bodies.length) {
        say('  FAIL 一条 /api/translate 都没发出（本节没验到东西）'); ok = false;
    } else if (dirty.length) {
        say('  FAIL 有 ' + dirty.length + ' 条请求把词源树送进了模型：'
            + JSON.stringify(dirty[0].slice(0, 60)));
        ok = false;
    } else {
        say('  OK   ' + bodies.length + ' 条翻译请求里 0 条带树行（散文才进模型）');
    }
}

function checkGraphLayers() {
    say('\n=== 37) 图谱分层布局（V11.99 depth=时间轴；V11.109 按面板长宽比换列）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return false; }
    if (typeof ex.computeLayeredLayout !== 'function') {
        say('  FAIL 没暴露 computeLayeredLayout —— 分层判定不可复算，只能在浏览器里肉眼看'); ok = false;
        return false;
    }
    const check = (cond, msg) => { if (cond) { say('  OK   ' + msg); } else { say('  FAIL ' + msg); ok = false; } };
    const nodeH = (typeof GRAPH_CONFIG !== 'undefined' && GRAPH_CONFIG.nodeHeight) || 32;
    const rowGap = (typeof GRAPH_CONFIG !== 'undefined' && GRAPH_CONFIG.layerRowGap) || 14;

    // 37.1 小图：没到需要换列的规模时，每个 depth 仍是一列；左老右新
    const small = [
        { id: 'c', depth: 0, width: 120, group: 'center' },
        { id: 'a1', depth: 1, width: 90 }, { id: 'a2', depth: 1, width: 140 },
        { id: 'b1', depth: 2, width: 80 }, { id: 'b2', depth: 2, width: 100 }, { id: 'b3', depth: 2, width: 130 }
    ];
    const r1 = ex.computeLayeredLayout({ nodes: small, targetAspect: 1.7 });
    const pos = {};
    for (let i = 0; i < r1.positions.length; i++) pos[r1.positions[i].id] = r1.positions[i];
    const xOf = (d) => { const set = new Set(); r1.positions.forEach(pp => { if (pp.depth === d) set.add(pp.x); }); return [...set]; };
    check(pos.a1.x === pos.a2.x && pos.b1.x === pos.b2.x && pos.b2.x === pos.b3.x,
        '小图：同 depth 落同一列（规模小不该乱切）');
    check(xOf(2)[0] < xOf(1)[0] && xOf(1)[0] < xOf(0)[0],
        '左老右新：depth 2 层带在 depth 1 左边、depth 1 在 depth 0 左边');

    // 37.2 大图：90 个同层节点 —— 必须换列，且整体长宽比贴近目标（不再是竖条/横条）
    const many = [{ id: 'c', depth: 0, width: 120, group: 'center' }];
    for (let i = 0; i < 90; i++) many.push({ id: 'n' + i, depth: 1, width: 100 });
    const r2 = ex.computeLayeredLayout({ nodes: many, targetAspect: 1.6 });
    const cols = {};
    r2.positions.forEach(pp => { if (pp.depth === 1) cols[pp.x] = (cols[pp.x] || 0) + 1; });
    const colCounts = Object.values(cols);
    check(colCounts.length > 1, '90 个同层节点被切成 ' + colCounts.length + ' 列（每列 ' + r2.rows + ' 行）');
    check(colCounts.every(n => n <= r2.rows), '每列都不超过 rows=' + r2.rows + '（实际最大 ' + Math.max.apply(null, colCounts) + '）');
    const aspect = r2.width / r2.height;
    check(Math.abs(Math.log(aspect / 1.6)) < 0.25,
        '整体长宽比 ' + aspect.toFixed(2) + ' 贴近目标 1.6（旧版是 0.03 的竖条）');

    // 37.3 同列垂直不重叠 + 确定性
    let overlap = false;
    const byX = {};
    r2.positions.forEach(pp => { (byX[pp.x] = byX[pp.x] || []).push(pp); });
    Object.keys(byX).forEach(k => {
        const arr = byX[k].sort((a, b) => a.y - b.y);
        for (let i = 1; i < arr.length; i++) {
            if (arr[i].y - arr[i - 1].y < nodeH + rowGap - 1e-6) overlap = true;
        }
    });
    check(!overlap, '同列节点垂直间距 >= nodeH + rowGap（不压在一起）');
    const r3 = ex.computeLayeredLayout({ nodes: many, targetAspect: 1.6 });
    check(JSON.stringify(r2.positions) === JSON.stringify(r3.positions), '确定性：同输入两次结果逐位一致');

    // 37.4 目标长宽比必须真的从 GRAPH_CONFIG 读（配了没人读 = 白配）
    //      判据不许写成「默认值 == 1.7」—— 那恒真：硬编码 1.7 也一样过。
    //      改成把配置项临时改成 3.2，看「不传 targetAspect」的结果是否跟着变。
    if (typeof GRAPH_CONFIG === 'undefined' || !(GRAPH_CONFIG.layerTargetAspect > 0)) {
        check(false, 'GRAPH_CONFIG.layerTargetAspect 必须是个正数（缺了就退回硬编码，配置项变成摆设）');
    } else {
        const savedAspect = GRAPH_CONFIG.layerTargetAspect;
        GRAPH_CONFIG.layerTargetAspect = 3.2;
        const rMut = ex.computeLayeredLayout({ nodes: many });
        GRAPH_CONFIG.layerTargetAspect = savedAspect;
        const rRef = ex.computeLayeredLayout({ nodes: many, targetAspect: 3.2 });
        check(JSON.stringify(rMut.positions) === JSON.stringify(rRef.positions),
            '不传 targetAspect 时读的是 GRAPH_CONFIG.layerTargetAspect（改成 3.2 结果跟着变）');
        check(JSON.stringify(rMut.positions) !== JSON.stringify(r2.positions),
            '目标真的生效：3.2 的切法和 1.6 不同（否则上面那条是空转）');
    }
}

async function checkConfusables() {
    say('\n=== 38) 易混词三档（V11.126）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }

    if (!ex.confusablesData || !ex.confusablesGroups || !ex.confusablesReasonText
        || !ex.loadConfusables || !ex.resetConfusables) {
        say('  FAIL ctx 里没有易混词那几个键（模块没接进 app.js → 界面不会有任何变化）');
        ok = false;
        return;
    }

    const check = (cond, msg) => { if (cond) { say('  OK   ' + msg); } else { say('  FAIL ' + msg); ok = false; } };

    // 后端响应形状（与 confusables.py 的返回一致，含三档全下发、空组也在）
    const RESP = {
        word: 'bank', available: true, found: true, reason: '', reason_text: '',
        form_rule: 'R-form', phon_rule: 'R-phon', combine_rule: 'R-combine',
        basis_labels: { both: '后端甲', form: '后端乙', phon: '后端丙' },
        groups: [
            { basis: 'both', label: '后端甲', count: 2, items: [
                { word: 'bunk', form_dist: 1, phon_dist: 1, hint: 'hint-bunk', zipf: null },
                { word: 'bang', form_dist: 1, phon_dist: 1, hint: 'hint-bang', zipf: null }] },
            { basis: 'form', label: '后端乙', count: 0, items: [] },
            { basis: 'phon', label: '后端丙', count: 1, items: [
                { word: 'their', form_dist: null, phon_dist: 0, hint: 'hint-their', zipf: null }] }
        ],
        items: [],
        counts: { both: 2, form: 0, phon: 1, total: 3 },
        hidden: 4, hidden_text: '后端截断说明',
        sort_by: 'zipf', sort_text: '后端排序说明', zipf_covered: 2,
        stats: { per_group: 6, max_total: 15 }, note: ''
    };

    // ---- 38.1 空组被过滤，档位标签取后端下发的那几个字 ----
    ex.confusablesData.value = RESP;
    if (ex.confusablesGroups.value.length !== 2) {
        say('  FAIL 空组没被过滤，实际 ' + ex.confusablesGroups.value.length + ' 组（应为 2）');
        ok = false;
    } else if (ex.confusablesGroups.value[0].label !== '后端甲'
        || ex.confusablesGroups.value[1].label !== '后端丙') {
        say('  FAIL 档位标签不是后端下发的：'
            + JSON.stringify(ex.confusablesGroups.value.map(g => g.label)));
        ok = false;
    } else {
        say('  OK   三档下发 → 空组被过滤、标签用后端的字（前端没存映射表）');
    }

    // ---- 38.2 计数与截断文案都来自后端 ----
    check(ex.confusablesTotal.value === 3, '总数取 counts.total = 3');
    check(ex.confusablesHiddenText.value === '后端截断说明',
        '截断说明整句取后端的 hidden_text（前端只显示不拼）');
    check(ex.confusablesSortText.value === '后端排序说明',
        '排序说明整句取后端的 sort_text（后端加档位前端不会说错话）');

    // ---- 38.3 判据文案也是后端的 ----
    const rules = ex.confusablesRules.value;
    check(rules.form === 'R-form' && rules.phon === 'R-phon',
        '判据行取后端的 form_rule / phon_rule');

    // ---- 38.4 空结果：用 reason_text，不许显示成「有 0 个」的空壳 ----
    ex.confusablesData.value = {
        word: 'big', available: true, found: false, reason: 'no-neighbors',
        reason_text: '后端原因文案', groups: [], items: [],
        counts: { both: 0, form: 0, phon: 0, total: 0 }, hidden: 0,
        hidden_text: '', sort_by: 'dist', sort_text: '后端排序说明2',
        form_rule: '', phon_rule: '', combine_rule: '', basis_labels: {},
        stats: {}, note: ''
    };
    check(ex.confusablesGroups.value.length === 0, '无邻居时没有任何档位组');
    check(ex.confusablesReasonText.value === '后端原因文案',
        '无邻居时显示后端的原因文案（不是空串也不是「0 个」）');

    // ---- 38.5 库不可用：与「没有邻居」是两种状态，各走各的 ----
    ex.confusablesData.value = {
        word: 'bank', available: false, found: false, reason: 'db-missing',
        reason_text: '音标库不存在', groups: [], items: [],
        counts: { both: 0, form: 0, phon: 0, total: 0 }, hidden: 0,
        hidden_text: '', sort_by: 'none', sort_text: '',
        form_rule: '', phon_rule: '', combine_rule: '', basis_labels: {},
        stats: {}, note: ''
    };
    check(ex.confusablesUnavailable.value === true,
        '库不可用单独标出来（available=false）');
    check(ex.confusablesReasonText.value === '音标库不存在',
        '库不可用显示缺库原因，而不是「没有易混词」');

    // ---- 38.6 真打接口：URL 与请求次数 ----
    const calls = [];
    const realFetch = global.fetch;
    global.fetch = (url) => {
        calls.push(String(url));
        return Promise.resolve({ ok: true, status: 200,
            json: () => Promise.resolve(RESP) });
    };
    try {
        await ex.loadConfusables('Bank');
        check(calls.length === 1 && calls[0] === '/api/word/bank/confusables',
            '请求 URL 是 /api/word/bank/confusables（词形先转小写）');
        check(ex.confusablesGroups.value.length === 2, '回来后正常渲染出 2 组');
    } finally {
        global.fetch = realFetch;
    }

    // ---- 38.7 换词必须清空（不清空会把上一个词的易混词挂在新词下面） ----
    ex.resetConfusables();
    check(ex.confusablesData.value === null && ex.confusablesGroups.value.length === 0,
        'resetConfusables 清空数据与分组');
}

// ============================================================ §39
// V11.127：换词竞态。桩住 fetch 让请求**悬停**，由用例决定谁先回来 ——
// 这是唯一能测出「迟到响应覆盖新状态」的办法：改数据假装乱序不算。
// ============================================================ §40
// V11.128：键盘可达性。v-press 是「可点击 div/span 能 Tab 到、能按回车」的唯一实现，
// 模板里 46 处靠它。这里直接调指令的钩子（不经过 Vue），验真行为：
// 补了 tabindex/role、Enter 与空格都能激活、空格要防滚动、解绑后不再响应。
// ============================================================ §41
// V11.128：模板里的 O(N) 汇总函数改成 computed。
//
// ⚠ 这一节能测的和不能测的要说清：
//   本文件的 Vue 桩里 `computed` **不缓存**（(fn)=>({get value(){return fn()}})），
//   所以"只算一次"这件事在这里**测不出来** —— 那是 Vue 的行为，不是我们的代码。
//   这里测的是：
//     ① 改名字之后**数值仍然对**（改 computed 最容易把返回值改错）；
//     ② 数据变了数字要跟着变（依赖没断）；
//     ③ 源码级：确实包了 computed、确实读了 todayRef、调用名仍然是函数。
//   ③ 是静态的，但正是"跨天不失效"和"60 个调用点不用改"这两件事的唯一锚点。
async function checkSummaryComputed() {
    say('\n=== 41) 模板 O(N) 汇总改 computed（V11.128）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }
    const check = (cond, msg) => { if (cond) { say('  OK   ' + msg); } else { say('  FAIL ' + msg); ok = false; } };

    // ---- 41.1 三个名字仍然是函数（模板 60 处调用点写的是 getXxx()）----
    check(typeof ex.getDailyPlan === 'function', 'getDailyPlan 仍是函数');
    check(typeof ex.getStudyReport === 'function', 'getStudyReport 仍是函数');
    check(typeof ex.getVocabStats === 'function', 'getVocabStats 仍是函数');

    // ---- 41.2 数值正确：三处 total 必须与词本一致 ----
    ex.vocabWords.value = {
        apple: { word: 'apple', meaning: '苹果', addedDate: '2000-01-01', reviewCount: 2, mastered: false,
                 nextReviewDate: '2000-01-01', history: [{ date: '2000-01-02', quality: 'good' }] },
        banana: { word: 'banana', meaning: '香蕉', addedDate: '2000-01-01', reviewCount: 0, mastered: false,
                  nextReviewDate: '2000-01-01', history: [] }
    };
    const stats2 = ex.getVocabStats();
    check(stats2.total === 2, '两个词时 getVocabStats().total = 2（实际 ' + stats2.total + '）');
    check(stats2.learned === 1, '其中已学 1 个（实际 ' + stats2.learned + '）');
    const plan2 = ex.getDailyPlan();
    check(plan2 && plan2.total === 2, 'getDailyPlan().total 同步为 2（实际 ' + (plan2 && plan2.total) + '）');
    const rep2 = ex.getStudyReport();
    check(rep2 && rep2.overview && rep2.overview.total === 2,
        'getStudyReport().overview.total 同步为 2（实际 ' + (rep2 && rep2.overview && rep2.overview.total) + '）');
    check(rep2 && Array.isArray(rep2.trend) && rep2.trend.length === 7,
        '近 7 天趋势仍是 7 项（改 computed 时最容易在这里退化成 1 项或空数组）');

    // ---- 41.3 数据变了数字要跟着变（依赖没断）----
    ex.vocabWords.value = Object.assign({}, ex.vocabWords.value, {
        cherry: { word: 'cherry', meaning: '樱桃', addedDate: '2000-01-01', reviewCount: 6, mastered: true,
                  nextReviewDate: '2000-01-01', history: [] }
    });
    check(ex.getVocabStats().total === 3, '加一个词后 total 变 3（实际 ' + ex.getVocabStats().total + '）');
    check(ex.getDailyPlan().total === 3, '计划数字跟着变（实际 ' + ex.getDailyPlan().total + '）');
    check(ex.getStudyReport().overview.mastered === 1, '报表 mastered 跟着变（实际 ' + ex.getStudyReport().overview.mastered + '）');

    // ---- 41.4 源码级：包了 computed，且读了 todayRef ----
    const src = {
        'plan-module.js': fs.readFileSync(path.join(D, 'plan-module.js'), 'utf8'),
        'report-module.js': fs.readFileSync(path.join(D, 'report-module.js'), 'utf8'),
        'vocab-module-v2.js': fs.readFileSync(path.join(D, 'vocab-module-v2.js'), 'utf8')
    };
    const wrapper = {
        'plan-module.js': 'dailyPlanComputed',
        'report-module.js': 'studyReportComputed',
        'vocab-module-v2.js': 'vocabStatsComputed'
    };
    const publicName = {
        'plan-module.js': 'getDailyPlan',
        'report-module.js': 'getStudyReport',
        'vocab-module-v2.js': 'getVocabStats'
    };
    Object.keys(src).forEach((f) => {
        const s = src[f];
        const i = s.indexOf('var ' + wrapper[f] + ' = Vue.computed(');
        check(i >= 0, f + ' 用 Vue.computed 包了一层（' + wrapper[f] + '）');
        const body = s.slice(i, i + 400);
        check(body.indexOf('todayRef.value') >= 0,
            f + ' 的 computed 里读了 todayRef —— 否则应用开着过夜，计划永远是昨天的');
        // 光"定义了 computed"不够：对外那个函数必须**真的用它**。
        // 只查定义存在的话，把 getVocabStats 改回 `return buildVocabStats()` 也能绿 ——
        // 那时 computed 成了没人读的摆设，模板 10 次调用又变回 10 次全表扫描。
        const pub = s.indexOf('var ' + publicName[f] + ' = function');
        check(pub >= 0, f + ' 仍导出 ' + publicName[f] + ' 这个函数名');
        const pubBody = s.slice(pub, pub + 120);
        check(pubBody.indexOf(wrapper[f] + '.value') >= 0,
            f + ' 的 ' + publicName[f] + '() 真的在读 ' + wrapper[f] + '.value（不是绕过 computed 重算）');
    });

    // ---- 41.5 模板仍以函数形式调用（改动 60 处调用点才算真回归）----
    const html = fs.readFileSync(INDEX_HTML, 'utf8');
    [['getDailyPlan', 30], ['getStudyReport', 10], ['getVocabStats', 8]].forEach(([name, least]) => {
        const n = (html.match(new RegExp('\\b' + name + '\\s*\\(', 'g')) || []).length;
        check(n >= least, '模板里仍以 ' + name + '() 形式调用 ' + n + ' 处（>= ' + least + '）');
    });
}

async function checkPressDirective() {
    say('\n=== 40) 键盘可达性：v-press 指令（V11.128）===');
    const check = (cond, msg) => { if (cond) { say('  OK   ' + msg); } else { say('  FAIL ' + msg); ok = false; } };

    if (typeof createPressDirective !== 'function') {
        check(false, 'utils.js 里没有 createPressDirective（模板 46 处 v-press 会解析失败）');
        return;
    }

    // 最小 DOM 替身：只实现指令用到的那几个成员
    const makeEl = (tagName) => {
        const attrs = {};
        const listeners = {};
        const el = {
            tagName: tagName.toUpperCase(),
            clicks: 0,
            hasAttribute: (k) => Object.prototype.hasOwnProperty.call(attrs, k),
            setAttribute: (k, v) => { attrs[k] = String(v); },
            getAttribute: (k) => (k in attrs ? attrs[k] : null),
            addEventListener: (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); },
            removeEventListener: (ev, fn) => { listeners[ev] = (listeners[ev] || []).filter(f => f !== fn); },
            click: function () { el.clicks += 1; },
            fire: (ev, obj) => { (listeners[ev] || []).slice().forEach(fn => fn(obj)); },
            hasListener: (ev) => !!(listeners[ev] && listeners[ev].length)
        };
        return el;
    };
    const KEY = (k) => ({ key: k, preventDefault: function () { this.prevented = true; }, prevented: false });

    // ---- 40.1 div 补 tabindex / role，且能按回车激活 ----
    const d = createPressDirective();
    const el = makeEl('div');
    d.mounted(el, { value: true });
    check(el.getAttribute('tabindex') === '0', 'div 被补 tabindex=0（否则 Tab 不到）');
    check(el.getAttribute('role') === 'button', 'div 被补 role=button（否则读屏不说是按钮）');
    el.fire('keydown', KEY('Enter'));
    check(el.clicks === 1, '回车激活一次（走 el.click()，复用已有 @click 处理器）');

    // ---- 40.2 空格激活且必须防滚动 ----
    const sp = KEY(' ');
    el.fire('keydown', sp);
    check(el.clicks === 2, '空格也能激活');
    check(sp.prevented === true, '空格 preventDefault —— 否则按空格同时滚页面，焦点会跑');

    // ---- 40.3 其它键不激活 ----
    const other = KEY('a');
    el.fire('keydown', other);
    check(el.clicks === 2, '普通字母键不激活（否则打字就会触发点击）');

    // ---- 40.4 不覆盖已有 role / tabindex ----
    const el2 = makeEl('div');
    el2.setAttribute('role', 'menuitem');
    el2.setAttribute('tabindex', '-1');
    d.mounted(el2, { value: true });
    check(el2.getAttribute('role') === 'menuitem', '已有 role 不被覆盖（指令只补空，不改语义）');
    check(el2.getAttribute('tabindex') === '-1', '已有 tabindex 不被覆盖');

    // ---- 40.5 原生可聚焦元素原样放过 ----
    const btn = makeEl('button');
    d.mounted(btn, { value: true });
    check(btn.getAttribute('role') === null && btn.getAttribute('tabindex') === null,
        '原生 <button> 不加 role/tabindex（加了反而改语义）');
    check(btn.hasListener('keydown') === false, '原生 <button> 不挂 keydown（会与浏览器默认行为重复触发）');

    // ---- 40.6 v-press="false" 可停用 ----
    const el3 = makeEl('div');
    d.mounted(el3, { value: false });
    el3.fire('keydown', KEY('Enter'));
    check(el3.clicks === 0, 'v-press="false" 时不激活（停用开关有效）');

    // ---- 40.7 解绑后不再响应（这些元素大量在 v-if 里进出）----
    const el4 = makeEl('div');
    d.mounted(el4, { value: true });
    d.unmounted(el4);
    el4.fire('keydown', KEY('Enter'));
    check(el4.clicks === 0, 'unmounted 后 keydown 解绑（否则 v-if 反复进出会攒监听）');

    // ---- 40.8 模板里没有漏网的：每个可点击非 button 元素都带 v-press ----
    const html = fs.readFileSync(INDEX_HTML, 'utf8');
    const tagRe = /<([a-zA-Z][a-zA-Z0-9-]*)\b((?:[^>"']|"[^"]*"|'[^']*')*)>/g;
    const SKIP = ['ai-settings-mask', 'help-mask', 'relation-filter-panel',
                  'storage-notice', 'error-box', 'legacy-fav-notice'];
    const missed = [];
    let scanned = 0;
    let m;
    while ((m = tagRe.exec(html)) !== null) {
        const tag = m[1].toLowerCase();
        const attrs = m[2];
        if (!/@click/.test(attrs)) continue;
        if (['button', 'a', 'input', 'textarea', 'select'].indexOf(tag) >= 0) continue;
        const cls = (attrs.match(/class="([^"]*)"/) || [null, ''])[1].split(/\s+/)[0];
        if (SKIP.indexOf(cls) >= 0) continue;
        scanned += 1;
        if (!/v-press/.test(attrs)) missed.push(tag + '.' + cls);
    }
    check(scanned > 40,
        '扫到了 ' + scanned + ' 个可点击的非 button 元素（少于 40 说明扫描本身坏了，"全部带 v-press"就成了空转）');
    check(missed.length === 0,
        '模板里可点击的非 button 元素全部带 v-press（漏网 ' + missed.length + ' 个：' + missed.slice(0, 4).join(', ') + '）');
}

async function checkWordRace() {
    say('\n=== 39) 换词竞态：迟到的旧响应不许覆盖新词（V11.127）===');
    const ex = global.__EX;
    if (!ex) { say('  跳过：setup 未成功'); return; }
    const check = (cond, msg) => { if (cond) { say('  OK   ' + msg); } else { say('  FAIL ' + msg); ok = false; } };

    // ---- 39.1 票据原语本身（各模块不许各写一套）----
    if (typeof createSeqTicket !== 'function') {
        say('  FAIL utils.js 里没有 createSeqTicket（判据会被各模块复制成多份）');
        ok = false;
        return;
    }
    const tk = createSeqTicket();
    const a1 = tk.next(), a2 = tk.next();
    check(a1 === 1 && a2 === 2 && tk.current() === 2, '票据自增，current 指向最新一张');
    check(tk.isStale(a1) === true && tk.isStale(a2) === false, '领新票后旧票判过期、新票有效');

    const realFetch = global.fetch;
    let pending = [];
    global.fetch = (url) => new Promise((resolve, reject) => {
        pending.push({ url: String(url), resolve, reject });
    });
    const flush = () => new Promise(r => setTimeout(r, 0));
    const take = (pred) => {
        const i = pending.findIndex(pred);
        return i < 0 ? null : pending.splice(i, 1)[0];
    };
    const answer = async (needle, body) => {
        const p = take(x => x.url.endsWith(needle));
        if (!p) {
            say('  FAIL 找不到待应答请求 ' + needle + '；在途：' + pending.map(x => x.url).join(' , '));
            ok = false; return;
        }
        p.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
        await flush();
    };
    const fail = async (needle) => {
        const p = take(x => x.url.endsWith(needle));
        if (!p) { say('  FAIL 找不到待失败请求 ' + needle); ok = false; return; }
        p.reject(new Error('boom'));
        await flush();
    };

    try {
        // ---- 39.2 迟到的成功响应必须整条丢弃 ----
        ex.resetEcdict();
        const r1 = ex.loadEcdict('bank');       // 先发
        const r2 = ex.loadEcdict('bunk');       // 后发（用户已经换词）
        await answer('/api/word/bunk/reference', { word: 'bunk', available: true, found: true });
        await answer('/api/word/bank/reference', { word: 'bank', available: true, found: true });
        await Promise.all([r1, r2]);
        check(ex.ecdict.value && ex.ecdict.value.word === 'bunk',
            '先发的 bank 后到 → 不覆盖新词 bunk（实际 ' + ((ex.ecdict.value || {}).word) + '）');
        check(ex.ecdictWord.value === 'bunk', 'ecdictWord 也保持 bunk（不写旧词）');

        // ---- 39.3 旧请求的**失败**同样不许落地 ----
        ex.resetEcdict();
        const s1 = ex.loadEcdict('bank');
        const s2 = ex.loadEcdict('bunk');
        await fail('/api/word/bank/reference');
        check(ex.ecdictError.value === '',
            '旧请求失败不写成新词的错误框（实际 "' + ex.ecdictError.value + '"）');
        await answer('/api/word/bunk/reference', { word: 'bunk', available: true, found: true });
        await Promise.all([s1, s2]);
        check(ex.ecdict.value.word === 'bunk', '新词数据正常落地');

        // ---- 39.4 loading 由最新请求收尾 ----
        ex.resetEcdict();
        const l1 = ex.loadEcdict('bank');
        const l2 = ex.loadEcdict('bunk');
        check(ex.ecdictLoading.value === true, '两个请求在途时 loading = true');
        await answer('/api/word/bunk/reference', { word: 'bunk' });
        check(ex.ecdictLoading.value === false, '新请求完成后 loading 归位');
        await answer('/api/word/bank/reference', { word: 'bank' });
        await Promise.all([l1, l2]);
        check(ex.ecdictLoading.value === false && ex.ecdict.value.word === 'bunk',
            '旧请求回来后不改变状态（数据仍是 bunk、loading 仍为 false）');

        // ---- 39.5 并行独立的两条链必须各用一张票（共用会互相作废）----
        ex.resetCollocations();
        const c1 = ex.loadCollocations('bank');
        const c2 = ex.loadCooccurrence('bank');
        await answer('/api/word/bank/collocations',
            { word: 'bank', available: true, found: true, content: [], function: [], content_total: 0, function_total: 0 });
        check((ex.collocations.value || {}).word === 'bank',
            '搭配的结果没被并行的共现请求作废（共用一张票时会这样）');
        await answer('/api/word/bank/cooccurrence',
            { word: 'bank', available: true, found: true, edges: [], stats: {} });
        await Promise.all([c1, c2]);
        check((ex.cooccurrence.value || {}).word === 'bank', '共现也没被搭配请求作废（两链独立）');

        // ---- 39.6 主查询：连搜两个词，旧的慢响应后到 ----
        // 用**全新实例**做这一段（无头里已有先例）：前面用例把共用实例的 ex.cy 换成了
        // 半截桩，renderGraph 会在 ctx.cy.elements().remove() 上抛错、被 app 的 catch
        // 把 wordInfo 置空 —— 那是桩的缺陷，会盖掉本用例真正要看的判据。
        // 新实例没 mount 过，ctx.cy 为 null，renderGraph 按设计早退（`if (!ctx.cy) return`）。
        const fresh = captured.setup();
        fresh.wordInfo.value = null;
        fresh.searchWord.value = 'bank';
        fresh.handleSearch();
        fresh.searchWord.value = 'bunk';
        fresh.handleSearch();
        await answer('/api/word/bunk', { word: 'bunk' });
        await answer('/api/word/bank', { word: 'bank' });
        check(fresh.wordInfo.value && fresh.wordInfo.value.word === 'bunk',
            '搜了 bunk 而 bank 后到 → wordInfo 保持 bunk（实际 ' + ((fresh.wordInfo.value || {}).word) + '）');
        check(fresh.searchHistory.value[0] === 'bunk',
            '旧词被丢弃时不入搜索历史（历史首项应是 bunk，实际 ' + fresh.searchHistory.value[0] + '）');

        // ---- 39.7 词源故事：换词要能接管，同词仍防连点 ----
        if (ex.askEtymologyStory && ex.etymologyStory) {
            ex.resetEtymologyStory();
            ex.askEtymologyStory('bank');
            ex.askEtymologyStory('bunk');                       // 换词：必须能接管
            const storyReqs = () => pending.filter(x => x.url.endsWith('/api/etymology/story'));
            check(storyReqs().length === 2,
                '换词时词源故事不被「防连点」挡掉（旧行为会静默拒绝，实际 ' + storyReqs().length + ' 个在途）');
            ex.askEtymologyStory('bunk');                       // 同词重复点：仍要防连点
            check(storyReqs().length === 2, '同一个词在途时仍然防连点，不重复打接口');

            const [oldReq, newReq] = storyReqs();
            newReq.resolve({ ok: true, status: 200, json: () => Promise.resolve({ story: 'BUNK-STORY', chain: [] }) });
            await flush();
            check(ex.etymologyStory.value === 'BUNK-STORY', '新词叙事落地');
            oldReq.resolve({ ok: true, status: 200, json: () => Promise.resolve({ story: 'BANK-STORY', chain: [] }) });
            await flush();
            check(ex.etymologyStory.value === 'BUNK-STORY',
                '旧词叙事后到也不覆盖（实际 ' + ex.etymologyStory.value + '）');
            pending = pending.filter(x => !x.url.endsWith('/api/etymology/story'));
        }

        // ---- 39.8 两词路径：换了端点再查，旧的慢响应后到 ----
        if (ex.findPath && ex.pathB) {
            ex.resetPath();
            ex.pathA.value = 'bank';
            ex.pathB.value = 'aaa';
            ex.findPath();
            ex.pathB.value = 'bbb';
            ex.findPath();
            const pathReqs = () => pending.filter(x => x.url.includes('/path/'));
            check(pathReqs().length === 2, '两次查路径都在途');
            const [oldP, newP] = pathReqs();
            newP.resolve({ ok: true, status: 200, json: () => Promise.resolve({ a: 'bank', b: 'bbb', reachable: false, reason: 'x' }) });
            await flush();
            check((ex.pathResult.value || {}).b === 'bbb', '新端点的结果落地');
            oldP.resolve({ ok: true, status: 200, json: () => Promise.resolve({ a: 'bank', b: 'aaa', reachable: false, reason: 'x' }) });
            await flush();
            check((ex.pathResult.value || {}).b === 'bbb',
                '旧端点结果后到也不覆盖（实际 ' + ((ex.pathResult.value || {}).b) + '）');
            pending = pending.filter(x => !x.url.includes('/path/'));
        }

        // ---- 39.9 易混词：旧词的查询后到 ----
        if (ex.loadConfusables) {
            ex.resetConfusables();
            const f1 = ex.loadConfusables('bank');
            const f2 = ex.loadConfusables('bunk');
            await answer('/api/word/bunk/confusables',
                { word: 'bunk', available: true, found: true, groups: [], counts: { both: 0, form: 0, phon: 0, total: 0 } });
            await answer('/api/word/bank/confusables',
                { word: 'bank', available: true, found: true, groups: [], counts: { both: 0, form: 0, phon: 0, total: 0 } });
            await Promise.all([f1, f2]);
            check((ex.confusablesData.value || {}).word === 'bunk',
                '易混词同理：旧词后到不覆盖（实际 ' + ((ex.confusablesData.value || {}).word) + '）');
        }
    } finally {
        pending = [];
        global.fetch = realFetch;
        if (ex.resetEcdict) ex.resetEcdict();
        if (ex.resetCollocations) ex.resetCollocations();
        if (ex.resetConfusables) ex.resetConfusables();
        if (ex.resetEtymologyStory) ex.resetEtymologyStory();
        if (ex.resetPath) ex.resetPath();
    }
}

checkWordFamily().then(checkTranslationFailure).then(checkGraphExport).then(checkAIAdvice)
    .then(checkDailyPlan).then(checkFavoritesMerge).then(checkVocabIO).then(checkStoreShape)
    .then(checkCloze)
    .then(checkCyStyleSheet)
    .then(checkAntonymTaxonomy)
    .then(checkPolysemyGroups)
    .then(checkSenseTags)
    .then(checkCollocations)
    .then(checkCooccurrence)
    .then(checkEcdict)
    .then(checkProsody)
    .then(checkWordFreq)
    .then(checkWordNet)
    .then(checkUsPron)
    .then(checkRelationTruncation)
    .then(checkGraphRingLayout)
    .then(checkTranslateMode)
    .then(checkOriginLine)
    .then(checkDegreeScale)
    .then(checkAISettings)
    .then(checkEtymologyTree)
    .then(checkGraphLayers)
    .then(checkConfusables)
    .then(checkWordRace)
    .then(checkPressDirective)
    .then(checkSummaryComputed)
    .then(() => {
    say('\n' + (ok ? '=== 无头运行时验证：通过 ===' : '=== 无头运行时验证：发现问题（见上）==='));
    process.exit(ok ? 0 : 1);
}).catch(e => {
    say('\n  FAIL 验证段本身抛错: ' + e.message);
    process.exit(1);
});
