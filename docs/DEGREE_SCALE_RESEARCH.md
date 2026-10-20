# 程度级阶（T10 第 9 项）外挂数据源调研：有没有现成的「big < huge < enormous」刻度

> **这份文档回答一个问题**：T10 第 9 项「程度级阶」（`big > huge > enormous` 这类量级关系）
> 被路线图标为「没有现成数据、只能半自动」。本调研核实**这条判断到底成不成立** ——
> 有没有公开的、机读的、带程度刻度的词表可以外挂，避免手工造锚点。
>
> **纪律**（沿用 EXTERNAL_DATA_SOURCES.md）：★ = 本机实测（脚本 `tests/measure_degree_scale.py`）；
> ○ = 官方论文 / 仓库文件核实（附链接）；未核实的标**未核实**，不给数字。
> 本调研**未改动任何业务代码，版本号不动**。
>
> 建立于 2026-10-19。

---

## 1 先量：主库里到底缺的是什么

`tests/measure_degree_scale.py` 四个问题全量过一遍，结论比卡片那句「没有现成数据」更具体：

| 问题 | 实测（★） | 结论 |
|---|---|---|
| A. `attribute` 是标量维度吗？ | 3,252 行，挂形容词最多的是 `position`(21)、`adequacy`(10)；绝大多数是 `alive/dead`、`male/female` 这类**离散对立值** | 不是级阶，是「属性值集合」 |
| B. `attribute` 勾得到级阶核心成员吗？ | `size` 维度下只有 `big/large/little/small`；**`huge/enormous/tiny/gigantic` 全无 attribute 记录** | 勾不到 —— 卡片举例的成员恰恰是种子缺失的那批 |
| C. `similar_to`/`synonym` 有级阶成员吗？ | `synonym` 里 `huge→enormous/immense/vast` 已成近义簇 | 「是一族」**已表达** |
| D. 有任何关系带「方向」吗？ | 21 种关系里没有一种带程度刻度 | `big < huge` 的 `<` **全库无承载** |

**一句话**：主库把「big/huge/enormous 是一族」说清楚了（synonym），但「谁比谁更强」
那个方向箭头，**没有任何一种关系承载**。缺的是「方向」，不是「同族」。

---

## 2 历史原因：WordNet 是「故意」没做的

Miller 的 WordNet 原始论文（○，§Gradation）原文：

> "It would not be difficult to represent ordered relations by labeled pointers between synsets,
> but it was estimated that **not more than 2% of the more than 2,500 adjective clusters**
> could be organized in that way. … it has not been coded in WordNet."

即：WordNet 团队知道「程度」这个关系存在，但估了「2500 个形容词簇里不到 2% 能排成有序级阶」，
所以**主动放弃编码**。这正是「没有现成数据」那句卡的原始出处 —— 但注意，它说的是
「WordNet 里没有」，不等于「世界上没有」。

---

## 3 外挂候选：学界后来产出的三个带刻度的公开数据集

2009–2018 年间，学界确实为「标量形容词强度」产出了**人工标注、机读、公开**的数据集，
正好是「外挂现成程度词表」要找的东西：

| 数据集 | 规模（○） | 出处 | 许可 | 可下载 |
|---|---|---|---|---|
| **deMelo & Bansal 2013**（"Good, Great, Excellent"） | **87** 条 half-scale / **548** 对 | TACL 2013；原数据站 `demelo.org/gdm/intensity/` **已失效** | 论文称"freely available"，**具体许可证未核实** | 原站失效，走镜像 |
| **Cocos et al. 2018**（"Learning Scalar Adjective Intensity from Paraphrases"） | **79** 条 half-scale / **330** 对 | EMNLP 2018；`github.com/acocos/scalar-adj`（`globalorder/data/crowd/gold_rankings/`，**81 个 `.rankings` 文件**） | **MIT**（○，仓库有 LICENSE） | ✅ 可下载 |
| **Wilkinson & Oates 2016**（"A Gold Standard for Scalar Adjectives"） | **21** 条 half-scale / **61** 对 | LREC 2016；`github.com/Coral-Lab/scales` | **未核实** | ✅ 可下载 |

三者合计（去重前）：**185 条 half-scale / 939 个形容词对**。

> ⭐ **更优来源（本次扩展调研发现）**：`github.com/ainagari/scalar_adjs`（Garí Soler & Apidianaki，
> EMNLP 2020 + NAACL 2021）把上面三个数据集**整合在同一个仓库**、已做格式统一：
> `data/demelo/`、`data/crowd/`、`data/wilkinson/` 三个子目录各放一套 scale。落地时**首选这一个仓库**
> （不用分别下载三份、不用自己对齐三种格式）。同一仓库还带：
> - **SCAL-REL** 数据集：**886 个形容词**（scalar / relational 二分类，含 train/dev/test 划分）—— 比三套 scale 更大，可用来识别「哪些形容词是可分级的」
> - **MULTI-SCALE** 多语言版（英/法/西/希腊）+ `all_translations.csv`（含原始英文 scale）
> - 每 scale 配 10 句 ukWaC/Flickr 上下文句（`.pkl`），供下游再用

### 3.1 数据格式（★ 实测，抓了 Cocos 原始文件）

`.rankings` 文件是 **TSV，`强度等级 \t 形容词`**，等级从 0（最弱）递增，同级强度用 `||` 连接：

```
0	big
1	vast || extensive
```

```
0	cute
1	gorgeous
```

即：**每条 scale 就是一条「从弱到强」的有序链**，正是 `big < huge < enormous` 那个 `<` 号。
纯文本、逐词机读，无额外解析成本。

### 3.2 数据质量口径（○，BERT 论文 Table 1 + 各论文）

- 三个数据集都**人工标注**（deMelo 双母语者、Cocos 众包多轮、Wilkinson 众包），不是自动推断。
- 用 `||` 显式标「同级并列」，不是强排全序。
- deMelo 的尺子来自 WordNet「哑铃结构」（dumbbell），Cocos 来自 PPDB 释义库 —— 与主库的
  WordNet 关系**同源**，对齐成本低。

---

## 4 挂进来有没有用：主库覆盖实测（★）

把三个数据集里出现的级阶形容词（size/temperature/quality/亮度/湿度/年龄/速度/智力/情感 11 个维度）
拿到主库 `words` 表对账：

| 维度 | 命中 |
|---|---|
| size 正/负、温度、质量正/负、亮度、湿度、年龄、速度、智力、情感 | **72 / 72（100%）** |

主库 141 万去重词形，这些常用程度形容词**全部查得到**。也就是说：挂进来的级阶刻度，
**每一个形容词都能在主库点进去看释义**，不是孤岛数据。

> ⚠️ **2026-10-20 补测（全量，不是抽样）**：上面那张表只抽了 11 个维度的代表词（72 个）。
> 把三套源**全部 447 个词形**拿去对账（`tests/measure_degree_scale_verdict.py`）：
> **447 / 447 严格命中且有非空释义，需要归一化的 0 个，主库没有的 0 个**。
> 同时纠正两个数：scale 是 **187 条**（87 + 79 + 21）、可展示有序词对 **755 对**；
> 「939 对」是论文口径，不是链数。覆盖率的分母讨论见
> `docs/RELATION_ROADMAP.md` §16.7 —— 同一份数据「均分于 141 万词形」是 0.03%，
> 「按使用频率加权」是 **3.77%**。

---

## 5 结论：能不能外挂？能，但要说清三件事

1. **「没有现成数据」要改口**：WordNet 里确实没有（第 2 节的历史原因），
   但学界后来产出了三份**带方向、机读、人工标注**的公开数据集（第 3 节），
   合计约 185 条 scale / 939 对。所以「只能手工造锚点」不成立 —— **有现成刻度可挂**。
2. **但要认账：这是个「小数据」**。939 对去重后，实际覆盖的形容词可能就**几百个**，
   且集中在 size/quality/temperature 等十几个高频维度。它给的是「几十条现成的级阶链」，
   **不是**「全库 141 万词形的程度标注」。
3. **增量价值仍是「补一个方向箭头」**：主库已经通过 synonym 表达了「同族」，
   挂这份数据补的是「谁排在谁上面」。价值 = 用户查 `big` 时能看到「big < large < huge < enormous」
   这条级阶链，以及同链上更弱/更强的近义形容词。

**建议**：本项定位从「没有现成数据、可选」订正为
**「有现成小数据（MIT 许可）可挂，增量是补方向箭头、覆盖几百词」**。
是否落地（做一个 `degree_scale.db` 小库 + 查询层 + 前端展示），等用户点名。

> ✅ **2026-10-20 已落地（V11.73）**：`data/degree_scale.db`（84 KB，`scales` 187 / `members` 649 /
> 447 个词形）+ `web_service/degree_scale.py` 查询层（`--degree-scale-db off` 可关）+ 词条页面板。
> 三个「开工再定」的取舍答案与实测数字见 `docs/RELATION_ROADMAP.md` §16.8；
> 本文件第 4 节的两个数（187 条 scale / 755 个有序词对）都已进库。

---

## 6 落地时的三个必须决定的取舍（预留给开工）

1. **选哪个数据集当主尺**：Cocos 2018（MIT、79 scale、PPDB 词表对齐）为主，deMelo/Wilkinson 补充？
   还是三者并集去重？三者标注口径不同（half-scale 切法不同），不能直接混。
2. **词形归一化**：`.rankings` 里的词形带 `ash-gray`、`pitch-black`、`big fat`、`lit'l` 这类
   连字符/空格/撇号，主库是空格键 —— 对齐要按 `oewn.db` 那套「下划线 vs 空格」的教训先量归一化命中率。
3. **存储位置**：延续「独立小库」惯例（`collocations.db`/`polarity.db`/`wordfreq.db`/`oewn.db`/`cmudict.db`），
   新建 `degree_scale.db`，主库一条不动。接口挂 `/api/word/<w>/degree-scale` 还是并进现有面板，开工再定。

---

## 附：数据源链接存档

- deMelo & Bansal 2013：论文 `aclanthology.org/Q13-1023/`；原数据站 `demelo.org/gdm/intensity/`（**已失效**）；镜像见下
- Cocos et al. 2018：`github.com/acocos/scalar-adj`（MIT；数据在 `globalorder/data/crowd/gold_rankings/`）
- Wilkinson & Oates 2016：`github.com/Coral-Lab/scales`（LREC 2016 gold standard）
- **⭐ Garí Soler & Apidianaki 2020/2021（三合一整合库）**：`github.com/ainagari/scalar_adjs`（`data/{demelo,crowd,wilkinson}/`）
- Miller 1995（WordNet 论文，gradation 未编码的历史出处）：`user.phil.hhu.de/~cwurm/wp-content/uploads/2024/07/MillerWordNet.pdf`
- Ruppenhofer et al. 2014（FrameNet 强度分级，补充参考）：`aclanthology.org/E14-4023.pdf`

## 附 2：搜索范围扩展记录（2026-10-19 第二轮）

**用户要求**：除了 GitHub，也看 GONODO、国内 Git 开源站等，找有没有满足需要的数据库。

**核实结果**：
- **「GONODO」**：全网无叫此名的开源数据托管站；最接近的是 `Gonode`（Go→NodeJS 桥接工具），
  与数据托管无关。疑为用户记混名字，本调研按「国内 Git 站 + 学术数据平台」方向补齐。
- **国内 Git 站**（Gitee / GitCode / AtomGit）：GitCode 的 `gh_mirrors/` 是 GitHub 镜像通道，
  但实测访问被 WAF 拦截（418）；Gitee 无这三个数据集的官方镜像。**结论：这些数据集的
  权威源都在 GitHub，国内站只是镜像，且镜像不保证可用。**
- **学术数据平台**（HuggingFace / Zenodo / OSF）：未发现比「三个原数据集」更完整的独立
  程度级阶数据集；学术界对「标量形容词强度」的主流做法就是引用这三套 + 各自的整合仓库。
- **中文侧**（大连理工情感词汇本体 27,466 词，强度 1/3/5/7/9 五档）：是**中文情感强度**，
  不是英文形容词程度级阶，与本项目（英文词源库）不匹配，仅作对照参考，不采用。

**结论**：满足「英文标量形容词程度级阶 + 带方向 + 机读 + 许可清晰」的，最终收敛到
**三个原数据集 + `ainagari/scalar_adjs` 三合一整合库**（MIT 或论文声明免费）。没有发现
比这更优的「现成大词表」—— 学界共识就是这几套小数据，因为 WordNet 主动放弃了程度编码。

## 附 3：全平台逐个排查（2026-10-19 第三轮，对照用户提供的「全球托管平台一览」图）

用户给出 12 个平台的分类图，要求逐个搜一遍。**核实结果（全部搜过）**：

| 图中平台 | 排查结果 |
|---|---|
| GitHub（国际主流） | ✅ **权威源所在地**：`acocos/scalar-adj`（MIT）、`ainagari/scalar_adjs`（三合一）、`Coral-Lab/scales` |
| GitLab / Bitbucket / SourceForge | ❌ 无这三个数据集的仓库或镜像（Bitbucket/SourceForge 搜索无命中；GitLab 无官方镜像） |
| Gitee（码云）/ GitCode（CSDN）/ CODING（腾讯）/ 极狐GitLab | ❌ 无镜像或数据集仓库；GitCode `gh_mirrors/` 通道实测被 WAF 拦（418，见附 2） |
| Gitea / Forgejo / GitLab CE / Gogs（自托管） | 这四个是**软件**不是站点，自托管实例里无公开相关仓库；Codeberg（Forgejo 社区实例）搜索无命中 |
| Codeberg / SourceHut（非营利社区） | ❌ 搜索无命中 |

**第三轮新发现（补充，不改变结论）**：
- **`github.com/Mercurium-9/scalar_adj_expression`**：「Assessing transformer models with scalar
  adjective expressions」的数据仓库，内含 Gotzner et al. (2018) scalar diversity 数据（`ng_cleaned.csv`）
  + 微调集 `si_100.txt`/`si_500.txt`。规模远小于三原数据集，且强度排序部分**直接复用**
  Garí Soler & Apidianaki 的代码 —— 又一个「下游都引用同三套」的证据。
- **数字口径订正**：LREC-Coling 2024 探针论文（Lin et al.）给的 CROWD 是 **77** 条 half-scale
  （此前两轮写 79，出处是 Cocos 2018 原文）；两处口径不一致，落地时以仓库实际文件数为准，**不采信论文数字**。
- **下游用途实证**：2303.02198（数据增强）、2404.03301（LLM 探针）都在用这三套数据做增强/评测 ——
  数据虽小，但**学界十年都在用**，不是死数据。

**三轮总结论（不变，置信度提高）**：把 12 个托管平台 + 学术数据平台全部查完，
「英文标量形容词程度级阶」的公开数据源**收敛封闭**于：三个原数据集 + `ainagari/scalar_adjs`
整合库（+ Gotzner scalar diversity 作补充参考）。不存在被遗漏的「现成大词表」。
