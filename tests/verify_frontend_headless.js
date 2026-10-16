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
    'quiz-module.js', 'report-module.js', 'family-module.js', 'app.js'];

let ok = true;
const say = (...a) => console.log(...a);

say('=== 1) 加载 ' + FILES.length + ' 个模块 ===');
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

const familyFactories = ['createFamilyModule'].filter(k => typeof global[k] === 'function');
if (!familyFactories.length) ok = false;
say('  ' + (familyFactories.length ? 'OK  ' : 'FAIL') + ' createFamilyModule（family-module.js 的导出名）');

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
            // V11.19 双语翻译失败态 + 重试（模板里绑了 click，漏一个整站白屏）
            'isTranslationFailed', 'retryFailedTranslations',
            // V11.20 图谱导出（模板里绑了 click / v-if，漏一个整站白屏）
            'exportGraphPNG', 'exportGraphJSON', 'graphExportMsg', 'graphExportErr'];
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

        if (r1 !== true) { say('  FAIL 查询未成功'); ok = false; }
        if (calls.length !== 2) { say('  FAIL 请求数应为 2（status + 词族），实际 ' + calls.length); ok = false; }
        if (ex.familyMembers.value.length !== 3) { say('  FAIL 同族词数不为 3'); ok = false; }
        if (ex.familyWord.value !== 'port') { say('  FAIL familyWord 未回填'); ok = false; }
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
        global.cytoscape = () => Object.assign(cyStub(), {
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

checkWordFamily().then(checkTranslationFailure).then(checkGraphExport).then(() => {
    say('\n' + (ok ? '=== 无头运行时验证：通过 ===' : '=== 无头运行时验证：发现问题（见上）==='));
    process.exit(ok ? 0 : 1);
}).catch(e => {
    say('\n  FAIL 验证段本身抛错: ' + e.message);
    process.exit(1);
});
