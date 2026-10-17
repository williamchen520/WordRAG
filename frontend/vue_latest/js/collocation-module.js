/**
 * collocation-module.js（V11.36）—— 搭配网络
 *
 * 「这个词怎么用」是查词典时最想知道、而释义与关系词都答不上的问题。
 * 释义告诉你 take 是「拿」，但不会告诉你 take place / take care / take advantage of；
 * 关系词给的是同义反义，也不给搭配。这一屏补的就是这一块。
 *
 * 数据来自独立小库 `data/collocations.db`（Brown 语料 100 万词符、窗口 ±4、句内），
 * 接口 `/api/word/<w>/collocations`。**门槛全部由后端给**（`stats.window` /
 * `stats.min_count` / `stats.corpus_tokens`），前端不存任何阈值 —— 与 V11.34 的
 * 「词性表只许有一份」、V11.35 的「语域收敛表只许有一份」同一条规矩。
 *
 * 三件事：
 * 1. 左 / 右两侧，各分「实词」与「介词·小品词」两组（后端已按次排好序）；
 * 2. 每条都带 **共现次数** —— 这是用户判断可信度的唯一依据，不许藏；
 * 3. **被隐藏的条目要报数**（`pairs_total - shown`）：覆盖不到就直说，不装作没有。
 *
 * 降级：搭配库是可重建的派生物（`data_processing/build_collocations.py --apply`）。
 * 库没建时后端返回 `available:false`，本模块只提示一句，不报错、不影响别的面板。
 */
window.createCollocationModule = function(ctx) {
    var collocations = ctx.collocations;      // 接口原样响应
    var collocLoading = ctx.collocLoading;
    var collocError = ctx.collocError;
    var collocWord = ctx.collocWord;          // 这份数据属于哪个词（防止旧词数据串台）

    var _picked = function(list) { return Array.isArray(list) ? list : []; };

    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    // 空侧：模板里可以直接 v-for，不用到处写 || []
    var emptySide = function() {
        return { content: [], function: [], content_total: 0, function_total: 0 };
    };

    var loadCollocations = function(word) {
        var w = (word || (ctx.searchWord && ctx.searchWord.value) || '').trim().toLowerCase();
        if (!w) return Promise.resolve(null);
        collocLoading.value = true;
        collocError.value = '';
        return fetch('/api/word/' + encodeURIComponent(w) + '/collocations')
            .then(function(r) { return _json(r); })
            .then(function(d) {
                // 后端的降级不算错：available=false 是「库还没建」
                collocations.value = d || {};
                collocWord.value = w;
                collocLoading.value = false;
                return d;
            })
            .catch(function(e) {
                // 网络/解析失败才是错 —— 静默成「没有搭配」会让用户以为数据就是这样
                collocations.value = {};
                collocWord.value = w;
                collocLoading.value = false;
                collocError.value = '搭配查询失败：' + (e && e.message ? e.message : e);
                return null;
            });
    };

    var resetCollocations = function() {
        collocations.value = {};
        collocWord.value = '';
        collocError.value = '';
        collocLoading.value = false;
    };

    // 当前词的数据是否就是这次查的词（避免上一位用户的残留数据被当成本词的数据）
    var collocMatchesWord = Vue.computed(function() {
        var d = collocations.value || {};
        var w = (ctx.searchWord && ctx.searchWord.value || '').trim().toLowerCase();
        return !!(d.word && w && d.word === w);
    });

    var collocAvailable = Vue.computed(function() {
        var d = collocations.value || {};
        return d.available === true;
    });

    var collocFound = Vue.computed(function() {
        var d = collocations.value || {};
        return d.found === true;
    });

    var collocLeft = Vue.computed(function() {
        var d = collocations.value || {};
        return d.left || emptySide();
    });

    var collocRight = Vue.computed(function() {
        var d = collocations.value || {};
        return d.right || emptySide();
    });

    var collocStats = Vue.computed(function() {
        return (collocations.value && collocations.value.stats) || {
            pairs_total: 0, shown: 0, content_total: 0, function_total: 0,
            dropped_low_pmi: 0, limit: 0, window: 0, min_count: 0,
            corpus: '', corpus_files: 0, corpus_tokens: 0, built_at: ''
        };
    });

    // 后端明确给出的「库没建」/「这个词在语料里没有够门槛的搭配」两种空状态，
    // 提示语必须不一样 —— 前者要做一次构建，后者是这个词的正常情况。
    var collocEmptyReason = Vue.computed(function() {
        var d = collocations.value || {};
        if (!d || !d.word) return '';
        if (d.available === false) return 'db-missing';
        if (d.found === false) return d.reason || 'no-data';
        return '';
    });

    var collocHidden = Vue.computed(function() {
        var s = collocStats.value;
        var n = (s.pairs_total || 0) - (s.shown || 0);
        return n > 0 ? n : 0;
    });

    // 一侧全空（两组都空）时为 true，模板据此隐藏整个方向，不留下空标题
    var collocSideEmpty = function(side) {
        var s = side === 'left' ? collocLeft.value : collocRight.value;
        return _picked(s.content).length === 0 && _picked(s.function).length === 0;
    };

    // 共现次数的可信度说明：1 次不显示（门槛通常是 2），2 次标「弱」
    var collocStrength = function(count) {
        if (count >= 20) return 'strong';
        if (count >= 5) return 'mid';
        return 'weak';
    };

    return {
        loadCollocations: loadCollocations,
        resetCollocations: resetCollocations,
        collocMatchesWord: collocMatchesWord,
        collocAvailable: collocAvailable,
        collocFound: collocFound,
        collocLeft: collocLeft,
        collocRight: collocRight,
        collocStats: collocStats,
        collocEmptyReason: collocEmptyReason,
        collocHidden: collocHidden,
        collocSideEmpty: collocSideEmpty,
        collocStrength: collocStrength,
    };
};
