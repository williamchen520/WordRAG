# 词源智能 RAG 项目 - 完整项目包

**版本：V11.26**
**更新日期：2026-10-16**
**项目状态：测试通过，稳定运行**
**开发分支：`feature/morphology-databases`（本仓库默认分支）**
> ⚠️ 本仓库的开发主线是 `feature/morphology-databases` 分支，所有 V11.x 代码都在这条分支上；
> `main` 分支仅保留最初的 LICENSE 提交，不含项目代码。

## 🤝 协作方式（人 + WorkBuddy + VS Code/CodeBuddy）

三个角色通过**仓库里的文件**协作，不依赖任何一边的聊天记录：

| 文件 | 作用 |
|---|---|
| **`AGENTS.md`** | 给所有 AI 助手的通用契约：硬约束、开工/收工流程、防卡死规则、已知坑。**开工必读。** |
| **`docs/HANDOFF.md`** | 交接板：当前状态、文件锁、待办任务卡、交接日志。**领活和交活都在这里。** |
| **`docs/VERSION_HISTORY.md`** | 版本历史，也是给新会话看的上下文地图（省得通读代码）。 |
| **`tests/test_vocab_sync.py`** | 同步后端的验收标准（16 项），两边跑同一条命令、看同一份结果。 |
| **`tests/test_translate_contract.py`** | 翻译接口的验收标准（14 项）：**失败绝不能把英文原文当译文返回**。V11.19 修的「英文翻译不出中文」就钉在这里。 |
| **`tests/verify_frontend_headless.js`** | 前端无头运行时验证（**18 节**）：不用浏览器就跑 `setup()`，抓白屏类问题，并验曲线/测验/报告/词族/翻译失败态/图谱导出/AI 建议/**每日计划**/**收藏并入单词本**/**词表导入导出（含往返一致）**/**本地存储形态（含坏数据下重启不白屏）**的真实产出。 |
| **`tests/_falsify_v1126.py`** | 假绿检验：把每处修复逐个改坏，确认断言**真的会红**，再按 md5 还原。测试通过本身不构成证据 —— 改坏了还全绿就说明测的是替身不是代码。 |

> ⚠️ 无头验证用的 Vue 桩**不能给真实 API 一个静默 noop**（V11.23 的教训：桩里的 `watch: () => noop` 让所有 watch 驱动的逻辑从未被测过，测试却一直绿）。改动桩时请照 §6 的判据自查。
| **`docs/V10_LOST_FUNCTIONS.md`** | V10→V11 换架构时丢失的 126 个函数的盘点：103 项已被新实现覆盖、**23 项真缺失**（7 项建议补中 **①⑤ 已完成**）。**动手补功能前先读这份，避免重复实现或照旧代码倒退。** |

分工：**WorkBuddy** 做跨文件分析、文档、一次性生成完整新模块；**VS Code + CodeBuddy** 做浏览器实机验证与 UI 微调；**人** 做决策与验收。

---

## 📋 项目概述

本项目是一个基于词源学的英语词汇智能学习系统，核心思想是：

> **数据质量 > 模型能力**
> 
> 先把英语词汇知识高度结构化（100多个分类槽 + 统一索引 + 倒排索引），再用大模型来组织和呈现知识，而不是让大模型去"理解"和"产生"知识。

### 核心设计思路

1. **三个数据库保持独立**：Wiktionary（词源/词素/屈折变化）、WordNet（同义词/反义词/上下位）、Kaikki（翻译/释义/例句），不合并，统一检索层做整合
2. **100多个分类槽**：按语言学的形态变化规律，把单词分成100多个分类槽，建立索引和倒排索引
3. **AI只负责组织语言**：大模型（通义千问）基于数据库的准确数据，生成构词法分析、词源故事、记忆法推荐等，不产生事实性内容
4. **知识图谱可视化**：用Cytoscape.js实现单词关系网络的可视化，支持探索式点击展开

---

## 📁 项目目录结构

```
词源智能RAG_完整项目包_V11.7/
├── README.md                          ← 本文件（项目总说明）
├── 数据处理脚本/                       ← 从原始数据到统一数据库的完整处理流程
│   ├── extract_wiktionary_english.py  ← 提取Wiktionary英语数据
│   ├── extract_kaikki_relations.py    ← 提取Kaikki关系数据
│   ├── integrate_wordnet.py           ← 整合WordNet数据
│   ├── integrate_etymology_db.py      ← 整合词源数据库
│   ├── build_unified_db.py            ← 构建统一数据库
│   ├── build_vocabulary_db.py         ← 构建词汇数据库（单线程）
│   ├── build_vocabulary_db_multi.py   ← 构建词汇数据库（多线程）
│   ├── build_unified_index.py         ← 构建统一索引（v1）
│   ├── build_unified_index_v2.py      ← 构建统一索引（v2优化版）
│   ├── build_morpheme_index.py        ← 构建词素索引
│   ├── build_derivation_index.py      ← 构建派生词索引
│   ├── build_vocabulary_network_index.py ← 构建词汇网络索引
│   ├── extract_ambiguous_samples.py   ← 提取歧义样本
│   └── check_derivation_fields.py     ← 检查派生词字段
├── 查询引擎/                           ← 统一查询引擎
│   ├── unified_query_engine.py        ← 统一查询引擎（v1）
│   ├── unified_query_engine_v2.py     ← 统一查询引擎（v2优化版）
│   ├── unified_query_engine_db.py     ← 基于数据库的查询引擎
│   ├── vocabulary_db_query.py         ← 词汇数据库查询（单线程）
│   └── vocabulary_db_query_multi.py   ← 词汇数据库查询（多线程）
├── 词素处理/                           ← 词素提取与语义路由
│   ├── morpheme_extractor.py          ← 词素提取器
│   ├── morpheme_annotator.py          ← 词素标注器
│   ├── morpheme_semantic_router.py    ← 词语义路由器
│   └── bitmap_index.py                 ← 位图索引
├── Web服务/                            ← Flask Web API服务
│   ├── web_api.py                      ← Web API主程序（V10.46.0）
│   ├── app.py                          ← Flask应用初始化
│   ├── ai_helper.py                    ← AI助手（构词法分析、词源故事等）
│   └── __init__.py                     ← 包初始化
├── 前端/                               ← 前端代码
│   ├── MODULE_ARCHITECTURE.md         ← 前端模块架构说明
│   ├── static旧版/                     ← 旧版前端（原生JS，V10.42之前）
│   │   ├── index.html
│   │   ├── css/                        ← 样式文件
│   │   ├── js/                         ← JavaScript文件
│   │   └── *.js                        ← Cytoscape等第三方库
│   └── vue最新版/                      ← 最新版前端（Vue 3 + 模块化，V10.104.22）
│       ├── index.html                  ← 主页面
│       ├── css/style.css               ← 样式文件（约4000行）
│       ├── img/                        ← 图片资源（博识尊图标等）
│       └── js/                         ← JavaScript模块
│           ├── app.js                  ← 主应用（约1500行，图谱委托给graph-module）
│           ├── graph-module.js         ← 图谱模块（约1700行，思维导图布局+碰撞+交互）
│           ├── ai-module.js            ← AI助手模块（约777行，摩斯码音效+对话）
│           ├── speech-module.js        ← 语音输入模块（约217行）
│           ├── vocab-module-v2.js      ← 单词本模块（约861行，艾宾浩斯复习）
│           ├── api.js                  ← API调用封装
│           ├── constants.js            ← 常量定义（颜色、关系类型等）
│           └── utils.js                ← 工具函数
├── 文档/                               ← 项目文档
│   ├── README.md                       ← 项目说明
│   ├── README_web.md                   ← Web服务说明
│   ├── README_完整项目介绍.md           ← 完整项目介绍
│   ├── AI功能使用说明.md                ← AI功能使用说明
│   ├── VERSION_HISTORY.md              ← 版本历史
│   └── POSTGRESQL_SETUP.md             ← PostgreSQL设置说明
├── 配置/                               ← 配置文件
│   ├── requirements.txt                ← Python依赖
│   ├── requirements_web.txt            ← Web服务依赖
│   └── start_web.sh                    ← 启动脚本
├── 测试脚本/                           ← 测试脚本
│   ├── test_vocabulary_db.py           ← 词汇数据库测试
│   ├── test_morpheme_index.py          ← 词素索引测试
│   ├── test_derivation_index.py        ← 派生词索引测试
│   └── test_vocabulary_network.py      ← 词汇网络测试
├── 规则文件/                           ← 分类槽规则文件
│   ├── morpheme_variant_rules.json     ← 词素变体规则（78个形态变化规则）
│   └── unbreakable_words.json          ← 不可拆分单词列表
└── 工具脚本/                           ← 辅助工具
    └── 统计单词分类标签.py              ← 统计每个单词的分类标签数量
```

---

## 🚀 快速开始

### 环境要求

- Python 3.8+
- 依赖包：见 `配置/requirements.txt` 和 `配置/requirements_web.txt`

### 安装依赖

```bash
pip install -r 配置/requirements.txt
pip install -r 配置/requirements_web.txt
```

### 启动Web服务

```bash
cd Web服务
python3 web_api.py \
  --db ./data/unified_db/vocabulary.db \
  --port 5000 \
  --api-key sk-你的通义千问API密钥
```

### 访问前端

- 最新版（Vue）：http://localhost:5000/vue/index.html
- 旧版（原生JS）：http://localhost:5000/index.html

---

## 📊 数据处理流程

从原始数据到最终数据库的完整流程：

```
原始数据（三个独立数据源）
    │
    ├── Wiktionary数据 → extract_wiktionary_english.py → 词源/词素/屈折变化
    ├── WordNet数据 → integrate_wordnet.py → 同义词/反义词/上下位
    └── Kaikki数据 → extract_kaikki_relations.py → 翻译/释义/例句
    │
    ▼
统一数据库构建（build_unified_db.py / build_vocabulary_db.py）
    │
    ├── 三个数据库保持独立，不合并
    ├── 统一检索层做整合
    └── 建立统一索引 + 倒排索引
    │
    ▼
词素处理（morpheme_extractor.py / morpheme_annotator.py）
    │
    ├── 提取词素（前缀/后缀/词根）
    ├── 标注词素含义和来源
    └── 建立词素索引
    │
    ▼
最终数据库（vocabulary.db，约4GB，238万单词 / 464万关系）
    │
    ├── words表：单词信息（释义、例句、词源、词素等）
    ├── relations表：单词关系（同义词、反义词、派生词等）
    └── relation_categories表：关系分类
```

---

## 🎯 核心功能

### 1. 单词查询与知识图谱
- 模糊搜索单词
- 查询单词完整信息（释义、例句、词源、词素等）
- 单词关系网络可视化（Cytoscape.js）
- 探索式点击展开（单击展开子节点，双击变中心词）
- 思维导图布局（按关系类型分组，从右往左扩展）
- 实时碰撞防重叠
- 六度分隔理论限制（最大深度6层）

### 2. AI智能助手（通义千问）
- 构词法分析（基于分类槽规则）
- 词源故事生成（双语）
- 单词记忆法推荐
- 智能例句生成
- 词义消歧
- 同义词近义词辨析
- AI复习助手
- AI出题测试
- AI错词分析与学习建议

### 3. 单词本与艾宾浩斯复习系统
- 自定义学习计划（单词量、天数、每日新词量）
- 艾宾浩斯记忆曲线复习
- 批量导入单词（TXT文件，一行一个）
- 随机打乱分配（不按字母顺序）
- 多计划管理（周计划/章节计划，每个计划独立运行）
- 学习统计与遗忘预测
- 学习报告生成

### 4. 其他功能
- 语音输入（手动控制启停）
- 单词发音（浏览器原生speechSynthesis）
- 双语翻译（英文→中文）
- 意见反馈表
- 图谱导出为PNG图片
- 手机端响应式适配（横屏优化）

---

## 📈 版本演进

### 核心版本节点

| 版本 | 主要功能 |
|------|---------|
| V10.1 - V10.40 | 数据处理、数据库构建、查询引擎、基础Web服务 |
| V10.41 | 完整项目备份，推送到Gitee |
| V10.42 | AI智能问答功能 |
| V10.43 | 词源故事生成 |
| V10.44 | 构词法分析功能 |
| V10.45 | 语音输入功能 |
| V10.46 | AI问答+语音输入整合，Prompt深度强化，Few Shot示例 |
| V10.47 - V10.51 | 同义词辨析、记忆法推荐、智能例句、词义消歧 |
| V10.52 - V10.58 | 单词本复习系统、AI复习助手、AI出题、批量导入、错词分析、记忆曲线进阶、遗忘预测 |
| V10.59 | 手机端响应式适配（横屏优化） |
| V10.60 | 前端模块化拆分 |
| V10.61 - V10.77 | 图谱交互优化、多选筛选、短语拆分、碰撞增强、配色优化、博识尊图标、摩斯码音效、双语翻译 |
| V10.78 - V10.100 | 前端深度优化、图谱模块完整提取、关系词词条式展示、学习模块重写 |
| V10.101 - V10.104 | 思维导图布局、跨层级边、关系图例、框选多选、构词法分析倒查规则设计 |
| **V11.0** | **多源联合检索架构（五源：kaikki / wordnet / etymology_db / unimorph / morpholex）+ 源/分类槽/标签过滤** |
| **V11.1** | **关系过滤侧栏（始终显示五源 + 分类槽组合过滤）+ 本地 Ollama qwen2.5 替代通义千问** |
| **V11.2** | **AI 引用来源 + 构词法分析 + 关系词按大类折叠（默认视图）** |
| **V11.3** | **释义默认双语（英文+中文并排，零点击）+ 例句默认折叠（只显示 2 条，可展开）** |
| **V11.4** | **AI 深度分析基于数据库内容（禁止编造、结论可追溯）+ 图谱背景去掉点阵改纯白** |
| **V11.5** | **AI 回答严格性加强：禁止用通用知识补位（标注也不行）、禁止推测，数据库没有就直说「数据库中没有相关信息」** |
| **V11.6** | **构词法分析接入统一严格性 prompt（修复 /api/analyze_morphology 编造）+ 详情页新增「🔬 构词法分析」面板** |
| **V11.7** | **前端模块化拆分：app.js（3343 行单体）拆成 9 个文件** |

### 当前最新版本

**V11.7**（前端 + 后端统一版本号）

- AI 回答：每个数据点用 `[n]` 形式引用，文末自动补「引用来源」段，响应体新增 `citations[]` 列表
- AI 构词法：响应体新增 `morphology{}`，融合 morpholex 词素切分 + variant_rules 前后缀识别
- 前端：关系词默认按大类折叠（📂 按大类），可切换为按类型（🗂）或按数据源（📚）
- 释义：默认双语，英文释义后紧跟中文翻译（并排显示），打开详情即生效，无需点按钮
- 例句：默认只显示前 2 条，标题栏「展开全部例句 ▼」或底部「还有 N 条例句...点击展开」可展开全部
  （折叠时只翻译可见的 2 条，展开后才补翻剩余，避免一进页面就打十几个翻译请求）
- AI 深度分析：回答严格基于数据库检索到的内容（释义 / 例句 / 关系 / 词素切分 / 词源）
- AI 严格性（V11.5）：数据库没有的内容一律回答「数据库中没有相关信息」；
  禁止推测（"据推测""可能"），禁止用通用知识补位（标注「以下为AI通用知识」也不行）
- 构词法分析（V11.6）：详情页「🔬 构词法分析」面板，点按钮触发，
  基于词素切分 / 派生关系 / 分类槽数据分析；与 AI 问答区分，是专用分析
- 前端模块化（V11.7）：`js/` 下 9 个文件 —— constants / utils / api /
  vocab-module-v2 / speech-module / ai-module / morphology-module / graph-module / app，
  模块以 `window.createXxxModule(ctx)` 工厂模式提供，主入口 app.js 只做整合
- 图谱背景：移除点阵（dots）图案，改为纯白
- 修复 V11.1 遗留 bug：`/api/translate` 的守卫仍要求 `api_key`，切到本地 Ollama 后恒为 False，
  导致 AI 翻译一直没生效、句子原样返回英文；改为只判断 `AI_HELPER is not None`
- 兼容：旧的 AI 字段（answer/keywords/...）全部保留，前端不读 citations/morphology 也不报错

---

## 🔧 技术栈

### 后端
- **语言**：Python 3.8+
- **Web框架**：Flask
- **数据库**：SQLite（约4GB，238万单词 / 464万关系 / 485万分类槽）
- **AI模型**：通义千问（qwen-turbo）
- **索引**：统一索引 + 倒排索引 + 位图索引 + 分类槽索引

### 前端
- **框架**：Vue 3（CDN方式，无需构建）
- **图谱可视化**：Cytoscape.js + fcose布局
- **样式**：原生CSS（约4000行）
- **语音**：浏览器原生Web Speech API + speechSynthesis
- **音效**：Web Audio API（摩斯码+电流声）

### 设计原则
- 五个数据源保持独立，不合并，统一检索层做整合（V11.0 架构）
- 数据质量 > 模型能力
- AI只负责组织语言，不产生事实性内容
- 前端模块化拆分，职责清晰
- 渐进式优化，每版都可运行

---

## 📝 项目经验总结

### 时间分配
- 数据处理和架构重构：7-10天（70%）
- 检索引擎和图谱：2天（20%）
- AI对接和前端：1天（10%）

### 核心经验
1. **数据质量决定系统上限**：花7-10天处理数据，AI对接只花了半天
2. **代码质量 > 功能数量**：花2-3天重构代码，后续开发更快更稳
3. **竞品调研 > 闭门造车**：多参考优秀的同类产品，少走弯路
4. **前期规划 > 后期补功能**：一开始就规划好所有功能，不要边做边加
5. **简单想法 + 竞品参考**：战略上创新，战术上参考，两者结合

### 踩过的坑
1. **强行合并三个数据库**：丢失40%特色字段，准确度从96%降到59% → 改成保持独立，统一检索层整合
2. **前端代码杂糅**：app.js膨胀到4000多行，维护困难 → 渐进式模块化拆分
3. **用分类槽给单词分类（正查）**：误匹配多，效率低 → 改成倒查规则（从词素查规则）
4. **LoRA微调**：花了七八个小时付费，效果有限因为数据本身质量差 → 转而优化数据结构

---

## 📄 许可证

本项目仅供学习和研究使用。

---

## 📞 相关链接

- Gitee仓库：https://gitee.com/williamsucas/etymology-rag.git（V10.41.0）
- 项目备忘录：`项目备忘录_博客论文与医学智能体.md`

---

**愿此行，终抵群星。**
