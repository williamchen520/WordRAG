# WordRAG 全量代码审查报告（2026-11-30）

- 审核对象：`D:\WordRAG`，分支 `feature/morphology-databases`，HEAD `14c8edf`
- 审核范围：`web_service/`（55 文件 ~19k 行）、`frontend/vue_latest/`（41 文件 ~24k 行）、`data_processing/` + `morpheme_processing/`（40 文件 ~15k 行）、`build/` + `tools/` + `sdd_experiment/` + `config/`（~71k 行）、`tests/`（287 文件 ~82k 行）
- 审核方式：5 路并行只读深读 + 关键发现逐条人工复核；**未修改任何项目代码**（本文件为新增报告）
- 对照基线：`CODE-REVIEW-2026-11-26.md`（基于 `017bfa5`）
- **配套工单**：`WORK-ORDER-2026-11-30.md`（34 张卡，分三阶段；每张卡的疑问与取舍写在备注栏，待拍板项汇总在工单 §4）
- 审查性质：**静态读码**。每张卡动手前先用夹具 / `test_client` / Node 无头复现现象，复现不出先回工单备注登记

---

## 0. 结论先行

**历史问题核销情况极好**：2026-11-26 报告的 4 个 P0、全部 P1 与绝大多数 P2 已确认在当前 HEAD 落地（逐条抽查了 `_int_arg` 夹取、`persist_key` 来源判断、`app.logger`、连接 `try/finally`、OEWN `src_tgt[:2]` 解码、kaikki 正则冒号可选、`query_full_network` 内层判停、翻译 `wordToken`、`request_stats` 加锁、vocab_sync 形状校验、`db-off` reason、SDD 三处漏洞等，均有代码证据）。

**本轮未发现 P0（数据损坏/服务不可用级）新缺陷**。SQL 参数化贯彻彻底（全仓未发现一处字符串拼值进 SQL）；主库只读 + 启动校验 + 每请求一连接的模式健全。

但仍有 **10 个 P1**（前端 5、后端 2、数据 3、SDD/门禁 2），集中在三类主题：
1. **「收口到一处」的规矩缺少守卫兜底**——换词票据机制在按钮触发的加载器上成批漏掉；`chk_delegated` 的空心 PASS；
2. **一致性欠账**——`KeyMissing` 新异常类型没同步进 8 个旧模块的降级分支；`full_network` 修了参数上界，`/api/layout` 没跟上；三份 requirements 互相矛盾；
3. **静默吞错回潮**——`if line_num <= 5: print` 无计数的模式出现在 5 个建库导入函数里，与项目自己建立的「坏行必须报数」标准矛盾。

---

## 1. P1（10 项，全部经人工复核确认）

### 前端（frontend/vue_latest）

**F1. 图谱节点信息框必然 TypeError（reactive 被当 ref 读）**
`js/graph-module.js:331` 读 `ctx.nodeInfoData.value.word`，而 `app.js:246` 的 `nodeInfoData` 是 `reactive({...})`（无 `.value`）。信息框打开时双击任意节点 → `TypeError: Cannot read properties of undefined (reading 'word')`，信息框不刷新。V11.121 拆分时 ref 改 reactive 漏改调用点。

**F2. AI 聊天用户输入未转义直接 v-html（HTML 注入）**
`js/ai-module.js:79-82` 用户消息原文入列，`index.html` 对 `aiMessages` 用 `v-html` 渲染。输入 `<img src=x onerror=...>` 即执行。AI 回答走 `formatAIAnswer`（先转义）是安全的，唯独 user/error 消息漏了。与 `utils.js` 的悬停转义铁律自相矛盾。

**F3. 构词法分析无换词票据**
`js/morphology-module.js:23-45` 全函数无 ticket、无 word 比对。查 A → 搜 B → A 的分析文本挂到 B 的面板下。

**F4. 词族查询无换词票据，错误会扩散到数据层**
`js/family-module.js:146-210` 同病，且无 `xxxMatchesWord` 门卫。A 的词族迟到落到 B 页面后，用户点「加入词表」会把 A 的词族批量写进词表。

**F5. 三个按钮触发的加载器：reset 不作废在途票据**
`confusables-module.js:114-119`、`path-module.js:80-85`、`etymology-story-module.js:89-96`：换词链只调 `reset*` 清状态，`_seq` 未 `.next()`，迟到的响应仍持有效票合法落盘。票据机制在「换词自动加载」模块上工作良好，在「按钮触发」模块上成批失效——系统性缺口，目前没有守卫钉「所有 load* 必须领票 / reset 必须作废」。

### 后端（web_service）

**B1. `CORS(app)` 全开放，「仅限本机」防护对浏览器内网页失效**
`flask_app.py:42` 无 origins 白名单。`_is_loopback_addr` 挡的是其它机器，挡不住用户浏览器里的任意网页（其跨域 fetch 的 remote_addr 同样是 127.0.0.1，preflight 照常放行）。后果：恶意页面可 ① `POST /api/ai/config` 改 base_url 劫持 AI 提问与 key 使用权；② 读全部反馈；③ 反复 `os.startfile`；④ 替用户记同意。前端与 API 同源同端口，`CORS(app)` 本可去掉，或校验 `Origin`/`Sec-Fetch-Site`。这是安全模型的裂缝，不是单个端点的 bug。

**B2. 九个小库对 `dbkey.KeyMissing` 无兜底，`available:false` 降级契约被 500 打破**
`dbkey.KeyMissing` 直接继承 `Exception`，不是 `opendb.Error`（sqlite3/sqlcipher3 元组）的子类；而 `collocation.py` / `ecdict.py` / `us_pron.py` / `oewn.py` / `polarity.py` / `zipf.py` / `confusables.py` / `tm_store.py` 的连接与查询分支全部只捕 `opendb.Error`。加密库密钥运行期缺失/损坏时，8 个功能端点 + `/api/translate` 全部从设计的「available:false + reason」降级态变成 500。`db_guard` 只在启动时保护主库路径。

### 数据管道（data_processing / morpheme_processing）

**D1. `backfill_sense_tags.py` mismatch 早失败 → 空表提交（条件触发即毁表）**
`apply_rows`（:285-308）先 `DELETE FROM word_sense_tags` 再消费生成器，回滚判据 `if stats and stats.get('mismatch')`（:300）。而 `build_rows` 里 mismatch 满 10 条就 `break`，若此前无任何带标签行则从未 yield（:275 `if out: yield`）——`stats` 保持 `None`，判据短路，**事务照常 COMMIT 空表**。干跑能暴露，但没有任何机制阻止直接 `--apply`。

**D2. kaikki 行的 `morphemes`/`cognates` 两列字段错位（约 230 万行）**
`build_unified_db.py:187-193`：kaikki 行 `morphemes` 列装的是屈折 forms、`cognates` 列装的是 derived 词；wordnet/etymology_db 分支语义不同。任何按列名读的消费者对 kaikki 源拿到错数据。旧报告 I5 定为 P3（AI 侧有 type 过滤），本轮复查升为 P1：影响面是 230 万行的列语义，修列需整库重建，且 API 语义是错的，新消费者必踩。

**D3. `morpheme_extractor.py` 硬编码伪造 language_hint（'Latin'/'Greek'）**
`morpheme_extractor.py:517,567`：所有 prefix/suffix 一律写 `'Latin'`、复合词成分一律写 `'Greek'`。日耳曼词缀 `un-`/`over-` 被标成拉丁来源、本土复合词被标成希腊来源，`morpheme_id` 四元组成批污染语义网络的语言维度——「把猜测写成事实」的形态（项目铁律 2 明令禁止）。一行修复：删两个三元表达式，让 `_infer_language` 兜底。

### SDD 与门禁

**S1. SDD 生成的「验收测试」仍然空转（历史问题，未修复）**
`sdd_experiment/sdd/agent.py:104-117` 生成的测试只 `assert payload is not None` + `assert isinstance(400, int)`，从不调用接口、从不校验 expect——实现完全没写也全绿。ACC-002 只按函数名查存在性，恰好放行。整条「契约→验收→测试」闭环的最后一段仍是形式化的。其余 SDD 历史 bug（diff 漏判 pattern 等、guard by_path、kind 自报）**均已修复且回归在案**（`test_review_fixes.py`），唯独这条没修。

**S2. `chk_delegated()` 空心 PASS（历史问题，未修复）**
`tests/check_architecture.py:337-346`：ARCH-007/008/014 三条 block 级规则只确认被委托脚本**文件存在**，不执行。单跑架构守卫时这三条 PASS 是空心的（ARCH-007 恰恰是实测过静默失效的事故守卫）。缓解：`run_all_guards.py` 全量巡检会真跑。修复方向：真执行被委托脚本读 rc，或输出加 `[仅验存在]` 标记并降为 warn。

---

## 2. P2（精选 24 项）

### 后端
| # | 位置 | 一句话 |
|---|---|---|
| B-01 | `routes/graph.py:148-157` | `/api/layout` 缺输入校验：缺 `id` 键 → 500；节点数无上限，5 万节点 + 800 迭代 `spring_layout` 可占住一个线程数分钟（`full_network` 修了，这里没跟上） |
| B-02 | `ai/providers.py:65-71` | `_lock()` 懒创建锁自身有竞态：并发首探时两把锁，互斥形同虚设（教科书式竞态） |
| B-03 | `vocab_sync.py:235-243` | 并发注册同名 → UNIQUE 冲突冒到 500，应捕 IntegrityError 转 409 |
| B-04 | `vocab_sync.py:227-232` | `{"pass": 1234}` → `len(int)` TypeError 500（同文件 `_int_field` 已做到坏值 400，此处不一致） |
| B-05 | `query_graph.py:560-604` | `query_shortest_path` 邻居按 `max_neighbors` 静默截断后返回 `unreachable`——不是「确认不可达」而是「截断视野内不可达」，无第四态上报 |
| B-06 | `routes/app.py:234-236` | feedback `rating='abc'` → 500 且写 crash.log（一次误填污染崩溃日志） |
| B-07 | `routes/translate.py:368` | 翻译记忆 `source='ai_qwen'` 硬编码，降级到 online 时审计字段失真，追责链断 |
| B-08 | `query_graph.py:240-247` 等 | 主库 JSON 列 `json.loads` 无容错（`ai_helper` 同列有 catch），一行坏数据让整个词条 500 |

### 前端
| # | 位置 | 一句话 |
|---|---|---|
| F-01 | `graph-module.js:1856-1933` | 全图模式无作废令牌：换词后旧词全图仍会整屏覆盖画布（径向模式有 `radialReqToken`，同文件两种做法并存） |
| F-02 | `graph-module.js:772,828` | 节点展开复用全局 `loading`，双击时左侧详情整块被 spinner 顶掉 |
| F-03 | `app.js:1488` + `vocab-module-v2.js:75-85` | 深度 watch 整个单词本 + 每次变更全量序列化写 localStorage，词表大时 O(全部数据)/次 |
| F-04 | `vocab-module-v2.js:168-202` | `getDeckList()` 未 computed 化（getVocabStats/getDailyPlan/getStudyReport 都改了，唯独它漏网），单次渲染调 3-4 次 O(decks×words) |
| F-05 | `app.js:68-76` + `index.html:206` | `tabs` 是非响应式普通数组，图标 404 时 `tab.iconImg=''` 不触发重渲染，裂图常驻 |
| F-06 | `vocab-sync.js:116-151` | 在途上传期间触发的防抖同步被静默吞掉，改动滞留至下次任意编辑 |

### 数据管道
| # | 位置 | 一句话 |
|---|---|---|
| D-01 | `build_unified_db.py:665-666` | `import_categories` `except Exception: continue` **完全静默零计数**；全表 fetchall 建 478 万键 dict（~1GB+）；撞键覆盖只留最后一行 |
| D-02 | `build_unified_db.py:209-212` 等 5 处 | 坏行只打印前 5 行且无计数——系统性格式漂移时「看起来正常」少几十万词 |
| D-03 | `morpheme_semantic_router.py:477-493` | 第 2 层关键词子串匹配：`'on'`/`'upon'` 是 `into` 的关键词、`"in"` 裸串 find 会命中 `thing` 内部，score≥2 即判 medium——污染面比 ambiguous 兜底大 |
| D-04 | `morpheme_extractor.py:240-241,523-536` | `{{af|en|happy|-ness}}` 的真后缀 `-ness` 被记成 root，type/position 双错 |
| D-05 | `build_unified_index_v2.py:429-431` | `'-' in form` 判据仍吸收 `well-known`/`twenty-one` 等普通连字符词进 morphophonology 图（占位符类已修，连字符词类没修） |
| D-06 | `build_unified_index.py(v1):68,117` | **v1 legacy 里两个历史 P0 原样健在**，与 v2 同名类无废弃标记，误跑即产出带已知 bug 的索引；`build_vocabulary_db.py`（v1）另有悬空 word_id + 三处全静默异常 |
| D-07 | `run_wiktextract.py:63` | 源文件非原子直写，数小时任务中断留下无标记的半截 kaikki 源，下游 line_num 锚点随之漂移且无校验可发现 |
| D-08 | `extract_wiktionary_english.py:605-628` | iterparse 只 clear page 不 clear root，多 GB dump 内存线性泄漏（legacy） |
| D-09 | `integrate_etymology_db.py:97` | 依赖生产者从不写的 `has_etymology` 键，复跑输出恒为 0 且「成功」（legacy） |
| D-10 | `convert_oewn_to_wordnet_jsonl.py:127-138` | docstring 承诺的 `ptr_bad_source` 统计从未实现，源半段解析失败静默退化为「挂整个 synset」 |

### 测试 / SDD / 配置
| # | 位置 | 一句话 |
|---|---|---|
| T-01 | `check_architecture.py:482` | `--selftest` 失败时 rc=2，被 `run_all_guards` 解释为 SKIP——「守卫被证明是摆设」这种最重的 FAIL 会被归成干净跳过 |
| T-02 | `check_js_guard_boot.py:41,97` | 无 node 时 FileNotFoundError 未捕获必崩（有 `_needs.py` 判据体系却没接）；`timeout=300` 的 TimeoutExpired 同样未捕获 |
| T-03 | `check_graph_filter.py:88-137` | §2~§7 约 20 条断言全是带精确缩进的 substring 匹配——格式化即假红，钉文本形状不钉行为（§1 是真验证） |
| T-04 | `check_architecture.py:444-474` | ARCH-013 自证直接篡改真实 `diagram_meta.json`，还原无 finally（SIGTERM 留毒）；meta 文件不存在时「红的原因错了也算过」 |
| T-05 | `_falsify_shortest_path.py` | 自写还原缺 atexit/SIGTERM 兜底，改的是 `query_graph.py` 核心模块，被杀进程后留毒后果不小（R1 卫生判据放过了三级保护缺一级） |
| T-06 | `sdd/diff.py` | 组件 schema 的 `default` 变更零 diff（normalize 白名单丢弃 + schema 级无兜底）；method/path 变更只落 INFO，`fail_on_breaking` 拦不住 |
| T-07 | `sdd/delta.py:21-33` | 用例名消毒可碰撞（`case-1` 与 `case.1` 同名），ACC-002 被同名测试「顶绿」 |
| C-01 | `config/requirements*.txt` + `start_web.sh` | 三份 requirements 互相矛盾（config/ 两份无 numpy、无 pin），按它装环境 `/api/layout` 必 500；启动脚本还是旧入口，无废弃标注 |
| C-02 | `tools/_build_v1126_evidence.py:15` | 引用不存在的 `venv_rag`，脚本必然崩（build_app.py 等三处用法注释同病） |

---

## 3. P3（31 项，摘要）

- 后端：`vocab_sync._TOKENS` 无过期清扫、`with _conn()` 不关连接、lemmatize 词典重复键、`query_same_slot_words` 后缀 LIKE 未转义 `%`/`_`、`word_family.build_index` 异常路径连接泄漏、`setup_logging` 可叠加 handler、feedback GET 全文件载入无上限、`dbkey._CACHE`/`confusables._INDEX`/`word_family._READY` 无锁（良性竞态）、`queue.pop(0)` O(n)、`relation_types` 参数不滤空段静默返回空图、`'localhost'` 死分支
- 前端：setup return 里现造 ref、ctx 假共享（`cy`/`currentCenterWord` 等按值复制）、`clozeCache`/`aiMessages` 无界、全局 `14px !important` 制度化 + 全站无 rem、弹窗无焦点圈禁/Esc、模板内 `prompt()`/`alert()` 与 toast 风格分裂、`<template v-for>` 未挂 key、`radial-demo.html` 开发遗留、favicon 372KB
- 数据：归一化空词过滤位移 src_tgt 词序号（频率极低）、三个脚本坏 JSON 静默跳过无计数、`build_morpheme_index` 巨型槽 O(n²) + 正排/倒排不一致、`build_wordfreq` 空行抛 ValueError、`backfill_wordnet_relations` 直写主库无原子落盘、wordnet 分支 etymology dict 无 text 键时 json.dumps 进文本列、`int.bit_count` 注释写 3.8 实为 3.10
- SDD：dict 形式 `additionalProperties` 被丢弃、多 content type 只取第一个、CommandAgent path 穿越单点依赖 guard、`shell=True` 拼接、`run_ai_experiment` 成功判据只覆盖 B/C/E、`cmd_context` 退出码不区分 warn/blocking
- 环境：`env.bat` 硬编码盘符 + 用户数据指进仓库目录（依赖 .gitignore 兜底）

---

## 4. 做得好的部分（应保持）

1. **SQL 纪律**：55 个文件未发现一处字符串拼值进 SQL。
2. **测试体系四层递归自净**：守卫 → 退出码契约（check_skip_contract）→ 假绿靶子（98 个，前向+反向）→ 靶子卫生（check_falsify_hygiene）。`check_translate_ledger`（真起 test_client + 守恒对账 + AST 按路由装饰器找视图）、`check_concurrency`（普查+压测+§1b 抓逃逸）、夹具从 schema 契约拼装并记 sha256——抽查结论：约 2/3 是真验证，实际保护力明显高于同等规模常规 pytest 套件。
3. **前端工程纪律**：HTTP 真收口到 api.js（全仓仅 13 处 fetch）、悬停 HTML 统一转义、`v-press` 指令收口 49 处键盘可达性、存储读取有形态守卫。
4. **打包脚本的硬断言**：build_app 的 PATH 消毒+产物体检、make_msix 回读 sha256、spec/iss 反向熔断禁用户库与密钥；secrets 全目录 grep 无泄漏。
5. **数据管道的报数范例**：`build_oewn` 逐条打印样例、`build_polarity` 坏行分类计数、`build_ecdict` 撞键挡板——（讽刺的是它们正是 D-02 应该学的对象）。
6. **注释可追溯性**：几乎每条判据都留有「V11.xxx 实测踩过」的证据链。

---

## 5. 建议修复顺序

> 详细的逐卡改法、验收判据与取舍备注见 `WORK-ORDER-2026-11-30.md`。下面只保留批次骨架。

**第 1 批（P1，13 张卡：WO-01 ~ WO-13）**
1. 前端小修先关「换词竞态」一条线：WO-01（F1 graph TypeError，2 行）→ WO-04（F4 词族领票，错数据会进词表）→ WO-03（F3 构词法领票）→ WO-05（F5 三个 reset 领新票）→ WO-06（守卫钉「load* 必须领票 / reset 必须作废」，根因卡）→ WO-02（F2 user/error 消息不再裸进 v-html）
2. 后端两张：WO-07（B1 去 `CORS(app)` 或校验 Origin/Sec-Fetch-Site，**待 Q1 拍板跨源消费者**）、WO-08a/08b（B2 八个小库补 `KeyMissing` 兜底，拆两张以守住「单卡 ≤ 5 文件」）
3. 数据三张：WO-09（D1 空表提交三层保险）、WO-11（D3 删伪造 language_hint，一行但**牵动词素索引重建**）、WO-10（D2 列错位，**待确认是否刻意** + 并入重建窗口）
4. 门禁两张（旧报告遗留未修）：WO-12（S1 SDD 验收测试空转，**待拍板修还是标实验**）、WO-13（S2 chk_delegated 真执行）

**第 2 批（P2，WO-14 ~ WO-30，成批同类修）**
5. 坏输入 400 化：WO-14（layout 校验+节点上限、注册 409、pass 非字符串、feedback rating）
6. 静默吞错成批：WO-22（9 处统一「计数 + 首 N 条样例」）；WO-23 legacy 隔离（**待拍板归档/注记**）；WO-24 三处机械修复（源文件原子写等）
7. 前端收尾：WO-19（F-01 全图 token + expandNode loading）、WO-20（getDeckList/tabs/getQuizStats）、WO-21（云同步在途吞改动）
8. 测试自洽：WO-26（T-01 rc 2→1、T-02 接 `_needs`、T-04/T-05 换 `_falsify_io`）；WO-27（T-03 形式守卫，**待拍板值不值**）
9. 配置清理：WO-29（C-01 config/ 副本、C-02 `venv_rag`）；WO-15/16/17/18 后端零散 P2；WO-25 数据语义判据（与 WO-11 同重建窗口）；WO-28 SDD diff（条件卡）

**第 3 批（P3，WO-31 ~ WO-35）**：按机会成本随手清。

---

## 6. 审查覆盖度声明

- 后端 55 文件中 42 个通读或重点通读；`launcher.py` 等 12 个小文件仅定位/跳读；`etymology_origin.py` 读前 200 行
- 前端 index.html/app.js/utils/api/graph-module 及 20+ 业务模块全文；anki/consent/constants 部分
- 数据管道 40 文件全部读到 70% 以上
- build/ 6 万行按入口脚本+打包配置精读，其余抽查；tools/sdd_experiment 全读
- tests/ 抽 16 个代表文件（覆盖守卫/靶子/夹具/运行器四类）
- 本轮为**静态审查**：未启动服务、未复跑守卫、未执行任何写操作（与 2026-11-26 报告的动态实测互补）

---

## 7. 整改状态（2026-11-30 复核后）

已在工作区落地并验证：

- **F1** `graph-module.js` 的 `nodeInfoData.value` → `nodeInfoData`，并 grep 过其余 `ctx.*.value` 与 `reactive` 声明无第二处。
- **F2** AI 消息模板只让 assistant 走 `v-html`；user/error 改文本插值。
- **F3/F4/F5** 构词法、词族、易混词、路径、词源故事五处补票/作废票；构词法与词族补 `xxxMatchesWord` 门卫。
- **B1** 去掉 `CORS(app)`；写操作按 `Origin` / `Sec-Fetch-Site` 校验同源，loopback 别名同端口放行。
- **B2** `opendb.Error` 元组并入 `dbkey.KeyMissing`，八个小库的既有 `except opendb.Error` 直接接住。
- **D1** `backfill_sense_tags` 在 `stats is None` 时回滚并 `SystemExit(3)`；mismatch 仍 `SystemExit(2)`。
- **D2（写入侧）** kaikki 的 forms/derived 改存进 `etymology_detail`，`morphemes`/`cognates` 不再写错列；**旧库 230 万行仍需重建后才生效**。
- **D3** 删除 `language_hint` 的硬编码 `'Latin'`/`'Greek'`。
- **S2** `chk_delegated` 改为真执行三个被委托守卫并读 rc（rc=2 视为缺数据、不算失败）。
- 新增守卫：`tests/check_frontend_load_ticket.py`（27 项）、`tests/check_same_origin.py`（4 项）、`check_data_scripts` 增 4 项回滚判据。
- 全量 `run_all_guards.py`（带 Node）：**PASS 81 / SKIP 4 / FAIL 0**。

仍未完成：

- **S1** SDD 验收测试生成器：delta 用例没有 `path`/`method` 字段，生成器无法凭空生成真实 HTTP 调用；需要先扩契约字段，不能只改模板。
- **D2 旧库重建**：主库 4.5 GB，需单独窗口重跑 `build_unified_db.py` 并复核 230 万行。
- 工单 P2/P3（WO-14~35）尚未开始；版本号未 bump，避免在工单未完成时制造发布号。

### 阶段二 P2 进度（2026-11-30 续）

已完成：

- **WO-12（Q5=B）**：`sdd_experiment/` 标为实验，README + `verify` 输出加“不覆盖 web_service”横幅；ACC-002 改名为“测试函数存在性检查”并降为 warn。
- **WO-14（部分）**：`/api/layout` 缺 `id`/超 1000 节点/非法 `layout_type` → 400；`random.Random()` 局部化；注册 `name`/`pass` 非字符串 → 400，并发 UNIQUE → 409；feedback `rating` 坏值 → 400；`relation_types` strip + 滤空段。
- **WO-15**：`providers._PROBE_LOCK` 改模块级 `threading.Lock()`，删懒创建。
- **WO-16（Q8=布尔）**：`query_shortest_path` 新增 `neighbors_truncated`；前端在截断时改文案“当前展开范围内未找到”。
- **WO-18**：`query_graph` JSON 列统一 `_json_field` 容错 + warning；`ai_helper` 后缀 LIKE 转义 `%`/`_`/`\` 并加 `ESCAPE`。
- **WO-19（部分）**：全图模式加 `fullNetworkToken`，换词/退出/超时作废在途响应；`expandNode` 的独立 loading 尚未拆。
- **WO-20（部分）**：`getDeckList` 改 computed（挂 `todayRef`）；`tabs`/`getQuizStats` 尚未改。

已验证：`check_concurrency` 34/0、`check_ai_modes` 108/0、`check_shortest_path` 19/0、`check_word_payload` 549/0、`check_prefix_search` 39/0（1 SKIP）、`check_vocab_sync` 16/0、`check_architecture` 0 违规。

### P2 第二批（2026-11-30 续二）

- **WO-23**：4 个 v1 建库脚本移入 `archive/data_processing_v1/`，附归档 README；确认无守卫/代码按文件名引用。
- **WO-22（剩余主体）**：`build_vocabulary_db_multi.py` 4 处、`build_vocabulary_network_index.py` 2 处补计数 + 首 5 条样例 + 收尾总数；`check_data_scripts.py` 增 §7，对 5 个已收口导入器禁止裸 `except→continue/pass`。
- **WO-24**：`run_wiktextract.py` 改 `.tmp + os.replace` 原子写（失败清理临时文件）；`convert_oewn_to_wordnet_jsonl.py` 补齐 `ptr_bad_source` / `ptr_bad_target` 统计。
- **WO-26（部分）**：`check_architecture --selftest` 失败 rc 2→1；`check_js_guard_boot` 捕获 `TimeoutExpired`（node 缺失仍 SKIP）。

验证：`check_data_scripts` 24/0、`check_architecture` 0 违规、`check_architecture --selftest` 11 样本 0 未变红、`check_js_guard_boot` 11/0、`check_rebuild_contract` 通过、`check_version_sync` 43/0、`check_secrets` 4/0、`check_paths` 40/0。

### WO-25 语义判据：先测量（只测量、未改数据）

新增 `tests/measure_morpheme_semantics.py`，对主库抽样 2 万条 `words`：

- **关键词**：裸子串命中 **114,787**，词边界命中 **37,342**，假阳性 **77,445**（`to` 47,990 / `on` 23,930 为主）。
- **morphophonology**：181,714 条中，中间连字符 **42,627**；其中语言代码形 **30,226**、两段普通词 **5,332**、释义/标记串 **4,737**、其它 **2,332**。高频 target 是 `ine-pro` / `gem-pro` / `gmw-pro` 这类语言代码。
- **`{{af}}`**：36,500 条中，有前/后连字符可判位置的 34,358；**裸词形 2,142（5.9%）** 无法靠连字符判前后缀。

结论：三处都会改变 `morpheme_id`，必须和 WO-11 一起重建；WO-25 仍未改生产代码，等 Q4 口径决定「普通连字符词是否进图」。

### WO-25 实施（Q4 = B，代码已改、数据待重建）

- `morpheme_semantic_router`：关键词与词素定位改为**词边界**（`un-` 这类词缀允许连字符侧无边）。
- `morpheme_extractor`：新增 `_parse_af_template()`，`{{af}}` 按连字符位置判前后缀；裸词形（约 5.9%）不猜位置。
- `morph_text.is_morphophonology_form()`：语言代码、释义串、普通连字符词不再进图；词缀模板里的 `-ness` / `im-` / `*pel-` 保留。
- 新增 `tests/check_morpheme_semantics.py`（17 项）与 `_falsify_morpheme_semantics.py`（3 变异 3/3 HIT）。
- ⚠️ **主库与索引尚未重建**，现有数据仍是旧口径；重建时与 WO-11 一起跑。

### WO-11 抽样 + WO-25 重建（2026-12-01）

- **WO-11**：30,000 条 kaikki 抽样，旧硬编码 Latin/Greek 与 `_infer_language` **33.2%** 不一致；
  `un-` 推断 Germanic、`football` 成分为空。新增 `tests/measure_language_hint.py`；
  `check_morpheme_semantics` 补 §4，反向靶子 D 命中。
- **WO-25**：Q4=B 已实现。索引重建后关系 **4,630,680**（旧 4,671,564），
  morphophonology **140,830**（旧 181,714）；`ine-pro` target **0**。
  主库重建 **2,300,362 words / 4,630,680 relations / 4,785,884 categories /
  1,071,820 word_sense_tags / 4,571,910,144 B**；旧库备份 `vocabulary.db.pre_wo25_swap.bak`。
- 重建时修掉 `build_unified_db.py` 的 `etymology_text` 未定义（旧代码会吞掉全部 kaikki 行）。
- 新库跑过 `backfill_sense_tags.py` 与 `backfill_antonym_taxonomy.py`，`check_antonym_taxonomy`
  由红转绿。
- **P3**：WO-31 的 `_TOKENS` 清扫/锁、`with _conn()` 显式 close、`queue.pop(0)`→deque、
  `setup_logging` 幂等、feedback GET 上限；WO-32 `aiMessages`/`clozeCache` 封顶 +
  Esc 关闭 AI 设置；WO-34 `build_morpheme_index` 大槽 set、`build_wordfreq` 空行保护。
  WO-33 只做 Esc，焦点圈禁与 px→rem 留债；WO-35 SDD 部分按 Q5 作废，只留文档。





