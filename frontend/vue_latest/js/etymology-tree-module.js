/**
 * etymology-tree-module.js（V11.97）—— 把词源里压平的「树」折起来
 *
 * 现象（用户截图）：词条页「🌱 词源」第一段是一团
 * `Proto-Indo-European *deyḱ- Proto-Italic *deikō Latin dīcō …`，
 * 而它其实是**结构化数据被压成一串行**，最后那几句才是人写的散文。
 *
 * 数据侧不修（主库只读），后端在 `/api/word/<word>` 里额外下发两个切好的字段
 * （`etymology_split.py`，全库 98,699 条 / 9.8%，集中在 dictionary、free 这类高频词）：
 *
 *     metadata.merged.etymology_tree    首行 `Etymology tree` 之后、散文之前的逐行树
 *     metadata.merged.etymology_prose   尾部若干行散文
 *
 * 这一模块只做四件事：把两段取出来、算出「该显示哪一段」、给折叠块一个行数、
 * 指定**翻译源**（有散文就翻散文，别再把整棵树送进模型）。
 *
 * 五条边界：
 *
 * 1. **切不出来就退回原样**。两个字段都是空串时，`etymologyDisplayText` 就是原来的
 *    `etymologyText` —— 用户看到的与改版前一模一样，**降级不许更差**。
 * 2. **不改 `etymologyText`**。AI 上下文、翻译记忆的键都挂在它上面；这里只是**另取一份**。
 * 3. **翻译源跟着显示走**。有散文时翻散文：那一整棵树既没有语法、又特别容易让模型
 *    陷入复读（V11.95 的 `biology` 事故就是它触发的）。
 * 4. **不在前端做切分**。切分规则（行长 ≥ 60 / 引导词）只在后端一处，
 *    前端再有第二份就必然分叉。
 * 5. **失败要看得见**。`etymologyTreeLines` 直接写在折叠标题上，
 *    用户能判断这棵树值不值得展开，而不是点开一堆 `▲` 才发现没内容。
 */
window.createEtymologyTreeModule = function(ctx) {
    var wordInfo = ctx.wordInfo;          // /api/word/<word> 的完整响应

    var _merged = function() {
        // ⚠️ 层级是 `metadata.merged`，**不是** `metadata.etymology_*` ——
        // 与 `origin` 那条一样，写错层级不报错、只是永远取到 undefined
        // （守卫 tests/check_etymology_split.py §5 钉住这个位置）。
        var wi = wordInfo && wordInfo.value;
        return (wi && wi.metadata && wi.metadata.merged) || {};
    };

    // 原始散文（含树），来自 app.js 已有的 etymologyText 计算属性
    var _raw = function() {
        return (ctx.etymologyText && ctx.etymologyText.value) || '';
    };

    var etymologyTreeText = Vue.computed(function() {
        return _merged().etymology_tree || '';
    });

    var etymologyProseText = Vue.computed(function() {
        return _merged().etymology_prose || '';
    });

    var etymologyTreeLines = Vue.computed(function() {
        var t = etymologyTreeText.value;
        return t ? t.split('\n').length : 0;
    });

    // 折叠块要不要出现
    var hasEtymologyTree = Vue.computed(function() {
        return !!etymologyTreeText.value;
    });

    // 「🌱 词源」正文显示哪一段：有散文用散文，否则退回原文（改版前行为）
    var etymologyDisplayText = Vue.computed(function() {
        return etymologyProseText.value || _raw();
    });

    // 送给翻译的文本：同上。**不要再把整棵树送进模型** ——
    // 那既是无效 token，也是复读的温床（V11.95）。
    var etymologyTranslationSource = Vue.computed(function() {
        return etymologyProseText.value || _raw();
    });

    return {
        etymologyTreeText: etymologyTreeText,
        etymologyProseText: etymologyProseText,
        etymologyTreeLines: etymologyTreeLines,
        hasEtymologyTree: hasEtymologyTree,
        etymologyDisplayText: etymologyDisplayText,
        etymologyTranslationSource: etymologyTranslationSource,
    };
};
