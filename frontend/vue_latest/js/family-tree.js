/**
 * family-tree.js —— 词族树（根 → 同族成员）的**纯几何**布局
 *
 * 与 radial-layout.js / graph-module.js 同一套纪律：
 *   **不碰 cytoscape、不读 DOM**，只吃「中心词 + 词根 + 成员（含词频 band）」，吐「坐标 + 半径 + 颜色档」。
 * 这样无头就能断言「成员不重叠」「同一词根的成员聚在同一扇区」「词频越高节点越大」「确定性」——
 * 否则又回到「只能在浏览器里肉眼看」。
 *
 * 结构（浅树，与 word_family.get_family 的数据形态一致）：
 *   中心词 → 词根节点（roots）→ 成员叶子（members）。
 *   只有一个词根时，中间层省略（中心词 → 成员直连）。
 *
 * 词频分级驱动**节点半径**（不是颜色，颜色留给「词根/成员」的类别区分）：
 *   - 成员按 zipf 值分档，zipf 越大（越常用）半径越大；查不到 zipf 的成员给最小半径，
 *     但**不许当 0 处理**（「查不到」≠「最罕见」，与 family-module 的 familyZipfBadge 同一条规则）。
 *
 * 确定性：所有排序键（按词、按 band）在进入几何计算前就排死，坐标可复算。
 *
 * 用法：window.computeFamilyTreeLayout = function(spec) {...}
 *   spec = {
 *     center: 'port',
 *     roots: ['port'],
 *     members: [{ word, meaning, zipf, zipf_band, freq, shared }]
 *   }
 * 返回 = {
 *     nodes: [{ id, label, kind('center'|'root'|'member'), x, y, radius, band }],
 *     edges: [{ source, target }],
 *     viewport: { width, height }
 *   }
 */
var FAMILY_TREE_DEFAULTS = {
    centerRadius: 46,        // 中心词节点半径
    rootRadius: 38,          // 词根节点半径
    memberBase: 20,          // 成员最小半径
    memberStep: 6,           // 每升一档 zipf 增大的半径
    minRing: 150,            // 词根那一圈的半径
    memberRingStep: 90,      // 成员圈相对词根圈的增量
    gap: 26,                 // 相邻成员的最小间距（弧长方向）
    labelWidth: 8,           // 每个字符的估算宽度（px）
};

var _ftEstW = function(label) {
    // 与 radial-categories.js 的 estW 同一口径：min(44, 字符数*6+20)
    return Math.max(44, String(label).length * 6 + 20);
};

var _ftBandScore = function(m) {
    // 成员词频分档 → 半径档位（0~4）。zipf 查不到记 -1（不许当 0），外面再兜底。
    if (!m || !(m.zipf > 0)) return -1;
    var z = m.zipf;
    if (z >= 5.5) return 4;      // 极常用
    if (z >= 4.5) return 3;
    if (z >= 3.5) return 2;
    if (z >= 2.5) return 1;
    return 0;                    // 罕见
};

var computeFamilyTreeLayout = function(spec) {
    spec = spec || {};
    var D = FAMILY_TREE_DEFAULTS;
    var center = spec.center || '';
    var roots = (spec.roots || []).slice().sort();
    var members = (spec.members || []).slice();

    var nodes = [];
    var edges = [];

    if (!center) {
        return { nodes: [], edges: [], viewport: { width: 0, height: 0 } };
    }

    // 中心词节点
    nodes.push({ id: 'center', label: center, kind: 'center',
                 x: 0, y: 0, radius: D.centerRadius, band: null });

    if (!roots.length || !members.length) {
        // 没有词根或没有成员：只画中心词，不硬造结构
        return { nodes: nodes, edges: edges, viewport: { width: D.centerRadius * 4, height: D.centerRadius * 4 } };
    }

    // 成员按「共享词干数降序、zipf 降序、字典序」排死，保证确定性
    var sorted = members.slice().sort(function(a, b) {
        var sa = (a.shared || []).length;
        var sb = (b.shared || []).length;
        if (sa !== sb) return sb - sa;
        var za = _ftBandScore(a), zb = _ftBandScore(b);
        if (za !== zb) return zb - za;
        return (a.word < b.word) ? -1 : (a.word > b.word ? 1 : 0);
    });

    var n = sorted.length;
    var hasMiddle = roots.length > 1;   // 多词根才画中间层

    // ---- 角分配：每个成员占一个扇区，均匀分 2π ----
    var full = 2 * Math.PI;
    var rootAngle = hasMiddle ? (2 * Math.PI / roots.length) : 0;

    var rootPos = {};
    var memberRing = D.minRing + (hasMiddle ? D.memberRingStep : 0);

    if (hasMiddle) {
        // 词根均匀分布在一圈上
        roots.forEach(function(r, i) {
            var a = -Math.PI / 2 + full * i / roots.length;
            var x = D.minRing * Math.cos(a);
            var y = D.minRing * Math.sin(a);
            rootPos[r] = { x: x, y: y };
            nodes.push({ id: 'root:' + r, label: r, kind: 'root',
                         x: x, y: y, radius: D.rootRadius, band: null });
            edges.push({ source: 'center', target: 'root:' + r });
        });
    }

    // 成员按「是否共享某个词根」归入扇区：共享多个词根的成员归到第一个（字典序最小）词根
    var byRoot = {};
    roots.forEach(function(r) { byRoot[r] = []; });
    var unassigned = [];

    sorted.forEach(function(m) {
        var shared = (m.shared || []).slice().sort();
        var owner = null;
        for (var i = 0; i < shared.length; i++) {
            if (byRoot[shared[i]]) { owner = shared[i]; break; }
        }
        if (owner) byRoot[owner].push(m);
        else unassigned.push(m);
    });

    // 把未归入任何词根的成员也接上（挂在第一个词根下）
    if (unassigned.length && roots.length) {
        byRoot[roots[0]] = byRoot[roots[0]].concat(unassigned);
    }

    // ---- 逐词根计算成员坐标（弧长容量法，保证不重叠）----
    var used = {};   // id -> true（成员可能共享词干，但不重复画）

    var placeMembers = function(group, rootKey) {
        // 这一组的角区间：无中间层时扫满 2π，有中间层时平分给每个词根
        var seg = hasMiddle ? (full / roots.length) : full;
        // 这一组在 roots 里的下标，决定起始角
        var idx = roots.indexOf(rootKey);
        var start = -Math.PI / 2 + seg * (hasMiddle ? idx : 0);

        // 按弧长容量往外套环。**单位必须统一**：成员占的是「弧长」（像素），
        // 在半径 ring 处换算成角度 = 弧长 / ring。cursor 用**角度**累加，
        // 换环判定也用角度 —— 像素与弧度混加就是错的（第一个成员就会假溢出）。
        var ring = memberRing;
        var cursor = 0;   // 本环已占用的角度（从 0 起，绝对角 = start + cursor）
        var row = 0;      // 本环已放成员数

        group.forEach(function(m) {
            var score = _ftBandScore(m);
            var radius = D.memberBase + (score >= 0 ? score * D.memberStep : 0);
            var arcPx = _ftEstW(m.word) + D.gap;   // 像素弧长
            var arc = arcPx / ring;                 // 换成角度（rad）
            // 这环装不下就往外套一环（第一环允许放第一个，哪怕它本身就超）
            if (row > 0 && cursor + arc > seg) {
                ring += D.memberRingStep;
                cursor = 0;
                row = 0;
                arc = arcPx / ring;   // 新半径下重新换算
            }
            var mid = start + cursor + arc / 2;
            var x = ring * Math.cos(mid);
            var y = ring * Math.sin(mid);
            var id = 'member:' + m.word;
            if (!used[id]) {
                used[id] = true;
                nodes.push({ id: id, label: m.word, kind: 'member',
                             x: x, y: y, radius: radius, band: score });
                var tgt = hasMiddle ? ('root:' + rootKey) : 'center';
                edges.push({ source: tgt, target: id });
            }
            cursor += arc;
            row += 1;
        });
    };

    if (hasMiddle) {
        roots.forEach(function(r) { placeMembers(byRoot[r], r); });
    } else {
        placeMembers(byRoot[roots[0]] || sorted, roots[0]);
    }

    // viewport：包住最远节点
    var maxR = D.centerRadius;
    nodes.forEach(function(nd) {
        var d = Math.sqrt(nd.x * nd.x + nd.y * nd.y) + nd.radius + 20;
        if (d > maxR) maxR = d;
    });
    var vp = maxR * 2;

    return { nodes: nodes, edges: edges, viewport: { width: vp, height: vp } };
};

if (typeof window !== 'undefined') {
    window.computeFamilyTreeLayout = computeFamilyTreeLayout;
    window.FAMILY_TREE_DEFAULTS = FAMILY_TREE_DEFAULTS;
}
