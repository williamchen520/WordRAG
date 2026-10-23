/**
 * radial-state.js —— 径向语义网的**交互状态机**（V11.110，第 2 步）
 *
 * 第 1 步（V11.108）只做了几何：`computeRadialLayout` 吃「分组 + 尺寸」吐坐标。
 * 这一步加**交互语义**：谁是中心、哪些组被折叠、怎么回退。
 *
 * 为什么单独一个文件、而且是**纯函数**：
 *   「点节点变新中心」「返回上一级」「折叠一个扇区」这类逻辑最容易写成
 *   `cy.on('tap', ...)` 里的一坨：状态藏在 cytoscape 的图里 → 无头跑不了，
 *   只能靠手点。这里把状态做成一个**普通对象**（`{root, groups, history}`），
 *   所有操作都是 `state -> newState`，于是「点三次返回两次」也能在 Node 里断言。
 *
 * 纪律
 *   - **不改入参**：每个函数返回新 state（原对象一个字段都不动），守卫里有一条专门量这个。
 *   - **不碰 cytoscape、不读 DOM、不发请求**：取关系词是调用方的事（`radialSetGroups` 只接收结果）。
 *   - 未知关系类型落 `related` 组，**不丢**。
 *   - 截断（每组只画前 N 个）必须**可查**：`folded` 记下来，界面上要写「另有 N 个」。
 *     这是 V11.108 量出来的硬约束（宽标签下 3 环只放得下 26 个），不是偷懒。
 */

var RADIAL_STATE_DEFAULTS = {
    maxPerGroup: 8,      // 每组最多画几个（V11.108 实测：宽标签 3 环只放得下 26 个）
    maxHistory: 30,      // 历史栈上限 —— 不设上限就是内存泄漏 + 「返回」按钮永远亮着
    groupOrder: ['etymology', 'morphology', 'semantic', 'related'],
    groupLabels: { etymology: '词源链', morphology: '构词', semantic: '语义', related: '其他' }
};

/** 节点宽度：标签长度估宽（与原型页、主图谱同一口径，别在两处各写一份）。 */
var radialNodeWidth = function(label) {
    return Math.max(44, String(label == null ? '' : label).length * 6 + 20);
};

/** 关系类型 → 组。未知类型落 related（**绝不因为「没见过」就丢掉这个词**）。
 *
 *  注：`typeGroup` 自己已经把未知类型兜底成 'related' 了，所以下面那行管的是
 *  「typeGroup 返回了一个组、但不是径向视图的 4 个扇区之一」的情况（例如 `center`）。
 *  —— 这也是假绿检验里一次教训：变异打在这行上测不出来（输入走不到），得打在组装那步。
 */
var radialGroupOf = function(type) {
    var g = (typeof typeGroup === 'function') ? typeGroup(type) : 'related';
    if (RADIAL_STATE_DEFAULTS.groupOrder.indexOf(g) === -1) return 'related';
    return g;
};

function radialCloneGroups(groups) {
    var out = {};
    Object.keys(groups || {}).forEach(function(k) {
        var g = groups[k];
        out[k] = {
            key: g.key,
            label: g.label,
            collapsed: !!g.collapsed,
            folded: g.folded || 0,
            items: g.items.map(function(it) {
                return { id: it.id, label: it.label, width: it.width, relation: it.relation };
            })
        };
    });
    return out;
}

/**
 * 新建状态。
 * @param root {id, label} 或字符串（中心词）
 */
var createRadialState = function(root) {
    var r = (typeof root === 'string') ? { id: root, label: root } : (root || {});
    var id = String(r.id || r.label || '');
    return {
        version: 1,
        root: { id: id, label: String(r.label || id) },
        groups: {},
        history: [],
        loaded: false
    };
};

/** 造一个「继承历史 + loaded」的新 state。三个操作共用 ——
 *  各写一份的直接后果：本版初稿在这里多带了一个 `totalWords`，而 `radialGoBack`
 *  从快照里还原不出来，于是「返回」之后 state **少一个字段**。没人读它，界面看不出来，
 *  但这就是「字段凭空消失」那类脏。统一走这里之后，守卫里有一条
 *  「任何操作产出的 state 键集合必须与新建的一致」把它钉住。
 */
function radialCarry(state) {
    var next = createRadialState(state.root);
    next.history = (state.history || []).map(function(h) {
        return { root: h.root, groups: radialCloneGroups(h.groups), loaded: h.loaded };
    });
    next.loaded = state.loaded;
    return next;
}

/**
 * 归类的**唯一**实现：`[{id,label,type}]` → `{组key: {key,label,collapsed,folded,items}}`。
 *
 * 两条路共用它：
 *   · `radialSetGroups`           —— 数据来自 `/api/word/<w>` 的 `relations_flat`
 *   · `buildRadialSpecFromNodes`  —— 数据来自**主图谱里已经画出来的 cytoscape 节点**
 * 两处各写一份「归类 / 跨组去重 / 每组截断」= 迟早分叉（改了这边忘了那边）。
 */
var radialGroupItems = function(rawItems, maxPerGroup) {
    // 不给上限 = 不截断（主图谱走这条：容量该由**几何**决定 ——
    // `computeRadialLayout` 放不下会进 overflow，再由调用方藏起来并报数。
    // 硬截断到前 8 个是「原型页」的选择（那一页没有地方写「另有 N 个」），
    // 拿它当默认会让主图谱**静默丢掉** 9 个以后的词。）
    var cap = (typeof maxPerGroup === 'number' && isFinite(maxPerGroup))
        ? maxPerGroup : Infinity;
    var byGroup = {}, seen = {};

    (rawItems || []).forEach(function(it) {
        if (!it) return;
        var id = String(it.id == null ? '' : it.id).trim();
        if (!id) return;
        // 跨组也要去重：同一个词可能同时是「词源链」和「语义」，画两次就是两根重叠的边。
        if (seen[id]) return;
        seen[id] = 1;
        var key = radialGroupOf(it.type);
        var label = String(it.label == null ? id : it.label);
        (byGroup[key] = byGroup[key] || []).push({
            id: id,
            label: label,
            width: radialNodeWidth(label),
            relation: it.type
        });
    });

    // 组顺序固定（不依赖对象键序 —— 键序在「先有 semantic 后有 etymology」时会变，
    // 扇区就会莫名其妙换位置）
    var groups = {};
    RADIAL_STATE_DEFAULTS.groupOrder.forEach(function(k) {
        var arr = byGroup[k];
        if (!arr || !arr.length) return;
        groups[k] = {
            key: k,
            label: RADIAL_STATE_DEFAULTS.groupLabels[k] || k,
            collapsed: false,
            folded: Math.max(0, arr.length - cap),
            items: arr.slice(0, cap)
        };
    });
    return groups;
};

/**
 * 主图谱那条入口：从「已经画在画布上的节点」造径向布局输入（V11.111）。
 *
 * @param centerId 当前中心词
 * @param nodes `[{id,label,type}]` —— 调用方负责先把被过滤/被折起的去掉
 *   （cy 的 `display:none` 与 `hidden` 类只有 graph-module 知道，纯函数不猜）
 * @param opt {maxPerGroup}
 * @returns `{center:{id,label,width}, groups:[...], folded}`，可直接喂 `computeRadialLayout`
 *
 * 注意中心词**不进任何组** —— 它就是圆心，混进扇区会和自己的关系词绕一圈。
 */
var buildRadialSpecFromNodes = function(centerId, nodes, opt) {
    var cid = String(centerId == null ? '' : centerId);
    var raw = (nodes || []).filter(function(n) { return n && String(n.id) !== cid; });
    var groups = radialGroupItems(raw, (opt || {}).maxPerGroup);
    var out = [];
    RADIAL_STATE_DEFAULTS.groupOrder.forEach(function(k) {
        var g = groups[k];
        if (!g) return;
        out.push({
            key: k,
            label: g.label,
            folded: g.folded,
            nodes: g.items.map(function(it) {
                return { id: it.id, label: it.label, width: it.width };
            })
        });
    });
    return {
        center: { id: cid, label: cid, width: radialNodeWidth(cid) },
        groups: out,
        folded: out.reduce(function(a, g) { return a + g.folded; }, 0)
    };
};

/**
 * 把 `/api/word/<w>` 的 `relations_flat` 灌进状态：按组归类 → 跨组去重 → 每组截断。
 *
 * @param state 当前状态
 * @param relationsFlat `{关系类型: [{target|word}, ...]}`
 * @param opt {maxPerGroup}
 */
var radialSetGroups = function(state, relationsFlat, opt) {
    var o = opt || {};
    var maxPerGroup = (typeof o.maxPerGroup === 'number') ? o.maxPerGroup : RADIAL_STATE_DEFAULTS.maxPerGroup;

    // 先把 relations_flat 摊平成 [{id,label,type}]，再交给**唯一**的分组实现。
    // V11.111：主图谱那条路（已有 cy 节点）也走同一个 radialGroupItems ——
    // 两处各写一份「归类 / 去重 / 截断」的下场是慢慢分叉，然后一边对了另一边错。
    var raw = [];
    var flat = relationsFlat || {};
    Object.keys(flat).forEach(function(type) {
        (flat[type] || []).forEach(function(item) {
            var word = (item && (item.target || item.word)) || '';
            word = String(word).trim();
            if (!word) return;
            raw.push({ id: word, label: word, type: type });
        });
    });
    var groups = radialGroupItems(raw, maxPerGroup);

    var next = radialCarry(state);
    next.groups = groups;
    next.loaded = true;
    return next;
};

/** 折叠 / 展开一个组的扇区。组不存在时原样返回（不抛错）。 */
var radialToggleGroup = function(state, key) {
    if (!state.groups[key]) return state;
    var next = radialCarry(state);
    next.groups = radialCloneGroups(state.groups);
    next.groups[key].collapsed = !next.groups[key].collapsed;
    return next;
};

/** 全折叠 / 全展开（collapsed=true 时全部折叠）。 */
var radialSetAllGroups = function(state, collapsed) {
    var next = radialCarry(state);
    next.groups = radialCloneGroups(state.groups);
    Object.keys(next.groups).forEach(function(k) { next.groups[k].collapsed = !!collapsed; });
    return next;
};

/**
 * 换中心：把当前 `{root, groups}` 整份压进历史，新中心的关系词等调用方 fetch 后
 * 再 `radialSetGroups`（状态机不发请求）。
 *
 * - 点的是当前中心 → 原样返回（**不许把同一个词压两次栈**，否则「返回」按下去没反应）
 * - 历史超上限 → 丢**最旧**的一条（近的更有用）
 */
var radialReroot = function(state, word) {
    var w = (typeof word === 'string') ? { id: word, label: word } : (word || {});
    var id = String(w.id || w.label || '');
    if (!id || id === state.root.id) return state;

    var history = (state.history || []).map(function(h) {
        return { root: h.root, groups: radialCloneGroups(h.groups), loaded: h.loaded };
    });
    history.push({
        root: { id: state.root.id, label: state.root.label },
        groups: radialCloneGroups(state.groups),
        loaded: state.loaded
    });
    while (history.length > RADIAL_STATE_DEFAULTS.maxHistory) history.shift();

    var next = createRadialState({ id: id, label: String(w.label || id) });
    next.history = history;
    return next;
};

/** 回上一级中心：连当时的折叠状态一起复原（不重新请求）。空栈时原样返回。 */
var radialGoBack = function(state) {
    var history = (state.history || []).slice();
    if (!history.length) return state;
    var last = history.pop();
    var next = createRadialState(last.root);
    next.groups = radialCloneGroups(last.groups);
    next.history = history;
    next.loaded = !!last.loaded;
    return next;
};

/** 当前真正要画的节点（折叠的组不算），按固定组序。 */
var radialVisibleNodes = function(state) {
    var out = [];
    RADIAL_STATE_DEFAULTS.groupOrder.forEach(function(k) {
        var g = state.groups[k];
        if (!g || g.collapsed) return;
        for (var i = 0; i < g.items.length; i++) {
            out.push({
                id: g.items[i].id,
                label: g.items[i].label,
                width: g.items[i].width,
                group: k,
                relation: g.items[i].relation
            });
        }
    });
    return out;
};

/** 折叠/截断掉多少（界面上要写出来，不能静默少画）。 */
var radialHiddenSummary = function(state) {
    var visible = 0, folded = 0, collapsedGroups = 0, collapsedNodes = 0;
    RADIAL_STATE_DEFAULTS.groupOrder.forEach(function(k) {
        var g = state.groups[k];
        if (!g) return;
        folded += (g.folded || 0);
        if (g.collapsed) {
            collapsedGroups++;
            collapsedNodes += g.items.length;
            return;
        }
        visible += g.items.length;
    });
    return { visible: visible, folded: folded, collapsedGroups: collapsedGroups, collapsedNodes: collapsedNodes };
};

/** 交给 `computeRadialLayout` 的输入（折叠的组整个不进去）。 */
var radialLayoutSpec = function(state) {
    var groups = [];
    RADIAL_STATE_DEFAULTS.groupOrder.forEach(function(k) {
        var g = state.groups[k];
        if (!g || g.collapsed || !g.items.length) return;
        groups.push({
            key: k,
            label: g.label,
            nodes: g.items.map(function(it) {
                return { id: it.id, label: it.label, width: it.width };
            })
        });
    });
    return {
        center: { id: state.root.id, label: state.root.label, width: radialNodeWidth(state.root.label) },
        groups: groups
    };
};

/** 面包屑：从最旧的到当前（`['a','b','c']` 表示 a → b → c）。 */
var radialBreadcrumb = function(state) {
    return (state.history || []).map(function(h) { return h.root.label; }).concat([state.root.label]);
};

var canRadialGoBack = function(state) {
    return !!(state.history && state.history.length);
};

/* ============================================================
 * V11.112：**按关系类型**分类（不是按 5 个语义组）
 * ------------------------------------------------------------
 * 用户给的拓扑是「中心词 → 类别方框（写明关系类别名，如 同义词/反义词/上下位词）→ 扇形分叉」。
 * 上一版（V11.111）按 5 个语义组聚扇区、叶子直接连中心 —— **两级**，被明确否掉了。
 *
 * 这里只做「数据整形」，不碰几何：
 *   · 一个关系类型 = 一个类别（方框上写中文类别名）
 *   · 每类默认只取前 N 个（默认 6，用户选的），其余记在 folded —— 可查、可点开
 *   · 跨类去重：同一个词同时是「下位词」和「相关词」时只留先出现的那一类
 *     （不去重就是两根重叠的边 + 两个坐标打架）
 * ============================================================ */
var RADIAL_CATEGORY_DEFAULTS = {
    perCategory: 6,     // 每类默认画几个（用户定的）
    maxCategories: 14   // 类别太多时只取最大的 N 个（其余进 merged，界面上要说出来）
};

/**
 * @param relationsFlat `{关系类型: [{target|word}, ...]}`
 * @param opt {
 *   perCategory, maxCategories,
 *   labelOf: function(type) -> 中文名（必须注入：纯函数不许去读 app.js 的映射表）,
 *   onlyTypes: 数组时只保留这些类型（接多选筛选）,
 *   collapsed: {type: true} 表示这一类**折叠**（方框还在，叶子不画）
 * }
 * @returns {categories, stats}
 *   categories: [{key, label, width, nodes:[{id,label,width}], total, folded, collapsed}]
 *   stats: {types, keptTypes, totalWords, drawn, folded, perCategory}
 */
var buildRadialCategories = function(relationsFlat, opt) {
    var o = opt || {};
    var perCategory = (typeof o.perCategory === 'number' && isFinite(o.perCategory))
        ? Math.max(1, o.perCategory) : RADIAL_CATEGORY_DEFAULTS.perCategory;
    var maxCategories = (typeof o.maxCategories === 'number' && isFinite(o.maxCategories))
        ? Math.max(1, o.maxCategories) : RADIAL_CATEGORY_DEFAULTS.maxCategories;
    var labelOf = (typeof o.labelOf === 'function') ? o.labelOf : function(t) { return String(t); };
    var onlyTypes = Array.isArray(o.onlyTypes) ? o.onlyTypes : null;
    var collapsed = o.collapsed || {};

    var flat = relationsFlat || {};
    var types = Object.keys(flat).filter(function(t) {
        return !onlyTypes || onlyTypes.indexOf(t) !== -1;
    });

    // 先把每个类型的词收齐（跨类去重：先到先得）
    var seen = {}, buckets = [];
    for (var i = 0; i < types.length; i++) {
        var t = types[i];
        var items = [], deduped = 0;
        var arr = flat[t] || [];
        for (var j = 0; j < arr.length; j++) {
            var w = (arr[j] && (arr[j].target || arr[j].word)) || '';
            w = String(w).trim();
            if (!w) continue;
            if (seen[w]) { deduped++; continue; }
            seen[w] = 1;
            items.push({ id: w, label: w, width: radialNodeWidth(w) });
        }
        if (!items.length) continue;
        buckets.push({ key: t, items: items, deduped: deduped });
    }

    // 排序：词多的类别在前（扇区才够大）；同数按类型名，保证每次一样
    buckets.sort(function(a, b) {
        if (b.items.length !== a.items.length) return b.items.length - a.items.length;
        return String(a.key) < String(b.key) ? -1 : 1;
    });
    var dropped = buckets.slice(maxCategories);
    buckets = buckets.slice(0, maxCategories);

    var categories = [], drawn = 0, foldedTotal = 0, totalWords = 0;
    for (var b = 0; b < buckets.length; b++) {
        var bk = buckets[b];
        var isCollapsed = !!collapsed[bk.key];
        var visible = isCollapsed ? [] : bk.items.slice(0, perCategory);
        var label = String(labelOf(bk.key) || bk.key);
        categories.push({
            key: bk.key,
            label: label,
            width: radialNodeWidth(label),      // 方框宽度按**中文类别名**算（不是一个常数）
            nodes: visible,
            total: bk.items.length,
            folded: bk.items.length - visible.length,
            collapsed: isCollapsed
        });
        drawn += visible.length;
        foldedTotal += (bk.items.length - visible.length);
        totalWords += bk.items.length;
    }
    // 超出 maxCategories 的类别整个没进图 —— 也要报出来，不许静默消失
    for (var d = 0; d < dropped.length; d++) {
        totalWords += dropped[d].items.length;
        foldedTotal += dropped[d].items.length;
    }

    return {
        categories: categories,
        stats: {
            types: types.length,
            keptTypes: categories.length,
            droppedTypes: dropped.length,
            totalWords: totalWords,
            drawn: drawn,
            folded: foldedTotal,
            perCategory: perCategory
        }
    };
};
