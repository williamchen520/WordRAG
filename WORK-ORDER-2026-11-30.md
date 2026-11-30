# 工单 WO-2026-11-30：全量审查整改

- **来源**：`CODE-REVIEW-2026-11-30.md`（HEAD `14c8edf`，分支 `feature/morphology-databases`）
- **性质**：整改工单。审查本身**未改任何项目代码**；本工单是后续改动的唯一待办清单
- **规模**：13 张 P1 卡（阶段一）+ 16 张 P2 卡（阶段二）+ 5 张 P3 卡（阶段三）
- **状态**：☐ 未开工
- **协作介质**：开工/进度仍记在 `docs/HANDOFF.md`（锁 + 交接日志），本文件只维护卡片与备注
- **姊妹工单**：`WORK-ORDER-ARCH-FEAT-2026-11-30.md`（架构调整 8 卡 + 功能候选 6 卡）。**本单优先**；姊妹单里与本单重叠的卡（WO-07 ↔ AR-04、WO-14 ↔ AR-02、WO-08 ↔ AR-05）只做一边

---

## 0. 执行规则（领卡前必读）

1. **一次只领一张卡**，做完、验收、交接日志追加后才能领下一张。卡的顺序就是优先级，**不要跳着合并**。
2. **开工第一步永远是复现**：审查是静态读码结论，没有起服务、没有跑守卫。每张卡动手前先用夹具库 / Flask `test_client` / Node 无头把现象跑出来，跑不出来就先回到本文件备注栏登记「未能复现」，不要带疑改代码。
3. **每张改动生产代码的卡必须配守卫**，守卫必须配前向靶子（改坏→红）+ 反向靶子（不改→绿）。只改 `tests/` 的卡不配。
4. **版本号**（沿用 HANDOFF 既有规则）：动 `web_service/` → `API_VERSION` bump；只动前端 → 只 bump `APP_VERSION`；只动 `tests/` / `docs/` / `data_processing/` → 不升版。每张卡的「版本」栏已标好。
5. **单卡改动面 ≤ 5 个生产文件**（仓库老规矩）。超过就拆卡，不要「顺手」。
6. **不推送**：commit 由执行方做，push 由开发者明确指定后才做。
7. 新增路由 / 模块后重生成 codegraph 与架构图（`tools/build_codegraph.py` → `tools/build_architecture_diagram.py` → `tests/check_architecture.py` 归零）。
8. **备注栏里有「⚠ 待拍板」的卡，先拍板再动手**。拍板结论直接写回备注栏，不要只留在聊天记录里。

---

## 1. 阶段一：P1（13 张卡）

### WO-01 图谱信息框 reactive/ref 混用 TypeError
- **文件**：`frontend/vue_latest/js/graph-module.js:331`
- **改法**：`ctx.nodeInfoData.value.word` → `ctx.nodeInfoData.word`（`app.js:246` 是 `reactive({...})`，没有 `.value`）。顺手 grep `ctx\.\w+\.value` 对照 app.js 的 `reactive(` 声明清单，确认没有第二处同类。
- **验收**：Node 无头用例：`nodeInfoVisible=true` 时双击节点，不抛异常且 `nodeInfoData.word` 更新。
- **版本**：`APP_VERSION` only
- **备注**：无取舍，2 行改动。注意同文件 `showNodeInfo` 内部对 `nodeInfoData` 的写法可能已经是正确的（无 `.value`），以它为准。

### WO-02 AI 聊天用户消息未转义进 v-html
- **文件**：`frontend/vue_latest/js/ai-module.js:79-82, 112-115`；`index.html:1657-1662`
- **改法（二选一）**：
  - A. user / error 两类消息 push 前过 `escapeHtml`（与 assistant 的 `formatAIAnswer` 同口径，模板不动）
  - B. 模板拆开：user / error 用 `{{ msg.content }}` 文本插值，只有 assistant 走 `v-html`
- **验收**：无头用例输入 `<img src=x onerror=…>`，DOM 里不出现 `onerror` 属性。
- **版本**：`APP_VERSION` only
- **备注**：✅ 结论：**选 B**（结构性安全，不依赖「记得转义」；user / error 用文本插值，只有 assistant 走 `v-html`）。审查未发现前端依赖 error 消息渲染 HTML 的地方，所以 B 不会改变现有显示。另：单机应用里这是自 XSS，危害有限，但它是全项目唯一一条未转义外部数据 → v-html 的通道，与 `utils.js` 的悬停转义铁律矛盾。

### WO-03 构词法分析缺换词票据
- **文件**：`frontend/vue_latest/js/morphology-module.js:23-45`
- **改法**：照 `collocation-module.js` 的写法：模块内 `createSeqTicket()`，`load` 时 `var ticket = _seq.next()`，`.then` 首行 `if (_seq.isStale(ticket)) return`；`resetMorphologyAnalysis` 里 `_seq.next()` 作废在途票。模板 `v-else-if` 补 `morphologyMatchesWord` 门卫。
- **验收**：`_falsify_*` 靶子 + 无头用例：A 在飞时切 B，迟到响应不写状态。
- **版本**：`APP_VERSION` only
- **备注**：无取舍。它是「按钮触发 + 自动触发」混合面板，确认 reset 入口（`app.js:1036` 经 `resetDetailTranslation`）确实每次换词都走到。

### WO-04 词族查询缺换词票据（错误会进数据层）
- **文件**：`frontend/vue_latest/js/family-module.js:146-210`；`index.html:717`
- **改法**：同 WO-03，另加 `familyMatchesWord` computed；「加入当前词表」按钮在 `!familyMatchesWord` 时禁用。
- **验收**：无头用例：A 的词族迟到落到 B 页面后，按钮禁用、`familyMembers` 为空。
- **版本**：`APP_VERSION` only
- **备注**：优先级在 WO-03 之前也可以（这张会把错数据写进用户词表，那张只是显示错）。两张模式相同，谁先做谁定模板。

### WO-05 三个按钮加载器的 reset 不作废在途票
- **文件**：`confusables-module.js:114-119`、`path-module.js:80-85`、`etymology-story-module.js:89-96`
- **改法**：三个 `reset*` 各加一行 `_seq.next()`；三个面板补 `xxxMatchesWord` 门卫。
- **验收**：三个 `_falsify_*` 或一条合并的无头用例，三面板各一例。
- **版本**：`APP_VERSION` only
- **备注**：无取舍。注意 `utils.js:17-22` 的票据注释只说「一张票守一条请求链」，没规定 reset 必须领新票——顺手把这行规则写进注释，WO-06 的守卫才有依据。

### WO-06 守卫：所有加载器必须领票、reset 必须作废
- **文件**：新增 `tests/check_frontend_load_ticket.py` + `_falsify_frontend_load_ticket.py`；`run_all_guards.py` 登记
- **改法**：AST/正则判据：① 每个 `load*(…).then` 的回调首行有 `isStale`/token 比对；② 每个 `reset*` 内有 `.next()`/token 自增。豁免名单显式列出（如纯本地计算、无网络的 loader）。
- **验收**：前向靶子：注释掉 WO-03/04/05 任一处的 `isStale` → 红；反向：现状 → 绿。
- **版本**：不升版
- **备注**：✅ 结论（Q7）：**block + 豁免名单**。WO-03~05 证明「收口到一处」的规矩没有守卫就会回潮（V11.127 宣称统一收口，三个模块漏掉）。本仓库已有 `check_frontend_word_gate.py` 的 AST 底子，可直接复用。姊妹单 AR-01（词上下文纪元）落地后，本守卫判据改成「纪元比对」。

### WO-07 `CORS(app)` 全开放
- **文件**：`web_service/flask_app.py:41-42`；可能涉及 `requirements.txt`、`build/**/etymology_rag.spec`
- **改法（三选一）**：
  - A. 直接删 `CORS(app)` 与 `flask-cors` 依赖（前端与 API 同源同端口，本不需要 CORS）
  - B. `CORS(app, origins=[自身 origin])`（保留依赖，收窄）
  - C. 保留 CORS，但对**写接口**（`/api/ai/config`、`/api/app/*`、`/api/translate`、`/api/vocab-sync/*`）加 `Origin` / `Sec-Fetch-Site` 校验：非同源 → 403
- **验收**：`check_cors_origin.py`：`test_client` 带 `Origin: http://evil.example` POST `/api/ai/config` → 403；带同源 → 200；前向靶子去掉校验 → 红。
- **版本**：`API_VERSION` bump
- **备注**：全仓 `CORS`/`flask_cors` 只有 `flask_app.py` 一处引用，技术上删掉零牵连。✅ 结论（Q1，2026-11-30）：安卓端是独立单机 APP、不连服务器，**没有任何跨源消费者** → 选 **A + C 并做**：删 `CORS(app)` 与 `flask-cors` 依赖（`requirements.txt`、`etymology_rag.spec` 同步），写接口加 `Origin` / `Sec-Fetch-Site` 校验（非同源 → 403）。`_is_loopback_addr` 保留，它挡的是别的机器。姊妹单 AR-04 是同一件事，只做一边。

### WO-08 八个小库对 `KeyMissing` 无兜底
- **文件**：`opendb.py`、`collocation.py`、`ecdict.py`、`us_pron.py`、`oewn.py`、`polarity.py`、`zipf.py`、`confusables.py`、`tm_store.py`、`routes/translate.py:288`
- **改法（二选一）**：
  - A. `opendb` 新增 `DegradeError = opendb.Error + (KeyMissing,)`，八个小库的 `except opendb.Error` 全部换成 `except opendb.DegradeError`；`routes/translate.py:288` 的 `tm_store.lookup` 包进 try
  - B. 让 `KeyMissing` 继承 `opendb.Error` 里的类型（改动最小，但推翻 `opendb.py` 文件头「密钥缺失不是数据库错误」的设计声明；`db_guard` 先捕 `KeyMissing` 所以不受影响）
- **验收**：守卫：monkeypatch `dbkey.key_expr` 抛 `KeyMissing`，逐个打 8 个端点 + `/api/translate`，全部 `available:false` + `reason`，无 500；前向靶子还原任一处 → 红。
- **版本**：`API_VERSION` bump
- **备注**：**推荐 A**，保住设计声明。⚠ 注意改动面：A 要碰 10 个文件，超过「单卡 ≤ 5 个生产文件」——**拆成 WO-08a（opendb + 4 个库）与 WO-08b（其余 4 个库 + translate 路由）两张卡**，守卫在 08a 就先写好（此时应当红），08b 结束转绿。

### WO-09 `backfill_sense_tags` mismatch 早失败 → 空表提交
- **文件**：`data_processing/backfill_sense_tags.py:237-241, 269-276, 285-308`
- **改法**：三层保险：① `build_rows` 的 `break` 后无条件 `yield out, stats`（哪怕 `out` 为空）；② `apply_rows` 的回滚判据改为 `if stats is None or stats.get('mismatch')`；③ `--apply` 前要求刚跑过干跑且干跑 mismatch=0（或 `--force` 显式越过）。
- **验收**：`check_data_scripts.py` 新增用例：构造前 10 行全 mismatch 的源，`--apply` 后表行数不变。
- **版本**：不升版
- **备注**：⚠ 疑问：当前主库 `word_sense_tags` 有 1,071,820 行且 `vocabulary.db.pre_sense_tags.bak` 在，修复只影响**下次**回填，不需要为它重建。条件触发概率低但触发即毁表，所以仍列 P1。③ 的「强制干跑」会改变 CLI 使用习惯，若觉得多余可只做 ①②。

### WO-10 kaikki 行 `morphemes` / `cognates` 列错位
- **文件**：`data_processing/build_unified_db.py:187-193`；可能涉及 `architecture/schema.json` 的列注释
- **改法**：kaikki 分支的 `forms` 不再写进 `morphemes`、`derived` 不再写进 `cognates`——要么写 `[]`，要么新建语义正确的列（见备注）。
- **验收**：`check_data_scripts.py`：kaikki 行 `morphemes` 不含 `{"form":…}` 形态的屈折条目。
- **版本**：不升版
- **备注**：⏳ **仍待你确认两件事**（Q2 / Q3）：(1) **是不是刻意的**？若当初就是「kaikki 没有词素、用 forms 顶替」，那应在 `schema.json` 列注释里明写，本卡降 P3 收尾。(2) **重建窗口**：脚本改了，主库 4.5 GB 要重建才生效。现有消费者 `ai_helper` 按 `type` 过滤、`query_graph.py:237` 原样下发，所以**今天没有用户可见症状**——按建议：本卡只改脚本 + 守卫，重建并入下一次例行重建，不单独为它开一次。

### WO-11 词素提取硬编码伪造 `language_hint`
- **文件**：`morpheme_processing/morpheme_extractor.py:517, 567`
- **改法**：删掉 `'Latin' if …` 与 `'Greek' if …` 两个三元表达式，`language_hint` 置空串，交给 `morpheme_semantic_router.py:360` 的 `_infer_language` 或变体表判定。
- **验收**：`check_data_scripts.py` 或 morpheme 侧守卫：`un-` 不标 Latin、`football` 成分不标 Greek；前向靶子把常量加回去 → 红。
- **版本**：不升版
- **备注**：一行修复，**但牵动词素索引重建**：`morpheme_id` 四元组含语言维度，改动会让 `bitmap_index.py` / `build_morpheme_index.py` 的产物整体失效。⏳ **仍待你定**（Q3 / Q4）：① 词素索引现在是否已随包交付；② 重建一次要多久；③ 与 WO-10 / WO-25 合并到同一个重建窗口。按建议：开工第一步先抽样对比 `_infer_language` 与硬编码的语言分布，数字出来再决定是否接受替换。

### WO-12 SDD 验收测试空转
- **文件**：`sdd_experiment/sdd/agent.py:104-117`；`generated/tests/test_accept_*.py`（重生成）
- **改法（二选一）**：
  - A. 生成器产出「调用 + 断言 expect」骨架（`test_client` 真打 delta 用例，断言 `expected_status`），并给 `sdd` 加 `--target-real` 适配器指向 `web_service`
  - B. 把 `sdd_experiment/` 明确标为**实验**：文件头 + README 声明「审计的是 `generated/` 桩，不覆盖 `web_service`」，ACC-002 改名为「测试函数存在性检查」并降为 warn
- **验收**：A：`neg-001`（clientHint 超长）在真实 handler 上跑出 400 或被门禁判红。B：`verify` 输出带「未覆盖 web_service」横幅。
- **版本**：不升版（实验目录）
- **备注**：✅ 结论（Q5）：**选 B**——`sdd_experiment/` 明确标为实验，文件头 + README 声明「审计的是 `generated/` 桩，不覆盖 `web_service`」，ACC-002 改名为「测试函数存在性检查」并降 warn；`verify` 输出带「未覆盖 web_service」横幅。WO-28 与 WO-35 的 SDD 部分随之**作废**。A（生成「调用 + 断言 expect」骨架 + 真实适配器）工作量是 B 的 5~10 倍，近期没有「用 SDD 管真实接口」的计划就不值得投入。

### WO-13 `chk_delegated()` 空心 PASS
- **文件**：`tests/check_architecture.py:337-346`
- **改法（二选一）**：
  - A. 真执行被委托脚本并读 rc（子进程，rc≠0 → 该规则 FAIL），输出里标 `[executed]`
  - B. 不执行，但输出标 `[仅验存在]` 并把这三条从 block 降为 warn
- **验收**：`_falsify_architecture_delegate.py`：临时让 `check_ctx_contract.py` 返回 1 → A：ARCH-007 红；B：warn 行出现。反向：现状绿。
- **版本**：不升版
- **备注**：**推荐 A**。`run_all_guards.py` 全量巡检会真跑这三个脚本，所以全量时并不漏；问题只在「单跑架构守卫」时三条 block 的 PASS 是空心的，而 ARCH-007 恰恰是 2026-10-16 实测过静默失效的那条。A 的代价是 `check_architecture.py` 多几秒。

---

## 2. 阶段二：P2（16 张卡）

### WO-14 后端坏输入 400 化 + `/api/layout` 上限
- **文件**：`routes/graph.py:148-225`、`vocab_sync.py:227-243`、`routes/app.py:211-236`、`query_graph.py:753,936`
- **改法**：① `/api/layout`：节点缺 `id` → 400；节点数 ≤ 1000、`layout_iterations` 夹取；`random.seed` 改局部 `random.Random()`（不再污染全局）。② 注册同名并发 → 捕 `IntegrityError` 转 409。③ `name`/`pass` 非字符串 → 400。④ feedback `rating` 坏值 → 400 且不写 crash.log。⑤ `relation_types` 参数 strip + 滤空段。
- **验收**：`run_fixture_smoke.py` 每条一例，状态码断言。
- **版本**：`API_VERSION` bump
- **备注**：五处同模式，但文件 4 个、改动点 5 处，贴近上限。若嫌大，拆出 ① 单独一卡（它还带 CPU 上限问题，最值得先做）。⑤ 是行为变更（以前静默空图），要在 `VERSION_HISTORY` 写明。

### WO-15 `providers._lock()` 懒创建竞态
- **文件**：`web_service/ai/providers.py:65-71`
- **改法**：改为模块级 `_PROBE_LOCK = threading.Lock()`，删 `_lock()`。
- **版本**：`API_VERSION` bump
- **备注**：⚠ 取舍：模块级锁会被 `check_concurrency` §1 的「模块级可变全局必须登记」判据抓到——要同步登记。另一选项是保留懒创建但用 `threading.Lock` 的「双检 + 一把创建锁」，更绕，不推荐。

### WO-16 `query_shortest_path` 截断后假 `unreachable`
- **文件**：`query_graph.py:560-604`；`frontend/vue_latest/js/path-module.js`
- **改法**：响应新增 `neighbors_truncated: true`（任一节点邻居被截断即置位），docstring 三态语义补注；前端在截断时把「不可达」文案改成「在当前展开范围内未找到」。
- **版本**：`API_VERSION` bump（响应字段新增）
- **备注**：✅ 结论（Q8）：加**布尔标记** `neighbors_truncated`（向后兼容，推荐口径），不加第四态。`max_neighbors` 上限不提高，先让截断可见；姊妹单 FE-06 在这个标记之上做「扩大范围」按钮。

### WO-17 翻译记忆 `source='ai_qwen'` 硬编码
- **文件**：`routes/translate.py:368-370`
- **改法**：source 取自 `_ai_model()` 对应的后端名（local / online），而不是字面量。
- **版本**：`API_VERSION` bump（可与 WO-14/15/16 合并到一次 bump）
- **备注**：写入 `translation_tm.db`（用户库）的审计字段。⚠ 疑问：旧行已是 `ai_qwen`，是否需要一次迁移脚本纠正历史行？建议不迁（model 字段是真的，可追责），在 `tm_store.py:129` 注释写明。

### WO-18 `query_graph` JSON 列无容错 + 后缀 LIKE 未转义
- **文件**：`query_graph.py:240-247,420-421,462-465`；`ai_helper.py:759-762`
- **改法**：`json.loads` 包 try，坏行按空列表处理并 `app.logger.warning`（对齐 `ai_helper.query_word_info` 的现有写法）；后缀 LIKE 分支加 `ESCAPE '\'` + 转义 `%`/`_`（对齐 prefix 分支）。
- **版本**：`API_VERSION` bump
- **备注**：无取舍。⚠ 一行坏数据现在会让整个词条 500，这是「降级必须报数」纪律的漏网点，修法要带 warning 而不是静默空列表。

### WO-19 前端：全图模式作废令牌 + 节点展开 loading
- **文件**：`graph-module.js:772,828-830,1856-1933`
- **改法**：① `toggleFullNetwork` 加 `fullNetworkToken`（照 `radialReqToken`），迟到响应丢弃；② `expandNode` 用独立 `expanding` ref，不再复用全局 `loading`，模板对应拆分。
- **版本**：`APP_VERSION` bump
- **备注**：② 会动 `index.html` 的 `v-if="loading"` 结构，确认搜索主链路的 loading 语义不变（`app.js:843-847` 有「loading 由最新请求收尾」的注释，别破坏）。可并入 WO-06 的守卫覆盖。

### WO-20 前端：三处响应式 / computed 漏网
- **文件**：`vocab-module-v2.js:168-202`、`app.js:68-76`、`index.html:206,2384-2388`
- **改法**：① `getDeckList` → computed（照 `getVocabStats` 写法，挂 `todayRef`）；② `tabs` 改 `reactive` 或把 `iconImg` 挪进一个 ref map；③ `getQuizStats` 结果在渲染前存一次局部变量。
- **版本**：`APP_VERSION` bump
- **备注**：无取舍，V11.128 「模板 O(N) 改 computed」的收尾。① 影响最大（每次渲染 3-4 次 O(decks×words)）。

### WO-21 云同步在途期间防抖改动被吞
- **文件**：`vocab-sync.js:116-151`
- **改法**：`_pushing` 期间到达的 `scheduleSync` 置 `_dirty = true`；`syncPush` 收尾时若 `_dirty` 则立即再推一次。
- **版本**：`APP_VERSION` bump
- **备注**：⚠ 疑问：后端 `/api/vocab-sync` 是整体覆盖还是合并？若整体覆盖，补推一次是安全的；若合并，要确认不会把并发编辑冲掉。动手前先读 `vocab_sync.py` 的 push 处理确认（本审查未细读该路径）。

### WO-22 数据管道：静默吞错统一报数
- **文件**：`build_unified_db.py:209-212,292-295,371-374,431-434,525-528,665-666`；`morpheme_annotator.py:145`、`build_morpheme_index.py:193`、`build_vocabulary_network_index.py:66`
- **改法**：`if line_num <= 5: print` 模式改为「`errors` 计数 + 首 N 条样例 + 收尾打印总数」（照 `build_polarity.py:118-127`）；`import_categories` 的 `except Exception: continue` 加计数；`fetchall()` 改为迭代 cursor（省 ~1 GB 峰值）。
- **验收**：`check_data_scripts.py` 新增判据：目录内不许再有裸 `except Exception:\s*(continue|pass)`（豁免名单显式列出）。
- **版本**：不升版
- **备注**：这是全目录最普遍的系统性弱点（9 处），改法机械、风险低，是阶段二性价比最高的一张。✅ 结论（Q7）：新守卫 **block** + 显式豁免名单（审查未发现 `data_processing` 里裸 `except Exception` 的合理用途；先跑一遍判据看命中数，命中即进豁免评审）。

### WO-23 legacy 脚本隔离
- **文件**：`data_processing/build_unified_index.py`（v1）、`build_vocabulary_db.py`（v1）、`integrate_etymology_db.py`、`extract_wiktionary_english.py`
- **改法（三选一）**：A. 移入 `archive/`（仓库已有该目录与先例）；B. 原地加文件头 `DEPRECATED` 注记 + 启动时 `print` 警告；C. 修到与 v2 同质量
- **版本**：不升版
- **备注**：✅ 结论（Q6）：**选 A**，移入 `archive/`（仓库已有该目录与先例）。动手前先 grep `check_data_scripts.py` / `check_rebuild_contract.py` 等守卫有无按文件名引用它们；行数口径会变（`archive/` 不计入总行数），`AGENTS.md` §0 的规模数字要按「只许实量」规则重算。v1 `build_unified_index.py` 里**两个历史 P0 原样健在**（占位符入索引、relation_types 重复计数），误跑即产出带已知 bug 的索引——这是选 A 而非 B 的理由。C 不值得，v2 已经是替代品。

### WO-24 数据管道：三处机械修复
- **文件**：`run_wiktextract.py:63`、`extract_wiktionary_english.py:605-628`、`convert_oewn_to_wordnet_jsonl.py:127-138`
- **改法**：① kaikki 源文件 `.tmp → os.replace` 原子写；② iterparse 后 `elem.clear()` 同时清 root 子节点（或 `root.clear()`）；③ 实现文档承诺的 `ptr_bad_source` 计数并在收尾打印。
- **版本**：不升版
- **备注**：无取舍。③ 是 2026-11-26 报告 B1 修复时留的尾巴（修复本体已落地，统计没做）。② 若 WO-23 选 A 把 `extract_wiktionary_english.py` 归档，则可不做。

### WO-25 数据管道：三处语义判据（需领域判断）
- **文件**：`morpheme_processing/morpheme_semantic_router.py:477-493,467-474`；`morpheme_extractor.py:240-241,523-536`；`build_unified_index_v2.py:429-431`
- **改法**：① 关键词匹配从子串改为词边界（`\bon\b`），定位词素用独立词而非裸 `find`；② `{{af|…}}` 模板按位置判定前后缀（含连字符结尾 → suffix）；③ `'-' in form` 判据排除「两边都是字母」的普通连字符词。
- **版本**：不升版
- **备注**：⚠ **本卡不要在 WO-11 之前做**——三者都改变 `morpheme_id` / 图节点的生成结果，应与 WO-11 同一个重建窗口、一次性重建。③ 涉及 `state-of-the-art` 这类词是否该进 morphophonology 图，是产品判断，需要你定口径。

### WO-26 测试体系自洽五处
- **文件**：`check_architecture.py:444-482`、`check_js_guard_boot.py:41,97`、`_falsify_shortest_path.py`
- **改法**：① `--selftest` 失败 rc 2→1；② `check_js_guard_boot` 接 `_needs.module('node')` 判 SKIP，捕获 `TimeoutExpired`；③ ARCH-013 自证改用 `_falsify_io`（finally + 信号兜底），meta 不存在时不算过；④ `_falsify_shortest_path` 换用 `_falsify_io`；⑤ `check_falsify_hygiene` R1 加「必须用 `_falsify_io` 或等价三级保护」。
- **版本**：不升版
- **备注**：无取舍，四条都是「守卫自己别撒谎」。⑤ 会让现有自写还原的靶子红，先盘点有几个（审查只发现 1 个）。

### WO-27 形式守卫：graph_filter substring 与 ARCH-006
- **文件**：`check_graph_filter.py:88-137`、`check_architecture.py:243`
- **改法**：把 §2~§7 的 substring 断言改写为沙盒行为断言（`_js_sandbox.js` 加载 `graph-module.js`，喂筛选输入，断言输出）；ARCH-006 改 AST 判定「入口文件调用了 `make_console_safe`」。
- **版本**：不升版
- **备注**：✅ 结论（Q9）：**先只做 ARCH-006（小）**，§2~§7 登记为已知债务写进 `architecture/manifest.json`，等 WO-06 守卫落地后再评估是否改行为测试。约 20 条断言记录的是真实事故（43.4% 关系选不到），作为「事故墓碑」有价值，只是格式化即假红、防不住重构。姊妹单 AR-03（守卫标注验证深度）会让这类规则在汇总里显式标成 `existence` 级。

### WO-28 SDD diff 漏判（条件卡）
- **文件**：`sdd_experiment/sdd/diff.py:186-208,302-304`、`contract.py:44-65`、`delta.py:21-33`
- **改法**：`default` / `nullable` / `deprecated` 进归一化白名单并比较；method / path 变更归 BREAKING；schema 分支加 canonical 兜底；用例名消毒后碰撞判错。
- **版本**：不升版
- **备注**：❌ **条件卡，已作废**（Q5 选 B：SDD 标实验）。不领取。

### WO-29 配置与环境清理
- **文件**：`config/requirements.txt`、`config/requirements_web.txt`、`config/start_web.sh`、`tools/_build_v1126_evidence.py:15`、`build_app.py:24`、`encrypt_data.py:14`、`make_data_version.py:16`、`env.bat`
- **改法**：删 `config/` 下三份陈旧副本（或改成一行「见根目录 requirements.txt」）；`venv_rag` → `venv`；`env.bat` 的用户目录改到仓库外（或至少加注释提示 `.gitignore` 依赖）。
- **版本**：不升版
- **备注**：✅ 结论（Q10）：**删** `config/` 三份陈旧副本（或改成一行「见根目录 requirements.txt」）；`venv_rag` → `venv`；`env.bat` 是你本机的 D 盘脚本，**只加注释提示 `.gitignore` 依赖，不改值**。

### WO-30 守卫：CORS 与 KeyMissing 的回归网
- **文件**：WO-07 / WO-08 已各带守卫。本卡是把两条守卫接进 `run_all_guards.py` 并补靶子登记
- **版本**：不升版
- **备注**：若 WO-07/08 验收时已做，直接勾掉。

---

## 3. 阶段三：P3（5 张卡，机会性清理）

| 卡 | 范围 | 内容 | 备注 |
|---|---|---|---|
| WO-31 | `web_service/` 后端杂项 | `_TOKENS` 过期清扫、`with _conn()` 显式 close、lemmatize 重复键、`word_family.build_index` 连接泄漏、`setup_logging` 幂等、feedback GET 大小上限、三处良性竞态加锁、`queue.pop(0)` → deque、`relation_types` 死分支 | 全部无取舍；可拆成多次小 commit |
| WO-32 | 前端杂项 | ctx 假共享变量清理、`clozeCache` / `aiMessages` 上限、模板内 `prompt()`/`alert()` 改 toast、`<template v-for>` key、`radial-demo.html` 移出生产目录、favicon 瘦身 | ⚠ `radial-demo.html` 是否还作为开发演示在用？在用就移到 `tools/` 或 `docs/` |
| WO-33 | 前端可访问性 | 弹窗焦点圈禁 + Esc 关闭；评估全局 `14px !important` 与 px 字号 | ⚠ 改字号单位（px→rem）影响面全站，是产品决定；建议只做弹窗可访问性，字号留债 |
| WO-34 | 数据管道杂项 | `build_morpheme_index` 巨型槽 list→set、`build_wordfreq` 空行保护、`backfill_wordnet_relations` 原子落盘、wordnet 分支 etymology JSON 进文本列、`int.bit_count` 注释 | 无取舍；与 WO-25 同窗口 |
| WO-35 | SDD / 文档 | dict 形式 `additionalProperties`、多 content type、CommandAgent path 穿越校验、`shell=True`、`run_ai_experiment` 判据、`cmd_context` 退出码；文档手抄数字改「见 codegraph」 | ❌ SDD 部分作废（Q5 选 B）；**只剩文档部分**：手抄数字改「见 codegraph.json#stats」 |

---

## 4. 拍板记录（2026-11-30，按审查方建议采纳；标 ⏳ 的仍需你提供事实）

| # | 问题 | 结论 | 备注 |
|---|---|---|---|
| Q1 | WO-07：安卓端或任何工具是否**跨源**调用本服务？ | ✅ **否**。开发者确认安卓端是**独立单机 APP、不在线连服务器** → WO-07 选 **A+C**：删 `CORS(app)` + 删 `flask-cors` 依赖 + 写接口 `Sec-Fetch-Site`/`Origin` 校验 | 与姊妹单 AR-04 是同一件事，只做一边 |
| Q2 | WO-10：kaikki `forms`→`morphemes` 是刻意的吗？ | ⏳ **需要你回忆设计意图** | 刻意 → 只改 `schema.json` 注释、降 P3；非刻意 → 改脚本 + 并入重建 |
| Q3 | WO-10 / 11 / 25：下一次主库与词素索引重建在什么时候？ | ⏳ **需要你定窗口** | 三张卡只改脚本，生效靠重建；建议合并到一个窗口 |
| Q4 | WO-11：`_infer_language` 替换硬编码后的准确率未审 | ⏳ **等测量**：WO-11 开工时先抽样对比前后分布，数字出来再定是否接受 | |
| Q5 | WO-12：SDD 继续投入（A）还是标实验（B）？ | ✅ **B**：标实验 + ACC-002 降 warn。WO-28 / WO-35 的 SDD 部分作废 | 近期无「用 SDD 管真实接口」的计划 |
| Q6 | WO-23：legacy 脚本归档（A）/ 加注记（B）/ 修到 v2（C）？ | ✅ **A**：移入 `archive/`，先 grep 守卫有无按文件名引用 | 行数口径会变（`archive/` 不计入） |
| Q7 | WO-06 / WO-22：新守卫 block 还是 warn？ | ✅ **block + 显式豁免名单** | |
| Q8 | WO-16：截断用布尔标记还是第四态？ | ✅ **布尔** `neighbors_truncated`（向后兼容） | 姊妹单 FE-06 在此之上做「扩大范围」按钮 |
| Q9 | WO-27：graph_filter substring 断言改行为测试值不值？ | ✅ **先只做 ARCH-006**；§2~§7 登记为已知债务，等 WO-06 落地后再评估 | |
| Q10 | WO-29：`config/` 删还是留指针？`env.bat` 动不动？ | ✅ 删 `config/` 三份副本；`env.bat` 只加注释不改值 | `env.bat` 是你本机脚本 |
| Q11 | 版本号：每卡一 bump 还是每阶段一 bump？ | ✅ **每卡一 bump**（沿用现状，可追溯） | 只动 tests/docs/data_processing 的卡不升版 |

**派生结论**：Q1 关闭后，整改单里所有「为安卓端保留兼容」的顾虑作废，桌面 API 按需演进。姊妹单 AR-06（安卓 API 剖面冻结）随之作废，改为文档卡——把「安卓端不调用本服务」写进 `docs/HANDOFF.md` 与 `AGENTS.md`，替换现在「走 V11.118 接口」的旧口径。

---

## 5. 依赖与推荐顺序

```
WO-01 ─┐
WO-02 ─┤
WO-03 ─┼─► WO-06（守卫，收口 WO-03/04/05）
WO-04 ─┤
WO-05 ─┘
WO-07（Q1 已关闭：删 CORS + 写接口校验）
WO-08a ─► WO-08b ─► WO-30
WO-09
WO-10（⏳ 待 Q2 设计意图 / Q3 重建窗口）──┐
WO-11（⏳ 待 Q3 窗口 / Q4 测量）──────────┼─► 同一重建窗口 ◄── WO-25 ◄── WO-34
WO-23（Q6：归档）────────────────────────┘
WO-12（Q5 已关闭：选 B 标实验）──► WO-28 ❌作废 / WO-35 只剩文档部分
WO-13
```

**推荐领取顺序**：WO-01 → WO-04 → WO-03 → WO-05 → WO-06 → WO-02 → WO-09 → WO-13 → WO-08a → WO-08b → WO-07 → WO-11 → WO-10 → WO-12。
前五张是前端小修（每张 ≤ 15 行）+ 守卫收口，先把「换词竞态」这条线一次关死；WO-07 现在无阻塞；WO-10/11 各自卡在 Q2/Q3 上（需要你提供事实），不阻塞其他卡；WO-12 选 B 后半天可完。

---

## 6. 完成定义（整张工单）

- [ ] 阶段一 13 张卡全部 ☑，每张在 `docs/HANDOFF.md` 交接日志有带时间戳的开工/收工行
- [ ] Q2 / Q3 / Q4 三项事实补齐（其余已按建议关闭）；执行中若推翻 §4 结论，在 §4 追加一行而不是改写
- [ ] `run_all_guards.py` 全量：FAIL 0 / CRASH 0 / LIE 0，新增守卫的前向+反向靶子全 HIT
- [ ] `tests/check_architecture.py` 归零（含 WO-13 后的三条 delegated 规则真执行）
- [ ] `CODE-REVIEW-2026-11-30.md` 顶部加「修复状态」段，与 2026-11-26 报告的做法一致
- [ ] 若发生重建：`REBUILD-STATUS.md` 的行数读数更新，并与报告 §数据管道 的「修后预期」逐项对账
