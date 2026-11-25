# WordRAG 代码审核报告

> **修复状态（2026-11-26）**：本报告基于 `017bfa5`。报告里的 P0/P1/P2 已在 V11.134
> 落地（数据脚本、后端、SDD、前端与文档；见 `docs/VERSION_HISTORY.md` 的 V11.134 段）。
> 报告保留原始发现与当时的行号，便于回看「为什么改」；行号会随代码漂移，以现行代码为准。

- 审核对象：`D:\WordRAG`，分支 `feature/morphology-databases`，HEAD `017bfa5`（2026-11-25 15:47）
- 审核范围：架构事实图（`architecture/*.json`）与门禁、SDD 管线（`sdd_experiment/`）、后端运行时（`web_service/`）、数据重建脚本（`data_processing/`）、前端模块（`frontend/vue_latest/js/`）
- 审核方式：读码 + 复跑门禁 + 真实主库只读探针 + Flask `test_client` 实测；**未改任何产品代码**
- 环境限制：本机 PATH 上没有 Node（`node` 命令不可用，前端无头/JS 守卫跑不了）、项目 venv 里没有 pytest（SDD 测试改用 `unittest` 跑）、未重跑 4.5 GB 建库。凡属此类，文中明确标注「静态确认 / 未执行」。

---

## 0. 结论先行

这个项目的**方法论是好的**：事实（codegraph）与意图（manifest）分离、唯一出口、假绿检验、失败集合对跑，这些都比绝大多数仓库扎实。真实主库也在：`words` 2,300,362 / `relations` 4,787,264 / `relation_categories` 5,004,732 / `word_sense_tags` 1,071,820，与 `REBUILD-STATUS.md` 的读数逐项一致；`/api/word/happy` 实测 200。

但当前 HEAD 有四个**不能忽略**的问题：

1. **HEAD 通不过自己的 block 门禁**：`check_architecture.py` rc=1，ARCH-010/011/013 三条 block 全红（codegraph 少 2 个前端模块、加载序不一致、架构图指纹过期）；`check_ctx_contract.py` 也 rc=1（11 条 FAIL）。最后一次前端拆分 `5496e01` 之后，生成物没有重生成、快照没有重冻结。
2. **数据重建有两个会污染主库的系统性 bug**：OEWN 词级指针只解码 target 半段，实测会给 `dorsal` 挂上 `adaxial` 这种假反义（源数据里那条指针属于 `abaxial`）；kaikki 链接标题正则要求 `#Lang:`，而真实标题是 `#Lang`，实测 **63.6%** 的链接语言丢失（`etymology_db.jsonl` 前 5 万行里 68.4% 的关系 `related_language` 为空）。
3. **SDD 管线是自洽的，但不能证明产物正确**：49 个单测全过、`verify` PASS，但契约与真实 handler 已经漂移（`clientHint` 超长真实返回 200，契约要求 400），而且生成的验收测试只做 `assert payload is not None`，从不调用被测接口。
4. **一批运行时健壮性缺陷**：图谱接口参数未校验（`max_nodes=abc` 直接 500）、`/full_network` 不遵守 `max_nodes`（传 2 实测返回 31 个节点）、`--ai-key` 会被任意一次配置保存写盘、5 个 handler（3 个 word + 2 个 graph）的连接不在 `finally` 关闭等。

> 定级说明：**P0** = 会让交付物错误或让门禁失去意义，重建/打包前必须处理；**P1** = 明确的功能或契约缺陷；**P2** = 特定输入/特定路径下可复现的缺陷；**P3** = 低概率或体验类问题。

### 发现总表

| ID | 级别 | 位置 | 一句话 |
|---|---|---|---|
| A1 | P0 | `architecture/*` | HEAD 的 ARCH-010/011/013 三条 block 红，生成物停在拆分前 |
| A2 | P1 | `tests/check_ctx_contract.py` | ctx 契约 11 条 FAIL；ARCH-007 的「PASS」只检查脚本存在，不跑它 |
| B1 | P0 | `data_processing/convert_oewn_to_wordnet_jsonl.py:201` | 词级指针只取 target，source 半段被丢弃，实测产生 `dorsal→adaxial` 假反义 |
| B2 | P0 | `data_processing/build_etymology_db_from_kaikki.py:45` | `#Lang:` 正则漏掉 `#Lang`，63.6% 语言丢失 |
| B3 | P1 | `build_unified_index_v2.py:413` | 模板参数里的 `-` / `<id:…>` 被当词素，主库有 16,504 条 `target='-'` |
| C1 | P1 | `routes/graph.py:31,45` | 图谱参数不校验 → 500；`max_nodes` 无上界 |
| C2 | P1 | `query_graph.py:852` | `max_nodes` 只在循环入口判，内层一次可超发 `max_breadth` 个节点 |
| D1 | P1 | `sdd_experiment/` | SDD 契约与真实实现已漂移，且无任何门禁把两者对上 |
| D2 | P1 | `sdd/agent.py:89` | 生成的验收测试是空转的，ACC-001/002 只证明「函数名存在」 |
| E1 | P1 | `routes/ai_routes.py:206` | 任意一次配置保存都会把 CLI 传入的 key 写进 `ai.json` |
| F1 | P1 | `data/` | 打包白名单要 9 个只读库，`word_family.db` 缺失，词族功能不可用 |
| G1 | P2 | `web_api.py:186` | ImportError 降级分支调用未定义的 `logger`，降级即 NameError |
| G2 | P2 | `routes/word.py:75` 等 | 5 个 handler 的连接不在 `finally` 关闭，异常路径泄漏 |
| G3 | P2 | `web_api.py:468` / `routes/app.py:211` | `/api/stats` 仍报 CWD 相对日志路径；反馈接口仍在 CWD 建 `logs/` |
| G4 | P2 | `vocab_sync.py:304` | 同步接口不校验 JSON 形状，坏输入 500 且整次同步丢失 |
| G5 | P2 | `ai_helper.py:1223` | DB 错误被当成「词不在库里」静默跳过 |
| G6 | P2 | `word_family.py:1008` | `--family-db off` 被报成「索引尚未构建」 |
| D3 | P2 | `sdd/diff.py:137` | 语义 diff 漏判 `pattern` / `multipleOf` / `additionalProperties` |
| D4 | P2 | `sdd/guard.py:150` | `by_path.get("", "")` 恒空，磁盘扫描出的产物 kind 一律 `code` |
| D5 | P2 | `sdd/agent.py:231` | `kind` 由 Agent 自报，可把 model 标成 code 绕过 SCH-001；`allow_exec` 对 CommandAgent 不生效 |
| H1 | P2 | `translation-module.js:220` | 翻译缓存按 index 键、换词只换对象不失效请求 → 旧词译文落到新词 |
| H2 | P3 | `index.html:462` | 超过 20 条的例句永远显示「翻译中…」 |
| H3 | P3 | `index.html:1221` | 筛选到 0 条时整个关系区块连「清空筛选」一起消失 |
| I1 | P2 | `build_unified_index_v2.py:358` | `relation_types` 把去重掉的关系也计数，多报 11.2% |
| I2 | P2 | `build_unified_db.py:57` | 重建不 DROP/DELETE，重复 `--apply` 会把主库写成两倍 |
| I3 | P3 | `build_collocations.py:270` | PMI 用常量 `WINDOW`，与 `--window`/`meta.window` 不一致 |
| I4 | P3 | `backfill_sense_tags.py:74` | 默认源路径多一层 `wiktionary/`，不带 `--src` 必失败 |
| I5 | P3 | `build_unified_db.py:185` | kaikki `forms`/`derived` 被写进 `morphemes`/`cognates` 两列 |
| J1 | P2 | `tests/check_data_pack.py:43` | 守卫仍要求用户库在 `data/`，V11.77 起它们在 `paths.user_dir()`，结构性假红 |

---

## 1. 架构事实图与门禁：闭环在最后一次拆分后断了

### A1（P0）HEAD 的 ARCH-010/011/013 是红的

复跑 `venv\Scripts\python.exe tests\check_architecture.py`：

```
ARCH-010  loader_order     FAIL 1 处   codegraph 的加载顺序与 index.html 不一致（图过期）
ARCH-011  graph_freshness  FAIL 2 处   图与代码不一致；frontend_modules: 图 24 → 现算 26
ARCH-013  diagram_freshness FAIL 1 处  架构图指纹 040d8dfe2e26… → 现算 51ec91d989b1…
block 违规 4 处 / warn 9 处
```

三方证据能对上：

- [codegraph.json](architecture/codegraph.json) 最后一次由 `149e712`（P4，拆 `main()`）更新；[index.html](frontend/vue_latest/index.html) 最后一次是 `5496e01`（新增 `relation-module.js` / `translation-module.js`）。
- `git log -- architecture/codegraph.json` 停在 `149e712`，而这之后还有 `5496e01`、`8fddba7`、`a6facdf`、`017bfa5` 四个提交。
- `tools/build_codegraph.py --check` 的差异只有两项：`js/relation-module.js`、`js/translation-module.js`（以及 `frontend_modules` 24→26、两个 factory 条目）。**语义没变，生成物没跟上**。

影响不是「图难看」：`ARCH-010/011/013` 都是 `severity: block`。按这个仓库自己的定义，HEAD 是**不可提交状态**。更实际的风险是 `architecture.png` 与 `codegraph.json` 会继续被当事实引用（`manifest.json` 的 `_note` 明写「代码与图不一致由 ARCH-011 判红」），而新人/下一个 Agent 会先信图。

修复方向：`python tools/build_codegraph.py` → 复核 diff（应只多两个模块）→ `python tools/build_architecture_diagram.py` → 跑 `check_architecture.py` 归零。然后在提交前把 `build_codegraph.py --check` 加入门禁（见 §7）。

### A2（P1）ctx 契约红了，而 ARCH-007 仍报 PASS

`check_ctx_contract.py` 实测 rc=1，11 条 FAIL：

```
FAIL 提供方改名或删除了导出 → app.js 依赖的 etymologyTranslationSource（原提供者 etymology-tree-module.js）现在读不到了
FAIL 依赖面扩大 → app.js 新增依赖 applyTranslateModeOnWordLoad / clearRelationFilters / isDetailTranslating / resetRelationLimits / resetTranslation / showBilingual / translateVisibleDefinitions / translateVisibleExamples
FAIL 依赖面扩大 → graph-module.js 新增依赖 relationTypeName
FAIL 依赖面扩大 → translation-module.js 新增依赖 etymologyTranslationSource
hub 依赖规模：202 个点 / 26 个模块（快照基线 189）
```

这**不是**功能已经断了：`etymology-tree-module.js:70` 仍提供 `etymologyTranslationSource`，`translation-module.js:183` 也正确经 `ctx` 读取；只是消费方从 `app.js` 搬到了 `translation-module.js`，快照仍记着旧消费方。真正的问题是：

1. 快照自 V11.111 后没再 `--freeze`，ARCH-007 这门守卫已经失去保护力（下一次真的改名也会被同一堆噪音淹掉）。
2. `check_architecture.py` 的 `ARCH-007 PASS` 具有误导性：`chk_delegated()` 只检查 `tests/check_ctx_contract.py` **文件存在**，根本不执行它（[check_architecture.py:337](tests/check_architecture.py#L337)）。同理 ARCH-008 也只检查 `check_db_switch.py` 存在。于是顶层门禁会把一条红掉的委托守卫报成 PASS —— 这是比「快照过期」更值得修的判据问题。

修复方向：人工复核这 11 条变更（其中 10 条是本次拆分的预期结果），跑 `measure_ctx_surface.py --freeze`；把 `chk_delegated()` 改成**真正执行**被委托脚本并读取 rc，或至少解析其输出中的 FAIL 数。

### A3（P2）文档里的手抄数字继续腐烂

| 文档 | 写的 | 实测 |
|---|---|---|
| [README.md:15](README.md#L15)、[README.md:282](README.md#L282)、[README.md:323](README.md#L323) | 23 个模块 / 31 个路由 | index.html 加载 32 个 JS（26 个工厂模块 + 5 个基础文件 + app.js）；codegraph 41 条路由声明 / 39 唯一路径 |
| [AGENTS.md:125](AGENTS.md#L125) | 21 个 JS 文件（20 模块 + app.js） | 32 个 JS 文件 |
| [docs/ARCHITECTURE.md:437](docs/ARCHITECTURE.md#L437) | 21 个模块 + app.js | 26 个工厂模块（codegraph 口径） |
| [docs/ARCHITECTURE.md:497](docs/ARCHITECTURE.md#L497) | 180 个点 / 21 个模块 | 202 个点 / 26 个模块（ctx 守卫现算） |

`manifest.json` 的 DEBT-003 已经承认过这件事，但数字又漂了一轮。既然事实归 codegraph，文档最稳的写法是只写「见 `codegraph.json#stats`」，不写数字；至少不要写会随模块拆分变化的数字。

### A4（P2）`check_data_pack.py` 自身有一条结构性假红

[check_data_pack.py:43](tests/check_data_pack.py#L43) 把 `vocab_user.db` / `translation_tm.db` 当成「必须在 `data/` 里的用户库」，[check_data_pack.py:144](tests/check_data_pack.py#L144) 的 `expected = wl | USER_DBS` 因此要求 `data/` 同时有 9 个只读库 + 2 个用户库。但 V11.77 起两个用户库默认落在 `paths.user_db()`（[paths.py:205](web_service/paths.py#L205)、[tm_store.py:158](web_service/tm_store.py#L158)、[vocab_sync.py:71](web_service/vocab_sync.py#L71)），`data/` 只是 legacy 迁移来源。**任何干净树都过不了这一条**，它已经不是在防回归，而是在制造噪音。

---

## 2. 数据重建：两个会污染主库的系统性缺陷

> 这一节的所有数字都是只读复算：`data/sources/*`、`data/unified_index_v2/index_meta.json`、`data/unified_db/vocabulary.db`。没有改数据。

### B1（P0）OEWN 词级指针只解码 target 半段，source 半段被丢弃

WNDB 指针的第 4 段 `source/target` 是 4 位十六进制：前 2 位是源 lemma 序号、后 2 位是目标 lemma 序号（1-based）。[convert_oewn_to_wordnet_jsonl.py:204](data_processing/convert_oewn_to_wordnet_jsonl.py#L204) 只取了后两半：

```python
204: if src_tgt and src_tgt != '0000':
206:     tgt_idx = int(src_tgt[-2:], 16)          # 只解码 target
212: for w in words:                            # ← 仍然给源 synset 的每个 lemma 都挂
215:     ... e['relations'][field].add(t)
```

即：只把**目标**收窄到一个 lemma，**源**仍然摊到整个 synset。真实数据里非常容易构造:

- `data.adj` 的 synset `{abaxial, dorsal}` 有一条 `!` 指针，`src_tgt=0101`，目标是 `{adaxial, ventral}` 的第 1 个 lemma。
- 正确结果：`abaxial → adaxial`。
- 当前代码会给 `abaxial` 与 `dorsal` **都**挂 `adaxial`。主库里已实测存在 `dorsal → adaxial`（`SELECT COUNT(*)` = 1），而 `dorsal` 的真反义是 `ventral` —— 这是假关系。

规模复算（直接解析 ZIP 的 4 个 `data.*`）：

```
synsets 107,519
word-level ptrs 103,373
落在多 lemma 源 synset 上的 68,418
按源数据应只挂一次、当前会多挂的 (lemma×target) 归因 177,485
```

177,485 是「未去重的额外归因」，落库时会被 `(word,target,type)` 去重，所以主库不会多 17 万行；但**污染面是真实存在的**，尤其是反义/派生这两类点对点关系。这个 bug 会同时影响 `wordnet.jsonl`、主库 `relations`、AI 上下文和前端图谱。

修复：解码 `src_tgt[:2]`，只对 `words[src_idx - 1]` 挂这条关系；再补一条守卫用例（就用 `{abaxial, dorsal}` 这个真实 synset，断言 `dorsal` 没有 `adaxial`）。

### B2（P0）kaikki 链接标题正则漏掉 63.6% 的语言

[build_etymology_db_from_kaikki.py:45](data_processing/build_etymology_db_from_kaikki.py#L45)：

```python
45: LINK_TITLE_RE = re.compile(r'^[^#]+#([^:]+):')
```

它要求语言名后面必须有一个 `:`。但 kaikki 的真实标题是 `dictio#Latin`、`-tio#Latin`、`dixionare#Middle_English` —— **没有冒号**。实测（前 30 万行）：

```
links 1,048,410
empty language 666,762 = 63.6%
samples ['-tio#Latin', 'dictio#Latin', '-arium#Latin', 'dictio#Latin', ...]
```

落到产物上更严重（`data/sources/etymology_db.jsonl` 前 5 万行）：

```
relations 196,363；related_language 为空 134,284（68.4%）
有关系的条目 47,753；language_chain 为空 39,120（81.9%）
```

`language_chain` / `origin_language` 空掉的后果：AI 的【词源链】段没有「涉及语言」「直接来源」，前端 `origin` 面板也拿不到跨语言来源。这不是「少一个字段」，而是这个产品最核心的词源叙事被系统性削掉。

修复：`r'^[^#]+#([^:]+)(?::|$)'`（或 `re.match(r'^[^#]+#([^:#]+)', title)`），重建 `etymology_db.jsonl` 与主库；加一条守卫：`etymology_db.jsonl` 抽样 10 万行，`related_language` 非空率不得低于某个实测阈值（当前 31.6%，修后应显著上升）。

### B3（P1）模板参数把 `-` 和 `<id:…>` 当词素

[build_unified_index_v2.py:413](data_processing/build_unified_index_v2.py#L413)（以及 `build_etymology_db_from_kaikki.py:108` 的同一启发式）只判断 `'*' in arg or '-' in arg`，于是模板里的占位符、连接符、`<id:…>` 标记全成了词素：

```
relations WHERE target = '-'                   16,504
relations WHERE target LIKE '%<id:%'           19,373
样本：cat → '-'，nonsense → 'non-<id:not>'，
      encyclopedia → 'la-new:encyclopaedīa<id:encyclopedia>'
```

这些是真实的图节点与 AI 上下文文本。`cat` 的「词素切分」里出现一个 `-`，`nonsense` 里出现 `non-<id:not>`，属于必须清洗的脏数据。

修复：在 `_add_relation` 前统一清洗（剥 `<id:…>` / `lang:` 包装、拒绝 `-` 单字符、拒绝纯占位符），并加一条护栏断言：`target` 不允许等于 `-`、不允许含 `<id:`。

### I1（P2）`index_meta.relation_types` 把去重掉的关系也计数

[build_unified_index_v2.py:358](data_processing/build_unified_index_v2.py#L358) 的 `self.stats[relation_type] += 1` 在 `if not source_exists` 块**之外**：同一 `(word,target,type)` 被多源重复命中时，关系只保留一次，统计却每次都加。

实测：

```
total_relations = 4,787,264
Σ relation_types = 5,323,326   → 多报 536,062（11.2%）
morphophonology: meta 523,062 / DB 199,320（2.6×）
inflection:      meta 1,164,311 / DB 1,036,157
etymology_relation: meta 1,629,943 / DB 1,586,406
```

单源（wordnet）几乎精确（0.98~0.99），多源（kaikki + etymology_db）偏差最大，正好印证机制。`index_meta` 是给人看覆盖率的，多报 11% 会让「哪些关系类型值得继续补」判断失真。

修复：只在真正 append 到 `relations[key]['sources']` 时计数，或在收尾时从 `relations` 重新统计。

### I2（P2）`build_unified_db.py` 非幂等

[build_unified_db.py:57](data_processing/build_unified_db.py#L57) 全是 `CREATE TABLE IF NOT EXISTS`，全文没有 `DELETE FROM` / `DROP TABLE`，且每 1 万行 `commit()`（[build_unified_db.py:197](data_processing/build_unified_db.py#L197)）。对已存在的 `--output` 再跑一次，`words` / `relations` 会**翻倍**；中途失败则留下一个永久半成品库。

这次重建因为输出路径是新建的，没有暴露；但 `--apply` 的语义应该是可重复执行。修复：写 `<out>.tmp` 后 `os.replace`，或在一个事务里先清三张表。

### I3（P3）PMI 用常量窗口，不用 `--window`

[build_collocations.py:270](data_processing/build_collocations.py#L270)：

```python
270: rows.append((a, side, b, c, bc.pmi(c, freq[a], freq[b], n_tok, WINDOW), pb, ...))
```

`build_rows(data, min_count)` 不接收 window；而计数阶段用的是 `--window`（[build_collocations.py:336](data_processing/build_collocations.py#L336)），`meta.window` 也写的是 CLI 值（[build_collocations.py:307](data_processing/build_collocations.py#L307)）。只要用户传 `--window 6`，库里 `count` 是 ±6 窗口的，`pmi` 仍按 `WINDOW=4` 算，且 `meta` 声称是 6。默认值下无差异，非默认值下整库 PMI 都错。

### I4（P3）`backfill_sense_tags.py` 默认路径失效

[backfill_sense_tags.py:74](data_processing/backfill_sense_tags.py#L74) 默认源是 `data/sources/wiktionary/kaikki.org-dictionary-English.jsonl`，该目录不存在；真实文件在 `data/sources/kaikki.org-dictionary-English.jsonl`。按文件头/docstring 直接运行会在 [backfill_sense_tags.py:389](data_processing/backfill_sense_tags.py#L389) 报「kaikki 源不存在」，必须显式 `--src`。这次重建是显式传的，所以没暴露。

### I5（P3）`forms`/`derived` 被写进 `morphemes`/`cognates` 两列

[build_unified_db.py:185](data_processing/build_unified_db.py#L185)：

```python
185: json.dumps(r.get('forms', [])), json.dumps(r.get('derived', [])),
```

对应列名是 `morphemes` / `cognates`。实测 `dictionary` 的 `morphemes` 是 `[{"form":"dictionaries","tags":["plural"]}]`（屈折形式），`cognates` 是 `[{"word":"anagram dictionary"}]`（派生词）。API 在 [query_graph.py:237](web_service/query_graph.py#L237) 原样下发。AI 的【词素切分】因为要求带 `type` 会过滤掉这些，所以当前影响有限；但 API 语义是错的，任何新消费者都会踩。

---

## 3. 后端运行时

> 本节 C1/C2/G3/G6/G8 与坏输入 500 均已用真实主库 + Flask `test_client` 实测；G4 因未登录先返回 401，形状问题为静态确认；连接泄漏、计数器、Session 为静态确认。

### C1（P1）图谱接口参数不校验，坏输入直接 500

[routes/graph.py:31](web_service/routes/graph.py#L31) / [routes/graph.py:45-47](web_service/routes/graph.py#L45)：

```python
31: max_nodes = int(request.args.get('max_nodes', 50))
45: max_depth = int(request.args.get('max_depth', 3))
```

实测：

```
GET /api/word/happy/network?max_nodes=abc        -> 500（ValueError）
GET /api/word/happy/full_network?max_depth=abc   -> 500（ValueError）
```

`/api/search` 已经用 `prefix_search.clamp_limit` 收口（[word.py:55](web_service/routes/word.py#L55)），三个网络接口没有。同时 `max_depth` / `max_breadth` / `max_nodes` 都没有上界：`full_network?max_nodes=100000000&max_depth=5` 会把每个节点最多 30 个邻居的 BFS 一直扩展，单请求可占住一个线程很久。

修复：照 `prefix_search.clamp_limit` 写一个 `_int_arg(name, default, lo, hi)`（`/cooccurrence` 里已有同款，见 [word.py:172](web_service/routes/word.py#L172)），三个参数都夹取。

### C2（P1）`query_full_network` 不遵守 `max_nodes`

[query_graph.py:818](web_service/query_graph.py#L818)：

```python
818: while queue and len(nodes) < max_nodes:
...
852: top_rows = scored_rows[:max_breadth]
854: for score, row, sources in top_rows:
856:     if target and target not in visited:
860:         nodes[target] = {...}          # ← 内层不再判 len(nodes) < max_nodes
```

上限只在循环入口判一次，内层一次就把 `max_breadth` 个邻居全加进去。实测：

```
GET /api/word/happy/full_network?max_nodes=2&max_depth=1
-> node_count 31 / edge_count 30 / truncated true
```

传 2 返回 31，参数语义失效。若调用方用小 `max_nodes` 做「轻量预览」，会得到比预期大一个数量级的结果。修复：内层 `for` 里加 `if len(nodes) >= max_nodes: truncated = True; break`。

### G1（P2）ImportError 降级分支里的 `logger` 未定义

[web_api.py:186](web_service/web_api.py#L186) 与 [web_api.py:207](web_service/web_api.py#L207)：

```python
except ImportError as _e:
    ...
    logger.warning('vocab_sync 模块未加载（%s），单词本将只存本地', _e)
```

`web_api.py` 全文没有 `logger = ...`（已用 `'logger' in vars(web_api)` 实测为 `False`）。正常路径不会执行这两行，所以一直没炸；一旦 `vocab_sync` / `word_family` 真的导入失败（缺依赖、循环导入、文件损坏），本意是「优雅降级」，实际会抛 `NameError`，把整个服务启动打断。

修复：改用 `app.logger.warning(...)`（`app` 已在作用域内），或补 `logger = logging.getLogger(__name__)`。

### G2（P2）5 个 handler 的连接不在 `finally` 关闭

[word.py:75-79](web_service/routes/word.py#L75)、[word.py:94-96](web_service/routes/word.py#L94)、[word.py:104-106](web_service/routes/word.py#L104)、[graph.py:34-36](web_service/routes/graph.py#L34)、[graph.py:50-58](web_service/routes/graph.py#L50) 都是：

```python
conn = get_db()
metadata = query_word_metadata(conn, word)
...
conn.close()
```

只要查询层抛异常（缺表、密文库无 key、SQL 错误），`close()` 被跳过。主库是 4.2GB，连接本身不便宜；反复 500 会积累句柄，最终表现为「服务越跑越慢 / 打不开库」。同文件的 `api_search`（[word.py:60-64](web_service/routes/word.py#L60)）已经写对了 `try/finally`，说明规范存在，只是没覆盖全。

修复：统一 `try: ... finally: conn.close()`，或给 `db_session` 加 `teardown_appcontext` 注册（Flask 标准做法），从根上保证每请求关闭。

### G3（P2）`/api/stats` 的日志路径与反馈接口的 `makedirs('logs')` 是 V11.77 的漏网

- [web_api.py:468](web_service/web_api.py#L468)：`'log_file': os.path.join('logs', f'app_{...}.log')`。V11.77 起真实日志在 `paths.log_dir()`（`%LOCALAPPDATA%\EtymologyRAG\logs`），这里仍返回 CWD 相对路径。实测 `/api/stats` 返回 `logs\app_20261126.log`，按这个路径去找日志会扑空。
- [routes/app.py:211](web_service/routes/app.py#L211)：`os.makedirs('logs', exist_ok=True)` 仍在，而 `FEEDBACK_FILE` 已经在 `paths.log_dir()`（[routes/app.py:182](web_service/routes/app.py#L182)）。这行会在 CWD 造一个无用的 `logs/`；装进 `Program Files` 时还可能因无权限直接 500，反而让「反馈」这个最需要可用的功能挂掉。

### E1（P1）`POST /api/ai/config` 把 CLI key 写盘

[routes/ai_routes.py:206-209](web_service/routes/ai_routes.py#L206)：

```python
if body.get('persist', True):
    saved_to = ai_config.save_config(new_cfg, state.ai_config_path, persist_key=True)
```

`save_config` 的契约是「`persist_key` 默认 False，`--ai-key` 那种一次性覆盖不持久化」([ai/config.py:277](web_service/ai/config.py#L277))。但这里**无条件**传 True，而 `new_cfg = state.ai_config.copy()` 仍带着 CLI 传入的 `online_key`。实测：以 `online_key='sk-cli-secret'` 启动，POST 一次 `{"mode":"local"}`，落盘文件里出现 `"api_key": "sk-cli-secret"`。

也就是说，用户只是改一下模式，就把命令行里的临时 key 永久写进了 `ai.json`。这与「key 只写不读、只有用户明确保存才落盘」的设计相反，属于隐私/安全层面的意外持久化。

修复：`persist_key=bool(body.get('persist_key') or online.get('api_key') or body.get('clear_key'))`，或从 `origins['online_key']` 判断来源。

### G4（P2）`vocab_sync` 同步接口不校验 JSON 形状

[vocab_sync.py:298-304](web_service/vocab_sync.py#L298)：

```python
decks = data.get('decks') or {}
...
for did, d in decks.items():
```

- `{"decks": [1,2]}` → `AttributeError: 'list' object has no attribute 'items'` → 500。
- `{"decks": {"d": {"planDays": "abc"}}}` → `int('abc')` ValueError → 500。
- `{"words": {"w": {"reviewCount": "x"}}}` 同理。

只有 `settings` 的合并有 `try/except`（[vocab_sync.py:343-353](web_service/vocab_sync.py#L343)），decks/words 没有。一次坏请求会丢掉整次同步（虽然事务会回滚，但客户端拿不到「哪条坏了」）。本机未登录时这两个用例先返回 401，登录后才会走到上面的形状问题；这是静态确认。前端是自家代码，正常不会发坏形状，但这是「本地 API 也是 API」的边界。

修复：三个 map 都做 `isinstance(..., dict)` 检查，`int()` 用 `_safe_int(v, default)` 包一层，坏输入返回 400 + 字段名。

### G5（P2）`/api/ask` 把 DB 错误当「词不在库里」

[ai_helper.py:1223-1228](web_service/ai_helper.py#L1223) 捕获查询异常后返回 `{'word': word, 'error': str(e)}`；[ai_helper.py:2103](web_service/ai_helper.py#L2103) 的 `build_context` 直接 `if not info or 'error' in info: continue`，既不记日志也不在响应里体现。

后果：缺表、密文库无 key、磁盘错误与「这个词真的不在 268 万词里」完全不可区分；`answer_available` 仍可能是 True，用户得到一段「库内没有该词」的 AI 回答，而真实原因是环境坏了。这个项目对「隐藏必报数」很执着，这里是一个反面例子。

修复：在 `info` 上保留错误原因并汇总到响应（如 `query_errors`），至少 `app.logger.warning` 一条；AI 侧对 `error` 词条不要当「无数据」静默跳过。

### G6（P2）`--family-db off` 被说成「词族索引尚未构建」

[word_family.py:524](web_service/word_family.py#L524) 的 `is_ready()` 把「关闭 / 路径不存在 / 表为空」压成一个 `False`；[word_family.py:1008](web_service/word_family.py#L1008) 的 `_not_ready()` 永远回「尚未构建 + 去跑 `--build`」。而 `--family-db off` 是用户**主动关**的，让他花 100 秒重建一个自己关掉的功能，正是 V11.60 已经修过的「被关掉不许说成没建」的反例。`/api/word-family/status` 也没有 `reason` 字段（只有 `db: null`）。

修复：`_not_ready()` 先判 `family_db_path() is None` → 503 + `reason: 'db-off'` + 「已关闭」；缺库才给 build 提示。status 同步加 `reason`。

### G7（P3）并发计数器与 Session

- `request_stats` 在 [web_api.py:320-347](web_service/web_api.py#L320) 无锁自增，`threaded=True` 下 `d[k] += 1` 会丢增量；而 [web_api.py:411](web_service/web_api.py#L411) 的 `conserved` 正拿它与加锁的账本对账，丢一次就永久 `False`。
- [ai/providers.py:132-155](web_service/ai/providers.py#L132) 每次 `_post`/`_get` 都 `requests.Session()` 且从不 `close()`；不复用连接池，句柄靠 GC。单次请求影响小，高频翻译时是纯浪费。

### G8（P3）坏 JSON / 非对象 body 返回 500 而非 400

已实测：

```
POST /api/translate {"text": 123}      -> 500（text.strip AttributeError）
POST /api/app/open-folder [1,2]        -> 500（list.get）
POST /api/app/consent [1,2]            -> 500（list.get）
POST /api/ask  body="{bad json"        -> 500（BadRequest 被 except Exception 吞成 500）
POST /api/ask  {"question": 42}        -> 500（int.strip）
```

`/api/ai/config` 已经做对了（`isinstance(body, dict)` + 400），其它 POST 应照抄。

---

## 4. SDD 管线：自洽 ≠ 有效

### D1（P1）SDD 契约与真实实现已漂移，且没有门禁把两者对上

`contract/etymology-api.json` 把 `MorphologyRequest.clientHint` 定义为 `maxLength: 32`，并写明「超过 32 字符必须拒绝而不是截断」；`delta/current.json` 的 `neg-001` 也要求 `clientHint` 超长返回 400。真实 handler [routes/ai_routes.py:71-90](web_service/routes/ai_routes.py#L71) 只读 `word`，**完全忽略 `clientHint`**。

实测（用假 `analyze_morphology` 桩，只为走到 handler 的主体）：

```
POST /api/analyze_morphology {"word":"happy","clientHint":"x"*40} -> 200
```

SDD 的 `verify` 仍然 PASS，因为它审计的是 `generated/` 下的桩文件，不审计 `web_service/`。于是出现一个很危险的组合：**管线说契约是语义真相，但真相和产品没有连接**。同样，`ErrorResponse` 要求 `ok` + `error`，真实 400/500 只回 `{"error": ...}`（[ai_routes.py:76-78](web_service/routes/ai_routes.py#L76)）。

修复方向（任一）：
1. 短期：把 `sdd_experiment` 的契约明确标为**样例/实验**，不要在任何交付文档里把它当产品契约；`verify` 输出加一行「未覆盖 web_service」。
2. 长期：给 SDD 加一个 `--target-real` 适配器，用 Flask `test_client` 真跑 delta 的验收用例；契约从 `route_contract.json` + 真实响应生成/比对，漂移即红。

### D2（P1）验收测试是空转的

[agent.py:89-95](sdd_experiment/sdd/agent.py#L89) 生成的 `test_accept_*`：

```python
def test_accept_neg_001() -> None:
    """negative: clientHint 超过 maxLength=32 时必须返回 400..."""
    payload = json.loads('{"clientHint": "...", "word": "happy"}')
    assert payload is not None, 'case neg-001'
    expected_status = 400
    assert isinstance(expected_status, int)
```

它只验证「输入能 json.loads」「400 是 int」，**从不调用接口、从不校验 `expect`**。所以 ACC-001（负向验收）与 ACC-002（验收落地）只能证明「存在一个同名函数」，不能证明行为。生成出来的 4 个用例里，`neg-001` 在真实服务上会返回 200，但测试照样绿。

这不是「实现写得不够好」，是判据选错了：如果目标是「规格到测试的机械追踪」，至少要生成「调用 + 断言状态码」的骨架，并把 `expect` 写进断言；否则 ACC-002 应该改名为「函数名存在性检查」，不要给它 `block` 的权重。

### D3（P2）语义 diff 漏判 `pattern` / `multipleOf` / `additionalProperties`

`normalize_schema()` 会保留 `pattern` / `multipleOf` / `additionalProperties`（[contract.py:13-24](sdd_experiment/sdd/contract.py#L13)），但 `_compare_schema()` 只比较 `minLength/minimum/exclusiveMinimum/minItems` 与 `maxLength/maximum/exclusiveMaximum/maxItems`（[diff.py:137-145](sdd_experiment/sdd/diff.py#L137)）。

实测：

```
schema 新增 pattern '^[a-z]+$'      -> []（零变更）
maxLength 100 -> 10                 -> breaking（正确）
```

新增 `pattern` 是明确的收窄（破坏性），却被判成「什么都没发生」；同理 `multipleOf`、`additionalProperties`。另外 `enum` 从「无」到「有」被判 `additive`（[diff.py:83-102](sdd_experiment/sdd/diff.py#L83)），实际是收窄，方向反了。

修复：逐键比较 `pattern` / `multipleOf` / `additionalProperties`；区分「enum 键不存在」与「enum 为空」，前者新增是 breaking。

### D4（P2）磁盘审计把扫描出的产物标成 `code`

[guard.py:150](sdd_experiment/sdd/guard.py#L150)：

```python
add(path.relative_to(config.root).as_posix(), by_path.get("", ""))
```

`by_path` 的键是相对路径，`""` 永远不在里面，所以第二个参数恒为 `""` → `kind_of("") == "code"`。实测用 `read_artifacts_from_disk` 扫 `generated/`：

```
test_accept_analyzeMorphology.py | code | ''     ← 应该是 test
analyzeMorphology.md             | code | ''     ← 应该是 doc
```

`collect_test_names()` 只看 `kind == "test"`，所以「不在 plan 里但真实存在」的验收测试不会被算进 ACC-002，可能产生假红/假绿。修复：`by_path.get(relative, "")`。

### D5（P2）`kind` 由 Agent 自报；`allow_exec` 对 CommandAgent 不生效

- [agent.py:241](sdd_experiment/sdd/agent.py#L241)：`kind=str(item.get("kind", "code"))`。`_schema_strict` 只检查 `artifact["kind"] == "model"`（[rules.py:233](sdd_experiment/sdd/rules.py#L233)）。一个「sloppy」的 command agent 把 model 文件标成 `code` 就能跳过 SCH-001。`kind` 应由 plan 的 `target_id` 推导，不能由被审对象自报。
- [agent.py:231-233](sdd_experiment/sdd/agent.py#L231) 的 `subprocess.run(..., shell=True)` 是无条件的；`allow_exec` 只在 [generator.py:184](sdd_experiment/sdd/generator.py#L184) 的 per-target 命令里检查，`agent.kind == "command"` 这条路径不受它约束。配置写了 `"allow_exec": false` 也不会拦住。

### D6（P3）用例名清洗两份实现

`AcceptanceCase.test_name()` 用 `ch.isalnum()`（[delta.py:29-31](sdd_experiment/sdd/delta.py#L29)），允许中文；`_acceptance_coverage` 用 `re.sub(r"[^A-Za-z0-9_]", "_")`（[rules.py:285](sdd_experiment/sdd/rules.py#L285)）。实测 `id='用例-1'`：

```
agent: test_accept_用例_1
rules: test_accept____1
```

中文 case id 会生成一个合法测试，但门禁找不到它，误报「用例没有对应测试」。要么统一成 ASCII slug，要么两边共用同一个函数。

---

## 5. 前端

### H1（P2）翻译缓存按 index 键、换词不失效旧请求

[translation-module.js:220](frontend/vue_latest/js/translation-module.js#L220) 用 `'def_' + index` 做键；[resetTranslation()](frontend/vue_latest/js/translation-module.js#L263) 只是把 `translatedDefs` 换成一个新对象：

```js
264: translatedDefs.value = {};
265: pendingDefs.value = {};
...
269: alwaysHidden.value = false;
```

`app.js:800-806` 在 `wordInfo` 已切到新词之后才 `resetDetailTranslation()` + `applyTranslateModeOnWordLoad()`；上一批请求仍在飞。任何晚到的 `.then` 会写进**新对象**的同名 key，于是旧词的中文出现在新词下面。词源更糟：`translatedEtymology` 只有一个槽（[translation-module.js:185](frontend/vue_latest/js/translation-module.js#L185)），A 的词源晚到会直接覆盖 B。

配套的 `pendingDefs` 清理（[translation-module.js:232-234](frontend/vue_latest/js/translation-module.js#L232)）也有同一问题：旧请求完成时 `delete pendingDefs.value[key]`，删掉的是新词刚设的 pending 标记，导致新词第一条释义从「翻译中…」变成空，并可能重复请求。

这是**拆分前就存在**的问题（`5496e01^` 的 `app.js` 同款代码），不是本次重构引入；但它确实是当前用户可见的 bug。修复：给请求带 `wordToken`（每次换词自增），回调里先比对 token；或者把缓存键改成 `word + ':' + index`。

（PATH 上没有 Node，未能用无头用例复现；以上为代码路径静态确认。）

### H2（P3）超过 20 条的例句永远「翻译中…」

[translation-module.js:149](frontend/vue_latest/js/translation-module.js#L149) 最多翻 `EX_TRANSLATE_LIMIT = 20` 条；[app.js:743-746](frontend/vue_latest/js/app.js#L743) 展开后渲染**全部**例句；[index.html:462-466](frontend/vue_latest/index.html#L462) 把「没有译文」一律显示成「翻译中…」。第 21 条起既不会被请求，也没有失败标记，点击重试也无效（`retryFailedTranslations` 只处理失败标记）。需要某个词有超过 20 条例句才会触发；PATH 上没有 Node，未做运行时复现（静态确认）。

### H3（P3）筛选到 0 条时，整个关系区块连「清空筛选」一起消失

[index.html:1221](frontend/vue_latest/index.html#L1221) 用 `v-if="relationsCount > 0"` 包住整个关系区块；`relationsCount` 来自**筛选后**的 `filteredRelationItems`（[relation-module.js:234-242](frontend/vue_latest/js/relation-module.js#L234)、[relation-module.js:299-307](frontend/vue_latest/js/relation-module.js#L299)）。当 source 与 slot 的 AND 组合命中 0 条时，区块消失，里面的「清空筛选」按钮（[index.html:1235-1239](frontend/vue_latest/index.html#L1235)）也一起没了。用户只能去左侧栏取消勾选（那里按未筛选的 `relationItems.length` 判断），否则状态会一直保留（静态确认）。

---

## 6. 验证矩阵（本次实跑）

| 判据 | 命令 | 结果 |
|---|---|---|
| 架构门禁 | `tests/check_architecture.py` | **rc=1**：ARCH-010/011/013 红，warn 9（前端 fetch 旧账） |
| ctx 契约 | `tests/check_ctx_contract.py` | **rc=1**：11 FAIL（1 提供方 + 10 依赖面） |
| 路由契约 | `tests/check_route_table.py` | rc=0：41 条与冻结契约零差异，与 codegraph 互校一致 |
| schema 契约 | `tests/check_schema_contract.py` | rc=0：9 库 / 33 表 / 39 方言变体；SC-05 建表逐列一致 |
| 重建契约 | `tests/check_rebuild_contract.py` | rc=0：9 库独立、联邦只存引用、两份规则 JSON 一致 |
| 状态归属 | `tests/check_state_ownership.py` | rc=0：状态只有一份、旧写法穿透、无裸名 |
| 版本同步 | `tests/check_version_sync.py` | rc=0：PASS 45 / FAIL 0 |
| 密钥/路径 | `tests/check_secrets.py` / `tests/check_paths.py` | rc=0：PASS 4/0、PASS 40/0 |
| 词库/源指纹 | `tools/fetch_sources.py --check` | rc=0：12/12 一致 |
| 词库包 | `tests/check_data_pack.py` | **rc=1**：3 FAIL（§1.8 结构性假红；缺 `word_family.db`；缺 `DATA_VERSION.json`） |
| 防御层 | `tests/check_defense.py` | **rc=1**：3 FAIL，全部是「找不到 node」（环境） |
| SDD 单测 | `unittest discover -s sdd/tests` | 49 passed（pytest 未装，改用 unittest） |
| SDD 门禁 | `python -m sdd.cli preflight` / `verify` / `check` | 全部 PASS（但它审计的是 `generated/`） |
| 前端无头 | `node tests/verify_frontend_headless.js` | **未执行**：PATH 上没有 Node |
| 主库实况 | 只读 SQL | words 2,300,362 / relations 4,787,264 / categories 5,004,732 / sense_tags 1,071,820 |
| 主库校验 | `db_guard.validate()` | `(True, '2300362 行')` |
| 重复关系 | 只读 SQL | `(word,target,relation_type)` 重复组 = 0；空 target / 空 sources = 0 |
| 接口冒烟 | Flask `test_client` | `/api/word/happy` 200；`/api/search` 200；`/api/word-family/status` 200 |

**这些「通过」能证明什么、不能证明什么**：路由/schema/状态/版本这些结构性契约是真的过了；但它们不证明数据语义正确（B1/B2 就是在「所有守卫都绿」的树里跑出来的产物），也不证明 SDD 的产物可用。

---

## 7. 建议的修复顺序

### 第 1 批（P0，重建/发布前必须做）

1. 重生成 `architecture/codegraph.json` + `architecture/architecture.png`，跑 `check_architecture.py` 归零；把「提交前 `build_codegraph.py --check`」加入门禁（当前仓库无 CI / 无 hooks，这是根因）。
2. 修 OEWN `src_tgt` 源半段，重建 `wordnet.jsonl` → `unified_index_v2` → 主库；补一条真实 synset 守卫（`{abaxial, dorsal}`）。
3. 修 kaikki `LINK_TITLE_RE`，重建 `etymology_db.jsonl` → 主库；补语言非空率守卫。

### 第 2 批（P1，功能/契约）

4. `measure_ctx_surface.py --freeze` 并人工复核 11 条依赖变化；`chk_delegated()` 改成真跑委托守卫。
5. 图谱接口参数夹取 + `query_full_network` 内层 `max_nodes` 检查。
6. `POST /api/ai/config` 的 `persist_key` 按来源判断；补一条「CLI key 不落盘」用例。
7. SDD：把 `sdd_experiment` 标为实验；若继续用，给验收测试生成「调用 + 断言 expect」的骨架，并加真实 handler 适配器。
8. 构建 `data/word_family.db`（或把它从打包白名单移除并明确「运行时生成」）；生成 `DATA_VERSION.json`。

### 第 3 批（P2，健壮性）

9. `logger`、连接 `try/finally`、`/api/stats` 日志路径、`makedirs('logs')`。
10. `vocab_sync` 形状校验、`ask` 的 DB 错误透出、`family-db off` 的 reason、坏 JSON 400。
11. SDD `diff` 的 `pattern`/`multipleOf`/`additionalProperties`、`guard.py` 的 `by_path`、`kind` 由 plan 推导、`allow_exec` 对 CommandAgent 生效。
12. 前端翻译请求 token / key 加词前缀。

### 第 4 批（P3，清理）

13. `check_data_pack` §1.8 去掉 `USER_DBS`；`build_unified_db` 幂等；PMI window；`backfill_sense_tags` 默认路径；`forms/derived` 列名；`index_meta` 统计；`request_stats` 锁；Session 复用；文档数字。

> 仓库自 V11.121 起冻结（AGENTS.md §0）。以上任何改动都要先在 `docs/HANDOFF.md` 写解冻记录，再按「一次最多 5 个文件」的老规矩拆批。

---

## 8. 附录：本次用到的可复算命令

```powershell
# 架构与契约
venv\Scripts\python.exe tests\check_architecture.py
venv\Scripts\python.exe tools\build_codegraph.py --check
venv\Scripts\python.exe tests\check_ctx_contract.py
venv\Scripts\python.exe tests\check_route_table.py
venv\Scripts\python.exe tests\check_schema_contract.py
venv\Scripts\python.exe tests\check_rebuild_contract.py
venv\Scripts\python.exe tests\check_state_ownership.py
venv\Scripts\python.exe tools\fetch_sources.py --check

# SDD
cd sdd_experiment
..\venv\Scripts\python.exe -m unittest discover -s sdd/tests -t .
..\venv\Scripts\python.exe -m sdd.cli preflight
..\venv\Scripts\python.exe -m sdd.cli verify

# 主库只读复核
venv\Scripts\python.exe -c "import sys;sys.path.insert(0,'web_service');import db_guard;print(db_guard.validate('data/unified_db/vocabulary.db'))"
```

报告中的每个数字都来自上述命令或等价的一次性只读探针；探针文件已删除，未留在仓库。
