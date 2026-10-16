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
| 版本 | **V11.15** |
| 分支 | `feature/morphology-databases`（仓库默认分支；`main` 只有 LICENSE，**永不改动**） |
| HEAD | 以 `git log -1` 为准（写死哈希必然过时；当前主线 V11.15 词族后端） |
| 后端状态 | 同步回归 16/16、词族回归 28/28；`VOCAB_SYNC_AVAILABLE: True`、`WORD_FAMILY_AVAILABLE: True` |
| 前端状态 | **V11.8～V11.14 新增的所有 UI 都没在浏览器里跑过**（曲线 / 测验 / 报告 / 词表 / 导入 / 同步面板） |
| 当前占用 | 无 |
| T1 进度 | **机验部分已全绿**（详见 T1「发现的问题」）；剩余**浏览器实机渲染与交互**未做 |
| 词族索引 | **已构建**（`data/word_family.db`，52MB，19.2 万词干 / 88.8 万对）。该文件在 `data/` 下、已被 gitignore，**本机已有，无需重跑**；换机器或删库后才需要 `python web_service/word_family.py --build`（约 100 秒） |
| 架构文档 | `docs/ARCHITECTURE.md`（模块边界 / 数据流 / 禁止事项，2026-10-16 建立并核对过代码） |
| 代码清理 | **2026-10-16 已归档**：`archive/`（static_old 1.24 万行 + query_engine 0.24 万行 + 旧入口 app.py）+ 删 app.js.v116.bak。仓库 4.0 万 → **2.5 万行**。清理后三套回归全绿（前端无头 / 同步 16 项 / 词族 28 项） |

**一句话**：功能代码写完了也做了无浏览器回归，但**没被人眼看过**。下一步第一优先级是实机验证。

### 处理顺序（用户 2026-10-16 04:10 定）

**先把本仓库（词汇智能体）做完，再动「科研助手智能体」。**
科研助手那边代码已写完，等这边收尾后再开局；开局方式已经备好：
`python tools/init_collab.py --target <科研助手仓库> --name "科研助手智能体" --branch <分支>`
（需要先拿到它的仓库路径）。

本仓库的收尾顺序：**T1（浏览器实机）→ T6（词族前端 UI）→ 再看 T4 / T5**。

---

## 📌 明天开工：直接把这段贴给 VS Code 里的 CodeBuddy

> 下面这段是**可直接复制粘贴**的开工指令，已经把上下文压到最小（它会自动读 `AGENTS.md`）。
> 一次只做一件事：**先 T1 收尾（浏览器看），再 T6（词族前端）**。别一次全领。

```
读 AGENTS.md 和 docs/HANDOFF.md。分支 feature/morphology-databases，不要动 main。
不要通读代码，只读 AGENTS.md 里指定的文档段落。

本次只做 T1 收尾：浏览器实机验证，只读不改。

准备（务必按顺序）：
1. cd f:/etymology-rag/web_service
2. & f:/etymology-rag/venv_rag/Scripts/python.exe web_api.py --db ../data/unified_db/vocabulary.db --port 5000
3. 先 curl http://localhost:5000/api/stats 确认 version 是 V11.15
   —— 端口上很可能有旧进程残留，不确认会拿旧版本当新版本验收
4. 打开 http://localhost:5000 并开 F12 控制台，任何红色报错都记下来

按 HANDOFF.md 里 T1 的 6 项验收清单逐条给结论，格式：
「通过 / 异常 + 具体现象 + F12 报错原文」。
发现的问题只记录到 HANDOFF.md 的「发现的问题」，不要改业务代码。

做完再领 T6。每次只改 1-2 个文件。
```

**T1 做完后领 T6（词族前端 UI）**，指令：

```
领 docs/HANDOFF.md 的 T6：新建 frontend/vue_latest/js/family-module.js。
后端已就绪，接口在 HANDOFF.md 的 T6 卡片里。
硬约束：不要塞进 app.js；script 放在 report-module.js 之后、app.js 之前；
不用 ES Module。索引未建时接口返回 503，前端必须优雅降级。
改完在浏览器里看一眼，别只靠推断。
```

---

## 1. 锁（防止两边同时改同一批文件）

开工前在这里登记，收工后删掉。同一批文件同一时间只允许一方持有。

| 文件 / 目录 | 占用方 | 用途 | 登记时间 |
|---|---|---|---|
| （空） | | | |

> CodeBuddy 已于 2026-10-16 03:00 完成 T1 的**只读机验部分**并释放（未改任何代码）。
> T1 剩余部分（浏览器实机渲染/交互/F12）**无人占用，待领**。
>
> ⚠️ **本文件（HANDOFF.md）本身也要登记锁。** 唯一例外是第 5 节的交接日志——它只追加，天然安全。
> 2026-10-16 发生过：CodeBuddy 改本文件的同时 WorkBuddy 也在改，靠 `git diff` 才发现的。
> 运气好没冲掉，但这是靠运气。

---

## 2. 待办队列（按优先级）

### T1 · 浏览器实机验证 — **当前最高优先级**

- **归属**：VS Code + CodeBuddy
- **状态**：待领
- **涉及文件**：**只读，不要改**。发现问题只记录到本节下方「发现的问题」。
- **目标**：确认 V11.8～V11.14 新增的 6 处 UI 真的能渲染、能交互。
- **准备**：
  ```powershell
  cd f:/etymology-rag/web_service
  & f:/etymology-rag/venv_rag/Scripts/python.exe web_api.py --db <path>/vocabulary.db --port 5000
  ```
  打开 http://localhost:5000 ，**同时开 F12 控制台**，任何红色报错都要记下来。
- **验收清单**（6 项全要有结论）：
  1. 单词本 → 📈 学习曲线：SVG 是否真的画出两条线（不复习 / 间隔复习），X 轴刻度、复习点标记是否正常
  2. 单词本 → 🎯 测验：能否出题、选项对错高亮、成绩单统计是否正确
  3. 单词本 → 报告：总览 / 近 7 天趋势 / 难词 TOP10 / 记忆强度分布 / 进度预测，有没有错位或空白
  4. 词表（Deck）切换下拉：切表后新词、复习、进度是否跟着变
  5. txt 导入：拖一个 UTF-8 的和一个 **GBK 记事本存的文件**，看识别词数与中文是否乱码
  6. 同步面板：注册 / 登录 / 显示同步状态（后端没起时应该显示"同步不可用"而不是崩）
- **完成标准**：6 项逐条给出「通过 / 异常+具体现象」，填写「发现的问题」。
- **发现的问题**：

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

### T2 · UI 细节微调

- **归属**：VS Code + CodeBuddy
- **状态**：**阻塞中** —— 依赖 T1 的结论，先验证再改
- **约束**：一次只改 1～2 个文件，改完立刻在浏览器看效果再继续。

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

---

### T6 · 词族前端 UI（family-module.js）— **新，待领**

- **归属**：WorkBuddy（一次性生成模块）或 VS Code + CodeBuddy —— 谁领都行，领了在「1 锁」登记
- **状态**：待领（后端已就绪，随时可接）
- **涉及文件**：新建 `frontend/vue_latest/js/family-module.js`；`index.html` 追加 `<script>`
  （**放在 report-module.js 之后、app.js 之前**）+ 一个子页；`css/style.css` 追加 V11.15 块
  （**不要塞进 app.js**，见 AGENTS.md 硬约束 #4）
- **可用的后端接口**：
  ```
  GET /api/word-family/status                  -> {ready, stems, pairs, db}
  GET /api/word-family/<word>?limit=20         -> {word, roots:[...], members:[{word,phonetic,meaning,shared,score}]}
  GET /api/word-family/<word>/roots            -> {word, roots:[...]}
  ```
  索引未建时返回 **503** + `hint`，前端要**优雅降级**（显示"词族索引未构建"而不是崩）。
- **验收清单**：
  1. 查一个词能列出同族词，点任一词可跳转查询
  2. 「一键加入当前词表」能把整族词批量加进 vocabWords（复用 `addToVocabBook`）
  3. 未建索引时显示提示，页面不崩
  4. 浏览器实机看一眼（曲线之外的第二处 UI）
- **注意**：`/api/word-family/status` 的 `ready` 为 false 时不要发第二个请求。

### T4 · 盘点 V10 丢失的 126 个函数

- **归属**：WorkBuddy（纯分析，不改代码）
- **状态**：待领
- **背景**：`archive/static_old/js/`（已归档，原 frontend/static_old）有 126 个函数在 Vue 版里没有对应实现，
  集中在 quiz-*（刷题）、report-advice（学习报告/记忆强度/遗忘预测）、wordbook 进阶三簇，
  对应 main 分支历史提交 `abe8978`「V10.58.0 记忆曲线进阶完整版」。
  V11.12～V11.14 已经把其中一部分用新方式重做了（SM-2、测验、报告）。
- **产出**：一份清单，标明「已用新方式覆盖 / 值得补 / 不值得补」。

---

### T5 · 词表导入导出（Anki / CSV）

- **归属**：未定
- **状态**：低优先级
- **目标**：能导出 Anki 可导入的格式，也能从 Anki 导出文件导入。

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
