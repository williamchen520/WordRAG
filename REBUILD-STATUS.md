# WordRAG 在 D:\WordRAG 的重建状态

- 日期：2026-11-25（第二轮：实际 `--apply` 建库）
- 仓库：就地等价于 `git clone`（目录已含 `data/sources`，非空目录不能直接 `git clone`），
  `origin` = gitee `etymology-rag`、`wordrag` = gitee `word-rag`，分支 `feature/morphology-databases`，
  `core.autocrlf=true`。
- **C 盘那份仓库不再改动**；本轮全部改动由 D 盘提交并推送。

---

## 一、两条建库铁律（用户 2026-11-25 重申，已固化为可复算断言）

### 1.1 各自独立建库 + 联邦索引，不强行合成一个数据库

`architecture/schema.json` 是冻结契约，实测 **9 个库、9 条互不相同的 `path`**，各库各有自己的
builder，无 builder 跨库共享：

| 库 | path | builder |
|---|---|---|
| `cmudict.db` | `cmudict.db` | `build_cmudict.py` |
| `collocations.db` | `collocations.db` | `build_collocations.py` |
| `degree_scale.db` | `degree_scale.db` | `build_degree_scale.py` |
| `ecdict.db` | `ecdict.db` | `build_ecdict.py` |
| `oewn.db` | `oewn.db` | `build_oewn.py` |
| `polarity.db` | `polarity.db` | `build_polarity.py` |
| `wordfreq.db` | `wordfreq.db` | `build_wordfreq.py` |
| `unified.db`（**联邦索引层**） | `unified_db/vocabulary.db` | `build_unified_db.py` / `backfill_sense_tags.py` |
| `vocabulary.db`（**V10 遗留，不重建**） | `vocabulary.db` | `build_vocabulary_db.py` / `build_vocabulary_db_multi.py` |

`build_unified_index_v2.py` 文件头写死「**数据层保持独立，不做任何修改；索引层只存引用**」，
`unified.db` 只有 `words` / `relations` / `relation_categories` / `word_sense_tags` 四张引用与
分类槽表，**不含任何源库专有原始表**（`pron` / `word_polarity` / `synset` / `entries` …都没被复制）。
七个独立源库各自独立 `.db`，主库不是把七库合并，索引层只做引用。

`--structured-out` 产物是**按源分开的 JSONL sidecar**（`data/structured/` 每源一个文件），
不是合并表、不是新库；`build_*.py` 的 `--out` 仍各自指向自己的库；**DDL 一行未动**。

### 1.2 规则 JSON 是建库必带输入

| 文件 | 字节 | 版本 | 实测 |
|---|---:|---|---|
| `rules/morpheme_variant_rules.json` | 15,652 | v2.0 | 25 组 / 78 槽 / 103 变体 |
| `rules/unbreakable_words.json` | 3,472 | v1.0 | 20 词 |

三个消费点：`morpheme_annotator.py --variant-rules`（`required=True`）、
`ai_helper.load_variant_rules()`、`server_main.py` 的 `paths.resource_path('rules', …)`。
V11.15 曾因候选路径漏了 `rules/` 导致 78 条规则长期加载不到；两个 `__main__` 演示里
写死的另一台机器绝对路径已改为仓库内相对定位。

落地措施：写入 `sources.json` 的 `rule_resources`、`sources.lock.json`、
`tests/check_rebuild_contract.py` 的 RC-01~03（含 `--selftest` 12 项反向篡改）。
本轮实际建库前跑门禁：`fetch_sources.py --check`（含两份规则 JSON）、
`check_rebuild_contract.py`、规则 JSON 实体在位，三项全过才开建。

---

## 二、实际 `--apply` 建库结果（D 盘，全量）

### 2.1 七个独立源库 —— 各自独立、互不合并

| 库 | 行数 | 大小 |
|---|---|---:|
| `cmudict.db` | pron **135,166**（词形 126,052 / 69 音素 / 0 坏行） | 5,197,824 B |
| `ecdict.db` | entries **770,611** / inflections **81,177** | 74,989,568 B |
| `polarity.db` | word_polarity **29,721** / objective_word **53,089** | 1,826,816 B |
| `wordfreq.db` | word_zipf **289,023**（321,180 词表项直读 cBpack） | 9,637,888 B |
| `oewn.db` | synset **107,519** / sense **185,129** / synset_word 185,129 | 41,811,968 B |
| `collocations.db` | **3,439,910** 行（纯 OANC，13,678,976 token；已删 28,418 条单字母行） | 149,331,968 B |
| `degree_scale.db` | scales **187** / members **649** | 86,016 B |

`degree_scale` 的源 `scalar_adjs` 原不在九个下载件里，本轮补下载
（`data/sources/scalar_adjs.tar.gz`，14,037,883 B）并如实登记进 `sources.json` / 指纹锁。

### 2.2 主库三段链（联邦索引层，端到端跑通）

> 2026-11-26 V11.134 按代码审核修 OEWN 词级指针（source 半段）与 kaikki 语言正则后**重新跑过**
> 三段链；下表是重跑读数。旧读数（4,787,264 关系 / 5,004,732 分类）保留在版本文档里作对照。

```
① kaikki 全量 → etymology_db.jsonl       2,904,593,711 B / 476,144 词条
                                          / 1,961,085 词源关系 / 225,282 词素关系
   UniMorph 全量 → unimorph_relations.jsonl  56,874,723 B / 192,829 关系
   OEWN 2025 ZIP → wordnet.jsonl            82,601,679 B / 135,282 行（新增适配器，不用 nltk）
② build_unified_index_v2.py → data/unified_index_v2/   约 5.5 GB / 4,671,564 关系 / 908,290 词
③ build_unified_db.py → data/unified_db/vocabulary.db
   + backfill_sense_tags.py --apply（备份 + 单事务 + 写后自检）
```

主库最终读数：

| 表 | 行数 |
|---|---:|
| `words` | **2,300,362** |
| `relations` | **4,671,564** |
| `relation_categories` | **4,869,308** |
| `word_sense_tags` | **1,071,820**（register 196,933 / topic 874,887，覆盖 318,535 个 words 行） |
| 库大小 | **4,555,849,728 B**（约 4.24 GiB；含 `word_sense_tags` 回填与反义分类槽重写后的增量） |


`db_guard.validate()` 对新建主库返回 `(True, '2300362 行')` —— 运行期五道闸门放行。
注意：契约里还有一个 `vocabulary.db`（根目录，V10 多方言建库脚本），`db_guard.py` 明确
点名它是 0 字节历史空壳、运行期读的是 `unified_db/vocabulary.db`；**本轮按「不强行合成一个
数据库」原则不重建这个 legacy 库**，如实登记而非假绿。

### 2.3 WO-11 / WO-25 重建窗口（2026-12-01）

- **WO-11 抽样**：30,000 行 kaikki，旧硬编码 Latin/Greek 与 `_infer_language` 有 **33.2%**
  不一致；`un-` 推断为 Germanic（旧写 Latin），`football` 成分为空（旧写 Greek）。
  硬编码已在 P1 删除，本轮补测量 + 守卫 + 反向靶子。
- **WO-25（Q4=B）**：`build_unified_index_v2` 重建后，关系 **4,630,680**（旧 4,671,564），
  morphophonology **140,830**（旧 181,714）；`ine-pro` 等语言代码 target **0**。
- 主库重建：`words` **2,300,362** / `relations` **4,630,680** /
  `relation_categories` **4,785,884** / `word_sense_tags` **1,071,820**；
  库大小 **4,546,912,256 B**；`DATA_VERSION.json` 已重算（9 库 / 4.58 GB）。
- 旧库保留为 `vocabulary.db.pre_wo25_swap.bak`；重建前修掉 `build_unified_db.py`
  的 `etymology_text` 未定义（旧代码会吞掉全部 kaikki 行）。


### 2.3 三条支链按用户判定跳过（「不用管 Brown / morphelex / nltk，用处不大」）

| 支链 | 处理 |
|---|---|
| nltk WordNet 3.0 | 不装不下。新增 `convert_oewn_to_wordnet_jsonl.py`，从已下载的 OEWN 2025 ZIP 直读 WNDB `data.*`，按 `wordnet_fields.py` 17 字段生成 `wordnet.jsonl`（135,282 行，每行带 `structured` 保留源 synset offset / 指针符号 / gloss）。旧 nltk 版脚本保留但不进流水线 |
| morpholex | 三段链 `--morpholex` 可选，不传；该来源在索引里为空，**不造假数据** |
| Brown | `build_collocations.py --no-brown` 纯 OANC |

`--no-brown --apply` 暴露一个真 bug（干跑不写库所以没炸）：`write_db` 的 `corpus_meta` 仍
无条件调用 `bc.corpus_files()` 去开不存在的 `brown.zip`。已修：纯 OANC 时 `corpus_files` 改记
已算好的 `oanc_documents`（8,824），并新增 `corpus_files_kind` 如实标注口径；混合/Brown 口径
保持原语义。守卫要求的 meta 键集合不含 `corpus_files`，改动安全。

---

## 三、源清单与指纹锁

- `architecture/sources.json`：ECDICT 66,009,548 B、wordfreq 56,834,549 B、kaikki 1,499,161 行、
  MASC 真实 URL；新增 `scalar_adjs` 第 10 个下载源、`wordnet_relations` 改为 OEWN 2025 供给
  （`derived-from-oewn-2025`，不再是 nltk）；`expected_total_bytes` = **3,983,463,866 B**
  （九个原始下载件 + 14,037,883 B `scalar_adjs.tar.gz`）。
- `architecture/sources.lock.json`：**12 项**（10 下载源 + 2 规则 JSON），
  `python tools/fetch_sources.py --check` 全部一致。
- `docs/SOURCE-FORMAT-ANALYSIS.md` §六追加 OEWN→wordnet 适配器、实测 WNDB 指针坑
  （`ss_type='s'` 卫星形容词的指针 pos 写 `a`，补别名键后未解析数 20,582 → 0）、三条支链跳过。

---

## 四、环境与验证

- `D:\WordRAG\venv`（Python 3.13 + Flask 3.1.3 / networkx / numpy 2.5.5 / msgpack 1.2.4）。
- `env.bat` 把 `ETYMOLOGY_DATA_DIR` 与 `ETYMOLOGY_USER_DIR` 都钉在 D 盘，用户可写目录不回写 C 盘。
- 建库门禁：`fetch_sources.py --check` 12/12、`check_rebuild_contract.py` RC-01~03 全过。
- 契约/守卫：**10 个守卫全部 rc=0**（`check_rebuild_contract` / `check_wordnet_field_map` /
  `check_morph_rules` / `check_paths` / `check_schema_contract` / `check_architecture` /
  `check_route_table` / `check_state_ownership` / `check_sense_tags` / `test_console_safety`）。
  主库建成后 `check_paths` §7.0 的已知环境红（缺 4.2 GB 主库）自动转绿；
  `db_guard.validate()` 返回 `(True, '2300362 行')`；契约守卫 `--selftest` 12/12。
- `check_wordnet_field_map` §3 曾对 `wordnet.jsonl` 顶层的 `structured` 元数据字段正确报红，
  修法是把元数据移到 sidecar 而非改守卫白名单（详见格式分析 §6.5），复跑 rc=0。

---

## 五、如何在 D 盘复现

```bat
cd /d D:\WordRAG
env.bat
venv\Scripts\python.exe tools\fetch_sources.py --check
venv\Scripts\python.exe tests\check_rebuild_contract.py
:: 逐源独立建库（各自写各自 .db）
venv\Scripts\python.exe data_processing\build_cmudict.py --apply
... 其余七库同理 ...
:: 三段链（联邦索引层，只存引用）
venv\Scripts\python.exe data_processing\convert_oewn_to_wordnet_jsonl.py --apply
venv\Scripts\python.exe data_processing\build_etymology_db_from_kaikki.py
venv\Scripts\python.exe data_processing\convert_unimorph_to_jsonl.py
venv\Scripts\python.exe data_processing\build_unified_index_v2.py ^
  --kaikki data\sources\kaikki.org-dictionary-English.jsonl ^
  --wordnet data\sources\wordnet\wordnet.jsonl ^
  --etymology-db data\sources\etymology_db.jsonl ^
  --unimorph data\sources\unimorph\unimorph_relations.jsonl ^
  --output-dir data\unified_index_v2
venv\Scripts\python.exe data_processing\build_unified_db.py ^
  --index-dir data\unified_index_v2 --output data\unified_db\vocabulary.db ^
  --kaikki data\sources\kaikki.org-dictionary-English.jsonl ^
  --wordnet data\sources\wordnet\wordnet.jsonl ^
  --etymology-db data\sources\etymology_db.jsonl ^
  --unimorph data\sources\unimorph\unimorph_relations.jsonl
venv\Scripts\python.exe data_processing\backfill_sense_tags.py --apply ^
  --src data\sources\kaikki.org-dictionary-English.jsonl
```

`venv\Scripts\python.exe` 是唯一解释器；`data/` 与 `data/structured/` 被 `.gitignore` 忽略，
建库产物不入库。

---

## 六、如实标注的边界

- **MASC 3.0.0 无读取器**：`brown_corpus.py` 只实现 OANC 的 XCES，MASC 是 GrAF standoff XML，
  两套格式不同；该源已下载但未解析，未造假数据。
- **词素标注链未跑**：`morpheme_annotator.py` 需要规则 JSON（已在门禁里校验），但本轮三段链
  未调用它；规则 JSON 本身随代码入库、指纹锁覆盖。
- **legacy `data/vocabulary.db` 未重建**：按「不强行合成一个数据库」与 `db_guard` 的口径，
  运行期只读 `unified_db/vocabulary.db`，不造一个运行期不读的库。
- 主库 `word_sense_tags` 为增量回填（写前 4.4 GB 备份、单事务、写后旧表签名比对），
  不是三段链第③步的原始产物。

---

## 七、本轮提交与推送

本轮改动（解析器 bug 修复、新增 OEWN 适配器、清单/锁订正、文档）在 `D:\WordRAG` 作为一次
提交，快进推送到 `origin/feature/morphology-databases` 与 `wordrag/master`，
`git ls-remote` 复核两边 head 一致。C 盘仓库未参与、未改动。
