# web_api.py 拆分方案（基于实测，不是估算）

> 被测对象：`web_service/web_api.py`，3302 行，HEAD `bdf77db`，测量日期 2026-11-25。
> 本文所有数字都由 `ast` 直接统计得出，可用同样方法复算。
>
> **P1 已完成**（2026-11-25，见第四节）：状态收口后 3359 行，`app_state.py` 另 110 行。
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
  query_graph.py        574 行 SQL 编排下沉（query_layer 层），签名改为显式收 db_path
  server_main.py        main() 408 行：argparse + 装配 + 运行（service_entry 层）
  routes/
    __init__.py         register(app)：按固定顺序注册全部蓝图
    word.py             /api/word/* + search + degree-scale/wordnet/pron-us status   ≈ 250 行
    graph.py            /api/layout + network + full_network                        ≈ 200 行
    translate.py        /api/translate*                                             ≈ 351 行
    ai.py               /api/ai/* + /api/ask + /api/analyze_morphology              ≈ 170 行
    app.py              /api/app/* + sysinfo + data-status + stats + feedback       ≈ 280 行
  web_api.py            只剩：import、app 创建、错误处理、register(app)、__main__ 转发  ≈ 250 行
```

拆分后单文件最大的是 `query_graph.py`（574 行 SQL 编排），仍高于 500 行警戒线，可再按 word / graph 分两个；
`routes/translate.py` 351 行来自一个 289 行的 `api_translate`，那是下一轮的事，不在本次范围。

## 四、四个阶段

每个阶段都必须**独立可提交、独立可验证**，不许一次改完再一起跑。

### P0 事实底座（已完成，未提交）

- `tools/build_codegraph.py` + `architecture/codegraph.json`：41 模块 / 104 边 / 41 路由声明
- `tests/check_route_table.py` + `tests/route_contract.json`：**41 条路由冻结**，取自 Flask 的 `url_map`
  （运行期真值），并与 codegraph 的 AST 抽取互校 —— 两份独立实现互相校对
- `tools/ast_fingerprint.py` + `architecture/ast_baseline.json`：**62 个顶层函数的 AST 指纹**（含 `web_api.py::main`）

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

### P2 SQL 下沉（纯搬运，指纹可证）

`query_word_metadata`、`query_network`、`query_full_network`、`query_relations_flat`、
`query_relations_by_source`、`_fetch_sense_tags` 六个函数移入 `query_graph.py`。
函数体只做一处形变：读全局 `DB_PATH` 改为读参数 `db_path`。

判据：
- AST 指纹：这 6 个函数 `--allow-changed` 放行，其余 **53 个必须哈希不变**
- 路由契约 41 条零差异
- ARCH-001：`service_entry → query_layer` 是已允许的边，边数应增加 1（新模块），不允许出现新层

风险：低。10 个调用点全部在 `web_api.py` 内部，改完由导入期 `NameError` 立刻暴露。

### P3 路由拆蓝图（纯搬运，指纹可证）

按 `/api` 第二段拆成 5 个 blueprint。handler 函数体一字不改，只加 `bp = Blueprint(...)` 与
`@bp.route` 替换 `@app.route`。

判据：
- 路由契约 41 条零差异（endpoint 会从 `api_word_full` 变成 `word.api_word_full`，这是允许的：
  全仓库 `url_for(` 使用 **0 处**，前端走字面量 URL；改名会以 info 打印出来）
- AST 指纹：32 个 handler 全部哈希不变（装饰器不是函数体的一部分，改名不影响指纹）
- 注册顺序无关：Flask 按规则权重匹配，`/api/word/<word>` 与 `/api/word/<word>/metadata` 不会因
  注册先后而互相遮蔽

风险：低-中。最大风险不是路由丢了，而是某个 handler 依赖 `web_api` 里的模块级常量（如那张中文
映射表），搬到新模块后会 `NameError` —— 导入期即可发现。

### P4 启动器拆出（可选，收益最低）

`main()` 408 行里约 200 行是 argparse 与注释。拆到 `server_main.py` 后 `web_api.py` 才能降到 250 行。
不拆也不影响正确性，只是"入口文件长得像个入口"这件事没做到。

## 五、这套护栏能证明什么、不能证明什么

| 判据 | 能证明 | 不能证明 |
|---|---|---|
| 路由契约（41 条） | HTTP 契约没变：路径、方法、数量 | handler 内部行为 |
| AST 指纹（62 个） | 函数体一字未动（P2/P3）；改了的函数**只有**那 13 个 | 改的理由对不对 |
| 状态守卫（SO-01~08 + `--boot`） | 状态只有一份、旧写法读写都穿透、启动装配能跑 | 状态里的值对不对（那要靠真库） |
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
`word_full` 立刻报漂移）。P2/P3 依然是纯搬运，指纹 + 冒烟双重。

两条限制要说清楚：

- 行数是几百，不是 238 万。它证**结构与取值路径**，不证数字对不对（那要靠真库）；
- `/api/layout` 只比结构不比坐标 —— `spring_layout(seed=42)` 的注释写着"保证结果可复现"，
  但实测**跨进程不可复现**（str 哈希种子每进程不同，坐标差 10~20 px，同进程内两次一致）。
  这条已记在冒烟用例的注释里，不是悄悄放过。

所以 P2/P3 必须严格保持"纯搬运"，一旦掺进一行逻辑改动，就等于在没有安全网的高空改动作。
（上一节那个由夹具库补上的空缺，现在把 P1 从"只能靠眼睛"变成了"有读数"。）

## 六、明确不做

- 不改任何路由路径、参数名、响应结构（除既有缺陷，另开单）
- 不合并 `vocab_sync` / `word_family` 两个已有蓝图
- 不动 `api_translate` 那 289 行的内部逻辑（它是下一个独立课题）
- 不为了拆而拆 `lemmatize` / `_finalize_def_tags`（它们的归属要看依赖，不看行数）
