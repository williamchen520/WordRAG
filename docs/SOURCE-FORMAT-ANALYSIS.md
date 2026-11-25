# 九个源数据的实测格式分析与解析器改写清单

- 日期：2026-11-25
- 对象：`D:\WordRAG\data\sources\` 下九个已下载文件（3,969,425,983 B，另有 `SHA256SUMS` 5,007 B）
- 方法：**直接读真文件取样/全量统计**，不从 `REBUILD-DOWNLOAD.md` 或旧文档抄格式。
  kaikki 取前 20,001 行做键频次统计；ECDICT / SentiWordNet / CMUdict / UniMorph 全量扫；
  ZIP 用 `zipfile` 直接读条目（**不解压**，遵守下载清单 §0）。
- 校验前置：九个字节数与 sha256 已逐一对上 `SOURCES-FINGERPRINTS.md`，
  并落地 `architecture/sources.lock.json`（`--check` 9/9 OK）。

---

## 一、逐源实测格式

### 1 kaikki 英语 Wiktionary（3,431,211,190 B / 1,499,161 行）

一行一个完整 JSON 对象，**UTF-8、每行以 `\n` 结尾、末字节 0x0A**。
前 20,001 行的顶层键频次（`/` 后是值类型）：

| 键 | 出现 | 类型 | 结构 |
|---|---:|---|---|
| `word` / `pos` / `lang` / `lang_code` | 20,000 | str | 词条标识 |
| `senses` | 20,000 | list | **嵌套**：`glosses[]` / `raw_glosses[]` / `examples[]`（`text`/`ref`）/ `links[][]` / `tags[]` / `categories[]` / `translations[]` / `synonyms[]` / `topics[]` / `wikidata` / `senseid` / `attestations[]` |
| `head_templates` | 19,916 | list | `name` / `args{}` / `expansion` |
| `sounds` | 17,090 | list | **注意键名是 `sounds`，不是 `pronunciations`** |
| `etymology_text` | 16,598 | str | 词源全文（多行文本） |
| `etymology_links` | 16,128 | list | `[词形, 维基标题]` 二元组 |
| `etymology_templates` | 15,782 | list | `name` / `args{}` |
| `forms` | 15,494 | list | `form` / `tags[]` |
| `derived` / `related` / `descendants` | 6,711 / 3,801 / 1,591 | list | 嵌套对象（含 `lang` / `lang_code` / `word` / `roman` / `raw_tags[]`） |
| `etymology_number` | 6,586 | str | 同词多词源的编号 |
| `hyphenations` / `translations` / `synonyms` / `antonyms` | 4,522 / 2,029 / 2,005 / 1,156 | list | 嵌套 |
| `hypernyms` / `hyponyms` / `categories` / `wikipedia` | 1,132 / 1,132 / 800 / 1,512 | list | 嵌套 |

首条记录 `dictionary`：`pos=noun`、`senses=6`、`forms=[{form:dictionaries,tags:[plural]},…]`、
`descendants[].{lang,lang_code,word,roman,raw_tags}`、`etymology_links[][2]`、
`etymology_text` 是一整段带 `\n` 的谱系文本。

**结论：这是嵌套 JSON，不是扁平词典。** 任何「取首个 gloss 当 definition、其余丢掉」的
适配器都会丢掉绝大多数结构。

### 2 ECDICT（66,009,548 B / 770,611 数据行 + 1 表头）

标准 CSV，**13 列**：`word,phonetic,definition,translation,pos,collins,oxford,tag,bnc,frq,exchange,detail,audio`。
全量 770,611 行**列数全为 13**，用 `csv.reader` 读无坏行。

- 换行是**字面量 `\n`（反斜杠+n）**，不是真实换行：96,760 行的 `definition` / `translation`
  里含它，一行 CSV 里塞了多条义项。全量扫描 **0 行含真实 `\n`**。
- `detail` 列 770,610 行为空，仅 1 行是字符串 `""` —— **不是 JSON**，别按 JSON 解。
- `exchange` 是 `key:value` 用 `/` 连接：全量键频次
  `0:58,625 / 1:58,625 / s:33,581 / i:12,660 / p:11,717 / d:11,260 / 3:8,727 / r:713 / t:508 / f:5`。
  `0:`（原形指针）与 `1:`（变形类型）是元数据，不是屈折边。
- `phonetic` 有前导 `'`（重音符号，不是引号）与被 `"` / `[]` 包裹的 23 条脏串。

### 3 OEWN 2025（9,618,697 B，ZIP 13 条目）

ZIP 内是 `oewn2025/` 前缀的 **WNDB（WordNet 3.0 数据库格式）** 文件：
`data.{noun,verb,adj,adv}`、`index.{noun,verb,adj,adv,sense}`、`*.exc`。

- `data.noun` 共 71,895 行，其中 **前 101 行是带行号的许可证抬头**
  （`  1 This software and database is being provided ...`），之后 71,794 行才是数据。
  `index.sense` **没有**抬头，第一行就是数据。
- 数据行：`8 位 offset | lex_filenum | ss_type | 2 位十六进制 w_cnt | [word lex_id]×w_cnt
  | 3 位十进制 p_cnt | 4 元组指针×p_cnt | … | \`|\` gloss`。
  实测首行：`00001740 03 n 01 entity 0 003 ~ 00001930 n 0000 ~ ... | that which is perceived ...`
- `index.sense` 行：`lemma%ss_type:lex_filenum:lex_id:head:head_id  offset  sense_no  tag_cnt`，
  lemma 里撇号转义成 `-apos-`、空格是 `_`。

### 4 SentiWordNet 3.0（13,590,743 B / 117,686 行）

**26 行 `#` 注释 + 117,660 行数据**，全部 6 列（`\t` 分隔，无变长）：
`POS \t 8 位 synset offset \t PosScore \t NegScore \t SynsetTerms \t Gloss`。

首行数据：`a | 00001740 | 0.125 | 0 | able#1 | (usually followed by ...)`。
`SynsetTerms` 是**空格分隔的 `词形#义项序号` 列表**（一个 synset 可含多个词）；
`Gloss` 里含分号与双引号，不能按 `;` 切。

### 5 CMUdict（3,618,488 B / 135,166 行）

**单空格分隔**：`word PHONEME PHONEME ...`（不是两个空格）。
全量实测：**69 种** ARPAbet 音素 token、9,114 条 `word(n)` 变体、22 行行内 `#` 注释、
**0 行 `;;;` 抬头**、0 行无音素。词形全小写，允许 `' - .`。
变体样例：`a(2) EY1`。

### 6 OANC 1.0.1（334,161,342 B，ZIP 62,149 条目）

| 扩展名 | 数量 |
|---|---:|
| `.xml` | 44,120 |
| `.anc` | 9,072 |
| `.txt` | 8,826 |
| 目录 / `.bak` / `.jar` | 124 / 6 / 1 |

语料文档是 `OANC/data/<mode>/<genre>/.../*.txt`，配套 `-hepple.xml`（词形/词性/偏移）与
`-s.xml`（句子边界）。`.txt` 是带缩进的原始转写文本，不是分词结果。
`web_service/brown_corpus.py` 的 `iter_sentences_oanc()` **已实现这套读法**（`zipfile` 直读、
字符偏移、PTB→Brown 标签映射），默认路径就是 `data/sources/OANC-1.0.1-UTF8.zip`。

### 7 MASC 3.0.0（36,358,521 B，ZIP 4,525 条目）

| 扩展名 | 数量 |
|---|---:|
| `.xml` / `.txt` / `.hdr` / `.gz` / `.mrg` | 3,171 / 395 / 392 / 198 / 64 |

語料是 `MASC-3.0.0/data/.../*.txt` + GrAF  standoff XML
（`-s.xml` / `-penn.xml` / `-ptb.xml` / `-nc.xml` / `-ne.xml` …），
与 OANC 的 XCES `-hepple.xml` **不是同一套标注格式**。
`brown_corpus.py` 目前**没有 MASC 读取器** —— 这是真实缺口，不假装能跑。

### 8 UniMorph eng（18,022,905 B / 652,477 行）

严格 **3 列 TSV**：`lemma \t form \t 特征束`，全量 652,477 行列数全为 3。
特征束以 `;` 分隔，但**原子里带 `.` 和 `+`**，全量只有 **13 种**原子：

| 原子 | 次数 | 原子 | 次数 |
|---|---:|---|---:|
| `N` | 388,563 | `V.PTCP` | 47,834 |
| `SG` | 287,165 | `NFIN` | 31,848 |
| `ADJ` | 136,400 | `IMP+SBJV` | 31,848 |
| `V` | 127,514 | `3` | 23,916 |
| `PL` | 125,314 | `CMPR` | 2,008 |
| `PRS` | 47,834 | `SPRL` | 2,008 |
| `PST` | 47,832 | | |

样例：`microtome → microtomes → N;PL`、`microtome → microtoming → V;V.PTCP;PRS`、
`microtome → microtomed → V;V.PTCP;PST`。
**`V.PTCP` 是一个整体原子，不是 `V` + `PTCP`**；`IMP+SBJV` 同理。

### 9 wordfreq 3.1.1 wheel（56,834,549 B，ZIP 80 条目）

`wordfreq-3.1.1-py3-none-any.whl` 内 **64 个** `wordfreq/data/*.msgpack.gz`
（含 `large_en.msgpack.gz`、`small_en.msgpack.gz`、`jieba_zh.txt` 等）。
词频数据是 **gzip 压缩的 MessagePack**，需 `msgpack` 解包；本机系统 Python 未装 `msgpack`
（实测 `ModuleNotFoundError`），须进 D 盘 venv 安装。

---

## 二、源 → 解析器映射与错位清单

| 源 | 对应解析器 | 现状 | 需要改什么 |
|---|---|---|---|
| kaikki | `build_etymology_db_from_kaikki.py` | 默认 `--kaikki data/sources/**wiktionary/**kaikki…jsonl`（**文件不存在**）；输出只留首个 gloss + 词源关系 + 词素，`senses/forms/sounds/descendants/translations/...` 全丢 | ① 默认路径改到 `data/sources/` 根；② 输出保留完整嵌套结构 |
| kaikki | `extract_kaikki_relations.py` | `--input` 必填，无默认值 | 加默认值，便于干跑 |
| kaikki | `build_unified_db.py` / `build_unified_index*.py` | `--kaikki ./data/sources/kaikki…jsonl`，**路径已对** | 不动 |
| ECDICT | `build_ecdict.py` | 路径对、`csv.reader` 对、`exchange` 拆边逻辑对；但 `definition`/`translation` 被压成单个字符串，`exchange` 原始结构丢弃 | 保留义项数组与原始 exchange 映射 |
| OEWN | `build_oewn.py` | `--oewn` 默认是**解压后的目录** `data/sources/oewn2025/`，但下载清单明令**不要解压**；`read_data_file()` 只吃本地路径 | 支持直接读 ZIP 条目（不解压），目录方式保留兼容 |
| SentiWordNet | `build_polarity.py` | 路径对、6 列解析对、注释/坏行报数齐全；但 synset 的 `POS/offset/Gloss/多词 SynsetTerms` 聚合后全丢 | 保留 synset 级结构 |
| CMUdict | `build_cmudict.py` | **路径与解析都对**（`s.split()` 正好吃单空格，`#` 注释 22 行、`(n)` 变体 9,114 条、69 音素的口径与实测完全一致） | 保留音素序列结构；不改动既有判据 |
| OANC | `build_collocations.py` + `web_service/brown_corpus.py` | OANC 读取器**已能直读 ZIP**；但 `corpora_factory()` **无条件把 Brown 塞进第一支**，而 `data/sources/brown.zip` 未下载 → 干跑必崩 | 加 `--no-brown`，`--oanc` 默认指向真实 ZIP |
| MASC | 同上 | **无 MASC 读取器**（GrAF 与 XCES 不同） | 本轮如实登记缺口，不伪造通过 |
| UniMorph | `convert_unimorph_to_jsonl.py` | 默认 `data/sources/**unimorph/eng.tsv**（不存在）；`EXACT_MAP` 里 `frozenset(['V','V;PTCP'.split(';')[0],'PRS'])` 等于 `{'V','PRS'}`（**写错的启发式**）；映射表缺 `V.PTCP` / `NFIN` / `IMP+SBJV`；聚合后 `schemas` 只留前 5 个并用 `\|` 拼成字符串 | ① 路径；② 按 13 个真实原子重写映射；③ 保留完整特征束结构 |
| wordfreq | `build_wordfreq.py` | 只认 `pip install --target /tmp/wf` 后 `import wordfreq`；**下载产物是 wheel，不是安装目录** | 支持直接读 wheel 内 msgpack.gz，保留 `词形→频次` 结构 |
| morphelex | `convert_morpholex_to_jsonl.py` | 输入 `MorphoLEX_en.xlsx` **未下载**（`sources.json` 的 SRC-GAP-3） | 不动，明确宣告该支链无法重建 |
| WordNet relations | `convert_wordnet_to_jsonl.py` / `integrate_wordnet.py` / `wordnet_fields.py` | 走 **nltk 语料**，不是 HTTP 落盘文件 | 不动，需另记 `nltk_data` 版本 |
| `wiktionary.jsonl` / `sources_annotated/` | `build_derivation_index.py` / `build_morpheme_index.py` | 是**下游中间产物**，不是九个原始源 | 不动 |

---

## 三、结构化数据丢失点（改写要解决的核心）

| # | 丢失点 | 现状 | 改写后 |
|---|---|---|---|
| 1 | kaikki 嵌套结构 | 每个词只留 1 条 `definition` | 完整保留 `senses / forms / sounds / descendants / translations / synonyms / antonyms / head_templates / etymology_templates / etymology_links / categories` |
| 2 | ECDICT 多义项 | `translation` / `definition` 塞成一个字符串 | 按字面量 `\n` 拆成义项数组，另存原始 `exchange` 键值映射 |
| 3 | OEWN | 解析本身是结构化的（words / ptrs / gloss），但**要求先解压** | 直读 ZIP，结构不变，并可导出无损 sidecar |
| 4 | SentiWordNet synset | 只剩「词形 → 加权极性」 | 另存每个 synset 的 `pos / offset / pos_score / neg_score / terms[] / gloss` |
| 5 | CMUdict 音素 | ARPAbet 存成空格串 | 另存音素 token 数组与变体号 |
| 6 | UniMorph 特征束 | 聚合成 `tags` + 前 5 个 schema 拼串 | 保留 13 原子原文、完整特征束数组、全部 schema |
| 7 | wordfreq | 只剩 `iter_wordlist` 白名单 + zipf | 直接解 msgpack，保留原始 `词形→频次` 映射 |
| 8 | 语料库文档元数据 | 只产出共现计数 | 另存文档级结构（genre / 配套标注文件 / 句数） |

### 一个刻意的取舍（写清楚，免得被当成偷工减料）

DB 建库脚本的 DDL 是 `architecture/schema.json` 冻结的契约，`tests/check_schema_contract.py`
与夹具库都按它复算。**本轮不新增/修改任何 DB 列**，结构化数据以「无损 JSONL sidecar」
（`--structured-out`）落到 `data/structured/`：既保住了全部原始结构，又不动 schema 契约、
不动查询层、不产生一批无法验证的守卫改动。若后续要把这些列正式入库，应单独开一轮
「schema 契约升版」，先改契约、再改 DDL、再重生成夹具基线。

---

## 四、改写范围（本轮实际动手的文件）

`data_processing/` 下就地改写，不新建解析层、不动 C 盘仓库：

1. `build_etymology_db_from_kaikki.py` — 路径 + 全结构保留
2. `convert_unimorph_to_jsonl.py` — 路径 + 13 原子映射 + 全特征束保留
3. `build_oewn.py` — ZIP 直读 + 结构化 sidecar
4. `build_wordfreq.py` — wheel/msgpack 直读 + 结构化 sidecar
5. `build_collocations.py` — `--no-brown` + 默认 OANC 路径 + 文档级 sidecar
6. `build_ecdict.py` / `build_polarity.py` / `build_cmudict.py` — 结构化 sidecar（DDL 不动）
7. `extract_kaikki_relations.py` — 默认输入路径

**验收口径**：九个解析器全部能在 `D:\WordRAG\venv` 下 `--dry-run` 跑通并给出统计；
`--apply` 全量建库、MASC 读取器、morphelex / nltk 支链**不在本轮范围**（用户选定的
「环境 + 干跑打通」），在报告里如实标注。

---

## 五、两个「非下载」输入与联邦索引边界（用户重申）

上面九个是 `data/sources/` 里的下载件，但建库**还有两类不能漏的输入**，它们不在下载清单里：

| 输入 | 位置 | 性质 | 建库时的用法 |
|---|---|---|---|
| `morpheme_variant_rules.json` | `rules/` | 随代码入库，v2.0 / 25 组 / 78 槽 / 103 变体 | `morpheme_annotator.py --variant-rules` 必填；`ai_helper.load_variant_rules()` 注入 AI 上下文；`server_main.py` 用 `paths.resource_path('rules', …)` 装载 |
| `unbreakable_words.json` | `rules/` | 随代码入库，v1.0 / 20 词 | `--unbreakable-words`，防止语义污染 |

两份已写入 `architecture/sources.json` 的 `rule_resources` 段与 `architecture/sources.lock.json`
（指纹锁 9 → 11 项），并由 `tests/check_rebuild_contract.py` 的 RC-03 做三方一致性校验。
V11.15 曾因候选路径漏了 `rules/` 导致 78 条规则长期加载不到；`morpheme_extractor.py` /
`morpheme_semantic_router.py` 演示里写死的另一台机器绝对路径也已改成仓库内相对定位。

**联邦索引边界**：本轮所有 `--structured-out` 产物都是**按源分开的 JSONL**（`data/structured/` 下
每个源一个文件），不是一张合并表、不是新库。`architecture/schema.json` 的 9 个库仍各自独立、
各自 builder；`unified.db` 只存 `words` / `relations` / `relation_categories` / `word_sense_tags`
四张引用与分类槽表，**不复制任何源库的原始表**。正式建库时逐源跑各自的 `build_*.py`，
再由 `build_unified_index_v2.py` → `build_unified_db.py` 建引用层，不把九个源倒进同一张库。
RC-01/RC-02 把这条边界固化成可复算断言（含 `--selftest` 反向篡改）。

---

## 六、追加（2026-11-25 实际建库轮）：OEWN 接管 `--wordnet`，三条支链按用户判定跳过

用户本轮明确：「不用管 Brown / morphelex / nltk，这个用处不大。继续」。
主库三段链里 `build_unified_index_v2.py` 的 `--wordnet` 是 `required=True`，历史实现
`convert_wordnet_to_jsonl.py` 要 `nltk.download('wordnet')`。按用户判定不装也不下 nltk，
改为**复用已下载的 OEWN 2025** —— 它本身就是 WordNet，且是九个真实源之一。

### 6.1 新增适配器 `data_processing/convert_oewn_to_wordnet_jsonl.py`

从 `english-wordnet-2025.zip` **直读 WNDB `data.*`**（不解压、不联网、不 import nltk），
复用 `build_oewn.read_data_file` 已验证的解析器，按 `wordnet_fields.py` 的
`FIELD_TO_RELATION_TYPE`（17 字段，唯一权威）生成 `data/sources/wordnet/wordnet.jsonl`。
输出字段名直接从权威表取，不手抄，避免 V11.32 那种「抄漏 11 个字段、30 万条关系没进库」的漂移。

实测（干跑 + `--apply` 读数一致）：

| 项 | 值 |
|---|---|
| synset / lemma | 107,519 / 127,311 |
| `(word,pos)` 行 | 135,282（83,953,884 B；另 48,171,562 B 结构化 sidecar） |
| 指针已见 / 已映射 | 337,555 / 322,783 |
| 反向/分词指针跳过 | 14,772（`-c/-r/-u` 与 `<`，nltk 侧无对应字段，**报数不静默丢**） |
| 未知符号 / 目标未解析 | 0 / **0** |
| 17 字段 | 全部有非空行（`region_domains` 仅 2 行，是源本身如此） |

结构化元数据写入 `data/structured/oewn_wordnet_structured.jsonl`（按源分开、与 `wordnet.jsonl` 以 `(word,pos)` 关联）：源 synset 的 `offset` / `lex_filenum` / `ss_type`、
该词命中的指针符号计数、gloss 全文 —— 消费方忽略未知字段，不影响主库链，
换机器时可据此复核每条关系的真实来源。

### 6.2 实测踩坑：WNDB 指针 pos 没有 `s`

首轮干跑有 **20,582 个指针目标查不到**，集中在 `&`(10,717) / `+`(7,825) / `\`(2,014)
这些词级指针。原因不是数据坏：`data.adj` 里形容词卫星的 `ss_type='s'`（10,717 个），
但 WNDB 指针第 3 段只用 `n/v/a/r` 四个字母，**没有 `s`**，指向卫星的指针一律写 `a`。
按 `ss_type` 建 `(pos,offset)` 索引就会漏掉全部 `(a, offset)` 查询。
修法：给 `s` 的 synset 补一个 `('a', offset)` 别名键（`setdefault` 不覆盖真实 `a`），
未解析数从 20,582 → **0**。这与 `build_oewn.py` 头部记的「词级 vs 义项级」是同一类坑，
不补就会静默丢掉 2 万条语义关系，界面上只会显示「词网里没有这个词」。

另：词级指针 `src_tgt != '0000'` 时按第 4 段后两位十六进制精确定位目标 lemma，
不把整个目标 synset 的其他词全挂成反义 —— 避免「拍平到词级」把 `buy` 的反义
错挂成 `cheap`。

### 6.3 三条支链按用户判定跳过（如实标注，不假绿）

| 支链 | 原本依赖 | 本轮处理 |
|---|---|---|
| nltk WordNet 3.0 | `convert_wordnet_to_jsonl.py` + 在线下载 | **不装不下**，改由 OEWN 2025 直读供给（§6.1） |
| morpholex | `convert_morpholex_to_jsonl.py`，三段链 `--morpholex` 可选 | 不传该参数；`wordnet.jsonl` / 索引里该来源为空，不造假数据 |
| Brown | `brown.zip`，`build_collocations.py` 混合语料 | `--no-brown` 纯 OANC；并修掉 `--no-brown --apply` 时 `write_db` 仍无条件打开 `brown.zip` 的真 bug |

`--no-brown --apply` 的 bug 是干跑没暴露、真建库才炸的：`corpus_meta` 里
`'corpus_files': str(len(bc.corpus_files()))` 无条件读 Brown。修法：纯 OANC 时改记
已算好的 `oanc_documents`（8,824 篇），并新增 `corpus_files_kind` 如实标注口径；
混合/Brown 口径保持原语义。守卫要求的 meta 键集合不含 `corpus_files`，所以改动安全。

### 6.4 七个独立库实际 `--apply` 建成（D 盘，各自独立）

| 库 | 行数 | 库 | 行数 |
|---|---:|---|---:|
| `cmudict.db` | pron 135,166 | `ecdict.db` | entries 770,611 / inflections 81,177 |
| `polarity.db` | word_polarity 29,721 / objective 53,089 | `wordfreq.db` | word_zipf 289,023 |
| `oewn.db` | synset 107,519 / sense 185,129 | `collocations.db` | 3,468,328（纯 OANC） |
| `degree_scale.db` | scales 187 / members 649 | | |

`degree_scale` 的源 `scalar_adjs` 原不在九个下载件里，本轮补下载到
`data/sources/scalar_adjs/`（14,037,883 B，含 `demelo/crowd/wilkinson` 三套 `gold_rankings`）
后建成。另两个中间产物全量生成：`etymology_db.jsonl`（2,880,805,365 B / 476,144 词条 /
1,914,654 词源关系 / 245,310 词素关系）、`unimorph_relations.jsonl`（56,874,723 B / 192,829 关系）。

字段契约已核对：改写后的 `etymology_db.jsonl`（`etymology.etymology_relations` /
`morphemes` / `cognates`）与 `unimorph_relations.jsonl` 的字段，和
`build_unified_index_v2.py` / `build_unified_db.py` 里 `r.get(...)` 期望**逐一对上**，
不存在「改了解析器但主库链读到空字段」的假绿。

### 6.5 真实告警：元数据不能塞进 `wordnet.jsonl` 顶层

首版适配器把 `structured`（源 synset offset / 指针符号 / gloss 全文）直接挂在
`wordnet.jsonl` 每行顶层，结果 `tests/check_wordnet_field_map.py` §3 报红：

```
FAIL 这些字段不在映射表里（上游加了字段、下游没接）: ['structured']
```

这不是误报：该守卫的判据是「顶层除 `word`/`pos`/`definition`/`examples` 外，
每个字段都必须在 `FIELD_TO_RELATION_TYPE` 里真的映射到一个 relation_type」，
正是防 V11.32 那种「源里有、库里没有」的漂移。**没有改守卫白名单**（那等于洗白），
而是把元数据挪到 `data/structured/oewn_wordnet_structured.jsonl`：

| 文件 | 大小 | 行数 | 顶层字段 |
|---|---:|---:|---|
| `data/sources/wordnet/wordnet.jsonl` | 83,953,884 B | 135,282 | 4 结构字段 + 17 关系字段，与 nltk 版逐字一致、可互换 |
| `data/structured/oewn_wordnet_structured.jsonl` | 48,171,562 B | 135,282 | `word`/`pos` + 源 synset / 指针符号 / gloss，按 `(word,pos)` 关联 |

去掉 `structured` 后 17 个关系字段内容哈希未变（实测 SHA256
`57472b81f6b1eda…`），因此已建的统一索引与主库**无需重建**；守卫复跑 rc=0。
这也再次印证本轮既定的取舍：结构化数据走按源分开的 JSONL sidecar，
不动 `wordnet.jsonl` 契约字段、不动 DDL、不动守卫。
