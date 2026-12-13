// @ts-check
/**
 * `use-sync-session` —— 云同步与文本/文件导入状态（V11.136 第八批）。
 *
 * 只抽状态：同步请求、导入解析、写入单词本仍在 vocab-sync / app.js 的编排里。
 * `importBlockedReason` 与 `importFileError` 必须分开保留：
 * 前者是「点了导入才被拦下」，后者是「还没导就先报错」。
 */

/** @typedef {{ syncUser: any, syncPass: any, syncStatus: any, syncMessage: any,
 *             syncLastAt: any, syncPanelOpen: any,
 *             importText: any, showImportPanel: any,
 *             importFileName: any, importFileInfo: any, importFileError: any,
 *             importDragOver: any, importBlockedReason: any }} SyncSession */

window.createSyncSession = function() {
    var Vue = window.Vue;

    var syncUser = Vue.ref('');
    var syncPass = Vue.ref('');
    var syncStatus = Vue.ref('off');      // off / ok / syncing / error / offline
    var syncMessage = Vue.ref('');
    var syncLastAt = Vue.ref('');
    var syncPanelOpen = Vue.ref(false);

    var importText = Vue.ref('');
    var showImportPanel = Vue.ref(false);
    var importFileName = Vue.ref('');
    var importFileInfo = Vue.ref('');
    var importFileError = Vue.ref('');
    var importDragOver = Vue.ref(false);
    var importBlockedReason = Vue.ref('');

    return {
        syncUser: syncUser,
        syncPass: syncPass,
        syncStatus: syncStatus,
        syncMessage: syncMessage,
        syncLastAt: syncLastAt,
        syncPanelOpen: syncPanelOpen,
        importText: importText,
        showImportPanel: showImportPanel,
        importFileName: importFileName,
        importFileInfo: importFileInfo,
        importFileError: importFileError,
        importDragOver: importDragOver,
        importBlockedReason: importBlockedReason
    };
};
