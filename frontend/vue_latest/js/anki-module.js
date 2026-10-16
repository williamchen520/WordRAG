/**
 * anki-module.js（V11.25）—— 词表导入导出（T5）
 *
 * 定位：让单词本和外部工具互通。两个方向：
 *   导出  → 生成 Anki 能直接导入的文件（TSV）与通用 CSV
 *   导入  → 读懂 Anki 导出的「Notes in Plain Text」，也兼容普通 CSV / TSV / 纯词表
 *
 * 为什么导入要单独做一层解析：V11.9 的纯词表解析器按「首列=单词、其余=释义」切，
 * 遇到 Anki 导出的文件会出事 ——
 *   ① 头部行（#separator:tab 等）被当注释跳过，看着没问题；
 *      但真正的问题是**列的含义**：Anki 文件里第 3 列可能是 tags、第 1 列可能是
 *      notetype，照「第 2 列起都是释义」去读，标签就被混进释义里了。
 *   ② 释义里带分隔符时 Anki 会用 "" 包起来（`"n. 港口, 城市"`），
 *      朴素 split 会把一个字段劈成两个。
 *   ③ #html:true 时字段是 HTML（<br> 换行、&amp; 这类实体）。
 * 所以本模块提供**唯一一份**解析实现：`parseVocabText`。
 * vocab-module-v2 的 parseWordList 直接委托过来，不另起一套。
 *
 * Anki 的文件头规范（Anki 2.1.54+，2.1.55 起默认启用）：
 *   #key:value 成对写在文件顶部。可用键：separator / html / tags / columns /
 *   notetype / deck / notetype column / deck column / tags column / guid column。
 *   ⚠️ #separator 必须写在 #columns 之前（列名按刚设定的分隔符拆）。
 *   早期版本的 Anki 会把这些行当注释忽略，所以写了不会让文件变不可导入。
 *
 * 用法与项目其它模块一致：window.createAnkiModule(ctx)
 */
window.createAnkiModule = function (ctx) {
    var vocabDecks = ctx.vocabDecks;
    var activeDeckId = ctx.activeDeckId;
    var ankiExportMsg = ctx.ankiExportMsg;   // 导出结果提示（几秒后自动消失）
    var ankiExportErr = ctx.ankiExportErr;   // 提示是否为失败态

    // ==================== 一、纯函数：文本 → 结构化 ====================

    // Anki 的 #separator 既接受名字（Comma / Tab / …），也接受字面字符
    var SEP_BY_NAME = {
        comma: ',', semicolon: ';', tab: '\t', space: ' ', pipe: '|', colon: ':'
    };
    var sepLabel = function(sep) {
        if (sep === '\t') return 'Tab';
        if (sep === ',') return '逗号';
        if (sep === ';') return '分号';
        if (sep === '|') return '竖线';
        if (sep === ':') return '冒号';
        return '空白';
    };

    var stripBom = function(s) {
        return String(s == null ? '' : s).replace(/^\uFEFF/, '');
    };

    // Anki 用 #html:true 导出的字段是 HTML：<br> 是换行、实体是转义字符。
    // 先换行、再剥标签、最后还原实体 —— 顺序不能反，否则还原出来的 < 会被当标签吃掉。
    var ENTITIES = { nbsp: ' ', amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", '#39': "'" };
    var stripHtml = function(s) {
        var t = String(s == null ? '' : s);
        t = t.replace(/<br\s*\/?>/gi, '\n').replace(/<\/p\s*>/gi, '\n');
        t = t.replace(/<[^>]*>/g, '');
        return t.replace(/&([a-zA-Z#0-9]+);/g, function(m, name) {
            var k = name.toLowerCase();
            return Object.prototype.hasOwnProperty.call(ENTITIES, k) ? ENTITIES[k] : m;
        });
    };

    // 没有文件头时靠本行嗅探分隔符。制表符最可靠（Anki 自己导出就是 Tab），
    // 其次分号，再次逗号（半角与全角都认 —— 中文用户手打常用全角），最后退回空白。
    var sniffSeparator = function(line) {
        if (line.indexOf('\t') >= 0) return '\t';
        if (line.indexOf(';') >= 0) return ';';
        if (line.indexOf(',') >= 0 || line.indexOf('，') >= 0) return ',';
        return ' ';
    };

    // 按分隔符切一行，且**认引号**：字段被 "" 包住时里面的分隔符不算分隔符，
    // 连续两个 "" 还原成一个 "。这是 Anki 导出带标点释义时的写法。
    var splitRow = function(line, sep) {
        var out = [], cur = '', inQuote = false, i = 0, n = line.length;
        var isSepAt = function(p) {
            if (sep === ' ') return /\s/.test(line.charAt(p));
            var ch = line.charAt(p);
            if (sep === ',') return ch === ',' || ch === '，';
            return line.substr(p, sep.length) === sep;
        };
        while (i < n) {
            var ch = line.charAt(i);
            if (inQuote) {
                if (ch === '"') {
                    if (line.charAt(i + 1) === '"') { cur += '"'; i += 2; continue; }
                    inQuote = false; i++; continue;
                }
                cur += ch; i++; continue;
            }
            if (ch === '"' && cur === '') { inQuote = true; i++; continue; }
            if (isSepAt(i)) {
                out.push(cur); cur = '';
                i += (sep === ' ' || sep === ',' ? 1 : sep.length);
                continue;
            }
            cur += ch; i++;
        }
        out.push(cur);
        return out;
    };

    // 列号：Anki 的头部写的是「第几列」，从 1 开始数
    var columnIndex = function(raw) {
        var v = parseInt(raw, 10);
        return (isFinite(v) && v > 0) ? v - 1 : -1;
    };

    /**
     * 文本 → { rows, meta, formatLabel }
     * rows = [{ word, phonetic, meaning, tags }]
     *
     * 与旧版 parseWordList 的兼容点（这些行为一个都不能改，否则用户的旧文件会导错）：
     *   每行一个词；单词与释义可用 Tab / 逗号 / 空白分隔；# 或 // 开头是注释；
     *   行号与项目符号前缀（1. 1) 1、 - * •）自动去掉；单词只保留字母/连字符/撇号；
     *   单词 >45 字符丢弃；同文件内按单词去重。
     * 新增：Anki 文件头、引号字段、HTML 字段、特殊列（tags / notetype / deck / guid）。
     */
    var parseVocabText = function(text) {
        var rows = [];
        var meta = {};
        var formatLabel = '';
        var lines = stripBom(text).replace(/\r\n?/g, '\n').split('\n');

        // ---- 第一遍：摘出文件头，留下数据行 ----
        // 所有 # 开头的行都当注释（旧版行为），其中能对上 #key:value 的记进 meta。
        var dataLines = [];
        for (var i = 0; i < lines.length; i++) {
            var t = lines[i].trim();
            if (!t) continue;
            if (t.charAt(0) === '#') {
                var hm = t.match(/^#\s*([A-Za-z][A-Za-z ]*?)\s*:\s*(.*)$/);
                if (hm) meta[hm[1].toLowerCase().replace(/\s+/g, ' ')] = hm[2].trim();
                continue;
            }
            if (t.indexOf('//') === 0) continue;
            dataLines.push(lines[i]);
        }

        // ---- 分隔符：文件头优先，否则嗅探第一行 ----
        // declaredSep：只有文件头明确声明了分隔符，整文件才用同一个。
        // 没有声明时必须**逐行**嗅探（V11.9 就是这样）—— 用户手工整理的词表经常混着写：
        //   biology 生物学
        //   sad,伤心的
        // 若整文件定死一个分隔符，第二行就会被读成「整个词」，释义直接丢掉。
        var sep = ' ';
        var sepDeclared = false;
        var hint = String(meta['separator'] || '').toLowerCase().trim();
        if (hint) {
            if (SEP_BY_NAME[hint]) { sep = SEP_BY_NAME[hint]; sepDeclared = true; }
            else if (hint.length === 1) { sep = hint; sepDeclared = true; }
        } else if (dataLines.length) {
            sep = sniffSeparator(dataLines[0]);
        }

        var cTags = columnIndex(meta['tags column']);
        var cDeck = columnIndex(meta['deck column']);
        var cType = columnIndex(meta['notetype column']);
        var cGuid = columnIndex(meta['guid column']);
        var asHtml = /^true$/i.test(String(meta['html'] || ''));

        // V11.27：挖空卡（Cloze）识别 —— 认我们**自己**新加的导出格式。
        // 不认的后果很具体：用户把「例句挖空.txt」拖回导入框，`{{c1::port}}` 那行会被
        // 当成「一个很长的不认识的单词」拆开，导进来的全是垃圾，而且全程不报错。
        // 这正是 V11.25 立下的反面：失败不能伪装成成功。
        var isCloze = /^cloze$/i.test(String(meta['notetype'] || '').trim());
        if (!isCloze) {
            for (var cz = 0; cz < dataLines.length; cz++) {
                if (/\{\{c\d+::/.test(dataLines[cz])) { isCloze = true; break; }
            }
        }

        var isPhonetic = function(s) {
            return /^\/[^\/]+\/$/.test(s) || /^\[[^\]]+\]$/.test(s);
        };

        // ---- 第二遍：切行 ----
        var seen = {};
        for (var j = 0; j < dataLines.length; j++) {
            var line = dataLines[j].trim();
            if (!line) continue;
            // 行号 / 项目符号前缀
            line = line.replace(/^\s*(?:\d+\s*[.、)]|[-*•])\s*/, '');
            if (!line) continue;

            var parts = splitRow(line, sepDeclared ? sep : sniffSeparator(line));
            if (asHtml) {
                for (var q = 0; q < parts.length; q++) parts[q] = stripHtml(parts[q]);
            }

            // 按列用途归类。Anki 的语义是「第一个**普通**列进第一个字段」，
            // 所以特殊列既不当单词也不进释义。
            var word = '', meaningParts = [], tags = '';
            for (var c = 0; c < parts.length; c++) {
                var v = (parts[c] || '').trim();
                if (c === cTags) { tags = v; continue; }
                if (c === cDeck || c === cType || c === cGuid) continue;
                if (!word) { word = v; continue; }
                meaningParts.push(v);
            }

            // 音标：可能独占一列（port  /pɔːrt/  n. 港口），也可能并在释义开头
            // （port<Tab>/pɔːrt/ n. 港口）。后者旧版是**丢掉**的，这里保留下来 ——
            // 否则我们自己导出的文件再导回来，音标就没了（round-trip 会丢东西）。
            var phonetic = '';
            if (meaningParts.length >= 2 && isPhonetic(meaningParts[0])) {
                phonetic = meaningParts.shift();
            }
            var meaning = meaningParts.join(' ').trim();
            if (!phonetic) {
                var lead = meaning.match(/^\s*(\/[^\/]+\/|\[[^\]]+\])\s*/);
                if (lead) { phonetic = lead[1]; meaning = meaning.slice(lead[0].length); }
            }
            phonetic = phonetic.replace(/^\/|\/$|^\[|\]$/g, '').trim();
            meaning = meaning.replace(/^\s*\/[^\/]*\/\s*/, '').replace(/^\s*\[[^\]]*\]\s*/, '').trim();

            word = word.toLowerCase().replace(/[^a-z'-]/g, '');
            if (!word || word.length > 45) continue;
            if (seen[word]) continue;
            seen[word] = 1;
            rows.push({ word: word, phonetic: phonetic, meaning: meaning, tags: tags });
        }

        // 挖空卡一律**不产出任何行**：即使调用方只读 rows、不看 meta，也拿不到垃圾。
        // 宁可「导入 0 个词」也不要把句子当单词塞进词表。
        if (isCloze) rows = [];

        var colNames = String(meta['columns'] || '').split(sep)
            .map(function(s) { return s.trim(); }).filter(function(s) { return !!s; });

        var isAnki = !!(meta['separator'] || meta['columns'] || meta['html'] ||
                        meta['tags column'] || meta['deck'] || meta['notetype']);
        formatLabel = (isAnki ? 'Anki 导出格式' : '纯词表') + '（' +
            (sepDeclared ? sepLabel(sep) + ' 分隔' : '逐行自动识别分隔符') +
            (colNames.length ? '，' + colNames.length + ' 列' : '') +
            (asHtml ? '，含 HTML 标记已清理' : '') + '）';
        if (isCloze) formatLabel = 'Anki 挖空卡（Cloze）—— 不是词表，不能导入';

        return {
            rows: rows,
            meta: {
                // 没声明时留空 —— 这时每行自己的分隔符可能都不一样，
                // 硬报一个「文件分隔符」等于编数字。
                separator: sepDeclared ? sep : '',
                separatorDeclared: sepDeclared,
                separatorLabel: sepDeclared ? sepLabel(sep) : '',
                columns: colNames,
                html: asHtml,
                deck: meta['deck'] || '',
                notetype: meta['notetype'] || '',
                tagsColumn: cTags,
                isAnki: isAnki,
                isCloze: isCloze,
                headerCount: Object.keys(meta).length
            },
            formatLabel: formatLabel
        };
    };

    // 给「已读取文件」那行提示用：说出识别成什么格式、拆出几个词
    var describeVocabFile = function(text) {
        var r = parseVocabText(text);
        if (r.meta && r.meta.isCloze) {
            return '这是 Anki 挖空卡文件（Cloze），不是词表 —— 里面一行一道填空题，导入会把句子当单词，已拒绝';
        }
        return '已读取，识别为 ' + r.formatLabel + '，解析出 ' + r.rows.length + ' 个单词';
    };

    // 给导入路径用的守卫：是挖空卡就明确拒绝，并给出人话原因。
    // 返回 '' 表示可以导入。
    var clozeRejectReason = function(text) {
        var r = parseVocabText(text);
        return (r.meta && r.meta.isCloze)
            ? '这是 Anki 挖空卡文件（例句挖空），不是词表：里面每行是一句带 {{c1::…}} 的填空题，' +
              '当成词表导入只会得到一堆乱码单词。要练挖空请去「单词本 → 测验 → 例句挖空」。'
            : '';
    };

    // ==================== 二、纯函数：结构化 → 文件内容 ====================

    // 释义合成一行给 Anki 用：音标放最前面，像词典那样。
    // 这样只有两列，用户的 Basic 模板（Front / Back）不用改映射就能直接用 ——
    // 若把音标单列出来，两字段的模板会把第 3 列丢掉，等于白导。
    var foldMeaning = function(w) {
        var ph = String((w && w.phonetic) || '').trim().replace(/^\/|\/$/g, '');
        var mn = String((w && w.meaning) || '').trim();
        if (!ph) return mn;
        return mn ? ('/' + ph + '/ ' + mn) : ('/' + ph + '/');
    };

    var oneLine = function(s) {
        return String(s == null ? '' : s).replace(/[\r\n]+/g, ' ').trim();
    };

    // 字段里不能出现分隔符或换行，否则一行变两行。导出前一律拉平。
    var flatField = function(s) {
        return oneLine(s).replace(/\t/g, ' ');
    };

    // RFC4180 风格：含分隔符 / 引号 / 换行（以及全角逗号，因为我们的解析器也认它）
    // 的字段用 "" 包起来，内部引号写成两个。
    var csvField = function(s, sep) {
        var t = String(s == null ? '' : s);
        var needQuote = t.indexOf(sep) >= 0 || t.indexOf('"') >= 0 || /[\r\n]/.test(t) ||
                        (sep === ',' && t.indexOf('，') >= 0);
        return needQuote ? ('"' + t.replace(/"/g, '""') + '"') : t;
    };

    // Anki 的文本导入对所有分隔符都走同一套解析：字段被 "" 包住时引号算转义。
    // 所以含引号的字段必须自己加引号 —— 否则释义**以**引号开头时（如 `"引号"测试`），
    // Anki 会把它当成被引起来的字段，引号直接被吃掉。这与 csvField 是同一条规则，
    // 只是分隔符不同（拉平后 Tab 与换行已不可能出现在字段里）。
    var tsvField = function(s) {
        var t = flatField(s);
        return t.indexOf('"') >= 0 ? ('"' + t.replace(/"/g, '""') + '"') : t;
    };

    // 单词本里的词 → 待导出的行。顺序固定按字母排（同样的数据必须导出同样的文件，
    // 否则「导出了两次，内容却不一样」，没法比对也没法测）。
    var collectWords = function() {
        var list = ctx.wordsInActiveDeck ? ctx.wordsInActiveDeck() : null;
        if (!list) {
            throw new Error('wordsInActiveDeck 未加载（vocab-module-v2.js 是否已创建？）');
        }
        return list.slice().sort(function(a, b) {
            return String(a.word).localeCompare(String(b.word));
        });
    };

    // 当前范围的名字（用于文件名、#deck 与提示文案），与界面上的选择保持同一来源
    var currentScopeName = function() {
        var id = activeDeckId && activeDeckId.value;
        if (!id) return '全部单词';
        var d = (vocabDecks && vocabDecks.value) ? vocabDecks.value[id] : null;
        return (d && d.name) ? d.name : '词表';
    };

    var exportDateStr = function() {
        var d = new Date();
        var pad = function(n) { return (n < 10 ? '0' : '') + n; };
        return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
    };

    // 导出文件名：`<前缀>_<范围名>_<日期>.<扩展名>`。
    // 前缀只在这里拼一次 —— 词表导出与挖空卡导出的命名规则必须是同一套，
    // 否则两个入口很快就会各自漂移（一个用 `-`、一个用 `_`，日期位数还不一样）。
    var ankiFileName = function(prefix, scopeName, ext) {
        return oneLine(prefix) + '_' + sanitizeFileName(scopeName, '导出') + '_' +
            exportDateStr() + '.' + ext;
    };

    var exportFileName = function(scopeName, ext) {
        return ankiFileName('单词本', scopeName, ext);
    };

    /**
     * Anki TSV（.txt）—— 拖进 Anki 就能导入。
     * 头部顺序是有讲究的：#separator 必须在 #columns 之前（列名按刚设的分隔符拆）。
     */
    var buildAnkiTsv = function(words, opts) {
        var deck = oneLine((opts && opts.deckName) || '');
        var out = [];
        out.push('#separator:Tab');
        out.push('#html:false');
        out.push('#columns:单词\t释义');
        if (deck) out.push('#deck:' + deck);
        out.push('#tags:vocab-agent');
        for (var i = 0; i < words.length; i++) {
            out.push([tsvField(words[i].word), tsvField(foldMeaning(words[i]))].join('\t'));
        }
        return out.join('\n') + '\n';
    };

    /**
     * 通用 CSV（.csv）—— Excel / Numbers / Google Sheets / Anki 都能吃。
     * 带 UTF-8 BOM：不加的话 Windows 版 Excel 打开就是乱码。
     * 头部同样用 # 行（Anki 认，表格软件里只是两行文字，删掉即可），
     * 这样「给表格用」和「给 Anki 用」不必分成两份代码。
     */
    var buildCsv = function(words, opts) {
        var deck = oneLine((opts && opts.deckName) || '');
        var out = [];
        out.push('#separator:Comma');
        out.push('#html:false');
        out.push('#columns:单词,释义');
        if (deck) out.push('#deck:' + deck);
        out.push('#tags:vocab-agent');
        for (var i = 0; i < words.length; i++) {
            out.push([csvField(flatField(words[i].word), ','),
                      csvField(foldMeaning(words[i]), ',')].join(','));
        }
        return '\uFEFF' + out.join('\n') + '\n';
    };

    /**
     * Anki **挖空卡**（Cloze）TSV —— 例句挖空题的导出格式。
     *
     * 与 buildAnkiTsv 的区别：那边是「单词 / 释义」两列的 Basic 模板；
     * 这边**只有一列** Text，内容里带 `{{c1::答案}}` —— Anki 靠这个标记切出填空题。
     * 文件头里已经写了 `#notetype:Cloze`，导入时笔记类型会自动选中 Cloze，不必手选。
     *
     * 单列是有讲究的：Anki 文档说得很直白 —— 模板字段数少于列数时，**多出来的列会被丢掉**。
     * 挖空卡只有一个 Text 字段，所以列数必须是 1，多一列就等于白导。
     */
    var buildAnkiClozeTsv = function(items, opts) {
        var deck = oneLine((opts && opts.deckName) || '');
        var rows = [];
        for (var i = 0; i < (items || []).length; i++) {
            var t = clozeCardText(items[i]);
            if (t) rows.push(t);
        }
        if (!rows.length) return '';       // 没有可导出的内容 -> 空串，由调用方决定不产文件
        var out = [];
        out.push('#separator:Tab');
        out.push('#html:false');
        out.push('#notetype:Cloze');
        out.push('#columns:Text');
        if (deck) out.push('#deck:' + deck);
        out.push('#tags:vocab-agent');
        for (var j = 0; j < rows.length; j++) out.push(rows[j]);
        return out.join('\n') + '\n';
    };

    // 题面 parts -> 带 {{c1::…}} 的一行。
    // 结构不对（没有 parts）就返回 ''，由 buildAnkiClozeTsv 过滤掉 ——
    // 导出一行空的会变成一张空白卡，那比少一张更难发现。
    var clozeCardText = function(item) {
        var parts = (item && item.parts) || [];
        if (!parts.length) return '';
        var s = '';
        for (var i = 0; i < parts.length; i++) {
            var p = parts[i] || {};
            if (p.blank) {
                var ans = oneLine(p.t || (item && item.answer) || '');
                if (!ans) return '';
                s += '{{c1::' + ans + '}}';
            } else if (p.t) {
                s += p.t;
            }
        }
        // flatField：例句里若混进制表符/换行，一行会裂成两行
        return /^\s*$/.test(s) ? '' : flatField(s);
    };

    // ==================== 三、动作：导出到文件 ====================

    var _msgTimer = null;
    var setMsg = function(text, isError) {
        ankiExportMsg.value = text;
        ankiExportErr.value = !!isError;
        if (_msgTimer) clearTimeout(_msgTimer);
        _msgTimer = setTimeout(function() {
            ankiExportMsg.value = '';
            ankiExportErr.value = false;
        }, isError ? 6000 : 3000);
    };

    /**
     * 导出当前范围（选中的词表；没选就是全部单词）。
     * kind: 'anki'（TSV，带 Anki 文件头）| 'csv'（通用 CSV）
     * 空的时候**不生成文件** —— 导出一个只有表头的空文件，用户到 Anki 里才发现，
     * 比当场被拦住更糟。
     */
    var exportVocab = function(kind) {
        var fmt = (kind === 'csv') ? 'csv' : 'anki';
        var scope = currentScopeName();
        var words;
        try {
            words = collectWords();
        } catch (err) {
            setMsg('❌ 导出失败：' + (err && err.message ? err.message : err), true);
            return false;
        }
        if (!words.length) {
            setMsg('⚠️「' + scope + '」里还没有单词，没有可导出的内容', true);
            return false;
        }
        try {
            var content, ext, mime;
            if (fmt === 'csv') {
                content = buildCsv(words, { deckName: scope });
                ext = 'csv';
                mime = 'text/csv;charset=utf-8';
            } else {
                content = buildAnkiTsv(words, { deckName: scope });
                ext = 'txt';
                mime = 'text/plain;charset=utf-8';
            }
            var name = downloadTextFile(content, exportFileName(scope, ext), mime);
            setMsg('✅ 已导出「' + scope + '」' + words.length + ' 个单词：' + name, false);
            return true;
        } catch (err) {
            console.error('导出词表失败:', err);
            setMsg('❌ 导出失败：' + (err && err.message ? err.message : err), true);
            return false;
        }
    };

    return {
        // 纯函数（无副作用，便于测试）
        parseVocabText: parseVocabText,
        describeVocabFile: describeVocabFile,
        buildAnkiTsv: buildAnkiTsv,
        buildCsv: buildCsv,
        buildAnkiClozeTsv: buildAnkiClozeTsv,
        foldMeaning: foldMeaning,
        stripHtml: stripHtml,
        sniffSeparator: sniffSeparator,
        splitRow: splitRow,
        csvField: csvField,
        exportFileName: exportFileName,
        ankiFileName: ankiFileName,
        currentScopeName: currentScopeName,
        clozeRejectReason: clozeRejectReason,
        // 动作
        exportVocab: exportVocab
    };
};
