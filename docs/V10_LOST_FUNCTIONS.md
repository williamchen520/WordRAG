# T4 · 盘点 V10 丢失的 126 个函数

> 产出日期：2026-10-16 11:10　|　执行：WorkBuddy　|　类型：**纯分析，未改任何业务代码**
> 对应交接板任务卡：`docs/HANDOFF.md` → 「2 待办队列」→ T4
> 上游背景：`main` 分支历史提交 `abe8978`「V10.58.0 记忆曲线进阶完整版」

---

## 0. 一句话结论

**126 这个数字准确。** 但「丢失」要拆成两层看：

| 分类 | 数量 | 含义 |
|---|---|---|
| **已被新实现覆盖** | **103** | 名字没了，能力还在（改名 / 重写 / 被响应式模板取代）。**不需要补，也不该照着旧代码补。** |
| **真·能力缺失** | **23** | 前端确实没有对应能力。其中 **7 项建议补（①⑤④ 已全部完成）**、**9 项待你拍板**（② 6 项仍待定 / ④ 3 项已完成）、**7 项建议不补**。 |

**最值得补的三件事**（成本低、价值明确）—— **三件都已完成**：
1. ✅ **图谱导出 PNG / JSON**（`exportPNG` / `exportJSON`）—— 画完图谱没法保存、没法分享。
   **已于 V11.20 完成**（工具栏「⬇ 图片」「⬇ 数据」）。
2. ✅ **AI 学习建议 + AI 记忆提示 + AI 错词分析**（5 个函数）—— 后端 `/api/ask` 早就通了，
   纯前端接线即可，而且和 V11.14 报告天然衔接。**已于 V11.21 完成**
   （`frontend/vue_latest/js/ai-advice-module.js`）。
   ⚠️ 注意：旧实现靠 `w.difficulty === 'hard'` 挑难词，而 V11 数据结构里**没有 `difficulty` 字段**，
   照抄会永远显示「0 个难词」—— 新版全部改用 `getStudyReport()` + `quizResults`。
3. ✅ **每日学习计划页**（`getStudyPlan` / `saveStudyPlan` / `renderDailyPlan`）——
   词表有 `planDays` / `wordsPerDay` 却没人把它们变成"今天该学什么"。
   **已于 V11.22 完成**（`frontend/vue_latest/js/plan-module.js`，用户拍板**并入单词本**，
   作为子标签「📅 每日计划」）。
   ⚠️ 注意：`renderDailyPlan` 是"渲染"函数，Vue 版**不照搬** —— 由响应式模板 + `getDailyPlan()` 取代；
   这是本清单里「被响应式模板取代」那一类的又一例（**别去找一个叫 renderDailyPlan 的函数**）。
   顺带修掉三处口径缺陷（每日配额退化成每批配额等），详见 `VERSION_HISTORY.md` V11.22 段。

---

## 1. 统计方法（可复现）

```bash
# 取出「归档版有、当前 Vue 版没有同名实现」的函数名
# 判据 A：function name(          （函数声明）
# 判据 B：var|let|const name = function   （函数表达式）
cd /f/etymology-rag && venv_rag/Scripts/python.exe - <<'EOF'
import io, re, os
PATS=[re.compile(r'\b(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\('),
      re.compile(r'\b(?:var|let|const)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?function\b')]
OLD='archive/static_old/js'; NEW='frontend/vue_latest/js'
def get(p):
    s=io.open(p,encoding='utf-8',errors='replace').read(); o=[]
    for pat in PATS: o+=pat.findall(s)
    seen=set(); return [n for n in o if not (n in seen or seen.add(n))]
new=set()
for f in os.listdir(NEW):
    if f.endswith('.js'): new|=set(get(f'{NEW}/{f}'))
for f in ['ai-chat.js','explain-panel.js','graph-core.js','layout-utils.js',
          'quiz-studyplan.js','report-advice.js','wordbook.js']:
    m=[n for n in get(f'{OLD}/{f}') if n not in new]
    print(f, len(m), ', '.join(m))
EOF
```

**口径说明（为什么是 126）：**

- 只统计真函数定义，**不含**对象字面量 `{ key: function(){} }` 与箭头函数。
  若把这两类也算进来是 130（多出的 4 个是布局配置属性，不是函数）。
- 7 个归档文件共定义 **145** 个函数，其中 **127** 个在当前 Vue 前端找不到同名实现；
  去重（`jumpToWord` 在 `explain-panel.js` 与 `report-advice.js` 各出现一次）后 **126**。
- ⚠️ **「没有同名词」≠「能力丢失」。** 本清单的判定只负责回答「哪些名字消失了」；
  是否真丢能力，靠第 3 节的**语义逐条对照**——这一步是人工做的，也是本清单的主要价值。

各归档文件函数总数与缺失数：

| 归档文件 | 定义函数 | 无同名实现 |
|---|---:|---:|
| `wordbook.js` | 44 | 39 |
| `graph-core.js` | 36 | 29 |
| `layout-utils.js` | 20 | 17 |
| `explain-panel.js` | 16 | 15 |
| `quiz-studyplan.js` | 14 | 13 |
| `ai-chat.js` | 10 | 9 |
| `report-advice.js` | 5 | 5 |
| **合计** | **145** | **127 → 去重 126** |

---

## 2. 当前 Vue 前端的函数定义规模（对照）

| 模块 | 函数数 | 职责 |
|---|---:|---|
| `app.js` | 48 | 调度 + 搜索 / 单词详情 / 双语翻译 / 导入 |
| `graph-module.js` | 36 | 图谱渲染 / 碰撞 / 布局 / 筛选 |
| `vocab-module-v2.js` | 30 | 单词本 / 词表 Deck / SM-2 / 曲线 |
| `vocab-sync.js` | 16 | 后端同步 |
| `ai-module.js` | 11 | AI 问答 |
| `family-module.js` | 11 | 词族（V11.17） |
| `quiz-module.js` | 10 | 主动回忆测验（V11.13） |
| `utils.js` | 10 | 通用工具 |
| `api.js` | 5 | 接口封装 |
| `speech-module.js` | 3 | 语音识别 |
| `report-module.js` | 3 | 学习报告（V11.14） |
| `morphology-module.js` | 2 | 构词法 |
| **合计** | **185（去重 184）** | |

**关键事实：当前前端的函数规模（185）比归档版多出 40 个**，说明这不是一次「净丢失」——
新架构另有 40 个新函数。真正的问题不是数量，而是**少数能力在换架构时被整块漏掉**（见第 3 节）。

---

## 3. 逐条对照（126 项全表）

图例：✅ = 已被新实现覆盖（**不必补**）　❌ = 真·能力缺失（编号见第 4 节）　🟡 = 覆盖但形态不同

### 3.1 `wordbook.js` —— 39 项，**38 项已覆盖**（旧版最"沉"的一簇，反而迁得最干净）

| 旧函数 | 判定 | 现代对应物 |
|---|---|---|
| `getVocabSettings` / `saveVocabSettings` | ✅ | `vocabSettings` ref + `loadVocab` / `saveVocab` |
| `getVocabWords` / `saveVocabWords` | ✅ | `loadVocab` / `saveVocab`（V11.7 拆分） |
| `getCurrentStage` / `setStage` | ✅ | `changeStage` + `vocabSettings.stage` |
| `addToVocabulary` / `removeFromVocabulary` / `isInVocabulary` | ✅ | `addToVocabBook` / `removeFromVocabBook` / `isInVocabBook` |
| `toggleVocabulary` | ✅ | `addToVocab` / `removeFromVocab`（app.js） |
| `updateVocabBtnState` | ✅ | 模板 computed `isInVocabBook` |
| `calcMemoryStrength` | ✅ | `strengthOf`（report-module） |
| `calcForgetPrediction` | ✅ | `getStudyReport().forecast`（V11.14） |
| `reviewWord` | 🟡 | `markWordReviewed`（**SM-2 自适应间隔**，V11.12；旧版是固定跳级表） |
| `updateStreak` | ✅ | `markWordReviewed` 内 `streak++` / 归 1 |
| `getStatistics` | ✅ | `getVocabStats` |
| `initVocabularySystem` | ✅ | `loadVocab`（setup 时调用） |
| `updateVocabBadges` / `renderStats` | ✅ | 模板绑定 `getVocabStats()` / `getStudyReport()` |
| `openVocabModal` / `closeVocabModal` / `switchVocabTab` | ✅ | 标签页 5 + `vocabActiveTab` |
| `renderVocabList` / `removeFromVocabAndRefresh` | ✅ | 模板 `v-for` + `removeFromVocabBook` |
| `renderReviewMode` / `showReviewCard` / `showReviewAnswer` / `handleReviewResult` | 🟡 | 「今日复习」列表 + `markWordReviewed('good'\|'hard'\|'forgot')`；**UX 变了：列表内三档评分，不是卡片翻面** |
| `startQuizSetup` / `selectQuizScope` / `selectQuizCount` | ✅ | `quiz-module.js`：`startQuiz` / `pickWords` |
| `generateQuizQuestions` / `generateQuizQuestionsLocal` | ✅ | `buildQuestions` + `makeDistractors`（V11.13 另起炉灶实现） |
| `showQuizQuestion` / `selectQuizOption` / `nextQuizQuestion` / `showQuizResult` | ✅ | `currentQuestion` / `submitAnswer` / `nextQuestion` / `getQuizStats` |
| `markWrongWordsAsHard` | 🟡 | 测验错题列表「❌ 需要加强（已重置为明天复习）」 |
| **`getAIMemoryTip`** | **❌ ⑤** | 无 —— AI 记忆提示（见第 4 节） |

### 3.2 `graph-core.js` —— 29 项，**28 项已覆盖**

| 旧函数 | 判定 | 现代对应物 |
|---|---|---|
| `runPhysicsCollision` | ✅ | `runCollision` / `runCollisionLight` / `runCollisionFull` |
| `togglePhysicsMode` / `stopPhysicsLoop` | ✅ | `togglePhysics` |
| `startPhysicsLoop` / `loop` | ✅ | `runRealtimeCollision` |
| `getLayoutConfig` | ✅ | `runLayout` 内联 |
| `switchMode` / `searchFullNetwork` / `loadFullNetwork` | ✅ | `toggleFullNetwork` |
| `switchLayout` / `runLocalLayout` | ✅ | `runLayout` / `runIncrementalLayout` |
| `updateDepth` | ✅ | `setDisplayDepth` |
| `updateBreadth` | ✅ | `filterByRelation` |
| `updateMaxNodes` | ✅ | `GRAPH_CONFIG.maxFullNetworkNodes` 截断 |
| `updateFilters` | ✅ | `applyMultiRelationFilter` |
| `selectAllFilters` | ✅ | `selectAllRelations` / `clearAllRelations` |
| `initVoiceRecognition` / `processSearchVoiceResult` / `toggleVoiceInput` / `startVoiceInput` / `stopVoiceInput` | ✅ | `speech-module.js`：`initSpeechRecognition` / `toggleSearchVoice` |
| `searchWord` | ✅ | `handleSearch` |
| `loadExploreNetwork` / `expandSelectedNode` | ✅ | `expandNode` / `expandInGraph` |
| `checkOverlap` / `calcNodeSize` / `resolveNodeOverlap` / `resolveNewNodeOverlap` | ✅ | 碰撞与布局已按 Cytoscape 重写（`runCollisionLight` / `runIncrementalLayout`） |
| **`updatePerformanceMode`** | **❌ ⑥** | 无 —— 自动性能降级（见第 4 节） |

### 3.3 `layout-utils.js` —— 17 项，**9 项已覆盖**

| 旧函数 | 判定 | 现代对应物 |
|---|---|---|
| `fitView` / `relayout` / `clearGraph` | ✅ | `fitGraph` / `runLayout` / `resetGraph` |
| `loadSearchHistory` / `saveSearchHistory` | ✅ | `addToHistory` + localStorage |
| `searchFromHistory` / `clearSearchHistory` | ✅ | 历史记录列表点击 / `clearHistory` |
| `showLoading` / `showTooltip` | ✅ | `loading` 状态 ref / tooltip 样式 |
| **`exportPNG` / `exportJSON`** | **❌ ①** | 无 —— 图谱导出（见第 4 节） |
| **`isMobile` / `isTablet`** | **❌ ②** | 无 —— 移动端判定 |
| **`toggleSidebar` / `closeSidebar`** | **❌ ②** | 无 —— 移动端抽屉侧栏 |
| **`getResponsiveGraphConfig` / `initResponsive`** | **❌ ②** | 无 —— 响应式图谱配置 |

> 对照证据：归档版有 `css/responsive.css`（4 条 `@media`）+ `explain-panel.css`（1 条），
> 当前 `css/style.css` 只有 **1 条** `@media (max-width: 900px)`，只做「上下堆叠」。

### 3.4 `explain-panel.js` —— 15 项，**9 项已覆盖**

| 旧函数 | 判定 | 现代对应物 |
|---|---|---|
| `showNodeDetail` / `loadWordExplanation` | ✅ | `showNodeInfo` / `viewNodeDetail` |
| `closeDetail` | ✅ | `hideNodeInfo` |
| `updateStats` | ✅ | `updateGraphStats` |
| `navigateTo` | ✅ | `handleSearch` |
| `jumpToWord`（与 report-advice 重名） | ✅ | `quickSearch` / `handleSearch` |
| `searchWordFromExplain` | ✅ | `handleSearch` |
| `toggleRelGroup` | ✅ | `toggleRelationTagPanel` |
| `toggleExplainPanel` | ✅ | 节点详情面板显隐由 `hideNodeInfo` + 模板控制 |
| **`updateBreadcrumb`** | **❌ ③** | 无 —— 面包屑导航 |
| **`initExplainPanelResize` / `getEventY` / `startExplainResize` / `moveExplainResize` / `endExplainResize`** | **❌ ⑦** | 无 —— 面板拖拽调整高度 |

### 3.5 `quiz-studyplan.js` —— 13 项，**8 项已覆盖**

| 旧函数 | 判定 | 现代对应物 |
|---|---|---|
| `shuffleArray` | ✅ | `shuffle`（quiz-module） |
| `showImportPage` / `selectImportCount` / `startImport` | ✅ | 导入面板（模板）+ `confirmImport` / `importWordsFromText`（V11.9） |
| `handleFileImport` / `readFile` | ✅ | `handleImportFile` / `readFileAsText` / `onImportFileChange` / `onImportDrop` |
| `getCurrentDay` | ✅ | Deck 计划：`planDays` / `wordsPerDay` / `targetDate`（V11.10） |
| `getTodayReviewWordsForPlan` | ✅ | `getTodayReviewWords` |
| **`getStudyPlan` / `saveStudyPlan` / `renderDailyPlan`** | **✅ ④** | **V11.22 已完成** → `plan-module.js` 的 `getStudyPlan` / `saveStudyPlan` / `getDailyPlan`（`renderDailyPlan` 由响应式模板取代，未单独提供同名函数） |
| **`showWrongAnalysis` / `analyzeWrongWords`** | **❌ ⑤** | 无 —— AI 错词分析 |

### 3.6 `report-advice.js` —— 5 项，**3 项已覆盖**

| 旧函数 | 判定 | 现代对应物 |
|---|---|---|
| `renderReport` | ✅ | `getStudyReport` + 报告页模板（V11.14） |
| `markdownToHtml` | ✅ | `formatAIAnswer`（app.js） |
| `jumpToWord` | ✅ | `quickSearch` |
| **`showStudyAdvice` / `generateStudyAdvice`** | **❌ ⑤** | 无 —— AI 学习建议 |

### 3.7 `ai-chat.js` —— 9 项，**9 项全部已覆盖**

| 旧函数 | 判定 | 现代对应物 |
|---|---|---|
| `toggleAIChat` | ✅ | 模板面板显隐 |
| `sendQuestion` | ✅ | `sendAIQuestion` |
| `addMessage` | ✅ | `aiMessages` 响应式数组 |
| `formatAnswer` | ✅ | `formatAIAnswer` |
| `initAiVoiceRecognition` / `processAiVoiceResult` | ✅ | `initSpeechRecognition` |
| `toggleAiVoiceInput` / `startAiVoiceInput` / `stopAiVoiceInput` | ✅ | `toggleAIVoice` |

---

## 4. 真缺失的 23 项 —— 处置建议

### 建议补（7 项 —— ①⑤④ 已全部完成）

| # | 项目 | 旧函数 | 成本 | 为什么值得 |
|---|---|---|---|---|
| **①** | ✅ **已完成（V11.20）** **图谱导出 PNG / JSON** | `exportPNG` `exportJSON` | ~~低~~ | 画完图谱**没法保存/分享**，这在学术工具里是硬伤。已实现：工具栏「⬇ 图片」「⬇ 数据」+ 提示条；JSON 只导业务字段（不用 `cy.json()` 的内部结构）；空图/未初始化不产出空文件。见 `VERSION_HISTORY.md` V11.20 段 |
| **⑤** | ✅ **已完成（V11.21）** **AI 学习建议 + 记忆提示 + 错词分析** | `showStudyAdvice` `generateStudyAdvice` `getAIMemoryTip` `showWrongAnalysis` `analyzeWrongWords` | ~~低–中~~ | 后端 `/api/ask` 早已可用，**未改任何后端代码**。已实现：报告页「🤖 AI 诊断与建议」（学习建议 / 错词分析）+ 三个单词列表的「💡 记忆」行内提示；AI 未启用 / 单词本为空 / 无错词 / 后端非 2xx / 断网一律不渲染内容，只说明原因。见 `VERSION_HISTORY.md` V11.21 段 |
| **④** | ✅ **已完成（V11.22）** **每日学习计划页** | `getStudyPlan` `saveStudyPlan` `renderDailyPlan` | ~~低–中~~ | 用户 2026-10-16 12:26 拍板：**补，并入单词本**（子标签「📅 每日计划」，不独立成页）。已实现：计划设置（改每天新词数，反推计划天数/目标日）+ 今日任务清单（新词「✓ 学会了」/ 复习「😊😐😵」/ 逾期天数）+ 规则型提示（逾期/断更/落后/掌握率）。**不编数字、不调 AI**。见 `VERSION_HISTORY.md` V11.22 段 |

### 待你拍板（9 项 —— ④ 3 项已于 V11.22 完成，表内只剩 ② 6 项）

| # | 项目 | 旧函数 | 决策点 |
|---|---|---|---|
| **②** | **移动端 / 响应式** | `isMobile` `isTablet` `toggleSidebar` `closeSidebar` `getResponsiveGraphConfig` `initResponsive` | ⏸ **已搁置（2026-10-17 05:3x 用户拍板：「暂时不开发这个功能，功能完善后再考虑这个问题」）**。**取决于你是否要在手机/平板上用。** 归档版有独立 `responsive.css`（**300 行 / 4 条媒体查询**：`max-width:1024` 平板、`max-height:580px + orientation:landscape` 横屏矮屏、`max-width:640` 手机、`max-width:480` 小屏）+ 移动抽屉侧栏；现版**只剩 1 条**（`frontend/vue_latest/css/style.css:2331` 的 `@media (max-width:900px)`，只做竖排）。**如果你只在桌面用，这 6 项可以不补**（已记为「环境决定」，**不是缺陷**）—— 这也是当前生效的结论 |

### 建议不补（7 项）

| # | 项目 | 旧函数 | 不补的理由 |
|---|---|---|---|
| **⑥** | 图谱自动性能降级 | `updatePerformanceMode` | 与现有 `maxFullNetworkNodes` **截断策略功能重叠**；大图已经会提示「建议用探索式模式」 |
| **③** | 面包屑导航 | `updateBreadcrumb` | 锦上添花。图谱已有「探索式展开 + 节点详情」，面包屑属体验优化，非刚需 |
| **⑦** | 关系面板拖拽调整高度 | `initExplainPanelResize` `getEventY` `startExplainResize` `moveExplainResize` `endExplainResize` | 5 个函数只为「拖拽改高度」。用 CSS `resize` 或固定高度即可，不值得迁移旧实现 |

> 核对：①2 + ②6 + ③1 + ④3 + ⑤5 + ⑥1 + ⑦5 = **23** ✅（其中「建议补」①+⑤ = 7 项，
> 「待你拍板」②+④ = 9 项，「建议不补」③+⑥+⑦ = 7 项）

---

## 5. 为什么不建议照着旧代码「搬回来」

这是本清单最重要的结论，写给下一班：

1. **旧的渲染类函数（约 60 个 `renderXxx` / `showXxx`）在 Vue 里是负资产。**
   它们直接 `document.getElementById(...).innerHTML = ...`，与响应式模型冲突。
   搬回来等于把 Vue 的响应式拆掉，是**倒退**。
2. **旧的 localStorage 封装已被更好的方案取代。**
   `getVocabWords` / `saveVocabWords` 那套只写本地；现在是 `loadVocab`/`saveVocab`
   **+ 后端持久化（V11.11 `vocab-sync.js`）**，跨设备可用。
3. **旧的部分算法已被更优实现替换。**
   `reviewWord`（固定跳级表 `[1,2,4,7,15]`）→ `markWordReviewed`（**SM-2 自适应**，V11.12），
   后者按 `ef` 动态算间隔，是严格更优的算法。
4. **真正该做的只有第 4 节那 10 项**——它们是**能力缺口**，不是实现差异。

---

## 6. 建议的下一步

按「成本低 + 价值明确」排序：

1. ~~**①图谱导出 PNG/JSON**~~ —— ✅ **已于 V11.20 完成**（图例见第 4 节）。
2. ~~**⑤ AI 学习建议 + 记忆提示 + 错词分析**~~ —— ✅ **已于 V11.21 完成**。
3. **②移动端** —— ⏸ **已搁置（2026-10-17 05:3x，用户原话：「暂时不开发这个功能，功能完善后再考虑这个问题」）**。
   即「现阶段只在桌面用」；**不是缺陷**。要补时从这里捡起 —— 第 4 节「待你拍板」表的 ② 行。
4. ~~**④每日计划页**~~ —— ✅ **已于 V11.22 完成**（用户拍板：**并入单词本**，子标签「📅 每日计划」）。
   剩下 **②移动端响应式 6 项** —— **已于 2026-10-17 05:3x 由用户搁置、暂不开发**（明细见第 4 节「待你拍板」表）。

> 本清单**未改动任何业务代码**（T4 卡明确要求纯分析）。
> 上面 4 条建议是否执行、以什么顺序执行，请你在 HANDOFF 的队列里指派。
