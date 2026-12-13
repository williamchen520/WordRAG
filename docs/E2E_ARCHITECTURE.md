# WordRAG 端到端架构（数据 → 前端）

![WordRAG 端到端架构](../architecture/e2e_data_to_frontend.png)

> 这张图回答的是**数据怎么走**：一份原始语料如何变成只读词库，Flask 如何查询，
> 最后怎样到达 Vue 页面。它**不替代** [`architecture/architecture.png`](../architecture/architecture.png)
> —— 后者是 `codegraph.json` 派生的**代码分层/模块边**图，用来审依赖与架构违规。
>
> 图由 [`tools/build_e2e_diagram.py`](../tools/build_e2e_diagram.py) 生成，图中的计数来自
> 本机 V11.134 的实测数据；改数据管线或模块后重跑脚本即可。

## 1. 六个平面（从上到下）

| 层 | 是什么 | 典型产物 / 入口 |
|---|---|---|
| ① 原始数据源 | 只读语料与词典，放 `data/sources/`，不进 git | kaikki JSONL、OEWN ZIP、UniMorph、OANC、ECDICT、CMUdict、wordfreq、极性词典、degree-scale |
| ② 离线构建 | build-time 脚本，只产出数据，不参与线上请求 | `build_etymology_db_from_kaikki.py`、`convert_oewn_to_wordnet_jsonl.py`、`build_unified_index_v2.py`、`build_unified_db.py`、`backfill_sense_tags.py`、`word_family.py --build` |
| ③ 数据产物 | `data/` 下的构建物，**运行期只读**，全部可重建 | `unified_index_v2/`、`vocabulary.db`、8 个独立小库、`DATA_VERSION.json` |
| ④ 运行时后端 | Flask 应用；主库/小库只读打开，只有用户库可写 | `web_api.py` / `flask_app.py`、5 个蓝图、查询层、AI/翻译层、`db_guard` / `opendb` / `dbkey` |
| ⑤ 前端 | Vue 3 + 本地 vendor + Cytoscape，无构建步骤 | `index.html`、`app.js`、29 个业务模块 + 10 个状态 composable、`api.js` 唯一 HTTP 出口 |
| ⑥ 交付 / 运行 | 程序包与数据包分开；运行在 `127.0.0.1` | PyInstaller exe、MSIX / Setup、9 库数据包、用户目录 |

## 2. 三条关键边界

### 2.1 主库只读

`data/unified_db/vocabulary.db` 是**构建产物**，运行期只通过 `file:...?mode=ro` 打开：

- 不在主库上加表、加索引；
- 新数据一律建**独立小库**（`collocations` / `ecdict` / `oewn` / `cmudict` / `wordfreq` / `polarity` / `degree_scale` / `word_family`）；
- 服务启动时 `db_guard.validate()` 五道闸门放行后才进 `app.run()`。

### 2.2 只有用户目录可写

| 可写对象 | 位置 | 谁写 |
|---|---|---|
| `vocab_user.db` | `paths.user_dir()` | `vocab_sync.py`（单词本） |
| `translation_tm.db` | `paths.user_dir()` | `tm_store.py`（翻译记忆） |
| `logs/`、`feedback.jsonl`、`consent.json` | `paths.log_dir()` / `user_dir()` | 日志、反馈、免责声明 |

前端“加词 / 翻译记忆”走 `POST /api/vocab/sync` / `/api/translate`，不直接碰 SQLite。

### 2.3 可选源不阻塞主链

- **MorphoLex**：仅影响 AI 上下文里的“词素切分”段；许可证 **CC BY-NC-SA 4.0**，不进入默认数据包。
- **Brown**：当前搭配库是纯 OANC（13.68M token），Brown（1M token）不进入默认数据包；`check_collocations` 已按实际语料分支，不再硬依赖 `brown.zip`。
- 缺库时接口返回 `available:false` / `reason:db-missing`，前端与“查无此词”分开显示。

## 3. 构建链（离线）

```text
kaikki ──build_etymology_db_from_kaikki──▶ etymology_db.jsonl
OEWN   ──convert_oewn_to_wordnet_jsonl──▶ wordnet.jsonl
UniMorph ──convert_unimorph_to_jsonl────▶ unimorph_relations.jsonl
        │
        ├─ build_unified_index_v2 ──▶ data/unified_index_v2/
        │       （4,671,564 关系 / 908,290 词）
        │
        └─ build_unified_db + backfill_sense_tags + backfill_antonym_taxonomy
                ──▶ data/unified_db/vocabulary.db
                    （2,300,362 词 / 4,671,564 关系 / 4,869,308 分类 / 1,071,820 标签）

OANC ──build_collocations──▶ collocations.db（343.9 万行）
ECDICT / CMUdict / wordfreq / polarity / degree-scale
        └─ 各自的 build_*.py ──▶ 对应独立小库
主库 + OANC ──word_family.py --build──▶ word_family.db（19.2 万词干 / 91.3 万对）
9 个库 ──make_data_version.py──▶ DATA_VERSION.json（sha256 + 字节数）
```

> 小库与主库**各自独立重建**，键是词形文本，不 JOIN 主库。

## 4. 运行期请求路径（以查词为例）

```text
浏览器
  └─ index.html → app.js（setup/refs）→ api.js
       └─ GET /api/word/<w>
            └─ routes/word.py → query_word_metadata()
                 ├─ db_guard / opendb 只读打开 vocabulary.db
                 ├─ 主库：words / relations / relation_categories / word_sense_tags
                 └─ 小库：ecdict / oewn / collocation / us_pron / ...
       ← JSON（merged / entries / definition_tags / origin / ...）
  └─ 各模块渲染：词条、词素、词源、关系、搭配、词网、读音、词族、图谱
```

AI 分支：

```text
routes/ai_routes.py → ai_helper（从主库 + 7 个小库组装上下文）
                     → ai/providers（Off / 本地 Ollama / 在线 OpenAI 兼容）
                     → 返回 answer / citations / morphology / keywords
```

AI 是**可选增强**：没有模型时 `/api/ask` 返回 `answer:null + answer_available:false`（HTTP 200），
不把“没有模型”误报成“数据库没有”。

## 5. 关键计数（V11.134 实测）

| 对象 | 计数 |
|---|---:|
| 主库 `words` | 2,300,362 |
| 主库 `relations` | 4,671,564 |
| 主库 `relation_categories` | 4,869,308 |
| `word_sense_tags` | 1,071,820 |
| 统一索引关系 / 词 | 4,671,564 / 908,290 |
| `collocations` 行 / 语料 token | 3,439,910 / 13,678,976 |
| `word_family` 词干 / 对 | 192,616 / 913,037 |
| 独立小库 | 8 个 |
| 前端模块 / composable / 路由 | 29 / 10 / 45（43 条唯一路径） |

## 6. Mermaid 可编辑版（简化）

```mermaid
flowchart TD
  subgraph SRC["① 原始数据源（只读）"]
    K["kaikki JSONL"]
    O["OEWN ZIP"]
    U["UniMorph"]
    A["OANC ZIP"]
    E["ECDICT"]
    C["CMUdict"]
    W["wordfreq"]
    P["极性词典"]
    D["degree-scale"]
    M["MorphoLex（可选）"]
    B["Brown（可选）"]
  end

  subgraph BUILD["② 离线构建"]
    KE["build_etymology_db"]
    OW["convert_oewn"]
    UN["convert_unimorph"]
    IDX["build_unified_index_v2"]
    DB["build_unified_db"]
    TAG["backfill_sense_tags / antonym"]
    FAM["word_family --build"]
    COL["build_collocations"]
    SIDE["build_ecdict / cmudict / wordfreq / polarity / degree_scale"]
    DVM["make_data_version"]
  end

  subgraph DATA["③ 数据产物（只读）"]
    J["源级 JSONL"]
    IX["unified_index_v2"]
    V["vocabulary.db"]
    SD["8 个独立小库"]
    WF["word_family.db"]
    DV["DATA_VERSION.json"]
  end

  subgraph BE["④ 运行时后端"]
    R["Flask 5 个蓝图"]
    Q["查询层"]
    AI["AI / 翻译层"]
    G["db_guard / opendb / dbkey"]
    WU[("用户库（可写）")]
  end

  subgraph FE["⑤ 前端"]
    API["api.js"]
    MOD["29 个业务模块 + 10 个 composable"]
    UI["页面 / 图谱 / 设置"]
  end

  EXT["Ollama / OpenAI 兼容"]

  K --> KE --> J
  O --> OW --> J
  U --> UN --> J
  J --> IDX --> IX
  IX --> DB --> V
  TAG -.-> V
  V --> FAM --> WF
  A --> COL --> SD
  E --> SIDE
  C --> SIDE
  W --> SIDE
  P --> SIDE
  D --> SIDE
  SIDE --> SD
  M -.-> IDX
  B -.-> COL
  V --> G --> Q
  SD --> G
  Q --> R --> API --> MOD --> UI
  R --> AI
  AI -.->|可选| EXT
  V --> DVM
  SD --> DVM
  WF --> DVM
  DVM --> DV
  R -.->|写| WU
```

## 7. 重新生成

```powershell
venv\Scripts\python.exe tools\build_e2e_diagram.py
```

脚本只读 `data/` 的实测计数与代码路径，不写数据；输出覆盖
`architecture/e2e_data_to_frontend.png`。改数据管线、模块名或计数后重跑即可。
