/**
 * vocab-module-v2.js（V11.7 模块化拆分）
 *
 * 由 app.js 拆分而来。工厂函数接收 ctx（共享上下文），
 * 返回暴露给模板的方法。所有模块在 setup() 末尾统一创建。
 */
window.createVocabModule = function(ctx) {
    var vocabSettings = ctx.vocabSettings;
    var vocabWords = ctx.vocabWords;

        var loadVocab = function() {
            try {
                var savedWords = localStorage.getItem('vue_vocab_words');
                if (savedWords) vocabWords.value = JSON.parse(savedWords);
                var savedSettings = localStorage.getItem('vue_vocab_settings');
                if (savedSettings) vocabSettings.value = Object.assign(vocabSettings.value, JSON.parse(savedSettings));
            } catch (e) {
                console.warn('加载单词本失败', e);
            }
        };
        var saveVocab = function() {
            localStorage.setItem('vue_vocab_words', JSON.stringify(vocabWords.value));
            localStorage.setItem('vue_vocab_settings', JSON.stringify(vocabSettings.value));
        };
        var addToVocabBook = function(word, phonetic, meaning) {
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
                history: []
            };
            saveVocab();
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
        var getTodayNewWords = function() {
            var today = getTodayStr();
            var words = [];
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                // 新词：reviewCount=0 且 添加日期<=今天
                if (w.reviewCount === 0 && w.addedDate <= today) {
                    words.push(w);
                }
            }
            // 按添加日期排序
            words.sort(function(a, b) { return a.addedDate.localeCompare(b.addedDate); });
            // 取前wordsPerDay个
            return words.slice(0, vocabSettings.value.wordsPerDay);
        };
        var getTodayReviewWords = function() {
            var today = getTodayStr();
            var words = [];
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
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
        var importWordsFromText = function(text) {
            if (!text || !text.trim()) return 0;
            var lines = text.split('\n');
            var imported = 0;
            var wordsToAdd = [];
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i].trim();
                if (!line) continue;
                // 支持格式：单词 释义（用空格或制表符分隔）
                var parts = line.split(/[\s\t]+/);
                var word = parts[0].trim().toLowerCase();
                var meaning = parts.slice(1).join(' ');
                if (word && !vocabWords.value[word]) {
                    wordsToAdd.push({ word: word, meaning: meaning });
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
                    phonetic: '',
                    meaning: w.meaning,
                    addedDate: today,
                    reviewCount: 0,
                    nextReviewDate: addDays(today, REVIEW_INTERVALS[0]),
                    lastReviewDate: null,
                    mastered: false,
                    history: []
                };
                imported++;
            }
            saveVocab();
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
        getVocabStats: getVocabStats,
        changeStage: changeStage,
        clearVocabBook: clearVocabBook,
    };
};
