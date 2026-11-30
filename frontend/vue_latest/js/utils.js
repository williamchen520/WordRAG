/**
 * utils.js（V11.7 模块化拆分）
 *
 * 纯工具函数：不依赖 setup 闭包，直接以文件级全局函数提供。
 */

        // V11.127：请求票据 —— 换词竞态（stale response）的**唯一**实现，前端不许各写一套。
        //
        // 要防的是「迟到的旧响应覆盖新状态」：连点两个词时，先发出的慢请求后到，
        // 会把 A 的释义 / 搭配写到 B 名下；多个子面板还会互相错位
        // （wordInfo 已经换成 B，搭配面板还是 A 的）。
        //
        // 为什么不用 AbortController：本地 Flask 后端 abort 只省一次 JSON 解析，
        // 而 abort 与「响应已在途中」是赛跑，各浏览器行为不一致；
        // 真正要保证的是**赋值那一刻的时序**，票据能确定性地做到。
        //
        // 用法：var t = ticket.next();        // 领票（同时作废此前所有在途请求）
        //       ...async...
        //       if (ticket.isStale(t)) return;   // 这张票已被新请求作废 → 丢弃本次结果
        //
        // ⚠️ 一张票只能守**一条**请求链。并行且彼此独立的请求（如搭配 / 共现）必须各用一张，
        //    否则它们会互相作废 —— 表现为「只有一个面板能出数据」。
        // ⚠️ 换词/关闭面板的 reset* 必须调用 next()；只清状态不作废票，迟到的响应仍会合法落盘。
        var createSeqTicket = function() {
            var seq = 0;
            return {
                next: function() { seq += 1; return seq; },
                current: function() { return seq; },
                isStale: function(t) { return t !== seq; }
            };
        };

        // V11.128：键盘可达性指令 `v-press` —— 「可点击的 div/span 能被 Tab 到、能按回车」的
        // **唯一**实现。模板里 49 处可点击的非 button 元素全靠它，不许各写一遍 keydown。
        //
        // 为什么用指令而不是把元素都换成 <button>：这些元素是表格里的 chip、卡片、表头，
        // 换成 button 要重写 49 处样式（button 有 UA 默认 padding/border/字号/居中）。
        // 指令只补「键盘行为」，视觉一行不动。
        //
        // 为什么是 `el.click()` 而不是重新调一次表达式：`el.click()` 走的正是元素上已有的
        // `@click` 处理器 —— 表达式只有一份，`.stop` / `.self` / `.prevent` 这些修饰符
        // 也照旧生效。若在这里再拼一次表达式，就成了第二份实现，早晚与 @click 走偏。
        //
        // 空格必须 preventDefault：否则按空格同时滚动页面，页面一滚焦点就跑。
        var PRESS_KEYS = { Enter: 1, ' ': 1, Spacebar: 1 };   // Spacebar 是 IE/旧 Edge 的 key
        var isPressKey = function(e) {
            return !!(e && PRESS_KEYS[e.key]);
        };

        var createPressDirective = function() {
            return {
                mounted: function(el, binding) {
                    var tag = (el.tagName || '').toUpperCase();
                    // 原生可聚焦元素本来就有键盘行为，重复加 role 反而会改掉它的语义
                    if (tag === 'BUTTON' || tag === 'A' || tag === 'INPUT'
                            || tag === 'TEXTAREA' || tag === 'SELECT') {
                        return;
                    }
                    if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
                    if (!el.hasAttribute('role')) el.setAttribute('role', 'button');

                    var handler = function(e) {
                        if (!isPressKey(e)) return;
                        if (binding.value === false) return;      // v-press="false" 可停用
                        if (e.key !== 'Enter') e.preventDefault();
                        if (typeof el.click === 'function') el.click();
                    };
                    el.__pressHandler = handler;
                    el.addEventListener('keydown', handler);
                },
                unmounted: function(el) {
                    // 这些元素大量写在 v-if 里，进出频繁；不解绑会攒内存
                    if (el.__pressHandler) {
                        el.removeEventListener('keydown', el.__pressHandler);
                        el.__pressHandler = null;
                    }
                }
            };
        };

        var getTodayStr = function() {
            var d = new Date();
            return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
        };

        // V11.128：跨天信号。
        // 三个模板里高频调用的汇总函数改成了 computed（getDailyPlan 35 次 /
        // getStudyReport 15 次 / getVocabStats 10 次），它们都依赖「今天是哪一天」，
        // 而 getTodayStr() 是普通函数、**不是响应式依赖** —— 应用开着过夜后
        // computed 不会自己失效，会把昨天的计划一直显示到有人改了单词本为止。
        //
        // 所以加一个只当"信号"用的 ref：值仍是当天日期，但它变了就等于告诉所有
        // computed「跨天了，重算」。取值一律仍走 getTodayStr()（computed 内部自己调），
        // 不复用 todayRef.value —— 免得两处对"今天是哪天"各有一份。
        var todayRef = Vue.ref(getTodayStr());

        // 每分钟看一次，**只在日期真的变了才写**（写 ref 会触发一次全树重渲染，
        // 每分钟白写一次等于每分钟白渲染一次）。
        var startDayTicker = function() {
            var t = setInterval(function() {
                var now = getTodayStr();
                if (now !== todayRef.value) todayRef.value = now;
            }, 60000);
            // Node（无头回归）里 setInterval 会吊住事件循环，进程退不出去；
            // unref 让它不参与「还有没有活干」的判断。浏览器没有这个方法，跳过。
            if (t && typeof t.unref === 'function') t.unref();
            return t;
        };

        var addDays = function(dateStr, days) {
            var d = new Date(dateStr);
            d.setDate(d.getDate() + days);
            return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
        };

        var daysBetween = function(date1, date2) {
            var d1 = new Date(date1), d2 = new Date(date2);
            return Math.floor((d2 - d1) / (1000*60*60*24));
        };

        var extractWord = function(item) {
            if (!item) return '';
            if (typeof item === 'string') return item.trim();
            if (typeof item === 'object') {
                return (item.target || item.word || item.text || item.name || item.id || '').trim();
            }
            return '';
        };

        var extractRelationType = function(item) {
            if (!item) return 'related';
            if (typeof item === 'object') {
                return item.relation || item.type || item.rel_type || 'related';
            }
            return 'related';
        };

        var typeGroup = function(type) {
            return (RELATION_GROUPS && RELATION_GROUPS[type]) || 'related';
        };

        var getNodeColor = function(type) {
            return (NODE_GROUP_COLORS && NODE_GROUP_COLORS[typeGroup(type)]) || NODE_COLORS.default;
        };

        var getNodeBorderColor = function(type) {
            return (EDGE_GROUP_COLORS && EDGE_GROUP_COLORS[typeGroup(type)]) || EDGE_COLORS.default;
        };

        var getEdgeColor = function(type) {
            return (EDGE_GROUP_COLORS && EDGE_GROUP_COLORS[typeGroup(type)]) || EDGE_COLORS.default;
        };

        // V11.100+（D 同形归一）：把一个词形归一到「书写键」—— 只抹平**同一个词形的书写差异**：
        // 附标（βίος / βῐ́ος）与希腊字母的拉丁转写（λόγος / logos）。
        // ⚠️ **不做语言学判断**：保留 `*` 前缀（重建形 ≠ 实际词形）、`-` 前缀（词缀 ≠ 词）；
        //    也**不合并** `-logy` / `-logia`（那是不同语言的不同词形，数据里没有「同一词源 id」，
        //    硬合就是编事实 —— 见 AGENTS 铁律「AI 只组织语言、不产生事实」）。
        var GREEK_TO_LATIN = {
            'α': 'a', 'β': 'b', 'γ': 'g', 'δ': 'd', 'ε': 'e', 'ζ': 'z', 'η': 'e',
            'θ': 'th', 'ι': 'i', 'κ': 'k', 'λ': 'l', 'μ': 'm', 'ν': 'n', 'ξ': 'x',
            'ο': 'o', 'π': 'p', 'ρ': 'r', 'σ': 's', 'ς': 's', 'τ': 't', 'υ': 'u',
            'φ': 'ph', 'χ': 'ch', 'ψ': 'ps', 'ω': 'o'
        };

        var variantKey = function(label) {
            var s = String(label == null ? '' : label);
            if (s.normalize) s = s.normalize('NFD');   // 拆出组合附标
            s = s.replace(/\p{M}/gu, '');              // 去掉所有组合记号（重音/长短/呼吸符）
            s = s.toLowerCase();
            var out = '';
            for (var i = 0; i < s.length; i++) {
                var ch = s.charAt(i);
                out += (GREEK_TO_LATIN[ch] || ch);
            }
            return out;
        };

        // V11.101+（E 悬停卡片）：悬停提示从「一行文本」升级成结构化卡片。
        // ⚠️ 标签来自词库（可能含 < > & " '），卡片用 innerHTML 渲染 —— **必须转义**，
        //    否则一个带尖括号的词形就能往页面里塞 HTML。
        var escapeHtml = function(s) {
            return String(s == null ? '' : s).replace(/[&<>"']/g, function(c) {
                return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
            });
        };

        // ele：cytoscape 元素（需要 isNode() / data()）；relationTypeName：类型 → 中文名
        var buildHoverTipHtml = function(ele, relationTypeName) {
            if (!ele) return '';
            var nameOf = function(t) {
                return (typeof relationTypeName === 'function') ? relationTypeName(t) : t;
            };
            if (ele.isNode && ele.isNode()) {
                var type = ele.data('type') || 'default';
                var depth = ele.data('depth') || 0;
                var label = ele.data('label') || '';
                var variants = ele.data('variants') || [];
                var color = getNodeColor(type);
                var html = '<div class="cy-tip-head"><span class="cy-tip-word">' + escapeHtml(label) + '</span></div>';
                html += '<div class="cy-tip-row"><span class="cy-tip-dot" style="background:' + color + '"></span>'
                    + escapeHtml(nameOf(type)) + '</div>';
                html += '<div class="cy-tip-row cy-tip-meta">第 ' + escapeHtml(depth) + ' 层 · 单击看释义</div>';
                if (variants.length > 1) {
                    html += '<div class="cy-tip-row cy-tip-meta">写法：'
                        + variants.map(escapeHtml).join(' / ') + '</div>';
                }
                return html;
            }
            var rel = ele.data('relation') || 'default';
            var rc = getEdgeColor(rel);
            return '<div class="cy-tip-row"><span class="cy-tip-dot" style="background:' + rc + '"></span>'
                + escapeHtml(nameOf(rel)) + '</div>';
        };

        var getNodeWidth = function(label) {
            if (!label) return GRAPH_CONFIG.nodeMinWidth;
            var charCount = label.length;
            var width = charCount * GRAPH_CONFIG.nodeCharWidth + 20;
            return Math.max(width, GRAPH_CONFIG.nodeMinWidth);
        };

        // V11.25：文件下载与文件名清洗 —— 图谱导出（V11.20）与词表导出共用，
        // 免得两处各写一份「哪些字符非法」的规则，迟早有一处漏掉某个字符。
        //
        // 非法字符表：Windows 禁止 \ / : * ? " < > |，另外空白会变成下划线
        // （文件名里带空格在命令行里很烦人）。
        var sanitizeFileName = function(name, fallback) {
            var s = String(name == null ? '' : name).replace(/[\\/:*?"<>|\s]+/g, '_').replace(/^_+|_+$/g, '');
            return s.slice(0, 80) || (fallback || 'export');
        };

        // 把 URL（data: 或 blob:）挂到一个临时 <a> 上点一下，触发浏览器下载。
        // callback = 下载真正开始后要执行的清理（如 revokeObjectURL）。
        var triggerDownload = function(url, fileName, revoke) {
            var safe = sanitizeFileName(fileName);
            var link = document.createElement('a');
            link.download = safe;
            link.href = url;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            if (revoke) { try { URL.revokeObjectURL(url); } catch (e) {} }
            return safe;
        };

        // 文本内容 → 文件。mime 默认按 UTF-8 文本处理。
        var downloadTextFile = function(content, fileName, mime) {
            var blob = new Blob([content], { type: mime || 'text/plain;charset=utf-8' });
            var url = URL.createObjectURL(blob);
            return triggerDownload(url, fileName, true);
        };

        // ==================== V11.26：本地存储的形态守卫 ====================
        //
        // 背景（这是真实浏览器验收挖出来、当时没修的第二个断层）：
        // 这些键以前一律是「JSON.parse 完直接塞进状态」，没有任何形态校验。
        // 一旦存进去的是数组（`[]` 恰好是「空单词本」最容易被写成的东西），
        // 后果全程**不报错**：
        //   ① 所有 `Object.keys(vocabWords.value)` 拿到空列表 -> 今日复习 / 曲线 / 报告全空；
        //   ② 写词是 `vocabWords.value['port'] = {...}`，落在数组的**非索引属性**上，
        //      JSON.stringify 不会带上它们 -> 「加词成功、刷新就没了」。
        // 也就是「数组形态会让复习静默失效」。更糟的是 `vue_demo_history`：
        // 那处 JSON.parse 连 try/catch 都没有，存坏一次就是 **setup 期抛错 = 整站白屏**，
        // 用户除了自己去清站点数据没有任何自救路径。
        //
        // 所以规矩是：**凡把外部数据整块塞进状态，先验形态**。
        // 形态不对 ⇒ 不塞（返回空值，应用照常启动）+ 原文备份到 `<key>__bak` + console.warn，
        // 并由调用方把这件事实摆到界面上 —— 静默重置等于替用户销毁了他自己攒的数据。
        var isPlainObject = function(v) {
            return !!v && typeof v === 'object' && !Array.isArray(v);
        };

        // 给用户看的形态名（`typeof []` 是 'object'，直接报给用户等于没说）
        var storeShapeName = function(v) {
            if (v === null) return 'null';
            if (Array.isArray(v)) return '数组';
            if (typeof v === 'string') return '字符串';
            if (typeof v === 'number') return '数字';
            if (typeof v === 'boolean') return '布尔值';
            if (v === undefined) return 'undefined';
            return typeof v;
        };

        var backupCorruptStore = function(backupKey, raw, key, why) {
            try { localStorage.setItem(backupKey, raw); } catch (e) {}
            // 备份键也要能看见：用户数据没被删，只是换了地方
            console.warn('[store] ' + key + ' 读不出来（' + why + '），已忽略；原文备份在 ' + backupKey);
        };

        // 读一个 JSON 键，按期望形态校验后返回。
        //   readStoreJson('vue_vocab_words')            期望 {} 字典
        //   readStoreJson('vue_demo_history', 'array')  期望 [] 数组
        // 返回 { status, value, raw }
        //   status: 'ok' | 'missing' | 'bad-json' | 'bad-shape'
        //   value : 可安全使用的值（非 ok 时是空字典 / 空数组）
        //   raw   : 原始字符串（备份与提示用）
        var readStoreJson = function(key, kind, backupKey) {
            var wantArray = kind === 'array';
            var emptyValue = wantArray ? [] : {};
            var bak = backupKey || (key + '__bak');
            var raw;
            try { raw = localStorage.getItem(key); }
            catch (e) { return { status: 'missing', value: emptyValue, raw: null }; }
            if (raw === null || raw === undefined || raw === '') {
                return { status: 'missing', value: emptyValue, raw: null };
            }
            var parsed;
            try { parsed = JSON.parse(raw); }
            catch (e) {
                backupCorruptStore(bak, raw, key, '不是合法 JSON');
                return { status: 'bad-json', value: emptyValue, raw: raw };
            }
            if (wantArray) {
                if (!Array.isArray(parsed)) {
                    backupCorruptStore(bak, raw, key, '期望数组，实际是' + storeShapeName(parsed));
                    return { status: 'bad-shape', value: [], raw: raw };
                }
                // 元素也得是能直接渲染的东西：历史记录只接受非空字符串
                // （对象元素会被模板渲染成 "[object Object]"，比没有更糟）
                var cleaned = parsed.filter(function(x) {
                    return typeof x === 'string' && x.trim() !== '';
                });
                return { status: 'ok', value: cleaned, raw: raw };
            }
            if (!isPlainObject(parsed)) {
                backupCorruptStore(bak, raw, key, '期望字典，实际是' + storeShapeName(parsed));
                return { status: 'bad-shape', value: {}, raw: raw };
            }
            return { status: 'ok', value: parsed, raw: raw };
        };

        // 写 JSON。返回是否成功。
        // setItem 在两种正常使用下会抛：隐私模式禁写、配额满（QuotaExceededError）。
        // 以前这里裸调用 —— 抛出去就是「点一下按钮页面炸了」。
        // 现在吞掉异常并返回 false，由调用方决定怎么提示（但**不许当成功**）。
        var writeStoreJson = function(key, value) {
            try {
                localStorage.setItem(key, JSON.stringify(value));
                return true;
            } catch (e) {
                console.warn('[store] 写入 ' + key + ' 失败（' + ((e && e.name) || '未知') + '）：' +
                    ((e && e.message) || ''));
                return false;
            }
        };

        // 把若干次 readStoreJson 的结果里「读不出来」的那些拼成一句给用户看的话。
        //   items: [{ name: '单词本', status, backup }]
        // 返回 '' 表示一切正常。出现非空字符串就必须显示 —— 别静默重置。
        //
        // 文案刻意写得**短**：同一个页面可能有两处都读不出来（搜索历史 + 单词本），
        // 两句话会被拼在一起，长文案拼起来就成了啰嗦的复读机。
        // 也不写「有 N 处」—— 每个调用点只知道自己这组里有几处，写出来会互相矛盾。
        var storeProblemText = function(items) {
            var bad = (items || []).filter(function(it) {
                return it && (it.status === 'bad-json' || it.status === 'bad-shape');
            });
            if (!bad.length) return '';
            var names = bad.map(function(it) {
                return it.name + '（' + (it.status === 'bad-json' ? 'JSON 解析失败' : '形态不对') + '）';
            });
            var baks = bad.map(function(it) { return it.backup; }).filter(Boolean);
            return '⚠️ 本地数据读不出来：' + names.join('、') +
                '。已按空数据启动，内容没删，原文存在 ' + baks.join('、') + '。';
        };

        var fallbackCopy = function(text) {
            var textarea = document.createElement('textarea');
            textarea.value = text;
            textarea.style.position = 'fixed';
            textarea.style.opacity = '0';
            document.body.appendChild(textarea);
            textarea.select();
            try { document.execCommand('copy'); } catch (e) {}
            document.body.removeChild(textarea);
        };
