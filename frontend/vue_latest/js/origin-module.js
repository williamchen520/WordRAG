/**
 * origin-module.js（V11.71）—— 跨语言来源（T10 第 11 项）
 *
 * 词条页「🌱 词源」里多两行：
 *     继承 中古英语 dixionare
 *     同源 苏格兰语 fre · 北弗里西亚语 frai
 *
 * 数据由 `/api/word/<word>` 的 `origin` 字段下发，**句子已经在后端拼好**
 * （`direct_text` / `cognate_text`）。这一模块只做两件事：把字段取出来、
 * 判断这一块要不要显示。
 *
 * 四条边界：
 *
 * 1. **前端一处映射表都没有**。关系词（继承 / 借自 / 仿译 / 派生自）与语言中文名
 *    全在后端（铁律 12）—— 前端没机会把 `bor` 写成「继承」，也没机会把 `enm`
 *    显示给用户看。
 * 2. **没有数据就不显示，也不写「暂无」**。`origin` 字段整个不存在时，
 *    这一块**不出现** —— 与「有数据但解析不出来」是两件事，前端不去猜（铁律 41）。
 *    实测 154,729 个有词源数据的词形里 81.24% 能出这两行，前 1000 常用词 83.2%。
 * 3. **不合并两行**。直接来源（`direct_text`）与同源（`cognate_text`）是两类信息：
 *    前者是「这个词从哪来」，后者是「别的语言里跟它同源的词」。
 * 4. **不改词源散文**。上面那段 `etymologyText`（英文 / 带 AI 翻译）原样保留，
 *    这两行是**附加的稳定注记**，不替代它 —— 散文里有完整故事，这两行只给
 *    不依赖翻译质量的结论。
 */
window.createOriginModule = function(ctx) {
    var wordInfo = ctx.wordInfo;          // /api/word/<word> 的完整响应

    var _origin = function() {
        // ⚠️ 位置在 `wordInfo.metadata.origin`，**不是顶层** —— `/api/word/<word>`
        // 把词条元数据整个挂在 `metadata` 下（顶层只有 metadata / relations_* /
        // query_time / word）。写错层级的后果是「永远取到 undefined、两行永不出现」，
        // 而且不报错 —— 所以守卫里专门有一项钉住这个层级（tests/check_origin_line.py §6）。
        var wi = wordInfo && wordInfo.value;
        return (wi && wi.metadata && wi.metadata.origin) || {};
    };

    // 「借自 新拉丁语 biologia」/「继承 中古英语 fre」
    var originDirectText = Vue.computed(function() {
        return _origin().direct_text || '';
    });

    // 「同源 德语 frei · 荷兰语 vrij」
    var originCognateText = Vue.computed(function() {
        return _origin().cognate_text || '';
    });

    // 这一块整体有没有东西可显示（词源散文可能为空，但来源注记非空）
    var originHasContent = Vue.computed(function() {
        return !!(originDirectText.value || originCognateText.value);
    });

    // V11.122：词源「涉及语言 + PIE 形式」条带（一档功能 ③）。
    // 后端已结构化下发（metadata.etymology_chain），这里只管取出来、判显示。
    // ⚠️ 不画 →、不排序：语言顺序是数据收录顺序，不代表年代（后端 order_note 已声明），
    //    前端没有机会自己重排 —— 它只拿一个数组，用 · 分隔渲染。
    var etymologyChain = Vue.computed(function() {
        var wi = wordInfo && wordInfo.value;
        return (wi && wi.metadata && wi.metadata.etymology_chain) || null;
    });

    var etymologyChainLanguages = Vue.computed(function() {
        var c = etymologyChain.value;
        return (c && c.languages) || [];
    });
    var etymologyChainLangHidden = Vue.computed(function() {
        var c = etymologyChain.value;
        return (c && c.languages_hidden) || 0;
    });
    var etymologyChainPie = Vue.computed(function() {
        var c = etymologyChain.value;
        return (c && c.pie_forms) || [];
    });
    var etymologyChainPieHidden = Vue.computed(function() {
        var c = etymologyChain.value;
        return (c && c.pie_forms_hidden) || 0;
    });
    var etymologyChainOrderNote = Vue.computed(function() {
        var c = etymologyChain.value;
        return (c && c.order_note) || '';
    });
    var hasEtymologyChain = Vue.computed(function() {
        var c = etymologyChain.value;
        return !!(c && (c.languages.length || c.pie_forms.length));
    });

    return {
        originDirectText: originDirectText,
        originCognateText: originCognateText,
        originHasContent: originHasContent,
        etymologyChain: etymologyChain,
        etymologyChainLanguages: etymologyChainLanguages,
        etymologyChainLangHidden: etymologyChainLangHidden,
        etymologyChainPie: etymologyChainPie,
        etymologyChainPieHidden: etymologyChainPieHidden,
        etymologyChainOrderNote: etymologyChainOrderNote,
        hasEtymologyChain: hasEtymologyChain,
    };
};
