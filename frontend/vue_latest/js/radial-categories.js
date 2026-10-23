/**
 * radial-categories.js —— 径向语义网的**数据整形**：关系类型 → 类别（V11.116）
 *
 * 这个文件在 V11.116 之前叫 `radial-state.js`，装的是一整套**交互状态机**
 * （`createRadialState` / `radialReroot` / `radialGoBack` / 历史栈 …），配一个**两级**布局
 * `computeRadialLayout`（中心 → 叶子直连）。V11.112 把拓扑改成三级之后，那套东西
 * **一个消费者都没有了** —— 主图谱与原型页都走「三级 + 各自轻量的历史快照」。
 * 无消费者的代码留在仓库里，下一个人一定会以为它还在生效。所以整块删掉，只留这里真正在用的：
 *
 *   · `radialNodeWidth(label)`  —— 标签估宽（主图谱、原型页、容量计算共用这一份）
 *   · `buildRadialCategories()` —— 按**关系类型**分类（中心 → 类别方框 → 扇形那三级里的中间级）
 *
 * 口径（都是从需求与实测里来的，别随手改）
 *   · 一个关系类型 = 一个类别；方框上写中文类别名（由调用方注入 `labelOf`）。
 *   · 每类默认只取前 N 个（默认 6，用户定的），其余记在 `folded` —— 可查、可点开。
 *   · 跨类去重：同一个词同时是「下位词」和「相关词」时只留先出现的那一类
 *     （不去重就是两根重叠的边 + 两个坐标打架）。
 *   · 类别超过 `maxCategories` 时整个不进图，但**必须报数**（`droppedTypes` / `folded`）——
 *     静默消失是这个项目最忌讳的一种「假象」。
 *
 * 这里只做数据整形，不碰几何（几何在 `radial-layout.js`）、不碰 DOM、不读 app.js 的映射表。
 */

/** 节点宽度：标签长度估宽（与原型页、主图谱同一口径，别在两处各写一份）。 */
var radialNodeWidth = function(label) {
    return Math.max(44, String(label == null ? '' : label).length * 6 + 20);
};

var RADIAL_CATEGORY_DEFAULTS = {
    perCategory: 6,     // 每类默认画几个（用户定的）
    maxCategories: 14   // 类别太多时只取最大的 N 个（其余进 folded，界面上要说出来）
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
 *   stats: {types, keptTypes, droppedTypes, totalWords, drawn, folded, perCategory}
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
