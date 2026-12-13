// @ts-check
/**
 * `use-local-ui-session` —— 最后 5 个本地 UI 开关（V11.136 第十批）。
 *
 * 音效开关、两路语音录音、例句折叠、旧收藏迁移提示。
 * 这些没有业务语义，也不需要跨模块契约；收进来只为让 app.js 的 setup 不再持有散装 ref。
 */

/** @typedef {{ soundEnabled: any, isSearchRecording: any, isAIRecording: any,
 *             examplesExpanded: any, legacyFavNotice: any }} LocalUiSession */

window.createLocalUiSession = function() {
    var Vue = window.Vue;

    var soundEnabled = Vue.ref(true);
    var isSearchRecording = Vue.ref(false);
    var isAIRecording = Vue.ref(false);
    var examplesExpanded = Vue.ref(false);
    var legacyFavNotice = Vue.ref('');

    return {
        soundEnabled: soundEnabled,
        isSearchRecording: isSearchRecording,
        isAIRecording: isAIRecording,
        examplesExpanded: examplesExpanded,
        legacyFavNotice: legacyFavNotice
    };
};
