# 微软商店文案包：EngNet（词汇智能体 / Vocabulary Agent）

> 适用版本 **V11.93**（2026-10-22）· 用途：直接粘进 Partner Center 的「应用商店列表」页面。
> 结构：**§1 短描述**（搜索列表/卡片，≤200 字）· **§2 详细描述**（约 500 字）·
> **§3 产品功能**（商店的"功能"列表，建议 12–16 条）· **§4 英文版**（清单语言是 `en-us`）·
> **§5 提交前必须对齐的身份** · **§6 不要写的话（写了会与开源声明/免责声明打架）**

---

## 1. 短描述（搜索列表用）

> 背了十年单词，还是不知道 `biology` 为什么这么拼。
> 词汇智能体把 238 万词条的**词源、词根词缀、词族与语义关系**装进你的电脑：输入一个词，牵出一整片词。
> **完全离线**，不联网也能查；**不填 API Key 也能用**，填了可接你自己的大模型。
> 开源（AGPL-3.0），商店版一键安装、自动更新。

**实测 136 字符 / 96 个汉字**（去掉空白与 Markdown 标记后统计）—— 离 200 字上限还留着 60 多字余量，
方便你按商店实际限制再加一句卖点。

---

## 2. 详细描述

**你背过的单词，多半只是"记住了中文"**

看到 `biology`，你知道是"生物学"。但 `bio-` 为什么是"生命"、`-logy` 为什么是"学科"、
它们各自从希腊语哪一路进到英语、还有哪些词跟它们同根 —— 这些没人告诉你，
于是每个词都是一条孤立记忆，背了忘、忘了背。

**词汇智能体把这些「为什么」摊开给你看**

内置 238 万词条的高质量结构化英语词库，全部离线跑在你自己电脑上。查一个词，
得到的不只是释义：词源链、词根词缀拆解（含 25 组 / 78 个形态分类槽）、同根词族、
近义/反义/上下位/部分—整体的语义关系图谱，以及真实语料里的例句与搭配。

**三种 AI 模式，你说了算**

- **无 AI（默认）**：一个模型都不调，纯本地查询，断网照常用；
- **本地 AI**：接你自己机器上的 Ollama，数据不出本机；
- **在线 AI**：接任何 OpenAI 兼容接口，用你自备的 Base URL、模型与 API Key，直连服务商。

不填任何 Key 也能完整使用查词、词源、词族、搭配、单词本与复习计划。

**给谁用**

英语学习者（想知道"为什么这么拼"而不只是"这是什么意思"）、词源爱好者（喜欢顺着词根
一路挖下去）、语言研究者（需要一个可查询、可导出、可自行扩展的本地语料工具）。

**开源**

本软件以 **AGPL-3.0-or-later** 完全开源，源码可查、可改、可再分发。
商店版与开源仓库是同一份程序，我们额外提供的只有：一键安装、自动更新，
以及预先放好的完整词库（4.57 GB，9 个库）—— 这些你也可以自行构建。

**系统要求**：Windows 10 1809 或更高 / Windows 11（x64）。安装后约占用 4.6 GB 磁盘，
**安装在系统盘**（商店版由 Windows 决定安装位置，无法改到其他盘；磁盘紧张请用官网的 exe 安装包，
它支持把程序与词库一起装到 D 盘等任意目录）。

**实测 656 字符 / 446 个汉字**（去掉空白与 Markdown 标记）。按"汉字数"算在 500 字附近；
如果你要按"字符数"卡到 500 以内，删掉上面最后那行「系统要求」、再把「给谁用」的三个括号注释缩短，
就能落到 560 左右 —— 剩下的骨架（痛点三段 + 三种 AI + 开源）一个字都不用动。

---

## 3. 产品功能（商店「功能」列表，逐条粘贴）

1. **238 万词条离线词库** —— 断网也能查，查询不排队、不上传
2. **词源链** —— 从哪门语言来、经过什么形态、什么时候进英语
3. **词根词缀拆解** —— 前缀 / 词根 / 后缀各自含义与能产性，含 25 组 / 78 个形态分类槽（前缀后缀同化规则）
4. **词族** —— 同根词一起摊开，带词频，一眼看出哪些值得先记
5. **词汇网络图谱** —— 近义 / 反义 / 上下位 / 部分—整体，可切"按类别""按来源"两种视图
6. **真实语料例句与搭配** —— 不是编的句子，来自公开语料
7. **程度级阶** —— 看一个词在"小—大"这类量级上的位置与同阶词
8. **单词本与复习计划** —— 加入即排期，按"记得/模糊"自动往后推
9. **测验与填空** —— 自测、导出 Anki、看学习报告
10. **三种 AI 模式** —— 无 AI / 本地 Ollama / 在线自定义大模型，默认不调用任何模型
11. **完全本地运行** —— 服务只监听 127.0.0.1，不对局域网开放，不触发防火墙弹窗
12. **打开即用** —— 双击图标自动打开浏览器界面，无需配置
13. **AGPL-3.0 开源** —— 源码可查、可改、可自行构建，商店版不含独有功能

---

## 4. English version（清单语言 `en-us` 用这份）

**Short description (search listing)**

> You memorised the word but never learned *why* it is spelled that way.
> Vocabulary Agent puts a 2.38-million-entry English lexicon of **etymology, roots and
> affixes, word families and semantic relations** on your own PC — look up one word,
> open a whole web of them. **Fully offline**, and AI is optional: plug in your own key
> or use none at all. Open source (AGPL-3.0); the Store version adds one-click install
> and automatic updates.

**Detailed description**

**Most vocabulary apps stop at the translation**

You know *biology* means "the study of life". What nobody tells you is why *bio-* means
life, why *-logy* means "study of", which route each came through into English, and which
other words grew from the same root. So every word stays an isolated memory.

**Vocabulary Agent shows you the why**

A 2.38-million-entry structured English lexicon, running entirely on your machine. A single
lookup returns the etymology chain, a morpheme breakdown (roots, prefixes, suffixes, with
78 morphological slots in 25 prefix/suffix assimilation groups), the word family with frequency data, a semantic relation
graph (synonyms, antonyms, hypernyms, part–whole), plus real corpus examples and
collocations.

**Three AI modes — your choice**

- **No AI (default)** — nothing is called; fully offline lookups keep working with no network.
- **Local AI** — connect your own Ollama instance; nothing leaves the machine.
- **Online AI** — connect any OpenAI-compatible endpoint with your own base URL, model and
  API key, straight to your provider.

Everything except online AI works without a key: lookups, etymology, word families,
collocations, your vocabulary notebook and spaced-repetition schedule.

**Who it is for**

English learners who want to know *why* a word is spelled that way, etymology enthusiasts
who enjoy following a root down its branches, and language researchers who want a local,
queryable, exportable corpus tool.

**Open source**

Released under **AGPL-3.0-or-later**. The Store version is the same program as the
repository; what we add is one-click installation, automatic updates, and a pre-installed
full lexicon (4.57 GB across 9 databases) that you are also free to build yourself.

**Requirements:** Windows 10 1809+ / Windows 11 (x64). About 4.6 GB of disk after install.
The Store build installs **on the system drive** — Windows chooses the package location and it cannot be
redirected. If your system drive is tight, use the standalone installer from our website, which can
place both the app and the 4.57 GB lexicon on any drive you choose.

---

## 5. 提交前必须对齐的三处身份（**改错一处就装不上/上不了架**）

| 名字 | 现在是什么 | 在哪定 | 能不能改 |
|---|---|---|---|
| **商店列表显示名** | 你打算叫「词汇智能体 / Vocabulary Agent」 | Partner Center「产品名称」 | 申请时必须与保留的名字**逐字符**一致 |
| **包的显示名** | 现在还是 `EtymologyRAG` | `build/windows/msix/identity.json` 的 `display_name` | 能改，改完**要重打包、重签名** |
| **包名（Package/Name）** | `EtymologyRAG.Desktop` | 同上 `name` | **发布后不可改**，Windows 靠它认同一个应用 |

⚠️ 所以"改名"这件事要**在上架之前**想清楚：一旦以 `EtymologyRAG.Desktop` 发过一次，
以后就永远是这个包名。列表显示名可以叫「词汇智能体」，但**开始菜单、任务栏、设置里的应用名**
来自 `display_name`——想让它也显示中文名，就得在打包前改 `identity.json` 并重打 891.6 MiB 那个包。

---

## 6. 不要写的话（写了会自相矛盾，甚至触发审核问题）

| ✗ 不能写 | 为什么 | ✓ 改成 |
|---|---|---|
| 「购买商店版可获得**完整的高级形态规则库**」 | 商店版与开源仓库是**同一份程序、同一份词库**：9 个库、78 个形态分类槽，开源用户自己构建也能拿到。写成"商店版独占"既与程序内的免责声明冲突，也与 AGPL 的分发义务冲突 | 「商店版**预置**完整词库（4.57 GB / 9 个库），无需自行构建」 |
| 「AI 自动生成词源」 | 词源来自词库（ECDICT / Open English WordNet / Wiktionary 等），AI 只做额外分析 | 「词源来自结构化词库；AI 可选，用于深度分析」 |
| 「云同步 / 多端同步」 | 现版本没有云；单词本同步走用户自己的文件 | 不写，或写「单词本可整目录备份/导入导出」 |
| 「支持 Mac / Linux / 手机」 | 商店版只有 Windows x64 | 只写 Windows 10 1809+ / 11 |
| 「7×24 客服 / 一对一指导」 | 商店版明确不含一对一技术支持 | 「问题请在开源仓库提 Issue」 |
| 「免费」「永久」等承诺 | 定价策略由你定，文案不该替它锁死 | 不写价格 |

**可以放心用的数字**（都是实测/可复算的）：

| 数字 | 来源 |
|---|---|
| 238 万词条 | `words` 表 2,380,743 行 |
| 494 万条语义关系 | `relations` 表 4,940,254 行 |
| 25 组 / 78 个形态分类槽 | `rules/morpheme_variant_rules.json`（`ai_helper.variant_slot_stats()` 现算） |
| 9 个库 / 4.57 GB | `data/DATA_VERSION.json`（9 库 4,906,573,824 B） |
| 安装后约 4.6 GB | 891.6 MiB 包解开 = 4.57 GB 词库 + 约 28 MB 程序 |
