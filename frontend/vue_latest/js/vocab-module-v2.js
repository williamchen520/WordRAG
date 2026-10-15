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
    var DECK_UNSORTED = '__unsorted__';       // 历史数据（无 deckId 的词）归到「未分类」

        var loadVocab = function() {
            try {
                var savedWords = localStorage.getItem('vue_vocab_words');
                if (savedWords) vocabWords.value = JSON.parse(savedWords);
                var savedSettings = localStorage.getItem('vue_vocab_settings');
                if (savedSettings) vocabSettings.value = Object.assign(vocabSettings.value, JSON.parse(savedSettings));
                var savedDecks = localStorage.getItem('vue_vocab_decks');
                if (savedDecks) vocabDecks.value = JSON.parse(savedDecks);
            } catch (e) {
                console.warn('加载单词本失败', e);
            }
        };
        var saveVocab = function() {
            localStorage.setItem('vue_vocab_words', JSON.stringify(vocabWords.value));
            localStorage.setItem('vue_vocab_settings', JSON.stringify(vocabSettings.value));
            localStorage.setItem('vue_vocab_decks', JSON.stringify(vocabDecks.value));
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

        // 词表列表 + 每个词表的进度统计
        var getDeckList = function() {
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
        };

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
        // V11.10：今日新词上限 = 当前词表的每日配额；未选词表时用全局档位
        var getDailyQuota = function() {
            var id = activeDeckId ? activeDeckId.value : '';
            if (id && vocabDecks.value[id]) {
                return vocabDecks.value[id].wordsPerDay || vocabSettings.value.wordsPerDay;
            }
            return vocabSettings.value.wordsPerDay;
        };
        var getTodayNewWords = function() {
            var today = getTodayStr();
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
            return words.slice(0, getDailyQuota());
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
        var markWordReviewed = function(word, quality) {
            // quality: 'good'（记得）、'hard'（模糊）、'forgot'（忘记）
            word = word.trim().toLowerCase();
            var w = vocabWords.value[word];
            if (!w) return;
            var today = getTodayStr();
            w.reviewCount++;
            w.lastReviewDate = today;
            w.history.push({ date: today, quality: quality });

            // 根据复习质量调整下次复习时间
            var intervalIndex = Math.min(w.reviewCount - 1, REVIEW_INTERVALS.length - 1);
            var interval = REVIEW_INTERVALS[intervalIndex];
            if (quality === 'hard') {
                interval = Math.max(1, Math.floor(interval * 0.5)); // 模糊的话间隔减半
                w.mastered = false;
            } else if (quality === 'forgot') {
                interval = 1; // 忘记的话明天再复习
                w.reviewCount = Math.max(0, w.reviewCount - 1); // 回退一次
                w.mastered = false;
            } else if (quality === 'good' && w.reviewCount >= 6) {
                w.mastered = true; // 连续复习6次都记得，标记为已掌握
            }
            w.nextReviewDate = addDays(today, interval);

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
        };
        // V11.9：把「文本 -> 词条列表」的解析独立出来，导入与预览共用同一套规则
        // 支持的写法（每行一个）：
        //   biology 生物学            （空格分隔）
        //   biology\t生物学           （制表符，Excel 复制出来常见）
        //   biology,生物学            （逗号，csv 常见）
        //   biology /baɪˈɒlədʒi/ 生物学（第二列是音标时自动识别）
        //   1. biology 生物学         （行号前缀自动去掉）
        //   # 这是注释                 （# 或 // 开头的行跳过）
        var parseWordList = function(text) {
            var out = [];
            var seen = {};
            if (!text) return out;
            var lines = String(text).replace(/\r\n?/g, '\n').split('\n');
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i].trim();
                if (!line) continue;
                if (line.charAt(0) === '#' || line.indexOf('//') === 0) continue;
                // 去掉行号/项目符号前缀：1.  1)  1、  -  *  •
                line = line.replace(/^\s*(?:\d+\s*[.、)]|[-*•])\s*/, '');
                if (!line) continue;

                // 分隔符优先级：制表符 > 逗号（中英文）> 空白
                var parts;
                if (line.indexOf('\t') >= 0) parts = line.split('\t');
                else if (line.indexOf(',') >= 0 || line.indexOf('，') >= 0) parts = line.split(/[,，]/);
                else parts = line.split(/\s+/);

                var word = (parts[0] || '').trim().toLowerCase();
                var meaning = parts.slice(1).join(' ').trim();
                var phonetic = '';

                // 第二列是 /音标/ 或 [音标] 时单独提取
                if (parts.length >= 3) {
                    var p1 = (parts[1] || '').trim();
                    if (/^\/[^/]+\/$/.test(p1) || /^\[[^\]]+\]$/.test(p1)) {
                        phonetic = p1.replace(/^\/|\/$|^\[|\]$/g, '');
                        meaning = parts.slice(2).join(' ').trim();
                    }
                }
                // 释义开头的音标也一并去掉
                meaning = meaning.replace(/^\s*\/[^/]*\/\s*/, '').replace(/^\s*\[[^\]]*\]\s*/, '');

                // 只保留字母、连字符、撇号；剔除空词与超长串
                word = word.replace(/[^a-z'-]/g, '');
                if (!word || word.length > 45) continue;
                if (seen[word]) continue;
                seen[word] = 1;
                out.push({ word: word, phonetic: phonetic, meaning: meaning });
            }
            return out;
        };

        // V11.10：deckId 非空时，导入的词都归入该词表
        var importWordsFromText = function(text, deckId) {
            if (!text || !text.trim()) return 0;
            var imported = 0;
            var wordsToAdd = [];
            var parsed = parseWordList(text);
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
        var getVocabStats = function() {
            var total = Object.keys(vocabWords.value).length;
            var learned = 0;     // 已学（reviewCount>0）
            var mastered = 0;    // 已掌握
            var dueToday = 0;    // 今日待复习
            var newToday = 0;    // 今日待学新词
            var today = getTodayStr();
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                if (w.reviewCount > 0) learned++;
                if (w.mastered) mastered++;
                if (w.reviewCount > 0 && w.nextReviewDate <= today && !w.mastered) dueToday++;
                if (w.reviewCount === 0 && w.addedDate <= today) newToday++;
            }
            return {
                total: total,
                learned: learned,
                mastered: mastered,
                dueToday: dueToday,
                newToday: Math.min(newToday, vocabSettings.value.wordsPerDay),
                streak: vocabSettings.value.streak,
                totalReviews: vocabSettings.value.totalReviews,
                progress: total > 0 ? Math.round((learned / total) * 100) : 0
            };
        };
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
        getTodayNewWords: getTodayNewWords,
        getTodayReviewWords: getTodayReviewWords,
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
    };
};
