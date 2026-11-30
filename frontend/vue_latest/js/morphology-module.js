/**
 * morphology-module.js（V11.7 模块化拆分）
 *
 * 由 app.js 拆分而来。工厂函数接收 ctx（共享上下文），
 * 返回暴露给模板的方法。所有模块在 setup() 末尾统一创建。
 */
window.createMorphologyModule = function(ctx) {
    // V11.135：换词竞态票据（说明见 utils.js）
    var _seq = createSeqTicket();
    var _word = '';

    var morphologyAnalysis = ctx.morphologyAnalysis;
    var morphologyError = ctx.morphologyError;
    var morphologyLoading = ctx.morphologyLoading;
    var morphologySlots = ctx.morphologySlots;
    var morphologyTime = ctx.morphologyTime;
    var searchWord = ctx.searchWord;
    var wordInfo = ctx.wordInfo;

    function resetMorphologyAnalysis() {
        _seq.next();                    // 换词：作废在途请求，迟到的结果不许落盘
        _word = '';
        morphologyAnalysis.value = '';
        morphologySlots.value = [];
        morphologyError.value = '';
        morphologyTime.value = 0;
        morphologyLoading.value = false;
    }

    function loadMorphologyAnalysis() {
        var word = (wordInfo.value && wordInfo.value.word) || searchWord.value.trim();
        if (!word) {
            morphologyError.value = '请先搜索一个单词，再进行构词法分析';
            return;
        }
        var ticket = _seq.next();
        _word = String(word).toLowerCase();
        morphologyLoading.value = true;
        morphologyError.value = '';
        morphologyAnalysis.value = '';

        WordAPI.analyzeMorphology(word)
            .then(function(data) {
                if (_seq.isStale(ticket)) return;
                morphologyAnalysis.value = data.analysis || '';
                morphologySlots.value = data.slots || [];
                morphologyTime.value = data.query_time || 0;
                morphologyLoading.value = false;
            })
            .catch(function(err) {
                if (_seq.isStale(ticket)) return;
                console.error('构词法分析失败', err);
                morphologyError.value = '构词法分析失败：' + err.message;
                morphologyLoading.value = false;
            });
    }

    var morphologyMatchesWord = Vue.computed(function() {
        var current = (wordInfo.value && wordInfo.value.word) || searchWord.value.trim();
        return !_word || String(current || '').toLowerCase() === _word;
    });

    return {
        resetMorphologyAnalysis: resetMorphologyAnalysis,
        loadMorphologyAnalysis: loadMorphologyAnalysis,
        morphologyMatchesWord: morphologyMatchesWord,
    };
};
