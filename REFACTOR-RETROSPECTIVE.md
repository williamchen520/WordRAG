# etymology-rag / web_api.py 拆分重构复盘报告

- 日期：2026-11-25
- 范围：`feature/morphology-databases` 分支上的 P0→P4 全链路（架构事实底座、状态收口、SQL 下沉、路由拆蓝图、启动器拆出），外加两笔历史债的结清
- 复盘口径：**只写实测读数与已发生的坑，不写「应该没问题」**。凡本机跑不了的验证，明确标注「未跑 / 静态复算」，不冒充通过
- 本报告按用户指定落在 `D:\WordRAG` 根目录（与 `REBUILD-DOWNLOAD.md`、`SOURCES-FINGERPRINTS.md` 并列），**不进 C 盘仓库、不新增提交**

---

## 一、起点：为什么必须拆，以及拆之前先补了什么

`web_api.py` 最初实测 3302 行（P2 动手时为 3359 行），一个文件同时装了三件不同的事：
Flask 路由 handler、SQL 编排、启动期状态装配。真正的障碍不是行数，而是 **6 个模块级可变全局**
（`AI_HELPER` / `AI_CONFIG` / `AI_CONFIG_PATH` / `DB_PATH` / `USER_DB_PATH` / `FAMILY_DB_PATH`），
实测 80 处引用（65 读 / 15 写）。不先收口这 6 个值，任何「搬函数」都会变成跨模块反向依赖。

拆之前先建了三件事实底座（P0），因为**没有判据的重构等于盲改**：

| 底座 | 产物 | 真值来源 |
|---|---|---|
| 路由契约 | `tests/check_route_table.py` + `route_contract.json`，冻结 **41 条**路径+方法 | Flask `url_map`（运行期真值），与 codegraph 的 AST 抽取**两份独立实现互校** |
| 函数指纹 | `tools/ast_fingerprint.py` + `architecture/ast_baseline.json`，**62 个**顶层函数 | AST dump，不含行号；支持按名跨模块找、`文件::函数` 限定锚点 |
| 依赖图 | `tools/build_codegraph.py` + `architecture/codegraph.json` | 41 模块 / 104 边 / 41 路由声明 / 39 唯一路径 |

还有一个绕不开的现实：**本机没有 4.2 GB 的 `data/` 主库，起不了服务**。所以补了一套夹具库：
`tests/make_fixture_db.py`（从 schema 契约建 10 库 / 108 行种子）+ `tests/run_fixture_smoke.py`
（Flask `test_client` 打 28 条非 AI 接口 / 49 项非空 require，每条跑两遍验稳定性，与基线逐字节比）。
这套东西把 P1 从「只能靠眼睛」变成「有读数」，但它证的是**结构与取值路径**，不证数字对不对。

---

## 二、四个阶段与实测行数

| 阶段 | 提交 | 动作 | `web_api.py` 行数 | 性质 |
|---|---|---|---:|---|
| P0 | `c72f4c1` | 契约 + 指纹 + codegraph + 方案 | — | 事实底座 |
| 夹具 | `4e0f71c` | 夹具库 + 接口行为基线 | — | 补运行时空缺 |
| P1 | `6897587` | 6 个全局收口到 `app_state.py` | — | **必须改函数体** |
| P2 | `88a1556` | 11 函数 + 1 常量下沉 `query_graph.py`（890 行） | 3359 → **2516** | 纯搬运 |
| 指纹修正 | `0cb7b77` | 拆成 `sha256` / `body_sha256` 两把哈希 | — | 工具修正 |
| P3a | `37c98b9` | 共享件下沉（app / get_db / 预热 / AI 状态） | 2516 → **2277** | 纯搬运 |
| P3b | `ee40b40` | 32 个 handler 拆进 5 个蓝图（新增 1533 行） | 2277 → **970** | 纯搬运 |
| 文档复算 | `01c06d4` | 行数按 `splitlines()` 复算修正 | — | 口径修正 |
| P4 | `149e712` | `main()` 414 行搬进 `server_main.py`（495 行） | 970 → **584** | 纯搬运 |
| 结清两债 | `4c93ff2` | 复活 `_falsify_v1170`、修 `check_warmup` 缺依赖崩溃 | — | 守卫修复 |

**净结果：3302/3359 → 584 行**，职责拆成 `web_service/` 下的 `app_state.py`、`query_graph.py`、
`routes/`（6 文件）、`server_main.py`、`warmup.py`、`ai_status.py` 等宿主。
P2/P3/P4 全部是**函数体逐字未改**的搬运，62 个函数中仅 P1 的 13 个与 P4 的两个转发函数（
`__getattr__` / `__dir__`）是真改逻辑，且这两个用 `accepted_changes` 留了 `body_sha256_before`，
没有被 `--freeze` 静默洗白。

---

## 三、计划被实测推翻的地方（这部分最值钱）

1. **「装饰器不是函数体的一部分」是错的**。`ast.dump` 包含 `decorator_list`，
   `@app.route` → `@bp.route` 会让 32 个指纹全变。若照原计划走，只能永久挂 `--allow-changed`，
   等于把「纯搬运」这个唯一证据自己删掉。修法：指纹拆两把，判据落在清空装饰器后的 `body_sha256`，
   装饰器变化降级为 `info`（那本来归路由契约管）。
2. **P2 不是 6 个函数，是 11 个 + 1 个常量**。计划里那 6 个各自带私有助手
   （`_definition_key` / `_sort_registers` / `_merge_def_tags` / `_finalize_def_tags` / `lemmatize` /
   `_NETWORK_SQL` 等）；留下来只有两条路：反向 `from web_api import …`（ARCH-001 forbidden 边），
   或抄一份（DEBT-004）。判据是**唯一调用者搬了，助手就得跟着搬**，不看行数。
3. **P2 没有「把 DB_PATH 改成参数」这一步**。P1 已经收口，这 11 个函数本来就收 `conn`，
   一个 `state.*` 都没读，所以是真正的零形变搬运，`--allow-changed` 为 0。
4. **`main()` 一直是指纹盲区**。它因重名（`launcher.py` / `word_family.py` 也有 `main`）被跳过，
   400 行启动装配毫无保护。补 `QUALIFIED` 按「文件::函数」冻结后才纳入；探针塞 `debug=True` 能判红。
5. **`sources.json` / 文档里的旧数字会骗人**：kaikki 行数 1,492,836 → 实测 **1,499,161**；
   ECDICT 字节数 65,933,428 → 实测 **66,009,548**；wordfreq 的 113,681,111 是 wheel+sdist 之和，
   wheel 本体只有 **56,834,549**。这三个差异后来在 `SOURCES-FINGERPRINTS.md` 里正式对账回填。

---

## 四、反复踩到的两类「隐形耦合」

### 4.1 守卫按源码文本钉函数位置 —— 搬家即失效

`tests/` 里大量守卫用 `src.index('def query_xxx(')` 或 `"片段" in src` 定位。函数一搬只有两种结局：
**崩**（`ValueError`）或更糟的**恒真**（0 处 == 期望的 0 处 → 假绿）。统一处理原则：

- 正例读**宿主文件**；反例（顶层注入、第二份映射表）**新旧两个宿主都扫**；
- 按**函数名**找宿主（`find_handler('api_data_status')`）、按**路径字面量**找宿主
  （`route_handlers('/api/search')`），不许钉死文件名；
- 扫描清单必须加上新模块 —— 少扫一个文件就是给「第二份定义」留落点；
- P4 之后 `check_warmup` §8、`check_db_switch` §8/§9、`check_ai_context`、
  `check_startup_guards` §3.3 全部改读 `server_main.py`；`SO-07` 从「钉死 `web_api.py::main`」
  改成「恰好一个 `文件::main` 锚点，且指向的文件里真有顶层 `def main`」，自证 24 → **27/27**。

### 4.2 状态兼容层的三个静默失效

1. 只做 `__getattr__` 读代理不够：16 个测试 / 47 处 `web_api.DB_PATH = x` 会变成**静默死赋值**。
   必须叠加模块类 `__setattr__` 才拦得住写。
2. `setter` 写成模块级调用（`app_state.set_ai_config(...)`）时，静态检查与夹具冒烟都绿
   （冒烟从不走 `main`），只有跑启动装配才 `AttributeError` → `SO-08` 必须查「谁在调」，
   不是查「方法名存在」。
3. **函数级 `global WARM_TRANSLATE` 直接写模块 `__dict__`，绕过 `__setattr__`**，
   `--warm-translate off` 静默失效而冒烟看不见（默认就是 on）。改为唯一存放在 `warmup.py`，
   新增 SO-09/SO-10，`--boot` 改两趟跑。

### 4.3 P4 特有：模块身份

- PEP 562 `__getattr__` **只对外部取模块属性生效**，`__main__` 块里的裸名 `main()` 不走它 →
  必须显式 `from server_main import main`。
- 直接 `python web_api.py` 会把本文件再执行一遍（此时模块名是 `__main__`，
  而 `main()` 里的 `import web_api` 拿不到它），产生第二个 Flask app / 第二套蓝图 / 第二个 500 钩子，
  **日志里还看不出来**。`sys.modules.setdefault('web_api', sys.modules['__main__'])` 才断得掉。
- PyInstaller 看不见惰性 import，`.spec` 的 `hiddenimports` 必须显式列 `server_main`。
- `routes/ai.py` 撞 `web_service/ai/` 包 → 改名 `ai_routes.py`，否则 codegraph 会把边算错、ARCH-001 红。

---

## 五、验证体系与最终读数

| 判据 | 最终读数 | 能证明 / 不能证明 |
|---|---|---|
| AST 指纹 | **62/62 body 一致**，`--allow-changed` 0，3 条 `accepted_changes` 带前值 | 证函数体一字未动；不证改的理由对不对 |
| 路由契约 | **41/41 零差异**，29 条 endpoint 改名仅 `info`（全仓库 `url_for(` 为 0 处） | 证 HTTP 契约；不证 handler 内部行为 |
| 夹具冒烟 | **28 用例 / 49 项非空覆盖，逐字节相同** | 证结构与取值路径；不证数字（行数是几百，不是 238 万） |
| codegraph | **54 模块 / 153 边 / 41 路由 / 39 唯一路径** | 证图与代码一致；不证图抽得全（只覆盖字面量 SQL） |
| ARCH-001~012 | **block 0 / warn 9**（全是 P0 就有的前端 fetch 旧账） | 证层间依赖方向；不证层内职责合理 |
| 状态守卫 | SO-01~10 自证 **27/27** + `--boot` 两趟跑通 | 证状态只有一份；不证状态里的值对不对 |
| 55 个守卫对跑 | HEAD 与当前树 `(退出码, 失败数)` **完全一致，零新增失败** | 证没有回归；不等于「全绿」 |
| 单守卫读数 | warmup 59 / defense 114 / watermark 24 / datacheck 68 / prefix 36 / schema 12 | — |

「零新增失败」的做法：`git worktree` 建 HEAD 干净树，两棵树跑同一套预检脚本再取差集。
**这是本次最该保留的方法论**：重构不追求「所有守卫变绿」，只追求「失败集合不扩大」，
否则会顺手把历史老账洗成假绿。

---

## 六、两笔历史债的结清（`4c93ff2`）

1. **`_falsify_v1170.py` 不是「16 个锚点全死」**。全仓扫描后是 **5 个真死 + 11 个搬家**：
   A~E 随 V11.78 进 `ai/providers.py`（`LocalProvider.warmup`），F~O 随 P3/P4 进
   `warmup.py` / `server_main.py` / `ai_status.py`。守卫的 16 条消息一条没改，只需把锚点指向新宿主。
   另修三处隐性失效：`MSG_STATUS` 措辞在 P3b 改过（只比章节号会漏）、§8.11 改成「AST 键集合」判据、
   M 的锚点必须一次覆盖两条返回路径（35 行连续片段）、I 的破坏片段缺 `import translate_ledger`
   会抛 `NameError` 让 §7.1 假绿。共用驱动器 `_falsify_v1126.PY` 改为「`venv_rag` 存在则用，
   否则回退 `sys.executable`」。**实测 16/16 HIT + 反向 1/1，rc=0，5 个源文件 md5 逐字节还原。**
2. **`check_warmup.py` 缺 `requests` 会抛 `IndexError`**（`_FakeOllama.captured[0]`）。
   `main()` 加依赖预检：明确列受影响章节 + 安装命令，**rc=2 退出且不输出 PASS**；
   `check_payload()` 改成防御式访问，绕过 `main` 直接调用时也不崩。
   模拟验证：输出清晰诊断、无 traceback、无 PASS。

顺带修掉工具本身一个会造「假审计」的坑：`--accept` 原本是 `nargs='*'`，传两次时 argparse
用后一次覆盖前一次，第一条理由静默丢失而哈希已被洗白 → 改成 `action='append'` + 摊平。

---

## 七、遗留、边界与如实交代

- **本机没有 4.2 GB `data/`**，系统 Python 无 flask；验证靠 `.tmp_refactor/venv`（不入库）
  与静态复算。`check_ai_context.py` / `web_api.py` 起服务这条路本机跑不了。
- **仓库无 CI、无 git hooks**（`core.hooksPath` 为空），所有守卫目前只能手跑 —— 「写了没人执行」
  这个老问题本次**没有解决**。
- **3 个 falsify 脚本仍红且 HEAD 上同样红**：`_falsify_dead_regex` / `_falsify_v1174` /
  `_falsify_v1175` 顶层硬编码 `venv_rag` 且 `open()` 目标文件缺失，导入即 `FileNotFoundError`。
  83 个脚本批量导入 80 成功 / 3 失败，两边一致。本轮**未扩范围、未宣称通过**。
- 已知环境红（与重构无关）：缺主库、`sqlcipher3`、`collocations.db`。
- 数据侧三个结构性缺口仍在：`morphelex` 来源无记录（连 `--input` 都没有）、
  WordNet relations 走 nltk 语料需记 `nltk_data` 版本、SentiWordNet 无官方校验值只能靠 sha256 钉版本。
- **兼容层是过渡物**：等主库重建完、16 个测试能真跑，再把 47 处改成 `state.set_*()` 并删掉
  `_StateCompatModule`。在那之前删它 = 47 处静默失效。
- `/api/layout` 只比结构不比坐标：`spring_layout(seed=42)` 实测跨进程不可复现
  （str 哈希种子每进程不同），这条已写进用例注释，不是悄悄放过。

---

## 八、提交与推送记录

本地提交链（P0→P4 + 结清）：
`c72f4c1` → `4e0f71c` → `6897587` → `88a1556` → `0cb7b77` → `37c98b9` → `ee40b40`
→ `01c06d4` → `149e712` → `4c93ff2`

推送（均为快进，用户明确指定后执行）：

| 远端 | 引用 | 本次动作 | 复核 |
|---|---|---|---|
| `origin`（gitee `etymology-rag`） | `feature/morphology-databases` | `149e712..4c93ff2` | `ls-remote` = `4c93ff2` |
| `wordrag`（gitee `word-rag`） | `master` | `149e712..4c93ff2` | `ls-remote` = `4c93ff2` |

复盘时 C 盘仓库工作树干净、本地分支不再 ahead。**重构阶段到此封版**；后续
「代码克隆到 D:\WordRAG、源数据归位、解析器改写、D 盘重建环境」均在 `D:\WordRAG` 进行，
不再改动 C 盘这份已冻结的仓库。

复盘之后的 D 盘重建工作另有一次提交并快进推送到上述两个远端（那次提交把解析器改写、
九源指纹锁、规则资源固化与重建契约守卫一并入库），明细见 `D:\WordRAG\REBUILD-STATUS.md`；
C 盘仓库仍停在 `4c93ff2`，未参与。

---

## 九、复盘结论（可复用的三条）

1. **先建判据再动刀**。路由契约 / AST 指纹 / 夹具冒烟 / ARCH 闸门四套独立判据，
   让「纯搬运」变成可证命题；否则 3300 行拆分只能靠人眼。
2. **假绿比漏判更伤**。本次至少 5 次踩到「守卫自己写错却判绿」：源码文本钉位置、
   `nargs='*'` 覆盖理由、`--freeze` 洗白真改动、`global` 绕过转发、缺依赖抛异常被当业务失败。
   每次的修法都不是「补一条断言」，而是**换判据的实现方式**（AST 而非 grep、按名/按路径找宿主、
   两趟 `--boot`、失败集合对跑）。
3. **诚实标注验证边界**。「55 个守卫零新增失败」不等于「55 个守卫全绿」；
   「夹具冒烟逐字节相同」不等于「238 万行数据正确」。把不能证的部分写清楚，
   比写一个漂亮的「全部通过」有用得多 —— 这正是下一阶段（D 盘用真源数据重建）要补的空缺。
