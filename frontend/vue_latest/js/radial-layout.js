/**
 * radial-layout.js —— 径向语义网络图的**纯几何**布局（V11.108 原型，第 1 步）
 *
 * 与 `computeRingLayout` / `computeLayeredLayout` 同一套纪律：
 *   **不碰 cytoscape、不读 DOM**，只吃「分组 + 尺寸」，吐「坐标 + 每组的角区间」。
 * 这样无头就能断言「每个节点落在自己组的扇区里」「同环放得下」「确定性」——
 * 否则又回到「只能在浏览器里肉眼看」。
 *
 * 口径
 *   - 组 = 语义类别（typeGroup 的 5 组），组的角区间按组内节点数**加权**；
 *   - 组内先铺第 1 环（半径 baseRadius），铺不下往第 2、3 环（**同扇区、同心**）；
 *   - 每环能放几个 = 该环在这段扇区里的弧长 / (最宽节点 + 间距)；
 *   - 仍放不下的进 overflow（调用方决定：折叠成「+N」还是加环）——**绝不静默丢弃**。
 *
 * ⚠️ 这里**不做力导向**：力的第一件事就是把「同类聚成扇区」这个性质揉掉。
 *    重叠靠「按弧长算容量 + 往外套环」解决，全是可复算的几何。
 */

var RADIAL_DEFAULTS = {
    baseRadius: 240,            // 第 1 环半径（px）—— autoRadius 打开时会被覆盖
    ringStep: 110,              // 每往外一环加多少
    nodeGap: 12,                // 同环相邻节点之间至少留的空隙
    groupGapDeg: 8,             // 组与组之间的角度间隙（度）
    maxRings: 3,                // 最多几环
    maxPerRing: 40,             // 单环最多几个（超过就往外套环）
    startAngle: -Math.PI / 2,   // 从正上方开始，顺时针
    // 弦长 < 弧长：按弧长算容量会把「贴边放得下」估得偏乐观，留 8% 余量。
    arcSafety: 1.08,
    // V11.108：半径**按节点数自适应** —— 固定 190px 时 15 个 110px 宽的词根本放不下
    // （周长 1194px，只够 9 个）。自适应 = 「全放第 1 环所需的半径」，再夹在上下限之间。
    autoRadius: true,
    minBaseRadius: 200,
    maxBaseRadius: 460
};

var radialRingRadius = function(ring, opt) {
    opt = opt || RADIAL_DEFAULTS;
    return opt.baseRadius + ring * opt.ringStep;
};

/**
 * @param spec {center, groups:[{key,label,nodes:[{id,label,width}]}], 以及可选的覆盖项}
 * @returns {center, groups:[{key,label,startAngle,endAngle,nodes:[{id,angle,ring,x,y}],ringCount}],
 *           rings:[{ring,radius}], overflow:[{id,group}], total, width, height}
 */
var computeRadialLayout = function(spec) {
    spec = spec || {};
    var opt = {};
    for (var k in RADIAL_DEFAULTS) {
        opt[k] = (typeof spec[k] === 'number') ? spec[k] : RADIAL_DEFAULTS[k];
    }

    var center = spec.center || { id: 'center', width: 120, height: 40 };
    var groups = (spec.groups || []).filter(function(g) {
        return g && g.nodes && g.nodes.length;
    });

    var out = {
        center: { id: center.id, x: 0, y: 0 },
        groups: [],
        rings: [],
        overflow: [],
        total: 0,
        width: 0,
        height: 0,
        freeAngle: 0,
        groupGap: 0
    };

    var total = 0;
    for (var gi0 = 0; gi0 < groups.length; gi0++) total += groups[gi0].nodes.length;
    out.total = total;
    if (!total) return out;

    if (spec.autoRadius !== false && opt.autoRadius) {
        var sumW = 0, cntW = 0;
        for (var aw = 0; aw < groups.length; aw++) {
            for (var aw2 = 0; aw2 < groups[aw].nodes.length; aw2++) {
                sumW += (groups[aw].nodes[aw2].width || 0);
                cntW++;
            }
        }
        var avgW = cntW ? (sumW / cntW) : 90;
        var fitR = (avgW + opt.nodeGap) * cntW / (Math.PI * 2);
        opt.baseRadius = Math.max(opt.minBaseRadius, Math.min(fitR, opt.maxBaseRadius));
    }
    out.baseRadius = opt.baseRadius;
    out.ringStep = opt.ringStep;

    // ① 角区间：按节点数加权，组间留固定间隙
    var gap = opt.groupGapDeg * Math.PI / 180;
    var free = Math.PI * 2 - gap * groups.length;
    if (free <= 0) { free = Math.PI * 2; gap = 0; }   // 组太多、间隙吃光 → 退化，但绝不重叠
    out.freeAngle = free;
    out.groupGap = gap;

    var spans = [];
    var cursor = opt.startAngle;
    for (var gi1 = 0; gi1 < groups.length; gi1++) {
        var span = free * groups[gi1].nodes.length / total;
        spans.push({ start: cursor, end: cursor + span });
        cursor += span + gap;
    }

    // ② 每组内：同扇区、同心，按弧长容量往外套环
    var maxR = 0;
    for (var gi = 0; gi < groups.length; gi++) {
        var g = groups[gi];
        var sp = spans[gi];
        var sector = sp.end - sp.start;

        var widest = 0;
        for (var wi = 0; wi < g.nodes.length; wi++) {
            var w = (g.nodes[wi].width || 0);
            if (w > widest) widest = w;
        }
        var needArc = widest + opt.nodeGap;

        var placed = [];
        var remaining = g.nodes.slice();
        var ring = 0;
        while (remaining.length && ring < opt.maxRings) {
            var r = radialRingRadius(ring, opt);
            if (r > maxR) maxR = r;

            var capByArc = Math.floor((sector * r) / (needArc * opt.arcSafety));
            var cap = Math.min(capByArc, opt.maxPerRing, remaining.length);
            if (cap <= 0) { ring++; continue; }

            var take = remaining.slice(0, cap);
            remaining = remaining.slice(cap);
            for (var tj = 0; tj < take.length; tj++) {
                // 单节点放扇区正中；多个则从 start 到 end 均分（两端就是扇区边界）
                var t = (take.length === 1) ? 0.5 : (tj / (take.length - 1));
                var angle = sp.start + sector * t;
                placed.push({
                    id: take[tj].id,
                    label: take[tj].label,
                    ring: ring,
                    angle: angle,
                    radius: r,
                    x: r * Math.cos(angle),
                    y: r * Math.sin(angle)
                });
            }
            ring++;
        }

        for (var oi = 0; oi < remaining.length; oi++) {
            out.overflow.push({ id: remaining[oi].id, group: g.key });
        }

        placed.sort(function(a, b) { return a.angle - b.angle; });
        var ringCount = {};
        for (var ri = 0; ri < placed.length; ri++) {
            ringCount[placed[ri].ring] = (ringCount[placed[ri].ring] || 0) + 1;
        }

        out.groups.push({
            key: g.key,
            label: g.label || g.key,
            startAngle: sp.start,
            endAngle: sp.end,
            nodes: placed,
            ringCount: ringCount
        });
    }

    // ③ 环半径表（调用方画同心参考圆用）
    for (var q = 0; q < opt.maxRings; q++) {
        var used = false;
        for (var ai = 0; ai < out.groups.length && !used; ai++) {
            if (out.groups[ai].ringCount[q]) used = true;
        }
        if (!used) break;
        out.rings.push({ ring: q, radius: radialRingRadius(q, opt) });
    }

    var pad = 70;
    out.width = maxR * 2 + pad * 2;
    out.height = maxR * 2 + pad * 2;
    return out;
};

/**
 * computeRadialTreeLayout —— 「中心词 → 类别方框 → 扇形分叉」**三级**径向布局（V11.112）
 *
 * 为什么另写一个函数而不是改 `computeRadialLayout`：
 *   原来那个是**两级**（中心 → 叶子），中间没有类别方框 —— 正是需求里明确否掉的结构
 *   （「不要让同类词直接连到中心词」）。两级版还留着给原型页与老守卫用，
 *   新的一律走这里，两者互不影响。
 *
 * 口径
 *   - **扇区**：每个类别先保底 `minSectorDeg`（哪怕这一类只有 1 个词，方框也要放得下），
 *     剩下的角度按**可见词数**加权。类别多了就把保底值压到均分 —— 绝不重叠。
 *   - **方框（hub）**：落在自己扇区的**中线**上，半径 = hubRadius。
 *     hubRadius 取「所有方框排一圈所需」与「单个方框不超出自己扇区所需」的较大者。
 *   - **叶子**：从 `hubRadius + hubRingStep` 起，按该环扇区弧长算容量，往外套环；
 *     放不下的进 `overflow`（调用方负责藏起来并报数）——**绝不静默丢弃**。
 *   - 纯几何：不碰 cytoscape / DOM，坐标可复算。
 *
 * ⚠️ 仍然**不做力导向**：力的第一件事就是把「同类聚成一个扇形」揉掉。
 *    重叠靠「按弧长算容量 + 往外套环」解决，全是可复算的。
 */
var RADIAL_TREE_DEFAULTS = {
    minHubRadius: 170,      // 方框那一圈的起始半径
    // V11.115：环距从 120/105 收到 100/80。原来的间距是按「标签有可能两行高」留的余量，
    // 实测节点高 ~30px，120/105 的间距白占了 40% 的半径 —— 4 环时画布被撑到 1,370px；
    // 收到 100/80 之后**同样放下 48 个词**，画布 1,140px（省 17%）。
    hubRingStep: 100,       // 叶子第一环 = hubRadius + 这个值（要能容下方框本身的高度）
    ringStep: 80,
    leafGap: 12,
    hubGap: 20,             // 相邻方框之间至少留多少
    categoryGapDeg: 6,      // 类别扇区之间的角度间隙
    minSectorDeg: 12,       // 单个类别的最小扇区（1 个词也要能放下方框）；
                            // 8° 时 44px 的方框要半径 315px 才塞得下，整图被撑到 1700px
    // V11.115：3 → 4。实测 biology（10 类 × 每类 6 = 48 个词）：3 环只落得下 34 个，
    // 4 环 48 个全放下（画布 1,160 → 1,370px）。少的那些不是「数据没有」，是几何放不下。
    maxRings: 4,
    maxPerRing: 30,
    startAngle: -Math.PI / 2,
    arcSafety: 1.08,        // 弦长 < 弧长，留 8% 余量
    hubWidth: 60,           // 仅在调用方没给 width 时兜底（真实宽度按中文标签算）
    pad: 60                 // 1,370 → 1,140 的另一半来自这里（80 → 60）
};

var computeRadialTreeLayout = function(spec) {
    spec = spec || {};
    var opt = {};
    for (var k in RADIAL_TREE_DEFAULTS) {
        opt[k] = (typeof spec[k] === 'number') ? spec[k] : RADIAL_TREE_DEFAULTS[k];
    }

    var center = spec.center || { id: 'center', label: 'center', width: 110 };
    var cats = (spec.categories || []).filter(function(c) { return c && c.key; });

    var out = {
        center: { id: center.id, x: 0, y: 0 },
        hubs: [], leaves: [], rings: [], overflow: [],
        hubRadius: 0, leafRingStep: opt.ringStep, hubGap: 0,
        total: 0, categoryCount: cats.length, width: 0, height: 0
    };
    if (!cats.length) return out;

    var gap = opt.categoryGapDeg * Math.PI / 180;
    var free = Math.PI * 2 - gap * cats.length;
    if (free <= 0) { free = Math.PI * 2; gap = 0; }
    var minS = opt.minSectorDeg * Math.PI / 180;
    if (minS * cats.length > free) minS = free / cats.length;   // 类太多：缩到均分，但绝不重叠

    var totalLeaves = 0;
    for (var i0 = 0; i0 < cats.length; i0++) totalLeaves += (cats[i0].nodes || []).length;
    var extra = free - minS * cats.length;
    if (extra < 0) extra = 0;

    // ① 扇区：保底 + 按**所需弧长**加权
    //
    // V11.115：权重从「词数」改成「Σ(标签宽 + 间距)」。词数跟所需弧长并不成正比 ——
    // 实测 biology：`hyponym` 6 个词最宽 110px，`meronym` 6 个词最宽只有 68px，
    // 同样 6 个词要的角度差着 60%。按词数分，短标签的那类浪费角度、长标签的那类挤得
    // 一半进 overflow（实测 morphophonology 6 个只画得下 2 个）。按弧长分才拉平。
    var weights = [], totalWeight = 0;
    for (var w0 = 0; w0 < cats.length; w0++) {
        var ns0 = cats[w0].nodes || [], sw = 0;
        for (var w1 = 0; w1 < ns0.length; w1++) {
            sw += (ns0[w1].width || opt.hubWidth) + opt.leafGap;
        }
        if (sw <= 0) sw = 1;              // 空类别不该存在，但别让它把分母弄成 0
        weights.push(sw);
        totalWeight += sw;
    }

    var spans = [], cursor = opt.startAngle;
    for (var i1 = 0; i1 < cats.length; i1++) {
        var span = minS + (totalWeight ? extra * weights[i1] / totalWeight : extra / cats.length);
        spans.push({ start: cursor, end: cursor + span, span: span });
        cursor += span + gap;
    }
    out.hubGap = gap;

    // ② hub 半径
    var needArc = 0;
    for (var h1 = 0; h1 < cats.length; h1++) needArc += (cats[h1].width || opt.hubWidth) + opt.hubGap;
    var hubR = Math.max(opt.minHubRadius, needArc / (Math.PI * 2));
    for (var h2 = 0; h2 < cats.length; h2++) {
        var w2 = cats[h2].width || opt.hubWidth;
        if (spans[h2].span > 0) hubR = Math.max(hubR, w2 / spans[h2].span);
    }
    out.hubRadius = hubR;

    // ③ 方框落在扇区中线
    for (var c = 0; c < cats.length; c++) {
        var sp = spans[c];
        var mid = (sp.start + sp.end) / 2;
        out.hubs.push({
            id: '__hub__' + cats[c].key,
            key: cats[c].key,
            label: cats[c].label || cats[c].key,
            count: (cats[c].nodes || []).length,
            folded: cats[c].folded || 0,
            collapsed: !!cats[c].collapsed,
            angle: mid, radius: hubR,
            x: hubR * Math.cos(mid), y: hubR * Math.sin(mid),
            startAngle: sp.start, endAngle: sp.end
        });
    }

    // ④ 叶子：按弧长容量往外套环
    var maxR = hubR;
    for (var g = 0; g < cats.length; g++) {
        var cat = cats[g], sp2 = spans[g];
        var nodes = cat.nodes || [];
        if (!nodes.length) continue;

        // V11.115：按**每个叶子自己的宽度**累加占用弧长，不再「按最宽的那个算每格」。
        // 老算法用一个 `need = 最宽 + 间距` 乘出容量，只要类里有一个超长标签
        // （实测 `morphophonology` 里有个 212px 的 `la-new:biologia<id:biology>`），
        // 整类的容量就被它拖到 1 个/环 —— 其余 5 个短标签白白被挤进 overflow。
        // 现在是「挨个摆，摆不下就换外环」，长标签只吃自己那份角度。
        var rest = nodes.slice(), ring = 0;
        while (rest.length && ring < opt.maxRings) {
            var r = hubR + opt.hubRingStep + ring * opt.ringStep;
            var usable = (sp2.span * r) / opt.arcSafety;   // 这一环这一段弧能用的像素
            var acc = 0, cap = 0;
            while (cap < rest.length && cap < opt.maxPerRing) {
                var wNext = (rest[cap].width || 0) + opt.leafGap;
                if (acc + wNext > usable) break;
                acc += wNext;
                cap++;
            }
            if (cap <= 0) { ring++; continue; }
            var take = rest.slice(0, cap);
            rest = rest.slice(cap);
            for (var t = 0; t < take.length; t++) {
                // 单个放扇区正中；多个从 start 排到 end（两端就是扇区边界）
                var frac = (take.length === 1) ? 0.5 : (t / (take.length - 1));
                var ang = sp2.start + sp2.span * frac;
                out.leaves.push({
                    id: take[t].id,
                    label: take[t].label,
                    hub: cat.key,
                    ring: ring,
                    angle: ang,
                    radius: r,
                    x: r * Math.cos(ang),
                    y: r * Math.sin(ang)
                });
                if (r > maxR) maxR = r;
            }
            ring++;
        }
        for (var oi = 0; oi < rest.length; oi++) out.overflow.push({ id: rest[oi].id, hub: cat.key });
    }

    out.total = out.leaves.length;
    out.rings.push({ ring: -1, radius: hubR });   // -1 = 方框那一圈
    for (var q = 0; q < opt.maxRings; q++) {
        out.rings.push({ ring: q, radius: hubR + opt.hubRingStep + q * opt.ringStep });
    }
    out.width = maxR * 2 + opt.pad * 2;
    out.height = out.width;
    return out;
};
