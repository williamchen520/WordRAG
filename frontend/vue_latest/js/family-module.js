/**
 * family-module.js（V11.17）—— 词族学习路径
 *
 * 背单词最大的浪费是「一个词一个词地背」。英语里大量词共享同一个词根，
 * 学会一个就能顺带拿下一串：port（搬运）-> import / export / transport / portable / report…
 * 后端 V11.15 已经把词源关系反查成了「词干 -> 词」的索引
 * （19.2 万词干 / 88.8 万对，见 web_service/word_family.py），本模块负责把它变成可用的界面。
 *
 * 三件事：
 * 1. 查询当前词的词族：列出词根本身 + 同族词（带音标、释义、共享词干）
 * 2. 点任一同族词可就地跳转查询（复用 searchWord + handleSearch）
 * 3. 勾选后一键批量加入当前词表（复用 addToVocabBook，含音标释义与 deckId）
 *
 * 降级：词族索引是「可重建的派生物」，没建不该让界面崩。
 * 因此先问 /api/word-family/status，ready=false 时只提示、**不发第二个请求**。
 *
 * V11.28 起后端会做「词根 / 词缀判定」：派生词缀（-ness / -able / -ment / -less…）
 * 不再冒充词根，被判掉的词根通过 `roots_ignored` 送回来、`family_kind` 说明整族性质。
 * 本模块负责**把它讲明白**：family_kind='affix' 时明说「这些词共享的是后缀、未必同源」，
 * 因为静默少掉几个词根，用户只会以为功能坏了。
 *
 * 用法与项目其它模块一致：window.createFamilyModule(ctx)
 */
window.createFamilyModule = function(ctx) {
    // V11.135：换词竞态票据（说明见 utils.js）
    var _seq = createSeqTicket();
    var _word = '';

    var familyWord = ctx.familyWord;
    var familyRoots = ctx.familyRoots;
    var familyMembers = ctx.familyMembers;
    var familyLoading = ctx.familyLoading;
    var familyError = ctx.familyError;
    var familyIndexReady = ctx.familyIndexReady;     // true / false / null(未知)
    var familyIndexHint = ctx.familyIndexHint;
    var familyIndexStats = ctx.familyIndexStats;     // { stems, pairs }
    var familyPicked = ctx.familyPicked;             // { word: true }
    var familyPickedCount = ctx.familyPickedCount;
    var familyAddMsg = ctx.familyAddMsg;
    var familyLimit = ctx.familyLimit;
    var familyKind = ctx.familyKind;                 // V11.28：root / affix / none
    var familyIgnored = ctx.familyIgnored;           // V11.28：被判掉的词根 [{stem,size,reason}]
    var familySignals = ctx.familySignals;           // V11.39：两个词频信号的覆盖情况 + 排序说明
    var familyViewMode = ctx.familyViewMode;         // V11.122：'list' 列表 / 'tree' 词族树
    var searchWord = ctx.searchWord;
    var wordInfo = ctx.wordInfo;

    // ctx 里由更早创建的模块提供的方法（family 模块最后创建，这里能拿到）
    var isInVocabBook = ctx.isInVocabBook || function() { return false; };
    var addToVocabBook = ctx.addToVocabBook || function() { return false; };

    var PAGE_SIZE = 20;
    var MAX_LIMIT = 100;          // 与服务端 word_family.get_family 的上限一致
    var _statusPromise = null;    // 索引状态只问一次

    // ---- 索引状态：只查一次；ready=false 时后续不再发查询请求 ----
    var ensureIndexChecked = function() {
        if (familyIndexReady.value === true) return Promise.resolve(true);
        if (_statusPromise) return _statusPromise;

        _statusPromise = Http.get('/api/word-family/status')
            .then(function(d) {
                var ready = !!(d && d.ready);
                familyIndexReady.value = ready;
                if (ready) {
                    familyIndexStats.value = { stems: d.stems || 0, pairs: d.pairs || 0 };
                    familyIndexHint.value = '';
                } else {
                    familyIndexStats.value = { stems: 0, pairs: 0 };
                    familyIndexHint.value = (d && d.hint) ||
                        '运行：python web_service/word_family.py --build（约 100 秒，只需一次）';
                }
                return ready;
            })
            .catch(function(e) {
                // 连不上（后端没起）也算「不可用」，但允许下次点击重试
                familyIndexReady.value = false;
                familyIndexStats.value = { stems: 0, pairs: 0 };
                familyIndexHint.value = '无法连接词族服务：' + (e && e.message ? e.message : e) +
                    '（请确认后端已启动）';
                _statusPromise = null;
                return false;
            });
        return _statusPromise;
    };

    // ---- 换词时清空（由 app.js 的 resetDetailTranslation 调用，与构词法面板同步）----
    var resetWordFamily = function() {
        _seq.next();                    // 换词：作废在途请求
        _word = '';
        familyWord.value = '';
        familyRoots.value = [];
        familyMembers.value = [];
        familyError.value = '';
        familyLoading.value = false;
        familyPicked.value = {};
        familyPickedCount.value = 0;
        familyAddMsg.value = '';
        familyLimit.value = PAGE_SIZE;
        familyKind.value = '';
        familyIgnored.value = [];
        // V11.122：换词时清树实例，并退回列表视图
        destroyFamilyTree();
        if (familyViewMode) familyViewMode.value = 'list';
    };

    var _findMember = function(w) {
        for (var i = 0; i < familyMembers.value.length; i++) {
            if (familyMembers.value[i].word === w) return familyMembers.value[i];
        }
        return null;
    };

    // ---- 勾选：默认勾上「还不在单词本里」的词，一键加入才成立 ----
    var _resetPicks = function() {
        var picked = {};
        var cnt = 0;
        for (var i = 0; i < familyMembers.value.length; i++) {
            var w = familyMembers.value[i].word;
            if (isInVocabBook(w)) continue;      // 已在单词本的不预选，避免重复
            picked[w] = true;
            cnt++;
        }
        familyPicked.value = picked;
        familyPickedCount.value = cnt;
    };

    var toggleFamilyPick = function(w) {
        if (!w) return;
        var picked = familyPicked.value;
        if (picked[w]) delete picked[w];
        else picked[w] = true;
        familyPickedCount.value = Object.keys(picked).length;
    };

    var setFamilyPickAll = function(on) {
        var picked = {};
        var cnt = 0;
        if (on) {
            for (var i = 0; i < familyMembers.value.length; i++) {
                var w = familyMembers.value[i].word;
                if (isInVocabBook(w)) continue;
                picked[w] = true;
                cnt++;
            }
        }
        familyPicked.value = picked;
        familyPickedCount.value = cnt;
    };

    // ---- 主入口：查同族词 ----
    var loadWordFamily = function(word, limit) {
        var w = (word && String(word).trim()) ||
                (wordInfo.value && wordInfo.value.word) ||
                (searchWord.value || '').trim();
        if (!w) {
            familyError.value = '请先搜索一个单词，再查同族词';
            return Promise.resolve(false);
        }
        w = String(w).toLowerCase();
        var ticket = _seq.next();
        _word = w;

        if (limit) familyLimit.value = Math.min(Math.max(1, limit), MAX_LIMIT);

        familyLoading.value = true;
        familyError.value = '';
        familyAddMsg.value = '';
        familyWord.value = '';
        familyRoots.value = [];
        familyMembers.value = [];
        familyPicked.value = {};
        familyPickedCount.value = 0;
        familyKind.value = '';
        familyIgnored.value = [];

        return ensureIndexChecked().then(function(ready) {
            if (_seq.isStale(ticket)) return false;
            // 索引没建就不发第二个请求（省一次必然 503 的往返，也让提示更清楚）
            if (!ready) { familyLoading.value = false; return false; }

            return Http.getEnvelope('/api/word-family/' + encodeURIComponent(w) +
                                    '?limit=' + familyLimit.value)
                .then(function(res) {
                    if (_seq.isStale(ticket)) return false;
                    var d = res.body || {};

                    // 索引在「查状态」和「查词族」之间被删掉，或者别的进程动过库 —— 兜住
                    if (res.status === 503 || d.ok === false) {
                        familyIndexReady.value = false;
                        // 清掉缓存的状态 Promise：否则「重新检查」按钮只会拿到当年那个
                        // 已经 resolve 成 true 的旧 Promise，按了等于没按
                        _statusPromise = null;
                        familyIndexHint.value = d.hint || '词族索引尚未构建';
                        familyError.value = d.error || '词族索引尚未构建';
                        familyLoading.value = false;
                        return false;
                    }

                    var data = d.data || {};
                    familyWord.value = data.word || w;
                    familyRoots.value = data.roots || [];
                    // V11.28：后端会把「其实是词缀」的词根摘出去，并如实标出 family_kind。
                    // 前端要做的是**把它讲清楚** —— 静默少几个词根，用户只会以为坏了。
                    familyKind.value = data.family_kind || 'root';
                    familyIgnored.value = data.roots_ignored || [];
                    familyMembers.value = data.members || [];
                    // V11.39：排序规则的中文说明与覆盖率都由接口下发 —— 前端**不**存
                    // 「ranking 代码 → 文案」的映射表，否则后端退化时界面还在说旧口径
                    familySignals.value = data.signals || null;
                    _resetPicks();
                    familyLoading.value = false;
                    return true;
                });
        }).catch(function(e) {
            if (_seq.isStale(ticket)) return false;
            familyError.value = '查询同族词失败：' + (e && e.message ? e.message : e);
            familyLoading.value = false;
            return false;
        });
    };

    // ---- V11.39：两个词频信号的展示 ----
    // 一套是 wordfreq 的当代 Zipf 值，一套是书面语料的出现次数。
    // **单位不同，绝不相加**（Zipf 是对数值、语料是次数），所以界面上并排两块，
    // 各自带口径，不许写成同一个「词频」。
    // V11.43：语料从「只有 Brown（100 万词，上个世纪中叶的文本）」换成
    // 「Brown + OANC 书面（约 1,060 万词）」，界面上那个年份标注必须跟着撤掉 ——
    // 数字没变、口径变了，留着就是撒谎（守卫 check_wordfreq §6 会逐字查）。
    var familyZipfBadge = function(m) {
        // `!(x > 0)` 而不是 `x === null`：库里不该有 0（词表最低 1.01），
        // 万一后端哪天把「查不到」写成 0，这里也**不许**渲染成 0.00
        if (!m || !(m.zipf > 0)) return '';
        return Number(m.zipf).toFixed(2);
    };
    var familyZipfBand = function(m) {
        return (m && m.zipf_band_label) || '';
    };
    var familyZipfTitle = function(m) {
        if (!m || !(m.zipf > 0)) {
            // 「查不到」不是「很罕见」—— 必须说清楚，否则用户会把空当成 0
            return '当代词表（wordfreq 3.1.1）里没有这个词。这**不等于**它罕见：也可能是专名、新词或拼写变体';
        }
        return '当代英语词频 Zipf ' + familyZipfBadge(m) +
               '（0–8，越大越常用；不等于出现次数）' + (familyZipfBand(m) ? ' · ' + familyZipfBand(m) : '');
    };
    var familyBrownBadge = function(m) {
        if (!m || !m.freq) return '';
        return Number(m.freq).toLocaleString('en-US');
    };
    var familyBrownTitle = function(m) {
        return '书面语料（Brown + OANC，约 1,060 万词）里出现 ' + familyBrownBadge(m) +
               ' 次。与上面的 Zipf 是两套口径，只用来排序，不相加';
    };
    var familyHasFreq = function(m) {
        return !!(familyZipfBadge(m) || familyBrownBadge(m));
    };
    var familySignalSummary = Vue.computed(function() {
        var s = familySignals.value;
        if (!s || !s.zipf) return '';
        var parts = ['共 ' + s.zipf.total + ' 个词'];
        if (s.zipf.available) {
            parts.push('当代词频覆盖 ' + s.zipf.covered + ' 个');
        } else {
            parts.push('当代词频库未构建');
        }
        // 键名随 V11.43 从 `brown` 改成 `corpus`（语料不只 Brown 一家），
        // 老库/老接口没有这个键时**这一句整个不显示**，不许退化成「覆盖 0 个」
        if (s.corpus && s.corpus.covered) parts.push('语料词频覆盖 ' + s.corpus.covered + ' 个');
        return parts.join(' · ');
    });
    var familyRankingText = Vue.computed(function() {
        var s = familySignals.value;
        return (s && s.ranking_text) || '';
    });

    // ---- V11.122：词族树视图（纯几何布局，渲染用独立 Cytoscape 实例）----
    // 布局由 family-tree.js 的 computeFamilyTreeLayout 算（纯函数、可无头测），
    // 这里只做「把布局结果灌进 cytoscape」这一件接线的事。
    var familyTreeLayout = Vue.computed(function() {
        if (typeof computeFamilyTreeLayout !== 'function') return null;
        if (!familyWord.value) return null;
        return computeFamilyTreeLayout({
            center: familyWord.value,
            roots: familyRoots.value || [],
            members: familyMembers.value || [],
        });
    });

    var _ftCy = null;   // 词族树自己的 cytoscape 实例（与 graph-module 的 ctx.cy 分开）

    var toggleFamilyView = function(mode) {
        familyViewMode.value = mode || (familyViewMode.value === 'list' ? 'tree' : 'list');
        if (familyViewMode.value === 'tree') {
            // 切到树视图时，下一帧再画（等 Vue 把树容器挂上 DOM）
            Vue.nextTick(renderFamilyTree);
        }
    };

    var renderFamilyTree = function() {
        if (typeof cytoscape === 'undefined') {
            console.error('Cytoscape.js 未加载');
            return;
        }
        var el = document.getElementById('cy-family-tree');
        if (!el) {
            // 容器还没挂上（视图未切换/还没 nextTick）—— 静默返回，不算错误
            return;
        }
        var layout = familyTreeLayout.value;
        if (!layout || !layout.nodes.length) return;

        var elements = [];
        layout.nodes.forEach(function(n) {
            elements.push({
                group: 'nodes',
                data: { id: n.id, label: n.label, kind: n.kind, band: n.band },
                position: { x: n.x, y: n.y },
            });
        });
        layout.edges.forEach(function(e, i) {
            elements.push({
                group: 'edges',
                data: { id: 'e' + i, source: e.source, target: e.target },
            });
        });

        if (_ftCy) { _ftCy.destroy(); _ftCy = null; }
        _ftCy = cytoscape({
            container: el,
            pixelRatio: 'auto',
            elements: elements,
            layout: { name: 'preset' },   // 坐标由纯函数算好，cytoscape 不重排
            style: [
                {
                    selector: 'node',
                    style: {
                        'shape': 'round-rectangle',
                        'background-color': function(ele) {
                            var k = ele.data('kind');
                            if (k === 'center') return '#ff4757';
                            if (k === 'root') return '#48dbfb';
                            // 成员按 band 深浅：band 越高颜色越深（常用词更醒目）
                            var b = ele.data('band');
                            if (b === null || b === undefined || b < 0) return '#c8d6e5';
                            var shades = ['#dfe6ee', '#b8c9dc', '#7f9ab8', '#4a6fa5', '#2c3e50'];
                            return shades[b] || shades[0];
                        },
                        'label': 'data(label)',
                        'color': '#000000',
                        'font-size': '11px',
                        'text-valign': 'center',
                        'text-halign': 'center',
                        'width': function(ele) {
                            var k = ele.data('kind');
                            if (k === 'center') return 92;
                            if (k === 'root') return 76;
                            var r = ele.data('band');
                            return (r !== null && r !== undefined && r >= 0) ? (40 + r * 12) : 40;
                        },
                        'height': function(ele) {
                            var k = ele.data('kind');
                            if (k === 'center') return 44;
                            if (k === 'root') return 36;
                            var r = ele.data('band');
                            return (r !== null && r !== undefined && r >= 0) ? (32 + r * 8) : 32;
                        },
                    },
                },
                {
                    selector: 'edge',
                    style: {
                        'width': 1.5,
                        'line-color': '#b0bec5',
                        'curve-style': 'bezier',
                        'target-arrow-shape': 'none',
                    },
                },
            ],
            userZoomingEnabled: true,
            userPanningEnabled: true,
        });
        _ftCy.fit(undefined, 40);
    };

    // 切回列表或换词时，清掉树实例（避免残留 DOM 引用）
    var destroyFamilyTree = function() {
        if (_ftCy) { _ftCy.destroy(); _ftCy = null; }
    };

    // 「显示更多」：families 大到 20 个装不下时，把窗口放大再查一次
    var loadMoreFamily = function() {
        if (familyLimit.value >= MAX_LIMIT) return Promise.resolve(false);
        return loadWordFamily(familyWord.value, familyLimit.value + PAGE_SIZE);
    };

    // ---- 批量加入当前词表 ----
    var addPickedFamily = function() {
        var picked = familyPicked.value;
        var keys = Object.keys(picked);
        if (!keys.length) {
            familyAddMsg.value = '请先勾选要加入的单词';
            return 0;
        }

        var deckId = (ctx.activeDeckId && ctx.activeDeckId.value) || '';
        var deckName = '';
        if (deckId && ctx.vocabDecks && ctx.vocabDecks.value[deckId]) {
            deckName = ctx.vocabDecks.value[deckId].name;
        }

        var added = 0, skipped = 0;
        for (var i = 0; i < keys.length; i++) {
            var w = keys[i];
            var m = _findMember(w);
            if (addToVocabBook(w, m ? m.phonetic : '', m ? m.meaning : '', deckId)) added++;
            else skipped++;                     // 已经在了（含并发/重复点击）
        }

        var msg = '已加入 ' + added + ' 个单词';
        if (deckName) msg += '到词表「' + deckName + '」';
        else msg += '（未归入词表，可在单词本里建词表后重加）';
        if (skipped) msg += '；跳过 ' + skipped + ' 个已在单词本中的词';
        familyAddMsg.value = msg;

        // 刚加进去的词变成「已在单词本」，重新算一遍预选/勾选状态
        _resetPicks();
        return added;
    };

    // ---- 点同族词 -> 就地跳转查询 ----
    var openFamilyWord = function(w) {
        if (!w) return;
        if (ctx.searchWord) ctx.searchWord.value = w;
        if (ctx.switchTab) ctx.switchTab('word');
        if (ctx.handleSearch) ctx.handleSearch();
    };

    var familyMatchesWord = Vue.computed(function() {
        var current = (ctx.wordInfo && ctx.wordInfo.value && ctx.wordInfo.value.word) ||
                      (ctx.searchWord && ctx.searchWord.value) || '';
        return !_word || String(current).toLowerCase() === _word;
    });

    return {
        loadWordFamily: loadWordFamily,
        resetWordFamily: resetWordFamily,
        familyMatchesWord: familyMatchesWord,
        loadMoreFamily: loadMoreFamily,
        toggleFamilyPick: toggleFamilyPick,
        setFamilyPickAll: setFamilyPickAll,
        addPickedFamily: addPickedFamily,
        openFamilyWord: openFamilyWord,
        checkFamilyIndex: ensureIndexChecked,
        toggleFamilyView: toggleFamilyView,
        renderFamilyTree: renderFamilyTree,
        destroyFamilyTree: destroyFamilyTree,
        familyTreeLayout: familyTreeLayout,
        familyZipfBadge: familyZipfBadge,
        familyZipfBand: familyZipfBand,
        familyZipfTitle: familyZipfTitle,
        familyBrownBadge: familyBrownBadge,
        familyBrownTitle: familyBrownTitle,
        familyHasFreq: familyHasFreq,
        familySignalSummary: familySignalSummary,
        familyRankingText: familyRankingText,
    };
};
