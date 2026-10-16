# 词源智能 RAG —— 基于词源学的英语词汇学习系统

**版本：V11.26**　|　**更新日期：2026-10-16**　|　**开发分支：`feature/morphology-databases`（本仓库默认分支）**

> ⚠️ 本仓库的**开发主线是 `feature/morphology-databases`**，所有 V11.x 代码都在这条分支上；
> `main` 分支仅保留最初的 LICENSE 提交，**不含项目代码**，永不改动。

---

## 0. 一句话与核心思想

把英语词汇知识**高度结构化**（五个语料源 + 统一索引 + 分类槽 + 词素/派生/词族索引），
**再**让大模型去组织和呈现知识 —— 而不是让大模型去"理解"和"生成"知识。

> **数据质量 > 模型能力。**
> AI 只负责组织语言，**不产生事实性内容**：数据库里没有的，就直说「数据库中没有相关信息」，
> 禁止推测、禁止用通用知识补位（连标注「以下为 AI 通用知识」也不行）。

规模：**约 2.9 万行**（前端 1.3 万 / 数据构建 0.7 万 / 服务层 0.4 万 / 词素 0.2 万 / 测试 0.2 万 / 工具 0.07 万）。
形态：**模块化单体** —— 一个仓库、一个进程、一个前端（单人开发，不上微服务）。

---

## 1. 快速开始

### 1.1 环境要求

- **Python 3.8+**（本仓库自带的虚拟环境 `venv_rag/` 已装好 flask，推荐直接用）
- **Ollama**（V11.1 起 AI 功能全部走本地模型，不再需要通义千问 API Key）
- 前端无构建步骤：Vue 3 + Cytoscape.js 通过 CDN 引入，改完刷新即可

```bash
pip install -r config/requirements.txt
pip install -r config/requirements_web.txt
```

### 1.2 启动 Ollama（AI 依赖）

```bash
ollama serve            # 保持后台运行
ollama pull qwen2.5     # 首次拉取模型
```

> 空闲 5 分钟 Ollama 会卸载模型，**冷启动重新加载要 45~55 秒**。
> 服务端默认超时已设成 180s 并带 `keep_alive='30m'`（V11.19 修的就是这个），
> 可用环境变量 `ETYMOLOGY_TRANSLATE_TIMEOUT` 覆盖。

### 1.3 建词族索引（**首次使用必做，约 65 秒，只需一次**）

```bash
# ⚠️ cwd 是仓库根目录
./venv_rag/Scripts/python.exe web_service/word_family.py --build
#   --build 同时建两张表：family_stems（词干反查，19.2 万词干 / 88.8 万对）
#                         + word_freq（语料词频，排序主信号）
#   建完自查：--query portable
#   词频来自 data/sources/brown.zip —— 该文件在 data/ 下、不进版本库，换机器后不存在，
#   排序会自动退化为「义项数优先」（功能仍可用）。只补词频：--freq-only（约 5 秒）
```

### 1.4 启动 Web 服务

```bash
cd web_service
../venv_rag/Scripts/python.exe web_api.py \
  --db ../data/unified_db/vocabulary.db \
  --port 5000
# 可选：--ollama-url http://localhost:11434  --ai-model qwen2.5
# 可选：--user-db ../data/vocab_user.db（默认就是这个）—— 传 --user-db off 可关闭单词本后端持久化
#       --family-db ../data/word_family.db（默认）
```

> ⚠️ **cwd 是 `web_service/`，所以 `--db` 必须写 `../data/unified_db/vocabulary.db`**。
> 早期文档这里写 `<path>/vocabulary.db`，照抄会直接启动失败。
>
> 前端静态文件是 Flask **按请求读盘**的 —— 改完前端**不需要重启服务**。

### 1.5 访问

打开浏览器：**http://localhost:5000**

### 1.6 无浏览器也能验（回归命令）

```bash
node tests/verify_frontend_headless.js          # 前端无头运行时验证（18 节，能抓整站白屏）
python tests/_falsify_v1126.py                  # 假绿检验：把修复逐个改坏，确认断言真的会红
./venv_rag/Scripts/python.exe tests/test_translate_contract.py     # 翻译接口契约，14 项
./venv_rag/Scripts/python.exe tests/test_word_family.py           # 词族回归，49 项
./venv_rag/Scripts/python.exe tests/test_vocab_sync.py            # 单词本同步，16 项
./venv_rag/Scripts/python.exe tests/test_console_safety.py        # 输出编码，6 项
./venv_rag/Scripts/python.exe tests/smoke_service_startup.py      # 真启动一次服务再校验，约 10 秒
```

详见第 10 节「验证体系」。

---

## 2. 仓库结构（真实目录）

```
etymology-rag/
├── AGENTS.md                 给所有 AI 助手的通用契约（硬约束 / 开工收工流程 / 已知坑）★ 开工必读
├── README.md                 ← 本文件
├── LICENSE                   AGPL-3.0
│
├── frontend/vue_latest/      当前前端（V11.x）—— CDN Vue 3 + Cytoscape.js，无构建
│   ├── index.html            主页面（单页，四个标签页）
│   ├── css/style.css         样式（约 4,100 行）
│   ├── img/ai-icon.png
│   └── js/                   15 个模块 + app.js（见第 3 节）
│
├── web_service/              Flask 服务层（线上运行的部分）
│   ├── web_api.py            主入口：查词 / 搜索 / 翻译 / AI / 布局 / 反馈 / stats
│   ├── vocab_sync.py         蓝图：单词本同步  /api/vocab/*
│   ├── word_family.py        蓝图：词族        /api/word-family/*（同时是 CLI 建索引工具）
│   ├── ai_helper.py          LLM 调用封装（Ollama）
│   └── console_io.py         输出编码安全化（所有可执行入口必须调一次）
│
├── data_processing/          构建期：从原始数据 → 统一数据库 + 索引（离线跑）
├── morpheme_processing/      构建期：词素提取/标注/语义路由/位图索引（生成 rules/）
├── rules/                    运行时只读消费的规则：morpheme_variant_rules.json / unbreakable_words.json
│
├── tests/                    回归与验证（第 10 节）
├── tools/                    辅助脚本：init_collab.py（给新仓库一键装协作机制）、词频统计、证据页生成
├── docs/                     项目文档（第 12 节）
│
├── archive/                  遗留代码快照，**不参与任何链路，勿引用**
│   ├── static_old/           V10 旧前端（原生 JS，1.24 万行）
│   ├── query_engine/         旧查询引擎（约 0.24 万行）
│   └── app.py                旧版独立入口
│
└── data/                     数据资产（**不进版本库**，见第 5 节）
    ├── sources/              五个原始语料源 + brown.zip
    ├── unified_index_v2/     统一索引（正向 / 倒排 / 位图 / 分类）
    ├── unified_db/           主数据 vocabulary.db（约 4.2 GB）
    ├── vocab_user.db         用户单词本
    └── word_family.db        词族派生索引 + 语料词频
```

---

## 3. 前端：15 个模块 + `app.js`

前端全部走 `window.*` **全局挂载**，**不用 ES Module、不用打包器**（刻意的，因为无构建）。

### 3.1 模块表

| 模块 | 行数 | 职责 |
|---|---:|---|
| `constants.js` | 82 | 常量：复习间隔、图谱配色、关系类型、`VOCAB_SETTINGS_DEFAULTS`（默认值只留一份） |
| `utils.js` | 213 | 日期 / DOM / 颜色，以及 **文件名清洗、下载、存储形态守卫**（`readStoreJson` / `writeStoreJson`） |
| `api.js` | 101 | 后端接口封装（`fetch`） |
| `vocab-module-v2.js` | 756 | **单词本核心**：词表（Deck）、词条增删、复习调度（SM-2）、词表文本解析入口 |
| `anki-module.js` | 429 | **词表导入导出**（Anki `.txt` / CSV）+ 全仓**唯一**的词表解析器 `parseVocabText`（V11.25） |
| `speech-module.js` | 110 | 语音输入 + 单词发音（浏览器原生 Web Speech API / speechSynthesis） |
| `ai-module.js` | 320 | AI 问答、摩斯码音效、标签页切换 |
| `morphology-module.js` | 51 | 详情页「🔬 构词法分析」面板 |
| `graph-module.js` | 1,453 | 图谱：Cytoscape 初始化、思维导图布局、碰撞、交互、**导出 PNG / JSON** |
| `vocab-sync.js` | 249 | 云同步：注册 / 登录 / 推送（防抖 1.5s）/ 拉取 |
| `quiz-module.js` | 206 | 主动回忆测验（选择题 + 拼写） |
| `report-module.js` | 199 | 学习报告 `getStudyReport()`：7 天趋势 / 难词 / 记忆强度 / 进度预测 |
| `plan-module.js` | 378 | 每日学习计划（今日新词 / 复习 / 进度，口径与列表同源） |
| `ai-advice-module.js` | 324 | AI 学习建议 / 记忆提示 / 错词分析（基于真实报告数据） |
| `family-module.js` | 255 | 词族学习路径：同族词查询 + 一键加入词表 + 索引未建优雅降级 |
| `app.js` | 1,958 | **唯一的调度者**：建 ref → 创模块 → 合并 ctx → 展开 return 给模板 |

### 3.2 模块契约（唯一的模块间通信方式）

- 每个模块定义 `window.createXxxModule(ctx)`，**返回一个对象**（方法 + ref）。
- **模块之间不互相调用**，所有跨模块通信都经过 `ctx` 这个共享上下文对象。
- `app.js` 是**唯一的调度者**：创建各模块 → 把返回值合并进 `ctx` → 在 `setup()` 里展开进 `return`，
  暴露给模板（当前 **323 个名字 / 102 项关键接口**）。
- **响应式状态（ref）统一定义在 `app.js` 的 `setup()` 里**，再经 ctx 传给模块 —— 不要新建"模块自己建 ref"的路径。

### 3.3 `<script>` 顺序 = 依赖顺序（**顺序错了会 ReferenceError 白屏**）

```
constants → utils → api → vocab-module-v2 → anki → speech → ai → morphology
          → graph → vocab-sync → quiz → report → plan → ai-advice → family → app.js
```

末尾几个的顺序有实际约束：
- `plan` 要用 `vocab` 的 `countNewLearnedToday` / `getTodayNewWords` / `getTodayReviewWords` / `saveVocab`
- `ai-advice` 要用 `report` 的 `getStudyReport` 和 `ai` 的 `aiEnabled`
- `family` **必须最后创建**：它创建时就要取 `vocab` 的 `addToVocabBook` / `isInVocabBook` 和 `ai` 的 `switchTab`

### 3.4 界面结构

| 主标签页 | 内容 |
|---|---|
| 📖 单词详情 | 释义（默认双语）/ 例句（默认折叠 2 条）/ 词源 / 关系（按大类折叠）/ 🔬 构词法分析 / 🌳 词族 |
| 🤖 AI 助手 | AI 问答（带 `[n]` 引用来源）、词源故事、记忆法、例句生成、词义消歧、同义词辨析 |
| 🕐 搜索历史 | 最近查询（上限 50 条） |
| 📚 单词本 | 子页：今日 / 复习 / 📈 学习曲线 / ✍️ 测验 / 📊 学习报告 / 📅 学习计划 / 全部单词 |

---

## 4. 后端：一个主入口 + 两个蓝图

`web_api.py` 是**唯一入口**（`app.py` 是旧入口，**别用它做验收**、也别往里加东西）。
每个业务域一个 Blueprint，**在 import 时注册，失败要降级而不是让整个服务起不来**
（参考 `VOCAB_SYNC_AVAILABLE` / `WORD_FAMILY_AVAILABLE`）。

| 接口 | 说明 |
|---|---|
| `GET /` | 前端页面 |
| `GET /api/search?q=` | 模糊搜索 |
| `GET /api/word/<w>` | 单词完整信息（五源联合：`relations_by_source` / `relations_flat`） |
| `GET /api/word/<w>/metadata` · `/relations` · `/network` · `/full_network` | 元数据 / 关系 / 1 跳探索 / 全图 BFS |
| `POST /api/translate` | 双语翻译（失败返回 **503 + success:false**，绝不把英文原文当译文） |
| `POST /api/layout` | 图谱布局计算 |
| `POST /api/ask` | AI 问答（响应含 `citations[]` / `morphology{}`） |
| `POST /api/analyze_morphology` | 构词法分析（专用接口，与 AI 问答区分） |
| `GET /api/ai/status` · `GET /api/stats` | AI 可用性 / 统计 |
| `POST /api/feedback` · `GET /api/feedback` | 意见反馈 |
| `GET /api/vocab/status` · `POST /api/vocab/auth/register` · `/auth/login` · `GET /api/vocab/state` · `POST /api/vocab/sync` · `/logout` | 单词本同步（蓝图 `vocab_sync.py`） |
| `GET /api/word-family/status` · `/api/word-family/<w>?limit=20` · `/api/word-family/<w>/roots` | 词族（蓝图 `word_family.py`） |

> ⚠️ **`/api/stats` 的 version 可能合法地落后于前端版本号**：`API_VERSION` 是硬编码常量，
> 只在**后端真改了**时才递增。V11.20～V11.26 全是纯前端迭代，所以后端一直停在 **V11.19**。
> 判定端口上新旧要用**功能探针**：`/api/word-family/status` 里有没有 `"ranking":"corpus-freq"`。

---

## 5. 数据层（三个库，职责绝对不混）

### 5.1 五个原始语料源（保持独立，不合并）

| 源 | 规模 | 提供 |
|---|---|---|
| kaikki | 149.3 万词 | 翻译 / 释义 / 例句 |
| wordnet | 15.5 万词 | 同义词 / 反义词 / 上下位 |
| etymology_db | 47.4 万词 | 词源 / 派生关系 |
| unimorph | 19.0 万词 / 19.3 万条 | 屈折变化关系 |
| morpholex | 6.9 万词 / 10.6 万条 | 词素切分关系 |

### 5.2 三个运行期数据库

| 库 | 角色 | 谁写 | 能否删 |
|---|---|---|---|
| `data/unified_db/vocabulary.db`（约 4.2 GB） | **主数据**：238 万词条 / **141 万不同词形** / 464 万关系 / 485 万分类槽 | 只有 `data_processing/` 构建流程 | 可重建 |
| `data/vocab_user.db` | 用户单词本 / 词表 / 设置 | `vocab_sync.py` | 可删（**但这是用户数据！**） |
| `data/word_family.db`（约 52 MB） | 词干反查索引（19.2 万词干 / 88.8 万对）+ 语料词频（2.1 万词） | `word_family.py --build` | 可随时重建 |

> ⚠️ **`vocabulary.db` 是只读的构建产物**，**绝不允许往它写任何东西**。
> 任何新的派生数据都建**独立小库**，不要往主库加表 / 加索引。
>
> ⚠️ `words.morphemes` 这一列**名不副实**：存的是屈折变位表（forms），**不是**词素切分。
> 真正有用的同根关系在 `relations` 表的 `etymology_relation` 类型里，
> 且指向的是拉丁语中间形态（portō / portāre），**必须做词干归一才能成族**
> —— 这是踩过的大坑，详见 `word_family.py` 文件头注释。

---

## 6. 核心功能

### 6.1 查词与知识图谱

- 模糊搜索、单词完整信息（释义 / 例句 / 词源 / 词素 / 五源关系）
- 关系网络可视化（Cytoscape.js + fcose），思维导图布局（按关系类型分组，从右往左扩展）
- 探索式点击展开（单击展开子节点，双击变中心词）、实时碰撞防重叠、六度分隔限制（最大 6 层）
- 关系过滤侧栏（始终显示五源 + 分类槽组合过滤，V11.1）
- 关系词按大类折叠（默认），可切换按类型 / 按数据源（V11.2）
- **导出图谱为 PNG / JSON**（V11.20；空图**不产出空文件**）
- 释义默认双语（英中并排，零点击），例句默认折叠 2 条（V11.3）

### 6.2 AI 智能助手（本地 Ollama · qwen2.5）

- 构词法分析（专用接口 + 详情页面板）、词源故事、记忆法推荐、智能例句、词义消歧、同义词辨析
- 每个数据点用 `[n]` 引用来源，文末自动补「引用来源」段（响应体含 `citations[]`）
- **严格性**：只基于库内数据回答，没有就说「数据库中没有相关信息」，禁止推测、禁止通用知识补位

### 6.3 单词本与学习体系

- **词表（Deck）**：多学习计划并存，自动算每日配额（V11.10）
- **后端持久化**：不再只存 localStorage，换设备不丢（V11.11）
- **SM-2 自适应间隔**：每个词独立难度系数，替换固定间隔表（V11.12）
- **主动回忆测验**：选择题 + 拼写，答题结果直接反馈给间隔算法（V11.13）
- **学习报告**：7 天趋势 / 难词 TOP / 记忆强度分布 / 进度预测（V11.14）
- **艾宾浩斯学习曲线可视化**：SVG 讲清「复习 vs 不复习」的差异（V11.8）
- **每日学习计划**：今天该学什么、学多少、还剩多少，口径与列表同源（V11.22）
- **词族学习路径**：学会一个词根，一次带走一整族（V11.15 后端 / V11.17 前端 / V11.18 排序）
- **AI 学习建议 / 记忆提示 / 错词分析**：补上「学→测→诊断→建议」闭环（V11.21）
- **单一数据源**：「⭐ 收藏」已并入单词本，一个概念不再有两套存储（V11.24）

### 6.4 词表导入导出（V11.25）

- **导出**：当前范围 → Anki 可直接导入的 `.txt`（恰好两列 + 文件头，**无需改模板映射**）
  与 Excel 友好的 `.csv`（UTF-8 BOM）
- **导入**：认 Anki 文件头（`#separator` / `#html` / `#columns` / `#deck` / `#tags`）、
  特殊列（`#tags column` / `#deck column`）、引号字段、HTML 内容；**逐行自动嗅探分隔符**（兼容用户手写的混合格式）
- 空范围导出**不生成文件** + 红字警告（**失败不许伪装成成功**）

### 6.5 其他

- 语音输入（手动控制启停）、单词发音（浏览器原生 speechSynthesis）
- 双语翻译（英→中）、意见反馈
- **本地数据形态守卫**：外部数据（localStorage + 后端响应）整块进状态前先验形态；
  坏数据 → 原文备份 + 顶部横幅（不自动消失），好数据 → 原样保住（V11.26）

---

## 7. 架构与铁律

**分层**：

```
前端 frontend/vue_latest/   15 个模块 + app.js，全局挂载，无构建
服务层 web_service/         Flask，1 主入口 + 2 蓝图 + ai_helper + console_io
构建期（离线）               data_processing/（建库流水线）  morpheme_processing/ → rules/
archive/                    遗留快照，不参与链路，勿引用
数据层 data/                3 个库，职责严格分开
```

**九条数据流**（完整版见 `docs/ARCHITECTURE.md` 第 3 节）：
查词 / 单词本 / 词族 / 翻译 / AI 建议 / 每日计划 / 加入单词本 / 词表导入导出 / 外部数据入口。

**铁律**（每一条都是真实事故沉淀的）：

1. 不要把新功能写进 `app.js`（它是调度者，已超 7.2 万字节）—— 新功能 = 新模块文件。
2. 不要改前端模块规范（不引入 ES Module / 打包器）。
3. **不要往 `vocabulary.db` 写任何东西**（只读构建产物）。
4. 不要让两个蓝图共用同一个可写数据库。
5. 不要动 `<script>` 加载顺序。
6. / 7. 见 `docs/ARCHITECTURE.md` 第 5 节「禁止事项」。
8. **转义必须两边配对**：导出的「加引号」与导入的「去引号」是同一个约定的两半，只写一半就是静默损坏。
9. **失败绝不能伪装成成功**：降级不出可用结果就要报错，而不是把输入吐回去（V11.19 / V11.25）。
10. **同一个量只许有一处算法**、**一个概念不许有两套存储**（V11.22 / V11.24）。
11. **外部数据整块进状态前先验形态**：坏数据不许静默，好数据不许连坐（V11.26）。

---

## 8. 版本演进

### 8.1 早期（V10.1 – V10.104）概览

数据处理与数据库构建 → 查询引擎 → 基础 Web 服务 → AI 问答（V10.42）→ 词源故事 / 构词法 / 语音输入
→ 同义词辨析 / 记忆法 / 智能例句 / 词义消歧 → 单词本复习系统 / AI 出题 / 批量导入 / 记忆曲线 / 遗忘预测
→ 手机端响应式（V10.59）→ 前端模块化（V10.60）→ 图谱交互深度优化 / 思维导图布局 / 框选多选。
（详细列表见 `docs/VERSION_HISTORY.md`；V10.42–V10.104 阶段以功能迭代为主。）

> ⚠️ V10.59 的「手机端响应式适配」与 V10.60 的旧版模块化都发生在**已归档的 `static_old/`**。
> **V11.x 的 Vue 前端目前只在 `style.css` 里保留一条 `@media (max-width: 900px)`**，
> 移动端未做专门适配（这是已知未做项，不是遗漏）。

### 8.2 V11 系列（当前主线）

| 版本 | 主要功能 |
|---|---|
| **V11.0** | 多源联合检索架构（五源：kaikki / wordnet / etymology_db / unimorph / morpholex）+ 源 / 分类槽 / 标签过滤 |
| **V11.1** | 关系过滤侧栏（始终显示五源 + 分类槽组合过滤）+ **本地 Ollama qwen2.5 替代通义千问** |
| **V11.2** | AI 引用来源 + 构词法分析 + 关系词按大类折叠（默认视图） |
| **V11.3** | 释义默认双语（英中并排，零点击）+ 例句默认折叠（只显示 2 条，可展开） |
| **V11.4** | AI 深度分析基于数据库内容（禁止编造、结论可追溯）+ 图谱背景去点阵改纯白 |
| **V11.5** | AI 严格性加强：禁止用通用知识补位、禁止推测；库里没有就直说「数据库中没有相关信息」 |
| **V11.6** | 构词法分析接入统一严格性 prompt（修复编造）+ 详情页新增「🔬 构词法分析」面板 |
| **V11.7** | 前端模块化拆分：`app.js`（3,343 行单体）拆成 9 个文件 |
| **V11.8** | 艾宾浩斯学习曲线可视化 + 单词本操作闭环（补齐 `toggleVocabBook`） |
| **V11.9** | 导入 txt 词表文件（多格式解析 + GBK 自动识别） |
| **V11.10** | 词表（Deck）多学习计划，自动算每日配额 |
| **V11.11** | 单词本后端持久化（换设备不丢） |
| **V11.12** | SM-2 自适应间隔（替换固定间隔） |
| **V11.13** | 主动回忆测验（选择题 + 拼写） |
| **V11.14** | 学习报告（7 天趋势 / 难词 TOP10 / 记忆强度 / 进度预测） |
| **V11.15** | 词族学习路径（后端）：19.2 万词干 / 88.8 万对 |
| **V11.16** | 修复「服务启动即崩」（重定向下输出编码缺陷）+ 新增 2 个可跑测试 |
| **V11.17** | 词族学习路径（前端）：同族词 / 一键加入词表 / 索引未建优雅降级 |
| **V11.18** | 词族排序修复 + 语料词频（Brown）+ 黏着词根退路（`spect` 这类词根可查） |
| **V11.19** | 修「英文翻译不出中文」（AI 超时后静默把英文原文当译文返回）；`keep_alive` 消除冷启动卡顿 |
| **V11.20** | 图谱导出 PNG / JSON（换架构时整块丢失，T4 盘点 ① 补回）；空图不产出空文件 |
| **V11.21** | AI 学习建议 / 记忆提示 / 错词分析（T4 盘点 ⑤）；旧版靠不存在的 `difficulty` 挑难词，新版全部取自真实报告数据 |
| **V11.22** | 每日学习计划（T4 盘点 ④，T4 至此全部收尾）；顺手修掉三处「数字与承诺不符」的口径缺陷 |
| **V11.23** | 修「下拉框切词表 → 保存」写坏词表（真实浏览器验收发现）；同时修好无头桩吞 `watch` 导致机验全盲 |
| **V11.24** | 「⭐ 收藏」并入单词本（真实浏览器全量验收发现）：消掉「一个概念两套存储」；旧收藏数据迁入不丢弃 |
| **V11.25** | **词表导入导出 Anki / CSV**（T5）：单词本能进能出；测试钉住「导出→导回逐字一致」的往返不变量 |
| **V11.26** | **本地存储形态加固**：外部数据先验形态；坏数据不静默（备份 + 横幅）、好数据不连坐 |

> 完整版本历史（含 V10 早期逐版记录、每次事故的根因分析、代码行数统计）见 `docs/VERSION_HISTORY.md`。

### 8.3 当前最新版本：V11.26

- 外部数据（localStorage **和**后端响应）整块进状态前**先验形态**，入口按「有几个门」数（目前三个：
  `loadVocab` / `syncPull` / `searchHistory`）
- 坏数据 → 不塞进状态 + **原文备份**到 `<key>__bak` + `console.warn` + **顶部横幅**（不自动消失）
- 好数据 → **原样保住**，只有脏值才回落默认（「读不出来就全清空」和「静默污染」同样是丢数据）
- 实测修掉的三个真实故障形态（**全程不报错**）：
  1. `vue_vocab_words` 存成 `[]` → 复习/曲线/报告全空；加词落在数组**非索引属性**上、
     `JSON.stringify` 带不上 → **「加词成功、刷新就没了」**
  2. `vue_demo_history` 存成坏 JSON → 裸 `JSON.parse` 无 try/catch → **setup 抛错 = 整站白屏**
  3. `syncPull` 收到 `words: []` → 「服务端为准」把本地好数据覆盖成数组

---

## 9. 技术栈

### 后端
- **语言**：Python 3 / **Web 框架**：Flask
- **数据库**：SQLite（主库约 4.2 GB）+ 两个独立小库
- **AI 模型**：**本地 Ollama `qwen2.5`**（V11.1 起；无需 API Key，隐私本地化）
- **索引**：统一索引 + 倒排索引 + 位图索引 + 分类槽索引 + 词族词干反查 + 语料词频

### 前端
- **框架**：Vue 3（**CDN 方式，无构建步骤**）
- **图谱**：Cytoscape.js + fcose 布局
- **样式**：原生 CSS（约 4,100 行）
- **语音**：Web Speech API + speechSynthesis　|　**音效**：Web Audio API（摩斯码 + 电流声）

### 设计原则
- 五个数据源保持独立、不合并，统一检索层做整合（V11.0 架构）
- 数据质量 > 模型能力；AI 只组织语言，不产生事实
- 前端模块化，职责清晰；每版都可运行

---

## 10. 验证体系

| 测试 | 内容 |
|---|---|
| `tests/verify_frontend_headless.js` | **前端无头运行时验证（18 节）**：VM 里加载全部 16 个模块 + DOM 桩，真实执行 `setup()`，抓整站白屏类问题；并验曲线 / 测验 / 报告 / 词族 / 翻译失败态 / 图谱导出 / AI 建议 / 每日计划 / 收藏并入单词本 / 词表导入导出 / 本地存储形态的真实产出 |
| `tests/_falsify_v1126.py` | **假绿检验**：把每处修复逐个改坏，确认断言**真的会红**，再按 md5 还原 |
| `tests/test_translate_contract.py` | 翻译接口契约（14 项）：失败绝不能把英文原文当译文返回 |
| `tests/test_word_family.py` | 词族回归（49 项）：含端到端排序断言 |
| `tests/test_vocab_sync.py` | 单词本同步后端回归（16 项） |
| `tests/test_console_safety.py` | 输出编码回归（6 项） |
| `tests/smoke_service_startup.py` | 真启动一次服务再校验（约 10 秒） |

**为什么要「假绿检验」**：测试通过本身**不构成证据** ——
V11.17 / V11.22 都出现过「把被测代码改坏了、测试却还是绿的」。
所以每处修复都要先证明**断言真的会红**。

**为什么要有无头验证**：机验能验「跑不跑得通」，**验不了「结果好不好用」**。
V11.17 的词族功能当时 11 节无头回归全绿、28 项测试全过，
但 `port` 的词族前几名是 `aport / porta / porty`（冷僻词），真正该学的 `transport` 掉到第 122 名 ——
**肉眼 5 秒就能发现，测试全没抓到**。所以交付前一定要看一眼真实输出，别只看退出码。

**证据页**：`./venv_rag/Scripts/python.exe tools/_build_v1126_evidence.py`
把上述各套验证的**真实 stdout** 收成一页 HTML（不手写、不修图），产出到 `outputs/`（已 gitignore）。

---

## 11. 协作方式（人 + WorkBuddy + VS Code/CodeBuddy）

三个角色通过**仓库里的文件**协作，不依赖任何一边的聊天记录。

| 文件 | 作用 |
|---|---|
| **`AGENTS.md`** | 给所有 AI 助手的通用契约：硬约束、开工/收工流程、防卡死规则、已知坑。**开工必读。** |
| **`docs/HANDOFF.md`** | 交接板：当前状态、文件锁、待办任务卡、交接日志。**领活和交活都在这里。** |
| **`docs/ARCHITECTURE.md`** | 显式架构：模块边界 / 九条数据流 / 禁止事项（要新增模块或数据流前必读）。 |
| **`docs/VERSION_HISTORY.md`** | 版本历史，也是给新会话看的**上下文地图**（省得通读代码）。 |
| **`docs/V10_LOST_FUNCTIONS.md`** | V10→V11 换架构时丢失的 126 个函数盘点。**动手补功能前先读这份**，避免重复实现或照旧代码倒退。 |

| 谁 | 擅长 | 典型任务 |
|---|---|---|
| **WorkBuddy（对话侧）** | 跨文件分析、文档、路线图、一次性生成完整新模块、批量回归 | 挖 V10 丢失功能、写版本历史、新建模块 |
| **VS Code + CodeBuddy** | 浏览器实机验证、UI 细节微调、逐文件 Keep/Undo、看实时日志 | 曲线/测验/报告真渲染验证、间距颜色调整 |
| **人** | 决策、验收 | 选路线、点确认 |

> ⚠️ 无头验证用的 Vue 桩**不能给真实 API 一个静默 noop**（V11.23 的教训：
> 桩里的 `watch: () => noop` 让所有 watch 驱动的逻辑从未被测过，测试却一直绿）。
> 判断方法很省事：把被测代码改成明显错的，测试还在绿，就说明替身有问题，不是代码没问题。

**新项目复用这套机制**：
`python tools/init_collab.py --target <仓库> --name "<项目名>" --branch <分支>`
一键生成 `AGENTS.md` 与 `docs/HANDOFF.md` 骨架（已包含本文所有踩过的坑），默认不覆盖已有文件。

---

## 12. 文档索引

| 文件 | 用途 |
|---|---|
| `AGENTS.md` | AI 通用契约（硬约束 / 流程 / 已知坑）★ |
| `docs/HANDOFF.md` | 交接板（状态 / 锁 / 任务卡 / 日志）★ |
| `docs/ARCHITECTURE.md` | 显式架构（模块边界 / 九条数据流 / 禁止事项） |
| `docs/VERSION_HISTORY.md` | 版本历史 + 上下文地图 |
| `docs/V10_LOST_FUNCTIONS.md` | V10 丢失功能盘点（补功能前必读） |
| `docs/POSTGRESQL_SETUP.md` | PostgreSQL 迁移说明（SQLite 重度使用时的退路） |
| `docs/README_full_project.md` | 完整项目介绍（早期的详细介绍文档） |
| `docs/README.md` | 词素倒排索引系统说明（v1.0/v1.1 设计思路） |
| `docs/ai_usage.md` | AI 问答功能说明（V10.42 时期，**其中"通义千问"已由 V11.1 改为本地 Ollama**） |
| `frontend/MODULE_ARCHITECTURE.md` | 前端模块化架构说明（V11.0 时期，模块清单已扩展，以本文件第 3 节为准） |

---

## 13. 项目经验总结

### 时间分配
- 数据处理与架构重构：7–10 天（70%）
- 检索引擎与图谱：2 天（20%）
- AI 对接与前端：1 天（10%）

### 核心经验
1. **数据质量决定系统上限**：花 7–10 天处理数据，AI 对接只花了半天
2. **代码质量 > 功能数量**：花 2–3 天重构代码，后续开发更快更稳
3. **竞品调研 > 闭门造车**：多参考优秀的同类产品，少走弯路
4. **机验只能验「跑得通」，验不了「好不好用」**：交付前一定看一眼真实输出
5. **测试全绿不是证据**：要能证明「改坏了断言真的会红」（假绿检验）

### 踩过的坑（完整清单见 `AGENTS.md` §6，共 25+ 条）
1. **强行合并三个数据库**：丢失 40% 特色字段，准确度从 96% 降到 59% → 改成保持独立，统一检索层整合
2. **前端代码杂糅**：`app.js` 膨胀到 4000+ 行 → 渐进式模块化拆分
3. **用分类槽给单词分类（正查）**：误匹配多、效率低 → 改成倒查规则（从词素查规则）
4. **LoRA 微调**：花了七八小时付费，效果有限（因数据本身质量差）→ 转而优化数据结构
5. **列表类接口必须给出真实质量信号**：词族排序若拿词长当次序，冷僻短词必定挤掉常用长词
6. **兜底只在「真的降级出可用结果」时才算合规**：降级不出结果就要报错，别把输入吐回去

---

## 14. 许可证

**AGPL-3.0**（GNU Affero General Public License v3.0）—— 强传染性：
他人基于本项目提供**网络服务**时，也必须开源其修改。

详见 `LICENSE`。

---

## 15. 相关链接

- **Gitee 仓库**：https://gitee.com/williamsucas/etymology-rag.git
- 开发分支：`feature/morphology-databases`（默认分支，所有 V11.x 代码在此）

---

**愿此行，终抵群星。**
