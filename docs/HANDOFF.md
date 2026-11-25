# 交接板（HANDOFF）

> ## 🧊 冻结标记（2026-10-24）
>
> 本仓库自 **V11.121**（`d7fe486`）起 **冻结开发**：不加功能、不改代码。
> 冻结范围 = 这份**桌面主项目代码**（Windows 打包 + 后端 API）整体。
>
> 后续要做的 **安卓版**：**另立工程**，不在本仓库里改这份代码。需要数据时走现有
> `API_VERSION = V11.118` 的接口 —— 接口本身也不再扩展，缺的东西在新工程里补。
>
> 冻结时的事实（别再往上加）：`APP_VERSION` = V11.121、`API_VERSION` = V11.118（第三十三次分开、
> 第八十四次）、规模 **116,491** 行、交付三件 `Setup 17,369,176 c34da20c` /
> `msix 19,473,135 6afd64d2` / `withdata 934,774,998 e17fb51a`、64 套守卫 0 红。
>
> **要重新开工**：先在这里写一行「解冻」记录（谁、什么时候、为什么），再动代码。
>
> **🧊→🔓 解冻记录（2026-11-25，WorkBuddy）**：应开发者要求，开始「词汇智能体功能扩展」
> 计划（计划书 `docs/VOCAB_AGENT_ROADMAP.md`，三档 8 功能点）。本轮只做**一档**
> （复用现有 9 库、零新数据：①词族树可视化 ②语义关系全景+最短路径 ③词源时间线）。
> 后端动则 `API_VERSION` 按规则 bump；新增路由/模块后重生成码图与架构图。
>
> **🧊→🔓 解冻记录（2026-11-25，WorkBuddy · V11.133）**：只为**修一条 known debt** 动生产
> 代码 —— V11.132 的并发普查把 `collocation._RE_CACHE` 登记成「无上限」：它是模块级
> `{}`，键是中心词与每条搭配词，查过的词越多涨得越高，长跑进程只涨不落。改法是把缓存
> 从裸露的模块级容器换成 `functools.lru_cache(maxsize=1024)`：同一个 `phrase` 仍然只编译
> 一次、并发下仍是同一个正则对象，只是满了会淘汰（代价 = 偶尔重编译一次，微秒级）。
> **不动任何接口、不改任何返回字段** → `API_VERSION` 仍停在 V11.126，只跟 `APP_VERSION`。
> 连带改测试侧：`check_concurrency` §1 的登记表里不再有它（缓存不再是可见的模块级容器），
> 新增一条 §1b 认「`functools.cache` / `lru_cache(maxsize=None)` 这种看不见但同样无上限」
> 的写法，§3 改成直接量 `cache_info()` 的上限。

> **🔓 解冻记录（2026-11-26，V11.134）**：按 `CODE-REVIEW-2026-11-26.md` 修 P0/P1/P2 ——
> 数据重建两个污染源（OEWN 词级指针只解码 target、kaikki 语言正则漏 `#Lang`）、后端
> 图谱参数/上限与连接/坏输入、SDD 契约 diff 与磁盘审计、前端翻译换词票据。同步升
> `APP_VERSION` = `API_VERSION` = V11.134（后端真改了），并重生成 codegraph 与架构图。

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
| 版本 | **V11.134**（`APP_VERSION` = `API_VERSION` = V11.134，第九十七次同步，本版按 CODE-REVIEW 修数据/后端/SDD/前端）—— 上一版 V11.133（`APP_VERSION` = V11.133、`API_VERSION` 仍停在 **V11.126**，第九十六次、本版只动 tests 与 `web_service/collocation.py` 的一处缓存 —— **守卫的「结论出口」补上最后一个环 + 还掉一条 known debt**：① **S5 只审「有 `__main__` 块」的那 66 个**，`check_us_syllables` / `check_version_sync` 走的是**模块级** `sys.exit(...)` → 一个判据都没有（换成 `print` 跑到文件末尾就是 rc=0；`sys.exit(0)` 更糟：判据红成一片也是 rc=0）。`check_skip_contract` 加 **S6**（每个 `check_*.py` 必须落进「`__main__` 交给 `sys.exit(main())`」或「顶层 `sys.exit(...)`」之一）/ **S7**（顶层出口的**实参不许是常量**，`sys.exit(int('0'))` 也算）—— `if FAIL: sys.exit(1)` 这种早退要判红（成功路径跑到文件末尾、退出码恒 0），所以判据抽成纯函数 `classify()` 才喂得到自测；靶子 4 → **6 前向 + 1 反向全 HIT**。② `collocation._RE_CACHE`（模块级无上限 dict，键 = 中心词与每条搭配词，长跑只涨不落）→ `functools.lru_cache(maxsize=1024)`，**本版唯一改动的生产代码**、接口零变化；`check_concurrency` §1 登记表撤掉它（容器已不存在），新增 **§1b** 专抓 `functools.cache` / `lru_cache(maxsize=None)`（状态藏在装饰器闭包里，§1 的普查看不见 = 看不见的无界缓存），§3 后置断言改读 `cache_info()`（maxsize 1024 / currsize 8 / 8 线程 × 60 轮 hits 3,832）；靶子 4 → **5 前向 + 1 反向全 HIT**；夹具冒烟 **33 条 / 69 项非空覆盖与基线逐项一致**。上一版 **V11.132**（`APP_VERSION` = V11.132、`API_VERSION` 仍停在 **V11.126**，第九十五次、本版只动 tests —— **修的是"结论可信不可信"**：① 分类器三条误判（`check_translate_ledger` §5 故意抛 `guard-boom` 被记成 CRASH / 6 个守卫用 `x` 打失败项却只认 `✗` / `rc=2` 能掩护真红）；② `check_translate_ledger` §7 整节因为钉死 `web_api.py` 而静默失效（视图早搬进 `routes/translate.py`）；③ 9 条红改判「本机没数据」：`ok_if` / `check_if` + 整条 rc=2，`check_db_switch` 同处理（99 项里 98 项照跑）；④ 新增 `check_skip_contract.py` （声明跑不了就必须 rc=2，且不许 `return 0`）。本机 81 个守卫 **PASS 51 / SKIP 8 / NODATA 22 / FAIL 0 / CRASH 0 / LIE 0**。**V11.130 当时**：**修的是"自证系统"本身**：① **7 个 JS 守卫从 V11.128 起就是死的** —— `utils.js` 是立即执行的 IIFE，V11.128 加的 `Vue.ref(getTodayStr())` 在加载期就跑，而那 7 个守卫的 vm 沙盒里只有 `{window, console}` → `ReferenceError`、在第一个断言前退出、输出 `0 PASS`。根因是**桩有 5 份**（headless 一份 + 4 个守卫各一份只有 `computed` 的 + 7 个一份没有），合并成 `_vue_stub.js` + `_js_sandbox.js` 后 **207 项断言复活**；② **靶子会弄脏工作区** —— "改回"排在异常之后没 `try/finally`，`_falsify_graph_full` 把 `fullNetworkMaxDepth` 永久留在 `3`（V11.98 改成 2 的），6 个靶子还原时把 CRLF 冲成 LF；统一到 `_falsify_io`（原始字节还原 + AnchorMissing + atexit/SIGTERM 兜底 + verify_restored）；新增 `check_js_guard_boot.py` **11 项**、`check_falsify_hygiene.py` **16 项**，假绿各 **3/3** / **5/5**；③ 盘出来又顺手做完的三条 —— `_falsify_v1175` 的 5 个锚点重定位（V11.87 把关键词压成一行、`len(flat)` 92→95、`len(et_meta)` 3→4，靶子还在按老排版找）后 **7/7**，`check_ecdict` 缺库从「`return 1` 但一句话不说」改成 `rc=2` + 当场打理由，新增 `tests/run_all_guards.py` 统一入口（**PASS / SKIP / NODATA / FAIL / CRASH / LIE / TIMEOUT**；`LIE` = 退出码 0 却打了 `✗`，`CRASH` 与 `FAIL` 靠输出里有没有 traceback 分开 —— Python 未捕获异常也退 1，只看退出码永远分不开）+ 它的假绿 **5 前向 + 1 反向全 HIT**；遗留 `tests/test_vocabulary_db.py` 挪回 `archive/query_engine/`（模块 `ff23943` 就搬在那儿，归档只做了一半）。本机全量扫 **80 个守卫**：`python tests/run_all_guards.py`。上一版 **V11.129**（`APP_VERSION` = V11.129、`API_VERSION` 仍停在 **V11.126**，第九十二次、本版只动前端与 tests —— **两项「写好了却没用」的修正**：① 五个 `xxxMatchesWord`（ECDICT / 美式读音 / 词网 / 搭配 / 共现）接到渲染上 —— 这些 computed 早就写好、无头测试也逐条验过取值，模板里却**一次没引用**，于是查 `run` 时先看到 `go` 的释义与「run 的过去式是 go」这种假屈折；接法是 `<template v-else-if="xxxMatchesWord">` **只罩内容与空态**，`v-if="xxxError"` 留在门外**前方**（请求失败是当前请求的事实，不能跟旧数据一起藏；门若夹在中间 `v-else-if` 链就断），五处后端响应顶层都带 `word` 且回显请求词，不会出现门永远关着的假空白；② 删掉 **68 处**从来没生效过的 `font-size` —— 全局 `button` 与 `input, textarea, select` 各有一条 14px `!important`，任何不带 `!important` 的局部字号都被压掉（按钮类 43 + 输入类 25，值 11px~18px 不等，渲染一律 14px），删除**零视觉变化**，留着只会让人改了字号以为缓存没刷；顺手修 `template_tags()` 的撇号缺陷（文本里任意位置的 `'` 都被当引号开头 → 标签只解出 **854 / 2,825**，12.4 万字节之后的标签全丢；类名集合**碰巧不变** 734 / 734，所以 §1 一直绿，坏的是**类名 → 宿主标签**映射）。新增 `check_frontend_word_gate.py` **19 项**（门唯一 / 内容条件全在门内 / error 在门外前方 / 模块真导出 + 三个变异体自证）、`check_frontend_styles.py` **§6（14 → 19 项）**、假绿 `_falsify_frontend_opt.py` **10/10**。上一版 **V11.128**（`APP_VERSION` = V11.128、`API_VERSION` 仍停在 **V11.126**，第九十一次、本版只动前端与工具链 —— **四项细节优化**：① `.etymology-story-btn` 补齐自足样式并删掉三个不存在的 `btn*` 类；② `v-press` 指令让 46 个可点击 div/span 键盘可达；③ `getDailyPlan`/`getStudyReport`/`getVocabStats` 改 `Vue.computed`（模板 60 处调用点不动，跨天由 `todayRef` 信号刷新）；④ 12 个模块 18 处 `fetch` 收口到 `api.js` 的 `Http`，`unique_exit:fetch` warn 12 → 0（DEBT-001 关闭）。上一版 **V11.127** 换词竞态修复：`utils.js` 新增 `createSeqTicket()`（票据唯一实现），主查询 + 8 个加载器在赋值前验票、晚到的整条丢弃（含它的失败）；词源故事「一律防连点」改成「同词防连点、换词接管」；无头 §39 **21 项** + 假绿 **8/8**。上一版 **V11.126** 三档⑧ 形近/音近易混词：新增 `web_service/confusables.py`，两条判据各自唯一实现 —— 形近 = **Damerau-Levenshtein ≤ 1**（含相邻换位，只算朴素编辑距离会漏 `quiet`/`quite`）、音近 = ARPAbet **去重音**后音素序列编辑距离 ≤ 1（`0` 也算，`right`/`write` 正是要报的那类）。**`basis` 三档不合并**：`both`（都像）/ `form`（只拼写像，`form`/`from`）/ `phon`（只读音像，`there`/`their`）。**没有预生成索引库**（roadmap 原方案）—— 这是单点查询，「按长度分桶（只比 L±1）+ 音素变体哈希」之后不存在全库两两；更硬的理由是新增第 10 个库要动 `encrypt_data.READONLY_DBS` / `DATA_VERSION.json` / MSIX 进包清单，那三处**都要真库才能跑通**，本机没有 `data/`。`us_pron.py` 新增 `phoneme_skel()`（解析复用 `_parse_tokens`）并把 `_norm_word` 公开为 `norm_word`。路由 `/api/word/<word>/confusables` + `/api/confusables/status`（43 → **45**）。守卫 `check_confusables.py` **74/74**（§0 源码级先断言判据单一实现 / 限缩真的在 / 三档 / 文案归后端，§1 形近金标准 12 条，§2 音近 + 剥重音，§3 端到端，§4 不误报，§5 降级，§6 状态）+ 假绿 `_falsify_confusables.py` **7/7**（含「前端自拼排序文案」那一刀）；无头 §38 **12 项**；夹具冒烟 33 条 / 69 项。踩到的真缺陷：`loadConfusables` 没 `return` fetch 链 → `await` 在请求发出前就返回，断言读到旧数据（时序假绿）；`near_form`/`near_phon` 长度差 1 的切片写反（`a[i+1:]` 应为 `a[i:]`），插入/删除整类判负。；上一版 **V11.125**（`APP_VERSION` = **V11.125**、`API_VERSION` = **V11.125**，第八十八次、后端真改继续同步 —— **三档⑦ AI 词源叙事**：`ai_helper.py` 新增 `AIHelper.etymology_story(word)`，复用 `build_context` 里早已存在的 `etymology_story` 专用系统提示词（不是另写 prompt），`routes/ai_routes.py` 新增 `/api/etymology/story` 路由。`--ai off` 时不编故事，但结构化词源链照常下发（`chain` 内容行 + `etymology_detail` 原始数据，判据用 `_render_etymology_chain` 铁律 1）。守卫 `check_etymology_story.py` 22/22（§0 源码级先断言复用 build_context / 命中分支 / chain 判据唯一）+ 假绿 4/4。；上一版 **V11.124**（`APP_VERSION` = **V11.124**、`API_VERSION` = **V11.124**，第八十七次、后端真改继续同步 —— **二档⑤ 搭配语境例句**：`collocation.py` 新增 `EXAMPLE_RULE` / `_phrase_re` / `attach_examples`，`oewn.py` 新增轻量出口 `get_examples`（只扫 `sense ⋈ synset ⋈ synset_example`，不碰 lemmas/domains/antonyms）。口径是**只认同一句里同时出现中心词与该搭配词**（整词边界、不分大小写、不认屈折）—— 只含搭配词的是「搭配词自己的义项例句」，拿它充数就是编；四种空状态（库不可用 / 词没收录 / 义项无例句 / 有句但没匹配上）分开报，第四种要明说「如实留空、没拿义项例句充数」。每 reading 挂 `examples` + `examples_hidden`（截断报数）。守卫 `check_colloc_examples.py` 39/39（§0 源码级先断言「先按中心词过滤」，§2 专测拒掉只含中心词的句子）+ 假绿 4/4 + 无头 §24.10~13；夹具冒烟 60 项 require。；上一版 **V11.123**（`APP_VERSION` = **V11.123**、`API_VERSION` = **V11.123**，第八十六次、后端真改继续同步 —— **二档⑥ 发音音节着色 + 重音高亮**：`us_pron.py` 把 V11.41 里 `ipa_of` 内部已算出却丢掉的音节边界抽成 `syllables_of()`（`ipa_of` 改为纯拼接，一份实现两个出口），`get_word` 每个 reading 带 `syllables`/`syllable_count`，重音档位文案 `stress_labels` 由后端下发、前端不存表。踩到的真 bug：重音数字长在元音 token 上却要画到音首位置，第一版只返回音首 → 18 个用例的音标全丢了 `ˈ`/`ˌ`。守卫 `check_us_syllables.py` 24/24（§0 源码级先断言切分只一份）+ 假绿 4/4 + 无头 §29.10~13；上一版 V11.122（第八十五次）：`APP_VERSION` = **V11.122**、`API_VERSION` = **V11.122**，**两套号重新合成一个** —— **词汇智能体一档：词族树 + 语义最短路径 + 词源语言条带**。② `/api/word/<a>/path/<b>` 双向 BFS 最短路径（三态：可达/不可达/超深，`reversed` 边元数据避免反向箭头）；③ 词源「涉及语言」条带（`build_etymology_chain`，保序不排序、`、` 分隔不用 `→`，PIE 字段名 `pie_forms` 不是 roots）；① 词族树在前。后端真改 `web_service/query_graph.py` / `etymology_origin.py` / `routes/graph.py` → `API_VERSION` V11.118 → **V11.122**。守卫 `check_shortest_path.py` 19/19 + `_falsify_shortest_path.py` 4/4、`check_etymology_chain.py` 13/13 + `_falsify_etymology_chain.py` 4/4，夹具冒烟 30 例/57 require 重冻；上一版 V11.121（`APP_VERSION` = **V11.121**、`API_VERSION` 仍停在 **V11.118**，第八十四次、**第三十三次分开** —— **免责弹窗底部那条「下面还有条款」不再叠字**。V11.113 给它做的是「绝对定位贴底 + 一直到底部自动消失」，但衬底写的是 `#ffffff 62%` —— 12px 的文字正好落在半透明段上，正文从字缝里透出来，看着像又一处「字叠字」（用户截图确认，就在「…AI）模式会把你的搭配访问…」那一行下面）。改法两步：`padding-top` 6 → **14px**（把文字推离正文）+ 渐变 `rgba(255,255,255,0) 0 → #ffffff 42% → #ffffff 100%`（**在文字开始之前就变实白并保持**）。守卫 `check_consent_gate.js` §11.18–§11.19 判**两个数**（padding-top ≥ 12px / 42%~45% 变实白），不判「有没有 gradient」—— 老的 62% 版本有 gradient 却无效，只判形状必假绿；假绿 `_falsify_consent_fouc.py` **6/6**（新增「衬底退回 62%」与「padding 退回 6px」两刀）。验证方式：`ETYMOLOGY_USER_DIR` 指向临时目录起服务（**不动本机真实 `consent.json`**），无头 Edge 截图 → `outputs/v11121_consent_more_fixed.png`；上一版 V11.120（`APP_VERSION` = **V11.120**、`API_VERSION` 仍停在 **V11.118**，第八十三次、**第三十二次分开** —— **挂载前那一帧不许画原文**。用户报「点图标打开后先显示一段乱码，然后跳过去」：模板是 in-DOM 的，浏览器解析完先画一帧、Vue 挂载在后，那一帧画的是 `{{ sec.title }}` / `{{ para }}` / `{{ aISettingsSummary.modeText }}` 原文，外加三个本该 `v-if` 藏起来的遮罩（AI 设置 / 帮助 / 免责声明）**同时**摊在页面上 —— 挂载后属性生效，这一屏就"跳过去"。证据是把 `index.html` 剥掉所有 `<script>`（= 那一帧的 DOM，CSS 照常）用无头 Edge 截图，与用户描述逐项对上（`outputs/v11120_*.png` 三张）。修法：`#app` 加 `v-cloak` + `#app[v-cloak]{visibility:hidden}`（**用 visibility 不用 display** —— 启动画面才能靠 `visibility:visible` 从父级 hidden 里翻出来；布局照算，挂载前后不跳），另加纯 CSS 启动画面 `.boot-splash`（**不需要 JS 收尾** —— 冷启动那段是硬盘时间，写死 200ms 必错；也不用 `removeAttribute` 把「Vue 什么时候挂好」再猜一遍）。守卫 `check_consent_gate.js` §12 **10 项**（判的是「所有 `{{ }}` 与遮罩都在 `#app` 内部」「隐藏方式是 visibility 不是 display」「启动画面确实被翻出来」，不是"有没有写 v-cloak"这种只判形状的）+ 假绿 `_falsify_consent_fouc.py` **4/4**。⚠️ 网页页签图标仍是浏览器缓存的旧图（用户明确说不影响应用、不查）；上一版 V11.119（`APP_VERSION` = **V11.119**、`API_VERSION` 仍停在 **V11.118**，第八十二次、**第三十一次分开** —— **换图标：实心圆角方块 + 白四瓣（F-s）**。用户先要「圆角方框 + 加粗线」，量完 16px 被否掉：描边方案只剩 **34%** 实心像素，任务栏里是一个小环；实心块 90%。定稿把方块从 240 缩到 **220**、四瓣从 0.78 放到 **0.92**，16px 蓝色占比 73% → **45%**，七个尺寸统一 `#4E9BF0`。新增 `build/windows/make_icon.py`（**零依赖**：扫描线 + 8 倍超采样，PNG 编码复用 `gen_assets`），一次生成 `app.ico`（七帧）/ `favicon.ico` / `engnet-icon.svg` / `apple-touch-icon-180.png`；MSIX 三张 PNG 仍由 `gen_assets.py` 从 ico 现算。守卫 `check_icon.py` **35 项** + 假绿 **7/7**（含「改常数不重跑」）；⚠️ 这套守卫读的是**磁盘产物**，变异必须「改常数 → 重跑 make_icon → 跑守卫」三步才生效。上一版 V11.118（`APP_VERSION` = `API_VERSION` = **V11.118**，第八十一次、**两套号重新合成一个** —— **关系 target 出接口前清洗**：`morphophonology` / `inflection` 的 target 是 Wiktionary 模板原文（`la-new:biologia<id:biology>` 27 字符 = 182px、`-ly<id:adverbial>`、`-` 15,922 行），前端直接拿它当节点标签画 —— V11.115 那个 212px 的真瓶颈就是它。新增 `web_service/relation_label.py`，判据全部复用 V11.54/55/56 在 AI 上下文档量过的三条（`_clean_morph_form` / `_normalize_morph_variants` / `_is_gloss_morph_form`），只补一条显示层判据「去语言码前缀」，**不改库**（`target_raw` 带出原文）。实测 morphophonology 304,170 行：改写 14,853 / 整条丢 19,387 / 去重后 283,941；biology 该类别 10 行 → 7 条、最宽 182 → 68px，径向画布 1,140 → 970×1,024、入场 zoom 0.546 → 0.569；代价：只有脏行的词 6.03% 整类消失（界面上「折」数跟着降，不静默）。守卫 `check_relation_label.py` **42 项** + 假绿 **9/9**；上一版 V11.117（`APP_VERSION` = **V11.117**、`API_VERSION` 仍停在 **V11.97**，第八十次、**第三十次分开** —— **径向模式折叠 / 筛选不再抢走缩放**。缘起是讨论：我提议「自动收侧栏 / 每类降到 4 个」被用户否掉（径向有缩放就够），一量发现用户对：左栏 591px 收起后 zoom 仍 0.494（瓶颈在高度 643），两条建议都撤回。但量的时候撞到真问题：径向入场 zoom 0.546，用户放大到 1.0 后点一个方框折叠 → 被 `cy.fit()` 打回 0.589。改法：新增 `radialFittedWord`（视口是为哪个中心词 fit 的），只在首次进入 / 换中心词时 fit，折叠 / 展开 / 改筛选只重排坐标。修完实测折叠前后 zoom 与 pan 逐位不变，双击换中心仍会 fit（1.047）。守卫 `check_radial_graph.js` **64 → 76 项**（§A7 九项行为 + §B 三项结构，假 cy 补 zoom/pan/fit 计数）+ 假绿 **25/25**（新增 C12「每次都 fit」）；纯前端）；上一版 V11.116（`APP_VERSION` = **V11.116**、`API_VERSION` 仍停在 **V11.97**，第七十九次、**第二十九次分开** —— **删掉没人用的 567 行**。V11.110 的「两级布局 `computeRadialLayout` + `{root,groups,history}` 状态机」在 V11.112 换成三级之后引用数**全为 0**（只在文件内部互相调用），但代码一直在仓库里 —— 下一个人会以为它还在生效。`radial-state.js` 整份删除、抽出 `radial-categories.js`（`radialNodeWidth` + `buildRadialCategories`），`radial-layout.js` 只留三级（363→197 行）。守卫同步：删 `check_radial_state.js` / `check_radial_layout.js` / `_falsify_radial_layout.py`，新增 `check_radial_categories.js` **27 项**，`_falsify_radial_state.py` → `_falsify_radial.py` **24/24**。踩到的坑：两个守卫里写死 `'radial-state.js'`，删文件后 `vm` 加载崩溃 → rc=1 但没有 FAIL（不是「发现问题」，是「没跑起来」）。判据教训：「画+折=总」在两边同时漏算时仍成立 → 补绝对数（20/6）才红；纯前端）；上一版 V11.115（`APP_VERSION` = **V11.115**、`API_VERSION` 仍停在 **V11.97**，第七十八次、**第二十八次分开** —— **径向布局加第 4 环**。V11.114 的顶栏如实报了「画 34 / 折 185 / 另有 14 个放不下」，用户选「加第 4 环」；一量才发现瓶颈不在环数：容量是按「本类最宽标签」算的，`morphophonology` 里一个 212px 的标签把整类拖到 1 个/环，其余 5 个短标签白白溢出。四处纯几何改动：① 容量按**每个叶子自己的宽度**累加；② 扇区权重按 **Σ(标签宽+间距)**（不再按词数）；③ 环数 3 → 4；④ 环距 120/105 → 100/80、`pad` 80 → 60（4 环画布从 1,370 收到 **1,140px**）。结果 biology **48 个词全落位、0 溢出**（V11.114 是 34），最紧一组相邻标签余量 50px（不重叠）。守卫 `check_radial_tree.js` **20 → 24 项**（新增 §10「真实宽度形态」）+ 假绿 **26/26**（新增 D1~D3）；纯前端）；上一版 V11.114（`APP_VERSION` = **V11.114**、`API_VERSION` 仍停在 **V11.97**，第七十七次、**第二十七次分开** —— **径向模式的顶栏统计（几类 / 画了几个 / 折了几个）**。`graphStats.radial` 从 V11.112 起只写不读，径向模式下顶栏还是标准图那三个数（实测 21/20/1，而径向真实结构是 1 中心 + 10 方框 + 48 词），深度还恒为 2 —— 既不对也没法读。改法：顶栏换口径「类别 / 画 / 折」；**「画」= 真正落位的叶子数**（`res.leaves.length`，不是进了类别的词数 —— biology 进 48 落 34），于是 `画 + 折 = 总词数` 恒成立；`runLayout` 每轮先 `radial = null`（退回标准图时不留假数字）。顺手修真 bug：径向两类边缺 `relation` → 多选面板选项会被清空且再也勾不回来（V11.104 那条规矩），补字段之外还让 `updateGraphStats` 在径向模式下**跳过**重写清单。守卫 `check_radial_graph.js` **39 → 64 项** + 假绿 **23/23**（新增 C7~C11）；纯前端）；上一版 V11.113（`APP_VERSION` = **V11.113**、`API_VERSION` 仍停在 **V11.97**，第七十六次、**第二十六次分开** —— **修免责弹窗「最后两段看不见」+ 原型页改三级 + 关系类别名收成一份**。免责弹窗是用户反馈的「小问题」：CDP 实测 1366×768 下 `.consent-body` **427/944**，正文 8 段里「7. 内容仅供参考」「8. 免责与条款变更」整段在折叠线以下、末行还是半句话；实测**功能本身没问题**（勾选→进入→遮罩消失→consent.json 真的写入），是「看不见还剩多少」。改法：`.consent-bodywrap`（`min-height:0` 修 flex 老毛病）+ 底部「⌄ 下面还有条款（共 N 段）」提示条（绝对定位在可视区底部、滚到底自动消失）+ 看得见的滚动条；判据 `consentIsAtBottom()` 四边界。`radial-demo.html` 从两级重写为三级（与主图谱同一套纯函数）；`RELATION_TYPE_NAMES` 搬进 `constants.js`。守卫 `check_consent_gate.js` §11（17 项，总 47）+ `check_radial_demo.js` 重写 29 项 + 假绿 18/18；纯前端）；上一版 V11.112（`APP_VERSION` = **V11.112**、`API_VERSION` 仍停在 **V11.97**，第七十五次、**第二十五次分开** —— **径向拓扑按需求重做：三级（中心 → 类别方框 → 扇形）**。V11.111 是**两级**（中心直连具体词、类别用 5 个语义组），需求第 2 条明确写「不要让同类词直接连到中心词」——两条都不符合，故重做。新增 `computeRadialTreeLayout`（扇区按可见词数加权、每类保底 12°、方框落扇区中线、叶子按弧长容量套环）+ `buildRadialCategories`（**按关系类型**分类，每类前 6、跨类去重、折叠可传、超 14 类报 `droppedTypes`）；径向模式自己建元素（中心 + 方框 + 词 + 两类边），退出时 renderGraph 重建标准图；单击方框=折叠该类（方框留、标 `+N`）、双击方框不再当中心、筛选=只看这几类并重排。几何实测（biology 10 类×6）：hubRadius 170px / 画布 1160px。**不做力导向**（会把扇区揉掉），重叠靠弧长容量+套环。守卫 `check_radial_tree.js` **20 项** + `check_radial_graph.js` **重写 39 项**（有状态假 cy 断言拓扑）+ `check_radial_state.js` 64 项 + 假绿 **18/18**；纯前端）；上一版 V11.111（`APP_VERSION` = **V11.111**、`API_VERSION` 仍停在 **V11.97**，第七十四次、**第二十四次分开** —— **径向语义网第 3 步：接进主图谱**：不新建渲染器，径向做成**一个布局分支** —— `applyRadialLayout()` 把**画布上已有节点**重摆成「中心 + 语义扇区」，元素一个都不重建，所以同形归一 / 深度 / 多选筛选 / 悬停卡片 / 导出全都照旧生效。分组抽成唯一实现 `radialGroupItems`（原型页与主图谱共用），新增 `buildRadialSpecFromNodes`；**不给上限就不截断** —— 容量交给几何，放不下进 overflow 再藏起来报 `ringHidden`（绝不静默丢掉第 9 个）。交互：双击 = 换中心（先压历史→取数据→重画）、节点框「◉ 以它为中心」、「← 上一级」用缓存**不重新请求**、工具栏「◉ 径向」+ 面包屑、换词清历史、`reqToken` 作废先发后到的响应。守卫 `check_radial_graph.js` **33 项**（假 ctx + 假 cytoscape 真跑 `createGraphModule`）+ `check_radial_state.js` 加 §10（51 项）+ 假绿 **18/18**（A 状态机 / B 原型页 / C 主图谱接线）；纯前端）；上一版 V11.110（`APP_VERSION` = **V11.110**、`API_VERSION` 仍停在 **V11.97**，第七十三次、**第二十三次分开** —— **径向语义网第 2 步：re-root + 折叠 + 历史栈（只做状态机，未接主图谱）**：新增纯函数 `js/radial-state.js`（264 行）—— 状态 = 普通对象 `{root, groups, history}`，操作全是 `state → newState`；五条口径 = 不改入参 / 未知类型落 related 不丢 / 每组截断记 `folded` 可查 / 历史封顶 30 条丢最旧 / 点当前中心原样返回不重复压栈。`radial-demo.html` 从只读原型变可点：点节点=换中心、点图例 chip=折叠整组、`← 返回` 与 `Esc`=出栈（数据在快照里、**不重新请求**）、面包屑与「另有 N 个未画」显式写出、连点两个节点用 `reqToken` 作废先发后到的响应。守卫两层：`check_radial_state.js` **9 节 42 项**（状态机）+ `check_radial_demo.js` **7 节 22 项**（把页面内联脚本用假 DOM/cytoscape/fetch 真跑，断言点得动）+ `_falsify_radial_state.py` **12/12**（A 组打状态机、B 组打接线；A2 起初打在走不到的路径上 MISS，改到组装那步才红）；纯前端）；上一版 V11.109（`APP_VERSION` = **V11.109**、`API_VERSION` 仍停在 **V11.97**，第七十二次、**第二十二次分开** —— **分层布局按面板长宽比换列**：V11.100 是「每个 depth 一列」，158 个 depth-1 节点堆成 **7,254px**、整图 **288×10,120（长宽比 0.03）** 的竖条；只按列高上限切又变成 5,510×492（11:1）的横条；本版**全局反解「每列行数」**（枚举 rows，取 |log(长宽比/目标)| 最小，目标取实际容器宽高比）→ **2,128×1,964（1.08）**；同层再按「语义组 → 标签」排序让同色聚块；守卫无头第 37 节重写 9 项 + `_falsify_graph_layers.py` 5/5（含「长宽比写死回 1.7」变异 —— 配置项配了没人读这种假绿）；纯前端）；上一版 V11.108（`APP_VERSION` = **V11.108**、`API_VERSION` 仍停在 **V11.97**，第七十一次、**第二十一次分开** —— **径向语义网第 1 步：纯几何布局 + 只读原型**（未接进主图谱）：新增 `js/radial-layout.js` 的 `computeRadialLayout`（组的角区间按节点数加权、组内同扇区同心套环、半径按节点数自适应、放不下进 overflow 不静默丢）+ `radial-demo.html` 只读原型；实测 biology 219 个关系词、宽标签下 3 环只放得下 26 个 → 径向视图必须「每组取前 N 个」收口；守卫 `check_radial_layout.js` 8 节 12 项 + `_falsify_radial_layout.py` 4/4；纯前端）；上一版 V11.107（`APP_VERSION` = **V11.107**、`API_VERSION` 仍停在 **V11.97**，第七十次、**第二十次分开** —— **筛选后未勾选的节点必须消失**：节点隐藏的判据原是「没有任何可见边才藏」，于是「类型没勾选、但还连着一条已选类型的边」的节点被留下；多选与单选筛选统一改成按节点 `type` 直接隐藏（中心词例外），删掉 `hasVisibleEdge` 例外；守卫 `check_graph_filter.py` §7 两项 + `_falsify_graph_filter.py` 7/7；纯前端）；上一版 V11.106（`APP_VERSION` = **V11.106**、`API_VERSION` 仍停在 **V11.97**，第六十九次、**第十九次分开** —— **多选筛选勾选语义修正**：`selectedRelationTypes` 空数组曾被同时当成「全显示」和「一个都没选」，导致「取消勾选某项」变成「只显示这一项」；新增 `filterActive` 分开两种状态 + 第一次改筛选时 `materializeFilter()` 物化 → 勾上=显示、取消=隐藏、全取消=全隐藏、换词复位；守卫 `check_graph_filter.py` §6 八项 + `_falsify_graph_filter.py` 6/6；纯前端）；上一版 V11.105（`APP_VERSION` = **V11.105**、`API_VERSION` 仍停在 **V11.97**，第六十八次、**第十八次分开** —— **关系列表侧栏也用 5 组色**：`getRelationColor()` 改走 `typeGroup()` + `NODE_GROUP_COLORS`（逐类 `NODE_COLORS` 只作兜底），侧栏三处（标签边框/底纹、列表标题、词条 chip）共用它，一处改三处生效；守卫 `check_graph_legend.js` §7 两项 + `_falsify_graph_legend.py` 5/5；纯前端）；上一版 V11.104（`APP_VERSION` = **V11.104**、`API_VERSION` 仍停在 **V11.97**，第六十七次、**第十七次分开** —— **多选筛选的类型清单不再手抄（B 方案）**：旧面板hardcode 15 条，其中 8 条库里不存在、又漏 14 种真实类型（含全库最大的 `etymology_relation` = 31%），**43.4% 的关系选不到**；改成**从当前图现算**（`cy.edges` 的 relation 去重 → `graphRelationTypes`），按 5 组分组（组标题带组色 + 数量，点标题整组切换），全选 = 图上全部真实类型，色点改 `NODE_GROUP_COLORS` 与画布同源；守卫 `check_graph_filter.py` 5 节 + `_falsify_graph_filter.py` 4/4；纯前端）；上一版 V11.103（`APP_VERSION` = **V11.103**、`API_VERSION` 仍停在 **V11.97**，第六十六次、**第十六次分开** —— **中心词在全图模式下没被标成 `center`（真 bug）**：`/full_network` 的中心节点是 `{type:'word', is_center:true}`，前端直接 `extractRelationType` 拿到 `'word'` → 中心词被画成灰色（不是红）、悬停/信息框显示英文；改法两处：全图加载处 `is_center → 'center'`、`relationTypeName` 补 `center: '中心词'`；守卫 `check_graph_center.js` 5 项 + `_falsify_graph_center.py` 3/3；纯前端）；上一版 V11.102（`APP_VERSION` = **V11.102**、`API_VERSION` 仍停在 **V11.97**，第六十五次、**第十五次分开** —— **图谱悬停卡片**：一行字 → 结构化信息卡（词形 / 关系类型 + 组色圆点 / 第 N 层 · 单击看释义 / 有变体时列「写法」）；`textContent` → `innerHTML` 必须配 `escapeHtml`（词形来自词库，防 XSS）；守卫 `check_graph_tip.js` 15 项 + `_falsify_graph_tip.py` 4/4；纯前端）；上一版 V11.101（`APP_VERSION` = **V11.101**、`API_VERSION` 仍停在 **V11.97**，第六十四次、**第十四次分开** —— **图谱「同形归一」**：`-logy/-logia/-λογία`、`βίος/βῐ́ος/bios`、`ion/ἰόν/ἴων` 这类同一词形的不同写法并成一个节点（角标 `+N`）；`variantKey` = NFD 去附标 + 希腊转拉丁，**保留 `*`/`-` 前缀**（重建形、词缀不硬合），实测 biology 159→149；守卫 `check_graph_variants.js` 18 项 + `_falsify_graph_variants.py` 4/4；纯前端）；上一版 V11.100（`APP_VERSION` = **V11.100**、`API_VERSION` 仍停在 **V11.97**，第六十三次、**第十三次分开** —— **图谱分层布局：depth 当时间轴（第三刀 C）**：非星形图从 cose 换成确定性 `computeLayeredLayout`（纯几何可复算），每 depth 一列、**左老右新**、同列垂直堆叠居中；不用 cytoscape breadthfirst（黑盒、无头测不了）；守卫无头第 37 节 4 项 + `_falsify_graph_layers.py` 3/3；纯前端，`web_service/` 一行未改）；上一版 V11.99（`APP_VERSION` = **V11.99**、`API_VERSION` 仍停在 **V11.97**，第六十二次、**第十二次分开** —— **图谱颜色收敛 5 组 + 常驻图例 + 主链加粗**：`NODE_COLORS` 32 种类型各一色、三条红线分不清、且图例只在空状态还过期 → 新增 `RELATION_GROUPS`（32 → 5 组）+ `NODE_GROUP_COLORS`/`EDGE_GROUP_COLORS`，`getNodeColor`/`getEdgeColor` 走 `typeGroup()`（中心红 / 词源链绿 / 构词橙 / 语义蓝 / 其他灰）；词源链边加粗 2.5 + 提亮（主链一眼看出「从哪来」）；常驻图例 5 色块与组色逐字一致；守卫 `check_graph_legend.js` 34 项（Node `vm` 真跑）+ `_falsify_graph_legend.py` 4/4；纯前端，`web_service/` 一行未改）；上一版 V11.98（`APP_VERSION` = **V11.98**、`API_VERSION` 仍停在 **V11.97**，第六十一次、**第十一次分开** —— **图谱「全图模式」默认深度 3 → 2（毛球收口）**：量过 biology 全图 **509 节点**、其中第 3 层 **350 = 69%**（`etymology_relation` 181 + `derivation` 158 两种关系在灌水）；`GRAPH_CONFIG.fullNetworkMaxDepth: 2` 收口到 **159（−69%）**、collection 远亲团 **0 个**（它只在第 3 层冒出来）；守卫 `check_graph_full.py`（§1 接线 / §2 数字复算 / §3 反向判据）+ `_falsify_graph_full.py` **3 变异 3 命中**；`web_service/` 一行未改）；上一版 V11.97（`APP_VERSION` = `API_VERSION` = **V11.97**，第六十次同步 —— **词源散文里压着的那棵「Etymology tree」被切出来、折起来**：新增 `web_service/etymology_split.py`，全库 **98,699 行 / 46,396 词形 = 9.8%**，切出 **99.8%**、切不出 **0.2%** 就原样返回不猜；`etymology_text` 原文**一字不动**（AI 上下文与 TM 的键都挂在它上面），只在 `metadata.merged` 里多下发 `etymology_tree` / `etymology_prose`；前端新增 `etymology-tree-module.js`（82 行）：树收进「🌳 原始词源树（N 行结构化数据）」折叠块、正文只显散文、**翻译源也跟着只送散文** —— 整棵树送进模型正是 V11.95 `biology` 复读事故的入口）；上一版 V11.96（`APP_VERSION` = `API_VERSION` = **V11.96**，第五十九次 —— **形态规则真的进了 AI 上下文**（`build_context` 注入 `_render_variant_slots`，此前只有构词法分析按钮带规则）；**「800 多类形态规则」被纠正为实测 25 组 / 78 个分类槽**（800 无实物，疑似把 735 个语义标签算了进去）；未命中话术改成「规则集未命中 ≠ 数据库没有」；规则块带「按拼写匹配、未做语义校验」的 caveat（`antibody` 会字面命中 `an-`））；上一版 V11.95（`APP_VERSION` = `API_VERSION` = **V11.95**，第五十八次、**两套号重新合成一个** —— **MT 复读防护**：`tm_store.looks_runaway`（长度比值 1.8 / 24 字窗口重复 4 次）在 `remember()` 的 INSERT 之前拦、在 `api_translate` 写回之前再判一次（像复读就重试一次，仍复读按失败返回）；`tests/purge_tm_runaway.py` 清历史坏行。**根因不是模型偶发复读，而是 TM 的「已有行不覆盖」把一次事故永久化**）；上一版 V11.94（`APP_VERSION` = **V11.94**、`API_VERSION` 仍停在 **V11.92**，第五十七次、**第十次分开** —— 网页加 **favicon**（`index.html` 三条 `<link>`；`favicon.ico` 7 帧 16…256、`img/engnet-icon.svg` 矢量、apple-touch 180。**无窗口启动器不占任务栏，用户看到的那个图标就是标签页图标**，没有它 = 空白方框）；上一版 V11.93（`APP_VERSION` = **V11.93**、`API_VERSION` 仍停在 **V11.92**，第五十六次、**第九次分开** —— 品牌更名 **EngNet** + 新图标（四叶徽记，7 帧 16…256）：只改**用户可见名**（`display_name` / `MyAppName` / 网页 `<title>` / `app.ico`），**包身份与数据目录一个没动**（`EtymologyRAG.Desktop` / `%LOCALAPPDATA%\EtymologyRAG`），`web_service/` 一行未改）；上一版 V11.92（`APP_VERSION` = `API_VERSION` = **V11.92**，第五十五次同步 —— **首启免责声明升 v1.1**：正文 6 段 → 8 段，`DOC_VERSION` 从 `1.0` 改成 `1.1`，**所有老用户会再弹一次**（故意的：判据是「accepted 且版本相同」，不替老用户点头）；五个字面量保留，`check_consent_gate.js` §10.1–§10.5 钉着）；上一版 V11.91（`APP_VERSION` = **V11.91**、`API_VERSION` 仍停在 **V11.90**，第五十四次、**第八次分开** —— `launcher.py` 只改注释，HTTP 接口一个字节没动）；这一版是**词库进 MSIX**：`make_msix.py` 新增 `--with-data`（清单只认 `data/DATA_VERSION.json`、落点 `<程序目录>\data`、同卷硬链接、precheck 按声明分档、文件名带 `-withdata`、回读改流式）；实测 **4.570 GiB → 891.6 MiB（5.25:1 / 167 s）**，**4 GiB 单文件墙不存在**；`check_msix` 85 → **104 项**（新增假目录夹具 9 条行为断言）、`_falsify_v1191.py` 8/8；顺手修了 `check_version_sync` §5.1 取末尾那条的历史 bug；上一版 V11.90（`APP_VERSION` = `API_VERSION` = **V11.90**，第五十三次同步 —— `sources` 从「每源一行」改成「每源全部条目列表」：旧写法 `sources[source] = metadata` 是**赋值不是追加**，同源多行互相覆盖，实测挡住 **144,884 行（6.09%）**（`bank` 13 行只有 4 行读得到；V11.34 的 `entries` 只有行级 pos/def_indices、不带正文，替代不了）；先量了代价（`sources` 占整份响应 3.63%，改后该字段 +94%、整份响应 +3.4%）才决定不搞「老形状 + sources_all 并存」；载荷守卫新增 §6 四条独立复算的不变量（603 项）；`_falsify_v1190.py` 4 变异 4 命中）；上一版 V11.89（`APP_VERSION` = **V11.89**、`API_VERSION` 仍停在 **V11.87** —— 语义关系分类槽里 183,041 行英文字段名改成中文，**修的是生产者不只是数据**：`build_unified_index_v2.py` 的 kaikki 分支改走唯一权威 `wordnet_fields.classify()`（原来直接把 `rel_type` 写进 `sub_category`，V11.33 只回填了反义那一种、生产者一直没改）；新增 `data_processing/backfill_relation_names.py`（干跑默认，`--apply` 先备份 4.53 GB / 16.9 s 再单事务 / 8.0 s，五项对账 + 幂等 0 行）与守卫 `tests/check_relation_names.py`（7 节 53 项）；`relations` 与 `relation_categories` 行数一条没变 → 两套号第七次分开）；上一版 V11.88（`APP_VERSION` = **V11.88**、`API_VERSION` 仍停在 **V11.87** —— V11.88 新增「版本号同步守卫」`tests/check_version_sync.py`（7 节 43 项 + 内建自测，假绿 `_falsify_v1188.py` 11 变异 11 命中），把 AGENTS §6 挂了五十多版的那条待办做掉；**首次运行就抓到 3 处真漂移**（规模戳停在 V11.86 / 两处规模数字比实测少 392）；`web_service/` 与前端一行未动 → 两套号第六次分开）；上一版 V11.87（`APP_VERSION` = `API_VERSION` = **V11.87** —— V11.87 把 `detect_question_type` **最后三个已知缺口清零**：关键词 **92 → 95**，三条全是结构（`是从哪来的` 带主语约束 / `在上下文里(指|表示|是)` / `\bmean\s+here\b`），`check_question_type.py` §7 的报数从 3 条变 **0**，守卫 12 → 13 段 / 108 项，假绿 8 变异 8 命中，路由数不变 32 条）；上一版 V11.86（新增 `web_service/datacheck.py` 词库完整性对账 + `/api/data-status`，两套号 V11.86）；再上一版 V11.85（词库落点改候选探测、MSIX 打包，两套号 V11.85）；**以下为 V11.84 及之前的原文（保留，未改写）**：防盗版两件套落地，外加补上「版本号同步」本身：① **作者签名（暗码，V11.82）** `web_service/watermark.py` **41 行** —— 161 字符摩斯码（两段明文拼成），**不是加密、也不是授权**，唯一作用是溯源（挡住「抄走代码改名换姓说自研」）；三个载体堵三条泄露路径：exe 版本资源 `Comments`（装到用户硬盘的那份二进制）/ `index.html` 的 `<meta name="etym-signature">`（抄前端的人）/ `--selftest` 的 `build` 行与 `/api/sysinfo` 的 `build.watermark`（**只报 ID**，不报码）；`.spec` **从 `watermark.py` 解析**签名而不是手抄一份，`watermark.py` 里**没有明文也没有编码器**（明文只在 `tests/check_watermark.py`，且它自带一份码表、不 import 被测实现 —— 共享实现的话当初写错一个点，守卫会跟着一起错）；顺手补上安装包缺的那页协议（`LicenseFile` + 装到 `LICENSE.txt`）——「LICENSE 文件 + 启动弹窗」早就有了，缺的是**用户机器上根本没有协议文本**；② **词库页级加密（V11.83）** `web_service/opendb.py` **222 行** + `dbkey.py` **179 行** + `build/windows/encrypt_data.py` **175 行** —— **结论全是量出来的，不是「加个密更安全」**：口令模式 **+240 ms/次**（PBKDF2 25.6 万次迭代），而本工程是「**每请求一个连接**」→ 产品里只能用 raw key（+0.2～0.6 ms）；全量加密 4.53 GB / **144.8 s**（构建期一次，装机期零成本）；索引查询 **0.6–1.1×**（无损失）、全表扫描 **2.3–3×**；加密后四张表行数全等、5 个词逐字节一致。**判据只看文件头 16 字节**（`SQLite format 3\0` = 明文，否则 sqlcipher3），**不看配置**——配置与文件不符就会出现「同一个库在两台机器上行为不同」；19 处 connect / 15 处 except / 6 处 row_factory 全部收口到这一个入口，异常**并成元组**导出（`sqlcipher3.dbapi2.Error` **不是** `sqlite3.Error` 的子类），只读走 `mode=ro` URI；密钥三级查找 env → 资源根 → **用户目录（必须排最后：它可写，优先就等于能被改道）**，`.gitignore` 挡 `dbkey.hex` / `build/private/`；无密钥启动 **退出码 2**，「加密库」与「文件损坏」**分两条写**（头 16 字节不是魔数时无法区分，不许猜一个））；守卫 `check_watermark.py` **27 PASS** / `check_dbkey.py` **39 PASS**（§1 用 `git ls-files -co --exclude-standard` 只扫会进版本库的文件），假绿 `_falsify_v1182` **7 变异 22 项** + `_falsify_v1183` **10 变异 10 项**；端到端：同一个 `web_api.py` 分别指着明文库与 4.5 GB 密文库各起一个服务，7 个词的 `/api/word/<w>` 去掉 `query_time` 后 **md5 全等**；规模 **100,620 → 102,773（+2,153）**（V11.82 +535 / V11.83 +1,618）；**没有新路由**，但 `/api/sysinfo` 多出 `build.watermark` 与 `db.{present,source}`、`--selftest` 多四行 → 两套号**第四十六次同步**；上一版 **V11.81**（`APP_VERSION` = `API_VERSION` = **V11.81** —— 商店版的「防御层」五连做，因为要上架（约 30 元）给普通用户，售后必须为零：① **全局崩溃日志** `web_service/crashlog.py`（`sys.excepthook` + `threading.excepthook` + Flask `@app.errorhandler(Exception)` **三处**——**Flask 会吞掉请求期异常，excepthook 永远看不到**，只装一处就漏掉最常见的那类；1 MiB 轮转 / 同堆栈 60 s 去重（启动期崩溃循环能在几秒内写满磁盘）/ 附 `console.log` 尾巴 4 KB / 跳过 `SystemExit` / `ETYMOLOGY_NO_DIALOG=1` 时只写 stderr，否则 MessageBox 会把自动化挂住）；② **启动环境自检** `web_service/sysenv.py`（Win10 判据是 `major==10 and build>=10240`；内存用 **`GlobalMemoryStatusEx` 的物理总量**而不是可用量——可用量随浏览器浮动，同一台机器十分钟后结论就翻面；**检测失败一律放行**（「检测不出来」不等于「不满足」）；阈值只有 `MIN_LOCAL_AI_GB` 一处；注入点 `ETYMOLOGY_FAKE_MEM_GB` / `ETYMOLOGY_FAKE_WIN_BUILD` 用来真跑到低配分支）；③ **首次启动免责声明**（`web_service/consent.py` + `frontend/vue_latest/js/consent-module.js`：判据是 `accepted is True` **且**版本相同——版本号只认后端 `DOC_VERSION`，客户端传什么都不看；**显示 fail-closed、记录 fail-open**，写不进去时给一条显式的「仍然进入（本次不记录）」；遮罩 `z-index 20000` 压过 AI 设置 3000）；④ **帮助与 FAQ** `help-module.js`（顶栏「? 帮助」→ 环境表 + 7 条 FAQ；**所有路径问 `/api/sysinfo`**，一个都不写死——打包后用户目录由 `paths.py` 决定、还能被环境变量改道；「打开文件夹」**只送键** `log`/`user`/`data`，非法键零请求；帮助页**只读**）；⑤ **运行库依赖先量后决定** `tests/check_runtime_deps.py`（直接读产物 **29 个二进制 / 202 条 PE 导入边**，实测**零缺口** → 结论是「这个包不需要 vc_redist」；清单由 `--freeze` 落成 `build/windows/runtime_deps.json`，`.iss` 的静默检测从它派生，**不许手抄**；仍然**不**静默装 redist——那要管理员权限，与 `PrivilegesRequired=lowest` 冲突）。**新增 3 个后端模块 + 4 条路由（`/api/sysinfo`、`/api/app/open-folder`、`/api/app/firstrun`、`/api/app/consent`）→ 两套号第四十五次同步。** 守卫 `check_defense.py` **5 节 114 项**（含真子进程跑崩溃日志与 consent、vm 里跑两个前端状态机）/ `check_runtime_deps.py` **16 项**（`--compile` 调 ISCC 真编译通过）/ `check_help_gate.js` **45 项**；假绿 `_falsify_v1181.py` **31 变异 94/94 HIT** + `_falsify_v1181_deps.py` **5 变异 16/16 HIT**；规模 96,066 → 100,620（+4,554））；上一版 **V11.80**（`APP_VERSION` = V11.80，**`API_VERSION` 停在 V11.78** —— 本版只改前端资源：`index.html` 头两行原来是 unpkg CDN 的 Vue 与 Cytoscape，**断网 / CDN 被墙就整站白屏**，而所有无头测试都照不出来（`vm` 直接 require `js/*.js`，那两个文件根本不加载，cytoscape 还是桩）。改法：两个库落成 `frontend/vue_latest/vendor/` 本地固定副本（Vue **3.5.44** prod 170,605 B / Cytoscape **3.28.1** 365,827 B + 两份 MIT 全文 + `MANIFEST.json` 记 sha256），`index.html` 两行 `<script src>` 指过去、顺序不变（顺序 = 依赖顺序）。**真断网实测**（Edge 无头 + `--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"`）：改前 `data-v-app` **0** 次、dump 321,289 B（= 未编译模板原样留着，白屏）；改后 **1** 次、9,662 B。守卫 `check_offline_assets.py` **7 节 22 项** + `_falsify_v1180` **9 变异 28/28 HIT**；规模 95,431 → 96,066（+635）。）；上一版 **V11.79**（`APP_VERSION` = V11.79，**`API_VERSION` 停在 V11.78** —— 本版**一行后端代码都没改**，只给 V11.78 的四态补一个界面入口：顶栏「⚙️ AI 设置」按钮 + 760px 弹窗（当前状态 / 模式四选一 / 7 条服务商预设 / 本地与在线地址 / Key / 测试连接 / 保存 / 清除配置 / 重新读取）。新增 `ai-settings-module.js` **318 行** + `api.js` 的 `AIConfigAPI`（**+56**，AI 三个接口只在这里出现）+ `app.js` 一个 `aiSettings` 对象（**+33**）+ `index.html` **+168** + `style.css` **+393**。**四条硬边界**：Key 不落地（不写 localStorage/cookie，存完与关窗即清空）、不直连厂商（模块内 **0 个 `fetch`**，厂商域名只出现在 `PRESETS` 且必须 https）、Key 不回显（后端连长度都不给 → 掩码是**常量** `••••••••`，「截几位」根本不存在）、「测试连接」不是只读探测（`persist:false` **不写盘但立即生效**，界面明写「已临时生效、未写盘」）。守卫 `check_ai_settings_frontend.py` **10 节 44 项** + `_falsify_v1179.py` **10/10 HIT**；无头新增第 35 节 9 项。**两套号第二次分开（第一次 V11.46），不是漏改**）；上一版 **V11.78**（`API_VERSION` = `APP_VERSION` = V11.78，第四十四次；后端新增 `web_service/ai/` 包（**AI 后端唯一出口**：`config.py` 四态模式 + `apply_cli()` 唯一优先级 + key 只写不读 / `providers.py` 三家后端 + **真探针** + 降级链 / `__init__.py` 门面），`ai_helper` 出网收口到唯一一处 `_chat()`，`web_api` 新增 7 个 `--ai*` 参数（`default` 全 `None`）+ 2 个 `/api/ai/config` 路由（POST **仅本机**）+ `/api/ai/status` 重写；**无 AI 时 `/api/search`、`/api/word/<w>` 与有模型时逐字节相同**，`/api/ask` 改 `200` + `answer: null` + `answer_available: false` → 两套号同步；**前端也真改了**：`ai-module.js` +41 / `ai-advice-module.js` +17，无新模块）；上上版 V11.77（新增 `web_service/paths.py` 平台路径唯一出口，13 个模块 19 处 `dirname(dirname(abspath(__file__)))` 全换掉，两个可写库迁出安装目录）；再上一版 V11.76（四个静默缺陷：主库只读 + 启动五道闸门 / `--host` 默认 `127.0.0.1` / 删空转的 `--api-key` / 日志目录绝对化） |
| 交付 | 冻结 exe **11.121.0.0**（**123 文件 / 35,679,166 B**，PyInstaller 体检 44.4 s，PATH 剔掉 1 条 WPT 污染源）/ `EtymologyRAG-Setup-11.121.0.0.exe` **16.6 MiB**（17,369,176 B，ISCC rc=0，sha256 `c34da20c`）/ `EtymologyRAG_11.121.0.0_x64.msix` **18.6 MiB**（19,473,135 B / **128 文件**回读一致，自签 `C297929C`，sha256 `6afd64d2`）/ `EtymologyRAG_11.121.0.0_x64-withdata.msix` **891.5 MiB**（934,774,998 B / **138 文件**，sha256 `e17fb51a`）/ 词库包 `EtymologyRAG-Data-2026.11.exe` **832.9 MiB**（873,329,322 B，sha256 `d8f08aee`；**本版未重打** —— 词库字节未变、落点逻辑自 V11.92 起没动）。包内前端已抽查：`_internal/frontend/vue_latest/index.html` 带 `v-cloak`、`style.css` 的 `.consent-more` 是实白衬底、`app.js` 是 V11.121 |
上一版 **V11.61**（**`detect_question_type` 的 4 条 `.*` 死配置必须真的能命中（判据换成「最具体者胜」）** —— V11.60 收尾时列的「下一个候选 ⑦」）。
⚠️ **开工先量这张卡自己，量出来的第一句就得改措辞**（`tests/measure_question_type.py`）：
卡片写「永远匹配不上」，实测**字面打出 `.*` 三个字符照样命中 4/4** —— 这不是「实现坏了」，
是「**意图覆盖为 0**」。判据方向写错，结论就会把「配置没写对」讲成「代码有 bug」（铁律 8）。
⚠️ **卡片完全没提、但更严重的问题：跨类型遮蔽**。旧判据 `if kw in question_lower: return`
是「第一个命中胜出」→ **谁在 dict 里靠前谁赢**：`story`(第1类) 抢走 `history`(第7类)、
`sentence`(第4类) 抢走 `in this sentence`(第5类)、`不同`(第3类) 抢走 `不同含义`(第5类)。
全表 **12 对**跨类型包含关系、**3 对真遮蔽**；**24 条无争议样本错判 7 条（29.2%）**。
⚠️ **后果不是「降级」是「给错指令」**：`build_context` 里有 **6 个 system_prompt 专用分支**
（覆盖 8 类）+ **4 组【重要提醒】**，每段都是一整页角色与格式要求。
**改法三件**：① 匹配从子串换成 `re.search`（4 条正则真生效；其余 76 条不含元字符、
与子串**完全等价**，行为不变）；② 判据换成「**匹配跨度最长者胜**」
（跨度 = `m.end() - m.start()`，越长 = 覆盖越多原文 = 越具体；平局才按表里先后）；
③ **两条配置真的改**：`给我.*句` → `句子`（原正则要求句首是「给我」，「用 take 造几个句子」
永远漏）、`什么意思.*上下文` → **双向**（原方向把「上下文在前」的说法全漏 —— 而那是更常见的说法）。
**设计验证**（同样 24 条样本的错判数）：改前 **7/24** → 只换判据 4/24 → 加语义化 2/24 →
**落地判据 1/24**；内置 5 条真实文案 **0 变化**。
**可测性**：编译逻辑抽成模块级 `_compile_question_patterns()` —— 非法正则退回 `re.escape`
并记进 `question_pattern_fallback`（以前直接扔进 `re.search` = 一次提问一个 **500**；
守卫 §3 是真的喂了一条 `C++(unclosed` 进去，不是自己模拟）。
后端动了 → `API_VERSION` **V11.61**（第二十八次）。新守卫 `tests/check_question_type.py`
**59 项 / 10 节**；回归 **24 套全绿**；假绿 `_falsify_v1161` **8/8 + 反向 1/1 全 HIT**。
代码 **72,265 → 73,329（+1,064）**。　｜
上一版 **V11.60**（**`--xxx-db off` 必须真的关得掉：7 个小库的开关从两态改成三态** —— V11.59 收尾时列的「下一个候选 ⑥」）。
⚠️ **开工先量这张卡自己，量出来的比卡片写的深一层**（`tests/measure_db_off_switch.py`）：
卡片只说「对主接口不生效」，实测传 `off` 之后**仍然开着 6/6**；而显式 `set_xxx_db(None)`
**只有 0/6 真关掉** —— 也就是**连手动关都关不掉**，接口层 **4/4** 关不掉只是它的下游表现。
⚠️ **根因不在 `web_api.py:1837`，在 `db_path()` 自己**：`return _DB or _default_db()` ——
`None` 被 `or` 当成「没设置」，于是**「关闭」和「没设置」是同一个值**，「关掉」这件事
在类型上就不存在（新增铁律：两件事必须是两个状态，不许靠 `None` 兼任）。
**改法三件**：① 新增 `web_service/db_switch.py`（唯一实现）：`DbPath` 三态
（未设置 / 关闭 `OFF='off'` / 指定），`path()` 在关闭时返回 **None**；`resolve()` 是全项目
**唯一**比较 `== 'off'` 的地方（以前每个模块各判一次）；`reason()` 把「关掉」与「没建」
分成 `db-off` / `db-missing`，配 `is_down()` + `DOWN_REASONS` 给调用方判。
② 六个查询模块 + `cooccurrence.py` 的 `if not os.path.exists(p)` 全改成
`if not p or not os.path.exists(p)`。③ `web_api.py` 的六个开关统一走
`db_switch.resolve(getattr(args, '<x>_db', None))`，**删掉 6 处手抄的默认路径**（第二份清单）。
⚠️ **三个真踩到的坑**：① `path()` 第一次真的返回 `None` 之后，六个查询入口**全崩**
`TypeError: _path_exists: path should be string…not NoneType` → HTTP **500** —— 这条路径
**从来没被执行过**（铁律 36：死代码不是没风险）；② 原因只有 `db-missing`，于是
「**被关掉了**」被报成「**没构建**」（一句谎话）→ 新增 `db-off` + 前端 4 个模块 + 4 处模板文案；
③ `cooccurrence.db_path()` 委托 `collocation.db_path()`，所以**关搭配库必须连共现网络一起关**。
⚠️ **两个验证侧的坑**：`OFF = 'off'` 是 `CLI_OFF = 'off'` 的**子串**，假绿锚点必须带前导换行；
源码断言不能裸 grep —— `_DB = None` / `_DB or _default_db()` 在**注释**里也各有一份
（守卫第一版把 6 个模块全判红，代码其实是对的）→ 改用行锚定正则。
`word_family` 是**唯一本来就能关掉的**（它的 `is_ready()` 没有 `_default_db()` 兜底）→
保持旧两态，只在 `web_api` 里把 `OFF` 翻成 `None`；它的 3 个两态 setter 作为「已知未修」
由守卫 §9 报数（不许静默）。
**真起服务验证**（不用 `test_client`）：`python web_api.py --db … --port 5098
`--ecdict-db off --oewn-db off --cmudict-db off --colloc-db off` → 启动日志
`已启用 3/7（zipf, family, polarity） | 关闭 ecdict, colloc, oewn, cmudict`；四个接口全部
`available=false` + `reason=db-off`；`/api/stats` → `version: V11.60`；`/` → **200**。
后端动了 → `API_VERSION` **V11.60**（第二十七次）。新增守卫 `tests/check_db_switch.py`
**74 项 / 10 节**；回归 **24 套全绿**；假绿检验 `_falsify_v1160` **8/8 + 反向 1/1 全 HIT**。
代码 **71,294 → 72,265（+971）**。　｜
上一版 **V11.59**（**引用条目被截断了多少，必须说出来** —— V11.58 列的「已知未修 ④」）。
⚠️ **开工先证伪这张卡自己**：单子写「`take` 有 927 条关系、被 `query_network` 截掉」—— 量完 **927 这个数是对的，背锅的接口错了**：`query_network` 走另一条路，真正砍它的是 `_build_citations`（铁律 60 的第二次：清单是上一版的结论，不是这一版的证据）。
⚠️ **实测比卡片写的严重得多**（`tests/measure_citation_truncation.py`，取**关系最多的 300 个词**看最坏情况）：能引用 **195,665** 条、实际只给 **5,858** 条，**真截断 97.0%**（189,807）；**300/300 个词全被截**；**281/300（93.7%）的词至少有一个关系类型一条都没进**；去重（`seen`）吃掉 **0 条** —— **截断与去重必须分两个数报**，混在一起会虚报损失（铁律 38）。
⚠️ **第二个发现：每类 5 条是按 `relation_type` 的字母序取的**。`query_word_info` 的 `SELECT * FROM relations WHERE word = ?` **没有 `ORDER BY`**，实测走 `idx_relations_word_type(word, relation_type)` → `antonym` 永远第一、`derivation` 永远第二（而它往往条数最多：`time` 有 1,182 条）、`synonym`/`verb_group` 永远最后，**与信息量无关**。本版**不换顺序**（那是另一个决定），只把它说出来。
⚠️ **第三个发现：总数上限会「饿死」用户问的第二个词** —— 最常用 60 个词里 **58 个（96.7%）单靠自己就能吃满 20 条**，所以一次问两个词时第二个词一条都进不来，而 AI 完全不知道。
**改法三件（都是「说出来」，不是「不截断」）**：① 两个上限提为模块级常量 `CITATION_CAP_PER_TYPE=5` / `CITATION_CAP_TOTAL=20`（以前是函数里的局部字面量 = 第二份实现，铁律 1）；② 新增 `_build_citation_stats()`，**同一套循环再不截断地走一遍**，恒等式 `kept + dropped == available` 与 `dropped == per-type + total` 都有守卫钉住；③ 新增 `_render_citation_boundary()`，被截断时在【可引用数据】之后、**【请回答】之前**插一段【引用边界】，**没截断时返回空列表**（不打空标题，V11.50 事故）。
向上兼容：`citations` 每条仍带 `truncated: False`（前端不消费它，但旧调用方读会 KeyError）；`_inject_citations(..., citation_stats=None)` 时不渲染；`/api/ask` 新增 `citation_stats` 字段。
后端动了 → `API_VERSION` **V11.59**（第二十六次）。守卫 `check_ai_context` **679 → 725 项**（新增 §15）、假绿检验 `_falsify_v1159` **8/8 + 反向 1/1 全 HIT**。
⚠️ **踩到驱动器级的新坑并已修进共用实现**：改坏串（12 空格）被 docstring 里**16 空格**那行**包含**，`str.replace(old, new, 1)` 只替换了第一处 = docstring，**真代码一个字没动**，驱动器报 MISS 假绿；反向约束同款再犯（`GUARD_RELAX` 缩进写成 4 空格、实为 10 空格，「删掉判据」一处都没删掉）→ `run_checks` / `reverse_checks` 预检从「`old` 在不在」升级为「**`old` 必须恰好出现一次**」。　｜
上一版 **V11.58**（**【词源】段把结构化的词源链也喂给 AI（涉及语言 / PIE 重建形式 / 直接来源）**）。
：`*pel- (fold)` → `*pel-`、
`-en#etymology 4` → `-en`、`-archy: rule` → `-archy`** —— V11.56 列的「已知未修 ①」）。
⚠️ **分母又变了**：V11.56 记的「554 条」是它自己那版的分母 → 本版在 V11.56 HEAD 上重跑得 **618 条（0.21%）**，
分母 **299,772** 条活词素（= 299,808 − 36，正是 V11.56 F3 剔掉的量，两边对得上）。
⚠️ **「含空白」那一桶不是波及面**：剥注解的函数挂在渲染循环里、对**所有 form** 都跑 →
全表实测改 **514 条**，其中 **113 条根本不含空白**（`al-#etymology_2` / `an-#prefix_2`，锚点直接粘在词缀上），
只看那一桶**少报 22%**；剥完变空被 `_usable_morph_form` 剔 **1 条**（`(di-)`，要报数）。
⚠️ **三刀各有停手条件**：① `#anchor`（连尾部 ` \d+` 一起吃，否则剩个光秃秃的 `4`）；
② ` X: 释义`（**只有 `:` 后紧跟空白**才算 —— `bꜣjr b-ba-a-y:r*z1-p1` 是埃及学转写，不许动）；
③ `(...)`（**只剥独立成 token 的那一对**，配不成对 → 整条原样返回）。
⚠️ **第③刀是命门**：括号在这一段是**两套记法** —— `*(s)ker-` 的 `(s)` 是 **s-mobile**、是词根拼写本身；
照「剥所有括号」写会削掉 **54 条**真词根（`circle`/`crown`/`crest`/`corona` 全是这条 PIE 根）。
全表内嵌括号 **470 种取值 / 1,217 行**，被本函数削掉 **0**。
⚠️ 顺序也是设计：剥注解必须排在 `_is_gloss_morph_form` **之前**，剥完**再过一遍**占位符判据。
定向样本（按目标行反查 40 词，「改之前」检出 `c204355` 实跑）：段落字符 **2,778 → 2,372（−14.6%）**、
**40/40 全变**、左括号 **23 → 2**、整段消失 **0**。有意留下 `plain` **141**（87 种噪声 token，要词表）
与 `pie` **71**（真 PIE，空白是本体）。后端动了 → `API_VERSION` **V11.57**（第二十四次）。
守卫 `check_ai_context` **575 → 641 项**（新增 §13）、假绿检验 `_falsify_v1157` **8/8 + 反向 1/1 全 HIT**　｜
上一版 **V11.56**（**【词素切分】不许有逗号串 form：`-āx, -ācis` → `-āx/-ācis`**
—— V11.55 列的「已知未修 ①」）。⚠️ **不抄上一版记的数**：V11.55 分桶时的「逗号串 759」是**当时**的分母，
它自己的判据落地后已吃掉 **503 条** → 本版重跑：当前 HEAD 上**活着**的真词素 **299,808** 条、
含逗号/分号的 **303 条（0.10%）**、受影响词 **284 个**。
⚠️ **「逗号串」是三桶，不是一个动作**：F1 **156**（成员全是词缀/PIE 写法）**归一全留**；
F2 **111**（词缀 + 光秃英文词，`bio-, life`）**剥掉那个成员**；
F3 **36**（一个词素写法都没有，大半是语言码 `gmw-cfr,lb`）**整条剔**。
⚠️ **方向是「归一」不是「拆成多条」**：段里 ` + ` 表示「由几个成分构成」，写成 `-āx + -ācis`
就是**谎报组合关系**（在 156 条 F1 上安全的只有 **0 条**）；用 `/` + 总纲第 9 条补「`/` 是异体、不是相加」。
⚠️ 形态判据抽成 `_is_affix_shape` / `_is_morpheme_shape` 两层且**不许合并**——合并会让 V11.55 的
「不含 `*`」子句被双重保护、假绿 B 项失去鉴别力（**本版真 MISS**）。
定向样本（按目标行反查 40 词，「改之前」检出 `8d6d77b` 实跑）：段落字符 **4,175 → 3,962（−5.1%）**、
**40/40 全变**、1 个词整段空、词素行里的逗号 **59 → 0**；全表成员 **649 → 446**（丢 203 个）。
后端动了 → `API_VERSION` **V11.56**（第二十三次）。守卫 `check_ai_context` **516 → 575 项**
（新增 §12）、假绿检验 `_falsify_v1156` **8/8 全 HIT**（8 正向 + 1 反向）　｜
上一版 **V11.55**（**【词素切分】不许有英文释义 form：`agent-noun suffix`、`110-year old` 剔出去**
—— V11.54 列的「已知未修 ①」）。先量形态：前四版过滤后**还活着**的真词素 **302,883** 条里，
form **带空白**的 **3,951 条（1.30%）**，**全在 etymology_db**（morpholex **0 条**），
影响 **3,377 个词**。
⚠️ **最要紧的一步：「带空白」不是一种垃圾，是三种** —— 分桶之后才看得清：
纯英文释义 **2,638**（`agent-noun suffix`）**该剔**；逗号串 **759**（`-āx, -ācis`）**是多个真词素，不该剔**；
带词缀形态 **554**（`*pel- (fold)`、`-en#etymology 4`）**词根是真的，不该剔**。
→ **「含空白就剔」这条最直观的判据会连坐 876 条真词素**，被否掉。
判据 `_is_gloss_morph_form` 是**形态规则，不认识 "suffix" 这些词**，
三条同时成立才算释义（含空白 + 不含 `*` + 没有任何 token 以 `-` 首尾）。
被判成释义的 **3,075 条**抽**两端各 12 条 + 中段随机 30 条**（seed 20261019）逐条人工核对，**零误伤**。
⚠️ **120 词抽样这一版是空转**：那批抽样**一个都没碰到**目标数据，`0 → 0` 看着像什么都没改 →
另捞**定向样本**（全表捞出 40 个真受影响的词，「改之前」检出 `e26838b` 加载上一版同名函数实跑）：
段落字符 **2,642 → 1,226（−53.6%）**、整段消失 **15 个词**。
⚠️ 本版**只做纯英文释义那一刀**，另两类**故意留着没动**：逗号串 759 条可先**拆开**；
`*pel- (fold)` / `-en#etymology 4` 那 554 条可**剥**括号释义与锚点（跟 V11.54 剥尖括号同一套路）。
后端动了 → `API_VERSION` **V11.55**（第二十二次）。守卫 `check_ai_context` **440 → 516 项**
（新增 §11）、假绿检验 `_falsify_v1155` **8/8 全 HIT**（8 正向 + 1 反向）　｜
上一版 **V11.54**（**【词素切分】不许有内部标记：`-er<id:occupation>` 只显示 `-er`**
—— V11.53 列的「已知未修 ①」）。先量形态：真词素记录 **319,072** 条里，form **含 `<…>`** 的
**13,729 条（4.30%）**，**全在 etymology_db**（morpholex **0 条**），`Counter` 全取值后是
**20 种形状**（`<id:…>` 12,164 / `<t:…>` 990 / `<pos:…>` 682 / `<alt:…>` 312 / `<ety:…>` 232 /
HTML 残留 …），其中 `<ety:der<la:-ārius<id:adjective>>>` 是**嵌套**的。尖括号里装的
**没有一个字是词素怎么写**（义项 id / 词源模板 / 异体 / 释义 / 语言码 / HTML 标签）。
判据是**形态规则**（见到 `<…>` 就剥，剥完再交给 V11.53 的 `_usable_morph_form` 复判），
**不是 key 清单**——清单不会自己长。三条「不许」各有真样本在守：
**不许只剥一次**（嵌套必须从内往外循环）、**不许硬截断**（`gaijin` 的
`foreigner, outsider” < “non-relative` 里那个 `<` 是**真的小于号**表示「源自」，
配不成对就得原样返回）、**不许连坐到详情行**（morpholex 的 `切分={<pre<(sume)}` 里 `<`
是它自己的括号记法，两套记法）。两个候选比误伤才定：剥标记只剔 **12 条**、整源静默 **0**；
整条丢会剔 13,729 条、让 **11,237** 个「词 × source」说不出话。
120 词抽样（「改之前」是检出 `102466e` 后加载上一版同名函数跑的）：渲染变了 **3 个词**
（`beatles` / `refusal` / `polar`）、内容行 **94 → 94**、段落字符 **4,350 → 4,232**、
**词素行带尖括号的 3 → 0**、详情行保留 morpholex 记法的仍是 **5**（不许连坐）。
**这一版是「改写」不是「删除」**——保住了 13,717 条真词素的书写形式。
⚠️ **主动丢掉的信息要报数**：尖括号里 **1,732 条是释义性内容**
（`<t:…>` 990 / `<pos:…>` 682 / `<gloss:…>` 57 / `<lit:…>` 3），在总纲第 9 条讲一次。
⚠️ 量到但**本版没动**的：**2,264 条 form 是英文短语而不是词素**
（`-bie → descriptor-form nominal suffix`、`-dilol → β-adrenoceptor antagonist`、
`-andly, -andlike` 逗号串）—— 含字母、形态规则盖不住。
后端动了 → `API_VERSION` **V11.54**（第二十一次）。守卫 `check_ai_context` **387 → 440 项**
（新增 §10）、假绿检验 `_falsify_v1154` **8/8 全 HIT**（8 正向 + 1 反向）。
⚠️ 本版两处自家翻车：测量脚本 D-6 判据写宽了（把详情行里合法的 `<` 当没剥干净，误报 5 词）；
假绿 B 第一版把 `while` 换成 `if` → `break` 跑到循环外 `SyntaxError`，守卫是**崩了**不是红了　｜
上一版 **V11.53**（**【词素切分】不许有占位符 form：`decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`、`rickshaw → -` 剔出去**
—— V11.52 列的「已知未修 ①」）。先量形态：真词素记录 **319,072** 条里，form **一个字母/数字都没有**的
**16,177 条（5.07%）**，**全在 etymology_db**（morpholex **0 条**），取值只有 **7 种**
（`-` 15,922 / `*` 248 / `-'` `-&` `->` `*(` `*⏎*(*` 各 1–2 条）—— 没有一条有语义。
判据写成**形态规则**（「有没有字母数字」）而不是白名单：白名单会漏第五个值。
⚠️ **不许写正则字符区间**：第一版用 `[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF]`，
把 `-ский`（西里尔）/ `ἀ-`（古希腊）/ `*板橋`（汉字）等 **455 条真词素**判成占位符
→ 必须走 Unicode 属性 `str.isalnum()`。改法：新增纯函数 `_usable_morph_form`，
并把 V11.52「词素行与详情行同进同退」推广成「不出词素行 ⇔ 不出详情行」（`trivial`
集合改名 `silent`）；**改之前先量波及面**：详情键只出现在 morpholex 的 **68,617** 行、
三者同时出现、且这 68,617 行全都有至少 1 条真词素 → 推广影响面 **0**。
120 词抽样（「改之前」是检出 `dad3cbb` 后加载上一版同名函数跑的）：含占位符的词
**15 个（12.5%）**、内容行 **96 → 94**、段落字符 **4,440 → 4,350**、
有内容的词 **62 → 60**、2 个词整段消失（`california` / `ecranche`）；
**全表 9,471 个词的 etymology_db 会因此整源静默**（占受影响行 58.6%）。
⚠️ 量到但**本版没动**的：21 条字符串化空值（`null` 15 / `nan` 3 / `none` 2 / `na` 1）
—— 含字母、形态规则盖不住，开名字黑名单风险更高。
后端动了 → `API_VERSION` **V11.53**（第二十次）。守卫 `check_ai_context` **328 → 387 项**
（新增 §9）、假绿检验 `_falsify_v1153` **8/8 全 HIT**（8 正向 + 1 反向，
C 条盯的就是上面那个真事故）　｜
上一版 **V11.52**（**【词素切分】不许有平凡切分：`three → three`、`gives → give` 剔出去**
—— V11.51 留的第 ① 张卡片）。先量形态：morpholex 的 **31,116** 条单词素记录里
form == word 的 **45.7%**、`word = form + 屈折尾` 的 **48.3%**，合计 **93.4%** 是零信息。
**81 种尾巴里没有一个是派生词尾**（`+s` 7,317 / `+ing` 2,133 / `+ed` 2,002 / `+d` 1,252 /
`+'s` 727 / `+es` 522，其余 74 种是双写末辅音 + ing/ed）→ 判据**只认屈折词尾**。
**先把两个候选判据拿去比误伤**（120 词抽样上两者完全等价，都剔 54 行）：
拟议判据在 PIE 词根链上只剔 436 行（409 同义反复 + 27 真屈折），而
「form 是 word 的前缀」会剔 2,862 行、其中包含 `-acal → -ac` 这种真词素关系。
改法：`INFLECTION_TAILS` / `DOUBLING_TAILS` + `_is_inflection_of` / `_is_trivial_morph`
两个纯函数，`_render_morpheme_block` 多一个 `word` 参数，**平凡 source 整源不出**。
120 词抽样：内容行 **204 → 96（−52.9%）**、有内容的词 **80 → 62**、
18 个词整段消失并如实报缺失。**改动前那几行是 `git worktree add` 检出 `7539ff9`
后用上一版同名函数跑出来的。** ⚠️ V11.51 的正向夹具 `videos` / `programme` /
`tweeted` / `gives` **在本版全部变空**（它们的数据本身就是平凡切分）；
⚠️ 假绿检验第一版 **1 个真 MISS**：判据改成 `len(forms) == 1 and True` 时守卫全绿 ——
没人盯着「单词素但 form 与查询词无关」这种情况。
后端动了 → `API_VERSION` **V11.52**（第十九次）。守卫 `check_ai_context` **240 → 328 项**
（新增 §8）、假绿检验 `_falsify_v1152` **9/9 全 HIT**（9 正向 + 1 反向）　｜
上一版 **V11.51**（**【词素切分】只认真词素，kaikki 的 98.8 万条屈折形式剔出去**。
判别式是先量出来的：kaikki 988,643 条里**带 `type` 的 0 条**，另两个源 **100% 带**
→ 零误伤零漏筛。**先量清楚该剔还是该留**：ecdict 的 `inflections` 已给过 36.5%，
剩下 63.5% 里 50.9% 是平凡形式，非平凡又没被覆盖的那批实测全是 obsolete 异体拼写
（`three → thre/þree/threy/thrie`）与 Wiktionary 误解析 → 没有一条有价值，
正解是剔掉。报数**不逐词写**（实测会让 prompt 净变长），改在总纲第 9 条里一次讲清。
改完：81 行假词素 **→ 0**，13 个只有 kaikki 的词整段消失，
单次问答净收支 **+131 字符**。守卫 **179 → 240 项**、`_falsify_v1151` **8/8 全 HIT**；
⚠️ 第一版假绿检验跑出 **3 个 MISS，全是守卫自己的毛病**）　｜
再上一版 **V11.50**（AI 提示词里的「词素切分」不再挂空标题、不再假报已提供 ——
`etymology_detail` 列 238 万行 100% 非空 → 旧判据恒真 → 标题 100% 会打、22.5% 底下是空的。
**先量清楚该补还是该删**：被忽略的 15 个键逐个全表数过非空行数，**没有一个是词素**
→ 正解是删标题。改法是把顺序反过来：**先渲染成行、有内容才打标题**，
【数据边界】用同一个 `bool(morph_lines)`。改完：空标题 **27 → 0**、谎报 **120 → 0**。
守卫 **146 → 179 项**、`_falsify_v1150` **7/7 全 HIT**）　｜　再上一版 **V11.49**（**AI 深度分析终于拿到另外 6 个小库的数据** —— 在此之前
**AI 只连了 7 个库里的 1 个**，而且**不会报错**：`ai_helper.py` 一个小库模块都不 import、
`AIHelper` 只收主库路径，prompt 照常生成、回答照常返回，
用户看到的「数据库中没有相关信息」和「AI 偷懒」**长得一模一样**。
先量：`tests/measure_ai_context.py` 分层抽样 120 词（seed 20261018），
小库里有 **3,671 条**事实 AI 一条都看不到，命中率 ecdict **74.2%** / wordfreq **70.0%** /
cmudict **68.3%** / word_family **61.7%** / collocations **54.2%** / oewn **49.2%** /
polarity **20.0%**。最刺眼三条：主库 `definitions` **含中文 0.00%**
（前 4000 行实测）而 ecdict 有 74.2% 的中文释义 → AI 一直在**自己翻译英文释义**；
快捷提问就有「用这个单词造几个例句」而 336 万行搭配库一条拿不到；
问「这个词常不常用」时 70% 有数据却只能答「没有相关信息」。
改法：`AIHelper` 新增 `extra_db` + `_query_extra_sources()` + **纯函数**
`_render_extra_sources()`，prompt 新增【补充数据】段（中文释义/考纲标签/变形 →
zipf 词频档位 → 真实语料搭配（左/右 × 实词/虚词）→ 同族词 → 词网义项 → 美式读音 →
情感倾向），**有上限就必须报数、没内容就不打标题、缺哪些源写进【补充数据边界】**，
情感沿用 `polarity.py` 的**五态口径**（`bank` 要写明「有原始分但未达门槛」、
`people` 要写明「不是中性，是未标注」、正值带 `+` 并写「偏褒义」）。
跨层抽样 40 词：prompt **3,954 → 4,584 字符（+16%）**、**30/40** 的词第一次拿到补充数据。
「关掉某个库」与主接口是**同一个开关**（`--xxx-db off` → 传 `None`），
启动日志打印 `V11.49 补充库接入: 已启用 7/7` —— **这个数字当场抓出了第一版的全关 bug**
（「命令行没传」和「显式关闭」都写成 `None` → 7 个源全关，界面上毫无异常）。
后端动了 → `API_VERSION` V11.47 → **V11.49**（第十六次；V11.48 只改前端，API 号跳过）。
守卫：新增 `check_ai_context` **146 项**、假绿检验 `_falsify_v1149` **7/7 全 HIT**）　｜　上一版 **V11.48**（ —— 用户一眼看出来、量下来确实是 bug：面板 `#cy-graph` **761×411**（长宽比 1.85），而 `take` 的图收敛成 **820×2056**（**0.40**），`fit` 后 zoom **0.171**、字号 **≈2.9px**、**横向只用 15.8%**。三个猜测逐个量掉：① 起点/随机性（全 `(0,0)`、半径 300 圆环、横条、竖条五种起点都收敛到 **0.36–0.41**；`randomize:true` 让 51 个节点全动但仍 **0.382**；headless 合成星图**同参数 0.998** → 引擎不背锅）；② 间距（`idealEdgeLength` 150→70、`nodeRepulsion` 12000→3000，zoom 只到 **0.180**）；③ **节点太宽**（强制成 200/120/60 → 长宽比 **0.392 / 0.582 / 0.816**，最宽的是习语 440px）—— **力导向解横向碰撞最省事的办法就是把宽盒子往竖里堆**。改法：**星形图**（一个中心词 + 一圈叶子，且其它节点度数为 1）不再交给 `cose`，改按**容器长宽比**摆椭圆环，`k` 取「放得下的最大个数」（真实宽度 + 6px 间隙判重叠），放不下的**不删只 `display:none`** 并在顶栏**报数**；半径按**比例**内缩（固定像素内缩会把椭圆压得比面板更扁，正是要修的东西）。真浏览器：zoom **0.171 → 0.783**、字号 **2.9 → 13.3px**、横向占用 **15.8% → 72%**、**0 重叠**、画 **17/51**；`biology` zoom **0.839**；双击展开后自动回 `cose` 且**先复位上一轮的 display**（63 节点 / 0 隐藏 / 深度 2）。**后端一行没动** → `API_VERSION` 停在 V11.47、`APP_VERSION` = V11.48。守卫：无头 harness 第 **31** 节（3 组几何算例 + 接线检查，重叠**独立复算**）、假绿检验 **7/7** 全 HIT）　｜　上一版 **V11.47**（**体检后的两项修复**：① `oewn.db` 的 `synset_domain` / `antonym` 缺 `(pos,off)` 索引，被 OR 链查成 **SCAN**（8.80 / 4.80 ms）→ 补索引后 **0.29 / 0.29 ms**，但 `/wordnet` 端到端只省 **3–8 ms**（Python 占大头，不夸大）；② 关系列表在**三个视图**里都 `slice(0, 30)` 且**不报数**（侧栏写「927 / 927 条」）→ 统一 `relationLimitOf` / `relationHiddenCount`，报出剩余并支持一键展开（真浏览器 223 → 463，正好 +240）。**先量后改**：三支测量脚本证明连接池上限只有 **4%**（开满 8 库 3.5 ms）、主路由 **SQL 8 ms vs Python 93 ms**，两项优化都**没做**。`API_VERSION` V11.45 → **V11.47**（第十五次），`/wordnet/status` 新增 `indexes` 探针。守卫 `check_oewn` **194**、无头 harness 第 **30** 节、假绿检验 **7/7**（含真库 `DROP INDEX`））　｜　上一版 **V11.46**（**真人验收（V11.32～V11.45）：整站白屏了 19 个版本 + 搭配语料名说假话** —— `index.html` 第 2047 行 `:class="['cz-blank', { revealed: quizAnswered }"` **少一个 `]`**（V11.27 提交 `85385b3` 引入）。前端是 **in-DOM 模板**（`mount('#app')`，模板 = `#app` 的 innerHTML），**一个表达式写坏 = 整份模板编译失败 = `App` 拿不到 render 函数 = 一张全白页面**（`#app.children.length` = 0、`innerHTML` 长度 0、`body.innerText` 空）。它躲过了**当时所有**检查：`/` 一直 200、`curl \| diff` 与源文件完全相同、后端探针全绿、无头自查读代码不编译模板、控制台只有一条 `[Vue warn]`、`pageerror` 为空 —— **判据只有一条**：`document.getElementById('app').children.length` 必须 > 0。第二处（同一场验收）：搭配面板把语料名写死成「Brown」，而后端 `stats.corpus` 自 V11.42 起就是 `brown.zip+OANC`（1,160 万词符）→ 同一页的词族徽章写着「Brown + OANC」，**一页两句话互相矛盾**；新增 `collocCorpusLabel` 读 `stats.corpus`、模板三处改用，并把「约 97% 在百万词语料里没出现过」这个**已经复现不出来的数字撤掉**。**后端一行没动** → `API_VERSION` 停在 **V11.45**、`APP_VERSION` **V11.46**（V11.19 起两套号第一次分开）。新增守卫 `check_template_expressions.py` **22 项** + 假绿检验 **5/5** 全 HIT，并把 `reverse_checks()` 提到共用驱动器、V11.45 那套重跑仍 **6/6**）　｜　上一版 **V11.45**（**共现网络（T10 第 7 项）** —— 回答的不是「这个词跟谁一起出现」（那是 V11.36 的搭配网络），而是「**它的那群搭配词彼此之间谁跟谁抱团**」：`orchestra` → `metropolitan–opera`(8.9) / `berlin–philharmonic`(8.7) / `chorus–conducted`(6.3)，`radio` → `stations–tv` / `bbc–tv` / `channels–stations`。**不新建库**：同一张 `collocations` 表的**查询时派生视图**（再存一份就是「一个概念两套存储」），九个库一条没动。**不做二阶扩展 —— 量过才放弃**：90% 的二阶词只被 1 个一阶词带出来，按「几个一阶词把它带出来」投票后样例照样是 `new/york/art/area`；做形状 A 是因为实测它有信号（无向边密度 46.5%、过 PMI 门槛 37.0%、98.5% 的词至少留 1 条边）。三条形态坑都量过才动手：① 表是**定向的**，`(a,L,b)` 与 `(b,R,a)` 是同一批事件 → 无向边次数 = 同一 `word` 两侧之和，**两边都加就翻倍**（第一版把 `had–time` 算成 624，真值 312，PMI 只差 1 bit 看不出来）；② 有 **6,692 行自配对**（`had–had`）→ 建边必须排掉；③ `word` 列全是 target 而 `colloc` 有 **28,078 个不是** → 一对词可能只有一侧有行，只能取一侧。**边按 PMI 排不按次数排**（与搭配词相反，量出来的：`beliefs` 按次数第一是 `many–people 529`、按 PMI 第一是 `attitudes–knowledge 5.9`；客观对照端点平均 zipf **4.71 vs 5.10**，平均证据仍有 148 次）。`pmi()` 从 `build_collocations.py` **搬到 `brown_corpus.py`**（查询层不该依赖构建脚本，否则库里那列 PMI 与边上算出的 PMI 会是两个数）。`API_VERSION` V11.44 → **V11.45**（第十四次））　｜　上一版 **V11.44**（**第 7 步的收尾：词族也用现代语料 + 把残留的单字母行删干净**。① 词族排序的**第二信号**（语料词频）原来同搭配库一样建在 1961 年的 Brown 上（**21,569** 词 / `the` 62,713），随机 4,000 个词族成员**只有 3.77% 查得到**；接上同一个 OANC 书面料后 → **68,847** 词 / `the` **674,914**，命中率 **8.68%**（出镜最多的前 2 万个成员 **18.89% → 34.74%**）。**排序口径一行没改**（仍是 Zipf → 语料次数 → 义项数，字典序不相加）：换之前量过，语料大 10 倍也只多盖住 5 个百分点 —— 词族长尾是派生词，这恰恰是 V11.39 把 Zipf 排第一的理由。抽样 300 个词族，**15.3% 的族 top10 有变化**。「用哪些语料」收敛成 `brown_corpus.union_sources()` 一份，但搭配侧仍要**分语料**记账（投票口径），故 `build_collocations.corpora_factory` 保留 —— 不是重复实现。② 搭配库残留的 **20,657 行单字母**（`P & G` 的 P/G、`a k a` 的 a/k/a、`T cells` 的 T）形态上与真词 `a`/`I` 无法区分，**只能按名单删**。删前先量代价：**这个库里 a/I 一条都没有**（Brown 标 `at`、OANC 标 `DT`，都不是内容词）→ 代价为 0，于是守卫判据从「上界 12,000」改成**必须为 0**。删 20,657 行 + 17 个 target，**3,365,017 → 3,344,360** 行，逐行 md5 证明保留行一条没动，meta 同步记账。⚠️ **重建搭配库会把单字母行带回来**（清洗规则进不了共享的 `is_word()` —— Brown 的 `a`/`I` 是真词），**重建后必须补跑 `data_processing/clean_collocations_single_letter.py --apply`**。`word_family.db` 79.3 → **81.2 MB**。**主库与另六个小库一条没动**；**`API_VERSION` V11.42 → V11.43**（第十二次递增）。接口 `ranking` 从 `zipf+brown` 改叫 **`zipf+corpus`**、`signals.brown` 改叫 **`corpus`**，前端徽标上的 **「1961」一并撤掉**）　｜　上一版 **V11.42**（**外部数据源第 7 步：把搭配库换成现代语料（OANC 书面）** —— 搭配网络原来建在 1961 年的 Brown 上（**998,360** 真词），**前 1 万常用词只有 64.71% 能凑出 target**。接入 **OANC 书面**（6,424 篇 / 约 **1,060 万**真词）后覆盖率到 **89.7%**（前 2 万 40.21% → **81.4%**）；`data/collocations.db` **6.4 MB → 145.5 MB**，行数 **149,123 → 3,365,017**，target **11,282 → 39,476**，每 target 平均 14 → **87** 行。适配层**落在唯一实现 `web_service/brown_corpus.py`**（PTB→Brown 映射 + 字符偏移切片 + 句子层 `s`/`u` 双 type），`build_collocations` 改成多语料句子流并支持 `--oanc` / `--oanc-written-only`。**target 判定改成「每个语料各投一票」** —— 旧口径会让 282 个正经词掉出（`act`/`academy`），而看似更宽容的「任一词性够 5 次」实测让 `a` 灌进 11,414 行垃圾；投票口径有「**加语料永远不会减少 target**」这条硬性质且单语料时退化成旧口径（→ Brown 侧逐项可复现）。**换语料炸出两个潜伏 bug**：键打包 `(ti<<16)|ci` 隐含「词表 < 65,536」（Brown 恰好装得下）、`pos_of.get(b,'?')` 挡不住「键存在值是 None」。**清洗脏数据**：`n't` **合并回前一个 token**（还原 Brown 形状，5,006 行 → 0，`don't` 从 0 变成 1,927 行）、单字母碎片按**字符邻接**判（43,997 → 10,620 行）；这两条**只在 OANC 一侧生效**，因为 Brown 不切 clitic（`don't` 489 次是完整词）。** `word_family.db` 虽共用同一个 `brown_corpus`，实测 21,569 词频次逐条一致 → 只有 `collocations.db` 一个库被重建**，主库与另七个小库一条没动；**`API_VERSION` V11.41 → V11.42**（第十一次递增）） |
| 分支 | `feature/morphology-databases`（仓库默认分支；`main` 只有 LICENSE，**永不改动**） |
| HEAD | 以 `git log -1` 为准（写死哈希必然过时；当前主线 **V11.83** = 词库页级加密（SQLCipher，先量后决定、密钥不进仓库）+ **V11.82** = 作者签名暗码与安装包协议页；再往前 **V11.81** = 商店版防御层五连做（崩溃日志 / 环境自检 / 免责声明 / 帮助页 / 运行库先量后决定）、**V11.80** = 前端离线化（Vue / Cytoscape 落成本地固定副本，修断网白屏）；再往前 **V11.79** = AI 设置弹窗、**V11.78** = 三种 AI 模式兼容 —— 新增 `web_service/ai/` 包（`config.py`：四态 `off/local/online/auto` + `MODE_OFF` + `apply_cli()` 唯一优先级实现，判别式 `None` = 没传；`providers.py`：三家后端 + `ProviderError` + `build_chain`/`resolve_chain` + **真探针**（`/api/tags`、`/v1/models`，1.5 s 超时、10 s 缓存）+ loopback 绕系统代理；`__init__.py`：门面），`ai_helper` 出网收口到唯一一处 `_chat()`，`web_api` 新增 7 个 `--ai*` 参数（`default` **全 `None`**）+ 2 个 `/api/ai/config` 路由（POST **仅本机回环**）+ `/api/ai/status` 重写。守卫 `tests/check_ai_modes.py` **9 节 108 项**，假绿 `_falsify_v1178` **10/10 HIT**；**V11.79 只改前端**：`ai-settings-module.js` 318 行 + `api.js` 的 `AIConfigAPI` + 设置弹窗，守卫 `check_ai_settings_frontend.py` **44 项** / `_falsify_v1179` **10/10**） |
| 远端状态 | **以命令为准，本格不记推送状态**（V11.47 起）：`git rev-list --left-right --count origin/feature/morphology-databases...HEAD` 返回 `0 0` 即同步。既定做法：**本地提交后等人点名再 push**；⚠️ 曾长期在这里写「V11.45/V11.46 尚未推送」，推完就变成假话（V11.46 那次留了 3 个提交没记）—— 所以这类**一次性状态不写进状态表**，改成可复算的命令。 |
| 服务端口 | **`5099`** = 当次验收端口（后端进程 V11.19，前端是工作区最新代码 —— Flask 按请求读盘，改前端**无需重启**）。**`5000`** = 当天 09:02 起的旧进程（PID 20748，后端 V11.15），前端同样是工作区最新（当前 V11.28），只有后端 Python 行为落后（缺 V11.16/V11.18/V11.19/V11.28 四处修复）。判断端口新旧要看**功能探针** `/api/word-family/status` 里有没有 `"ranking":"corpus-freq"`，**别看 `/api/stats` 的 version** —— 它只说明后端代码是哪一版，不说明进程重启过（V11.28 起后端版本号虽已递增到 V11.28，但**必须重启进程才会生效**） |
| 后端状态 | **翻译记忆守卫 109/109**（V11.68 新建 `check_translation_memory.py` 11 节：归一化（含 `Polish`/`polish` 反例）/ 表结构与门槛（含全库最长请求 5,171 对账）/ **写路径不建库** / 三条纪律 + 统计分开 / 命中就不再生成（一页 7 条两遍）/ 受控层优先（库里塞错译文）/ 降级不落库 / `--tm-db off` 只关缓存 / 顺序与来源 / 写失败可见 / 账本口径 / 守卫自己没写生产库；假绿 `_falsify_v1168` **11/11 + 反向 1/1**）、同步回归 **16/16**、词族回归 **101/101**、输出编码回归 **6/6**、**术语表守卫 84/84**（V11.66 新建 `check_glossary.py` 9 节：表形状 / 白名单指纹 / 受控位置 10 条反例 / 拼接 / 判据 5 回显桩 / 全库对账 / 死配置 / 结构 / 失败可见）、**判据 6 守卫 19/19 条**（V11.67：§7 由 7 条扩到 19 条，含祖先链 + computed 依赖闭包；全套 179 项）、**翻译契约回归 19/19**（V11.65 起：原 14 条里 §4 的两条钉死了迷你词典的措辞，`happy` 改由 ECDICT 先答后必然红 —— 已改成「必须出中文 + 来源是 ecdict/local_dictionary」，另加「关掉 ECDICT 后迷你词典仍能兜住」）、**搭配守卫 142/142**（V11.43 起又多 3 条：单字母行两侧必须为 0 + 真词 a/I 不许冒出来 + meta 记账对账）、**ECDICT 守卫 232/232**、**极性守卫 170/170**、**当代词频守卫 153/153**（V11.43 起多 13 条：词频语料必须是 OANC 口径 + ranking 改名 + 前端不许有 1961）、**词网义项守卫 194/194**（V11.47 新增 §1b：真库必须 SEARCH + 无索引裸表必须先红的内建自测 + `/wordnet/status` 必须报出索引）、**美式读音守卫 171/171**、**1 跳**共现网络守卫 283/283**（V11.45 新建：不新建库 / 判据唯一 / PMI 公式唯一 / 逐边独立复算 / PMI 序 / 报数 / 内建自测 / 已知未修报数）、**网络守卫 22/22**（V11.44 新建：多样性 / 不退工 / 耗时上界 / 确定性 / 过滤 / 内建自测 / 已知未修报数）、**AI 上下文守卫 725/725**（V11.49 新建 146 项；V11.50 新增 §6 词素切分 33 项 → 179；V11.51 新增 §7 只认真词素 61 项 → 240；V11.52 新增 §8 平凡切分 88 项 → 328；V11.53 新增 §9 占位符 59 项 → 387；V11.54 新增 §10 内部标记 53 项 → 440；V11.55 新增 §11 英文释义 76 项 → 516；V11.56 新增 §12 逗号串 59 项 → 575；V11.57 新增 §13 剥注解 66 项 → 641；**V11.58 新增 §14 词源链 38 项 → 679**；（**V11.59 新增 §15 引用截断 46 项 → 725**）、**问题类型守卫 59/59**（V11.61 新建 `check_question_type.py` 10 节：源码形状不许退回 `kw in question_lower` / 预编译与表一一对应 / **非法正则兜底**（真喂 `C++(unclosed`）/ 表形状（全小写、不许匹配空串、不许重复）/ **判据两个方向** / 独立复算 / 已知缺口报数 / 默认值 / 性能）、**小库开关守卫 97/97**（V11.60 新建 `check_db_switch.py` 10 节，V11.72 扩到 **11 节**：三态 `DbPath` / `resolve` + `is_closed` 是全项目唯一认 `off` 的地方（§9 用 **AST** 数 `Compare`，文档字符串里提到不算）/ `reason` 把 `db-off` 与 `db-missing` 分开 / 6 个查询源 + 翻译记忆 + 词族 + 单词本**九个开关**正反两个方向都量 / 关掉之后接口不许 500 / 共现跟随搭配库 / `web_api` 每个开关恰好一处且 AI 侧直接读同一批**具名变量** / 已知未修已清零（`word_family` 三个 `DbPath`）/ 前端四处认 `db-off` / **§11 行为断言**：`--user-db off` 之后 6 条路由 **0 个 500**、`status` 说 `db-off`、给真库回 200）、`check_ctx_contract` **通过**（hub **176** 点 / **19** 模块）、**启动冒烟 通过**；`VOCAB_SYNC_AVAILABLE: True`、`WORD_FAMILY_AVAILABLE: True`。**模板表达式守卫 22/22**（V11.46 新建 `check_template_expressions.py`：配平 div 深度取模板 / 607 个表达式查括号与引号配对 / 5 坏 6 好内建自测且与真模板共用同一个 `imbalance()` / 历史缺陷不回潮 / 语料名不写死）、**V11.44 假绿检验 6/6、V11.45 假绿检验 6/6、V11.46 假绿检验 5/5、V11.47 假绿检验 7/7、V11.48 假绿检验 **7/7**、V11.49 假绿检验 **7/7**、V11.50 假绿检验 **7/7**、V11.51 假绿检验 **8/8**、V11.53 假绿检验 **8/8**、**V11.54 假绿检验 8/8**、**V11.55 假绿检验 8/8**、**V11.56 假绿检验 8/8**、**V11.57 假绿检验 8/8 + 反向 1/1**、**V11.58 假绿检验 8/8 + 反向 1/1**、**V11.59 假绿检验 8/8 + 反向 1/1**、**V11.60 假绿检验 8/8 + 反向 1/1**、**V11.61 假绿检验 8/8 + 反向 1/1** 全 HIT（V11.61：判据退回第一个命中（`story` 又抢 `history`）/ 编译时把正则 `re.escape` 掉 / 预编译逆序 / `句子` 改回 `给我.*句` / 双向改单向 / `except re.error` 放宽成 `Exception` / fallback 不记错误原因 / 表里加一条大写关键词，八条各自变红 + 一条反向约束，md5 全部逐字还原）（V11.60：关掉时 `path()` 又回默认 / `resolve` 不认 `off` / `reason` 恒 `db-missing` / `DOWN_REASONS` 丢掉 `db-off` / `web_api` 一个开关退回 skip 式 / 搭配入口丢掉 `not p or` / 前端不认 `db-off` / `OFF = None`，八条各自变红 + 一条反向约束，md5 全部逐字还原）（V11.57：渲染前不剥注解 / 括号那刀退化成「有 `(` 就削」（`*(s)ker-` → `*ker-`）/ 配不成对也硬截断（`*pel- (fold` → `*pel-`）/ 锚点正则不吃尾部序号（`-en#etymology 4` 剩 `-en 4`）/ 冒号那刀退化成「有 `:` 就剁」（埃及学转写被剁）/ 剥完不再过一遍 `_usable_morph_form` / 剥注解排到 `_is_gloss_morph_form` 之后 / 归一用的还是 `cleaned`，八条各自变红 + 一条反向约束，md5 全部逐字还原。⚠️ 踩了三个坑：① A 项第一版**删掉赋值行** → `stripped` 未定义 → `NameError`，守卫是**崩了**不是红了（改成 `stripped = cleaned`）；② 期望消息钉的串是 `% why` 拼出来的、grep 不到，且 B 与 E 一起命中同一条（把 §13.1 拆成三段各写字面量）；③ 反向 marker `s-mobile` 在守卫里出现 **5 次** → 消息永远不消失（换成只出现一次的那句））（V11.56：判据恒等（`-āx, -ācis` 原样进 prompt）/ 归一成 ` + `（谎报组合关系）/ 只留第一个成员（丢真数据）/ 丢掉「只留像词素的成员」/ 一个成员都不剩时不标 silent / 渲染前不调 `_normalize_morph_variants` / 删总纲第 9 条「`/` 是异体」那句 / 把共用形态判据抄一份写死在拆成员处（一份实现拆成两份），八条各自变红 + 一条反向约束，md5 全部逐字还原。⚠️ 第一版把两个形态判据**合并成一层**，删 V11.55 的「不含 `*`」子句后渲染毫无变化 → B 项失去鉴别力，是**真 MISS**；拆成 `_is_affix_shape` / `_is_morpheme_shape` 两层才恢复。另：`_falsify_v1155.py` 因本次重构失效的字面片段已修好并重跑，仍 8/8）（V11.55：判据恒 False / 删掉「不含 `*`」/ 删掉「token 像词缀」/ 删掉「含空白」前置 / **判据退化成「含空白就剔」（就是被 C-2 否掉的那条，会连坐 876 条真词素）** / 渲染前不调判据 / 剔完不标 silent / 删总纲第 9 条「英文释义」那句，八条各自变红 + 一条反向约束，md5 全部逐字还原）（V11.54：不剥标记 / 只剥一次不循环 / 削不动时硬截断（`gaijin` 的真小于号被削）/ 正则换成 `<.*?>` / 剥完不过 `_usable_morph_form` / 渲染前不调 `_clean_morph_form` / 连坐到详情行 / 删总纲第 9 条「尖括号」那句，八条各自变红 + 一条反向约束，md5 全部逐字还原。⚠️ 第一版跑出 **1 个 MISS，是「改坏」本身是假的**：B 条把 `while` 换成 `if` 后循环体里的 `break` 跑到循环外 → `SyntaxError`，守卫是**崩了**不是红了（退出码 1 但一条断言都没跑））（V11.53：判据恒 True / 判据恒 False / 判据换成 ASCII 正则（**第一版真犯的错**，盯住 `-ский` / `ἀ-` / `*板橋` 被误剔）/ 丢掉 `if not form` 那道空值判断 / 只剔词素行留详情行 / 渲染前不调判据 / 删总纲第 9 条 / 第 9 条删掉「占位符」那句，八条各自变红 + 一条反向约束（改坏判据 + 删掉守卫 §9.0 那条非拉丁断言 → 消息必须消失），md5 全部逐字还原。⚠️ `_falsify_v1126.run_checks` 的 `red_marker` 默认是「无头 harness 报红」那串字，跑后端守卫时**永远不出现** → 打印出来那列「整体报红」恒为 `False`；本版改传 `失败 ` 才让那一列变成真数字（V11.51：判别式删掉 type 检查 / 判别式倒过来 / 跳过整个 morphemes 循环 / 清单塞进 `stem` / 清单缩成只有 `root` / form 空串照渲染 / 删掉总纲第 9 条 / 第 9 条删掉 ECDICT 指引，八条各自变红 + 一条反向约束。⚠️ 第一版跑出 3 个 MISS，三个都是**守卫自己的缺陷**：① 守卫循环被测代码的 `MORPHEME_TYPES` → 清单缩水时循环也跟着变短（自证），改成循环守卫自己的 `EXPECTED_MORPHEME_TYPES` + 等值断言钉清单；② `check('ECDICT' in rule)` 空转（总纲第 1 条里就有 ECDICT 四个字母），改成先抠出第 9 条文本再判断；③ 「跳过 morphemes 循环」的预期消息选错（那些词还有 `词素数=1, PRS特征=…` 详情行顶着），补一条「连一条『X 词素：……』都没有」的断言）（V11.48：重叠判据恒返回 0 / `hidden` 恒写 0 / 宽度换成常量 / 摘掉模板报数 / 摘掉 display 复位 / 摘掉星形分支，六条各自变红 + 一条反向约束（4 项正向：去掉分区编号 / 排序退回按 id / 去掉 2 倍冗余 / 去掉凑满就停，全部命中各自的断言消息；2 项反向约束：把守卫判据放宽成恒真 → 那条消息必须消失。⚠️ 反向约束的 marker 第一版选了「轮转失效」，而它同时是 §7 标题里的字 → 消息永远不消失，这条约束自己空转了，改成断言特有的串才通）。**V11.52 假绿检验 9/9 全 HIT**（判据恒 False / 判据丢屈折判断 / 判据丢单词素判断 / 只剔词素行留详情行 / 清单塞进派生词尾 `er` / 双写清单删 `ings` / 删双写循环 / 删总纲第 9 条 / 第 9 条删掉「平凡记录」那句，九条各自变红 + 一条反向约束（改坏判据 + 删掉那条断言 → 消息必须消失），md5 全部逐字还原。⚠️ 第一版跑出 **1 个 MISS，又是守卫自己的缺陷**：把判据改成 `len(forms) == 1 and True`，守卫**照样全绿** —— 没有任何断言覆盖「单词素但词素与查询词无关」的情形（`gives → give` 该剔、`take 的 morpholex 词素 take 查 qqzz` 时不该剔），补上 `unrelated` 断言并把变异拆成 B + B2 两条才通。另有 **4 个夹具随本次改动一起失效**（`videos` / `programme` / `tweeted` / `gives` —— 它们的数据本身就是平凡切分，正是 V11.51 记过的那条教训），换成真正多元音词重新挑）。
**V11.43 假绿检验 5/5 全 HIT**（1 项前端契约 + 2 项数据侧「只换库、源码不动」+ 2 项反向约束「把守卫判据放宽成恒真 → 那条消息必须消失」，md5 全部逐字还原）。**V11.42 假绿检验 6/6 全 HIT**（4 项形态规则含 2 项反向 + 1 项守卫判据反向约束 + 1 项数据侧「只换库、源码不动」，md5 全部逐字还原）。**Brown 口径仍逐项可复现**（`--oanc` 不加就是它：token 998,360 / target 11,282 / rows 149,123 / 左 763,142 / 右 745,599）。⚠️ **V11.28 / V11.30 / V11.34 / V11.35 / V11.36 / V11.37 / V11.38 / V11.39 / V11.40 / V11.41 / V11.42 / V11.43 / V11.44 / V11.45 / V11.47 / V11.49 / V11.50 / V11.51 / V11.52 / V11.53 / V11.54 / V11.55 / V11.56 是后端自 V11.19 起仅有的二十三次真改动**（V11.28 词根/词缀判定、V11.30 拉丁前缀归一、V11.34 `entries` + `pos_norm.py`、V11.35 新表 `word_sense_tags`、V11.36 新接口 `/collocations` + `collocation.py` + `brown_corpus.py`、V11.37 新接口 `/reference` + `ecdict.py`、V11.38 新查询层 `polarity.py` + `include_all` + `prosody`/`polarity*` 字段、V11.39 新查询层 `zipf.py` + 词族 `signals`/`zipf*` 字段、V11.40 新查询层 `oewn.py` + 两个新接口 `/wordnet`、`/wordnet/status`、V11.41 新查询层 `us_pron.py` + 两个新接口 `/pron-us`、`/pron-us/status`、**V11.42 `brown_corpus.py` 加 OANC 适配层 + `build_collocations.py` 多语料句子流 + 投票口径**、**V11.43 `word_family.py` 词频走 `union_sources` + `ranking` 改名 `zipf+corpus` + 新增删行脚本**、**V11.44 `web_api.py` 的 1 跳邻居改轮转口径 `_NETWORK_SQL` + 去重上限（纯查询口径修正，接口返回结构一行没变，所以前端零改动、九个库零改动）**、**V11.45 新查询层 `cooccurrence.py` + 新接口 `/cooccurrence` + `pmi()` 从 `build_collocations.py` 搬到 `brown_corpus.py`（共现网络；不新建库，是同一张搭配表的查询时派生视图）**、**V11.47 `web_api.py` 关系列表统一 `relationLimitOf` / `relationHiddenCount`（纯查询口径）**、**V11.49 `ai_helper.py` 提示词接入 6 个小库 + 词族库**、**V11.50 / V11.51 / V11.52 / V11.53 / V11.54 / V11.55 / V11.56 `ai_helper.py` 的【词素切分】七段连贯改造（不许挂空标题 → 只认真词素 → 不许有平凡切分 → 不许有占位符 → 不许有内部标记 → 不许有英文释义 → 不许有逗号串；这七版一个库都没动）**），`API_VERSION` 已从 V11.19 递增到 **V11.56**。**V11.32 / V11.33 没动 `web_service/`**；V11.35 真的动了主库（`word_sense_tags` 1,068,425 行，有备份 + 单事务 + 前签名比对）；V11.36 动了 `data/word_family.db` 的 `word_freq` 并新建 `data/collocations.db`；V11.37 / V11.38 / V11.39 / V11.40 / V11.41 都只新建自己的独立小库（`ecdict.db` / `polarity.db` / `wordfreq.db` / `oewn.db` / `cmudict.db`）；**V11.42 重建了 `collocations.db`（主库与 `word_family.db` 一条没动）、V11.43 重建了 `word_family.db` 的 `word_freq` 表并删了 `collocations.db` 的行（都走备份 + 单事务 + 逐行 md5 校验）**；**V11.44 一个库都没动**（改的是查询口径） |
| 前端状态 | 机验全绿（无头 harness **35 节** exit 0（V11.79 新增第 35 节 9 项，全部用**假服务器审真实请求体**），暴露 **519** 个名字，**149** 项关键接口全暴露；假绿检验 V11.26 **6/6** + V11.27 **8/8** + V11.28 **7/7** + V11.29 **3/3** + V11.30 **7/7** + V11.31 **6/6** + V11.32 **9/9** + V11.33 **10/10** + V11.34 **10/10** + V11.35 **10/10** + V11.36 **15/15** + V11.37 **16/16** + V11.38 **13/13** + V11.39 **12/12** + V11.40 **12/12** + V11.41 **12/12**，全部 md5 逐字还原；ctx 契约 **50 个模块↔模块依赖点 + 180 个 hub 点（21 个模块，V11.79）**通过）。⚠️ **用户 2026-10-16 17:09 明确：人眼检查他自己看过，不必再做** —— 现在只做**机械核验**（读控制台 + 读计算值）。 |
| 服务启动 | ✅ **V11.16 起可正常启动**（含"输出重定向到日志文件"场景）。P1「启动即崩」已修 —— 处置记录见 T1「发现的问题」下方 |
| 当前占用 | WorkBuddy 于 2026-10-21 做完了 **防盗版两件套（V11.82 暗码 + V11.83 词库加密）**，并补齐两版之间跳过的版本号同步（`APP_VERSION` = `API_VERSION` = **V11.83**，第四十六次）。**这一版最值得记的不是「加了密」，而是三件「先量再决定」的事**：① **口令模式在本工程里根本不能用** —— PBKDF2 25.6 万次迭代 = **每次连接 +240 ms**，而 `get_db()` 是每请求一个连接，等于给每个接口加 240 ms；raw key 只要 +0.2～0.6 ms → 产品里只允许 raw key。② **加密不是普遍变慢**：索引查询 0.6–1.1×（无损失），只有全表 `COUNT(*)` 是 2.3–3×；而「前缀搜索慢 2×」**是 SQL 写法的锅不是加密的锅** —— `LIKE 'ru%'` 是 `SCAN`（254–529 ms），换成区间扫描 `word >= 'ru' AND word < 'rv'` 走 `SEARCH`：**明文 0.08 ms / 密文 0.09 ms**（这条本版**没动业务 SQL**，留作下一项的输入）。③ **暗码只做溯源**：删掉程序照跑、解开 pyz 就能读出来 —— 把它当安全措施汇报就是在骗自己。**四个只在真实交付里才会暴露的坑**：`sqlite3.Row` 只认 `sqlite3.Cursor`（密文连接在 `fetchall()` 抛 `TypeError`，连接与查询都正常，`db_guard.validate` 启动即崩）；SQLCipher 的密钥校验是**懒**的（装完 key 不读页，错密钥拖到第一条业务查询才炸）→ `_apply_key` 装完立刻读一页；`sqlcipher3.dbapi2.Error` **不是** `sqlite3.Error` 子类 → 异常并成元组；`.gitignore` 那条 `dbkey.hex` 与密钥本身同等重要（守卫 §1 用 `git ls-files -co --exclude-standard` 判，**按目录扫会把本机那把正确的密钥判成泄露**）。⚠️ **上一轮（2026-10-21）：断网白屏（V11.80）** —— 桌面版最致命的那一类：双击图标看到白底，而 `--windowed` 连控制台都没有。根因是 `index.html` 头两行从 `unpkg.com` 引 Vue 与 Cytoscape，**断网 / CDN 被墙 / 公司防火墙拦 CDN 就整站白屏**；**所有无头测试都照不出来**（它们用 `vm` 直接 require `js/*.js`，从不执行那两个 `<script>`，cytoscape 还是桩），所以这条隐患在 AGENTS §6 里挂了十几个版本没人动。改法：两个库搬进仓库（Vue **3.5.44** prod / Cytoscape **3.28.1** / 两份 MIT / `MANIFEST.json` 记 sha256），`index.html` 两行指向本地、顺序不变。**证据是前后对照**：同一台机器、同一条 `msedge --host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"` 命令，改前 `data-v-app` **0** 次（dump 321,289 B = 未编译模板原样留着，就是白屏）、改后 **1** 次（9,662 B）。守卫 `check_offline_assets.py` **7 节 22 项** + `_falsify_v1180` **9 变异 28/28 HIT**；`measure_code_size.py` 顺手把 `vendor/` 排除出工程量（第三方代码不算本项目行数）；`extract_cy_style_whitelist.py` 与 harness 第 20 节不再 curl，白名单直接从仓库里那份 bundle 提取。上一轮（2026-10-20）：**AI 设置弹窗（V11.79）** —— 用户原话「只改前端」，所以**后端一行未动**。上一版把「有没有模型」变成了显式状态，但想换模型只能**编辑 `ai.json` 或记七个命令行参数**；本版把它变成点得到的东西：顶栏「⚙️ AI 设置」（带 `on`/`off` 状态点）→ 760px 弹窗，四块内容（当前状态 / 模式四选一 / 7 条服务商预设 / 地址与密钥）+ 5 个动作（测试 / 保存 / 清除 / 重读 / 关闭）。**三件必须对用户说实话的事**：① **「测试连接」会临时生效** —— 后端没有独立探针接口，只能 `POST /api/ai/config` 带 `persist:false`（不写盘但立即改变运行中的解析链），所以弹不上只报「连通/不通」，而是加一条黄色警示「已临时生效、未写盘」；② **「清除配置」清不干净** —— 后端对空 `model` 返 400，所以只能发 `{ mode: 'auto', clear_key: true }`（清 Key + 退回 auto，**地址与模型名留在文件里**），`confirm` 文案把这件事写明；③ **后端的 403 要原样透出** —— `POST /api/ai/config` 仅本机回环，否则 403 + 中文原因，前端不允许改写成「保存失败: 403」。**Key 只活在内存**（不写 localStorage/cookie，存完与关窗都清空），界面上只有**常量掩码** `••••••••`（后端连 key 长度都不传，前端**没有真 key 可截**）；模块内 **0 个 `fetch`**，厂商域名只出现在 `PRESETS` 预设里且必须 https，这三件事**运行时观察不到**，只能钉源码（`check_ai_settings_frontend.py` 44 项 + `_falsify_v1179` 10/10）。**下一步待用户点名**（卡片上还有：T10 ⑩ T4② 移动端，用户已搁置；打包 V11.80+） |
| T1 进度 | ✅ **已完成**（机验全绿 + **2026-10-16 11:01 用户实机验证通过**，原话「问题不大，功能上没什么问题」） |
| T6 进度 | ✅ **已完成**（V11.17 前端 + V11.18 后端排序修复；实机部分并入 T1 验收项 7，已随 T1 一并通过） |
| T4 进度 | ✅ **已完成**（2026-10-16 11:10，纯分析）。产出 `docs/V10_LOST_FUNCTIONS.md`：**126 项核对无误**，拆为 103 已覆盖 / **23 真缺失** |
| T5 进度 | ✅ **已完成**（V11.25）。单词本可导出 Anki 可直接导入的 `.txt`（两列，无需改模板映射）与 Excel 友好的 `.csv`；导入认 Anki 文件头 / 标签列 / 引号字段 / HTML |
| T7 进度 | ✅ **已完成**（V11.27）。**例句挖空填空**（第三种题型）+ Anki 挖空卡导出。这是队列里最后一个编号任务完成后，用户说「我们进行下一步吧」、由实现方在两个二阶候选（例句挖空 / 词族路径进阶）里选定的那一项 —— 选它的理由是数据已在库里、只缺加工层 |
| T8 进度 | ✅ **已完成**（V11.28，**已推送**）。**词根/词缀判定** —— 二阶候选「词族学习路径进阶」落地。这项**从量化产出里挖出真缺陷**（不是加功能）：`stem_of()` 把派生词缀也当词根，`happiness` 的同族词成了 `business / darkness / weakness`，**40 词样本里 28% 被污染**。**二阶候选至此全部做完** |
| T3 进度 | ✅ **数据层缺口已补**（V11.30）。`export` / `support` 找不到 `port` 族曾记为「数据缺口」，实测是**归一化缺口**（词源链只到 `exportare` / `supportō`，没有裸词根）—— 拉丁前缀归一后已归位 |
| 双语翻译 | ✅ **V11.19 已修**（用户 10:16 报告「英文翻译不出中文」，根因已用真实日志定案）。详见下方 T1「发现的问题」#3 |
| 词族索引 | **已构建**（`data/word_family.db`，V11.30 重建后 **89.3 万对**（888,220 → 893,365，前缀归一净增 5,145 对）+ **词频表 21,569 词**（V11.36 用 `brown_corpus` 重建））。在 `data/` 下、已被 gitignore，**本机已有，无需重跑**；换机器或删库后才需要 `python web_service/word_family.py --build`（约 65 秒）。⚠️ **换机器后 `data/sources/brown.zip` 也不存在** → 词频表为空、排序退化为「义项数优先」（仍可用）；要恢复词频把 brown.zip 放回 `data/sources/` 再 `--freq-only`（约 5 秒）。**V11.39 起排序第一信号换成 `data/wordfreq.db`**（289,023 词形，不随仓库分发，`build_wordfreq.py --apply` 重建约 30 秒）；它缺失时 `ranking` 会自动退回 `corpus-freq`（Brown 口径），**不会乱排** |
| 架构文档 | `docs/ARCHITECTURE.md`（模块边界 / 数据流 / 禁止事项，2026-10-16 建立并核对过代码；V11.16 补 `console_io.py`，V11.17 补 `family-module.js` 与词族降级规则，V11.18 补词族排序规则与词频表，V11.19 补**翻译接口契约**（流 4）与失败降级规则，V11.21 补 **AI 建议模块边界**与「失败不得伪装成功」通用规则，V11.22 补**每日计划（流 6）**与「同一口径只许一处算法」通用规则，V11.24 补**单词本单一数据源**与「一个概念不许两套存储」通用规则，V11.25 补**词表导入导出（流 8）**与「转义必须两边配对」通用规则，V11.26 补**流 9：外部数据入口**与「读持久化数据先验形态」通用规则，V11.27 补流 10：例句挖空与三条通用规则，**V11.28 补词族的词根·词缀判定**与「已有的清单≠能用的清单」「降级不许静默」两条通用规则，**V11.30 补词族的拉丁前缀归一**（流 3 续）与「字符串上像不算证据」一条通用规则，**V11.32 补「清单不许手抄第二份」的数据管线版**，**V11.33 补「判据要落在数据侧且要选对方向」「能标就不删、隐藏必须报数」两条通用规则**，**V11.34 补流 1 的 `entries` / `sources` 两种形状对照 + 新规则「词性的别名 / 中文标签 / 展示顺序只许有一份」**，**V11.35 补流 1 的 `definition_tags` / `tag_stats` 与「`def_index` ≠ API 键」、§4 登记 `word_sense_tags`、新规则「收敛表只许有一份」「义项级下标必须证明」「词级 ≠ 义项级」**，**V11.36 补流 1b（搭配查询，独立小库）+ §4 登记 `collocations.db`（四个库）+ 新规则「语料读取只许一份」「统计产物的门槛随库存」「相邻≠搭配要分两组」**，**V11.37 补流 1c（词典补充查询）+ §4 登记 `ecdict.db`（五个库）+ 新规则「两套音标体系不许混」「排名不是频次」**，**V11.38 补流 1d（极性 / 语义韵）+ §4 登记 `polarity.db`（六个库）+ 新规则「查到了≠有答案」「聚合分数必须自带解释」**，**V11.39 改流 3 的排序规则（Zipf 当第一信号）+ §4 登记 `wordfreq.db`（七个库）+ 新规则「查不到不许写 0」「量纲不同只做字典序」**，**V11.40 补流 1e（词网义项查询）+ §4 登记 `oewn.db`（八个库）+ 新规则「别拿字节偏移当 ID」「界面断言要钉整句」「同一件事的两套编码不许混用」**，**V11.41 补流 1f（美式读音查询）+ §4 登记 `cmudict.db`（九个库）+ 新规则「行内注释要在分词前剥掉」「变体不是新词」「重音位置要算且不许改源」「归一化按源量」**） |
| T4 后续 | ✅ **①图谱导出 PNG/JSON 已完成**（V11.20）、✅ **⑤AI 建议三件套 已完成**（V11.21）、✅ **④每日计划页 已完成**（V11.22，用户拍板「并入单词本」）。**T4 建议补的 7 项已全部收尾**；仅剩的 **②移动端响应式 6 项已于 2026-10-17 05:3x 由用户明确搁置**（原话「暂时不开发这个功能，功能完善后再考虑这个问题」）—— **已记档、不开发**，复活条件与 6 项明细见「2 待办队列」的 T4 卡 |
| 词汇关系扩展 | 📋 **第 1 项（V11.32）/ 第 2 项（V11.33）/ 第 3 项（V11.34）/ 第 4 项（V11.35）/ 第 5 项（V11.36）/ 第 6 项（V11.38）/ 第 7 项（V11.45）/ 第 8 项（V11.39）已完成**；**末尾那条遗留缺陷（`/api/word/<w>/network` 的 `LIMIT` 无 `ORDER BY`）已于 V11.44 修掉** —— 修它的理由是它让 V11.32 补的 30 万条关系**在图谱里几乎看不见**（`synonym` 可见率 0.8% → 37.6%）。**第 7 项（共现网络）已于 V11.45 完成** —— 但做的**不是**当初想的「二阶扩展」：量下来 90% 的二阶词只被 1 个一阶词带出来、投票也压不住通用词，所以做的是**形状 A（一阶搭配词之间的边）**，并把它不做的理由写进了接口注释与前端说明。**第 9 项（程度级阶）已于 V11.73 落地**（2026-10-20：独立小库 `data/degree_scale.db` 84 KB / 187 条刻度 / 447 个词形 + `metadata.degree_scale` + 前端面板；复核时把「估计」换成实测，加权覆盖 3.77%，见路线图 §16.7 / §16.8）；第 10 项（情感极性）实际已由 V11.38 的 `polarity.db` 覆盖（82,810 词）；**第 11 项（跨语言对应）已于 V11.71 落地**（`metadata.origin` 两行中文：`借自 新拉丁语 biologia` / `同源 希腊语 βιολογία · 法语 biologie`，可展示 **125,704 / 154,729 = 81.24%**、前 1000 词 **83.2–83.6%**）—— ⚠️ **原来那句「由 ECDICT 的中文释义覆盖」是另一回事**：ECDICT 给的是「这个词中文叫什么」，不是「它从哪来」；把两者当同一件事，会让「没有来源信息」看起来像「已经被覆盖了」（铁律 8）。产出 `docs/RELATION_ROADMAP.md` + `tests/measure_relation_gap.py`（只读测量，8 节）。核心发现：**WordNet 源里有 11 个关系字段、约 30 万条关系，主库 0 条** —— 已在 V11.32 补齐（`relations` 464 万 → **494 万**，`relation_type` 11 → **21**，**旧类型行数一条没变**）。**V11.33** 做反义分层：23,689 条按**证据**分成 5 类互斥标签写进 `sub_category`，并**订正了路线图自己写错的基线** —— 原说「13.0% 是噪声」，实测那 13.40% 大多是真反义（`happy/unhappy`），**真噪声只有 9.51%**（结构非法 2.26% + 生造形 7.25%）。⚠️ **三个未修问题**（都已记档）：① `/api/word/<w>/network` 的 `LIMIT` 没有 `ORDER BY` → 新类型系统性看不见（§9.4）；② `related` 与 `similar_to`/`also_see` 有 53,547 对重复（兼容字段，故意保留，§9.5）；③ **义项级反义被拍平成词级**（`buy → cheap`，434 个词挂 ≥6 个反义），清不掉因为 `relations` 里没有义项 id（§10.4）——**V11.40 用独立小库 `oewn.db` 提供义项级信息作为旁路（并列展示、不做对齐），主库这一处仍然原样保留**。另有 **kaikki 侧其余 6 个语义关系的子类名还是英文**（`related` 92,805 / `synonym` 41,816 / `hyponym` 34,735 / `coordinate` 5,433 / `meronym` 4,719 / `hypernym` 3,533 = **183,041 行**）—— 纯展示命名缺陷，**单独一项十分钟的活**（§10.5）。**第 3 项 V11.34 = 多义拆分**，但它不是「加功能」而是**修截断口径**：`words` 一行是「词 + 词性 + 词源组」**条目**、不是「一个词」（`bank` 13 行 / `set` 13 行 / `run` 9 行），后端把条目拍平成一个列表、前端再切前 5 条 → **26,097 个词超 5 条，其中 12,732 个（48.79%）的前 5 条全来自第一个条目**，且正好是 `draw`(211/7) / `run`(183/9) / `break`(182/8) / `cut`(155/9) / `take`(149/6) / `set`(147/13) 这些最高频的词。修法：后端新增 `entries`（逐条目 + `def_indices` **归属分区**）+ `pos_norm.py`（词性唯一权威，31 种字符串归一），前端按组分块、单组词保持老样子。⚠️ **新增第四个未修问题**：`sources` 字典仍是「每源一行」的旧形状，挡住 **144,884 行（6.09%）**（§11.5，`entries` 才是完整视图）。**第 4 项 V11.35 = 语域 + 主题打标**，同样**先订正路线图的前提**（第三次）：「语域 14.7%」实为 **9.76%**（拿标签出现次数除以条目数，两个分母混用）；「15 种标签 / 220,099 次」实为 **14 种 / 190,878 次**（逐行子串计数，`formal` 命中了 `informal`）。更关键的是路线图没写的一点：**`words` 表根本没有 tags 列**（`build_unified_db.py:161-166` 只取 `glosses`，`tags`/`topics` 整段丢弃）→ 所以「界面上没见过语域」不是标签稀疏，是「源里有、库里 0 条」。**为什么只能打义项级**：带语域的条目里 **19.93%（29,014 条）只有部分义项带标签**（`bank` 第 5 条是俚语、第 1 条不是）。新表 `word_sense_tags` **1,068,425 行**（register 195,854 / topic 872,571，覆盖 317,369 个 words 行）、收敛表 `web_service/register_taxonomy.py`（14 code / 6 组 / 80 个主题中文名）、`primary_topic()` = **全表频次最低的那个**（依据「越具体挂的词越少」：99,022 → 78,167 → 64,201 → 38,483 → 16,299）。⚠️ **再新增四个未修问题**：① 641 种 topic 入库不显示（只收敛 80 个 = 90.23% 覆盖，长尾 48 种只出现 1 次）；② WordNet 的 836 个 `domain_topic` 名字按词集折叠后只有 **458** 个不同词集（同义词重复计数，没拿它当展示清单）；③ 语域**只覆盖 kaikki 一个源**（另外四个源源里就没这个字段，「没有标签」≠「中性语域」）；④ `raw_tags`（5,880 种 / 0.71% 义项）没有用（§12.8） **第 5 项 V11.36 = 搭配网络**：**又是先量前提，这次量出「语料根本不是纯文本」** —— `brown.zip` 是带**词性标注**的 Brown，旧 `count_words()` 在整行原文上 `[A-Za-z]+` 硬切，把 `np`/`tl` 当成了单词（它们本来就全小写，靠「只留小写」挡不住），`word_freq` 频次第一因此是 **`nn`（169,970 次）**、`in` 被高估 6.7 倍。新建 `brown_corpus.py` 作语料读取唯一实现、`word_freq` 重建（241 行纯标签串 → 0），再建**独立小库** `data/collocations.db`（**149,123 行 / 10,628 个 target**，PMI 当门槛、次数当排序、实词与介词分两组）——**主库 `vocabulary.db` 一条没动**。⚠️ **再新增五个未修边界**：① 97.1% 的主库词形永远没有搭配（141 万词形里只有 41,003 在语料出现过）；② 654 个 target 一条搭配都没有（共现均 < `min_count`）；③ 小语料 PMI 压不完（`set` 左侧仍有 `hereunto(7)`）；④ 语料是 1961 年的 Brown，不代表当代口语；⑤ 只统一了两处语料读取，`data_processing/` 其他脚本的切分没逐个排查（路线图 §13.6）。 |
| 代码清理 | **2026-10-16 已归档**：`archive/`（static_old 1.24 万行 + query_engine 0.24 万行 + 旧入口 app.py）+ 删 app.js.v116.bak。仓库 4.0 万 → **3.09 万行**（口径与精确数字见 ARCHITECTURE §1 / VERSION_HISTORY 版本统计）。各套回归全绿 |
| 存储加固 | ✅ **V11.26 已完成**（真实浏览器验收挖出的**第二个断层**，V11.24 是第一个）。外部数据整块进状态前先验形态，范围只有三个入口：`loadVocab`（localStorage 三键）/ `syncPull`（后端响应）/ `searchHistory`。坏数据 → 不塞 + 备份到 `<key>__bak` + 顶部横幅提示；好数据 → 原样保住（不连坐）。**搜索历史那处原本连 try/catch 都没有，存坏一次就是 setup 抛错 = 整站白屏** |
| 例句挖空 | ✅ **V11.27 已完成**。主库 `words.examples` 有 32.7 万条（占 238 万词条的 13.7%），原始数据**不能直接用**：必须**先切句再筛**（常用词可用率实测 65.2% → 69.8%，脚本 `tests/measure_cloze_coverage.js` 可复现）。确定性择优；零题**不置 `quizFinished`** 并把「库里没可用句」与「查询失败」分开报；Anki 挖空卡导出（`#notetype:Cloze` 单列）；**自己的导出不许被自己导回**（`{{c1::word}}` 会被读成"单词"，且不报错）。⚠️ 四条过滤（方括号 / 诗句分隔 / 引号配对 / 露骨内容）是**读真实产物**才发现的，机验全绿时它还在 |
| 词族质量 | ✅ **V11.28 已完成**（**已推送**）。`stem_of()` 把派生词缀当词根，`ness`(10,848 词)/`abl`(4,208)/`less`(3,804)/`ment`(1,310) 冒充词根 → `happiness` 的同族词成了 `business / darkness / weakness`。两条**量出来的**判据：① 规模上限 `MAX_ROOT_FAMILY=1400`（真词根最大 1,292，词缀最小 1,451，中间是空档）；② 词缀表 14 条只补 674–1394 段。**可疑词干占比 40 词样本 28% → 0%**。⚠️ **差点犯的错**：`rules/morpheme_variant_rules.json` 是前缀变体表，`sum`/`por`/`com`/`con` 这些前缀词干**恰是真词根**，一刀切会毁掉真词族 —— 已加反向断言钉住。降级不静默：`family_kind='affix'` + `roots_ignored`（带规模与理由）。**V11.30 续修**：拉丁前缀归一 —— `export`/`support` 曾查不到 `port` 族（一度记为"数据缺口"，实测是**归一化缺口**），现由 17 条定表前缀 + 对齐 + 词根非前缀三条判据收口，`port` 族 **191 → 235** |

**一句话**：T1 已通过、T4 盘点已完成（建议补的 7 项全部收尾）、T6 / T5 / T7 均已完成 —— **队列里已无未开工的编号任务**。V11.23 修掉「下拉框切词表 → 保存」写坏词表、V11.24 修掉「⭐ 收藏 与单词本两套存储」、V11.26 修掉「本地存储形态不校验」，三件都是**真实浏览器验收挖出来的真 bug**，均已在远端。**真实浏览器全量验收（2026-10-16 13:55–16:45）已把曲线 / 测验 / 报告 / 词族 / 翻译失败态与重试 / 图谱导出 / AI 建议三件套全部走完，零 JS 报错 —— 它一共挖出三个断层，现在全部收口。** 此后按用户 19:4x「我们进行下一步吧」做了 **V11.27 例句挖空**（已推 `85385b3`），按用户 22:2x「继续」做了 **V11.28 词根/词缀判定**（**已于 22:3x 推送到远端**）—— **两个二阶候选至此全部做完**。 按用户 22:4x「就按你的结论采取更改吧」做了 **V11.29 验证层加固**（外部架构评审 6 条里量得出、值得做的那些：加载顺序单一来源 + 孤儿检测、ctx 契约检查、补 4 个漏网的跨模块名、`ai-module.js` 局部 `ctx` 改名、README 补「主库怎么来」）—— **界面行为零变化，已于 23:0x 推送到远端**。按用户「词族补缺口（推荐）」做了 **V11.30 词族拉丁前缀归一**（把 T3 卡上那条 `export`/`support` 的"数据缺口"实测为归一化缺口并补上；**后端真改动**，`API_VERSION` → V11.30）—— **已于 2026-10-17 00:1x 推送到远端**（`git push` 回显 `3421e80..0006488`，复核 `0 0`）。剩下**唯一未做的编号项是 T4 的 ②移动端响应式 6 项**（用户 12:26 未选，等于「不在手机上用就不补」）；**T2（图谱边缘样式）归属已改回 WorkBuddy 并已完成** —— 2026-10-17 00:1x 先定题（曾定给 VS Code + CodeBuddy），同晚 01:0x 用户令「先把推送到仓库之后，后面就改回 workbuddy 完成」→ 由 WorkBuddy 做成 **V11.31 图谱悬停提示与边样式**，**已于 2026-10-17 05:1x 推送到远端**（`git push` 回显 `36efd1d..8422c4b`，复核 `0 0`）。实测不是两条告警而是**每次建图 5 条样式类告警**（另加 1 条 `wheelSensitivity` 提示），且 cytoscape 会把非法选择器**静默降级成类型选择器**，`edge:hover` 块**命中所有边**，把「边默认淡化」与「点节点 → 其他边淡化」**两个设计从 V11.7 起全盖掉**（详见「2 待办队列」T2 卡）。 **2026-10-17 08:2x** 用户令「先把这份方案落成…再继续吧，我们再一项一项来」→ 新增 `docs/RELATION_ROADMAP.md` + 只读测量脚本 `tests/measure_relation_gap.py`（**纯文档 + 新增测试工具，未动业务代码，故版本号不动**，仍 V11.31）；结论与建议开工顺序见「2 待办队列」**T10** 卡 —— 用户说「一项一项来」，故**等用户点名第一项**。 **2026-10-17 08:5x** 用户令「从第一项开始吧，就是从导入 11 个字段」→ 做成 **V11.32**：字段清单抽成唯一权威 `data_processing/wordnet_fields.py`，增量回填 **301,195 行**（`relations` 464 万 → **494 万**、类型 11 → **21**），**旧类型行数一条没变**；挖出两个未修问题（`network` 的 `LIMIT` 无 `ORDER BY`、`related` 53,547 对重复）已记入路线图 §9.4 / §9.5 —— **已于 2026-10-17 09:5x 推送到远端**（用户令「推上去，继续下一项」，`git push` 回显 `6a24d0e..a3cb00c`，复核 `0 0`）。
**2026-10-17 09:5x** 用户同一句里的「继续下一项」→ 做成 **V11.33 反义清洗 + 细分**（T10 第 2 项）：**开工第一件事是量路线图自己的前提**，结论是它写错了 —— 原断言「23,689 条反义里 13.0% 是加否定词缀 = 噪声」，实测那 13.40% 里绝大多数是**真反义**（`abled/disabled`、`happy/unhappy`），**把构词方式当成了噪声标签**。改成落在数据侧的判据（「带前缀那一侧在不在 WordNet 词条库」）后，真噪声只有 **9.51%**（结构非法 535 条 2.26% + 生造形 1,717 条 7.25%）。23,689 条按 5 类互斥标签写进 `sub_category`（`inval`/`coined`/`derived`/`gradable`/`lexical`），**只 UPDATE 分类槽 25,365 行**（`relations` 4,940,254 与分类槽 5,156,540 **行数一条没变**，非反义行签名前后同值，重算待更新 0 行 = 幂等）；前端**只隐藏 535 条结构非法的并显示「另有 N 条无效条目已隐藏」**，一个字都不删。**放弃「互补/等级/关系」三分**：有 POS 的只有 29.99%、两侧可分级的只有 28.98%、「互补 vs 关系」没有任何数据源，硬做就是把猜测写成事实。**本地已提交、未推送。**
**2026-10-17 10:5x** 用户令「好的，我们推到仓库里面进行下一项吧」→ 先把 V11.33 推上去（`git push` 回显 `a3cb00c..f6bbf49`，复核 **`0 0`**），再做 **T10 第 3 项 · 多义拆分 / 同形异义（V11.34）**。**开工第一件事又是量路线图自己的前提，两处都不准**：① 没有 `definitions` 表，释义是 `words.definitions` 那一列；② `words` 一行不是「一个词」，是「词 + 词性 + 词源组」**条目**（`bank` 13 行 / `set` 13 行 / `run` 9 行）。所以真缺陷不是「义项存得不够细」，而是**后端把条目拍平成一个列表、前端再切前 5 条** —— 26,097 个词超 5 条，**12,732 个（48.79%）的前 5 条全来自第一个条目**，且正好是最高频那批。新增 `entries`（逐条目视图，`def_indices` 满足**归属分区**）+ `pos_norm.py`（词性唯一权威，实测 31 种字符串、`adjective` 21,479 行全来自 wordnet）；前端按组分块、**单组词保持 V11.3 的扁平样子**（98% 的词视觉不变）。**`web_service/` 真改动 → `API_VERSION` V11.30 → V11.34**（自 V11.30 起第一次递增）；**数据库一条没动**，所以这轮没有备份、没有事务、也没有回滚点。**本地已提交、未推送。** 另：**顺手发现 V11.34 漏改 `app.js` 的 `APP_VERSION`** —— HEAD 里仍写着 `V11.33`，而四份文档都写 V11.34（**四份文档互相对齐，却没有一份去读代码**），本版订正为 V11.35；**版本号同步至今没有守卫**，已记入 AGENTS §6 待办，不混进本项。
**2026-10-17 11:4x** 用户令「推进仓库之后，我们进行下一步」→ 先把 V11.34 推上去（`git push` 回显 `f6bbf49..32a76da`，`git fetch` + `--left-right --count` 复核 **`0 0`**），再做 **T10 第 4 项 · 语域 + 主题打标（V11.35）**。**开工第一件事又是量路线图自己的前提，又是两处不准**：① 「语域覆盖 14.7%」实为 **9.76%**（分子用「标签出现次数」、分母用「条目数」，两个分母混着用）；② 「15 种标签 / 220,099 次」实为 **14 种 / 190,878 次**（旧值是逐行子串计数：`formal` 把 `informal` 数了进去、`archaic` 命中了词源正文）。**而且路线图漏了最关键的一点**：`words` 表**根本没有 tags 列** —— `build_unified_db.py:161-166` 只取 `sense['glosses']`，`sense['tags']` / `sense['topics']` 整段丢弃，所以这不是「标签稀疏」，是「源里有、库里 0 条」。**第二个必须先量的决定是粒度**：带语域的条目里 **19.93%（29,014 条）只有部分义项带标签**（`bank` 第 5 条「Money; profit.」是 `slang`、第 1 条不是），按词打标就是把整词说错，所以只能建**义项级**表。新建 `web_service/register_taxonomy.py`（收敛表唯一权威：14 个 code → 6 个组 + 固定排序位、80 个主题中文名、`primary_topic()`；表外一律 `None` 不猜）+ `data_processing/backfill_sense_tags.py`（默认干跑，`--apply` 才写；逐行断言 `len(defs) == cnt[line_no]`，不符就整事务 `ROLLBACK`）+ 新表 `word_sense_tags` **1,068,425 行**（register 195,854 / topic 872,571，覆盖 317,369 个 `words` 行）。`primary_topic()` 取**全表频次最低**的那个 topic，依据只有一条可测事实：越具体的类目挂的词越少（99,022 → 78,167 → 64,201 → 38,483 → 16,299 单调递减）；表外 641 种 topic **入库、不显示、但把条数报给前端**。态度标签（`derogatory`/`vulgar`/`humorous`/`usually` 等 11 种、65,568 次）**故意不纳入语域**，归路线图第 10 项。**`web_service/` 真改动 → `API_VERSION` V11.34 → V11.35**；**这次数据库真的动了**（V11.33 之后第一次）：备份 4,463,333,376 B、单事务、写后 7 项不变量 + `words`/`relations`/`relation_categories` 前后签名逐项一致。**本地已提交、未推送。**
**2026-10-17 15:0x** 用户令「推送，继续下一项」→ 先把 V11.35 推上去（`git push` 回显 `32a76da..d015428`，`git fetch` + `--left-right --count` 复核 **`0 0`**），再做 **T10 第 5 项 · 搭配网络（V11.36）**。**开工第一件事又是量前提，这次量出来的不是「数字不准」，而是「语料根本不是纯文本」**：`brown.zip` 是**带词性标注**的 Brown（`The/at Fulton/np-tl County/nn-tl …`），旧的 `count_words()` 用 `[A-Za-z]+` 在整行原文上 `findall`，把 `np`/`tl` 当成单词，再靠「只保留全小写」过滤 —— 而标签本来就是全小写，一条都没挡住，于是 `word_freq` 频次第一的「词」是 **`nn`（169,970 次）**（`the` 才 62,946），`in` 被算成 142,488（真值 21,337）。**这不是搭配的问题，是词族排序（V11.18）的主信号一直被污染**，顺手在本项一并修掉。新建 `web_service/brown_corpus.py`（语料读取唯一实现：文件筛选 / 标签归一 / 词性中文标签 / 词形门槛 / 切词，带 6 组自检），`word_freq` 重建 **21,435 → 21,569 行**、纯标签串 **241 → 0**，`tests/test_word_family.py` 101/101 仍全绿；`data_processing/build_collocations.py` 建**独立小库** `data/collocations.db`（**149,123 行 / 10,628 个 target**，窗口 ±4 句内、`count≥2`、`CONTENT_MIN_PMI=1.0` 当门槛、实词与介词·小品词**分两组**、两组都按次数排序）；新接口 `/api/word/<w>/collocations` + 前端「🧩 搭配」面板（**隐藏必须报数**、`db-missing` 与 `no-data` 分开、`collocMatchesWord` 防串台）。**门槛全用数据定**：只留实词 count≥2 覆盖 70.7%，加介词 → **94.2%**，「全部词性」99.6% 的代价是把 `the`/`and` 写成搭配。**`web_service/` 真改动 → `API_VERSION` V11.35 → V11.36**；**主库 `vocabulary.db` 一条没动**（动了 `word_family.db` 的 `word_freq`，备份 `word_family.db.pre_v1136.bak`）。**本地已提交、未推送。**
**2026-10-17 16:xx** 用户令「行，先把提交上去，提交推送完了之后呢，就按你建议的顺序进行吧。一项一项来」→ 先把两个本地提交推上去（`git push` 回显 `a051946..9876990`，`git fetch` + `--left-right --count` = **`0 0`**、`git rev-parse` 两端同哈希、`git ls-remote` 直连核对同哈希＝**三重核对**），再做 **外部数据源第 1 步 · ECDICT 补充库（V11.37）**。**开工第一件事是量「这份数据到底是什么形状」，结果推翻了自己上一轮写的调研文档**（连续第五次「文档数字不准」，这次错的是自己写的）：① 屈折边 **196,391 → 81,177** —— `exchange` 里的 `0:`/`1:` 是**元数据不是边**（各 58,625 个），而且 `1:` 是**单字母类型码的拼接串**（`pd`/`dp`/`s3`/`3s`/`s3d`/`ip`，**12,006 条复合码**），不按字符拆就与原形侧的 `d:`/`p:` 边对不上、去重失效、多出 **11,416 条假边**；② 音标**不是纯 ASCII**，实测 **69.59% 含 IPA 专用字符**（只有 28.28% 是全 ASCII 的 `twi:n` 式），正确说法是「**英式混排记法**（重音 `'`、长音 `:`）」，与主库 `words.pronunciation` 的**真 IPA** 不是一套。新建**独立小库** `data/ecdict.db`（**770,611 条目 / 81,177 屈折边 / 74,883,072 B**）+ 查询层 `web_service/ecdict.py`（映射表唯一出处：8 种屈折类型 / 8 种考试标签 / 音标体系说明串，表外 code 一律 `None` 不猜）+ 接口 `GET /api/word/<w>/reference` + 前端「📚 词典补充」面板（音标与体系说明**分两块**、排名走 `ecdictRankText()` 带 `#`、三种空状态 `db-missing`/`no-entry`/`inflection-only` 分开、页脚报 `inflections`/`phonetic_raw`/`dangling`）。**四条边界如实记档**：音标两套记法不许混、排名不是频次、**23 条原始串音标不清洗**（清洗规则要覆盖「斜杠是真内容」，越洗越错，改标 `phonetic_raw`）、**1,260 个 dangling 指针保留入库并报数**。**`web_service/` 真改动 → `API_VERSION` V11.36 → V11.37**（连续第四次）；**`vocabulary.db` 与 `word_family.db` 一条没动**。另外把 `tests/measure_external_coverage.py` §5 改成**复用** `build_ecdict.edges_from_exchange()`（它原来自己另写了一份，正是 196,391 的来源），现在两个口径由同一条实现产出。**本地已提交、未推送。**
**2026-10-17 18:xx** 用户令「好，配送到仓库里头，进行下一步」→ 先把两个本地提交推上去（`git push` 回显 `9876990..b1d6886`；`git fetch` + `git rev-list --left-right --count` = **`0 0`**、`git rev-parse` 两端同哈希 `b1d68864b6e664db5f638163cf2bcb478686e0ce`、`git ls-remote` 直连核对同哈希 ＝ **三重核对**），再做 **外部数据源第 2 步 · 极性 / 语义韵（V11.38）**，它同时就是 **T10 的第 6 项**。**开工第一件事又是量数字，这次量的是自己上一轮写的调研文档**（连续第六次「文档数字不准」，前五次错的是别人的文档）：`docs/EXTERNAL_DATA_SOURCES.md` 给这一项铺路时写「SentiWordNet 覆盖实词搭配词 69.37% / 按次 85.60% / 能算语义韵的 target 95.07%」—— **三个数都是「词典里有这个条目就算覆盖」**。改成「有非零极性」是 **36.62% / 54.01% / 80.49%**，再加「≥25% 的义项有极性」才是 **29.84% / 33.66% / 67.22%**。根因一句话：**76.33% 的 synset 是纯客观的**（`Pos=Neg=0`），「查到了」和「它告诉了你褒贬」是两件事 —— 旧口径把前者当成了后者，而**用 0 冒充「中性」比不显示更糟**（`kill` 会从 -0.238 被稀释成 +0.000）。**源形状也先量清**（`SentiWordNet_3.0.0.txt` / 13,590,743 B）：6 列全 tab、117,659 条数据行 + 26 条注释、**坏行只有 1 条**（文件末尾 `\t\t\t\t#\t`，`Pos/Neg` 为空 —— 上一轮的 `measure_polarity_coverage.py` 用 `try/except ValueError` **把它静默吞了**，现在数出来写进 `meta.bad_lines`）、POS 只有 `n`/`a`/`v`/`r` 四种（**没有 `s`**，卫星形容词并进了 `a`）、`term` 206,941 → 去重 147,306 个词形，其中**多词表达 68,082 = 43.57%** + **含数字 634**（重叠 279）→ **不可用 68,437**，剩 **82,810 个单单词词形**。**三个聚合决定都是量出来的，不是拍脑袋**：① **只用非零义项**；② **按义项序号 `1/N` 加权**（与等权相比平均绝对差只有 0.0040，但差 >0.1 的词形 **1,430** 个、**极性方向翻面 1,136** 个）；③ **`share ≥ 0.25` 当可用性门槛**（`bank` 18 个义项里只有 1 个有极性 = 0.056 → `polarity=null`，不给出 +0.375）。新建独立小库 `data/polarity.db`（`word_polarity` **29,721** + `objective_word` **53,089** + `meta` **20**，两表**互斥且并集完整** = 82,810 / 1,826,816 B）+ 查询层 `web_service/polarity.py`（单查/批量/聚合**共用 `_batch_rows`**，门槛从 `meta` 读、**缺键报错不猜默认值**）+ **不新开接口**（`collocation.py` 加 `include_all` 拿全量搭配算语义韵，**但 `CONTENT_MIN_PMI` / `CONTENT_POS` 判据仍只有一份**；`all_content` 是内部用，接口层 `pop` 掉不下发）+ 前端 `collocation-module.js` 147 → **290** 行（六档极性标记、**介词组不标**、「搭配倾向」块给分数 + 证据量 + 主导词 + 四种未计入计数）+ 无头**第 26 节**。**四条边界全进守卫**：① `usable:false` 时分数是 `null` 不许给 `0`；② 分母是「**有极性的次数**」不是总次数；③ 分数必须自带 `drivers` —— **`bad` ≈ +0.027** 而它明明是贬义词，因为它头号搭档是 **`good`×12**（`good or bad` 对举），**换词性组也救不了**（G1 11/14、G2 9/12、G3 11/14、G4 10/11）；④ **五种状态分开**（`ok` / `low-share` / `objective` / `not-found` 含闭类词 / `db-missing`）。**双门槛缺一不可**：`goodness` **-0.833**（唯一搭档 `badness`×3）、`shock` **+0.850**（唯一搭档 `mild`×2）—— 数学没错，但那是**一个搭配词**，不是语义韵。**验证**：`check_polarity.py` **170 项断言**、`_falsify_v1138.py` **13/13**（含 1 项反向约束 + 4 项数据侧）、无头 **26 节 / 422 名 / 149 接口**、ctx 契约 **46 点 / 160 点 · 16 模块**不变、其余回归全绿。**假绿检验第一轮 5 项 MISS，全是守卫自己的缺陷**（守卫走默认路径读真库、缺「证据不足必须 unusable」断言、期望串选错），其中 D 项暴露一个方法论错误：**「独立复算」当初调的就是被测函数** `compute_prosody` —— 分母改坏两边一起变、永远相等，等于**拿它自证**；改成守卫自己 `sqlite3` 查库自己算才抓住（已进 AGENTS §6）。**`web_service/` 真改动 → `API_VERSION` V11.37 → V11.38**（自 V11.19 起第七次递增）；**主库 `vocabulary.db` 与 `word_family.db` / `collocations.db` / `ecdict.db` 一条没动**。**本地已提交、未推送。**
**2026-10-21 20:xx** 用户令「把代码推到仓库里继续」→ 仓库本来就是干净的（HEAD = origin = `d488ec3`，`--left-right` = `0 0`），所以直接开工 **V11.88 版本号同步守卫** —— 做的是 AGENTS §6 里从 V11.35 挂到现在的「已知未修：版本号同步至今没有任何守卫」。**没扫「文件里所有 V11.x」**：文档里躺着 150 多个历史版本号，那种写法只会恒红、或者被迫放宽到恒真；改成给六处声明各钉一个**「这一版是谁」的锚点**，再加四条硬判据（次第两处同数 / 两套号分开必须成对写在文档里 / 统计三数当场上算 / 规模数字直接调 `measure_code_size.py` 对账）。**守卫第一次跑是红的**，逮到三处真漂移：`AGENTS.md` 规模行的实测戳停在 `V11.86`、两处规模数字写 `107,392` 而加上本守卫后实测 `107,784`。**两个自己踩的坑**：① §5 第一版用 `re.search` 取第一处「`API_VERSION` 仍停在」→ 命中的是 V11.80 那段历史，新版本一分开就假红，改成取最后一处（文档是追加式历史）；② 第一版写了 `ok(... or True, ...)`，判据恒真等于没写，改成真比较。
**这一版只动 `tests/`** → `APP_VERSION` = V11.88、`API_VERSION` 仍停在 V11.87（自 V11.19 起第六次分开），交付层仍按惯例重打。**本地已提交。**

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
—— **两个二阶候选都已做完；编号任务里只剩 T4 ② 移动端响应式（已由用户搁置）**。
2026-10-17 起工作重心转到 **T10 词汇关系扩展**（路线图 12 项，**第 1 项 V11.32 / 第 2 项 V11.33 已完成**）。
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
1. cd web_service
2. venv_rag/Scripts/python.exe web_api.py --db ../data/unified_db/vocabulary.db --port 5000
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
 venv_rag/Scripts/python.exe tests/smoke_service_startup.py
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
  cd web_service
  venv_rag/Scripts/python.exe web_api.py --db ../data/unified_db/vocabulary.db --port 5000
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
  File "<repo>\web_service\ai_helper.py", line 162, in load_variant_rules
      print(f"✅ 已加载形态变化规则：{total_variants} 个分类槽")
  UnicodeEncodeError: 'charmap' codec can't encode character '\u2705' in position 0
  During handling of the above exception, another exception occurred:
  File "<repo>\web_service\ai_helper.py", line 164, in load_variant_rules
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
  分类槽规则: 已加载 (<repo>\rules\morpheme_variant_rules.json)
  ✅ 已加载形态变化规则：78 个分类槽
  词族: <repo>\data\word_family.db（已建索引）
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

### T10 · 词汇关系扩展（RELATION_ROADMAP）— 🟢 **第 1～9 项全部完成**（① V11.32 / ② V11.33 / ③ V11.34 / ④ V11.35 / ⑤ V11.36 / ⑥ V11.38 / ⑦ **V11.45** / ⑧ V11.39 / ⑨ **V11.73**）；**第 9 项程度级阶已量完判不做**（❌ 2026-10-19，见路线图 §16 与 `docs/DEGREE_SCALE_RESEARCH.md`）
> ⚠️ **2026-10-20 复核订正**：第 9 项的「不做」建立在**一个估计**（「去重后几百词、千分之零点几」）上。
> 数据真拉下来量了（`tests/measure_degree_scale_verdict.py`，11 秒）：**447 词形 / 187 链 / 100% 可展示**，
> 覆盖率按使用频率加权是 **3.77%**（均分口径才 0.03%，差 100 倍），且三套源是 **half-scale 不能跨链合并**。
> 结论改为 **值得做，但只做 §16.7 的极便宜静态版**。
> ✅ **2026-10-20 已落地（V11.73）**：独立小库 `data/degree_scale.db`（84 KB）+ `metadata.degree_scale`
> + 前端 85 行面板；四条自我限制（不推断 / 不合并三源 / 不喂 AI / 不做归一化）。详见路线图 §16.8。

**产出**：`docs/RELATION_ROADMAP.md`（新增）+ `tests/measure_relation_gap.py`（新增，只读，8 节）。
**调研阶段不含业务代码改动**（当时仍为 V11.31）；**第 1 项落地是 V11.32，第 2 项是 V11.33，第 3 项是 V11.34，第 4 项是 V11.35，第 5 项是 V11.36，第 6 项是 V11.38，第 8 项是 V11.39**
（第 7 项原排在最后是因为第 8 项同时是外部数据源第 3 步，先做了）。

> ⚠️ **本标题 2026-10-19 订正**：上一版写「下一项候选 = 第 7 项共现网络」，
> 那是对 V11.39（2026-10-17）时刻的记述 —— **第 7 项已于 V11.45（2026-10-18）完成**，
> 做的是**形状 A**（一阶搭配词之间的边），不是当初设想的二阶扩展（量下来 90% 的二阶词
> 只被 1 个一阶词带出来，投票压不住通用词）。第 10 项（情感极性）实际已由 V11.38 的
> `polarity.db` 覆盖。
> ⚠️ **第 11 项那句「由 ECDICT 中文释义覆盖」已于 2026-10-19 订正为错的**：ECDICT 给的是
> **中文释义**，回答不了「这个词借自哪种语言」。本项**已于同日量完**（路线图 §17 +
> `tests/measure_cross_lingual.py`）：`language_chain` 一支 66,914 词与模板一支 77,227 词
> **行级交集为 0**，并集 132,583（9.38%），按词频加权前 1,000 词 83.3% 有数据 ——
> 所以它**不是「已被覆盖」，是「确实有活可干」**，只是**用户尚未点名开工**。

---

#### ✅ 第 1 项「补导入 11 个字段」— 已完成（V11.32）

**用户 2026-10-17 原话**：「从第一项开始吧，就是从导入 11 个字段。」

**根因（比"漏了 11 项"更严重）**：同一张字段清单被**手抄在五处**，其中两份只有 6 项 →
**改哪一份都不会变红**，11 个字段 / 301,412 条关系**静默消失**，没有任何一步报错。
（`convert_wordnet_to_jsonl.py` 的清单 / `integrate_wordnet.py` 的 `field_mapping` /
`build_unified_index_v2.py` 的 `field_mapping` 与 `classify_relation` 的 `relation_map` /
测量脚本自带的 `WORDNET_REL_FIELDS`。）

**修法**：字段 → 类型 → 分类槽这条链抽进唯一权威 `data_processing/wordnet_fields.py`，
五个消费方全部 import；**import 失败要炸，不许退回旧表**。
新增 `data_processing/backfill_wordnet_relations.py` 做**增量回填**（不重跑端到端管线 ——
README §5.3 自认那条管线从没复跑过）。

**实测**：干跑抽 301,412 条 → 计划 **301,195 插入 + 217 合并 + 0 跳过**；
真写 **51.6 s 备份 + 215.1 s 单事务**，结果与计划逐项相等。

| 指标 | 前 | 后 |
|---|---:|---:|
| `relations` | 4,639,059 | **4,940,254** |
| `relation_categories` | 4,855,128 | **5,156,540** |
| `relation_type` 种数 | 11 | **21** |
| **12 个旧类型行数** | — | **一个没变** |
| 无 category 行的 relation / 主键重复组 | 0 / 0 | **0 / 0** |

前端一并补齐 `relationTypeName` / `NODE_COLORS` / `EDGE_COLORS`（+15 key）——
顺带发现 `etymology_relation`（153 万行）与 `morphophonology`（30.4 万行）在前端**一直没有名字**，
现已覆盖库里**全部 21 个**类型（守卫 §5 从源码解析三张表后与库对账）。

**验证**：`tests/check_wordnet_backfill.py` **17/17**、`tests/check_wordnet_field_map.py` 5 节全过、
`tests/_falsify_v1132.py` **9/9**（含 **2 项反向约束**），全部 md5 逐字还原；全套回归 7 项全绿。

**⚠️ 本项挖出但**没**修的两件事（已进路线图 §9.4 / §9.5，别当成"已完成"）**：
- **`/api/word/<w>/network` 的 `LIMIT` 没有 `ORDER BY`** → SQLite 按 rowid 取，新行 rowid 在末尾，
  **系统性落在截断线外**。实测 `tree` 只返回 `{derivation: 60}`（库里明明有 holonym 3 / meronym 13）、
  `rain` 只返回 `{derivation: 60}`。同一批数据在 `/api/word/<w>/relations` 里**完整可见**。
  修它要一个「按什么优先保留边」的策略决定，不属于本项范围。
- **`related`（145,132 行）与新导入的 `similar_to`/`also_see` 有 53,547 对重复**（全在 wordnet 侧）。
  删它就要动 145k 行既有数据，与「旧数据一条没变」直接冲突 → 故意保留，单独开项才能收口。

---

#### ✅ 第 2 项「反义清洗 + 细分」— 已完成（V11.33）

**用户 2026-10-17 原话**：「推上去，继续下一项。」（推进 V11.32 之后接着做路线图第 2 项。）

**开工第一件事是量它自己的前提 —— 结论是路线图写错了。** 原断言
「23,689 条反义里 13.0% 是给原词加否定词缀 = 噪声」，样例举的是 `abled → disabled`。
**`abled/disabled` 是完全正常的反义词** —— 把**构词方式**当成了**噪声标签**。
按那个判据一刀切，会把 `happy/unhappy`、`possible/impossible`、`regular/irregular`
一起清掉（恰好是学生最需要的那批）。

**重新量**：严格判据确实命中 3,174 条 = 13.40%（数字能对上），但**按「带前缀那一侧在不在
WordNet 词条库」拆开**看：两侧都是词条 4,001 / 带前缀侧不在 967 / 两侧都不在 760 /
基形不在但前缀侧在 61（全是真反义：`finity/infinity`、`abled/disabled`、`scathed/unscathed`）。
**真噪声只有 9.51%**（结构非法 535 = 2.26% + 生造形 1,717 = 7.25%）。

**三条判据教训**（都踩过）：
1. 判据必须落在**数据侧**（WordNet 12,520 词条），不能落在字符串形状上；
   ⚠️ kaikki（136 万 headword，连 `nonabhorrent` 都收，5,789 个前缀形只漏 80 个）**没有区分力**。
2. **判据的方向本身是设计**：我第一版看**基形**，误杀 61 条真反义（基形是逆构/黏着形）——必须看带前缀那一侧。
3. **黑名单靠"词像不像"必然误伤**：加 `'negative'` 想抓否定注记，误伤真术语 `north pole → negative pole`。

**放弃「互补 / 等级 / 关系」三分**（路线图原本的核心设计）：有 POS 的只有 **29.99%**、
两侧可分级的只有 **28.98%**、「互补 vs 关系」**没有任何数据源** —— 硬做 = 把猜测写成事实。

**实际落的五类**（互斥、有优先级，写进 `sub_category` 才看得见 —— 读过消费链才定的：
`query_relations_by_source()` 四级分组，而前端只用 category→sub_category 建树，detail 只进 tooltip）：

| 优先级 | kind | `sub_category` | 条数 |
|---:|---|---|---:|
| 1 | `inval` | `反义关系·无效条目` | 535 |
| 2 | `coined` | `反义关系·生造形` | 1,717 |
| 3 | `derived` | `反义关系·否定派生` | 4,037 |
| 4 | `gradable` | `反义关系`（细节进 detail） | 4,807 |
| 5 | `lexical` | `反义关系` | 12,593 |

**实测**：只 UPDATE 分类槽 **25,365 行**（56.3 s 备份 4,438,179,840 B + 16.2 s 单事务）。
`relations` **4,940,254 一条没变**、`relation_categories` **5,156,540 一条没变**、
**非反义分类行签名（行数 + Σid + Σ三列长度）前后同值**、无孤儿、**重算待更新 0 行（幂等）**。
`extra` 是**合并**写入（`{"antonym_taxonomy": {...}, "pos": "adjective"}`）—— wordnet 的 `pos` 必须保住。
顺带把 kaikki 侧的英文字段名归一成中文（`antonym`/`antonyms` 消失）。

**前端**（`app.js` 已 2,000 行，只加接线）：`relationItems` 打 `hidden` 标记 →
`filteredRelationItems` 里 `continue` → 新增 `hiddenRelationCount` → 标题旁显示
「另有 N 条无效条目已隐藏」。**顺手删掉一个潜伏短路**
（`if (!srcSel.length && !slotSel.length && !tagSel.length) return items;`）——
它**绕过下面所有过滤**，不删的话新加的 `hidden` 过滤在无筛选条件时会被静默跳过。

**验证**：`tests/check_antonym_backfill.py` 9 组（真库 DDL 建内存库）、
`tests/check_antonym_taxonomy.py` 5 节 12.2 s（含重算逐行比对 + 前端名单对账）、
`tests/_falsify_v1133.py` **10/10**（含 **2 项反向约束**，全部 md5 逐字还原）、
无头回归 **21 节**（新增第 21 节）。

**⚠️ 本项量出来但清不掉 / 故意不混进来的三件事**：
- **义项级反义被拍平成词级**：`buy` 的反义有 `cheap` / `disbelieve` / `pitch`，`free → literal`。
  单看都可能是对的（对某个义项），但 kaikki 是义项级、被拍平成词级。
  **清不掉**：`relations` 里没有义项 id 可引用（`refs` 只有 `line_num`），要清得回源文件按 sense 重建。
  量：全来自 kaikki 且挂 ≥6 个反义词的词有 **434 个**。已记路线图 §10.4。
- **生造形 1,717 条默认仍然展示**（`unbiblical`、`hittable/unhittable` 这类在 WordNet 里没有但确实是词）
  —— 只单列一格。**只有结构上不可能是词形的 535 条才由前端隐藏，库里一条不删。**
- **kaikki 侧其余 6 个语义关系的子类名还是英文**：`related` 92,805 / `synonym` 41,816 /
  `hyponym` 34,735 / `coordinate` 5,433 / `meronym` 4,719 / `hypernym` 3,533 = **183,041 行**。
  反义这次顺手归一了，其余**故意不混进这次提交**（否则「只有反义行变了」这个结论就浑了）。
  纯展示命名缺陷，**单独一项十分钟的活**，已记路线图 §10.5。

---

#### ✅ 第 3 项「多义拆分（同形异义）」— 已完成（V11.34）

**用户 2026-10-17 原话**：「好的，我们推到仓库里面进行下一项吧。」（先推 V11.33，接着做第 3 项。）

**开工第一件事又是量路线图自己的前提 —— 又是两处不准：**

1. **没有 `definitions` 表**。释义是 `words.definitions` 这一列（JSON 数组 `[{"pos","text"}]`，
   全部 **2,525,917** 个元素都只有这两个键）。所谓「拆」不是拆表，是拆列。
2. **`words` 一行不是「一个词」，是「词 + 词性 + 词源组」条目**：`bank` **13 行** / `set` **13** / `run` **9** /
   `draw` **7**。后端 `query_word_metadata()` 按行序把它们拍平成**一个**列表，前端 `definitionsList.slice(0, 5)`。

**所以真缺陷不是「义项存得不够细」，是展示时把条目边界抹掉了（截断口径 bug）：**

| 指标 | 数值 |
|---|---:|
| 拍平后超过 5 条的词 | 26,097（**1.85%**） |
| 其中「前 5 条全来自第一个条目」 | **12,732（48.79%）** |
| 被前 5 条完全挡住的「条目×词」 | 85,571（3.59%） |
| 同源同词性多行（真同形组） | 29,801，词源文本能区分的只有 **10,472（35.14%）** |

受害最大的恰好是**最高频的词**：`draw` 211 条 / 7 条目、`run` 183/9、`break` 182/8、`cut` 155/9、
`take` 149/6、`set` 147/13。

**改了什么（`web_service/` 真改动 → `API_VERSION` V11.30 → V11.34；数据库一条没动）**

| 文件 | 改动 |
|---|---|
| `web_service/pos_norm.py`（新，176 行） | 词性**唯一权威**：11 条别名（`adjective→adj` / `adverb→adv`…）+ 29 个中文标签 + 29 个排序位。**前端不另写一份表**（铁律 12）。`python web_service/pos_norm.py` 自带自检 |
| `web_service/web_api.py` | `query_word_metadata()` 新增 `entries`（`source` / `pos` / `pos_labels` / `pos_rank` / `definition_count` / `def_indices`）；`merged.pos_list` 归一后去重；`API_VERSION` → **V11.34** |
| `frontend/vue_latest/js/app.js` | 新增 `definitionGroups` / `visibleDefinitionGroups` / `hiddenDefinitionGroupsCount` / `visibleDefinitionIndices`；释义翻译由「写死前 5 条」改成「**按可见下标翻**」（展开后补翻新露出的） |
| `frontend/vue_latest/index.html` | 释义区按组分块；**单组词不加组标题**（98% 的词视觉不变，保持 V11.3 的扁平样子） |
| `frontend/vue_latest/css/style.css` | `.def-group` / `.def-group-head` / `.def-expand-btn` |

- **`def_indices` 是「归属分区」**：同一句释义被多个条目重复收录时只算给**第一个**收录它的条目，
  因此 `sum(len(e['def_indices'])) == len(merged['definitions'])` 且下标正好覆盖 `0..n-1`。
  ⚠️ 第一版写成「只要不在这一个条目的列表里就加」→ `bank` 归属 64 / `merged` 63，**分区不成立**；
  改成跨所有行共享一个 `claimed` 集合才对。
- **去重键必须比较全部键**：`_definition_key()` 用 `json.dumps(d, sort_keys=True)`。
  只比 `pos+text` 会把「只差 `tags`」的两个义项合并掉（Python 的 `dict ==` 是内容相等、**与键序无关**）。

**组标签为什么是「词性 + 序号」而不是词源**：`bank` 的名词确实 3 组（银行 / 河岸 / 堆），
但**只有 35.14%** 的同源同词性组词源文本不同，其余 64.86% 连词源都区分不开（wordnet / unimorph 没有词源字段）。
印词源要么一多半是空的，要么是 `Proto-Indo-European *bʰeg-` 这种用户看不懂的东西 → 只写 `名词①` / `名词②`。

**验证**：`tests/check_polysemy_split.py` **45 条断言 / 7 节** exit 0（含归属分区独立复算 + 内建自测、
词性归一、去重与旧实现等价、真库现实、前端源码契约）；`tests/_falsify_v1134.py` **10/10 全 HIT 且 md5 逐字还原**
（**含 1 项反向约束**：把守卫自己的「分区判据」放水成永远返回空，§2 内建自测必须抓住它 —— 证明守卫不是空转还判绿）；无头回归新增**第 22 节**（22 节 exit 0，
暴露 **364** 名 / **128** 项）；全套回归 7 项全绿。测量可复现：`tests/measure_polysemy_gap.py`（7 节，全表 238 万行流式扫）。

**⚠️ 本项量出来但故意没修的三件事（外加一项新记档）**：
- **`sources` 字典仍是「每源一行」的旧形状**（`result['sources'][source] = metadata` 是**赋值不是追加**），
  挡住 **144,884 行（6.09%）**。前端只读 `merged` 所以还没造成可见错误，要完整条目请读 `entries`。
  改它的形状属于 API 破坏性变更 → 单独一项。已记路线图 **§11.5**。
- **义项级反义被拍平成词级**（`buy → cheap`）**依然清不掉**：本项新增的 `entries` 是**行级**视图，
  `relations` 里仍然没有义项 id —— 两者解决的不是同一个问题（§10.4）。
- **专名（`name`）义项只排到最后、不过滤**：`happy` 的 `name` 组有 10 条「A male given name」。
  过滤掉等于替用户决定「什么义项不值得看」，这条判断不该由代码单方面做。

#### ✅ 第 4 项「语域 + 主题打标」— 已完成（V11.35）

**开工第一件事又是量路线图自己的前提，又是两处不准**（这已是连续第三次）：

| 路线图原文 | 实测 | 差在哪 |
|---|---|---|
| 语域覆盖 **14.7%** | **9.76%**（174,421 / 1,787,236 义项） | 分子用「标签出现次数」、分母用「条目数」，两个分母混用 |
| 语域标签 **15 种 / 220,099 次** | **14 种 / 190,878 次** | 逐行子串计数：`formal` 把 `informal` 数了进去，`archaic` 命中了词源正文 |

**而路线图漏了最关键的一点**：`words` 表**根本没有 tags 列** —— `build_unified_db.py:161-166`
只取 `sense['glosses']`，`sense['tags']` / `sense['topics']` 整段被丢弃。
所以这不是「标签太稀疏」，是「**源里有、库里 0 条**」，与 §0 那张表同一个病。

**第二个必须先量的决定是粒度**（实测 `tests/measure_register_gap.py`，9 节，3.3 GB 源全量）：

| 指标 | 数值 |
|---|---:|
| 义项级 / 条目级 语域覆盖 | **9.76%** / 9.75% |
| 带语域条目里**全部**义项都带标签 | 116,569（**80.07%**） |
| 带语域条目里**只有部分**义项带标签 | 29,014（**19.93%**） |
| `tags` / `topics` / `raw_tags` 词表 | 627 种 / 721 种 / 5,880 种 |
| 一个义项带几个 topic（平均） | **3.65** 个（层级累积） |
| topics Top-80 累计覆盖 | **90.23%**（长尾 48 种只出现 1 次） |

`bank` 的反例很直接：第 5 条释义「Money; profit.」是 `slang`，第 1 条「A branch office…」不是。
按词打标会把整个 `bank` 说成「俚语」→ **只能建义项级表**。

**改了什么（`web_service/` 真改动 → `API_VERSION` V11.34 → V11.35；这次数据库真的动了）**

| 文件 | 改动 |
|---|---|
| `web_service/register_taxonomy.py`（新，299 行） | **收敛表唯一权威**：14 个语域 code → (code, 中文, 组)、6 个组 + 固定排序位（写死，不依赖 set 迭代顺序）、80 个主题中文名、`register_of` / `registers_of_raw` / `register_codes` / `register_group_rank` / `primary_topic`。**表外一律 `None`，绝不猜** |
| `data/unified_db/vocabulary.db` | 新表 `word_sense_tags(word_id, def_index, kind, tag, rank)`，主键 `(word_id, def_index, kind, tag)`，写入 **1,068,425 行**（register 195,854 / topic 872,571），覆盖 **317,369** 个 `words` 行 |
| `data_processing/backfill_sense_tags.py`（新，502 行） | 默认干跑、`--apply` 才写；两遍流式（先全表 topic 频次定 `rank`，再逐行落库）；写前备份 4,463,333,376 B、单事务、写后 7 项不变量 + 旧表前后签名比对 |
| `web_service/web_api.py` | `query_word_metadata()` 新增 `definition_tags`（键是**释义下标**）与 `tag_stats`（`available` / `register_defs` / `topic_defs` / `topics_total` / `topics_shown` / `topics_hidden`）；每个 `entry` 新增 `registers`；`API_VERSION` → **V11.35** |
| `frontend/vue_latest/js/sense-tag-module.js`（新，139 行） | `definitionTags` / `tagStats` / `registerSummary` / `tagMismatch` / `defRegisters(i)` / `defTopics(i)`。**模块里没有任何中文标签表**（铁律 12） |
| `index.html` / `style.css` / `app.js` | 释义区顶部汇总条（语域 chips + 「另有 N 个领域标签未显示」+ 不一致告警）、每条释义下挂自己的标签、6 个组色 |

**两个关键判断的依据**：

- **「最具体的那一个主题」= 全表频次最低的那个**（同频按字典序）。依据只有一条可测事实：
  越具体的类目挂的词越少 —— `natural-sciences` 99,022 → `sciences` 78,167 →
  `physical-sciences` 64,201 → 38,483 → 16,299 单调递减。不引入「哪个类目更高级」的人工先验。
  表外的 641 种 topic **照样入库、不显示、但必须报数**（`tag_stats.topics_hidden`）。
- **`def_index` 对齐是证出来的**：建库按 sense 顺序对每条非空 gloss 追加一条定义，所以
  「第 k 条非空 gloss == 第 k 条 definition」。回填逐行断言 `len(defs) == cnt[line_no]`，
  不符就记入 `mismatch`（攒到 10 条即停）、扫完整事务 `ROLLBACK`；干跑对**全部 1,492,835 行**核对 0 条不符。

**验证**：`tests/check_sense_tags.py` **104 条断言 / 7 节** exit 0（收敛表自洽 / 表结构 /
全库不变量 + **内建自测** / 真实词 `bank` / API 端到端 / 缺表降级 / 前端源码契约）；
`tests/_falsify_v1135.py` **10/10 全 HIT 且 md5 逐字还原**（含 **1 项反向约束**：把「部分义项带标签」
的判据放水成恒不成立）；无头回归新增**第 23 节**（23 节 exit 0，暴露 **371** 名 / **135** 项）；
ctx 契约通过（hub 149 → 150，模块↔模块依赖点仍 42）；全套回归 7 项全绿。
测量可复现：`tests/measure_register_gap.py`（9 节，3.3 GB 源 + 238 万行全量）。

**⚠️ 本项量出来但故意没修的四件事**：
- **641 种 topic 入库不显示**（721 种只收敛 80 个 = 90.23% 覆盖；给 721 个都写中文名的收益极低，
  长尾 48 种只出现 1 次）→ 选择**报数**而不是硬塞（路线图 §12.8）。
- **WordNet 的 836 个 `domain_topic` 名字是同义词重复计数**：按「挂了哪些词」折叠后只有
  **458** 个不同词集（208 组共享同一词集、折叠掉 378 个名字）→ **没拿它当展示清单**。
- **语域只覆盖 kaikki 一个源**：另外四个源源里就没有这个字段 —— 界面上「没有语域标签」
  **不能读成「它是中性语域」**。
- **`raw_tags`（5,880 种 / 0.71% 义项）没有用**：要用得先证明与 `tags` 不冲突。

**⚠️ 顺手记下的两个方法论坑（已进 AGENTS.md §6）**：
① **`def_index` 不是 API 的键** —— 库的是「那一行里的第几条」、API 的是「跨行去重后的第几条」，
守卫第一版拿两个下标直接比，报出 `API [5,13,30,40] / 库 [3,5,6]` 的**假失败**，改成按释义文本对账；
② **`0 or X` 在 Python 里就是 `X`** —— 假绿检验的反向约束项第一版这么「改坏」，等于没改，MISS。

---

#### ✅ 第 5 项「搭配网络」— 已完成（V11.36）

**开工第一件事又是量前提，这次不是「数字不准」，是「语料根本不是纯文本」**：
`data/sources/brown.zip` 是**带词性标注**的 Brown（`The/at Fulton/np-tl County/nn-tl …`），
而 `web_service/word_family.py::count_words()` 用 `[A-Za-z]+` 在**整行原文**上 `findall` ——
`Fulton/np-tl` 被切成 `Fulton` + `np` + `tl`，再靠「只保留全小写」过滤，而 **`np`/`tl` 本来就是全小写**，
一条都没挡住。后果：`word_freq` 频次第一的「词」是 **`nn`（169,970 次）**（`the` 才 62,946），
`in` 被算成 142,488（真值 21,337）。**这不是搭配的问题，是词族排序的主信号一直被污染。**

**改了什么**：

| 文件 | 改动 |
|---|---|
| `web_service/brown_corpus.py`（**新，249 行**） | **语料读取唯一实现**：文件筛选（`ca01` 式命名）/ 标签归一（`fw-`·`a+b`·`-tl`·`-hl`·`-nc`·`$`·`*`）/ 词性中文标签（表外 `None`）/ 词形门槛 / `tokenize`·`iter_sentences`。带 6 组自检 |
| `web_service/word_family.py`（改） | `count_words()` 改走它，`word_freq` 重建 **21,435 → 21,569 行**、纯标签串 **241 → 0**；词族回归 101/101 仍全绿 |
| `data_processing/build_collocations.py`（**新，253 行**） | 两遍流式（词频/词性 → 窗口 ±4 句内共现），默认干跑、`--apply` 才写；先 `.tmp` 再 `os.replace`；丢弃项**都报数** |
| `data/collocations.db`（**新库，6.4 MB**） | **149,123 行**（左 74,349 / 右 74,774；实词 90,071 / 介词·小品词 59,052）、覆盖 **10,628** 个 target；另两张表 `targets` / `meta` |
| `web_service/collocation.py`（**新，182 行**） | 查询层：`content` / `function` 两组分开，门槛从 `meta` 读，`CONTENT_MIN_PMI=1.0` 只当门槛 |
| `web_service/web_api.py`（改） | 新接口 `GET /api/word/<w>/collocations?limit=8` + `--colloc-db` 参数；`API_VERSION` → V11.36 |
| 前端 3 个文件（含新增 `collocation-module.js` 147 行） | 「🧩 搭配」面板：左右 × 四组、次数分档、`collocHidden` 报数、两种空状态、防串台。**不存阈值与中文词性表** |

**门槛都是量出来的拐点**：只留实词 `count≥2` 覆盖 70.7% 的 target，**加介词/小品词 → 94.2%**；
「全部词性」99.6% 的代价是把 `the`/`and` 写成搭配。**PMI 只当门槛（≥1.0，只滤 8% 实词对），
组内按次数排序** —— 纯 PMI 排序会把 `count=2` 的生僻词顶到最前（`take ← hetman`）。

**⚠️ 如实记录的边界（路线图 §13.6）**：
- **97.1% 的主库词形永远不会有搭配**（1,412,855 里只有 41,003 在语料出现过）——
  「没有搭配」只能读成「这 100 万词语料里没有」。
- **654 个 target 一条搭配都没有**（所有共现 < `min_count`），返回 `no-data` + 门槛说明。
- **小语料 PMI 压不完**：`set` 左侧仍有 `hereunto(7)`、`take` 左侧仍有 `let(16)`/`people(6)`。
- **语料是 1961 年的 Brown**（美式、书面），不代表当代口语。
- 本项**只统一了两处语料读取**，`data_processing/` 里其他脚本的切分**没有逐个排查**。


---

#### 📋 调研阶段的结论（原文保留）

**一句话结论**：用户列的那批「新词汇关系」里被判定为「缺数据」的**一大半，不是缺数据，是源里有、没导入**。

**最大的发现（V11.32 已落地）**：`data/sources/wordnet/wordnet.jsonl` 里躺着 11 个关系字段、
约 **30 万条**关系，而主库当时**一条都没有** —— 因为导入层 `field_mapping` 只映射了 6 项
（`integrate_wordnet.py` 与 `build_unified_index_v2.py` 两处同样 6 项；**行号已过时，别按行号找**）。
其中 `holonyms` 100,026 条 / `meronyms` 100,026 条 / `entailments`（蕴涵）2,318 条 /
`causes`（因果）1,018 条 / `similar_to` 49,588 条 / 三个 domain 合计 34,421 条。
**铁证**：`build_unified_index_v2.py` 早就写好了 `meronym` / `holonym` 的分类行 ——
设计时想做，实现时漏了。

**另外两条改口（实测推翻口头判断）**：
- **语域标签不是我最初说的「几乎白拿」**：`senses[].tags` 覆盖 73.8% 里**绝大部分是语法标签**
  （`plural` 51.96% / `form-of` 35.90%）；真语域标签全文件合计只有 **220,099 行**
  （`obsolete` 3.09% / `archaic` 2.05% / `slang` 1.82%…），**小一个数量级**。
  ⚠️ **V11.35 订正**：这一段的分母换了个说法（是「行」不是「义项」），而且那 220,099 是**逐行子串计数**
  （`formal` 会把 `informal` 数进去、`archaic` 会命中词源正文）；按数组元素精确数是 **14 种 / 190,878 次**、
  覆盖 **9.76% 义项**（`tests/measure_register_gap.py` §2/§3）。上面第 4 项的表格为准。
- **情感极性数据极稀**（`derogatory` 0.62% / `vulgar` 0.41% / `pejorative` **0.03%**）
  → 必须外挂情感词典，不是「打标」。

**⚠️ 方法论坑（本次最有价值的沉淀）**：同一件事我先后用了两个**都有偏置**的采样方法，
把 kaikki 的发音覆盖率从真值 **9.37%** 抬到 **86.3%**（读文件头切片 = 字母偏置）和 **35.2%**
（按字节 seek = 长度偏置）—— **偏差方向相同，所以两个错值不会互相报警**。正解是**按行序等距**。
另有一个「假缺口」实例：`words.pronunciation` 只 5.88% 看着像导入缺口，逐行对账后
**源 139,949 行 vs 库 139,948 行 = 1:1，一条没丢**，是采样偏置造出来的假象。

**建议开工顺序**（难度 × 价值）：~~① 补导入 11 个字段~~（**V11.32 已完成**）→
~~② 反义清洗 + 细分~~（**V11.33 已完成**；⚠️ 本行原文写「13.0% 是加否定词缀的噪声」**已被实测推翻**，
见上方第 2 项——真噪声只有 9.51%）→
~~③ 多义拆分~~（**V11.34 已完成**；⚠️ 本行原文写「`definitions` 本就逐义项，只需在查询/展示层拆」**也有两处不准** —— 没有 `definitions` 表、`words` 一行也不是「一个词」而是「词 + 词性 + 词源组」条目；真缺陷是拍平后的前 5 条截断，见上方第 3 项）→ ~~④ 语域 + 主题打标~~（**V11.35 已完成**；⚠️ 本行原文写「语域 14.7% / 15 种标签 220,099 次」**也不准** —— 实为 **9.76%** / **14 种 190,878 次**，且 `words` 根本没有 tags 列，见上方第 4 项）→ ~~⑤ 搭配网络~~（**V11.36 已完成**；⚠️ 本行原文写「Brown 语料 118 万词符 / 6.99 万词型已就位」**也不准** —— 真实语料 **500** 个文件、真词 token **998,360**、去重词型 **46,695**，而且 `brown.zip` 是**带词性标注**的，见路线图 §4 / §13.1）→ **⑥ 语义韵**。

**⚠️ 补导入那项的风险（现已验证可承受）**：主库 4GB 且**端到端从没复跑过**（README §5.3 自认）。
V11.32 的实际处置 = **备份 4.26 GB → 单事务增量写入 → 按类型逐个对账证明旧数据一条没变**，
全程没碰 `build_unified_db.py`。**下次再做数据层改动，沿用这套三步，别开新路子。**

**推进条件**：用户说「一项一项来」→ **第 1～8 项（V11.32 / V11.33 / V11.34 / V11.35 / V11.36 / V11.38 / V11.45 / V11.39）全部交付完毕**。
📌 **2026-10-17 已完成**：第 6 项「语义韵」= 外部数据第 2 步（SentiWordNet），**V11.38 落地**。
📌 **2026-10-18 已完成**：**第 7 项「共现网络」= V11.45**（详见下方交接日志
「2026-10-18 13:0x–13:4x」；⚠️ 做的是形状 A 一阶互配边，不是本段原先设想的二阶扩展）。
⚠️ 落地时**推翻了下面那句的覆盖数字**：调研写的 69.37% / 85.60% / 95.07% 是「词典里有条目就算覆盖」，
真实能给出褒贬的是 **29.84% / 33.66% / 67.22%**（76.33% 的 synset 是纯客观的）。详见路线图 §14.1。
✅ **第 9 项「程度级阶」= 已落地（V11.73）**。~~2026-10-19 曾判「不做」~~，2026-10-20 复核把「估计」换成实测后翻案，
落地形态见路线图 §16.8（独立小库 84 KB + `metadata.degree_scale` + 前端面板）。下面是当初判「不做」时的分析，**保留作背景**：
卡片原判「没有现成数据、只能半自动」**只对了一半**：

- **「半自动」不成立**：`attribute`(3,252 行) 勾出来的是**离散对立值**（alive/dead、male/female），
  `size` 维度下只有 `big/large/little/small` —— 卡片举例的 `huge/enormous/tiny/gigantic`
  **全无 attribute 记录**，梯子只有半截。
- **「没有现成数据」错在范围**：WordNet 是**故意**不编码的（Miller 1995：2,500 多个形容词簇里
  **不到 2%** 能排成有序级阶），但学界后来产出 3 套带刻度的公开数据（deMelo 87 / Cocos 79或77 /
  Wilkinson 21 条 half-scale，合计 **939 对**，MIT），主库覆盖 **100%**。
- **但增量只有一个 `<` 号**：`synonym` 已表达「huge/enormous/immense/vast 是一族」；
  覆盖率对 141 万词形是**千分之零点几**；落地成本 ≈ 一个完整版本周期 → **ROI 不划算**。

三轮搜索（12 个托管平台 + 学术平台）结论：公开源**收敛封闭**，无被遗漏的现成大词表。
调研全文 `docs/DEGREE_SCALE_RESEARCH.md`，测量脚本 `tests/measure_degree_scale.py`，
终态记录见路线图 **§16**（含若重启的最低成本做法）。

---

### T11 · 外部数据源接入（`docs/EXTERNAL_DATA_SOURCES.md`）— 🟢 **7 步全部走完**：第 1 步（V11.37）/ 第 2 步（V11.38）/ 第 3 步（V11.39）/ 第 4 步（V11.40）/ 第 6 步（V11.41）/ 第 7 步（V11.42 + V11.43）已完成；第 5 步用户决定不做；**没有第 8 步**

**来源**：2026-10-17 用户令「先把提交上去……之后按你建议的顺序进行，一项一项来」。
调研产出 `docs/EXTERNAL_DATA_SOURCES.md`（7 个候选源的对账 + 建议接入顺序），**第 1 步已落地**。

> ⚠️ **本标题 2026-10-19 订正**：上一版写「第 7 步调研已完成，接不接等点名」，
> 那是对 V11.41（2026-10-17）时刻的记述 —— **第 7 步 OANC/MASC 已于 V11.42 落地**
> （把 `collocations.db` 从 1961 年的 Brown 换成 Brown + OANC 书面），
> **尾巴由 V11.43 收干净**（单字母行 20,657 条删掉 + `word_freq` 换 OANC：
> 21,569 → **68,847** 词，`the` 62,713 → 674,914）。
> ⚠️ 重建会把单字母行带回来 —— 重建后必须补跑
> `clean_collocations_single_letter.py --apply`，否则 V11.43 白删。

**建议顺序**（该文档 §5，按「补的缺口 × 落地成本」排，**一项做完等点名**）：
1. ✅ **ECDICT**（音标 / 屈折 / 中文离线兜底 / 考试分层）— **V11.37 已完成**
2. ✅ **SentiWordNet**（语义韵）— **V11.38 已完成**（注意：这既是「外部数据第 2 步」，也是 **T10 的第 6 项**，是同一件活；落地后覆盖率从 69.37% 订正到 **29.84%**）
3. ✅ **wordfreq**（当代词频，替掉 1961 年的 Brown）— **V11.39 已完成**（同时也是 **T10 第 8 项**「词频/难度扩容」，同一件活；落地后订正了两件事：覆盖率不是「更准」而是「过去 97% 的成员没有信号」，以及 `zipf=0` 是「查不到」不是「罕见」）
4. ✅ **OEWN 2025**（义项级锚点：义项边界 / 义项级反义 / 例句 / 领域）— **V11.40 已完成**（落地后订正了三件事：① 主库「已经够用」不成立 —— `relations` 里没有义项 id，反义只能挂词级，`buy` 的对手被错挂成 `cheap`；② 覆盖率不是「差一点」而是差 40 个百分点 —— lemma 下划线不归一化会从 97.30% 掉到 57.84%；③ offset 不是 ID，是字节偏移，按它对齐只中 0.005%）
5. ❌ **Tatoeba**（中文例句）— **用户 2026-10-17 决定不做**：社区众包质量参差；双语例句改走「联网网页翻译 / 本地模型翻译」（例句主库已有 327,172 条 = 13.7%，缺的只是中文）
6. ✅ **CMUdict**（美式音标）— **V11.41 已完成**（注意：定位从「兜底」改成「**第二套体系**」—— 主库音标 6.99%、ECDICT 是英式，两份只重合 23.13%；真缺口 39,609 个词形）
7. ✅ **OANC / MASC**（现代语料）— **调研 2026-10-17 完成**（无代码改动），记录见 `docs/ANC_RESEARCH.md`；
   **落地 = V11.42**（换 `collocations.db` 语料）+ **V11.43**（收尾）。
   三个判据当时都有答案：① OANC **8,826 篇 / 14,516,037 真词**（zip 334,161,342 B，sha256 与官方清单一致）；
   ② 格式是 **XCES（OANC）/ GrAF（MASC）+ PTB 词性**，接它要一张 **18 条 PTB→Brown 映射** + 字符偏移切片 +
   clitic 规则，**必须落在 `brown_corpus.py`**；③ 覆盖率：target **11,282 → 40,997**（**93% 在主库有词条**），
   前 1 万常用词 **64.71% → 88.25%**、前 2 万 **40.21% → 81.60%**。
   **V11.42 落地时定下的三条取舍**（写在这里是因为它们会反复被问）：① target 用「每语料各投一票」；
   ② `n't` 是合并不是丢弃；③ 单字母看字符邻接。
   ⚠️ **ANC 格式坑（踩过一次）**：`-hepple.xml` 的 token 没有 string、只有 `from/to` **字符**偏移；
   句子层书面是 `type="s"`、口语是 `type="u"`（漏一个 → 句内 token 97.46% 变 19.35%，**且不报错**）；
   **`TARGET_POS` ≠ `CONTENT_POS`**。
   ⚠️ **第 7 步做完就到清单终点了** —— 该文档 §3.8「看过但不建议」那批就是结尾，**不接新源**。

#### ✅ 第 6 步「CMUdict 美式读音」— 已完成（V11.41）

| 文件 | 改动 |
|---|---|
| `web_service/us_pron.py`（新，**320 行**） | 只读查询层：`VOWELS` 15 / `CONSONANTS` 24 / `ONSETS` **68** 个合法音节首；`ipa_of()` 按**最大音节首**放 `ˈ`/`ˌ`，未知音素 / 空读音**抛 `ValueError`**（不静默跳过）；`_empty()` 保证空响应形状与成功时一致 |
| `data_processing/build_cmudict.py`（新，**276 行**） | 建库，**默认干跑**、`--apply` 才写；先剥行内 `#` 注释再分词（22 行，不剥音素表 69 → 84）；剥 `(n)` 变体；坏行 / 重复 / 注释行 / 双主重音 / 无重音**全部写进 meta** |
| `web_service/web_api.py`（改，+46 行） | 新接口 `GET /api/word/<w>/pron-us` 与 `GET /api/pron-us/status` + `--cmudict-db` 参数（`off` 可关）；`API_VERSION` → **V11.41** |
| `frontend/vue_latest/js/uspron-module.js`（新，**151 行**） | 14 个名字；`usPronOthers` 按 **`variant > 0`** 过滤（不用 `slice(1)` 猜）；体系名 / 重音说明**全部由接口下发** |
| `frontend/vue_latest/index.html` / `css/style.css` | 「词典补充」里**美式一行**（与英式**并列、不合并**）+ 三种空状态（`db-missing` 给命令 / `no-entry` 说「CMUdict 收的是词」/ `bad-row` 说「宁可不显示也不显示半个音标」）+ `.uspron-*` 5 个类（冷青灰） |
| `tests/check_cmudict.py`（新，**626 行**） | **171 条断言 / 6 节**：表结构 / **独立 SQL + 独立正则的全库不变量** / **11 个词的 IPA 逐个钉死** / 判据自检（6 类坏行 + `caught == 6` 聚合断言）/ 真走 Flask 路由 / 前端源码契约（**剥注释后 0 个 IPA 字符 / 0 个 ARPAbet token**） |
| `tests/_falsify_v1141.py`（新，**222 行**） | **12/12 全 HIT**（含 **1 项反向约束** + **4 项数据侧**），md5 逐字还原 |
| `tests/verify_frontend_headless.js`（改，+125 行） | 新增**第 29 节**（10 条断言，含「缺 `variant` 时不许把首读音重复当成另一种读法」反向约束） |

**数据事实**：`data/cmudict.db` **5,197,824 B** / `pron` **135,166** 行（**126,052** 词形 + **9,114** 变体）/
`meta` **22** 键 / 音素 token **69**（15 元音 × 3 重音 + 24 辅音）/ 合法音节首 **68** / 坏行 **0** / 重复 **0**。
**`vocabulary.db` 与另七个小库一条没动**。

⚠️ **四个形态都是先量出来的**（每一个都能让功能「静默半死」）：行内 `#` 注释 22 行（坏行数还是 0）/
`word(2)` 是同一词的另一种读音（9,114 条）/ 1,518 个复合词两个主重音（照源保留两个 `ˈ`）/
**归一化结论与 OEWN 相反**（「连字符→空格」反而少命中 206 个 → 本项不做归一化）。

#### ✅ 第 4 步「OEWN 2025 词网义项」— 已完成（V11.40）

| 文件 | 改动 |
|---|---|
| `web_service/oewn.py`（新，**337 行**） | 只读查询层：`_norm_word()` 做**同一个归一化**（下划线→空格）；每个义项都带 `sense_key`，**除 `head` 外没有任何 `off` 字段**；`pos_label` 一律走 `pos_norm.py`（**中文词性只有一处出处**）；`_empty()` 保证空响应形状稳定 |
| `data_processing/build_oewn.py`（新，**652 行**） | 建库，**默认干跑**、`--apply` 才写；先 `.tmp` 再 `os.replace`；`normalize_lemma()` 顺序是设计（去括号后缀 → 下划线换空格 → 小写）、`unescape_sense_lemma()` 处理**四种转义**、`read_data_file()` **按空白分词**解析 WNDB |
| `web_service/web_api.py`（改，+44 行） | 新接口 `GET /api/word/<w>/wordnet` 与 `GET /api/wordnet/status` + `--oewn-db` 参数（设为 `off` 可整体关闭）；`API_VERSION` → **V11.40** |
| `frontend/vue_latest/js/wordnet-module.js`（新，**187 行**） | 19 个名字；**列表 key 用 `sense_key`**；词性中文 / 领域中文 / 库规模一律由接口下发（前端 0 处硬编码） |
| `frontend/vue_latest/index.html` / `css/style.css` | 「🕸 词网义项」块（义项徽标 + 义项号 + head 组 + 领域 / gloss / 同义 chips / **义项级反义** / 例句 / 页脚报数）+ `.wordnet-*` 10 个类；**三种空状态分开**（`db-missing` 给命令、`not-found` 说「不等于没有词义」、正常） |
| `tests/check_oewn.py`（新，**673 行**） | **185 条断言 / 6 节**：表结构 / **独立 SQL 复算的全库不变量** / **外部英语事实当判据**（`buy` 名词义项无反义、动词义项只有 `sell`、`cosy` 三个 `sense_no=1`、`the` 不在库）/ 判据自检（6 类坏行全抓）/ 真走 Flask 路由 / 前端源码契约 |
| `tests/_falsify_v1140.py`（新，**236 行**） | **12/12 全 HIT**（含 **1 项反向约束** + **4 项数据侧**），md5 逐字还原 |
| `tests/verify_frontend_headless.js`（改，+134 行） | 新增**第 28 节**（10 条断言，含「反义缺义项号不许编数字」反向约束、前端 0 处硬编码） |

**数据事实**：`data/oewn.db` **41,451,520 B** / `synset` **107,519** / `sense` **185,129**（对齐失败 **0**、重复 **0**）/
`synset_word` **185,129**（去重后 **127,311** 词形）/ `antonym` **7,988** / `synset_example` **48,707** /
`synset_domain` **14,699** / `meta` **27** 键。**`vocabulary.db` 与另六个小库一条没动**。

**为什么非要接这一份**：主库 `relations` 里**没有义项 id**，反义只能挂到「词」上 ——
`buy` 的反义是 `cheap`（副词义项的对手）、`disbelieve`、`reject`、`pitch`…共 8 个；
而 OEWN 给的是「购买」义项 → **`sell`**、名词义项「划算的买卖」→ **没有反义**。
V11.33 已把这条记为「量得出来但清不掉」（`RELATION_ROADMAP.md` §10.4），**本步就是那个旁路**：
不清洗主库，另开一份源生就是义项级的数据，界面**并列展示、明确不做对齐**。

⚠️ **四个形态都是先量出来的**（每一个都能让功能「静默半死」）：
- **下划线**：OEWN 128,511 个 lemma 里 **52,934 个**是 `physical_entity`；主库 141 万词形里
  **357,810 个含空格、0 个含下划线**。不归一化命中 **57.84%**，归一化 **97.30%**，
  再滤掉 1,628 个怪字符 **98.01%** —— 差 40 个百分点，而界面只会显示「没收录」。
- **括号后缀**：`outback(a)` / `used_to(p)` / `galore(ip)` 共 **914 个**。
- **sense_key 四种转义**：`-apos-`/`--`/`-sol-`/`-plus-`。只做第一种时 **7,752 条**对不上
  （`20/20` 的 key 是 `20-sol-20`），四种都做后 **0 条对不上**。
- **按固定列切 WNDB 会错位**：跳过一个空格 → `lex_filenum` 读成 4（真实 40）、
  `ss_type` 读成 `'0'` → **107,519 个 synset 的词性全变成数字**。必须按空白分词
  （`w_cnt` 十六进制、`p_cnt` 十进制，**两种进制混在同一行**）。

**已知边界**：① 对主库词形只覆盖 **8.83%**（124,769 / 1,412,855），反向看 OEWN 词形 **98.00%** 主库也有；
② **WordNet 不收冠词**（`the` 在库里 0 条，主库有）—— 两套来源各自的边界；
③ **只并列、不对齐**（猜出来的对齐比没有更糟）；
④ 义项序号在形容词侧**不唯一**（`cosy` 三个 `sense_no=1`），界面必须同时显示 `head` 组。

#### ✅ 第 1 步「ECDICT 补充库」— 已完成（V11.37）

| 文件 | 改动 |
|---|---|
| `web_service/ecdict.py`（新，**240 行**） | 查询层 + **映射表唯一出处**：8 种屈折类型 / 8 种考试标签 / 音标体系说明串。**表外 code 一律返回 `None`，不猜**（`kind_label` / `tag_label`） |
| `data_processing/build_ecdict.py`（新，**362 行**） | 建库，**默认干跑**、`--apply` 才写；先写 `.tmp` 再 `os.replace`。`edges_from_exchange()` 是「exchange → 边」的**唯一实现**（`measure_external_coverage.py` §5 也复用它） |
| `web_service/web_api.py`（改） | 新接口 `GET /api/word/<w>/reference` + `--ecdict-db` 参数（设为 `off` 可整体关闭）；`API_VERSION` → **V11.37** |
| `frontend/vue_latest/js/ecdict-module.js`（新，**189 行**） | 19 个名字；**不存中文标签表、不存标签码**（后端下发）；`ecdictRankText()` 负责给排名加 `#` |
| `frontend/vue_latest/index.html` / `css/style.css` | 「📚 词典补充」面板（音标 + 体系说明 + 原始串警示 / 难度行 / 屈折 chip / 中英释义 / 页脚报 `inflections`·`phonetic_raw`·`dangling`）+ `.ecdict-*` 全套样式 |
| `tests/check_ecdict.py`（新，**519 行**） | **232 条断言 / 6 节**：表结构 / 全库不变量 / **外部英语事实当判据**（`go→went/gone/going/goes`、`cut` 三形同形）/ 判据自检（干净库不误报、塞 `pd` 必被抓）/ 真走 Flask 路由 / 前端源码契约 |
| `tests/_falsify_v1137.py`（新，**235 行**） | **16/16 全 HIT**（含 **1 项反向约束** + **3 项数据侧**），md5 逐字还原 |

**数据事实**：`data/ecdict.db` **74,883,072 B** / `entries` **770,611** / `inflections` **81,177** /
`meta` 11 键。按类型：`s` 34,399 / `i` 12,992 / `p` 12,003 / `d` 11,537 / `3` 8,834 / `r` 850 / `t` 557 / `f` 5。
**`vocabulary.db` 与 `word_family.db` 一条没动**。

⚠️ **开工时推翻了自己上一轮调研文档里的两个数**（连续第五次「文档数字不准」，这次错的是自己写的）：
- 屈折边 **196,391 → 81,177**：`0:`/`1:` 是**元数据**不是边（各 58,625 个），而且 `1:` 是**拼接串**
  （`pd`/`dp`/`s3`/`3s`/`s3d`/`ip` 共 **12,006 条复合码**），不拆就多出 **11,416 条假边**。
- 音标**不是纯 ASCII**：实测 **69.59% 含 IPA 专用字符**，正确说法是「英式混排记法」（重音 `'`、长音 `:`），
  与主库 `words.pronunciation` 的**真 IPA** 不是一套。

⚠️ **如实记录四条边界**：① **音标两套记法不许混**（响应带 `phonetic_scheme`，界面分两块）；
② **排名不是频次**（`bnc_rank`/`frq_rank` 截断在 50,000 / 47,062，文案必须带 `#`）；
③ **23 条原始串音标不清洗**（`'英 [bəˈruːk] 美 [...]'`，清洗规则要覆盖「斜杠是真内容」，越洗越错）；
④ **1,260 个 dangling 指针保留入库并报数**（`abacuse` 这类古语条目），不静默丢。

#### ✅ 第 3 步「当代词频」— 已完成（V11.39）

| 文件 | 改动 |
|---|---|
| `web_service/zipf.py`（新，**262 行**） | 只读查询层。**故意不叫 `wordfreq.py`** —— PyPI 上有同名包就是数据源，`import wordfreq` 拿到哪个取决于 `sys.path`。单查 / 批量 / 覆盖率共用 `_batch_rows`（分块 900，SQLite 999 变量上限）；查不到返回 `zipf: None` + `reason='not-found'`，**绝不给 0** |
| `data_processing/build_wordfreq.py`（新，**269 行**） | 建库，**默认干跑**、`--apply` 才写；先 `.tmp` 再 `os.replace`。过滤顺序就是判据：**`iter_wordlist` 当白名单 + `^[a-z]+$` 过滤 → 再 `zipf_frequency` 取值** |
| `web_service/word_family.py`（改） | `_rank_key` 加 `zipf` 当第一信号；`_has_freq_table()`（**不许用 `bool(freq)`**）；下发 `signals`（四档 `ranking` + `ranking_text`）、members 加 `zipf` / `zipf_band` / `zipf_band_label` |
| `web_service/web_api.py`（改） | `--wordfreq-db`（`off` 可退回 Brown 口径）；`API_VERSION` → **V11.39**（第八次） |
| `frontend/vue_latest/js/family-module.js`（270 → **330 行**） | 8 个新名字；**档位中文与排序说明都不写死**（接口下发）；`familyZipfBadge` 判空写 `!(m.zipf > 0)` 而不是 `=== null` |
| `tests/check_wordfreq.py`（新，**513 行**） | **140 条断言 / 6 节**（表结构 / 不变量 / **真英语事实** / 判据自检 / API 端到端 / 前端契约）。§1 有条**反向断言**：五个丢弃分类相加（59,679）必须 **>** 并集（32,157）—— 抓「写成互斥链」的错法 |
| `tests/_falsify_v1139.py`（新，**216 行**） | **12/12 全 HIT**（含 **1 项反向约束** + **4 项数据侧**），md5 逐字还原 |
| `tests/measure_zipf_ranking.py`（新，**125 行**） | 词族排序**改动前后对照**（同一批 400 词干 / 同一份生产代码，只切换 zipf 库） |

**数据事实**：`data/wordfreq.db` **9,637,888 B** / `word_zipf` **289,023** / `meta` 21 键。
入库率 **289,023 / 321,180 = 89.99%**；`zipf` min **1.01** / max **7.73** / distinct **562** / **恰为 0 的 0 条**。
分档 **1,061 / 6,019 / 21,258 / 61,318 / 199,367**。**`vocabulary.db` 与另四个小库一条没动。**

⚠️ **开工时量出两个会致命的形态**：
- **`zipf_frequency()` 会先分词再查**：`e-mail` 拿到 **4.61**、`well-known` 拿到 **5.3** ——
  那是 `mail` / `well`+`known` 的值，**这两个词都不在词表里**。所以「先过滤再取值」是唯一正确顺序。
- **`iter_wordlist('en')` 的 321,180 个 token 不是英语词表**：末尾混着 `ānanda` / `вопросы` / `السلام` / 🌧 / 👶🏻 / 🤞🏽。

⚠️ **如实记录三条边界**：① **`zipf = 0` 是「查不到」不是「罕见」**（词表最低 1.01），查不到给 `None`，
界面写「当代无」+「**不等于**它罕见」；② **对主库 141 万词形只覆盖 13.63%**（192,642 条），
所以它改善的是**词族内部的相对顺序**，不是「每个词都有词频」；③ **`zipf` 不是「难度」** ——
`zipf` 只有 562 个取值（`1.01` 上并列 3,507 个词），长尾并列靠 Brown 次数才分得开，
**库里故意不存 rank 列**（存了就是假精度）。**代价也如实记**：`crypt` 族第 1 名变成 **`cryptocurrency`**，这是按当代词频排序的**真实结论**。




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
| **V11.32** | **补导入 WordNet 的 11 个关系字段**（T10 第 1 项）。根因**不是"漏了 11 项"，是同一张字段清单手抄在五处、其中两份只有 6 项** → 改哪份都不会变红，**301,412 条关系静默消失**。修法：字段→类型→分类槽抽进唯一权威 `data_processing/wordnet_fields.py`，五个消费方全部 import（**import 失败要炸，不许退回旧表**）；新增 `backfill_wordnet_relations.py` 做**增量回填**（备份 → 单事务 → 按类型对账），**不重跑端到端管线**。另：`tests/measure_relation_gap.py` 去掉自带的字段清单 | 干跑 301,412 → **301,195 插入 + 217 合并 + 0 跳过**；真写 51.6 s 备份 + 215.1 s 单事务，**结果与计划逐项相等**；`relations` 4,639,059 → **4,940,254**、`relation_categories` 4,855,128 → **5,156,540**、类型 11 → **21**；**12 个旧类型行数一条没变**、无 category 行 0、主键重复 0。守卫 `check_wordnet_backfill.py` **17/17** + `check_wordnet_field_map.py` 5 节（含**反方向**：读源的 key 要求都在映射里）+ `_falsify_v1132.py` **9/9**（含 2 项反向约束）全部 md5 逐字还原。前端补齐 21 个类型名与颜色（顺带修掉 `etymology_relation` 153 万行、`morphophonology` 30.4 万行**一直没有名字**）。**`web_service/` 一行没动，`API_VERSION` 仍 V11.30**。⚠️ 挖出但**未修**：`/api/word/<w>/network` 的 `LIMIT` 无 `ORDER BY`（新类型系统性看不见）、`related` 与 `similar_to`/`also_see` 53,547 对重复 |
| **V11.33** | **反义分层**（T10 第 2 项）。**开工第一件事是量路线图自己的前提，结论是它写错了**：原断言「23,689 条反义里 13.0% 是加否定词缀 = 噪声」，样例 `abled → disabled` 其实是**完全正常的反义词** —— 把**构词方式**当成了**噪声标签**。改为落在数据侧的判据（「**带前缀那一侧**在不在 WordNet 词条库」）后，**真噪声只有 9.51%**。新增权威 `data_processing/antonym_taxonomy.py`（17 条前缀定表 + 结构非法判据 + `classify()` + 自测）与 `backfill_antonym_taxonomy.py`（只 UPDATE 分类槽，默认干跑）；23,689 条按 5 类**互斥**标签写进 `sub_category`（`inval` 535 / `coined` 1,717 / `derived` 4,037 / `gradable` 4,807 / `lexical` 12,593）。前端只加接线：`hidden` 标记 + `hiddenRelationCount` + 「另有 N 条无效条目已隐藏」，**库里一条不删**；顺手删掉一个会绕过全部筛选的短路 | 测量 `tests/measure_antonym_quality.py` 8 节（先量再改）；回填 **25,365 行**（56.3 s 备份 4,438,179,840 B + 16.2 s 单事务），`relations` **4,940,254 与分类槽 5,156,540 行数一条没变**、**非反义行签名前后同值**、无孤儿、**重算待更新 0 行（幂等）**、`pos` 丢失 0 条。守卫 `check_antonym_backfill.py` 9 组（真库 DDL 建内存库）+ `check_antonym_taxonomy.py` 5 节 12.2 s（含**重算逐行比对**与前端名单对账）+ `_falsify_v1133.py` **10/10**（含 **2 项反向约束**）全部 md5 逐字还原；无头回归新增**第 21 节**（21 节 exit 0）。**`web_service/` 一行没动，`API_VERSION` 仍 V11.30**。⚠️ **放弃「互补/等级/关系」三分**（有 POS 的只有 29.99%、两侧可分级的 28.98%、「互补 vs 关系」无任何数据源）。⚠️ 量出来但**清不掉**：义项级反义被拍平成词级（`buy → cheap`，434 个词挂 ≥6 个反义，`relations` 无义项 id）；另发现 **kaikki 侧其余 6 个语义关系的子类名还是英文 = 183,041 行**（故意不混进本版） |
| **V11.34** | **多义拆分 / 同形异义**（T10 第 3 项）。**开工第一件事又是量路线图自己的前提，又是两处不准**：① 没有 `definitions` 表（释义是 `words.definitions` 那一列，`[{"pos","text"}]`，2,525,917 个元素全只有这两个键）；② `words` 一行不是「一个词」，是「词 + 词性 + 词源组」**条目**（`bank` 13 行 / `set` 13 / `run` 9 / `draw` 7）。所以真缺陷不是「义项存得不够细」，而是**后端把条目拍平成一个列表、前端 `slice(0,5)`**：26,097 个词超 5 条，**12,732 个（48.79%）前 5 条全来自第一个条目**，恰好是 `draw`(211/7) / `run`(183/9) / `break`(182/8) / `cut`(155/9) / `take`(149/6) / `set`(147/13) 这些最高频的词。新增 `web_service/pos_norm.py`（词性唯一权威：11 条别名 + 29 个中文标签 + 29 个排序位）+ `query_word_metadata()` 的 `entries`（逐条目，`def_indices` 满足**归属分区**：`sum(len(def_indices)) == len(merged.definitions)` 且覆盖 `0..n-1`）；前端 `definitionGroups` / `visibleDefinitionGroups` / `hiddenDefinitionGroupsCount` / `visibleDefinitionIndices`，释义翻译从「写死前 5 条」改成「**按可见下标翻**」。**单组词不加组标题**（98% 的词视觉不变）；组标签是**词性 + 序号**（`名词①`）而不是词源 —— 只有 35.14% 的同源同词性组词源文本不同 | `tests/check_polysemy_split.py` **45 条断言 / 7 节** exit 0（归属分区独立复算 + 内建自测 / 词性归一 / 去重等价 / 真库现实 / 前端源码契约）；`tests/_falsify_v1134.py` **10/10**（含 **1 项反向约束**）全部 md5 逐字还原；无头回归新增**第 22 节**（22 节 exit 0，暴露 **364** 名 / **128** 项）；测量可复现 `tests/measure_polysemy_gap.py`（7 节，238 万行流式扫）；其余回归 6 项全绿（ctx 契约 / 翻译 14/14 / 词族 101/101 / 同步 16/16 / 编码 6/6 / 启动冒烟）。⚠️ **`API_VERSION` V11.30 → V11.34**（自 V11.30 起第一次递增；`web_service/` 真改动）；**数据库一条没动**。⚠️ 新记档：`sources` 字典仍是「每源一行」，挡住 144,884 行（6.09%），见路线图 §11.5 |
| **V11.35** | **语域 + 主题打标**（T10 第 4 项）。**开工第一件事又是量路线图的前提，又是两处不准**：「语域 14.7%」实为 **9.76%**（分子用标签出现次数、分母用条目数）；「15 种 / 220,099 次」实为 **14 种 / 190,878 次**（逐行子串计数，`formal` 命中 `informal`）。**路线图还漏了最关键的一点**：`words` 表**根本没有 tags 列**（`build_unified_db.py:161-166` 只取 `glosses`，`tags`/`topics` 整段丢弃）→ 不是「标签稀疏」，是「源里有、库里 0 条」。**第二个决定是粒度**：带语域的条目里 **19.93%（29,014 条）只有部分义项带标签**（`bank` 第 5 条「Money; profit.」是俚语、第 1 条不是）→ 只能建**义项级**表。新建权威 `web_service/register_taxonomy.py`（14 code / 6 组 / 80 个主题中文名，表外一律 `None`）+ 新表 `word_sense_tags` **1,068,425 行**（register 195,854 / topic 872,571，覆盖 317,369 个 words 行）+ `backfill_sense_tags.py`（默认干跑，逐行硬断言对齐，不符即整事务回滚）+ 后端 `definition_tags` / `tag_stats` + 前端 `sense-tag-module.js`（**隐藏的 topic 必须报数**、渲染失败要报警）。`primary_topic()` = **全表频次最低**的那个（依据「越具体挂的词越少」99,022 → 78,167 → 64,201 → 38,483 → 16,299）。态度标签（65,568 次）**故意不纳入语域**，归第 10 项 | `tests/check_sense_tags.py` **104 条断言 / 7 节** exit 0（含「部分义项带语域的行 29,012 > 10,000」这条量化信号 + 内建自测、API 按**释义文本**与库对账、缺表降级、前端源码契约）；`tests/_falsify_v1135.py` **10/10**（含 **1 项反向约束**）全部 md5 逐字还原；无头回归新增**第 23 节**（23 节 exit 0，暴露 **371** 名 / **135** 项）；ctx 契约 hub 149 → 150；其余回归 6 项全绿。写库：备份 4,463,333,376 B + 单事务，**`words`/`relations`/`relation_categories` 前后签名逐项一致**，7 项不变量全过，库 4.46 GB → 4.53 GB。⚠️ **`API_VERSION` V11.34 → V11.35**（连续第二次）；**数据库这次真的动了**。⚠️ 新记档四件：641 种 topic 入库不显示 / WordNet 836 个主题名实为 458 个词集 / 语域只覆盖 kaikki / `raw_tags` 未用（路线图 §12.8） |
| **V11.36** | **搭配网络**（T10 第 5 项）。**开工第一件事又是量前提，这次连「语料是纯文本」这个假设都不成立**：`brown.zip` 是**带词性标注**的 Brown，旧 `count_words()` 用 `[A-Za-z]+` 在整行原文硬切 → `np`/`tl` 被当成单词，而它们本来就全小写、靠「只留小写」挡不住；`word_freq` 频次第一是 **`nn`（169,970 次）**，`in` 被高估 6.7 倍（真值 21,337）。路线图三个数也不准（503 → **500** 个文件、118 万 → 真词 **998,360** token、69,944 → **46,695** 词型）。新建 `brown_corpus.py` 作**语料读取唯一实现**（标签归一 / 词形门槛 / 文件筛选 / 6 组自检），`word_freq` 重建（纯标签串 241 → 0，词族 101/101 仍全绿）；`build_collocations.py` 建**独立小库** `data/collocations.db`（**149,123 行 / 10,628 个 target**，窗口 ±4、`count≥2`、PMI≥1 当门槛、实词与介词分两组、次数当排序）；新接口 `/api/word/<w>/collocations` + 前端面板（隐藏必须报数、缺库降级 `db-missing`、防串台） | `tests/check_collocations.py` **130 条断言 / 6 节** exit 0（含内建自测、**独立复算 PMI**、真走 Flask 路由、前端源码契约）；`tests/_falsify_v1136.py` **15/15**（含 **1 项反向约束** + **2 项数据侧**：坏库塞标签串 / 改掉一行 pmi）全部 md5 逐字还原；无头回归新增**第 24 节**（24 节 exit 0，暴露 **387** 名 / **149** 项）；ctx 契约依赖点 42 → **44**、hub 150 → **155**；其余回归 6 项全绿。⚠️ **`API_VERSION` V11.35 → V11.36**；**主库 `vocabulary.db` 一条没动**，动了的是 `data/word_family.db` 的 `word_freq`（有备份）与新库 `collocations.db`。⚠️ 如实记录五件边界：97.1% 的主库词形永远没有搭配 / 654 个 target 无搭配 / 小语料 PMI 压不完 / 语料是 1961 年的 Brown / 其他脚本的语料切分没逐个排查（路线图 §13.6） |
| **V11.37** | **ECDICT 补充库**（外部数据源第 1 步 / T11）。**开工第一件事是量「这份数据到底是什么形状」，结果推翻了自己上一轮调研文档里的两个数**：① 屈折边 **196,391 → 81,177** —— `exchange` 里的 `0:`/`1:` 是**元数据不是边**（各 58,625 个），且 `1:` 是**单字母类型码的拼接串**（`pd`/`dp`/`s3`/`3s`/`s3d`/`ip` 共 **12,006 条复合码**），不按字符拆就与原形侧的 `d:`/`p:` 边对不上、多出 **11,416 条假边**；② 音标**不是纯 ASCII**，实测 **69.59% 含 IPA 专用字符**，正确说法是「英式混排记法（重音 `'`、长音 `:`）」，与主库的真 IPA **不是一套**。新建**独立小库** `data/ecdict.db`（**770,611 条目 / 81,177 屈折边 / 74,883,072 B**）+ 查询层 `ecdict.py`（映射表唯一出处，表外 code 返回 `None`）+ 接口 `/api/word/<w>/reference` + 前端「📚 词典补充」面板（音标与体系说明**分两块**、排名带 `#`、三种空状态分开、页脚报 `phonetic_raw`/`dangling`） | `tests/check_ecdict.py` **232 条断言 / 6 节** exit 0（表结构 / 全库不变量 / **外部英语事实当判据** / 判据自检 / 真走 Flask 路由 / 前端源码契约）；`tests/_falsify_v1137.py` **16/16**（含 **1 项反向约束** + **3 项数据侧**：坏库塞 `pd` 复合码与越界排名 / 删一条 dangling 边 / 改坏 `meta.phonetic_raw`）全部 md5 逐字还原；无头回归新增**第 25 节**（25 节 exit 0，暴露 **411** 名 / **149** 项）；ctx 契约依赖点 44 → **46**（8 个消费模块）、hub 155 → **160** 点 / 16 模块；其余回归 6 项全绿。⚠️ **`API_VERSION` V11.36 → V11.37**（连续第四次）；**`vocabulary.db` 与 `word_family.db` 一条没动**。⚠️ 如实记录四条边界：音标两套记法不许混 / 排名不是频次 / 23 条原始串音标不清洗 / 1,260 个 dangling 指针保留入库并报数 |
| **V11.38** | **极性 / 语义韵**（外部数据源第 2 步 / T10 第 6 项）。**开工第一件事是量覆盖率，结果推翻了自己上一轮写的调研文档**（连续第六次「文档数字不准」，这次错的是自己）：`EXTERNAL_DATA_SOURCES.md` 写的 **69.37% / 85.60% / 95.07%** 是「词典里有这个条目就算覆盖」的虚高口径，改成「有非零极性」是 36.62% / 54.01% / 80.49%，再加「≥25% 义项有极性」才是 **29.84% / 33.66% / 67.22%** —— 根因：SentiWordNet 里 **76.33% 的 synset 是纯客观的**（`Pos=Neg=0`），「查到了」≠「它告诉了你褒贬」。源形状先量清：117,659 条数据行 / 坏行 **1** 条（末尾 `\t\t\t\t#\t`，上一轮的脚本 `try/except ValueError` **静默吞了**）/ POS 只有 `n`·`a`·`v`·`r`（**没有 `s`**）/ term 206,941 → 单单词词形 **82,810**（多词 68,082 + 含数字 634，重叠 279）。三个聚合决定都是量出来的：**只用非零义项**（否则 `kill` 从 -0.238 稀释成 +0.000）、**按义项序号 1/N 加权**（等权会让 **1,136 个词形极性翻面**）、**`share ≥ 0.25` 当门槛**（`bank` 1/18 → `polarity=null`）。新建独立小库 `data/polarity.db`（**29,721 极性 + 53,089 客观词形**，两表互斥且并集 = 82,810，1,826,816 B）+ 查询层 `polarity.py`（单查/批量/聚合共用 `_batch_rows`）+ **不新开接口**（字段挂在 `/collocations` 上）+ 前端极性标记与「搭配倾向」块（**11 个新名字全走已有模块，不进 `app.js`**） | `tests/check_polarity.py` **170 条断言 / 6 节** exit 0（表结构 / 全库不变量 / **真英语事实当判据**（`good` vs `bad` 差 >1.0、`kill` 不许被稀释、`people` 与 `the` 的 reason 必须不同）/ 判据自检（塞四类坏行必被抓）/ 真走 Flask 路由 + **守卫自己查库自算** / 前端源码契约）；`tests/_falsify_v1138.py` **13/13**（含 **1 项反向约束** + **4 项数据侧**：`share_min` 改 0 / 塞四类坏行 / 同词进两表 / `kill` 极性改 0.004）全部 md5 逐字还原；无头回归新增**第 26 节**（26 节 exit 0，暴露 **422** 名 / **149** 项）；ctx 契约 **46 点 / 160 点 · 16 模块**不变；其余回归 6 项全绿。⚠️ **`API_VERSION` V11.37 → V11.38**（自 V11.19 起**第七次**递增 / 自 V11.34 起第五次）；**主库 `vocabulary.db` 与 `word_family.db` / `collocations.db` / `ecdict.db` 一条没动**。⚠️ 如实记录六条边界：语义韵 ≠ 词自身褒贬（`bad` ≈ +0.027，头号搭档 `good`×12）/ 仅 29.84% 搭配词可判极性 / 不含 PMI 加权 / 多词表达 43.57% 不入库只报数 / 闭类词永远 `not-found` / 词自身极性仍归第 10 项（路线图 §14.5） |
| **V11.39** | **当代词频**（外部数据源第 3 步 / T10 第 8 项）。**开工第一件事是量「过去到底有多少成员有词频信号」，结论把这一项的定位改了**：抽 400 个词族 / **32,813 个候选成员**，Brown（1961）命中 **931 = 2.84%**、wordfreq **7,204 = 21.95%** —— 不是「词频不够准」，而是**过去 97% 的成员根本没有信号**，实际在按「义项数」排。又量出两个会致命的形态：① `iter_wordlist('en')` 的 **321,180 个 token 不是英语词表**（混着 `ānanda` / `вопросы` / 🌧），纯 `[a-z]+` 只有 **289,023 = 89.99%**；② **`zipf_frequency()` 会先分词** —— `e-mail` 得 4.61（那是 `mail` 的）、`well-known` 得 5.3，**两个词都不在词表里**。`zipf = 0` **是「查不到」不是「罕见」**（词表最低 1.01、全库 0 条 0）。新建独立小库 `data/wordfreq.db`（**289,023 词形 / 9,637,888 B**）+ 查询层 `zipf.py`（**故意不叫 `wordfreq.py`**）；`word_family` 排序改 `Zipf → Brown → 义项数 → 共享词干 → 词长 → 词形`，**只做字典序、绝不相加**；`zipf` **没有落进 `word_family.db`**（第二份存储）。**`API_VERSION` V11.38 → V11.39**（第八次）；**主库 `vocabulary.db` 与另四个小库一条没动** | `tests/check_wordfreq.py` **140 条断言 / 6 节** exit 0（表结构 / 全库不变量 / **真英语事实**（`the`=7.73 全库第一、`internet`·`smartphone` 必须在库而 1961 年不可能有）/ 判据自检（5 类坏行全抓 + 干净库 0 误报）/ 真走 Flask 路由 + **守卫自己查库自算** / 前端源码契约（**不许写死档位中文**、必须有「不等于」「只用来排序」「不相加」））；`tests/_falsify_v1139.py` **12/12**（含 **1 项反向约束** + **4 项数据侧**：塞 `zipf=0` / 混进 `Abacus`+`e-mail` / 改 `meta.kept` / 改档位）全部 md5 逐字还原；`tests/measure_zipf_ranking.py` 复现**改动前后：top1 变 109/400 = 27.25%、top5 变 235/400 = 58.75%**；无头回归新增**第 27 节**（27 节 exit 0，暴露 **431** 名 / **149** 项）；ctx 契约 **46 点 / 160 点 · 16 模块**不变；其余回归 6 项全绿 |
| **V11.40** | **词网义项**（外部数据源第 4 步 / T11）。修的是**主库结构上补不了**的缺口：`relations` 里没有义项 id → 反义只能挂词级（`buy` 的对手被错挂成 `cheap`）。接 OEWN 2025 → 独立小库 `data/oewn.db`（41,451,520 B / 107,519 synset / 185,129 义项 / 7,988 义项级反义 / 48,707 例句 / 14,699 领域 / 27 条 meta）+ 查询层 `oewn.py` + 接口 `/wordnet`、`/wordnet/status` + `wordnet-module.js`（187 行 / 19 名）+ 无头第 28 节。**四个形态先量出来**：lemma 下划线（不归一化 57.84% vs 97.30%）、914 个括号后缀、sense_key 四种转义、`data.*` 按固定列切会让 107,519 个 synset 词性变数字。**offset 不是 ID**（对齐只中 0.005%）→ 只下发 `sense_key` | `check_oewn.py` **185/185**；`_falsify_v1140.py` **12/12**（含 1 项反向约束 + 4 项数据侧）；无头 **28 节 / 454 名 / 149 接口**；ctx 契约 **47 点 / 166 点 · 17 模块**；`API_VERSION` V11.39 → V11.40（第九次） |
| **V11.41** | **美式读音**（外部数据源第 6 步 = §3.6 / T11）。**不是「补几个缺的音标」，是加一个方言维度**：主库音标只 6.99%、ECDICT 是英式、两份只重合 23.13%（谁也不是谁的超集），真缺口 39,609 个词形、可并排 37,488 个。接 CMUdict → 独立小库 `data/cmudict.db`（5,197,824 B / 135,166 行 / 126,052 词形 / 9,114 变体 / 22 条 meta）+ 查询层 `us_pron.py`（**故意不叫 `cmudict.py`**，避开 PyPI 同名包）+ 接口 `/pron-us`、`/pron-us/status` + `uspron-module.js`（151 行 / 14 名）+ 无头第 29 节。**四个形态先量出来**：行内 `#` 注释 22 行（不剥音素表 69→84 而坏行还是 0）、`word(2)` 是同一词的另一种读音、1,518 个双主重音（照源两个 `ˈ`）、**归一化结论与 OEWN 相反**（连字符→空格反而少命中 206 个 → 不做）。转写按**最大音节首**（`/ˈdɪkʃəˌnɛɹi/`、`singer` `/ˈsɪŋɚ/`），接口**一个 ARPAbet token 都不出** | `check_cmudict.py` **171/171**；`_falsify_v1141.py` **12/12**（含 1 项反向约束 + 4 项数据侧）；无头 **29 节 / 472 名 / 149 接口**；ctx 契约 **48 点 / 171 点 · 18 模块**；`measure_cmudict_coverage.py` 四层覆盖可复现；`API_VERSION` V11.40 → V11.41（第十次） |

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

### 2026-10-17 08:2x · WorkBuddy · **词汇关系扩展：调研落成 `docs/RELATION_ROADMAP.md`（T10，未开工）**

- 用户令「先把这份方案落成，落实成 RELATION_ROADMAP 再继续吧，我们再一项一项来」→
  **只做调研落档 + 新增只读测量脚本，不写业务代码，版本号不动**（仍 V11.31）。
- **先量再写**（铁律 18：写进文档的每个数字都要有能重跑的命令）：把上一轮那批一次性临时探针
  **固化成常驻脚本** `tests/measure_relation_gap.py`（只读，8 节，约 3~5 分钟）——
  主库关系分布 / WordNet 源全量扫描 / **解析导入脚本自己的字段表**（铁律 12）/ kaikki 抽样 +
  全文件标签普查 / Brown 语料 / 反义纯度 / 多义度 / 字段填充率，末尾还有**与主库逐行对账**。
  `docs/RELATION_ROADMAP.md` 只引脚本名，不手抄数字。
- **最大的发现**：`data/sources/wordnet/wordnet.jsonl`（155,287 行）里 **11 个关系字段、
  约 30 万条关系**在主库**一条都没有**，而 `convert_wordnet_to_jsonl.py` 的 docstring 列了全部
  **17 个**字段、**提取层一个没漏** → 丢点在导入层：`integrate_wordnet.py:27` 与
  `build_unified_index_v2.py:487` 的 `field_mapping` **都只有 6 项**。
  **铁证**：`build_unified_index_v2.py:181-182` 早已写好 `meronym`/`holonym` 的分类行 ——
  设计时想做、实现时漏了。
- **纠正了两处我自己的口头误判**（都由实测推翻）：
  - 语域标签**不是我说的「几乎白拿」**：`senses[].tags` 那 73.8% **绝大部分是语法标签**
    （全文件精确值：`plural` 51.96% / `form-of` 35.90%），真语域标签合计仅 **220,099 行**，
    情感色彩合计仅 **27,215 行**（`pejorative` 0.03%）。
  - **`words.pronunciation` 5.88% 不是导入缺口**：逐行对账 **源 139,949 行 vs 库 139,948 行 = 1:1**。
- **⚠️ 本轮最有价值的沉淀（两个同方向偏置）**：我为「kaikki 发音覆盖率」先后报过 **86.3%** 与
  **35.2%**，真值是 **9.37%**。前者是**读文件头切片**（字母偏置，kaikki 按词序排），
  后者是**按字节 seek 等距**（长度偏置，长记录更易被命中）。**两个偏差方向相同 → 不会互相报警。**
  正解是**按行序等距**（每 373 行取 1）。教训已写进脚本函数注释与文档 §8.1。
- **验收（本轮无业务改动，仍跑全套以防万一）**：无头 **20 节** exit 0（352 名 / 128 接口 / 无孤儿）；
  `check_ctx_contract` exit 0；translate **14/14**；word_family **101/101**；vocab_sync **16/16**；
  console **6/6**；smoke **通过**；新脚本 `py_compile` 通过。
- **顺带订正** README §1.6 里一处过时数字（词族回归写着 79 项，实测 **101 项**，与 §10 表自相矛盾）。
- **不改的东西**：`APP_VERSION` / `API_VERSION` / 四份版本相关文档**全部不动**（无代码改动）；
  `data/` 下任何库**零写入**（脚本全程只读）。
- **下一步**：用户说「一项一项来」→ **等用户点名 T10 里从哪一项开工**（建议顺序见文档 §7）。

---

### 2026-10-17 08:5x–09:4x · WorkBuddy · **V11.32 补导入 WordNet 的 11 个关系字段（T10 第 1 项）**

- 用户令「从第一项开始吧，就是从导入 11 个字段」→ 按 `docs/RELATION_ROADMAP.md` 第 1 项开工。
- **开工前先量清根因，结论比卡上记的更严重**：这**不是**「漏了 11 项」，而是**同一张字段清单
  被手抄在五处**（`convert_wordnet_to_jsonl.py` 的清单 / `integrate_wordnet.py` 的 `field_mapping` /
  `build_unified_index_v2.py` 的 `field_mapping` 与 `classify_relation` 的 `relation_map` /
  `measure_relation_gap.py` 自带的 `WORDNET_REL_FIELDS`），其中**两份只有 6 项** →
  **改哪一份都不会变红**，301,412 条关系静默消失、**没有任何一步报错**。这是铁律 1 在数据管线里的形态。
- **修法（不是把两份补到 17 项）**：抽成唯一权威 `data_processing/wordnet_fields.py`
  （`RELATION_FIELDS` 16 / `FIELD_TO_RELATION_TYPE` 17 / `NEW_FIELDS` 11 / `RELATION_CATEGORIES` 18 /
  `classify()`），五个消费方全部 import，**import 失败必须炸**（退回旧表 = 又一次静默降级）。
- **为什么增量回填而不是重跑管线**：全量管线 1.66 GB 中间产物 + 4.26 GB 主库，README §5.3 自认
  **端到端从没复跑过**。在 4 GB 库上重跑 = 拿已验证的 464 万行去赌一条没跑过的管线。
  `backfill_wordnet_relations.py` 只写新增的 9 个类型，并逐字段对齐全量管线会产出的形状
  （`sources` 顺序 `["kaikki","wordnet"]`、同键合并而非覆盖、合并时**再插一条** category 行 ——
  库里已有 216,069 个 relation 带 2 条以上 category 行，这是既有形态，不是我发明的）。
- **先小库、后真库**：`tests/check_wordnet_backfill.py` 用**真库 DDL** 建临时库，
  塞 kaikki 的 `meronym` + 5 条合成记录（覆盖 11 个字段 + 一个 `related_words` 对照），
  **17/17 通过**（合并保 id / `sources==["kaikki","wordnet"]` / refs 追加 pos / category 行内容 /
  新行来源 / 全局不变量 / 幂等）—— 证明逻辑对了才敢碰 4.26 GB。
- **实测**：干跑 301,412 条 → 计划 **301,195 插入 + 217 合并 + 0 跳过**；真写
  **51.6 s 备份 + 215.1 s 单事务**（4m27s 中途看起来"卡住"，`vocabulary.db-journal` 在长，
  是单事务写 30 万行的正常形态），结果与计划逐项相等：
  `relations` 4,639,059 → **4,940,254**、`relation_categories` 4,855,128 → **5,156,540**、
  类型 11 → **21**、**12 个旧类型行数一个没变**、无 category 行 0、主键重复 0。
- **⚠️ 挖出一个既存缺陷（没修，已记路线图 §9.4）**：`/api/word/<w>/network` 的 `LIMIT` **没有
  `ORDER BY`** → SQLite 按 rowid 取，新回填的行 rowid 在末尾，**系统性落在截断线外**。
  实测 6 个词：`tree` 只返回 `{derivation: 60}`（库里明明有 holonym 3 / meronym 13）、
  `rain` 只有 `{derivation: 60}`。**同一批数据在 `/api/word/<w>/relations` 里完整可见** ——
  `tree` 的 holonym 3（forest / wood / woods）、meronym 13（trunk / limb / bole），
  分类名渲染成「整体词（包含整体）」「部分词（组成部分）」，说明数据与分类都通，
  卡的只是 network 那条按 rowid 截断的路径。**没在这一版随手修**：它要的是
  「按什么优先保留边」的策略决定，随便指一个排序会把另外 10 个类型的可见性重新洗牌。
- **⚠️ 如实记录的已知脏（没处理，路线图 §9.5）**：`related` 是兼容字段（= `similar_to` ∪ `also_see`），
  回填后与两个新类型在 **53,547 个 `(word, target)` 对**上重复（全在 wordnet 侧）。
  **故意保留** —— 删它要动 145,132 行既有数据，与本次「旧数据一条没变」的承诺直接冲突。
- **前端**：`relationTypeName()` / `NODE_COLORS` / `EDGE_COLORS` 各补 15 key（**只增不改** ——
  `etymology_relation` / `meronym` 与前端的 `etymology` / `part` **不是一回事**，后者是前端自造的）。
  顺带发现库里 `etymology_relation`（153 万行）与 `morphophonology`（30.4 万行）**前端一直没有名字**，
  现已覆盖全部 21 个类型。判据不是人眼看：守卫 §5 **从源码解析这三张表**，再与
  `SELECT DISTINCT relation_type` 对账。
- **⚠️ 方法论沉淀（本次最值钱的一条）**：这种病的本质是**映射表自己缺字段**，所以任何
  「A 表 == B 表」的检查都会**双双通过**（两份都缺同样的 11 项）。`measure_relation_gap.py`
  原来的方向是「映射 → 库」，看不见「源里有、映射里没有」。守卫 §3 因此加了**反方向**：
  读 `wordnet.jsonl` 的 key（行等距抽 1,000 条），要求每个都在映射里。
  **两个方向都查上，才叫闭环。** 另给 §4/§5 判据各配一条**反向约束**（把判据放水必须变红）——
  「只证明该红的会红不够，还要证明不该红的不会红」。
- **坑（自己踩的）**：守卫最初用 `'synonyms'\s*:\s*'synonym'` 当"本地抄本"判据，
  结果**误报** `build_unified_index_v2.py` 里 kaikki 侧的 `semantic_fields`（那是合法的另一套字段）→
  收窄成 wordnet 专有形（`field_mapping = {` / `RELATION_FIELDS = [` / `'holonyms': 'holonym'`）。
  **判据要贴着被测对象的形态写，不能图省事用最短的子串。**
- **验收**：全套回归 7 项全绿（无头 **20 节** exit 0 / 352 名 / 128 接口 / 无孤儿、ctx 契约 exit 0、
  翻译 **14/14**、词族 **101/101**、同步 **16/16**、编码 **6/6**、启动冒烟通过）+
  **29 JS `node --check`** + **59 py `ast`**；`check_wordnet_backfill` **17/17**；
  `check_wordnet_field_map` 5 节全过；`_falsify_v1132` **9/9 全 HIT 且 md5 逐字还原**。
- **版本**：`APP_VERSION` → **V11.32**；**`API_VERSION` 仍 V11.30**（`web_service/` 一行没动，
  `git status` 可证 —— 后端这几个查询都是泛型 `SELECT`，新类型自动流过）。
- **提交状态**：**本地 commit，等用户确认后再 push**（本项目规矩）。

---

### 2026-10-17 09:5x–10:5x · WorkBuddy · **V11.33 反义分层**（T10 第 2 项；同一条消息里先推 V11.32）

**用户原话**：「推上去，继续下一项。」

**第一步：推送 V11.32**（上一轮刻意压着等确认的那笔）——
`git push origin feature/morphology-databases` 回显 `6a24d0e..a3cb00c`，
随后 `git fetch` + `git rev-list --left-right --count origin/feature/morphology-databases...HEAD`
= **`0 0`**。**push 回显成功 ≠ 远端真收到，必须复核。**

**第二步：开工前先量路线图自己的前提。**

它写着「23,689 条反义里 13.0% 是给原词加否定词缀 = 噪声」，样例 `abled → disabled`。
**`abled/disabled` 是完全正常的反义词。** 严格判据确实命中 **3,174 条 = 13.40%**（数字能对上），
但按「带前缀那一侧在不在 WordNet 词条库」拆开：两侧都是词条 4,001 / 带前缀侧不在 967 /
两侧都不在 760 / **基形不在但前缀侧在 61（全是真反义）**。
→ **真噪声只有 9.51%**（结构非法 535 = 2.26% + 生造形 1,717 = 7.25%）。

- **核心教训：构词方式 ≠ 噪声标签。** 按「带否定前缀」一刀切，会清掉
  `happy/unhappy`、`possible/impossible`、`regular/irregular` —— 恰好是学生最需要的那批。
- **判据必须落在数据侧。** 分开 `unhappy`（留）与 `nonabhorrent`（标）的是「**带前缀那一侧**在不在词条库」。
  ⚠️ **kaikki 当不了判据**：136 万 headword、连 `nonabhorrent` 都收，5,789 个前缀形只漏 80 个。
- **判据的方向本身就是设计。** 第一版看**基形**（"基形不是词条就算噪声"），一量就废：
  它把 `finity/infinity`、`abled/disabled`、`scathed/unscathed`（61 条，全真）判成噪声 ——
  这些基形是**逆构形/黏着形**。改成看**带前缀那一侧**才对。
- **黑名单靠"词像不像"必然误伤。** 第一版加了 `'negative'` 想抓否定注记，误伤真术语
  `north pole → negative pole`。最后只留「结构上不可能是词形」三条（含标点 / 含模板记号 / 多词且非词条）。

**放弃「互补 / 等级 / 关系」三分**（路线图原本的核心设计）：有 POS 的只有 **29.99%**、
两侧可分级的 **28.98%**、「互补 vs 关系」**没有任何数据源**（WordNet 的 antonym 指针不分类型）。
硬做 = 把猜测写成事实（铁律 2 / 15）。

**落的五类**（互斥、有优先级）：`inval` 535 → `coined` 1,717 → `derived` 4,037 →
`gradable` 4,807 → `lexical` 12,593（合计 23,689，100%）。

**为什么写 `sub_category` 而不是 `detail_category`**：先读消费链 ——
`query_relations_by_source()` 四级分组，而前端 `relationsByCategory` 只用 category→sub_category 建树，
`detail_category` 只进 tooltip。**写进 detail = 用户看不见。**

**回填**（只 UPDATE 分类槽，改动前后快照）：**25,365 行全改**，
**56.3 s 备份 4,438,179,840 B + 16.2 s 单事务**。
`relations` 4,940,254 / `relation_categories` 5,156,540 **行数一条没变**；
**非反义分类行签名 `fe73e67a964ddb99` 前后同值**（行数 + Σid + Σ三列长度 ——
516 万行逐行 hash 太贵，短签名够用）；无孤儿关系；**重算待更新 0 行（幂等自证）**；
`pos` 丢失 **0** 条（`extra` 是**合并**写入，不是覆盖）。
顺带把 kaikki 侧的 `antonym`/`antonyms` 归一成中文。

**前端**（`app.js` 已 2,000 行，只加接线）：`isHiddenRelationSub` + `hidden` 标记 →
`filteredRelationItems` 里 `if (it.hidden) continue;` → `hiddenRelationCount` →
标题旁「另有 N 条无效条目已隐藏」。
⚠️ **顺手删掉一个潜伏短路**：`if (!srcSel.length && !slotSel.length && !tagSel.length) return items;`
—— 它**绕过下面所有过滤**，不删的话新加的 `hidden` 过滤在无筛选条件时会被静默跳过。
**能标就不删**：库里一条不删，只有 535 条结构非法的在界面上不展示，且**隐藏条数必须显示**。

**踩到的两个工程坑**：
- **OOM 两次**：① `LIKE '%比较级%'` 扫 516 万行分类表（全表子查询）；
  ② 把 136 万 kaikki headword 读进 Python `set`。**两次都把整个进程组杀掉**，
  连父 shell 的 `echo` 都没执行。改为**精确值 + `IN` + `idx_words_word_source` 分块（400/批）**。
- **`relations` 表没有 `extra` 列** —— `extra` 在 `relation_categories` 上。查错表浪费了一轮。

**反向约束逼出一个设计改动**：§3/§5 原本是**内联循环**，压根没有可放水的判据 ——
于是抽成 `_mismatches(rows, verdict)` / `_frontend_mismatch(js_list, db_invalid, sub_invalid)`
并各配一个**自测**（注入一行错数据必须被抓到）。**能被改成假绿的断言，才谈得上被验证过。**

**验收**：`check_antonym_backfill.py` 9 组 / `check_antonym_taxonomy.py` 5 节 12.2 s /
`_falsify_v1133.py` **10/10 全 HIT 且 md5 逐字还原** / 无头回归 **21 节** exit 0 /
`node --check` 全过。

**如实记录、故意不修（三件，都已进路线图 §10.4 / §10.5 与本文 T10 卡）**：
① **义项级反义被拍平成词级**（`buy → cheap` / `free → literal`，434 个词挂 ≥6 个反义）——
`relations` 里没有义项 id 可引用，清不掉；
② **生造形 1,717 条默认仍展示**（`unbiblical` 这类确实是词）—— 只单列一格；
③ **kaikki 侧其余 6 个语义关系的子类名还是英文 = 183,041 行**
（`related` 92,805 / `synonym` 41,816 / `hyponym` 34,735 / `coordinate` 5,433 / `meronym` 4,719 /
`hypernym` 3,533）—— 混进本次提交会让「只有反义行变了」这个结论变浑，**单独一项十分钟的活**。

- **版本**：`APP_VERSION` → **V11.33**；**`API_VERSION` 仍 V11.30**（`web_service/` 一行没动）。
- **提交状态**：**本地 commit，等用户确认后再 push**（本项目规矩）。

---


### 2026-10-17 10:5x–11:4x · WorkBuddy · **V11.34 多义拆分 / 同形异义**（T10 第 3 项；同一条消息里先推 V11.33）

**用户原话**：「好的，我们推到仓库里面进行下一项吧。」

**第一步：推送 V11.33**（上一轮刻意压着等确认的那笔）——
`git push origin feature/morphology-databases` 回显 `a3cb00c..f6bbf49`，
随后 `git fetch` + `git rev-list --left-right --count origin/feature/morphology-databases...HEAD` = **`0 0`**。
**push 回显成功 ≠ 远端真收到，必须复核。**

**第二步：开工前先量路线图自己的前提 —— 这是连续第三次量出它写错了。**

第 3 项原文：「`definitions` 本就逐义项，只需在查询/展示层拆」。两处都不准：

1. **没有 `definitions` 表。** 释义是 `words.definitions` 这一列，JSON 数组 `[{"pos","text"}]`，
   全表 **2,525,917** 个元素都只有这两个键。所谓「拆」不是拆表，是拆列。
2. **`words` 一行不是「一个词」，是「词 + 词性 + 词源组」条目。** `bank` **13 行**、`set` **13**、
   `run` **9**、`draw` **7**。后端 `query_word_metadata()` 按行序把这些行**拍平成一个列表**，
   前端 `definitionsList.slice(0, 5)`。

→ **真缺陷不是「义项存得不够细」，是展示时把条目边界抹掉了。** 量出来的口径 bug：

| 指标 | 数值 |
|---|---:|
| 拍平后超过 5 条的词 | 26,097（1.85%） |
| 其中「前 5 条全来自第一个条目」 | **12,732（48.79%）** |
| 被前 5 条完全挡住的「条目×词」 | 85,571（3.59%） |

受害最大的**恰好是最高频的词**：`draw` 211 条 / 7 条目、`run` 183/9、`break` 182/8、
`cut` 155/9、`take` 149/6、`set` 147/13 —— 越常用越看不到别的词性。

**踩到的三个设计坑（都不是"写错了"，是"想当然了"）**：

- **归属必须全局唯一。** 第一版写成「只要不在**这一个**条目的列表里就加」，
  结果跨源重复的那句 `branch office` 被两个条目各认领一次 → `bank` 归属 **64** 而 `merged` 只有 **63**，
  **分区不成立**。改成跨所有行共享一个 `claimed` 集合后 `分区正确=True`（bank / set / happy / buy / run / draw / point 全过）。
- **判等键必须比较全部键。** 只比 `pos+text` 会把「只差 `tags`」的两个义项合并掉。
  Python 的 `dict ==` 是**内容相等且与键序无关**，所以直接用 `json.dumps(d, sort_keys=True)`。
- **统计口径的单位选错，数字会大 24 倍。** §5 第一版按「词性」分组，报出 **712,214 个同形组**；
  按「**同源 + 同词性**」才是 **29,801** —— 那 702,556 个只是「同一个词被 5 个源各收了一遍」，
  不是同形异义。而 29,801 里**词源文本能区分开的只有 10,472（35.14%）**
  → 所以组标题只能写**词性 + 序号**（`名词①`），写词源要么一多半是空的、要么是用户看不懂的重构形式。

**词性归一**：`pos_list` 里实测 **31 种**字符串，`adjective`（21,479 行）/`adverb`（4,481 行）
**只来自 wordnet**，其余源一律写 `adj`/`adv` —— 不归一会把同一个词性列两遍。
新增 `web_service/pos_norm.py` 作**唯一权威**（11 条别名 + 29 个中文标签 + 29 个排序位），
**前端不另写一份表**（铁律 12）；表里没有的原样透传，**绝不猜**（`zzz` → `xyz` 断言钉住）。

**改了什么（数据库一条没动 —— 这是纯代码版本，所以没有备份、没有事务、没有回滚点）**：
`pos_norm.py`（新）+ `web_api.py`（`entries` / `merged.pos_list` 归一 / `API_VERSION` → V11.34）+
`app.js`（`definitionGroups` / `visibleDefinitionGroups` / `hiddenDefinitionGroupsCount` /
`visibleDefinitionIndices`，释义翻译从「写死前 5 条」改成「**按可见下标翻**」）+
`index.html`（按组分块，**单组词不加组标题** —— 98% 的词视觉不变）+ `style.css`。

**验收**：`check_polysemy_split.py` **45 条断言 / 7 节** exit 0；
`_falsify_v1134.py` **10/10 全 HIT 且 md5 逐字还原**（**含 1 项反向约束**：把守卫自己的分区判据放水成返回空，
§2 内建自测必须抓住它 —— 「能被改成假绿的断言，才谈得上被验证过」）；
无头回归新增**第 22 节**（**22 节** exit 0、暴露 **364** 名 / **128** 项）；
其余回归 6 项全绿 + `node --check` 17 个 JS 文件全过 + `pos_norm.py` 自检 exit 0。

**两次假绿检验的"没打到"也值得记**（不是失败，是暴露夹具不够）：
- A（删 `adjective` 别名）第一次 **MISS**，因为夹具 `bank` 只有 `noun` → 补一个 `posmix` 词
  （`adj` + `adjective` + `adverb`）后才红。
- C（归属不全局认领）第一次 **MISS**，因为 `branch office` 其实没重复 → 让 wordnet 那行**真的**再收一次才红。
- E 的**退出码已经红了**，但期望串写的是旧 §3 的文案 → 按实际断言串改正。

**如实记录、故意不修（四件，前三件进路线图 §10.4 / §11.5，第四件在 §11.5 新记）**：
① **`sources` 字典仍是「每源一行」的旧形状**（`result['sources'][source] = metadata` 是赋值不是追加），
挡住 **144,884 行（6.09%）**。前端只读 `merged` 所以还没造成可见错误；改形状 = API 破坏性变更，单独一项；
② **义项级反义仍被拍平成词级**（`buy → cheap`）—— `entries` 是**行级**视图，`relations` 里没有义项 id，
两者解决的不是同一个问题，**这条解决不了**；
③ **专名（`name`）义组只排到最后、不过滤**：`happy` 的 `name` 组 10 条「A male given name」。
过滤 = 替用户决定「什么义项不值得看」，不该由代码单方面做；
④ **组标签不用词源**（35.14% 可分，其余连数据都没有）—— 这不是 bug，是**没有信息可用**。

- **版本**：`APP_VERSION` → **V11.34**；**`API_VERSION` V11.30 → V11.34**（自 V11.30 起第一次递增，`web_service/` 真改动）。
- **提交状态**：**本地 commit，等用户确认后再 push**（本项目规矩）。

### 2026-10-17 16:xx–17:xx · WorkBuddy · **V11.37 ECDICT 补充库（外部数据源第 1 步 / T11）**

用户令：**「行，先把提交上去，提交推送完了之后呢，就按你建议的顺序进行吧。一项一项来」**。
先推送（三重核对：`push` 回显 `a051946..9876990` → `git fetch` + `--left-right --count` = **`0 0`** →
`git rev-parse` 两端同哈希 → `git ls-remote` 直连同哈希），再按 `docs/EXTERNAL_DATA_SOURCES.md` §5
的顺序做**第 1 步 ECDICT**。

**这次的开场不是发现别人的数错了，是发现自己上一轮写的数错了**（连续第五次，且是**隔了一轮**才发现）：

| 上一版调研写的 | 实测 | 为什么会错 |
|---|---|---|
| `exchange` 能解出 **196,391 条边** | **81,177**（去重后） | `0:原形` / `1:类型` **各有 58,625 个**，它们是**元数据不是边**；两侧边还互相重复 **97.12%** |
| `1:` 是「一种类型」 | **单字母类型码的拼接串**（13 种取值，**12,006 条是复合码**：`pd`/`dp`/`s3`/`3s`/`s3d`/`ip`） | 探针按「值长度」分过桶却没打印，于是把 `pd` 当成「不存在的类型」跳过 → 与原形侧 `d:`/`p:` 边对不上，**多出 11,416 条假边** |
| 音标是「纯 ASCII 记法」 | **69.59% 含 IPA 专用字符**（`ə`/`ʊ`/`ɑ`/`ɡ`），只有 28.28% 全 ASCII | 只看了一眼 `twi:n` 就下了全称结论；被守卫的 `char(712)` 统计推翻 |

**第 10 类屈折编码 `f` = 不规则复数**（全表只有 **5 条**：`DJs` / `courts-martial` / `frescos` /
`Sundays` / `yen`）—— 第一版调研表只列了 9 类，漏了它；加进表后去重边稳定在 81,177，
按类型 `s` 34,399 / `i` 12,992 / `p` 12,003 / `d` 11,537 / `3` 8,834 / `r` 850 / `t` 557 / `f` 5。

**做成什么**：独立小库 `data/ecdict.db`（**74,883,072 B**），`entries` + `inflections` + `meta` 三张表，
`CHECK` 之外不建多余索引（只给 `inflections.form` 建了一个反向查词形的索引）。
查询层 `web_service/ecdict.py` 是**映射表唯一出处**（8 种屈折类型 / 8 种考试标签 / 音标体系说明串），
**表外 code 一律返回 `None` 不猜**；新接口 `GET /api/word/<w>/reference`；`--ecdict-db off` 可整体关掉。
前端新增第 **19** 个模块 `ecdict-module.js`（189 行）+「📚 词典补充」面板。

**四条边界（都如实显示，不粉饰）**：
① **音标两套记法不许混** —— 响应带 `phonetic_scheme` 说明串，界面分两块，**不许拼成一行 IPA**；
② **排名不是频次** —— `bnc_rank`/`frq_rank` 截断在 50,000 / 47,062，只许经 `ecdictRankText()` 渲染成 `#3,332`；
③ **23 条原始串音标不清洗** —— `'英 [bəˈruːk] 美 [...]'` 这类，清洗规则要覆盖「斜杠是真内容」
（`'ɑ:md /ˈsɜːvɪsis/'` 是词组两个读音），越洗越错，改标 `phonetic_raw`；
④ **1,260 个 dangling 指针保留入库并报数**（`abacuse` 这类古语条目），不静默丢。

**顺手清掉一处「第二份实现」**：`tests/measure_external_coverage.py` §5 原来自己另写了一份
「exchange → 边」的解析（正是 196,391 的来源）。现在它 `import build_ecdict` 复用
`edges_from_exchange()` + `dedupe_edges()`，两处口径由**同一条实现**产出（重跑确认打印 81,177）。

**验收**：`tests/check_ecdict.py` **232 条断言 / 6 节** exit 0（§3 用**外部英语事实**当判据：
`go → went/gone/going/goes`、`child → children`、`good → better/best`、`cut` 三形同形；
§4 内建自检：干净库不误报、塞 `pd` 必被抓）；`tests/_falsify_v1137.py` **16/16 全 HIT** 且
**md5 逐字还原**（含 **1 项反向约束**：把 `bad_kinds` 放水成 `return []`，§4 自检必须抓住；
**3 项数据侧**：坏库塞 `pd` 复合码 + 越界排名、删一条 dangling 边、改坏 `meta.phonetic_raw`）。
无头回归新增**第 25 节**（**25 节** exit 0、暴露 **411** 名 / **149** 项）；
`check_ctx_contract` 44 → **46** 点 / 8 个消费模块，hub 155 → **160** 点 / 16 模块；
其余回归 6 项全绿；`node --check` 20 个 JS 全过。

**三次「假绿检验打不中」也值得记**（都不是脚本坏了，是**我自己在伪造改坏**）：
- A（`f` 编码必须在表里）第一次 **MISS** —— 我只在 `INFLECTION_KINDS` 开头**插了一行注释**，
  `'f': '不规则复数',` 那行**还在表里**。**注释骗了自己**。
- E（音标体系说明必须非空）第一次 **MISS** —— 写成 `PHONETIC_SCHEME = '' or "…"`，
  **Python 里 `'' or X` 就是 `X`**，等于没改（**V11.35 踩过 `0 or X`，这是第二次**）。
- H（`meta.phonetic_raw` 必须能对上）第一次 **MISS** —— 改 `build_ecdict.py` 不会让守卫红，
  因为守卫读的是**已建好那个库**的 `meta` 表。改成**数据侧**（把坏库的 `meta` 改成 999）立刻红。

- **版本**：`APP_VERSION` → **V11.37**；**`API_VERSION` V11.36 → V11.37**（连续第四次）。
- **规模**：合计 **44,414 行**（V11.36 是 41,717；增量 +2,697，其中 `tests/` +1,571 含调研期 4 个测量脚本）。
- **提交状态**：**本地 commit，等用户确认后再 push**（本项目规矩）。

---

### 2026-10-17 18:xx–19:xx · WorkBuddy · **V11.38 已推送 + V11.39 当代词频（外部数据源第 3 步 / T10 第 8 项）**

**用户令**：「我是说把项目代码推到仓库后进行下一步」。**先把 V11.38 推上去再开工**：
`git push origin feature/morphology-databases` 回显 `b1d6886..6886da5` →
`git fetch` + `git rev-list --left-right --count` = **`0 0`** → `git rev-parse` 两端同哈希
`6886da53252a…` → `git ls-remote` 直连同哈希 ＝ **三重核对通过**。

**开工第一件事是量「过去到底有多少词族成员有词频信号」**，这一量把整项的定位改了：
抽 400 个词族 / **32,813 个候选成员**，Brown（1961）命中 **931 = 2.84%**、wordfreq **7,204 = 21.95%**。
也就是说**过去 97% 的成员根本没有词频信号**，第五级退化路径（义项数）实际上一直是主排序 ——
所以这一项的价值**不是「词频更准」，而是「终于有信号了」**。

**又量出两个会把假值写进库的形态**：
① `iter_wordlist('en')` 的 **321,180 个 token 不是英语词表**（末尾混着 `ānanda` / `вопросы` / `السلام` / 🌧 / 👶🏻），
纯 `^[a-z]+$` 只有 **289,023 = 89.99%**；
② **`zipf_frequency()` 会先分词再查** —— `e-mail` 拿到 **4.61**、`well-known` 拿到 **5.3**，
那是 `mail` / `well`+`known` 的值，**这两个词都不在词表里**。所以唯一正确顺序是
「**先用 `iter_wordlist` 当白名单 + `^[a-z]+$` 过滤，再取值**」。

**`zipf = 0` 不是「很罕见」，是「查不到」**：词表里最低 **1.01**、**全库 0 条 0**。
这是「用 0 冒充语义」的**第三次**（V11.35 `0 or X`、V11.38 `polarity=0`、V11.39 `zipf=0`）——
所以查询层查不到时返回 `zipf: None` + `reason='not-found'`，前端判空写 `!(m.zipf > 0)`（**不写 `=== null`**），
文案必须说「**不等于**它罕见」。

**做成什么**：独立小库 `data/wordfreq.db`（**9,637,888 B / 289,023 词形 / `meta` 21 键**，分档 1,061 / 6,019 / 21,258 / 61,318 / 199,367）
+ 查询层 `web_service/zipf.py`（**故意不叫 `wordfreq.py`** —— PyPI 上有同名包就是数据源，`import wordfreq` 拿到哪个取决于 `sys.path`）
+ 构建脚本 `data_processing/build_wordfreq.py`（默认干跑）+ 前端 `family-module.js` 270 → **330**（8 个新名字，**档位中文与排序说明全由接口下发**）。
排序改成 `Zipf → Brown 次数 → 义项数 → 共享词干数 → 词长 → 词形`，**只做字典序、绝不相加**
（对数值 vs 次数，量纲不同，加权求和是伪造精度）。**`zipf` 没有落进 `word_family.db`** ——
那会是同一份数据的第二份存储。降级分三档：缺 `wordfreq.db` → `corpus-freq`（回到 V11.18），缺词频表 → `senses-only`。

**一个量出来的实现缺陷**：`_make_signals()` 第一版用 `bool(freq)` 判「Brown 词频表在不在」，
而 `crypt` 族 **184 个候选在 Brown 里命中 0 个** → 同一份库在不同词族上给出不同的 `ranking`。
改成 `_has_freq_table()`（`SELECT 1 FROM word_freq LIMIT 1`）：**「这次没命中」≠「那张表不存在」**。

**改动前后对照（`tests/measure_zipf_ranking.py`，同一批 400 词干 / 同一份生产代码，只切换 zipf 库）**：
**top1 变了 109 / 400 = 27.25%**、**top5 变了 235 / 400 = 58.75%**。
`crypt`：`cryptozoic > cryptogenic` → **`cryptography > encrypt > decrypt`**；
`speak`：`forspeak > underspeak` → **`speakeasy > newspeak > speaketh`**。
**但变化不等于改进** —— 判据只能是外部英语事实（守卫 §5 钉「`cryptography` 必须排在 `cryptozoic` 前」）。
**代价也如实记**：`crypt` 族第 1 名现在是 **`cryptocurrency`**（现代派生词顶上来，真实结论不是 bug）。

**验收**：`tests/check_wordfreq.py` **140 条断言 / 6 节** exit 0；`tests/_falsify_v1139.py` **12/12 全 HIT**
且 **md5 逐字还原**（含 **1 项反向约束**：把 `bad_rows` 放水成 `return []`；
**4 项数据侧**：塞 `zipf=0` / 混进 `Abacus`+`e-mail` / 改 `meta.kept` / 改 `abacus` 档位）；
无头回归新增**第 27 节**（**27 节** exit 0、暴露 **431** 名 / **149** 项）；
ctx 契约 **46 点 / 160 点 · 16 模块**不变；其余回归 6 项全绿；`node --check` 20 个 JS 全过。

**两次「假绿检验打不中」又是同一类，都不是脚本坏**：
- C（档位忽略阈值）第一次 **MISS** —— 我拿 `the`（zipf 7.73，**本来就是最高档**）当夹具，
  阈值全改成 0 它还是最高档，**检验等于空转**。换成 `abacus`（2.65 / `rare`）立刻红，
  还顺手发现守卫里**缺一条 `abacus → ok/rare` 的断言**。
- E（缺库必须报 `available:false`）第一次 **MISS** —— 改 `is_ready()` 恒真没用，
  `available` 走的是 `_open()` 的 `os.path.exists`。改 `_open()` 的 `'db-missing'` 才红。

- **版本**：`APP_VERSION` → **V11.39**；**`API_VERSION` V11.38 → V11.39**（自 V11.19 起**第八次** / 自 V11.34 起第六次）。
- **规模**：合计 **47,995 行**（V11.38 是 46,290；增量 **+1,705**：tests +854 / web_service +406 / data_processing +269 / js +64 / css +81 / html +31）。
- **数据库**：新建 `data/wordfreq.db`；**主库 `vocabulary.db` 与 `word_family.db` / `collocations.db` / `ecdict.db` / `polarity.db` 一条没动**。
- **提交状态**：**本地 commit，等用户确认后再 push**（本项目规矩）。
- **下一项等用户点名**：外部数据第 4 步 **OEWN 2025（义项级锚点）**，或路线图 **T10 第 7 项共现网络**。

---

### 2026-10-17 20:xx–21:xx · WorkBuddy · **V11.39 已推送 + V11.40 词网义项（外部数据源第 4 步 / T11）**

**用户令**：「推送到代码仓库，接下来进行下一步」。两件事：推 V11.39、然后按既定顺序做下一步
（`docs/EXTERNAL_DATA_SOURCES.md` §5 第 4 步 = **OEWN 2025**）。

**推送（三重核对通过）**：`git push origin feature/morphology-databases` 回显
`6886da5..45995a3`；`git fetch` + `git rev-list --left-right --count origin/...HEAD` = **`0 0`**；
两端 `git rev-parse` 同为 `45995a3de127e0b812f71cc5354fee9ca009bdf9`；`git ls-remote` 直连核对同哈希。

**这一版补的是「义项边界」，不是「多一份词义」**。主库 `relations` 里**没有义项 id**，
反义只能挂词级 → `buy` 的反义是 **`cheap`**（那是副词义项的对手），而正确答案是
「购买」义项 → **`sell`**、名词义项「划算的买卖」**一个反义都没有**。
V11.33 就把它记成「量得出来但清不掉」（`RELATION_ROADMAP.md` §10.4），**本步是那个旁路**：
不清洗主库，另开一份**源生就是义项级**的数据，界面**并列展示、明确不做对齐**。

**开工先量，量出四个会致命的形态**（每一个都能让功能「静默半死」）：
1. **多词 lemma 用下划线**：128,511 个里 **52,934 个**是 `physical_entity`；主库 141 万词形里
   **357,810 个含空格、0 个含下划线**。不归一化对主库命中 **57.84%**，归一化 **97.30%**，
   再滤掉 1,628 个怪字符 **98.01%**。差 40 个百分点，而界面只会说「没收录」。
2. **914 个 lemma 带括号后缀**（`outback(a)` / `used_to(p)` / `galore(ip)`）。
3. **`index.sense` 的 sense_key 有四种转义**（`-apos-` / `--` / `-sol-` / `-plus-`）：
   只做第一种有 **7,752 条**对不上（`20/20` 写成 `20-sol-20`），四种都做后 **0 条**对不上
   （成功 185,129、重复 0）。
4. **`data.*` 必须按空白分词**：按固定列切会跳过一个空格，把 `lex_filenum` 读成 4（真实 40）、
   `ss_type` 读成 `'0'` → **107,519 个 synset 的词性全变成数字**。**这条是守卫先报错才发现的。**

**还有两个「看着像 ID 其实不是」**：
- **义项序号的分组键是 `lex_id` 不是 `head`** —— `heavy` 作形容词卫星时 sense_no 从 5 排到 **27**；
  `cosy` 有 **3 个 `sense_no=1`**（名词 + 卫星 `comfortable` + 卫星 `close`），靠 `(ss_type, head)` 才分得开。
  而且**只有 n/v/r 连续**（形容词 459 组、卫星 1,873 组跳号），守卫只钉 n/v/r，其余报数。
- **offset 不是 ID**：它是 WNDB 的**字节偏移**，按它跟 SentiWordNet 对齐只中 **0.005%**，
  按「词 + 义项序号」中 **80.48%**。所以对外**只下发 `sense_key`**，`off` 一个字都不出接口。

**交付**：`data_processing/build_oewn.py`（652 行，默认干跑）+ `data/oewn.db`
（**41,451,520 B** / 107,519 synset / 185,129 义项 / 127,311 词形 / 7,988 义项级反义 /
48,707 例句 / 14,699 领域 / 27 条 meta）+ `web_service/oewn.py`（337 行）+ 接口
`/api/word/<w>/wordnet`、`/api/wordnet/status` + `--oewn-db` + `wordnet-module.js`（187 行 / 19 名）
+ 「🕸 词网义项」块 + CSS 10 个类 + `tests/check_oewn.py`（673 行 / **185 断言**）+
`tests/_falsify_v1140.py`（236 行 / **12 项**）+ 无头**第 28 节**（+134 行）。

**假绿检验 12 项第一轮是 9 HIT / 3 MISS，三项的根因各不相同（都值得记）**：
- **A（反义拍平成词级）完全没红（退出码 0）**：我原来只删 SQL 里的 `AND word = ?`，
  可 `buy` 的名词 synset 里**本来就没有别的词挂反义行** → 删了等于没删。
  改成真的**拍平**（只按 `word = ?` 查，再挂到每个义项上）立刻红。
  **教训：改坏要改到「被测的那条判据」上，不是改到「看起来相关的代码」上。**
- **E（模板删掉「不做对齐」）退出码也是 0**：`不做对齐` 这四个字在 `index.html` 第 840 行的
  **HTML 注释**里也有一份，守卫写的是 `'不做对齐' in h` → 删界面那句照样绿。
  顺带发现更隐蔽的一层：`check()` 的失败文案**本身含这个词**，于是「命中预期断言」也是真的。
  **修法不是换期望串，是换判据落点** —— 两个守卫都改成钉整句 `按词性并列、<b>不做对齐</b>`。
- **I（lemma 没归一化）红是红了，但没命中期望串**：我抄了 `check_wordfreq.py` 的措辞
  `违反不变量`，本守卫里根本没这个串（实际报的是「`synset_word.word` 里不许有下划线」）。
  **教训：期望串必须是「这个文件里真实存在的那条消息」，抄隔壁文件的措辞会假绿。**

**验收**：`check_oewn` **185/185**；无头 **28 节 exit 0 / 454 名（+23）/ 149 接口 / V11.40**；
`_falsify_v1140` **12/12 全 HIT 且 md5 逐字还原**；ctx 契约按规矩 `--freeze` 重建
（**47 点 / 8 模块**，hub **166 点 / 17 模块**），复查通过；其余回归全绿
（词族 101 / wordfreq 140 / translate 14 / vocab_sync 16 / console 6 / 启动冒烟）。

- **版本**：`APP_VERSION` → **V11.40**；**`API_VERSION` V11.39 → V11.40**（自 V11.19 起**第九次** / 自 V11.34 起第七次）。
- **规模**：合计 **50,444 行**（V11.39 是 47,995；增量 **+2,449**：tests +909 / data_processing +652 / web_service +381 / js +208 / css +197 / html +102）。
- **数据库**：新建 `data/oewn.db`；**主库与另六个小库一条没动**（与它们没有任何 JOIN）。
- **提交状态**：**本地 commit，等用户确认后再 push**（本项目规矩）。
- **下一项等用户点名**：外部数据第 5 步 **Tatoeba（中文例句）**，或路线图 **T10 第 7 项共现网络**。

### 2026-10-17 21:xx–22:xx · WorkBuddy · **V11.40 已推送 + V11.41 美式读音（外部数据源第 6 步 = §3.6）**

**用户令**（一次讲清四件事）：「把它推到库里头……第五步我们就不做了，因为它参差质量参差不齐……
双语的话我们有例句啊，可以用网络联网网页或者说我们的模型去翻译……第七步也不用……
第七步我们觉得有没有把它整个资料库全下下来，看看它是什么情况什么格式，我们再决定用不用……
接下来把第六步 3.6 加美式音标兜底这东西加进去吧，推了把代码推到仓库以后做直接做 3.6，
做完 3.6 步之后我们再考虑一下 3.7，3.5 不做了。」

→ 拆成五条：① 推 V11.40；② **第 5 步 Tatoeba 不做**（质量参差，双语改走联网/模型翻译）；
③ **第 7 步 OANC/MASC 暂不做但也不是否决** —— 先全量下载看格式再定；
④ 推完直接做 **§3.6 CMUdict 美式音标**；⑤ 做完 3.6 再议 **§3.7**；**§3.5 不做**。

**推送（三重核对通过）**：`git push origin feature/morphology-databases` 回显 `45995a3..b518a8b`；
`git fetch` + `git rev-list --left-right --count` = **`0 0`**；两端同哈希
`b518a8bdc7715216e6818931c82bb73a4fbca69d`；`git ls-remote` 直连核对同哈希。

**这一版补的不是「没有音标」，是「没有美式」**。主库 `words.pronunciation` 只有
**98,797 词形 = 6.99%**；V11.37 那份 ECDICT 是**英式混排记法**。两份**只重合 23.13%**
（50,442 个）→ 谁也不是谁的超集。所以这不是「再下一份词典补全」，是**加一个方言维度**：
真缺口（主库没 + ECDICT 没 + CMUdict 有）**39,609** 个词形，可英式/美式并排 **37,488** 个。

**开工先量，量出四个会静默半死的形态**：
1. **行内有 `#` 注释 22 行**（`dictionary … # foreign french`）。不剥就把 `french`/`danish`
   当音素 —— 音素表 **69 → 84**，而 `parse_line()` **不抛异常、坏行数还是 0**。
   剥掉后正好 **69 = 15 元音 × 3 重音 + 24 辅音**。
2. **`word(2)` 是同一个词的另一种读音，不是另一个词**：9,114 条（2: 8,447 / 3: 513 / 4: 154）。
   当成新词 → `read` 的过去式读音覆盖现在时；当成重复丢掉 → 用户以为只有一种读法。
3. **重音只有三级，且源里就有「两个主重音」**：1,518 条复合词（`ice-cream`）两个元音都标 `1`，
   转写就出两个 `ˈ` —— **不擅自降成 `ˌ`**（那是改源，不是转写）。另有 **8 条完全没有重音数字**
   （`fs/hm/hmm/hmmm/mm/sh/shh/ths`，成音节辅音）。
4. **归一化的结论与 OEWN 正好相反**：源已全小写、0 空格、连字符写法与主库一致。
   四个方案实测：原样 **6.77%** > 去结尾点 6.76% > 连字符→空格 **6.75%（少 206）** >
   再去撇号 6.75%。→ **这一项不做归一化**。**别把上一项的结论当通则。**

**转写的正确性靠外部英语事实钉**：`dictionary` 必须是 `/ˈdɪkʃəˌnɛɹi/`（不是 `/dˈɪkʃənˌɛri/`），
靠**最大音节首**（从元音往左取最长的合法音节首后缀）；`ŋ` **永不做音节首** → `singer` `/ˈsɪŋɚ/`；
`extra` 里 `stɹ` 整体当音节首；`strength` 源里带插入音 `k` → `/ˈstɹɛŋkθ/`（照源）。

**交付**：`data_processing/build_cmudict.py`（276 行，默认干跑）+ `data/cmudict.db`
（**5,197,824 B** / 135,166 行 / 126,052 词形 / 9,114 变体 / 22 条 meta）+ `web_service/us_pron.py`
（320 行）+ 接口 `/api/word/<w>/pron-us`、`/api/pron-us/status` + `--cmudict-db` +
`uspron-module.js`（151 行 / **14 名**）+ 「词典补充」里的**美式一行**（与英式并列、不合并）+
CSS 5 个类 + `tests/check_cmudict.py`（626 行 / **171 断言**）+ `tests/_falsify_v1141.py`
（222 行 / **12 项**）+ `tests/measure_cmudict_coverage.py`（121 行，四层覆盖 + 四种归一化方案）+
无头**第 29 节**（+125 行）。

**假绿检验 12 项第一轮就 12/12，但 H 项第一版是假的**：我原本改的是「`ipa_of` 未知音素那条例外」，
可替换进去的代码里 `check(True, …)` **仍在计数** → 整体不红、退出码 0。
根因是**改坏落在了不影响退出码的位置**。改成**放水 `strip_js_comments` 成 `return ''`**
（扫空串必然 0 泄漏）+ 期望串改 `'判据空转'`，并在守卫里补聚合断言，改完 12/12 全 HIT。

**验收**：`check_cmudict` **171/171**；无头 **29 节 exit 0 / 472 名（+18）/ 149 接口 / V11.41**；
`_falsify_v1141` **12/12 全 HIT 且 md5 逐字还原**；ctx 契约按规矩 `--freeze` 重建
（**48 点 / 8 模块**，hub **171 点 / 18 模块**）复查通过；其余回归全绿
（词网 185 / 词频 140 / 词族 101 / translate 14 / vocab_sync 16 / console 6 / 启动冒烟）。

- **版本**：`APP_VERSION` → **V11.41**；**`API_VERSION` V11.40 → V11.41**（自 V11.19 起**第十次** / 自 V11.34 起第八次）。
- **规模**：合计 **52,301 行**（V11.40 是 50,444；增量 **+1,857**：tests +969 / web_service +366 /
  data_processing +276 / js +172 / css +36 / html +38）。
  ⚠️ **上一版记的 52,420 是错数** —— 那是调研脚本 `_probe_cmudict.py`（119 行）还在工作树里时跑的，
  脚本删掉后没重跑。**规模数字只认「当前工作树上跑一遍」。**
- **数据库**：新建 `data/cmudict.db`；**主库与另七个小库一条没动**（与它们没有任何 JOIN）。
- **提交状态**：**本地 commit，等用户确认后再 push**（本项目规矩）。
- **下一项**：用户已定 **做完 3.6 再议 §3.7**；真要动 §3.7 之前**先去把 OANC/MASC 全量下载看格式**
  （判据见 `EXTERNAL_DATA_SOURCES.md` §3.7 的三个问题）。**第 5 步 Tatoeba 明确不做。**

### 2026-10-17 23:00–01:0x · WorkBuddy · **§3.7 调研（OANC / MASC）：只下载、量格式、不写产品代码**

**用户令**：「今天下一步的话呢，我们就不写代码，我们就把 3.7 的资料下载来看一下，调研到底什么个情况。」
→ 只做调研：下载两个包、量体量与格式、按现有搭配口径预演一遍覆盖率，**产品代码一行没改**。

**下到了什么（都按 sha256 与官方 `SHA256SUMS` 逐字核对）**：
`OANC-1.0.1-UTF8.zip` **334,161,342 B** / `MASC-3.0.0.zip` **36,358,521 B**。
⚠️ 下载链路本身是个坑：直连 GitHub release 单连接只有 **20–41 KB/s**（代理还 502），
8–16 并发到 150–190 KB/s 仍要半小时；最后走 `gh-proxy.com` 镜像 **4.2 MB/s** 两分钟下完，
**再用 sha256 兜底**（两个包都与官方值一致才敢用）。

**量出来的体量（自己数的，不抄官网）**：OANC **8,826 篇 / 17,002,222 token / 14,516,037 真词**
（标点 14.62%，44 种 PTB 标签，178,394 个句子跨度）；MASC **392 篇 / 592,434 token / 497,002 真词**。
两个包的文本**不重叠**（MASC 是 blog/email/twitter/ficlets 那 19 类，OANC 是 Slate/PLoS/biomed/Switchboard）。

**格式不是「读文本」，是「拼图层」**：
- OANC = `.txt` + `.anc`（XCES 头）+ 5 个 stand-off 层；`-hepple.xml` 里 token **只有 `from`/`to` + `base`/`msd`，
  没有 `string`** —— 词形得回 `.txt` 切，且**偏移是字符下标不是字节下标**（实测：含 2 个多字节字符的文件，
  按字节切 327 个 token 对不上，按字符切 131 个，后者全是正常的 lemma 差异）。
- MASC = `.txt` + `.hdr` + **GrAF** 层（`penn` 带 `string`）。**同一套标注、两种 XML 方言。**
- 句子层 OANC 里**书面是 `type="s"`、口语是 `type="u"`** —— 我第一版只匹配 `u`，
  「落在句子里」只有 **19.35%**（正好是口语占比），补上 `s` 才是 **97.46%**。
  **判据漏一个分支不会报错，只会让统计变成半截。**
- 词性是 **PTB**，而 `brown_corpus.py` 是 **Brown** → 需要 **18 条 PTB→Brown 映射**；
  且 `TARGET_POS`（不含专名/副词）≠ `CONTENT_POS`（含）—— 我第一版照 CONTENT 算，
  Brown 上得 13,363（真值 11,282），差的 2,081 全是专名与副词。
- PTB 把 `it's` 切成 `it`+`'s`、`ca`+`n't`：MASC 里 **1.49%** 的真词是这种 clitic，必须显式定规则。

**覆盖率（同一把尺子；先在 Brown 上复算校验：target 11,282 / 有搭配 10,628 / 行 149,123 / token 998,360，
四个数与真库逐项相等，才敢用同一套代码量 OANC）**：
- Brown 现状：target **11,282** / 有搭配 **10,628** / PMI≥1 **9,590**；
  前 1 万 **64.71%**、前 2 万 **40.21%**、前 5 万 **19.01%**。
- OANC 全量：target **40,997**（**93.00% 在主库有词条**）/ 有搭配 **40,743** / PMI≥1 **39,680**；
  前 1 万 **88.25%**（PMI≥1 88.10%）、前 2 万 **81.60%**（80.62%）、前 5 万 **52.20%**（50.77%）。
- **覆盖率这一关过了**：不是靠调门槛，是真的把常用词都见到了次数。
- 代价集中在**一次性的语料适配层**（XCES/GrAF + 偏移切片 + PTB 映射 + clitic 规则，估 200–300 行 + 守卫）
  和**整表重建搭配库**（14.5M 词，估 30 分钟）；「接不接」等用户点名。

**新发现的质量边界**：OANC 不均衡（journal + technical + telephone 占 **78%**）；
Switchboard 3,134,115 词里 `uh` **83,104** / `yeah` **45,925** / `um` **37,134** / `you know` **35,738** ——
**只接书面（option B）能少掉这批噪声**，这是选项表里 B 的主要理由。

**产出**：`docs/ANC_RESEARCH.md`（完整记录，含样例、增长曲线、未验清单）+ 三个调研脚本
`tests/measure_anc_corpus.py`（MASC）/ `tests/measure_oanc_zip.py`（直接读 zip 量 OANC）/
`tests/measure_oanc_colloc.py`（预演搭配构建）。**产品代码、数据库、前端一行没动**；
数据都在 `<临时目录>/anc37/`（临时目录），仓库里没有多出任何数据文件。

---

### 2026-10-18 11:2x–12:0x · WorkBuddy · **V11.44 修「图谱里点节点展开，永远只看得到派生词」**

**用户令**：「所以我们进行下一步吧」→ 先讨论「还有什么可做、是不是要收官」（用户 11:54）。
**这一轮先把候选盘清楚再动手，盘的结果直接决定了做什么**：

- **外部数据源 7 步已走完**（1–7 全完成，第 5 步 Tatoeba 用户决定不做；§3.8「看过但不建议」
  那批 = 清单终点）→ **没有第 8 步了**；
- **T10 十二项**里 1/2/3/4/5/6/8 已完成，而 **⑩ 情感极性已被 V11.38 的 `polarity.db` 覆盖**
  （82,810 词）、**⑪ 跨语言被 ECDICT 的中文释义部分覆盖** → 真正的空白只剩
  ⑦ 共现网络、⑨ 程度级阶，加上末尾那条遗留缺陷。

**动手前先量了两个候选**（`tests/measure_next_candidates.py`），**两个的第一版结论都被我自己推翻**：

- 【A】第一版抽「关系最多的 4000 个词」当样本 → 截断率 **100%**，而它们必然被截断，
  那个数字是抽样造出来的；换成 wordfreq zipf≥4 的常用词后是 **54%**。
- 【B】第一版用「`colloc_freq ≤ 5`」判二阶噪声 → 实测 **0%**，而表里每个 colloc 都过了门槛，
  判了个恒真；改用 API 自己的 `CONTENT_POS` 分组口径后是 **12.8% 虚词**。

**【A】还量出一个与路线图相反的事实**：路线图说「V11.32 补的新类型在视野里看不见」，
实测新类型可见率 2.11% ≈ 全局 1.80%（略高，根本没被截掉）—— 真正被挤掉的是 **`synonym`
（可见率 0.8%）/ `hyponym`（10.7%）** 这类**后导入的常用类型**。
所以**修的方向是「让各类型都露面」，不是「补新类型」**。

**用户选定**：先修 network 缺陷（四个选项里选了它）。

**改法与为什么**：1 跳邻居从 `SELECT * FROM relations WHERE word = ? LIMIT ?`（无 `ORDER BY`）
改成**轮转口径** `_NETWORK_SQL`（`ROW_NUMBER() OVER (PARTITION BY relation_type)` +
`ORDER BY rn, id`）。**刻意不共用 `query_full_network` 的 `type_priority`** —— 那份优先级
认为词源（3.0）最值钱，照搬则 `etymology` 仍排最前，**修了等于没修**；两者是不同判据
（全图按价值截断 / 1 跳要多样性），共用一份只会让其中一个变错。

**轮转带出的两个子问题都是量出来才发现的**：跨类型重复让去重吃掉约 5% 名额
（节点数 −5.1%，是退工）→ 多取一倍行 + 凑满 50 个就停（**+1.2%**）；
缺 tie-break 会让同两次查询顺序不同 → 补 `ORDER BY rn, id`。

**结果**：`synonym` 可见率 **0.8% → 37.6%**，每词可见类型数 **3.57 → 9.54 种**；
代价单次 0.39 → **1.14 ms**（最坏 `time` 1,994 行 **3.06 ms**）。

**守卫 `tests/check_network.py`（22 项）** 用**真实的 `query_network`**（不复制逻辑），
且内建自测与真库断言**共用同一条 SQL 与同一个函数** —— 各写一份的话改坏真库那条时
自测照样全绿。**假绿检验 6/6 全 HIT**，但反向约束第一版 MISS 了：marker 用了「轮转失效」，
而它同时是 §7 **标题**里的字 → 消息永远不消失，这条约束自己空转了。

**产出**：`web_service/web_api.py` +47 行（含大量注释：这一版的设计理由本身就是交付物）、
`tests/check_network.py` / `tests/_falsify_v1144.py` / `tests/measure_network_rotation.py` /
`tests/measure_next_candidates.py` 共 954 行。**前端零改动、九个库零改动**
（接口返回结构一行没变）。`API_VERSION` V11.43 → **V11.44**（第十三次）。

**⚠️ 讨论时发现的另一件事（未处理，记档）**：真实浏览器验收**最后一次是 V11.31**，
V11.32–V11.43 共 12 个版本只过了机验。而 V11.19 / V11.23 / V11.24 / V11.26 四个真 bug
**全是人眼抓到的**，机验一条都没抓到。

---

### 2026-10-18 13:0x–13:4x · WorkBuddy · **V11.45 共现网络（T10 第 7 项）**

- **先推送了 V11.44**（`88afe83..d7fef08`，三重核对 `0 0` + 两端同哈希 + `ls-remote`）。
- **做的不是名字上那个「二阶扩展」。** 形状有两种：A = 一阶搭配词之间的边，
  B = 二阶扩展（`W → c → c 的搭配词`）。量下来：
  - B 每词多出 47 个词，但 **90% 只被 1 个一阶词带出来**；按「几个一阶词把它带出来」
    投票（与 V11.42 给 OANC target 用的「每语料各投一票」同一条思路）也压不住 ——
    投完排出来照样是 `new / york / art / area / association`。**放弃，并把理由写进接口注释
    与前端说明**（不藏在心里）。
  - A 有信号：200 个常用词上无向边密度 **46.5%**、过 PMI 门槛 **37.0%**、
    **98.5%** 的词至少留 1 条边。样例经得起看：`orchestra` → `metropolitan–opera`(8.9) /
    `berlin–philharmonic`(8.7) / `chorus–conducted`(6.3)；`radio` → `stations–tv` / `bbc–tv`。
- **三条形态坑，都是量出来的（每条都会安静地错）**：
  ① 表是**定向的**，`(a,'L',b)` 与 `(b,'R',a)` 是同一批事件
     （实测 `chorus L opera 5` ↔ `opera R chorus 5`）→ 无向边次数 = 同一 `word` 两侧之和，
     **两边都加就翻倍**（我自己第一版就错了：`had–time` 算成 624，真值 312，PMI 只差 1 bit）；
  ② 表里有 **6,692 行自配对**（`had–had` / `time–time`）→ 建边必须排掉；
  ③ `word` 列全是 target 而 `colloc` 有 **28,078 个不是** → 一对词可能只有一侧有行。
- **边按 PMI 排，不按次数排**（与 V11.36 给搭配词定的口径**相反**，两条都是量出来的）：
  搭配词问「哪个最常用」→ 次数；边问「这两个有多抱团」→ 次数会被词频带跑
  （`beliefs` 按次数第一是 `many–people 529`，按 PMI 第一是 `attitudes–knowledge 5.9`）。
  客观对照（200 词 × 前 6 条）：端点平均 zipf **4.71（PMI） vs 5.10（次数）**，越低越具体；
  平均证据 148 次，不是只共现 2 次的噪声。门槛沿用同一个 `CONTENT_MIN_PMI`，**没造新阈值**。
- **`pmi()` 从 `build_collocations.py` 搬到 `brown_corpus.py`**：查询层不该 import
  `data_processing/`；不搬则「库里那列 PMI」与「边上算出的 PMI」是两个数（铁律 1）。
- **不新建库**：是同一张 `collocations` 表的**查询时派生视图**。取边用单条
  `IN (...) AND colloc IN (...)`，实测 **10.8 ms**（比逐词查全部的 41 ms 快 4 倍）。
- **两次自我推翻**：① 无向边次数 624 → 312（独立复算抓出来的）；
  ② 守卫第一版把**文档里的 `.db` 字样**、前端**从 `stats.min_pmi` 读**门槛都判成违规 ——
  那两条是判据判错了对象，先分清「禁止的到底是什么」再写匹配。
- **产出**：`web_service/cooccurrence.py`（212 行新）+ 接口 `/api/word/<w>/cooccurrence`
  + 前端「🕸 共现网络」一块（`collocation-module.js` +130 / `app.js` +19 / html +52 / css +86）
  + `tests/check_cooccurrence.py`（283 项）/ `_falsify_v1145.py`（6/6 全 HIT）
  / 两份测量脚本。**九个库一条没动。**
- **已知未修（本版只报数）**：① 搭配面板**本身**仍会把 `had` 显示成 `had` 的搭配词
  （同一批自配对行）；② 一阶节点里 8.8% 与前面某个节点同词族，但抽查 6 例有 5 例是
  **假阳性**（`holy`/`wolf`、`estimate`/`approach`）→ 折叠会删掉真区分，**不折叠**。

### 2026-10-18 · V11.46 真人验收：整站白屏 19 个版本（WorkBuddy）

- **起因**：用户说「推 v11.44 之后，下步做共线网络和人眼验证收」。做完共现网络（V11.45）后开真浏览器验收，
  **第一屏就是全白**。
- **根因**：`index.html:2047` 的 `:class="['cz-blank', { revealed: quizAnswered }"` **少一个 `]`**，
  `git log -S` 追溯到 **V11.27 `85385b3`** → 之后每个提交的该行都是坏的 = **19 个版本一直白屏**。
- **为什么整站**：in-DOM 模板是**整份**编译的；mount 时先把容器 `innerHTML` 存成模板再清空容器，
  编译失败就没有 render 函数 → 容器保持空 → 白页。改 1 个字符，是迄今影响面最大的一次修复。
- **为什么 19 个版本没人发现**（这张清单是这一版最值钱的东西）：
  `/` 一直 200；`curl \| diff` 与源文件**完全相同**（问题在浏览器怎么解析，不在文本）；
  后端探针全绿（`/cooccurrence` 照样 21 条边）；无头自查读**代码文本**、从不编译模板；
  控制台只有一条 `[Vue warn]`、`pageerror` 为空。**唯一痕迹 = `#app.innerHTML` 长度 0。**
- **怎么量的**（工具坑也记一笔）：`agent-browser open <url>` 在本机**一直挂着不返回**
  （导航其实成功了、标题都对），而别的子命令只有会话活着才连得上 → 必须写成**一次 `batch`**，
  用 stdin 喂 JSON 数组把 `open/wait/eval/console/errors/screenshot` 全串起来。
  定位坏表达式用的是 **`Vue.compile(tpl, {onError})` 拿 `loc.start.offset` → 切片**，
  比肉眼看 code frame 稳（第一次手算列号差点算错）。
- **第二处**：搭配面板把语料名写死成「Brown」，后端 `stats.corpus` 早已是 `brown.zip+OANC`
  → 与同一页词族徽章的「Brown + OANC」自相矛盾。新增 `collocCorpusLabel`（`stats.corpus || '搭配语料'`），
  模板三处统一改用它；顺带撤掉「约 97% 在百万词语料里没出现过」这个**已不可复现**的数字。
- **守卫**：`tests/check_template_expressions.py` **22 项**。取模板用**配平的 div 深度**
  （不许「到文件末尾」—— 尾部还有 ~550 行 `<script>`）；实测模板 162,656 字符 / `<div>` 438 对 /
  注释 124 条，与浏览器 `DOMParser` 的 **438 对 / 124 条逐项相同**。
- **假绿检验** `_falsify_v1146.py` **5/5 全 HIT**（A 删 `]`、B 写回 `Brown`、C 多一个 `)`；
  D/E 反向：放宽 §2、§5 的判据 → 那两条消息必须消失）。顺带把 `reverse_case` 提到
  `_falsify_v1126.reverse_checks()` 共用、`_INFLIGHT` 改成多文件字典，**V11.45 那套重跑仍 6/6**。
- **两套版本号第一次分开**：本版后端 0 改动 → `API_VERSION` 停在 **V11.45**，`APP_VERSION` **V11.46**。
  这是规则第一次产生效果，**不是漏改**。
- **回归**：无头 harness 30 节 exit 0（489 个名字 / 149 个接口）、ctx 契约通过、
  模板表达式 22/22、V11.45 假绿 6/6（重构后复跑）。真浏览器实测：`orchestra` →
  `#app.children` 2 / 99 个节点 / 363 字符、`compileIssues=0`、共现 21 条边（`metropolitan–opera` 8.91 ×30）、
  搭配 32 个 chip、语料名显示 `brown.zip+OANC 1160 万词符 · 窗口 ±4`。
- **已知未修（只报数）**：① `collocations.db` 的 `corpus_files` 仍是 500（只数 Brown，OANC 8,824 篇没算，
  改它要重建 meta）；② 词族那段「Brown + OANC 书面语料」仍是前端写死的说明
  （`/word-family/status` 不发音料名），当前为真但没有源头；③ 搭配面板仍把 `had` 显示成 `had` 的搭配词。

---

### 2026-10-18 · V11.47 体检后修两处：oewn 索引 + 关系列表报数（WorkBuddy）

- **起因**：用户问「数据库到 7 个了，检索层要不要优化？前端内容要不要增删？」——
  这种开放问题按规矩**先量再说**，于是先写了三支测量脚本。
- **量掉了两个优化**：① **连接池上限 4%**（一次查词开 12 个连接、摸 6 个库，
  但把 8 个库全 open 一遍只要 **3.5 ms**，端到端 **135 ms**）；② **SQL 不是瓶颈**
  （主路由 SQL 8 ms / Python 93 ms）。两项都没做 —— 做了是自我安慰。
- **真的浪费在传输**：`take` 主响应 **274 KB / 927 条关系**，`relations_flat`(87 KB) 与
  `relations_by_source`(140 KB) 是**同一批关系的两份形态同时下发**，页面每个类型只渲染 30 条
  → 可见 214 条（**24%**）。**只报数，本版没改**（要动前端派生与图谱取数，得单独立项）。
- **修的第一处**：`oewn.db` 的 `synset_domain` / `antonym` 被按 `(pos,off)` 的 OR 链查，
  索引却是 `(kind,label)` / `(word)` → **SCAN**（8.80 / 4.80 ms）。补 `(pos,off)` 后
  **0.29 / 0.29 ms**；**端到端只省 3–8 ms（5–15%）**，因为该路由 Python 占大头 —— 不夸大。
  落地：`build_oewn.py`（新建库就带）+ `add_oewn_indexes.py`（对已有库补，默认干跑）。
  写库协议：备份 → 单事务 → **两张表全量内容哈希前后一致**（14,699 / 7,988 行）→ 复验执行计划。
- **修的第二处**：关系列表在**三个视图**里都 `slice(0, 30)` 且不报数，侧栏却写「927 / 927 条」。
  ⚠️ **第一版只改了「按类型」那个视图**（先读到的就是它），另外两个照旧 ——
  是 `grep '\\.slice(0,'` 数出**三处**才发现的。现在上限只在 `relationLimitOf(key)` 一处定义、
  剩余条数由 `relationHiddenCount` 报出、`expandRelationType` 一键全量。
  真浏览器实测：4 个块各报「共 270 / 428 / 47 / … 条，已显示 30 条」，点「展开剩余 240 条」后
  `.relation-word` **223 → 463**（正好 +240）；换词 `resetRelationLimits()` 复位。
- **前端增删？用命中率回答**（三层各 60 词，种子 20261018）：常用词搭配 80% / 共现 78% /
  词族 97% / ECDICT 100%；生僻词搭配 **3%** / 共现 **2%** / 读音 20% / 词网 12%。
  **没有 0% 的面板 → 删面板没有数据支持**，问题在密度与计数口径。
- **两个探针坑（都差点报假数字）**：① 给 `sqlite3` 套代理时漏了 `__setattr__` 转发 →
  `cur.row_factory` 设到代理上、真游标不知道 → 行变 tuple → `/api/word/take` **500**，
  而脚本照样打出「23.9 ms」。已加「非 200 判 NG」。② 词族响应是 `{ok, data:{…}}` 包着的，
  与 `/api/word/*` 的裸对象**形状不同** → 按顶层取 `members` 让 180 个词全判「无内容」，
  命中率 0%，看着像「词族完全没用」；剥掉 `data` 后是 **97% / 98% / 98%**。
- **又一次工具坑**：`cp` 复制 `oewn.db` 到 `/tmp` 得到**同大小但没有表**的文件 → `CREATE INDEX`
  报 `no such table`。改用 Python `shutil.copy2` 正常。**复制 sqlite 库后必须查 `sqlite_master`**。
- **两套号重新对齐**：`API_VERSION` V11.45 → **V11.47**（第十五次；API 号跳过 V11.46，不是漏号），
  探针 `curl /api/wordnet/status | grep idx_dom_synset`。

---

### 2026-10-18 21:5x–22:3x · WorkBuddy · **V11.51 【词素切分】只认真词素：kaikki 的 58 万行屈折形式剔出去**

- **起因**：V11.50 已推送（`848ff17..d197e9c`，复核 `0 0`）后，用户令「推到仓库，
  进行下一步。一项一项做」→ 在四个候选里点了 **AI ② kaikki 的 morphemes 其实是屈折形式（25.0%）**。
- **先量（`tests/measure_kaikki_morph.py`，新脚本 573 行，全表逐条扫 1,307,715 条）**：
  · 判别式是量出来的：kaikki **988,643 条带 `type` 的是 0 条**（100% 只有 `form` + `tags`，
    tags 是 `plural` 412,246 / `alternative` 148,117 / `past` 127,987 / `participle` 122,901 …），
    etymology_db 198,391 条 / morpholex 120,681 条 **100% 带 `type`** →
    「带 `type` ∈ (root,prefix,suffix) 才算词素」三个源上零误伤零漏筛。
    **按条目筛而不是按来源名拉黑** —— 哪天 kaikki 补了 `type`，这条判别式仍然对。
  · 改之前 120 词抽样【词素切分】285 行内容里有 **81 行（28.4%）来自 kaikki**：
    `take → takes`、`three → free/t'ree/thre/threes`、`told → tolds`、`likely → likelys`。
  · **先回答该剔还是该留 → 剔**。ecdict 的 `inflections`（81,177 行，带中文标签）
    已在【补充数据】里给过同一份屈折（kaikki 156 个形式里 **36.5%** 重复）→
    另开【屈折形式】段就是同一概念的第二份（铁律 1）。剩下 63.5% 逐个按 tag 分类：
    **50.9% 是平凡形式**（词 + s/es/ed/ing），非平凡又没被覆盖的那批实测全是
    obsolete 异体拼写（`three → thre/þree/threy/thrie`）与 Wiktionary 误解析
    （`nearly → nearlier`、`three → free`）→ **没有一条有价值**。
- **改法**：`MORPHEME_TYPES` 常量 + 判别式**唯一实现点**在 `_render_morpheme_block` 里
  拦在渲染之前（不许调用方先过滤，那就是两份判据）。
- **报数落点改了地方**：逐词写「另排除 N 条」实测让 prompt **净变长**
  （+3,645 > 省下的 2,602）；改在**总纲第 9 条**一次性讲清口径 + 指引 AI 去
  【补充数据】找 ECDICT 变形 → 单次问答净 **+131 字符**（总纲 +152、词素段 −22）。
- **结果（120 词，seed 20261018，与 V11.50 同一批）**：假词素 81 行 **→ 0**；
  有内容的词 93 → **80**；13 个只有 kaikki 的词整段消失并由【数据边界】如实报缺失。
- **⚠️ 「改之前」是检出上一版跑出来的**：`git worktree add F:/etymology-rag-baseline d197e9c`
  + `importlib` 加载上一版 `ai_helper`，两个版本的同名函数各问一遍（铁律 26）。
- **⚠️ 顺手修了一个自己的口径错误**：总纲是每个 context 都打一份，把 120 份加总时
  会把「总纲 +152」误报成「+25,118」，看着像 prompt 暴涨 4.84%。
- **守卫**：`check_ai_context` **179 → 240 项**（新增 §7）。
  假绿检验 `_falsify_v1151.py` **8/8 HIT + 反向约束 HIT**（md5 逐字还原）。
- **⚠️ 假绿检验第一版 3 个 MISS，全是守卫自己的缺陷（不是代码缺陷）**：
  ① 守卫循环被测代码的 `MORPHEME_TYPES` → 清单缩水时循环也跟着变短 = **自证**
    → 改成循环守卫自己的 `EXPECTED_MORPHEME_TYPES` + 等值断言钉住清单本身；
  ② `check('ECDICT' in rule)` 是**空转** —— 总纲第 1 条里就有 ECDICT 四个字母，
    第 9 条删干净照样绿 → 改成先抠出第 9 条文本再判断；
  ③ 「跳过 morphemes 循环」的预期消息选错 —— 那些词还有
    `morpholex：词素数=1, PRS特征=…` 详情行顶着 → 补一条
    「连一条『X 词素：……』都没有」的断言。
- **两套号**：后端动了 → `API_VERSION` **V11.51**（第十八次）。代码 62,732 → **63,620**（+888）。
- **已知未修（本版没动）**：真词素里的平凡切分（morpholex 45.3% 单词素、
  其中 20.7% 就是词本身）、占位符 form **15,922 条**、
  内部标记 form `<id:…>` **12,162 条**、【词源】段没用上 `etymology_db` 的
  453,583 行 `etymology_relations` / 39,920 行 `pie_root`、引用上限 20 条没报数、
  `--xxx-db off` 对主接口不生效、`detect_question_type` 4 条死正则。

### 2026-10-18 20:5x–21:0x · WorkBuddy · **V11.50 AI 提示词里的「词素切分」不再挂空标题**

- **起因**：V11.49 已推送（`4427f32..848ff17`，复核 `0 0`）后，用户点名做 AI 已知未修的
  **①**：主库「词素切分（数据库形态学数据）：」**22.5% 是空标题**、
  被【数据边界】当成已提供。**一项一项来**（用户 2026-10-16 04:10 定的工作习惯）。
- **先量（`tests/measure_morpheme_block.py`，新脚本，全表 + 120 词抽样）**：
  · `words.etymology_detail` 这一列**全表 2,380,743 行 100.00% 非空**
    （哪怕是 `{"etymology_templates": [], …}`）；`morphemes` 列非空 **32.71%**；
  · 渲染器只认 `nmorph` / `prs_signature` / `segmentation`，**只来自 morpholex（68,617 行）**；
  · 于是旧判据 `bool(morphemes_by_source or etymology_detail_by_source)` **恒为真** ——
    实测标题 **120/120（100%）** 会打，其中 **27 个（22.5%）** 底下一行内容都没有，
    而这 120 个词**全部**被【数据边界】当成已提供（V11.49 时估的 45.8% 是低估）。
- **先回答「补内容还是删标题」—— 结论是删**：被忽略的 15 个键逐个**全表数了非空行数**
  （只看前 4 行会漏掉长尾）：
  · wordnet 的 `morphemes`：155,287 行有这个键，**值全是空列表** → 0 行有内容；
  · unimorph 的 `unimorph_schemas`：189,776 行，装的是**屈折 schema**（`N;PL`、`V;PST`）；
  · etymology_db 的 `etymology_relations` / `pie_root` / `language_chain`：453,583 /
    39,920 / 66,914 行，装的是**词源链**（属于【词源】段，不属于【词素切分】段）；
  · kaikki 的 `etymology_templates` / `head_templates`：490,948 / 1,484,960 行，
    未展开的 Wiktionary 模板。
  → **没有一个是词素内容**。补渲染等于把屈折变位表当词素喂给 AI（把 ② 那个坑再挖一遍）。
- **改法**：把顺序反过来 —— 旧代码「判容器 → 打标题 → 渲染」，改成
  「**先 `_render_morpheme_block()` 渲染成行 → 有内容才打标题**」；【数据边界】用
  **同一个** `bool(morph_lines)`；旧判据从源码里删干净；标题文本提出来当常量。
  渲染逻辑本身**一字未改**（`nmorph=0` 这类边角行为与旧代码完全一致）。
- **结果（同批 120 词，seed 20261018）**：空标题 **27 → 0**、谎报 **120 → 0**、
  反向（有内容却写成缺失）**0**；27 个词的【数据边界】**第一次**如实写上「词素切分」缺失。
  prompt 只省 **432 字符 / 518,753（0.08%）** —— 省字符是小事，不再骗 AI 才是。
- **守卫**：`tests/check_ai_context.py` **146 → 179 项**（新增 §6：纯函数喂「旧判据会误判成
  有数据」的假形状 + 真库空夹具 6 词 / 有内容夹具 4 词 + 源码里不许残留旧判据）。
  ⚠️ **正向夹具只挑 morpholex 有数据的词** —— kaikki 那批「词素」其实是屈折变位表，
  ② 修完就会消失，**夹具不许选「下一版就会失效」的样本**。
  `tests/_falsify_v1150.py` **7/7 全 HIT**（6 正向 + 1 反向），md5 逐字还原。
- **两套号**：后端动了 → `API_VERSION` V11.49 → **V11.50**（第十七次），`APP_VERSION` = **V11.50**。
- **本版踩的两个自己的坑**（都写进 AGENTS §6 坑表）：
  ① **测量脚本的 B-3 判据第一版把「没有边界行」也算成假报** —— 于是谎报数虚高到 100%
     （数值碰巧对，判据是错的），改成双向判据 + 反向检查（有内容却被写成缺失）才敢用；
  ② **只看每个源的前 4 行就下结论** —— wordnet 的 `morphemes` 前 4 行全是 `[]`，
     差点当成「wordnet 没有词素数据」；补了全表计数才站得住。
- **已知未修（下轮可挑）**：
  ① kaikki 的 `morphemes` 是**屈折形式**（25.0%）—— **下一轮就做它**，① 已为它铺好路
     （剔掉后会有词第一次变成「没内容」，那时「不许空标题」才真正承重）；
  ② 引用数据上限 **20 条**（`take` 有 927 条关系）没报数；
  ③ `--xxx-db off` 对**主接口本身**不生效（跳过 setter → `db_path()` 退回默认路径）；
  ④ `detect_question_type` 用子串匹配，而 4 条配置写成了正则 → 永远匹配不上；
  ⑤ **新卡片**：【词源】段只用了 `etymology_text` 一列，而 `etymology_db` 里
     `etymology_relations` **453,583 行**、`pie_root` **39,920 行**的词源链 AI 完全看不到。

---

### 2026-10-18 · V11.49 AI 深度分析终于拿到另外 6 个小库：不再只连主库（WorkBuddy）

- **起因**：用户问「AI 分析一个词汇的深度，有没有改进空间？」→ **先量再改**。
- **量出来的头号问题不在「分析得深不深」，而在「AI 根本没拿到数据」**：
  `ai_helper.py` **一个小库模块都不 import**；`AIHelper` 只收 `db_path`（主库）；
  `AIHelper` 实例上**没有任何小库路径字段**。7 个库里 AI 只连 1 个。
  **这不是崩溃，是静默缺失**：prompt 照常生成、回答照常返回，
  用户看到的「数据库中没有相关信息」和「AI 偷懒」长得一模一样。
- **数字（`tests/measure_ai_context.py`，120 词、seed 20261018、S1/S2/S3 三层）**：
  小库里有 **3,671 条**事实 AI 一条都看不到。命中率
  ecdict **74.2%** / wordfreq **70.0%** / cmudict **68.3%** / word_family **61.7%** /
  collocations **54.2%** / oewn **49.2%** / polarity **20.0%**。
- **改法**：`extra_db` 配置 + `_query_extra_sources()` + **纯函数** `_render_extra_sources()`
  （纯函数才能无 Ollama 直接断言）。prompt 新增【补充数据】段；
  **有上限就报数 / 没内容不打标题 / 缺哪些源写进【补充数据边界】**；
  情感沿用 `polarity.py` 五态口径（`bank`「有原始分但未达门槛」、`people`「不是中性是未标注」、
  正值带 `+` 写「偏褒义」）。
- **结果（跨层抽样 40 词）**：prompt **3,954 → 4,584 字符（+16%）**、**30/40** 的词
  第一次拿到补充数据；`--colloc-db off --polarity-db off` → 日志「已启用 5/7 | 关闭 colloc, polarity」。
- **守卫**：新增 `tests/check_ai_context.py` **146 项**（接线 / 报数 / 不许空标题 /
  纯函数自检含「上限放到 999 后报数必须消失」/ 字段名同源）；
  `tests/_falsify_v1149.py` **7/7 全 HIT**（6 正向 + 1 反向）。
- **两套号**：后端动了 → `API_VERSION` V11.47 → **V11.49**（第十六次；V11.48 只改前端，
  API 号**跳过 V11.48**，不是漏号），`APP_VERSION` = **V11.49**。
- **本版踩的两个自己的坑**（都写进 AGENTS §6 坑表）：
  ① **「命令行没传」≠「显式关闭」** —— 两者都写成 `None`，7 个源全被判成关闭，
     界面上毫无异常，**只有启动日志的「已启用 0/7」露了馅**；
  ② **「已启用 N/M」的分母要来自常量全集** —— 我遍历 `EXTRA_DB_FOR_AI`（平时空字典）
     去算个数，于是打印「已启用 0/7」，而实际接线是好的。
- **已知未修（下轮可挑）**：
  ① 主库「词素切分」**22.5% 是空标题**、**45.8% 被【数据边界】当成已提供**
     （判据 `bool(morphemes_by_source or etymology_detail_by_source)`，
     而 `etymology_detail` 列几乎永远是非空 JSON）；
  ② kaikki 的 `morphemes` 列其实是**屈折形式**（25.0%：`happy → Happys`、`take → takes`）；
  ③ 引用数据上限 **20 条**（`take` 有 927 条关系）没报数；
  ④ `--xxx-db off` 对**主接口本身**不生效（跳过 setter → `db_path()` 退回默认路径）；
  ⑤ `detect_question_type` 用子串匹配，而 4 条配置写成了正则 → 永远匹配不上。

---

### 2026-10-18 · V11.48 图谱不再「竖着长成一条」：星形图改椭圆环布局（WorkBuddy）

- **起因**：用户看完图谱说「它竖着的，横向面积占得挺少，全往竖向长」。**先量再改**。
- **现象（硬指标）**：面板 `#cy-graph` **761×411**（长宽比 **1.85**），`take` 的图内容
  **820×2056**（**0.40**）；`fit` 后 zoom **0.171**、字号 **≈2.9px**、
  **横向只用 15.8%**、纵向 83.7%。
- **三个猜测逐个量掉**（都写进代码注释，别再重做）：
  ① 起点/随机性 —— 全 `(0,0)` / 半径 300 圆环 / 横条 / 竖条五种起点都收敛到 **0.36–0.41**；
  `randomize:true` 前后 51 个节点**全动**、仍 **0.382**；**headless 合成星图（51 个 120px 节点、
  同一套参数）长宽比 0.998** → **引擎不背锅**。
  ② 间距 —— `idealEdgeLength` 150→90→70、`nodeRepulsion` 12000→5000→3000，
  zoom 只从 **0.171 → 0.180 → 0.180**，等于没动。
  ③ **节点太宽** —— 强制成 200 / 120 / 60 再跑同一套 cose：长宽比 **0.392 / 0.582 / 0.816**。
  最长的是习语 `give someone an inch and he'll take a yard` = **440px**（宽度公式 `len*10+20`）。
  **力导向解横向碰撞最省事的办法，就是把宽盒子往竖里堆。**
- **改法**：**只对星形图**生效（恰有一个 `type=center`，其余每个节点度数 1 且邻居就是它；
  展开过第二层 / 出现孤立点 → 照旧走 `cose`，那条路径一行没动）。中心词放原点，
  叶子按**容器长宽比**摆椭圆环；`k` 取「放得下的最大个数」（真实宽度 + 6px 间隙判重叠）；
  放不下的**不删、只 `display:none`**，顶栏报「另有 N 个关系词放不下、未画」；
  `graphStats.nodes/edges` 改成**只数画出来的**（否则数字和画面打架）；
  每次重排前**先复位 display**（`runLayout` 与 `runIncrementalLayout` 各一处）。
- **踩了一次的几何坑**：半径按**固定像素**内缩（`w/2 - 30`、`h/2 - 30`）会把
  `(w-2p)/(h-2p) = 701/351 = 2.00` 抬得比面板 **1.85** 还大 → **椭圆比面板更扁**，
  正好是要修的东西。改成按**比例**内缩（`ringInset = 0.08`）。
- **真浏览器**：`take` zoom **0.783**、字号 **13.3px**、横向占用 **72%**、**0 重叠**、17/51；
  `biology` zoom **0.839**、长宽比 **1.93**；双击叶子展开 → **63 节点 / 0 隐藏 / 深度 2**
  （自动回 cose 且旧节点全部复位）；再换词 → 环布局 14/51、zoom 0.822；控制台 0 错误。
- **守卫**：无头 harness 第 **31** 节（3 组几何算例 + 接线检查）。真实形状必须
  **k≥10 / 0 重叠 / zoom≥0.60 / 长宽比不跑偏**；窄节点小图必须 **8/8 全画**
  （「少画几个」不能变成默认行为）；窄容器必须**真的少画**（20 个 200px 只留 2 个）。
  **重叠是独立复算的** —— 只用返回坐标 + 相同宽度重判，不调用被测函数那套判据。
  `_falsify_v1148.py` **7/7 全 HIT**（6 正向 + 1 反向约束）。
- **又一个「验证脚本骗自己」的坑**：改 `n.data('label')` **不会**让 mapped `width` 重算
  （`cy.style().update()` 也没用）—— 截断后节点总宽仍 7320、最宽节点仍 370，
  于是第一版「截断标签没用」是**假阴性**，白绕一大圈。要验宽度必须 `style('width', …)` 盖掉再量。
- **两套号**：后端一行没动 → `API_VERSION` 停在 **V11.47**，`APP_VERSION` = **V11.48**。

### 2026-10-19 03:2x–04:3x · WorkBuddy · **V11.57【词素切分】真词根后面不许挂注解：`*pel- (fold)` → `*pel-`**

**起点**：V11.56 已推送（远端 `c204355`）。用户点名「把代码推到仓库继续，按照顺序来」
→ 顺位做 V11.56 列的「已知未修 ①」。

**量（先量后改）**
- 上一版记的靶子是「554 条」，那是**它那版的分母**。本版重跑 `measure_dirty_suffix_forms.py`：
  **618 条（0.21%）** / 分母 **299,772**（= 299,808 − 36，36 正是 V11.56 F3 剔掉的量，两边对得上）。
- ⚠️ **但 618 只是「含空白」那一桶，不是波及面。** 剥注解的函数挂在渲染循环里，对**所有 form** 都跑。
  另开一支 `measure_annotation_strip_scope.py` 全表扫：改 **514 条**（含空白 401 / **不含空白 113**）、
  剥完变空被剔 **1 条**（`(di-)`）。
- **零误伤要单独量**：内嵌括号（`(` 前不是空白）**470 种取值 / 1,217 行**，被本函数削掉 **0**。
  ⚠️ 这一列第一版**判据写错了**：把「含任意 `(`」都算成内嵌，于是本该剥的 ` (fold)` 也被算进去，
  量出 67 条「误伤」。正确判据是「`(` 前不是空白**且这组括号能配平**」。

**实现**（`web_service/ai_helper.py`）
- `MORPH_ANCHOR_RE`（连尾部 ` \d+` 一起吃）+ `_strip_morph_annotation`（三刀 + 停手条件）。
- 渲染循环改走 `stripped`；**剥注解排在释义判据之前**（顺序本身是设计）、剥完**再过一遍**占位符判据、
  归一也吃 `stripped`。
- 括号那刀只剥「独立成 token」的那一对 —— `*(s)ker-` 的 `(s)` 是 **s-mobile**，是词根拼写本身。
  照「剥所有括号」写会削掉 **54 条**真词根（`circle`/`crown`/`crest`/`corona`/`circus`/`corium`）。
  配不成对 → **整条原样返回**（`*pel- (fold` 不许硬截断）。

**效果**（定向样本 40 词，「改之前」检出 `c204355` 实跑）
- 段落字符 **2,778 → 2,372（−14.6%）**、**40/40 全变**、词素行左括号 **23 → 2**、整段消失 **0**。
- 有意留下：`plain` **141**（87 种噪声 token，只有词表治得了）、`pie` **71**（真 PIE，空白是本体）。
- ⚠️ 副作用（**只报不修**）：同词内重复成员 **689 → 747**（`-en#etymology 4` 与 `-en#etymology 2` 都剥成 `-en`）。

**验证**
- `check_ai_context` **575 → 641 项**（新增 §13，13 节），全绿。
- `_falsify_v1157.py` **8/8 + 反向 1/1 全 HIT**。踩了三个坑（都写进 AGENTS §6 坑表）：
  ① 「改坏」把赋值行删了 → `NameError`，守卫是**崩了**不是红了；
  ② 期望消息是 `% why` 拼出来的、grep 不到，且 B 与 E 会一起命中同一条 → §13.1 拆成三段各写字面量；
  ③ 反向 marker `s-mobile` 在守卫里出现 **5 次** → 消息永远不消失。
- ⚠️ 顺带修 **4 条字形断言**：V11.55/56 的 `check('…(cleaned)' in src)` 在本版改成 `(stripped)` 后假红
  —— 判据没变、字面串变了（铁律 51），改成 `inspect.getsource(_render_morpheme_block)`。
- 其余 17 套回归全绿；启动冒烟 `/api/stats` → `version: V11.57`、`/` → 200。
- 代码 **68,093 → 69,324（+1,231）**。`API_VERSION` = `APP_VERSION` = **V11.57**（后端第二十四次递增）。

**状态**：本地提交，**等用户点名再推**。

---

### 2026-10-19 02:0x–02:4x · WorkBuddy · **V11.56【词素切分】不许有逗号串 form：`-āx, -ācis` → `-āx/-ācis`**

- **接的是 V11.55 列的「已知未修 ①」**（用户「好，就按你的建议进行」：继续 AI 词素主线，先做逗号串）。
- ⚠️ **第一件事是重跑分布，不抄上一版的数**：V11.55 分桶时记的「逗号串 759」是**当时**的分母，
  它自己的判据落地后已经吃掉 **503 条**。本版分母 = 当前 HEAD 上**活着**的真词素 **299,808** 条，
  含逗号/分号 **303 条（0.10%）**，受影响词 **284 个**。测完反向审了 V11.55 一遍：
  被释义判据剔掉的 3,075 条里 596 条带逗号，抽 60 条逐条看**全是真释义**（零误伤）。
- ⚠️ **「逗号串」是三桶**：F1 **156**（成员全是词缀/PIE 写法）归一全留；
  F2 **111**（词缀 + 光秃英文词）剥掉那个成员；F3 **36**（一个词素写法都没有）整条剔。
- ⚠️ **方向是「归一」不是「拆成多条」**：段里 ` + ` 表示「由几个成分构成」，
  写成 `-āx + -ācis` 就是**谎报组合关系**（在 156 条 F1 上安全的只有 **0 条**）；
  用 `/`，并往总纲第 9 条补一句「`/` 是同一个词素的异体、不是两个成分相加」。
- ⚠️ **本版真 MISS 一条**：把两个形态判据**合并成一层**后，删 V11.55 的「不含 `*`」子句
  渲染毫无变化 → 假绿 B 项失去鉴别力。拆成 `_is_affix_shape`（`-` 头尾）/
  `_is_morpheme_shape`（`*` 或词缀）两层才恢复。**共用一层 ≠ 合并成一层。**
- ⚠️ **测量脚本与假绿驱动并发跑会量出假数**：`--only h` 与 `_falsify_v1155.py` 同时跑
  量出「41 个受影响词」（真值 **284**）——假绿那轮正把源码改成中间态。
- **全量回归**：17 个守卫套件（AI 上下文 **575/575**、共现 283、ECDICT 232、词频 153、
  oewn 194、cmudict 171、极性 170、搭配 142、模板表达式 22、网络 22 …）+ 无头 31 节 +
  翻译 14 / 词族 101 / vocab_sync 16 / console 6 + 启动冒烟，**全绿**。
  假绿 `_falsify_v1156` **8/8 + 反向 1/1**，`_falsify_v1155` 修好失效片段后仍 **8/8 + 反向**。
- **代码 66,985 → 68,093（+1,108）**。**本地未提交**，等用户点名再推。

---

### 2026-10-19 14:1x–14:2x · WorkBuddy · **V11.57 已推送 + 候选③「字符串化空值」证伪 + 两处过时标题订正**

**用户令**：「将项目推到仓库里头，我们顺便把过时的标题也改了，然后呢再继续做我们剩下的。」

**① 推送 V11.57**：用户点名 → `git push` 回显 `c204355..8b619de`；三重核对
`git rev-list --left-right --count origin/feature/morphology-databases...HEAD` = **`0 0`**、
两端 `git rev-parse` 同为 **`8b619ded7bc7adb2570ab5a06bdb801768c8f8e3`**、
`origin/main` 仍是 `7b0cc32 add LICENSE.`。**远端 = V11.57**。

**② 候选③「21 条字符串化空值」= 假币，不改代码**（新脚本 `tests/measure_stringified_nulls.py`，全量计数）：
- 不抄旧数。带 `type` 且 form 像空值的实为 **53 行 / 8 种取值**：`null` 15 / `false` 13 /
  `true` 9 / `empty` 8 / `nan` 3 / `nil` 2 / `none` 2 / `na` 1 ——
  **V11.55 是用眼睛扫的，少记了 `false`/`true`/`empty`/`nil` 共 32 行**。
- 逐个对词表 + 走真实渲染函数 `_render_morpheme_block`：**全部是 morpholex 切分出来的真词干**
  （`null + ify`、`annul = a + null`、`false + hood`、`ken + nan`、`america + na`）。
  真正进 prompt 的 **46 行**；余 7 条被 V11.52 平凡切分挡掉（`null → null`）。
- 不带 `type` 的（`N/A` 2 / `undefined` 2 / `NUL` 1，均 kaikki）**进不了渲染**，
  V11.51 的 type 判据已拦掉 → **不需要新规则，也不需要词表**。
- ⚠️ 脚本自己踩的两个坑，都写进了脚本注释：① 读 `m.get('source')` → 全表 319,072 条成
  `(no-source)`，**`source` 是 `words` 表的一列**，不在 morphemes 对象里；
  ② 判据「长得像空值」会把 `annul` / `falsify` / `truism` 这些**被测对象自身**圈进来。

**③ 订正两处过时标题**（之前多次记录「未缴 approval」的老账，本次用户点名后修）：
- **T10 标题**：原写「下一项候选 = 第 7 项共现网络」——那是 V11.39（2026-10-17）时刻的记述，
  **第 7 项已于 V11.45 完成**。改为「第 1～8 项全部完成；剩余候选 = 第 9 项程度级阶（可选）」，
  并把下面那段「等用户点名第 7 项（无人占用）」的**推进条件**一并改掉。
- **T11 标题**：原写「第 7 步调研已完成，接不接等点名」——**第 7 步 OANC/MASC 已于
  V11.42 落地 + V11.43 收尾**。改为「7 步全部走完」，并补上 V11.42 的三条取舍与三个 ANC 格式坑。
- 顺带把状态区「当前占用」行从 V11.41（外部数据第 6 步）更新到当前真实位置。
- ⚠️ **两处订正都留了「为什么改」的引述块**，不直接抹掉旧说法 —— 交接板是记账用的，
  抹掉原文就等于抹掉「它曾经这么说过」这条信息。
- ⚠️ **日志区各行一律不动**：第 2719 / 2785 行那些「下一项 = 共现网络」是**当时的记述**，改了就是改历史。

### 2026-10-19 16:1x–17:0x · WorkBuddy · **V11.59 引用条目截断必须报数**

**做了什么**：`_build_citations()` 的两个上限（每类 5 条 / 总 20 条）以前是**函数里的局部字面量**，
超出的部分**一个字都不说**。AI 拿到一份「看起来很完整」的列表，于是把
「**引用列表里没有**」讲成「**数据库里没有**」。本版把两个上限提为模块常量、新增
`_build_citation_stats()`（同一套循环**再不截断地走一遍**）与 `_render_citation_boundary()`，
被截断时在【可引用数据】之后、【请回答】之前插一段【引用边界】。

**开工第一件事是证伪这张卡自己**：单子写「`take` 有 927 条关系、被 `query_network` 截掉」——
**927 这个数是对的，背锅的接口错了**，真正砍它的是 `_build_citations`。

**实测比卡片写的严重得多**（`tests/measure_citation_truncation.py`，取**关系最多的 300 个词**）：

| 指标 | 实测 |
|---|---|
| 能引用的条目 | **195,665** |
| 实际只给 | **5,858** |
| 每类 5 条砍掉 / 总数 20 砍掉 | **118,886 / 70,921** |
| **真截断率** | **97.0%**（189,807） |
| 被截断的词 | **300 / 300** |
| 至少一个类型一条没进的词 | **281 / 300（93.7%）** |
| 去重（`seen`）吃掉 | **0** |

⚠️ **截断与去重必须分两个数**：`slot` 恒等于 `f"{src} / {rel_type}"`，dedup key 里已有
`(src, rel_type)`，去重只能抓到完全重复的行 —— 实测就是 0。把 0 混进 189,807 就是虚报。

**另外两个发现**：① 每类 5 条按 **`relation_type` 的字母序**取（`SELECT * FROM relations
WHERE word = ?` 无 `ORDER BY`，走 `idx_relations_word_type`）→ `antonym` 永远第一、
`derivation` 永远第二（`time` 有 1,182 条）、`synonym` 永远最后，**与信息量无关**；
本版**不换顺序**，只写进边界。② 总数 20 会**饿死用户问的第二个词** ——
最常用 60 个词里 **58 个（96.7%）单靠自己就吃满 20 条**。

**验证**：守卫 `check_ai_context` **679 → 725 项**（新增 §15，15 节）；
§15.8 是真库哨兵（关系最多的 40 个词，逐个对账 `len(citations) == kept` 且守恒）。
假绿检验 `_falsify_v1159.py` **8/8 + 反向 1/1 全 HIT**，md5 全部逐字还原。
全量回归 **23 套全绿**；启动冒烟 `/api/stats` → `version: V11.59`、`/` → 200。
代码 **70,447 → 71,294（+847）**。`API_VERSION` = `APP_VERSION` = **V11.59**（后端第二十六次递增）。

⚠️ **踩到驱动器级的新坑并已修进共用实现**：A 项的改坏串是 12 空格的
`'truncated': dropped > 0,`，而 docstring 里有一行 **16 空格**的同一句 ——
前者是后者的**子串**，`str.replace(old, new, 1)` **只替换了第一处 = docstring**，
真代码**一个字没动**，驱动器报 MISS 假绿。反向约束同款再犯（`GUARD_RELAX` 缩进写成
4 空格、实为 10 空格，「删掉判据」一处都没删掉）。修法：`_falsify_v1126.py` 的
`run_checks` / `reverse_checks` 预检从「`old` 在不在」升级为「**`old` 必须恰好出现一次**」。

⚠️ 另：`docs/VERSION_HISTORY.md` 在本轮开工前被某次编辑**整文件重排**过
（V11.2 那一整段消失，5,541 → 5,466 行），已 `git checkout --` 还原后重做；
写入时又发现该文件是 **CRLF**，我用 LF 插入造成了混行，已整体统一回 CRLF。

### 2026-10-19 15:5x–16:0x · WorkBuddy · **V11.58【词源】段把结构化的词源链也喂给 AI**

**做了什么**：【词源】段以前只喂 `etymology_text` 自由文本，`etymology_detail` 里的
**语言链 / PIE 重建形式 / 直接来源**一个字都进不去。新增 `_render_etymology_chain()`
纯函数 + 三个上限常量，接在自由文本块之后，每源最多 3 行、跨源去重、超上限报「（另有 N 个）」。

**开工第一件事是证伪清单本身**：V11.57 写的「`etymology_relations` 453,583 行 AI 看不到」
**是旧结论** —— `build_unified_index_v2.py:559` 早把它导成 `relations` 里
`etymology_relation` 类型 **1,530,274 行**，抽 4,000 词逐词对账 **4,000/4,000 一致**。
真缺口只有**没有 `relations` 对应物**的三个字段（按词并集 **66,914**）。
⚠️ 而且「有字段但 `etymology_text` 是空」只有 **37 行** —— 本版的真价值是
**给已有自由文本的词补可引用的准确值**，不是补空白。

**三个字段名全是谎**（`tests/measure_etymology_fields.py` 量的）：
`language_chain` **不是年代顺序**（构建脚本 `:157–174` 是首次出现去重；PIE 首位 48.9% /
末位 3.5% / 两头都不是 47.6%；**15,255 条链以 `English` 开头**）→ 标签**「涉及语言」**、
**不画 `→`**；`pie_roots` **78.0%** 的元素去掉 `*` 后是词缀形态（`*-tōr` / `*-os` / `*-éh₂`）、
**70.7%** 的词首元素就是词缀 → 标签**「PIE 重建形式」**；`origin_*` 同样依赖 link 顺序 →
**「直接来源」**。

**量过才敢写**：120 词分层抽样（三档各 40，`tests/measure_etymology_prompt.py`）
命中率 **31.7%**、梯度 **58% / 28% / 10%**、每词约 **110 字符**（全拉丁实测）。
【数据边界】与标题判断**共用同一个 `chain_lines`**（V11.50 空标题事故）。

**验证**：守卫 `check_ai_context` **641 → 679 项**（新增 §14，14 节），
其中 §14.7 是**真库哨兵**：`(rowid % 40) = 0` 扫 **11,855** 行 → **1,674** 个词有链
（语言 1674 / PIE 983 / 直接来源 1596）。假绿检验 `_falsify_v1158` **8/8 + 反向 1/1 全 HIT**，
九次 md5 逐字还原。

⚠️ **又抓到守卫自己空转（铁律 57）**：A 项把 `_render_etymology_chain(...)` 调用换成
`chain_lines = []`，守卫**照样全绿（674/674）** —— 因为它断的是
`check('_render_etymology_chain(etym_detail_by_source)' in src)` 这类**字面串**，
而那个串在**注释**里也有一份、`bool(chain_lines))` 在【数据边界】元组里也有一份。
改法不是换断言，是**换判据的对象**：正则抠出「先渲染、再用返回值判标题」那**两行真实代码**、
断言第二个变量名是 `chain_lines`、再把**改坏的副本**喂回去重放。
另：`MSG_COUNT` 最初写 `'超过上限没报数'` 在守卫里 grep 到 **3 次**（铁律 39）→
换成 `'语言超过上限没报数'`（唯一）。

**回归**：18 套全绿（`check_ai_context` **679/679** / ctx 契约 hub **175** 点 **18** 模块 /
翻译 14 / 词族 101 / 同步 16 / 输出编码 6 / 搭配 142 / ECDICT 232 / 极性 170 / 词频 153 /
多义 45 / 义项标签 104 / 词网 194 / 美式读音 171 / 网络 22 / 共现 283 / 模板 22 / 无头前端）。
启动冒烟 `/api/stats` → `version: V11.58`、`/` → **200**。
代码 **69,324 → 70,447（+1,123）**。`API_VERSION` = `APP_VERSION` = **V11.58**（后端第二十五次递增）。

**擦干净的两处临时物**：`tests/_probe_v1158.py`（V11.57 留的探针）与本次的回归驱动
`tests/_run_reg_v1158.py` 都**跑完即删**，没入库。

### 2026-10-19 1x:xx · WorkBuddy · **V11.60 `--xxx-db off` 必须真的关得掉（小库开关改三态）**

**做了什么**：候选卡 ⑥ 写的是「`--xxx-db off` 对主接口不生效（`web_api.py:1837`）」。
**先量再改**，量出来的比卡片深：传 `off` 之后**仍然开着 6/6**；显式 `set_xxx_db(None)`
**只有 0/6 真关掉**；接口层 **4/4** 关不掉。根因不在那一行 switch，在
`db_path()` 的 `return _DB or _default_db()` —— `None` 被 `or` 吃掉，**「关闭」与「没设置」
是同一个值**，所以「关掉」在数据上根本不存在。

**改法**：新增 `web_service/db_switch.py`（唯一实现）—— `DbPath` 三态（未设置 / 关闭 / 指定）、
`resolve()` 是全项目唯一比较 `== 'off'` 的地方、`reason()` 把 `db-off` 与 `db-missing` 分开；
六个查询模块 + `cooccurrence.py` 的 `os.path.exists(p)` 全部补上 `not p or`；
`web_api.py` 六个开关统一走 `resolve()` 并**删掉 6 处手抄的默认路径**。

**顺手挖出的两个真 bug**（都不是卡片上写的）：① `path()` 真返回 `None` 之后六个入口全 500
（`_path_exists` 不接受 NoneType）—— 这条路径**从来没被执行过**；
② 原因只有 `db-missing`，于是「关掉了」被界面说成「没构建」。

**验证**：真起服务（端口 5098，四个库 off）→ 启动日志 `已启用 3/7 | 关闭 ecdict, colloc, oewn, cmudict`、
四个接口 `available=false` + `reason=db-off`、`/api/stats` → V11.60、`/` → 200。
新守卫 `check_db_switch` **74/74**；回归 **24 套全绿**；假绿 `_falsify_v1160` **8/8 + 反向 1/1**。
代码 **71,294 → 72,265（+971）**。`API_VERSION` = `APP_VERSION` = **V11.60**（后端第二十七次）。

**已知未修（报数，不混进本版）**：`word_family` 的 3 个 setter 仍是两态（守卫 §9 钉住计数 3）。

### 2026-10-19 20:0x–20:4x · WorkBuddy · **V11.61 问题类型的 4 条死配置 + 判据换成「最具体者胜」**

**做了什么**：候选卡 ⑦ 写「`detect_question_type` 里 4 条 `.*` 是死配置，永远匹配不上」。
**先量再改**，第一句就得改措辞：字面打出 `.*` 三个字符照样命中 **4/4** —— 这不是
「实现坏了」，是「**意图覆盖为 0**」。判据方向写错，结论就会把「配置没写对」讲成「代码有 bug」。

**卡片没提、但更严重的问题**：旧判据是「第一个命中胜出」→ 谁在 dict 里靠前谁赢。
`story`(第1类) 抢走 `history`(第7类)、`sentence`(第4类) 抢走 `in this sentence`(第5类)、
`不同`(第3类) 抢走 `不同含义`(第5类)。全表 12 对跨类型包含、3 对真遮蔽，
**24 条无争议样本错判 7 条（29.2%）**。后果不是降级是给错指令：
`build_context` 有 6 个 system_prompt 专用分支 + 4 组【重要提醒】。

**改法**：`re.search` + **匹配跨度最长者胜**（平局按表序）；两条配置真的改
（`给我.*句`→`句子`、`什么意思.*上下文`→双向）；编译逻辑抽成模块级
`_compile_question_patterns()`，非法正则退回 `re.escape` 并记录（以前直接扔进
`re.search` 就是一次提问一个 500）。

**验证**：24 条样本错判 **7 → 4 → 2 → 1**，内置 5 条文案 **0 变化**；
新守卫 `check_question_type` **59/59**（10 节）；回归 **24 套全绿**；
假绿 `_falsify_v1161` **8/8 + 反向 1/1**；代码 **72,265 → 73,329（+1,064）**。
`API_VERSION` = `APP_VERSION` = **V11.61**（后端第二十八次）。

**已知未修（报数，不混进本版）**：`这个词来自哪里` → general（表里只有 `来源`/`由来`，
没有 `来自`）；跨类型**同长度**冲突（`词根` vs `区别`）无信息可判，仍按表序。

### 2026-10-19 21:0x · WorkBuddy · **T10 第 9 项「程度级阶」判终态：已量过、建议不做（用户决定跳过，不动代码）**

**这一项没有产生代码，产生的是一个「不该做」的定性** —— 记录在此，避免将来有人重新领这张卡再量一遍。

**先量（`tests/measure_degree_scale.py`）**：卡片写「没有现成数据、只能用 attribute + similar_to
半自动」。实测：① 主库 21 种关系**无一承载方向**（`big < huge` 的 `<` 全库没有）；
② `attribute` 勾的是**离散对立值**（alive/dead、male/female），`size` 维度下只有
`big/large/little/small`，`huge/enormous/tiny/gigantic` **全无 attribute 记录** → 「半自动」的梯子只有半截；
③ 但 `synonym` 里 `huge→enormous/immense/vast` 已成簇 → **「同族」已表达，缺的只是方向**。

**再查（三轮、12 个托管平台 + 学术平台）**：GitHub 是唯一权威源（3 套原数据 + `ainagari/scalar_adjs`
三合一整合库）；GitLab/Bitbucket/SourceForge/Gitee/GitCode/CODING/极狐/Codeberg/SourceHut/Gitea 系
**均无**可用镜像或仓库；HF/Zenodo/OSF 无更完整数据集。规模 **185 half-scale / 939 对**（MIT），
主库覆盖实测 **72/72 = 100%**。另发现 `Mercurium-9/scalar_adj_expression` 的强度排序
**直接复用** Garí Soler 代码 → 又一个「下游都收敛到同三套」的证据。

**为什么判不做（三条）**：① 覆盖率是千分之零点几（939 对去重后几百个词 vs 141 万词形）；
② 信息增量只有一个 `<` 号，且 `huge`/`enormous` 谁更强**母语者都答不齐**，写进界面要背争议；
③ 落地 = 新库 + 查询层 + `db_switch` + 前端 + 守卫 + 假绿 + 五份文档 ≈ 一个完整版本周期。

**产出**：`docs/DEGREE_SCALE_RESEARCH.md`（三轮调研 + 数据源存档）、`tests/measure_degree_scale.py`、
路线图新增 **§16 终态**（含 16.6「若重启只做静态 JSON 版」的门槛）。
**未改任何业务代码、未动版本号**（仍 **V11.61**，`33af17e` 已推）。

⚠️ **数字口径订正**：Cocos 的 half-scale 数**两处论文不一致** —— 2018 原文 **79**、
LREC-Coling 2024 写 **77**。将来若做，**以仓库实际文件数为准，不采信论文数字**（铁律 11 同类）。

---

---
---

### 2026-10-19 21:1x · WorkBuddy · **T10 第 11 项「跨语言对应」开工前测量（未开工，`b1e7dbb`）**

用户令「先检测一下，看是多少，再看情况怎么样，然后再下决定」。产出 `tests/measure_cross_lingual.py`（5 节）+ 路线图 **§17**。

**量出来的三件事**：① `language_chain` 一支 **66,914** 词（4.74%）与模板一支（`bor`/`bor+`/`inh`/`cog`/`cal`）**77,227** 词（5.47%）**行级交集为 0** —— 因为
`build_etymology_db_from_kaikki.py` 只从 `etymology_links` 算 `origin_language`，从不看模板，
所以 `dictionary`/`free`/`biology` 有 4/16/1 条模板却 `origin_language = None`；**按词级并集 132,583（9.38%）**。
② **按词频加权才是真指标**：前 1,000 词 **83.3%** 有数据、5k 65.2%、10k 58.2%、20k 51.9%（只算模板 79.7/57.9/49.6/42.0）—— 与第 9 项「千分之几」不是一个量级。
③ `translations` **是另一件事**（「这个词在 3,203 种语言里叫什么」），源里 entries **10.19%**（152,110 / 1,492,836）、senses 11.11%，**主库 0**（`definitions` 只有 `{pos, text}`）→ **不导入 3.11 GB**。

**结论**：可做，且比第 9 项值得做；但**只能做「前端渲染 + 预计算补一支」的小版本**，一旦变成「导入翻译表」性价比立刻反转。用户表示「再考虑一下」，**尚未点名开工**。

---

### 2026-10-19 21:4x–22:0x · WorkBuddy · **V11.62 词条详情不再下发 `etymology_detail`（零消费字段，纯白传）**

用户令「先修下那个白传缺陷，然后推送，推完告诉我一声」。**这是路线图 §17.5 的第 3 件事，与第 11 项解耦**（不改接口、不改库、不改前端）。

**先量，结果否掉了我自己初判的一半** —— 我原话是「白传**大头**」。实测（12 个常用词，整条 `/api/word/<w>`）：
响应合计 **2,430.3 KB**，`etymology_detail` **64.5 KB = 2.7%**（模板部分 15.7 KB = 0.6%）；
真大头是 `relations_by_source`（**≈60%**，`time` 单字段 271.1 KB = 62.3%）+ `relations_flat`（**≈40%**，178.8 KB = 41.1%）。
**两者都有消费者**（`app.js` 主用 + 兜底、`graph-module.js` 建树），删它们要改前端兜底 = **改契约** → **一个字节都没动**。
所以删它的理由只有一条：**零消费**（`grep -rn etymology_detail frontend/vue_latest` **0 命中**）。全库该列 **2,380,743 行 / 均 324 B/行**。

⚠️ **发现一个必须钉住的分母陷阱**：只算 `metadata` 那一块它占 **35.2%**（6 词 147.0 → 226.8 KB），放回整条响应只剩 **2.7%** ——
**同一个字段两个分母差 13 倍**。这条已写进守卫 §4（两个数都打出来）与 `ARCHITECTURE.md` 新增铁律 40。

**改法一件**：`web_api.py` 的 `metadata` 去掉那一行，换成 10 行注释写明实测占比、消费者在哪、将来怎么**按需**加回来。
数据仍在 `words.etymology_detail` 列里、`etymology_text` 照旧下发 → **可见信息一个字没少**。

**验证**：新守卫 `tests/check_word_payload.py` **250 项 / 4 节**（该没的必须没 / **该在的一个都不许少**：9 个 per-source 字段 × 每个 source + 4 个顶层 /
前端不许再引用 + **判据自检**（拿确含该串的文件证明扫描器真能命中）/ 体积**只打印不设阈值**且**旧值由脚本自己从库里复算**）；
假绿 `_falsify_v1162.py` **3/3 + 反向 1/1 全 HIT**，md5 逐字还原（A 字段加回 → §1.1 红；B 删 `cognates` → §2.1 红；C 前端加引用 → §3.1 红；D 坏源码 + 删断言 → 消息消失）；
**真启动 5099**（不是 `test_client`）：`/api/stats` → `api_version: V11.62`、`/` → 200，6 个词逐个拉 → `metadata.sources[*]` 里 **0 处**泄漏、per-source 恰好 **9 个键**、`etymology_text` 仍有值、relations 体积不变；
全量回归 **26 套全绿**（24 套 Python + 前端无头 31 节 + 启动冒烟）。

**版本与规模**：`API_VERSION` / `APP_VERSION` = **V11.62**（后端第二十九次递增）；代码 **73,773 → 74,043（+270）**。
⚠️ 基线取 **`b1e7dbb` 在 `git worktree` 里实测的 73,773**，**不是** V11.61 段那个 73,329（中间三个提交只动文档 + 新增 `tests/measure_cross_lingual.py`，用旧基线会算出假的 **+714**）。

**已知未修**：① `relations_by_source` + `relations_flat` ≈ **1.7×** 重复下发仍在（要删一份得改前端兜底 = 改契约）；
② 本版**只是不白传，没让用户看见「借自 …」** —— 那是 T10 第 11 项（路线图 §17）的事，仍**未开工**。

### 2026-10-19 22:3x · WorkBuddy · **翻译方案定案：「可以不用，但必须要」→ `docs/TRANSLATION_PLAN.md`**

用户定案一句话：**译文默认可以不出，能力必须常驻**。这条同时否掉三个方向：因「学英语不需要」删翻译、
因「浏览器有 Translator API」撤掉自己的翻译、把「默认全自动双语」当成唯一形态。

**为什么必须写下来**：这三件事都能在「简化」的名义下悄悄做掉。判据写死在 `TRANSLATION_PLAN.md` §5：
能力在 / 三态可切（off 不等于删除，一屏内可开）/ 默认值可改但不影响「能不能翻」/ 失败可见（503 + 重试）/
受控层不被 MT 覆盖 / `off` 时英文原文与中文词义（ECDICT）照常显示。

**量了什么**（`tests/measure_translation_templates.py`，全库 37.5 s，只读）：
2,525,917 条释义 / 归一化去重 1,707,753；模板 **38.90%**（屈折 21.49 + 专名 7.58 + 变体 5.48 +
同反义 1.90 + 缩写 1.72 + 其它 0.73）；完全重复 **32.39%**（818,164 次）；自由文本 **61.10%**
（去重 966,364 条）。→ **全量预翻不可行**：966,364 × 0.5 s ≈ **134 小时**，只能「按需翻 + 落库」。

**没做什么**：没改业务代码、没动版本号、脚本**未提交**（用户未点名）。

**下一步（等点名）**：阶段 0 = 三态开关 + 术语表（词性/语法标签中文化，不含翻译）；默认值由用户定。

---

---

### 2026-10-19 23:0x · WorkBuddy · **翻译三态化（V11.63）：显示开关 → 请求闸门，默认「按需」；顺带词性中文**

用户定案「就按你的建议进行」→ 按 `docs/TRANSLATION_PLAN.md` **阶段 0** 开工（默认 `ondemand`）。

**开工前先量（这也是「为什么不是『总是』」的全部依据）**：

| 量什么 | 结果 |
|---|---|
| 每换一次词的翻译请求 | **7 条**（4 可见释义 + 2 例句 + 1 词源；`happy`/`bank`/`time`/`dictionary` 都是 7） |
| 7 条并发墙钟（热） | **2.24 s**（单条 0.80–2.24 s） |
| 冷启动第一条 | **27.9 s**（`keep_alive=30m` 后重置） |
| 展开全部分组 | ≈ **43 条**（22 释义 + 20 例句 + 1 词源），默认的 6 倍 |
| 翻译缓存 | **没有**：主库 5 张表无缓存表，`web_service/*.py` 无一句 `INSERT … translation`，换词即清空 → 回看上一个词全部重翻 |
| 全库词性 | **31 个码**（noun 1,342,332 / verb 352,084 / adj 319,211 …），`POS_LABELS` 已覆盖 29 个 |

**根因（一句话）**：`showBilingual` 从 V11.3 起只是**显示开关** —— 只挂在 `index.html` 的
4 个 `v-if` 上，而 `handleSearch` 里 `translateDetailContent()` 是**无条件**调用的。
所以「关掉双语」= 只是看不见，请求一条不少。

**改了什么（四处，都是加法）**：

1. `app.js`：`translateMode`（`off`/`ondemand`/`always`）+ `loadTranslateMode()`（`localStorage`
   值**先验形态**，脏值回退默认）；`showBilingual` 由 `ref` 改为**派生 computed**；
   `onTranslateButton()` 一个按钮三种语义；**唯一闸门** `applyTranslateModeOnWordLoad()`
   （只有 `always` 自动翻）；展开释义分组 / 例句也受 `showBilingual` 约束。
2. `index.html`：三态 `<select>`；按钮文字改由 `translateButtonLabel` 计算；
   词性标签与 `def.pos` 走 `posZh()`。
3. `web_api.py`：`merged.pos_labels`（与 `pos_list` **同序等长**，末尾统一生成一次，
   复用 `pos_norm.pos_label()` —— 词性的唯一权威，前端不存第二份映射）。
4. `style.css`：`.translate-mode-select` 十行（补齐 `<select>` 原生差异）。

**验证**：无头回归新增 **§32（9 条断言）**（含「闸门确实挂在 `handleSearch` 上且无裸调用绕过」，
这条是静态位置断言 —— 行为断言只能证明闸门函数本身对，证明不了它接在换词路径上）；
`check_word_payload.py` 新增 **§5**（250 → **302 项**）；假绿 `_falsify_v1163` **4/4 + 反向 1/1 全 HIT**；
回归 **26 套全绿**；真启动 5099 → `api_version = V11.63`、`happy`/`time` 的 `pos_labels` 与 `pos_list` 对齐。

**没做的**：TM 表、模板句、术语表其余部分 —— 按 `TRANSLATION_PLAN` 阶段 1/2 留着，等点名。

---
### 2026-10-20 05:00–06:0x · WorkBuddy · **V11.64 受控翻译第 ② 层：模板句不再交给 MT**

**领的活**：`TRANSLATION_PLAN.md` 阶段 1（模板）。开工第一件事是**量**，因为卡片写的是
「top 10 句式」，而粗类（`measure_translation_templates.py` 的 7 个桶）**不能直接当模板** ——
一个模板必须能拆成「固定框 + 槽位」，槽位形态还得在同类里一致。

**量出来什么**（`tests/measure_template_patterns.py`，全库 2,380,743 行 / 2,525,917 条 / 79.7 s）：
- top 10 框占模板 **78.81%**，但第 7～11 名（`a number of …` / `a village in …` / `a town in …`）
  尾部是**开放地名集** → 本层不做，返回 None 交 MT；
- `a surname from` 的语言名有 **1,020 种**（前 3 名只占 40.6%）→ 语言表按频次写 100 条、表外不猜；
- `a placename:` / `a place name:` / `a male given name` 这类整句固定 → 一条规则一行，全收。

所以**不是 top 10，是 31 条**：规则按「能不能确定地译出来」筛，不按排名筛。

**全库结果**：命中 **798,616 / 2,525,917 = 31.62%**（占模板类 982,547 的 **81.28%**）；
自由文本误伤 **0 / 1,543,370**；没命中的 18.72% 里 119,961 条是「框不在表里」（基本是地名）、
56,246 条尾部带逗号/括号/冒号、7,624 条语言名不在表里。

**这一层抓出的三件事**：
1. **死配置不是「0 命中」那么干净**：第一版 43 条里 6 条全库 0 命中（`antonym of` / `hypernym of` /
   `hyponym of` / `alternative capitalization of` / `past participle form of` / `superlative of`，
   真实用法全在句子中间），另 8 条只命中 1～79 次 → 删 14 条，门槛写成「**命中 < 20 = 死配置**」。
2. **`comparative form of` 看着 3,321 条、能用的一条都没有**：真实形态是 `… able: more able`
   （冒号后是它自己给的屈折形式）→ 不拆 `A: B`，整批留给 MT。
3. **量测脚本自己有病**：守卫 §4 报的 8 条「误伤」其实是 V11.63 那个 38.90% 的判据有 bug ——
   屈折-of 正则的交替项写了 `inflection of`，后面又要求 `\bof\b`（等于要求两个 `of`），
   于是 `inflection of be able to:` 这类真模板被算成自由文本。修完 38.90% 不变（多算进 10 条），
   但口径对了。**看着像新代码的 bug，其实是旧判据病了**（已写进 ARCHITECTURE 铁律 43）。

**改了什么**：`web_service/def_template.py`（新，354 行；纯函数、不查库不联网；规则/语言/标签表唯一一份）
+ `web_api.py` 在 **AI 之前**插受控层分支（顺序就是判据 5 的实现），返回 `source='template'` + `rule`，
只在 en→zh 生效。**前端一行没改**（`api.js` 只读 `data.translation`），`APP_VERSION` 仍同步到 V11.64。
后端动了 → `API_VERSION` V11.63 → **V11.64**（第三十一次）。

**验证**：`check_def_template.py`（新，426 行 / **8 节**，实测 **167 项**）——
其中 §6 是判据 5 的真守卫：把 `AI_HELPER.translate` 换成「一被调用就抛异常」的桩，
模板命中必须仍 200 + `source=template`；**同一节反向要求自由文本必须仍走 MT**（受控层不许吞真句子）。
假绿 `_falsify_v1164` **5/5 + 反向 1/1 全 HIT**（删规则 / 短框遮蔽长框 / 槽位小写化 /
受控层短路 / 兜底假译文），md5 逐字还原。回归 **26 套全绿**（20 套 `check_*.py` + 4 套契约 + 无头 32 节 + 启动冒烟）。
真启动 5099：`api_version = V11.64`，`plural of pie` → `source=template` / 「pie 的复数」、
`a surname from German` → 「源自德语的姓氏」、自由文本仍走 `ai_qwen` 并真返回中文。

**没做的**：阶段 2（TM 表 + 写回）与阶段 3（MT 收口）需要**真实点击数据**，否则表是空的；
判据 6 只有静态守卫（英文原文 / ECDICT 不挂翻译闸门），**行为**部分（真开一次 `off` 看渲染）还没写。

### 2026-10-20 07:00–07:4x · WorkBuddy · **V11.65 翻译链第 ①b 层：整条是词条就走数据库**

**来由**：用户说「接上去吧，走能走我们数据库的就走我们数据库，数据库优先」。
前一轮已经量清楚一件事：`/api/ecdict/<word>` 的注释从 V11.37 起就写着 `translation` 是
「翻译接口 503 时的离线兜底」，而 `api_translate` **从来没调用过它** —— 兜底一直是硬编码 34 条。

**先量，再决定门槛**（`tests/measure_dict_layer.py`，全库只读扫描）：

| 问题 | 实测 |
|---|---|
| `entries.word` 唯一吗（`fetchone` 的前提） | 770,611 行 / 770,611 个 distinct，重复 **0** |
| 2,525,917 条释义里整条等于某个键 | **36,663 = 1.451%**（去重 17,534） |
| 命中键多长 | 最长 **6 词 / 25 字符**；1 词 13,763、2 词 3,043 |
| 会不会抢模板层 | **0** |

8 词以上的键只有 214 个：33 个 `[网络]`，其余 181 个**一半成语一半语料整句**
（`a friend in need is a friend in deed` / `an elderly man rented the big red house`），
**形态上分不开** → 门槛定 **7 词**（真实数据一条不切、整句键一条不进）；
代价是约 302 个 8 词以上长短语也交给 MT，**明知而为之**，写在文档里。

**改了什么**：`ecdict.py` 新增 `normalize_lookup()`（只做小写 / 折叠空白 / 去尾部标点，
**不做**词形还原、不剥冠词 —— `to no degree` 退化成 `degree` 会拿到「学位」）
+ `lookup_translation()`（返回 `(entry, reason)`，七种 reason 把「库关了」和「库里没有」分开）；
`web_api.py` 在模板层之后、AI 之前插这一层，库不在时打一行 warning。

**守卫自己抓出的两处错（值得记）**：
1. §5b 第一版复算出 36,683，比真函数多 20 —— 键集收了「有键但无译文」的条目，
   而真函数对它们返回 `no-translation`。**是复算口径错了，不是被测代码错了**；
2. §7 戳穿注释里「34 条全部在 ECDICT 里」是假话：`mishappy` / `nonhappy` / `semihappy`
   是派生词，ECDICT 没有词条，**今天仍会落到迷你词典**。名单已写死进守卫。

**验证**：`check_dict_layer.py` **9 节 / 89 项**全绿；假绿 `_falsify_v1165` **5/5 + 反向 1/1**
（删词条分支 / 归一化去 lower / 门槛 7→99 / 把 key 当译文 / 查不到就退一步用第一个词）；
回归 **27 套全绿**（22 套 `check_*.py` + 4 套契约 + 无头 32 节）；真服务 `api_version = V11.65`：`hood` → `source=ecdict` /「n. 头巾, 兜帽…」，
`plural of pie` 仍是 `source=template`，自由文本仍是 `source=ai_qwen`。

**没做的**：`[网络]` 那 1.67% 的坏译文（`to no degree` → 「没有学位」）**不过滤** ——
它是来源标签不是质量判定，ECDICT 卡片从 V11.37 起就这么显示；数字写在文档里。
TM 表 / MT 收口 / 术语表滤镜仍未开工。


### 2026-10-20 08:0x–08:5x · WorkBuddy · **V11.66 翻译链第 ① 层：术语表（机制被实测改了一次）**

**来由**：用户点名「术语表层（① 正体）」—— `docs/TRANSLATION_PLAN.md` 四层里唯一还空着的一格。
它要解决的问题很小但很具体：`(law) A formal accusation…` 的 `(law)` 每次由模型现场译，
今天「（法律）」、明天「（法律上而言）」——**同一术语两种译法，错了没地方改**。

**先量对象，结论和方案文档的估计不一样**（`tests/measure_glossary_terms.py`，全库 2,525,917 条）：

| 口径 | 数 |
|---|---|
| 句首括号标签（V11.64 那 32 条白名单内） | 757 = 0.030% |
| 任意位置白名单标签 | 1,784 = **0.071%** ← 只靠那 32 条，这层几乎没有对象 |
| 本层实际认的全表（71 条） | 5,231 = **0.207%** |
| 其中恰好一个标签（本层处理） | 5,156 = **0.204%** |
| 　· 句首 / 其余（拼句末） | 2,775 / **2,381** |
| ≥2 个标签 | 75 = 1.4%（不做） |
| 非白名单括号取值 | 93,609 种（`something` 3448、`ch₃`、`(1608–1763)`、`(richmonds on wikipedia)`） |

`(law)` 抽 30 条人眼核对：**全是标签，没有一条是「法律」这个真词** → 判据定成
「**只认括号内整串等于表键**」，句子中间的裸词（`the law of the land`）一个字不碰。

**机制被实测推翻（本版最重要的一条）**：方案写的是「术语先换占位符，翻完还原」。
`tests/probe_glossary_token.py` 8 条真实释义 × 6 种令牌形态实测：
`⟦GLOS7_1⟧` 4/8、`GLOS7X1` 5/8、`<<…>>` 4/8、`[[…]]` 5/8、`（罕用）` 5/8、`【罕用】` 5/8
—— **上限 62.5%，而且丢失是静默的**（模型整段删令牌，甚至自己把标签改写进句子）。
「还原」永远等不到要还的东西，输出却看起来完全正常。
→ 改成**确定性**：删标签 → 整句送 MT（上下文完整）→ 按首/尾把固定中文拼回去。
→ 为什么不做「按标签切段」（位置更准）：`tests/probe_glossary_splice.py` 实测 **4/6 译坏**，
`…mast, spar, or` 这种残句单独送翻会**选错词义**（`plant` → 「植物」、`abroad` 漏出）。
**位置准 + 词义错比位置偏 + 句子通更糟。**

**改了什么**：`web_service/glossary.json`（94 行，两个区：`labels` 32 = V11.64 的白名单、
`terms` 39 = 本层额外收；**故意不合并**，合并会改 V11.64 的覆盖）+ `web_service/glossary.py`
（192 行，纯函数：`plan()` / `compose()`，表读不到就抛 RuntimeError）+
`def_template.py`（**−26 行**，删掉内联 32 条改成 `from glossary import LABELS`，取值逐字未变）+
`web_api.py`（+40 行：MT 前用 `gplan['masked']`，响应多一个 `glossary:['law']`；
整条只有一个括号时 `source='glossary'`、**MT 一次都不调**）。

**假绿检验踩的坑（marker 写错，不是守卫生效失败）**：D 项「两个标签也硬拼」第一版报 **MISS**，
手工复现才看清 —— 守卫确实红了，红的正是预期的 §3.9，只是我的 marker 少写了「，交 MT」四个字。
补全后 5/5。**「红对了地方」和「红了」是两件事**（铁律 39 的邻居）。

**验证**：`check_glossary.py` **9 节 / 84 项**全绿；假绿 `_falsify_v1166` **5/5 + 反向 1/1**
（句末拼接不认标点 / 标签没剥就送 MT / 白名单取错区 / 两个标签也硬拼 / 语言守卫只剩 en）；
回归 **28 套全绿**（23 套 `check_*.py` + 4 套契约 + 无头 32 节；上一版 22+4+1 = 27）。
`check_def_template` 仍 **167 项全绿**（表搬家没改行为）、`check_dict_layer` 仍 89 项。
真服务 `api_version = V11.66`：

| 输入 | 返回 |
|---|---|
| `(law) A formal accusation against somebody (often in a court of law).` | `（法律）对某人的正式指控（通常是在法庭上）。` + `glossary:["law"]` |
| `A crack … or (rare) a plank or seam.` | `桅杆、杆索或板缝中出现的裂缝（罕用）。`（**挪到句末**） |
| `(law)` | `source=glossary` / `（法律）`（MT 没被调用） |
| `plural of pie` / `hood` / 自由文本 | 仍分别 `template` / `ecdict` / `ai_qwen`，最后一条**不带** `glossary` 字段 |

**顺手纠了一个数**：V11.65 段记的规模 **76,849（+1,091）** 是**量早了**，
在 `78e628f` 的 worktree 里重跑实测 **76,887（+1,129）**，低报 38 行。
本版基线用重跑值；**旧段没就地改**（历史快照，改不改由用户定）。
本版规模 **76,887 → 78,170（+1,283）**（服务层 +206 / 测试 +1,077 / 前端 +0；
`glossary.json` 94 行不计入口径）。

**没做的**：句中标签的位置（2,381 条挪到句末 —— 是「固定译法」换「位置」的选择，不是遗漏）；
多标签 75 条；`vulgar` 一次没命中（`labels` 是模板层共用的，删它会动 V11.64，只报数）；
判据 6 的**行为**部分（真开一次 `off` 看渲染）—— `TRANSLATION_PLAN.md` §5 现在只剩这一项空着。

### 2026-10-20 08:40–09:2x · WorkBuddy · V11.67 判据 6 收口（真浏览器 + 静态守卫补盲区）

**用户令**「推送到仓库进行下一步吧」→ 先推送 V11.66（`78e628f..5c8fec8`，三重核对全过：
回显 / `--left-right --count` = **0 0** / 本地 HEAD、`origin/` 引用、`ls-remote` 三处同哈希
`5c8fec843e5b9911f659c29a0c6727bb0b148b31`；`main` 仍 `7b0cc32`）。然后做判据 6。

**这一版没有新功能，而且第一次「开工先量前提」量到的是文档里的机制不成立。**
`docs/TRANSLATION_PLAN.md` §5 末尾写着「判据 6 的行为部分在无头回归」。读
`tests/verify_frontend_headless.js` 头 80 行就发现：`document` 全是 `noop` 桩、
`global.window = global`，脚本自己写着「只做运行时能不能跑通，不做长得好不好看」。
它数的是**请求条数**和 `showBilingual`，**从不渲染 DOM**。用桩去验「off 时显示什么」
= 给判据编证据（铁律 11）。所以拆成两条腿：**行为用真浏览器验一次性、静态进回归**。

**真浏览器（`agent-browser` 0.27.0，Chrome）**：搜 `hood` → 下拉切「🌐 翻译：关」
（走真实 UI，不是改 localStorage）→ 采集：

| 检查 | 结果 |
|---|---|
| `#app` 子节点 | **2**（没白屏） |
| `.def-text` | **4 条，含中文 0** |
| `.example-text` | **2 条，含中文 0** |
| `.etymology-text` | **469 字符** |
| `.ecdict-trans` | **在**：`n. 头巾, 兜帽, 覆盖, 强盗` / `vt. 罩上, 覆盖` |
| `.def-/example-/etymology-translation` | **0 / 0 / 0** |

换词到 `happy`（`off` 是**持久状态**）：`off` 保持，英文 3 条无中文、例句 2 条、
ECDICT `a. 快乐的, 幸福的, 愉快的, 恰当的`、译文块 0。
反向（判据 2）：点一次「打开翻译」→ 回 `ondemand` 并立刻翻 **7 条**（释义 4 + 例句 2 + 词源 1），
`pending` 0、`failed` 0。

**⚠️ 踩到的坑（已进 ARCHITECTURE 铁律 46）**：`agent-browser click` 对**不在视口内**的元素
返回 `✓ Done` 但事件**没触发**。第一次点「翻译本词」就是这样假的 —— 按钮文本还是「翻译本词」、
class 没有 `active`，看上去像翻译坏了。先 `scrollintoview` 再点立刻成功。
**每次点击后必须回读状态，`✓` 只说明命令发出去了。**

**静态守卫补两个盲区**（V11.64 的 §7 只查「元素上方 4 行」和「ECDICT 同一行」）：
① **祖先链** —— `<div v-if="definitionsList.length > 0 && !showBilingual">` 在 265 行，
`.def-text` 在 285 行，20 行差距，行窗口看不见；
② **间接引用** —— `v-if="translateButtonLabel"` 里的 computed 自己用了 `translateMode`，
名字对不上，任何字符串搜索都搜不到。
改法：`html.parser` 建标签栈取**祖先链全部** `v-if`/`v-show`/`v-else-if`；
`_computed_bodies()` + 不动点迭代算 computed **依赖闭包**，gate 引用闭包任一名即红。
实测闭包 6 个名字 = 根 4 + **自动展开出的 `translateButtonLabel` / `translateButtonTitle`**
（这两个正是手抄名单一定会漏的）。

**验证**：`check_def_template.py` §7 **7 → 19 条**、全套 **167 → 179 项**全绿；
`_falsify_v1167.py` **3 正向 + 1 反向全 HIT**（A 远处祖先 / B 间接引用 / C ECDICT 锚点各红一次；
D 坏源码 + 放宽 §7.9 → 那条消息消失）。

**⚠️ 自己犯的一个错**：先在后台起了完整跑，**紧接着**跑假绿（假绿会改源码），
结果完整跑读到被改坏的 `index.html`，报了一条假的 `§7.9` FAIL —— 正是铁律 55
「测量脚本不许与假绿驱动并发跑」。重跑后 **PASS 179 无 FAIL**。

**版本号**：`web_service/` 一行没动 → `API_VERSION` **停 V11.66**、`APP_VERSION` = **V11.67**
（照 V11.48 先例）。真服务实测 `/js/app.js` → V11.67、`/api/stats` → V11.66。
规模 **78,170 → 78,411（+241）**，全部在 `tests`（`check_def_template` +138 / `_falsify_v1167` +103），
前端 +0（只替换一行版本号）。基线取自 `5c8fec8` 的 worktree 实测。

**顺手修正**：`docs/TRANSLATION_PLAN.md` 更新记录表里 V11.65 / V11.64 两行**物理顺序颠倒**
（上一版插入位置没放对），只调行序、内容一字未改。

**本地已提交、未推送。**

### 2026-10-20 · WorkBuddy · **V11.68 阶段 2 落地：翻译记忆（TM 表 + 写回）**

- 用户：「推送后我们进行阶段二」。先推送 **V11.67**（`5c8fec8..72d8ebc`，三重核对 `0 0` /
  两端同哈希 / `ls-remote` 同哈希，`main` 仍 `7b0cc32`），再开工阶段 2。
- **开工第一件事是量，不是写**：`tests/measure_tm_scope.py` 全库扫（2,380,743 行 /
  2,525,917 条释义 / 857,168 条例句 / 1,009,584 条词源）。方案 §3 的「32.39% 请求是重复串」
  是**全库静态去重**（如果全都预翻过），TM 是按需长的：**跨词复用 6.85%**、
  **一页（200 词）命中 13.27%**、**70.5% 的词整页一条都不命中**；释义/例句/词源分别是
  21.16% / 2.38% / 2.15%。**结论：不做预翻**（172 万条 × 0.5 s ≈ 240 小时、441 MB）。
- ⚠️ 量测脚本自己先出了一个坑：`LIMIT 1 OFFSET n` 在 238 万行上是 O(n) 扫描，
  200 次抽样**跑不完**（9 分 46 秒仍在跑）→ 改成按 `rowid` 抽，3 分 12 秒出结果。
- **实现**：`web_service/tm_store.py`（一张 8 列的表，`WITHOUT ROWID`，WAL + `busy_timeout`，
  每次操作新开连接 —— Flask 是 `threaded=True`）；`/api/translate` 在**受控层之后、MT 之前**
  插缓存读，MT 成功后写回；`/api/translate/memory` 账本；`--tm-db` 走 `db_switch` 三态。
  **写回只写 MT 成功的结果**（迷你词典兜底不写）、**已有行不覆盖**、**写失败不影响翻译**。
- **归一化不小写**：折叠只多认 **0.56%**（1,725,746 → 1,716,028），但 `Polish`（波兰的）
  和 `polish`（抛光）会撞成一行 —— 少命中是代价，静默错译是事故。
- **门槛 6,000 字符是量的**：全库最长真实请求 = 例句 **5,171**（用 `json_each` 量**单条**，
  第一版拿 `LENGTH(examples)`（整个 JSON 数组 31,116）当上界 → 判据永远红，红的是判据不是代码）。
- ⚠️ **踩到一个真坑（本版最重要的教训）**：第一版 `remember()` 用 `create=True`，
  于是任何**没配置过 TM** 的地方（守卫的 `test_client()`、脚本 `import web_api`）第一次成功翻译
  就把库建到 `data/translation_tm.db` 上，并把**桩的假译文**写进去。实测连带：
  `check_glossary` 的回显桩把 `（法律）A formal accusation.` 存进生产库 → 随后
  `test_translate_contract` 请求同一句命中缓存，`source` 从 `ai_qwen` 变 `tm`、
  **该 503 的地方返回 200**，`check_db_switch` 的计数断言也红。**三个守卫同时红，而它们各自看代码都对**
  —— 是**用例之间有共享状态**。两道修：① 写路径 `create=False`（只有 `main()` 建库）；
  ② 打 `/api/translate` 的守卫统一 `tm_off()`（`tests/_isolation.py` 唯一一份实现）。
- 验证：`check_translation_memory.py` **11 节 / 109 项**全绿（含 §4「一个词页 7 条：
  第一遍 7 次 MT、第二遍 0 次」、§5 库里塞错译文时模板/ECDICT 必须赢、§2c 写路径不建库）；
  假绿 `_falsify_v1168` **11/11 + 反向 1/1** 全 HIT（md5 逐字还原）；回归 **28 套**，`BAD: []`
  （`check_db_switch` 的 `db_switch.resolve(` 计数 6 → **7**，第 7 个开关是唯一可写的库）。
- 版本号：`API_VERSION` → **V11.68**（第三十四次）、`APP_VERSION` → V11.68（前端只改这一行）。
  规模 **78,411 → 79,981（+1,570）**（`web_service` +457 / `tests` +1,113 / 前端 +0），
  基线取自 `72d8ebc` 的 worktree 实测。
- **真服务端到端（5099，真模型 qwen2.5，不是桩）**：同一句
  `a small garden tool with a curved blade used for pruning` —— 第一次 `source=ai_qwen` /
  `stored=true`、服务端 **40,217.4 ms**（含冷启动）；第二次 `source=tm`、译文逐字相同、
  **170.5 ms**（**236×**）；账本 `rows=1 / hits=1 / models=['qwen2.5']`。
  （顺带清掉 8:21 起一直占着 5099 的 V11.66 旧进程 —— `/api/stats` 报 V11.66 就是这个原因，
  不是新代码没生效。）
- **本地已提交、未推送。**

---

### 2026-10-20 · WorkBuddy · **V11.69 阶段 3 落地：MT 收口 → 链路账本**

- 用户：「好的，接下来我们进行阶段三吧」。开工第一件事是读文档 —— 发现阶段表里阶段 3
  只有一句话「MT 收口（只翻没命中的，结果落库）」，而**这句话 V11.68 已经做完了**。
  于是先量、再问：把三条「更省」的设想逐条实测，全被否掉，然后带着数据让用户选方向
  （只补账本 / 账本+批量 / 冷启动预热 / 转 ⑥⑦），用户选 **只补链路账本**。
- **量到的三件事**（`tests/measure_translate_batch.py` + `tests/measure_page_dedup.py`）：
  ① 31 条串行 **27.9 s** / 并发 **21.8 s** = **1.28×** —— Ollama `NUM_PARALLEL` 默认 1，
  线程只是在排队（并发时单条被拖到 **12–21 s**，串行时 0.3–1.4 s）；
  ② 让模型一次翻 31 条：JSON 模式返回 **object**（键值都是译文、重复键被合并），
  编号模式 **31 进 32 出** —— 与 V11.66 占位符同类失败，且丢失是静默的；
  ③ 页内去重 400 词抽样 **0.3%**（平均每页 1.8 条）—— `hood` 那 31 条是极端个例。
  → 结论：**现有链路上没有「少花时间」的空间了**，只做可观测。
- **实现**：`web_service/translate_ledger.py`（9 个桶，顺序 = 运行时顺序）+
  `GET /api/translate/stats`；`/api/translate` 的 7 个出口各记一次；
  `hit()` 只记桶、`note_mt()` 只记耗时（一条请求可能调了模型却最终走兜底，
  合成一个参数必然丢一个数）；MT 计时用 `try/finally`（超时/报错也是真实占用）。
- **判据三层，且发现只有一层不够**：分子（逐出口）/ 分母（`after_request` 独立累加）/
  守恒。**兜底记 `unrecorded` 会把「漏记」变成「记错桶」** —— 总数依旧相等，
  所以逐出口（守卫 §2）+ AST 静态（守卫 §7）是必需的，分工是
  「守恒抓整条请求没记，逐出口 + 静态抓桶分错」。这条写进了铁律 **48**。
- ⚠️ **顺手修掉一个真 bug**（不是优化，是前提）：`after_request` 原来写
  `'/api/translate' in path`，于是 `/api/translate/memory`（查账本这个动作本身）
  也算一次翻译请求 —— **查一次账、账上的请求数就 +1**。一个用来对账的数自己去骗自己。
  改成精确匹配 `path.rstrip('/') == '/api/translate'`。
- **真服务实测（5099 + 真模型 qwen2.5，不是桩）**：一页 6 条打两遍 ——
  第一遍 `template 1 / ecdict 1 / tm 1 / mt 3`、墙钟 2.3 s；
  第二遍 `template 1 / ecdict 1 / tm 4 / mt 0`、墙钟 **0.3 s**，MT 累计 `calls` **停在 3 没涨**
  （avg 613.5 ms / max 843.5 / min 410.5）。12 次请求里真进模型 **3 次 = 25%**，
  `conserved=true`。**这是阶段 3 唯一能给的承诺，而它第一次有了数字。**
- 验证：`check_translate_ledger.py`（新，**8 节 / 50 项**）全绿；
  假绿 `_falsify_v1169` **9/9 + 反向 1/1** 全 HIT（md5 逐字还原）。
- 版本号：`API_VERSION` = `APP_VERSION` = **V11.69**（第三十五次）；规模
  **79,981 → 81,326（+1,345）**（`web_service` +225 / `tests` +1,120 / 前端 +0）。
- **本地已提交、未推送。**

### 2026-10-20 · WorkBuddy · **V11.70 冷启动预热：把「模型进显存」从请求路径上挪走**

- **这一版只处理一个数字：冷启动**。到 V11.69 为止，`TRANSLATION_PLAN.md` 里那句
  「唯一的断崖是冷启动 22.5 s（一次）」从来没被拆开过 —— 冷的是模型还是进程都不知道，
  那时候去优化一定打偏。所以先量，量完再决定改什么。**这不是「优化」，是「先把数字拆对」。**
- **量出来的三件事**（`tests/measure_cold_start.py`，真模型 qwen2.5 + 真服务 5098 +
  `--tm-db off`，时长一律取 Ollama 自报的 `load_duration` 纳秒字段，不是「墙钟减生成」）：

  | 量什么 | 实测 |
  |---|---|
  | 模型加载 · **页缓存冷**（开机后第一次） | **21,862 ms** |
  | 模型加载 · **页缓存热**（被换出后重载，两轮） | **6,096 / 5,948 ms**（差 2.4%） |
  | 服务进程自己的冷启动（进程起到 `/api/stats` 200） | **2.10 s** |
  | 首个词页 `/api/word/happy` / 模板命中一条 | 44 ms / 15 ms |
  | 模型卸载后第一条真实翻译 | **7,396 ms** |
  | 热态三条 | **462 / 534 / 522 ms** |
  | 先预热（5.8 s）再翻第一条 | **647 ms** |
  | 保活显存 `size_vram` | **4.43 GB** |

- **三条被这些数字改掉的旧说法**：
  ① 「冷启动 22.5 s」**不是稳态** —— 它是**页缓存冷**（一次开机一次）；模型空闲被换出后
  重载只要 **6.0 s**。这正是「同一句话量两次、差 72%」的来源：第一轮 21.9 s、第二轮 6.0 s。
  ② **服务进程自己还有 2.1 s 的冷启动**，以前一直和模型混在一起算，从没单独量过。
  ③ 冷启动那条翻译的 7.4 s 里，**6.0 s 是加载权重** —— 和用户那句文本**毫无关系**。
  能被挪走的比想象的多，而「优化生成」几乎没有空间（热态已经 0.46–0.53 s）。
- **改法（一处，加法）**：`AIHelper.warmup()` 直连 `/api/generate`（单字 prompt +
  `num_predict=1` + `keep_alive`），`web_api.py` 起一个**后台 daemon 线程** `start_warmup()`
  放在 `app.run()` **之前**，`--warm-translate on|off` 控制（默认 **on**）。
  状态进 `GET /api/ai/status` 的 `warmup`：`state`（`off/pending/running/ready/failed/unavailable`）
  + `load_ms` / `total_ms` / `wall_ms` / `error` / 起止时间。
- **三条纪律（各有守卫）**：
  ① **不许影响可用性** —— 预热是启动路径上的一次可失败 IO：Ollama 没开 / 模型没拉 /
  超时 / 500 全部只留 `failed` 状态，服务照常起。**不许 `join()` 同步等** ——
  同步的话服务从 2.10 s 起变成 8.2 s 起，把「翻译慢」换成「整站开不了」，是更糟的交换。
  ② **可关** —— `off` 就**一次都不碰**（预热占 4.43 GB 显存，是别人的）；拼错 `offf`
  必须**当场报错退出**，不许静默当 on（那等于偷偷占显存还告诉用户「关掉了」）。
  ③ **不许冒充翻译** —— 预热直连 Ollama，**不经过 `/api/translate`**：账本 9 个桶、
  `request_stats['translate']` 一个数都不许动（守卫 §7 + 静态 §8.6 双查）。
- **真服务实测（5099 同款代码，跑在 5098）**：冷启动状态下起服务，
  `/api/ai/status` 在 **1–2 s** 就返回 `running`（服务没被预热堵住）→ **3 s** 变 `ready`、
  `load_ms=6064`（与独立量测的 6,096 差 0.5%，两个数互相对得上）；
  紧接着第一条真实翻译 **911 ms**（同句冷启动 7,396 ms）；账本 `requests=1 / mt.calls=1`
  —— 预热那一次**没有**被记成翻译。另测「预热进行中到达的请求」：**6.77 s 成功**，
  仍比冷启动略快，不会失败。
- ⚠️ **踩到一个坑（本版最重要的教训）**：第一版预热用**空 prompt**，Ollama 只回
  `{"done":true,"done_reason":"load"}` —— **一个时长字段都没有**，于是 `load_ms` 静默变 0。
  日志打出「加载 **0 ms** / 含往返 6120 ms」，看着像「加载不要钱」，其实 6.1 s 全在加载。
  **那是 Ollama 的「只加载、不生成」捷径，不是加载很快。** 改成单字 prompt + `num_predict=1`
  后 `load_duration` 才有值；同时把「缺字段」的返回值改成 `None` 而不是 `0`（铁律 26）。
- **量测脚本自己也假死过一次**：第一版用 `subprocess.PIPE` 起探测服务、**从不读**它 ——
  Windows 匿名管道约 4 KB，启动 banner 一超子进程就卡在 `write`，**永远到不了 `app.run()`**，
  脚本报「180 s 内没就绪」，看着像服务坏了。改成输出落临时文件，失败时读尾部报错。
- 验证：`check_warmup.py`（新，**8 节 / 51 项**）全绿；假绿 `_falsify_v1170`
  **16/16 + 反向 1/1** 全 HIT（md5 逐字还原）；回归 **30 套 rc=0**（`test_vocabulary_db.py`
  的 `ModuleNotFoundError` 是 V10.104.22 起的历史遗留，模块只在 `archive/` 里，与本版无关）、
  22 个 JS `node --check` 全过、无头回归通过。
- 版本号：`API_VERSION` = `APP_VERSION` = **V11.70**（第三十六次）；规模
  **81,326 → 82,578（+1,252）**（`web_service` +234 / `tests` +1,018 / 前端 +0）。
- **本地已提交、未推送。**

### 2026-10-20 · WorkBuddy · **未做完清单的 ⑦⑧ 复核：⑦ 早就做完了，⑧ 的「不做」被实测推翻**

- **本条目不是一个版本**：没有新增功能、没有改业务代码、`APP_VERSION` / `API_VERSION` 都没动。
  只做两件事 —— **核对一项说的「未做完」到底还在不在**，以及**把一项靠估计做的决定拉回实测**。
- **⑦「`detect_question_type` 4 条死正则」= 已于 V11.61 完成**（那时标题就叫
  「4 条 `.*` 死配置必须真的能命中（判据换成「最具体者胜」）」）。
  当时不只是把 4 条正则修活：判据从「子串 + 第一个命中」改成 **`re.search` + 匹配跨度最长者胜**，
  24 条无争议样本错判 **7 → 1**，两条配置语义化（`给我.*句` → `句子`；
  `什么意思.*上下文` → 双向）。实测复核：`tests/check_question_type.py` **59 项仍全绿**。
  → **「未做完清单」里的 ⑦ 是过期条目**（清单里还有「⑥ `--xxx-db off`」等，本条目未逐项复核）。
- **⑧「T10 第 9 项 程度级阶」= 2026-10-19 判过「不做」，但那条第 ① 理由自己写着「未下载实测，属估计」**。
  一个估计撑起来的「不做」，被推翻就白省了一个版本 —— 所以这次把数据真拉下来（14 MB，不进仓库，
  11 秒量完），新增 `tests/measure_degree_scale_verdict.py`（只读，六节）。
  量出来的事：

  | 量什么 | 文档原话（估计） | 实测 |
  |---|---|---|
  | 数据规模 | 「939 对，去重后几百」 | **187 条链 / 649 行 / 447 个独立词形**（有序词对 755） |
  | 主库可展示 | 72/72（抽样 11 个维度） | **447 / 447（100%）**，需归一化的 **0** 个 |
  | 覆盖率 | 「千分之零点几」 | 均分 141 万词形 **0.032%** / **按使用频率加权 3.772%** |
  | 常见词命中 | — | top-1000 词里 **73 个（7.3%）**、top-5000 里 227 个 |
  | 已有 synonym | 「synonym 已表达同族」 | **411 / 447（92%）**，同义词数中位 7 —— 这条成立 |

- **最关键的一个数不是「447」，是分母**：同一份数据，均分于 1,412,855 个词形是 **0.03%**，
  按使用频率加权是 **3.77%** —— **差 100 倍**。文档原来用的是前者，等于假设「用户从 141 万词形里
  均匀抽词」；而真实查词分布下，查 `big` 的概率远大于查 `abligurition`。
  这是本项目第二次「分母选错，结论反转」（第一次是翻译记忆的「重复率 ≠ 缓存命中率」）。
- **唯一会改变实现方式的结构性发现：三套源是 half-scale，不能按「词对并集」合并。**
  demelo 87 条里 **28 条连文件名两端都不在**（`alarming-unalarming` 里只有 scary/terrifying/sinister），
  且**同名文件在不同源里是不同的一半**（`beautiful-ugly`：demelo 给正面的
  `gorgeous < beautiful / pretty / attractive`，wilkinson 给负面的 `ugly < hideous`）。
  「合并去重」会造出标注者从没排过的顺序 —— 实测跨链方向相反 **12 对（1.6%）**，
  `beautiful / gorgeous / pretty` 恰在其中（正是用户最可能查的词）。
  → **落地硬约束：一条链只在一页内展示，永不跨链合并**；这样 12 对矛盾自动消失。
- **结论改了，但只改到「极便宜版」**：从「不做（终态）」改为
  **「值得做 §16.6 的极便宜静态版」** —— 静态 `degree_scales.json` + `/api/word/<w>` 一个可选字段
  + 前端一行，**不建库、不加查询层、不进 `db_switch`**，一版内可收。
  与 ⑪ 跨语言对应的性价比对照也写进了路线图 §16.7（⑪ 加权覆盖 9.38% / top-1000 词 83.3%，
  但成本明显更大）—— **顺序由用户点名，文档不替用户排序**。
- 文档落点：`docs/RELATION_ROADMAP.md` **新增 §16.7**（六小节 + 结论表 + 复现命令）、
  §16.4 第 ① 条加订正指针、§2 判定表「程度/级阶」整行改写；
  `docs/DEGREE_SCALE_RESEARCH.md` §4 补全量实测（447/447）并纠正「939 对」的口径；
  本文件 T10 标题下加复核注记。
- **未做**：不建议的边界没动 —— ① 词形归一化实测「0 个需要」，所以 §16.6 里那条先量归一化命中率的
  前置门槛**已被满足**；② 但 2 档链占 19%（信息量≈一个 synonym）、92% 的词已有 synonym，
  「凭什么这么排」的解释成本仍在，落地时前端文案必须点名来源与「仅链内有序」。

### 2026-10-20 · WorkBuddy · **V11.71 跨语言对应：把「借自 新拉丁语 biologia」这行字做出来**

- **T10 第 11 项**。关系数据早就在库里（`etymology_templates` 的 `inh` / `bor` / `cal` / `der` / `cog`），
  但**从来没有任何一处在显示它** —— 界面上只有整段英文 `etymology_text`。
  这一版做的是一行中文：`借自 新拉丁语 biologia`、`同源 希腊语 βιολογία · 法语 biologie`。
  **难的不是判定关系，是语言名从哪来。**
- **先量：两条词源数据在行级完全不重叠**（`tests/measure_origin_line.py`，只读，8 节）：

  | 分支 | 数据藏在哪 | 词形数 |
  |---|---|---|
  | 模板链 | `source='kaikki'` 的 `etymology_detail.etymology_templates` | **77,227** |
  | 语言字段 | `source='etymology_db'` 的 `origin_language` / `origin_forms` | **66,914** |
  | 并集 | —— | **154,729** |

  可展示 **125,704 / 154,729 = 81.24%**，前 1000 常用词 **83.2–83.6%**。
- **语言名从 `expansion` 里切，不能靠码表**：模板里有 **23,342 个不同的语言代码**
  （`en` / `la` / `sa` / `ira-pro`…），手写码表不可能覆盖。三条都是量出来的：
  ① **按结尾切不行** —— 「去掉结尾词形，剩下就是语言名」只有 **36–71%**：
  印地语 / 意第绪语 / 哥特语 / 阿维斯陀语带转写括号，结尾根本不是词形；
  改成「定位已知词形、它前面那段就是语言名」→ **98.48%**。
  ② **必须卡词边界** —— 直接 `find(term)` 会被短词咬掉半个语言名
  （`Alemannic German` 的 `a` → `A`、`West Frisian` 的 `is` → `West Fr`），
  错的**全是最常见的短词** `a` / `an` / `is` / `on`。
  ③ **白名单要排在「像前缀就拒绝」之前** —— 否则 `German`（`German Low German` 的前缀）、
  `Malay`（`Malayalam`）、`Norwegian`（`Norwegian Nynorsk`）三个**真语言**被自己的守卫误杀，
  `tea` 的同源行直接消失。
- **三条被实测改掉的初判**：
  ① **`language_chain` 不上线** —— 文档那张表暗示它是年代顺序，实测 `school` 是
  Proto-West Germanic → Proto-Indo-European（倒着）、`email` 十项乱序；而且它只比「直接来源」
  多 **1.5 pp**，不值这个错。
  ② **`origin_language == 'English'` 必须丢** —— 占该分支 **40.7%**，不丢就显示「派生自 英语 -y」。
  ③ **名字里 5.3% 带英文样板词**（`Borrowed from ` / `Learned borrowing from `…），
  按**最长前缀优先 + 不分大小写**剥掉；`doublet` / `af` / `etymon` 三种模板**整类排除**
  （`doublet` 的 `args["2"]` 是**词**不是语言，例如 `code=pica`）。
  另有一处静默错位：**`cog` 的参数位置与 `inh` / `bor` 不同** —— `cog` 是 `{1: 对方语言, 2: 词}`，
  其余是 `{1: 本语言, 2: 源语言, 3: 词}`；用同一套取值，「语言」会变成词、整条被丢。
- **规则（实现里只有这几条）**：直接来源按 **继承 > 借自 > 仿译 > 派生** 取第一条命中，都没有才落到
  `etymology_db` 的语言字段（记作**派生**）；同源最多 **3** 个、按语言去重、**无词形的丢**；
  中文串**在后端拼好**（`direct_text` / `cognate_text`），前端**零映射表**（铁律 12）；
  **有同源、无直接来源照样出同源行**；字段叫 `metadata.origin`，**故意不叫** `etymology_detail`
  —— 后者会被 V11.62 的载荷守卫当成「白传又回来了」。实现是纯函数模块
  `web_service/etymology_origin.py`（**无 `sqlite3`、无写**）。
- **真服务实测（5099）**：

  ```
  dictionary   继承 中古英语 dixionare
  free         继承 中古英语 fre        | 同源 苏格兰语 fre · 北弗里西亚语 frai · 萨特兰弗里西亚语 fräi
  biology      借自 新拉丁语 biologia   | 同源 希腊语 βιολογία · 法语 biologie
  robot        借自 捷克语 robot
  tea          借自 荷兰语 thee         | 同源 马来语 teh
  computer     （无 —— 该词模板里既无直接来源也无同源，不硬凑）
  ```

  三个短词陷阱 `a` / `is` / `on` 现在都正确落到 `中古英语`。
- **代价**：载荷 **≈94 B/词**（中位 87 / p95 147 / 最大 326）；`build_origin` 中位 **0.54–0.66 ms**，
  约占一条 120 ms 响应的 **0.5%**；中文译名表 ~120 条覆盖前 1000 词显示次数 **99.3%**，
  剩下 **15 / 2,234 = 0.7%** 是真正罕见的语言（古亚美尼亚语 / 古威尔士语 / 原始布立吞语…），
  **显示英文名，不猜**。
- ⚠️ **四个坑（三个是「守卫自己骗自己」）**：
  ① **守卫崩了 ≠ 守卫生效**：`o['cognates']` 在解析器**合法**返回 `None` 时抛 `TypeError`、
  `html.index()` 在 `<script>` 被删时抛 `ValueError` —— 退出码都是 1，但**没有命中预期断言**，
  假绿驱动器只会报 MISS。改成 `ok(o is not None, …)` / `find()` + 显式 `>= 0`。
  ② **两条「改坏」本身是错的**：C 把 `low = n.lower()` 改成 `low = n`，同时弄坏两个用例，
  §2.1 先红、§2.3 保持绿；D 把长度检查设成 `if False`，可前缀检查仍然挡住 `E`。
  ③ **夹具掩盖了规则**：同源夹具里「无词形」那条排在最后，被 `MAX_COGNATES = 3` 截断，
  「丢掉无词形条目」**一次都没被跑到**（与 V11.70 的假绿 B 同一类）→ 挪到第一位。
  ④ **`plausible_lang_name` 误杀真语言**（即上面第 ③ 条语言名规则）。
- 验证：`check_origin_line.py`（新，**8 节 / 101 项**）全绿，§4 钉的是**真库真词的逐字字符串**；
  假绿 `_falsify_v1171` **20/20 + 反向 1/1** 全 HIT（md5 逐字还原）；
  无头回归新增**第 33 节 5 项**（层级 / 缺字段 / 只有同源 / 形状鲁棒 / 模板锚点）；
  回归 **31 套 rc=0**（`test_vocabulary_db.py` 的 `ModuleNotFoundError` 是 V10.104.22 起的历史遗留，
  `test_derivation_index.py` 等三个 rc=2 是无参数必然退出的 CLI 脚本，都与本版无关）；
  23 个 JS `node --check` 全过。
- 顺手：`tests/ctx_peer_contract.json` 的 `hub_baseline` **175 → 176**（`origin-module.js` 多读一处
  `wordInfo` 核心 ref，属人工复核后的正常增长，不是静默膨胀）。
- 版本号：`API_VERSION` = `APP_VERSION` = **V11.71**（第三十七次）；规模
  **82,578 → 84,751（+2,173）**，其中 **+366 不属于本版**（无版本号评估提交 `9b70e4d` 的
  `measure_degree_scale_verdict.py`），**本版自身 +1,807** = `web_service` **+470** /
  `tests` **+1,245** / 前端 **+92**；`verify_frontend_headless.js` **+72 不计入口径**（`.js`）。
  新增铁律 **50**。
- **本地已提交、未推送。**

### 2026-10-20 14:4x · WorkBuddy · **V11.72 小库开关的最后一个：词族 / 单词本也走三态，`off` 只剩一处判据**

**做了什么**：清单第 ⑥ 项「`--xxx-db off` 必须真的关得掉」。V11.60 已经做过一轮（6 个查询源），
所以开工第一件事是**核对这一项还剩多少** —— 卡片上的括注「（六/七个小库）」**本身就是答案**。

**先量**（新增 `tests/measure_db_switch_gaps.py`，六节，只读）：

| 量什么 | 开工前 | 收尾 |
|---|---|---|
| 唯一实现之外自己比较 `'off'` 的**表达式**（AST 口径） | **4 处** | **0** |
| 没走 `db_switch.resolve()` 的开关 | **2 / 9** | **0 / 9** |
| `--user-db off` 之后 **500** 的路由 | **2 / 6** | **0 / 6** |
| `--family-db off` 之后 `/status` 的 `db` | **字符串 `'off'`** | `null` |
| `--wordfreq-db off` 之后词族仍报「词频可用」 | **是（289,023 行）** | **否** |
| `web_api.py` 里手抄的默认库路径 | **3 处** | **0** |

**最难看的一条是「半关 + 谎报」**：`--wordfreq-db off` 之后主接口确实关了，但词族的
`/api/word-family/status` 仍报 `zipf_available: true` + `zipf_words: 289023` ——
因为 `zpath = _ZIPF_DB or _default_zipf_db()` 把「关闭」变回了默认路径。
同一个毛病三处（`/status`、`_zipf_map`、`_make_signals`），**只改一处会剩下两处静默**。

**改法**：
- `db_switch.py` 新增 `is_closed()` —— 「关闭」的唯一判据（`None` / `False` / `OFF`）。
  `ai_helper.extra_path()` 原来自己写了 `v is None or v is False or v == 'off'`，是全项目第四处。
- `word_family.py` 三个路径换 `DbPath`；新增 `main_db_path()` / `family_db_path()` /
  `zipf_db_path()` / `default_family_db()`；`_zipf_map()` 关闭时**直接返回空表**；
  `_make_signals()` 报 `reason: db-off`，排序说明写「当代词频已关闭」而不是「未构建」。
- `vocab_sync.py` `_DB_PATH` → `DbPath` + `db_path()` + `_require_db()`：
  4 条数据路由 **503 + `reason: db-off`**（以前是 500），`/api/vocab/status` 多出 `reason` / `db`。
- `web_api.py` 9 个 `--*-db` 全部 `resolve()` 并存进**具名变量**，`EXTRA_DB_FOR_AI`
  直接读这些变量（以前**又调了一次 `resolve()`**，两处结果一样只是巧合）；
  删掉最后 3 份手抄默认路径（铁律 1）。

**三条自我纠错**（都是我自己写错的）：
1. **判据写粗造假红**：量测把「崩」判成 `status_code >= 500`，于是修完之后 4 条 **503**
   也被算成崩 —— 修好的版本（4 崩）看起来比修前（2 崩）**更糟**。503 是带 `reason` 的降级，
   正是要的样子；判据必须是 `== 500`。
2. **三态里 `None` 不是「关闭」**：`set(None)` 是「恢复默认」。量测拿 `None` 去测「关闭」，
   于是打开的是**默认库** `data/vocab_user.db` —— 真写进去一条探针用户。
   已 `DELETE` + 逐表 `COUNT` 复核为 0。**量测脚本也会写生产库**（V11.68 那条的第二个入口）。
3. **`DbPath(None)` 让「未设置」等于「关闭」**：`_FAMILY_DB` 改成 `DbPath(None)` 之后，
   「没传 `--family-db`」从「用默认库」变成「关掉」—— 真服务启动日志从「已启用 7/7」
   掉到 6/7 才发现。修法：库模块保持「未设置 = 没配」，`web_api` 明确写
   「没传 → `default_family_db()`」。

**改坏检验留下了一个 `off` 库**（A 项把 `DbPath.path()` 的关闭分支改成 `if False`）：
`path()` 返回字符串 `'off'` → `sqlite3.connect('off')` **在工作目录建了一个 45 KB 的 `off` 文件**，
里面是完整的 `vocab_users` / `vocab_decks` 表。**这个 bug 不报错，只是悄悄换个地方写** ——
V11.60 的守卫注释里写过「不然它会去开一个叫 off 的文件」，本版是**实测到了**。

**验证**：`check_db_switch` **74 → 97 项**（§11 新增行为断言：关掉之后 6 条路由 0 个 500、
`status` 说 `db-off`、给真库回 200；§9 重写成「已知未修已清零」；§8 的开关数改成
**从 argparse 数出来并钉死 9**）、`_falsify_v1172` **11/11 + 反向 1/1**（md5 逐字还原）、
35 套跑一遍 **31 套 rc=0**（4 个非零全是老问题）、无头前端通过。

**版本**：`API_VERSION` = `APP_VERSION` = **V11.72**（第三十八次）；规模
**84,751 → 85,563（+812）** = `web_service` +180 / `tests` +632 / 前端 +0。
**本地已提交、未推送。** 清单上只剩 ⑧（T10 程度级阶，只做极便宜静态版）与
⑩（T4② 移动端，用户已搁置）。

### 2026-10-20 15:2x · WorkBuddy · **T10 第 9 项「程度级阶」落地（V11.73，清单最后一条功能项）**

**做了什么**：`big` 的词条页多一行方向 —— `sizeable › [big] / large › huge › colossal`。
主库早就能用 `synonym` 说「谁和谁同族」，这个库补的是**谁排在谁上面**。

**为什么现在才做**：这条被**判过两次「不做」**（2026-10-19 三轮调研 + 12 个平台搜索），
但那个判断的第 ① 条理由自己写着「未下载实测，属估计」。无版本号的评估提交 `9b70e4d`
把 14 MB 数据真拉下来量，三条推翻：规模 **187 条 scale / 557 档 / 447 个独立词形**
（不是「几百对」）、可展示 **447 / 447 = 100%**（每个词都能在主库点进去、都有非空释义）、
词频加权口径下真实查词有 **3.77%** 会碰到（「均分于 141 万词形」那个 0.03% 是错的分母）。
于是按「**便宜的静态版**」落地 —— 四条自我限制写在模块头注释里：不做推断 / 不合并三源 /
不喂 AI / 不做归一化。

**建库前量清六个取舍**（`tests/measure_degree_scale_build.py` 七节，只读）：

| 取舍 | 实测 | 结论 |
|---|---|---|
| 极名能不能当标签 | 文件名能推 **187/187**，极词真在链里 **139/187（74.3%）** | **不用**，改说「链的两端」 |
| 极词在链里的位置 | 0 档 48 / 末档 45 / 中间 46 | 「极词在最前」也不成立 |
| 档位顺序能不能当依据 | `rank` 连续 `0..n-1` **187/187** | **能**（数据自身的排序） |
| 要不要归一化 | 447 词形：纯字母 444 + 连字符 3，大小写混用 0 | **不需要** |
| 一个词落几条链 | 单链 318 / 2 条 82 / 3 条 32，`fine` 最多 **9** | 上限 **3**（盖 96.6%） |
| 短链筛不筛 | 2 档 **62 条（33.2%）** | **不筛** |

**最关键的取舍**：文件名 `XXbig-little` / `big-littleXX` 看着能推「这一极」，
但只有 **74.3%** 能佐证（`XXcomprehensive-incomprehensive` 的成员是 `thorough / complete / …`，
本来就不含那个词）。所以 `pole` 只留库内溯源、**不下发接口**；界面上说「这条链的两端是什么」
—— 那是数据本身给的。这条写成了**铁律 52**。

**落地**：`data_processing/build_degree_scale.py`（**默认干跑**，`--apply` 才落盘；
写完自检「库里的数 == 解析的数」，不一致就删库退出）→ `data/degree_scale.db`（**84 KB**：
`meta` / `scales` 187 / `members` 649，**主库一条没动**）→ `web_service/degree_scale.py`
（三态 `DbPath`，`--degree-scale-db off` 真能关；`SOURCE_LABELS` / `第 N 档 / 共 M 档` /
`另有 N 条` **全在后端拼**）→ `metadata.degree_scale`（**只在 metadata 下**，顶层不许有第二份；
无数据时字段**整块不出现**）+ `/api/degree-scale/status` + `degree-scale-module.js` 85 行
+ 模板 32 行 + 样式 72 行。**界面边界**：库只覆盖 **447 个词形 = 主库 0.03%**，
**看不到面板是常态**，启动日志与 `/status` 都能查到原因。

**三次自我纠错**：
1. 假绿第一版把「`CHAIN_LIMIT` 3 → 5」当缺陷 → **MISS**：守卫**故意不硬编码**这个数
   （读模块常量）。改常数是**调参不是缺陷**；真缺陷是「写了上限但不执行」（摘掉 `LIMIT` 子句）。
2. 「排序降序 → 升序」也 **MISS**：`get_chains('fine')` 默认只回 3 条，而那 3 条档位数
   **恰好相同**，升序降序都对得上 —— 判据完全空转（红的是 §3 的链形状）。改成 `limit=50`
   取全部 9 条再判方向才抓住。
3. 契约检查真拦了一次：新模块第一版调了 `ctx.switchTab('word')`，
   `check_ctx_contract` 立刻报「新增依赖 switchTab（提供者 `ai-module.js`）」——
   这一块只出现在词条页，用户本来就站在 word 页，那行本来就不需要。去掉后依赖面 0 增长。

**顺手修了一处会漏网的守卫缺陷**：`check_db_switch` 数开关的正则写的是
`add_argument\('--([a-z_]+-db)'`，而 `--degree-scale-db` **带连字符** —— 它数出来只有 9 个，
于是先报「开关数 9（应为 9）」**假绿**、再报「`resolve()` 10 次对 9 个」**假红**。
字符类补上 `-` 之后 **97/97 通过**。这张网的意义正是「新增开关必须接上三态」，
漏一个字符就等于整张网都不管用。

**验证**：`check_degree_scale` **8 节 / 76 项**（真实库形状**独立复算**、`big` 那条链**逐字**钉住
`big < large < huge < enormous < gigantic`、三态 `off`/`db-missing`/`set(None)`、载荷层级、
铁律 12 反查）；`_falsify_v1173` **14/14 + 反向 1/1**（md5 逐字还原）；
无头前端 **34 节**通过（新增第 34 节 7 项）；`hub_baseline` **176 → 179**；
回归 **36 套 / 32 套 rc=0**（4 个非零全是老问题）。

**版本**：`API_VERSION` = `APP_VERSION` = **V11.73**（第三十九次）；规模
**85,563 → 87,108（+1,545）** = `data_processing` +288 / `web_service` +278 / `tests` +785 / 前端 +194。
**本地已提交、未推送。** 清单上只剩 ⑩（T4② 移动端，用户已搁置）。

### 2026-10-20 16:0x · WorkBuddy · **清单第 ⑦ 项复核：4 条死正则早在 V11.61 就修完了 —— 顺手把「今天还有没有」做成能重问的审计**

- **这不是一个版本**：没有新增功能、`web_service/` 一行没动、`APP_VERSION` / `API_VERSION`
  都没动（规模 87,108 → 87,583，+475 全在 `tests/`）。
- **起因**：用户点名「把清单第 ⑦ 项、4 条死正则清理一下」。**它已经做完了** —— V11.61 就是那一版
  （标题「4 条 `.*` 死配置必须真的能命中（判据换成「最具体者胜」）」）。用户会以为它还在，
  是因为我上一轮转述了 V11.51 时期的一行「**已知未修（本版没动）**：…4 条死正则」——
  那是**当时的快照**，日志又是 append-only，于是一直躺着等人重读一遍（同一天早些的复核条目
  其实已经写了「⑦ 是过期条目」，没人再读）。
- **给证据，不靠文档**：
  · `check_question_type.py` **59 项仍全绿**；
  · 4 条里 3 个模式现在的形态：`讲一下.*故事` / `给我.*故事` /
    `(?:什么意思.*上下文|上下文.*什么意思)`（第 4 条已按语义改成 `句子`，不再是正则）；
  · **「能编译」不算活**，要看「删掉它，判定会不会变」：
    - `给我讲个故事说说构词法` → `etymology_story`（摘掉 `给我.*故事` → **morphology**）
    - `讲一下这个故事里的构词法` → `etymology_story`（摘掉 → **morphology**）
    - `take 在上下文中是什么意思` / `take 在这个上下文里什么意思` → `wsd`
      （摘掉双向交替 → **definition**）
    - `给我几个 take 的句子` → `example`（摘掉 `句子` → **general**，即 V11.61 把 `给我.*句`
      语义化的那一条）
    四条都是**负载路径**：换回旧的「子串 + 第一个命中」判据，这四句会分别判成
    morphology / morphology / definition / general。
- **顺手建了一张能重问的网**：`tests/measure_dead_regex.py`（只读，四节）
  · §1 AST 清点生产代码：`web_service/` **23 个 .py**，可解析的正则使用点 **17 处 / 17 个模式**
    （另 2 处首参是变量，未展开）；grep 数到 19 处，差额正是这 2 处。
  · §2 **可证明的死**：编译失败 / 空字符类 `[^\s\S]` / `\A` `\Z` 位置非法 → **0 条**。
    只放可证明的，**不放「语料里没命中」**（那叫覆盖率低，不叫死）。
  · §3 关键词表：**80 条 / 46 条语料**（中英各半）→ 独立复算与 `detect_question_type`
    **0 处分歧**；「从不胜出」**40 条**（多是被同类型更长的关键词先赢走，**0 次 ≠ 死**）；
    同类型包含 **9 组**（`词源故事 ⊆ 故事`、`词根词缀 ⊆ 词根`…）→ **不删**：它们唯一的作用是
    让本类型在**跨类型比跨度**时赢下更长的片段，删掉是行为变更不是清理；落到 `general` 的
    提问 **2 条**（`what are the derivatives of take` / `what does take mean`）——
    那是**覆盖洞**，与「正则死了」是两件事。
  · §4 检测器自检：3 条真死 + 2 条活，**5/5 判对**（否则「0 条死正则」这个结论毫无意义）。
- **本版唯一的真发现是我自己脚本的缺陷**：第一版 `ok()` 只 `print` 不累计，三条改坏
  **红着退出 0** —— 人眼看是红的、`&&` 链看是绿的（假绿）。已改成 `main()` 返回退出码；
  `tests/_falsify_dead_regex.py` **3/3 HIT**（A 编译失败也判「不是死的」/ B 空字符类清单少一项 /
  C 复算改成「跨度最短者胜」），md5 逐字还原。
- **顺手订正的过时状态**：§0 状态表 `HEAD` 格还写着「当前主线 **V11.63**」并挂了一整串逐版摘要
  （已落后 10 个版本，且与上面「0. 当前状态」重复）→ 只留最近三条 + 一句
  「4 条死配置已于 V11.61 修完，别拿旧日志当现状」。
- **没动的东西**：任何关键词、任何正则、任何业务代码。9 组同类型包含留着（要删得先有
  「跨类型比跨度」的替代方案）；两条覆盖洞（`mean` / `derivatives`）留给下一张卡点名。

### 2026-10-20 16:4x · WorkBuddy · **两个英文覆盖洞修掉（V11.74）—— 用户点名「先修这个，然后推」**

**背景**：上一笔无版本号的审计（`ecede43`）量出 46 条语料里有 **2 条一个关键词都不命中**，
整条落到 `general`。当时那句「两条覆盖洞留给下一版」就是本版。

**根因不是「正则死了」**：`derive` **不是** `derivatives` 的子串（`derive` vs `deriv-a-tive`）、
`meaning` **也不是** `mean` 的超串（方向反了）。两条都不在原表里，也都不在任何正则里。

**为什么不能加裸词**：判据是「匹配跨度最长者胜」，英文关键词本身可能就是用户要查的词。
`tests/measure_question_type_gaps.py`（三节，只读）量了 7 个候选：

| 候选 | 修洞 | 抢走 14 条「查询词就是关键词」探针 | 压掉 wsd | 长说法 |
|---|---|---|---|---|
| 裸 `mean` | ✅ | **6** | 0 | 2/2 |
| 裸 `derivative` | ✅ | **5** | 0 | — |
| 裸 `deriv` | ✅ | 4 | 0 | — |
| `does \w+ mean` | ✅ | 0 | 0 | **1/2** |
| `does .* mean`（不锚定） | ✅ | 0 | **1** | 2/2 |
| **`does .+ mean[^\w]*$`** | ✅ | **0** | **0** | **2/2** |
| **`derivatives? of`** | ✅ | **0** | — | — |

`$` 是量出来的：`what does the word take mean in this sentence` 里 `does .* mean` 跨度
**23** > `in this sentence` 的 **16**，不锚定就把 wsd 那类提问整类吃掉。

**结果**：两个洞 + 长说法全收下；**46 条主语料在两个洞之外 0 翻面**；14 条探针 0 抢走；
4 条「带上下文」仍是 wsd；**独立**审计 `measure_dead_regex` §3.4 从 **2/46 → 0/46**。

**守卫两处收紧**：§4.4 从「≤ 4 条」改成**精确集合**（正好 5 条，多一条少一条都红）；
新增 §11 共 12 项（洞判对 / 不许退回裸词 / 探针 0 抢走 / wsd 0 压掉 / 跨度 14 / 有后半句不命中）。

**两处自我纠错（都是守卫自己假绿）**：
① §11.6 第一版把正则**字面量抄进脚本**，把配置改成不带 `$` 时它**照样绿** —— 测的是脚本里的字符串，
不是配置；改成从 `helper._question_patterns` 取**实际在用的那条**。
② 按 `'mean' in 模式` 找那条正则，而 `meaning` 里也有 `mean` → 命中 2 条、误报；改成按「含元字符」筛。
连带把假绿 C 项从 **MISS** 改成 HIT：第一版 MISS 是因为改正则必然也动了 `EXPECTED_META`，
**§4.4 抢先红了**，看着像「抓住了」，其实 §11.8 的效力没被证明。现在 C 项**同时**改集合钉。
> **要证明某条断言有独立效力，就得让其它断言都闭嘴。**

**验证**：`check_question_type` **71/71**（10 节 → 11 节）、`_falsify_v1174` **6 正向 + 1 反向全 HIT**
（反向是「同类型内调换顺序必须仍绿」）、md5 逐字还原；`measure_dead_regex` / `measure_question_type` /
`_falsify_v1161` 三个旧脚本复跑仍 exit 0。

**没做什么**：不扩关键词表（没顺手加 `释义` / `派生`）；**不修第三个缺口**
（`what does take mean 在这个上下文里` 中英混写，今天仍判 general，已钉在守卫 §7.4）；
**前端一行没动**。

**版本**：`API_VERSION` = `APP_VERSION` = **V11.74**（自 V11.19 起第四十次）；
规模 **87,583 → 88,237（+654）** = `web_service` +16 / `tests` +638。

### 2026-10-20 17:5x · WorkBuddy · **最后三个覆盖洞（V11.75）—— 用户点名「剩下一点点问题」**

**先做的事**：用户说「先把代码推到仓库」，核对发现远端已是 `5e50b5d`（V11.74），
`--left-right --count` = `0 0`、两端同哈希、工作区 0 —— **没有可推的东西**，直接进正题。

**三个洞**（前两版一直如实钉在守卫 §7.1 / §7.4，从没假装修好）：

| 洞 | 提问 | 以前 | 根因 |
|---|---|---|---|
| H1 | `这个词来自哪里` | `general` | 表里只有 `来源`/`由来`/`词源`，**没有 `来自`** |
| H2 | `what does take mean 在这个上下文里` | `general` | 中英混写：`mean` 与中文上下文词**绑不到一起** |
| H3 | `what does take mean in this context` | `general` | 英文只有 `in this sentence` |

**为什么不能加裸词**（`tests/measure_question_type_gaps2.py`，三节，54 语料 / 9 探针）：

| 候选 | 修洞 | 抢探针 | 洞外翻面 |
|---|---|---|---|
| 裸 `来自` | ✅ | **1**（`来自 的意思是什么` → etymology） | 0 |
| `来自(?:哪里\|哪儿\|什么\|哪个)` | ✅ | 0 | **1**（`这个例句来自哪里` example→etymology） |
| **`来自(?!\s*的)` / `借自(?!\s*的)`** | ✅ | **0** | **0** |
| 裸 `在这个上下文里` | ✅ | 0 | **1**（`用 take 在这个上下文里造个句子` example→wsd） |
| 裸 `in this context` | ✅ | 0 | **1**（`how do i use take in this context` general→wsd） |
| **两条「mean 与上下文词绑定」的结构正则** | ✅ | **0** | **0** |

两条设计：`(?!\s*的)` 挡「**话题在前**」的形状（`来自 的意思是什么` 里 `来自` 是被查的词）；
「绑定 mean」挡「**没有 mean 的上下文提问**」（`造句` 那条完全不含 mean，所以不受影响）。

**顺带发现的同类 bug**：我第一版写 `come from`，量的时候发现 `this word comes from where`
仍是 `general` —— `come from` **不是** `comes from` 的子串。和 V11.74 的 `derive` vs
`derivatives` 是**同一个毛病**，改成 `\bcomes? from`。

**验证**：三个洞全修；同族 9 条全对；54 条语料**洞外 0 翻面**；9 条探针 **0 抢走**；
8 条相邻类型全保；**真实服务 5098 端到端 5 条**（`来自哪里`→etymology、中英/英文上下文→wsd、
`造句`→example、`来自 的意思`→definition）。守卫 **89 项**（新增 §12 共 18 项，§7 改成
「如实报还剩 3 条没修」：`从哪来的` / `在上下文里` / `mean here`），
假绿 `_falsify_v1175` **6 正向 + 1 反向全 HIT**，md5 逐字还原；回归 **36 套 / 32 rc=0**（4 个已知：`test_vocabulary_db` 缺模块、三个 index 脚本要 `--index-dir`），`check_ai_context` 单独重跑 **725/725**。

**本版最该记的事（新坑）**：把几个假绿脚本放进 `for f in ...; do ...; done` 批量跑，
跑到 `_falsify_v1161.py` 时被 SIGTERM 杀掉 —— 它正处在「**已改坏、还没还原**」的窗口里，
于是生产代码里的 `if span > best_span` 被留成了 `if best_type is None`（第一个命中胜出）。
**`SIGTERM` 默认立刻终止，`finally` 不会跑。** 发现方式很偶然：改完关键词后量测报
`what is the history of this word` → `etymology_story`，而这条在 V11.61 就修好了。
已逐字还原；`_falsify_v1175.py` 装了 `_emergency_restore`；AGENTS 坑表补三行
（批量跑会写回源码的脚本 / 量测脚本基线过期 / 改带框线的行别整行 replace）。
**守卫 §1.4 本来就守这条 —— 不是守卫没看出来，是流程把改坏留在了工作区。**

**顺手订正**：README 四处过时计数（`21 个模块` → **23**、`九个运行期库` → **十个**、两处
`9 个独立小库`）；`measure_question_type_gaps.py` 与 `_falsify_v1174.py` 的条数钉跟着更新
（82 → 92），并把前者的基线改成「现表减去 V11.74 加的两条」（否则洞修好后它自己会红）。

**版本**：`API_VERSION` = `APP_VERSION` = **V11.75**（自 V11.19 起第四十一次）；
规模 **88,237 → 88,953（+716）** = `web_service` +19 / `tests` +697。

### 2026-10-20 20:25 · WorkBuddy · **四个静默缺陷收口（V11.76）—— 用户「把我们先发现的这些问题进行修正吧」**

**结论**：这一版修的不是功能，是**四个都不会报错的缺陷**。它们是在追
「`data/vocabulary.db` 为什么是 0 字节」这条线索上串出来的，共同点是「静默」：

| # | 缺陷 | 静默的方式 |
|---|---|---|
| 1 | `--db` 只查「传没传」，连接是 `sqlite3.connect` 的 **create 模式** | 路径写错 → 静默造 0 字节空库 → 服务照常启动 → 第一条查询才 500 |
| 2 | `--host` 默认 **`0.0.0.0`** | 装到家机 = 把**无鉴权**的 4.2 GB 词库 API 挂到局域网 |
| 3 | `--api-key` 自 V11.1 起**空转** | 传了就报 `api_key_configured=true`，其实什么也没配 |
| 4 | 日志目录 `'logs'`（**CWD 相对**） | 从 `web_service/` 起服务，日志写进 `web_service/logs/` |

**改动**
- 新增 `web_service/db_guard.py`（124 行）：`connect_ro()` 用 `file:` URI + `mode=ro` 只读打开
  （`Path.as_uri()` 做百分号编码，含空格/中文的路径不会撑坏 URI）；`validate()` **五道闸门**
  （存在 / 非 0 字节 / 是 SQLite / 有 `words` 表 / 行数 > 0），失败原因**互不相同**。
- `web_api.get_db()` 与 `AIHelper.get_db_connection()` 都改走 `db_guard`；`main()` 在
  `parse_args()` 之后立刻校验，不过就 `print(fail_message)` + `sys.exit(2)`。
- `--host` 默认 `0.0.0.0` → `127.0.0.1`；**删掉** `--api-key`；`/api/ai/status` 的
  `api_key_configured` 换成 `auth_required: false`；日志目录改 `DEFAULT_LOG_DIR`（项目根绝对路径），
  `setup_logging` 签名默认 `None`。
- 旧路径清到只剩「注释里说明历史」：`build_vocabulary_db_multi.py` 的 `--db-path` 改**必填**、
  归档查询工具补 `os.path.exists` + 只读、`POSTGRESQL_SETUP.md` 3 处、`ai_usage.md` 加「已过期」
  横幅并重写、前端两处「AI 未启用」提示改成 Ollama 三步。

**验证**
- `tests/check_startup_guards.py` **9 节 33 项全绿**；其中 §2 是真起进程：坏库必须 `exit(2)`，
  且**不许把不存在的路径创建出来**（证明 create 模式真的关了）。
- `tests/_falsify_v1176.py` **7 个变异 7/7 HIT**（A 去掉 0 字节闸门 → §1.4；B 跳过 validate → §2.1；
  C 只读退回可写 → §3.1；D host 回 0.0.0.0 → §4.2；E 日志回 CWD 相对 → §5.3；F status 加回死字段 →
  §6.2；G 前端文案加回 `--api-key` → §7.1），md5 逐个还原、还原后守卫全绿。
- 回归：`check_question_type` **89** / `check_ai_context` **725** / `check_warmup` 51 /
  `check_db_switch` 97 / 前端无头 全绿；全量 37 套 **33 rc=0**，4 套非 0 仍是既有已知
  （3 个索引脚本缺 `--index-dir`、`test_vocabulary_db` 缺模块）。
- 真起服务：`/api/ai/status` 返回 `auth_required:false`（不再有 `api_key_configured`），
  日志写在 `<repo>\logs\`，横幅打印 `http://127.0.0.1:5097`。

**踩到的坑（已进 AGENTS 坑表）**
1. **「注释当代码」**：守卫第一版 §3.3/§3.4/§5.4 在源码文本里找子串，被 `get_db()` 的 docstring
   （里面正好写着「不再由 `sqlite3.connect` 的 create 模式…」）和 `setup_logging` 的 docstring 打红。
   改用 `tokenize` 抹注释/字符串 + `ast` 找真正的 `sqlite3.connect(` **调用**。
2. **`rm` 进回收站**：删 3.76 GiB 旧主库后 `df` 一点没变、`ls` 已看不到文件，实际是
   `F:\$RECYCLE.BIN` 多了 4.0 G → 必须显式清 `$I`/`$R` 成对条目（v2 格式路径从偏移 28 起）。

**版本**：`API_VERSION` = `APP_VERSION` = **V11.76**（自 V11.19 起第四十二次）；
规模 **88,953 → 89,699（+746）** = `web_service` **+176**（`db_guard.py` 124 新增）/
`tests` **+564** / `data_processing` +5 / 前端 js +1。

**数据侧**（同日、同一次会话，非本版代码改动）：删掉 `data/unified_db/vocabulary_v10_backup.db`
（4,036,964,352 B，md5 `a21cec0c043e204745db1d3c51ad515c`）与 `data/vocabulary.db`（0 B 空壳）——
删前做过全库比对：旧库 words **2,122,350 行在现役库 0 行找不到**、relations **4,639,059 行 0 行找不到**、
随机 3000 行逐字段 md5 **3000 一致**，即旧库是现役库的严格子集。F: 可用 14.98 → **18.74 GiB**。

**本地已提交、未推送。**

---

### 2026-10-20 20:55 · WorkBuddy · **路径收成一条出口（V11.77）—— 顺带补掉 V11.76 留的「装进 Program Files 就起不来」**

- **用户指令**：「按你的建议做一版……改完一版检测一版，检测完了你就推送，不用我确认。」
  → 本版按 `paths.py` 先行的建议执行（它是 Windows 打包的地基，也是 V11.76 那条副作用的补丁）。
- **量出来的底盘**：`abspath(__file__)` **13 个模块 19 处**；两处最坏的位置是
  `web_api.py` 的 `_SERVICE_DIR/_PROJECT_ROOT` 和 `word_family.py` 的 `main()`；
  另外 `FEEDBACK_FILE` 是纯 CWD 相对（`os.path.join('logs', 'feedback.jsonl')`）。
- **改法**：新增 `web_service/paths.py`（223 行，唯一实现）——
  `resource_root()` / `service_dir()` / `resource_path()` / `data_root()` / `data_path()` /
  `user_dir()` / `log_dir()` / `user_db()` / `describe()`；平台差异只在 `_platform_user_dir()` 一处；
  两个环境变量 `ETYMOLOGY_USER_DIR` / `ETYMOLOGY_DATA_DIR` **只在这个文件里认**，给相对值**直接报错**
  （否则 `abspath` 会按 CWD 补全，正是本版要消灭的那种不确定性）。
- **迁移规则三条**（`user_db(name, legacy=...)`）：只复制不删原件（可回滚）/ 目标已存在就不覆盖
  （用户可能真清空过）/ 0 字节老库不搬（否则等于把目标换成空壳）。
- **顺手收掉**：形态规则候选 5 → 2 条 —— 实测 3 条永远命中不了（全仓只有
  `rules/morpheme_variant_rules.json` 一份）、另 2 条是 CWD 相对；启动日志多打 `资源根` / `用户目录` 两行。
- **验证**：`check_paths` **8 节 40 项**全绿（含 §7 真起一次进程：日志出现在 `user_dir/logs`、
  仓库 `logs/` 一个新文件都没多、已有文件也没被改写）；`_falsify_v1177` **8 个变异 8/8 HIT**
  （每个都验「退出码翻转 + 打中指定 §编号 + md5 逐字节还原」，为此给守卫加了 `--only 1,6`）；
  `check_startup_guards` 33 / `check_question_type` 89 / `check_ai_context` 725 / `check_warmup` 51 /
  `check_db_switch` 97 / 前端无头 全绿；全量 **38 套 34 rc=0**，4 套非 0 仍是既有已知
  （3 个索引脚本缺 `--index-dir`、`test_vocabulary_db` 缺模块）。
- **真起服务**：日志 `%LOCALAPPDATA%\EtymologyRAG\logs\app_20261020.log`、
  单词本 `...\EtymologyRAG\vocab_user.db`、翻译记忆 `...\EtymologyRAG\translation_tm.db`
  （启动日志报「4 行 / 命中 6 次」，与迁移前逐字相同）；补充库 **7/7** 已接入、
  分类槽规则 `F:\\etymology-rag\\rules\\morpheme_variant_rules.json` 命中。
  11 个查询接口逐个探过：`/api/word/*` 且 `/collocations` `/wordnet` `/pron-us` `/reference`
  `/metadata` `/relations` `/cooccurrence` `/degree-scale/status` `/pron-us/status` `/wordnet/status` 全 200。
- **踩到的坑（已进 AGENTS 坑表）**
  1. **测试夹具自己踩被测逻辑的坑**：§5 要验「目标已存在不覆盖」，却先调 `user_db()`（它就是接管入口）
     再 `CREATE TABLE` → `table t already exists`。验「不覆盖」必须**先手工建目标**。
  2. **守卫自己会写用户目录**：`check_paths.py` 必须在 `import web_api` **之前**设好
     `ETYMOLOGY_USER_DIR` —— 晚一步就等于「跑一次守卫 = 改一次真实用户数据」。
- **版本**：`API_VERSION` = `APP_VERSION` = **V11.77**（自 V11.19 起第四十三次）；
  规模 **89,699 → 90,701（+1,002）** = `web_service` **+245**（`paths.py` 223 新增）/
  `tests` **+757**（`check_paths.py` 550 / `_falsify_v1177.py` 207）。**没有新库、没有新路由、没有新前端模块。**

### 2026-10-20 21:53 · WorkBuddy · **三种 AI 模式兼容（V11.78）—— 「有没有模型」从此是一个状态**

- **触发**：用户要求把「没 AI / 本地 AI / 在线 AI」三种模式做兼容，**做完先提醒他**，
  前端「AI 设置」按钮等他分析完交互再动。
- **以前的形状**：`ai_helper` 里散着 `requests.post('http://localhost:11434/api/chat')`，
  Ollama 没开就抛异常，接口压成 400 + 「装 Ollama」——
  对 `--ai off` 的用户是**纯误导**，而且他**根本没有办法**表达「我不要模型」。
- **新增 `web_service/ai/`（AI 后端唯一出口，不碰数据库、不碰 prompt）**：

  | 文件 | 关键内容 |
  |---|---|
  | `ai/config.py` | `MODES` / `MODE_OFF` / `DEFAULT_MODE='auto'`；`load_config()` **永不抛**；`save_config()` 原子写 + 非 Windows `chmod 0600`；**`apply_cli()` 是优先级的唯一实现** |
  | `ai/providers.py` | `OffProvider` / `LocalProvider` / `OnlineProvider`；`ProviderError`（8 种 reason）；`build_chain` / `resolve_chain`；`Resolution`；**真探针** + 10 s 缓存 |
  | `ai/__init__.py` | 门面，只 re-export |

- **三件容易做错、且做错了不报错的事**：
  1. **`default=None` 不是风格问题**：优先级是 CLI > `ai.json` > 默认，判别式是「没传」。
     任意一个参数给了非 `None` 的默认值 → 文件里设的模型**每次重启被悄悄冲掉**。
     补了 §2.11 / §2.12 两个**真起进程**的断言才有杀伤力（第一版只跑 `apply_cli(obj)`，0 红）。
  2. **key 只写不读**：`describe()` / `/api/ai/status` / `GET /api/ai/config` 只报
     `key_set: true/false`，**连长度都不报**；`save_config(persist_key=False)` 是默认，
     只有 `POST /api/ai/config` 传 `True`（一次性 `--ai-key` 不该落盘）。
  3. **探针必须是真探针**：`GET {local}/api/tags` / `GET {online}/v1/models`。
     把假服务关掉 `ready` 立刻翻 `False` —— 回显配置的「探针」等于没有探针。
- **「无 AI」做成一等公民**：`/api/search`、`/api/word/<w>` 在 `off` 与 `local` 下
  **逐字节相同**（两个进程 dump 后 byte-compare）；模板 / 词条直查 / 术语表 / 翻译记忆
  **四层都不需要模型**，照常工作；假 Ollama 的调用次数 **delta = 0**；
  `/api/ask` 改 **200 + `answer: null` + `answer_available: false`**，`citations` 照旧填。
- **两处「不报错所以最危险」的坑**：
  - **loopback 必须绕系统代理**（`trust_env=False`）：本地代理一开，探测 127.0.0.1 报
    `unreachable` → 「Ollama 明明在跑」被判成没模型 → **整站静默降级，没有任何地方报错**。
  - **`'off'` 有了第二个含义**（`--xxx-db off` 关库 / `--ai off` 没模型）。
    为**不改松** `check_db_switch` 的 AST 规则，AI 侧改用 `MODE_OFF` / `OffProvider.name` /
    `REASON_OFF` —— 守卫松一格，第八处手抄就会进来。
- **守卫 `check_ai_modes.py` 9 节 108 项**；假绿 `_falsify_v1178` **10/10 HIT**
  （每个验：退出码翻转 + 打中指定 §编号 + md5 还原）。同批回归全绿：
  `check_warmup` 52 / `check_ai_context` 725 / `check_db_switch` 97 / `check_translate_ledger` 50 /
  `check_translation_memory` 109 / `check_def_template` 179 / `check_dict_layer` 89 /
  `check_glossary` 84 / `check_paths` 40 / `check_startup_guards` 33 / `test_translate_contract` 19；
  无头前端 **164 OK**。
- ⚠️ **两次自我纠错**：① §8.3/§8.6 纯子串扫描把**我自己写的 docstring** 扫进来
  （文档里合法地提到 `deepseek` / `/api/chat`）→ 改用 `ast` 收集 docstring 行 + `tokenize` 过滤；
  ② 假绿 A/J 一个 0 红、一个打错编号 → 补 §2.11/§2.12、§1.6 改单元断言。
- **版本**：`API_VERSION` = `APP_VERSION` = **V11.78**（自 V11.19 起第四十四次）；
  规模 **90,701 → 93,706（+3,005）** = `web_service` **+1,742**（`ai/` 1,181 新增 +
  `ai_helper.py` +177 + `web_api.py` +384）/ `tests` **+1,205** / 前端 js **+58**。
  **没有新库。**
- **交给下一步**：**前端「AI 设置」按钮暂不动** —— 用户要自己分析交互设计。
  后端契约已备好（`/api/ai/status`、`GET`/`POST /api/ai/config`），
  一条硬约束：`POST /api/ai/config` **仅本机回环**，前端只能在本地部署下用。

---

### 2026-10-20 22:4x · WorkBuddy · **AI 设置弹窗（V11.79）—— 后端一行未改，只把四态搬到界面上**

- **触发**：用户原话「**只改前端**：在现有页面加一个『AI 设置』按钮……请按
  『结论 / 改动文件 / 风险 / 验收标准』输出」。上一版结尾写着「等用户分析完交互再动」——
  用户分析完了，这就是那张单子。
- **做了什么**：顶栏「⚙️ AI 设置」（带 `on`/`off` 状态点，直接绑既有 `aiEnabled`）→
  760px 弹窗，四块内容（当前状态 / 模式四选一 / 7 条服务商预设 / 地址与密钥）+ 五个动作
  （测试连接 / 保存 / 清除配置 / 重新读取 / 关闭）。
  新增 `ai-settings-module.js` **318 行**；`api.js` 加 **`AIConfigAPI`**（+56，AI 三个接口
  **只在这里出现**）；`app.js` 只加一个 **`aiSettings`** reactive 对象（16 字段）+ `ctx.aiSettings`；
  `index.html` +168、`style.css` +393。**沿用既有约定**：模块只暴露 `createXxxModule(ctx)`、
  不自己建 ref、互不调用只走 `ctx`、`<script>` 顺序即依赖顺序。
- **四条硬边界（是「做不到」不是「不去做」）**：
  1. **Key 不落地** —— 不写 `localStorage` / cookie；保存成功与关窗都 `apiKey = ''`。
  2. **不直连厂商** —— 模块内 **0 个 `fetch`**；厂商域名**只许**出现在 `PRESETS` 里且必须 `https://`。
  3. **Key 不回显** —— 后端 `describe()` **连长度都不给**，前端**没有真 key 可截**，
     所以掩码是**常量** `'••••••••'`（「回显打码」这个说法在这里是假的）。
  4. **「测试」≠「保存」** —— 后端没有独立探针接口，只能 `POST /api/ai/config` 带
     `persist: false`：**不写盘但立即改变运行中的解析链**，所以弹窗上必须挂一条黄条
     「已临时生效、未写盘」（`testApplied` 驱动）。
- **两处「必须对用户说实话」**：
  - 「清除配置」清不干净：后端对空 `model` 返 **400** → 只能发
    `{ mode: 'auto', clear_key: true }`（清 Key + 退回 auto，**地址与模型名留在 `ai.json` 里**），
    `confirm` 文案把这件写明，不叫「恢复默认」。
  - 后端的 **403 原样透出**：`POST /api/ai/config` 仅本机回环，`saveConfig` 抛 `data.error`
    而不是 `'保存失败: 403'` —— 否则用户永远猜不到是「你从局域网访问的」。
- **守卫**：`check_ai_settings_frontend.py` **10 节 44 项**（全是**源码级静态断言**，
  因为出站目标 / Key 不持久化 / 掩码为常量这三件事**运行时观察不到**）；
  假绿 `_falsify_v1179.py` **10 变异 10/10 HIT**（退出码翻转 + 打中指定 §编号 + md5 还原）；
  无头新增**第 35 节 9 项**（假服务器审**真实请求体**）。
- ⚠️ **三次自我纠错**：① 守卫 §4.1 把 `vocab-sync.js` 的**云同步登录令牌**判红
  （那是 `TOKEN_KEY`，不是模型 Key）→ 收窄正则，**放宽到「看到 token 就红」的正确结局是这个守卫被永久关掉**；
  ② 假绿 J 是**假绿**：变异把 Key 输入框改成 `type="text"` 后守卫照样绿 —— 云同步面板里
  还有一个 password 输入框顶着 → 改成 `_key_input_tag()` **只定位 `v-model="aiSettings.apiKey"`
  的那一个标签**；③ 无头 §35.4 断言「本地字段不该出现在 body 里」**把自己判红了** ——
  本地 base/model 本来就是非空的，发出去是对的，真正会 400 的是**空的在线字段**。
- **版本分叉**：`APP_VERSION` = **V11.79**，`API_VERSION` **停在 V11.78**
  （**两套号自 V11.19 起第四次分开**，前三次是 V11.46 / V11.48 / V11.67 —— 不是漏改）。
  规模 **93,706 → 95,431（+1,725）** = 前端 js **+407** / css **+393** / html **+168** /
  `tests` **+757**。`ctx` 依赖面 **179 → 180 点**（新增 `ai-settings-module.js → checkAIStatus`）。
- **交给下一步**：T10 第 ⑩ 项（T4② 移动端骨架）用户已搁置；打包类工作未开始。
  AI 侧**还没做的**：`GET /api/ai/config` 没有返回「上一次保存时间」，
  所以界面上的「当前状态」只能说**是什么**、说不了**什么时候改的**（要的话得后端加字段）。

---

### 2026-10-21 · Windows 打包骨架落地（feature/windows-package）

- **入口三件套**：`web_service/launcher.py`（325 行，shim → 设 `ETYMOLOGY_DATA_DIR`
  → 查主库 → 选端口/单实例 → 轮询开浏览器 → `web_api.main()`）、
  `web_service/_stream_shim.py`（96 行，windowed 下 stdout=None 的兜底）、
  `paths.app_dir()`（+13 行，唯一被改的既有文件，**只加不改**）。
- **构建配置**：`build/windows/etymology_rag.spec`（datas 只有 3 条，**词库不打包**）、
  `etymology_rag.iss`（程序包）、`etymology_rag_data.iss`（词库包，白名单 9 个库）、
  `app.ico`（从 ai-icon.png 转的 7 尺寸，已用 `LoadImageW` 验过）、`requirements.txt`。
- **实测**：构建 52.6 s → 28 MB；程序安装包 **14.9 MB**；`--selftest` 里
  `data_root` 在 `_internal` 之外；打包版起服务后 `/` `/api/word/test` `/api/search`
  `/api/ai/status` 全 200。词库包用 1 KB 桩 + 故意塞 `vocab_user.db` 验证过白名单。
- **README 换血**：根 `README.md` 重写为面向外部开发者的版本（AGPLv3 + 微软商店提示），
  旧的长版挪到 `docs/README_INTERNAL.md`。
- **安全检查**：新增 `tests/check_secrets.py`（4 节，已做假绿检验）；清掉 8 个文件里的
  个人绝对路径（个人用户名 / 本机仓库盘符 / 本机临时目录），全仓个人用户名归零。
- **未做**：`check_packaging.py`、词库包真编译、`build.ps1`、托盘退出。

### 2026-10-21 · 防盗版两件套（V11.82 暗码 / V11.83 词库加密）+ 版本号补齐

- **V11.82 作者签名**：`web_service/watermark.py`（41 行，只有 `MARKER` + `ID`，**没有明文、
  没有编码器**）；三个载体 = exe 版本资源 `Comments`（`.spec` 里**解析**签名，不手抄）/
  `index.html` 的 `<meta name="etym-signature">` / `--selftest` 的 `build f8d4bd0364f5`
  与 `/api/sysinfo` 的 `build.watermark`（**只报 ID**）。安装包补 `LicenseFile` +
  `LICENSE.txt` —— 协议以前只约束「不装软件的人」。
- **V11.83 词库加密**：`opendb.py`（222 行，**按文件头判**明文/密文，收口 19 处 connect /
  15 处 except / 6 处 row_factory）+ `dbkey.py`（179 行，三级查找、只出 raw key）+
  `build/windows/encrypt_data.py`（175 行，`ATTACH … KEY ''` + `sqlcipher_export`）。
  量测 `tests/measure_sqlcipher.py`（489 行）：口令 **+240 ms/次** vs raw key **+0.6 ms**、
  4.53 GB **144.8 s**、索引 **0.6–1.1×**、全表 **2.3–3×**。
- **守卫**：`check_watermark.py` 27 PASS、`check_dbkey.py` 39 PASS；假绿 `_falsify_v1182`
  7/22、`_falsify_v1183` 10/10。端到端：同一条 `web_api.py` 指明文库与 4.5 GB 密文库，
  7 个词去掉 `query_time` 后 md5 全等。
- **版本号**：`APP_VERSION` = `API_VERSION` = **V11.83**（第四十六次）。两版之间跳过了
  V11.82 的同步 —— 本次一并补上（六处 + 规模 + 计数）。
- **文档**：新增 `docs/DB_ENCRYPTION.md`；ARCHITECTURE 加两条禁止事项（53 opendb 唯一出口 /
  54 密钥只从 dbkey 拿且不进库）；README 补「词库可以是密文」与打包表里的一行。
- **未做**：MSIX（缺 Windows SDK）、代码签名（证书未进证书库）、AI 中转服务器（独立项目）、
  前缀搜索改区间扫描（0.08 ms，要重跑搜索契约后再说）。

### 2026-10-21 · WorkBuddy · 词库包首次构建 + 落点改到用户目录（V11.85 同日补记）

- **词库包第一次真正构建出来**：`build\windows\_out\installer\EtymologyRAG-Data-2026.10.exe`
  **831 MiB**，编译 **683 秒**。输入 4.89 GB（主库 4,323.8 MiB + 八小库 343.3 MiB），
  整体压缩率 **5.62:1**。内容靠**数编译日志**核对：`Compressing:` 共 9 条，
  `vocab_user|translation_tm|sources|unified_index|.bak` 命中 **0**。
- **压缩档是被实测推翻过的**：`lzma2/max` 本机只有 2.88 MB/分钟输出 → 全量 **约 11 小时**
  （跑一刻钟就砍掉）；换 `zip/9` 683 秒出包。表钉在 `etymology_rag_data.iss` 注释里。
  顺带纠正旧文档的「压缩后 2.5–3 GB」—— 实测 **0.87 GB**（SQLite 页里重复/填充极多）。
- **落点从 `{app}\data` 改成 `%LOCALAPPDATA%\EtymologyRAG\data`**，原因是 MSIX：
  MSIX 版程序在 `WindowsApps\` 下（只读），而且不写 `Uninstall\{AppId}_is1\InstallLocation`
  → 旧词库包的 `InitializeSetup` 会直接弹窗退出。新落点正好是
  `launcher.data_candidates()` 的**第 2 条**，Inno / MSIX / 便携三条路都从这读，
  于是 `InitializeSetup` 整段删掉（没有前置条件要查了）。**无迁移负担**：
  这个词库包今天之前从没构建出实体。
- **与用户数据同目录的代价**：`%LOCALAPPDATA%\EtymologyRAG` 里还有单词本 / 翻译记忆 /
  日志 / `ai.json`，所以卸载只许 `DelTree({app}\data)`；写成 `{app}` 就是事故。
- **`DATA_VERSION.json`**（新增 `build\windows\make_data_version.py`，234 行）：9 个库的
  字节数 + sha256，版本号从 `.iss` 的 `#define DataVersion` 读（不另存一份），
  `--check` 重算比对、`generated_at` 不参与比较。sha256 吞吐实测 **49 MB/s**（磁盘瓶颈），
  全量 **104 秒**。
- **顺带修掉一个一直存在的问题**：两个 `.iss` 都没写 `VersionInfoVersion`，Inno 只写
  字符串字段，`VS_FIXEDFILEINFO` 是 `0.0.0.0`（11.79/11.80/11.81 实测全这样）→
  资源管理器「属性 → 详细信息」里的 **File version 是空的**。补上后数值与字符串都对。
- **程序包同步到 11.85**：`EtymologyRAG-Setup-11.85.0.0.exe` **16.6 MB**（74.8 s），
  115 个载荷文件（114 + LICENSE），`data\` 与 `.db` 命中 0。
- **守卫**：`tests/check_data_pack.py` **7 段**（白名单 / 落点 / `[Code]` / 清单 /
  压缩档 / 产物 / 与程序包的配合）；`tests/_falsify_data_pack.py` **12 变异**。
  落点那条是**真算**的：把 `.iss` 的 `DefaultDirName` 按 Inno 规则展开，再和
  `paths.user_dir()` + `launcher.DATA_SUBDIR` 逐字符比 —— 改 `APP_DIR_NAME` 也会红。
- **没验证**：词库包**没真装过**（本机非管理员 + 开发人员模式关）。

### 2026-10-21 · WorkBuddy · V11.87 问题类型：最后三个已知缺口清零

- **为什么做**：`tests/check_question_type.py` §7 从 V11.75 起就钉着三条「还没修」的缺口，
  并且明写「如实报数，不许假装全修好」。三版下来一直挂在那里，是这一版要清的账。
  三条分别是：`take 是从哪来的`（→ etymology）/ `这个词在上下文里指什么`（→ wsd）/
  `what does take mean here`（→ wsd），此前全部落到 `general`。
- **为什么不能直接加词**：判据是「匹配跨度最长者胜」，而 `here` 本身可能就是被查的词。
  新增 `tests/measure_question_type_gaps3.py`（4 节 / 58 条主语料 / 15 探针 / 12 保护）
  逐条量：裸 `here` 抢走 `here 的意思是什么` 与 `here 的同义词有哪些`；裸 `在上下文里` 把
  `用 take 在上下文里造个句子` 从 example 压成 wsd；裸 `从哪来的` 把 `这个例句是从哪来的`
  从 example 翻成 etymology。三条都印证 V11.74 的老教训。
- **修法（三条结构）**：
  `(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来` / `在上下文里(?:指|表示|是)` /
  `\bmean\s+here\b`。第一条的关键是**开头的主语约束**：不带它时八个候选都能修满洞、
  0 抢探针，但都会把 `这个例句是从哪来的` 翻成 etymology；加上约束后洞外翻面 **0 条**，
  顺带收下 `这个词从何而来`（`(?:而)?`）。
- **守卫**：`check_question_type.py` 12 → **13 段** / **108 项**。§7 从「报数已知缺口」
  改成「报数 = 0，且表里仍然没有裸词」，详细判据新增 §13（含「查 `here` 这个词本身」
  「例句的来历仍是 example」两条反向）。`§12.4` 的 etymology 结构条数 3 → 4。
- **假绿**：`tests/_falsify_v1187.py` **8 变异 8 命中**。其中两条专门打「量测脚本与配置
  漂移」（往 `CHOICE` 塞没落码的条目 → §13.10 红；`APPLIED` 与 `CHOICE` 不一致 → §13.11 红）。
  值得记的是变异 A：去掉主语约束后，红的**不是** §13.1 的三条洞（洞照样修好了），
  而是 §13.6 的「这个例句是从哪来的」—— 「只测洞、不测邻居」会漏掉的正是这类回归。
- **明确不修的**（写在版本历史 §5）：`这个词的来历是什么` / `这词打哪儿来的` 这类同族口语；
  把 `来历` 收进表在本语料上量着安全，但**缺一条 `来历 的意思是什么` 的探针**，
  没有证据就不加。`在上下文里这个词指什么`（标记与「指」之间夹主语）同样先不加。
- **版本号**：`APP_VERSION` = `API_VERSION` = **V11.87**（第五十次）；
  规模 106,642 → **107,392（+750）**；路由数不变（32 条）。
- **顺手订正**：本板 §0 的「版本」行原文停在「**V11.84**（两套号 V11.83）」，
  V11.85 / V11.86 都没往上推（那两版的记录只写进了日志）。这一版把当前版本改到 V11.87、
  补上 V11.85 / V11.86 两句，原文整段保留并标注「V11.84 及之前」。
- **下一步**：① 用户自己装机自测（程序包 11.86 + 词库包 2026.10；`--selftest` 应出
  `data_integrity ok(9/9, …)`、退出码 0，缺库/截断为 6）；② 真证书到手后补 `--pfx` 实测；
  ③ T3 词族学习路径（唯一还开着的 T 项）；④ AI 中转服务器是独立项目。
### 2026-10-21 · WorkBuddy · V11.86 词库完整性对账：装坏了要看得出来

- **为什么做**：词库有三种坏法，前两种早有提示（没装 → `launcher` 弹窗；目录错 →
  `--selftest` 的 `data_source`），**第三种一点声都没有**：装了、主库也在、只是短了一截。
  场景很现实 —— 830 MiB 的包要解出 4.56 GB，中途磁盘满 / 杀毒拦一个文件 / 用户点取消。
  结果：页面能开，每次查询都报 `database disk image is malformed`（英文、无上下文）。
  V11.85 其实已经把对账凭据做出来了（`data/DATA_VERSION.json`），但**只有生成方没有消费方**。
- **做法**：新增 `web_service/datacheck.py`（302 行，唯一出口）。三条口径：
  ① 默认**只比字节数**（9 次 getsize，真实 `data/` 实测 **2 ms**）；
  ② **没有清单不算缺陷**（源码模式本来就没有），结论写 `unknown（无法对账）`；
  ③ **只有「实际 < 应有」才叫 `truncated`**，实际更大只记 `size_mismatch`
  —— 用户装的是更新一版词库、程序还没升，是正常状态，不能判红。
  清单里的 `path` 当**数据**：绝对路径 / 盘符 / `..` 一律拒绝并判红。
- **三个出口，一份结论**（`datacheck.summarize()` 是唯一话术来源）：
  `--selftest` 多出 `data_version` / `data_integrity` / `data_db_present` /
  `data_total_bytes` 四行（有问题才打明细）；`--selftest --deep` 再算 sha256
  （4.56 GB ≈ 96 秒，逐库打进度）；新路由 `GET /api/data-status`（31 → **32** 条，
  `?detail=1` 给明细）。
- **退出码分开了**：0 好 / **4 没装** / **6 装了但缺库或截断**（新增）/ 2 参数错。
  自动化终于能区分「没装」与「装坏了」。
- **sha256 刻意不进路由**：96 秒 × 一个请求线程；用户手滑刷新两次就是两个 96 秒，
  还会拖住别的请求。所以路由只报字节数，并显式返回 `hash_verified: false`
  —— 没验内容就不许暗示验过。
- **守卫**：`tests/check_datacheck.py` **73 项 / 9 段**；`tests/_falsify_v1186.py`
  **14 变异 14 命中**。
- **一个必须记下来的环境坑**：第一版守卫把夹具建在 `tests/_tmp_datacheck/` 且用例之间
  先擦后写，结果 **67 项跑了 3 分 52 秒**，还自己撞上 `safe-delete ... state lock timeout`
  （这台机器每次 `os.remove` 都要过一层删除守卫，连 `rm -f` 都会被拦）。
  改法不是绕过守卫，而是**让用例本来就不需要删除**：每用例一个独立子目录、缺库用
  `drop=`、没清单用 `manifest=False`、夹具落到 `%TEMP%\etym_check_*` 且跑完保留
  → **15.6 秒**，同 67 项断言。
- **第 11 次「守卫被自己的注释判红」**：`§7.8` 写「路由源码里不许出现 `sha256`」，
  而这条路由的注释里**就在解释**为什么不调 `sha256_file`。改成看 AST
  （只找 `Call(sha256_file)` 与 `verify(deep=…)`）。
- **版本号**：`APP_VERSION` = `API_VERSION` = **V11.86**（第四十九次）；
  规模 105,395 → **106,642（+1,247）**。
- **没验证的**：两个包都没在这台机器上真装过（非管理员 + 开发人员模式关），
  所以「装完落点正确 → `--selftest` 出 `ok(9/9)` → 真坏一台出 6」这条链是**推出来的**；
  `truncated` 只在夹具上验过，没做过一次「4.56 GB 拷到一半」的实机失败。
- **交付层已重打到 11.86**（不改 `launcher.py` / `web_api.py` 就必须重打，否则用户
  装到的还是 11.85、`--selftest` 里没有 `data_integrity`）：
  冻结 exe **11.86.0.0**（2 分 53 秒，产物实跑确认四行都在）→ 程序包
  `EtymologyRAG-Setup-11.86.0.0.exe` **16.6 MB** / 80.9 s（115 条 Compressing）→
  MSIX `EtymologyRAG_11.86.0.0_x64.msix` **18.7 MB** / 65 s（119 文件回读一致，自签）。
  **词库包 `2026.10` 不需要重打** —— 数据版本与程序版本无关。
- **重打了第二遍，因为实跑产物抓到一个真崩溃**：GUI 版（`console=False`）把输出
  **重定向到文件**时，`sys.stdout` 不是 `None`，而是系统区域设置编码的 `TextIOWrapper`
  （本机 cp1252），`print('sha256 9 个')` 直接抛 `UnicodeEncodeError` —— 而用户按售后
  指引做的第一件事就是 `--selftest > 自检.txt`。修在 `_stream_shim._harden()`：
  非 tty 改成 UTF-8，tty 只换 `errors='replace'`（不动用户控制台的代码页）。
  守卫 §9 六项 + 变异 N。**这条只有跑冻结产物才会暴露，venv 里永远是 UTF-8。**
- **下一步**：用户自己装机验一遍（程序包 11.86 + 词库包 2026.10，跑 `--selftest` 看
  `data_integrity` 是不是 `ok(9/9, …)`，退出码 0；缺库/截断时应为 6）；
  真证书到手后补 `--pfx` 实测与 `identity.json` 的 Publisher 对齐。

### 2026-10-21 · WorkBuddy · V11.85 MSIX 打包：程序进包、词库不进

- **为什么做**：Inno 装的 exe 谁都能重打包改名成自己的；MSIX 包**必须签名**，
  Publisher 与证书绑定，改一个字节签名就失效。代价是「安装目录只读」+「包里不能有词库」。
- **一条命令**：`venv_rag\Scripts\python.exe build\windows\make_msix.py --dev-cert`
  → `build\windows\_out\msix\EtymologyRAG_11.85.0.0_x64.msix`（18.7 MB，含回读校验 ≈18 s）。
  正式分发换 `--pfx cert.pfx --pfx-password *** --timestamp http://timestamp.digicert.com`。
  未签名产物文件名带 `-unsigned`（防「试出来的包」被当分发件）。
- **包内只有四样**：`AppxManifest.xml` / `Assets\*.png`（44、150、50）/ `EtymologyRAG\`
  （PyInstaller 全部产物）/ `LICENSE.txt`。`precheck()` 是**硬闸**：
  出现 `data/`、`vocab_user.db`、`translation_tm.db`、`dbkey.hex` → 直接拒绝打包。
- **`Publisher` 必须与证书 `Subject` 逐字符相同**，否则 `signtool sign` 失败
  （AppxPackaging `0x8007000B` / 事件 150）。所以「签名成功」本身就是这条一致性的证明。
  自签证书 `CN=EtymologyRAG contributors`（SHA1 `C297929C…D18CA2D3B0`，1 年）。
- **后端真改了**：`launcher.py` 词库落点从「写死 exe 旁边」改成候选探测
  （`<exe>\data` → `%LOCALAPPDATA%\EtymologyRAG\data` → `%LOCALAPPDATA%\Programs\EtymologyRAG\data`，
  有主库才接），`--data-dir` / `ETYMOLOGY_DATA_DIR` 仍压过探测；`--selftest` 多出
  `data_source` / `data_candidates` 两行 —— 售后第一问「我词库装了没」看这两行就答完。
- **守卫**：`tests/check_msix.py` **85 项 / 7 段**；`tests/_falsify_v1185.py`
  **11 变异 11 HIT**。新的三条硬判据：XML 注释里不许有 `--`（`C00CEE23` 踩过）、
  清单引用的图标集合必须等于生成器清单、回读包内容逐文件比 sha256 + 块映射覆盖。
- **版本号**：`APP_VERSION` = `API_VERSION` = **V11.85**（第四十八次）。
- **没验证的三件事**（本机非管理员、开发人员模式关）：`install_dev.ps1` 真装、
  MSIX 下 `%LOCALAPPDATA%` 是否被重定向、11.85→11.86 的原地升级。
- **下一步**：管理员机上装一次；换真证书（`--pfx` 路径**尚未实测**）；
  4.5 GB 词库单独做一个「词库包」，装到 `%LOCALAPPDATA%\EtymologyRAG\data`。

### 2026-10-21 12:45 · WorkBuddy · V11.84 前缀搜索：`LIKE` → 区间扫描

- **量测**（`tests/measure_search_prefix.py`，产物 `tests/report_search_prefix.json`，不进库）：
  `word LIKE 'ru%'` 的计划是 `SCAN ... COVERING INDEX`（中位 **1,468 ms** / p95 1,965 ms），
  改区间后是 `SEARCH ... (word>? AND word<?)`（**5.60** / 6.58 ms，**×262 / ×299**）。
  根因不是「LIKE 慢」，是 **LIKE 默认大小写不敏感、用不上 BINARY 排序的索引** ——
  同一个库打开 `case_sensitive_like` 就变 SEARCH，但那个开关是连接级的（会改掉
  `oewn.py` 里 `name LIKE 'idx_%'` 的语义），**没动**。
- **改**：新增 `web_service/prefix_search.py`（前缀搜索唯一出口：`upper_bound` 开区间上界 /
  `clamp_limit` / `query_prefix`）；`/api/search` 与 `ai_helper.query_same_slot_words`
  的前缀分支接上；**后缀 `LIKE '%x'` 不动**（没有倒排索引）。
  顺带收掉同一端点上的两个毛病：`q=%` 当通配符（旧写法返回 10 个无关词）、
  `limit=abc` → 500 与 `limit=1e8` → 全库（现在夹到 [1, 200]）。
- **验**：`tests/check_prefix_search.py` **45 项全绿**（§2 穷举 386 个前缀对 `startswith`；
  §6 密文连接上同样正确；§3.1 141 万词里 0 个含大写）；`tests/_falsify_v1184.py`
  **10 变异 10 HIT**；等价性 13 个前缀词数逐条相同、非预期差异 0；探针 `/api/search`
  200 且 0.13–0.20 s（含每次请求新建连接）。
- **未做**：MSIX 打包（SDK 已确认在 `F:/bin/10.0.26100.0`，`makeappx` / `makepri` 都在，
  下一步）、代码签名（证书还没进证书库）、AI 中转服务器（独立项目）。
- **注意**：`words` 表 0 个含大写字母是「`lower()` + 区间」成立的前提 ——
  哪天词库混进大写词，搜索会**静默漏词**；`check_prefix_search.py` §3.1 盯的就是这条。

### 2026-10-21 21:5x–22:2x · WorkBuddy · **V11.90 交付层全重打 + 词库包升到 2026.11（顺手挖出一个「产物取决于 PATH」的坑）**

**为什么这一版必须重打**：V11.89 动了 `vocabulary.db`（183,041 行英文字段名 → 中文），
可交付层还停在 **11.88** —— `check_msix` §5.1/§5.5 直接红（文件名与清单都是 `11.88.0.0`），
而且用户装回去的词库仍是英文字段名。所以这一版不是「顺手重打」，是**必须重打**。

**结果（全部实测）**

| 产物 | 大小 | 构建 |
|---|---|---|
| `_out\EtymologyRAG\`（冻结目录） | **114 个文件 / 35,075,002 B** | PyInstaller 6.22.3，79.6 s |
| `EtymologyRAG-Setup-11.90.0.0.exe` | 17,406,440 B（**16.6 MiB**） | ISCC 21.0 s，sha256 `f4160bb6` |
| `EtymologyRAG_11.90.0.0_x64.msix` | 19,621,675 B（**18.7 MiB**） | 119 文件回读一致，自签 `4aa1d680` |
| `EtymologyRAG-Data-2026.11.exe` | 873,328,874 B（**832.9 MiB**） | ISCC **575.5 s**，sha256 `a3feb924` |

`DATA_VERSION.json` 重算：9 个库 / 4,906,573,824 B，主库 4,546,531,328 B / sha256 `6d352d86`
（旧清单记的是 4,533,858,304 / `3860e519`）。冻结产物 `--selftest` 现在报
`data_integrity ok(9/9, 4.57 GB, data=2026.11)`（之前是 `FAIL … size 1: unified_db/vocabulary.db`）。

⚠️ **主库为什么涨了 12.1 MB（必须查，不能当没看见）**：`page_count` 1,109,993 × 4096 与
文件字节**逐字节吻合**，`freelist_count = 0`，`relations` / `relation_categories` 行数
一条没变（4,940,254 / 5,156,540），表还是那 5 张 —— 结论是**回填本身**造成的：
`related → 相关关系` 在 UTF-8 里既变长（7→12 字节）又**换了排序位置**，B-tree 索引叶子
大面积分裂，空页散在中间所以 `freelist` 归零。**不是测试写脏了生产库**。

⚠️ **挖到的坑：打包产物取决于打包机的 `PATH`。** 第一次打出来的包比 11.88 大 **711 KB**，
`_internal` 多 **40 个文件**；其中 `ucrtbase.dll`（1,122,768 B）与
`F:\Windows Performance Toolkit\ucrtbase.dll` **逐字节相同**（sha256 `c04daeba…`），
而 System32 那个是 `3c600563…`。原因：PyInstaller **顺着 `PATH` 解析 DLL 依赖**，
那个目录在 `PATH` 上 → 被判「非系统 DLL」打进包，还连带 39 个 `api-ms-win-crt-*.dll`。
后果两层：① 不可复现；② `_internal` 在冻结程序的 DLL 搜索路径上，**外来 `ucrtbase.dll`
会顶掉系统自带的**。修法不是往 `.spec` 加 `excludes`（那会把「本该系统提供」与
「被 PATH 污染抓错」混为一谈），而是**打包前把这类目录从 `PATH` 剔掉**；剔掉后
114 个文件、零 `ucrtbase` / `api-ms-win`、目录只比 11.88 多 306 B。
⚠️ `check_runtime_deps.py` 在**带污染与不带污染两次产物上都是 16/0**（70 二进制 /
245 导入边 / 0 缺口）—— 这 40 个文件没有造成缺依赖，**依赖守卫抓不到这个坑**，
只能靠「体积对比 + 逐字节比对来源」。

**守卫复核**：`check_msix` 85/0（原 83/2）· `check_data_pack` 72/0 ·
`check_datacheck` 73/0 · `check_runtime_deps` 16/0 · `check_version_sync` 41/0 ·
`check_word_payload` 603/0 · `check_relation_names` 53/0。

**还剩一件（只能你做）**：真机装一遍 —— 程序包 `11.90` + 词库包 `2026.11`，装完跑
`EtymologyRAG.exe --selftest`，`data_integrity` 应为 `ok(9/9, 4.57 GB, data=2026.11)`；
再看词条页的关系分类下拉里是「相关关系 / 同义关系…」而不是 `related` / `synonym`。

### 2026-10-21 22:5x–23:1x · WorkBuddy · **V11.91 词库进 MSIX（商店渠道下定下来的交付形态）**

**决策**：词库**进包**。理由不是「体积够」（那只是不挡路），而是商店渠道下另外两条都走不通 ——
商店不收那个 830 MB 的词库安装包；而它自己没签名，用户下了会被 SmartScreen **再拦一次**。
进包还能白捡两条：商店签名把词库一起担保、卸载自动回收 4.57 GB（现在词库在包容器外，
MSIX 卸载**不清**它，会残留 4.57 GB）。

**结果（全部实测）**

| 产物 | 大小 | 构建 |
|---|---|---|
| `_out\EtymologyRAG\`（冻结目录） | **114 个文件 / 35,074,996 B** | PyInstaller 49 s（PATH 已消毒） |
| `EtymologyRAG-Setup-11.91.0.0.exe` | **16.6 MiB** | ISCC 17.5 s |
| `EtymologyRAG_11.91.0.0_x64.msix` | **18.7 MiB** | 119 文件回读一致，自签 `C297929C` |
| `EtymologyRAG_11.91.0.0_x64-withdata.msix` | **891.6 MiB**（129 文件） | 全流程 **4m59s**（staging 硬链接 10 个 / 0 复制，回读 4,713 MB sha256 全一致） |

**包内布局的真实性验证过**：把 9 个库**硬链接**到 `<exe>\data`（就是 MSIX 装完的样子），
清掉 `ETYMOLOGY_DATA_DIR` 再跑 `--selftest` →
`data_source found`、`data_candidates` 第一条正是 `<exe>\data`、
`data_integrity ok(9/9, 4.57 GB, data=2026.11)`、rc=0。
也就是说**词库进包不需要改 `launcher` 的任何代码** —— 它本来就把「exe 旁边」当第 0 候选。

**改了什么**：`make_msix.py` 加 `--with-data` / `--data-dir`；清单只认 `DATA_VERSION.json`；
落点 `<程序目录>\data`；同卷硬链接；`precheck` 按声明分档（词库 8 GiB / 程序 1 GiB）；
文件名带 `-withdata`；`verify_package` 改**流式**读（`zf.read` 4.534 GiB 会撑爆内存，
流式读到 EOF 顺带让 zipfile 校验 CRC，那次 `testzip()` 全量解压也省了）。

⚠️ **一个真被抓到的 bug**：`precheck` 第一版按 `rel.startswith('data/')` 判词库，
而 staging 里的真实路径是 `EtymologyRAG/data/...` → **一个都匹配不上**，
「没给 `--with-data` 却有词库」这条闸门形同不存在（绿着，什么也没证明）。
假目录夹具当场抓到，改成按 `<app_prefix>/data/` 判。

**守卫**：`check_msix` 85 → **114 项**（新增 §4.15–§4.24 源码形状 + §4.25–§4.33 假目录夹具
九条行为断言；§5 改成**按名字判内容**，两族产物各查一遍）· `_falsify_v1191.py` **8 变异 8 命中**
（第一次 8 个全未命中 —— 假绿脚本按 `✗` 找红行，而 `check_msix` 的红行前缀是 `FAIL `）。
其余全绿：`check_paths` 40/0 · `check_defense` 114/0 · `check_word_payload` 603/0 ·
`check_relation_names` 53/0 · `check_datacheck` 73/0 · `check_data_pack` 72/0 ·
`check_runtime_deps` 16/0 · `check_version_sync` 43/0。

**顺手修了版本守卫一个潜伏的错**：`check_version_sync` §5.1 原来取「最后一处」
`API_VERSION` 仍停在 Vx，而次第段是**新→旧倒序**写的 → 等于取最老那条。
之前没暴露纯属巧合（最近两条分开记录的值相同，都是 V11.87）。这次新记录 V11.90、
老记录 V11.87，按原判据会把**正确的**文档判红。改成「先定位最新一次是 Vx，再取它之后的第一处」。

**版本**：`APP_VERSION` = V11.91、`API_VERSION` **仍停在 V11.90**（第五十四次、**第八次分开**）——
`launcher.py` 只改注释，HTTP 接口一个字节没动。规模 109,310 → **109,734**。

**还剩（只能你做）**：MSIX **真装验证**（要管理员 + 开发人员模式，本机都没有）。
装 `-withdata` 那个，装完跑 `EtymologyRAG.exe --selftest`，`data_integrity` 应为
`ok(9/9, 4.57 GB, data=2026.11)`；再卸载一次确认那 4.57 GB **跟着走了**。

**附（同日，纯文档）**：新增 `docs/INSTALL_AND_USAGE.md` —— 用户向的安装与使用教程
（三条路线各自怎么装 / 怎么验 / 怎么卸 + 界面导览 + `biology` 走一遍 + 故障对照表 +
「报障贴哪 8 行」+ 已实测与未验证清单）。写教程时顺手抓到**两处被 V11.91 作废的表述**，
一并改掉：`README.md` §5.1 的「主库永远不进包」改成两个内容变体的对比表；
`build/windows/msix/AppxManifest.xml.in` 头注释第 2 条同样改（**注释里没写
`with-data` 的双短横线**——XML 注释里那是非法字符，`check_msix` §2.4 钉着）。
`check_msix` 114/0、`check_version_sync` 43/0、`check_paths` 40/0、`check_defense` 114/0、
`check_data_pack` 72/0 复核后仍全绿；版本号未动（无代码变更）。

**附二（同日深夜，交付层工具化，产品代码零改动）**：

① **`build/windows/build_app.py`（305 行）** —— 冻结阶段的**唯一出口**，把 V11.90 那次
「包大 711 KB / 多 40 个文件」的两个成因都固化成代码：**剔 `PATH` 污染**、
**旧产物先改名让位**（`COLLECT` 会被删目录守卫拦，日志却写 `Build complete`），
打完**立刻体检**（mtime 必须是这次打的 / `_internal` 里不许有 `ucrtbase.dll` 或
`api-ms-win-crt-*` / 前端资源必须在）。
⚠️ **第一版自己就是 bug**：`find_poison()` 存 `PATH` 原始串，
`sanitize_path()` 用 `normcase(abspath())` 查表 → 真实污染源
`F:\Windows Performance Toolkit\`（**带尾随反斜杠**）对不上 → 打印「剔除 0 个」，
而 PyInstaller 照样抓走 14 个转发器：**154 文件 / 37,120,324 B**。体检当场判红
（这就是它存在的理由）。修法是两处共用同一个 `_norm_dir()`；修完 1 条被剔，
产物回到 **114 文件 / 35,074,996 B**，与事故前的干净产物逐字节数一致。
回归用例 `_falsify_build_app.py` §6.4/§6.5 专钉「带尾随分隔符」。

② **`docs/MSIX_BUILD_GUIDE.md`（370 行）** —— Python + PyInstaller + MSIX 的完整流程：
一次性环境（SDK 走注册表 `KitsRoot10`，本机在 `F:\`）、四阶段与各自唯一出口、
**§3 `PATH` 决定产物**（两个 `ucrtbase.dll` 的 sha256 对照、为什么 `check_runtime_deps`
两次都 16/0 抓不到）、八个坑、重打包 checklist、换证书改哪、§7 虚拟化与浏览器。

③ **虚拟化核查（`tests/measure_sandbox_paths.py`，209 行，10/0）** ——
把 `ETYMOLOGY_USER_DIR` 指成 `…\Packages\EtymologyRAG.Desktop_abc123\LocalCache\Local\EtymologyRAG`：
服务 1.8 s 起、`/api/word/biology` 200、`/api/data-status` `ok(9/9, 4.57 GB, data=2026.11)`、
日志与 `vocab_user.db`/`translation_tm.db` 全落在那个目录、**9 个库的 mtime 一次未变**、
`netstat` 确认只绑 `127.0.0.1`。**全工程不用 `%APPDATA%`**（只有 `%LOCALAPPDATA%`）。
⚠️ 顺带查出一处**未修的瑕疵**：`open_browser_when_ready()` 里 `webbrowser.open` 抛异常会被
同一层 `except` 吞掉 → 重试到 25 s 后弹「启动超时」，而服务其实早就起来了。要改 `web_service/`
（需一次版本号同步），留到下一版。

④ **清理战场**：`_work/` 下 18 项（探针 `probe_withdata.msix`、PATH 污染版产物、
`superseded-*`、七个历史冻结目录、`msix/stage|verify`）已删；**表观 10.34 GiB，
真实约 2.0 GiB** —— 两个 staging 目录里 4.71 GiB 是**硬链接**，删了不释放空间。
⚠️ 删除被系统送进**回收站**（`fsutil hardlink list` 暴露了 `$RECYCLE.BIN` 里那三条链接），
所以空间要等清空回收站才真回来（当前占 1.79 GiB）。`data/` 9 个库删前删后逐库比对：**9/9 一致**。
`_work/msix/devcert/` **保留**（自签证书要连续，否则用户手上那个包得重新信任）。

规模 109,734 → **110,077**（`tests` +343 = 上面两个脚本；`build_app.py` 在 `build/` 口径外）。
版本号未动：`APP_VERSION` = V11.91、`API_VERSION` = V11.90 —— **产品代码一行未改**。

### 2026-10-22 00:0x–00:3x · WorkBuddy · **V11.92 首启免责声明 v1.1（第一次有意的「再弹一次」）**

**你定的三件事**：① 联系邮箱 `chenwei-ucas@outlook.com`；② 免责声明**真的升 v1.1**；③ 推送。

**改了什么**（两处代码，没有新代码路径）

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/consent-module.js` | `SECTIONS` 6 段 → **8 段**（AGPL 单列 / 商店版补自动更新 / 在线 AI 写明直连不经手 / 补 `%LOCALAPPDATA%\EtymologyRAG` 与「卸载会连数据一起删」/ 责任边界落到用途上） |
| `web_service/consent.py` | `DOC_VERSION` `'1.0'` → **`'1.1'`**（判据、遮罩、写盘失败兜底一行未动） |

⚠️ **老用户会再弹一次——这是故意的**：判据是「`accepted is True` **且** `version == DOC_VERSION`」，
只记 `true` 等于替老用户点头（`consent.py` 文件头写明）。**五字面量不能丢**（`check_consent_gate.js`
§10.1–§10.5）：开源地址 / 一键安装 / 一对一技术支持 / API Key + 费用 / AGPL-3.0。

**两套号第五十五次同步**（V11.92 / V11.92）：`consent.py` 在 `web_service/` 里，`GET /api/app/firstrun`
下发的 `doc_version` 取值变了 —— 接口形状没变、没加路由，但语义变了，所以 `API_VERSION` 跟着走。

**交付层按规矩重打**（V11.92 改了前端与后端，不重打用户装到的还是旧条款）

| 产物 | 大小 | 核对 |
|---|---|---|
| 冻结 `_out\EtymologyRAG` | 114 文件 / **35,076,820 B** | PyInstaller 体检 57.5 s，PATH 剔除 1 项（WPT），无 `ucrtbase` |
| `EtymologyRAG-Setup-11.92.0.0.exe` | 17,409,473 B（**16.6 MiB**） | ISCC rc=0，sha256 `9b5ecb38` |
| `EtymologyRAG_11.92.0.0_x64.msix` | 19,622,560 B（**18.7 MiB**） | 119 文件回读一致，自签 `C297929C`，sha256 `af250ebe` |
| `EtymologyRAG_11.92.0.0_x64-withdata.msix` | 934,924,470 B（**891.6 MiB**，129 文件） | sha256 `c13c1afa`；比 11.91 大 **910 B**（就是那 25 行文案） |

词库包 `EtymologyRAG-Data-2026.11.exe` **没有重打**：词库一个字节都没动。

**守卫**：`check_consent_gate` **30/0** · `check_version_sync` **41/0**（两套号相同，§5 的三条换成一条）·
`check_defense` **114/0** · `check_paths` **40/0** · `check_msix` 见下 · `check_data_pack` **72/0** ·
`check_datacheck` **73/0** · `check_runtime_deps --compile` **18/0**（真编译一次安装包）。
规模 110,077 → **110,104**（`web_service` +2 / 前端 js +25）。

⚠️ **又踩了同一条坑（第三次）**：用 Edit 工具改 `docs/VERSION_HISTORY.md` 之后，
整份文件被重写成**纯 LF**（HEAD 是 8,937 CRLF + 254 裸 LF 的混合）→ `git diff --numstat`
一度是 **9162 / 9114**。用会话目录的 `fix_eol.py` 按 HEAD 逐行复用原始字节后回到 **50 / 2**，
输出 8,985 CRLF + 254 裸 LF。**改大文档后必须先看 `--numstat`**，这条已经在长期笔记里，仍然踩到。

### 2026-10-22 00:48–01:2x · WorkBuddy · **词库包落点：程序装到 D 盘，词库跟着走**

**背景**：用户问「能不能不装 C 盘」。查证结论分两半 ——

| 渠道 | 安装位置能不能选 | 依据 |
|---|---|---|
| MSIX | **不能** | 由 Windows 决定（`Program Files\WindowsApps`），清单里没有这个字段，开发者无从指定 |
| Inno 程序包 | **能**（`DisableDirPage=no`，一直就能） | 默认 `%LOCALAPPDATA%\Programs\EtymologyRAG`，可改 `D://RAG` |
| Inno 词库包 | 原来**不能** → 现在**跟随** | 原来 `DisableDirPage=yes` + 固定 `%LOCALAPPDATA%\EtymologyRAG` |

所以真正的瓶颈不是程序（16.6 MiB），是那 4.57 GB 词库。用户选的方案是 **A：词库跟随程序目录**
（不动 `launcher`、不动版本号、只重打词库包）。

**改了什么**（一个文件：`build/windows/etymology_rag_data.iss`）

- `DefaultDirName={localappdata}\{#MyAppName}` → `{code:GetDataDir}`（目录页仍然不显示）
- `[Code]` 新增 `IsUnder` / `HasMainDb` / `ProgramInstallDir` / `GetDataDir`：
  ① 兜底位置已有主库 → 原地升级（**不搬**，否则一份 4.57 GB 变两份）；
  ② 读程序包的 `InstallLocation`（HKCU 优先、HKLM 兜底），**只有它不在 `…\Programs\` 下**才跟随；
  ③ 读不到（MSIX 版 / 还没装程序）→ 兜底，**不 Abort、不弹窗**。
- `#define ProgAppId` 抽出程序包 AppId，守卫 §3.9 逐字符对账（写错一个字符 = 永远静默装回 C 盘）

**怎么验的**（这次没有靠「读代码觉得对」）

- `tests/measure_data_landing.py`（新，233 行）：把 `.iss` 的 `[Code]` **原样抽出来**塞进一个 1 KB
  探针安装包，用 Inno 运行时真装四个场景 —— **17/0**：
  ① 没装程序 → 兜底；② 自定义目录 → 跟随；③ 默认 `…\Programs\` → 不跟随；④ 兜底已有主库 → 不搬。
  探针用独立 AppId/AppName，装完即卸，不碰真实注册表项与目录。
- `check_data_pack.py` **72 → 80**：§2 从「展开路径字符串」改成「两个分支都必须落在候选表里」
  （§2.2/2.5/2.6/2.9/2.10/2.11/2.12），§3.3 从「不许读 InstallLocation」改成「必须读、但绝不 Abort」，
  新增 §3.9 的 AppId 对账。
- `_falsify_data_pack.py` 变异 **12 → 15**（新增 M 默认装法也跟随 / N 去掉不搬早退 / O AppId 写错）
  → **15/15**。⚠️ 变异 B 原来锚 `[Code]`，注释里也提到它（命中 3 次）→ 改锚 `Result := Prog;\r\nend;`。
- 词库包重打：ISCC **627.9 s**，873,329,322 B（比上版 **+448 B**，就是那段 Pascal），sha256 `d8f08aee`。

**没有动的**：`launcher.py` 一行未改（候选 0 本来就是 `<exe>\data`）、`APP_VERSION`/`API_VERSION` 都不动、
程序包与 MSIX 不重打（程序本体一个字节没变）。规模 110,104 → **110,400**（全在 `tests`）。

**文档同步**：`INSTALL_AND_USAGE.md` §0 加「C 盘放不下只有 B 能做到」+ §2 写清先后顺序与不搬规则；
`MSIX_INSTALL_WALKTHROUGH.md` §0 第 1 条与故障表（MSIX 无「选择目录」这回事）；
`store/STORE_LISTING.md` 中英文系统要求各加一句（商店版装系统盘 + 指路 exe 包）；
`README.md` §2、`MSIX_PACKAGING.md` 候选表；`ARCHITECTURE.md`/`AGENTS.md` 规模行。

**留给用户的实测**：装 `Setup` 时选 `D://RAG` → 再跑词库包 → 确认它落在 `D://RAG//data`
（`--selftest` 的 `data_candidates` 第一项应是 `D://RAG//data`）。⚠️ 探针验的是**逻辑**，
不是这 4.57 GB 的真拷贝。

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

### 2026-10-23 00:50–01:10 · WorkBuddy · **V11.104 多选筛选的类型清单不再手抄（B 方案）**

**现象**（用户截图）：面板 15 个类型，有些筛不到；色点还是旧逐类色，和画布对不上。

**量过**（全库 4,940,254 行 / 21 种类型）：旧面板只覆盖 7 种真实类型，另 8 种库里根本不存在；
**2,145,791 行 = 43.4% 选不到**，含全库最大的 `etymology_relation`（31%）。

**改法**：清单从 `cy.edges` 现算 → `graphRelationTypes`，按 5 组分组（组标题可整组切换），
全选 = 图上全部真实类型，色点用 `NODE_GROUP_COLORS`。

**守卫**：`check_graph_filter.py` 5 节 + `_falsify_graph_filter.py` 4/4。

**版本**：`APP_VERSION` = **V11.104**、`API_VERSION` 仍停在 **V11.97**（第十七次分开，纯前端）。
交付层重打（见状态区）。⚠️ 重打前必须先停掉正在跑的冻结 exe（`WinError 32` 锁文件）——
5099 那个是装在 `F:\Rag\EngNet` 的另一份，不锁构建目录，不用动。

### 2026-10-22 22:45–23:00 · WorkBuddy · **V11.103 中心词没被标成 center（真 bug）**

**现象**：`/full_network` 的中心节点是 `{type:'word', is_center:true}`，前端 `extractRelationType`
拿到 `'word'` → 中心词灰色（不是红）、悬停/信息框显示英文 `word`。

**改法**：全图加载处 `is_center → 'center'`；`relationTypeName` 补 `center: '中心词'`。

**守卫**：`check_graph_center.js` 5 项 + `_falsify_graph_center.py` 3/3。

**版本**：`APP_VERSION` = **V11.103**、`API_VERSION` 仍停在 **V11.97**（第十六次分开，纯前端）。
交付层重打（见状态区）。

### 2026-10-22 22:10–22:30 · WorkBuddy · **V11.102 图谱悬停卡片（第五刀 E）**

**现象**：悬停只有一句「关系类型: 词源关系」，挡节点、信息量极低。

**改法**：`textContent` 三行文本 → 结构化卡片（`innerHTML`）：词形 / 关系类型 + 组色圆点 /
`第 N 层 · 单击看释义` / 有变体时列「写法」；**必须配 `escapeHtml`**（词形来自词库，防 XSS）。

**守卫**：`check_graph_tip.js` 15 项 + `_falsify_graph_tip.py` 4/4。

**版本**：`APP_VERSION` = **V11.102**、`API_VERSION` 仍停在 **V11.97**（第十五次分开，纯前端）。
交付层重打（见状态区）。

### 2026-10-22 21:40–22:00 · WorkBuddy · **V11.101 图谱「同形归一」（第四刀 D）**

**现象**：`-logy/-logia/-λογία`、`βίος/βῐ́ος/bios`、`ion/ἰόν/ἴων` 同一词形的不同写法各占一个节点。

**量过**：exact/NFKC 归一一个都合不了；「去附标+希腊转写」biology 159→149、dictionary 127→124。

**改法**：`utils.js` 的 `variantKey`（NFD 去附标 + 希腊转拉丁，**保留 `*`/`-` 前缀**）+
`addGraphNode` 收口去重、`addGraphEdge` 端点归一、合并后自环不画；标签带 `+N` 角标。

**守卫**：`check_graph_variants.js` 18 项 + `_falsify_graph_variants.py` 4/4。

**版本**：`APP_VERSION` = **V11.101**、`API_VERSION` 仍停在 **V11.97**（第十四次分开，纯前端）。
交付层重打（见状态区）。

### 2026-10-22 21:10–21:30 · WorkBuddy · **V11.100 图谱分层布局：depth 当时间轴（第三刀 C）**

**现象**：接 V11.98+V11.99。图还读不出方向 —— 词源边「现代 → 祖先」，cose 把方向揉掉了。

**改法**（纯前端）：非星形图从 cose → 确定性 `computeLayeredLayout`（纯几何可复算）：
每 depth 一列、**左老右新**、同列垂直堆叠居中；列宽取最宽节点。不用 breadthfirst（黑盒测不了）。

**守卫**：无头第 37 节 4 项 + `_falsify_graph_layers.py` 3/3。

**版本**：`APP_VERSION` = **V11.100**、`API_VERSION` 仍停在 **V11.97**（第十三次分开，纯前端）。
交付层重打（见状态区）。图谱呈现优化**三刀齐**（A 收口 / B 颜色 / C 分层）。

### 2026-10-22 20:35–20:55 · WorkBuddy · **V11.99 图谱颜色收敛 5 组 + 常驻图例 + 主链加粗**

**现象**：接 V11.98 深度收口。图谱还是看不懂 —— `NODE_COLORS` 32 种关系各一色、三条红线分不清，
图例只在空状态且颜色过期（一搜出图就消失，正是最需要它的时候）。

**改法**（纯前端）：`RELATION_GROUPS`（32 → 5 组）+ `NODE_GROUP_COLORS`/`EDGE_GROUP_COLORS`，
`getNodeColor`/`getEdgeColor` 走 `typeGroup()`：中心红 / 词源链绿 / 构词橙 / 语义蓝 / 其他灰；
词源链边加粗 2.5 + 提亮 0.85（主链一眼看出「从哪来」）；常驻图例 5 色块与组色逐字一致。

**守卫**：`check_graph_legend.js`（Node `vm` 真跑，34 项）+ `_falsify_graph_legend.py` 4/4。

**版本**：`APP_VERSION` = **V11.99**、`API_VERSION` 仍停在 **V11.97**（第十二次分开，纯前端）。
交付层重打（见状态区）。

**下一刀**：C（时间分层布局）单独立项。

### 2026-10-22 19:20–19:45 · WorkBuddy · **V11.98 图谱「全图模式」默认深度 3 → 2（毛球收口）**

**现象**（用户截图）：biology 的「全图模式」是一团 500 节点的毛球，画面一半是
`collection` / `collect` 那团橙色派生词 —— 不是 biology 的派生词，是同一个 PIE 词根
`*leg-` 经拉丁 `colligō` 下来的远房亲戚，力导向把「同根」当「同族」一锅端。

**量过的数**（`tests/measure_graph_hub.py`，与 `web_api.query_full_network` 共用同一实现）：
biology 全图 509 → depth=2 收口到 159（−69%）；第 3 层 350 = 69% 是毛球本体；
`etymology_relation` 181（36%）+ `derivation` 158（31%）两种关系在灌水；
collection 远亲团只在第 3 层冒出来 → 压到 2 后 = 0 个。dictionary 504→127、free 313→89、
encyclopedia 411→63。

**改法**：`GRAPH_CONFIG.fullNetworkMaxDepth: 2`，全图 fetch 显式带 `max_depth=2`；
后端 `query_full_network` 默认仍 3（直连 API 兜底，接口契约不变）。不动布局、不动数据。

**守卫**：`check_graph_full.py`（§1 接线 / §2 数字复算 / §3 反向判据）+
`_falsify_graph_full.py` 3 变异 3 命中。

**版本**：`APP_VERSION` = **V11.98**、`API_VERSION` 仍停在 **V11.97**（第十一次分开；
`web_service/` 一行未改）。交付层重打（见状态区）。

**下一刀**：B（主链高亮 + 图例 + 颜色收敛），同属图谱优化序列；C（时间分层布局）单独立项。

### 2026-10-22 17:29–18:11 · WorkBuddy · **V11.97 词源散文里那棵「Etymology tree」：切出来、折起来、只翻散文**

**现象**（用户截图）：词条页「🌱 词源」第一段是一团
`Proto-Indo-European *deyḱ- Proto-Italic *deikō Latin dīcō …`（`biology` 那张截图最上面那段）。

**根因**：它不是写得差的散文，是**结构化数据被压成一串行** —— 首行固定 `Etymology tree`，
后面每行一个「语言 + 词形」，最后那几句才是人写的散文。前端当散文渲染 = 谁也读不懂。

**改动**

| 文件 | 变化 |
|---|---|
| `web_service/etymology_split.py` | 新增 **112 行**。只做「切一刀」：首行标记 + 行长 ≥ 60 / 引导词 → `(tree, prose)` |
| `web_service/web_api.py` | `metadata.merged` 多下发 `etymology_tree` / `etymology_prose`；**`etymology_text` 一字不动** |
| `frontend/.../etymology-tree-module.js` | 新增 **82 行**。树进折叠块、正文显散文、**翻译源只送散文** |
| `frontend/.../app.js` | 翻译词源改送 `etySource`（不再是整段 `etymologyText`） |
| `index.html` / `style.css` | `<details>` 折叠块 + 35 行样式 |

**量过的数**（`tests/measure_etymology_tree.py`，主库**全量**）：有散文 1,009,584 行 →
首行 `Etymology tree` **98,699 行 / 46,396 词形（9.8%）**；切出 **98,507 = 99.8%**、
切不出 **192 = 0.2%**（原样返回，不猜）；树块平均 14.9 行 / 最多 151 行；
**树块里 ≥60 字符的行 = 0 条**（散文一句也没被吞进去）。

**守卫**：`check_etymology_split.py` **8 节 65 项**；`_falsify_etymology_split.py`
**6 变异 6 命中**；Node 侧 `check_etymology_tree_module.js` **22 项**（`vm` 里真跑模块）。

> ⚠️ **假绿检验逼出来的两件事**（都值得记）：
> ① 变异 F（前端读成 `metadata.etymology_tree`）在 Python 守卫里**全身而退**（rc=0）
> —— 因为模块头**注释里**正写着「层级是 `metadata.merged`」，`'metadata.merged' in js`
> 被注释掩护着永远为真。**源码级检查必须剥注释；涉及「取到什么值」的还得真跑一遍。**
> ② 第一版把「无树探针词」写死成 `cat`，而 `cat` 其实带 5 行树 → 改成从库里**现找**。

**交付层全量重打**（用户选「现在全量重打」）：冻结 **120 文件 / 35,576,289 B**（体检 74.9 s，
PATH 剔掉 1 条 WPT 污染源）；`Setup-11.97.0.0.exe` **17,334,446 B**（sha256 `aa168bcb`）；
`_11.97.0.0_x64.msix` **19,430,494 B / 125 文件**（sha256 `ae6b1a4f`）；
`_11.97.0.0_x64-withdata.msix` **934,732,381 B / 135 文件**（sha256 `ca56cbc5`，7m32s）。
词库包 `EtymologyRAG-Data-2026.11.exe` **未重打** —— 词库字节未变、落点逻辑自 V11.92 起没动。

**规模** 111,435 → **112,520**（+1,085：web_service +125 / tests +823 / 前端 +137）。
顺手订正：文档里 V11.96 那一版写作 111,415，**按各部分相加应为 111,435（低报 20）**。
