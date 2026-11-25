# web_api.py 拆分方案（基于实测，不是估算）

> 被测对象：`web_service/web_api.py`，3302 行，HEAD `bdf77db`，测量日期 2026-11-25。
> 本文所有数字都由 `ast` 直接统计得出，可用同样方法复算。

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
| `AI_HELPER` | 37 | 2 | 全库最热的全局，几乎每个 AI 相关 handler 都读 |
| `AI_CONFIG` | 22 | 3 | `/api/ai/config` POST 会替换它（不重启即生效） |
| `AI_CONFIG_PATH` | 10 | 2 | 与上一项同源 |
| `DB_PATH` | 9 | 2 | 主库路径 |
| `USER_DB_PATH` | 7 | 3 | 单词本库 |
| `FAMILY_DB_PATH` | 7 | 3 | 词族库 |

合计 **92 处参照、6 处 `global`**。只要 handler 还留在 `web_api.py`，这 6 个全局还能用；一旦 handler 搬进
独立的 blueprint 模块，`global` 就跨不过去 —— 所以**状态收口必须先做**，否则后面每一步都走不通。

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
- `tools/ast_fingerprint.py` + `architecture/ast_baseline.json`：**59 个顶层函数的 AST 指纹**

### P1 状态收口（唯一"改逻辑"的阶段）

新建 `web_service/app_state.py`，把 6 个全局改为经它读写；92 处参照逐个替换。

判据：
- 路由契约 41 条零差异
- `grep -c "^\s*global "` 从 6 降到 0（`request_stats`、`_warmup_thread` 另算，它们不跨模块）
- 每个被改的函数 diff 必须**只有**变量替换，没有别的改动

风险（必须说清）：**AST 指纹在这一阶段帮不上忙** —— 指纹证明的是"函数体一字未动"，而这里必须动。
只能靠逐点复核 + 后续把库装回来跑真实请求补上。这是全案唯一的"无证明"环节，所以它要单独一次提交，
以便出问题时能整段回退。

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
| AST 指纹（59 个） | 函数体一字未动（P2/P3） | P1 的引用替换是否正确 |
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
