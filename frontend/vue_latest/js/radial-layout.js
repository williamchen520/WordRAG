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
