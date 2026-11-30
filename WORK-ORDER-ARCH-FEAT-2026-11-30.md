# 工单 WO-ARCH-2026-11-30：架构调整与功能候选池

- **来源**：全量审查（`CODE-REVIEW-2026-11-30.md`）后的架构 / 功能建议，2026-11-30 对话中确认单独立单
- **性质**：**候选池 + 待办**。不是整改——这里的卡不修 bug，而是「把一类 bug 变得不可能」或「复用现有数据加一层薄 UI」
- **规模**：8 张架构卡（AR-01~08，其中 AR-06 已改为文档卡）+ 8 张功能卡（FE-01~08；FE-07/08 为「事实 / 推测边界」配套卡）
- **状态**：☐ 未开工
- **与整改工单的关系**：`WORK-ORDER-2026-11-30.md`（WO-xx）**优先**。本单的卡凡与 WO 卡重叠或依赖的，备注里已标明先后；两张单不要同时领同一文件域的卡
- **约束**：模块化单体（不拆服务）、`vocabulary.db` 永远只读、AI 不产生事实、前端不存「代码 → 文案」映射

---

## 0. 执行规则

沿用 `WORK-ORDER-2026-11-30.md` §0 全部规则（一次一卡、先复现、配守卫与靶子、版本号规则、单卡 ≤ 5 个生产文件、push 由开发者指定）。本单额外两条：

1. **架构卡必须先写一条守卫证明「现状有洞」**（守卫先红），再改结构让它转绿。没有这条红绿记录的架构卡不算完成——否则无法证明调整解决了真实问题。
2. **功能卡先量数据覆盖率再动手**：写一个 `tests/measure_*.py`，抽样主库 / 小库算「多少词能用到这个功能」。覆盖率低于阈值（卡内自定）就先登记为候选、不做 UI。

---

## 1. 阶段一：基础设施（架构，6 张卡）

### AR-01 换词票据升级为「词上下文纪元」
- **文件**：`frontend/vue_latest/js/utils.js`（`createSeqTicket` 旁加 `createWordEpoch`）、`app.js`（`resetDetailTranslation` 处一次 `epoch++`）、`morphology-module.js`、`family-module.js`、`confusables-module.js`、`path-module.js`、`etymology-story-module.js`、`graph-module.js`（全图）
- **改法**：`ctx.wordEpoch = { current: 0, bump(){...}, stamp(){ return current }, isStale(s){ return s !== current } }`。各按词加载的模块：发请求前 `var stamp = ctx.wordEpoch.stamp()`，回调首行 `if (ctx.wordEpoch.isStale(stamp)) return`。模块内自己的 `_seq` 保留给「同词内重复点击」的局部竞态，**换词作废统一交给纪元**。
- **验收**：守卫 `check_frontend_word_epoch.py`：AST 判定「读 `wordInfo.word` 发请求的 `.then` 回调首行必须有 `isStale` 比对」；前向靶子删任一处 → 红；无头用例：WO-03/04/05 的三个串台场景全绿。
- **版本**：`APP_VERSION` bump
- **备注**：**与 WO-03/04/05/06 的关系**：那几张是「按现有 `_seq` 模式逐个补」，本卡是「换一种不靠记性的模式」。✅ 结论（QA1）：先做 WO-03~06 止血，本卡作为后续统一重构；WO-06 的守卫判据在本卡落地后改成「纪元比对」。

### AR-02 请求校验单一实现
- **文件**：新增 `web_service/http_args.py`；改 `routes/graph.py`（`_int_arg` 迁入）、`prefix_search.py`（`clamp_limit` 调用点）、`vocab_sync.py`（`_int_field` 迁入）、`routes/app.py`、`routes/translate.py`、`routes/ai_routes.py`
- **改法**：`http_args` 提供 `int_arg(name, default, lo, hi)`、`str_arg(name, default, max_len)`、`json_object_body()`（非对象 / 坏 JSON → 抛 `BadRequest(field, msg)`，由 `errorhandler` 统一翻成 400 `{error, field}`）。所有路由只经它读 `request.args` / `request.get_json`。
- **验收**：守卫 `check_http_args.py`：AST 扫 `routes/*.py` + `vocab_sync.py`，出现裸 `request.args.get` / `request.get_json` / `int(request.args` 即红（豁免名单显式）。`run_fixture_smoke.py` 的坏输入用例全 400。
- **版本**：`API_VERSION` bump
- **备注**：**与 WO-14 的关系**：WO-14 是逐处修 5 个 500；本卡做完 WO-14 自动完成大半。✅ 结论：先 WO-14 止血（5 处各自改，当天完），本卡随后收口，拆 AR-02a / AR-02b 两张（新模块 + graph/prefix/vocab ｜ 其余三个路由）。

### AR-03 守卫标注验证深度
- **文件**：`architecture/manifest.json`（每条 invariant 加 `depth`）、`tests/check_architecture.py`（输出列加 depth）、`run_all_guards.py`（汇总按 depth 分列）
- **改法**：`depth ∈ {behavior, structural, existence}`。behavior = 真跑代码断行为（`check_translate_ledger`、`check_shortest_path`）；structural = AST / 契约对账（`check_skip_contract`、`check_route_table`）；existence = 文件 / 字符串存在（`chk_delegated` 现状、`check_graph_filter` §2~§7）。
- **验收**：汇总输出形如 `PASS 51 (behavior 30 / structural 15 / existence 6)`；`chk_delegated` 三条在 WO-13 修复前显示 `existence`，修复后变 `structural`。
- **版本**：不升版
- **备注**：几乎零成本、不改任何判据，只是让「PASS」这个词可被外人读懂。✅ 结论（QA3）：`existence` 级规则在汇总里**单列一行黄字**。本单推荐第一张领的卡。

### AR-04 本机信任模型集中化（= WO-07 的结构版）
- **文件**：`web_service/flask_app.py` 或新 `web_service/trust.py`；`routes/ai_routes.py:191`、`routes/app.py:243-245`（现有 loopback 判据迁入）
- **改法**：`@app.before_request`：方法 ∈ {POST, PUT, DELETE, PATCH} 时校验 `Sec-Fetch-Site`（非 `same-origin`/`none` → 403）；缺头时退到 `Origin` 比对 `Host`。删 `CORS(app)`。`_is_loopback_addr` 保留为第二道。
- **验收**：`check_trust_model.py`：带 `Origin: http://evil.example` 的 POST 全部 403；同源 200；无头（curl / 原生客户端）200；前向靶子删钩子 → 红。
- **版本**：`API_VERSION` bump
- **备注**：**就是 WO-07 的选项 A+C**，不要做两遍。✅ 结论（2026-11-30）：安卓端为独立单机 APP，**没有任何跨源消费者** → 走全量方案（删 CORS 头、删 `flask-cors` 依赖、写接口校验）。`requirements.txt` 与 `etymology_rag.spec` 的 excludes 同步更新；`check_secrets` / 打包体检会验证依赖删除没有牵连。

### AR-05 小库访问层统一
- **文件**：`web_service/opendb.py`（加 `DegradeError` + `open_small(name)` 上下文管理器 + `REASON` 枚举）、8 个小库模块、`routes/translate.py`
- **改法**：`with open_small('collocations') as db: if not db.available: return _empty(w, db.reason)`。统一产出 `available / reason`；`reason` 词表收成一处：`db-off / db-missing / db-empty / db-broken / key-missing`。
- **验收**：守卫：AST 判定 8 个模块不许再直接 `opendb.connect_ro`；`KeyMissing` 注入下 8 端点 + `/api/translate` 全 `available:false`。
- **版本**：`API_VERSION` bump
- **备注**：**必须在 WO-08a/08b 之后**（那两张先把 `KeyMissing` 堵上并写好守卫；本卡是在守卫保护下做结构收口）。改动面 10 文件 → 拆 AR-05a（opendb + 4 库）/ AR-05b（4 库 + translate）。新 `reason` 值 `key-missing` 是前端可能要认识的文案键——按「前端不存文案映射」规则，文案由接口下发。

### AR-06（原「安卓 API 剖面冻结」—— 已作废，改为文档卡）
- **状态**：原卡作废（QA2，2026-11-30）。安卓端是独立单机 APP、不在线连服务器，不存在需要冻结的接口剖面。
- **新内容（文档卡）**：在 `docs/HANDOFF.md` 冻结标记段补一行事实——「安卓版 = 独立单机 APP，**不调用**本仓库的 Flask 服务；需要数据时按数据格式对接，不按 HTTP 接口对接」。同时把 `AGENTS.md` §0 里「安卓版另立工程…走现有 API_VERSION 的接口」这句改成同样的口径。
- **文件**：`docs/HANDOFF.md`、`AGENTS.md`（仅文档）
- **验收**：两处口径一致；`check_version_sync.py` / `check_paths.py` 不受影响（纯文字改动）。
- **版本**：不升版
- **备注**：现在两份文档的字面意思是「安卓走 V11.118 接口」，与事实不符，会让下一个 Agent 或协作者去为安卓端冻结接口、或在改 API 时做不必要的兼容。按 HANDOFF 规则，改它要先在「1 锁」登记。

---

## 2. 阶段二：功能（8 张卡，全部复用现有数据）

> FE-07 与 FE-08 是一对：**FE-07 标「事实从哪来」，FE-08 标「哪些不是事实」**。它们把「词汇知识由数据库产生、AI 不产生事实」这条产品选择从纪律变成用户看得见的东西。

### FE-01 易混词辨析卡导出 Anki
- **文件**：`frontend/vue_latest/js/confusables-module.js`、`anki` 导出模块、`index.html` 易混词块
- **改法**：易混词面板加「导出辨析卡」：每对 `(word, confusable)` 生成一条笔记，正面 = 两词 + 音标骨架差异高亮，背面 = 各自释义（释义来自现有 `/api/word/<w>` 元数据，不在前端拼事实）。
- **验收**：`check_anki_confusable.py`：导出文本可被 Anki 导入（字段数 / 分隔符合规）、无 `available:false` 的词混入；无头用例点按钮产生 N 条。
- **版本**：`APP_VERSION` bump
- **备注**：先量覆盖率：`measure_confusable_coverage.py` 抽样 1 万词，有 ≥1 个易混词的比例。✅ 结论（QA5）：阈值 **≥ 15%** 才做 UI，低于则只登记候选。释义字段若需新接口（批量取两词释义），要走契约先行。

### FE-02 用户修正译文写回翻译记忆
- **文件**：`frontend/vue_latest/js/translation-module.js`、`index.html` 译文旁「改」入口、新路由 `POST /api/translate/correct`（契约先行）、`tm_store.py`（`source='user'` 写入与优先命中）
- **改法**：用户改完提交 → TM 写入 `(text, corrected, source='user')`；`lookup` 时 `source='user'` 行优先于 `ai_*` 行。写路径只落 `translation_tm.db`（用户库），不碰只读库。
- **验收**：`check_translate_ledger.py` 扩：用户行优先命中、守恒律不破（用户行不计入 AI 账本）；守卫钉「用户行永不被 AI 行覆盖」。
- **版本**：`API_VERSION` + `APP_VERSION` 双 bump
- **备注**：**依赖 WO-17**（source 口径先理顺，否则用户行和硬编码 `ai_qwen` 混在一起分不清）。✅ 结论：v1 不做「撤销修正」（TM 行可删，但 UI 不给入口），后续按需再加。

### FE-03 词素填空测验
- **文件**：`frontend/vue_latest/js/quiz-module.js`（或新 `morph-quiz-module.js`）、后端取词素接口（现有 `analyze_morphology` / `words.morphemes_by_source`）
- **改法**：新题型：给单词 + 释义，选项为该词的词素（含干扰项：同族其他词的词素），问「哪个词素贡献了 X 义」。事实全部来自 morpholex / kaikki 模板，AI 不参与出题。
- **验收**：`check_morph_quiz.py`：题目答案可在 `morphemes_by_source` 里逐条对上；干扰项不许含正确答案；空数据不出题（`quizFinished` 不置位）。无头用例跑通一轮。
- **版本**：`APP_VERSION` bump（若需新接口则加 `API_VERSION`）
- **备注**：⚠ **先量覆盖率**：`measure_morpheme_coverage.py`——词表常用词（zipf ≥ 4）里有带 `type` 词素的比例。**与 WO-11 强相关**：`morpheme_extractor` 的伪造 `language_hint` 修好之前，题目里的「来源语言」字段不可信——要么本卡等 WO-11 重建后做，要么题目不露出语言维度。

### FE-04 音近辨听练习
- **文件**：`confusables.py`（`phoneme_skel` 最小对立对筛选）、`us_pron.py`（已有音频 / 音节）、quiz 模块新题型
- **改法**：从易混词里取音段差 ≤ 2 的词对，播放其一，四选一。语音用现有 `speech` 模块的 TTS / 本地音频。
- **验收**：`check_minimal_pairs.py`：筛出的词对音段骨架差在阈值内；无可用词对的词不出题。
- **版本**：`APP_VERSION` bump（筛选在后端则加 `API_VERSION`）
- **备注**：先量：有音段差 ≤ 2 易混词的词占比。⚠ TTS 质量未审——若现有 `speech` 是浏览器 TTS，辨听练习的可信度要实测几例再定。

### FE-05 一键诊断包
- **文件**：`routes/app.py`（feedback 旁加 `POST /api/app/diag-pack`）、`crashlog.py`（读尾部）、`/api/data-status`（复用）、`run_all_guards.py`（提供「只读汇总」入口）、前端反馈弹窗
- **改法**：用户点「附带诊断信息」→ 后端打包 JSON：版本号、`data-status`、crash.log 尾 200 行、守卫汇总（PASS/SKIP/FAIL 计数，不含输出正文）、OS 信息；随 feedback 一并写入 `paths.log_dir()`。
- **验收**：`check_diag_pack.py`：包内不含密钥（`check_secrets` 口径）、不含用户词表内容、大小上限；守卫靶子注入一行 `sk-` → 红。
- **版本**：`API_VERSION` + `APP_VERSION` 双 bump
- **备注**：隐私边界——crash.log 尾部可能含查过的词。✅ 结论（QA6）：**默认不勾 + 提交前可预览**。

### FE-06 最短路径「渐进展开」
- **文件**：`routes/graph.py`、`query_graph.py`（接受更大的 `max_neighbors`，上限 1000）、`path-module.js`
- **改法**：响应带 `neighbors_truncated` 时，前端显示「在当前范围内未找到路径 — 扩大范围」按钮，点击以 2× `max_neighbors` 重发（上限两次）。
- **验收**：无头用例：截断 → 按钮出现 → 点击 → 重发参数正确；守卫钉「`reachable:false` 且 `neighbors_truncated:true` 时文案不许是『不可达』」。
- **版本**：`API_VERSION` + `APP_VERSION` 双 bump
- **备注**：**依赖 WO-16**（`neighbors_truncated` 字段先落地）。可合并为一张做，但 WO-16 在整改单里，按「整改优先」先做那边。

### FE-07 来源徽标：让「事实」与「推测」的边界看得见
- **背景事实**（审查核实）：关系区已有「按数据源分组」视图（`index.html:1587`，`relationsBySourceView` 按 `src` 分组），但**合并视图里单条关系没有来源标记**；词素 / 词源 / 发音 / 例句等其他面板也没有。后端 `metadata` 已有 `morphemes_by_source` 等 `*_by_source` 结构，`relations` 表每条都带 `sources`——**数据早就在，只差露出来**。
- **文件**：`index.html`（合并视图条目 + 各面板条目加徽标位）、`relation-module.js` 与各展示模块（取 `sources` / `*_by_source`）、`style.css`（徽标样式，颜色只按来源分，不按 AI/非 AI 分）、`routes/word.py`（若某字段未下发 sources 则补，契约先行）
- **改法**：每个事实条目带一个小徽标（OEWN / kaikki / ecdict / MorphoLex / OANC / CMUdict…），hover 显示「来源 + 该源对这条关系的贡献方式」。文案由接口下发（前端不存「代码 → 文案」映射，沿用铁律）。**只标事实通道，不标 AI 通道**（AI 通道由 FE-08 负责标）。
- **验收**：`check_source_badges.py`：对夹具库里 50 个样本词，每个面板渲染出的条目数 == 带 sources 的条目数（无来源的条目不许静默混入）；前向靶子去掉某面板的徽标绑定 → 红。无头用例：多源合并的释义条目显示 ≥2 个徽标。
- **版本**：`APP_VERSION` bump（若补下发字段则加 `API_VERSION`）
- **备注**：先量覆盖率：`measure_source_coverage.py`——主库 `relations` 带 `sources` 的比例（审查未量，预期接近 100%，因为去重逻辑按 sources 合并）、`words` 各 `*_by_source` 字段的非空率。✅ 结论：**覆盖率 ≥ 90% 的面板才加徽标**，低于的面板登记为「来源待补」。设计原则：**徽标颜色不暗示可信度**（没有依据说 OEWN 比 kaikki 更可信），只区分来源。

### FE-08 AI 推测标注：零引用时不许冒充事实
- **背景事实**（审查核实，`ai_helper.py:2610-2673`）：`ask()` 查库后 `word_infos` 为空（词不在库 / 全部查询出错）时**不短路**，仍把近乎空的上下文发给 LLM；模型只能凭参数记忆作答。响应里 `citations` 为空、`_append_references_section` 什么都不追加，但前端拿到的是普通 `answer`，**无法区分「有库内依据」与「AI 回忆」**。系统提示词已写「除此之外的一切你都不知道」（:96），也点名了空类别（:2368），但那是软约束，模型仍可能编。
- **文件**：`ai_helper.py`（`ask()` 响应加 `fact_coverage` 块；零引用分支）、`routes/ai_routes.py`（契约）、`ai-module.js` + `index.html`（AI 消息按 `fact_coverage` 分级渲染）、新 `tests/check_fact_coverage.py` + `_falsify_fact_coverage.py`
- **改法**：响应新增 `fact_coverage: { level: 'backed' | 'partial' | 'none', citations: n, words_queried: k, words_found: m, empty_categories: [...] }`。三档渲染：`backed`（每个被问词都命中库）→ 正常；`partial`（部分词不在库）→ 答案顶部一条「以下词库内无数据：…，相关内容为 AI 推测」；`none`（零命中）→ 答案整体套「AI 推测 · 未经词源库核实」外框，**视觉上与事实通道明确分开**，并给「查看 AI 为何没有库内依据」展开（显示 `empty_categories` 与 `query_errors`）。`none` 档**不写入翻译记忆、不进任何缓存**，不污染事实链路。
- **验收**：守卫：① 夹具库造一个不存在的词 → `fact_coverage.level == 'none'`，且 `citations == []`；② 造一个在库词 → `backed`；③ 前向靶子把 `none` 分支删掉让 LLM 照答且不标 → 红；④ 无头用例：`none` 档消息 DOM 带 `data-coverage="none"` 属性。另：`answer_available` 语义不变（它区分的是「AI 失败说明」）。
- **版本**：`API_VERSION` + `APP_VERSION` 双 bump
- **备注**：✅ 结论：**`none` 档「标注后回答」而不是拒答**——生僻词 / 新词让 AI 答并明示是推测，比死路有用；铁律只是「不许把推测当事实」，不是「不许推测」。⚠ 若你更保守，可改为 `none` 档直接 `answer: None` + 提示「词源库无此词」，一行配置可切，建议先做标注版看用户反馈。另：`partial` 档的「相关内容为 AI 推测」只能标到**词级**（哪些词没命中），标不到**句级**——做不到句级就不要假装做到，UI 文案写「涉及以下词的部分」即可。本卡与 FE-07 配套：FE-07 标事实从哪来，FE-08 标哪些不是事实。

---

## 3. 阶段三：长期（2 张卡，建议功能线暂停时做）

### AR-07 `ai_helper.py` 拆上下文构建器
- **文件**：`web_service/ai_helper.py`（3100+ 行）→ `web_service/ai/context_builders/{morphemes,etymology,wordnet,collocations,pronunciation,...}.py` + 注册表；prompt 模板改 `ai/prompts/*.md` 数据文件
- **改法**：`build_context` 变成「遍历注册表 → 各构建器产出块 → 按序拼接」。每个构建器自带守卫（如「不含 `type` 的条目不许进词素块」）。prompt 模板从代码剥离后可被 `check_prompt_contracts.py` 静态审（禁用词、必含字段）。
- **验收**：现有 `check_ai_*` 守卫全部不动仍绿；`build_context` 输出对固定 50 词快照前后逐字节一致（纯重构）；`API_VERSION` 不动。
- **版本**：不升版（纯重构，接口零变化）—— 但 `APP_VERSION` bump 以便追溯
- **备注**：全仓最难维护的一块，也是最贵的重构。⚠ 前提：**先有 50 词快照基线**（`tests/measure_context_snapshot.py`），否则无法证明「纯重构」。建议排在阶段一 / 二全部完成之后。

### AR-08 数据管道血缘清单
- **文件**：新增 `data_processing/pipeline.json` + `_lineage.py`（记录脚本指纹 / 输入哈希 / 产物哈希）；`build_unified_db.py` / `build_unified_index_v2.py` / `run_wiktextract.py` / `backfill_*.py` 接入；`build/windows/make_data_version.py`（把血缘写进 `DATA_VERSION.json`）
- **改法**：每步开始时 `_lineage.begin(step)` 记输入文件 sha256 + 自身源码 `ast_fingerprint`，结束时记产物 sha256，追加进 `DATA_VERSION.json.lineage[]`；`tools/fetch_sources.py --check` 扩成「全链路校验」：任一环的产物哈希与下一步的输入哈希对不上 → 红。
- **验收**：守卫 `check_lineage.py`：手工截断一个中间产物 → 红；前向靶子跳过某步的 `begin` → 红。
- **版本**：不升版
- **备注**：D-07（源文件非原子写、被截断无人知）与 D-02（静默少几十万词）的结构性解法。✅ 结论（QA4）：**先主链路 4 步**（kaikki → wordnet.jsonl → unified_index_v2 → vocabulary.db），8 个小库随后按同一机制接入。

---

## 4. 拍板记录（2026-11-30，按审查方建议采纳；标 ⏳ 的仍需事实）

| # | 问题 | 结论 | 备注 |
|---|---|---|---|
| QA1 | AR-01：先做 WO-03~06 止血，还是直接上纪元？ | ✅ **先止血**：WO-03~06 逐个补票，AR-01 作为后续统一重构 | 省₁次 7 文件同动的风险；WO-06 的守卫在 AR-01 落地后改判「纪元比对」即可 |
| QA2 | AR-06：安卓端是直连这台 Flask，还是另有后端？ | ❌ **AR-06 作废**。开发者确认：**安卓端是独立单机 APP，不在线连服务器**，不调用本服务 | 改为一张文档卡（见 AR-06 新内容）：把这个事实写进 HANDOFF，防止后人再按「安卓走 V11.118 接口」的旧字面理解去冻结接口 |
| QA3 | AR-03：`existence` 级规则在汇总里要不要单列黄字？ | ✅ 要 | 标注没有约束力就等于没标 |
| QA4 | AR-08：血缘覆盖范围 | ✅ 先主链路 4 步（kaikki → wordnet.jsonl → unified_index_v2 → vocabulary.db），小库随后 | |
| QA5 | FE-01/03/04/07：数据覆盖率阈值 | ✅ FE-01 ≥ 15%、FE-07 ≥ 90%；FE-03 / FE-04 **先量再定**（阈值等测量结果） | 量出来低于阈值的只登记候选，不做 UI |
| QA6 | FE-05：诊断包默认是否附带、能否预览 | ✅ 默认不勾 + 提交前可预览 | |
| QA7 | 功能卡是否受计划书约束 | ✅ 是：FE 卡动手前先登记进 `docs/VOCAB_AGENT_ROADMAP.md`「四档候选」 | 计划书是唯一事实来源，只写意图与验收 |
| QA8 | FE-08：零引用（`none` 档）时 AI 是「标注后回答」还是「拒答」？ | ✅ **标注后回答**：答案套「AI 推测」外框、不写翻译记忆、不进缓存 | 生僻词 / 新词给推测比死路有用；想保守可一行配置切成拒答 |

**派生结论**（由 QA2 的事实直接推出，不再需要单独拍板）：
- **AR-04 走全量方案**：删 `CORS(app)` + 删 `flask-cors` 依赖 + 写接口 `Sec-Fetch-Site`/`Origin` 校验。没有任何跨源消费者，不需要保留 CORS 头。
- 整改单 **Q1 同步关闭**（见 `WORK-ORDER-2026-11-30.md` §4）。
- 整改单里「安卓端走 V11.118 接口」相关的一切兼容顾虑作废；桌面 API 可以按需演进，不必为安卓端冻结剖面。

**审查方的优先级建议**（如果只做三件）：**AR-01 + AR-02 + AR-03**。AR-01 消灭一整类回潮（竞态），AR-02 让 WO-14 以后不再出现，AR-03 几乎零成本却让 8 万行测试体系的可信度能被外人读懂。AR-07 最值得做但最贵，等功能线再停一停。功能里性价比最高的是 **FE-01 和 FE-03**（都只加一层薄 UI）；**最能体现产品立场的两张是 FE-07 + FE-08**（事实 / 推测边界可见化），建议成对做、FE-08 先于 FE-07（先把「会冒充事实」的口子堵上，再把事实的来源露出来）。

---

## 5. 依赖与推荐顺序

```
整改单 WO-07 ─────────► AR-04（同一件事，二选一；QA2 已关闭 → AR-04 走全量方案）
整改单 WO-08a/b ──────► AR-05a ─► AR-05b
整改单 WO-14 ─────────► AR-02a ─► AR-02b
整改单 WO-16 ─────────► FE-06
整改单 WO-17 ─────────► FE-02
整改单 WO-11（重建）──► FE-03（或 FE-03 不露语言维度）
整改单 WO-03~06 ──────► AR-01（QA1：先止血后统一）

独立可随时领：AR-03（零成本，首推）、AR-06（文档卡，首推）、FE-01、FE-04、FE-05、**FE-08 → FE-07**（配套，互不依赖整改卡）
最后：AR-08、AR-07
```

**推荐领取顺序**：AR-03 → AR-06（文档卡，10 分钟）→ FE-08 → FE-07 → FE-01 → FE-05 → AR-02a/b → AR-04 → AR-05a/b → FE-06 → FE-02 → FE-04 → FE-03 → AR-01 → AR-08 → AR-07。
AR-03 几乎零成本先做；AR-06 只是改两句文档、但能防止后人再为安卓端做无用功；FE-01 / FE-05 不依赖任何整改卡；其余按依赖链排。

**只做三件的话**：AR-01 + AR-02 + AR-03（理由见 §4 末尾）。

---

## 6. 完成定义

- [ ] 每张架构卡有「守卫先红 → 结构改 → 转绿」的记录（写进 HANDOFF 交接日志）
- [ ] 每张功能卡有 `measure_*` 覆盖率数字 + 「≥ 阈值才做」的判定记录
- [ ] QA1~QA8 的结论已写入 §4（2026-11-30）；若执行中有推翻，在 §4 追加一行而不是改写
- [ ] 功能卡若被采纳，`docs/VOCAB_AGENT_ROADMAP.md` 增「四档」段落（只写意图与验收，不抄实现）
- [ ] `run_all_guards.py` 全量 FAIL 0 / CRASH 0 / LIE 0；新增守卫的前向 + 反向靶子全 HIT
