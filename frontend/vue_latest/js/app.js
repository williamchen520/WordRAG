/**
 * Vue 3 应用主逻辑 - 知识图谱版（V11.1）
 * 集成 Cytoscape.js 知识图谱可视化
 *
 * V11.0 架构调整（相对 V10 的单库架构）：
 * 1. 从单库架构升级为多源联合检索架构，五个数据源各自独立展示、联合检索
 *    kaikki（维基词典）/ wordnet / etymology_db / unimorph（新增）/ morpholex（新增）
 * 2. 关系面板支持按「数据源 / 分类槽 / 标签」过滤（消费接口的 refs / extra）
 * 3. 支持「按关系类型」与「按数据源分组」两种视图切换
 *
 * V11.1 新增：
 * 1. 关系过滤侧栏：固定显示 kaikki/wordnet/etymology_db/unimorph/morpholex 五个数据源
 *    （始终可见，源无关系时显示 0），加分类槽多选面板
 * 2. 数据源与分类槽过滤组合（AND）：分类槽列表只显示当前选中数据源下的项
 * 3. （后端）AI 问答从通义千问 API 切换到本地 Ollama qwen2.5（http://localhost:11434）
 *
 * 功能：
 * 1. 单词查询（释义、例句、音标、词源、关系词）
 * 2. 知识图谱可视化（Cytoscape.js）
 * 3. 探索式点击展开（点节点长一阶关系）
 * 4. 全图模式
 * 5. 物理碰撞防重叠
 * 6. 三级熔断（深度≤6、单节点≤50、全局≤2000）
 * 7. 搜索历史、收藏、发音
 * 8. 多源关系筛选（数据源 / 分类槽 / 标签）
 */

// 从Vue全局对象获取API
var createApp = Vue.createApp;
var ref = Vue.ref;
var reactive = Vue.reactive;
var computed = Vue.computed;
var onMounted = Vue.onMounted;
var watch = Vue.watch;

// 版本号（唯一来源，后续小版本递增只改这里：...V11.5、V11.6、V11.7 ...）
// ⚠️ V11.46 那一版两套号第一次分开过（只改前端 → `API_VERSION` 停在 V11.45）。
//    V11.47 动了后端产物（oewn.db 的索引）与 `/wordnet/status` 的字段，两套号重新对齐。
// ⚠️ V11.80 又一次分开：Vue / Cytoscape 从 CDN 换成本地固定副本（只动 index.html + vendor/），
//    后端一行没改 → `API_VERSION` 仍停在 V11.78。
// V11.82（作者签名 / 暗码）与 V11.83（词库页级加密）后端都真改了 → 两套号重新同步到 V11.83。
// V11.84 换掉 `/api/search` 的取数方式（`LIKE` → 区间扫描），后端真改了，继续同步。
// V11.85 打包线换 MSIX：`launcher.py` 的词库目录不再写死「exe 旁边」，改成按候选
//    逐个探测（MSIX 装在 WindowsApps 只读目录、包里也没有词库）→ 后端真改，继续同步。
var APP_VERSION = 'V11.112';

// ==================== 图谱配置常量 ====================

// 节点颜色配置（按关系类型）

// 边的颜色配置（按关系类型，和节点颜色保持一致，稍微深一点）

createApp({
    setup: function() {
        // ==================== 响应式数据 ====================

        // 搜索相关
        var searchWord = ref('');
        var loading = ref(false);
        var error = ref('');
        var wordInfo = ref(null);

        // 标签页
        var activeTab = ref('word');
        var tabs = [
            { id: 'word', name: '单词详情', icon: '📖', iconImg: '' },
            { id: 'ai', name: 'AI助手', icon: '🤖', iconImg: 'img/ai-icon.png' },
            { id: 'history', name: '搜索历史', icon: '🕐', iconImg: '' },
            // V11.24：这个标签页的内容一直是「📚 单词本」面板，名字却叫「我的收藏」；
            // 而详情页的「⭐ 收藏」写的是另一份旧列表 —— 名字、按钮、内容三者互相不对应。
            // 现已统一到单词本一套数据，这里把名字改成实际内容。
            { id: 'vocab', name: '单词本', icon: '📚', iconImg: '' }
        ];

        // 快捷单词
        var quickWords = ['biology', 'happy', 'impossible', 'emotional', 'technology', 'universe'];

        // V11.26：本地数据「读不出来 / 存不进去」时的可见提示。
        // 规则：**故障不许静默**。读不出来就当空数据启动没问题，但必须让人看见 ——
        // 悄悄把用户的单词本清空，比报个错恶劣得多（他连「东西去哪了」都不知道）。
        var storageNotice = ref('');
        var addStorageNotice = function(text) {
            if (!text) return;
            storageNotice.value = storageNotice.value ? (storageNotice.value + '  ' + text) : text;
        };
        var dismissStorageNotice = function() { storageNotice.value = ''; };

        // 搜索历史
        // V11.26：这里原来是裸的 `JSON.parse(localStorage.getItem(...) || '[]')` ——
        // 存坏一次就在 **setup 期抛错 = 整站白屏**，而用户根本不知道是搜索历史把它搞崩的，
        // 除了自己去清站点数据没有任何自救路径。现在走形态守卫：读不出来就当空历史，
        // 原文备份，并且把这件事显示出来（console.warn + 顶部横幅）。
        var historyRead = readStoreJson('vue_demo_history', 'array', 'vue_demo_history__bak');
        var searchHistory = ref(historyRead.value);
        addStorageNotice(storeProblemText([
            { name: '搜索历史', status: historyRead.status, backup: 'vue_demo_history__bak' }
        ]));

        // V11.24：旧版「⭐ 收藏」只保留在 localStorage 里等迁移（见下方 loadVocab 之后的
        // migrateLegacyFavorites()），应用内不再有第二份收藏列表。
        // 原先这里有 vocabList / isInVocab / addToVocab / removeFromVocab / clearVocab
        // 一整套作用于 'vue_demo_vocab' 的实现，与单词本（vocabWords）并行 —— 已删除。

        // ==================== AI聊天相关响应式数据 ====================
        var aiEnabled = ref(false);              // AI功能是否启用
        var aiStatus = ref('检查中...');         // AI状态文本
        var aiModel = ref('');                   // AI模型名称
        // V11.79：「AI 设置」弹窗的全部状态。**一个对象，不是十几个散装 ref** ——
        // 这些字段只被 `ai-settings-module.js` 读写，拆开只会让 ctx 与 return
        // 两处各多十几行，而没有任何一处需要单独 watch。
        // ⚠️ 里面**没有**任何持久化路径：`apiKey` 只活在内存，存完/关窗即清空，
        //    既不进 localStorage，也不进 URL，也不写 cookie。
        var aiSettings = reactive({
            open: false,
            loading: false,          // 正在读配置
            saving: false,           // 正在保存
            testing: false,          // 正在测试连接
            clearing: false,         // 正在清除
            mode: 'auto',
            modeSource: '',
            preset: 'local-ollama',
            localBase: '',
            localModel: '',
            onlineBase: '',
            onlineModel: '',
            apiKey: '',
            keySet: false,
            configPath: '',
            status: null,            // /api/ai/status 的原始响应（脱敏，无 key）
            testChain: [],           // 最近一次测试的逐后端结果
            testApplied: false,      // 测过但没保存（= 已临时生效，未写盘）
            msg: '',
            msgErr: false,
            // V11.81：系统门禁数据（`/api/sysinfo` 的 mem 块）。null = 还没拿到，
            // 这时**不限制**本地模型 —— 拿不到不等于配置不够，不能把门锁死。
            sys: null,
        });
        // V11.81：首次启动的免责声明（第 3/5 项）。`needs` 初始 **false**：
        // 页面挂载后由 loadConsent() 问后端，问到了才决定弹不弹。
        // 为什么不初始化成 true —— 无头回归只跑 setup()、不挂载，初始 true 会让
        // 「模板引用」那几节平白多出一个全屏遮罩。真浏览器里 onMounted 必调
        // loadConsent()，而它的两条失败路径（读不到 / 读出错）都是 fail-closed
        // （照样弹），所以初始 false 不会把条款漏掉。
        var consent = reactive({
            needs: false,            // 要不要显示遮罩（后端说了算）
            docVersion: '',          // 条款版本（**只有后端有**，前端不写第二份）
            acceptedAt: '',          // 上次同意的时间（只显示，不参与判断）
            agreed: false,           // 勾选状态（不持久化，见 consent-module 文件头）
            saving: false,           // 正在提交
            error: '',               // 写不进去时的原因（原样显示，不许吞）
            overridable: false,      // 失败后才放出「仍然进入（本次不记录）」
        });
        // V11.81：帮助与常见问题（第 4/5 项）。`sys` 是 `/api/sysinfo` 的原样响应，
        // 只在**打开帮助时**才去读（帮助页反复开关不该刷服务端日志），读到就一直用缓存。
        // 初值 null 而不是空对象：模板据此区分「没读过」与「读过但字段缺失」——
        // 空对象会让路径显示成空字符串，看起来像「路径是空的」。
        var help = reactive({
            open: false,             // 弹窗开关
            openFaq: '',             // 当前展开的 FAQ id（空 = 全收起）
            loading: false,          // 正在读 /api/sysinfo
            sys: null,               // 系统信息（**后端原样**，前端不加工数字）
            err: '',                 // 读系统信息失败的原因（原样显示）
            folderBusy: '',          // 正在打开的目录键（log/user/data）
            folderMsg: '',           // 「已打开 / 打不开」的结果
            folderErr: false,        // 上面那条是不是错误
        });
        var aiMessages = ref([]);                // 聊天消息列表
        var aiInput = ref('');                   // 输入框内容
        var aiLoading = ref(false);               // 是否正在加载
        var aiSuggestions = [                     // 快捷建议
            '这个单词的词源故事是什么？',
            '帮我分析这个单词的构词法',
            '推荐几种记忆这个单词的方法',
            '用这个单词造几个例句'
        ];

        // 展开的关系类型
        var expandedRelations = reactive({});

        // V11.47：关系列表**每类先渲染这么多条**，超出的部分必须**报数**（铁律 2：隐藏必须报数）。
        // 之前模板里直接写死 `slice(0, 30)`：`take` 有 927 条关系，每类只给 30 条，
        // 标题上却写着「(342)」——用户看得见的和被告知的差 695 条，谁也不知道。
        // 现在上限提成常量、超出的条数由 relationHiddenCount() 算出来显示，
        // 并给「展开剩余」按钮（一次性放到全量）。
        var RELATION_PAGE = 30;
        var relationLimit = reactive({});

        // 关系筛选：数据源 / 分类槽 / 标签（五源联合索引，不合并展示）
        var sourceFilter = ref([]);           // 选中的数据源（空 = 全部）
        var slotFilter = ref([]);             // 选中的分类槽
        var tagFilter = ref([]);              // 选中的标签
        var relationsViewMode = ref('category');  // V11.2 默认按大类折叠 | type：按关系类型 | source：按数据源分组
        var showRelationTagFilter = ref(false);  // 筛选面板是否展开（与图谱的多选筛选面板区分）

        // ==================== 图谱相关响应式数据 ====================
        var graphReady = ref(false);           // 图谱是否已就绪（有节点）
        var graphExportMsg = ref('');          // V11.20：导出图表/数据的临时提示（成功或失败原因）
        var graphExportErr = ref(false);       // V11.20：上面那条提示是不是失败（决定红色/绿色）
        var ankiExportMsg = ref('');           // V11.25：词表导出（Anki / CSV）的临时提示
        var ankiExportErr = ref(false);        // V11.25：上面那条提示是不是失败
        var fullNetworkMode = ref(false);      // 全图模式
        // V11.111：径向模式（中心在圆心、关系词按语义组聚成扇区）
        var radialMode = ref(false);
        var radialCanGoBack = ref(false);      // 历史栈非空 -> 「返回」可点
        var radialCrumb = ref('');             // 面包屑（换中心的路径）
        var physicsEnabled = ref(true);        // 物理碰撞开关
        var maxDepth = ref(GRAPH_CONFIG.maxDepth); // 当前最大深度
        var filterRelationType = ref('all');   // 关系类型筛选（兼容旧版，单选）
        var selectedRelationTypes = ref([]);    // 多选关系类型筛选（filterActive 为 true 时才是「显式选择」）
        // V11.106：区分「还没筛过（全显示）」与「显式选了 0 个（全隐藏）」。
        // 之前靠 `selectedRelationTypes.length === 0` 判「全显示」→ 面板上全是 ☑，
        // 用户取消勾选一项时反而把它 push 进去、变成「只显示这一项」，其余全消失（语义反了）。
        var filterActive = ref(false);
        // V11.104：多选面板的类型清单**从当前图现算**（graph-module 在 updateGraphStats 里写）。
        // 之前手抄了 15 条：其中 8 条库里根本不存在，又漏掉 14 种真实类型（含全库最大的
        // etymology_relation = 31%），结果 43.4% 的关系选不到、一勾选就被全藏掉。
        var graphRelationTypes = ref([]);
        var showRelationFilter = ref(false);     // 是否显示关系筛选面板
        var graphStats = reactive({             // 图谱统计
            nodes: 0,                           // V11.48：只数**画出来的**节点
            edges: 0,
            depth: 0,
            ringHidden: 0                       // V11.48：环布局放不下、被隐藏的节点数（必须显示）
        });

        // 视图优化控制变量
        var edgeFocusMode = ref(false);         // 边聚焦模式（只高亮选中节点的边）
        var displayDepth = ref(0);              // 显示层数（0=全部，1=只显示第1层，以此类推）
        var fisheyeEnabled = ref(false);        // 鱼眼效果开关
        var edgeStyle = ref('bezier');          // 边样式：bezier(曲线)/haystack(快速线)/straight(直线)

        // 边样式选项
        var edgeStyleOptions = [
            { value: 'bezier', name: '🎨 曲线' },
            { value: 'straight', name: '📏 直线' },
            { value: 'haystack', name: '⚡ 快速线' }
        ];

        // 显示层数选项
        var displayDepthOptions = [
            { value: 0, name: '全部层' },
            { value: 1, name: '只看第1层' },
            { value: 2, name: '前2层' },
            { value: 3, name: '前3层' },
            { value: 4, name: '前4层' }
        ];

        // 节点简要信息框（单击节点时显示）
        var nodeInfoVisible = ref(false);       // 信息框是否可见
        var nodeInfoLoading = ref(false);       // 信息框加载中
        var nodeInfoData = reactive({            // 信息框数据
            word: '',
            phonetic: '',
            pos: '',
            definition: '',
            relationType: '',
            depth: 0,
            expanded: false
        });
        var nodeInfoPosition = reactive({        // 信息框位置
            x: 0,
            y: 0
        });

        // 关系类型筛选选项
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

        // ==================== 图谱内部变量（非响应式） ====================
        var cy = null;                          // Cytoscape实例
        var expandedNodeSet = new Set();       // 已展开的节点集合
        var nodeDepthMap = {};                  // 节点深度映射 {nodeId: depth}
        var currentCenterWord = '';             // 当前中心词
        var lastCollisionTime = 0;              // 上一次碰撞检测时间（用于限制频率）
        var draggingNode = null;                // 当前正在拖动的节点

        // ==================== AI聊天相关函数 ====================

        // 检查AI功能状态

        // 发送AI问题

        // 简单的Markdown格式化

        // 快捷AI问题（结合当前搜索的单词）

        // 清空AI聊天记录

        // ==================== AI音效（摩斯码+电流声） ====================
        var audioContext = null;
        var soundEnabled = ref(true);  // 音效开关

        // 初始化AudioContext（需要用户交互后才能创建）

        // 生成白噪声buffer

        // 播放摩斯码+电流声混合音效

        // 切换音效开关

        // 切换标签页（AI助手标签页播放音效）

        // 发送AI问题（带音效）

        // ==================== 语音输入（Web Speech API） ====================
        var isSearchRecording = ref(false);
        var isAIRecording = ref(false);
        var speechRecognition = null;

        // 初始化语音识别

        // 搜索框语音输入

        // AI聊天语音输入

        // ==================== 单词本+艾宾浩斯复习系统 ====================

        // 艾宾浩斯复习间隔（天）：第1次1天，第2次2天，第3次4天，第4次7天，第5次15天，第6次及以后30天

        // 学习阶段配置

        // 单词本响应式数据
        var vocabWords = ref({});
        // V11.26：默认值来自 constants.js 的 VOCAB_SETTINGS_DEFAULTS ——
        // vocab-module-v2 的 sanitizeVocabSettings 也要落回同一份默认值，两处各写一份必漂移。
        var vocabSettings = ref(Object.assign({}, VOCAB_SETTINGS_DEFAULTS));
        var vocabActiveTab = ref('today');  // today/review/all/curve
        // V11.10：词表（Deck）
        var vocabDecks = ref({});           // { [id]: {id,name,source,planDays,wordsPerDay,total,...} }
        var activeDeckId = ref('');         // '' = 全部
        var newDeckName = ref('');          // 导入时新建词表的名字
        var newDeckPlanDays = ref(30);      // 计划天数
        var createNewDeck = ref(true);      // 导入时是否新建词表
        // V11.14：学习报告
        var reportTab = ref('overview');   // overview / hard / forecast

        // V11.21：AI 学习建议 / 记忆提示 / 错词分析（T4 盘点 ⑤）
        var adviceOpen = ref(false);       // 建议卡片是否展开
        var adviceKind = ref('');          // 'study' 学习建议 | 'wrong' 错词分析
        var adviceLoading = ref(false);
        var adviceText = ref('');          // AI 返回的原始 markdown（模板再转 HTML）
        var adviceError = ref('');         // 失败原因（失败时 adviceText 必为空）
        var adviceScope = ref('');         // 本次统计范围，展示给用户
        var advicePrompt = ref('');        // 实际发给 AI 的数据，可展开自查
        var tipWord = ref('');             // 记忆提示当前针对的词（'' = 收起）
        var tipLoading = ref(false);
        var tipText = ref('');
        var tipError = ref('');

        // V11.22：每日学习计划（T4 盘点 ④）
        var planFormDailyNew = ref(30);    // 「每天新学几个新词」输入框
        var planMsg = ref('');             // 保存成功提示
        var planErr = ref('');             // 保存失败原因（失败时 planMsg 必为空）

        // V11.17：词族学习路径（family-module.js）
        var familyWord = ref('');             // 已查到词族的那个词
        var familyRoots = ref([]);            // 该词的词根（已过滤：必须是它字面上的子串）
        var familyMembers = ref([]);          // 同族词 {word,phonetic,meaning,shared,score}
        var familyLoading = ref(false);
        var familyError = ref('');
        var familyIndexReady = ref(null);     // true / false / null(还没问过后端)
        var familyIndexHint = ref('');        // 未就绪时的补救提示
        var familyIndexStats = ref({ stems: 0, pairs: 0 });   // 索引规模，用于说明数据量
        var familyPicked = ref({});           // { word: true } 勾选状态
        var familyPickedCount = ref(0);
        var familyAddMsg = ref('');
        var familyLimit = ref(20);            // 本次查询取多少个同族词（上限 100）
        // V11.28：词根/词缀判定 —— 词缀不许冒充词根（否则 happiness 的同族词会变成 business）
        var familyKind = ref('');             // root(同族) / affix(只剩词缀词根，已降级标注) / none
        var familyIgnored = ref([]);          // 被判掉、没拿来算词族的词根 [{stem,size,reason}]
        // V11.39：这一族两个词频信号各覆盖多少 + 排序规则的中文说明（文案由接口下发，前端不存映射表）
        var familySignals = ref(null);
        // V11.36：搭配网络（collocation-module.js）
        var collocations = ref({});           // 接口原样响应（含 left/right/stats）
        var collocLoading = ref(false);
        var collocError = ref('');
        var collocWord = ref('');             // 这份数据属于哪个词（防旧词数据串台）
        // V11.45：共现网络（collocation-module.js，与搭配同一张表、**不新建库**）
        // 它回答的是「搭配词之间谁跟谁抱团」，不是「跟谁一起出现」—— 两件事两个接口。
        var cooccurrence = ref({});           // 接口原样响应（含 nodes/edges/stats）
        var coocLoading = ref(false);
        var coocError = ref('');
        var coocWord = ref('');               // 这份数据属于哪个词（防旧词数据串台）
        // V11.37：ECDICT 补充信息（ecdict-module.js）
        var ecdict = ref({});                 // 接口原样响应
        var ecdictLoading = ref(false);
        var ecdictError = ref('');
        var ecdictWord = ref('');              // 这份数据属于哪个词（防旧词数据串台）
        // V11.40：词网义项（wordnet-module.js，Open English WordNet 2025）
        var wordnet = ref({});                // 接口原样响应
        var wordnetLoading = ref(false);
        var wordnetError = ref('');
        var wordnetWord = ref('');             // 这份数据属于哪个词（防旧词数据串台）
        // V11.41：美式读音（uspron-module.js，CMUdict）
        var usPron = ref({});                 // 接口原样响应（只含 IPA，不含 ARPAbet）
        var usPronLoading = ref(false);
        var usPronError = ref('');
        var usPronWord = ref('');              // 这份数据属于哪个词（防旧词数据串台）
        // V11.13：主动回忆测验
        var quizActive = ref(false);
        var quizMode = ref('choice');       // choice / spell
        var quizQuestions = ref([]);
        var quizIndex = ref(0);
        var quizInput = ref('');
        var quizPicked = ref(-1);
        var quizAnswered = ref(false);
        var quizLastCorrect = ref(false);
        var quizResults = ref([]);
        var quizFinished = ref(false);
        var quizStartedAt = ref(0);
        // V11.27：例句挖空（第三种题型，与 quiz 共用状态机，另加这几个）
        var clozeItems = ref([]);             // 本组可导出的挖空题（题面 parts 都在里面）
        var clozeLoading = ref(false);        // 正在取例句
        var clozeProgress = ref({ done: 0, total: 0 });
        var clozeSkipped = ref([]);           // 查到了但没有可用例句的词
        var clozeHintUsed = ref(false);       // 当前题是否已看提示
        var clozeMsg = ref('');               // 覆盖情况 / 失败原因（必须看得见）
        var clozeErr = ref(false);
        // V11.11：后端持久化（云同步）
        var syncUser = ref('');
        var syncPass = ref('');
        var syncStatus = ref('off');        // off / ok / syncing / error / offline
        var syncMessage = ref('');
        var syncLastAt = ref('');
        var syncPanelOpen = ref(false);
        var importText = ref('');
        var showImportPanel = ref(false);
        // V11.9：txt/ csv 文件导入
        var importFileName = ref('');
        var importFileInfo = ref('');
        var importFileError = ref('');
        var importDragOver = ref(false);
        // V11.27：导入被**拒绝**的理由（比如把 Anki 挖空卡当词表导）。
        // 与 importFileError 分开：那个是「还没导就先报错」，这个是「点了导入才被拦下」，
        // 而且必须在导入动作之后还能被看到 —— 否则用户只看到「成功导入 0 个单词」。
        var importBlockedReason = ref('');

        // 日期工具函数

        // 从localStorage加载单词本

        // 保存单词本到localStorage

        // 添加单词到单词本

        // 从单词本删除单词

        // 检查单词是否在单词本

        // 获取今日要学的新词（按添加日期排序，取前wordsPerDay个）

        // 获取今日要复习的单词

        // 标记单词已复习

        // 从文本批量导入单词（支持每行一个单词，或单词+释义用空格/制表符分隔）

        // 获取单词本统计

        // 切换学习阶段

        // 清空单词本

        // 初始化时加载单词本
        // V11.7：loadVocab 已搬进 vocab-module-v2.js，必须等下面「模块化整合」段
        // 创建完模块才能调用，因此该调用已下移到模块创建之后（见文件末尾）。

        // ==================== 工具函数 ====================

        // 安全获取嵌套字段（兼容写法，不用可选链）
        var getMergedField = function(fieldName) {
            if (!wordInfo.value) return null;
            if (!wordInfo.value.metadata) return null;
            if (!wordInfo.value.metadata.merged) return null;
            return wordInfo.value.metadata.merged[fieldName];
        };

        // 从对象中安全提取单词字符串（兼容字符串和对象）

        // 从对象中提取关系类型

        // 获取节点颜色

        // 获取节点边框颜色（用比背景色深一点的同色系颜色）

        // 获取边的颜色

        // 计算节点宽度（根据单词长度自动调整）

        // ==================== 计算属性 ====================

        // 词性列表
        var posList = computed(function() {
            var pos = getMergedField('pos_list');
            if (!Array.isArray(pos)) return [];
            var result = [];
            for (var i = 0; i < pos.length; i++) {
                var p = pos[i];
                if (!p) continue;
                var posText = '';
                if (typeof p === 'string') posText = p.trim();
                else if (typeof p === 'object') posText = (p.pos || p.partOfSpeech || p.type || '').trim();
                if (posText) result.push(posText);
            }
            return result;
        });

        // V11.63：词性的中文标签。**唯一来源是后端**（`merged.pos_labels` /
        // `entries[].pos_labels`），后端 pos_norm.pos_label() 是词性的唯一权威 ——
        // 前端不存第二份「英文码→中文」映射表（铁律 1），也不猜：查不到就原样显示那个码
        // （后端对没把握的值也是原样返回，所以 'encl' 出现是「宁可不译」，不是漏配）。
        var posZhMap = computed(function() {
            var map = {};
            var md = wordInfo.value && wordInfo.value.metadata;
            var entries = (md && Array.isArray(md.entries)) ? md.entries : [];
            var raw = getMergedField('pos_list');
            var labs = getMergedField('pos_labels');
            var i, j;
            for (i = 0; i < entries.length; i++) {
                var ps = (entries[i] && entries[i].pos) || [];
                var ls = (entries[i] && entries[i].pos_labels) || [];
                for (j = 0; j < ps.length; j++) {
                    if (ps[j] && ls[j] && !map[ps[j]]) map[ps[j]] = ls[j];
                }
            }
            if (Array.isArray(raw) && Array.isArray(labs)) {
                for (i = 0; i < raw.length; i++) {
                    if (raw[i] && labs[i] && !map[raw[i]]) map[raw[i]] = labs[i];
                }
            }
            return map;
        });

        function posZh(code) {
            var c = (code === null || code === undefined) ? '' : String(code).trim();
            if (!c) return '';
            return posZhMap.value[c] || c;
        }

        // 释义列表（统一格式化为 {pos, text}）
        var definitionsList = computed(function() {
            var defs = getMergedField('definitions');
            if (!Array.isArray(defs)) return [];
            var result = [];
            for (var i = 0; i < defs.length; i++) {
                var d = defs[i];
                if (!d) continue;
                var item = { pos: '', text: '' };
                if (typeof d === 'string') item.text = d.trim();
                else if (typeof d === 'object') {
                    item.pos = d.pos || d.partOfSpeech || d.type || '';
                    item.text = d.text || d.definition || d.gloss || d.meaning || d.def || '';
                    if (typeof item.text === 'string') item.text = item.text.trim();
                }
                if (item.text) result.push(item);
            }
            return result;
        });

        // ==================== V11.34 释义按「条目」拆分（多义 / 同形异义） ====================
        // 背景（实测，见 tests/measure_polysemy_gap.py）：
        // `words` 表一行 = 一个「词 + 词性 + 词源组」条目，不是「一个词」——
        // bank 13 行、set 13 行、run 9 行。后端按行序把它们拍平成**一个**列表，
        // 而这里过去只切前 5 条 → 26,097 个词超限，其中 **12,732 个的前 5 条
        // 全部来自第一个条目**，且它们正是 run / set / take / draw / break 这些高频词。
        // 现在把列表拆回条目：每组默认露 DEF_GROUP_ITEM_LIMIT 条、默认露
        // DEF_GROUP_LIMIT 组，其余一律**报数**（"还有 N 条 / 还有 N 组"）。
        // 数据库一条都没动，这是纯展示层。
        var DEF_FLAT_LIMIT = 5;         // 只有一组时的老口径（V11.3 的 5 条）
        var DEF_GROUP_LIMIT = 2;        // 多组时默认露几组
        var DEF_GROUP_ITEM_LIMIT = 2;   // 多组时每组默认露几条
        var definitionGroupsExpanded = ref(false);   // 是否展开全部组
        var expandedDefinitionGroups = ref([]);      // 单独展开的组 key

        // 同名词性的多组要能区分（名词①②③），否则三组「名词」长得一模一样
        var GROUP_ORDINALS = ['①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧', '⑨', '⑩',
                              '⑪', '⑫', '⑬', '⑭', '⑮', '⑯', '⑰', '⑱', '⑲', '⑳'];

        var definitionGroups = computed(function() {
            var defs = definitionsList.value;
            if (!defs.length) return [];
            var groups = [];
            var md = wordInfo.value && wordInfo.value.metadata;
            var entries = (md && Array.isArray(md.entries)) ? md.entries : [];
            var i, j, e, idxs, items, k;

            // ① 首选：后端给的逐条目视图（V11.34 起 /api/word/* 才有）。
            //    def_indices 是**归属分区**：每个释义只属于第一个收录它的条目，
            //    所以按组渲染不会把同一句释义印两遍（后端有守卫断言这一点）。
            for (i = 0; i < entries.length; i++) {
                e = entries[i];
                if (!e || !Array.isArray(e.def_indices)) continue;
                idxs = e.def_indices;
                items = [];
                for (j = 0; j < idxs.length; j++) {
                    k = idxs[j];
                    if (!defs[k]) continue;
                    items.push({ index: k, pos: defs[k].pos, text: defs[k].text });
                }
                if (!items.length) continue;
                groups.push({
                    key: 'e' + i,
                    label: (e.pos_labels && e.pos_labels.length)
                        ? e.pos_labels.join(' / ')
                        : ((e.pos && e.pos.length) ? e.pos.join(' / ') : (e.source || '释义')),
                    rank: typeof e.pos_rank === 'number' ? e.pos_rank : 999,
                    seq: groups.length,
                    items: items
                });
            }

            // ② 兜底：后端还是老版本（响应里没有 entries）→ 按释义项自带的 pos 分组。
            //    这一路也能拆开多词性的词，但同一词性的多个词源组会并成一组
            //    （没有行信息，分不开）。**不许静默当成一组蒙混过去**。
            if (!groups.length) {
                var byPos = {}, order = [];
                for (i = 0; i < defs.length; i++) {
                    var p = (defs[i].pos || '').trim();
                    if (!byPos[p]) {
                        byPos[p] = { key: 'p' + order.length, label: p || '释义',
                                     rank: 0, seq: order.length, items: [] };
                        order.push(byPos[p]);
                    }
                    byPos[p].items.push({ index: i, pos: defs[i].pos, text: defs[i].text });
                }
                groups = order;
            }

            // 排序：词性优先级 → 条数多的在前 → 原始行序（第三项保证稳定）
            groups.sort(function(a, b) {
                if (a.rank !== b.rank) return a.rank - b.rank;
                if (a.items.length !== b.items.length) return b.items.length - a.items.length;
                return a.seq - b.seq;
            });

            // 同名组补序号（只在真出现重名时补，单组词因此完全不受影响）
            var seen = {}, counter = {};
            for (i = 0; i < groups.length; i++) {
                var lab0 = groups[i].label;
                seen[lab0] = (seen[lab0] || 0) + 1;
            }
            for (i = 0; i < groups.length; i++) {
                var base = groups[i].label;
                if ((seen[base] || 0) < 2) continue;
                counter[base] = (counter[base] || 0) + 1;
                var n = counter[base];
                groups[i].label = base + (GROUP_ORDINALS[n - 1] || ('(' + n + ')'));
            }
            return groups;
        });

        // 只有一个组时界面保持 V11.3 的扁平样子（不加组标题）
        var hasMultipleDefinitionGroups = computed(function() {
            return definitionGroups.value.length > 1;
        });

        // 当前可见的分组（每组带 items / total / hidden / expanded）
        var visibleDefinitionGroups = computed(function() {
            var gs = definitionGroups.value;
            var out = [];
            if (!gs.length) return out;
            var single = gs.length === 1;
            var allExpanded = definitionGroupsExpanded.value;
            // 展开全部时组数上限失效（否则点「展开」永远只能看到前 2 组）
            var groupLimit = allExpanded ? gs.length : (single ? 1 : DEF_GROUP_LIMIT);
            var itemLimit = single ? DEF_FLAT_LIMIT : DEF_GROUP_ITEM_LIMIT;
            var expandedKeys = expandedDefinitionGroups.value || [];
            for (var i = 0; i < gs.length && i < groupLimit; i++) {
                var g = gs[i];
                var expanded = !!allExpanded || expandedKeys.indexOf(g.key) !== -1;
                var lim = expanded ? g.items.length : Math.min(itemLimit, g.items.length);
                out.push({
                    key: g.key,
                    label: g.label,
                    items: g.items.slice(0, lim),
                    total: g.items.length,
                    hidden: g.items.length - lim,
                    expanded: expanded,
                    // 展开后还有没有「收起」必要（只有真超出过默认条数才给按钮）
                    collapsible: expanded && g.items.length > itemLimit
                });
            }
            return out;
        });

        // 还没露出来的组数 / 释义条数 —— 一律报数，不许静默丢
        var hiddenDefinitionGroupsCount = computed(function() {
            var gs = definitionGroups.value;
            if (gs.length <= 1 || definitionGroupsExpanded.value) return 0;
            return Math.max(0, gs.length - DEF_GROUP_LIMIT);
        });

        var hiddenDefinitionGroupsSenses = computed(function() {
            var gs = definitionGroups.value;
            if (gs.length <= 1 || definitionGroupsExpanded.value) return 0;
            var n = 0;
            for (var i = DEF_GROUP_LIMIT; i < gs.length; i++) n += gs[i].items.length;
            return n;
        });

        // 当前可见释义的**原始下标**（翻译按这个来，不再是「前 5 个」）
        var visibleDefinitionIndices = computed(function() {
            var out = [];
            var gs = visibleDefinitionGroups.value;
            for (var i = 0; i < gs.length; i++) {
                for (var j = 0; j < gs[i].items.length; j++) out.push(gs[i].items[j].index);
            }
            return out;
        });

        // 例句列表
        var examplesList = computed(function() {
            var examples = getMergedField('examples');
            if (!Array.isArray(examples)) return [];
            var result = [];
            for (var i = 0; i < examples.length; i++) {
                var e = examples[i];
                if (!e) continue;
                var text = '';
                if (typeof e === 'string') text = e.trim();
                else if (typeof e === 'object') text = (e.text || e.sentence || e.example || '').trim();
                if (text) result.push(text);
            }
            return result;
        });

        // ==================== V11.3 例句默认折叠 ====================
        // 例句是否展开（默认 false → 只显示前 EXAMPLES_PREVIEW_COUNT 条）
        var examplesExpanded = ref(false);

        // V11.3：默认折叠时预览的例句条数
        var EXAMPLES_PREVIEW_COUNT = 2;

        // 当前应显示的例句（折叠时只取前 2 条）
        var visibleExamples = computed(function() {
            var list = examplesList.value;
            if (examplesExpanded.value) return list;
            return list.slice(0, EXAMPLES_PREVIEW_COUNT);
        });

        // 折叠时被隐藏的例句条数（用于「还有 N 条例句...」）
        var hiddenExamplesCount = computed(function() {
            var n = examplesList.value.length - EXAMPLES_PREVIEW_COUNT;
            return n > 0 ? n : 0;
        });

        // 音标显示
        var phoneticDisplay = computed(function() {
            var pron = getMergedField('pronunciation');
            if (!Array.isArray(pron) || pron.length === 0) return '';
            var first = pron[0];
            if (typeof first === 'string') return first.trim();
            if (typeof first === 'object' && first) {
                return first.text || first.ipa || first.value || first.pronunciation || '';
            }
            return '';
        });

        // 词源文本
        var etymologyText = computed(function() {
            var text = getMergedField('etymology_text');
            return text || '';
        });

        // ==================== 关系筛选（数据源 / 分类槽 / 标签）====================

        // 从单条关系里收集可筛选的标签（tags / pos / 词素类型 / 语言 / 来源）
        var collectRelationTags = function(item, source) {
            var tags = [];
            var push = function(v) {
                if (v === null || v === undefined || v === '') return;
                if (Array.isArray(v)) {
                    for (var i = 0; i < v.length; i++) push(v[i]);
                    return;
                }
                v = String(v);
                if (tags.indexOf(v) === -1) tags.push(v);
            };

            var extra = (item && item.extra) || {};
            push(extra.tags);
            push(extra.pos);
            push(extra.morpheme_type);
            push(extra.language);
            push(extra.related_language);
            push(extra.schema);

            var refs = (item && item.refs) || [];
            for (var i = 0; i < refs.length; i++) {
                if (refs[i] && typeof refs[i] === 'object') push(refs[i].tags);
            }

            // 多源共同命中的关系，把每个源也当作可筛选标签
            var sources = (item && item.sources) || [];
            for (var j = 0; j < sources.length; j++) push(sources[j]);

            return tags;
        };

        // V11.33：反义里有一类「结构上不是词形」的条目（Wiki 模板/义项注解泄漏，
        // 如 `absolute -> antonym(s) of “independent of references`）。它们不展示，
        // 但**不许静默消失** —— 隐藏了多少条由 hiddenRelationCount 报给界面。
        // 名单只有一份，在 constants.js 的 HIDDEN_RELATION_SUB_CATEGORIES。
        var isHiddenRelationSub = function(sub) {
            return HIDDEN_RELATION_SUB_CATEGORIES.indexOf(sub) !== -1;
        };

        // 扁平关系项：每条关系带 数据源 / 分类槽 / 标签（各源独立，不合并）
        var relationItems = computed(function() {
            var info = wordInfo.value;
            if (!info) return [];
            var items = [];

            var bySource = info.relations_by_source;
            if (bySource && typeof bySource === 'object') {
                var sources = Object.keys(bySource);
                for (var i = 0; i < sources.length; i++) {
                    var src = sources[i];
                    var cats = bySource[src] || {};
                    var catKeys = Object.keys(cats);
                    for (var a = 0; a < catKeys.length; a++) {
                        var cat = catKeys[a];
                        var subs = cats[cat] || {};
                        var subKeys = Object.keys(subs);
                        for (var b = 0; b < subKeys.length; b++) {
                            var sub = subKeys[b];
                            var dets = subs[sub] || {};
                            var detKeys = Object.keys(dets);
                            for (var c = 0; c < detKeys.length; c++) {
                                var det = detKeys[c];
                                var arr = dets[det] || [];
                                for (var d = 0; d < arr.length; d++) {
                                    var it = arr[d] || {};
                                    if (!it.target) continue;
                                    items.push({
                                        target: it.target,
                                        relation_type: it.relation_type,
                                        source: src,
                                        sub_category: sub,
                                        hidden: isHiddenRelationSub(sub),
                                        detail_category: det,
                                        slot: src + ' / ' + cat + ' / ' + sub + ' / ' + det,
                                        tags: collectRelationTags(it, src)
                                    });
                                }
                            }
                        }
                    }
                }
            }

            // 兜底：接口无分类槽数据时退回 relations_flat
            if (!items.length && info.relations_flat) {
                var flat = info.relations_flat;
                var types = Object.keys(flat);
                for (var t = 0; t < types.length; t++) {
                    var arr2 = flat[types[t]];
                    if (!Array.isArray(arr2)) continue;
                    for (var k = 0; k < arr2.length; k++) {
                        var it2 = arr2[k];
                        var target = (typeof it2 === 'string') ? it2 : (it2 && it2.target);
                        if (!target) continue;
                        var srcList = (it2 && it2.sources) || [];
                        items.push({
                            target: target,
                            relation_type: types[t],
                            source: srcList.length ? srcList.join(' + ') : '未知数据源',
                            sub_category: '未分类',
                            hidden: false,
                            detail_category: '未分类',
                            slot: '未分类',
                            tags: collectRelationTags(it2 || {}, '未知数据源')
                        });
                    }
                }
            }

            return items;
        });

        // 可选筛选项：数据源
        var sourceOptions = computed(function() {
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                if (!seen[items[i].source]) {
                    seen[items[i].source] = 1;
                    out.push(items[i].source);
                }
            }
            return out.sort();
        });

        // V11.1：固定的五个数据源（侧栏永远显示这五个，源无关系时显示 0）
        var allSources = ['kaikki', 'wordnet', 'etymology_db', 'unimorph', 'morpholex'];

        // 可选筛选项：分类槽
        var slotOptions = computed(function() {
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                var s = items[i].slot;
                if (!seen[s]) {
                    seen[s] = 1;
                    out.push({ slot: s, detail: items[i].detail_category, source: items[i].source });
                }
            }
            return out;
        });

        // V11.1：侧栏用的分类槽（与数据源过滤组合：只显示当前选中数据源下的分类槽）
        var sidebarSlotOptions = computed(function() {
            var sel = sourceFilter.value;
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                if (sel.length && sel.indexOf(items[i].source) === -1) continue;
                var s = items[i].slot;
                if (!seen[s]) {
                    seen[s] = 1;
                    out.push({ slot: s, detail: items[i].detail_category, source: items[i].source });
                }
            }
            return out;
        });

        // 可选筛选项：标签
        var tagOptions = computed(function() {
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                var tags = items[i].tags;
                for (var j = 0; j < tags.length; j++) {
                    if (!seen[tags[j]]) {
                        seen[tags[j]] = 1;
                        out.push(tags[j]);
                    }
                }
            }
            return out.sort().slice(0, 80);
        });

        // 过滤后的关系项（多选条件之间是 AND，同组内是 OR）
        var filteredRelationItems = computed(function() {
            var items = relationItems.value;
            var srcSel = sourceFilter.value;
            var slotSel = slotFilter.value;
            var tagSel = tagFilter.value;

            // V11.33：这里**不再**写「没有任何筛选就直接 return items」的捷径。
            // 那条路会绕过下面所有过滤条件（包括 hidden），是埋着的坑 ——
            // 只要以后再加一个过滤维度，很容易只顾循环、漏了捷径。
            var out = [];
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                if (it.hidden) continue;
                if (srcSel.length && srcSel.indexOf(it.source) === -1) continue;
                if (slotSel.length && slotSel.indexOf(it.slot) === -1) continue;
                if (tagSel.length) {
                    var hit = false;
                    for (var j = 0; j < tagSel.length; j++) {
                        if (it.tags.indexOf(tagSel[j]) !== -1) { hit = true; break; }
                    }
                    if (!hit) continue;
                }
                out.push(it);
            }
            return out;
        });

        // 已选筛选条件数
        var activeRelationFilterCount = computed(function() {
            return sourceFilter.value.length + slotFilter.value.length + tagFilter.value.length;
        });

        // 关系词按类型分组（统计数量，受筛选影响）
        var relationsByType = computed(function() {
            var items = filteredRelationItems.value;
            var result = {};
            for (var i = 0; i < items.length; i++) {
                var type = items[i].relation_type;
                result[type] = (result[type] || 0) + 1;
            }
            return result;
        });

        // 按数据源分组的展示视图：source -> 分类槽 -> [关系词]
        var relationsBySourceView = computed(function() {
            var items = filteredRelationItems.value;
            var out = {};
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                if (!out[it.source]) out[it.source] = {};
                var slots = out[it.source];
                if (!slots[it.slot]) slots[it.slot] = [];
                if (slots[it.slot].indexOf(it.target) === -1) {
                    slots[it.slot].push(it.target);
                }
            }
            return out;
        });

        // V11.2 按大类折叠视图：category(大类) -> sub(子类) -> items[]
        // 默认只显示大类，点击展开看子类和细节
        var relationsByCategory = computed(function() {
            var items = filteredRelationItems.value;
            var tree = {};
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                // slot 形如 "source / 大类 / 子类 / detail"，逐段拆分兜底
                var parts = (it.slot || '').split(' / ');
                var cat = parts[1] || '未分类';
                var sub = parts[2] || '未细分';
                if (!tree[cat]) tree[cat] = { _count: 0, _sub: {} };
                if (!tree[cat]._sub[sub]) tree[cat]._sub[sub] = { _count: 0, _items: [] };
                var arr = tree[cat]._sub[sub]._items;
                var exists = false;
                for (var j = 0; j < arr.length; j++) {
                    if (arr[j].target === it.target) { exists = true; break; }
                }
                if (!exists) {
                    arr.push(it);
                    tree[cat]._sub[sub]._count++;
                    tree[cat]._count++;
                }
            }
            return tree;
        });

        // V11.2：按大类/子类展开状态（默认全部折叠）
        var expandedCategories = ref({});

        // V11.2：切换大类折叠
        var toggleCategory = function(cat) {
            var cur = expandedCategories.value;
            cur[cat] = !cur[cat];
        };

        // V11.2：切换子类折叠（key 形如 "cat::sub"）
        var toggleSubCategory = function(cat, sub) {
            var key = cat + '::' + sub;
            expandedCategories.value[key] = !expandedCategories.value[key];
        };

        // 关系词总数
        var relationsCount = computed(function() {
            var total = 0;
            var counts = relationsByType.value;
            var keys = Object.keys(counts);
            for (var i = 0; i < keys.length; i++) {
                total += counts[keys[i]];
            }
            return total;
        });

        // V11.33：被隐藏的无效条目数（反义里那些模板/注解泄漏）。
        // 界面上要显示这个数 —— 「结果变少了」必须说清楚少了什么、为什么。
        var hiddenRelationCount = computed(function() {
            var items = relationItems.value;
            var n = 0;
            for (var i = 0; i < items.length; i++) {
                if (items[i].hidden) n++;
            }
            return n;
        });

        // V11.24：是否已在单词本（详情页「📒 加入单词本」按钮的状态）
        // 数据源只有一个 —— 单词本。旧版这份 computed 读的是另一份收藏列表，口径不一致。
        var inVocabBook = computed(function() {
            var w = wordInfo.value && wordInfo.value.word;
            return !!(w && isInVocabBook(w));
        });
        // V11.24：标签页角标 = 单词本词数（旧版角标数的是那份旧收藏列表，
        // 于是出现「角标变了但标签页里的单词本没变」这种自相矛盾）
        var vocabBookCount = computed(function() {
            return Object.keys(vocabWords.value || {}).length;
        });

        // ==================== 方法 ====================

        // 获取某类型的关系词列表（提取纯单词字符串，受筛选条件影响）
        var getRelationWords = function(type) {
            if (!wordInfo.value) return [];
            var items = filteredRelationItems.value;
            var result = [];
            for (var i = 0; i < items.length; i++) {
                if (items[i].relation_type !== type) continue;
                var w = items[i].target;
                if (w && result.indexOf(w) === -1) result.push(w);
            }
            // 兜底：接口无分类槽数据且筛选未启用时，退回 relations_flat
            if (!result.length && !activeRelationFilterCount.value && wordInfo.value.relations_flat) {
                var words = wordInfo.value.relations_flat[type];
                if (Array.isArray(words)) {
                    for (var j = 0; j < words.length; j++) {
                        var w2 = extractWord(words[j]);
                        if (w2 && result.indexOf(w2) === -1) result.push(w2);
                    }
                }
            }
            return result;
        };

        // 取某类型下带来源信息的关系项（供列表项显示数据源标签 / 提示）
        var getRelationItems = function(type) {
            var items = filteredRelationItems.value;
            var result = [];
            for (var i = 0; i < items.length; i++) {
                if (items[i].relation_type === type) result.push(items[i]);
            }
            return result;
        };

        // ---------------- V11.47 关系列表的分页与「还剩多少」 ----------------
        // 判据只有一处：`总数 - limitOf(key)`。模板里**不许**再出现 `.slice(0, 数字)`。
        // ⚠️ 三个视图都会截断（按大类 / 按类型 / 按数据源），所以 key 必须区分视图：
        //    按类型用 `type`、按大类用 `cat::sub`、按数据源用 `src::slot`。
        //    只修一个视图 = 换个视图照样静默少一截（V11.47 第一版就漏了另外两个）。
        var relationLimitOf = function(key) {
            return relationLimit[key] || RELATION_PAGE;
        };
        var relationHiddenCount = function(key, total) {
            var n = (typeof total === 'number') ? total : getRelationItems(key).length;
            var hidden = n - relationLimitOf(key);
            return hidden > 0 ? hidden : 0;
        };
        var expandRelationType = function(key, total) {
            relationLimit[key] = (typeof total === 'number') ? total : getRelationItems(key).length;
        };
        // 换词时把「已展开」的状态清掉：上一个词展开了 417 条派生词，
        // 下一个词不该一进来就是全展开（计数会跳，看起来像出了别的事）
        var resetRelationLimits = function() {
            var keys = Object.keys(relationLimit);
            for (var i = 0; i < keys.length; i++) delete relationLimit[keys[i]];
        };

        // 关系类型名称转换
        var relationTypeName = function(type) {
            var names = {
                center: '中心词',   // V11.103：中心词（此前缺这个 key，信息框/悬停会显示英文 center）
                derivation: '派生词',
                synonym: '同义词',
                antonym: '反义词',
                etymology: '词源关系',
                hypernym: '上位词',
                hyponym: '下位词',
                inflection: '屈折变化',
                part: '部分词',
                morph: '形态音位',
                related: '相关词',
                root: '词根',
                prefix: '前缀',
                suffix: '后缀',
                morpheme: '词素',
                affix: '词缀',
                // —— V11.32：库里**真实存在**的关系类型名。此前这些 key 缺失，
                // 关系面板「按类型」分组与图谱悬停提示会直接把英文原名显示出来。
                // 注意 `etymology_relation` / `morphophonology` / `meronym` 与上面的
                // `etymology` / `morph` / `part` **不是同一个东西**：后者是前端自造的
                // （`part` = 短语拆分出的成分），所以这里只新增、不改上面那些。
                etymology_relation: '词源关系',
                morphophonology: '形态音位',
                meronym: '组成部分',
                holonym: '整体词',
                coordinate: '并列词',
                entailment: '蕴涵词',
                cause: '致使词',
                verb_group: '动词组',
                similar_to: '相似词',
                also_see: '参见词',
                attribute: '属性值',
                domain_topic: '主题域',
                domain_region: '地域域',
                domain_usage: '用法域',
                phrase_part: '短语成分'
            };
            return names[type] || type;
        };

        // 获取关系类型对应的节点颜色
        var getRelationColor = function(type) {
            // V11.105：与画布同源 —— 走 5 组色（typeGroup + NODE_GROUP_COLORS），
            // 不再用旧的逐类 NODE_COLORS（否则侧栏「下位词」是紫、画布上是语义组蓝）。
            if (typeof NODE_GROUP_COLORS !== 'undefined' && typeof typeGroup === 'function') {
                var g = NODE_GROUP_COLORS[typeGroup(type)];
                if (g) return g;
            }
            return NODE_COLORS[type] || NODE_COLORS.default;
        };

        // V11.104（B 方案）：多选面板按**5 个语义组**分组展示「图上真实出现的类型」。
        // 组顺序 / 组名 / 组色与画布（V11.99 的 typeGroup + NODE_GROUP_COLORS）同源 ——
        // 面板与画布不再各说各话（之前面板用旧的逐类色，同义词蓝、下位词紫，画布却是语义组蓝）。
        var RELATION_GROUP_ORDER = ['etymology', 'morphology', 'semantic', 'related'];
        var RELATION_GROUP_LABELS = {
            etymology: '词源链', morphology: '构词', semantic: '语义', related: '其他 / 短语成分'
        };
        var relationGroupOptions = computed(function() {
            var byGroup = {};
            var list = graphRelationTypes.value || [];
            for (var i = 0; i < list.length; i++) {
                var t = list[i];
                var g = typeGroup(t);
                if (RELATION_GROUP_ORDER.indexOf(g) === -1) g = 'related';
                (byGroup[g] = byGroup[g] || []).push({ value: t, name: relationTypeName(t) });
            }
            var out = [];
            for (var k = 0; k < RELATION_GROUP_ORDER.length; k++) {
                var key = RELATION_GROUP_ORDER[k];
                var types = byGroup[key];
                if (!types || !types.length) continue;
                types.sort(function(a, b) { return String(a.name).localeCompare(String(b.name)); });
                out.push({
                    key: key,
                    label: RELATION_GROUP_LABELS[key],
                    color: (typeof NODE_GROUP_COLORS !== 'undefined' && NODE_GROUP_COLORS[key]) || '#888780',
                    types: types
                });
            }
            return out;
        });

        // 切换关系类型展开
        var toggleRelationType = function(type) {
            expandedRelations[type] = !expandedRelations[type];
        };

        // 切换筛选面板显示
        var toggleRelationTagPanel = function() {
            showRelationTagFilter.value = !showRelationTagFilter.value;
        };

        // 切换关系视图（按大类 / 按类型 / 按数据源）
        var toggleRelationViewMode = function() {
            var cur = relationsViewMode.value;
            relationsViewMode.value = (cur === 'category') ? 'type'
                                    : (cur === 'type') ? 'source' : 'category';
        };

        // 当前视图模式的按钮标签
        var viewModeLabel = computed(function() {
            var m = relationsViewMode.value;
            if (m === 'category') return '📂 按大类';
            if (m === 'type') return '🗂 按类型';
            if (m === 'source') return '📚 按数据源';
            return m;
        });

        // 通用：在筛选数组里增删一项
        var toggleFilterValue = function(filterRef, value) {
            var arr = filterRef.value.slice();
            var idx = arr.indexOf(value);
            if (idx === -1) arr.push(value);
            else arr.splice(idx, 1);
            filterRef.value = arr;
        };

        var toggleSourceFilter = function(source) { toggleFilterValue(sourceFilter, source); };
        var toggleSlotFilter = function(slot) { toggleFilterValue(slotFilter, slot); };
        var toggleTagFilter = function(tag) { toggleFilterValue(tagFilter, tag); };

        // 清空全部关系筛选
        var clearRelationFilters = function() {
            sourceFilter.value = [];
            slotFilter.value = [];
            tagFilter.value = [];
        };

        // 是否命中某筛选条件（给模板做高亮）
        var isRelationSourceActive = function(source) { return sourceFilter.value.indexOf(source) !== -1; };
        var isRelationSlotActive = function(slot) { return slotFilter.value.indexOf(slot) !== -1; };
        var isRelationTagActive = function(tag) { return tagFilter.value.indexOf(tag) !== -1; };

        // 某数据源的关系数（按数据源视图标题显示）
        var getSourceRelationCount = function(source) {
            var items = filteredRelationItems.value;
            var n = 0;
            for (var i = 0; i < items.length; i++) {
                if (items[i].source === source) n++;
            }
            return n;
        };

        // 搜索单词
        var handleSearch = function() {
            var word = searchWord.value.trim();
            if (!word) {
                error.value = '请输入要查询的单词';
                return;
            }
            loading.value = true;
            error.value = '';

            WordAPI.getWordInfo(word)
                .then(function(data) {
                    wordInfo.value = data;
                    // V11.3：换词后重置双语缓存与例句折叠
                    resetDetailTranslation();
                    // V11.63：换词后的翻译策略（只有「总是」自动翻）—— 抽成
                    // applyTranslateModeOnWordLoad() 是为了能被无头验证直接调用：
                    // handleSearch 后面还牵着图谱渲染，整条链在无头里跑不全。
                    applyTranslateModeOnWordLoad();
                    // 换词后清空关系筛选（筛选条件跟着上一个词走没有意义）
                    clearRelationFilters();
                    // V11.47：同时复位「已展开」的分页状态（见 resetRelationLimits 的说明）
                    resetRelationLimits();
                    // V11.111：换词 = 新的一轮，径向的「换中心历史」也跟着清掉
                    // （不清的话「返回」会把你带回上一个搜索词，看起来像搜索没生效）
                    if (resetRadialHistory) resetRadialHistory();
                    // 添加到搜索历史
                    addToHistory(word);
                    // 渲染知识图谱
                    renderGraph(word, data);
                    // V11.36：搭配是「这个词怎么用」，跟词一起取（独立小库，单表单词查询）
                    if (ctx.loadCollocations) ctx.loadCollocations(word);
                    // V11.45：共现网络（同一张搭配表，查询时算派生视图；与搭配是两件事）
                    if (ctx.loadCooccurrence) ctx.loadCooccurrence(word);
                    // V11.37：ECDICT 补充信息（音标 / 屈折 / 中文离线兜底 / 考试标签）
                    if (ctx.loadEcdict) ctx.loadEcdict(word);
                    // V11.40：词网义项（义项级反义 / 同义词集合 / 例句 / 领域）
                    if (ctx.loadWordnet) ctx.loadWordnet(word);
                    // V11.41：美式读音（CMUdict；与 ECDICT 的英式音标并列显示）
                    if (ctx.loadUsPron) ctx.loadUsPron(word);
                })
                .catch(function(err) {
                    error.value = '查询失败：' + err.message;
                    wordInfo.value = null;
                })
                .finally(function() {
                    loading.value = false;
                });
        };

        // 快捷搜索
        var quickSearch = function(word) {
            searchWord.value = word;
            handleSearch();
        };

        // 添加到搜索历史
        var addToHistory = function(word) {
            var idx = searchHistory.value.indexOf(word);
            if (idx > -1) searchHistory.value.splice(idx, 1);
            searchHistory.value.unshift(word);
            if (searchHistory.value.length > 50) searchHistory.value.pop();
            // V11.26：走 writeStoreJson —— 裸 setItem 在隐私模式 / 配额满时会把
            // 「点一下搜索」变成抛异常。
            // 这里**只 console.warn、不上横幅**：搜索历史是「缓存」（丢了只是少几条建议），
            // 不是用户攒的数据。单词本 / 学习设置才是用户资产，那边写失败必须上横幅。
            writeStoreJson('vue_demo_history', searchHistory.value);
        };

        // 清空搜索历史
        var clearHistory = function() {
            searchHistory.value = [];
            try { localStorage.removeItem('vue_demo_history'); } catch (e) {}
        };

        // V11.24：详情页的「📒 加入单词本」直接绑 toggleVocabBook（定义见下方），
        // 这里不再需要一套独立的收藏增删（原 addToVocab / removeFromVocab / clearVocab 已删）。

        // 发音
        var speakWord = function() {
            if (!wordInfo.value) return;
            if (!('speechSynthesis' in window)) {
                error.value = '当前浏览器不支持语音合成';
                return;
            }
            try {
                var utterance = new SpeechSynthesisUtterance(wordInfo.value.word);
                utterance.lang = 'en-US';
                utterance.rate = 0.9;
                window.speechSynthesis.speak(utterance);
            } catch (e) {
                error.value = '发音失败：' + e.message;
            }
        };

        // 复制单词（兼容写法）

        var copyWord = function() {
            if (!wordInfo.value) return;
            var word = wordInfo.value.word;
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(word)
                    .then(function() { alert('已复制：' + word); })
                    .catch(function() { fallbackCopy(word); alert('已复制：' + word); });
            } else {
                fallbackCopy(word);
                alert('已复制：' + word);
            }
        };

        // ==================== 图谱相关方法 ====================

        // 初始化Cytoscape图谱

        // 显示节点简要信息框（单击节点时调用）

        // 隐藏节点简要信息框

        // 在左侧面板查看节点详情（信息框里的按钮调用）

        // 渲染图谱（搜索单词时调用）

        // 添加节点到图谱

        // 添加边到图谱

        // 展开节点（探索式）

        // 运行布局

        // 增量布局（新节点展开时，保持旧节点位置不动）

        // 轻量级碰撞检测（用于增量布局后，只处理新节点附近的重叠）

        // 完整碰撞检测（用于展开新节点后、拖动结束后，做更充分的碰撞）

        // 实时碰撞检测（拖动节点时调用，只检测被拖动节点与其他节点的碰撞）

        // 更新边的高亮状态（边聚焦模式：选中节点的边高亮，其他边淡化）

        // 切换边聚焦模式

        // 更新显示层数（超过层数的节点半透明）

        // 设置显示层数

        // 更新边样式（曲线/直线/快速线）

        // 设置边样式

        // 鱼眼效果：鼠标附近的节点放大，远处缩小
        var fisheyeMousePos = null;

        // 切换鱼眼效果

        // 更新图谱统计

        // 放大

        // 缩小

        // 适应窗口

        // 重置图谱

        // 切换全图模式（加多重保护，防止卡死）

        // 切换物理碰撞

        // 执行一次碰撞检测（增强版：更多迭代、更大斥力、连锁碰撞）

        // 按关系类型筛选（显示/隐藏节点和边）

        // 判断某个关系类型是否被选中（多选）

        // 切换某个关系类型的选中状态（多选）

        // 全选所有关系类型

        // 全不选（清空筛选）

        // 应用多选关系类型筛选

        // 在图谱中展开当前单词（按钮触发）

        // ==================== 生命周期 ====================
        onMounted(function() {
            // 检查AI功能状态
            checkAIStatus();
            // V11.81：门禁数据只拉一次。失败就保持 null（= 不限制），
            // 不能让「读不到系统信息」变成「本地模型被禁用」。
            SysInfoAPI.get().then(function(info) {
                if (info && info.mem) aiSettings.sys = info.mem;
            }).catch(function() { /* 静默：门禁是加法，不是前置条件 */ });
            // V11.81：问一次「要不要弹免责声明」。后端说要弹、或者根本读不到，
            // 都会把遮罩压上来（fail-closed：条款必须先看见）。
            if (ctx.loadConsent) ctx.loadConsent();
            // V11.22：把「每日计划」的输入框初始化成当前词表的真实值
            // （默认值 30 只是占位，读了 localStorage 才知道当前词表每天几个）
            if (ctx.syncPlanForm) ctx.syncPlanForm();
            // 延迟初始化图谱，确保DOM已渲染
            setTimeout(function() {
                initGraph();
            }, 100);
        });

        // ==================== 单词详情双语翻译（V11.63：三态 + 请求闸门） ====================
        // V11.3 是「默认全自动双语」，但那时 `showBilingual` 只是个**显示开关**：
        // 换词时 translateDetailContent() 是**无条件**调用的（见 handleSearch），
        // 把它关掉只是把中文藏起来，请求照发 —— 实测每换一次词 7 条
        // （4 条可见释义 + 2 条例句 + 1 条词源；`happy`/`bank`/`time`/`dictionary` 都是 7）。
        // V11.63 把「显示」与「请求」拆成两件事：
        //   · translateMode = 'off' | 'ondemand'（默认）| 'always'，落 localStorage；
        //   · **只有 'always'** 才会在换词时自动请求；
        //   · 'ondemand' 点「翻译本词」才请求 —— 这是翻译记忆（TM）唯一的数据来源；
        //   · 'off' 不请求也不显示，但那个按钮点一下就能切回 'ondemand' 并立刻翻译
        //     （能力常驻，见 docs/TRANSLATION_PLAN.md §5 判据 1/2/3）。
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

        var translateMode = ref(loadTranslateMode());
        var zhRequestedForWord = ref(false);   // 按需：本词是否已经点过「翻译本词」
        var alwaysHidden = ref(false);         // 总是：本词是否临时收起中文（不改变模式）
        var isDetailTranslating = ref(false);
        var translatedDefs = ref({});

        // 「中文栏要不要显示」= 纯派生量，不再是可随手赋值的 ref。
        // off 一律不显示；always 默认显示（可临时收起）；ondemand 点过才显示。
        var showBilingual = computed(function() {
            var m = translateMode.value;
            if (m === 'off') return false;
            if (m === 'always') return !alwaysHidden.value;
            return zhRequestedForWord.value;
        });
        // V11.34：正在翻译中的释义下标（"翻译中…"只在该显示的时候显示）
        var pendingDefs = ref({});
        var translatedExamples = ref({});
        var translatedEtymology = ref('');

        // V11.34：不再有「前 N 条释义才翻译」的上限 —— 翻哪几条由
        // visibleDefinitionIndices 决定（展开分组后要能补翻新露出来的那些）
        // V11.3：展开例句后最多翻译多少条（避免一次打太多 /api/translate）
        var EX_TRANSLATE_LIMIT = 20;

        // V11.19：翻译失败要「说出来」，并且点一下能只重试失败的那些。
        // 背景：后端翻译失败（Ollama 冷启动超时）时，旧实现会把英文原文当
        // 译文返回、HTTP 还是 200，于是英文被渲染进中文栏 —— 用户看到的现象
        // 就是「英文翻译不出中文」。后端 V11.19 改成失败返回 503，
        // 这里把失败显式标出来（红字 + 可点重试），不再让英文冒充中文。
        var TRANSLATION_FAIL_TEXT = '翻译失败，点击重试';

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
        // 旧版在 handleSearch 里无条件调 translateDetailContent()，所以「关掉双语」
        // 只是不显示，请求照发（每次换词 7 条）。现在只有 always 会自动翻。
        function applyTranslateModeOnWordLoad() {
            if (translateMode.value === 'always') translateDetailContent();
        }

        var translateButtonLabel = computed(function() {
            var m = translateMode.value;
            if (m === 'off') return '🌐 打开翻译';
            if (m === 'always') return alwaysHidden.value ? '🌐 显示中文' : '🌐 隐藏中文';
            return zhRequestedForWord.value ? '🌐 收起中文' : '🌐 翻译本词';
        });

        var translateButtonTitle = computed(function() {
            var m = translateMode.value;
            if (m === 'off') return '翻译当前关着（能力一直在）：点一下切到「按需」并翻译本词';
            if (m === 'always') return '总是：换词自动翻译。点一下临时收起 / 显示中文';
            return '按需：点一下才翻译当前词，换词不会自动请求';
        });

        // V11.3：切换单词时清空上一个词的翻译缓存，并把例句折叠状态复位
        function resetDetailTranslation() {
            translatedDefs.value = {};
            pendingDefs.value = {};
            translatedExamples.value = {};
            translatedEtymology.value = '';
            // V11.63：本词的「已请求 / 已收起」跟着词走 —— 换词就复位，
            // 否则按需模式下换到新词会沿用上一词的「已请求」，等于自动翻译
            zhRequestedForWord.value = false;
            alwaysHidden.value = false;
            examplesExpanded.value = false;
            // V11.34：换词后分组展开状态复位（上一个词的组 key 对新词没有意义）
            definitionGroupsExpanded.value = false;
            expandedDefinitionGroups.value = [];
            // V11.6：换词后同时清空上一次的构词法分析结果
            resetMorphologyAnalysis();
            // V11.17：词族面板同理 —— 上一个词的词族挂在界面上会误导
            resetWordFamily();
            // V11.36：搭配面板同理
            if (ctx.resetCollocations) ctx.resetCollocations();
            // V11.37：ECDICT 补充信息
            if (ctx.resetEcdict) ctx.resetEcdict();
        }

        // 翻译「当前可见」的例句：折叠时只翻前 2 条，展开后翻到上限
        function translateVisibleExamples() {
            var list = examplesList.value;
            var limit = examplesExpanded.value ? Math.min(EX_TRANSLATE_LIMIT, list.length)
                                               : Math.min(EXAMPLES_PREVIEW_COUNT, list.length);
            var promises = [];
            for (var j = 0; j < limit; j++) {
                (function(index) {
                    var ex = list[index];
                    var exKey = 'ex_' + index;
                    if (!translatedExamples.value[exKey]) {
                        promises.push(
                            WordAPI.translate(ex)
                                .then(function(result) {
                                    translatedExamples.value[exKey] = result;
                                })
                                .catch(function() {
                                    // V11.19：明确标成失败（可点击重试），不要留白
                                    translatedExamples.value[exKey] = TRANSLATION_FAIL_TEXT;
                                })
                        );
                    }
                })(j);
            }
            return promises;
        }

        function translateDetailContent() {
            var allPromises = [];

            // 翻译释义：翻**当前可见**的那些。V11.34 起可见集合由分组决定，
            // 不再是「前 5 个」—— 展开某一组后要能补翻那组新露出来的释义。
            allPromises = allPromises.concat(ensureDefTranslations(visibleDefinitionIndices.value));

            // 翻译例句（按需：折叠时只翻可见的 2 条）
            allPromises = allPromises.concat(translateVisibleExamples());

            // 翻译词源。V11.97：送进模型的**只该是散文**，不是压平的那棵词源树 ——
            // 树是「Proto-Indo-European *deyḱ- …」这种逐行结构，既没有语法可翻，
            // 又特别容易把模型带进复读（V11.95 的 `biology` 事故就是它触发的）。
            // 有散文用散文，切不出来就还是整段原文（与改版前完全一致，降级不许更差）。
            var etySource = (ctx.etymologyTranslationSource && ctx.etymologyTranslationSource.value)
                || etymologyText.value;
            if (etySource && !translatedEtymology.value) {
                allPromises.push(
                    WordAPI.translate(etySource)
                        .then(function(result) {
                            translatedEtymology.value = result;
                        })
                        .catch(function() {
                            // V11.19：明确标成失败（可点击重试）
                            translatedEtymology.value = TRANSLATION_FAIL_TEXT;
                        })
                );
            }

            if (!allPromises.length) return Promise.resolve();

            isDetailTranslating.value = true;
            // V11.19：返回 Promise —— 调用方（含无头测试）可以 await 到翻译真正落地，
            // 而不是只能靠猜时间。每条内层 promise 自己 catch 过，这里不会 reject。
            return Promise.all(allPromises).then(function() {
                isDetailTranslating.value = false;
            }).catch(function() {
                isDetailTranslating.value = false;
            });
        }

        // V11.3：展开/收起例句（展开时才补翻剩余例句）
        // V11.63：没在显示中文时不补翻 —— 展开例句是「多看点例子」，不是「要翻译」
        function toggleExamples() {
            examplesExpanded.value = !examplesExpanded.value;
            if (examplesExpanded.value && showBilingual.value) {
                var promises = translateVisibleExamples();
                if (promises.length) {
                    isDetailTranslating.value = true;
                    Promise.all(promises).then(function() {
                        isDetailTranslating.value = false;
                    }).catch(function() {
                        isDetailTranslating.value = false;
                    });
                }
            }
        }

        // V11.34：翻译指定下标的释义（幂等：已翻过 / 正在翻的跳过）
        function isDefTranslationPending(index) {
            return !!pendingDefs.value['def_' + index];
        }

        function ensureDefTranslations(indices) {
            var promises = [];
            var list = definitionsList.value;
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
                                translatedDefs.value[key] = result;
                            })
                            .catch(function() {
                                // V11.19：明确标成失败（可点击重试），不要留白
                                translatedDefs.value[key] = TRANSLATION_FAIL_TEXT;
                            })
                            .then(function() {
                                delete pendingDefs.value[key];
                            })
                    );
                })(indices[i]);
            }
            return promises;
        }

        // 翻了才有东西可显示 —— 展开分组时调用
        function translateVisibleDefinitions() {
            var promises = ensureDefTranslations(visibleDefinitionIndices.value);
            if (!promises.length) return;
            isDetailTranslating.value = true;
            Promise.all(promises).then(function() {
                isDetailTranslating.value = false;
            }).catch(function() {
                isDetailTranslating.value = false;
            });
        }

        // 展开/收起某一组
        // V11.63：只有正在显示中文时才补翻（否则「展开释义」会变成一次隐形翻译请求）
        function toggleDefinitionGroup(key) {
            var arr = (expandedDefinitionGroups.value || []).slice();
            var pos = arr.indexOf(key);
            if (pos === -1) arr.push(key); else arr.splice(pos, 1);
            expandedDefinitionGroups.value = arr;
            if (showBilingual.value) translateVisibleDefinitions();
        }

        // 展开/收起其余全部分组
        function toggleAllDefinitionGroups() {
            definitionGroupsExpanded.value = !definitionGroupsExpanded.value;
            if (showBilingual.value) translateVisibleDefinitions();
        }

        function getDefTranslation(index) {
            return translatedDefs.value['def_' + index] || '';
        }

        function getExampleTranslation(index) {
            return translatedExamples.value['ex_' + index] || '';
        }

        // ==================== 构词法分析（V11.6） ====================
        // 与 AI 问答区分开：这是专门的构词法分析，走 /api/analyze_morphology。
        // 后端 V11.6 起复用 /api/ask 的同一套严格性 prompt，
        // 只基于数据库内容（词素切分 / 派生关系 / 分类槽）分析，数据库没有就直说没有。
        var morphologyLoading = ref(false);
        var morphologyAnalysis = ref('');
        var morphologySlots = ref([]);
        var morphologyError = ref('');
        var morphologyTime = ref(0);

        // 切词时清空上一次的分析结果（由 resetDetailTranslation 调用）


        // ==================== 返回数据和方法 ====================
        // ==================== V11.7：模块化整合 ====================
        // 所有 var 已在上面声明完毕，此处统一构建共享上下文并创建各模块。
        // ref/computed 传引用，普通变量直接挂在 ctx 上（模块内用 ctx.xxx 读写）。
        var ctx = {
            DEF_FLAT_LIMIT: DEF_FLAT_LIMIT,
            DEF_GROUP_LIMIT: DEF_GROUP_LIMIT,
            DEF_GROUP_ITEM_LIMIT: DEF_GROUP_ITEM_LIMIT,
            EXAMPLES_PREVIEW_COUNT: EXAMPLES_PREVIEW_COUNT,
            EX_TRANSLATE_LIMIT: EX_TRANSLATE_LIMIT,
            activeRelationFilterCount: activeRelationFilterCount,
            activeTab: activeTab,
            addToHistory: addToHistory,
            aiEnabled: aiEnabled,
            aiInput: aiInput,
            aiLoading: aiLoading,
            aiMessages: aiMessages,
            aiModel: aiModel,
            aiSettings: aiSettings,
            aiStatus: aiStatus,
            aiSuggestions: aiSuggestions,
            allSources: allSources,
            audioContext: audioContext,
            clearHistory: clearHistory,
            clearRelationFilters: clearRelationFilters,
            collectRelationTags: collectRelationTags,
            // V11.81：首次启动的免责声明（consent-module.js 读写这一个对象）
            consent: consent,
            copyWord: copyWord,
            currentCenterWord: currentCenterWord,
            cy: cy,
            definitionGroups: definitionGroups,
            definitionGroupsExpanded: definitionGroupsExpanded,
            definitionsList: definitionsList,
            ensureDefTranslations: ensureDefTranslations,
            expandedDefinitionGroups: expandedDefinitionGroups,
            hasMultipleDefinitionGroups: hasMultipleDefinitionGroups,
            // V11.81：帮助与常见问题（help-module.js 读写这一个对象）
            help: help,
            hiddenDefinitionGroupsCount: hiddenDefinitionGroupsCount,
            hiddenDefinitionGroupsSenses: hiddenDefinitionGroupsSenses,
            isDefTranslationPending: isDefTranslationPending,
            pendingDefs: pendingDefs,
            toggleAllDefinitionGroups: toggleAllDefinitionGroups,
            toggleDefinitionGroup: toggleDefinitionGroup,
            translateVisibleDefinitions: translateVisibleDefinitions,
            visibleDefinitionGroups: visibleDefinitionGroups,
            visibleDefinitionIndices: visibleDefinitionIndices,
            displayDepth: displayDepth,
            displayDepthOptions: displayDepthOptions,
            draggingNode: draggingNode,
            edgeFocusMode: edgeFocusMode,
            edgeStyle: edgeStyle,
            edgeStyleOptions: edgeStyleOptions,
            error: error,
            etymologyText: etymologyText,
            examplesExpanded: examplesExpanded,
            examplesList: examplesList,
            expandedCategories: expandedCategories,
            expandedNodeSet: expandedNodeSet,
            expandedRelations: expandedRelations,
            filterRelationType: filterRelationType,
            filteredRelationItems: filteredRelationItems,
            fisheyeEnabled: fisheyeEnabled,
            fisheyeMousePos: fisheyeMousePos,
            fullNetworkMode: fullNetworkMode,
            radialMode: radialMode,
            radialCanGoBack: radialCanGoBack,
            radialCrumb: radialCrumb,
            getDefTranslation: getDefTranslation,
            getExampleTranslation: getExampleTranslation,
            getMergedField: getMergedField,
            getRelationColor: getRelationColor,
            getRelationItems: getRelationItems,
            relationLimitOf: relationLimitOf,
            relationHiddenCount: relationHiddenCount,
            expandRelationType: expandRelationType,
            getRelationWords: getRelationWords,
            getSourceRelationCount: getSourceRelationCount,
            graphExportErr: graphExportErr,
            graphExportMsg: graphExportMsg,
            ankiExportErr: ankiExportErr,     // V11.25
            ankiExportMsg: ankiExportMsg,     // V11.25
            // V11.26：本地数据读不出来 / 存不进去时的可见提示（vocabModule 要往里追加）
            storageNotice: storageNotice,
            addStorageNotice: addStorageNotice,
            graphReady: graphReady,
            graphStats: graphStats,
            handleSearch: handleSearch,
            hiddenExamplesCount: hiddenExamplesCount,
            importText: importText,
            isAIRecording: isAIRecording,
            isDetailTranslating: isDetailTranslating,
            isRelationSlotActive: isRelationSlotActive,
            isRelationSourceActive: isRelationSourceActive,
            isRelationTagActive: isRelationTagActive,
            isSearchRecording: isSearchRecording,
            lastCollisionTime: lastCollisionTime,
            loading: loading,
            maxDepth: maxDepth,
            morphologyAnalysis: morphologyAnalysis,
            morphologyError: morphologyError,
            morphologyLoading: morphologyLoading,
            morphologySlots: morphologySlots,
            morphologyTime: morphologyTime,
            nodeDepthMap: nodeDepthMap,
            nodeInfoData: nodeInfoData,
            nodeInfoLoading: nodeInfoLoading,
            nodeInfoPosition: nodeInfoPosition,
            nodeInfoVisible: nodeInfoVisible,
            phoneticDisplay: phoneticDisplay,
            physicsEnabled: physicsEnabled,
            planErr: planErr,
            planFormDailyNew: planFormDailyNew,
            planMsg: planMsg,
            posList: posList,
            quickSearch: quickSearch,
            quickWords: quickWords,
            relationItems: relationItems,
            relationTypeName: relationTypeName,
            relationTypeOptions: relationTypeOptions,
            graphRelationTypes: graphRelationTypes,
            relationGroupOptions: relationGroupOptions,
            filterActive: filterActive,
            relationsByCategory: relationsByCategory,
            relationsBySourceView: relationsBySourceView,
            relationsByType: relationsByType,
            relationsCount: relationsCount,
            hiddenRelationCount: hiddenRelationCount,
            relationsViewMode: relationsViewMode,
            resetDetailTranslation: resetDetailTranslation,
            searchHistory: searchHistory,
            searchWord: searchWord,
            selectedRelationTypes: selectedRelationTypes,
            showBilingual: showBilingual,
            showImportPanel: showImportPanel,
            showRelationFilter: showRelationFilter,
            showRelationTagFilter: showRelationTagFilter,
            sidebarSlotOptions: sidebarSlotOptions,
            slotFilter: slotFilter,
            slotOptions: slotOptions,
            soundEnabled: soundEnabled,
            sourceFilter: sourceFilter,
            sourceOptions: sourceOptions,
            speakWord: speakWord,
            speechRecognition: speechRecognition,
            tabs: tabs,
            tagFilter: tagFilter,
            tagOptions: tagOptions,
            // V11.63：原 toggleBilingual（纯显示开关）已被 onTranslateButton 取代
            onTranslateButton: onTranslateButton,
            toggleCategory: toggleCategory,
            toggleExamples: toggleExamples,
            toggleFilterValue: toggleFilterValue,
            toggleRelationTagPanel: toggleRelationTagPanel,
            toggleRelationType: toggleRelationType,
            toggleRelationViewMode: toggleRelationViewMode,
            toggleSlotFilter: toggleSlotFilter,
            toggleSourceFilter: toggleSourceFilter,
            toggleSubCategory: toggleSubCategory,
            toggleTagFilter: toggleTagFilter,
            translateDetailContent: translateDetailContent,
            translateVisibleExamples: translateVisibleExamples,
            // V11.63：翻译三态（off / ondemand / always）+ 请求闸门
            translateMode: translateMode,
            setTranslateMode: setTranslateMode,
            onTranslateButton: onTranslateButton,
            translateButtonLabel: translateButtonLabel,
            translateButtonTitle: translateButtonTitle,
            applyTranslateModeOnWordLoad: applyTranslateModeOnWordLoad,
            // V11.63：词性中文标签（唯一来源是后端 pos_labels）
            posZh: posZh,
            translatedDefs: translatedDefs,
            translatedEtymology: translatedEtymology,
            translatedExamples: translatedExamples,
            // V11.19：翻译失败态判定 + 一键重试（模板与模块共用同一实现）
            isTranslationFailed: isTranslationFailed,
            retryFailedTranslations: retryFailedTranslations,
            viewModeLabel: viewModeLabel,
            visibleExamples: visibleExamples,
            vocabActiveTab: vocabActiveTab,
            vocabSettings: vocabSettings,
            vocabWords: vocabWords,
            // V11.10：词表
            vocabDecks: vocabDecks,
            activeDeckId: activeDeckId,
            newDeckName: newDeckName,
            newDeckPlanDays: newDeckPlanDays,
            // V11.11：云同步
            syncUser: syncUser,
            syncPass: syncPass,
            syncStatus: syncStatus,
            syncMessage: syncMessage,
            syncLastAt: syncLastAt,
            syncPanelOpen: syncPanelOpen,
            // V11.13：测验
            quizActive: quizActive,
            quizMode: quizMode,
            quizQuestions: quizQuestions,
            quizIndex: quizIndex,
            quizInput: quizInput,
            quizPicked: quizPicked,
            quizAnswered: quizAnswered,
            quizLastCorrect: quizLastCorrect,
            quizResults: quizResults,
            quizFinished: quizFinished,
            quizStartedAt: quizStartedAt,
            // V11.27：例句挖空
            clozeItems: clozeItems,
            clozeLoading: clozeLoading,
            clozeProgress: clozeProgress,
            clozeSkipped: clozeSkipped,
            clozeHintUsed: clozeHintUsed,
            clozeMsg: clozeMsg,
            clozeErr: clozeErr,
            importBlockedReason: importBlockedReason,   // V11.27
            // V11.14：学习报告
            reportTab: reportTab,
            // V11.21：AI 学习建议 / 记忆提示 / 错词分析
            adviceOpen: adviceOpen,
            adviceKind: adviceKind,
            adviceLoading: adviceLoading,
            adviceText: adviceText,
            adviceError: adviceError,
            adviceScope: adviceScope,
            advicePrompt: advicePrompt,
            tipWord: tipWord,
            tipLoading: tipLoading,
            tipText: tipText,
            tipError: tipError,
            // V11.17：词族学习路径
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
            // V11.36：搭配网络
            collocations: collocations,
            collocLoading: collocLoading,
            collocError: collocError,
            collocWord: collocWord,
            // V11.45：共现网络
            cooccurrence: cooccurrence,
            coocLoading: coocLoading,
            coocError: coocError,
            coocWord: coocWord,
            // V11.37：ECDICT 补充信息
            ecdict: ecdict,
            ecdictLoading: ecdictLoading,
            ecdictError: ecdictError,
            ecdictWord: ecdictWord,
            // V11.40：词网义项
            wordnet: wordnet,
            wordnetLoading: wordnetLoading,
            wordnetError: wordnetError,
            wordnetWord: wordnetWord,
            // V11.41：美式读音
            usPron: usPron,
            usPronLoading: usPronLoading,
            usPronError: usPronError,
            usPronWord: usPronWord,
            wordInfo: wordInfo,
        };

        var vocabModule = window.createVocabModule(ctx);
        for (var k in vocabModule) { ctx[k] = vocabModule[k]; }

        // V11.25：词表导入导出（T5）。必须排在 vocabModule 之后 ——
        // vocabModule 的 parseWordList 运行时要去 ctx 里取本模块的 parseVocabText，
        // 导出也要用 vocabModule 的 wordsInActiveDeck（同一个「当前范围」口径）。
        var ankiModule = window.createAnkiModule(ctx);
        for (var k in ankiModule) { ctx[k] = ankiModule[k]; }

        var speechModule = window.createSpeechModule(ctx);
        for (var k in speechModule) { ctx[k] = speechModule[k]; }
        var aiModule = window.createAIModule(ctx);
        for (var k in aiModule) { ctx[k] = aiModule[k]; }
        var morphologyModule = window.createMorphologyModule(ctx);
        for (var k in morphologyModule) { ctx[k] = morphologyModule[k]; }
        // V11.35：义项级语域/主题标签。只依赖 ctx.wordInfo，不依赖其他模块，
        // 所以位置随意；放这里是为了靠近同属「词条展示」的 morphology。
        var senseTagModule = window.createSenseTagModule(ctx);
        for (var k in senseTagModule) { ctx[k] = senseTagModule[k]; }
        var graphModule = window.createGraphModule(ctx);
        for (var k in graphModule) { ctx[k] = graphModule[k]; }
        var syncModule = window.createVocabSyncModule(ctx);
        for (var k in syncModule) { ctx[k] = syncModule[k]; }
        // V11.27：挖空模块要先于 quizModule 创建 —— 挖空题型由 quizModule 发起，
        // 但它拿句子、判卷都走 ctx 上 clozeModule 的函数（同一件事不写两份实现）。
        var clozeModule = window.createClozeModule(ctx);
        for (var k in clozeModule) { ctx[k] = clozeModule[k]; }
        var quizModule = window.createQuizModule(ctx);
        for (var k in quizModule) { ctx[k] = quizModule[k]; }
        var reportModule = window.createReportModule(ctx);
        for (var k in reportModule) { ctx[k] = reportModule[k]; }
        // V11.22：每日计划模块依赖 vocabModule 的 countNewLearnedToday / getTodayNewWords /
        // getTodayReviewWords / saveVocab，必须排在 vocabModule 之后创建。
        var planModule = window.createPlanModule(ctx);
        for (var k in planModule) { ctx[k] = planModule[k]; }
        // V11.21：AI 建议模块依赖 reportModule 的 getStudyReport、aiModule 的 aiEnabled，
        // 必须排在这两者之后创建（同词族模块的约束）。
        var aiAdviceModule = window.createAIAdviceModule(ctx);
        for (var k in aiAdviceModule) { ctx[k] = aiAdviceModule[k]; }
        // V11.17：词族模块必须最后创建 —— 它要用 vocabModule 的 addToVocabBook /
        // isInVocabBook 和 aiModule 的 switchTab，这些此刻已合并进 ctx。
        var familyModule = window.createFamilyModule(ctx);
        for (var k in familyModule) { ctx[k] = familyModule[k]; }

        // V11.36：搭配网络 —— 排在最后，diff 只落在末尾
        var collocationModule = window.createCollocationModule(ctx);
        for (var k in collocationModule) { ctx[k] = collocationModule[k]; }

        // V11.37：ECDICT 补充信息
        var ecdictModule = window.createEcdictModule(ctx);
        for (var k in ecdictModule) { ctx[k] = ecdictModule[k]; }
        // V11.40：词网义项
        var wordnetModule = window.createWordnetModule(ctx);
        for (var k2 in wordnetModule) { ctx[k2] = wordnetModule[k2]; }
        // V11.41：美式读音（CMUdict）
        var usPronModule = window.createUsPronModule(ctx);
        for (var k3 in usPronModule) { ctx[k3] = usPronModule[k3]; }
        // V11.71：跨语言来源（「借自 / 同源」两行）。只读 ctx.wordInfo.origin，
        // 不建 ref、不额外发请求 —— 数据跟着 `/api/word/<word>` 一起来。
        var originModule = window.createOriginModule(ctx);
        for (var k4 in originModule) { ctx[k4] = originModule[k4]; }
        // V11.73：程度级阶（T10 第 9 项）。与 origin 同一套：只读
        // ctx.wordInfo.metadata.degree_scale，不建 ref、不额外发请求。
        var degreeScaleModule = window.createDegreeScaleModule(ctx);
        for (var k5 in degreeScaleModule) { ctx[k5] = degreeScaleModule[k5]; }
        // V11.97：词源树折叠。只读 metadata.merged.etymology_tree / etymology_prose，
        // 不建 ref、不额外发请求；切不出来时退回原样（降级不许更差）。
        var etymologyTreeModule = window.createEtymologyTreeModule(ctx);
        for (var k6 in etymologyTreeModule) { ctx[k6] = etymologyTreeModule[k6]; }
        // V11.79：AI 设置弹窗。只读写 ctx.aiSettings + 打 /api/ai/*，不新建 ref；
        // 排在 aiModule 之后 —— 它用 ctx.checkAIStatus 让聊天页的状态跟上真实情况。
        var aiSettingsModule = window.createAISettingsModule(ctx);
        for (var k6 in aiSettingsModule) { ctx[k6] = aiSettingsModule[k6]; }
        // V11.81：首次启动的免责声明。只读写 ctx.consent + 打 /api/app/*，
        // 不新建 ref、不依赖别的模块；排在最后，diff 只落在末尾。
        var consentModule = window.createConsentModule(ctx);
        for (var k7 in consentModule) { ctx[k7] = consentModule[k7]; }
        // V11.81：帮助与常见问题。只读 ctx.help + 打 /api/sysinfo，
        // 「打开 AI 设置」这一处会转手调 ctx.openAISettings（声明在契约里）。
        var helpModule = window.createHelpModule(ctx);
        for (var k8 in helpModule) { ctx[k8] = helpModule[k8]; }
        var resetWordFamily = ctx.resetWordFamily;

        // V11.23：任何改变「当前词表」的路径都必须刷新「每日计划」的输入框
        // （V11.22 的需求，V11.23 才做对 —— 上一版只包了 setActiveDeck，盖不住下拉框）。
        // 不做的话，输入框里会留着上一个范围的数字，一点保存就把这个数字写进了另一张表
        // —— 静默写错表，比报错还难发现。
        //
        // ⚠️ 用 watcher，而不是「包一层 setActiveDeck」：
        // 模板里的 <select v-model="activeDeckId"> 是直接改这个 ref 的，根本不经过
        // setActiveDeck()，只包包装层盖不住。这一点是 V11.22 交付后自查时实测出来的：
        // 用下拉框切表 → 点保存 → 词表被写成「每天 30 个、目标日 2026-10-12」（一个已过去的日期）。
        // 挂在 ref 上才是唯一入口：下拉框 / 词表卡片 / 导入建表 / 程序内改动全覆盖。
        // flush: 'sync' 是为了不出现「输入框显示 30、推算文字按 2 算」的那一帧。
        watch(activeDeckId, function() {
            ctx.syncPlanForm();
        }, { flush: 'sync' });

        // app.js 剩余代码仍按原名调用的函数 -> 别名指向模块方法
        var checkAIStatus = ctx.checkAIStatus;
        var initGraph = ctx.initGraph;
        var loadVocab = ctx.loadVocab;
        var renderGraph = ctx.renderGraph;
        var resetRadialHistory = ctx.resetRadialHistory;   // V11.111：换词时清空换中心历史
        var resetMorphologyAnalysis = ctx.resetMorphologyAnalysis;

        // V11.8：单词本（艾宾浩斯）操作，供下面的 toggleVocabBook 调用
        var addToVocabBook = ctx.addToVocabBook;
        var removeFromVocabBook = ctx.removeFromVocabBook;
        var isInVocabBook = ctx.isInVocabBook;

        // V11.8：加入/移出艾宾浩斯单词本
        // 不传参数时默认操作「当前查询词」，音标释义自动从当前词条取；
        // 也可显式传 (word, phonetic, meaning) 操作任意单词（如单词本列表页）。
        // 返回值 = 操作后该词是否在单词本中（true=已加入 / false=已移出）
        var toggleVocabBook = function(word, phonetic, meaning) {
            var w = (word && String(word).trim()) ||
                    (wordInfo.value && wordInfo.value.word) ||
                    (searchWord.value && String(searchWord.value).trim());
            if (!w) return false;
            w = String(w).trim().toLowerCase();

            if (isInVocabBook(w)) {
                removeFromVocabBook(w);
                return false;
            }
            var ph = phonetic || (phoneticDisplay && phoneticDisplay.value) || '';
            var mn = meaning || '';
            if (!mn && definitionsList && definitionsList.value && definitionsList.value.length) {
                var d0 = definitionsList.value[0];
                mn = (d0 && d0.pos ? '[' + d0.pos + '] ' : '') + ((d0 && d0.text) || '');
            }
            addToVocabBook(w, ph, mn);
            return true;
        };

        // ⚠️ 任何在 setup 执行期间就要跑的模块初始化，都必须放在这里（模块创建之后）。
        // 放在上面会因为别名还没赋值而报 "xxx is not a function"。
        loadVocab();   // 单词本初始化（原 L267，V11.7 下移至此）

        // V11.24：旧版「⭐ 收藏」列表并入单词本（一次性，原数据留备份不删）。
        // 必须在 loadVocab() 之后 —— 迁移调用的 addToVocabBook 会写 vocabWords。
        var legacyFavNotice = ref('');
        var dismissLegacyFavNotice = function() { legacyFavNotice.value = ''; };
        try {
            var legacyFavMigrated = ctx.migrateLegacyFavorites();
            if (legacyFavMigrated > 0) {
                legacyFavNotice.value = '已把旧版「⭐ 收藏」里的 ' + legacyFavMigrated +
                    ' 个词并入单词本（原数据已留存备份，不会丢）';
            }
        } catch (e) {
            // 迁移失败不能影响整站启动：保留旧键、静默跳过，用户下次打开还能再试
            legacyFavNotice.value = '';
        }

        // V11.11：已登录则先拉云端；本地任何变更防抖后自动上传
        ctx.syncInit();
        watch([vocabWords, vocabDecks], function() {
            ctx.scheduleSync();
        }, { deep: true });

        // V11.8：学习曲线数据（模块方法 -> 计算属性，避免模板里重复计算）
        var forgettingCurve = computed(function() {
            return ctx.getForgettingCurve ? ctx.getForgettingCurve() : null;
        });
        // V11.8：每个单词的复习进度（供「学习曲线」页展示）
        var wordProgressList = computed(function() {
            return ctx.getWordProgressList ? ctx.getWordProgressList() : [];
        });

        // V11.9：单词本导入文本文件（txt / csv / md / tsv）
        // 中文 Windows 导出的 txt 常是 GBK，直接用 UTF-8 读会满屏乱码，
        // 所以先按 UTF-8 读，发现替换字符 U+FFFD 再用 TextDecoder('gbk') 解一次。
        var readFileAsText = function(file, cb) {
            var reader = new FileReader();
            reader.onload = function() {
                var txt = String(reader.result || '');
                if (txt.indexOf('\uFFFD') >= 0) {
                    try {
                        var reader2 = new FileReader();
                        reader2.onload = function() {
                            var gbk = new TextDecoder('gbk').decode(reader2.result);
                            cb(gbk.indexOf('\uFFFD') >= 0 || !gbk.trim() ? txt : gbk);
                        };
                        reader2.onerror = function() { cb(txt); };
                        reader2.readAsArrayBuffer(file);
                        return;
                    } catch (e) {
                        cb(txt);
                        return;
                    }
                }
                cb(txt);
            };
            reader.onerror = function() { cb(''); };
            reader.readAsText(file, 'utf-8');
        };

        var handleImportFile = function(file) {
            if (!file) return;
            importFileError.value = '';
            importFileInfo.value = '';
            var name = file.name || '';
            if (!/\.(txt|csv|md|text|tsv|log)$/i.test(name)) {
                importFileError.value = '只支持 .txt / .csv / .md / .tsv 文本文件';
                importFileName.value = '';
                return;
            }
            if (file.size && file.size > 2 * 1024 * 1024) {
                importFileError.value = '文件超过 2MB，请先拆分再导入';
                importFileName.value = '';
                return;
            }
            readFileAsText(file, function(text) {
                if (!text || !text.trim()) {
                    importFileError.value = '文件内容为空，或编码无法识别';
                    return;
                }
                importText.value = text;
                importFileName.value = name;
                // V11.27：挖空卡在这一步就拦下，别让用户白点一次「导入」再被弹窗拦住
                var reject = '';
                try { reject = ctx.clozeRejectReason ? ctx.clozeRejectReason(text) : ''; } catch (e3) {}
                if (reject) {
                    importFileError.value = reject;
                    importFileName.value = '';
                    return;
                }
                // V11.25：说清楚识别成了什么格式（Anki 导出 / 纯词表）、拆出几个词。
                // 数字与实际导入用的是同一个解析器，不会出现「提示 10 个、导入 8 个」。
                var parsed = [];
                try {
                    parsed = ctx.parseWordList ? ctx.parseWordList(text) : [];
                } catch (e) {
                    importFileError.value = '解析失败：' + (e && e.message ? e.message : e);
                    importFileName.value = '';
                    return;
                }
                var shape = '';
                try { shape = ctx.describeVocabFile ? ctx.describeVocabFile(text) : ''; } catch (e2) {}
                importFileInfo.value = '已读取「' + name + '」共 ' + text.split('\n').length + ' 行，' +
                    (shape ? shape + '。' : ('识别出 ' + parsed.length + ' 个单词。')) +
                    '可在下方编辑后再导入。';
                showImportPanel.value = true;
            });
        };

        var onImportFileChange = function(e) {
            var files = e && e.target && e.target.files;
            handleImportFile(files && files[0]);
            // 允许重复选同一个文件
            if (e && e.target) e.target.value = '';
        };

        var onImportDrop = function(e) {
            importDragOver.value = false;
            var files = e && e.dataTransfer && e.dataTransfer.files;
            if (files && files[0]) handleImportFile(files[0]);
        };

        var clearImportFile = function() {
            importText.value = '';
            importFileName.value = '';
            importFileInfo.value = '';
            importFileError.value = '';
        };

        // V11.10：确认导入 —— 新建词表 or 加入已有词表
        var confirmImport = function() {
            if (!importText.value || !importText.value.trim()) {
                importFileError.value = '请先选择 txt 文件或粘贴单词';
                return;
            }
            var deckId = '';
            var deckName = '';
            if (createNewDeck.value) {
                var name = (newDeckName.value || '').trim();
                if (!name) {
                    importFileError.value = '请给新词表起个名字';
                    return;
                }
                var deck = ctx.createDeck(name, importFileName.value || '手动输入', newDeckPlanDays.value || 30);
                deckId = deck.id;
                deckName = deck.name;
            } else {
                deckId = activeDeckId.value || '';
            }
            importBlockedReason.value = '';
            var n = ctx.importWordsFromText(importText.value, deckId);
            if (importBlockedReason.value) {
                // V11.27：被拦下了就说被拦下的原因。**不清空输入、不关面板、不装作成功** ——
                // 旧写法会走到下面那句 alert，用户看到的是「成功导入 0 个单词」，
                // 而文件里的内容其实一个字都没进去（失败伪装成成功）。
                alert(importBlockedReason.value);
                importFileError.value = importBlockedReason.value;
                return;
            }
            clearImportFile();
            newDeckName.value = '';
            newDeckPlanDays.value = 30;
            createNewDeck.value = true;
            showImportPanel.value = false;
            if (deckId) {
                ctx.setActiveDeck(deckId);   // 触发上面的 watcher，计划输入框自动跟上
                var quota = ctx.getDailyQuota();
                alert('成功导入 ' + n + ' 个单词到词表「' + deckName + '」\n' +
                      '计划 ' + (ctx.vocabDecks.value[deckId] ? ctx.vocabDecks.value[deckId].planDays : 30) +
                      ' 天过完，每天约 ' + quota + ' 个新词');
            } else {
                alert('成功导入 ' + n + ' 个单词（未归入词表）');
            }
        };

        return {
        // V11.7：展开各模块方法
        ...vocabModule,
        ...ankiModule,
        ...speechModule,
        ...aiModule,
        ...morphologyModule,
        ...senseTagModule,   // V11.35：义项级语域 / 主题标签
        ...graphModule,
        ...syncModule,
        ...clozeModule,
        ...quizModule,
        ...reportModule,
        ...planModule,
        ...aiAdviceModule,
        ...familyModule,
        ...collocationModule,   // V11.36：搭配网络（左/右 × 实词/介词）
        ...ecdictModule,        // V11.37：ECDICT 补充信息（音标/屈折/中文/考试标签）
        ...wordnetModule,       // V11.40：词网义项（义项级反义/同义词/例句/领域）
        ...usPronModule,        // V11.41：美式读音（CMUdict → IPA，与英式并列）
        ...originModule,        // V11.71：跨语言来源（借自 / 同源，句子由后端拼）
        ...degreeScaleModule,   // V11.73：程度级阶（链与档位说明由后端给）
        ...etymologyTreeModule, // V11.97：词源树折叠（树进 <details>，正文只留散文）
        ...aiSettingsModule,    // V11.79：AI 设置（模式/预设/测试/保存；key 只写不读）
        ...consentModule,       // V11.81：首次启动的免责声明（没同意过就压住整页）
        ...helpModule,          // V11.81：帮助与常见问题（路径全部来自 /api/sysinfo）
            // 版本号
            appVersion: APP_VERSION,

            // 常量（V11.7：已移至 constants.js 作文件级全局，
            // 但模板需要它们出现在 setup return 里，故此处重新暴露）
            STAGE_CONFIG: STAGE_CONFIG,
            REVIEW_INTERVALS: REVIEW_INTERVALS,

            // 响应式数据
            searchWord: searchWord,
            loading: loading,
            error: error,
            wordInfo: wordInfo,
            activeTab: activeTab,
            tabs: tabs,
            quickWords: quickWords,
            searchHistory: searchHistory,
            expandedRelations: expandedRelations,

            // V11.24：详情页「加入单词本」按钮状态 + 单词本角标 + 旧收藏迁移提示
            // （三个都绑在模板上，漏一个就是整站白屏）
            inVocabBook: inVocabBook,
            vocabBookCount: vocabBookCount,
            legacyFavNotice: legacyFavNotice,
            dismissLegacyFavNotice: dismissLegacyFavNotice,

            // 关系筛选（数据源 / 分类槽 / 标签）
            sourceFilter: sourceFilter,
            slotFilter: slotFilter,
            tagFilter: tagFilter,
            relationsViewMode: relationsViewMode,
            showRelationTagFilter: showRelationTagFilter,

            // AI聊天相关
            aiEnabled: aiEnabled,
            aiStatus: aiStatus,
            aiModel: aiModel,
            aiMessages: aiMessages,
            aiInput: aiInput,
            aiLoading: aiLoading,
            aiSuggestions: aiSuggestions,

            // 图谱相关
            graphExportErr: graphExportErr,
            graphExportMsg: graphExportMsg,
            ankiExportErr: ankiExportErr,     // V11.25：词表导出提示
            ankiExportMsg: ankiExportMsg,
            // V11.26：本地数据读不出来 / 存不进去时的提示（模板顶部横幅绑定，漏一个整站白屏）
            storageNotice: storageNotice,
            dismissStorageNotice: dismissStorageNotice,
            graphReady: graphReady,
            fullNetworkMode: fullNetworkMode,
            radialMode: radialMode,
            radialCanGoBack: radialCanGoBack,
            radialCrumb: radialCrumb,
            physicsEnabled: physicsEnabled,
            maxDepth: maxDepth,
            filterRelationType: filterRelationType,
            relationTypeOptions: relationTypeOptions,
            graphRelationTypes: graphRelationTypes,
            relationGroupOptions: relationGroupOptions,
            filterActive: filterActive,
            graphStats: graphStats,
            // 节点简要信息框
            nodeInfoVisible: nodeInfoVisible,
            nodeInfoLoading: nodeInfoLoading,
            nodeInfoData: nodeInfoData,
            nodeInfoPosition: nodeInfoPosition,

            // 视图优化控制
            edgeFocusMode: edgeFocusMode,
            displayDepth: displayDepth,
            displayDepthOptions: displayDepthOptions,
            fisheyeEnabled: fisheyeEnabled,
            edgeStyle: edgeStyle,
            edgeStyleOptions: edgeStyleOptions,

            // 计算属性
            posList: posList,
            definitionsList: definitionsList,
            // V11.34：释义分组（多义 / 同形异义）
            definitionGroups: definitionGroups,
            definitionGroupsExpanded: definitionGroupsExpanded,
            hasMultipleDefinitionGroups: hasMultipleDefinitionGroups,
            visibleDefinitionGroups: visibleDefinitionGroups,
            hiddenDefinitionGroupsCount: hiddenDefinitionGroupsCount,
            hiddenDefinitionGroupsSenses: hiddenDefinitionGroupsSenses,
            isDefTranslationPending: isDefTranslationPending,
            pendingDefs: pendingDefs,
            translateVisibleDefinitions: translateVisibleDefinitions,
            toggleDefinitionGroup: toggleDefinitionGroup,
            toggleAllDefinitionGroups: toggleAllDefinitionGroups,
            examplesList: examplesList,
            phoneticDisplay: phoneticDisplay,
            etymologyText: etymologyText,
            relationsByType: relationsByType,
            relationsCount: relationsCount,
            hiddenRelationCount: hiddenRelationCount,
            relationItems: relationItems,
            filteredRelationItems: filteredRelationItems,
            relationsBySourceView: relationsBySourceView,
            relationsByCategory: relationsByCategory,
            expandedCategories: expandedCategories,
            toggleCategory: toggleCategory,
            toggleSubCategory: toggleSubCategory,
            viewModeLabel: viewModeLabel,
            sourceOptions: sourceOptions,
            slotOptions: slotOptions,
            sidebarSlotOptions: sidebarSlotOptions,
            allSources: allSources,
            tagOptions: tagOptions,
            activeRelationFilterCount: activeRelationFilterCount,

            // 方法
            handleSearch: handleSearch,
            quickSearch: quickSearch,
            clearHistory: clearHistory,
            // V11.8：加入/移出单词本（艾宾浩斯复习）—— V11.24 起也是详情页「📒 加入单词本」的唯一入口
            toggleVocabBook: toggleVocabBook,
            // V11.8：学习曲线可视化数据
            forgettingCurve: forgettingCurve,
            wordProgressList: wordProgressList,
            speakWord: speakWord,
            copyWord: copyWord,
            getRelationWords: getRelationWords,
            getRelationItems: getRelationItems,
            relationLimitOf: relationLimitOf,
            relationHiddenCount: relationHiddenCount,
            expandRelationType: expandRelationType,
            relationTypeName: relationTypeName,
            getRelationColor: getRelationColor,
            toggleRelationType: toggleRelationType,
            toggleRelationTagPanel: toggleRelationTagPanel,
            toggleRelationViewMode: toggleRelationViewMode,
            toggleSourceFilter: toggleSourceFilter,
            toggleSlotFilter: toggleSlotFilter,
            toggleTagFilter: toggleTagFilter,
            clearRelationFilters: clearRelationFilters,
            isRelationSourceActive: isRelationSourceActive,
            isRelationSlotActive: isRelationSlotActive,
            isRelationTagActive: isRelationTagActive,
            getSourceRelationCount: getSourceRelationCount,

            // AI聊天方法

            // AI音效
            soundEnabled: soundEnabled,

            // 语音输入
            isSearchRecording: isSearchRecording,
            isAIRecording: isAIRecording,

            // 翻译功能
            translatedText: ref(''),
            isTranslating: ref(false),
            translateWord: function() {
                var word = searchWord.value.trim();
                if (!word) {
                    error.value = '请先输入要翻译的单词';
                    return;
                }
                var self = this;
                self.isTranslating = true;
                self.translatedText = '';
                WordAPI.translate(word)
                    .then(function(result) {
                        self.translatedText = result;
                        self.isTranslating = false;
                    })
                    .catch(function(err) {
                        console.error('翻译失败', err);
                        self.translatedText = '翻译失败，请稍后重试';
                        self.isTranslating = false;
                    });
            },

            // 单词详情双语翻译（V11.63：三态 + 请求闸门；例句折叠仍归这里）
            showBilingual: showBilingual,
            isDetailTranslating: isDetailTranslating,
            translatedDefs: translatedDefs,
            translatedExamples: translatedExamples,
            translatedEtymology: translatedEtymology,
            // V11.63：原来的 toggleBilingual（只切显示）换成 onTranslateButton（按模式决定动作）
            translateMode: translateMode,
            setTranslateMode: setTranslateMode,
            onTranslateButton: onTranslateButton,
            translateButtonLabel: translateButtonLabel,
            translateButtonTitle: translateButtonTitle,
            applyTranslateModeOnWordLoad: applyTranslateModeOnWordLoad,
            translateDetailContent: translateDetailContent,
            // V11.19：换词清空（含清掉上一次的失败标记）也暴露出来，与 ctx 保持一致
            resetDetailTranslation: resetDetailTranslation,
            getDefTranslation: getDefTranslation,
            getExampleTranslation: getExampleTranslation,
            // V11.19：失败态判定 + 一键重试失败的译文
            isTranslationFailed: isTranslationFailed,
            retryFailedTranslations: retryFailedTranslations,
            examplesExpanded: examplesExpanded,
            visibleExamples: visibleExamples,
            hiddenExamplesCount: hiddenExamplesCount,
            toggleExamples: toggleExamples,
            // V11.63：词性中文标签（模板顶部的词性标签与行内 def.pos 都用它）
            posZh: posZh,

            // 构词法分析（V11.6）
            morphologyLoading: morphologyLoading,
            morphologyAnalysis: morphologyAnalysis,
            morphologySlots: morphologySlots,
            morphologyError: morphologyError,
            morphologyTime: morphologyTime,

            // 单词本+艾宾浩斯复习
            vocabWords: vocabWords,
            vocabSettings: vocabSettings,
            vocabActiveTab: vocabActiveTab,
            // V11.10：词表（Deck）
            vocabDecks: vocabDecks,
            activeDeckId: activeDeckId,
            newDeckName: newDeckName,
            newDeckPlanDays: newDeckPlanDays,
            createNewDeck: createNewDeck,
            confirmImport: confirmImport,
            // V11.11：云同步
            syncUser: syncUser,
            syncPass: syncPass,
            syncStatus: syncStatus,
            syncMessage: syncMessage,
            syncLastAt: syncLastAt,
            syncPanelOpen: syncPanelOpen,
            // V11.13：测验
            quizActive: quizActive,
            quizMode: quizMode,
            quizQuestions: quizQuestions,
            quizIndex: quizIndex,
            quizInput: quizInput,
            quizPicked: quizPicked,
            quizAnswered: quizAnswered,
            quizLastCorrect: quizLastCorrect,
            quizResults: quizResults,
            quizFinished: quizFinished,
            quizStartedAt: quizStartedAt,
            // V11.27：例句挖空
            clozeItems: clozeItems,
            clozeLoading: clozeLoading,
            clozeProgress: clozeProgress,
            clozeSkipped: clozeSkipped,
            clozeHintUsed: clozeHintUsed,
            clozeMsg: clozeMsg,
            clozeErr: clozeErr,
            // V11.14：学习报告
            reportTab: reportTab,
            // V11.21：AI 学习建议 / 记忆提示 / 错词分析
            adviceOpen: adviceOpen,
            adviceKind: adviceKind,
            adviceLoading: adviceLoading,
            adviceText: adviceText,
            adviceError: adviceError,
            adviceScope: adviceScope,
            advicePrompt: advicePrompt,
            tipWord: tipWord,
            tipLoading: tipLoading,
            tipText: tipText,
            tipError: tipError,
            // V11.22：每日学习计划
            planFormDailyNew: planFormDailyNew,
            planMsg: planMsg,
            planErr: planErr,
            // V11.17：词族学习路径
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
            // V11.36：搭配网络
            collocations: collocations,
            collocLoading: collocLoading,
            collocError: collocError,
            collocWord: collocWord,
            // V11.45：共现网络
            cooccurrence: cooccurrence,
            coocLoading: coocLoading,
            coocError: coocError,
            coocWord: coocWord,
            // V11.37：ECDICT 补充信息
            ecdict: ecdict,
            ecdictLoading: ecdictLoading,
            ecdictError: ecdictError,
            ecdictWord: ecdictWord,
            // V11.40：词网义项
            wordnet: wordnet,
            wordnetLoading: wordnetLoading,
            wordnetError: wordnetError,
            wordnetWord: wordnetWord,
            // V11.41：美式读音
            usPron: usPron,
            usPronLoading: usPronLoading,
            usPronError: usPronError,
            usPronWord: usPronWord,
            importText: importText,
            showImportPanel: showImportPanel,
            // V11.9：txt 文件导入
            importFileName: importFileName,
            importFileInfo: importFileInfo,
            importFileError: importFileError,
            importBlockedReason: importBlockedReason,   // V11.27
            importDragOver: importDragOver,
            onImportFileChange: onImportFileChange,
            onImportDrop: onImportDrop,
            clearImportFile: clearImportFile,

            // 图谱方法
            selectedRelationTypes: selectedRelationTypes,
            showRelationFilter: showRelationFilter,
        };
    }
}).mount('#app');
