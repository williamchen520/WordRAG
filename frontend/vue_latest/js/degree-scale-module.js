/**
 * degree-scale-module.js（V11.73）—— 程度级阶（T10 第 9 项）
 *
 * 词条页里多一块：
 *
 *     📐 程度级阶
 *     档位从左到右程度依次加深；三套来源各自独立标注…
 *
 *     Wilkinson 2018                              第 1 档 / 共 5 档
 *     [big] › large › huge › enormous › gigantic
 *     deMelo 2013                                 第 2 档 / 共 4 档
 *     sizeable › [big] / large › huge › colossal
 *
 * 数据由 `/api/word/<word>` 的 `metadata.degree_scale` 下发，**句子与档位说明
 * 都在后端拼好**（`note` / `position_text` / `more_text` / `source_label`），
 * 这一模块只做三件事：取字段、判断要不要显示、把词变成可点的。
 *
 * 四条边界：
 *
 * 1. **前端一处映射表都没有**（铁律 12）。源的中文名（`deMelo 2013` /
 *    `Cocos 2018（众包）`）在后端 `degree_scale.SOURCE_LABELS`；「第 N 档 / 共 M 档」
 *    与「另有 N 条」也在后端算好 —— 前端不做 `total - count` 这种减法，
 *    截断时它会悄悄算错。
 * 2. **没有数据就不显示，也不写「暂无」**。`degree_scale` 整个字段不存在时这一块
 *    **不出现**（铁律 41）。这在绝大多数词上都会发生：库只覆盖 **447 个词形**，
 *    占主库 0.03% —— 看不到是常态，不是坏了（`/api/degree-scale/status` 有据可查）。
 * 3. **不猜方向**。`档位从左到右程度加深` 是数据源自身的排序口径（实测 187/187
 *    的 rank 都是连续 0..n-1），**不是**从文件名 `XXbig-little` 里猜出来的。
 *    文件名推出的「极名」只有 74.3% 能在链内找到对应词，所以后端根本没下发它。
 * 4. **不改词源散文、不并进同族面板**。级阶补的是「谁排在谁上面」这个**方向**，
 *    同族面板说的是「谁和谁同类」，两件事，各占一块。
 */
window.createDegreeScaleModule = function(ctx) {
    var wordInfo = ctx.wordInfo;          // /api/word/<word> 的完整响应

    var _ds = function() {
        // ⚠️ 位置在 `wordInfo.metadata.degree_scale`，**不是顶层** —— 写错层级的后果是
        // 「永远取到 undefined、这一块永不出现」，而且不报错（与 origin 同一个坑）。
        // 守卫 tests/check_degree_scale.py §6 专门钉住这个层级。
        var wi = wordInfo && wordInfo.value;
        return (wi && wi.metadata && wi.metadata.degree_scale) || {};
    };

    // 每条链：{source_label, position_text, n_levels, index, levels:[{forms, is_self}]}
    // ⚠️ `Array.isArray` 不是多余的：响应形状异常时 `|| []` 兜不住**非数组真值**
    //    （`chains: 'oops'` 会让 `v-for` 去遍历字符），与 origin 那处的兜底同源。
    var degreeScaleChains = Vue.computed(function() {
        var c = _ds().chains;
        return Array.isArray(c) ? c : [];
    });

    var degreeScaleHasContent = Vue.computed(function() {
        return degreeScaleChains.value.length > 0;
    });

    // 后端拼好的总说明（不在这里写「档位越大越强」这种话，口径只有一处）
    var degreeScaleNote = Vue.computed(function() {
        return _ds().note || '';
    });

    // 「另有 3 条」—— 后端算好的，前端不做减法
    var degreeScaleMoreText = Vue.computed(function() {
        return _ds().more_text || '';
    });

    // 点链上的任一同族词 -> 就地跳转查询（与 family-module 的 openFamilyWord 同一套）
    var openDegreeWord = function(w) {
        if (!w) return;
        var cur = (ctx.searchWord && ctx.searchWord.value || '').trim().toLowerCase();
        if (w === cur) return;            // 点自己不发一次重复请求
        if (ctx.searchWord) ctx.searchWord.value = w;
        // ⚠️ **不调 `ctx.switchTab`**：这一块只出现在词条页，用户本来就站在 word 页上。
        //    多调一次会让本模块变成 `ai-module.js` 的下游（它提供 switchTab），
        //    跨模块依赖平白多一条 —— `tests/check_ctx_contract.py` 会拦（实测拦住了）。
        if (ctx.handleSearch) ctx.handleSearch();
    };

    return {
        degreeScaleChains: degreeScaleChains,
        degreeScaleHasContent: degreeScaleHasContent,
        degreeScaleNote: degreeScaleNote,
        degreeScaleMoreText: degreeScaleMoreText,
        openDegreeWord: openDegreeWord,
    };
};
