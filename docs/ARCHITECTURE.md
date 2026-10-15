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

- **规模**：约 **4.0 万行**（frontend 22.4k / data_processing 7.3k / web_service 3.8k /
  query_engine 2.4k / morpheme_processing 2.0k / tests 1.6k）
  ⚠️ 其中 query_engine 的 2.4k 行**不在主服务链路上**（见第 2 节），
  实际承载线上功能的约 **3.7 万行**。
- **形态**：**模块化单体**。一个仓库、一个进程、一个前端。
  不用微服务——单人开发，运维成本扛不住；规模也未到（微服务的讨论线在 10 万行以上）。
- **技术**：Python 3 / Flask（无框架升级计划）；前端 Vue 3 **CDN 方式，无构建步骤**。

---

## 2. 分层与模块边界

```
┌─ 前端 frontend/vue_latest/ ──────────────── 12 个模块，全局挂载，无构建
│    constants → utils → api → vocab-module-v2 → speech → ai
│    → morphology → graph → vocab-sync → quiz → report → app
│
├─ 服务层 web_service/ ────────────────────── Flask，1 个主入口 + 2 个蓝图
│    web_api.py（主入口，直接写 SQL 查库）  vocab_sync.py（单词本）  word_family.py（词族）
│    ai_helper.py（LLM）
│
├─ 查询层 query_engine/（⚠️ 见下方"查询层的真相"）
│
└─ 数据层 data/ ─────────────────────────── 3 个库，职责严格分开（见第 4 节）
```

### ⚠️ 查询层的真相（最容易猜错的地方）

**`web_api.py` 不经过 `query_engine/`**。它自己直接 `sqlite3` 连库、写原生 SQL
（五源联合检索的逻辑就写在 web_api.py 里，靠 `relations` + `relation_categories` 表）。
`query_engine/`（约 2400 行）**只被旧入口 `app.py` 使用**。

结论：
- 改查询行为 → 改 `web_api.py`，**别去改 query_engine**（改了也不生效）
- `query_engine/` 与 `app.py` 同属遗留层，暂不删除（可能有离线用途），但**别在新链路上引用它们**
- 这一条是 2026-10-16 写架构文档时核对代码才发现的——**正是"架构没显式化，AI 只能靠猜"的活例子**

### 前端模块契约（唯一的模块间通信方式）

- 每个模块 = `js/xxx-module.js`，定义 `window.createXxxModule(ctx)`，**返回一个对象**（方法 + ref）。
- **模块之间不互相调用**。所有跨模块通信都经过 `ctx` 这个共享上下文对象。
- `app.js` 是**唯一的调度者**：创建各模块 → 把返回值合并进 `ctx` → 在 `setup()` 里
  展开进 return，暴露给模板（当前 246 个名字）。
- `index.html` 里的 **`<script>` 顺序就是依赖顺序**，不能乱动：
  constants → utils → api → vocab-module-v2 → speech → ai → morphology →
  graph → vocab-sync → quiz → report → app
- **不用 ES Module**。全局挂载是刻意的，因为无构建。

### 后端模块契约

- `web_api.py` 是**唯一入口**。`app.py` 是旧版独立入口（无 AI、无单词本、无词族），
  **别用它做验收**，也别往里加东西。
- 每个业务域一个 Blueprint，**在 import 时注册**，失败要降级而不是让整个服务起不来
  （参考 `VOCAB_SYNC_AVAILABLE` / `WORD_FAMILY_AVAILABLE` 的写法）。
- **每个蓝图拥有自己的数据库文件**，绝不共用可写库（见第 4 节）。

---

## 3. 三条数据流（谁调用谁、数据怎么走）

### 流 1：查词（只读）

```
浏览器 → api.js → GET /api/word/<w> → web_api.py（自己写 SQL）
        → 直接 sqlite3 → vocabulary.db
       ← JSON ←──┘（五源联合：kaikki/wordnet/etymology_db/unimorph/morpholex，
                    逻辑在 web_api.py 内，不经过 query_engine/）
```

### 流 2：单词本（读写，独立小库）

```
本地操作 → vocab-module-v2.js（localStorage 缓存）
        → vocab-sync.js（变更防抖 1.5s 上传）
        → POST /api/vocab/sync → vocab_sync.py → vocab_user.db
拉取相反：服务端为准，覆盖本地。
```

### 流 3：词族（只读，派生索引）

```
浏览器 → GET /api/word-family/<w> → word_family.py
        → word_family.db（词干反查索引，52MB）
        → vocabulary.db（取音标/释义，只读）
```

**规则**：主库 `vocabulary.db` **只读**。任何新的派生数据都建**独立小库**，
不要往主库加表、加索引——它是构建产物，随时可能被重建。

---

## 4. 数据层（三个库，职责绝对不混）

| 库 | 角色 | 谁写 | 能否删 |
|---|---|---|---|
| `data/unified_db/vocabulary.db`（4GB） | 主数据，139 万词 | 只有 `data_processing/` 构建流程 | 可重建 |
| `data/vocab_user.db` | 用户单词本 | `vocab_sync.py` | 可删（用户数据！） |
| `data/word_family.db`（52MB） | 词干反查派生索引 | `word_family.py --build` | 可随时重建 |

⚠️ `words.morphemes` 这一列**名不副实**：存的是屈折变位表（forms），不是词素切分。
真正有用的同根关系在 `relations` 表的 `etymology_relation` 类型里，
且指向的是拉丁语中间形态（portō / portāre），必须做词干归一才能成族——
这是踩过的大坑，详见 `word_family.py` 文件头注释。

---

## 5. 禁止事项（AI 绝对不能干）

1. **不要把新功能写进 `app.js`**。它是调度者，已 6 万字节。新功能 = 新模块文件。
2. **不要改前端模块规范**（不要引入 ES Module / 打包器）。
3. **不要往 `vocabulary.db` 写任何东西**。它是只读的构建产物。
4. **不要让两个蓝图共用同一个可写数据库**。一个域一个库。
5. **不要动 `<script>` 加载顺序**，也不要在模块里互相 `import`。
6. **不要用 `app.py` 做验收**——它是旧入口，跑出来的结果不代表当前版本。
7. **改版本号要同步五处**：`app.js` 的 `APP_VERSION`、`web_api.py` 的 `API_VERSION`、
   `README.md`、`docs/VERSION_HISTORY.md`、**以及本文档第 1 节的规模/版本描述**。

---

## 6. 维护规则（这份文档怎么保持不过时）

- **改架构必须改本文档**：新增/删除模块、新增/删除蓝图、新增数据流、换数据库。
- 纯功能迭代（改 UI、加函数）不需要动它。
- 版本号同步时顺手核对第 1 节的规模数字（用 `tools/` 里的行数统计或直接目测）。
- **发现文档与代码不符，以代码为准并立刻改文档**——过时的架构文档比没有更糟，
  因为 AI 会信它。
