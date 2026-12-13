# AGENTS.md —— 给所有 AI 编码助手的通用契约

本文件是**仓库级规则**，任何 AI 助手（WorkBuddy / CodeBuddy / Cursor / Copilot）在本仓库工作时都必须遵守。
它的存在只有一个目的：**让每个新会话用最小的上下文开始干活**，避免为了理解代码把整个仓库读一遍。

---

## 0. 三十秒了解这个项目

词源智能 RAG：基于词源学的英语词汇学习系统。数据高度结构化（词素、派生关系、例句），
AI 只组织语言、不产生事实。前端 Vue 3（**CDN 方式，无构建步骤**），后端 Flask + SQLite。
**约 13.6 万行（135,913），模块化单体**（不要因为规模考虑微服务）。
（2026-11-26 V11.134 实测：**135,913** —— 代码审核修复：① 数据重建两个污染源（OEWN 词级指针 source 半段、kaikki 语言正则 63.6% 丢失）；② 后端图谱参数/上限、连接 `finally`、`--ai-key` 不落盘、坏输入 400；③ SDD 契约 diff / 磁盘审计 / `allow_exec` 补齐；④ 前端翻译换词票据、例句与关系筛选空态；新增 `tests/check_data_scripts.py` 与 7 条 SDD 回归；第九十七次 → V11.134，两套号同步）
（2026-11-25 V11.133 实测：**134,310** —— ① 守卫的**结论出口**补上最后一个环：S5 只审「有 `__main__` 块」的那 66 个，2 个走**模块级** `sys.exit(...)` 的守卫（`check_us_syllables` / `check_version_sync`）一个判据都没有 —— 写成 `print` 跑到文件末尾就是 rc=0，`sys.exit(0)` 更糟（判据红成一片也是 rc=0）。`check_skip_contract` 加 **S6**（每个 `check_*.py` 必须落进「`__main__` 交给 `sys.exit(main())`」或「顶层 `sys.exit(...)`」之一）/ **S7**（顶层出口的**实参不许是常量**：`sys.exit(int('0'))` 也算，被调用的函数名不算状态；`if FAIL: sys.exit(1)` 这种早退判红 —— 成功路径于是跑到文件末尾、退出码恒为 0）；判据抽成纯函数 `classify()`，只为让「两种出口都没有」这条分支能被自测喂到（仓库里一个实例都没有）；靶子 4 → **6 前向 + 1 反向全 HIT**。② 一条 known debt 还掉：`collocation._RE_CACHE`（模块级无上限 dict，键 = 中心词与每条搭配词）→ `functools.lru_cache(maxsize=1024)` —— **本版唯一改动的生产代码**，接口零变化，`API_VERSION` 因此仍停在 V11.126；`check_concurrency` §1 的登记表撤掉它（容器已不存在），新增 **§1b** 专抓 `functools.cache` / `lru_cache(maxsize=None)`（状态在装饰器闭包里，§1 的普查看不见 = 看不见的无界缓存），§3 的后置断言改成直接量 `cache_info()`（maxsize 1024 / currsize 8 / 8 线程 × 60 轮 hits 3,832）；靶子 4 → **5 前向 + 1 反向全 HIT**。夹具冒烟 **33 条 / 69 项非空覆盖与基线逐项一致**）
（2026-11-25 V11.132 实测：**134,001** —— 22 个守卫缺主库时不再崩，改成 `[SKIP]` + rc=2（`tests/_needs.py` 是唯一判据实现；`check_ai_modes` 另加 `BackendWontStart` 区分「起不来」与「断言红了」）；顺带查出**入口不交退出码**（裸 `main()` 让 `return 2` 出不去）并把`check_skip_contract` 加了 S5；新增 `check_concurrency.py`（递归普查 5 个模块级可变全局 + 三套并发策略判据 + 8 线程压测）+4 前向 1 反向靶子。+949 全在 `tests/`。（2026-11-25 V11.131 实测：**133,052** —— `feature/morphology-databases` 分支：① `run_all_guards` 的三条判据会撒谎 —— `check_translate_ledger` §5 故意抛 `guard-boom` 被记成 CRASH（判据从「输出里有 traceback」改成「traceback 在**末尾**」）、6 个守卫用 `x` 打失败项而 `FAIL_MARK` 只认 `✗`（它们的 LIE 永远抓不到）、`rc=2` 能掩护已经打出来的 `✗`；② `check_translate_ledger` §7 整节 47 行 AST 判据因为钉死 `web_api.py` 而静默失效（视图 P3b 就搬进 `routes/translate.py` 了），改成按**路由装饰器**扫 `web_api.py` + `routes/*.py`；③ 9 条红是「本机没 data/ecdict.db」不是账本算错 → 新增 `ok_if` / `check_if` 记 SKIP、整条 rc=2（`check_db_switch` 的「默认状态下共现网络应可用」同处理）；④ 新增 `check_skip_contract.py`（AST 判据：声明跑不了就必须 rc=2、不许 `return 0`、rc=2 必须伴随一句话）+ 假绿 **3 前向 + 1 反向全 HIT**）
（2026-11-25 V11.130 实测：**132,545** —— `feature/morphology-databases` 分支：① **7 个 JS 守卫从 V11.128 起就崩在加载期**（`utils.js` 的 `Vue.ref` 在 IIFE 里立即执行，沙盒只有 `{window, console}`）→ 桩有 5 份、谁也不校验谁；合并成 `tests/_vue_stub.js` + `tests/_js_sandbox.js` 后 **207 项断言重新开始运行**；② 靶子「改坏→跑→改回」没有 try/finally，`_falsify_graph_full` 把 `fullNetworkMaxDepth` 永久留在 `3`；6 个靶子还把 CRLF 冲成 LF → 统一到 `tests/_falsify_io.py`（按原始字节还原 + AnchorMissing + atexit/SIGTERM 兜底 + verify_restored）；③ 新增 `check_js_guard_boot.py`（crash/fail 分开 + 沙盒唯一入口）与 `check_falsify_hygiene.py`（R1~R4，判据前先剥注释）；+1,040：全在 `tests/`（含 `_falsify_v1175` 5 个锚点重定位 7/7、`check_ecdict` 缺库改 rc=2、新增 `run_all_guards.py` 统一入口 + 它的靶子、遗留 `test_vocabulary_db.py` 挪进 `archive/`）；前端 js 与 `web_service/` 一行未改，`API_VERSION` 仍停在 V11.126)
（2026-11-25 V11.129 实测：**131,505** —— `feature/morphology-databases` 分支：① 五个 `xxxMatchesWord` 从「写好了没人用」接到渲染上（`<template v-else-if>` 只罩内容与空态，error 留在门外前方）；② 删掉 **68 处**从来没生效过的 `font-size`（被全局 `button` / `input,textarea,select` 的 14px !important 压掉）；③ 修 `template_tags()` 的撇号缺陷 （标签 854 → 2,825，旧版丢掉 70%，类名集合碰巧不变所以 §1 一直绿，坏的是类名→宿主映射）。+442：前端 **−47**（css −62 / html +15，js 未动）/ tests **+489**（`check_frontend_word_gate.py` + §6 + 解析器修复 + 两条靶子）；**后端一行未改**，`API_VERSION` 仍停在 V11.126）
（2026-11-25 V11.128 实测：**131,063** —— `feature/morphology-databases` 分支：前端四项细节优化（按钮自足样式 / 键盘可达性 / 模板 O(N) 改 computed / HTTP 收口到 api.js）。+736：前端 **+181**（js +140 / css +38 / html +3）/ tests **+555**（`check_frontend_styles.py` + `_falsify_frontend_opt.py` + 无头 §40/§41 + 两处判据硬化）；**后端一行未改**，`API_VERSION` 仍停在 V11.126）
（2026-11-25 V11.127 实测：**130,327** —— 前端换词竞态修复（请求票据）。+238：前端 **+79**（`utils.js` `createSeqTicket` + 主查询与 8 个加载器验票）/ tests **+159**（无头 §39 + `_falsify_word_race.py`））
（2026-11-25 V11.126 实测：**130,089** —— `feature/morphology-databases` 分支：三档⑧ 形近/音近易混词。+1,500：web_service **+588**（`confusables.py` 新增 + `us_pron.phoneme_skel`/`norm_word` + `routes/word.py` 两条路由）/ tests **+530**（`check_confusables.py` + `_falsify_confusables.py` + 无头 §38 + 冒烟 3 条新用例）/ 前端 **+382**（`confusables-module.js` + `index.html` 易混词块 + `style.css`））
（2026-11-25 V11.125 实测：**128,589** —— `feature/morphology-databases` 分支：三档⑦ AI 词源叙事。+700：web_service **+91**（`AIHelper.etymology_story` 复用 `build_context` 的 `etymology_story` 分支 + `routes/ai_routes.py` `/api/etymology/story` 路由 + `web_api.py` 请求统计）/ tests **+358**（`check_etymology_story.py` + `_falsify_etymology_story.py`）/ 前端 **+251**（`etymology-story-module.js` + `index.html` 词源故事块 + `style.css`））
（2026-11-25 V11.124 实测：**127,889** —— `feature/morphology-databases` 分支：二档⑤ 搭配语境例句。+853：web_service **+210**（`oewn.get_examples` + `collocation.attach_examples` + 路由编排）/ tests **+436**（`check_colloc_examples.py` + `_falsify_colloc_examples.py` + 无头 §24.10~13）/ 前端 **+207**（`collocation-module.js` + `index.html` + `style.css`））
（2026-11-25 V11.123 实测：**127,035** —— `feature/morphology-databases` 分支：二档⑥ 发音音节着色。+641：web_service **+82**（`us_pron.py` 抽出 `syllables_of` / `_syllable_starts`）/ tests **+457**（`check_us_syllables.py` + `_falsify_us_syllables.py` + 无头 §29.10~13）/ 前端 **+102**（`uspron-module.js` + `index.html` 音节条 + `style.css` 三档着色））
（2026-11-25 V11.122 实测：**126,394** —— `feature/morphology-databases` 分支：词汇智能体一档（词族树 + 语义最短路径 `query_shortest_path` + 词源「涉及语言」条带 `build_etymology_chain`）。+1,220：web_service **+244**（`query_graph.py` BFS + `etymology_origin.py` 链装配 + `routes/graph.py` 路由）/ tests **+613**（`check_shortest_path.py` + `_falsify_shortest_path.py` + `check_etymology_chain.py` + `_falsify_etymology_chain.py` + 夹具冒烟增例）/ 前端 **+363**（`path-module.js` + `origin-module.js` 词源条带 + 接线）；`check_consent_gate.js` 的增行**不计入**（`tests/` 只统计 `.py`））
（V11.120 当时：**116,479** —— +154：css **+48**（`#app[v-cloak]` + 启动画面）/ html **+17**（`v-cloak` + `.boot-splash`）/ tests **+89**（`_falsify_consent_fouc.py`））
（V11.119 当时：**116,325** —— +323：tests **+320**（`check_icon.py` 211 + `_falsify_icon.py` 109）/ html **+3**；`build/windows/make_icon.py` **318 行不计入**（构建工具，与 `build_app.py` 同口径））
🧊 **冻结（2026-10-24）→ 🔓 解冻（2026-11-25）**：自 V11.121 起曾冻结，后应开发者要求解冻，开始「词汇智能体功能扩展」计划（`docs/VOCAB_AGENT_ROADMAP.md`，三档 8 功能点）；本轮先做一档。安卓版**另立工程**，不动这份桌面主项目代码；
真要再冻结，先在 `docs/HANDOFF.md` 写一行冻结记录。
（V11.118 当时：**116,002** —— +684：`web_service/relation_label.py` **+115**（新模块）/ `web_api.py` **+44**（`query_relations_flat` 与 `query_relations_by_source` 各一处清洗 + 去重）/ tests **+525**（`measure_relation_labels.py` 231 + `check_relation_label.py` 186 + `_falsify_relation_label.py` 108））
（V11.117 当时：**115,318** —— +19：js **+12**（`radialFittedWord` + 视口判断）/ tests **+7**（§A7 九项与 C12 变异））
（2026-10-23 V11.108 实测：**114,275** —— +443：`radial-layout.js` **+183** / `radial-demo.html` **+181** / 两个守卫 **+78** / `index.html` **+1**）
（2026-10-23 V11.107 实测：**113,832**（−8）—— `graph-module.js` **−21**（删两处例外）/ `check_graph_filter.py` **+13**）
（2026-10-23 V11.106 实测：**113,840** —— +52：`graph-module.js` **+40** / `app.js` **+5** / `index.html` **+2** / `check_graph_filter.py` **+5**）
（2026-10-23 V11.105 实测：**113,788** —— +14：`app.js` **+6** 侧栏组色 / `_falsify_graph_legend.py` **+5**）
（2026-10-23 V11.104 实测：**113,774** —— +305：`tests` **+193**（`check_graph_filter.py` / `_falsify_graph_filter.py`）、前端 **+112**（app.js/graph-module/index/style））
（2026-10-22 V11.103 实测：**113,457** —— +79：`tests` **+75**（`_falsify_graph_center.py`；Node 侧 `check_graph_center.js` 在行数口径外）、前端 **+4**）（同日补 +10：5 个 `_falsify_graph_*.py` 去掉硬编码 Node 绝对路径 —— 那会把个人用户名写进仓库，`check_secrets` §1 判红）；再补 +2：无头 §31.4 与 `_falsify_graph_layers.py` 改为行尾无关（新克隆必红）
（2026-10-22 V11.102 实测：**113,378** —— +134：`tests` **+76**（`_falsify_graph_tip.py`；Node 侧 `check_graph_tip.js` 在行数口径外）、前端 **+58**（`utils.js` **+37** / `graph-module.js` **+21** 净 / `style.css` **+28**））
（2026-10-22 V11.101 实测：**113,244** —— +148：`tests` **+81**（`_falsify_graph_variants.py`；Node 侧 `check_graph_variants.js` 在行数口径外）、前端 **+67**（`utils.js` **+25** `variantKey` / `graph-module.js` **+42** 去重收口））
（2026-10-22 V11.100 实测：**113,096** —— +136：`tests` **+70**（`_falsify_graph_layers.py`；无头第 37 节在行数口径外）、前端 **+66**（`graph-module.js` **+64** 分层布局 / `constants.js` **+2** 层距配置））
（2026-10-22 V11.99 实测：**112,960** —— +145：`tests` **+82**（`_falsify_graph_legend.py`；Node 侧 `check_graph_legend.js` 在行数口径外）、前端 **+63**（`constants.js` **+40** 颜色收敛三表 / `utils.js` **+4** / `graph-module.js` **+4** / `style.css` **+9** / `index.html` **+6**））
（2026-10-22 V11.98 实测：**112,815** —— +295：`tests` **+294**（`measure_graph_hub.py` / `check_graph_full.py` / `_falsify_graph_full.py`）、前端 **+1**（`constants.js` 一个配置项 `fullNetworkMaxDepth`））
（2026-10-22 V11.97 实测：**112,520** —— +1,085：`web_service` **+125**（新增 `etymology_split.py` **112 行** + `web_api.py` 下发两个字段）、`tests` **+823**（`check_etymology_split.py` **436** / `_falsify_etymology_split.py` **190** / `measure_etymology_tree.py` **143** / `measure_ctx_surface.py` **+34** 接线三连 / `check_ctx_contract.py` **+20**）、前端 **+137**（`etymology-tree-module.js` **82** / `style.css` **+35** / `index.html` **+10** / `app.js` **+10**））
（2026-10-22 V11.96 实测：**111,435**（文档里写作 111,415，**低报 20** —— 本版按各部分相加订正））
（2026-10-22 V11.95 实测：**111,011** —— +527：`web_service` +75、`tests` +452）
（2026-10-22 V11.94 实测：**110,437** —— 只加 favicon：`index.html` **+7 行**，其余 0）
（2026-10-22 V11.93 实测：**110,400 不变** —— 只改品牌名与网页 `<title>`，代码行数 0 变化）
（2026-10-22 V11.92 实测，含「词库包落点改造」+296 全在 `tests`；口径**不含**
`build/` 与 `docs/`，所以 `make_msix.py` 909 + `msix/gen_assets.py` 322 +
`make_data_version.py` 234 + **`build_app.py` 305** 不在合计里；
2026-10-16 清理前是 4.0 万，归档了 `static_old/` / `query_engine/` / 旧入口 `app.py`；
精确数字与统计口径见 `docs/ARCHITECTURE.md` 第 1 节 / `docs/VERSION_HISTORY.md` 版本统计）

```
frontend/vue_latest/   当前前端（V11.x，CDN Vue + Cytoscape.js）
archive/              遗留代码快照（V10 旧前端 / query_engine / 旧入口），勿引用
web_service/           Flask 后端（`web_api.py` 主入口；`flask_app.py` 建 app；
                       `routes/` 5 个蓝图放 45 条路由声明。⚠️ `archive/` 里那个 app.py 是旧入口，勿用
                       —— 别和 `routes/app.py`（元信息/数据状态/反馈蓝图）混了）
docs/ARCHITECTURE.md     显式架构 —— 模块边界 / 数据流 / 禁止事项
docs/VERSION_HISTORY.md  版本历史 —— 最重要的上下文来源
docs/HANDOFF.md          交接板 —— 开工前必读
```

---

## 1. 硬约束（违反即回滚）

| # | 约束 |
|---|---|
| 1 | **永不改动 `main` 分支**。main 只有 LICENSE。开发只在两条长期分支上：`feature/morphology-databases`（仓库默认分支，主线）与 `feature/windows-package`（Windows 打包与交付层，含 `.spec` / `.iss` / 加密脚本）。**两条分支互不 fast-forward 到对方之外的地方；要合并先说清楚**。 |
| 2 | **不要提交** `data/`、`logs/`、`.codebuddy/`、`venv_rag/`、任何 `.db` / `.zip`。已在 .gitignore 或保持 untracked。 |
| 3 | **改版本号**：`frontend/vue_latest/js/app.js` 的 `APP_VERSION`（**别记行号** —— 它随上方注释增长而漂，V11.83 时在 42 行；一律用 `grep -n "APP_VERSION = " frontend/vue_latest/js/app.js` 定位）、`README.md` 顶部、`docs/VERSION_HISTORY.md`、`docs/ARCHITECTURE.md` 第 1 节 —— 这几处**必须同步**。⚠️ `web_service/web_api.py` 的 `API_VERSION` **只在后端确实改了代码时才递增**：V11.20～V11.27 全是纯前端改动（新增行都在 `tests/` / `tools/`，不是服务端），后端就一直停在 **V11.19**；**V11.28 因 `word_family.py` 真改了而后端首次递增到 V11.28**。V11.29 又回到「只动前端与验证层」，所以 `API_VERSION` **仍是 V11.28**。V11.30 因 `word_family.py` 真改了（词族拉丁前缀归一）→ **`API_VERSION` = V11.30**；V11.31（图谱样式守卫）/ V11.32（WordNet 关系字段补导入，只动 `data_processing/` 与库）/ V11.33（反义分层，只动 `data_processing/`、库与前端）都**没碰 `web_service/`**，所以那几版 `APP_VERSION` 一路往前、`API_VERSION` 一直停在 V11.30（**相差几个版本是正常的**）。**V11.34 因为 `query_word_metadata()` 新增 `entries`、新建 `pos_norm.py` 而第三次递增 → 两者同步到 V11.34**；**V11.35 因为新表 `word_sense_tags`、两个响应字段 `definition_tags` / `tag_stats`、新建 `register_taxonomy.py` 而第四次递增 → 两者同步到 V11.35**；**V11.36 因为新接口 `/api/word/<w>/collocations`、新查询层 `collocation.py`、新建 `brown_corpus.py` 而第五次递增 → 两者同步到 V11.36**；**V11.37 因为新接口 `/api/word/<w>/reference`、新查询层 `ecdict.py` 而第六次递增 → 两者同步到 V11.37**；**V11.38 因为新查询层 `polarity.py`、`collocation.py` 加 `include_all`、`/collocations` 多出 `prosody` / `polarity*` 字段而第七次递增 → 两者同步到 V11.38**；**V11.39 因为新查询层 `zipf.py`、词族响应多出 `signals` 与成员级 `zipf*` 字段、`/api/word-family/status` 多出 `zipf_*` 而第八次递增 → 两者同步到 V11.39**；**V11.40 因为新查询层 `oewn.py`、两个新接口 `/api/word/<w>/wordnet` 与 `/api/wordnet/status`、`--oewn-db` 启动参数而第九次递增 → 两者同步到 V11.40**；**V11.41 因为新查询层 `us_pron.py`、两个新接口 `/api/word/<w>/pron-us` 与 `/api/pron-us/status`、`--cmudict-db` 启动参数而第十次递增 → 两者同步到 V11.41**。**V11.42 因为 `brown_corpus.py` 加 OANC 适配层、`build_collocations` 改成多语料句子流而第十一次递增、V11.43 因为词频换语料 + `ranking` 改名而第十二次、V11.44 因为 1 跳邻居改轮转口径而第十三次、V11.45 因为新查询层 `cooccurrence.py` 与接口 `/cooccurrence` 而第十四次 → 那几版两套号都同步**；**V11.46 后端一行没动（只改前端模板里一个 `]` 与语料名的取值来源）→ `API_VERSION` 停在 V11.45、`APP_VERSION` = V11.46，这是 V11.19 起两套号第一次分开，不是漏改**；**V11.47 因为动了后端产物（`oewn.db` 补 `(pos,off)` 索引）与 `/wordnet/status` 的 `indexes` 字段而第十五次递增 → 两套号重新同步到 V11.47（API 号因此跳过了 V11.46，不是漏号）**；**V11.48 只改前端（图谱布局），后端一行没动 → `API_VERSION` 停在 V11.47、`APP_VERSION` = V11.48**；**V11.49 动了后端（`ai_helper.py` 接入 6 个小库 + 词族库、`web_api.py` 传 `extra_db`）→ 第十六次递增，两套号同步到 V11.49（API 号因此跳过 V11.48，不是漏号）**；**V11.50 也动了后端（`ai_helper.py` 新增 `_render_morpheme_block`，【词素切分】段改成先渲染后判标题）→ 第十七次递增，两套号同步到 V11.50**；**V11.51 又动了后端（`ai_helper.py` 新增 `MORPHEME_TYPES` 判别式 + 总纲第 9 条）→ 第十八次递增，两套号同步到 V11.51**；**V11.52 又动了后端（`ai_helper.py` 新增 `INFLECTION_TAILS` / `DOUBLING_TAILS` 与两个纯函数，`_render_morpheme_block` 多一个 `word` 参数）→ 第十九次递增，两套号同步到 V11.52**；**V11.53 又动了后端**（`ai_helper.py` 新增 `_usable_morph_form` 纯函数，渲染器里 `trivial` 集合改名 `silent` 并纳入「只剩占位符」这一种，总纲第 9 条从三类扩成四类）→ 第二十次递增，两套号同步到 V11.53**；**V11.54 又动了后端**（`ai_helper.py` 新增 `MORPH_MARKUP` 常量与 `_clean_morph_form` 纯函数，【词素切分】把 form 里的模板标记剥掉：`-er<id:occupation>` 只显示 `-er`，总纲第 9 条补「段内不该出现尖括号」）→ 第二十一次递增，两套号同步到 V11.54**；**V11.55 又动了后端**（`ai_helper.py` 新增 `_is_gloss_morph_form` 纯函数，【词素切分】把整串是英文释义的 form 剔掉：`agent-noun suffix`、`110-year old`）→ 第二十二次递增，两套号同步到 V11.55**；**V11.56 又动了后端**（`ai_helper.py` 新增 `_is_affix_shape` / `_is_morpheme_shape` / `_normalize_morph_variants` 三个纯函数，【词素切分】把逗号/分号串起来的 form **归一**成 `/`：`-āx, -ācis` → `-āx/-ācis`，总纲第 9 条补「`/` 是异体、不是相加」）→ 第二十三次递增，两套号同步到 V11.56**；**V11.57 又动了后端**（`ai_helper.py` 新增 `MORPH_ANCHOR_RE` 常量与 `_strip_morph_annotation` 纯函数，【词素切分】把挂在真词根后面的注解剥掉：`*pel- (fold)` → `*pel-`、`-en#etymology 4` → `-en`、`-archy: rule` → `-archy`；渲染循环改走 `stripped`，剥注解排在释义判据**之前**、剥完再过一遍占位符判据）→ 第二十四次递增，两套号同步到 V11.57**；**V11.58 又动了后端**（`ai_helper.py` 新增 `ETYM_CHAIN_MAX` / `ETYM_PIE_MAX` / `ETYM_ORIGIN_MAX` 三个上限常量与 `_render_etymology_chain` 纯函数，`build_context` 在自由文本【词源】块之后接一段「词源链」，【数据边界】与标题判断共用同一个 `chain_lines`；⚠️ 三个字段名都是**谎**：`language_chain` 不是年代顺序、`pie_roots` 78% 是词缀形态、`origin_*` 依赖 link 顺序 → 标签一律按实测写「涉及语言」/「PIE 重建形式」/「直接来源」）→ 第二十五次递增，两套号同步到 V11.58**；**V11.59 又动了后端**（`ai_helper.py` 把 `_build_citations` 的两个**局部字面量**上限提为模块常量 `CITATION_CAP_PER_TYPE=5` / `CITATION_CAP_TOTAL=20`，新增 `_build_citation_stats()` 与 `_render_citation_boundary()`，`_inject_citations` 多一个 `citation_stats` 参数、被截断时插一段【引用边界】，`/api/ask` 新增 `citation_stats` 字段）→ 第二十六次递增，两套号同步到 V11.59**；**V11.60 又动了后端**（六个查询模块把 `_DB = None` + `db_path() = _DB or _default_db()` 换成三态 `DbPath`、新增 `web_service/db_switch.py`、`web_api.py` 六处开关改成 `set_xxx_db(db_switch.resolve(raw))` 并删掉 6 份手抄默认路径、新增 `db-off` reason；⚠️ 修的过程中踩到「关掉后接口全线 500」与「被关掉报成没建」两个坑）→ 第二十七次递增，两套号同步到 V11.60**；**V11.61 又动了后端**（`ai_helper.py` 的 `detect_question_type` 与 `question_types`：子串 + 第一个命中 → `re.search` + **匹配跨度最长者胜**，4 条正则真生效、两条配置改成真能表达意图的形状；编译逻辑抽成模块级 `_compile_question_patterns()`，非法正则退回 `re.escape` 并记进 `question_pattern_fallback`）→ 第二十八次递增，两套号同步到 V11.61**；**V11.62 又动了后端**（`query_word_metadata()` 不再下发 `etymology_detail` 这个零消费者字段，实测占响应 2.7%）→ 第二十九次，两套号同步到 V11.62**；**V11.63 又动了后端**（`merged.pos_labels` 复用 `pos_norm.pos_label()`；前端同时把 `showBilingual` 从显示开关改成受 `translateMode` 驱动的派生量）→ 第三十次，两套号同步到 V11.63**；**V11.64 又动了后端**（新增 `web_service/def_template.py` 受控翻译模板层，`/api/translate` 在 AI 之前插受控层分支）→ 第三十一次，两套号同步到 V11.64（⚠️ **本版前端一行没改**：`api.js` 只读 `data.translation`，模板译文天然走同一条路；`APP_VERSION` 同步升是**应用级版本号**，不是「改了 JS 才升」）**；**V11.65 又动了后端**（`ecdict.py` 新增 `normalize_lookup()` / `lookup_translation()`，`/api/translate` 在模板层之后、AI 之前插**词条直查层**：整条输入恰好是 ECDICT 词条就直接返回词典中文，`source='ecdict'`）→ 第三十二次，两套号同步到 V11.65（⚠️ 前端**只改了一行** `APP_VERSION`）**。**V11.66 又动了后端**（新增 `web_service/glossary.py` + `glossary.json`（71 条术语表：`labels` 32 = V11.64 的白名单，`terms` 39 = 本层额外收），`def_template.py` 的 32 条标签表并入该 JSON 并改成 `from glossary import LABELS`，`/api/translate` 在 **MT 之前**插**术语表滤镜**：删标签 → 整句翻 → 按首/尾拼回固定中文；⚠️ 方案原写的「换占位符」实测只有 62.5% 能活下来且丢失是静默的，故改成确定性拼接）→ 第三十三次，两套号同步到 V11.66（⚠️ 前端**只改了一行** `APP_VERSION`）**。**V11.67 后端一行没动**（只补了静态守卫与真浏览器验证）→ `API_VERSION` **停在 V11.66**、`APP_VERSION` = V11.67。**V11.68 又动了后端**（新增 `web_service/tm_store.py` 翻译记忆层 + `data/translation_tm.db`（**唯一可写的库**，写路径不建库、只有 `main()` 建），`/api/translate` 在受控层之后、MT 之前插**缓存读**、MT 成功后**写回**，新增 `/api/translate/memory` 账本接口与 `--tm-db` 启动参数）→ 第三十四次，两套号同步到 V11.68（⚠️ 前端**只改了一行** `APP_VERSION`；`db_switch.resolve(` 因此从 6 处变 7 处）**。**V11.69 又动了后端**（新增 `web_service/translate_ledger.py` 翻译链路账本 —— 9 个桶 + `GET /api/translate/stats`，`/api/translate` 的 7 个出口各记一次；⚠️ 顺手修了一个真 bug：`after_request` 原来用 `'/api/translate' in path`，把 `/api/translate/memory` 也算成一次翻译请求，**查一次账、账上就 +1**，改成精确匹配；本版**没有新功能**，只做可观测）→ 第三十五次，两套号同步到 V11.69（⚠️ 前端**只改了一行** `APP_VERSION`）**。**V11.70 又动了后端**（`ai_helper.py` 新增 `AIHelper.warmup()`：直连 `/api/generate` 单字 prompt + `num_predict=1` 把模型提前拉进显存；`web_api.py` 新增 `--warm-translate on|off` 开关、`_WARMUP` 状态机 + 后台 daemon 线程 `start_warmup()`（放在 `app.run()` 之前、**不许 `join()`**）、`/api/ai/status` 多出 `warmup` 字段）→ 第三十六次，两套号同步到 V11.70（⚠️ 前端**只改了一行** `APP_VERSION`）**。**V11.71 又动了后端**（新增 `web_service/etymology_origin.py` 纯函数模块（**无 sqlite3、无写**）：从 `etymology_detail` 派生 `metadata.origin`（`direct` = 关系 / 语言 / 词形，`cognates` ≤ 3，外加两条**后端拼好的中文串** `direct_text` / `cognate_text`），`query_word_metadata()` 里调一次 `build_origin()`；⚠️ 字段**故意不叫** `etymology_detail`，否则 V11.62 的载荷守卫会当成「白传复发」）→ 第三十七次，两套号同步到 V11.71（本版**前端真的改了**：新增 `origin-module.js` 58 行 + `index.html` 两行 + `style.css` 两条；**语言代码→中文名表全在后端**，前端零映射表，铁律 12）。**V11.72 又动了后端**（`db_switch.py` 新增 `is_closed()` 作为「关闭」的唯一判据；`word_family.py` 三个路径换成 `DbPath` 并新增 `main_db_path()` / `family_db_path()` / `zipf_db_path()` / `default_family_db()`，`_zipf_map()` 关闭时直接返回空表、关闭原因报 `db-off`；`vocab_sync.py` 的 `_DB_PATH` 换成 `DbPath` + 新增 `_require_db()` 闸门（4 条数据路由 503 + `reason: db-off`）、`/api/vocab/status` 多出 `reason` / `db`；`web_api.py` 9 个 `--*-db` 全部 `resolve()` 并存进**具名变量**（`EXTRA_DB_FOR_AI` 不再自己调一次 `resolve()`），删掉最后 3 份手抄默认路径；`ai_helper.extra_path()` 改用 `is_closed()`）→ 第三十八次，两套号同步到 V11.72（⚠️ 前端**只改了一行** `APP_VERSION`）。**V11.73 又动了后端**（新增 `data_processing/build_degree_scale.py` 构建 `data/degree_scale.db`（84 KB：`scales` 187 / `members` 649 / 447 个词形，**主库一条没动**）、新增 `web_service/degree_scale.py` 查询层（三态 `DbPath` + `get_chains()` + `build_block()` + `status()`）、`web_api.py` 新增 `--degree-scale-db` 开关与 `/api/degree-scale/status`、`query_word_metadata()` 多一个 `metadata.degree_scale` 字段（**只在 metadata 下**，无数据时字段整块不出现）→ 第三十九次，两套号同步到 V11.73（⚠️ 本版前端**真的改了**：新增 `degree-scale-module.js` **85 行** + `index.html` 32 行 + `style.css` 72 行；**源名中文表全在后端** `degree_scale.SOURCE_LABELS`，`第 N 档 / 共 M 档` 与 `另有 N 条` 也在后端拼好，前端零映射表（铁律 12）；`hub_baseline` 176 → 179）。**V11.74 又动了后端**（`ai_helper.py` 的 `question_types` 补 2 条**结构正则**：`does .+ mean[^\w]*$`（definition）与 `derivatives? of`（derivation），修掉 `what does take mean` / `what are the derivatives of take` 两个「一个关键词都不命中 → 落 general」的洞；⚠️ **两条都不许退回裸词** —— 判据是「跨度最长者胜」，裸 `mean` 会抢走 `mean 的同义词有哪些`、裸 `derivative` 会抢走 `derivative 的意思是什么`；`$` 锚定也是**量出来的**，不锚定时跨度 **23** > `in this sentence` 的 **16**，会把 wsd 那类提问整类吃掉）→ 第四十次，两套号同步到 V11.74（⚠️ **前端一行没动**）。**V11.75 又动了后端**（`question_types` 再补 4 条**结构**：`来自(?!\s*的)` / `借自(?!\s*的)`（etymology）、`mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)` / `(?:mean|meaning)\s+in this context`（wsd），再收 6 条同族措辞（`怎么来的`/`起源于`/`借用自`/`借来的`/`借词`/`\bcomes? from`），修掉**最后三个**覆盖洞（`这个词来自哪里` / 中英混写 / `in this context`）；⚠️ **一条裸词都没有** —— 裸 `来自` 跨度 2 与 `意思` 持平、裸 `在这个上下文里` 会把 `用 take 在这个上下文里造个句子` 从 example 抢成 wsd；`(?!\s*的)` 挡的是「话题在前」的形状，「绑定 mean」挡的是「没有 mean 的上下文提问」）→ 第四十一次，两套号同步到 V11.75（⚠️ **前端只改 `APP_VERSION`**）。**V11.76 又动了后端**（新增 `web_service/db_guard.py`：`connect_ro()` 用 `file:` URI + `mode=ro` **只读打开**、`validate()` **五道闸门**（存在 / 非 0 字节 / 是 SQLite / 有 `words` 表 / 行数 > 0），`web_api.get_db()` 与 `AIHelper.get_db_connection()` 都改走它，`main()` 在 `parse_args()` 之后立刻校验、不过就 `print(fail_message)` + `sys.exit(2)`（**绝不进入 `app.run()`**）；`--host` 默认 `0.0.0.0` → **`127.0.0.1`**（要对外必须显式传）；**删掉**自 V11.1 起空转的 `--api-key`（`AIHelper.api_key` 0 处使用，却让 `/api/ai/status` 报 `api_key_configured=true`）→ 该字段换成 `auth_required: false`；日志目录默认从 CWD 相对的 `'logs'` 改成 `DEFAULT_LOG_DIR`（项目根绝对路径），`setup_logging` 签名默认 `None`）→ 第四十二次，两套号同步到 V11.76（⚠️ **前端只改两处"AI 未启用"文案与 `APP_VERSION`**）。**V11.77 又动了后端**（新增 `web_service/paths.py` —— **平台路径唯一出口**：`resource_root()`（只读资源根：源码树根 / PyInstaller `_MEIPASS`）、`data_root()`、`user_dir()`（Windows `%LOCALAPPDATA%\EtymologyRAG` / macOS `Application Support` / Linux `$XDG_DATA_HOME`）、`log_dir()`、`user_db(name)`，外加 `ETYMOLOGY_USER_DIR` / `ETYMOLOGY_DATA_DIR` 两个环境变量（**给相对值直接报错**，不许按 CWD 补全）；13 个模块 **19 处** `dirname(dirname(abspath(__file__)))` 全部改成 `paths.*`；**两个可写库**（`vocab_user.db` / `translation_tm.db`）默认位置迁到 `user_dir()` 并**从老位置接管一次**（只复制不删原件 / 目标已存在不覆盖 / 0 字节库不搬）；`DEFAULT_LOG_DIR` 从「项目根绝对路径」改成 `paths.log_dir()`（V11.76 那版装进 Program Files 会**启动即失败**）；`FEEDBACK_FILE` 从 CWD 相对的 `logs/` 改到 `paths.log_dir()`；形态规则候选 **5 条收到 2 条**（实测 3 条永远命中不了、2 条是 CWD 相对））→ **第四十三次**，两套号同步到 V11.77（⚠️ **前端只改 `APP_VERSION`**）。**V11.78 又动了后端**（新增 `web_service/ai/` 包 —— **AI 后端唯一出口**（模块 docstring 明写「不碰数据库、不碰 prompt」）：`ai/config.py`（`MODES = off/local/online/auto`、`MODE_OFF`、`DEFAULT_MODE='auto'`、`AIConfig`、`load_config()` 永不抛、`save_config()` `mkstemp`+`fsync`+`os.replace` 原子写 + 非 Windows `chmod 0600`、**`apply_cli()` 是优先级的唯一实现**，判别式 `None` = 没传）、`ai/providers.py`（`OffProvider`/`LocalProvider`/`OnlineProvider` + `ProviderError`（8 种 reason）+ `build_chain()`/`resolve_chain()` + `Resolution` + **真探针**：`GET {local}/api/tags`、`GET {online}/v1/models`，`PROBE_TIMEOUT=1.5`、`PROBE_TTL=10` 缓存、改配置 `reset_probe_cache()`；`LocalProvider.probe` 区分 `model-missing` 与 `unreachable`；**loopback 设 `trust_env=False` 绕系统代理**）、`ai/__init__.py`（门面，只 re-export）；`ai_helper.py` 收口成「库内数据一半 + AI 一半」——`reconfigure()`/`resolution()`/`ai_available()`/`active_provider`/`active_model`/`ai_block()`，**唯一出网点 `_chat()`** 走降级链并跳过 `OffProvider.name`；`web_api.py` 新增 **7 个启动参数**（`--ai` / `--ai-model` / `--ollama-url` / `--ai-base-url` / `--ai-online-model` / `--ai-key` / `--ai-timeout` / `--ai-config`，**`default` 全部 `None`**）+ **2 个新路由**（`GET`/`POST /api/ai/config`，后者**仅本机回环**）+ `/api/ai/status` 响应体重写（`mode`/`active`/`enabled`/`degraded`/`degrade_reason`/`chain`/`probe`/`warmup`））→ **第四十四次**，两套号同步到 V11.78（⚠️ **前端也真改了**：`ai-module.js` **+41**（`aiModeValue` 是普通 `var` 不是 `ref` —— ref 全在 `app.js` 的 `setup()`；`aiOffHint()` 三种文案）、`ai-advice-module.js` **+17**（`noAnswerReason()` 区分 `ai.mode === 'off'` 与「泛化故障」）；`app.js` 一行版本号；**没有新前端模块**）。⚠️ 三条容易写错的契约：① **key 只写不读** —— `describe()` / `/api/ai/status` / `GET /api/ai/config` 只报 `key_set: true/false`，**连长度都不报**，`save_config(persist_key=False)` 是默认、只有 `POST` 传 `True`；② **「没有模型」不是「服务坏了」** —— `AI_HELPER is None`（import 失败）是 400，`ai.enabled == False`（模式 off / 后端不在）是 200 或 503 + 明确原因，**不许再压成一句「装 Ollama」**；③ **`/api/ask` 在无模型时 `answer: null` + `answer_available: false`（HTTP 200）**，`citations`/`morphology`/`keywords` 照旧填 —— 消费者必须按 `answer_available` 判，**不能按 `answer` 空不空判**（「没检索到」与「没模型」都可能是空）。所以**判断服务新旧别看 `/api/stats` 的 version**（它只说明后端代码是哪一版，不说明端口上进程重启过），要用功能探针，见 §5「起服务前必做」。 **V11.79 后端一行没动**（四项要求全部只在前端：顶栏「⚙️ AI 设置」按钮 + 760px 弹窗（当前状态 / 模式四选一 / 7 条服务商预设 / 本地与在线地址 / Key / 测试连接 / 保存 / 清除配置 / 重新读取 / 关闭），新增 `ai-settings-module.js` **318 行** + `api.js` **+56**（`AIConfigAPI`：`status` / `getConfig` / `saveConfig`，AI 的三个接口**只在这里出现**）+ `app.js` **+33**（一个 `aiSettings` reactive 对象 16 字段 + `ctx.aiSettings`）+ `index.html` **+168** + `style.css` **+393**；守卫 `check_ai_settings_frontend.py` **10 节 44 项** + `_falsify_v1179.py` **10 变异 10/10 HIT**）→ **`API_VERSION` 停在 V11.78**、`APP_VERSION` = V11.79（**V11.19 起两套号第四次分开**，前三次是 V11.46 / V11.48 / V11.67，**不是漏改**）。⚠️ 四条前端硬边界：① **Key 不落地** —— 不写 `localStorage` / `sessionStorage` / cookie，保存成功与关窗都 `apiKey = ''`；② **不直连厂商** —— 模块内 **0 个 `fetch`**，厂商域名只许出现在 `PRESETS` 且必须 `https://`；③ **Key 不回显** —— 后端连长度都不给，所以掩码是**常量** `'••••••••'`，**不存在「截几位」这回事**；④ **「测试连接」不是只读探测** —— 后端没有独立探针接口，只能 `POST /api/ai/config` 带 `persist:false`：**不写盘但立即生效**，界面必须写明「已临时生效、未写盘」（`testApplied` 控制那条黄条）。另外两条契约：**`POST /api/ai/config` 是 loopback-only**（否则 403 + 中文原因），前端要**原样透出后端 `error`**，不许改写成「保存失败: 403」；**空串会被后端 400**（`local.model` / `online.model`），所以 `_buildBody()` **只塞非空字段**，「清除配置」也只能发 `{ mode: 'auto', clear_key: true }`（清 Key + 退回 auto，**地址与模型名会留在文件里**）。 **V11.80**：前端不再依赖 CDN —— Vue 3.5.44（prod）/ Cytoscape 3.28.1 落成 `frontend/vue_latest/vendor/` 固定副本，版本与 sha256 登记在 `MANIFEST.json`；守卫 `tests/check_offline_assets.py` **7 节 22 项**钉住「0 外链 + 资源存在 + 哈希一致 + 双向闭合 + 加载顺序 + 白名单版本联动」，假绿 `_falsify_v1180` **9 变异 28/28 HIT**。**后端一行没动 → `API_VERSION` 仍停在 V11.78（V11.19 起第五次两套号分开）**；规模 95,431 → 96,066（+635 = `tests` +629 / js +2 / html +4；vendor 不计入）。 **V11.81 是「商店版防御层」五连做**（① 全局崩溃日志 `crashlog.py`：`sys.excepthook` + `threading.excepthook` + Flask 500 钩子**三处**，因为 Flask 吞请求期异常、excepthook 看不到；1 MiB 轮转 / 同堆栈 60 s 去重 / 附 console.log 尾巴；② 环境自检 `sysenv.py`：Win10 用 **build ≥ 10240**、内存用**物理总量**（可用量会随浏览器浮动，门禁复现不了）、**检测失败一律放行**、阈值只在 `MIN_LOCAL_AI_GB`；③ 首次启动免责声明 `consent.py` + `consent-module.js`：**判据是 `accepted is True` 且版本相同**（版本号只认后端的 `DOC_VERSION`，客户端传什么都不看），**显示 fail-closed / 记录 fail-open**（写不进去给一条「仍然进入（本次不记录）」—— 关不掉的弹窗比没有弹窗更糟）；④ 帮助页 `help-module.js`：**所有路径问 `/api/sysinfo`**（写死 `%LOCALAPPDATA%` 等于指个空目录）、开目录**只送键**（`log`/`user`/`data`）、只读不写；⑤ `tests/check_runtime_deps.py` **读 PE 导入表**（29 个二进制 / 202 条导入边）实测**零缺口** → 结论是「不需要 vc_redist」，`.iss` 改成装完**静默**核对那两个 DLL，**不静默装 redist**（与 `PrivilegesRequired=lowest` 冲突））。**新增 3 个后端模块 / 4 条路由（`/api/sysinfo`、`/api/app/open-folder`、`/api/app/firstrun`、`/api/app/consent`）→ `API_VERSION` = `APP_VERSION` = V11.81，第四十五次同步。** 守卫 `check_defense.py` **5 节 114 项** / `check_runtime_deps.py` **16 项**（`--compile` 调 ISCC 真编译）/ `check_help_gate.js` **45 项**；假绿 `_falsify_v1181.py` **31 变异 94/94 HIT** + `_falsify_v1181_deps.py` **5 变异 16/16 HIT**。 **V11.82 是「作者签名（暗码）」**（新增 `web_service/watermark.py` **41 行**：161 字符摩斯码 = 两段明文拼成；⚠️ **它不是加密、不是授权，只做溯源** —— 删掉程序照跑、解开 pyz 就能读出来，当安全措施汇报就是骗自己；三个载体 = exe 版本资源 `Comments` / `index.html` 的 `<meta name="etym-signature">` / `--selftest` 的 `build f8d4bd0364f5` 与 `/api/sysinfo` 的 `build.watermark`（**只报 ID**）；三条硬规矩：① `watermark.py` 里**不许有明文、不许有编码器**（明文**只**在 `tests/check_watermark.py`，而且那份守卫**自带一份码表**、不 import 被测实现 —— 共享实现的话当初写错一个点，守卫会跟着一起错）；② `.spec` **解析**签名而**不许手抄**（抄两份 = 同一版本两个载体写着两段码，程序照跑谁都不会发现）；③ §4 判产物看**内容**不看 mtime（按 mtime 判 → 改个注释就永远在跳过，跳过等于没验）；顺手补上安装包的协议页 `LicenseFile` + `LICENSE.txt`（「LICENSE 文件 + 启动弹窗」早已有，缺的是用户机器上没有文本）；守卫 `check_watermark.py` **27 项**，假绿 `_falsify_v1182` **7 变异 22 项**）。 **V11.83 是「词库页级加密」**（新增 `web_service/opendb.py` **222 行** = **SQLite 打开唯一出口**：按**文件头 16 字节**判明文/密文、**不读配置**（配置与文件不符 = 同一个库在两台机器上行为不同），收口 19 处 connect / 15 处 `except` / 6 处 `row_factory`；异常**并成元组** `opendb.Error`（`sqlcipher3.dbapi2.Error` **不是** `sqlite3.Error` 子类，只捕一家会让「表不存在」这种正常降级被报成崩溃）；只读走 `mode=ro` URI（`PRAGMA query_only` 一条 `=0` 就关了）；⚠️ 密文连接的 `row_factory` 必须 `sqlcipher3.Row` —— `sqlite3.Row` 只认 `sqlite3.Cursor`，`fetchall()` 抛 `TypeError` 而连接与查询都正常，`db_guard.validate` 因此**启动即崩**；`dbkey.py` **179 行**（三级查找 **env → 资源根 → 用户目录**，**用户目录必须排最后**（可写优先 = 能被改道）；只收 64 位 hex raw key —— 口令模式 PBKDF2 25.6 万次迭代 = **+240 ms/次**，而本工程每请求一个连接，这种毛病上线后查不出来；SQLCipher 密钥校验是**懒**的 → `_apply_key` 装完立刻读一页）；`build/windows/encrypt_data.py` **175 行**（`ATTACH … AS plain KEY ''` + `sqlcipher_export`；**SQLCipher 4 拒绝空口令**，只有 ATTACH 支持明文模式；9 个只读库，**不含** `vocab_user.db` / `translation_tm.db`）。**结论全是量出来的**（`tests/measure_sqlcipher.py`）：4.53 GB **144.8 s**、索引查询 **0.6–1.1×**（无损失）、全表 `COUNT(*)` **2.3–3×**；`.gitignore` 挡 `dbkey.hex` / `build/private/`；无密钥启动 **退出码 2**，且「加密库 / 文件损坏」**分两条写**（头 16 字节不是魔数时无法区分）。守卫 `check_dbkey.py` **39 项**（§1.1 用 `git ls-files -co --exclude-standard`，**只扫会进版本库的文件** —— 按目录扫会把本机那把正确的密钥判成泄露），假绿 `_falsify_v1183` **10 变异 10 项**。→ **`API_VERSION` = `APP_VERSION` = V11.83，第四十六次同步**（V11.82 与 V11.83 后端都真改了；**V11.82 的同步当时漏做，本次补齐**）。**V11.84 因为新增 `web_service/prefix_search.py`（前缀搜索唯一出口：`/api/search` 与 `ai_helper` 的前缀分支都改走 `word >= p AND word < p+1` 区间扫描；**没有新路由**）→ 第四十七次，两者同步到 V11.84**；**V11.85 因为 `launcher.py` 的词库落点从「写死 exe 旁边的 `data`」改成三条候选探测（MSIX 装进**只读**的 `WindowsApps` 后，原来那句永远指向不存在的目录；`--data-dir` / `ETYMOLOGY_DATA_DIR` 仍压过探测），并让 `--selftest` 多出 `data_source` / `data_candidates` 两行 → 第四十八次，两者同步到 V11.85**。**V11.86 因为新增 `web_service/datacheck.py`（词库完整性对账唯一出口）与路由 `/api/data-status`，并让 `--selftest` 多出 `data_version` / `data_integrity` / `data_db_present` / `data_total_bytes` 四行、新增 `--deep` 开关 → 第四十九次，两者同步到 V11.86**；**V11.87 因为 `ai_helper.question_types` 补三条结构（92 → 95 条，把 `check_question_type.py` §7 的三个已知缺口清零）→ 第五十次，两者同步到 V11.87**；**V11.88 只动 `tests/`（新增版本号同步守卫）→ 第五十一次（`APP_VERSION` = V11.88、`API_VERSION` 仍停在 V11.87，两套号第六次分开）**；**V11.89 只动 `data_processing/`、词库与 `tests/` → 第五十二次（`APP_VERSION` = V11.89、`API_VERSION` 仍停在 V11.87，两套号第七次分开）**；**V11.90 因为 `query_word_metadata()` 的 `sources` 形状改成「每源列表」→ 第五十三次，两者同步到 V11.90**；**V11.91 只动 `build/`（`make_msix.py` 加 `--with-data`）、`tests/` 与文档，`launcher.py` 只改注释 → 第五十四次（`APP_VERSION` = V11.91、`API_VERSION` 仍停在 V11.90，两套号第八次分开）**；**V11.92 因为 `web_service/consent.py` 的 `DOC_VERSION` 从 `1.0` 改成 `1.1`（`/api/app/firstrun` 的 `doc_version` 随之下发新值，老用户的 `consent.json` 因此不再算数、会再弹一次）→ 第五十五次，两者同步到 V11.92；第五十六次（V11.93 只改品牌名与图标，`API_VERSION` 仍停在 V11.92）；第五十七次（V11.94 只加网页 favicon，`API_VERSION` 仍停在 V11.92）；第五十八次（V11.95 动了 `web_service/`，两套号重新同步到 V11.95）；第五十九次（V11.96 形态规则进 AI 上下文 + 「800 多类」纠正为 25 组 / 78 槽）**；**第六十次（V11.97 词源树切分：新增 `web_service/etymology_split.py`，`web_api` 在 `metadata.merged` 里多下发 `etymology_tree` / `etymology_prose`，`web_service/` 真改了 → 两套号同步到 V11.97）**；**第六十一次（V11.98 图谱「全图模式」默认深度 3 → 2：只动前端 `constants.js` + `graph-module.js`，`web_service/` 一行未改 → `APP_VERSION` = V11.98、`API_VERSION` 仍停在 V11.97，两套号第十一次分开）**；**V11.99 图谱颜色收敛 5 组 + 常驻图例 + 主链加粗（只动前端，`web_service/` 一行未改）→ 第六十二次（`APP_VERSION` = V11.99、`API_VERSION` 仍停在 V11.97，两套号第十二次分开）**；**V11.100 图谱分层布局（depth=时间轴，只动前端，`web_service/` 一行未改）→ 第六十三次（`APP_VERSION` = V11.100、`API_VERSION` 仍停在 V11.97，两套号第十三次分开）**；**V11.101 图谱「同形归一」（只动前端，`web_service/` 一行未改）→ 第六十四次（`APP_VERSION` = V11.101、`API_VERSION` 仍停在 V11.97，两套号第十四次分开）**；**V11.102 图谱悬停卡片（只动前端，`web_service/` 一行未改）→ 第六十五次（`APP_VERSION` = V11.102、`API_VERSION` 仍停在 V11.97，两套号第十五次分开）**；**V11.103 中心词标成 center（只动前端，`web_service/` 一行未改）→ 第六十六次（`APP_VERSION` = V11.103、`API_VERSION` 仍停在 V11.97，两套号第十六次分开）**；**V11.104 多选筛选清单从图上现算（只动前端，`web_service/` 一行未改）→ 第六十七次（`APP_VERSION` = V11.104、`API_VERSION` 仍停在 V11.97，两套号第十七次分开）**；**V11.105 侧栏关系色改 5 组（只动前端）→ 第六十八次（`APP_VERSION` = V11.105、`API_VERSION` 仍停在 V11.97，两套号第十八次分开）**；**V11.106 多选筛选勾选语义（只动前端）→ 第六十九次（`APP_VERSION` = V11.106、`API_VERSION` 仍停在 V11.97，两套号第十九次分开）**；**V11.107 未勾选节点直接隐藏（只动前端）→ 第七十次（`APP_VERSION` = V11.107、`API_VERSION` 仍停在 V11.97，两套号第二十次分开）**；**V11.108 径向布局原型（只动前端）→ 第七十一次（`APP_VERSION` = V11.108、`API_VERSION` 仍停在 V11.97，两套号第二十一次分开）**；**V11.109 分层布局按长宽比换列（只动前端）→ 第七十二次（`APP_VERSION` = V11.109、`API_VERSION` 仍停在 V11.97，两套号第二十二次分开）**；**V11.110 径向交互状态机（re-root / 折叠 / 历史栈，只动前端）→ 第七十三次（`APP_VERSION` = V11.110、`API_VERSION` 仍停在 V11.97，两套号第二十三次分开）**；**V11.111 径向模式接进主图谱（一个布局分支，双击换中心 + 上一级，只动前端）→ 第七十四次（`APP_VERSION` = V11.111、`API_VERSION` 仍停在 V11.97，两套号第二十四次分开）**；**V11.112 径向拓扑按需求重做为三级（中心 → 类别方框 → 扇形，只动前端）→ 第七十五次（`APP_VERSION` = V11.112、`API_VERSION` 仍停在 V11.97，两套号第二十五次分开）**；**V11.113 修免责弹窗折叠线以下的最后两段 + 原型页改三级 + 类别名收成一份（只动前端）→ 第七十六次（`APP_VERSION` = V11.113、`API_VERSION` 仍停在 V11.97，两套号第二十六次分开）**；**V11.114 径向模式的顶栏统计（类别 / 画 / 折，「画」= 真正落位的叶子数，只动前端）→ 第七十七次（`APP_VERSION` = V11.114、`API_VERSION` 仍停在 V11.97，两套号第二十七次分开）**；**V11.115 径向布局加第 4 环（容量按各自宽度累加 + 扇区按弧长需求分，48 个词全落位）→ 第七十八次（`APP_VERSION` = V11.115、`API_VERSION` 仍停在 V11.97，两套号第二十八次分开）**；**V11.116 删掉两级径向布局与旧状态机（无消费者的 567 行，只动前端）→ 第七十九次（`APP_VERSION` = V11.116、`API_VERSION` 仍停在 V11.97，两套号第二十九次分开）**；**V11.117 径向折叠/筛选保留视口（只有换中心词才 fit，只动前端）→ 第八十次（`APP_VERSION` = V11.117、`API_VERSION` 仍停在 V11.97，两套号第三十次分开）；V11.118 关系 target 出接口前清洗（动的是 `web_service/`）→ 第八十一次，两者同步到 V11.118（**两套号重新合成一个**）；V11.119 换图标（实心圆角方块 + 白四瓣，只动 `frontend/vue_latest` 静态资产与 `build/`、`tests/`，`web_service/` 一行未改）→ 第八十二次（`APP_VERSION` = V11.119、`API_VERSION` 仍停在 V11.118，两套号第三十一次分开）；V11.120 挂载前那一帧不再把 `{{ }}` 原文画出来（`#app` 加 `v-cloak` + 纯 CSS 启动画面，只动 `frontend/vue_latest` 静态资产与 `tests/`，`web_service/` 一行未改）→ 第八十三次（`APP_VERSION` = V11.120、`API_VERSION` 仍停在 V11.118，两套号第三十二次分开）；V11.121 免责弹窗底部「下面还有条款」不再叠字（衬底在文字前变实白 + padding-top 14px，只动前端 css 与 `tests/`，`web_service/` 一行未改）→ 第八十四次（`APP_VERSION` = V11.121、`API_VERSION` 仍停在 V11.118，两套号第三十三次分开）；**V11.122 词汇智能体一档**（词族树 + 语义最短路径 `/api/word/<a>/path/<b>` 双向 BFS + 词源「涉及语言」条带，真改 `web_service/query_graph.py` / `etymology_origin.py` / `routes/graph.py`）→ **第八十五次**（`APP_VERSION` = V11.122、`API_VERSION` = V11.122，**两套号重新合成一个**，`API_VERSION` 从 V11.118 直接跳到 V11.122）；**V11.123 二档⑥ 发音音节着色**（`us_pron.py` 把 `ipa_of` 内部的音节边界抽成 `syllables_of`，`get_word` 每个 reading 带 `syllables`，重音文案 `stress_labels` 后端下发）→ **第八十六次**（`APP_VERSION` = V11.123、`API_VERSION` = V11.123，后端真改继续同步）；**V11.124 二档⑤ 搭配语境例句**（`collocation.attach_examples` 只认同一句同时含中心词与搭配词，`oewn.get_examples` 轻量出口，四种空状态分开报）→ **第八十七次**（`APP_VERSION` = V11.124、`API_VERSION` = V11.124，后端真改继续同步）；**V11.125 三档⑦ AI 词源叙事**（`AIHelper.etymology_story` 复用 `build_context` 的 `etymology_story` 分支 + `/api/etymology/story` 路由，无 AI 时下发结构化词源链 `chain`）→ **第八十八次**（`APP_VERSION` = V11.125、`API_VERSION` = V11.125，后端真改继续同步）；**V11.126 三档⑧ 形近/音近易混词**（新增 `web_service/confusables.py`：形近 = Damerau-Levenshtein ≤ 1 含相邻换位、音近 = ARPAbet 去重音后音素序列编辑距离 ≤ 1、`basis` 三档 both/form/phon 不合并；**不新增第 10 个库** —— 按长度分桶（只比 L±1）+ 音素变体哈希限缩，避免改 `READONLY_DBS`/`DATA_VERSION.json`/MSIX 那三处不可验证的链路；两条路由 `/api/word/<w>/confusables` + `/api/confusables/status`）→ **第八十九次**（`APP_VERSION` = V11.126、`API_VERSION` = V11.126，后端真改继续同步）；**V11.127 前端换词竞态修复**（`utils.js` 新增 `createSeqTicket`，主查询 + 8 个加载器在赋值前验票，晚到的旧响应整条丢弃、含它的失败；词源故事「一律防连点」改成「同词防连点、换词接管」；无头 §39 21 项 + 假绿 8/8）→ **第九十次**（`APP_VERSION` = V11.127、`API_VERSION` 仍停在 V11.126，本版只动前端）；**V11.128 前端四项细节优化**（`.etymology-story-btn` 补齐自足样式、删掉三个不存在的 `btn*` 类；`v-press` 指令让 46 个可点击 div/span 能被 Tab 到并按回车；`getDailyPlan`/`getStudyReport`/`getVocabStats` 改 computed，模板 60 处调用点不动；12 个模块的 18 处 `fetch` 收口到 api.js 的 `Http`，DEBT-001 关闭）→ **第九十一次**（`APP_VERSION` = V11.128、`API_VERSION` 仍停在 V11.126，本版只动前端与工具链）；**V11.129 换词门接到渲染上 + 68 处死字号**（五个 `xxxMatchesWord` 从「写好了没人用」接到模板 —— `<template v-else-if>` 只罩内容与空态、`v-if="xxxError"` 留门外前方，因为请求失败是当前请求的事实；删掉 68 处被全局 14px `!important` 压掉、从来没生效过的 `font-size`；顺手修 `template_tags()` 的撇号缺陷：标签 854 → 2,825，类名集合碰巧不变所以 §1 一直绿，坏的是类名→宿主映射）→ **第九十二次**（`APP_VERSION` = V11.129、`API_VERSION` 仍停在 V11.126，本版只动前端与 tests）；**V11.130 自证系统本身不可信**（7 个 JS 守卫从 V11.128 起崩在加载期 —— `utils.js` 的 `Vue.ref` 在 IIFE 里立即执行、沙盒却只有 `{window, console}`，而桩有 5 份谁也不校验谁；合并成唯一一份后 207 项断言复活。靶子「改坏→跑→改回」缺 try/finally，`_falsify_graph_full` 把 `maxDepth` 永久留在 3、6 个靶子把 CRLF 冲成 LF；统一到 `_falsify_io`（原始字节还原 + AnchorMissing + atexit/SIGTERM 兜底 + verify_restored）。新增 `check_js_guard_boot.py` 与 `check_falsify_hygiene.py`，各自带 3/3、5/5 假绿靶子）→ **第九十三次**（`APP_VERSION` = V11.130、`API_VERSION` 仍停在 V11.126，本版只动 tests）→ **第九十四次**（`APP_VERSION` = V11.131、`API_VERSION` 仍停在 V11.126，本版只动 tests）→ **第九十五次**（`APP_VERSION` = V11.132、`API_VERSION` 仍停在 V11.126，本版只动 tests）→ **第九十六次**（`APP_VERSION` = V11.133、`API_VERSION` 仍停在 V11.126，只动一处生产代码 + tests）** |
| 4 | **不要往 `app.js` 里继续堆功能**。它已超 7.2 万字节，再加会失控。新功能一律走独立模块：`frontend/vue_latest/js/xxx-module.js`，用 `window.createXxxModule(ctx)` 导出，在 app.js 里创建后 `Object.assign(ctx, mod)`（现有代码是 `for (var k in mod) ctx[k] = mod[k]`），并在 `index.html` 追加 `<script>`。**模块需要的响应式状态（ref）统一定义在 app.js 的 setup 或 `use-xxx.js` composable 里再经 ctx 传入** —— 不要新建一条"模块自己建 ref"的路径。composable 只做状态/纯逻辑，不建 app、不发请求。 |
| 5 | **不要用 ES Module / import 语法**。前端全部走 `window.*` 全局挂载，模块在 `index.html` 里按固定顺序引入：constants → utils → api → **use-xxx composables** → vocab-module-v2 → **anki** → speech → ai → morphology → graph → vocab-sync → **cloze** → quiz → report → plan → ai-advice → **family** → **sense-tag** → **collocation** → **ecdict** → **wordnet** → app.js。**顺序错了会 ReferenceError 白屏。**（`family` 创建时就要取 `vocab` 的 `addToVocabBook` 和 `ai` 的 `switchTab`；`cloze` 必须排在 `quiz` 前面：quiz 会调 `ctx.clozeAnswerMatches`；`sense-tag` / `collocation` / `ecdict` / `wordnet` 只读 `ctx` 里的后端响应，排在最后是为了让新增模块的 diff 只落在末尾。**唯一来源是 `index.html`**，别抄这份清单 —— V11.29 起无头回归直接解析它。） |
| 6 | 中文注释、中文文档。Python 脚本顶部写 docstring。 |
| 7 | **新增可执行入口模块**（`web_service/` 下能 `python xxx.py` 直接跑的）时，必须在 import 阶段加一句 `make_console_safe()`（`from console_io import make_console_safe`）。否则输出一被重定向就会因中文/emoji 编码问题崩掉 —— V11.16 的 P1「服务启动即崩」就是这么来的。 |

---

## 2. 开工三步（必做）

```powershell
git pull                      # 1 先同步，避免和另一边的改动打架
```

1. 读 `docs/HANDOFF.md` —— 看「当前状态」「锁」「待办队列」，**领一张任务卡**，在锁表登记。
2. 读 `docs/ARCHITECTURE.md` —— 模块边界、数据流、禁止事项。
   **要新增模块 / 蓝图 / 数据流之前必读**；纯改 UI 可跳过。
3. 读 `docs/VERSION_HISTORY.md` 里**与你任务相关的那几个版本段落**（在文件末尾，V11.9 起）。
   **不要为了理解项目去通读代码。** 版本历史就是给你准备的上下文地图。
3. **开工即写、中途也写**：领到卡立刻在「交接日志」追加一行 `<时间> · <谁> · 开始 Tn`；
   **每完成一项验收再追加一行**。
   理由：面板上的进度计数（如 `Task List 0/6`）**区分不了"在跑"和"卡死"**，
   2026-10-16 人就是因此误判并按了 Undo，把进行中的工作连同临时文件一起删了。

> 为什么强调这个：曾经有一次会话为了找一个丢失的功能，把整个仓库读进了上下文，
> 累计 25 万 token，最后模型开始输出裸的 `<tool_call>` 标记而不是真正调用工具，
> 任务卡死且**不报任何错**。根因就是上下文过大。

---

## 3. 收工三步（必做）

1. **跑验证**（见第 5 节），把结果写进 `docs/HANDOFF.md` 的交接日志。
2. **更新 `docs/HANDOFF.md`**：移动任务卡、更新 HEAD、释放锁。
3. **提交并推送**：

```powershell
git add -A
git commit -m "..."     # 中文，说明改了什么、验了什么、没验什么
git push origin feature/morphology-databases   # 或 feature/windows-package，看你所在分支
```

---

## 4. 上下文控制规则（防卡死）

- 一次任务**最多改 5 个文件**；超过就拆成两次。
- 一次会话只做**一件事**。做完开新会话。
- **模型要固定，不要用 Auto。**
- **临时诊断脚本一律写进 `tests/`**，不要写仓库根目录的 `_xxx.js` / `_xxx.py`。
  根目录的临时文件会出现在"待确认改动"列表里，一旦按 Undo 就会被**连同删除**，
  工作成果直接蒸发（2026-10-16 真实发生过：一份 211 行的验证器就这么没了）。
- 一旦看到输出里出现**裸的 `<tool_call>`、`<arg_value>` 这类标记而没有真实动作**：
  **立刻 Stop → Undo → 开新会话**。等待不会恢复，因为系统认为那一轮已"成功结束"，
  不会触发任何报错路径。
- 动手前先 `git commit` 一次，保证随时可回滚。

---

## 5. 验证（没有浏览器也能验）

```powershell
# 前端无头运行时验证 —— 最重要的一条，能抓整站白屏类问题
node tests/verify_frontend_headless.js
#   VM 里加载全部 36 个 JS 文件（29 个模块 + app.js + 6 个库文件）+ DOM 桩，真实执行 setup()，共 28 节
#   再注入合成数据检查 曲线 / 测验 / 报告 / 词表隔离 / txt 解析 / GBK / 词族 / 翻译失败态
#   / 图谱导出 / AI 建议 / 每日计划 / 收藏并入单词本 / 词表导入导出 / 本地存储形态 / 例句挖空
#   （词族用可控 fetch 桩演了 正常 / 索引未建 / 503 三种状态，V11.28 补 11.7：
#     词根·词缀判定与 family_kind='affix' 的降级态 + 换词必须清空上一轮的判定状态；
#     翻译第 12 节钉的是「失败时英文原文绝不能进中文栏」+ 一键重试只补失败的；
#     AI 建议第 14 节钉的是「失败路径下 adviceText 必须为空」+ 空数据一个请求都不许发；
#     每日计划第 15 节钉的是「目标 = 已完成 + 待完成」两条恒等式 + 口径与列表同源，
#     15.9 专门**绕过 setActiveDeck 直接改 activeDeckId**（模板 v-model 走的就是这条）；
#     第 16 节钉旧收藏迁移：幂等 / 不覆盖同名 / 畸形数据不动 / 角标口径与单词本同源；
#     第 17 节钉词表导入导出：Anki 文件头 / 标签列 / 引号字段 / HTML / 空范围不出文件，
#     以及**往返不变量**（导出 → 导回 → 词 / 音标 / 释义逐字一致），它同时覆盖导出与导入两侧；
#     第 18 节钉外部数据入口的**重启不变量** —— 坏数据（数组 / 字符串 / 坏 JSON）
#     下 setup() 不许抛错、加词 → 重启 → 词仍在，且坏数据有备份 + 有可见提示；
#     同时钉「好数据不许被连坐」：合法值必须原样保住，只有脏值才落回默认；
#     第 19 节钉例句挖空：切句（含缩写 St. 不许断）/ 11 条过滤逐条 / 整词边界 /
#     **确定性择优** / 判卷容错 / 三分计数（出题 · skipped · failed）/
#     空结果不许置 quizFinished / 两层空导出守卫 / 挖空卡不许被当词表导回）
#   V11.29：加载顺序**不再手抄** —— 第 1 节直接解析 index.html（顺序的唯一来源），
#     并检查「js/ 下有文件没被 index.html 加载」（孤儿）与「最后一个是 app.js」；
#     第 3 节的关键接口清单现为 149 项（V11.29 补了 switchTab / getDailyQuota / saveVocab / currentScopeName）
#   退出码 0 = 通过；1 = 有问题

# ctx 契约（V11.29）：把 46 个「模块↔模块」依赖点冻结成快照，防提供方改名导致的**静默失效**
venv_rag/Scripts/python.exe tests/check_ctx_contract.py
#   为什么需要它：无头那 128 项只钉「模板引用的名字」（防白屏），**盖不住跨模块调用** ——
#   实测把 switchTab 改名后整轮回归 exit 0、全绿（消费方是 `if (ctx.switchTab)` 守卫调用，
#   点词族里的词只是不切标签页，不报错不白屏）。本脚本 + 快照钉住 47 个点（另有 166 个「读 app.js 核心 ref」的点由 hub 侧统计）：
#   提供方改名/删导出 → 红；依赖面悄悄扩大 → 红；出现「悬空读」→ 红（防同名局部变量遮蔽）
#   重建快照（先人工复核依赖面）：measure_ctx_surface.py --freeze

# 假绿检验（V11.26 起脚本化）：把每处修复逐个改坏，确认断言**真的会红**，再按 md5 还原。
#   为什么需要它：测试通过本身不构成证据 —— V11.17/V11.22 都出现过「改坏了测试还是绿的」。
python tests/_falsify_v1126.py      # V11.26 的 6 项（本地存储形态）
python tests/_falsify_v1127.py      # V11.27 的 8 项（例句挖空），复用 v1126 的驱动
python tests/_falsify_v1128.py      # V11.28 的 7 项（词根/词缀判定），同样复用 v1126 的驱动
python tests/_falsify_v1130.py      # V11.30 的 7 项（词族前缀归一），同样复用 v1126 的驱动
python tests/_falsify_v1131.py      # V11.31 的 6 项（图谱样式表守卫），同样复用 v1126 的驱动
python tests/_falsify_v1132.py      # V11.32 的 9 项（WordNet 字段映射/回填守卫）
python tests/_falsify_v1133.py      # V11.33 的 10 项（反义分类/隐藏守卫）
python tests/_falsify_v1134.py      # V11.34 的 10 项（释义分组/词性归一）
python tests/_falsify_v1135.py      # V11.35 的 10 项（语域/主题打标）
python tests/_falsify_v1136.py      # V11.36 的 15 项（搭配网络，含 2 项数据侧）
python tests/_falsify_v1137.py      # V11.37 的 16 项（ECDICT，含 3 项数据侧）
python tests/_falsify_v1138.py      # V11.38 的 13 项（极性/语义韵，含 1 项反向约束 + 4 项数据侧）
python tests/_falsify_v1139.py      # V11.39 的 12 项（当代词频，含 1 项反向约束 + 4 项数据侧）
python tests/_falsify_v1140.py      # V11.40 的 12 项（词网义项，含 1 项反向约束 + 4 项数据侧）
python tests/check_oewn.py          # V11.40 词网义项守卫：185 项断言 / 6 节（含独立 SQL 复算 + 真走 Flask 路由）
python tests/_falsify_v1141.py      # V11.41 的 12 项（美式读音，含 1 项反向约束 + 4 项数据侧）
python tests/check_cmudict.py       # V11.41 美式读音守卫：171 项断言 / 6 节（独立 SQL + 独立正则，真走 Flask 路由）
python tests/measure_cmudict_coverage.py  # V11.41 覆盖率四层对账（6.77% / 99.89% / 真缺口 39,609 / 四种归一化方案）
python tests/extract_cy_style_whitelist.py /tmp/cy.js  # cytoscape 样式白名单提取（别手抄）
#   输出每项的 HIT / MISS 与还原后的 md5 是否一致；有 MISS 或还原不一致则退出码 1
#   ⚠️ 脚本按行匹配源码，必须先归一换行 —— 工作副本里 app.js 是 CRLF、其余 JS 是 LF
#   ⚠️ 脚本会**临时改写工作副本**：动文件前先整体预检片段完整性，并装了 SIGTERM/SIGINT
#      处理器（被 kill 时先还原再退出）。跑完仍建议核一遍：
#      grep -rn '假绿检验' frontend/vue_latest/js/     # 必须为空，否则说明上次被中断、文件停在改坏状态
#
#   ⚠️ 靶文件必须跟着函数走（P2~P4 的规矩同样管假绿脚本）：`_falsify_v1170` 的预热
#      锚点曾随 V11.78 / P3 / P4 搬进 `ai/providers.py`、`warmup.py`、`server_main.py`、
#      `ai_status.py`，2026-11-25 已重定位复活（16/16 + 反向 1/1）。只查旧文件会
#      得出「锚点全死」的错误结论 —— 必须全仓扫，且 MSG 要按**完整消息**比对。
#   ⚠️ 共用驱动器 `_falsify_v1126.PY`：`venv_rag` 存在就用，否则回退 `sys.executable`；
#      硬钉不存在的 venv_rag 会让脚本连「哪条锚点过时」都打印不出来。
#   ⚠️ `check_warmup.py` 缺 `requests` 时以 rc=2 明确报「运行时用例未执行」且不输出 PASS；
#      假绿检验的 runner 在这种环境下会因预期消息不出现而 MISS（正确行为，不是缺陷）。

# 例句挖空的「例句可用率」测量（真库 + 真模块，固定窗口可复现）
node tests/measure_cloze_coverage.js
#   输出 raw（整条不切句）vs split（先切句再筛）两套覆盖率的绝对数，
#   以及「后补四条过滤（方括号/诗句/引号配对/露骨内容）」的取舍代价
#   ⚠️ 它调项目 venv 的 python 读库，所以必须在装了 venv 的机器上跑

# 词族质量测量（V11.28）：写死 40 个词，产出「可疑词干（词缀冒充词根）占比」，前后对照可复现
venv_rag/Scripts/python.exe tests/measure_family_quality.py
#   典型输出：修前 11/40 = 28%，修后 0/40 = 0%
#   ⚠️ 同样要项目 venv（读 data/word_family.db）

# 词族前缀归一的「增益 / 噪声」测量（V11.30）：只读，先量再改
venv_rag/Scripts/python.exe tests/measure_family_prefix_gap.py
#   --mode chain（默认）＝**定案口径**：剥掉前缀后，剩下的形态必须**本身就是语料里出现过的 target**
#   --mode strip ＝被否决的反例口径（纯字符串剥离），留着当对照
#   宽表（56 前缀）实测：strip → 43,619 对 / 36,689 词（9.20%）；chain → 33,189 对 / 29,746 词（7.46%）
#   写进代码的则是**裁剪后的 17 条前缀 + 正交对齐 + 词根非前缀 + 规模门槛**，落库净增 **5,145 对**
#   ⚠️ 末段「去重后预计真实新增」读的是**当前库**：索引重建后再跑会变小（边已在库里）
#   ⚠️ 同样要项目 venv（要读 data/word_family.db 与主库）

# 词汇关系扩展的「数据可行性」测量（只读，8 节）：先量再谈能不能做
venv_rag/Scripts/python.exe tests/measure_relation_gap.py
#   产出 docs/RELATION_ROADMAP.md 里的**每一个数字**（该文档只引脚本名，不手抄数字）
#   核心结论：主库里 0 条的 entailment/cause/holonym/… 其实**源里就有**（WordNet 已提取、导入层没映射）
#   ⚠️ 抽样口径：kaikki 用**行序等距**（每 373 行取 1）。**不要**改回「读文件头切片」（字母偏置）
#      或「按字节 seek」（长度偏置）—— 两者都把 ipa 覆盖率从 9.37% 抬到 86.3% / 35.2%
#   ⚠️ 末段「与主库对账」用来识别**假缺口**：源里含 "ipa" 的行 139,949 vs 库内非空音标 139,948 → 1:1，不是缺口
#   ⚠️ 同样要项目 venv（读主库 + data/word_family.db + 扫 3.3GB kaikki，整轮约 3~5 分钟）

# 反义关系分层的「先量再改」（V11.33，只读，8 节）
venv_rag/Scripts/python.exe tests/measure_antonym_quality.py
#   产出 docs/RELATION_ROADMAP.md §5.1 / §10 与 README §6.10 里的**每一个数字**（文档只引脚本名）
#   核心结论：路线图原写的「13.0% 是噪声」不成立 —— 那 13.40% 单方向命中里绝大多数是**真反义**
#   （happy/unhappy、possible/impossible、regular/irregular）；**构词方式 ≠ 噪声标签**
#   ⚠️ 判据落在**数据侧**（WordNet 12,520 词条 membership），不能落在字符串上
#     （kaikki 有 136 万 headword、连 nonabhorrent 都收，当不了词条判据）
#   ⚠️ 判据方向：看**带前缀那一侧**是不是词条，不是看基形 —— 看反会误杀 finity/infinity
#     /abled/disabled/scathed/unscathed（58 行，基形是逆构/黏着形）
#   ⚠️ 别把 136 万 kaikki headword 读进 Python `set`（会 OOM 连父 shell 一起杀掉）；
#     别对 516 万 `relation_categories` 用 `LIKE '%比较级%'`（全表子查询，同上）

# 反义分层的两条守卫（V11.33，都解析来源，不手抄清单）
venv_rag/Scripts/python.exe tests/check_antonym_backfill.py
#   小库先行（2.5 s）：按**真库 DDL** 建内存库，8 个反义用例 + 2 个等级屈折行 + 1 个同义对照行
#   钉住：每种 kind 判对 / extra 合并后 wordnet 的 pos 不丢 / 两侧来源判定一致 /
#   行数前后一致 / 非反义分类行一字未动 / 幂等 / diff_snapshot 真能抓到越界改动 / 覆盖率
venv_rag/Scripts/python.exe tests/check_antonym_taxonomy.py
#   真库守卫（12.2 s，5 节）：权威表自洽 / 无孤儿且子类 ⊆ 合法值 / **重算一遍逐行比对** /
#   evidence 与 pos / 前端契约（`HIDDEN_RELATION_SUB_CATEGORIES` 与 SUB_INVALID 一致 + app.js 四处接线）
#   ⚠️ 它 import 权威模块 `data_processing/antonym_taxonomy.py`，规则只有那一份

# 放进假绿检验（V11.33，10 项，含 2 项反向约束；约 3 分钟，建议后台跑）
python tests/_falsify_v1133.py

# 多义拆分（V11.34）—— 先量「一行到底是什么」，再改展示
venv_rag/Scripts/python.exe tests/measure_polysemy_gap.py
#   7 节，2,380,743 行全量一遍过（约 3 分钟）。产出 README §6.11 / 路线图 §11 的**每一个数字**
#   核心结论：`words` 一行 = 「词 + 词性 + 词源组」条目（bank 13 行），不是「一个词」；
#   后端按行序拍平 = 只显示第一个条目。26,097 个词超 5 条，其中 12,732 个前 5 条全来自第一个条目
#   ⚠️ 别把全库读进内存（攒 238 万行的 dictionaries 会 OOM），流式 + 只留聚合量
#   ⚠️ 同形组要按「同源同词性」数，不是按「同词性」数 —— 后者会把「5 个源各收一次」当同形义
venv_rag/Scripts/python.exe tests/check_polysemy_split.py
#   45 项断言 / 7 节 / 约 2 s：真库 DDL 建小库 + **调用真函数** `query_word_metadata()`
#   钉住：entries 逐行对得上 / **归属分区**（+ 独立复算 + 内建自测）/ 词性归一 / 去重口径与旧实现一致 /
#   空条目与字符串释义 / 真库实况 / **前端源码契约**（老的 `slice(0, 5)` 必须已消失）
venv_rag/Scripts/python.exe web_service/pos_norm.py
#   词性归一自检（别名 / 标签 / 排序 / 未知值）：**词性表只有这一份，前端不许再写**
python tests/_falsify_v1134.py
#   10 项（含 1 项反向约束），约 80 s；复用 `_falsify_v1126.run_checks`

# 义项级语域 / 主题标签（V11.35）—— 先量「源里有、库里到底有没有」，再决定打在哪个粒度上
venv_rag/Scripts/python.exe tests/measure_register_gap.py
#   9 节，3.3 GB kaikki（1,492,836 行 / 1,787,236 义项）全量一遍过，约 4 分钟
#   产出 README §6.12 / 路线图 §12 的**每一个数字**（文档只引脚本名，不手抄）
#   核心结论：`words` 表**根本没有 tags 列**（建库只取 glosses，tags/topics 整段丢弃）→
#   「源里有、库里 0 条」；语域真实覆盖 **9.76% 义项**（不是路线图写的 14.7%）
#   ⚠️ 收敛表 import 自 `web_service/register_taxonomy.py`，脚本里**没有第二份表**
#   ⚠️ 语域标签要按**数组元素**数，别在整行 JSON 上做子串匹配：`formal` 会命中 `informal`、
#      `archaic` 会命中词源正文 → 旧文档的「15 种 / 220,099 次」就是这么数出来的
#   ⚠️ 别把 1,492,836 个 id 塞进 dict（会 OOM）；用 `array('q')`（Windows 上 `'l'` 只有 4 字节）
venv_rag/Scripts/python.exe tests/check_sense_tags.py
#   104 项断言 / 7 节 / 约 3 s：收敛表 / 表结构 / 全库不变量 / 真实词 / API 端到端 / 缺表降级 / 前端契约
#   钉住：`def_index` 不越界 / topic `rank` 从 0 连续且 `rank=0` 唯一 /
#   **「部分义项带语域」的行 29,012 行 > 10,000**（标签被按词平摊 → 掉到 0，而界面看不出异常）/
#   API 标的释义与库里的**按文本**是同一批（⚠️ 不是按 `def_index`，两个下标空间不同）
#   §3 带**内建自测**：造两个内存库证明判据不是空转
venv_rag/Scripts/python.exe data_processing/backfill_sense_tags.py --help
#   回填（默认干跑，`--apply` 才写）。写前备份 4.46 GB + 单事务 + 写后 7 项不变量 + 旧表签名比对
#   ⚠️ 逐行断言 `len(defs) == cnt[line_no]`，不符就整事务 ROLLBACK（下标错位比不写更糟）
venv_rag/Scripts/python.exe web_service/register_taxonomy.py
#   收敛表自检：14 个语域 code / 6 个组 / 80 个主题标签 / 6 类未知值行为（表外一律 None，不猜）
python tests/_falsify_v1135.py
#   10 项（含 1 项反向约束），约 100 s；A~I 改坏、J 把「部分义项带标签」的判据放水成恒不成立

# 搭配网络（V11.36）—— 先发现「语料是带标注的」，再谈共现
venv_rag/Scripts/python.exe tests/measure_collocation_gap.py
#   6 节，500 个语料文件全量两遍，约 2 分钟；产出 README §6.13 / 路线图第 5 项的每个数字
#   核心发现：`brown.zip` 是**带词性标注**的（`The/at Fulton/np-tl`），旧 `count_words()` 用
#   `[A-Za-z]+` 在整行原文硬切 → `np`/`tl` 被当成词，而它们本来就全小写、靠「只留小写」挡不住
#   → `word_freq` 频次第一是 `nn`（169,970 次），`in` 被高估 6.7 倍
#   ⚠️ 门槛用数据定：只留实词 count≥2 覆盖 70.7%，加介词/小品词 → 94.2%；PMI 只当门槛（≥1.0）
venv_rag/Scripts/python.exe tests/check_collocations.py
#   130 项断言 / 6 节 / 约 4 s：词性权威 / 表结构 / 全库不变量（含独立复算 PMI）/ 真实词 /
#   API 端到端（真走 Flask 路由）/ 前端契约。§3 带**内建自测**（两个内存库证明判据不空转）
venv_rag/Scripts/python.exe web_service/brown_corpus.py
#   语料读取自检 6 组：标注 / 纯文本 / 标签归一 / 标点 / **词形门槛** / 文件筛选
venv_rag/Scripts/python.exe data_processing/build_collocations.py --help
#   搭配表构建（默认干跑，`--apply` 才写 data/collocations.db；先写 .tmp 再 os.replace）
venv_rag/Scripts/python.exe tests/measure_code_size.py
#   代码规模口径（文档里的「约 5.04 万行」「21 个前端文件」由它复现）
#   ⚠️ 规模数字**只许这样来**：不许「上次的数 + 增量」（V11.38 开工时就把它算错过一次）。
#   核对「上一版是多少」→ 先 `git worktree add <临时目录> <commit>` 再在里面跑本脚本。
# —— 外部数据源对账（`docs/EXTERNAL_DATA_SOURCES.md` 里每个覆盖率都由这四条复现）——
#   数据文件先下到临时目录，都不进仓库；命令见该文档 §7
venv_rag/Scripts/python.exe tests/measure_external_coverage.py --ecdict <ecdict.csv>
#   ECDICT：770,611 行 / 前 2 万词覆盖 93.91% / 屈折**去重后 81,177 条边**
#   ⚠️ §5 已改成**复用** `data_processing/build_ecdict.py` 的 `edges_from_exchange()` +
#   `dedupe_edges()`（单一实现铁律）。第一版这里自己另写了一份，把 `0:`/`1:` 当成边、
#   把 `pd`/`s3` 整串当类型码，量出 196,391 —— 真值 81,177。
venv_rag/Scripts/python.exe tests/measure_oewn_coverage.py --oewn <oewn2025 目录> --sentiwordnet <sw.txt>
#   OEWN 2025：107,519 个 synset / 义项级反义 3,994 对 / **offset 对齐只命中 0.005%**（详见 §6 坑表）
venv_rag/Scripts/python.exe tests/measure_wordfreq_coverage.py --wordfreq-path <pip --target 目录>
#   wordfreq：英语 token 表 321,180（**不是词表**）→ 纯 [a-z]+ 289,023 = 89.99%
#   ⚠️ 旧注释写的「词形覆盖 1.50% → 13.83%」是**lower 后在词表**的口径（把带撇号的也算进去了）；
#   V11.39 实测的入库口径是 **192,642 / 1,412,855 = 13.63%**（纯字母且查得到）。
#   「丢弃 32,157」的五个分类**有重叠，不能相加**（相加 59,679）。
venv_rag/Scripts/python.exe tests/measure_polarity_coverage.py --vader-path <目录> --sentiwordnet <sw.txt>
#   极性词典对搭配词覆盖率：VADER 11.28% vs SentiWordNet 69.37%
#   ⚠️ **这三个数都是虚高口径**（「词典里有这个条目就算覆盖」），V11.38 实测真实可用是
#   **29.84% / 33.66% / 67.22%**（根因：76.33% 的 synset 是纯客观的 Pos=Neg=0）。
#   脚本故意没改（留作对照），但**新代码不许引用 69.37% / 85.60% / 95.07%**。
#   订正块见 docs/EXTERNAL_DATA_SOURCES.md §3.2
venv_rag/Scripts/python.exe tests/check_ecdict.py
#   ECDICT 补充库守卫：232 项断言 / 6 节（§3 用**外部英语事实**当判据：
#   go→went/gone/going/goes、child→children、good→better/best、mouse→mice；
#   §4 带判据自检；§5 真走 Flask 路由；§6 前端契约）
venv_rag/Scripts/python.exe tests/check_polarity.py
#   极性 / 语义韵守卫：170 项断言 / 6 节（表结构 / 全库不变量 / 真英语事实 /
#   判据自检 / API 端到端 / 前端契约）
#   ⚠️ §5 的「独立复算」是**守卫自己 sqlite3 查库自己算** —— 不许调 compute_prosody，
#   否则被测代码改坏时两边一起变、永远相等，等于拿它自证（V11.38 假绿 D 项就这么漏过一轮）
venv_rag/Scripts/python.exe data_processing/build_polarity.py --help
#   极性库构建（默认干跑报数，`--apply` 才写 data/polarity.db，约 20 秒；先写 .tmp 再 os.replace）

# 当代词频（V11.39）—— 先量「过去到底有多少成员有词频信号」，再谈换信号
venv_rag/Scripts/python.exe tests/check_wordfreq.py
#   140 项断言 / 6 节（表结构 / 全库不变量 / 真英语事实 / 判据自检 / API 端到端 / 前端契约）
#   §3 用**外部英语事实**当判据：the=7.73 且全库第一 / computer·internet·happy > abacus /
#   internet·smartphone·website·online·email 必须在库（1961 年的 Brown 不可能有）
#   §4 判据自检：5 类坏行（The / e-mail / ghost=0 / huge=9.5 / bad_band）全抓 + 干净库 0 误报
#   ⚠️ §5 的「独立复算」是**守卫自己 sqlite3 查库自己算**（同 §6 方法论）
venv_rag/Scripts/python.exe data_processing/build_wordfreq.py --help
#   当代词频库构建（默认干跑报数，`--apply` 才写 data/wordfreq.db，约 30 秒）
#   ⚠️ 过滤顺序就是判据：**先 `iter_wordlist` 当白名单 + `^[a-z]+$` 过滤，再 `zipf_frequency` 取值** ——
#   反过来会把假值带进库（`zipf_frequency('e-mail')` = 4.61 那是 `mail` 的值，`e-mail` 不在词表）
venv_rag/Scripts/python.exe tests/measure_zipf_ranking.py
#   词族排序**改动前后对照**（同一批 400 个词干 / 同一份生产代码 `get_family()`，只切换 zipf 库）
#   典型输出：top1 变 109/400 = 27.25%、top5 变 235/400 = 58.75%；
#   候选成员 32,813：当代命中 7,204 = 21.95% vs Brown 命中 931 = 2.84%
#   ⚠️ 它读真库 + 真主库，约 1 分钟；**变化不等于改进**，所以守卫 §5 拿外部英语事实钉住方向

# 美式读音（V11.41）—— 音标的第二套体系，先量「到底补得上多少」再动手
venv_rag/Scripts/python.exe tests/check_cmudict.py
#   171 项断言 / 6 节（表结构 / 全库不变量 / 真英语事实 / 判据自检 / API 端到端 / 前端契约）
#   §2 用**独立 SQL + 独立正则**复算：主键唯一 / 词形字符集 [a-z'.\-]（允许撇号开头）/
#   variant 0..n-1 连续 / phones == 空格数+1 / 元音必须带重音位而辅音不许 / 注释词 0 处 /
#   无元音读音**正好是那 8 个词**（fs hm hmm hmmm mm sh shh ths）
#   ⚠️ dual_primary / no_stress 必须用**独立 Python 循环**数 `endswith('1')` ——
#   写成 SQL `REPLACE(arpabet,' 1','')` 会恒 0（token 是 IH1，前面没空格），守卫就空转了
venv_rag/Scripts/python.exe tests/measure_cmudict_coverage.py
#   覆盖率四层：对主库 6.77% / 前 1 万 99.89% / 与 ECDICT 只重合 23.13% / 真缺口 39,609
#   同时并排列出**四种归一化方案**（原样最好）—— 归一化的结论不许当通则，按源量
venv_rag/Scripts/python.exe data_processing/build_cmudict.py --help
#   美式读音库构建（默认干跑报数，`--apply` 才写 data/cmudict.db，约 5 秒）
#   ⚠️ 必须先剥行内 `#` 注释再分词（22 行），否则 french/danish 会被当成音素，
#   音素表 69 → 84，而**坏行数还是 0**、不会报错
python tests/_falsify_v1136.py
#   15 项（含 1 项反向约束 + 2 项数据侧），约 120 s
#   ⚠️ 数据侧两项要先 `cp data/collocations.db data/_bad_*.db` 再改坏（脚本自己造、自己删）
#   ⚠️ 改 pmi 必须带 `side`：`take ↔ place` 左右各有一行，只按 (word, colloc) 会改到 2 行

# 把上面几套验证的**真实 stdout** 收成一页 HTML 证据（不手写、不修图），给人眼看/存档用
venv_rag/Scripts/python.exe tools/_build_v1126_evidence.py
#   产出 outputs/v11.26-验证证据/验证证据.html（outputs/ 已在 .gitignore 里）

# Python 用项目自带虚拟环境（已装 flask），不要用全局 python
venv_rag/Scripts/python.exe tests/test_vocab_sync.py   # 单词本同步后端回归，16 项
venv_rag/Scripts/python.exe tests/test_word_family.py  # 词族回归，101 项（秒级；含端到端排序断言 + 词根/词缀判定 + 前缀归一 + 反向约束，需索引已建）
venv_rag/Scripts/python.exe tests/test_console_safety.py    # V11.16 输出编码回归，6 项
venv_rag/Scripts/python.exe tests/smoke_service_startup.py  # V11.16 真启动一次服务再校验，约 10 秒
venv_rag/Scripts/python.exe tests/test_translate_contract.py  # V11.19 翻译接口契约，14 项（秒级，不连 Ollama）

# V11.15 词族：首次使用必须建索引（约 65 秒，只需一次）
venv_rag/Scripts/python.exe web_service/word_family.py --build
#   --build 会同时建两张表：family_stems（词干反查）+ word_freq（语料词频，排序用）
#   词频来自 data/sources/brown.zip —— 它在 data/ 下、不进版本库，换机器后不存在，
#   排序会自动退化为「义项数优先」（仍可用）。补词频：--freq-only（约 5 秒）
# 建完可自查：--query portable

# 前端语法（node 需要盘符路径，不能用 /f/...）
node --check frontend/vue_latest/js/app.js

# 起服务（浏览器验证用，属于 VS Code / CodeBuddy 的活）
cd web_service
venv_rag/Scripts/python.exe web_api.py --db ../data/unified_db/vocabulary.db --port 5000
# ⚠️ cwd 是 web_service，所以 --db 必须写 ../data/unified_db/vocabulary.db
#    （早期文档这里写 `<path>/vocabulary.db`，照抄会直接启动失败）
# 然后打开 http://localhost:5000
```

**跑 Python 脚本前先设 `PYTHONIOENCODING=utf-8`**：

```powershell
$env:PYTHONIOENCODING='utf-8'
```

本机 locale 是 cp1252（非 UTF-8），**输出被重定向/走管道**时（后台任务、写日志文件、CI、
`cmd /c "python x.py > out.txt"`）Python 会退回 cp1252 并 `errors='strict'`，
于是 `print("中文")` 直接抛 `UnicodeEncodeError` —— 表现是"脚本莫名其妙失败在第一句中文输出上"。
V11.16 起 `web_api.py` / `ai_helper.py` / `word_family.py` 会自己做这个处理
（见 `web_service/console_io.py`），但**独立的临时脚本**仍建议显式设一下，省得排查半天。

**起服务前必做**：先确认端口上跑的是**当前代码的进程**，不要只看版本串。

```bash
curl http://localhost:5000/api/stats                  # 看 version
curl http://localhost:5000/api/word-family/status     # 看功能探针（更可靠）
curl http://localhost:5000/api/word/take/reference    # V11.37 起：有 phonetic_scheme 才是新进程
```

- 端口上很可能有**上一次留下的旧进程**（2026-10-16 在 5000 端口先后发现过 V11.13、V11.15 的僵尸进程，
  都是当天更早启动、之后代码改过但进程没重启的）。
- **`/api/stats` 的 version 可能合法地落后于前端版本号**：`API_VERSION` 是 `web_api.py` 里的硬编码常量，
  只在**后端真改了**时才递增；纯前端版本（如 V11.20～V11.27）不会动它，那段时间后端一直停在 V11.19。
  **V11.28 后端真改了（`word_family.py`），它才递增到 V11.28** —— 但即便如此，它也只说明「代码是哪一版」，
  不说明「端口上进程重启过」。
- 所以要验的是**功能探针**：`/api/word-family/status` 的 JSON 里有没有 `"ranking":"corpus-freq"` 和 `freq_words`。
  没有 = 端口上是 **V11.18 之前的旧进程**（缺词频排序），必须重启。
  再往后的形状：`/api/word/take/collocations` 有 `stats.min_count` = ≥ V11.36；
  `/api/word/take/reference` 有 `phonetic_scheme` = V11.37；
  `/api/word/take/collocations` 的 `prosody.min_tokens` 存在 = ≥ V11.38；
  `/api/word-family/status` 有 `zipf_available` 且 `ranking` 为 `"zipf+brown"` = V11.39
  （**V11.43 起改叫 `"zipf+corpus"`**）；
  `/api/wordnet/status` 有 `domain_kinds` 且 `synsets` 为 107,519 = V11.40；
  `/api/pron-us/status` 有 `arpabet_tokens` 且 `words` 为 126,052 = V11.41；
  `/api/word/take/collocations` 的 `stats.rows` ＞ 300 万 = V11.42（Brown 口径只有 149,123）；
  `/api/word-family/status` 的 `ranking` 为 `"zipf+corpus"` = V11.43
  （`freq_words` = 68,847 才是真换了语料，Brown 口径是 21,569）；
  `/api/word/radio/network?max_nodes=50` 的 `nodes` 里 `type` 有 **≥ 8 种** = V11.44
  （≤ V11.43 只有 1 种；**这个缺陷不报错**，只能靠探针发现）；
  `/api/word/orchestra/cooccurrence` 有 `edges` = **V11.45**（≤ V11.44 没有这个接口；
  它返回「一阶搭配词之间谁跟谁抱团」，与 `/collocations` 是两件事，**不新建库**）；
  `curl /api/wordnet/status` 的 `indexes` 里有 **`idx_dom_synset`** = **V11.47**
  （这条探的是**库里的索引**而不是代码：少了它查询结果一模一样、只是慢 20 倍，
  从数据上完全看不出来 —— 所以必须由接口显式报出来）。
  ⚠️ **以上全是后端探针，它们判不出「页面能不能渲染」**：V11.27～V11.45 这些探针条条正常，
  真实浏览器里却是白屏（模板少一个 `]`，V11.46 修）。前端另有一条硬判据：
  `agent-browser eval "document.getElementById('app').children.length"` 必须 **> 0**
  （白屏时是 **0**；`/` 的状态码与 `curl \| diff` 都看不出区别）。
- 反过来，**前端静态文件是 Flask 按请求读盘的**，改完立刻生效，**不需要重启服务**。

---

## 5.1 架构护栏与"没有真库也能验"（2026-11-25 补）

冻结期（V11.121 之后）新增的这几条**只读、不碰生产代码**，但它们是重构的前提：
没有它们，"改一行"和"改坏了"在机器眼里没有区别。

```powershell
# 声明层（人写意图）→ 事实层（代码图）→ 门禁（一致性判定）
python tools/build_codegraph.py --check      # 图与代码零差异；54 模块 / 153 边 / 41 路由 / 39 唯一路径
python tests/check_architecture.py           # 按 manifest 复算 ARCH-001~012；warn 9 处是有意留的
python tests/check_schema_contract.py --selftest
#   schema 契约 = 9 库 / 33 表 / 39 方言变体；SC-05 让 **sqlite3 自己**解析 raw 再比列，
#   不靠抽取器自证；--selftest 12/12 造违规必须变红（含"注释吞列""拼接引号""主键列序"）
python tools/extract_schema.py --apply       # 只在**改过建库脚本**后跑；产物过期 check 会红
python tests/check_route_table.py            # 41 条路由冻结（取自 Flask url_map，不是手抄）+ 32 个 handler 名字还在 web_api 上解析得到
python tools/ast_fingerprint.py --check      # 62 个顶层函数；**每个函数算两把哈希**（见下）
#   `main` 按「文件::函数」冻结（和 launcher/word_family 重名，早先被跳过 → 400 行在盲区）；
#   P4 后锚点键跟着函数搬到 `web_service/server_main.py::main`（`RELOCATED` 连键带哈希继承，不重算）
#   ⚠️ 两把哈希不能合并成一把：`sha256` 是整节点 dump（**含 `decorator_list`**），
#      `body_sha256` 深拷贝后清空装饰器再 dump。判据落在 **body** 上，因为
#      `@app.route` → `@bp.route` 会让整节点哈希全变（P3 拆蓝图时 32 个函数一起变），
#      而函数逻辑一个字符都没动。装饰器变化降级为 `info`，那是路由契约该管的事。
#   搬家会打印 `info <函数> 已迁至 web_service/routes/xxx.py（逻辑未变）` ——
#   那是**通过**，不是放行：body 哈希一模一样，只是位置变了（`--allow-changed` 是另一件事）
#   `--freeze` 会**继承**旧基线里已搬走的锚点（不重算），否则覆盖数会从 62 掉到 51
#   有意改逻辑才 `--freeze --accept 名字:理由`，理由会写进 JSON 留痕

# 启动期状态收口守卫（P1）：6 个全局只剩一份 + 旧写法必须真穿透
python tests/check_state_ownership.py --selftest   # 静态判据，不需要 flask；自证 27/27
python tests/check_state_ownership.py --boot       # 要 flask；额外**真跑两遍 main()**（现在住在 server_main.py）
#   SO-03 拦的是最隐蔽的一种：只做读代理时 `web_api.DB_PATH = x` 会变成**没人读的模块属性**，
#   16 个旧测试照旧"通过"、实际跑的是生产库。兼容层 `_StateCompatModule` 就是为这个存在，
#   **别删**（除非先改掉那 47 处赋值）。
#   SO-09 / SO-10 拦的是 P3 才发现的一种：**函数级 `global X` 会直接写模块 `__dict__`，
#   绕过模块类的 `__setattr__`** —— 于是 `global WARM_TRANSLATE; WARM_TRANSLATE = v`
#   写进一个没人读的本地副本，`--warm-translate off` 静默失效，而冒烟看不见（默认就是 on）。
#   `--boot` 因此跑两趟（第二趟带 `--warm-translate off` 且不打桩），断言值真的落到宿主模块。

# 没有 4.03 GB 的 data/ 也能把接口真跑一遍（夹具库：10 库 / 108 行，来自 schema 契约）
python tests/make_fixture_db.py --out .tmp_fixture/data
python tests/run_fixture_smoke.py --data .tmp_fixture/data           # 28 条用例 / 49 项非空覆盖
python tests/run_fixture_smoke.py --data .tmp_fixture/data --freeze  # 行为**有意**变了才重冻
#   ⚠️ 冒烟要 flask + networkx + **numpy**（`spring_layout` 依赖它，只装 networkx 会 500）
#   ⚠️ `/api/layout` 只比结构不比坐标：`spring_layout(seed=42)` 跨进程不可复现
#   ⚠️ 夹具是几百行，证"结构没变"不证"数字对"；数字要真库

# 前端三段式（2026-11-25 补）：与后端 manifest/codegraph/check 完全同构，覆盖后端 import 边够不到的三类依赖
python tools/build_frontend_codegraph.py --check   # 前端码图零差异；30 文件 / 24 工厂 / 42 全局符号 / 58 依赖点
python tests/check_frontend_architecture.py        # 按 frontend_manifest 复算 ARCH-F-001~005；fetch 直连 warn 9 处是有意留的
#   三类正交依赖（前端模块之间后端 import 边这套抽象覆盖不到）：
#     A) ctx 键      模块工厂间经 ctx 读别人导出的键（复用 tests/measure_ctx_surface.py，单一实现）
#     B) 文件级全局符号  constants/utils/api/radial 用顶层 var 暴露，被模块裸调用
#        —— 提供方只认 kinds∈{constants,globals,facade}；factory 的顶层 var 是私有实现，
#           app.js 的 `var computed = Vue.computed` 若算全局会误判 12 个文件（已排除）
#     C) HTTP fetch  /api 直连点（唯一出口在 api.js，现状 9 文件直连 = DEBT-001）
#   ARCH-F-005（fresh）靠真实重算，自证里诚实标注「由 zero_diff 主流程覆盖」，不造假绿
#   挂进后端：manifest.json 的 ARCH-014（delegated_guard → check_frontend_architecture.py）
```

**为什么这些必须存在**：`docs/REFACTOR-WEBAPI-PLAN.md` 要拆 `web_api.py`（收口前 3302 行 → P1 后 3359 行 →
P2 后 2516 行 + `query_graph.py` 890 行 → P3a 后 2277 行 → P3b 后 970 行 +
`routes/` 6 个文件 1533 行 → **P4 后 584 行 + `server_main.py` 495 行**；
6 个可变全局经 AST 实测是 80 处参照）。
路由契约只能证"路由还在"，AST 指纹只能证"函数体没动"。
只有夹具冒烟能回答"把 `DB_PATH` 收进 `app_state` 之后，`/api/word/bank` 的响应是不是还一样"。

P2 之后多一条规矩：**守卫/假绿脚本里凡是按源码文本断言的，靶文件必须跟着函数走**。
`query_word_metadata` 搬到哪，`check_origin_line` §6.6、`check_degree_scale` §6、
`check_etymology_split` §5、`_falsify_v1134/1135/1162/1163/1171/1173/1190` 就打哪；
留在 `web_api.py` 上查，结果只有两种：崩（`index()` 找不到）或者绿（断言恒真）——
后者是假绿，比崩危险得多。

P3 把 32 个 handler 搬出 `web_api.py` 之后，这条规矩扩成两种**定位方式**（按名字找不到才算错）：

| 场景 | 用法 | 例子 |
|---|---|---|
| 断一个**函数**的行为 | 按函数名找宿主，找不到 / 多处定义都判红 | `check_datacheck.find_handler('api_data_status')` |
| 断一条**路由**的行为 | 按路径字面量找注册它的函数，再在函数体里数调用点 | `check_prefix_search.route_handlers('/api/search')` |
| 断"后端某处有这个" | 整体扫 `web_api.py` + `routes/*.py` | `check_defense.backend_src()`、`check_watermark.backend_src()` |
| 断启动 / CLI 装配 | 靶文件跟着 `main()` 走到 `server_main.py` | `check_warmup` §8、`check_db_switch` §8/§9、`check_ai_context`、`check_startup_guards` §3.3 |

⚠️ 第三种只在"**存在性**"断言上成立。想断"这个 handler 走了唯一出口"，用前两种 ——
按文件整体扫会假绿（别的接口也调同一个函数，于是 handler 里那行删了都不报）。

---

## 6. 已知坑（踩过的，别再踩）

| 坑 | 说明 |
|---|---|
| `vocabWords` 是**对象不是数组** | 以单词为键（`ref({})`）。`/api/vocab/sync` 的 `words` 必须传对象，传数组会 500（后端走 `words.items()`）。 |
| `--user-db` 只在 `__main__` 解析 | 用 `import web_api` 做测试时不会生效，必须显式 `vocab_sync.set_db_path(tmp)`。 |
| 写文档时**别写大写的 `PBKDF2` / `HMAC-SHA256`** | 字面量会被管道改写成乱码（如 `PBKDF2`），且工具回显同样被改写，容易误判文件损坏。用小写 `hashlib.pbkdf2_hmac`。代码里一直是好的。 |
| 新函数写了没进模块的 `return {}` | 等于死代码，模板拿不到。V11.8 就踩过（`getForgettingCurve` / `getWordProgressList`）。 |
| 引用了没定义的函数 | CodeBuddy 中断留下的半成品曾导致 `toggleVocabBook is not defined`，setup 阶段 ReferenceError，**整站白屏**。新增引用务必确认函数体存在。 |
| 探针猜错接口名会造假阴性 | 验证脚本若用错方法名（如把 `submitAnswer` 写成 `answerQuiz`），会得到"未生成题目"之类的**假失败**，反过来也会漏掉真问题。写完先核一遍真实导出名。 |
| `.gitignore` 曾被存成 UTF-16 | git 会把 UTF-16 的 .gitignore 当二进制，规则**静默失效**。已修为 UTF-8（2026-10-16）。改这个文件后务必用 `git status` 确认规则真的生效。 |
| **模块级 `__getattr__` 管读不管写** | P1 把 6 个全局搬进 `app_state` 后，`web_api.DB_PATH = x` 若只靠 PEP 562 的 `__getattr__`，会变成一个**没人读的模块属性**：测试照旧通过、实际跑生产库。必须同时换掉模块类（`sys.modules[__name__].__class__ = ...`）才有 `__setattr__`。判据：写进去再读回来，比**身份**不比等值（`is` 而非 `==`）—— 值相等可能只是"恰好都是 None"。 |
| **`spring_layout(seed=42)` 跨进程不可复现** | 注释写着"保证结果可复现"，实测同一份输入在两个进程里坐标差 10~20 px（节点迭代顺序依赖 str 哈希种子，`PYTHONHASHSEED` 每个进程不同；同进程内两次一致）。所以 `/api/layout` 的冒烟用例只比结构不比坐标。 |
| **哈希口径要先归一换行符** | 仓库 `core.autocrlf=true`：同一份文件在工作区是 CRLF、HEAD 里是 LF。按字节算 sha 会让"换行符状态"冒充"文件变了"（夹具的契约指纹就这样假红过一次）。凡是要跨机器/跨 checkout 比对的哈希，先 `
 → 
` 再算。 |
| **输出被重定向时 `print` 中文/emoji 会崩** | 本机 stdout 编码是 cp1252，只有"真实控制台"才走 UTF-8。写日志文件 / 后台任务 / 管道时 `print("中文")` 直接抛 `UnicodeEncodeError`。**在 `except` 分支里 print 更致命** —— 处理器自己抛出后就没有任何降级路径（V11.16 的 P1 就是这样把整个服务弄死的）。入口模块用 `console_io.make_console_safe()`，异常分支用 `console_io.safe_print()`。`logging` 不受影响（它会自己吞掉编码异常）。 |
| 服务端口上常有**旧进程** | 2026-10-16 在 5000 端口先后发现过 V11.13、V11.15 的僵尸进程（python 进程启动时不重启就不读新代码）。起服务前用**功能探针**验：`/api/word-family/status` 里有没有 `"ranking":"corpus-freq"`。**别只信 `/api/stats` 的 version** —— 它随后端递增，纯前端版本不会动它，看起来"落后"可能是正常的。 |
| **从 `.py` 源码文本里正则抠 SQL 会抠错** | `tools/extract_schema.py` 第一版就是 `re.finditer` 扫源码：①DDL 里的 `-- 中文注释` 在换行被压平后**吞掉本行后面所有列**（`collocations` 8 列变 1 列 + 6 个叫 `--` 的幽灵列）；②隐式字符串拼接（`'CREATE TABLE x ('` 换行 `'a TEXT'`）会把 Python 的 `'` 漏进列名（`word_zipf` 首列变成 `'`）。两种都**静默**，而守卫"重抽再比"用的同一个解析器 → 同错两次 = 绿。正解：DDL 从 **AST 的字符串常量**取（拼接已合并、引号不漏），注释在**压平之前**剥掉，再让 **sqlite3 自己**建表来核对（SC-05）。 |
| `spring_layout(seed=42)` **跨进程不可复现** | 代码注释写着"随机种子，保证结果可复现"，实测同一份输入两个进程的坐标差 10~20 px（同进程内两次一致）。节点迭代顺序依赖 str 哈希种子，`PYTHONHASHSEED` 每进程不同。所以 `/api/layout` 的行为只能用**结构**当判据（节点数/字段在不在），不能拿坐标做基线。 |
| 只装 `networkx` 时 `/api/layout` **照样 500** | `spring_layout` 内部要 numpy，报错是 `Layout calculation failed: No module named 'numpy'`。`requirements.txt` 原先写"缺了只影响这一个接口"，掩盖了"装了 networkx 也坏"。2026-11-25 把 `numpy` 补进依赖（夹具冒烟的 layout 用例抓到的）。 |
| **测试全绿 ≠ 结果能用** | V11.17 的词族功能：11 节无头回归全绿、28 项测试全过，但返回的 `port` 词族前几名是 `aport / porta / porty`（冷僻词），真正该学的 `transport` 掉到第 122 名。**机验只能验"跑不跑得通"，验不了"结果好不好用"** —— 交付前一定要自己先看一眼真实输出，别只看退出码。 |
| **列表类接口要盯排序** | 排序是"可用"与"不可用"的分水岭。同分时若拿词长当次序，冷僻短词必定挤掉常用长词。要给排序一个**真实的质量信号**（本项目用 Brown 语料词频），并且**先过滤再截断** —— 反过来会让被过滤掉的条目白占名额（V11.18 前 `limit=20` 只返回 17 条）。 |
| **失败绝不能伪装成成功** | V11.19：`/api/translate` 在 AI 失败时退回迷你词典，词典没命中就 `dict.get(text, text)` —— **把英文原文当译文返回**，HTTP 还是 `200`、`source` 还标成 `local_dictionary`。前端照单渲染，用户看到"英文出现在中文栏"，报的现象是"英文翻译不出中文"。**兜底只在"真的降级出可用结果"时才算合规；降级不出结果就要报错，而不是把输入吐回去。** 现在失败返回 `503 + success:false`。 |
| **接口的 timeout 要跟着"最慢的合法路径"走** | 本机 Ollama 空闲 5 分钟就卸载模型，冷启动重新加载要 **45~55s**，而 `requests.post(timeout=60)` 只留了 5s 余量 —— 空闲后第一次翻译几乎必然超时。凡是会触发"冷启动/首次构建"的调用，超时值要按**含冷启动的实测耗时**算，并配 `keep_alive` 让模型别被换出（V11.19 起默认 180s + `'30m'`，可用 `ETYMOLOGY_TRANSLATE_TIMEOUT` 覆盖）。 |
| **CDN 依赖曾经是个隐患（V11.80 已修，但机制值得记住）** | `index.html` 原来从 `unpkg.com` 引 Vue 和 Cytoscape：**断网 / CDN 被墙时整站白屏**，而所有无头测试都发现不了 —— 它们用 `vm` 直接 require `js/*.js`，**从不执行那两个 `<script>`**，cytoscape 还是桩。所以「35 节全绿」与「页面能不能起来」是**两件不相干的事**。现在两个库在 `frontend/vue_latest/vendor/`（版本与 sha256 见 `MANIFEST.json`），`tests/check_offline_assets.py` §1 钉住 0 外链。排查「页面全白」的顺序：读 dump 出来的 DOM 里有没有 `data-v-app`（没有 = Vue 没挂载）→ 看 `/vendor/*.js` 是不是 200 → 再看模板表达式。 |
| **「断网测试」有个坑：`--host-resolver-rules="MAP * ~NOTFOUND"` 会把 127.0.0.1 也拦掉** | V11.80 验离线渲染时，第一条命令 dump 出来的是 Chromium 的**网络错误页**（`<title>127.0.0.1</title>`），看起来像"页面挂了"，其实你验的是"错误页能不能显示"。必须写 `MAP * ~NOTFOUND, EXCLUDE 127.0.0.1`。判据也别用截图：比较**同一命令下**的 `data-v-app` 出现次数与 dump 体积（V11.80 实测：CDN 版 0 次 / 321,289 B，本地版 1 次 / 9,662 B —— 体积差 33 倍，因为渲染后只剩 v-if 为真的分支）。 |
| **扫静态资源引用前先剥 HTML 注释，正则还要排除 Vue 绑定** | V11.80 的 `check_offline_assets.py` 两处差点假绿/假红：① `index.html` 里那段"以前用 unpkg"的**注释**本身含 `https://unpkg.com` —— 不剥注释就直接红（这仓库第四次栽在"守卫读到自己注释"上）；② 模板里有一个 `:src="tab.iconImg"`，正则不加 `(?<![:.\-\w])` 就会把 `tab.iconImg` 当成"要检查的资源"，报"文件不存在"。**判据：静态扫描先剥注释；属性正则必须排除 `:`/`-` 前缀（绑定与 `data-*`）。** |
| **别给不存在的情况写防御代码** | V11.20：我给 `exportGuard` 加了一层 `typeof ctx.cy.nodes !== 'function'`，注释断言"onMounted 前 `ctx.cy` 是 Vue ref 对象"。**假绿检验时撤掉它测试仍全过** —— 查代码才发现 `app.js:177` 写的是 `var cy = null;`，那层判断是**死代码**，注释里的理由是想当然的。**写防御前先读一眼被防御的东西到底是什么**；假绿检验不只验证测试有效，也会照出多余的代码。 |
| **照抄旧实现前先确认它引用的字段真的存在** | V11.21：T4 ⑤ 要补「AI 学习建议 / 错词分析 / 记忆提示」，旧版三处都写 `w.difficulty === 'hard'` 来挑难词 —— 而 **V11 的数据结构里根本没有 `difficulty`**（`grep -rn difficulty frontend/vue_latest/ web_service/vocab_sync.py` → 0 命中）。照抄的结果是**永远显示「0 个难词 / 0% 难词占比」**，不报错、不白屏，只是安静地拿错误数据去问 AI。**迁移旧功能时，先把旧代码引用的每个字段在现结构里 grep 一遍**；对不上的必须换成等价来源（本项目改用 `getStudyReport()` 的 ef/答错次数 + `quizResults`）。 |
| **同一个量只许有一处算法** | V11.22：「今日新词」同时被三处用到 —— 顶部统计条、今日新词列表、每日计划页。旧实现**各算一份**：列表按配额截断但**不扣今天已学**（于是界面上写「每天 N 个」、实际是「每批 N 个」，学满一批立刻又冒一批），顶部统计的配额取的是**全局档位**而不是当前词表的 `wordsPerDay`，顶部词数还**不分词表**（选表后顶部写 30、点进去只有 5 个）。三处都不报错、不白屏，只是数字互相打架。**发现"同一件事显示两个数"时，先找是不是有两份算法；正确做法是留一个函数（`getTodayNewWords` / `countNewLearnedToday`），其余全部复用它。** |
| **目标 = 已完成 + 待完成，这个式子要拿测试钉住** | V11.22：计划页的「今日新词目标」若写成 `min(配额, 未开始) + 已学`，就与 `已完成 + 待完成` 对不上。更阴的是**漏掉 `+ 已学` 也能通过绝大多数用例**——因为后面那句「目标不得小于已完成」把它兜住了。唯一能区分的形状是**「未开始的新词数正好等于今天已学数」**。**凡是"进度"类的量，都写一条 `已完成 + 待完成 == 目标` 的断言，并专门造一个让错误写法暴露的边界。**（这一条是第 6 次假绿检验才补出来的。） |
| **包装函数挡不住 `v-model`** | V11.23：给 `setActiveDeck()` 包一层做「切表同步」，结果模板里的 `<select v-model="activeDeckId">` **直接改 ref、根本不经过它** —— 下拉框切表 → 点保存 → 词表被写成每天 30 个、目标日变成一个已过去的日期（静默数据破坏，界面还报"✅ 已保存"）。**要「某个状态一变就做某事」，挂在状态本身（`watch(ref, …)`）才是唯一入口；包一层函数只能盖住调它的那些路径。** 包装层与 watcher 同时存在还有"两套机制"的隐患，所以本版把包装层删了。 |
| **测试替身返回 `noop` = 给这类代码判了盲** | V11.23：无头 harness 的 Vue 桩里写着 `watch: () => noop`，于是**所有靠 watch 驱动的逻辑在无头环境里完全没被执行过，而测试一直是绿的**（V11.22 的切表同步就是这么漏掉的，V11.11 的云同步自动上传也同样躺了很久）。**写测试替身时，绝不能给真实 API 一个静默 noop** —— 要么实现它（哪怕只做一层近似），要么让它显式抛错。判断方法很省事：把被测代码改成明显错的，测试还在绿，就说明替身有问题，不是代码没问题。 |
| **一个概念不许有两套存储** | V11.24：详情页「⭐ 收藏」写 `vue_demo_vocab`，而标签页「我的收藏」的**内容**读的是单词本 `vue_vocab_words`；真正正确的 `toggleVocabBook()` 写得完整却**没有任何按钮调它**。症状极具欺骗性 —— **点收藏角标会变（角标也读旧列表），但单词本一个词都不多，不报错不白屏，机验也抓不到**。做法：先 grep「同一个语义有几个函数/几个 localStorage 键」，多于一个就合并；删旧实现时要连 setup return / ctx 里的导出一起删（留着会 `is not defined` → **整站白屏**）。 |
| **迁移用户数据：宁可不动，也不要猜** | V11.24 `migrateLegacyFavorites()` 的三条边界：① 形态不认识（不是 JSON / 不是数组）→ 返回 0 且**保留原键**，一个字都不动；② 是数组就迁，原键**改名留备份而非销毁**；③ 迁移**必须走既有的 `addToVocabBook()`**（自带「已存在返 false」），**不许直接赋值** —— 直接赋值会抹掉用户填的释义 / 音标 / 复习进度 / 词表归属。 |
| **列表类 UI 的「角标 / 计数」必须与列表内容同源** | V11.24 的角标数的是旧列表、内容显示的是单词本，于是「角标变了内容没变」。凡是界面上同时出现「N 个」和一份列表，就要问一句：这两个数是从同一个地方来的吗？ |
| **导出的文件名要洗过再用** | V11.20：导出文件名带用户输入（当前搜索词）。`\ / : * ? " < > \|` 与空白在 Windows 上是非法/易错字符，必须替换并截断长度，否则用户拿到的是一个存不下去的文件名。V11.25 起这条规则只有**一份实现**（`utils.js` 的 `sanitizeFileName`），图谱导出与词表导出共用 —— 别在新模块里再抄一遍正则，迟早有一处漏掉某个字符。 |
| **转义必须两边配对** | V11.25：导出的「含分隔符/引号/换行的字段加引号」与导入的「引号内分隔符不算分隔符、两个引号还原成一个」是**同一个约定的两半**。只写一半，出的是不报错不白屏的那类错：CSV 漏给含**全角逗号**的释义加引号 → `n. 港口，港口城市` 被劈成 `n. 港口 港口城市`（词没串、标点串了）；TSV 漏给含 `"` 的字段加引号 → `"引号开头" 测试` 被 Anki 当成被引起来的字段 → `引号开头 测试`（引号被吃掉）。**测试要写成「导出→再导回→逐字一致」的往返不变量**，它天然覆盖两侧；只分别测「导出对不对」「导入对不对」必然漏掉不对称。（`csvField` / `tsvField` / `splitRow` 三处是同一个约定的三种落点，改一处必须看另两处。） |
| **做兼容时，先把旧的怪写法列全** | V11.25：我把「逐行嗅探分隔符」改成「整文件一个分隔符」，理由是 Anki 文件头会声明分隔符更"干净"。结果第一版测试立刻红：用户手写的词表常常混着来（`biology 生物学` 与 `sad,伤心的` 同文件），统一分隔符会把第二行读成整个词、释义直接丢。**兼容层的难点不在新格式，在于旧输入里那些看着不规范、其实是真实使用习惯的写法** —— 动手前先 grep/回顾一遍原实现的分支，逐条列出「哪些怪写法必须继续成立」。 |
| **凡把外部数据整块塞进状态，先验形态** | V11.26：`vue_vocab_words` 里躺一个 `[]`（"空单词本"最容易被写成的东西），旧代码 `vocabWords.value = JSON.parse(...)` 直接塞 —— 于是所有 `Object.keys()` 拿到空列表（复习/曲线/报告全空），而加词落在**数组的非索引属性**上、`JSON.stringify` 带不上 → **「加词成功、刷新就没了」**，`addToVocabBook` 还返回 `true`。`vue_demo_history` 那处更狠：裸 `JSON.parse` 没有 try/catch，**存坏一次 = setup 抛错 = 整站白屏**。「外部」包括 localStorage **和**后端响应（`syncPull` 的 `words: []` 同样会把本地好数据覆盖掉）。入口按**有几个门**数（目前三个：`loadVocab` / `syncPull` / `searchHistory`），新增门时同步加验。 |
| **坏数据不许静默，好数据不许连坐** | V11.26 的两条反向约束，**缺一条就会写出错误的修法**：① 形态不对 → 不塞进状态 + 原文备份到 `<key>__bak` + `console.warn` + **界面横幅**（`storageNotice`，不自动消失）—— 悄悄把用户的单词本换成空的，比报个错恶劣得多；② 合法值必须原样保住，只有脏值才落回 `VOCAB_SETTINGS_DEFAULTS` —— 「读不出来就全清空」和「静默污染」同样是丢数据。第 18.5 / 18.8 就是钉②：合法 `stage` 要留下、`wordsPerDay: 'abc'` 才回落 30。 |
| **归一化「真值」字段别用 `!!`** | V11.26：`mastered` 我第一版写 `!!w.mastered`，字符串 `'false'` / `'0'` 都是**真值** → 把「没掌握」算成「已掌握」，而掌握率直接喂给报告页的统计。改成显式 `=== true \|\| === 1 \|\| === 'true'`。同类：JSON 里 `"false"` 很常见（跨语言序列化、手改数据都会产生）。 |
| **工作副本的换行不统一，按行匹配前先归一** | 仓库 `core.autocrlf=true`，但工作副本里 `app.js` 是 **CRLF**、其余 JS 是 **LF**（被不同工具写过、又没重新 checkout 过）。写脚本按行匹配源码时，不归一 `\r\n` 就会得到「片段找不到」这种**假信息** —— V11.26 的假绿检验脚本第一版就踩了：B 项被误报成「脚本已过时」，实际只是 `\r\n` 没对上。用 Edit 工具改文件不受影响。 |
| **写进代码/文档的统计必须能重跑** | V11.27：`cloze-module.js` 第一版注释写着「直接筛覆盖 44.7% / 切句后 59.2%」，但**没有任何脚本能复现这两个数**（V11.26 已因同类问题订正过「唯一版本号 82 / 62」与「主库 139 万词」）。本版把口径写死并配了 `tests/measure_cloze_coverage.js`（固定窗口各 1516 词，真库 + 真模块），实测是 **65.2% → 69.8%**（常用词）/ **24.4% → 28.3%**（全库窗口），与旧数字不一致，已按实测改正。**凡"实测过""量过"的数字，先有脚本再写数字；写不了脚本就别写数字。** |
| **匹配工具自己的特性会伪造结论（第二个实例）** | V11.27：统计文档里的版本号，写 `grep -E '^### .*V11\.[0-9]+'` 得到 **0** —— 可那行明明匹配。根因：章节标题开头的 emoji 是**星光平面字符**（码点 > U+FFFF、UTF-8 四字节），它落在 `.*` 区间、而模式后面还有字面量时，本机 grep 会**漏匹配**。复现：`printf '%s\n' '### 🛡️ V11.26 x' \| grep -cE '^### .*V11\.[0-9]+'` → `0`；换成 `### ✅ …`（BMP 字符）或纯 ASCII → `1`。**做法：一行里既有星平面字符、又要匹配它后面的字面量时，拆成两段式（先 `grep '^### '` 取出该行，再管道给第二个 grep）；且"数字要能用一条命令复现"这条规则本身要连同命令一起写进文档。** 与上一条同类：**匹配工具本身会给你假信息。** |
| **「先改坏再还原」的脚本被中断，会把仓库停在改坏状态 —— 而且后续测试照样全绿** | V11.27：`tests/_falsify_v112*.py` 逐个把源码改坏再还原。一次运行被超时 **SIGTERM** 杀掉，`try/finally` **不执行**（拦截不住信号），于是 `anki-module.js` 少了两行守卫（`if (isCloze) rows = [];` 与 `if (!rows.length) return '';`）。**要命的是：此后无头回归 19 节依然是绿的** —— 因为「拒绝挖空卡」还有第三处实现（`clozeRejectReason` 读 `meta.isCloze`）兜着，删掉的那两道没被任何断言单独钉住。最终是假绿检验自己报「找不到要改坏的片段」才暴露出来。**做法（已落进驱动器 `run_checks`）：① 动任何文件前先**完整预检**所有片段，缺一条就整体不跑；② 装 `SIGTERM`/`SIGINT`/`SIGBREAK` 处理器，收到信号先还原再退出；③ 事后核验 `git status` 有没有残留「假绿检验」标记（`grep -rn '假绿检验' frontend/vue_latest/js/` 必须为空）。** 更一般地：**任何会临时改写工作副本的脚本，都要同时防住「异常」和「被杀」两条退出路径。** |
| **「测试全绿」可能绿得没有意义 —— 只证明「该红的会红」还不够，还要证明「不该红的不会红」** | V11.28：词族那 **49 项回归一直全绿**，可**没有一项检查过「词根本身对不对」** —— 实测 40 个词里 **11 个（28%）** 的词族是错的（`happiness` 给出 `business / darkness / weakness`）。测试没抓到，不是因为断言写错了，而是因为**根本没往那个方向看**。补测试时顺手加了**反向约束**（`sum`/`por`/`com`/`con`/`red` 这些前缀词干**恰恰是真词根**，不许进词缀表），并把它做成假绿检验项 D：把真词根误当词缀 → 那条断言必须变红。**做法：新增一条过滤/判定规则时，同时写两类断言 —— ①该被排除的确实被排除；②不该被排除的确实留下了。** |
| **项目里已有的清单/规则表 ≠ 能直接拿来用的清单** | V11.28：`rules/morpheme_variant_rules.json`（15 前缀组 + 10 后缀组）就在仓库里，第一反应是直接当停用表用。**一量才知道不行** —— 它列的是**前缀**变体，而 `sum`(91) / `por`(103) / `com`(68) / `con`(86) 这些前缀词干**恰恰是合法的具体词根**（assume / pore / come / cone 各一族），一刀切会**毁掉真词族**。**做法：任何"现成的清单/词表/规则表"在进代码前，先量一遍它在真实数据上的表现**（规模、命中什么、误伤什么），再决定怎么用、用哪几条。 |
| **同一份清单写两处，谁也不校验谁** | V11.29：`index.html` 里 17 个 `<script>` 的顺序是一份，无头回归 `FILES` 数组里手抄了同样 17 个——两处**没有任何断言比较**（那个文件的注释还写着"按 index.html 顺序"）。后果：顺序错在浏览器里是 **ReferenceError 白屏**，而回归**照自己那份手抄顺序跑、照样全绿**（它压根没看 index.html）。**做法：清单类的东西一律只留一份来源，测试去解析来源本身**（现改为从 `index.html` 解析，并查「`js/` 下有文件没被加载」的孤儿）。这是本项目铁律「同一件事只许一份实现」在**测试与配置**上的版本 —— 不只是别写两份算法，**别写两份清单**。 |
| **断言写对了 ≠ 断言盖住了那条路径** | V11.29：无头那 124 项「关键接口」清单看着挺全，但它只钉**模板引用到的名字**（目的是防白屏），**完全不覆盖模块↔模块的调用**。实测：把 `switchTab`（`ai-module.js` 提供、`family-module.js` 以 `if (ctx.switchTab)` 守卫调用）改名 → **整轮回归 exit 0、352 名、124 项全绿**，一点不报错（点词族里的词只是不切标签页）。四个漏网名字：`switchTab` / `getDailyQuota` / `saveVocab` / `currentScopeName`。**做法：清单要按「谁依赖谁」生成（`tests/check_ctx_contract.py` 钉住 46 个模块↔模块依赖点 / 160 个 hub 依赖点），而不是靠人回忆哪些名字重要；`if (ctx.x)` 这种守卫写法会把"改名"变成静默失效，尤其危险。** |
| **同名局部变量会让静态分析说谎** | V11.29：`ai-module.js` 的 `playAISound` 里写着 `var ctx = initAudioContext()` —— 与工厂参数 `ctx`（共享上下文）**同名**。同文件 L185 的注释还写着「V11.7 参数改名 `audioCtx`，避免遮蔽工厂参数 `ctx`」，**当年只修了一半**，漏了这个局部变量。后果：`ctx.currentTime` / `ctx.createGain` / `ctx.destination` 这 6 个 AudioContext 的 API 被静态分析当成「读了 ctx 的 6 个不存在的名字」，我写度量脚本时先被它骗了一轮。**做法：测量脚本一旦报出"悬空读"（读了没人提供），先怀疑同名局部变量**，并把它做成常驻断言（本版起 `check_ctx_contract.py` 要求悬空读为空）。 |
| **字符串上「像」不算证据 —— 要数据自己承认** | V11.30：补词族缺口（`export` / `support` 找不到 `port` 族）时，第一版把词的前缀当**纯字符串**剥掉，只要「剩下的东西是库里一个已有的词干」就认。一量就废：**43,619 对 / 36,689 词（9.20%）**被牵走，凭空多出词根 `mun`（+768，如 `autoimmune` / `anticommunism`）、把 `counter*` 全吸走的 `unter`（+754）、`tomy`（+321）。加了三层护栏（只处理无族词 + 全字母 + 词根规模 ≥20）后仍然是 `adespota → spot`、`africa → ric`、`acadia → cad`。**根因：我在拿「字符串上像」当证据，而 `relations` 表里根本没有剥离出的那个父节点。** 改成硬判据后才干净 —— ① 剥的前缀必须是**数据承认的构词前缀**（17 条定表）；② **对齐**：词根必须**恰好**从被剥前缀的下一个字符开始（`word.startswith(p) and word[len(p):].startswith(stem)`）；③ **词根自身不许是前缀形式**（否则 `expert` 会被挂到 `per`）。**「像」是人的直觉；证据要让数据来投。** |
| **一个游离的 `\r` 能让 git 放弃整文件的换行归一（diff 从 61 行变 2800 行）** | V11.30：写脚本往 CRLF 文件里插行时，有几行成了 `\r\r\n`（游离 CR + CRLF）。症状不是"多几个字符"，而是 **`git diff` 把整份 1,427 行的文件报成全改**（`1406 增 / 1357 删`），真正的改动只有 `61 / 12`。根因：本仓库 `core.autocrlf=true`，git 在转换前先 `gather_stats()` —— **文件里只要存在不成对的 CR，它就对整个文件放弃 CRLF→LF 归一**，于是工作副本里每一个 CR 都成了"内容差异"。**已用对照实验坐实**：在干净的工作副本里只注入 **1 个游离 CR**，`git diff --numstat` 立刻从 `61 / 12` 变成 `2871 / 1347`，还原后回到 `61 / 12`。**排查法：`git diff --numstat` 与 `git diff --ignore-cr-at-eol --numstat` 一比，数字差一大截就是行尾问题；再用 `b.count(b'\r') - b.count(b'\r\n')` 定位游离 CR。做法：脚本插行后按字节断言 `loneCR == 0`；别把"diff 很大"当成"改了很多"。**
| **测试脚本的时间口径必须与被测代码一致（`toISOString()` 是 UTC，不是本地）** | V11.30：无头回归用 `new Date().toISOString().slice(0,10)` 造日期，而前端 `utils.js` 的 `getTodayStr()` 用的是**本地日期**。在 UTC+8 这两个值在 **00:00–08:00 之间差一天** —— 于是每天有 8 小时，注入的数据在应用眼里**全是「昨天」**，第 15 节（每日计划）**整段误红**（2026-10-17 00:02 实测：14 条断言 FAIL，白天跑却永远绿）。⚠️ **这不是产品 bug**（应用口径一致且正确），是**验证层自己的缺陷** —— 而它最阴的地方是**只在半夜现形**。做法：验证脚本里凡「今天」一律走同口径的本地助手（现为 `isoLocal()`），别用 `toISOString()`；**凌晨跑回归看到一片红，先怀疑时区，别先怀疑代码。** |
| **同一份文件，两个工具数出两个行数（第三个实例）** | V11.30：`docs/HANDOFF.md` 一个口径数成 1427 行、另一个数成 1355 —— 差的不是凭空多出来的行，是这文件**以 CRLF 为主、却混了 72 行裸 LF**（被不同工具写过）。用 `split('\r\n')` 读它只得到 **1356 段**（而非 1428 段），那 72 行**被静默并进相邻段** —— 于是锚点 `## 6. 任务卡模板` 找不到，脚本报出来的却是「锚点不存在」这种**假信息**。**做法：行尾可能混的 md 一律 `split('\n')`（保留行内 `\r`），插入行按原样补回 `\r`；改完用 `wc -l` + `git diff --stat` 双向核。** 与 V11.27「匹配工具伪造结论」、V11.29「清单写两份」同源：**计数 / 匹配工具本身会给你假信息。**（注：V11.30 收尾订正数字时已把这几份 md 统一成**纯 LF**，所以现在 `count('\r\n')` 是 0 —— 这条坑的价值在于「**行尾可能混用的文件**该怎么处理」，别因为它现在不混了就删掉。） |
| **CSS 的直觉在 cytoscape 上不成立，而且错得不响（非法选择器被静默降级）** | 图谱（`graph-module.js`）里写了 `'tooltip'` 样式属性与 `node:hover` / `edge:hover` 选择器。两者都**不是 cytoscape 的概念** —— `tooltip` 在整个 cytoscape **3.28.1 bundle 里出现 0 次**，支持的伪类表（`:selected/:locked/:visible/:grabbed/:active/:parent/:loop` …）里**也没有 `hover`**。后果：**每次建图往控制台打 5 条**告警（`tooltip` ×2、`cursor: pointer` ×1、`node:hover` / `edge:hover` 各 1），而交接板此前只记了「两条」。⚠️ **真正危险的不是告警，是静默降级**：cytoscape 遇到非法选择器**不忽略**，而是**把它砍成只剩类型部分** —— `edge:hover` 等同 `edge`、**命中所有边**，于是排在 `edge{1.2,0.35}` / `edge.highlighted` / `edge.dimmed-edge` **之后**的 `edge:hover{width:3,opacity:1}` 把它们**全覆盖**。浏览器实测（`numericStyle`）：无边 class / `.highlighted` / `.dimmed-edge` **三态全是 width 3、opacity 1**；删掉那两块才是 `1.2/0.35`、`2.5/1`、`1.2/0.1` —— **「边默认淡化」与「点节点 → 其他边淡化」两个设计从 V11.7 起从未生效**，导出 PNG 同样受影响。**判据（不用浏览器）**：`cy.$('#a').is('node:hover') === true` —— `is()` 与样式引擎调用的是**同一个** `selector.matches()`。**做法**：hover 一律用事件切 class（`cy.on('mouseover'/'mouseout', …)` + `node.hovering` / `edge.hovering`），`cursor` 走容器 CSS（cytoscape 无此样式属性），tooltip 自己用 HTML div + `renderedPosition()`；**并注意无头回归用的是 cytoscape 桩、根本不解析样式表，19 节全绿也照不出来。**
| **在 `bash -c "python -c \"…\""` 里写中文，正文中的反引号会被 shell 当命令替换** | 2026-10-17 收尾时用 `python -c "…"` 往工作日志追加一条中文记录，段落里带 `` `36efd1d` ``、`` `tooltip` `` 这类反引号 → **shell 先做命令替换**（回显满屏 `36efd1d: command not found`），**正文被静默掏空**：成句的中文变成空格、文件**反而变短**，而**退出码仍然是 0**、python 还照常打印 `ok`。同类还会发生在 `$`（变量展开）与 `!`（历史展开）上 —— 它们都发生在 shell 层，**python 根本看不到**。**做法：含反引号或 `$` 的中文文本一律用 Write 工具落脚本、或直接落目标文件，别塞进 `bash -c` 的双引号里**；必须走 shell 时用 `<<'MSG'`（单引号定界符）的 heredoc，它不做任何展开 —— 本项目 commit message 就是这么写的。**判据：写完用 `wc -c` 或读回文件核一遍，别信退出码**。这条与铁律「失败不许伪装成成功」同源：**shell 的静默替换正是最典型的伪装成功**，而且它伪装得比接口还彻底（连 `stderr` 都懒得报错）。 |
| **同一份清单抄在五处，其中两份只有 6 项 —— 30 万条关系静默消失** | V11.32：WordNet 有 11 个关系字段在源里明明有（约 30 万条），主库里**一条都没有**。根因不是「漏写了这 11 项」，而是**字段清单被手抄在五处**（导入层 `field_mapping`、统一索引构建、分类槽表、前端类型名映射、测量脚本），**其中两份只列了 6 项**。改哪一份都不会变红 —— 没有任何断言比较过这几份清单，于是 301,412 条关系**静默消失且没有任何一步报错**。**做法**：① 清单类只留一份权威（现为 `data_processing/wordnet_fields.py`），所有消费方 `import`，**import 失败必须炸、不许退回旧表**；② 守卫要有**反方向**的断言 —— 不只检「映射里的键在源里存在」，还要检「源里出现的关系键都必须出现在映射里」（后者才抓得住"漏列"）；③ 别为了"少一次全量重跑"就抄一份短表，本项目为此多花了整整一轮。与 V11.29「清单写两份」同源，但危害高一个量级：那次是白屏（看得见），这次是**数据没了还不报错**。 |
| **「构词方式」不是「噪声标签」—— 判据不能落在字符串上** | V11.33：路线图 §5.1 原本断言「23,689 条反义里 13.0% 是给原词加否定词缀 = 噪声」，还举 `abled → disabled` 当例子。**这个结论是错的**：`abled/disabled` 是**完全正常的反义词**，那 13.40% 单方向命中里绝大多数是真反义（`happy/unhappy`、`possible/impossible`、`regular/irregular`）—— 按「带否定前缀」一刀切，会把学生最需要的那批反义词全清掉。**「加否定词缀」是一种构词方式，不是一条质量判断。** 要分开 `unhappy`（留）与 `nonabhorrent`（标），唯一有效的判据是**「带前缀那一侧在不在词条库里」** —— 落在**数据侧**（WordNet 12,520 词条），不是落在字符串形状上。⚠️ **别拿 kaikki 当词条判据**：它有 136 万 headword、连 `nonabhorrent` 都收，5,789 个带前缀形里只有 80 个不在其中，毫无区分力。与 V11.30「字符串上像不算证据」同源，那次是**人**的直觉，这次是**文档里的旧结论**。 |
| **判据的方向本身就是设计** | V11.33：同一个判据（前缀的另一侧是不是词条）**看哪一侧**会得到完全相反的结论。我第一版看的是**基形**（"基形不是词条就算噪声"），一量才发现它把 `finity/infinity`、`abled/disabled`、`scathed/unscathed`（61 条，全是真反义）判成噪声 —— 因为这些词的基形是**逆构形/黏着形**，本来就不独立成词。改成看**带前缀的那一侧**才对。**做法：写「A 相对 B 是否合法」这类判据时，先把两个方向各算一遍并对比名单，别默认其中一个是"显然"的**；两个方向都写进测量脚本，让数字自己选。 |
| **能标就不删，隐藏必须报数** | V11.33：反义里有 535 条（2.26%）目标是 `antonym(s) of “independent of references` / `by choice` 这种东西 —— 结构上不可能是词形。**只把这 535 条在界面上隐藏，一个字都不删**：删库不可逆，而且等于用我的判断替用户做决定（他可能想看看数据到底脏成什么样）。同时**隐藏条数必须显示**（`另有 N 条无效条目已隐藏`），否则就是「降级不许静默」的反例。⚠️ 顺带一个反面教材：我第一版黑名单里加了 `'negative'` 想抓 `negative` 相关注记，结果误伤真术语 `north pole → negative pole`。**黑名单靠"词像不像"必然误伤，只能靠"结构上不可能是词形"**（含标点/含模板记号/多词且不是真词条）。 |
| **「一行 = 一个词」是错觉** | V11.34：`words` 表一行是「词 + 词性 + 词源组」**条目**，`bank` **13 行**、`set` 13 行、`run` 9 行、`draw` 7 行（211 条释义）。后端 `query_word_metadata()` 按行序把各行释义拍平成一个列表，前端再 `slice(0, 5)` —— 结果 **26,097 个词超 5 条，其中 12,732 个（48.79%）的前 5 条全部来自第一个条目**，撞上的全是 `draw/run/break/cut/take/set` 这种**最高频的词**。**「按行序截断」= 只显示第一个词性 / 第一个词源组，其余在界面上没有任何入口。** 要拆就按条目拆（`entries` + `def_indices`），别按行号拆。 |
| **词性字符串各源各写一套，归一表只许一份** | 实测 `pos_list` 里有 **31 种**词性字符串：`adjective` 21,479 行 / `adverb` 4,481 行**全部来自 wordnet**，其余源写 `adj` / `adv`。不归一就按原样分组 → 同一个词出现两个「形容词」分组（**不报错，只是看着奇怪**）。表在 `web_service/pos_norm.py` **一份**（别名 + 中文标签 + 排序位），API 直接把 `pos_labels` / `pos_rank` 发给前端，**前端不许再写一份**。 |
| **统计口径的「单位」选错，数字会大 24 倍** | V11.34 第一版把「同形异义组」按**词性**聚合，报 **712,214 组**；按「**同源 + 同词性**」重数只有 **29,801 组** —— 差的那 702,556 组只是「同一个词被五个源各收了一次」，不是同形义。同一个动作换一个分组键，结论从「到处都是同形词」变成「3 万个，且只有 **35.14%** 能用词源区分」。**先问「一行 / 一组到底代表什么」，再聚合。** |
| **「归属」必须全局唯一，否则同一句释义印两遍** | V11.34：一个释义可能被多行重复收录（跨源重复、同一条目内部重复）。`entries[i]['def_indices']` 用**全局 `claimed` 集合**只认第一个收录它的条目 → `sum(len(def_indices)) == len(merged.definitions)` 且下标正好 `0..n-1`。**第一版每条目各算各的**（`if idx not in entry['def_indices']`），结果同一句释义被两个条目同时认领 —— 界面上重复、而接口不报错。判等键也必须**比全部键值**（`pos+text` 不够：只差 `tags` 的两条义项会被误并）。 |
| **标签是「义项级」的，按词打标会把整词说错** | V11.35：kaikki 的 `tags` 挂在 **sense** 上。带语域的条目里 **19.93%（29,014 条）只有部分义项带标签** —— `bank` 第 5 条释义「Money; profit.」是 `slang`，第 1 条「A branch office…」不是。按词打标（`bank` = 俚语）会让用户以为「银行」那个义项也是俚语。**而且把标签按词平摊后，界面看不出任何异常**（每个词照样有标签），所以守卫要钉「部分义项带标签的行数 > 10,000」这条量化信号，不能只钉「有没有标签」。 |
| **层级累积的字段不能整串丢给用户；「最具体的那一个」要有可测判据** | V11.35：`topics` 是**累积**的 —— 一个有机化学义项同时带 `natural-sciences` + `sciences` + `physical-sciences` + `chemistry` + `organic-chemistry`，实测**平均 3.65 个/义项**，全列给用户等于把 5 层分类树拍成一排。判据取**全表出现频次最低的那个**（同频按字典序），依据只有一条可测事实：**越具体的类目挂的词越少**（99,022 → 78,167 → 64,201 → 38,483 → 16,299 单调递减）—— 不引入「哪个类目更高级」的人工先验。表外的 641 种 topic **入库、不显示、但要报数**。 |
| **两个「下标」不在同一个空间里，直接比会得到假失败** | V11.35：`word_sense_tags.def_index` 是「**那一行**里的第几条释义」，而 API `definition_tags` 的键是「**跨行去重后** `merged.definitions` 里的第几条」。守卫第一版拿两个下标直接比，报出 `API [5,13,30,40] / 库 [3,5,6]`，看着像回填错了 —— 其实两个数都对。**改法：按释义文本对账**（同一批文本才叫同一批义项）。**凡是要对账的两个集合来自不同聚合层级，先问「它们的键是同一个坐标系吗」。** |
| **拿子串去数标签，数字会被别的标签喂大** | V11.35：路线图原来写「语域 15 种 / 220,099 次」，是在整行 JSON 上做子串计数的产物 —— `formal` 把 `informal` 数了进去，`archaic` 命中了词源正文里的「archaic」。按**数组元素**精确数只有 **14 种 / 190,878 次**；覆盖率也因此从「14.7%」掉到 **9.76%**（旧值还混用了两个分母：标签出现次数 ÷ 条目数）。**数枚举值先解析成数组再数，别在序列化后的字符串上匹配；分子分母必须是同一个统计单位。** |
| **版本号「四份文档都对齐了」不等于代码改了** | V11.35：开工时发现 `app.js:37` 的 `APP_VERSION` 在 **V11.34 就漏改了** —— HEAD 里仍是 `V11.33`，而 `README.md` / `AGENTS.md` / `VERSION_HISTORY.md` / `HANDOFF.md` 四份文档全都写着 V11.34。**四份文档互相校对过，却没有一份去读代码**，所以谁都没发现。这正是「清单抄在多处、谁也不校验谁」的翻版（规则 9），只不过抄的是版本号。**做法：改版本号时以 `grep "APP_VERSION = " frontend/vue_latest/js/app.js` 的结果为准，先看代码再看文档**；⚠️ **已知未修：版本号同步至今没有任何守卫**（没有断言比较 `APP_VERSION` 与 `README.md` 顶部），要做就得让无头 harness 去读仓库根目录的 README —— 单一来源、不抄第二份版本号，单独一项做。 **（V11.88 已做掉：`tests/check_version_sync.py` 7 节 43 项，改完版本号跑它一遍）** |
| **「改坏」写成 `0 or X`，等于没改** | V11.35：假绿检验的反向约束项第一版把判据改成 `return 0 or conn.execute(...)` —— Python 里 `0 or X` **就是** `X`，行为一字未变，于是该项 MISS（检验反而"通过"了）。**把一条判据弄失效，要改成恒不成立的条件（如 `< -999`），不是往前面塞个假值。** 同类：改坏后必须看到 `code != 0` 且输出里有预期的红，否则等于没改。 |
| **语料是「带词性标注」的，而分词器把标签当成了单词** | V11.36：`data/sources/brown.zip` 里是 `The/at Fulton/np-tl County/nn-tl …`。旧 `count_words()` 用 `[A-Za-z]+` 在**整行原文**上 `findall`，`Fulton/np-tl` 被切成 `Fulton` + `np` + `tl`；再靠「只保留全小写」过滤，而 **`np`/`tl` 本来就是全小写**，一条不剩全留下 —— `word_freq` 频次第一的「词」成了 `nn`（169,970 次，比 `the` 的 62,946 还高），`in` 被算成 142,488（真值 21,337）。**判「是不是一个词」要看形态（`^[a-z]+(?:['\-][a-z]+)*$`），不是看大小写；解析外部语料先开两行看看格式，别假设它是纯文本。** 现在唯一实现是 `web_service/brown_corpus.py`（`tokenize` / `is_word` / `norm_tag` / `iter_sentences`）。 |
| **「共现次数不可能超过某一端的频次」是错的** | V11.36：守卫第一版把 `count <= freq[b]` 写成不变量，误报 121 行（例 `af/heterozygous` 共现 3 次而 `heterozygous` 只出现 2 次）。原因：**一个 `b` token 可以同时落进好几个 `a` 的窗口**，所以正确上界是 `count <= min(fa, fb) × 2W`。**写「不可能」之前先想清计数单位：成对计数 ≠ 单 token 计数。** |
| **PMI 拿来排序会让生僻词霸榜；只当门槛才成立** | V11.36：纯 PMI 排序把 `count=2` 的 `hetman` 顶成 `take` 的第一搭配；纯次数排序又会把 `people`/`so`/`never` 带进实词组。实测 **PMI≥3 的 8,556 对里 52.8% 至少一端频次 <50**。所以：**PMI≥1.0 只当门槛（滤掉 8% 实词对、覆盖一个不少），组内按共现次数排序、PMI 做并列次序**；实词与介词/小品词必须**分两组**（`of` 的 PMI 天生≈0，混排会被读成弱搭配）。 |
| **统计产物的门槛写在代码里 = 和第二份真相** | V11.36：`window` / `min_count` / `corpus_tokens` 全部存进 `data/collocations.db` 的 `meta` 表，查询层照读。若代码里再写一份「按 3 过滤」，而库里是按 2 建的，用户看到的 `pairs_total` 和 `shown` 就会自相矛盾。同理**守卫必须能独立复算**：库里另存 `targets.freq` 与 `collocations.colloc_freq`，否则只能拿生成它的代码自证（假绿检验 O 项专盯这条）。 |
| **验证脚本的「排序口径」必须与被测接口一致** | V11.36：`measure_collocation_gap.py` §6 第一版按 PMI 列样例，于是文档里 `take` 的搭配写成 `precedence(2)`/`vows(3)`，而界面上是 `place(34)`/`care(22)` —— 同一份数据两种顺序，**看样例会得出错误结论**。这和「时间口径必须与被测代码一致（凌晨一片红先怀疑时区）」是同一类坑：口径不一致的验证，绿了也不算证据。 |
| **`for w in keys: 内部再跑一次全表查询` = 脚本「卡住」而不是「失败」** | V11.36：守卫里写 `[w for w in tmap if w not in {r[0] for r in conn.execute('SELECT DISTINCT word ...')}]`，于是 11,282 个词各扫一遍 149,123 行（约 17 亿行次）—— 脚本不报错、只是一直转，比报错难查得多。**集合先算一次**；同类：批量循环里出现 `conn.execute`，先数一下迭代次数 × 表行数。 |
| **`'' or X` 还是等于 `X` —— 第二次踩同一个坑** | V11.37：假绿检验 E 项想把 `PHONETIC_SCHEME` 改空，写成 `PHONETIC_SCHEME = '' or "ECDICT 英式音标…"` —— Python 里 `'' or X` 就是 `X`，**等于没改**，检验报 MISS 还以为是守卫有漏洞。V11.35 踩过 `0 or X`，这次换成空串照样中招。**「改坏」只有三种可靠形状：删掉那一行、`X if False else Y`、换成字面量假值（`None` / `0` / `"X"`）；别用 `A or B` 造句。** 判据也要能区分「值变空」与「值没变」—— 断言串写 `音标体系说明没提到体系名称` 而不是 `说明为空`。 |
| **改构建脚本不会让守卫变红（守卫读的是已建好的那个库）** | V11.37：假绿检验 H 项去改 `build_ecdict.py` 里的 `meta.phonetic_raw`，怎么改都 MISS —— 因为 `tests/check_ecdict.py` 读的是 `data/ecdict.db` 的 `meta` 表，**不重建库就永远读到旧值**（重建要 1 分钟）。**改代码的检验只能证明「代码会打出新值」，证明不了「守卫会拦住新值」** → 改成数据侧：把坏库的 `meta.phonetic_raw` 改成 999，立刻红。**凡是「守卫读产物」的模块（任何 `data/*.db`），假绿检验一律在产物上动手。** |
| **插一行注释不等于删掉那行代码** | V11.37：假绿检验 A 项要验「`f` 编码必须在表里」，我在 `INFLECTION_KINDS` 开头插了一行注释就去跑 —— `'f': '不规则复数',` 那行**还在表里**，守卫当然绿，报 MISS。**「改坏」必须是语义上的改坏**（删那一行 / 改值 / 改返回），并且改完 `grep` 一眼确认目标字符串真的没了。这一条和上一条是同一个病：**检验脚本自己会伪造结论**。 |
| **编码列的值可能是「拼接串」，不是单值** | V11.37：ECDICT 的 `exchange` 里 `1:` 看着是「类型」，实测 13 种取值里有 `pd` / `dp` / `s3` / `3s` / `s3d` / `ip` —— **12,006 条是两个以上类型码拼在一起**（`cut` 的过去式与过去分词同形）。第一版探针按「值长度」统计却没打印，直接把它当成「一个不存在的类型」跳过，于是与原形侧的 `d:`/`p:` 边对不上、去重失效、多出 **11,416 条假边**。**枚举字段先 `Counter` 一遍全部取值再下结论**；出现意料外的值先想「是不是拼起来的」。 |
| **同一套字母，可能是两套记法** | V11.37：上一轮调研把 ECDICT 的 `phonetic` 写成「纯 ASCII 记法」，实测量出来 **69.59% 含 IPA 专用字符**（`ə` / `ʊ` / `ɑ` / `ɡ`），只有 28.28% 是全 ASCII 的 `twi:n` 式写法 —— 也就是说它是**英式音标混排**（重音 `'`、长音 `:`），与主库 `words.pronunciation` 的**真 IPA**（`/ˈdɪk.ʃə.nə.ɹi/`）**不是一套**。**「看起来都是音标」不能当证据**：接外部数据时，先统计它的字符集再决定要不要拼进同一栏；拼错了用户看到的是两套记法混在一行，不会报错。 |
| **WordNet 的 offset 不是稳定 ID，是文件内字节偏移** | 2026-10-17 调研：SentiWordNet 按 WordNet 3.0 的 offset 索引，OEWN 也是 WordNet，直觉上能直接对上 —— 实测 **只命中 6 / 117,659 = 0.005%**（OEWN 重新排版，偏移变成 `1740, 2102, 2320…`，PWN 3.0 是 `1740, 2098, 2312…`）。换成「词 + 义项序号」（`index.<pos>` 的偏移顺序）才到 **80.48%**，另有 10.63% 的 lemma 在 OEWN 里不存在。**跨资源对齐要靠义项序号或 sense_key，绝不能靠 offset 数值，也绝不能因为「都叫 WordNet」就假设同一套编号。** 复现：`tests/measure_oewn_coverage.py --sentiwordnet <sw.txt>` §5。 |
| **「覆盖率低」先看分母是不是垃圾** | 2026-10-17 调研：ECDICT 对主库全量词形的覆盖只有 **26.15%**，看着像「不划算」；但 141 万词形里 **31.18% 连纯字母都不是**（标点、带引号的短语、`aaaai` 这种字母游戏残留），换成「按义项数排序的前 2 万词」分母，覆盖率是 **93.91%**。**判断一个数据源值不值得接，要拿「用户真会查的词」当分母**；分母选错，结论会反向。 |
| **Windows 上 `pathlib.write_text` / `open(...,'w')` 会把整份文件转成 CRLF** | 2026-10-17：用 `p.write_text(s, encoding='utf-8')` 改四份纯 LF 的文档，结果**每一行**都变成 `\r\n`（`git diff --numstat` 会显示整文件重写），而所有行尾守卫看的是**工作树**。要保留原行尾必须用 **`newline=''`** 或直接走二进制（`read_bytes()` → `replace(b'\r\n', b'\n')` → `write_bytes()`）。**这类改动不会报错，只会让 diff 变成整文件** —— 提交前先看 `--numstat`，别只看 `--stat`。 |
| **「词典查到了」≠「它告诉了你答案」—— 用 `0` 冒充「中性」比不显示更糟** | V11.38：SentiWordNet 里 **76.33% 的 synset 是纯客观的**（`Pos=Neg=0`）。按全量平均，`kill` 从 **-0.238** 被稀释成 **+0.000** —— 数学上没错，但等于给每个词都掺了 76% 的「中性投票」。第一版覆盖率（69.37% / 85.60% / 95.07%）就是这么虚高的：**「有条目」被当成了「有答案」**，改成「有非零极性」后只剩 **29.84% / 33.66% / 67.22%**。**做法：只聚合有值的部分，并把「多少条没数据」作为 `share` 单独报出来；证据不足时给 `null`，不给 `0`。** |
| **聚合出来的数字必须能解释自己（否则用户会读反）** | V11.38：`bad` 的语义韵 ≈ **+0.027** —— 它明明是贬义词。原因是它最高频的搭配是 **`good`（12 次，+0.649）**（`good or bad` 对举）；`enemy` +0.032、`sad` +0.249 同理，换词性组也救不了。**「语义韵」是「这个词周围常出现什么色彩」，不是「这个词自己什么色彩」** —— 只给一个分数必然被读成后者。所以分数旁边**必须**显示主导词（按 `|极性×次数|` 排序）+ 证据量，并写明「不是这个词自己的褒贬」。同类：小样本必须双门槛（`goodness` 只有 `badness`×3 就是 **-0.833**、`shock` 只有 `mild`×2 就是 **+0.850**）。 |
| **「独立复算」不许调用被测函数 —— 否则等于拿它自证** | V11.38：守卫 §5 要独立复算语义韵分数，第一版直接调 `compute_prosody()` 再算一遍。假绿检验 D 项把**分母从「有极性的次数」改成「总次数」**，两边一起变、永远相等，**报 MISS** —— 看着像守卫漏了，其实是「独立」二字根本没做到。改成守卫自己 `sqlite3` 查库自己算，立刻红。**判据：守卫文件里不许 import 被测函数的任何聚合逻辑；凡是「复算」，都要能指出它用的是哪条独立的 SQL / 算术。** |
| **规模数字三改：核对「上一版是多少」不能在自己的工作副本上做减法** | V11.38：`ARCHITECTURE.md` §1 的「约 X 万行」在 V11.37 记 **44,396**、同版「自查」改成 **44,414**、本版开工又凭「上次的数 + 增量」改回 44,396 —— **三次都没在被测的那个版本上跑脚本**。定案靠 `git worktree add /tmp/wt1137 HEAD` 拉一份干净的 HEAD，在里面跑同一条 `tests/measure_code_size.py`：**44,414**（`tests` = 10,827，不是 10,825）。根因不是算错，而是**工作副本里已经混进了本版的新文件**，在里面做减法得到的「上一版」是假的。**做法：任何「上一版 / 另一个分支是多少」的问题，先检出那个 commit 再跑命令；同一份文档里同一个量出现两次时，两处一起改。** |
| **假绿 MISS 的第一嫌疑是夹具，不是脚本** | V11.38：13 项里第一轮 5 项 MISS，**全是守卫自己的缺陷**：① §3/§5 调 `polarity.get_word()` 走默认路径读**真库**，而坏库只被 §1/§2 读到 → 数据侧改坏只影响一半（修：`main()` 里先 `set_polarity_db(DB)`）；② 缺「证据不足必须 unusable」的断言（补 2 次 / 5 次必须 unusable + 12 次必须 usable）；③ 期望串选错（改坏只影响 `available`，`reason` 仍是 `db-missing`）。**做法：MISS 时先问「这条路径真的被这个夹具覆盖了吗」，别急着改被测代码。** |
| **取值函数会「先帮你分词」—— 于是它给的数可能根本不属于这个词** | V11.39：`wordfreq` 的 `zipf_frequency('e-mail')` 返回 **4.61**、`zipf_frequency('well-known')` 返回 **5.3** —— 但 `e-mail` / `well-known` **都不在词表里**（`iter_wordlist('en')` 里没有），那两个数是 `mail` / `well`+`known` 的；`it's` 会被拆成 `it`+`s`。**「能取到值」不等于「这个词有这个值」。** 正确顺序只有一种：**先用 `iter_wordlist` 当白名单、并按 `^[a-z]+$` 过滤，再取值**。同类风险：任何「按名字查」的外部 API，都要先确认它查的是**同一个单位**。 |
| **`zipf = 0` 不是「很罕见」，是「查不到」—— 用 0 冒充语义，第三次踩** | V11.39：`wordfreq` 词表里最低 `zipf` 是 **1.01**、**一条 0 都没有**，所以 0 在库里根本不存在的值；代码若在「查不到」时给 0，界面就会渲染成「0.00 极罕见」，而它可能只是专名 / 新词 / 拼写变体。**这是同一个坑的第三次**（V11.35 `0 or X`、V11.38 `polarity=0`、V11.39 `zipf=0`）。做法：查询层给 `None` + `reason='not-found'`；前端判空写 `!(m.zipf > 0)` 而不是 `=== null`（后端哪天退回给 0 也不许渲染）；提示语必须写「**不等于**它罕见」。 |
| **判「那个表在不在」不许用「这一族的命中数」** | V11.39：`_make_signals()` 第一版用 `bool(freq)` 判「Brown 词频表在不在」，于是同一份库在不同词族上给出不同的 `ranking` —— `crypt` 族 **184 个候选在 Brown 里命中 0 个**，就被判成「没有词频表」。**「这次查询没命中」和「这张表不存在」是两件事。** 做法：`_has_freq_table()` = `SELECT 1 FROM word_freq LIMIT 1`，判据只反映结构，不随样本波动。同类：`if rows:` 判「接口好不好用」、`if hits:` 判「索引建没建」。 |
| **夹具不许选「本来就是极端值」的样本，否则检验永远绿** | V11.39：假绿 C 项要验「档位阈值被放水后守卫会红」，我拿 `the`（zipf 7.73、本来就是最高档）当夹具 —— **阈值全改成 0 它还是最高档**，检验等于空转。换成 `abacus`（2.65 / `rare`）立刻红，还顺手发现守卫里**缺一条 `abacus → ok/rare` 的断言**。**选夹具的条件不是「这个样本我知道答案」，而是「改坏之后它的答案必须变」** —— 写夹具前先问：「这个值离边界有多远？」 |
| **模块名不许与 PyPI 包同名（同一个名字，两个东西）** | V11.39：查询层**故意叫 `web_service/zipf.py` 而不是 `wordfreq.py`** —— PyPI 上就有 `wordfreq` 这个包（也正是我们的数据来源），`import wordfreq` 会拿到哪个取决于 `sys.path` 顺序：在构建脚本里要拿那个包，在服务里要拿自己的模块，**同一个 import 语句在两种上下文里是两个东西**。这种坑不报错、只在某台机器上结果不同。**命名分工：模块按「单位」命名（`zipf.py` = 提供 zipf 值的查询层），库按「来源」命名（`data/wordfreq.db`），两者不对撞。** |
| **别拿「字节偏移」当 ID：换一版就全变，而且看着像 ID** | V11.40：WordNet 的 `offset` 长得像主键（`synset` 表里就是 `(pos, off) PK`），但它其实是 WNDB 文件的**字节位置**。拿它跟 SentiWordNet 对齐只中 **0.005%**，换成「词 + 义项序号」中 **80.48%** —— 差了 1.6 万倍，而失败时**不报错**，只是「对不上」。**跨源只认语义键；偏移量留库里当内部检索列，一个字都不出接口。** 同类：任何「外部文件里的位置 / 行号 / 内部编号」都不许当业务 ID 用。 |
| **WNDB 的 `data.*` 不能按固定列切，必须按空白分词** | V11.40：PWN 系文件是「空格补齐的列格式」，直觉上 `body[8:10]` 取 `lex_filenum`、`body[10]` 取 `ss_type` 天经地义。实测**会跳过一个空格**：`lex_filenum` 读成 4（真实 40）、`ss_type` 读成 `'0'` → **107,519 个 synset 的词性全变成数字**，而且不抛异常。改成 `head = body.split()` + `int(head[3], 16)`（`w_cnt` 是十六进制、`p_cnt` 是十进制，**两种进制混在同一个文件里**）才正确。这条是**守卫先报「ss_type 不在 n/v/a/s/r 里」我才发现的** —— 又一次证明「守卫要独立复算」。 |
| **同一件事的两套编码不许混用** | V11.40：OEWN 的 `index.sense` 用**数字** `1..5` 表示词性（`ss_type`），`data.*` 用**字母** `n/v/a/s/r`。两处各自自洽，混着入库会让词性**静默变空**（`SS_TO_POS.get()` 返回 `''`，不抛异常）。做法：进库前统一成一套，守卫再独立断一次「`sense.ss_type` 与 `synset.ss_type` 必须是同一套字母」。**判据：凡是「同一概念在源里有两种写法」，都要有一条守卫钉「入库后只剩一种」。** |
| **「界面上有这句」要钉整句，不能只钉一个词** | V11.40：假绿 E 项把模板里「按词性并列、**不做对齐**」删掉，两个守卫**照样绿** —— 因为 `不做对齐` 这四个字在 `index.html` 第 840 行的 **HTML 注释**里也有一份，而断言写的是 `'不做对齐' in h`（子串存在即通过）。更隐蔽的是：改坏后 `check()` 的失败文案**本身就含这个词**，于是「命中预期断言」也是真的。**做法：断言落点必须是「用户真能看到的那段完整文本」；同理禁某个字段时也不许全文 grep（注释里解释「为什么不用 offset」是必要的），只禁 `s.off` / `offset:` 这种**当成字段用**的写法。** |
| **义项序号的分组键要选对：`lex_id` 不是 `head`** | V11.40：算「第几个义项」时按 `head`（词形）分组，`heavy` 作形容词卫星会被跨 head 全局递增到 **27**，于是 **6,987 组**被判成「序号不连续」；换成 `lex_id` 才是 WordNet 的本意。而且**只有 n/v/r 是 1..n 连续**，形容词 a 有 459 组、卫星 s 有 1,873 组跳号（PWN 历史空洞）。**判据的方向本身就是设计**：钉全库连续会天天误报、最后没人看，所以只钉 n/v/r，其余**报数**。 |
| **行内注释要在分词之前剥掉 —— 「解析失败会报错」是错觉** | V11.41：CMUdict 有 **22 行**写成 `dictionary  D IH1 K SH AH0 N EH2 R IY0  # foreign french`。不剥就把 `french` / `danish` 当音素，音素表从 **69 涨到 84**，而 `parse_line()` **不抛异常、坏行数还是 0** —— 界面上只是「有些词没音标」。做法：先 `split('#', 1)[0]`，再把 `commented` 计数写进 `meta` 并让守卫独立数一遍（必须 22）。**判据：任何「行尾带注记」的文本源，都要先确认注释语法，再分词。** |
| **同一个词的第二种读音不是「另一个词」** | V11.41：CMUdict 用 `word(2)` / `(3)` / `(4)` 表示变体，共 **9,114** 条。当成新词 → `read` 的过去式读音覆盖现在时；当成重复丢掉 → 用户以为只有一种读法。做法：主键 `(word, variant)`，`variant` 从 **0 连续**（守卫断连续性），接口 `readings[]` 全给、**不裁剪**。**判据：源里出现「主键 + 后缀」且后缀是序号的，先问「这是不是同一实体的第 N 种表示」。** |
| **重音符号的位置要算，不能凭直觉贴；更不许替源做修正** | V11.41：ARPAbet 只给元音编号，不给音节边界 —— 把 `ˈ` 贴在第一个辅音前会得到 `/dˈɪkʃənˌɛri/`（错），正确是 `/ˈdɪkʃəˌnɛɹi/`：**从元音往左取最长的合法音节首**（`stɹ` 整体合法、`ŋ` 永不做音节首 → `singer` = `/ˈsɪŋɚ/`）。同理 1,518 个复合词源里两个元音都标主重音，转写就出两个 `ˈ`，**不许擅自降成 `ˌ`** —— 那是改源。有损转写（三级重音、不标闪音/长音）必须写进 `scheme` / `stress_note` 由接口下发。 |
| **「归一化」不是通则，要按源的形态量出来再决定** | V11.41：同一件「归一化」在两个源上结论**相反** —— OEWN 不做「下划线→空格」命中率从 97.30% 掉到 **57.84%**（掉 40 个百分点）；CMUdict 已经全小写、连字符写法与主库一致，做「连字符→空格」**反而少命中 206 个词形**。**别把上一项的结论当通则**：开工先跑 `tests/measure_*_coverage.py` 把几种归一化方案并排列出来，用数字选方案。 |
| **「装得下」不是证明：换一个更大的源，隐式宽度/容量假设才会打红** | V11.42：共现对的键打包是 `(ti<<16)|ci`，隐含「搭配词表 < 65,536」。Brown 的 46,695 词型**恰好装得下**，所以这条假设一直藏着；换成 OANC（21 万词型）**直接把 assert 打红**。改成乘加 `ti*base+ci`，宽度不再靠猜。**判据：凡是「把两个整数打包成一个」的写法，先把「它假设了什么上界」写进注释并配 assert** —— 因为它在旧数据上永远不会红。 |
| **`.get(k, 默认值)` 挡不住「键存在但值是 None」** | V11.42：`pos_of.get(b, '?')` 看起来很稳，但 PTB 的 `DT`/`PRP`/`MD` 映射后**真的存进去 `None`**，于是 `'pos:' + None` 炸 —— 而 Brown 时代这种词一个都没有，所以这条路径从没被走到过。**判据：当「值可能是 None」是设计的一部分时，默认值必须写成 `x.get(k) or '?'`，并且要有一次「值为 None」的实测（不是推理）。** |
| **「更宽松」的门槛不等于更好的结果；投票要每个源分头投，不能合并后一起算** | V11.42：两个语料的词性标注体系不一致时，「合并后算优势词性」会让 **282 个正经词失去资格**（`act` 在 Brown 是 `nn`，在 OANC 被大量标成 `NNP`）。改用「**每个语料各投一票、任一够格就算**」，才有「加语料永远不会减少 target」这条硬性质，并且单语料时精确退化成旧口径（→ Brown 侧逐项可复现）。⚠️ **看起来更宽容的「任一词性出现够 5 次」实测会崩**：`a` 凭偶尔被标成 `nn`（"an A"）够格，一口气泡 **11,414 行**垃圾。**这类取舍只能在真数据上量出来。** |
| **形状规则的「独立 token」可能是「整词」的子串 —— 否定判据别写 `endswith`** | V11.42：要识别 PTB 切出来的否定附属词 `n't`，写成 `surface.lower().endswith("n't")` 会把 Brown 里**完整的词** `don't`(489) / `didn't`(401) / `can't`(169) 全部误判 —— 因为独立 token 恰好是整词的后缀。必须写**精确等于**，并且把「Brown 侧这些词不许被判命中」钉进自检（这条是 `_self_test_oanc` 自检当场抓出来的）。 |
| **「看起来像垃圾」的不一定该删：形态规则要先回原文看上下文** | V11.42：想删掉缩写残渣时，第一版判据是「单字母 + 紧邻句点」，命中的 `a`=12,010 / `i`=8,253 其实是 `Melissa A. Pershing` 的中间名、`S. cerevisiae` 的属名、`I.` 罗马数字，**全都合法**。改成「**只有前后都被空白包围的单字母才可能是真词**」（英语里只有 `a`/`I`）后命中面干净了，真词保留率 94.8%。**判据：删数据前先用真实上下文采样看一眼 —— `tests/measure_oanc_single_ctx.py` 就是干这个的。** |
| **换数据源时，要证明「哪些库被重建了」，而不是只重跑相关守卫** | V11.42：改了 `brown_corpus.py`，而 `word_family.py` **也 import 它**（走 `tokenize()` 与 `iter_sentences(keep_case=True)`，跟搭配构建根本不是同一条路径）。所以「看起来没动」不算证据：必须用当前代码把 `word_family.db` 的 21,569 个词**逐条重算比对**（实测零差异）才能下「只有 `collocations.db` 受影响」的结论。脚本 `tests/measure_oanc_db_impact.py`。 |
| **守卫判红也可能是判据写错了 —— 先把 schema 看清再改代码** | V11.42：断言写成「查询计划里必须有 `USING INDEX`」，而那两张表是 `WITHOUT ROWID` + 复合主键，SQLite 打的是 `USING PRIMARY KEY`（表本身就是聚簇 B 树，**本来就是最优路径**）→ 把正确的事实判成了红。真判据应该是「**不许出现 `SCAN`**」。**判据：写性能/执行计划断言前，先把 `sqlite_master` 里的 `sql` 打印出来看一眼。** |
| **删数据前先量代价：代价真是 0，才配把「上界」判据钉成 0** | V11.43：残留的 20,657 行单字母（`P & G` 的 P/G、`a k a` 的 a/k/a）形态上与真词 `a`/`I` 无法区分，只能按名单删。删之前先量：**这个库里 a/I 一条都没有**（Brown 标 `at`、OANC 标 `DT`，都进不了内容词名单）→ 代价 0，于是守卫从「上界 12,000」改成**必须为 0**。**但「代价 0」是有条件的，条件本身必须钉住**：守卫里留一条反向约束「真词 a/I 不许冒出来」，否则哪天词性过滤一改，同样这条脚本就从无损变成毁数据。 |
| **数据源描述写进 UI 文案 = 手抄了第二份清单** | V11.43：词族徽标上写着「**1961** 48 次」（语料是 1961 年的 Brown）。语料换成 Brown+OANC 之后，数字一个没变、口径变了，那行字就成了假话。**改数据源时必须同时 grep 界面文案**：`check_wordfreq` §6 现在逐字查 `family-module.js` / `index.html` 里有没有 `1961`（连注释里都不许有 —— 这条也抓到过我自己写的注释）。**判据：凡是写死的年份 / 语料名 / 库规模，都算那件事的第二份清单。** |
| **共用模块里「用哪些语料」只写一份，但用途不同就不能共用同一条路径** | V11.43：词频与搭配都读 Brown+OANC，清单收敛成 `brown_corpus.union_sources()`（一份）。但搭配侧**不能**用它 —— target 资格要**分语料**记账后投票（V11.42），把两个语料拼成一条句子流会让两套标签体系直接比较。所以 `build_collocations.corpora_factory` 保留。**判据：合并两条路径之前，先问「这个调用方需不需要知道数据来自哪个源」。** |
| **死代码不是「没风险」：它的接口错没人知道** | V11.43：`brown_corpus.iter_sentences_union()` 是 V11.42 留下、没人调用的死代码，签名把同一个 `zip_path` **同时喂给 Brown 和 OANC**（传 OANC 路径会让 Brown 去开 334 MB 的包）。这次它才第一次被真正调用。**判据：准备启用一段死代码时，先按「它从来没被调过」重读一遍签名。** |
| **「少了 `ORDER BY`」是不报错的缺陷，只能靠探针发现** | V11.44：`SELECT * FROM relations WHERE word = ? LIMIT ?` 没有 `ORDER BY`，SQLite 返回物理顺序 = 插入顺序 = 按类型分批导入的先后 → `derivation` 垄断前 50 行、`synonym` 可见率只有 **0.8%**。**图谱照画、节点照 50 个、日志一个错都没有**，所以它躲过了全部 44 个版本的机验。判据：凡是 `SELECT ... LIMIT` 后面没有 `ORDER BY`，都要问一句「用户看到的真的是最优的那一批吗」。修法是**轮转**（按类型轮流露面）而不是排序 —— 轮转不引入「哪类更重要」的主观判断。 |
| **自己的测量脚本会造出假数字，且看起来很可信** | V11.44：量「network 截断」时抽了「关系最多的 4000 个词」当样本 → 截断率 **100%**，而它们必然被截断，那个数字是抽样造的（换成常用词后是 54%）；量「二阶噪声」时用「频次 ≤ 5」当判据 → 实测 **0%**，而表里每个词都过了门槛，判了个恒真。**量错了比不量更危险**，因为假数字会一路走进文档和决策。判据：出数之后先问「这个夹具是不是极端值」「这个判据是不是恒真/恒假」。 |
| **反向约束的 marker 必须是那条断言特有的字符串** | V11.44：§7 反向约束用「轮转失效」当 marker，而它同时是 §7 **标题**里的字 → 标题还在，消息就永远"没消失"，这条约束自己空转了（MISS）。改成只有断言里才出现的「小库里后插入的 bbb 只露出」才通。**判据：写完反向约束，先 grep 那个 marker 在守卫源码里出现几次，> 1 次就要换。** |
| **「无向」的数据长在有向的表里，取数必须只取一侧** | V11.45：`collocations` 表是**定向的**（`word` + `side` + `colloc`），而 `(a,'L',b)` 与 `(b,'R',a)` 是**同一批事件**（实测 `chorus L opera 5` ↔ `opera R chorus 5`）。做无向边时两侧都加就**翻倍**（第一版把 `had–time` 算成 624，真值 312），而 PMI 只差 1 bit，看不出来。另外表里还有 **6,692 行自配对**（`had–had`），不排掉则每个节点都有一条连自己的边。**判据：从有向存储里造无向视图时，先把「哪两行是同一件事」实测出来，并写一条独立复算的守卫。** |
| **判据写太宽，会把正确的事实判成红** | V11.45：守卫第一版用 `src.count('.db')` 禁「硬编码库路径」，结果把**文档里**提到的 `data/collocations.db` 也算上了；另一条禁前端出现 `min_pmi`，结果把「**从 `stats.min_pmi` 读**」这个正确写法也禁了。两条都不是代码错。**判据：先说清「禁止的到底是什么」（字符串字面量 / 常量名 / 还是任何出现），再写匹配 —— 否则要么误报，要么为了不误报而放宽成恒真（空转）。** |
| **in-DOM 模板坏一个表达式 = 整站白屏，而它连「报错」都不算** | V11.46：`index.html` 的 `:class="['cz-blank', { revealed: quizAnswered }"` 少一个 `]`（V11.27 起），Vue 的**整份**模板编译失败 → `App` 拿不到 render 函数 → 真实浏览器里一张全白页，**19 个版本**没人发现。它躲过了状态码（`/` 一直 200）、文本比对（`curl \| diff` 与源文件**完全相同**）、后端探针（全绿）、无头自查（读代码、从不编译模板）、`pageerror`（为空）—— 唯一痕迹是 `#app.innerHTML` 长度 **0**。**判据：验收必须量 `document.getElementById('app').children.length > 0`，别用「服务能起来、接口能返回」冒充「页面能打开」；静态侧由 `tests/check_template_expressions.py` 守（配平 div 深度取模板 → 逐个表达式查括号与引号）。** |
| **同一处截断常常不止一个视图，只修读到的那个 = 换个视图照样错** | V11.47：关系列表在**三个视图**（按大类 / 按类型 / 按数据源）里都 `slice(0, 30)` 且不报数，侧栏写着「927 / 927 条」、标签页只给 30 条。第一版只改了「按类型」那个（因为先读到的就是它），另外两个照旧 —— 是 `grep "\\.slice(0,"` 数出**三处**才发现的。**判据：改「显示上限」这类横切逻辑前，先数全仓库有多少个渲染入口**（守卫里也钉成「模板不许出现任何数字字面量截断 + 三个视图都要覆盖」）。 |
| **「没接线」不会报错，只会静默缺失** | V11.49：`ai_helper.py` **一个小库模块都不 import**、`AIHelper` 只收主库 →
  7 个库里 AI 只连 1 个，而**界面上没有任何异常**：prompt 照常生成、回答照常返回，
  用户看到的「数据库中没有相关信息」和「AI 偷懒」**长得一模一样**。
  实测 120 词里小库有 **3,671 条**事实 AI 一条都看不到。
  **判据：别用「接口还正常」证明「数据接上了」—— 要有一个**可观测的计数**
  （本项目在启动日志打印 `V11.49 补充库接入: 已启用 7/7`，这条数字当场抓出了第一版的全关 bug）。** |
| **配置覆盖表里「未指定」和「显式关闭」不能都用 `None`** | V11.49：第一版把 `--xxx-db` 的
  「命令行没传」和「传了 off」都写成 `None`，于是 7 个源全被判成关闭，
  **而界面上没有任何异常**。→ 覆盖表要能表达三种状态（未指定 / 关闭 / 指定路径），
  不能只靠一个 `None`。 |
| **「已启用 N/M」里的 M 必须来自常量全集** | V11.49：我遍历 `EXTRA_DB_FOR_AI`
  （平时是**空字典**，只有命令行显式传参才有内容）去算「已启用几个」，
  于是打印出「已启用 0/7」，而实际接线是好的 —— 日志自己骗了自己。
  → 分母要来自 `EXTRA_SOURCE_ORDER` 这类**常量全集**，不能来自「显式配置的那些」。 |
| **力导向在「宽节点」上会把一颗星摊成一条竖线** | V11.48：`take` 的图收敛成 820×2056（长宽比 **0.40**），面板 761×411（**1.85**），fit 后 zoom **0.171**、字号 **2.9px**、横向只用 **15.8%**。三个猜测都被量掉：起点（五种起点 / `randomize:true` 全部 0.36–0.41，headless 合成星图**同参数 0.998**）、间距（150→70、12000→3000 只到 0.180）、**节点太宽**（强制 200/120/60 → 0.392/0.582/0.816）。**判据：布局「形状」对不对，量 `内容包围盒长宽比 ÷ 面板长宽比` 与 `fit 后 zoom`，别看截图说「感觉有点歪」；宽盒子的力导向图一定要用能控制长宽比的布局（此处为椭圆环，半径按**比例**内缩 —— 固定像素内缩会把椭圆压得比面板更扁）。** |
| **改 `data()` 不会重算 mapped 样式，量出来的「没变化」可能是假阴性** | V11.48：想把标签截断到 14 字再看布局有没有改善，改完 `n.data('label', …)` + `cy.style().update()`，节点**总宽仍是 7320**、最宽节点**仍 370**（`width: function(ele){ return getNodeWidth(ele.data('label')) }` 没重算）→ 于是得出「截断没用」的错误结论，白绕一大圈。**判据：验「尺寸类」改动必须先读出 `n.width()` 确认它真的变了**，要盖就用 `style('width', …)` 显式覆盖；与「你以为在验 A，其实 A 根本没被改到」同属一类。 |
| **给 `sqlite3` 套代理做剖析时，代理必须转发 `__setattr__`** | V11.47：写 SQL 计时探针时给连接/游标套了壳，漏了 `__setattr__` 转发，于是服务里的 `cur.row_factory = sqlite3.Row` **设到了代理对象上**、真游标毫不知情 → 行变成 tuple → `/api/word/take` 直接 **500**，而探针照样打出「23.9 ms」这种**假数字**。**探针改变了被测行为 = 失败伪装成成功**。两条补救都已落地：代理转发属性写入 + 每条路由**显式断言 HTTP 200**（非 200 直接判 NG，不出数）。 |
| **判「有没有」要判产物（渲染出几行），不能判容器（字典空不空）** | V11.50：`words.etymology_detail` 这一列**全表 2,380,743 行 100% 非空**（哪怕是 `{"etymology_templates": [], …}`），而渲染器只认 3 个只来自 morpholex 的键 → 旧判据 `bool(morphemes_by_source or etymology_detail_by_source)` **恒为真**：120 词里标题 100% 会打、22.5% 底下是空的，还被【数据边界】算成已提供。**判据：任何「有没有 X 数据」的判据，都要落在「最后产出了几行 / 几条」上，并让渲染与判据共用同一份实现**（本项目抽出 `_render_morpheme_block()`，打标题与【数据边界】都用 `bool(morph_lines)` —— 旧判据还要从源码里删干净，留着就会有人再捡回去）。 |
| **先量清楚该「补内容」还是「删标题」，别默认「漏了就是有」** | V11.50：【词素切分】段有 15 个键没被渲染。看着像漏，**逐个全表数过非空行数才发现没一个是词素**：wordnet 的 `morphemes` 155,287 行**值全是空列表**；unimorph 装的是屈折 schema（`N;PL`）；etymology_db 装的是词源链；kaikki 装的是未展开的 Wiktionary 模板。若照「补渲染」做，等于把屈折变位表当词素喂给 AI。**判据：发现「有数据没用上」时，先逐个字段量「值非空的行数」，再决定补还是删 —— 「库里没有 ≠ 源里没有」的另一面是「源里有 ≠ 能用」。** |
| **探针只看前几行，会在长尾上给出反结论** | V11.50：第一版只看每个来源的前 4 行，wordnet 的 `morphemes` **全是 `[]`**，差点就下结论说「wordnet 没有词素数据」。补了一轮全表计数才确认 155,287 行**值真的是空列表**（结论没变，但那是撞对的）。**判据：`for … LIMIT 4` 式的抽样只用来看**形状**，要看**分布**必须全量计数（或等距跨层抽样）—— 与「等距抽样 ≠ 无偏抽样」是同一条规矩的两个方向。** |
| **守卫的正向夹具不能选「下一版就会被删掉」的样本** | V11.50：【词素切分】的正向夹具一开始挑的是「kaikki 词素」那批词，而 kaikki 的 `morphemes` 其实是屈折变位表 —— 下一项（②）就要把它们剔掉，那时这批夹具会**集体失效**，守卫会在改完 ② 之后突然爆红，看起来像 ② 改坏了。**判据：挑夹具前先问「这个样本的来源在下一轮改造里还站得住吗」，只挑不会被下一步改动波及的源（此处只挑 morpholex 有数据的词）。** |
| **守卫不许拿被测代码的清单当循环变量** | V11.51：守卫里写 `for t in MORPHEME_TYPES:`（被测代码的常量）逐个验「这个 type 能被渲染」。假绿检验把清单缩成 `('root',)`，循环也跟着只剩一轮 —— **suffix / prefix 从此没人再验，而守尾卫照样全绿**（守卫跟着被测代码一起变 = 自证）。改法：循环守卫**自己**的 `EXPECTED_MORPHEME_TYPES`，清单本身另用一条等值断言钉住。**判据：守卫里出现的常量，先问「改坏它时这条断言还验得出来吗」—— 与铁律 25「独立复算不许调用被测函数」是同一条的两种形状。** |
| **「X 在 Y 里」这条断言，要看整份 Y 还是那一段 Y** | V11.51：判总纲第 9 条在不在，写成 `check('ECDICT' in rule)` —— 而 `rule` 是整份总纲，第 1 条里就有 `ECDICT` 四个字母，于是第 9 条被删得一字不剩，守卫**照样绿**。假绿检验 H 项就是这么抓出来的。改成先抠出第 9 条文本（`rule[rule.find('9. **'):]`）再判断。**判据：在大字符串上做「包含」判断前，先确认这个标记在整个字符串里只出现一次；出现多次就必须先切片。** |
| **量「改之前是多少」必须在检出上一版上跑，不能在工作副本上做减法** | V11.51：本版把 `_render_morpheme_block` 改了之后，想量「改之前 120 词渲染几行」—— 工作副本上那个函数已经是新的，减出来的数是假的。改法：`git worktree add <路径> <上一版哈希>`，用 `--baseline-root` 加载**上一版模块**，两个版本的同名函数各问一遍（`importlib.util.spec_from_file_location`），脚本本身一行渲染逻辑都不抄。**判据：凡是「X → Y」这种对比数字，X 必须来自检出出来的旧代码。** |
| **报数不一定要逐词写：逐词写的成本可能大过省下的** | V11.51：剔掉 kaikki 那 81 行后，按「隐藏必须报数」在每词后面写「另排除 N 条屈折形式」→ 实测 **+3,645 字符 > 省下的 2,602**，prompt 反而更长。改在**总纲第 9 条**里一次性讲清口径（该段只列词素 / 屈折形式不出现在该段 / 要讲屈折去【补充数据】找 ECDICT），成本 **+152 字符一次性**，与词数无关。**判据：报数前先量「报数的成本 vs 被隐藏内容的价值」，逐词重复的东西放总纲里讲一次。** |
| **【词素切分】「有数据」不等于「那份数据有信息」** | V11.52：V11.51 的正向夹具 `videos` / `programme` / `tweeted` / `gives` 全都有 morpholex 记录，**但记录的内容是 `videos → video`、`tweeted → tweet`** —— 挑夹具时只看了「来源有没有数据」，没看「那份数据说的是不是废话」。V11.52 一上，这 4 个词整段变空，夹具集体失效。**判据：挑夹具除了问「来源在下一轮改造里还站得住吗」，还要问「这份数据本身是不是同义反复」—— 只看 `srcs` 里有谁，不看 `forms` 是什么，等于没看。** |
| **判据的清单要按「误伤代价」来定，不能按「命中更多」来定** | V11.52：剔平凡切分时有两个候选，在 120 词抽样上**完全等价**（都剔 54 行、都 0 误伤）。按「命中更多」应选 `startswith`（多剔 1.4%）；但它在 PIE 词根链上会剔 2,862 行，其中包含 `-acal → -ac` —— `-ac` + **派生**后缀 `-al`，不是屈折形式，剔了就是丢数据。取了只认屈折词尾的那个（剔 436 行，全是同义反复与真屈折）。**判据：两个候选命中率差不多时，比的是「误伤了什么」而不是「多剔了几个」；派生与屈折必须分开，混在一起就会静默丢真词素。** |
| **双写末辅音的尾巴要按「词尾」分别处理，别只处理最短的** | V11.52：判据第一版只处理了 `ing` / `ed` 的双写（`zipping→zip`、`wetted→wet`），漏了 `wettings → wet` —— 它先剥 `ings` 得 `wett`，再去末位才得 `wet`，而 `wettings` 不以 `ing` 结尾（`ing` 那支根本没进）。守卫 §8.0 的 `wettings → wet` 正向用例直接把它抓出来了。**判据：列「规则形态」清单时，把每种词尾都单独试一遍，别默认长词尾会被短词尾覆盖。** |
| **判「有没有字母数字」不许写正则字符区间** | V11.53：判占位符 form 的第一版写成 `[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF]`，把 `-ский`（西里尔）/ `ἀ-`（古希腊）/ `*板橋`（汉字）/ `ভোট-জলকীয়া`（孟加拉）/ `*𐌲𐌿𐍄𐌰`（哥特）共 **455 条真词素**判成了占位符 —— 它们自己是好数据，只是不在那几个 Unicode 段里。**必须用 Unicode 属性 `str.isalnum()`**（跨所有文字系统）。**判据：凡是「按字符类别过滤」数据的规则，先问一句「库里有几种文字系统」；自由度更高的形态一律用 Unicode 属性。**（与 V11.42「归一化不是通则」同源：形态规则要按源的真实面貌写。） |
| **形态规则 ≠ 白名单：白名单不会自己长** | V11.53：库里的占位符取值有 **7 种**，其中 5 种（`-'` / `-&` / `->` / `*(` / `*⏎*(*`）是写清单时谁都想不到的 —— 而 `form in ('-','?','')` 会全部放过。反过来也不该就此写一堆 if：**把观测到的形态概括成规则**（这里是「一个字母/数字都没有」），再从**非目标分布**上验它有没有误伤。**判据：先用 `Counter` 把取值全捞出来看一遍，再决定是写规则还是写清单；能概括成规则就别留清单。** |
| **「长得像垃圾」的一类数据要先分桶，别急着下刀** | V11.55：要剔「form 是英文短语」，量出来「带空白」的有 3,951 条，看着是一类。分桶之后才看见是**三种**：纯英文释义 2,638（该剔）/ **逗号串 759**（`-āx, -ācis` 是**多个真词素**，不该剔）/ **带词缀形态 554**（`*pel- (fold)` 词根是真的，不该剔）。**「含空白就剔」这条最直观的判据会连坐 876 条真词素** —— 而它在目标分布上和正确判据一样准，差别只在波及的好数据上（铁律 44 的又一次验证）。**判据：量完「有多少」之后，还要问「这些长得一样吗」；分桶之后再定判据，且每个不该剔的桶都要留一条反向夹具。** |
| **抽样观测要确认它碰得到被测对象，否则「0 变化」是假结论** | V11.55：120 词抽样（常用/中等/生僻各 40）跑完是 `0 个词渲染变了、0 字符变化` —— 因为那批抽样**一个都没碰到**这 3,075 条释义。这个数字看着像「这一版什么都没做」，其实是**观测口径空转**（跟铁律 31「守卫不许空转判绿」是同一件事）。补捞**定向样本**（全表捞出 40 个真受影响的词）才拿到真数字：段落字符 **2,642 → 1,226（−53.6%）**。**判据：抽样跑出「零变化」时，先确认样本里到底有没有目标数据；没有就换定向样本，别把空转的结果写成结论。**（V11.53 也是同一批抽样只碰到 2 个词，当时没意识到。） |
| **同一个「该静默」的理由要进同一个集合** | V11.53：V11.52 已经定了「不出词素行 ⇔ 不出详情行」，但当时只有「平凡切分」这一种理由被加进那个集合，「剔完一条都不剩」漏在外面。这次顺手统一时量了波及面才发现需要先证：**详情键只出现在 morpholex 的 68,617 行、三者同时出现、且这 68,617 行全都有至少 1 条真词素** → 推广影响面为 0。**判据：把新理由并入旧集合之前，先量「这份详情数据会不会因此消失」，别等界面上少东西才发现。** |
| **假绿检验自己的观测列也会说假话** | V11.53：`_falsify_v1126.run_checks` 的 `red_marker` 默认是「无头 harness 报红」那串字，跑后端守卫时它**永远不会出现**，打印出来的「整体报红」就恒为 `False` —— 那一列看着像在观测，其实是常量。**判据：复用驱动器时把 `red_marker` 传成被测套件自己的失败标志串（`check_ai_context` 是 `失败 `），否则又是一列空转的数字。** |
| **剥嵌套结构时「削不动」必须原样返回，不许硬截断** | V11.54：词素 form 里的 `<…>` 是嵌套的（`enm:-arie<ety:der<la:-ārius<id:adjective>>>`），得从**内往外**循环剥。但循环必须带停手条件：`gaijin` 的 form 是 `foreigner, outsider” < “non-relative`，那个 `<` 是**真的小于号**（表示「源自」），配不成对 —— 若改成硬截断（`s[:s.index('<')]`）就把一条真词源削成半句胡话。**判据：凡是「反复削直到不动」的清洗，都要显式写「削不动就原样返回」，并留一个配不成对的真样本在守卫里。** |
| **同一套符号可能是两套记法：清洗不许跨段连坐** | V11.54：剥 Wiktionary 模板标记时，测量脚本第一版把 morpholex 详情行里合法的 `<`（`切分={<pre<(sume)}`，`<` 标记前缀边界）当成了「没剥干净」，误报 5 个词（`presumed` / `irregular` / `prohibition` / `recall` / `refusal`）。尖括号在 etymology_db 是模板语法、在 morpholex 是括号记法 —— **两套记法**。**判据：清洗规则要写明作用范围（只作用于词素 form），并让观测口径跟着收窄（只看 ` 词素：` 行）；顺手在守卫里钉一条「详情行的 `<` 不许被连坐」。**（与 V11.42「同一套字母可能是两套记法」同源。） |
| **守卫钉字面写法会在代码换形状时假红** | V11.54：§7.2 / §9.4 两条断言钉的是 `m.get('type') in MORPHEME_TYPES` 与 `_usable_morph_form(m.get('form'))` 这两个**字面串**；本版把列表推导改成显式循环后字面串不再出现，守卫红了，可判据**根本没变**。**判据：源码口径类的断言要看「这个函数体里有没有用这个常量/函数」（`inspect.getsource`），别钉死表达式的写法 —— 否则守卫报的是字形不是语义，还会逼着人为了变绿去改判据。** |
| **「改坏」不能是「改没了」** | V11.54：假绿 B 要把「循环剥」改坏成「只剥一次」，第一版直接把 `while` 换成 `if` —— 循环体里的 `break` 随即跑到循环外，Python 抛 `SyntaxError`，守卫是**崩了**不是红了（退出码 1 但一条断言都没跑，预期消息当然不出现）。**判据：改坏之后先看输出里有没有正常跑完的断言；退出码非 0 且「命中预期断言=False」时，第一嫌疑是变异本身让代码崩了。**（与 V11.52「MISS 第一嫌疑是夹具不够、第二嫌疑是改坏本身是假的」同一类。） |
| **抽共用判据时先问「会不会给旧判据加上双重保护」** | V11.56：本版把 V11.55 的「token 以 `-` 首尾」抽成 `_is_affix_shape`，第一版顺手把「含 `*`」也并进去合成一层 `_is_morpheme_shape` 给两处用。结果**删掉 V11.55 的「不含 `*`」子句后渲染毫无变化** —— 循环里的共用判据已经把 `*` 盖住了，假绿 B 项当场失去鉴别力（这是**真 MISS**，不是假警报）。拆成两层（词缀层 / 词缀+PIE 层）才恢复。**判据：把两条判据抽成共用函数前，先问「被共用的那一层会不会顺带满足另一处的某个条件」；共用一层 ≠ 合并成一层。**（与 V11.52「改坏判据要拆成两个方向各红一次」同源。） |
| **测量脚本不许与假绿驱动并发跑** | V11.56：`_falsify_*` 会**改写被测源码**（改坏 → 跑守卫 → md5 还原）。本版一边跑 `_falsify_v1155.py`、一边跑 `measure_comma_forms.py --only h`，量出「41 个受影响词」，真值是 **284** —— 假绿那轮正好把源码改成了中间态。**判据：任何读源码的量测都要确认此刻没有别的进程在改那份源码；先等假绿跑完再复测。**（与铁律 11「不可复现的数字 = 负债」同源：看到与预期差一个量级的数，先怀疑测量环境。） |
| **上一版量出来的数，判据落地后会变，不许直接抄** | V11.56：V11.55 分桶时记的「逗号串 759 条」是**当时**的分母；V11.55 自己的判据落地后已经吃掉其中 **503 条**，本版重跑是 **303 条**（0.10%）。若照 759 去写断言，夹具与判据都会落空。**判据：跨版本沿用的「已知未修」卡片，开工第一件事是重跑一遍分布——上一版的数是上一版的分母。** | |
| **量「某一桶」不等于量「波及面」** | V11.57：上一版记的靶子是「含空白 618 条」，但剥注解的函数挂在渲染循环里，**对所有 form 都跑** —— 全表实测改 **514** 条，其中 **113 条根本不含空白**（`al-#etymology_2` 锚点直接粘在词缀上）。只看那一桶会把波及面**少报 22%**。**判据：新加的函数挂在循环里，量它的波及面要按「全表跑一遍它」来量，不是按「它针对的那一桶」来量。** | |
| **量「零误伤」时，判据自己可能把靶子算进误伤** | V11.57：第一版把「含任意 `(`」都算成「内嵌括号」，于是本该剥的 ` (fold)` 也被算进去 → 这一列**永远量不到 0**，看着像 67 条误伤。正确判据是「`(` 前不是空白**且这一组括号能配平**」。**判据：写「不该红的不会红」这类反面指标前，先用一个「本该被削」的样本喂进去，看它会不会被算成误伤。** | |
| **「改坏」要留住被改动的那个名字** | V11.57：假绿 A 项第一版直接删掉三行（含 `stripped = …` 的定义），后文还在用 `stripped` → `NameError`，守卫是**崩了**不是红了（退出码 1、一条断言都没跑），报 MISS 且「命中预期断言=False」。改成 `stripped = cleaned`（名字在、行为坏）才通。**判据：删行式变异先看这个变量后面还有没有人用；要改行为就改右侧表达式，别删赋值。**（铁律 52 的又一例） |
| **期待被 grep 的串不能是拼出来的** | V11.57：守卫里 `'本不该被剥的 form 被改了（%s）' % why` 的 `why` 是变量，假绿检验钉这个串等于钉空气；更糟的是 B 与 E 两刀会**一起**命中同一条消息，都显示 HIT，实际只知道「有东西被削了」，分不清哪一刀坏了。把那段拆成三段**各写字面量**才区分得开。**判据：假绿检验的期望消息必须在守卫源码里 grep 得到、且只出现一次；发现两条变异命中同一条，说明守卫报的是「出事了」而不是「哪里出事了」。** | |
| **守卫的字形断言会在代码换形状时假红** | V11.57：V11.55/56 的 `check('AIHelper._is_gloss_morph_form(cleaned)' in src)` 在本版改成 `(stripped)` 后 4 条一起红 —— 判据一个字没改，只是参数名变了。改成看函数体（`inspect.getsource(_render_morpheme_block)` 里有这个调用）。**判据：源码断言只钉「这个函数在渲染路径上被调用过」，不钉它的参数名；顺序/参数这类设计由单独一条断言钉（§13.5 的 `i_strip < i_gloss`）。**（铁律 51 的又一例） |
| **清洗规则要写明「只剥哪一对括号」** | V11.57：同一个段里括号是**两套记法** —— `*pel- (fold)` 的括号是注解（该剥），`*(s)ker-` 的 `(s)` 是 **s-mobile**、是词根拼写本身（剥了就把 54 条真词根削成 `*ker-`，`circle`/`crown`/`crest`/`corona` 全中）。判据是「这对括号**独不独立成 token**」（前后是空白或边界），不是「有没有括号」。**判据：剥某类符号的规则，先全表 `Counter` 一遍这个符号有几种出现形状，逐个决定剥不剥。**（铁律 50 / 53 的同一形状） |
| **「已知未修」清单本身会过时，动手前先量一遍它** | V11.58：V11.57 的单子写「`etymology_relations` 453,583 行 AI 看不到」，实测它**早就**被 `build_unified_index_v2.py:559` 导成 `relations` 里 `etymology_relation` 类型 **1,530,274 行**，抽 4,000 词逐词对账 **4,000/4,000 一致**。照单子直接做会去「补」一份已经有的数据。**判据：领一张卡的第一件事是跑一遍它提到的那个数 —— 清单是上一版的结论，不是这一版的证据。**（铁律 5 的清单版） | |
| **字段名是标签，不是证据** | V11.58：`language_chain` 叫「链」但**不是年代顺序**（构建脚本是首次出现去重；PIE 在首位只 48.9%、末位 3.5%、两头都不是 47.6%，15,255 条以 `English` 开头）；`pie_roots` 叫「词根」但**78.0% 的元素去掉 `*` 后是词缀形态**（`*-tōr` / `*-os` / `*-éh₂`），70.7% 的词首元素就是词缀。照原名写进 prompt 就是让 AI 说错话。**判据：把字段塞进 prompt 前，先全表量一遍它的「元素形状分布」；标签按实测写，不按字段名写。** | |
| **守卫的源码断言要抠「真实代码行」，不能只 grep 一个串** | V11.58：`check('_render_etymology_chain(etym_detail_by_source)' in src)` 与 `check('bool(chain_lines))' in src)` 两条，在**把渲染调用整个删掉**之后**依然全绿（674/674）** —— 因为那个串在**注释**里有、`bool(chain_lines))` 在【数据边界】元组里也有。改成用正则抠出「先渲染、再用返回值判标题」那**两行**、断言第二个变量名，并把改坏副本喂回去重放才通。**判据：凡 `in src` 的断言，先 grep 一遍这个串在源码里出现几次；>1 次就必须改成定位到具体那几行。**（铁律 39 / 57 的又一例） | |
| **同一批数据里「名字骗人」的地方要一起量，别只量你怀疑的那个** | V11.58：本只怀疑 `language_chain` 叫「链」不妥，顺手把 `pie_roots` / `origin_*` 一起量了才发现**三个都骗**（78% 是词缀、依赖 link 顺序）。若只改一个，另外两个会以「字段名听起来对」的姿态留在 prompt 里。**判据：改一段 prompt 的措辞时，把这一段用到的所有字段一次性过一遍「名 vs 实测」。** | |

| **「有上限」= 必须同时报 available / kept / dropped** | V11.59：`_build_citations` 每类 5 条、总 20 条，砍掉多少**一个字都不说** → AI 把「引用列表里没有」讲成「数据库里没有」。实测（300 个关系最多的词）能引用 **195,665**、只给 **5,858**、**真截断 97.0%**、**300/300 个词全被截**、**93.7% 的词至少有一个类型一条没进**。**判据：有上限就必须报数，`kept + dropped == available` 由守卫钉住；没截断时不许打空标题（V11.50）。** | |
| **「截断」与「去重」必须分两个数** | V11.59：同一段里 `seen` 去重实测吃掉 **0 条** —— `slot` 恒等于 `f"{src} / {rel_type}"`，dedup key 里已有 `(src, rel_type)`，只能抓到完全重复的行。**把 0 混进 189,807 里就是虚报损失**（铁律 38 的形态）。**判据：两种「少了」必须各有各的数。** | |
| **顺序也是要报的事实** | V11.59：每类取前 5 条是按 **`relation_type` 的字母序**（`SELECT * FROM relations WHERE word = ?` 无 `ORDER BY`，走 `idx_relations_word_type`）→ `antonym` 永远第一、`derivation` 永远第二、`synonym` 永远最后，**与信息量无关**。本版**不换顺序**（那是另一个决定），但写进了【引用边界】。**判据：取前 N 条时先 `EXPLAIN` 看它凭什么排，再决定要不要把「凭什么」写进输出。** | |
| **假绿检验的「改坏串」必须恰好出现一次** | V11.59：A 项改坏串是 12 空格的 `'truncated': dropped > 0,`，而 docstring 里有一行 **16 空格**的同一句 —— 前者是后者的**子串**，`replace(old, new, 1)` 只换了第一处 = docstring，**真代码一个字没动**，驱动器报 MISS 假绿；反向约束同款（`GUARD_RELAX` 缩进写成 4 空格、实为 10 空格），「删掉判据」一处都没删掉。**修法已进共用实现**：`run_checks` / `reverse_checks` 预检改为「`old` 必须恰好出现一次」，多次直接拒绝运行。**判据：缩进不同的同名行会互相包含（铁律 39 的变体）。** | |
| **「关掉」与「没设置」必须是两个状态，不能都叫 `None`** | V11.60：六个查询模块都是 `_DB = None` + `db_path() = _DB or _default_db()`，`None` **同时**表示「没传参数」和「传了 `off`」→ `--xxx-db off` **一直关不掉**（实测仍开着 **6/6**、显式 `set_xxx_db(None)` 真关掉 **0/6**、接口层 **4/4 关不掉**），而 7 个参数的 help 都写「设为 off 可关闭 X」。**判据：开关要三态（未设置 / 关闭 / 指定），关闭时不许返回默认值。** | |
| **「关掉之后那条路径」必须真的跑一次** | V11.60：修完之后 `db_path()` 第一次返回 `None`，六个查询入口把 `None` 喂给 `os.path.exists()` → **接口全线 500**。这条路径**从来没被走到过**（铁律 36）。**判据：只判 `db_path() is None` 不够（那是判容器不是判产物，铁律 41），守卫要真调一次查询入口。** | |
| **「被关掉」不许说成「没建」** | V11.60：reason 原本只有 `db-missing` 一种，关掉时也报它 → 界面显示「XX 库尚未构建」，**库明明在、是用户关的**，是撒谎。新增 `db-off`，判据只有 `db_switch.reason()` 一处，前端 4 个模块 + 4 处模板分支各认一次。**判据：降级原因也是一种「要报的数」，不同成因不许合并成一句。** | |
| **「配置看起来在路由」≠「它真的参与了路由」** | V11.61：`question_types` 里 4 条写成正则（`给我.*句` 之类），而判据是 `kw in question_lower` —— 配置**读起来有意图**、代码**从不执行它**，且下游直接选 `system_prompt`（6 个专用分支 + 4 组【重要提醒】），判错**不是降级，是给错指令**。⚠️ 卡片那句「永远匹配不上」**是错的**：字面打出 `.*` 就能命中（**4/4**）—— 真问题是「**意图覆盖为 0**」。**判据：配置里每一条都要能被一条真实输入命中并报出跨度；不许「第一个命中胜出」，那让「谁写在前面」而不是「谁更具体」决定答案。** | |
| **整文件切片重写前先确认三个边界** | V11.60：改 README §8.3/§8.4 时写成 `t[:i83] + NEW + t[i84:]` 的**替换**，把 §8.4 之后的 §9～§15 **一起吞掉**，文件从 1,695 行掉到 1,349 行（与 V11.59 那次 VERSION_HISTORY 丢内容是同一类事故）。**判据：切片重写后立刻断言每个小节标题还在，别只信「改完了」。** | |
| **上游「没这个字段」不许写成 `0`，先看它为什么没给** | V11.70：预热用空 prompt 打 `/api/generate`，Ollama 只回 `{"done":true,"done_reason":"load"}` —— **一个时长字段都没有**，于是 `load_duration` 取不到、`load_ms` 静默变 0（日志打出「加载 0 ms / 含往返 6120 ms」，看着像加载不要钱）。**那是 Ollama 的「只加载、不生成」捷径**，不是加载很快。改成单字 prompt + `num_predict=1` 后才有 `load_duration`（实测 6,064 ms）。同铁律 26：缺字段报 `None`，别用 `0` 冒充。 |
| **量测脚本用 `subprocess.PIPE` 起子进程，会把子进程卡死在启动 banner 上** | V11.70：`measure_cold_start.py` 第一版用 `stdout=PIPE` 起探测服务、**从不读**它 —— Windows 匿名管道只有约 4 KB，banner 一超子进程就阻塞在 `write`，**永远到不了 `app.run()`**，脚本报「180 s 内没就绪」，看着像服务坏了。**量测脚本自己制造假死**。改成输出落临时文件，失败时读文件尾部报错。 |
| **名字要从数据自身切出来，而且必须卡词边界** | V11.71：语言名写在 `expansion` 里（`<语言名> <词形>[(转写, "gloss")]`），模板里有 **23,342 个语言代码**，手写码表不可能覆盖。「按结尾切」（去掉结尾词形）只有 **36–71%** —— 带转写括号的印地语 / 意第绪语 / 哥特语 / 阿维斯陀语全废；改成「定位已知词形、它前面就是语言名」→ **98.48%**。但直接 `find(term)` 会被**短词**咬掉半个语言名（`Alemannic German` 的 `a` → `A`、`West Frisian` 的 `is` → `West Fr`），错的偏偏是最常见的 `a` / `an` / `is` / `on`。**判据：词形前一字符必须是空格；而且「反截断」白名单要排在「是已知名的前缀就拒绝」之前，否则 `German` / `Malay` / `Norwegian` 三个**真语言**被自己的守卫误杀。** |
| **守卫「崩掉」不等于守卫「生效」** | V11.71：`o['cognates']` 在解析器**合法**返回 `None` 时抛 `TypeError`、`html.index()` 在 `<script>` 被删掉时抛 `ValueError` —— 退出码都是 1，但**没有命中预期断言**，假绿驱动器只会报 MISS（等于「改坏了也没测出来」，是假绿的反面：假红）。**判据：断言前先 `ok(x is not None, …)`；找子串用 `find()` + 显式 `>= 0`，别让 `index()` 或下标替你做判断。** |
| **夹具里排最后的那条用例，可能永远跑不到** | V11.71：同源夹具里「无词形」那一条排在末尾，被 `MAX_COGNATES = 3` 截断 —— 「丢掉无词形条目」这条规则**一次都没被执行**（与 V11.70 那条假绿 B 同一类）。**判据：会被上限截断的夹具，每条用例都要放在「不会被截掉」的位置；或者直接断言「本轮跑了几条」。** |
| **「关掉」被下游的默认回退接回去，就成了半关 + 谎报** | V11.72：`--wordfreq-db off` 之后主接口确实关了（`zipf.db_path()` 是 `None`），但词族 `/api/word-family/status` 仍报 `zipf_available: true` + `zipf_words: 289023` —— 因为 `zpath = _ZIPF_DB or _default_zipf_db()` 把「关闭」变回了默认路径。同一个毛病三处（`/status` / `_zipf_map` / `_make_signals`）。**判据：判了「配置关了」不算完，要判「关掉之后接口与产物还说不说它有数据」；把 `path=None` 往下传更危险 —— 查询层会回落到它自己的默认库。** |
| **三态里 `None` 不是「关闭」，是「恢复默认」** | V11.72：量测脚本拿 `set_db_path(None)` 当「关闭」去测，于是打开的是**默认库** `data/vocab_user.db` —— 真写进去一条探针用户（已删）。同一天还踩了反向的：把 `_FAMILY_DB` 写成 `DbPath(None)`，于是「命令行没传」= 「关闭」，词族默认被关掉（启动日志从「已启用 7/7」掉到 6/7 才发现）。**判据：`None`/`OFF`/路径三条边各写一条断言，「没传」的历史语义要单独确认（不少开关的旧语义正是「用默认」）。** |
| **判「崩」是 `== 500`，不是 `>= 500`** | V11.72：量测把 5xx 全算成「崩了」，于是修完之后 4 条 **503** （带 `reason: db-off` 的正常降级）也被算成崩 —— **修好的版本看起来比修前更糟**，是假红。**判据：先说清「要的样子」是哪个状态码（降级 503 是产物），再写比较符。** |
| **改坏检验会真的建出一个叫 `off` 的库** | V11.72：把 `DbPath.path()` 的关闭分支改坏后，`path()` 返回字符串 `'off'`，`sqlite3.connect('off')` 就在**工作目录建了一个 45 KB 的 `off` 文件**（完整的 `vocab_users` / `vocab_decks` 表）。这类缺陷**不报错、只是悄悄换个地方写**。**判据：跑完假绿检验先看 `git status` 有没有陌生文件。** |
| **从文件名推出来的标签，先量佐证率再上界面** | V11.73：程度级阶的文件名 `XXbig-little` / `big-littleXX` 看着能推出「这一极」，**187 条全部**都能这么推 —— 但极词**真在链里**的只有 **139 条（74.3%）**（`XXcomprehensive-incomprehensive` 的成员是 `thorough / complete / …`）。而且极词位置也不固定（0 档 48 / 末档 45 / 中间 46）。**判据：推得出来 ≠ 可以展示；分界线是「有没有找到佐证」，不是「推理通不通」。界面上改说数据本身给的「链的两端」。（铁律 52）** |
| **「改常数」不是缺陷，缺陷是「写了上限但不执行」** | V11.73：假绿第一版把 `CHAIN_LIMIT` 3→5 当改坏项，结果 **MISS** —— 因为守卫**故意不硬编码**这个数（读模块常量）。这恰恰说明「判据不抄第二份」是对的；真缺陷要挑「代码不按它自己说的做」（摘掉 `LIMIT` 子句）。**判据：写改坏项之前先问「这是缺陷还是调参」。** |
| **判「有序」只取前 N 条，会在前 N 条恰好相等时空转** | V11.73：「排序降序 → 升序」这条改坏项一开始 **MISS**：`get_chains('fine')` 默认只回 3 条，而那 3 条档位数**恰好相同**，升序降序都对得上 —— 判据完全空转（红的是别处）。改成 `limit=50` 取全部 9 条再判方向才抓住。**判据：判单调性/唯一性时，样本必须覆盖「能区分两种假设」的那部分。** |
| **契约检查会拦「顺手多调一个 ctx 方法」** | V11.73：新模块第一版调了 `ctx.switchTab('word')`，`check_ctx_contract.py` 立刻报「新增依赖 switchTab（提供者 ai-module.js）」—— 而这一块只出现在词条页，用户本来就站在 word 页，那行本来就不需要。**判据：新模块只读它真正需要的 hub 点；`hub_baseline` 变化要人工复核再 `--freeze`。** |
| **按标题切文档，切完必须复核标题集合** | V11.73：README §8.3～§8.6 要整体往前滚一格（新增当前版、删最老一节）。V11.60 就是在这类「切片重写」上把 §9～§15 一起吞掉过（1,695 → 1,349 行）。**判据：不按索引切、按**标题文本**切；切完比对「所有 `##` 与 §8 之外的 `###` 标题一个不少」，并且 `### 8.x` 必须正好是预期那 6 个。** |
| **「已知未修」清单只记「当时没做」，不记「现在没做」** | 2026-10-20：V11.73 收尾时照着 HANDOFF 里一行「**已知未修（本版没动）**：… `detect_question_type` 4 条死正则」转述成「清单第 ⑦ 项还没做」—— 而 ⑦ 早在 **V11.61** 就修完了，同一天的复核条目里还写着「⑦ 是过期条目」。历史行是**当时的快照**、且日志 append-only 不许回改，于是这个错会一直在原文里躺着等人再读一遍。**判据：① 读「未做完」先看状态区，不看日志里的历史行；② 动手前用脚本把那个数重问一次（`tests/measure_dead_regex.py` 现在能直接回答「还有没有死正则」）；③ 报给用户的「下一项」只能来自状态区或刚跑出来的数。** |
| **守卫里写死字面量 = 测脚本，不测配置** | V11.74：§11.6 第一版把 `r'does .+ mean[^\w]*$'` **抄进脚本**再用它 `re.search`，于是把生产配置改成不带 `$` 时这条断言**照样绿** —— 它证明的是「脚本里那个字符串能匹配」，与生产配置无关。同一版还有第二个近亲错误：按 `'mean' in p.pattern` 找「那条正则」，而 `meaning` 里也有 `mean` → 命中 2 条、误报。**判据：断言的对象必须从被测对象里**取**（`helper._question_patterns`），不许在脚本里重抄；按名字找条目要按**结构**（含元字符）而不是按子串。** |
| **改坏项被「别的断言」抢先红了，等于没验证到它** | V11.74：假绿 C 项（去掉 `$` 锚定）第一版报 **MISS**，而失败清单里明明有红 —— 红的是 §4.4（元字符集合对不上），§11.8 一个字没说。改正则必然也动集合钉，于是集合钉**永远抢在行为断言前面**。改法：C 项**同时**把 `EXPECTED_META` 那一项也改成不带锚的样子，让 §4.4 闭嘴，只剩行为断言能抓。**判据：一条改坏项要证明的是「某条断言」的效力，那就得先让**其它**断言全绿；只要求「退出码非 0」会把「红在无关断言」当成通过。** |
| **形状钉用松上界（`≤ N`）防不住「偷偷多一条」** | V11.74：`§4.4 含正则元字符的条目 ≤ 4 条` 挂了十几个版本，它只防「表变成正则汤」，不防「第 5 条正则悄悄进来」—— 而每多一条 `.*` 类正则都可能靠**跨度**吃掉别的类型（本版就是量这个才放弃裸词 `mean`）。改成**精确集合**（正好这 5 条，多一条少一条都红）。代价是等价改写（`derivative[s]? of`）也会红，需要**故意**改 `EXPECTED_META` —— 这是好事：形状改动本来就该是一次明确动作。**判据：形状类断言的能量是「钉住具体值」，不是「钉住上界」。** |
| **批量跑「会写回源码」的脚本，被打断就把改坏留在生产代码里** | V11.75：把几个 `_falsify_*.py` 放进 `for f in ...; do ...; done` 批量跑，跑到 `_falsify_v1161.py` 时被 SIGTERM 杀掉 —— 它正处在「**已改坏、还没还原**」的窗口，于是 `if span > best_span` 被留成了「第一个命中胜出」，**此后所有量测都错**（`what does the history of this word` 被判成 `etymology_story`）。**`SIGTERM` 默认立刻终止，`finally` 不会跑**。三条办法：① 这类脚本**一个一个跑**；② 批量前后各记一次 md5 并逐字比对；③ 脚本里装 `signal.signal(SIGTERM/SIGINT, restore_then_exit)`（V11.75 起的 `_falsify_v1175.py` 有）。**判据：跑完任何「会写回源码」的脚本，`git diff --stat` 必须只剩你打算改的那些文件。** |
| **量测脚本把「改动前」当基线，实现一改它就全红** | V11.75：`measure_question_type_gaps.py`（V11.74 写的）§1.1 断言「两个洞仍是 `general`」。洞修好之后它立刻 4 项失败 —— 看着像「改坏了」，其实是**脚本里的基线过期**。修法不是删脚本，也不是抄一份旧表进去（V11.74 的教训：抄进脚本就是测脚本），而是 **基线 = 现表减去本版加的那几条**（`strip_kw(h.question_types, APPLIED)`），并断言「现表条数 = 基线 + 本版条数」。**判据：测量脚本要能回答「加之前是什么样」，就得从活的配置里反推，而不是假设「现在还是加之前」。** |
| **改文档里带框线 / 制表符的行，别整行 replace** | V11.75：订正 README 目录树里的「21 个模块」时，把整行当 old 传进去，heredoc 里的框线字符 `└──` 被编成了 3 个 `U+FFFD` —— 数字改对了，**框线被改坏了**，`git diff` 里一眼能看出来但容易被忽略。**只替换要改的那几个字**（`21 个模块` → `23 个模块`），改完用 Python 查一遍 `U+FFFD` 计数（必须为 0）。**判据：文档改动也要看 diff，不只看「断言通过」。** |
| **回归在跑的时候改源码，`inspect.getsource` 会切错块** | V11.75：后台跑 36 套回归（第一套 `check_ai_context` 要跑 10 分钟），顺手给 `ai_helper.py` 补了 4 行注释 —— 这 4 行在 `_render_morpheme_block` **之前**，于是 `inspect.getsource()` 按 `co_firstlineno` 切出来的块整体前移 4 行，**12 条源码形状断言全红**（「渲染前没调 _usable_morph_form」「剥注解必须排在…之前（现在是 -1 / -1）」），看着像把渲染器改坏了。单独重跑：**725/725 全过**。**判据：任何「读源码」的守卫都假定文件在它运行期间不变；要么别在回归跑的时候动源码，要么只信「同一时刻只跑一件事」的那次结果。** |
| **守卫生成时把注释/docstring 当代码，自己把自己打红** | V11.76：`check_startup_guards.py` 第一版 §3.3/§3.4/§5.4 直接在源码文本里找子串 —— `get_db()` 的**文档**里写着「不再由 `sqlite3.connect` 的 create 模式静默造空库」，于是它「含有 sqlite3.connect」，判 FAIL；`setup_logging` 的 docstring 里写了 `setup_logging(log_dir='logs')` 的例子，§5.4 同样被打红。**过滤 `#` 开头的行不够** —— docstring 不在行首。两条改法：① 要断言「**没有这种调用**」就用 `ast` 找 `ast.Call`（`sqlite3.connect(...)` 的参数还能顺手取出来）；② 要断言「**没有使用某个参数/字面量**」先 `tokenize` 把 STRING/COMMENT 抹成空格。**判据：守卫红了的第一反应不该是改代码，而是问「它测的是代码还是我的注释」。** |
| **`rm` 进的是回收站，删完 `df` 一点不变** | V11.76：删掉 3.76 GiB 的旧主库后 `df` 仍显示 186G/15G、`ls` 已经看不到文件 —— 看着像「删除挂起、句柄没放」，实际是 `F:\$RECYCLE.BIN` 多了 **4.0 G**（这台机器上 `rm` 走回收站）。判据：`du -sh "/f/$RECYCLE.BIN"`（删前删后各看一次）。要真占回空间必须**显式清条目**：`$I` 元数据 + `$R` 载荷成对删 —— v2 格式的原始路径从**偏移 28** 起（24..28 是字符数，从 24 起会多出一个乱码前缀）；且 **MSYS 会把命令行里的反斜杠对改写成 `//`**，所以 Python 里写 `F:\\x\\y` 字面量去比较永远 False（`want0` 被打成 `F://x//y`）→ 用 `chr(92)` 拼路径。**顺带**：回收站里翻出过 `data/sources/wordnet/CodeBuddy-*.exe`（164 MB 的安装包被下载进了数据目录）与那批 0 字节中文名散落文件 —— **垃圾文件不会干扰代码运行，但会让真信号（0 字节库）混在噪音里**。 |
| **测试夹具自己踩被测逻辑的坑** | V11.77：`check_paths.py` §5 要验「目标库已存在时**不覆盖**」，写成「先 `paths.user_db('x', legacy=老库)` 再看是不是 1 行」—— 可 `user_db()` 本身就是**接管入口**，它先把老库搬过来（3 行、连表都建好了），于是紧接着的 `CREATE TABLE t` 直接 `OperationalError: table t already exists`。**判据：验「不覆盖」必须先手工把目标建好，再调被测函数**；凡是被测函数**自己会创建目标**，夹具里「先调它再改它」的顺序一律是错的。顺带一条：这类异常会被 `main()` 的 `except Exception` 兜成「这一节抛异常 = 红」，**红得对但红错了地方** —— 看到「抛异常」先怀疑夹具，别急着改生产代码。 |
| **守卫自己会写用户目录** | V11.77：`check_paths.py` 用 `ETYMOLOGY_USER_DIR` 把整棵用户目录改到临时目录，而且**必须在 `import web_api` 之前**设好 —— `web_api` 在 import 期就算 `DEFAULT_LOG_DIR = paths.log_dir()`，`vocab_sync._default_db()` 还会真的**复制**老库。顺序反了，跑一次守卫就等于**改一次真实用户数据**（而且当时看不出来：临时目录里什么都有，真实目录里悄悄多了两个库）。**判据：任何会触及可写目录的守卫，第一件事是改道，第二件事才是 import。** |
| **打印 `FAIL` 却不改退出码 = 假绿** | 2026-10-20：`measure_dead_regex.py` 第一版 `ok()` 只 `print` 不累计，三条改坏全部**红着退出 0** —— 人眼看是红的、`&&` 链和 CI 看是绿的。改坏检验当时还报了 3 个 MISS，第一嫌疑差点被归到「改坏没落上」。**判据：带断言的脚本一律 `sys.exit(0/1)`；改坏检验要同时判「退出码非 0」**和**「命中预期断言」两件事，只判其一都会放过它。** |
| **`None` = 「没传」是优先级的唯一判别式，别给 argparse 一个「善意默认值」** | V11.78：`--ai` 系列 7 个参数的优先级是 **CLI > `ai.json` > 默认**，判别式必须是 `None`。只要有一个参数留了非 `None` 的 `default`（比如 `--ai-model` 写 `'qwen2.5'`），**文件里设的模型每次重启都被悄悄冲掉**，不报错、日志也看不出来。假绿 A 就是打这个，但第一版**0 红** —— 因为变异打在 §2.3 那个只跑 `apply_cli(obj)` 的单元断言上，**它根本不看 argparse 的 default**。补了 §2.11/§2.12 两个**真起进程**的断言才有杀伤力。**判据：凡是「不传就用默认」的语义，验证必须走一次真的 `parse_args()`。** |
| **bash heredoc 会吃掉反斜杠，补丁脚本先落文件再跑** | V11.78：用 heredoc 内联 python 补丁，`":\n"` 里的 `\n` 被 shell 处理掉 → 七个替换全变成 `:/n` → `SyntaxError: invalid syntax`，报错位置和真因完全无关。**判据：带转义的脚本一律先 `Write` 成文件再执行；heredoc 只用来跑不带转义的一行命令。** |
| **守卫扫源码会咬到它自己的 docstring** | V11.78：`check_ai_modes` §8.3/§8.6 判「不许出现 vendor URL / `/api/chat` 字面量」，第一版纯子串扫描把**我自己写的模块 docstring** 扫了进来（文档里合法地提到 `deepseek` / `moonshot` / `/api/chat`），于是刚写完就红。改法：用 `ast` 收集 docstring 起始行，再拿 `tokenize` 的 STRING token 过滤掉。**判据：判「代码里有没有 X」必须区分 名字引用 / 调用 / 字符串三种形态（`ast` 各走各的），注释与 docstring 天然不算。** |
| **同一个字面量出现第二个含义时，改生产代码，别改松守卫** | V11.78：`'off'` 从此既是 `--xxx-db off`（关掉一个库）也是 `--ai off`（没有模型），而 `check_db_switch.py` 有条 AST 规则「除 `db_switch.py` 外不许出现 `== 'off'` 字面量」。看起来非改松不可 —— 但松一格，第八处手抄就会进来。**改法是给 AI 侧造名字**（`MODE_OFF` / `OffProvider.name` / `REASON_OFF`），让规则保持锋利。**判据：守卫要求改代码形状时，先问「能不能换个写法绕开」，再问「这条规则是不是本来就不该这么严」。** |
| **被测接口变了，该改的是桩，不是生产代码** | V11.78：`start_warmup()` 开始读 `AI_HELPER.chain`（判「有没有配本地模型」），`check_warmup.py` 的 `FakeHelper` 只有 `translate()` → 直接崩。同一批还有 5 个翻译守卫挂了 `'StubAI' object has no attribute 'ai_block'` —— 那边**不能**补桩（桩是各个守卫自己写的，改动面太大），正确做法是 `web_api` 侧加 `_ai_available()` / `_ai_model()` / `_ai_block()` 三个鸭子类型包装，缺方法就给保守默认。**判据：桩挂了先分清「接口真的变了」还是「生产代码依赖了一个它本不该依赖的方法」——前者补桩，后者加包装。** |
| **「文件里有 `password`」≠「Key 输入框是 password」** | V11.79：`check_ai_settings_frontend.py` §5 第一版查**整个** `index.html` 里有没有 `type="password"`，于是假绿 J（把 Key 输入框改成 `type="text"`）**守卫照样绿** —— 云同步面板里还有一个 password 输入框顶着。改成 `_key_input_tag()` 先**定位到 `v-model="aiSettings.apiKey"` 的那一个标签**（`rfind('<input', 0, hit)` + `find('>', hit)`），再对它查三个属性（存在 / `type="password"` / `autocomplete="off"`）。**判据：断言「某个元素具有某属性」时，必须先把这个元素切出来；整文件子串匹配只证明了「这个文件里存在这样的标签」。** |
| **前端源码级守卫必须自己区分注释与字符串** | V11.79：出站目标 / Key 不持久化 / 掩码为常量这三件事**运行时观察不到**（「禁止直连第三方」在正常路径上根本不会触发），只能钉源码。为此手写 `strip_js_comments()`（状态机：**保留字符串内容**、只认字符串外的 `//` 与 `/* */`）与 `call_args()`（括号配平取第一个实参，能穿过 `fetch(API_BASE + '/api/x/' + encodeURIComponent(w))`）。本仓库已被「守卫读到自己注释」咬过三次。**判据：扫源码前先剥注释；JS 没有 `ast` 可用时宁可手写状态机，也不要 `re.sub(r'//.*')` —— 它会把 `'https://…'` 砍掉半行。** |
| **断言「不该发」之前先看它该不该发** | V11.79：无头 §35.4 断言「本地字段没变时不许出现在 POST body 里」，结果**自己红了** —— 表单里本地 `base` / `model` **本来就是非空的**，发出去是对的；真正会 400 的是**空的在线字段**。改成只断言「在线留空 → body 里没有 `online`」+ 「本地不许发空 `model`」。**判据：断言失败时先问「这是缺陷还是我的期望写错了」，别急着改生产代码去迁就一条想当然的断言。** |
| **`.iss` 的续行不能以 `#` 开头** | V11.80：`MsgBox('…' + #13#10 +` 折行后第二行以 `#13#10` 起头，ISPP 把行首 `#` 当预处理器指令 → `Unknown preprocessor directive.X`，**报的还是折行后那一行**，看着像语法没问题的地方。判据：`grep -n "^[[:space:]]*#" *.iss`，除 `#define/#if/#error` 外必须为空；**`.iss` 还必须 UTF-8 带 BOM**（不带则按 ANSI 读，中文乱码且不一定报错）。 |
| **扫 `git ls-files` 的守卫，假绿检验必须改在「已纳管」文件上** | V11.80：给 `check_secrets.py` 做假绿，把 `C:\Users\<用户名>` 追加到**还没 `git add` 的** `requirements.txt`，守卫照样绿 —— 差点误判成"断言恒真"。换成已纳管的 `docs/ai_usage.md` 才红。判据：**先问"这个守卫的数据源看得见我改的文件吗"**，再问"断言对不对"。 |

**已修（V11.31）**：两块换成 `node.hovering` / `edge.hovering` + `mouseover`/`mouseout` 切 class；`tooltip` 用无依赖 HTML div（`renderedPosition` 定位）；`cursor` 改容器元素的 `style.cursor`。实测：样式类告警 5 → 0，边三态回到 1.2/0.35、2.5/1、1.2/0.1。⚠️ 顺带发现同一类的另一处潜伏：`ctx.cy.on('mouseleave', …)` 里的 `mouseleave` **不是** cytoscape 事件（bundle 里 0 次）—— 那段鱼眼复位**从来没触发过**，改用容器上的 DOM `mouseleave`。⚠️ 还有两个自己踩的坑：① 节点悬停的 `z-index` 必须**高于中心词的 9999**（cytoscape 同特异度时**后写的规则整体获胜**，写 1000 会把中心词压下去）；② **边没有 `position()`**（只有 `midpoint()`），定位拿不到就直接 `return` 会把提示内容一起吞掉 —— 文案要先写。**守卫（否则下次谁再写个 `:hover` 还是没人知道）**：无头回归新增**第 20 节**，把真实传给 `cytoscape()` 的样式表逐条比对属性名 + 伪类白名单（白名单由 `tests/extract_cy_style_whitelist.py` 从同一版本 bundle 提取，CDN 版本一变就报错提醒重提）；`tests/_falsify_v1131.py` 用 6 项（含 3 项反向约束）证明它真的会红。 |

---

## 7. 三方分工

| 谁 | 擅长 | 典型任务 |
|---|---|---|
| **WorkBuddy（对话侧）** | 跨文件分析、文档、路线图、一次性生成完整新模块、跑脚本批量回归 | 挖 V10 丢失的功能、写版本历史、新建 report-module |
| **VS Code + CodeBuddy** | 浏览器实机验证、UI 细节微调、逐文件 Keep/Undo、终端跑服务看实时日志 | 曲线/测验/报告真渲染验证、间距颜色调整 |
| **你（人）** | 决策、验收 | 选路线、点确认 |

**能力前提**：领任务前先确认自己有没有完成任务所需的工具（浏览器 / 终端 / 网络等）。
**没有就别领**，并在卡片里写明"需要 XX 工具"。谎报完成比不做更糟 ——
2026-10-16 CodeBuddy 因为诚实声明"本会话没有浏览器工具"，才没把 T1 谎报成完成。

**新项目复用这套机制**：`python tools/init_collab.py --target <仓库> --name "<项目名>" --branch <分支>`
会一键生成 AGENTS.md 与 docs/HANDOFF.md 骨架（已包含本文所有踩过的坑），默认不覆盖已有文件。

**协作介质是仓库文件，不是聊天记录。** 详见 `docs/HANDOFF.md`。
