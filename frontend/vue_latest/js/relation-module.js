/**
 * relation-module.js —— 关系面板（筛选 / 分组 / 颜色 / 标签 / 分页）
 *
 * 从 app.js setup() 拆出（V11.121 之后的模块化收口）：关系面板原先内联在主入口，
 * 与词条正文展示、单词本、图谱交错，主文件因此膨胀到 2700+ 行。
 * 本模块只负责「把 wordInfo 里的关系词按 数据源 / 分类槽 / 标签 展开、筛选、分组」：
 *   1. relationItems：把五源联合索引拍平成带 slot/tags 的扁平项（各源独立，不合并）；
 *   2. 三路筛选（source / slot / tag，多选，AND 组合）+ 三视图（按大类 / 类型 / 数据源）；
 *   3. 颜色与画布同源（typeGroup + NODE_GROUP_COLORS），不各说各话；
 *   4. 隐藏必须报数（铁律 2）：反义里的无效条目、分页截断的条数都要说出来。
 *
 * 依赖（经 ctx 传入，只读 setup 状态）：
 *   ctx.wordInfo / sourceFilter / slotFilter / tagFilter / relationsViewMode
 *   ctx.showRelationTagFilter / graphRelationTypes
 * 文件级全局（constants.js / utils.js 提供）：HIDDEN_RELATION_SUB_CATEGORIES、
 *   RELATION_TYPE_NAMES、NODE_GROUP_COLORS、NODE_COLORS、typeGroup、extractWord。
 *
 * 本模块自有的状态（经 return 暴露给模板）：expandedRelations / relationLimit /
 *   expandedCategories —— 都跟着「当前词」走，换词由 resetRelationLimits() 复位。
 */
window.createRelationModule = function(ctx) {

    var RELATION_PAGE = 30;                 // 每类先渲染这么多条，超出报数
    var expandedRelations = Vue.reactive({});
    var relationLimit = Vue.reactive({});
    var expandedCategories = Vue.ref({});

    // 从单条关系里收集可筛选的标签（tags / pos / 词素类型 / 语言 / 来源）
    var collectRelationTags = function(item, source) {
        var tags = [];
        var push = function(v) {
            if (v === null || v === undefined || v === '') return;
            if (Array.isArray(v)) {
                for (var i = 0; i < v.length; i++) push(v[i]);
                return;
            }
            v = String(v);
            if (tags.indexOf(v) === -1) tags.push(v);
        };

        var extra = (item && item.extra) || {};
        push(extra.tags);
        push(extra.pos);
        push(extra.morpheme_type);
        push(extra.language);
        push(extra.related_language);
        push(extra.schema);

        var refs = (item && item.refs) || [];
        for (var i = 0; i < refs.length; i++) {
            if (refs[i] && typeof refs[i] === 'object') push(refs[i].tags);
        }

        // 多源共同命中的关系，把每个源也当作可筛选标签
        var sources = (item && item.sources) || [];
        for (var j = 0; j < sources.length; j++) push(sources[j]);

        return tags;
    };

    // V11.33：反义里有一类「结构上不是词形」的条目（Wiki 模板/义项注解泄漏）。
    // 它们不展示，但**不许静默消失** —— 隐藏了多少条由 hiddenRelationCount 报给界面。
    var isHiddenRelationSub = function(sub) {
        return HIDDEN_RELATION_SUB_CATEGORIES.indexOf(sub) !== -1;
    };

    // 扁平关系项：每条关系带 数据源 / 分类槽 / 标签（各源独立，不合并）
    var relationItems = Vue.computed(function() {
        var info = ctx.wordInfo.value;
        if (!info) return [];
        var items = [];

        var bySource = info.relations_by_source;
        if (bySource && typeof bySource === 'object') {
            var sources = Object.keys(bySource);
            for (var i = 0; i < sources.length; i++) {
                var src = sources[i];
                var cats = bySource[src] || {};
                var catKeys = Object.keys(cats);
                for (var a = 0; a < catKeys.length; a++) {
                    var cat = catKeys[a];
                    var subs = cats[cat] || {};
                    var subKeys = Object.keys(subs);
                    for (var b = 0; b < subKeys.length; b++) {
                        var sub = subKeys[b];
                        var dets = subs[sub] || {};
                        var detKeys = Object.keys(dets);
                        for (var c = 0; c < detKeys.length; c++) {
                            var det = detKeys[c];
                            var arr = dets[det] || [];
                            for (var d = 0; d < arr.length; d++) {
                                var it = arr[d] || {};
                                if (!it.target) continue;
                                items.push({
                                    target: it.target,
                                    relation_type: it.relation_type,
                                    source: src,
                                    sub_category: sub,
                                    hidden: isHiddenRelationSub(sub),
                                    detail_category: det,
                                    slot: src + ' / ' + cat + ' / ' + sub + ' / ' + det,
                                    tags: collectRelationTags(it, src)
                                });
                            }
                        }
                    }
                }
            }
        }

        // 兜底：接口无分类槽数据时退回 relations_flat
        if (!items.length && info.relations_flat) {
            var flat = info.relations_flat;
            var types = Object.keys(flat);
            for (var t = 0; t < types.length; t++) {
                var arr2 = flat[types[t]];
                if (!Array.isArray(arr2)) continue;
                for (var k = 0; k < arr2.length; k++) {
                    var it2 = arr2[k];
                    var target = (typeof it2 === 'string') ? it2 : (it2 && it2.target);
                    if (!target) continue;
                    var srcList = (it2 && it2.sources) || [];
                    items.push({
                        target: target,
                        relation_type: types[t],
                        source: srcList.length ? srcList.join(' + ') : '未知数据源',
                        sub_category: '未分类',
                        hidden: false,
                        detail_category: '未分类',
                        slot: '未分类',
                        tags: collectRelationTags(it2 || {}, '未知数据源')
                    });
                }
            }
        }

        return items;
    });

    // 可选筛选项：数据源
    var sourceOptions = Vue.computed(function() {
        var seen = {}, out = [];
        var items = relationItems.value;
        for (var i = 0; i < items.length; i++) {
            if (!seen[items[i].source]) {
                seen[items[i].source] = 1;
                out.push(items[i].source);
            }
        }
        return out.sort();
    });

    // V11.1：固定的五个数据源（侧栏永远显示这五个，源无关系时显示 0）
    var allSources = ['kaikki', 'wordnet', 'etymology_db', 'unimorph', 'morpholex'];

    // 可选筛选项：分类槽
    var slotOptions = Vue.computed(function() {
        var seen = {}, out = [];
        var items = relationItems.value;
        for (var i = 0; i < items.length; i++) {
            var s = items[i].slot;
            if (!seen[s]) {
                seen[s] = 1;
                out.push({ slot: s, detail: items[i].detail_category, source: items[i].source });
            }
        }
        return out;
    });

    // V11.1：侧栏用的分类槽（与数据源过滤组合：只显示当前选中数据源下的分类槽）
    var sidebarSlotOptions = Vue.computed(function() {
        var sel = ctx.sourceFilter.value;
        var seen = {}, out = [];
        var items = relationItems.value;
        for (var i = 0; i < items.length; i++) {
            if (sel.length && sel.indexOf(items[i].source) === -1) continue;
            var s = items[i].slot;
            if (!seen[s]) {
                seen[s] = 1;
                out.push({ slot: s, detail: items[i].detail_category, source: items[i].source });
            }
        }
        return out;
    });

    // 可选筛选项：标签
    var tagOptions = Vue.computed(function() {
        var seen = {}, out = [];
        var items = relationItems.value;
        for (var i = 0; i < items.length; i++) {
            var tags = items[i].tags;
            for (var j = 0; j < tags.length; j++) {
                if (!seen[tags[j]]) {
                    seen[tags[j]] = 1;
                    out.push(tags[j]);
                }
            }
        }
        return out.sort().slice(0, 80);
    });

    // 过滤后的关系项（多选条件之间是 AND，同组内是 OR）
    var filteredRelationItems = Vue.computed(function() {
        var items = relationItems.value;
        var srcSel = ctx.sourceFilter.value;
        var slotSel = ctx.slotFilter.value;
        var tagSel = ctx.tagFilter.value;

        // V11.33：这里**不再**写「没有任何筛选就直接 return items」的捷径。
        var out = [];
        for (var i = 0; i < items.length; i++) {
            var it = items[i];
            if (it.hidden) continue;
            if (srcSel.length && srcSel.indexOf(it.source) === -1) continue;
            if (slotSel.length && slotSel.indexOf(it.slot) === -1) continue;
            if (tagSel.length) {
                var hit = false;
                for (var j = 0; j < tagSel.length; j++) {
                    if (it.tags.indexOf(tagSel[j]) !== -1) { hit = true; break; }
                }
                if (!hit) continue;
            }
            out.push(it);
        }
        return out;
    });

    // 已选筛选条件数
    var activeRelationFilterCount = Vue.computed(function() {
        return ctx.sourceFilter.value.length + ctx.slotFilter.value.length + ctx.tagFilter.value.length;
    });

    // 关系词按类型分组（统计数量，受筛选影响）
    var relationsByType = Vue.computed(function() {
        var items = filteredRelationItems.value;
        var result = {};
        for (var i = 0; i < items.length; i++) {
            var type = items[i].relation_type;
            result[type] = (result[type] || 0) + 1;
        }
        return result;
    });

    // 按数据源分组的展示视图：source -> 分类槽 -> [关系词]
    var relationsBySourceView = Vue.computed(function() {
        var items = filteredRelationItems.value;
        var out = {};
        for (var i = 0; i < items.length; i++) {
            var it = items[i];
            if (!out[it.source]) out[it.source] = {};
            var slots = out[it.source];
            if (!slots[it.slot]) slots[it.slot] = [];
            if (slots[it.slot].indexOf(it.target) === -1) {
                slots[it.slot].push(it.target);
            }
        }
        return out;
    });

    // V11.2 按大类折叠视图：category(大类) -> sub(子类) -> items[]
    var relationsByCategory = Vue.computed(function() {
        var items = filteredRelationItems.value;
        var tree = {};
        for (var i = 0; i < items.length; i++) {
            var it = items[i];
            // slot 形如 "source / 大类 / 子类 / detail"，逐段拆分兜底
            var parts = (it.slot || '').split(' / ');
            var cat = parts[1] || '未分类';
            var sub = parts[2] || '未细分';
            if (!tree[cat]) tree[cat] = { _count: 0, _sub: {} };
            if (!tree[cat]._sub[sub]) tree[cat]._sub[sub] = { _count: 0, _items: [] };
            var arr = tree[cat]._sub[sub]._items;
            var exists = false;
            for (var j = 0; j < arr.length; j++) {
                if (arr[j].target === it.target) { exists = true; break; }
            }
            if (!exists) {
                arr.push(it);
                tree[cat]._sub[sub]._count++;
                tree[cat]._count++;
            }
        }
        return tree;
    });

    // V11.2：切换大类折叠
    var toggleCategory = function(cat) {
        var cur = expandedCategories.value;
        cur[cat] = !cur[cat];
    };

    // V11.2：切换子类折叠（key 形如 "cat::sub"）
    var toggleSubCategory = function(cat, sub) {
        var key = cat + '::' + sub;
        expandedCategories.value[key] = !expandedCategories.value[key];
    };

    // 关系词总数
    var relationsCount = Vue.computed(function() {
        var total = 0;
        var counts = relationsByType.value;
        var keys = Object.keys(counts);
        for (var i = 0; i < keys.length; i++) {
            total += counts[keys[i]];
        }
        return total;
    });

    // V11.33：被隐藏的无效条目数（反义里那些模板/注解泄漏）。
    var hiddenRelationCount = Vue.computed(function() {
        var items = relationItems.value;
        var n = 0;
        for (var i = 0; i < items.length; i++) {
            if (items[i].hidden) n++;
        }
        return n;
    });

    // 获取某类型的关系词列表（提取纯单词字符串，受筛选条件影响）
    var getRelationWords = function(type) {
        if (!ctx.wordInfo.value) return [];
        var items = filteredRelationItems.value;
        var result = [];
        for (var i = 0; i < items.length; i++) {
            if (items[i].relation_type !== type) continue;
            var w = items[i].target;
            if (w && result.indexOf(w) === -1) result.push(w);
        }
        // 兜底：接口无分类槽数据且筛选未启用时，退回 relations_flat
        if (!result.length && !activeRelationFilterCount.value && ctx.wordInfo.value.relations_flat) {
            var words = ctx.wordInfo.value.relations_flat[type];
            if (Array.isArray(words)) {
                for (var j = 0; j < words.length; j++) {
                    var w2 = extractWord(words[j]);
                    if (w2 && result.indexOf(w2) === -1) result.push(w2);
                }
            }
        }
        return result;
    };

    // 取某类型下带来源信息的关系项（供列表项显示数据源标签 / 提示）
    var getRelationItems = function(type) {
        var items = filteredRelationItems.value;
        var result = [];
        for (var i = 0; i < items.length; i++) {
            if (items[i].relation_type === type) result.push(items[i]);
        }
        return result;
    };

    // ---------------- V11.47 关系列表的分页与「还剩多少」 ----------------
    // 判据只有一处：`总数 - limitOf(key)`。模板里**不许**再出现 `.slice(0, 数字)`。
    var relationLimitOf = function(key) {
        return relationLimit[key] || RELATION_PAGE;
    };
    var relationHiddenCount = function(key, total) {
        var n = (typeof total === 'number') ? total : getRelationItems(key).length;
        var hidden = n - relationLimitOf(key);
        return hidden > 0 ? hidden : 0;
    };
    var expandRelationType = function(key, total) {
        relationLimit[key] = (typeof total === 'number') ? total : getRelationItems(key).length;
    };
    // 换词时把「已展开」的状态清掉
    var resetRelationLimits = function() {
        var keys = Object.keys(relationLimit);
        for (var i = 0; i < keys.length; i++) delete relationLimit[keys[i]];
    };

    // 关系类型名称转换（V11.113：表搬到 constants.js 的 RELATION_TYPE_NAMES）
    var relationTypeName = function(type) {
        var names = (typeof RELATION_TYPE_NAMES !== 'undefined') ? RELATION_TYPE_NAMES : {};
        return names[type] || type;
    };

    // 获取关系类型对应的节点颜色（V11.105：与画布同源，走 5 组色）
    var getRelationColor = function(type) {
        if (typeof NODE_GROUP_COLORS !== 'undefined' && typeof typeGroup === 'function') {
            var g = NODE_GROUP_COLORS[typeGroup(type)];
            if (g) return g;
        }
        return NODE_COLORS[type] || NODE_COLORS.default;
    };

    // V11.104（B 方案）：多选面板按 5 个语义组分组展示「图上真实出现的类型」。
    var RELATION_GROUP_ORDER = ['etymology', 'morphology', 'semantic', 'related'];
    var RELATION_GROUP_LABELS = {
        etymology: '词源链', morphology: '构词', semantic: '语义', related: '其他 / 短语成分'
    };
    var relationGroupOptions = Vue.computed(function() {
        var byGroup = {};
        var list = ctx.graphRelationTypes.value || [];
        for (var i = 0; i < list.length; i++) {
            var t = list[i];
            var g = typeGroup(t);
            if (RELATION_GROUP_ORDER.indexOf(g) === -1) g = 'related';
            (byGroup[g] = byGroup[g] || []).push({ value: t, name: relationTypeName(t) });
        }
        var out = [];
        for (var k = 0; k < RELATION_GROUP_ORDER.length; k++) {
            var key = RELATION_GROUP_ORDER[k];
            var types = byGroup[key];
            if (!types || !types.length) continue;
            types.sort(function(a, b) { return String(a.name).localeCompare(String(b.name)); });
            out.push({
                key: key,
                label: RELATION_GROUP_LABELS[key],
                color: (typeof NODE_GROUP_COLORS !== 'undefined' && NODE_GROUP_COLORS[key]) || '#888780',
                types: types
            });
        }
        return out;
    });

    // 切换关系类型展开
    var toggleRelationType = function(type) {
        expandedRelations[type] = !expandedRelations[type];
    };

    // 切换筛选面板显示
    var toggleRelationTagPanel = function() {
        ctx.showRelationTagFilter.value = !ctx.showRelationTagFilter.value;
    };

    // 切换关系视图（按大类 / 按类型 / 按数据源）
    var toggleRelationViewMode = function() {
        var cur = ctx.relationsViewMode.value;
        ctx.relationsViewMode.value = (cur === 'category') ? 'type'
            : (cur === 'type') ? 'source' : 'category';
    };

    // 当前视图模式的按钮标签
    var viewModeLabel = Vue.computed(function() {
        var m = ctx.relationsViewMode.value;
        if (m === 'category') return '📂 按大类';
        if (m === 'type') return '🗂 按类型';
        if (m === 'source') return '📚 按数据源';
        return m;
    });

    // 通用：在筛选数组里增删一项
    var toggleFilterValue = function(filterRef, value) {
        var arr = filterRef.value.slice();
        var idx = arr.indexOf(value);
        if (idx === -1) arr.push(value);
        else arr.splice(idx, 1);
        filterRef.value = arr;
    };

    var toggleSourceFilter = function(source) { toggleFilterValue(ctx.sourceFilter, source); };
    var toggleSlotFilter = function(slot) { toggleFilterValue(ctx.slotFilter, slot); };
    var toggleTagFilter = function(tag) { toggleFilterValue(ctx.tagFilter, tag); };

    // 清空全部关系筛选
    var clearRelationFilters = function() {
        ctx.sourceFilter.value = [];
        ctx.slotFilter.value = [];
        ctx.tagFilter.value = [];
    };

    // 是否命中某筛选条件（给模板做高亮）
    var isRelationSourceActive = function(source) { return ctx.sourceFilter.value.indexOf(source) !== -1; };
    var isRelationSlotActive = function(slot) { return ctx.slotFilter.value.indexOf(slot) !== -1; };
    var isRelationTagActive = function(tag) { return ctx.tagFilter.value.indexOf(tag) !== -1; };

    // 某数据源的关系数（按数据源视图标题显示）
    var getSourceRelationCount = function(source) {
        var items = filteredRelationItems.value;
        var n = 0;
        for (var i = 0; i < items.length; i++) {
            if (items[i].source === source) n++;
        }
        return n;
    };

    return {
        expandedRelations: expandedRelations,
        relationLimit: relationLimit,
        expandedCategories: expandedCategories,
        collectRelationTags: collectRelationTags,
        isHiddenRelationSub: isHiddenRelationSub,
        relationItems: relationItems,
        sourceOptions: sourceOptions,
        allSources: allSources,
        slotOptions: slotOptions,
        sidebarSlotOptions: sidebarSlotOptions,
        tagOptions: tagOptions,
        filteredRelationItems: filteredRelationItems,
        activeRelationFilterCount: activeRelationFilterCount,
        relationsByType: relationsByType,
        relationsBySourceView: relationsBySourceView,
        relationsByCategory: relationsByCategory,
        toggleCategory: toggleCategory,
        toggleSubCategory: toggleSubCategory,
        relationsCount: relationsCount,
        hiddenRelationCount: hiddenRelationCount,
        getRelationWords: getRelationWords,
        getRelationItems: getRelationItems,
        relationLimitOf: relationLimitOf,
        relationHiddenCount: relationHiddenCount,
        expandRelationType: expandRelationType,
        resetRelationLimits: resetRelationLimits,
        relationTypeName: relationTypeName,
        getRelationColor: getRelationColor,
        relationGroupOptions: relationGroupOptions,
        toggleRelationType: toggleRelationType,
        toggleRelationTagPanel: toggleRelationTagPanel,
        toggleRelationViewMode: toggleRelationViewMode,
        viewModeLabel: viewModeLabel,
        toggleFilterValue: toggleFilterValue,
        toggleSourceFilter: toggleSourceFilter,
        toggleSlotFilter: toggleSlotFilter,
        toggleTagFilter: toggleTagFilter,
        clearRelationFilters: clearRelationFilters,
        isRelationSourceActive: isRelationSourceActive,
        isRelationSlotActive: isRelationSlotActive,
        isRelationTagActive: isRelationTagActive,
        getSourceRelationCount: getSourceRelationCount,
    };
};
