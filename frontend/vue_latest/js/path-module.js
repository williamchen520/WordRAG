/**
 * path-module.js（V11.122）—— 两词语义最短路径（一档功能 ②）
 *
 * 输入两个词，后端在语义关系图上做 BFS 最短路径（`/api/word/<a>/path/<b>`），
 * 返回一条「a → … → b」的路径，标出每一步是什么关系（同义 / 反义 / 派生 / 词源…）。
 *
 * 三条边界：
 *
 * 1. **结果三态不许合并**：走通（reachable + path）、无路径（reachable=false +
 *    reason）、深度超限（depth_exceeded）。三件事要分别讲清楚，不许都显示成
 *    「找不到路径」—— 那会把「隔太远」和「根本没关系」混成一句。
 * 2. **关系方向照实标**：语义关系在库里是有向存储（`word → target`），但路径查找
 *    是无向的（`sad → happy` 也能走到 `happy → sad` 的 antonym 边）。后端每条边带
 *    `reversed`，前端据此在箭头旁标「反向」，不假装方向是查询方向。
 * 3. **关系类型中文名在后端**（铁律 12）：前端不存 `synonym → 同义` 的映射表，
 *    显示名走 ctx.relationTypeName（graph-module 已有的唯一一份）。
 */
window.createPathModule = function(ctx) {
    var _seq = createSeqTicket();   // V11.127：换词/换端点竞态票据（说明见 utils.js）

    var searchWord = ctx.searchWord;
    var relationTypeName = ctx.relationTypeName;

    var pathA = Vue.ref('');
    var pathB = Vue.ref('');
    var pathResult = Vue.ref(null);      // 接口原样响应（含 from/to/reachable/...）
    var pathLoading = Vue.ref(false);
    var pathError = Vue.ref('');

    // 点「查路径」时，若 A 空则默认填当前搜索词（用户通常想「这个词跟谁最近」）
    var _resolveA = function() {
        var a = String(pathA.value || '').trim();
        if (!a && searchWord && searchWord.value) {
            a = String(searchWord.value).trim();
            pathA.value = a;
        }
        return a.toLowerCase();
    };

    var findPath = function() {
        var a = _resolveA();
        var b = String(pathB.value || '').trim().toLowerCase();
        if (!a || !b) {
            pathError.value = '请先填写两个单词';
            return Promise.resolve(false);
        }
        if (a === b) {
            pathError.value = '两个词相同，路径就是它自己';
            return Promise.resolve(false);
        }

        var ticket = _seq.next();   // 领票：上一次「查路径」就地作废
        pathLoading.value = true;
        pathError.value = '';
        pathResult.value = null;

        return Http.getEnvelope('/api/word/' + encodeURIComponent(a) +
                                '/path/' + encodeURIComponent(b) + '?max_depth=6')
            .then(function(res) {
                if (_seq.isStale(ticket)) return false;   // 迟到的旧响应：不写任何状态
                var d = res.body || {};
                if (res.status !== 200) {
                    pathError.value = d.error || ('查询失败: ' + res.status);
                    pathLoading.value = false;
                    return false;
                }
                pathResult.value = d;
                pathLoading.value = false;
                return true;
            })
            .catch(function(e) {
                if (_seq.isStale(ticket)) return false;   // 旧请求的失败不许写成新词的错误
                pathError.value = '查询路径失败：' + (e && e.message ? e.message : e);
                pathLoading.value = false;
                return false;
            });
    };

    // 换词时清掉上一次的路径（由 app.js 的 reset 链调用）
    var resetPath = function() {
        _seq.next();                    // 换词：作废在途请求
        pathResult.value = null;
        pathError.value = '';
        // A 不重置：留着让用户知道「刚才是跟哪个词比」，B 清空便于输入新词
        pathB.value = '';
    };

    // ---- 渲染用 computed ----
    var pathReachable = Vue.computed(function() {
        return !!(pathResult.value && pathResult.value.reachable);
    });
    var pathNodes = Vue.computed(function() {
        var r = pathResult.value;
        return (r && r.path) || [];
    });
    var pathEdges = Vue.computed(function() {
        var r = pathResult.value;
        return (r && r.edges) || [];
    });
    var pathDepth = Vue.computed(function() {
        var r = pathResult.value;
        return (r && r.depth) || 0;
    });
    var pathReason = Vue.computed(function() {
        var r = pathResult.value;
        return (r && r.reason) || '';
    });
    var pathDepthExceeded = Vue.computed(function() {
        var r = pathResult.value;
        return !!(r && r.depth_exceeded);
    });
    var pathNeighborsTruncated = Vue.computed(function() {
        var r = pathResult.value;
        return !!(r && r.neighbors_truncated);
    });
    // 每条边的中文关系名：走 ctx.relationTypeName，前端不存映射表
    var pathEdgeLabel = function(e) {
        var name = '';
        if (relationTypeName && typeof relationTypeName === 'function') {
            name = relationTypeName(e.relation_type);
        }
        return name || e.relation_type;
    };
    var pathHasResult = Vue.computed(function() {
        return pathResult.value !== null;
    });

    return {
        pathA: pathA,
        pathB: pathB,
        pathResult: pathResult,
        pathLoading: pathLoading,
        pathError: pathError,
        findPath: findPath,
        resetPath: resetPath,
        pathReachable: pathReachable,
        pathNodes: pathNodes,
        pathEdges: pathEdges,
        pathDepth: pathDepth,
        pathReason: pathReason,
        pathDepthExceeded: pathDepthExceeded,
        pathNeighborsTruncated: pathNeighborsTruncated,
        pathEdgeLabel: pathEdgeLabel,
        pathHasResult: pathHasResult,
    };
};
