/**
 * confusables-module.js（V11.126）—— 易混词提示（三档功能 ⑧）
 *
 * 查一个词的**形近 / 音近**邻居（`/api/word/<word>/confusables`），提示「你可能想查的是
 * 另一个词」。后端判据在 `web_service/confusables.py`（唯一实现），本模块只取字段。
 *
 * 四条边界：
 *
 * 1. **三档不许合并**：`both`（形近且音近）/ `form`（只拼写像）/ `phon`（只读音像）
 *    分别成组展示。揉成一个「相似度 0.83」会让人分不清「这俩长得像还是念得像」——
 *    而这两件事的应对方式不同：拼写像的多半是手误，读音像的多半是同音异形。
 * 2. **空状态不许合并**：库没装 / 词没收录 / 词长不在口径内 / 确实没邻居，是四件事。
 *    文案由后端 `reason_text` 下发（铁律 12），前端不许自己写 `reason === 'no-entry'`
 *    分支再拼一句中文 —— 那样改后端词表时前端会静默过期。
 * 3. **按钮触发，不做换词自动拉**。后端首查要建索引（13 万词条，约 0.3 秒），
 *    自动拉会让**每一次**词条加载都多等半秒，而绝大多数查询并不需要易混词。
 *    之后每次查询走进程内缓存，是毫秒级 —— 但那也不足以把「首查 0.3s」藏起来。
 * 4. **这不是拼写纠错**：不自动替换用户输入，只列出来让人自己点。
 */
window.createConfusablesModule = function(ctx) {
    var searchWord = ctx.searchWord;

    var _seq = createSeqTicket();             // V11.127：换词竞态票据（说明见 utils.js）

    var confusablesData = Vue.ref(null);       // 接口原样响应
    var confusablesLoading = Vue.ref(false);
    var confusablesError = Vue.ref('');

    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    // 只保留有内容的组：后端为了「键集合一致」会把空组也下发，展示时不必占位
    var confusablesGroups = Vue.computed(function() {
        var d = confusablesData.value;
        if (!d || !d.found) return [];
        return (d.groups || []).filter(function(g) {
            return g && g.items && g.items.length;
        });
    });

    var confusablesCounts = Vue.computed(function() {
        var d = confusablesData.value;
        return (d && d.counts) || { both: 0, form: 0, phon: 0, total: 0 };
    });

    var confusablesTotal = Vue.computed(function() {
        return confusablesCounts.value.total || 0;
    });

    // 无 AI 那套「available false」在这里的对应物：库不可用（缺库 / 关库 / 坏库）
    var confusablesUnavailable = Vue.computed(function() {
        var d = confusablesData.value;
        return !!(d && !d.available);
    });

    var confusablesReasonText = Vue.computed(function() {
        var d = confusablesData.value;
        return (d && d.reason_text) || '';
    });

    // 截断说明与排序说明**都由后端下发**（`hidden_text` / `sort_text`）。
    // 以前这里自己拼「另有 N 个未显示（每组最多 X 个…）」，还写了一句
    // `sort_by === 'zipf' ? 按常用度 : 按差异度` —— 那就是把后端枚举
    // 在前端又翻了一遍（铁律 12）：后端加一个排序档位，前端会静默显示错的话。
    // ⚠️ 这里刻意不用单引号包「按常用度」：check_confusables §0.10 会把
    //    引号里的内容当字符串字面量扫，注释里也带引号会被误判成违规。
    var confusablesHiddenText = Vue.computed(function() {
        var d = confusablesData.value;
        return (d && d.hidden_text) || '';
    });

    var confusablesSortText = Vue.computed(function() {
        var d = confusablesData.value;
        if (!d || !d.found) return '';
        return d.sort_text || '';
    });

    // 判据说明也由后端下发，前端只显示
    var confusablesRules = Vue.computed(function() {
        var d = confusablesData.value;
        if (!d) return { form: '', phon: '', combine: '' };
        return {
            form: d.form_rule || '',
            phon: d.phon_rule || '',
            combine: d.combine_rule || ''
        };
    });

    var loadConfusables = function(word) {
        var w = String(word || (searchWord && searchWord.value) || '').trim();
        if (!w) {
            confusablesError.value = '请先输入或搜索一个单词';
            return;
        }
        var ticket = _seq.next();              // 领票：上一个词的查询就地作废
        confusablesLoading.value = true;
        confusablesError.value = '';
        // ⚠️ URL 的 `/api` 字面量必须**在 fetch 括号内**：`build_frontend_codegraph.py`
        //    只认 `fetch(` 后面 300 字符里的字符串字面量，先 `var url = ...` 再 `fetch(url)`
        //    会被判成「完全动态」而**整条漏记** —— 于是架构守卫的「fetch 直连」债也看不见它
        //    （新模块的债没登记 = 假绿）。
        // ⚠️ 必须 return 这条链：调用方（含无头用例）要能 await 到「数据已落地」。
        //    不 return 时 `await loadConfusables()` 会在请求发出前就返回，
        //    断言读到的是上一次的旧数据 —— 这种「时序假绿」比断言写错更难查。
        return fetch('/api/word/' + encodeURIComponent(w.toLowerCase()) + '/confusables')
            .then(function(resp) {
                if (!resp.ok) throw new Error('HTTP ' + resp.status);
                return _json(resp);
            })
            .then(function(data) {
                if (_seq.isStale(ticket)) return;   // 迟到的旧响应：不写任何状态
                confusablesData.value = data || null;
            })
            .catch(function(err) {
                if (_seq.isStale(ticket)) return;   // 旧请求的失败不许写成新词的错误
                confusablesData.value = null;
                confusablesError.value = '查询失败：' + (err && err.message ? err.message : err);
            })
            .then(function() {
                if (!_seq.isStale(ticket)) confusablesLoading.value = false;
            });
    };

    var resetConfusables = function() {
        // 换词必须清空：上一个词的易混词挂在新词下面，比不显示更糟（会认错词）
        confusablesData.value = null;
        confusablesError.value = '';
        confusablesLoading.value = false;
    };

    return {
        confusablesData: confusablesData,
        confusablesLoading: confusablesLoading,
        confusablesError: confusablesError,
        confusablesGroups: confusablesGroups,
        confusablesCounts: confusablesCounts,
        confusablesTotal: confusablesTotal,
        confusablesUnavailable: confusablesUnavailable,
        confusablesReasonText: confusablesReasonText,
        confusablesHiddenText: confusablesHiddenText,
        confusablesSortText: confusablesSortText,
        confusablesRules: confusablesRules,
        loadConfusables: loadConfusables,
        resetConfusables: resetConfusables
    };
};
