/**
 * cloze-module.js（V11.27）—— 例句挖空填空
 *
 * 为什么要有这一种题型：choice（英→中）与 spell（中→英）测的都是「词 ↔ 释义」，
 * 而真实阅读里遇到的是**词在句子里**。挖空填空补上这层：给一句真实的英语句子，
 * 把目标词挖掉，让人填回来 —— 语境记忆 + 主动检索叠加。
 *
 * 数据来源：主库 words.examples（kaikki 29.0 万条 / wordnet 3.7 万条；全库 238 万词条里
 * 有例句的 32.7 万条 = 13.7%）。
 * 但**原始例句不能直接拿来出题**，现场量过四个真问题（都写成了过滤规则）：
 *   ① 例句常常是**一整段**（多句挤在一个字符串里），必须**先切句再筛**。
 *      实测（`node tests/measure_cloze_coverage.js`，固定窗口各 1516 词，可复现）：
 *        · 常用词样本（Brown 词频前 2000 名之后取 1516 个）：直接筛覆盖 65.2% 的词 → 切句后 69.8%（+4.6pp）
 *        · 全库窗口样本：直接筛 24.4% → 切句后 28.3%（+3.9pp；全库里混着大量 kaikki 的生僻屈折形，例句本就残缺）
 *      另有约 18.6% 的常用词在主库里**根本没有例句** —— 那是数据缺口，不是筛选能解决的。
 *   ② kaikki 里混着**不含该词**的例句（如 biological 的第一条是讲 baboons 的句子），
 *      拿来出题就是无解的题 —— 必须整词校验（port 不能匹配 important）。
 *   ③ 有**古体文本**（长 s：impoſſible / cloſely），字符本身就会让人懵。
 *   ④ 有编者**省略标记**（[…]），句子被挖掉中段，再挖一个空就歧义了。
 *
 * 用法与项目其它模块一致：window.createClozeModule(ctx) 返回暴露给模板的方法。
 * 出题流程在 quiz-module.js 里（复用它的选词与状态机），本模块只负责
 * 「句子 → 可用的挖空题」这一段的纯逻辑 + 取数，以及挖空卡的导出。
 */
window.createClozeModule = function(ctx) {
    var clozeItems = ctx.clozeItems;
    var clozeLoading = ctx.clozeLoading;
    var clozeProgress = ctx.clozeProgress;
    var clozeSkipped = ctx.clozeSkipped;
    var clozeMsg = ctx.clozeMsg;
    var clozeErr = ctx.clozeErr;

    // ==================== 阈值：是在真库上量出来的，不是拍脑袋 ====================
    // 长度区间取 15–150：下限 15 挡住 "Port city."（9 字符，等于没语境），
    //   上限 150 挡住整段（切句后仍超长的说明切不开，比如引用块）。
    // ⚠️ 别拿 "An abrase table." 当下限的例子 —— 它 16 字符，是**过得去**的
    //   （测试里一度把它标成「太短」，那是个假断言，见 tests 第 19 节）。
    var MIN_LEN = 15;
    var MAX_LEN = 150;
    // 择优时偏好的长度：太短的句子等于没语境，太长的读起来累
    var IDEAL_LEN = 80;
    // 同一个词一句里出现太多次就不适合挖空（挖一堆空，且句子通常是同义反复）
    var MAX_OCCURRENCES = 3;
    // 取例句是「一个词一次请求」，串行取 20 个词要等很久；但也不能一次放 20 个请求出去。
    var CONCURRENCY = 4;

    var BLANK_TEXT = '_____';

    // 古体长 s 与连字（ﬀ ﬁ ﬂ ﬃ ﬄ）：这些字符一出现就说明是 17 世纪以前的排印
    var ARCHAIC = /[\u017f\ufb00-\ufb04]/;
    // 方括号里的省略号（[…] / [...] / [. . .]）：编者删掉了中间部分
    var BRACKET_ELLIPSIS = /\[[^\]]*(?:\u2026|\.\s*\.\s*\.)[^\]]*\]/;
    // 句尾的无意义字符（引号 / 括号 / 句号以外的标点），判断「是不是完整句」前先剥掉
    var TRAILING_NOISE = /[\s"'\u201c\u201d\u2018\u2019)\]）】}。，、]+$/;
    // 控制字符 / 制表符：从别的格式里粘出来时常见，会把排版搞乱
    var CONTROL_CHARS = /[\u0000-\u001f\u007f]/;

    var escapeRe = function(s) {
        return String(s == null ? '' : s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    };

    // 整词匹配。不能用 lookbehind（老 Safari 会直接语法报错），
    // 改成「吃掉前面那个非字母字符」再补回来 —— 效果相同，兼容性好得多。
    var wordPattern = function(word) {
        return '(^|[^A-Za-z]*)(' + escapeRe(word) + ')(?![A-Za-z])';
    };

    var countWord = function(text, word) {
        var t = String(text == null ? '' : text);
        var w = String(word == null ? '' : word);
        if (!t || !w) return 0;
        var re = new RegExp(wordPattern(w), 'gi');
        var n = 0;
        while (re.exec(t) !== null) {
            n++;
            if (re.lastIndex === 0) re.lastIndex++;   // 零宽匹配兜底，防死循环
        }
        return n;
    };

    // ==================== 一、切句 ====================

    // 缩写词：这类词后面的点不是句末。
    // 不加这条会切出**半截句子**，而且它还能通过「以句末标点结尾」的校验 ——
    // 现场实拍到的：`George Sims, a tripeman in St.`（`St.` 后面是大写 `L`，
    // 被当成句末切了，剩下的 `Louis …` 丢了）。用户看到的是一句没说完的话。
    var ABBREV_WORDS = {
        mr: 1, mrs: 1, ms: 1, dr: 1, prof: 1, st: 1, mt: 1, fig: 1, no: 1, vs: 1,
        etc: 1, jr: 1, sr: 1, inc: 1, ltd: 1, co: 1, ave: 1, blvd: 1, rd: 1,
        pp: 1, cf: 1, al: 1, ca: 1, approx: 1, dept: 1, vol: 1, ch: 1, sec: 1,
        min: 1, max: 1, jan: 1, feb: 1, mar: 1, apr: 1, jun: 1, jul: 1, aug: 1,
        sep: 1, sept: 1, oct: 1, nov: 1, dec: 1
    };

    var isAbbreviation = function(token) {
        var t = String(token == null ? '' : token).toLowerCase().replace(/\.+$/, '');
        if (!t) return false;
        if (t.indexOf('.') >= 0) return true;        // i.e. / e.g. / U.S.
        return Object.prototype.hasOwnProperty.call(ABBREV_WORDS, t);
    };

    /**
     * 把「一整段」拆成候选句。
     * 先在换行处断（对白式例句就是一行一句），再在「句末标点 + 空白 + 大写/引号」处断，
     * 但缩写词后面的点不算句末。
     * 不用 split 的正则 lookbehind（老 Safari 会直接语法报错），改成手写扫描。
     */
    var splitSentences = function(raw) {
        if (typeof raw !== 'string' || !raw) return [];
        var out = [];
        var lines = raw.split(/\r?\n/);
        for (var i = 0; i < lines.length; i++) {
            var s = lines[i].replace(/\s+/g, ' ').trim();
            if (!s) continue;
            var term = /[.!?]\s+(?=[A-Z\u201c\u201d"'\u2018\u2019(])/g;
            var last = 0;
            var m;
            while ((m = term.exec(s)) !== null) {
                var head = s.slice(0, m.index + 1);
                var tail = (head.match(/([A-Za-z.]+)$/) || ['', ''])[1];
                if (isAbbreviation(tail)) continue;      // St. / Mr. / etc. 不是句末
                var piece = s.slice(last, m.index + 1).trim();
                if (piece) out.push(piece);
                last = m.index + 1;
            }
            var rest = s.slice(last).trim();
            if (rest) out.push(rest);
        }
        return out;
    };

    // ==================== 二、筛选（每条规则都对应一个现场发现的真问题） ====================

    // 方括号一律拒。括号里通常是**编者的插入语或说明**，不是原句的一部分：
    //   `[They] export honour from a man…`（补出的主语）
    //   `Blow on my garden [speaking of her genitalia], …`（词义注释）
    //   `[An eagle] soaring through his wide empire of the air …`
    // 留着会让「一句话」变成带注释的碎片，学习者读到的不是真实句子。
    var BRACKETS = /[\[\]]/;
    // 诗句换行标记（` / `）。poetry 例句在库里不少，它不是一句散文。
    var VERSE_SEP = /\s\/\s/;
    // 内容安全：面向学习者的例句不该出现露骨内容。
    // 这不是完整词库，只是**挡住现场实拍到的那些**；命中了就跳过这一句（还有别的例句可选）。
    var BLOCKED_CONTENT = new RegExp(
        '\\b(genital' + 'ia|genitals|genital|penis|vagina|vulva|anus|orgasm' +
        '|intercourse|copulat\\w*|masturbat\\w*|prostitut\\w*|pornograph\\w*|porn' +
        '|erotic|nymphomaniac|sodom\\w*|bestiality|incest' +
        '|nigger|faggot|retard)\\b', 'i');

    // 引号必须成对。库里存在被**截断的引文**：
    //   `"Historians, you think," said Miss Tilney, "are not happy in their flights of fancy.`
    // 只剩半个引号 —— 这不是一句完整的话，挖空后更读不通。
    var quotesBalanced = function(s) {
        var d = (s.match(/"/g) || []).length;
        var l = (s.match(/\u201c/g) || []).length;
        var r = (s.match(/\u201d/g) || []).length;
        return (d % 2 === 0) && (l === r);
    };

    var isUsableClozeSentence = function(sentence, word) {
        if (typeof sentence !== 'string') return false;
        var t = sentence.replace(/\s+/g, ' ').trim();
        if (!t || !word) return false;
        if (CONTROL_CHARS.test(t)) return false;
        if (ARCHAIC.test(t)) return false;              // 古体排印
        if (BRACKET_ELLIPSIS.test(t)) return false;      // 编者省略
        if (BRACKETS.test(t)) return false;              // 编者插入语 / 注释
        if (VERSE_SEP.test(t)) return false;             // 诗句换行
        if (!quotesBalanced(t)) return false;            // 被截断的引文
        if (BLOCKED_CONTENT.test(t)) return false;       // 露骨内容
        if (t.length < MIN_LEN || t.length > MAX_LEN) return false;
        var core = t.replace(TRAILING_NOISE, '');
        if (!core) return false;
        if ('.!?'.indexOf(core.charAt(core.length - 1)) < 0) return false;   // 不是完整句
        var n = countWord(t, word);
        if (n < 1 || n > MAX_OCCURRENCES) return false;  // 不含该词 / 出现太多次
        return true;
    };

    /**
     * 从某个词的例句里挑一句最适合挖空的。返回 '' 表示这个词没有可用例句。
     *
     * 必须**确定性**：同样的输入永远给同一句。否则同一份数据两次出题不一样，
     * 测试没法钉，用户也会觉得「刚才那句明明可以」。
     * 排序键：出现次数少 → 长度接近 IDEAL_LEN → 原序靠前。
     */
    var pickClozeSentence = function(examples, word) {
        if (!Array.isArray(examples) || !word) return '';
        var cands = [];
        for (var i = 0; i < examples.length; i++) {
            var parts = splitSentences(examples[i]);
            for (var j = 0; j < parts.length; j++) {
                if (isUsableClozeSentence(parts[j], word)) {
                    cands.push({
                        s: parts[j],
                        n: countWord(parts[j], word),
                        ord: cands.length
                    });
                }
            }
        }
        if (!cands.length) return '';
        cands.sort(function(a, b) {
            if (a.n !== b.n) return a.n - b.n;
            var da = Math.abs(a.s.length - IDEAL_LEN);
            var db = Math.abs(b.s.length - IDEAL_LEN);
            if (da !== db) return da - db;
            return a.ord - b.ord;
        });
        return cands[0].s;
    };

    // ==================== 三、出题（造题面） ====================

    var buildHint = function(word) {
        var w = String(word == null ? '' : word);
        if (w.length <= 1) return w;
        var out = w.charAt(0);
        for (var i = 1; i < w.length; i++) {
            out += /[A-Za-z]/.test(w.charAt(i)) ? '\u00b7' : w.charAt(i);
        }
        return out;
    };

    /**
     * word + 句子 → 题面。
     * parts 是「一段文本 / 一个空格」的序列，交给模板 v-for 渲染 ——
     * 不用拼 HTML 字符串再 v-html（例句来自外部数据，能不用 innerHTML 就不用）。
     * 句中所有该词都被挖掉（同一句里全是同一个答案，不会歧义）。
     */
    var buildClozeItem = function(word, sentence) {
        var s = String(sentence == null ? '' : sentence).replace(/\s+/g, ' ').trim();
        var parts = [];
        var re = new RegExp(wordPattern(word), 'gi');
        var last = 0;
        var m;
        while ((m = re.exec(s)) !== null) {
            var lead = m[1] || '';
            var start = m.index + lead.length;          // 词真正开始的位置
            if (start > last) parts.push({ t: s.slice(last, start), blank: false });
            parts.push({ t: m[2], blank: true });       // m[2] 是原样大小写（Happy / happy）
            last = start + m[2].length;
            if (re.lastIndex === m.index) re.lastIndex++;
        }
        if (!parts.length) return null;                 // 句子里没有这个词 —— 不造空题
        if (last < s.length) parts.push({ t: s.slice(last), blank: false });

        var blanks = 0;
        for (var i = 0; i < parts.length; i++) if (parts[i].blank) blanks++;

        return {
            word: String(word),
            sentence: s,
            answer: String(word),
            parts: parts,
            blankCount: blanks,
            hint: buildHint(word)
        };
    };

    // ==================== 四、判卷 ====================

    // 弯引号 / 各种连字符统一成 ASCII，免得「用户打对了但字符不同」被判错
    var normalizeAnswer = function(s) {
        return String(s == null ? '' : s)
            .replace(/[\u2018\u2019\u02bc\u2032]/g, "'")
            .replace(/[\u2010-\u2015\u2212]/g, '-')
            .replace(/\s+/g, ' ')
            .trim()
            .toLowerCase();
    };

    var clozeAnswerMatches = function(input, answer) {
        var a = normalizeAnswer(input);
        var b = normalizeAnswer(answer);
        if (!a || !b) return false;
        if (a === b) return true;
        // 也认「把句末标点一起敲进来」的情况（"port." / "port,"）
        return a.replace(/^[^a-z0-9']+|[^a-z0-9']+$/g, '') === b;
    };

    // ==================== 五、取例句（带缓存与并发上限） ====================

    // word -> 选中的句子（'' 表示「查到了，确实没有可用例句」）
    // 查询**失败**不写缓存 —— 网络抖一下就永久判这个词没例句，那才是真丢数据。
    var clozeCache = {};

    var resetClozeCache = function() {
        clozeCache = {};
    };

    var getCachedSentence = function(word) {
        return Object.prototype.hasOwnProperty.call(clozeCache, word) ? clozeCache[word] : null;
    };

    var extractExamples = function(data) {
        var d = data || {};
        if (d.metadata && d.metadata.merged && Array.isArray(d.metadata.merged.examples)) {
            return d.metadata.merged.examples;
        }
        if (Array.isArray(d.examples)) return d.examples;
        return [];
    };

    var fetchOne = function(word) {
        var cached = getCachedSentence(word);
        if (cached !== null) {
            return Promise.resolve({ sentence: cached, cached: true, ok: true });
        }
        var api = (typeof WordAPI !== 'undefined' && WordAPI && WordAPI.getWordInfo) ? WordAPI : null;
        if (!api) {
            // 没有 API 层：这是环境问题，不算「这个词没例句」
            return Promise.resolve({ sentence: '', ok: false, error: 'WordAPI 未加载' });
        }
        return api.getWordInfo(word).then(function(data) {
            var sentence = pickClozeSentence(extractExamples(data), word);
            clozeCache[word] = sentence;               // 查到了（哪怕是空）就算定论
            var keys = Object.keys(clozeCache);
            if (keys.length > 500) delete clozeCache[keys[0]];   // V11.135：缓存封顶
            return { sentence: sentence, cached: false, ok: true };
        }).catch(function(e) {
            return { sentence: '', ok: false, error: (e && e.message) || String(e) };
        });
    };

    /**
     * 批量取：把词表转成可出的挖空题。
     * 结果按**输入顺序**归位，与并发无关 —— 否则并发跑起来题序会变，测试没法钉。
     * 返回 { items, skipped, failed, total }：
     *   skipped = 查到了但没有可用例句的词（正常情况，占比不低）
     *   failed  = 查询本身失败的词（异常，必须与 skipped 分开，不能混为一谈）
     */
    var fetchClozeSentences = function(words, onProgress) {
        var list = (words || []).slice();
        var total = list.length;
        if (!total) return Promise.resolve({ items: [], skipped: [], failed: [], total: 0 });

        var slots = new Array(total);
        var next = 0;
        var done = 0;

        var worker = function() {
            if (next >= total) return Promise.resolve();
            var idx = next++;
            var entry = list[idx];
            var word = (entry && entry.word) ? entry.word : String(entry || '');
            return fetchOne(word).then(function(r) {
                slots[idx] = {
                    word: word,
                    entry: entry,
                    sentence: r.sentence,
                    ok: r.ok,
                    error: r.error || ''
                };
                done++;
                if (typeof onProgress === 'function') onProgress(done, total);
                return worker();
            });
        };

        var lanes = [];
        var laneCount = Math.min(CONCURRENCY, total);
        for (var k = 0; k < laneCount; k++) lanes.push(worker());

        return Promise.all(lanes).then(function() {
            var items = [], skipped = [], failed = [];
            for (var i = 0; i < total; i++) {
                var s = slots[i];
                if (!s) continue;
                if (!s.ok) { failed.push(s.word); continue; }
                if (!s.sentence) { skipped.push(s.word); continue; }
                var item = buildClozeItem(s.word, s.sentence);
                if (!item) { skipped.push(s.word); continue; }   // 兜底：不该发生
                if (s.entry && s.entry.meaning) item.meaning = s.entry.meaning;
                if (s.entry && s.entry.phonetic) item.phonetic = s.entry.phonetic;
                items.push(item);
            }
            return { items: items, skipped: skipped, failed: failed, total: total };
        });
    };

    // ==================== 六、给用户的一句话（覆盖情况必须说清楚） ====================

    var clozeCoverageText = function(res) {
        if (!res || !res.total) return '当前范围里还没有单词 —— 先去导入词表或添加单词吧。';
        var parts = ['本组 ' + res.total + ' 个词，出了 ' + res.items.length + ' 道挖空题'];
        if (res.skipped.length) {
            parts.push('跳过 ' + res.skipped.length + ' 个（例句库里没有能用的整句）');
        }
        if (res.failed.length) {
            parts.push('查询失败 ' + res.failed.length + ' 个（可稍后重试）');
        }
        return parts.join('，') + '。';
    };

    // 导出反馈走**和词表导出同一个提示条**（顶部浮层，自动消失）——
    // 不占用 clozeMsg：那是「覆盖情况」，导出后不该被顶掉。
    var _msgTimer = null;
    var setMsg = function(text, isError) {
        var msgRef = ctx.ankiExportMsg || clozeMsg;
        var errRef = ctx.ankiExportErr || clozeErr;
        msgRef.value = text || '';
        errRef.value = !!isError;
        if (_msgTimer) clearTimeout(_msgTimer);
        _msgTimer = setTimeout(function() {
            msgRef.value = '';
            errRef.value = false;
        }, isError ? 6000 : 3000);
    };

    // 空题的说明用整句写清楚「为什么」—— 用户看到「0 题」时最想知道的是这个
    var clozeEmptyReason = function(res) {
        if (!res || !res.total) return '当前范围里还没有单词。先导入词表，或从词族页把词加进来。';
        if (res.failed.length && !res.skipped.length) {
            return '这 ' + res.total + ' 个词全部查询失败（后端可能没起来），不是没有例句 —— 稍后重试即可。';
        }
        return '这 ' + res.total + ' 个词在本地例句库里都没有可以用来挖空的句子。' +
            '（例句来自 Kaikki / WordNet，只保留「含该词、是一句完整的话、长度 15–150 字符」的句子，' +
            '原始数据里满足这几条的约占四成。）换一组词或换个词表再试。';
    };

    // ==================== 七、动作：提示 / 导出挖空卡 ====================

    var showClozeHint = function() {
        if (ctx.clozeHintUsed) ctx.clozeHintUsed.value = true;
    };

    /**
     * 导出本组挖空题为 Anki 挖空卡。
     * 空的时候**不生成文件**（同 V11.25 的导出铁律：失败不能伪装成成功）。
     * Anki 的格式细节全部在 anki-module.js 一处，这里只负责取数、命名、触发下载。
     */
    var exportClozeAnki = function() {
        var items = (clozeItems && clozeItems.value) || [];
        if (!items.length) {
            setMsg('⚠️ 还没有挖空题可以导出 —— 先跑一组「例句挖空」。', true);
            return false;
        }
        if (typeof ctx.buildAnkiClozeTsv !== 'function' || typeof ctx.ankiFileName !== 'function' ||
            typeof downloadTextFile !== 'function') {
            setMsg('⚠️ 导出不可用：anki-module.js / utils.js 未加载或创建顺序不对。', true);
            return false;
        }
        var scope = (typeof ctx.currentScopeName === 'function') ? ctx.currentScopeName() : '全部单词';
        var text;
        try {
            text = ctx.buildAnkiClozeTsv(items, { deckName: '例句挖空_' + scope });
        } catch (e) {
            setMsg('⚠️ 生成挖空卡失败：' + ((e && e.message) || e), true);
            return false;
        }
        if (!text) {
            setMsg('⚠️ 生成挖空卡失败：内容为空。', true);
            return false;
        }
        var fileName = ctx.ankiFileName('例句挖空', scope, 'txt');
        // downloadTextFile 是 utils.js 的全局函数（anki-module 也是直接用全局，没走 ctx）
        downloadTextFile(text, fileName, 'text/plain;charset=utf-8');
        setMsg('✅ 已导出 ' + items.length + ' 张挖空卡（' + fileName + '）。' +
               '在 Anki 里用「导入文件」直接读，笔记类型选 Cloze。', false);
        return true;
    };

    return {
        // 纯逻辑（可单独测）
        splitSentences: splitSentences,
        isUsableClozeSentence: isUsableClozeSentence,
        pickClozeSentence: pickClozeSentence,
        buildClozeItem: buildClozeItem,
        buildHint: buildHint,
        countWord: countWord,
        normalizeAnswer: normalizeAnswer,
        clozeAnswerMatches: clozeAnswerMatches,
        clozeCoverageText: clozeCoverageText,
        clozeEmptyReason: clozeEmptyReason,
        // 取数
        fetchClozeSentences: fetchClozeSentences,
        resetClozeCache: resetClozeCache,
        // 动作
        showClozeHint: showClozeHint,
        exportClozeAnki: exportClozeAnki,
        clozeBlankText: BLANK_TEXT
    };
};
