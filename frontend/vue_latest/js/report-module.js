/**
 * report-module.js（V11.14）—— 学习报告
 *
 * 背单词最难的是"不知道自己学得怎么样"。本模块把已有的学习数据
 * （history 记录 + SM-2 的 ef/interval）汇总成能指导行动的反馈：
 *
 * - 总览：总词数 / 已掌握 / 学习中 / 今日待复习
 * - 近 7 天趋势：每天复习量与正确率
 * - 难词 TOP10：ef 越低越难，结合答错次数排序，可直接点回查单词
 * - 记忆强度分布：按当前间隔分档，看有多少词还处在"随时会忘"的阶段
 * - 词表预测：按当前每天配额，预计哪天能过完，跟计划目标日对比
 *
 * 用法与项目其它模块一致：window.createReportModule(ctx)
 */
window.createReportModule = function(ctx) {
    var vocabWords = ctx.vocabWords;
    var vocabDecks = ctx.vocabDecks;
    var activeDeckId = ctx.activeDeckId;
    var vocabSettings = ctx.vocabSettings;

    // 取当前范围（词表内 / 全部）的单词
    var scopedWords = function() {
        var deckId = activeDeckId ? activeDeckId.value : '';
        var keys = Object.keys(vocabWords.value);
        var out = [];
        for (var i = 0; i < keys.length; i++) {
            var w = vocabWords.value[keys[i]];
            if (!w) continue;
            if (deckId && w.deckId !== deckId) continue;
            out.push(w);
        }
        return out;
    };

    // 记忆强度：按当前间隔分档（间隔越长 = 记得越牢）
    var strengthOf = function(w) {
        var iv = w.interval || 0;
        if (w.mastered) return 100;
        if (iv <= 0) return 0;
        if (iv <= 2) return 20;
        if (iv <= 6) return 40;
        if (iv <= 20) return 60;
        if (iv <= 59) return 80;
        return 100;
    };

    var buildStudyReport = function() {
        var today = getTodayStr();
        var words = scopedWords();

        // ---- 总览 ----
        var total = words.length;
        var mastered = 0, learning = 0, due = 0, fresh = 0;
        for (var i = 0; i < words.length; i++) {
            var w = words[i];
            if (w.mastered) mastered++;
            else if (w.reviewCount > 0) learning++;
            else fresh++;
            if (!w.mastered && w.reviewCount > 0 && w.nextReviewDate && w.nextReviewDate <= today) due++;
        }

        // ---- 近 7 天趋势 ----
        var trend = [];
        for (var d = 6; d >= 0; d--) {
            var day = addDays(today, -d);
            var reviews = 0, good = 0, hard = 0, forgot = 0;
            for (var k = 0; k < words.length; k++) {
                var hist = words[k].history || [];
                for (var h = 0; h < hist.length; h++) {
                    if (hist[h].date !== day) continue;
                    reviews++;
                    if (hist[h].quality === 'good') good++;
                    else if (hist[h].quality === 'hard') hard++;
                    else forgot++;
                }
            }
            trend.push({
                date: day,
                label: day.slice(5),          // MM-DD
                reviews: reviews,
                good: good,
                hard: hard,
                forgot: forgot,
                accuracy: reviews > 0 ? Math.round(good / reviews * 100) : 0
            });
        }
        var maxReviews = 0;
        for (var t = 0; t < trend.length; t++) if (trend[t].reviews > maxReviews) maxReviews = trend[t].reviews;

        // ---- 难词 TOP10：ef 升序（越难越靠前），答错次数降序 ----
        var hardWords = [];
        for (var m = 0; m < words.length; m++) {
            var wm = words[m];
            var wrongCount = 0;
            var hist2 = wm.history || [];
            for (var h2 = 0; h2 < hist2.length; h2++) if (hist2[h2].quality === 'forgot') wrongCount++;
            if (wm.mastered) continue;
            if ((wm.reviewCount || 0) === 0 && wrongCount === 0) continue;   // 还没学过的词不算难词
            hardWords.push({
                word: wm.word,
                meaning: wm.meaning || '',
                ef: typeof wm.ef === 'number' ? Math.round(wm.ef * 100) / 100 : 2.5,
                interval: wm.interval || 0,
                reviewCount: wm.reviewCount || 0,
                wrongCount: wrongCount,
                strength: strengthOf(wm)
            });
        }
        hardWords.sort(function(a, b) {
            if (b.wrongCount !== a.wrongCount) return b.wrongCount - a.wrongCount;
            return a.ef - b.ef;
        });
        hardWords = hardWords.slice(0, 10);

        // ---- 记忆强度分布 ----
        var buckets = [
            { key: 's0', label: '未开始', min: 0, max: 0 },
            { key: 's20', label: '很脆弱', min: 1, max: 20 },
            { key: 's40', label: '初步记住', min: 21, max: 40 },
            { key: 's60', label: '较稳固', min: 41, max: 60 },
            { key: 's80', label: '牢固', min: 61, max: 80 },
            { key: 's100', label: '已掌握', min: 81, max: 100 }
        ];
        var dist = [];
        for (var b = 0; b < buckets.length; b++) {
            var cnt = 0;
            for (var w2 = 0; w2 < words.length; w2++) {
                var s = strengthOf(words[w2]);
                if (s >= buckets[b].min && s <= buckets[b].max) cnt++;
            }
            dist.push({
                key: buckets[b].key,
                label: buckets[b].label,
                count: cnt,
                percent: total > 0 ? Math.round(cnt / total * 100) : 0
            });
        }

        // ---- 词表预测 ----
        var forecast = [];
        var deckIds = Object.keys(vocabDecks.value);
        for (var di = 0; di < deckIds.length; di++) {
            var deck = vocabDecks.value[deckIds[di]];
            if (activeDeckId && activeDeckId.value && deck.id !== activeDeckId.value) continue;
            var remain = 0;
            for (var wi = 0; wi < words.length; wi++) {
                if (words[wi].deckId === deck.id && !words[wi].mastered) remain++;
            }
            var perDay = deck.wordsPerDay || Math.max(1, Math.ceil((deck.total || 0) / (deck.planDays || 30)));
            var needDays = remain > 0 ? Math.ceil(remain / perDay) : 0;
            var projected = needDays > 0 ? addDays(today, needDays) : today;
            var planLeft = 0;
            if (deck.targetDate) {
                // 粗略计算距目标日还有几天
                var a = new Date(today + 'T00:00:00');
                var bb = new Date(deck.targetDate + 'T00:00:00');
                planLeft = Math.round((bb - a) / 86400000);
            }
            forecast.push({
                id: deck.id,
                name: deck.name,
                total: deck.total || 0,
                remain: remain,
                perDay: perDay,
                needDays: needDays,
                projected: projected,
                targetDate: deck.targetDate || '',
                planLeft: planLeft,
                behind: planLeft >= 0 && needDays > planLeft,
                aheadDays: planLeft >= 0 ? planLeft - needDays : 0
            });
        }

        return {
            overview: {
                total: total,
                mastered: mastered,
                learning: learning,
                fresh: fresh,
                due: due,
                masteredPercent: total > 0 ? Math.round(mastered / total * 100) : 0,
                streak: vocabSettings.value.streak || 0,
                totalReviews: vocabSettings.value.totalReviews || 0
            },
            trend: trend,
            maxReviews: maxReviews,
            hardWords: hardWords,
            distribution: dist,
            forecast: forecast,
            scope: (activeDeckId && activeDeckId.value && vocabDecks.value[activeDeckId.value])
                ? vocabDecks.value[activeDeckId.value].name : '全部单词'
        };
    };

    // V11.128：模板里调了 **15 次**，而它是本应用最重的汇总函数：
    // 近 7 天趋势是 7 次全词表扫描（内层还要再扫一遍每个词的 history），
    // 加上难词统计、分布、词表预测，单次就要十几次 N 级遍历。
    // 本应用是**单根组件** —— 任何一处 ref 变化（连在聊天框里打个字）都会让整棵树重渲染，
    // 于是每次击键都要把这些重算 15 遍。改 computed 后只在依赖变化时算一次。
    // 返回值是纯展示数据、模板只读，缓存同一份对象没有副作用。
    var studyReportComputed = Vue.computed(function () {
        todayRef.value;          // 只建立依赖：跨天时 ticker 改它 → 本 computed 失效
        return buildStudyReport();
    });
    var getStudyReport = function() { return studyReportComputed.value; };

    return {
        getStudyReport: getStudyReport,
        strengthOf: strengthOf
    };
};
