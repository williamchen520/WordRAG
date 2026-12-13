/**
 * translation-module.js —— 单词详情双语翻译（V11.63 三态 + 请求闸门）
 *
 * 从 app.js 拆出（V11.121 之后的模块化收口）：翻译状态机与请求闸门原先
 * 内联在主入口 setup() 里，与释义/例句展示逻辑交错，主文件因此膨胀到 2700+ 行。
 * 本模块只负责「把当前词条的英文翻成中文」这一件事：
 *   1. 三态：off（不请求不显示）/ ondemand（点一下才翻）/ always（换词自动翻）；
 *   2. 请求闸门：只翻「当前可见」的释义与例句，展开分组后能补翻新露出的；
 *   3. 失败要「说出来」并可点重试（后端 V11.19 失败返回 503，不许英文冒充中文）。
 *
 * 依赖（全部经 ctx 传入，只读）：
 *   ctx.definitionsList / examplesList / visibleDefinitionIndices / etymologyText
 *   ctx.examplesExpanded / ctx.etymologyTranslationSource
 *   ctx.EXAMPLES_PREVIEW_COUNT / ctx.EX_TRANSLATE_LIMIT
 *
 * 释义/例句的「展开/折叠」仍留在 app.js（它们是展示逻辑），展开时经
 * ctx.translateVisibleDefinitions / ctx.translateVisibleExamples 调回本模块补翻。
 */
window.createTranslationModule = function(ctx) {

    // ---- 三态常量与 localStorage 键 ----
    var TRANSLATE_MODE_KEY = 'etymology_translate_mode';
    var TRANSLATE_DEFAULT_MODE = 'ondemand';
    var TRANSLATE_MODES = ['off', 'ondemand', 'always'];

    // 铁律 4：外部数据（localStorage 也算外部）进状态前先验形态 ——
    // 存了别的值就当没存，绝不把脏值当模式用。
    function loadTranslateMode() {
        try {
            var raw = localStorage.getItem(TRANSLATE_MODE_KEY);
            if (raw && TRANSLATE_MODES.indexOf(raw) !== -1) return raw;
        } catch (e) {}
        return TRANSLATE_DEFAULT_MODE;
    }

    // ---- 响应式状态 ----
    var translateMode = Vue.ref(loadTranslateMode());
    var zhRequestedForWord = Vue.ref(false);   // 按需：本词是否已经点过「翻译本词」
    var alwaysHidden = Vue.ref(false);         // 总是：本词是否临时收起中文（不改变模式）
    var isDetailTranslating = Vue.ref(false);
    var translatedDefs = Vue.ref({});
    // V11.134：换词票据。translate 请求在飞的时候换词，旧响应**不许**写进新词
    // 的缓存 —— 旧版按 `def_<index>` 存、resetTranslation 只换对象，晚到的
    // `.then` 会写进新对象，旧词的中文就出现在新词下面（词源更糟：只有一个槽）。
    var wordToken = 0;
    // V11.34：正在翻译中的释义下标（"翻译中…"只在该显示的时候显示）
    var pendingDefs = Vue.ref({});
    var translatedExamples = Vue.ref({});
    var translatedEtymology = Vue.ref('');

    // V11.19：翻译失败要「说出来」，并且点一下能只重试失败的那些。
    var TRANSLATION_FAIL_TEXT = '翻译失败，点击重试';

    // 「中文栏要不要显示」= 纯派生量，不再是可随手赋值的 ref。
    // off 一律不显示；always 默认显示（可临时收起）；ondemand 点过才显示。
    var showBilingual = Vue.computed(function() {
        var m = translateMode.value;
        if (m === 'off') return false;
        if (m === 'always') return !alwaysHidden.value;
        return zhRequestedForWord.value;
    });

    function isTranslationFailed(text) {
        return text === TRANSLATION_FAIL_TEXT;
    }

    // 点一下失败的译文：清掉失败标记，再补翻；成功的条目不受影响
    function retryFailedTranslations() {
        var changed = false;
        var i;
        var dk = Object.keys(translatedDefs.value);
        for (i = 0; i < dk.length; i++) {
            if (isTranslationFailed(translatedDefs.value[dk[i]])) {
                delete translatedDefs.value[dk[i]];
                changed = true;
            }
        }
        var ek = Object.keys(translatedExamples.value);
        for (i = 0; i < ek.length; i++) {
            if (isTranslationFailed(translatedExamples.value[ek[i]])) {
                delete translatedExamples.value[ek[i]];
                changed = true;
            }
        }
        if (isTranslationFailed(translatedEtymology.value)) {
            translatedEtymology.value = '';
            changed = true;
        }
        if (changed) translateDetailContent();
    }

    function persistTranslateMode() {
        try { localStorage.setItem(TRANSLATE_MODE_KEY, translateMode.value); } catch (e) {}
    }

    // 切模式（模板 v-model 先改 translateMode，@change 再调这里落盘）。
    // 也允许显式传值，方便无头测试与将来的设置面板。
    function setTranslateMode(mode) {
        if (typeof mode === 'string' && TRANSLATE_MODES.indexOf(mode) !== -1) {
            translateMode.value = mode;
        }
        persistTranslateMode();
        // 换模式后「本词已请求 / 已收起」都没意义了，复位到该模式的初态
        zhRequestedForWord.value = false;
        alwaysHidden.value = false;
        if (translateMode.value === 'always') translateDetailContent();
    }

    // 那个 🌐 按钮在不同模式下的语义（同一个按钮，不新增控件）
    function onTranslateButton() {
        var m = translateMode.value;
        if (m === 'off') {
            // 判据 2：off ≠ 删除 —— 一次点击回到可用状态，并立刻翻译本词
            translateMode.value = 'ondemand';
            persistTranslateMode();
            zhRequestedForWord.value = true;
            translateDetailContent();
            return;
        }
        if (m === 'always') {
            alwaysHidden.value = !alwaysHidden.value;
            if (!alwaysHidden.value) translateDetailContent();
            return;
        }
        // ondemand：点一下翻译本词；再点一下收起（译文已缓存，不会重复请求）
        zhRequestedForWord.value = !zhRequestedForWord.value;
        if (zhRequestedForWord.value) translateDetailContent();
    }

    // V11.63：换词后的翻译策略 —— **唯一**决定「要不要自动请求」的地方。
    function applyTranslateModeOnWordLoad() {
        if (translateMode.value === 'always') translateDetailContent();
    }

    var translateButtonLabel = Vue.computed(function() {
        var m = translateMode.value;
        if (m === 'off') return '🌐 打开翻译';
        if (m === 'always') return alwaysHidden.value ? '🌐 显示中文' : '🌐 隐藏中文';
        return zhRequestedForWord.value ? '🌐 收起中文' : '🌐 翻译本词';
    });

    var translateButtonTitle = Vue.computed(function() {
        var m = translateMode.value;
        if (m === 'off') return '翻译当前关着（能力一直在）：点一下切到「按需」并翻译本词';
        if (m === 'always') return '总是：换词自动翻译。点一下临时收起 / 显示中文';
        return '按需：点一下才翻译当前词，换词不会自动请求';
    });

    // 翻译「当前可见」的例句：折叠时只翻前 2 条，展开后翻到上限
    function translateVisibleExamples() {
        var list = ctx.examplesList.value;
        var token = wordToken;
        var limit = ctx.examplesExpanded.value
            ? Math.min(ctx.EX_TRANSLATE_LIMIT, list.length)
            : Math.min(ctx.EXAMPLES_PREVIEW_COUNT, list.length);
        var promises = [];
        for (var j = 0; j < limit; j++) {
            (function(index) {
                var ex = list[index];
                var exKey = 'ex_' + index;
                if (!translatedExamples.value[exKey]) {
                    promises.push(
                        WordAPI.translate(ex)
                            .then(function(result) {
                                if (token !== wordToken) return;
                                translatedExamples.value[exKey] = result;
                            })
                            .catch(function() {
                                if (token !== wordToken) return;
                                translatedExamples.value[exKey] = TRANSLATION_FAIL_TEXT;
                            })
                    );
                }
            })(j);
        }
        return promises;
    }

    function translateDetailContent() {
        var token = wordToken;
        var allPromises = [];

        // 翻译释义：翻**当前可见**的那些。V11.34 起可见集合由分组决定。
        allPromises = allPromises.concat(ensureDefTranslations(ctx.visibleDefinitionIndices.value));

        // 翻译例句（按需：折叠时只翻可见的 2 条）
        allPromises = allPromises.concat(translateVisibleExamples());

        // 翻译词源。有散文用散文（ctx.etymologyTranslationSource 由词源树模块提供），
        // 切不出来就还是整段原文（与改版前完全一致，降级不许更差）。
        var etySource = (ctx.etymologyTranslationSource && ctx.etymologyTranslationSource.value)
            || ctx.etymologyText.value;
        if (etySource && !translatedEtymology.value) {
            allPromises.push(
                WordAPI.translate(etySource)
                    .then(function(result) {
                        if (token !== wordToken) return;
                        translatedEtymology.value = result;
                    })
                    .catch(function() {
                        if (token !== wordToken) return;
                        translatedEtymology.value = TRANSLATION_FAIL_TEXT;
                    })
            );
        }

        if (!allPromises.length) return Promise.resolve();

        isDetailTranslating.value = true;
        // V11.19：返回 Promise —— 调用方（含无头测试）可以 await 到翻译真正落地。
        return Promise.all(allPromises).then(function() {
            if (token === wordToken) isDetailTranslating.value = false;
        }).catch(function() {
            if (token === wordToken) isDetailTranslating.value = false;
        });
    }

    // V11.34：翻译指定下标的释义（幂等：已翻过 / 正在翻的跳过）
    function isDefTranslationPending(index) {
        return !!pendingDefs.value['def_' + index];
    }

    function ensureDefTranslations(indices) {
        var promises = [];
        var list = ctx.definitionsList.value;
        var token = wordToken;
        for (var i = 0; i < indices.length; i++) {
            (function(index) {
                var def = list[index];
                if (!def || !def.text) return;
                var key = 'def_' + index;
                if (translatedDefs.value[key]) return;
                if (pendingDefs.value[key]) return;
                pendingDefs.value[key] = true;
                promises.push(
                    WordAPI.translate(def.text)
                        .then(function(result) {
                            if (token !== wordToken) return;
                            translatedDefs.value[key] = result;
                        })
                        .catch(function() {
                            if (token !== wordToken) return;
                            translatedDefs.value[key] = TRANSLATION_FAIL_TEXT;
                        })
                        .then(function() {
                            // 旧请求链不许删新词的 pending 标记
                            if (token === wordToken) delete pendingDefs.value[key];
                        })
                );
            })(indices[i]);
        }
        return promises;
    }

    // 翻了才有东西可显示 —— 展开分组时调用
    function translateVisibleDefinitions() {
        var token = wordToken;
        var promises = ensureDefTranslations(ctx.visibleDefinitionIndices.value);
        if (!promises.length) return;
        isDetailTranslating.value = true;
        Promise.all(promises).then(function() {
            if (token === wordToken) isDetailTranslating.value = false;
        }).catch(function() {
            if (token === wordToken) isDetailTranslating.value = false;
        });
    }

    function getDefTranslation(index) {
        return translatedDefs.value['def_' + index] || '';
    }

    function getExampleTranslation(index) {
        return translatedExamples.value['ex_' + index] || '';
    }

    // V11.134：只有「在翻译上限内、且还没有结果」的例句才显示「翻译中…」。
    // 旧模板把「没有译文」一律当 pending：超过 EX_TRANSLATE_LIMIT 的例句
    // 永远不会被请求，于是第 21 条起永远显示「翻译中…」，点重试也没用。
    function exampleTranslationPending(index) {
        return !getExampleTranslation(index) && index < ctx.EX_TRANSLATE_LIMIT;
    }

    function exampleTranslationText(index) {
        var text = getExampleTranslation(index);
        if (text) return text;
        return exampleTranslationPending(index) ? '翻译中…' : '';
    }

    // V11.3：切换单词时清空上一个词的翻译缓存。
    // 拆成独立方法，供 app.js 的 resetDetailTranslation（换词重置编排者）调用。
    function resetTranslation() {
        // 先作废在途请求：旧响应即使晚到也不许写进新词的缓存
        wordToken++;
        translatedDefs.value = {};
        pendingDefs.value = {};
        translatedExamples.value = {};
        translatedEtymology.value = '';
        zhRequestedForWord.value = false;
        alwaysHidden.value = false;
    }

    // V11.136：旧版整词翻译（app.js 里内联的 translateWord）搬到这里。
    // 它与详情页逐条翻译是两条链，状态在 use-detail-session.js。
    function translateWord() {
        var word = ctx.searchWord.value.trim();
        if (!word) {
            ctx.error.value = '请先输入要翻译的单词';
            return;
        }
        var self = ctx;
        self.isTranslating.value = true;
        self.translatedText.value = '';
        WordAPI.translate(word)
            .then(function(result) {
                self.translatedText.value = result;
                self.isTranslating.value = false;
            })
            .catch(function(err) {
                console.error('翻译失败', err);
                self.translatedText.value = '翻译失败，请稍后重试';
                self.isTranslating.value = false;
            });
    }

    return {
        translateMode: translateMode,
        zhRequestedForWord: zhRequestedForWord,
        alwaysHidden: alwaysHidden,
        isDetailTranslating: isDetailTranslating,
        translatedDefs: translatedDefs,
        pendingDefs: pendingDefs,
        translatedExamples: translatedExamples,
        translatedEtymology: translatedEtymology,
        showBilingual: showBilingual,
        translateButtonLabel: translateButtonLabel,
        translateButtonTitle: translateButtonTitle,
        isTranslationFailed: isTranslationFailed,
        retryFailedTranslations: retryFailedTranslations,
        setTranslateMode: setTranslateMode,
        onTranslateButton: onTranslateButton,
        applyTranslateModeOnWordLoad: applyTranslateModeOnWordLoad,
        translateVisibleExamples: translateVisibleExamples,
        translateDetailContent: translateDetailContent,
        isDefTranslationPending: isDefTranslationPending,
        ensureDefTranslations: ensureDefTranslations,
        translateVisibleDefinitions: translateVisibleDefinitions,
        getDefTranslation: getDefTranslation,
        getExampleTranslation: getExampleTranslation,
        exampleTranslationPending: exampleTranslationPending,
        exampleTranslationText: exampleTranslationText,
        resetTranslation: resetTranslation,
        translateWord: translateWord,   // V11.136：整词翻译（旧内联逻辑）
    };
};
