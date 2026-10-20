# 词源智能 RAG —— 基于词源学的英语词汇学习系统

**版本：V11.80**　|　**更新日期：2026-10-21**　|　**开发分支：`feature/morphology-databases`（本仓库默认分支）**

> ⚠️ 本仓库的**开发主线是 `feature/morphology-databases`**，所有 V11.x 代码都在这条分支上；
> `main` 分支仅保留最初的 LICENSE 提交，**不含项目代码**，永不改动。

---

## 0. 一句话与核心思想

把英语词汇知识**高度结构化**（十一个原始语料源 + 统一索引 + 分类槽 + 词素/派生/词族索引），
**再**让大模型去组织和呈现知识 —— 而不是让大模型去"理解"和"生成"知识。

> **数据质量 > 模型能力。**
> AI 只负责组织语言，**不产生事实性内容**：数据库里没有的，就直说「数据库中没有相关信息」，
> 禁止推测、禁止用通用知识补位（连标注「以下为 AI 通用知识」也不行）。

规模：**约 9.61 万行**（2026-10-21 V11.80 实测 **96,066 行**，`tests/measure_code_size.py` 可复现：
后端 Python 76,911「web_service 14,211 / data_processing 11,800 / morpheme_processing 1,954 /
tests 48,292 / tools 654」+ 前端 19,155「js 10,560 / css 5,772 / html 2,823」。
⚠️ `frontend/vue_latest/vendor/` 是第三方固定副本（Vue / Cytoscape），**不计入**本项目行数。
> ⚠️ 口径：`measure_code_size.py` 的 `.js` **只统计 `frontend/` 递归**（V11.80 起 `frontend/vue_latest/vendor/` 也排除），`tests/*.js`
> （4,090 行，含 `verify_frontend_headless.js`）**不在内** —— 所以「按文件加总」会比
> 这个数多出前端回归脚本的改动量，不是算错。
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

> ℹ️ 这里**只建词族索引**（小库，秒级）。**主库 `vocabulary.db`（4.2 GB）不在这里建**
> —— 它由 `data_processing/` 的三段流水线产出，换机器时是第一道墙，见 **§5.3**。

### 1.4 启动 Web 服务

```bash
cd web_service
../venv_rag/Scripts/python.exe web_api.py \
  --db ../data/unified_db/vocabulary.db \
  --port 5000
# AI 模式（V11.78）：--ai off | local | online | auto   ← 默认 auto = 本地 → 在线 → 无 AI
# 可选：--ai local --ollama-url http://127.0.0.1:11434 --ai-model qwen2.5   （本地 Ollama）
# 可选：--ai online --ai-base-url https://api.example.com/v1 --ai-online-model <name> --ai-key sk-xxx
# 可选：--ai off（完全不要模型：检索 / 模板 / 术语表 / 翻译记忆 / 词条直查照样能用）
# 可选：--user-db ../data/vocab_user.db（默认就是这个）—— 传 --user-db off 可关闭单词本后端持久化
#       --family-db ../data/word_family.db（默认）
```

> ℹ️ **`--ai` 三模式（V11.78）**：不传 = `auto`。每个参数**只在传了的时候**才覆盖
> `ai.json` 里的值（`--ai-config` 可指定配置文件路径，默认在用户目录）。
> `--ai-key` **只写不读**：`/api/ai/status` 只回 `key_set: true/false`，一次性传的 key 不会落盘
> （要持久化请走 `POST /api/ai/config`，该接口**仅本机可调**）。

> ⚠️ **cwd 是 `web_service/`，所以 `--db` 必须写 `../data/unified_db/vocabulary.db`**。
> 早期文档这里写 `<path>/vocabulary.db`，照抄会直接启动失败。
>
> 前端静态文件是 Flask **按请求读盘**的 —— 改完前端**不需要重启服务**。

### 1.5 访问

打开浏览器：**http://localhost:5000**

### 1.6 无浏览器也能验（回归命令）

```bash
node tests/verify_frontend_headless.js          # 前端无头运行时验证（29 节，能抓整站白屏）
node tests/measure_cloze_coverage.js            # 例句挖空的「例句可用率」测量（可复现，见第 6.5 节）
python tests/_falsify_v1126.py                  # 假绿检验 V11.26 的 6 项：改坏 → 断言必须红 → md5 还原
python tests/_falsify_v1127.py                  # 假绿检验 V11.27 的 8 项（例句挖空），复用 v1126 的驱动
python tests/_falsify_v1128.py                  # 假绿检验 V11.28 的 7 项（词根/词缀判定）
python tests/_falsify_v1130.py                  # 假绿检验 V11.30 的 7 项（拉丁前缀归一，含 2 项反向约束）
python tests/_falsify_v1131.py                  # 假绿检验 V11.31 的 6 项（图谱样式表守卫，含 3 项反向约束）
python tests/_falsify_v1132.py                  # 假绿检验 V11.32 的 9 项（WordNet 字段映射/回填守卫，含 2 项反向约束）
python tests/_falsify_v1133.py                  # 假绿检验 V11.33 的 10 项（反义分类/隐藏守卫，含 2 项反向约束）
python tests/_falsify_v1134.py                  # 假绿检验 V11.34 的 10 项（释义分组/词性归一，含 1 项反向约束）
python tests/_falsify_v1135.py                  # 假绿检验 V11.35 的 10 项（语域/主题打标，含 1 项反向约束）
python tests/_falsify_v1136.py                  # 假绿检验 V11.36 的 15 项（搭配网络，含 1 项反向约束 + 2 项数据侧）
python tests/_falsify_v1137.py                  # 假绿检验 V11.37 的 16 项（ECDICT 补充库，含 1 项反向约束 + 3 项数据侧）
python tests/_falsify_v1139.py                  # 假绿检验 V11.39 的 12 项（当代词频，含 1 项反向约束 + 4 项数据侧）
python tests/_falsify_v1140.py                  # 假绿检验 V11.40 的 12 项（词网义项，含 1 项反向约束 + 4 项数据侧）
python tests/_falsify_v1141.py                  # 假绿检验 V11.41 的 12 项（美式读音，含 1 项反向约束 + 4 项数据侧）
python tests/_falsify_v1138.py                  # 假绿检验 V11.38 的 13 项（极性 / 语义韵，含 1 项反向约束 + 4 项数据侧）
./venv_rag/Scripts/python.exe tests/check_collocations.py          # 搭配库守卫：130 项断言（词性权威 / 表结构 / 全库不变量 / 真实词 / API / 前端契约）
./venv_rag/Scripts/python.exe tests/measure_collocation_gap.py     # 搭配可行性测量：6 节（语料格式偏差 / 词表交集 / 门槛 / PMI 噪声 / 与 word_freq 对账 / 样例）
./venv_rag/Scripts/python.exe web_service/brown_corpus.py          # 语料读取自检（标注 / 纯文本 / 标签归一 / 标点 / 形态门槛 / 文件筛选）
./venv_rag/Scripts/python.exe data_processing/build_collocations.py --help  # 搭配表构建（默认干跑，--apply 才写 data/collocations.db）
./venv_rag/Scripts/python.exe tests/measure_code_size.py           # 代码规模口径（文档里「约 5.23 万行」由它复现）
./venv_rag/Scripts/python.exe tests/check_oewn.py                  # 词网义项守卫：185 项断言（表结构 / 全库不变量 / 真英语事实 / 判据自检 / API 独立复算 / 前端契约）
./venv_rag/Scripts/python.exe data_processing/build_oewn.py --help  # 词网义项库构建（默认干跑，--apply 才写 data/oewn.db）
./venv_rag/Scripts/python.exe tests/check_cmudict.py               # 美式读音守卫：171 项断言（表结构 / 全库不变量 / 真英语事实 / 判据自检 / API 独立复算 / 前端契约）
./venv_rag/Scripts/python.exe tests/measure_cmudict_coverage.py    # 美式读音覆盖对账（对主库 6.77% / 常用词 99.89% / 真缺口 39,609）
./venv_rag/Scripts/python.exe data_processing/build_cmudict.py --help  # 美式读音库构建（默认干跑，--apply 才写 data/cmudict.db）
./venv_rag/Scripts/python.exe tests/check_polarity.py              # 极性 / 语义韵守卫：170 项断言（表结构 / 全库不变量 / 真英语事实 / 反向约束+判据自检 / API 独立复算 / 前端契约）
./venv_rag/Scripts/python.exe data_processing/build_polarity.py --help  # 极性库构建（默认干跑，--apply 才写 data/polarity.db）
./venv_rag/Scripts/python.exe tests/measure_polarity_coverage.py   # 情感极性覆盖对账（⚠️ 旧口径虚高，订正见 docs/EXTERNAL_DATA_SOURCES.md §3.2）
./venv_rag/Scripts/python.exe tests/check_ecdict.py                # ECDICT 补充库守卫：232 项断言（表结构 / 全库不变量 / 真英语事实 / 反向约束+判据自检 / API / 前端契约）
./venv_rag/Scripts/python.exe data_processing/build_ecdict.py --help  # ECDICT 建库（默认干跑，--apply 才写 data/ecdict.db）
./venv_rag/Scripts/python.exe tests/measure_external_coverage.py   # 外部数据源对账：ECDICT 覆盖（--ecdict 指定导出文件）
./venv_rag/Scripts/python.exe tests/check_sense_tags.py            # 义项标签守卫：104 项断言（收敛表 / 表结构 / 不变量 / API 文本对账 / 缺表降级 / 前端契约）
./venv_rag/Scripts/python.exe tests/measure_register_gap.py        # 语域与主题测量：9 节，3.3 GB 源 + 238 万行全量一遍过（见第 6.12 节）
./venv_rag/Scripts/python.exe data_processing/backfill_sense_tags.py --help  # 义项标签回填（默认干跑，--apply 才写库）
./venv_rag/Scripts/python.exe web_service/register_taxonomy.py     # 语域收敛表自检（14 标签 / 6 组 / 80 主题名 / 表外行为）
./venv_rag/Scripts/python.exe tests/check_polysemy_split.py        # 释义分组后端守卫：45 项断言（entries 契约 / 归属分区 / 词性归一 / 前端源码契约）
./venv_rag/Scripts/python.exe tests/measure_polysemy_gap.py        # 多义拆分测量：全量一遍过，7 节（见第 6.11 节）
./venv_rag/Scripts/python.exe web_service/pos_norm.py             # 词性归一自检（别名 / 标签 / 排序 / 未知值）
./venv_rag/Scripts/python.exe tests/check_wordnet_backfill.py      # 回填逻辑小库守卫，17 项（用真库 DDL 建临时库）
./venv_rag/Scripts/python.exe tests/check_wordnet_field_map.py     # WordNet 字段映射守卫：权威表 / 消费方不许抄 / 源→映射 / 前端覆盖（见第 6.9 节）
./venv_rag/Scripts/python.exe data_processing/backfill_wordnet_relations.py --help  # 增量回填（默认干跑，--apply 才写库）
./venv_rag/Scripts/python.exe tests/measure_family_quality.py      # 词族质量测量：写死 40 个词，前后对照
./venv_rag/Scripts/python.exe tests/measure_relation_gap.py        # 词汇关系扩展的「数据可行性」测量（只读，8 节，见 docs/RELATION_ROADMAP.md）
./venv_rag/Scripts/python.exe tests/measure_antonym_quality.py     # 反义纯度测量（只读，8 节，见第 6.10 节）
./venv_rag/Scripts/python.exe tests/check_antonym_taxonomy.py      # 反义分类守卫：规则↔库逐行重算 / 前端隐藏名单对账
./venv_rag/Scripts/python.exe tests/check_antonym_backfill.py      # 反义回填小库守卫（用真库 DDL 建临时库）
./venv_rag/Scripts/python.exe tests/check_ctx_contract.py           # ctx 契约：模块↔模块依赖漂移 + 悬空读必须为空
./venv_rag/Scripts/python.exe tests/measure_ctx_surface.py          # ctx 表面测量（--freeze 重建契约快照）
./venv_rag/Scripts/python.exe tests/test_translate_contract.py     # 翻译接口契约，14 项
./venv_rag/Scripts/python.exe tests/test_word_family.py           # 词族回归，101 项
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
│   ├── css/style.css         样式（5,772 行）
│   ├── img/ai-icon.png
│   └── js/                   21 个业务模块 + 3 个基础设施 + app.js（见第 3 节）
│
├── web_service/              Flask 服务层（线上运行的部分）
│   ├── web_api.py            主入口：查词 / 搜索 / 翻译 / AI / 布局 / 反馈 / stats
│   ├── vocab_sync.py         蓝图：单词本同步  /api/vocab/*
│   ├── word_family.py        蓝图：词族        /api/word-family/*（同时是 CLI 建索引工具）
│   ├── register_taxonomy.py  语域 / 主题**收敛表唯一权威**（14 code / 6 组 / 80 个主题中文名）
│   ├── pos_norm.py           词性**归一唯一权威**（11 别名 / 29 标签 / 29 排序位）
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
    ├── sources/              十一个原始语料源 + brown.zip + ecdict.csv + SentiWordNet_3.0.0.txt + OEWN 2025 + cmudict.dict
    ├── unified_index_v2/     统一索引（正向 / 倒排 / 位图 / 分类）
    ├── unified_db/           主数据 vocabulary.db（约 4.5 GB，含义项标签表）
    ├── vocab_user.db         用户单词本
    ├── word_family.db        词族派生索引 + 语料词频
    ├── collocations.db       搭配网络（3,344,360 行，V11.36 建、V11.42 换 OANC 语料重建、V11.43 删单字母行）
    ├── ecdict.db             ECDICT 补充库（770,611 条，V11.37）
    ├── polarity.db           极性库（29,721 + 53,089 词形，V11.38）
    ├── wordfreq.db           当代词频库（289,023 词形，V11.39）
    ├── oewn.db               词网义项库（107,519 synset / 185,129 义项，V11.40）
    └── cmudict.db            美式读音库（135,166 条 / 126,052 词形，V11.41）
```

---

## 3. 前端：21 个模块 + `app.js`

**计数口径**（可一行复现）：`grep -l 'window\.create[A-Za-z]*Module' frontend/vue_latest/js/*.js | wc -l`
→ **21**。另有 3 个基础设施文件（`constants.js` / `utils.js` / `api.js`）不定义模块工厂，
`app.js` 是唯一调度者；合计 **25 个 js 文件**。

前端全部走 `window.*` **全局挂载**，**不用 ES Module、不用打包器**（刻意的，因为无构建）。

### 3.1 模块表

| 模块 | 行数 | 职责 |
|---|---:|---|
| `constants.js` | 123 | 常量：复习间隔、图谱配色、关系类型、`VOCAB_SETTINGS_DEFAULTS`（默认值只留一份） |
| `utils.js` | 213 | 日期 / DOM / 颜色，以及 **文件名清洗、下载、存储形态守卫**（`readStoreJson` / `writeStoreJson`） |
| `api.js` | 157 | 后端接口封装（`fetch`）。**V11.79 加了 `AIConfigAPI`**（status / getConfig / saveConfig）：AI 设置的三个接口只在这里出现，页面模块不许自己 `fetch` |
| `vocab-module-v2.js` | 773 | **单词本核心**：词表（Deck）、词条增删、复习调度（SM-2）、词表文本解析入口 |
| `anki-module.js` | 520 | **词表导入导出**（Anki `.txt` / CSV）+ **Anki 挖空卡导出** + 全仓**唯一**的词表解析器 `parseVocabText`（V11.25 / V11.27） |
| `speech-module.js` | 110 | 语音输入 + 单词发音（浏览器原生 Web Speech API / speechSynthesis） |
| `ai-module.js` | 322 | AI 问答、摩斯码音效、标签页切换（V11.29 局部变量 `ctx` 改名 `actx`，不再与全局 ctx 同名） |
| `morphology-module.js` | 51 | 详情页「🔬 构词法分析」面板 |
| `graph-module.js` | 1,568 | 图谱：Cytoscape 初始化、思维导图布局、碰撞、交互、**导出 PNG / JSON** |
| `vocab-sync.js` | 249 | 云同步：注册 / 登录 / 推送（防抖 1.5s）/ 拉取 |
| `cloze-module.js` | 482 | **例句挖空**：切句 / 过滤 / 确定性择优 / 出题 / 取数 / 挖空卡导出（V11.27） |
| `quiz-module.js` | 314 | 主动回忆测验（选择题 + 拼写 + **例句挖空**三种题型，状态机在这里） |
| `report-module.js` | 199 | 学习报告 `getStudyReport()`：7 天趋势 / 难词 / 记忆强度 / 进度预测 |
| `plan-module.js` | 378 | 每日学习计划（今日新词 / 复习 / 进度，口径与列表同源） |
| `ai-advice-module.js` | 324 | AI 学习建议 / 记忆提示 / 错词分析（基于真实报告数据） |
| `family-module.js` | 330 | 词族学习路径：同族词查询 + 一键加入词表 + 索引未建优雅降级 + **词根/词缀判定与降级说明**（V11.15 / V11.17 / V11.28） |
| `sense-tag-module.js` | 139 | 义项级**语域 / 主题标签**（V11.35）：按 `def.index` 取标签、汇总条、`topics_hidden` 报数、`tagMismatch` 渲染失败告警。**不含任何中文标签表** —— 文案全部来自后端 `register_taxonomy.py` |
| `collocation-module.js` | 290 | **搭配网络**（V11.36）+ **搭配词极性 / 语义韵**（V11.38）：左右两侧 × 实词/介词四组、按共现次数分档配色、`collocHidden` 报数、`db-missing`/`no-data` 两种空状态、防串台（`collocMatchesWord`）；实词 chip 带六档极性标记（**介词组不标** —— 本来没褒贬，标出来是噪音）、整块「搭配倾向」显示分数 + 证据量 + 主导词 + 四种未计入原因。**不存任何阈值与中文词性表** —— 门槛从 `stats` / `prosody.min_tokens` 读、标签由接口下发；**不可用时不显示 `0.000`**（0 在语义韵里是有意义的值，用 0 冒充「中性」比不显示更糟） |
| `ecdict-module.js` | 189 | **ECDICT 补充信息**（V11.37）：音标（**英式混排记法，与主库 IPA 分开显示**并标出体系）、屈折表（`as_lemma` 原形→变形 / `as_form` 变形→原形）、中文释义兜底、考试难度分层（八类标签 + 柯林斯星级 + 牛津 3000 + BNC/当代**排名**）。**不存任何中文标签表** —— 全部由接口下发；三种空状态（`db-missing` / `no-entry` / `inflection-only`）分别提示 |
| `wordnet-module.js` | 187 | **词网义项**（V11.40）：Open English WordNet 2025 的义项级视图 —— 每个义项一个块（词性徽标 + 义项号 + head 组 + 领域）、同义 chips、**义项级反义**、例句、截断报数。**列表 key 用 `sense_key`，不用 offset**（offset 是 WNDB 字节偏移、OEWN 重排就变）；与「词典补充」是**两套体系、并列展示、不做对齐**（猜出来的对齐比没有更糟）；词性中文一律取接口 `pos_label` |
| `uspron-module.js` | 151 | **美式读音**（V11.41）：CMUdict 的美式 IPA —— 与「词典补充」里 ECDICT 的英式音标**并列一行、不合并**（两个方言的转写，谁也替代不了谁）；多读音**不裁剪**（`read` 现在时/过去式、`the` 三套都列出来，只把首读音放主位）；`scheme_short` / `scheme` / `stress_note` 全部由接口下发，**前端一处音素表都没有**（`ARPAbet → IPA` 只在 `web_service/us_pron.py` 一处实现） |
| `origin-module.js` | 58 | **跨语言来源**（V11.71）：词条页多「继承 中古英语 dixionare / 同源 苏格兰语 fre」两行。句子**已在后端拼好**（`direct_text` / `cognate_text`），前端只取字段 + 判断显不显示。**没有数据就整块不出现**，也不写「暂无」；直接来源与同源**不合并**；前端一处映射表都没有（关系词与语言中文名全在后端） |
| `degree-scale-module.js` | 85 | **程度级阶**（V11.73）：`big › large › huge › elegant…` 三套来源（Wilkinson 2018 / deMelo 2013 / …）**各自独立标注、不跨源合并**（同名文件在不同源里可能只标了半个轴，合并会造出标注者从没排过的方向）；档位说明与源的中文名全部后端下发 |
| `ai-settings-module.js` | 318 | **AI 设置弹窗**（V11.79）：模式四选一 / 服务商预设 / 本地与在线地址 / Key / 测试连接 / 保存 / 清除配置 / 当前状态。**模块里 0 处 `fetch`**（全部走 `api.js` 的 `AIConfigAPI`）；Key **只活在内存**，存完或关窗即清空；界面只显示固定掩码 `••••••••`（后端从不回传 key，前端也没有"截几位"这回事） |
| `app.js` | 2,643 | **唯一的调度者**：建 ref → 创模块 → 合并 ctx → 展开 return 给模板 |

### 3.2 模块契约（唯一的模块间通信方式）

- 每个模块定义 `window.createXxxModule(ctx)`，**返回一个对象**（方法 + ref）。
- **模块之间不互相调用**，所有跨模块通信都经过 `ctx` 这个共享上下文对象。
- `app.js` 是**唯一的调度者**：创建各模块 → 把返回值合并进 `ctx` → 在 `setup()` 里展开进 `return`，
  暴露给模板（当前 **519 个名字 / 149 项关键接口**）。
- **响应式状态（ref）统一定义在 `app.js` 的 `setup()` 里**，再经 ctx 传给模块 —— 不要新建"模块自己建 ref"的路径。
  ⚠️ 代价是**耦合形状不直观**：实测「读 app.js 核心 ref」有 **180 个点（21 个模块）**，
  而「模块↔模块」只有 **50 个点（9 个模块）** —— 所以 ctx 更像**共享状态中心**，不是网状依赖。
  谁依赖谁已冻结成 `tests/ctx_peer_contract.json`（跑 `tests/check_ctx_contract.py` 检查漂移，
  数字可用 `tests/measure_ctx_surface.py` 复现）。

### 3.3 `<script>` 顺序 = 依赖顺序（**顺序错了会 ReferenceError 白屏**）

```
constants → utils → api → vocab-module-v2 → anki → speech → ai → morphology
          → graph → vocab-sync → cloze → quiz → report → plan → ai-advice → family
          → sense-tag → collocation → ecdict → wordnet → uspron → origin
          → degree-scale → ai-settings → app.js
```

**`index.html` 是这份顺序的唯一来源** —— 无头回归不再手抄一份，而是直接解析 `index.html`
（V11.29 改：原来两处各写一份、谁也不校验谁，顺序错时回归会照着自己那份跑而照样全绿）。
回归同时检查 `js/` 下没有「没被 index.html 加载的孤儿文件」，以及最后一个是 `app.js`。

末尾几个的顺序有实际约束：
- `cloze` 要排在 `quiz` **之前**：quiz 的 `submitAnswer` / `startClozeQuiz` 会调 `ctx.clozeAnswerMatches` / `ctx.fetchClozeSentences`
- `plan` 要用 `vocab` 的 `countNewLearnedToday` / `getTodayNewWords` / `getTodayReviewWords` / `saveVocab`
- `ai-advice` 要用 `report` 的 `getStudyReport` 和 `ai` 的 `aiEnabled`
- `family` 要用 `vocab` 的 `addToVocabBook` / `isInVocabBook` 和 `ai` 的 `switchTab`
- `collocation` / `ecdict` / `wordnet` / `uspron` **排在最后**（V11.36 / V11.37 / V11.40 / V11.41）：只读 `ctx` 里的后端响应，
  不建 ref、不依赖别的模块；
  排在 `family` 之后是为了让「新增模块」的 diff 只落在末尾，不搅动既有顺序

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
| `GET /api/word/<w>/metadata` · `/relations` · `/network` · `/full_network` | 元数据 / 关系 / 1 跳探索 / 全图 BFS。`metadata` 含 `entries`（逐条目，V11.34）与 `definition_tags` / `tag_stats`（义项级语域/主题，V11.35） |
| `POST /api/translate` | 双语翻译（失败返回 **503 + success:false**，绝不把英文原文当译文） |
| `POST /api/layout` | 图谱布局计算 |
| `POST /api/ask` | AI 问答（响应含 `citations[]` / `morphology{}`） |
| `POST /api/analyze_morphology` | 构词法分析（专用接口，与 AI 问答区分） |
| `GET /api/ai/status` · `GET /api/stats` | AI 可用性 / 统计 |
| `POST /api/feedback` · `GET /api/feedback` | 意见反馈 |
| `GET /api/vocab/status` · `POST /api/vocab/auth/register` · `/auth/login` · `GET /api/vocab/state` · `POST /api/vocab/sync` · `/logout` | 单词本同步（蓝图 `vocab_sync.py`） |
| `GET /api/word-family/status` · `/api/word-family/<w>?limit=20` · `/api/word-family/<w>/roots` | 词族（蓝图 `word_family.py`）。**V11.39 起**：`status` 多 `zipf_available` / `zipf_words` / `zipf_version`，`ranking` 取值扩成 **`zipf+brown` / `zipf` / `corpus-freq` / `senses-only` 四档**（说清「排出来的顺序凭什么」）；`<w>` 的每个成员带 `zipf` / `zipf_band` / `zipf_band_label`（**查不到就是 `null`，不是 0**），顶层多 `signals`（两个信号各覆盖多少 + `ranking_text` 中文说明**由接口下发**，前端不存映射表） |
| `GET /api/word/<w>/collocations?limit=8` | **搭配网络**（V11.36）+ **极性 / 语义韵**（V11.38）：左右两侧各分实词/介词两组。缺库 → `available:false` + `reason:'db-missing'`（不是 500，也不拿空列表冒充「没有搭配」）；`limit` 只影响显示、不影响 `pairs_total`。V11.38 起每条实词搭配带 `polarity`（`null` 时按 `polarity_reason` 区分 `low-share` / `objective` / `not-found`）+ `polarity_share` / `polarity_senses`；顶层多一个 `prosody`（分数 / 证据量 / 主导词 / 四种未计入计数 / `usable`），**分母是「有极性的次数」而不是总次数**，`usable:false` 时 `score` 为 `null` 而不是 `0` |
| `GET /api/word/<w>/reference` | **ECDICT 补充信息**（V11.37）：音标 / 屈折 / 中文 / 排名 / 考试标签。音标带 `phonetic_scheme` 标明**体系**（`phonetic` 是英式混排记法，**不是** `words.pronunciation` 那套 IPA）；`phonetic_raw:true` 表示这条音标是未规范化原始串（全库 23 条）；`reason` 区分 `db-missing` / `no-entry` / `inflection-only` |
| `GET /api/word/<w>/pron-us` · `GET /api/pron-us/status` | **美式读音**（V11.41，CMUdict）：`ipa`（首读音，带斜杠）+ `readings[]`（**全部读音**，`variant` 从 0 连续）+ `count`；`scheme` / `scheme_short` / `stress_note` 由接口下发（前端不存体系名与重音说明）。**只出转写后的 IPA，一个 ARPAbet token 都不出**（`ARPAbet → IPA` 只在 `web_service/us_pron.py` 一处实现）；多读音**不裁剪**（`read` 两套、`the` 三套）；`reason` 区分 `db-missing` / `no-entry` / `bad-row` |
| `GET /api/word/<w>/wordnet?limit=30` · `GET /api/wordnet/status` | **词网义项**（V11.40，Open English WordNet 2025）：每个义项带 `sense_key` / `sense_no` / `head` / `gloss` / 同义词 / **例句** / **领域** / **义项级反义**（目标侧也带 `sense_no`）。**只下发 `sense_key`，绝不外泄 `offset`**（WNDB 字节偏移，OEWN 重排就变，拿去跟别的词典对齐只中 0.005%）；`total`/`shown`/`truncated` 分开报，`reason` 区分 `db-missing` / `not-found`；`id_note` / `sense_no_note` / `word_normalization` 三条边界说明**由接口下发**（前端不存文案） |

> ⚠️ **`/api/stats` 的 version 可能合法地落后于前端版本号**：`API_VERSION` 是硬编码常量，
> 只在**后端真改了**时才递增。V11.20～V11.27 全是纯前端迭代，后端一直停在 **V11.19**；
> **V11.28 第一次**（`word_family.py` 加词根/词缀判定）、**V11.30 第二次**（同文件加了拉丁前缀归一）、
> **V11.34 第三次**（`query_word_metadata()` 加 `entries` + 新建 `pos_norm.py`）、
> **V11.35 第四次**（新表 `word_sense_tags` + `definition_tags`/`tag_stats` + 新建 `register_taxonomy.py`）、
> **V11.36 第五次**（新查询层 `collocation.py` + 新接口 `/collocations` + `--colloc-db` 启动参数）、
> **V11.37 第六次**（新查询层 `ecdict.py` + 新接口 `/reference` + `--ecdict-db` 启动参数）、
> **V11.38 第七次**（新查询层 `polarity.py` + `collocation.py` 加 `include_all` + 接口加 `prosody`/`polarity*` 字段 + `--polarity-db` 启动参数）、
> **V11.39 第八次**（新查询层 `zipf.py` + `word_family.py` 排序键加 Zipf + 词族接口加 `zipf*`/`signals` 字段 + `--wordfreq-db` 启动参数）、
> **V11.40 第九次**（新查询层 `oewn.py` + 新接口 `/wordnet` 与 `/wordnet/status` + `--oewn-db` 启动参数）、
> **V11.41 第十次**（新查询层 `us_pron.py` + 新接口 `/pron-us` 与 `/pron-us/status` + `--cmudict-db` 启动参数）、
> **V11.42 第十一次**（`brown_corpus.py` 加 OANC 语料适配层、`build_collocations` 改成多语料句子流 + 投票口径，
> `--oanc` / `--oanc-written-only` 启动项）、
> **V11.43 第十二次**（`word_family.py` 的词频表接同一个 OANC 语料 + 搭配库按名单删单字母行，
> `--oanc` 启动项）、
> **V11.44 第十三次**（1 跳邻居的取数改成**轮转口径**，`web_api.py` 的 `_NETWORK_SQL`）、
> **V11.45 第十四次**（新查询层 `cooccurrence.py` + 新接口 `/cooccurrence`；`pmi()` 从构建脚本
> 搬到共享的 `brown_corpus.py`，让建库与查询用同一个函数），
> **V11.46 不动后端**（只改前端两处：模板里少一个 `]`、搭配语料名改读 `stats.corpus`）
> —— 那一版 **`API_VERSION` 停在 V11.45**、`APP_VERSION` 是 V11.46，
> **是 V11.19 以来两套号第一次分开**（前端号只管前端，后端号只在真动后端时递增）。
> **V11.47 又对齐了**：它动了后端产物（`oewn.db` 补两个索引）与 `/wordnet/status` 的字段，
> 所以 `API_VERSION` V11.45 → **V11.47**（**第十五次**递增），两套号重新同步。
> 探针：`curl /api/wordnet/status | grep idx_dom_synset` 有输出即 **V11.47**。
>
> ⚠️ **`/` 返回 200 不等于页面能渲染**。V11.27～V11.45 这 19 个版本，`curl -o /dev/null -w '%{http_code}' /`
> 一直是 **200**、HTML 一直完整、后端探针全绿 —— 而真实浏览器里是**一张全白页面**：
> `#app` 的 in-DOM 模板里有一个表达式括号不配对，Vue **整份模板**编译失败、`App` 拿不到 render 函数，
> 控制台只有一条 `[Vue warn]`、`pageerror` 为空。判据只有一条：
> `agent-browser eval "document.getElementById('app').children.length"` 必须 > 0
> （白屏时是 0）；静态侧由 `tests/check_template_expressions.py` 守着（22 项）。
> 判断服务新旧仍要看**功能探针**，别只看版本串 —— 它只保证「后端代码是哪一版」，
> 不保证「端口上跑的进程已重启」。探针示例：
> `curl /api/word-family/status` 里有没有 `"ranking"`（V11.18 起；**V11.39 起值变成 `zipf+brown`、V11.43 起改叫 `zipf+corpus`** —— 想判「有没有当代词频」看 `zipf_words` 是不是 289,023，想判「词频语料换没换」看 `freq_words` 是不是 68,847）、
> `curl /api/word/bank/metadata` 里有没有 `definition_tags`（V11.35 起）、
> `curl /api/word/take/collocations` 的 `stats` 里有没有 `min_count`（V11.36 起）、
> `curl "/api/word/radio/network?max_nodes=50"` 的 `nodes` 里 `type` 有**几种**（V11.44 起 **10 种**；
> V11.43 及以前只有 **1 种** —— 那 50 行被按插入顺序的 `derivation` 全占了，
> 这是本仓库最不像 bug 的一个缺陷：**图谱照画、节点照 50 个、一个报错都没有**）、
> `curl /api/word/orchestra/cooccurrence` 有没有 `edges`（**V11.45 起**才有这个接口；
> 它返回的是「一阶搭配词之间谁跟谁抱团」，如 `metropolitan–opera` PMI 8.9 ——
> 与 `/collocations` 是两件事，**不新建库**，是同一张表的查询时派生视图）、
> `curl /api/word/go/reference` 里有没有 `phonetic_scheme` 与 `infl.as_form`（V11.37 起）、
> `curl /api/word/take/collocations` 的 `prosody` 里有没有 `min_tokens`（V11.38 起）、
> `curl /api/word/crypt` 的 `members[0]` 里有没有 `zipf`（V11.39 起）、
> `curl /api/wordnet/status` 里有没有 `domain_kinds`（V11.40 起；想判「有没有词网义项库」看 `synsets` 是不是 107,519）、
> `curl /api/word/buy/wordnet` 的 `senses[0]` 里有没有 `sense_key`（V11.40 起）、
> `curl /api/pron-us/status` 里有没有 `arpabet_tokens`（V11.41 起；想判「有没有美式读音库」看 `words` 是不是 126,052）。

---

## 5. 数据层（十个运行期库，职责绝对不混）

### 5.1 十一个原始语料源（保持独立，不合并）

| 源 | 规模 | 提供 |
|---|---|---|
| kaikki | 149.3 万词 | 翻译 / 释义 / 例句 |
| wordnet | 15.5 万词 | 同义词 / 反义词 / 上下位 |
| etymology_db | 47.4 万词 | 词源 / 派生关系 |
| unimorph | 19.0 万词 / 19.3 万条 | 屈折变化关系 |
| morpholex | 6.9 万词 / 10.6 万条 | 词素切分关系 |
| brown.zip | **998,360 真词词符** / 500 个语料文件 | 语料词频（**1961 年的 Brown**，不代表当代口语；V11.36 起） |
| ecdict.csv（66 MB） | **770,611** 条 | 音标 / 屈折 / 中文兜底 / 考试难度（V11.37 起） |
| SentiWordNet_3.0.0.txt（**13.0 MB**） | **117,659** synset / **82,810** 单单词词形 | 褒贬极性 → 搭配词标注 + 语义韵（V11.38 起） |
| wordfreq 3.1.1（PyPI wheel，**114 MB**） | **321,180** token → 入库 **289,023** 个纯字母词形 | 当代词频（Zipf 值）→ 词族排序的第一信号（V11.39 起） |
| english-wordnet-2025.zip（**9,616 KB**） | **107,519** synset / **185,129** 义项 / **127,311** 词形 | 义项级同义词 / 例句 / 领域 / **反义**（→ 独立小库 `oewn.db`，V11.40 起） |
| cmudict.dict（**3,618,488 B**） | **135,166** 条 / **126,052** 词形 / **9,114** 条变体 | 美式读音（ARPAbet，**必须转写成 IPA**）→ 独立小库 `cmudict.db`，V11.41 起 |

> ⚠️ `brown.zip` / `ecdict.csv` / `SentiWordNet_3.0.0.txt` / `english-wordnet-2025.zip` / `cmudict.dict` 五个都**不随仓库分发**（wordfreq 更特殊：它是 PyPI 包，不在 `sources/` 里）（在 `data/sources/` 下、`data/` 已 gitignore）。
> 换机器后对应功能会进 `db-missing` 降级态并**明确报出来**，不会静默变空。

### 5.2 十个运行期数据库

| 库 | 角色 | 谁写 | 能否删 |
|---|---|---|---|
| `data/unified_db/vocabulary.db`（约 4.5 GB） | **主数据**：238 万词条 / **141 万不同词形** / **494 万关系** / **516 万分类槽**（21 种 `relation_type`，V11.32 补导入后）+ **106.8 万行义项标签**（`word_sense_tags`，V11.35） | 只有 `data_processing/` 构建流程 | 可重建 |
| `data/vocab_user.db` | 用户单词本 / 词表 / 设置 | `vocab_sync.py` | 可删（**但这是用户数据！**） |
| `data/word_family.db`（**81.2 MB**） | 词干反查索引（19.2 万词干 / **89.3 万对**，含 V11.30 前缀归一的 5,145 对）+ 语料词频（**68,847 词**，V11.36 从 Brown 建、**V11.43 换成 Brown+OANC 书面**） | `web_service/word_family.py --freq-only`（约 100 秒）；整库 `--build` 约 45 秒 + 词频 | 可随时重建 |
| `data/collocations.db`（**145.5 MB**） | **搭配网络**（V11.36 建、**V11.42 换语料重建**、**V11.43 删单字母行**）：**3,344,360 行**共现、**39,459** 个 target。语料是 **Brown + OANC 书面**（`brown.zip` 998,360 真词 + OANC 书面约 1,060 万真词）；前 1 万常用词覆盖 **64.71% → 89.7%**（前 2 万 40.21% → 81.4%） | `data_processing/build_collocations.py --oanc data/sources/OANC-1.0.1-UTF8.zip --oanc-written-only --apply`（两遍流式，约 5 分钟） | 可随时重建（**与主库无 JOIN**）；不加 `--oanc` 就是纯 Brown 口径，数字与 V11.36 逐项一致。⚠️ 重建会**重新带回**那 20,657 行单字母行 —— 删行的脚本须单独跑一遍：`data_processing/clean_collocations_single_letter.py --apply` |
| `data/ecdict.db`（**71.4 MB**） | **ECDICT 补充库**（V11.37）：**770,611** 条词 + **81,177** 条屈折边（去重后）+ 11 条 `meta`。补音标 / 屈折 / 中文离线兜底 / 考试难度分层 | `data_processing/build_ecdict.py --apply`（读 66 MB 导出文件，约 1 分钟） | 可随时重建（**与主库无 JOIN**）；源文件 `data/sources/ecdict.csv` 不随仓库分发 |
| `data/polarity.db`（**1.8 MB**） | **极性库**（V11.38）：**29,721** 个有褒贬的词形（`word_polarity`）+ **53,089** 个「词典收录但义项全客观」的词形（`objective_word`）+ 20 条 `meta`。两表**互斥且并集完整** = 82,810 个单单词词形。给搭配词标极性 + 算语义韵 | `data_processing/build_polarity.py --apply`（流式读 13 MB，约 20 秒） | 可随时重建（**与主库无 JOIN**，键是纯词形文本）；源文件 `data/sources/SentiWordNet_3.0.0.txt` 不随仓库分发；`--polarity-db off` 可关掉该功能 |
| `data/wordfreq.db`（**9.6 MB**） | **当代词频库**（V11.39）：**289,023** 个纯小写字母词形（源词表 321,180 个 token，丢弃 32,157 个含数字/撇号/点号/非 ASCII 的条目，**并集口径**） + 21 条 `meta`（档位阈值 / 中文标签 / 丢弃分类计数 / 许可 / 版本）。给词族排序提供第一信号 `zipf`（0–8 对数值）与五档标签。**与主库无 JOIN**，键是词形文本；**不并进 `word_family.db`**（一个概念一套存储） | `data_processing/build_wordfreq.py --wordfreq-path /tmp/wf --apply`（读 PyPI 包，约 30 秒） | 可随时重建（wordfreq 不在依赖里，**只在建库时**需要 `pip install --target /tmp/wf wordfreq==3.1.1`）；`--wordfreq-db off` 可让排序退回 Brown 口径 |
| `data/oewn.db`（**41.5 MB**） | **词网义项库**（V11.40，Open English WordNet 2025）：**107,519** synset / **185,129** 义项（对齐失败 0、重复 0）/ **127,311** 词形 / **7,988** 条义项级反义 / **48,707** 条例句 / **14,699** 条领域指针 + 27 条 `meta`。**义项级**是本项的唯一理由 —— 主库结构上补不了义项边界（`relations` 没有义项 id） | `data_processing/build_oewn.py --apply --oewn <解压目录>`（读 9.6 MB 的 WNDB 文本，约 40 秒） | 可随时重建（**与主库无 JOIN**，键是「词 + 词性 + 义项序号」的**文本**，不是 offset）；`--oewn-db off` 可关掉词网义项块 |
| `data/cmudict.db`（**5.2 MB**） | **美式读音库**（V11.41，CMU Pronouncing Dictionary）：**135,166** 条读音（**126,052** 词形 + **9,114** 条变体）+ 22 条 `meta`。源生是 **ARPAbet**，查询层按「最大音节首」转写成美式 IPA（`/ˈdɪkʃəˌnɛɹi/`）—— **与 ECDICT 的英式音标是两套体系**（只 23.13% 重合，谁也不是谁的超集） | `data_processing/build_cmudict.py --apply`（读 3.6 MB 文本，约 5 秒） | 可随时重建（**与主库无 JOIN**，键是词形文本；源已全小写、**不做归一化** —— 实测「连字符→空格」反而少命中 206 个）；`--cmudict-db off` 可关掉美式音标行 |
| `data/degree_scale.db`（**84 KB**，V11.73） | **程度级阶**（T10 第 9 项）：**187 条刻度**（deMelo 87 / Cocos 79 / Wilkinson 21）+ **649 个成员行**（447 个独立词形）+ 11 条 `meta`。给 `big` 这类词补「谁比谁强」的方向：`sizeable › big / large › huge › colossal`。**档位 `rank` 升序 = 该极程度越深**；`pole` 只留库内、**不下发接口**（佐证率 74.3%，铁律 52） | `data_processing/build_degree_scale.py --apply`（读 14 MB `scalar_adjs`，约 1 秒；**默认干跑**） | 可随时重建（**不与主库 JOIN**；源 14 MB **不进仓库**，脚本头部有两条 curl） |

> ⚠️ **`vocabulary.db` 是只读的构建产物**：**运行期（`web_service/`）绝不允许往它写任何东西**。
> 派生数据优先建**独立小库**，不要往主库加表 / 加索引。
>
> **唯一的例外是「与主库同键、必须逐行 JOIN 的义项级数据」**：`word_sense_tags`（V11.35）就是这种 ——
> 它的键是 `word_id` + `def_index`，放到独立库里每次查询都要跨库 ATTACH，反而更脆。
> 允许它的前提是**三个条件全部满足**（缺一条就不许加表）：
> ① 只能由 `data_processing/` 下的一次性脚本写，且**默认干跑**、`--apply` 才写；
> ② 写前**备份 + 单事务**，写后**旧表前后签名比对**（行数 + id 和 + 列长和）；
> ③ 附一个**守卫脚本**（`tests/check_sense_tags.py`）独立复算不变量，不复用回填脚本的判据。
>
> ⚠️ `words.morphemes` 这一列**名不副实**：存的是屈折变位表（forms），**不是**词素切分。
> 真正有用的同根关系在 `relations` 表的 `etymology_relation` 类型里，
> 且指向的是拉丁语中间形态（portō / portāre），**必须做词干归一才能成族**
> —— 这是踩过的大坑，详见 `word_family.py` 文件头注释。

### 5.3 主库（`vocabulary.db`）怎么来 —— 换机器/换人时的第一道墙

`data/` 不进版本库，所以新环境跑起来**一个库都没有**（`vocab_user.db` 会自己建），
其余 9 个（主库 + `word_family` / `collocations` / `ecdict` / `polarity` / `wordfreq` / `oewn` / `cmudict` /
`degree_scale`）**都得自己建**，
但后八个各有独立构建命令、都只要几秒到一两分钟（见 §5.2 表格第四列）。只有主库是真的重活。
三段链条（脚本都在 `data_processing/`，原始语料都放 `data/sources/`）：

```bash
# ① 原始语料 → 中间 jsonl（可选源各自转换；kaikki 是主源，必做）
#    kaikki → data/sources/etymology_db.jsonl
python data_processing/build_etymology_db_from_kaikki.py
python data_processing/convert_wordnet_to_jsonl.py      # → sources/wordnet/wordnet.jsonl
python data_processing/convert_unimorph_to_jsonl.py     # → sources/unimorph/unimorph_relations.jsonl
python data_processing/convert_morpholex_to_jsonl.py    # → sources/morpholex/morpholex_morphemes.jsonl

# ② 中间 jsonl → 统一索引（约 5 GB；产出 forward/inverted/category/bitmap 4 个索引 + relations）
python data_processing/build_unified_index_v2.py \
  --kaikki data/sources/wiktionary/kaikki.org-dictionary-English.jsonl \
  --wordnet data/sources/wordnet/wordnet.jsonl \
  --etymology-db data/sources/etymology_db.jsonl \
  --unimorph data/sources/unimorph/unimorph_relations.jsonl \
  --morpholex data/sources/morpholex/morpholex_morphemes.jsonl \
  --output-dir data/unified_index_v2

# ③ 统一索引 → 主库（argparse 里只有这两个必填，其余源是可选补充）
python data_processing/build_unified_db.py \
  --index-dir data/unified_index_v2 --output data/unified_db/vocabulary.db
```

> ⚠️ **上面这条链条是按脚本的 `argparse` 与 docstring 核对的，本次未端到端复跑**
> （本机 `data/` 是预建数据）。真正要重建时以脚本 `--help` 为准。
>
> 💡 **不重建全库也能补数据**：如果只是某个源漏导了一类关系，别重跑上面三步（1.66 GB 中间产物 +
> 4.26 GB 主库，而且这条链**从没端到端跑通过**）。V11.32 的做法是**增量回填**：
> `data_processing/backfill_wordnet_relations.py`（默认干跑，`--apply` 才写；写前自动整库备份、
> 单事务、写后按类型逐个对账 —— 任何**旧类型**行数变了就报错）。
> 新源/新类型照这个套路写，不要发明第四条路。
>
> ⚠️ **路径别照抄旧文档**：`docs/README_full_project.md` / `docs/VERSION_HISTORY.md` 里
> 有 V10 期的构建命令，但那里的目录名是 `morpheme/`，**现在已改名 `data_processing/`**。
> 另外 `data/sources/kaikki.org-dictionary-English.jsonl` 是个 **0 字节残留文件**，
> 真正的 kaikki 全量在 `data/sources/wiktionary/` 下（3.3 GB）—— 照名字猜位置会踩这个坑。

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
- **主动回忆测验**：选择题 + 拼写 + **例句挖空**三种题型，答题结果直接反馈给间隔算法（V11.13 / V11.27）
- **学习报告**：7 天趋势 / 难词 TOP / 记忆强度分布 / 进度预测（V11.14）
- **艾宾浩斯学习曲线可视化**：SVG 讲清「复习 vs 不复习」的差异（V11.8）
- **每日学习计划**：今天该学什么、学多少、还剩多少，口径与列表同源（V11.22）
- **词族学习路径**：学会一个词根，一次带走一整族（V11.15 后端 / V11.17 前端 / V11.18 排序 /
  **V11.28 词根·词缀判定** / **V11.30 前缀归一补缺口**）
- **知识图谱**：悬停提示（单词 / 类型 / 深度、关系类型）+ 光标反馈 + **边聚焦真的生效** ——
  「边默认淡化」与「点节点 → 其他边淡化」自 V11.7 起被一个非法选择器废掉了（**V11.31 修**，见第 6.8 节）
- **AI 学习建议 / 记忆提示 / 错词分析**：补上「学→测→诊断→建议」闭环（V11.21）
- **单一数据源**：「⭐ 收藏」已并入单词本，一个概念不再有两套存储（V11.24）

### 6.4 词表导入导出（V11.25 / V11.27）

- **导出**：当前范围 → Anki 可直接导入的 `.txt`（恰好两列 + 文件头，**无需改模板映射**）
  与 Excel 友好的 `.csv`（UTF-8 BOM）
- **导出挖空卡**：当前范围的例句做成 Anki **Cloze** 卡（`#notetype:Cloze` + 单列
  `{{c1::word}}` 标记），可直接放进 Anki 做语境记忆（V11.27）
- **导入**：认 Anki 文件头（`#separator` / `#html` / `#columns` / `#deck` / `#tags`）、
  特殊列（`#tags column` / `#deck column`）、引号字段、HTML 内容；**逐行自动嗅探分隔符**（兼容用户手写的混合格式）
- 空范围导出**不生成文件** + 红字警告（**失败不许伪装成成功**）；
  **挖空卡不许被当词表再导回来**（否则 `{{c1::word}}` 会被读成一个"单词"，且不报错）

### 6.5 例句挖空（V11.27）

给一句**真实的英语句子**，把目标词挖掉让人填回来 —— 前两个题型测「词 ↔ 释义」，
这一种测「词在句子里」。数据来自主库 `words.examples`（32.7 万条有例句的词条，占全库 13.7%）。

- **先切句再筛**：原始例句常常是一整段多句；不切句直接按长度筛会砍掉一大半
  （常用词样本实测 65.2% → 69.8%，全库窗口 24.4% → 28.3%，`node tests/measure_cloze_coverage.js` 可复现）
- **过滤只收"能当题"的句子**：不含该词的、古体排印（`impoſſible`）、编者省略（`[…]`）、
  方括号补字（`[They]`）、诗句换行（` / `）、引号被截断的、露骨内容的，一律不要
- **确定性择优**：同一份输入永远挑出同一句话（否则测试钉不住，用户也会遇到"刚才那句明明可以"）
- **零题不算"答完了"**：没有可用例句时留在加载面板说明原因，
  并把「库里没有可用句」与「查询失败（可重试）」**分开报**

### 6.6 词族质量：词缀不许再冒充词根（V11.28）

- **问题**：`stem_of()` 把派生词缀也归一成「词干」，于是 `happiness` 的词根是 `happ` + **`ness`** ——
  `ness` 挂着 **10,848** 个词，按「常用词优先」一排，它的「同族词」就成了
  `business / darkness / weakness / witness…`，真正该学的 `happy` 被挤出第一页。
  `portable`（词根 `abl`，4,208 词）→ `available / able / considerable` 同理。
  **实测 40 个词里 11 个（28%）词族是错的。**
- **判据一：规模上限 `MAX_ROOT_FAMILY = 1400`**（量出来的，不是拍的）——
  82 个真词根样本实测最大是 `pseud`=**1,292**，词缀/重构形最小是 `bil`=**1,451**，
  `[1292, 1451]` 是一段空档。上限还顺手兜住**没法枚举**的 PGmc/PIE 重构形
  （`yet` 6,217 / `idd` 3,081 / `atjan` 2,675…）。
- **判据二：词缀表（14 条）只补 674–1394 这一段** —— 这一段词缀与真词根**规模分不开**
  （`hood` 674 是后缀，可 `phot` 1,181、`form` 665 都是真词根），只能逐个列。
  表内容：`hood / ment / ship / som / ical / ability / acioun / iser / isen / ist / trans / under / counter / poly`。
- ⚠️ **「项目里已有的清单」不等于「能直接拿来用的清单」**：
  `rules/morpheme_variant_rules.json` 列的是**前缀**变体，一量才知道 `sum`(91) / `por`(103) /
  `com`(68) / `con`(86) 这些前缀词干**恰恰是合法的具体词根**（assume / pore / come / cone 各族），
  一刀切会**毁掉真词族**。已加**反向断言**钉住它们不许进词缀表。
- **降级要如实说**：整族只剩词缀时返回 `family_kind='affix'`，界面上明示「共享的是词缀、未必同源」；
  被判掉的词根连同**规模与理由**通过 `roots_ignored` 一并返回
  （静默少几个词根 = 用户只会以为功能坏了，这和静默污染一样不可接受）。
- 效果：可疑词干占比 **11/40 (28%) → 0/40 (0%)**；`happiness` → `happy / happen / happening`，
  `portable` → `report / portion / transportation`。脚本 `tests/measure_family_quality.py`
  可复现（同一份 40 词样本的前后对照）。

### 6.7 词族补缺口：词源只给带前缀拉丁形态的词（V11.30）

- **问题**（T3 卡上挂了很久的一条）：`export` / `support` 查不出 `port` 这一族。
  根因**既不是数据脏、也不是排序**，而是**词源链里只给了带前缀的拉丁形态** ——
  `export` 的 target 只有 `exportare`（= ex + portare）、`support` 只有 `supportō`（= sub + portare），
  **没有裸词根形态**，所以归不出 `port`；而 `import`（target 含 `portō`）与
  `report`（含 `portāre`）都正常。T3 卡原先记的「数据缺口」**不准**。
- ⚠️ **第一版做法翻了车，留在这里当反面教材**：直接拿一张 56 个前缀的表做**字符串剥离**，
  只要求「剥完的词干是已有词根、且字面出现在词里」—— 新增 **43,619 对、覆盖 36,689 词（9.20%）**，
  接上的头号「词根」竟是 **`mun` +768**（例词 `autoimmune` / `anticommunism`），
  还有把 `counter*` 全吸走的 `unter`（**+754**）与 `tomy`（+321）—— **全是字母巧合**。
  换成「剥完的形态得是语料承认的 target」（`chain`）也只降到 33,189 对 / 7.46%，仍过宽；
  再加「只救没族的词 + 纯字母词 + 词根规模 ≥ 20」后，仍有 `adespota→spot`、`africa→ric` 这类误接。
- **最终三条判据（都量得出来，见 `tests/measure_family_prefix_gap.py`）**：
  1. **chain**：剥掉前缀后剩下的形态，必须**本身就是语料的某个 target**
     （`exportare` 剥 `ex` → `portare`，而 `portare` 正是 `report` 的词源 target）。
     不猜前缀，而是问「语料自己承不承认这个形态」。
  2. **正字法对齐**：词根必须**正好从被剥前缀的位置开始**（`export` 剥 `ex` 后 `port` 就在开头）。
     只要求「字面在词里某处」时，`adespota` 会被 `de` 剥出 `spot`。
  3. **词根不许本身是前缀形体**：否则 `expert` 会接上 `per`(699)。前缀表**只留复核过样例的 17 个**
     （`trans / inter / dis / pre / per / pro / sub / sup / ex / de / in / re / co / ec / ob / ab / ac`）。
- **永不发明新词根**：落点必须已经是语料里的合法词根（规模 ≥ `PREFIX_ROOT_MIN = 20`），
  所以这一层只会「把词接到已有词根上」，不会造出 `mun` 这种假词根。
- **实测**：索引 **88.8 万 → 89.3 万**对（新增 **5,145** 对 / 涉及 **5,113** 词 / **1,116** 个词根），
  建索引 44.6 秒；`port` 族 **191 → 235**（`export`、`support` 都进来了，`support` 词频最高升到第 1 位）。
- **副作用为零（都验过）**：V11.28 的词族质量测量仍是 **0/40（0%）**；
  `happiness` / `portable` 的行为一字未变；**第一遍的边集合实测差集为空**（基础索引没被动过）；
  反向约束钉住 `expect` 不许接上 `pect`(13)、`per` / `trans` 这类前缀形体不许当词根。

### 6.8 图谱悬停与边样式：CSS 的直觉在 cytoscape 上不成立（V11.31）

- **问题（T2）**：交接板上一直记着「图谱的两条告警」。真实浏览器里加载**同一份样式表**实测是
  **5 条样式类告警**（再算上 cytoscape 对自定义 `wheelSensitivity` 的提示，完整建图一次是 **6 条**）：
  `tooltip` ×2（node / edge 各一 —— 它**不是** cytoscape 的样式属性，3.28.1 整个 bundle 里出现 **0** 次）、
  `cursor: pointer` ×1（同样不是）、`node:hover` / `edge:hover` 各 1 条（cytoscape **没有 `:hover` 伪类**）。
- ⚠️ **真正严重的不是告警，是「静默降级」**：cytoscape 遇到非法选择器**不是忽略它**，
  而是把它**砍成只剩类型部分** —— `node:hover` 等同 `node`、`edge:hover` 等同 `edge`，
  于是这两块**命中所有节点 / 所有边**。判据（可复现，不用浏览器）：
  `cy.$('#a').is('node:hover') === true` —— `is()` 与样式引擎调用的是**同一个** `selector.matches()`。
- **后果**：`edge:hover{width:3, opacity:1}` 排在 `edge{1.2,0.35}` / `.highlighted` / `.dimmed-edge`
  **之后**，把它们全盖掉。真实浏览器实测（`ele.style()` 读计算值）：

  - 默认：width **3** / opacity **1** → 修好后 **1.2 / 0.35**
  - `.highlighted`：**3 / 1** → 修好后 **2.5 / 1**
  - `.dimmed-edge`：**3 / 1**（本该 0.1）→ 修好后 **1.2 / 0.1**

  → 「边默认淡化，减少视觉干扰」与「点节点 → 其他边淡化」**从 V11.7 起从未生效**，导出 PNG 同样受影响。
- **修法**：删掉 `tooltip` / `cursor` 两个假属性；`:hover` 规则换成 `node.hovering` / `edge.hovering`
  并由 `mouseover` / `mouseout` 事件切 class；tooltip 用**无依赖的 HTML div** +
  `renderedPosition` 定位（不引 `cytoscape-popper`，省两个 CDN）；光标改容器元素的 `style.cursor`。
  顺手修掉一条同类潜伏：`ctx.cy.on('mouseleave', …)` —— cytoscape **没有 `mouseleave` 事件**
  （bundle 里 0 次），那段鱼眼复位**从来没触发过**，改用容器上的 DOM `mouseleave`。
- **实测（真实浏览器，修复前后同一探针）**：样式类告警 **5 → 0** 条；三态回到设计值；
  节点悬停 `border-width` 0 → **2**、`z-index` 10000（⚠️ 必须高于中心词的 9999 ——
  cytoscape 同特异度时**后写的规则整体获胜**，写成 1000 会把中心词压到别的节点下面）；
  悬停节点显示「单词 / 类型 / 深度」、悬停边显示「关系类型」。
- **为什么要补一条机验守卫**：无头回归用的是 cytoscape **桩**，**从不解析样式表** ——
  这毛病藏了几个版本，19 节全绿也照不出。于是新增**第 20 节**：把真实传给 `cytoscape()` 的
  样式表逐条比对**属性名 + 伪类白名单**（白名单**不许手抄**，用
  `tests/extract_cy_style_whitelist.py` 从同一版本的 bundle 里提取；CDN 版本一变就报错提醒重新提取）。
  `tests/_falsify_v1131.py` 用 6 项（含 3 项反向约束）证明这条守卫真的有牙。

### 6.9 关系数据补导入：同一张清单抄在三处，两份只有 6 项（V11.32）

主库的关系数据来自五个源，但**导入层比源少了 11 个字段**。这一节记的是「为什么会静默丢 30 万条」，
以及防止它再发生的三条规矩。

**事故形状**（值得记住，因为它**不报错**）：

| 位置 | 当时状态 |
|---|---|
| `data_processing/convert_wordnet_to_jsonl.py` | docstring 列了 **17 个**关系字段，**全部**写进了 `wordnet.jsonl` ✅ |
| `data_processing/integrate_wordnet.py` | `field_mapping` **只有 6 项** ❌ |
| `data_processing/build_unified_index_v2.py` | 同一个 `field_mapping`，**同样 6 项** ❌ |

**两份停在 6 项 → 改哪一份都不会变红。** 下游照旧少 11 个字段、**没有任何一步报错**，
连 `classify_relation()` 里早就写好的 `meronym` / `holonym` 分类行也一直空着（设计时想做、实现时漏了）。

**三条规矩**：

1. **清单只有一处**。字段 → `relation_type` → 分类槽全在 `data_processing/wordnet_fields.py`；
   三个消费方 + 测量脚本一律 import，**import 失败要炸，不许退回旧表**（退回 = 又一次静默降级）。
2. **检查要双向**。「A 表 == B 表」这类检查对本病**完全无效**（两份都缺同样的项，比对自然通过）。
   必须有一条**读源的 key、要求都在映射里**的反方向检查 —— 见 `check_wordnet_field_map.py` §3
   （行等距抽样 1,000 条真实记录，且有内建自检：塞一个假 key 必须变红）。
3. **改 4 GB 的库要能回滚、也要能证明没弄坏旧的**。三步：备份 → 单事务 → 按类型逐个对账
   （不接受"总数看起来差不多"）。`backfill_wordnet_relations.py` 默认**干跑**，`--apply` 才写。

**落地结果**：`relations` 464 万 → **494 万**（+301,195）、`relation_categories` 485 万 → **516 万**、
`relation_type` 11 → **21** 种，**12 个旧类型行数一条没变**。前端同时补齐 21 个类型名与颜色
（顺带修掉 `etymology_relation` 153 万行、`morphophonology` 30.4 万行**一直没有中文名**的问题）。

⚠️ **两个已知未修**（详见 `docs/RELATION_ROADMAP.md` §9.4 / §9.5）：
① `/api/word/<w>/network` 的 `LIMIT` **没有 `ORDER BY`**，SQLite 按 rowid 取，
新回填的行 rowid 在末尾 → **系统性落在截断线外**（`tree` 只返回 `{derivation: 60}`，
而库里明明有 holonym 3 / meronym 13）；同一批数据在 `/api/word/<w>/relations` 里**完整可见**。
这条**不是本次引入的**，是补完数据才暴露的。
② `related`（兼容字段，= `similar_to` ∪ `also_see`）与新导入的两个类型有 **53,547 对重复**，
删它要动 145k 行既有数据，与「旧数据一条没变」冲突，因此**故意保留**。

### 6.10 反义关系分层：先订正自己的基线，再决定「清什么」「不做什么」（V11.33）

这一节记的是一次**结论被数据推翻**的过程 —— 路线图最初写「23,689 条反义里 13% 是噪声」，
实测发现那个口径把**构词方式当成了噪声标签**。

**错在哪**：「带否定前缀」被直接当成「脏」。可 `happy → unhappy`、`possible → impossible`、
`regular → irregular` 全都带否定前缀 —— 那是最该教的反义词。原文档举的四个噪声样例里，
`abled → disabled` 本身就是完全正常的反义。按那个口径清洗，等于**把最好的反义词删掉**。

**重新量（判据落在数据侧：这个词在不在 WordNet 的 147,306 条人工编目里）**：

| 情形 | 条数 | 占全部 | 处理 |
|---|---:|---:|---|
| 结构非法（`antonym(s) of “independent of references`、`by choice`） | 535 | 2.26% | 前端**隐藏**，并显示隐藏了多少条 |
| 生造/冷僻否定形（`nonabhorrent`，带前缀侧不是词条） | 1,717 | 7.25% | 单列一格「生造形」，**仍然展示** |
| 否定派生但两侧都是词（`happy/unhappy`） | 4,037 | 17.04% | 单列一格「否定派生」 |
| 两侧都可分级（`hot/cold`） | 4,807 | 20.29% | 细类记 `等级反义` |
| 其余词级反义 | 12,593 | 53.16% | 正常 |

真噪声 **9.5%**，而不是 13%。

**三条规矩**：

1. **判据的方向就是设计。** 该看的是「**带前缀那一侧**是不是词条」，不是基形。
   看反了会误杀 `finity/infinity`、`abled/disabled`、`scathed/unscathed` —— 它们的基形
   都不是独立词条（逆构/黏着形），但派生形是，这 58 条全是真反义。
2. **判据要落在数据侧，不能落在字符串上。** 「带否定前缀」是字符串特征，会同时命中
   `unhappy`（要留）和 `nonabhorrent`（要标）。真正分得开它们的是词表 membership。
   ⚠️ 也**不能拿 kaikki 当词表**：它 1.36M 条，连 `nonabhorrent` 都收，等于判不出来。
3. **能标就不删。** `unbiblical`、`hittable/unhittable` 在 WordNet 里没有但确实是词，
   删错不可逆；所以「生造形」只单列、不隐藏。只有**结构上不可能是词形**的才隐藏，
   且隐藏数必须显示出来（降级不许静默）。

**明确不做的**：「互补 / 等级 / 关系」三分。实测有 POS 的只有 30%，两侧都可分级的只有 29%，
而「互补 vs 关系」**没有任何数据源**（WordNet 的 antonym 指针不分类型）。
硬做三分就是把猜测写成事实。只输出有证据的标签（两侧都有比较级 → `等级反义`，其余记 `词汇反义`）。

**落地结果**：25,365 条分类槽改写，`relations` **4,940,254 条一条没变**、
`relation_categories` **5,156,540 条一条没变**、非反义分类行签名未变、重算 **0 行不一致**；
`sub_category` 从 2 种（kaikki 英文 `antonym` / wordnet 中文 `反义关系`）变成 4 种中文子类。
守卫 `check_antonym_taxonomy.py`（规则↔库逐行重算）+ `check_antonym_backfill.py`（小库 9 组断言）
+ `_falsify_v1133.py` **10 项**（含 2 项反向约束：把守卫自己的判据放水，必须变红）。

⚠️ **两个如实记下的**（详见 `docs/RELATION_ROADMAP.md` §10.4 / §10.5）：
① **义项级反义被拍平成词级**（`buy → cheap`、`free → literal`），全部来自 kaikki；
库里没有义项 id 可引用，**清不掉**，只能记录。
② kaikki 侧**其余 6 个语义关系**的 `sub_category` 仍是英文字段名（`related` 92,805 /
`synonym` 41,816 / `hyponym` 34,735 / … 合计 **183,041 行**）—— 纯展示命名缺陷，
单独一项做，不混进这次提交。

### 6.11 释义按「条目」拆分：前 5 条不再被第一个条目独占（V11.34）

这一节记的是**「看起来是加功能，其实是修截断口径」**的一次。

**问题**：`words` 表一行不是「一个词」，是「词 + 词性 + 词源组」条目 —— `bank` 13 行、
`set` 13 行、`run` 9 行、`draw` 7 行（211 条释义）。后端 `query_word_metadata()` 按行序把它们
拍平成**一个**列表，前端再 `slice(0, 5)`。于是：

| 实测（`tests/measure_polysemy_gap.py`，全量一遍过） | 数值 |
|---|---:|
| 拍平后超过 5 条的词 | 26,097（**1.85%**） |
| 其中「前 5 条全来自同一个条目」 | **12,732（48.79%）** |
| 被前 5 条完全挡住的「条目×词」 | 85,571（3.59%） |

撞上的恰好是最高频的词：`draw` 211 条 / 7 条目、`run` 183/9、`break` 182/8、`cut` 155/9、
`take` 149/6、`set` 147/13。查 `bank` 永远只看到「银行」那个名词条目的前 5 条 ——
动词、河岸、堆、专名**在界面上没有任何入口**（只有一句「还有 N 条释义...」）。

**怎么修**（**数据库一条没动**）：
- 后端新增 `entries`：逐条目 + `def_indices`（**归属分区**：每句释义只归第一个收录它的条目）。
  释义文本仍只有 `merged.definitions` 一份，组里只放下标 —— 不复制文本、不改库。
- 词性归一抽成 `web_service/pos_norm.py`（**唯一一份**，前端不另写表）：31 种原值里
  `adjective`/`adverb` 只来自 wordnet，不归一会让 `set` 同时出现 `adj` 和 `adjective` 两组。
- 前端默认露 **2 组 × 2 条**，其余**一律报数**（「还有 N 条释义…」/「还有 N 组（M 条释义）…」）。
  只有一组时**完全保持 V11.3 的样子**（5 条 + 报数），98% 的词零变化。
- 释义翻译从「写死前 5 条」改成「**按当前可见下标**翻」：展开某组时补翻新露出来的那些，
  「翻译中…」只在真有请求在飞时显示。

**组标签只写「词性 + 序号」**（`名词①` / `名词②`）：同源同词性的多行有 29,801 组，
但词源文本能区分开的只有 **35.14%**（wordnet 等源根本没有词源字段）—— 把词源印在标题上，
一多半是空的，剩下的是 `Proto-Indo-European *bʰeg-` 这种用户看不懂的东西。

**故意不做的**：不过滤专名（`happy` 的 `name` 组有 10 条「A male given name」），
只把它排到最后（`pos_rank=28`）。「什么义项不值得看」是用户的判断，不该由代码单方面决定。

---

### 6.12 语域 + 主题打标：源里有、库里 0 条，而且只对「那一条释义」成立（V11.35）

这一节记的是**「补一个字段」为什么会变成新建一张表**。

**先订正路线图的两处前提**（第三次了）：
- 「语域覆盖 **14.7%**」→ 实为 **9.76%**。旧值拿「标签出现次数」除以「条目数」，两个分母混用。
- 「语域标签 **15 种 / 220,099 次**」→ 实为 **14 种 / 190,878 次**。旧值是逐行子串计数：
  `formal` 把 `informal` 数了进去，`archaic` 命中了词源正文里的「archaic」。

**真正的原因不是标签稀疏**：`words` 表**根本没有 tags 列** —— 建库脚本
（`build_unified_db.py:161-166`）只取 `sense['glosses']`，`sense['tags']` 与 `sense['topics']`
**整段被丢掉**。所以界面上从来没人见过语域，不是因为少，是因为没导入。

**为什么只能打到义项上，不能打到词上**（`tests/measure_register_gap.py` 一条命令产出）：

| 实测 | 数值 |
|---|---:|
| 义项级语域覆盖 | **9.76%**（174,421 / 1,787,236 义项） |
| 条目级语域覆盖 | 9.75%（145,583 / 1,492,836 条目） |
| 带语域条目里**全部**义项都带标签 | 116,569（**80.07%**） |
| 带语域条目里**只有部分**义项带标签 | 29,014（**19.93%**） |
| 一个义项带几个 topic（平均） | **3.65** 个（层级累积，不是并列） |
| topics 词表 / Top-80 累计覆盖 | **721** 种 / **90.23%** |

`bank` 就是反例：第 5 条释义「Money; profit.」标了 `slang`，第 1 条「A branch office…」没标。
按词打标会把整个 `bank` 说成「俚语」，用户会以为「银行」那个义项也是俚语。

**怎么修**：
- 新表 `word_sense_tags(word_id, def_index, kind, tag, rank)`，写入 **1,068,425 行**
  （语域 195,854 / 主题 872,571），覆盖 317,369 个 `words` 行。**旧表一行没动**（前后签名比对）。
- 收敛表 `web_service/register_taxonomy.py` 是**唯一权威**：14 个语域 code → 6 个组、
  80 个主题的中文名、`primary_topic()` 判据。**前端一份表都没有**（铁律 12）。
- **`def_index` 对齐是证出来的**：建库按 sense 顺序对每条非空 gloss 追加一条，所以
  「第 k 条非空 gloss == 第 k 条 definition」。回填逐行断言，不符就整事务回滚；
  干跑对全部 1,492,835 行核对，0 条不符才允许写。
- **「最具体的那一个主题」= 全表频次最低的那个**（同频按字典序）。依据只有一条可测事实：
  越具体的类目挂的词越少（99,022 → 78,167 → 64,201 → 38,483 → 16,299 单调递减）。
  表外的 641 种 topic **照样入库、不显示，但报数**（`tag_stats.topics_hidden`）。
- **态度标签故意不纳入**：`derogatory`/`vulgar`/`humorous`/… 共 **65,568** 次，
  那是「说话人的态度」，不是「使用场合」，混进来用户没法用同一个心智模型理解 ——
  归路线图第 10 项。

**故意不做的**：不把 721 个 topic 全显示（长尾 48 种只出现 1 次，收益极低）；
不拿 WordNet 的 836 个主题名当筛选清单 —— 按「挂了哪些词」折叠后只有 **458** 个不同词集，
它是同义词重复计数，不是 836 个主题域。

---

### 6.13 搭配网络：先发现「语料是带标注的」，再谈共现（V11.36）

**开工先量前提，结果挖出一个既存缺陷**：`data/sources/brown.zip` 是**带词性标注**的 Brown
（`The/at Fulton/np-tl County/nn-tl …`），而旧 `word_family.py::count_words()` 用 `[A-Za-z]+`
在整行原文上 `findall`，把 `np` / `tl` 切成「单词」；再靠「只保留全小写」过滤，而标签本来就是
全小写 —— 一条不剩全留下了。

| 实测（`tests/measure_collocation_gap.py`，6 节，只读全量） | 数值 |
|---|---:|
| zip 条目 / 真实语料文件 / 元数据 | 504 / **500** / 3（`CONTENTS`·`cats.txt`·`README`） |
| whitespace token → 真词 token | 1,161,192 → **998,360**（标点 12.73%） |
| 原始标签种类 → 归一后基础词性 | **472 → 80**（实际出现 69 种） |
| 只被旧实现数出来的「小写词」 | **775 种 / 772,939 次**（其中纯标签串 241 行 / 772,405 次） |
| 旧的 `word_freq` 频次第一 | **`nn`（169,970）**，比 `the`（62,946）还高 |
| `in` 的频次 | 旧 **142,488** → 真值 **21,337**（6.7 倍） |
| 词型 / 候选 target（名·动·形，频次≥5） / 候选搭配词（≥2） | 46,695 / **11,282** / 26,664 |
| 语料词型 ∩ 主库词形 | 41,003（87.8% 词型，**99.13% token**） |
| **主库 141 万词形里在语料中出现过的** | **2.9%** —— 其余 97.1% 永远不会有搭配数据 |

**门槛是量出来的拐点，不是拍的**（窗口 ±4、句内不跨行）：只留实词时 `count≥2` 只覆盖 70.7% 的
target；**加上介词/小品词（`in`/`rp`/`to`）→ 94.2%**（10,628 target / 149,051 对）；
再放到「全部词性」是 99.6%，代价是把 `the`/`and`/`is` 写成「搭配」。

- **PMI 只当门槛，次数才是排序**：PMI≥3 的 8,556 对里 52.8% 至少一端频次 <50
  （`dolce → vita` 14.61、`take ← hetman`）。纯 PMI 排序会把 `count=2` 的生僻词顶到最前，
  纯次数排序又会把 `people`/`so`/`never` 带进实词组。所以 **`PMI ≥ 1.0` 当门槛
  （只滤掉 8% 实词对，覆盖一个不少）、组内按次数降序、PMI 做并列次序**。
- **两组分开**：实词（看共现强度）与介词/小品词（看出现频率）**可信度含义不同**，
  混在一排会让用户误读。
- **语料读取只许一份实现**：`web_service/brown_corpus.py`（`TEXT_FILE_RE` / `norm_tag` /
  `POS_LABEL` / `is_word` / `iter_sentences`，带 6 组自检）。`word_family.py` 改成调用它，
  `word_freq` 重建后**纯标签串 0 行**，`tests/test_word_family.py` 101/101 仍全绿。
- **独立小库而不是往主库加表**：`data/collocations.db` 的键是**词形文本**，不需要与 `words`
  逐行 JOIN，所以是「派生数据 → 独立小库」。`meta` 表存门槛（`window`/`min_count`/
  `min_target_freq`/`corpus_tokens`），查询层照读，**代码里没有第二份**。
- **守卫能独立复算**：库里另存 `targets(word, freq, pos)` 与 `colloc_freq`，守卫用
  `(count, fa, fb, N, 2W)` 从零重算 PMI —— 而不是拿生成它的代码自证。

**如实记录的已知未修**：① 97.1% 的主库词形永远没有搭配（100 万词语料的上限，
「没搭配」≠「没搭配」）；② 654 个 target 所有共现都 < `min_count`，返回 `no-data`；
③ 小语料 PMI 噪声压不完（`set` 左侧仍是 `hereunto(7)`）；④ 语料是 1961 年的 Brown，
不代表当代口语。

---

### 6.14 ECDICT 补充库：三个前提里有两个是错的（V11.37）

**为什么接**：`docs/EXTERNAL_DATA_SOURCES.md` 把自家缺口量了一遍 —— 音标只有 **5.88%**
（139,948 / 238 万行）、**一张屈折表都没有**（搜 `went` 落不到 `go`）、中文释义完全依赖在线翻译
接口（503 时整块空白）、没有任何难度分层。ECDICT（MIT，770,611 条）一块数据同时补这四块。

**开工前先把「里面装的是什么形状」量清**，结果三个前提里两个被推翻：

| 我原来以为 | 实测 | 后果 |
|---|---|---|
| `exchange` 能解出 **196,391 条边** | **81,177 条**（去重后）。196,391 里含 58,625 个 `0:` 与 58,625 个 `1:` —— 那是**元数据**（`0:原形 / 1:类型`），不是边 | 若按 196,391 建表，边表会**大一倍多**，且 `go → went` 会存两遍 |
| `1:` 的值是**单一类型** | 是**单字母类型码的拼接串**：13 种取值，`pd` / `dp`（过去式+过去分词同形，如 `cut`）、`s3` / `3s`（复数+三单同形）、`s3d`、`ip` 共 **12,006 条是复合码** | 不拆开就与「原形侧」的 `d:`/`p:` 边对不上，去重失效 → **多出 11,416 条假边** |
| ECDICT 音标是**纯 ASCII 记法** | **混排记法**：69.59% 含 IPA 字符（`ə`/`ʊ`/`ɑ`/`ɡ`），28.28% 全 ASCII，但重音一律 `'`、长音一律 `:` | 说「ASCII 记法」是错的；正确的说法是「英式混排记法，与主库 IPA 不是一套」 |

**做法**：独立小库 `data/ecdict.db`（71.4 MB，与主库无 JOIN），三张表 ——
`entries`（770,611 行）/ `inflections`（81,177 条边，`form` 上有索引供反查）/ `meta`（11 条，
存源文件 sha256、边数、`dangling`、`phonetic_raw`、音标体系说明）。查询层 `web_service/ecdict.py`
只读，新接口 `/api/word/<w>/reference`。

**三条不许含糊的边界**（都进了守卫）：

1. **音标不许冒充**：`phonetic` 是 ECDICT 的英式写法，`words.pronunciation` 是真 IPA
   （JSON 数组、`/ˈdɪk.ʃə.nə.ɹi/`）。字段名分开，并下发 `phonetic_scheme`；`phonetic_raw:true`
   表示这条是**未规范化的原始串**（全库 23 条，形态是 `'/ˈkə:rmədi:/'`、`'英 [bəˈruːk] 美 [...]'`
   —— 别的词典条目被整段抓进来）。**不清洗**：清洗规则要覆盖「斜杠是真内容」的情况，越洗越容易改错。
2. **排名不许当频次**：`bnc_rank` / `frq_rank` 是**排名**（越小越常见，截断在 50,000 / 47,062），
   列名就叫 `*_rank`，前端文案必须带 `#`（`#3,332`）。这是 V11.36「单位不同却直接比大小」的预防针。
3. **查不到的要说清是哪一种查不到**：`db-missing`（库没建）/ `no-entry`（ECDICT 里没这个词）/
   `inflection-only`（只有屈折、没有正文条目，如 `abacuse` 是 `abacus` 的古拼写）三态分开。

**`dangling` 是故意保留的**：1,260 个 `0:` 指针指向的原形**不在 entries 里**（`abacuse` /
`accustome` 这类古语条目）。不丢弃、不静默 —— 入库、写进 `meta`、接口下发 `stats.dangling`、界面显示。

**验收**：`tests/check_ecdict.py` **232 项断言**，其中 §3 用**外部英语事实**当判据（`go→went/gone/
going/goes`、`child→children`、`good→better/best`、`mouse→mice`），而不是「构建脚本这么说」；
§4 有**判据自检**（两个内存库证明 `bad_kinds` / `bad_tag_codes` 不是恒真恒假）。
假绿检验 `tests/_falsify_v1137.py` **16 项全 HIT**（含 1 项反向约束 + 3 项数据侧）。

### 6.15 极性 / 语义韵：先推翻自己上一轮的覆盖率，再谈「搭配词是褒是贬」（V11.38）

**为什么接**：V11.36 的搭配面板只回答「谁跟谁一起出现」，不回答「一起出现的词偏褒还是偏贬」。
语言学上这叫**语义韵**（semantic prosody）：`cause` 偏向坏结果、`provide` 偏向好结果 ——
这是「搭配」和「褒贬」两件事的交点，也是外部数据源调研（`docs/EXTERNAL_DATA_SOURCES.md`）的第 2 步。

**开工第一件事又是量自己的文档，这次推翻的是自己上一轮写的覆盖数字**（连续第六次「文档数字不准」）：

| 口径 | 实词搭配词覆盖 | 按共现次数 | 能算出语义韵的 target |
|---|---|---|---|
| 「词典里有这个条目就算覆盖」（**上一轮写的 69.37% / 85.60% / 95.07%**） | 7,276 / 10,489 | 85.60% | 7,564 = 94.82% |
| 「查到了，但它没告诉你任何褒贬」→ **有非零极性** | 3,841 = **36.62%** | 54.01% | 6,421 = 80.49% |
| 再加「至少 25% 的义项有极性」→ **最终采用** | 3,130 = **29.84%** | **33.66%** | 5,362 = **67.22%** |

旧口径一半以上是虚高：SentiWordNet 里 **76.33% 的 synset 是纯客观的**（Pos=Neg=0），
「查到了」和「它告诉了你褒贬」是两件事。

**先把源文件的形状量清**（`data/sources/SentiWordNet_3.0.0.txt`，13.0 MB / 117,686 物理行）：
6 列全 tab 分隔、117,659 条数据行 + 26 条注释、**坏行只有 1 条**（文件末尾 `\t\t\t\t#\t`，
Pos/Neg 为空 —— 上一轮的 `measure_polarity_coverage.py` 用 `try/except ValueError` **把它静默吞了**）；
POS 只有 `n` / `a` / `v` / `r` 四种（**没有 `s`**，WordNet 的卫星形容词并进了 `a`）；
term 206,941 → 去重 **147,306 个词形**，其中**多词表达 64,188 = 43.57%**（`ready_to_hand` / `out_of_reach`）、
**含数字 634**（`2-dimensional`、纯数字 `0`..`9`）→ **不可用 68,437**，剩 **82,810 个单单词词形**。

**聚合口径的三个决定，每个都是量出来的**：

1. **只用非零义项**。全平均会把 `kill` 稀释成 **+0.000**（只算非零义项是 **-0.238**）——
   把 76.33% 的客观义项算进平均，等于「**用 0 冒充中性**」，比不给更糟。
2. **按义项序号 `1/N` 加权**（`#1` 权重 1.0、`#2` 0.5 …）。等权 vs 加权的实测差异：
   平均绝对差 0.0040、差 >0.1 的词形 **1,430** 个、**极性方向翻面 1,136** 个 —— 不是可以忽略的差别。
3. **`share = n_polar / n_senses` 当可用性门槛（0.25，只在 `build_polarity.py` 里定义一次）**。
   `bank` 18 个义项里只有 1 个有极性（share 0.056）→ **`polarity = null`**，不给出那个 +0.375。

**五种状态不许合并**（合并就是把「没查」说成「中性」）：
`ok`（有极性且 share 够）/ `low-share`（`bank` 这种，`polarity` 为 `null` 但保留 `polarity_raw`）/
`objective`（词典收录、义项全客观：`people` / `table` / `chair`）/ `not-found`（**闭类词** `the` / `of` /
`to` / `and` WordNet 根本没收，跟 `zzznotaword` 一样归这档）/ `db-missing`（库没建）。
为了分清 `objective` 与 `not-found`，库里多建一张 `objective_word` 表（53,089 行）——
**29,721 + 53,089 = 82,810**，两表互斥且并集完整。

**语义韵 ≠ 这个词自身的褒贬**：`bad` 的语义韵 ≈ **+0.027**，因为它最高频的搭配是
**`good`（12 次，+0.649）** —— `good or bad` 对举。同理 `enemy` +0.032、`sad` +0.249。
换词性组救不了（G1 现状 11/14、G2 排副词 9/12、G3 排专名 11/14、G4 只形+动 10/11）。
所以界面**不许只给一个分数**：分数旁边必须显示**主导词 chips + 证据量**（`bad` 一眼就能看出是
`good` 在主导），并明确写「**不是这个词自己的褒贬**」。

**双门槛（次数 + 占比）缺一不可**：`goodness` **-0.833**（唯一搭档 `badness`×3）、
`shock` **+0.850**（唯一搭档 `mild`×2）、`fake` +0.775（`therapeutic`）—— 数学没错，
但那是一个搭配词，不是语义韵。门槛 `prosody_min_tokens = 10` 且 `prosody_min_share = 0.15`，
写进 `meta`、不在代码里另写一份；**语义韵的分母是「有极性的次数」而不是「总次数」**
（否则未标注的词被当成 0），证据代表性由 `evidence_share` 单独表达。

**做法**：独立小库 `data/polarity.db`（1.8 MB，与主库无 JOIN，键是纯词形文本）+
查询层 `web_service/polarity.py`（单查 / 批量 / 聚合**共用同一条查询路径** `_batch_rows`）+
接口字段（不是新接口，挂在 `/collocations` 上）；前端 11 个新名字**全部通过已有的模块展开**，
不写进 `app.js`。语义韵必须用**全量**实词搭配算（拿前 8 条算出来的是「第一屏 8 个词的倾向」），
所以 `collocation.py` 加了 `include_all` 参数——**但 `CONTENT_MIN_PMI` / `CONTENT_POS` 判据仍然只有一份**。

**验收**：`tests/check_polarity.py` **170 项断言**（6 节），其中 §5 的「独立复算」由守卫**自己查库自己算**，
不调 `compute_prosody`（否则分母改坏了两边一起变、永远相等 = 拿它自证）；
§3 用**外部英语事实**当判据（`good` 与 `bad` 的差 >1.0、`kill` 不许被稀释成 0、
`people` 与 `the` 的 reason 必须不同）。假绿检验 `tests/_falsify_v1138.py` **13 项全 HIT**
（含 1 项反向约束 + 3 项数据侧），无头回归新增**第 26 节**（10 条断言，含「不可用绝不给 `0.000`」）。

### 6.16 当代词频：把词族排序从 1961 年拉到现在，但两份口径不许混（V11.39）

- **问题不是「词频不准」，是「96% 的成员根本没有词频信号」**。词族排序（V11.18）的第一信号
  是 `word_family.db` 的 `word_freq`（21,569 个词形，语料是 **1961 年**的 Brown，100 万 token）。
  抽 400 个词族的 32,813 个候选成员实测：**Brown 只命中 931 个 = 2.84%** —— 其余 97% 实际在按
  「义项数」排，而义项数跟常用度基本无关。换 wordfreq 之后命中 **7,204 = 21.95%**。
- **开工先量「函数给的值到底属不属于这个词」**（这一步救了一次）：
  `zipf_frequency('e-mail') = 4.61`、`zipf_frequency('well-known') = 5.3` —— 可这两个词
  **都不在词表里**，因为该函数会**先分词再查**（`e-mail` → `e` + `mail`）。所以口径定成：
  **`iter_wordlist` 是唯一白名单，先按 `^[a-z]+$` 过滤，再取值**；顺序反了就会给不存在的条目编值。
- **`zipf = 0` 不是「很罕见」，是「查不到」**：词表里最低 **1.01**，一条 0 都没有。
  库里只存 `> 0` 的行，查不到返回 `null` + `reason='not-found'`，**绝不给 0**。
- **两个信号怎么并用**（写进 `_rank_key` 的 docstring 与守卫）：**Zipf 优先，Brown 次数只做并列时的次级判据**，
  然后才是义项数 / 共享词干数 / 词长。**不相加** —— Zipf 是对数值（0–8），Brown 是次数，量纲不同；
  **只做字典序比较**，两者永远不会被加到一起。第五级退化路径与 V11.18 完全一致，所以缺库只是回到旧口径。
- **排序变化（`tests/measure_zipf_ranking.py` 一条命令复现）**：400 个词干里 **top1 变了 109 个（27.25%）、
  top5 变了 235 个（58.75%）**。看例子：`crypt` 之前是 `cryptozoic > cryptogenic`，之后是
  `cryptography > encrypt > decrypt`；`speak` 之前是 `forspeak > underspeak > respeak`，
  之后是 `speakeasy > newspeak > misspeak`。**但变化不等于改进** —— 判断标准是外部英语事实，
  守卫 §5 钉的是「`cryptography` 必须排在 `cryptozoic` 前面」这类。
- **代价也要说清**：现代派生词会顶上来（`crypt` 族的第 1 名变成 `cryptocurrency`）。这是当代词频
  的**真实结论**，不是 bug；但它意味着「词源同族」里会混进现代构词，所以界面上必须同时给出两套数。

---

### 6.17 词网义项：主库结构上补不了的那一层（V11.40）

- **这一项的价值不是「多一份词义」，是「义项边界」**。主库 `relations` 里**没有义项 id**，
  反义只能挂在词级 —— 所以 `buy` 的反义是 `cheap`（那是它副词义项的对手），而
  OEWN 2025 给的是：**「购买」义项 → `sell`**，名词义项「划算的买卖」**一个反义都没有**。
  这个差异在界面上不可能「看出来」，只能靠判据钉住（守卫 §3 与无头第 28 节各钉一次）。
- **开工先量，一次量出四个会致命的形态**（每一个都能让功能「静默半死」）：
  1. **多词 lemma 用下划线，主库用空格**：OEWN 128,511 个 lemma 里 **52,934 个含下划线**
     （`physical_entity`），主库 141 万词形里 **357,810 个含空格、0 个含下划线**。
     不归一化对主库命中 **57.84%**，归一化后 **97.30%**，再滤掉 1,628 个怪字符 → **98.01%**。
     差 40 个百分点，而界面上只会显示「词网里没收录这个词」。
  2. **形容词 / 分词 lemma 带括号后缀**（`outback(a)` / `used_to(p)` / `galore(ip)`，共 **914 个**），
     剥离后同 synset 内可能撞名 → 构建脚本报数，守卫钉「库里不许有括号后缀」。
  3. **`index.sense` 的 sense_key 有四种转义**：`-apos-` → `'`、`--` → `-`、
     `-sol-` → `/`、`-plus-` → `+`。只做第一种时有 **7,752 条**对不上（`20/20` 写成 `20-sol-20`）。
  4. **`data.*` 必须按空白分词解析，不能按固定列切**：按列切会跳过一个空格，
     把 `lex_filenum` 读成 4（真实 40）、把 `ss_type` 读成 `'0'` → **107,519 个 synset 的词性全错**。
- **义项序号的分组键是 `lex_id`，不是 `head`**：`heavy` 作形容词卫星时 sense_no 从 5 一路排到 **27**；
  `cosy` 有 **3 个 `sense_no=1`**（名词 1 + 卫星 `comfortable` + 卫星 `close`）。
  所以主键是 `(word, pos, ss_type, lex_id, sense_no)`，而**只有 n/v/r 是 1..n 连续**
  （形容词 a 有 459 组、卫星 s 有 1,873 组跳号，是 PWN 原始索引的历史空洞，只报数不当错误）。
- **offset 不是 ID**：它是 WNDB 文件的**字节偏移**，OEWN 重排就变 —— 按 offset 跟 SentiWordNet
  对齐只中 **0.005%**。所以对外**只下发 `sense_key` + `sense_no`**，`off` 一律不出接口
  （守卫有一条专门抓「把 offset 发出去」）。
- **与「词典补充（ECDICT）」是两套体系，并列展示、不做对齐**：猜出来的对齐比没有更糟。
  这句话写进了 `oewn.py` 的 docstring、模板的 `.wordnet-hint`、两个守卫的锚点断言。
- **改法**：新建独立小库 `data/oewn.db`（**41.5 MB**：107,519 synset / 185,129 义项 /
  127,311 词形 / 7,988 条义项级反义 / 48,707 条例句 / 14,699 条领域指针 + 27 条 `meta`）
  → 查询层 `web_service/oewn.py`（只读，`_norm_word()` 做同一个「下划线→空格」归一）
  → 接口 `/api/word/<w>/wordnet` + `/api/wordnet/status` + 启动参数 `--oewn-db`
  → 前端 `wordnet-module.js`（19 个名字）+ 「🕸 词网义项」块。**主库与另六个小库一条没动**。
- **覆盖率如实说**：OEWN 的 127,311 个词形对主库命中 **124,769 = 8.83%**（主库 141 万词形）；
  反过来 OEWN 的词形 **98.00%** 在主库里也有。未命中的是 `100 ml` / `a0` 这类。
  **WordNet 不收冠词**（`the` 在库里 0 条，主库有）—— 这是两套来源各自的边界，不是缺陷。
- **验收**：`tests/check_oewn.py` **185 项断言**（6 节，§2 全库不变量用**独立 SQL 复算**、
  §3 用**外部英语事实**当判据、§4 六类坏行内建自检）+ 假绿检验 `tests/_falsify_v1140.py`
  **12 项全 HIT**（含 1 项反向约束 + 4 项数据侧）+ 无头**第 28 节**（10 条断言，
  含「反义缺义项号不许编数字」这条反向约束）。

---

### 6.18 美式读音：音标的第二套体系（V11.41）

- **这一项补的不是「没音标」，是「没有美式」**：主库 `words.pronunciation` 只有
  **98,797 个词形 = 6.99%**；ECDICT（V11.37）那份是**英式混排记法**，而且它和 CMUdict
  **只重合 23.13%** —— 两份**互为补充，谁也不是谁的超集**。
- **真正补上的缺口 = 39,609 个词形**：主库没音标、ECDICT 也没音标、CMUdict 有的那部分。
  另有 **37,488** 个词形两边都有 → 界面上可以**英式 / 美式并排**。
- **常用词几乎全覆盖，长尾覆盖低**（这是这一项的真实定位）：ECDICT 当代语料排名前 1 万
  **99.89%**、前 2 万 **98.82%**；但到 5 万只剩 **73.73%**（同期 ECDICT 反而 **91.38%**，
  因为它收了屈折与派生形）。**所以它是「常用词的美式对照 + 部分兜底」，不是「全量音标库」。**
- **开工先量出四个形态**（都写进守卫）：
  1. **行内有 `#` 注释**（22 行：`# foreign french` / `# place, danish`）——
     不剥掉会把 `french` / `danish` 当音素，音素表从 **69 种涨到 84 种**。
     剥掉后正好 **69 = 15 元音 × 3 重音 + 24 辅音**。
  2. **变体用 `word(2)` 后缀**（9,114 条）—— 这是**同一个词的另一种读音**（`read` 现在时/过去式），
     不是另一个词。剥掉后缀归并，`variant` 从 0 连续编号。
  3. **重音只有三级**（1 主 / 2 次 / 0 弱）：**1,518** 个复合词源里两个都是 `1`，
     转写出来就是**两个 `ˈ`**（`ice-cream` → `/ˈaɪˈskɹim/`）—— **照源保留，不擅自降成 `ˌ`**；
     **8** 个词一个重音数字都没有（`hmm` = `HH M`，成音节辅音，转写出来 `/hm/`）。
  4. **源已全小写、连字符写法与主库一致** → **不做归一化**。实测「连字符→空格」
     **反而少命中 206 个词形**（主库多词词形用连字符，如 `able-bodied`），「去结尾点」少 56 个。
     这与 OEWN 那项**正好相反**（那边不归一化掉 40 个百分点）—— **归一化不是「总是好的」，
     要按源的实际形态量出来再决定**。
- **`ARPAbet` 不是 IPA，必须转写；转写只许有一份实现**（`web_service/us_pron.py`）。
  关键设计：重音符号放到**音节首**而不是贴元音 —— `/ˈdɪkʃəˌnɛɹi/` 而不是 `/dˈɪkʃənˌɛri/`。
  后者不是通行写法，看起来就是错字。做法是「**最大音节首**」：从元音往左走辅音，
  取**最长的合法音节首后缀**（`ONSETS` 表，68 种）。所以 `computer` → `/kəmˈpjutɚ/`
  （`pj` 整体做音节首）、`singer` → `/ˈsɪŋɚ/`（**`ŋ` 永不做音节首**）、`extra` → `/ˈɛkstɹə/`。
- **接口只出 IPA，一个 ARPAbet token 都不出**（`IH1` / `DH` / `ER0` 一旦进响应，
  前端迟早会把它当读音显示）。守卫有三条反向断言：读音元素只许有 `variant` / `ipa`、
  IPA 里**不许出现大写字母**、`ipa` 必须带斜杠。
- **多读音不裁剪**：`read` 两套（`/ˈɹɛd/` 过去式、`/ˈɹid/` 现在时）、`the` 三套、
  `either` 两套（`/ˈiðɚ/` / `/ˈaɪðɚ/`）—— `ipa` 只是第一条，`readings` 是全量。
  **已知边界：CMUdict 不标「哪套读音对应哪个词性/时态」**，所以界面只列读音、不猜用法。
- **与 ECDICT 那行并列、不合并**：两个方言的转写，合并会让人以为是同一个词的两种写法。
  模板里是同一节里的**两行**（`音标` / `美式`），各带体系说明（`phonetic_scheme` / `scheme`）。
- **改法**：新建独立小库 `data/cmudict.db`（**5.2 MB**：135,166 条 / 126,052 词形 + 22 条 `meta`）
  → 查询层 `web_service/us_pron.py`（**故意不叫 `cmudict.py`**：PyPI 上有同名包）
  → 接口 `/api/word/<w>/pron-us` + `/api/pron-us/status` + 启动参数 `--cmudict-db`
  → 前端 `uspron-module.js`（14 个名字）+ 「词典补充」里的「美式」一行。**主库与另七个库一条没动**。
- **验收**：`tests/check_cmudict.py` **171 项断言**（6 节，§2 全库不变量用**独立 SQL + 独立正则**
  复算、§3 用**外部英语事实**当判据、§4 六类坏行内建自检 + 「判据不许空转」聚合断言）
  + 假绿检验 `tests/_falsify_v1141.py` **12 项全 HIT**（含 1 项反向约束 + 4 项数据侧）
  + 无头**第 29 节**（10 条断言，含「缺 `variant` 时不许把首读音重复当成另一种读法」这条反向约束）。
- **覆盖率由脚本复现**：`tests/measure_cmudict_coverage.py`（对主库 6.77% / 常用词 99.89% /
  真缺口 39,609 / 与 ECDICT 重合 23.13%）。

---

### 6.19 其他

- 语音输入（手动控制启停）、单词发音（浏览器原生 speechSynthesis）
- 双语翻译（英→中）、意见反馈
- **本地数据形态守卫**：外部数据（localStorage + 后端响应）整块进状态前先验形态；
  坏数据 → 原文备份 + 顶部横幅（不自动消失），好数据 → 原样保住（V11.26）

---

## 7. 架构与铁律

**分层**：

```
前端 frontend/vue_latest/   21 个模块 + app.js，全局挂载，无构建
服务层 web_service/         Flask，1 主入口 + 2 蓝图 + ai_helper + console_io
构建期（离线）               data_processing/（建库流水线）  morpheme_processing/ → rules/
archive/                    遗留快照，不参与链路，勿引用
数据层 data/                9 个库（1 个主库只读 + 1 个用户库 + 7 个可重建小库），职责严格分开
```

**十条数据流**（完整版见 `docs/ARCHITECTURE.md` 第 3 节）：
查词 / 单词本 / 词族 / 翻译 / AI 建议 / 每日计划 / 加入单词本 / 词表导入导出 / 外部数据入口 / 例句挖空。

**铁律**（每一条都是真实事故沉淀的）：

1. 不要把新功能写进 `app.js`（它是调度者，已 **11.2 万字节 / 2,394 行**）—— 新功能 = 新模块文件。
2. 不要改前端模块规范（不引入 ES Module / 打包器）。
3. **不要往 `vocabulary.db` 写任何东西**（只读构建产物）。
4. 不要让两个蓝图共用同一个可写数据库。
5. 不要动 `<script>` 加载顺序。
6. / 7. 见 `docs/ARCHITECTURE.md` 第 5 节「禁止事项」。
8. **转义必须两边配对**：导出的「加引号」与导入的「去引号」是同一个约定的两半，只写一半就是静默损坏。
9. **失败绝不能伪装成成功**：降级不出可用结果就要报错，而不是把输入吐回去（V11.19 / V11.25 / V11.27）。
10. **同一个量只许有一处算法**、**一个概念不许有两套存储**（V11.22 / V11.24）。
11. **外部数据整块进状态前先验形态**：坏数据不许静默，好数据不许连坐（V11.26）。
12. **一条记录里塞了多句，就先切句再筛**；**择优必须确定性**（V11.27，见第 6.5 节）。
13. **自己的导出不许被自己导回**：新格式落地的同时就要给它加导入守卫（V11.27）。
14. **写进代码/文档的统计必须能重跑**：先有脚本再写数字，写不了脚本就别写数字（V11.27）。
15. **「查不到」不许写成 0**：`0` 会被下一个人读成「很罕见 / 中性 / 没有」
    —— 语义韵（V11.38）与当代词频（V11.39）两次都是同一个坑。缺数据留 `null` + `reason`。
16. **两个信号的量纲不同就只做字典序、不做算术**：Zipf 是对数值、Brown 是次数，
    相加/加权/换算都是在编一个不存在的东西（V11.39）。
15. **项目里已有的清单不等于能直接拿来用的清单**：用之前先量（V11.28，见第 6.6 节）。
16. **降级不许静默**：结果变少时要把「少了什么、为什么」一并返回并显示出来（V11.28）。
17. **同一份清单不许有两份实现**：`index.html` 的加载顺序是唯一来源，回归要解析它而不是手抄（V11.29）。
18. **断言写对了 ≠ 断言盖住了那条路径**：`switchTab` 改名后回归照样全绿（消费方是
    `if (ctx.switchTab)` 守卫调用）—— 跨模块调用要有单独契约，见 `tests/check_ctx_contract.py`（V11.29）。
19. **字符串上「看起来像」不算证据，要让数据自己承认**：拉丁前缀归一的落点必须是
    「语料里已存在的 target 形态」+ 正字法对齐，否则会接出 `mun` 这种假词根（V11.30，见第 6.7 节）。
20. **CSS 的直觉在 cytoscape 上不成立，而且错得不响**：cytoscape 没有 `:hover` 伪类、
    也没有 `tooltip` / `cursor` 样式属性；更糟的是非法选择器**不是被忽略，而是被静默降级**
    成类型选择器（`edge:hover` → `edge`、命中所有边），把前面的规则全盖掉。
    现在由无头回归**第 20 节**钉住（属性名 + 伪类白名单，白名单由
    `tests/extract_cy_style_whitelist.py` 提取，不许手抄）—— 见第 6.8 节（V11.31）。
21. **「查到了」不等于「它告诉了你答案」**：76.33% 的 synset 是纯客观的（Pos=Neg=0），
    把它算进平均就是**用 0 冒充「中性」**，比不显示更糟。要么只算有值的那部分并**报出分母差**，
    要么明确说「这条没有数据」—— 见第 6.15 节（V11.38）。
22. **聚合出来的数字必须能解释自己**：语义韵分数旁边必须显示**主导词 + 证据量**，
    因为 `bad` 的分数 ≈ 0 而它明明是个贬义词（它最常跟 `good` 对举）。
    只要分数可能被少数样本主导，就不许只给分数。
23. **「独立复算」不许调用被测函数**：守卫要自己查库自己算 —— 否则被测代码改坏时两边一起变、
    永远相等，等于**拿它自证**（V11.38 的假绿检验 D 项就是这么漏掉的）。
24. **别拿「字节偏移」当 ID**：WordNet 的 `offset` 是 WNDB 文件的字节位置，换一版（连补丁级都算）
    就全变 —— 按它跟 SentiWordNet 对齐只中 **0.005%**。跨源只认**语义键**（词 + 词性 + 义项序号）,
    偏移量留在库里当内部检索用（V11.40）。
25. **「界面上有这句」要钉整句，不能只钉一个词**：`不做对齐` 四个字在 HTML 注释里也有一份，
    守卫查子串就永远绿 —— 删掉界面上那句也照样通过。**判据落点必须落在用户真能看到的那段文本上**
    （V11.40 假绿 E 项踩过，后来把断言改成 `按词性并列、<b>不做对齐</b>` 整句）。
26. **同一件事的两套编码不许混用**：OEWN 的 `index.sense` 用数字 `1..5` 表示词性、
    `data.*` 用字母 `n/v/a/s/r`，混着用会让词性**静默变空**（不抛异常）。进库前先统一，
    守卫再独立断一次「两处必须是同一套」（V11.40）。
27. **「归一化」不是总要做，是要按源的形态量出来再决定**：OEWN 不做下划线→空格会掉 **40 个百分点**；
    而 CMUdict 做连字符→空格**反而少命中 206 个词形**（主库多词词形用连字符）。
    两个源、两种结论 —— **先量再写，别把上一项的结论当通则**（V11.41）。
28. **有损转写要写在口径里，而且不许擅自「修正」源数据**：CMUdict 只标三级重音、
    不标音节边界/闪音/长音；1,518 个复合词源里两个主重音，转写就出两个 `ˈ`，
    **不降成 `ˌ`** —— 那是改源，不是转写。转写只在 `us_pron.py` 一处实现（V11.41）。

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
| **V11.27** | **例句挖空填空**（第三种题型）+ Anki 挖空卡导出：先切句再筛、确定性择优、零题不算"答完了"、挖空卡不许被当词表导回 |
| **V11.28** | **词根/词缀判定**（词族学习路径进阶）：词缀不许再冒充词根；`happiness` 不再给出 `business`；可疑词干 28% → 0%；**后端自 V11.19 起首次改动**（`API_VERSION` 递增） |
| **V11.31** | **图谱悬停提示与边样式修好**（T2）：非法选择器 `:hover` 被 cytoscape **静默降级**成类型选择器、命中全部元素，把「边默认淡化」与「点节点 → 其他边淡化」两个设计 **从 V11.7 起废掉**；删掉 `tooltip` / `cursor` 两个假属性；tooltip 改 HTML div、hover 改事件切 class；顺手修掉「`mouseleave` 不是 cytoscape 事件」那条死代码；**新增无头回归第 20 节**（样式表属性名 + 伪类白名单守卫）+ 6 项假绿检验。纯前端，`API_VERSION` 仍 V11.30 |
| **V11.30** | **词族前缀归一**：词源只给带前缀拉丁形态的词（`export` / `support`）接回已知词根；三条**量出来的**判据（语料承认的形态 + 正字法对齐 + 词根不许是前缀形体）；索引 88.8 万 → **89.3 万**对；**后端第二次递增**（`API_VERSION` → V11.30） |
| **V11.29** | **验证层加固**（外部架构评审的可采取项）：加载顺序单一来源 + 孤儿检测；新增 ctx 契约检查（42 个模块↔模块依赖点冻结）；关键接口 124 → 128 项；`ai-module.js` 局部 `ctx` 改名；README 补「主库怎么来」。**界面行为零变化，`API_VERSION` 仍 V11.28** |
| **V11.32** | **补导入 WordNet 的 11 个关系字段**（词汇关系扩展第 1 项）：**不是"漏了 11 项"，是同一张字段清单手抄在五处、两份只有 6 项** → 301,412 条关系**静默消失**。抽成唯一权威 `data_processing/wordnet_fields.py` + 增量回填（备份 → 单事务 → 按类型对账）；`relations` 464 万 → **494 万**、类型 11 → **21**、**旧类型行数一条没变**；前端补齐全部 21 个类型名与颜色。**`web_service/` 未动，`API_VERSION` 仍 V11.30** |
| **V11.33** | **反义关系分层**（词汇关系扩展第 2 项）：**先订正路线图自己的基线** —— 「13% 是噪声」把构词方式当成了噪声，其中大部分是 `happy/unhappy` 这类真反义。重新量出真噪声 **9.5%**（结构非法 2.26% + 生造形 7.25%）。新增唯一权威 `data_processing/antonym_taxonomy.py`（5 类互斥判据，判据落在 **WordNet 词条库**这个数据侧）+ 只改分类槽的回填（**25,365 行**，`relations`/`relation_categories` 行数一条没变）；前端隐藏结构非法的 535 条并**报出隐藏条数**。「互补/等级/关系」三分**明确不做**（POS 只有 30%、无数据源）。守卫 2 个 + 假绿检验 **10 项**全 HIT。**`API_VERSION` 仍 V11.30** |
| **V11.34** | **释义按条目拆分**（词汇关系扩展第 3 项，多义/同形异义）：`words` 一行是「词 + 词性 + 词源组」条目（`bank` 13 行），后端按行序拍平、前端切前 5 条 → **26,097 个词超限，其中 12,732 个前 5 条全来自第一个条目**（正是 `draw/run/break/cut/take/set` 这些高频词）。后端新增 `entries`（逐条目 + **归属分区**）、新建 `pos_norm.py` 作词性唯一权威（`adjective`/`adverb` 只来自 wordnet）；前端按组分块、默认 2 组 × 2 条、其余一律报数，翻译改按可见下标补翻。**数据库一条没动**；**第一次动 `web_service/` → `API_VERSION` V11.30 → V11.34**。守卫 2 个（45 项断言）+ 假绿检验 **10 项**全 HIT |
| **V11.35** | **语域 + 主题打标**（词汇关系扩展第 4 项）：`words` **根本没有 tags 列**（建库只取 `glosses`，`tags`/`topics` 整段丢弃）→ 不是标签稀疏，是「源里有、库里 0 条」。**先订正路线图前提**：「14.7%」实为 **9.76%**（两个分母混用）；「15 种 / 220,099 次」实为 **14 种 / 190,878 次**（逐行子串计数，`formal` 命中 `informal`）。**只能打义项级**：带语域条目里 **19.93%** 只有部分义项带标签（`bank` 第 5 条俚语、第 1 条不是）。新表 `word_sense_tags` 写入 **1,068,425 行**（语域 195,854 / 主题 872,571），覆盖 317,369 个 words 行，旧表前后签名一致；新建 `register_taxonomy.py` 作收敛表唯一权威（14 code / 6 组 / 80 主题名）；后端加 `definition_tags` + `tag_stats`（**隐藏的 topic 必须报数**）；前端每条释义挂自己的标签，**渲染不出来要报警**。`def_index` 对齐靠「干跑全量逐行硬断言，不符即整事务回滚」。**第二次连续动 `web_service/` → `API_VERSION` V11.34 → V11.35**。守卫 104 项断言 + 假绿检验 **10 项**全 HIT
| **V11.36** | **搭配网络**（词汇关系扩展第 5 项）：开工先量前提，挖出一个**既存缺陷** —— `brown.zip` 是**带词性标注**的语料，而旧分词器用 `[A-Za-z]+` 硬切，把 `np`/`tl` 当成单词，`word_freq` 频次第一成了 **`nn`（169,970 次）**（`in` 被高估 6.7 倍）。新建 `brown_corpus.py` 作**语料读取唯一实现**（标签归一 / 词形门槛 / 文件筛选，带 6 组自检）、`word_freq` 重建后纯标签串 241 → **0** 行（词族 101/101 仍全绿）；再建独立小库 `data/collocations.db`（**149,123 行 / 10,628 个词**，窗口 ±4、`count≥2`、PMI≥1 当门槛、次数当排序，两组分开）。新接口 `/api/word/<w>/collocations` + 前端搭配面板（隐藏必须报数）。**主库一条没动**；**`web_service/` 真改 → `API_VERSION` V11.35 → V11.36**。守卫 **130 项断言** + 假绿检验 **15 项**（含 1 项反向约束 + 2 项数据侧）全 HIT |
| **V11.37** | **ECDICT 补充库**（外部数据源调研后的第 1 步，接外部数据）：一块数据补四个缺口 —— 音标（主库只有 **5.88%**）、**屈折变化（主库一张表都没有）**、中文释义离线兜底（翻译 503 时）、考试难度分层（纯新增）。开工前量「里面装的是什么形状」，**三个前提里两个被推翻**：`exchange` 的「196,391 条边」含 58,625 个 `0:` 与 58,625 个 `1:`（那是元数据），去重后真值 **81,177**；`1:` 的值是**类型码拼接串**（`pd`/`s3`/`s3d`/`ip` 共 12,006 条复合码），不拆就多出 11,416 条假边；音标**不是纯 ASCII**（69.59% 含 IPA 字符），正确说法是「英式混排记法」。新建独立小库 `data/ecdict.db`（**71.4 MB / 770,611 条 / 81,177 条边**）+ 查询层 `ecdict.py` + 接口 `/api/word/<w>/reference` + 前端「📚 词典补充」面板。三条边界：**音标不许冒充 IPA**（另一套记法、另给 `phonetic_scheme`）、**排名不许当频次**（`bnc_rank`/`frq_rank`，文案带 #）、**三种空状态分开**（`db-missing`/`no-entry`/`inflection-only`）。`dangling` 1,260 个**保留并报数**。**主库一条没动**；`web_service/` 真改（第六次）→ **`API_VERSION` V11.36 → V11.37**。守卫 **232 项断言**（§3 用外部英语事实当判据）+ 假绿检验 **16 项**（含 1 项反向约束 + 3 项数据侧）全 HIT |
| **V11.38** | **极性 / 语义韵**（外部数据源调研后的第 2 步 = T10 第 6 项）：搭配面板原来只答「谁跟谁一起出现」，现在答「一起出现的词偏褒还是偏贬」。**开工先推翻自己上一轮写的覆盖率**（连续第六次「文档数字不准」，这次错的是自己）：69.37% / 85.60% / 95.07% 都是「词典里有这个条目就算覆盖」的虚高口径，改成「有非零极性」是 **36.62% / 54.01% / 80.49%**，再加「≥25% 义项有极性」才是 **29.84% / 33.66% / 67.22%**。源形状先量清：**76.33% 的 synset 是纯客观的**（Pos=Neg=0）、坏行只有 **1** 条（上一轮 `try/except` 静默吞了）、`term` 206,941 → 单单词词形 **82,810**（多词 68,082 + 含数字 634，重叠 279）。三个聚合决定都是量出来的：**只用非零义项**（否则 `kill` 从 -0.238 稀释成 +0.000）、**按义项序号 1/N 加权**（等权会让 **1,136 个词形极性翻面**）、**`share ≥ 0.25` 当可用性门槛**（`bank` 1/18 = 0.056 → `polarity=null`，不给 +0.375）。新建独立小库 `data/polarity.db`（**1.8 MB / 29,721 极性 + 53,089 客观词形**，两表互斥且并集 = 82,810）+ 查询层 `polarity.py` + 接口字段（**不新开接口**）+ 前端极性标记与「搭配倾向」块。**语义韵 ≠ 这个词自身的褒贬**（`bad` ≈ **+0.027**，因为它头号搭档是 `good`×12）→ 分数必须自带 `drivers` + 证据量。**主库一条没动**；`web_service/` 真改（第七次）→ **`API_VERSION` V11.37 → V11.38**。守卫 **170 项断言**（§5 的独立复算**自己查库自己算**）+ 假绿检验 **13 项**（含 1 项反向约束 + 3 项数据侧）全 HIT |
| **V11.39** | **当代词频**（外部数据源第 3 步 = T10 第 8 项「词频/难度扩容」）：词族排序的第一信号原来是 1961 年的 Brown（21,569 词形），抽 400 个词族的 **32,813** 个候选实测**只命中 2.84%** —— 换句话说，过去 97% 的成员没有词频信号，实际在按「义项数」排。**开工先量函数语义**：`zipf_frequency('e-mail') = 4.61` 但它**不在词表**（该函数会先分词再查）→ 口径改成「`iter_wordlist` 唯一白名单 + 先按 `^[a-z]+$` 过滤再取值」；**`zipf = 0` 不是罕见而是查不到**（词表最低 1.01）→ 只存 `> 0`，查不到给 `null`。新建独立小库 `data/wordfreq.db`（**9.6 MB / 289,023 词形 / 21 条 meta**）+ 查询层 `zipf.py`（**故意不叫 `wordfreq.py`**，避开 PyPI 同名包）+ `--wordfreq-db`；`word_family.py` 排序键改成**Zipf → Brown → 义项数**（**不相加**，量纲不同只做字典序）+ 接口下发 `signals` 与 `ranking_text`；前端两套徽标并排（当代 Zipf / 1961 次数）+ 排序说明与覆盖率。排序对照 **top1 变 27.25% / top5 变 58.75%**（`crypt` 从 `cryptozoic` 变成 `cryptography`）。**主库与另五个小库一条没动**；`API_VERSION` V11.38 → V11.39（第八次）。守卫 **140 项断言** + 假绿检验 **12 项**全 HIT |
| **V11.40** | **词网义项**（外部数据源第 4 步）：主库 `relations` 里**没有义项 id**，反义只能挂在词级 —— `buy` 的反义是 `cheap`（副词义项的对手），而真正的答案是「购买」义项 → `sell`、名词义项无反义。接入 Open English WordNet 2025（**107,519** synset / **185,129** 义项 / **127,311** 词形 / **7,988** 条义项级反义 / **48,707** 条例句 / **14,699** 条领域指针）。**开工先量出四个会致命的形态**：① 多词 lemma 用下划线（52,934 / 128,511），主库 0 个下划线 → 不归一化命中率从 **97.30% 掉到 57.84%**；② 914 个 lemma 带括号后缀（`outback(a)`）；③ `index.sense` 的 sense_key 有**四种转义**（`-apos-`/`-sol-`/`-plus-`/`--`，只做第一种有 7,752 条对不上）；④ `data.*` **必须按空白分词解析**（按固定列切会让 107,519 个 synset 的词性全变数字）。义项序号的分组键是 **`lex_id` 不是 `head`**（`heavy` 排到 27、`cosy` 有三个 `sense_no=1`）；**offset 不是 ID**（按它跟 SentiWordNet 对齐只中 0.005%）→ 对外只下发 `sense_key`。新建独立小库 `data/oewn.db`（**41.5 MB / 27 条 meta**）+ 查询层 `oewn.py` + 接口 `/wordnet`、`/wordnet/status` + `--oewn-db` + 前端「🕸 词网义项」块（**19 个名字**）+ 无头**第 28 节**。对主库覆盖率 **8.83%**（反向 98.00%）。**主库与另六个小库一条没动**；`API_VERSION` V11.39 → V11.40（第九次）。守卫 **185 项断言** + 假绿检验 **12 项**全 HIT |
| **V11.41** | **美式读音**（外部数据源第 6 步 / §3.6）：主库 `words.pronunciation` 只有 **98,797 个词形 = 6.99%**，ECDICT 那份（V11.37）是**英式**混排记法，而两份**只重合 23.13%** —— 谁也不是谁的超集。接入 CMU Pronouncing Dictionary（**135,166** 条 / **126,052** 词形 / **9,114** 条变体），**真正补上的缺口 = 39,609 个词形**（主库与 ECDICT 都没音标），另有 **37,488** 个可做英式/美式并排。**开工先量出四个形态**：① 行内有 `#` 注释（22 行，不剥会把 `french`/`danish` 当音素 → 音素表从 69 涨到 84）；② 变体是 `word(2)` 后缀（9,114 条，是**同一个词的另一种读音**，不是另一个词）；③ 重音只有三级，**1,518** 个复合词源里两个都是 `1` → 转写就出两个 `ˈ`（**照源保留，不降成 `ˌ`**）；④ **源已全小写、连字符与主库一致 → 不做归一化**（实测「连字符→空格」反而少命中 206 个 —— 与 OEWN 那项结论**正好相反**）。`ARPAbet → IPA` 只在 `us_pron.py` 一处实现，按**最大音节首**放重音（`/ˈdɪkʃəˌnɛɹi/` 而不是 `/dˈɪkʃənˌɛri/`；`ŋ` 永不做音节首 → `singer` `/ˈsɪŋɚ/`）；接口**只出 IPA，一个 ARPAbet token 都不出**；多读音不裁剪（`read` 两套 / `the` 三套）。新建独立小库 `data/cmudict.db`（**5.2 MB / 22 条 meta**）+ 查询层 `us_pron.py` + 接口 `/pron-us`、`/pron-us/status` + `--cmudict-db` + 前端「美式」一行（**14 个名字**）+ 无头**第 29 节**。覆盖率 **6.77%**（常用词前 1 万 **99.89%** / 前 2 万 **98.82%**，到 5 万只剩 73.73% —— **它是美式对照 + 部分兜底，不是全量音标库**）。**主库与另七个小库一条没动**；`API_VERSION` V11.40 → V11.41（第十次）。守卫 **171 项断言** + 假绿检验 **12 项**全 HIT |
| **V11.42** | **现代语料接进搭配库**（外部数据源第 7 步 / §3.7，接 OANC）：搭配网络建在 1961 年的 Brown 上（99.8 万真词），**前 1 万常用词只有 64.71% 能凑出 target**。接入 OANC 书面部分（**6,424 篇 / 约 1,060 万真词**），覆盖率提到 **89.7%**（前 2 万 40.21% → 81.4%）；行数 149,123 → **3,365,017**，target 11,282 → **39,476**，每 target 平均 14 → 87 行。**三个决定的顺序不能颠倒**：① 适配层必须落在 `brown_corpus.py`（「怎么读语料」只许一份实现）—— PTB→Brown 映射 + 字符偏移切片 + 句子层 `s`/`u` 双 type；② **换语料立刻炸出两个潜伏 bug**：键打包 `(ti<<16)|ci` 隐含「搭配词表 < 65,536」（Brown 46,695 恰好装得下、OANC 21 万词型直接打红）→ 改成乘加；`pos_of.get(b,'?')` 挡不住「键存在但值是 None」（PTB 的 DT/PRP/MD 映射后就是 None）；③ **target 判定改「每个语料各投一票」** —— 旧口径（合并后算优势词性）会让 **282 个正经词掉出去**（`act`/`academy`/`airlines`，因为 OANC 把普通名词大量标成 NNP），而看似更宽容的「任一 target 词性出现够 5 次」实测会崩：`a` 凭偶尔被标成 `nn`（"an A"）够格，一次性灌 **11,414 行**垃圾还在 Brown 上就翻车。投票口径的硬性质是**加语料永远不会减少 target**，且单语料时精确退化成旧口径 → Brown 侧 `149,123 / 11,282` 逐项可复现。**清洗脏数据**：PTB 把 `don't` 切成 `do`+`n't`，而 `n't` 恰好过得过 `is_word()`（撇号前有 `n`）→ 作为搭配词进了 5,006 行，改法不是丢弃而是**合并回前一个 token**（还原 Brown 的形状，`don't` 从 0 行变成 1,927 行）；单字母碎片（`U.S.` / `P.S.` / `e.g.` / `’s` 的残渣）用**字符邻接**判（只有前后都被空白包围的单字母才可能是真词 `a`/`I`），行数 43,997 → 10,620。**这里定为 OANC 专用的两条规则都没进共享的 `is_word()`** —— 实测 Brown 不切 clitic（`don't` 489 次是完整词），加进去就会毁掉 Brown。守卫那条「352 行搭配词是词性标注串」查证是**假阳性**（`nn` 在源语料里 48 次有 45 次写作 `NN`，是首字母缩写）→ 不变量收紧成「非缩写类标签串 = 0」+ 自测加反向约束。**主库与另七个小库一条没动**（`word_family.db` 虽共用 `brown_corpus`，实测 21,569 词频次逐条一致）；`API_VERSION` V11.41 → V11.42（第十一次）。守卫 **132 项断言** + 假绿检验全 HIT |
| **V11.43** | **词族也用现代语料 + 删掉残留的单字母行**（V11.42 留下的两个尾巴）：① 词族排序的第二信号（语料频次）原来同搭配库一样建在 1961 年的 Brown 上（**21,569 词** / `the` 62,713 次），随机 4,000 个词族成员里**只有 3.77% 查得到**。接上同一个 OANC 书面料后 → **68,847 词** / `the` **674,914**，命中率 **8.68%**（出镜最多的前 2 万个成员 **18.89% → 34.74%**）。**排序口径一个字没改**（还是 Zipf → 语料次数 → 义项数，字典序不相加）：因为 Zipf 仍是第一信号，且实测**语料换成 10 倍大也只多盖住 5 个百分点** —— 词族的长尾是派生词，再大的语料也盖不住，这恰恰是 V11.39 把 Zipf 排第一的理由。**「用哪些语料」只写一份**（`brown_corpus.union_sources`），词频与搭配共用；但搭配侧仍要**分语料**记账（投票口径），两者不是一个用途。抽样 300 个词族，**15.3% 的族 top10 有变化**（3.57% 的位置）。② 搭配库里残留的 **20,657 行单字母**（`P & G` 的 P/G、`a k a` 的 a/k/a、`T cells` 的 T）：形态上与真词 `a`/`I` 无法区分，字符邻接判据到这儿失效，**只能按名单删**。删之前先量代价：**这个库里 a/I 一条都没有**（Brown 标 `at`、OANC 标 `DT`，都不是内容词）→ 代价为 0，于是守卫的判据从「上界 12,000」改成**必须为 0**。删 20,657 行 + 17 个 target（3,365,017 → **3,344,360** 行），逐行 md5 证明保留行一条没动，meta 同步记账。**主库与另六个小库一条没动**；`API_VERSION` V11.42 → V11.43（第十二次）。守卫 **142 + 153 项断言** + 假绿检验 **5 项**（含 2 项反向约束 + 2 项数据侧）全 HIT |

| **V11.44** | **修「图谱里点节点展开，永远只看得到派生词」**（`query_network` 的 `LIMIT` 无 `ORDER BY`）：**这是本仓库最不像 bug 的一个缺陷 —— 图谱照画、节点照 50 个、一个报错都没有**。`SELECT * FROM relations WHERE word = ? LIMIT ?` 没写 `ORDER BY`，SQLite 按物理顺序返回 = 插入顺序 = 按类型分批导入的先后 → `etymology_relation` / `derivation` 垄断前 50 行，后导入的 `synonym` / `hyponym` 一条都挤不进来。实测 300 个常用词：`synonym` 可见率 **0.8%**、`hyponym` 10.7%，而 `derivation` 51.3% —— **V11.32 补进库的 30 万条关系，用户在网络视野里几乎看不见**。**修法不是补数据，是改轮转**：按 `ROW_NUMBER() OVER (PARTITION BY relation_type)` 编号、`ORDER BY rn` 排序 —— 50 个名额先铺满所有类型再进下一轮，任何类型都不会饿死。修完 `synonym` 可见率 **37.6%**、每词可见类型数 **3.57 → 9.54 种**（`radio` 探针：1 种 → 10 种）。⚠️ **刻意不共用 `query_full_network` 的 `type_priority`** —— 那边是全图（500 节点、深度 3），必须按价值截断且认为词源（3.0）最值钱；这边是 1 跳，要的是多样性，照搬那份优先级则 `etymology` 仍排最前，**修了等于没修**。两个子问题各自解决：① 轮转后同一个 target 会跨类型重复（`time–clock` 兼有 synonym 与 derivation），去重会吃掉约 5% 的名额 → 多取一倍行、凑满 50 个节点就停（节点数 −5.1% → **+1.2%**，不再是退工）；② 缺 tie-break 会让同两次查询顺序不同 → 补 `ORDER BY rn, id`。代价是**扫该词的全部关系行再排序**：单次 0.39 → **1.14 ms**（最坏 `time` 1,994 行：**3.06 ms**）。**主库与八个小库一条没动**（纯查询口径改动）；`API_VERSION` V11.43 → V11.44（第十三次）。守卫 **22 项断言** + 假绿检验 **6 项**（4 项正向 + 2 项反向约束）全 HIT |

| **V11.45** | **共现网络**（T10 第 7 项）：回答的不是「这个词跟谁一起出现」（那是 V11.36 的搭配网络），而是「**它的那群搭配词，彼此之间谁跟谁抱团**」—— 语义场的骨架（`orchestra` → `metropolitan–opera` 8.9 / `chorus–metropolitan` 8.7 / `berlin–philharmonic` 8.7；`radio` → `stations–tv` / `bbc–tv` / `channels–stations`）。**不新建库**：它是同一张 `collocations` 表的**查询时派生视图**（再存一份就是「一个概念两套存储」），九个库一条没动。**不做二阶扩展**——量过才放弃：90% 的二阶词只被 1 个一阶词带出来，按「几个一阶词把它带出来」投票后样例照样是 `new/york/art/area` 这类通用词。**形状 A（一阶词之间的边）才是有信号的那个**：200 个常用词上无向边密度 46.5%、过 PMI 门槛 37.0%，98.5% 的词至少留下 1 条边。三条数据形态的坑：① 表是**定向的**，`(a,'L',b)` 与 `(b,'R',a)` 是同一批事件（实测 `chorus L opera 5` ↔ `opera R chorus 5`）→ 无向边次数 = 同一 `word` 两侧之和，**两边都加就翻倍**（第一版把 `had–time` 算成 624，真值 312）；② 表里有 **6,692 行自配对**（`had–had` / `time–time`）→ 建边必须排掉；③ `word` 列全是 target 而 `colloc` 不一定（**28,078 个不是**）→ 一对词可能只有一侧有行，只能取一侧。**边按 PMI 排，不按次数排**（与搭配词相反，是量出来的：`beliefs` 按次数第一是 `many–people 529`，按 PMI 第一是 `attitudes–knowledge 5.9`；客观对照端点平均 zipf **4.71 vs 5.10**，越低越具体，平均证据仍有 148 次）。PMI 公式从 `build_collocations.py` **搬到 `brown_corpus.py`** —— 查询层不该依赖构建脚本，否则「库里的 PMI」和「网络边上的 PMI」会是两个数。`API_VERSION` V11.44 → V11.45（第十四次）。守卫 **283 项断言** + 假绿检验 **6 项**（4 正向 + 2 反向）全 HIT |

| **V11.46** | **真人验收：修掉「整站白屏 19 个版本」+ 搭配语料名写死**。`index.html` 里 `:class="['cz-blank', { revealed: quizAnswered }"` **少一个 `]`**（V11.27 `85385b3` 引入）：Vue 的 in-DOM 模板是**整份**编译的，一个表达式写坏 → `App` 拿不到 render 函数 → 真实浏览器里**一张全白页面**。它躲过了当时**所有**检查：`/` 一直 200、HTML 一直完整、后端探针全绿、无头自查读代码不编译模板、控制台只有一条 `[Vue warn]`、`pageerror` 为空；唯一痕迹是 `#app.innerHTML` 长度 **0**，只有真浏览器量得到。第二处：搭配面板把语料名写死成「Brown」，而 V11.42 起后端 `stats.corpus` 报 `brown.zip+OANC`（同一页词族徽章写着「Brown + OANC」，自相矛盾）→ 新增 `collocCorpusLabel` 读 `stats.corpus`，模板三处改用，「约 97% 在百万词语料里没出现过」这句已不可复现的数字撤掉。**后端一行没动** → `API_VERSION` 停在 **V11.45**、`APP_VERSION` **V11.46**（**V11.19 以来两套号第一次分开**）。新增守卫 `check_template_expressions.py` **22 项**（配平 div 深度取模板 / 607 个表达式查配对 / 5 坏 6 好内建自测 / 历史缺陷不回潮 / 语料名不写死），假绿检验 **5 项**（3 正向 + 2 反向）全 HIT |

| **V11.80** | **前端不再依赖 CDN**（**断网白屏**修复）。`index.html` 头两行原来从 `unpkg.com` 引 Vue 与 Cytoscape —— 断网 / CDN 被墙 / 公司防火墙拦 CDN 时**整站白屏**，而**所有无头测试都发现不了**（`verify_frontend_headless.js` 用 `vm` 直接 require `js/*.js`，那两个文件它根本不加载）。桌面安装版最怕这个：用户双击图标看到白底，`--windowed` 连控制台都没有。改法：两个库落成**本地固定副本** `frontend/vue_latest/vendor/`（Vue **3.5.44** prod 170,605 B / Cytoscape **3.28.1** 365,827 B + 两份 MIT 全文 + `MANIFEST.json` 登记 sha256），`index.html` 两行 `<script src>` 指过去、顺序不变。**两个顺带纠正的事实**：原来引的是**开发构建** `vue.global.js`（发布版不该带警告与 devtools；`vue.global` 家族都含模板编译器，in-DOM 模板照旧）；`vue@3` 是**浮动标签**（当时 302 到 3.5.44），CDN 升版会让前端在没人改过任何代码的情况下变样。**真断网前后对照**（`msedge --host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"`）：改前 `data-v-app` **0** 次、dump 321,289 B（未编译模板原样留着 = 白屏）；改后 **1** 次、9,662 B（只剩 v-if 为真的分支）。守卫 `check_offline_assets.py` **7 节 22 项**（0 外链 / 资源存在 / sha256 / 双向闭合 / 加载顺序 / 体积报告 / 白名单版本联动），假绿 `_falsify_v1180` **9 个变异 28/28 HIT**。**后端一行没动** → `API_VERSION` 停在 V11.78、`APP_VERSION` = V11.80（V11.19 起**第五次**两套号分开）；规模 95,431 → **96,066**（+635 = `tests` +629 / js +2 / html +4；vendor 不计入）。 |
| **V11.79** | **「AI 设置」按钮 + 弹窗**（纯前端；后端一行没动，`API_VERSION` 因此**停在 V11.78**）。上一版把四种模式、三个后端、真探针都做完了，但用户**没有命令行就配不了** —— 顶栏现在多一个 ⚙️ 按钮：模式四选一（`auto/local/online/off`）/ **7 个服务商预设** / 本地地址与模型 / 在线地址与模型与 Key / **测试连接** / 保存 / 清除配置 / 当前状态（模式 + 来源 + **实际在用** + 降级原因 + key 是否已配 + 配置文件路径）。**三条安全边界是这一版的重点**，而且都是**静态钉住的**：① **前端不直连第三方** —— 全仓 22 个出网调用点，实参里 0 个绝对地址，真正的出网仍只有后端 `ai/providers.py` 一处；② **Key 只活在内存** —— 只随「保存 / 测试」发给本机后端，存完或关窗立刻清空，**不写 localStorage / cookie**、模板里也没有 `{{ apiKey }}` 回显；③ **只显示固定掩码 `••••••••`** —— 后端只回 `key_set`，前端**根本没有真 key 可截**，所以守卫直接禁掉 `slice/substring` 处理掩码。⚠️ **两处必须如实说明的限制**（不是 bug，是后端有意为之）：**「测试连接」做不到「只测不生效」** —— 后端没有独立的探活接口，只能走 `POST /api/ai/config` + `persist:false`（不写盘、但**会临时生效**），所以界面明写「已临时生效、未写盘」，并且 `testApplied` 单独置位；**「清除配置」也清不干净** —— 后端拒绝空 `model`（400），能清的只有 Key + 模式回 `auto`，在线地址与模型名会留在配置文件里（想彻底不用就选「无 AI」），这一点写在确认框里。**新增 `ai-settings-module.js`（318 行，模块里 0 处 `fetch`）** + `api.js` 的 `AIConfigAPI` + 顶栏按钮 + 弹窗（168 行模板 / 393 行样式）。守卫 `check_ai_settings_frontend.py` **10 节 44 项**、假绿 `_falsify_v1179` **10 个变异 10/10 HIT**、无头回归**新增第 35 节 9 项**（真发请求、真看 body：`persist:false`、空字段不发、关窗清空、0 次第三方请求）。ctx 快照 +1 条依赖（`checkAIStatus`，保存后让聊天页状态跟上）、hub 基线 179 → **180**。**后端未动** → `API_VERSION` 停在 **V11.78**、`APP_VERSION` = **V11.79**（V11.19 起第四次两套号分开，前三次是 V11.46 / V11.48 / V11.67）；规模 93,706 → **95,431**（+1,725 = 前端 js +407 / css +393 / html +168 / `tests` +757）。**没有新库、没有新路由、没有动任何后端文件。** |
| **V11.78** | **三种 AI 模式兼容**（无 AI / 本地 AI / 在线 AI）。以前「有没有模型」是**隐式的**：代码里到处都是 `requests.post(11434)`，Ollama 没开就抛异常、界面上一句「⚠️ 无法连接」，用户既不知道这是配置问题还是故障，也没法**主动**选择不要模型。新增 **`web_service/ai/` 包**（`config.py` / `providers.py` / `__init__.py`，**不碰数据库、不碰 prompt**）：`--ai off\|local\|online\|auto`（`auto` = 本地 → 在线 → 无 AI 的降级链，**默认值**）、`--ai-model` / `--ollama-url` / `--ai-base-url` / `--ai-online-model` / `--ai-key` / `--ai-timeout` / `--ai-config`。**三件必须做对的事**：① **优先级 CLI > `ai.json` > 默认，唯一实现 `apply_cli()`**，判别式是 `None` = 没传 —— 所以 7 个新参数 `default` **全部 `None`**，否则文件里设的模型每次重启都被悄悄冲掉（§2.11/§2.12 两个真进程断言钉住）；② **key 只写不读**：`describe()` / `/api/ai/status` / `GET /api/ai/config` 只报 `key_set: true/false`，**连长度都不报**，`save_config(persist_key=False)` 是默认（一次性的 `--ai-key` 不该落盘），只有 `POST /api/ai/config` 传 `True`；③ **探针是真探针**：`GET {local}/api/tags` + `GET {online}/v1/models`，1.5 s 超时、10 s 缓存、改配置 `reset_probe_cache()`，`LocalProvider.probe` 还区分 `model-missing`（Ollama 在、模型没拉）与 `unreachable`（服务不在）—— 把假服务关掉 `ready` 立刻翻 False。`Resolution`（`mode/active/chain/degraded/reason/cached/probed_at`）里 **`degraded` 只在「要的不是拿到的」时为真**，主动选 `off` **不算降级**。⚠️ **loopback 必须绕系统代理**（`trust_env=False`）：本地代理一开，127.0.0.1 的探测就报 `unreachable`，整站静默降级还不报错。**无 AI 是一等公民**：`/api/search` 与 `/api/word/<w>` 的响应在 `off` 与 `local` 下**逐字节相同**，模板 / 术语表 / 翻译记忆 / 词条直查照样工作，假 Ollama 调用次数 delta **= 0**；`/api/ask` 返回 **`answer: null` + `answer_available: false`（HTTP 200）**，`citations`/`morphology`/`keywords` 照旧填 —— 与「⚠️ 失败文本」严格区分。**`AI_HELPER is None`（import 失败，400）与 `ai.enabled == False`（没后端 / 模式 off）是两件事**，以前都压成 400 + 「装 Ollama」，对 `--ai off` 的用户是纯误导。`start_warmup()` 在 off / 仅在线时直接 `unavailable`，不空转一个注定失败的线程。⚠️ **`'off'` 从此有两个无关含义**（`--xxx-db off` 关库 / `--ai off` 没模型），为让 `check_db_switch.py` 那条「除 `db_switch.py` 外不许出现 `== 'off'` 字面量」的 AST 规则**保持锋利**，AI 侧只比 `MODE_OFF` / `OffProvider.name` / `REASON_OFF`，不写字面量。新路由 **2 个**（`GET`/`POST /api/ai/config`，后者 **仅本机回环**）；**没有新库**。守卫 `check_ai_modes.py` **9 节 108 项**、假绿 `_falsify_v1178` **10 个变异 10/10 HIT**；`check_warmup` 52 项跟着改（`FakeHelper` 补 `chain`）。**后端动了、前端也动了** → `API_VERSION` = `APP_VERSION` = **V11.78**（第四十四次）；规模 90,701 → **93,706**（+3,005 = `web_service` +1,742「`ai/` 1,181 + 两个改造」/ `tests` +1,205 / 前端 js +58）。 |
| **V11.77** | **把「路径」收成一条出口**（V11.76 那条副作用的直接修复，也是 Windows 打包的地基）。13 个模块各自写过 `root = dirname(dirname(abspath(__file__)))`——实测 **19 处**；源码运行时它**永远是对的**，只在**打包后**（`__file__` 在 `_internal/` 里）和**装进 Program Files**（普通用户不可写）才炸，而那时已经出不了包了。新增 `web_service/paths.py`（唯一实现）：`resource_root()`（只读资源根，源码树根 / PyInstaller `_MEIPASS`）、`data_root()`、`user_dir()`（Windows `%LOCALAPPDATA%\EtymologyRAG` / macOS `Application Support` / Linux `$XDG_DATA_HOME`）、`log_dir()`、`user_db()`。**两个可写库（单词本 `vocab_user.db`、翻译记忆 `translation_tm.db`）迁出安装目录**，老位置有数据就**搬一次**（只复制不删原件、目标已存在不覆盖；实测搬完仍报「4 行 / 命中 6 次」）。**V11.76 的日志位置跟着改**：上一版从「CWD 相对」改成「项目根绝对路径」，修了漂移却钉到了安装目录上——装进 Program Files 就是**启动即失败**；现在统一落用户目录，源码 / onedir / 三种部署同一个答案。顺手收掉 `FEEDBACK_FILE` 的 CWD 相对路径，以及形态规则那 5 条候选里的 **3 条永远命中不了的死路径** + 2 条 CWD 相对（实测全仓只有 `rules/morpheme_variant_rules.json` 一份）。⚠️ 新增守卫时又踩一次「测试的坑自己踩」：`§5` 里先调 `user_db()` 触发接管、再 `CREATE TABLE`，直接 `table t already exists`。**新守卫 `check_paths.py` 8 节 40 项**，核心是两条**源码模式下就能红**的判据：① 全工程只有 `paths.py` 能读 `__file__`（AST 查名字引用，注释/docstring 天然不算）；② `user_dir()`/`log_dir()` **不在** `resource_root()` 之下（=「装到 Program Files 写不进去」的可执行形式）；§7 还**真起一次进程**，断言日志出现在用户目录、仓库 `logs/` 一个文件都没多。假绿 `_falsify_v1177` **8 个变异 8/8 HIT**，每个都验「退出码翻转 + 打中指定 §编号 + md5 逐字节还原」，为此给守卫加了 `--only 1,6`（只跑该负责的章节，才证明得了是**这一节**抓到的）。**后端动了、前端只改版本号** → `API_VERSION` = `APP_VERSION` = **V11.77**（第四十三次）；规模 89,699 → **90,701**（+1,002 = `web_service` +245 / `tests` +757）。**没有新库、没有新路由、没有新前端模块。** |
| **V11.76** | **四个「不报错」的缺陷一次性收口**（都是在追 `data/vocabulary.db` 为什么是 0 字节时串出来的）。① **主库 create 模式 + `--db` 零校验**：路径写错会静默造 0 字节空库，服务照常启动、第一条查询才 500 —— 新增 `web_service/db_guard.py`（`connect_ro()` 只读 + `validate()` **五道闸门**：存在 / 非 0 字节 / 是 SQLite / 有 `words` 表 / 行数 > 0，不过就 `exit(2)`），`get_db()` 与 `AIHelper.get_db_connection()` 都改走它。② **`--host` 默认 `0.0.0.0`** → `127.0.0.1`（要对外必须显式传，让"暴露到局域网"成为看得见的决定）。③ **`--api-key` 空转**：`AIHelper.api_key` 自 V11.1 起 0 处使用，却让 `/api/ai/status` 报 `api_key_configured=true` → 删参数、改报 `auth_required:false`。④ **日志目录 CWD 相对**（`web_service/logs/` 那个多出来的目录就是这么来的）→ 项目根绝对路径。**顺带**：`build_vocabulary_db_multi.py` 的 `--db-path` 改必填（写库路径不许有默认值）、归档查询工具补 `os.path.exists` + 只读、7 处旧路径清到只剩注释、`ai_usage.md` 加"已过期"横幅并重写、前端两处"AI 未启用"提示改成 Ollama 三步。⚠️ 写守卫时又踩一次"注释当代码"：第一版在源码文本里找 `sqlite3.connect`，被 `get_db` 文档里那句话打红 → 改用 `tokenize` 抹注释 + `ast` 找**调用**。**后端动了、前端只改文案与版本号** → `API_VERSION` = `APP_VERSION` = **V11.76**（第四十二次）；规模 88,953 → **89,699**（+746 = `web_service` +176 / `tests` +564）。守卫 `check_startup_guards` **9 节 33 项**，假绿 `_falsify_v1176` **7/7 HIT** |
| **V11.75** | **补掉最后三个覆盖洞**（前两版审计量出来、一直如实钉在守卫里的那些）。H1 `这个词来自哪里` → `general`（表里只有 `来源`/`由来`/`词源`，没有 `来自`）；H2 `what does take mean 在这个上下文里` → `general`（中英混写：`mean` 与中文上下文词各说各话）；H3 `what does take mean in this context` → `general`（英文只有 `in this sentence`）。⚠️ **仍然一条裸词都没加**：裸 `来自` 跨度 2 与 `意思`(2) 持平，按表内先后 etymology 在前 → `来自 的意思是什么` 被判成 etymology（实测抢 1 条探针）；裸 `在这个上下文里`(7) 会把 `用 take 在这个上下文里造个句子` 从 example 抢成 wsd（实测 1 条翻面）。定选四条**结构**：`来自(?!\s*的)` / `借自(?!\s*的)`（「X 的…」里 X 是被查的词，不是意图）与 `mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)` / `(?:mean|meaning)\s+in this context`（**把英文 mean 与上下文词绑在一起**，没有 mean 的提问完全不受影响）。顺带收同族 6 条（`怎么来的`/`起源于`/`借用自`/`借来的`/`借词`/`\bcomes? from` —— 最后一条是 `come from` 漏了 `comes from`，又是「关键词不是子串」）。量测 `tests/measure_question_type_gaps2.py`（三节，54 条语料 / 9 条探针）：三个洞全修、**洞外 0 翻面**、**0 抢探针**、8 条相邻类型全保；守卫新增 §12 共 18 项（§7 改成如实报「还剩 3 条没修」）。⚠️ **本版踩到一个新坑**：把几个假绿脚本放进 `for f in ...; do ...; done` 批量跑，被 SIGTERM 杀掉时「已改坏、还没还原」→ **改坏被留在生产代码里**（`span > best_span` 变成「第一个命中胜出」）。新脚本已装信号还原；守卫 §1.4 本来就守这条，**是流程杀的，不是守卫没看出来**。**后端动了、前端只改版本号** → `API_VERSION` = `APP_VERSION` = **V11.75**（第四十一次）；规模 88,237 → **88,953**（+716 = `web_service` +19 / `tests` +697）。守卫 **89 项**，假绿 `_falsify_v1175` **6 正向 + 1 反向全 HIT** |
| **V11.74** | **补掉两个英文覆盖洞**（上一版审计量出来的）。`what does take mean` / `what are the derivatives of take` 以前**一个关键词都不命中**，落到 `general` —— 根因是`derive` 不是 `derivatives` 的子串（derive vs deriv-**a**-tive）、`meaning` 也不是 `mean` 的超串（方向反了）。⚠️ **但不能「加个词」了事**：判据是「匹配跨度最长者胜」，而英文关键词本身可能就是用户要查的词。先量（`tests/measure_question_type_gaps.py`，三节）：**裸 `mean` 抢走 6/14 条探针**（`mean 的同义词有哪些` → definition）、**裸 `derivative` 抢走 5/14**（`derivative 的意思是什么`）、`deriv` 抢 4 条；`does .* mean` 虽然 0 抢走，却**压掉 1 条 wsd**（`what does the word take mean in this sentence`：跨度 **23** > `in this sentence` 的 **16**）。定选两条**结构正则**：`does .+ mean[^\w]*$`（有 `does`、有中间成分、**且 mean 收尾** —— `$` 是量出来的）与 `derivatives? of`。结果：两个洞 + 长说法（`what does the word take mean` / `what does it mean`）全收下，**46 条主语料在两个洞之外 0 翻面**，14 条「查询词就是关键词」探针 **0 抢走**，4 条「带上下文」**仍是 wsd**；**独立**审计脚本 `measure_dead_regex` §3.4 从 **2/46 → 0/46**。守卫 §4.4 从「≤4 条」改成**精确集合**（5 条 —— 松上界只防「正则汤」、防不住偷偷多一条），新增 §11 共 12 项。⚠️ 自我纠错两处：§11.6 第一版**写死正则字面量**（把配置改成不带 `$` 时它照样绿）、还按 `'mean' in 模式` 找（`meaning` 里也有 mean）→ 改成从编译表取**实际在用的那条**；假绿脚本 C 因此从「MISS，红在 §4.4」改成「同时改集合钉，**由 §11.8 抓住**」。**要证明某条断言有独立效力，就得让其它断言都闭嘴。** **后端动了、前端一行没动** → `API_VERSION` = `APP_VERSION` = **V11.74**（第四十次）；规模 87,583 → **88,237**（+654，全在 `web_service/ai_helper.py` 与 `tests/`）。守卫 **71 项**，假绿 `_falsify_v1174` **6 正向 + 1 反向全 HIT** |

| **V11.73** | **T10 第 9 项「程度级阶」：把 `sizeable < big < huge < colossal` 这行方向做出来**。清单判过两次「不做」，但理由自己写着「未下载实测，属估计」—— 真拉下来量：**187 条 scale / 557 档 / 447 个词形**，可展示 **447/447 = 100%**，词频加权口径下有 **3.77%** 的真实查词会碰到。本版只做**便宜的静态版**：新建 **84 KB** 的 `data/degree_scale.db`（主库一条没动）+ 词条页一段面板，四条自我限制（不推断 / 不合并三源 / 不喂 AI / 不做归一化）。**建库前量清六个取舍**：极名能推 **187/187** 但佐证只有 **139/187（74.3%）** → **极名不上界面**（改说「链的两端」）、`rank` 连续 **187/187** → 档位顺序可以当依据、447 个词形全小写（仅 3 个连字符，大小写混用 0）→ 零归一化、`fine` 落 **9 条**链 → 上限设 **3** 盖住 **96.6%** 的词形其余报「另有 N 条」、2 档短链 **62 条（33.2%）**不筛、跨源重名仅 **5 组**→ 不合并。守卫 `check_degree_scale` **8 节 / 76 项**、假绿 `_falsify_v1173` **14/14 + 反向 1/1**。⚠️ 两次自我纠错：改常数（`CHAIN_LIMIT` 3→5）**不是**缺陷（守卫故意不硬编码），真缺陷是「写了上限但不执行」；「排序降序→升序」只判前 3 条时**判据空转**（前三条档位数恰好相同），改成取全部 9 条才抓住。 |

| **V11.72** | **小库开关的最后一个（词族 / 单词本 / `off` 判据）**。V11.60 修了 6 个源，这版收剩下的 `--user-db` / `--family-db` / `word_family` 三个 setter。量出来：唯一实现之外自比 `'off'` **4 → 0**、没走 `resolve()` 的开关 **2 → 0**、`--user-db off` 之后 500 的路由 **2 → 0**、`--wordfreq-db off` 之后词族仍报 `zipf_available: true`（289,023 行）→ **否**。改坏检验时 `sqlite3.connect('off')` 真在工作目录建了一个叫 `off` 的库。 |

| **V11.71** | **T10 第 11 项「跨语言对应」：词条页两行「借自 / 同源」**。数据本来在库里（模板支 77,227 + 语言字段支 66,914，并集 154,729 词形），从没被解析。能出注记 **125,704（81.24%）**、前 1000 常用词 **83.2%**，每词条 **约 94 B**、**0.66 ms**。**不建库、不加查询层**；`language_chain` 因顺序不可靠不展示。 |
| **V11.70** | **冷启动预热：把「模型进显存」从请求路径上挪走**。文档里那句「唯一的断崖是冷启动 22.5 s」第一次被**拆开量**（`tests/measure_cold_start.py`，Ollama 自报 `load_duration`）：模型加载 **页缓存冷 21,862 ms** / **页缓存热 6,096 ms**（被换出后重载只要 6 秒 —— **22.5 s 是开机后第一次，不是稳态**）、**服务进程自己的冷启动 2.10 s**（以前和模型混算）、卸载后第一条真实翻译 **7,396 ms**、热态 **462–534 ms** → 那 7 秒里 **6 秒是加载权重，跟用户那句文本毫无关系**。改法只有一件：服务起来时**后台 daemon 线程**预热（`--warm-translate on|off`，默认 on），实测预热后第一条翻译 **647 ms**；预热进行中到达的请求照常成功（实测 6.77 s，仍比冷启动略快）。三条纪律：**不许影响可用性**（Ollama 没开 / 模型没拉 / 超时只留 `failed` 状态，服务照常起）、**可关**（`off` 就一次都不碰，拼错 `offf` 当场报错退出而不是静默当 on）、**不许冒充翻译**（直连 Ollama，不经过 `/api/translate`，账本 9 个桶与 `request_stats['translate']` 一个数都不许动）。状态在 `GET /api/ai/status` 的 `warmup` 里（`off/pending/running/ready/failed/unavailable` + `load_ms`）。⚠️ **踩坑**：空 prompt 时 Ollama 只回 `{"done_reason":"load"}`、**一个时长字段都没有**，`load_ms` 静默变 0（第一版日志打出「加载 0 ms / 含往返 6120 ms」）→ 改成单字 prompt + `num_predict=1`。守卫 `check_warmup` **8 节 / 51 项**，假绿 `_falsify_v1170` **16/16 + 反向 1/1**。`API_VERSION` = `APP_VERSION` = **V11.70**（第三十六次）；规模 **81,326 → 82,578（+1,252）**（`web_service` +234 / `tests` +1,018 / 前端 +0，只换一行版本号） |
| **V11.69** | **阶段 3：MT 收口 → 链路账本（「只翻没命中的」第一次有了数字）**。这一版**没有新功能** —— 阶段表那句「只翻没命中的，结果落库」V11.68 已做完，补的是它没法核对的那一半。**动手前先量，三条更省的路全被否掉**：并发 31 条串行 27.9 s / 并发 21.8 s = **1.28×**（Ollama `NUM_PARALLEL` 默认 1，线程排队，并发时单条被拖到 12–21 s）、让模型一次翻 31 条不可靠（JSON 模式返回 object、编号模式 **31 进 32 出**，与 V11.66 占位符同类失败）、页内去重 **0.3%**（平均每页 1.8 条）→ 只做可观测。`translate_ledger.py` 9 个桶 + `GET /api/translate/stats`；判据三层：分子（逐出口）/ 分母（`after_request` 独立累加）/ 守恒，**只有守恒不够**（兜底记 `unrecorded` 会让漏记变成记错桶），所以逐出口 + AST 静态必需。**顺手修真 bug**：`'/api/translate' in path` 把 `/api/translate/memory` 也算一次翻译 —— **查一次账、账上就 +1**。真服务实测一页 6 条打两遍：第一遍 `mt 3`、第二遍 `tm 4 / mt 0`，墙钟 2.3 s → **0.3 s**，MT 累计 `calls` **不涨**；12 次请求真进模型 **3 次 = 25%**，`conserved=true`。守卫 `check_translate_ledger` **8 节 / 50 项**，假绿 `_falsify_v1169` **9/9 + 反向 1/1**。`API_VERSION` = `APP_VERSION` = **V11.69**（第三十五次）；规模 **79,981 → 81,326（+1,345）**（`web_service` +225 / `tests` +1,120 / 前端 +0） |
| **V11.68** | **阶段 2：翻译记忆（TM 表 + 写回），方案里的「32.39%」被证伪**。之前译文是每次现场生成、换词即清空。现在翻过的那一句落成库里的一行（`data/translation_tm.db`，**唯一可写的库**，写路径不建库、只有 `main()` 建），下次原样返回、**不再调 MT**（守卫 §4：一个词页 7 条，第一遍 7 次 MT / 第二遍 **0 次**且全为 `source='tm'`）。**方案口径被推翻**：32.39% 是**全库静态去重**（假设全都预翻过），TM 按需长 → 跨词复用实测 **6.85%**、抽 200 词的一页请求 **13.27%**、**70.5% 的词整页一条都不命中** → 不做预翻（172 万条 × 0.5 s ≈ 240 小时 / 441 MB）；真正价值是「同一个词看第二遍不再花钱、措辞不再变」。**三条纪律**：只写 MT 成功（迷你词典兜底不写，降级不落库）/ 已有行 `DO NOTHING`（第一行是权威，模型不许刷回）/ 写失败不影响翻译但 `stored:false` 可见。归一化**不小写**（只多认 0.56%，但 `Polish`/`polish` 会撞）。顺序在受控层**之后**。**踩到真坑**：第一版写路径 `create=True`，守卫的桩把假译文写进生产库 → `check_glossary` / `test_translate_contract` / `check_db_switch` **三个守卫同时假红**；改成只有 `main()` 建库 + 打 `/api/translate` 的守卫统一 `tm_off()`（`tests/_isolation.py`）。新增 `/api/translate/memory` 账本 + `--tm-db`（第 7 个开关）。守卫 `check_translation_memory` **11 节 / 109 项**，假绿 `_falsify_v1168` **11/11 + 反向 1/1**。`API_VERSION` V11.66 → **V11.68**（第三十四次）；规模 **78,411 → 79,981（+1,570）** |
| **V11.67** | **判据 6 收口：`off` 时到底显示什么（真浏览器）+ 静态守卫补两个盲区**。真 Chrome 打开 `127.0.0.1:5099`，搜 `hood` 切到「关」：英文释义 **4 条含中文 0**、例句 **2 条全英文**、词源 **469 字符**、ECDICT 中文**照常**（`n. 头巾, 兜帽, 覆盖, 强盗`）、三块译文 **0/0/0**、`#app` 子节点 **2**；换词到 `happy` 后 `off` 保持；反向点一次回 `ondemand` 并立刻翻 **7 条**。静态守卫补两个盲区：**祖先链**（v-if 在 20 行外）与**间接引用**（`v-if` 用的是 computed 名 —— 从 `app.js` 算依赖闭包自动展开，实测多出 `translateButtonLabel` / `translateButtonTitle`）。`check_def_template` §7 **7 → 19 条**、总数 **167 → 179**，假绿 `_falsify_v1167` **3/3 + 反向 1/1**。**后端一行没动** → `API_VERSION` 停 V11.66、`APP_VERSION` = V11.67；规模 **78,170 → 78,411（+241）**（全在 tests）。 |
| **V11.66** | **翻译链第 ① 层：括号里的术语固定成中文（机制被实测改了一次）**。V11.64 让模板句不经过模型、V11.65 让单词语义走库，但 `(law) A formal accusation…` 里那个 `(law)` 仍是**模型现场译**：今天「（法律）」、明天「（法律上而言）」。本版落地方案第 **①** 层（术语表）—— **滤镜不是闸门**：不决定「要不要翻」，只决定括号里写什么（对照 ①b 是闸门）。**方案原写的「换占位符」被实测否掉**（`probe_glossary_token`，8 条真实释义 × 6 种令牌：`⟦GLOS7_1⟧` 4/8、裸词 5/8、`[[…]]` 5/8、直接写中文 5/8，**上限 62.5% 且丢失是静默的**——模型会把令牌整段删掉，甚至自己把标签改写进句子）。改成**确定性**：删标签 → 整句送 MT → 按「首/尾」拼回固定中文。**为什么不切段（位置更准）**：`probe_glossary_splice` 实测 6 条 4 条译坏，残句单独送翻会选错词义（`plant` → 「植物」、`abroad` 漏出）——位置准但词义错比位置偏但句子通更糟。全库实测 2,525,917 条释义：表 **71 条**（`labels` 32 + `terms` 39）、带标签 **5,231 = 0.207%**、本层处理 **5,156 = 0.204%**（句首 2,775 / **句末 2,381 位置会丢** / 多标签 75 不做）。表只有一份：**`web_service/glossary.json`**，`labels` 区就是 V11.64 那 32 条（`def_template` 改成从这里取，取值逐字未变，守卫用 md5 指纹钉住），`terms` 区本层额外收，**两区故意不同**。判据 5 用**回显桩**补齐（标签没剥就会在译文里看见 `law`），整条只有一个括号时 MT 一次都不调。守卫 `check_glossary` **9 节 / 84 项**、假绿 `_falsify_v1166` **5/5 + 反向 1/1**、回归 **28 套全绿**。**后端动了** → `API_VERSION` V11.65 → **V11.66**（第三十三次）；前端只改 `APP_VERSION`。**规模 76,887 → 78,170（+1,283）**（服务层 +206 / 测试 +1,077 / 前端 +0；`glossary.json` 94 行不计入口径）。⚠️ 顺带查出 **V11.65 记的 76,849 低了 38 行**（实测 76,887，真实增量 +1,129），旧段是历史快照**未就地改** |
| **V11.65** | **翻译链第 ①b 层：整条是词条就走数据库（数据库优先）**。V11.64 让模板句不经过模型了，但**单词语义**还在花模型调用 —— 界面搜索框旁的「翻译」按钮（`index.html:70` → `app.js:2430`）送的正是**一个词**；而 `api.js` 的另一条路 `/api/ecdict/<word>` 注释从 V11.37 起就写着「翻译接口 503 时的离线兜底」，`api_translate` 却**从来没调用过它**（兜底一直是硬编码 34 条）—— **库早就有，接口没接上**。本版把它接成第 ①b 层：整条输入**恰好是某个 ECDICT 词条键**时直接返回词典中文，`source='ecdict'` + `key` + `match='exact'`，**MT 不再被调用**（判据 5 对第 ①b 层同样成立）。**先量再定门槛**（`tests/measure_dict_layer.py`）：`entries.word` 唯一（770,611 / 770,611）、全库 2,525,917 条释义里整条等于某个键的 **36,663 = 1.451%**（去重 17,534）、命中键**最长 6 词 / 25 字符**、**与模板层重叠 0**。8 词以上的键只有 214 个，其中 33 个是 `[网络]`、其余一半是成语一半是语料整句（`an elderly man rented the big red house`）—— **形态上分不开**，所以门槛定 **7 词**（真实数据一条不切、整句键一条不进；代价是约 302 个 8 词以上长短语交给 MT）。归一只做三件事（小写 / 折叠空白 / 去尾部标点），**不做**词形还原、不剥冠词 —— 否则 `to no degree` 会拿到 `degree` 的「学位」，静默错译比不译糟。**不过滤 `[网络]`**（它是来源标签不是质量判定，ECDICT 卡片从 V11.37 起就这么显示），但那批里 **1.67%** 是坏译文，数写在文档里。新守卫 `check_dict_layer.py` **9 节 / 89 项**（§5b 全库复算 + 抽样对账；§6 MT 桩；§7 迷你词典名录 —— 顺带抓出「34 条全在 ECDICT」是假话，`mishappy`/`nonhappy`/`semihappy` 根本不在）；假绿 `_falsify_v1165` **5/5 + 反向 1/1 全 HIT**。**后端动了** → `API_VERSION` V11.64 → **V11.65**（第三十二次）；前端只改了一行 `APP_VERSION`。**规模 75,758 → 76,849（+1,091）**（服务层 +123 / 测试 +968 / 前端 +0，基线在 `0a0180f` 的 worktree 里重跑） |
| **V11.64** | **受控翻译第 ② 层：模板句不再交给 MT（覆盖模板类 81.28%）**。V11.63 把「请求闸门」做对了，但每条释义**仍然交给模型现场翻**（同一句每次措辞都可能不同，错了也没地方改）。本版落地 `docs/TRANSLATION_PLAN.md` 四层路线的第 ② 层：`plural of X` →「X 的复数」、`third-person singular simple present indicative of X` →「X 的现在时第三人称单数」、`a surname from German` →「源自德语的姓氏」；**命中即固定译法、MT 不得覆盖**（判据 5）—— `/api/translate` 的受控层分支排在 AI **之前**，响应 `source='template'` + `rule`，槽位原样保留英文（它指向另一个词条，译成中文反而不知道该查哪个词）。**先量再写规则**：`measure_template_patterns.py` 全库拆「框 + 槽位」，发现 top 10 框里有 4 个尾部是**开放地名集**（`a village in Fresno County, California`）→ 本层不做、返回 None 交 MT；`a surname from` 的语言名有 **1,020 种**（前三名只占 40.6%）→ 语言表按实测写 100 条、表外**不音译**（`Old French` 是「古法语」不是「旧法语」）。最终**不是 top 10，是 31 条规则**：全库命中 **798,616 / 2,525,917 = 31.62%**（占模板类 982,547 的 **81.28%**），自由文本误伤 **0 / 1,543,370**。**抓到三件事**：① 第一版 43 条里 6 条全库 **0 命中**、8 条只命中 1～79 次 → 删 14 条，门槛写成「命中 < 20 = 死配置」；② `comparative form of` 的 3,321 条真实形态是 `… able: more able`，冒号后是它自己给的屈折形式 → 不拆 `A: B`，留给 MT；③ 量测脚本的屈折-of 正则把 `inflection of` 写进交替项、后面还要求一个 `\bof\b`（等于要求两个 `of`），`inflection of be able to:` 这类真模板被算成自由文本 —— 修好后 38.90% 不变但口径对了。**后端动了** → `API_VERSION` V11.63 → **V11.64**（第三十一次）；前端一行没改（`api.js` 只读 `data.translation`），`APP_VERSION` 仍同步。新守卫 `check_def_template.py` **8 节**（含 §6 判据 5：把 `AI_HELPER.translate` 换成「一被调用就抛异常」的桩，模板命中必须仍 200 + `source=template`，反向要求自由文本必须仍走 MT；§7 判据 6 静态：英文原文 / ECDICT 不许挂翻译闸门），假绿 `_falsify_v1164` **5/5 + 反向 1/1 全 HIT**；回归 26 套全绿。**规模 74,601 → 75,758（+1,157）**（服务层 +379 / 测试 +778 / 前端 +0，基线在 `de4a3b6` 的 worktree 里重跑） |
| **V11.63** | **翻译三态化：把「显示开关」改成「请求闸门」（默认按需）+ 词性中文**。V11.3 起 `showBilingual` 只控制 `index.html` 的 4 个 `v-if`，而换词时 `translateDetailContent()` 是**无条件**调用的 —— **把双语关掉，请求照发，只是结果不显示**。实测每换一次词 **7 条**（4 释义 + 2 例句 + 1 词源；`happy`/`bank`/`time`/`dictionary` 都是 7），7 条并发墙钟 **2.24 s**、冷启动第一条 **27.9 s**、展开全部分组 ≈ **43 条**（6 倍）；主库 5 张表**没有翻译缓存表**、`web_service` 无一句 `INSERT … translation`、换词即清空 → 回看上一个词要全部重翻（结构上永远不会变好）。**改法**：`translateMode` = `off` / `ondemand`（**默认**）/ `always` 落 `localStorage`（值先验形态、脏值回退），唯一闸门 `applyTranslateModeOnWordLoad()` **只有 `always`** 自动翻，`ondemand` 点「翻译本词」才请求，`off` 一次点击即切回 `ondemand` 并立刻翻译（**能力常驻**，判据 1/2/3），展开释义分组 / 例句也受闸门约束。**顺带**后端下发 `merged.pos_labels`（复用 `pos_norm.pos_label()` 这份唯一权威，全库 **31 个词性码**），前端顶部词性标签与行内 `def.pos` 显示中文、**不存第二份映射**（没配中文的码原样显示）。**后端动了** → `API_VERSION` V11.62 → **V11.63**（第三十次）。无头新增 **§32（9 条断言）**（含「闸门确实挂在 handleSearch 上且无裸调用绕过」），`check_word_payload` 250 → **302 项**（新增 §5：同序等长 / 有中文必换 / 无中文原样 / 与 `pos_label()` 独立复算），假绿 `_falsify_v1163` **4/4 + 反向 1/1 全 HIT**；回归 26 套全绿，真服务 `api_version = V11.63`、`pos_labels` 与 `pos_list` 对齐。**规模基线取 `c88fa49` 的 74,261**（不是 V11.62 段的 74,043，否则虚报 +558）→ **74,601（+340）** |

| **V11.62** | **词条详情不再下发 `etymology_detail`（零消费字段，纯白传）**。`query_word_metadata()` 给每个 `sources[source]` 附 10 个字段，其中这一块（`{etymology_templates, etymology_text, …}` 整块原始结构）**前端一次都没读过**（`grep -rn etymology_detail frontend/vue_latest` **0 命中**）→ 删掉，**数据仍在 `words.etymology_detail` 列里，一行没动**。⚠️ **我的初判「它是白传大头」被实测否掉一半**：12 个常用词整条响应 **2,430.3 KB**，`etymology_detail` 只有 **64.5 KB = 2.7%**（模板部分 15.7 KB = 0.6%）；真正的体积是 `relations_by_source`（**≈60%**，`time` 单字段 271.1 KB = 62.3%）+ `relations_flat`（**≈40%**，178.8 KB = 41.1%）—— 两者是同一批关系的两份投影（≈1.7× 重复）但**都有消费者**（`app.js` 主用 + 兜底、`graph-module.js` 建树），删它们要先改前端兜底 = **改契约**，所以**一个字节都没动**。⚠️ **同一个字段两个分母差 13 倍**：只算 `metadata` 这块它占 **35.2%**（6 词 147.0 → 226.8 KB），放回整条响应只剩 **2.7%** —— 报数不说清分母就是虚报。全库该列 **2,380,743 行 / 均 324 B/行**。**后端动了** → `API_VERSION` V11.61 → **V11.62**（第二十九次）。新守卫 `check_word_payload.py` **250 项**（4 节：该没的必须没 / **该在的一个都不许少**（9 个 per-source 字段 × 每个 source + 4 个顶层）/ 前端不许再引用 + **判据自检**（拿确含该串的文件证明扫描器真能命中）/ 体积**只打印不设阈值**且**旧值由脚本自己从库里复算**），假绿 `_falsify_v1162.py` **3/3 + 反向 1/1 全 HIT**；真启动 5099 验过 6 个词 0 处泄漏。**规模基线取 `b1e7dbb` 的 73,773**（不是 V11.61 段的 73,329，否则算出假的 +714）→ **74,043（+270）** |
| **V11.61** | **`detect_question_type` 的 4 条 `.*` 死配置必须真的能命中（判据换成「最具体者胜」）**（V11.60 单子上的「已知未修 ⑥」）。卡片写「4 条写成正则、代码走子串匹配、**永远匹配不上**」—— 量完 **数字对、方向错**：字面打出 `.*` 照样命中 **4/4**，真问题是「**意图覆盖为 0**」（真实意图样本 0/8）。⚠️ **卡片没提的更严重问题**：旧判据「第一个命中胜出」→ **谁在 dict 里靠前谁赢**，`story`(第1类) 抢走 `history`(第7类)、`sentence`(第4类) 抢走 `in this sentence`(第5类)、`不同`(第3类) 抢走 `不同含义`(第5类)；全表 **12 对**跨类型包含、**3 对真遮蔽**，24 条无争议样本 **7 条判错（29.2%）**。⚠️ **后果不是「降级」是「给错指令」**：`build_context` 有 **6 个 system_prompt 专用分支**（覆盖 8 类）+ **4 组【重要提醒】**。**改法**：① 子串 → `re.search`（4 条正则真生效；其余 76 条无元字符、与子串等价）；② 判据 → **匹配跨度最长者胜**（平局按表序）；③ 两条配置真的改：`给我.*句` → `句子`（原正则要求句首是「给我」）、`什么意思.*上下文` → **双向**（原方向漏掉「上下文在前」）。设计验证：24 条样本错判 **7 → 4 → 2 → 1**，内置 5 条文案 **0 变化**。**可测性**：编译逻辑抽成模块级 `_compile_question_patterns()`，非法正则退回 `re.escape` 并记进 `question_pattern_fallback`（以前直接扔进 `re.search` = 一次提问一个 **500**）。**后端动了** → `API_VERSION` V11.60 → **V11.61**（第二十八次）。新守卫 `check_question_type.py` **59 项**（10 节，含「不许退回 `kw in question_lower`」与独立复算），假绿 `_falsify_v1161.py` **8/8 + 反向 1/1 全 HIT**。⚠️ 三处「测量工具自己骗人」已记档（死配置算成正常胜者 / 正则漏 `q_type in (...)` 把 6 个数成 4 / 给内置问题写死期望值造成假红）。 |
| **V11.60** | **`--xxx-db off` 必须真的关得掉：小库开关改成三态**（V11.59 单子上的「已知未修 ⑤」）。7 个启动参数的 help 都写「设为 off 可关闭 X」，**文档承诺了、代码做不到** —— 实测传 off 之后**仍然开着 6/6**、接口层**关不掉 4/4**；⚠️ **根因比卡片写的严重**：不是「跳过 setter」，是 `db_path() = _DB or _default_db()` 这**一个 `or`** 让 `None` 同时表示「没设置」和「关掉」，两者不可区分 —— 所以就算**显式**调 `set_xxx_db(None)`（卡片没提到这条路），真关掉的也是 **0/6**。对照组：`word_family` 是 7 个里唯一能关的，因为它的 `is_ready()` 里**没有**默认回退。**修法**：新增 `web_service/db_switch.py`（三态 `DbPath`：未设置 / 关闭 `OFF='off'` / 指定，关闭时 `path()` 返 **None**），六个查询模块把 `_DB = None` 换成 `DbPath(lambda: _default_db())`，`web_api.py` 六个开关改成 `set_xxx_db(db_switch.resolve(raw))` **三态直传**（顺带删掉 6 份手抄的默认路径，默认值只剩模块里那**一处**，铁律 1）。⚠️ **修的过程中踩到两个卡片里没有的坑**：① **关掉之后接口全线 500** —— `db_path()` 第一次能返回 `None`，六个查询入口把 `None` 喂给 `os.path.exists()` 抛 `TypeError`；**这条路径从来没被走到过**（铁律 36）。② **「被关掉」被报成「没建」** —— reason 只有 `db-missing` 一种，界面显示「XX 库尚未构建」，**库明明在、是用户关的**，这是撒谎 → 新增 `db-off`，判据只有 `db_switch.reason()` 一处，前端 4 个模块 + 4 处模板分支各加一条「已用 `--xxx-db off` 关闭，不是没构建」。**真启动验证**（不是 test_client）：带 4 个 off 启动 → 日志「已启用 3/7（zipf, family, polarity）\| 关闭 ecdict, colloc, oewn, cmudict」，四个端点全部 `available:false` + `reason:'db-off'`。**后端动了** → `API_VERSION` V11.59 → **V11.60**（第二十七次）。新守卫 `check_db_switch.py` **74 项**（10 节，含反向约束「没传参数必须回到默认」），假绿 `_falsify_v1160.py` **8/8 + 反向 1/1 全 HIT** |
| **V11.59** | **引用条目截断必须报数**（V11.58 单子上的「已知未修 ④」）。`_build_citations` 一直有两个**静默上限**：每类 5 条 / 总数 20 条 —— 超出的部分**一个字都不说**，AI 拿到一份「看起来很完整」的列表，于是把「**引用列表里没有**」讲成「**数据库里没有**」。⚠️ **开工先证伪这张卡自己**：单子写「`take` 有 927 条关系、被 `query_network` 截掉」—— **927 这个数是对的，背锅的接口错了**，砍它的是 `_build_citations`（铁律 60 第二次）。⚠️ **实测比卡片写的严重得多**（`tests/measure_citation_truncation.py`，取**关系最多的 300 个词**看最坏情况）：能引用 **195,665** 条、实际只给 **5,858** 条，**真截断 97.0%**（189,807）；**300/300 个词全被截**；**281/300（93.7%）的词至少有一个关系类型一条都没进**；去重（`seen`）吃掉 **0** 条 —— **截断与去重必须分两个数报**，混在一起会虚报损失（铁律 38）。⚠️ **第二个发现：每类 5 条是按 `relation_type` 的字母序取的**。`query_word_info` 的 `SELECT * FROM relations WHERE word = ?` **没有 `ORDER BY`**，实测走 `idx_relations_word_type(word, relation_type)` → `antonym` 永远第一、`derivation` 永远第二（而它往往条数最多：`time` 有 1,182 条）、`synonym`/`verb_group` 永远最后，**与信息量无关**。本版**不换顺序**（那是另一个决定），只把它说出来。⚠️ **第三个发现：总数上限会「饿死」用户问的第二个词** —— 实测最常用 60 个词里 **58 个（96.7%）单靠自己就能吃满 20 条**，所以一次问两个词时第二个词一条都进不来，而 AI 完全不知道。**改法三件（都是「说出来」，不是「不截断」）**：① 两个上限提为模块级常量 `CITATION_CAP_PER_TYPE=5` / `CITATION_CAP_TOTAL=20`（以前是函数里的局部字面量 = 第二份实现，铁律 1）；② 新增 `_build_citation_stats()`，**同一套循环再不截断地走一遍**，返回 `available / kept / dropped_per_type / dropped_total / dropped / types_starved` 等，恒等式 `kept + dropped == available` 与 `dropped == per-type + total` 都有守卫钉住；③ 新增 `_render_citation_boundary()`，被截断时在【可引用数据】之后、**在【请回答】之前**插一段【引用边界】，**没截断时返回空列表**（不打空标题，V11.50 事故）。向上兼容：`citations` 每条仍带 `truncated: False`（前端不消费它，但旧调用方读会 KeyError）；`_inject_citations(..., citation_stats=None)` 时不渲染；`/api/ask` 新增 `citation_stats` 字段。**后端动了** → `API_VERSION` V11.58 → **V11.59**（第二十六次）。守卫 `check_ai_context` **679 → 725 项**（新增 §15），假绿检验 `_falsify_v1159.py` **8/8 + 反向 1/1 全 HIT**。⚠️ **踩到驱动器级的新坑并已修进共用实现**：改坏串（12 空格）被 docstring 里**16 空格**那行**包含**，`str.replace(old, new, 1)` 只替换了第一处 = docstring，**真代码一个字没动**，驱动器报 MISS 假绿 → `run_checks` / `reverse_checks` 的预检从「`old` 在不在」升级为「**`old` 必须恰好出现一次**」 |
| **V11.58** | **【词源】段终于给 AI 看到了结构化的词源链**（V11.57 单子上的「已知未修 ①」）。⚠️ **前提的一半是假的，先证伪再动手**：单子写「`etymology_relations` 453,583 行 / `pie_root` 39,920 行 AI 看不到」，实测前一半**早就进去了** —— `build_unified_index_v2.py:559` 把 `etymology_relations` 导成 `relations` 表里 `relation_type='etymology_relation'` 的 **1,530,274 行**，抽 4,000 个词逐词对账 **4,000/4,000 完全一致**。真缺口只有**没有 `relations` 对应物**的三个字段：`language_chain` **66,914 词** / `pie_root(s)` **39,920** / `origin_language` + `origin_forms` 各 **63,887**，按词去重并集 **66,914 个词（占 141 万词形的 4.7%）**；而「有这些字段、`etymology_text` 却是空的」只有 **37 行** → 本版的真价值是**给已有自由文本的词补可引用的准确值**，不是补空白。⚠️ **三个字段名全是谎，一个都没敢照原名写进 prompt**：`language_chain` **不是年代顺序**（构建脚本 `:157–174` 是「首次出现去重」；PIE 在首位 **48.9%**、末位 **3.5%**、两头都不是 **47.6%**；**15,255 条链以 `English` 开头**）→ 标签叫**「涉及语言」**、用 `、` 连、**不画 `→`**；`pie_roots` **大多不是词根**（构建脚本只要求「语言是 PIE 且以 `*` 开头」；去掉 `*` 后 **78.0%** 的元素是词缀形态、**70.7%** 的词首元素就是词缀）→ 标签叫**「PIE 重建形式」**；`origin_*` 同样依赖 link 顺序 → 叫**「直接来源」**。**形状**：每源最多 3 行、跨源去重，三个上限都是常量（`ETYM_CHAIN_MAX=10` / `ETYM_PIE_MAX=6` / `ETYM_ORIGIN_MAX=4`），超了报「（另有 N 个）」**不许静默截断**；【数据边界】与标题判断**共用同一个 `chain_lines`**（V11.50 空标题事故）。量过才敢写：120 词分层抽样（三档各 40）命中率 **31.7%**、梯度 **58% / 28% / 10%**、每词约 **110 字符**。**后端动了** → `API_VERSION` V11.57 → **V11.58**（第二十五次）。守卫 `check_ai_context` **641 → 679 项**（新增 §14），假绿检验 `_falsify_v1158.py` **8/8 + 反向 1/1 全 HIT**。⚠️ 又抓到**守卫自己空转**的真事：A 项把渲染调用换成 `chain_lines = []`，守卫**照样全绿（674/674）** —— 那两条断言是字面串 grep，串还活在**注释**和【数据边界】元组里。改成正则抠出真实那**两行** + 断言变量名 + 重放改坏副本才通 |
| **V11.57** | **【词素切分】不许在真词根后面挂注解：`*pel- (fold)` → `*pel-`、`-en#etymology 4` → `-en`、`-archy: rule` → `-archy`**（V11.56 列的「已知未修 ①」）。⚠️ **分母又变了，必须重跑**：V11.56 记的「554 条」是**上一版的分母**，本版在 V11.56 HEAD 上重跑得 **618 条**（`tests/measure_dirty_suffix_forms.py`）；而**只看「含空白」那一桶会把波及面少报 22%** —— 剥注解的函数挂在渲染循环里对**所有 form** 都跑，全表实测改 **514 条**，其中 **113 条根本不含空白**（`al-#etymology_2` / `an-#prefix_2`：锚点直接粘在词缀上）。⚠️ **三刀，每刀都有形状上的停手条件**：① `#anchor`（连尾部 ` \d+` 一起吃，否则剩个光秃秃的 `4`）；② ` X: 释义` —— **只有 `:` 后紧跟空白**才算释义分隔符（`bꜣjr b-ba-a-y:r*z1-p1` 里那个冒号后面是字母，是埃及学转写，**不许动**）；③ `(...)` —— **只剥「独立成 token」的那一对**（`(` 前是行首/空白、`)` 后是行尾/空白）。⚠️ **第 3 条是本版命门，也是铁律 50 的又一次**：括号在这一段是**两套记法** —— `*(s)ker-` 里的 `(s)` 是 **s-mobile**，是词根拼写本身；照「剥所有括号」写，实测会把 **54 条**真词根削成 `*ker-`（`circle`/`crown`/`crest`/`corona`/`circus`/`corium`… 全是这条 PIE 根）。全表实测：内嵌括号 **470 种取值 / 1,217 行**，被本函数削掉 **0**。⚠️ **配不成对 → 整条原样返回**（`*pel- (fold` 不许硬截断成 `*pel-`）。效果：定向样本 **40/40 全变**、段落字符 **2,778 → 2,372**、词素行里的左括号 **23 → 2**；全表 **514 条**改动、剥完变空被剔 **1 条**（`(di-)`，要报数）。**后端动了** → `API_VERSION` V11.56 → **V11.57**（第二十四次）。守卫 `check_ai_context` **575 → 641 项**（新增 §13），假绿检验 `_falsify_v1157.py` **8/8 + 反向 1/1 全 HIT**。⚠️ **已知未修（本版量到没动）**：① **逗号串 759（V11.56 数）/ 词根+脏后缀的另一半** —— `plain` 桶 **141 条**（`stem pod-`、`in compounds "great-/grand-` 之类，**87 种噪声 token**，只有词表治得了，而词表不会自己长）；② `pie` 桶 **71 条**（`*in gagin`、`*ḱḗr ~ *ḱr̥d-`）**确实不该动的真 PIE**，空白是本体；③ 无空白的内嵌括号 **1,191 条**（`-aci(ty)`、`(cy)cl(o)-` 行内缩写）本版一律不碰；④ 副作用：同词内重复成员 **689 → 747**（`#etymology 4` 与 `#etymology 2` 都剥成 `-en`），只报不修 |
| **V11.56** | **【词素切分】不许有逗号串 form：`-āx, -ācis` → `-āx/-ācis`**（V11.55 列的「已知未修 ①」）。⚠️ **先重新量，不抄上一版的数**：V11.55 分桶时量的是 759 条，那批里 **503 条已经被释义判据吃掉**了，所以本版分母是**当前 HEAD 上活着**的真词素 **299,808** 条、含逗号/分号的 **303 条（0.10%）**（不可复现的数字 = 负债，必须重跑 `tests/measure_comma_forms.py`）。⚠️ **「逗号串」也不是一种东西，是三桶**：F1 **156**（成员全是词缀/PIE 写法，`-āx, -ācis`、`*-istaz, *-ōstaz`）→ **归一全留**；F2 **111**（词缀 + 一个光秃英文词，`bio-, life`）→ **剥掉那个释义成员**；F3 **36**（一个词素写法都没有，几乎全是语言码 `gmw-cfr,lb`、`es-ear,pt`）→ **整条剔**。⚠️ **方向是「归一」不是「拆成多条」**：段里 ` + ` 表示「由这几个成分构成」，写成 `-āx + -ācis` 就是在**谎报组合关系**（拉丁后缀的主格与属格是同一个东西的两个写法）；用 `/` 才对，并往总纲第 9 条补一句「`/` 是异体、不是相加」。三条候选方向是**比误伤比出来的**：A（拆成 ` + `）在 156 条 F1 上**安全的只有 0 条**；C（只留第一个成员）会丢 **203 个成员**。形态判据抽成两层 `_is_affix_shape`（`-` 头尾）/ `_is_morpheme_shape`（`*` 或词缀），**⚠️ 不许合并成一层** —— 合并后 V11.55 的「不含 `*`」子句等于有了双重保护，假绿 B 项当场失去鉴别力（本版真事）。效果（定向样本，按目标行反查出的 **40 个真受影响**的词）：段落字符 **4,175 → 3,962**、**40/40 全变**、1 个词整段空；全表 **284 个词**受影响（102 个只是被剥、35 个整段空），成员 **649 → 446**，词素行里的逗号 **59 → 0**。**后端动了** → `API_VERSION` V11.55 → **V11.56**（第二十三次）。守卫 `check_ai_context` **516 → 575 项**（新增 §12），假绿检验 `_falsify_v1156.py` **8/8 全 HIT**（8 正向 + 1 反向）。⚠️ 本版**只做逗号串这一刀**：`*pel- (fold)` / `-en#etymology 4` 那 554 条该**剥**不该剔，留给下一版 |
| **V11.55** | **【词素切分】不许有英文释义 form：`agent-noun suffix`、`110-year old` 剔出去**（V11.54 列的「已知未修 ①」）。先量形态：前四版过滤后**活着**的真词素 302,883 条里 form **带空白**的 **3,951 条（1.30%）**，全在 etymology_db，影响 **3,377 个词**。⚠️ 关键在**「带空白」不是一种垃圾，是三种**：纯英文释义 2,638 条（`agent-noun suffix`）**该剔**、逗号串 759 条（`-āx, -ācis`）**是多个真词素不该剔**、带词缀形态 554 条（`*pel- (fold)`）**词根是真的不该剔** —— 所以「含空白就剔」这条一刀切**会连坐 876 条真词素**，被否掉。判据 `_is_gloss_morph_form` 是**形态规则，不认识 "suffix" 这些词**：三条同时成立才算释义（含空白 + 不含 `*` + 没有任何 token 以 `-` 首尾）。被判成释义的 3,075 条抽**两端各 12 条 + 中段随机 30 条**（seed 20261019）逐条人工核对，**零误伤**才敢定。⚠️ **120 词抽样这一版是空转**：那批抽样**一个都没碰到**目标数据，`0 → 0` 看着像什么都没改 → 另捞**定向样本**（全表捞出 40 个真受影响的词）才拿到真数字：段落字符 **2,642 → 1,226（−53.6%）**、**15 个词整段消失**。**后端动了** → `API_VERSION` V11.54 → **V11.55**（第二十二次）。守卫 `check_ai_context` **440 → 516 项**（新增 §11），假绿检验 `_falsify_v1155.py` **8/8 全 HIT**（8 正向 + 1 反向）。⚠️ 本版**只做纯英文释义那一刀**：逗号串 759 条可先拆开、`*pel- (fold)` / `-en#etymology 4` 那 554 条可**剥**括号释义与锚点（跟 V11.54 剥尖括号同一套路）——**故意留着没动**，留给下一版 |
| **V11.53** | **【词素切分】不许有占位符 form：`decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`、`rickshaw → -` 剔出去**（V11.52 列的「已知未修 ①」）。全表 319,072 条真词素里 **16,177 条（5.07%）** 的 form 一个字母/数字都没有，**全在 etymology_db**（morpholex 0 条），取值只有 7 种（`-` 15,922 / `*` 248 / `-'` / `-&` / `->` / `*(` / `*⏎*(*`）—— 没有一条有语义。判据写成**形态规则**而不是白名单（白名单漏第五个值），并且**不许写正则字符区间**：第一版用 `[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF]`，把 `-ский` / `ἀ-` / `*板橋` / `ভোট-জলকীয়া` 共 **455 条真词素**误判成占位符 → 判 Unicode 属性必须走 `str.isalnum()`。新增纯函数 `_usable_morph_form`，并把 V11.52「词素行与详情行同进同退」推广成：不出词素行 ⇔ 不出详情行（量过波及面：详情键**只出现在 morpholex 的 68,617 行**、且这 68,617 行全是至少有 1 条真词素的 → 推广影响面 0）。120 词抽样：含占位符的词 **15 个（12.5%）**、内容行 **96 → 94**、段落字符 **4,440 → 4,350**、2 个词整段消失（`california` / `ecranche`）；全表 **9,471 个词的 etymology_db 整源静默**（占受影响行 58.6%）。**后端动了** → `API_VERSION` V11.52 → **V11.53**（第二十次）。守卫 `check_ai_context` **328 → 387 项**（新增 §9），假绿检验 `_falsify_v1153.py` **8/8 全 HIT**（8 正向 + 1 反向，C 条盯的就是上面那个真事故）。⚠️ 本版量到但**没动**的：21 条字符串化空值（`null` 15 / `nan` 3 / `none` 2 / `na` 1）—— 它们含字母、形态规则盖不住，开名字黑名单风险更高 |

| **V11.52** | **【词素切分】不许有平凡切分：`three → three`、`gives → give` 剔出去**（V11.51 留的第 ① 张卡片）。先量形态：morpholex 的 **31,116** 条单词素记录里，form == word 的 **45.7%**、`word = form + 屈折尾` 的 **48.3%**，合计 **93.4%** 是零信息；81 种尾巴**没有一个是派生词尾**（`+s` 7,317 / `+ing` 2,133 / `+ed` 2,002 / 双写末辅音 + ing/ed 共 920）。**先把两个候选判据拿去比误伤**：拟议判据在 PIE 词根链上只剔 436 行（409 同义反复 + 27 真屈折），而「form 是 word 的前缀」会剔 2,862 行、其中包含 `-acal → -ac` 这种真词素关系（`-ac` + 派生后缀 `-al`）→ 取拟议判据，且**清单里只放屈折词尾**。改法：`INFLECTION_TAILS` / `DOUBLING_TAILS` 两个常量 + `_is_inflection_of` / `_is_trivial_morph` 两个纯函数，`_render_morpheme_block` 多一个 `word` 参数，**平凡 source 整源不出**（词素行与详情行一起剔，只剔一半会留下 `切分={(three)}`）。120 词抽样：内容行 **204 → 96（−52.9%）**、段落字符 **7,910 → 4,440（−43.9%）**、有内容的词 **80 → 62**、18 个词整段消失并如实报缺失。**后端动了** → `API_VERSION` V11.51 → **V11.52**（第十九次）。守卫 `check_ai_context` **240 → 328 项**（新增 §8），假绿检验 `_falsify_v1152.py` **9/9 全 HIT**（9 正向 + 1 反向）。⚠️ 两处翻车：① 假绿检验第一版 **1 个真 MISS** —— 判据改成 `len(forms) == 1 and True` 时守卫全绿，因为没人盯着「单词素但 form 与查询词无关」这种情况；② V11.51 的正向夹具 `videos` / `programme` / `tweeted` / `gives` **在本版全部变空**，它们的数据本身就是平凡切分 |
| **V11.51** | **【词素切分】段只认真词素：kaikki 的 58 万行屈折形式剔出去**（V11.50 留的第 ① 张卡片）。量出来的判别式干净到可以直接当代码：kaikki **988,643 条**形态记录里**带 `type` 的是 0 条**（100% 只有 `form` + `tags`，tags 是 `plural` 412,246 / `alternative` 148,117 / `past` 127,987 / `participle` 122,901 …），而 etymology_db **198,391 条** / morpholex **120,681 条**是 **100% 带 `type`** —— 三个源上都是 0% 或 100%，所以「**带 `type` ∈ (root,prefix,suffix) 才算词素**」零误伤零漏筛，且比按来源名拉黑更抗改。改之前 120 词抽样里【词素切分】的 285 行内容有 **81 行（28.4%）来自 kaikki**，即 AI 拿到的「词素」是 `take → takes`、`three → free/t'ree/thre`、`told → tolds`、`likely → likelys`；改之后这 81 行全部消失（13 个只有 kaikki 的词整段没了，由 V11.50 的空标题守卫接去如实报缺失）。**先量清楚该剔还是该留**：这些形式里 ecdict 的 `inflections` 表（81,177 行，还带中文标签）**已经给过 36.5%**，剩下 63.5% 逐个按 tag 分类 —— **50.9% 是平凡形式**（就是词 + s/es/ed/ing，AI 不需要数据库也知道），真正非平凡又没被覆盖的那批实测全是 `three → thre/þree/threy/thrie`（obsolete 异体拼写）与 `nearly → nearlier` 这种 Wiktionary 误解析 → **没有一条有价值**，所以是剔掉，不是另开一段【屈折形式】（那就是同一概念的第二份）。**报数不逐词写**：实测逐词写「另排除 N 条」会让 prompt **净变长**（+3,645 > 省下的 2,602），改在**严格性总纲第 9 条**里一次讲清「该段只有词素、屈折形式不出现在该段、要讲屈折去【补充数据】找 ECDICT」——单次问答净收支 **+131 字符**（总纲 +152、词素段 −22）。判别式是常量 `MORPHEME_TYPES`，**唯一实现点**在 `_render_morpheme_block` 里拦在渲染之前（不许调用方先过滤，那就是两份判据）。**后端动了** → `API_VERSION` V11.50 → **V11.51**（第十八次）。守卫 `check_ai_context` **179 → 240 项**（新增 §7），假绿检验 `_falsify_v1151.py` **8/8 全 HIT**（8 正向 + 1 反向）。⚠️ 第一版假绿检验跑出 **3 个 MISS，全是守卫自己的毛病**：守卫循环被测代码的 `MORPHEME_TYPES`（清单缩水时循环也跟着变短 = 自证）、`check('ECDICT' in rule)` 是空转（总纲第 1 条里就有 ECDICT 四个字母）、预期消息选错（那些词还有 `词素数=1, PRS特征=…` 详情行顶着）|
| **V11.50** | **AI 提示词里的「词素切分」不再挂空标题、不再假报已提供**。`words.etymology_detail` 这一列**全表 2,380,743 行 100% 非空**（哪怕是 `{"etymology_templates": [], …}`），而渲染器只认 `nmorph` / `prs_signature` / `segmentation` 三个键（**只来自 morpholex，68,617 行**）—— 旧判据 `bool(morphemes_by_source or etymology_detail_by_source)` 于是**恒真**：120 词的抽样里标题 **100% 会打**，其中 **22.5%** 底下是一行内容都没有，而【数据边界】又把它们**全部**算成已提供。**先量清楚该补还是该删**：被忽略的 15 个键逐个全表数过非空行数 —— wordnet 的 `morphemes` 155,287 行**值全是空列表**、unimorph 装的是屈折 schema（`N;PL`）、etymology_db 装的是词源链、kaikki 装的是未展开的 Wiktionary 模板 → **没有一个是词素，正解是删标题而不是补渲染**。改法是把顺序反过来：**先 `_render_morpheme_block()` 渲染成行，有内容才打标题**，【数据边界】用**同一个** `bool(morph_lines)` 当判据（两套判据必然分叉），旧判据从源码里删干净。渲染逻辑一字未改（`nmorph=0` 这类边角行为与旧代码一致）。改完同一批 120 词：空标题 **27 → 0**、谎报 **120 → 0**、反向 0，27 个词的【数据边界】**第一次**如实写上「词素切分」缺失（prompt 只省 432 字符 / 0.08%，省字符是小事）。**后端动了** → `API_VERSION` V11.49 → **V11.50**（第十七次）。守卫 `check_ai_context` **146 → 179 项**（新增 §6，正向夹具只挑 morpholex 有数据的词），假绿检验 `_falsify_v1150.py` **7/7 全 HIT**（6 正向 + 1 反向）|

| **V11.49** | **AI 深度分析终于拿到了另外 6 个小库的数据**。在此之前 `ai_helper.py`
**一个小库模块都不 import**、`AIHelper` 只收主库路径 —— 7 个库里 AI 只连 1 个，而且**不会报错**：
prompt 照常生成、回答照常返回，用户看到的「数据库中没有相关信息」和「AI 偷懒」长得一模一样。
`tests/measure_ai_context.py` 分层抽样 120 词（seed 20261018）量出缺口：小库里有 **3,671 条**事实
AI 一条都看不到，命中率是 ecdict **74.2%** / wordfreq **70.0%** / cmudict **68.3%** /
word_family **61.7%** / collocations **54.2%** / oewn **49.2%** / polarity **20.0%**。
最刺眼的一条：主库 `definitions` 含中文 **0.00%**（前 4000 行实测），而 ecdict 有 **74.2%** 的中文释义
—— AI 一直在**自己翻译英文释义**。改法：`AIHelper` 新增 `extra_db` 与
`_query_extra_sources()` / 纯函数 `_render_extra_sources()`，prompt 里新增【补充数据】段
（中文释义 / 考纲标签 / 变形 / zipf 档位 / 真实语料搭配 / 同族词 / 词网义项 / 美式读音 / 情感倾向），
**每个来源都有上限且必须报数**（「共 N 条，显示前 M 条」），缺哪些源写进【补充数据边界】。
跨层抽样 40 词实测：prompt **3,954 → 4,584 字符（+16%）**，**30/40** 的词第一次拿到了补充数据。
**后端动了** → `API_VERSION` V11.47 → **V11.49**（第十六次；V11.48 只改前端，跳过）|

| **V11.48** | **图谱不再「竖着长成一条」**。面板 761×411（长宽比 1.85），而 `take` 的图收敛成 820×2056（**0.40**）：fit 之后 zoom **0.171**、字号 **≈2.9px**、**横向只用 15.8%**。三个猜测全被量掉：起点（全 `(0,0)`/圆环/横条/竖条五种都 0.36–0.41，`randomize` 也让 51 个节点全动但仍 0.382，headless 合成星图**同参数是 0.998**）、间距（150→70、12000→3000，zoom 只到 0.180）、**最后落在节点太宽**（强制成 200/120/60 → 0.392/0.582/0.816）。改法：星形图按**容器长宽比**摆椭圆环，`k` 取「放得下的最大个数」（按真实宽度判重叠），放不下的只 `display:none` 并**在顶栏报数**；半径按**比例**内缩（固定 pad 会把椭圆压得比面板更扁）。真浏览器：zoom **0.171→0.783**、字号 **2.9→13.3px**、横向占用 **15.8%→72%**、0 重叠、画 17/51；展开第二层自动回 `cose` 且**先复位上一轮的 display**（63 节点 / 0 隐藏）。**后端一行没动** → `API_VERSION` 停在 V11.47。新增无头 harness **第 31 节**（3 组几何 + 接线），假绿检验 **7/7** 全 HIT |

| **V11.47** | **体检后的两项修复（先量后改）**。① `oewn.db` 的 `synset_domain` / `antonym` 缺 `(pos,off)` 索引 —— 查询层是按义项的 `(pos=? AND off=?) OR …` 链取的，`EXPLAIN` 出来是 **SCAN**（8.80 / 4.80 ms），补索引后 **0.29 / 0.29 ms**；但端到端只省 **3–8 ms（5–15%）**，因为该路由 Python 开销占大头 —— 不夸大。② 关系列表在**三个视图**（按大类/按类型/按数据源）里都 `slice(0, 30)` **静默截断**：`take` 有 927 条只显示 214 条、标题却写「(342)」→ 改成 `relationLimitOf` / `relationHiddenCount` 统一取上限并**报出剩余条数**、点「展开剩余 N 条」全量放出（真浏览器实测 223 → 463 条，正好 +240）。**先量掉的**：三支测量脚本证明**连接池上限只有 4%**（开满 8 个库 3.5 ms）、主路由 **SQL 8 ms vs Python 93 ms**，所以这两项没做。`API_VERSION` V11.45 → **V11.47**（第十五次），`/wordnet/status` 新增 `indexes` 让「索引在不在」可探。守卫 `check_oewn` 185 → **194**（新增 §1b：真库必须 SEARCH + 无索引裸表必须先红的内建自测）、无头 harness 新增**第 30 节**，假绿检验 **7/7** 全 HIT（含**在真库上 DROP INDEX** 的产物级改坏）|

### 8.3 当前最新版本：V11.80
- **这一版只修一个缺陷，但它是"只在断网时出现、而且所有测试都看不见"的那种**：
  `index.html` 头两行从 `unpkg.com` 引 Vue 与 Cytoscape，**断网 / CDN 被墙时整站白屏**。
  桌面安装版把它变成致命问题 —— 双击图标 → 白底，而 `--windowed` 打包版**没有控制台**。

  | 改前 | 改后 |
  |---|---|
  | `<script src="https://unpkg.com/vue@3/dist/vue.global.js">` | `<script src="vendor/vue.global.prod.js">` |
  | `<script src="https://unpkg.com/cytoscape@3.28.1/dist/cytoscape.min.js">` | `<script src="vendor/cytoscape.min.js">` |

  - **两个库进了仓库**：`frontend/vue_latest/vendor/`，Vue 3.5.44（prod，170,605 B）/
    Cytoscape 3.28.1（365,827 B），随附两份 MIT 全文，版本与 sha256 登记在 `MANIFEST.json`。
  - **为什么以前照不出来**：`verify_frontend_headless.js` 用 `vm` 直接 require `js/*.js`，
    根本不加载那两个 CDN 文件，cytoscape 还是桩 —— 35 节全绿与"页面能不能起来"是两件事。
  - **真断网前后对照**（Edge 无头，只放行 127.0.0.1）：改前 `data-v-app` 0 次 / dump 321 KB（白屏），
    改后 1 次 / 9.6 KB（`Vue版 V11.79` 正常渲染，实测时还没升版本号）。
  - **守卫**：`tests/check_offline_assets.py` 7 节 22 项；假绿 `_falsify_v1180.py` 9 个变异 28/28。
  - **顺带**：`measure_code_size.py` 把 `vendor/` 排除出工程量（第三方代码不算本项目行数）。

### 8.4 上一版：V11.79
- **上一版把「有没有模型」做成了四种状态，这一版把它搬到界面上** —— 没有命令行的人
  以前**根本配不了 AI**：`--ai local` 这种参数只存在于文档里，界面上只有一个
  「⚠️ 无法连接」。现在顶栏多一个 **⚙️ AI 设置**，点开是一个弹窗：

  | 区块 | 内容 |
  |---|---|
  | 当前状态 | 配置模式 + 来源（命令行/配置文件/默认）+ **实际在用**哪个后端 + 降级原因 + Key 是否已配 + 配置文件路径 |
  | 1. 运行模式 | `auto`（本地优先 → 在线 → 无 AI）/ `local` / `online` / `off`，每个都有**一句人话说明** |
  | 2. 服务商预设 | 本地 Ollama、自定义、OpenAI、DeepSeek、通义千问（兼容模式）、月之暗面、智谱 —— **只填表，不联网** |
  | 3. 本地模型 | 服务地址 + 模型名 |
  | 4. 在线服务 | Base URL + 模型名 + API Key（`type=password` / `autocomplete=off`） |
  | 动作 | **测试连接** / **保存** / **清除配置** / 重新读取 / 关闭 |
  | 测试结果 | 逐后端一行：可用 / 不可用 + 后端的 `detail` 原文（`model-missing` 会说「Ollama 在跑，但没有模型 X」） |

- **三条安全边界，而且都是静态钉住的**（运行期看不出来，只能靠静态检查）：

  | # | 边界 | 怎么钉 |
  |---|---|---|
  | 1 | **前端不直连第三方** | 全仓 **22 个出网调用点**（`fetch` / `sendBeacon` / WebSocket / XHR）的实参里**0 个绝对地址**；`ai-settings-module.js` 里 **0 处 `fetch`**，全部走 `api.js` 的 `AIConfigAPI`；前端也不许出现 `/api/chat`、`/v1/chat/completions` 这类模型路径 |
  | 2 | **Key 只在内存里过一手** | 只随「保存 / 测试」发给本机后端；存完或关窗**立刻清空**；不写 `localStorage` / `cookie`；模板里没有 `{{ aiSettings.apiKey }}`；代码里没有 `sk-…` 示例 |
  | 3 | **只显示固定掩码** | 后端只回 `key_set: true/false`（连长度都不回），前端**没有真 key 可截** —— 所以守卫直接禁掉用 `slice/substring` 处理掩码，掩码里也不许出现字母数字（那会"透露字符类别"） |

- ⚠️ **两处必须如实说明的限制**（都是后端有意为之，不是本版偷懒）：

  | 现象 | 原因 | 界面怎么处理 |
  |---|---|---|
  | **「测试连接」做不到「只测不生效」** | 后端没有独立的探活接口，只能用 `POST /api/ai/config` + `persist:false`：**不写盘，但会临时生效** | 结果区下面一行黄字「这次配置已临时生效（未写盘）」；`testApplied` 单独置位，不保存就重启回磁盘版本 |
  | **「清除配置」清不干净** | 后端拒绝空 `model`（传空串直接 400），能清的只有 Key | 确认框里逐条写明：清 Key + 模式回 `auto`；**不删**地址与模型名；想彻底不用就选「无 AI」 |

- **实现三件**：新增 `ai-settings-module.js`（318 行，只读写 `ctx.aiSettings` + 调 `AIConfigAPI`，
  **不新建 ref**）；`api.js` 加 `AIConfigAPI`（status / getConfig / saveConfig，三个 URL 全是 `/api/ai/*`）；
  模板 168 行 + 样式 393 行（顶栏按钮 + 遮罩弹窗 + 四模式卡片 + 逐后端测试行）。
- **守卫 `check_ai_settings_frontend.py`：10 节 44 项**；**假绿 `_falsify_v1179`：10 个变异 10/10 HIT**
  （每个验：退出码翻转 + 打中指定 §编号 + md5 还原）。无头回归**新增第 35 节 9 项**，
  真发请求、真看 body：`persist:false`、空字段不发（否则后端 400）、保存后 `apiKey` 清空、
  关窗清空、**全流程 0 次非 `/api/` 请求**、`localStorage` 里没有 key。
  ⚠️ 本版又踩一次「守卫假绿」：§5 第一版查的是「全文里有 `type="password"`」，而云同步面板
  也有一个密码框 —— 把 AI 那个改成明文照样绿。**判据必须落在"这一个标签"上，不能落在"全文有没有这个串"上。**
- **后端一行没动** → `API_VERSION` **停在 V11.78**、`APP_VERSION` = **V11.79**
  （V11.19 起**第三次**两套号分开，前两次是 V11.46 / V11.48 —— 这不是漏改）。
  规模 **93,706 → 95,431**（+1,725 = 前端 js **+407** / css **+393** / html **+168** / `tests` **+757**）。
  耦合面变化：hub **179 → 180** 个点，模块↔模块 **48 → 50** 个点（新增的那条是
  `ai-settings-module → checkAIStatus`：保存后要让聊天页的状态跟上真实情况）。

### 8.5 上一版：V11.78
- **这一版解决的是「有没有模型」这件事从来没被当成一个状态**。以前它散在代码各处：
  `ai_helper` 直连 `11434`、Ollama 没开就抛异常、界面上一句「⚠️ 无法连接」——
  **用户分不清这是配置错了还是真出故障，也没法主动选择「我不要模型」**。
- **新增 `web_service/ai/` 包**（门面 + 配置 + 三家后端，**不碰数据库、不碰 prompt**）：

  | 文件 | 职责 |
  |---|---|
  | `ai/config.py` | `MODES = off / local / online / auto`、`MODE_OFF`、`DEFAULT_MODE='auto'`、`load_config()`（**永不抛**，坏 JSON ⇒ 默认值 + note）、`save_config()`（`mkstemp` + `fsync` + `os.replace` 原子写，非 Windows `chmod 0600`）、`apply_cli()`（**唯一**的优先级实现） |
  | `ai/providers.py` | `OffProvider` / `LocalProvider` / `OnlineProvider` + `ProviderError`（`reason` 8 种）+ `build_chain()` / `resolve_chain()` + 真探针 |
  | `ai/__init__.py` | 门面，只做 re-export（外部一律 `from ai import …`） |

- **四态而不是三态**：`--ai off|local|online|auto`，`auto` = 本地 → 在线 → 无 AI 的降级链，
  且是**默认值** —— 双击启动、什么都不配，行为与 V11.77 一致，不会突然没模型。
- **三件必须做对的事**：

  | # | 规则 | 做错的后果 |
  |---|---|---|
  | 1 | **CLI > `ai.json` > 默认**，判别式 `None` = 没传 | 7 个新参数任意一个留了非 `None` 的 `default` → 文件里设的模型**每次重启被悄悄冲掉**（§2.11 拿真进程钉住） |
  | 2 | **key 只写不读** | `describe()` / `/api/ai/status` / `GET /api/ai/config` 只报 `key_set: true/false`，**连长度都不报**；`save_config(persist_key=False)` 是默认，只有 `POST /api/ai/config` 传 `True` |
  | 3 | **探针是真探针** | `GET {local}/api/tags`、`GET {online}/v1/models`；不是把配置回显一遍。把假服务关掉，`ready` 必须翻 `False`（§6.3） |

- **探针细节**：`PROBE_TIMEOUT = 1.5`、`PROBE_TTL = 10` 秒缓存、改配置时 `reset_probe_cache()`。
  `LocalProvider.probe` 还区分两件不同的事：**`model-missing`**（Ollama 在跑，但模型没拉）
  与 **`unreachable`**（服务根本不在）—— 修法完全不同，不能压成一句话。
- **`degraded` 只在「要的不是拿到的」时为真**：主动选 `off` **不是降级**，不报红。
  降级必须**说出来**（`degraded: true` + 人话 `degrade_reason`），不许静默切换。
- ⚠️ **loopback 必须绕系统代理**：`_session_for()` 对 `127.0.0.1 / localhost / ::1 / 0.0.0.0`
  设 `trust_env = False`。本地代理一开，探测 127.0.0.1 就报 `unreachable`，
  于是「Ollama 明明在跑」被判成没模型、整站**静默降级还没人报错**。
- **「无 AI」是一等公民，不是异常分支**：

  | 断言 | 证据 |
  |---|---|
  | `/api/search`、`/api/word/<w>` 在 `off` 与 `local` 下**逐字节相同** | §4 起两个进程 dump 后 byte-compare |
  | 模板 / 术语表 / 翻译记忆 / 词条直查**照样工作**（都不需要模型） | §7 逐层验证 |
  | 假 Ollama 的调用次数 **delta = 0** | §7 计数器 |
  | `/api/ask` 返回 **`answer: null` + `answer_available: false`（HTTP 200）** | §4 形状断言 |

  `answer` 为 `null` 与「⚠️ 失败文本」是两件事，前端据此给**不同**文案：
  「库内已检索到：关键词 … ｜ 可引用条目 N 条 ｜ 耗时 …」而不是一句报错。
- **`AI_HELPER is None`（import 失败）与 `ai.enabled == False`（没后端 / 模式 off）必须分开**：
  前者 400（服务坏了），后者 200/503 + 明确原因。以前都压成 400 + 「装 Ollama」，
  对 `--ai off` 的用户是**纯误导**。
- **`start_warmup()` 在 `off` / 仅在线模式下直接 `unavailable`** —— 没有本地模型就别起一个
  注定失败的线程（§4 用 `--warm-translate on` 断言 `warmup.state == 'unavailable'`）。
- ⚠️ **`'off'` 从此有两个互不相关的含义**：`--xxx-db off`（关掉一个库）与 `--ai off`（没有模型）。
  为让 `check_db_switch.py` 那条「除 `db_switch.py` 外不许出现 `== 'off'` 字面量」的 AST 规则
  **保持锋利**（而不是把它改松），AI 侧一律比 `MODE_OFF` / `OffProvider.name` / `REASON_OFF`。
- **新路由 2 个**：`GET /api/ai/config`（只读，key 打码）、`POST /api/ai/config`
  （**仅本机回环**，校验 `base_url` 协议 → 原子写 → `reconfigure()` → `reset_probe_cache()`）。
  **没有新库、没有新前端模块。**
- **守卫 `check_ai_modes.py` 9 节 108 项**，假绿 `_falsify_v1178` **10 个变异 10/10 HIT**
  （每个都验：退出码翻转 + **打中指定 §编号** + md5 逐字节还原）。
  ⚠️ 中途两个**自己造的假绿**：§8.3/§8.6 的纯子串扫描把**我自己写的 docstring** 也扫了进来
  （文档里合法地提到 `deepseek` / `/api/chat`）→ 改用 `ast` 收集 docstring 行、再拿 `tokenize`
  的 STRING token 过滤掉；假绿 A/J 一个 0 红（变异打在了没人测的地方）、一个打错编号 →
  补 §2.11/§2.12 两个真进程断言。
- **后端动了、前端也动了** → `API_VERSION` = `APP_VERSION` = **V11.78**（第四十四次）；
  规模 **90,701 → 93,706**（+3,005 = `web_service` **+1,742**「`ai/` 1,181 + 两个改造 561」/
  `tests` **+1,205** / 前端 js **+58**）。

### 8.6 再上一版：V11.77
- **这一版把「路径」这件事收成了一条出口** —— 13 个模块各自写过同一行：
  `root = dirname(dirname(abspath(__file__)))`（实测 **19 处**）。源码运行时它**永远是对的**，
  所以这个洞在开发期一次都不会暴露；它只在两种场合炸：**打包后**（`__file__` 在 `_internal/` 里，
  再 `dirname` 两次就跑出安装目录）和**装进 Program Files**（普通用户不可写，
  日志 / 单词本就写不进去）。
- **新增 `web_service/paths.py`（唯一实现）**，三根出口：

  | 函数 | 语义 | 可写 | 默认 |
  |---|---|---|---|
  | `resource_root()` | 程序自带的只读资源根（前端 / `rules/` / `data/`） | 否 | 源码树根 / PyInstaller `_MEIPASS` |
  | `data_root()` | 只读词库目录 | 否 | `resource_root()/data` |
  | `user_dir()` | 用户数据（配置 / 单词本 / 翻译记忆 / 日志） | **是** | Windows `%LOCALAPPDATA%\EtymologyRAG`、macOS `~/Library/Application Support/...`、Linux `$XDG_DATA_HOME/...` |
  | `log_dir()` / `user_db(name)` | 日志 / 一个可写库 | **是** | `user_dir()` 之下 |

- **V11.76 那条副作用的直接修复**：上一版把日志从「CWD 相对」改成「项目根绝对路径」，
  修对了漂移、却把它钉到了**安装目录**上 —— 装进 Program Files 就是**启动即失败**。
  现在日志落 `%LOCALAPPDATA%\EtymologyRAG\logs`，源码 / onedir / Program Files 三种部署同一个答案。
- **两个可写库迁出安装目录**：`vocab_user.db`（单词本）、`translation_tm.db`（翻译记忆）
  默认位置改到 `user_dir()`。**老位置的数据会搬一次**（只复制、不删原件；目标已存在就不覆盖）。
  实测搬完后启动日志仍报「翻译记忆 4 行 / 命中 6 次」，单词本照常可写。
- **`--feedback` 的落盘也跟着走**：`FEEDBACK_FILE` 以前是 `os.path.join('logs', ...)`，
  纯 CWD 相对 —— 从哪个目录起服务就写到哪，装进 Program Files 则每次反馈都 500。
- **顺手收掉三条 CWD 相对 + 三条死候选**：形态规则文件原来有 5 条候选路径，实测**3 条永远命中不了**
  （仓库里只有 `rules/morpheme_variant_rules.json` 一份），另两条是 CWD 相对；现在收成 2 条、
  全部从资源根出发。
- **新守卫 `check_paths.py`（8 节 40 项）**，核心是两条**能在源码模式下就红**的判据：
  ① 全工程只有 `paths.py` 能读 `__file__`（AST 查名字引用，注释/docstring 天然不算）；
  ② `user_dir()` / `log_dir()` **不在** `resource_root()` 之下 —— 这条正是「装到 Program Files
  会写不进去」的可执行形式。另外 §7 **真起一次进程**，断言日志出现在用户目录、
  而仓库 `logs/` 一个文件都没多。
- **假绿 `_falsify_v1177` 8 个变异 8/8 HIT**，每个都验三件事：退出码翻转、**打中指定 §编号**
  （不是被别的节顺手抓到）、md5 逐字节还原。为证明「这一节有独立力量」，给守卫加了
  `--only 1,6` 参数，变异时**只跑该负责的章节**。
- **后端动了、前端只改版本号** → `API_VERSION` = `APP_VERSION` = **V11.77**（第四十三次）；
  规模 **89,699 → 90,701**（+1,002 = `web_service` **+245**（`paths.py` 223 新增）/
  `tests` **+757**）。**没有新库、没有新路由、没有新前端模块。**

### 8.7 更早：V11.76
- **这一版修的是四个「不报错」的缺陷** —— 它们都是在追「`data/vocabulary.db` 为什么是 0 字节」
  这条线索上串出来的：

  | # | 缺陷 | 静默的方式 | 改法 |
  |---|---|---|---|
  | 1 | `--db` 只查「传没传」，连接是 `sqlite3.connect` 的 **create 模式** | 路径写错 → 静默造 0 字节空库 → 服务照常启动 → 第一条查询才 500 | 新增 `web_service/db_guard.py`：`connect_ro()` **只读** + `validate()` **五道闸门**（存在 / 非 0 字节 / 是 SQLite / 有 `words` 表 / 行数 > 0），不过就 `exit(2)` |
  | 2 | `--host` 默认 **`0.0.0.0`** | 装到家机 = 把**无鉴权**的 4.2 GB 词库 API 挂到局域网 | 默认 `127.0.0.1`；要对外必须**显式**传 `0.0.0.0` |
  | 3 | `--api-key` 自 V11.1 起**空转** | 传了就报 `api_key_configured=true`，其实什么也没配 | 删除该参数；`/api/ai/status` 改报 `auth_required: false` |
  | 4 | 日志目录 `'logs'`（**CWD 相对**） | 从 `web_service/` 起服务，日志写进 `web_service/logs/` | `DEFAULT_LOG_DIR` = 项目根**绝对路径**，签名默认 `None` |

- **0 字节文件是症状，不是元凶**：删掉它坑还在（谁再敲错一次就会再长一个）。
  `data/vocabulary.db`（0 字节，mtime 2026-10-19 17:42:52，`od -c` 无输出 = 连 SQLite 头都没写）
  已删；本版修的是**成因**：主库只读 + 启动校验。全仓 `find -size 0 -name '*.db'` 当时只有它一个。
- **五条失败原因必须互不相同**（守卫 §8 钉住）：只报一句「数据库不可用」等于把 5 种完全不同的修法
  （补文件 / 补数据 / 换路径 / 重建库 / 别用 create 模式）压成一句话。
- **旧路径清到只剩「注释里说明历史」**：`build_vocabulary_db_multi.py` 的 `--db-path` 改**必填**
  （**写库路径不许有默认值** —— 默认值意味着一条手滑的命令就能覆盖 4.2 GB 语料）、
  归档查询工具补 `os.path.exists` 前置 + 只读打开（它才是最可能造出空壳的那个调用）、
  `POSTGRESQL_SETUP.md` 3 处示例、`ai_usage.md` 整段重写并加「已过期」横幅（它还在教
  `--api-key sk-xxx` + `morpheme/` 路径，全是 V10.42 的）、前端两处「AI 未启用」提示改成
  Ollama 三步（不再给 `--api-key` + 旧库路径这种错命令）。
- **明确「不探活」的边界**：`/api/ai/status` 仍只报配置、不探活。半探活（探了但不判降级）
  比不探更误导，留给 Provider 抽象那一版一起做。
- **后端动了（状态字段 + 启动行为）、前端只改文案与版本号** →
  `API_VERSION` = `APP_VERSION` = **V11.76**（第四十二次）；
  规模 **88,953 → 89,699**（+746 = `web_service` **+176**（`db_guard.py` 175 新增）/
  `tests` **+564** / `data_processing` +5 / 前端 js +1）。
  新守卫 `check_startup_guards` **9 节 33 项**，假绿 `_falsify_v1176` **7 个变异 7/7 HIT**。

## 9. 技术栈

### 后端
- **语言**：Python 3 / **Web 框架**：Flask
- **数据库**：SQLite（主库约 **4.5 GB** = 4,533,858,304 B）+ **十个**独立小库
  （`vocab_user` 用户数据 / `word_family` 79.3 MB / `collocations` 6.4 MB / `ecdict` 71.4 MB /
  `polarity` 1.8 MB / `wordfreq` 9.6 MB / `oewn` 41.5 MB / `cmudict` 5.2 MB /
  `degree_scale` 84 KB（V11.73），
  全部不与主库 JOIN、都可独立重建）
- **AI 模型**：**本地 Ollama `qwen2.5`**（V11.1 起；无需 API Key，隐私本地化）
- **索引**：统一索引 + 倒排索引 + 位图索引 + 分类槽索引 + 词族词干反查 + 语料词频

### 前端
- **框架**：Vue 3（**CDN 方式，无构建步骤**）
- **图谱**：Cytoscape.js + fcose 布局
- **样式**：原生 CSS（5,379 行）
- **语音**：Web Speech API + speechSynthesis　|　**音效**：Web Audio API（摩斯码 + 电流声）

### 设计原则
- 十一个原始语料源保持独立、不合并（主库由其中五源构建，另六个补词典级 / 频率级 / 义项级 / 读音级信息），统一检索层做整合（V11.0 架构）
- 数据质量 > 模型能力；AI 只组织语言，不产生事实
- 前端模块化，职责清晰；每版都可运行

---

## 10. 验证体系

| 测试 | 内容 |
|---|---|
| `tests/verify_frontend_headless.js` | **前端无头运行时验证（29 节）**：VM 里加载全部 **22** 个 JS 文件（**21** 个模块 + `app.js`）+ DOM 桩，真实执行 `setup()`，抓整站白屏类问题；并验曲线 / 测验 / 报告 / 词族（含**词根词缀降级态**）/ 翻译失败态 / 图谱导出 / AI 建议 / 每日计划 / 收藏并入单词本 / 词表导入导出 / 本地存储形态 / 例句挖空的真实产出（暴露 **472 个名字 / 149 项关键接口**）。加载顺序**不再手抄**，而是从 `index.html` 解析，并检查 `js/` 下有无「没被加载的孤儿文件」（V11.29）；**V11.31 起新增第 20 节**：图谱样式表合法性（属性名 + 伪类白名单 —— cytoscape 会把非法选择器**静默降级**，只有这一节能抓住）；**V11.33 起新增第 21 节**：反义无效条目的隐藏与告知（含反向约束：同样的目标改成正常子类必须全部可见）；**V11.34 起新增第 22 节**：释义按条目分组（多义/同形异义）—— 3 条目 → 3 组带序号、默认 2 组 × 2 条、展开/收起、**核心回归：前 5 条不许全来自第一个条目**、无 `entries` 时的兜底、展开后按原始下标补翻；**V11.35 起新增第 23 节**：义项级语域/主题标签 —— 标签挂在 `def.index` 而不是整词（0 条俚语 / 1 条空 / 第 9 条法律）、多语域顺序原样透传、汇总条计数、`topics_hidden` 与 total/shown 一致、只有隐藏标签时汇总条仍在、缺字段与坏形态兜底、`tagMismatch` 报警、数字与字符串下标都能取；**V11.36 起新增第 24 节**：搭配网络 —— 两组不混排、保序（后端按次数，前端不许按 PMI 重排）、`pairs_total - shown` 报数、`db-missing` 与 `no-data` 分开、请求失败写 `collocError`、**防串台**（上一个词的搭配不许挂到新词上）、坏形态兜底、次数分档；**V11.37 起新增第 25 节**：ECDICT 补充信息 —— 音标与体系说明分两块（不许并成 IPA）、查变形词要说出「go 的过去式」、屈折表保序、三种空状态分开、只有屈折也要显示、排名文案带 `#`、原始串音标要标出来、难度字段各走各的、防串台、坏响应兜底；**V11.38 起新增第 26 节**：搭配词极性与语义韵 —— 正分与档位、负分与档位、**不可用时绝不给 `0.000`（反向约束）**、四种「未计入」原因文案互不相同且 `low-share` 必须带次数、证据量取自响应（前端不自己算）、主导词 chips、六档极性 CSS 齐全、只在有值时才给数字、tooltip 三种情况、坏响应兜底；**V11.39 起新增第 27 节**：当代词频与两套信号 —— 排序说明取自接口（前端不存映射表）、覆盖率如实报数、zipf 徽标与档位、**查不到与 0 都不渲染数字（反向约束）**、Brown 0 次不渲染、缺库说「未构建」、`signals` 缺失/为字符串时兜底；**V11.40 起新增第 28 节**：词网义项 —— 列表 key 用 `sense_key`、词性中文与卫星标记取接口、`head` 组文案、**反义缺义项号不许编数字（反向约束）**、截断报数、三种空状态分开、`hasContent` 判据、字符串/非数组兜底、模板整句锚点、**前端 0 处硬编码**；**V11.41 起新增第 29 节**：美式读音 —— 首读音取接口、多读音只留 `variant>0`、**缺 `variant` 时不许把首读音重复当成另一种读法（反向约束）**、`hasContent` 判据、四种空状态分开、字符串/非数组兜底、模板锚点「与英式并列不合并」、**前端代码里 0 个 IPA 字符 / 0 个 ARPAbet token**、体系名由 `scheme_short` 下发 |
| `tests/check_ctx_contract.py` | **ctx 契约检查（回归第 7 项，V11.29）**：把 **48 个**「模块↔模块」依赖点冻结成 `tests/ctx_peer_contract.json`，提供方改名/删导出、或依赖面悄悄扩大都要变红；并要求「悬空读」为空（防同名局部变量遮蔽）。分析与 `measure_ctx_surface.py` **共用同一份实现** |
| `tests/measure_ctx_surface.py` | **ctx 表面测量（V11.29）**：量出耦合的真实形状 —— 读 app.js 核心 ref 的 **176 个点 / 19 个模块** vs 模块↔模块 **49 个点 / 8 个模块**；`--freeze` 重建契约快照 |
| `tests/_falsify_v1126.py` | **假绿检验（V11.26 的 6 项）**：把每处修复逐个改坏，确认断言**真的会红**，再按 md5 还原 |
| `tests/_falsify_v1127.py` | **假绿检验（V11.27 的 8 项）**：缩写切句 / 整词边界 / 零题失败态 / Cloze 文件头 / 导入守卫 / 两层空导出 / 露骨内容过滤 |
| `tests/_falsify_v1128.py` | **假绿检验（V11.28 的 7 项）**：撤判定 / 上限放到无穷 / 清空词缀表 / **反向约束（真词根 `sum` 误当词缀要变红）** / 撤 `roots_ignored` / 前端不接判定 / 换词不清状态 |
| `tests/measure_cloze_coverage.js` | 例句挖空的**可用率测量**（真库 + 真模块，固定窗口可复现）：raw vs 先切句再筛，以及后补四条过滤的取舍代价 |
| `tests/measure_family_quality.py` | 词族质量测量：写死 40 个词，产出「可疑词干占比」，前后对照可复现（V11.28） |
| `tests/measure_relation_gap.py` | **词汇关系扩展的「数据可行性」测量（只读，8 节）**：主库关系分布 / WordNet 源全量扫描 / **解析导入脚本自己的字段表**得出「提取 17 − 映射 6 = 丢 11」（铁律 12）/ kaikki 行序等距抽样 + 全文件标签普查 / Brown 语料规模 / 反义纯度 / 多义度 / 字段填充率。**`docs/RELATION_ROADMAP.md` 里每个数字都由它一条命令产出**；另含「与主库逐行对账」，用来识别**假缺口** |
| `tests/measure_family_prefix_gap.py` | **前缀缺口测量（V11.30）**：`--mode strip`（已被否掉的宽口径）/ `--mode chain`（采用）两种口径的对照；打印每个前缀的样例用于逐前缀复核；算出「去重后预计真实新增」，与 `--build` 的实测增量对账 |
| `tests/_falsify_v1130.py` | **假绿检验（V11.30 的 7 项）**：撤「语料承认」判据 / 撤正字法对齐 / **反向约束（撤「词根不许是前缀形体」守卫）** / 下限放到 0 / **反向约束（撤规模上限与词缀表）** / 不再并入索引词根 / 加回噪音前缀 |
| `tests/_falsify_v1131.py` | **假绿检验（V11.31 的 6 项）**：`node.hovering` 改回 `node:hover` / 把 `tooltip` 属性放回去 / **反向约束（撤掉样式表捕获 —— 守卫不许空转还判绿）** / **反向约束（给属性白名单放水）** / **反向约束（给伪类白名单放水）** / CDN 版本与白名单不一致 |
| `tests/extract_cy_style_whitelist.py` | **cytoscape 样式白名单提取（V11.31）**：从同一版本的 bundle 里正则提取属性名（152）+ 箭头属性（16，是循环拼出来的名字，静态抓不到）+ 别名（8）+ 伪类（29），供第 20 节使用 —— 白名单**不许手抄**，升级 CDN 时重跑它 |
| `tests/check_wordnet_backfill.py` | **增量回填的小库守卫（V11.32，17 项）**：用**真库的 DDL**（`SELECT sql FROM sqlite_master`）建临时库，塞 kaikki 的 `meronym` + 5 条合成记录（覆盖 11 个字段 + 一个 `related_words` 对照），验合并保 id / `sources==["kaikki","wordnet"]` / refs 追加 pos / 第二条 category 行的分类与 `extra` / 新行来源 / 全局不变量 / **幂等**。**先在 100 MB 的临时库上证明逻辑对，才敢碰 4.26 GB 真库** |
| `tests/check_wordnet_field_map.py` | **WordNet 字段映射守卫（V11.32，5 节）**：① 权威表自洽 ② 三个消费方**不许再自带清单字面量** ③ **读源的 key，要求都在映射里**（行等距抽 1,000 条真实记录）④ 11 个新类型真有行且行行有 category ⑤ **前端三张表覆盖库里全部 `relation_type`**（从源码解析，不手抄）。§3/§4/§5 带**内建自检**（把判据放水必须变红） |
| `tests/_falsify_v1132.py` | **假绿检验（V11.32 的 9 项）**：删 `holonyms` 映射 / 改旧映射 / 删分类槽 / 删 `verb_groups` / 重新抄一份 `RELATION_FIELDS` / 删前端的 `meronym` 名字 / 删前端颜色 / **反向约束（§4 判据放水）** / **反向约束（§5 判据放水）** |
| `tests/measure_antonym_quality.py` | **反义纯度测量（V11.33，只读 8 节）**：总量与镜像行 / 结构非法 / **否定词缀四桶**（两侧皆词条 vs 带前缀侧非词条）/ 语义三分可判定性 / 义项拍平 / 与 derivation 重叠 / 前端消费层 / 五类汇总。**它 import 权威模块，不另写一套规则** —— 所以这里报的分布就是回填会写进库的那五类 |
| `tests/check_antonym_backfill.py` | **反义回填的小库守卫（V11.33，9 组）**：用**真库 DDL** 建临时库，塞 8 组对照（含一条两来源行），验五种 kind 判对 / 多词词条**不许**被判无效（反向约束）/ `extra` 合并后 `pos` 不丢 / 两来源行判定一致 / 行数前后一样 / 非反义行一个字没动 / **幂等** / `diff_snapshot` 真能抓到误改（反向约束）/ 覆盖率 |
| `tests/check_antonym_taxonomy.py` | **反义分类守卫（V11.33，5 节）**：① 权威自洽（含前缀长度降序、`ant` 优先于 `an`）② 覆盖与取值合法（老值 `antonym`/`antonyms` 必须已消失）③ **规则↔库逐行重算必须 0 不一致** ④ `extra` 证据齐全、wordnet 的 `pos` 一条不丢 ⑤ **前端隐藏名单 == 库里取值 == 权威常量**（解析 `constants.js` 与 `app.js` 源码，不手抄）。§3/§5 各带**内建自测**（把比对放水必须变红） |
| `tests/measure_polysemy_gap.py` | **多义拆分测量（V11.34，只读 7 节，全量一遍过）**：条目结构（`words` 一行 = 词+词性+词源组）/ 拍平后义项数分布 / **截断缺陷**（前 5 条是否全来自同一条目）/ 词性字符串词表（31 种）/ **同源同词性多行能不能靠词源区分**（35.14%）/ `sources` 覆盖缺陷 / 典型词实况。2,380,743 行流式扫描，只留聚合量（上一版把 136 万词条读进 `set` 被 OOM 杀过） |
| `tests/check_polysemy_split.py` | **释义分组后端守卫（V11.34，45 项断言，7 节）**：调用**真函数** `query_word_metadata()`，喂**真库 DDL** 建的小库：条目数与顺序 / **归属分区不变量**（+ 独立复算 + 内建自测）/ 词性归一（`adjective`→`adj`、未知值不猜）/ 去重口径与旧实现逐项一致（键序不同算同一条、只差 `tags` **不算**）/ 空条目与字符串释义 / **真库实况**（`bank`/`set`/`run` 第一个条目都超 5 条）/ **前端源码契约**（12 项 token + 老写法 `slice(0, 5)` 必须消失） |
| `tests/_falsify_v1134.py` | **假绿检验（V11.34 的 10 项）**：删 `adjective` 别名 / 标签不查表 / 归属不全局认领 / 判等键只比 `pos+text` / `pos_list` 不归一 / 展开全部失效 / 隐藏组数恒 0 / 关掉兜底分支 / 建组不看 `def_indices` / **反向约束（分区检查放水）** |
| `tests/measure_register_gap.py` | **语域/主题测量（V11.35，只读 9 节，3.3 GB 源全量一遍过）**：源侧总览（1,492,836 行 / 1,787,236 义项）/ 标签词表（`tags` 627 种、`topics` 721 种、`raw_tags` 5,880 种，逐标签频次）/ **三个分母的语域覆盖**（义项级 9.76% / 条目级 9.75% / 词级 132,333）+ **全部义项 vs 部分义项**（80.07% / 19.93%）/ topics 现状与 Top-80 累计覆盖（90.23%）+ **层级证据**（频次单调递减）/ 与主库对账（`line_num` 重复 0）/ 同文本撞不同语域（278 条）/ **WordNet 主题域按词集折叠**（836 名 → 458 词集）/ 真实样例 / 观察名单。**收敛表 import 自 `web_service/register_taxonomy.py`，脚本里没有第二份表** |
| `tests/check_sense_tags.py` | **义项标签守卫（V11.35，104 项断言，7 节）**：① 收敛表自洽（14 code 唯一、表外一律 `None`、态度标签不许混入、`primary_topic` 方向）② 表结构（DDL 从真库读）③ **全库不变量**（`kind` 只有两种、`tag` 全在表内、`def_index` 不越界、topic `rank` 从 0 连续且 `rank=0` 唯一、**「部分义项带语域」的行 29,012 行**）+ **内建自测**（造两个内存库，证明判据不是空转）④ 真实词（`bank` 第 5 条是俚语、第 1 条不是）⑤ **API 端到端**（键是数字串、字段形状、`topics_hidden == total - shown`、**按释义文本与库对账**）⑥ 缺表降级（`available:false`，释义不受影响）⑦ 前端契约（按 `def.index` 取、`topics_hidden` 进模板、模块里不许有中文标签、`app.js` 必须 `...senseTagModule`） |
| `tests/measure_collocation_gap.py` | **搭配可行性测量（V11.36，只读 6 节，500 个语料文件全量两遍）**：语料格式与旧分词器的偏差（**472 种原始标签 → 80 种基础词性**；旧实现多出 775 种 / 772,939 次「小写词」）/ 词表交集（主库 97.1% 词形在语料里没有）/ 门槛与覆盖（实词 70.7% vs 实词+介词 94.2%）/ PMI 噪声实况 / 与 `word_freq` 逐词对账 / 真实样例（**排序口径与接口一致**：次数优先） |
| `tests/check_collocations.py` | **搭配库守卫（V11.36，130 项断言，6 节）**：① 词性权威自洽（实词与介词不重叠、标签归一、表外返回 `None`、语料 500 个文件）② 表结构（DDL 从真库读、`meta` 门槛齐全且与实表对账）③ **全库不变量**（无标签串泄漏、词形门槛、词性范围、**独立复算 PMI**、共现次数 ≤ `min(两端频次)×2W`、单侧和 ≤ 词频×2W）+ **内建自测**（两个内存库证明判据不是空转）④ 真实词正反两面（`take` 右侧必须有 place/care/advantage，`bank` 左侧必须有 export-import）⑤ **API 端到端**（真走 Flask 路由：分组与 `pos` 对得上、`pos_label` 非空、`limit` 只改显示、缺库降级 `db-missing`、大小写）⑥ 前端契约（模板引用、不存阈值/中文表、`app.js` 展开、脚本顺序） |
| `tests/check_ecdict.py` | **ECDICT 补充库守卫（V11.37，232 项断言，6 节）**：① 表结构（DDL 从真库读、`meta` 11 键、`form` 上有索引、**禁止出现 `count`/`freq` 列名**、主库里不许出现 ECDICT 的表）② **全库不变量**（行数与 `meta` 对账、词形全小写、**元数据码 `0`/`1` 与复合码 `pd`/`s3d` 不许入库**、排名落在 1..50000、音标首尾无残留包裹但**前导单引号必须保留**、`meta.phonetic_raw` 与库里重算一致、`dangling` 与独立 SQL 复算一致）③ **真英语事实当判据**（go→went/gone/going/goes、child→children、good→better/best、mouse→mice、cut 三形同形），并断言错答案（goed/childs/gooder）**绝不出现** ④ 反向约束 + **判据自检**（两个内存库：干净库不许被误报、塞 `pd` 必须被抓） ⑤ API 端到端（真走 Flask 路由：反查 went→go、`inflection-only` 单独成态、大小写、缺库降级、原始串音标） ⑥ 前端契约（脚本顺序、4 个 ref、**前端不许存任何中文标签表或标签码**、三种空状态分支、排名文案带 # ）|
| `tests/_falsify_v1137.py` | **假绿检验（V11.37 的 16 项）**：删 `f` 类型 / 删 `cet4` 标签 / 屈折标签不返回 / 原始串判据恒假 / 音标体系说明空串 / 缺库报 `available=true` / 缺库 `infl` 给 `None` / `meta.phonetic_raw` 改假数（数据侧）/ 不展开模块 / 不调 `loadEcdict` / 前端私存中文表 / 排名不加 # / 模板不显示体系说明 / **反向约束（`bad_kinds` 放水成恒空）** / **数据侧（插复合码 `pd` + 排名越界）** / **数据侧（删 dangling 边）**。**16/16 全 HIT** |
| `tests/measure_external_coverage.py` | **外部数据源对账（V11.37，只读）**：ECDICT 对主库各口径的覆盖率（全量 / 纯字母 / 前 2 万·5 万·10 万词）、字段非空率、屈折 `exchange` 去重后边数（**§5 复用 `build_ecdict.edges_from_exchange()`，自己不再另写一份**）、**口径订正**（141 万词形里 31.18% 连纯字母都不是） |
| `tests/measure_oewn_coverage.py` | **OEWN 2025 对账（V11.37，只读）**：107,519 synset / 指针 / 义项级反义 / 例句 / 领域指针 / 屈折例外，以及**与 SentiWordNet 的对齐实测**（按 offset 只中 0.005%，按「词+义项序号」中 80.48%） |
| `tests/measure_wordfreq_coverage.py` | **wordfreq 对账（V11.37，只读）**：英语词表 321,180、Zipf 与排名的对照、对主库各口径覆盖率 |
| `tests/measure_polarity_coverage.py` | **情感极性覆盖率对账（V11.37，只读）**：VADER vs SentiWordNet 对搭配词的覆盖（**11.28% vs 69.37%**）、能算出语义韵的 target 占比（两典并集 95.07%）。⚠️ **这三个数都是「有条目就算覆盖」的口径，V11.38 实测虚高** —— 真正能给出褒贬的是 **29.84% / 33.66% / 67.22%**，订正块见 `docs/EXTERNAL_DATA_SOURCES.md` §3.2。脚本本身**没改**（保留旧口径作对照），但**新代码不许再引用这三个数** |
| `tests/check_polarity.py` | **极性 / 语义韵守卫（V11.38，170 项断言，6 节）**：① 表结构（DDL 从真库读、`meta` 20 键、许可、`source_sha256`、`share_min==0.25`、**主库里不许出现 polarity 表**）② **全库不变量**（行数与 `meta` 对账、两表互斥且并集完整 = 82,810、词形全小写、无下划线/数字、`polarity ∈ [-1,1]`、`0 < n_polar ≤ n_senses`、`share` 可复算、`synsets`/`objective_synsets`/`bad_lines` 三个源侧数字）③ **真英语事实当判据**（`good` 与 `bad` 的差 >1.0、`kill` 不许被稀释成 0、`people` 与 `the` 的 reason 必须不同）④ 反向约束 + **判据自检**（干净库不许误报、塞四类坏行必须全抓）⑤ **API 端到端**（真走 Flask 路由：`prosody` 字段形状、`all_content` 不许下发、**独立复算由守卫自己查库自己算**、证据不足必须 `unusable`、12 次必须 `usable`、缺库降级）⑥ 前端契约（11 个名字各在模块 return 出现一次、中文档位文案单点定义、「不是这个词自己的褒贬」必须在模板里、介词组不许标极性、CSS 8 个类） |
| `tests/_falsify_v1138.py` | **假绿检验（V11.38 的 13 项）**：门槛放水成恒真 / 不查 `objective_word` / 缺库报 `available=true` / **语义韵分母换成总次数** / 门槛不看次数 / 前端不可用给 `0.000` / 四种原因同一句话 / 模板删掉「不是这个词自己的褒贬」/ **反向约束（`bad_polarity_rows` 放水成恒空）** / **数据侧（`meta.share_min` 改 0）** / **数据侧（塞四类坏行）** / **数据侧（同词进两表）** / **数据侧（把 `kill` 极性改成 0.004）**。**13/13 全 HIT** |
| `tests/check_wordfreq.py` | **当代词频守卫（V11.39，140 项断言，6 节）**：① 表结构（DDL 从真库读、`meta` 21 键、许可、**主库不许出现 `word_zipf` 表**、**`word_freq` 不许加 `zipf` 列**）② 全库不变量（行数与 `meta.kept` 对账、词形必须 `^[a-z]+$`、`0 < zipf ≤ 8`、档位与 `meta.band_edges` **独立复算**一致、档位计数之和 = 行数、`list_total = kept + dropped_union`、**丢弃分类相加必须大于并集**）③ 真英语事实（`the` = 7.73 且全库第一、`internet`/`smartphone` 必须在库、`e-mail`/`well-known`/`it's` 必须不在库、第 1,000 名 zipf ≈ 5.01）④ 判据自检（干净库 0 误报、5 类坏行 + 阈值放水全抓）⑤ API 端到端（`ranking=zipf+brown`、成员按 zipf 降序、`signals` 覆盖率不越界、**守卫自己查库复算**、缺库降级）⑥ 前端契约（8 个名字、**不许出现档位中文**、模板必须写「不等于」与「只用来排序，不相加」、CSS 6 个类） |
| `tests/measure_zipf_ranking.py` | **词族排序改动前后对照（V11.39，只读）**：同一批词干、同一份代码，只切换词频库在不在；输出 top1/top5 变化率与覆盖率，并给 10 组前后对照（`--stems` / `--limit` / `--examples` 可调） |
| `tests/_falsify_v1139.py` | **假绿检验（V11.39 的 12 项）**：排序键漏掉 zipf / 查不到给 `0.0` / 档位忽略阈值 / 排序说明硬写 / 缺库报 `available=true` / 前端写死档位中文 / 模板删「只用来排序，不相加」/ **反向约束（`bad_rows` 放水成恒空）** / **数据侧（塞 `zipf=0` 行）** / **数据侧（混进大写与 `e-mail`）** / **数据侧（`meta.kept` 与行数不符）** / **数据侧（档位与阈值不一致）**。**12/12 全 HIT** |
| `tests/check_oewn.py` | **词网义项守卫（V11.40，185 项断言，6 节）**：① 表结构（DDL 从真库读、**表集合恰好 7 张**、`meta` 27 键、许可含 CC BY 4.0、`id_note` 必须写明 offset 不是 ID、`domain_kinds` 的 key 必须是 `topic`/`region`/`usage`、`pos_map` 覆盖 n/v/a/s/r 且**不许含中文**、六项计数与真行数对账、`sense_align_fail==0`；**反向：主库不许出现 oewn 表、`word_freq` 不许加义项列**）② **全库不变量（独立 SQL 复算，不复用构建脚本的函数）** —— `(pos,off)` 唯一、word **无下划线 / 无括号后缀 / 全小写**、`sense.ss_type == synset.ss_type`（同一套字母）、`ss_type='s'` 必须在 `pos='a'`、rank 0..n-1 连续、**n/v/r 义项序号 1..n 连续**（形容词 459 组跳号只报数）、重复序号必须靠 `lex_id` 区分、反义两端都存在、例句/领域挂得到 synset、**对主库覆盖率 ≥8%**（归一化失效会掉到 5.06%）③ **外部英语事实**（`buy` 6 义项、名词义项**没有反义**、动词义项 1 反义**只有 sell** 且 `sense_no==1`、`cosy` **3 个 `sense_no=1`**、`the` **不在库**）④ 判据自检（干净库 0 误报、6 类坏行全抓）⑤ API 端到端（**每个义项不许有多余字段、不许有 `off`/`offset`、必须都有 `sense_key`**、守卫自己 sqlite3 复算义项数、`limit` 只改显示、缺库降级）⑥ 前端契约（19 个名字、**不许出现词性/领域中文与库规模**、不许把 offset 当字段用、模板整句锚点、CSS 10 个类） |
| `tests/_falsify_v1140.py` | **假绿检验（V11.40 的 12 项）**：反义拍平成词级 / 把 offset 下发 / 查询层不做下划线归一 / 缺库报 `available=true` / 模板删掉「不做对齐」整句 / 前端写死词性中文 / 列表 key 改用 offset 思路 / **反向约束（`bad_rows` 放水成恒空）** / **数据侧（lemma 没归一化）** / **数据侧（`sense.ss_type` 写成数字）** / **数据侧（`domain_kinds` 的 key 写成 `;c`）** / **数据侧（删掉 `cosy` 的一个卫星义项）**。**12/12 全 HIT** |
| `data_processing/build_oewn.py --help` | **词网义项库构建（V11.40，默认干跑）**：读 OEWN 2025 的 `data.*` + `index.*` + `index.sense`，做 lemma 归一（去括号后缀 → 下划线换空格 → 小写）与 sense_key 四种转义还原，**按空白分词解析 WNDB**；写 `data/oewn.db`（先 `.tmp` 再 `os.replace`） |
| `tests/check_cmudict.py` | **美式读音守卫（V11.41，171 项断言，6 节）**：① 表结构（表集合恰好 `{pron, meta}`、`pron` 四列 `WITHOUT ROWID`、PK `(word,variant)`、`meta` 22 键、许可含 BSD、`source_size == 3618488`、六项计数对账、音素 69 = 15 元音×3 + 24 辅音、`dropped_bad_rows==0`、`inline_comment_lines==22`、规模下界；**反向：主库不许有 `pron` 表、`ecdict.db` 不许有 `pron`/`arpabet`、`cmudict.db` 不许有 `entries` 表**）② **全库不变量（独立 SQL + 独立正则）** —— 主键唯一、全小写 / 无空格 / 字符集 `[a-z'.\-]`（**允许撇号开头**：`'bout` 是真实条目）、变体编号 0..n-1 连续、`phones` == 空格数+1、元音必须带重音位而辅音不许、**注释词 0 处**、**无元音读音正好是那 8 个成音节辅音**（`fs/hm/hmm/hmmm/mm/sh/shh/ths`，多一个才算错）、`dual_primary`/`no_stress` 用**独立 Python 循环复算**（不能用 SQL `REPLACE(arpabet,' 1','')` —— token 是 `IH1`，前面没空格，那写法恒 0）③ **外部英语事实**（11 个词 IPA 逐个钉死、`strength` 必须是 `/ˈstɹɛŋkθ/`（源里带插入音 k，不是我们加的）、`read` 2 套 / `the` 3 套 / `either` 2 套都在、弯引号 `don’t` 与首尾空白+大写都能查到、错词 `found=False`、**与 ECDICT 同词音标必须是不同的串**（两套记法））④ 判据自检（6 类坏行全抓 + **聚合断言 `caught == 6`** 防判据空转、`ipa_of` 遇未知音素/空读音都必须抛 `ValueError`）⑤ API 端到端（读音数由守卫自己 `sqlite3` 复算、**每个 `readings` 元素只许有 `{variant, ipa}`**（判据落在元素上，整段 JSON 扫大写会误伤 `stats.arpabet_tokens` 与 `stress_note` 里的 `AH0/ER0` 举例）、IPA 不许有大写、必须带斜杠、缺库降级 `db-missing`）⑥ 前端契约（14 个名字、**`strip_js_comments()` 剥注释后再查 0 个 IPA 字符 / 0 个 ARPAbet token** + 反向约束防「剥空串恒绿」、不许写死 126052/135166、模板 7 处锚点、CSS 5 个类） |
| `tests/measure_cmudict_coverage.py` | **CMUdict 覆盖率四层对账（V11.41，只读）**：① 源自身（135,166 条 / 126,052 词形 / 9,114 变体 / 22 注释行 / 69 音素 / 68 音节首）② 对主库（命中 95,597 = **6.77%**；主库有音标词形 6.99%）③ 与 ECDICT（重合只 **23.13%** → **谁也不是谁的超集**；新增 45,599；**真缺口 39,609**；可英式/美式并排 37,488）④ **按常用度分层**（前 1 万 99.89%、前 2 万 98.82%、到前 5 万 CMUdict 73.73% 反而低于 ECDICT 91.38% —— 后者收屈折与派生形）。**四个归一化方案也在这里比**：原样 6.77% > 去结尾点 6.76% > 连字符→空格 6.75% > 再去撇号 6.75% |
| `tests/_falsify_v1141.py` | **假绿检验（V11.41 的 12 项）**：不找音节首 / 弱读不降级 / 缺库报 `available=true` / 未知音素静默跳过 / 不处理弯引号 / `slice(1)` 代替 `variant>0` 过滤 / 模板用 `usPronCount` 代替 `usPronOthers.length` / **反向约束（`strip_js_comments` 放水成 `return ''`）** / **数据侧（音素拼上 ` FRENCH` 注释残留）** / **数据侧（变体编号 0→5 跳号）** / **数据侧（`phones` 改 99）** / **数据侧（`meta.dual_primary` 改 999）**。**12/12 全 HIT** |
| `data_processing/build_cmudict.py --help` | **美式读音库构建（V11.41，默认干跑）**：读 `data/sources/cmudict.dict`，剥行内 `#` 注释 → 剥 `(n)` 变体后缀 → 按空白分词，音素必须落在 69 个 ARPAbet token 里；写 `data/cmudict.db`（先 `.tmp` 再 `os.replace`）。**坏行与重复都报数、一条都不静默丢** |
| `tests/measure_code_size.py` | **代码规模口径（V11.36 起）**：文档里「约 5.23 万行」「22 个前端文件」这类数字由它一条命令复现（`.py` 五个目录 / `.js`·`.css`·`.html` 递归 `frontend/`，排除 `archive/`·`data/`·`venv_rag/`）。**规模数字只许这样来**，不许「上次的数 + 增量」 |
| `web_service/brown_corpus.py`（自检） | **语料读取自检（V11.36，6 组）**：标注语料识别 / 纯文本分支保持旧语义 / 标签归一（`fw-`·`a+b`·`-tl`·`-hl`·`-nc`·`$`·`*`）/ 标点判定 / **词形门槛**（`$1,000` 不是词）/ 文件筛选（`CONTENTS` 不算语料） |
| `tests/_falsify_v1135.py` | **假绿检验（V11.35 的 10 项）**：删 `slang` / `registers_of_raw` 不排序 / `primary_topic` 反向 / 删 `chemistry` / 所有标签挂到 index 0 / `topics_hidden` 恒 0 / 缺表返回 `True` / 前端只取 index 0 / 前端 `topics_hidden` 写死 0 / **反向约束（把「部分义项带标签」的判据放水成恒不成立）** |
| `tests/_falsify_v1133.py` | **假绿检验（V11.33 的 10 项）**：生造形判据失效 / 撤掉多词判据 / 前缀表改回短优先 / 可分级判据放水 / 改子类常量 / 清空前端隐藏名单 / 去掉 `if (it.hidden) continue` / 不打 `hidden` 标记 / **反向约束（§3 重算比对放水）** / **反向约束（§5 名单比对放水）** |
| `tests/test_translate_contract.py` | 翻译接口契约（14 项）：失败绝不能把英文原文当译文返回 |
| `tests/test_word_family.py` | 词族回归（**101 项**）：排序 + **词根/词缀判定** + **拉丁前缀归一** + 端到端断言 + 反向约束 |
| `tests/test_vocab_sync.py` | 单词本同步后端回归（16 项） |
| `tests/test_console_safety.py` | 输出编码回归（6 项） |
| `tests/smoke_service_startup.py` | 真启动一次服务再校验（约 10 秒） |

**为什么要「假绿检验」**：测试通过本身**不构成证据** ——
V11.17 / V11.22 都出现过「把被测代码改坏了、测试却还是绿的」。
所以每处修复都要先证明**断言真的会红**。
（V11.27 起这项检验脚本化：`tests/_falsify_v1126.py` 6 项 + `_falsify_v1127.py` 8 项
+ `_falsify_v1128.py` 7 项 + `_falsify_v1130.py` 7 项 + `_falsify_v1131.py` 6 项 + `_falsify_v1132.py` 9 项
+ `_falsify_v1133.py` 10 项 + `_falsify_v1134.py` 10 项 + `_falsify_v1135.py` 10 项
+ `_falsify_v1136.py` 15 项 + `_falsify_v1137.py` 16 项 + `_falsify_v1138.py` 13 项
+ `_falsify_v1139.py` 12 项 + `_falsify_v1140.py` 12 项 + `_falsify_v1141.py` 12 项，
每项都是「改坏 → 断言必须红 → 按 md5 逐字还原」。
V11.38 又补了一条：**「独立复算」不许调用被测函数** —— D 项最初就是用 `compute_prosody` 再算一遍，
分母改坏了两边一起变、永远相等，等于**拿它自证**；改成守卫自己 `sqlite3` 查库自己算才抓住。
V11.28 的反向约束项值得单看：**把真词根 `sum` 误当词缀**，那条「不许进词缀表」的断言必须变红 ——
否则「不许误伤真词根」这句话就只是句口号。
V11.29 又补了一条更基础的教训：**断言写对了还不够，得先确认它覆盖了你想覆盖的那条路径** ——
`switchTab` 被改名后整轮回归照样全绿（消费方是 `if (ctx.switchTab)` 守卫调用，静默失效），
因为那 124 项契约只钉「模板引用的名字」。现在这 4 个跨模块名已进契约，并另加漂移检查。）

**为什么要有无头验证**：机验能验「跑不跑得通」，**验不了「结果好不好用」**。
V11.17 的词族功能当时 11 节无头回归全绿、28 项测试全过，
但 `port` 的词族前几名是 `aport / porta / porty`（冷僻词），真正该学的 `transport` 掉到第 122 名 ——
**肉眼 5 秒就能发现，测试全没抓到**。所以交付前一定要看一眼真实输出，别只看退出码。

> V11.27 是这条规则的又一次复现：19 节无头回归 + 11 条过滤断言**全绿**时，
> 把真实导出的挖空卡打开读了一遍，又抓到四类单测没想到的句子
> （方括号补字 `[They]` / 引号被截断 / 诗句换行 ` / ` / 露骨内容）——
> 全部补成过滤规则，代价是可用率少 0.5pp（`tests/measure_cloze_coverage.js` 里可复现）。
> 另一个方向同样要记：**写进代码/文档的统计必须能重跑** ——
> V11.27 第一版注释里的两个覆盖率数字谁也算不出来，已改成脚本实测值。
>
> V11.28 则说明**「已绿」还可能绿得没什么意义**：词族那 49 项回归一直全绿，
> 可没有一项检查过「词根本身对不对」—— 28% 的词词族是错的，测试全没抓到。
> 所以 V11.28 除了补 30 项断言，还补了一条**反向约束**（真词根不许被误判为词缀），
> 并把它做成假绿检验项：**只证明"该红的会红"还不够，还要证明"不该红的不会红"。**
>
> V11.32 又加了一课：**有些病，"两边比对"永远查不出来**。那 11 个字段丢了好几个版本，
> 因为「映射表 A == 映射表 B」这类检查会**双双通过** —— 两份都缺同样的项，比对当然一致。
> 唯一的办法是拿**源**去比映射表（源里有、映射里没有 → 红）。所以守卫里专门有一条
> 「读 `wordnet.jsonl` 的 key，要求每个都在映射表里」。**检查的方向本身也是一种设计** ——
> 方向选错，跑一万遍也照不出问题。

**证据页**：`./venv_rag/Scripts/python.exe tools/_build_v1126_evidence.py`
把上述各套验证的**真实 stdout** 收成一页 HTML（不手写、不修图），产出到 `outputs/`（已 gitignore）。

---

## 11. 协作方式（人 + WorkBuddy + VS Code/CodeBuddy）

三个角色通过**仓库里的文件**协作，不依赖任何一边的聊天记录。

| 文件 | 作用 |
|---|---|
| **`AGENTS.md`** | 给所有 AI 助手的通用契约：硬约束、开工/收工流程、防卡死规则、已知坑。**开工必读。** |
| **`docs/HANDOFF.md`** | 交接板：当前状态、文件锁、待办任务卡、交接日志。**领活和交活都在这里。** |
| **`docs/ARCHITECTURE.md`** | 显式架构：模块边界 / 十条数据流 / 禁止事项（要新增模块或数据流前必读）。 |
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
| `docs/ARCHITECTURE.md` | 显式架构（模块边界 / 十条数据流 / 禁止事项） |
| `docs/VERSION_HISTORY.md` | 版本历史 + 上下文地图 |
| `docs/RELATION_ROADMAP.md` | **词汇关系扩展路线图（2026-10-17）**：源里有、库里 0 条的 11 个字段、丢在哪一层、逐条可行性判定与优先级；**第 1 项（V11.32）、第 2 项（V11.33）、第 3 项（V11.34）、第 4 项（V11.35）均已落地**，其余未开工；所有数字由 `tests/measure_relation_gap.py` / `measure_antonym_quality.py` / `measure_polysemy_gap.py` / `measure_register_gap.py` 复核；已知未修：§9.4 `network` 的 `LIMIT` 无 `ORDER BY`、§9.5 `related` 53,547 对重复、§10.4 义项拍平、§10.5 kaikki 子类名 18.3 万行是英文、§11.5 `sources` 每源一行、§12.8 641 种 topic 入库不显示 / WordNet 836 个主题名实为 458 个词集 / 语域只覆盖 kaikki |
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
