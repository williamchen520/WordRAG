/**
 * collocation-module.js（V11.36）—— 搭配网络
 *
 * 「这个词怎么用」是查词典时最想知道、而释义与关系词都答不上的问题。
 * 释义告诉你 take 是「拿」，但不会告诉你 take place / take care / take advantage of；
 * 关系词给的是同义反义，也不给搭配。这一屏补的就是这一块。
 *
 * 数据来自独立小库 `data/collocations.db`（Brown 语料 100 万词符、窗口 ±4、句内），
 * 接口 `/api/word/<w>/collocations`。**门槛全部由后端给**（`stats.window` /
 * `stats.min_count` / `stats.corpus_tokens`），前端不存任何阈值 —— 与 V11.34 的
 * 「词性表只许有一份」、V11.35 的「语域收敛表只许有一份」同一条规矩。
 *
 * 三件事：
 * 1. 左 / 右两侧，各分「实词」与「介词·小品词」两组（后端已按次排好序）；
 * 2. 每条都带 **共现次数** —— 这是用户判断可信度的唯一依据，不许藏；
 * 3. **被隐藏的条目要报数**（`pairs_total - shown`）：覆盖不到就直说，不装作没有。
 *
 * 降级：搭配库是可重建的派生物（`data_processing/build_collocations.py --apply`）。
 * 库没建时后端返回 `available:false`，本模块只提示一句，不报错、不影响别的面板。
 *
 * V11.38 加了**极性**与**语义韵**（数据来自 `data/polarity.db`，SentiWordNet 3.0）：
 * - 每条**实词**搭配后面标它的褒贬值（`+0.65` / `-0.56`），介词/小品词不标
 *   （它们本来没有褒贬，标一个「未收录」只是噪音）；
 * - 底部给「语义韵」——**必须写成「搭配倾向」**。语义韵问的是「这个词喜欢
 *   跟褒义词还是贬义词一起出现」，**不是「这个词自己是褒是贬」**：`bad` 的
 *   语义韵 ≈ +0.03，因为它最高频的搭配是 `good`（`good or bad` 对举）。
 *   文案写错一个词，整块信息就被读反了。
 * - 三档分工：`polarity`（单条搭配词）/ `prosody.score`（全量汇总）/ 证据量
 *   （`evidence_tokens` / `evidence_share`）。**分数永远和证据一起显示**，
 *   否则用户会把「2 个搭配词算出来的数」当成「这个词的属性」。
 *
 * V11.124 加了**语境例句**（`example_stats`，句子来自 `oewn.db`）：
 * - 搭配库**只存共现次数，没有语料原句**。真句子只能去词网借，但词网例句挂在义项上，
 *   不一定含这个词、更不一定含那条搭配词。
 * - 所以口径是**只认同一句里同时出现中心词与该搭配词**。只含搭配词的那是「搭配词自己
 *   的义项例句」，拿它冒充共现证据就是编 —— 宁可如实报「没有」。
 * - 空状态必须分四种说清（库不可用 / 词没收录 / 义项无例句 / 有句子但没匹配上），
 *   第四种是**有意的严格口径**，不是缺数据。
 */
window.createCollocationModule = function(ctx) {
    // V11.127：搭配与共现是**并行、彼此独立**的两条请求链，必须各用一张票 ——
    // 共用一张会互相作废，表现为「只有一个面板出得来数据」。
    var _collocSeq = createSeqTicket();
    var _coocSeq = createSeqTicket();

    var collocations = ctx.collocations;      // 接口原样响应
    var collocLoading = ctx.collocLoading;
    var collocError = ctx.collocError;
    var collocWord = ctx.collocWord;          // 这份数据属于哪个词（防止旧词数据串台）
    // V11.45：共现网络 —— 与搭配**同一张表**、同一个降级方式，但是两件事：
    //   搭配 = 「这个词跟谁一起出现」；共现网络 = 「它的搭配词之间谁跟谁抱团」。
    var cooccurrence = ctx.cooccurrence;
    var coocLoading = ctx.coocLoading;
    var coocError = ctx.coocError;
    var coocWord = ctx.coocWord;

    var _picked = function(list) { return Array.isArray(list) ? list : []; };

    var _json = function(resp) {
        return resp.json().catch(function() { return {}; });
    };

    // 空侧：模板里可以直接 v-for，不用到处写 || []
    var emptySide = function() {
        return { content: [], function: [], content_total: 0, function_total: 0 };
    };

    var loadCollocations = function(word) {
        var w = (word || (ctx.searchWord && ctx.searchWord.value) || '').trim().toLowerCase();
        if (!w) return Promise.resolve(null);
        var ticket = _collocSeq.next();       // 领票：此前在途的搭配请求就地作废
        collocLoading.value = true;
        collocError.value = '';
        return fetch('/api/word/' + encodeURIComponent(w) + '/collocations')
            .then(function(r) { return _json(r); })
            .then(function(d) {
                if (_collocSeq.isStale(ticket)) return null;   // 迟到的旧响应：不写任何状态
                // 后端的降级不算错：available=false 是「库还没建」
                collocations.value = d || {};
                collocWord.value = w;
                collocLoading.value = false;
                return d;
            })
            .catch(function(e) {
                if (_collocSeq.isStale(ticket)) return null;   // 旧请求的失败不许写成新词的错误
                // 网络/解析失败才是错 —— 静默成「没有搭配」会让用户以为数据就是这样
                collocations.value = {};
                collocWord.value = w;
                collocLoading.value = false;
                collocError.value = '搭配查询失败：' + (e && e.message ? e.message : e);
                return null;
            });
    };

    var resetCollocations = function() {
        collocations.value = {};
        collocWord.value = '';
        collocError.value = '';
        collocLoading.value = false;
        cooccurrence.value = {};
        coocWord.value = '';
        coocError.value = '';
        coocLoading.value = false;
    };

    var loadCooccurrence = function(word) {
        var w = (word || (ctx.searchWord && ctx.searchWord.value) || '').trim().toLowerCase();
        if (!w) return Promise.resolve(null);
        var ticket = _coocSeq.next();         // 领票：此前在途的共现请求就地作废
        coocLoading.value = true;
        coocError.value = '';
        return fetch('/api/word/' + encodeURIComponent(w) + '/cooccurrence')
            .then(function(r) { return _json(r); })
            .then(function(d) {
                if (_coocSeq.isStale(ticket)) return null;      // 迟到的旧响应：不写任何状态
                cooccurrence.value = d || {};
                coocWord.value = w;
                coocLoading.value = false;
                return d;
            })
            .catch(function(e) {
                if (_coocSeq.isStale(ticket)) return null;      // 旧请求的失败不许写成新词的错误
                cooccurrence.value = {};
                coocWord.value = w;
                coocLoading.value = false;
                coocError.value = '共现网络查询失败：' + (e && e.message ? e.message : e);
                return null;
            });
    };

    var coocMatchesWord = Vue.computed(function() {
        var d = cooccurrence.value || {};
        return !!d.word && d.word === (ctx.searchWord && ctx.searchWord.value || '').trim().toLowerCase();
    });

    var coocAvailable = Vue.computed(function() {
        return !!(cooccurrence.value || {}).available;
    });

    var coocFound = Vue.computed(function() {
        var d = cooccurrence.value || {};
        return !!d.available && !!d.found && ((d.edges || []).length > 0);
    });

    var coocStats = Vue.computed(function() {
        var d = cooccurrence.value || {};
        return d.stats || {};
    });

    var coocEdges = Vue.computed(function() {
        return _picked((cooccurrence.value || {}).edges);
    });

    // 每条边把「凭什么说它们抱团」显示出来：PMI 是强度、**次数是证据量**，
    // 两个都必须出现 —— 只有 PMI 会让「共现 2 次」和「共现 30 次」长得一样。
    var coocEdgeTitle = function(e) {
        if (!e) return '';
        return '在 ±' + (coocStats.value.window || 0) + ' 词窗口内共现 ' + e.count
            + ' 次，PMI ' + e.pmi + '（越高说明这两个词越抱团）';
    };

    // 节点只取**确实连着边的**那些：孤立点列出来只会让「网络」变成一张词表
    var coocLinkedNodes = Vue.computed(function() {
        var d = cooccurrence.value || {};
        var es = _picked(d.edges);
        var ns = _picked(d.nodes);
        var used = {};
        es.forEach(function(e) { used[e.source] = true; used[e.target] = true; });
        return ns.filter(function(n) { return used[n.word]; });
    });

    var coocEmptyReason = Vue.computed(function() {
        var d = cooccurrence.value || {};
        // V11.60：库可能是**被启动参数关掉**的，不许说成「没建」
        if (!d.available) return d.reason === 'db-off' ? 'db-off' : 'db-missing';
        if (!d.found) return d.reason || 'no-data';
        return '';
    });

    var coocEmptyText = Vue.computed(function() {
        var r = coocEmptyReason.value;
        var d = cooccurrence.value || {};
        if (r === 'db-missing') return '搭配库尚未构建，共现网络随它一起不可用';
        if (r === 'db-off') return '搭配库已用启动参数 --colloc-db off 关闭，共现网络随它一起不可用';
        if (r === 'meta-broken') return '搭配库缺 meta 门槛键，拒绝用默认值猜口径';
        if (r === 'too-few-nodes') {
            return '「' + (d.word || '') + '」的实词搭配词不足 2 个，凑不出网络';
        }
        if (r === 'no-data') {
            return '语料里没有「' + (d.word || '') + '」够门槛的搭配，'
                + '共现网络建在搭配之上，也就没有';
        }
        return '';
    });

    // 隐藏必须报数（铁律 2）：滤掉的弱边、截断的节点/边都要说出来
    var coocHiddenText = Vue.computed(function() {
        var s = coocStats.value;
        var parts = [];
        if (s.nodes_total > s.nodes_shown) {
            parts.push('一阶搭配词 ' + s.nodes_total + ' 个，取前 ' + s.nodes_shown + ' 个');
        }
        if (s.edges_total > s.edges_shown) {
            parts.push('边 ' + s.edges_total + ' 条，显示 ' + s.edges_shown + ' 条');
        }
        if (s.dropped_low_pmi > 0) {
            parts.push('滤掉 ' + s.dropped_low_pmi + ' 条弱边（PMI < ' + s.min_pmi + '）');
        }
        return parts.join(' · ');
    });

    // 密度：节点之间实际连了多少 —— 太高说明是一坨没结构的团，太低说明是散点
    var coocDensityText = Vue.computed(function() {
        var s = coocStats.value;
        if (typeof s.density !== 'number') return '';
        return Math.round(s.density * 100) + '%';
    });

    // 当前词的数据是否就是这次查的词（避免上一位用户的残留数据被当成本词的数据）
    var collocMatchesWord = Vue.computed(function() {
        var d = collocations.value || {};
        var w = (ctx.searchWord && ctx.searchWord.value || '').trim().toLowerCase();
        return !!(d.word && w && d.word === w);
    });

    var collocAvailable = Vue.computed(function() {
        var d = collocations.value || {};
        return d.available === true;
    });

    var collocFound = Vue.computed(function() {
        var d = collocations.value || {};
        return d.found === true;
    });

    var collocLeft = Vue.computed(function() {
        var d = collocations.value || {};
        return d.left || emptySide();
    });

    var collocRight = Vue.computed(function() {
        var d = collocations.value || {};
        return d.right || emptySide();
    });

    var collocStats = Vue.computed(function() {
        return (collocations.value && collocations.value.stats) || {
            pairs_total: 0, shown: 0, content_total: 0, function_total: 0,
            dropped_low_pmi: 0, limit: 0, window: 0, min_count: 0,
            corpus: '', corpus_files: 0, corpus_tokens: 0, built_at: ''
        };
    });

    // V11.46：语料名**只能来自后端 meta**（`brown.zip` / `brown.zip+OANC`）。
    // 模板里原先写死「Brown 1160 万词符」—— V11.42 把语料换成 Brown+OANC 之后，
    // 那个字面量就成了假话（而且和同一页词族徽章的「Brown + OANC」自相矛盾）。
    // 与「门槛随库存、代码不写第二份」（铁律 18）同源。
    var collocCorpusLabel = Vue.computed(function() {
        return collocStats.value.corpus || '搭配语料';
    });

    // 后端明确给出的「库没建」/「这个词在语料里没有够门槛的搭配」两种空状态，
    // 提示语必须不一样 —— 前者要做一次构建，后者是这个词的正常情况。
    var collocEmptyReason = Vue.computed(function() {
        var d = collocations.value || {};
        if (!d || !d.word) return '';
        // V11.60：同 coocEmptyReason —— 关掉 ≠ 没建
        if (d.available === false) return d.reason === 'db-off' ? 'db-off' : 'db-missing';
        if (d.found === false) return d.reason || 'no-data';
        return '';
    });

    var collocHidden = Vue.computed(function() {
        var s = collocStats.value;
        var n = (s.pairs_total || 0) - (s.shown || 0);
        return n > 0 ? n : 0;
    });

    // 一侧全空（两组都空）时为 true，模板据此隐藏整个方向，不留下空标题
    var collocSideEmpty = function(side) {
        var s = side === 'left' ? collocLeft.value : collocRight.value;
        return _picked(s.content).length === 0 && _picked(s.function).length === 0;
    };

    // 共现次数的可信度说明：1 次不显示（门槛通常是 2），2 次标「弱」
    var collocStrength = function(count) {
        if (count >= 20) return 'strong';
        if (count >= 5) return 'mid';
        return 'weak';
    };

    // ---------------- V11.38 极性 / 语义韵 ----------------

    // 单条极性的分档：只在这里定义一次（前端不存任何「词 → 褒贬」的表，
    // 那些中文标签与阈值全部由后端下发或在此处单点定义）。
    var POLARITY_STRONG = 0.15;

    var collocProsody = Vue.computed(function() {
        return (collocations.value && collocations.value.prosody) || {
            score: null, evidence_tokens: 0, total_tokens: 0, evidence_share: 0,
            usable: false, reason: 'no-data', drivers: [],
            min_tokens: 0, min_share: 0,
            covered_words: 0, thin_words: 0, objective_words: 0, unknown_words: 0
        };
    });

    var collocProsodyUsable = Vue.computed(function() {
        var p = collocProsody.value;
        return !!(p && p.usable === true && typeof p.score === 'number');
    });

    // 分数文字：三位小数带符号。**不可用时返回空串**，由模板走另一条分支，
    // 不用 0 冒充（0 在语义韵里是有意义的值：「褒贬互相抵消」）。
    var collocProsodyText = Vue.computed(function() {
        var p = collocProsody.value;
        if (!collocProsodyUsable.value) return '';
        var v = p.score;
        return (v >= 0 ? '+' : '') + v.toFixed(3);
    });

    var collocProsodyLabel = Vue.computed(function() {
        var p = collocProsody.value;
        if (!collocProsodyUsable.value) return '';
        if (p.score >= POLARITY_STRONG) return '偏褒';
        if (p.score <= -POLARITY_STRONG) return '偏贬';
        return '接近中性';
    });

    // 不可用时**说清是哪一种**（三件事不许合并成一个「无数据」）：
    var collocProsodyReason = Vue.computed(function() {
        var p = collocProsody.value;
        if (collocProsodyUsable.value) return '';
        if (p.reason === 'db-missing') return 'db-missing';
        if (p.reason === 'db-off') return 'db-off';
        if (p.reason === 'no-evidence') return 'no-evidence';
        if (p.reason === 'thin-evidence') return 'thin-evidence';
        return p.reason || 'no-data';
    });

    // 中文文案只在这里出现一次（模板里不再写一遍 if/else 长串）
    var collocProsodyReasonText = Vue.computed(function() {
        var p = collocProsody.value;
        if (collocProsodyUsable.value) return '';
        var r = p.reason;
        if (r === 'db-missing') return '极性库尚未构建';
        if (r === 'db-off') return '极性库已用启动参数 --polarity-db off 关闭';
        if (r === 'no-evidence') return '这些搭配词一个都没拿到极性，算不出语义韵';
        if (r === 'thin-evidence') {
            return '证据不足：只有 ' + (p.evidence_tokens || 0) + ' 次搭配带极性'
                + '（需要 ≥' + (p.min_tokens || 0) + ' 次且占 ' + Math.round((p.min_share || 0) * 100) + '% 以上）';
        }
        if (r === 'meta-broken' || (r && r.indexOf('meta-broken') === 0)) {
            return '极性库的 meta 缺门槛键，拒绝用默认值猜口径';
        }
        if (r === 'db-broken') return '极性库读取失败';
        return '这个词在这个库里没有可用的语义韵数据';
    });

    var collocProsodyEvidence = Vue.computed(function() {
        var p = collocProsody.value;
        return {
            tokens: p.evidence_tokens || 0,
            total: p.total_tokens || 0,
            share: p.evidence_share || 0,
            minTokens: p.min_tokens || 0,
            minShare: p.min_share || 0,
            covered: p.covered_words || 0,
            thin: p.thin_words || 0,
            objective: p.objective_words || 0,
            unknown: p.unknown_words || 0
        };
    });

    var collocProsodyDrivers = Vue.computed(function() {
        return _picked(collocProsody.value.drivers);
    });

    // 单条搭配词的极性 → CSS 类。`polarity` 为 null 时按 `reason` 再分三档，
    // 因为「客观词」「证据不足」「未收录」在界面上要长得不一样。
    var collocPolarityClass = function(item) {
        if (!item || typeof item.polarity !== 'number') {
            if (!item || !item.polarity_reason) return '';
            if (item.polarity_reason === 'objective') return 'pol-none';
            if (item.polarity_reason === 'low-share') return 'pol-thin';
            return '';
        }
        if (item.polarity >= POLARITY_STRONG) return 'pol-pos';
        if (item.polarity <= -POLARITY_STRONG) return 'pol-neg';
        return 'pol-mid';
    };

    var collocPolarityText = function(item) {
        if (!item || typeof item.polarity !== 'number') return '';
        return (item.polarity >= 0 ? '+' : '') + item.polarity.toFixed(2);
    };

    // tooltip：把「为什么没有分数」说清楚（用户看得见才叫如实）
    var collocPolarityHint = function(item) {
        if (!item) return '';
        if (typeof item.polarity === 'number') {
            var s = item.polarity_senses;
            var n = (s && s.length === 2) ? (s[0] + '/' + s[1] + ' 个义项有极性') : '';
            return '搭配词本身的褒贬 ' + collocPolarityText(item) + (n ? '（' + n + '）' : '');
        }
        if (item.polarity_reason === 'objective') return '词典收录了这个词，但没给它标褒贬';
        if (item.polarity_reason === 'low-share') {
            var s2 = item.polarity_senses;
            return '只有 ' + (s2 && s2[0]) + '/' + (s2 && s2[1])
                + ' 个义项带极性，不足以代表整词';
        }
        if (item.polarity_reason === 'not-found') return '极性词典没有收录这个词';
        return '';
    };

    // ---------------- V11.124 ⑤ 真共现例句 ----------------

    // 统计原样透传（`rule` 文案由后端给，前端不写第二份 —— 铁律 12）。
    var collocExampleStats = Vue.computed(function() {
        return (collocations.value && collocations.value.example_stats) || {
            rule: '', sentences_scanned: 0, sentences_with_head: 0,
            items_total: 0, items_with_examples: 0, examples_shown: 0,
            hidden: 0, per_item: 0, available: false, oewn_reason: '',
            source: '', truncated_by_oewn: false
        };
    });

    // 只挑**真的有例句**的条目。空数组的条目一律不进模板 ——
    // 那 99% 的情况会让「语境例句」变成一排空行，比不显示更糟。
    // 左右合并成一条列表（不塞进两列的 chips 里）：句子很长，挤在侧栏会断成碎行。
    var collocExampleList = Vue.computed(function() {
        var out = [];
        ['left', 'right'].forEach(function(side) {
            var bucket = side === 'left' ? collocLeft.value : collocRight.value;
            ['content', 'function'].forEach(function(g) {
                _picked(bucket[g]).forEach(function(it) {
                    var texts = _picked(it.examples);
                    if (it && texts.length) {
                        out.push({ word: it.word, side: side, side_label: side === 'left' ? '左' : '右',
                                   count: it.count, examples: texts });
                    }
                });
            });
        });
        return out;
    });

    var collocHasExamples = Vue.computed(function() {
        var s = collocExampleStats.value;
        return (s.items_with_examples || 0) > 0;
    });

    // 「凭什么这里是空的」——**四种原因不许合并**，因为用户要做的事完全不同：
    //   库不可用 → 换部署；词没收录 → 这个词就是没有；义项无例句 → 词网覆盖率问题；
    //   有句子但没匹配上 → 这是**正常且有意的**严格口径，不是缺数据。
    var collocExampleReason = Vue.computed(function() {
        var s = collocExampleStats.value;
        if (!s || !s.rule) return '';
        if (collocHasExamples.value) return '';
        if (s.available === false) return 'db';
        if (s.oewn_reason === 'not-found') return 'not-found';
        if (s.oewn_reason === 'no-examples') return 'no-examples';
        return 'no-match';
    });

    var collocExampleReasonText = Vue.computed(function() {
        var s = collocExampleStats.value;
        var r = collocExampleReason.value;
        var w = collocWord.value || '';
        if (r === 'db') return '词网库不可用，取不到例句';
        if (r === 'not-found') return '词网没有收录「' + w + '」';
        if (r === 'no-examples') return '词网里「' + w + '」的义项都没有例句';
        if (r === 'no-match') {
            return '扫了 ' + (s.sentences_with_head || 0) + ' 句含「' + w
                + '」的句子，没有一句同时出现这些搭配词 —— 搭配库只存共现次数、不存原句，'
                + '这里如实留空，没有拿「义项例句」充数';
        }
        return '';
    });

    // 有例句时的口径说明：规则 + 覆盖（多少条搭配找到了真句子 / 共多少条）。
    var collocExampleCaption = Vue.computed(function() {
        var s = collocExampleStats.value;
        if (!collocHasExamples.value) return '';
        var src = s.source ? s.source : '词网';
        var txt = '例句来自 ' + src + '：' + (s.rule || '');
        txt += '；' + s.items_with_examples + '/' + s.items_total + ' 条搭配找到共现句';
        if (s.sentences_scanned > s.sentences_with_head) {
            txt += '（扫 ' + s.sentences_scanned + ' 句，含中心词 ' + s.sentences_with_head + ' 句）';
        }
        return txt;
    });

    // 被 per_item 截掉的条数也要报（铁律 2）
    var collocExampleHiddenText = Vue.computed(function() {
        var s = collocExampleStats.value;
        if (!(s.hidden > 0)) return '';
        return '另有 ' + s.hidden + ' 条例句未显示（每条搭配最多 ' + s.per_item + ' 句）';
    });

    return {
        loadCollocations: loadCollocations,
        resetCollocations: resetCollocations,
        loadCooccurrence: loadCooccurrence,
        coocMatchesWord: coocMatchesWord,
        coocAvailable: coocAvailable,
        coocFound: coocFound,
        coocEdges: coocEdges,
        coocEdgeTitle: coocEdgeTitle,
        coocLinkedNodes: coocLinkedNodes,
        coocStats: coocStats,
        coocEmptyReason: coocEmptyReason,
        coocEmptyText: coocEmptyText,
        coocHiddenText: coocHiddenText,
        coocDensityText: coocDensityText,
        collocMatchesWord: collocMatchesWord,
        collocAvailable: collocAvailable,
        collocFound: collocFound,
        collocLeft: collocLeft,
        collocRight: collocRight,
        collocStats: collocStats,
        collocCorpusLabel: collocCorpusLabel,
        collocEmptyReason: collocEmptyReason,
        collocHidden: collocHidden,
        collocSideEmpty: collocSideEmpty,
        collocStrength: collocStrength,
        collocProsody: collocProsody,
        collocProsodyUsable: collocProsodyUsable,
        collocProsodyText: collocProsodyText,
        collocProsodyLabel: collocProsodyLabel,
        collocProsodyReason: collocProsodyReason,
        collocProsodyReasonText: collocProsodyReasonText,
        collocProsodyEvidence: collocProsodyEvidence,
        collocProsodyDrivers: collocProsodyDrivers,
        collocPolarityClass: collocPolarityClass,
        collocPolarityText: collocPolarityText,
        collocPolarityHint: collocPolarityHint,
        // V11.124 ⑤ 真共现例句
        collocExampleStats: collocExampleStats,
        collocExampleList: collocExampleList,
        collocHasExamples: collocHasExamples,
        collocExampleReasonText: collocExampleReasonText,
        collocExampleCaption: collocExampleCaption,
        collocExampleHiddenText: collocExampleHiddenText,
    };
};
