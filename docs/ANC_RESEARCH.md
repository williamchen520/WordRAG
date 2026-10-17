# ANC（OANC / MASC）调研 —— 「第 7 步」先看格式再决定，不动代码

> **这份文档是调研记录，不是设计文档。** 2026-10-17 用户要求：
> 「3.7 的资料下载来看一下，调研到底什么个情况」—— 不写生产代码，只把语料拿下来量。
>
> **结论先行（三句）**：
> 1. **能下、能读、许可干净**：OANC 1.0.1（318.7 MB，8,826 篇 / **1,451.6 万真词**）与 MASC 3.0.0
>    （36.4 MB，392 篇 / 49.7 万真词）都拿到了，两个包的 sha256 都与官方 `SHA256SUMS` 逐字一致。
> 2. **格式不是「读文本」而是「拼图层」**：OANC 是 **XCES**（token 只有 `from/to` 字符偏移 + `base`/`msd`，
>    **词形要自己从 .txt 里切**），MASC 是 **GrAF**（token 直接带 `string`）。**同一套标注、两种 XML 方言**，
>    再加一层 **PTB → Brown 词性映射**（我们 `brown_corpus.py` 里是 Brown 标签），
>    这四件事就是接它的真实成本 —— 比「下载 318 MB」贵得多。
> 3. **覆盖率确实上来了，而且不是空头数字**：`target`（词频 ≥5 的 target 词性）从 Brown 的 **11,282**
>    涨到 OANC 的 **40,997**（3.6 倍）；「前 1 万常用词里有 target」从 **64.71%** 涨到 **88.25%**；
>    再过一道「界面上真会显示」的门槛（`count≥2` 且 `PMI≥1`）仍有 **88.10%** —— 只掉 0.15 个百分点。
>    更关键的一条：这 40,997 个 target 里 **38,127 个（93.00%）在主库有词条**，
>    新加的 target 不是「查不到的词」，界面上点得进去。

---

## 1. 拿到了什么

| 包 | 字节数 | sha256（与官方 `SHA256SUMS` 一致） | 内容 |
|---|---|---|---|
| `OANC-1.0.1-UTF8.zip` | **334,161,342** | `1a5c37b0…4d24f` | 8,826 篇 × (.txt + .anc + 5 个标注层) |
| `MASC-3.0.0.zip` | **36,358,521** | `0b300d96…8493` | 392 篇 × (.txt + .hdr + 7 个 GrAF 层) + `original-annotations/` + 两篇论文 |
| `SHA256SUMS` | 5,007 | — | 官方校验清单（60 个资产） |

**官方页面给的体积都不准，以 HTTP `Content-Length` 为准**（也是本项目一贯的规矩）：

| 资产 | 官方说明 | 实测 `Content-Length` |
|---|---|---|
| OANC-1.0.1-UTF8.zip | 「full OANC」 | **334,161,342 B** |
| OANC_GrAF.tgz | GrAF 版（同内容，多一层 XML 包装） | **660,388,635 B** |
| OANC-parses.zip | 句法树 | 170,517,798 B |
| OANC-installer.jar | 安装器（要 Java，不推荐） | 316,535,020 B |
| MASC-3.0.0.tgz / .zip | MASC 3.0.0 | 37,616,026 / **36,358,521 B** |
| masc_500k_texts.zip | 只有纯文本 | 1,351,682 B |

**下载链路本身是个坑（记下来省下一次）**：本机直连 GitHub release 的单连接吞吐只有 **20–41 KB/s**
（代理还时不时 502），318 MB 要两个多小时；8–16 并发能到 150–190 KB/s，仍要半小时。
最后走 `gh-proxy.com` 镜像，10 并发 **4.2 MB/s**，两分钟下完 —— **但镜像必须靠 sha256 校验兜底**
（本次两个包的 sha256 都与官方清单逐字一致，才算数）。

---

## 2. 真实体量（自己数的，不是官网抄的）

### 2.1 OANC 1.0.1

| 指标 | 实测 |
|---|---|
| 文档（`.txt`） | **8,826**（官网说 8,832，差 6 篇 —— 官网把没正文的条目也算了） |
| token（含标点） | **17,002,222** |
| 其中标点 / 符号 | **2,486,185 = 14.62%** |
| **真词** | **14,516,037**（官网说 14,623,927，差 0.74%，口径差异见 §6 未验清单） |
| 不同词形 | **210,420**（词形/词数比 0.014） |
| POS 标签 | **44 种**（PTB） |
| 句子 / 话轮跨度 | **178,394**（`-s.xml` 里 `type="s"` 或 `type="u"`） |
| 缺 `-hepple.xml` 的文档 | 2 |
| 对主库 1,412,830 词形覆盖 | **110,053 = 7.79%** |

**语料构成（按目录数文档数，实测）**：

| 子语料 | 文档 | 官方词数 | 说明 |
|---|---|---|---|
| `written_1/journal`（Slate + Verbatim） | **4,563** | 4,821,192 | 新闻/杂志散文，**占全库词数约 1/3** |
| `written_2/technical`（biomed + PLoS + 911 + web） | **1,391** | 5,088,879 | 生物医学 + 技术 + 政府报告 |
| `spoken/telephone`（Switchboard） | **2,307** | 3,019,477 | 电话对话转写，**口语、有转写噪声** |
| `spoken/face-to-face`（Charlotte） | **93** | 198,295 | 面谈叙事 |
| `written_1/letters`（ICIC） | **245** | 91,318 | 信件 |
| `written_2/travel_guides`（Berlitz） | **179** | 1,012,496 | 旅游指南 |
| `written_2/non-fiction`（OUP） | **45** | 330,524 | 非虚构 |
| `written_1/fiction`（Eggan） | **1** | 61,746 | 一本小说 |

> ⚠️ **OANC 不是均衡语料**：journal + technical + telephone 三家就占了约 **78%** 的词数。
> 这直接决定了新 target 会偏向「新闻/生物医学/电话口语」这三类词汇。

### 2.2 MASC 3.0.0

| 指标 | 实测 |
|---|---|
| 文档 | **392**（16 篇口语 + 376 篇书面） |
| token（含标点） | **592,434** |
| 其中标点 | **95,432 = 16.11%** |
| **真词** | **497,002**（书面 404,521 / 口语 92,481） |
| 不同词形 | **31,238**（surface）/ **25,406**（lemma） |
| POS 标签 | 47 种（只看真词）/ 61 种（含标点标签与 4 个异常值） |
| 有 lemma 的 token | **99.79%**（缺 1,262 个） |
| 19 个子类目 | 每类 18k–51k 词（email 50,796 / technical 18,048），**基本均衡** |

**MASC 与 OANC 的文本不重叠**：MASC 含 blog / email / twitter / ficlets / jokes / movie-script /
court-transcript 等 19 类，OANC 里**一个都没有**（`/blog/`、`/ficlets/` 在 OANC zip 里 0 条）。
两者是**互补**关系，不是「大包套小包」。

---

## 3. 格式：两套 XML 方言，四种节点

### 3.1 OANC 1.0.1 = `.txt` + `.anc`（头）+ 5 个 stand-off 层

```
data/written_1/journal/slate/1/Article247_4.txt      ← 原文（UTF-8，没有任何标记）
data/written_1/journal/slate/1/Article247_4.anc      ← XCES 头：只声明「有哪些层」
data/written_1/journal/slate/1/Article247_4-hepple.xml  ← 词 + 词性 + lemma（**没有词形！**）
data/written_1/journal/slate/1/Article247_4-s.xml       ← 句子边界
data/…-logical.xml / -np.xml / -vp.xml                  ← 逻辑结构 / 名词块 / 动词块（搭配用不上）
```

`-hepple.xml` 的真实长相（**注意没有 `string` 字段**）：

```xml
<cesAna xmlns="http://www.xces.org/schema/2003" version="1.0.4">
   <struct type="tok" from="25" to="28">
      <feat name="base" value="all"/>
      <feat name="msd" value="DT"/>
   </struct>
   …
```

→ **词形只能拿 `from`/`to` 回 `.txt` 里切**。这个偏移是**字符下标不是字节下标**，实测依据：
一篇含 2 个多字节字符的文件里，按字节切有 **327** 个 token 与 lemma 对不上，按字符切只有 **131** 个
（后者全是 `minute/minutes`、`be/are` 这种正常的 lemma 差异）。

句子层 `-s.xml` 的 `struct type` **书面语是 `s`、口语是 `u`**（话轮）：

```xml
<struct type="u" from="25" to="100"><feat name="id" value="t1u1"/></struct>   ← 口语
<struct type="s" from="1234" to="1301"/>                                       ← 书面
```

> ⚠️ 我第一次只匹配 `type="u"`，结果「落在句子里的 token」只有 **19.35%**——
> 正好等于口语占比。**判据漏一个分支不会报错，只会让统计变成半截**（本项目的老毛病）。
> 两个分支都匹配后是 **97.46%**（17,002,214 个 token 里 16,970,133 个落在某个跨度内），
> 剩下 2.54% 主要是标题行、页眉页脚这些**本来就不属于任何句子**的文本 —— 不是漏标注。

### 3.2 MASC 3.0.0 = `.txt` + `.hdr` + 7 个 GrAF 层

```xml
<graph xmlns="http://www.xces.org/ns/GrAF/1.0/">
  <node xml:id="penn-n0"><link targets="seg-r0"/></node>
  <a xml:id="penn-N65571" label="tok" ref="penn-n0" as="anc">
    <fs>
      <f name="string" value="The"/>
      <f name="msd" value="DT"/>
      <f name="base" value="the"/>
    </fs>
  </a>
```

层：`seg`（切分）/ `s`（句子）/ **`penn`（词+词性+lemma）** / `nc`（名词块）/ `ne`（命名实体）/
`logical` / `vc`（动词组）；另有 `-ptb.xml`、`-fn.xml`、`-mpqa.xml` 等外部标注层。

**MASC 的 token 自带 `string`** —— 比 OANC 好读一层；但它是 GrAF 的 `<a>/<fs>/<f>`，与 OANC 的
XCES `<struct>/<feat>` 完全不同。**同一份 ANC 标注模型，两种序列化**：
`OANC_GrAF.tgz`（660 MB）里 OANC 才是 GrAF 的，但那个包更大、还要写 GrAF 层拼接。

---

## 4. 词性标签：PTB ≠ Brown（这是接它的第一笔硬成本）

| | OANC / MASC | 本项目 `brown_corpus.py` |
|---|---|---|
| 标签体系 | **Penn Treebank**（`NN` `NNS` `NNP` `VB` `VBP` `JJ` `RB` `IN` `RP` `TO`…），大写 | **Brown**（`nn` `nns` `np` `vb` `jj` `rb` `in` `rp` `to`…），小写 |
| 实测标签数 | OANC 44 / MASC 47（只看真词） | 语料侧 475 种原始 → 归一后 80 种 |
| 现成判据 | **没有** | `CONTENT_POS`（能当搭配词）/ `TARGET_POS`（能当 target） |

要接就得写一张 **PTB → Brown 基础词性** 的映射表；最小集合 **18 个 PTB 标签 → 12 个 Brown 基础词性**：

```
NN→nn  NNS→nns  NNP→np  NNPS→nps
VB→vb  VBP→vb  VBD→vbd  VBG→vbg  VBN→vbn  VBZ→vbz
JJ→jj  JJR→jjr  JJS→jjs        RB→rb  RBR→rbr  RBS→rbt
IN→in  TO→to  RP→rp
```

⚠️ **两个坑**：
1. `TARGET_POS`（`nn/nns/jj*/vb*`，**不含专名 np、不含副词 rb**）与 `CONTENT_POS`（**含 np/rb**）**不是一张表**。
   我第一版照 `CONTENT_POS` 算 target，Brown 上得出 13,363（真值 **11,282**），差 2,081 —— 全是专名与副词。
2. 映射表**必须落在 `brown_corpus.py`**（铁律 1：语料读取只许一份实现），
   不许在新脚本里再写一份 —— 那正是 V11.36 之前 `word_freq` 被污染的老路。

### 3.3 语料长什么样（原文抽样，判断质量用）

| 子语料 | 真实样例（原样，未改） |
|---|---|
| Slate（journal） | `You're right, Maxim's strong point is that it's totally unsentimental and ungenteel.` |
| PLoS（technical） | `Kofi Annan, the Secretary-General of the United Nations, recently called attention to the clear inequalities in science…` |
| Switchboard（telephone） | `hi um yeah i'd like to talk about how you dress for work and and um what do you normally what type of outfit do you normally have to wear` |

> ⚠️ **口语转写是「全小写 + 不给标点 + 大量填充词 + 重复词」**（第三行不是排版问题，原文就这样）。
> 实测 Switchboard 那 3,134,115 个词里：`uh` **83,104** / `yeah` **45,925** / `um` **37,134** /
> `you know` **35,738** / `i mean` **7,509** / `okay` **5,491**（`like` 23,595 有歧义，算进去会高估）。
> 这一层如果整包接进来，会往 target 表里塞进一批「搭配只有 `uh`」的条目 ——
> **option B（只接书面）的主要理由就在这里**。

---

## 5. 分词差异：PTB 会把缩略词切开

| | 例子（实测） | MASC 里占比 |
|---|---|---|
| PTB 切分 | `it` + `'s`（`VBZ`/base=`be`）、`ca` + `n't` | **7,428 token = 1.49%** 的真词是 `'s/n't/'re/'ve/'ll/'d/'m` |
| Brown 切分 | `it's` 一个 token | 0（语料本身没有这种切分） |

**影响**：这些 clitic 会进 `freq`（`'s` 在 MASC 里 3,496 次），挤占「词形」与窗口位置；
它们当不了 target（词性不符），但会当**搭档**出现（`'s` 是 `vbz`，**在 `COLLOC_POS` 里**）——
也就是会出现 `take ↔ 's` 这种「搭配」。接的时候必须显式决定：合并回前一个词（PTB 反切分）还是直接丢弃。
**这条决定必须写进 `brown_corpus.py` 的文档字符串**，否则下一个人会各自实现一套。

---

## 6. 覆盖率：target 与实际可见搭配是两件事

口径与 `data_processing/build_collocations.py` **逐项对齐**（`WINDOW=4` / `MIN_COUNT=2` / `PMI≥1` /
`TARGET_POS` / `freq≥5`），并用 **Brown 复算校验过**：复算得到 target **11,282** / 有搭配 **10,628** /
入库行 **149,123** / token **998,360** —— 与真库 `data/collocations.db` **四个数逐项相等**。
所以下表的 OANC 数字是同一把尺子量出来的。

| 语料 | 真词 | target（freq≥5） | 有 ≥1 条搭配 | 语料侧统计 |
|---|---|---|---|---|
| **Brown（现状）** | 998,360 | **11,282** | **10,628**（其中 PMI≥1 的 9,590） | V11.36 已入库 |
| **MASC 3.0.0** | 497,002 | **6,368**（严格口径；宽口径含专名/副词是 8,199） | 未预演（半量语料，不作决策依据） | 只作**格式**样本，数字不与上面两行比 |
| **OANC 1.0.1** | 14,516,037 | **40,997**（其中 **38,127 = 93.00%** 在主库有词条） | **40,743**（PMI≥1 **39,680**） | 预演，不入库 |

**按常用度分层**（ECDICT `frq_rank`，分母是「有排名的词」8,781 / 17,813 / 42,231）：

| 前 N 常用词 | Brown 有 target | OANC 有 target | Brown 有 PMI≥1 搭配 | OANC 有 PMI≥1 搭配 |
|---|---|---|---|---|
| 1 万 | 64.71% | **88.25%** | **57.42%**（5,042） | **88.10%** |
| 2 万 | 40.21% | 81.60% | **34.65%**（6,172） | 80.62% |
| 5 万 | 19.01% | 52.20% | **16.27%**（6,873） | 50.77% |

> 📌 **「target 涨 5 倍」不等于「界面好看 5 倍」**。target 只要求「这个词在语料里出现 ≥5 次」，
> 而界面上真能显示的搭配还要过 `count≥2` + `PMI≥1` + 搭档词性 三道门。
> 上表左右两列必须一起看 —— 这也是 V11.36 定下的规矩（**隐藏必须报数**）。

**增长曲线（OANC 累计词数 → target 数）**也量了，但**它不是「语料越大涨越快」**：

```
 1,000,000 词 →  4,857      5,000,000 词 → 17,639
 2,000,000 词 →  7,031     10,000,000 词 → 33,137
 3,000,000 词 →  8,593     14,500,000 词 → 41,336
```

（这张曲线是 `measure_oanc_zip.py` 按**每个 token 的词性**累加的，口径与 §6 表格的
「一词取主词性」（40,997）差 **0.7%** —— 绝对数看表格，形状看这张图。）

两处台阶是**语料顺序**造成的，不是规模效应：
① 0–3.2M 全是口语转写（Charlotte + Switchboard），**前 1M 词只产出 4,857 个 target**，
   而 Brown 的 1M 词（书面）是 **11,282** —— 同样规模，口语只有书面的一半不到；
② 3.3M 起 Slate 的 4.2M 词涌进来，3M→4M 就从 8,593 跳到 13,083。
**结论：target 密度主要由「文体」决定，规模只排第二。** 所以 §6 上面的分层表按**常用词**算，
不按「语料有多大」算 —— 否则口语语料会把结论带偏。

---

## 7. 结论：值不值得接

### 7.1 收益（实测）

- **常用词覆盖率是真提升**：前 1 万从 64.71% → 88.25%，前 2 万从 40.21% → 81.60%。
  这正是 §3.7 当初的疑虑（「覆盖率还是太低」）——**加语料确实能解决它**，而且不是靠调门槛。
- **语料是当代的**（2000s 的新闻/邮件/网页），能补 Brown（1961）没有的词：`internet` / `email` /
  `website` 这类在 OANC 里都是高频内容词。
- **许可干净**：OANC「unrestricted in terms of usage and redistribution，含商用」；
  MASC 是 **CC BY 3.0 US**（署名即可）。

### 7.2 代价（也都是实测的）

1. **语料适配层**：XCES 解析（OANC）/ GrAF 解析（MASC）+ 字符偏移切片 + 句子层两种 `type` +
   PTB→Brown 映射 + clitic 规则。这些**必须塞进 `brown_corpus.py`**，不能新起一个读取器。
   估计 200–300 行 + 一整套守卫（按本项目标准：`iter_sentences()` 的输出形状、词性映射的自检、
   两个语料的同一份判据）。
2. **不均衡的影响比预想小，但不是零**：journal + technical + telephone 占 78%，补上的 target
   里确实混着 biomed 术语与电话口语词；实测 **40,997 个 target 里 38,127（93.00%）在主库有词条**，
   只有 **2,870 个（7.00%）** 是「主库没有的词」—— 白占 `targets` 表的量级不大。
   （真正要担心的是另一半：这些 target 的**搭配词**里有多少是 `uh`/`um` 这类转写噪声，见 §3.3。）
3. **不能复用现有搭配表**：`collocations.db` 的 149,123 行是按 Brown 建的，
   换语料 = **整表重建**（`data/` 不进仓库，但本机要重跑；按 Brown 2 分钟 × 15 倍语料估 30 分钟左右）。
4. **一条搭配也不保证**：target 涨到 40,997 不代表界面好看，见 §6 的两列对照。

### 7.3 三个选项（按用户描述的顺序排，不替他定）

| 选项 | 做什么 | 代价 | 收益 |
|---|---|---|---|
| **A. 接全量 OANC** | 写适配层 → 重建搭配库（14.5M 词） | 200–300 行适配 + 守卫 + 30 分钟重建 | 前 1 万覆盖 88.25%，target 40,997（93% 在主库） |
| **B. 只接书面部分** | 去掉 3.2M 口语转写（spoken 占 21%，target 密度最低） | 比 A 少一半解析工作（口语的 `u` 层不用管） | 语料 11.4M，密度更高；但丢掉口语搭配 |
| **C. 不接，维持 Brown** | 什么都不做 | 0 | 前 1 万覆盖停在 64.71% |

**如果让我给建议**：**A 或 B 都值得做，但要单独立项、按「外部数据第 7 步」的规格做**
（独立小库 + 唯一实现 + 守卫 + 假绿检验），不要顺手塞进现有构建脚本。
理由是这一项的收益是可量化的（覆盖率翻倍），而代价集中在**一次性的语料适配层**，
不像 V11.36 那样会影响已有排序口径。

---

## 8. 复现命令（全部可重跑）

```bash
# 1) 下载（本机直连只有 20–41 KB/s，走镜像 + sha256 校验）
curl -L -o OANC-1.0.1-UTF8.zip \
  https://gh-proxy.com/https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/OANC-1.0.1-UTF8.zip
curl -L -o MASC-3.0.0.zip \
  https://gh-proxy.com/https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/MASC-3.0.0.zip
curl -L -o SHA256SUMS \
  https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/SHA256SUMS
sha256sum -c <(grep -E 'OANC-1.0.1-UTF8.zip|MASC-3.0.0.zip' SHA256SUMS)

# 2) 体量与标签（直接读 zip，不解压；8,826 篇约 21 分钟）
./venv_rag/Scripts/python.exe tests/measure_oanc_zip.py \
  --zip /f/tmp/anc37/OANC-1.0.1-UTF8.zip \
  --main-db data/unified_db/vocabulary.db \
  --dump-targets /f/tmp/anc37/oanc_targets.tsv

# 3) MASC 的同一套口径（392 篇，约 15 秒）
./venv_rag/Scripts/python.exe tests/measure_anc_corpus.py \
  --masc-dir /f/tmp/anc37/masc/MASC-3.0.0 --main-db data/unified_db/vocabulary.db

# 4) 预演搭配构建（两遍扫描，约 25 分钟）：target / 有搭配 / 按常用度分层
./venv_rag/Scripts/python.exe tests/measure_oanc_colloc.py \
  --zip /f/tmp/anc37/OANC-1.0.1-UTF8.zip \
  --ecdict data/ecdict.db --main-db data/unified_db/vocabulary.db
```

> 三个 `tests/measure_*.py` 是**调研脚本**，不进产品链路、也不进回归套件；
> 数据全在 `/f/tmp/anc37/`（临时目录），`data/` 与仓库都没有多出任何东西。

---

## 9. 未验清单（诚实边界）

- **官网 14,623,927 词 vs 我数出 14,516,037 真词**，差 107,890（0.74%）。最可能是
  「官网把 2 篇缺 `-hepple.xml` 的文档也算上了」+ 「标点/补白判定口径不同」。
  **没有逐篇对账**，所以文档里两个数都写出来。
- **OANC 的 `.anc` 里声明的标注层数与实际文件数**：抽查 200 篇全部有 `-hepple.xml` 与 `-s.xml`，
  全量只发现 2 篇缺 hepple；**没有逐层核对 `-np.xml` / `-vp.xml` 的完整性**（搭配用不上）。
- **MASC 的 `original-annotations/`（FrameNet / PropBank / MPQA 等）没看**，与本项无关。
- **没有实测「PTB→Brown 映射」对 target 的影响**：映射表只有 18 条，但 `NNP→np` 后专名不进 target，
  这一条是否该保留（专名值不值得当 target）**没有单独量过**。
- **没测「同一批 target 在 OANC 与 Brown 上的搭配重合度」**：本次只算了「有没有」，
  没算「同一 target 的 top-5 搭档换了几成」——真要接的时候必须补（`measure_zipf_ranking.py` 那种前后对照）。
