/**
 * API封装模块（兼容写法）
 * 负责和后端Flask服务通信
 */

var API_BASE = '';  // 同源部署，直接用相对路径

/**
 * V11.128：Http —— 全前端**唯一**的 fetch 出口。
 *
 * 为什么要有它（原来 12 个模块各自 `fetch`，9 份一字不差的 `_json`）：
 * 同一件事写 9 遍，改一处忘八处；而"忘掉的那处"不会报错，只会静默地
 * 把 `resp.json()` 的 rejection 冒到 `.catch` 里，表现成"查询失败"。
 *
 * ⚠️ 这里刻意保留**两套语义**，不许合并成一套：
 *   - `get / getEnvelope / post`：**宽松**。非 2xx **不抛**，body 解析失败回 `{}`。
 *     给那些"后端用 available / found / status 表达降级"的接口用 ——
 *     它们把「库没建」当正常状态，前端要是抛异常，界面就只剩错误框了（违反铁律 10）。
 *   - `WordAPI` / `AIConfigAPI` 等门面对象：**严格**。非 2xx 抛 `Error('…: 403')`，
 *     因为它们对应的是"要么成功、要么出错"的动作接口。
 *   把宽松的统一成严格的，会让降级提示变成一片红；把严格的统一成宽松的，
 *   会让真错误被吞成空对象。两边都试过，都会坏。
 */
var Http = {
    /** 解析 body；解析失败（非 JSON / 空 body）回 `{}` —— 这是那 9 份 `_json` 的唯一实现 */
    json: function(resp) {
        return resp.json().catch(function() { return {}; });
    },

    /**
     * 严格解析：body 不是 JSON 就 reject。
     * 给「宁可报错也不能静默空着」的链路用（AI 问答 / AI 状态）——
     * 这类地方吞掉解析失败，界面会显示成"AI 没回答"而不是"后端出错了"。
     */
    jsonStrict: function(resp) {
        return resp.json();
    },

    /** 原样返回 Response：要看 status、要自己控制解析顺序、或要附加自定义头时用 */
    raw: function(url, opts) {
        return fetch(url, opts);
    },

    /** 只要 body（宽松）。opts 不传即普通 GET */
    get: function(url, opts) {
        // ⚠️ 必须 `.then(Http.json)`：`Http.raw` 返回的是 Promise，
        // 直接 `Http.json(Http.raw(...))` 会把 Promise 当 Response 传给 `.json()`，
        // 运行期抛 `resp.json is not a function`（而不是拒绝的 Promise）。
        return Http.raw(url, opts).then(Http.json);
    },

    /** 要 HTTP 状态 + body（宽松）。例：词源故事 200 / 501 走不同分支 */
    getEnvelope: function(url, opts) {
        return Http.raw(url, opts).then(function(r) {
            return Http.json(r).then(function(d) {
                return { status: r.status, ok: !!r.ok, body: d };
            });
        });
    },

    /**
     * POST JSON 的请求描述（交给 `get/post` 用）。
     * `extraHeaders` 用于附加头（如 vocab-sync 的 `X-Vocab-Token`）。
     */
    body: function(payload, extraHeaders) {
        var headers = { 'Content-Type': 'application/json' };
        if (extraHeaders) {
            for (var k in extraHeaders) {
                if (Object.prototype.hasOwnProperty.call(extraHeaders, k)) headers[k] = extraHeaders[k];
            }
        }
        return {
            method: 'POST',
            headers: headers,
            body: JSON.stringify(payload || {})
        };
    },

    /**
     * 只要 body；**非 2xx 抛 `HTTP <status>`**。
     * 这条与 `get` 的区别不是风格，是契约：调用方靠 `.catch` 把错误显示给用户
     * （例：易混词查询），所以它必须抛；而 `available:false` 那种降级不许抛。
     */
    getOrThrow: function(url, opts) {
        return Http.getEnvelope(url, opts).then(function(res) {
            if (!res.ok) throw new Error('HTTP ' + res.status);
            return res.body;
        });
    },

    /** POST JSON，只要 body（宽松） */
    post: function(url, payload, extraHeaders) {
        return Http.get(url, Http.body(payload, extraHeaders));
    },

    /** POST JSON，要状态 + body（宽松） */
    postEnvelope: function(url, payload, extraHeaders) {
        return Http.getEnvelope(url, Http.body(payload, extraHeaders));
    }
};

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
