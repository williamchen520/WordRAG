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
