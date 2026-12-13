// @ts-check
/**
 * `use-detail-session` —— 单词详情页的构词法分析 + 释义分组展开状态（V11.136 第九批）。
 *
 * 构词法请求与释义分组计算仍在 app.js / 模块里；这里只放状态。
 */

/** @typedef {{ morphologyLoading: any, morphologyAnalysis: any, morphologySlots: any,
 *             morphologyError: any, morphologyTime: any,
 *             definitionGroupsExpanded: any, expandedDefinitionGroups: any,
 *             translatedText: any, isTranslating: any }} DetailSession */

window.createDetailSession = function() {
    var Vue = window.Vue;

    var definitionGroupsExpanded = Vue.ref(false);
    var expandedDefinitionGroups = Vue.ref([]);

    var morphologyLoading = Vue.ref(false);
    var morphologyAnalysis = Vue.ref('');
    var morphologySlots = Vue.ref([]);
    var morphologyError = Vue.ref('');
    var morphologyTime = Vue.ref(0);

    // V11.136：旧的「单词整词翻译」状态（与详情页逐条翻译不是同一条链）
    var translatedText = Vue.ref('');
    var isTranslating = Vue.ref(false);

    return {
        definitionGroupsExpanded: definitionGroupsExpanded,
        expandedDefinitionGroups: expandedDefinitionGroups,
        morphologyLoading: morphologyLoading,
        morphologyAnalysis: morphologyAnalysis,
        morphologySlots: morphologySlots,
        morphologyError: morphologyError,
        morphologyTime: morphologyTime,
        translatedText: translatedText,
        isTranslating: isTranslating
    };
};
