/**
 * uspron-module.js（V11.41）—— 美式读音（CMUdict）
 *
 * 主库 `words.pronunciation` 只有 5.88%，ECDICT 那份（V11.37）以**英式**为主，
 * 而且 ECDICT 有音标的条目里只有 23.13% 能在 CMUdict 找到 —— 两份互为补充。
 * 这一行的作用是**第二套体系**：美式 IPA。
 *
 * 数据来自独立小库 `data/cmudict.db`，接口 `/api/word/<w>/pron-us`。
 *
 * 四条必须守住的边界：
 *
 * 1. **前端不懂 ARPAbet**。接口只出转写后的 IPA —— 前端**一处音素表都没有**
 *    （没有 `IH1→ɪ` 这类映射），也没机会把 `D IH1 K SH AH0 N EH2 R IY0`
 *    显示成一个「读音」（铁律 12：映射表归后端）。
 * 2. **不冒充英式**。这一行永远带 `scheme_short`（「美式」）标记，与上面
 *    ECDICT 那行（英式混排记法）并列，**不合并成一个字段**。
 * 3. **多读音全部显示**。`read` 现在时 `/ˈɹid/` / 过去式 `/ˈɹɛd/`，
 *    `the` 三套 —— 只显示第一条会让用户以为只有一种读法。
 *    多余的那几条收在「另有 N 种」里，N 是真数（不写死）。
 * 4. **重音说明由后端下发**。`stress_note` 解释「复合词会显示两个 ˈ」，
 *    前端不自己编这句话。
 *
 * 降级：库没建时后端给 `available:false` + `reason:'db-missing'`，
 * 只提示一句「还没构建」；查不到就显示「CMUdict 里没有这个词」，
 * 不伪装成「这个词没有读音」。
 */
window.createUsPronModule = function(ctx) {
    var _seq = createSeqTicket();               // V11.127：换词竞态票据（说明见 utils.js）

    var usPron = ctx.usPron;                    // 接口原样响应
    var usPronLoading = ctx.usPronLoading;
    var usPronError = ctx.usPronError;
    var usPronWord = ctx.usPronWord;            // 这份数据属于哪个词（防旧词数据串台）

    var _arr = function(list) { return Array.isArray(list) ? list : []; };
    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    var loadUsPron = function(word) {
        var w = (word || (ctx.searchWord && ctx.searchWord.value) || '').trim().toLowerCase();
        if (!w) return Promise.resolve(null);
        var ticket = _seq.next();               // 领票：此前在途的请求就地作废
        usPronLoading.value = true;
        usPronError.value = '';
        return fetch('/api/word/' + encodeURIComponent(w) + '/pron-us')
            .then(function(r) { return _json(r); })
            .then(function(d) {
                if (_seq.isStale(ticket)) return null;   // 迟到的旧响应：不写任何状态
                usPron.value = d || {};
                usPronWord.value = w;
                usPronLoading.value = false;
                return d;
            })
            .catch(function(e) {
                if (_seq.isStale(ticket)) return null;   // 旧请求的失败不许写成新词的错误
                // 网络失败不能显示成「没有美式读音」—— 那会让人以为 CMUdict 里就是没有
                usPron.value = {};
                usPronWord.value = w;
                usPronLoading.value = false;
                usPronError.value = '美式读音查询失败：' + (e && e.message ? e.message : e);
                return null;
            });
    };

    var resetUsPron = function() {
        usPron.value = {};
        usPronWord.value = '';
        usPronError.value = '';
        usPronLoading.value = false;
    };

    var usPronMatchesWord = Vue.computed(function() {
        var d = usPron.value || {};
        var w = (ctx.searchWord && ctx.searchWord.value || '').trim().toLowerCase();
        return !!(d.word && w && d.word === w);
    });

    var usPronAvailable = Vue.computed(function() {
        return (usPron.value || {}).available === true;
    });

    var usPronFound = Vue.computed(function() {
        return (usPron.value || {}).found === true;
    });

    // 第一条读音（源文件里的首条）。带斜杠，直接显示。
    var usPronIpa = Vue.computed(function() {
        return (usPron.value || {}).ipa || '';
    });

    // V11.123：首条读音的**音节切分**（着色用）。每项 `{ipa, stress}`，
    // `stress` 是后端给的语义 token（primary / secondary / none），
    // 前端只拿它选 CSS 类，**不存「primary→主重音」这种文案表**（铁律 12）。
    var usPronSyllables = Vue.computed(function() {
        return _arr((usPron.value || {}).syllables);
    });

    var usPronSyllableCount = Vue.computed(function() {
        var d = usPron.value || {};
        return d.syllable_count || _arr(d.syllables).length;
    });

    // 档位 → 中文文案，**由后端下发**（`stress_labels`）。查不到就退化成 token 本身，
    // 不在这里硬写字面量。
    var usPronStressLabels = Vue.computed(function() {
        var m = (usPron.value || {}).stress_labels;
        return (m && typeof m === 'object') ? m : {};
    });

    var usPronStressLabel = function(stress) {
        var m = usPronStressLabels.value || {};
        return m[stress] || stress || '';
    };

    // 音节切分来源说明（为什么这不是词典标注的音节边界）—— 后端下发。
    var usPronSyllableNote = Vue.computed(function() {
        return (usPron.value || {}).syllable_note || '';
    });

    // 除第一条以外的读法（`read` / `the` / `a` 这类）。
    // 只取 `variant > 0` 的，不按数组下标猜。
    var usPronOthers = Vue.computed(function() {
        var lst = _arr((usPron.value || {}).readings);
        return lst.filter(function(r) { return r && r.variant > 0 && r.ipa; });
    });

    var usPronCount = Vue.computed(function() {
        var d = usPron.value || {};
        return d.count || _arr(d.readings).length;
    });

    // 体系名（长 / 短）都来自后端：前端不许自己写「美式 IPA 三级重音」这种话
    var usPronScheme = Vue.computed(function() {
        return (usPron.value || {}).scheme || '';
    });

    var usPronSchemeShort = Vue.computed(function() {
        return (usPron.value || {}).scheme_short || '';
    });

    // 重音说明（为什么复合词会有两个 ˈ）。后端下发，前端只负责显示。
    var usPronStressNote = Vue.computed(function() {
        return (usPron.value || {}).stress_note || '';
    });

    // 这一行到底有没有东西可显示
    var usPronHasContent = Vue.computed(function() {
        var d = usPron.value || {};
        return !!(d.found && d.ipa);
    });

    // 三种空状态分开：库没建 / 词不在库里 / 条目坏行
    var usPronEmptyReason = Vue.computed(function() {
        var d = usPron.value || {};
        if (!d || !d.word) return '';
        // V11.60：库可能是**被启动参数关掉**的（reason='db-off'），不许说成「没建」
        if (d.available === false) return d.reason === 'db-off' ? 'db-off' : 'db-missing';
        if (d.found === false) return d.reason || 'no-entry';
        return '';
    });

    var usPronStats = Vue.computed(function() {
        return (usPron.value || {}).stats || {
            words: 0, entries: 0, variants: 0, dual_primary: 0,
            no_stress: 0, source: '', license: '', built_at: ''
        };
    });

    return {
        loadUsPron: loadUsPron,
        resetUsPron: resetUsPron,
        usPronMatchesWord: usPronMatchesWord,
        usPronAvailable: usPronAvailable,
        usPronFound: usPronFound,
        usPronIpa: usPronIpa,
        usPronSyllables: usPronSyllables,
        usPronSyllableCount: usPronSyllableCount,
        usPronStressLabels: usPronStressLabels,
        usPronStressLabel: usPronStressLabel,
        usPronSyllableNote: usPronSyllableNote,
        usPronOthers: usPronOthers,
        usPronCount: usPronCount,
        usPronScheme: usPronScheme,
        usPronSchemeShort: usPronSchemeShort,
        usPronStressNote: usPronStressNote,
        usPronHasContent: usPronHasContent,
        usPronEmptyReason: usPronEmptyReason,
        usPronStats: usPronStats,
    };
};
