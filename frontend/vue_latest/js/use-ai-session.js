// @ts-check
/**
 * `use-ai-session` —— AI 对话与「AI 设置」弹窗的领域状态（V11.136）。
 *
 * 从 `app.js` 的 `setup()` 抽出的第二块：
 *   · AI 启用状态 / 模型名 / 状态文本；
 *   · AI 设置弹窗的完整 reactive 对象（**没有持久化路径**，apiKey 只活内存）；
 *   · 对话消息、输入框、loading、快捷建议。
 *
 * 不包含请求函数：checkAIStatus / askAI / sendAIMessage 仍是 app.js 的编排层。
 */

/** @typedef {{ aiEnabled: any, aiStatus: any, aiModel: any, aiSettings: any,
 *             aiMessages: any, aiInput: any, aiLoading: any,
 *             aiSuggestions: string[] }} AISession */

window.createAISession = function() {
    var Vue = window.Vue;
    var aiEnabled = Vue.ref(false);
    var aiStatus = Vue.ref('检查中...');
    var aiModel = Vue.ref('');

    // V11.79：一个 reactive 对象，不是十几个散装 ref —— 只被 ai-settings-module 读写。
    // ⚠️ 里面没有任何持久化路径：apiKey 只活在内存，存完/关窗即清空。
    var aiSettings = Vue.reactive({
        open: false,
        loading: false,          // 正在读配置
        saving: false,           // 正在保存
        testing: false,          // 正在测试连接
        clearing: false,         // 正在清除
        mode: 'auto',
        modeSource: '',
        preset: 'local-ollama',
        localBase: '',
        localModel: '',
        onlineBase: '',
        onlineModel: '',
        apiKey: '',
        keySet: false,
        configPath: '',
        status: null,            // /api/ai/status 的原始响应（脱敏，无 key）
        testChain: [],
        testApplied: false,      // 测过但没保存（已临时生效、未写盘）
        msg: '',
        msgErr: false,
        sys: null,               // /api/sysinfo 的 mem 块；null = 还没拿到 → 不限制
    });

    var aiMessages = Vue.ref([]);
    // V11.135：长会话只保留最近 200 条，别无限堆内存。
    Vue.watch(aiMessages, function(v) {
        if (v && v.length > 200) aiMessages.value = v.slice(-200);
    }, { deep: true });
    var aiInput = Vue.ref('');
    var aiLoading = Vue.ref(false);
    var aiSuggestions = [
        '这个词的词源故事是什么？',
        '帮我分析这个词的构词法',
        '推荐几种记忆这个词的方法',
        '用这个词造几个例句'
    ];

    return {
        aiEnabled: aiEnabled,
        aiStatus: aiStatus,
        aiModel: aiModel,
        aiSettings: aiSettings,
        aiMessages: aiMessages,
        aiInput: aiInput,
        aiLoading: aiLoading,
        aiSuggestions: aiSuggestions
    };
};
