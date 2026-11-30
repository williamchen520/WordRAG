/**
 * quiz-module.js（V11.13）—— 主动回忆测验
 *
 * 学习科学里最硬的结论之一：主动检索（把答案从脑子里"拽"出来）的效果，
 * 远强于被动再认（看着单词点"记得"）。此前单词本只有后者，本模块补上前者。
 *
 * 三种题型：
 *   choice  英 → 中：给单词，4 个释义选一个（干扰项取自同一词表内的其它词）
 *   spell   中 → 英：给释义，手动拼写单词
 *   cloze   例句挖空（V11.27）：给一句真实英语例句、挖掉目标词，填回来
 *
 * 与 SM-2 打通：
 *   答对 -> markWordReviewed(word, 'good')，间隔放大
 *   答错 -> markWordReviewed(word, 'forgot')，熟练度归零、明天重来
 *
 * cloze 与前两种有个本质区别：**它要联网取例句**（一个词一次请求）。
 * 所以 startQuiz('cloze') 走的是异步分支 startClozeQuiz()，其余两种仍然是同步的。
 * 「句子 → 能不能出题」的判断不在本模块 —— 那是 cloze-module.js 的纯函数，
 * 本模块只负责选词、状态流转与判卷（同一件事不写两份实现）。
 *
 * 用法与项目其它模块一致：window.createQuizModule(ctx) 返回暴露给模板的方法。
 */
window.createQuizModule = function(ctx) {
    var vocabWords = ctx.vocabWords;
    var vocabDecks = ctx.vocabDecks;
    var activeDeckId = ctx.activeDeckId;
    var quizActive = ctx.quizActive;
    var quizMode = ctx.quizMode;          // choice / spell / cloze
    var quizQuestions = ctx.quizQuestions;
    var quizIndex = ctx.quizIndex;
    var quizInput = ctx.quizInput;
    var quizPicked = ctx.quizPicked;      // 选择题当前选中的选项下标
    var quizAnswered = ctx.quizAnswered;  // 当前题是否已作答
    var quizLastCorrect = ctx.quizLastCorrect;
    var quizResults = ctx.quizResults;    // [{word, correct, mode}]
    var quizFinished = ctx.quizFinished;
    var quizStartedAt = ctx.quizStartedAt;
    // V11.27：挖空题专用状态（cloze 以外不碰）
    var clozeItems = ctx.clozeItems;
    var clozeLoading = ctx.clozeLoading;
    var clozeProgress = ctx.clozeProgress;
    var clozeSkipped = ctx.clozeSkipped;
    var clozeHintUsed = ctx.clozeHintUsed;
    var clozeMsg = ctx.clozeMsg;
    var clozeErr = ctx.clozeErr;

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

    /**
     * V11.27：例句挖空。异步 —— 要先把候选词的例句取回来。
     *
     * 三条不能妥协的规则：
     *   ① 一个词都没有 / 所有词都取不到可用例句时，**必须说清是哪一种原因**，
     *      绝不显示成「测验完成 0/0」—— 那等于把失败伪装成成功。
     *   ② 计时从**第一题真正出现**时开始，不把取例句的网络等待算进「答题用时」。
     *   ③ 取不到例句的词**不占用题量**：宁可比预期少几题，也不出无解的题。
     */
    var startClozeQuiz = function() {
        if (typeof ctx.fetchClozeSentences !== 'function') {
            // 静默降级会让用户看到「点了没反应」，比报错难查十倍
            throw new Error('fetchClozeSentences 不可用：cloze-module.js 未加载或创建顺序不对');
        }
        var words = pickWords();

        quizMode.value = 'cloze';
        quizQuestions.value = [];
        quizIndex.value = 0;
        quizInput.value = '';
        quizPicked.value = -1;
        quizAnswered.value = false;
        quizResults.value = [];
        quizFinished.value = false;
        clozeItems.value = [];
        clozeSkipped.value = [];
        clozeHintUsed.value = false;
        clozeMsg.value = '';
        clozeErr.value = false;
        quizActive.value = true;              // 先进入面板，好显示加载态
        clozeLoading.value = true;
        clozeProgress.value = { done: 0, total: words.length };
        quizStartedAt.value = 0;

        // 没词可查就别发请求了，直接给结论
        if (!words.length) {
            clozeLoading.value = false;
            clozeMsg.value = ctx.clozeEmptyReason({ items: [], skipped: [], failed: [], total: 0 });
            clozeErr.value = true;
            return Promise.resolve(0);
        }

        return ctx.fetchClozeSentences(words, function(done, total) {
            clozeProgress.value = { done: done, total: total };
        }).then(function(res) {
            clozeLoading.value = false;
            clozeItems.value = res.items;
            clozeSkipped.value = res.skipped;

            var qs = [];
            for (var i = 0; i < res.items.length; i++) {
                var it = res.items[i];
                qs.push({
                    word: it.word,
                    meaning: it.meaning || '',
                    phonetic: it.phonetic || '',
                    mode: 'cloze',
                    parts: it.parts,
                    answer: it.answer,
                    hint: it.hint,
                    sentence: it.sentence
                });
            }
            quizQuestions.value = qs;

            if (!qs.length) {
                clozeMsg.value = ctx.clozeEmptyReason(res);
                clozeErr.value = true;
            } else {
                clozeMsg.value = ctx.clozeCoverageText(res);
                clozeErr.value = false;
                quizStartedAt.value = Date.now();   // 计时从第一题出现开始
            }
            return qs.length;
        }).catch(function(e) {
            clozeLoading.value = false;
            clozeMsg.value = '取例句失败：' + ((e && e.message) || e) + '（后端可能没起来，稍后可重试）';
            clozeErr.value = true;
            return 0;
        });
    };

    var startQuiz = function(mode) {
        if (mode === 'cloze') return startClozeQuiz();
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
        } else if (q.mode === 'cloze') {
            // 判卷规则在 cloze-module 一处（大小写、弯引号、句末标点都算对）。
            // 这里不写第二套 —— 否则「界面上算对、统计里算错」迟早出现。
            if (typeof ctx.clozeAnswerMatches !== 'function') {
                throw new Error('clozeAnswerMatches 不可用：cloze-module.js 未加载或创建顺序不对');
            }
            correct = ctx.clozeAnswerMatches(answer, q.answer);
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
            clozeHintUsed.value = false;      // 提示按题算，换题就收起来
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
        clozeLoading.value = false;           // 取例句中途退出时，别让加载态留在界面上
        clozeHintUsed.value = false;
    };

    var quizStatsComputed = Vue.computed(function() {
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
    });
    var getQuizStats = function() { return quizStatsComputed.value; };

    return {
        startQuiz: startQuiz,
        startClozeQuiz: startClozeQuiz,       // V11.27：异步，取完例句才有题
        currentQuestion: currentQuestion,
        submitAnswer: submitAnswer,
        nextQuestion: nextQuestion,
        quitQuiz: quitQuiz,
        getQuizStats: getQuizStats
    };
};
