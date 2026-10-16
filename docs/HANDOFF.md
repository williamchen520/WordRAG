# 交接板（HANDOFF）

> **三方（WorkBuddy / VS Code+CodeBuddy / 你）共用的唯一事实来源。**
> 协作介质是**这个文件**，不是任何一边的聊天记录。
>
> - **开工前**：读「0 当前状态」+「1 锁」+「2 待办队列」，领一张卡，并在「1 锁」登记，
>   然后**立刻在「5 交接日志」追加一行带时间戳的开工记录**。
> - **进行中**：每完成一项验收就追加一行。**没有时间戳，人看着面板上的进度计数
>   分不清"在跑"和"卡死"** —— 2026-10-16 就因此误判并按下 Undo，
>   把正在进行的工作连同临时文件一起删掉了。
> - **收工前**：把卡片移到「3 已完成」或更新进度，填「5 交接日志」，释放锁，commit + push。
> - **交接日志只追加**，不要改写别人的行（两个人同时改同一张表会互相冲掉）。
>   要改状态表，先在「1 锁」登记。

---

## 0. 当前状态（一眼看完）

| 项 | 值 |
|---|---|
| 版本 | **V11.31**（前端）/ `API_VERSION` = **V11.30**（**本版纯前端**：`graph-module.js` + `css/style.css`；后端一行没动，所以 `API_VERSION` **不**递增 —— 只有后端真改动才递增它） |
| 分支 | `feature/morphology-databases`（仓库默认分支；`main` 只有 LICENSE，**永不改动**） |
| HEAD | 以 `git log -1` 为准（写死哈希必然过时；当前主线 **V11.31** 做**图谱悬停提示与边样式**（T2），上一版 V11.30 做**词族拉丁前缀归一**，补 T3 的 `export`/`support` 缺口）
| 远端状态 | **V11.31 已推送**（2026-10-17 05:1x 用户令「配送过去的吧」后推送，`git push` 回显 `36efd1d..8422c4b`，随后 `git fetch` + `--left-right --count` = **`0 0`** 复核通过；紧接着用户令「推进仓库，把我们的内容推进仓库」→ 又把上方那笔**交接板同步提交**推上去，回显 `8422c4b..c48ef6c`，同样复核 `0 0`）；**V11.30 已推送**（2026-10-17 00:1x 用户令「推送到仓库里头去」后推送，`git push` 回显 `3421e80..0006488`，随后 `git fetch` + `--left-right --count` = **`0 0`** 复核通过）；远端最新 = **V11.31**（V11.19 / T4 盘点 / V11.20～**V11.29** / README 重写 **全部已在远端**；**V11.29 已于 2026-10-16 23:0x 推送**；2026-10-16 22:3x 用户令「继续把它推到仓库里吧」后推送，`git push` 回显 `03a949d..8795680`，随后 `git fetch` + `--left-right --count` = **`0 0`** 复核通过。**2026-10-16 23:0x 用户令「推到仓库里头吧」后推送 V11.29**，`git push` 回显 `f7e076c..bc425f8`，同样 `git fetch` + `--left-right --count` = **`0 0`** 复核通过）。推送时一律 `git push origin feature/morphology-databases`，推完用 `git fetch` + `--left-right --count` 复核（**push 回显成功 ≠ 远端真收到**）。**具体哈希一律以 `git log` / `git rev-parse` 为准 —— 本节刻意不写死**（写死必然过时：连「文档同步」这种提交自己就会让那行变假） |
| 服务端口 | **`5099`** = 当次验收端口（后端进程 V11.19，前端是工作区最新代码 —— Flask 按请求读盘，改前端**无需重启**）。**`5000`** = 当天 09:02 起的旧进程（PID 20748，后端 V11.15），前端同样是工作区最新（当前 V11.28），只有后端 Python 行为落后（缺 V11.16/V11.18/V11.19/V11.28 四处修复）。判断端口新旧要看**功能探针** `/api/word-family/status` 里有没有 `"ranking":"corpus-freq"`，**别看 `/api/stats` 的 version** —— 它只说明后端代码是哪一版，不说明进程重启过（V11.28 起后端版本号虽已递增到 V11.28，但**必须重启进程才会生效**） |
| 后端状态 | 同步回归 **16/16**、词族回归 **101/101**、输出编码回归 **6/6**、**翻译契约回归 14/14**、启动冒烟 **通过**；`VOCAB_SYNC_AVAILABLE: True`、`WORD_FAMILY_AVAILABLE: True`。⚠️ **V11.28 / V11.30 是后端自 V11.22 起仅有的两次真改动**（V11.28 加词根/词缀判定、V11.30 加拉丁前缀归一），`API_VERSION` 已从 V11.19 递增到 **V11.30** |
| 前端状态 | 机验全绿（无头 harness **20 节** exit 0，暴露 **352** 个名字，**128** 项关键接口全暴露；假绿检验 V11.26 **6/6** + V11.27 **8/8** + V11.28 **7/7** 全命中并逐字还原；**V11.29 新增 3 项**（index.html 顺序 / 孤儿检测 / 契约漂移）也逐字还原；**V11.30 新增 7 项**（词族前缀归一，含 2 项反向约束）同样逐字还原；**V11.31 新增 6 项**（图谱样式表守卫，含 3 项反向约束）同样逐字还原；新增回归第 7 项 `tests/check_ctx_contract.py`（42 个模块↔模块依赖点））。**真实浏览器验收（agent-browser）已全量通过**：2026-10-16 13:55–16:10 在 **5099** 上逐项走完 —— 学习曲线 / 测验 / 报告 / 词族 / 双语翻译失败态与重试 / 图谱导出 PNG+JSON / AI 建议三件套 / SM-2 复习标记，**全程零 JS 报错**。另据此抓到并修掉了 V11.23 那条写坏词表的路径、V11.24 那条「收藏与单词本两套存储」的断层、以及 V11.26 的存储形态断层。**→ 交接板上已无「唯需人眼」的遗留项**（V11.25 / V11.26 / V11.27 / V11.28 新增的界面元素按用户 17:09 规则未做人眼验收） |
| 服务启动 | ✅ **V11.16 起可正常启动**（含"输出重定向到日志文件"场景）。P1「启动即崩」已修 —— 处置记录见 T1「发现的问题」下方 |
| 当前占用 | 无（WorkBuddy 于 2026-10-17 01:0x 完成 **T2 · 图谱悬停提示与边样式**（V11.31）：2 个业务文件 + 新增无头回归第 20 节守卫与 6 项假绿检验，**已推送**（`8422c4b`；紧随的「交接板状态区同步」提交 `c48ef6c` 于 05:1x 亦已推送）） |
| T1 进度 | ✅ **已完成**（机验全绿 + **2026-10-16 11:01 用户实机验证通过**，原话「问题不大，功能上没什么问题」） |
| T6 进度 | ✅ **已完成**（V11.17 前端 + V11.18 后端排序修复；实机部分并入 T1 验收项 7，已随 T1 一并通过） |
| T4 进度 | ✅ **已完成**（2026-10-16 11:10，纯分析）。产出 `docs/V10_LOST_FUNCTIONS.md`：**126 项核对无误**，拆为 103 已覆盖 / **23 真缺失** |
| T5 进度 | ✅ **已完成**（V11.25）。单词本可导出 Anki 可直接导入的 `.txt`（两列，无需改模板映射）与 Excel 友好的 `.csv`；导入认 Anki 文件头 / 标签列 / 引号字段 / HTML |
| T7 进度 | ✅ **已完成**（V11.27）。**例句挖空填空**（第三种题型）+ Anki 挖空卡导出。这是队列里最后一个编号任务完成后，用户说「我们进行下一步吧」、由实现方在两个二阶候选（例句挖空 / 词族路径进阶）里选定的那一项 —— 选它的理由是数据已在库里、只缺加工层 |
| T8 进度 | ✅ **已完成**（V11.28，**已推送**）。**词根/词缀判定** —— 二阶候选「词族学习路径进阶」落地。这项**从量化产出里挖出真缺陷**（不是加功能）：`stem_of()` 把派生词缀也当词根，`happiness` 的同族词成了 `business / darkness / weakness`，**40 词样本里 28% 被污染**。**二阶候选至此全部做完** |
| T3 进度 | ✅ **数据层缺口已补**（V11.30）。`export` / `support` 找不到 `port` 族曾记为「数据缺口」，实测是**归一化缺口**（词源链只到 `exportare` / `supportō`，没有裸词根）—— 拉丁前缀归一后已归位 |
| 双语翻译 | ✅ **V11.19 已修**（用户 10:16 报告「英文翻译不出中文」，根因已用真实日志定案）。详见下方 T1「发现的问题」#3 |
| 词族索引 | **已构建**（`data/word_family.db`，V11.30 重建后 **89.3 万对**（888,220 → 893,365，前缀归一净增 5,145 对）+ **词频表 21,435 词**）。在 `data/` 下、已被 gitignore，**本机已有，无需重跑**；换机器或删库后才需要 `python web_service/word_family.py --build`（约 65 秒）。⚠️ **换机器后 `data/sources/brown.zip` 也不存在** → 词频表为空、排序退化为「义项数优先」（仍可用）；要恢复词频把 brown.zip 放回 `data/sources/` 再 `--freq-only`（约 5 秒） |
| 架构文档 | `docs/ARCHITECTURE.md`（模块边界 / 数据流 / 禁止事项，2026-10-16 建立并核对过代码；V11.16 补 `console_io.py`，V11.17 补 `family-module.js` 与词族降级规则，V11.18 补词族排序规则与词频表，V11.19 补**翻译接口契约**（流 4）与失败降级规则，V11.21 补 **AI 建议模块边界**与「失败不得伪装成功」通用规则，V11.22 补**每日计划（流 6）**与「同一口径只许一处算法」通用规则，V11.24 补**单词本单一数据源**与「一个概念不许两套存储」通用规则，V11.25 补**词表导入导出（流 8）**与「转义必须两边配对」通用规则，V11.26 补**流 9：外部数据入口**与「读持久化数据先验形态」通用规则，V11.27 补流 10：例句挖空与三条通用规则，**V11.28 补词族的词根·词缀判定**与「已有的清单≠能用的清单」「降级不许静默」两条通用规则，**V11.30 补词族的拉丁前缀归一**（流 3 续）与「字符串上像不算证据」一条通用规则） |
| T4 后续 | ✅ **①图谱导出 PNG/JSON 已完成**（V11.20）、✅ **⑤AI 建议三件套 已完成**（V11.21）、✅ **④每日计划页 已完成**（V11.22，用户拍板「并入单词本」）。**T4 建议补的 7 项已全部收尾**；仅剩的 **②移动端响应式 6 项已于 2026-10-17 05:3x 由用户明确搁置**（原话「暂时不开发这个功能，功能完善后再考虑这个问题」）—— **已记档、不开发**，复活条件与 6 项明细见「2 待办队列」的 T4 卡 |
| 代码清理 | **2026-10-16 已归档**：`archive/`（static_old 1.24 万行 + query_engine 0.24 万行 + 旧入口 app.py）+ 删 app.js.v116.bak。仓库 4.0 万 → **3.09 万行**（口径与精确数字见 ARCHITECTURE §1 / VERSION_HISTORY 版本统计）。各套回归全绿 |
| 存储加固 | ✅ **V11.26 已完成**（真实浏览器验收挖出的**第二个断层**，V11.24 是第一个）。外部数据整块进状态前先验形态，范围只有三个入口：`loadVocab`（localStorage 三键）/ `syncPull`（后端响应）/ `searchHistory`。坏数据 → 不塞 + 备份到 `<key>__bak` + 顶部横幅提示；好数据 → 原样保住（不连坐）。**搜索历史那处原本连 try/catch 都没有，存坏一次就是 setup 抛错 = 整站白屏** |
| 例句挖空 | ✅ **V11.27 已完成**。主库 `words.examples` 有 32.7 万条（占 238 万词条的 13.7%），原始数据**不能直接用**：必须**先切句再筛**（常用词可用率实测 65.2% → 69.8%，脚本 `tests/measure_cloze_coverage.js` 可复现）。确定性择优；零题**不置 `quizFinished`** 并把「库里没可用句」与「查询失败」分开报；Anki 挖空卡导出（`#notetype:Cloze` 单列）；**自己的导出不许被自己导回**（`{{c1::word}}` 会被读成"单词"，且不报错）。⚠️ 四条过滤（方括号 / 诗句分隔 / 引号配对 / 露骨内容）是**读真实产物**才发现的，机验全绿时它还在 |
| 词族质量 | ✅ **V11.28 已完成**（**已推送**）。`stem_of()` 把派生词缀当词根，`ness`(10,848 词)/`abl`(4,208)/`less`(3,804)/`ment`(1,310) 冒充词根 → `happiness` 的同族词成了 `business / darkness / weakness`。两条**量出来的**判据：① 规模上限 `MAX_ROOT_FAMILY=1400`（真词根最大 1,292，词缀最小 1,451，中间是空档）；② 词缀表 14 条只补 674–1394 段。**可疑词干占比 40 词样本 28% → 0%**。⚠️ **差点犯的错**：`rules/morpheme_variant_rules.json` 是前缀变体表，`sum`/`por`/`com`/`con` 这些前缀词干**恰是真词根**，一刀切会毁掉真词族 —— 已加反向断言钉住。降级不静默：`family_kind='affix'` + `roots_ignored`（带规模与理由）。**V11.30 续修**：拉丁前缀归一 —— `export`/`support` 曾查不到 `port` 族（一度记为"数据缺口"，实测是**归一化缺口**），现由 17 条定表前缀 + 对齐 + 词根非前缀三条判据收口，`port` 族 **191 → 235** |

**一句话**：T1 已通过、T4 盘点已完成（建议补的 7 项全部收尾）、T6 / T5 / T7 均已完成 —— **队列里已无未开工的编号任务**。V11.23 修掉「下拉框切词表 → 保存」写坏词表、V11.24 修掉「⭐ 收藏 与单词本两套存储」、V11.26 修掉「本地存储形态不校验」，三件都是**真实浏览器验收挖出来的真 bug**，均已在远端。**真实浏览器全量验收（2026-10-16 13:55–16:45）已把曲线 / 测验 / 报告 / 词族 / 翻译失败态与重试 / 图谱导出 / AI 建议三件套全部走完，零 JS 报错 —— 它一共挖出三个断层，现在全部收口。** 此后按用户 19:4x「我们进行下一步吧」做了 **V11.27 例句挖空**（已推 `85385b3`），按用户 22:2x「继续」做了 **V11.28 词根/词缀判定**（**已于 22:3x 推送到远端**）—— **两个二阶候选至此全部做完**。 按用户 22:4x「就按你的结论采取更改吧」做了 **V11.29 验证层加固**（外部架构评审 6 条里量得出、值得做的那些：加载顺序单一来源 + 孤儿检测、ctx 契约检查、补 4 个漏网的跨模块名、`ai-module.js` 局部 `ctx` 改名、README 补「主库怎么来」）—— **界面行为零变化，已于 23:0x 推送到远端**。按用户「词族补缺口（推荐）」做了 **V11.30 词族拉丁前缀归一**（把 T3 卡上那条 `export`/`support` 的"数据缺口"实测为归一化缺口并补上；**后端真改动**，`API_VERSION` → V11.30）—— **已于 2026-10-17 00:1x 推送到远端**（`git push` 回显 `3421e80..0006488`，复核 `0 0`）。剩下**唯一未做的编号项是 T4 的 ②移动端响应式 6 项**（用户 12:26 未选，等于「不在手机上用就不补」）；**T2（图谱边缘样式）归属已改回 WorkBuddy 并已完成** —— 2026-10-17 00:1x 先定题（曾定给 VS Code + CodeBuddy），同晚 01:0x 用户令「先把推送到仓库之后，后面就改回 workbuddy 完成」→ 由 WorkBuddy 做成 **V11.31 图谱悬停提示与边样式**，**已于 2026-10-17 05:1x 推送到远端**（`git push` 回显 `36efd1d..8422c4b`，复核 `0 0`）。实测不是两条告警而是**每次建图 5 条样式类告警**（另加 1 条 `wheelSensitivity` 提示），且 cytoscape 会把非法选择器**静默降级成类型选择器**，`edge:hover` 块**命中所有边**，把「边默认淡化」与「点节点 → 其他边淡化」**两个设计从 V11.7 起全盖掉**（详见「2 待办队列」T2 卡）。

> 🔴 **人眼验证已经抓到一个真 bug（V11.19）**：用户 10:16 实机验证时报告「英文翻译不出中文」，
> 10:35 已用**真实日志**定案并修复。机验 12 节全绿都没抓到 —— 因为 mock 永远不会超时。

> ⚠️ **V11.18 的教训**：词族排序的缺陷是**肉眼一看就发现的**（`aport` 排在 `transport` 前面），
> 而 11 节无头回归全绿、49 项测试全过都**没抓到** —— 因为机验只能验"跑不跑得通"，
> 验不了"结果好不好用"。**这就是为什么人眼实机验证不可替代。**

### 处理顺序（用户 2026-10-16 04:10 定）

**先把本仓库（词汇智能体）做完，再动「科研助手智能体」。**
科研助手那边代码已写完，等这边收尾后再开局；开局方式已经备好：
`python tools/init_collab.py --target <科研助手仓库> --name "科研助手智能体" --branch <分支>`
（需要先拿到它的仓库路径）。

本仓库的收尾顺序：~~T1 → T6~~ → ~~T4 / T5~~ → ~~二阶候选（例句挖空 V11.27 / 词族路径进阶 V11.28）~~
—— **两个二阶候选都已做完，队列里已无未开工的编号任务**。
⚠️ 下面这句「只剩 T1 的浏览器实机部分」写于 2026-10-16 04:10，
**已过时**（T1 已在 11:01 由用户实机验证通过），保留原文仅为留存当时的决定。

---

## 📌 开工：直接把这段贴给 VS Code 里的 CodeBuddy

> 下面这段是**可直接复制粘贴**的开工指令，已经把上下文压到最小（它会自动读 `AGENTS.md`）。
>
> ⚠️ **2026-10-16 20:3x 更新**：下面这段指令的内容（T1 浏览器实机验证）**已经做完了**
> —— T1 由用户在 11:01 实机验证通过，T4 / T5 / T6 也都收尾了。
> 保留原文是为了留下当时的原始指令样式；**现在要开工的话**，
> 队列里可领的只有 **T2（UI 细节微调）**，归属 VS Code + CodeBuddy（T1 已通过，不再阻塞）。
> 领卡请直接看下面「2 待办队列」的 T2 卡片。
>
> **❌ 已失效（2026-10-17 01:0x 起）**：T2 已**改回 WorkBuddy 并做完**（**V11.31**，2026-10-17 05:1x 已推送）——
> 下面那段贴给 CodeBuddy 的 T2 指令**不用再发了**，保留原文只为留存样式。**当前待用户指派下一步**：
> 队列里仅剩 T4 ② 移动端响应式 6 项 —— **已由用户在 2026-10-17 05:3x 明确搁置**（「暂时不开发，功能完善后再考虑」）。
> **未开工的编号任务为 0，且当前无任何已开工项。**
>
> ~~**📌 当时的开工指令（2026-10-17 00:1x）**：T2 已定题，根因已量清，不需要再"先验证"。~~
> ~~直接把下面这段贴给 VS Code 里的 CodeBuddy：~~
>
> ```
> 读 AGENTS.md 和 docs/HANDOFF.md。分支 feature/morphology-databases，不要动 main。
> 不要通读代码，只读 AGENTS.md 里指定的文档段落。
>
> 本次只做 T2：图谱（Cytoscape）边缘样式。完整卡在 docs/HANDOFF.md「2 待办队列」的 T2 段，
> 先读那一节；不要按下面那段 T1 指令干活（它已过时）。也不要做 T4 ② 移动端响应式（用户未选）。
>
> 背景一句话：graph-module.js 里用了 'tooltip' 样式属性与 node:hover / edge:hover 选择器，
> 它们都不是 cytoscape 的概念 —— 每次建图打 5 条控制台告警；更严重的是 cytoscape 会把非法
> 选择器静默降级成类型选择器，于是 edge:hover 块命中所有边，把「边默认淡化」和「点节点 →
> 其他边淡化」两个设计全盖掉了（已实测：默认 / .highlighted / .dimmed-edge 三态都是 width 3 / opacity 1）。
>
> 范围：只改 1～2 个文件（graph-module.js，必要时 css/style.css）。改完立刻在浏览器看效果。
> 硬指标：加载图谱后 F12 控制台零告警；边默认 width 1.2 / opacity 0.35；点节点后其他边真的
> 淡化（opacity 0.1）；hover 有反馈；tooltip 不残留；导出 PNG 与屏幕一致。
>
> ⚠️ 修完观感会变（边从又粗又不透明变成又细又淡）—— 这是本意，先跟用户说一声。
> 不要顺手重构图谱的其他部分；发现别的问题只记录，不扩大范围。
> 改完在 docs/HANDOFF.md「5 交接日志」补一行带时间戳的记录，commit（推不推等用户确认）。
> ```

```
读 AGENTS.md 和 docs/HANDOFF.md。分支 feature/morphology-databases，不要动 main。
不要通读代码，只读 AGENTS.md 里指定的文档段落。

本次只做 T1 收尾：浏览器实机验证，只读不改。

准备（务必按顺序）：
1. cd f:/etymology-rag/web_service
2. & f:/etymology-rag/venv_rag/Scripts/python.exe web_api.py --db ../data/unified_db/vocabulary.db --port 5000
3. 起完必须**验后端是不是新进程**（别只看版本串，理由见下）：
     curl http://localhost:5000/api/stats
     curl http://localhost:5000/api/word-family/status
   后者返回的 JSON 里**必须有** `"ranking":"corpus-freq"` 和 `"freq_words":21435` 两个字段。
   —— 缺了任何一个，就说明端口上跑的还是 **V11.18 之前的旧进程**，必须重启服务再验。

   > ⚠️ **为什么不能只信 `/api/stats` 的 version**：
   > `API_VERSION` 是 `web_api.py` 里的硬编码常量，**进程不重启就永远是启动那一刻的值**。
   > 而 version 只在"后端真改了"时才递增 —— V11.20～V11.27 **全是纯前端改动，
   > 一次都没碰 `web_service/`**，那段时间后端最新停在 V11.19；
   > **V11.28 后端真改了（`word_family.py`），它才递增到 V11.28**（但仍要重启进程才生效）。
   > 所以**别拿 version 去校验服务新不新**，要看**功能探针**（`ranking`/`freq_words`）。
4. 打开 http://localhost:5000 并开 F12 控制台，任何红色报错都记下来

（V11.16 已修掉「服务启动即崩」、V11.18 修掉词族排序、V11.19 修掉翻译失败伪装成功，正常应该能起来。万一起不来，先跑
 & f:/etymology-rag/venv_rag/Scripts/python.exe tests/smoke_service_startup.py
 它会自己起一次服务并逐项告诉你哪里不对。）

按 HANDOFF.md 里 T1 的 8 项验收清单逐条给结论，格式：
「通过 / 异常 + 具体现象 + F12 报错原文」。
T6 虽然标记为已完成，但它是**没被人眼看过**的一节，请一起看：
查 port → 点「查找同族词」→ 看词根标签、同族词列表、勾选、加入当前词表。
发现的问题只记录到 HANDOFF.md 的「发现的问题」，不要改业务代码。
```

**T1 通过之后还剩**：T4（盘点 V10 丢失的 126 个函数）、T5（Anki/CSV 导入导出）。
两张卡都在下面「2 待办队列」里，都还没有人领。

> ⚠️ 上面这句是 2026-10-16 上午写的，**已过时**：T4 与 T5 均已收尾（见「2 待办队列」的 ✅ 卡片），
> 此后还做了 V11.20～V11.31。**编号任务已全部做完（T2 于 2026-10-17 01:0x 改回 WorkBuddy、05:1x 推送 V11.31）**；
> 仅剩的 T4 ② 移动端响应式 6 项 **已于 2026-10-17 05:3x 由用户搁置**（不开发，已记档）。本节保留原文只为留存指令样式，**不代表当前队列**。

---

## 1. 锁（防止两边同时改同一批文件）

开工前在这里登记，收工后删掉。同一批文件同一时间只允许一方持有。

| 文件 / 目录 | 占用方 | 用途 | 登记时间 |
|---|---|---|---|
| （空） | | | |

> **HANDOFF.md 本身**：T1 收尾只读验证期间由 CodeBuddy 持有（仅追加「交接日志」+ 更新「发现的问题」区块）。
>
> CodeBuddy 已于 2026-10-16 03:00 完成 T1 的**只读机验部分**并释放（未改任何代码）。
>
> WorkBuddy 于 2026-10-16 09:00–09:20 持有 `web_service/` + `tests/` + `docs/` 修 P1（V11.16：`console_io.py`、
> 三个入口模块、两个新测试、四份文档），**已完成并释放**。
>
> WorkBuddy 于 2026-10-16 09:24–09:50 持有 `frontend/vue_latest/` + `tests/` + `docs/` 做 T6（V11.17：
> 新建 `family-module.js`、`index.html` 加面板与脚本、`css/style.css` 加样式、无头回归加第 11 节），
> **已完成并释放**。
>
> T1 剩余部分（浏览器实机渲染 / 交互 / F12）**已于 2026-10-16 11:01 由用户完成验证，结论「功能上没什么问题」**。
>
> WorkBuddy 于 2026-10-16 11:01–11:15 持有 `docs/` 做 **T4（盘点 V10 丢失的 126 个函数，纯分析、不改业务代码）**，
> 产出 `docs/V10_LOST_FUNCTIONS.md`，**已完成并释放**（未动任何业务代码）。
>
> ⚠️ **本文件（HANDOFF.md）本身也要登记锁。** 唯一例外是第 5 节的交接日志——它只追加，天然安全。
> 2026-10-16 发生过：CodeBuddy 改本文件的同时 WorkBuddy 也在改，靠 `git diff` 才发现的。
> 运气好没冲掉，但这是靠运气。

---

## 2. 待办队列（按优先级）

### T1 · 浏览器实机验证 — ✅ **已完成（2026-10-16 11:01 用户实机验证通过）**

- **归属**：VS Code + CodeBuddy（机验）→ **用户**（实机，2026-10-16 11:01 完成）
- **状态**：✅ **已通过**。用户结论：*「我验证看了一下，问题不大，应该从功能上来说就没什么问题」*
- **涉及文件**：**只读，不要改**。发现问题只记录到本节下方「发现的问题」。
- **目标**：确认 V11.8～V11.19 新增的 8 处 UI + 1 项接口自查真的能渲染、能交互。
- **准备**：
  ```powershell
  cd f:/etymology-rag/web_service
  & f:/etymology-rag/venv_rag/Scripts/python.exe web_api.py --db ../data/unified_db/vocabulary.db --port 5000
  # ⚠️ cwd 是 web_service，所以 --db 必须写 ../data/unified_db/vocabulary.db
  #    （早期这张卡写的是 <path>/vocabulary.db，照抄会直接起不来 —— P3 已修）
  ```
  打开 http://localhost:5000 ，**同时开 F12 控制台**，任何红色报错都要记下来。
- **验收清单**（9 项全要有结论）：
  1. 单词本 → 📈 学习曲线：SVG 是否真的画出两条线（不复习 / 间隔复习），X 轴刻度、复习点标记是否正常
  2. 单词本 → 🎯 测验：能否出题、选项对错高亮、成绩单统计是否正确
  3. 单词本 → 报告：总览 / 近 7 天趋势 / 难词 TOP10 / 记忆强度分布 / 进度预测，有没有错位或空白
  4. 词表（Deck）切换下拉：切表后新词、复习、进度是否跟着变
  5. txt 导入：拖一个 UTF-8 的和一个 **GBK 记事本存的文件**，看识别词数与中文是否乱码
  6. 同步面板：注册 / 登录 / 显示同步状态（后端没起时应该显示"同步不可用"而不是崩）
  7. **V11.17 词族**（原 T6 验收项 4，一并看）：搜索 `port` → 点「🌳 词族」的「查找同族词」，
     看词根标签、同族词列表（音标/释义/共享词干）、勾选状态；点任一词是否跳转查询；
     「加入当前词表」后切到「我的收藏」看词是否真进去了。
     ✅ **V11.18 起，前几名应该是** `report` `portion` `sports` `transportation` `proportion`
     `sport` `transport` `import` `portable` `airport` —— **若又看到 `aport` / `porta` /
     `porty` 排在最前，说明排序版本不对**（那是 V11.17 的缺陷，见 VERSION_HISTORY V11.18）。
     另可顺手试 `spect`（应能查出 respect / prospect / spectacle / inspect）
  8. **（新增）**接口自查：`curl http://localhost:5000/api/word-family/status` 应返回
     `"ranking":"corpus-freq"`；若返回 `senses-only`，说明词频表不在（排序会退化但功能正常）
  9. **（V11.19 新增）双语翻译面板**：查任意词（如 `happy`）→ 等释义/例句/词源下面出现中文。
     - **空闲 5 分钟后再查第二个词**（这会让 Ollama 卸载模型、触发冷启动）：
       **允许慢**（首条可能要 30~60 秒，界面显示「翻译中…」），但**最后必须出中文**。
     - **绝不允许**：中文栏里出现英文原文（那就是 V11.19 修掉的缺陷）；
       若失败，应显示红字「翻译失败，点击重试」并**点一下能补翻成功**。
     - 对照日志确认：`grep -c "状态:503" web_service/logs/app_$(date +%Y%m%d).log`
       低并发时不该频繁出现 503。
- **完成标准**：9 项逐条给出「通过 / 异常+具体现象」，填写「发现的问题」。
- **发现的问题**：

#### 🔴 V11.15 复验（2026-10-16 04:10 · CodeBuddy）—— 新增 2 条环境级问题

**P1 · 服务在非 UTF-8 控制台「启动即崩」（阻断级，建议优先修）**

- 现象：按 T1「准备」原样执行 `web_api.py`，**进程启动即终止**，端口无监听，
  `/api/stats` 连接失败。日志尾部原文：
  ```
  File "F:\etymology-rag\web_service\ai_helper.py", line 162, in load_variant_rules
      print(f"✅ 已加载形态变化规则：{total_variants} 个分类槽")
  UnicodeEncodeError: 'charmap' codec can't encode character '\u2705' in position 0
  During handling of the above exception, another exception occurred:
  File "F:\etymology-rag\web_service\ai_helper.py", line 164, in load_variant_rules
      print(f"⚠️ 加载形态变化规则失败：{e}")
  UnicodeEncodeError: 'charmap' codec can't encode characters in position 0-1
  ```
- 根因：本机 Python stdout 编码为 **cp1252**（中文 Windows 非 UTF-8 区域）。
  `ai_helper.py` L162 / L164 用 `print()` 输出 emoji（`✅` / `⚠️`），cp1252 编不了
  → `UnicodeEncodeError` → 从 `AIHelper.__init__` 冒泡到 `main()` → **整个服务终止**。
- **放大问题（关键）**：L164 的 `except` 分支**又 print 了 emoji**，于是第一次报错被捕获后
  **立即二次抛出**，异常处理器自身失败，**完全没有降级路径**。
- 影响面：任何人按 HANDOFF 准备步骤起服务都可能起不来（取决于其控制台编码）。
  这也**解释了"端口上常有旧进程残留"**——新服务起不来，只能用旧的。
- 规避（无需改代码）：`$env:PYTHONIOENCODING='utf-8'` 后再起，或 `python -X utf8 web_api.py ...`。
- 建议修法（**本次未改，待决定**）：L162/L164 去掉 emoji，或 `print(..., flush=True)` 前
  先 `sys.stdout.reconfigure(errors='replace')`；L164 绝不能再抛。

**P2 · Python 回归在 cp1252 控制台下「假失败」（建议写进 AGENTS.md §5）**

- 现象：`tests/test_vocab_sync.py`、`tests/test_word_family.py` 直接运行会在
  **第一行 `print` 中文标题**时抛 `UnicodeEncodeError`，看着像测试挂了，实为控制台编码问题。
- 处置：加 `$env:PYTHONIOENCODING='utf-8'` 后 → **16/16 与 28/28 全过**。
- 建议：AGENTS.md §5 的两条 Python 命令前补 `$env:PYTHONIOENCODING='utf-8'`。

**P3 · T1 卡片的启动命令路径不具体（低）**

- 卡片写 `--db <path>/vocabulary.db`；本轮实际可用的是 `--db ../data/unified_db/vocabulary.db`
  （cwd = `web_service`）。建议写死具体路径，别再让下一个人猜。

#### ✅ 处置结果（2026-10-16 09:20 · WorkBuddy）—— P1 / P2 / P3 全部已修，版本 → V11.16

**结论：三条全采纳。P1 已修并配了回归测试。**

**P1（已修）** —— 你的定位是对的，这里补充两点实情，因为它们决定了"怎么修才对"：

1. **受影响的不只是 emoji，中文同样会崩。** 实测本机 `locale.getpreferredencoding() == cp1252`，
   而 cp1252 **也编不出中文**。所以那个 `except` 分支即使只去掉 emoji、仍 print 中文，
   一样会二次抛出 —— 只在 emoji 上做文章治不了根（中文在 cp1252 里同样是"编不出的字符"）。
2. **触发条件比"控制台编码"更具体**：Python 只有在 stdout 是**真实控制台**时才用 UTF-8
   （`_WindowsConsoleIO`）；一旦**重定向/走管道**（`> server.log`、后台任务、CI、Docker）
   就退回 cp1252 且 `errors='strict'`。也就是说，**恰好是"把服务当服务跑"的场景才崩**，
   而手敲命令在终端里跑反而是好的 —— 这就是它一直没被发现的原因，
   也解释了"端口上总有旧进程"（新服务起不来，只能用旧的）。

修法（治根，而不是只删 emoji）：
- 新增 `web_service/console_io.py`：把 stdout / stderr 显式设为 **UTF-8 + `errors='replace'`**。
  控制台场景行为不变；重定向场景日志变成可读 UTF-8；编不出的字符退化成 `?` 而**不再抛异常**。
- `web_api.py` / `ai_helper.py` / `word_family.py` 三个入口模块在 import 阶段各调一次
  （已写进 AGENTS.md 硬约束 #7，防止下一个人漏掉）。
- `load_variant_rules()` 的两处 print 改用 `safe_print()` —— 保证 **`except` 分支自身永不抛出**；
  加载失败只降级为 `variant_rules = None`（构词法退化为仅用数据库数据）。
  这正是你说的「**完全没有降级路径**」那一点。
- **不加**"用户自己去设 `PYTHONIOENCODING=utf-8`"这个前提：程序不该依赖使用者 shell 的环境变量，
  换台机器、换个终端就复发。

证据（都可复跑）：
- `tests/test_console_safety.py` → **6/6 通过**。其中第 1 项是**环境有效性检查**：
  先证明"不加防护时确实会抛异常"（实测 exit=1），避免整个测试假绿；
  在 UTF-8 locale 的机器上该项会自动 SKIP 并说明原因。
- `tests/smoke_service_startup.py` → **通过**。真起一次服务（stdout 指向真实文件 + 清掉 UTF-8 环境变量），
  校验 HTTP 就绪 / 进程存活 / 四条启动日志齐全 / 日志为合法 UTF-8，跑完自己关掉进程。
- 修复后启动日志实测：
  ```
  分类槽规则: 已加载 (F:\etymology-rag\rules\morpheme_variant_rules.json)
  ✅ 已加载形态变化规则：78 个分类槽
  词族: F:\etymology-rag\data\word_family.db（已建索引）
  🤖 AI 智能问答功能已启用（V11.2 - 引用来源 + 构词法）
  ```

**P2（已修）** —— `AGENTS.md` §5 已补上 `$env:PYTHONIOENCODING='utf-8'` 及其原因，
并把两个新测试加进验证清单；§6 已知坑补两条（重定向编码坑、端口旧进程坑）。

**P3（已修）** —— T1 卡片的「准备」已改成 `--db ../data/unified_db/vocabulary.db` 并注明原因。

**顺带修掉一个比上面三条更要紧的洞**：
`morpheme_variant_rules.json`（78 条形态规则）实际放在 `rules/` 目录，
但 `web_api.py` 的候选路径列表里**没有这一条** —— 所以 `load_variant_rules()` **从来没成功过**，
启动日志永远是「分类槽规则: 未找到」，AI 构词法一直在"无规则"状态下工作。
已把 `rules/` 放到候选列表首位（commit `11d67c7`）。

> ⚠️ **注意因果**：**正是这个修复让 `load_variant_rules()` 第一次真正执行，才第一次引爆了 P1。**
> 换句话说 P1 一直都埋着，只是以前根本走不到那行 print。
> 这也说明 P1 的报告非常及时 —— 如果它没被发现，会挂着"服务起不来"进下一轮。

#### 🔴 V11.19 实机复验发现（2026-10-16 10:16 · 用户报告）—— 1 条用户可见缺陷（已修）

**P4 · 双语翻译「英文翻译不出中文」**

- 现象（用户原话）：*"好像我们这个双语功能翻译有可能出现了一个问题，好像翻译不出中文，
  英文翻译不出中文"*。即单词详情页的中文翻译栏里出现的是**英文原文**。
- **结论：报告属实，根因在 `/api/translate`（不是前端渲染问题）。**
- **定案证据（真实日志，不是推断）** —— `web_service/logs/app_20261016.log`：
  ```
  10:21:14 | WARNING | AI翻译失败，使用词典兜底: ⚠️ 翻译超时，请稍后重试。
  10:21:14 | DEBUG   | POST /api/translate | 类型:translate | 状态:200 | 耗时:62192.1ms
  10:21:16 | WARNING | AI翻译失败，使用词典兜底: ⚠️ 翻译超时，请稍后重试。
  10:21:16 | DEBUG   | POST /api/translate | 类型:translate | 状态:200 | 耗时:60075.6ms
  ```
  注意这**两条都是「状态:200」** —— 从客户端看完全是成功。
- **两层根因**：
  1. Ollama 空闲 5 分钟卸载模型，冷启动重新加载实测 **45~55s**，而代码里写死 `timeout=60`，
     空闲后第一次翻译几乎必然超时；
  2. AI 失败后静默退回 33 词迷你词典，词典没命中就 `dict.get(text, text)` ——
     **把英文原文当译文返回**，还标成 `source='local_dictionary'`。
     前端取 `data.translation` 渲染到中文栏 → 英文出现在「中文翻译」的位置。
- **✅ 处置（2026-10-16 10:35 · WorkBuddy，V11.19）**：
  - 超时 60s → **180s**，每次请求带 `keep_alive='30m'`（冷启动的 50s 压回 1~5s）；
    两者可用 `ETYMOLOGY_TRANSLATE_TIMEOUT` / `ETYMOLOGY_TRANSLATE_KEEP_ALIVE` 覆盖
  - 迷你词典改为**只做「真命中」兜底**；未命中返回 **503 + `success:false` + `translation:''`**，
    **绝不把原文塞进 translation 字段**
  - 前端失败态显示红字「翻译失败，点击重试」，点一下**只补翻失败的那几条**
  - 回归：新增 `tests/test_translate_contract.py`（**14/14**）、无头 harness 第 12 节（**5 组**）。
    假绿检验：修复前跑契约测试 = **7/14**，失败用例直接把英文原文打了出来。
- **归因**：这不是新引入的回归 —— 前端翻译代码自 V11.3 起没动过，
  是这个缺陷**一直存在、直到有人真的在浏览器里用才暴露**。
  再次印证：**mock 永远不会超时，机验全绿抓不到这条。**

#### ✅ 用户实机验证结论（2026-10-16 11:01）—— **9 项无阻塞问题**

**用户原话**：*「嗯，好了，没问题，我验证看了一下，问题不大，应该从功能上来说就没什么问题，就下一步吧」*

- 结论：T1 的 9 项验收（曲线 / 测验 / 报告 / 词表切换 / txt+GBK 导入 / 同步面板 /
  **词族面板** / `/api/word-family/status` 的 `ranking` / **双语翻译面板**）**全部通过**，
  未出现阻塞级缺陷。
- 用户在验证过程中**确实抓到了一个真 bug**（P4 双语翻译「英文翻译不出中文」，
  已于 V11.19 修复并 push）—— 这正好印证了「机验全绿 ≠ 结果可用」。
- 未逐条留档 F12 报错原文（用户口述结论），如后续发现零星渲染问题，
  归入 **T2 · UI 细节微调**，不重开 T1。

#### 逐项结论（V11.15 复验，机验退出码全 0）

| # | 项 | 本轮机验证据 | 仍需人眼 / F12 |
|---|---|---|---|
| 1 | 学习曲线 | ✅ 官方 harness：`setup()` 通过（246 名）、**两条线不同**、复习点 5 个、间隔 `[1,2,4,7,15,30]`、坐标无 NaN | SVG 是否真画出两条线、图例/文字是否重叠 |
| 2 | 测验 | ✅ WorkBuddy 03:10 已用真实接口名补验：choice 4 选项含正确答案、答对/答错统计正确 | 选项对错高亮、成绩单版面 |
| 3 | 报告 | ✅ `getStudyReport()` 返回 7 字段：`overview, trend, maxReviews, hardWords, distribution, forecast, scope` | 总览/趋势/难词/强度/预测版面是否错位或空白 |
| 4 | 词表 Deck | ✅ 词表隔离已在 harness 中验（建表后 2 词 vs 全部 3 词） | 切表后新词/复习/进度是否实时联动 |
| 5 | txt 导入 | ✅ `parseWordList()` 解析正确；`TextDecoder('gbk')` 解 `C6 BB B9 FB` → `苹果` | 拖拽区、真实 GBK 记事本文件端到端 |
| 6 | 同步面板 | ✅ `tests/test_vocab_sync.py` **16/16**；`/api/vocab/status` → `enabled: true` | **后端未起时是否显示"同步不可用"而非崩** |

其它机验：`/api/stats` → **V11.15** ✓；`/api/word-family/status` → `ready:true`
（192037 stems / 888220 pairs）；12 个 JS 全部 **HTTP 200**；`node --check` **12/12**；首页 12 个 script。

**F12 控制台红色报错：本轮未被捕获（本会话无浏览器工具，无法开 F12）。**

> ⚠️ **执行方能力说明（重要）**：本次执行的 CodeBuddy 会话**没有浏览器工具**（无截图 / 点击 / F12 控制台）。
> 因此与「渲染结果、点击交互」相关的验收只能给出**非视觉证据**，**不能替代人眼**。
> 下列每项都标了「已机验」与「仍需人眼」。T1 不该据此判定为完成。

**【环境】必须先看这一条**

- **5000 端口上跑的是陈旧进程**：接手时 PID 22880 是 **V11.13**（成立于 02:22:34，
  早于 V11.14 提交 `5f60379`）。若照 T1「准备」原样起服务，会误把 V11.13 当成 V11.14 验收。
  已杀掉并重启为 **V11.14**（`/api/stats` → `V11.14`，`/api/vocab/status` → `enabled: true`）。
  → **建议把「先确认 `/api/stats` 的 version」写进 T1 的准备步骤**，否则下一个人还会踩。

**【逐项结论】**

| # | 项 | 已机验（证据） | 仍需人眼 |
|---|---|---|---|
| 1 | 学习曲线 | ✅ `getForgettingCurve()` 实调成功：不复习线 **141 点**、间隔复习线 **126 点**、两条路径**不相同**、复习点标记 **5 个**、间隔 `[1,2,4,7,15,30]`、纵轴 `0/25/50/75/100`、横轴 `0/1/3/7/14/31d`、坐标**无 NaN/Infinity**；`getWordProgressList()` 按预期返回 3 词（33%/0%/100%，掌握标记正确） | SVG 是否真画出两条线、颜色/图例/文字是否重叠 |
| 2 | 测验 | ⚠️ 接口齐全（`startQuiz/currentQuestion/submitAnswer/nextQuestion/quitQuiz/getQuizStats`），模板绑定全部可解析。**但本次未能取到题目** —— 我的探针一开始用错了名字（`currentQuizQuestion`/`answerQuiz`，实际是 `currentQuestion()`/`submitAnswer()`），改用真实名字后**未重跑**，故「能否出题」在我这里**未验证**，不作结论 | 出题、选项对错高亮、成绩单统计 —— **必须人眼** |
| 3 | 报告 | ✅ `getStudyReport()` 实调成功，返回 7 个顶层字段：`overview, trend, maxReviews, hardWords, distribution, forecast, scope`，与 V11.14 文档一致 | 总览/趋势/难词/强度/预测**版面是否错位或空白** |
| 4 | 词表 Deck | ✅ `getDeckList()` 可调用（当前为空数组，符合未建词表）；模板下拉、`activeDeckId`、`changeStage` 等引用全部可解析 | **切表后新词/复习/进度是否跟着变** |
| 5 | txt 导入 | ✅ `parseWordList()` 两组用例解析正确：`apple 苹果\nbanana\t香蕉\n# 注释\ncherry, 樱桃` → 3 词（注释被跳过）；`1. apple /ˈæpl/ 苹果` → 正确切出**音标** `ˈæpl`。GBK 路径可用：`TextDecoder('gbk')` 解 GBK 字节 `C6 BB B9 FB` → **“苹果”**（同一串按 UTF-8 解得到替换符，说明降级判断会触发） | 拖拽区、真实 GBK 记事本文件端到端 |
| 6 | 同步面板 | ✅ 后端回归 `tests/test_vocab_sync.py` **16/16 通过**（含「推空对象不清空设置」）；模板 `syncStatus/syncMessage/syncPanelOpen/syncUser/syncPass/syncLogin/syncRegister/syncNow/syncPull/syncLogout` 全部可解析 | **后端未起时是否显示「同步不可用」而不是崩** |

**【全局检查（本次最有价值的一条）】**

- **模板标识符全量比对 = 0 缺失。**
  实测跑通 `setup()`，导出它真实暴露的 **246 个名字**，再把 `index.html` 里
  所有 Vue 表达式（`{{ }}` + `v-if/v-for/@click/:bind/v-model`）用到的标识符全量抽出做差集，
  结果**全部可解析**（排除 `v-for` 别名、内联 `var`、内联函数形参、浏览器全局后）。
  → 结论：**不存在「模板引用了未暴露名字」这类会整站白屏/点击无效的问题**。
  本次已顺手排除 3 个误报（`n`/`nm`/`o` 是内联表达式局部变量与函数形参，非缺陷）。
- 12 个 JS 文件全部 **HTTP 200**，`index.html` 引入顺序与 AGENTS.md 硬约束 #5 一致
  （constants → utils → api → vocab → speech → ai → morphology → graph → vocab-sync → quiz → report → app）。

**【未做的（诚实声明）】**

- 未做任何**浏览器实机**验证（无该能力），因此第 2 项无结论，第 1/3/4/5/6 项的**视觉与交互**部分未覆盖。
- 未验证**后端关闭时前端降级**（第 6 项后半）。
- 未跑 F12 控制台，**运行期红色报错未被检查**（这恰恰是 T1 清单里最强调的一项）。
- **未改任何代码**（本次为只读验证）。

---

### T2 · 图谱边缘样式（Cytoscape 告警 + 静默降级）—— ✅ **已完成（V11.31）**

- **归属**：**WorkBuddy**（2026-10-17 00:1x 先定「交 VS Code + CodeBuddy」，同一晚 01:0x 用户改口「后面就改回 workbuddy 完成」）
- **状态**：**已完成**。原「阻塞中 —— 依赖 T1 的结论」**已解除**：T1 已于 2026-10-16 11:01 经用户实机通过。
  根因与影响面已由 WorkBuddy 在 **2026-10-17 00:1x 用真实浏览器量清**（见下），**本卡不需要再"先验证"**。
- **约束**：一次只改 1～2 个文件，改完立刻在浏览器看效果再继续。

#### 这张卡之前为什么是空的

原卡只有「归属 / 状态 / 约束」三行。它是本文件 2026-10-16 上午那句
「如后续发现零星渲染问题，归入 **T2 · UI 细节微调**」的**收容筐**，而它原本要消费的那批
T1「仍需人眼」项，已被 **2026-10-16 13:55–16:45 的真实浏览器全量验收**走完。
2026-10-17 00:1x 用户拍板：**用「图谱的两条控制台告警」给 T2 定题**。

#### 🔴 实测结论（真实浏览器 + cytoscape 3.28.1 源码双证）

**不是「两条告警」，是每次建图 5 条**：

| # | 控制台原文 | 性质 |
|---|---|---|
| 1–2 | `` The style property `tooltip: function (ele) {...}` is invalid `` ×2（node / edge 各一） | `tooltip` **不是** cytoscape 样式属性 |
| 3 | `` The style property `cursor: pointer` is invalid `` | **原记录漏掉的第三条** |
| 4 | `` The selector `node:hover`is invalid `` | cytoscape **没有** `:hover` 伪类 |
| 5 | `` The selector `edge:hover`is invalid `` | 同上 |

**硬证据**：`tooltip` 在整个 cytoscape **3.28.1 bundle 里出现 0 次**；支持的伪类表是
`:selected/:unselected/:selectable/:unselectable/:locked/:unlocked/:visible/:hidden/:transparent/`
`:grabbed/:free/:removed/:inside/:grabbable/:ungrabbable/:animated/:unanimated/:parent/:childless/`
`:child/:orphan/:nonorphan/:compound/:loop/:simple/:active/:inactive/:backgrounding` —— **没有 `hover`**。

⚠️ **真正的问题是「静默降级」，比告警严重得多**：cytoscape 遇到非法选择器**不是忽略它**，
而是**把它砍成只剩类型部分** —— `node:hover` 等同 `node`、`edge:hover` 等同 `edge`，
于是这两块**命中所有节点 / 所有边**。

**判定方法（可复现，不用浏览器）**：`cy.$('#a').is('node:hover') === true`
—— `is()` 与样式引擎调用的是**同一个** `selector.matches()`。

于是 `edge:hover{width:3, opacity:1}` 排在 `edge{1.2, 0.35}` / `edge.highlighted` / `edge.dimmed-edge`
**之后**，把它们全盖掉。真实浏览器实测三态（`numericStyle`）：

| 边状态 | 现状（含 `:hover` 两块） | 删掉两块后（＝本意） |
|---|---|---|
| 默认 | width **3** / opacity **1** | width 1.2 / opacity 0.35 |
| `.highlighted` | width 3 / opacity 1 | width 2.5 / opacity 1 |
| `.dimmed-edge` | width 3 / opacity **1** | width 1.2 / opacity **0.1** |

**→ 两个既有设计从 V11.7 起从未生效**：①「边默认淡化，减少视觉干扰」；
② **「点节点 → 其他边淡化」的边聚焦模式完全失效**（该 0.1，实际一直是 1）。**导出 PNG 同样受影响。**
节点侧无视觉影响（`node:hover` 的值恰好与默认相同），`cursor: pointer` 也没生效。

#### 修法（已实测可行）

1. **删掉两处 `tooltip` 属性**（`graph-module.js` 的节点块与边块各一处）—— 现在是纯死配置。
2. **`node:hover` / `edge:hover` 两块删掉**，换成 class 规则 `node.hovering` / `edge.hovering`，
   并注册事件切 class：`cy.on('mouseover'|'mouseout', 'node'|'edge', …)` → `addClass` / `removeClass('hovering')`。
   —— 实测可行：加 class 后 `border-width` 0 → 4。
3. **tooltip 要真做就自己实现**：无依赖的 HTML `div` + `e.renderedPosition()` 定位
   （`pan` / `zoom` 时记得隐藏）。**不必引 `cytoscape-popper`**（要多挂 2 个 CDN，收益不划算）。
4. **`cursor` 走容器 CSS**（cytoscape 无 `cursor` 样式属性），事件里改 `container.style.cursor`。

#### 验收清单

- [x] 加载图谱后 **样式类告警 0 条**（现状 **5 条**）。⚠️ **做不到「零告警」**：还会剩 **1 条** cytoscape 对自定义 `wheelSensitivity` 的提示 —— 那是我们**主动设的值**、不是 bug，要清掉就得把缩放手感改回默认（UX 取舍，本轮不做）。硬指标按「样式类 0 条」算。
- [x] 边默认是 **width 1.2 / opacity 0.35**（现状 3 / 1）—— 肉眼确认「淡」了。
- [x] **点节点 → 其他边真的淡化**（`.dimmed-edge` 的 opacity 0.1 生效）；相邻边高亮 width 2.5。
- [x] hover 到节点 / 边有反馈（class 生效）；tooltip 能显示且 pan / zoom 后不残留。
- [x] 导出 PNG 与屏幕上一致（PNG 由 `cy.png()` 用**同一份样式表**渲染，边样式随修复一起生效；**未做人眼比对** —— 按用户 2026-10-16 17:09 规则）。
- [x] 改动**不超过 2 个文件**。

#### 完成标准

上面 6 项全过 + commit（**推不推等用户确认**）+ 在本文件「5 交接日志」补一行。
**建议同时补一条机验守卫**（属性名 + 伪类白名单），否则下次谁再写个 `:hover` 还是没人知道。

#### ⚠️ 给实现者的一句提醒

**修完观感会明显变化**：边会从「又粗又不透明」变成「又细又淡」，而且点节点后其他边**开始真的淡化**。
这是**本意**（代码注释里一直这么写），但和一直以来看到的样子不同 —— **先跟用户说一声，别被当成改坏了。**


---

### T3 · 词族学习路径（新模块）

- **归属**：后端 WorkBuddy（已完）→ 前端待领
- **状态**：**后端已完成并验证**，前端 UI 未做（见 T6）
- **目标**：利用已有的词源图谱，做「词根 → 同族词」的批量学习路径。
  例如学会 `port`（拿、运）后，一次带走 portable / import / export / transport / report。

#### 后端已完成（2026-10-16 03:50 · WorkBuddy）

- 新增 `web_service/word_family.py`（Blueprint `/api/word-family`），版本 → **V11.15**
- **核心难点与解法**：词源数据里同根关系指向的是拉丁语中间形态
  （`portō` / `portāre` / `portātor` / `portābilis`），直接按字符串反查**查不出词族**——
  用 `port` 反查只能得到 airport / carport（"港口"族），**抓不到 import / export / report**。
  解法：剥拉丁语屈折后缀做**词干归一**，让这些形态全部收敛到 `port`。
- **两条决定成败的过滤器**（缺一条结果就没法用）：
  1. 共享词干必须是**成员词**的字面子串 → 干掉 ford / firth / fjord / malta / part / posho
     （它们只共享更上层的 PIE 词源，与"搬运"无关）
  2. 共享词干还必须是**查询词自身**的字串 → 干掉 dictionary 带出的 aria / arian / aries
  3. 另加专有名词过滤（pos_list 含 `name`）
- **架构**：独立小库 `data/word_family.db`（不动 4GB 主库），离线建索引约 100 秒一次，查询毫秒级。
  原因：主库缺 `(target, relation_type)` 复合索引，按 target 反查要 2.9 秒全表扫。
- **实测**（19.2 万词干 / 88.8 万对）：
  | 查询 | 词根 | 同族词（节选） |
  |---|---|---|
  | portable | port, abl | transportable / import / report / deport / porter / portal / portly / sport |
  | spectator | spec, spect | spectate / aspect / suspect / species / specimen / spectrum / speculate |
  | dictionary | dic, dict | dictator / dictatorial / malediction / dictatorship / predict / addict |
- 建索引：`python web_service/word_family.py --build`（**必须先跑一次**，否则接口返回 503 并给出提示）
- 回归：`tests/test_word_family.py` **28/28 通过**（纯函数与过滤器，秒级，不重建索引）
- **已知局限**（诚实声明）：`spectator` 仍会带出 speccy / acespec 这类新造词；
  `dictionary` 带出 dicer / dicey（共享 `dic`）。UI 侧已有 `score`（共享词干数）可用于排序提示。
- **前端接线后新测到的数据质量问题**（2026-10-16 09:45，详见 T6 卡的「数据质量」小节）：
  同形异义（`port` 混进 aport / porta / porty / oporto）、屈折变位表（`actest` / `acteth`）、
  专有名词漏网（`oporto` 的 `pos_list` 没有 `name`）。
- ✅ **2026-10-16 10:20 处置（V11.18）**：上面三条里**前两条的可见症状已解除** ——
  根因不是数据脏，而是**排序把冷僻词排到了前面**（`aport` 词频 0，却因"词短"排在 import 前面）。
  改用语料词频排序后，它们自然沉底；`newport` / `portland` 这类地名改用「只统计小写形式」挡住。
  ~~**仍留 T3 的**：`export` / `support` 在索引里没有 `port` 词干（数据缺口，不是排序问题）。~~ **（V11.30 已修，见下）**
  详见 `VERSION_HISTORY.md` 的 V11.18 段。
- ✅ **2026-10-16 23:1x 处置（V11.30）—— T3 数据层缺口已补**：`export` / `support` 查不到 `port`
  族，当初记成「**数据缺口**」，实测是「**归一化缺口**」—— 词源链给的是带前缀的拉丁形态
  （`exportare` / `supportō`），根本没有裸词根，所以 `stem_of()` 无从收敛。
  新增**拉丁前缀归一**：17 条定表前缀 + 三条判据（① 剥的前缀必须是数据承认的构词前缀；
  ② **对齐**：词根必须恰好从被剥前缀的下一个字符开始；③ 词根自身不许是前缀形式）。
  **不新造词根**，落点必须已是合法词根（规模 ≥ 20 且 ≤ `MAX_ROOT_FAMILY`、不在 `AFFIX_STEMS`）。
  索引重建后 **888,220 → 893,365 对**（净增 5,145 / 影响 5,113 词 / 1,116 个词根），
  `port` 族 **191 → 235**。⚠️ 第一版用「纯字符串剥离」量出 **43,619 对 / 36,689 词（9.20%）**被牵走、
  凭空多出词根 `mun`（+768）、把 `counter*` 全吸走的 `unter`（+754）、`tomy`（+321）—— **已否决并留作反例**
  （`tests/measure_family_prefix_gap.py --mode strip` 可复现）。详见 `VERSION_HISTORY.md` 的 V11.30 段。

---

### T6 · 词族前端 UI（family-module.js）— ✅ **已完成（V11.17 前端 + V11.18 后端排序修复）**，仅剩浏览器实机看一眼

- **归属**：WorkBuddy（2026-10-16 09:24–09:50 领 V11.17 前端；10:00–10:20 补 V11.18 排序修复）
- **状态**：**完成**（浏览器实机部分并入 T1 验收项 7）
- **实际涉及文件**：新建 `frontend/vue_latest/js/family-module.js`（252 行）；
  `index.html` 追加 `<script>`（放在 `report-module.js` 之后、`app.js` 之前）
  + 单词详情页「构词法分析」下方一个面板；`css/style.css` 追加 V11.17 块（271 行）；
  `tests/verify_frontend_headless.js` 加第 11 节；`app.js` 只动了三处（声明 ref / 合并 ctx / 展开 return）
- **界面位置的决定**：原卡片写的是"一个子页"，实际做成**单词详情页内的一个面板**（构词法分析的兄弟）。
  理由：词族的价值在于"正在看这个词，顺手把它的一族都拿下"，单独开标签页会把上下文割断。
- **后端接口**（⚠️ **此处已按代码订正** —— 原卡片写错了）：
  ```
  GET /api/word-family/status          -> 200 {ok:true, ready:bool, db, stems?, pairs?,
                                               freq_words?, ranking?}   ← V11.18 起
  GET /api/word-family/<word>?limit=20 -> 200 {ok:true, data:{word, roots:[...],
                                                 members:[{word,phonetic,meaning,shared,score,
                                                           freq,senses}]}}   ← V11.18 加 freq/senses
  索引未建时                            -> 503 {ok:false, error, hint}
  GET /api/word-family/<word>/roots    -> 200 {ok:true, word, roots:[...]}
  ```
  > 原卡片写成扁平的 `{word, roots, members}`，实际**外层有 `{ok, data}` 包装**；
  > 未建索引是 **503**（不是 200）。按 `ARCHITECTURE.md` §6「以代码为准并立刻改文档」订正。
  > V11.18 加的两个字段是纯增字段，`family-module.js` 不引用它们，前端无需改动。
- **⚠️ V11.18 的关键修正（排序）**：V11.17 交付后**肉眼一看就发现排序是坏的** ——
  `port` 前几名是 `aport / porta / porth / porty`，而 `transport` 在第 122 名、`portable` 第 67 名，
  全被 `limit=20` 截掉。原因：所有候选只共享一个词干（`score` 恒为 1），排序退化成「词短优先」。
  修法是引入 `data/sources/brown.zip`（**仓库里下载了却从未被引用过**）的词频，并按
  **词频 → 义项数 → 共享词干数 → 词长** 排序；另修了「先截断后滤专有名词」的顺序错误
  （它导致 `limit=20` 只返回 17 条）。同时加了**黏着词根退路**，`spect` 这类词根现在能查了。
- **验收结果**：
  | 项 | 结果 |
  |---|---|
  | 1 查同族词 + 点词跳转 | ✅ 无头 11.1 / 11.5：点 `transport` 真的发出 `/api/word/transport` |
  | 2 一键加入当前词表 | ✅ 无头 11.2：3 个词带音标释义与 `deckId` 落进 `vocabWords` |
  | 3 未建索引优雅降级 | ✅ 无头 11.3：**只发 1 个请求**（用请求计数钉住），给出补救命令，`loading` 复位 |
  | 4 浏览器实机 | ⏳ 并入 T1 验收项 7 |
- **附带做的**：`resetWordFamily()` 挂在换词链路上（`handleSearch → resetDetailTranslation`），
  避免上一个词的词族留在界面上；同族词超过 20 个时可「显示更多」（服务端上限 100）。

#### ⚠️ 数据质量：真库抽查的结果（**V11.18 已修大半，剩下的写下来免得下一班误以为坏了**）

2026-10-16 09:45 起真服务抽查了 4 个词（`word_family.py --query`）。

**V11.18 修好之后的现状**（这一段是**当前事实**，上面那批抱怨已作废）：

| 词 | 结果 | 评价 |
|---|---|---|
| `port` | report / portion / sports / transportation / proportion / sport / transport / import / portable / airport / porter / passport | ✅ **修好了**。旧版前几名是 aport/porta/porty，现已沉底 |
| `dictionary` | indicate / dictatorship / predict / diction / dictum / dictator / dictate / vindication | ✅ **正是想要的学习路径** |
| `act` | action / actual / acting / actor / enact / counteract / interact | ✅ 好 |
| `spect` | respect / prospect / spectacle / inspect / spectator / retrospect | ✅ **已修**（V11.18 加了黏着词根退路，之前返回 0 个） |

**仍然存在的（属 T3 数据层，别当成排序 bug）**：

| 现象 | 根因 | 归谁 |
|---|---|---|
| ~~`export` / `support` 查不到~~ **（V11.30 已修）** | 根因不是"数据缺口"而是**归一化缺口**：词源链只给 `exportare` / `supportō`，没有裸词根。V11.30 拉丁前缀归一后两词均归入 `port` 族 | ~~T3 数据层~~ → V11.30 收口 |
| `expect` 查不到 | **子串过滤器的既定取舍**：`expect` 字面不含 `spect`（e-**x**pect） | 设计取舍，见代码注释 |
| 尾巴上仍有 `disport` / `spectatrix` 等冷僻词 | 词频为 0 就排最后，但 limit 拉到 100 时仍会出现 | 可接受 |

**四类噪音（根因都在数据/词干归一，不在前端）**：

1. **同形异义**：`port` 的"搬运"义与"港口/左舷"义都是 `port`，两道子串过滤器分不开。
   这是当前算法的天花板，要解决需要引入义项级别的消歧（成本高）。
2. **屈折变位表混入**：`actest` / `acteth`（古英语第二/三人称单数）。
   来自 `words` 表里的屈折条目，对学习者无价值。
3. **新造/衍生词**：`dictionaryese` / `antidictionary`。
4. **专有名词漏网**：`oporto` 的释义明写"port city in northwest Portugal"，
   但它的 `pos_list` 里没有 `name`，所以过了 `_is_proper_noun` 过滤。

**为什么这一轮不改**：改这里等于改 `word_family.py` 的检索与过滤策略（T3 的地盘），
属于另一件事。按 `AGENTS.md` §4「一次只做一件事」，本轮只做前端接线，
把观察结果留给 T3 —— **但也别默默把噪音当正常**。
**好消息**：`score`（共享词干数）已经在返回里，未来按"共享词干要求 ≥2 个"过滤是个低成本改进方向。

### T4 · 盘点 V10 丢失的 126 个函数 — ✅ **已完成（2026-10-16 11:10）**

- **归属**：WorkBuddy（纯分析，不改代码）
- **状态**：✅ **已完成**。产出 **`docs/V10_LOST_FUNCTIONS.md`**（全文 126 项逐条对照 + 现代对应物）
- **结论摘要**：
  - **126 这个数字准确**（严格口径：`function` 声明 + `var/const = function`；归档 7 文件共 145 个函数，
    127 个无同名实现，去重 `jumpToWord` 后 = 126）
  - **103 项已被新实现覆盖**（改名 / 重写 / 被响应式模板取代）—— **不需要补，也不该照旧代码搬**
  - **23 项是真·能力缺失**：**7 项建议补**（①图谱导出 PNG/JSON；⑤AI 学习建议 / 记忆提示 / 错词分析）、
    **9 项待用户拍板**（②移动端响应式 6 项；④每日学习计划页 3 项）、**7 项建议不补**（③面包屑；⑥性能自动降级；⑦面板拖拽 5 个）
  - ✅ 反向核验：当前前端函数总数 **185**，比归档版**多 40 个** —— 这不是净丢失，而是少数能力在换架构时整块漏掉
- **下一步**：清单第 6 节给了 4 条建议（按成本/价值排序）。
  - ✅ **①图谱导出 PNG/JSON — 已完成（V11.20）**
  - ✅ **⑤AI 学习建议 / 记忆提示 / 错词分析 — 已完成（V11.21）**
  - ✅ **④每日学习计划页 — 已完成（V11.22）**。用户 2026-10-16 12:26 拍板：**补，并入单词本**（作为子标签「📅 每日计划」，不独立成页）
  - ⏸ **②移动端响应式（6 项）—— 已搁置（用户 2026-10-17 05:3x 决定）**。
    用户原话：「**暂时不开发这个功能，功能完善后再考虑这个问题**」。此前在 10-16 12:26 的选项里也没选它。
    **这不是缺陷，是「环境决定」**（只在桌面用就不补）—— 桌面端功能不受影响。
    **完整清单不在此处复制**，权威版本在 `docs/V10_LOST_FUNCTIONS.md` 第 4 节「待你拍板」表（免得两份清单各自漂移）。
    6 项 = 归档 `archive/static_old/js/layout-utils.js` 里的：
    `isMobile`（`innerWidth ≤ 640` 判定手机）/ `isTablet`（641–1024 判定平板）/
    `toggleSidebar`（移动端抽屉侧栏开合）/ `closeSidebar`（收起抽屉）/
    `getResponsiveGraphConfig`（按 480 / 768 / 1024 三档阈值给图谱的四套参数：字号、节点宽高、节点上限、动画时长、缩放）/
    `initResponsive`（移动端点搜索后 300ms 自动收抽屉 + `resize` 去抖、回到桌面宽度时收抽屉）。
    **现状差距（2026-10-17 实测）**：归档 `archive/static_old/css/responsive.css` 是 **300 行 / 4 条媒体查询**
    （`max-width:1024` 平板、`max-height:580px + orientation:landscape` 横屏矮屏、`max-width:640` 手机、`max-width:480` 小屏）
    \+ 移动抽屉侧栏；现版前端**只剩 1 条**（`frontend/vue_latest/css/style.css:2331` 的 `@media (max-width:900px)`，只把 `main-container` 改成竖排）。
    **复活条件**：用户明确「要在手机 / 平板上用」。届时**先读 `docs/V10_LOST_FUNCTIONS.md` 第 5 节**
    —— 归档那套是 `document.getElementById().innerHTML`，与 Vue 响应式冲突，**不要照抄**。
  - **T4 建议补的 7 项至此全部收尾**
- **背景**：`archive/static_old/js/`（已归档，原 frontend/static_old）有 126 个函数在 Vue 版里没有对应实现，
  集中在 quiz-*（刷题）、report-advice（学习报告/记忆强度/遗忘预测）、wordbook 进阶三簇，
  对应 main 分支历史提交 `abe8978`「V10.58.0 记忆曲线进阶完整版」。
  V11.12～V11.14 已经把其中一部分用新方式重做了（SM-2、测验、报告）。
- **产出**：一份清单，标明「已用新方式覆盖 / 值得补 / 不值得补」。

---

### T5 · 词表导入导出（Anki / CSV）— ✅ **已完成（V11.25）**

- **归属**：WorkBuddy（2026-10-16 17:45–18:10）
- **状态**：**完成**。真实浏览器人眼部分未做（用户已明确「人眼检查我自己在浏览器上看」）。
- **目标**：能导出 Anki 可导入的格式，也能从 Anki 导出文件导入。
- **实际做法**：
  - **导出**：单词本头部新增「📤 Anki」「📤 CSV」，导出**当前范围**（选中的词表；没选就是全部单词）。
    `.txt` = Tab 分隔 + Anki 文件头（`#separator:Tab` / `#html:false` / `#columns` / `#deck` / `#tags`）；
    `.csv` = 逗号分隔 + **UTF-8 BOM**（Excel 不乱码）+ 同样的文件头（Anki 也能吃）。
    **两列**（单词 / 释义，音标并进释义开头）—— 因为 Anki 的 Basic 模板只有两个字段，
    给三列第 3 列会被丢掉（Anki 文档：多余内容不会被导入）。
  - **导入**：**没有新增界面**，直接升级了原来的「批量导入」解析器，所以 Anki 导出的
    「Notes in Plain Text」现在可以直接拖进去。认文件头、`#tags column` / `#notetype column` /
    `#deck column`、引号字段、`#html:true` 的标签与实体。
- **涉及文件**：新建 `frontend/vue_latest/js/anki-module.js`（`createAnkiModule`）；
  `vocab-module-v2.js`（`parseWordList` 改为委托 `ctx.parseVocabText`、导出 `wordsInActiveDeck`）；
  `utils.js`（新增 `sanitizeFileName` / `triggerDownload` / `downloadTextFile`）；
  `graph-module.js`（导出改用上面的共享实现）；`app.js` / `index.html` / `css/style.css`；
  `tests/verify_frontend_headless.js` 新增**第 17 节**（17.1～17.10）
- **⚠️ 关键不变量**：**导出 → 再导回 → 词 / 音标 / 释义逐字一致**（17.9）。
  它同时钉住「导出转义」与「导入还原」两侧 —— 只测一边必漏掉不对称，
  假绿检验 D / F 演示了两种不对称各自的真实后果（全角逗号被当分隔符、引号被 Anki 吃掉）
- **遗留**：未做人眼实机确认（按用户 16:55 定的规矩）；导出不含复习进度（Anki 有自己的排程，
  硬塞过去只会互相打架）

---

### T7 · 例句挖空填空（第三种题型）— ✅ **已完成（V11.27）**

- **归属**：WorkBuddy（2026-10-16 19:4x–20:3x）
- **状态**：**完成**。真实浏览器人眼部分未做（用户已明确「人眼检查我自己在浏览器上看」）。
- **来由**：编号任务全部收尾后，用户说「我们进行下一步吧」，把选哪一件留给实现方。
  两个二阶候选是「例句挖空填空」与「词族学习路径进阶」；选前者的理由是**数据早就在库里**——
  主库 `words.examples` 有 32.7 万条（占 238 万词条的 13.7%），后端与前端从 V11.3 起就取得到它，
  缺的只是「怎么把它变成一道能做的题」。
- **目标**：给一句真实英语句子、把目标词挖掉让人填回来 ——
  补上前两个题型（choice 英→中、spell 中→英）都测不到的「词在句子里」。
- **实际做法**：
  - **先切句再筛**：原始 `examples` 常常是一整段多句，直接按长度筛会砍掉一大半。
    实测（`node tests/measure_cloze_coverage.js`，固定窗口各 1516 词）：
    常用词样本 **65.2% → 69.8%**，全库窗口 **24.4% → 28.3%**。
  - **过滤只收"能当题"的句子**：不含该词的 / 古体排印（`impoſſible`）/ 编者省略（`[…]`）/
    方括号补字（`[They]`）/ 诗句换行（` / `）/ 引号被截断 / 露骨内容。
    **后四条是机验全绿之后、读真实产物才发现的**（代价 0.5pp，可复现）。
  - **确定性择优**：出现次数少 → 长度最接近 80 → 原序。不确定的输出没法写断言。
  - **零题不算"答完了"**：`quizFinished` 不许置真，并把「库里没可用句」与「查询失败」**分开报**。
  - **Anki 挖空卡导出**：`#notetype:Cloze` + **单列** `{{c1::word}}`；空时**两层守卫**都不出文件。
  - **挖空卡不许被当词表导回**：解析器与导入入口各拦一道。
- **涉及文件**：新建 `frontend/vue_latest/js/cloze-module.js`（`createClozeModule`）；
  `quiz-module.js`（第三题型 `cloze` + `startClozeQuiz`）；`anki-module.js`
  （`buildAnkiClozeTsv` / `clozeRejectReason` / `ankiFileName`）；`vocab-module-v2.js`（`parseVocabDoc`）；
  `app.js`（ref 与模块创建、导入入口拦截）；`index.html` / `css/style.css`；
  新增 `tests/_falsify_v1127.py`（8 项）、`tests/measure_cloze_coverage.js`；
  `tests/_falsify_v1126.py` 抽出共享驱动；`tests/verify_frontend_headless.js` 新增**第 19 节**（19.1～19.11）
- **⚠️ 关键不变量**：① 同一份输入必须挑出同一句话（确定性）；② 零题时 `quizFinished` 必须为 false；
  ③ 挖空卡导入必须被拦；④ **两层**空导出守卫都成立
- **遗留**：未做人眼实机确认（按用户 16:55 / 17:09 定的规矩）；
  例句只覆盖 13.7% 的词条，且常用词里还有 18.6% **根本没有例句**（数据缺口，不是 bug）

---

### T8 · 词族学习路径进阶（词根 / 词缀判定）— ✅ **已完成（V11.28）**

- **归属**：WorkBuddy（2026-10-16 21:4x–22:2x）
- **状态**：**完成并已推送**（2026-10-16 22:3x 用户令「继续把它推到仓库里吧」，`03a949d..8795680`）。真实浏览器人眼部分未做（用户 17:09 规则）。
- **来由**：V11.27 做完后，两个二阶候选只剩这一件。用户 22:2x 说「继续」。
  **先量了一遍产出，发现这不是「加功能」而是「修缺陷」** —— 于是按修缺陷的规矩走
  （定位根因 → 量化影响面 → 定判据 → 加反向约束 → 假绿检验）。
- **目标**：让「词族」给出的同族词真的是同源的，而不是「碰巧同一个后缀」。
- **症状**（实测）：`stem_of()` 把派生词缀也归一成词干，于是它们冒充词根：
  `happiness` → 词根 `happ` + **`ness`**（10,848 词）→ 同族词成了
  `business / darkness / weakness / witness…`，真正该学的 `happy` 被挤出第一页；
  `portable`（`abl` 4,208 词）→ `available / able / considerable`；`careless` → `unless / nevertheless`。
  **40 个词样本里 11 个（28%）词族是错的。**
- **两条判据（量出来的，不是拍的）**：
  1. **规模上限 `MAX_ROOT_FAMILY = 1400`** —— 82 个真词根样本最大 `pseud`=1,292，
     词缀/重构形最小 `bil`=1,451，`[1292, 1451]` 是空档；还顺手兜住没法枚举的
     PGmc/PIE 重构形（`yet` 6,217 / `idd` 3,081…）。
  2. **词缀表 `AFFIX_STEMS`（14 条）只补 674–1394 段** —— 这一段词缀与真词根**规模分不开**
     （`hood` 674 是后缀，`phot` 1,181 / `form` 665 都是真词根），只能逐个列。
- **⚠️ 差点犯的错**：项目里本就有 `rules/morpheme_variant_rules.json`，第一反应是直接当停用表用。
  **一量才知道不行** —— 它是**前缀**变体表，而 `sum`(91) / `por`(103) / `com`(68) / `con`(86)
  这些前缀词干**恰恰是合法具体词根**（assume / pore / come / cone 各一族），一刀切会毁掉真词族。
  已加**反向断言**钉住。
- **降级不静默**：整族只剩词缀时返回 `family_kind='affix'` + 界面黄色提示「共享的是词缀、未必同源」；
  `roots_ignored` 带出被排除的词根、规模与理由。
- **涉及文件**：`web_service/word_family.py`（`MAX_ROOT_FAMILY` / `AFFIX_STEMS` / `_stem_sizes()` /
  `classify_roots()` / `get_family()` 判定分支 / CLI）；`frontend/vue_latest/js/family-module.js`
  （接 `family_kind` / `roots_ignored`）；`index.html` + `css/style.css`（排除提示 + 降级提示）；
  `app.js`（新增 ref `familyKind` / `familyIgnored`）；新增 `tests/measure_family_quality.py`、
  `tests/_falsify_v1128.py`；`tests/test_word_family.py`（第 11 节）；`tests/verify_frontend_headless.js`（11.7）
- **⚠️ 关键不变量**：① 真词根不许被误判为词缀（反向约束）；② 有干净词根就只用干净词根；
  ③ 整族只剩词缀时**照常给结果**但必须标 `affix` + 报 `roots_ignored`；④ 换词必须清空上一轮的判定状态
- **遗留**（如实记，本版没修）：`_ENDINGS` 过度剥离（`care` → `car` → `careless` 混进 `card`）；
  3 字母黏着词根（`sum`）因 `_MIN_STEM=4` 查不出（**实测改前也是空，非本版引入**）

---

### T9 · 架构评审的可采取项（V11.29）— ✅ **已完成**

- **归属**：WorkBuddy（2026-10-16 22:4x–23:0x）
- **状态**：**完成**（已于 2026-10-16 23:0x 推送到远端）。真实浏览器人眼部分未做（用户 17:09 规则，且本版界面零变化）。
- **来由**：用户转来一份**外部架构评审**（6 条意见），要求「评价一下，哪些是可以采取的」。
  做法是**先把每条都量一遍**（新写 `tests/measure_ctx_surface.py`），再决定采不采 ——
  结果 4 处数字与评审不符/更精确，一条评为无需动作，一条评为收益最低不采纳，
  **另有两条评审没提、但量出来的真问题**。
- **量出来的事实**（都可一条命令复现）
  - `app.js` **2,017 行 / 91,763 B**（评审说 1,958 = V11.28 前的旧数）；
    ctx 暴露 **352 名 / 124 项**（评审说 323/102，更旧口径）。
  - **耦合的真实形状**：读 app.js 核心 ref **149 个点 / 13 个模块**，模块↔模块**只有 42 个点 / 8 个模块**
    → `ctx` 是**共享状态中心**，不是网状依赖。评审「方向对、药方不对」：该写清单，不是搬 ref。
  - 评审漏看的第二大文件：`graph-module.js` **1,453 行**（除 app.js 外唯一上千行）。
  - 主库命令**只在 V10 期文档里**且目录名已过时（`morpheme/` → `data_processing/`）；
    `data/sources/kaikki.org-dictionary-English.jsonl` 是 **0 字节残留**，真正的 kaikki 在
    `data/sources/wiktionary/`（3.3 GB）—— 照名字猜位置必踩。
- **做了（P0 / P1）**
  1. **加载顺序单一来源**：无头回归改为解析 `index.html`，并查 `js/` 下的**孤儿文件**与「最后一个是 `app.js`」。
  2. **ctx 契约检查**（回归第 7 项）：`tests/check_ctx_contract.py` + 快照 `tests/ctx_peer_contract.json`，
     钉住 42 个模块↔模块依赖点 + 要求「悬空读」为空；分析逻辑与 measure 脚本**共用一份实现**。
  3. **关键接口 124 → 128 项**：补 `switchTab` / `getDailyQuota` / `saveVocab` / `currentScopeName`。
  4. **`ai-module.js` 局部 `ctx` → `actx`**：V11.7 只修了同函数里的参数，漏了局部变量。
  5. **README §5.3「主库怎么来」** + §1.3 指针。
- **没做（并说明理由）**
  - **不搬 ref**（把 121 个 ref 从 app.js 挪进各模块）：无类型 + 无构建下的白屏风险，收益只是「更好看」。
  - **不上构建**（ES Module / 打包器）：会换掉「改完刷新即可」这个最大效率来源；静态分析需求用契约检查补。
  - **README 历史注意事项保留原地**：它们是挂在对应条目旁的提醒，挪去 AGENTS 反而要跨文件跳。
  - **SQLite 单文件**：评审自己也认为「没堵死路」，无需动作。
- **验证**：无头 **19 节** exit 0（352 名 / **128 项**，顺序来自 index.html、无孤儿）；
  ctx 契约 exit 0；翻译 14/14、词族 79/79、同步 16/16、编码 6/6、启动冒烟通过；
  17 个 JS `node --check`；假绿检验 V11.26 6/6 + V11.27 8/8 + V11.28 7/7；
  **本版新增 3 项假绿检验全 HIT 且逐字还原**（见交接日志）。
- **本版不是产品功能迭代**：唯一前端改动是纯改名，**界面行为零变化**；
  `APP_VERSION` → V11.29，**`API_VERSION` 保持 V11.28**（后端未动）。

---


## 3. 已完成

| 版本 | 内容 | 验证方式 |
|---|---|---|
| V11.9 | txt 词表导入 + GBK 自动识别 | 12 种格式解析用例 |
| V11.10 | 词表（Deck）多学习计划 | node 冒烟 |
| V11.11 | 单词本后端持久化（vocab_sync） | Flask test_client 8 项 |
| V11.12 | SM-2 自适应间隔替换固定间隔 | node 冒烟（1→6→16→45→131→365） |
| V11.13 | 主动回忆测验（选择 / 拼写） | node 冒烟 |
| V11.14 | 学习报告（趋势/难词/强度/预测） | node 冒烟 |
| V11.14 修订 | `/api/vocab/sync` settings 改为合并语义 | `tests/test_vocab_sync.py` |
| V11.15 | 词族学习路径**后端**（`word_family.py` + 独立索引库） | `tests/test_word_family.py` 28 项；索引 19.2 万词干 / 88.8 万对 |
| V11.15 修订 | 构词法规则路径漏了 `rules/` → 78 条形态规则**从来没被加载过** | 启动日志由「分类槽规则: 未找到」变为「已加载」 |
| V11.16 | 修复 P1「服务启动即崩」+ 输出编码安全化（`console_io.py`） | `tests/test_console_safety.py` 6 项、`tests/smoke_service_startup.py` 通过 |
| **V11.17** | **词族学习路径前端**（`family-module.js` + 详情页面板 + 样式） | `tests/verify_frontend_headless.js` 第 11 节（11.1～11.6）；暴露名字 246 → **266**，exit 0 |
| **V11.18** | **词族排序修复**（Brown 语料词频）+ 修复「先截断后滤专有名词」+ 黏着词根退路 | `tests/test_word_family.py` 28 → **49** 项；退回旧排序键时其中 4 项立即失败（已验证非假绿） |
| **V11.19** | **修「英文翻译不出中文」**：AI 失败不再把原文冒充译文（503 + `success:false`）+ `keep_alive` 消除冷启动 50s 卡顿 + 前端失败态与一键重试 | 新增 `tests/test_translate_contract.py` **14/14**；修复前同一测试 **7/14**（失败用例直接打出英文原文）；无头 harness 新增第 12 节 |
| **V11.20** | **图谱导出 PNG / JSON**（T4 盘点 ①）：工具栏加「⬇ 图片」「⬇ 数据」+ 结果提示条；空图/未初始化不产出空文件 | 无头 harness 新增**第 13 节**（13 条断言）；**假绿检验 3 次**（撤 guard / 撤文件名清洗 / 丢 relation 字段，均立即 FAIL） |
| **V11.21** | **AI 学习建议 / 记忆提示 / 错词分析**（T4 盘点 ⑤，新增 `ai-advice-module.js`）：报告页「🤖 AI 诊断与建议」+ 三个单词列表的「💡 记忆」；AI 未启用 / 单词本为空 / 无错词 / 后端非 2xx / 断网一律**不渲染内容**，只说明原因 | 无头 harness 新增**第 14 节**（14.1～14.11，共 40 余条断言）；**假绿检验 5 次**（照抄旧版难词口径 / 失败也写占位内容 / 撤 AI 未启用拦截 / 撤空数据拦截 / 撤防连点，均立即 FAIL） |
| **V11.22** | **每日学习计划**（T4 盘点 ④，`plan-module.js`：子标签「📅 每日计划」= 计划设置 + 今日任务清单 + 规则型提示）；**另修三处口径缺陷**：`getTodayNewWords` 不扣今日已学（「每天 N 个」退化成「每批 N 个」）、`getVocabStats().newToday` 配额取全局而非当前词表、`getVocabStats()` 不分词表范围 | 无头 harness 新增**第 15 节**（15.1～15.8）；**假绿检验 6 次**（撤今日已学扣减 / 撤目标里的 `+已学` / 顶部用全局档位 / 撤保存校验 / 撤输入框同步 / 撤「未落后」拦截，均立即 FAIL）。**第 6 次检验反过来补出了一个漏测的边界** |
| **V11.23** | **修「下拉框切词表 → 保存」写坏词表**：`<select v-model>` 直接改 ref、绕过 `setActiveDeck` 包装；改成 `watch(activeDeckId, …, {flush:'sync'})` 作唯一入口并删掉包装层。**并修无头桩 `watch: () => noop`**（它让所有 watch 驱动的逻辑从未被机验执行过，且测试一直是绿的） | **真实浏览器验收发现**（agent-browser 打开 5099 实测：修复前切表后输入框仍 30、保存把词表写成 30 / 1 天 / 目标日 2026-10-12；修复后输入框跟随为 2、保存写 2）；无头新增 **15.9**（5 条断言）；**假绿检验 2 次**（撤 watcher / 桩退回 noop，均 FAIL，后者证明之前的绿是桩的盲区） |
| **V11.24** | **「⭐ 收藏」并入单词本**：详情页按钮改绑 `toggleVocabBook`；标签页角标改用 `vocabBookCount`；删旧收藏五件套；新增 `migrateLegacyFavorites()` 把旧列表迁入单词本（原键改名留备份不销毁） | **真实浏览器验收发现**（点收藏角标会变、单词本却不涨）；无头新增**第 16 节**（16.1～16.7）；**假绿检验 3 次**（角标退回旧口径 / 迁移改成覆盖赋值 / 按钮状态退回旧口径，均 FAIL） |
| **V11.25** | **词表导入导出 Anki / CSV**（T5 收尾，新增 `anki-module.js`）：导出**当前范围**为 Anki 可直接导入的 `.txt`（两列 + 文件头，无需改模板映射）与 Excel 友好的 `.csv`（UTF-8 BOM）；导入侧把 V11.9 的解析器升级为**唯一一份** `parseVocabText`，认 Anki 文件头 / `#tags column` 等特殊列 / 引号字段 / `#html:true`。顺带把 `sanitizeFileName`/`triggerDownload`/`downloadTextFile` 提到 `utils.js`，图谱导出改为复用 | 无头 harness 新增**第 17 节**（17.1～17.10，含**往返不变量**：导出→导回逐字一致）；**假绿检验 5 次**（逐行分隔符 / 标签列 / CSV 全角逗号引号 / 空范围守卫 / TSV 引号，均 FAIL）；其余回归全绿 |
| **V11.26** | **本地存储形态加固**（真实浏览器验收挖出的**第二个断层**）。三个外部数据入口（`loadVocab` / `syncPull` / `searchHistory`）一律**先验形态再进状态**：坏数据 → 不塞 + 原文备份到 `<key>__bak` + 顶部横幅告警（不自动消失）；好数据 → 原样保住。`utils.js` 新增 `readStoreJson`/`writeStoreJson`/`isPlainObject`/`storeProblemText`；`constants.js` 新增 `VOCAB_SETTINGS_DEFAULTS`（默认值只留一份）；`ensureSm2Fields` 补 `history`/`reviewCount`/`mastered` 归一 | 无头 harness 新增**第 18 节**（18.1～18.10，含**重启不变量**：坏数据下 setup 不许抛错、加词→重启→词仍在）；**假绿检验 6 次**（形态判断 / 搜索历史守护 / 字段归一 / settings 值级校验 / 写入失败提示 / 云端响应形态，均 FAIL，每次都 `md5` 逐字还原）。新增 `tests/_falsify_v1126.py` 把假绿检验脚本化 |
| **V11.27** | **例句挖空填空**（第三种题型 + Anki 挖空卡导出，新增 `cloze-module.js`）：切句 / 过滤 / 确定性择优 / 出题 / 取数 / 导出。**关键设计全是从真数据量出来的**（先切句再筛让常用词可用率 65.2% → 69.8%）；零题不置 `quizFinished` 并把「库里没可用句」与「查询失败」分开报；挖空卡（`#notetype:Cloze` 单列）**不许被当词表导回** | 无头 harness 新增**第 19 节**（19.1～19.11，含**确定性择优**、三分计数、零题失败态、两层空导出守卫、自导入拦截）；**假绿检验 8 项**（缩写切句 / 整词边界 / 零题失败态 / Cloze 文件头 / 导入守卫 / 两层空导出 / 露骨内容，均 FAIL，每次都 `md5` 逐字还原）；新增 `tests/measure_cloze_coverage.js` 让覆盖率数字可复现；其余回归全绿（暴露名字 323 → **350**、关键接口 102 → **122**） |
| **V11.28** | **词根 / 词缀判定**（词族学习路径进阶 = T8）。修的是**真缺陷**：`stem_of()` 把派生词缀当词根，`happiness` 的同族词成了 `business / darkness / weakness`。新增 `MAX_ROOT_FAMILY=1400` / `AFFIX_STEMS`（14 条）/ `_stem_sizes()` / `classify_roots()`；`get_family()` 返回体加 `family_kind` / `roots_ignored`。前端 `family-module.js` + `index.html` + `style.css` 显示「已排除的词根」与黄色降级提示。**后端自 V11.22 起第一次真改动**（`API_VERSION` V11.19 → V11.28） | `tests/test_word_family.py` **49 → 79 项**（新增第 11 节：三分支判据 + **反向约束：真词根 `sum`/`por`/`com`/`con`/`red` 不许进词缀表** + 端到端断言）；**假绿检验 7 项**（撤判定 / 上限无穷 / 清空词缀表 / 反向约束 / 撤 `roots_ignored` / 前端不接判定 / 换词不清状态，均 FAIL，每次都 `md5` 逐字还原）；新增 `tests/measure_family_quality.py`（40 词前后对照，28% → 0%）；无头 harness 新增 **11.7**，暴露名字 350 → **352**、关键接口 122 → **124**；其余回归全绿 |
| **V11.29** | **验证层加固**（外部架构评审的可采取项，无产品行为变化）：加载顺序改为唯一来源（解析 `index.html`）+ 孤儿检测；新增 ctx 契约检查（`tests/check_ctx_contract.py` + 快照，钉 42 个「模块↔模块」依赖点）；关键接口 **124 → 128 项**；`ai-module.js` 局部 `ctx` → `actx`；README 补 §5.3「主库怎么来」。**`API_VERSION` 保持 V11.28** |
| **V11.31** | **图谱悬停提示与边样式**（T2）。非法选择器 `:hover` 被 cytoscape **静默降级**成类型选择器（`edge:hover` → `edge`、命中**所有边**），排在 `edge{1.2,0.35}` / `.highlighted` / `.dimmed-edge` 之后把它们全盖掉 →「边默认淡化」与「点节点 → 其他边淡化」两个设计**从 V11.7 起从未生效**。删掉 `tooltip` ×2 / `cursor` 两个假属性；`node.hovering` / `edge.hovering` 改由 `mouseover`/`mouseout` 切 class；tooltip 用无依赖 HTML div + `renderedPosition()`；顺手修掉「`mouseleave` 不是 cytoscape 事件」那条死代码 | 真实浏览器前后对照：样式类告警 **5 → 0**；边三态回到 **1.2/0.35、2.5/1、1.2/0.1**；节点悬停 `border-width` 0 → 2、`z-index` 10000（必须高于中心词 9999）。**新增无头回归第 20 节**（属性名 + 伪类白名单守卫，白名单由 `tests/extract_cy_style_whitelist.py` 提取，CDN 版本一变就报错提醒重提）+ `tests/_falsify_v1131.py` **6 项**（含 3 项反向约束）全部 md5 逐字还原；`APP_VERSION` → V11.31，**`API_VERSION` 仍 V11.30**（后端未动） |
| **V11.30** | **词族拉丁前缀归一**（补 T3 卡上的 `export` / `support` 缺口）。**"数据缺口"实测为归一化缺口**：词源链只到带前缀的拉丁形态（`exportare` / `supportō`），没有裸词根 → `stem_of()` 无从收敛。新增 `PREFIX_STEMS`（17 条定表）+ `PREFIX_LIKE`（防 `expert` 挂到 `per`）+ `PREFIX_ROOT_MIN=20`；`build_index()` 加第二遍 `_add_prefix_links()`（UNIQUE 索引 + `INSERT OR IGNORE`，规模按第一遍算以保证确定性）；`get_roots()` 并入索引派生词根。**不新造词根**：落点必须已是合法词根。**后端自 V11.28 起再次真改动**（`API_VERSION` V11.28 → V11.30） | 索引重建 **888,220 → 893,365 对**（净增 5,145 / 5,113 词 / 1,116 词根），`port` 族 **191 → 235**；边集差 `旧 − 新 = 0`（无副作用）；`tests/test_word_family.py` **79 → 101 项**（新增第 12 节「拉丁前缀归一」）；**假绿检验 7 项**（含 2 项反向约束：撤 `PREFIX_LIKE` 守卫 → `expert` 挂 `per`、撤规模/词缀判据 → 词缀冒充词根，均 FAIL，每次 `md5` 逐字还原）；新增 `tests/measure_family_prefix_gap.py`（只读，`--mode strip` 可复现被否决的第一版）；V11.28 质量测量仍 **0/40**；其余回归全绿。**另修「验证层自身的时区缺陷」**（UTC vs 本地日期，东八区 00:00–08:00 会让第 15 节误红；改 5 处、不动断言期望值，详见日志） |

> 至此 V11.8 之后新增的前端功能**全部有了无浏览器回归**，
> 但下表里 V11.24 及之前那些「仍然没有一个人眼看过的界面」，
> **已在 2026-10-16 13:55–16:45 的浏览器全量验收里全部补上**（零 JS 报错，并挖出三个真断层）。
> ⚠️ **V11.25 / V11.26 / V11.27 新增的界面元素（导出按钮 / 导出提示条 / 导入面板新提示 / 顶部存储告警横幅 /
> 例句挖空模式卡与题面）未做人眼验收** —— 依用户 2026-10-16 17:09 的明确要求（「这类人眼检查我自己在浏览器上看过，
> 不必再花时间做」），不再主动安排。要补随时说。
>
> 📌 **V11.18 值得记住的一课**：V11.17 交付时 11 节无头回归全绿、28 项测试全过，
> 但 `port` 的词族前几名是 `aport / porta / porty` —— **肉眼 5 秒就能发现的缺陷，测试全没抓到**。
> 机验能验"跑不跑得通"，验不了"结果好不好用"。所以 T1 的实机验证不是走流程，是**必须**。
> 结果也印证了：那次全量验收一共挖出 **V11.23 / V11.24 / V11.26** 三个断层，机验一个都没抓到。

---

## 4. 已知坑

见 `AGENTS.md` 第 6 节（不在这里重复，避免两处失同步）。

---

## 5. 交接日志

### 2026-10-16 02:45 · WorkBuddy

- 补齐 V11.9～V11.14 版本文档，建立 `AGENTS.md` 与本交接板。
- 修 `/api/vocab/sync` 的 settings 覆盖语义（空对象会清空服务端配置）→ 改合并语义。
- 把同步后端的回归固化成 `tests/test_vocab_sync.py`，两边都能跑。
- 推送 `276fe6f..5f60379`。
- **交给下一步**：T1 浏览器实机验证（VS Code + CodeBuddy 领）。

### 2026-10-16 03:00 · CodeBuddy

- 领 T1，**只读验证，未改任何业务代码**（本文件除外）。
- 发现 **5000 端口跑的是陈旧 V11.13 进程**（PID 22880，02:22 起，早于 V11.14 提交）→ 已重启为 V11.14。
- 做了三项机验，全绿：
  1. `setup()` 实跑通过，暴露 **246** 个名字，`appVersion = V11.14`；
  2. **模板标识符全量比对 0 缺失**（排除 v-for 别名 / 内联 var / 内联形参 / 浏览器全局后）→ 无白屏类缺陷；
  3. `tests/test_vocab_sync.py` **16/16 通过**；12 个 JS 全部 HTTP 200。
- 逐项结论与「已机验 / 仍需人眼」的划分已写入 T1「发现的问题」。
- **未做**：浏览器实机渲染与点击、F12 控制台报错检查（**本会话无浏览器工具**）。
  → **T1 仍待 VS Code + CodeBuddy 用浏览器收尾**，第 2 项（测验）在我这边无结论。
- 未提交（工作区只改了本文件，改动未 commit，留给你决定）。

### 2026-10-16 03:10 · WorkBuddy

- 抢救 CodeBuddy 被 Undo 误删的验证器（原 `_verify_v1114.js`，211 行）→ 落为正式文件
  `tests/verify_frontend_headless.js`，并在 AGENTS.md 加规则：**临时脚本一律进 `tests/`**。
- 修掉其中的 `answerQuiz` 误报（真名 `submitAnswer`/`currentQuestion`），**补验测验通过**（choice 4 选项含正确答案、答对答错统计均正确）。
- 补充两项机验：**词表隔离成立**（2 → 3）、测验状态会污染后续用例（已加 `seed()` 重置）。脚本现退出码 0。
- **修 `.gitignore`**：原文件是 UTF-8 与 UTF-16BE 混编，git 当二进制处理导致规则静默失效
  （`.codebuddy/` 一直没被忽略）。已重建为纯 UTF-8，并补 `data/`、`logs/`
  （防 `git add -A` 把 4GB 数据库提交进去）。
- AGENTS.md 补两条：起服务前先查 `/api/stats` 的 version（5000 端口有过 V11.13 僵尸进程）；
  探针猜错接口名会造假阴性。
- **T1 剩余**：浏览器实机渲染与交互（曲线 SVG 是否真画出来、报告版面是否错位、F12 控制台有无报错）——
  这部分**只能人眼做**，机验已到顶。
- ⚠️ **`tests/verify_frontend_headless.js` 里有一处我方遗留的误报**：它断言 `answerQuiz`
  必须存在，但测验模块的真实接口是 `submitAnswer` / `currentQuestion`。该脚本因此**永远退出码 1**，
  并打印 `!! 模板需要但未暴露: answerQuiz`。这是**探针写错名字**，不是缺陷 —— 已在模板全量比对中
  证实 246 个暴露名对模板引用 **0 缺失**。建议把该断言改成真实接口名后再纳入 CI。

> **✅ 上述误报已修复，且第 2 项（测验）现已补验通过（2026-10-16 03:10 · WorkBuddy）**
>
> 改用真实接口名 `currentQuestion()` / `submitAnswer()` / `nextQuestion()` 后重跑，测验**真的能出题**：
> - `[choice]` 出到 `apple`，生成 **4 个选项**，选项**含正确答案**；故意答对 → `总题=1 正确=1 正确率=100%` ✅
> - `[spell]` 出到 `banana`；故意答错 → `总题=1 错题数=1 正确率=0%` ✅
>
> 即：**出题、判分、统计三项均正常**。第 2 项从「无结论」升级为「逻辑已机验，仅剩视觉待看」。
>
> 另补充两项 CodeBuddy 未覆盖的机验：
> - **词表隔离成立**：建表后把 apple/banana 划入、durian 故意留在表外 → 词表模式 2 词、全部模式 3 词（2 → 3），过滤确实生效。
> - **测验会污染后续用例**：答题会调 `markWordReviewed` 把词推进未来，导致后面的词表用例读到 0。已在脚本里加 `seed()` 每次重置。
>
> `tests/verify_frontend_headless.js` 现在**退出码 0**。

### 2026-10-16 04:10 · CodeBuddy（T1 收尾，V11.15）

- 领 T1 收尾（浏览器实机验证），**只读不改**，本文件登记持有。
- 起点确认：分支 `feature/morphology-databases`、版本 **V11.15**（API/APP 均一致）、
  5000 端口**空闲**（无僵尸进程，直接起新服务）、`docs/ARCHITECTURE.md` 已建、代码已归档。
- 按 AGENTS.md §5 跑全部机验（**退出码均 0**）：
  1. `node tests/verify_frontend_headless.js` → `setup()` 通过、曲线双线、GBK、报告 7 字段、**退出 0**；
  2. `tests/test_vocab_sync.py` → **16/16**；`tests/test_word_family.py` → **28/28**；
  3. 12 个 JS `node --check` 全过、HTTP 200 全过、引入顺序符合硬约束 #5。
- ⚠️ **能力边界（与 03:00 一致）**：本会话**仍无浏览器工具**，无法做"实机渲染 / 点击 / F12 控制台"。
  因此 6 项清单里**视觉与交互部分只能给非视觉证据**，不能替代人眼；**F12 红色报错未被我捕获**。
  → T1 第 2 项（测验）已由 WorkBuddy 03:10 用真实接口名补验通过，余下视觉待 VS Code + CodeBuddy。
- **未改任何业务代码**。改动仅本文件（加开工行 + 更新「发现的问题」）。未提交，留给你决定。
- **下一步**：你确认后我把结论写进「发现的问题」；随后可领 T6（词族前端 UI），
  但 T6 同样需要浏览器看效果，我会先声明同源限制。

### 2026-10-16 09:20 · WorkBuddy（修 P1，版本 → V11.16）

- 领取并**修复 P1**（CodeBuddy 04:10 报的"服务启动即崩"），同时处理 P2 / P3。
- **复现**（拿到与报告完全一致的双异常堆栈）：本机 `locale.getpreferredencoding() == cp1252`；
  stdout 被**重定向**时裸 `print()` 中文或 emoji 都抛 `UnicodeEncodeError`；
  `ai_helper.load_variant_rules()` 的 `except` 分支自身又抛出 → 异常逃出 `main()` → 服务启动即死。
- **修复**：新增 `web_service/console_io.py`（stdout/stderr → UTF-8 + `errors='replace'`），
  三个入口模块在 import 阶段调用；`load_variant_rules()` 两处 print 改用 `safe_print()`，
  保证 except 分支永不抛出、失败只降级为 `variant_rules = None`。
- **新增测试**：`tests/test_console_safety.py`（6/6，含"环境有效性检查"防假绿）、
  `tests/smoke_service_startup.py`（真起一次服务 + 校验四条启动日志 + 日志是合法 UTF-8）。
- **回归全绿**：前端无头（exit 0）、同步 16/16、词族 28/28、编码 6/6、启动冒烟通过。
- **文档**：`AGENTS.md`（§1 硬约束 #7、§5 编码说明与两条新命令、§6 两条新坑）、
  `docs/ARCHITECTURE.md`（模块清单补 `console_io.py`、规模 2.5→2.56 万行）、
  `docs/VERSION_HISTORY.md`（**补写此前缺失的 V11.15**，新增 V11.16）、`README.md` 版本号。
- 版本号**五处已同步**（app.js / web_api.py / README / VERSION_HISTORY / ARCHITECTURE §1）。
- **未做**：T1 的浏览器实机部分（仍需人眼或有浏览器工具的会话）。
- **对 CodeBuddy 三问的答复**：
  1. P1 由 WorkBuddy 修 —— **已完成**（比报告说的更彻底：不是去 emoji，而是治编码根因 + 补降级路径）。
  2. T6 建议由 **WorkBuddy 一次性生成 `family-module.js`**，并把验收固化进
     `tests/verify_frontend_headless.js`（不依赖浏览器）；视觉部分再交给有浏览器的会话。
  3. HANDOFF.md 的改动**本轮一并提交** —— 文档悬在工作区未提交本身就是隐患
     （2026-10-16 已发生过一次 Undo 误删工作产物）。
- 改动已 commit **并 push** 到 `feature/morphology-databases`（`11d67c7..013c287`，
  本地与远端已核对完全同步；HEAD 以 `git log -1` 为准）。

---

### 2026-10-16 09:24–09:50 · WorkBuddy（领 T6，版本 → V11.17）

- **开工记录**（09:24）：领取 T6，持有 `frontend/vue_latest/` + `tests/` + `docs/`。
- **先读代码再动手**：`report-module.js` / `morphology-module.js` / `vocab-sync.js`（模块契约）、
  `api.js`、`utils.js`、`app.js` 的「模块化整合」段、`index.html` 标签页结构、`style.css` 设计语言、
  `word_family.py` 的真实返回结构。**没有靠猜**。
- **做出 3 个决定**（都写进了卡片和 ARCHITECTURE）：
  1. **位置**：做成单词详情页里面板（构词法分析的兄弟），**不是**独立标签页 ——
     词族的价值在于"正在看这个词"，独立页会割断上下文。这是对原卡片"一个子页"的主动偏离。
  2. **预选规则**：默认勾上"还不在单词本里"的词，已在单词本的不预选并显示绿色 ✓ ——
     "一键加入"既成立又**不会重复加词**。
  3. **降级规则**：先 `/status`，`ready=false` 时**只提示、不发第二个请求**，并给出补救命令。
- **交付**：`family-module.js`（252 行）、`index.html`（面板 + script，共 +119 行）、
  `css/style.css`（V11.17 块，+271 行）、`tests/verify_frontend_headless.js`（第 11 节 +180 行）。
  `app.js` 只动了三处：声明 12 个 ref、合并进 ctx、展开进 return，**零业务逻辑**。
- **验收固化**（这是本轮最重要的产出）：无头测试把服务端**三种状态**都演了一遍 ——
  11.1 正常路径（请求序列恰为 status + 词族两个）/ 11.2 批量加入（音标、释义、`deckId` 三项都校验）/
  11.3 索引未建（**用请求计数证明只发了 1 个请求**）/ 11.4 空词、空词族、显示更多（`limit=40`）/
  11.5 点词跳转 + 换词清空。暴露名字 246 → **266**，exit 0。
- **回归全绿**：前端无头 exit 0、同步 16/16、词族 28/28、编码 6/6、启动冒烟通过。
- **顺手订正两处文档与代码不符**（ARCHITECTURE §6 的规矩）：
  1. T6 卡片的接口形状写错了（扁平 vs `{ok,data}` 包装；503 而非 200）→ 已订正卡片。
  2. `VERSION_HISTORY.md` 的「前端 .js 5,362 行」实测应为 **5,066**（统计口径没写清导致无法复核）
     → 已把口径写全并给出可复现命令。
- **已 push**（09:52）：`6914174..83e1d03` → `feature/morphology-databases`，
  本地与远端已核对逐字同步（未推送提交数 0）。
- **未做**：浏览器实机看一眼（并入 T1 验收项 7）。这是**唯一**剩下的收尾工作。
- **用户已确认要自己实机验证**（09:48）：预览服务起在 **5099**（V11.17），
  `5000` 上的旧进程（PID 20748）服务的是 V11.15，**落后两个版本** —— 别拿它验收。
- **用户回话「我去看验证一下有没有问题，我们推过去吧」→ 已 push**（09:52）。

---

### 2026-10-16 09:50–10:25 · WorkBuddy（V11.17 已推送后，自查发现排序缺陷 → V11.18 修复）

- **触发**：用户说"我去看验证一下"，我在交付前**自己先模拟了一遍他会看到什么** ——
  于是**立刻发现排序是坏的**：`port` 前几名是 `aport / porta / porth / porty`，
  而 `transport` 在第 **122** 名、`portable` 第 **67** 名，全被 `limit=20` 截掉。
- **这件事的教训**：V11.17 交付时 11 节无头回归**全绿**、28 项测试**全过**，却完全没抓到 ——
  机验只能验"跑不跑得通"，验不了"结果好不好用"。**实机验证不可替代。**
- **两个根因（都写进了 VERSION_HISTORY V11.18）**：
  1. **排序退化**：所有候选只共享一个词干（`score` 恒为 1），于是退化成「词短优先」——
     `aport`(5 字母) 赢过 `transport`(9 字母)。冷僻词挤掉常用词，功能等于废掉。
  2. **顺序错误**：`picked = ranked[:limit]` 写在「取元数据 / 滤专有名词」**之前**，
     `porth` / `oporto` 先占名额又被丢掉 → `limit=20` 实际只返回 **17** 条。
- **修法**：
  - 引入 `data/sources/brown.zip` 的词频（**这份语料在仓库里躺了很久，从未被任何代码引用过**），
    建索引时同批灌进 `word_family.db` 的 `word_freq` 表（21,435 词），
    排序键改成 `_rank_key` = 词频 → 义项数 → 共享词干数 → 词长 → 词形。
  - **只统计小写形式**：语料里地名只会大写出现（`Newport` / `Portland`），
    于是"出现过小写形式"成了「这不是专有名词」的证据 —— 补上主库 `pos_list`
    只标 `noun` 漏标 `name` 的缺口（`oporto` 标了 name，`newport` 没标）。
  - 把「取元数据 + 滤专有名词」提到**截断之前**（修 17 条那个 bug）。
  - **黏着词根退路**：`spect` / `ject` / `scrib` 这类词根不是独立词条，`get_roots()` 拿不到
    可用词干 → 直接查返回 0。现在退一步拿查询词自己当词干再试一次：
    `spect` → respect / prospect / spectacle / inspect / spectator / retrospect。
  - 新增 `--freq-only`（约 5 秒）便于单独重建词频表。
- **顺带订正前端两处过时文案**（否则会误导用户）：
  - 词族空状态的提示原本写着"别查词根（如 spect），查了会一无所获" ——
    加了退路后这话**不成立了**，已改成"换个更常见的词试试（如 port / act / spect）"。
  - 空闲态举例原写"port 会带出 import / export / transport"，但 **`export` 根本没有 `port` 词干**
    （数据缺口），换成实际有的例子并补一句"按常用度排序"。
- **回归**：`tests/test_word_family.py` 28 → **49** 项（新增第 7～10 节：词频计数 / 义项数 /
  排序键 / 端到端排序与黏着词根退路）。
  **做了假绿检验**：把 `_rank_key` 退回旧逻辑跑一次，其中 4 项立刻失败并打印出
  `['aport', 'porta', 'porty']` —— 证明测试真的能抓到这个 bug，不是摆设。
- **仍未做**：浏览器实机看一眼（T1 的 8 项）。这依然是**唯一**剩下的收尾工作。
- **仍未做（属 T3）**：`export` / `support` 在 `family_stems` 里没有 `port` 词干，查不到 ——
  数据缺口，不是排序问题，**没有假装修好**。
- **已 push**（10:15）：`c8c1313..308368a` → `feature/morphology-databases`，
  本地与远端已核对逐字同步（未推送提交数 0）。
- **预览服务**：起在 **5099**（V11.18，`ranking: corpus-freq`）。
  ⚠️ `5000` 上那个旧进程（PID 20748）服务的是 **V11.15**，**落后三个版本** —— 别拿它验收。

### 2026-10-16 10:16–10:40 · WorkBuddy（用户实机验证报告「英文翻译不出中文」→ V11.19 修复）

- **触发**：用户 10:16 在 5099 预览上验证时报告「双语功能好像翻译不出中文，英文翻译不出中文」。
  要求先查是不是真问题。**结论：属实。**
- **定案方式（这次的关键）**：没有靠猜，也没有靠写测试 —— 先读**真实服务日志**
  `web_service/logs/app_20261016.log`，直接看到用户那两条 `POST /api/translate`
  耗时 **62192ms / 60075ms**、**状态码 200**，紧跟 `AI翻译失败，使用词典兜底` 警告。
  再用 `/api/word/happy` 复现出前端那一批并发（5 释义 + 2 例句 + 1 词源 = 8 个请求），
  冷启动实测总耗时 **54.1s**、暖机 **12.1s**，坐实"超时 → 兜底 → 原文当译文"的链路。
- **改了什么**（V11.19）：
  - `ai_helper.py`：新增 `TRANSLATE_TIMEOUT=180`（可 `ETYMOLOGY_TRANSLATE_TIMEOUT` 覆盖）
    与 `TRANSLATE_KEEP_ALIVE='30m'`；请求带 `keep_alive`；超时文案带上秒数与原因
  - `web_api.py`：`API_VERSION → V11.19`；迷你词典提到模块级 `_MINI_TRANSLATIONS`；
    `api_translate()` 改为**只做真命中兜底**，未命中返回 **503 + `success:false` + `translation:''`**
  - 前端 `app.js` / `index.html` / `style.css`：失败态 `TRANSLATION_FAIL_TEXT` +
    `isTranslationFailed` + `retryFailedTranslations`（只补翻失败的）；
    `translateDetailContent()` 改为**返回 Promise**（可 await）；
    `resetDetailTranslation` 也暴露到 setup return
- **回归（全绿）**：翻译契约 **14/14**、词族 **49/49**、同步 **16/16**、编码安全 **6/6**、
  无头 harness **12 节 exit 0（暴露 269 名）**、启动冒烟**通过**。
  **假绿检验做了两次**：后端退回旧实现跑契约 = 7/14（打出英文原文）；
  前端把失败分支改回「留白」= 第 12 节立即 FAIL。
- **同步的文档**：`AGENTS.md` §6 补三条坑（失败不能伪装成功 / timeout 要盖住冷启动 / CDN 依赖）、
  `docs/ARCHITECTURE.md` 新增**流 4：翻译**与接口契约表、`docs/VERSION_HISTORY.md` 新增 V11.19 段、
  本文档 T1 清单扩到 **9 项**（新增双语翻译面板一项）。
- **仍未做**：浏览器实机复验（用户接着看）。**代码已 push**（`ce581a4..61f3e9e`，本地与远端逐字同步，未推送提交数 0）。
- **⚠️ 端口提醒**：`5099` 上还是修复前的进程，要看新版得**重启**预览服务；
  `5000` 上那个 PID 20748 是 V11.15，**落后四个版本**，别拿它验收。

### 2026-10-16 11:01 · 用户（实机验证 T1 通过）→ WorkBuddy（领 T4 盘点）

- **用户实机验证 T1 通过**：原话「我验证看了一下，问题不大，应该从功能上来说就没什么问题」。
  至此 **T1 关闭**，T6 的实机部分也随之关闭（它已并入 T1 验收项 7）。
- 本轮验证的额外收获：用户在实机过程中发现了 P4（双语翻译「英文翻译不出中文」），
  已于 10:35–10:45 完成 V11.19 修复并 push（`ce581a4..61f3e9e..cbf17d7`）。
  **这条 bug 是机验（12 节无头 + 6 套后端测试）全部没抓到的**，因为 mock 永远不会超时。
- **本班动作**：用户说「就下一步吧」→ 按队列取下一张可领卡 **T4（盘点 V10 丢失的 126 个函数）**。
  T4 是纯分析、不改业务代码，产出清单后交由用户决定是否补做。
  完成后本文档「2 待办队列」T4 卡与其状态一并更新。

### 2026-10-16 11:01–11:15 · WorkBuddy（领 T4：盘点 V10 丢失的 126 个函数）

- **用户指令**：「嗯，好了，没问题，我验证看了一下，问题不大，应该从功能上来说就没什么问题，就下一步吧」
  → 按队列取下一张可领卡 T4。
- **做法（纯分析，未动业务代码）**：
  1. 用正则（`function name(` + `var/const name = function`）扫 `archive/static_old/js/` 全部 7 个文件，
     与 `frontend/vue_latest/js/` 现状求差集；
  2. **核对数字**：归档 145 个函数定义 → 127 个无同名实现 → 去重（`jumpToWord` 在
     `explain-panel.js` 与 `report-advice.js` 各一次）→ **正好 126**，历史数字准确；
  3. ⚠️ 关键一步：**没有停在"名字对不上就＝丢了"**。逐个语义对照（grep 整个前端 + 读模板），
     把 126 项拆成「已被新实现覆盖」与「真·能力缺失」。
- **结论**：103 项已覆盖（改名/重写/模板替代），**23 项真缺失**：
  - **建议补 7**：①图谱导出 PNG/JSON（成本最低）；⑤AI 学习建议/记忆提示/错词分析（后端 `/api/ask` 现成）
  - **待用户拍板 9**：②移动端响应式 6 项（取决于是否手机用）；④每日学习计划页 3 项（数据基础已齐）
  - **建议不补 7**：③面包屑；⑥性能自动降级（与截断策略重叠）；⑦面板拖拽 5 个
- **重要结论（写给下一班）**：**不要照旧代码"搬回来"** ——
  旧的 `renderXxx`/`showXxx`（约 60 个）是直接 `innerHTML` 的，与响应式冲突；
  旧的 localStorage 封装已被「本地 + 后端同步（V11.11）」取代；
  旧的 `reviewWord` 固定跳级表已被 SM-2（V11.12）取代。真该做的只有那 7 项能力缺口。
- **产出**：`docs/V10_LOST_FUNCTIONS.md`（126 项全表 + 23 项处置建议 + 4 条下一步）。
- **状态**：本文件更新为「待用户指派下一步」，代码未改。**仅本地 commit，等用户确认是否 push。**
- **验证**：无代码改动，故无需回归；文档算术已自检（①2+②6+③1+④3+⑤5+⑥1+⑦5 = 23 ✅）。

### 2026-10-16 11:15–11:40 · WorkBuddy（V11.20：图谱导出 PNG / JSON，T4 盘点 ①）

- **用户指令**：「那么你下一步吧，不，其实下一步之前先把它推到库里」——
  先把 T4 推送（`cbf17d7..43415a1`），再做下一步。
- **选了哪一项、为什么**：T4 清单第 6 节按「成本低 + 价值明确」排序，①图谱导出排第一
  （旧版 `layout-utils.js` 有 `exportPNG`/`exportJSON`，换 Vue 架构时整块丢——
  **画完图谱既存不下来也分享不出去**）。⑤AI 建议需要更多设计，留作下一项。
- **改了什么**：
  - `graph-module.js`：`exportGraphPNG` / `exportGraphJSON` / `buildGraphExport`（+169 行）
  - `app.js`：`graphExportMsg` + `graphExportErr` 两个 ref，接进 ctx 与 setup return
  - `index.html`：工具栏「⬇ 图片」「⬇ 数据」+ 结果提示条；`style.css`：`.graph-export-toast`
  - `tests/verify_frontend_headless.js`：新增**第 13 节**；补 `window.addEventListener` /
    `document.body.removeChild` 两个缺失的 DOM 桩（补完后 `initGraph()` 终于能在无头里真跑通）
- **刻意不照抄旧实现**：旧版 `graph.png({ background: '#ffffff' })` 的选项名是错的
  （Cytoscape 是 `bg`）；JSON 也不用 `cy.json()`（含渲染/位置噪音），只导业务字段。
- **回归**：无头 **13 节 exit 0**（暴露 274 名）、翻译契约 14/14、词族 49/49、同步 16/16、
  编码安全 6/6、启动冒烟通过、13 个 JS `node --check` 全过。
- **假绿检验 3 次**（撤掉修复 → 确认真的失败 → 还原）：
  撤 `exportGuard` → 13.1/13.2 FAIL；撤文件名清洗 → 13.3 FAIL；JSON 丢 `relation` → 13.3 FAIL。
  还原后 `diff` 确认逐字一致。
- **⚠️ 自查教训（已写进 AGENTS.md §6，值得单独记）**：我给 `exportGuard` 加了一层
  「`typeof ctx.cy.nodes !== 'function'`」，注释里断言「onMounted 前 `ctx.cy` 是 Vue ref 对象」。
  **假绿检验时撤掉它测试仍全过** → 查下去发现 `app.js:177` 是 `var cy = null;`，
  那层判断是**死代码**，注释里的理由是我**想当然**的。已删掉多余判断并把注释改成事实。
  **教训：写防御性代码前先确认要防的东西真的存在。**
- **状态**：V11.20 已本地 commit，**未 push**（等用户确认）。文档已同步：
  `VERSION_HISTORY.md`（V11.20 段 + 里程碑行 + 演进链）、本文件（状态表 + 队列 + 本日志）、
  `docs/V10_LOST_FUNCTIONS.md`（①标记完成）、`AGENTS.md`（新增那条坑）。

---

### 2026-10-16 12:00–12:25 · WorkBuddy · **V11.21 AI 学习建议 / 记忆提示 / 错词分析**（T4 ⑤）

- **用户指令**：「好的，我们继续吧」→ 按此前约定**先 push 再推进**：
  已把 V11.20（`8ec794b`）推到远端，`git fetch` 后本地与远端哈希一致（`43415a1..8ec794b`）。
- **做了什么**：新增 `frontend/vue_latest/js/ai-advice-module.js`（`createAIAdviceModule`），
  把 V11.14 报告 + V11.13 测验错题整理成 prompt，交给后端**现成的** `/api/ask`（本版**未动任何后端代码**）。
  - **学习建议**：概况 / 近 7 天 / 记忆强度分布 / 难词明细 / 词表进度 → 四段式提问（现状→问题→建议→目标）
  - **错词分析**：难词（ef 升序 + 答错次数降序）+ 最近一次测验错题 → 规律 → 薄弱点 → 建议 → 强化练习
  - **记忆提示**：单词语 2-3 条记忆法，逐词「💡 记忆」按钮，行内展开
- **⚠️ 旧实现不能照抄（本版最重要的判断）**：旧版三处都用 `w.difficulty === 'hard'` 挑难词，
  而 V11 的数据结构里**根本没有 `difficulty` 这个字段**
  （`grep -rn difficulty frontend/vue_latest/ web_service/vocab_sync.py` → **0 命中**）。
  照搬的结果是**永远显示「0 个难词 / 0% 难词占比」**，不报错、不白屏，只是安静地给出基于错误数据的建议。
  新版全部取自 `getStudyReport()`（ef / interval / 答错次数）与 `quizResults`。
- **把 V11.19 的教训升级成通用规则**：**失败绝不允许伪装成成功**。五种情况一律不渲染内容：
  AI 未启用 / 单词本为空 / 没有难词也没有错题 → **发请求之前**就拦下（AI 对着空数据只会编）；
  后端非 2xx / 网络异常 → 把 HTTP 状态与后端 `error` 原文透出来。
  **任何失败路径下 `adviceText` 必须为空** —— 14 节里对每一条失败路径都断言了这一点。
- **透明性**：新增 `advicePrompt` ref，模板里折叠展示「查看发给 AI 的原始数据」。
  建议不对时，用户能立刻分清是数据问题还是模型问题。
- **回归**：无头 **14 节 exit 0**（暴露 274 → **295** 名）、翻译契约 14/14、词族 49/49、同步 16/16、
  编码安全 6/6、启动冒烟通过、14 个 JS `node --check` 全过、HTML 标签平衡（div 313/313、button 82/82）。
- **假绿检验 5 次**（撤修复 → 确认真的失败 → 还原 → `diff` 逐字一致，md5 `29cf9397…`）：
  1. 难词口径照抄旧版 → 14.1 FAIL（难词 0 ≠ 2）
  2. 失败时也写占位内容 → 14.3 FAIL（"失败伪装成了成功"）
  3. 撤「AI 未启用」前置拦截 → 14.6 FAIL（空发 1 个请求）
  4. 撤「单词本为空」拦截 → 14.7 FAIL（会对着空数据发 prompt）
  5. 撤记忆提示防连点 → 14.9 FAIL（请求 2 次、`tipWord` 被第二次点击抢走）
- **顺带修的一处测试脆弱点**：14.1 原先直接读 `snap.hardWords[0].word`，
  难词为 0 时会抛异常、把后面的断言全吃掉；已改成先判空再取值 —— 假绿检验 1 暴露出来的。
- **状态**：V11.21 已本地 commit，**未 push**（等用户确认）。文档已同步：
  `VERSION_HISTORY.md`（V11.21 段 + 里程碑行 + 演进链 + 四处版本标记）、本文件（状态表 + T4 卡片 + 已完成表 + 本日志）、
  `docs/V10_LOST_FUNCTIONS.md`（⑤标记完成）、`AGENTS.md`（§5 验证清单）、`README.md`、`docs/ARCHITECTURE.md`（流 5）。
- **下一步候选**：②移动端 / ④每日计划页（**需用户拍板**）、T5（Anki/CSV 导入导出，低优先级）、
  以及**浏览器实机验收 V11.21**（AI 建议 / 错词分析 / 三个列表的记忆提示）与仍未人眼看过的 V11.20 导出按钮。

---

### 2026-10-16 12:26 · WorkBuddy（V11.21 已 push，交接板状态同步）

- 用户指令：「进行 push 吧，push 到仓库里头，我们接下来继续下面的工作」
- **V11.21（`c1921db`）已推送**，`git fetch` 后本地与远端哈希逐字一致（`8ec794b..c1921db`）。
- 本文件「当前状态」区同步：远端状态行、一句话摘要（原来写着「V11.20 本地未 push / 下一个是 T4 ⑤」，
  均已过时）。历史交接日志条目**保持原样不改**（那是当时的记录）。
- **队列现状**：T1 ✅ / T6 ✅ / T4 盘点 ✅；T4 建议补的 ①（V11.20）、⑤（V11.21）✅。
  **只剩 ②移动端响应式、④每日学习计划页 —— 两项都需用户一句话拍板**，已就此事向用户提问。
- 文档改动已随本条目单独提交（避免「工作区干净」与实际不符）。

---

### 2026-10-16 12:26–13:20 · WorkBuddy · **V11.22 每日学习计划**（T4 盘点 ④，T4 全部收尾）

- 用户先令「进行 push 吧…我们接下来继续下面的工作」→ V11.21（`c1921db`）已推送并核对哈希一致；
  另单开一个提交把交接板里过时的「未 push / 下一个是 T4 ⑤」改掉（历史日志条目不动）。
- 就 T4 剩下的两项提问，用户选定：**④ 每日学习计划，并入单词本**（不独立成页）。
- **动手前先核对了 T4 文档里那句「数据基础已齐（getDailyQuota / getTodayNewWords /
  getTodayReviewWords / Deck 的 planDays）」** —— 三个函数确实都存在且已导出。
  这一查还照出**三处口径缺陷**（详见 VERSION_HISTORY V11.22 段），全部在本版一并修掉：
  1. `getTodayNewWords()` 只看配额、不看今天已学 → 界面上写「每天 N 个」，实际「每批 N 个」
  2. `getVocabStats().newToday` 的配额取全局 `vocabSettings.wordsPerDay`，不是当前词表的
  3. `getVocabStats()` 不分词表范围 → 选表后顶部写 30、点进列表只有 5 个
- **新增 `frontend/vue_latest/js/plan-module.js`**（`createPlanModule`，约 370 行）
  + `vocab-module-v2.js` 加 `countNewLearnedToday` / `countReviewedToday`
  + `app.js`（3 个 ref、包一层 `setActiveDeck` 同步输入框、`APP_VERSION → V11.22`）
  + `index.html`（script + 子标签 + 面板）+ `style.css`（`.plan-*`）。
- **两条设计约束**：不编数字（不做「预计 X 分钟」这类估算）、不调 AI（要 AI 出方案走 V11.21）。
- **保存计划的三道闸**：只收 1~200 整数且失败时一个字段都不改；「全部单词」范围不许误写到词表上；
  没落后于目标日时直接说明原因，不静默落回默认值。
- **回归**：无头 **15 节 exit 0**（暴露 295 → **306** 名）、翻译契约 14/14、词族 49/49、
  同步 16/16、编码安全 6/6、启动冒烟通过、15 个 JS `node --check` 全过、HTML 标签平衡（div 347/347）。
- **假绿检验 6 次**，全部命中并还原（md5 `4a1183f9…` / `b3b218da…`）。
  ⚠️ **其中第 6 次（撤掉 `newTarget` 里的 `+ newDone`）第一轮竟然通过了（exit 0）** ——
  后面那句「目标不得小于已完成」把差值兜住了。能区分两种写法的形状只有
  **「未开始的新词数正好等于今天已学数」**；补上这个边界用例后重测立刻 FAIL。
  **它验的不是代码，是测试本身。** 这条已写进 AGENTS.md §6。
- **文档同步**：VERSION_HISTORY（V11.22 段 + 里程碑 + 演进链 + 四处版本标记 + 代码统计改为
  **实测值并写清口径**）、HANDOFF（本卡片/状态表/已完成表/本日志）、V10_LOST_FUNCTIONS（④完成）、
  ARCHITECTURE（新增**流 6** + 模块契约更新为 14 个模块 / 306 名）、AGENTS.md（§5 验证清单
  + §6 两条新坑）、README。
- **环境提醒**：`5099` 预览服务按请求读静态文件，**无需重启**即可看到 V11.22 前端；
  `5000` 端口仍是 **V11.15** 的僵尸进程，**别在那儿验收**。

---

### 2026-10-16 13:00–13:50 · WorkBuddy · **V11.23 切表写坏词表的修复 + 无头桩 watch 修复**

- 用户指令：「好，进行推送到仓库的，然后检验看一下，测试看看」。
- **推送**：V11.22（`81e85de` + `2ebe4fc`）已推远端，`git fetch` 后哈希逐字一致；远端树里 `plan-module.js` / `ai-advice-module.js` 都在。
- **机验全绿**：无头 15 节、翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟、15 个 JS 语法、HTML 标签平衡。
- **然后做了此前一直缺的一步：真实浏览器验收**（agent-browser 打开 5099 预览）。
  页面无 JS 错误；7 个子标签渲染正常（含「📅 每日计划」）；计划页三种范围都验了。
  console 里只有 Cytoscape 的样式层警告（`tooltip` style property 无效、`node:hover` selector 无效 →
  图谱节点悬停无提示/无 hover 效果），**是 V11.8 时代就有的既有小问题，非本次引入**，记在此备查。
- **抓到一条真实的数据破坏路径（V11.23 修的就是它）**：
  用**下拉框**切词表 → 计划页输入框仍显示上一个范围的 30 → 点保存 →
  词表被写成 `wordsPerDay=30`、`planDays=1`、`targetDate=2026-10-12`（已过去的日期），
  界面还报「✅ 已保存」。根因：`<select v-model="activeDeckId">` 直接改 ref，
  绕过 V11.22 唯一做同步的 `switchActiveDeck` 包装层。
- **修法**：`watch(activeDeckId, () => ctx.syncPlanForm(), { flush:'sync' })` 作唯一入口，
  并把只做同步的包装层 + setup return 里的 `setActiveDeck` 覆盖删掉（不留两套机制）。
- **⚠️ 本班第二个、也是更重要的发现：测试替身把能力静默吞掉了。**
  无头桩里写着 `watch: () => noop` —— 于是**所有靠 watch 驱动的逻辑在无头环境里
  从未被执行过，而测试一直是绿的**（V11.22 的切表同步如此，V11.11 的云同步自动上传也躺了很久）。
  已把桩改成真会回调（`flush:'sync'` 同步触发，ref 内部状态放 WeakMap 不改 ref 形状），
  并新增 **15.9**（故意绕开 `setActiveDeck`，直接改 ref）。
- **假绿检验 2 次**：撤 app.js 的 watcher → 15.9 四条 FAIL；把桩退回 noop → 15.9 也 FAIL
  （**证明"绿"来自桩的盲区**）。还原后逐字一致（md5 `cd449c59…` / `9e9f742a…`）。
- **浏览器复测**：修复后切表，输入框 30 → **2**，与「按此节奏还需 1 天」和 2/2 统计自洽；
  保存写 2（正确归一化 planDays=3）。
- **文档同步**：VERSION_HISTORY（V11.23 段 + 里程碑 + 演进链 + 四处版本标记）、
  HANDOFF（本卡片 / 状态表 / 已完成表 / 本日志）、AGENTS.md（§5 + §6 两条新坑：
  「包装函数挡不住 v-model」「测试替身返回 noop = 给这类代码判了盲」）。

### 2026-10-16 13:45 · WorkBuddy（V11.23 已 push，交接板状态同步）

- 用户令「推到仓库里头去吧」→ **V11.23（`9ca8f2f`）已推送**到 `origin/feature/morphology-databases`：
  `git push` 返回 `2ebe4fc..9ca8f2f`；随后 `git fetch origin` 复验，`origin/feature/morphology-databases`
  指向 `9ca8f2f`，`git status -sb` 无 ahead/behind 标记 → 本地与远端逐字一致。
- **本文件「当前状态」区同步**：远端状态行（`2ebe4fc` → **`9ca8f2f`**，含 V11.23）、
  一句话摘要（原文停在 V11.21 时代、还写着「④每日计划页卡在等拍板」，改为当前实况）。
- **队列现状**：T1 ✅ / T6 ✅ / T4 盘点 ✅ / T4 建议补的 ①（V11.20）⑤（V11.21）④（V11.22）✅；
  V11.23 缺陷修复 ✅ 已 push。**只剩 T4 ②移动端响应式 6 项**（用户未选）+ **T5**（Anki/CSV 导入导出，低优先级）。
- 远端分支 `feature/morphology-databases` 上现含 `plan-module.js` / `ai-advice-module.js` 两个新模块，树完整。
- **本次为文档同步提交**（无业务代码改动）。

---

### 2026-10-16 13:55–16:45 · WorkBuddy · **真实浏览器全量 UI 验收 + 端口疑云定案**

- 用户令「需要人眼的活我在浏览器上已经检查了，但能检查一遍更好」→ 用 `agent-browser` 在
  **5099** 上把交接板里「仍未人眼过」的 7 项全部走完。**结论：7 项全通过，全程零 JS 报错。**
  1. 学习曲线（SVG 32 元素，间隔文案完整）；2. 测验（4 选项 → 确认作答 →「❌ 答错了，明天再来一次」）；
  3. 报告（记忆强度分布 2+3+1=6 与总词数自洽）；4. 词族（20 个同族词 / 加入当前词表 20 / 图谱 51 节点）；
  5. 双语翻译失败态与重试（断 `/api/translate` → 8 条「点击重试」→ 恢复 → 全部变回中文）；
  6. 图谱导出 PNG/JSON（文件名正确、toast「✅ 图片已导出：…（51 节点 / 50 边）」约 2.5s 后自动消失）；
  7. AI 建议三件套（学习建议 / 错词分析带引用来源、💡 记忆提示 port → 拉丁语 portus）。
  另验 SM-2：点「😊 记得」→ rc 3→4 / interval 2→5 / next = 2026-10-21，公式正确。
- **验收方法论（踩坑换来的，细节见 AGENTS.md）**：`agent-browser` 会话**不跨 Bash 调用**（沙箱回收 daemon），
  必须单次调用内跑完 open→…→close；输出**重定向到文件**可以，**管道会挂死**；
  瞬时态（2.5s 的 toast）必须用**页面内 `setInterval` 轮询**才抓得到；mock fetch 只断目标接口、
  且要在触发动作之前 mock。
- **两处 UX 断层（非崩溃性 bug，已记录，待拍板）**：
  ① 详情页「⭐ 收藏」写的是 `vue_demo_vocab`（旧收藏列表），**与单词本 `vue_vocab_words` 不通**；
     `toggleVocabBook()`（加入/移出单词本）在 `app.js:1516` 定义完整，**但 index.html 无任何按钮调用它**
     → 想把当前查的词加进单词本只能绕「批量导入」或「词族 → 加入当前词表」。V10→V11 演进遗留。
  ② 不校验 localStorage 数据形态：规范是**以单词为键的对象**，若存量为**数组**，遍历值渲染的列表正常，
     但按键查找的 `markWordReviewed` / `previewNextInterval` **静默失效、不报错**（本轮验收曾因此误判成产品 bug）。
- **端口疑云定案**（用户问「为何还要启动 V11.18 版的服务？」）：
  - **没有任何服务跑 V11.18**。真实情况：`5000` = PID 20748，起于 **09:02:07**，后端报 **V11.15**；
    `5099` = PID 12092，起于 **10:44:53**，后端报 **V11.19**。
  - 版本差异的成因是**python 进程在启动时就把代码读进内存**，之后改文件**不重启就不生效**；
    两个进程的启动时刻不同，于是各自冻结在当时的代码上。
  - **两个端口的前端都是最新的 V11.23** —— 前端是静态文件，Flask **按请求读盘**，改前端**无需重启**。
    所以两者唯一实质差异是**后端 Python 行为**：`5000` 缺 V11.16（启动即崩）/ V11.18（词频排序）/ V11.19（翻译失败契约）。
    实测可见：`5000` 的 `/api/word-family/status` **没有** `freq_words` / `ranking` 字段，`5099` 有。
  - **据此修掉一个文档 bug**：原文教「curl `/api/stats` 确认 version 是 V11.20」，但
    **后端 `API_VERSION` 永远停在 V11.19**（V11.20–V11.23 全是纯前端改动，`git log --name-only` 显示
    这几个提交一次都没碰 `web_service/`）→ 照做会永远校验不过、误判服务起错。
    已把 `docs/HANDOFF.md` 与 `AGENTS.md` 的指引改为用**功能探针** `ranking` / `freq_words` 判断。
- 遗留（预存在，本轮未修）：Cytoscape 两条控制台告警（`tooltip` 非法样式属性、`node:hover` 非法选择器）
  → 图谱节点实际无 tooltip / hover 效果，自 V11.8 起即有。

---

### 2026-10-16 17:00–17:40 · WorkBuddy · **V11.24「⭐ 收藏」并入单词本**

- **来由**：用户拍板做「补『加入单词本』入口」—— 这是上一轮浏览器全量验收挖出的断层：
  详情页「⭐ 收藏」写的是 `vue_demo_vocab`（一份独立旧列表），而标签页「我的收藏」的**内容**
  显示的却是单词本（`vue_vocab_words`）；`toggleVocabBook()` 在 `app.js:1516` 写得完整，
  **但 index.html 没有任何按钮调用它**。**一个概念、两套存储**，于是「点了收藏角标变、单词本不涨」。
- **修法（合并成一套，迁移存量）**：
  1. 详情页按钮改绑 `toggleVocabBook`（本就支持「操作当前查询词」），状态用 computed `inVocabBook`；
  2. 标签页角标改用 `vocabBookCount = Object.keys(vocabWords).length`（与面板内容同口径）；
  3. 标签页改名「我的收藏 ⭐」→「单词本 📚」（内容一直是单词本面板）；
  4. 删旧五件套（`vocabList`/`isInVocab`/`addToVocab`/`removeFromVocab`/`clearVocab`，
     后两个其实**从未被模板引用**，是死代码）；
  5. `vocab-module-v2.js` 新增 `migrateLegacyFavorites()`：启动时迁入旧列表，
     原键改名 `vue_demo_vocab.migrated` **留作备份不销毁**，同名词不动，迁入条数 >0 时给可关闭提示。
- **两条边界拿测试钉住**：① 形态不认识（非 JSON / 非数组）→ 返回 0 且**保留原键**，一个字都不动；
  ② 迁移走 `addToVocabBook()`（自带「已存在返 false」），**不许直接赋值** —— 否则会抹掉用户填的
  释义 / 音标 / 复习进度 / 词表归属。
- **测试**：无头 harness **16 节 exit 0**（新增第 16 节 7 组断言），暴露名字仍 **306**（删 5 加 5）。
  **假绿检验 3 次全命中**：A 角标退回旧口径 → 16.6 FAIL；B 迁移改成直接覆盖 → 16.3 四条 FAIL；
  C `inVocabBook` 退回旧口径 → 16.7 FAIL（**点一下返回 true、按钮却仍显示未加入** —— 旧 bug 的形状）。
  三次检验后 `md5sum -c` 跨文件逐字还原。
  其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
  15 个 JS `node --check`、HTML 平衡 div 348/348。
- commit **见 `git log -1`（V11.24）**，本地 commit，等用户确认后再 push。

### 2026-10-16 17:45–18:10 · WorkBuddy · **V11.25 词表导入导出 Anki / CSV（T5 收尾）**

**开工依据**：T4 全部收尾后，按用户 04:10 定下的顺序「本仓库收尾顺序：… 之后再看 T4 / T5」，
T5 是队列里唯一还没开工的编号任务。用户 17:41 指令「推送到库里去，然后进行下一步」。

**做了什么**

- **导出**（新增界面：单词本头部「📤 Anki」「📤 CSV」）—— 导出**当前范围**，
  范围名进文件名与提示条，`#deck:` 用范围名（Anki 里首次导入会自动建同名牌组）。
  两种格式都带 Anki 文件头，所以 CSV 既能给 Excel 用、也能被 Anki 吃。
- **导入**（不加新界面）—— 升级原「批量导入」解析器。这是关键判断：
  用户已经有拖拽/选文件/粘贴三条入口，再加一套「Anki 专用导入」就是第二套解析实现。
  所以做成**唯一一份** `parseVocabText`，旧 `parseWordList` 改成转发（缺模块时**显式抛错**）。

**踩到的第一个坑（自己写的回归）**：第一版把分隔符改成「整文件一个」，
结果 17.1 立刻红 —— `biology 生物学` 与 `sad,伤心的` 同文件时，第二行被读成整个词、释义丢掉。
已改回「有文件头用文件头，否则**逐行**嗅探」，即 V11.9 的老行为。
→ 教训：做兼容时**先把原有的怪写法列全**（混用分隔符、行号前缀、全角逗号…），
它们不是 bug 而是用户真实的输入习惯。

**第二个坑（测试自己写错）**：17.5 用了 `&lt;b&gt;` 这种双重转义当输入，
而真实 Anki 的 `#html:true` 导出是**字面标签** `<b>`；17.7 断言的 CSV 子串忘了音标前缀。
两处都是测试的锅，不是代码的锅 —— **测试写了错的输入，会得到一个错误的结论**。

**新增的硬规矩（已写进 AGENTS §6）**：**转义必须两边配对**。
「导出加引号」与「导入去引号」是同一个约定的两半；只写一半的后果是
「词没串、标点串了」（全角逗号被当分隔符）或「引号被 Anki 吃掉」——
都是**不报错、不白屏、机验也不会喊**的那一类。所以 17.9 的往返不变量必须两边一起钉。

**验证**：无头 **17 节 exit 0**，暴露名字 306 → **321**，关键接口 **85** 项全暴露；
假绿检验 **5 次全命中**（A 逐行分隔符 / B 标签列 / D CSV 引号 / E 空范围守卫 / F TSV 引号）；
五次撤改后 `md5sum -c` 跨文件**逐字还原**。
其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
16 个 JS `node --check`、HTML 平衡 div 350/350 / button 91/91。
- 用真实模块单独跑了一次导出，把两份文件的内容打出来逐行看过（见 VERSION_HISTORY V11.25 段）。
- commit **见 `git log -1`（V11.25）**，本地 commit，等用户确认后再 push。

### 2026-10-16 18:26–18:30 · WorkBuddy · **V11.25 已 push + 交接板状态行订正**

- 用户 18:26 确认推送。`git push origin feature/morphology-databases` → `fad67b8..0217280`。
- 推送后 `git fetch` 复核：本地 HEAD 与 `origin/feature/morphology-databases` **同为 `0217280`**，工作区干净。
- 推送前重跑了一次无头回归确认当前 HEAD 仍是绿的（**17 节 exit 0**，第 17 节输出含往返一致「往返(csv): 回来 4 个 全部一致」「往返(anki): 回来 4 个 全部一致」与空范围守卫提示），避免"commit 之后又动过代码"这类未察觉的漂移。
- 本文件「0 当前状态」的**远端状态行**由「V11.25 仅本地 commit，尚未 push」改为「已同步至 `0217280`」——
  按 18:10 那条先例：**只改状态区，历史日志条目一律不动**。
- **无代码改动**，本提交是纯文档订正。下一步等用户指派。

### 2026-10-16 18:32–18:56 · WorkBuddy · **V11.26 本地存储形态加固**

- 用户指派：编号任务已全部收尾，从三个候选里选了「修 localStorage 数据形态」。
  这正是 13:55–16:45 浏览器全量验收挖出的**第二个断层**（第一个是 V11.24 的收藏两套存储）。
- **改法**：范围和 V11.24 一样按「有几个入口」定，不按「有多少个地方可能出错」撒网 ——
  外部数据整块进状态的入口**只有三个**：`loadVocab`（localStorage 三键）、
  `syncPull`（后端响应，形态同样不归前端管）、`searchHistory`。三个一起验形态。
- **两条反向约束都写进代码注释与文档**（只做前一条会写出错误的修法）：
  ① 坏数据不许静默 → 备份 + 横幅；② 好数据不许被连坐 → 合法值原样保住，只有脏值落回默认。
  一刀切清空和静默污染同样是丢数据。
- **两个容易踩的点**：
  - `mastered` **不能**用 `!!` 归一 —— 字符串 `'false'`/`'0'` 都是真值，会把「没掌握」算成「已掌握」，
    而掌握率直接喂给报告页。改成显式 `=== true || === 1 || === 'true'`。
  - `app.js` 是 **CRLF**、其余 JS 是 **LF**（仓库现状，无 `.gitattributes`）。
    写脚本按行匹配前必须先归一换行，否则会得到「片段找不到」这种假信息 ——
    假绿检验脚本第一版就踩了（B 项被误报成「脚本过时」，实际是 `\r\n` 没对上）。
- **验证**：无头 **18 节 exit 0**，暴露名字 321 → **323**，关键接口 85 → **102**（+15 是云同步面板的点名）；
  假绿检验 **6 次全命中**并已脚本化为 `tests/_falsify_v1126.py`（改坏 → 断言必须红 → 还原 → `md5` 逐字一致）；
  其余全绿（翻译 14/14、词族 49/49、同步 16/16、编码 6/6、启动冒烟通过、16 个 JS `node --check`、
  HTML 平衡 div 351/351 / button 91/91 / span 191/191）。
- 顺手订正两处**不可复核的旧统计**：VERSION_HISTORY 里「唯一版本号 82 / 带独立章节 62」实测是 **91 / 34**；
  代码行数按写明口径重测 **29,306**（后端 16,207 —— 增量 292 行全在两个新脚本：
  `tests/_falsify_v1126.py` 165 行 + `tools/_build_v1126_evidence.py` 127 行，
  服务端四个目录与 V11.22 起完全一致，所以 `API_VERSION` 仍停在 V11.19）。
- 另生成 `outputs/v11.26-验证证据/验证证据.html`（生成器 `tools/_build_v1126_evidence.py`）：
  把这几套验证的**真实 stdout** 收成一页，7/7 通过，随时可重跑刷新。`outputs/` 已加进 `.gitignore`。
- commit **见 `git log -1`（V11.26）**，本地 commit，等用户确认后再 push。

---

### 2026-10-16 19:30 · WorkBuddy · README 整体重写 + 推送（V11.26 一并推上去）

- 用户指令：「根据现在项目目前的情况，把 README 重新再写一遍，把已添加或架构改变的东西都写进去，然后再推到仓库里」。
- **背景**：README 严重过时 —— 仍在描述已被重构掉的中文目录结构（`数据处理脚本/`、`Web服务/`、
  `前端/static旧版/`），版本停在 V11.7 并称其为「当前最新版本」，V11.8–V11.26 的功能、
  测试体系、协作机制全都没写进去。
- **改法**：按真实仓库事实整体重写，12 节 → 15 节（新增：快速开始真实流程 / 真实仓库结构 /
  前端 15 模块表 / 后端接口表 / 数据层三库 / 架构铁律 / 验证体系 / 文档索引）。
- **顺带订正的两处事实错误**：
  ① `docs/ARCHITECTURE.md` 第 4 节主库规模原写「139 万词」，查库实测
  **238 万词条 / 141 万不同词形 / 464 万关系 / 485 万分类槽**（已附复现口径），
  与 `VERSION_HISTORY.md` 的「238 万」冲突按定量真值统一；
  ② README 原技术栈写「通义千问」（V11.1 已换本地 Ollama qwen2.5）、
  许可证写「仅供学习研究」（实际是 AGPL-3.0）、相关链接指向不存在的 `项目备忘录_*.md`。
- **验证**：无代码改动；推送前复核无头 18 节 exit 0、假绿检验 6 项全命中、工作区干净。
- commit `cc730d4`（本地与远端一致）。本次 `git push` 同时把此前积压的 V11.26（`ddeb05b` /
  `c9d0027` / 两笔文档同步）一起推上 Gitee —— **V11.26 至此已在远端**。

---

### 2026-10-16 19:4x–20:3x · WorkBuddy · **V11.27 例句挖空填空**

- 用户 19:4x 说「我们进行下一步吧」，把选哪一件留给实现方。两个二阶候选是
  「例句挖空填空」与「词族学习路径进阶」。**选前者**，理由：数据已在库里
  （`words.examples` 32.7 万条，占 13.7%），后端 `/api/word/<w>/metadata` 与前端
  `WordAPI.getWordInfo()` 从 V11.3 起就取得到，缺的只是加工层 —— 而词族路径进阶要先动
  已经比较复杂的排序/词干归一，风险更高。
- **这一版的真正工作量是「原始例句不能直接用」**，不是"把字段显示出来"。
  把真库例句捞出来逐条读，得到四类问题 → 四类过滤：整段未切（**先切句再筛**）/
  不含该词（整词校验）/ 古体排印（长 s `ſ`、连字）/ 编者省略（`[…]`）。
- **"先切句再筛"是量出来的**：新写 `tests/measure_cloze_coverage.js`（真库取固定窗口各 1516 词 +
  加载真模块跑纯函数），常用词样本 **65.2% → 69.8%**、全库窗口 **24.4% → 28.3%**。
  → 顺带发现 `cloze-module.js` 第一版注释里的「44.7% / 59.2%」**没有任何脚本能复现**，
  按实测数字改正，并把口径写进文档（同 V11.26 订正旧统计的做法）。
- **机验全绿之后，读真实产物又抓到四个缺陷**（第 N 次复现「测试全绿 ≠ 结果能用」）：
  方括号补字 `[They]` / 引号被截断 / 诗句换行 ` / ` / 露骨内容。全部补成过滤规则，
  代价是可用率 0.5pp（脚本里可复现）。**这四条如果只看退出码，会一路带到用户面前。**
- **设计上守住的四条不变量**：① 确定性择优（同输入同输出，否则没法写断言）；
  ② 零题**不置 `quizFinished`** 且把「库里没可用句」与「查询失败」分开报；
  ③ 空导出**两层**守卫（调用方 + 格式层）；④ **自己的导出不许被自己导回**
  （`{{c1::word}}` 会被朴素解析读成"单词"，**不报错不白屏**）。
- **验证**：无头 harness **19 节 exit 0**，暴露名字 323 → **350**，关键接口 102 → **122**；
  假绿检验 V11.26 **6/6** + V11.27 **8/8** 全命中，撤改后 `md5` 逐字还原；
  其余全绿（翻译 14/14、词族 49/49、同步 16/16、编码 6/6、启动冒烟通过、
  **17 个** JS `node --check`、HTML 平衡 div 369/369 · button 93/93 · span 196/196 · template 9/9）。
- **服务端一行未动**（`web_service` / `data_processing` / `morpheme_processing` / `tools`
  四个数字与 V11.26 完全一致；`.py` 增量全在 `tests/`），所以 `API_VERSION` 仍停在 V11.19。
- 文档同步：`VERSION_HISTORY`（V11.27 段 + 版本统计按可复现命令重写）、
  `ARCHITECTURE`（**流 10** + 模块数/规模/例句统计）、`AGENTS`（§5 验证清单 + §6 两条新坑）、
  `README`（模块表 + 版本 + 验证体系 + 铁律 12/13/14）。
- ⚠️ **§6 新增一条踩坑记录**：`grep -E '^### .*V11\.[0-9]+'` 在含**星光平面 emoji** 的标题行上
  **返回 0**（明明匹配）—— 统计文档版本号时踩到，改用两段式管道。
- 🔴 **收尾时踩到一个真事故（已处置，记在案）**：跑假绿检验时进程被超时 **SIGTERM** 杀掉，
  `try/finally` 挡不住信号，`anki-module.js` 停在「改坏未还原」状态（少了两行守卫）。
  **而此后无头回归 19 节照样全绿** —— 「拒绝挖空卡」还有第三处实现兜着，删掉那两道没被单独钉住。
  最终是假绿检验自己报「找不到要改坏的片段」才暴露。
  处置：按脚本原文逐字还原（还原后 md5 与事故前**逐字节一致**）；给驱动器加**整体预检** +
  **SIGTERM/SIGINT 处理器**；把事后核验写进 `AGENTS.md` §5/§6。
  → **教训：会临时改写工作副本的脚本，必须同时防住「异常」和「被杀」两条退出路径。**
- commit **见 `git log -1`（V11.27）**，本地 commit，**等用户确认后再 push**。

### 2026-10-16 21:33–21:4x · WorkBuddy · **V11.27 已 push + 交接板状态行订正**

- 用户 21:33 一句话确认：「推到仓库吧」。推送前先核对工作区与领先量 —— `git status --short` 干净、
  `git rev-list --left-right --count origin/...HEAD` = **`0 1`**（只领先 1 笔、落后 0 笔，是纯 fast-forward，
  不可能覆盖远端任何东西）。
- `git push origin feature/morphology-databases` → **`5e76b74..85385b3`**（Gitee 回显正常）。
- 推送后 `git fetch` 复核：本地 HEAD 与 `origin/feature/morphology-databases` **同为 `85385b3`**，
  `--left-right --count` = **`0 0`**，工作区干净 —— 这一步是必要的，`push` 成功回显不等于远端真的收到了。
- 推送后**重跑了一次无头回归**确认当前 HEAD 仍是绿的（**19 节 exit 0**，暴露 **350** 个名字、
  **122** 项关键接口、`appVersion = V11.27`），避免「commit 之后又动过代码」这类未察觉的漂移。
- 本文件「0 当前状态」的**远端状态行**由「远端仍停在 `cc730d4`，V11.27 尚未推送」改为
  「已同步至 `85385b3`」，「一句话」摘要里的「V11.27（本地已 commit，等确认后 push）」改为
  「V11.27，已于 21:3x 推到远端」—— 按 18:10 那条先例：**只改状态区，历史日志条目一律不动**。
  ⚠️ 上一笔 V11.27 条目里那句「等用户确认后再 push」**保留不改** —— 它记录的是当时的真实状态，
  历史条目append-only。同样地，`85385b3` 的提交信息末尾那句也留在那里，不做 amend。
- **无代码改动**，本提交是纯文档订正。V11.27 至此收尾；下一步等用户指派
  （队列里只剩二阶候选「词族学习路径进阶」与 T4 ② 移动端响应式）。
- ⚠️ **订正本身又踩了一次同一个坑**：上面把「远端状态」行写成 `85385b3`，
  可这一笔订正提交一推，那行立刻变假 —— **写死哈希的自我否定已经被预先警告过**，
  还是顺手写死了。已再改一次：该行不再写死哈希，只说「已同步到 V11.27 及其后的交接板订正，
  具体哈希以 `git log` 为准」。**这是本节最后一次改这行 —— 因为不写死就不可能再过期。**
  教训：**「本节不写死哈希」不是修辞，是使这行免于过期的唯一办法。**

### 2026-10-16 22:2x · WorkBuddy · **V11.28 词根/词缀判定（T8，二阶候选收尾）**

- 用户 22:2x 说「继续」。队列里两个二阶候选只剩「词族学习路径进阶」。
  **没有直接加功能，而是先量产出** —— 于是发现这不是"功能不够"，是"结果错了"：
  `stem_of()` 把派生词缀也当词根，`happiness` 的同族词成了 `business / darkness / weakness`。
- **量化**：新写 `tests/measure_family_quality.py`（写死 40 个词，前后对照可复现），
  修前 **11/40 = 28%** 的词根混着可疑词干 → 修后 **0/40**。
- **定判据靠量不靠猜**：① 规模上限 `1400`（82 个真词根最大 1,292、词缀最小 1,451，中间是空档）；
  ② 词缀表 14 条只补 674–1394 这段（这段词缀与真词根规模分不开，如 `hood` 674 vs `phot` 1,181）。
- **⚠️ 差点犯的错**：`rules/morpheme_variant_rules.json` 是**前缀**变体表，
  `sum`/`por`/`com`/`con` 这些前缀词干**恰是真词根**，一刀切会毁掉真词族。
  加了**反向断言**钉住它 —— 并做成假绿检验项 D（把真词根误当词缀，断言必须变红）。
- **本版后端真动了**（`web_service/word_family.py`），所以 `API_VERSION` 自 V11.19 起
  **第一次递增到 V11.28**。这也是本轮文档里要改的一批"V11.19 是后端最新版"的旧表述。
- 回归：无头 **19 节** exit 0（暴露 350 → **352** 名、122 → **124** 项关键接口）；
  词族 **49 → 79 项**；假绿检验 V11.26 **6/6** + V11.27 **8/8** + V11.28 **7/7** 全命中、
  撤改后 `md5` 逐字还原；翻译 14/14、同步 16/16、编码 6/6、启动冒烟通过；17 个 JS `node --check`。
- 文档同步：VERSION_HISTORY（V11.28 段 + 版本统计改实测值）、ARCHITECTURE（流 3 补词根·词缀判定
  + 两条通用规则 + 规模数字）、AGENTS（§0/§3/§5/§6 + 两条新坑）、README（模块表 / 版本 / 验证体系 /
  6.6 节 / 铁律 15-16）、HANDOFF（本文件，状态区 + T8 卡 + 已完成表 + 本条目）。
- **本地 commit，等用户确认后再 push** —— 惯例不变。**两个二阶候选至此全部做完。**

### 2026-10-16 22:3x · WorkBuddy · **V11.28 已推送（`03a949d..8795680`）**

- 用户 22:3x 说「那继续把它推到仓库里吧」→ 推送 `feature/morphology-databases`：
  `git push` 回显 `03a949d..8795680`，随后 `git fetch` + `--left-right --count` 复核 = **`0 0`**，
  `origin/feature/morphology-databases` 指向 `8795680`，工作区干净。
- ⚠️ **推送前先 `git fetch` 再算 ahead/behind**（0 前 1 后 → 纯快进，无覆盖风险）；
  **push 回显成功 ≠ 远端真收到**，一律 `git fetch` 复核，这条是 V11.27 那次立的规矩。
- 本文件**状态区**同步：远端状态行（「V11.28 尚未推送」→「已同步到 V11.28」）、
  T8 卡状态、T8 进度行、词族质量行、「一句话」摘要，共 5 处；
  **历史日志条目一律不动**（上面 V11.28 那条里「等用户确认后再 push」保留原文）。

---

### 2026-10-16 22:4x · WorkBuddy · **V11.29 验证层加固（架构评审的可采取项）**

- 用户 22:4x：「好，就按你的结论采取更改吧，按你的评估结果。」
  → 只做量得出来、值得做的那些（P0 ①②③ + P1 ④⑤），**不做**评审里评低价值的几项。
- **先量再改**：新写 `tests/measure_ctx_surface.py`（秒级、可复现）。它当场纠正了 4 处数字
  （app.js 2,017 行 / 352 名 / 124 项 / 主库 4.26 GB + 一份 4.04 GB 备份），
  并给出**耦合的真实形状**：149 点挂 app.js vs 42 点模块↔模块 —— 这是「不搬 ref」这条结论的依据。
- 改动 5 处：① 无头回归的加载顺序改为**解析 `index.html`** + 孤儿检测；
  ② 新增 `tests/check_ctx_contract.py` + 快照 `tests/ctx_peer_contract.json`；
  ③ 关键接口 **124 → 128 项**（补 4 个跨模块名）；④ `ai-module.js` 局部 `ctx` → `actx`；
  ⑤ README §5.3「主库怎么来」+ §1.3 指针。另同步 5 份文档（README / ARCHITECTURE / AGENTS /
  VERSION_HISTORY / 本文件）与 `APP_VERSION` → V11.29（`API_VERSION` 不动）。
- ⚠️ **契约检查上线后第一件事是看它红**：改 `actx` **之前**先跑了一次 ——
  它如实报出 6 个「悬空读」（`createGain` / `currentTime` / `destination`…，exit 1），
  改名后转绿。**先看到红，才知道这条断言不是摆设。**
- **本版新增 3 项假绿检验（各自单独跑、各自 md5 逐字还原）**：
  - A 把 `index.html` 里 `app.js` 挪到 `family-module.js` 之前 → 无头 `FAIL 最后一个必须是 app.js`（exit 1）
  - B 删掉 `index.html` 里 `report-module.js` 的 `<script>` → 无头 `FAIL js/ 下这些文件没被 index.html 加载: report-module.js`（exit 1，并连带 `createReportModule is not a function`）
  - C 把提供方 `ai-module.js` 的 `switchTab` 改名 → **契约检查 FAIL（exit 1）**，
    且无头回归现在也红（`!! 模板需要但未暴露: switchTab`）—— 因为本版把这 4 个跨模块名
    补进了 128 项契约，**V11.29 之前这种改名是完全静默的**。
- 回归：无头 **19 节** exit 0（352 名 / 128 项）、ctx 契约 exit 0、翻译 14/14、词族 79/79、
  同步 16/16、编码 6/6、启动冒烟通过、17 个 JS `node --check`、22 个 py `ast`、
  假绿检验 6/6 + 8/8 + 7/7（v1128 是 5 后端 + 2 前端）。
- **本地 commit，等用户确认后再 push** —— 惯例不变。

---


### 2026-10-16 23:0x · WorkBuddy · **V11.29 已推送**

- 用户 23:0x：「好，推到仓库里头吧」→ 推送 `feature/morphology-databases`。
  `git push` 回显 `f7e076c..bc425f8`（两笔：`270c8a9` 测量工具 + `bc425f8` 验证层加固）；
  推前 `git fetch` 算 ahead/behind = `0 前 2 后` → 纯快进；推后 `git fetch` + `--left-right --count` = **`0 0`** 复核。
- 交接板**只改状态区 3 处**（远端状态行 / 「一句话」摘要 / T9 卡状态），
  历史日志 append-only（上面 V11.29 条目里「本地 commit，等用户确认后再 push」**保留原文**）。
- 远端现指向 `bc425f8`；**V11.29 至此在 Gitee 上**。队列里已无待办项。

---

### 2026-10-16 23:1x–23:5x · WorkBuddy · **V11.30 词族拉丁前缀归一（补 T3 缺口）**

- 上一步（V11.29 推送后）用户说「好的，我们继续吧」→ 查交接板队列：编号任务 T1/T4/T5/T6/T7/T8/T9
  **全部收尾**，唯一还挂着的具体事项是 **T3 卡上那条**：「`export` / `support` 在索引里没有 `port`
  词干（数据缺口）」。列为四个候选交给用户，用户选 **「词族补缺口（推荐）」**。
- **先探真因（量，不猜）**：直接查 `relations` 的词源目标 —— `export` 的上游是 `exportare`、
  `support` 是 `supportō`，**根本没有裸词根**。所以这不是"数据缺口"，是**归一化缺口**：
  `stem_of()` 只做屈折后缀收敛，不认构词前缀。
- **第一版被量死（留作反例）**：写 `tests/measure_family_prefix_gap.py` 先量 ——
  56 前缀「纯字符串剥离」+「剩下的东西在库里」→ **43,619 对 / 36,689 词（9.20%）**被牵走，
  凭空多出词根 `mun`（+768，如 `autoimmune` / `anticommunism`）、把 `counter*` 全吸走的
  `unter`（+754）、`tomy`（+321）。换成「剥完的形态得是语料承认的 target」也只是降到
  33,189 对 / 7.46%；加三层护栏（只处理无族词 + 全字母 + 词根规模 ≥20）后仍是
  `adespota → spot`、`africa → ric`、`acadia → cad`。**根因**：拿"字符串上像"当证据，
  而 `relations` 里没有剥离出的那个父节点。→ **整版否决**（脚本保留 `--mode strip` 供对比）。
- **改成三条硬判据后收口**：① 剥的前缀必须是**数据承认的构词前缀**（定表 **17** 条）；
  ② **对齐**（`word.startswith(p) and word[len(p):].startswith(stem)`）；③ **词根自身不许是前缀形式**
  （否则 `expert` 会被挂到 `per`(699)）。另：词根规模须 ≥ `PREFIX_ROOT_MIN=20`、≤ `MAX_ROOT_FAMILY`、
  不在 `AFFIX_STEMS` —— **不新造词根**。`sup` 是唯一保留的同化形（`support` 需要它）。
- **落点**：`web_service/word_family.py` +174 行（`PREFIX_STEMS` / `PREFIX_LIKE` / `PREFIX_ROOT_MIN`
  / `_stem_norm` / `_prefix_variants_norm` / `prefix_variants` / `prefix_link_ok` / `_add_prefix_links`）；
  `build_index()` 加第二遍（UNIQUE `(stem, word)` 索引 + `INSERT OR IGNORE`，**规模按第一遍算**保确定性，
  第一遍写路径未改）；`get_roots()` 并入索引派生词根（**单一来源**：查询侧只读不重算）。
- **重建索引**（44.6s）：**888,220 → 893,365 对**（净增 **5,145** / 影响 **5,113** 词 / **1,116** 词根），
  `port` 族 **191 → 235**。**无副作用已证**：边集差 `旧 − 新 = 0`（第一遍未动）；
  V11.28 质量测量仍 **0/40 (0%)**；`happiness` / `portable` 输出未变。
- 回归：无头 **19 节** exit 0（352 名 / 128 项 / 无孤儿）、ctx 契约 exit 0、翻译 14/14、
  词族 **101/101**、同步 16/16、编码 6/6、启动冒烟通过、17 个 JS `node --check`、**50 个 py `ast`**（web_service / tests / tools / data_processing / morpheme_processing 递归）；
  假绿检验 6/6 + 8/8 + 7/7 + **新 7/7**（v1130 含 2 项反向约束）。
- ⚠️ **收尾跑回归时抓到「验证层自身的时区缺陷」（不是产品 bug）**：无头脚本用
  `new Date().toISOString().slice(0,10)`（**UTC**）造日期，前端 `getTodayStr()` 用**本地日期** ——
  东八区 00:00–08:00 两者差一天，注入的数据在应用眼里全是「昨天」，**第 15 节整段误红**
  （本次收尾就是 00:02 跑的，14 条断言 FAIL；同一份代码 23:0x 跑是绿的）。
  已加同口径助手 `isoLocal()` 改掉 5 处（**不动任何断言的期望值**，只把「喂进去的日期怎么算」改对），
  改完 exit 0。教训已记进 AGENTS §6：**验证脚本的时间口径必须与被测代码一致，
  而且这类缺陷只在半夜现形 —— 凌晨看到一片红，先怀疑时区。**
- 文档同步：README / ARCHITECTURE / VERSION_HISTORY / AGENTS / 本文件；`APP_VERSION` → V11.30、
  `API_VERSION` → V11.30。
- ⚠️ **HANDOFF.md 两个换行坑（都已记进 AGENTS §6）**：
  ① 该文件 CRLF 1,355 行 + **裸 LF 72 行**，用 `split('\r\n')` 读只得 1,356 段、那 72 行被静默并进
  相邻段 → 锚点 `## 6. 任务卡模板` 报成"不存在"（**假信息**）。改用 `split('\n')` + 插入行补 `\r`。
  ② 插行时一度写成 `\r\r\n`（游离 CR + CRLF），于是 **`git diff` 把整份 1,427 行的文件报成全改**
  （`1406 增 / 1357 删`），真正的改动只有 `61 / 12` —— 本仓库 `core.autocrlf=true`，**文件里只要有
  不成对的 CR，git 就对整个文件放弃 CRLF→LF 归一**。对照实验坐实：干净副本里只注入 1 个游离 CR，
  diff 立刻 `61 / 12` → `2871 / 1347`，还原即复原。修法：整体 `replace(b'\r\r\n', b'\r\n')`
  后断言 `loneCR == 0`。
- ⚠️ **自查抓到一处「自己写下的不可复现数字」**：文档一度把「第一版翻车」记成
  `63,231 对 / 11.79% / 头号假词根 jan +2,677` —— 可那是测量脚本**第一个版本**的产物，
  脚本改成现在这版后**这三个数一个都跑不出来**（现脚本 `--mode strip` 实测是
  43,619 对 / 36,689 词 = 9.20%，头号假词根 `mun` +768）。已按实测**全面订正**五份文档
  （README / ARCHITECTURE / VERSION_HISTORY / AGENTS / 本文件）＋测量脚本自己的说明，
  并把「**数字随索引状态变化**」这条前提写进脚本（`chain` 候选数与库无关；
  `strip` 与「去重后净新增」要读 `family_stems`，索引重建后再跑会变小）。
  —— 与 V11.27 那两条同源：**「实测过」的数字，先有能重跑的命令再写。**
- **本地 commit，等用户确认后再 push** —— 惯例不变。

---

### 2026-10-17 00:1x · WorkBuddy · **V11.30 已推送（`3421e80..0006488`）**

- 用户令「推送到仓库里头去」→ `git push origin feature/morphology-databases`，回显 `3421e80..0006488`（42 objects 量级，快进）。
- `git fetch` + `git rev-list --left-right --count origin/feature/morphology-databases...HEAD`
  = **`0 0`** 复核通过（**push 回显成功 ≠ 远端真收到**，故必须复核）。远端 HEAD 现指向本批末笔。
- 本批两笔：`27bf466`（V11.30 主改动，词族拉丁前缀归一，12 文件 +964/−70）+
  `0006488`（AGENTS §6 行尾坑现状注）。
- 本文件状态区已同步：「远端状态」行、「一句话」末句。**上面 V11.30 那条日志里
  「本地 commit，等用户确认后再 push」保留原文**（它记录的是当时的真实状态，append-only）。

---

### 2026-10-17 00:1x–00:3x · WorkBuddy · **T2 定题：图谱边缘样式（只读排查，未改业务代码）**

- **来由**：用户问「T2 主要工作是什么」→ 查证后确认 **T2 从来没有内容**：原卡只有「归属 / 状态 / 约束」三行，
  它是「T1 之后发现的零星渲染问题归入 T2」的**收容筐**，而输入池（T1 的「仍需人眼」列）已被 10-16 的
  浏览器全量验收吃完 → **一张空卡**。用户遂拍板：**用「图谱的两条控制台告警」给 T2 定题**。
- **结论（真实浏览器 + cytoscape 3.28.1 源码双证）**：告警**不是 2 条而是每次建图 5 条**
  （`tooltip` ×2、`cursor: pointer` ×1、`node:hover` / `edge:hover` 各 1）；`tooltip` 在
  整个 3.28.1 bundle 里出现 **0** 次，支持的伪类表里**也没有** `hover`。
- ⚠️ **比告警严重得多的是「静默降级」**：cytoscape 对非法选择器**不忽略**，而是**砍成只剩类型部分** →
  `edge:hover` 等同 `edge`、**命中所有边** → 排在 `edge{1.2,0.35}` / `.highlighted` / `.dimmed-edge`
  **之后**的 `edge:hover{width:3,opacity:1}` 把它们全盖掉。浏览器实测三态
  （默认 / `.highlighted` / `.dimmed-edge`）**全是 width 3 / opacity 1**；删掉两块才是
  `1.2/0.35`、`2.5/1`、`1.2/0.1` → **「边默认淡化」与「边聚焦淡化」两个设计从 V11.7 起从未生效**，
  导出 PNG 同样受影响。判据（不用浏览器）：`cy.$('#a').is('node:hover') === true`。
- **机验为什么照不出来**：无头回归用的是 cytoscape **桩**（`cyStub`），**从不解析样式表** ——
  19 节全绿。已把这条写进 `AGENTS.md` §6 踩坑表。
- **交付**：T2 卡补齐（目标 / 背景 / 实测结论 / 修法 / 6 项验收清单 / 完成标准 / 给实现者的提醒），
  并新增一段**可直接贴给 CodeBuddy 的开工指令**。**本卡归属仍是 VS Code + CodeBuddy**（用户选定）。
- **本次只读**：未改任何业务代码、未动版本号（纯交接文档更新）。一次性探针用后即删，工作区干净。

### 2026-10-17 01:0x · V11.31 —— T2 收尾：图谱悬停提示与边样式（**归属改回 WorkBuddy**）

- **归属变更**：2026-10-17 00:1x 用户先拍板「交给 VS Code + CodeBuddy」（卡已写全，`36efd1d`），
  同一晚 01:0x 用户令「先把推送到仓库之后，后面就改回 workbuddy 完成」→ **T2 改由 WorkBuddy 实现并做完**。
  推送那一步已先执行：`72bf193..36efd1d`，`git fetch` + `--left-right --count` = **`0 0`** 复核通过。
- **改了 2 个业务文件**（符合 T2 卡的约束）：`frontend/vue_latest/js/graph-module.js` +
  `frontend/vue_latest/css/style.css`。另加 2 个测试脚本 + 无头 harness 的第 20 节。
- 🔴 **实测补充（把 00:1x 那次量到的数字订正）**：交接板原记「两条告警」，
  真实浏览器量的是 **5 条样式类告警**；再算上 cytoscape 对自定义 `wheelSensitivity` 的提示，
  **完整建图一次是 6 条** —— 也就是说「现状 5 条」应读作「样式类 5 条」，此前漏记的是第 3 条 `cursor`。
- **修完的实测（同一探针前后对照）**：样式类告警 **5 → 0**；边三态 **1.2/0.35、2.5/1、1.2/0.1**
  （修复前三态一律是 3 / 1）；节点悬停 `border-width` 0 → **2**、`z-index` 10000；
  悬停提示与光标反馈**真的有**了（此前 `tooltip` 是死配置、`cursor` 从未生效）。
- **自己踩的两个坑（已写进 AGENTS §6）**：① 节点悬停的 `z-index` 写成 1000 会把中心词从 9999
  **压下去**（cytoscape 同特异度时**后写的规则整体获胜**）；② **边没有 `position()`**（只有 `midpoint()`），
  第一版拿不到坐标就 `return`，结果**悬停边时提示根本不更新** —— 现在文案先写、定位退让。
- **顺手修掉一条同类潜伏**：`ctx.cy.on('mouseleave', …)` —— cytoscape **没有 `mouseleave` 事件**
  （bundle 里 0 次），那段鱼眼复位**从来没触发过**，改用容器上的 DOM `mouseleave`。
- **新增「唯一的机器防线」**：无头回归**第 20 节**（样式表属性名 + 伪类白名单；白名单
  **不许手抄**，用 `tests/extract_cy_style_whitelist.py` 从同一版本 bundle 提取：
  属性 152 + 箭头属性 16 + 别名 8 + 伪类 29）。因为机验用的是 cytoscape **桩**，
  **从不解析样式表** —— 这毛病藏了几个版本、19 节全绿也照不出。
- **验证**：无头 **20 节** exit 0（352 名 / 128 项 / 无孤儿）；ctx 契约 exit 0；
  翻译 14/14、词族 101/101、同步 16/16、编码 6/6、启动冒烟通过；17 个 JS `node --check`、
  50 个 py `ast`；**假绿检验 6/6 + 8/8 + 7/7 + 7/7 + 6/6**，全部 md5 逐字还原、无残留。
- **留着没动的一条**：`wheelSensitivity: 0.2` 换来的 cytoscape 提示 —— 是我们**主动设的值**、不是 bug；
  要彻底清零就得改回默认缩放手感，属于 UX 取舍，**已向用户说明，等他定**。
- **版本**：`APP_VERSION` → V11.31；**`API_VERSION` 仍 V11.30**（后端一行没动）。
- ⚠️ **观感变化（务必先跟用户说）**：边会从「又粗又不透明」变成「又细又淡」，
  且点节点后其他边**开始真的淡化**。这是本意（代码注释里一直这么写），但和一直以来看到的样子不同。

---

### 2026-10-17 05:1x · WorkBuddy · **V11.31 已推送（`36efd1d..8422c4b`）**

- 用户令「配送过去的吧」（＝推送）→ 执行 `git push origin feature/morphology-databases`，
  回显 `36efd1d..8422c4b`；随后 `git fetch` + `git rev-list --left-right --count` = **`0 0`** 复核通过，
  远端 HEAD = `8422c4b`，`git status` 干净。
- **本节只改「0 当前状态」的同步行**（`远端状态` / `一句话` 里的「远端最新」 / `当前占用` 的去留措辞）；
  上一条 V11.31 日志里那句「本地 commit、等用户确认」**保留原文不动**（append-only，它记录当时的真实状态）。
- 至此 **T2 全流程闭环**：定题（`36efd1d`）→ 实现（`8422c4b`）→ 推送，三项任务卡里已无留置项。

---

### 2026-10-17 05:1x · WorkBuddy · **交接板同步提交亦已推送（`8422c4b..c48ef6c`）**

- 用户令「推进仓库，把我们的内容推进仓库」→ 把上面那笔**交接板状态区同步提交**（`c48ef6c`）也推上去，
  `git push` 回显 `8422c4b..c48ef6c`，`git fetch` + `--left-right --count` = **`0 0`**，`git status` 干净，
  远端 HEAD = `c48ef6c`。
- 本节只同步「0 当前状态」的**远端状态行**与**当前占用**（把这次推送补记进去）；历史日志 append-only。
- **至此本地与远端完全一致（`0 0`），队列里已无留置项** —— 待用户指派下一步。

---

### 2026-10-17 05:3x · WorkBuddy · **T4 ② 移动端响应式 6 项：用户拍板「搁置」（记档，不开发）**

- 用户原话：「**把 T4 ② 移动端响应式 6 项写入工作日志或者备忘录，我们暂时不开发这个功能，
  功能完善后再考虑这个问题。**」→ 本轮**只做记档**，不写任何业务代码、不动版本号。
- **决定**：`⏳ 待拍板` → `⏸ 已搁置`。理由不是「做不了」，而是**环境决定**：现阶段只在桌面用；
  桌面端功能不受影响，所以它**不计入缺陷**。
- **记档落点（有意只留两处，避免两份清单各自漂移）**：
  - `docs/V10_LOST_FUNCTIONS.md` = **权威清单**。第 4 节「待你拍板」表的 ② 行改成 `⏸ 已搁置` +
    补齐了归档侧实测（`responsive.css` **300 行 / 4 条媒体查询**的四个阈值），第 6 节「建议的下一步」
    第 3 条同样改记搁置。**6 个函数名只在这里列，其他文件不复制。**
  - `docs/HANDOFF.md`「2 待办队列」T4 卡 = **状态与复活条件**。写明 6 项是什么、现状差距、
    **复活条件（用户明确要在手机/平板上用）**、以及届时「**先读 V10_LOST_FUNCTIONS.md 第 5 节，
    别照抄归档实现**」（旧版 `document.getElementById().innerHTML` 与 Vue 响应式冲突）。
  - 「0 当前状态」的 `T4 后续` 行与两处开工提示句同步成「已搁置」。
- **现状差距（2026-10-17 实测，两条都可复现）**：
  - 归档 `archive/static_old/css/responsive.css` = 300 行 / **4 条** `@media`
    （`max-width:1024` 平板、`max-height:580px + orientation:landscape` 横屏矮屏、
    `max-width:640` 手机、`max-width:480` 小屏）—— `grep -n "@media" archive/static_old/css/responsive.css`；
  - 现版前端 = **1 条**（`frontend/vue_latest/css/style.css:2331` 的 `@media (max-width:900px)`，
    只把 `main-container` 改成竖排）—— `grep -rn "@media" frontend/vue_latest/css/`。
  - 6 个归档函数的实现位置：`archive/static_old/js/layout-utils.js:205–320`。
- **不影响队列判定**：未开工的编号任务本来就为 **0**，本条只是把一个长期挂着的「待拍板」显式关掉。

---


## 6. 任务卡模板（复制用）

```
### Tn · 标题

- **归属**：WorkBuddy / VS Code + CodeBuddy / 未定
- **状态**：待领 / 进行中 / 阻塞中（原因） / 完成
- **涉及文件**：
- **目标**：
- **验收清单**：
- **完成标准**：
```
