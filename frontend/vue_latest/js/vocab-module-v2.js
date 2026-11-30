/**
 * vocab-module-v2.js（V11.7 模块化拆分）
 *
 * 由 app.js 拆分而来。工厂函数接收 ctx（共享上下文），
 * 返回暴露给模板的方法。所有模块在 setup() 末尾统一创建。
 */
window.createVocabModule = function(ctx) {
    var vocabSettings = ctx.vocabSettings;
    var vocabWords = ctx.vocabWords;
    var vocabDecks = ctx.vocabDecks;          // V11.10：词表 { [id]: deck }
    var activeDeckId = ctx.activeDeckId;      // V11.10：当前词表（'' 表示全部）
    var addStorageNotice = ctx.addStorageNotice;
    var importBlockedReason = ctx.importBlockedReason;   // V11.27：导入被拒绝的原因（可能为 undefined）
    var DECK_UNSORTED = '__unsorted__';       // 历史数据（无 deckId 的词）归到「未分类」

        // V11.26：三个存储键的名字只在这里写一份（读一处、写一处，抄错一个字符就会
        // 「读的是 A 键、写的是 B 键」——数据看着在，实际两套）
        var STORE_KEYS = {
            words: 'vue_vocab_words',
            decks: 'vue_vocab_decks',
            settings: 'vue_vocab_settings'
        };

        // 提示要**累加**而不是覆盖：搜索历史和单词本可能同时出问题，
        // 后一条盖掉前一条就等于把一半事实藏起来（app.js 的 addStorageNotice 负责拼接）。
        var addNotice = function(text) {
            if (!text) return;
            if (typeof addStorageNotice === 'function') addStorageNotice(text);
            else console.warn(text);
        };

        // settings 是「有已知键的小配置」：顶层形态对还不够，值本身也得是能算的类型。
        // 比如 wordsPerDay 被存成 'abc'，计划页会一路算出 NaN —— 不报错，但数字全乱。
        // 认不出的键一律落回默认值（默认值只有 VOCAB_SETTINGS_DEFAULTS 一份）。
        var sanitizeVocabSettings = function(raw) {
            var out = Object.assign({}, VOCAB_SETTINGS_DEFAULTS);
            if (!isPlainObject(raw)) return out;
            if (typeof raw.stage === 'string' && raw.stage.trim()) out.stage = raw.stage;
            ['wordsPerDay', 'streak', 'totalReviews'].forEach(function(k) {
                if (typeof raw[k] === 'number' && isFinite(raw[k])) out[k] = raw[k];
            });
            // lastStudyDate 允许 null（从没学过）或日期字符串，别的形态不要
            if (raw.lastStudyDate === null || typeof raw.lastStudyDate === 'string') {
                out.lastStudyDate = raw.lastStudyDate;
            }
            return out;
        };

        // 读 localStorage -> 状态。
        // V11.26 起**任何一处形态不对都不塞进状态**（旧行为是 JSON.parse 完直接塞，
        // 「存成数组 -> 复习静默失效 / 加的词刷新就没」就是这么来的），
        // 并且必须留下一句看得见的提示：静默重置等于替用户销毁了数据。
        // 返回 problems 数组，便于调用方或测试核对到底哪一处在报。
        var loadVocab = function() {
            var rw = readStoreJson(STORE_KEYS.words, 'object');
            var rd = readStoreJson(STORE_KEYS.decks, 'object');
            var rs = readStoreJson(STORE_KEYS.settings, 'object');
            vocabWords.value = rw.value;
            vocabDecks.value = rd.value;
            vocabSettings.value = sanitizeVocabSettings(rs.value);

            // 键名与备份键名成对写；备份键由 readStoreJson 负责写入
            var problems = [
                { name: '单词本', status: rw.status, backup: STORE_KEYS.words + '__bak' },
                { name: '词表', status: rd.status, backup: STORE_KEYS.decks + '__bak' },
                { name: '学习设置', status: rs.status, backup: STORE_KEYS.settings + '__bak' }
            ];
            var text = storeProblemText(problems);
            if (text) addNotice(text);
            return problems;
        };

        // 返回是否**三条都**写成功。写失败（配额满 / 隐私模式）要立刻让人知道，
        // 否则用户以为存住了，刷新才发现白学。
        var saveVocab = function() {
            var okWords = writeStoreJson(STORE_KEYS.words, vocabWords.value);
            var okDecks = writeStoreJson(STORE_KEYS.decks, vocabDecks.value);
            var okSettings = writeStoreJson(STORE_KEYS.settings, vocabSettings.value);
            if (!okWords || !okDecks || !okSettings) {
                addNotice('⚠️ 本地保存失败（浏览器存储空间已满或被禁用）。' +
                    '刚做的改动只在这个页面里有效，刷新就会丢 —— 建议先导出词表备份。');
                return false;
            }
            return true;
        };

        // ==================== V11.10：词表（Deck）管理 ====================
        var makeDeckId = function() {
            return 'deck_' + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36);
        };

        // 新建词表：planDays 决定每天该背多少新词（自动向上取整）
        // 返回 { id, wordsPerDay, targetDate }
        var createDeck = function(name, source, planDays) {
            var id = makeDeckId();
            var days = Math.max(1, parseInt(planDays, 10) || 30);
            vocabDecks.value[id] = {
                id: id,
                name: (name || '').trim() || '未命名词表',
                source: source || '',
                total: 0,
                createdAt: getTodayStr(),
                planDays: days,
                wordsPerDay: 0,        // setTotal 时按 planDays 反推
                targetDate: addDays(getTodayStr(), days),
                tag: ''
            };
            saveVocab();
            return vocabDecks.value[id];
        };

        // 词表录入词后更新 total / wordsPerDay
        var refreshDeckTotal = function(deckId) {
            if (!deckId || !vocabDecks.value[deckId]) return;
            var n = 0;
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                if (vocabWords.value[keys[i]] && vocabWords.value[keys[i]].deckId === deckId) n++;
            }
            var d = vocabDecks.value[deckId];
            d.total = n;
            d.wordsPerDay = Math.max(1, Math.ceil(n / (d.planDays || 30)));
            saveVocab();
        };

        // 修改计划天数 -> 重算每日新词量与预计完成日
        var updateDeckPlan = function(deckId, planDays) {
            var d = vocabDecks.value[deckId];
            if (!d) return false;
            d.planDays = Math.max(1, parseInt(planDays, 10) || 30);
            d.wordsPerDay = Math.max(1, Math.ceil((d.total || 0) / d.planDays));
            d.targetDate = addDays(d.createdAt || getTodayStr(), d.planDays);
            saveVocab();
            return true;
        };

        var renameDeck = function(deckId, name) {
            if (!vocabDecks.value[deckId]) return false;
            vocabDecks.value[deckId].name = (name || '').trim() || vocabDecks.value[deckId].name;
            saveVocab();
            return true;
        };

        // 删除词表；withWords=true 时连同属于它的单词一起删
        var deleteDeck = function(deckId, withWords) {
            if (!vocabDecks.value[deckId]) return 0;
            var removed = 0;
            if (withWords) {
                var keys = Object.keys(vocabWords.value);
                for (var i = 0; i < keys.length; i++) {
                    var w = vocabWords.value[keys[i]];
                    if (w && w.deckId === deckId) { delete vocabWords.value[keys[i]]; removed++; }
                }
            } else {
                var keys2 = Object.keys(vocabWords.value);
                for (var j = 0; j < keys2.length; j++) {
                    var w2 = vocabWords.value[keys2[j]];
                    if (w2 && w2.deckId === deckId) w2.deckId = '';
                }
            }
            delete vocabDecks.value[deckId];
            if (activeDeckId.value === deckId) activeDeckId.value = '';
            saveVocab();
            return removed;
        };

        // 词表列表 + 每个词表的进度统计（V11.135：computed，模板多次调用只算一次）
        var deckListComputed = Vue.computed(function() {
            todayRef.value;      // 只建立依赖：跨天时 ticker 改它 → 本 computed 失效
            var today = getTodayStr();
            var out = [];
            var ids = Object.keys(vocabDecks.value);
            for (var i = 0; i < ids.length; i++) {
                var d = vocabDecks.value[ids[i]];
                var total = 0, learned = 0, mastered = 0, due = 0;
                var keys = Object.keys(vocabWords.value);
                for (var k = 0; k < keys.length; k++) {
                    var w = vocabWords.value[keys[k]];
                    if (!w || w.deckId !== d.id) continue;
                    total++;
                    if (w.reviewCount > 0) learned++;
                    if (w.mastered) mastered++;
                    if (w.reviewCount > 0 && !w.mastered && w.nextReviewDate && w.nextReviewDate <= today) due++;
                }
                out.push({
                    id: d.id,
                    name: d.name,
                    source: d.source,
                    planDays: d.planDays,
                    wordsPerDay: d.wordsPerDay || Math.max(1, Math.ceil(total / (d.planDays || 30))),
                    targetDate: d.targetDate,
                    createdAt: d.createdAt,
                    total: total,
                    learned: learned,
                    mastered: mastered,
                    due: due,
                    percent: total > 0 ? Math.round(mastered / total * 100) : 0,
                    learnedPercent: total > 0 ? Math.round(learned / total * 100) : 0
                });
            }
            out.sort(function(a, b) { return (a.createdAt || '').localeCompare(b.createdAt || ''); });
            return out;
        });
        var getDeckList = function() { return deckListComputed.value; };

        // 「未分类」里有多少词（历史数据，导入前手动加的）
        var getUnsortedCount = function() {
            var n = 0;
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                if (w && !w.deckId) n++;
            }
            return n;
        };

        var setActiveDeck = function(deckId) {
            activeDeckId.value = deckId || '';
        };

        // 按当前词表过滤单词（词表内 / 全部）
        var wordsInActiveDeck = function() {
            var keys = Object.keys(vocabWords.value);
            var out = [];
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                if (!w) continue;
                if (activeDeckId.value && w.deckId !== activeDeckId.value) continue;
                out.push(w);
            }
            return out;
        };
        var addToVocabBook = function(word, phonetic, meaning, deckId) {
            if (!word || !word.trim()) return false;
            word = word.trim().toLowerCase();
            if (vocabWords.value[word]) return false; // 已存在
            var today = getTodayStr();
            vocabWords.value[word] = {
                word: word,
                phonetic: phonetic || '',
                meaning: meaning || '',
                addedDate: today,
                reviewCount: 0,
                nextReviewDate: addDays(today, REVIEW_INTERVALS[0]),
                lastReviewDate: null,
                mastered: false,
                history: [],
                deckId: deckId || (activeDeckId ? activeDeckId.value : '') || ''
            };
            saveVocab();
            if (deckId) refreshDeckTotal(deckId);
            return true;
        };
        var removeFromVocabBook = function(word) {
            if (vocabWords.value[word]) {
                delete vocabWords.value[word];
                saveVocab();
            }
        };
        var isInVocabBook = function(word) {
            if (!word) return false;
            return !!vocabWords.value[word.trim().toLowerCase()];
        };

        // V11.24：旧版「⭐ 收藏」列表（vue_demo_vocab）一次性并入单词本。
        // 背景：详情页的「⭐ 收藏」长期写的是这份**独立**列表，而「我的收藏」标签页显示的
        // 却是单词本（vocabWords）—— 同一个概念两套存储，界面自相矛盾：
        // 点收藏角标会变，但标签页里的单词本一个词都不多（2026-10-16 实机验收实测到）。
        // 处置：按钮改指单词本（单一数据源）；存量数据**迁入而不丢弃**，
        // 原键改名保留为备份（vue_demo_vocab.migrated），随时可回滚。
        // 返回：本次真正迁入的条数（已存在的同名词不重复计入）。
        var LEGACY_FAV_KEY = 'vue_demo_vocab';
        var LEGACY_FAV_BAK = 'vue_demo_vocab.migrated';
        var migrateLegacyFavorites = function() {
            var raw = null;
            try { raw = JSON.parse(localStorage.getItem(LEGACY_FAV_KEY) || 'null'); } catch (e) { raw = null; }
            // 形态不认识就**原样留着**，什么都不做 —— 没把握时不许动用户的数据
            if (!raw || !Array.isArray(raw)) return 0;
            if (!raw.length) {                 // 空数组 = 旧收藏本来就是空的，清掉键即可
                try { localStorage.removeItem(LEGACY_FAV_KEY); } catch (e) {}
                return 0;
            }
            var n = 0;
            for (var i = 0; i < raw.length; i++) {
                var it = raw[i] || {};
                var w = String(it.word || '').trim().toLowerCase();
                if (!w) continue;
                // addToVocabBook 自带「已存在则返回 false」，所以同名词不会被覆盖、也不会重复计数
                if (addToVocabBook(w, it.phonetic || '', '')) n++;
            }
            // 无论迁了几条都留备份并清掉原键，避免每次启动重复迁移
            try { localStorage.setItem(LEGACY_FAV_BAK, JSON.stringify(raw)); } catch (e) {}
            try { localStorage.removeItem(LEGACY_FAV_KEY); } catch (e) {}
            return n;
        };

        // V11.10：今日新词上限 = 当前词表的每日配额；未选词表时用全局档位
        var getDailyQuota = function() {
            var id = activeDeckId ? activeDeckId.value : '';
            if (id && vocabDecks.value[id]) {
                return vocabDecks.value[id].wordsPerDay || vocabSettings.value.wordsPerDay;
            }
            return vocabSettings.value.wordsPerDay;
        };
        // ==================== V11.22：「今日已学」的两个计数器 ====================
        // history 是按时间追加的，所以 history[0] 是**第一次**复习的日期。
        //   - 首次复习发生在今天  -> 这个词是「今天新学的」
        //   - 最后一次复习在今天但首次不是 -> 这是「今天的复习」，不是新词
        // 两者互斥，相加 = 今天真正动过的词数。计划页（plan-module.js）与
        // 「今日新词」列表都以此为准，保证「目标 = 已完成 + 待完成」恒成立。
        var firstStudyToday = function(w, today) {
            var h = w && w.history;
            if (!h || !h.length) return false;
            if (h[0].date !== today) return false;
            // history 条数少于 reviewCount = 记录不完整（V11.8 之前的老词只有次数没有明细），
            // 这时无法断定「第一次」到底是不是今天。保守判为**不是**今天新学：
            // 宁可让今日清单多留一个词，也不要提前把还没巩固的词从清单里藏掉。
            if ((w.reviewCount || 0) > h.length) return false;
            return true;
        };
        var reviewedTodayOnce = function(w, today) {
            var h = w && w.history;
            if (!h || !h.length) return false;
            var last = h[h.length - 1];
            return !!(last && last.date === today) && !firstStudyToday(w, today);
        };
        // 今天新学了多少个（范围：当前词表 / 全部）
        var countNewLearnedToday = function() {
            var today = getTodayStr();
            var words = wordsInActiveDeck();
            var n = 0;
            for (var i = 0; i < words.length; i++) if (firstStudyToday(words[i], today)) n++;
            return n;
        };
        // 今天复习了多少个旧词（不含今天新学的）
        var countReviewedToday = function() {
            var today = getTodayStr();
            var words = wordsInActiveDeck();
            var n = 0;
            for (var i = 0; i < words.length; i++) if (reviewedTodayOnce(words[i], today)) n++;
            return n;
        };
        // V11.22 修正：「今日新词」必须是**一天**的配额，不是**一批**的配额。
        // 旧实现只按 getDailyQuota() 截断，不看今天已经学过多少 —— 于是学完 30 个后
        // 列表立刻又冒出 30 个（对应界面上写着的「每天 N 个新词」，名不符实）。
        // 现在扣掉今天已学：学满配额后列表自然清空，「今日待学」才真的是 0。
        var getTodayNewWords = function() {
            var today = getTodayStr();
            var left = getDailyQuota() - countNewLearnedToday();
            if (left <= 0) return [];
            var words = [];
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                if (!w) continue;
                // V11.10：限定在当前词表内
                if (activeDeckId && activeDeckId.value && w.deckId !== activeDeckId.value) continue;
                // 新词：reviewCount=0 且 添加日期<=今天
                if (w.reviewCount === 0 && w.addedDate <= today) {
                    words.push(w);
                }
            }
            // 按添加日期排序
            words.sort(function(a, b) { return a.addedDate.localeCompare(b.addedDate); });
            return words.slice(0, left);
        };
        var getTodayReviewWords = function() {
            var today = getTodayStr();
            var words = [];
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                if (!w) continue;
                // V11.10：限定在当前词表内
                if (activeDeckId && activeDeckId.value && w.deckId !== activeDeckId.value) continue;
                // 需要复习：reviewCount>0 且 nextReviewDate<=今天 且 未掌握
                if (w.reviewCount > 0 && w.nextReviewDate <= today && !w.mastered) {
                    words.push(w);
                }
            }
            // 按下次复习日期排序（越早的越靠前）
            words.sort(function(a, b) { return a.nextReviewDate.localeCompare(b.nextReviewDate); });
            return words;
        };
        // ==================== V11.12：SM-2 自适应间隔（SuperMemo 2） ====================
        // 之前是固定间隔 [1,2,4,7,15]，对所有单词一视同仁 —— 简单的 cat 和
        // 生僻的 pneumonoultramicroscopic 走同一套节奏，这是效率的最大短板。
        // SM-2 给每个单词维护：
        //   ef         难度系数（初始 2.5，答得好上调、答得差下调，下限 1.3）
        //   interval   当前间隔天数（答对时按 ef 放大）
        //   repetition 连续答对次数（答错归零）
        var SM2_GRADE = { good: 5, hard: 3, forgot: 1 };
        var EF_MIN = 1.3;
        var EF_INIT = 2.5;
        var INTERVAL_MAX = 365;

        // 老数据兼容：历史单词只有 reviewCount，补上 ef / interval / repetition
        var ensureSm2Fields = function(w) {
            // V11.26：先把基础字段的形态修好，再谈 SM-2。
            // 这些以前都没管，而每一条都有「不报错但结果不对」的路径：
            //   reviewCount 是 undefined/'abc' -> ++ 得 NaN -> 「今天该复习几个」静默变空；
            //   history 不是数组 -> markWordReviewed 在 w.history.push 上直接抛错，复习卡住；
            //   mastered 是字符串 'false' -> 真值判断恒真，没掌握的词被算成已掌握。
            var rc = Number(w.reviewCount);
            w.reviewCount = (isFinite(rc) && rc >= 0) ? rc : 0;
            if (!Array.isArray(w.history)) w.history = [];
            // 注意不能用 !!/Boolean 一刀切：字符串 'false' 和 '0' 都是真值，
            // 会把「没掌握」算成「已掌握」，而掌握率又直接喂给报告页。
            if (typeof w.mastered !== 'boolean') {
                w.mastered = (w.mastered === true || w.mastered === 1 || w.mastered === 'true');
            }
            // NaN 也是 number，光看 typeof 会漏掉它 —— 而 NaN 会让间隔越算越乱
            if (typeof w.ef !== 'number' || !isFinite(w.ef)) {
                w.ef = EF_INIT;
                var idx = Math.max(0, Math.min((w.reviewCount || 0) - 1, REVIEW_INTERVALS.length - 1));
                w.interval = REVIEW_INTERVALS[idx];
                w.repetition = w.reviewCount || 0;
            }
            if (typeof w.interval !== 'number' || !isFinite(w.interval)) w.interval = REVIEW_INTERVALS[0];
            if (typeof w.repetition !== 'number' || !isFinite(w.repetition)) w.repetition = 0;
        };

        // 预览：某个单词今天复习后，下一次间隔会是多少天（用于 UI 提示）
        var previewNextInterval = function(word, quality) {
            var w = vocabWords.value[String(word || '').trim().toLowerCase()];
            if (!w) return null;
            ensureSm2Fields(w);
            var q = SM2_GRADE[quality] != null ? SM2_GRADE[quality] : 3;
            if (q < 3) return 1;
            var iv;
            if (w.repetition === 0) iv = 1;
            else if (w.repetition === 1) iv = 6;
            else iv = Math.round(w.interval * w.ef);
            if (q === 3) iv = Math.max(1, Math.round(iv * 0.6));
            return Math.min(INTERVAL_MAX, iv);
        };

        var markWordReviewed = function(word, quality) {
            // quality: 'good'（记得）、'hard'（模糊）、'forgot'（忘记）
            word = word.trim().toLowerCase();
            var w = vocabWords.value[word];
            if (!w) return;
            ensureSm2Fields(w);
            var today = getTodayStr();
            var q = SM2_GRADE[quality] != null ? SM2_GRADE[quality] : 3;

            w.reviewCount++;
            w.lastReviewDate = today;
            w.history.push({ date: today, quality: quality });

            if (q < 3) {
                // 没想起来：熟练度归零，明天重来
                w.repetition = 0;
                w.interval = 1;
                w.mastered = false;
            } else {
                if (w.repetition === 0) w.interval = 1;
                else if (w.repetition === 1) w.interval = 6;
                else w.interval = Math.round(w.interval * w.ef);
                w.repetition++;
                // 模糊（想起来了但很吃力）：只给六成间隔
                if (q === 3) w.interval = Math.max(1, Math.round(w.interval * 0.6));
                if (w.interval > INTERVAL_MAX) w.interval = INTERVAL_MAX;
                // 连续答对 5 次以上且间隔已拉到 21 天 -> 判定掌握
                if (q === 5 && w.repetition >= 5 && w.interval >= 21) w.mastered = true;
            }

            // SM-2 的 ef 更新公式，下限 1.3（越难的词 ef 越低，间隔增长越慢）
            w.ef = w.ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02));
            if (w.ef < EF_MIN) w.ef = EF_MIN;

            w.nextReviewDate = addDays(today, w.interval);

            // 更新统计
            vocabSettings.value.totalReviews++;
            if (vocabSettings.value.lastStudyDate !== today) {
                if (vocabSettings.value.lastStudyDate === addDays(today, -1)) {
                    vocabSettings.value.streak++; // 连续学习
                } else {
                    vocabSettings.value.streak = 1; // 重新开始
                }
                vocabSettings.value.lastStudyDate = today;
            }
            saveVocab();
            return { interval: w.interval, ef: Math.round(w.ef * 100) / 100, repetition: w.repetition, mastered: !!w.mastered };
        };
        // V11.9：把「文本 -> 词条列表」的解析独立出来，导入与预览共用同一套规则
        // 支持的写法（每行一个）：
        //   biology 生物学            （空格分隔）
        //   biology\t生物学           （制表符，Excel 复制出来常见）
        //   biology,生物学            （逗号，csv 常见）
        //   biology /baɪˈɒlədʒi/ 生物学（第二列是音标时自动识别）
        //   1. biology 生物学         （行号前缀自动去掉）
        //   # 这是注释                 （# 或 // 开头的行跳过）
        //
        // V11.25：实现搬到了 anki-module.js 的 parseVocabText —— 那里同时要认
        // Anki 的文件头、引号字段、HTML 字段和 tags/notetype 特殊列。
        // 这里是**唯一**的解析入口的转发，不保留第二套规则：两份实现迟早会分叉，
        // 而分叉的后果是同一份文件在「预览」里数出 10 个词、真正导入却只有 8 个。
        // V11.27：完整解析结果（rows + meta）。导入路径需要看 meta 才能判断
        // 「这是不是 Anki 挖空卡」—— 挖空卡里每行是一句带 {{c1::…}} 的填空题，
        // 当成词表导入只会得到一堆乱码单词，而且全程不报错。
        var parseVocabDoc = function(text) {
            if (typeof ctx.parseVocabText !== 'function') {
                throw new Error('parseVocabText 不可用：anki-module.js 未加载或创建顺序不对');
            }
            return ctx.parseVocabText(text);
        };

        var parseWordList = function(text) {
            // 宁可炸出声音也不要静默返回空数组 —— 静默的后果是「点了导入，
            // 没有任何反应，也不报错」，排查起来比报错难十倍。
            return parseVocabDoc(text).rows;
        };

        // V11.10：deckId 非空时，导入的词都归入该词表
        var importWordsFromText = function(text, deckId) {
            if (!text || !text.trim()) return 0;
            var imported = 0;
            var wordsToAdd = [];
            var doc = parseVocabDoc(text);
            // 挖空卡明确拒绝（理由见 anki-module 的 clozeRejectReason）
            if (doc.meta && doc.meta.isCloze) {
                var why = (typeof ctx.clozeRejectReason === 'function')
                    ? ctx.clozeRejectReason(text)
                    : '这是 Anki 挖空卡文件，不是词表，已拒绝导入。';
                if (importBlockedReason) importBlockedReason.value = why;
                return 0;
            }
            var parsed = doc.rows;
            for (var i = 0; i < parsed.length; i++) {
                var item = parsed[i];
                if (item.word && !vocabWords.value[item.word]) {
                    wordsToAdd.push({ word: item.word, phonetic: item.phonetic, meaning: item.meaning });
                }
            }
            // Fisher-Yates 随机打乱
            for (var i = wordsToAdd.length - 1; i > 0; i--) {
                var j = Math.floor(Math.random() * (i + 1));
                var temp = wordsToAdd[i];
                wordsToAdd[i] = wordsToAdd[j];
                wordsToAdd[j] = temp;
            }
            // 添加到单词本
            var today = getTodayStr();
            for (var i = 0; i < wordsToAdd.length; i++) {
                var w = wordsToAdd[i];
                vocabWords.value[w.word] = {
                    word: w.word,
                    phonetic: w.phonetic || '',
                    meaning: w.meaning,
                    addedDate: today,
                    reviewCount: 0,
                    nextReviewDate: addDays(today, REVIEW_INTERVALS[0]),
                    lastReviewDate: null,
                    mastered: false,
                    history: [],
                    deckId: deckId || ''
                };
                imported++;
            }
            saveVocab();
            if (deckId) refreshDeckTotal(deckId);
            return imported;
        };
        // ==================== V11.22：统计口径与「今日新词」列表对齐 ====================
        // 旧实现有两个名不符实的地方，界面上直接可见：
        //   ① 词数统计是**全库**的，而「今日新词 / 今日复习」两个列表是**当前词表**的 ——
        //      选了词表之后，顶部写「今日待学 30」，点进列表却只有 5 个。
        //   ② newToday 的配额取的是全局档位 vocabSettings.wordsPerDay，不是当前词表的
        //      wordsPerDay —— 词表说「每天 10 个」，顶部数字却按「每天 30 个」封顶。
        // 现在两个数字都由 wordsInActiveDeck() + getDailyQuota() 得出，与列表同源。
        // 注意：连续天数（streak）与累计复习（totalReviews）仍取自 vocabSettings ——
        // 那是「你」的习惯统计，不分词表，这一点是刻意的。
        var buildVocabStats = function() {
            var today = getTodayStr();
            var words = wordsInActiveDeck();
            var total = words.length;
            var learned = 0;     // 已学（reviewCount>0）
            var mastered = 0;    // 已掌握
            var dueToday = 0;    // 今日待复习
            var freshLeft = 0;   // 还没开始学的
            for (var i = 0; i < words.length; i++) {
                var w = words[i];
                if (!w) continue;
                if (w.reviewCount > 0) learned++;
                if (w.mastered) mastered++;
                if (w.reviewCount > 0 && w.nextReviewDate <= today && !w.mastered) dueToday++;
                if (w.reviewCount === 0 && w.addedDate <= today) freshLeft++;
            }
            // 今日待学 = min(还没开始学的, 今天还剩几个配额)，与 getTodayNewWords().length 一致
            var quotaLeft = Math.max(0, getDailyQuota() - countNewLearnedToday());
            return {
                total: total,
                learned: learned,
                mastered: mastered,
                dueToday: dueToday,
                newToday: Math.min(freshLeft, quotaLeft),
                streak: vocabSettings.value.streak,
                totalReviews: vocabSettings.value.totalReviews,
                progress: total > 0 ? Math.round((learned / total) * 100) : 0
            };
        };

        // V11.128：模板里调了 **10 次**，每次全词表扫一遍。改 computed 只算一次。
        // 调用点不动 —— 模板仍写 getVocabStats()。
        var vocabStatsComputed = Vue.computed(function () {
            todayRef.value;      // 只建立依赖：跨天时 ticker 改它 → 本 computed 失效
            return buildVocabStats();
        });
        var getVocabStats = function() { return vocabStatsComputed.value; };

        var changeStage = function(stage) {
            vocabSettings.value.stage = stage;
            var config = STAGE_CONFIG[stage];
            if (config) {
                vocabSettings.value.wordsPerDay = config.wordsPerDay;
            }
            saveVocab();
        };
        var clearVocabBook = function() {
            if (confirm('确定要清空单词本吗？此操作不可恢复！')) {
                vocabWords.value = {};
                saveVocab();
            }
        };

        // ==================== V11.8：学习曲线可视化 ====================
        // 艾宾浩斯遗忘曲线原理：
        //   不复习   -> 记忆保持率按指数衰减，迅速趋近 0
        //   间隔复习 -> 每次复习把保持率拉回 100%，且记忆强度逐次增强（S 翻倍），
        //              由于复习间隔也大致翻倍，每次复习前的保持率稳定在 ~45%
        // 模型：R(t) = 100 * exp(-t / S)，t 单位=天，S=记忆强度
        var CURVE_MAX_DAYS = 31;                       // 横轴最大天数
        var CURVE_W = 340, CURVE_H = 180;              // viewBox 尺寸
        var CURVE_X0 = 42, CURVE_X1 = 330;             // 绘图区左右
        var CURVE_Y0 = 14, CURVE_Y1 = 152;             // 绘图区上下（上=100%）

        // X 轴用对数刻度：否则前几天的剧烈变化会被压成一条竖线
        var curveX = function(day) {
            var t = day <= 0 ? 0 : Math.log(1 + day) / Math.log(1 + CURVE_MAX_DAYS);
            return CURVE_X0 + t * (CURVE_X1 - CURVE_X0);
        };
        var curveY = function(percent) {
            var p = Math.max(0, Math.min(100, percent));
            return CURVE_Y1 - (p / 100) * (CURVE_Y1 - CURVE_Y0);
        };

        var getForgettingCurve = function() {
            // ---- 1) 不复习：连续采样 ----
            var pts = [];
            var steps = 140;
            for (var i = 0; i <= steps; i++) {
                // 用幂函数采样，使曲线在前期更密
                var d0 = CURVE_MAX_DAYS * Math.pow(i / steps, 2);
                var r0 = 100 * Math.exp(-d0 / 1.2);
                pts.push(curveX(d0).toFixed(1) + ',' + curveY(r0).toFixed(1));
            }
            var forgetPath = 'M' + pts.join(' L');

            // ---- 2) 间隔复习：按 REVIEW_INTERVALS 逐段衰减 + 复习时重置 100% ----
            var strength = 1.2;                        // 初始记忆强度
            var day = 0;
            var rpts = [curveX(0).toFixed(1) + ',' + curveY(100).toFixed(1)];
            var markers = [];
            for (var n = 0; n < REVIEW_INTERVALS.length; n++) {
                var gap = REVIEW_INTERVALS[n];
                var endDay = Math.min(CURVE_MAX_DAYS, day + gap);
                var seg = 20;
                for (var k = 1; k <= seg; k++) {
                    var d1 = day + (endDay - day) * (k / seg);
                    var r1 = 100 * Math.exp(-(d1 - day) / strength);
                    rpts.push(curveX(d1).toFixed(1) + ',' + curveY(r1).toFixed(1));
                }
                var beforeR = 100 * Math.exp(-(endDay - day) / strength);
                if (endDay < CURVE_MAX_DAYS) {
                    markers.push({
                        day: endDay,
                        x: curveX(endDay),
                        y: curveY(beforeR),
                        before: Math.round(beforeR),
                        index: n + 1
                    });
                    // 复习 -> 保持率回到 100%
                    rpts.push(curveX(endDay).toFixed(1) + ',' + curveY(100).toFixed(1));
                }
                day = endDay;
                strength = strength * 2;               // 每成功复习一次，记忆强度翻倍
                if (day >= CURVE_MAX_DAYS) break;
            }
            var reviewPath = 'M' + rpts.join(' L');

            // ---- 3) 网格与刻度 ----
            var gridY = [];
            for (var v = 0; v <= 100; v += 25) {
                gridY.push({ y: curveY(v), label: v });
            }
            var gridX = [];
            var xTicks = [0, 1, 3, 7, 14, 31];
            for (var t = 0; t < xTicks.length; t++) {
                gridX.push({ x: curveX(xTicks[t]), label: xTicks[t] });
            }

            return {
                width: CURVE_W,
                height: CURVE_H,
                x0: CURVE_X0, x1: CURVE_X1, y0: CURVE_Y0, y1: CURVE_Y1,
                forgetPath: forgetPath,
                reviewPath: reviewPath,
                markers: markers,
                gridY: gridY,
                gridX: gridX,
                intervals: REVIEW_INTERVALS
            };
        };

        // 每个单词的复习进度（复习 REVIEW_INTERVALS.length 次即标记已掌握）
        var getWordProgressList = function() {
            var keys = Object.keys(vocabWords.value);
            var total = REVIEW_INTERVALS.length;
            var today = getTodayStr();
            var list = [];
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                if (!w) continue;
                // V11.10：限定在当前词表内
                if (activeDeckId && activeDeckId.value && w.deckId !== activeDeckId.value) continue;
                var cnt = w.reviewCount || 0;
                list.push({
                    word: w.word,
                    meaning: w.meaning || '',
                    reviewCount: cnt,
                    total: total,
                    percent: Math.min(100, Math.round(cnt / total * 100)),
                    mastered: !!w.mastered,
                    nextReviewDate: w.nextReviewDate || '',
                    due: !w.mastered && cnt > 0 && !!w.nextReviewDate && w.nextReviewDate <= today
                });
            }
            // 未掌握的排前面，其次复习次数多的排前面
            list.sort(function(a, b) {
                if (a.mastered !== b.mastered) return a.mastered ? 1 : -1;
                return b.reviewCount - a.reviewCount;
            });
            return list;
        };

    return {
        loadVocab: loadVocab,
        saveVocab: saveVocab,
        addToVocabBook: addToVocabBook,
        removeFromVocabBook: removeFromVocabBook,
        isInVocabBook: isInVocabBook,
        migrateLegacyFavorites: migrateLegacyFavorites,   // V11.24
        getTodayNewWords: getTodayNewWords,
        getTodayReviewWords: getTodayReviewWords,
        // V11.22：今日已学 / 今日已复习（plan-module 与「今日新词」列表共用同一口径）
        countNewLearnedToday: countNewLearnedToday,
        countReviewedToday: countReviewedToday,
        markWordReviewed: markWordReviewed,
        importWordsFromText: importWordsFromText,
        parseWordList: parseWordList,
        getVocabStats: getVocabStats,
        changeStage: changeStage,
        clearVocabBook: clearVocabBook,
        // V11.8：学习曲线可视化 + 单词复习进度（供模板渲染）
        getForgettingCurve: getForgettingCurve,
        getWordProgressList: getWordProgressList,
        // V11.10：词表（Deck）
        createDeck: createDeck,
        updateDeckPlan: updateDeckPlan,
        renameDeck: renameDeck,
        deleteDeck: deleteDeck,
        getDeckList: getDeckList,
        getUnsortedCount: getUnsortedCount,
        setActiveDeck: setActiveDeck,
        getDailyQuota: getDailyQuota,
        // V11.25：当前范围内的词（导出用它，别再写一份「按词表过滤」的循环）
        wordsInActiveDeck: wordsInActiveDeck,
        // V11.12：SM-2 自适应间隔
        previewNextInterval: previewNextInterval,
        ensureSm2Fields: ensureSm2Fields,
    };
};
