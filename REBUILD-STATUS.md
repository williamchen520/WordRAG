# WordRAG 在 D:\WordRAG 的重建状态

- 日期：2026-11-25
- 仓库：就地等价于 `git clone`（目录已含 3.70 GB `data/sources`，非空目录不能直接 `git clone`），
  `origin` = gitee `etymology-rag`、`wordrag` = gitee `word-rag`，分支 `feature/morphology-databases`，
  `core.autocrlf=true`。
- **C 盘那份仓库仍停在 `4c93ff2`、工作树干净、不再改动**；本轮全部改动由 D 盘提交并推送，
  C 盘因此会落后一个提交（需要时在 C 盘 `git pull --ff-only` 即可，不在 C 盘做任何重建）。

---

## 一、已就位

| 项 | 位置 / 状态 |
|---|---|
| 代码 | `D:\WordRAG\`（完整工作树 + `.git`）；解析器改写、清单订正、契约守卫、新文档已随本轮一次提交推送到两个远端 |
| 下载源数据 | `D:\WordRAG\data\sources\` 九个文件 + `SHA256SUMS`，合计 **3,969,425,983 B**；另有 `wheels/wordfreq-3.1.1-py3-none-any.whl` |
| 规则资源 | `rules/morpheme_variant_rules.json`（v2.0 / 25 组 / 78 槽 / 103 变体）与 `rules/unbreakable_words.json`（v1.0 / 20 词）——**随代码入库，不是下载件，建库必带**（见 §二） |
| 指纹锁 | `architecture/sources.lock.json`（**11 项**：9 个下载源 + 2 个规则 JSON）；`python tools/fetch_sources.py --check` 全部一致 |
| 清单订正 | `architecture/sources.json`：ECDICT 66,009,548 B、wordfreq 56,834,549 B、kaikki 1,499,161 行、MASC 真实 URL、总量 3,969,425,983 B；新增 `rule_resources` 段 |
| 独立环境 | `D:\WordRAG\venv`（Python 3.13 + Flask 3.1.3 / flask-cors 6.0.5 / requests 2.34.2 / networkx / numpy 2.5.5 / msgpack 1.2.4） |
| D 盘隔离 | `env.bat` 设置 `ETYMOLOGY_DATA_DIR=D:\WordRAG\data`、`ETYMOLOGY_USER_DIR=D:\WordRAG\user_data`；`web_service/paths.py` 的覆盖变量要求绝对路径，已满足 |
| 契约守卫 | `tests/check_rebuild_contract.py`（RC-01~03 + `--selftest` 11/11，见 §二） |
| 复盘报告 | `REFACTOR-RETROSPECTIVE.md`（本目录） |
| 格式分析 | `docs/SOURCE-FORMAT-ANALYSIS.md`（九个源实测格式 + 源→解析器映射 + 结构化丢失点） |

---

## 二、两条建库铁律（用户 2026-11-25 重申，已固化为可复算断言）

### 2.1 各自独立建库 + 联邦索引，不强行合成一个数据库

`architecture/schema.json` 是冻结的契约，实测 **9 个库、9 条互不相同的 `path`**，每个库各有自己的
builder，且没有 builder 跨库共享：

| 库 | path | builder |
|---|---|---|
| `cmudict.db` | `cmudict.db` | `build_cmudict.py` |
| `collocations.db` | `collocations.db` | `build_collocations.py` |
| `degree_scale.db` | `degree_scale.db` | `build_degree_scale.py` |
| `ecdict.db` | `ecdict.db` | `build_ecdict.py` |
| `oewn.db` | `oewn.db` | `build_oewn.py` |
| `polarity.db` | `polarity.db` | `build_polarity.py` |
| `wordfreq.db` | `wordfreq.db` | `build_wordfreq.py` |
| `vocabulary.db` | `vocabulary.db` | `build_vocabulary_db.py` / `build_vocabulary_db_multi.py` |
| `unified.db`（**联邦索引**） | `unified_db/vocabulary.db` | `build_unified_db.py` / `backfill_sense_tags.py` |

联邦索引层只存引用：`build_unified_index_v2.py` 的文件头写死了「**数据层保持独立，不做任何修改；
索引层只存引用，不存完整数据**」，`unified.db` 只有 `words` / `relations` /
`relation_categories` / `word_sense_tags` 四张引用与分类槽表，不含任何源库的专有原始表
（`pron` / `word_polarity` / `synset` / `entries` …都没被复制进来）。查询时按引用回各独立库取完整信息。

**本轮改写严格沿这条边界**：九个 `--structured-out` 产物是**按源分开的 JSONL sidecar**
（`data/structured/ecdict_structured.jsonl` …），不是一张新表、更不是合并库；
`build_*.py` 的 `--out` 默认值仍各自指向自己的库；DDL 一行未动。
`sources.lock.json` 与 sidecar 都不参与「合成」，联邦索引依旧只做引用层。

### 2.2 规则 JSON 是建库必带输入，不是可选项

| 文件 | 字节 | sha256（前 16） | 版本 | 实测 |
|---|---:|---|---|---|
| `rules/morpheme_variant_rules.json` | 15,652 | `9a44170067a2c930…` | v2.0 | 25 组 / 78 槽 / 103 变体形式 |
| `rules/unbreakable_words.json` | 3,472 | `01ad3f39eb5946a9…` | v1.0 | 20 词（18 条 flat list） |

三个消费点，缺一个就等于「忘了」：

1. **词素标注（建库链）**：`morpheme_processing/morpheme_annotator.py` 的
   `--variant-rules` 是 `required=True`，`--unbreakable-words` 可选但应一并给；两者都不是默认值，
   必须由建库命令显式传 `rules/…`。
2. **AI 上下文**：`web_service/ai_helper.py` 的 `load_variant_rules()` → `build_context()` 注入 78 个分类槽。
3. **启动装配**：`web_service/server_main.py` 用 `paths.resource_path('rules', 'morpheme_variant_rules.json')`
   找它，启动日志应显示「分类槽规则: 已加载」。

**历史坑**：V11.15 的候选路径里漏了 `rules/`，导致 78 条规则一直加载不到（日志「分类槽规则: 未找到」）；
V11.77 把候选收成两条资源根路径。另外 `morpheme_extractor.py` / `morpheme_semantic_router.py` 的
`__main__` 演示里原写死 `/home/user/.doubao/...` 的另一台机器绝对路径 —— 本轮改为从仓库根相对定位
`rules/`，D 盘重建不会再因为「只搬了 `data/sources/`」而漏掉它。

**落地措施（三重）**：

- 两份规则 JSON 写入 `architecture/sources.json` 的 `rule_resources` 段（含字节、sha256、版本、实测数、消费点）；
- 一并写入 `architecture/sources.lock.json`，`fetch_sources.py --check` 从 9 项扩到 **11 项**，删改任一规则文件都会红；
- 新增 `tests/check_rebuild_contract.py`：RC-01 独立建库 / RC-02 联邦索引只存引用 /
  RC-03 规则 JSON 与清单 + 锁三方一致、`resource_path` 真跑命中、`--variant-rules` 必填、无外部绝对路径残留。
  `--selftest` 用 12 个反向篡改证明守卫会红（不是空转）。

---

## 三、九个解析器干跑结果（全部在 D 盘 venv 下跑通）

| # | 源 | 解析器 | 干跑读数 |
|---|---|---|---|
| 1 | kaikki | `build_etymology_db_from_kaikki.py --dry-run --limit 20000` | 8,844 词条 / 150,579 词源关系 / 31,140 词素 / 0 错误；`structured` 保留全部嵌套字段 |
| 2 | kaikki | `extract_kaikki_relations.py --limit 1000` | 1,000 条 → 21,765 条关系，0 错误 |
| 3 | ECDICT | `build_ecdict.py` | 770,611 行 / 81,177 屈折边 / 1,260 悬空指针报数；sidecar 770,611 行 |
| 4 | OEWN | `build_oewn.py`（**ZIP 直读，不解压**） | 107,519 synset / 185,129 sense / 127,311 词形 / 0 坏行；与旧库对账表逐项吻合 |
| 5 | SentiWordNet | `build_polarity.py` | 117,659 synset / 138,504 入册 term；口径自检 6/6 通过；sidecar 117,659 行 |
| 6 | CMUdict | `build_cmudict.py` | 135,166 行 / 126,052 词形 / 9,114 变体 / 69 音素 / 0 坏行 |
| 7 | OANC | `build_collocations.py --no-brown` | 8,824 篇文档 / 13,678,976 token / 3,468,328 候选行，退出码 0；详见 `data/structured/_collocations_dryrun.log` |
| 8 | UniMorph | `convert_unimorph_to_jsonl.py --dry-run --limit 20000` | 19,962 行 / 17,013 关系 / **0 坏列、0 未知原子** |
| 9 | wordfreq | `build_wordfreq.py`（**wheel / cBpack 直读**） | 321,180 词表项 / 289,023 入册 / zipf 1.01–7.73；与 `sources.json` 旧库量级完全吻合 |

### 结构化 sidecar（`data/structured/`，全部按源分开、无损）

| 文件 | 行数 | 保留了什么 |
|---|---:|---|
| `ecdict_structured.jsonl` | 770,611 | 13 列原文 + 按字面量 `\n` 拆出的义项数组 + `exchange` 键值映射 |
| `polarity_structured.jsonl` | 117,659 | 每个 synset 的 POS / offset / PosScore / NegScore / `terms[{word,sense_no}]` / gloss |
| `cmudict_structured.jsonl` | 135,166 | 词形 / 变体号 / ARPAbet 音素 **数组** |
| `oewn_synsets.jsonl` | 107,519 | synset 的 words[] / ptrs[] / gloss 原样 |
| `wordfreq_structured.jsonl` | 321,180 | 词形 → bucket / centibel / freq / zipf |
| `oanc_documents.jsonl` | 8,824 | 文档 txt 路径 / genre / 配套 `-hepple.xml` / `-s.xml` 是否在包内 |
| `kaikki_relations.jsonl` / `kaikki_metadata.jsonl` | 12,841 / 1,000 | 干跑样本的关系与元数据 |

**刻意的取舍**：DB 建库脚本的 DDL 是 `architecture/schema.json` 冻结的契约（守卫与夹具库按它复算），
本轮**不新增/修改任何 DB 列**，结构化数据走无损 JSONL sidecar。这样不动 schema 契约、不动查询层，
也不会产生一批无法验证的守卫改动。若要正式把这些列入库，应单独开一轮「schema 契约升版」。

---

## 四、如何在 D 盘继续

```bat
cd /d D:\WordRAG
env.bat
venv\Scripts\python.exe tools\fetch_sources.py --check
venv\Scripts\python.exe tests\check_rebuild_contract.py
venv\Scripts\python.exe tests\check_rebuild_contract.py --selftest
venv\Scripts\python.exe data_processing\build_oewn.py --structured-out data\structured\oewn_synsets.jsonl
```

正式建库时按「各自独立建库」逐源跑自己的 `build_*.py`（各自写各自的 `.db`），
需要词素标注的那条链务必显式带上规则 JSON：

```bat
venv\Scripts\python.exe morpheme_processing\morpheme_annotator.py ^
  --variant-rules rules\morpheme_variant_rules.json ^
  --unbreakable-words rules\unbreakable_words.json ^
  --input <中间 jsonl> --output <标注 jsonl> --source <源名>
```

再跑联邦索引层 `build_unified_index_v2.py` → `build_unified_db.py`，**不要**把九个源的数据倒进同一张库。

`venv\Scripts\python.exe` 是唯一解释器；`env.bat` 保证用户可写目录（配置 / 日志 / 单词本 /
翻译记忆）落在 `D:\WordRAG\user_data`，不会偷偷写回 C 盘 `%LOCALAPPDATA%`。

---

## 五、明确未做（不冒充通过）

- **未跑 `--apply` 全量建库**，没有产出 4.2 GB 主库与各小库。本轮只到「环境 + 干跑打通」（用户选定）。
- **MASC 3.0.0 无读取器**：`web_service/brown_corpus.py` 只实现了 OANC 的 XCES（`-hepple.xml` + `-s.xml`），
  MASC 是 GrAF standoff XML（`-penn.xml` / `-ptb.xml` …），两套标注格式不同。本轮如实登记缺口。
- **Brown 语料未下载**（`data/sources/brown.zip` 不存在，走 nltk），故 OANC 干跑用 `--no-brown`。
- **`morphelex` 无源**（`sources.json` 的 SRC-GAP-3）、**WordNet relations 走 nltk 语料**（需记 `nltk_data` 版本）——
  这两条支链仍无法逐字节重建。
- `docs/REBUILD-DOWNLOAD.md` §7 的三个结构性缺口仍在，与下载无关。

---

## 六、本轮提交与推送

在 `D:\WordRAG` 把「解析器改写 + 清单订正 + 指纹锁扩到 11 项 + 规则资源固化 + 契约守卫 + 文档」
作为一次提交，快进推送到：

| 远端 | 引用 | 复核 |
|---|---|---|
| `origin`（gitee `etymology-rag`） | `feature/morphology-databases` | `git ls-remote` 一致 |
| `wordrag`（gitee `word-rag`） | `master` | `git ls-remote` 一致 |

C 盘仓库未参与、未改动。
