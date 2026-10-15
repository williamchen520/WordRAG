/**
 * vocab-sync.js（V11.11）
 *
 * 单词本云同步：把 localStorage 里的单词本（含 V11.10 词表）同步到后端 SQLite，
 * 解决"换设备 / 清缓存就没了"的问题。
 *
 * 设计：
 * - localStorage 仍是离线缓存，后端不可用时照常能用，只是不同步
 * - 启动时若已登录：先拉服务端状态覆盖本地（服务端为准）
 * - 之后本地任何变更（新增/复习/建词表）都会防抖 1.5s 后自动上传
 * - 手动按钮：立即同步 / 立即拉取 / 退出登录
 *
 * 用法与项目其它模块一致：window.createVocabSyncModule(ctx) 返回暴露给模板的方法。
 */
window.createVocabSyncModule = function(ctx) {
    var vocabWords = ctx.vocabWords;
    var vocabDecks = ctx.vocabDecks;
    var vocabSettings = ctx.vocabSettings;
    var syncUser = ctx.syncUser;
    var syncPass = ctx.syncPass;
    var syncStatus = ctx.syncStatus;      // off / ok / syncing / error / offline
    var syncMessage = ctx.syncMessage;
    var syncLastAt = ctx.syncLastAt;
    var syncPanelOpen = ctx.syncPanelOpen;

    var TOKEN_KEY = 'vue_vocab_token';
    var USER_KEY = 'vue_vocab_user';
    var _timer = null;
    var _pushing = false;

    var getToken = function() {
        try { return localStorage.getItem(TOKEN_KEY) || ''; } catch (e) { return ''; }
    };
    var getSavedUser = function() {
        try { return localStorage.getItem(USER_KEY) || ''; } catch (e) { return ''; }
    };
    var saveCreds = function(token, name) {
        try {
            localStorage.setItem(TOKEN_KEY, token);
            localStorage.setItem(USER_KEY, name);
        } catch (e) {}
    };
    var clearCreds = function() {
        try { localStorage.removeItem(TOKEN_KEY); } catch (e) {}
    };

    var isLoggedIn = function() { return !!getToken(); };

    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    var _post = function(url, body) {
        return fetch(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Vocab-Token': getToken()
            },
            body: JSON.stringify(body || {})
        });
    };

    var _get = function(url) {
        return fetch(url, { headers: { 'X-Vocab-Token': getToken() } });
    };

    // 拉取服务端状态 -> 覆盖本地（服务端为准）
    var syncPull = function() {
        if (!isLoggedIn()) { syncStatus.value = 'off'; return Promise.resolve(false); }
        syncStatus.value = 'syncing';
        syncMessage.value = '正在拉取云端数据…';
        return _get('/api/vocab/state').then(function(r) {
            if (r.status === 401) {
                clearCreds();
                syncStatus.value = 'off';
                syncMessage.value = '登录已过期，请重新登录';
                return false;
            }
            return _json(r).then(function(data) {
                if (!data || !data.ok) { throw new Error((data && data.error) || '拉取失败'); }
                vocabDecks.value = data.decks || {};
                vocabWords.value = data.words || {};
                if (data.settings && Object.keys(data.settings).length) {
                    vocabSettings.value = Object.assign(vocabSettings.value, data.settings);
                }
                // 落一份到本地缓存
                try {
                    localStorage.setItem('vue_vocab_words', JSON.stringify(vocabWords.value));
                    localStorage.setItem('vue_vocab_decks', JSON.stringify(vocabDecks.value));
                    localStorage.setItem('vue_vocab_settings', JSON.stringify(vocabSettings.value));
                } catch (e) {}
                syncStatus.value = 'ok';
                syncLastAt.value = data.syncedAt || '';
                syncMessage.value = '已拉取 ' + Object.keys(vocabWords.value).length + ' 个单词、' +
                                    Object.keys(vocabDecks.value).length + ' 个词表';
                return true;
            });
        }).catch(function(e) {
            syncStatus.value = 'offline';
            syncMessage.value = '同步不可用：' + e.message + '（本地数据仍可正常使用）';
            return false;
        });
    };

    // 上传本地状态（整表 upsert）
    var syncPush = function() {
        if (!isLoggedIn() || _pushing) { return Promise.resolve(false); }
        _pushing = true;
        syncStatus.value = 'syncing';
        syncMessage.value = '正在上传…';
        return _post('/api/vocab/sync', {
            decks: vocabDecks.value,
            words: vocabWords.value,
            settings: vocabSettings.value
        }).then(function(r) {
            if (r.status === 401) {
                clearCreds();
                syncStatus.value = 'off';
                syncMessage.value = '登录已过期，请重新登录';
                return false;
            }
            return _json(r).then(function(data) {
                if (!data || !data.ok) { throw new Error((data && data.error) || '上传失败'); }
                syncStatus.value = 'ok';
                syncLastAt.value = data.syncedAt || '';
                syncMessage.value = '已同步 ' + data.saved.words + ' 个单词、' + data.saved.decks + ' 个词表';
                return true;
            });
        }).catch(function(e) {
            syncStatus.value = 'offline';
            syncMessage.value = '同步失败：' + e.message;
            return false;
        }).then(function(v) { _pushing = false; return v; });
    };

    // 变更后的防抖上传
    var scheduleSync = function() {
        if (!isLoggedIn()) return;
        if (_timer) clearTimeout(_timer);
        _timer = setTimeout(function() { syncPush(); }, 1500);
    };

    var syncRegister = function() {
        var name = (syncUser.value || '').trim();
        var pwd = syncPass.value || '';
        if (!name || !pwd) { syncMessage.value = '请填写用户名和密码'; return Promise.resolve(false); }
        syncStatus.value = 'syncing';
        syncMessage.value = '正在注册…';
        return _post('/api/vocab/auth/register', { name: name, pass: pwd }).then(function(r) {
            return _json(r).then(function(data) {
                if (!data || !data.ok) {
                    syncStatus.value = 'error';
                    syncMessage.value = data && data.error ? data.error : '注册失败';
                    return false;
                }
                saveCreds(data.token, name);
                syncStatus.value = 'ok';
                syncMessage.value = '注册成功，已登录为「' + name + '」';
                syncPass.value = '';
                return syncPush();
            });
        }).catch(function(e) {
            syncStatus.value = 'offline';
            syncMessage.value = '无法连接同步服务：' + e.message;
            return false;
        });
    };

    var syncLogin = function() {
        var name = (syncUser.value || '').trim();
        var pwd = syncPass.value || '';
        if (!name || !pwd) { syncMessage.value = '请填写用户名和密码'; return Promise.resolve(false); }
        syncStatus.value = 'syncing';
        syncMessage.value = '正在登录…';
        return _post('/api/vocab/auth/login', { name: name, pass: pwd }).then(function(r) {
            return _json(r).then(function(data) {
                if (!data || !data.ok) {
                    syncStatus.value = 'error';
                    syncMessage.value = data && data.error ? data.error : '登录失败';
                    return false;
                }
                saveCreds(data.token, name);
                syncStatus.value = 'ok';
                syncMessage.value = '已登录为「' + name + '」';
                syncPass.value = '';
                return syncPull();
            });
        }).catch(function(e) {
            syncStatus.value = 'offline';
            syncMessage.value = '无法连接同步服务：' + e.message;
            return false;
        });
    };

    var syncLogout = function() {
        var t = getToken();
        clearCreds();
        syncStatus.value = 'off';
        syncMessage.value = '已退出登录（本地数据保留）';
        if (t) {
            fetch('/api/vocab/logout', { method: 'POST', headers: { 'X-Vocab-Token': t } }).catch(function() {});
        }
    };

    var syncNow = function() { return syncPush(); };

    // 启动时：若已登录则先拉云端
    var syncInit = function() {
        var u = getSavedUser();
        if (u) syncUser.value = u;
        if (isLoggedIn()) {
            syncStatus.value = 'ok';
            syncMessage.value = '已登录「' + u + '」，正在同步…';
            return syncPull();
        }
        syncStatus.value = 'off';
        syncMessage.value = '未开启云同步（数据仅保存在本浏览器）';
        return Promise.resolve(false);
    };

    return {
        syncInit: syncInit,
        syncRegister: syncRegister,
        syncLogin: syncLogin,
        syncLogout: syncLogout,
        syncPull: syncPull,
        syncPush: syncPush,
        syncNow: syncNow,
        scheduleSync: scheduleSync,
        isLoggedIn: isLoggedIn
    };
};
