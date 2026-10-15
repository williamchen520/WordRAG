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
const el = () => ({
    style: {}, appendChild: noop, removeChild: noop, setAttribute: noop,
    removeEventListener: noop, addEventListener: noop, remove: noop,
    classList: { add: noop, remove: noop, contains: () => false },
    getBoundingClientRect: () => ({ width: 800, height: 600, top: 0, left: 0 }),
    children: [], childNodes: [], innerHTML: '', textContent: '', value: ''
});

global.window = global;
global.document = {
    querySelector: () => el(), querySelectorAll: () => [], getElementById: () => el(),
    createElement: () => el(), body: { appendChild: noop },
    addEventListener: noop, removeEventListener: noop, documentElement: el()
};
global.localStorage = {
    _d: {},
    getItem(k) { return this._d[k] === undefined ? null : this._d[k]; },
    setItem(k, v) { this._d[k] = String(v); },
    removeItem(k) { delete this._d[k]; }
};
const cyStub = () => ({
    add: noop, remove: noop, layout: () => ({ run: noop, stop: noop }),
    nodes: () => ({ length: 0, forEach: noop, map: () => [], filter: () => [] }),
    edges: () => ({ length: 0, forEach: noop, filter: () => [] }),
    getElementById: () => ({ length: 0, data: noop }),
    on: noop, off: noop, zoom: noop, fit: noop, center: noop, destroy: noop,
    batch: () => ({ end: noop }), elements: () => ({ length: 0, forEach: noop })
});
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
let captured = null;
const mounted = [];
global.Vue = {
    ref: (v) => ({ value: v }),
    reactive: (o) => o,
    computed: (fn) => ({ get value() { try { return fn(); } catch (e) { return null; } } }),
    watch: () => noop,
    nextTick: (f) => (f && f()),
    onMounted: (fn) => mounted.push(fn),
    createApp: (opts) => { captured = opts; return { mount: () => ({}), use: noop, component: noop, config: {} }; }
};

const FILES = ['constants.js', 'utils.js', 'api.js', 'vocab-module-v2.js', 'speech-module.js',
    'ai-module.js', 'morphology-module.js', 'graph-module.js', 'vocab-sync.js',
    'quiz-module.js', 'report-module.js', 'app.js'];

let ok = true;
const say = (...a) => console.log(...a);

say('=== 1) 加载 12 个模块 ===');
for (const f of FILES) {
    try {
        vm.runInThisContext(fs.readFileSync(path.join(D, f), 'utf8'), { filename: f });
        say('  OK   ' + f);
    } catch (e) {
        say('  FAIL ' + f + ' : ' + e.message); ok = false;
    }
}

say('\n=== 2) 工厂函数（按 index.html 顺序）===');
const FACTORIES = ['createVocabModule', 'createSpeechModule', 'createAIModule',
    'createMorphologyModule', 'createGraphModule', 'createQuizModule', 'createReportModule'];
for (const n of FACTORIES) {
    const has = typeof global[n] === 'function';
    if (!has) ok = false;
    say('  ' + (has ? 'OK  ' : 'FAIL') + ' ' + n);
}
const syncKeys = ['createVocabSyncModule']
    .filter(k => typeof global[k] === 'function');
if (!syncKeys.length) ok = false;
say('  ' + (syncKeys.length ? 'OK  ' : 'FAIL') + ' createVocabSyncModule（vocab-sync.js 的导出名）');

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
            'submitAnswer', 'nextQuestion'];
        const miss = need.filter(k => ex[k] === undefined);
        if (miss.length) { say('  !! 模板需要但未暴露: ' + miss.join(', ')); ok = false; }
        else say('  OK   ' + need.length + ' 项关键接口全部暴露');

        // ---- 注入合成数据，验证各功能真实产出 ----
        const today = new Date();
        const iso = (d) => d.toISOString().slice(0, 10);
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

say('\n' + (ok ? '=== 无头运行时验证：通过 ===' : '=== 无头运行时验证：发现问题（见上）==='));
process.exit(ok ? 0 : 1);
