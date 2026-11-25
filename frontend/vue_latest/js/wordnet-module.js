/**
 * wordnet-module.js（V11.40）—— 词网义项（Open English WordNet 2025）
 *
 * 主库的反义 / 领域 / 例句全部挂在**词形文本**上（`relations.word`），
 * 所以查 `buy` 的反义会拿到 `cheap` —— 那是「便宜地买」这个副词义项的反义，
 * 而不是「购买」这个动词义项的反义 `sell`。不是数据错，是**结构上丢了义项边界**。
 * 词网的 synset 天生带这条边界，这一屏把它补上。
 *
 * 数据来自独立小库 `data/oewn.db`，接口 `/api/word/<w>/wordnet`。
 *
 * 五条必须守住的边界：
 *
 * 1. **不做「主库义项 → synset」的对齐**。两套义项**并列展示**、各自标来源：
 *    上面那块是 Wiktionary 的释义，这一块是 WordNet 的 synset。
 *    一旦按相似度猜对齐，错了就是把 A 义项的关系挂到 B 义项上，比现在更难发现。
 * 2. **offset 不下发，也不许前端猜**。WNDB 的 offset 是文件字节偏移，
 *    词网重排就变（拿它跟 SentiWordNet 对齐只中 0.005%）。列表 key 用 `senseKey`。
 * 3. **义项序号不是全局唯一的**。形容词主体 / 卫星各从 1 开始，卫星还按 head
 *    分组 —— `cosy` 有两个「义项 1」。所以 `head` 非空时必须一起显示，
 *    否则界面上会出现两条一模一样的「义项 1」。
 * 4. **截断要报数**（`total > shown`），不许悄悄只显示前 30 条。
 * 5. **词性中文 / 领域类别中文全部由后端下发**（`posLabel` / `domains[].kindLabel`），
 *    前端不存任何映射表（铁律 12 / 规则 17）。
 *
 * 降级：库没建 → `available:false`，只提示一句；词不在词网（12.7 万词形，
 * 全量覆盖 5.25%）→ 说明「词网没收录这个词」，**不写成「这个词没有义项」**。
 */
window.createWordnetModule = function(ctx) {
    var _seq = createSeqTicket();           // V11.127：换词竞态票据（说明见 utils.js）

    var wordnet = ctx.wordnet;              // 接口原样响应
    var wordnetLoading = ctx.wordnetLoading;
    var wordnetError = ctx.wordnetError;
    var wordnetWord = ctx.wordnetWord;      // 这份数据属于哪个词（防旧词数据串台）

    var _arr = function(list) { return Array.isArray(list) ? list : []; };
    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    var loadWordnet = function(word) {
        var w = (word || (ctx.searchWord && ctx.searchWord.value) || '').trim().toLowerCase();
        if (!w) return Promise.resolve(null);
        var ticket = _seq.next();           // 领票：此前在途的请求就地作废
        wordnetLoading.value = true;
        wordnetError.value = '';
        return fetch('/api/word/' + encodeURIComponent(w) + '/wordnet')
            .then(function(r) { return _json(r); })
            .then(function(d) {
                if (_seq.isStale(ticket)) return null;   // 迟到的旧响应：不写任何状态
                wordnet.value = d || {};
                wordnetWord.value = w;
                wordnetLoading.value = false;
                return d;
            })
            .catch(function(e) {
                if (_seq.isStale(ticket)) return null;   // 旧请求的失败不许写成新词的错误
                // 网络失败不许显示成「词网没收录」—— 那会让用户以为 WordNet 里没有
                wordnet.value = {};
                wordnetWord.value = w;
                wordnetLoading.value = false;
                wordnetError.value = '词网义项查询失败：' + (e && e.message ? e.message : e);
                return null;
            });
    };

    var resetWordnet = function() {
        wordnet.value = {};
        wordnetWord.value = '';
        wordnetError.value = '';
        wordnetLoading.value = false;
    };

    var wordnetMatchesWord = Vue.computed(function() {
        var d = wordnet.value || {};
        var w = (ctx.searchWord && ctx.searchWord.value || '').trim().toLowerCase();
        return !!(d.word && w && d.word === w);
    });

    var wordnetAvailable = Vue.computed(function() {
        return (wordnet.value || {}).available === true;
    });

    var wordnetFound = Vue.computed(function() {
        return (wordnet.value || {}).found === true;
    });

    var wordnetSenses = Vue.computed(function() {
        return _arr((wordnet.value || {}).senses);
    });

    var wordnetStats = Vue.computed(function() {
        return (wordnet.value || {}).stats || {
            synsets: 0, lemmas: 0, senses: 0, antonyms: 0, examples: 0, domains: 0
        };
    });

    // 三种空状态文案不同：库没建 / 词网没收录 / 查到了但库自相矛盾
    var wordnetEmptyReason = Vue.computed(function() {
        var d = wordnet.value || {};
        if (!d || !d.word) return '';
        // V11.60：库可能是**被启动参数关掉**的（reason='db-off'），不许说成「没建」
        if (d.available === false) return d.reason === 'db-off' ? 'db-off' : 'db-missing';
        if (d.found === false) return d.reason || 'not-found';
        return '';
    });

    // 截断必须报数（规则 15）。后端已算好 truncated，这里只负责显示。
    var wordnetTruncated = Vue.computed(function() {
        var d = wordnet.value || {};
        return d.truncated === true;
    });

    var wordnetTotal = Vue.computed(function() {
        var d = wordnet.value || {};
        return d.total || 0;
    });

    var wordnetShown = Vue.computed(function() {
        var d = wordnet.value || {};
        return d.shown || 0;
    });

    // 列表 key：**用 senseKey，不用 offset**（offset 是文件字节偏移，跨版本会变）
    var wordnetSenseKey = function(s) {
        return (s && s.sense_key) || '';
    };

    // 词性徽标：中文由后端下发；卫星义项另加标记 —— 不标的话界面上会出现
    // 两条都叫「形容词 义项 1」的行（`cosy` 就是这样）
    var wordnetPosText = function(s) {
        if (!s) return '';
        var label = s.pos_label || s.pos || '';
        return s.satellite ? (label + '（卫星）') : label;
    };

    // 义项序号：有 head 时必须带出来（`cosy` 的「义项 1」有 comfortable / close 两组）
    var wordnetSenseNoText = function(s) {
        if (!s || !s.sense_no) return '';
        return '义项 ' + s.sense_no;
    };

    var wordnetHeadText = function(s) {
        return (s && s.head) ? ('（' + s.head + ' 组）') : '';
    };

    // 反义徽标：「sell（动词义项 1）」—— 义项号缺失时只显示词与词性，
    // **不要编一个 0 或 1 出来**（V11.39 的教训：查不到不许写 0）
    var wordnetAntText = function(a) {
        if (!a || !a.word) return '';
        var parts = [a.word];
        if (a.pos_label) parts.push(a.pos_label);
        if (a.sense_no) parts.push('义项 ' + a.sense_no);
        return parts.join(' · ');
    };

    var wordnetHasContent = Vue.computed(function() {
        var d = wordnet.value || {};
        if (!d.found) return false;
        return _arr(d.senses).length > 0;
    });

    // 说明文字由后端下发（id_note / sense_no_note 是库的口径说明，不是前端文案）
    var wordnetIdNote = Vue.computed(function() {
        return (wordnet.value || {}).id_note || '';
    });

    var wordnetSenseNoNote = Vue.computed(function() {
        return (wordnet.value || {}).sense_no_note || '';
    });

    return {
        loadWordnet: loadWordnet,
        resetWordnet: resetWordnet,
        wordnetMatchesWord: wordnetMatchesWord,
        wordnetAvailable: wordnetAvailable,
        wordnetFound: wordnetFound,
        wordnetSenses: wordnetSenses,
        wordnetStats: wordnetStats,
        wordnetEmptyReason: wordnetEmptyReason,
        wordnetTruncated: wordnetTruncated,
        wordnetTotal: wordnetTotal,
        wordnetShown: wordnetShown,
        wordnetSenseKey: wordnetSenseKey,
        wordnetPosText: wordnetPosText,
        wordnetSenseNoText: wordnetSenseNoText,
        wordnetHeadText: wordnetHeadText,
        wordnetAntText: wordnetAntText,
        wordnetHasContent: wordnetHasContent,
        wordnetIdNote: wordnetIdNote,
        wordnetSenseNoNote: wordnetSenseNoNote,
    };
};
