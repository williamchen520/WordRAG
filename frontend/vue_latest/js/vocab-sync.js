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
    var addStorageNotice = ctx.addStorageNotice;   // V11.26：本地缓存写失败时要让人看见

    var TOKEN_KEY = 'vue_vocab_token';
    var USER_KEY = 'vue_vocab_user';
    var _timer = null;
    var _pushing = false;
    var _dirty = false;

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

    // V11.128：走 Http.raw —— 这一层要的是**原样 Response**：
    // 先看 401 决定是否清登录态，再自己解析 body（不是"拿到数据就赋值"）。
    var AUTH_HEADER = function() { return { 'X-Vocab-Token': getToken() }; };

    var _post = function(url, body) {
        return Http.raw(url, Http.body(body, AUTH_HEADER()));
    };

    var _get = function(url) {
        return Http.raw(url, { headers: AUTH_HEADER() });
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
            return Http.json(r).then(function(data) {
                if (!data || !data.ok) { throw new Error((data && data.error) || '拉取失败'); }
                // V11.26：这是**外部数据**（后端响应的形态不归前端管），必须和读 localStorage
                // 一样先验形态。数组形态一旦塞进 vocabWords，后果和本地存坏完全一样：
                // 复习列表变空、之后加的词保存时被 JSON.stringify 悄悄丢掉。
                // 服务端返回 `[]` 或 null 字段都不该让本地数据静默消失。
                if (!isPlainObject(data.words) || !isPlainObject(data.decks)) {
                    throw new Error('云端返回的数据形态不对（words/decks 应为字典，实际是 ' +
                        storeShapeName(data.words) + '/' + storeShapeName(data.decks) + '），已保留本地数据');
                }
                vocabDecks.value = data.decks;
                vocabWords.value = data.words;
                // 设置同理：不是字典就不覆盖（否则 Object.assign 会把数组下标灌进去）
                if (isPlainObject(data.settings)) {
                    vocabSettings.value = Object.assign(vocabSettings.value, data.settings);
                }
                // 落一份到本地缓存（走 writeStoreJson：写失败要能返回 false，不是静默丢）
                // ⚠️ 三个写**不能短路**（写成 a && b && c 时，第一个失败后两个就不写了），
                // 所以分开调用再合并结果。
                var cachedW = writeStoreJson('vue_vocab_words', vocabWords.value);
                var cachedD = writeStoreJson('vue_vocab_decks', vocabDecks.value);
                var cachedS = writeStoreJson('vue_vocab_settings', vocabSettings.value);
                if ((!cachedW || !cachedD || !cachedS) && typeof addStorageNotice === 'function') {
                    // 界面上的数据是对的，但刷新会退回旧值 —— 这件事必须说，
                    // 否则用户以为「同步成功了」，下次打开发现词少了
                    addStorageNotice('⚠️ 云端数据已拉取，但写入本地缓存失败（存储空间已满或被禁用）。' +
                        '当前页面显示是最新的，刷新后会退回旧数据。');
                }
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
        if (!isLoggedIn()) { return Promise.resolve(false); }
        if (_pushing) {
            // 在途期间的新改动不能丢：收尾时再补推一次
            _dirty = true;
            return Promise.resolve(false);
        }
        _pushing = true;
        _dirty = false;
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
            return Http.json(r).then(function(data) {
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
        }).then(function(v) {
            _pushing = false;
            if (_dirty && v) {
                _dirty = false;
                return syncPush();
            }
            return v;
        });
    };

    // 变更后的防抖上传
    var scheduleSync = function() {
        if (!isLoggedIn()) return;
        if (_pushing) { _dirty = true; return; }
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
            return Http.json(r).then(function(data) {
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
            return Http.json(r).then(function(data) {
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
            Http.raw('/api/vocab/logout', { method: 'POST', headers: { 'X-Vocab-Token': t } }).catch(function() {});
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
