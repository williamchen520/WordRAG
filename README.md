# EngNet · 词汇智能体

> **输入一个英文单词，把它的词源链、同源词族、语义关系、搭配与真实语料一起摊开。**
> EngNet 不是“再做一个词典”，而是一个**把词源、形态、语义、语料与 AI 解释串成一条证据链**的英语词汇智能体。

> 当前版本：**V11.134**（`frontend/vue_latest/js/app.js` 的 `APP_VERSION` 是唯一版本源）
> 许可：**AGPL-3.0-or-later**，见 [LICENSE](LICENSE)
> 开发状态：🔓 已解冻（2026-11-25）；桌面主项目，安卓版另立工程。

---

## 0. 它解决什么问题

普通词典回答“这个词是什么意思”；EngNet 继续回答：

- 它**从哪来**：哪条词源链、哪个语言层、哪些同源词；
- 它**怎么构成**：词根、前缀、后缀、屈折与派生；
- 它**和谁像**：同族词、近义/反义、形近/音近易混词；
- 它**怎么用**：真实语料里的搭配、例句、语域与语义韵；
- 它**为什么这样说**：每个结论都能回到一条关系 / 一个库 / 一句语料，而不是模型凭空发挥。

一句话：**词库负责事实，AI 只负责把事实讲清楚。**

---

## 1. 核心能力

| 能力 | 用户看到什么 | 数据 / 实现 |
|---|---|---|
| **词源与词素** | 词源链、直接来源、同源词、词根/词缀/屈折切分 | `etymology_db.jsonl` + kaikki 词源；AI 上下文中的“词素切分”段 |
| **词族树** | 同一词根下的词族、词频、义项数、音标、释义 | `word_family.db`（词干反查 + 词频第二信号）+ 主库 |
| **语义关系** | 同义/反义/上下位/派生/词源关系；多选筛选、分层/径向布局 | `vocabulary.db` + Cytoscape 图谱 |
| **语义最短路径** | 任两个词之间的双向 BFS 路径，边带关系类型 | `/api/word/<a>/path/<b>` |
| **词典证据** | 中英释义、考试标签、词网义项、美式读音、搭配、极性、程度量级 | ECDICT / OEWN / CMUdict / OANC 搭配 / polarity / degree-scale |
| **易混词** | 形近（编辑距离 ≤1，含相邻换位）与音近（ARPAbet 去重音后比较）分档提示 | `confusables.py` |
| **AI 解释** | 问答、形态分析、词源故事；无模型时退化为结构化数据 | `/api/ask`、`/api/analyze-morphology`、`/api/etymology/story` |
| **翻译与学习** | 受控模板 → 词典直查 → 术语表 → 翻译记忆 → MT/AI；单词本、复习、挖空测验、报告 | `routes/translate.py`、`vocab_sync.py`、前端学习模块 |

### 它不是什么

- **不是通用聊天机器人**：AI 拿到的上下文来自只读词库；没有数据时会明确说“没有”，不编造词源。
- **不是在线词典的镜像**：核心查询全部走本地 SQLite；Vue/Cytoscape 也是本地固定副本，断网可用。
- **不是“一个巨大的表”**：主库只读，派生数据放独立小库；任何一个库都可以单独重建。

---

## 2. 当前规模（V11.134 实测）

| 项 | 数值 |
|---|---:|
| 词条 `words` | **2,300,362** 行 |
| 语义关系 `relations` | **4,671,564** 条 |
| 关系分类 `relation_categories` | **4,869,308** 条 |
| 义项标签 `word_sense_tags` | **1,071,820** 行 |
| 主库 `vocabulary.db` | **约 4.24 GiB** |
| 只读库总数 | **9 个**（主库 + 8 个独立小库） |
| 词库包 | **约 4.58 GB**（9 个库 + `DATA_VERSION.json`） |
| 后端 | Python 3 + Flask；**55 个 `.py` / 45 条路由声明 / 43 条唯一路径** |
| 前端 | **29 个业务模块 + 10 个状态 composable + `app.js` + 6 个库文件**（46 个 JS），Vue 3.5 + Cytoscape 3.28，**无打包器** |
| 守卫 | `tests/run_all_guards.py` 全量：**85 PASS / 4 SKIP / 0 FAIL** |

> 4 个 SKIP 都是本机数据/环境限制（没有 MorphoLex 源、缺用户库/词库 exe、没有加密库密钥、启动环境不满足），不是失败。

---

## 3. 快速开始

### 3.1 用安装包（普通用户）

1. 从 Release 下载**程序包**和**词库包**（两个包分开）。
2. 先装程序或先装词库都可以；词库包装到用户数据目录，程序启动时自动探测。
3. 双击桌面快捷方式，浏览器会打开 `http://127.0.0.1:5099/` 附近的本机地址。

排障第一步：

```bat
:: 打印实际数据路径、主库是否可读、9 个库是否齐全
<程序目录>\<可执行文件> --selftest
```

> 安装包与数据目录的**内部包标识**仍沿用历史英文名（见第 9 节“品牌与兼容”），
> 上面命令里的可执行文件名请以你实际安装出来的文件为准；`--selftest` 会打印真实路径。

### 3.2 从源码运行（推荐开发者）

```bat
git clone https://gitee.com/williamsucas/word-rag.git
cd word-rag

python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt

:: 词库放到 data\（见第 4 节），或安装词库包后让 launcher 自动探测
venv\Scripts\python.exe web_service\launcher.py
```

也可以显式启动：

```bat
venv\Scripts\python.exe web_service\web_api.py --db data\unified_db\vocabulary.db --port 5099
```

浏览器打开 <http://127.0.0.1:5099/>。

`launcher.py` 常用开关：

| 开关 | 作用 |
|---|---|
| `--port 5100` | 指定端口（默认 5099–5199 自动扫描） |
| `--no-browser` | 起服务但不开浏览器 |
| `--data-dir D:\x` | 临时改用别的词库目录 |
| `--selftest` | 只打印路径、主库状态、词库完整性后退出 |
| `--selftest --deep` | 再算 9 个库的 sha256（约 96 秒） |

### 3.3 只跑前端

没有词库时页面本身仍能打开；查询接口返回 503/`db-missing`，前端会显示“库未就绪”，
不会把“没有库”伪装成“查无此词”。

---

## 4. 词库

仓库**只放代码**，不放数据；`data/` 已被 `.gitignore` 忽略。

```
data\
├─ unified_db\vocabulary.db    主库：词条 / 关系 / 分类 / 义项标签
├─ collocations.db             OANC 搭配与语料统计（343.9 万行）
├─ ecdict.db                   英汉词典 / 屈折 / 考试标签
├─ oewn.db                     Open English WordNet 2025 义项
├─ cmudict.db                  美式读音 → IPA
├─ wordfreq.db                 当代词频（Zipf）
├─ polarity.db                 词级极性 / 语义韵
├─ degree_scale.db             等级形容词链
├─ word_family.db              词族反查 + 词频
└─ DATA_VERSION.json           9 个库的 sha256 + 字节数
```

三种取数方式：

1. **安装词库包**（推荐）：9 个只读库，不包含用户单词本/翻译记忆。
2. **自行重建**：见 [docs/REBUILD-DOWNLOAD.md](docs/REBUILD-DOWNLOAD.md) 与
   [docs/EXTERNAL_DATA_SOURCES.md](docs/EXTERNAL_DATA_SOURCES.md)。需要几十 GB 磁盘和数小时算力。
3. **只跑界面**：只启动 Flask，不接词库；适合改前端。

### 只读边界

- `data/unified_db/vocabulary.db` 及 8 个小库：**运行期只读**，通过 `db_guard` / `opendb` 以只读 URI 打开。
- `vocab_user.db`（单词本）与 `translation_tm.db`（翻译记忆）：**只写用户目录**，不随词库包分发。
- `data/DATA_VERSION.json`：记录 9 个库的字节数与 sha256；`make_data_version.py --check` 可核对。

### 可选：词库加密

9 个只读库可用 SQLCipher 页级加密；程序按**文件头**判断明文/密文，不看配置。
密钥三级查找，**永远不进仓库**。细节见 [docs/DB_ENCRYPTION.md](docs/DB_ENCRYPTION.md)。

---

## 5. 数据与架构

![EngNet 端到端架构](architecture/e2e_data_to_frontend.png)

**一图看懂**：原始语料 → 离线构建 → 9 个只读库 → Flask 查询层 → Vue 前端。
完整说明、边界与 Mermaid 可编辑版见 [docs/E2E_ARCHITECTURE.md](docs/E2E_ARCHITECTURE.md)。

### 5.1 构建链（离线）

```text
kaikki / UniMorph / OEWN
  → etymology_db.jsonl / wordnet.jsonl / unimorph_relations.jsonl
  → build_unified_index_v2 → data/unified_index_v2/
  → build_unified_db + backfill_sense_tags + backfill_antonym_taxonomy
  → data/unified_db/vocabulary.db

OANC                          → build_collocations      → collocations.db
ECDICT / CMUdict / wordfreq   → 各自 build_*.py         → ecdict / cmudict / wordfreq
极性词典 / degree-scale       → 各自 build_*.py         → polarity / degree_scale
主库 + OANC                   → word_family.py --build  → word_family.db
9 个库                        → make_data_version.py    → DATA_VERSION.json
```

### 5.2 运行期

```text
Vue 3（无构建）
  └─ api.js（唯一 HTTP 出口）
       └─ Flask：routes/word · graph · translate · ai_routes · app
            ├─ 查询层：query_word_metadata / query_relations_flat / query_graph
            │          ecdict / oewn / collocation / polarity / zipf / us_pron
            │          confusables / degree_scale / word_family / prefix_search
            ├─ AI / 翻译：ai_helper · ai/providers · def_template · glossary
            │              tm_store · translate_ledger
            └─ 数据访问：db_guard · opendb · db_switch · dbkey · datacheck
```

- 主库与 8 个小库**只读**；只有用户库可写。
- 后端 5 个蓝图、45 条路由；前端 29 个业务模块 + 10 个状态 composable 由 `app.js` 调度，
  模块间不互相 import。`app.js` 只保留装配、18 个 computed 与 13 个编排方法；
  领域状态全部下放到 `frontend/vue_latest/js/use-*.js`。
- 代码分层/模块边见 [architecture/architecture.png](architecture/architecture.png)；
  数据流见上面的 E2E 图。两张图分工不同，不要混用。

---

## 6. AI 三种模式

```bat
--ai off       显式关闭：一个模型都不调用（查词/搭配/词源照常，只是没有 AI 分析）
--ai local     本地 Ollama（默认 http://127.0.0.1:11434，推荐 qwen2.5）
--ai online    OpenAI 兼容服务（DeepSeek / 通义 / Kimi / 智谱 / OpenAI …）
--ai auto      默认：有本地用本地，没有则用在线，都没有就降级为 off，并说明原因
```

- API Key 只从服务端配置读（`ai.json` → 环境变量 → 命令行），**代码里没有硬编码 Key**。
- `/api/ai/status` 只回 `key_set: true/false`，连长度都不给；前端拿不到 Key。
- 没有模型时 `/api/ask` 返回 `answer: null + answer_available: false`（HTTP 200），
  不把“没有模型”压成“数据库没有”。
- 详见 [docs/ai_usage.md](docs/ai_usage.md)。

---

## 7. 验证

```bat
:: 全量守卫（推荐；本机当前 85 PASS / 4 SKIP / 0 FAIL）
venv\Scripts\python.exe tests\run_all_guards.py

:: 版本号 / 架构 / 路径 / 离线资产
venv\Scripts\python.exe tests\check_version_sync.py
venv\Scripts\python.exe tests\check_architecture.py
venv\Scripts\python.exe tests\check_offline_assets.py
venv\Scripts\python.exe tests\check_paths.py

:: 无头前端回归（Node 18+，29 个模块 + 10 个 composable / 45 条路由）
node tests\verify_frontend_headless.js
```

守卫的硬规矩：**每套守卫都要有“假绿检验”** —— 把被测代码改坏，守卫必须变红；
`tests/_falsify_v11xx.py` 就是干这个的。

---

## 8. 目录结构

```
EngNet/
├─ web_service\             Flask 后端（55 个 .py / 45 条路由）
│  ├─ routes\               5 个蓝图：word / graph / translate / ai_routes / app
│  ├─ ai\                   Off / Local / Online provider 抽象
│  ├─ web_api.py            主服务与路由装配
│  └─ launcher.py           桌面入口与词库探测
├─ frontend\vue_latest\     静态前端（29 个业务模块 + 10 个 composable，Vue 3 + Cytoscape，无构建）
│  └─ vendor\               Vue / Cytoscape 本地固定副本
├─ data_processing\         建库脚本（普通使用者不需要）
├─ data\                    词库（不进仓库）
├─ architecture\            codegraph / manifest / architecture.png / e2e_data_to_frontend.png
├─ tests\                   守卫、契约测试、无头回归、假绿检验
├─ tools\                   codegraph / 架构图 / E2E 图生成器
├─ build\windows\           PyInstaller / Inno / MSIX 打包
└─ docs\                    架构、版本历史、交接板、数据源与打包文档
```

改代码前值得知道的三条：

1. **前端没有打包器**：`<script>` 顺序就是依赖顺序，错一个就白屏。
2. **`data_root()` 是唯一数据入口**：不要在 `web_service/**` 里自己拼 `data` 路径。
3. **主库只读**：`vocabulary.db` 永远不写；新数据建独立小库。

---

## 9. 品牌与兼容

对外名称统一为 **EngNet**：README、界面、About、商店文案都用这个名字。

桌面安装包与用户数据目录的**内部包标识**仍沿用历史英文名，用来兼容老用户升级与数据接管；
重命名包身份会让 `%LOCALAPPDATA%` 下的旧数据失联，所以本版不做强行改名。
如果你在命令行里看到历史英文名，那是内部标识，不影响 EngNet 的产品名称与功能。

---

## 10. 许可与第三方数据

本项目以 **GNU Affero General Public License v3.0 or later（AGPL-3.0-or-later）** 发布，
全文见 [LICENSE](LICENSE)。

- 可自由使用、修改、再分发；
- 如果把修改版作为网络服务对外提供，必须一并开放修改后的源码；
- 分发二进制时附上许可与源码获取方式。

词库引用的第三方数据（kaikki / Wiktionary、Open English WordNet、UniMorph、OANC、
ECDICT、CMUdict、wordfreq、极性词典、degree-scale 等）各自遵循原始许可，
详见 [docs/EXTERNAL_DATA_SOURCES.md](docs/EXTERNAL_DATA_SOURCES.md)。

> **不熟悉命令行的普通用户**：建议使用 Release 中的一键安装包；
> 开发者从源码运行请直接看第 3 节。
