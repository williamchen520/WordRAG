# web_api.py 拆分方案（基于实测，不是估算）

> 被测对象：`web_service/web_api.py`，3302 行，HEAD `bdf77db`，测量日期 2026-11-25。
> 本文所有数字都由 `ast` 直接统计得出，可用同样方法复算。
>
> **P1 / P2 已完成**（2026-11-25，见第四节）：状态收口后 3359 行；SQL 下沉后 **2516 行**，
> `app_state.py` 另 110 行、`query_graph.py` 另 890 行。
> 下面的切分是**收口前**的实测，用来定 P2/P3 要搬多少 —— 不是当前行数。

## 一、它现在装了三件不同的事

3302 行的构成（按 AST 精确切分，三段互不重叠）：

| 段 | 行数 | 占比 | 内容 |
|---|---|---|---|
| 路由 handler | 1155 | 35% | 32 个 `@app.route` 函数 |
| 非路由顶层函数 | 1536 | 46% | `main` 408、`query_*` 574、日志 105、`lemmatize` 87、`_ai_status_payload` 78、`_finalize_def_tags` 62 等 28 个 |
| 模块级代码 | 611 | 18% | docstring、import、常量表、`app = Flask(...)`、蓝图注册、错误处理、6 个可变全局 |

按 manifest 的层意图，这三段应该住在三个不同的层：

- **路由 handler** → `service_entry`，只做参数校验与转出
- **`query_*` 那 574 行** → `query_layer`（13 处 `execute` 全在这几个函数里，entry 层不该有业务 SQL）
- **`main()` 那 408 行** → `service_entry` 的启动器，但它是"命令行参数解析 + 装配 + 运行"三合一的写法

## 二、真正的障碍只有一处：6 个可变全局

| 变量 | 读取 | 写入 | 说明 |
|---|---|---|---|
| `AI_HELPER` | 26 | 2 | 全库最热的全局，几乎每个 AI 相关 handler 都读 |
| `AI_CONFIG` | 22 | 3 | `/api/ai/config` POST 会替换它（不重启即生效） |
| `AI_CONFIG_PATH` | 7 | 2 | 与上一项同源 |
| `DB_PATH` | 5 | 2 | 主库路径 |
| `USER_DB_PATH` | 3 | 3 | 单词本库 |
| `FAMILY_DB_PATH` | 2 | 3 | 词族库 |

合计 **80 处引用（65 读 / 15 写）**、分布在 13 个函数里。只要 handler 还留在 `web_api.py`，
这 6 个全局还能用；一旦 handler 搬进独立的 blueprint 模块，`global` 就跨不过去 ——
所以**状态收口必须先做**，否则后面每一步都走不通。

（早先这里写的是「92 处参照、6 处 global」，那是 `grep -c` 数出来的：把注释和日志文案里的
同名也算进去了。上表的数字是 AST 实测 —— 只有 `ast.Name` 才算引用。口径见
`tests/check_state_ownership.py`，它数的就是这个。）

这是全案的钥匙，也是唯一无法用"纯搬运"完成的阶段（见第四节 P1 的风险）。

## 三、目标形态

```
web_service/
  app_state.py          状态唯一持有者（infra 层）：db_path()/ai_helper()/ai_config() + setter
  query_graph.py        574 行 SQL 编排下沉（query_layer 层）—— **P2 实做 890 行**，
                        因为要带上 5 个私有助手（见 P2 那节）；签名不用改，P1 已统一收 conn
  server_main.py        main() 414 行：argparse + 装配 + 运行（service_entry 层）
                        —— **P4 实做 495 行**（81 行头部 + 414 行函数体，逐字搬运）
  routes/
    __init__.py         register_blueprints(app) + handler_exports()（P3 实际形态，见下）
    word.py             /api/word/* + search + degree-scale/wordnet/pron-us status   ≈ 250 行
    graph.py            /api/layout + network + full_network                        ≈ 200 行
    translate.py        /api/translate*                                             ≈ 351 行
    ai_routes.py        /api/ai/* + /api/ask + /api/analyze_morphology              ≈ 170 行
                        （不能叫 ai.py：`web_service/ai/` 是包，`import ai` 会撞名）
    app.py              /api/app/* + sysinfo + data-status + stats + feedback       ≈ 280 行
  web_api.py            只剩：import、app 创建、错误处理、注册、__main__ 转发  ≈ 250 行
                        —— **P3b 实做 970 行 → P4 实做 584 行**，差额就是 main()；
                           `web_api.main` 仍可用：__getattr__ 惰性转发到 server_main.main
```

拆分后单文件最大的是 `query_graph.py`（890 行），仍高于 500 行警戒线，可再按 word / graph 分两个；
`web_api.py` 584 行、`routes/translate.py` 427 行也越线 —— 后者里有一个 289 行的
`api_translate`，那是下一轮的事，不在本次范围。（≈ 号是目标估算，实测行数见 P3/P4 两节。）

**指纹为什么是两把（P3 才发现的）**：`ast.dump` 的输出**包含 `decorator_list`**，
所以「函数体没动、只把 `@app.route` 换成 `@bp.route`」也会改变整节点哈希。于是
`tools/ast_fingerprint.py` 每个函数算两个值：

| 字段 | 算法 | 用途 |
|---|---|---|
| `sha256` | 整节点 dump（含装饰器） | 记录全貌；装饰器变了就在这里体现 |
| `body_sha256` | 深拷贝后把 `decorator_list` 清空再 dump | **判据落在这里**：函数逻辑是否一字未动 |

判据是 `body_sha256`。装饰器/路由路径的变化降级为 `info` —— 那是路由契约
（41 条）该管的事，两套护栏各管一件事，不重复也不互相顶掉。

## 四、四个阶段

每个阶段都必须**独立可提交、独立可验证**，不许一次改完再一起跑。

### P0 事实底座（已完成，未提交）

- `tools/build_codegraph.py` + `architecture/codegraph.json`：41 模块 / 104 边 / 41 路由声明
- `tests/check_route_table.py` + `tests/route_contract.json`：**41 条路由冻结**，取自 Flask 的 `url_map`
  （运行期真值），并与 codegraph 的 AST 抽取互校 —— 两份独立实现互相校对
- `tools/ast_fingerprint.py` + `architecture/ast_baseline.json`：**62 个顶层函数的 AST 指纹**
  （含 `server_main.py::main`；P4 后锚点键跟着函数一起搬，哈希不重算）

### P1 状态收口（已完成，2026-11-25）

`web_service/app_state.py` 持有这 6 个值；65 处读取改成 `state.x`，15 处写入改成
`state.set_*()`（`state` 是 `app_state.state` 的别名）。对外保留兼容层：
PEP 562 `__getattr__`（读）+ 模块类 `__setattr__`（写），让仓库里 **16 个测试、47 处**
`web_api.DB_PATH = ...` 继续生效 —— 那些测试全都要真库，本机跑不了，改一批不能验证的
调用点比留一个有守卫的兼容层危险。

判据（全部实测通过）：

- 路由契约 41 条零差异；`codegraph --check` 一致（42 模块 / 105 边）
- `web_api.py` 里 6 个裸名与 `global` 声明 **0 处**（AST 全扫）
- AST 指纹判变的函数集合 = 源码里碰到 `state` 的函数集合（13 个，零多余、零遗漏）
- 夹具冒烟 **28 条用例 / 49 项非空覆盖**，重构前后读数逐字节相同
- `--boot` 真跑一遍 `main()`，6 个字段全部落定，旧写法回读一致

风险登记：**P2/P3 的指纹证明在这一阶段用不上**（这一阶段必须改函数体，指纹只能用来
圈定"改了哪 13 个"）。真正兜底的是冒烟与启动探针 —— 所以 P1 单独一次提交，
出问题可整段回退。

`main()` 的指纹覆盖：它此前因重名（`launcher.py` / `word_family.py` 也有 `main`）
被指纹工具**跳过**，400 行启动装配一直在盲区。这次给 `tools/ast_fingerprint.py`
加了 `QUALIFIED`，按「文件::函数」冻结；已用探针验证（把 `debug=True` 塞进 `app.run`，
指纹立刻判红）。

兼容层是过渡物：等主库重建完、那 16 个测试能真跑，再把 47 处改成 `state.set_*()`
并删掉 `_StateCompatModule`。**在那之前删它 = 47 处静默失效**（守卫 SO-03 就是拦这个）。

### P2 SQL 下沉（已完成，2026-11-25）

**实测修正了计划里的三条假设**（都是搬的时候才暴露的，写在这里免得下次再猜）：

1. **不是 6 个函数，是 11 个 + 1 个常量**。原计划只点了 6 个，但它们各自带私有助手：
   `query_word_metadata` → `_definition_key` / `_sort_registers` / `_merge_def_tags` /
   `_finalize_def_tags`；`query_network` → `lemmatize` + `_NETWORK_SQL`。
   把它们留在 `web_api.py` 只有两条路：新模块反向 `from web_api import …`（造出
   query_layer → service_entry 的 forbidden 边），或者抄一份（DEBT-004 的形态）。
   所以计划里「`lemmatize` / `_finalize_def_tags` 的归属看依赖，不看行数」这句在 P2 就生效了：
   它们**唯一的调用者**搬了，它们就得跟着搬。
2. **没有「读全局 `DB_PATH` 改为读参数 `db_path`」这一步**。P1 已经把 6 个全局收口，
   这 11 个函数本来就收 `conn`（`web_api.get_db()` 经 `db_guard.connect_ro()` 打的只读连接），
   一个 `state.*` 都没读。所以 P2 是**真正的零形变搬运**。
3. **不需要 `--allow-changed`**。`tools/ast_fingerprint.py` 本来就是按函数名跨模块找，
   搬家后哈希一致会打印 `已迁至`（这是通过，不是放行）。实际读数：
   **62/62 哈希一致 / 11 个换了位置 / 0 个需要放行**。

结果：`web_api.py` 3359 → **2516 行**，新增 `web_service/query_graph.py` **890 行**
（层归属 `query_layer`，`may_depend_on: ["infra"]` + `edges.same_layer=allowed`）。

判据（全部实测）：

| 判据 | 读数 |
|---|---|
| AST 指纹 | 62/62 一致，11 个 `已迁至`，**0 个 allow-changed** |
| 路由契约 | 41 条零差异（codegraph 互校一致） |
| codegraph | 42 模块 / 105 边 → **43 模块 / 108 边**（+1 模块、+3 边：opendb / relation_label 之外的层内依赖） |
| ARCH-001~012 | block 0 违规；warn 9 处（全是前端 fetch，P0 就有的旧账） |
| 夹具冒烟 | 28 条用例 / 49 项非空覆盖，**与基线逐字节相同**（这才是"行为没变"的证据） |
| 状态守卫 | `--boot` 通过，兼容层读写仍穿透 |

**真正的成本不在搬，在"隐形耦合"**。`Query` 函数被 8 个守卫按**源码文本**钉着：

| 位置 | 钉的是什么 | 处理 |
|---|---|---|
| `check_network` §1 | `query_network` 体内不许自带 SQL | 改读 `query_graph.py` |
| `check_relation_label` §4.2/4.3 | 两条关系路径都过 `display_label` | 改读 `query_graph.py`，顺带把 `src[i:i+3000]` 的**拍脑袋切片**换成按 `def` 边界切 |
| `check_origin_line` §6.6 | `build_origin` 只许一处 | 两个文件都数：`query_graph` 必须 1、`web_api` 必须 0 |
| `check_degree_scale` §6 | 注入层级 / 不许顶层注入 | 正例读 `query_graph`，反例两个文件都看 |
| `check_etymology_split` §5 | `metadata.merged` 层级 | 同上 |
| `check_sense_tags` §frontend | 原始语域标签不许有第二份 | **扫描清单加上 `query_graph.py`**（少扫一个文件 = 给第二份映射表留落点） |
| `_falsify_v1134/1135/1144/1162/1163/1171/1173/1190`、`_falsify_relation_label`、`_falsify_etymology_split` | 变异片段在**函数体里** | 10 个脚本的靶文件跟着函数走；`_falsify_v1173` 拆成两个 key（H 打 handler、I 打注入点） |

判据是"零新增失败"：把 10 个脚本的 `(target, old)` 逐条按 `run_checks` 的预检口径复算
（每条锚点在靶文件里**恰好出现一次**），当前失败集合与 `HEAD` 的失败集合**完全相同**
（都是 V11.68/69/70 那批翻译时代的老账，与 P2 无关，见 P4 之后另开单）。

风险：低（事后看）。计划写的「10 个调用点全在 `web_api.py` 内部」是对的 ——
真正漏判的是**守卫的靶点**，它们不在 `web_api.py` 内部，而在 `tests/` 里按字面量找函数。

### P3 路由拆蓝图（纯搬运，指纹可证）

按 `/api` 第二段拆成 5 个 blueprint。handler 函数体一字不改，只加 `bp = Blueprint(...)` 与
`@bp.route` 替换 `@app.route`。

实际结果：`web_api.py` **2277 → 970 行**，新增 `routes/` 6 个文件（`__init__` + 5 个蓝图，
合计 **1533 行**）。行数按 `splitlines()` 复算，别用 `wc -l` 对 CRLF 文件（会差 1）：

| 文件 | 行数 | handler | 组 |
|---|---|---|---|
| `routes/word.py` | 291 | 12 | 查词 / 联想 / 词源 / 词族 |
| `routes/graph.py` | 238 | 3 | 语义图 / 共现 |
| `routes/translate.py` | 427 | 5（含 4 个私有助手） | 翻译 / 术语库 |
| `routes/ai_routes.py` | 229 | 5 | AI 状态 / 深度分析 |
| `routes/app.py` | 277 | 7 | 元信息 / 数据状态 / 反馈 |
| `routes/__init__.py` | 71 | — | `register_blueprints()` + `handler_exports()` |

判据与实际值：

| 判据 | 期望 | 实际 |
|---|---|---|
| 路由契约（`check_route_table.py`） | 41 条零差异 | 41/41，0 差异，29 条 endpoint 改名以 `info` 打印 |
| AST 指纹（`ast_fingerprint.py --check`） | 62 个函数体一字未动 | 62/62 body 相同；51 个搬家、28 个只改装饰器、`--allow-changed` **0 个** |
| 指纹锚点覆盖 | 不缩水 | 62 项（`--freeze` 会从旧基线继承已搬走的锚点，否则会掉到 51） |
| endpoint 改名是否安全 | 无 `url_for(` 依赖 | 全仓库 0 处，前端走字面量 URL |
| 注册顺序无关 | 权重匹配 | `/api/word/<word>` 与 `/api/word/<word>/metadata` 不互相遮蔽 |

**计划里有一条断言是错的，已推翻并修好工具**：原写「装饰器不是函数体的一部分，改名不影响指纹」。
事实是 `ast.dump` **包含 `decorator_list`**，`@app.route` → `@bp.route` 会让 32 个指纹全变，
于是只能永久挂 `--allow-changed` —— 那等于把「纯搬运」这个唯一证据自己删掉。
修法：指纹改成两把（见 §三），`sha256` 仍含装饰器，`body_sha256` 先把 `decorator_list`
清空再 dump。判据落在 body 上，装饰器变化降级为 `info`；那本来就是路由契约该管的事。

**三个踩到的坑（都已修，且都有守卫钉住）**：

1. **`import ai` 撞名**：`web_service/ai/` 是包，`routes/ai.py` 会让 codegraph 把
   `ai_helper → ai` 的边算到路由文件上，ARCH-001 直接红。改名 `routes/ai_routes.py`，
   原因写进文件头。
2. **`handler_exports()` 是硬需求**：守卫里大量 `inspect.getsource(web_api.api_translate)`
   式的断言，函数搬走后这些名字必须在 `web_api` 上仍然解析得到。注册蓝图后把 handler
   注入 `web_api` 的模块命名空间，`check_route_table.check_handler_exports` 逐条核对
   「名字还在、且是同一个对象」。
3. **函数级 `global` 绕过模块 `__setattr__`**：`main()` 里的 `global WARM_TRANSLATE;
   WARM_TRANSLATE = v` 会**直接写模块 `__dict__`**，绕过转发逻辑，写进一个没人读的
   本地副本 —— `--warm-translate off` 会静默失效，而冒烟看不见（默认就是 `on`）。
   改为唯一存放在 `warmup.py`，`main()` 写 `warmup.WARM_TRANSLATE`，`web_api` 只转发。
   新增 SO-09（静态查 `global` 声明）/ SO-10（写入落到宿主模块、读得回来），
   `--boot` 改两趟跑，专门打这条。

**守卫的靶点跟着函数走（P2 规矩的延续）**：`web_api.py` 不再是所有实现的宿主，
凡是「读源码文本再断言」的守卫都要按**函数**或**路径**定位，不能钉死文件名：

| 守卫 | 改法 |
|---|---|
| `check_defense.py` / `check_watermark.py` | 新增 `backend_src()`（`web_api.py` + `routes/*.py`），"后端有这条路由"类断言整体扫 |
| `check_warmup.py` | §8 改读三个宿主（`warmup.py` / `ai_status.py` / `routes/ai_routes.py`），新增 §8.14–§8.17 断言「第二份定义不存在」「别名是同一对象」 |
| `check_datacheck.py` §7 | 按**函数名** `find_handler('api_data_status')` 定位宿主，找不到或多处定义都判红 |
| `check_prefix_search.py` §1.10 | 按**路径字面量** `route_handlers('/api/search')` 定位宿主，再在函数体里数调用点（只断言「HTTP 层某处调了」会假绿） |

顺带修掉一条 **P3 之前就红着的**老账：`check_datacheck` §7.11 钉的是字面量
`'db_path': DB_PATH`，而 V11.9x 把 `DB_PATH` 收进 `app_state.state` 后代码写的是
`state.db_path`，这条一直红（`HEAD` 上就是唯一的那 1 个 FAIL）。判据改为
「字段在、且绑的是运行时状态」，两种拼写都接受，删字段仍判红。

风险：低（事后看）。真正漏判的不是路由丢失，而是**守卫靶点**——它们不在 `web_api.py`
内部，而在 `tests/` 里按字面量找函数。留在原文件上查，结果只有两种：崩（找不到）或
恒真（假绿），后者更危险。

### P4 启动器拆出（已完成，2026-11-25）

`main()` 414 行（十来个 `--xxx-db` 的三态解析、启动日志、预热线程、`app.run()`）整块搬进
`web_service/server_main.py` —— 实做 **495 行 = 81 行头部 + 414 行函数体**，函数体**一字未改**。
`web_api.py` 970 → **584 行**。

**`web_api.main` 必须继续可用**：`launcher.py` 和两个测试按名字取它。做法是
`web_api.__getattr__('main')` 惰性 `import server_main` 转发；**刻意不留**一层三行的
`def main(): return server_main.main()` —— 留了就是「同名两份定义」，指纹工具会把那个
414 行的锚点重新冻到空壳上，等于自己关掉最该盯的检测。

三个坑（都有守卫钉住）：

1. **PEP 562 只对「从外部取模块属性」生效**：`if __name__ == '__main__': main()` 里的
   裸名不走 `__getattr__`，会 `NameError`。`__main__` 块必须显式
   `from server_main import main as _main_entry`。
2. **直接 `python web_api.py` 会把本文件再执行一遍**：此时模块名叫 `__main__`，而
   `main()` 里的 `import web_api` 拿不到它 → 第二个 Flask app、第二套蓝图注册、第二个
   500 钩子，而且日志里看不出来（第二次执行的 `__name__` 不是 `__main__`，不会打印
   启动日志）。`__main__` 块先 `sys.modules.setdefault('web_api', ...)`
   才断得掉；launcher 走正常模块名，不受影响。
3. **PyInstaller 看不见惰性 import**：`.spec` 的 `hiddenimports` 要显式列
   `server_main`，否则打包后 `web_api.main` 取不到。

判据（全部实测）：指纹锚点 `web_service/server_main.py::main` 的 `body_sha256` 与旧锚点
一致（`--check` 打印「已迁至 …（逻辑未变）」；`--freeze` 用 `RELOCATED` 把键**连名带哈希**
一起继承，不重算）；路由契约 41/41 零差异；夹具冒烟 28 用例 / 49 项非空覆盖逐字节相同；
55 个守卫在 HEAD 与当前树上 `(退出码, 失败数)` 完全一致。

守卫靶点跟着函数走：`check_warmup` §8 的 `main`、`check_db_switch` §8/§9、
`check_ai_context`、`check_startup_guards` §3.3 全改读 `server_main.py`；
`SO-07` 从「钉死 `web_api.py::main`」改成「恰好一个 `文件::main` 锚点，且它指向的文件里
**真的**有顶层 `def main`」（搬家只换文件，判据含义不变），自证扩到 **27/27**。

## 五、这套护栏能证明什么、不能证明什么

| 判据 | 能证明 | 不能证明 |
|---|---|---|
| 路由契约（41 条） | HTTP 契约没变：路径、方法、数量、函数名；`url_for(` 无依赖 | handler 内部行为 |
| AST 指纹（62 个 `body_sha256`） | 函数体一字未动：P3/P4 全场 0 个 `--allow-changed`；P1/P2 改过的**只有**那 13 个；`main` 的锚点连键搬到 `server_main.py`、哈希不变 | 改的理由对不对 |
| 状态守卫（SO-01~10 + 两趟 `--boot`） | 状态只有一份、`global` 不绕过转发、旧写法读写都穿透、启动装配能跑 | 状态里的值对不对（那要靠真库） |
| codegraph `--check` | 图的数字与代码一致 | 图抽得对不对（只覆盖字面量 SQL，f-string 表名全漏） |
| ARCH-001~012 | 层间依赖方向没被拆坏 | 层内职责是否合理 |

**共同的空缺（2026-11-25 已补上）：本机没有 4.03 GB 的 `data/`，起不了服务。**

补法不是下载真库，是造一套**夹具库**：

| 工具 | 干什么 | 判据 |
|---|---|---|
| `tests/make_fixture_db.py` | 从 `architecture/schema.json` 的 DDL 建 10 个库、108 行种子（`bank` 3 个源 / 8 条关系 / 义项级语域 / 跨语言来源 / 搭配 / 词网 / 词族） | `--check`：契约 sha 变了就报过期；`PRAGMA table_info` 必须等于契约列；内容必须等于重新生成的那份 |
| `tests/run_fixture_smoke.py` | 起 Flask（`test_client`）打 28 条不依赖模型/网络的接口，响应规范化后算哈希 | 每条用例**必须返回非空业务数据**（49 项 require）；每条**跑两遍哈希相同**；与 `tests/fixture_smoke_baseline.json` 逐条比 |

所以 P1 不再是"无证明"：收了状态之后跑一次冒烟，**哪条接口的响应变了就立刻看得见**
（已实测：在 `query_relations_flat` 里塞一行 `continue` 丢掉 `synonym`，
`word_full` 立刻报漂移）。P2/P3/P4 依然是纯搬运，指纹 + 冒烟双重。

两条限制要说清楚：

- 行数是几百，不是 238 万。它证**结构与取值路径**，不证数字对不对（那要靠真库）；
- `/api/layout` 只比结构不比坐标 —— `spring_layout(seed=42)` 的注释写着"保证结果可复现"，
  但实测**跨进程不可复现**（str 哈希种子每进程不同，坐标差 10~20 px，同进程内两次一致）。
  这条已记在冒烟用例的注释里，不是悄悄放过。

所以 P2/P3/P4 必须严格保持"纯搬运"，一旦掺进一行逻辑改动，就等于在没有安全网的高空改动作。
（上一节那个由夹具库补上的空缺，现在把 P1 从"只能靠眼睛"变成了"有读数"。）

## 六、明确不做

- 不改任何路由路径、参数名、响应结构（除既有缺陷，另开单）
- 不合并 `vocab_sync` / `word_family` 两个已有蓝图
- 不动 `api_translate` 那 289 行的内部逻辑（它是下一个独立课题）
- 不为了拆而拆 `lemmatize` / `_finalize_def_tags`（它们的归属要看依赖，不看行数）
