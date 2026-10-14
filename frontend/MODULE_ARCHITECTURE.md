# 词源智能RAG - 前端模块化架构说明（V10.93）

## 📁 文件结构

```
static-vue/
├── index.html              # 主HTML页面
├── css/
│   └── style.css           # 样式文件
├── js/
│   ├── constants.js        # 常量配置（图谱配置、颜色、复习间隔、阶段配置）
│   ├── utils.js            # 工具函数（日期、数据提取、颜色、DOM操作）
│   ├── api.js              # API接口调用
│   ├── ai-module.js        # AI模块（聊天、词源故事、构词法、记忆法、反馈、音效）
│   ├── speech-module.js    # 语音输入模块（搜索框语音、AI问答语音）
│   ├── vocab-module.js     # 单词本模块（待完善：增删改查、复习、学习计划）
│   ├── graph-module.js     # 图谱模块（待完善：Cytoscape初始化、展开、布局、碰撞）
│   └── app.js              # 主入口（响应式数据、计算属性、生命周期、模块整合）
└── img/
    └── ai-icon.png         # AI助手图标
```

## 🧩 模块设计模式

采用**模块初始化函数模式**（Module Factory Pattern）：

```javascript
// 每个模块导出一个初始化函数
window.createAIModule = function(ctx) {
    // ctx: 共享上下文，包含所有需要的响应式状态
    var aiMessages = ctx.aiMessages;
    var aiLoading = ctx.aiLoading;
    // ...

    // 模块内部的函数和变量
    function checkAIStatus() { ... }
    function sendAIQuestion(question) { ... }
    // ...

    // 返回需要暴露给模板的方法
    return {
        checkAIStatus: checkAIStatus,
        sendAIQuestion: sendAIQuestion,
        // ...
    };
};

// 在app.js的setup里初始化模块
var aiModule = createAIModule(ctx);

// 在return里合并模块方法
return {
    // 响应式数据
    aiMessages: aiMessages,
    // ...
    // 模块方法
    ...aiModule,
    ...speechModule,
    // ...
};
```

## 📦 各模块职责

### 1. constants.js（已完成 ✅）
- GRAPH_CONFIG：图谱配置（深度限制、节点大小、布局参数）
- NODE_COLORS：节点颜色配置（按关系类型，彩虹色系）
- EDGE_COLORS：边的颜色配置
- REVIEW_INTERVALS：艾宾浩斯复习间隔
- STAGE_CONFIG：学习阶段配置（8个阶段）

### 2. utils.js（已完成 ✅）
- 日期工具：getTodayStr、addDays、daysBetween
- 数据提取：getMergedField、extractWord、extractRelationType
- 颜色工具：getNodeColor、getNodeBorderColor、getEdgeColor
- 图谱工具：getNodeWidth
- DOM工具：fallbackCopy

### 3. ai-module.js（已完成 ✅）
- AI聊天：checkAIStatus、sendAIQuestion、formatAIAnswer
- 对话历史：saveAIChatHistory、loadAIChatHistory、clearAIChatHistory
- AI功能增强：generateEtymologyStory、generateMorphologyAnalysis、generateMemoryMethod
- 意见反馈：submitFeedback、closeFeedbackModal
- AI音效：playAISound、toggleSound、initAudioContext

### 4. speech-module.js（已完成 ✅）
- 语音识别初始化：initSpeechRecognition
- 搜索框语音输入：toggleSearchVoice
- AI问答语音输入：toggleAIVoice

### 5. vocab-module.js（待完善 🚧）
- 单词本增删改查
- 艾宾浩斯复习系统
- 多阶段学习计划
- 批量导入（文本/TXT文件）
- 学习统计

### 6. graph-module.js（待完善 🚧）
- Cytoscape.js初始化
- 节点/边管理
- 探索式展开
- 全图模式
- 布局计算（cose/fcose）
- 碰撞检测（轻量/完整/实时）
- 关系类型筛选
- 短语拆分

### 7. app.js（主入口，待重构 🚧）
- 响应式数据定义
- 计算属性
- 生命周期钩子（onMounted）
- 模块初始化和整合
- 返回数据和方法给模板

## 🔄 模块间依赖关系

```
app.js（主入口）
├── constants.js（无依赖）
├── utils.js（依赖constants）
├── api.js（无依赖）
├── ai-module.js（依赖utils、api）
├── speech-module.js（依赖ai-module）
├── vocab-module.js（依赖utils、constants）
└── graph-module.js（依赖utils、constants）
```

## 📋 重构进度

| 模块 | 状态 | 说明 |
|------|------|------|
| constants.js | ✅ 已完成 | 所有常量已拆分 |
| utils.js | ✅ 已完成 | 所有纯工具函数已拆分 |
| ai-module.js | ✅ 已完成 | AI聊天、功能增强、反馈、音效 |
| speech-module.js | ✅ 已完成 | 语音输入 |
| vocab-module.js | 🚧 待完善 | 单词本、复习系统、学习计划 |
| graph-module.js | 🚧 待完善 | 图谱可视化、布局、碰撞 |
| app.js重构 | 🚧 待完善 | 主入口整合 |

## 🎯 模块化的好处

1. **职责单一**：每个模块只做一件事，改图谱只动graph-module.js
2. **易于维护**：出问题好定位，哪个模块出问题就看哪个文件
3. **减少隐形bug**：模块间通过明确的接口通信，不会不知不觉产生冲突
4. **多人协作**：不同人可以改不同文件，不会冲突
5. **代码复用**：工具函数和常量可以在多个模块间复用
6. **易于测试**：每个模块可以独立测试

## 📝 使用说明

### 当前状态
目前已完成常量、工具函数、AI模块、语音模块的拆分。单词本模块和图谱模块的骨架已创建，后续会逐步把app.js里的代码移到对应的模块里。

### 引入顺序
在index.html里按以下顺序引入：
```html
<script src="js/constants.js"></script>
<script src="js/utils.js"></script>
<script src="js/api.js"></script>
<script src="js/ai-module.js"></script>
<script src="js/speech-module.js"></script>
<script src="js/vocab-module.js"></script>
<script src="js/graph-module.js"></script>
<script src="js/app.js"></script>
```

### 后续计划
1. 把单词本相关代码从app.js移到vocab-module.js
2. 把图谱相关代码从app.js移到graph-module.js
3. 重构app.js为纯主入口，只做数据定义和模块整合
4. 全面测试，确保功能正常
