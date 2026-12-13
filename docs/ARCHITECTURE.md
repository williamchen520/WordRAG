# ARCHITECTURE.md —— 本仓库的显式架构（写给 AI 读，不是写给人看）

> **这份文档的目的**：把架构从"在脑子里、在代码里"提炼成 AI 能直接读的约束，
> 让 AI 不必靠猜。每一条都是从真实事故里沉淀的，不是理想化的设计。
>
> **读它的时机**：开工读一次（配合 `AGENTS.md`）；**要新增模块 / 蓝图 / 数据流之前必读**。
>
> **为什么不用架构软件**：AI 读不了 UML 图。画成图给人看是次要的，
> 把调度逻辑 / 数据流 / 约束写成仓库里的真实文件才是 AI 需要的。
> 本文档就是那个文件。

---

## 1. 基本盘

- **规模**：约 **13.5 万行**（frontend 24,170 = js 13,569 + css 6,976 + html 3,625 /
  data_processing 12,936 / web_service 19,240 / tests 73,354 / morpheme_processing 1,959 /
  tools 3,470 = **136,029**；`frontend/vue_latest/vendor/` 是第三方固定副本，**不计入**）
  （2026-11-26 V11.134 实测：**136,029** —— 代码审核修复：① 数据重建两个污染源（OEWN 词级指针的 source 半段、kaikki 语言正则 63.6% 丢失）；② 后端图谱参数/上限、连接 `finally`、`--ai-key` 不落盘、坏输入 400、`request_stats` 加锁；③ SDD 契约 diff / 磁盘审计 / `allow_exec` 补齐；④ 前端翻译换词票据、例句与关系筛选空态；新增 `tests/check_data_scripts.py` 与 7 条 SDD 回归。`APP_VERSION` = `API_VERSION` = V11.134（第九十七次同步）。）
  （2026-11-25 V11.133 实测：**134,310** —— ① 守卫的**结论出口**补上最后一个环：S5 只审「有 `__main__` 块」的 66 个，2 个走**模块级** `sys.exit(...)` 的守卫（`check_us_syllables` / `check_version_sync`）一个判据都没有 —— 写成 `print` 跑到文件末尾就是 rc=0，`sys.exit(0)` 更糟（判据红成一片也是 rc=0）；`check_skip_contract` 新增 **S6**（两种出口必须占一个）/ **S7**（顶层出口的实参不许是常量；`if FAIL: sys.exit(1)` 这类早退也要判红 —— 成功路径跑到文件末尾、退出码恒为 0），判据抽成纯函数 `classify()` 只为让「两种出口都没有」那条分支能被自测喂到（仓库里一个实例都没有）；靶子 4 → **6 前向 + 1 反向全 HIT**。② 还掉一条 known debt：`collocation._RE_CACHE`（模块级无上限 dict）→ `functools.lru_cache(maxsize=1024)`，接口零变化，`API_VERSION` 因此仍停在 V11.126；`check_concurrency` 撤掉登记项、新增 **§1b** 专抓 `functools.cache` / `lru_cache(maxsize=None)`（状态在装饰器闭包里，§1 的普查看不见 = 看不见的无界缓存），§3 后置断言改读 `cache_info()`；靶子 4 → **5 前向 + 1 反向全 HIT**。
  （2026-11-25 V11.132 实测：**134,001** —— ① 22 个守卫缺主库时不再崩：`tests/_needs.py`（`main_db` / `data_file` / `data_files` / `module`）是唯一判据实现，15 个早退 rc=2、4 个跑完再 rc=2（`paths` 36 项 / `data_pack` 56 项 / `startup_guards` 32 项 / `ai_modes` 78 项保留）；② 顺带查出裸 `main()` 会丢掉 `return 2`（3 处），`check_skip_contract` 加 S5；③ 新增 `check_concurrency.py`：递归普查模块级可变全局（抓到 `ai/providers.py::_PROBE_CACHE` 与 `routes/translate.py::_TM_DOWN_WARNED`）+ `atomic-keys` / `read-only-after-init` / `locked` 三套判据 + 8 线程压测。
  （2026-11-25 V11.131 实测：**133,052** —— `feature/morphology-databases` 分支：① 分类器三条判据会撒谎（traceback 在中间 ≠ 崩了 / 6 个守卫用 `x` 打失败项 / rc=2 能掩护真红）；② `check_translate_ledger` §7 因为钉死 `web_api.py` 整节静默失效；③ 数据依赖的红改判 SKIP + rc=2；④ 新增 `check_skip_contract.py`；+507 全在 `tests/`，`web_service/` 与前端一行未改，`API_VERSION` 仍停在 V11.126）
  （2026-11-25 V11.130 实测：**132,545** —— `feature/morphology-databases` 分支：① 7 个 JS 守卫从 V11.128 起崩在加载期（`utils.js` 的 `Vue.ref` 在 IIFE 里立即执行，沙盒只有 `{window, console}`）—— 桩有 5 份、谁也不校验谁，合并成 `_vue_stub.js` + `_js_sandbox.js` 后 207 项断言复活；② 靶子的「改坏→跑→改回」缺 try/finally（`_falsify_graph_full` 把 `fullNetworkMaxDepth` 永久留在 3），6 个还把 CRLF 冲成 LF → 统一到 `_falsify_io`（原始字节还原 + AnchorMissing + atexit/SIGTERM + verify_restored）；③ 新增 `check_js_guard_boot.py` / `check_falsify_hygiene.py`；④ 顺手做完三条：`_falsify_v1175` 5 个锚点重定位（7/7）、`check_ecdict` 缺库改 rc=2（原来 rc=1 却一条理由都不打）、新增 `run_all_guards.py`（PASS/SKIP/FAIL/CRASH/**LIE**/TIMEOUT 六类，LIE = 退出码 0 却打了 `✗`）。+1,040 全在 `tests/`；前端 js 与 `web_service/` 一行未改，`API_VERSION` 仍停在 V11.126）
  （2026-11-25 V11.129 实测：**131,505** —— `feature/morphology-databases` 分支：① 五个 `xxxMatchesWord` 接到渲染上（门只罩内容与空态，error 留门外前方）；② 删掉 **68 处**从来没生效过的 `font-size`（被全局 14px !important 压掉）；③ 修 `template_tags()` 撇号缺陷（标签 854 → 2,825；类名集合碰巧不变，坏的是类名→宿主映射）。+442：前端 **−47**（css −62 / html +15）/ tests **+489**；`web_service/` 一行未改，`API_VERSION` 仍停在 V11.126）
  （2026-11-25 V11.128 实测：**131,063** —— `feature/morphology-databases` 分支：前端四项细节优化（按钮自足样式 / 键盘可达性 / 模板 O(N) 改 computed / HTTP 收口到 api.js）。+736：前端 **+181**（js +140 / css +38 / html +3）/ tests **+555**；`web_service/` 一行未改，`API_VERSION` 仍停在 V11.126）
  （2026-11-25 V11.127 实测：**130,327** —— `feature/morphology-databases` 分支：前端换词竞态修复（请求票据）。+238：前端 **+79**（`utils.js` `createSeqTicket` + 主查询与 8 个加载器验票）/ tests **+159**（无头 §39 + `_falsify_word_race.py`）；`web_service/` 一行未改，`API_VERSION` 仍停在 V11.126；`check_consent_gate.js` 的增行同样**不计入**）
  （2026-11-25 V11.126 实测：**130,089** —— `feature/morphology-databases` 分支：三档⑧ 形近/音近易混词。+1,500：web_service **+588**（`confusables.py` 新增 + `us_pron.phoneme_skel` / `norm_word` + `routes/word.py` 两条路由）/ tests **+530**（`check_confusables.py` + `_falsify_confusables.py` + 无头 §38 + 冒烟 3 条新用例）/ 前端 **+382**（`confusables-module.js` + `index.html` 易混词块 + `style.css`）；`check_consent_gate.js` 的增行同样**不计入**）
  （2026-11-25 V11.125 实测：**128,589** —— `feature/morphology-databases` 分支：三档⑦ AI 词源叙事。+700：web_service **+91**（`AIHelper.etymology_story` 复用 `build_context` 的 `etymology_story` 分支 + `routes/ai_routes.py` `/api/etymology/story` 路由 + `web_api.py` 请求统计）/ tests **+358**（`check_etymology_story.py` + `_falsify_etymology_story.py`）/ 前端 **+251**（`etymology-story-module.js` + `index.html` 词源故事块 + `style.css`）；`check_consent_gate.js` 的增行同样**不计入**）
  （2026-11-25 V11.123 实测：**127,035** —— `feature/morphology-databases` 分支：二档⑥ 发音音节着色。+641：web_service **+82**（`us_pron.py` 把 `ipa_of` 内部的音节边界抽成 `syllables_of` / `_syllable_starts`，`get_word` 每个 reading 加 `syllables`）/ tests **+457**（`check_us_syllables.py` + `_falsify_us_syllables.py` + 无头 §29.10~13）/ 前端 **+102**（`uspron-module.js` 音节 computed + `index.html` 音节条 + `style.css` 三档着色）；`check_consent_gate.js` 的增行同样**不计入**（`tests/` 只统计 `.py`，与历次同口径））
  （2026-11-25 V11.122 实测：**126,394** —— `feature/morphology-databases` 分支：词汇智能体一档（词族树 + 语义最短路径 `query_shortest_path` + 词源「涉及语言」条带 `build_etymology_chain`）。+1,220：web_service **+244**（`query_graph.py` BFS + `etymology_origin.py` 链装配 + `routes/graph.py` 路由）/ tests **+613**（`check_shortest_path.py` + `_falsify_shortest_path.py` + `check_etymology_chain.py` + `_falsify_etymology_chain.py` + 夹具冒烟增例）/ 前端 **+363**（`path-module.js` + `origin-module.js` 词源条带 + `app.js`/`index.html`/`style.css` 接线）；`check_consent_gate.js` 的增行同样**不计入**（`tests/` 只统计 `.py`，与历次同口径））
  （2026-10-23 V11.118 实测：**116,002** —— +684：`relation_label.py` **+115**（新模块）/ `web_api.py` **+44**（两条查询路径各一处清洗 + 去重）/ tests **+525**（`measure_relation_labels.py` 231 + `check_relation_label.py` 186 + `_falsify_relation_label.py` 108））；V11.117 当时（**115,318** —— +19：`graph-module.js` **+12**（`radialFittedWord` + 「只在中心词变化时 fit」）/ `check_radial_graph.js` **+7**（§A7 九项 / §B 三项 / 假 cy 的 zoom·pan·fit 计数；`_falsify_radial.py` 的 C12 也在行数内））
  （2026-10-23 V11.116 实测：**115,299** —— **−567**：`radial-state.js` **−439**（两级状态机整份删除）/ `radial-layout.js` **−166**（两级布局砍掉）/ `radial-categories.js` **+124**（抽出真正在用的部分）/ tests **−86**（`check_radial_state.js` / `check_radial_layout.js` / `_falsify_radial_layout.py` 删除，`check_radial_categories.js` 新增））
  （2026-10-23 V11.115 实测：**115,866** —— +53：tests **+28**（`check_radial_tree.js` 20 → 24 项，新增 §10 真实宽度形态 + 假绿 3 个 D 组变异）/ `radial-layout.js` **+25**（按各自宽度累加容量 / 扇区权重改弧长需求 / 环距收紧））
  （2026-10-23 V11.114 实测：**115,813** —— +92：tests **+52**（`check_radial_graph.js` 39 → 64 项 + 假绿 5 个新变异 + `check_wordnet_field_map.py` 的中文名表改从 constants.js 解析）/ `graph-module.js` 与 `index.html` 净 **+40**（统计口径 + `relation` 字段 + 顶栏模板））
  （2026-10-23 V11.113 实测：**115,721** —— +100：`style.css` **+52**（滚动提示条 / 可见滚动条 / `min-height:0`）/ `consent-module.js` 与 `constants.js` 净 **+39** / `index.html` **+20** / tests **−5**（`radial-demo.html` 重写净 −11，`check_radial_demo.js` 在行数口径外））
  （2026-10-23 V11.112 实测：**115,621** —— +419：`radial-layout.js` 与 `radial-state.js` 净 **+270**（三级布局 `computeRadialTreeLayout` + 类别构建 `buildRadialCategories`）/ `graph-module.js` **+143**（径向建元素 + 两类边 + 方框折叠）/ html **+2** / tests **+4**；`check_radial_tree.js` 与 `check_radial_graph.js` 在行数口径外）
  （2026-10-23 V11.111 实测：**115,202** —— +319：`graph-module.js` 与 `app.js` 净 **+110**（径向分支与三个 ref）/ `radial-state.js` **+65**（唯一分组实现 + 节点入口）/ `_falsify_radial_state.py` **+54** / `index.html` **+30** / `style.css` **+29** / `app.js` 其余见各文件（`check_radial_graph.js` 在行数口径外））
  （2026-10-23 V11.110 实测：**114,883** —— +521：`radial-state.js` **+265**（纯函数状态机）/ `_falsify_radial_state.py` **+165**（两层假绿）/ `radial-demo.html` **+91**（只读原型 → 可点）（两个 `check_radial_*.js` 在行数口径外））
  （2026-10-23 V11.109 实测：**114,362** —— +87：`graph-module.js` **+74** 长宽比反解 / `constants.js` **+1** / `_falsify_graph_layers.py` **+12** 新变异 E（无头 §37 在行数口径外））
  （2026-10-23 V11.108 实测：**114,275** —— +443：`radial-layout.js` **+183**（纯几何布局）/ `radial-demo.html` **+181**（只读原型）/ `check_radial_layout.js` 与 `_falsify_radial_layout.py` **+78** / `index.html` **+1** 挂载）
  （2026-10-23 V11.107 实测：**113,832**（−8）—— `graph-module.js` **−21**（删掉两处 hasVisibleEdge 例外、逻辑反而短了）/ `check_graph_filter.py` **+13**（§7 两项））
  （2026-10-23 V11.106 实测：**113,840** —— +52：`graph-module.js` **+40** `filterActive`/物化语义 / `app.js` **+5** / `index.html` **+2** / `check_graph_filter.py` **+5**）
  （2026-10-23 V11.105 实测：**113,788** —— +14：`app.js` **+6** `getRelationColor` 走组色 / `_falsify_graph_legend.py` **+5** 新变异 / `check_graph_legend.js` 在行数口径外）
  （2026-10-23 V11.104 实测：**113,774** —— +305：`tests` **+193**（`check_graph_filter.py` / `_falsify_graph_filter.py`）、前端 **+112**（`app.js` **+50** `graphRelationTypes`/`relationGroupOptions` / `graph-module.js` **+28** 现算与分组切换 / `index.html` **+14** 分组模板 / `style.css` **+34** 组样式））
  （2026-10-22 V11.103 实测：**113,457** —— +79：`tests` **+75**（`_falsify_graph_center.py`；Node 侧 `check_graph_center.js` 在行数口径外）、前端 **+4**（`graph-module.js` **+3** 净 `is_center → center` / `app.js` **+1** `center: '中心词'`）（同日补 +10：5 个 `_falsify_graph_*.py` 去掉硬编码 Node 绝对路径 —— 那会把个人用户名写进仓库，`check_secrets` §1 判红）；再补 +2：无头 §31.4 与 `_falsify_graph_layers.py` 改为行尾无关（新克隆必红））
  （2026-10-22 V11.102 实测：**113,378** —— +134：`tests` **+76**（`_falsify_graph_tip.py`；Node 侧 `check_graph_tip.js` 在行数口径外）、前端 **+58**（`utils.js` **+37** `escapeHtml`/`buildHoverTipHtml` / `graph-module.js` **+21** 净 / `style.css` **+28** 卡片样式））
  （2026-10-22 V11.101 实测：**113,244** —— +148：`tests` **+81**（`_falsify_graph_variants.py`；Node 侧 `check_graph_variants.js` 在行数口径外）、前端 **+67**（`utils.js` **+25** `variantKey` 归一 / `graph-module.js` **+42** 去重收口与端点归一））
  （2026-10-22 V11.100 实测：**113,096** —— +136：`tests` **+70**（`_falsify_graph_layers.py`；无头第 37 节在行数口径外）、前端 **+66**（`graph-module.js` **+64** `computeLayeredLayout`/`applyLayeredLayout` 分层布局 / `constants.js` **+2** 两个层距配置））
  （2026-10-22 V11.99 实测：**112,960** —— +145：`tests` **+82**（`_falsify_graph_legend.py`；Node 侧 `check_graph_legend.js` 在行数口径外）、前端 **+63**（`constants.js` **+40** 颜色收敛三表 / `utils.js` **+4** `typeGroup` / `graph-module.js` **+4** 主链加粗 / `style.css` **+9** / `index.html` **+6** 常驻图例））
  （2026-10-22 V11.98 实测：**112,815** —— +295：`tests` **+294**（`measure_graph_hub.py` / `check_graph_full.py` / `_falsify_graph_full.py`）、前端 **+1**（`constants.js` 一个配置项 `fullNetworkMaxDepth`））
  （2026-10-22 V11.97 实测：**112,520** —— +1,085：`web_service` **+125**（新增 `etymology_split.py` **112 行** / `web_api.py` 在 `merged` 里多下发两个字段）、`tests` **+823**（`check_etymology_split.py` **436** / `_falsify_etymology_split.py` **190** / `measure_etymology_tree.py` **143** / `measure_ctx_surface.py` **+34** 接线三连 / `check_ctx_contract.py` **+20**；另有一个 Node 侧 `check_etymology_tree_module.js` 在行数口径外）、前端 **+137**（`etymology-tree-module.js` **82** / `style.css` **+35** / `index.html` **+10** / `app.js` **+10**））
  （2026-10-22 V11.96 实测：**111,435**（此处原写 111,415，**低报 20**；本版按各部分相加订正） —— +404：`web_service` **+82**（`variant_slot_stats` / `_render_variant_slots`）、`tests` **+322**（`check_morph_rules` / `_falsify_morph_rules`））
  （2026-10-22 V11.95 实测：**111,011** —— +527：`web_service` **+75**（`looks_runaway` 与两道闸）、`tests` **+452**（`check_tm_runaway` / `_falsify_tm_runaway` / `purge_tm_runaway`））
  （2026-10-22 V11.94 实测：**110,437** —— 只加 favicon：`index.html` **+7 行**，其余 0）
  （2026-10-22 V11.93 实测：**110,400 不变** —— 只改品牌名与网页 `<title>`，代码行数 0 变化）
  （2026-10-22 V11.92 实测，含「词库包落点改造」**+296**：`tests` **+296** —— `measure_data_landing.py` **233 行**（把 `.iss` 的 `[Code]` 原样抽出来，塞进 1 KB 探针安装包，用 Inno 运行时真跑四个场景）+ `check_data_pack.py` **+45**（§2 从「路径字符串展开」改成「两个分支都必须落在候选表里」、§3.9 的 AppId 对账）+ `_falsify_data_pack.py` **+18**（变异 12 → 15）；`build/windows/etymology_rag_data.iss` 在 `build/` 口径外，不计入）
  （2026-10-22 V11.92 实测；**V11.92 共 +27**：`web_service` **+2**（`consent.py` 的 `DOC_VERSION` 与两行注释）、前端 **+25**（`consent-module.js` 的 `SECTIONS` 从 6 段扩成 8 段），`tests` 一行未改 —— **这一版没有新代码路径，只换了文案与两套号**）
  （再往前：**V11.91 共 +767**：`tests` **+343**（`_falsify_build_app.py` **134 行**（冻结产物体检 13 项）+ `measure_sandbox_paths.py` **209 行**（用户目录重定向 / 词库只读 10 项））；`web_service` **+5**（`launcher.py` 只改注释：词库进包后 `data\` 在包内、只读，候选 0 正好是它）、`tests` **+419**（`check_msix.py` **460 → 658**（新增 §4.15–§4.33 十九条，含假目录夹具）/ `_falsify_v1191.py` **214 行**，8 变异 / `check_version_sync.py` **+7**（§5.1 取「最新一次」之后的第一处，不再取末尾）），前端**只改一行版本号**；配套的 `build/windows/build_app.py` **305 行**在 `build/` 口径外、不计入）
  （再往前：**V11.90 共 +248**：`web_service` **+14**（`query_word_metadata()` 的 `sources` 改成每源列表）、`tests` **+234**（`check_word_payload.py` **+58**（新增 §6 五条）/ `_falsify_v1190.py` **176 行**），前端**只改一行版本号**）
  （再往前：**V11.89 共 +1,033**：`data_processing` **+314**（`backfill_relation_names.py` **304 新增** / `build_unified_index_v2.py` **+10**）、`tests` **+719**（`check_relation_names.py` **497 行**，7 节 53 项 / `_falsify_v1189.py` **222 行**，8 变异），`web_service` 与前端**一行未动**）
  （再往前：**V11.88 共 +637**：`tests` 新增 `check_version_sync.py` **412 行** + `_falsify_v1188.py` **225 行**（7 节 43 项 + 11 变异），`web_service` 与前端**一行未动**）（再往前：**V11.87 共 +750**：`web_service` **+14**（`ai_helper.py` 三条结构 + 注释）、`tests` **+736**（`measure_question_type_gaps3.py` 新增 / `_falsify_v1187.py` 新增 / `check_question_type.py` 扩一节））
  （再往前：**V11.86 共 +1,247**：`web_service` **+434**
  （`datacheck.py` **302 新增** / `launcher.py` **+38**（`--deep` 与完整性四行）/
  `web_api.py` **+43**（`/api/data-status`）/ `_stream_shim.py` **+51**（已有流的编码加固））、
  `tests` **+813**（`check_datacheck.py` **562** / `_falsify_v1186.py` **251**）。
  前端**零功能改动**，`app.js` 只改版本字符串、行数不变。
  ⚠️ **口径不含 `build/` 与 `docs/`** ——
  `make_msix.py` **909** / `msix/gen_assets.py` **322** / `make_data_version.py` **234**
  都在口径外。
  **后端真改了：新模块 1 个（`datacheck`），路由数 31 → 32 条，
  `API_VERSION` 同步到 V11.87。**）
  （再往前：**两版合计 100,620 → 102,773（+2,153）** —— V11.82 + V11.83：
  V11.82 **+535**（`watermark.py` **41 新增** / `check_watermark.py` **260 新增** /
  `_falsify_v1182.py` **218 新增** / `launcher.py` 与 `web_api.py` 接线 / html +5）+
  V11.83 **+1,618**（`dbkey.py` **179 新增** / `opendb.py` **222 新增** /
  12 个模块接入 **+33** / `check_dbkey.py` **451 新增** / `measure_sqlcipher.py` **489 新增** /
  `_falsify_v1183.py` **232 新增** / `app.js` 版本注释 **+1** /
  `measure_code_size.py` 模块计数口径 **+11**）。
  新库 3 个（`watermark` / `dbkey` / `opendb`）、没有新路由，
  `API_VERSION` 同步到 V11.83。
  （上一版 V11.81 的增量 **96,066 → 100,620（+4,554）** = `web_service` **+1,255**
  （`crashlog.py` **331 新增** / `sysenv.py` **176** / `consent.py` **119** / `launcher.py` 与
  `web_api.py` 的接线）+ `tests` **+1,958**（`check_defense.py` **692 新增** /
  `check_runtime_deps.py` **381** / `check_help_gate.js` **289** / `_falsify_v1181.py` **422** /
  `_falsify_v1181_deps.py` **204** / `check_ai_gate.js` **114** / `check_consent_gate.js` **239** /
  `_probe_help_page.py` **104**）+ 前端 js **+693**（`consent-module.js` **200 新增** /
  `help-module.js` **325 新增** / `api.js` **+42** / `app.js` **+46** / `ai-settings-module.js` 小改）
  + css **+503** + html **+143** + tools **+2**。
  **后端真改了：新库 3 个、新路由 4 个，`API_VERSION` 同步到 V11.81。**）
  （上一版 V11.80 的增量 **95,431 → 96,066（+635）** = `tests` **+629**
  （`check_offline_assets.py` **394 新增** / `_falsify_v1180.py` **230 新增** /
  `measure_code_size.py` **+5**）+ 前端 js **+2**（`app.js` 版本注释）+ html **+4**
  （`index.html` 的 vendor 两行 + 那段说明）。**后端一行未改：没有新库、没有新路由、
  `API_VERSION` 停在 V11.78。**）
  （上一版 V11.79 的增量 **93,706 → 95,431（+1,725）** = 前端 js **+407**
  （`ai-settings-module.js` **318 新增** / `api.js` **+56** / `app.js` **+33**）
  + css **+393** + html **+168**（按钮 + 弹窗）
  + `tests` **+757**（`check_ai_settings_frontend.py` **538 新增** / `_falsify_v1179.py` **219 新增**）。
  **后端一行未改：没有新库、没有新路由、`API_VERSION` 停在 V11.78。**
  ⚠️ 上一版 V11.78 的增量是 **90,701 → 93,706（+3,005）** = `web_service` **+1,742**
  （`ai/` **1,181 新增**（`config.py` 413 / `providers.py` 708 / `__init__.py` 60）
  + `ai_helper.py` **+177**（净）+ `web_api.py` **+384**）
  + `tests` **+1,205**（`check_ai_modes.py` **925 新增** / `_falsify_v1178.py` **245 新增** /
  `check_warmup.py` **+35**）
  + 前端 js **+58**（`ai-module.js` **+41** / `ai-advice-module.js` **+17** / `app.js` 一行版本号）。
  **没有新库。新路由 2 个**（`GET`/`POST /api/ai/config`）。**没有新前端模块。**
  ⚠️ 上一版 V11.77 的增量是 **89,699 → 90,701（+1,002）** = `web_service` **+245**
  （`paths.py` **223 新增** + `web_api.py` **+22** + 12 个模块合计 **−0**（每处「两行推路径」
  换成「一行 `paths.*`」，净减 48 行但新增 `import paths` 与注释））
  + `tests` **+757**（`check_paths.py` **550 新增** / `_falsify_v1177.py` **207 新增**）。
  **没有新库、没有新路由、没有新前端模块。**
  ⚠️ 上一版 V11.76 的增量是 **88,953 → 89,699（+746）** = `web_service` **+176**
  （`db_guard.py` **124 新增** + `web_api.py` **+53**（校验/只读/参数/日志/状态）+ `ai_helper.py` **−1**）
  + `tests` **+564**（`check_startup_guards.py` **383 新增** / `_falsify_v1176.py` **181 新增**）
  + `data_processing` **+5**（`--db-path` 改必填的注释）+ 前端 js **+1**（"AI 未启用"提示换行）。
  **没有新模块、没有新库、没有新路由。**
  ⚠️ 上一版 V11.75 的增量是 **88,237 → 88,953（+716）** = `web_service` **+19**
  （`ai_helper.py` 关键词表补 4 条结构 + 6 条同族 + 注释）+ `tests` **+697**
  （`measure_question_type_gaps2.py` **409 新增** / `_falsify_v1175.py` **179 新增**，
  其余是守卫第 12 节与两个旧量测脚本的改动）。**前端只改了 `APP_VERSION`。**
  ⚠️ 上一版 V11.74 的增量是 **87,583 → 88,237（+654）** = `web_service` +16 / `tests` +638；
  再上一版 V11.73 是 **85,563 → 87,108（+1,545）**。
  ⚠️ V11.72 的增量是 **84,751 → 85,563（+812）** = `web_service` **+180**
  （`word_family.py` +69 / `vocab_sync.py` +63 / `web_api.py` +32 / `db_switch.py` +12 /
  `ai_helper.py` +4）+ `tests` **+632**（`check_db_switch.py` **+145** /
  `measure_db_switch_gaps.py` **314 新增** / `_falsify_v1172.py` **173 新增**）
  + 前端 **+0**（`app.js` 只换一行版本号）。
  ⚠️ V11.71 的增量是 **82,578 → 84,751（+2,173）**，其中 **+366 不属于该版**
  —— 那是无版本号的评估提交 `9b70e4d` 的 `measure_degree_scale_verdict.py`；该版自身 **+1,807**
  = `web_service` **+470**（`etymology_origin.py` **454 新增** + `web_api.py` **+16**）
  + `tests` **+1,245**（`measure_origin_line.py` 547 / `check_origin_line.py` 462 /
  `_falsify_v1171.py` 236）+ 前端 **+92**（`origin-module.js` **58 新增** / `style.css` +21 /
  `index.html` +8 / `app.js` +5 的接线）。另有 `verify_frontend_headless.js` **+72 不计入**
  （它是 `.js`，`measure_code_size.py` 只数 `tests/*.py`）。
  ⚠️ V11.70 的增量是 **81,326 → 82,578（+1,252）** = `web_service` **+234**
  （`ai_helper.py` **+81** 的 `warmup()` + `web_api.py` **+153** 的状态机 / 开关 / 接口字段）
  + `tests` **+1,018**（`check_warmup.py` 473 / `measure_cold_start.py` 341 /
  `_falsify_v1170.py` 204）+ 前端 **+0**（`app.js` 只换一行版本号）。
  ⚠️ V11.69 的增量是 **79,981 → 81,326（+1,345）** = `web_service` **+225**
  （`translate_ledger.py` **155 新增** + `web_api.py` **约 70**）+ `tests` **+1,120**
  （`check_translate_ledger.py` 445 / `measure_translate_batch.py` 263 /
  `measure_page_dedup.py` 184 / `_falsify_v1169.py` 146 / `probe_translate_ledger.py` 82）
  + 前端 **+0**（`app.js` 只换一行版本号）。
  ⚠️ V11.68 的增量是 **78,411 → 79,981（+1,570）** = `web_service` **+457**
  （`tm_store.py` **332 新增** + `web_api.py` **+125**）+ `tests` **+1,113**
  （`check_translation_memory.py` 597 / `measure_tm_scope.py` 310 / `_falsify_v1168.py` 157 /
  `_isolation.py` 34 新增，其余是四个守卫各加隔离行 + `check_db_switch` 计数口径 6 → 7）
  + 前端 **+0**（`app.js` 只换一行版本号）。基线取自 `72d8ebc` 的 worktree 实测 **78,411**
  （与 V11.67 段一致）。
  ⚠️ V11.67 的增量是 **78,170 → 78,411（+241）** = `tests` **+241**
  （`check_def_template.py` **+138** / `_falsify_v1167.py` **+103**）+ `web_service` **+0**
  （**后端一行没动** → `API_VERSION` 停 V11.66）+ 前端 **+0**（`app.js` 只换一行版本号，
  行数不变）。基线取自 `5c8fec8` 的 worktree 实测 **78,170**（与 V11.66 段一致）。
  ⚠️ V11.66 的增量是 **76,887 → 78,170（+1,283）** = `web_service` **+206**
  （`glossary.py` +192 新增 / `web_api.py` +40 / `def_template.py` −26）+ `tests` **+1,077**
  （`check_glossary.py` 495 / `measure_glossary_terms.py` 235 / `probe_glossary_token.py` 128 /
  `_falsify_v1166.py` 116 / `probe_glossary_splice.py` 103）+ 前端 **+0**（只动 `APP_VERSION` 一行）；
  另有 `glossary.json` 94 行**不计入**（不是 `.py`/`.js`/`.css`/`.html`）。
  基线取自 `78e628f` 的 worktree 实测的 **76,887**。
  ⚠️ **V11.65 段记的 76,849（+1,091）低了 38 行**：同一 worktree 重跑实测为 76,887（+1,129）
  —— 当时量早了，之后补的注释没计入。旧段保留原样（历史快照，改不改由用户定）。
  ⚠️ V11.64 的增量是 **74,601 → 75,758（+1,157）** = `web_service` +379
  （`def_template.py` 354 + `web_api.py` 25）+ `tests` +778（守卫 426 / 量测 208 / 假绿 140 /
  旧量测脚本改动 4）+ 前端 **+0**（本版 JS 一行没改，只动了 `APP_VERSION` 一行）。
  基线取自 `de4a3b6` 的 worktree 实测，不是拿 V11.63 段那个 74,601 直接减 ——
  那次实测出来正好也是 74,601（同一个数，但不是「照抄」，是重跑）。
  口径：前端 = `frontend/` 下 `.js`+`.css`+`.html`；
  后端目录只数 `.py`；均**不含 `archive/` / `data/` / `logs/` / `venv_rag/`**。
  **复现：`./venv_rag/Scripts/python.exe tests/measure_code_size.py`**（V11.36 起有脚本，
  不再靠手抄 —— 上一版这里写的 shell 管道在 Windows 下会被反斜杠转义吃掉）
  —— ⚠️ 本口径下 `tests/` **只数 `.py`**，所以 3,900 余行的无头 harness
  `tests/verify_frontend_headless.js` 不在其中；精确分量见 `VERSION_HISTORY.md` 版本统计）
  （📌 **这个数字连续三版没定案，V11.38 才查清**：V11.37 记的是 **44,396**，同版「自查」改成
  **44,414**，V11.38 开工时又凭「上次的数 + 增量」改回 44,396 —— 三次都没在**那个版本上**跑脚本。
  定案方法是 `git worktree add /tmp/wt1137 HEAD` 拉一份干净的 HEAD 再跑
  `tests/measure_code_size.py`，输出 **44,414**（`tests` = **10,827**，不是 10,825）。
  **做法：核对「上一版是多少」必须检出上一版再跑同一条命令，不许在自己的工作副本上做减法。**）
  （📌 更早的一版这里并列着「V11.36 交付时 41,717」与「调研脚本后 42,532」两个过渡数字，
  **现在只留实测的当前值** —— 中间值不写进架构文档，否则每版都要维护三个数）
  （2026-10-16 清理前是 4.0 万：归档了 static_old 旧前端 1.24 万行、query_engine 0.24 万行、
  旧入口 app.py、一个 135KB 的 .bak 备份——全部移入 `archive/`，git 历史仍在。
  V11.16 补了两个测试文件与 `console_io.py`；V11.17 补了词族前端 `family-module.js`；
  V11.18 给词族加了语料词频表与排序规则；V11.19 补了翻译接口契约测试
  `test_translate_contract.py` 与复现脚本 `repro_translate_flow.py`；
  V11.26 / V11.27 后端行数的增量只来自 `tests/` 下的脚本
  （`_falsify_v1126.py` / `_falsify_v1127.py` / `measure_cloze_coverage.js` 等）；
  **V11.28 是 V11.22 之后服务端第一次真改动**（`word_family.py` 加词根/词缀判定，
  web_service 4,055 → 4,154），新增 `tests/measure_family_quality.py` 与 `_falsify_v1128.py`，
  并据此把 `API_VERSION` 从 V11.19 递增到 V11.28；
  **V11.30 是 `word_family.py` 的第二次真改动**（加拉丁前缀归一，web_service 4,154 → 4,328），
  新增 `tests/measure_family_prefix_gap.py` 与 `_falsify_v1130.py`，
  `API_VERSION` 从 V11.28 递增到 V11.30；
  **V11.29 是纯验证层加固**（`tests/measure_ctx_surface.py` + `tests/check_ctx_contract.py`，
  tests 2,769 → 3,074），前端只改了 `ai-module.js` 的一个同名局部变量 ——
  **界面行为零变化，`API_VERSION` 保持 V11.28**；
  **V11.31 是纯前端修复**（`graph-module.js` + `css/style.css`，frontend 14.1k → 14.3k）——
  非法选择器 `:hover` 被 cytoscape **静默降级**成类型选择器，把「边默认淡化」与
  「点节点 → 其他边淡化」两个设计从 V11.7 起废掉；新增 `tests/_falsify_v1131.py` 与
  `tests/extract_cy_style_whitelist.py`（tests 3.5k → 3.7k），并给无头回归加**第 20 节**
  （样式表属性名 + 伪类白名单守卫）；**后端未动，`API_VERSION` 仍 V11.30**；
  **V11.32 是数据层 + 导入层的修复**（`data_processing/wordnet_fields.py` 权威模块 +
  `backfill_wordnet_relations.py`，data_processing 7.3k → 7.7k；三个守卫与假绿检验，
  tests 3.7k → 5.0k；前端只加类型名与颜色 +52 行 → 14,313）——
  WordNet 的 11 个字段 / 301,195 条关系补进主库；**`web_service/` 一行没动，
  `API_VERSION` 仍 V11.30**；
  **V11.33 是数据层 + 展示层的修复**（`data_processing/antonym_taxonomy.py` 权威模块 +
  `backfill_antonym_taxonomy.py` 只改分类槽，data_processing 7.7k → 8.3k；三个守卫与
  假绿检验，tests 5.0k → 5.9k；前端 +51 行 → 14,364）——
  反义 23,689 条分出 5 类互斥标签（写进 `sub_category`），并订正了路线图里
  「13% 是噪声」这个**错误基线**；`relations` 一条没动；**`web_service/` 一行没动，
  `API_VERSION` 仍 V11.30**；
  **V11.34 是 V11.31 之后第一次真改后端**（`web_service/pos_norm.py` 词性唯一权威 +
  `query_word_metadata()` 新增 `entries` 逐条目视图，web_service 4,328 → 4,567；
  三个守卫，tests 5.9k → 6.9k；前端分组渲染 +296 行 → 14,660）——
  修的是**展示层的截断口径**（按行序切前 5 条 = 只显示第一个条目），
  **数据库一条没动**，`API_VERSION` V11.30 → **V11.34**；
  **V11.37 是连续第四次真改后端**（新建 `web_service/ecdict.py` 查询层 + 新接口
  `/api/word/<w>/reference`，web_service 5,480 → 5,750；`data_processing/build_ecdict.py`
  写**另一个独立小库** `data/ecdict.db`（770,611 条目 / 81,177 条屈折边 / 74,883,072 B），
  data_processing 9,076 → 9,438；两个脚本，tests 9,256 → 10,827 —— 含调研期 4 个测量脚本；
  前端 15,297 → 15,791）——
  修的是**上一轮自己写的调研文档里的两个错数**（屈折边 196,391 → 81,177、
  音标「纯 ASCII」→ 69.59% 含 IPA 字符），**主库 `vocabulary.db` 一条没动**，
  `--ecdict-db off` 可整体关闭该功能，`API_VERSION` V11.36 → **V11.37**；
  **V11.36 是连续第三次真改后端**（新建 `web_service/brown_corpus.py` 语料读取唯一实现 +
  `collocation.py` 查询层 + 新接口 `/api/word/<w>/collocations`，web_service 5,013 → 5,480；
  `data_processing/build_collocations.py` 写**独立小库** `data/collocations.db`
  （149,123 行），data_processing 8,823 → 9,076；三个脚本，tests 8,032 → 9,256；
  前端 14,932 → 15,297）——
  修的是「`brown.zip` 是带词性标注的、旧分词器把 `np`/`tl` 当成单词」（`word_freq` 频次第一
  曾是 `nn` 169,970 次），**主库 `vocabulary.db` 一条没动**，`API_VERSION` V11.35 → **V11.36**；
  **V11.35 是连续第二次真改后端，也是 V11.33 之后第一次真写主库**
  （`web_service/register_taxonomy.py` 收敛表唯一权威 + `query_word_metadata()` 新增
  `definition_tags` / `tag_stats`，web_service 4,567 → 5,013；`backfill_sense_tags.py`
  写新表 `word_sense_tags` **1,068,425 行**，data_processing 8,321 → 8,823；
  三个脚本，tests 6,854 → 8,032；前端 14,660 → 14,932）——
  修的是「源里的 `tags` / `topics` 建库时整段丢掉」，`API_VERSION` V11.34 → **V11.35**）；
  **V11.38 是连续第五次真改后端**（新建 `web_service/polarity.py` 查询层，
  `collocation.py` 加 `include_all`，`/collocations` 多出 `prosody` 与 `polarity*` 字段，
  web_service 5,750 → 6,131；`data_processing/build_polarity.py` 写**独立小库**
  `data/polarity.db`（29,721 行极性 + 53,089 客观词形 / 1,826,816 B），
  data_processing 9,438 → 9,759；两个脚本，tests 10,827 → 11,670；
  前端 15,791 → 16,122，其中 `collocation-module.js` 147 → 290 ——
  修的是**自己上一轮的覆盖率口径**（69.37% 是「有条目就算覆盖」，真正能给出褒贬的只有 29.84%），
  **主库 `vocabulary.db` 与 `word_family.db` / `collocations.db` / `ecdict.db` 一条没动**，
  `--polarity-db off` 可整体关闭该功能，`API_VERSION` V11.37 → **V11.38**）；
  **V11.39 是连续第六次真改后端**（新建 `web_service/zipf.py` 查询层 —— **故意不叫
  `wordfreq.py`**，PyPI 上有同名包就是数据源，`import wordfreq` 撞名时最难查；
  `word_family.py` 的排序键加 zipf 并下发 `signals`，web_service 6,131 → 6,537；
  `data_processing/build_wordfreq.py` 写**独立小库** `data/wordfreq.db`
  （289,023 词形 / 9,637,888 B），data_processing 9,759 → 10,028；
  两个脚本 + 一个测量脚本，tests 11,670 → 12,524；前端 16,122 → 16,298，
  其中 `family-module.js` 270 → 330）——
  修的是「**过去 97% 的词族成员根本没有词频信号**」（Brown 2.84% vs wordfreq 21.95%），
  **主库与另四个小库一条没动**，`--wordfreq-db off` 可退回 Brown 口径，
  `API_VERSION` V11.38 → **V11.39**）；
  **V11.40 是连续第七次真改后端**（新建 `web_service/oewn.py` 查询层 +
  两个新接口 `/api/word/<w>/wordnet` 与 `/api/wordnet/status`，web_service 6,537 → 6,918；
  `data_processing/build_oewn.py` 写**独立小库** `data/oewn.db`
  （107,519 synset / 185,129 义项 / 41,451,520 B），data_processing 10,028 → 10,680；
  两个脚本，tests 12,524 → 13,433；前端 16,298 → 16,805，其中新增
  `frontend/vue_latest/js/wordnet-module.js` 187 行、`app.js` 2,352 → 2,373）——
  修的是「**义项级反义被拍平成词级**」这个**主库结构上补不了**的缺口
  （`buy` 的「购买」义项 → `sell`，而主库给的是副词义项的对手 `cheap`；`relations` 里没有义项 id），
  **主库与另六个小库一条没动**，`--oewn-db off` 可整体关闭，
  `API_VERSION` V11.39 → **V11.40**）；
  **V11.41 是连续第八次真改后端**（新建 `web_service/us_pron.py` 查询层 —— **故意不叫
  `cmudict.py`**，PyPI 上有同名包且它就是数据源，同 V11.39 的 `zipf.py`；
  两个新接口 `/api/word/<w>/pron-us` 与 `/api/pron-us/status`，web_service 6,918 → 7,284；
  `data_processing/build_cmudict.py` 写**独立小库** `data/cmudict.db`
  （135,166 条读音 / 126,052 词形 / 9,114 变体 / 5,197,824 B），data_processing 10,680 → 10,956；
  三个脚本，tests 13,433 → 14,402；前端 16,805 → 17,051，其中新增
  `frontend/vue_latest/js/uspron-module.js` 151 行、`app.js` 2,373 → 2,394）——
  修的是「**主库音标只有 6.99%，且 ECDICT 那份是英式、两份只重合 23.13%**」，
  **主库与另七个小库一条没动**，`--cmudict-db off` 可整体关闭，
  `API_VERSION` V11.40 → **V11.41**）；
  **V11.42 是连续第九次真改后端**（`web_service/brown_corpus.py` 加 OANC 语料适配层
  —— 7,284 → 7,627 行；`data_processing/build_collocations.py` 改成多语料句子流 + target 投票口径，
  10,956 → 11,104 行；tests 14,402 → 15,908 行，**前端一行没动**）——
  修的是「**搭配网络建在 1961 年的 Brown 上，前 1 万常用词只有 64.71% 能凑出 target**」，
  换成 Brown + OANC 书面后覆盖率到 **89.7%**，`data/collocations.db` 6.4 MB → **145.5 MB**
  （**149,123 → 3,365,017 行**，target 11,282 → 39,476）。
  **这是唯一被重建的库** —— `word_family.db` 虽共用同一个 `brown_corpus`，
  实测 21,569 个词的 `word_freq` **逐条比对零差异**（`tests/measure_oanc_db_impact.py` 可复跑）；
  **主库与另七个小库一条没动**，
  `API_VERSION` V11.41 → **V11.42**）；
  **V11.43 是连续第十次真改后端**（`web_service/word_family.py` 的词频表改走
  `brown_corpus.union_sources`、7,627 → 7,694 行；`brown_corpus.py` 修好 `iter_sentences_union`
  的旧签名 —— 它原来把同一个 `zip_path` 同时喂给 Brown 和 OANC，是**从没被用过的死代码**；
  `data_processing/clean_collocations_single_letter.py` 新增 196 行，11,104 → 11,300 行；
  **这一版前端也动了**（`family-module.js` 6 行 + `index.html` 1 行 + `style.css` 1 行，
  把徽标上的「1961」撤掉 —— 数字没变、口径变了，留着就是撒谎））——
  修的是 V11.42 留下的两个尾巴：「**词族排序的第二信号还在用 1961 年的 Brown**」与
  「**搭配库里还留着 20,657 行单字母行**」。
  词频 **21,569 → 68,847 词**（`the` 62,713 → 674,914），成员命中率 3.77% → 8.68%；
  **排序口径一行没改**（Zipf 仍第一，语料大 10 倍也只多盖住 5 个百分点）。
  删行 3,365,017 → **3,344,360 行**，保留行逐行 md5 一致、a/I 一条没误伤。
  `word_family.db` 79.3 → **81.2 MB**，主库与另六个小库一条没动，
  `API_VERSION` V11.42 → **V11.43**）；
  **V11.44 是连续第十一次真改后端**（`web_service/web_api.py` 7,694 → 7,741 行：
  1 跳邻居从「裸 `LIMIT`」改成**轮转口径** `_NETWORK_SQL` + 去重上限）——
  修的是「**图谱里点节点展开，永远只看得到派生词**」：`SELECT * FROM relations
  WHERE word = ? LIMIT ?` 没有 `ORDER BY`，物理顺序 = 插入顺序 = 按类型分批导入的先后，
  `derivation` / `etymology_relation` 垄断前 50 行而 `synonym` 挤不进来（可见率 **0.8%**）。
  改成按 `ROW_NUMBER() OVER (PARTITION BY relation_type)` 编号、`ORDER BY rn` 轮转之后
  `synonym` 可见率 **37.6%**、每词可见类型数 **3.57 → 9.54 种**。
  **⚠️ 刻意不共用 `query_full_network` 的 `type_priority`**（那边按价值截断且词源最值钱，
  照搬则 `etymology` 仍排最前 = 修了等于没修；两边是不同判据，不是重复实现）。
  代价是扫该词的全部关系行再排序：单次 0.39 → **1.14 ms**（最坏 `time` 1,994 行 3.06 ms）。
  **本版前端零改动、九个库零改动**（接口返回结构一行没变），
  `API_VERSION` V11.43 → **V11.44**）；
  **V11.45 是连续第十二次真改后端**（新增查询层 `web_service/cooccurrence.py` + 接口
  `/api/word/<w>/cooccurrence`，`pmi()` 从 `build_collocations.py` 搬到共享的
  `brown_corpus.py`）—— 做的是 T10 第 7 项**共现网络**：回答的不是「这个词跟谁一起出现」
  （那是 V11.36 的搭配网络），而是「**它的那群搭配词之间谁跟谁抱团**」。
  **不新建库**（同一张 `collocations` 表的查询时派生视图，九个库一条没动）、
  **不做二阶扩展**（实测 90% 的二阶词只被 1 个一阶词带出来，投票也压不住通用词）。
  三条形态坑：表是定向的（`(a,'L',b)` 与 `(b,'R',a)` 是同一批事件，两边都加就翻倍）、
  有 6,692 行自配对、`word` 列全是 target 而 `colloc` 有 28,078 个不是。
  **边按 PMI 排**（与搭配词相反：端点平均 zipf 4.71 vs 5.10）。
  `API_VERSION` V11.44 → **V11.45**）；
  **V11.47 动了后端产物与一个响应字段**：`oewn.db` 补两个 `(pos, off)` 索引
  （`synset_domain` / `antonym` 原本被 OR 链查成 **SCAN**，8.80 / 4.80 ms → 0.29 / 0.29 ms；
  `/wordnet` 端到端只省 3–8 ms，因为 Python 占大头）、`/wordnet/status` 新增 `indexes`
  —— **索引在不在没法从数据里看出来**（查询结果一模一样、只是慢 20 倍），必须显式报；
  另加一次性脚本 `data_processing/add_oewn_indexes.py`（默认干跑）。
  同时把关系列表的静默截断改成如实报数（三个视图都有，`relationLimitOf` / `relationHiddenCount`）。
  `API_VERSION` 于是从 V11.45 直接跳到 **V11.47**（第十五次递增），与 `APP_VERSION` 重新对齐。
  **V11.48 一行后端都没动**（只改前端：星形图从 `cose` 改为椭圆环布局、
  顶栏报出被隐藏的节点数）—— `API_VERSION` **停在 V11.47**，`APP_VERSION` 是 V11.48。
  **V11.49 动了后端**（`ai_helper.py` 接入 6 个小库 + 词族库、`web_api.py` 传 `extra_db`）
  → **第十六次递增**，`API_VERSION` = **V11.49**（API 号因此跳过 V11.48，不是漏号）。
  **V11.50 也动了后端**（`ai_helper.py` 新增 `_render_morpheme_block`，
  【词素切分】段改成「先渲染成行、有内容才打标题」，【数据边界】共用同一判据）
  → **第十七次递增**，`API_VERSION` = **V11.50**。
  **V11.51 又动了后端**（`ai_helper.py` 新增 `MORPHEME_TYPES` 判别式与严格性总纲第 9 条，
  【词素切分】只认带 `type` 的真词素，kaikki 那 98.8 万条屈折 / 异体形式剔出去）
  → **第十八次递增**，`API_VERSION` = **V11.51**。
  **V11.52 又动了后端**（`ai_helper.py` 新增 `INFLECTION_TAILS` / `DOUBLING_TAILS` 与
  `_is_inflection_of` / `_is_trivial_morph`，`_render_morpheme_block` 多一个 `word` 参数，
  【词素切分】把 `three → three`、`gives → give` 这类平凡切分整源剔出去）
  → **第十九次递增**，`API_VERSION` = **V11.52**。
  **V11.53 又动了后端**（`ai_helper.py` 新增 `_usable_morph_form` 纯函数，渲染器里
  `trivial` 集合改名 `silent` 并纳入「只剩占位符」这一种，【词素切分】把
  `decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`、`rickshaw → -` 这类占位符剔出去）
  → **第二十次递增**，`API_VERSION` = **V11.53**。
  **V11.54 又动了后端**（`ai_helper.py` 新增 `MORPH_MARKUP` 常量与 `_clean_morph_form`
  纯函数，【词素切分】把 form 里的模板标记剥掉：`-er<id:occupation>` 只显示 `-er`）
  → **第二十一次递增**，`API_VERSION` = **V11.54**。
  **V11.55 又动了后端**（`ai_helper.py` 新增 `_is_gloss_morph_form` 纯函数，
  【词素切分】把整串是英文释义的 form 剔掉：`agent-noun suffix`、`110-year old`；
  ⚠️ 判据**不是**「含空白就剔」——那样会连坐 876 条真词素）
  → **第二十二次递增**，`API_VERSION` = **V11.55**。
  **V11.56 又动了后端**（`ai_helper.py` 新增 `_is_affix_shape` / `_is_morpheme_shape` /
  `_normalize_morph_variants` 三个纯函数，【词素切分】把逗号/分号串起来的 form
  **归一**成 `/`：`-āx, -ācis` → `-āx/-ācis`，总纲第 9 条补「`/` 是异体不是相加」；
  ⚠️ 方向**不是**拆成 `-āx + -ācis` —— 段里 ` + ` 表示「由几个成分构成」，
  那样写是在**谎报组合关系**；⚠️ 两个形态判据**不许合并成一层**，合并会让 V11.55
  的「不含 `*`」子句被双重保护、假绿 B 项失去鉴别力）
  → **第二十三次递增**，`API_VERSION` = **V11.56**。
  **V11.57 又动了后端**（`ai_helper.py` 新增 `MORPH_ANCHOR_RE` 常量与
  `_strip_morph_annotation` 纯函数，【词素切分】把**挂在真词根后面的注解**剥掉：
  `*pel- (fold)` → `*pel-`、`-en#etymology 4` → `-en`、`-archy: rule` → `-archy`；
  渲染循环改走 `stripped`，且**剥注解必须排在释义判据之前**，剥完**再过一遍**
  占位符判据；⚠️ 括号那一刀**只剥「独立成 token」的那一对** —— `*(s)ker-` 里的
  `(s)` 是 **s-mobile 记法**、是词根拼写本身，照「剥所有括号」写会削掉 **54 条**真词根；
  ⚠️ 配不成对**原样返回**，不许硬截断）
  → **第二十四次递增**，`API_VERSION` = **V11.57**。
  **V11.58 又动了后端**（`ai_helper.py` 新增 `ETYM_CHAIN_MAX` / `ETYM_PIE_MAX` /
  `ETYM_ORIGIN_MAX` 三个上限常量与 `_render_etymology_chain` 纯函数，`build_context`
  在自由文本【词源】块之后接一段**「词源链」**：【数据边界】与标题判断**共用同一个
  `chain_lines`**；⚠️ 三个字段名都是**谎**：`language_chain` **不是年代顺序**
  （首次出现去重，PIE 在首位只 48.9% / 末位 3.5%）→ 标签叫**「涉及语言」**、**不画 `→`**；
  `pie_roots` **78.0% 的元素是词缀形态** → 叫**「PIE 重建形式」**；
  `origin_*` 依赖 link 顺序 → 叫**「直接来源」**；⚠️ 另测得单子上「`etymology_relations`
  453,583 行 AI 看不到」**是旧结论** —— 它早被导成 `relations` 里
  `etymology_relation` 类型 **1,530,274 行**，4,000 词逐词对账一致）
  → **第二十五次递增**，`API_VERSION` = **V11.58**。
  **V11.59 又动了后端**（`ai_helper.py` 把 `_build_citations` 里两个**局部字面量**上限
  提为模块常量 `CITATION_CAP_PER_TYPE=5` / `CITATION_CAP_TOTAL=20`，新增
  `_build_citation_stats()`（**同一套循环再不截断地走一遍**，判据只有一份）与
  `_render_citation_boundary()` 纯函数，`_inject_citations` 多一个 `citation_stats` 参数、
  被截断时在【可引用数据】之后、【请回答】之前插一段**【引用边界】**；
  `/api/ask` 新增 `citation_stats` 字段；⚠️ 实测（300 个关系最多的词）真截断 **97.0%**、
  300/300 个词全被截、**93.7% 的词至少有一个关系类型一条都没进**，去重吃掉 0 条
  （**截断与去重必须分两个数报**）；⚠️ 每类 5 条是按 **`relation_type` 的字母序**取的
  （`SELECT * FROM relations WHERE word = ?` 无 `ORDER BY`，走 `idx_relations_word_type`），
  本版**不换顺序、只说出来**；⚠️ 总数 20 会**饿死用户问的第二个词** ——
  最常用 60 个词里 **58 个（96.7%）单靠自己就吃满 20 条**）
  → **第二十六次递增**，`API_VERSION` = **V11.59**。
  **V11.60 又动了后端**（7 个 `--xxx-db` 启动参数里 6 个**关不掉**：`db_path()` 里的
  `or _default_db()` 让 `None` 无法表达「关闭」—— 实测传 off 后仍开着 **6/6**、
  显式 `set_xxx_db(None)` 真关掉 **0/6**、接口层关不掉 **4/4**。新增
  `web_service/db_switch.py` 三态 `DbPath`（未设置 / `OFF='off'` / 指定，关闭时 `path()`
  返回 **None**），六个查询模块换掉 `_DB = None`，`web_api.py` 改成
  `set_xxx_db(db_switch.resolve(raw))` 三态直传并**删掉 6 份手抄的默认路径**；
  ⚠️ 修的过程中踩到两个卡片里没有的坑：① 关掉后接口**全线 500**（`os.path.exists(None)`，
  这条路径从没被走到过）；② 「被关掉」被报成「没建」→ 新增 `db-off` reason）
  → **第二十七次递增**，`API_VERSION` = **V11.60**。
  **V11.61 又动了后端**（`ai_helper.py` 的 `detect_question_type` 与 `question_types`）：
  旧判据是 `if kw in question_lower: return` —— **子串 + 第一个命中胜出**，于是配置里
  4 条写成正则的条目（`讲一下.*故事` / `给我.*故事` / `给我.*句` / `什么意思.*上下文`）
  **只有把 `.*` 原样打进问题才命中**（意图覆盖为 0）；更严重的是「谁在 dict 里靠前谁赢」
  → `story` 抢走 `history`、`sentence` 抢走 `in this sentence`、`不同` 抢走 `不同含义`
  （24 条无争议样本错判 **7/24**）。改成 `re.search` + **匹配跨度最长者胜**，并把编译
  逻辑抽成模块级 `_compile_question_patterns()`（非法正则退回 `re.escape` 并记进
  `question_pattern_fallback`，以前直接扔进 `re.search` 就是一次提问一个 500）。
  ⚠️ 本版新增**两种**「标签」与「实现」的区分：卡片说「永远匹配不上」，实测字面样本
  **4/4 都能命中** —— 真问题是**意图覆盖为 0**，与「实现坏了」是两件事）
  → **第二十八次递增**，`API_VERSION` = **V11.61**。
  **V11.62 也动了后端**（`web_api.py` 的 `query_word_metadata`）：把 `sources[source]` 里的
  `etymology_detail`（整块 `{etymology_templates, etymology_text, …}` 原始结构）**从响应里删掉**
  —— `grep -rn etymology_detail frontend/vue_latest` **0 命中**，它是纯白传；
  **数据仍在 `words.etymology_detail` 列里，一行没动**，`etymology_text` 照旧下发。
  ⚠️ 开工先量的结果**否掉了初判的一半**：12 个常用词整条响应 **2,430.3 KB**，
  这一块只有 **64.5 KB = 2.7%**，大头是 `relations_by_source`（≈60%）+ `relations_flat`（≈40%）
  —— 两者是同一批关系的两份投影但**都有消费者**（`app.js` 主用 + 兜底、`graph-module.js`），
  删它们要改前端兜底 = **改契约**，所以**一个字节都没动**。删它的理由只有「**零消费**」这一条。
  ⚠️ 附带一个**分母陷阱**：只算 `metadata` 那一块它占 **35.2%**（6 词 147.0 → 226.8 KB），
  放回整条响应只剩 **2.7%** —— 同一个字段两个分母差 13 倍）
  → **第二十九次递增**，`API_VERSION` = **V11.62**。
  **V11.63 后端也动了**（`web_api.py` 的 `query_word_metadata`）：`merged` 里补
  `pos_labels`（与 `pos_list` **同序等长**，复用 `pos_norm.pos_label()` 这一份唯一权威）。
  前端顶部词性标签与行内 `def.pos` 从此显示中文，**前端不存第二份英文→中文映射**；
  没配中文的码原样返回（`pos_label()` 的设计就是「宁可不译，不许猜」）。
  同一版把翻译的**显示**与**请求**拆开：`translateMode` = `off` / `ondemand`（默认）/ `always`，
  唯一闸门 `applyTranslateModeOnWordLoad()` 只有 `always` 自动翻 —— 旧版在 `handleSearch` 里
  **无条件**调 `translateDetailContent()`，关掉双语只是「看不见」，请求照发（每词 7 条））
  → **第三十次递增**，`API_VERSION` = **V11.63**。
  **V11.46 没有任何后端改动**（只改前端两处：`index.html` 的 in-DOM 模板少一个 `]`、
  搭配语料名改读 `stats.corpus`）—— 那一版做的是**真实浏览器验收**（V11.32～V11.45），
  修的是**整站白屏**：那个 `]` 让 Vue 的**整份**模板编译失败，`App` 拿不到 render 函数，
  从 V11.27 起 **19 个版本**在真实浏览器里都是一张白页 —— 而 `/` 一直是 200、HTML 一直完整、
  后端探针全绿、无头自查读代码不编译模板、控制台只有一条 `[Vue warn]`、`pageerror` 为空。
  第二处是搭配面板把语料名写死成「Brown」（后端 `stats.corpus` 早已是 `brown.zip+OANC`），
  同一页的词族徽章写着「Brown + OANC」，自相矛盾。
  **`API_VERSION` 不变，仍是 V11.45** —— 这是 V11.19 起「两套号相同」的第一次破例；
  静态侧新增守卫 `tests/check_template_expressions.py`（22 项））
- **形态**：**模块化单体**。一个仓库、一个进程、一个前端。
  不用微服务——单人开发，运维成本扛不住；规模也未到（微服务的讨论线在 10 万行以上）。
- **技术**：Python 3 / Flask（无框架升级计划）；前端 Vue 3 **CDN 方式，无构建步骤**。

---

## 2. 分层与模块边界

```
┌─ 前端 frontend/vue_latest/ ──────────────── 29 个业务模块 + 10 个 composable + app.js，全局挂载，无构建
│    constants → utils → api → use-shell/search/ai/graph/vocab/quiz/lookup/sync/detail/local-ui
│    → vocab-module-v2 → anki → speech → ai → morphology
│    → graph → vocab-sync → cloze → quiz → report → plan → ai-advice → family
│    → sense-tag → collocation → ecdict → wordnet → uspron → origin
│    → degree-scale → ai-settings → app
│    末尾几个的顺序有实际约束：ai-advice 要用 report 的 getStudyReport；
│    family 要用 vocab 的 addToVocabBook / isInVocabBook 和 ai 的 switchTab
│    （三者都是**创建时**就从 ctx 上取的）；ai-settings 要用 ai 的 checkAIStatus；
│    cloze 要排在 quiz 之前（quiz 会调 ctx.clozeAnswerMatches）。
│    **唯一来源是 `frontend/vue_latest/index.html` 的 `<script>` 顺序** ——
│    无头回归直接解析它，别在这张图里手抄第二份（抄了就会漏掉最后一个）。
├─ 服务层 web_service/ ────────────────────── Flask，1 个主入口 + 2 个蓝图
│    web_api.py（主入口，直接写 SQL 查库）  vocab_sync.py（单词本）  word_family.py（词族）
│    ai_helper.py（LLM）  pos_norm.py（词性唯一权威）  brown_corpus.py（语料读取唯一实现）
│    collocation.py（搭配查询层）  ecdict.py（ECDICT 补充查询层）  register_taxonomy.py（语域表）
│    oewn.py（词网义项查询层，V11.40）  us_pron.py（美式读音查询层，V11.41）
│    db_guard.py（**主库连接唯一出口**：只读打开 + 启动五道闸门，V11.76）
│    paths.py（**平台路径唯一出口**：资源根 / 用户可写目录 / 日志 / 可写库，V11.77）
│    opendb.py（**SQLite 打开唯一出口**，V11.83：按文件头判明文/密文，
│         收口 19 处 connect / 15 处 except / 6 处 row_factory；异常并成元组导出）
│    dbkey.py（密钥入口，V11.83：env → 资源根 → 用户目录，只出 raw key，只报来源不报值）
│    watermark.py（作者签名，V11.82：只有 MARKER + ID，没有明文、没有编码器）
│    prefix_search.py（**前缀搜索唯一出口**，V11.84：`LIKE 'p%'` → 开区间扫描，
│         判据是 `p <= s < p[:-1]+chr(ord(p[-1])+1)`；上界算不出来时退回 LIKE）
│    datacheck.py（**词库完整性对账唯一出口**，V11.86：读 `DATA_VERSION.json`
│         比 9 个库的字节数，`--deep` 才算 sha256；纯 stdlib、不建库连接，
│         所以主库坏掉时它照样能回答）
│    ai/（**AI 后端唯一出口**：config.py 模式与优先级 / providers.py 三家后端 + 真探针
│         / __init__.py 门面；**不碰数据库、不碰 prompt**，V11.78）
│    console_io.py（输出编码安全化——**所有可执行入口模块必须在 import 阶段调一次**）
│
├─ 构建期工具（离线跑，不在线上服务里）─────
│    data_processing/（建库流水线）  morpheme_processing/（生成 rules/ 的规则与标注）
│    rules/（morpheme_variant_rules.json 等，运行时只读消费）
│
├─ archive/ ──────────────────────────────── 遗留代码快照，不参与任何链路，勿引用
│    static_old/（V10 旧前端，1.24 万行）  query_engine/  app.py（旧版独立入口）
│
└─ 数据层 data/ ─────────────────────────── 9 个库，职责严格分开（见第 4 节）
```

### ⚠️ 查询层的真相（曾经最容易猜错的地方，2026-10-16 已归档）

**`web_api.py` 从来不经过 `query_engine/`**。它自己直接 `sqlite3` 连库、写原生 SQL
（五源联合检索的逻辑就写在 web_api.py 里，靠 `relations` + `relation_categories` 表）。
`query_engine/`（约 2400 行）只被旧入口 `app.py` 使用过，两者已一起移入 `archive/`。

结论：
- 改查询行为 → 改 `web_api.py`
- `archive/` 里的东西**只是历史快照**，里面的 import 路径已失效，**不要运行、不要引用**
  （唯一例外：T4 盘点 V10 丢失功能时要读 `archive/static_old/` 作参考）
- 这一条是 2026-10-16 写架构文档核对代码时才发现的——**正是"架构没显式化，AI 只能靠猜"的活例子**

### 前端模块契约（唯一的模块间通信方式）

- 每个模块 = `js/xxx-module.js`，定义 `window.createXxxModule(ctx)`，**返回一个对象**（方法 + ref）。
- **模块之间不互相调用**。所有跨模块通信都经过 `ctx` 这个共享上下文对象。
- `app.js` 是**唯一的调度者**：创建各模块 / composable → 把返回值合并进 `ctx` → 在 `setup()` 里
  展开进 return，暴露给模板（当前 **519** 个名字 / **149** 项关键接口）。
- **setup 的领域状态可以抽到 `js/use-xxx.js` composable**（V11.136 起）：
  `window.createXxxSession()` 只建 ref/computed 与纯逻辑，不建 app、不发请求；
  app.js 调用后解构并继续负责编排。`use-search-session.js`（搜索状态 + 历史）、
  `use-ai-session.js`（AI 对话/设置）、`use-shell-session.js`（标签页 / 快捷词 /
  存储提示 / 免责 / 帮助）与 `use-graph-session.js`（图谱 / 关系筛选 / 节点信息框）、
  `use-vocab-session.js`（单词本 / 复习 / 报告 / 计划 / AI 建议状态）、
  `use-quiz-session.js`（测验 / 挖空状态）、
  `use-lookup-session.js`（词族 / 搭配 / 共现 / ECDICT / WordNet / 美音面板状态）、
  `use-sync-session.js`（云同步 / 导入状态）、
  `use-detail-session.js`（释义分组 / 构词法状态）、
  `use-local-ui-session.js`（音效 / 语音录音 / 例句折叠 / 旧收藏提示）是第一批。
  composable 必须排在 `utils.js` 之后、
  `app.js` 之前，由 `tests/check_composables.py` 钉住返回键与加载顺序。
- **边界评估（V11.136 实测，含 ctx 之后的内联段）**：`app.js` 的 setup 已无
  `ref` / `reactive` 领域状态（`tests/measure_app_ownership.py` 现在扫整个 setup，
  不再只看 `var ctx` 之前）；只剩 **18 个 computed**（词条派生展示值）与
  **13 个方法**（搜索编排 / 导入 / 词族 / 音效 / 复制 / 整词翻译），`ctx` 190 键 /
  `return` 188 键，`app.js` 1,780 行。结论：**不再继续拆 composable**——再拆只会把
  编排切碎；后续若动，应是「方法下沉到模块」而不是新建状态层。
- ⚠️ **耦合的真实形状（2026-12 实测，别凭感觉猜）**：读 `app.js` 核心 ref/方法的有
  **208 个点 / 29 个模块**（V11.136 复测；V11.134 是 206 / 29；V11.79 是 180 / 21；
  V11.73 是 179 / 20；V11.29 首次量是 171 / 18；V11.72 是 176 / 19），而模块↔模块的
  ctx peer 点现为 **257 个 / 30 个消费模块**
  （V11.136 抽 composable 后提供方从 app.js 变成 `use-search-session.js` /
  `use-ai-session.js` / `use-shell-session.js` / `use-graph-session.js` /
  `use-vocab-session.js` / `use-quiz-session.js` / `use-lookup-session.js` /
  `use-sync-session.js` / `use-detail-session.js` / `use-local-ui-session.js`，依赖面没有新增，只是归属更诚实）。也就是说 `ctx` 主要是
  **共享状态中心**，不是网状依赖。
  （复现：`tests/measure_ctx_surface.py` / 冻结契约 `tests/ctx_peer_contract.json`）
  谁依赖谁已冻结成快照 `tests/ctx_peer_contract.json`，`tests/check_ctx_contract.py` 检查漂移；
  数字可用 `tests/measure_ctx_surface.py` 复现（**这两个脚本共用同一份分析实现**）。
  禁止事项：**不许出现与 `ctx` 同名的局部变量**（真实事故：`ai-module.js` 里
  `var ctx = initAudioContext()`，让 6 个 AudioContext 的 API 被静态分析读成 ctx 依赖）。
- `index.html` 里的 **`<script>` 顺序就是依赖顺序**，不能乱动：
  constants → utils → api → **use-* composables** → vocab-module-v2 → anki → speech → ai → morphology →
  graph → vocab-sync → **cloze** → quiz → report → **plan** → **ai-advice** → **family** →
  **sense-tag** → **collocation** → **ecdict** → **wordnet** → **uspron** → app
  （`cloze-module.js` 要排在 `quiz-module.js` **之前**：quiz 的 `submitAnswer` / `startClozeQuiz`
  会调 `ctx.clozeAnswerMatches` / `ctx.fetchClozeSentences`；
  `plan-module.js` 要用 `vocab-module-v2` 的 `countNewLearnedToday` / `getTodayNewWords` /
  `getTodayReviewWords` / `saveVocab`；
  `ai-advice-module.js` 要用 `report-module` 的 `getStudyReport` 和 `ai-module` 的 `aiEnabled`；
  `family-module.js` 必须排最后：它要用 `vocab-module-v2` 的 `addToVocabBook` /
  `isInVocabBook` 和 `ai-module` 的 `switchTab`——这些是**模块创建时**就从 `ctx` 上取的）
  ⚠️ **这份顺序的唯一来源是 `index.html` 本身**：无头回归不再手抄一份，而是解析它（V11.29）。
  以前两处各写一份且互不校验 —— 顺序错时回归会照自己那份跑，**照样全绿**。
  回归同时查「`js/` 下有文件没被 index.html 加载」与「最后一个是 app.js」。
- **不用 ES Module**。全局挂载是刻意的，因为无构建。
- **暂不引入 Vite/TypeScript 构建链**（2026-12 决策）：当前规模与部署方式不值得换构建；
  类型先用 JSDoc `@typedef` + 文件头 `// @ts-check`（`jsconfig.json` 只给编辑器用，不参与运行）。
  等模块边界（composables 拆分）稳定、且确实需要路由懒加载/代码分割时再评估。

### 后端模块契约

- `web_api.py` 是**唯一入口**。`app.py` 是旧版独立入口（无 AI、无单词本、无词族），
  **别用它做验收**，也别往里加东西。
- 每个业务域一个 Blueprint，**在 import 时注册**，失败要降级而不是让整个服务起不来
  （参考 `VOCAB_SYNC_AVAILABLE` / `WORD_FAMILY_AVAILABLE` 的写法）。
- **每个蓝图拥有自己的数据库文件**，绝不共用可写库（见第 4 节）。
- **查询层不是蓝图**：`collocation.py` / `ecdict.py` / `polarity.py` / `zipf.py` / `oewn.py` / `us_pron.py`
  都是**只读查询层**（被 `web_api.py` 直接 import），各自只认自己的独立小库，
  启动参数 `--xxx-db off` 可整体关掉对应功能。**不许往主库写任何东西**。
- **WordNet 的字段 → `relation_type` → 分类槽 这条链只有一处定义**：
  `data_processing/wordnet_fields.py`（V11.32 新增）。`convert_wordnet_to_jsonl.py` /
  `integrate_wordnet.py` / `build_unified_index_v2.py` 以及测量脚本全部 import 它，
  **import 失败要炸，不许退回旧表**。为什么：这张清单曾被手抄在三处、其中两份只有 6 项，
  于是 11 个字段 / 30 万条关系**静默消失**（守卫 `tests/check_wordnet_field_map.py`）。

---

## 3. 十条数据流 + 五个子流（谁调用谁、数据怎么走）

> 面向“原始语料 → 离线构建 → 只读数据 → Flask → Vue”的端到端图见
> [`E2E_ARCHITECTURE.md`](E2E_ARCHITECTURE.md)；本节讲的是**请求期**的十条细流。

### 流 1：查词（只读）

```
浏览器 → api.js → GET /api/word/<w> → web_api.py（自己写 SQL）
        → 直接 sqlite3 → vocabulary.db
       ← JSON ←──┘（五源联合：kaikki/wordnet/etymology_db/unimorph/morpholex，
                    逻辑在 web_api.py 内，不经过 query_engine/）
```

`query_word_metadata()` 返回两个**互补**的视图（V11.34）：

| 字段 | 是什么 | 谁在用 |
|---|---|---|
| `merged` | 该词**全部行**的字段拍平去重后的结果（释义文本只有这一份） | 前端详情页、图谱 tooltip |
| `entries` | **逐条目**视图：`source` / `pos` / `pos_labels` / `pos_rank` / `definition_count` / `def_indices` | 释义分组（V11.34） |
| `definition_tags` | **义项级**语域 / 主题标签（V11.35），键是 **`merged.definitions` 的下标** | 每条释义下的标签 |
| `tag_stats` | `available` / `register_defs` / `topic_defs` / `topics_total` / `topics_shown` / `topics_hidden`（V11.35） | 汇总条 + **隐藏条数必须报出来** |
| `sources` | 每源**一个**对象 —— ⚠️ 同源多行会互相覆盖（实测挡住 144,884 行 = 6.09%），**已知缺陷**，只作兼容保留 | 无（前端只读 `merged`） |
| `origin` | **跨语言对应**（V11.71）：`direct`（`relation`/`language`/`term`）+ `cognates`（≤3）+ 两条**渲染好的中文行** `direct_text` / `cognate_text`；`etymology_origin.py` 由 `etymology_detail` **算出来**，原始结构仍不下发 | 详情页「🌱 词源」段落 |

⚠️ `origin` **不是** `etymology_detail` 的改名：后者 V11.62 起已从响应删除（纯白传），
`origin` 是**派生字段**（模板链按 继承 > 借自 > 仿译 > 派生 取第一条，同源最多 3 个，
中文串在后端拼好 —— 前端不许存语言名映射表，铁律 12）。有同源无直接来源时**照样出**同源行。

⚠️ `words` 表**一行 = 一个「词 + 词性 + 词源组」条目**，不是「一个词」：`bank` 13 行、`set` 13 行。
所以「这个词有几种词性/几个同形义」只能从 `entries` 读，从 `merged` 读不出来。
`entries[i]['def_indices']` 是**归属分区**（每句释义只归第一个收录它的条目），
不变量：`sum(len(def_indices)) == len(merged.definitions)` 且下标正好覆盖 `0..n-1`
（`tests/check_polysemy_split.py` §2 断言）。

### 流 1b：搭配查询（只读，独立小库，V11.36）

```
浏览器 → collocation-module.js → GET /api/word/<w>/collocations?limit=N
        → web_service/collocation.py → data/collocations.db（collocations + targets + meta）
       ← JSON ←──┘（left/right 各分 content / function 两组；门槛从 meta 读，不写死在代码里）
```

- **与流 1 完全解耦**：不 JOIN `vocabulary.db`，键是**词形文本**，所以库可以独立重建/删除。
- 缺库 → `available:false` + `reason:'db-missing'`；有库但该词没够门槛的搭配 →
  `reason:'no-data'`。**两种空状态必须分开**，否则「库没建」会被误读成「这个词没有搭配」。
- `limit` 是**显示上限**：`stats.pairs_total` / `shown` / `dropped_low_pmi` 三个数一起返回，
  前端把「另有 N 条未显示」显示出来（铁律 10：隐藏必须报数）。
- 排序口径**只有一处**：两组都「次数优先、PMI 做并列次序」。前端不许按 `pmi` 重排
  （无头回归第 24 节 24.2 断言这一条）。

⚠️ **`definition_tags` 的键与库里的 `def_index` 不是一回事**（V11.35）：
库里 `word_sense_tags.def_index` 是「**那一行**里的第几条」，API 的键是
「**跨行去重后** `merged.definitions` 里的第几条」。两者只能**按释义文本**对账
（`tests/check_sense_tags.py` §5），拿两个下标直接比必然假失败。
标签只挂在义项上、不挂在词上 —— 带语域的条目里 19.93% 只有部分义项带标签
（`bank` 第 5 条是俚语、第 1 条不是），按词打标会把整词说错。

### 流 1c：词典补充信息查询（只读，独立小库，V11.37）

```
浏览器 → ecdict-module.js → GET /api/word/<w>/reference
        → web_service/ecdict.py → data/ecdict.db（entries + inflections + meta）
       ← JSON ←──┘（音标 / 中文与英文释义 / 考试标签 / 柯林斯星级 / BNC·COCA 排名 / 屈折双向）
```

- **同样与流 1、流 1b 完全解耦**：键是**词形文本**，不 JOIN `vocabulary.db`，也不 JOIN
  `collocations.db`。三个派生库各自独立重建。
- 四种空状态，前端必须分开渲染（合成一种就是把「库没建」说成「查无此词」）：
  `db-missing`（缺库）/ `no-entry`（库里真没有）/ `inflection-only`（只有作为屈折形的记录，
  比如 `abacuse` 只作为某古语动词的变位出现）/ 正常。
- **`exchange` 列的 `0:` / `1:` 是元数据不是边**。`1:` 存的是**单字母类型码的拼接串**
  （`pd` / `s3` / `3s` / `s3d` / `ip`，共 12,006 条复合码）—— 必须**按字符拆**，
  不拆就与 `d:` / `p:` 反推出的边对不上，多出 11,416 条假边。
- **音标是两套记法，不许混**：ECDICT 给的是「英式音标（重音 `'`、长音 `:`）」，
  主库 `words.pronunciation` 是**真 IPA 的 JSON 数组**。所以响应里带
  `phonetic_scheme` 说明串，前端两个块分开显示，**不许拼在一起**。
- **原始串音标不清洗**：23 条带 `/` 或 `[]`（`'英 [bəˈruːk] 美 [...]'`、
  `'ĭnʹkrĭməns, IPA: /ˈɪnkɹɪməns/'`）。清洗规则要覆盖「斜杠是真内容」的情况
  （`'ɑ:md /ˈsɜːvɪsis/'` 是词组两个读音），越洗越错 → 改为标 `phonetic_raw: true`，
  界面加警示样式，页脚报总数。
- **`bnc_rank` / `frq_rank` 是排名不是频次**（越小越常见，截断在 50,000 / 47,062），
  前端文案必须带 `#`（`#3,332`），否则会被读成「出现 3,332 次」。
- **`dangling` 指针不静默丢**：1,260 个 `0:` 指向的原形不在 `entries` 里（`abacuse` /
  `accustome` 这类古语条目）—— 保留入库、写进 `meta`、接口下发、界面页脚显示。

### 流 1d：极性 / 语义韵（只读，独立小库，V11.38）

```
浏览器 → collocation-module.js → GET /api/word/<w>/collocations（**同一个接口，多两个字段**）
        → web_service/polarity.py → data/polarity.db（word_polarity + objective_word + meta）
       ← JSON ←──┘（每条搭配带 polarity；顶层多一个 prosody = 全量实词搭配的加权倾向）
```

- **不新开接口**：复用流 1b 的路由，因为语义韵本来就是「搭配的统计」，另开一个接口会让前端
  对同一个词发两次请求、还可能拿到不一致的两份搭配列表。
- **与主库、与 `collocations.db` 都不 JOIN**：键是**词形文本**，三个库各自独立重建。
- **语义韵必须用全量算**，不是 `limit` 条。所以 `collocation.py` 加了 `include_all=True`
  返回未截断的 `all_content`，**但 `CONTENT_MIN_PMI` / `CONTENT_POS` 判据仍然只有一份**
  —— 这个参数只负责「多给一份完整列表」，不负责重新判定谁是实词。
  `all_content` 是**内部用**的，接口层 `pop` 掉，**不下发**（无头回归第 26 节断言这一点）。
- **`usable:false` 时 `score` 必须是 `null`，不许给 `0`**：`0` 在语义韵里是一个有意义的值
  （「确实中性」），用 `0` 冒充「证据不足」等于**用 0 当挡箭牌**。门槛从 `meta` 读
  （`prosody_min_tokens=10` / `prosody_min_share=0.15`），代码里不写第二份，并原样下发
  给前端显示（「门槛 ≥10 次且 ≥15%」）。
- **分母是「有极性的次数」，不是「总次数」**：未标注的搭配词如果进分母，会被当成
  「极性 0」参与平均 —— 这正是 `kill` 被稀释成 +0.000 的原因。代表性另由
  `evidence_share = evidence_tokens / total_tokens` 表达，两个数一起给。
- **分数必须自带解释**：`drivers` 是按 `|极性 × 次数|` 排过的主导词（`bad` 的头号搭档是
  `good`×12），界面上分数旁边必须显示它 —— 否则 `bad ≈ +0.027` 会被读成「这个词褒贬中性」。
- 五种状态不许合并：`ok` / `low-share`（`polarity` 为 `null` 但保留 `polarity_raw`，`bank` 1/18）/
  `objective`（词典说义项全客观）/ `not-found`（词典没收，含 `the`/`of`/`to`/`and` 这类闭类词）/
  `db-missing`。后三者在界面上的文案**必须互不相同**。

### 流 1e：词网义项查询（只读，独立小库，V11.40）

```
浏览器 → wordnet-module.js → GET /api/word/<w>/wordnet?limit=30
        → web_service/oewn.py → data/oewn.db（synset / sense / synset_word / antonym / synset_example / synset_domain / meta）
       ← JSON ←──┘（每个义项：sense_key + 义项号 + head 组 + 同义词 + 例句 + 领域 + **义项级反义**）
```

- **为什么单独一条流，而不是塞进流 1**：它是**另一套体系**（Open English WordNet 2025），
  与主库的 kaikki/wordnet 词条**不做对齐**。塞进 `/api/word/<w>` 会让前端以为两边能一一对应。
- **键是 `sense_key` + `sense_no`，不是 offset**：offset 是 WNDB 文件的**字节偏移**，
  OEWN 一重排就全变（按它跟 SentiWordNet 对齐只中 **0.005%**）。所以 `oewn.py` 的返回里
  **除 `head` 外没有任何 `off` 字段**，守卫有一条专门抓「把 offset 发出去」。
- **查询层必须做同一个归一化**：库里存的是 `physical entity`（空格），而用户/别的模块
  完全可能拿 WordNet 原始写法 `physical_entity` 来查 —— `_norm_word()` 必须
  `replace('_', ' ')`，否则命中率从 **97.30% 掉回 57.84%**，而界面上只会说「没收录」。
- **义项序号不唯一**：形容词分主体（`a`）与卫星（`s`），`cosy` 有 **3 个 `sense_no=1`**，
  靠 `(ss_type, head)` 才能区分 → 界面必须同时显示 `head` 组，否则「义项 1」会出现三个。
- **拍平成词级就是错**：本流存在的全部理由是「同一个词不同义项的反义不同」。
  `buy` 的「购买」义项 → `sell`，名词义项「划算的买卖」→ **没有反义**；
  主库给的是 `cheap`（副词义项的对手）。守卫 §3 与无头第 28 节各钉一次。
- 缺库 → `available:false` + `reason:'db-missing'`（不是 500，也不拿空列表冒充「没有义项」）；
  查不到 → `reason:'not-found'`，文案必须写「**不等于**这个词没有词义」。

### 流 1f：美式读音查询（只读，独立小库，V11.41）

```
浏览器 → uspron-module.js → GET /api/word/<w>/pron-us
        → web_service/us_pron.py → data/cmudict.db（pron + meta）
       ← JSON ←──┘（首读音 ipa + readings[] 全部读音 + scheme / scheme_short / stress_note）
```

- **为什么单独一条流**：它是**音标的第二套体系**（美式 vs ECDICT 的英式），两份只重合 **23.13%**
  —— 谁也不是谁的超集。**并列显示、不做对齐**（猜出来的对齐比没有更糟）。
- **`ARPAbet → IPA` 只在 `us_pron.py` 一处实现**（15 元音 + 24 辅音 + 68 个合法音节首）：
  接口**只出 IPA，一个 ARPAbet token 都不出**，前端一处音素表都没有。
  守卫与无头各钉一次（无头还扫前端代码里的 IPA 字符与 ARPAbet token 必须是 0）。
- **重音按「最大音节首」放**：从元音往左找**最长的合法音节首**再放 `ˈ`/`ˌ`
  —— 否则 `dictionary` 会变成 `/dˈɪkʃənˌɛri/`（错），`singer` 会变成 `/ˈsɪ.ŋɚ/`（`ŋ` 永不做音节首）。
- **重音只有三级，照源保留**：1,518 个复合词源里两个都是 `1` → 转写就出两个 `ˈ`（`ice-cream`）。
  **不擅自降成 `ˌ`** —— 那是改源，不是转写。8 个成音节辅音词（`hmm`）没有任何重音数字。
- **多读音不裁剪**：`read` 两套、`the` 三套、`either` 两套全部下发（`variant` 0..n-1），
  前端只把**首读音**放主位，其余列在 `readings` 里 —— 裁剪 = 替用户决定哪个读音重要。
- **不做归一化**（与流 1e 相反）：源已全小写、连字符写法与主库一致，
  实测「连字符→空格」反而少命中 **206** 个词形。**归一化要按源的形态量，不是通则。**
- 缺库 → `reason:'db-missing'`；查不到 → `reason:'no-entry'`；坏读音 → `reason:'bad-row'`
  （**宁可不显示，也不显示半个音标**）。


### 流 2：单词本（读写，独立小库）

```
本地操作 → vocab-module-v2.js（localStorage 缓存）
        → vocab-sync.js（变更防抖 1.5s 上传）
        → POST /api/vocab/sync → vocab_sync.py → vocab_user.db
拉取相反：服务端为准，覆盖本地。
```

### 流 3：词族（只读，派生索引）

```
family-module.js → GET /api/word-family/status        ← 先问索引建没建（V11.17 起）
                 → GET /api/word-family/<w>?limit=20  → word_family.py
                 → word_family.db
                     ├─ family_stems（词干反查索引，19.2 万词干 / 88.8 万对）
                     └─ word_freq（语料词频，21,569 词 —— V11.39 起是**第二信号**）
                 → web_service/zipf.py → data/wordfreq.db（当代词频，排序**第一信号**，V11.39）
                 → vocabulary.db（取音标 / 释义 / 义项数，只读）
     一键加入词表 → addToVocabBook() → 流 2（单词本）→ 自动同步
```

**规则**：主库 `vocabulary.db` **只读**。任何新的派生数据都建**独立小库**，
不要往主库加表、加索引——它是构建产物，随时可能被重建。

**词族的降级规则（V11.17 定）**：词族索引是可重建的派生物，没建不该让界面崩，
也不该拿 503 去砸用户。前端必须先 `/status`，`ready=false` 时**只提示、不再发第二个请求**
（`family-module.js` 的 `ensureIndexChecked`；`tests/verify_frontend_headless.js` 第 11.3 节
用请求计数把这条钉住了）。

**词族的排序规则（V11.18 定，V11.39 改第一信号）**：members 的顺序是
**Zipf 当代词频 → Brown 次数 → 义项数 → 共享词干数 → 词长 → 词形**（`_rank_key`）。
排序是**这个功能的成败所在**：只共享一个词干时所有候选同分，若拿"词短优先"当次序，
`aport` 会赢过 `transport` —— 冷僻词挤掉常用词，功能就废了。

- **为什么换掉 Brown 当第一信号**：不是「Brown 不准」，而是**覆盖率**。抽 400 个词族 /
  32,813 个候选成员实测，Brown（1961）命中 **931 = 2.84%**，wordfreq 命中 **7,204 = 21.95%**
  —— 过去 **97% 的成员根本没有词频信号**，实际排在按「义项数」。
- **只做字典序，绝不相加**：Zipf 是对数刻度（0–8），Brown 是次数，量纲不同，相加就是伪造精度。
- **Brown 仍排第二**（V11.39 起不再是主信号）：词表里 `zipf` 只有 **562 个不同取值**
  （`1.01` 上并列 3,507 个词），长尾并列要靠 Brown 的次数才分得开。
- **降级是分级的**：`wordfreq.db` 缺失 → `ranking='corpus-freq'`（回到 V11.18 行为）；
  `word_family.db` 的词频表也没了 → `senses-only`。`status.ranking` 与 `signals.ranking_text`
  如实报当前口径，**界面文案由接口下发，前端不写死**。
- 词频源 `data/sources/brown.zip`（Brown 语料）**只统计小写形式**，
  这顺带补上了主库 `pos_list` 漏标专有名词的缺口（`newport` 标的是 `noun` 而非 `name`）。
- ⚠️ **判「词频表在不在」不许用 `bool(freq)`**：`crypt` 族 184 个候选在 Brown 里命中 **0** 个，
  用它判会让同一份库在不同词族上给出不同的 `ranking`。用 `_has_freq_table()`
  （`SELECT 1 FROM word_freq LIMIT 1`）。


**词族的词根·词缀判定（V11.28 定）**：`stem_of()` 会把派生词缀也归一成「词干」，
于是 `ness`（10,848 词）/ `abl`（4,208）/ `less`（3,804）/ `ment`（1,310）这类**词缀冒充起词根**，
「同族词」就变成了同后缀的一堆无关词（`happiness` → `business / darkness / weakness`）。
`classify_roots()` 用两条**量出来的**判据把词干分成「能当词根」与「其实是词缀」：

1. **规模上限 `MAX_ROOT_FAMILY = 1400`** —— 82 个真词根样本最大 1,292（`pseud`），
   词缀/重构形最小 1,451（`bil`），`[1292, 1451]` 是空档；上限还一次兜住没法枚举的
   PGmc/PIE 重构形（`yet` 6,217 / `idd` 3,081…）。
2. **词缀表 `AFFIX_STEMS`（14 条）只补 674–1394 段** —— 这一段词缀与真词根**规模分不开**
   （`hood` 674 是后缀，`phot` 1,181 / `form` 665 却是真词根），只能逐个列。

**铁律：一份「已有的清单」不等于「能直接拿来用的清单」。**
项目里本来就有 `rules/morpheme_variant_rules.json`（15 前缀组 + 10 后缀组），
但它是**前缀**变体表 —— 实测 `sum`(91) / `por`(103) / `com`(68) / `con`(86) 这些前缀词干
**恰恰是合法的具体词根**（assume / pore / come / cone 各一族）。直接拿去当停用表会**毁掉真词族**，
所以加了**反向断言**把它钉住（`sum`/`por`/`com`/`con`/`red` 不许进 `AFFIX_STEMS`）。

**铁律：降级不许静默。** 整族只剩词缀时**照常给结果**，但返回 `family_kind='affix'`
并在界面明示「共享的是词缀、未必同源」；被判掉的词根连**规模与理由**一起放进
`roots_ignored` 返回。静默少几个词根，用户只会以为功能坏了 —— 与静默污染同样不可接受。
复现：`./venv_rag/Scripts/python.exe tests/measure_family_quality.py`（40 词前后对照，28% → 0%）。

**词族的拉丁前缀归一（V11.30 定）**：上面那层治「词缀冒充词根」，这一层治**反过来**的病 ——
词源链里**只给了带前缀的拉丁形态**的词，`stem_of()` 归不出词根：

```
export   →  target 只有 exportare（= ex + portare）    →  归出 export    ✗
support  →  target 只有 supportō  （= sub + portare）  →  归出 support   ✗
import   →  target 含 portō                            →  归出 port      ✓
report   →  target 含 portāre                          →  归出 port      ✓
```

`build_index()` 因此加**第二遍扫描**：剥一个前缀，要求剩下的形态**本身是语料里已存在的 target**
（`prefix_variants()`），再经 `prefix_link_ok()` 的六条准入判据，命中就往 `family_stems` 补一条边
（形如 `(port, export)`）。`get_roots()` 再把这类派生词根并进来 ——
**判据只有一份实现**（建索引时算好写进索引），查询侧只读、不重算。

三条判据**都是量出来的**（`tests/measure_family_prefix_gap.py`：`--mode strip` / `--mode chain` 两口径对照）：
1. **chain**：剥完的形态必须本身就是语料的某个 target（不猜前缀，而是问语料承不承认这个形态）；
2. **正字法对齐**：词根必须**正好从被剥前缀的位置开始**（否则 `adespota` 会被 `de` 剥出 `spot`）；
3. **词根不许本身是前缀形体**（`PREFIX_LIKE`）：否则 `expert` 会接上 `per`(699)。

⚠️ **反面教材记在这里**：先做的宽口径版本（56 个前缀 + 只要求「词干是已有词根且字面在词里」）
新增 **43,619 对 / 覆盖 36,689 词（9.20%）**，接上的头号「词根」是 `mun`(+768)（例词 `autoimmune` / `anticommunism`）
—— **全是字母巧合**，整体否掉。**只在落点已经是合法词根（规模 ≥ `PREFIX_ROOT_MIN = 20`）时才接，
永不发明新词根**。实测：88.8 万 → **89.3 万**对（新增 5,145 对 / 5,113 词 / 1,116 个词根）；
**第一遍的边集合差集为空**（基础索引一字未动）；V11.28 的词族质量仍是 **0/40**。
复现：`./venv_rag/Scripts/python.exe tests/measure_family_prefix_gap.py`

### 流 4：翻译（只读，外部依赖可选：没有模型时前四层照常工作）

```
详情页双语面板 → api.js WordAPI.translate() → POST /api/translate
                                          → 受控模板 / 词条直查 / 术语表 / 翻译记忆（**都不需要模型**）
                                          → ai_helper._chat() → 按 --ai 模式选后端 → Ollama /api/chat
                                          → 迷你词典 _MINI_TRANSLATIONS（只做「真命中」兜底）
```

**V11.78 起「模型」是一个显式状态**（`--ai off|local|online|auto`，见 `web_service/ai/`）：
`--ai off` 时**前四层一条都不受影响**（§7 断言假 Ollama 调用次数 delta = 0），
只有「四层全未命中 + 又没模型」才 503，且 `ai_error` 明写「当前为无 AI 模式」——
**不是**「无法连接 Ollama」。这跟 `AI_HELPER is None`（import 失败，400）是两件事。

**V11.79 起这个状态在界面上改**：顶栏「⚙️ AI 设置」→ `ai-settings-module.js` →
`api.js` 的 `AIConfigAPI` → `GET` / `POST /api/ai/config`（后端一行未改）。
**前端不持有 Key**：`describe()` 连长度都不回传，所以界面上的掩码是**常量** `••••••••`，
不是「把真 key 截几位」。**没有任何一条链路允许浏览器直连厂商** —— 厂商域名在前端只出现在
`PRESETS` 下拉里（且必须 `https://`），真正发请求的永远是后端，
守卫 `tests/check_ai_settings_frontend.py` §1～§3 把这三件事钉在源码级。

**接口契约（V11.19 定，`tests/test_translate_contract.py` 钉住）**：

| 情况 | 状态码 | `translation` | `source` | `success` |
|---|---|---|---|---|
| AI 翻译成功 | 200 | 中文译文 | `ai_qwen` | `true` |
| AI 失败 + 迷你词典**命中** | 200 | 词典里的中文 | `local_dictionary` | `true` |
| AI 失败 + 词典**未命中** | **503** | **`''`** | `unavailable` | `false` |
| 空输入 | 200 | 原样 | `empty` | `true` |

**铁律：`translation` 字段里只能出现译文，绝不能出现原文。**
V11.19 之前失败时会 `dict.get(text, text)` 把英文原样返回、HTTP 还标 200，
前端就把英文渲染进了中文栏 —— 用户看到的现象是「英文翻译不出中文」（详见 VERSION_HISTORY V11.19）。

**为什么超时值是 180s 而不是 60s**：本机 Ollama 空闲 5 分钟卸载模型，
冷启动重新加载 7B 权重实测 **45~55s**，旧值 `timeout=60` 只留 5s 余量，
**空闲后第一次翻译几乎必然超时**。每次请求带 `keep_alive='30m'` 让模型常驻，
把冷启动的 50s 压回 1~5s。两个值可用 `ETYMOLOGY_TRANSLATE_TIMEOUT` /
`ETYMOLOGY_TRANSLATE_KEEP_ALIVE` 覆盖，慢机器不必改代码。

**前端的降级规则（V11.19 定）**：拿到 503 时**不显示原文**，改显示
「翻译失败，点击重试」（`.failed` 红字样式），点一下调 `retryFailedTranslations()`
**只补翻失败的那些**，成功的条目和已加载的词条数据都不重查。

### 流 5：AI 建议（只读，外部依赖可选：没有模型时只给「已检索到什么」）

```
报告页「🤖 AI 诊断与建议」→ ai-advice-module.js
   ├─ 取数：getStudyReport()（V11.14 报告）+ quizResults（V11.13 测验错题）
   ├─ 组装：buildStudyPrompt() / buildWrongPrompt() / buildMemoryTipPrompt()
   └─ POST /api/ask → ai_helper.ask() → 按 --ai 模式选后端
三个单词列表的「💡 记忆」→ askMemoryTip(word) → POST /api/ask（同一通路）
```

**没有模型时 `/api/ask` 仍是 200**：`answer: null` + `answer_available: false`，
而 `citations` / `morphology` / `keywords` 照旧填 —— 前端据此显示
「库内已检索到：关键词 … ｜ 可引用条目 N 条 ｜ 耗时 …」。
**`answer` 为 `null` 与「⚠️ 失败文本」是两件不同的事**，前端不能合并成同一句报错。

**数据来源铁律**：难词一律取自 `getStudyReport().hardWords`（ef 升序 + 答错次数降序），
错题取自 `quizResults`。**不要用 `w.difficulty`** —— 那是 V10 的字段，V11 数据结构里不存在
（旧版正是靠它挑难词，照抄会永远显示「0 个难词」）。

**失败规则（V11.21 定，`tests/verify_frontend_headless.js` 第 14 节钉住）**：

| 情况 | 是否发请求 | `adviceText` | `adviceError` |
|---|---|---|---|
| 正常 | 是 | AI 回答 | `''` |
| AI 未启用 | **否** | `''` | 说明未启用 |
| 单词本为空 | **否** | `''` | 说明先导入单词 |
| 没有难词也没有错题 | **否** | `''` | 说明先复习/测验 |
| 后端非 2xx | 是 | **`''`** | HTTP 状态 + 后端 `error` |
| 网络异常 | 是 | **`''`** | 「请求失败：…」 |

**铁律：任何失败路径下 `adviceText` 必须为空。** 这是流 4「失败不得伪装成成功」
同一条规则在前端的延伸 —— 不要用「（请稍后重试）」这类占位内容去填内容区。
空数据**在发请求之前**就拦下，因为 AI 对着空数据只会编。
`advicePrompt` 会把实际发给 AI 的 prompt 留在界面上（可展开），
建议不对时能分清是数据问题还是模型问题。

### 流 6：每日学习计划（只读 + 一处可写，纯前端）

```
单词本「📅 每日计划」→ plan-module.js
   ├─ 取数：vocab-module-v2 的 getTodayNewWords / getTodayReviewWords /
   │        countNewLearnedToday / countReviewedToday（**同一套口径，不另算一份**）
   ├─ 算：今日目标、进度、逾期、按目标日的预测
   └─ 写：只有一处 —— saveStudyPlan() 改「每天新词数」，并反推 planDays / targetDate
```

**铁律 1：口径必须同源。** 计划页的每一个数字都来自 vocab-module-v2 的那几个函数，
**不许自己再遍历一遍 `vocabWords` 另起一套**。V11.22 修掉的三处缺陷（见 VERSION_HISTORY）
全是"两处各算一份、结果对不上"造成的：界面上写「每天 N 个」，实际是「每批 N 个」；
顶部「今日待学」按全局档位封顶，列表按当前词表。

**铁律 2：不编数字。** 不做「预计需要 X 分钟」这类估算 —— 秒数/速度没有真实依据。
页面上每个数都要能在两处以上对上。

**铁律 3：「范围一变就同步」必须挂在 ref 上，不能只包一层函数。**
`planFormDailyNew` 是 `activeDeckId` 的派生视图，所以切表后必须重新同步；
同步挂在 `watch(activeDeckId, …, { flush:'sync' })`（app.js）——
这是**唯一**入口。不能只给 `setActiveDeck()` 包一层：模板里的
`<select v-model="activeDeckId">` 直接改 ref、根本不经过它（V11.23 就是这么写坏词表的：
下拉框切表 → 输入框留着旧范围的 30 → 保存把新词表写成每天 30 个、目标日落到过去）。

**恒等式（`tests/verify_frontend_headless.js` 第 15 节逐条钉住）**：

```
今日新词：目标 = 已完成 + 待完成
           其中 目标 = min(每日新词数, 未开始学的 + 今日已学)
                已完成 = countNewLearnedToday()
                待完成 = getTodayNewWords().length
今日复习：目标 = 已完成 + 待完成   （复习无配额，天然成立）
```

⚠️ 目标里的 `+ 今日已学` **不能省**。省掉后靠「目标不得小于已完成」也能兜住大多数情况，
**只有一种形状能把它区分出来：未开始的新词数正好等于今天已学数** ——
这个边界用例是第 6 次假绿检验补进去的（前 5 次没抓到）。

**失败与空数据规则**：一个词都没有时不显示任何建议、不显示任何数字（`empty` 标记）；
保存非法值（非 1~200 整数）时只报错、**一个字段都不改**；
「全部单词」范围只写全局档位，**不许误写到某个词表上**；
没落后于目标日时点「按目标日调整」直接说明原因，不静默落回默认值。

---

### 流 7：加入单词本（**单一数据源**）

```
详情页「📒 加入单词本」按钮 ──┐
词族「加入当前词表」按钮 ─────┼─→ vocab-module-v2 的 addToVocabBook / removeFromVocabBook
批量导入 txt ────────────────┘        │
                                      └─→ vocabWords（唯一存储）
标签页角标 vocabBookCount = Object.keys(vocabWords).length
```

**铁律：一个概念只许有一套存储。**
V11.24 之前，界面上并存着两份含义相同的数据：详情页「⭐ 收藏」写 `vue_demo_vocab`（旧列表），
而标签页「我的收藏」的**内容**读的却是单词本 `vue_vocab_words`。
`toggleVocabBook()`（唯一正确的「加入/移出单词本」实现）写得完整，**却没有任何按钮调用它**。
症状极具欺骗性：**点收藏角标会变（因为角标也读旧列表），但标签页里的单词本一个词都不会多，
不报错、不白屏、机验也抓不到**。修法是把按钮接到唯一正确的实现上，并删掉整套旧实现。

**铁律：迁移存量数据时，宁可不动，也不要猜。**
`migrateLegacyFavorites()` 的边界（第 16 节逐条钉住）：
- 形态不认识（不是 JSON、不是数组）→ 返回 0 且**保留原键**，一个字都不动；
- 是数组就迁，原键改名 `vue_demo_vocab.migrated` **留备份而非销毁**；
- 迁移**必须走 `addToVocabBook()`**（自带「已存在返 false」），不许直接赋值 ——
  直接赋值会抹掉用户填过的释义 / 音标 / 复习进度 / 词表归属。

⚠️ 与流 4、流 6 同类：**这类缺陷不会抛错，只会悄悄不一致**。
唯一可靠的发现方式是**真的去点一次**（V11.24 正是浏览器实机验收挖出来的）。

### 流 8：词表导入导出（读写单词本 + 生成文件，纯前端）

```
Anki 导出的「Notes in Plain Text」 ─┐
普通 CSV / TSV / 纯词表 ────────────┼─→ anki-module 的 parseVocabText（**唯一解析实现**）
本页自己导出的 .txt / .csv ─────────┘        │
                                            └─→ importWordsFromText → vocabWords（流 2 / 流 7）
单词本「📤 Anki / 📤 CSV」→ exportVocab('anki' | 'csv')
   ├─ 取数：vocab-module-v2 的 wordsInActiveDeck（与「当前范围」同口径，不另写过滤循环）
   └─ 出文件：utils 的 downloadTextFile（图谱导出也走它 —— 文件名清洗只有一份规则）
```

**铁律：转义必须两边配对。**
「导出时给含分隔符 / 引号 / 换行的字段加引号」与「导入时引号内的分隔符不算分隔符、
连续两个引号还原成一个」是**同一个约定的两半**。只写一半，出的是
不报错、不白屏、机验也不会喊的那类错：

- CSV 不给含**全角逗号**的释义加引号 → 导入时 `，` 被当分隔符 →
  `n. 港口，港口城市` 变成 `n. 港口 港口城市`（词没串、标点串了）；
- TSV 不给含 `"` 的字段加引号 → 释义**以**引号开头时会被 Anki 当成被引起来的字段 →
  `"引号开头" 测试` 变成 `引号开头 测试`（引号被吃掉）。

所以第 17 节钉的是**往返不变量**（导出 → 导回 → 词 / 音标 / 释义逐字一致）——
它天然覆盖两侧；只分别测「导出对不对」和「导入对不对」会漏掉不对称。

**铁律：解析只许有一份实现。**
`parseWordList`（V11.9 的纯词表解析）与「Anki 文件解析」**不是两件事**，
只是同一件事多认几种写法。因此 `vocab-module-v2.parseWordList` 直接转发到
`parseVocabText`，并且**缺模块时显式抛错** —— 静默返回空数组的后果是
「点了导入，没有任何反应，也不报错」，排查起来比报错难十倍。

**铁律：不声明分隔符时逐行嗅探。**
用户手写的词表经常混着来（`biology 生物学` 与 `sad,伤心的` 同文件）。
若整文件定死一个分隔符，第二行会被读成「整个词」，释义直接丢。
只有 Anki 文件头明确写了 `#separator` 时才用统一分隔符。

**铁律：空的时候不产出文件。**
当前范围没有词时不生成 `.txt` / `.csv`，只给红色提示。导出一个只有表头的空文件，
用户到 Anki 里才发现，比当场被拦住更糟（同流 4 / 流 5 的「失败不得伪装成成功」）。

---

### 流 9：外部数据入口（**三个门，进出都要过形态检查**）

```
① localStorage  vue_vocab_words / _decks / _settings ─┐
② localStorage  vue_demo_history ─────────────────────┼─→ readStoreJson(key, kind)
③ 后端响应      GET /api/vocab/state 的 words/decks ───┘        │
                                                                ├─ 形态 OK → 进状态
                                                                ├─ 形态坏 → 不塞（空值启动）
                                                                │           + 原文备份 <key>__bak
                                                                │           + console.warn
                                                                │           + 顶部横幅 storageNotice
写回：任何落盘都走 writeStoreJson（配额满 / 隐私模式 → 返回 false，**不许当成功**）
```

**为什么单独立一条流**：这三个门以前是「解析完直接塞进状态」，于是坏数据**不会报错**，
只会静默变形 —— 而静默的数据故障是最难排查的一类：

- `vue_vocab_words` 存成数组（`[]` 恰好是「空单词本」最容易被写成的东西）→
  所有 `Object.keys(vocabWords.value)` 拿到空列表（复习 / 曲线 / 报告全空）；
  而加词是 `vocabWords.value['port'] = {...}`，落在数组的**非索引属性**上，
  `JSON.stringify` 不会带上 —→ **「加词成功、刷新就没了」**，且 `addToVocabBook` 返回 `true`。
- `vue_demo_history` 存成坏 JSON → 那处原本连 `try/catch` 都没有 →
  **setup 期抛错 = 整站白屏**，用户不知道是搜索历史把它搞崩的，也没有自救路径。
- 后端返回 `words: []` → 同第一种，而且前端「按服务端为准」会主动把本地好数据覆盖掉。

**铁律：凡把外部数据整块塞进状态，先验形态。**
「外部」包括 localStorage **和**后端响应 —— 后者形态同样不归前端管。
入口按**有几个门**数，不按「有多少地方可能出错」撒网：目前就是上表三个，
新增第四个门时同步加验，别让规则只活在这一版的代码里。

**铁律：坏数据不许静默。**
不塞进状态 + 备份原文 + `console.warn` + **界面横幅**（`storageNotice`，不自动消失、点击可关）。
悄悄把用户的单词本换成空的，比报个错恶劣得多 —— 他连「东西去哪了」都不知道。

**铁律：好数据不许被连坐。**
合法值必须原样保住，只有脏值才回落到默认（`constants.js` 的 `VOCAB_SETTINGS_DEFAULTS`，
默认值只留一份）。「读不出来就全清空」和「静默污染」同样是丢数据 ——
第 18.5 / 18.8 就是钉这一条：合法 `stage` 必须留下、`wordsPerDay: 'abc'` 才回落 30。

**铁律：值级脏值也要管（顶层形态对，里面照样能坏）。**
`wordsPerDay: 'abc'` 会让计划页一路算出 NaN（不报错、数字全乱）；
`ensureSm2Fields` 必须补齐 `history`（非数组 → `w.history.push` 直接抛错，「记得」按钮点了没反应）、
`reviewCount`（`++` 得 NaN → 统计静默变空）、`mastered`（**不能**用 `!!` ——
字符串 `'false'`/`'0'` 都是真值，会把「没掌握」算成「已掌握」，而掌握率直接喂给报告页）。

**测试形态是「重启不变量」**（第 18 节）：
坏数据下 `setup()` 不许抛错 + 加词 → 重启 → 词仍在。
它比单独断言「`readStoreJson` 返回了什么」强得多 —— 后者可以全绿而应用照样白屏。
第 18.11 单独钉云端那个门：`syncPull` 收到形态不对的响应必须**保留本地数据并算失败**。
（写这一节的测试时还顺手发现：云同步面板那 15 个名字是靠 `...spread` 进 `setup()` return 的，
**光读 `app.js` 根本看不出来缺没缺** —— 已把它们点名加进无头 harness 的关键接口清单。）


---

### 流 10：例句挖空出题（只读主库例句 + 生成文件，纯前端）

```
详情页/库内例句（主库 words.examples，13.7% 的词条有）
   └─ 取数：GET /api/word/<w>/metadata → WordAPI.getWordInfo(w).examplesList
        ↓ fetchClozeSentences(words)（并发 4 条泳道，结果按输入顺序还原）
      每个词：examples → splitSentences → isUsableClozeSentence
                        → pickClozeSentence（确定性）→ buildClozeItem
        ↓
quiz-module.startClozeQuiz()（状态机在 quiz 侧，取数/纯逻辑在 cloze-module）
   ├─ 出题 → submitAnswer → clozeAnswerMatches → 答对照样进 SM-2（流 2）
   └─ 零题时**不置 quizFinished**，用 clozeEmptyReason() 说明原因
导出：单词本/结果页 → anki-module.buildAnkiClozeTsv → downloadTextFile
```

**铁律：先切句，再筛。**
原始 `examples` 常常是**一整段**（多句挤在一个字符串里），直接按长度筛会砍掉一大半。
实测（`node tests/measure_cloze_coverage.js`，固定窗口各 1516 词，可复现）：
常用词样本 65.2% → **69.8%**（+4.6pp），全库窗口样本 24.4% → **28.3%**（+3.9pp）。
**凡是「一条记录里塞了多句」的字段，都要先切再筛。**

**铁律：择优必须确定性。**
同一份输入必须挑出同一句话（排序键：出现次数少 → 长度最接近 80 → 原序）。
不确定的输出**没法写断言**，用户也会遇到「刚才还能出的题，重来就没了」。

**铁律：零题不许伪装成「答完了」。**
一条题都出不来时 `quizFinished` **不许**置真（置真＝跳结算页）。
并且要把 **skipped（库里没有可用句）** 与 **failed（查询失败，可重试）分开报** ——
混成一个数，用户会以为"这些词都不行"。

**铁律：自己的导出不许被自己导入。**
挖空卡正文是 `{{c1::port}}`，用户很容易把它当词表导回来。
朴素解析会把 `{{c1::port}}` 读成一个"单词"，**不报错、不白屏**，只悄悄塞进垃圾。
所以解析器（认 `#notetype:Cloze`）**和**导入入口**各拦一道**，并给人话提示。
（同流 4 / 5 的「失败不得伪装成成功」：这里伪装的是"导入成功"。）

**空导出同样要两层拦**：调用方（无题 → 不生成文件）**和**格式层
（`buildAnkiClozeTsv` 返回 `''`）。只拦一层的话，另一层将来被别的调用方复用就会漏。

**Anki Cloze 格式的硬约束**：`#notetype:Cloze` + `#columns:Text`（**单列**，
Anki 会丢掉多余列）；`#separator` 必须写在 `#columns` **之前**。


---

## 4. 数据层（九个库，职责绝对不混）

| 库 | 角色 | 谁写 | 能否删 |
|---|---|---|---|
| `data/unified_db/vocabulary.db`（约 4.5GB） | 主数据：**238 万词条 / 141 万不同词形**（**494 万关系** / **516 万分类槽**，21 种 `relation_type`；V11.32 补导入后）+ **106.8 万行义项标签**（`word_sense_tags`，V11.35） | 只有 `data_processing/` 构建流程 | 可重建 |
| `data/vocab_user.db` | 用户单词本 | `vocab_sync.py` | 可删（用户数据！） |
| `data/word_family.db`（**79.3MB**） | 词干反查派生索引（89.3 万对，含 V11.30 前缀归一）+ 语料词频（**21,569 词**，V11.36 重建） | `word_family.py --build`（两遍扫描，约 45 秒；词频表可 `--freq-only` 单独重建） | 可随时重建 |
| `data/collocations.db`（6.4MB，V11.36） | **搭配网络**：149,123 行窗口共现（左 74,349 / 右 74,774）/ 10,628 个 target；另两张表 `targets`（词频+词性）与 `meta`（门槛与语料规模） | `data_processing/build_collocations.py --apply`（两遍流式，约 2 分钟） | 可随时重建（**不与主库 JOIN**） |
| `data/ecdict.db`（71.4MB，V11.37） | **词典补充**：770,611 条目（音标 218,065 / 中文 768,739 / 考试标签 14,942）+ 81,177 条屈折边；另两张表 `inflections`（`lemma,form,kind`）与 `meta`（11 键：门槛、sha256、dangling 数） | `data_processing/build_ecdict.py --apply`（一次全量读 CSV，约 1 分钟；**默认干跑**） | 可随时重建（**不与主库 JOIN**） |
| `data/polarity.db`（**1.8MB**，V11.38） | **极性 / 语义韵**：`word_polarity` **29,721** 行（有褒贬的词形：正 13,952 / 负 15,600 / 恰为 0 的 169）+ `objective_word` **53,089** 行（词典收录但义项全客观）+ `meta` **20** 键（三个门槛、sha256、坏行数、丢弃数） | `data_processing/build_polarity.py --apply`（流式读 13 MB 文本，约 20 秒；**默认干跑**；`--polarity-db off` 可整体关掉该功能） | 可随时重建（**不与主库 JOIN**，键是词形文本） |
| `data/wordfreq.db`（**9.6MB**，V11.39） | **当代词频**：`word_zipf` **289,023** 行（`word` 主键 + `zipf` + `band`）+ `meta` **21** 键（版本、许可、分档阈值、丢弃计数、`zipf_min/max/distinct`） | `data_processing/build_wordfreq.py --apply`（读 wordfreq 3.1.1 词表，约 30 秒；**默认干跑**；`--wordfreq-db off` 可让排序退回 Brown 口径） | 可随时重建（**不与主库 JOIN / 不落进 `word_family.db`**，键是词形文本） |
| `data/oewn.db`（**41.5MB**，V11.40） | **词网义项**：`synset` 107,519 / `sense` 185,129（对齐失败 0、重复 0）/ `synset_word` 185,129（去重后 127,311 词形）/ `antonym` 7,988 / `synset_example` 48,707 / `synset_domain` 14,699 + `meta` **27** 键。**义项级**是本库存在的唯一理由 | `data_processing/build_oewn.py --apply --oewn <解压目录>`（读 9.6 MB WNDB 文本，约 40 秒；**默认干跑**；`--oewn-db off` 可整体关掉词网义项块） | 可随时重建（**不与主库 JOIN**，键是「词 + 词性 + 义项序号」的**文本**；offset 只是内部检索列，**不是 ID**） |
| `data/cmudict.db`（**5.2MB**，V11.41） | **美式读音**：`pron` **135,166** 行（126,052 词形 + 9,114 条 `variant` 变体；`word` + `variant` 主键，`arpabet` 与 `phones` 两列）+ `meta` **22** 键（许可、源 sha256、音素表、音节首组合、口径说明）。**源生是 ARPAbet，查询层才转成 IPA** —— 库里一个 IPA 字符都没有，这样重转写不用重建库 | `data_processing/build_cmudict.py --apply`（读 3.6 MB 文本，约 5 秒；**默认干跑**；`--cmudict-db off` 可整体关掉美式音标行） | 可随时重建（**不与主库 JOIN**，键是词形文本；**不做归一化** —— 源已全小写且连字符写法与主库一致，实测「连字符→空格」反而少命中 206 个） |
| `data/degree_scale.db`（**84KB**，V11.73） | **程度级阶**：`scales` **187** 行（demelo 87 / crowd 79 / wilkinson 21）+ `members` **649** 行（447 个独立词形；`big \|\| large` 是同一档两行）+ `meta` 11 键（上游、许可、排序口径、三个总数、极词佐证数）。**档位 `rank` 升序 = 该极程度越深**；`pole` 是从文件名推的，只留库内**不下发接口**（佐证率仅 74.3%，铁律 52） | `data_processing/build_degree_scale.py --apply`（读 14 MB `scalar_adjs`，约 1 秒；**默认干跑**；`--degree-scale-db off` 可整体关掉级阶面板） | 可随时重建（**不与主库 JOIN**，键是词形文本；**不做归一化** —— 447 个词形全小写，仅 3 个带连字符） |

⚠️ 主库规模的**复现口径**（2026-10-17 V11.32 实测，别凭记忆写）：
```python
sqlite3.connect('file:data/unified_db/vocabulary.db?mode=ro', uri=True)
# words=2,380,743（词条）  count(distinct word)=1,412,855（不同词形）
# relations=4,940,254      relation_categories=5,156,540
#   （V11.32 前是 4,639,059 / 4,855,128 —— 增量回填 WordNet 11 个字段后 +301,195 / +301,412）
#   relation_type 共 21 种；**每个 relation 都至少有一条 category 行、主键无重复**
#   （V11.33 只改了反义那 25,365 条分类槽的 sub/detail/extra，relations 与分类槽**行数都没变**）
# examples 非空且非 '[]' 的 = 327,172（13.7%）—— kaikki 290,038 / wordnet 37,134
#   etymology_db / unimorph / morpholex 三个源**没有任何例句**（流 10 只能靠前两个源）
# word_sense_tags = 1,068,425（V11.35：register 195,854 / topic 872,571），覆盖 317,369 个 words 行
#   主键 (word_id, def_index, kind, tag)；kind 只有 register / topic 两种
```

⚠️ 搭配库的**复现口径**（2026-10-17 V11.36 实测，`data/collocations.db`，与主库无关）：
```python
sqlite3.connect('file:data/collocations.db?mode=ro', uri=True)
# collocations = 149,123 行（左 74,349 / 右 74,774；实词 90,071 / 介词·小品词 59,052）
# targets = 11,282 个（普通名/动/形且语料频次 ≥5）；其中 654 个没有任何搭配
# meta = 9 条：window=4 / min_count=2 / min_target_freq=5 / corpus_tokens=998,360
#              / corpus_files=500 / corpus=brown.zip / targets / rows / built_at
# 主键 (word, side, colloc)；**词形文本**，不是 word_id
```

⚠️ ECDICT 库的**复现口径**（2026-10-17 V11.37 实测，`data/ecdict.db`，与主库、搭配库都无关）：
```python
sqlite3.connect('file:data/ecdict.db?mode=ro', uri=True)
# entries = 770,611 行（有音标 218,065 / 有中文 768,739 / 有考试标签 14,942）
# inflections = 81,177 行（s 34,399 / i 12,992 / p 12,003 / d 11,537 / 3 8,834
#                             / r 850 / t 557 / f 5）
# meta = 11 条：rows / inflections / dangling=1,260 / phonetic_raw=23
#               / source / source_sha256 / built_at / license=MIT / …
# 主键 entries(word)；inflections 主键 (lemma, form, kind)；**词形文本**，不是 word_id
# ⚠️ 别把 `entries+inflections` 当「词条总数」—— 同形词在两个表里都出现是正常的
```
> 这张表里 **`bnc_rank` / `frq_rank` 是排名不是频次**（截断在 50,000 / 47,062，越小越常见），
> 前端文案必须带 `#`。`meta.dangling=1,260` 是「`0:` 指向的原形不在 `entries` 里」的条数，
> **保留入库并报数**，不是丢掉的坏数据。

⚠️ 极性库的**复现口径**（2026-10-17 V11.38 实测，`data/polarity.db`，与主库、搭配库都无关）：
```python
sqlite3.connect('file:data/polarity.db?mode=ro', uri=True)
# word_polarity  = 29,721 行（正 13,952 / 负 15,600 / 恰为 0 的 169）
# objective_word = 53,089 行（词典收录、义项全为 Pos=Neg=0）
#   两表互斥且并集完整 → 29,721 + 53,089 = 82,810 = 全部「单单词」词形
#   多词表达 68,082 与 含数字 634 合计丢弃 68,437（有 279 重叠，所以两个数不能相加）
# Σn_senses = 65,847 / Σn_polar = 40,669（n_polar 只数非零义项）
# share >= 0.25 的 28,585 行（0.25–0.5: 2,595 / 0.5–0.75: 5,339 / 0.75–1: 20,651）
# meta = 20 条：synsets=117,659 / objective_synsets=89,805 / bad_lines=1
#               / share_min=0.25 / prosody_min_tokens=10 / prosody_min_share=0.15
#               / multitoken_dropped / digit_dropped / unusable_terms / source_sha256 / …
# 主键 word（WITHOUT ROWID）；**词形文本**，不是 word_id
```
> `bad_lines=1` 是**如实记录**：源文件末尾有一行 `\t\t\t\t#\t`（6 列但 Pos/Neg 为空），
> 上一轮的 `measure_polarity_coverage.py` 用 `try/except ValueError` 把它**静默吞了**，
> 现在构建脚本数出来写进 `meta`。**库里所有数字都能被 `tests/check_polarity.py` §2 独立复算。**
> 本库**故意不做 synset 对齐**：OEWN 2025 与 SentiWordNet 按 offset 只中 **0.005%**
> （按「词 + 义项序号」才中 80.48%），所以极性只按**词形**聚合，语义韵里也不含 PMI。

⚠️ 当代词频库的**复现口径**（2026-10-17 V11.39 实测，`data/wordfreq.db`，与主库、词族库都无关）：
```python
sqlite3.connect('file:data/wordfreq.db?mode=ro', uri=True)
# word_zipf = 289,023 行（**纯 [a-z]+** 的那部分，见下面的 89.99%）
#   分档：very-common 1,061 / common 6,019 / normal 21,258 / rare 61,318 / very-rare 199,367
#   zipf_min=1.01  zipf_max=7.73  distinct_zipf=562  **恰为 0 的一条都没有**
# meta = 21 条：list_total=321,180 / kept=289,023 / dropped_union=32,157
#   dropped_has_digit=6,517 / dropped_has_apostrophe=18,792 / dropped_has_dot=2,213
#   dropped_non_ascii=5,185 / dropped_ascii_other=26,972 / zipf_zero=0 / package_version=3.1.1
#   band_edges=5,4,3,2,0 / band_labels / license_data=CC BY-SA 4.0 / license_code=Apache-2.0 / …
# 主键 word（WITHOUT ROWID）；**词形文本**，不是 word_id
# ⚠️ 五个 dropped_* **有重叠，不能相加**（相加 59,679 ≠ 并集 32,157）
```
> 三条边界，**都是数据事实不是 bug**：
> ① **`zipf = 0` 不是「很罕见」而是「查不到」** —— 词表里最低就是 1.01，一条 0 都没有。
>   所以 `web_service/zipf.py` 查不到时返回 `zipf: None` + `reason='not-found'`，**绝不给 0**。
> ② **只收纯 `[a-z]+`**：`iter_wordlist('en')` 给的 321,180 个 token **不是英语词表**
>   （末尾混着 `ānanda` / `вопросы` / 🌧 / 👶🏻），丢弃 10.01% 是必要的。
> ③ **必须先用 `iter_wordlist` 当白名单再取值**：`zipf_frequency()` **会先分词再查**，
>   `zipf_frequency('e-mail') = 4.61`、`('well-known') = 5.3` —— 那是 `mail` / `well`+`known`
>   的值，两个词**都不在词表里**。反过来「先取值再过滤」会把假值带进库。
> 另外**故意不存 rank 列**：`zipf` 只有 562 个取值，`1.01` 上并列 3,507 个词，
> 存名次就是**假精度**。名次只作为对照写在文档里（#1 the 7.73 / #1,000 allow 5.01 / #20,000 3.27）。

⚠️ 美式读音库的**复现口径**（2026-10-17 V11.41 实测，`data/cmudict.db`，与主库、ECDICT 库都无关）：
```python
sqlite3.connect('file:data/cmudict.db?mode=ro', uri=True)
# pron = 135,166 行（= 126,052 词形 + 9,114 条变体行；变体编号 0..n-1 连续）
#   源文件 3,618,488 B / 135,167 行（含 1 空行）/ 行内 `#` 注释 22 行
#   音素 token 69 个 = 元音 15 × 重音 3 + 辅音 24；合法音节首 68 个（**NG 不在里面**）
#   双主重音 1,518 条（复合词）/ 无任何重音数字 8 条（fs hm hmm hmmm mm sh shh ths）
#   dropped_bad_rows = 0 / 重复 (word, variant) = 0
# meta = 22 条：entries / words / variants / inline_comment_lines / dropped_bad_rows
#               / dual_primary / no_stress / arpabet_tokens / onsets / scheme / stress_note
#               / normalization_note / ipa_note / source_size=3,618,488 / source_sha256 / …
# 主键 (word, variant)，**WITHOUT ROWID**；词形字符集 [a-z'.\-]，**允许撇号开头**（'bout / 'cause 是真条目）
```
> 三条边界，**都是源的事实不是 bug**：
> ① **行内 `#` 注释必须剥掉**（22 行 `# foreign french` / `# place, danish`），
>   不剥会把 `french` / `danish` 当音素 —— 音素表从 **69 涨到 84**，而且不会报错。
> ② **`word(2)` 是同一个词的另一种读音，不是另一个词**（9,114 条，最多到 `(4)`）；
>   做成「另一个词」会让 `read` 的过去式读音覆盖现在时。
> ③ **8 条读音没有任何元音**（`hmm` = `HH M`）：成音节辅音是真实条目，
>   判据只能是「正好是这 8 个词」，写成「每条读音必须有元音」会误杀它们。

> 本表原写「主数据，139 万词」是**过时数字**（既不是词条数也不是不同词形数）——
> 写 README 时查库才发现与 `VERSION_HISTORY.md` 的「238 万」冲突。**两处数字冲突时，查库定真值。**
> ⚠️ 例句那行也很重要：`examples` 是 **JSON 数组字符串**，而且**有值的只有 13.7% 的词条**。
> 所以流 10（例句挖空）天然只覆盖一小部分词 —— **这是数据事实，不是 bug**，
> 界面必须照实说「这个词在例句库里没有可用例句」，而不是装作没这回事。

⚠️ `words.morphemes` 这一列**名不副实**：存的是屈折变位表（forms），不是词素切分。
真正有用的同根关系在 `relations` 表的 `etymology_relation` 类型里，
且指向的是拉丁语中间形态（portō / portāre），必须做词干归一才能成族——
这是踩过的大坑，详见 `word_family.py` 文件头注释。

---

## 5. 禁止事项（AI 绝对不能干）

1. **不要把新功能写进 `app.js`**。它是调度者，已 **11.2 万字节 / 2,394 行**。
   新功能 = 新模块文件 + 在这里登记一行 + 在 `ctx` 里加需要共享的 ref。
   （V11.17 词族就是这么加的：新增 `family-module.js`，`app.js` 只动了声明 ref /
   合并 ctx / 展开 return 三处，没有业务逻辑。）
2. **不要改前端模块规范**（不要引入 ES Module / 打包器）。
3. **不要让服务往 `vocabulary.db` 写任何东西**。它是只读的构建产物。
   ⚠️ **唯一例外**是 `data_processing/` 里的一次性迁移脚本（V11.32 的
   `backfill_wordnet_relations.py`、V11.33 的 `backfill_antonym_taxonomy.py`、
   V11.35 的 `backfill_sense_tags.py`），且必须同时满足三条：
   ① 写前 `shutil.copy2` 全库备份；
   ② 单事务（`conn.isolation_level = None` + 显式 `BEGIN/COMMIT/ROLLBACK`，否则默认隐式事务
   会报 "cannot start a transaction within a transaction"）；
   ③ 写后**证明旧数据一条没变**（按类型逐个对账行数，变了就报错 —— 不能只报"总数看起来差不多"）。
   V11.33 起还要加第 ④ 条：**写后再算一遍，待更新数必须是 0**（幂等自证）。
   V11.35 起还要加第 ⑤ 条：**要往主库加表，必须过四问** ——
   ① 这张表的键是不是必须与主库逐行 JOIN（否则建独立小库）？
   ② 能不能只由 `data_processing/` 的一次性脚本写？
   ③ 写后**旧表前后签名**是否逐项一致（行数 + Σid + Σ列长度）？
   ④ 有没有一个**独立复算**的守卫（不复用回填脚本的判据）？
   `word_sense_tags`（键是 `word_id` + `def_index`）是第一个过这四问的表。
   ⚠️ 证明「没碰其他行」不要逐行 hash（516 万行太贵）：用
   **行数 + Σid + Σ三列长度**做一个短签名，前后一比就够（`_non_antonym_signature()`）。
4. **不要让两个蓝图共用同一个可写数据库**。一个域一个库。
5. **不要动 `<script>` 加载顺序**，也不要在模块里互相 `import`。
6. **不要用 `app.py` 做验收**——它是旧入口，跑出来的结果不代表当前版本。
7. **改版本号要同步三处**：`app.js` 的 `APP_VERSION`、`README.md`、`docs/VERSION_HISTORY.md`，
   外加**本文档第 1 节的规模/版本描述**。
   ⚠️ `web_api.py` 的 `API_VERSION` **只有后端真的改了才递增** —— V11.20～V11.27 全是纯前端迭代，
   它一直停在 V11.19；**V11.28 因 `word_family.py` 真改了而后端首次递增**（→ V11.28），
   **V11.30 同一文件再加前缀归一时第二次递增**（→ V11.30）。
   V11.31 / V11.32 / V11.33 都没碰 `web_service/`（前者纯前端、后两者数据层 + 展示层），
   **V11.34 因为 `query_word_metadata()` 新增 `entries`、新建 `pos_norm.py` 而第三次递增**
   （→ **V11.34**，与 `APP_VERSION` 同步）；
   **V11.35 因为新表 `word_sense_tags`、两个响应字段 `definition_tags` / `tag_stats`、
   新建 `register_taxonomy.py` 而第四次递增**（→ **V11.35**）。
   **V11.36 因为新接口 `/api/word/<w>/collocations`、新查询层 `collocation.py`、
   新建 `brown_corpus.py`（`word_family` 也改用它）而第五次递增**（→ **V11.36**）；
   **V11.37 因为新接口 `/api/word/<w>/reference`、新查询层 `ecdict.py` 而第六次递增**
   （→ **V11.37**；也是历史上第一次因为「接外部词典数据」而递增）；
   **V11.38 因为新查询层 `polarity.py`、`collocation.py` 加 `include_all`、
   接口多出 `prosody` 与 `polarity*` 字段而第七次递增**（→ **V11.38**）；
   **V11.39 因为新查询层 `zipf.py`、词族响应多出 `signals` 与成员级 `zipf*` 字段、
   `status` 多出 `zipf_*` 而第八次递增**（→ **V11.39**）；
   **V11.40 因为新查询层 `oewn.py`、两个新接口 `/api/word/<w>/wordnet` 与
   `/api/wordnet/status` 而第九次递增**（→ **V11.40**）；
   **V11.42 因为 `brown_corpus.py` 新增语料适配层、`build_collocations.py` 支持多语料句子流
   而第十一次递增**（→ **V11.42**）；
   **V11.43 因为 `word_family.py` 的词频换成同一个 OANC 语料、`ranking` 代码从
   `zipf+brown` 改成 `zipf+corpus` 而第十二次递增**（→ **V11.43**）；
   **V11.44 因为 `web_api.py` 的 1 跳邻居取数改成轮转口径 `_NETWORK_SQL`
   而第十三次递增**（→ **V11.44**）；
   **V11.45 因为新增查询层 `cooccurrence.py` 与接口 `/api/word/<w>/cooccurrence`、
   `pmi()` 从构建脚本搬到共享的 `brown_corpus.py` 而第十四次递增**（→ **V11.45**）。
   📌 计数口径 = 自 V11.19 起的**第几次递增**，不是「第几个版本号」：
   V11.19 → V11.28(1) → V11.30(2) → V11.34(3) → V11.35(4) → V11.36(5) → V11.37(6) → V11.38(7)
   → V11.39(8) → V11.40(9) → V11.41(10) → V11.42(11) → V11.43(12) → V11.44(13) → V11.45(14)
   → V11.47(15)。
   ⚠️ **V11.46 没有递增**：那一版后端一行没动 → 计数仍是 **14**，`API_VERSION` 仍是 **V11.45**
   （`APP_VERSION` = V11.46）。这是 V11.19 起两套号第一次分开，**别当成漏改**。
   **V11.47 递增到 15**（后端产物 `oewn.db` 与 `/wordnet/status` 的 `indexes` 字段），
   两套号于是 **V11.47 重新同步** —— 注意 API 号**跳过了 V11.46**，这是对的，不是漏号。
   （⚠️ 第 1 节还用了**另一个起点**：自 V11.34 起算「连续第 N 次真改后端」，
   所以 V11.45 在那里写「第十二次」、这里写「第十四次」，两个都对，**别把两套计数混着比**。）
   📌 V11.48 起每一次递增（含 V11.49～V11.78）都逐条记在 `AGENTS.md` §1 规则 3 那一行里，
   本表不再复制。
   ⚠️ **V11.79 没有递增**：那一版**一行后端代码都没改**（只加前端设置弹窗）→
   `APP_VERSION` = V11.79，`API_VERSION` 停在 **V11.78**。这是 V11.19 起两套号
   **第四次分开**（前三次是 V11.46 / V11.48 / V11.67），**别当成漏改**。
   ⚠️ **V11.80 也没有递增**：同样一行后端代码都没改（只把 Vue / Cytoscape 从 CDN
   换成本地固定副本 `frontend/vue_latest/vendor/`）→ `APP_VERSION` = V11.80，
   `API_VERSION` 仍停在 **V11.78**。这是两套号**第五次分开**
   （前四次是 V11.46 / V11.48 / V11.67 / V11.79）。
**最新一次是 V11.134（自 V11.19 起第九十七次）**：`APP_VERSION` = `API_VERSION` = **V11.134**（第九十七次同步 —— 本版 `web_service/` 真改了，后端号必须跟着走）—— **代码审核修复**：① 数据重建两个污染源（OEWN 词级指针只解码 target 半段 → 实测 `dorsal→adaxial` 假反义、kaikki 语言正则要求 `#Lang:` 而真实是 `#Lang` → 63.6% 语言丢失）已在脚本层修正并重建 `wordnet.jsonl` / `etymology_db.jsonl`；② 后端图谱参数与 `max_nodes` 夹取、5 个 handler 连接 `finally`、`--ai-key` 不再被 mode-only 保存写盘、坏输入统一 400、`request_stats` 加锁；③ SDD 磁盘审计按路径推 kind、`allow_exec` 管住 CommandAgent、diff 补 `pattern`/`multipleOf`/`additionalProperties`；④ 前端翻译换词票据、超上限例句与关系筛选空态。新增 `tests/check_data_scripts.py`（18 项）与 7 条 SDD 回归（49 → 56）。
   **上一次是 V11.133（自 V11.19 起第九十六次）**：`APP_VERSION` = V11.133、`API_VERSION` 仍停在 **V11.126**（两套号**第四十次分开** —— `web_service/` 只改了一处缓存，接口零变化） —— **守卫的「结论出口」补上最后一个环 + 还掉一条 known debt**：① **S5 只审了「有 `__main__` 块」的 66 个**：`check_us_syllables` / `check_version_sync` 走的是**模块级** `sys.exit(...)`，`judge_entry` 对它们返回 NA 就被静默放过 —— 换成 `print` 跑到文件末尾是 rc=0，`sys.exit(0)` 更糟（判据红成一片也是 rc=0）。新增 **S6**（每个 `check_*.py` 必须落进「`__main__` 交给 `sys.exit(main())`」或「顶层有 `sys.exit(...)`」之一）/ **S7**（顶层出口的实参**不许是常量**，`sys.exit(int('0'))` 也算 —— 常量实参等于「退出码与判据无关」）；`if FAIL: sys.exit(1)` 这种早退同样判红（成功路径跑到文件末尾、退出码恒为 0），所以判据抽成纯函数 `classify()`，只为让「两种出口都没有」那条分支能被自测喂到（仓库里一个实例都没有）；靶子 4 → **6 前向 + 1 反向全 HIT**。② `collocation._RE_CACHE`（模块级无上限 dict，键 = 中心词与每条搭配词，查过的词越多dict 越大、长跑进程只涨不落）→ `functools.lru_cache(maxsize=1024)` —— **本版唯一改动的生产代码**，接口零变化；`check_concurrency` §1 登记表撤掉它（容器已不存在），新增 **§1b** 专抓 `functools.cache` / `lru_cache(maxsize=None)`（状态藏在装饰器闭包里，§1 的普查看不见 = 看不见的无界缓存），§3 后置断言改成直接读 `cache_info()`（maxsize 1024 / currsize 8 / 8 线程 × 60 轮 hits 3,832）；靶子 4 → **5 前向 + 1 反向全 HIT**。夹具冒烟 **33 条 / 69 项非空覆盖与基线逐项一致**。上一次是 V11.132（第九十五次）：`APP_VERSION` = V11.132、`API_VERSION` 仍停在 **V11.126** —— **修的是"结论可信不可信"**：① `run_all_guards` 的三条判据都会撒谎 —— 「输出里有 traceback」把 §5 故意注入的 `guard-boom` 记成崩溃、「只认 `✗`」漏掉 6 个用 `x` 的守卫的全部 LIE、「rc=2 直接判 SKIP」能掩护已经打出来的失败项；② `check_translate_ledger` §7 整节 47 行 AST 判据因钉死 `web_api.py` 静默失效，改成按路由装饰器扫整个后端；③ 9 条红其实是本机缺 `data/ecdict.db`，新增 `ok_if` / `check_if` 记 SKIP 并 rc=2；④ 新增 `check_skip_contract.py`（声明跑不了 ⇒ rc=2、不许 `return 0`、必须带理由）。**上一次是 V11.130**：**修的是"自证系统"本身**（前端 js 与 `web_service/` 一行未改）：① **7 个 JS 守卫从 V11.128 起就是死的**：`utils.js` 外层是立即执行的 IIFE，V11.128 加的 `var todayRef = Vue.ref(getTodayStr())` 在**加载期**就跑，而 7 个守卫的 vm 沙盒里只有 `{ window, console }` → 全部 `ReferenceError`，在第一个断言之前退出、输出 `0 PASS`。**根因不是漏了一个键，是桩有 5 份**：headless 自带一份（所以它一直绿）、4 个守卫各手写一份**只有 `computed`** 的局部桩、剩下 7 个一份都没有 —— 五份谁也不校验谁。合并成 `tests/_vue_stub.js`（唯一桩）+ `tests/_js_sandbox.js`（唯一沙盒构造器）后 **207 项断言重新开始运行**（6 / 36 / 15 / 18 / 27 / 29 / 76）。四条同时成立才让"坏的看起来正常"：headless 一直绿、巡检只跑 `check_*.py`、崩溃显示 `0 PASS` 像"判据少"、靶子把 `rc != 0` 一律当命中（**崩溃也算红**）。② **靶子会弄脏工作区**：「改坏 → 跑 → 改回」的"改回"排在异常之后、没有 `try/finally` —— `_falsify_graph_full` 的 `PY` 指向不存在的 `venv_rag`，`run()` 抛 `FileNotFoundError`，`constants.js` 的 `fullNetworkMaxDepth` 被永久留在 `3`（V11.98 特意改成 2 的），注释还写着「3 → 2」；另 6 个靶子 `read` 走通用换行、`write` 显式 `newline='\n'`，还原成功也把 CRLF 冲成了 LF。受控实验（66 个 `rc != 0` 靶子逐个跑、每个跑完无条件 `git checkout`）：7 个留下改动、其中 1 个是真实内容回归；中途 SIGTERM 打断一个，`ai_helper.py` 的 citation caps 被留在 `5/20`。统一到 `tests/_falsify_io.py`：变异前存**原始字节**、`finally` 原样写回、`AnchorMissing` 与「守卫没红」分开、`atexit` + `SIGTERM/SIGBREAK/SIGHUP` 兜底、`verify_restored()` 让靶子自己证明"没弄脏工作区"、`PY` 带回退。迁移 10 个标准形状靶子 + 2 个改成字节快照 + 1 个改换行，顺手重定位 `_falsify_relation_label` 的 3 个锚点（函数 V11.55 后搬进 `morph_shape.py`，一直在静默 skip）→ **9/9 HIT**。③ 新增 `tests/check_js_guard_boot.py` **11 项**（crash 与 fail 分开报 / 沙盒唯一入口 / 构造器真给 Vue）与 `tests/check_falsify_hygiene.py` **16 项**（R1 还原保证三选一 / R2 禁 `newline='\n'` / R3 禁写死解释器 / R4 用了共享模块必须校验还原；判据前先 `tokenize` 剥注释 —— 这守卫自己的注释里就写着 `newline='\n'`，第一版把自己判红了）；假绿 `_falsify_js_guard_boot.py` **3/3**、`_falsify_falsify_hygiene.py` **5/5**。上一版 V11.129（第九十二次）：`APP_VERSION` = V11.129、`API_VERSION` 仍停在 **V11.126** —— 两项「写好了却没用」的修正（都不动后端）：① **五个 `xxxMatchesWord` 接到渲染上**：ECDICT / 美式读音 / 词网 / 搭配 / 共现各有一份防串台的 computed，无头测试逐条验过取值（数据属于 `go`、当前词是 `run` 时必须 false），**模板却一次没引用** —— 查 `run` 时先看到 `go` 的释义与「run 的过去式是 go」这类假的屈折关系。接法是 `<template v-else-if="xxxMatchesWord">` **只罩内容与空态**，`v-if="xxxError"` 留在门外**前方**（请求失败是当前请求的事实，不能跟旧数据一起藏；门若夹在中间 `v-else-if` 链就断）。五处后端响应顶层都带 `word` 且回显请求词，不会出现「门永远关着」的假空白。新增 `tests/check_frontend_word_gate.py` **19 项**（门唯一 / 内容条件全在门内 / error 在门外前方 / 模块真导出），三个变异体（删门 / 门只包半个 / error 挪进门内）自证。② **68 处 `font-size` 从来没生效过**：全局 `button` 与 `input, textarea, select` 各有一条 14px `!important`，任何不带 `!important` 的局部字号都被压掉（实测按钮类 43 + 输入类 25，值从 11px 到 18px 不等，渲染一律 14px）—— **删除零视觉变化**，留着只会让人改了字号以为缓存没刷。守卫加 **§6**：按**宿主标签**判（`.import-file-btn` 挂在 label、`.help-btn-icon` 挂在 span，都是真生效的，不许误伤）。③ 顺手修 `template_tags()`：它把文本**任意位置**的撇号当引号开头，一个撇号就卡住 → 标签只解出 **854 / 2,825**（丢掉 70%），12.4 万字节之后的标签全丢；类名集合**碰巧不变**（734 / 734，合并出的超长标签仍带 `class` 属性），所以 §1 一直绿，坏的是**类名 → 宿主标签**映射，§6 一上来就判错。上一版 V11.128（第九十一次）：`APP_VERSION` = V11.128、`API_VERSION` 仍停在 **V11.126** —— 前端四项细节优化（都不动后端）：① **按钮外观自足**：`.etymology-story-btn` 原来只给了背景 / 边框 / 字色，padding、圆角、cursor 全靠 `.btn` / `.btn-sm` —— 而这两个类在任何 CSS 里**都不存在**，所以它一直是浏览器原生外观，与隔壁 `.confusable-btn`（自足胶囊）并排一新一旧；顺带删掉三个死类。新增守卫 `tests/check_frontend_styles.py`（14 项）：模板静态类名必须在 CSS 里有归属，**且 CSS 注释里写的类名不算定义**（不剥注释，重演 `check_schema_contract` SC-05 的同错两次）。② **键盘可达**：`utils.js` 新增 `v-press` 指令，给 46 个可点击 div/span 补 `tabindex=0` + `role=button`，Enter / 空格触发 `el.click()` —— 复用元素上已有的 `@click`，表达式只有一份，`.stop` / `.self` 修饰符照旧生效；原生 `button/a/input` 原样放过（加了反而改语义）。另补全局 `:focus-visible` 焦点环（能 Tab 到不等于看得见）。③ **模板 O(N) 改 computed**：`getDailyPlan`（35 次）/ `getStudyReport`（15 次）/ `getVocabStats`（10 次）各自遍历全词表，而本应用是**单根组件** —— 任何一处 ref 变化（连在聊天框里打字）都会让整棵树重渲染，于是每次击键跑 60 × N 次迭代。改 `Vue.computed` 后**模板 60 处调用点一个字不用改**；跨天由 `todayRef` 信号驱动（不停轮询写 ref，只在日期真的变了才写一次）。④ **HTTP 收口**：`api.js` 新增 `Http` 作为唯一 fetch 出口，12 个模块 18 处 `fetch` 与 **9 份一字不差的 `_json`** 全部迁入；刻意保留**两套语义**（宽松：非 2xx 不抛、解析失败回 `{}`，给用 available/found 表达降级的接口；严格：非 2xx 抛错或解析失败即 reject，给 AI 问答这类宁可报错也不能静默空着的链路）。`unique_exit:fetch` warn **12 → 0**，DEBT-001 关闭。判据另加**源码直扫**：`collect_fetch` 只认 `fetch(` 后 300 字符内的 `/api` 字面量，`var url='/api/x'; fetch(url)` 会整条略过（V11.126 踩过）。上一版 V11.127（第九十次）： **前端换词竞态修复**：`utils.js` 新增 `createSeqTicket()`（票据唯一实现，前端不许各写一套）；主查询与 8 个加载器（collocations / cooccurrence / ecdict / wordnet / uspron / confusables / path / etymology-story）在**赋值前**验票，晚到的旧响应整条丢弃 —— 包括它的失败（旧请求的错误不许写成新词的错误框）。之前连点两个词（易混词 chip 本身就是一键跳词）会把 A 的释义 / 搭配写到 B 名下，子面板还会互相错位；`loading` 也会被先回来的请求提前关掉，界面先结束「查询中」再悄悄冒数据。不用 `AbortController`：本地 Flask 后端 abort 只省一次 JSON 解析，而 abort 与「响应已在途中」是赛跑，真正要保证的是**赋值那一刻的时序**。搭配与共现必须**各用一张票**（两条链并行独立，共用会互相作废，表现为只有一个面板出得来数据）。词源故事原来是「只要在途就一律拒绝」（防连点），换词也点不动 → 改成「同词防连点、换词接管」。无头 §39 **21 项**（桩住 `fetch` 让请求悬停、由用例决定谁先回来）+ 假绿 `_falsify_word_race.py` **8/8**。**`web_service/` 一行未改**，`API_VERSION` 仍停在 V11.126；上一版 V11.126（第八十九次）：**三档⑧ 形近/音近易混词**：新增 `web_service/confusables.py`，两条判据各自唯一实现 —— 形近 = **Damerau-Levenshtein ≤ 1**（含相邻换位；只算朴素编辑距离会漏 `quiet`/`quite`，那恰恰是最经典的易混对之一）、音近 = ARPAbet **去重音**后音素序列编辑距离 ≤ 1（`0` 也算 —— `right`/`write` 音完全相同，正是要提示的那类）。**`basis` 三档不合并**：`both`（都像）/ `form`（只拼写像，`form`/`from` 这种手误）/ `phon`（只读音像，`there`/`their` 这种同音异形）；只留 `both` 会漏后两类，三档混成一堆又让人分不清「长得像还是念得像」。**没有按 roadmap 预生成索引库** —— 这是单点查询（查一个词、提示它的邻居），「按长度分桶（只比 L-1/L/L+1）+ 音素变体哈希」之后不存在全库两两；更硬的理由是新增第 10 个库要动 `encrypt_data.READONLY_DBS` / `DATA_VERSION.json` / MSIX 进包清单，而这三处**都要真库才能跑通**，本机没有 `data/`，改了只能靠读代码猜。`us_pron.py` 新增 `phoneme_skel()`（解析复用 `_parse_tokens`，不另写 ARPAbet 拆分）并把 `_norm_word` 公开为 `norm_word`（词形归一单一出处）。路由 `/api/word/<word>/confusables` + `/api/confusables/status`，路由数 43 → **45**。守卫 `check_confusables.py` **74/74**（§0 源码级先断言判据单一实现 / 限缩真的在 / 三档不合并 / 文案归后端，§1 形近金标准 12 条含相邻换位与屈折，§2 音近 + 剥重音，§3 端到端三档分档，§4 不误报，§5 降级，§6 状态）+ 假绿 `_falsify_confusables.py` **7/7**（含「前端自拼排序文案」那一刀）；无头 §38 **12 项**；夹具冒烟 33 条 / 69 项。踩到的两个真缺陷：`loadConfusables` 没 `return` fetch 链 → `await` 在请求发出前就返回、断言读到旧数据（时序假绿）；`near_form`/`near_phon` 长度差 1 的分支切片写反（`a[i+1:]` 应为 `a[i:]`），插入/删除整类判负。；上一版 V11.125（第八十八次）：`APP_VERSION` = `API_VERSION` = **V11.125** —— **三档⑦ AI 词源叙事**：`ai_helper.py` 新增 `AIHelper.etymology_story(word)`，复用 `build_context` 里**早已存在**的 `etymology_story` 专用系统提示词（不是另写 prompt），`routes/ai_routes.py` 新增 `/api/etymology/story` 路由。`--ai off` 时不编故事，但把结构化词源链原样下发（`chain` 内容行 + `etymology_detail` 原始数据，判据用 `_render_etymology_chain` 铁律 1）；前端 `etymology-story-module.js` 在「🌱 词源」区块加「📖 词源故事」按钮，无 AI 时退化为词源链原始数据视图。路由数 42 → **43**。守卫 `check_etymology_story.py` 22/22 + 假绿 4/4；上一版 V11.124（第八十七次）：`APP_VERSION` = `API_VERSION` = **V11.124** —— **二档⑤ 搭配语境例句**：`collocation.py` 新增 `EXAMPLE_RULE` / `_phrase_re` / `attach_examples`，`oewn.py` 新增轻量出口 `get_examples`（不扫 lemmas/domains/antonyms）。口径是**只认同一句里同时出现中心词与该搭配词**（整词边界、不认屈折）—— 只含搭配词的是「搭配词自己的义项例句」，不拿它充数；四种空状态（库不可用 / 词没收录 / 义项无例句 / 有句但没匹配上）分开报。路由数不变（42）。守卫 `check_colloc_examples.py` 39/39 + 假绿 4/4；上一版 V11.123（第八十六次）：`APP_VERSION` = `API_VERSION` = **V11.123** —— **二档⑥ 发音音节着色 + 重音高亮**：`us_pron.py` 把 V11.41 里 `ipa_of` 内部已算出却丢掉的音节边界抽成 `syllables_of()`（`ipa_of` 改为纯拼接，铁律 1 一份实现），`get_word` 每个 reading 带 `syllables`/`syllable_count`，重音档位文案 `stress_labels` 由后端下发。路由数不变（42）。守卫 `check_us_syllables.py` 24/24 + 假绿 4/4；上一版 V11.122（第八十五次）：`APP_VERSION` = `API_VERSION` = **V11.122** —— **词汇智能体一档**：② 语义最短路径 `/api/word/<a>/path/<b>`（双向 BFS、三态、`reversed` 边元数据）、③ 词源「涉及语言」条带（`build_etymology_chain` 保序、`、` 分隔、`pie_forms` 非 roots）。新增路由 41 → **42**。守卫 `check_shortest_path.py` 19/19、`check_etymology_chain.py` 13/13，假绿各 4/4，夹具冒烟 30 例/57 require；上一版 V11.121（第八十四次）：`APP_VERSION` = V11.121、`API_VERSION` 仍停在 **V11.118**（两套号**第三十三次分开** —— 本版只动 `frontend/vue_latest/css` 与 `tests/`，`web_service/` 一行未改）—— **免责弹窗底部那条「下面还有条款」不再叠字**：`.consent-more` 原本就有渐变衬底（`#ffffff 62%`），但 12px 的文字正好落在半透明段上，正文从字缝里透出来，看起来像又一处「字叠字」。改法两步：`padding-top` 6 → **14px**（把文字推离正文）、渐变改成 `rgba(255,255,255,0) 0 → #ffffff 42% → #ffffff 100%`（在文字开始之前就变实白并保持）；守卫 `check_consent_gate.js` §11.18–§11.19 判的是**两个数**（padding-top ≥ 12px / 42%~45% 变实白），不是「有没有 gradient」—— 老的 62% 版本有 gradient 却无效，只判形状会假绿；假绿 `_falsify_consent_fouc.py` **6/6**（新增两刀：衬底退回 62% → §11.19、padding 退回 6px → §11.18）；上一版 V11.120（第八十三次）：`APP_VERSION` = V11.120、`API_VERSION` 仍停在 **V11.118**（两套号**第三十二次分开** —— 本版只动 `frontend/vue_latest` 的静态资产与 `tests/`，`web_service/` 一行未改）—— **挂载前那一帧不许画原文**：模板是 in-DOM 的，浏览器解析完先画一帧、Vue 挂载在后，那一帧画的是 `{{ sec.title }}` / `{{ para }}` 原文，外加三个本该 `v-if` 藏起来的遮罩（AI 设置 / 帮助 / 免责声明）**同时**压在页面上 —— 用户看到的就是「先一段乱码然后跳过去」。修法：`#app` 加 `v-cloak`、`#app[v-cloak]{visibility:hidden}`（用 visibility 不用 display，启动画面才能靠 `visibility:visible` 翻出来），另加纯 CSS 启动画面 `.boot-splash`（不需要 JS 收尾 —— 冷启动那段是硬盘时间，写死延时必须错）；证据三张图在 `outputs/v11120_*.png`（剥掉 `<script>` 的无头 Edge 截图 = 挂载前那一帧）；守卫 `check_consent_gate.js` §12 **10 项** + 假绿 `_falsify_consent_fouc.py` **4/4**；上一版 V11.119（第八十二次）：`APP_VERSION` = V11.119、`API_VERSION` 仍停在 **V11.118**（两套号**第三十一次分开** —— 本版只动 `frontend/vue_latest` 的静态资产与 `build/`、`tests/`，`web_service/` 一行未改）—— **换图标：实心圆角方块 + 白四瓣（F-s）**：方块 220（inset 18 / 圆角 46）、四瓣 0.92（bbox 158）、右上一瓣里一个蓝点；七个尺寸统一 `#4E9BF0`（实心块没有会被抗锯齿洗淡的细线，老图标 16/24 用深一档 `#2E6FD0` 的前提消失了）。同批比较过的描边方案在 16px 只有 **34%** 实心像素（任务栏里是一个小环），实心方案 90%，最终 F-s **72%**、蓝色占比 45%（F 原案 73%「方块显得空」）。新增 `build/windows/make_icon.py`（**零依赖**，扫描线 + 8 倍超采样，一次生成 app.ico / favicon.ico / engnet-icon.svg / apple-touch-icon-180.png），MSIX 三张 PNG 仍由 `gen_assets.py` 从 app.ico 现算；守卫 `check_icon.py` **35 项** + 假绿 `_falsify_icon.py` **7/7**；上一版 V11.118（第八十一次）：`APP_VERSION` = `API_VERSION` = V11.118（**两套号重新合成一个** —— 本版动的是 `web_service/`）—— **关系 target 出接口前清洗**：`morphophonology` / `inflection` 的 target 是 Wiktionary 模板原文（`la-new:biologia<id:biology>` 27 字符 = 182px、`-ly<id:adverbial>`、`-`），前端直接拿它当节点标签画 —— V11.115 的真瓶颈那个 212px 标签就是这么来的。新增 `web_service/relation_label.py`，判据全部复用 V11.54/55/56 在 AI 上下文档量过的三条（`_clean_morph_form` / `_normalize_morph_variants` / `_is_gloss_morph_form`），只补一条显示层判据「去语言码前缀」；实测 morphophonology 304,170 行里改写 14,853 / 整条丢 19,387 / 去重后 283,941；标签宽度 P99 164 → 98px、>120px 从 14,524 条降到 424 条；biology 该类别 10 行 → 7 条、最宽 182 → 68px，径向画布 1,140 → 970×1,024、入场 zoom 0.546 → 0.569；守卫 `check_relation_label.py` 42 项 + 假绿 9/9；上一版 V11.117（第八十次）：`APP_VERSION` = V11.117、`API_VERSION` 仍停在 **V11.97**（两套号**第三十次分开** —— 本版只动前端，`web_service/` 一行未改）—— **折叠/筛选不再抢走缩放**：实测（CDP）径向入场 zoom 0.546，用户放大到 1.0 后点一个类别方框折叠 → 被 `cy.fit()` 打回 0.589；新增 `radialFittedWord` 记录「视口是为哪个中心词 fit 的」，只在首次进入 / 换中心词时 fit，折叠 / 展开 / 改筛选只重排坐标、视口不动；修完实测折叠前后 zoom 与 pan 逐位不变；守卫 `check_radial_graph.js` 64 → 76 项（§A7 九项 + §B 三项）+ 假绿 25/25；上一版 V11.116（第七十九次）：`APP_VERSION` = V11.116、`API_VERSION` 仍停在 **V11.97**（两套号**第二十九次分开** —— 本版只动前端，`web_service/` 一行未改）—— **删掉没人用的 567 行**：V11.110 的两级布局 `computeRadialLayout` + `{root,groups,history}` 状态机在 V11.112 换成三级之后**引用数全为 0**（只在文件内部互相调用）→ `radial-state.js` 整份删除并抽出 `radial-categories.js`（`radialNodeWidth` + `buildRadialCategories`），`radial-layout.js` 砍掉两级部分（363→197 行）；守卫同步搬家：删 `check_radial_state.js` / `check_radial_layout.js` / `_falsify_radial_layout.py`，新增 `check_radial_categories.js` 27 项，`_falsify_radial_state.py` → `_falsify_radial.py`（24/24）；上一版 V11.115（第七十八次）：`APP_VERSION` = V11.115、`API_VERSION` 仍停在 **V11.97**（两套号**第二十八次分开** —— 本版只动前端，`web_service/` 一行未改）—— **径向布局加第 4 环**：量出来真正的瓶颈不是环数，而是容量按「本类最宽标签」算 —— `morphophonology` 里一个 212px 的标签把整类拖到 1 个/环；改成**按每个叶子自己的宽度累加** + **扇区权重按 Σ(标签宽+间距)** + 环数 3→4 + 环距 120/105→100/80、pad 80→60；结果 biology 48 个词全落位（V11.114 是 34）、0 溢出、画布 1,370→**1,140px**；守卫 `check_radial_tree.js` 20→24 项（新增 §10 真实宽度形态）+ 假绿 26/26；上一版 V11.114（第七十七次）：`APP_VERSION` = V11.114、`API_VERSION` 仍停在 **V11.97**（两套号**第二十七次分开** —— 本版只动前端，`web_service/` 一行未改）—— **径向模式的顶栏统计**：`graphStats.radial` 从 V11.112 起只写不读，径向模式下顶栏仍显示标准图的「节点/边/深度」（实测 21/20/1，而径向真实结构是 1 中心 + 10 方框 + 48 词）→ 顶栏换口径「类别 / 画 / 折」；**「画」= 真正落位的叶子数**（`res.leaves.length`，不是进了类别的词数 —— biology 进 48 落 34）；`runLayout` 每轮先 `radial = null`（退回标准图时不留假数字）；顺手修真 bug：径向两类边没有 `relation` → 多选面板选项会被清空且勾不回来，补字段 + 径向模式下跳过重写；守卫 `check_radial_graph.js` 39 → 64 项 + 假绿 23/23；上一版 V11.113（第七十六次）：`APP_VERSION` = V11.113、`API_VERSION` 仍停在 **V11.97**（两套号**第二十六次分开** —— 本版只动前端，`web_service/` 一行未改）—— **修免责弹窗「最后两段看不见」+ 原型页改成三级 + 关系类别名收成一份**：CDP 实测 `.consent-body` 427/944，正文 8 段里最后两段（含免责）在折叠线以下且末行是半句话 → 加 `.consent-bodywrap`（`min-height:0`）+ 底部「还有条款」提示条（滚到底自动消失）+ 可见滚动条；判据是纯函数 `consentIsAtBottom()`（四个边界）；`radial-demo.html` 从两级重写为三级（与主图谱同一套纯函数）；`RELATION_TYPE_NAMES` 搬到 `constants.js` 收成一份；守卫 `check_consent_gate.js` §11（17 项）+ `check_radial_demo.js` 重写 29 项 + 假绿 18/18；上一版 V11.112（第七十五次）：`APP_VERSION` = V11.112、`API_VERSION` 仍停在 **V11.97**（两套号**第二十五次分开** —— 本版只动前端，`web_service/` 一行未改）—— **径向拓扑按需求重做：从两级（中心直连词）改成三级（中心 → 类别方框 → 扇形）**：新增 `computeRadialTreeLayout`（扇区按可见词数加权、每类保底 12°、方框在扇区中线、叶子按弧长容量套环），新增 `buildRadialCategories`（**按关系类型**分类，类别名注入 `relationTypeName`，每类前 6、跨类去重、折叠可传、超 14 类报 `droppedTypes`）；径向模式自己建一套元素、退出时 renderGraph 重建标准图；守卫 `check_radial_tree.js` 20 项 + `check_radial_graph.js` 重写 39 项（有状态假 cy 断言拓扑）+ 假绿 18/18；上一版 V11.111（第七十四次）：`APP_VERSION` = V11.111、`API_VERSION` 仍停在 **V11.97**（两套号**第二十四次分开** —— 本版只动前端，`web_service/` 一行未改）—— **径向语义网第 3 步：接进主图谱**：不新建渲染器，径向做成**一个布局分支**（`applyRadialLayout` 把画布上已有节点重摆成「中心 + 扇区」，元素不重建）；分组抽成唯一实现 `radialGroupItems` 并新增 `buildRadialSpecFromNodes`；容量交给几何（不给上限就不截断，放不下进 overflow 再藏起来报 `ringHidden`）；双击=换中心（压历史→取数据→重画）、「← 上一级」用缓存不重新请求、换词清历史；守卫 `check_radial_graph.js` 33 项（假 ctx + 假 cy 真跑）+ 假绿 18/18；上一版 V11.110（第七十三次）：`APP_VERSION` = V11.110、`API_VERSION` 仍停在 **V11.97**（两套号**第二十三次分开** —— 本版只动前端，`web_service/` 一行未改）—— **径向语义网第 2 步：交互状态机**：新增纯函数 `js/radial-state.js`（状态 = 普通对象 `{root, groups, history}`；re-root / 折叠 / 历史栈；操作全是 `state → newState`、**不改入参**；历史封顶 30 条丢最旧；每组截断记 `folded` 可查；点当前中心 → 原样返回不重复压栈），`radial-demo.html` 从只读变可点（点节点=换中心、点图例=折叠、Esc/返回=出栈且**不重新请求**、`reqToken` 作废先发后到的响应）；守卫 `check_radial_state.js` 9 节 41 项 + `_falsify_radial_state.py` 6/6（变异 B 曾因锚点打在走不到的路径上 MISS，改到组装那步才红）；**未接主图谱**；上一版 V11.109（第七十二次）：`APP_VERSION` = V11.109、`API_VERSION` 仍停在 **V11.97**（两套号**第二十二次分开** —— 本版只动前端，`web_service/` 一行未改）—— **分层布局按面板长宽比换列**：原「每 depth 一列」把 158 个节点堆成 7,254px 竖条（整图长宽比 0.03）；改成全局反解「每列行数」（目标取实际容器宽高比）→ 长宽比 1.08；同层按语义组排序让同色聚块；守卫无头第 37 节 7 项 + `_falsify_graph_layers.py` 4/4；上一版 V11.108（第七十一次）：`APP_VERSION` = V11.108、`API_VERSION` 仍停在 **V11.97**（两套号**第二十一次分开** —— 本版只动前端，`web_service/` 一行未改）—— **径向语义网第 1 步**：新增纯几何 `computeRadialLayout`（按节点数加权分扇区、同扇区同心套环、半径自适应、溢出显式报出）与只读原型页；**未接进主图谱**，也没做 re-root；守卫 `check_radial_layout.js` 12 项 + `_falsify_radial_layout.py` 4/4；上一版 V11.107（第七十次）：`APP_VERSION` = V11.107、`API_VERSION` 仍停在 **V11.97**（两套号**第二十次分开** —— 本版只动前端，`web_service/` 一行未改）—— **筛选后未勾选的节点必须消失**：原判据「没有可见边才藏」会留下「类型没勾选但还连着已选边」的节点；多选/单选统一改成按节点 `type` 直接隐藏；守卫 `check_graph_filter.py` §7 两项 + `_falsify_graph_filter.py` 7/7；上一版 V11.106（第六十九次）：`APP_VERSION` = V11.106、`API_VERSION` 仍停在 **V11.97**（两套号**第十九次分开** —— 本版只动前端，`web_service/` 一行未改）—— **多选筛选勾选语义修正**：空数组曾被同时当成「全显示」与「一个都没选」，导致「取消勾选」变成「只显示这一项」；新增 `filterActive` + 首次改动时 `materializeFilter()` 物化 → 勾上=显示、取消=隐藏、全取消=全隐藏、换词复位；守卫 `check_graph_filter.py` §6 八项 + `_falsify_graph_filter.py` 6/6；上一版 V11.105（第六十八次）：`APP_VERSION` = V11.105、`API_VERSION` 仍停在 **V11.97**（两套号**第十八次分开** —— 本版只动前端，`web_service/` 一行未改）—— **关系列表侧栏也用 5 组色**：`getRelationColor()` 改走 `typeGroup()` + `NODE_GROUP_COLORS`（逐类 `NODE_COLORS` 只作兜底），侧栏三处共用它；守卫 `check_graph_legend.js` §7 两项 + `_falsify_graph_legend.py` 5/5；上一版 V11.104（第六十七次）：`APP_VERSION` = V11.104、`API_VERSION` 仍停在 **V11.97**（两套号**第十七次分开** —— 本版只动前端，`web_service/` 一行未改）—— **多选筛选的类型清单不再手抄（B 方案）**：旧面板硬编码 15 条、8 条库里不存在、漏 14 种真实类型（含全库最大的 `etymology_relation` = 31%），**43.4% 选不到**；改成从 `cy.edges` 现算 → `graphRelationTypes`，按 5 组分组（组标题可整组切换），全选 = 图上全部真实类型，色点用 `NODE_GROUP_COLORS`；守卫 `check_graph_filter.py` 5 节 + `_falsify_graph_filter.py` 4/4；上一版 V11.103（第六十六次）：`APP_VERSION` = V11.103、`API_VERSION` 仍停在 **V11.97**（两套号**第十六次分开** —— 本版只动前端，`web_service/` 一行未改）—— **中心词在全图模式下没被标成 `center`（真 bug）**：`/full_network` 的中心节点是 `{type:'word', is_center:true}`，前端 `extractRelationType` 拿到 `'word'` → 中心词灰色（不是红）、悬停/信息框显示英文；改法：全图加载处 `is_center → 'center'` + `relationTypeName` 补 `center: '中心词'`；守卫 `check_graph_center.js` 5 项 + `_falsify_graph_center.py` 3/3；上一版 V11.102（第六十五次）：`APP_VERSION` = V11.102、`API_VERSION` 仍停在 **V11.97**（两套号**第十五次分开** —— 本版只动前端，`web_service/` 一行未改）—— **图谱悬停卡片**：一行字 → 结构化信息卡（词形 / 关系类型 + 组色圆点 / 第 N 层 · 单击看释义 / 有变体时列「写法」），`textContent` → `innerHTML` 必须配 `escapeHtml`（词形来自词库，防 XSS）；守卫 `check_graph_tip.js` 15 项 + `_falsify_graph_tip.py` 4/4；上一版 V11.101（第六十四次）：`APP_VERSION` = V11.101、`API_VERSION` 仍停在 **V11.97**（两套号**第十四次分开** —— 本版只动前端，`web_service/` 一行未改）—— **图谱「同形归一」**：`-logy/-logia/-λογία`、`βίος/βῐ́ος/bios`、`ion/ἰόν/ἴων` 同一词形的不同写法并成一个节点（角标 +N）；`variantKey` = NFD 去附标 + 希腊转拉丁，**保留 `*`/`-` 前缀**（重建形、词缀不硬合），实测 biology 159→149；守卫 `check_graph_variants.js` 18 项 + `_falsify_graph_variants.py` 4/4；上一版 V11.100（第六十三次）：`APP_VERSION` = V11.100、`API_VERSION` 仍停在 **V11.97**（两套号**第十三次分开** —— 本版只动前端，`web_service/` 一行未改）—— **图谱分层布局（depth = 时间轴）**：非星形图从 cose 换成确定性 `computeLayeredLayout`（纯几何可复算），每 depth 一列、**左老右新**、同列垂直堆叠居中，不用 cytoscape `breadthfirst`（黑盒、无头测不了）；守卫无头第 37 节 4 项 + `_falsify_graph_layers.py` 3/3；上一版 V11.99（第六十二次）：`APP_VERSION` = V11.99、`API_VERSION` 仍停在 **V11.97**（两套号**第十二次分开** —— 本版只动前端，`web_service/` 一行未改）—— **图谱颜色收敛 5 组 + 常驻图例 + 主链加粗**：`NODE_COLORS` 32 种类型各一色、三条红线分不清 → 新增 `RELATION_GROUPS`（32 → 5 组）+ `NODE_GROUP_COLORS`/`EDGE_GROUP_COLORS`，`getNodeColor`/`getEdgeColor` 走 `typeGroup()`（中心红 / 词源链绿 / 构词橙 / 语义蓝 / 其他灰），词源链边加粗 2.5 提亮 0.85（主链一眼看出「从哪来」），常驻图例 5 色块与组色逐字一致；守卫 `check_graph_legend.js` 34 项 + `_falsify_graph_legend.py` 4/4；上一版 V11.98（第六十一次）：`APP_VERSION` = V11.98、`API_VERSION` 仍停在 **V11.97**（两套号**第十一次分开** —— 本版只动前端，`web_service/` 一行未改）—— **图谱「全图模式」默认深度 3 → 2（毛球收口）**：`GRAPH_CONFIG.fullNetworkMaxDepth: 2`，biology 全图 509 节点收口到 159（−69%，collection 远亲团 0 个，见 `measure_graph_hub.py`）；上一版 V11.97（第六十次）：`APP_VERSION` = `API_VERSION` = V11.97—— **把压在词源散文里的「Etymology tree」切出来**：新增 `web_service/etymology_split.py`（全库 **98,699 行 / 46,396 词形 = 9.8%**，切出 **99.8%**、切不出 **0.2%** 就原样返回，**不重排不改写**），`/api/word/<w>` 在 `metadata.merged` 里多下发 `etymology_tree` / `etymology_prose` 两个字段，`etymology_text` 原文**一个字不动**（AI 上下文与翻译记忆的键都挂在它上面）；前端新增 `etymology-tree-module.js`：树收进「🌳 原始词源树（N 行结构化数据）」折叠块、正文只显散文，**翻译源也跟着只送散文** —— 整棵树送进模型正是 V11.95 `biology` 复读事故的入口）；上一版 V11.96（第五十九次）：**形态规则真的进了 AI 上下文**：`build_context` 注入 `_render_variant_slots()`（此前只有 `/api/analyze_morphology` 带规则，`/api/ask` 一处也没有）；**「800 多类形态规则」纠正为实测 25 组 / 78 个分类槽**（规则集 v2.0，`ai_helper.variant_slot_stats()` 现算）；未命中话术改成「规则集未命中 ≠ 数据库没有」；规则块必须带「按拼写匹配、未做语义校验」的 caveat（`antibody` 会字面命中 `an-`）。上一版 V11.95（第五十八次）：**MT 复读防护**（`tm_store.looks_runaway` 两条判据：长度比值 1.8 / 24 字窗口重复 > 4；在 `remember()` 的 INSERT 之前拦、在 `api_translate` 写回之前再判一次并重试一次）：**根因不是模型偶发复读，而是 TM 的「已有行不覆盖」把一次事故永久化**；上一版 V11.94（第五十七次）：**网页加 favicon**（`index.html` 三条 `<link>`；`favicon.ico` 7 帧 16…256、`img/engnet-icon.svg` 矢量、apple-touch 180）：**无窗口启动器不占任务栏**，用户看到的那个图标就是标签页图标，没有它 = 空白方框；上一版 V11.93（第五十六次）：**品牌更名 EngNet + 新图标**（四叶徽记 7 帧 16…256）：只改**用户可见名**（`display_name` / `MyAppName` / 网页 `<title>` / `app.ico`），**包身份 `EtymologyRAG.Desktop` 与数据目录 `%LOCALAPPDATA%\EtymologyRAG` 一个没动**（改名连带改路径 = 改名即丢数据）。上一版 V11.92（第五十五次）：**首启免责声明升 v1.1** —— 正文 6 段 → 8 段（AGPL 单列一段并明写「可逐行核对」；商店版的「省事」三件事补上**自动更新**；在线 AI 明确「请求由你的电脑直连你填的服务商，我们看不到也不保存」；数据段补具体路径 `%LOCALAPPDATA%\EtymologyRAG` 与「卸载会连数据一起删」；参考段把责任边界落到用途上 ——「不是考试答案 / 翻译定稿 / 医疗法律金融依据」）。`DOC_VERSION` 1.0 → 1.1：判据是 `accepted is True` **且**版本相同，所以**所有老用户会再弹一次**（故意的，不替老用户点头）。五个字面量保留（开源地址 / 一键安装 / 一对一技术支持 / API Key + 费用 / AGPL-3.0），由 `check_consent_gate.js` §10.1–§10.5 钉住。`APP_VERSION` = `API_VERSION` = V11.92（**第五十五次同步** —— `consent.py` 属于 `web_service/`，`/api/app/firstrun` 下发的 `doc_version` 取值跟着变了）。
   那一次是 V11.91（第五十四次）：**词库进 MSIX** —— `build/windows/make_msix.py` 新增 `--with-data` / `--data-dir`，进包清单只认 `data/DATA_VERSION.json`（9 个库 + 清单自身），落点 `<程序目录>\data`（与 exe 同层，`launcher` 候选 0 正好命中），同卷硬链接、跨卷复制；`precheck` 按声明分档（词库单文件上限 8 GiB / 程序文件 1 GiB），`verify_package` 改流式读（`zf.read` 4.534 GiB 会撑爆内存）。实测 4.570 GiB → 891.6 MiB（5.25:1 / 167 s），**4 GiB 单文件墙不存在**（`makeappx` 直接收下 4.234 GiB 的 `vocabulary.db`）。`APP_VERSION` = V11.91、`API_VERSION` 仍停在 **V11.90**（两套号第八次分开 —— `web_service/launcher.py` 只改注释，HTTP 接口没动）。
   那一次是 V11.90（第五十三次）：`sources` 从「每源一行」改成「每源全部条目列表」—— 旧写法 `result['sources'][source] = metadata` 是**赋值不是追加**，同源多行互相覆盖，实测挡住 **144,884 行（6.09%）**（`bank` 13 行只有 4 行读得到）；新形状配了四条不变量（行数守恒 / 与 `entries` 同源 / 不串源 / 值必须是列表），由 `check_word_payload.py` §6 独立复算。两套号同步到 V11.90。⚠️ 这是一次**有意的破坏性变更**（对象 → 列表），仓库内 0 个读者。
   上一次（V11.89）也没有递增：`web_service/` 一行未动（只动 `data_processing/`、词库与 `tests/`）→ `APP_VERSION` = V11.89，`API_VERSION` 仍停在 **V11.87**。这是两套号**第七次分开**（前六次是 V11.46 / V11.48 / V11.67 / V11.79 / V11.80 / V11.88）。
   **那一次是 V11.89（第五十二次）**：kaikki 侧语义关系的分类槽从「英文字段名」改成中文 —— 生产者 `build_unified_index_v2.py` 改走唯一权威 `wordnet_fields.classify()`（原来直接把 `rel_type` 写进 `sub_category`），新增回填脚本 `data_processing/backfill_relation_names.py` 改写 **183,041 行**（干跑默认 / `--apply` 先备份 4.53 GB 再单事务 / 五项对账 / 幂等 0 行），新增守卫 `tests/check_relation_names.py`（7 节 53 项）。路由数不变（32 条），接口结构一行没变，只有分类槽的取值从英文变成中文。
   上一次（V11.88）也没有递增：只动 `tests/`（新增版本号同步守卫）→ `APP_VERSION` = V11.88，
   `API_VERSION` 仍停在 **V11.87**。这是两套号**第六次分开**
   （前五次是 V11.46 / V11.48 / V11.67 / V11.79 / V11.80）。
   **那一次是 V11.88（第五十一次）**：新增 `tests/check_version_sync.py`，把「改一次版本号六处一起走」变成可判的（7 节 43 项 + 内建自测）；`web_service/` 一行未动，路由数不变（32 条），`API_VERSION` = V11.87。
   上一次是 V11.87（第五十次）：`ai_helper.question_types` 补最后三条结构（关键词 92 → **95**，全是结构、没有一条裸词），把 `check_question_type.py` §7 里钉了两版的三个已知缺口清零：`是从哪来的`（带主语约束 —— 不带时`这个例句是从哪来的` 会被判成词源）/ `在上下文里(指|表示|是)` / `\bmean\s+here\b`。新增量测 `tests/measure_question_type_gaps3.py`（4 节）与假绿检验 `tests/_falsify_v1187.py`（8 变异 8 命中）。路由数不变（32 条），`API_VERSION` = V11.87。
   上一次是 V11.86（第四十九次）：新增 `web_service/datacheck.py`
   （词库完整性对账唯一出口：读 `data/DATA_VERSION.json`，默认只比 9 个库的字节数，
   `--deep` 才算 sha256），新增路由 `/api/data-status`（31 → **32** 条），
   `--selftest` 多出 `data_version` / `data_integrity` / `data_db_present` /
   `data_total_bytes` 四行，新增 `--deep` 开关。`API_VERSION` = V11.86。
   上一次是 V11.85（第四十八次）：**没有新模块、没有新路由**（仍 31 条），
   改的是 `web_service/launcher.py` 的词库目录解析 —— 原来写死「exe 旁边的 `data`」，
   MSIX 版装进**只读**的 `WindowsApps` 之后那句永远指向不存在的目录；
   改成候选探测：`<exe>\data` → `%LOCALAPPDATA%\EtymologyRAG\data` →
   `%LOCALAPPDATA%\Programs\EtymologyRAG\data`，**谁有主库接谁**；
   `--data-dir` 与 `ETYMOLOGY_DATA_DIR` 仍然压过探测。`--selftest` 多出
   `data_source` / `data_candidates` 两行。`API_VERSION` = V11.85。
   上一次是 V11.84（第四十七次）：新增 `web_service/prefix_search.py`
   （前缀搜索唯一出口），`/api/search` 与 `ai_helper` 的前缀分支都改走区间扫描；
   **没有新模块以外的东西**（路由数不变），`API_VERSION` = V11.84。
   再上一次是 V11.83（第四十六次；V11.82 与 V11.83 一起同步）：
   新增 `web_service/opendb.py`（SQLite 打开唯一出口：按文件头判明文/密文，
   收口 19 处 connect / 15 处 except / 6 处 row_factory）+ `web_service/dbkey.py`
   （密钥三级查找，只出 raw key）+ `web_service/watermark.py`（作者签名，V11.82）；
   **没有新路由**，但 `/api/sysinfo` 多出 `build.watermark` 与 `db: {present, source}`
   两块，`--selftest` 多出 `build` / `db_kind` / `db_key` / `db_driver` 四行。
   ⚠️ **无密钥启动是退出码 2**，不是空库降级；两种病因（加密库 vs 文件损坏）分两条写，
   因为头 16 字节不是魔数时**这两种可能无法区分**，不许猜一个。
   更早是 V11.81（第四十五次）：新增 `crashlog.py` / `sysenv.py` / `consent.py` 三个模块
   + 四条路由（`/api/sysinfo`、`/api/app/open-folder`、`/api/app/firstrun`、`/api/app/consent`）。
   再上一次是 V11.78（第四十四次）：新增 `web_service/ai/` 包
   （`config.py` 模式与优先级 / `providers.py` 三家后端 + 真探针 / `__init__.py` 门面）
   + 两个新路由 `GET` / `POST /api/ai/config` + `--ai` 等 7 个启动参数
   + `/api/ai/status` 响应体多出 `mode` / `degraded` / `degrade_reason` / `chain` / `probe` / `warmup`。
   ⚠️ **`/api/ask` 在「没模型」时从 400 改成 `200` + `answer: null` + `answer_available: false`**
   —— 这是**响应契约的变化**：消费者要按 `answer_available` 判，**不能按 `answer` 是否为空判**
   （「没检索到内容」与「没有模型」是两件事，前者 `answer_available` 也是 false）。
   上一次是 V11.77（第四十三次）：新增 `web_service/paths.py`，13 个模块 **19 处**
   `dirname(dirname(abspath(__file__)))` 全部改走它，两个可写库迁出安装目录。
   再上一次是 V11.76（第四十二次）：新增 `web_service/db_guard.py`（只读 + 启动五道闸门），
   `--host` 默认改 `127.0.0.1`，删掉自 V11.1 起空转的 `--api-key`，日志目录改绝对路径。
   再上一次是 V11.75（第四十一次）：`detect_question_type`
   关键词表再补 4 条**结构**（`来自(?!\s*的)` / `借自(?!\s*的)` /
   `mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)` /
   `(?:mean|meaning)\s+in this context`）与 6 条同族措辞，修掉**最后三个**覆盖洞
   （`这个词来自哪里` / 中英混写 / `in this context`）；**没有新增接口、没有新字段、没有动数据库**。
   ⚠️ 四条里**没有一条是裸词**：裸 `来自` 跨度 2 与 `意思` 持平，会抢走 `来自 的意思是什么`；
   裸 `在这个上下文里` 会把 `用 take 在这个上下文里造个句子` 抢成 wsd（守卫 §12.3 / §12.9 钉住）。
   上一次是 V11.74（第四十次）：`detect_question_type`
   关键词表补 2 条**结构正则**（`does .+ mean[^\w]*$` / `derivatives? of`），修掉两个
   英文覆盖洞。⚠️ 同样不许退回裸词（守卫 §11.2 / §11.3）。
   再上一次是 V11.73（第三十九次）：新增
   `web_service/degree_scale.py` 查询层 + `--degree-scale-db` 开关 + `/api/degree-scale/status`
   + `metadata.degree_scale` 字段（**不碰主库，新建 `data/degree_scale.db`**）。
   ⚠️ 只在 `metadata` 下发、顶层不许有第二份（守卫 §6 钉住）。
   再上一次是 V11.72（第三十八次）：9 个 `--*-db` 开关
   全部并进 `db_switch` 三态、`vocab_sync` 关掉之后 6 条路由 0 个 500、
   `word_family` 的 `/status` 关闭时 `zipf_db` 是 `null`（以前是字符串 `'off'` 且仍报可用）。
   ⚠️ 只看 `/api/stats` 判不出进程新旧（**它读的是硬编码常量**）：用功能探针 ——
   `curl /api/word/take/collocations` 有 `stats.min_count` 即 ≥ V11.36；
   `curl /api/word/bank/metadata` 有 `definition_tags` 即 ≥ V11.35；
   `curl /api/word/take/collocations` 的 `stats.ranking == "corpus-freq"` 即 ≥ V11.36；
   `curl /api/word/take/reference` 有 `phonetic_scheme` 即 V11.37；
   `curl /api/word/take/collocations` 的 `prosody.min_tokens` 存在即 V11.38；
   `curl /api/wordnet/status` 有 `domain_kinds` 即 V11.40（`synsets` = 107,519 才是真连上了库）；
   `curl /api/pron-us/status` 有 `arpabet_tokens` 即 V11.41（`words` = 126,052 才是真连上了库）；
   `curl /api/word/take/collocations` 的 `stats.rows` ＞ 300 万即 V11.42（Brown 口径只有 149,123）；
   `curl /api/word-family/status` 的 `ranking == "zipf+corpus"` 即 V11.43
   （V11.39～V11.42 是 `zipf+brown`；`freq_words` = 68,847 才是真的换了语料，
   Brown 口径是 21,569）；
   `curl "/api/word/radio/network?max_nodes=50"` 的 `nodes` 里 **`type` 有 ≥ 8 种**即 V11.44
   （V11.43 及以前只有 **1 种** —— 这个缺陷不报错：图谱照画、节点照 50 个）；
   `curl /api/word/orchestra/cooccurrence` 有 `edges` 即 **V11.45**（这个接口 V11.44 及以前
   根本不存在；它与 `/collocations` 是两件事 —— 返回的是「一阶搭配词之间谁跟谁抱团」，
   如 `metropolitan–opera` PMI 8.9，**不新建库**，是同一张表的查询时派生视图）。
   ⚠️ **上面全是后端探针，它们判不出「页面能不能渲染」**：V11.27～V11.45 这些探针条条正常，
   而真实浏览器里是白屏。前端要单独一条：
   `agent-browser eval "document.getElementById('app').children.length"` 必须 **> 0**
   （白屏时是 **0**；`/` 的状态码、`curl | diff` 全都看不出区别）。
   判定规则见 `AGENTS.md` §1 规则 3。
   （本条原写作「同步五处，含 API_VERSION」，是错的：那会让纯前端版本也去改后端版本串。）
8. **不要把没验过形态的外部数据整块写进状态**（localStorage **和**后端响应都算外部）。
   见流 9：违了不抛错，只会静默把用户的单词本换成空的、或者让他加的词刷新就没。
9. **不要让同一份清单存在两份实现**。`index.html` 的 `<script>` 顺序是**唯一来源**，
   无头回归必须**解析它**而不是手抄（V11.29 前的实况：两处各写一份、互不校验，
   顺序错时回归照自己那份跑、**照样全绿**，而浏览器里是白屏）。
10. **词性的别名 / 中文标签 / 展示顺序只许有一份**：`web_service/pos_norm.py`。
    前端**不许**再写一份词性中文表 —— API 已经把 `pos_labels` / `pos_rank` 算好给它了。
    （实测 `pos_list` 里有 **31 种**词性字符串，`adjective` 21,479 行 / `adverb` 4,481 行
    **全部来自 wordnet**，其余源写 `adj` / `adv`；两张表迟早对不上，症状是「同一个词出现
    两个『形容词』分组」——不报错，只是看着奇怪。）
11. **不要出现与共享上下文 `ctx` 同名的局部变量**（V11.29：`ai-module.js` 里
   `var ctx = initAudioContext()` 让 6 个 AudioContext 的 API 被当成 ctx 依赖，
   静态分析因此失真）。**改了任何跨模块导出名，必须跑 `tests/check_ctx_contract.py`** ——
   它钉住 48 个「模块↔模块」依赖点：提供方改名/删导出必须变红。
   （那 128 项「关键接口」只钉模板引用的名字，**盖不住跨模块调用**：`switchTab` 改名后
   整轮回归 exit 0、全绿，因为消费方写的是 `if (ctx.switchTab)` —— 静默失效。）

12. **不许把「字符串上像」当证据：让数据自己承认。** 拉丁前缀归一（V11.30）的落点必须是
   **语料里已存在的 target 形态**（`prefix_variants()`）+ **正字法对齐**（词根正好从被剥
   前缀处开始），且**永不发明新词根**。宽口径的字符串剥离试过：新增 43,619 对 / 覆盖 36,689 词
   （9.20%），头号「词根」是 `mun`(+768)（例词 `autoimmune` / `anticommunism`）—— 全是巧合，
   整体否掉（见流 3）。
   改动后必须验**两个方向**：该接上的接上了、**不该接的没接上**（`expect` 不许接 `pect`、
   `per`/`trans` 这类前缀形体不许当词根）。

13. **不要让同一份「字段/类型/分类」清单手抄在第二个地方**（V11.32）。这是规则 9 的
   **数据管线版**：`convert_wordnet_to_jsonl.py` 的字段清单、`integrate_wordnet.py` 与
   `build_unified_index_v2.py` 的 `field_mapping`、`classify_relation()` 的 `relation_map`、
   连测量脚本自带的 `WORDNET_REL_FIELDS` —— 曾经是**五份**独立抄本，其中两份停在 6 项，
   于是 **11 个字段 / 301,412 条关系静默丢失**，没有任何一步报错。
   ⚠️ 而且这种病**用「A 表 == B 表」永远查不出来**（两份都缺同样的项，比对自然通过）：
   必须有一条**反方向**的检查 —— 读**源的 key**，要求每个都在映射表里
   （`check_wordnet_field_map.py` §3，行等距抽样 1,000 条）。映射→库、源→映射，
   两个方向都查上，闭环才算有。

14. **判据要落在数据侧，而且要选对方向**（V11.33）。反义分层时，路线图原本的判据是
   「`target` = 否定前缀 + 原词 → 噪声」，等于**把构词方式当质量标签** —— 会把
   `happy/unhappy`、`possible/impossible`、`regular/irregular` 全清掉。真正的判据是
   **「带前缀那一侧在不在词条库里」**（`data_processing/antonym_taxonomy.py` 的 `classify()`），
   落在数据侧而不是字符串形状上。
   ⚠️ **而且方向本身是设计**：看**基形**（"基形不是词条就算噪声"）会误杀
   `finity/infinity`、`abled/disabled`、`scathed/unscathed`（61 条，全真 —— 它们的基形是
   逆构/黏着形）；必须看**带前缀的那一侧**。写这类判据时**两个方向各算一遍再对比名单**。
   ⚠️ **词条判据只能用 WordNet（147,306 条人工编目），不能用 kaikki**
   （136 万 headword，连 `nonabhorrent` 都收，5,789 个前缀形里只漏 80 个 = 判不出来）。
15. **能标就不删，隐藏必须报数**（V11.33）。反义里 535 条（2.26%）结构上不可能是词形
   （`antonym(s) of “independent of references`、`by choice`），**只在界面上不展示，
   库里的行一条不删**：删库不可逆，且等于用 AI 的判断替用户做决定。
   同时**必须显示隐藏条数**（`hiddenRelationCount` → 「另有 N 条无效条目已隐藏」），
   否则就是「降级不许静默」的反例。跨语言常量
   `HIDDEN_RELATION_SUB_CATEGORIES`（`constants.js`）必须等于
   `antonym_taxonomy.SUB_INVALID`，由 `check_antonym_taxonomy.py` §5 对账。
   ⚠️ **黑名单只能靠"结构上不可能是词形"，不能靠"词像不像"** —— 曾加 `'negative'`
   想抓否定注记，误伤真术语 `north pole → negative pole`。


16. **收敛表也只许有一份**（V11.35，规则 10 的语域版）。语域 14 个 code / 6 个组 / 固定排序位、
    80 个主题中文名、`primary_topic()` 判据，全部在 `web_service/register_taxonomy.py`。
    前端**一个中文标签都不许存**，脚本也不许再抄一份（`tests/measure_register_gap.py` 是
    `import` 它的）。⚠️ **表外的值一律返回 `None`，不许猜**：`tags` 有 627 种、`topics` 有
    721 种，凭字面猜等于把噪声当标签。⚠️ 而且**必须区分「语域」与「态度」**：
    `derogatory` / `vulgar` / `humorous` / `usually` / `especially` 等 11 种（65,568 次）
    是**说话人的态度**，混进语域会让用户没法用同一个心智模型理解，归第 10 项。
17. **义项级数据的下标必须「证明」而不是「假设」**（V11.35）。`word_sense_tags.def_index`
    指向「那一行里的第几条释义」，它成立**只因为** `build_unified_db.py:161-166` 按 sense 顺序
    对每条非空 gloss 追加一个条目 —— 所以回填必须逐行断言
    `len(defs) == cnt[line_no]`，不符就整事务 `ROLLBACK`（干跑对全部 1,492,835 行核对过）。
    ⚠️ 而且**下标只在同一个空间里可比**：库的 `def_index` 是「行内序号」，
    API 的 `definition_tags` 键是「跨行去重后的序号」，两者**只能按释义文本对账**
    （守卫第一版拿两个下标直接比，报出 `API [5,13,30,40] / 库 [3,5,6]` 的假失败）。
18. **词级 ≠ 义项级：有部分义项成立时，不许把结论扩展到整词**（V11.35）。
    带语域的条目里 **19.93%（29,014 条）只有部分义项带标签** —— `bank` 第 5 条释义是俚语、
    第 1 条不是。所以标签只能挂在义项上，界面上也得挂在对应那条释义上。
    守卫用「部分义项带标签的行数 > 10,000」把这条钉死（`_count_partial_tagged_rows`，
    带内建自测），因为**把标签按词平摊后界面看不出任何异常**。
19. **语料读取只许有一份实现**（V11.36）。`web_service/brown_corpus.py` 是唯一入口：
    文件筛选（`TEXT_FILE_RE` 按 `ca01` 式命名）、标签归一（`norm_tag`）、词性中文标签
    （`POS_LABEL`）、词形门槛（`is_word`）、切词（`tokenize` / `iter_sentences`）。
    `word_family.py` 已经改成调用它 —— **别在别的脚本里再写一遍 `[A-Za-z]+` 的 findall**。
    ⚠️ `brown.zip` 是**带词性标注**的（`The/at Fulton/np-tl`）：在整行原文上正则切词，会把
    `np` / `tl` 切成「单词」，而它们**本来就是全小写**，靠「只留小写」过滤根本挡不住 ——
    `word_freq` 的频次第一因此长期是 `nn`（169,970 次），比 `the` 还高。
    **「字符串上像」不算证据**：判「是不是词」要看形态（`is_word`），不是看大小写。
20. **统计产物的门槛必须随库存**（V11.36）。`data/collocations.db` 的 `window` /
    `min_count` / `min_target_freq` / `corpus_tokens` 都存在 `meta` 表里，查询层**照读**，
    代码里不许写第二份。理由：统计产物的「参数」和「数据」是一体的 —— 拿库里 `min_count=2`
    的数据、在代码里按 3 过滤，用户看到的数是自相矛盾的。
    ⚠️ 而且**守卫必须能独立复算**：所以库里另存 `targets(word, freq, pos)` 与
    `collocations.colloc_freq`，让守卫从 `(count, fa, fb, N, 2W)` 重算 PMI ——
    只存一个 `pmi` 列，守卫就只能拿生成它的代码自证（假绿检验 O 项专门盯这条）。
21. **「相邻≠搭配」要分两组，别混排**（V11.36）。实词（看共现强度，PMI 当门槛）与
    介词/小品词（`in`/`rp`/`to`，看出现频率、PMI 天生≈0）**可信度含义不同**，
    排在一起用户会把 `of` 读成强搭配。两组都必须「次数优先、PMI 做并列次序」——
    纯 PMI 排序会把 `count=2` 的生僻词顶到最前（`take ← hetman`）。
22. **两套音标体系不许混成一块**（V11.37）。`data/ecdict.db` 给的是「英式音标
    （重音 `'`、长音 `:`）」，主库 `words.pronunciation` 是**真 IPA 的 JSON 数组**；
    两者是**不同记法**，响应里必须带 `phonetic_scheme` 说明串，界面上分两块显示。
    ⚠️ 别以为 ECDICT 音标是纯 ASCII —— 实测 218,065 条里 **69.59% 含 IPA 专用字符**
    （`ə` / `ʊ` / `ɑ` / `ɡ`），只有 28.28% 是全 ASCII 的 `twi:n` 式写法。
    这条是**上一版调研文档自己写错、被守卫的 `char(712)` 统计推翻**才订正的。
23. **排名不是频次，文案必须带 `#`**（V11.37）。`bnc_rank` / `frq_rank` 是**名次**
    （越小越常见，截断在 50,000 / 47,062），不是「出现次数」。前端只许通过
    `ecdictRankText()` 渲染成 `#3,332`；直接写 `3332` 会被读成 3,332 次出现。
    ⚠️ 同类错误还有：「`collins` 是 1–5 星、`oxford` 只有 `1` 一种值」——
    把 `oxford=1` 渲染成「1 星牛津」也是把编码当含义。
24. **「查到了」不等于「它告诉了你答案」，更不许用 `0` 冒充「中性」**（V11.38）。
    SentiWordNet 里 **76.33%** 的 synset 是 `Pos=Neg=0`（纯客观），把它们算进平均，
    等于给每个词都掺了 76% 的「中性投票」—— `kill` 会从 **-0.238** 被稀释成 **+0.000**。
    正确做法：**只聚合非零义项**，并且把「有多少义项没数据」作为 `share` 单独报出来；
    证据不足时 `polarity = null`，而不是 `0`。同理，语义韵的分母是「**有极性的次数**」
    而不是「总次数」，代表性另用 `evidence_share` 表达。
25. **证据不足不许给分，聚合分数必须自带解释**（V11.38）。`usable:false` 时分数是
    `null`；`goodness` 只有一个搭档 `badness`×3 就会被算成 **-0.833**、`shock` 只有
    `mild`×2 就是 **+0.850** —— 数学没错，但那是**一个搭配词**，不是语义韵。
    所以双门槛（`min_tokens=10` 且 `min_share=0.15`，写在 `collocations`/`polarity`
    的 `meta` 里，代码不写第二份）+ 分数旁边必须列 `drivers`（按 `|极性×次数|` 排序）：
    `bad` 的分数 ≈ **+0.027** 而它是贬义词 —— 因为头号搭档是 `good`×12（`good or bad` 对举），
    这个解释**必须显示出来**，否则用户会以为「这个词中性」。
    ⚠️ 还有一条方法论：**「独立复算」不许调用被测函数**。守卫自己 `sqlite3` 查库自己算，
    否则被测代码改坏时两边一起变、永远相等 = **拿它自证**（V11.38 假绿检验 D 项就这么差点漏掉）。
26. **「查不到」不许写成 `0`，尤其是这个量本身以 `0` 为有效值的场合**（V11.39）。
    `wordfreq` 的 `zipf` 词表最低 **1.01**、**一条 0 都没有**，所以 `0` 在库里根本不存在；
    如果代码在「查不到」时给 `0`，界面就会把它渲染成「0.00 极罕见」——
    而它可能只是**专名 / 新词 / 拼写变体**。这与规则 24（用 `0` 冒充「中性」）是同一个坑的
    第三次出现（第一次 V11.35 的 `0 or X`、第二次 V11.38 的 `polarity=0`）。
    落点：查询层返回 `zipf: None` + `reason='not-found'`；前端用 `!(m.zipf > 0)` 判空，
    **不写 `m.zipf === null`**（后端哪天退回给 0，这里也不许渲染），
    tooltip 必须明说「**不等于**它罕见」。
27. **量纲不同的信号只许做字典序，不许做算术**（V11.39）。词族排序是
    `Zipf（对数 0–8）→ Brown 次数（整数）→ 义项数 → …`：**逐级比较、绝不相加、绝不加权**。
    把 `zipf × 10 + log(freq)` 这类「综合分」调出来看着更聪明，实际是**伪造精度**
    （权重怎么定、量纲怎么平，全是拍脑袋，且无法被外部事实反驳）。
    同理**宁可少存一列也不存假精度**：`zipf` 只有 **562** 个取值（`1.01` 上并列 3,507 个词），
    所以库里**故意没有 rank 列**。
28. **别拿「字节偏移」当 ID**（V11.40）。WordNet 的 `offset` 是 WNDB 文件的**字节位置**，
    换一版就全变 —— 按它跟 SentiWordNet 对齐只中 **0.005%**，按「词 + 义项序号」中 **80.48%**。
    跨源只认**语义键**；偏移量留在库里当内部检索列，**一个字都不出接口**
    （`oewn.py` 的返回里除 `head` 外没有任何 `off` 字段）。
29. **「界面上有这句」要钉整句，不能只钉一个词**（V11.40）。`不做对齐` 四个字在
    `index.html` 的 HTML 注释里也有一份，守卫查子串就永远绿 —— 把界面那句删掉照样通过
    （假绿检验 E 项第一次跑就是这么漏的）。判据落点必须落在**用户真能看到的那段文本**上。
    同类：`offset` 不许出现，也不能写成「全文 grep `offset`」（注释里解释「为什么不用 offset」
    是必要的）→ 只禁 `s.off` / `s.offset` / `offset:` 这种**当成字段用**的写法。
30. **同一件事的两套编码不许混用**（V11.40）。OEWN 的 `index.sense` 用数字 `1..5` 表示词性、
    `data.*` 用字母 `n/v/a/s/r`；混着用不会抛异常，只会让**词性静默变空**。
    进库前统一，守卫再独立断一次「两处必须是同一套」。
    同理还有**分组键**：义项序号按 `lex_id` 分组（`heavy` 排到 27、`cosy` 有三个 `sense_no=1`），
    按 `head` 分组会把 6,987 组算成「不连续」——**判据的方向本身就是设计**。
31. **行内注释要在分词之前剥掉，别指望「解析失败会报错」**（V11.41）。CMUdict 有 **22 行**
    带 `# foreign french` / `# place, danish` 这种行尾注记；不剥就会把 `french` / `danish`
    当音素 —— 音素表从 **69 涨到 84**，`parse_line()` 不抛异常，坏行数还是 **0**。
    落点：`parse_line()` 先 `split('#', 1)[0]`，再把 `commented` 计数写进 `meta.inline_comment_lines`
    （**只报数不隐瞒**，守卫独立数一遍必须是 22）。
32. **同一个词的第二种读音不是「另一个词」**（V11.41）。CMUdict 用 `word(2)` / `word(3)` /
    `word(4)` 表示变体，共 **9,114** 条；当成新词会让 `read`（现在时/过去式）互相覆盖，
    当成「去重丢掉」则会让用户以为只有一种读法。落点：`pron` 主键是 **`(word, variant)`**，
    `variant` 从 **0 连续**（守卫断连续性），接口下发 `readings[]` 全部读音、**不裁剪**。
33. **重音符号的位置要靠「合法音节首」算，不能靠直觉**（V11.41）。ARPAbet 只给元音编号，
    不给音节边界：`dictionary` 若把 `ˈ` 贴在第一个辅音前就是 `/dˈɪkʃənˌɛri/`（错），
    正确答案 `/ˈdɪkʃəˌnɛɹi/` 需要**从元音往左取最长的合法音节首**（`stɹ` 整体、`ŋ` 永不做音节首
    → `singer` = `/ˈsɪŋɚ/` 而不是 `/ˈsɪ.ŋɚ/`）。同理**不许替源做决定**：1,518 个复合词源里
    两个都是主重音 `1`，转写就出两个 `ˈ`，**不降成 `ˌ`** —— 那是改源。有损转写（三级重音、
    不标闪音/长音）必须写进 `scheme` / `stress_note` 由接口下发，前端不存文案。
34. **「归一化」不是通则，要按源的形态量出来再决定**（V11.41）。OEWN 的 lemma 用下划线，
    不做「下划线→空格」命中率从 97.30% 掉到 **57.84%**（掉 40 个百分点）；
    而 CMUdict 已经全小写、连字符写法与主库一致，做「连字符→空格」**反而少命中 206 个词形**
    —— 同一件「归一化」，两个源两个相反结论。**别把上一项的结论当通则，先量再写**
    （复现：`tests/measure_cmudict_coverage.py` 把四种归一化方案并排列出）。

35. **字段名是标签，不是证据；喂给 AI 的每一句都要按实测重命名**（V11.58）。
    `etymology_detail` 里三个字段名全在暗示一种它们**并不具备**的结构：

    | 字段 | 名字说它是 | 实测 |
    |---|---|---|
    | `language_chain` | 「链」＝年代顺序 | 构建脚本 `build_etymology_db_from_kaikki.py:157–174` 是**首次出现去重**；PIE 在首位 **48.9%**、末位 **3.5%**、两头都不是 **47.6%**，**15,255 条链以 `English` 开头** |
    | `pie_roots` | 「词根」 | 构建脚本只要求「语言是 PIE 且以 `*` 开头」；去掉 `*` 后 **78.0%** 的元素是词缀形态（`*-tōr` / `*-os` / `*-éh₂`），**70.7%** 的词首元素就是词缀 |
    | `origin_*` | 「源头 / 祖先」 | 同样取自 `etymology_links` 的顺序，不保证是真正的词源起点 |

    于是段里的标签一律**按实测写**：「涉及语言」（**不画 `→`**）、「PIE 重建形式」、
    「直接来源」。守卫 §14.2 / §14.3 把这三个说法**两个方向**都钉死
    （必须有「涉及语言」「PIE 重建形式」，**不许**有 `→` / `PIE 词根` / `源头`）。
    ⚠️ **同一个道理也适用于「已知未修」清单**：V11.57 的单子上写「`etymology_relations`
    453,583 行 AI 看不到」，实测它早被 `build_unified_index_v2.py:559` 导成 `relations` 里
    `etymology_relation` 类型 **1,530,274 行**，抽 4,000 个词逐词对账**完全一致** ——
    **清单本身也会过时，动手前先量一遍它**。

36. **「截断」和「去重」必须是两个数，混在一起就是虚报损失**（V11.59）。
    `_build_citations` 的两个上限（每类 5 / 总 20）以前是**函数里的局部字面量**，
    砍掉多少**一个字都不说** —— AI 拿到一份「看起来很完整」的列表，
    于是把「**引用列表里没有**」讲成「**数据库里没有**」。实测（300 个关系最多的词）：
    能引用 **195,665**、只给 **5,858**、**真截断 97.0%**、**300/300 个词全被截**、
    **93.7% 的词至少有一个关系类型一条都没进**。⚠️ 同时去重（`seen`）吃掉的**只有 0 条** ——
    因为 `slot` 恒等于 `f"{src} / {rel_type}"`，dedup key 里已经有 `(src, rel_type)`，
    它只能抓到完全重复的行。**把 0 混进 189,807 里就是虚报**（铁律 38 的形态）。
    ⚠️ 另外两件必须一起说：① 每类 5 条是按 **`relation_type` 的字母序**取的
    （`SELECT * FROM relations WHERE word = ?` 无 `ORDER BY`，走 `idx_relations_word_type`
    → `antonym` 永远第一、`derivation` 永远第二、`synonym` 永远最后），**不是价值序**；
    ② 总数 20 会**饿死用户问的第二个词**（最常用 60 个词里 **58 个 = 96.7%** 单靠自己就吃满）。
    **判据：凡是「有上限」，就必须同时输出 `available / kept / dropped` 三个数，
    且 `kept + dropped == available` 由守卫钉住；没截断时**不许**打空标题。**

37. **假绿检验的「改坏串」必须恰好出现一次，否则 `replace(...,1)` 会打在别人身上**（V11.59）。
    本版真实事故：A 项的改坏串是 `"            'truncated': dropped > 0,"`（**12 空格**），
    而 docstring 里有一行 **16 空格**的同一句 —— 前者是后者的**子串**，
    于是 `str.replace(old, new, 1)` **只替换了第一处 = docstring**，真代码**一个字没动**，
    驱动器报 MISS 假绿。反向约束同款再犯一次：`GUARD_RELAX` 缩进写成 4 空格（实为 10 空格），
    「删掉判据」那一刀**一处都没删掉**。
    **修法（已进共用实现）**：`_falsify_v1126.run_checks` / `reverse_checks` 的预检从
    「`old` 在不在」升级为「**`old` 必须恰好出现一次**」，多次直接拒绝运行、不改任何文件。
    这是铁律 39 的变体：**缩进不同的同名行会互相包含**。

38. **「关掉」和「没设置」必须是两个状态，不能都叫 `None`**（V11.60）。
    六个查询模块以前都是 `_DB = None` + `db_path() = _DB or _default_db()`，
    于是 `None` **同时**表示「启动时没传参数」和「传了 `off`」—— 两者不可区分，
    结果就是 **`--xxx-db off` 一直关不掉**（实测仍开着 **6/6**、接口层 **4/4 关不掉**），
    而 7 个参数的 help 全都写着「设为 off 可关闭 X」：**文档承诺了、代码做不到，且不报错**。
    修法是三态 `DbPath`（未设置 / 关闭 / 指定），关闭时 `path()` 返回 **None**。
    ⚠️ **修完之后踩到两个卡片里没有的坑**：
    ① `db_path()` 第一次会返回 `None`，六个查询入口把 `None` 喂给 `os.path.exists()`
    → **全线 500**；这条路径**从来没被走到过**（铁律 36 的正面例子）。
    ② reason 只有 `db-missing` 一种，关掉时也报它 → 界面说「XX 库尚未构建」，**是撒谎**
    （库明明在，是用户关的）→ 新增 `db-off`，判据只有 `db_switch.reason()` 一处。
    **判据：凡「有开关」，关闭与未设置必须是两个可区分的值；
    且「关掉之后那条代码路径」必须真的跑一次** —— 只判 `db_path() is None` 是不够的
    （那是判容器不是判产物，铁律 41）。

39. **「配置看起来在路由」≠「它真的参与了路由」**（V11.61）。
    `question_types` 里 4 条写成了正则（`给我.*句` 之类），而判据是 `kw in question_lower`
    —— 配置**读起来有意图**、代码**从不执行它**。更贵的是它的下游：`detect_question_type`
    的结果直接选 `system_prompt`（6 个专用分支 + 4 组【重要提醒】），判错**不是降级，是给错指令**。
    ⚠️ 而「永远匹配不上」这个措辞**是错的** —— 字面打出 `.*` 就能命中（4/4）。
    真问题是「**意图覆盖为 0**」：判据方向写错，结论就会说成「实现坏了」。
    **判据：配置里每一条都要能被一条真实输入命中，且要报「命中的是哪条、跨度多少」；
    不许用「第一个命中胜出」——那让「谁写在前面」而不是「谁更具体」决定答案。**

40. **删字段看「谁在读」，不看「它占多少」**（V11.62）。
    `etymology_detail` 是纯白传，但实测它只占响应的 **2.7%** —— 而**体积真正大的**
    `relations_by_source` + `relations_flat`（≈60% + 40%）**都有消费者**。
    拿「占比」当删的依据，会把唯一有人用的那两块删掉、把没人读的留下。
    **判据：先 `grep` 消费者（0 命中才能删），再看体积；两者不可互换。**
    ⚠️ 同一个字段**两个分母差 13 倍**（只算 `metadata` 块 = 35.2%，放回整条响应 = 2.7%）——
    **报占比必须同时说清分母**，否则两个都「对」，合起来就是虚报。

41. **「开关」要分两层看：显示开关 ≠ 请求闸门**（V11.63）。
    `showBilingual` 从 V11.3 起就是个**显示开关**（只挂在模板的 4 个 `v-if` 上），
    而 `translateDetailContent()` 在 `handleSearch` 里**无条件**调用 —— 所以关掉它
    只是把中文藏起来，请求一条不少（实测每换一次词 **7 条**、展开分组后 ≈43 条）。
    **判据：凡是叫「关掉」的开关，必须先证明它真的减少了副作用**（数请求 / 数写库 /
    数网络），而不是只改了一个 `ref` 的初值。
    ⚠️ 只改初值、不动调用点 = **假开关**：用户省不到成本，却以为自己被省了 ——
    这比「没有这个开关」更糟，因为它把「能不能省」这件事从待办里划掉了。
    ⚠️ 反过来：**默认值可以改，「能力」不能删** —— 三态里 `off` 必须一屏内可切回并立刻可用
    （见 `docs/TRANSLATION_PLAN.md` §5 判据 1/2/3）。

42. **受控层必须排在生成层之前，且「它没被调用」要能证明**（V11.64）。
    模板（`plural of X` → 「X 的复数」）命中时若还把句子交给模型，等于「受控」没落地：
    同一句每次措辞都可能不同，而实测错法是稳定的（`Old French` → 「旧法语」）。
    顺序只允许一种：**受控层（模板 / 术语表）→ MT → 保命兜底**。
    **判据：把生成层换成一个「一被调用就抛异常」的桩**，受控层命中必须仍然成功返回。
    只断言 `source='template'` 证明不了它没被调用 —— 它完全可能「先调模型再覆盖结果」。
    ⚠️ 同一段必须有反方向：**自由文本不许被受控层吞掉**（必须仍然走到 MT）。
    受控层「多认一句」比「少认一句」贵得多：少认是没译，多认是**错译**。

43. **判据可以「窄」，但不能自相矛盾：交替项不许含它后面要求的那个词**（V11.64）。
    `measure_translation_templates.py` 的屈折-of 正则写成
    `(?:…|inflection of)\b[^.]{0,60}?\bof\b` —— 交替项自己吃掉了 `of`，
    后面还要求一个 `of`，等于要求两个。于是 `inflection of be able to:` 这类**真模板**
    被算进「自由文本」，而且这个假数字一路进了三份文档。
    **判据：写「A + 连接词 + B」的正则时，交替项里不许包含那个连接词**；
    每当新一层代码要消费旧判据（V11.64 的模板层就消费了它），必须拿新层**反查**旧判据 ——
    这次就是守卫 §4 报出的 8 条「误伤」把它暴露出来的（看着像新代码的 bug，其实是旧判据病了）。
    ⚠️ 顺带一条门槛纪律：**命中太少的规则也是死配置**。V11.64 实测有 8 条规则只命中
    1～79 次，全部删掉，门槛写成「命中 < 20 = 死配置」（0 命中只是最显眼的那种）。

44. **「有中文」要看它答的是哪一格：条目 vs 运行文本**（V11.65）。
    `ecdict.db` 的 `translation` 有 767,532 行中文（99.60%），看着像「语料齐了」；
    但它答的是「**这个词/这个词组本身**什么意思」，不是「这句话怎么讲」。
    证据：ECDICT **47.57% 是多词条目**（366,599 / 770,611），所以「词级 vs 句级」**不是判据**；
    主库 2,525,917 条释义里「整条恰好等于某个 ECDICT 键」只有 **36,663 = 1.451%**，
    而且样例是 `unconstrained` / `complimentary` 这种「单词当同义释义」的巧合。
    **判据：说「库里有」之前，先量「有多少条**目标形态**能整条命中」**，
    不量「这一列有多少行非空」。同一个坑的另一面：`translation LIKE '%。%'` 只有 550 条，
    逐条看**全是噪声**（`[网络] 。`、医学缩写被句号切断）—— 拿它当「有句级译文」的证据会直接错。
    ⚠️ 配套一条：**门槛要落在两批数据的缝里**。词条直查定 7 词，是因为真实命中最多 6 词、
    整句键从 8 词起；不是「7 看着顺眼」。

45. **「送出去再收回来」的机制，先量它收不收得回来**（V11.66）。
    `docs/TRANSLATION_PLAN.md` 把术语表写成「术语先换占位符，翻完还原」——天经地义的一句话。
    实测（`tests/probe_glossary_token.py`，8 条真实释义 × 6 种令牌形态）：
    `⟦GLOS7_1⟧` 4/8、裸词 `GLOS7X1` 5/8、`<<…>>` 4/8、`[[…]]` 5/8、`（罕用）` 5/8、`【罕用】` 5/8
    —— **上限 62.5%**，而且**丢失是静默的**：模型把令牌整段删掉，
    甚至把标签自己改写进句子（`(rare)` → 「（罕见用法）」）。输出看起来完全正常，
    于是「还原」这一步永远等不到要还的东西。**这类机制必须配一个「收不回就报错」的判据**，
    否则它只是把错误藏起来（铁律 2 的同一件事）。
    ⚠️ 替代方案要按**损失的形状**选，不按「谁更精准」选：切段拼接位置精确，
    但残句（`…mast, spar, or`）单独送翻会**选错词义**（`plant` → 「植物」、`abroad` 漏出），
    实测 4/6 译坏；整段去标签再拼位置会偏（2,381 条挪到句末），但句子通。
    **「位置准 + 词义错」比「位置偏 + 句子通」糟。**
    ⚠️ 还有一条结构性的：**滤镜可以部分覆盖，闸门不行**。术语表（滤镜）漏一条只是不换、
    原样交 MT；词条直查（闸门）漏一条就整条没有译文。所以白名单类表（含地名/领域名）
    在滤镜里可以慢慢长，在闸门里必须一次量准。

46. **自动化工具说「成功」不算证据 —— 点击之后必须回读状态**（V11.67）。
    `agent-browser click` 对**不在视口内**的元素返回 `✓ Done`，但事件**根本没触发**。
    第一次点「翻译本词」就是这样假的：按钮文本仍是「翻译本词」、class 没有 `active`，
    看上去像「翻译功能坏了」；真实原因只是元素在页面下方没滚进来（先 `scrollintoview` 再点，
    立刻成功，随即翻出 7 条）。**凡是「操作 → 检查效果」的工具，`✓` 只说明命令发出去了，
    不说明事情发生了**；判据要落在**可回读的状态**上（按钮文本 / class / DOM 节点数 / 数据库行）。
    与铁律 38（自己的测量脚本会造假数字）同源：**工具是证人，不是判据**。
    ⚠️ 配套一条：**真浏览器验过 ≠ 回归守住了**。`off` 判据 6 的行为验证依赖 Chromium，
    跑不进每次回归；回归里只能靠静态守卫，而静态守卫能覆盖的**只有代码形状**。
    两者口径不同，不许把「静态全绿」写成「行为已验」（V11.67 的 README/VERSION_HISTORY
    都明确标了这条边界）。

47. **「重复率」不等于「缓存命中率」：问清楚分母是谁**（V11.68）。
    `TRANSLATION_PLAN.md` §2 写着「32.39% 的请求是重复串」，据此很容易得出「翻译记忆能省三成」。
    那个数是**全库静态去重**（1 − distinct/total），回答的是「**如果全都预翻过**能省多少」；
    而缓存是**按需长出来**的，只有「别人先翻过同一句」才命中。实测差一个数量级：
    跨词复用 **6.85%**、抽 200 个词的一页请求 **13.27%**、**70.5% 的词整页一条都不命中**。
    **做法：给缓存类功能算收益时，必须算「在真实访问分布下，当前已有什么能命中」，
    不能算「全库去重能省多少」** —— 前者依赖存量，后者依赖「假设已全部填满」。
    ⚠️ 配套两条：① 同一份数据被两层争（释义跨词复用里有 **25.08%** 已被模板层吃掉）
    要扣掉，否则重复计算；② 「引擎级重复」也可能是**假象** —— 词源静态重复 52.20%，
    真跨词只有 **0.94%**，重复基本来自同一个词的**多行**（`bank` 13 行）。
    这与铁律 20（覆盖率低先看分母是不是垃圾）、铁律 16（不同坐标系不能直接比）同源。

48. **账本的分子分母必须来自两条独立的路；有兜底记账就要另配逐出口检查**（V11.69）。
    「只翻没命中的」这种设计，只有记下**每层命中多少次**才能核对。第一版账本只做了
    一个 `sum(桶) == 请求数` 的守恒律，看起来够用 —— 但它在两处会**假绿**：
    ① 分母若也由账本自己加，等式恒真，等于没检查；② 只要在 `after_request` 里加一个
    「漏记就记 `unrecorded`」的兜底，**任何出口漏记都会变成 `unrecorded` 而非漏账**，
    总数依旧相等。所以判据必须是三层：**分子（逐出口）／分母（另一条钩子按路径加）／
    `sum(桶) == 分母`**。缺一层就只剩一半。
    ⚠️ 配套两条：① 分母**必须精确匹配路径** —— 原来写 `'/api/translate' in path`，
    于是 `/api/translate/memory`（查账本这个动作本身）也算一次翻译请求，
    **查一次账、账上就 +1**，一个用来对账的数自己去骗自己；② 桶与耗时是**两件事**，
    一条请求可能调了模型却最终走兜底（超时 → 迷你词典），合成一个参数就必然丢一个数。
    与铁律 34（按「那条消息消失」判）、铁律 39（别给守卫埋顺序雷）同源。

49. **启动路径上新加的动作，必须「后台 + 可关 + 失败只降级」三条齐全**（V11.70）。
    冷启动预热把「模型进显存」从请求路径挪到启动路径 —— 这类改动天然诱人，也天然危险：
    它把一次**可失败的 IO** 塞进了「服务能不能起来」这条链上。
    三条缺一条的后果分别是：
    ① **不许同步等** —— 同步等 6.1 s 加载，服务就从 2.10 s 起变成 8.2 s 起，
    把「翻译慢」换成「整站开不了」，这是更糟的交换；必须 daemon 线程，且 `app.run()` 已经在接客。
    ② **不许不可关** —— 预热要占 **4.43 GB** 显存；`off` 必须真的**一次都不碰**，
    而且拼错（`offf`）要**当场报错退出**，不许静默当成 on（那等于偷偷占显存还告诉用户关掉了）。
    ③ **失败只降级** —— Ollama 没开 / 模型没拉 / 超时 / 500 全部只留一个 `failed` 状态，
    服务照常可用；且**预热不许冒充业务请求**（直连 Ollama，不经过 `/api/translate`，
    账本的桶与 `request_stats['translate']` 一个数都不许动）。
    ⚠️ 配套两条：① 新动作要在自己的接口里**可观测**（`/api/ai/status` 的 `warmup`：
    `off/pending/running/ready/failed/unavailable` + `load_ms`），否则「翻译慢」永远只能猜；
    ② 时长必须取**上游自报**的字段，且缺少该字段时**报 None 而不是 0** ——
    空 prompt 时 Ollama 只回 `{"done_reason":"load"}`，`load_ms` 会静默变 0，
    日志照样打出「加载 0 ms / 含往返 6120 ms」这种既真又假的话。
    与铁律 26（「查不到」不许写成 `0`）、铁律 48（可核对优先）同源。

50. **名字要从数据自身里切出来，不能靠码表猜；切的时候必须卡词边界，白名单要排在「像前缀」判断之前**（V11.71）。
    跨语言对应要显示「借自 新拉丁语 biologia」这样的中文行，难点不是关系判定，而是**语言名从哪来**：
    `etymology_templates` 里有 **23,342 个不同的语言代码**（`en`/`la`/`sa`/`ira-pro`…），
    手写码表不可能覆盖；名字其实就写在 `expansion` 原文里（形如 `<语言名> <词形>[(转写, "注释")]`）。
    下面三条都是实测逼出来的，没有一条是设计时想到的：
    ① **不许「按结尾切」** —— 最初想「去掉结尾那个词形，剩下就是语言名」，命中率只有 **36–71%**：
       印地语 / 意第绪语 / 哥特语 / 阿维斯陀语这类带转写括号，结尾根本不是词形。
       改成「定位已知词形的位置，它前面那段就是语言名」→ **98.48%**。
    ② **必须卡词边界** —— 直接 `find(term)` 会被短词咬掉半个语言名：
       `Alemannic German` 的 `a`、`West Frisian` 的 `is` → 切出 `A` / `West Fr`。
       判据是「词形前一字符必须是空格」；缺这一条时错的**全是最常见的短词**（`a`/`an`/`is`/`on`）。
    ③ **白名单要排在「像前缀」检查之前** —— 为了拒掉截断（`Ger`、`Middle Engl`）会写一条
       「若某名字是已知名的前缀则拒绝」，但 `German` 是 `German Low German` 的前缀、
       `Malay` 是 `Malayalam` 的前缀、`Norwegian` 是 `Norwegian Nynorsk` 的前缀 ——
       三个**真语言**被自己的守卫误杀，`tea` 的同源行直接消失。顺序必须是「在册即放行，再查前缀」。
    ⚠️ 配套两条：① 这类功能**只会静默失败**（切错层 → 那些行根本不出现；忘剥 `Borrowed from`
    → 界面出现「借自 Borrowed from New Latin」；码表缺项 → 把 `ira-pro` 原样贴给用户），
    **没有任何旧守卫会因此变红**，所以必须**先把渲染结果量出来**（`measure_origin_line.py` E 节
    打印 40 个真词的成品中文行），再写断言；② 译名表覆盖不到的语言**就显示英文名，不许猜** ——
    前 1000 词里只有 **0.7%**（15 / 2,234）落在这里，都是真正罕见的语言（古亚美尼亚语、古威尔士语…）。
    与铁律 20（覆盖率低先看分母）、铁律 34（按「那条消息消失」判）同源。

51. **「关掉」必须是一个能被表达出来的状态：判据只许一处，而且『未设置』『关闭』『默认』是三条边**（V11.72）。
    V11.60 给 6 个查询源做了三态（`DbPath`），但清单第 ⑥ 项写的是「**六/七个小库**」——
    数量本身就是答案：**修了六个，第七个没修**。剩下的三处各自以不同形式复发了同一个病：
    ① `--user-db` / `--family-db` 在 `web_api` 里**手写 `if raw == 'off'`**（唯一实现之外的判据）；
    ② `word_family.py` 三个 setter 还是 `_XXX_DB = None`，且 `_ZIPF_DB or _default_zipf_db()`
       会把「关闭」**变回默认路径** → `--wordfreq-db off` 只关了主接口，词族排序照常在用，
       `/status` 还亲口报 `zipf_available: true` + `zipf_words: 289023`（**半关 + 谎报**）；
    ③ `vocab_sync.py` 的 `_DB_PATH = None` 连「关闭」都表达不出来 ——
       `set_db_path(None)` 当场 `TypeError: path should be string… not NoneType`。
    四条判据，缺一条就会复发：
    - **判据唯一**：`off` 只许在 `db_switch.resolve()` 与 `is_closed()` 里被认，
      别处一律调函数；守卫用 **AST** 数 `Compare` 节点，**不用正则**（文档字符串里写着这句
      教训，正则会把「教训」算成「缺陷」，于是守卫逼人去删注释 —— 铁律 51 的反面）。
    - **关闭要贯穿到产物**：`path()` 返回 `None` 只说明「配置关了」，
      **下游用 `path=None` 调查询层时它会回落到自己的默认库**（铁律 41：判产物不判容器）。
      所以每个消费点都要自己短路（`_zipf_map` 关闭时直接返回空表、`_make_signals` 报 `db-off`）。
    - **反向约束两条**：`set(None)` 必须**恢复默认**（不是关闭）；
      「命令行没传这个开关」的**历史语义可能是「用默认库」**，不是「关掉」。
      本版真踩过：把 `_FAMILY_DB` 写成 `DbPath(None)` 之后，「未设置」等于「关闭」，
      词族默认被关掉 —— 启动日志从「已启用 7/7」掉到 6/7 才发现。

52. **从文件名 / 目录约定推出来的标签，必须先量「佐证率」再决定上不上界面**（V11.73）。
    程度级阶的数据集把「这一极」编在文件名里：`XXbig-little.rankings` 是 big 那一极、
    `big-littleXX.rankings` 是 little 那一极。看起来 `XX` 前缀 = 前者、后缀 = 后者，
    187 条**全部**都能这么推 —— 于是第一版就想把「极名」当标题显示。
    **实测：只有 139 / 187（74.3%）的极词真在链里**。剩下 25.7% 不是数据错，是
    「这一极的同义词链本来就不含那个词」（`XXcomprehensive-incomprehensive` 的成员是
    `thorough / complete / …`）。而且极词位置也不固定：第 0 档 48 条、末档 45 条、中间 46 条。
    所以：
    - **标签的出处要能写进一句话**。界面上最终显示的是「这条链的两端是什么」
      （`sizeable → colossal`），那是**数据本身给的**，不需要解释文件名；
      而 `rank 升序 = 该极越强` 可以当依据 —— 三套源的定义如此，且实测 **187/187** 的 rank
      都是连续 `0..n-1`（是**数据自身的排序**，不是从文件名猜的）。
    - **推得出来的标签 ≠ 可展示的标签**。分界线是「有没有找到佐证」，不是「推理通不通」。
      跟铁律 8（字段名是标签不是证据）、铁律 41（判产物不判容器）是同一条线上的第三个案例。
    - 配套：`pole` 与 `pole_in_chain` **照存库里**（溯源要用），但**不下发接口** ——
      一旦下发，迟早有人拿它当标注来显示。守卫 §2 把这个计数（139）和「接口不许出现
      `pole`」一起钉住。
      修法是**库模块保持「未设置 = 没配」，由调用方明确写「没传 → `default_xxx_db()`」**。
    - **这条 bug 的破坏方式是「悄悄换个地方写」**：改坏检验时 `path()` 返回字符串 `'off'`，
      `sqlite3.connect('off')` 就**在工作目录真的建了一个 45 KB 的、叫 `off` 的库**
      （里面是完整的 `vocab_users` / `vocab_decks` 表）。它不报错、不降级，
      只是把你的数据写到另一个文件里 —— 所以这类缺陷**只能靠量测发现**，
      而且要量「关掉之后**接口与产物**还说不说它有数据」。
    ⚠️ 顺带两条量测纪律：**判「崩」是 `== 500`，不是 `>= 500`**（503 是带 `reason` 的降级，
    写成 `>=` 会让修好的版本看起来比修前更糟 —— 假红）；**量测脚本自己也会写生产库**
    （三态之后 `None` 是「恢复默认」，拿它当「关闭」去测就打开了默认库，
    V11.68 那条「写路径不许建库」在这里有第二个入口）。
53. **打开任何一个 SQLite 库只许走 `web_service/opendb.py`**（V11.83）。
    不许在业务模块里 `import sqlite3` 直接 `connect()`：交付层的词库可能是密文，
    而「这台机器上是明文还是密文」**不许读配置判断**（配置与文件不符 = 同一个库在两台
    机器上行为不同，最难查的一类故障）。判据只有一个 —— **文件头 16 字节**。
    三条配套：① `except` 要用 `opendb.Error`（**元组**）—— `sqlcipher3.dbapi2.Error`
    不是 `sqlite3.Error` 的子类，只捕一家的后果是「表不存在」这种正常降级被报成崩溃；
    ② 密文连接的 `row_factory` 要用 `sqlcipher3.Row`（`sqlite3.Row` 只认 `sqlite3.Cursor`，
    在 `fetchall()` 抛 `TypeError`，而连接与查询都正常）；③ 只读一律 `mode=ro` URI，
    不用 `PRAGMA query_only`（一条 `=0` 就关了）。守卫 `tests/check_dbkey.py` §4 钉住。
54. **密钥只许从 `dbkey.py` 的三级查找拿，永远不进版本库**（V11.83）。需要读密钥的只有 `opendb._apply_key`，别处一律不碰。
55. **前缀查询只许走 `web_service/prefix_search.py`，不许自己拼 `LIKE 'p%'`**（V11.84）。
56. **词库目录不许写死「exe 旁边」**（V11.85）。MSIX 版程序装在只读的
    `C:\Program Files\WindowsApps`，包里也没有 `data/`；任何「`os.path.dirname(sys.executable)` + `data`」
    的写法在那里都指向不存在的目录。落点只许走 `launcher.data_candidates()` 的三条候选
    （`<exe>\data` → `%LOCALAPPDATA%\EtymologyRAG\data` → `%LOCALAPPDATA%\Programs\EtymologyRAG\data`），
    **且必须验「有主库 `unified_db/vocabulary.db` 才算数」**，不能见目录就接；
    `--data-dir` 与 `ETYMOLOGY_DATA_DIR` 是显式指定，压过候选探测。
    同一条规矩的推论：**主库（4.5 GB）永远不进安装包**（只读 + 每次升级重拷 + 用户换不了库）。
57. **「词库完不完整」只许由 `web_service/datacheck.py` 判**（V11.86）。它是唯一读
    `data/DATA_VERSION.json` 的地方：默认只比 9 个库的字节数（毫秒级），`--deep` 才算 sha256
    （4.56 GB ≈ 96 秒）。**sha256 永远不进 HTTP 路由** —— 一个请求线程占住 96 秒等于把服务挂了，
    所以 `/api/data-status` 只报字节数并显式返回 `hash_verified: false`。
    两条口径别改：① **没有清单不算缺陷**（源码模式 / 自行重建词库本来就没有）；
    ② **只有「实际 < 应有」才叫 truncated**，实际更大只是「装了更新一版库」，不是坏。
    清单里的 `path` 当**数据**处理，绝对路径 / 盘符 / `..` 一律拒绝并判红。
    `LIKE` 默认大小写不敏感，用不上 BINARY 排序的索引 —— 实测整表扫 238 万行，
    中位 1,468 ms / p95 1,965 ms；区间扫描 5.6 / 6.6 ms。**别用 `PRAGMA
    case_sensitive_like=ON`「修」它**：那是连接级的，会把别的模块里 LIKE 的语义一起改掉
    （`oewn.py` 的 `name LIKE 'idx_%'`）。后缀 `LIKE '%x'` 不在此列 —— 没有倒排索引，
    改不了，只能在注释里写清楚。判据与穷举见 `tests/check_prefix_search.py`。

    顺序固定：`ETYMOLOGY_DB_KEY` → 资源根（打包版 `_internal\`）→ 用户目录。
    **用户目录那条必须排最后** —— 它可写，若优先，能写用户目录的人就能把程序指到自己的库上。
    只接受 64 位十六进制（raw key）：口令模式要 PBKDF2 25.6 万次迭代 = **每次连接 +240 ms**，
    而本工程是「每请求一个连接」，这种毛病上线后查不出来。
    对外**只报来源不报值**（`{present, source}`）；`.gitignore` 挡 `dbkey.hex` / `build/private/`
    —— 这两个条目和密钥本身同等重要。

---

## 6. 维护规则（这份文档怎么保持不过时）

- **改架构必须改本文档**：新增/删除模块、新增/删除蓝图、新增数据流、换数据库。
- 纯功能迭代（改 UI、加函数）不需要动它。
- 版本号同步时顺手核对第 1 节的规模数字 —— **只许跑 `tests/measure_code_size.py`，
  不许「上次的数 + 增量」也不许目测**（V11.38 开工时就这么把 44,414 算成了 44,396）。
  **要核对「上一版是多少」，先 `git worktree add <临时目录> <那个 commit>` 再在里面跑脚本。**
- **发现文档与代码不符，以代码为准并立刻改文档**——过时的架构文档比没有更糟，
  因为 AI 会信它。
