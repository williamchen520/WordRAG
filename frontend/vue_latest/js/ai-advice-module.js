/**
 * ai-advice-module.js（V11.21）—— AI 学习建议 / 记忆提示 / 错词分析（T4 盘点 ⑤）
 *
 * 定位：把「学习数据」翻译成「下一步该干什么」。
 * 此前闭环缺最后一环：报告能告诉你"有哪些难词"，测验能告诉你"错了哪些"，
 * 但没人告诉你"所以呢"。本模块补这一环 —— 把 V11.14 报告与 V11.13 测验的
 * 数据整理成 prompt，交给后端现成的 /api/ask，结果直接渲染回来。
 *
 * ⚠️ 旧版这三个功能（showStudyAdvice / getAIMemoryTip / showWrongAnalysis）**不能照抄**：
 *    它们靠 `w.difficulty === 'hard'` 挑难词，而 V11 的数据结构里**根本没有
 *    difficulty 这个字段**（全仓库 grep 为 0）。照搬的结果是永远报「0 个难词 / 0%」，
 *    数据全部来自 `getStudyReport()`：难词按 ef 升序 + 答错次数降序，错题来自 `quizResults`。
 *    这是"没被测试覆盖的错误 + 无人看的数字 = 静默错误"的又一例。
 *
 * 三件事：
 *   study  学习建议：现状评估 → 问题 → 建议 → 下一阶段目标
 *   wrong  错词分析：错词规律 → 薄弱环节 → 记忆建议 → 强化练习
 *   tip    记忆提示：针对单个词给出 2-3 条记忆法（词根/联想/对比）
 *
 * 失败即失败：AI 未启用 / 单词本为空 / 没有错词 / 后端报错 / 网络异常，
 * 一律把原因写进 *Error 并**不去请求**（前置校验）或**不渲染内容**（后端报错），
 * 绝不用"看起来很正常的空卡片"糊过去。
 *
 * 用法与项目其它模块一致：window.createAIAdviceModule(ctx) 返回暴露给模板的方法。
 */

window.createAIAdviceModule = function (ctx) {
    var adviceOpen = ctx.adviceOpen;
    var adviceKind = ctx.adviceKind;
    var adviceLoading = ctx.adviceLoading;
    var adviceText = ctx.adviceText;
    var adviceError = ctx.adviceError;
    var adviceScope = ctx.adviceScope;
    var advicePrompt = ctx.advicePrompt;
    var tipWord = ctx.tipWord;
    var tipLoading = ctx.tipLoading;
    var tipText = ctx.tipText;
    var tipError = ctx.tipError;

    var ADVICE_MAX_HARD = 20;      // 送给 AI 的难词条数上限（太多反而稀释重点）
    var ADVICE_MAX_WRONG = 30;     // 测验错题上限

    // ---------------------------------------------------------------- 取数
    // 范围名（词表名 / 全部单词），写进 prompt，让 AI 知道自己在分析什么
    var scopeName = function () {
        var deckId = ctx.activeDeckId ? ctx.activeDeckId.value : '';
        if (!deckId) return '全部单词';
        var decks = ctx.vocabDecks ? ctx.vocabDecks.value : {};
        return (decks[deckId] && decks[deckId].name) || '当前词表';
    };

    // 普通对象（非响应式代理），方便直接 JSON 化与单测
    var collectSnapshot = function () {
        var report = ctx.getStudyReport();
        var out = {
            scope: report.scope,
            total: report.overview.total,
            mastered: report.overview.mastered,
            learning: report.overview.learning,
            fresh: report.overview.fresh,
            due: report.overview.due,
            masteredPercent: report.overview.masteredPercent,
            streak: report.overview.streak,
            totalReviews: report.overview.totalReviews,
            hardWords: report.hardWords.slice(0, ADVICE_MAX_HARD),
            hardTotal: report.hardWords.length,
            distribution: report.distribution,
            trend: report.trend,
            forecast: report.forecast
        };
        // 测验错题：只认最近一次测验（quizResults 每次 startQuiz 会清空）
        var wrong = [];
        var results = ctx.quizResults ? ctx.quizResults.value : [];
        for (var i = 0; i < results.length; i++) {
            if (!results[i].correct && wrong.indexOf(results[i].word) < 0) wrong.push(results[i].word);
        }
        out.quizTotal = results.length;
        out.quizWrong = wrong.slice(0, ADVICE_MAX_WRONG);
        out.quizWrongTotal = wrong.length;
        return out;
    };

    // ------------------------------------------------------- prompt 组装（纯函数）
    var lineHard = function (h) {
        var s = '- ' + h.word;
        if (h.meaning) s += '（' + h.meaning + '）';
        s += '｜ef=' + h.ef + '｜间隔 ' + h.interval + ' 天';
        if (h.wrongCount > 0) s += '｜答错 ' + h.wrongCount + ' 次';
        return s;
    };

    var lineTrend = function (t) {
        return t.label + ' 复习 ' + t.reviews + ' 次（正确率 ' + t.accuracy + '%）';
    };

    var buildStudyPrompt = function (s) {
        var lines = [];
        lines.push('我是一个使用英语词汇学习系统的学习者。以下数据由系统按「' + s.scope + '」范围统计，请据此给建议。');
        lines.push('');
        lines.push('【单词本概况】');
        lines.push('- 总词数：' + s.total);
        lines.push('- 已掌握：' + s.mastered + '（掌握率 ' + s.masteredPercent + '%）');
        lines.push('- 学习中：' + s.learning);
        lines.push('- 尚未开始复习：' + s.fresh);
        lines.push('- 今日待复习：' + s.due);
        lines.push('- 连续学习：' + s.streak + ' 天，累计复习 ' + s.totalReviews + ' 次');
        lines.push('');

        lines.push('【近 7 天复习记录】');
        lines.push(s.trend.length ? s.trend.map(lineTrend).join('；') : '（无记录）');
        lines.push('');

        lines.push('【记忆强度分布】');
        lines.push(s.distribution.map(function (d) {
            return d.label + ' ' + d.count + ' 词（' + d.percent + '%）';
        }).join('；'));
        lines.push('');

        lines.push('【当前最难的词】共 ' + s.hardTotal + ' 个，列出前 ' + s.hardWords.length + ' 个：');
        if (s.hardWords.length) {
            for (var i = 0; i < s.hardWords.length; i++) lines.push(lineHard(s.hardWords[i]));
        } else {
            lines.push('（还没有难词——数据不足，请据此说明为什么暂时无法分析难词）');
        }
        lines.push('');

        if (s.forecast.length) {
            lines.push('【词表进度】');
            for (var k = 0; k < s.forecast.length; k++) {
                var f = s.forecast[k];
                var t = '- ' + f.name + '：剩 ' + f.remain + ' 词未掌握，按每天 ' + f.perDay +
                        ' 词需 ' + f.needDays + ' 天，预计 ' + f.projected + ' 完成';
                if (f.targetDate) t += '（计划目标 ' + f.targetDate + (f.behind ? '，已落后' : '') + '）';
                lines.push(t);
            }
            lines.push('');
        }

        lines.push('请严格按下面的结构用中文回答：');
        lines.push('## 一、学习现状评估');
        lines.push('3-5 句：进度是否合理、掌握率处于什么水平、学习节奏要不要调整。');
        lines.push('## 二、存在的问题');
        lines.push('2-4 个具体问题，每个问题都要指出上面的哪几个数字支撑它。');
        lines.push('## 三、个性化学习建议');
        lines.push('5-8 条可操作的建议：每日新词量该加还是该减、复习策略怎么调、难词怎么处理、时间怎么分配、有什么技巧。');
        lines.push('## 四、下一阶段目标');
        lines.push('接下来 1-2 周的具体目标：学多少新词、复习多少旧词、难词突破目标、掌握率目标。');
        lines.push('');
        lines.push('要求：语言通俗易懂；每条建议都要能对应到上面的具体数字，不要泛泛而谈。');
        return lines.join('\n');
    };

    var buildWrongPrompt = function (s) {
        var lines = [];
        lines.push('我是一个英语学习者。以下是我系统里自动挑出来的"记不牢"的单词和测验错题，请帮我找出记忆薄弱的规律。');
        lines.push('');
        lines.push('【统计范围】' + s.scope + '　总词数 ' + s.total + '　已掌握 ' + s.mastered + '　学习中 ' + s.learning);
        lines.push('');
        lines.push('【难词】共 ' + s.hardTotal + ' 个（按 ef 升序、答错次数降序），列出前 ' + s.hardWords.length + ' 个：');
        if (s.hardWords.length) {
            for (var i = 0; i < s.hardWords.length; i++) lines.push(lineHard(s.hardWords[i]));
        } else {
            lines.push('（无）');
        }
        lines.push('');
        lines.push('【最近一次测验错题】共错 ' + s.quizWrongTotal + ' 个 / 共答 ' + s.quizTotal + ' 题：');
        lines.push(s.quizWrong.length ? s.quizWrong.join(', ') : '（最近没有测验记录）');
        lines.push('');
        lines.push('请严格按下面的结构用中文回答：');
        lines.push('## 一、错词规律分析');
        lines.push('这些词有什么共同特点？从词根词缀、拼写相似、语义相近、词长、多音节等角度找，**必须引用上面出现的具体单词**。');
        lines.push('## 二、薄弱环节总结');
        lines.push('3-5 条，每条都要点出支撑它的具体单词。');
        lines.push('## 三、针对性记忆建议');
        lines.push('5-8 条，每条说明"具体怎么做"，不要只说"多复习"。');
        lines.push('## 四、推荐强化练习');
        lines.push('3-5 个针对上述薄弱点的练习方法，说明怎么练、练多久。');
        lines.push('');
        lines.push('要求：中文回答，通俗易懂；不确定的地方直说，不要编造词源。');
        return lines.join('\n');
    };

    var buildMemoryTipPrompt = function (word) {
        return '怎么记忆 "' + word + '" 这个单词？请给出 2-3 种记忆方法，尽量包含：' +
            '① 词根词缀拆解（如果确实有可拆的词根词缀，没有就直说没有，不要编造）；' +
            '② 联想记忆；③ 与形近词/近义词的对比记忆。' +
            '每种方法一两句话，简洁明了，适合快速记忆。用中文回答。';
    };

    // ---------------------------------------------------------------- 请求
    var postAsk = function (question) {
        // V11.128：走 Http，但**保持 `{status, ok, data}` 这个形状** —— 下游靠它分支。
        // 用 jsonStrict：body 解析失败必须 reject，不能静默变成"AI 没回答"。
        return Http.raw('/api/ask', Http.body({ question: question })).then(function (res) {
            return Http.jsonStrict(res).then(function (data) {
                return { status: res.status, ok: !!res.ok, data: data || {} };
            });
        });
    };

    // AI 可用性前置校验：不可用就**不发请求**，直接给出可读原因
    //
    // V11.78：措辞不再假定「本机 Ollama」—— 后端可能是 `--ai off`（用户主动关的）、
    // 本地模型没起、或在线服务没配。这三种的处理办法完全不同，所以只说「没有可用后端」，
    // 把具体原因留给 `/api/ai/status`（设置界面会读它）。
    var aiBlocked = function () {
        if (ctx.aiEnabled && ctx.aiEnabled.value === false) {
            return 'AI 未启用（当前没有可用的后端）：可能是无 AI 模式（--ai off），'
                + '或本地模型 / 在线服务未就绪。详见 AI 状态（/api/ai/status）；'
                + '词典与背单词功能不受影响。';
        }
        return '';
    };

    // V11.78：`answer` 为 null 有两种含义，不许都报成「未收到有效回答」
    var noAnswerReason = function (data) {
        if (data && data.ai && data.ai.enabled === false) {
            if (data.ai.mode === 'off') {
                return '当前是无 AI 模式（后端未启用任何模型）：学习建议 / 错词分析'
                    + '需要大模型生成，暂不提供；错词统计与背单词不受影响。';
            }
            return 'AI 暂不可用：' + (data.ai.reason || '没有可用的模型后端');
        }
        return '未收到有效回答（后端没有返回 answer 字段）';
    };

    // ---------------------------------------------------------------- 学习建议 / 错词分析
    var runAdvice = function (kind) {
        if (adviceLoading.value) return false;      // 防连点重复请求
        var blocked = aiBlocked();
        adviceKind.value = kind;
        adviceOpen.value = true;
        adviceError.value = '';
        adviceText.value = '';
        advicePrompt.value = '';
        adviceScope.value = '';

        if (blocked) { adviceError.value = blocked; return false; }

        var snap;
        try {
            snap = collectSnapshot();
        } catch (e) {
            adviceError.value = '读取学习数据失败：' + e.message;
            return false;
        }
        adviceScope.value = snap.scope;

        // 空数据不给 AI 编故事的空间 —— 直接说清楚缺什么
        if (snap.total === 0) {
            adviceError.value = '单词本还是空的（范围：' + snap.scope + '）。先搜索单词加入，或在「全部单词」里批量导入，再来要建议。';
            return false;
        }
        if (kind === 'wrong' && snap.hardWords.length === 0 && snap.quizWrong.length === 0) {
            adviceError.value = '目前没有难词、也没有测验错题（范围：' + snap.scope + '）。先复习几轮或做一次测验，再来分析。';
            return false;
        }

        var prompt = kind === 'wrong' ? buildWrongPrompt(snap) : buildStudyPrompt(snap);
        advicePrompt.value = prompt;
        adviceLoading.value = true;

        return postAsk(prompt).then(function (r) {
            adviceLoading.value = false;
            if (!r.ok) {
                var d = r.data || {};
                adviceError.value = '后端返回 HTTP ' + r.status + (d.error ? '：' + d.error : '');
                return false;
            }
            if (!r.data.answer) {
                adviceError.value = noAnswerReason(r.data);
                return false;
            }
            adviceText.value = r.data.answer;
            return true;
        }).catch(function (e) {
            adviceLoading.value = false;
            adviceError.value = '请求失败：' + (e && e.message ? e.message : e);
            return false;
        });
    };

    var openStudyAdvice = function () { return runAdvice('study'); };
    var openWrongAnalysis = function () { return runAdvice('wrong'); };
    var rerunAdvice = function () { return runAdvice(adviceKind.value || 'study'); };
    var closeAdvice = function () {
        adviceOpen.value = false;
        adviceText.value = '';
        adviceError.value = '';
        advicePrompt.value = '';
    };

    // ---------------------------------------------------------------- 记忆提示
    var askMemoryTip = function (word) {
        if (tipLoading.value) return false;
        if (!word) { tipError.value = '没有指定要提示的单词'; return false; }
        var blocked = aiBlocked();
        tipWord.value = word;
        tipText.value = '';
        tipError.value = '';
        if (blocked) { tipError.value = blocked; return false; }

        tipLoading.value = true;
        return postAsk(buildMemoryTipPrompt(word)).then(function (r) {
            tipLoading.value = false;
            if (!r.ok) {
                tipError.value = '后端返回 HTTP ' + r.status + (r.data.error ? '：' + r.data.error : '');
                return false;
            }
            if (!r.data.answer) { tipError.value = noAnswerReason(r.data); return false; }
            tipText.value = r.data.answer;
            return true;
        }).catch(function (e) {
            tipLoading.value = false;
            tipError.value = '请求失败：' + (e && e.message ? e.message : e);
            return false;
        });
    };

    var closeMemoryTip = function () {
        tipWord.value = '';
        tipText.value = '';
        tipError.value = '';
        tipLoading.value = false;
    };

    return {
        openStudyAdvice: openStudyAdvice,
        openWrongAnalysis: openWrongAnalysis,
        rerunAdvice: rerunAdvice,
        closeAdvice: closeAdvice,
        askMemoryTip: askMemoryTip,
        closeMemoryTip: closeMemoryTip,
        // 取数与组装（纯函数部分单独暴露，便于无头测试直接断言喂给 AI 的数据）
        collectAdviceSnapshot: collectSnapshot,
        buildStudyPrompt: buildStudyPrompt,
        buildWrongPrompt: buildWrongPrompt,
        buildMemoryTipPrompt: buildMemoryTipPrompt
    };
};
