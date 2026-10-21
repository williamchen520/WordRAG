# 词汇关系扩展路线图（RELATION_ROADMAP）

> **状态**：调研完毕；**第 1 项「补导入 11 个字段」已落地（V11.32）**，
> **第 2 项「反义清洗 + 细分」已落地（V11.33）**，
> **第 3 项「多义拆分」已落地（V11.34）**，
> **第 4 项「语域 + 主题打标」已落地（V11.35）**，
> **第 5 项「搭配网络」已落地（V11.36）**，**第 6 项语义韵 V11.38 / 第 7 项共现网络 V11.45 /
> 第 8 项词频扩容 V11.39 亦已落地**，第 10 项由 V11.38 的 `polarity.db` 覆盖，
> 第 12 项随第 1 项完成；**第 9 项程度级阶已落地（V11.73，§16.8）**；**第 11 项跨语言对应已落地（V11.71，§17.7）**。
> 至此 T10 十二项**全部有了终态**（落地 / 已有覆盖 / 量完不做）。
> 第 1、2 项只动数据层（`data_processing/`）与前端展示，**没有动 `web_service/`**；
> **第 3 项第一次改了后端**（`query_word_metadata()` 新增 `entries` 逐条目视图 +
> 新建 `web_service/pos_norm.py` 词性归一），所以 **`API_VERSION` 从 V11.30 递增到 V11.34**；
> **第 4 项再递增到 V11.35**（新增 `word_sense_tags` 表 + `definition_tags` / `tag_stats` 两个响应字段
> + `web_service/register_taxonomy.py` 收敛表），
> **第 5 项再递增到 V11.36**（新接口 `/api/word/<w>/collocations` + 新查询层 `collocation.py`
> + 新建 `brown_corpus.py` 语料读取唯一实现）—— 这条规矩一直是「只有后端真改动才递增」。
> ⚠️ **第 5 项是唯一一项「不往主库写、也不打主库」的**：它建的是**独立小库**
> `data/collocations.db`，键是词形文本、不与 `words` JOIN；主库 `vocabulary.db` 一条没动。
> **结论一句话**：清单里被判定为「缺数据」的那一大半，**不是缺数据，是源里有、没导入**。
> **所有数字的复核命令**：`./venv_rag/Scripts/python.exe tests/measure_relation_gap.py`
> —— 本文出现的每个数字都由它一条命令产出；**引用数字请引用脚本名，不要手抄**。
> 第 1 项还有两个专用命令：`tests/check_wordnet_field_map.py`（映射/前端覆盖守卫）、
> `tests/check_wordnet_backfill.py`（回填逻辑小库守卫）。
> 第 2 项的命令：`tests/measure_antonym_quality.py`（8 节纯度测量）、
> `tests/check_antonym_taxonomy.py`（规则↔数据一致性守卫）、
> `tests/check_antonym_backfill.py`（回填小库守卫）、`tests/_falsify_v1133.py`（10 项假绿检验）。
> 第 3 项的命令：`tests/measure_polysemy_gap.py`（7 节，全量一遍过）、
> `tests/check_polysemy_split.py`（45 项断言，含真库实况与前端源码契约）、
> `tests/_falsify_v1134.py`（10 项假绿检验）。
> 第 5 项的命令：`tests/measure_collocation_gap.py`（6 节，500 个语料文件全量两遍）、
> `tests/check_collocations.py`（130 项断言，含内建自测与独立复算 PMI）、
> `web_service/brown_corpus.py`（语料读取自检 6 组）、
> `data_processing/build_collocations.py`（默认干跑，`--apply` 才写）、
> `tests/_falsify_v1136.py`（15 项假绿检验，含 1 项反向约束 + 2 项数据侧）。
> 第 4 项的命令：`tests/measure_register_gap.py`（9 节，238 万行 + 3.3 GB 源全量一遍过）、
> `tests/check_sense_tags.py`（104 项断言，含内建自测与 API 文本对账）、
> `data_processing/backfill_sense_tags.py`（默认干跑，`--apply` 才写，写后有 7 项不变量检查）、
> `tests/_falsify_v1135.py`（10 项假绿检验，含 1 项反向约束）。

---

## 0. 先看这张表：源里有、库里 0 条 → **V11.32 已补齐**

`data/sources/wordnet/wordnet.jsonl`（94,537,814 B / 155,287 行）里**明明有**，而主库
`data/unified_db/vocabulary.db` 里**一条都没有**。下表**左三列 = 调研时的源侧现状（不变）**，
**`V11.32 前` / `V11.32 后` 两列是同一个库在回填前后的实测行数**：

| WordNet 字段 | 源里非空词目 | 源里关系条数 | 库里类型 | V11.32 前 | **V11.32 后** |
|---|---:|---:|---|---:|---:|
| `holonyms`（整体词） | 37,311 | **100,026** | `holonym` | **0** | **100,026** |
| `meronyms`（部分词） | 18,846 | **100,026** | `meronym` | 4,719 ← 全是 kaikki 的 | **104,528**（+99,809） |
| `similar_to`（相似形容词） | 16,729 | 49,588 | `similar_to` | 0（被并进了 `related`） | **49,588** |
| `topic_domains` | 8,900 | 21,945 | `domain_topic` | 0 | **21,777**（去重 −168） |
| `region_domains` | 2,005 | 8,470 | `domain_region` | 0 | **8,424**（去重 −46） |
| `usage_domains` | 1,633 | 4,006 | `domain_usage` | 0 | **3,986**（去重 −20） |
| `verb_groups`（动词组） | 1,593 | 7,038 | `verb_group` | 0 | **7,038** |
| `also_see`（参见） | 1,497 | 3,959 | `also_see` | 0 | **3,959** |
| `attribute`（属性） | 1,298 | 3,252 | `attribute` | 0 | **3,252** |
| `entailments`（**蕴涵**） | 770 | 2,318 | `entailment` | 0 | **2,318** |
| `causes`（**因果**） | 374 | 1,018 | `cause` | 0 | **1,018** |

> **「后」列为什么有几项小于源条数**：源里同一 `(word, target)` 三元组会重复（同一词条多义项、
> 多 POS 各给一次），落库按主键去重 → 少的那部分**不是丢失**。这 3 项（−168 / −46 / −20）
> 与 `meronym` 的 217 条合并（kaikki 已有同键行，改成加一条 category 行而非新插入）
> 合起来正好解释 `301,412`（抽取）→ `+301,195`（relations 净增）的差额。
>
> 判据不是"没看见"，而是逐个 `SELECT COUNT(*)` 查出来的 —— 见脚本 §1。

**这一张表就是本项目最大的、最低成本的机会**：11 个字段、约 30 万条关系，全都躺在源文件里，
不需要新语料、不需要词典、不需要模型。**已按本文 §6.2 方案 A 落地（V11.32）。**

**回填后全库口径**（`relations` / `relation_categories`）：

| 指标 | V11.32 前 | **V11.32 后** | 变化 |
|---|---:|---:|---:|
| `relations` | 4,639,059 | **4,940,254** | +301,195 |
| `relation_categories` | 4,855,128 | **5,156,540** | +301,412 |
| 无 category 行的 relation | 0 | **0** | 不变量保持 |
| 主键重复组 | 0 | **0** | 不变量保持 |
| relation_type 种类 | 11 | **21** | +10（`meronym` 是既有的） |

---

## 1. 现状：主库里到底有什么

`relations` 表 **4,940,254** 行 / `relation_categories` 表 **5,156,540** 行
（V11.32 回填后；回填前是 4,639,059 / 4,855,128，见 §0）：

| relation_type | 行数 | 来自 V11.32 |
|---|---:|---|
| etymology_relation | 1,530,274 | |
| inflection | 1,032,451 | |
| derivation | 510,869 | |
| hyponym | 384,395 | |
| hypernym | 356,664 | |
| synonym | 341,263 | |
| morphophonology | 304,170 | |
| related | 145,132 | |
| **meronym** | **104,528** | **+99,809** |
| **holonym** | **100,026** | **+100,026** |
| **similar_to** | **49,588** | **+49,588** |
| antonym | 23,689 | |
| **domain_topic** | **21,777** | **+21,777** |
| **domain_region** | **8,424** | **+8,424** |
| **verb_group** | **7,038** | **+7,038** |
| coordinate | 5,433 | |
| **domain_usage** | **3,986** | **+3,986** |
| **also_see** | **3,959** | **+3,959** |
| **attribute** | **3,252** | **+3,252** |
| **entailment** | **2,318** | **+2,318** |
| **cause** | **1,018** | **+1,018** |

`words` 表按来源：kaikki 1,492,835 / etymology_db 474,228 / unimorph 189,776 / wordnet 155,287 /
morpholex 68,617（合计 2,380,743）。

**读法**：现在做的是「**词与词的静态替换/派生类关系**」（同义、反义、上下位、派生、屈折、词源）。
「词怎么搭、词怎么变、词怎么用、词从哪来」这四层，**基本都还没有** ——
V11.32 补进来的 11 个类型补的是「**词与词之间的语义结构**」（整体-部分 / 蕴涵 / 因果 / 相似 /
属性 / 域），**第 4、5 项（语域 / 搭配）仍然空着**，所以上面那句判断本身还没被推翻。

---

## 2. 为什么丢了：精确到行（**V11.32 已修，本节保留为事故档案**）

不是数据源的锅，是**下游导入层**。这就是铁律 8「库里没有 ≠ 源里没有」的教科书案例：

| 层 | 文件 | 调研时的（错）事实 | V11.32 处置 |
|---|---|---|---|
| 提取层 | `data_processing/convert_wordnet_to_jsonl.py` | docstring 列了 **17 个**关系字段，**全部**都写进了 `wordnet.jsonl` ✅ | 字段清单改成 `from wordnet_fields import RELATION_FIELDS`，不再手抄 |
| 导入层 A | `data_processing/integrate_wordnet.py` | `field_mapping` **只有 6 项** → 丢 11 个 | 改成 `field_mapping = WORDNET_FIELD_MAPPING`（import 单一权威） |
| 导入层 B | `data_processing/build_unified_index_v2.py` | 同一个 `field_mapping`，**同样 6 项** → 丢 11 个 | 删掉本地字面量，`extract_from_wordnet` 直接遍历权威表；`WordNetClassifier.classify_relation` 也改成薄委托 |
| 分类层 | `build_unified_index_v2.py` `classify_relation()` | 已支持 **9 个**语义类型，其中 `meronym` / `holonym` / `coordinate` **没有任何 wordnet 数据源** | 分类表同样搬进 `wordnet_fields.RELATION_CATEGORIES`（9 旧照抄 + 9 新），分类器只做查表 |

**「设计时想要、实现时漏了」的铁证**：`build_unified_index_v2.py:181-182`（**V11.32 前的行号**）
**早就写好了** `meronym` / `holonym` 的分类行（`'部分整体关系'` / `'部分词（组成部分）'`），
只是从来没被喂过数据。分类器里那两行一直在等数据 —— 现在等到了。

### 2.1 真正的根因不是「漏了 11 项」，而是「同一张清单抄在多处」

三份手抄的字段映射，两份恰好都停在 6 项 —— 所以**改哪一份都不会变红**：
下游照旧少 11 个字段，而且**没有任何一步会报错**。这是铁律 1（同一件事只许一份实现）
在数据管线里的形态，也是本项目**唯一一次**「静默丢失 30 万条」，比任何前端 bug 都贵。

所以 V11.32 的修法不是「把那两份补到 17 项」，而是**把清单抽成唯一权威模块**
`data_processing/wordnet_fields.py`，三个消费方全部 import 它；
**import 失败必须炸**，不许退回旧的 6 项表（退回 = 又变成静默降级，铁律 10）。

### 2.2 防止再抄一遍：守卫脚本解析来源，而不是背数字

`tests/check_wordnet_field_map.py` 的 §2 会去**读三个消费方的源码**，出现
`field_mapping = {` / `RELATION_FIELDS = [` / `'holonyms': 'holonym'` 任一字面量就红。
§3 再**按行等距抽样** 1,000 条真实 `wordnet.jsonl` 记录，要求每个非结构性 key 都在映射表里 ——
这一条恰好是「映射表缺字段」唯一能被抓到的方向（只比对两份表是永远抓不到的，见 §6.4）。

> 本节这些「6 项 / 11 个 / 9 个」都是**脚本去解析来源文件本身**得到的（铁律 12：测试要解析来源），
> 不是手抄的。上游一改，脚本会立刻报出新的数字。

---

## 3. 逐条判定：用户点名的 6 条

| 你列的 | 判定 | 依据（实测） |
|---|---|---|
| **整体-部分** | ✅ **白拿** | §0 表：源里 100,026 + 100,026 条，分类行已在 |
| **蕴涵** | ✅ **白拿** | `entailments` 2,318 条（770 个词目） |
| **因果** | ✅ **白拿** | `causes` 1,018 条（374 个词目） |
| **同形异义/多义** | ✅ **数据已在** | `definitions` 本就逐义项存；**≥2 义项的词条 6.78%（约 16.2 万条）** |
| **反义细分** | ✅ **能做，但必须先清洗** | 已有 23,689 条，**13.0% 是"给原词加否定词缀"**（严格判据），不是反义 |
| **程度/级阶** | 🟡 **2026-10-20 复核：值得做，但只做极便宜版** | 见 §16 + §16.7 —— 数据真拉下来量过：**447 个词形 / 187 条链 / 100% 可展示**；覆盖率「均分 141 万词形」0.03%、「**按使用频率加权 3.77%**」。三套源是 **half-scale，不能跨链合并**（跨链比较会造出 12 对方向矛盾）。原判「不做」已被 §16.7 订正 |
| **情感极性** | ⚠️ **数据极稀，建议放弃或外挂词典** | 全文件普查：`derogatory` 0.62% / `vulgar` 0.41% / `humorous` 0.40% / `euphemistic` 0.20% / `offensive` 0.16% / `pejorative` **0.03%** |
| **语域/语体** | 🟡 **能做，但比预想小一个量级** | 见下 §3.1 —— **千万别拿 `tags` 的总覆盖率当语域覆盖率** |

### 3.1 语域标签：一个必须拆穿的陷阱

`senses[].tags` 在抽样里覆盖率 **73.8%**，看着像"几乎白拿"。**但它里面绝大部分是语法标签**：

| 语法标签（全文件精确值） | 行数 | 占比 |
|---|---:|---:|
| plural | 775,635 | 51.96% |
| form-of | 535,956 | 35.90% |
| alternative | 186,280 | 12.48% |
| uncountable | 178,913 | 11.98% |
| …（合计有重叠） | 2,314,029 | — |

真正的**语域/语体标签**（全文件精确值，非抽样）：

| 标签 | 行数 | 占比 |
|---|---:|---:|
| obsolete | 46,105 | 3.09% |
| archaic | 30,647 | 2.05% |
| slang | 27,116 | 1.82% |
| rare | 24,324 | 1.63% |
| informal | 19,877 | 1.33% |
| historical | 16,624 | 1.11% |
| dated | 15,380 | 1.03% |
| colloquial | 10,029 | 0.67% |
| figuratively | 8,772 | 0.59% |
| dialectal | 8,216 | 0.55% |
| nonstandard | 5,078 | 0.34% |
| literary | 2,856 | 0.19% |
| formal | 2,719 | 0.18% |
| poetic | 2,356 | 0.16% |
| **合计（有重叠，非并集）** | **220,099** | **14.7%** |

**结论改口**：我最初把「语域标签」列为「几乎白拿」是**错的** —— 真实覆盖是**义项级一个数量级以内**，
而不是 73.8%。数据在，但要做，而且**必须先把标签词表收敛**（把 100+ 原始标签映射到我们的枚举），
不能把 `plural` / `form-of` 这类语法标签混进「语域」。

> **V11.35 再订正一次：上面这张表的数字和「14.7%」都不对，差在口径而不是数据。**
>
> | 项 | 本文原来写的 | 实测（`measure_register_gap.py` §2/§3） | 差在哪 |
> |---|---:|---:|---|
> | 语域标签种数 | 15 | **14** | 表格里其实只列了 14 行；「15」是数错了 |
> | 语域标签出现次数 | 220,099 | **190,878** | 原值是**逐行子串计数**，`formal` 会把 `informal` 数进去，`archaic` 会命中词源正文 |
> | 语域覆盖率 | 14.7% | **9.76%**（174,421 / 1,787,236 义项） | 原值拿「标签出现次数」除「条目数」，是两个分母混用 |
>
> 三个分母必须分开说（这也是用户感知不同的地方）：
> **义项级 9.76%**（174,421 / 1,787,236）、**条目级 9.75%**（145,583 / 1,492,836）、
> **词级 132,333 个词**（去重 `word`）。`tags` 词表实测 **627 种**，
> 其中语法标签占绝大多数；`raw_tags` 另有 **5,880 种**（基本是自由文本，不可用）。
>
> 另一条本项才量出来的：**带语域的条目里 80.07%（116,569）是所有义项都带，
> 19.93%（29,014）只有部分义项带** —— 后者就是「按词打标会说错话」的那批
> （`bank` 的「Money; profit.」是俚语，同一行的「银行」不是）。

### 3.2 其余方向（清单里没点名、但数据已在）

| 方向 | 实测 | 判定 |
|---|---|---|
| **跨语言对应** | `senses[].translations` **9.9%** | 🟡 可做但覆盖薄（**我先前报的 56.3% 是错的**，见 §8）；✅ 已按「词源模板 + 语言字段」落地（V11.71，§17.7），可展示 **81.24%** |
| **借词路径** | `descendants` 只有 **0.2%**；但 `etymology_templates` 里 `bor` 139 / `bor+` 40 / `inh` 162 / `cog` 308（抽样计数） | 🟡 得从**词源模板**走，不能靠 `descendants` |
| **音节划分** | `hyphenations` **1.8%** | ❌ 基本不可用（**我先前报的 23.9% 是错的**） |
| **押韵/头韵** | 音标只 9.6%，且无 rhyme 词典 | ❌ 放 |
| **共现/搭配/语义韵** | 见 §4，Brown 语料实况 | ✅ 能做 |
| **词频/难度扩容** | 现有 `data/word_family.db` 的 `word_freq` **21,435 行**，口径是「全小写 + 字符数 ≥2 + 出现 ≥2 次」（`web_service/word_family.py:533` 附近）→ 它**不等于** Brown 的全部词型；Brown 去重小写词型实测 **69,944** | ✅ 能做（扩的是阈值或语料，不是"白捡 3 倍"） |

---

## 4. 需要语料的两条：本地到底有没有语料

**有，而且是真的语料，不是词表。**

`data/sources/brown.zip` 实况（**V11.36 订正**，`tests/measure_collocation_gap.py` §1）：

| 指标 | 旧记（V11.31 的 `measure_relation_gap.py` §5） | 实测（V11.36） | 差在哪 |
|---|---|---|---|
| zip 内条目 / 文本文件 | 504 / **503** | 504 / **500** | `CONTENTS` / `cats.txt` / `README` 是**元数据**，不是语料（合计 22,012 token） |
| 未压缩 | 10,117,565 B | 同（语料 9,964,284 / 元数据 153,281） | — |
| 词符（whitespace token） | **1,183,207** | **1,161,192**（其中标点 **147,873**，12.73%） | 旧值含元数据；且标点不是词 |
| 去重小写词型 | **69,944** | **46,695** | 旧值把**词性标注串**（`nn`/`np`/`tl`…）当成了词型 |
| 真词 token（可用作统计分母） | — | **998,360** | 去标点 + 去标签串 + 词形门槛之后 |
| 原始词性标签种类 → 基础词性 | 未记 | **472 → 80**（实际出现 69 种） | `brown.zip` 是**带标注**的 Brown：`The/at Fulton/np-tl …` |

所以 **搭配网络 / 共现 / 语义韵 不属于「等语料」，现在就能跑** —— 但**必须先按 `word/tag`
解析**，否则统计出来的「搭配」里会有 `nn`（它曾长期是 `word_freq` 频次第一，169,970 次）。
⚠️ 但要如实说明：**118 万词符对搭配统计只是"够起步"**，不是"够好"——Brown 是 1960 年代、
100 万词规模的语料；MI/PMI 在小语料上对低频搭配极不稳，**必须做频次门槛**，
且**不能把 Brown 的语体倾向当成通用语体倾向**（它偏书面、偏旧）。

---

## 5. 三个必须先知道的坑

### 5.1 ⚠️ 已有的反义数据是脏的 —— **但「脏」比这里原来写的少得多**（V11.33 订正）

> **本节最初（V11.32 建档时）写的是**：23,689 条 `antonym` 里「13.0% 是给原词加否定词缀」
> （严格判据 `target` = 否定前缀 + 原词），加上更宽的判据共 **15.2%**，并列出
> `abandoned → unabandoned`、`ability → unability`、`book → antibook`、`abled → disabled` 当噪声样例。
>
> **这个结论是错的，而且错得典型：把「构词方式」当成了「噪声标签」。**
> 上面那四个样例里 `abled → disabled` 是**完全正常的反义词**，`abandoned → unabandoned`
> 只是那个派生形没人用。按「带否定前缀」一刀切，会把
> `happy → unhappy`、`possible → impossible`、`regular → irregular` 一起清掉 ——
> 那恰好是学生最需要的那批反义词。

**V11.33 重新量过（`tests/measure_antonym_quality.py` §3）**：
单向命中否定前缀的是 **3,174 条 = 13.40%**（就是原来那个 13.0% 的口径，数字能对上），
但**这 13.40% 里绝大多数是货真价实的反义**：

| 情形（判据落在数据侧：这个词在不在 WordNet 词条库） | 条数 | 占全部 |
|---|---:|---:|
| 两侧都是词条 → 真反义（`happy/unhappy`） | 4,001 | 16.89% |
| **带前缀侧不在词条库 → 才是噪声**（`nonabhorrent`） | 967 | 4.08% |
| 两侧都不在词条库 → 冷僻（`unhittable`） | 760 | 3.21% |
| 基形不是词条、前缀侧是 → **仍是真反义**（`finity/infinity`、`abled/disabled`） | 61 | 0.26% |

> 分母是全部 23,689 条；上表按**双向**前缀对统计（库里 A→B 与 B→A 各存一行），
> 所以合计 24.44% 比 13.40% 大 —— 不是矛盾，是口径不同。这两个口径都要写清楚，
> 否则「13%」和「24%」会互相打架。

**所以真正的脏只有两处**（V11.33 实测，见 §10）：

| 脏在哪 | 条数 | 占比 | 判据 |
|---|---:|---:|---|
| 结构非法：目标根本不是词形 | 535 | 2.26% | `antonym(s) of “independent of references`、`by choice`、`lose → gain, put on` |
| 生造/冷僻否定形 | 1,717 | 7.25% | 带否定前缀，且**带前缀那一侧不在 WordNet 词条库** |

还有一类**量得出来但清不掉**的：义项级反义被拍平成词级（`buy → cheap`、`buy → disbelieve`、
`free → literal`）。全来自 kaikki 的义项级数据，而库里**没有义项 id 可引用**，
无法机械区分「词级反义」与「某个罕见义项的反义」—— 只能如实留着（§10.4）。

**「互补 / 等级 / 关系」三分：做不了。** 实测（同脚本 §4）：有 POS 的只有 **29.99%**，
两侧都有比较级/最高级（可分级）的只有 **28.98%**，而「互补 vs 关系」**没有任何数据源**
（WordNet 的 antonym 指针不分类型）。硬做三分 = 把猜测写成事实（铁律 2 / 15）。
V11.33 因此只输出**有证据**的标签，做法见 §10.2。

### 5.2 ⚠️ `words.cognates` 字段名骗人

1.73% 非空，抽样内容是「相关/派生词」（如 `dictionary → anagram dictionary`），**不是同源词**。
真正的同源线索在 `etymology_detail` 的词源模板里（`cog` / `inh` / `bor`）。

### 5.3 ⚠️ 一个「看起来像缺口、其实不是」的活标本（附方法论）

`words.pronunciation` 只有 **5.88%** 非空，而看起来 kaikki 源里覆盖率很高 —— 极易误判成
"又一处导入缺口"。**实测定案：不是缺口。** 与主库逐一对账：

| 对账项 | 源 | 库 | 差 |
|---|---:|---:|---:|
| kaikki 行数 | 1,492,836 | 1,492,835（`source='kaikki'`） | 1（末行无换行） |
| 含 `"ipa"` 的行 / 非空音标 | 139,949 | 139,948 | 1 |

**1:1 对应，一条没丢。** kaikki 自己的 ipa 覆盖就只有 9.37%，管线是忠实的。
误判的根源见 §8 —— 我先后用了两个**都有偏置**的采样方法。

---

## 6. 最小实现方案（V11.32 已按方案 A 落地；本节记录「接哪里」与另外三个方案）

### 6.1 三个必须知道的入口

| 入口 | 位置 | 不做的后果 |
|---|---|---|
| **字段/类型/分类的唯一权威** | `data_processing/wordnet_fields.py`（V11.32 新增） | 三份手抄清单各写各的 → 就是 §2 那次 30 万条静默丢失 |
| 后端关系分类表 | `WordNetClassifier.classify_relation()`（薄委托到 `wordnet_fields.classify`） | 新类型会落到「其他」分类 |
| 前端关系名 / 颜色 | `frontend/vue_latest/js/app.js` 的 `relationTypeName()` + `js/constants.js` 的 `NODE_COLORS` / `EDGE_COLORS` | 界面直接把英文类型名显示出来 / 画成默认灰 |
| 索引数据 | 表 `relations` **和** `relation_categories` | **两类表缺一不可**，只写一张就是半成品 |

✅ 原本节那条 ⚠️（`relationTypeName` 缺 `meronym` / `holonym` / `coordinate` / `morphophonology`）
**V11.32 已一并修掉** —— 顺带发现库里还有两个更大的：`etymology_relation`（153 万行）与
`morphophonology`（30.4 万行）在前端也没有名字。现在前端 3 张表覆盖了库里**全部 21 个** `relation_type`，
判据不是人眼看，而是 `tests/check_wordnet_field_map.py` §5 **从源码解析这三张表、再和库里的
`SELECT DISTINCT relation_type` 对账**。

### 6.2 四个方案

| 方案 | 做什么 | 关键风险 | 状态 |
|---|---|---|---|
| **A｜补导入 11 个字段** | 字段映射抽成唯一权威 + `classify` 查表 + **只对 wordnet 关系做增量写入**，不重跑 `build_unified_db.py` | 库 4GB 且**端到端从没复跑过**（README §5.3 自认）。写前要有可回滚备份，写后要能证明「旧数据一条没变」（行数 + 抽样 md5） | ✅ **V11.32 已完成**（详见 §9） |
| **B｜反义清洗 + 细分** | 不改导入，做清洗/分类层（词缀过滤 + lemma 级来源可信度 + 三类判定） | 必须先量化纯度再写规则（§5.1 已给基线 13.0%） | ✅ **V11.33 已完成**（详见 §10） |
| **C｜语域/主题打标** | kaikki → `register_map.json`（Wiktionary 标签 → 我们的枚举），离线打标 | 标签词表必须收敛，别把 100+ 原始标签直接暴露；**别把语法标签算进语域** | ✅ **V11.35 已完成**（详见 §12） |
| **D｜搭配网络** | Brown → 窗口共现 → `collocations` 表（带 PMI + 频次门槛） | 唯一需要新写统计管线的；小语料的 PMI 不稳，门槛要给足 | ✅ **V11.36 已完成**（详见 §13） |

### 6.3 建议冻结的类型名（**V11.32 已按此冻结并落库**）

| WordNet 字段 | `relation_type` | `sub_category` |
|---|---|---|
| `holonyms` | `holonym` | 部分整体关系（复用现存分类行） |
| `meronyms` | `meronym` | 部分整体关系（复用现存分类行） |
| `entailments` | `entailment` | 蕴涵关系 |
| `causes` | `cause` | 因果关系 |
| `similar_to` | `similar_to` | 相似关系 |
| `verb_groups` | `verb_group` | 动词组 |
| `attribute` | `attribute` | 属性关系 |
| `also_see` | `also_see` | 参见关系 |
| `topic_domains` | `domain_topic` | 主题域 |
| `region_domains` | `domain_region` | 地域域 |
| `usage_domains` | `domain_usage` | 用法域 |

### 6.4 ⚠️ 「比对两份映射表」抓不到它自己的病

这次事故的本质是**映射表本身缺字段**，所以任何「A 表 == B 表」的检查都会**双双通过**：
两份都缺同样的 11 项，比对结果当然一致。`tests/measure_relation_gap.py` 早期就是这样 ——
它检查「映射到、但主库里 0 行」，方向是**映射 → 库**，看不见「源里有、映射里没有」。

`tests/check_wordnet_field_map.py` 因此加了**反方向**的一条（§3）：**读源的 key，要求每个都在映射里**。
这两条合起来才闭环：

| 方向 | 谁在查 | 抓什么 |
|---|---|---|
| 源 → 映射 | 守卫 §3（行等距抽样 1,000 条真实记录） | **映射表缺字段**（本次事故） |
| 映射 → 库 | `measure_relation_gap.py` §3 | 映射了但没导进去 / 导了但 0 行 |

⚠️ 守卫 §3 是**抽样**（1,000 / 155,287 = 0.64%），理论上漏得掉极罕见字段；
所以它同时有**内建自检**（`_self_test_missing_data`）—— 往样本里塞一个假 key，
断言必须变红。**「断言写对 ≠ 盖住那条路径」**（铁律 13），这条自检就是为它写的。

---

## 7. 优先级排序（难度 × 对查询的价值）

| # | 项 | 难度 | 价值 | 一句话理由 | 状态 |
|---:|---|---|---|---|---|
| **1** | **补导入 11 个字段** | 低 | **高** | 唯一"源里躺着 30 万条、库里 0 条"的项，且是别项的地基 | ✅ **V11.32 完成** |
| **2** | 反义清洗 + 细分 | 低-中 | 中-高 | 已有数据；但「13% 噪声」是**错的**（见 §5.1 订正），真噪声只有 9.5% | ✅ **V11.33 完成**（§10） |
| **3** | 多义拆分（同形异义） | 低 | 中 | 不是「加功能」，是**修截断口径**：26,097 个词超 5 条，其中 12,732 个前 5 条全来自第一个条目（见 §11） | ✅ **V11.34 完成**（§11） |
| **4** | 语域 + 主题打标 | 中 | 中-高 | 数据在，但**标签词表必须收敛**：`tags` 有 627 种（真语域 14 种）、`topics` 有 721 种且是**层级累积**（平均 3.65 个/义项）；语域真实覆盖 **9.76% 义项 / 132,333 词**（§12） | ✅ **V11.35 完成**（§12） |
| **5** | 搭配网络 | 中 | **高** | 最直接改善"这个词怎么用"；Brown 已就位 | ✅ **V11.36 完成**（§13） |
| **6** | 语义韵 | 中 | 中 | 建立在 #5 之上，边际成本低 —— 实测边际成本确实低，但**「有搭配」≠「搭配词有褒贬」**：真实可用覆盖只有 **29.84%**（§14） | ✅ **V11.38 完成**（§14） |
| **7** | 共现网络 | 中 | 中 | 与 #5 同一条管线（实做的是形状 A 一阶互配边） | ✅ **V11.45 完成** |
| **8** | 词频/难度扩容 | 低 | 中 | ✅ **V11.39 完成**（§15）—— 但**本行原来的理由不准**：「现表 21,435 行」是 V11.36 之前的数（现为 21,569），而真正的瓶颈**不是表的行数，是覆盖率**：词族候选成员里 Brown 只命中 **2.84%**（wordfreq 21.95%）→ 过去 **97% 的成员根本没有词频信号**，实际在按「义项数」排 | ✅ **V11.39 完成**（§15） |
| **9** | 程度/级阶 | 中-高 | **低** | **卡片原判「没有现成数据」只对了一半**：公开源确实只有 3 套小数据（185 half-scale / 939 对，MIT），主库覆盖 100%，但**增量只是「方向箭头」**，`synonym` 已给「同族」；而 `<2%` 的形容词簇才可排序 → 见 §16 | ❌ **已量过、建议不做**（2026-10-19 收尾） |
| 10 | 情感极性 | 中 | 中 | 数据极稀（≤1.8% 上界）→ 须**外挂情感词典**，不是"打标" —— **已按此判断执行**：V11.38 接入 SentiWordNet 落成 `polarity.db`（§14） | ✅ **已由 V11.38 覆盖**（真实可用覆盖 **29.84%**，不是"有条目就算"的 69.37%） |
| 11 | 跨语言对应 | 中 | 中 | 9.9% 覆盖，可做但薄 | ✅ **V11.71 完成**（§17.7，可展示 **125,704 / 154,729 = 81.24%**，前 1000 词 83.2–83.6%） |
| 12 | 整体-部分（单独看） | — | — | 已含在 #1 里，不单列 | ✅ 随 #1 完成 |
| — | **①-遗留：`/api/word/<w>/network` 的 `LIMIT` 没有 `ORDER BY`** | 低 | **高** | **V11.32 新发现的既存缺陷**：新类型进了库，但网络视野里几乎看不见（详见 §9.4） | ✅ **V11.44 已修**（**轮转**而非按价值排序，见 §9.4 末尾注） |

**暂缓（同意你原判定）**：语义漂移（无历史语料）、习得顺序（无儿童语料）、押韵/头韵
（音标 9.6% + 无 rhyme 词典，且 `hyphenations` 只 1.8%）。

---

## 8. 附：口径与误差说明（**这一节最值钱**）

### 8.1 我在本次调研中先后踩了**两个同方向的采样偏差**

以 kaikki 的「发音」覆盖为例，我先后量出过四个数。**注意 `sounds` 与「其中带 `ipa`」是
两个不同指标，别混着比**：

| 采样方法 | `sounds` 覆盖率 | 其中带 `ipa` | 偏置 |
|---|---:|---:|---|
| 读文件头 N 字节切片 | 86.3% | — | **字母偏置**（kaikki 按词序排，A/B 开头词条形态不同） |
| 按字节等距 `seek` | 41.3% | 35.1% | **长度偏置**（长记录占字节多、更易被命中；带 sounds/tags 的记录本来就长） |
| **按行等距**（每 373 行取 1，n=4003） | 13.6% | 9.6% | 无（±1% 量级抽样误差） |
| 全文件精确（含 `"ipa"` 的行 / 1,492,836 行） | — | **9.37%** | **精确值** |

**行序等距的 9.6% 与全文件精确的 9.37% 互相印证 → 方法对了。** 前两个方法分别错了约
**9 倍**和 **4 倍**，而且**偏差方向相同**（都是高估）——所以两个错值不会互相报警，
这正是「一个错数字不会自己变红」的写照。

**教训**：「等距抽样」≠「无偏抽样」——**要选对被抽样的单位**。这里单位是"记录"，
所以必须**按行**等距，不能按字节等距。这条已写进 `tests/measure_relation_gap.py` 的函数注释，别再改回去。

### 8.2 各节口径

| 节 | 口径 | 备注 |
|---|---|---|
| §1 / §8 | `vocabulary.db` 全表 SQL | 精确值 |
| §2 | `wordnet.jsonl` **全量扫描** | 精确值 |
| §3 | 解析 `data_processing/*.py` 源码 | 上游一改就会变 |
| §4 抽样 | **行序等距** 每 373 行取 1，n=4003 | 有抽样误差（±1% 量级），故同时给**全文件精确值** |
| §4 标签普查 | 逐行子串计数 | **精确值，非抽样** |
| §5 | zip 全量解压统计 | 精确值 |
| §6 | `ORDER BY word, target LIMIT 3000` | 确定可复现（加了 ORDER BY） |
| §7 | `id % 19 = 0` | 确定可复现的等距抽样，125,302 行 |

### 8.3 已知的数值改动（诚实记录）

本文档第一版（口头汇报阶段）曾引用过一批**来自头切片**的数字，现已全部按实测订正：

| 项 | 第一版（错） | 实测（对） |
|---|---:|---:|
| kaikki `sounds` 覆盖 | 86.3% | **13.6%**（中间还量到过 41.3%） |
| kaikki 音标覆盖 | — | **9.37%**（全文件精确，含 `"ipa"` 的行 / 1,492,836） |
| kaikki `hyphenations` | 23.9% | **1.8%** |
| kaikki `descendants` | 9.3% | **0.2%** |
| kaikki `senses.translations` | 56.3% | **9.9%** |
| kaikki `senses.tags` | 73.9% | **73.8%**（数值巧合对，但**含义错**：那是语法标签，见 §3.1） |
| 反义噪声率 | 30.0% | **13.0%**（严格判据；宽判据 15.2%） |
| ≥2 义项词条 | 161,912（6.80%） | **约 161,519（6.78%）** |
| Brown 成员 | 504 | **503 个文本文件**（zip 条目 504，含 1 个目录项） |

**不可复核的数字 = 负债**（体例见铁律 18）。

---

## 9. 第 1 项落地记录（V11.32，2026-10-17）

### 9.1 改了哪几个文件

| 文件 | 性质 | 内容 |
|---|---|---|
| `data_processing/wordnet_fields.py` | **新增** | 唯一权威：`RELATION_FIELDS`(16) / `FIELD_TO_RELATION_TYPE`(17) / `NEW_FIELDS`(11) / `RELATION_CATEGORIES`(18) / `classify()` |
| `data_processing/build_unified_index_v2.py` | 改 | 删掉本地 `field_mapping` 与 `classify_relation` 里的 `relation_map`，改为 import + 薄委托 |
| `data_processing/integrate_wordnet.py` | 改 | `field_mapping = WORDNET_FIELD_MAPPING`（原为 6 项字面量） |
| `data_processing/convert_wordnet_to_jsonl.py` | 改 | docstring 的 17 行字段清单 → 指向权威模块；`RELATION_FIELDS` 改为 import |
| `data_processing/backfill_wordnet_relations.py` | **新增** | 增量回填：`load_new_relations` / `plan` / `apply_plan` / `snapshot` / `diff_snapshot` |
| `frontend/vue_latest/js/constants.js` | 改（仅新增） | `NODE_COLORS` / `EDGE_COLORS` 补 15 个 key |
| `frontend/vue_latest/js/app.js` | 改（仅新增） | `relationTypeName()` 补 15 个 key + `APP_VERSION = 'V11.32'` |
| `tests/check_wordnet_field_map.py` | **新增** | 守卫（5 节，见 §6.4） |
| `tests/check_wordnet_backfill.py` | **新增** | 小库守卫（17 项断言，用真库 DDL 建临时库） |
| `tests/_falsify_v1132.py` | **新增** | 假绿检验（9 项，含 2 项反向约束） |
| `tests/measure_relation_gap.py` | 改 | 去掉自带的 `WORDNET_REL_FIELDS`，改为 import 权威模块 + 加「映射→0 行」的反向提示 |

**没有动 `web_service/`**（`git status` 可证）—— 后端 `query_relations_by_source` / `query_network` /
`query_full_network` 都是泛型 `SELECT`，新类型自动流过。所以 **`API_VERSION` 仍是 V11.30**。

### 9.2 为什么是「增量回填」而不是「重跑管线」

全量管线是 `convert_wordnet_to_jsonl.py` → `wordnet.jsonl` → `build_unified_index_v2.py` →
`unified_relations.jsonl`（1.66 GB）→ `build_unified_db.py` → `vocabulary.db`（4.26 GB），
而 README §5.3 自认**端到端从没复跑过**。在 4GB 库上重跑 = 拿「已验证的 464 万行」
去赌「一条没跑过的管线」。

因此只写**新增的 9 个类型**，并且写法上**逐字段对齐全量管线会产出的形状**：

| 细节 | 取值 | 为什么必须是它 |
|---|---|---|
| `sources` 顺序 | `["kaikki","wordnet"]` | 全量管线里 wordnet 扫描在 kaikki **之后**，`sources` 按追加顺序 |
| 合并 vs 新插 | `meronym` 有 217 条与 kaikki 同键 → 合并；其余新插 | 全量管线也是「同键追加 sources/refs + 加一条 category 行」 |
| category 行 | 合并时**再插一条** `source='wordnet'` 的行，不覆盖旧的 | 库里已有 216,069 个 relation 带 2 条以上 category 行，这是既有形态 |
| `refs` | 追加 `{source, pos}`，不替换 | 同上 |

### 9.3 实测结果与复核命令

```bash
# 1) 回填（先干跑，再真写；真写前自动备份 4.26 GB 到 vocabulary.db.pre_relations_backfill.bak）
./venv_rag/Scripts/python.exe data_processing/backfill_wordnet_relations.py            # 干跑
./venv_rag/Scripts/python.exe data_processing/backfill_wordnet_relations.py --apply     # 真写

# 2) 守卫
./venv_rag/Scripts/python.exe tests/check_wordnet_backfill.py      # 17/17
./venv_rag/Scripts/python.exe tests/check_wordnet_field_map.py     # 5 节全过

# 3) 假绿检验（9 项必须全 HIT，且逐字还原后 md5 不变）
./venv_rag/Scripts/python.exe tests/_falsify_v1132.py

# 4) 全库口径
./venv_rag/Scripts/python.exe tests/measure_relation_gap.py
```

干跑 → 抽取 **301,412** 条 → 计划 = **301,195 插入 + 217 合并 + 0 跳过**。
真写耗时 **51.6 s 备份 + 215.1 s 单事务写入**，结果与计划**逐项相等**。
`diff_snapshot` 会**在每个非新类型行数变化时报错**——本次 12 个旧类型行数**一个没变**。

### 9.4 ⚠️ 新发现的既存缺陷：`/api/word/<w>/network` 的 `LIMIT` 没有 `ORDER BY`

**这不是本次引入的，是补完数据才暴露出来的。** `web_service/` 的 `query_network` 用
`... LIMIT ?` 限制边数，但**没有 `ORDER BY`** —— SQLite 于是按 rowid 顺序取，而新回填的行
rowid 全在末尾，**系统性排在截断线之外**。

实测 6 个词的 `/api/word/<w>/network` 返回类型分布：

| 词 | 返回的边类型 |
|---|---|
| `tree` | `{derivation: 60}` ← 库里明明有 holonym 3 / meronym 13 |
| `buy` | `{antonym: 10, derivation: 50}` |
| `rain` | `{derivation: 60}` |
| `sweet` | `{also_see: 2, antonym: 17, derivation: 41}` |
| `dictionary` | `{coordinate: 40, derivation: 11}` |
| `dog` | `{coordinate: 6, derivation: 54}` |

对照：同一批数据在 `/api/word/<w>/relations`（按来源分组、无 `LIMIT` 截断问题的路径）里
**完整可见** —— `tree` 的 `holonym` 3 条（forest / wood / woods）、`meronym` 13 条
（trunk / limb / bole …），分类名正确渲染成「整体词（包含整体）」「部分词（组成部分）」。

**本次没修**，因为它要的是一个**策略决定**（按什么优先保留边？）而不是补一行 `ORDER BY`；
随手指一个排序会把另外 10 个类型的可见性重新洗牌。已记入 §7 待修项。

> ✅ **2026-10-18 已修（V11.44）**：`tests/measure_next_candidates.py` 把它量成「难度最低、
> 价值最高、而且根本不报错」的一项。定案是 **按类型轮转（round-robin）铺开**，不是按价值排序 ——
> 理由是价值排序只能治一种偏好，轮转能保证 11 个类型都有名额；平局按 `id` 稳定。
> 详见 `docs/VERSION_HISTORY.md` 的 V11.44「修『图谱里点节点展开，永远只看得到派生词』」。
> ⚠️ 轮转带出的两个子问题（去重吃名额、类型内顺序）当时一并量过，**别再照旧口径重算**。

### 9.5 ⚠️ 如实记录：`related` 与 `similar_to`/`also_see` 的 53,547 条重复

`related` 是**兼容字段**（`related_words` = `similar_to` ∪ `also_see`），由
`convert_wordnet_to_jsonl.py` 生成，库里原有 145,132 行。回填后，
它与新导入的 `similar_to` / `also_see` 在 **53,547 个 `(word, target)` 对**上重复
（全部是 wordnet 侧）。

**故意保留**：删 `related` 就动了 145,132 行既有数据 —— 与本次「旧数据一条没变」的承诺直接冲突。
真要收口得单开一项（改 `related_words` 的产出规则 + 迁移既有行），不能混在回填里做。
**这属于「已知的脏」，不是「没想到」。**

---

## 10. 第 2 项落地记录（V11.33，2026-10-17）

### 10.1 改了哪几个文件

| 文件 | 性质 | 内容 |
|---|---|---|
| `data_processing/antonym_taxonomy.py` | **新增** | 唯一权威：否定前缀表（严格 13 + 同化 11）、结构非法判据、`Lexicon` / `build_lexicon` / `classify()` / `_self_test()` |
| `data_processing/backfill_antonym_taxonomy.py` | **新增** | 只 UPDATE 分类槽：`load_rows` / `plan` / `apply_updates` / `snapshot` / `diff_snapshot`，默认干跑 |
| `frontend/vue_latest/js/constants.js` | 改（仅新增） | `HIDDEN_RELATION_SUB_CATEGORIES`（跨语言常量，守卫会对账） |
| `frontend/vue_latest/js/app.js` | 改 | `relationItems` 打 `hidden` 标记；`filteredRelationItems` 跳过；新增 `hiddenRelationCount`；`APP_VERSION = 'V11.33'` |
| `frontend/vue_latest/index.html` | 改 | 标题旁显示「另有 N 条无效条目已隐藏」 |
| `frontend/vue_latest/css/style.css` | 改（仅新增） | `.relation-hidden-note` |
| `tests/measure_antonym_quality.py` | **新增** | 8 节纯度测量（只读） |
| `tests/check_antonym_taxonomy.py` | **新增** | 守卫（5 节，含 2 处内建自测） |
| `tests/check_antonym_backfill.py` | **新增** | 小库守卫（用真库 DDL 建临时库，9 组断言） |
| `tests/_falsify_v1133.py` | **新增** | 假绿检验（10 项，含 2 项反向约束） |

**没有动 `web_service/`** —— `query_relations_by_source` 只是把 `sub_category` / `detail_category`
当分组键透传，改值不需要改代码。所以 **`API_VERSION` 仍为 V11.30**。

### 10.2 五类判据（互斥、有优先级，写进 `sub_category` 的就是这五个）

| 优先级 | kind | 写进 `sub_category`（用户可见） | 判据 | 条数 |
|---:|---|---|---|---:|
| 1 | `inval` | `反义关系·无效条目` | 含非词字符 / 多词且不是词条 / 已知模板片段 | 535 |
| 2 | `coined` | `反义关系·生造形` | 带否定前缀，且**带前缀那一侧不在 WordNet 词条库** | 1,717 |
| 3 | `derived` | `反义关系·否定派生` | 带否定前缀，且带前缀那一侧**是**词条（`happy/unhappy`） | 4,037 |
| 4 | `gradable` | `反义关系` | 两侧都有比较级/最高级屈折（等级反义，细节进 `detail_category`） | 4,807 |
| 5 | `lexical` | `反义关系` | 其余 | 12,593 |

三条设计要点，每条都是踩出来的：

1. **判据只看「带前缀那一侧是不是词条」，不看基形。** 看反了就误杀——`finity/infinity`、
   `abled/disabled`、`scathed/unscathed` 的基形都不是独立词条（逆构/黏着形），
   但派生形是，这 58 条全是真反义。**判据的方向本身是设计。**
2. **不能用 kaikki 当词表判据。** kaikki 有 1.36M 词条，连 `nonabhorrent` 都收；
   实测 5,789 个前缀形里只有 80 个不在 kaikki 里 —— 等于判不出来。
   WordNet 是 147,306 条人工编目，才分得开。
3. **只标不删。** `unbiblical`、`hittable/unhittable` 这类在 WordNet 里没有、
   但确实是词的也有一批；所以 `生造形` 只是**单列一格**、默认仍然展示，
   只有结构上不可能是词形的（535 条）才由前端隐藏。**删行等于替用户做判断，且不可逆。**

### 10.3 实测结果与复核命令

```bash
# 1) 先测量（只读，8 节）
./venv_rag/Scripts/python.exe tests/measure_antonym_quality.py

# 2) 回填（默认干跑；--apply 会先把 4.44 GB 备份成 *.pre_antonym_taxonomy.bak）
./venv_rag/Scripts/python.exe data_processing/backfill_antonym_taxonomy.py
./venv_rag/Scripts/python.exe data_processing/backfill_antonym_taxonomy.py --apply

# 3) 守卫
./venv_rag/Scripts/python.exe tests/check_antonym_backfill.py     # 9 组断言
./venv_rag/Scripts/python.exe tests/check_antonym_taxonomy.py     # 5 节 + 2 处自测

# 4) 假绿检验（10 项必须全 HIT，逐字还原后 md5 不变）
./venv_rag/Scripts/python.exe tests/_falsify_v1133.py
```

干跑 = **25,365 条分类行全要改**。真写 **56.3 s 备份 + 16.2 s 单事务**，改 **25,365 行**。
对账结果：`relations` **4,940,254 一条没变**、`relation_categories` **5,156,540 一条没变**、
**非反义分类行签名未变**（行数 + id 和 + 三列长度和）、无孤儿关系、重算一遍 **0 行待更新**。

写入前反义分类槽只有 2 种（kaikki `antonym/antonyms` 18,260 + wordnet `反义关系/反义词` 7,105），
写入后是 4 个子类 × 5 个细类的组合，且 **kaikki 侧的英文字段名一并归一成中文**。

### 10.4 ⚠️ 量得出来但清不掉的：义项级反义被拍平成词级

`buy` 的反义词里有 `cheap`、`disbelieve`、`reject`、`pitch`、`barter`、`pay`、`steal`、`sale`；
`free` 有 `literal`；`hot` 有 `freezing`、`glacial`、`frigid`。
这些**单看都可能是对的**（对某个义项：`buy` 作「相信」解时反义就是 `disbelieve`），
问题是 kaikki 的反义是**义项级**的，被拍平成了词级。

**清不掉的原因**：`relations` / `relation_categories` 里**没有义项 id 可引用**
（`refs` 只有 `line_num`）。要清就得回到源文件按 sense 重建，那是另一项工作。

**所以本项不清洗它，只如实记录。** 量：全部来自 kaikki 且挂 ≥6 个反义词的词有 **434 个**
（`measure_antonym_quality.py` §5）。

> ✅ **V11.40 给了另一条路（不是清洗，是「另开一份义项级的」）**：既然主库结构上补不了义项 id，
> 就接一份**源生就是义项级**的数据 —— Open English WordNet 2025 写进独立小库 `data/oewn.db`
> （41.5 MB / 185,129 义项 / 7,988 条义项级反义），界面并列展示、**明确不做对齐**。
> `buy` 在那边是「购买」义项 → `sell`、名词义项**没有反义**，而主库这 8 个依旧原样留着。
> **两条结论同时成立**：主库的清不掉（本节不变），义项级信息改用另一个库提供（§17）。

### 10.5 ⚠️ 新发现的既存缺陷：kaikki 语义关系的子类名全是英文

改反义时看到：`kaikki` 侧的 `relation_categories.sub_category` 是**英文字段名**
（`antonym` / `antonyms`），而 `wordnet` 侧是中文（`反义关系` / `反义词`）——
同一个界面里两套口径。反义这次顺手归一了，**其余 6 个类型没动**：

| sub_category（英文） | 行数 |
|---|---:|
| `related` | 92,805 |
| `synonym` | 41,816 |
| `hyponym` | 34,735 |
| `coordinate` | 5,433 |
| `meronym` | 4,719 |
| `hypernym` | 3,533 |
| **合计** | **183,041** |

**没在本项内修**，理由：那是纯展示命名缺陷，与反义清洗无关；混在同一次提交里
会让「只有反义行变了」这个验证结论变浑。**单独一项、十分钟的活**，已记入待办。
> ✅ **V11.89 已修**：6 种全部归一为中文（`related` → 相关关系 / `synonym` → 同义关系 / `hyponym`、`hypernym` → 上下位关系 / `coordinate` → 并列关系 / `meronym` → 部分整体关系），**183,041 行**。修了两处而不是一处：① 回填脚本 `data_processing/backfill_relation_names.py`；② **生产者** `build_unified_index_v2.py` 改成走 `wordnet_fields.classify()` —— 不改生产者的话，重建一次索引这些英文名会原样回来（V11.33 的反义中文也会一起丢）。判据只认「`sub_category` 恰好等于某个 `relation_type` 键名」，表外 ASCII 一律不改只报数。


---

## 11. 第 3 项落地记录（V11.34，2026-10-17）

### 11.1 原文那句话有两处不准，先订正

原文（§3 表格）：「`definitions` 本就逐义项，只需在查询/展示层拆」。两个问题：

1. **没有 `definitions` 表**。释义是 `words.definitions` 这一列（JSON 数组
   `[{"pos","text"}]`，全部 2,525,917 个元素都只有这两个键）。所谓「拆」不是拆表，是拆列。
2. **`words` 一行不是「一个词」，是「词 + 词性 + 词源组」条目**。`bank` 13 行、`set` 13 行、
   `run` 9 行 —— 后端 `query_word_metadata()` 把它们按行序拍平成**一个**列表，
   前端再切前 5 条。所以问题从来不是「义项存得不够细」，而是**展示时把条目的边界抹掉了**。
   实测：26,097 个词超过 5 条，其中 **12,732 个（48.79%）的前 5 条全部来自第一个条目**，
   而它们恰好是 `draw`（211 条 / 7 条目）、`run`（183/9）、`break`（182/8）、`cut`（155/9）、
   `take`（149/6）、`set`（147/13）这些**最高频的词**。

### 11.2 实测基线（全部由 `tests/measure_polysemy_gap.py` 一条命令产出）

| 指标 | 数值 |
|---|---:|
| `words` 行数 / 不同词形 / 平均每词行数 | 2,380,743 / 1,412,855 / **1.69** |
| 释义项总数 → 拍平后 | 2,525,917 → **2,000,934**（跨行去重 524,983、行内重复 49,361） |
| 没有释义的行 / 词源文本为空的行 | 259,729（10.91%） / 1,371,159（57.59%） |
| 拍平后超过 5 条的词 | 26,097（**1.85%**） |
| 其中「前 5 条全来自同一个条目」 | **12,732（48.79%）** |
| 被前 5 条完全挡住的「条目×词」 | 85,571（3.59%） |
| 词性字符串种类 | **31 种**（`adj` 319,211 / `adjective` 21,479，后者全来自 wordnet） |
| 同源同词性多行（真同形组） | 29,801 组，词源文本能区分开的只有 **10,472（35.14%）** |
| 跨源同词性多行（不是同形异义） | 702,556 组 |
| `sources` 字典「同源只留一行」挡住的 | **144,884 行（6.09%）** |

### 11.3 改了什么（**库一条没动**，这次是纯代码）

| 文件 | 改动 |
|---|---|
| `web_service/pos_norm.py`（新） | 词性**唯一权威**：11 条别名（`adjective→adj` 等）+ 29 个中文标签 + 29 个排序位。前端**不另写一份表** |
| `web_service/web_api.py` | `query_word_metadata()` 新增 `entries`（逐条目：`source` / `pos` / `pos_labels` / `pos_rank` / `definition_count` / `def_indices`）；`merged.pos_list` 归一后去重；`API_VERSION` → **V11.34** |
| `frontend/vue_latest/js/app.js` | 新增 `definitionGroups` / `visibleDefinitionGroups` / `hiddenDefinitionGroupsCount` / `visibleDefinitionIndices`；释义翻译改成「按可见下标翻」而不是「写死前 5 条」 |
| `frontend/vue_latest/index.html` | 释义区按组分块渲染；单组词不加组标题（保持 V11.3 的扁平样子） |
| `frontend/vue_latest/css/style.css` | `.def-group` / `.def-group-head` / `.def-expand-btn` |

**`def_indices` 是「归属分区」**：同一句释义被多个条目重复收录时（跨源重复、同条目内部重复），
只算给**第一个**收录它的条目，因此 `sum(len(e['def_indices'])) == len(merged['definitions'])`
且下标正好覆盖 `0..n-1`。这条不变量由 `tests/check_polysemy_split.py` §2 断言
（含独立复算 + 内建自测，防止守卫空转）。

### 11.4 组标签为什么是「词性 + 序号」而不是词源

`bank` 的名词确实是 3 组（银行 / 河岸 / 堆）。但**只有 35.14% 的同源同词性组**词源文本不同，
其余 64.86% 连词源都区分不开（wordnet / unimorph 等源根本没有词源字段）。
把词源印在组标题上，要么一多半是空的，要么是 `Proto-Indo-European *bʰeg-` 这种用户看不懂的东西。
所以标签只写**后端归一后的词性 + 重名时的序号**（`名词①` / `名词②`），让它下面的释义自己说话。

### 11.5 已知未修（都记在案，不在本项内动手）

1. ✅ **V11.90 已修**：`sources[source]` 现在是**该源全部条目的列表**（原来赋值不追加，挡住 144,884 行 = 6.09%）。先量了代价才改 —— `sources` 占整份响应 3.63%，改后该字段 +94%、整份响应 +3.4%；仓库内 0 个读者（前端只读 `merged` / `entries`，唯一读键集合的 `check_polysemy_split.py` §1 键不变），所以**不做**「老形状 + `sources_all` 并存」（那会让同一批正文在响应里出现两遍，且两套形状永久共存）。不变量由 `tests/check_word_payload.py` §6 独立复算：`sum(len(v)) == words 表行数 == len(entries)`。
2. **义项级反义被拍平成词级**（§10.4，`buy → cheap`）依然清不掉 —— 本项新增的 `entries`
   是**行级**视图，`relations` 里仍然没有义项 id，两者解决的不是同一个问题。
3. **专名（`name`）义项默认排在最后但仍会占位**：`happy` 的 `name` 组有 10 条
   （「A male given name」）。本项只做排序（`pos_rank=28`），不做过滤 ——
   过滤掉就等于替用户决定「什么义项不值得看」，这条判断不该由代码单方面做。

---

## 12. 第 4 项落地记录（V11.35，2026-10-17）

### 12.1 原文有两处不准，先订正

**① 「语域覆盖 14.7%」不成立，实际是 9.76%。**
旧值拿「语域标签出现次数」当分子、「条目数」当分母 —— 两个分母混着用。
正确口径是**义项级**：`174,421 / 1,787,236 = 9.76%`。
顺带把另外两个分母也量出来，免得再混：

| 口径 | 值 | 分子 / 分母 |
|---|---:|---|
| 义项级 | **9.76%** | 174,421 带语域的义项 / 1,787,236 全部义项 |
| 条目级 | **9.75%** | 145,583 带语域的条目 / 1,492,836 全部条目 |
| 词级 | **132,333 个词** | 源里词型未归一，不能与上面两个百分比并列 |

**② 「15 种标签 / 220,099 次」是逐行子串计数的产物，实际 14 种 / 190,878 次。**
旧表是用 `grep`-式子串在整行 JSON 上数出来的，于是 `formal` 把 `informal` 数了进去、
`archaic` 命中了词源正文里的「archaic」。按**数组元素**精确计数后是 14 种、190,878 次
（`tags` 字段共 627 种、2,666,869 次，语域只占 7.16%）。

**③ 还有一处原文没提的关键事实：`words` 表根本没有 tags 列。**
`build_unified_db.py:161-166` 只取 `sense['glosses']`，`sense['tags']` 与 `sense['topics']`
**整段被丢掉** —— 所以这不是「标签太稀疏」，是「源里有、库里 0 条」，
与 §0 那张表同一个病。这也解释了为什么之前一直没人在界面上见过语域。

### 12.2 实测基线（`tests/measure_register_gap.py`，9 节，一条命令产出）

| 指标 | 数值 |
|---|---:|
| kaikki 源文件 / 行数 / 义项数 | 3.3 GB / 1,492,836 / **1,787,236** |
| 义项带 `tags` / 带 `raw_tags` / 带 `topics` | 69.75% / **0.71%** / 13.03% |
| `tags` 词表 / 出现次数 | **627** 种 / 2,666,869 次 |
| `topics` 词表 / 出现次数 | **721** 种 / 849,228 次 |
| `raw_tags` 词表 | 5,880 种（只占 0.71% 义项，另两套自由文本口径） |
| 命中语域表的标签 | **14** 种 / **190,878** 次 |
| 看着像语域、故意没纳入的态度标签 | 11 种 / **65,568** 次（§12.7） |
| 带语域的条目里**全部**义项都带标签 | 116,569（**80.07%**） |
| 带语域的条目里**只有部分**义项带标签 | 29,014（**19.93%**） |
| 一个义项带几个 topic（平均） | **3.65** 个 |
| topics Top-80 的累计覆盖 | **90.23%**（长尾：48 种只出现 1 次） |
| WordNet `domain_topic` | 21,777 条 / 8,679 词 / **836** 个 target（§12.8 有坑） |
| 同一文本撞不同语域的条目 | **278** 条（所以按「文本」打标几乎安全，但不是零） |

### 12.3 改了什么

| 文件 | 改动 |
|---|---|
| `web_service/register_taxonomy.py`（新） | **唯一权威**：14 个语域 code → (code, 中文, 组)，6 个组 + 固定排序位，80 个主题中文名，`register_of` / `registers_of_raw` / `primary_topic` / `register_group_rank`。表外一律返回 `None`，**绝不猜** |
| `data/unified_db/vocabulary.db` | 新表 `word_sense_tags(word_id, def_index, kind, tag, rank)`，主键 `(word_id, def_index, kind, tag)`；写入 **1,068,425 行**（register 195,854 / topic 872,571），覆盖 **317,369** 个 `words` 行 |
| `data_processing/backfill_sense_tags.py`（新） | 默认干跑，`--apply` 才写；两遍流式（先全表 topic 频次定 `rank`，再逐行落库）；写前备份 4,463,333,376 B、单事务、写后 7 项不变量 + 旧表前后签名比对 |
| `web_service/web_api.py` | `query_word_metadata()` 新增 `definition_tags`（键是**释义下标**）与 `tag_stats`（`available` / `register_defs` / `topic_defs` / `topics_total` / `topics_shown` / `topics_hidden`）；每个 `entry` 新增 `registers`（本组义项语域并集）；`API_VERSION` → **V11.35** |
| `frontend/vue_latest/js/sense-tag-module.js`（新） | `definitionTags` / `tagStats` / `registerSummary` / `tagMismatch` / `defRegisters(i)` / `defTopics(i)`。**模块里没有任何中文标签表** —— 标签文案全部来自后端（铁律 12） |
| `frontend/vue_latest/index.html` | 释义区顶部一条汇总（语域 chips + 「另有 N 个领域标签未显示」+ 不一致告警）；每条释义下挂自己的标签 |
| `frontend/vue_latest/css/style.css` | `.def-tag-summary` / `.def-tags` / `.def-tag` + 6 个组色 |
| `frontend/vue_latest/js/app.js` | 挂载模块（`...senseTagModule`），只做转发，不写逻辑 |

> **两处行数比源侧略大是正常的**：一个义项里的多个非空释义会各生成一行定义，
> 标签随之复制（register 195,854 / 190,878 = 1.026，topic 872,571 / 849,228 = 1.027，
> 两个比值一致，正是「平均每个带标签义项 1.03 个非空释义」）。**不是重复计数。**

**语域只覆盖 kaikki 行**：9.69% 的 kaikki 释义带语域、12.96% 带主题。
其余四个源（wordnet / unimorph / wiktionary 派生 / 自建词族）**源里就没有这个字段**，
不是回填漏了 —— 所以界面上「这个词没有语域标签」不能读成「它是中性语域」。

### 12.4 为什么必须是义项级，不能按词打标

`bank` 就是反例：它的第 5 条释义「Money; profit.」标了 `slang`，第 1 条「A branch office…」没标。
按词打标的结果是把 `bank` 整个词标成「俚语」——**用户会以为「银行」义项也是俚语**。

这不是个例：带语域的条目里 **19.93%（29,014 条）只有部分义项带标签**。
两条量化证据都进了守卫：
- 源侧 29,014 条（`measure_register_gap.py` §3）；
- 库侧按行复算 **29,012** 行（`check_sense_tags.py` §3，含**内建自测**：
  造一个「2 条释义只有 1 条带标签」的内存库必须数出 1，全带的必须数出 0，
  防止判据恒返回常数）。

两个数统计单位不同（源侧按条目、库侧按行且只算非空释义），量级一致即可作证据，
**没有做逐条对齐**。

### 12.5 `def_index` 对齐是证出来的，不是假设的

`word_sense_tags.def_index` 必须指向 `words.definitions` 里那第几条。这个对应关系靠一条性质：
`build_unified_db.py` 按 sense 顺序、对**每条非空 gloss** 追加一个条目。所以
「源里第 k 条非空 gloss == 库里第 k 条 definition」。

- **先证性质**：`build_unified_db.py:161-166` 是「按 sense 顺序、对每条非空 gloss 追加一个条目」，
  所以非空 gloss 与 `definitions` 元素是**一一对应**，没有被跳过、没有重排。
- **再全量硬拦**：回填时逐行断言 `len(defs) == cnt[line_no]`，不符就记入 `mismatch`
  （攒到 10 条即停），扫完**整事务 `ROLLBACK`**、一行都不提交。
  干跑对**全部 1,492,835 行**（不是抽样）核对，0 条不符，才允许 `--apply`。
- **再独立验**：守卫 §3 用 SQL 复算「`def_index` 不越界」「topic 的 rank 从 0 连续且 rank=0 唯一」，
  不复用回填脚本的判据。

> ⚠️ **`def_index` 不是 API 的键。** 库里的 `def_index` 是「**那一行**里的第几条」，
> API 的 `definition_tags` 键是「`merged.definitions`（跨行去重后）里的第几条」。
> 两者按构造就不同 —— 守卫一开始就是拿两个下标直接比，报出
> `API [5,13,30,40] / 库 [3,5,6]` 的假失败。**已改成按释义文本对账**
> （`check_sense_tags.py` §5），这才是能互相印证的东西。

### 12.6 「最具体的那一个主题」凭什么这么判

`topics` 是**层级累积**的：一个有机化学义项会同时带
`natural-sciences` + `sciences` + `physical-sciences` + `chemistry` + `organic-chemistry`。
实测平均 **3.65 个/义项**，全列给用户等于把 5 层分类树拍成一排。

判据：**取全表出现频次最低的那个 topic**，同频按字典序。
依据只有一条可测事实 —— **越具体的类目，挂的词越少**
（topics 频次从 99,022 → 78,167 → 64,201 → 38,483 → 16,299 单调递减）。
不引入任何「哪个类目更高级」的人工先验。

再配一张 **80 个主题的中文名收敛表**（Top-80 累计覆盖 **90.23%**）。
表外的 641 种 topic **照样入库、不显示**，并把条数报给前端
（`tag_stats.topics_hidden`）——**不静默丢弃**（铁律 10）。

### 12.7 为什么把「态度标签」排除在语域之外

`derogatory` / `vulgar` / `humorous` / `offensive` / `euphemistic` / `idiomatic` /
`uncommon` / `broadly` / `usually` / `especially` / `often` 共 **65,568** 次，
看着和语域很像，但它们是**说话人的态度**，不是**使用场合**。
混进来会把「骂人的词」和「古语词」摆在同一个 chips 行里，用户没法用同一个心智模型理解。

**归路线图第 10 项（情感/态度）**，本项只把它们列进
`NOT_REGISTER_BUT_USAGE` 并写进守卫断言（不许任何一条混入 14 个语域 code）。

### 12.8 已知未修（都记在案，不在本项内动手）

1. **641 种 topic 入库但不显示**（721 种里只收敛了 80 个）。要全显示得把 721 个都写中文名，
   而且长尾 48 种只出现 1 次 —— 收益极低。当前做法：报数，不静默。
2. **WordNet 的 836 个 `domain_topic` 名字其实是同义词重复**。按词集去重后只有 **458** 个不同词集，
   208 组共享同一词集、折叠掉 378 个名字（`law`/`jurisprudence`、
   `war machine`/`military`/`armed forces`/`armed services`/`military machine`）。
   所以「836 个主题域」是虚数，**没有拿它当展示清单**；且它全部挂在同一个分类槽里，§9.4 的老问题仍在。
3. **语域只覆盖 kaikki 一个源**（§12.3 末尾）。另外四个源需要各自的语域数据源，本项目没有。
4. **`raw_tags`（5,880 种）没有用**。它是 kaikki 另一套自由文本标签，0.71% 的义项才有，
   与 `tags` 部分重叠 —— 要用它得先证明两者不冲突，本项没做。

---

## 13. 第 5 项落地记录（V11.36，2026-10-17）

### 13.1 原文有一处不准，而且底下还压着一个既存缺陷

**① 「503 个文本文件 / 118 万词符 / 69,944 去重小写词型」三个数都不准**（§4 已订正）：
真实语料 **500** 个文件（504 个 zip 条目里 3 个是 `CONTENTS`/`cats.txt`/`README` 元数据），
whitespace token 1,161,192（其中 **12.73% 是标点**），去重词型 **46,695**、真词 token **998,360**。

**② 原文没写、但决定整个方案的一条：`brown.zip` 是带词性标注的。**
`The/at Fulton/np-tl County/nn-tl …` —— 于是现有的
`web_service/word_family.py::count_words()`（`[A-Za-z]+` 在**整行原文**上 `findall`）
把 `np` / `tl` 切成了「单词」。它本意是靠「只保留全小写」过滤掉专名，
而 **`np` / `tl` 本来就是全小写**，一条都没挡住：

| 实测（`tests/measure_collocation_gap.py`） | 数值 |
|---|---:|
| 旧 `word_freq` 频次第一的「词」 | **`nn`（169,970 次）** —— `the` 才 62,946 |
| `in` 的频次 | 旧 **142,488** → 真值 **21,337**（6.7 倍） |
| 只被旧实现数出来的「小写词」 | **775 种 / 772,939 次** |
| 其中纯标签串 | **241 行 / 772,405 次** |
| 元数据文件贡献的「词」 | `af`(996) / `american`(569) / `york`(302) … 共 **5,069 行** |

**这条不是「搭配」的问题，是词族排序（V11.18 的语料词频）一直用着被污染的信号** ——
而界面上一丝异常都看不出来。本项把它一并修掉。

### 13.2 实测基线（`tests/measure_collocation_gap.py`，6 节，500 个文件全量两遍）

| 指标 | 数值 |
|---|---:|
| 词型 / 真词 token | **46,695 / 998,360** |
| 候选 target（普通名/动/形，频次≥5） | **11,282** |
| 候选搭配词（频次≥2） | **26,664** |
| 语料词型 ∩ 主库词形 | 41,003（87.8% 词型，覆盖 **99.13%** token） |
| **主库 1,412,855 词形里在语料出现过的** | **41,003（2.9%）** |
| 实词 count≥2 的覆盖 | 70.7%（7,977 target / 89,999 对） |
| **实词 + 介词/小品词 count≥2** | **94.2%（10,628 / 149,051）** |
| 实词 + 介词 count≥3 | 74.2% |
| 全部词性 count≥2 | 99.6%（代价：`the`/`and`/`is` 也成了搭配） |
| PMI≥3 的 8,556 对里「至少一端频次 <50」 | **52.8%**（<20 的 24.9%、任一端专名 4.8%） |

### 13.3 改了什么

| 文件 | 改动 |
|---|---|
| `web_service/brown_corpus.py`（新，249 行） | **语料读取唯一实现**：`TEXT_FILE_RE`（`ca01` 式命名，不用黑名单）、`norm_tag`（剥 `fw-`/`a+b`/`-tl`/`-hl`/`-nc`/`$`/`*`）、`POS_LABEL`（68 条中文，**表外 `None`**）、`is_word`（`^[a-z]+(?:['\-][a-z]+)*$`）、`tokenize` / `iter_sentences`（≥90% token 带 `/` 才按标注拆，纯文本分支保持旧语义）。带 6 组自检 |
| `web_service/word_family.py`（改） | `count_words()` 改用 `brown_corpus.tokenize()`，删掉自己的 `_TOKEN_RE` 与 `import zipfile`；`word_freq` 重建 **21,435 → 21,569 行**，纯标签串 **241 → 0**，`tests/test_word_family.py` 101/101 仍全绿 |
| `data_processing/build_collocations.py`（新，253 行） | 两遍流式构建：先词频/词性，再窗口 ±4 句内共现；**默认干跑**、`--apply` 才写；先写 `.tmp` 再 `os.replace`；丢弃 count<2（1,228,788 对）与词性不合格（130,830 对）**都报数** |
| `data/collocations.db`（新库，6.4 MB） | `collocations(word, side, colloc, count, pmi, pos, colloc_freq)` 主键 `(word, side, colloc)` / `targets(word, freq, pos)` / `meta`（`window`·`min_count`·`min_target_freq`·`corpus_tokens`·`corpus_files`·`corpus`·`targets`·`rows`·`built_at`） |
| `web_service/collocation.py`（新，182 行） | 查询层：`content`（实词）/ `function`（介词·小品词）两组分开，**门槛从 `meta` 读**；`CONTENT_MIN_PMI = 1.0` 只当门槛；两组都「次数优先、PMI 做并列次序」 |
| `web_service/web_api.py`（改） | 新接口 `GET /api/word/<w>/collocations?limit=8`（上限 30，只影响显示）；`--colloc-db` 启动参数（`off` 可关）；`API_VERSION` → V11.36 |
| `frontend/vue_latest/js/collocation-module.js`（新，147 行）+ `index.html` + `style.css` | 「🧩 搭配」面板：左右 × 实词/介词四组、次数分档配色、`collocHidden` 报数、`db-missing`/`no-data` 两种空状态、`collocMatchesWord` 防串台。**前端不存阈值与中文词性表** |

### 13.4 为什么是独立小库，而不是往主库加表

按 ARCHITECTURE §5 规则 11 的四问：

1. **要不要与主库逐行 JOIN？** 不要 —— 搭配是**词级**的，主库一行是「词+词性+词源组」条目
   （`bank` 13 行），挂 `word_id` 就得先决定「挂哪一行」，而这个问题没有正确答案。
2. **能不能从源重建？** 能，`build_collocations.py --apply` 约 2 分钟。
3. **体积？** 6.4 MB。
4. **主库能不能不写？** 能，而且**本项一行都没写**。

所以：**派生数据 → 独立小库**。键是**词形文本**，`--colloc-db off` 就等于关掉这个功能。

### 13.5 实测结果与复核命令

```bash
# 0) 先量（只读，约 2 分钟）
./venv_rag/Scripts/python.exe tests/measure_collocation_gap.py

# 1) 重建词频（改坏了 `word_freq` 就重跑这一条，约 5 秒）
./venv_rag/Scripts/python.exe web_service/word_family.py --freq-only
./venv_rag/Scripts/python.exe tests/test_word_family.py            # 101/101

# 2) 建库（先干跑看数，再 --apply）
./venv_rag/Scripts/python.exe data_processing/build_collocations.py
./venv_rag/Scripts/python.exe data_processing/build_collocations.py --apply
#   产出：149,123 行（左 74,349 / 右 74,774；实词 90,071 / 介词·小品词 59,052）
#         覆盖 10,628 个 target，每 target 平均 14 行，库 6,369,280 B，meta 9 条

# 3) 守卫（130 项断言）
./venv_rag/Scripts/python.exe tests/check_collocations.py
./venv_rag/Scripts/python.exe web_service/brown_corpus.py          # 自检 6 组

# 4) 假绿检验（15 项必须全 HIT，且逐字还原后 md5 不变）
./venv_rag/Scripts/python.exe tests/_falsify_v1136.py
```

### 13.6 ⚠️ 如实记录：这个功能的边界

1. **97.1% 的主库词形永远不会有搭配**：1,412,855 个词形里只有 41,003 在 Brown 出现过。
   界面上「这个词没有搭配」只能读成「**这 100 万词语料里**没有」。
2. **654 个 target 一条搭配都没有**（所有共现都 < `min_count=2`），返回 `no-data` + 门槛说明。
3. **小语料 PMI 压不完**：`set` 左侧仍有 `hereunto(7)`，`take` 左侧仍有 `let(16)`/`people(6)`。
   两组分离 + PMI≥1 只压住最坏的一批，**根治要更大语料，本项没做**。
4. **语料是 1961 年的 Brown**（美式、书面），搭配不代表当代口语。
5. 本项**只统一了两处语料读取**（`word_family` 与新构建脚本）；
   `data_processing/` 里若还有别的脚本自己切语料，**没有逐个排查**。

## 14. 第 6 项落地记录（V11.38，2026-10-17）

### 14.1 先订正覆盖率：「有条目」不等于「有答案」

`docs/EXTERNAL_DATA_SOURCES.md` 给这一项铺路时量过 SentiWordNet 的覆盖，写的是
**69.37% / 85.60% / 95.07%**。开工重算，**三个数全部虚高**：

| 口径 | 实词搭配词覆盖 | 按共现次数 | 能算语义韵的 target |
|---|---|---|---|
| 「词典里有这个条目就算覆盖」（原口径） | 7,276 / 10,489 = 69.37% | 85.60% | 7,564 = 94.82% |
| 「查到了，但它没告诉你任何褒贬」→ 有非零极性 | 3,841 = 36.62% | 54.01% | 6,421 = 80.49% |
| 再加「≥25% 的义项有极性」→ **采用** | 3,130 = **29.84%** | **33.66%** | 5,362 = **67.22%** |

根因：**76.33% 的 synset 是纯客观的**（`Pos=Neg=0`）。这也是第 7 项「共现网络」与
第 10 项「情感极性」共用的教训 —— **分母里混着「没数据」的东西，覆盖率会系统性虚高**。

### 14.2 三个聚合决定（都是量出来的）

1. **只用非零义项**：全平均把 `kill` 从 **-0.238** 稀释成 **+0.000**。
2. **按义项序号 `1/N` 加权**：与等权相比平均绝对差 0.0040，但 **1,136 个词形极性方向翻面**。
3. **`share ≥ 0.25` 当可用性门槛**：`bank` 1/18 = 0.056 → `polarity=null`（不给 +0.375）。

### 14.3 改了哪几个文件

| 文件 | 改动 |
|---|---|
| `data_processing/build_polarity.py`（新，321 行） | 流式读 13 MB 的 SentiWordNet → 独立小库 `data/polarity.db`（1,826,816 B）；默认干跑，`--apply` 才写 |
| `web_service/polarity.py`（新，331 行） | 只读查询层：单查 / 批量 / 聚合共用 `_batch_rows`；门槛从 `meta` 读，缺键报错不猜 |
| `web_service/collocation.py`（改） | 加 `include_all=True` 返回未截断的 `all_content`（语义韵要用全量算），**判据仍只有一份** |
| `web_service/web_api.py`（改） | `/collocations` 每条实词搭配加 `polarity*` 四个字段 + 顶层 `prosody`；`--polarity-db`（`off` 可关）；`API_VERSION` → V11.38 |
| `frontend/vue_latest/js/collocation-module.js`（改，147 → 290） | 六档极性标记（介词组不标）+「搭配倾向」块（分数 / 证据量 / 主导词 / 四种未计入） |

### 14.4 为什么不做 synset 对齐

SentiWordNet 3.0 挂的是 WordNet 3.0，直觉上能与 OEWN 对齐 —— 实测**按 offset 只中 0.005%**
（OEWN 重新排版，偏移整体错位），按「词 + 义项序号」才到 80.48%。对齐成本高于收益，
而且本项要的是**词级搭配倾向**，所以极性只按词形聚合（跨 POS 合并 7,399 个词形 = 5.02%）。

### 14.5 ⚠️ 如实记录：这个功能的边界

1. **语义韵 ≠ 这个词自身的褒贬**：`bad` ≈ **+0.027**，因为它头号搭档是 `good`×12
   （`good or bad` 对举）；`enemy` +0.032、`sad` +0.249 同理。换词性组救不了
   （G1 11/14、G2 9/12、G3 11/14、G4 10/11）→ 界面必须显示主导词并写明这句话。
2. **只有 29.84%（3,130 / 10,489）的实词搭配词能给出极性**：另有 **6.78%（711）** 是
   `low-share`（查到了但义项太薄，`polarity=null` 且保留 `polarity_raw`），其余是
   「词典说它客观（`objective`）」或「词典不认识（`not-found`）」。
   **这五种状态必须分开渲染，不许合并** —— 合成一种就等于把「没查」说成「中性」。
3. **不含 PMI 加权**（只按共现次数）→ 高频虚词搭配影响偏大。
4. **多词表达 43.57% 不入库只报数**（`ready_to_hand` / `out_of_reach`）。
5. **闭类词永远 `not-found`**（WordNet 不收 `the`/`of`/`to`/`and`）—— 数据事实，不是缺陷。
6. 本项**只做了「搭配词的褒贬」**；「这个词自身的情感极性」是第 10 项，**仍依赖外挂词典**。

### 14.6 复核命令

```bash
./venv_rag/Scripts/python.exe data_processing/build_polarity.py            # 干跑，只报数
./venv_rag/Scripts/python.exe data_processing/build_polarity.py --apply    # 真写库（约 20 秒）
./venv_rag/Scripts/python.exe tests/check_polarity.py                      # 170 项断言
./venv_rag/Scripts/python.exe tests/_falsify_v1138.py                      # 13 项全 HIT
```

---

## 15. 第 8 项落地记录（V11.39，2026-10-17）

> 注意编号跳跃：第 7 项「共现网络」**还没做**，第 8 项先做了 —— 因为它是
> `docs/EXTERNAL_DATA_SOURCES.md` 排定的**外部数据源第 3 步**，两件事是同一件活。

### 15.1 原文那一行的理由不准，而且错在「瓶颈在哪」

§7 表格里原本写的是：

> 现表 21,435 行且带「出现 ≥2 次」阈值（`web_service/word_family.py:533`）；
> Brown 词型 69,944 → 空间在放宽阈值/换语料

三处都站不住：

1. **21,435 是 V11.36 之前的数**，重建后是 **21,569**（纯标签串 241 → 0）。
2. **69,944 也不对**，真词型是 **46,695**（旧值把词性标注串当成了词，见 §13.1）。
3. **最关键的是方向错了**：瓶颈**不是表的行数**，是**覆盖率**。抽样 400 个词族 /
   **32,813 个候选成员**实测 —— Brown 命中 **931 = 2.84%**，wordfreq 命中 **7,204 = 21.95%**。
   也就是说**过去 97% 的成员根本没有词频信号**，第五级退化路径（义项数）实际上一直是主排序。
   放宽阈值只能把 2.84% 抬一点，换语料才动到分母。

### 15.2 实测基线（全部可复现）

| 量 | 实测值 | 说明 |
|---|---|---|
| `iter_wordlist('en')` | **321,180** | **不是英语词表**，是「英语语料里出现过的 token 表」，末尾混着 `ānanda` / `вопросы` / 🌧 / 👶🏻 / 🤞🏽 |
| 其中纯 `^[a-z]+$` | **289,023 = 89.99%** | 入库的就是这部分；丢弃 **32,157 = 10.01%** |
| 丢弃分类 | 含数字 6,517 / 含撇号 18,792 / 含点号 2,213 / 非 ASCII 5,185 / 纯 ASCII 但非 `[a-z]` 26,972 | **五类互不排斥、不能相加**：相加 59,679 ≠ 并集 32,157。含连字符 / 空格 / 大写 **各 0 条** |
| `zipf` 分布 | min **1.01** / max **7.73** / distinct **562** | **一条 0 都没有** —— 所以 `0` 只能表示「查不到」 |
| 分档 | 极常见 1,061 / 常见 6,019 / 一般 21,258 / 少见 61,318 / 罕见 199,367 | 阈值 5.0 / 4.0 / 3.0 / 2.0 / 0.0，只写在 `build_wordfreq.py` 的 `BANDS` |
| 对主库词形覆盖 | **192,642 / 1,412,855 = 13.63%** | 纯字母**且**查得到；旧文档的 13.83% 是「lower 后在词表」的宽口径（把带撇号的也算进去了） |
| 名次 → zipf | #1 the 7.73 / #100 much 6.00 / #1,000 allow 5.01 / #5,000 swiss 4.21 / #20,000 nighttime 3.27 / #50,000 brokeback 2.51 / #100,000 secondo 1.90 / #200,000 ugr 1.31 | 只作对照写在这里，**库里故意不存 rank 列** |

### 15.3 两个致命形态（不先量就会把假值写进库）

**① `zipf_frequency()` 会先分词再查。**

```python
zipf_frequency('e-mail')      # 4.61  ← 这是 'mail' 的值
zipf_frequency('well-known')  # 5.3   ← 这是 'well' + 'known' 的值
# 但 'e-mail' / 'well-known' 都不在 iter_wordlist('en') 里
```

「能取到值」不等于「这个词有这个值」。所以唯一正确顺序是：
**先用 `iter_wordlist` 当白名单 + `^[a-z]+$` 过滤，再取值**。反过来写就会把假值带进库。

**② `zipf = 0` 不是「很罕见」，是「查不到」。**
词表里最低就是 1.01。所以查询层查不到时给 `zipf: None` + `reason='not-found'`，**绝不给 0**
（这是「用 0 冒充语义」的第三次：V11.35 `0 or X`、V11.38 `polarity=0`、V11.39 `zipf=0`）。
前端判空写 `!(m.zipf > 0)` 而不是 `=== null`，tooltip 必须写「**不等于**它罕见」。

### 15.4 改了什么

| 文件 | 改动 |
|---|---|
| `data_processing/build_wordfreq.py`（新，269 行） | 建 `data/wordfreq.db`（**289,023 行 / 9,637,888 B**）。默认干跑；`--apply` 才写；先 `.tmp` 再 `os.replace` |
| `web_service/zipf.py`（新，262 行） | 只读查询层。**故意不叫 `wordfreq.py`** —— PyPI 上有同名包就是数据源，`import wordfreq` 会拿到哪个取决于 `sys.path`。单查 / 批量 / 覆盖率三个入口共用 `_batch_rows`（分块 900，SQLite 999 变量上限） |
| `web_service/word_family.py` | `_rank_key` 加 `zipf` 当第一信号；`_has_freq_table()` 判「表在不在」；下发 `signals`（四档 `ranking` + `ranking_text`），members 每项加 `zipf` / `zipf_band` / `zipf_band_label` |
| `web_service/web_api.py` | `API_VERSION` → **V11.39**（自 V11.19 起第八次）；`--wordfreq-db`（`off` 可退回 Brown 口径） |
| `frontend/vue_latest/js/family-module.js`（270 → 330 行） | 8 个新名字：`familyZipfBadge` / `familyZipfBand` / `familyZipfTitle` / `familyBrownBadge` / `familyBrownTitle` / `familyHasFreq` / `familySignalSummary` / `familyRankingText`。**档位中文与排序说明都不写死，全由接口下发** |
| `index.html` / `style.css` | `.family-freq` 行（当代 / 1961 / 无词频信号）+ `.family-signal-note` 排序说明 + `.family-signal-hint`（两条口径只用来排序、不相加） |

**`zipf` 没有落进 `word_family.db`** —— 那会是同一份数据的第二份存储。
查询期从 `wordfreq.db` 读、作为响应字段下发，同时满足「新增一列」的验收口径与「一个概念一套存储」。

### 15.5 两个信号怎么并用（定案）

```
Zipf（当代对数 0–8）→ Brown 次数（1961）→ 义项数 → 共享词干数 → 词长 → 词形
```

- **只做字典序，绝不相加**：对数值与次数量纲不同，加权求和是**伪造精度**（权重无法被外部事实反驳）。
- **Zipf 排第一**：覆盖率 21.95% vs 2.84%，且晚 60 年。
- **Brown 仍排第二**：词表里只有 **562** 个不同 zipf 取值（`1.01` 上并列 3,507 个词），长尾并列要靠次数分开。
- **降级分三档**：`wordfreq.db` 缺失 → `corpus-freq`（回到 V11.18 行为）；`word_freq` 表也没了 → `senses-only`。
  `status.ranking` 与 `signals.ranking_text` 如实报当前口径。
- ⚠️ **判「表在不在」不能用 `bool(freq)`**：`crypt` 族 184 个候选在 Brown 里命中 **0** 个，
  用它判会让同一份库在不同词族上给出不同的 `ranking`。改用 `SELECT 1 FROM word_freq LIMIT 1`。

### 15.6 改动前后对照（**变化 ≠ 改进**）

`tests/measure_zipf_ranking.py`：同一批 400 个词干（`family_stems` 成员数 8–200，按成员数降序取，
确定性）、**同一份生产代码** `get_family()`，只切换 zipf 库在 / 不在：

- **top1 变了 109 / 400 = 27.25%**；**top5 变了 235 / 400 = 58.75%**。
- `crypt`：`cryptozoic > cryptogenic > …` → **`cryptography > encrypt > decrypt > decryption`**
- `speak`：`forspeak > underspeak > respeak` → **`speakeasy > newspeak > speaketh > bespeak`**
- `scap`：`manscape > flatscape` → **`scapegoat > cityscape > soundscape`**
- `tomy`：`cyclotomy > biotomy` → **`laparotomy > craniotomy > osteotomy`**

**判据不能是「变了多少」**，只能是外部英语事实 —— 守卫 §5 钉的是
「`cryptography` 必须排在 `cryptozoic` 前面」。

⚠️ 代价也如实记：`crypt` 族**第 1 名现在是 `cryptocurrency`**（现代派生词顶上来）。
这是排序规则按当代词频工作的**真实结论**，不是 bug。

### 15.7 复核命令

```bash
./venv_rag/Scripts/python.exe data_processing/build_wordfreq.py            # 干跑，只报数
./venv_rag/Scripts/python.exe data_processing/build_wordfreq.py --apply    # 真写库（约 30 秒）
./venv_rag/Scripts/python.exe tests/check_wordfreq.py                      # 140 项断言
./venv_rag/Scripts/python.exe tests/_falsify_v1139.py                      # 12 项全 HIT
./venv_rag/Scripts/python.exe tests/measure_zipf_ranking.py                # 400 个词族前后对照
```

---

---

## 16 第 9 项「程度级阶」：先判不做（2026-10-19）→ 复核翻案（2026-10-20 §16.7）→ **已落地（V11.73，§16.8）**

> 调研全文见 **`docs/DEGREE_SCALE_RESEARCH.md`**（含三轮搜索记录与数据源存档）。
> 测量脚本 `tests/measure_degree_scale.py`。**本项自始至终未改动任何业务代码。**

### 16.1 卡片原判哪里对了、哪里错了

| 卡片原话 | 核实结果 |
|---|---|
| 「没有现成数据」 | **一半对**：WordNet 确实没有（而且是**故意**的，见 16.2）；但学界后来产出 3 套带刻度的公开数据集 |
| 「只能用 `attribute` + `similar_to` 做种子半自动」 | **不成立**：`attribute` 勾出来的是**离散对立值**（alive/dead、male/female），不是单调量级；`size` 维度下只有 `big/large/little/small`，卡片举例的 **`huge/enormous/tiny/gigantic` 全无 attribute 记录** —— 梯子只有半截 |

### 16.2 为什么 WordNet 主动放弃（这不是能力不足，是 ROI 取舍）

Miller 1995 原文明说：**2,500 多个形容词簇里，不到 2% 能组织成有序级阶**，故主动不编码。
剩下 98% 是两类排不了的：**离散对立**（alive/dead —— 没有「更 dead」）和
**关系型**（musical/presidential —— 本质是名词转形容词，不是「多 music」）。

所以「可排序的形容词」这个集合在英语里**本来就小**，数据集小不是抠门，是路的尽头本就不远。

### 16.3 公开源已查尽（三轮，12 个托管平台）

| 轮次 | 范围 | 结果 |
|---|---|---|
| 1 | GitHub | 3 套原数据集 + `ainagari/scalar_adjs` 三合一整合库（首选） |
| 2 | Gitee / GitCode / AtomGit / HF / Zenodo / OSF | 无更优独立数据集；GitCode 镜像 WAF 418；中文侧（大连理工情感本体）是中文情感强度，不匹配 |
| 3 | GitLab / Bitbucket / SourceForge / CODING / 极狐 / Codeberg / SourceHut / Gitea 系 | 均无；另发现 `Mercurium-9/scalar_adj_expression`，其强度排序**直接复用** Garí Soler 代码 → 又一个「下游都收敛到同三套」的证据 |

规模：**185 条 half-scale / 939 个形容词对**（deMelo 87/548、Cocos 77或79/330、Wilkinson 21/61）。
⚠️ Cocos 的 half-scale 数**两处论文不一致**（2018 原文 79 / LREC-Coling 2024 写 77）——
落地若做，**以仓库实际文件数为准，不采信论文数字**。

### 16.4 为什么判断「不值得做」（三条）

1. **覆盖率是千分之零点几**：939 对去重后形容词量级是几百（未下载实测，属估计），
   对 141 万词形 / 494 万条关系，用户查 100 个词不到 1 个能看到程度链。
   > ⚠️ **这条已于 2026-10-20 被实测推翻一半**：数据真拉下来量了 447 个词形（不是「几百」的模糊估计），
   > 「0.3‰」只在「均分于 141 万词形」这个口径下成立；**按使用频率加权（真实查词分布）是 3.77%**。
   > 差 100 倍，见 **§16.7**。三条理由里只有第 2、3 条还没被数字动过。
2. **信息增量只有一个 `<` 号**：`synonym` 已表达「huge/enormous/immense/vast 是一族」；
   而那个 `<` 号本身**带争议**（huge vs enormous 母语者都答不齐），写进界面要背「凭什么这么排」。
3. **机会成本**：落地 = 新小库 + 查询层 + `db_switch` 接入 + 前端模块 + 模板 + 守卫 + 假绿 + 五份文档
   ≈ 一个完整版本周期，换几百个形容词的方向箭头。

### 16.5 这个结论本身是产出

卡片原本看起来是「该做的活」，现在被正确定性成「**不该做的活**」——
世界上真没有更好的数据，因为语言里能排序的形容词就这么多，且学术界十年只用这几套小数据
（实证：2303.02198 数据增强、2404.03301 LLM 探针都在用）。**省下来的一个版本周期就是收益。**

### 16.6 若将来重启（门槛已写明）

只做一个**极便宜版本**才划算：把三套 scale 抽成静态 `degree_scales.json`（约 200 条链），
复用 `/api/word/<word>` 加可选字段 `degree_scale`，前端在现有区块加一行「程度梯度」。
**不建库、不加查询层、不进 `db_switch`**。若要走这条路，先量词形归一化命中率
（`ash-gray`/`pitch-black`/`lit'l` 这类形态，照 OEWN 下划线的教训先量再定）。

### 16.7 2026-10-20 复核：数据真的拉下来量了，「估计」被推翻了

> 测量脚本 **`tests/measure_degree_scale_verdict.py`**（新增，只读，六节，一条命令复现）。
> 数据源：`github.com/ainagari/scalar_adjs`（三合一整合库，14 MB，**不进仓库**，脚本头部有两条 curl）。

**为什么复核**：§16.4 的三条理由里，第 ① 条的括号里写着「**未下载实测，属估计**」。
一个估计撑起来的「不做」，一旦被推翻就白省了一个版本 —— 而实测成本只有 11 秒。

#### (1) 数据规模：不是「939 对」，是 187 条链 / 447 个词形

| 量什么 | 实测 |
|---|---|
| scale 条数 | demelo **87** + crowd **79** + wilkinson **21** = **187** |
| 词形行数 | **649**（`scary \|\| frightening` 算两行） |
| 独立词形（三套并集去重） | **447** |
| 跨源重叠 | demelo ∩ crowd = 42 个词形 |

「939 对」是论文里的形容词对数，**不是可展示的链数**；按本库口径可展示的**有序词对 755 对**。

#### (2) 覆盖率：同一个数据，三个分母差 100 倍

| 口径 | 命中率 | 每 1000 次查询 |
|---|---|---|
| 均分于主库 **1,412,855** 个词形（§16.4 用的就是这个） | **0.032%** | 0.3 次 |
| 均分于 wordfreq 289,023 个词 | **0.155%** | 1.5 次 |
| **按使用频率加权**（真实查词分布，`wordfreq` 的 `10^zipf` 加权） | **3.772%** | **37.7 次** |

另外：最常用 1000 词里有 **73 个（7.3%）** 落在数据里，5000 词里 227 个，10000 词里 300 个。
**用户查的词不是从 141 万词形里均匀抽的** —— 查 `big` 的概率远大于查 `abligurition`。
所以「千分之零点几」这个数只在「把人当随机词形发生器」时成立。

#### (3) 挂上去能不能用：447 / 447 全部命中主库且有释义

| 层级 | 数量 |
|---|---|
| 严格命中且有非空释义 | **447（100%）** |
| 归一化后才命中（`ash-gray` 这类） | **0** |
| 有行但无释义（点进去空页面） | **0** |
| 主库没有 | **0** |

⚠️ 这和 §16.6 里「先量词形归一化命中率」的担心**方向相反**：实测一个都不需要归一化，
数据里的词形与主库键**完全同形**（三套源都是小写单词，没有 `big fat` / `lit'l` 这类）。

#### (4) 结构性发现：三套源是 **half-scale**，不能按「词对并集」合并

这是本轮唯一**会改变实现方式**的发现。原计划是「三套并集去重」，实测不成立：

- demelo 的 87 条里，**28 条连文件名上那两端都不在**（`alarming-unalarming` 里只有
  creepy / scary / frightening / terrifying / sinister），59 条只有一端；
- **同名文件在不同源里是不同的一半**：`beautiful-ugly` 在 demelo 是
  `handsome / lovely / gorgeous < beautiful / pretty / attractive`（正面这半），
  在 wilkinson 是 `ugly < hideous`（负面那半）；`good-bad`、`hot-cold`、`difficult-easy` 同样。
- 所以「合并去重」会造出**标注者从没排过的顺序**（拿 demelo 的 `beautiful` 和
  wilkinson 的 `ugly` 比高低）。实测跨链方向相反的有 **12 对（1.6%）**，
  `beautiful / gorgeous / pretty` 恰在其中 —— 也就是用户最可能查的那几个词。

**正确做法：每条链独立展示，永不跨链合并。** 这样 12 对矛盾自动消失（它们全部来自跨链比较），
代价是同一个词可能出现在两条互不相干的链里（447 个词形中 **129 个，29%**）。

#### (5) 链的形状

链长 min 2 / 中位 3 / max 8 / 平均 3.5；**只有 2 档的链 35 条（19%）**；
可展示词形中 **411 / 447（92%）在库里已有 `synonym` 关系**（同义词数中位 7）——
所以外挂数据补的**确实只有方向**，§16.4 第 ② 条成立。

#### (6) 复核后的结论：从「不做」改为「值得做，但只做极便宜版」

| | 原判（§16.4） | 复核后 |
|---|---|---|
| 覆盖 | 千分之零点几（估计） | 均分 0.03% / **加权 3.77%**（实测） |
| 数据 | 「几百个词」 | **447 个词形 / 187 条链 / 100% 可展示** |
| 风险 | 「凭什么这么排」 | 有，但**来源已定位**（跨半轴合并），不合并即无 |
| 成本 | 一个完整版本周期 | 极便宜版：静态 JSON + 一个可选字段 + 前端一行 ≈ **一个版本内可收** |

**建议**：值得做，但**只做 §16.6 的极便宜版**，并把 (4) 写成硬约束 ——
「**一条链只在一页内展示；任何时候都不许把两条链拼成一条**」（守卫要能改坏验证）。

**和其它候选的性价比对照**（同一次量测出来的口径）：

| 候选 | 加权覆盖 | 成本 |
|---|---|---|
| T10 ⑨ 程度级阶（本项极便宜版） | **3.77%** 查询命中 / 447 个词 | 一个版本内 |
| T10 ⑪ 跨语言对应（§17，**V11.71 已落地**） | **9.38%** 词覆盖 / top-1000 词 **83.3%** | 明显更大（132,583 词）—— 实际成本：一版内收口（+1,807 行，`web_service` +470） |

按「价值/版本」算 ⑪ 更大，按「一版就能收」算 ⑨ 更小。**顺序由用户点名**，本节不替用户排序。

---



---

### 16.8 2026-10-20 落地：V11.73（只做「极便宜版」，四条硬约束全部照办）

> 建库脚本 `data_processing/build_degree_scale.py`（`--apply` 才落盘）、
> 查询层 `web_service/degree_scale.py`、守卫 `tests/check_degree_scale.py`、
> 建库量测 `tests/measure_degree_scale_build.py`、假绿 `tests/_falsify_v1173.py`。

**§16.7 的建议逐条对账**：

| §16.7 的硬约束 | 落地方式 | 守卫怎么钉 |
|---|---|---|
| **永不跨链合并**（(4)） | 三套源各存一行 `scales`，`get_chains()` 按 `scale_id` 分组返回，**没有任何合并路径** | §3 逐字钉 `big` 那条链正好是 `big < large < huge < enormous < gigantic`（合并会变长）；§5 钉 `big` 的 `total` 是 **6 条链**而不是 1 条 |
| **极便宜版**（(6)） | 静态小库 84 KB + 一个 `metadata` 字段 + 前端 85 行；不建接口族、不改主库 | 整版增量 +1,545 行（其中 785 行是测试） |
| **一条链只在一页内展示** | 面板只读当前词的 `degree_scale`，不跨页缓存、不做二次查询 | 无头第 34 节「点自己短路」 |
| **守卫要能改坏验证** | `_falsify_v1173` 14 项正向 + 1 项反向 | 「M 档位倒序取」直接把链的形状改坏 |

**§16.6 的三个「开工再定」取舍，答案**：

1. **选哪个数据集当主尺** → **不选**。三套并集但不合并：`source` 列区分，界面并列显示。
   §16.7(4) 已经证明「合并会造出标注者从没排过的顺序」，实测跨链矛盾 **12 对（1.6%）**，
   而 `beautiful / gorgeous / pretty` 恰在其中。
2. **词形归一化** → **不需要**（实测 447 个词形：纯字母 **444** + 含连字符 **3**，
   大小写混用 **0**，与 §16.7(3) 的「0 个需要归一化」一致）。**连字符不拆** ——
   主库键本来就保留连字符（`ash-gray` 就是 `ash-gray`）。
3. **存储位置** → 延续惯例：独立小库 `data/degree_scale.db`（`meta` / `scales` / `members`），
   主库一条没动；接口挂 `metadata.degree_scale`（随 `/api/word/<w>` 一起来，**不加新请求**），
   另加 `GET /api/degree-scale/status` 报覆盖范围与上游。

**§16.7 没有、本版新量出来的一条**：**极名不可信**。

文件名 `XXbig-little.rankings` / `big-littleXX.rankings` 看起来能推出「这条链属于哪一极」
（前缀 = A、后缀 = B），187 条**全部**都能这么推 —— 但极词**真在链里**的只有
**139 / 187（74.3%）**，而且极词位置也不固定（第 0 档 48 条 / 末档 45 条 / 中间 46 条）。
所以 `pole` 只留在库里溯源，**不下发接口**；界面上说「这条链的两端是什么」（`sizeable → colossal`），
那是数据本身给的。**这条写成了铁律 52。**

**一个口径提醒（别再对账时打架）**：§16.7(5) 那句「只有 2 档的链 **35 条（19%）**」
是按**不同词形数**算的；本版 §5 那句「2 档 **62 条（33.2%）**」是按**档位数（rank）**算的。
一条 2 档的链可能有 3 个词形（某档是 `a || b`），所以两个数**都对**，只是分母口径不同。

**最终状态**：T10 第 9 项 **✅ 已落地（V11.73）**。清单上只剩 T4② 移动端（用户已搁置）。

## 17 第 11 项「跨语言对应」开工前测量（2026-10-19；**2026-10-20 已落地，见 §17.7**）

> 测量脚本 **`tests/measure_cross_lingual.py`**（只读，五节；加 `--skip-translations` 可跳过 3.1 GB 全量扫描）。
> 本节所有数字由该脚本产出，可一条命令复现。

### 17.1 卡片那句「9.9% 覆盖」要先订正

| 口径 | 实测 | 说明 |
|---|---|---|
| `senses[].translations`（**原始 kaikki**） | 条目 **10.19%**（152,110 / 1,492,836）、义项 **11.11%** | 卡片写 9.9%，量级对得上；差的 0.3pp 是分母口径 |
| **主库 `vocabulary.db`** | **0 条** | `definitions` 只有 `{pos, text}`；含 "translations" 字样的 44 行是释义正文里的巧合 |

⚠️ **所以「9.9%」是源侧的数，不是库里的数。** 真要做翻译，得先导入 —— 那是第 1 项那种规模的活。
另外 `data/sources/kaikki.org-dictionary-English.jsonl`（仓库根下那个）是 **0 字节空文件**，
真正的源在 `data/sources/wiktionary/kaikki.org-dictionary-English.jsonl`（**3.11 GB**）。

### 17.2 主库里其实已经有两条跨语言线索，而且**互不覆盖**

| 路径 | 来源 | 覆盖（去重词形 / 141 万） | 现状 |
|---|---|---|---|
| `language_chain` / `origin_language` / `origin_forms` | `etymology_links` | **66,914（4.74%）** | 已预计算，已喂给 AI（V11.58） |
| `bor` / `bor+` / `inh` / `cog` / `cal` 模板 | `etymology_templates` | **77,227（5.47%）** | **没有任何消费者** |
| **并集** | — | **132,583（9.38%）** | — |

**为什么并集不等于相加**：行级交集是 **0**（没有任何一行同时有语言链和模板），
但词级有约 **1.16 万词**在「不同条目」里各占一支 —— 同一个词被拆成多行，一行来自 links、一行来自模板。

**直接后果**：`dictionary` / `free` / `biology` 分别有 4 / 16 / 1 条 `ety`/`inh` 模板，
`origin_language` **全是 None**。预计算只读 `etymology_links`，模板这一支从没进过它。

### 17.3 覆盖率必须按词频加权（这是它和「程度级阶」的本质区别）

| 前 N 常用词 | 有来源 | 仅 language_chain | 仅模板 |
|---|---:|---:|---:|
| 1,000 | **83.3%** | 63.0% | 79.7% |
| 5,000 | **65.2%** | 42.8% | 57.9% |
| 10,000 | 58.2% | 36.0% | 49.6% |
| 20,000 | 51.9% | 30.2% | 42.0% |

**越常用的词覆盖越高** —— 词源信息本来就集中在核心词汇上。这跟第 9 项「千分之零点几」不是一个量级。

### 17.4 但要如实说：这**不是新信息**

`etymology_text` 本来就展示给用户（还带 AI 翻译）。「From Middle English dixionare, from Old French…」
这段散文里已经有来源。结构化能带来的增量是：

1. **一行稳定的注记**（不依赖 AI 翻译质量、不会被截断）；
2. **可筛选/可聚合**（「这个词借自法语」「和德语 frei 同源」）；
3. **模板这一支终于被用起来**（77,227 词，其中 65% 在常用词里）。

翻译（translations）则是**另一件事**：它是「这个词在 3203 种语言里叫什么」，不是「它从哪来」；
且中文侧已经由 ECDICT 中文释义覆盖。**不建议为它单独导入 3.1 GB。**

### 17.5 若开工：只做「小版本」，三件事，不建库

1. **前端**读 `etymology_detail.etymology_templates`（数据已经在下发），渲染一行
   「借自 中古英语 dixionare」/「同源 德语 frei · 荷兰语 vrij」；
2. **预计算补模板这一支**（纯代码，不重建库；或在查询层合并，二者都要先量代价）；
3. ~~**顺手修**~~ → ✅ **2026-10-19 已修（V11.62，与本项解耦）**：`etymology_detail`
   已从 `query_word_metadata` 的下发里删掉。**原来的措辞被实测否掉了一半** ——
   它只占整个响应的 **2.7%**（12 个常用词 2,430 KB 里 64.5 KB，其中模板部分 15.7 KB = 0.6%），
   **不是载荷大头**；大头是 `relations_by_source`（≈60%）+ `relations_flat`（≈40%），
   **两者都有消费者**（`app.js` 主用 + 兜底、`graph-module.js`），所以一个字节都没动。
   删它的理由是**零消费**（`grep etymology_detail frontend/vue_latest` 0 命中），不是「太大」。
   将来本项要渲染「借自 …」时，**按需加最小字段**，别整块搬回来。

**不做的**：不导入 translations、不新建小库、不往 `relations` 里加「跨语言边」
（外文词只有约 1/3 恰好也是库内英文词条，且多为同形巧合 —— `livre` 既是法语词也是英语单位）。

### 17.6 一句话结论

**可做，且比第 9 项值得做**（前 1000 词 83% 有数据），但**必须按「前端渲染 + 预计算补一支」的小版本做**；
一旦变成「导入 3.1 GB 翻译表」，性价比立刻反转 —— 那是另一个功能，不是这一项。

### 17.7 落地记录（V11.71，2026-10-20）

**本节的三条判断全部成立，但 §17.5 第 1 条的做法必须改**：V11.62 已经把 `etymology_detail`
从响应里删掉了（那件事就写在 §17.5 第 3 条，只是当时没和「前端读模板」连起来看），
所以「前端读 `etymology_templates`」**做不到** —— 改成**后端纯函数派生**：
`web_service/etymology_origin.py`（无 `sqlite3`、无写）从 `etymology_detail` 算出
`metadata.origin`（`direct` / `cognates` / `direct_text` / `cognate_text`），前端只渲染两行字符串。
这也顺带满足铁律 12（前端零映射表：语言代码→中文名全在后端）。

| 项 | §17 的原判 | 落地实测 |
|---|---|---|
| 并集覆盖 | 132,583（9.38%，分母 141 万词形） | 并集 **154,729** 词形；其中**可展示 125,704 = 81.24%** |
| 前 1000 常用词 | 83.3% | **83.2–83.6%**（同量级，成立） |
| 模板这一支 | 77,227 词、**没有任何消费者** | 已接上；`dictionary` / `free` / `biology` 三个例子全部出中文行 |
| 不建库、不导入 3.1 GB | —— | 遵守：**一行库没动、一个新库没建** |

⚠️ **两个分母不能直接比**：§17 的 9.38% 分母是「141 万词形**均分**」（回答「全库有多少」），
§17.7 的 81.24% 分母是「**有词源数据的那 154,729 个词形**」（回答「接上之后能显示多少」）。
这正是 §17.3 反复强调的那条纪律 —— 换分母前先把问题说清楚。

**代价实测**：载荷 **≈94 B/词**（中位 87 / p95 147 / 最大 326）；`build_origin` 中位
**0.54–0.66 ms**，约占一条 120 ms 响应的 **0.5%**。
**译名**：~120 条中文语言名覆盖前 1000 词显示次数的 **99.3%**，剩下 **15 / 2,234 = 0.7%**
（古亚美尼亚语 / 古威尔士语 / 原始布立吞语 / 伊特拉斯坎语…）**显示英文名，不猜**。
**有意不做**：`language_chain` 不上线（顺序不可靠，且只多 **1.5 pp**）；不往 `relations` 加跨语言边；
不导入 translations。

守卫 `tests/check_origin_line.py` **8 节 / 101 项**（§4 钉真库真词的**逐字字符串**）；
假绿 `_falsify_v1171` **20/20 + 反向 1/1**；无头回归**第 33 节 5 项**。
新增铁律 **50**（名字要从数据自身切、必须卡词边界、白名单要排在「像前缀」判断之前）。

---

---

## 18. 更新记录

| 日期 | 内容 |
|---|---|
| 2026-10-17 | 建档。测量脚本 `tests/measure_relation_gap.py` 落地（8 节，只读）；本路线图所有数字由它产出。未开工。 |
| 2026-10-17 | **第 1 项「补导入 11 个字段」落地（V11.32）**。字段映射抽成唯一权威 `data_processing/wordnet_fields.py`，三个消费方全部 import；增量回填 301,195 行（`relations` 464 万 → 494 万），旧类型行数一条没变；新增守卫 2 个 + 假绿检验 9 项（含反向约束 2 项）全 HIT。前端补齐 21 个类型名与颜色。**新发现既存缺陷 1 个（§9.4 network 的 LIMIT 无 ORDER BY），已知脏 1 处（§9.5 53,547 对重复），均未在本项内修。** |
| 2026-10-17 | **第 2 项「反义清洗 + 细分」落地（V11.33）**。**先订正了本文自己的基线**（§5.1）：「13% 是加否定词缀」把构词方式当成了噪声，其中大部分是 `happy/unhappy` 这类真反义。重新量出真噪声 = 结构非法 2.26% + 生造形 7.25%。新增唯一权威 `antonym_taxonomy.py`（5 类互斥判据，判据落在 WordNet 词条库这一数据侧）+ 只改分类槽的回填（25,365 行，`relations`/`relation_categories` 行数一条没变）；前端隐藏结构非法的 535 条并在标题旁报数。**「互补/等级/关系」三分明确不做**（POS 30%、无数据源）。守卫 2 个 + 假绿检验 10 项全 HIT。**新发现既存缺陷 1 个（§10.5 kaikki 语义关系子类名 18.3 万行是英文），已知清不掉 1 类（§10.4 义项拍平），均未在本项内修。** |
| 2026-10-17 | **第 3 项「多义拆分」落地（V11.34）**。**先订正了本文的表述**（§11.1）：没有 `definitions` 表，释义是 `words.definitions` 一列；而 `words` 一行是「词 + 词性 + 词源组」条目（`bank` 13 行）。真正的问题是**展示层按行序切前 5 条** → 26,097 个词超限，其中 **12,732 个前 5 条全来自第一个条目**，正是 `draw/run/break/cut/take/set` 这些高频词。后端 `query_word_metadata()` 新增 `entries`（逐条目 + 归属分区），新建 `pos_norm.py` 作词性唯一权威（31 种原值，`adjective`/`adverb` 只来自 wordnet）；前端按组分块、默认 2 组 × 2 条、其余一律报数（「还有 N 组 / 另有 N 条」）。**数据库一条没动**。**第一次动 `web_service/` → `API_VERSION` V11.30 → V11.34**。守卫 2 个（45 项断言）+ 假绿检验 10 项（含 1 项反向约束）全 HIT。**已知未修三件（§11.5）：`sources` 仍是每源一行（144,884 行被挡）、义项级反义仍拍平、专名组只排序不过滤。** |
| 2026-10-17 | **第 4 项「语域 + 主题打标」落地（V11.35）**。**先订正了本文自己的两处基线**（§12.1）：「语域 14.7%」实为 **9.76%**（拿标签出现次数除以条目数，两个分母混用）；「15 种标签 / 220,099 次」实为 **14 种 / 190,878 次**（逐行子串计数，`formal` 命中了 `informal`）。更关键的是原文没提的一点：`words` **根本没有 tags 列**（`build_unified_db.py:161-166` 只取 glosses，`tags`/`topics` 整段丢弃），所以这不是标签稀疏而是「源里有、库里 0 条」。新建唯一权威 `web_service/register_taxonomy.py`（14 code / 6 组 / 80 个主题中文名），新表 `word_sense_tags` 写入 **1,068,425 行**（register 195,854 / topic 872,571，覆盖 317,369 个 words 行），`relations` / `relation_categories` / `words` 前后签名一致。**为什么必须是义项级**：带语域条目里 **19.93%** 只有部分义项带标签，`bank` 第 5 条「Money; profit.」是俚语而第 1 条不是。`def_index` 对齐靠「干跑全量逐行硬断言，不等即整事务回滚」证出来，不靠假设。**`API_VERSION` V11.34 → V11.35**（新表 + 两个响应字段 + 新权威模块）。守卫 `check_sense_tags.py` 104 项断言 + 假绿检验 10 项（含 1 项反向约束）全 HIT。**已知未修四件（§12.8）：641 种 topic 入库不显示、WordNet 836 个主题名实为 458 个词集、语域只覆盖 kaikki 一个源、`raw_tags` 未用。** |
| 2026-10-17 | **第 5 项「搭配网络」落地（V11.36）**。**先订正了本文的三个数字**（§4/§13.1）：「503 个文本文件」实为 **500**（3 个是元数据）、「118 万词符」里 12.73% 是标点（真词 token **998,360**）、「69,944 去重词型」实为 **46,695**（旧值把词性标注串当成了词）。**更关键的是原文没写的一条**：`brown.zip` 是**带词性标注**的 Brown，旧 `count_words()` 在整行原文上 `[A-Za-z]+` 硬切，把 `np`/`tl` 当成了单词 —— `word_freq` 频次第一因此是 **`nn`（169,970 次）**，`in` 被高估 6.7 倍，**词族排序的主信号一直被污染**。新建 `web_service/brown_corpus.py` 作语料读取唯一实现，`word_freq` 重建（21,435 → 21,569 行、纯标签串 241 → 0，词族 101/101 仍全绿）；再建**独立小库** `data/collocations.db`（**149,123 行 / 10,628 个 target**，窗口 ±4、`count≥2`、PMI≥1 当门槛、两组分开、次数当排序），新接口 `/api/word/<w>/collocations` + 前端搭配面板（隐藏必须报数）。**主库 `vocabulary.db` 一条没动**。**`API_VERSION` V11.35 → V11.36**。守卫 130 项断言 + 假绿检验 15 项（含 1 项反向约束 + **2 项数据侧**）全 HIT。**已知未修五件（§13.6）：97.1% 的主库词形永远没有搭配、654 个 target 无搭配、小语料 PMI 噪声压不完、语料是 1961 年的 Brown、其他脚本的语料切分没有逐个排查。** |
| 2026-10-17 | **第 6 项「语义韵」落地（V11.38）**。**先推翻了自己上一轮给这一项铺路的覆盖率**（§14.1）：`EXTERNAL_DATA_SOURCES.md` 写的 69.37% / 85.60% / 95.07% 是「词典里有这个条目就算覆盖」的口径，改成「有非零极性」是 36.62% / 54.01% / 80.49%，再加「≥25% 义项有极性」才是 **29.84% / 33.66% / 67.22%** —— 根因是 SentiWordNet 里 **76.33% 的 synset 是纯客观的**（`Pos=Neg=0`）。三个聚合决定都是量出来的：只用非零义项（否则 `kill` 从 -0.238 稀释成 +0.000）、按义项序号 1/N 加权（等权会让 **1,136 个词形极性翻面**）、`share ≥ 0.25` 当门槛（`bank` 1/18 → `polarity=null`）。新建独立小库 `data/polarity.db`（**29,721 极性 + 53,089 客观词形**，两表互斥且并集 = 82,810）+ 查询层 `polarity.py`，**不新开接口**（字段挂在 `/collocations` 上）；**主库一条没动**。**`API_VERSION` V11.37 → V11.38**。守卫 170 项断言 + 假绿检验 13 项（含 1 项反向约束 + 4 项数据侧）全 HIT。**已知未修六件（§14.5）：语义韵 ≠ 词自身褒贬、仅 29.84% 搭配词可判极性、不含 PMI 加权、多词表达 43.57% 不入库、闭类词永远 `not-found`、词自身极性仍归第 10 项。** |
| 2026-10-17 | **第 8 项「词频/难度扩容」落地（V11.39）**，同时是外部数据源第 3 步。**先订正了本文 §7 那一行的理由**：21,435 是 V11.36 前的数（现 21,569）、69,944 也错（真词型 46,695）、而**真正的瓶颈是覆盖率不是行数** —— 抽 400 个词族 / 32,813 个候选成员，Brown 命中 **2.84%**、wordfreq **21.95%**，**过去 97% 的成员根本没有词频信号**。两个致命形态先量出来：① `zipf_frequency()` **会先分词**（`e-mail` 得 4.61 那是 `mail` 的值，两个词都不在词表）→ 必须先白名单过滤再取值；② `zipf = 0` **是「查不到」不是「罕见」**（词表最低 1.01，全库 0 条 0）。新建独立小库 `data/wordfreq.db`（**289,023 词形 / 9.6 MB**）+ 查询层 `zipf.py`（**故意不叫 `wordfreq.py`**，PyPI 同名包即数据源）；排序键改成 `Zipf → Brown → 义项数 → …`，**只做字典序、不相加**；`zipf` **没有落进 `word_family.db`**（那会是第二份存储）。**主库与另四个小库一条没动**。**`API_VERSION` V11.38 → V11.39**（第八次）。守卫 140 项断言 + 假绿检验 12 项（含 1 项反向约束 + 4 项数据侧）全 HIT。**改动前后：top1 变 27.25% / top5 变 58.75%**，判据是外部英语事实（`cryptography` 必须排在 `cryptozoic` 前），**代价是 `crypt` 族第 1 名变成 `cryptocurrency`（真实结论，不是 bug）**。**已知边界（§15.2/§15.6）：对主库词形只覆盖 13.63%、562 个 zipf 取值靠并列、当代词频不等于「难度」。** |
| 2026-10-17 | **§10.4「义项级反义被拍平」有了旁路（V11.40，外部数据源第 4 步，不是 T10 项）**。本文 §10.4 的结论不变：**主库`relations` 没有义项 id，那 434 个词的拍平反义清不掉**。V11.40 走的是另一条路 —— 接一份**源生就是义项级**的数据（Open English WordNet 2025 → 独立小库 `data/oewn.db`，185,129 义项 / 7,988 条义项级反义），界面**并列展示、明确不做对齐**。差异是实测的：`buy` 在那边是「购买」义项 → `sell`、名词义项**没有反义**；主库这 8 个（含 `cheap`）原样保留。**开工量出四个致命形态**：lemma 下划线与主库空格（不归一化命中率 57.84% vs 97.30%）、914 个括号后缀 lemma、`index.sense` 的 sense_key 四种转义（只做一种有 7,752 条对不上）、`data.*` 按固定列切会让 107,519 个 synset 的词性变数字。**offset 不是 ID**（按它跟 SentiWordNet 对齐只中 0.005%）。**主库与另六个小库一条没动**；`API_VERSION` V11.39 → V11.40（第九次）。守卫 185 项 + 假绿检验 12 项全 HIT。**已知边界：对主库词形覆盖 8.83%（反向 98.00%）、WordNet 不收冠词（`the` 0 条）、只并列不对齐、形容词义项号不唯一必须显示 head 组。** |
| 2026-10-17 | **音标的第二套体系落地（V11.41，外部数据源第 6 步 = §3.6）**。主库 `words.pronunciation` 只有 **98,797 词形 = 6.99%**，V11.37 那份 ECDICT 是**英式**混排记法，两份**只重合 23.13%** —— 谁也不是谁的超集，所以这不是「补缺的音标」而是「加一个方言维度」。接 CMU Pronouncing Dictionary（**135,166** 条 / **126,052** 词形 / **9,114** 变体）→ 独立小库 `data/cmudict.db`（5.2 MB）。**开工量出四个会静默半死的形态**：行内 `#` 注释 22 行（不剥 → 音素表 69 涨到 84，坏行数还是 0）、`word(2)` 是同一词的另一种读音（不是新词）、1,518 个复合词两个主重音（照源保留两个 `ˈ`，不降成 `ˌ`）、**归一化结论与 OEWN 相反**（做「连字符→空格」反而少命中 206 个 → 本项不做归一化）。`ARPAbet → IPA` 只在 `web_service/us_pron.py` 一处实现，按**最大音节首**放重音（`/ˈdɪkʃəˌnɛɹi/` 而不是 `/dˈɪkʃənˌɛri/`；`ŋ` 永不做音节首）。接口**只出 IPA，一个 ARPAbet token 都不出**；多读音不裁剪。**主库与另七个小库一条没动**；`API_VERSION` V11.40 → V11.41（第十次）。守卫 171 项 + 假绿检验 12 项全 HIT。**已知边界：对主库只 6.77%（前 1 万 99.89% / 前 2 万 98.82% / 前 5 万 73.73%，到 5 万时 ECDICT 反而更全）、转写有损（三级重音、不标闪音/长音）、真缺口 39,609 个词形。** |
| 2026-10-17 | **路线图范围由用户定案（同轮）**：① **第 5 步 Tatoeba 双语例句不做** —— 社区众包质量参差，双语例句改走「联网网页 / 本地模型翻译」；② **第 7 步 OANC/MASC 现代语料暂不做**，但**不是否决**：先把整个语料库全量下载下来看格式与内容，再决定用不用（搭配覆盖率上限仍是主要疑虑）；③ **§3.5 不做**；④ 3.6 做完后再议 **§3.7**。本表第 6 步（§3.6）已按此顺序落地为 V11.41。 |
| 2026-10-19 | **第 9 项「程度级阶」判终态：已量过、不做（§16）**。三轮量测 + 12 个托管平台搜索：主库 21 类关系**没有一类带方向**，`attribute` 只给离散对立（alive/dead）、`size` 只有 4 个词；公开数据只有 3 个小集合（MIT 185 半级阶 / 939 对）。**增量只是多一个 `<` 箭头，而这个箭头本身有争议**，代价却是一整个版本周期。用户决定跳过，不动代码。 |
| 2026-10-19 | **第 11 项「跨语言对应」开工前测量完成（§17），未开工**。订正了口径：`language_chain` 一支 66,914 词（4.74%）与模板一支 77,227 词（5.47%）**行级交集为 0**，并集 132,583 词（9.38%）；**按词频加权才是真指标**（前 1000 词 83.3% 有数据）。`translations` 是另一件事（源里 10.19%、主库 0），不导入。结论：可做，但只能做「前端渲染 + 预计算补一支」的小版本。 |
| 2026-10-19 | **§17.5 第 3 件事「顺手修白传」提前落地（V11.62，与本项解耦）**。实测把原措辞否掉一半：`etymology_detail` 只占响应 **2.7%**（12 词 2,430 KB 里 64.5 KB），**不是大头**；大头 `relations_by_source` + `relations_flat` **都有消费者**，一个字节没动。删它的唯一理由是**零消费**（前端 `grep` 0 命中）。守卫 `check_word_payload.py` 249 项 / 4 节 + 假绿 3 项 + 反向 1 项全 HIT。 |
| 2026-10-20 | **第 9 项「程度级阶」落地（V11.73，§16.8）** —— 从「判不做」到「做出来」走了两步：复核（§16.7，把「估计」换成实测）与落地（本行）。落地形态：独立小库 `data/degree_scale.db`（**84 KB**：`scales` 187 / `members` 649 / 447 个词形，**主库一条没动**）+ 查询层 `web_service/degree_scale.py`（三态 `--degree-scale-db off`）+ `metadata.degree_scale`（随 `/api/word/<w>` 一起来，**不加新请求**）+ 前端 85 行面板。**四条自我限制**：不推断 / 不合并三源（§16.7(4) 的硬约束，跨链矛盾 12 对因此自动消失）/ 不喂 AI（没写 prompt 块）/ 不做归一化（不需要）。**本版新量出来的一条**：文件名推出来的「极名」只有 **139/187（74.3%）** 能佐证 → **不上界面**，改说「链的两端」；写进铁律 52。守卫 76 项 + 假绿 14/14 + 反向 1/1。 |
| 2026-10-20 | **第 11 项「跨语言对应」落地（V11.71，§17.7）**。**开工先订正了本文的一句做法**：§17.5 第 1 条写的「前端读 `etymology_detail.etymology_templates`（数据已经在下发）」在 V11.62 之后**已经不成立** —— 那块字段当时就被删了，只能改成**后端派生**。落地形态：纯函数模块 `web_service/etymology_origin.py`（**无 sqlite3、无写**）+ `metadata.origin`（`direct` / `cognates` ≤ 3 + 两条**后端拼好的中文串**）+ 前端 `origin-module.js` 两行，**前端零映射表**（铁律 12）。**语言名从 `expansion` 切出来，不写码表**：23,342 个语言代码，「按结尾切」只有 36–71% → 「定位已知词形」98.48%，且**必须卡词边界**（否则 `Alemannic German` 的 `a` 会把名字咬成 `A`）。**可展示 125,704 / 154,729 = 81.24%**（分母是有词源数据的词形，与 §17.1 的 9.38% 是两个问题）、前 1000 词 83.2–83.6%；载荷 94 B/词、`build_origin` 0.6 ms。**一行库没动、一个新库没建、不导入 translations**；`language_chain` 明确不上线。守卫 101 项 + 假绿 21 项全 HIT；新增铁律 50。 |
