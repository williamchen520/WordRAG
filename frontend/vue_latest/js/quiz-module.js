/**
 * quiz-module.js（V11.13）—— 主动回忆测验
 *
 * 学习科学里最硬的结论之一：主动检索（把答案从脑子里"拽"出来）的效果，
 * 远强于被动再认（看着单词点"记得"）。此前单词本只有后者，本模块补上前者。
 *
 * 两种题型：
 *   choice  英 → 中：给单词，4 个释义选一个（干扰项取自同一词表内的其它词）
 *   spell   中 → 英：给释义，手动拼写单词
 *
 * 与 SM-2 打通：
 *   答对 -> markWordReviewed(word, 'good')，间隔放大
 *   答错 -> markWordReviewed(word, 'forgot')，熟练度归零、明天重来
 *
 * 用法与项目其它模块一致：window.createQuizModule(ctx) 返回暴露给模板的方法。
 */
window.createQuizModule = function(ctx) {
    var vocabWords = ctx.vocabWords;
    var vocabDecks = ctx.vocabDecks;
    var activeDeckId = ctx.activeDeckId;
    var quizActive = ctx.quizActive;
    var quizMode = ctx.quizMode;          // choice / spell
    var quizQuestions = ctx.quizQuestions;
    var quizIndex = ctx.quizIndex;
    var quizInput = ctx.quizInput;
    var quizPicked = ctx.quizPicked;      // 选择题当前选中的选项下标
    var quizAnswered = ctx.quizAnswered;  // 当前题是否已作答
    var quizLastCorrect = ctx.quizLastCorrect;
    var quizResults = ctx.quizResults;    // [{word, correct, mode}]
    var quizFinished = ctx.quizFinished;
    var quizStartedAt = ctx.quizStartedAt;

    var MAX_QUESTIONS = 20;

    // 取出参与测验的单词：优先今日待复习，其次今日新词，最后随机补
    var pickWords = function() {
        var today = getTodayStr();
        var deckId = activeDeckId ? activeDeckId.value : '';
        var keys = Object.keys(vocabWords.value);
        var due = [], fresh = [], rest = [];
        for (var i = 0; i < keys.length; i++) {
            var w = vocabWords.value[keys[i]];
            if (!w) continue;
            if (deckId && w.deckId !== deckId) continue;
            if (w.mastered) continue;
            if (w.reviewCount > 0 && !w.mastered && w.nextReviewDate && w.nextReviewDate <= today) due.push(w);
            else if (w.reviewCount === 0 && w.addedDate <= today) fresh.push(w);
            else rest.push(w);
        }
        var shuffle = function(arr) {
            for (var i = arr.length - 1; i > 0; i--) {
                var j = Math.floor(Math.random() * (i + 1));
                var t = arr[i]; arr[i] = arr[j]; arr[j] = t;
            }
            return arr;
        };
        shuffle(due); shuffle(fresh); shuffle(rest);
        return due.concat(fresh, rest).slice(0, MAX_QUESTIONS);
    };

    // 干扰项：从同词表其它词里取释义
    var makeDistractors = function(right, pool) {
        var out = [];
        var tries = 0;
        while (out.length < 3 && tries < 200) {
            tries++;
            var w = pool[Math.floor(Math.random() * pool.length)];
            if (!w || !w.meaning) continue;
            if (w.word === right.word) continue;
            if (w.meaning === right.meaning) continue;
            if (out.indexOf(w.meaning) >= 0) continue;
            out.push(w.meaning);
        }
        // 干扰项不够时用占位，保证题目结构完整
        while (out.length < 3) {
            out.push('（干扰项 ' + (out.length + 1) + '）');
        }
        return out;
    };

    var buildQuestions = function() {
        var words = pickWords();
        var pool = [];
        var deckId = activeDeckId ? activeDeckId.value : '';
        var keys = Object.keys(vocabWords.value);
        for (var i = 0; i < keys.length; i++) {
            var w = vocabWords.value[keys[i]];
            if (!w) continue;
            if (deckId && w.deckId !== deckId) continue;
            if (w.meaning) pool.push(w);
        }
        var qs = [];
        for (var k = 0; k < words.length; k++) {
            var target = words[k];
            var mode = quizMode.value === 'spell' ? 'spell' : 'choice';
            var q = {
                word: target.word,
                meaning: target.meaning || '（无释义）',
                phonetic: target.phonetic || '',
                mode: mode
            };
            if (mode === 'choice') {
                var opts = makeDistractors(target, pool);
                opts.push(target.meaning || '（无释义）');
                // 打乱选项顺序
                for (var m = opts.length - 1; m > 0; m--) {
                    var j = Math.floor(Math.random() * (m + 1));
                    var t = opts[m]; opts[m] = opts[j]; opts[j] = t;
                }
                q.options = opts;
                q.answer = target.meaning || '（无释义）';
            } else {
                q.answer = target.word;
            }
            qs.push(q);
        }
        return qs;
    };

    var startQuiz = function(mode) {
        quizMode.value = mode || 'choice';
        quizQuestions.value = buildQuestions();
        quizIndex.value = 0;
        quizInput.value = '';
        quizPicked.value = -1;
        quizAnswered.value = false;
        quizResults.value = [];
        quizFinished.value = false;
        quizActive.value = quizQuestions.value.length > 0;
        quizStartedAt.value = Date.now();
        if (quizQuestions.value.length === 0) {
            quizActive.value = true;   // 仍进入页面，显示空提示
        }
        return quizQuestions.value.length;
    };

    var currentQuestion = function() {
        if (!quizQuestions.value.length) return null;
        return quizQuestions.value[quizIndex.value] || null;
    };

    // 提交答案：记录对错，并把结果反馈给 SM-2
    var submitAnswer = function(answer) {
        var q = currentQuestion();
        if (!q || quizAnswered.value) return null;
        var correct = false;
        if (q.mode === 'choice') {
            correct = (answer === q.answer);
        } else {
            correct = String(answer || '').trim().toLowerCase() === String(q.answer).toLowerCase();
        }
        quizAnswered.value = true;
        quizLastCorrect.value = correct;
        quizResults.value = quizResults.value.concat([{ word: q.word, correct: correct, mode: q.mode }]);
        if (ctx.markWordReviewed) {
            ctx.markWordReviewed(q.word, correct ? 'good' : 'forgot');
        }
        return correct;
    };

    var nextQuestion = function() {
        if (quizIndex.value + 1 < quizQuestions.value.length) {
            quizIndex.value++;
            quizInput.value = '';
            quizPicked.value = -1;
            quizAnswered.value = false;
            return true;
        }
        quizFinished.value = true;
        return false;
    };

    var quitQuiz = function() {
        quizActive.value = false;
        quizFinished.value = false;
        quizQuestions.value = [];
        quizIndex.value = 0;
    };

    var getQuizStats = function() {
        var total = quizResults.value.length;
        var correct = 0;
        for (var i = 0; i < total; i++) if (quizResults.value[i].correct) correct++;
        var seconds = quizStartedAt.value ? Math.round((Date.now() - quizStartedAt.value) / 1000) : 0;
        var wrong = [];
        for (var j = 0; j < total; j++) {
            if (!quizResults.value[j].correct) wrong.push(quizResults.value[j].word);
        }
        return {
            total: total,
            correct: correct,
            wrong: wrong,
            accuracy: total > 0 ? Math.round(correct / total * 100) : 0,
            seconds: seconds
        };
    };

    return {
        startQuiz: startQuiz,
        currentQuestion: currentQuestion,
        submitAnswer: submitAnswer,
        nextQuestion: nextQuestion,
        quitQuiz: quitQuiz,
        getQuizStats: getQuizStats
    };
};
