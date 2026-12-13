// @ts-check
/**
 * `use-vocab-session` —— 单词本 / 复习 / 报告 / 计划 / AI 建议的领域状态（V11.136 第五批）。
 *
 * 只抽**状态**，不抽持久化：
 *   · `loadVocab` / `saveVocab` / 新增 / 删除 / 复习标记仍在 `vocab-module-v2.js`；
 *   · 词表（Deck）与设置只在这里建 ref，读写路径不变。
 *
 * 这是用户资产，所以单独一批，不跟图谱/外壳混。
 */

/** @typedef {{ vocabWords: any, vocabSettings: any, vocabActiveTab: any,
 *             vocabDecks: any, activeDeckId: any, newDeckName: any,
 *             newDeckPlanDays: any, createNewDeck: any, reportTab: any,
 *             adviceOpen: any, adviceKind: any, adviceLoading: any,
 *             adviceText: any, adviceError: any, adviceScope: any,
 *             advicePrompt: any, tipWord: any, tipLoading: any,
 *             tipText: any, tipError: any, planFormDailyNew: any,
 *             planMsg: any, planErr: any }} VocabSession */

window.createVocabSession = function() {
    var Vue = window.Vue;

    var vocabWords = Vue.ref({});
    // 默认值来自 constants.js 的 VOCAB_SETTINGS_DEFAULTS —— vocab-module-v2 的
    // sanitizeVocabSettings 也落回同一份，两处各写一份必漂移。
    var vocabSettings = Vue.ref(Object.assign({}, VOCAB_SETTINGS_DEFAULTS));
    var vocabActiveTab = Vue.ref('today');  // today/review/all/curve
    var vocabDecks = Vue.ref({});           // { [id]: {id,name,source,planDays,wordsPerDay,total,...} }
    var activeDeckId = Vue.ref('');         // '' = 全部
    var newDeckName = Vue.ref('');
    var newDeckPlanDays = Vue.ref(30);
    var createNewDeck = Vue.ref(true);
    var reportTab = Vue.ref('overview');    // overview / hard / forecast

    // AI 学习建议 / 记忆提示 / 错词分析
    var adviceOpen = Vue.ref(false);
    var adviceKind = Vue.ref('');           // 'study' | 'wrong'
    var adviceLoading = Vue.ref(false);
    var adviceText = Vue.ref('');
    var adviceError = Vue.ref('');
    var adviceScope = Vue.ref('');
    var advicePrompt = Vue.ref('');
    var tipWord = Vue.ref('');
    var tipLoading = Vue.ref(false);
    var tipText = Vue.ref('');
    var tipError = Vue.ref('');

    // 每日学习计划
    var planFormDailyNew = Vue.ref(30);
    var planMsg = Vue.ref('');
    var planErr = Vue.ref('');

    return {
        vocabWords: vocabWords,
        vocabSettings: vocabSettings,
        vocabActiveTab: vocabActiveTab,
        vocabDecks: vocabDecks,
        activeDeckId: activeDeckId,
        newDeckName: newDeckName,
        newDeckPlanDays: newDeckPlanDays,
        createNewDeck: createNewDeck,
        reportTab: reportTab,
        adviceOpen: adviceOpen,
        adviceKind: adviceKind,
        adviceLoading: adviceLoading,
        adviceText: adviceText,
        adviceError: adviceError,
        adviceScope: adviceScope,
        advicePrompt: advicePrompt,
        tipWord: tipWord,
        tipLoading: tipLoading,
        tipText: tipText,
        tipError: tipError,
        planFormDailyNew: planFormDailyNew,
        planMsg: planMsg,
        planErr: planErr
    };
};
