/**
 * sense-tag-module.js（V11.35）
 *
 * 义项级「语域 / 主题」标签的展示层。
 *
 * 背景（实测，见 tests/measure_register_gap.py）：
 * 库里 `words` 表**没有 tags 列** —— `build_unified_db.py:161-166` 只取了
 * `sense['glosses']`，把 `sense['tags']` / `sense['topics']` 整段丢掉了。
 * 所以语域与主题一直是「源里有、库里 0」。
 *
 * V11.35 用 `word_sense_tags(word_id, def_index, kind, tag, rank)` 补上，
 * 后端 `/api/word/<w>` 返回两个字段：
 *   metadata.definition_tags = { "释义下标": { registers: [{code,label,group}],
 *                                              topics: [{raw,label}] } }
 *   metadata.tag_stats       = { available, register_defs, topic_defs,
 *                                topics_total, topics_shown, topics_hidden }
 *
 * 三条不能违反的约束：
 * 1. **标签文字和顺序来自后端**，本模块不保留任何映射表（铁律 12；
 *    词性在 V11.34 就是这么做的，见 pos_norm.py）。
 * 2. **标签是义项级的**：必须按 `def.index`（= merged.definitions 的下标）取，
 *    不能按词取 —— 实测 19.93% 的条目只有部分义项带语域标签，
 *    按词打标会把「银行」说成俚语，只因同一行的「Money; profit.」是俚语。
 * 3. **隐藏必须报数**：收敛表外的主题存库但不展示，
 *    `tag_stats.topics_hidden` 必须显示给用户，不能悄悄吞掉。
 */
window.createSenseTagModule = function(ctx) {
    var wordInfo = ctx.wordInfo;

    function meta() {
        var wi = wordInfo && wordInfo.value;
        var m = wi && wi.metadata;
        return (m && typeof m === 'object') ? m : null;
    }

    // 释义下标 → 标签。没有（老后端 / 这个词本来就没标签）时返回空对象，
    // 而不是 null —— 模板里少一层判空，且「没有」和「出错」在界面上都等于「不显示」，
    // 真正区分这两者的是 tag_stats.available。
    var definitionTags = computed(function() {
        var m = meta();
        var t = m && m.definition_tags;
        if (!t || typeof t !== 'object' || Array.isArray(t)) return {};
        return t;
    });

    var tagStats = computed(function() {
        var m = meta();
        var s = m && m.tag_stats;
        if (!s || typeof s !== 'object' || Array.isArray(s)) {
            return {
                available: false,
                register_defs: 0,
                topic_defs: 0,
                topics_total: 0,
                topics_shown: 0,
                topics_hidden: 0
            };
        }
        return {
            // 缺表时后端显式给 false（不是静默省略）。这里保留原值，交给界面决定怎么说。
            available: s.available !== false,
            register_defs: Number(s.register_defs) || 0,
            topic_defs: Number(s.topic_defs) || 0,
            topics_total: Number(s.topics_total) || 0,
            topics_shown: Number(s.topics_shown) || 0,
            topics_hidden: Number(s.topics_hidden) || 0
        };
    });

    function itemOf(index) {
        var t = definitionTags.value;
        if (!t || typeof t !== 'object') return null;
        var item = t[String(index)];
        return (item && typeof item === 'object') ? item : null;
    }

    /** 该条释义的语域标签（已由后端按「组 → 组内固定顺序」排好） */
    function defRegisters(index) {
        var item = itemOf(index);
        if (!item || !Array.isArray(item.registers)) return [];
        return item.registers;
    }

    /** 该条释义的主题标签（后端只给「最具体且有中文标签」的那一个） */
    function defTopics(index) {
        var item = itemOf(index);
        if (!item || !Array.isArray(item.topics)) return [];
        return item.topics;
    }

    // 整词汇总：每个语域出现在几条释义上。顺序沿用后端给的顺序（首次出现即定序），
    // 前端**不重排** —— 排序位是收敛表的事。
    var registerSummary = computed(function() {
        var t = definitionTags.value;
        if (!t || typeof t !== 'object') return [];
        var order = [];
        var byCode = {};
        for (var k in t) {
            if (!Object.prototype.hasOwnProperty.call(t, k)) continue;
            var regs = (t[k] && t[k].registers) || [];
            for (var i = 0; i < regs.length; i++) {
                var r = regs[i];
                if (!r || !r.code) continue;
                if (!byCode[r.code]) {
                    byCode[r.code] = { code: r.code, label: r.label || r.code, group: r.group || '', count: 0 };
                    order.push(r.code);
                }
                byCode[r.code].count += 1;
            }
        }
        var out = [];
        for (var j = 0; j < order.length; j++) out.push(byCode[order[j]]);
        return out;
    });

    // 汇总条要不要出现：有语域标签，或者有被隐藏的领域标签（必须让用户知道少了东西）
    var showTagSummary = computed(function() {
        return registerSummary.value.length > 0 || tagStats.value.topics_hidden > 0;
    });

    // 有语域标签但没有一条释义能显示时，说明是「数据在、渲染没接上」，不是「没标签」。
    // 把这种自相矛盾显式暴露出来（铁律 2：失败不许伪装成功）。
    var tagMismatch = computed(function() {
        var st = tagStats.value;
        if (!st.available) return false;
        if (st.register_defs === 0) return false;
        return registerSummary.value.length === 0;
    });

    return {
        definitionTags: definitionTags,
        tagStats: tagStats,
        registerSummary: registerSummary,
        showTagSummary: showTagSummary,
        tagMismatch: tagMismatch,
        defRegisters: defRegisters,
        defTopics: defTopics
    };
};
