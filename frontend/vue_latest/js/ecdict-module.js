/**
 * ecdict-module.js（V11.37）—— ECDICT 补充信息
 *
 * 主库有四块缺得厉害：音标只有 5.88%、**一张屈折表都没有**（搜 went 落不到 go）、
 * 中文释义完全依赖在线翻译接口（503 时整块空白）、没有任何难度分层。
 * 这一屏用 ECDICT（MIT，77 万条）把这四块补上。
 *
 * 数据来自独立小库 `data/ecdict.db`，接口 `/api/word/<w>/reference`。
 *
 * 三条必须守住的边界：
 *
 * 1. **音标不是 IPA**。后端给的是 ECDICT 的英式 **ASCII 记法**（`'dikʃәnәri`，
 *    `'` 是重音、`:` 是长音），与主库 `words.pronunciation` 的真 IPA
 *    （`/ˈdɪk.ʃə.nə.ɹi/`）不是同一种东西。所以这里**单独一块**显示，并把
 *    `phoneticScheme` 一起显示出来 —— 绝不并进主音标那一个字段。
 * 2. **排名不是频次**。`ranks.bnc` / `ranks.frq` 是排名（越小越常见），
 *    不是出现次数。文案必须说清「越小越常见」，否则会和 Brown 的 count 混淆。
 * 3. **标签文字全部由后端下发**（`tags[].label`）。前端不存
 *    「gre→GRE / cet4→四级」这张表 —— 与 V11.34 词性表、V11.35 语域表、
 *    V11.36 门槛同一条规矩（铁律 12）。`label` 为 null 时降级显示原始 code，
 *    那不是第二份映射表，是把「后端也不认识这个标签」如实露出来。
 *
 * 降级：库没建时后端返回 `available:false`，只提示一句；查不到就显示
 * 「ECDICT 里没有这个词」，不伪装成「没有补充信息」。
 */
window.createEcdictModule = function(ctx) {
    var _seq = createSeqTicket();             // V11.127：换词竞态票据（说明见 utils.js）

    var ecdict = ctx.ecdict;                  // 接口原样响应
    var ecdictLoading = ctx.ecdictLoading;
    var ecdictError = ctx.ecdictError;
    var ecdictWord = ctx.ecdictWord;          // 这份数据属于哪个词（防旧词数据串台）

    var _arr = function(list) { return Array.isArray(list) ? list : []; };
    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    var loadEcdict = function(word) {
        var w = (word || (ctx.searchWord && ctx.searchWord.value) || '').trim().toLowerCase();
        if (!w) return Promise.resolve(null);
        var ticket = _seq.next();             // 领票：此前在途的请求就地作废
        ecdictLoading.value = true;
        ecdictError.value = '';
        return fetch('/api/word/' + encodeURIComponent(w) + '/reference')
            .then(function(r) { return _json(r); })
            .then(function(d) {
                if (_seq.isStale(ticket)) return null;   // 迟到的旧响应：不写任何状态
                ecdict.value = d || {};
                ecdictWord.value = w;
                ecdictLoading.value = false;
                return d;
            })
            .catch(function(e) {
                if (_seq.isStale(ticket)) return null;   // 旧请求的失败不许写成新词的错误
                // 网络失败不能显示成「没有补充信息」—— 那会让用户以为 ECDICT 里就是没有
                ecdict.value = {};
                ecdictWord.value = w;
                ecdictLoading.value = false;
                ecdictError.value = 'ECDICT 补充信息查询失败：' + (e && e.message ? e.message : e);
                return null;
            });
    };

    var resetEcdict = function() {
        ecdict.value = {};
        ecdictWord.value = '';
        ecdictError.value = '';
        ecdictLoading.value = false;
    };

    var ecdictMatchesWord = Vue.computed(function() {
        var d = ecdict.value || {};
        var w = (ctx.searchWord && ctx.searchWord.value || '').trim().toLowerCase();
        return !!(d.word && w && d.word === w);
    });

    var ecdictAvailable = Vue.computed(function() {
        return (ecdict.value || {}).available === true;
    });

    var ecdictFound = Vue.computed(function() {
        return (ecdict.value || {}).found === true;
    });

    var ecdictPhonetic = Vue.computed(function() {
        return (ecdict.value || {}).phonetic || '';
    });

    // 音标体系的说明文字由后端下发，前端不硬编码「英式 / ASCII」这些字
    var ecdictPhoneticScheme = Vue.computed(function() {
        return (ecdict.value || {}).phonetic_scheme || '';
    });

    // 这条音标是不是没规范化的原始串（全库只有 23 条，形态是别的词典条目
    // 被整段抓进来：`'/ˈkə:rmədi:/'`、`'英 [bəˈru:k] 美 [...]'`）。判据在后端。
    var ecdictRawPhonetic = Vue.computed(function() {
        return (ecdict.value || {}).phonetic_raw === true;
    });

    var ecdictTrans = Vue.computed(function() {
        return _arr((ecdict.value || {}).translation);
    });

    var ecdictDefs = Vue.computed(function() {
        return _arr((ecdict.value || {}).definition);
    });

    var ecdictTags = Vue.computed(function() {
        return _arr((ecdict.value || {}).tags);
    });

    var ecdictRanks = Vue.computed(function() {
        return (ecdict.value || {}).ranks || { bnc: null, frq: null };
    });

    var ecdictCollins = Vue.computed(function() {
        return (ecdict.value || {}).collins || 0;
    });

    var ecdictOxford = Vue.computed(function() {
        return (ecdict.value || {}).oxford === true;
    });

    var ecdictInfl = Vue.computed(function() {
        return (ecdict.value || {}).infl || { as_lemma: [], as_form: [] };
    });

    // 「这个词是别人的变形」—— 查 went 时最重要的一条：它是 go 的过去式。
    // 取第一条（同形多义时后端按 lemma 排序，第一条最常用）。
    var ecdictInflectedFrom = Vue.computed(function() {
        var lst = _arr(ecdictInfl.value.as_form);
        return lst.length ? lst[0] : null;
    });

    var ecdictAsLemma = Vue.computed(function() {
        return _arr(ecdictInfl.value.as_lemma);
    });

    // 面板里到底有没有东西可显示（音标 / 中文 / 屈折 / 标签 / 排名，任一即可）
    var ecdictHasContent = Vue.computed(function() {
        var d = ecdict.value || {};
        if (!d.found) return false;
        return !!(d.phonetic || _arr(d.translation).length || _arr(d.definition).length ||
                  _arr(d.tags).length || _arr((d.infl || {}).as_lemma).length ||
                  _arr((d.infl || {}).as_form).length ||
                  (d.ranks && (d.ranks.bnc || d.ranks.frq)) || d.collins || d.oxford);
    });

    // 三种空状态文案不同：库没建 / 词不在 ECDICT / 在但只有屈折没有正文
    var ecdictEmptyReason = Vue.computed(function() {
        var d = ecdict.value || {};
        if (!d || !d.word) return '';
        // V11.60：库可能是**被启动参数关掉**的（reason='db-off'），不许说成「没建」
        if (d.available === false) return d.reason === 'db-off' ? 'db-off' : 'db-missing';
        if (d.found === false) return d.reason || 'no-entry';
        if (d.reason === 'inflection-only') return 'inflection-only';
        return '';
    });

    var ecdictStats = Vue.computed(function() {
        return (ecdict.value || {}).stats || {
            rows: 0, inflections: 0, dangling: 0, source: '', source_sha256: '', built_at: ''
        };
    });

    // 排名文案：**越小越常见**，这个方向必须写在徽标里，否则会被当成频次
    var ecdictRankText = function(rank) {
        if (!rank) return '';
        return '#' + Number(rank).toLocaleString('en-US');
    };

    return {
        loadEcdict: loadEcdict,
        resetEcdict: resetEcdict,
        ecdictMatchesWord: ecdictMatchesWord,
        ecdictAvailable: ecdictAvailable,
        ecdictFound: ecdictFound,
        ecdictPhonetic: ecdictPhonetic,
        ecdictPhoneticScheme: ecdictPhoneticScheme,
        ecdictRawPhonetic: ecdictRawPhonetic,
        ecdictTrans: ecdictTrans,
        ecdictDefs: ecdictDefs,
        ecdictTags: ecdictTags,
        ecdictRanks: ecdictRanks,
        ecdictCollins: ecdictCollins,
        ecdictOxford: ecdictOxford,
        ecdictAsLemma: ecdictAsLemma,
        ecdictInflectedFrom: ecdictInflectedFrom,
        ecdictHasContent: ecdictHasContent,
        ecdictEmptyReason: ecdictEmptyReason,
        ecdictStats: ecdictStats,
        ecdictRankText: ecdictRankText,
    };
};
