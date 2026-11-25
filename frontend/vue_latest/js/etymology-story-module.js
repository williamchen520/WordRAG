/**
 * etymology-story-module.js（V11.125）—— AI 词源叙事（三档功能 ⑦）
 *
 * 词条页「🌱 词源」区块里多一个「📖 词源故事」按钮：把词的词源链交给后端
 * （`/api/etymology/story`），后端复用已有的 `etymology_story` 专用 prompt
 * 分支生成一段科普叙事，前端渲染回来。
 *
 * 三条边界：
 *
 * 1. **无 AI ≠ 无数据**。后端 `--ai off` / 后端全挂时 `story_available=false`，
 *    但 `chain`（结构化词源链内容行）照常下发 —— 这是**正常状态**，前端据此
 *    渲染「涉及语言 / PIE 重建形式 / 直接来源」的原始数据视图，**不报错**。
 *    只有「AI 模块导入失败」才是真错误（HTTP 400）。
 * 2. **词源链数据是后端拼好的句子**。`chain` 是内容行数组，前端**不存**
 *    「代码 → 文案」映射（铁律 12/17/19），一行行原样展示；前端只负责
 *    判断「有没有东西可显示」。
 * 3. **换词清空**。词源故事只对当前词有意义，切词时由 app.js 的 reset 链调用
 *    `resetEtymologyStory()` 清掉上一次的叙事。
 */

window.createEtymologyStoryModule = function(ctx) {
    var searchWord = ctx.searchWord;          // 当前搜索词（取词入口）

    var _seq = createSeqTicket();               // V11.127：换词竞态票据（说明见 utils.js）
    var _askedWord = '';                        // 上一次真的发出去的词（用于「同词防连点」）

    var etymologyStory = Vue.ref('');            // AI 叙事文本（有 AI 时）
    var etymologyStoryChain = Vue.ref([]);        // 结构化词源链内容行（后端拼好）
    var etymologyStoryLoading = Vue.ref(false);
    var etymologyStoryError = Vue.ref('');
    var etymologyStoryOpen = Vue.ref(false);      // 故事区块是否展开
    var etymologyStoryAvailable = Vue.ref(false); // story_available（有 AI 叙事）

    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    var askEtymologyStory = function(word) {
        var w = String(word || (searchWord && searchWord.value) || '').trim();
        if (!w) {
            etymologyStoryError.value = '没有指定要讲词源故事的单词';
            return Promise.resolve(false);
        }
        // V11.127：原来是「只要在途就一律拒绝」（防连点）。但那会让**换词**也点不动 ——
        // 旧词的叙事还在路上时点新词没反应，随后旧词的叙事挂到新词下面（比不显示更糟）。
        // 现在只对**同一个词**防连点；换词则接管，旧请求被票据作废。
        if (etymologyStoryLoading.value && w === _askedWord) return Promise.resolve(false);
        _askedWord = w;
        var ticket = _seq.next();

        etymologyStoryOpen.value = true;
        etymologyStoryLoading.value = true;
        etymologyStoryError.value = '';
        etymologyStory.value = '';
        etymologyStoryChain.value = [];
        etymologyStoryAvailable.value = false;

        return fetch('/api/etymology/story', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ word: w })
        })
            .then(function(r) {
                return _json(r).then(function(d) { return { status: r.status, body: d }; });
            })
            .then(function(res) {
                if (_seq.isStale(ticket)) return false;   // 迟到的旧响应：不写任何状态
                var d = res.body || {};
                if (res.status !== 200) {
                    etymologyStoryError.value = d.error || ('请求失败: ' + res.status);
                    etymologyStoryLoading.value = false;
                    return false;
                }
                // 有 AI 叙事：展示叙事
                if (d.story) {
                    etymologyStory.value = d.story;
                    etymologyStoryAvailable.value = !!d.story_available;
                } else {
                    // 无 AI（正常状态）：展示结构化词源链原始数据
                    etymologyStory.value = '';
                    etymologyStoryAvailable.value = false;
                }
                etymologyStoryChain.value = (d.chain && d.chain.length) ? d.chain : [];
                etymologyStoryLoading.value = false;
                return true;
            })
            .catch(function(e) {
                if (_seq.isStale(ticket)) return false;   // 旧请求的失败不许写成新词的错误
                etymologyStoryError.value = '词源故事请求失败：' + (e && e.message ? e.message : e);
                etymologyStoryLoading.value = false;
                return false;
            });
    };

    var closeEtymologyStory = function() {
        etymologyStoryOpen.value = false;
        etymologyStoryError.value = '';
    };

    var resetEtymologyStory = function() {
        etymologyStory.value = '';
        etymologyStoryChain.value = [];
        etymologyStoryError.value = '';
        etymologyStoryOpen.value = false;
        etymologyStoryAvailable.value = false;
        etymologyStoryLoading.value = false;
    };

    return {
        etymologyStory: etymologyStory,
        etymologyStoryChain: etymologyStoryChain,
        etymologyStoryLoading: etymologyStoryLoading,
        etymologyStoryError: etymologyStoryError,
        etymologyStoryOpen: etymologyStoryOpen,
        etymologyStoryAvailable: etymologyStoryAvailable,
        askEtymologyStory: askEtymologyStory,
        closeEtymologyStory: closeEtymologyStory,
        resetEtymologyStory: resetEtymologyStory,
    };
};
