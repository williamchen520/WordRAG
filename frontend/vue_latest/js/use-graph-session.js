// @ts-check
/**
 * `use-graph-session` —— 图谱与关系筛选的领域状态（V11.136 第四批）。
 *
 * 从 `app.js` 的 `setup()` 抽出：
 *   · 关系筛选（数据源 / 分类槽 / 标签 / 视图模式）；
 *   · 图谱开关（全图 / 径向 / 物理 / 深度 / 边样式 / 鱼眼）；
 *   · 多选关系类型与统计；
 *   · 节点信息框状态。
 *
 * **不包含** Cytoscape 实例、布局算法与请求编排 —— 那些仍在 app.js / graph-module.js。
 */

/** @typedef {{ sourceFilter: any, slotFilter: any, tagFilter: any,
 *             relationsViewMode: any, showRelationTagFilter: any,
 *             graphReady: any, graphExportMsg: any, graphExportErr: any,
 *             ankiExportMsg: any, ankiExportErr: any,
 *             fullNetworkMode: any, radialMode: any, radialCanGoBack: any,
 *             radialCrumb: any, physicsEnabled: any, maxDepth: any,
 *             filterRelationType: any, selectedRelationTypes: any,
 *             filterActive: any, graphRelationTypes: any,
 *             showRelationFilter: any, graphStats: any,
 *             edgeFocusMode: any, displayDepth: any, fisheyeEnabled: any,
 *             edgeStyle: any, edgeStyleOptions: any[],
 *             displayDepthOptions: any[], relationTypeOptions: any[],
 *             nodeInfoVisible: any, nodeInfoLoading: any,
 *             nodeInfoData: any, nodeInfoPosition: any }} GraphSession */

window.createGraphSession = function() {
    var Vue = window.Vue;

    // 关系筛选：数据源 / 分类槽 / 标签（五源联合索引，不合并展示）
    var sourceFilter = Vue.ref([]);
    var slotFilter = Vue.ref([]);
    var tagFilter = Vue.ref([]);
    var relationsViewMode = Vue.ref('category');
    var showRelationTagFilter = Vue.ref(false);

    var graphReady = Vue.ref(false);
    var graphExportMsg = Vue.ref('');
    var graphExportErr = Vue.ref(false);
    var ankiExportMsg = Vue.ref('');
    var ankiExportErr = Vue.ref(false);
    var fullNetworkMode = Vue.ref(false);
    var radialMode = Vue.ref(false);
    var radialCanGoBack = Vue.ref(false);
    var radialCrumb = Vue.ref('');
    var physicsEnabled = Vue.ref(true);
    var maxDepth = Vue.ref(GRAPH_CONFIG.maxDepth);
    var filterRelationType = Vue.ref('all');
    var selectedRelationTypes = Vue.ref([]);
    // V11.106：区分「还没筛过（全显示）」与「显式选了 0 个（全隐藏）」。
    var filterActive = Vue.ref(false);
    var graphRelationTypes = Vue.ref([]);
    var showRelationFilter = Vue.ref(false);
    var graphStats = Vue.reactive({
        nodes: 0,
        edges: 0,
        depth: 0,
        ringHidden: 0
    });

    var edgeFocusMode = Vue.ref(false);
    var displayDepth = Vue.ref(0);
    var fisheyeEnabled = Vue.ref(false);
    var edgeStyle = Vue.ref('bezier');

    var edgeStyleOptions = [
        { value: 'bezier', name: '🎨 曲线' },
        { value: 'straight', name: '📏 直线' },
        { value: 'haystack', name: '⚡ 快速线' }
    ];
    var displayDepthOptions = [
        { value: 0, name: '全部层' },
        { value: 1, name: '只看第1层' },
        { value: 2, name: '前2层' },
        { value: 3, name: '前3层' },
        { value: 4, name: '前4层' }
    ];
    var relationTypeOptions = [
        { value: 'all', name: '全部关系' },
        { value: 'derivation', name: '派生词' },
        { value: 'synonym', name: '同义词' },
        { value: 'antonym', name: '反义词' },
        { value: 'etymology', name: '词源关系' },
        { value: 'hypernym', name: '上位词' },
        { value: 'hyponym', name: '下位词' },
        { value: 'inflection', name: '屈折变化' },
        { value: 'part', name: '部分词' },
        { value: 'morph', name: '形态音位' },
        { value: 'related', name: '相关词' },
        { value: 'root', name: '词根' },
        { value: 'prefix', name: '前缀' },
        { value: 'suffix', name: '后缀' },
        { value: 'morpheme', name: '词素' },
        { value: 'affix', name: '词缀' }
    ];

    var nodeInfoVisible = Vue.ref(false);
    var nodeInfoLoading = Vue.ref(false);
    var nodeInfoData = Vue.reactive({
        word: '',
        phonetic: '',
        pos: '',
        definition: '',
        relationType: '',
        depth: 0,
        expanded: false
    });
    var nodeInfoPosition = Vue.reactive({ x: 0, y: 0 });

    return {
        sourceFilter: sourceFilter,
        slotFilter: slotFilter,
        tagFilter: tagFilter,
        relationsViewMode: relationsViewMode,
        showRelationTagFilter: showRelationTagFilter,
        graphReady: graphReady,
        graphExportMsg: graphExportMsg,
        graphExportErr: graphExportErr,
        ankiExportMsg: ankiExportMsg,
        ankiExportErr: ankiExportErr,
        fullNetworkMode: fullNetworkMode,
        radialMode: radialMode,
        radialCanGoBack: radialCanGoBack,
        radialCrumb: radialCrumb,
        physicsEnabled: physicsEnabled,
        maxDepth: maxDepth,
        filterRelationType: filterRelationType,
        selectedRelationTypes: selectedRelationTypes,
        filterActive: filterActive,
        graphRelationTypes: graphRelationTypes,
        showRelationFilter: showRelationFilter,
        graphStats: graphStats,
        edgeFocusMode: edgeFocusMode,
        displayDepth: displayDepth,
        fisheyeEnabled: fisheyeEnabled,
        edgeStyle: edgeStyle,
        edgeStyleOptions: edgeStyleOptions,
        displayDepthOptions: displayDepthOptions,
        relationTypeOptions: relationTypeOptions,
        nodeInfoVisible: nodeInfoVisible,
        nodeInfoLoading: nodeInfoLoading,
        nodeInfoData: nodeInfoData,
        nodeInfoPosition: nodeInfoPosition
    };
};
