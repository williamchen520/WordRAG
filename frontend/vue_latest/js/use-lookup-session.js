// @ts-check
/**
 * `use-lookup-session` —— 查询面板的结果状态（V11.136 第七批）。
 *
 * 六组面板的**形状完全一致**：数据 + loading + error（+ 所属词，防旧词串台）。
 * 抽在一起，避免 app.js 里继续出现「每加一个面板就多 4 个 ref」。
 *
 * 请求编排仍在各模块（family / collocation / ecdict / wordnet / uspron）；
 * 这里只建状态，不改任何接口。
 */

/** @typedef {{ familyWord: any, familyRoots: any, familyMembers: any,
 *             familyLoading: any, familyError: any, familyIndexReady: any,
 *             familyIndexHint: any, familyIndexStats: any, familyPicked: any,
 *             familyPickedCount: any, familyAddMsg: any, familyLimit: any,
 *             familyKind: any, familyIgnored: any, familySignals: any,
 *             familyViewMode: any,
 *             collocations: any, collocLoading: any, collocError: any, collocWord: any,
 *             cooccurrence: any, coocLoading: any, coocError: any, coocWord: any,
 *             ecdict: any, ecdictLoading: any, ecdictError: any, ecdictWord: any,
 *             wordnet: any, wordnetLoading: any, wordnetError: any, wordnetWord: any,
 *             usPron: any, usPronLoading: any, usPronError: any, usPronWord: any }} LookupSession */

window.createLookupSession = function() {
    var Vue = window.Vue;

    // 词族
    var familyWord = Vue.ref('');
    var familyRoots = Vue.ref([]);
    var familyMembers = Vue.ref([]);
    var familyLoading = Vue.ref(false);
    var familyError = Vue.ref('');
    var familyIndexReady = Vue.ref(null);     // true / false / null(还没问过后端)
    var familyIndexHint = Vue.ref('');
    var familyIndexStats = Vue.ref({ stems: 0, pairs: 0 });
    var familyPicked = Vue.ref({});           // { word: true }
    var familyPickedCount = Vue.ref(0);
    var familyAddMsg = Vue.ref('');
    var familyLimit = Vue.ref(20);
    var familyKind = Vue.ref('');             // root / affix / none
    var familyIgnored = Vue.ref([]);
    var familySignals = Vue.ref(null);
    var familyViewMode = Vue.ref('list');     // list / tree

    // 搭配
    var collocations = Vue.ref({});
    var collocLoading = Vue.ref(false);
    var collocError = Vue.ref('');
    var collocWord = Vue.ref('');

    // 共现
    var cooccurrence = Vue.ref({});
    var coocLoading = Vue.ref(false);
    var coocError = Vue.ref('');
    var coocWord = Vue.ref('');

    // ECDICT
    var ecdict = Vue.ref({});
    var ecdictLoading = Vue.ref(false);
    var ecdictError = Vue.ref('');
    var ecdictWord = Vue.ref('');

    // WordNet
    var wordnet = Vue.ref({});
    var wordnetLoading = Vue.ref(false);
    var wordnetError = Vue.ref('');
    var wordnetWord = Vue.ref('');

    // 美式读音
    var usPron = Vue.ref({});
    var usPronLoading = Vue.ref(false);
    var usPronError = Vue.ref('');
    var usPronWord = Vue.ref('');

    return {
        familyWord: familyWord,
        familyRoots: familyRoots,
        familyMembers: familyMembers,
        familyLoading: familyLoading,
        familyError: familyError,
        familyIndexReady: familyIndexReady,
        familyIndexHint: familyIndexHint,
        familyIndexStats: familyIndexStats,
        familyPicked: familyPicked,
        familyPickedCount: familyPickedCount,
        familyAddMsg: familyAddMsg,
        familyLimit: familyLimit,
        familyKind: familyKind,
        familyIgnored: familyIgnored,
        familySignals: familySignals,
        familyViewMode: familyViewMode,
        collocations: collocations,
        collocLoading: collocLoading,
        collocError: collocError,
        collocWord: collocWord,
        cooccurrence: cooccurrence,
        coocLoading: coocLoading,
        coocError: coocError,
        coocWord: coocWord,
        ecdict: ecdict,
        ecdictLoading: ecdictLoading,
        ecdictError: ecdictError,
        ecdictWord: ecdictWord,
        wordnet: wordnet,
        wordnetLoading: wordnetLoading,
        wordnetError: wordnetError,
        wordnetWord: wordnetWord,
        usPron: usPron,
        usPronLoading: usPronLoading,
        usPronError: usPronError,
        usPronWord: usPronWord
    };
};
