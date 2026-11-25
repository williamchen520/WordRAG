/**
 * plan-module.js（V11.22）—— 每日学习计划（T4 盘点 ④）
 *
 * 定位：把「每天该学什么」排成一张能照着做的清单。
 *
 * 之前单词本里什么都有，唯独缺"今天"：今日新词、今日复习各是一个标签页，
 * 但没人把两边合起来说「今天一共就这些，已完成多少、还剩多少、逾期了几个」；
 * 计划天数（Deck 的 planDays）只在导入时定过一次，之后既看不到也改不了。
 * 本模块补上这一页。
 *
 * 计划模型（与 vocab-module-v2 共用同一套口径，不另起一套）：
 *   范围          = 当前词表（未选词表则是「全部单词」）
 *   每日新词数     = Deck.wordsPerDay（未选词表则 vocabSettings.wordsPerDay）—— 唯一可改的旋钮
 *   今日新词目标   = min(每日新词数, 今天开始时的待学新词数)
 *   今日新词已完成 = 今天首次复习过的词数（history[0].date === today）
 *   今日新词待完成 = getTodayNewWords().length
 *   ★ 恒等式：目标 = 已完成 + 待完成（getTodayNewWords 已扣减今日已学，V11.22 修正）
 *   今日复习目标   = getTodayReviewWords().length + 今天已复习的旧词数
 *   逾期           = nextReviewDate < today 的待复习词（积压越久越该先清）
 *
 * 本页**不调 AI**：建议全部是规则算出来的事实（逾期几个、是否落后于目标日、
 * 今日新词学完没有）。要 AI 出主意是另一件事，见 ai-advice-module.js（V11.21），
 * 两者不重复。
 *
 * 同样**不编造数字**：不做「预计需要 X 分钟」这类估算 —— 秒数/速度没有真实
 * 依据，写上去就是假数字。页面上出现的每个数都能在两处以上对上。
 *
 * 用法与项目其它模块一致：window.createPlanModule(ctx)
 */
window.createPlanModule = function (ctx) {
    var vocabDecks = ctx.vocabDecks;
    var vocabSettings = ctx.vocabSettings;
    var activeDeckId = ctx.activeDeckId;

    var planFormDailyNew = ctx.planFormDailyNew;   // 输入框绑定的值（字符串或数字）
    var planMsg = ctx.planMsg;                     // 保存成功提示
    var planErr = ctx.planErr;                     // 保存失败原因

    var MIN_DAILY = 1;        // 每天最少 1 个（0 会让计划失去意义，要停就删词表）
    var MAX_DAILY = 200;      // 上限，防手抖输入 9999
    var DEFAULT_PLAN_DAYS = 30;  // 「恢复默认」用的天数，与建词表时的默认一致

    // ---------------------------------------------------------------- 基础
    var currentDeck = function () {
        var id = activeDeckId ? activeDeckId.value : '';
        if (!id) return null;
        return (vocabDecks.value && vocabDecks.value[id]) || null;
    };

    // 范围内所有词（与 report-module 的 scopedWords 同一口径）
    var scopeWords = function () {
        var deckId = activeDeckId ? activeDeckId.value : '';
        var all = ctx.vocabWords.value;
        var keys = Object.keys(all);
        var out = [];
        for (var i = 0; i < keys.length; i++) {
            var w = all[keys[i]];
            if (!w) continue;
            if (deckId && w.deckId !== deckId) continue;
            out.push(w);
        }
        return out;
    };

    // 每天新词数：取自当前词表，未选词表时用全局档位（与 getDailyQuota 一致）
    var dailyNewOf = function (deck) {
        if (deck && deck.wordsPerDay) return deck.wordsPerDay;
        var s = vocabSettings.value || {};
        return s.wordsPerDay || 30;
    };

    var daysBetween = function (from, to) {
        if (!from || !to) return 0;
        var a = new Date(from + 'T00:00:00');
        var b = new Date(to + 'T00:00:00');
        return Math.round((b - a) / 86400000);
    };

    // ---------------------------------------------------------------- 取数
    // 一次算出整页要用的东西。getStudyPlan / getDailyPlan 都从这里取，
    // 保证「计划设置区」和「今日任务区」看到的是同一组数字。
    var buildPlan = function () {
        var today = getTodayStr();
        var deck = currentDeck();
        var words = scopeWords();

        var total = words.length;
        var learned = 0, mastered = 0, freshRemain = 0;
        for (var i = 0; i < words.length; i++) {
            var w = words[i];
            if (w.reviewCount > 0) learned++;
            if (w.mastered) mastered++;
            if (w.reviewCount === 0 && w.addedDate <= today) freshRemain++;
        }

        // ---- 计划设置 ----
        var dailyNew = dailyNewOf(deck);
        var planDays = deck ? (deck.planDays || 0) : 0;
        var targetDate = deck ? (deck.targetDate || '') : '';
        if (deck && !planDays && dailyNew > 0) {
            planDays = Math.max(1, Math.ceil(total / dailyNew));   // 老数据兜底
        }

        // ---- 今日任务 ----
        var newDone = ctx.countNewLearnedToday ? ctx.countNewLearnedToday() : 0;
        var reviewDone = ctx.countReviewedToday ? ctx.countReviewedToday() : 0;
        var newList = ctx.getTodayNewWords();
        var reviewList = ctx.getTodayReviewWords();
        // 目标 = 今天开始时的量（已完成 + 待完成），所以学完一批后目标不会跟着缩水
        var newTarget = Math.min(dailyNew, freshRemain + newDone);
        if (newTarget < newDone) newTarget = newDone;      // 超额学完了也要如实显示

        var overdueCount = 0, maxOverdueDays = 0;
        var reviewRows = [];
        for (var r = 0; r < reviewList.length; r++) {
            var rw = reviewList[r];
            var od = rw.nextReviewDate ? daysBetween(rw.nextReviewDate, today) : 0;
            if (od < 0) od = 0;
            if (od > 0) {
                overdueCount++;
                if (od > maxOverdueDays) maxOverdueDays = od;
            }
            reviewRows.push({
                word: rw.word,
                meaning: rw.meaning || '',
                nextReviewDate: rw.nextReviewDate || '',
                overdueDays: od,
                ef: typeof rw.ef === 'number' ? rw.ef : 2.5
            });
        }
        // 逾期越久越靠前（同一批复习里先清压得最久的）
        reviewRows.sort(function (a, b) {
            if (b.overdueDays !== a.overdueDays) return b.overdueDays - a.overdueDays;
            return (a.nextReviewDate || '').localeCompare(b.nextReviewDate || '');
        });

        var newRows = [];
        for (var n = 0; n < newList.length; n++) {
            newRows.push({
                word: newList[n].word,
                meaning: newList[n].meaning || '',
                phonetic: newList[n].phonetic || ''
            });
        }

        // ---- 进度与预测 ----
        // 只预测「学完第一遍」（freshRemain -> 0）：复习什么时候结束无法承诺
        var estDays = (dailyNew > 0 && freshRemain > 0) ? Math.ceil(freshRemain / dailyNew) : 0;
        var estDate = estDays > 0 ? addDays(today, estDays) : today;
        var targetLeftDays = targetDate ? daysBetween(today, targetDate) : 0;
        var behindDays = 0, onTrack = true;
        if (targetDate) {
            behindDays = daysBetween(targetDate, estDate);   // >0 表示比目标日晚
            onTrack = behindDays <= 0;
        }
        // 要赶上目标日，每天得学几个
        var suggestDailyNew = 0;
        if (targetDate && freshRemain > 0 && behindDays > 0) {
            suggestDailyNew = Math.max(1, Math.ceil(freshRemain / Math.max(1, targetLeftDays)));
        }

        var masteredPercent = total > 0 ? Math.round(mastered / total * 100) : 0;
        var learnedPercent = total > 0 ? Math.round(learned / total * 100) : 0;

        // ---- 建议（纯规则，只讲有据可依的事实）----
        var tips = [];
        if (total === 0) {
            // 空的时候什么都不建议 —— 没有数据可依据（同 V11.21 的规矩）
        } else {
            if (overdueCount > 0) {
                tips.push({ level: 'warn', text: '有 ' + overdueCount + ' 个词已经逾期，最久的一个拖了 ' +
                    maxOverdueDays + ' 天。间隔重复里逾期越久忘得越干净，建议今天先清逾期、再学新词。' });
            }
            var last = vocabSettings.value ? vocabSettings.value.lastStudyDate : null;
            if (!last && !(vocabSettings.value && vocabSettings.value.totalReviews > 0)) {
                tips.push({ level: 'info', text: '还没有任何学习记录。从今天这批新词开始，' +
                    '按计划走、每天来一次，比攒到周末一口气背要省力得多。' });
            } else if (last) {
                var gap = daysBetween(last, today);
                if (gap >= 2) {
                    tips.push({ level: 'warn', text: '已经 ' + gap + ' 天没有学习记录了（上次 ' + last +
                        '）。先别急着补新词，把逾期的复习清一遍，记忆链才接得回去。' });
                }
            }
            if (newRows.length > 0) {
                tips.push({ level: 'info', text: '今天还有 ' + newRows.length + ' 个新词没开始学（今日目标 ' +
                    newTarget + ' 个，已学 ' + newDone + ' 个）。' });
            } else if (freshRemain > 0) {
                tips.push({ level: 'good', text: '今日 ' + newTarget + ' 个新词已经学完，' +
                    '这个词表还剩 ' + freshRemain + ' 个词没开始。' });
            } else {
                tips.push({ level: 'good', text: '这个词表里的词已经全部开始学习了，接下来主要是复习和巩固。' });
            }
            if (targetDate) {
                if (behindDays > 0) {
                    tips.push({ level: 'warn', text: '按每天 ' + dailyNew + ' 个的节奏，预计 ' + estDate +
                        ' 才学完一遍，比计划目标 ' + targetDate + ' 晚 ' + behindDays + ' 天。' +
                        '把每天新词提到 ' + suggestDailyNew + ' 个就能赶上。' });
                } else if (freshRemain > 0) {
                    tips.push({ level: 'good', text: '按每天 ' + dailyNew + ' 个的节奏，预计 ' + estDate +
                        ' 学完一遍，比计划目标 ' + targetDate + ' 早 ' + Math.abs(behindDays) + ' 天。' });
                } else {
                    tips.push({ level: 'good', text: '计划目标 ' + targetDate + '：这个词表的新词已经全部开始学习了。' });
                }
            }
            if (total > 0 && masteredPercent >= 80) {
                tips.push({ level: 'good', text: '掌握率已经到 ' + masteredPercent + '%（' + mastered + '/' + total +
                    '），剩下的多是难词，把每天的复习做扎实比加新词更值。' });
            }
        }

        return {
            scope: deck ? deck.name : '全部单词',
            deckId: deck ? deck.id : '',
            hasDeck: !!deck,
            total: total,
            learned: learned,
            mastered: mastered,
            freshRemain: freshRemain,
            learnedPercent: learnedPercent,
            masteredPercent: masteredPercent,
            plan: {
                dailyNew: dailyNew,
                planDays: planDays,
                targetDate: targetDate,
                defaultDailyNew: Math.max(1, Math.ceil(total / DEFAULT_PLAN_DAYS)) || 1
            },
            today: {
                date: today,
                newTarget: newTarget,
                newDone: newDone,
                newList: newRows,
                reviewTarget: reviewList.length + reviewDone,
                reviewDone: reviewDone,
                reviewList: reviewRows,
                overdueCount: overdueCount,
                maxOverdueDays: maxOverdueDays,
                load: newRows.length + reviewRows.length
            },
            progress: {
                estDays: estDays,
                estDate: estDate,
                targetLeftDays: targetLeftDays,
                onTrack: onTrack,
                behindDays: behindDays > 0 ? behindDays : 0,
                aheadDays: behindDays < 0 ? -behindDays : 0,
                suggestDailyNew: suggestDailyNew
            },
            tips: tips,
            empty: total === 0
        };
    };

    // 计划设置视图（页面顶部那一段）
    var getStudyPlan = function () {
        var p = buildPlan();
        return {
            scope: p.scope,
            hasDeck: p.hasDeck,
            deckId: p.deckId,
            total: p.total,
            learned: p.learned,
            freshRemain: p.freshRemain,
            dailyNew: p.plan.dailyNew,
            planDays: p.plan.planDays,
            targetDate: p.plan.targetDate,
            defaultDailyNew: p.plan.defaultDailyNew,
            estDays: p.progress.estDays,
            estDate: p.progress.estDate,
            targetLeftDays: p.progress.targetLeftDays,
            onTrack: p.progress.onTrack,
            behindDays: p.progress.behindDays,
            aheadDays: p.progress.aheadDays,
            suggestDailyNew: p.progress.suggestDailyNew
        };
    };

    // 今日任务视图（页面下半段）
    // V11.128：模板里调了 **35 次**。buildPlan 每次都把整个词表扫一遍、并按需新建
    // 对象和数组；而本应用是**单根组件** —— 任何一处 ref 变化（连在聊天框里打个字）
    // 都会让整棵树重渲染，于是每次击键都要跑 35 × N 次迭代（2000 词 ≈ 7 万次）。
    // 改成 computed 后只在依赖变化时算一次；**调用点一个字都不用改**，
    // 模板里仍写 getDailyPlan()。
    var dailyPlanComputed = Vue.computed(function () {
        todayRef.value;          // 只建立依赖：跨天时 ticker 改它 → 本 computed 失效
        return buildPlan();
    });
    var getDailyPlan = function () { return dailyPlanComputed.value; };

    // ---------------------------------------------------------------- 保存
    // 把输入框的值同步成当前计划的真实值。
    // 切换词表后必须调一次，否则输入框里会留着上一个词表的数字。
    var syncPlanForm = function () {
        var p = buildPlan();
        planFormDailyNew.value = p.plan.dailyNew;
        planMsg.value = '';
        planErr.value = '';
    };

    var parseDailyNew = function (raw) {
        var s = String(raw == null ? '' : raw).trim();
        if (!s) return NaN;
        if (!/^\d+$/.test(s)) return NaN;      // 只收正整数，小数/负号/科学计数一律拒
        return parseInt(s, 10);
    };

    // 保存计划。patch.dailyNew 省略时读输入框。
    var saveStudyPlan = function (patch) {
        patch = patch || {};
        planMsg.value = '';
        planErr.value = '';

        var raw = patch.dailyNew != null ? patch.dailyNew : planFormDailyNew.value;
        var n = parseDailyNew(raw);
        if (!(n >= MIN_DAILY && n <= MAX_DAILY)) {
            // 把用户实际填的内容带出来，但别把 NaN 这种内部值暴露到界面上
            var shown = (raw == null || String(raw).trim() === '' || String(raw) === 'NaN') ? '空' : String(raw).trim();
            planErr.value = '每天新词数要填 ' + MIN_DAILY + ' ~ ' + MAX_DAILY +
                ' 之间的整数（现在填的是「' + shown + '」）';
            return false;
        }

        var deck = currentDeck();
        if (!deck) {
            // 「全部单词」范围：只有每天新词数有意义 —— 它不是一个有起止的词表，
            // 所以没有「计划天数 / 目标日」可言，页面会明说这一点。
            vocabSettings.value.wordsPerDay = n;
            ctx.saveVocab();
            syncPlanForm();
            planMsg.value = '已保存：全部单词范围每天新学 ' + n + ' 个新词';
            return true;
        }

        var total = scopeWords().length;
        deck.wordsPerDay = n;
        deck.planDays = Math.max(1, Math.ceil(total / n));      // 天数由每日量反推
        deck.targetDate = addDays(deck.createdAt || getTodayStr(), deck.planDays);
        ctx.saveVocab();
        syncPlanForm();
        planMsg.value = '已保存：每天新学 ' + n + ' 个，词表「' + deck.name + '」约 ' +
            deck.planDays + ' 天过完一遍（目标日 ' + deck.targetDate + '）';
        return true;
    };

    // 「按目标日调整」：把每天新词数改成能赶上原目标日的值
    var applyTargetDailyNew = function () {
        var p = buildPlan();
        if (!p.plan.targetDate) {
            planErr.value = '当前词表没有计划目标日，先在导入时设过计划天数才有';
            return false;
        }
        if (p.freshRemain === 0) {
            planErr.value = '这个词表的词已经全部开始学习了，不需要再调每日新词数';
            return false;
        }
        var n = p.progress.suggestDailyNew;
        if (!n) {
            // 节奏没落后（或没有可学的词）时按钮本不该出现；直接调也要给个说法，
            // 不能默默落回「默认值」把计划改小。
            planErr.value = '按当前节奏并没有落后于目标日 ' + p.plan.targetDate + '，不需要调整';
            return false;
        }
        var target = p.plan.targetDate;
        planFormDailyNew.value = n;
        var okSave = saveStudyPlan({ dailyNew: n });
        if (okSave) planMsg.value = '已按目标日 ' + target + ' 调整为每天 ' + n + ' 个新词';
        return okSave;
    };

    // 「恢复默认」：按 30 天过完当前词表
    var resetStudyPlan = function () {
        var p = buildPlan();
        var n = Math.max(1, Math.ceil(p.total / DEFAULT_PLAN_DAYS)) || 1;
        planFormDailyNew.value = n;
        return saveStudyPlan({ dailyNew: n });
    };

    return {
        // 页面用
        getStudyPlan: getStudyPlan,
        getDailyPlan: getDailyPlan,
        saveStudyPlan: saveStudyPlan,
        applyTargetDailyNew: applyTargetDailyNew,
        resetStudyPlan: resetStudyPlan,
        syncPlanForm: syncPlanForm
    };
};
