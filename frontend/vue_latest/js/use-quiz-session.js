// @ts-check
/**
 * `use-quiz-session` —— 主动回忆测验 + 例句挖空状态（V11.136 第六批）。
 *
 * 只抽状态：出题、判卷、统计、导出仍在 `quiz-module.js` / `cloze-module.js`。
 * 挖空与 quiz 共用同一套状态机，所以放同一个 composable，避免拆成两半后
 * 「答题中」与「挖空中」互相看不见。
 */

/** @typedef {{ quizActive: any, quizMode: any, quizQuestions: any, quizIndex: any,
 *             quizInput: any, quizPicked: any, quizAnswered: any,
 *             quizLastCorrect: any, quizResults: any, quizFinished: any,
 *             quizStartedAt: any, clozeItems: any, clozeLoading: any,
 *             clozeProgress: any, clozeSkipped: any, clozeHintUsed: any,
 *             clozeMsg: any, clozeErr: any }} QuizSession */

window.createQuizSession = function() {
    var Vue = window.Vue;

    var quizActive = Vue.ref(false);
    var quizMode = Vue.ref('choice');   // choice / spell
    var quizQuestions = Vue.ref([]);
    var quizIndex = Vue.ref(0);
    var quizInput = Vue.ref('');
    var quizPicked = Vue.ref(-1);
    var quizAnswered = Vue.ref(false);
    var quizLastCorrect = Vue.ref(false);
    var quizResults = Vue.ref([]);
    var quizFinished = Vue.ref(false);
    var quizStartedAt = Vue.ref(0);

    var clozeItems = Vue.ref([]);             // 本组可导出的挖空题
    var clozeLoading = Vue.ref(false);
    var clozeProgress = Vue.ref({ done: 0, total: 0 });
    var clozeSkipped = Vue.ref([]);           // 查到了但没有可用例句的词
    var clozeHintUsed = Vue.ref(false);
    var clozeMsg = Vue.ref('');
    var clozeErr = Vue.ref(false);

    return {
        quizActive: quizActive,
        quizMode: quizMode,
        quizQuestions: quizQuestions,
        quizIndex: quizIndex,
        quizInput: quizInput,
        quizPicked: quizPicked,
        quizAnswered: quizAnswered,
        quizLastCorrect: quizLastCorrect,
        quizResults: quizResults,
        quizFinished: quizFinished,
        quizStartedAt: quizStartedAt,
        clozeItems: clozeItems,
        clozeLoading: clozeLoading,
        clozeProgress: clozeProgress,
        clozeSkipped: clozeSkipped,
        clozeHintUsed: clozeHintUsed,
        clozeMsg: clozeMsg,
        clozeErr: clozeErr
    };
};
