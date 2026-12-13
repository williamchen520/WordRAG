// @ts-check
/* global readStoreJson, writeStoreJson, storeProblemText */
/**
 * `use-search-session` —— 搜索会话的响应式状态与搜索历史（V11.136）。
 *
 * 从 `app.js` 的 `setup()` 抽出的第一块领域状态：
 *   · 当前搜索词 / loading / error / wordInfo；
 *   · 搜索历史（读坏值时的备份 + 可见提示）；
 *   · 历史增删与 localStorage 持久化。
 *
 * 这里**不包含** `handleSearch()`：它还要调用图谱、翻译、词族等十几个模块，
 * 属于编排层，留在 app.js；本 composable 只保证状态与存储不散落在 setup 里。
 *
 * 用法（index.html 中必须在 utils.js 之后、app.js 之前）：
 *   var searchSession = window.createSearchSession({ addStorageNotice: addStorageNotice });
 */

/** @typedef {{ addStorageNotice?: function(string): void }} SearchSessionOptions */
/** @typedef {{ searchWord: any, loading: any, error: any, wordInfo: any,
 *             searchHistory: any, addToHistory: function(string): void,
 *             clearHistory: function(): void }} SearchSession */

window.createSearchSession = function(options) {
    /** @type {SearchSessionOptions} */
    var opts = options || {};
    var notify = typeof opts.addStorageNotice === 'function'
        ? opts.addStorageNotice
        : function() {};

    var Vue = window.Vue;
    var searchWord = Vue.ref('');
    var loading = Vue.ref(false);
    var error = Vue.ref('');
    var wordInfo = Vue.ref(null);

    // V11.26：裸 JSON.parse 坏一次就是 setup 期抛错 = 整站白屏；
    // 现在走形态守卫：读不出来就当空历史、原文备份、并把故障显示出来。
    var historyRead = readStoreJson('vue_demo_history', 'array', 'vue_demo_history__bak');
    var searchHistory = Vue.ref(historyRead.value);
    notify(storeProblemText([
        { name: '搜索历史', status: historyRead.status, backup: 'vue_demo_history__bak' }
    ]));

    /** @param {string} word */
    var addToHistory = function(word) {
        var idx = searchHistory.value.indexOf(word);
        if (idx > -1) searchHistory.value.splice(idx, 1);
        searchHistory.value.unshift(word);
        if (searchHistory.value.length > 50) searchHistory.value.pop();
        // 搜索历史是缓存：写失败只 warn、不上横幅；单词本 / 学习设置才是用户资产。
        writeStoreJson('vue_demo_history', searchHistory.value);
    };

    var clearHistory = function() {
        searchHistory.value = [];
        try { localStorage.removeItem('vue_demo_history'); } catch (e) { /* 隐私模式 */ }
    };

    return {
        searchWord: searchWord,
        loading: loading,
        error: error,
        wordInfo: wordInfo,
        searchHistory: searchHistory,
        addToHistory: addToHistory,
        clearHistory: clearHistory
    };
};
