/**
 * constants.js（V11.7 模块化拆分）
 *
 * 常量配置：文件级全局，供所有模块使用。
 */

var GRAPH_CONFIG = {
    maxDepth: 6,           // 最大展开深度（三级熔断1）
    maxNodesPerExpand: 50, // 单次展开最大节点数（三级熔断2）
    maxTotalNodes: 2000,   // 全局最大节点数（三级熔断3）
    maxFullNetworkNodes: 500, // 全图模式最大节点数（防止卡死）
    fullNetworkMaxDepth: 2,    // V11.98 全图模式 BFS 默认深度（3 → 2：第3层=69%的毛球，见 measure_graph_hub.py）
    fullNetworkTimeout: 15000, // 全图模式加载超时（毫秒）
    nodeHeight: 32,        // 节点高度（固定，减少高度让字体占比更大）
    nodeMinWidth: 60,      // 节点最小宽度
    nodeCharWidth: 10,      // 每个字符的宽度（字体变大了，宽度也要增加）
    fontSize: 16,           // 节点文字大小（放大）
    layoutPadding: 30,      // 布局内边距
    ringGap: 6,            // V11.48 椭圆环布局：相邻节点之间至少留这么多像素（判重叠用）
    ringInset: 0.08,       // V11.48 椭圆环半径按容器尺寸的比例内缩（按比例才能保持长宽比）
    idealEdgeLength: 120,   // 边的理想长度
    nodeRepulsion: 8000,    // 节点斥力
    gravity: 0.08,          // 重力
    layerColGap: 28,        // V11.99+ 分层布局：相邻「时代列」之间至少留这么多像素
    layerRowGap: 14,        // V11.99+ 分层布局：同列相邻节点之间至少留这么多像素
    layerTargetAspect: 1.7  // V11.109：分层布局的目标长宽比（面板更宽/更窄时按实际容器覆盖）
};

var NODE_COLORS = {
    center:     '#ff4757',  // 中心词（赤红，醒目，彩虹第一色）
    derivation: '#ff7f50',  // 派生词（橙色，彩虹第二色）
    synonym:    '#1e90ff',  // 同义词（蓝色，彩虹第六色）
    antonym:    '#ff6348',  // 反义词（红橙，彩虹第一二色之间）
    etymology:  '#2ed573',  // 词源关系（绿色，彩虹第四色）
    hypernym:   '#ffa502',  // 上位词（橙黄，彩虹第二三色之间）
    hyponym:    '#a55eea',  // 下位词（紫色，彩虹第七色）
    inflection: '#ff6b81',  // 屈折变化（粉红，赤色系）
    part:       '#00d2d3',  // 部分词（青色，彩虹第五色）
    morph:      '#54a0ff',  // 形态音位（浅蓝，蓝色系）
    related:    '#feca57',  // 相关词（黄色，彩虹第三色）
    root:       '#48dbfb',  // 词根（天蓝，青蓝色系）
    prefix:     '#1dd1a1',  // 前缀（青绿，绿青色系）
    suffix:     '#c56cf0',  // 后缀（浅紫，紫色系）
    morpheme:   '#55efc4',  // 词素（淡绿，绿色系）
    affix:      '#ff9ff3',  // 词缀（粉紫，紫红色系）
    // —— V11.32：库里的真实关系类型（此前落到 default 紫，看不出区别）——
    etymology_relation: '#2ed573',  // 词源关系（与 etymology 同色：同一概念）
    morphophonology:    '#54a0ff',  // 形态音位（与 morph 同色：同一概念）
    meronym:    '#00cec9',  // 组成部分（青绿，与短语拆分的 part 区分）
    holonym:    '#0984e3',  // 整体词（深蓝）
    coordinate: '#7f8fa6',  // 并列词（灰蓝）
    entailment: '#e17055',  // 蕴涵词（陶土橙）
    cause:      '#d63031',  // 致使词（朱红）
    verb_group: '#4834d4',  // 动词组（靛蓝）
    similar_to: '#f9ca24',  // 相似词（金黄）
    also_see:   '#badc58',  // 参见词（黄绿）
    attribute:  '#e84393',  // 属性值（玫红）
    domain_topic:  '#00b894',  // 主题域（墨绿）
    domain_region: '#74b9ff',  // 地域域（浅蓝）
    domain_usage:  '#fd79a8',  // 用法域（粉）
    phrase_part:   '#00d2d3',  // 短语成分（与 part 同色：同一概念）
    default:    '#a55eea'   // 默认（紫色，彩虹第七色）
};

var EDGE_COLORS = {
    derivation: '#e67e22',
    synonym:    '#2980b9',
    antonym:    '#e74c3c',
    etymology:  '#27ae60',
    hypernym:   '#f39c12',
    hyponym:    '#8e44ad',
    inflection: '#e84393',
    part:       '#00cec9',
    morph:      '#0984e3',
    related:    '#fdcb6e',
    root:       '#0abde3',
    prefix:     '#00b894',
    suffix:     '#a29bfe',
    morpheme:   '#00b894',
    affix:      '#fd79a8',
    // —— V11.32：库里的真实关系类型 ——
    etymology_relation: '#27ae60',
    morphophonology:    '#0984e3',
    meronym:    '#00cec9',
    holonym:    '#0984e3',
    coordinate: '#7f8fa6',
    entailment: '#e17055',
    cause:      '#d63031',
    verb_group: '#4834d4',
    similar_to: '#f9ca24',
    also_see:   '#badc58',
    attribute:  '#e84393',
    domain_topic:  '#00b894',
    domain_region: '#74b9ff',
    domain_usage:  '#fd79a8',
    phrase_part:   '#00cec9',
    default:    '#6c5ce7'
};

// V11.99：图谱颜色收敛 —— 30+ 种关系类型 → 5 个语义组。
// 之前每类一色、三条红线肉眼分不开（center/antonym/inflection/cause 全是红系），
// 而且没有「谁来自谁」的方向感。收敛成 5 组后：词源链=绿（主链，一眼看出从哪来）、
// 构词=橙、语义=蓝、其他=灰，中心词=红。
// 这是**图谱画布**的着色唯一来源（getNodeColor/getEdgeColor 走这里）；
// 关系列表面板（app.js getRelationColor）仍用上面的 NODE_COLORS 逐类色块 —— 那是逐条列表，需要区分度。
var RELATION_GROUPS = {
    center: 'center',
    // 词源链（主链）：跨语言 PIE 链 + 词根 + 同源
    etymology: 'etymology', etymology_relation: 'etymology', root: 'etymology',
    pie_root: 'etymology', cognate: 'etymology',
    // 构词：派生 / 屈折 / 词素 / 词缀
    derivation: 'morphology', inflection: 'morphology', morph: 'morphology',
    morphophonology: 'morphology', morpheme: 'morphology', prefix: 'morphology',
    suffix: 'morphology', affix: 'morphology',
    // 语义关系：同义 / 反义 / 上下位 / 部分整体 / 并列 / 域
    synonym: 'semantic', antonym: 'semantic', hypernym: 'semantic', hyponym: 'semantic',
    meronym: 'semantic', holonym: 'semantic', coordinate: 'semantic', similar_to: 'semantic',
    also_see: 'semantic', entailment: 'semantic', cause: 'semantic', verb_group: 'semantic',
    attribute: 'semantic', domain_topic: 'semantic', domain_region: 'semantic', domain_usage: 'semantic',
    // 其他 / 短语成分
    part: 'related', phrase_part: 'related', related: 'related', default: 'related'
};

var NODE_GROUP_COLORS = {
    center:     '#e24b4a',  // 中心词：红
    etymology:  '#27ae60',  // 词源链（主链）：绿
    morphology: '#e67e22',  // 构词：橙
    semantic:   '#378add',  // 语义关系：蓝
    related:    '#888780'   // 其他 / 短语成分：灰
};

var EDGE_GROUP_COLORS = {
    center:     '#e24b4a',
    etymology:  '#27ae60',
    morphology: '#e67e22',
    semantic:   '#378add',
    related:    '#888780'
};

        var REVIEW_INTERVALS = [1, 2, 4, 7, 15, 30];

        // V11.26：学习设置的默认值。
        // 以前这份默认值只写在 app.js 的 vocabSettings 初值里，而 vocab-module-v2 的
        // sanitizeVocabSettings 也需要一份「落回默认」的目标 —— 两处各写一份必然漂移，
        // 所以提到这里，两边都引这一份。
        var VOCAB_SETTINGS_DEFAULTS = {
            stage: 'senior',
            wordsPerDay: 30,
            lastStudyDate: null,
            streak: 0,
            totalReviews: 0
        };

        var STAGE_CONFIG = {
            junior:  { name: '初中',     wordsPerDay: 20, totalWords: 1600 },
            senior:  { name: '高中',     wordsPerDay: 30, totalWords: 3500 },
            college: { name: '大学四级', wordsPerDay: 40, totalWords: 4500 },
            cet6:    { name: '大学六级', wordsPerDay: 50, totalWords: 6000 },
            ielts:   { name: '雅思托福', wordsPerDay: 60, totalWords: 8000 }
        };

// V11.33：反义关系里「结构上不是词形」的那一类（Wiki 模板/义项注解泄漏，
// 如 `absolute -> antonym(s) of “independent of references`）在界面上不展示。
// 但**不许静默隐藏** —— 界面上会显示「另有 N 条无效条目已隐藏」。
//
// ⚠️ 这一串必须与 data_processing/antonym_taxonomy.py 的 SUB_INVALID 一致。
// 它是跨语言常量，只能各存一份；tests/check_antonym_taxonomy.py 会**解析本文件**，
// 再与库里实际出现的 sub_category 对账 —— 改一边而不改另一边会立刻变红。
var HIDDEN_RELATION_SUB_CATEGORIES = ['反义关系·无效条目'];

// V11.113：关系类型 → 中文类别名（**唯一来源**）。
// 原来这张表写在 app.js 的 relationTypeName() 里面，于是「径向方框上的类别名」没法复用
// —— 复制一份到原型页就是两份映射表，改一处忘一处（与「版本号只能有一处」同一个道理）。
// 注意 `etymology_relation` / `morphophonology` / `meronym` 与 `etymology` / `morph` / `part`
// **不是同一个东西**：后者是前端自造的（`part` = 短语拆分出的成分），所以只新增、不改老的。
var RELATION_TYPE_NAMES = {
    center: '中心词',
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
