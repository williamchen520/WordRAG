# 词汇智能体功能扩展计划书（三档）

> 状态：**已解冻**（解冻记录见 `docs/HANDOFF.md` 顶部）。本计划书是唯一事实来源，
> 三档 8 个功能点按「可行性 × 数据复用度」分档，**一档一档做，每档全绿再进下一档**。
> 本计划书只写意图与验收标准，不抄实现事实（实现事实由码图/架构 JSON 生成）。

---

## 0. 分档总览

| 档 | 定位 | 功能点 | 新数据成本 | 依赖模型 |
|---|---|---|---|---|
| **一档** | 复用现有 9 库，零新数据 | ①词族树可视化 ②语义关系全景+最短路径 ③词源时间线 | 无 | 否 |
| **二档** | 新增小型派生数据（可离线生成） | ④词频分级标注 ⑤搭配例句展示 ⑥发音音节着色 | 轻（派生索引） | 否 |
| **三档** | 需模型/在线或新语料 | ⑦AI 词源叙事 ⑧形近/音近混淆提醒 | 中 | ⑦是 |

**通用纪律**（每档每功能都遵守，与仓库既有约定一致）：

1. **契约先行**：后端接口先写契约（路由 + 返回 schema），再写实现；`tests/check_route_table.py` / `check_schema_contract.py` 自动纳入。
2. **假绿检验**：每个新守卫配 `tests/_falsify_*.py`，改坏被测代码必须变红。
3. **单一实现**：判断逻辑只写一处；前端不许存「代码 → 文案」映射表（规则 17/19，文案由接口下发）。
4. **降级必须报数**：缺数据/缺库时如实返回 `available: false` + `reason`，不许静默（铁律 10）。
5. **架构同步**：新增路由/模块后，重跑 `build_codegraph.py`、`build_frontend_codegraph.py`、`build_architecture_diagram.py`，让码图/架构 JSON/架构图跟着代码走。
6. **只读铁律**：`vocabulary.db` 永远只读，新功能一律 `db_guard.connect_ro()`；写操作只落在用户可写库（`vocab_user.db` 等）。

---

## 一档：复用现有 9 库（零新数据）

> 三个功能都**不需要重建词库、不需要新增语料**，直接用 `word_family.db`、`unified.db`（relations / relation_categories）、`oewn.db` 里已有的数据。

### ① 词族树可视化（word family tree）

**现状**：`web_service/word_family.py` 已有 `get_family(word)`（返回排序好的 `members` + 词频信号 `signals`）和 `get_roots(word)`（词根），但前端 `family-module.js` 是**扁平列表**展示，没有「根 → 派生/屈折」的层级树。

**目标**：把同族词从扁平列表升级成 Cytoscape 树图——词根为根节点，派生/屈折为叶，节点大小/颜色按词频 `band` 分级。

**数据基础**（已确认存在）：
- `family_stems(stem, word)`：词干 → 词的映射，是「谁属于哪个词根」的事实。
- `word_freq(word, freq)`：语料词频。
- `word_zipf(word, zipf, band)`：当代词频 + 分档（`band` 阈值在 `meta.band_edges`，中文标签 `meta.band_labels`）。

**改动面**：
- 后端：新增 `/api/word-family/<word>/tree` 路由（或扩展 `api_family` 返回结构体带层级）。层级推导逻辑**单一实现**在 `word_family.py`，不重算前缀/词干判定（复用 `get_roots` + `classify_roots`）。
- 前端：`family-module.js` 加树视图（复用 `ctx.cy` 的 Cytoscape 实例，不另起渲染器）。

**验收**：
- 词根/词缀判定不回归：`happiness` 的词根仍是 `happ`（不是 `happ`+`ness` 让 `ness` 的万词家族顶上来）。
- 缺词频时 `signals.available=false` 如实返回，树仍能画（按义项数降级排序）。
- 守卫：新 `tests/check_word_family_tree.py` + `_falsify_*.py`；架构守卫自动纳入新路由/模块。

**风险**：`family_stems` 是**平铺**的（stem→word），没有「word 之间谁派生谁」的边。树层级需要从词形（前缀/后缀）推导或用「根 + 一阶成员」的浅树表达——**先做浅树（根 → 直接成员），不硬造多级派生**，避免假层级。

### ② 语义关系全景 + 最短路径

**现状**：`/api/word/<word>/network` 和 `/api/word/<word>/full_network` 已返回关系网络，`graph-module.js` 已用 Cytoscape 渲染。但「两词之间的语义距离/最短关系路径」没有接口。

**目标**：输入两个词，返回两者在语义关系图上的最短路径（经过哪些词、哪些关系类型）。

**数据基础**：
- `unified.db` 的 `relations`（494 万条）+ `relation_categories`（515 万条）：上下位、反义、部分-整体等语义边已建好。
- `oewn.db` 的 `synset` / `synset_word`：WordNet 义项层级（hypernym/hyponym 在 `wordnet_fields.py` 已列）。

**改动面**：
- 后端：新增 `/api/word/<a>/path/<b>`（BFS 最短路径，限深度 + 限边数，防大图爆炸）。图遍历逻辑单一实现。
- 前端：`graph-module.js` 加「两词路径」输入框，高亮路径边。

**验收**：
- 两词无路径时返回 `reachable: false`（不静默、不超时）。
- 路径长度有上限（如 ≤ 6 跳），超出返回「深度超限」而非空。
- 守卫 + 假绿：改坏 BFS 的 visited 集合必须变红。

**风险**：`relations` 494 万条，BFS 必须限深度 + 用索引查询邻接，不能整图加载进内存。

### ③ 词源时间线（etymology timeline）

**现状**：词源链已有（`relations` 里 `relation_type='etymology_relation'`，`origin-module.js` / `etymology-tree-module.js` 展示），但若含「年份/借入语言/义项变化」的时序信息，可视化价值更高。

**目标**：把词源链从「列表/树」升级成「时间线」——按时间顺序展示借入语言、义项变化节点。

**数据基础**：
- `unified.db` 的 `relations` 词源关系已含 target（来源词/词干）。
- `ecdict.db` 的 `entries` 可能含词源文本（需确认是否有年份/借入语言字段）。

**改动面**：
- 后端：词源链已返回，新增「时序化」字段（若有年份数据）或纯「按链顺序 + 借入语言标注」的时间线渲染。
- 前端：`etymology-tree-module.js` 加时间线视图（横向轴）。

**验收**：
- 无年份数据时退化为「链顺序时间线」，不造假年份。
- 借入语言标注准确（若有数据）；缺数据如实标注「未知」。

**风险**：**最大不确定性**——词源链数据里是否真有「年份/借入语言」字段存疑。若没有，本功能退化为「词源链的时序化排版」，价值打折。**开工前先探数据**：查 `relations` 词源关系的 target 格式 + `ecdict` 词源文本，确认能否提取年份/语言。

---

## 二档：新增小型派生数据（离线可生成）

> 三个功能都**不依赖模型**，但需要生成新的派生索引（一次性离线脚本，产物进库，代码进 `data_processing/`）。

### ④ 词频分级标注（CEFR / 考试词表）

**现状**：`wordfreq.db` 已有 `zipf` + `band` 分档，但**没有** CEFR（A1~C2）或中国考试词表（CET4/6、考研、雅思、托福）的分级。

**目标**：给每个词标注「常用度 + 考试等级」。

**改动面**：
- 新增 `data_processing/build_cefr_index.py`：用公开 CEFR 词表（或 Open English WordNet 的标注）+ `wordfreq` 交叉，生成 `cefr.db`（或 `word_zipf` 加一列 `cefr`）。
- 后端：`/api/word/<word>/metadata` 扩展返回 `cefr` 字段。
- 前端：词条卡展示等级标签。

**验收**：词表来源可追溯（`sources.json` 记录）；未命中词如实标「未分级」。

**风险**：**需引入公开词表数据源**（CEFR 词表版权/来源需确认），属于「新增外部数据」，要在 `docs/EXTERNAL_DATA_SOURCES.md` 登记。

### ⑤ 搭配例句展示

**现状**：`collocations.db` 有搭配与语料统计，前端 `collocation-module.js` 已展示搭配，但可能缺「真实例句 + 语境」。

**目标**：搭配下补「真实例句 + 语境」（若语料版权允许摘录）。

**改动面**：`collocations.db` 的 `collocations` 表若有例句字段则直接用；否则从 OANC/Brown 语料离线抽例句生成派生索引。

**验收**：例句来源可追溯；版权允许摘录（AGPL 下语料许可需核）。

**风险**：**语料版权**是最大约束——Brown/OANC 的例句能否直接展示需核对许可。若无例句字段且语料不可摘录，本功能降级为「搭配 + 频率 + 常见度排序」。

### ⑥ 发音音节着色 + 重音提示

**现状**：`cmudict.db` 有音标（`pron` 表），`morpheme_processing` 有词素切分，前端 `uspron-module.js` / `speech-module.js` 已有发音相关。

**目标**：音标按音节着色 + 重音位置高亮。

**改动面**：`cmudict` 音标本身含重音标记（`1`/`2`），可解析音节边界；前端加「音节着色视图」。

**验收**：音节切分准确（用 cmudict 的音节边界，不另造切分器）；重音位置正确。

**风险**：低。cmudict 音标格式（ARPAbet）已含重音数字，解析是确定性工作。

---

## 三档：需模型/在线或新语料

### ⑦ AI 词源叙事（etymology story）

**现状**：已有 `--ai` 三模式（off/local/online）+ `/api/ask` 路由 + `AIHelper` 抽象。

**目标**：把词源链编成连贯叙事短文（科普/教学）。

**改动面**：
- 后端：`/api/ask` 已有，新增「词源叙事」专用 prompt 分支（复用 `build_context`）。
- 前端：`ai-advice-module.js` 加「词源故事」按钮。

**验收**：`--ai off` 时降级为「无 AI 分析」不报错；叙事基于真实词源链（claim→evidence 可核）。

**风险**：依赖模型可用性；**claim→evidence 校验**（P0 待办）未做时，叙事可能编造词源——需在 prompt 里强约束「基于给定词源链，不杜撰」。

### ⑧ 形近/音近混淆提醒

**现状**：`cmudict`（音标）+ 词形可做编辑距离。

**目标**：提示易混词对（affect/effect 类）。

**改动面**：离线生成「形近/音近词对」索引（编辑距离 ≤ 1 的词对 + 音标相近对），后端查询 + 前端提示。

**验收**：词对准确（不误报）；来源可追溯。

**风险**：全库两两编辑距离是 O(n²)，需限缩（只对高频词或同长度词）。

---

## 执行顺序与门禁

1. **解冻**：`docs/HANDOFF.md` 顶部写解冻记录（本计划书作者、时间、原因）。
2. **一档**：按 ①→②→③ 顺序实现（③ 先探数据再定稿）。每功能完成 = 路由契约 + 守卫 + 假绿 + 架构守卫全绿。
3. **二档**：先做数据探针（确认词表来源/例句字段/音标格式），再写生成脚本。
4. **三档**：⑦ 依赖 AI 模式，⑧ 依赖离线索引，放到最后。

**每档结束**：`check_route_table` / `check_schema_contract` / `check_architecture` / `check_frontend_architecture` / `check_version_sync` 全绿，`API_VERSION` 按规则 bump（后端动则 bump），规模数字与 `measure_code_size.py` 对账。

---

## 一档待确认的数据事实（开工前探针）—— 已探明（2026-11-25）

- [x] `etymology_detail`（`words` 表 JSON 列）含 `language_chain`（语言链）、`origin_language`（起源语言）、`pie_root`（原始印欧语词根）、`etymology_chain`、`etymology_relations`。**无年份字段** → ③ 做「语言链时序 + 借入语言标注」，不造假年份。
- [x] `ecdict.db` 词源文本是备选，但 `unified.db` 的 `etymology_detail` 已够用，③ 不依赖 ecdict。
- [x] `family_stems(stem, word)` 是**平铺**的「词干→词」映射，只有「根→一阶成员」浅结构 → ① 做**浅树（根 → 直接成员）**，不硬造多级派生。
- [x] `relations` 有 `idx_relations_word` / `idx_relations_target` 索引 → ② 的 BFS 邻接查询有索引支撑，可行。
- [x] 词源已下发 `metadata.origin`（`direct_text`/`cognate_text`），但 `language_chain` **未单独下发** → ③ 的增量点 = 把语言链结构化下发。
