/**
 * API封装模块（兼容写法）
 * 负责和后端Flask服务通信
 */

var API_BASE = '';  // 同源部署，直接用相对路径

var WordAPI = {
    /**
     * 查询单词完整信息
     * @param {string} word - 单词
     * @returns {Promise<Object>} 单词信息
     */
    getWordInfo: function(word) {
        return fetch(API_BASE + '/api/word/' + encodeURIComponent(word))
            .then(function(response) {
                if (!response.ok) {
                    throw new Error('查询失败: ' + response.status);
                }
                return response.json();
            });
    },

    /**
     * 模糊搜索单词
     * @param {string} query - 搜索关键词
     * @returns {Promise<Array>} 搜索结果列表
     */
    searchWords: function(query) {
        return fetch(API_BASE + '/api/search?q=' + encodeURIComponent(query))
            .then(function(response) {
                if (!response.ok) {
                    throw new Error('搜索失败: ' + response.status);
                }
                return response.json();
            })
            .then(function(data) {
                return data.results || data.words || [];
            });
    },

    /**
     * 查询单词关系网络
     * @param {string} word - 单词
     * @param {number} maxNodes - 最大节点数
     * @returns {Promise<Object>} 网络数据
     */
    getNetwork: function(word, maxNodes) {
        if (!maxNodes) maxNodes = 30;
        return fetch(API_BASE + '/api/word/' + encodeURIComponent(word) + '/network?max_nodes=' + maxNodes)
            .then(function(response) {
                if (!response.ok) {
                    throw new Error('网络查询失败: ' + response.status);
                }
                return response.json();
            });
    },

    /**
     * 翻译（英文→中文）
     * @param {string} text - 要翻译的英文文本
     * @returns {Promise<string>} 中文翻译
     */
    translate: function(text) {
        return fetch(API_BASE + '/api/translate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: text })
        })
            .then(function(response) {
                if (!response.ok) {
                    throw new Error('翻译失败: ' + response.status);
                }
                return response.json();
            })
            .then(function(data) {
                return data.translation || data.result || data.text || '';
            });
    },

    /**
     * 构词法分析（V11.6 新增）
     * 与 AI 问答（/api/ask）区分开：这是专门的构词法分析接口，
     * 结果严格基于数据库（词素切分 / 派生关系 / 分类槽），数据库没有就直说没有。
     * @param {string} word - 单词
     * @returns {Promise<Object>} { word, slots, word_info, same_slot_words, analysis, model, query_time }
     */
    analyzeMorphology: function(word) {
        return fetch(API_BASE + '/api/analyze_morphology', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ word: word })
        })
            .then(function(response) {
                if (!response.ok) {
                    throw new Error('构词法分析失败: ' + response.status);
                }
                return response.json();
            });
    }
};

/**
 * AI 设置的三个接口（V11.79）
 *
 * ⚠️ 这个对象的**全部**作用就是「把设置项转给本机后端」：
 *   - 前端**不存** API Key（不发 localStorage / 不写 cookie / 不留在模块变量里过夜）；
 *   - 前端**不直连**任何第三方大模型（出网只发生在后端 `ai/providers.py`）；
 *   - 读回来的配置**永远没有 key**，只有一个 `key_set: true/false`。
 * 守卫 `tests/check_ai_settings_frontend.py` 静态钉住这三条（每次改这里都要跑）。
 */
var AIConfigAPI = {
    /**
     * 当前实际状态（含**真探活**结果：每个后端 ready / reason / detail）
     * @param {boolean} refresh - true 时跳过 10 秒探活缓存
     */
    status: function(refresh) {
        var url = API_BASE + '/api/ai/status' + (refresh ? '?refresh=1' : '');
        return fetch(url).then(function(response) {
            if (!response.ok) {
                throw new Error('读取 AI 状态失败: ' + response.status);
            }
            return response.json();
        });
    },

    /** 脱敏配置（mode / local / online / key_set / config_path / status） */
    getConfig: function() {
        return fetch(API_BASE + '/api/ai/config').then(function(response) {
            if (!response.ok) {
                throw new Error('读取 AI 配置失败: ' + response.status);
            }
            return response.json();
        });
    },

    /**
     * 写配置。**立刻生效、不用重启**；`persist: false` 时只改内存（「测试连接」用）。
     * @param {Object} body - {mode, local:{base_url,model}, online:{base_url,model,api_key,timeout}, clear_key, persist}
     */
    saveConfig: function(body) {
        return fetch(API_BASE + '/api/ai/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body || {})
        }).then(function(response) {
            return response.json().then(function(data) {
                if (!response.ok) {
                    // 后端的 error 是**给人看的中文**（403 会明说「只允许本机」），
                    // 不要在这里改写成「保存失败: 403」——那句话会把真原因藏掉。
                    throw new Error((data && data.error) || ('保存失败: ' + response.status));
                }
                return data;
            });
        });
    }
};

/**
 * V11.81：启动环境自检（系统版本 / 物理内存 / 四根路径）。
 *
 * 为什么这些值必须问后端：
 *   - 浏览器拿不到物理内存总量：`navigator.deviceMemory` 只有约数，且被隐私策略
 *     截断到 0.5/1/2/4/8，8 GB 和 6 GB 的机器在它眼里可能都是 8；
 *   - 日志/词库的**绝对路径**只有后端知道，帮助页要把真路径写给用户看。
 */
var SysInfoAPI = {
    /** 系统版本 / 内存 / 路径（只读，无副作用） */
    get: function() {
        return fetch(API_BASE + '/api/sysinfo').then(function(response) {
            if (!response.ok) {
                throw new Error('读取系统信息失败: ' + response.status);
            }
            return response.json();
        });
    },

    /**
     * 在资源管理器里打开一个白名单目录。
     * @param {string} which - 'log' | 'user' | 'data'（**只传键，不传路径**）
     */
    openFolder: function(which) {
        return fetch(API_BASE + '/api/app/open-folder', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ which: which })
        }).then(function(response) {
            return response.json().then(function(data) {
                if (!response.ok) {
                    throw new Error((data && data.error) || ('打开失败: ' + response.status));
                }
                return data;
            });
        });
    }
};

/**
 * V11.81：首次启动的免责声明（同意记录）。
 *
 * 只有两件事：问「要不要弹」，以及「记一笔同意」。
 * ⚠️ 条款的**版本号不在这里**：前端不写第二份，界面上的版本也是
 *    `GET /api/app/firstrun` 给的 —— 否则改一处忘一处，就会出现
 *    「界面显示 1.0、文件里记的是 1.1」。
 */
var ConsentAPI = {
    /** @returns {Promise<{needs_consent:boolean, doc_version:string,
     *                     accepted_version:string|null, accepted_at:string, path:string}>} */
    getFirstRun: function() {
        return fetch(API_BASE + '/api/app/firstrun').then(function(response) {
            if (!response.ok) {
                throw new Error('读取条款状态失败: ' + response.status);
            }
            return response.json();
        });
    },

    /**
     * 记录同意。**不带版本号**：版本由后端决定，客户端说了不算。
     * 注意 200 也可能意味着「没写进去」—— 要看返回里的 persisted。
     * @returns {Promise<{ok:boolean, persisted:boolean, doc_version:string,
     *                    accepted_at:string, path:string, error?:string}>}
     */
    accept: function() {
        return fetch(API_BASE + '/api/app/consent', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ accepted: true })
        }).then(function(response) {
            return response.json().then(function(data) {
                if (!response.ok) {
                    throw new Error((data && data.error) || ('记录失败: ' + response.status));
                }
                return data;
            });
        });
    }
};
