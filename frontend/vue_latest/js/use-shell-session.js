// @ts-check
/**
 * `use-shell-session` —— 应用外壳的领域状态（V11.136 第三批）。
 *
 * 从 `app.js` 的 `setup()` 抽出低耦合的 UI 外壳：
 *   · 标签页（activeTab / tabs）与快捷词；
 *   · 本地存储故障横幅（storageNotice）；
 *   · 首次启动免责声明（consent）与帮助弹窗（help）的纯状态。
 *
 * 这里**不做**业务请求：loadConsent / loadHelp / 打开目录仍由对应模块编排。
 */

/** @typedef {{ activeTab: any, tabs: any[], quickWords: string[],
 *             storageNotice: any, addStorageNotice: function(string): void,
 *             dismissStorageNotice: function(): void,
 *             consent: any, help: any }} ShellSession */

window.createShellSession = function() {
    var Vue = window.Vue;
    var activeTab = Vue.ref('word');
    var tabs = Vue.reactive([
        { id: 'word', name: '单词详情', icon: '📖', iconImg: '' },
        { id: 'ai', name: 'AI助手', icon: '🤖', iconImg: 'img/ai-icon.png' },
        { id: 'history', name: '搜索历史', icon: '🕐', iconImg: '' },
        // V11.24：这个标签页的内容一直是「📚 单词本」面板，名字却叫「我的收藏」；
        // 而详情页的「⭐ 收藏」写的是另一份旧列表 —— 名字、按钮、内容三者互相不对应。
        // 现已统一到单词本一套数据，这里把名字改成实际内容。
        { id: 'vocab', name: '单词本', icon: '📚', iconImg: '' }
    ]);
    var quickWords = ['biology', 'happy', 'impossible', 'emotional', 'technology', 'universe'];

    // V11.26：本地数据「读不出来 / 存不进去」时的可见提示。
    // 规则：**故障不许静默** —— 读坏就当空数据启动，但用户必须看得见。
    var storageNotice = Vue.ref('');
    var addStorageNotice = function(text) {
        if (!text) return;
        storageNotice.value = storageNotice.value ? (storageNotice.value + '  ' + text) : text;
    };
    var dismissStorageNotice = function() { storageNotice.value = ''; };

    // V11.81：首次启动免责声明。needs 初始 false —— 无头回归只跑 setup()、不挂载，
    // 初始 true 会让模板多出一个全屏遮罩；真浏览器 onMounted 必调 loadConsent()，
    // 两条失败路径都是 fail-closed（照样弹），所以不会漏条款。
    var consent = Vue.reactive({
        needs: false,
        docVersion: '',
        acceptedAt: '',
        agreed: false,
        saving: false,
        error: '',
        overridable: false,
        // V11.113：正文比可视区高时，底部「下面还有」提示要不要显示。
        moreBelow: false,
    });

    // V11.81：帮助与常见问题。sys 初始 null 而不是空对象 —— 模板据此区分
    // 「没读过」与「读过但字段缺失」；空对象会让路径显示成空字符串。
    var help = Vue.reactive({
        open: false,
        openFaq: '',
        loading: false,
        sys: null,
        err: '',
        folderBusy: '',
        folderMsg: '',
        folderErr: false,
    });

    return {
        activeTab: activeTab,
        tabs: tabs,
        quickWords: quickWords,
        storageNotice: storageNotice,
        addStorageNotice: addStorageNotice,
        dismissStorageNotice: dismissStorageNotice,
        consent: consent,
        help: help
    };
};
