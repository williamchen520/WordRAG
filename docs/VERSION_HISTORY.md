# 词源智能 RAG 项目 - 版本历史记录

> 项目名称：词源智能 RAG（Etymology Intelligent RAG）
> 大版本：V11
> 最新版本：V11.134
> 技术栈：Python + Flask + SQLite + Cytoscape.js + Ollama

## 🧊 冻结标记（2026-10-24）→ 🔓 解冻（2026-11-25）

本仓库曾自 **V11.121**（`d7fe486`）起 **冻结开发**，后于 2026-11-25 应开发者要求解冻，
开始「词汇智能体功能扩展」计划（计划书 `docs/VOCAB_AGENT_ROADMAP.md`，三档 8 功能点）。
本轮先做**一档**（复用现有 9 库、零新数据：①词族树可视化 ②语义关系全景+最短路径 ③词源时间线）。
冻结范围 = 这份**桌面主项目代码**（Windows 打包 + 后端 API）整体。

后续要做的 **安卓版**：**另立工程**，不在本仓库里改这份代码；需要数据时走现有
`API_VERSION = V11.118` 的接口 —— 接口本身也不再扩展，缺的东西在新工程里补。

冻结时的事实（别再往上加）：`APP_VERSION` = **V11.121**、`API_VERSION` = **V11.118**
（第三十三次分开、第八十四次）、规模 **116,491** 行；交付三件
`Setup-11.121.0.0.exe 17,369,176 B c34da20c` / `_11.121.0.0_x64.msix 19,473,135 B 6afd64d2` /
`_11.121.0.0_x64-withdata.msix 934,774,998 B e17fb51a`（词库包未重打）；**64 套守卫 0 红**。

要重新开工：先在 `docs/HANDOFF.md` 写一行解冻记录（谁、什么时候、为什么），再动代码。


---

## 📊 版本演进总览

```
V10.1 ── V10.10 ── V10.20 ── V10.30 ── V10.40 ── V10.41.0 ── V11.0 ── V11.1 ── V11.2 ── V11.3 ── V11.4 ── V11.5 ── V11.6 ── V11.7 ── V11.8 ── V11.9 ── V11.10 ── V11.11 ── V11.12 ── V11.13 ── V11.14 ── V11.15 ── V11.16 ── V11.17 ── V11.18 ── V11.19 ── V11.20 ── V11.21 ── V11.22 ── V11.23 ── V11.24 ── V11.25 ── V11.26 ── V11.27 ── V11.28 ── V11.29 ── V11.30 ── V11.31 ── V11.32 ── V11.33 ── V11.34 ── V11.35 ── V11.36 ── V11.37 ── V11.38 ── V11.39 ── V11.40 ── V11.41 ── V11.42 ── V11.43 ── V11.44 ── V11.45 ── V11.46 ── V11.47 ── V11.48 ── V11.49 ── V11.50 ── V11.51 ── V11.52 ── V11.53 ── V11.54 ── V11.55 ── V11.56 ── V11.57 ── V11.58 ── V11.59 ── V11.60 ── V11.61 ── V11.62 ── V11.63 ── V11.64 ── V11.65 ── V11.66 ── V11.67
  │        │         │         │         │          │         │         │         │         │         │         │
  │        │         │         │         │          │         │         │         │         │         │         ├─ 前端模块化拆分（app.js 3343→1468 行）
  │        │         │         │         │          │         │         │         │         │         ├─ 艾宾浩斯学习曲线可视化
  │        │         │         │         │          │         │         │         │         │         ├─ 词素切分不许空标题（判据改用「渲染出几行」）
  │        │         │         │         │          │         │         │         │         │         ├─ 词素切分只认真词素（kaikki 屈折形式剔出去）
  │        │         │         │         │          │         │         │         │         │         │         ├─ 词素切分不许有平凡切分（three → three、gives → give 剔出去）
  │        │         │         │         │          │         │         │         │         │         │         ├─ 词素切分不许有占位符 form（decision → … + -、rickshaw → -）
  │        │         │         │         │          │         │         │         │         │         │         ├─ 词素切分不许有内部标记（-er<id:occupation> → -er）
  │        │         │         │         │          │         │         │         │         │         │         └─ 词素切分不许有英文释义 form（agent-noun suffix、110-year old 剔出去）
  │         └─ 学习计划体系：词表 → 持久化 → 自适应间隔 → 测验 → 报告
  │        │         │         │         │          │         │         │         │         │         │         └─ 构词法接入统一 prompt + 构词法面板
  │        │         │         │         │          │         │         │         │         │         └─ 严格只基于库内数据，禁止通用知识补位
  │        │         │         │         │          │         │         │         │         └─ AI 深度分析基于库内数据 + 图谱纯白
  │        │         │         │         │          │         │         │         └─ 释义双语 + 例句折叠
  │        │         │         │         │          │         │         └─ AI 引用 + 构词法 + 大类折叠
  │        │         │         │         │          │         └─ 关系过滤侧栏 + 本地 Ollama
  │        │         │         │         │          └─ 多源联合检索架构（五源 + 标签过滤）
  │        │         │         │         └─ 关系词展开/收起
  │        │         │         └─ 物理模式生效 + 全图优化 + 渲染优化 + 解释面板
  │        │         └─ 短语拆分 + 词形还原 + 节点优化 + 重叠优化
  │        └─ 布局优化 + 聚类 + 自组织 + 雪花式生长
  └─ 初始版本 + 早期迭代
```

> 说明：V10.42 - V10.104 阶段以 AI 问答、单词本、前端模块化等前后端功能迭代为主，
> 简要记录见根目录 `README.md` 的版本表；本文件详述 V10.41.0 之前的图谱/布局演进。

---

## 📝 详细版本历史

### 🏗️ 早期基础版本（V10.1 - V10.9）

这些版本是项目的早期基础搭建，主要完成了：
- 三个数据源的整合（kaikki、WordNet、etymology_db）
- 分类槽分类处理
- 统一检索引擎
- 基础的Web API和前端页面
- 各种索引构建和查询优化

| 版本 | 主要内容 |
|------|---------|
| V10.1 | 初始版本，基础架构搭建 |
| V10.1.1 - V10.1.7 | 早期bug修复和功能迭代 |
| V10.2.0 | 功能增强 |
| V10.3.0 - V10.3.1 | 查询优化 |
| V10.4.0 | 索引优化 |
| V10.5.0 - V10.5.4 | 性能优化 |
| V10.6.0 - V10.6.5 | 前端交互优化 |
| V10.7.0 - V10.7.5 | 图谱渲染优化 |
| V10.8.0 | 布局算法优化 |
| V10.9.0 | 数据整合优化 |

---

### 🎨 布局与聚类优化阶段（V10.10 - V10.16）

这个阶段主要优化图谱的布局算法和节点重叠问题。

#### V10.10.0 - advanced_query_api
- 高级查询API优化
- 查询性能提升

#### V10.11.0 - 分层半径优化 + 防重叠调参 + fcose参数优化
- 分层半径参数优化（每一层分布在不同半径圈层）
- 防重叠后处理参数调大
- fcose布局参数优化

#### V10.12.0 - fcose svd bug修复版
- 修复fcose布局的svd计算错误
- 解决控制台红色报错问题

#### V10.13.0 - 聚类 + 自组织布局修复版
- 尝试实现按颜色自动聚类
- 自组织布局功能修复

#### V10.14.0 - 聚类 + 自组织布局彻底修复版
- 聚类功能彻底修复
- 自组织布局优化

#### V10.15.0 - 雪花式增量生长版 ⭐
- **核心功能**：实现雪花式增量生长
- 点击节点展开时，不再重新渲染整个图
- 新节点围绕被点击节点向外展开
- 旧节点位置完全不动
- 局部防重叠处理

#### V10.16.0 - 节点重叠全面优化版
- 从多个层面调大防重叠参数
- 全局防重叠后处理优化
- 新节点局部防重叠优化
- 力导向布局参数优化
- 后端NetworkX布局参数优化

---

### 🔤 短语拆分与词形还原阶段（V10.17 - V10.24）

这个阶段主要实现短语自动拆分和词形还原功能。

#### V10.17.0 - 短语自动拆分版 ⭐
- **核心功能**：短语自动拆分
- 精确查询失败且含空格时，按空格拆分成单词
- 从最后一个单词开始依次尝试（英语核心词通常在最后）
- 原始短语和核心词之间加灰色虚线（phrase_part关系）
- 新的关系节点围绕核心词展开

#### V10.18.0 - 短语全词依次尝试版
- 改成所有单词都依次尝试，而不是只试最后一个和第一个
- 用户明确强调"按空格拆分，不要按字符长度拆分"

#### V10.19.0 - 节点类型筛选优化版
- 修复雪花式增量生长后筛选条件丢失的bug
- 新节点添加后重新应用筛选
- 加"全选/全不选"快捷按钮

#### V10.20.0 - 跨路径连接边优化版 ⭐
- **核心功能**：跨路径扩展到同一单词时，不重复加节点，但添加一条边
- 后端在短语拆分时添加原始短语到核心词的边
- 前端收集新边时，如果source和target都在图里，也添加这条边
- phrase_part类型的边用虚线显示

#### V10.21.0 - 短语全词展示优化版
- 每个拆分出来的单词都加节点和边（phrase_part类型）
- 第一个查到关系的作为核心词展开关系
- 其他单词只加节点和边不展开关系
- 解决"aero engine"双击后"engine"没出来的问题

#### V10.22.0 - 短语拆分数量限制版
- 最多拆3个单词（从最后一个开始取，因为英语核心词通常在最后）
- 2个单词的短语拆2个，3个及以上的短语也只拆3个

#### V10.23.0 - 词形还原功能版 ⭐
- **核心功能**：词形还原
- 复数→单数（s/es/ies/ves）
- 过去式→原形（ed/ied/不规则）
- 现在分词→原形（ing/ying/双写）
- 比较级/最高级→原级（er/est/ier/iest）
- 包含不规则变化字典约80个（men→man, ran→run, went→go等）
- 解决"weapons"查不到但"weapon"能查到的问题

#### V10.24.0 - 节点尺寸优化版
- 去掉maxTextWidth=160的限制，不换行
- 宽度随文字长度自动增加（最长500px）
- 高度固定不变（中心34px，普通26px）
- 解决长单词节点框宽度不够、高度太高的问题

---

### 💥 重叠优化与物理模式阶段（V10.25 - V10.32）

这个阶段主要解决节点重叠问题，实现物理模式连锁碰撞。

#### V10.25.0 - 节点重叠全面优化版
- 从多个层面调大防重叠参数
- 前端全局防重叠后处理（迭代60→100次，间距20→30px，移动90%→95%）
- 前端新节点局部防重叠（迭代50→80次，间距18→25px，移动85%→90%）
- 前端力导向布局（节点斥力8000-12000→20000，边长度100-120→150px）
- 后端NetworkX布局（k=2→3，迭代200→500）

#### V10.26.0 - 新节点碰撞检测优化版 ⭐
- **核心功能**：新节点碰撞检测
- 解决"层数一多了，新生成的节点会把原来的旧节点覆盖"的问题
- 先收集所有已存在节点的位置和尺寸
- 新节点计算初始位置后，第一轮沿着角度往外移动直到不重叠
- 如果还是重叠，第二轮尝试小角度偏移直到不重叠

#### V10.27.0 - 物理模式连锁碰撞版
- 最初用cose布局持续运行的方式实现
- 事件名称错误（用了dragstart/drag/dragend，正确的应该是grab/drag/free）

#### V10.28.0 - 物理模式碰撞检测修复版
- 改成直接碰撞检测推开的方式，用队列实现连锁碰撞
- 还是不生效（函数作用域问题）

#### V10.29.0 - 物理模式持续碰撞检测版
- 改成用requestAnimationFrame持续运行碰撞检测的方式
- 还是不生效（同样的函数作用域问题）

#### V10.30.0 - 物理模式函数作用域修复版 ⭐
- **核心功能**：物理模式终于生效！
- 找到问题根源：togglePhysicsMode函数需要暴露到全局作用域
- 实现"拖动一个节点，它碰到其他节点就把其他节点撞开，被撞开的节点又撞到别的节点，产生连锁反应"的物理效果
- 用户确认"这不就生效了吗？我们之前的所有问题都解决了"

#### V10.31.0 - 全图模式优化版 ⭐
- **核心功能**：全图模式优化
- 后端布局参数自适应（节点≤100用k=2.5/迭代300，100-300用k=3.0/迭代500，>300用k=4.0/迭代800）
- 分层半径也自适应
- 前端防重叠后处理自适应（节点≤100迭代80/间距25，100-300迭代120/间距35，>300迭代200/间距50）
- 全图模式生成后延迟1.5秒再做一次视图适应

#### V10.32.0 - 渲染性能优化版 ⭐
- **核心功能**：渲染性能优化
- 解决"节点到1000多个的时候，移动图明显缓慢了"的问题
- Cytoscape.js加5个性能配置（hideEdgesOnViewport、hideLabelsOnViewport、textureOnViewport、motionBlur、motionBlurOpacity）
- 拖动/缩放时隐藏边和标签，用静态纹理代替实时重绘
- 自动性能模式：根据节点数量动态调整边的样式
- ≤200透明度0.7/宽度2px，200-500透明度0.5/宽度1.5px，>500透明度0.3/宽度1px

---

### 📖 单词解释面板阶段（V10.33 - V10.36）

这个阶段主要实现底部单词解释面板功能。

#### V10.33.0 - 单词解释弹窗版
- 最初做成弹窗式模态框，搜索后自动弹出
- 后被底部面板方案替代

#### V10.34.0 - 底部单词解释面板版 ⭐
- **核心功能**：底部单词解释面板
- 改成底部可折叠解释面板，左右分栏
- 左侧：定义+例句
- 右侧：一级关系词+词源
- 搜索后自动加载
- 面板头部点击可折叠/展开

#### V10.35.0 - 可拖拽调整高度版
- 加可拖拽调整高度功能
- 最初用专门的拖拽手柄（⇕图标）

#### V10.36.0 - 整个头部可拖拽版 ⭐
- **核心功能**：整个头部都可拖拽
- 去掉专门的拖拽手柄，改成鼠标拖动蓝色头部的任何地方都能上下拉动
- 用5px移动阈值区分点击（折叠）和拖拽（调整高度）
- 折叠按钮（▼）独立，点击只触发折叠

---

### 🎁 功能增强阶段（V10.37 - V10.41.0）

这个阶段主要做各种琐碎功能的增强。

#### V10.37.0 - 导出功能 + 搜索历史版 ⭐
- **核心功能**：导出功能 + 搜索历史
- 导出PNG图片（2倍分辨率，白色背景）
- 导出JSON数据（节点和边的完整信息）
- 搜索历史记录（最近20个单词，点击快速搜索，自动去重）
- 历史记录保存在浏览器本地（localStorage）

#### V10.38.0 - 详情面板增强版
- 右侧详情面板加上例句显示（最多5条）
- 定义从5条增加到8条

#### V10.39.0 - 关系词颜色分类版 ⭐
- **核心功能**：关系词颜色分类
- 底部解释面板的"一级关系词"部分，按照图谱节点颜色分类
- 11种关系类型各有对应颜色（派生词蓝色、同义词橙色、反义词粉色等）
- 分类标题前面有颜色圆点
- 关系词标签有浅色背景，悬停高亮
- 颜色和图谱完全一致，形成统一的视觉语言

#### V10.40.0 - 定义例句样式优化版
- 定义改成橘黄色加粗（暖色，醒目突出）
- 例句改成黑色小字体加粗（比定义小一号，低调但清晰）
- 定义左边的竖线也改成橘黄色
- 去掉例句的斜体

#### V10.41.0 - 关系词展开/收起版 ⭐
- **核心功能**：关系词展开/收起
- 每个关系分类默认只显示前15个
- 超过15个的显示"▼ 展开全部（还有 X 个）"按钮
- 点击展开显示全部，再点击收起
- 保持界面简洁，需要时可查看全部

---

### 🧬 V11.0 - 多源联合检索架构版 ⭐⭐⭐

**核心变更：从单库架构升级为多源联合检索架构**

#### 1. 架构调整
- 取消「多源数据合并进单一主库」，改为**多源联合检索**：各数据源独立存储、独立分类槽，一次查询联合返回
- 保留源级 provenance：每条关系带 `sources`（命中的数据源列表）+ `refs`（各源原始引用，含行号/tags/schema），每条分类槽带 `source` 列
- 关系级去重：同一 `(word, target, relation_type)` 被多源命中时合并为一行并保留全部来源（实测跨源重合占 4.66%，无信息丢失）

#### 2. 新增三套形态学数据库
| 数据源 | 内容 | 规模 |
|---|---|---|
| Wiktionary（kaikki） | 形态学三分类槽（屈折 / 派生 / 形态音位）+ 语义关系 | 149 万词、172 万条关系 |
| UniMorph（新增） | 屈折形态，含 schema 级标签（如 `V;PRS;3;SG`） | 192,829 条关系 |
| MorphoLex（新增） | 词素切分 + 形态音位学（词素数 nmorph / PRS 签名） | 68,617 词、106,452 条关系 |
| WordNet | 语义关系（上下位 / 同义 / 反义 / 相关 / 派生） | 155,287 词、110 万条关系 |
| Etymology DB | 词源关系 + 词素类型 + 语言链 | 474,228 词、173 万条关系 |

#### 3. 数据库规模
- 单词：**2,380,743** 行（kaikki 149.3万 / etymology_db 47.4万 / unimorph 19.0万 / wordnet 15.5万 / morpholex 6.9万）
- 关系：**4,639,059** 条
- 分类槽：**4,855,128** 条（extra 附加标签覆盖率：unimorph / morpholex / wordnet / etymology_db 100%，kaikki 60.3%）
- 数据库文件：约 **4GB**（`data/unified_db/vocabulary.db`，4058 MB，构建耗时 536.2 秒）
- 索引文件：正向 1.56GB / 倒排 1.57GB / 分类 370MB / 位图 85MB

#### 4. 接口与前端
- `query_relations_by_source()` 新增透出 `refs`（各源原始引用：行号 / tags / schema）与 `extra`（分类槽附加标签：tags / pos / morpheme_type / prs_signature / language 等）
- 前端关系面板新增筛选：按「数据源 / 分类槽 / 标签」多选过滤，并支持「按关系类型 ↔ 按数据源分组」视图切换
- 版本号集中管理：后端 `web_api.py` 的 `API_VERSION` + `/api/stats` 返回 `version`/`architecture`；前端 `app.js` 的 `APP_VERSION` + 页面徽标绑定

---

### 🧬 V11.1 - 关系过滤侧栏 + 本地 Ollama 接入版 ⭐⭐⭐

**核心变更：让用户更直接地控制「看哪个源的哪种关系」+ 让 AI 完全本地化**

#### 1. 前端：关系过滤侧栏（始终可见）
- 在左侧单词详情顶部新增 `🔍 关系过滤` 侧栏，两组筛选：
  - **数据源**：固定显示五个 `kaikki / wordnet / etymology_db / unimorph / morpholex`，每个显示该源在当前单词下的关系数（0 也能显示，灰色不可点）
  - **分类槽**：按四级路径（`数据源 / 大类 / 子类 / 细节`）展示，多选 chip
- 组合关系：数据源与分类槽之间是 **AND**（分类槽列表只显示当前选中源下的项），同一组内是 OR
- 复用 V11.0 的 `sourceFilter` / `slotFilter` / `filteredRelationItems` 状态，下方关系视图（按类型 / 按数据源）实时联动
- 新增 `allSources` 常量（5 项固定顺序）+ `sidebarSlotOptions` computed

#### 2. 后端：AI 问答切换到本地 Ollama
- `ai_helper.py` 的 `call_qwen_api` / `translate` 从「通义千问 DashScope API」改为「本地 Ollama `POST /api/chat`」
- 默认模型 `qwen-turbo` → `qwen2.5`，默认地址 `http://localhost:11434`
- 启动不再需要 `--api-key`；新增 `--ollama-url` / `--ai-model`（默认 `qwen2.5`）命令行参数
- 优雅降级：Ollama 未启动时，`/api/ask` / 翻译接口返回明确中文错误（`无法连接 Ollama 服务（http://localhost:11434）。请确认 Ollama 已启动：ollama serve`），不抛异常
- `/api/ai/status` 新增 `backend: 'ollama'` 与 `ollama_base` 字段

#### 3. 启动要求
- 本地需运行 `ollama serve`，并执行 `ollama pull qwen2.5`（首次）
- 可选：通过 `--ollama-url http://your-host:11434` 指向其他机器的 Ollama

---

### 🧬 V11.2 - AI 引用 + 构词法 + 分类槽折叠版 ⭐⭐

**核心变更：让 AI 回答可追溯 + 让长关系列表可折叠**

#### 1. AI 回答：引用来源（citations）
- `ai_helper.ask()` 新增 `_build_citations()`：从查询到的 `word_infos` 中按 `(源, 分类槽, 单词, 目标词, 关系类型)` 去重提炼，每类最多 5 条、总上限 20 条，编号 `[1]..[n]`
- `_inject_citations()` 在上下文开头注入 V11.2 引用规则，**强制要求 LLM 用 `[n]` 形式引用数据库数据**，并在文末写出 `## 引用来源` 章节
- `_append_references_section()`：若 LLM 没写引用来源段（兜底），后端用确定性数据补上
- 响应体新增 `citations: [{index, source, slot, word, target, relation_type}, ...]`，供前端结构化渲染

#### 2. AI 回答：构词法分析（morphology）
- 新增 `_build_morphology_summary()`：从 `words.morphemes_by_source['morpholex']` 取词素切分，从 `etymology_detail_by_source['morpholex']` 取 nmorph / prs_signature；用 `variant_rules` 识别前缀-后缀；剥离后剩余为 root
- 响应体新增 `morphology: {items: [{word, prefix, root, suffix, morphemes, nmorph, prs_signature, prefix_slot, suffix_slot, matched_slots_count, used_heuristic_fallback}]}`
- 上下文注入「构词法数据」段，要求 LLM 在回答中包含「构词法分析」小节（前缀-词根-后缀 + 词素切分）
- **兜底**：`data/variant_rules/variant_rules.json` 文件不存在（V11.0 遗留），`identify_morphology_slots()` 恒返回 0 条。
  因此加了一组常见英文前后缀启发式（`_COMMON_EN_PREFIXES` / `_COMMON_EN_SUFFIXES`），
  仅当 variant_rules 完全没匹配时启用，结果标记 `used_heuristic_fallback: true`。
  例：`eats` → `root=eat, suffix=s`；`happy` → `morphemes=[happy], nmorph=1, prs=0,1,0`。

#### 3. 前端：关系词按大类折叠（默认视图）
- 关系词新增「按大类」视图，**作为 V11.2 默认视图**：把 `slot` 的二级/三级层级聚合成 `大类 → 子类 → 关系词` 的树状结构
- 默认只显示大类；点击大类展开看子类（子类也可点击展开），最终显示关系词
- 视图切换按钮现支持三态循环：📂 按大类（默认）→ 🗂 按类型 → 📚 按数据源
- 单子类的大类直接显示关系词（中间层自动隐藏）
- 新增计算属性：`relationsByCategory`、`expandedCategories`、`viewModeLabel`；新增方法 `toggleCategory(cat)` / `toggleSubCategory(cat, sub)`

#### 4. 顺带修复：V11.0 遗留的 schema 不匹配（bug）
- `query_word_info()` 仍在用 V10 列名（`target_word` / `source` / `category` / `sub_category`），
  而 V11.0 的 `relations` 表是 `target` + `sources`(JSON 数组) + `refs`(JSON 数组)、无 category 列；
  `words` 表也从单源单行变成每源一行（`source` / `pos_list` / `morphemes` / `etymology_text`）。
  结果是 AI 拿到的关系全是空 source/空 target，词素数据也读不到。
- 改为：遍历所有源行合并 metadata（`morphemes_by_source` / `etymology_detail_by_source`）、
  解析 `sources`/`refs` JSON 数组并把每个源拆成独立关系条目、`slot` 用 `源 / relation_type` 兜底、
  兼容旧字段名 `pos` / `etymology` / `phonetics`（映射到 `pos_list` / `etymology_text` / `pronunciation`）
- 修复后 `eats` 的 citations 从「4 条空 source」变成「6 条带 wordnet/unimorph/morpholex」

#### 5. 兼容性
- 旧的 `citations: []` 字段名沿用，但内容从 0 项升到 1-20 项；旧前端不读该字段，无破坏
- 旧的 `morphology: null` 兜底（无 morpholex/variant_rules 数据时），不报错
- 视图切换对历史词/已展开状态无影响（仅是显示方式改变）
- 已知限制：`## 引用来源` 段由后端兜底保证必然存在；但正文内联 `[n]` 标记依赖 qwen2.5 遵循指令，
  实测构词法类问题会用（如 `[2]` `[4]` `[5]` `[6]`），定义类问题有时不用

---

### 🧬 V11.3 - 释义默认双语 + 例句默认折叠版 ⭐⭐

**核心变更：释义不用点按钮就有中文；例句默认只露 2 条**

#### 1. 释义默认双语（英文 + 中文并排）
- `showBilingual` 默认值从 `false` 改为 `true` —— 打开单词详情就是双语，不再需要点「🌐 双语」按钮
- 搜索回调里自动触发翻译：`resetDetailTranslation()` 清空上一个词的缓存，`translateDetailContent()` 立即翻译
- 释义模板改为「英文 + 中文**并排**」：`.def-text`（英文）和 `.def-translation`（中文）同为 `.def-body` 里的 inline 元素，
  中文以浅绿底色紧跟英文排版（不再是独占一行的方块），翻译未返回时显示灰色斜体「翻译中…」
- 释义翻译条数上限 `DEF_TRANSLATE_LIMIT = 5`，与释义区显示的 5 条对齐
- 「🌐 双语」按钮保留，作用变为**关闭**中文（默认已开）

#### 2. 例句默认折叠
- 新增 `examplesExpanded`（默认 `false`）+ `EXAMPLES_PREVIEW_COUNT = 2`：例句区默认只显示前 2 条
- 新增计算属性 `visibleExamples`（当前应显示的例句）、`hiddenExamplesCount`（被折叠的条数）
- 例句标题行右侧加「展开全部例句 ▼ / 收起例句 ▲」按钮（`toggleExamples()`）
- 底部「还有 N 条例句...点击展开」可点击（`v-if="!examplesExpanded && hiddenExamplesCount > 0"`）
- **按需翻译**：折叠时只翻可见的 2 条；点展开后才补翻剩余例句（`EX_TRANSLATE_LIMIT = 20`），
  避免一进页面就打十几个 `/api/translate`（每次都要过一遍 Ollama）

#### 3. 权重与状态复位
- 换词时 `resetDetailTranslation()` 同时复位 `examplesExpanded = false`，新词进来例句是收起的
- 翻译请求带缓存判断（`if (!translatedExamples.value[exKey])`），已翻过的不会重复请求

#### 4. 顺带修复：V11.1 遗留的 AI 翻译从未生效（bug）
- `api_translate()` 的守卫是 `if AI_HELPER is not None and AI_HELPER.api_key:`。
  V11.1 把后端从通义千问切到本地 Ollama 后**不再需要 api_key**，这个条件因此**恒为 False**，
  AI 翻译从未被调用，一直静默退回下面那个只有几十个单词的迷你词典 ——
  单词 `happy` 能翻（词典里有），但**释义和例句是句子，原样返回英文**。
- 改为 `if AI_HELPER is not None:`（与 `/api/ask` 一致）。修复后所有翻译走 `source=ai_qwen, model=qwen2.5`
- 同时优化 en→zh 的翻译 prompt：词典释义常是语法说明（如 `third-person singular simple present
  indicative of eat`），原 prompt 下 qwen2.5 只回一个词 `eat`；
  新 prompt 明确要求「把整个说明完整翻译成中文」，现在返回「eat 的第三人称单数现在时陈述语气」

#### 5. 兼容性
- 旧字段 `showBilingual` / `getDefTranslation` / `getExampleTranslation` 全部保留
- 若某个词没有例句，例句区整体不渲染（`v-if="examplesList.length > 0"`），与旧行为一致
- 「🌐 双语」按钮行为反转（默认开→点击关），不影响其他交互
- 词典兜底仍在（AI 不可用时），不影响离线可用性

---

### 🧬 V11.4 - AI 深度分析基于数据库 + 图谱纯白版 ⭐⭐

**核心变更：AI 从"自由创作"收紧为"数据库检索结果的解释器"；图谱背景去掉点阵**

#### 1. AI 深度分析词汇——基于数据库内容
- **新增 `DEEP_ANALYSIS_RULE_V114` 深度分析总纲**（模块级常量），放在上下文**最前面**，
  优先级高于各问题类型的系统提示。6 条硬约束：
  1. 唯一事实来源 = 本次检索到的【单词数据】
  2. 禁止编造（释义/例句/搭配/同反义/词根词缀/词源故事/历史背景/凭常识的具体断言）
  3. **允许并鼓励深度分析**（对比释义、归纳搭配、梳理语义网络与构词规律、从词素切分推导结构），
     但每条结论必须可追溯到数据中的某一项
  4. 优先引用数据库原文，不改写
  5. 数据不足直说「数据库暂无该数据」，补充库外知识要标注「以下为AI通用知识，仅供参考」
  6. 先给结论再展开，不写客套话
- **补全传给 AI 的数据**（`build_context`）：
  - 新增「数据来源」行（kaikki / wordnet / morpholex / unimorph / etymology_db 等）
  - 释义上限 5 → **8** 条，并**标注数据库总数**（让模型知道全貌，而不是以为只有几条）
  - 例句上限 3 → **5** 条，同样标注总数
  - **新增「词素切分」段**（V11.4 重点）：从 `morphemes_by_source` 输出每个源的词素
    （如 `morpholex 词素：eat`），从 `etymology_detail_by_source` 输出
    词素数 `nmorph` / `PRS特征` / `切分` —— 此前这些数据**完全没有传给 AI**
- **新增动态【数据边界】/【关系边界】提示**（关键）：
  光说"不要编造"不够——实测 qwen2.5 仍会编造古英语词源（`eatan`）和不存在的同根词
  （`edible`/`overeat`/`reeat`…）。改为**逐词点名**：
  - 【数据边界】列出数据库**没有**提供哪些类别（释义/例句/词源文本/词素切分/相关关系），
    并声明"回答中不得出现这部分内容，也不要用通用知识补写"
  - 【关系边界】列出该词在库中**实际存在**的关系类型，声明"除此之外（派生词、同根词、
    词源关系、反义词等）数据库一概没有，不得编造"
- **收尾【请回答】指令**改写为指向总纲的版本
- 顺带修复 `build_context` 的变量遮蔽 bug：释义循环里 `pos = def_item.get('pos')`
  覆盖了外层的词性列表变量，改用 `d_pos`

**实测效果**（`eats 怎么构词的？`）：
- 修改前：出现"词根 eat 可追溯到古英语 `eatan`"、凭空列 10 个同根词 —— 库中均无
- 修改后：古英语说法消失；同根词改为"从提供的数据中没有直接找到同根词，但可以推测…"；
  每条结论都带 `[1]`–`[6]` 引用，文末 `## 引用来源` 完整

#### 2. 图谱背景去掉点阵
- `.graph-container` 的 `background-image: radial-gradient(...)` + `background-size: 20px 20px`
  点状图案移除，`background` 从 `#fafbfc` 改为纯白 `#ffffff`，并显式 `background-image: none`

#### 3. 已知限制
- qwen2.5 是本地小模型（7B 量级），**prompt 只能大幅减少、无法彻底消除编造**。
  实测仍会在被追问时给出"可以推测…"的软性发挥（如推测同根词 ate/eaten/edible）。
  若要彻底杜绝，需要换更大模型或在回答侧加事实校验后处理，V11.4 未做。
- 【数据边界】只在对应数据缺失时输出，数据齐全的词不会多出冗余提示

#### 4. 兼容性
- `DEEP_ANALYSIS_RULE_V114` 是新增常量，不影响其他模块
- 释义/例句上限提高只是把更多已有数据塞进 prompt，不改变数据结构
- 词素切分段仅在有数据时输出，无数据的词不会多出空行
- 图谱背景纯白纯样式变更，不影响 SVG 图元与交互

---

### 🧬 V11.5 - AI 回答严格性加强版 ⭐⭐

**核心变更：彻底堵死「用通用知识补位」的口子，数据库没有就直说没有**

#### 1. 背景：V11.4 留下的兜漏洞
V11.4 总纲第 5 条写的是：
> 只有在你明确标注「以下为AI通用知识，仅供参考」之后，才允许补充数据库之外的内容

小模型（qwen2.5）正是顺着这个口子继续编 —— 例如词源答"来自希腊语 `bios`/`logia`"，
只要补一句"以下为AI通用知识"就算"合规"。**用户明确要求堵死**。

#### 2. V11.5 的四条硬约束
新增 `DEEP_ANALYSIS_RULE_V115`（取代 `DEEP_ANALYSIS_RULE_V114`），8 条规则中核心 4 条：
1. **唯一事实来源** = 本次检索到的【单词数据】，除此之外你都不知道
2. **严禁推测**：禁止"据推测""可能""大概""应该是""或许""我想"这类措辞
3. **彻底禁止用通用知识补位**：不允许以「以下为AI通用知识」「补充说明」「一般来说」
   等**任何形式**做标记后再补充 —— **标注了也不行**，只要不在库里就一律不得输出
4. **数据缺失 / 问题无解的标准答复** = 「数据库中没有相关信息」，不要硬凑篇幅

同时**仍然允许**基于库内实际数据做分析、对比、归纳（这是"深度分析"的正确姿势），
但每条结论必须能追溯到数据中的某一项。

#### 3. 全量清扫其余兜底口子（关键，共 20+ 处）
只改总纲不够 —— 下面这些地方原本都在允许"据推测 / 通用知识补充"，V11.5 全部改掉：

| 位置 | 原表述 | V11.5 |
|---|---|---|
| Few Shot 约束5 | "不确定的内容标注'据推测'" + 示例"据推测可能来自拉丁语 possum" | 禁止推测，示例改为正/误对照 |
| Few Shot 约束6 错误4/5 | "不标注'据推测'" | "不直说数据库中没有相关信息" / "做推测性表述一律禁止" |
| Few Shot 第10条 | "词根数据不足…据推测可能是..." | "说明数据库中没有相关词根信息" |
| 词源故事 prompt 第10条 | "基于已知部分讲故事，标注'据推测'" | "直接说明数据库中没有相关词源信息" |
| 构词法 prompt 第10条 | 同上 | "直接说明数据库中没有相关形态学数据" |
| 辨析 prompt 第10条 | 同上 | "直接说明数据库中没有相关信息" |
| 记忆法 prompt 第9条 | 同上 | 同上 |
| 词义消歧 prompt 第10条 | 同上 | "直接说明数据库中没有相关定义" |
| 通用 prompt 第8条 | "诚实说明，并给出一般性建议" | "直接说明数据库中没有相关信息" |
| 【重要提醒】构词法 | "再基于你的通用知识分析，标注…仅供参考" | "直接说明数据库中没有相关信息" |
| 【重要提醒】词源 | "再基于你的通用知识讲述，标注…仅供参考" | 同上 |
| 【请回答】第4/5/6条 | "要补充库外知识时必须标注…" | 改不得推测、不得补位、整题无解直答 |
| `_inject_citations` 规则4 | "数据库数据 > 你的通用知识" | "只能使用数据库数据…不得以通用知识形式补充" |

#### 4. 兼容性
- `DEEP_ANALYSIS_RULE_V114` 重命名为 `DEEP_ANALYSIS_RULE_V115`，仅 `build_context` 一处引用
- Few Shot 示例的正/误对照保留原拉丁语 `possum` 作为**反面教材**，不再作为可模仿的输出
- 其余改动均为 prompt 文案，不涉及数据结构与接口

#### 5. 已知限制
- qwen2.5 是本地小模型，prompt 约束只能大幅减少、无法 100% 消除越界输出。
  若需彻底保证，需要换更大模型或在回答侧加"事实校验"后处理（V11.5 未做）。
-  stricter 约束的副作用：数据稀疏的词，回答会明显变短（大量"数据库中没有相关信息"），
  这是符合预期的取舍。

---

### 🧬 V11.6 - 构词法接入统一严格性 prompt + 详情页构词法面板 ⭐⭐

**两件事：P0 堵住 `/api/analyze_morphology` 的编造；P1 把现成接口接到前端**

#### P0：`analyze_morphology()` 接入 V11.5 严格性总纲

**问题**：查功能时发现 `/api/analyze_morphology` 一直在公开编造 ——
实测 `unhappiness` 返回"happy 来自古英语 `heofodcwide`""可追溯到拉丁语 `felix`"
"同分类槽单词 `unhappyly`"。根因是 `_build_morphology_prompt()` 自己拼了一套
**完全独立**的 prompt（构词法专家人设 + 约束1~6 + Few Shot 示例），
**从未包含** V11.5 的 `DEEP_ANALYSIS_RULE_V115`。

**改法**：删掉那套独立 prompt（约 238 行，含教模型"据推测可能来自拉丁语 possum"的 Few Shot），
改为**直接复用 `build_context`** —— 也就是 `/api/ask` 用的那一个：

```python
question = f"请分析 {word} 的构词法，基于数据库数据分析它的构词结构、词根词缀与词素切分。"
context = self.build_context(question, [word], [word_info] if word_info else [])
# 再把构词法特有的「分类槽 / 同分类槽单词」插到【请回答】之前
```

（问题里必须含"构词法"以命中 `detect_question_type` 的 morphology 分支）

从而自动获得：严格性总纲、构词法系统提示、完整单词数据（释义/例句/关系/**词素切分**/词源/数据来源）、
【数据边界】/【关系边界】、【重要提醒】、【请回答】。

**实测**（`unhappiness`，47s）：
- `heofodcwide` / `felix` / `unhappyly` 等编造内容**全部消失**
- 词素切分 `un + happy + ness` 正确来自 morpholex
- 结构分析（前缀 un- / 词根 happy / 后缀 -ness）有数据库依据

**残留问题（未解决）**：该词的词源文本数据库里其实有一句
`From unhappy + -ness or un- + happiness.`，因为 5 类数据齐全，【数据边界】**不会触发**，
模型就在这句话之上自行展开"happy 来自古英语 hap""-ness 源自古英语 nys"等细节。
属于模型能力问题（同 V11.5 已知限制），V11.6 未做进一步约束。

#### P1：详情页新增「🔬 构词法分析」面板

后端 `/api/analyze_morphology` 一直存在，但前端**从未调用**（V11.6 之前 13 个路由里有 4 个前端没接）。
现在补上面板：

- **位置**：词源之后、关系词之前
- **`api.js`**：新增 `analyzeMorphology(word)` → `POST /api/analyze_morphology`
- **`app.js`**：新增 `morphologyLoading / morphologyAnalysis / morphologySlots /
  morphologyError / morphologyTime` 状态 + `loadMorphologyAnalysis()` +
  `resetMorphologyAnalysis()`；并在 `resetDetailTranslation()` 里调用后者，
  保证换词时清空上一次结果
- **`index.html`**：面板含「开始分析 / 重新分析」按钮、加载 spinner、分类槽标签、
  分析正文，以及底部提示"🔒 本分析严格基于数据库检索到的词素切分、派生关系与分类槽数据"
- **`style.css`**：新增 `.morph-btn / .morph-loading / .morph-spinner / .morph-error /
  .morph-slots / .morph-slot-tag / .morph-analysis / .morph-note / .morph-idle`
- **默认不自动请求**：AI 分析要几十秒，改成用户点按钮才触发，避免每次搜索都卡住

#### 兼容性
- `_build_morphology_prompt` 签名不变，`analyze_morphology()` 返回结构不变
- 前端面板是新增 DOM，不影响既有面板
- 构词法分析默认不自动发起请求，不增加搜索时的后端负载

#### 明确推迟
- **P2 前端重新拆分 `app.js`**（3290 行单体）按用户要求**推迟**，不在 V11.6 做。
  要恢复模块化可从 `git show 34936a4:02_应用阶段代码/前后端集成工作区/vue/js/constants.js` 取回旧模块。

---

### 🧬 V11.7 - 前端模块化拆分（P2）⭐⭐

**把 3343 行的单体 `app.js` 重新拆成 9 个文件**

#### 背景：模块化是怎么丢的

Git 考证结果：

| 提交 | `vue/js/` 状态 |
|---|---|
| `34936a4` V10.50.20 | **9 个文件**（含 constants/utils/ai-module/speech-module/graph-module/morphology-module/vocab-module-v2），`app.js` 1732 行，**引用**全部 5 个模块工厂 |
| `260b18d` V10.104.22「完整项目结构（英文目录）」 | **只剩 2 个**（api.js + app.js）——重构时只搬了这俩，丢了 7 个 |
| V11.0 ~ V11.6 | 模块代码被逐个**内联**回 `app.js`，长到 3343 行 |

#### 关键判断：旧文件不能直接拿来用

从 `34936a4` 取回的 7 个文件是 **V10.50.20** 的产物，缺失 V11.1~V11.6 的全部功能
（Ollama 后端、数据源筛选侧栏、关系折叠、双语释义、构词法面板…）。
因此**只把它们当结构模板**，实际搬迁的是 `app.js` 里的**现有**代码。

#### 拆分策略（避免 TDZ 与声明顺序问题）

- **只搬函数定义**，所有 `var` 声明留在 `app.js` —— 不重排声明顺序，杜绝 TDZ 错误
- **模块统一在 `setup()` 末尾、`return` 之前创建**：
  - `app.js` → 模块：运行时才调用，届时别名已赋值 ✓
  - 模块 → `app.js`：创建时 `app.js` 的 var 已全部就位 ✓
- **ref / computed**：按引用解构（对象共享，安全）
- **普通可变变量**（`cy`、`nodeDepthMap`、`draggingNode` 等）：一律走 `ctx.xxx` 前缀，
  保证读写都同步（解构会导致模块内重新赋值对外不可见）
- 跨模块依赖：按 vocab → speech → ai → morphology → graph 顺序创建，后建的模块可复用先建模块的方法

#### 产物

| 文件 | 行数 | 内容 |
|---|---|---|
| `constants.js` | 67 | GRAPH_CONFIG / NODE_COLORS / EDGE_COLORS / REVIEW_INTERVALS / STAGE_CONFIG |
| `utils.js` | 75 | 10 个纯函数（日期、提取、颜色）—— 文件级全局，零依赖 |
| `api.js` | 102 | 接口封装（V11.6 新增 `analyzeMorphology`） |
| `vocab-module-v2.js` | 161 | 单词本 + 艾宾浩斯复习（12 个方法） |
| `speech-module.js` | 60 | 语音输入（3 个方法） |
| `ai-module.js` | 330 | AI 问答 + 音效（11 个方法） |
| `morphology-module.js` | 51 | 构词法分析（2 个方法） |
| `graph-module.js` | 1013 | 知识图谱（36 个方法） |
| `app.js` | **1468** | 主入口：响应式数据 + 计算属性 + 关系筛选 + 双语翻译 + 模块整合 |

`index.html` 引入顺序：constants → utils → api → 5 个模块 → app.js（主入口最后）

#### 过程中修掉的坑

1. **脚本误把已变全局的工具函数加上 `ctx.` 前缀** —— `extractWord` / `getNodeColor` /
   `REVIEW_INTERVALS` 等已搬进 utils/constants，不能走 ctx。已加白名单排除。
2. **`return` 未展开模块** —— 模板会丢失全部方法。已补 `...vocabModule` 等 5 个展开。
3. **app.js 剩余代码仍按原名调用已搬走的函数**（如 `handleSearch` 调 `renderGraph`）
   —— 已自动生成 5 个别名指向模块方法。
4. **`ai-module.js` 局部变量 `ctx` 遮蔽工厂参数** —— 音频代码里 `var ctx = initAudioContext()`
   是 AudioContext 别名，`createWhiteNoise(ctx, duration)` 的参数也叫 `ctx`。
   重命名时一度把参数误改成 `audioCtx` 而函数体仍用 `ctx`，造成未定义引用；
   已统一改为参数与函数体都用 `audioCtx`，消除遮蔽且行为不变。

#### 验证方式

- `node --check` 逐个校验 9 个 JS 文件语法（node 取自系统内 Adobe 自带 v22.17.1）
- **node 测试台真实执行**各模块工厂（Proxy ctx），确认返回方法数：vocab 12 / speech 3 /
  ai 11 / morphology 2 / graph 36，与预期一致
- 纯工具函数实测：`getTodayStr()`、`extractWord({target:"happy"})`、`getNodeColor("synonym")` 等
- 端到端 44 项：文件可访问、引入顺序、app.js 拆分结果、各模块内容、
  V11.6 功能未丢失（构词法面板 / 双语折叠 / 关系筛选）、后端接口正常

#### 拆分后修复：首次加载 `loadVocab is not a function`

浏览器实测暴露两个漏网问题（都是**语法检查查不出、只在运行时崩**的类型）：

**1. `loadVocab is not a function`**

根因不是"没暴露"——`vocab-module-v2.js` 正确返回了 `loadVocab`。
问题是**调用时机**：`loadVocab()` 是 setup **执行期间**的初始化调用（原 L267，
"初始化时加载单词本"），而别名 `var loadVocab = ctx.loadVocab;` 要等模块创建后才赋值。
`var` 提升让调用发生时 `loadVocab === undefined` → TypeError。

之前"别名策略"的隐含假设是**所有调用都发生在运行时**（setup 之后），
初始化调用不满足该假设。修法：把 `loadVocab();` 下移到模块创建之后，并加警示注释。

**2. `STAGE_CONFIG` 模板取不到**

模板 `v-for="(config, key) in STAGE_CONFIG"`（学习阶段下拉框）用到的常量，
被移到 `constants.js` 后从 return 里删掉了。Vue 模板只能访问 setup return 与内置全局，
访问不到自定义文件级全局。修法：在 return 里重新暴露 `STAGE_CONFIG` / `REVIEW_INTERVALS`。

**补充的验证手段（这次才补上的关键一环）**

上一版只做了"语法检查 + 工厂实例化"，**没有真正跑过 setup()**，所以这类
"调用早于定义"的问题全部漏掉。本次新增 node 测试台：用桩捕获 `Vue.createApp(options)`，
再手动调用 `options.setup()`，从而真实执行整条 setup 路径。

- 修复后：`setup()` 执行成功，暴露 182 个名字，`appVersion = V11.7`
- **反向验证**：故意把 `loadVocab()` 挪回模块创建之前，测试台精确报出
  `loadVocab is not a function at app.js:271`（与浏览器报错一致）——证明该测试确实有效，
  不是空跑。还原后复验通过。
- 全量 diff：V11.6 原始 return 的 159 个条目 vs V11.7 可用的 182 个 → **零缺失**

#### 兼容性
- 对外行为完全不变，纯内部重构
- 所有模块以 `window.createXxxModule` 暴露，加载期只定义不执行

#### 已知限制
- 无浏览器环境，未能做真实点击级 UI 冒烟测试（图谱渲染、语音输入等依赖浏览器 API）
- 建议人工在浏览器里过一遍：搜索单词 → 图谱渲染 → AI 问答 → 构词法分析 → 单词本

---

### 📈 V11.8 - 艾宾浩斯学习曲线可视化 ⭐⭐

**把「为什么间隔复习有效」画出来，并补齐单词本的操作闭环**

#### 背景

单词本（艾宾浩斯）此前只有功能、没有解释：用户看得见复习间隔，却看不见
「复习 vs 不复习」的差距有多大。V11.8 用一张 SVG 曲线把这件事讲清楚，同时
把 CodeBuddy 中断留下的半成品补全。

#### 新增：学习曲线（vocab-module-v2.js）

- 模型：`R(t) = 100 × exp(-t / S)`，t 单位=天，S=记忆强度（初始 1.2，每次成功复习翻倍）
- **不复习曲线**：连续采样 140 点，保持率指数衰减至趋近 0
- **间隔复习曲线**：按 `REVIEW_INTERVALS` 逐段衰减，每到复习点拉回 100%，并标出复习前的保持率
- X 轴用**对数刻度**（0/1/3/7/14/31 天），否则前几天的剧烈变化会被压成一条竖线
- 返回 `{ width/height, forgetPath, reviewPath, markers, gridY, gridX, intervals }`，模板直接绑定

#### 新增：单词复习进度

`getWordProgressList()` 返回每个单词的 `reviewCount / total / percent / mastered / due`，
未掌握的排前面，其次复习次数多的排前面。

#### 新增：单词本操作闭环

`toggleVocabBook(word, phonetic, meaning)` —— 不传参数时默认操作**当前查询词**，
音标取 `phoneticDisplay`、释义取首条 `definitionsList`；也可显式传参操作任意单词。
返回布尔值表示操作后是否在单词本中。

#### UI（index.html）

单词本新增 **📈 学习曲线** 子页：SVG 曲线 + 图例 + 复习间隔 chip + 原理说明 + 单词复习进度条。
样式集中在 `css/style.css` 末尾的 `V11.8` 区块（`.vocab-curve-panel`、`.curve-svg`、`.wp-*`）。

#### 修掉的坑

1. **`toggleVocabBook is not defined`（致命）** —— CodeBuddy 上一轮输出故障留下的半成品：
   `app.js` 里只加了引用与 return 导出，函数体根本没生成。setup 执行即 `ReferenceError`，
   整个前端白屏。已补齐实现。
2. **`getForgettingCurve` / `getWordProgressList` 是死代码** —— 函数写好了但没进模块的
   `return {}`，模板拿不到。已加入导出。
3. 曲线数据走 `computed`（`forgettingCurve` / `wordProgressList`），避免模板里重复计算。

#### 验证方式

- `node --check` 校验 `app.js`、`vocab-module-v2.js` 语法通过
- Python `ast.parse` 校验 `web_api.py` 语法通过
- 版本号同步：`app.js` `APP_VERSION = V11.8`、`web_api.py` `API_VERSION = V11.8`

#### 已知限制

- 无浏览器环境，曲线 SVG 未做真实渲染冒烟测试，建议人工切到「单词本 → 📈 学习曲线」过一遍
- 曲线是**理论模型**（指数衰减 + 强度翻倍），不是对真实记忆数据的拟合
---

### 📚 V11.9 - 单词本导入 txt 词表文件

- `parseWordList(text)`：解析独立成函数，导入与预览共用。支持空格 / 制表符 / 中英文逗号分隔、
  第二列音标、行号与项目符号前缀、`#` 与 `//` 注释、CRLF、大小写归一、行内去重
- 文件导入 UI：拖拽区 + 选择文件，支持 `.txt/.csv/.md/.tsv`，2MB 上限，读取后显示识别词数并可编辑
- **GBK 自动识别**：UTF-8 解码出现 `U+FFFD` 时用 `TextDecoder('gbk')` 重解，解决中文 Windows 记事本乱码

---

### 🗂️ V11.10 - 词表（Deck）：多学习计划

**动机**：不同阶段（周 / 月 / 年）需要不同的词表与词量，此前所有单词混在一个词袋里。

- 数据结构：`vocabDecks[id]` + 每个单词的 `deckId`
- `createDeck(name, source, planDays)`：按计划天数自动算 `wordsPerDay = ceil(total / planDays)` 与目标完成日
- `updateDeckPlan` / `renameDeck` / `deleteDeck(id, withWords)` / `getDeckList()`（含每表进度）
- 隔离：`getTodayNewWords` / `getTodayReviewWords` / `getWordProgressList` 均按 `activeDeckId` 过滤
- `getDailyQuota()`：选中词表时用词表配额，否则用全局档位
- UI：词表切换下拉、词表进度卡片（进度条 / 计划天数 / 待复习 / 改计划 / 重命名 / 删除）、
  导入时可选择"存为新词表"或"加入已有词表"

---

### ☁️ V11.11 - 单词本后端持久化

**动机**：单词本只存 localStorage，换设备 / 清缓存即全部丢失。

- 新增 `web_service/vocab_sync.py`（Flask Blueprint），独立 SQLite 库 `data/vocab_user.db`
  （`--user-db` 可改路径，设为 `off` 可关闭）
- 表：`vocab_users` / `vocab_decks` / `vocab_words` / `vocab_settings`
- 鉴权：用户名 + 口令（pbkdf2_hmac / sha256 加盐哈希，10 万轮），登录后发内存态 token（30 天），请求头 `X-Vocab-Token`
- 接口：`/api/vocab/auth/register`、`/auth/login`、`/logout`、`/state`（GET）、`/sync`（POST）、`/status`
- 同步策略：整表 upsert，单词以 word 为主键；拉取时服务端为准覆盖本地
- 前端 `js/vocab-sync.js`：启动时拉取、变更防抖 1.5s 上传、后端不可用降级为纯本地、401 自动清 token

---

### 🧠 V11.12 - SM-2 自适应间隔（替换固定间隔）

**动机**：`REVIEW_INTERVALS = [1,2,4,7,15]` 对所有单词一视同仁，是效率最大短板。

- 每个单词维护 `ef`（难度系数，初始 2.5，下限 1.3）/ `interval` / `repetition`
- 答对：`0次→1天`、`1次→6天`、之后 `interval × ef`；模糊：只给六成间隔；忘记：归零、明天重来
- 连续答对 5 次且间隔 ≥21 天判定掌握；间隔封顶 365 天
- `ensureSm2Fields()`：历史单词（只有 reviewCount）自动补字段，无需数据迁移
- `previewNextInterval()`：复习按钮直接显示"选这个选项下次多久后再来"
- 实测：一路记得 `1→6→16→45→131→365`；一路模糊 `1→4→5→6→7→8`（永不掌握）；忘记即归零

---

### 🎯 V11.13 - 主动回忆测验

**动机**：主动检索（把答案从脑子里拽出来）远强于被动再认（看着单词点"记得"）。

- 新增 `js/quiz-module.js`：`choice`（看单词 4 选 1，干扰项取自同词表）、`spell`（看释义拼写，大小写不敏感）
- 出题范围：今日待复习 → 今日新词 → 其余，单次最多 20 题，支持按词表隔离
- **与 SM-2 打通**：答对 → `markWordReviewed('good')`，答错 → `markWordReviewed('forgot')`
- `getQuizStats()`：正确率 / 用时 / 错题列表（可点击回查）
- UI：单词本「🎯 测验」子页（题型选择 / 进度条 / 选项对错高亮 / 成绩单）

---

### 📊 V11.14 - 学习报告

**动机**：背单词最难的是不知道自己学得怎么样，缺少反馈闭环。

- 新增 `js/report-module.js` —— `getStudyReport()`
- 总览：总词数 / 已掌握 / 学习中 / 今日待复习 / 连续天数
- 近 7 天趋势：按天汇总复习量与记得 / 模糊 / 忘记分布及正确率
- 难词 TOP10：`ef` 升序 + 答错次数降序，排除已掌握与未学过，可点击回查词
- 记忆强度分布：按 `interval` 分 6 档（未开始 / 很脆弱 / 初步记住 / 较稳固 / 牢固 / 已掌握）
- 词表进度预测：剩余未掌握 ÷ 每日配额 = 还需几天，预计完成日 vs 计划目标日，落后时提示天数
- 全部统计支持按当前词表切换范围

#### 修订（同日）

- **同步设置的合并语义修复**：`/api/vocab/sync` 原先把客户端上传的 `settings` 整块覆盖写入，
  客户端一旦带上空对象或不完整对象（例如新设备拉取失败后又触发了一次上传），
  服务端已有的配置会被静默清空。现改为与前端 `syncPull` 一致的「合并」语义：
  以服务端为底、客户端键值覆盖，上传空对象不再产生任何破坏。
  （`web_service/vocab_sync.py`，带单元验证：部分键 / 空对象两种载荷均已回归）

#### 本次后端回归测试（无浏览器）

用 Flask `test_client` 跑通整条链路：注册 → 登录 → 同步 → 拉取 → 覆盖同步 → 权限 → 登出。

| # | 用例 | 结果 |
|---|---|---|
| 1 | 注册 / 登录返回 token（43 字符） | ✅ |
| 2 | 重复注册 → 409「用户名已存在」 | ✅ |
| 3 | 错口令 → 401「用户名或密码错误」 | ✅ |
| 4 | 无 / 假 token 访问 `/state` → 401 | ✅ |
| 5 | 整表 upsert：2 词 → 3 词，字段原样回读 | ✅ |
| 6 | 后写覆盖：`ef` 2.5→1.4、`reviewCount` 3→9 生效 | ✅ |
| 7 | settings 合并：部分键 / 空对象均不破坏已有配置 | ✅ |
| 8 | 登出后旧 token 立即失效 → 401 | ✅ |

---

### 🌳 V11.15 - 词族学习路径（后端）

**动机**：词源数据里其实早就有完整的同根关系，但它藏在 460 万行的 `relations` 表里，
而且指向的是拉丁语/古希腊语的中间形态（`portō` / `portāre` / `portātor` / `portābilis`），
直接按字符串反查根本查不出词族 —— 用 `port` 反查只能得到 airport / carport / heliport
（"港口"这一族），而 import / export / transport / report 指向的是 `portō` / `portāre`，串不起来。

- 新增 `web_service/word_family.py`（约 440 行）：把各种屈折形态**归一到同一个词干**
  （`portō`/`portāre`/`portātor`/`portābilis`/`portus`/`portātiō` → 全部收敛到 `port`），
  建成一张小反查表，于是查 `portable` 能直接给出 `port` 家族的全部成员
- `stem_of()`：NFKD 归一 → 去组合附加符 → 小写 → 去掉 `*`/`-` → 只留 `[a-z]`
  → 按"最长优先"剥离拉丁语屈折后缀（`_MIN_STEM = 4`、`_MIN_KEEP = 3`）
- **两道决定性过滤**（把噪声从"满屏无关词"降到可用）：
  1. 共享词干必须是**成员词**的字面子串 —— 干掉 ford / firth / fjord / malta / part / posho
     （它们只共享 PIE `*per-`，不是真正的同族词）
  2. 共享词干还必须是**查询词**的字面子串 —— 干掉查 `dictionary` 时冒出来的 aria / arian / aries
  另加专有名词过滤（`pos_list` 含 `name` 的一律丢弃）
- 独立小库 `data/word_family.db`（派生数据，随时可删可重建），不往 4GB 主库里加东西；
  主库缺 `(target, relation_type)` 复合索引，按 target 反查要 2.9 秒全表扫，
  重建反查表后是毫秒级
- Blueprint `/api/word-family`：`/status`、`/<word>?limit=20`、`/<word>/roots`；
  索引没建时返回 503 + `hint`，属"优雅降级"而非报错
- 离线建索引：`python web_service/word_family.py --build`
  → 实测 **192,037 个词干 / 888,220 对关系 / 104.2 秒 / 52MB**
- 回归测试 `tests/test_word_family.py`（28 项，只测纯函数与过滤器，不重建索引，秒级跑完）

#### 同批修复：构词法规则文件一直没被加载

`morpheme_variant_rules.json`（78 条形态规则）实际放在 `rules/` 目录，
但 `web_api.py` 的候选路径列表里**漏了这一条**，只有 4 条别的位置 ——
所以 `load_variant_rules()` 从来没成功过，启动日志永远是「分类槽规则: 未找到」，
AI 构词法分析一直在"没有规则"的状态下工作。已把 `rules/` 放到候选列表首位。

> ⚠️ 这个修复直接引发了 V11.16 要修的 P1：规则文件终于被找到之后，
> `load_variant_rules()` 第一次真正执行，里面的 emoji `print()` 才第一次被触发。

---

### 🩹 V11.16 - 修复 P1「服务启动即崩」+ 启动验收测试

**症状**：按文档命令启动服务，进程**启动即崩**，日志尾部是
`UnicodeEncodeError: 'charmap' codec can't encode character '\u2705'`。

**根因**（三层，缺一不可）：

1. 本机 `locale.getpreferredencoding(False)` 是 **cp1252**，既编不出中文也编不出 emoji
2. Python 只有在 stdout 是**真实控制台**时才用 UTF-8；一旦输出被**重定向/走管道**
   （`python web_api.py > server.log`、VS Code 任务捕获输出、后台任务、CI、Docker），
   就退回 cp1252 且 `errors='strict'` → **任何一句 `print("中文")` 都会抛异常**
   （注意：受影响的不只是 emoji，中文同样会炸）
3. `ai_helper.load_variant_rules()` 的 `try/except` 里**两处 print 都带 emoji**：
   第一次报错被 `except` 捕获后，**异常处理器自己又抛了一次** ——
   完全没有降级路径，异常一路逃出 `__init__` → 逃出 `main()` → 服务死掉

> `logging` 会自己吞掉编码异常（只在 stderr 打一行 `--- Logging error ---`），
> 所以 `app.logger` 不会崩 —— 这也正是为什么 web_api 的日志一直"看起来正常"，
> 而问题只在 `ai_helper` 的裸 `print()` 上爆出来。

**修复**：

- 新增 `web_service/console_io.py`：把 stdout/stderr 显式设为 **UTF-8 + `errors='replace'`**
  - 控制台场景本来就是 UTF-8，行为完全不变
  - 重定向场景日志文件变成 UTF-8（中文可读 —— 服务日志本该如此）
  - 万一还有编不出的字符，退化成 `?`，**绝不再因为一个字符弄死进程**
- `web_api.py` / `ai_helper.py` / `word_family.py` 三个入口模块在 import 阶段各调用一次
  （约定：新增入口模块必须照抄这一行）
- `ai_helper.load_variant_rules()` 的两处 print 改用 `safe_print()` ——
  保证**异常处理分支自身永不抛出**，规则加载失败只降级为
  `variant_rules = None`（构词法退化为仅用数据库数据）

**为什么不直接让用户设 `PYTHONIOENCODING=utf-8`**：程序不应该依赖使用者 shell 的环境变量。
本机 shell 恰好已经设了这个变量，所以缺陷平时被掩盖，只有"以重定向方式启动服务"时才暴露 ——
换台机器、换个终端、交给 CI 就复发。

**新增两个测试**：

| 文件 | 内容 | 结果 |
|---|---|---|
| `tests/test_console_safety.py` | 6 项：环境有效性 / 真实崩溃路径 / 日志编码 / 降级路径 / safe_print 保险 / web_api 可导入 | 6 通过 |
| `tests/smoke_service_startup.py` | 真启动一次服务（stdout 指向真实文件 + 清掉 UTF-8 环境变量），校验 HTTP 就绪、进程存活、四条启动日志齐全、日志为合法 UTF-8 | 通过 |

> `test_console_safety.py` 的第一项是**环境有效性检查**：先证明"不加防护时确实会抛异常"，
> 否则这个测试就是假绿。（在 UTF-8 locale 的机器上该项自动 SKIP 并说明原因。）

**同批文档修正**：

- `AGENTS.md` §5 补上 `PYTHONIOENCODING=utf-8` 说明（两个 Python 回归脚本在 cp1252 机器上
  会因第一句中文 print 而假失败）
- `docs/HANDOFF.md` 的 T1 任务卡把 `--db` 路径改成可用的 `../data/unified_db/vocabulary.db`
  （cwd 是 `web_service`）

---

### 🌳 V11.17 - 词族学习路径（前端 UI）

**背景**：V11.15 已经把词族**后端**做完（`word_family.py` + `data/word_family.db`，
19.2 万词干 / 88.8 万对关系），但**前端一个入口都没有** —— 功能做完用户看不到，
等于没做。这一版把最后一段补上。

**新增 `frontend/vue_latest/js/family-module.js`**（约 250 行，工厂函数 `createFamilyModule`）：

| 能力 | 说明 |
|---|---|
| 查同族词 | 按共享词根反查，列出词根本身 + 同族词（音标 / 释义 / 共享词干） |
| 点词跳转 | 点任一同族词就地查询（复用 `searchWord` + `handleSearch`） |
| 一键加入词表 | 勾选后批量写入 `vocabWords`，**带上音标、释义与当前 deckId**（复用 `addToVocabBook`） |
| 显示更多 | 满 20 个时把窗口放大到 40 / 60 …（服务端上限 100） |

**界面位置**：放在**单词详情页的「构词法分析」下方**，作为兄弟面板。
理由：词族的价值在于"正在看这个词，顺手把它的一族都拿下"，
单独开一个标签页反而把上下文割断了。

**三个刻意的设计决定**：

1. **预选规则**：默认勾上"还不在单词本里"的词，已在单词本的不预选 ——
   这样"一键加入"既成立又**不会重复加词**（已在单词本的显示绿色 ✓）。
2. **降级规则**：先请求 `/api/word-family/status`，`ready=false` 时**只提示、不再发第二个请求**，
   并给出补救命令。词族索引是可重建的派生物，没建不该让界面崩，也不该拿 503 砸用户。
   （`tests/verify_frontend_headless.js` 第 11.3 节用**请求计数**把这条钉死了。）
3. **换词即清空**：`handleSearch` → `resetDetailTranslation()` 里挂上 `resetWordFamily()`。
   上一个词的词族留在界面上比空着更糟。

**模块依赖**：`family-module.js` 必须排在 `<script>` 序列的**最后一位**（app.js 之前）——
它在创建时要取 `vocab-module-v2` 的 `addToVocabBook` / `isInVocabBook`
和 `ai-module` 的 `switchTab`。`app.js` 只动了三处：声明 ref、合并进 `ctx`、展开进 `return`，
**没有业务逻辑**（遵守"不要把新功能写进 app.js"）。

**回归**：`tests/verify_frontend_headless.js` 加了第 11 节（11.1～11.6），
用可控的 `fetch` 桩把服务端三种状态都演了一遍：正常 / 索引未建 / 查询途中 503。
暴露给模板的名字从 246 涨到 **266**。exit 0。

> 11.6 钉的是一个**真踩到的坑**：索引状态 Promise 被缓存后，503 分支若不把缓存清掉，
> 界面上「重新检查」按钮会拿到当年那个已 resolve 成 `true` 的旧 Promise —— 按了等于没按。
> 修法是在 503 分支里 `_statusPromise = null`；测试用**请求计数**验证按钮真的重查了后端
> （撤掉修复后该用例会失败，已验证不是假绿）。

> ⚠️ **发现文档与代码不符（已改文档）**：HANDOFF 的 T6 卡片把接口返回写成扁平的
> `{word, roots, members}`，实际是 `{ok: true, data: {...}}` 包装；未建索引时返回
> **503**（不是 200）。按 ARCHITECTURE §6「以代码为准并立刻改文档」已订正卡片。

---

### 🌡️ V11.38 - 极性 / 语义韵：先推翻自己上一轮的覆盖率，再谈「搭配词是褒是贬」

**为什么做这一版**：V11.36 的搭配面板只回答了半个问题 ——「谁跟谁一起出现」，没回答
「一起出现的词偏褒还是偏贬」。后者在语言学上叫**语义韵**（semantic prosody）：
`cause` 偏向坏结果、`provide` 偏向好结果。它是 `docs/EXTERNAL_DATA_SOURCES.md` 的第 2 步
（SentiWordNet），同时也正是 `docs/RELATION_ROADMAP.md` T10 的第 6 项 —— 同一件活。

**开工第一件事是量自己上一轮写的覆盖率，三个数全部虚高**（连续第六次「文档数字不准」，
这次错的是自己写的调研文档）：

| 口径 | 实词搭配词覆盖 | 按共现次数 | 能算语义韵的 target |
|---|---|---|---|
| 「词典里有这个条目就算覆盖」（上一轮写的） | 7,276 / 10,489 = **69.37%** | 85.60% | 7,564 = 94.82% |
| 「查到了，但它没告诉你任何褒贬」→ **有非零极性** | 3,841 = **36.62%** | 54.01% | 6,421 = 80.49% |
| 再加「≥25% 的义项有极性」→ **最终采用** | 3,130 = **29.84%** | **33.66%** | 5,362 = **67.22%** |

根因一句话：**76.33% 的 synset 是纯客观的**（`Pos=Neg=0`）。
「查到了」和「它告诉了你褒贬」是两件事，旧口径把前者当成了后者。

**先把源文件的形状量清**（`data/sources/SentiWordNet_3.0.0.txt`，13,590,743 B，
sha256 `4fc9b253…`）：

- **117,686 物理行** = 26 条注释 + **117,659 条数据行**；6 列全 tab 分隔，gloss 里没有多余 tab；
  ID 全 8 位，`(POS, ID)` 无重复。
- **坏行只有 1 条**：文件末尾 `\t\t\t\t#\t`（6 列但 `Pos/Neg` 为空）。
  上一轮的 `measure_polarity_coverage.py` 用 `try/except ValueError` **把它静默吞了** ——
  现在构建脚本数出来写进 `meta.bad_lines`。
- POS 只有 **4 种**：`n` 82,115 / `a` 18,156 / `v` 13,767 / `r` 3,621。
  **没有 `s`（satellite adjective）** —— WordNet 的卫星形容词并进了 `a`。
- 纯客观 synset **89,805 = 76.33%**；有极性 27,854 = 23.67%。
- `term` 总 **206,941** → 去重（去 `#N`）**147,306 个词形**，其中
  **多词表达 68,082 = 43.57%**（`ready_to_hand` / `out_of_reach`）+ **含数字 634**
  （`2-dimensional`、纯数字 `0`..`9`），两者重叠 279 → **不可用 68,437**；
  剩 **82,810 个单单词词形**。

**三个聚合决定，每个都是量出来的（不是拍脑袋）**：

1. **只用非零义项**。全平均会把 `kill` 稀释成 **+0.000**（只算非零义项是 **-0.238**）——
   把 76.33% 的客观义项算进平均，等于**用 0 冒充「中性」**，比不显示更糟。
2. **按义项序号 `1/N` 加权**（`#1` 权重 1.0、`#2` 0.5 …）。与等权相比平均绝对差只有 0.0040，
   但差 >0.1 的词形 **1,430** 个、**极性方向翻面 1,136** 个 —— 不是可以忽略的差别。
3. **`share = n_polar / n_senses` 当可用性门槛（0.25）**。`bank` 18 个义项里只有 1 个有极性
   （share 0.056）→ **`polarity = null`**，不给出那个 +0.375。门槛只在 `build_polarity.py` 里
   定义一次，并写进 `meta` 供查询层与守卫读。

**改法**：

- 新建 `data_processing/build_polarity.py`（321 行，默认干跑、`--apply` 才写）→
  独立小库 **`data/polarity.db`**（1,826,816 B）：
  `word_polarity` **29,721** 行（正 13,952 / 负 15,600 / 恰为 0 的 169）/
  `objective_word` **53,089** 行（词典收录、义项全客观）/ `meta` **20** 条。
  两表**互斥且并集完整**（29,721 + 53,089 = 82,810 = 全部单单词词形）。
  **与主库无 JOIN**（键是词形文本）。先写 `.tmp` 再 `os.replace`。
- 新建查询层 **`web_service/polarity.py`**（331 行，只读）：单查 / 批量 / 聚合**共用同一条
  查询路径** `_batch_rows`（分块 900 条，防 SQLite 999 变量上限）；三个门槛从 `meta` 读，
  **缺键直接报错、不猜默认值**。
- **不新开接口**：字段挂在 `/api/word/<w>/collocations` 上 —— 每条实词搭配带
  `polarity` / `polarity_reason` / `polarity_share` / `polarity_senses`，顶层多一个 `prosody`。
  另加启动参数 `--polarity-db`（`off` 可关闭）。
- `web_service/collocation.py` 加 `include_all=True`：语义韵必须用**全量**实词搭配算
  （拿 `limit` 8 条算出来的是「第一屏 8 个词的倾向」），但 `CONTENT_MIN_PMI` / `CONTENT_POS`
  判据**仍然只有一份**；`all_content` 是内部用，接口层 `pop` 掉**不下发**。
- 前端 `collocation-module.js` 147 → **290** 行：实词 chip 带**六档极性标记**
  （`pol-pos` / `pol-neg` / `pol-mid` / `pol-none` / `pol-thin` / 未收录；**介词·小品词组不标**
  —— 它们本来没褒贬，标出来是噪音）+ 整块「搭配倾向」（分数 + 档位 + 证据量 + 主导词 chips +
  四种未计入计数）。**11 个新名字通过已有的模块展开，不写进 `app.js`**。
- 无头回归新增第 **26** 节（10 条断言）。

**四条不许含糊的边界**（全进了守卫）：

1. **`usable:false` 时分数是 `null`，不许给 `0`**。`0` 在语义韵里是一个有意义的值
   （「确实中性」），用 `0` 冒充「证据不足」等于用 0 当挡箭牌。前端同理：
   `collocProsodyText` 在不可用时**返回空串**。
2. **分母是「有极性的次数」而不是「总次数」**（否则未标注的搭配词会被当成极性 0 参与平均，
   这正是 `kill` 被稀释的机制）；证据代表性另由 `evidence_share` 表达，两个数一起给。
3. **分数必须自带解释**：`drivers` 是按 `|极性 × 次数|` 排过的主导词，界面必须显示。
   **`bad` 的语义韵 ≈ +0.027** —— 它明明是贬义词，因为它最高频的搭配是 **`good`（12 次，+0.649）**，
   `good or bad` 对举。`enemy` +0.032、`sad` +0.249 同理。换词性组救不了
   （G1 现状 11/14、G2 排副词 9/12、G3 排专名 11/14、G4 只形+动 10/11）。
   所以界面必须写「**不是这个词自己的褒贬**」。
4. **五种状态不许合并**（合并就是把「没查」说成「中性」）：`ok` / `low-share`
   （`polarity` 为 `null` 但保留 `polarity_raw`）/ `objective`（`people` / `table` / `chair`）/
   `not-found`（`zzznotaword`，以及 **WordNet 根本不收的闭类词** `the` / `of` / `to` / `and`）/
   `db-missing`。为了分清 `objective` 与 `not-found` 才多建 `objective_word` 表。

**双门槛（次数 + 占比）缺一不可**：`goodness` **-0.833**（唯一搭档 `badness`×3）、
`shock` **+0.850**（唯一搭档 `mild`×2）、`fake` +0.775（`therapeutic`）——
数学没错，但那是**一个搭配词**，不是语义韵。门槛 `prosody_min_tokens = 10` 且
`prosody_min_share = 0.15`，写进 `meta`、代码里不写第二份。

**已知未修 / 边界**：

1. SentiWordNet 是 **2007 年的 WordNet 3.0**，与 OEWN 2025 **按 offset 只中 0.005%**
   （按「词 + 义项序号」才中 80.48%）→ **故意不做 synset 对齐**，极性只按词形聚合。
   这意味着「同一个词形跨多个 POS」时会被合并（跨 POS 的词形 7,399 = 5.02%）。
2. 语义韵**不含 PMI 加权**（只按共现次数），所以高频虚词搭配的影响偏大。
3. 闭类词永远 `not-found` —— 这是**数据事实不是缺陷**（WordNet 不收 `the` / `of`）。
4. 多词表达 43.57%（`ready_to_hand`）**不入库只报数**。
5. 客观义项占比 76.33% 是这份词典的属性，不是本项目的问题 —— 也因此**按词平摊后覆盖率必然低**。

**一个方法论教训（已进 AGENTS §6）**：「独立复算」**不许调用被测函数**。
假绿检验的 D 项（语义韵分母换成总次数）第一轮 MISS，因为守卫的「独立复算」也是调
`compute_prosody` 再算一遍 —— 分母改坏了两边一起变、永远相等，**等于拿它自证**。
改成守卫自己 `sqlite3` 查库自己算才抓住。

- 版本：`APP_VERSION` → **V11.38**；**`API_VERSION` V11.37 → V11.38**
  （新查询层 + `include_all` + 接口新字段 + `--polarity-db` 参数，`web_service/` 连续第五次真改）。
- 验证：`check_polarity.py` **170 项断言**（6 节，§3 用真英语事实当判据、§4 带**判据自检**——
  两个内存库证明 `bad_polarity_rows` 不空转）、假绿检验 **13/13**
  （含 1 项反向约束 + **4 项数据侧**）、无头回归 **26 节**（新增第 26 节，
  **422 个名字** / 149 项关键接口）、ctx 契约通过（依赖点 **46** / hub **160** 不变）、
  回归 7 项全绿。
- **主库 `vocabulary.db` 与 `word_family.db` / `collocations.db` / `ecdict.db` 一条没动**；
  新建 `data/polarity.db`（`data/` 已 gitignore）。

---

### 📚 V11.37 - ECDICT 补充库：三个前提里有两个是错的

**为什么做这一版**：上一版（V11.36）之后停下来做了一次「外部数据源调研」
（`docs/EXTERNAL_DATA_SOURCES.md`），把自家缺口量了一遍 —— 音标只有 **5.88%**
（139,948 / 238 万行）、**一张屈折表都没有**（搜 `went` 落不到 `go`）、中文释义完全依赖
在线翻译接口（503 时整块空白）、没有任何难度分层。按调研给出的顺序，第 1 步接 **ECDICT**
（MIT / 770,611 条）—— 一块数据同时补这四个缺口。

**开工第一件事仍然是量前提，结果三个前提里两个被推翻**：

| 我原来以为 | 实测 | 后果 |
|---|---|---|
| `exchange` 能解出 **196,391 条边** | **81,177 条**。196,391 里含 58,625 个 `0:` 与 58,625 个 `1:` —— 那是**元数据**（`0:原形 / 1:这个变形属于什么类型`），不是边 | 按 196,391 建表，边表会**大一倍多**，`go → went` 存两遍 |
| `1:` 的值是**单一类型** | 是**单字母类型码的拼接串**：13 种取值，`pd`/`dp`（过去式+过去分词同形，如 `cut`）、`s3`/`3s`（复数+三单同形）、`s3d`、`ip` 共 **12,006 条是复合码** | 不拆成单类型就与原形侧的 `d:`/`p:` 边对不上，去重失效 → **多出 11,416 条假边** |
| ECDICT 音标是**纯 ASCII 记法** | **混排记法**：69.59% 含 IPA 字符（`ə`/`ʊ`/`ɑ`/`ɡ`），28.28% 全 ASCII，但重音一律 `'`、长音一律 `:` | 说「ASCII 记法」是错的；正确说法是「英式混排记法，与主库 IPA 不是一套」 |

**改法**：

- 新建 `data_processing/build_ecdict.py`（346 行，默认干跑、`--apply` 才写）→
  独立小库 **`data/ecdict.db`**（71.4 MB），三张表：
  `entries`（770,611 行）/ `inflections`（81,177 条边，`form` 上有索引供反查）/ `meta`（11 条）。
  **与主库无 JOIN**（键是词形文本，理由同 V11.36 搭配库的四问）。先写 `.tmp` 再 `os.replace`。
- 新建查询层 **`web_service/ecdict.py`**（240 行，只读）+ 新接口
  `GET /api/word/<w>/reference` + 启动参数 `--ecdict-db`（`off` 可关闭）。
  屈折类型（8 种）与考试标签（8 种）的中文映射**只此一处**，随结果下发。
- 前端新增第 **19** 个模块 `ecdict-module.js`（189 行）+「📚 词典补充」面板
  （音标 / 屈折 / 中文兜底 / 考试难度分层）；`app.js` 加 4 个 ref、在取词成功后
  `ctx.loadEcdict(word)`、切词时 `ctx.resetEcdict()`。
- 无头回归新增第 **25** 节（10 条断言）。

**三条不许含糊的边界**（全进了守卫）：

1. **音标不许冒充**。主库 `words.pronunciation` 是 **JSON 数组 + 真 IPA**（`/ˈdɪk.ʃə.nə.ɹi/`），
   ECDICT 是**英式混排记法**（`'dikʃәnәri`）。字段名分开（`phonetic` vs `words.pronunciation`）
   并下发 `phonetic_scheme`；`phonetic_raw:true` 标出 **23 条**未规范化的原始串
   （`'/ˈkə:rmədi:/'`、`'英 [bəˈruːk] 美 [...]'` —— 别的词典条目被整段抓进来）。
   **不清洗**：规则要覆盖「斜杠是真内容」的情况，越洗越容易改错，改为如实标出。
2. **排名不许当频次**。`bnc` / `frq` 是**排名**（越小越常见，源里截断在 50,000 / 47,062），
   列名就叫 `bnc_rank` / `frq_rank`，前端文案带 `#`（`#3,332`）。
   守卫里有一条专门断言 `entries` **不许出现 `count` / `freq` 列名**。
3. **查不到的要说清是哪一种**。三态分开：`db-missing`（库没建）/ `no-entry`（ECDICT 里没这个词）/
   `inflection-only`（只有屈折、没有正文条目，如 `abacuse` 是 `abacus` 的变形）。

**`dangling` 是故意保留的**：**1,260 个** `0:` 指针指向的原形不在 `entries` 里
（`abacuse` / `accustome` 这类古语条目）。不丢弃、不静默 —— 入库、写进 `meta`、
接口下发 `stats.dangling`、界面显示。

**已知未修 / 边界**：

1. ECDICT 的 `bnc` / `frq` 排名**本身准不准没有交叉验证**（只核了字段存在与非空率）。
2. `frq` 是「当代语料排名」，但**具体是哪个语料没标明**。
3. ECDICT 是作者多年**拼装**的（`cdict` + 网友贡献 + 爬虫抓的音标）。MIT 覆盖的是这份整理结果，
   **原始出处不可逐条追溯**。自用无碍；将来若要再分发数据，得自己承担这个不确定性。
4. 主库 141 万词形里 ECDICT 只覆盖 **26.15%** —— 但前 2 万词覆盖 **93.91%**。
   **分母选对才看得见价值**（这条也写进了 AGENTS §6）。
5. 屈折表只覆盖 **81,177** 条边，`min` 之外的边缘词形仍查不到原形。

**为什么慢**（作为教训记下来）：这一版假绿检验跑了 **3 分 49 秒**，因为每项都要复制
75 MB 的库再跑一次守卫（守卫本身要扫 770,611 行做独立复算）。

- 版本：`APP_VERSION` → **V11.37**；**`API_VERSION` V11.36 → V11.37**
  （新接口 + 新查询层 + `--ecdict-db` 启动参数，`web_service/` 连续第四次真改）。
- 验证：`check_ecdict.py` **232 项断言**（6 节，§3 用外部英语事实当判据、
  §4 带**判据自检**——两个内存库证明判据不空转）、假绿检验 **16/16**
  （含 1 项反向约束 + **3 项数据侧**）、无头回归 **25 节**（新增第 25 节，
  **411 个名字** / 149 项关键接口）、ctx 契约通过（依赖点 44 → **46**，hub 155 → **160**）、
  回归 7 项全绿。
- **主库 `vocabulary.db` 一条没动**，`data/word_family.db` 也没动。

---

### 🧩 V11.36 - 搭配网络：语料是带标注的，而现有分词器把词性标注当成了单词

**为什么做这一版**：`docs/RELATION_ROADMAP.md` 的第 5 项「搭配网络」（§6.2 方案 D：
Brown → 窗口共现 → `collocations` 表，带 PMI + 频次门槛）。开工第一件事仍然是量前提 ——
**这是连续第四次量出路线图自己的数字不准**，而且这次挖出的不是一个数字，是三个：

| 路线图 / 旧代码的假设 | 实测 | 差在哪 |
|---|---|---|
| 「Brown 118 万词符」 | 真词 token **998,360** | 1,161,192 个 whitespace token 里 **147,873（12.73%）是标点**；再叠 3 个元数据文件 |
| 「503 个文本文件」 | 语料 **500** 个（`ca01` 式），元数据 **3** 个 | `CONTENTS` / `cats.txt` / `README`（合计 22,012 token）被当成语料一起数了 |
| 「69,944 去重小写词型」 | **46,695** | 归一 + 词形门槛之后再数 |
| 「`brown.zip` 已就位，可直接统计」 | **它是带词性标注的 Brown** | `The/at Fulton/np-tl County/nn-tl …` —— 旧分词器把标签切成了「单词」 |

**最要命的是第四条**。旧 `word_family.py::count_words()` 用 `[A-Za-z]+` 在**整行原文**上
`findall`，于是 `Fulton/np-tl` 被切成 `Fulton` + `np` + `tl`；再靠「只保留全小写」
过滤，而 `np` / `tl` **本来就是全小写**，一条不剩全留下了。后果：

| 实测 | 数值 |
|---|---:|
| `word_freq` 里频次第一的「词」 | **`nn`（169,970 次）** —— 比 `the`（62,946）还高 |
| `in` 的频次 | 旧算 **142,488** → 真值 **21,337**（差 6.7 倍） |
| 只被旧实现数出来的「小写词」 | **775 种 / 772,939 次** |
| 其中纯标签串 | **241 行 / 772,405 次** |
| 元数据文件贡献的词 | 其中 `af`(996) / `american`(569) / `york`(302) 等 **5,069 行** |

也就是说：**词族排序的主信号（V11.18 的语料词频）一直被词性标注污染着**，
而这件事在界面上一点异常都看不出来。

**语料画像**（`tests/measure_collocation_gap.py`，6 节，只读，500 个文件全量两遍）：

| 实测 | 数值 |
|---|---:|
| 原始标签种类 → 归一后基础词性 | **472 → 80**（实际出现 69 种；带 `fw-` 前缀、`-tl`/`-hl`/`-nc` 后缀、`a+b` 复合） |
| 词型 / 真词 token | **46,695 / 998,360** |
| 候选 target（普通名/动/形，频次≥5） | **11,282** |
| 候选搭配词（频次≥2） | **26,664** |
| 语料词型 ∩ 主库词形 | 41,003（**87.8%** 的语料词型；覆盖 **99.13%** 的 token） |
| 主库词形 ∩ 语料词型 | 41,003 / 1,412,855 —— **97.1% 的词形在语料里根本没出现** |

**门槛全部用数据定，不用感觉定**（窗口 ±4、句内不跨行）：

| 搭配词范围 | count≥2 | count≥3 | count≥5 |
|---|---|---|---|
| 只留实词 | 70.7%（7,977 target / 89,999 对） | 38.4% | 16.7% |
| **实词 + 介词/小品词（`in`/`rp`/`to`）** | **94.2%（10,628 / 149,051）** | 74.2% | 47.6% |
| 全部词性 | 99.6% | 90.8% | 63.6% |

「全部词性」能覆盖 99.6%，但那 5.4 个百分点的代价是把 `the` / `and` / `is` 写成「搭配」——
**加介词/小品词这一档是性价比拐点**（+23.5 个百分点，虚词仍然只有 3 类）。

**PMI 只当门槛，不当排序**：纯 PMI 排序会把 count=2 的生僻词顶到最前 ——
`take ← hetman`、`set ← hereunto`；纯次数排序又会把 `people` / `so` / `never` 带进实词组。
PMI≥3 的 8,556 对里 **52.8% 至少一端频次 <50**、24.9% <20、4.8% 任一端是专名
（`dolce → vita` 14.61、`tablespoon → worcestershire` 14.34）。所以：
**PMI ≥ 1.0 当门槛（只滤掉 8% 的实词对），组内按共现次数排序、PMI 做并列次序**。

**改法**：

- 新建 `web_service/brown_corpus.py`（249 行）作**语料读取的唯一实现**：`TEXT_FILE_RE`
  （按 `ca01` 式命名筛文件，**不用黑名单**）、`norm_tag`（剥 `fw-` / `a+b` / `-tl` / `-hl` /
  `-nc` / `$` / `*`）、`POS_LABEL`（68 条中文标签，**表外返回 `None` 不猜**）、
  `is_word`（`^[a-z]+(?:['\-][a-z]+)*$` —— `$1,000` / `b-52` / `80%` / `3,000-foot` 不是词）、
  `iter_sentences`（一行 ≥90% token 带 `/` 才按 `word/tag` 拆，纯文本分支保持旧语义）。
  带 6 组自检（标注 / 纯文本 / 标签归一 / 标点 / 形态门槛 / 文件筛选）。
- `word_family.py::count_words()` 改为走 `brown_corpus.tokenize()`，**删掉自己的 `_TOKEN_RE`**。
  `word_freq` 重建：**21,435 → 21,569 行**，top-15 变成 `the 62,713 / of 36,080 / and 27,915 /
  to 25,732 / in 19,536…`，纯标签串从 **241 行降到 0 行**；`tests/test_word_family.py`
  **101/101 仍全绿**（纯文本语义没变，`count_words('The port is Port.')` 还是切出 `port`）。
- 新建 `data_processing/build_collocations.py`（253 行）：默认干跑、`--apply` 才写；
  两遍流式（先词频/词性，再窗口共现），先写 `.tmp` 再 `os.replace`（中途失败不留半个库）。
  产出 **`data/collocations.db`（6,369,280 B / 149,123 行）**：左 74,349 / 右 74,774，
  实词 90,071 / 介词·小品词 59,052，覆盖 **10,628** 个 target，每个 target 平均 14 行；
  丢掉 count<2 的 1,228,788 对与词性不合格的 130,830 对（**丢弃必须报数**）。
- 新建 `web_service/collocation.py`（182 行）查询层：两组分开返回
  （`content` = 实词，`function` = 介词/小品词），**门槛从 `meta` 表读**，代码里不放第二份。
- 新接口 `GET /api/word/<w>/collocations?limit=8`（`limit` 上限 30，**只影响显示、不影响总数**）；
  缺库 → `available:false` + `reason:'db-missing'`（不是 500、不是空列表冒充「没有搭配」）。
- 前端 `js/collocation-module.js`（147 行）+「🧩 搭配」面板：左右两侧 × 实词/介词四组，
  chip 带共现次数并按次数分档配色，**隐藏条数必须报数**（`另有 N 条未显示`），
  `db-missing` / `no-data` 两种空状态文案不同。**前端不存任何阈值与中文词性表**（铁律 12）。

**为什么建独立小库而不是往主库加表**（ARCHITECTURE §5 规则 11 的四问）：
键是**词形文本**，不需要与 `words` 逐行 JOIN（主库一行是「词+词性+词源组」条目，
`bank` 13 行 —— 若挂到 `word_id` 就得先决定「挂哪一行」，而搭配本来就是词级的）；
它完全可由语料重建；体积 6.4 MB。所以是「派生数据 → 独立小库」，主库
`vocabulary.db` **一条没动**。

**守卫能独立复算，而不是拿生成代码自证**：库里另存 `targets(word, freq, pos)` 与
`collocations.colloc_freq`，守卫用 `(count, fa, fb, N, 2W)` 从零重算 PMI
（`pmi = log2((c/(N·2W)) / ((fa/N)·(fb/N)))`），并把 149,123 行全跑一遍 ——
假绿检验 O 就是把某行 `pmi` 改掉 0.5，守卫必须红。

**如实记录的已知未修**：

1. **97.1% 的主库词形永远不会有搭配**（1,412,855 里只有 41,003 在 Brown 出现过）。
   界面上「这个词没有搭配」**不能读成「它没有搭配」**，只能读成「100 万词语料里没有」。
2. **654 个 target 一条搭配都没有**（它们所有共现都 < `min_count=2`）—— 表里如实记着频次，
   查询返回 `no-data` 并显示门槛。
3. **小语料的 PMI 噪声压不完**：`set` 左侧仍是 `hereunto(7)`、`bank` 右侧仍是 `jersey(2)`。
   两组分离 + PMI 门槛能压住最坏的一批，但根治要更大语料（本项没做，也没假装做了）。
4. **语料是 1961 年的 Brown**（美式、书面语为主），搭配不代表当代口语用法。
5. **语料读取的「唯一实现」这次只统一了两处**（`word_family` 与新构建脚本）；
   `data_processing/` 里若还有别的脚本自己切语料，本版**没有逐个排查**。

- 版本：`APP_VERSION` → **V11.36**；**`API_VERSION` V11.35 → V11.36**
  （新接口 + 新查询层 + `--colloc-db` 启动参数）。
- 验证：`measure_collocation_gap.py` 6 节全量两遍、`check_collocations.py` **130 项断言**
  （6 节，§3 带内建自测、§5 真走 Flask 路由）、假绿检验 **15/15**
  （含 1 项反向约束 + **2 项数据侧**：坏库里塞标签串 / 改掉一行 pmi）、
  无头回归 **24 节**（新增第 24 节，9 个小节，387 个名字 / 149 项关键接口）、
  ctx 契约通过（依赖点 42 → **44**，hub 150 → **155**）、回归 7 项全绿。

---

### 🏷️ V11.35 - 语域 + 主题打标：源里有、库里 0 条，而且只对「那一条释义」成立

**为什么做这一版**：`docs/RELATION_ROADMAP.md` 的第 4 项「语域 + 主题打标」。
**开工第一件事仍然是量它自己的前提** —— 这是连续第三次量出路线图自己的数字不准：

| 路线图原文 | 实测 | 差在哪 |
|---|---|---|
| 语域覆盖 **14.7%** | **9.76%**（174,421 / 1,787,236 义项） | 拿「标签出现次数」除以「条目数」，两个分母混用 |
| 语域标签 **15 种 / 220,099 次** | **14 种 / 190,878 次** | 逐行子串计数：`formal` 把 `informal` 数了进去，`archaic` 命中了词源正文 |

**更关键的一点路线图没写**：`words` 表**根本没有 tags 列**。
`build_unified_db.py:161-166` 只取 `sense['glosses']`，`sense['tags']` 与 `sense['topics']`
**整段被丢弃** —— 所以「界面上从来没见过语域」不是标签稀疏，是**源里有、库里 0 条**。

**为什么只能打到义项上**（`tests/measure_register_gap.py`，9 节，3.3 GB 源全量）：

| 实测 | 数值 |
|---|---:|
| 义项级语域覆盖 | **9.76%**（174,421 / 1,787,236） |
| 条目级语域覆盖 | 9.75%（145,583 / 1,492,836） |
| 词级（去重 word） | 132,333 个词 |
| 带语域条目里**全部**义项都带标签 | 116,569（**80.07%**） |
| 带语域条目里**只有部分**义项带标签 | 29,014（**19.93%**） |
| `tags` / `topics` / `raw_tags` 词表 | 627 种 / 721 种 / 5,880 种 |
| 一个义项带几个 topic（平均） | **3.65** 个（层级累积，不是并列标签） |
| topics Top-80 累计覆盖 | **90.23%**（长尾 48 种只出现 1 次） |
| 同文本撞不同语域的条目 | **278** 条 |

`bank` 就是反例：第 5 条释义「Money; profit.」标了 `slang`，第 1 条「A branch office…」没标。
按词打标会把整个 `bank` 说成「俚语」，用户会以为「银行」那个义项也是俚语。

**改法（这次数据库真的动了）**：

- 新表 `word_sense_tags(word_id, def_index, kind, tag, rank)`，主键
  `(word_id, def_index, kind, tag)`。写入 **1,068,425 行**（register 195,854 / topic 872,571），
  覆盖 **317,369** 个 `words` 行；释义带语域 9.69%、带主题 12.96%。
  写前备份 4,463,333,376 B、**单事务**；写后 7 项不变量 + `words` / `relations` /
  `relation_categories` **前后签名比对一致**（行数 + id 和 + 列长度和）。
- 新建 `web_service/register_taxonomy.py` 作**唯一权威**（299 行）：14 个语域 code →
  (code, 中文, 组)、6 个组 + 固定排序位（写死，不依赖 set 迭代顺序）、80 个主题中文名、
  `register_of` / `registers_of_raw` / `register_codes` / `register_group_rank` / `primary_topic`。
  **表外值一律返回 `None`，绝不猜**；`figuratively` 单独成组（它是「用法」不是「年代/场合」）。
  前端**一份中文标签都没有**（铁律 12）。
- 后端 `query_word_metadata()` 新增 `definition_tags`（**键是释义下标**）与 `tag_stats`
  （`available` / `register_defs` / `topic_defs` / `topics_total` / `topics_shown` /
  `topics_hidden`）；每个 `entry` 新增 `registers`（本组义项语域的并集，给组标题用）。
  跨行重复的释义在合并时**取标签并集**，不丢任何一个来源的标签。
- 前端 `js/sense-tag-module.js`（139 行）+ 释义区顶部汇总条 + 每条释义下挂自己的标签。
  **标签存在却渲染不出来时报警**（`tagMismatch`），不静默显示成「没有语域」；
  隐藏的 topic **必须报数**（`另有 N 个领域标签未显示`）。
- 回填脚本 `data_processing/backfill_sense_tags.py`（502 行）：默认干跑，`--apply` 才写；
  两遍流式（先全表 topic 频次定 `rank`，再逐行落库），复用上一版备份 + 单事务 + 签名比对。

**`def_index` 对齐是证出来的，不是假设的**：

- `build_unified_db.py:161-166` 按 sense 顺序、对**每条非空 gloss** 追加一个条目，
  所以「第 k 条非空 gloss == 第 k 条 definition」。
- 回填逐行断言 `len(defs) == cnt[line_no]`，不符就记入 `mismatch`（攒到 10 条即停），
  扫完**整事务 `ROLLBACK`**、一行都不提交。干跑对**全部 1,492,835 行**核对，0 条不符才 `--apply`。
- 守卫 `tests/check_sense_tags.py` §3 用 SQL **独立复算**「`def_index` 不越界」
  「topic 的 `rank` 从 0 连续且 `rank=0` 唯一」，不复用回填脚本的判据。

> ⚠️ **`def_index` 不是 API 的键**：库里的 `def_index` 是「**那一行**里的第几条」，
> API 的 `definition_tags` 键是「`merged.definitions`（跨行去重后）里的第几条」。
> 守卫一开始拿两个下标直接比，报出 `API [5,13,30,40] / 库 [3,5,6]` 的**假失败** ——
> 改成**按释义文本对账**才是能互相印证的东西。这条坑已写进 `AGENTS.md` §6。

**「最具体的那一个主题」凭什么这么判**：`topics` 是层级累积的（一个有机化学义项同时带
`natural-sciences` + `sciences` + `physical-sciences` + `chemistry` + `organic-chemistry`，
平均 3.65 个/义项），全列给用户等于把 5 层分类树拍成一排。判据取**全表出现频次最低的那个**
（同频按字典序），依据只有一条可测事实：**越具体的类目挂的词越少**
（99,022 → 78,167 → 64,201 → 38,483 → 16,299 单调递减），不引入任何「哪个类目更高级」的人工先验。
表外的 641 种 topic **照样入库、不显示，但把条数报给前端**。

**态度标签故意不纳入语域**：`derogatory` / `vulgar` / `humorous` / `offensive` / `euphemistic` /
`idiomatic` / `uncommon` / `broadly` / `usually` / `especially` / `often` 共 **65,568** 次 ——
那是「说话人的态度」，不是「使用场合」。混进来用户没法用同一个心智模型理解，归路线图第 10 项。
守卫 §1 断言它们一条都不许出现在 14 个语域 code 里。

**顺手发现一个既存缺陷（本版一并订正）**：`app.js:37` 的 `APP_VERSION` 在 **V11.34 就漏改了** ——
HEAD 里仍是 `V11.33`，而 `README.md` / `AGENTS.md` / `VERSION_HISTORY.md` / `HANDOFF.md` 四份文档
全都写着 V11.34。**四份文档互相对齐了，却没有一份去读代码**（正是「清单抄在多处、谁也不校验谁」
的翻版）。本版把它订正为 **V11.35**；**版本号同步至今没有任何守卫**，已记入 `AGENTS.md` §6 待办。

**如实记录的已知未修**：

1. **641 种 topic 入库不显示**（721 种里只收敛了 80 个，覆盖 90.23%）。要全显示得给 721 个都写
   中文名，而长尾 48 种只出现 1 次 —— 收益极低，所以选择**报数而不是硬塞**。
2. **WordNet 的 836 个 `domain_topic` 名字是同义词重复计数**：按「挂了哪些词」折叠后只有
   **458** 个不同词集，208 组共享同一词集、折叠掉 378 个名字（`law`/`jurisprudence`、
   `war machine`/`military`/`armed forces`/`armed services`/`military machine`）。
   所以**没拿它当展示清单**；且它仍全部挂在同一个分类槽里（§9.4 的老问题）。
3. **语域只覆盖 kaikki 一个源**。另外四个源（wordnet / unimorph / wiktionary 派生 / 自建词族）
   **源里就没有这个字段** —— 界面上「这个词没有语域标签」**不能读成「它是中性语域」**。
4. **`raw_tags`（5,880 种 / 0.71% 义项）没有用**。要用它得先证明与 `tags` 不冲突，本项没做。

- 版本：`APP_VERSION` → **V11.35**；**`API_VERSION` V11.34 → V11.35**
  —— 连续第二次真改 `web_service/`（新表 + 两个响应字段 + 新权威模块）。
- 验证：`measure_register_gap.py` 9 节全量、`check_sense_tags.py` **104 项断言**（7 节，§3 带内建自测）、
  假绿检验 **10/10**（含 1 项反向约束，md5 逐字还原）、无头回归 **23 节**（新增第 23 节，9 个小节）、
  ctx 契约通过（hub 149 → 150，模块↔模块依赖点仍 42 个）、回归 7 项全绿。

---

### 🧩 V11.34 - 多义拆分：不是加功能，是修截断口径（前 5 条被第一个条目独占）

**为什么做这一版**：`docs/RELATION_ROADMAP.md` 的第 3 项「多义拆分（同形异义）」。
路线图原本只写了一句「`definitions` 本就逐义项存，只需在查询/展示层拆」，**这句话有两处不准**：

1. **没有 `definitions` 表**。释义是 `words.definitions` 这一列（JSON 数组 `[{"pos","text"}]`，
   全部 2,525,917 个元素都只有这两个键）。
2. **`words` 一行不是「一个词」**，是「词 + 词性 + 词源组」条目 —— `bank` **13 行**、
   `set` 13 行、`run` 9 行、`draw` 7 行。后端 `query_word_metadata()` 按行序把它们拍平成
   **一个**列表，前端再 `slice(0, 5)`。

于是问题不是「义项不够细」，而是**展示时把条目边界抹掉了**：

| 实测（`tests/measure_polysemy_gap.py`，2,380,743 行全量一遍过） | 数值 |
|---|---:|
| 不同词形 / 平均每词行数 | 1,412,855 / **1.69** |
| 释义项总数 → 拍平后 | 2,525,917 → **2,000,934**（跨行去重 524,983、行内重复 49,361） |
| 拍平后超过 5 条的词 | 26,097（**1.85%**） |
| 其中「前 5 条全来自同一个条目」 | **12,732（48.79%）** |
| 被前 5 条完全挡住的「条目×词」 | 85,571（3.59%） |
| `pos_list` 里的词性字符串种类 | **31 种**（`adj` 319,211 / `adjective` 21,479，后者全来自 wordnet） |

撞上的恰好是最高频的词：`draw` 211 条 / 7 条目、`run` 183/9、`break` 182/8、`cut` 155/9、
`take` 149/6、`set` 147/13。**查 `bank` 永远只看到「银行」那个名词条目的前 5 条**，
动词、河岸、堆、专名在界面上没有任何入口（只有一句「还有 N 条释义...」）。

**改法（数据库一条没动，纯代码）**：

- 后端 `query_word_metadata()` 新增 `entries`：逐条目给出 `source` / `pos` / `pos_labels` /
  `pos_rank` / `definition_count` / `def_indices`。`def_indices` 是**归属分区** ——
  同一句释义被多行重复收录时（跨源重复、同条目内部重复）只算给**第一个**收录它的条目，
  因此 `sum(len(def_indices)) == len(merged.definitions)` 且下标正好覆盖 `0..n-1`。
  **释义文本在响应里仍然只有一份**，组里只放下标。
- 新建 `web_service/pos_norm.py` 作词性**唯一权威**：11 条别名（`adjective→adj`、
  `adverb→adv`…）+ 29 个中文标签 + 29 个排序位（`name` 专名排最后）。
  不归一会让 `set` 同时出现 `adj` 和 `adjective` 两组。**前端不另写一份表**
  —— V11.32 的事故就是同一张清单抄在多处。
- 前端：`definitionGroups` / `visibleDefinitionGroups` / `hiddenDefinitionGroupsCount` /
  `visibleDefinitionIndices`。默认露 **2 组 × 2 条**，其余**一律报数**
  （「还有 N 条释义…」/「还有 N 组（M 条释义）…」）；**只有一组时完全保持 V11.3 的扁平样子**
  （5 条 + 报数），97% 以上的词零变化。
- 释义翻译从「写死前 5 条」改成「**按当前可见下标**翻」：展开某组时补翻新露出来的那些，
  且 `pendingDefs` 只在真有请求在飞时显示「翻译中…」（旧写法是「没翻译过就当翻译中」）。

**组标签为什么只写「词性 + 序号」**（`名词①` / `名词②`）：同源同词性的多行有 **29,801 组**，
但词源文本能区分开的只有 **10,472 组 = 35.14%**（wordnet / unimorph 等源根本没有词源字段）。
把词源印在组标题上，一多半是空的，剩下的是 `Proto-Indo-European *bʰeg-` 这种用户看不懂的东西。

**故意不做**：不过滤专名。`happy` 的 `name` 组有 10 条（「A male given name」），
只把它排到最后（`pos_rank=28`）。「什么义项不值得看」是用户的判断，代码不该单方面删。

**如实记录的已知未修**：

1. **`sources` 字典仍是「每源一行」的旧形状**（`result['sources'][source] = metadata` 是赋值不是追加），
   实测挡住 **144,884 行 = 6.09%**。前端只读 `merged`，所以还没造成可见错误；
   要完整条目请读 `entries`。改它的形状是 API 破坏性变更，留作单独一项。
2. **义项级反义仍被拍平**（`buy → cheap`）。`entries` 是**行级**视图，`relations` 里仍然没有
   义项 id —— 两者解决的不是同一个问题。
3. **专名义项只排序不过滤**（见上）。

- 版本：`APP_VERSION` → **V11.34**；**`API_VERSION` V11.30 → V11.34**
  —— 这是 V11.31 之后**第一次真改 `web_service/`**（新增 `entries` 与 `pos_norm.py`）。
- 验证：`measure_polysemy_gap.py` 7 节、`check_polysemy_split.py` **45 项断言**
  （含真库实况与前端源码契约）、假绿检验 **10/10**（含 1 项反向约束，md5 逐字还原）、
  无头回归 **22 节**（新增第 22 节）、回归 7 项全绿、`node --check` 全部通过。

---

### 🧭 V11.33 - 反义分层：先订正自己的基线（那 13% 不是噪声，是构词方式）

**为什么做这一版**：`docs/RELATION_ROADMAP.md` 的第 2 项「反义清洗 + 细分」。
**但开工第一件事是量它自己的前提** —— 路线图 §5.1 断言的「23,689 条反义里 13.0% 是
给原词加否定词缀 = 噪声」**是错的**，而且错得典型：**把「构词方式」当成了「噪声标签」**。

**错在哪**：那 13% 的样例里 `abled → disabled` 是**完全正常的反义词**。
严格判据（`target = 否定前缀 + 原词`）确实命中 **3,174 条 = 13.40%**（数字能对上），
但这 13.40% 里绝大多数是货真价实的反义：

| 情形（判据落在数据侧：这个词在不在 WordNet 词条库） | 条数 |
|---|---:|
| 两侧都是词条 → 真反义（`happy/unhappy`、`possible/impossible`） | 4,001 |
| **带前缀侧不在词条库 → 才是噪声**（`nonabhorrent`） | 967 |
| 两侧都不在词条库 → 冷僻（`unhittable`） | 760 |
| 基形不是词条、前缀侧是 → **仍是真反义**（`finity/infinity`） | 61 |

按「带否定前缀」一刀切，会把 `happy → unhappy`、`possible → impossible`、
`regular → irregular` 一起清掉 —— 那恰好是学生最需要的那批反义词。

**三条判据上的教训**（每条都踩过一次）：

1. **判据必须落在数据侧，不能落在字符串形状上。** 分开 `unhappy`（留）与 `nonabhorrent`（标）
   的，是「带前缀那一侧在不在词条库」。
   ⚠️ **不能用 kaikki 当词条判据**：它有 136 万 headword、连 `nonabhorrent` 都收，
   5,789 个带前缀形里只有 80 个不在其中 —— 毫无区分力。WordNet 是 147,306 条人工编目。
2. **判据的方向本身就是设计。** 我第一版看的是**基形**（"基形不是词条就算噪声"），
   一量才发现它把 `finity/infinity`、`abled/disabled`、`scathed/unscathed`（58 条，全真）
   判成噪声 —— 因为这些基形是**逆构形/黏着形**。改成看**带前缀的那一侧**才对。
3. **黑名单靠"词像不像"必然误伤。** 第一版把 `'negative'` 放进黑名单想抓否定注记，
   结果误伤真术语 `north pole → negative pole`。最后只留「结构上不可能是词形」的判据。

**放弃「互补 / 等级 / 关系」三分**（这是路线图原本设计的核心）：实测有 POS 的只有 **29.99%**，
两侧都可分级的只有 **28.98%**，而「互补 vs 关系」**没有任何数据源**（WordNet 的 antonym 指针
不分类型）。硬做三分 = 把猜测写成事实（铁律 2 / 15）。所以只输出**有证据**的标签。

**实际落的五类**（互斥、有优先级，写进 `sub_category` 的就是这五个）：

| 优先级 | kind | 写进 `sub_category`（用户可见） | 判据 | 条数 | 占比 |
|---:|---|---|---|---:|---:|
| 1 | `inval` | `反义关系·无效条目` | 含非词字符 / 多词且不是词条 / 已知模板片段 | 535 | 2.26% |
| 2 | `coined` | `反义关系·生造形` | 带否定前缀，且带前缀那一侧**不在**词条库 | 1,717 | 7.25% |
| 3 | `derived` | `反义关系·否定派生` | 带否定前缀，且带前缀那一侧**是**词条 | 4,037 | 17.04% |
| 4 | `gradable` | `反义关系` | 两侧都有比较级/最高级屈折 | 4,807 | 20.29% |
| 5 | `lexical` | `反义关系` | 其余 | 12,593 | 53.16% |

**为什么写 `sub_category` 而不是 `detail_category`**：先读了消费链才定的 ——
`web_api.py` 的 `query_relations_by_source()` 按 `source → category → sub_category → detail_category`
四级分组，而前端 `relationsByCategory` 只用 **category → sub_category** 建树，
`detail_category` 只进 tooltip。**写进 detail = 用户看不见**，分层等于没做。

**能标就不删，隐藏必须报数**：535 条结构非法的（`antonym(s) of “independent of references`、
`by choice`）由前端不展示，但**库里的数据一条不删**，界面上明写「另有 N 条无效条目已隐藏」
（`hiddenRelationCount`）—— 删行不可逆，且等于用我的判断替用户做决定。
`生造形` 1,717 条**默认仍然展示**，只单列一格（`unbiblical`、`hittable/unhittable`
这类在 WordNet 里没有但确实是词）。

**回填结果**（只 UPDATE 分类槽，一个字都不碰 `relations`）：

| 指标 | 回填前 | 回填后 |
|---|---:|---:|
| 反义分类行 | 25,365（2 种口径：kaikki `antonym`/`antonyms` + wordnet `反义关系`/`反义词`） | **25,365 行全改**，4 子类 × 5 细类 |
| `relations` | 4,940,254 | **4,940,254（一条没变）** |
| `relation_categories` | 5,156,540 | **5,156,540（一条没变）** |
| 非反义分类行签名（行数 + Σid + Σ三列长度） | `fe73e67a964ddb99` | **同一个值** |
| 无 category 行的 relation | 0 | **0** |
| 重算一遍待更新 | 25,365 | **0（幂等）** |

耗时 **56.3 s 备份（4,438,179,840 B → `*.pre_antonym_taxonomy.bak`）+ 16.2 s 单事务**。
`extra` 是**合并**写入（`{"antonym_taxonomy": {...}, "pos": "adjective"}`）——
wordnet 侧原有的 `pos` 键必须保住，被覆盖就丢证据。
顺带把 kaikki 侧的英文字段名一并归一成中文（`antonym/antonyms` 消失）。

**前端只加四行接线**（`app.js` 已 2,000 行，不许再堆功能）：

1. `relationItems` 给每条打 `hidden` 标记（`isHiddenRelationSub`，名单在 `constants.js`）；
2. `filteredRelationItems` 里 `if (it.hidden) continue;`；
3. 新增 `hiddenRelationCount` 并显示在标题旁；
4. **顺手删掉一个潜伏的短路** ——
   `if (!srcSel.length && !slotSel.length && !tagSel.length) return items;`
   会**绕过下面所有过滤**，不删的话新加的 `hidden` 过滤在没有筛选条件时会被静默跳过。

**三个守卫**：

| 脚本 | 验什么 |
|---|---|
| `tests/check_antonym_backfill.py`（9 组） | 按**真库 DDL** 建内存库，8 反义用例 + 2 等级屈折 + 1 同义对照：每种 kind 判对 / `extra` 合并后 `pos` 不丢 / 两来源判定一致 / 行数前后一致 / 非反义行一字未动 / 幂等 / `diff_snapshot` 真能抓到越界改动 |
| `tests/check_antonym_taxonomy.py`（5 节，12.2 s） | 权威表自洽 / 无孤儿且子类 ⊆ 合法值 / **重算一遍逐行比对** / evidence 与 `pos` / 前端契约（`HIDDEN_RELATION_SUB_CATEGORIES` 必须等于 `SUB_INVALID`，且 `app.js` 四处接线都在） |
| `tests/_falsify_v1133.py`（**10/10 HIT**） | 含 **2 项反向约束**（给 §3 的 `_mismatches`、§5 的 `_frontend_mismatch` 放水必须变红），全部 md5 逐字还原 |

⚠️ 反向约束这次逼出了一个设计改动：§3 / §5 原本是**内联循环**，压根没有可放水的判据 ——
于是把它们抽成 `_mismatches(rows, verdict)` / `_frontend_mismatch(js_list, db_invalid, sub_invalid)`
并各配一个**自测**（注入一行错数据，必须被抓到）。**能被改成假绿的断言，才谈得上被验证过。**

⚠️ 无头 harness 的 `computed` 桩会把异常**吞成 `null`** —— 第 21 节第一件事就是
`if (!Array.isArray(items))` 显式拦，否则漏一个全局就变成"静默跳过"而不是"红"。

**如实记录的已知未修**：

1. **义项级反义被拍平成词级**：`buy` 的反义里有 `cheap` / `disbelieve` / `pitch`，
   `free → literal`。单看都可能是对的（对某个义项），但 kaikki 是义项级、被拍平成了词级。
   **清不掉**：`relations` 里没有义项 id 可引用（`refs` 只有 `line_num`），
   要清得回源文件按 sense 重建。量：全来自 kaikki 且挂 ≥6 个反义词的词有 **434 个**。
2. **kaikki 侧其余 6 个语义关系的子类名还是英文**（`related` 92,805 / `synonym` 41,816 /
   `hyponym` 34,735 / `coordinate` 5,433 / `meronym` 4,719 / `hypernym` 3,533 = **183,041 行**）。
   反义这次顺手归一了，其余**故意不混进这次提交** —— 否则「只有反义行变了」这个
   验证结论就浑了。纯展示命名缺陷，单独一项十分钟的活。

- 版本：`APP_VERSION` → **V11.33**；**`API_VERSION` 仍 V11.30**（`web_service/` 一行没动 ——
  `query_relations_by_source` 只是把 `sub_category` / `detail_category` 当分组键透传，改值不用改代码）。
- 验证：`measure_antonym_quality.py` 8 节、`check_antonym_backfill` 9 组、
  `check_antonym_taxonomy` 5 节、假绿检验 **10/10**（含 2 反向）、
  无头回归 **21 节**（新增第 21 节）、`node --check` 全部通过、
  回填前后快照对账（行数 / 非反义签名 / 孤儿 / 幂等）。

### 🧭 V11.32 - 补导入 WordNet 的 11 个关系字段（同一张清单抄在三处，两份只有 6 项）

**为什么做这一版**：`docs/RELATION_ROADMAP.md` 的第 1 项。用户看完路线图后点名
「从第一项开始吧，就是从导入 11 个字段」。这一项的性质不是「加功能」，是**修一个静默丢了
30 万条数据的导入缺陷**。

**根因：不是漏了 11 项，是同一张清单被手抄在三个文件里**：

| 位置 | 调研时的状态 |
|---|---|
| `convert_wordnet_to_jsonl.py` | docstring 列了 **17 个**关系字段，**全部**写进了 `wordnet.jsonl` ✅ |
| `integrate_wordnet.py` | `field_mapping` **只有 6 项** ❌ |
| `build_unified_index_v2.py` | 同一个 `field_mapping`，**同样 6 项** ❌ |

两份停在 6 项 —— 所以**改哪一份都不会变红**：下游照旧少 11 个字段，**没有任何一步报错**。
这是铁律 1（同一件事只许一份实现）在数据管线里的形态，也是本项目唯一一次「静默丢失 30 万条」。

**「设计时想做、实现时漏了」的铁证**：`build_unified_index_v2.py` 早就有
`meronym` / `holonym` 的分类行（`'部分整体关系'` / `'部分词（组成部分）'`），
只是从来没有数据流进来 —— 那两行一直在等数据。

**修法**（不是把两份补到 17 项，而是抽成唯一权威）：

1. 新增 `data_processing/wordnet_fields.py`：`RELATION_FIELDS`(16) /
   `FIELD_TO_RELATION_TYPE`(17) / `NEW_FIELDS`(11) / `RELATION_CATEGORIES`(18) / `classify()`。
2. 三个消费方全部 import 它；**import 失败必须炸**，不许退回旧的 6 项表
   （退回 = 又变成一次静默降级，铁律 10）。
3. 去掉 `measure_relation_gap.py` 自带的字段清单，也改为 import 权威模块。

**为什么是增量回填、不是重跑管线**：全量管线是
`convert_wordnet_to_jsonl.py` → `wordnet.jsonl` → `build_unified_index_v2.py` →
`unified_relations.jsonl`（1.66 GB）→ `build_unified_db.py` → `vocabulary.db`（4.26 GB），
而 README §5.3 自认**端到端从没复跑过**。在 4 GB 库上重跑 = 拿「已验证的 464 万行」
去赌「一条没跑过的管线」。所以 `backfill_wordnet_relations.py` 只写新增的 9 个类型，
并且写法上逐字段对齐全量管线会产出的形状：

| 细节 | 取值 | 为什么必须是它 |
|---|---|---|
| `sources` 顺序 | `["kaikki","wordnet"]` | 全量管线里 wordnet 扫描在 kaikki **之后** |
| 合并 vs 新插 | `meronym` 有 217 条与 kaikki 同键 → 合并；其余新插 | 全量管线也是「同键追加 sources/refs + 加一条 category 行」 |
| category 行 | 合并时**再插一条** `source='wordnet'` 的行，不覆盖旧的 | 库里已有 216,069 个 relation 带 2 条以上 category 行，这是既有形态 |

**实测结果**（干跑 301,412 条 → 计划 301,195 插入 + 217 合并 + 0 跳过；
真写 51.6 s 备份 + 215.1 s 单事务，结果与计划**逐项相等**）：

| 指标 | 回填前 | 回填后 |
|---|---:|---:|
| `relations` | 4,639,059 | **4,940,254**（+301,195） |
| `relation_categories` | 4,855,128 | **5,156,540**（+301,412） |
| `relation_type` 种类 | 11 | **21** |
| 无 category 行的 relation | 0 | **0** |
| 主键重复组 | 0 | **0** |
| **12 个旧类型的行数** | — | **一个没变**（`diff_snapshot` 会在这条上直接报错） |

新增/增长的类型：`holonym` 0→100,026、`meronym` 4,719→104,528、`similar_to` 0→49,588、
`domain_topic` 0→21,777、`domain_region` 0→8,424、`verb_group` 0→7,038、
`domain_usage` 0→3,986、`also_see` 0→3,959、`attribute` 0→3,252、`entailment` 0→2,318、
`cause` 0→1,018。

**前端一并补齐**：`relationTypeName()` / `NODE_COLORS` / `EDGE_COLORS` 加 15 个 key。
顺带发现库里还有两个**更大的**在前端没有名字：`etymology_relation`（153 万行）、
`morphophonology`（30.4 万行）—— 现在三张表覆盖库里**全部 21 个** `relation_type`。
判据不是人眼看：守卫 §5 从源码解析这三张表，再和 `SELECT DISTINCT relation_type` 对账。
⚠️ 只**新增**不改名：`etymology_relation` / `meronym` 与前端的 `etymology` / `part`
**不是一回事**（后者是前端自造的，`part` = 短语拆分成分），合并会破坏既有显示。

**补三个守卫**：

| 脚本 | 验什么 |
|---|---|
| `tests/check_wordnet_backfill.py`（**17/17**） | 用真库 DDL 建临时库，塞 kaikki 的 `meronym` + 5 条合成记录，验合并保 id、`sources==["kaikki","wordnet"]`、refs 追加 pos、category 行内容、新行来源、幂等 |
| `tests/check_wordnet_field_map.py`（5 节） | 权威表自洽 / 三个消费方**不许再自带字面量** / **读源的 key 要求都在映射里** / 新类型真有行 / 前端三表覆盖全库类型 |
| `tests/_falsify_v1132.py`（**9/9 HIT**） | 含 **2 项反向约束**（给 §4、§5 的判据放水必须变红），全部逐字还原后 md5 不变 |

⚠️ **这里有个方法论要点**：本次事故的本质是**映射表自己缺字段**，所以任何
「A 表 == B 表」的检查都会**双双通过** —— 两份都缺同样的 11 项。
`measure_relation_gap.py` 原来的方向是「映射 → 库」，看不见「源里有、映射里没有」。
所以守卫 §3 加的是**反方向**：读 `wordnet.jsonl` 的 key，要求每个都在映射里
（行等距抽样 1,000 条）。**两个方向合起来才闭环。**

**新发现一个既存缺陷（未修，已记入路线图 §9.4）**：
`/api/word/<w>/network` 的 `LIMIT ?` **没有 `ORDER BY`** —— SQLite 按 rowid 取，
新回填的行 rowid 全在末尾，于是**系统性落在截断线外**。实测 6 个词：
`tree` → 只有 `{derivation: 60}`（库里明明有 holonym 3 / meronym 13）、`rain` → 只有 `{derivation: 60}`。
同一批数据在 `/api/word/<w>/relations`（按来源分组、无此截断）里**完整可见** ——
`tree` 的 holonym 3 条（forest / wood / woods）、meronym 13 条（trunk / limb / bole），
分类名渲染成「整体词（包含整体）」「部分词（组成部分）」。
**没在这一版随手修**，因为它要的是一个「按什么优先保留边」的策略决定，
随便指一个排序会把另外 10 个类型的可见性重新洗牌。

**如实记录的已知脏（未处理）**：`related` 是兼容字段（= `similar_to` ∪ `also_see`），
回填后与这两个新类型在 **53,547 个 `(word, target)` 对**上重复（全在 wordnet 侧）。
**故意保留**：删 `related` 就动了 145,132 行既有数据，与本次「旧数据一条没变」的承诺直接冲突。

- 版本：`APP_VERSION` → **V11.32**；**`API_VERSION` 仍 V11.30**（`web_service/` 一行没动 ——
  后端 `query_relations_by_source` / `query_network` 都是泛型 `SELECT`，新类型自动流过）。
- 验证：回填干跑对账、`check_wordnet_backfill` **17/17**、`check_wordnet_field_map` 5 节全过、
  假绿检验 **9/9**（含 2 反向）、全量回归 7 项全绿（无头 20 节 / ctx 契约 / 翻译 14/14 /
  词族 101/101 / 同步 16/16 / 编码 6/6 / 启动冒烟）、**29 JS `node --check`** + **59 py `ast`**。

### 🧭 V11.31 - 图谱悬停提示与边样式（CSS 的直觉在 cytoscape 上不成立）

**为什么做这一版**：T2 这张卡原本只有三行（它是「T1 之后零星渲染问题」的收容筐），
2026-10-17 用户拍板用「图谱的 Cytoscape 告警」给它定题。先把根因量清，发现**告警只是表象**。

**实测：不是「两条告警」，是每次建图 5 条样式类告警**（真实浏览器，`agent-browser` 读控制台原文）：

| # | 控制台原文 | 性质 |
|---|---|---|
| 1–2 | `` The style property `tooltip: function (ele) {...}` is invalid `` ×2 | `tooltip` **不是** cytoscape 样式属性（3.28.1 bundle 里出现 **0** 次） |
| 3 | `` The style property `cursor: pointer` is invalid `` | 同上（交接板原先**漏记**的第三条） |
| 4–5 | `` The selector `node:hover`is invalid `` / ``edge:hover`` | cytoscape **没有 `:hover` 伪类** |

⚠️ **真正严重的不是告警，是「静默降级」**：cytoscape 遇到非法选择器**不是忽略它**，
而是把它**砍成只剩类型部分** —— `node:hover` 等同 `node`、`edge:hover` 等同 `edge`，
于是这两块**命中所有节点 / 所有边**。判据（可复现，不用浏览器）：
`cy.$('#a').is('node:hover') === true` —— `is()` 与样式引擎调用的是**同一个** `selector.matches()`。

**于是 `edge:hover{width:3, opacity:1}` 排在 `edge{1.2,0.35}` / `.highlighted` / `.dimmed-edge`
之后，把它们全盖掉**。真实浏览器实测（`ele.style()` 读计算值，同一探针前后对照）：

| 边状态 | 修复前 | 修复后（＝代码注释里一直写的本意） |
|---|---|---|
| 默认 | width **3** / opacity **1** | width 1.2 / opacity 0.35 |
| `.highlighted` | 3 / 1 | 2.5 / 1 |
| `.dimmed-edge` | 3 / **1** | 1.2 / **0.1** |

→ **两个既有设计从 V11.7 起从未生效**：①「边默认淡化，减少视觉干扰」；
②「点节点 → 其他边淡化」的边聚焦模式完全失效。导出 PNG 同样受影响。
（没人发现的原因：所有边**均匀地**变粗，看上去反而"挺整齐"。）

**修法**（`frontend/vue_latest/js/graph-module.js` + `css/style.css`，共 2 个文件）：

1. 删掉两处 `tooltip` 属性与 `cursor` 属性 —— 从来就是死配置。
2. `node:hover` / `edge:hover` 换成 `node.hovering` / `edge.hovering`，由
   `cy.on('mouseover'|'mouseout', 'node'|'edge', …)` 切 class。
   实测：节点 `border-width` 0 → 2、`z-index` 10000（⚠️ 必须高于中心词的 9999 ——
   cytoscape 同特异度时**后写的规则整体获胜**，写成 1000 会把中心词压到别的节点下面）。
3. tooltip 真做：无依赖的 HTML `div` + `renderedPosition()` 定位。
   ⚠️ 踩到一个自己的坑：**边没有 `position()`**（只有 `midpoint()`），
   第一版拿不到坐标就直接 `return`，结果**悬停边时提示根本不更新** ——
   现在文案先写、定位拿不到才退让（失败不许连带把内容吞掉）。
4. `cursor` 走容器元素的 `style.cursor`（cytoscape 无此样式属性）。
5. 顺手修掉一条同类潜伏：`ctx.cy.on('mouseleave', …)` —— cytoscape **没有 `mouseleave` 事件**
   （bundle 里 0 次），那段鱼眼复位**从来没触发过**；改用容器上的 DOM `mouseleave`。

**补一条机验守卫（否则下次谁再写个 `:hover` 还是没人知道）**：无头回归用的是 cytoscape
**桩**，**从不解析样式表** —— 这毛病藏了几个版本、19 节全绿也照不出。于是新增**第 20 节**：
把真实传给 `cytoscape()` 的样式表逐条比对**属性名 + 伪类白名单**
（白名单**不许手抄**，由 `tests/extract_cy_style_whitelist.py` 从同一版本 bundle 提取：
属性 152 + 箭头属性 16（是循环拼出来的名字，静态正则抓不到）+ 别名 8 + 伪类 29；
CDN 版本一变就报错提醒重新提取），并自带反向约束样例。`tests/_falsify_v1131.py`
用 **6 项**（含 3 项反向约束：撤掉捕获 / 给属性白名单放水 / 给伪类白名单放水）证明它真的会红。

**留着没动的一条**：`wheelSensitivity: 0.2` 会换来 cytoscape 一句提示（自定义滚轮灵敏度
会让缩放手感在不同设备上不一致）。这是我们**主动设的值**、不是 bug；要彻底清零就得
改回默认手感，属于 UX 取舍，不在本轮范围。

- 版本：`APP_VERSION` → **V11.31**；**`API_VERSION` 仍 V11.30**（后端一行没动）。
- 验证：无头 **20 节** exit 0、假绿检验 **6/6** 全部 md5 逐字还原，
  真实浏览器探针前后对照（样式类告警 5 → 0、三态回到设计值）。

### 🧭 V11.30 - 词族前缀归一（词源只给带前缀拉丁形态的词，接回已知词根）

**为什么做这一版**：T3 卡上留了一条挂了很久的口子 —— `export` / `support` 查不出 `port` 这一族。
先把根因量清楚，发现 T3 卡原先记的「数据缺口」**不准**：

```
export   →  target 只有 exportare（= ex + portare）    →  归出 export    ✗
support  →  target 只有 supportō  （= sub + portare）  →  归出 support   ✗
import   →  target 含 portō                            →  归出 port      ✓
report   →  target 含 portāre                          →  归出 port      ✓
```

即：**词源链里只给了带前缀的拉丁形态**，没有裸词根形态，所以 `stem_of()` 剥不出 `port`。

**第一版做法（已否掉，留作反面教材）**：拿一张 56 个前缀的表做**字符串剥离**，
只要求「剥完的词干是已有词根、且字面出现在词里」。实测（`tests/measure_family_prefix_gap.py --mode strip` 可复现）：

- 新增 **43,619 对 / 影响 36,689 词（9.20%）**；
- 接上的头号「词根」是 **`mun` +768**，例词 `autoimmune` / `anticommunism` / `alloimmune`；
  还有把 `counter*` 全吸走的 `unter`（**+754**）与 `tomy`（+321）—— **全是字母巧合**；
- 换成「剥完的形态得是语料承认的 target」（`chain`）只降到 33,189 对 / 29,746 词（7.46%），仍过宽；
- 加守卫（只救没族的词 + 纯字母词 + 词根规模 ≥ 20）后仍有 `adespota→spot`、`africa→ric`、`acadia→cad`
  这类「词根只是碰巧出现在词里某处」的误接。

**结论：字母层面的前缀剥离不可用。** 必须让**数据自己承认**。

**最终三条判据（都量得出来）**

1. **chain**：剥掉前缀后剩下的形态，必须**本身就是语料的某个 target**
   （`exportare` 剥 `ex` → `portare`，而 `portare` 正是 `report` 的词源 target）。
   不猜前缀，而是问「语料自己承不承认这个形态」。
2. **正字法对齐**：词根必须**正好从被剥前缀的位置开始**（`export` 剥 `ex` 后 `port` 就在开头）。
   只要求「字面在词里某处」时，`adespota` 会被 `de` 剥出 `spot`。
3. **词根不许本身是前缀形体**（`PREFIX_LIKE`）：否则 `expert` 会接上 `per`
   （699 词、规模上"够格"，但 `per` 本身就是前缀）。前缀表只留**逐前缀复核过样例的 17 个**：
   `trans / inter / dis / pre / per / pro / sub / sup / ex / de / in / re / co / ec / ob / ab / ac`
   （同化形 `im-` / `com-` / `ac-` / `col-` / `cor-` 的样例噪音明显，只留 `sup` —— `support` 必需）。

- **永不发明新词根**：落点必须已经是语料里的合法词根（规模 ≥ `PREFIX_ROOT_MIN = 20`），
  所以这一层只会「把词接到已有词根上」，不会造出 `mun` 这种假词根。

**改了什么**

1. `web_service/word_family.py`：新增 `PREFIX_STEMS` / `PREFIX_LIKE` / `PREFIX_ROOT_MIN` 常量；
   把 `stem_of()` 里的归一逻辑抽成 `_stem_norm()`（**行为不变**，只为复用）；新增纯函数
   `prefix_variants()` 与准入判据 `prefix_link_ok()`（六条判据，便于单测与反向约束）。
2. `build_index()` 加**第二遍扫描**（`_add_prefix_links()`）：先给 `family_stems` 建 UNIQUE 索引
   `(stem, word)`，再用 `INSERT OR IGNORE` 补边 —— **第一遍的写入路径一字未动**。
   规模以**第一遍**的结果为准（确定性，否则第二遍边加边变、判据会随扫描顺序漂移）。
3. `get_roots()` 把索引里属于该词的派生词根并进来。**判据只有一份实现**：建索引时算好写进索引，
   查询侧只读、不重算（否则两处判据必然分叉）。`export` 的词根因此是 `export, port`。
4. 测试：`tests/test_word_family.py` **79 → 101 项**（新增第 12 节）；
   新增测量脚本 `tests/measure_family_prefix_gap.py` 与假绿检验 `tests/_falsify_v1130.py`（7 项）。

**实测效果**

- 索引 **888,220 → 893,365 对**（新增 **5,145** 对 / 涉及 **5,113** 词 / **1,116** 个词根）；
  建索引 44.6 秒（两遍扫描）。
- `port` 族 **191 → 235**：`export`、`support` 都进来了；`support`（词频 177）升到第 1 位、`report`（153）第 2。
- 归属正确的样例：`duc` +89（abduct / deduct）、`tract` +55（detract / distract）、`lat` +53（ablate / delate）、
  `port` +53（deport / disport）、`cord` +33（accord / discord）、`sign` +32（design / cosign）……
- 同时正确**不接**的样例：`expect` 不接 `pect`(13)、`consist` 接 `sist`（con+sistere，对）。

**副作用核查（都实测过，不是"应该没问题"）**

- **第一遍的边集合差集为空**（`旧 − 新 = 0`）—— 基础索引一字未动；
- V11.28 的词族质量测量仍是 **0/40（0%）**；`happiness` / `portable` 行为不变。

**验证**

- 假绿检验 **7 项全 HIT 且 md5 逐字还原**，其中 **2 项是反向约束**（撤「词根不许是前缀形体」守卫、
  撤规模上限与词缀表）—— 只证「该红的会红」不够，还要证「**不该接的没接上**」那条断言也是活的。
- 回归全绿：无头 **19 节** exit 0（352 名 / 128 项）、`check_ctx_contract.py` exit 0、翻译 14/14、
  词族 **101/101**、同步 16/16、编码 6/6、启动冒烟通过、17 个 JS `node --check`、24 个 py `ast`。
- ⚠️ **一处既有断言按事实更新**：`port` 族第一名从 `report` 变成 `support`（177 > 153），
  `test_word_family.py` 里那条断言改为「support / report 占据前两名」并写明原因 ——
  这是**预期的正当变化**，不是回归。
- 版本：`API_VERSION` **V11.28 → V11.30**（后端第二次递增）；`APP_VERSION` → V11.30；
  **前端零功能改动**（只随版本号同步）。

---


### 🧷 V11.29 - 验证层加固（加载顺序单一来源 + ctx 契约检查 + 一处同名变量）

**为什么做这一版**：用户转来一份外部架构评审（6 条意见），让实现方评判「哪些可以采取」。
评判的方式是**先把每条都量一遍**（写 `tests/measure_ctx_surface.py`），结果有 4 处数字与
评审不符或更精确，也发现评审**方向对但药方不对** —— 于是只做量得出来的那几条。

**量出来的事实（都可用一条命令复现）**
- `app.js` 实测 **2,017 行 / 91,763 B**（评审说 1,958，是 V11.28 之前的数）；
  ctx 暴露 **352 个名字 / 124 项关键接口**（评审说 323/102，更旧口径）。
- **耦合的真实形状**：读 `app.js` 核心 ref/方法 **149 个点 / 13 个模块**，
  模块↔模块**只有 42 个点 / 8 个模块** —— `ctx` 主要是**共享状态中心**，不是网状依赖。
  评审说「模块之间表面解耦、其实都依赖一个巨大共享上下文」，方向对；
  但据此主张「拆 app.js / 上契约测试」是错的药方：**该做的是把依赖写下来，不是搬 ref**。
- 评审漏看的第二大文件：`graph-module.js` **1,453 行**（除 `app.js` 外唯一上千行）。
- 评审说「数据构建不透明」成立，但缺的不是「没写」而是**写错了地方**：真命令只在 V10 期的
  `docs/README_full_project.md` / 本文件里，且那里的目录名是 `morpheme/`（**现为 `data_processing/`**）。
  另发现 `data/sources/kaikki.org-dictionary-English.jsonl` 是**0 字节残留**，
  真正的 kaikki 全量在 `data/sources/wiktionary/` 下（3.3 GB）—— 照名字猜位置必踩。

**改了什么**
1. **无头回归的加载顺序不再手抄**（`tests/verify_frontend_headless.js`）：改为**解析 `index.html`**
   （顺序的唯一来源），并新增两项检查 —— 「`js/` 下有文件没被 index.html 加载」（孤儿）
   与「最后一个是 `app.js`」。原来两处各写一份、互不校验：**顺序错在浏览器里是白屏，
   回归却照自己那份跑、照样全绿** —— 本项目「同一件事只许一份实现」的直接违例。
2. **新增 ctx 契约检查**（`tests/check_ctx_contract.py` + 快照 `tests/ctx_peer_contract.json`）：
   把 42 个「模块↔模块」依赖点冻结，提供方改名/删导出、或依赖面悄悄扩大都要变红；
   并要求「悬空读」为空。分析逻辑与 `tests/measure_ctx_surface.py` **共用同一份实现**。
3. **关键接口清单 124 → 128 项**：补进 4 个**被跨模块读取却一直不在清单里**的名字 ——
   `switchTab` / `getDailyQuota` / `saveVocab` / `currentScopeName`。
4. **`frontend/vue_latest/js/ai-module.js`**：`playAISound` 里的局部 `var ctx` → **`actx`**。
   同文件 L185 的注释写着「V11.7 参数改名 `audioCtx`，避免遮蔽工厂参数 `ctx`」——
   **同一个函数里当年只修了一半**，漏了局部变量。它让 6 个 AudioContext 的 API
   （`createGain` / `currentTime` / `destination`…）被静态分析当成 ctx 依赖。
5. **`README.md` 新增 §5.3「主库怎么来」**：三段链条（原始语料 → 中间 jsonl → 统一索引 → 主库）
   与两个脚本的必填参数，并在 §1.3 加指针。

**验证**
- **假绿检验（本次新增 3 项，全部单独跑、各自 md5 逐字还原）**：
  ① 把 `index.html` 里 `app.js` 挪到中间 → 回归必须红（"最后一个必须是 app.js"）；
  ② 删掉 `index.html` 里某个模块的 `<script>` → 回归必须红（孤儿检测）；
  ③ 把提供方 `ai-module.js` 的 `switchTab` 改名 → `check_ctx_contract.py` 必须红（漂移检测）。
- **反向验证**（证明新断言不是摆设）：契约检查在**改 `actx` 之前**先跑过一次 ——
  它如实报出 6 个「悬空读」（exit 1）；改名后转绿（exit 0）。顺序检查同理：改前它拿的是手抄件。
- 其余全绿：无头 **19 节** exit 0（352 名 / **128 项**）、翻译 14/14、词族 79/79、
  同步 16/16、编码 6/6、启动冒烟通过、17 个 JS `node --check`。
- ⚠️ **这不是一次产品功能迭代**：界面行为零变化（唯一前端改动是纯改名）。
  `APP_VERSION` 随代码走位到 V11.29，**`API_VERSION` 保持 V11.28**（后端这一版没动）。

**已知遗留 / 不做的**
- **不搬 ref**：把 121 个 ref 的声明位置从 `app.js` 挪进各模块 = 无类型 + 无构建下的白屏风险，
  收益只是「更好看」。改成写清单 + 契约检查，等真有第二个人接手再谈。
- **不上构建**：ES Module / 打包器会把「改完刷新即可」这个最大效率来源换掉，
  静态依赖分析的需求用契约检查补（评审也认同无构建是刻意选择）。
- README 里的历史注意事项（`archive/` 勿引用、`/api/stats` 版本会落后、`morphemes` 名不副实、
  移动端未适配）**保留在原地**：它们是挂在对应条目旁的提醒，读者正好在那里需要它；
  挪去 `AGENTS.md` 反而要跨文件跳（评审第 6 条，评为收益最低，未采纳）。

---

### 🧩 V11.28 - 词根 / 词缀判定（词缀不许再冒充词根）

**背景**：V11.18 把词族**排序**修对了（常用词优先），但没检查过「词根本身对不对」。
这一版是顺着「词族学习路径进阶」去量产出时发现的**真缺陷**，不是新功能：

`stem_of()` 会把派生词缀也归一成「词干」。于是它们被当成词根，**冒充起同族关系**：

- `happiness` 的词根是 `happ` + **`ness`** —— 而 `ness` 挂着 **10,848** 个词，
  按「常用词优先」一排，它的「同族词」就成了
  `business(366) / darkness / weakness / consciousness / witness / illness…`，
  真正该学的 `happy(96)` 被挤在第一页之外；
- `portable` 的词根是 `port` + **`abl`**（4,208 词）→ 同族词成了
  `available / able / considerable / reasonable / unable / remarkable`；
- `careless` → `less`(3,804) → `less / unless / nevertheless / regardless`；
- `movement` → `ment`(1,310) → `abandonment / abasement / abridgement…`。

**实测**（`tests/measure_family_quality.py`，写死 40 个词）：**11/40 = 28%** 的词根里
混着这类可疑词干 —— 也就是说接近三成的词，词族给的是错的。

**两条判据（都是量出来的，不是拍脑袋）**

1. **规模上限 `MAX_ROOT_FAMILY = 1400`**：82 个真词根样本实测最大是 `pseud`=**1292**，
   而词缀/重构形最小是 `bil`=**1451** / `azi`=**1452** / `likaz`=**1467** ——
   `[1292, 1451]` 这一段是**空的**，1400 就落在这条缝里。
   上限还能一次兜住**没法枚举**的东西：PGmc/PIE 重构形 `yet`(6217) / `idd`(3081) /
   `atjan`(2675) / `assuz`(2674) / `ehyet`(1863)… 没人能列全，但规模都很大。
2. **词缀表（14 条）只补 674–1394 这一段**：这一段词缀与真词根**混在一起、规模本身分不开**
   （`hood` 674 是后缀，可 `phot` 1181、`form` 665 都是真词根）。
   超过上限的那批（`ness` / `lik` / `abl` / `less` / `ant` / `alis` / `ally`…）不必逐个列，判据 1 已覆盖。
   表内容：`hood / ment / ship / som / ical / ability / acioun / iser / isen / ist /
   trans / under / counter / poly`。

**⚠️ 一个差点犯下的错（值得单记）**：项目里本来就有 `rules/morpheme_variant_rules.json`
（15 前缀组 + 10 后缀组），第一反应是直接拿来当停用表。**一量才知道不行** ——
它列的是**前缀**变体，而实测这些前缀词干的规模都很小、**恰恰是合法的具体词根**：

| 词干 | 规模 | 它的成员是什么 |
|---|---:|---|
| `sum` | 91 | absume / **assume** / assumption / consumable —— 拉丁 *sumere*「取」这一族 |
| `por` | 103 | acanthopore / aquaporin / biopore —— *pore* 族 |
| `com` | 68 | become / came / come —— *come* 族 |
| `con` | 86 | cone / conal / conation —— *cone* 族 |

一刀切丢掉会**毁掉真词族**。它 15 组前缀里只有 `super` / `inter` / `trans` 三组规模 >800，
而这三个都已落在判据 1 的上限里。→ **「项目里已有的清单」不等于「能直接拿来用的清单」。**

**改法**：`classify_roots()` 把词根分成「能当词根用」与「其实是词缀」两拨；
有干净词根就只用干净词根，**整族只剩词缀时如实降级成 `family_kind='affix'`**并在界面上说明
（照常给结果，不凭空少一个词族，但明说「共享的是词缀、未必同源」）。
被判掉的词根连同**规模与理由**通过 `roots_ignored` 一并返回 —— 静默少几个词根，
用户只会以为功能坏了，这和静默污染一样不可接受。

**效果**（同一份 40 词样本，前后对照 `outputs/v11.28-词族质量/before.txt|after.txt`）：

| 词 | 修之前 | 修之后 |
|---|---|---|
| `happiness` | business / darkness / weakness | **happy / happen / happening** |
| `kindness` | business / kind / weakness | **kind / mankind / kindly / unkind** |
| `portable` | available / able / considerable | **report / portion / transportation** |
| `readable` | available / able / reasonable | **reading / spread / reader / readily** |
| `careless` | less / care / unless / nevertheless | **care / careful / carefree / caring** |
| `movement` | … | **move / remove / movable** |
| `transport` | …（transfer / transit 混进来） | port 一族 |

可疑词干占比：**11/40 (28%) → 0/40 (0%)**。

**改动**
- `web_service/word_family.py`：新增 `MAX_ROOT_FAMILY` / `AFFIX_STEMS` /
  `_stem_sizes()` / `classify_roots()`；`get_family()` 增加判定与降级分支，
  返回体加 `roots_ignored` / `family_kind`；CLI `--query` 打印判定结果。
  ⚠️ 顺手避开一个真陷阱：过滤循环里原本有个局部变量叫 `usable`，会和新的外层 `usable` 撞名
  （循环最后一次迭代的值会把它覆盖掉）—— 已改名 `ok_stems`。
- `frontend/vue_latest/js/family-module.js`：接 `family_kind` / `roots_ignored`，换词时一并清空。
- `frontend/vue_latest/index.html` + `css/style.css`：面板上显示「已排除」的词根（带规模与
  悬浮说明），`family_kind='affix'` 时给出黄色降级提示；空结果的解释里也说明排除了什么。
- `frontend/vue_latest/js/app.js`：新增 ref `familyKind` / `familyIgnored`；
  `APP_VERSION` → V11.28。
- **`web_service/web_api.py` 的 `API_VERSION` → V11.28** —— ⚠️ **这一版后端真的动了**
  （`word_family.py` 在 `web_service/` 下），所以它自 V11.19 起**第一次递增**。
  此前 V11.20～V11.27 全是纯前端，一直停在 V11.19。

**验证**
- `tests/test_word_family.py`：**49 → 79 项**。新增第 11 节（纯函数三分支 + 混合 +
  **反向约束：`sum`/`por`/`com`/`con`/`red` 不许进词缀表**）与端到端断言
  （happiness 必须含 happy、不得含 business；portable 不得含 available；
  careless 不得含 unless/nevertheless；movement 不含 ment）。
- `tests/measure_family_quality.py`（**新增**）：写死 40 个词的产出测量，前后对照可复现。
- `tests/_falsify_v1128.py`（**新增**，7 项）：A 撤判定 / B 上限放到无穷 / C 清空词缀表 /
  **D 反向约束（把真词根 `sum` 误当词缀，证明那条断言确实会红）** / E 撤 `roots_ignored` /
  F 前端不接判定 / G 换词不清状态 —— 7/7 命中，撤改后 `md5` 逐字还原。
- 无头 harness：新增 **11.7**（正常+排除、降级、换词清空），**19 节** exit 0，
  暴露名字 350 → **352**，关键接口 122 → **124**。
- 其余全绿：翻译契约 14/14、词族 79/79、同步 16/16、编码 6/6、启动冒烟通过、
  17 个 JS `node --check`、HTML 平衡 div 371/371 · button 93/93 · span 200/200 · template 9/9。

**已知遗留**（这一版没修，如实记下）
- `_ENDINGS` 会**过度剥离**：`care` → `car`（把 'e' 当拉丁语尾剥掉），
  于是 `careless` 的同族词里混进 `card(29)`。属另一类缺陷（词干归一的边界），本版未动。
- 3 字母的黏着词根查不出来：`stem_of('sum')` 因 `_MIN_STEM=4` 返回空，
  所以 `sum` 自己查不到那一族（91 个词挂在 `sum` 词干下，但要从 `assume` 那侧才够得着）。
  实测「改前也是空」，不是本版引入的回归。

---

### ✂️ V11.27 - 例句挖空填空（第三个题型 + Anki 挖空卡导出）

**为什么做这一版**：编号任务全部收尾后，用户说「我们进行下一步吧」，把选择权留给实现方。
两个候选是「例句挖空填空」与「词族学习路径进阶」。选前者的理由是**数据早就在库里**：
主库 `words.examples` 有 **327,172** 条有例句的词条（kaikki 290,038 / wordnet 37,134），
占全部 **2,380,743** 词条的 **13.7%**；后端 `/api/word/<w>/metadata` 与前端
`WordAPI.getWordInfo()` 从 V11.3 起就把它取回来了 —— 缺的只是「怎么把它变成一道能做的题」。

前两个题型（choice 英→中、spell 中→英）测的都是「词 ↔ 释义」，
而真实阅读里遇到的是**词在句子里**。挖空补上这一层：给一句真实英语句子，
把目标词挖掉，让人填回来 —— 语境记忆 + 主动检索叠加。

**这一版真正的工作量在「原始例句不能直接用」**

不是"把字段显示出来"。把真实例句捞出来逐条读，发现**四类真问题**，每类都落成一条过滤规则：

| 问题 | 现场例子 | 处理 |
|---|---|---|
| 例句常常是**一整段**（多句挤在一个字符串里） | 一个字段里三句话 | `splitSentences()` **先切句** |
| 有些例句**根本不含该词** | `biological` 的第一条是讲 baboons 的 | 整词校验；不含就丢 |
| **古体排印**（长 s `ſ` / 连字 `ﬀﬁﬂ`） | `impoſſible`、`cloſely` | 一出现就丢（字符本身就会让人懵） |
| 编者**省略标记** | `[…]` / `[...]`，句中段被删 | 一出现就丢（再挖一个空就歧义） |

**「先切句再筛」不是风格偏好，是量出来的**（`node tests/measure_cloze_coverage.js`，
固定窗口各 1516 词，可复现）：

| 样本 | 直接筛（整条不切句） | 先切句再筛 | 提升 |
|---|---|---|---|
| 常用词（Brown 词频 2000 名之后取 1516 个） | 65.2% | **69.8%** | +4.6 pp |
| 全库窗口（`words` ORDER BY rowid OFFSET 150000） | 24.4% | **28.3%** | +3.9 pp |

两个样本差这么远，是因为全库窗口里混着大量 kaikki 的生僻屈折形，它们的例句本就残缺；
**看可用率要看"常用词"那一行**。另外常用词样本里还有 **282/1516 = 18.6% 的词主库里根本没有例句** ——
那是数据缺口，筛不出来，界面照实说（见下）。

**⚠️ 机验全绿之后，靠"读真实产物"又抓到四个缺陷**

这一条要单独记：19 节无头回归 + 11 条过滤逐条断言**全绿**时，我把真实导出的挖空卡打开读了一遍，
又发现四类单测里没想到的句子 —— 全部补成过滤规则（`BRACKETS` / `VERSE_SEP` /
`quotesBalanced` / `BLOCKED_CONTENT`）：

| 缺陷 | 现场例子 | 后果 |
|---|---|---|
| 方括号**编者补字** | `[They] export honour from a man…` | 挖空后括号里的词也算答案，题不成立 |
| **引号不配对**（引文被截断） | `"Historians, you think," said Miss Tilney, "are not happy…` | 句子不完整，读起来像 bug |
| **诗句换行标记** | `… / … / …` | 那不是句子，是排版 |
| **露骨内容** | 实拍到若干句 | 不该出现在学习材料里 |

代价是**刻意**的：同一测量脚本里把后补四条去掉，可用词从 1058 涨到 1066（+8 个 = +0.5 pp）——
**宁可少 8 个词，也不要一道烂题**。这正是 `AGENTS.md` §6「测试全绿 ≠ 结果能用」的又一次复现。

**确定性择优：同一份输入必须挑出同一句话**

候选句按「出现次数最少 → 长度最接近 80 → 原始顺序」排序取第一条。
理由不只是好实现：**不确定的输出没法写断言**，用户也会遇到「刚才还能出的题，重来就没了」。
`pickClozeSentence` 是纯函数，第 19 节直接钉住。

**出题流程**（`cloze-module.js`，纯逻辑 + 取数；状态机仍在 `quiz-module.js`）

```
quiz 面板「✂️ 例句挖空」→ startClozeQuiz()
   ├─ 取词：复用测验既有选词（当前范围 / 错题 / 未掌握）
   ├─ fetchClozeSentences(words)：并发 4 条泳道逐个取 /api/word/<w>/metadata
   │     每词：examples → splitSentences → isUsableClozeSentence
   │           → pickClozeSentence → buildClozeItem（切成 parts，标出哪个片段是空）
   └─ 三类结果**分开计数**：出题的 / skipped（无可用句）/ failed（查询失败，可重试）
```

**空结果不许伪装成"这组词没问题"**：一条题都出不来时 `quizFinished` **不许**置真
（置真＝跳结算页，看着像"答完了"），而是留在 loading 面板并用 `clozeEmptyReason()`
说清原因：哪个范围是空的 / 库里确实没有可用例句 / 是查询失败。
（`skipped` 与 `failed` 也**分开**告诉用户 —— 混成一个数会让人以为"这些词都不行"。）

**Anki 挖空卡导出**（`anki-module.buildAnkiClozeTsv`）

- 文件头用 `#notetype:Cloze` + `#columns:Text` —— **单列是硬要求**（Anki 会丢掉多余列）。
- 顺序有硬约束：`#separator` 必须在 `#columns` **之前**，否则 Anki 认不出这个文件。
- 正文是 `… {{c1::port}} …` 的 Cloze 标记；一个词在一句里出现多次就编 `c1 / c2 / …`。
- **两层空导出守卫**：调用方（无题 → 不生成文件）**和**格式层（`buildAnkiClozeTsv` 返回 `''`）。
  只在一层拦，另一层将来被别的调用方复用时又会漏。

**新增的一条硬规矩：自己的导出不许被自己导入**

挖空卡正文是 `{{c1::port}}`，用户很容易把它当词表再导回来 ——
朴素解析会把 `{{c1::port}}` 读成一个"单词"，**不报错、不白屏**，只悄悄塞进一堆垃圾。
所以解析器（`parseVocabText` 认 `#notetype:Cloze`）与导入入口（`importWordsFromText`）
**各拦一道**，并且给人话：「这是 Anki 挖空卡文件（例句挖空），不是词表…」。

**改动**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/cloze-module.js` | **新增**：`splitSentences` / `isUsableClozeSentence` / `pickClozeSentence` / `buildClozeItem` / `buildHint` / `clozeAnswerMatches` / `fetchClozeSentences` / `clozeEmptyReason` / `exportClozeAnki` … |
| `frontend/vue_latest/js/quiz-module.js` | 第三个题型 `cloze`：`startClozeQuiz()`（异步取数 + 进度 + loading 面板），`submitAnswer` 走 `clozeAnswerMatches`，**答对照样进 SM-2** |
| `frontend/vue_latest/js/anki-module.js` | 新增 `buildAnkiClozeTsv` / `clozeCardText` / `ankiFileName` / `clozeRejectReason`；`parseVocabText` 认 `#notetype:Cloze` 并**拒绝**；`exportFileName` 转发到 `ankiFileName` |
| `frontend/vue_latest/js/vocab-module-v2.js` | 新增 `parseVocabDoc`（带 meta 的完整解析），`parseWordList` 转发；被拦时置 `importBlockedReason` 并返回 0（**不许**报"成功导入 0 个单词"） |
| `frontend/vue_latest/js/app.js` | `APP_VERSION → V11.27`；新增 cloze 系列 ref 与 `importBlockedReason`；创建 cloze 模块（在 quiz **之前**）；导入入口先拦挖空卡 |
| `frontend/vue_latest/index.html` | 引入 `cloze-module.js`；✂️ 模式卡 + 挖空题面（`v-for` parts）+ loading 面板 + 覆盖度/导出区；导出提示条**移到最外层** —— 导出按钮在词表面板里，提示条放在面板内会被裁掉 |
| `frontend/vue_latest/css/style.css` | `.anki-export-toast` 改 `position:fixed`；新增 `.quiz-loading` / `.cz-*` 约 100 行 |
| `tests/verify_frontend_headless.js` | 新增**第 19 节**（19.1～19.11）；`FILES` → 17 个、工厂 +1、关键接口 +20 |
| `tests/_falsify_v1126.py` | 抽出共享驱动 `run_checks(checks, files, label)` 与 `FILES` 表，供两版复用（自身不再重复实现）；**并加硬：动文件前先整体预检片段、装 SIGTERM/SIGINT 处理器** —— 见下方「本版踩到的一个真事故」 |
| `tests/_falsify_v1127.py` | **新增**：假绿检验 8 项 |
| `tests/measure_cloze_coverage.js` | **新增**：可复现的覆盖率测量（上表两个样本 + 后补四条的代价） |

**本版踩到的一个真事故（值得单记：它差点让一份坏代码被当成好的提交上去）**

跑假绿检验时进程被超时 **SIGTERM** 杀掉，`try/finally` **挡不住信号**，于是
`anki-module.js` 停在「已被改坏、还没还原」的状态 —— 少了两行守卫
（`if (isCloze) rows = [];` 与 `if (!rows.length) return '';`）。

**要命的是此后无头回归 19 节依然全绿**：因为「拒绝挖空卡」还有第三处实现兜着
（`clozeRejectReason` 读 `meta.isCloze`），而删掉的那两道**没有被任何断言单独钉住**。
最终是假绿检验自己报「找不到要改坏的片段」才暴露。

处置：① 手工按检验脚本里的原文逐字还原（还原后 md5 与事故前**逐字节一致**，已复核）；
② 给驱动器加两条防线 —— **动文件前先完整预检所有片段**（缺一条就整体不跑，
避免半坏状态）、**装 `SIGTERM`/`SIGINT`/`SIGBREAK` 处理器**（收到信号先还原再退出）；
③ 把「跑完核 `grep -rn '假绿检验' frontend/vue_latest/js/` 必须为空」写进 `AGENTS.md` §5/§6。
→ 一般化结论：**任何会临时改写工作副本的脚本，都要同时防住「异常」和「被杀」两条退出路径。**

**验证**：无头 harness **19 节 exit 0**，暴露名字 323 → **350**，关键接口 102 → **122** 项全暴露；
`appVersion = V11.27`；过滤逐条 **11/11** 符合预期。
**假绿检验**：V11.26 的 6 项 + **V11.27 的 8 项**全命中，撤改后 `md5sum -c` 逐字还原：

| # | 撤掉什么 | 立刻变红的断言 |
|---|---|---|
| A | 「缩写词后的点不算句末」 | 19.1（`St.` 被切成半句） |
| B | 整词匹配退化成子串匹配 | 19.4（`important` 被当成 `port`） |
| C | 空结果不置失败态 | 19.11（零题却 `quizFinished=true`，看着像答完了） |
| D | `#notetype:Cloze` 文件头 | 19.10（Anki 认不出这个挖空模板） |
| E | 挖空卡的导入守卫 | 19.10（`{{c1::…}}` 被当单词导进单词本） |
| F | 空导出第一层守卫（调用方） | 19.9（谎报"已导出 0 个"并生成空文件） |
| G | 空导出第二层守卫（格式层） | 19.9（同上，另一层） |
| H | 露骨内容过滤 | 19.3（露骨句进了题库） |

其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
**17 个** JS `node --check`、HTML 标签平衡 div 369/369 · button 93/93 · span 196/196 · template 9/9。

服务端**一行未动**（`web_service` 4,055 / `data_processing` 7,282 / `morpheme_processing` 1,954
与 V11.26 完全一致），所以 `API_VERSION` 仍停在 V11.19（递增规则见 `AGENTS.md` §1）。

---

### 🔄 V11.25 - 词表导入导出 Anki / CSV（T5：让单词本能进能出）

**背景**：T5 从很早就挂在队列里（「能导出 Anki 可导入的格式，也能从 Anki 导出文件导入」），
一直是低优先级。T4 全部收尾后它是队列里唯一的成体系功能项，按用户定的顺序「T4 之后再看 T5」开工。

**导入这一半不是「接一个按钮」而已**：V11.9 的解析器按「首列=单词、其余=释义」切，
拿 Anki 导出的文件来喂会**静默读错**：

| Anki 文件的写法 | 朴素解析的后果 |
|---|---|
| 第 3 列是 `tags`（`#tags column:3`） | 标签被当成释义的一部分，混进释义里 |
| 释义含分隔符 → 被 `""` 包住 | 一个字段被劈成两个，释义被截断 |
| `#html:true` → 字段是 HTML | `<br>`、`&amp;` 原样留在释义里 |
| 第 1 列是 `notetype`（`#notetype column:1`） | 把笔记模板名当成了单词 |

所以做成**一份**解析实现 `parseVocabText`（`anki-module.js`），
`vocab-module-v2.parseWordList` 直接委托过去 —— 不保留第二套规则。
两份实现迟早分叉，而分叉的后果是「预览说 10 个词、真正导入只有 8 个」。

**Anki 文件头规范（Anki 2.1.54+，2.1.55 起默认启用）**

`#key:value` 成对写在文件顶部。本版认其中这些：
`separator` / `html` / `columns` / `deck` / `notetype` / `tags column` / `deck column` /
`notetype column` / `guid column`。
⚠️ `#separator` 必须写在 `#columns` 之前（列名按刚设定的分隔符拆）。
早期版本的 Anki 把这些行当注释忽略，所以写了不会让文件变不可导入。

**导出这一半：两列，且只有两列**

导出的 Anki 文件是 **两列**（`单词` / `释义`），音标并进释义开头（`/pɔːrt/ n. 港口`）：

```
#separator:Tab
#html:false
#columns:单词	释义
#deck:全部单词
#tags:vocab-agent
port	/pɔːrt/ n. 港口，港口城市
```

**为什么不多给一列音标**：Anki 的 Basic 模板只有 Front / Back 两个字段。
给三列，第 3 列会被**丢掉**（Anki 文档：「多余的内容不会被导入」）——
等于白导。两列则不用改映射就能直接用。

两种格式：

| 格式 | 用途 | 要点 |
|---|---|---|
| `单词本_<范围>_<日期>.txt` | 拖进 Anki | Tab 分隔 + 文件头；无 BOM（Anki 只要求 UTF-8） |
| `单词本_<范围>_<日期>.csv` | Excel / Numbers / Sheets / Anki | 逗号分隔 + **UTF-8 BOM**（不加，Windows Excel 打开就是乱码）；同样带文件头，所以 Anki 也能直接吃 |

**导入时的三条硬规矩**

1. **弹性和兼容：不声明分隔符时逐行嗅探**。用户手写的词表经常混着来
   （`biology 生物学` 与 `sad,伤心的` 同文件）—— 若整文件定死一个分隔符，
   第二行会被读成「整个词」，释义直接丢。旧行为一个都没改。
2. **音标不再丢**：释义**以** `/…/` 或 `[…]` 开头时提取为音标（旧版是剥掉丢弃）。
   不这样做，我们自己导出的文件再导回来音标就没了。
3. **空的就什么都不产出**：当前范围没有词时**不生成文件**、只给红色提示。
   导出一个只有表头的空文件，用户到 Anki 里才发现，比当场被拦住更糟。

**⚠️ 转义必须两边配对（这一版最容易被写歪的地方）**

导出时「含分隔符/引号/换行的字段要加引号、内部引号写成两个」，
导入时「引号内的分隔符不算分隔符、两个引号还原成一个」——
**这两条是同一个约定的两半**，只写一半就会出这种事（真实发生在假绿检验里）：

- CSV 导出没给含**全角逗号**的释义加引号 → 导入时 `，` 被当分隔符 →
  `n. 港口，港口城市` 变成 `n. 港口 港口城市`（词没串，标点串了，最难发现的一类）。
- TSV 没给含 `"` 的字段加引号 → 释义**以**引号开头时（`"引号开头" 测试`）
  Anki 会把它当成被引起来的字段 → `引号开头 测试`，**引号被吃掉**。

所以测试里专门有一条**往返不变量**：导出 → 再导回 → 词 / 音标 / 释义**逐字一致**。
它同时钉住「导出转义」和「导入还原」两侧；只测一边必然漏掉不对称。

**顺手消掉的重复实现**：`sanitizeFileName` / `triggerDownload` / `downloadTextFile`
搬进 `utils.js`，图谱导出（V11.20）改为复用 —— 「哪些字符在文件名里非法」这种规则
只留一份，不然迟早有一处漏掉某个字符。图谱导出本节的 3 条断言在重构后仍全绿。

**改动**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/anki-module.js` | **新增**（`createAnkiModule`）：`parseVocabText` / `describeVocabFile` / `buildAnkiTsv` / `buildCsv` / `foldMeaning` / `stripHtml` / `sniffSeparator` / `splitRow` / `csvField` / `exportFileName` / `currentScopeName` / `exportVocab` |
| `frontend/vue_latest/js/vocab-module-v2.js` | `parseWordList` 改为委托 `ctx.parseVocabText`（缺模块时**显式抛错**，不静默返回空）；导出 `wordsInActiveDeck` |
| `frontend/vue_latest/js/utils.js` | 新增 `sanitizeFileName` / `triggerDownload` / `downloadTextFile` |
| `frontend/vue_latest/js/graph-module.js` | 导出改用上面的共享实现（行为不变） |
| `frontend/vue_latest/js/app.js` | 新增 `ankiExportMsg` / `ankiExportErr` refs；创建 `ankiModule`（排在 `vocabModule` 之后）；文件读取提示改用 `describeVocabFile`；`APP_VERSION → V11.25` |
| `frontend/vue_latest/index.html` | 单词本头部加「📤 Anki」「📤 CSV」；导出提示条；导入面板补「支持 Anki 导出文件」说明 |
| `frontend/vue_latest/css/style.css` | `.export-btn` / `.anki-export-toast` |
| `tests/verify_frontend_headless.js` | 新增**第 17 节**（17.1～17.10）；`FILES` 加 `anki-module.js`；`need` 名单 +8 |

**验证**：无头 harness **17 节 exit 0**，暴露名字 306 → **321**，关键接口 **85** 项全暴露。
**假绿检验 5 次全命中**：

| # | 撤掉什么 | 立刻变红的断言 |
|---|---|---|
| A | 逐行分隔符 → 退回「整文件一个分隔符」 | 17.1（`sad,伤心的` 释义丢失） |
| B | `#tags column` 的 `continue` | 17.4（标签混进释义） |
| D | CSV 导出对全角逗号不加引号 | 17.9（`n. 港口，港口城市` → `n. 港口 港口城市`） |
| E | 空范围守卫 | 17.10（报「✅ 已导出 0 个单词」并生成空文件） |
| F | TSV 导出对 `"` 不加引号 | 17.8 / 17.9（`"引号开头" 测试` → `引号开头 测试`） |

五次撤改后 `md5sum -c` **跨文件逐字还原**。
其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
**16 个** JS `node --check`、HTML 标签平衡 div 350/350 / button 91/91。

---

### 🛡️ V11.26 - 本地存储形态加固（不让一份坏数据把整个单词本变成空的）

**这一版修的是 2026-10-16 16:45 浏览器全量验收挖出来的第二个断层**（第一个是 V11.24 的
「⭐ 收藏与单词本两套存储」）。当时的记录只有一句话：「localStorage 数据形态不校验，
数组形态会让复习静默失效」—— 这一版把它落成代码。

**故障长什么样（关键是：全程不报错）**

`vue_vocab_words` 里躺着一个 `[]`（「空单词本」最容易被写成的东西）时，旧代码是
`vocabWords.value = JSON.parse('[]')` —— 直接塞。于是：

1. 所有 `Object.keys(vocabWords.value)` 拿到**空列表** → 今日复习 / 学习曲线 / 报告全空；
2. 加词是 `vocabWords.value['port'] = {...}`，落在数组的**非索引属性**上，
   `JSON.stringify([])` 不会带上它们 → **「加词成功、刷新就没了」**，
   而且 `addToVocabBook` 老老实实返回 `true`。

`vue_demo_history` 更严重：那处是裸的 `JSON.parse(localStorage.getItem(...) || '[]')`，
**连 try/catch 都没有** —— 存坏一次就是 setup 期抛错 = **整站白屏**，
用户根本不知道是搜索历史把它搞崩的，除了自己去清站点数据没有别的自救路径。

**改法：凡把外部数据整块塞进状态，先验形态**

范围就是三个入口，一个不多一个不少：`loadVocab`（localStorage 三键）、
`syncPull`（后端响应 —— 它的形态同样不归前端管）、`searchHistory`（同样是 localStorage）。

- 形态不对 ⇒ **不塞**（返回空值，应用照常启动）+ 原文备份到 `<key>__bak` + `console.warn`；
- 并且**必须把这件事显示出来**：顶部横幅 `storageNotice`（不自动消失、点击可关）。
  理由很直白 —— 静默重置等于替用户销毁了他自己攒的数据，他连「东西去哪了」都不知道。
- 好数据**不许被连坐**：合法值要原样保住，只有脏值才回落到默认。
  这条同样重要，一刀切清空和静默污染一样是丢数据。

**两处「值级」校验**（顶层形态对，里面照样能坏）

- `sanitizeVocabSettings`：`wordsPerDay` 存成 `'abc'` 会让计划页一路算出 NaN（不报错，数字全乱）。
  现在数字键必须是有限数字才认，`stage` 必须是非空字符串，`lastStudyDate` 只接受 `null` 或字符串，
  其余落回 `VOCAB_SETTINGS_DEFAULTS`（默认值也因此从 app.js 提到 constants.js，只留一份）。
- `ensureSm2Fields`：补 `history` 必须数组（否则 `markWordReviewed` 在 `w.history.push` 上直接抛错，
  「记得」按钮点了没反应）、`reviewCount` 必须能当数字（`++` 得到 NaN 会让统计静默变空）、
  `mastered` 必须布尔。
  ⚠️ **`mastered` 不能用 `!!` 一刀切** —— 字符串 `'false'` 和 `'0'` 都是真值，
  会把「没掌握」算成「已掌握」，而掌握率又直接喂给报告页。

**改动**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/utils.js` | 新增 `isPlainObject` / `storeShapeName` / `readStoreJson(key, kind, backupKey)` / `writeStoreJson` / `storeProblemText` / `backupCorruptStore` |
| `frontend/vue_latest/js/constants.js` | 新增 `VOCAB_SETTINGS_DEFAULTS`（默认值从此只有一份） |
| `frontend/vue_latest/js/vocab-module-v2.js` | `loadVocab` / `saveVocab` 走形态守卫；新增 `STORE_KEYS`（键名只写一份）与 `sanitizeVocabSettings`；`ensureSm2Fields` 补字段归一 |
| `frontend/vue_latest/js/vocab-sync.js` | `syncPull` 先验云端响应形态（`words`/`decks` 不是字典就保留本地数据并报错）；本地缓存改写走 `writeStoreJson` |
| `frontend/vue_latest/js/app.js` | `searchHistory` 改走形态守卫（消掉白屏）；新增 `storageNotice` / `addStorageNotice` / `dismissStorageNotice`；`vocabSettings` 默认值引自 constants；历史写入走 `writeStoreJson`；`APP_VERSION → V11.26` |
| `frontend/vue_latest/index.html` | 顶部横幅 `v-if="storageNotice"`（放在最外层 —— 用户可能停在任何一个标签页） |
| `frontend/vue_latest/css/style.css` | `.storage-notice` / `.storage-notice-close` |
| `tests/verify_frontend_headless.js` | 新增**第 18 节**（18.1～18.11）；`need` 名单 +2（`storageNotice` / `dismissStorageNotice`），另把**云同步面板的 15 个名字**也点名（它们靠 `...spread` 进 return，光读 app.js 看不出缺没缺） |
| `tests/_falsify_v1126.py` | **新增**：假绿检验脚本（把每处修复逐个改坏、确认断言变红、再按 md5 还原），本轮 6 项 |
| `tools/_build_v1126_evidence.py` | **新增**：把上面几套验证的**真实 stdout** 收成一个 HTML 证据页（不手写、不修图），随时可重跑刷新 |
| `.gitignore` | 加 `outputs/` —— 生成的证据页 / 导出样例不进版本库，随时可重跑 |

**验证**：无头 harness **18 节 exit 0**，暴露名字 321 → **323**，关键接口 85 → **102** 项全暴露。
**假绿检验 6 次全命中**（`python tests/_falsify_v1126.py`）：

| # | 撤掉什么 | 立刻变红的断言 |
|---|---|---|
| A | `readStoreJson` 的「字典」形态判断 | 18.2（数组被原样当单词本 → 加的词重启后丢） |
| B | 搜索历史改回裸 `JSON.parse` | 18.6（setup 抛错 —— 真实浏览器里就是整站白屏） |
| C | 单条记录的字段归一 | 18.9（`history` 为 null → 复习直接抛错） |
| D | `settings` 的值级校验 | 18.5（`wordsPerDay` 为 `'abc'` 没落回 30） |
| E | 「写不进去」的界面提示 | 18.10（配额满却一声不吭） |
| F | `syncPull` 的云端形态校验（**第三个入口**） | 18.11（服务端返回 `[]` 就把本地单词本覆盖成数组） |

六次撤改后 `md5sum -c` **逐字还原**。
其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
**16 个** JS `node --check`、HTML 标签平衡 div 351/351 / button 91/91 / span 191/191。

**这一版唯一的「非前端」改动**是 `tests/_falsify_v1126.py`（152 行）。
服务端代码**一行未动**：`web_service` 4,055 / `data_processing` 7,282 /
`morpheme_processing` 1,954 / `tools` 527 —— 与 V11.22～V11.25 完全一致，
所以 `API_VERSION` 仍停在 V11.19（递增规则见 `AGENTS.md` §1）。

---

### 📒 V11.24 - 「⭐ 收藏」并入单词本（同一个概念不再有两套存储）

**怎么发现的**：V11.23 之后的**真实浏览器全量验收**（agent-browser 走完曲线 / 测验 / 报告 / 词族 /
翻译失败重试 / 图谱导出 / AI 建议三件套）时，想说「把当前查的词收进单词本」，结果发现**没有入口**。
顺着查下去，是一个典型的「一个概念、两套存储」：

| 界面元素 | 名义上是什么 | 实际写 / 读的存储 |
|---|---|---|
| 详情页「⭐ 收藏」按钮 | 收藏 | `vue_demo_vocab`（一份**独立的**旧列表） |
| 标签页角标（`tab.id==='vocab'`） | 收藏数量 | `vue_demo_vocab` |
| 标签页「我的收藏」**内容** | 收藏列表 | **`vue_vocab_words`（单词本）** ← 另一套 |
| `toggleVocabBook()`（`app.js:1516`） | 加入/移出单词本 | `vue_vocab_words`，**但全站没有任何按钮调它** |

于是：**点收藏，角标会变，但标签页里的单词本一个词都不会多**；想把词加进单词本，
只能绕道「批量导入 txt」或「词族 → 加入当前词表」。函数写好了、注释齐全，就是没接上按钮。

**修法（合并成一套数据，迁移存量而不丢弃）**

1. 详情页按钮改绑 `toggleVocabBook` —— 它本来就是「操作当前查询词」的语义，无需包装；
   状态由一个 computed `inVocabBook` 提供（读 `isInVocabBook(wordInfo.word)`，**唯一数据源**）。
2. 标签页角标改用 `vocabBookCount = Object.keys(vocabWords).length`，与标签页内容同口径。
3. 标签页改名：`我的收藏 ⭐` → **`单词本 📚`**（内容一直是「📚 单词本」面板，名字该跟内容一致）。
4. 删除 `vocabList` / `isInVocab` / `addToVocab` / `removeFromVocab` / `clearVocab` 整套旧实现
   （`removeFromVocab` / `clearVocab` 其实**从未被任何模板引用**，是死代码）。
5. `vocab-module-v2.js` 新增 `migrateLegacyFavorites()`：启动时把旧列表**迁入**单词本；
   原键改名为 `vue_demo_vocab.migrated` **留作备份**（不销毁）；单词本里已有的同名词不动；
   迁入条数 > 0 时在单词本面板顶部给一条可关闭的提示。

**⚠️ 两条边界（都拿测试钉住了）**

- **形态不认识的数据，一个字都不许动**：`localStorage` 里若不是「JSON 数组」，
  `migrateLegacyFavorites()` 直接返回 0 并**保留原键**（没把握时不动用户数据）；
  是空数组则视为「旧收藏本来就是空的」，清掉键即可。
- **迁移不许覆盖已有词**：走 `addToVocabBook()`（它自带「已存在返回 false」），
  不是直接赋值。直接赋值会把用户填过的**释义、音标、复习进度、词表归属**全抹掉。

**改动**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/vocab-module-v2.js` | 新增 `migrateLegacyFavorites()`（含 `LEGACY_FAV_KEY` / `LEGACY_FAV_BAK`）并导出 |
| `frontend/vue_latest/js/app.js` | 删旧收藏五件套与 `vocabList`；新增 `inVocabBook` / `vocabBookCount` computed、`legacyFavNotice` / `dismissLegacyFavNotice`；`loadVocab()` 之后调迁移；tabs 改名；`APP_VERSION → V11.24` |
| `frontend/vue_latest/index.html` | 按钮 → `toggleVocabBook` + `inVocabBook`；角标 → `vocabBookCount`；单词本面板顶部加迁移提示条；标签页注释改名 |
| `frontend/vue_latest/css/style.css` | 新增 `.legacy-fav-notice` / `.legacy-fav-close` |
| `tests/verify_frontend_headless.js` | 新增**第 16 节**（16.1～16.7）；`need` 名单 +5 |

**测试**

- 无头 harness **16 节 exit 0**（新增第 16 节，7 组断言），暴露名字 **306**（删 5 个旧名、加 5 个新名，净 0）
- **假绿检验 3 次，均命中**：

  | 检验 | 注入的错误 | 结果 |
  |---|---|---|
  | A | `vocabBookCount` 退回旧口径（去数 `vue_demo_vocab`） | 16.6 立即 FAIL（角标 0 / 单词本 3） |
  | B | 迁移改成「直接覆盖赋值」，绕过 `addToVocabBook` 的存在性判断 | 16.3 四条 FAIL（释义被清空、音标被旧值覆盖、复习进度归零、词表归属丢失） |
  | C | `inVocabBook` 退回旧口径（去读废弃的旧列表） | 16.7 FAIL（**点一下返回 true「词真的进去了」，按钮却还显示未加入** —— 正是旧 bug 的形状） |

  三次检验后均还原，`md5sum -c` 逐字一致（跨文件比对，非仅本文件）
- 其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
  15 个 JS `node --check` 全过、HTML 标签平衡（div 348/348、button 89/89、span 190/190）

**⚠️ 为什么之前一直没被发现**：这个断层**不报错、不白屏、机验也抓不到** ——
它只是「点了没反应」，而且角标还在变，看上去像成功。
与 V11.23 是同一类：**缺陷在「两个地方的算法不一致」里，而机验只验「跑不跑得通」**。

---

### 🐞 V11.23 - 修「下拉框切词表 → 保存」会写坏词表（V11.22 交付后自查发现）

**怎么发现的**：V11.22 推上远端后做**真实浏览器验收**（此前所有 V11.8 之后的 UI 都只跑过机验），
在下拉框切词表的路径上点了一次「保存」，词表被写成：

| 字段 | 切表前 | 被写成 |
|---|---|---|
| `wordsPerDay` | 2 | **30** |
| `planDays` | 30 | **1** |
| `targetDate` | 2026-11-10 | **2026-10-12**（一个已经过去的日期） |

界面还报「✅ 已保存：每天新学 30 个…目标日 2026-10-12」——不报错、不白屏，只是安静地把计划写坏。

**根因**：模板里的 `<select v-model="activeDeckId">`（`index.html:793` 与 `:903`）
**直接改这个 ref**，根本不经过 `setActiveDeck()`。而 V11.22 只把同步逻辑包在
`setActiveDeck()` 外面（`switchActiveDeck`），于是下拉框这条路完全绕过同步，
输入框里留着上一个范围的数字，一点保存就把这个数字写进了新选中的词表。
**就是 V11.22 自己写下的那句「切表后一保存就写错表」——只是当时只盖住了词表卡片那一条路。**

**修法（一条路，不是两条）**：改成挂在 ref 上的 watcher，成为唯一入口：

```js
watch(activeDeckId, function() { ctx.syncPlanForm(); }, { flush: 'sync' });
```

下拉框 / 词表卡片 / 导入建表 / 程序内改动全覆盖。
`flush: 'sync'` 是为了不出现「输入框显示 30、推算文字按 2 算」的那一帧。
同步逻辑既然已在 watcher 里，那个只做同步的 `switchActiveDeck` 包装层与
setup return 里的 `setActiveDeck` 覆盖**一并删除**（避免两套机制）。

**⚠️ 为什么机验没抓到：无头桩把 watch 吞了**
`tests/verify_frontend_headless.js` 的 Vue 桩里原本写着 `watch: () => noop`。
于是**所有靠 watch 驱动的行为在无头环境里完全是瞎的，而测试照样全绿**。
本版把桩改成真会回调的实现（`flush:'sync'` 同步触发；ref 内部状态放 `WeakMap`，
不改变 ref 对象形状），并新增**第 15.9 组断言**专钉这条路：
**故意不走 `setActiveDeck`、直接改 `activeDeckId`**（下拉框走的就是这条），
断言输入框必须跟上，且切表后保存不得把旧数字写进新表。

> ⚠️ 顺带发现：`app.js:1532` 还有**第二处 watch**（V11.11 云同步自动上传
> `watch([vocabWords, vocabDecks], …)`），同样一直躺在桩里没被测到。
> 修好桩后它才真正进入无头验证范围（`scheduleSync()` 未登录时直接返回，不影响结果）。

**改动**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/app.js` | 删 `switchActiveDeck` 包装层与 `setActiveDeck` 覆盖；新增 `watch(activeDeckId, …, { flush:'sync' })`；导入处改调 `ctx.setActiveDeck`；`APP_VERSION → V11.23` |
| `tests/verify_frontend_headless.js` | Vue 桩 `watch` 改为真实回调（新增 15.9 组断言）；暴露名字不变（306） |

**测试**

- 无头 harness **15 节 exit 0**（新增 15.9，共 5 条断言）
- **假绿检验 2 次，均命中**：
  | 检验 | 注入的错误 | 结果 |
  |---|---|---|
  | A | 撤掉 app.js 的 watcher（回到 V11.22 那个 bug） | 15.9 四条断言立即 FAIL（输入框停在被写坏的 9） |
  | B | 把桩的 `watch` 退回 `noop`（修复仍在） | 15.9 同样 FAIL —— **证明之前的「绿」确实是桩的盲区**，不是代码没问题 |
- **真实浏览器复测**（5099 预览，修复前后各一次）：

  | | 切表前输入框 | 切表后输入框 | 切表后保存结果 |
  |---|---|---|---|
  | 修复前 | 30 | **30**（没跟上，与「按此节奏还需 1 天」自相矛盾） | 词表被写成 30 / 1 天 / 目标日 2026-10-12 |
  | 修复后 | 30 | **2** ✅ | 写 2（正确归一化 planDays=3、目标日=建表日+3） |

- 其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
  15 个 JS `node --check` 全过、HTML 标签平衡（div 347/347）

---

### 📅 V11.22 - 每日学习计划（T4 盘点 ④，T4 至此全部收尾）

**起因**：T4 盘点的最后一项。用户在 2026-10-16 12:26 拍板「**补，并入单词本**」。
之前单词本里什么都有，唯独缺"今天"：「今日新词」「今日复习」各是一个标签页，
但没人把两边合起来说「今天一共就这些、已完成多少、还剩多少、逾期了几个」；
Deck 的 `planDays` 只在导入那一刻定过一次，之后**既看不到也改不了**。

**顺手修掉的三处口径缺陷（都是"界面上写的数字和它真正的行为不符"）**

| # | 现象 | 根因 | 现在 |
|---|---|---|---|
| 1 | 界面上写着「每天 N 个新词」，但学满 N 个后清单**立刻又冒出 N 个** | `getTodayNewWords()` 只按配额截断，不看今天已学多少 —— 「每日配额」实际是**每批配额** | 扣减今日已学（`countNewLearnedToday()`），学满即清空 |
| 2 | 选了词表后，顶部「今日待学」与「今日新词」列表长度对不上 | `getVocabStats().newToday` 的配额取全局 `vocabSettings.wordsPerDay`，不是当前词表的 `wordsPerDay` | 与列表同源（`getDailyQuota()`） |
| 3 | 顶部词数统计是**全库**的，两个清单是**当前词表**的 | `getVocabStats()` 遍历 `vocabWords` 全量 | 改走 `wordsInActiveDeck()`，与清单、计划页同口径（`streak` / `totalReviews` 仍是全局 —— 那是"你"的习惯统计，刻意不分词表） |

**改了什么**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/plan-module.js` | **新增**（约 370 行）：`createPlanModule`，含取数、恒等式、预测、规则型提示、保存校验 |
| `frontend/vue_latest/js/vocab-module-v2.js` | 新增 `countNewLearnedToday()` / `countReviewedToday()`；`getTodayNewWords()` 扣减今日已学；`getVocabStats()` 改按当前词表口径 |
| `frontend/vue_latest/js/app.js` | 新增 3 个 ref（`planFormDailyNew` / `planMsg` / `planErr`）接进 ctx 与 setup return；模块在 `reportModule` 之后创建；包一层 `setActiveDeck`（切表同时同步输入框）；`APP_VERSION → V11.22` |
| `frontend/vue_latest/index.html` | 加 `<script src="js/plan-module.js">`（report 之后、ai-advice 之前）；子标签新增「📅 每日计划」（带剩余任务角标）+ 整页面板 |
| `frontend/vue_latest/css/style.css` | `.plan-*`（约 150 行） |
| `tests/verify_frontend_headless.js` | 加载 14 → **15** 个模块；新增**第 15 节**（15.1–15.8） |

**计划模型（与 vocab-module-v2 共用同一套口径，不另起一套）**

| 量 | 定义 |
|---|---|
| 范围 | 当前词表；未选词表则「全部单词」 |
| 每日新词数 | `Deck.wordsPerDay`（无词表则 `vocabSettings.wordsPerDay`）—— 页面上**唯一可改的旋钮** |
| 今日新词目标 | `min(每日新词数, 未开始学的 + 今日已学)` |
| 今日新词已完成 | 今天**首次**复习过的词数（`history[0].date === today`，且 history 完整） |
| 今日新词待完成 | `getTodayNewWords().length` |
| **恒等式** | **目标 = 已完成 + 待完成**（新词、复习各一条，第 15 节逐条钉住） |
| 逾期 | `nextReviewDate < today` 的待复习词，清单按逾期天数倒序，标红 |

页面三段：**⚙️ 计划设置**（改每天新词数，自动反推 `planDays` / `targetDate`）→
**📅 今日任务**（5 个数字 + 新词清单「✓ 学会了」+ 复习清单「😊😐😵」+ 逾期天数）→
**💡 今日提示**（纯规则：逾期几个、是否断更、是否落后于目标日、掌握率）。

**两条设计约束（延续 V11.19 / V11.21 的教训）**

1. **不编数字**：不做「预计需要 X 分钟」这类估算 —— 秒数/速度没有真实依据，写上去就是假数字。
   页面上每个数都能在两处以上对上。
2. **不调 AI**：提示全部是按数据算出来的**事实**，要 AI 出方案走 V11.21 的「🤖 AI 诊断与建议」，两者不重复。

**保存计划的三道闸**

- 只收 1~200 的整数（`abc` / `2.5` / `-1` / 空一律拒，且**一个字段都不许动**）
- 「全部单词」范围只写全局档位，**不许误写到某个词表上**（静默改错对象比报错更难发现）
- 没落后于目标日时点「按目标日调整」直接说明原因，**不静默落回默认值**

**测试**

- 无头 harness **15 节 exit 0**，暴露 **295 → 306** 个名字；加载模块 14 → 15 个
- **假绿检验 6 次，全部命中**（撤修复 → 必须 FAIL → 还原 → diff 逐字一致，md5 `4a1183f9…` / `b3b218da…`）：
  | 检验 | 注入的错误 | 命中 |
  |---|---|---|
  | A | 今日新词不扣减今日已学 | 15.2 FAIL |
  | B | 今日目标漏掉已学部分 | 15.2 边界用例 FAIL（**补用例后才抓到，见下**） |
  | C | 顶部「今日待学」用全局档位封顶 | 15.2 FAIL |
  | D | 保存计划不做范围校验 | 15.4 FAIL |
  | E | 保存后不同步输入框 | 15.3 FAIL |
  | F | 没落后也照改（落回默认值） | 15.7 FAIL |
- 其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、
  15 个 JS `node --check` 全过、HTML 标签平衡（div 347/347）

> ⚠️ **假绿检验这次抓到的不是代码，是测试本身。**
> 第一轮把 `newTarget` 里的 `+ newDone` 删掉，测试**照样通过（exit 0）**——
> 因为紧跟着那句「目标不得小于已完成」把差值兜住了。
> 能区分两种写法的形状**只有一种**：**未开始的新词数正好等于今天已学数**
> （此时正确目标 = 配额，而错误写法会算小 1）。补上这个边界用例后重测立刻 FAIL。
> 没有第 6 次检验，这个"漏测的边界"会一直留在测试里，而测试会一直是绿的。

---

### 🤖 V11.21 - AI 学习建议 / 记忆提示 / 错词分析（T4 盘点 ⑤）

**起因**：T4 盘点里 ⑤ 是「成本低 + 价值明确」的第二项，也是学习闭环缺的最后一环。
此前报告能列出难词 TOP10、测验能列出错题，但**没人回答"所以呢"** ——
学 → 测 → 诊断 → 建议 只差最后一步。后端 `/api/ask` 从 V11.2 就在，缺的纯是前端接线。

**改了什么**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/ai-advice-module.js` | **新增**（约 300 行）：`createAIAdviceModule`，含取数、prompt 组装、两次请求、三个入口 |
| `frontend/vue_latest/js/app.js` | 新增 11 个 ref（`adviceOpen/adviceKind/adviceLoading/adviceText/adviceError/adviceScope/advicePrompt/tipWord/tipLoading/tipText/tipError`），接进 ctx 与 setup return；模块在 `reportModule` 之后创建；`APP_VERSION → V11.21` |
| `frontend/vue_latest/index.html` | 加 `<script src="js/ai-advice-module.js">`（排在 report 之后、family 之前）；报告页新增「🤖 AI 诊断与建议」区；三个单词列表各加「💡 记忆」按钮 + 行内提示框 |
| `frontend/vue_latest/css/style.css` | `.advice-*` / `.tip-*` / `.action-btn.ai-btn`，并给 `.vocab-word-item` 补 `flex-wrap: wrap`（提示框占满整行） |
| `tests/verify_frontend_headless.js` | 加载新模块 + 工厂 + 暴露名检查；新增**第 14 节**（14.1–14.11） |

**三个能力**

1. **学习建议**（旧 `showStudyAdvice` / `generateStudyAdvice`）：把 V11.14 报告的全套数字
   （概况 / 近 7 天 / 记忆强度分布 / 难词明细 / 词表进度）整理成「四段式」提问：
   现状评估 → 存在的问题 → 个性化建议 → 下一阶段目标。
2. **错词分析**（旧 `showWrongAnalysis` / `analyzeWrongWords`）：难词（ef 升序 + 答错次数降序）
   + **最近一次测验错题**（`quizResults`）作为分析对象，要求 AI 从词根词缀 / 拼写相似 /
   语义相近 / 词长 / 多音节几个角度找规律，**每条结论必须引用出现过的具体单词**。
3. **记忆提示**（旧 `getAIMemoryTip`）：单个词 2–3 条记忆法（词根词缀 / 联想 / 形近对比）。

**几个刻意的决定（都不是随手写的）**

1. **旧实现不能照抄 —— 它挑难词用的是不存在的字段。** 旧版三处都写 `w.difficulty === 'hard'`，
   而 V11 的数据结构里**根本没有 `difficulty`**（`grep -rn difficulty frontend/vue_latest/ web_service/vocab_sync.py` 结果为 0）。
   照搬的结果是**永远报「0 个难词 / 0% 难词占比」**——而且它不会报错、不会白屏，
   只会安静地给出一份基于错误数据的建议。新版全部取自 `getStudyReport()`（ef / interval / 答错次数）
   与 `quizResults`。这是"没被测试覆盖的错误 + 无人核对的数字 = 静默错误"的又一例。
2. **失败必须是失败，空数据不许问 AI。** 五种情况一律**不渲染内容**：
   AI 未启用、单词本为空、没有难词也没有错题、后端非 2xx、网络异常。
   前三种在**发请求之前**就拦下（AI 对着空数据只会编），后两种把原因原样透出来
   （HTTP 状态 + 后端 `error` 文本）。**任何失败路径下 `adviceText` 都必须为空** ——
   这一条是 V11.19 那次教训的直接延续，升级成了通用规则：**失败绝不允许伪装成成功。**
3. **把发给 AI 的数据摊开给用户看**：`advicePrompt` 存在，模板里是一个
   「查看发给 AI 的原始数据」的 `<details>`。建议如果不对，用户能立刻看出是数据问题还是模型问题。
4. **防连点**：`adviceLoading` / `tipLoading` 期间重复点击直接返回 `false`，不重复请求 ——
   AI 接口本来就慢，连点会让同一段 prompt 打两三遍。
5. **模块创建顺序有讲究**：它依赖 `reportModule.getStudyReport` 与 `aiModule.aiEnabled`，
   所以 `app.js` 里排在 `reportModule` 之后，`index.html` 的 `<script>` 同理（脚本顺序即依赖顺序）。

**回归与假绿检验**

- 无头 harness **14 节 exit 0**，暴露 **295** 个名字（原 274，新增 21 个）
- 其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、14 个 JS `node --check` 全过、HTML 标签平衡
- **假绿检验做了五次**（每次都是「先把守卫撤掉，确认测试真的失败」）：
  1. 难词口径照抄旧版（`hardWords: []`）→ 14.1 FAIL（难词 0 ≠ 2）
  2. 失败时也写入一段占位内容 → 14.3 FAIL（"失败伪装成了成功"）
  3. 删掉「AI 未启用」前置拦截 → 14.6 FAIL（空发了 1 个请求）
  4. 删掉「单词本为空」拦截 → 14.7 FAIL（AI 会对着空数据编建议）
  5. 删掉记忆提示防连点 → 14.9 FAIL（请求数 2、`tipWord` 被第二次点击抢走）
  五次撤掉后均还原，`diff` 确认与还原点逐字一致（md5 `29cf9397…`）

---

### 📤 V11.20 - 图谱导出 PNG / JSON（T4 盘点 ①：旧版有、换架构时整块丢失）

**起因**：`docs/V10_LOST_FUNCTIONS.md`（T4 盘点）把 126 个丢失函数拆成「103 已覆盖 / 23 真缺失」，
①就是真缺失里**成本最低、价值最直接**的一项 —— 旧版 `archive/static_old/js/layout-utils.js`
有 `exportPNG` / `exportJSON`，V10→V11 换 Vue 架构时没迁过来，于是**画完图谱既存不下来也分享不出去**。

**改了什么**

| 文件 | 改动 |
|---|---|
| `frontend/vue_latest/js/graph-module.js` | 新增 `exportGraphPNG` / `exportGraphJSON` / `buildGraphExport`（+169 行），并在 return 里暴露 |
| `frontend/vue_latest/js/app.js` | 新增 `graphExportMsg` / `graphExportErr` 两个 ref；接进 ctx 与 setup return（各 2 处） |
| `frontend/vue_latest/index.html` | 工具栏加「⬇ 图片」「⬇ 数据」两个按钮 + 一条导出结果提示条 |
| `frontend/vue_latest/css/style.css` | `.graph-export-toast`（成功绿 / 失败红，`pointer-events: none`，几秒后自动消失） |
| `tests/verify_frontend_headless.js` | 新增**第 13 节**（13.1 / 13.2 / 13.3 共 13 条断言）；补 `window.addEventListener` 与 `document.body.removeChild` 桩 |

**几个刻意的决定（都不是随手写的）**

1. **不照抄旧实现**：旧版写 `graph.png({ full: true, scale: 2, background: '#ffffff' })` ——
   Cytoscape 的选项名是 **`bg`**，`background` 是无效参数（等于没设背景）。新版用 `bg`。
2. **不再无脑 `cy.png()` / `cy.json()`**：PNG 走 Cytoscape 导出（`full: true` 导全图而不是当前视口）；
   JSON **不用** `cy.json()`（那是 Cytoscape 内部结构，含渲染/位置等噪音），
   而是只导业务字段：`{ word, export_time, node_count, edge_count, nodes:[{id,label,type,depth}], edges:[{source,target,relation}] }`。
3. **空图谱不生成空文件**：`exportGuard()` 先挡两道 —— 未初始化（`ctx.cy` 为 `null`）、
   节点数为 0；命中就只提示原因，**不产出文件**。旧版只 `showTooltip` 后 `return`，行为一致。
4. **文件名清洗**：`知识图谱_<当前词>_<YYYY-MM-DD>.<ext>`，词里的 `\ / : * ? " < > |` 与空白
   一律换成 `_` 并截断 40 字符 —— 否则 Windows 上会存成一个非法文件名。
5. **提示条用两个 ref**（`graphExportMsg` + `graphExportErr`）而不是靠文案里有没有 ❌ 来判成功/失败 ——
   少一次字符串约定，模板里直接绑 class。

**回归与假绿检验**

- 无头 harness **13 节 exit 0**，暴露 **274** 个名字（新增 3 个：两个导出函数 + `buildGraphExport`）
- 其余全绿：翻译契约 14/14、词族 49/49、同步 16/16、编码安全 6/6、启动冒烟通过、13 个 JS `node --check` 全过
- **假绿检验做了三次**（每次都是「先把修复撤掉，确认测试真的失败」）：
  1. 撤掉 `exportGuard` → 13.1/13.2 立即 FAIL（提示变成 `Cannot read properties of null`）
  2. 撤掉文件名清洗 → 13.3 FAIL（文件名里残留空格：`知识图谱_happy test_...json`）
  3. JSON 里丢掉 `relation` 字段 → 13.3 FAIL（边字段校验不通过）
  三次撤掉后均还原，`diff` 确认与还原点逐字一致

> ⚠️ **本版的一条自查教训（已写进 `AGENTS.md` §6）**：我一开始给 `exportGuard` 加了一层
> `typeof ctx.cy.nodes !== 'function'`，并在注释里断言「onMounted 之前 `ctx.cy` 是个 Vue ref 对象
> （非空也没有 `.nodes`）」。**假绿检验时发现撤掉这层检查测试仍然全过** —— 追下去才看到
> `app.js:177` 写的是 `var cy = null;`，`ctx.cy` 在初始化前根本就是 `null`，那层判断是**死代码**，
> 而注释里的"理由"是我想当然的。已删掉多余判断并把注释改成事实。
> **教训：写防御性代码前先确认要防的东西真的存在；假绿检验不只验证测试有效，也会照出多余的代码。**

---

### 🔤 V11.19 - 修「英文翻译不出中文」（翻译失败不再冒充成功 + 冷启动不再卡死）

**背景（用户报的现象）**：2026-10-16 用户实机验证时反馈「双语功能好像翻译不出中文，
英文翻译不出中文」。**这个报告是真的**，而且根因就在后端接口。

**证据链（全部来自真实流量，不是推断）**：

```
logs/app_20261016.log
10:21:14 | WARNING | AI翻译失败，使用词典兜底: ⚠️ 翻译超时，请稍后重试。
10:21:14 | DEBUG   | POST /api/translate | 类型:translate | 状态:200 | 耗时:62192.1ms
10:21:16 | WARNING | AI翻译失败，使用词典兜底: ⚠️ 翻译超时，请稍后重试。
10:21:16 | DEBUG   | POST /api/translate | 类型:translate | 状态:200 | 耗时:60075.6ms
```

**根因有两层，缺一不可**：

| # | 缺陷 | 说明 |
|---|---|---|
| 1 | **超时阈值压不住冷启动** | 本机 Ollama 的模型空闲 5 分钟就被换出显存，下次翻译要重新加载 7B 模型，实测 **冷启动 45~55 秒**。而 `ai_helper.translate()` 里写死 `timeout=60`。于是**空闲后第一次翻译几乎必然超时**。 |
| 2 | **失败被伪装成成功**（真正的用户可见缺陷） | `api_translate()` 在 AI 失败后静默退回一个只有 33 个词条的迷你词典，词典没命中就执行 `translations.get(text.lower(), text)` —— **把英文原文当翻译返回**，HTTP 仍是 `200`、`source` 还标成 `'local_dictionary'`。前端 `api.js` 取 `data.translation` 渲染到中文栏，于是**英文出现在「中文翻译」的位置上**。 |

一句话：**超时让翻译失败，静默兜底让失败看起来像成功。**

**修法**：

1. `ai_helper.py` 新增两个可环境变量覆盖的模块常量：
   - `TRANSLATE_TIMEOUT`（默认 **180s**，实测最坏 ≈ 55s 加载 + 20s 生成长词源，留 2 倍余量）
   - `TRANSLATE_KEEP_ALIVE`（默认 **`'30m'`**）—— 每次请求带 `keep_alive`，翻完 30 分钟内不卸载模型，
     把冷启动的 50s 压回 1~5s
2. `web_api.py` 的 `api_translate()` 改成**只讲真话**：
   - 迷你词典**只在真的收录该词**时才兜底（那是真中文，不是撒谎）
   - 没命中就返回 **503 + `success: false` + `translation: ''`**，绝不把英文塞进 `translation`
   - 词典表提到模块级 `_MINI_TRANSLATIONS`（原来每次请求都重建）
3. 前端把失败**显式画出来**并允许**一键重试**：
   - 失败态文案 `翻译失败，点击重试`，样式 `.failed`（红字浅红底，与「翻译中…」的灰斜体区分）
   - `retryFailedTranslations()` 只清掉失败的条目再补翻，成功的条目不受影响，不重查整页
   - `translateDetailContent()` 现在**返回 Promise**，调用方（含无头测试）可以 await 到结果真正落地

**回归测试**：

| 用例 | 覆盖 |
|---|---|
| `tests/test_translate_contract.py`（**新增，14 项**） | AI 成功 / AI 超时+词典未命中 / AI 抛异常 / AI 不可用+词典命中 / 空文本 / 超时与存活配置 |
| `tests/verify_frontend_headless.js` 第 12 节（**新增 5 组**） | 正常翻出中文 / 失败时英文绝不进中文栏且标失败 / 点击重试只补失败的 / 无失败时点重试不发请求 / 换词清掉失败标记 |

> 📌 **假绿检验**：把契约测试跑在修复前的代码上 = **7/14**，失败用例直接把
> `translation='Experiencing the effect of favourable fortune; favored by fo'` 打了出来 ——
> 英文原文确实被当成译文返回。前端第 12 节同样验证过：把失败分支改回「留白」后立即 FAIL。

> ⚠️ **V11.19 的教训（与 V11.18 是同一课的另一面）**：V11.18 是「接口能返回但内容不可用」，
> V11.19 更隐蔽 —— **接口返回 200、字段齐全、格式合法，只有内容是把输入原样吐回来**。
> 所以"测试全绿"在这里完全没有防护力：`test/verify` 里的 mock 永远不会超时。
> 需要的是**真实链路 + 真实日志**：这次是靠 `logs/app_20261016.log` 里用户那两条 62s/60s
> 的真实请求定案的。**凡是「失败可能被兜底掩盖」的地方，都要用真实流量核一遍。**

---

### 🌳 V11.18 - 词族排序修复 + 语料词频 + 黏着词根退路

**背景**：V11.17 把词族接上前端后，**肉眼一看就发现排序是坏的**（这正是"功能必须被人看过"
的价值）。`port` 的同族词前几名是 `aport / porta / porth / porty`（冷僻词、各 1 个义项），
而真正该学的 `transport` 掉到第 **122** 名、`portable` 第 **67** 名 —— 全被 `limit=20` 截掉。
**功能"能跑"和"能用"是两件事。**

根因有两个，一个排序问题、一个顺序问题：

| # | 缺陷 | 根因 | 修法 |
|---|---|---|---|
| 1 | 常用词被冷僻词挤掉 | 所有候选都只共享 `port` 一个词干（`score` 恒为 1），于是退化成**「词短优先」**——`aport`(5) 赢过 `transport`(9) | 引入真实「常用度」信号，见下 |
| 2 | `limit=20` 只返回 17 条 | 顺序错了：**先排序截断 → 再取元数据 → 再滤专有名词**，`porth` / `oporto` 先占名额又被丢掉 | 把「取元数据 + 滤专有名词」提到**截断之前** |

**排序信号改成**：语料词频 → 义项数 → 共享词干数 → 词长 → 词形（`_rank_key`，纯函数可测）。

**新增语料词频表**：识别到仓库里 `data/sources/brown.zip`（Brown 语料 500 篇 / 约 100 万词）
**下载了却从未被任何代码引用过** —— 正好是现成的词频来源。建索引时同批灌进
`data/word_family.db` 的 `word_freq` 表（21,435 个词）。

> **只统计小写形式**是个关键细节：语料里地名只会以大写出现（`Newport` / `Portland`），
> 而普通名词在句中必有小写形式。于是"出现过全小写形式"本身就成了「这不是专有名词」的证据 ——
> 补上了主库 `pos_list` 只标 `noun` 却漏标 `name` 的那个缺口
> （`oporto` 被标了 `name`，`newport` 却没标）。实测 `newport` / `portland` 词频归零，
> 而 `davenport`（确实是普通名词：一种长沙发）保留。

**新增黏着词根退路**：`spect` / `ject` / `scrib` 这类词根**本身不是常用词条**，
`get_roots()` 拿不到可用词干，直接查返回 0 个同族词 —— 可这恰恰是"学会一个词根拿下一串词"
最该支持的场景（索引里 `stem='spect'` 有 30 个词）。现在退一步：把查询词自己当词干再试一次。
`spect` → respect / prospect / spectacle / inspect / spectator / retrospect。

**修好之后的效果**（`port`，前 10）：`report` `portion` `sports` `transportation` `proportion`
`sport` `transport` `import` `portable` `airport` —— 全是真词、全是常用词。

**接口变更**（向后兼容，属于**加字段**）：members 增加 `freq`（语料词频）与 `senses`（义项数）；
`/api/word-family/status` 增加 `freq_words` 与 `ranking`（`corpus-freq` / `senses-only`），
一眼能看出排序凭什么。前端模板不引用新字段，无需改动。

**回归**：`tests/test_word_family.py` 由 28 项扩到 **49 项**，新增第 7～10 节
（词频计数 / 义项数 / 排序键 / **端到端排序与黏着词根退路**）。
其中"前 10 名不含冷僻词/地名""`report` 排第一"是**直接针对本缺陷的验收断言** ——
把 `_rank_key` 退回旧逻辑跑一次，这 4 项立刻失败并打印出 `['aport', 'porta', 'porty']`，
证明测试不是摆设。

**降级**：`data/` 被 gitignore，**换机器后 `brown.zip` 不存在** → 词频表为空 →
排序自动退化为「义项数优先」（仍远好于旧的"词短优先"），并打印一行提示。
单独重建词频表：`python web_service/word_family.py --freq-only`（约 5 秒）。

**已知遗留（属 T3 数据层）**：`export` / `support` 在 `family_stems` 里没有 `port` 词干
（它们的词源关系没归到 `portō`），所以查不到 —— 是数据缺口，不是排序问题。
`expect` 也查不到，但那是**子串过滤器的既定取舍**（`expect` 字面不含 `spect`），已在代码注释说明。

---

### 📈 V11.39 - 当代词频：把词族排序从 1961 年拉到现在，但两份口径不许混

**为什么做这一版**：词族排序（V11.18）的第一信号是 `word_family.db` 的 `word_freq` ——
21,569 个词形，语料是 **1961 年**的 Brown（100 万 token）。这一版是外部数据源的**第 3 步**
（`docs/EXTERNAL_DATA_SOURCES.md` §5），同时也是路线图 **T10 第 8 项「词频/难度扩容」**。

**开工先量，量出来的不是「词频不准」，而是「信号基本不存在」**：

| 口径（400 个词族 / **32,813** 个候选成员） | 命中 | 占比 |
|---|---|---|
| 现在的第一信号 `word_freq`（Brown 1961） | 931 | **2.84%** |
| 换成 wordfreq | **7,204** | **21.95%** |

过去 97% 的成员没有词频信号，实际是在按「义项数」排 —— 而义项数跟常用度基本无关。

**第二件事：量「函数给的值到底属不属于这个词」**（这一步救了一次）。

`zipf_frequency('e-mail') = 4.61`、`zipf_frequency('well-known') = 5.3` ——
可这两个词**都不在词表里**。因为该函数**会先分词再查**：`e-mail` → `e` + `mail`，
`it's` → `it` + `s`。所以口径必须是：**`iter_wordlist` 当唯一白名单 → 先按 `^[a-z]+$` 过滤
→ 再取值**。顺序反过来就会给不存在的条目编一个值，而且**不会报任何错**。

**`zipf = 0` 不是「很罕见」，是「查不到」**：词表里最低 **1.01**（`distinct zipf` 只有 **562** 个），
一条 0 都没有。所以库里只存 `> 0` 的行，查不到返回 `null` + `reason='not-found'`，**绝不给 0**。
这跟 V11.38 的「用 0 冒充中性」是同一个坑的第三次出现。

**源形状**（`iter_wordlist('en')`）：321,180 个 token → 丢弃 **32,157（10.01%）**，
入册 **289,023（89.99%）**。丢弃分类**互不排斥、不能相加**（相加 59,679 ≠ 并集 32,157）：
含数字 **6,517** / 含撇号 **18,792** / 含点号 **2,213** / 非 ASCII **5,185** / 纯 ASCII 但非 `[a-z]` **26,972**。
词表里还混着 `ānanda` / `вопросы` / 🌧 —— 它不是「英语词表」，是「英语语料里出现过的 token 表」。

**两个信号怎么并用（定案，写进 `_rank_key` 的 docstring 与守卫）**：

```
Zipf（当代）→ Brown 次数（1961）→ 义项数 → 共享词干数 → 词长 → 词形
```

- **不相加**：Zipf 是对数值（0–8），Brown 是次数，量纲不同。**只做字典序比较**，
  两者永远不会被加到一起（这是「6.7 倍」那类事故的根因）。
- **Zipf 排第一**：覆盖率 21.95% vs 2.84%，且晚 60 年；
  **Brown 排第二仍然有用** —— Zipf 只有 562 个不同取值，长尾几千个词并列
  （`1.01` 上就有 **3,507** 个词），此时 Brown 次数比义项数更贴近「有多常用」。
- **缺库逐级退化**：第五级与 V11.18 完全一致，所以缺库只是回到旧口径、不会乱排；
  `status.ranking` 会从 `zipf+brown` 变成 `corpus-freq`，**不静默**。

**改法**：

- 新库 `data/wordfreq.db`（**9.6 MB**）：`word_zipf(word, zipf, band)` **289,023** 行 +
  `meta` **21** 键（档位阈值 `band_edges` / 中文标签 `band_labels` / 五档计数 / 丢弃分类计数 /
  许可 / 版本）。档位只在构建脚本 `BANDS` 里定义**一次**，由接口下发。
- 查询层 `web_service/zipf.py`（262 行）。**模块名故意不叫 `wordfreq.py`** ——
  PyPI 上有同名包（就是本库的数据来源），`import wordfreq` 会拿到那个包，
  这种「看起来一样、实际是两个东西」的坑最难查。所以模块按**单位**命名、库按**来源**命名。
- `word_family.py`：`_rank_key` 加 Zipf；成员带 `zipf` / `zipf_band` / `zipf_band_label`；
  顶层加 `signals`（两个信号各覆盖多少 + `ranking_text`）；`status` 加
  `zipf_available` / `zipf_words` / `zipf_version`，`ranking` 扩成四档。
- `web_api.py`：`--wordfreq-db`（`off` 可退回 Brown 口径）+ 接线；`API_VERSION` → V11.39。
- 前端 `family-module.js` 270 → **330** 行：每个同族词**两块徽标并排**
  （`当代 2.91 少见` / `1961 48 次`，各自带 tooltip 说明口径）+ 顶部「排序」说明与覆盖率。
  **8 个新名字走已有模块展开，不写进 `app.js`**。
- 无头回归新增第 **27** 节（10 条断言）。

**四条边界（全进守卫）**：

1. **查不到是 `null`，不是 0**。前端也一样：`zipf` 为 `null` **或 0** 都**不渲染数字**
   （`!(m.zipf > 0)`），否则「没有」会被读成「极罕见」。
2. **两套口径不许合成一个数**：模板必须写「当代是 Zipf 值、1961 是次数，**只用来排序，不相加**」。
   `familyBrownBadge` 在 `freq = 0` 时返回空串（不是「1961 0 次」）。
3. **档位阈值与中文标签只许有一份**：进 `meta`、由接口下发；**前端不许出现「极常见」这类字面量**
   （守卫 §6 直接扫源码）。排序说明 `ranking_text` 也由后端给 —— 缺库时它会自动改成
   「1961 语料词频」，前端不需要知道有几种退化形态。
4. **`status.ranking` 说清「排出来的顺序凭什么」**：`zipf+brown` / `zipf` / `corpus-freq` /
   `senses-only` 四档，值变了就要能被看见。

**排序改动前后对照**（`tests/measure_zipf_ranking.py`，同一批词干、只切换词频库在不在）：

- **top1 变了 109 / 400 = 27.25%**，**top5 变了 235 / 400 = 58.75%**。
- `crypt`：`cryptozoic > cryptogenic` → **`cryptography > encrypt > decrypt`**
- `speak`：`forspeak > underspeak > respeak` → **`speakeasy > newspeak > misspeak`**
- `scap`：`manscape > flatscape > playscape` → **`scapegoat > cityscape > soundscape`**
- ⚠️ **变化不等于改进**。判据是**外部英语事实**，守卫 §5 钉的是
  「`cryptography` 必须排在 `cryptozoic` 前面」「`internet` 必须比 `abacus` 常用」这类。

**代价如实说**：现代派生词会顶上来 —— `crypt` 族的第 1 名变成 **`cryptocurrency`**。
这是当代词频的真实结论、不是 bug；但它意味着「词源同族」里会混进现代构词，
所以界面必须同时给两套数并写明口径。

**验证**：`tests/check_wordfreq.py` **140 项断言 / 6 节**（表结构 / 全库不变量 /
真英语事实 / 判据自检 / API 端到端 + **守卫自己查库复算** / 前端契约）；
`tests/_falsify_v1139.py` **12/12 HIT**（含 1 项反向约束 + 4 项数据侧，md5 逐字还原）；
无头 **27 节 / 431 名 / 149 接口**；ctx 契约 **46 点 + 160 点 · 16 模块**不变；
其余回归全绿。

**`API_VERSION` V11.38 → V11.39（第八次）**；**主库与另五个小库一条没动**，
`word_family.db` 也没动 —— Zipf 只在查询期读，不落表（一个概念不许两套存储）。

**已知未修**：① 只覆盖 **21.95%** 的候选，长尾词多半不在词表 → 「无词频信号」是常态，必须显示；
② zipf 只有 562 个取值、长尾大量并列 → **不能当精确排名**，所以**没有存 rank 列**（存了就是假精度）；
③ 语料偏口语/网络（Wikipedia + 字幕 + 新闻 + Twitter），**学术书面词偏少**，与 Brown 互补；
④ 「词频」只解决排序，**难度分层**（CEFR）仍归 ECDICT 的考试标签，本版没动。

---


### 🕸 V11.40 - 词网义项：补的是「义项边界」，那一层主库结构上补不了

**这一项的真实价值不是「多一份词义」**。主库 `relations` 表里**没有义项 id**，
所以反义只能挂在**词级**上 —— `buy` 的反义是 **`cheap`**（那是它副词义项的对手），
而正确答案是：「购买」义项 → **`sell`**，名词义项「划算的买卖」**一个反义都没有**。
这不是「少一条数据」，是**关系挂错了位置**。V11.33 已经把这条记为「解决不了
（`relations` 里没有义项 id）」，本版就是那个解。

**开工第一件事永远是量形态** —— 这一版量出四个，每一个都会让功能「静默半死」：

1. **多词 lemma 用下划线，主库用空格**。OEWN 128,511 个 lemma 里 **52,934 个**是
   `physical_entity` 这种写法；主库 141 万词形里 **357,810 个含空格、0 个含下划线**。
   不做归一化，对主库命中率 **57.84%**；归一化后 **97.30%**（词形 127,814 → 命中 124,359）；
   再滤掉 1,628 个非 `[a-z 空格'\-]` 的怪字符 → **98.01%**。
   **差 40 个百分点，而界面上只会显示「词网里没收录这个词」。**
2. **形容词 / 分词 lemma 带括号后缀**：`outback(a)` / `used_to(p)` / `galore(ip)`，
   实测 **914 个**（a 509 / p 377 / ip 28）。剥离后同一 synset 内可能撞名 → 构建脚本报数。
3. **`index.sense` 的 sense_key 有四种转义**（逐条拿 `data.*` 的 lemma 校验出来的）：
   raw 命中 176,248 → 只修 `-apos-` → `'` 修好 1,129 → 再加 `--` → `-` 修好 7,729
   → 再加 `-sol-` → `/` 与 `-plus-` → `+` 后 **0 条对不上**（成功 185,129、重复 0）。
   少做一种，`20/20`（`20-sol-20`）、`km/h`、`lgbt+` 这些就永远对不上而**不报错**。
4. **`data.*` 必须按空白分词解析，不能按固定列切**：按列切会跳过一个空格，
   把 `lex_filenum` 读成 4（真实 40）、把 `ss_type` 读成 `'0'` →
   **107,519 个 synset 的词性全变成数字**。这条是**守卫先报错、我才发现的**。

**义项序号比想象中复杂**：分组键是 **`lex_id`，不是 `head`** —— `heavy` 作形容词卫星时
sense_no 从 5 一路排到 **27**；`cosy` 有 **3 个 `sense_no=1`**（名词 1 + 卫星 `comfortable`
+ 卫星 `close`），靠 `(ss_type, head)` 才能区分。而且**只有 n/v/r 是 1..n 连续**：
形容词 a 有 **459 组**、卫星 s 有 **1,873 组**跳号（PWN 原始索引的历史空洞）——
守卫只钉 n/v/r，其余**报数不当错误**（钉全库连续会天天误报，最后没人看）。

**offset 不是 ID**：它是 WNDB 文件的**字节偏移**，OEWN 一重排就全变 ——
按它跟 SentiWordNet 对齐只中 **0.005%**，按「词 + 义项序号」中 **80.48%**。
所以对外**只下发 `sense_key` + `sense_no`**，`off` 一个字都不出接口。

**改法**（全部落在新的独立小库与查询层，主库一行没动）：

- 新建 `data_processing/build_oewn.py`（652 行，**默认干跑**）：读 `data.noun|verb|adj|adv`
  + `index.*` + `index.sense`，先 `.tmp` 再 `os.replace`；`pos_map` 只存「字母 → 规范词性」，
  **中文词性一个字都不存**（唯一出处仍是 `pos_norm.py`）。
- 新建独立小库 **`data/oewn.db`**（41,451,520 B / 41.5 MB）：`synset` **107,519** /
  `synset_word` **185,129** / `sense` **185,129**（对齐失败 **0**、重复 **0**）/
  `antonym` **7,988** / `synset_example` **48,707** / `synset_domain` **14,699** + `meta` **27** 键。
  meta 里写清四条边界：`id_note`（offset 不是 ID）、`sense_no_note`（按 `lex_id` 分组、
  `heavy` 排到 27）、`word_normalization`（下划线→空格）、`domain_kinds`（key 是
  `topic`/`region`/`usage`，**不是 `;c` 符号**）。
- 新建查询层 `web_service/oewn.py`（337 行，只读）：`_norm_word()` 做同一个归一化，
  每个义项都带 `sense_key` 且**不含任何 `off` 字段**；`_empty()` 保证空响应形状稳定。
- `web_api.py`：新接口 `/api/word/<w>/wordnet` 与 `/api/wordnet/status`、`--oewn-db` 启动参数；
  `API_VERSION` → V11.40。
- 前端新增 `frontend/vue_latest/js/wordnet-module.js`（187 行 / **19 个名字**）+
  模板「🕸 词网义项」块 + CSS 10 个类（中性蓝灰，与搭配橙、极性紫、ECDICT 绿区分）。
  **列表 key 用 `sense_key`**；义项号、head 组、词性中文、领域类别中文**全部由接口下发**。
- 新无头第 **28 节**（10 条断言，含「反义缺义项号不许编数字」这条反向约束）。

**验证**：`tests/check_oewn.py` **185 项断言 / 6 节**（表结构 / **独立 SQL 复算的全库不变量** /
外部英语事实 / 判据自检 6 类坏行 / API 端到端 / 前端契约）；
`tests/_falsify_v1140.py` **12/12 HIT**（含 1 项反向约束 + 4 项数据侧，md5 逐字还原）；
无头 **28 节 / 454 名（+23）/ 149 接口**；ctx 契约 **47 点（+1）+ 166 点 · 17 模块**；
其余回归全绿（词族 101 / wordfreq 140 / translate 14 / vocab_sync 16 / console 6）。

**`API_VERSION` V11.39 → V11.40（第九次）**；**主库与另六个小库一条没动**，
`oewn.db` 与它们**没有任何 JOIN**（键是「词 + 词性 + 义项序号」的文本）。

**已知边界**：① 对主库只覆盖 **8.83%** 的词形（命中 124,769 / 主库 1,412,855），
反向看 OEWN 的词形 **98.00%** 主库也有；未命中的是 `100 ml` / `2019-ncov acute respiratory disease` / `a0` 这类；
② **WordNet 不收冠词**（`the` 在库里 0 条，主库有）—— 两套来源各自的边界，不是缺陷；
③ **只做并列展示、绝不做对齐**（猜出来的对齐比没有更糟），
   这句话写进了 `oewn.py` 的 docstring、模板 `.wordnet-hint`、两个守卫的锚点断言；
④ 义项序号在形容词侧**不唯一**，所以界面必须同时显示 `head` 组，否则「义项 1」会出现三个。

---

### 🔊 V11.41 - 美式读音：音标的第二套体系，不是「补几个缺的音标」

**这一项补的不是「没有音标」，是「没有美式」**。主库 `words.pronunciation` 只有
**98,797 个词形 = 6.99%**；V11.37 接进来的 ECDICT 那份是**英式**混排记法
（`'` 重音、`:` 长音，实测 69.59% 其实含 IPA 字符）。两份**只重合 23.13%** ——
**谁也不是谁的超集**。所以这不是「再下一份词典补全」，是**加一个方言维度**。

**开工第一件事永远是量形态** —— 这一版量出四个，每一个都会让功能「静默半死」：

1. **行内有 `#` 注释**：22 行写成 `dictionary  D IH1 K SH AH0 N EH2 R IY0  # foreign french`。
   不剥就会把 `french` / `danish` 当音素 —— 音素表从 **69 涨到 84**，
   而 `parse_line()` **不抛异常、坏行数还是 0**。剥掉后正好 69 = 15 元音 × 3 重音 + 24 辅音。
2. **`word(2)` 是同一个词的另一种读音，不是另一个词**：9,114 条（2: 8,447 / 3: 513 / 4: 154）。
   当成新词会让 `read` 的过去式读音覆盖现在时；当成重复丢掉，用户就只看到一种读法。
3. **重音只有三级，且源里就有「两个主重音」**：1,518 条复合词（`ice-cream`）两个元音都标 `1`，
   照源转写就出两个 `ˈ` —— **不擅自降成 `ˌ`**（那是改源，不是转写）。
   另有 **8 条完全没有重音数字**（`fs/hm/hmm/hmmm/mm/sh/shh/ths`，成音节辅音）。
4. **归一化的结论与上一项正好相反**：源已全小写、**0 个空格**，连字符写法与主库一致
   （主库多词词形 74,423 个含连字符）。实测四个方案：
   原样 **6.77%**（95,597）> 去结尾点 **6.76%** > 连字符→空格 **6.75%**（少 206）>
   再去撇号 **6.75%**（少 217）。→ **这一项不做归一化**。
   OEWN 那项不做归一化要掉 40 个百分点，CMUdict 做了反而掉 —— **两个源、两个相反结论**。

**覆盖率必须分四层报，只报一个数会骗人**（`tests/measure_cmudict_coverage.py` 可复现）：

| 口径 | 结果 |
|---|---|
| 对主库全部词形 | 命中 **95,597 / 1,412,855 = 6.77%**（主库自己有音标的 6.99%） |
| 与 ECDICT 的关系 | 重合只 **50,442 = 23.13%**；CMUdict 有而 ECDICT 没音标 **45,599** |
| **真缺口**（主库没 + ECDICT 没 + CMUdict 有） | **39,609** 个词形 |
| 可英式/美式并排 | **37,488** 个词形 |
| 常用词前 1 万 / 前 2 万 / 前 5 万 | **99.89%** / **98.82%** / **73.73%**（ECDICT 分别 97.78% / 95.43% / **91.38%**） |

**结论：这是「常用词的美式对照 + 部分兜底」，不是「全量音标库」** ——
到 5 万档 ECDICT 反而更全，因为它收屈折与派生形。文档里不许只写 6.77% 这一个数。

**ARPAbet → IPA 是唯一实现，只在 `web_service/us_pron.py`**（15 元音 + 24 辅音 + **68 个合法音节首**）。
重音位置靠**最大音节首**：从元音往左走到上一个元音，取**最长的合法音节首后缀**再放 `ˈ`/`ˌ`。
否则 `dictionary` 会写成 `/dˈɪkʃənˌɛri/`；`ŋ` 永不做音节首（`singer` = `/ˈsɪŋɚ/`，不是 `/ˈsɪ.ŋɚ/`）；
`strength` 源里带插入音 `k`（`S T R EH1 NG K TH`）→ `/ˈstɹɛŋkθ/`，**照源**。

**改法**（全部落在新的独立小库与查询层，主库一行没动）：

- 新建 `data_processing/build_cmudict.py`（276 行，**默认干跑**）：剥 `#` 注释 → 剥 `(n)` 变体 →
  按空白分词（音素必须落在 69 个 token 里）；先 `.tmp` 再 `os.replace`；
  坏行 / 重复 / 注释行 / 双主重音 / 无重音 **全部写进 meta，一条都不静默丢**。
- 新建独立小库 **`data/cmudict.db`**（5,197,824 B / 5.2 MB）：`pron` **135,166** 行
  （**126,052** 词形 + **9,114** 变体，主键 `(word, variant)`，`WITHOUT ROWID`）+ `meta` **22** 键。
  **库里一个 IPA 字符都没有** —— 存 ARPAbet 原样，转写在查询层做，所以改转写规则不用重建库。
- 新建查询层 `web_service/us_pron.py`（320 行，只读，**故意不叫 `cmudict.py`** ——
  PyPI 上有同名包且它就是数据源，同 V11.39 的 `zipf.py`）：`ipa_of()` 抛 `ValueError` 而不是静默跳过，
  `_empty()` 保证空响应形状与成功时完全一样。
- `web_api.py`：新接口 `/api/word/<w>/pron-us` 与 `/api/pron-us/status`、`--cmudict-db` 启动参数
  （`off` 可关）；`API_VERSION` → V11.41。
- 前端新增 `frontend/vue_latest/js/uspron-module.js`（151 行 / **14 个名字**）+
  模板「词典补充」里**美式一行**（与英式**并列、不合并**）+ CSS 5 个类（冷青灰，
  与搭配橙、极性紫、ECDICT 绿、词网蓝灰区分）。**多读音不裁剪**，`variant > 0` 的列在 `readings` 里。
- 新无头第 **29 节**（10 条断言，含「缺 `variant` 时不许把首读音重复当成另一种读法」这条反向约束）。

**验证**：`tests/check_cmudict.py` **171 项断言 / 6 节**（表结构 / **独立 SQL + 独立正则的全库不变量** /
11 个词的 IPA 逐个钉死 / 判据自检 6 类坏行 + `caught == 6` 聚合断言 / API 端到端 / 前端契约）；
`tests/_falsify_v1141.py` **12/12 HIT**（含 1 项反向约束 + 4 项数据侧，md5 逐字还原）；
无头 **29 节 / 472 名（+18）/ 149 接口**；ctx 契约 **48 点（+1）+ 171 点 · 18 模块**；
其余回归全绿（词网 185 / 词频 140 / 词族 101 / translate 14 / vocab_sync 16 / console 6）。

**`API_VERSION` V11.40 → V11.41（第十次）**；**主库与另七个小库一条没动**，
`cmudict.db` 与它们**没有任何 JOIN**（键是词形文本）。

**已知边界**：① 全库只命中 **6.77%**，前 2 万常用词 **98.82%**，到 5 万只剩 73.73%
（**这时 ECDICT 更全**）—— 它是美式对照，不是兜底全库；
② 转写是**有损**的：只有三级重音，不标音节边界 / 闪音 / 长音 —— 写进 `scheme` / `stress_note` 下发；
③ 源里 8 条读音没有任何元音（成音节辅音），界面照实显示 `/hm/` 而不是补一个 `ə` 进去；
④ 含撇号的词形（`'bout` / `don't`）按源保留，**只做 `’`→`'` 一种引号归一**；
⑤ **不做跨方言对齐**：英式 / 美式两行并列展示，谁也不是谁的「标准答案」。

---

### 🌐 V11.42 - 现代语料：把搭配库从 1961 年的 Brown 换成 Brown + OANC 书面

**这一版补的是搭配库的语料本身**（外部数据源第 7 步 / §3.7）。1961 年的 Brown 只有
**998,360 真词**，前 1 万常用词里**只有 64.71%** 能凑出 target —— 剩下三分之一在现代英语里
明明有搭配，库里却查不到。接 **OANC 书面部分**（6,424 篇 / 约 1,060 万真词）之后这个数到
**89.7%**（前 2 万 40.21% → 81.4%）。

**为什么先废掉 MASC**：调研阶段（2026-10-17，`docs/ANC_RESEARCH.md`，零代码改动）量过两条候选，
OANC 是 Slate / PLoS / biomed / 政府技术报告这类**书面**文本，MASC 含论坛与推特，
用户 2026-10-18 拍板「接入 OANC」，**MASC 彻底不碰**。

**落地的顺序不能颠倒，每一步都由实测推动**：

1. **适配层必须落在 `brown_corpus.py`** —— 「怎么读语料、怎么切 token、词性怎么归一」只许一份实现。
   OANC 是 XCES 格式，与 Brown 有三处结构差异，每处都单独踩过：
   token **只有字符偏移、没有词形**（词形要回 `.txt` 按字符切 —— 按字节切 327 个对不上，
   按字符切只剩 131 个）；句子层**书面 `s` / 口语 `u` 两种 type**（只认 `u` 会让「token 落在句内」
   从 97.46% 掉到 19.35%，**且不报错**）；词性是 **Penn Treebank**（需要一张 PTB→Brown 映射表，
   而这张表也只许存在这一份）。
2. **换语料立刻炸出两个潜伏 bug**（Brown 时代一个都碰不到，所以一直藏着）：
   ① 共现对的键打包是 `(ti<<16)|ci`，隐含「搭配词表 < 65,536」。Brown 的 46,695 词型**恰好装得下**，
   OANC 的 21 万词型直接把 `assert` 打红 → 改成乘加 `ti*base+ci`，宽度不再靠猜；
   ② `pos_of.get(b, '?')` 的默认值挡不住「**键存在但值是 None**」—— PTB 的 `DT`/`PRP`/`MD`
   映射后就是 `None`，于是 `'pos:' + None` 炸。
3. **还试错了一个「优化」并撤销**：以为「全语料只出现 1 次的词凑不出 2 次共现」而裁剪搭配词表，
   结果 Brown 少了 72 行。反例 `af laue af` —— `laue` 全语料就一次，左右各站一个 `af`，
   `count` 就是 2。**共现次数的上界是 `min(fa,fb)×2W`，不是 `freq[b]`**。

**target 判定改成「每个语料各投一票」**（这一步原本提了错方案，被数据自己否掉）：

- 旧口径是「合并所有语料后算优势词性」。直接合并会让 **282 个正经词掉出去**
  （`act` / `academy` / `administrator` / `airlines`），根因是 OANC 的标注把普通名词大量标成
  `NNP`（`act`：Brown 是 `nn` 209 / `vb` 74，OANC 是 `np` **1,680** / `nn` 623）。
- 第一版修法提案是「只要有任一 target 词性出现够 5 次就算」。看着更宽容，**实测在 Brown 上就崩**：
  `a`（23,195 次）因为偶尔被标成 `nn`（"an A"）而够格，一次性灌进 **11,414 行**垃圾
  （`i` 1,739 / `will` 1,384 / `can` 929），行数虚涨 16%，同时反而丢掉 407 个低频正经词。
  **「更宽松」不等于「更好」，这个判断必须是量出来的。**
- 最终口径：词在**某个语料内**的优势词性 ∈ `TARGET_POS` **且该语料自己的频次 ≥ 5** 就算够格，
  语料之间取「或」。硬性质是**加语料永远不会减少 target**；单语料时它精确退化成旧口径 →
  **Brown 侧 `targets 11,282 / rows 149,123` 逐项可复现**。

**清洗脏数据**（又是两件事推翻了原本的判断）：

- **PTB 会把 `don't` 切成 `do` + `n't`**，而 `n't` 的形状**恰好能通过 `is_word()`**
  （它要求撇号前后都有字母，`n't` 满足）→ 以「词」的身份进了搭配表 **5,006 行**。
  ❗这里要先认一个错：适配层注释原本写的是「clitic 会被 `is_word` 自然剔除」，
  那只对 `'s` / `'ve` / `'ll` 成立，**对 `n't` 不成立**。改法不是丢弃而是**合并回前一个 token**
  （还原成 Brown 的形状）—— 合并后 `don't` 从 0 行变成 **1,927 行**。
- **单字母碎片**（`U.S.` / `P.S.` / `e.g.` / `i.e.` / `’s` 切开后剩下的 `s`）进了 **43,997 行**。
  第一版设想「单字母 + 紧邻句点就删」过度：命中里 `a` = 12,010 / `i` = 8,253 其实是
  `Melissa A. Pershing` 的中间名、`S. cerevisiae` 的属名、`I.` 罗马数字，**都合法**。
  最终判据落在**字符邻接**上（我们有 XCES 的偏移）：**只有前后都被空白包围的单字母才可能是真词
  （英语里只有 `a` 和 `I`）**，其余一律是缩写残渣 → 降到 **10,620 行**（−75.9%）。
- **这两条规则都只在 OANC 一侧生效，没进共享的 `is_word()`**：实测 Brown **不切** clitic
  （`don't` 489 / `didn't` 401 / `can't` 169 次都是完整词），加进去就会毁掉 Brown。
  这里学到的一条教训是：**独立 token 是整词的子串**，所以形状规则不能写成 `endswith`。
- **第三处不是脏数据**：部分词的榜首被特定文档的人名占据（`email` → `nsc(83)` / `clarke(57)`），
  那是 `written_1/letters`（ICIC 信件）里收发人名字的真实反映 —— **接受 + 记录，不删**。

**守卫那条红也没放过**：`check_collocations` 报「352 行搭配词是词性标注串」。查证是**假阳性** ——
它们是技术/政府文本里的**首字母缩写**（`nn` 在源语料里 48 次有 45 次写作 `NN`，`nrs` 全是 `NRs`
复数写法、`nr` = `NR`、`pps` = `PPS`、`dod` = `DOD`）。证据脚本 `tests/measure_acronym_forms.py`
可重跑。处理不是放宽判据，而是把不变量收紧成「**非缩写类标签串 = 0**」，缩写类照旧报数，
并给自测加了反向约束（既要抓到 `jjt`，也要证明 `nn` 的豁免确实生效 —— 注入样例**绝不许**
用豁免名单里的串）。

**验证**：`tests/check_collocations.py` **132/132**；**Brown 路径逐项零变化**（多次干跑都是
`token 998,360 / target 11,282 / rows 149,123 / 有行 10,628 / 左 763,142 / 右 745,599`）；
`tests/measure_oanc_db_impact.py` 实锤 **只有 `collocations.db` 一个库被重建** ——
`word_family.db` 虽共用同一个 `brown_corpus`，21,569 个词的频次**逐条比对零差异**。

**重建结果**：`data/collocations.db` **6.4 MB → 145.5 MB**；行数 **149,123 → 3,365,017**；
target **11,282 → 39,476**；有搭配 **10,628 → 38,655**；每 target 平均 14 → **87** 行。
旧库备份在 `data/collocations.db.bak-v1141-20261018-082939`（还原只要一条 `cp`）。

**`API_VERSION` V11.41 → V11.42（第十一次）**；**主库与另七个小库一条没动**
（`word_family.db` 的 `word_freq` 表经实锤未变，它是否也换 OANC 是**独立的下一个决策**，
本次没有动）。

**已知边界**：① 残留 **10,620 行**单字母搭配词（`P & G` / `a k a` / `M & F`）—— 它们**被空白包围**，
形态上与真词 `a`/`I` 无法区分，要抓只能靠字母黑名单，铁律不许；
② PTB → Brown 是**有损映射**（Brown 的 `do`/`be`/`hv` 专属标签在 PTB 里没有对应），
已写进库的 `meta`；③ `word_family.db` 的词频仍是 Brown 口径（`the` = 62,713），
换 OANC 会让 `the` 涨到几十万并重排所有词族 —— **留作独立决策**；
④ OANC 语料里混着少量 HTML 标签与 Slate 原文的排版残渣，已按体裁分层抽样量过规模。

---

### 🌐 V11.43 - 词族也用现代语料 + 把残留的单字母行按名单删干净

**这一版做的是 V11.42 留下的两个尾巴**（外部数据源第 7 步的收尾，不是新数据源）。
上一版把 OANC 接进了搭配库，但**同一个人写的第二个库没跟着换**，而且**有一批脏数据当时没敢删**。

#### ① 词族的词频：Brown（21,569 词）→ Brown + OANC 书面（68,847 词）

词族排序的**第二信号**是「语料里的出现次数」。它和搭配库共用 `brown_corpus`，
但那时只有 1961 年的 Brown：**21,569 个词**、`the` = **62,713**；随机 4,000 个词族成员里
**只有 3.77% 查得到**（`crypt` 一族 184 个成员命中 0 个）。

换上同一个 OANC 书面语料之后：**68,847 词**、`the` = **674,914**；
随机 4,000 个成员命中 **8.68%**，出镜最多的前 2 万个成员 **18.89% → 34.74%**。

**排序口径一个字没改**（仍是 `Zipf → 语料次数 → 义项数`，量纲不同只做字典序、不相加）。
这不是保守，是换之前量出来的结论：
- 语料大了 10 倍（100 万 → 1,060 万 token），成员命中率**只多盖住 5 个百分点**；
- 原因是词族的长尾是派生词（`happify` / `behappen` / `rehappen`），任何 10M 级语料都盖不住；
- 所以**第一信号必须是当代 Zipf** —— 这正是 V11.39 那条结论，换语料不会推翻它。

抽样 300 个词族 × top10：**15.3% 的族排序有变化**（3.57% 的位置挪了）。

**「用哪些语料」只有一份清单**：新增 `brown_corpus.union_sources()`，词频走它。
⚠️ 但搭配侧**不能用它** —— 搭配必须**分语料**记账（target 资格按语料分别投票，
见 V11.42），把两个语料拼成一条句子流会让两套标签体系直接比较。`build_collocations`
那条 `corpora_factory` 因此保留，不是重复实现。

顺带修掉一个潜在 bug：`iter_sentences_union()` 是当时留下的**死代码**，
且签名把同一个 `zip_path` 同时喂给 Brown 和 OANC（传 OANC 路径会让 Brown 去开 334 MB 的包）。
这次把两条路径分开，它才第一次被真正用上。

#### ② 删掉 20,657 行单字母行（V11.42「没敢删」的那批）

`P & G`（宝洁）的 P/G、`a k a` 的 a/k/a、`T cells` 的 T —— 它们**被空白包围**，
形态上与真词 `a`/`I` 完全无法区分，V11.42 那条「字符邻接」判据到这里就失效了，
**只能按名单删**（枚举出库里所有单字母行）。

**删之前先量代价**（`tests/measure_single_letter_rows.py`）：
这个库里 **a/I 一条都没有** —— Brown 把 `a` 标成 `at`、OANC 标成 `DT`，
两者都不是内容词，压根进不了 target / colloc 名单。**代价既然是 0，就不再留口子**：
守卫的判据从「上界 12,000」改成**必须为 0**（target 侧也一起钉）。

**写库按项目协议走**（`data_processing/clean_collocations_single_letter.py`，默认干跑）：
备份 → 单事务 → **保留行逐行 md5 一致** → 重算待更新 0 → meta 同步记账。

| 指标 | 删之前 | 删之后 |
|---|---|---|
| 行数 | 3,365,017 | **3,344,360** |
| target | 39,476 | **39,459** |
| 单字母行（两侧合计） | 20,657 | **0** |
| 真词 a/I 的行 | 0 | **0**（删完还是 0，没误伤） |

⚠️ **重建会把它带回来**：`build_collocations.py` 的清洗规则里没有「单字母不许当词」，
因为形态上分不出来。**重建搭配库之后必须再跑一遍清理脚本**，已写进 README 的建表说明。
（文件体积仍是 145.5 MB —— 删掉 0.6% 的行不会让 SQLite 主动还页，没有 `VACUUM`。）

**验证**：`tests/check_collocations.py` **139 → 142**（新增 2 条单字母不变量 + 1 条反向约束
「真词 a/I 不许冒出来」+ meta 记账对账）；`tests/check_wordfreq.py` **140 → 153**；
假绿检验 `tests/_falsify_v1143.py` **5/5 全 HIT** —— 含 2 项**数据侧**（塞回单字母行 /
把 `word_freq` 换成旧 Brown 口径，只换库不动源码）与 2 项**反向约束**
（把守卫的判据放宽成恒真 → 对应的那条消息必须消失，证明「红」确实来自它）。

**接口改名**：`/api/word-family/status` 的 `ranking` 从 `zipf+brown` 改成 **`zipf+corpus`**
（语料已不只 Brown 一家），`signals` 的键 `brown` 改叫 **`corpus`**，
前端徽标上的 **「1961」一并撤掉**（数字没变、口径变了，留着就是撒谎）。
排序文案仍由接口下发，前端不存映射表。

**`API_VERSION` V11.42 → V11.43（第十二次）**；**主库与另六个小库一条没动**。

**已知边界**：① 删行脚本与重建脚本是**两个动作**，重建后必须补跑清理（没有合成一步，
因为清洗规则进不了共享的 `is_word()` —— Brown 的 `a`/`I` 是真词）；
② 词族词频的长尾覆盖仍然只有 8.68%，这是数据本身的性质，不是没做干净。

---

### 🔀 V11.44 - 修「图谱里点节点展开，永远只看得到派生词」

外部数据源的 7 步走完之后，队列里剩下的候选逐个量过（`tests/measure_next_candidates.py`），
这一项难度最低、价值最高，而且**它根本不报错**。

#### 1. 缺陷：少了 `ORDER BY`，补进库的关系用户看不见

`/api/word/<w>/network`（图谱里点节点展开的 1 跳邻居）原来这么查：

```sql
SELECT * FROM relations WHERE word = ? LIMIT ?
```

**没有 `ORDER BY`** → SQLite 按物理顺序返回 = 插入顺序 = 按类型分批导入的先后。
先导入的 `etymology_relation` / `derivation` 把前 50 行全占了，后导入的
`synonym` / `hyponym` 一条都挤不进来。300 个常用词实测：

| 类型 | 库里有 | 用户看得见 | 可见率 |
|---|---:|---:|---:|
| `derivation` | 11,310 | 5,798 | **51.3%** |
| `etymology_relation` | 2,756 | 1,477 | **53.6%** |
| `hypernym` | 1,966 | 645 | 32.8% |
| `synonym` | 2,305 | 278 | **12.1%** |
| `hyponym` | 5,947 | 637 | **10.7%** |

> ⚠️ 路线图里写的是「V11.32 补的新类型在视野里看不见」，实测**不是**：新类型可见率
> 2.11% ≈ 全局 1.80%（略高）。真正被挤掉的是 **`synonym` / `hyponym`** 这类
> **后导入的常用类型** —— 与「新不新」无关，只与「导入顺序」有关。
> **修的方向因此是「让各类型都露面」，不是「补新类型」。**

#### 2. 修法：轮转，不是按价值排序

```sql
SELECT … FROM (
  SELECT …, ROW_NUMBER() OVER (PARTITION BY relation_type ORDER BY id) AS rn
  FROM relations WHERE word = ?
) WHERE rn <= ? ORDER BY rn, id LIMIT ?
```

按 `rn` 排序 = 第 1 轮每个类型各 1 条、第 2 轮各 1 条…… 50 个名额**先铺满所有类型**
再进下一轮。修完：`synonym` 可见率 **0.8% → 37.6%**，每词可见类型数 **3.57 → 9.54 种**。

**⚠️ 刻意不共用 `query_full_network` 的 `type_priority`。** 那份优先级认为
词源/词素（3.0）最值钱、派生/同义（2.0）次之 —— 照搬过来，`etymology` 仍排最前，
**本缺陷修了等于没修**。两者解决的是不同问题：

| | 全图 `full_network` | 1 跳 `network` |
|---|---|---|
| 规模 | max_nodes=500、深度 3 | max_nodes=50、1 跳 |
| 困境 | 节点必然过多 | 50 个名额被一类占满 |
| 判据 | 按**价值**截断（词源优先） | 按**轮转**铺开（多样性） |

共用一份只会让其中一个变错，所以各留各的 —— 这不是重复实现。

#### 3. 轮转带出的两个子问题（都是量出来才发现的）

- **去重会吃掉名额**：轮转后同一个 target 会跨类型重复（`time–clock` 兼有 synonym
  与 derivation），50 行去重后只剩约 47 个节点（**−5.1%，是退工**）。
  → 多取一倍行、凑满 50 个节点就停，节点数变成 **+1.2%**。
- **缺 tie-break 结果不确定**：同两次查询顺序可能不同 → 补 `ORDER BY rn, id`。

代价是**扫该词的全部关系行再排序**：单次 0.39 → **1.14 ms**，
最坏（`time`，1,994 行）**3.06 ms**。

#### 4. 教训：第一版测量两次把自己推翻

| | 第一版（错的） | 修正后 |
|---|---|---|
| 被截断的词 | **100%** | **54%** |
| 二阶噪声（另一候选） | **0%** | **12.8% 虚词** |

- 夹具选了极端值（抽「关系最多的 4000 个词」，它们必然被截断）→ 那个 100% 是抽样造的；
- 判据空转（用「频次 ≤ 5」判噪声，而表里每个词都过了门槛）→ 判了个恒真。

**量错了比不量更危险** —— 这两条与 V11.33～V11.35 那三版「路线图自己写错了」
是同一类问题，只是这次错的不是文档，是我自己刚写的脚本。

**`API_VERSION` V11.43 → V11.44（第十三次）**；**主库与八个小库一条没动**。

**已知边界**：另有三处 `SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?`
同样缺 `ORDER BY`（搜索建议类，守卫 §8 报数、本项不修）；
`query_relations_flat` / `query_full_network` 是**全取后在 Python 侧处理**，设计不同，不算同类缺陷。

---

### 🐞 V11.46 - 真人验收：整站白屏了 19 个版本，外加一个说假话的语料名

### 1. 是什么

2026-10-18 做 V11.32～V11.45 的真实浏览器验收（人眼 + 控制台），打开页面 **一片全白**：

```
document.getElementById('app').children.length  →  0
document.getElementById('app').innerHTML.length →  0
document.body.innerText.length                  →  0
```

控制台只有一条（不是 error，是 warn）：

```
[Vue warn]: Template compilation error: Error parsing JavaScript expression: Unexpected token ')'
1618|  <div class="cz-sentence">
1619|      <template v-for="(p, i) in currentQuestion().parts" :key="'cz-' + i">
1620|          <span v-if="p.blank" :class="['cz-blank', { revealed: quizAnswered }">{{ quizAnswered ? p.t : '_____' }}</span>
   |                                                       ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
1621|          <span v-else="">{{ p.t }}</span>
1622|      </template>
```

`pageerror`（未捕获异常）是**空的**。这就是它能活 19 个版本的原因：
它连「报错」都不算，只是一条 warn。

### 2. 根因：少一个 `]`

`frontend/vue_latest/index.html` 第 2047 行：

```diff
- :class="['cz-blank', { revealed: quizAnswered }"
+ :class="['cz-blank', { revealed: quizAnswered }]"
```

`git log -S"cz-blank" --reverse` → 引入于 **V11.27 提交 `85385b3`**（例句挖空填空）。
对 V11.27 之后的每个提交逐个 `git show <c>:frontend/vue_latest/index.html | grep cz-blank`
全部是坏的 → **V11.27 ～ V11.45 共 19 个版本，真实浏览器里一直是白屏**。

### 3. 为什么一个括号的后果是「整站」而不是「那一个控件」

前端是 **in-DOM 模板**：`createApp(...).mount('#app')`，模板就是 `#app` 的 `innerHTML`。于是：

1. Vue 在 mount 时先把 `container.innerHTML` 存成 `template`，然后 **把容器清空**；
2. 编译是**整份模板**一次编译的 —— 不存在「坏的那一段跳过、其余照常」；
3. 一个表达式解析失败 → `Component.render` 拿不到 → render 不产出任何节点；
4. 容器已经在第 1 步被清空 → 页面上**什么都没有**。

所以「改坏一个属性」与「删掉整个模板」在浏览器里是同一个结果。
这也是为什么修复只有 1 个字符，却是本仓库迄今影响面最大的一次修复。

### 4. 为什么 19 个版本没人发现 —— 这张表比结论重要

| 检查 | 当时的结果 | 为什么看不见 |
|---|---|---|
| `curl -w '%{http_code}' /` | **200** | 白屏发生在浏览器里，服务端没错 |
| `curl / \| diff - frontend/vue_latest/index.html` | **完全相同** | 问题不在 HTML 文本，而在**浏览器怎么解析它** |
| 后端接口探针（含 V11.45 新增的共现） | 全绿 | 后端一行没坏，`/cooccurrence` 照样返回 21 条边 |
| 无头自查 431 项 / 149 个接口 | 全绿 | 读的是**代码文本**，从不编译模板 |
| 浏览器控制台 | 1 条 `[Vue warn]` | 不是 `console.error`，也不是 `pageerror` |
| 唯一痕迹 | `#app.innerHTML` 长度 **0** | 只有真浏览器量得到 |

### 5. 判据：一条命令，别再用状态码冒充「能打开」

```
agent-browser eval "document.getElementById('app').children.length"    # 必须 > 0
```

白屏时是 **0**；修好后 `orchestra` 页面是 **2**（header + main）、`#app *` 99 个节点、
`body.innerText` 363 字符、`compileIssues=0`（用 `Vue.compile(#app.innerHTML)` 复算整份模板）。

> **工具坑（本机实测）**：`agent-browser open <url>` 在本机会**一直挂着不返回**
> （导航其实成功了，标题都对），而 `console` / `errors` / `get url` 这些子命令只有在
> 有活跃会话时才连得上。所以验收要写成 **一次 `agent-browser batch`**（stdin 喂 JSON 数组，
> 每项是一条命令），把 `open → wait → eval → console → errors → screenshot` 全放进去；
> 分成多次调用会各自去启一个浏览器，然后各自挂住。

### 6. 静态侧守卫：`tests/check_template_expressions.py`（22 项）

- **§1 取模板用「配平的 div 深度」**：`<div id="app">` → 它的 `</div>`。
  **不许用「到文件末尾」** —— 文件末尾还有约 **550 行** `<script>`，一起扫进来就把 JS 当模板扫。
  实测模板 **162,656 字符 / `<div>` 438 对 / 注释 124 条**，与浏览器 `DOMParser` 出来的
  **438 对 / 124 条逐项相同**（说明取到的确实是同一块东西）。
- **§2 全量扫 607 个表达式**（357 条 `{{ }}` + 250 条带括号的属性值），逐个查括号与引号。
  阈值不是拍的：就取实测值 357 / 607，作用是**不许空转**。
- **§3 内建自测：5 个坏样本 + 6 个好样本，且与真模板共用同一个 `imbalance()`。**
  各写一份的话，改坏真模板那条时自测照样全绿，反向约束就失效了（规则 31.6）。
  好样本里特意放了 `x ? ')' : '('` 和 `m["}"]`：**字符串字面量里的括号不算**。
- **§4 历史缺陷不回潮**：带 `]` 的那一行必须**恰好 1 处**，不带 `]` 的必须 **0 处**。
  后一条防的是「把整段删掉」式的假修复。
- **§5 语料名不许写死**（见第 8 节）。
- **已知边界**：不识别**正则字面量**里的括号（`/(/` 会误报）。当前模板 0 处；
  真出现时再决定是加支持还是显式白名单，**不许默默吞掉**。

### 7. 假绿检验 `tests/_falsify_v1146.py`（5 项全 HIT）

- **正向**：A 删掉那个 `]`（V11.27 原样）→ 命中「缺少 ]」；B 把语料名写回字面量 `Brown` →
  命中「模板里还在把语料名写死成」；C 多一个右括号 → 命中「多了一个 )」。
  （A 与 C 是**两个方向**：缺失与多余，扫描器两边都得管。）
- **反向**：D 配 A 的坏源码 + 把 §2 的判据放宽成 `check(True,` → 那条消息**必须消失**；
  E 配 B 的坏源码 + 放宽 §5 的判据 → 同样必须消失。
- 顺带把 `reverse_case` 从 `_falsify_v1145.py` **提到 `_falsify_v1126.py`**（改名
  `reverse_checks`，接受「一次改多份文件」的补丁列表）—— 两版检验要同一份实现；
  提上来之后 V11.45 那套**重跑仍是 6/6 HIT**（重构没有把旧约束改坏）。
  同时把 `_INFLIGHT` 从「单份文件」改成 `path → bytes` 的字典：反向约束要**同时**改
  源码与被放宽的判据，只记一份的话，另一份会在异常/信号下停在坏状态里。

### 8. 同一场验收抓到的第二处：搭配面板说的语料名是假的

`/api/word/orchestra/collocations` 的 `stats.corpus` 报的是 **`brown.zip+OANC`**，
而模板写死：

```diff
- Brown {{ (collocStats.corpus_tokens / 10000).toFixed(0) }} 万词符 · 窗口 ±{{ collocStats.window }}
+ {{ collocCorpusLabel }} {{ (collocStats.corpus_tokens / 10000).toFixed(0) }} 万词符 · 窗口 ±{{ collocStats.window }}
```

界面显示「**Brown** 1160 万词符」——1160 万根本不是 Brown（Brown 只有 100 万），
而同一页的词族徽章（V11.43 改过）写着「**Brown + OANC**」。**一页两句话互相矛盾。**

修法：前端新增 `collocCorpusLabel`（值 = `collocStats.value.corpus || '搭配语料'`），
模板三处（标题、库缺失、无数据）统一用它 —— 语料名**只能来自后端 meta**，
与「门槛随库存、代码不写第二份」（规则 18）同源。

顺带撤掉一句：「主库 141 万词形中约 **97%** 在百万词的语料里根本没出现过」。
语料已经是 **1,160 万**词符，这个比例**已经复现不出来**，留着就是负债（规则 11）。
改成「语料规模有限，低频词在里面可能一次都没出现过」——不写不确定的数。

修好后的界面实测：`brown.zip+OANC 1160 万词符 · 窗口 ±4`。

### 9. 两套版本号第一次分开

这一版**后端一行没动** → `API_VERSION` 停在 **V11.45**，`APP_VERSION` 是 **V11.46**。
V11.19 起这两个号一直相同，**这次是「后端号只在真动后端时递增」这条规则第一次产生效果**，
不是漏改。

### 10. 已知未修（只报数，没混进这次提交）

1. `collocations.db` 的 meta 里 `corpus_files` 仍是 **500**（只数了 Brown 的 500 个文件），
   OANC 的 **8,824** 篇没算进去 —— 改它要重建库的 meta，本版不动。
2. 词族那段说明文字「Brown + OANC 书面语料」仍是前端写死的
   （`/api/word-family/status` 只下发 `ranking: "zipf+corpus"`，不发音料名）。
   当前是**真的**，但背后没有源头可依 —— 与本版修的第 8 节是同一类问题，只是还没出事。
3. 搭配面板仍会把 `had` 显示成 `had` 的搭配词（V11.45 已报过的同一批 6,692 行自配对）。

### 🕸 V11.45 - 共现网络（T10 第 7 项）：「它的搭配词之间，谁跟谁抱团」

### 1. 它回答的不是搭配那个问题

第 5 项（V11.36 的搭配网络）已经给了「词 → 搭配词」。第 7 项要的是**网络**，
所以这一版做的是：

> 给定 `orchestra`，它的一阶搭配词是 symphony / opera / chorus / metropolitan / conducted……
> **这些词彼此之间共现得最多的是哪几对？**

实测出来的答案确实像语义场的骨架：

| 中心词 | 最强的几条边（PMI） |
|---|---|
| `orchestra` | `metropolitan–opera` 8.9 · `chorus–metropolitan` 8.7 · `berlin–philharmonic` 8.7 · `opera–symphony` 8.1 · `chorus–conducted` 6.3 |
| `goals` | `achieving–objectives` 7.2 · `objectives–strategic` 6.7 · `accomplish–objectives` 6.6 · `achieve–objectives` 6.5 |
| `beliefs` | `attitudes–practices` 6.0 · `attitudes–knowledge` 5.9 · `cultural–religious` 4.6 · `core–values` 4.2 |
| `radio` | `commercial–mobile` 6.2 · `stations–tv` 6.2 · `channels–stations` 5.7 · `bbc–tv` 5.4 |

### 2. 「共现网络」有两种做法，只做了一种 —— 另一种是量掉的不是忘掉的

| 形状 | 做法 | 实测 | 结论 |
|---|---|---|---|
| **A** | 一阶搭配词**彼此**之间的边 | 无向边密度 **46.5%**、过 PMI 门槛 **37.0%**、98.5% 的词至少留 1 条边 | ✅ 做 |
| **B** | 二阶扩展（`W → c → c 的搭配词`） | 每词多出 47 个词，但 **90% 只被 1 个一阶词带出来** | ❌ 不做 |

形状 B 试过救：按「几个一阶词把它带出来」投票排序（与 V11.42 给 OANC target 用的
「每语料各投一票」同一条思路）。**救不回来** —— 投票后排出来的照样是
`new / york / art / area / association` 这类通用词，因为每个一阶词都会带来自己的
高频搭配。「为什么不做二阶」写进了接口 docstring 与前端说明，没有藏起来。

### 3. 三条数据形态的坑（每条都会安静地错）

1. **表是定向的**：`(a,'L',b)` 与 `(b,'R',a)` 是**同一批事件** ——
   实测 `chorus L opera 5` ↔ `opera R chorus 5`、`had L time 150` ↔ `time R had 150`。
   所以无向边的次数 = **同一 `word` 下 L/R 两侧之和**；两边都取就是 ×2，
   **第一版就这么错了**（`had–time` 算成 624，真值 312，PMI 只差 1 bit 所以看不出来）。
2. **表里有 6,692 行自配对**（`had–had` / `time–time`，同一个词在窗口里出现两次）。
   不排掉则每个节点都有一条连自己的边 —— 看起来像「这个词跟自己很抱团」。
3. **`word` 列全是 target，`colloc` 不一定**（**28,078 个不是**）。
   所以一对词可能只有一侧有行；规则是**优先取字母序在前那一侧，没有就用另一侧**，
   取哪侧都一样（由 ① 保证），但**绝不能两侧都加**。

### 4. 边按 PMI 排，不按次数排 —— 与搭配词相反，两条都是量出来的

V11.36 给搭配词定的是「PMI 当门槛、次数当排序」。**边不能照抄**：

| 中心词 | 按次数排第一 | 按 PMI 排第一 |
|---|---|---|
| `beliefs` | `many–people` 529 次 | `attitudes–knowledge` 5.9 |
| `afraid` | `are–people` 1099 次 | `go–let` 4.0 |
| `stopped` | `reaction–was` 251 次 | `adding–reactions` 3.9 |

客观对照（200 个常用词 × 前 6 条）：

| 排序 | 端点平均 zipf（越低越具体） | 平均共现次数（证据量） |
|---|---|---|
| 按次数 | 5.10 | 185.6 |
| **按 PMI** | **4.71** | 148.0 |

理由是两个问题不同：搭配词问「**哪个最常用**」；边问「**这两个有多抱团**」，
次数会被词本身的频次带跑。PMI 门槛沿用同一个 `CONTENT_MIN_PMI`，**没有新造阈值**。

### 5. PMI 公式搬了家

查询层要在**查询时**对无向边的合计次数重算 PMI，而它不该 import
`data_processing/`（构建脚本不是运行时依赖）。所以 `pmi()` 从
`build_collocations.py` **搬到共享的 `brown_corpus.py`**，构建侧改走 `bc.pmi(...)`。
不搬的话，「库里存的那列 PMI」和「网络边上算出来的 PMI」会是**两个数**（铁律 1）。

### 6. 不新建库

共现网络是同一张 `collocations` 表的**查询时派生视图**。再存一份就是
「一个概念两套存储」（铁律 1），而且会和原表一起变旧。**九个库一条没动**。
取边用单条 `IN (...) AND colloc IN (...)`，实测 **10.8 ms/次**
（比逐词查全部的 41 ms 快 4 倍），整个接口（含节点取数）约 30 ms。

### 7. 这一版也推翻了自己两次

| | 第一版 | 修正后 |
|---|---|---|
| 无向边次数 | 624（两侧都加） | **312** |
| 守卫判据 | 把文档里的 `.db` 字样、前端**从 stats 读**门槛都判成违规 | 只禁**字符串字面量**与**常量名** |

第二条值得记：判据写太宽会把正确的事实判成红，然后要么放宽成恒真（空转）、
要么改对的代码。**先分清「禁止的是什么」再写匹配**。

**`API_VERSION` V11.44 → V11.45（第十四次）**；新增查询层 `web_service/cooccurrence.py`
（212 行）+ 接口 `/api/word/<w>/cooccurrence` + 前端「🕸 共现网络」一块。

**已知边界**：① 搭配面板**本身**仍会把 `had` 显示成 `had` 的搭配词（同一批自配对行），
本版只报数不改；② 一阶节点里有 8.8% 与前面某个节点同词族（`goals` 的 `meeting`/`meet`），
但抽查 6 例有 5 例是**假阳性**（`holy`/`wolf`、`estimate`/`approach`）→ 折叠会删掉真区分，
**不折叠**（铁律 2：能标就不删）。

---



## 🏗️ 核心架构

### 数据层
- **五个数据源**：kaikki（149.3万词）、wordnet（15.5万词）、etymology_db（47.4万词）、unimorph（19.0万词 / 19.3万条屈折关系）、morpholex（6.9万词 / 10.6万条词素关系）
- **统一数据库**：SQLite（vocabulary.db，约 4.5 GB，**238 万词条 / 141 万不同词形 / 494 万关系 / 516 万分类槽**（V11.32 补导入后）+ 106.8 万行义项标签（V11.35））
- **统一索引**：data/unified_index_v2（正向 / 倒排 / 位图 / 分类索引）
- **构建脚本**：convert_unimorph_to_jsonl.py、convert_morpholex_to_jsonl.py、build_etymology_db_from_kaikki.py、build_unified_index_v2.py、build_unified_db.py

### 查询层
- **统一查询引擎**：unified_query_engine_db.py
- **4步查询**：元数据 → 关系分类槽（按数据源分组）→ 扁平关系 → 单词网络

### API层
- **Flask后端**：web_api.py（V11.8）
- **主要接口**：
  - GET /api/search?q=xxx（模糊搜索）
  - GET /api/word/<word>（完整信息，含 relations_by_source / relations_flat）
  - GET /api/word/<word>/network（探索模式1跳）
  - GET /api/word/<word>/full_network（全图BFS）
  - POST /api/layout（布局计算）
  - POST /api/translate（翻译）

### 前端层
- **图谱渲染**：Cytoscape.js + fcose布局
- **核心功能**：
  - 探索模式/全图模式双模式
  - 雪花式增量生长
  - 节点类型筛选（10种类型）
  - 物理模式连锁碰撞
  - 底部单词解释面板
  - 导出功能/搜索历史
  - 关系词颜色分类/展开收起

---

## 🎯 核心功能里程碑

| 版本 | 功能 | 重要性 |
|------|------|--------|
| V10.15.0 | 雪花式增量生长 | ⭐⭐⭐ 核心交互 |
| V10.17.0 | 短语自动拆分 | ⭐⭐⭐ 核心功能 |
| V10.20.0 | 跨路径连接边 | ⭐⭐ 重要优化 |
| V10.23.0 | 词形还原 | ⭐⭐⭐ 核心功能 |
| V10.26.0 | 新节点碰撞检测 | ⭐⭐ 重要优化 |
| V10.30.0 | 物理模式连锁碰撞 | ⭐⭐ 交互增强 |
| V10.31.0 | 全图模式优化 | ⭐⭐ 性能优化 |
| V10.32.0 | 渲染性能优化 | ⭐⭐ 性能优化 |
| V10.34.0 | 底部单词解释面板 | ⭐⭐⭐ 核心功能 |
| V10.37.0 | 导出功能+搜索历史 | ⭐ 实用功能 |
| V10.39.0 | 关系词颜色分类 | ⭐ 视觉统一 |
| V10.41.0 | 关系词展开/收起 | ⭐ 体验优化 |
| **V11.0** | **多源联合检索架构（五源 + 源/分类槽/标签过滤）** | ⭐⭐⭐ 架构升级 |
| **V11.1** | **关系过滤侧栏 + 本地 Ollama（qwen2.5）** | ⭐⭐ 体验提升 + 隐私本地化 |
| **V11.2** | **AI 引用 + 构词法分析 + 分类槽折叠** | ⭐⭐ 可追溯性 + 长列表折叠 |
| **V11.3** | **释义默认双语（英文+中文并排）+ 例句默认折叠** | ⭐⭐ 双语零点击 + 例句按需展开 |
| **V11.4** | **AI 深度分析基于数据库内容 + 图谱背景去点阵** | ⭐⭐ 回答可追溯 + 纯白图谱 |
| **V11.5** | **AI 回答严格性加强（禁止通用知识补位、禁止推测）** | ⭐⭐ 库里没有就说没有 |
| **V11.6** | **构词法接入统一严格性 prompt + 详情页构词法面板** | ⭐⭐ 补上编造漏洞 + 接上闲置接口 |
| **V11.7** | **前端模块化拆分（P2）** | ⭐⭐ app.js 3343→1468 行，拆成 9 个文件 |
| **V11.8** | **艾宾浩斯学习曲线可视化 + 单词本操作闭环** | ⭐⭐ SVG 曲线讲清「复习 vs 不复习」+ 补齐 toggleVocabBook |
| **V11.9** | **导入 txt 词表文件** | ⭐⭐ 12 种格式解析 + GBK 自动识别 |
| **V11.10** | **词表（Deck）多学习计划** | ⭐⭐⭐ 不同阶段不同词表，自动算每日配额 |
| **V11.11** | **单词本后端持久化** | ⭐⭐⭐ 不再只存 localStorage，换设备不丢 |
| **V11.12** | **SM-2 自适应间隔** | ⭐⭐⭐ 替换固定间隔，每个词独立难度系数 |
| **V11.13** | **主动回忆测验** | ⭐⭐⭐ 从被动再认升级到主动检索 |
| **V11.14** | **学习报告** | ⭐⭐ 趋势 / 难词 / 强度分布 / 进度预测 |
| **V11.15** | **词族学习路径（后端）** | ⭐⭐⭐ 学会一个词根，一次带走一整族单词（19.2 万词干 / 88.8 万对） |
| **V11.16** | **修复服务启动即崩 + 启动验收** | ⭐⭐⭐ 重定向下输出编码缺陷；新增 2 个可跑测试 |
| **V11.17** | **词族学习路径（前端）** | ⭐⭐⭐ 同族词查询 / 一键加入词表 / 索引未建优雅降级 |
| **V11.18** | **词族排序修复 + 语料词频 + 黏着词根退路** | ⭐⭐⭐ 常用词优先（Brown 语料词频）；`spect` 这类词根可查 |
| **V11.19** | **修「英文翻译不出中文」**（AI 超时后静默把英文原文当译文返回） | ⭐⭐⭐ 失败不再冒充成功；`keep_alive` 消除冷启动 50s 卡顿 |
| **V11.20** | **图谱导出 PNG / JSON**（T4 盘点 ①：旧版有、换架构时整块丢失） | ⭐⭐ 画完图谱能存下来、能分享；空图不产出空文件 |
| **V11.21** | **AI 学习建议 / 记忆提示 / 错词分析**（T4 盘点 ⑤） | ⭐⭐⭐ 「学→测→诊断→建议」闭环补齐；旧版靠不存在的 `difficulty` 字段挑难词，新版全部取自真实报告数据 |
| **V11.22** | **每日学习计划**（T4 盘点 ④，**T4 至此全部收尾**） | ⭐⭐⭐ 「今天该学什么」有了答案；顺手修掉三处「数字与承诺不符」的口径缺陷（每日配额退化成每批配额等） |
| **V11.23** | **修「下拉框切词表 → 保存」写坏词表**（真实浏览器验收发现） | ⭐⭐⭐ 一条静默的数据破坏路径（词表被写成每天 30 个、目标日在过去）；同时修好无头桩吞 watch 导致机验全盲 |
| **V11.24** | **「⭐ 收藏」并入单词本**（真实浏览器全量验收发现） | ⭐⭐⭐ 消掉「一个概念两套存储」：点收藏角标会变、单词本却不涨；旧收藏数据迁入不丢弃。新增「加入单词本」按钮入口 |
| **V11.25** | **词表导入导出 Anki / CSV**（T5，队列里最后一项成体系功能） | ⭐⭐⭐ 单词本能进能出：导出直接拖进 Anki（两列，无需改模板映射）、CSV 给 Excel 用；导入认 Anki 文件头 / 标签列 / 引号字段 / HTML。测试钉住「导出→导回逐字一致」 |
| **V11.26** | **本地存储形态加固**（真实浏览器全量验收挖出的第二个断层） | ⭐⭐⭐ 外部数据整块进状态前先验形态：存成数组会让复习静默失效、加的词刷新就没；搜索历史存坏会让整站白屏。坏数据不静默（备份 + 横幅）、好数据不连坐 |

---

## 📦 文件说明

### 核心文件（当前版本在用）
```
morpheme/
├── build_unified_db.py          # 构建SQLite统一数据库
├── unified_query_engine_db.py   # 统一查询引擎
├── web_api.py                    # Flask后端API服务
├── static/
│   ├── index.html                # 前端图谱页面
│   ├── cytoscape-fcose.min.js   # fcose布局扩展
│   ├── cose-base.js              # cose布局基础
│   └── layout-base.js            # 布局基础
├── requirements_web.txt          # Web服务依赖
├── start_web.sh                  # 启动脚本
└── README_web.md                 # Web服务说明文档
```

### 历史版本归档
```
archive/历史版本/
├── webapp_v10.1.0.zip ~ webapp_v10.41.0.zip
└── （共63个历史版本压缩包）
```

---

## 🚀 快速开始

### 1. 启动 Ollama（V11.1 起 AI 依赖）
```bash
ollama serve           # 启动 Ollama 服务（保持后台运行）
ollama pull qwen2.5     # 首次拉取模型
```

### 2. 构建数据库
```bash
python3 data_processing/build_unified_db.py \
  --index-dir ./data/unified_index_v2/ \
  --kaikki ./data/sources/wiktionary/kaikki.org-dictionary-English.jsonl \
  --wordnet ./data/sources/wordnet/wordnet.jsonl \
  --etymology-db ./data/sources/etymology_db.jsonl \
  --unimorph ./data/sources/unimorph/unimorph_relations.jsonl \
  --morpholex ./data/sources/morpholex/morpholex_morphemes.jsonl \
  --output ./data/unified_db/vocabulary.db
```

### 3. 启动Web服务
```bash
python3 web_service/web_api.py --db ./data/unified_db/vocabulary.db --port 5000
# 可选：--ollama-url http://localhost:11434  --ai-model qwen2.5
```

### 3. 访问
打开浏览器访问：http://localhost:5000

---

### 🩺 V11.47 - 体检后的两项修复：oewn 索引 + 关系列表如实报数

### 1. 是什么

用户问了两件事：**检索层要不要优化、前端展现的内容要不要增删**。这一版**先量再答**，
量出来的结论与直觉相反 —— 于是只修了两个**具体的缺陷**，并明确**否掉**了两项本来想做的优化。

### 2. 检索层：量掉了两个「看着该做」的优化

| 想做的优化 | 量到的上限 | 结论 |
|---|---|---|
| 连接池 / 复用连接 | 一次查词现开 **12 个连接**、摸 6 个库；把 8 个库**全部 open 一遍只要 3.5 ms**（`vocabulary` 2.0 / `collocations` 1.0 / 其余 ≈0），而端到端约 **135 ms** | 收益 **4% 封顶**，不做 |
| SQL 调优 | 主路由 **SQL 8 ms / Python 93 ms**；`/collocations` 18.9 / 132.9 | 瓶颈在拼 JSON 与行转字典，不在查询 |

量法：`tests/measure_retrieval_cost.py`（每路由耗时 + 连接数 + 连了哪些库）、
`tests/measure_route_sql_profile.py`（把 `sqlite3` 包一层，逐条语句计时）。

### 3. 真正的浪费不在延迟，在传输

`take` 的主响应 **274 KB / 927 条关系**（`light` 325 KB、`good` 273 KB）。拆开看：
`metadata` 65 KB、`relations_flat` 87 KB、`relations_by_source` **140 KB** —— 后两者是
**同一批关系的两份形态，同时下发**。而页面每个类型最多渲染 **30 条**，
实际可见 **214 条（24%）**。

这一条**本版只报数、不改**：动它要同时改前端的派生逻辑（侧栏计数依赖全量）与图谱的取数路径，
属于要单独立项的设计题，不适合塞进「修缺陷」的版本里。

### 4. 修的第一处：oewn 少了 `(pos, off)` 索引（真缺陷）

查询层取「一个词的若干义项」时拼的是 `(pos=? AND off=?) OR (pos=? AND off=?) …`。
`synset_domain` 上只有 `(kind,label)`、`antonym` 上只有 `(word)`/`(t_word)` —— 都覆盖不到这个形状：

```
synset_domain  8.80 ms  SCAN          →  0.29 ms  MULTI-INDEX OR (idx_dom_synset)
antonym        4.80 ms  SCAN          →  0.29 ms  MULTI-INDEX OR (idx_ant_synset)
```

**不夸大**：`/wordnet` 路由端到端只省 **3–8 ms（5–15%）**（take 52.5 → 44.4 ms）——
因为该路由的 Python 开销本来就占大头。索引本身没有副作用（建 144 ms、库 +0.3 MB）。

落地点：`data_processing/build_oewn.py`（新建库就带索引）+ 一次性脚本
`data_processing/add_oewn_indexes.py`（对已有库补索引，默认干跑）。写库协议照旧：
**备份 → 单事务 → 证明旧行一条没变 → 复验执行计划**。`CREATE INDEX` 不改数据，
所以证明方式换成「两张表的全量内容哈希前后一致」（14,699 / 7,988 行，哈希逐字节相同）。

### 5. 修的第二处：关系列表静默截断（三个视图都有）

侧栏写着「**927 / 927 条**」，标签页每类只给 `slice(0, 30)` 且**一个字都不说** ——
695 条被静默隐藏，用户无从知道它们去哪了。这直接违反「隐藏必须报数」。

⚠️ **第一版只修了「按类型」那个视图**，另外两个（按大类、按数据源）照样截断 ——
是读模板时数出来的：`grep '\.slice(0,'` 一共 **3 处**。现在统一为：

- `relationLimitOf(key)` —— 上限只在这一处定义（`RELATION_PAGE = 30`），key 区分视图
  （`type` / `cat::sub` / `src::slot`）；
- `relationHiddenCount(key, total)` —— 报出「共 N 条，已显示 30 条」；
- `expandRelationType(key, total)` —— 「展开剩余 N 条」一次性放到全量。

真浏览器实测：`take` 页面上 4 个块各报「共 270 / 428 / 47 / … 条，已显示 30 条」，
点第一个（「展开剩余 240 条」）后 `.relation-word` 从 **223 → 463**，正好 +240。
换词时 `resetRelationLimits()` 复位，避免上一个词的展开状态带过去。

### 6. 前端该不该增删面板：用命中率回答

三层各抽 60 词（种子 20261018，`tests/measure_panel_coverage.py`）：

| 面板 | 常用词 | 中等词 | 生僻词 |
|---|---|---|---|
| 释义 + 关系 | 100% | 100% | 100% |
| 词族 | 97% | 98% | 98% |
| 搭配 | 80% | 83% | **3%** |
| 共现网络 | 78% | 78% | **2%** |
| ECDICT 参考 | 100% | 100% | 43% |
| 美式读音 | 98% | 100% | 20% |
| 词网义项 | 80% | 60% | 12% |

**没有命中率为 0 的面板** → 「删面板」没有数据支持。生僻词那 4 个低命中率的是语料规模决定的，
界面已经写清了原因。所以结论是：**不增减面板，改密度与计数口径**。

⚠️ 这支队第一次跑出来「词族 **0%**」，差点被当成「词族完全没用」—— 实际是**判据写错了**：
词族 BluePrint 的响应是 `{ok, data:{…}}` 包着的，与 `/api/word/*` 的裸对象**形状不同**。
剥掉 `data` 之后是 97% / 98% / 98%。**验证脚本的口径必须与被测代码一致**。

### 7. 守卫与假绿检验

- `tests/check_oewn.py` 185 → **194 条**：`§1` 的索引清单加上两个新索引；新增 `§1b`
  —— 真库必须 `SEARCH`、`/wordnet/status` 必须把索引报出来，并配**内建自测**：
  在内存里建一张无索引的同形表 → 同一条 SQL 必须 `SCAN`，建索引后必须 `SEARCH`
  （**共用同一个 `or_chain_sql()`**，各写一份的话改坏真库那条时自测照样全绿）。
- `tests/verify_frontend_headless.js` 新增 **第 30 节**（29 节 → 30 节）：默认上限 30、
  报出剩余、展开后归零、上限按类型独立、模板里**任何数字字面量截断都不许留**、三个视图都要覆盖。
- `tests/_falsify_v1147.py` **7/7 全 HIT**：A 把「不许 SCAN」判反、A2 把「必须用上索引」判反、
  **B 在真库上 `DROP INDEX` → 守卫红**（产物级改坏，这条最要紧：源码检查只读文本，
  真正决定快慢的是库里的索引在不在）、C/D 反向约束（坏产物/坏源码 + 放宽判据 → 那条消息必须消失）、
  E 把「还剩多少」改成恒 0、F 模板改回字面量 30、G **只把「按大类」那一处改回字面量**（证明三视图覆盖不是空转）。
- 探针：`/api/wordnet/status` 新增 `indexes` 字段 —— 「索引在不在」**没法从数据里看出来**
  （少了它查询结果一模一样、只是慢 20 倍）。

### 8. `API_VERSION` 重新对齐

V11.46 后端一行没动 → `API_VERSION` 停在 V11.45。本版动了后端产物（`oewn.db`）与
`/wordnet/status` 的字段 → **`API_VERSION` V11.45 → V11.47（第十五次递增）**，
`APP_VERSION` 同步为 **V11.47**。

### 9. 已知未修（只报数，本版不改）

1. 关系数据两份形态同发，且 **75% 的关系条目不显示**（见 §3）。
2. `/api/word/<w>/relations`（`take` 要 **280 ms**）与 `/metadata` 这两个接口，页面**根本不打** ——
   属于对外 API 的存量，要不要留下是产品决定。
3. 生僻词仍有 4 个空面板。
4. 搭配面板仍把 `had` 当 `had` 的搭配词（同一批 6,692 行自配对，共现那侧排掉了、搭配这侧没动）。

⚠️ **工具坑（又一次）**：`cp` 复制 `oewn.db` 到 `/tmp` 出来**大小一样、里面一张表都没有** →
`CREATE INDEX` 报 `no such table`。改用 Python `shutil.copy2` 后正常。
复制 sqlite 库之后**必须 `SELECT count(*) FROM sqlite_master` 验一遍**，别只看文件大小。

---

### 🧊 V11.80 - 前端不再依赖 CDN：Vue / Cytoscape 落成本地固定副本（**断网白屏**修复）

**这一版修的是一个"只在断网时出现、而且所有测试都看不见"的缺陷**：`index.html` 头两行
从 `unpkg.com` 引 Vue 与 Cytoscape，断网 / CDN 被墙 / 公司防火墙拦 CDN 时**整站白屏**。
桌面安装版把它变成致命问题 —— 用户双击图标 → 浏览器打开 `127.0.0.1:5099` → 白底，
而 `--windowed` 打包版**没有控制台**，连报错都看不到。

#### 1. 为什么无头回归一直照不出它

`verify_frontend_headless.js` 用 `vm` 直接 `require` `js/*.js`，**从不加载这两个 CDN 文件**，
cytoscape 还是桩。所以 35 节全绿与"页面能不能起来"是两件不相干的事。
（这条隐患 AGENTS §6 早就记着，记了十几个版本，一直是"知道但没修"。）

⚠️ 与 **V11.46** 修的「整站白屏 19 个版本」**不是同一件事**：那次是 `index.html` 里一个模板表达式写错（`]`），这次是**资源根本没加载进来**；症状都是白屏，排查路径完全不同（先看 dump 里有没有 `data-v-app`：没有 = Vue 根本没挂载）。

#### 2. 改了什么

| 位置 | 改法 |
|---|---|
| `frontend/vue_latest/vendor/vue.global.prod.js` | 新增，Vue **3.5.44**（170,605 B） |
| `frontend/vue_latest/vendor/cytoscape.min.js` | 新增，Cytoscape **3.28.1**（365,827 B） |
| `frontend/vue_latest/vendor/LICENSE.vue.txt` / `LICENSE.cytoscape.txt` | 两个库各自的 MIT 全文（AGPL 项目分发第三方二进制必须随附声明） |
| `frontend/vue_latest/vendor/MANIFEST.json` | 版本 / 来源 URL / sha256 / 字节数，全部登记 |
| `frontend/vue_latest/vendor/README.md` | 为什么放进仓库、怎么升级、升级后必须人工过一遍什么 |
| `frontend/vue_latest/index.html` | 两行 `<script src>` 指向 `vendor/`，顺序不变（vue 在前） |

两个顺带纠正的事实：

- **原来引的是开发构建**。`vue@3/dist/vue.global.js` 带警告、带 devtools、未压缩（约 590 KB）；
  发布版换成 `vue.global.prod.js`。两个都**含模板编译器**（`vue.global` 家族是 full build），
  所以 in-DOM 模板照旧工作，行为差异只有"警告不再打印" —— 而打包版根本没有控制台，
  那些警告本来就没人看得到。
- **`vue@3` 是浮动标签**。unpkg 当时 302 到 **3.5.44**；也就是说以前的"能跑"
  是"那一刻的 CDN 状态"，CDN 升到 3.6 时前端会在**没人改过任何代码**的情况下变样。
  钉死版本 + 校验哈希之后，仓库里是哪一版就是哪一版。

#### 3. 怎么证明"真的不依赖外网"

静态守卫证明不了"页面真能起来"，所以在**真浏览器 + 真断网**里做了一次前后对照：

```
msedge --headless=new --user-data-dir=%TEMP%\e1 ^
       --host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1" ^
       --virtual-time-budget=9000 --dump-dom http://127.0.0.1:5099/
```

| 版本 | `data-v-app`（Vue 是否挂载） | dump 出来的 DOM |
|---|---|---|
| 改前（CDN） | **0** → 没挂载 | 321,289 B（整份未编译模板原样留着 = 白屏） |
| 改后（本地） | **1** | 9,662 B（只剩 v-if 为真的分支 = 真渲染了） |

改前那份 dump 里搜不到 `Vue版 V11.`（`{{ appVersion }}` 没被编译）；改后是 `Vue版 V11.79`
（实测时 `APP_VERSION` 还没升到 V11.80）。

⚠️ 第一次跑这条命令时 `--host-resolver-rules="MAP * ~NOTFOUND"` 把 **127.0.0.1 也拦了**，
dump 出来的是 Chromium 的网络错误页（`<title>127.0.0.1</title>`、321 KB 里全是错误页模板）——
**必须加 `EXCLUDE 127.0.0.1`**，否则你验的是"错误页能不能显示"。

#### 4. 守卫与假绿

新增 `tests/check_offline_assets.py`（**7 节 22 项**）：

| 节 | 钉住什么 |
|---|---|
| §1 | `index.html` 与全部 `.css` 里 **0 个外链**（`http(s)://` 与协议相对 `//`） |
| §2 | 每个被引用的本地资源**真实存在**（否则还是白屏，只是原因不同） |
| §3 | `vendor/` 的 sha256 / 字节数 / 版本串与 MANIFEST 一致（防"下载到 HTML 错误页"） |
| §4 | 双向闭合：登记了必须被引用，引用了必须登记（防"白进安装包"） |
| §5 | vue 必须排在 cytoscape 之前（顺序 = 依赖顺序） |
| §6 | 报告 vendor 体积（不算失败） |
| §7 | harness 的 `CY_LIB_VERSION` 必须与 MANIFEST 一致 |

三个"守卫差点假绿"的地方：

1. **必须剥注释再扫**。`index.html` 里那段解释"以前用 unpkg"的注释本身含
   `https://unpkg.com` —— 本仓库已因"守卫读到自己注释"红过三次，第四次没让它发生。
2. **`:src="tab.iconImg"` 会被当成资源引用**。正则加了 `(?<![:.\-\w])` 才只认静态属性；
   不加，§2 会报"缺 `tab.iconImg`"（假红）。
3. **`style.css` 里一个 `url()` 都没有**，于是"css 里 0 个外链"是**恒真断言** ——
   等于没写。为此加了 §1.4（css 目录至少扫到 1 个文件）当地基，并在假绿检验里
   专门塞一条 `url(https://…)` 给 §1.2 造牙。

**还有一处是「改完才发现别人在读它」**：harness 第 20 节原来用
`HTML.match(/cytoscape@([0-9]+\.[0-9]+\.[0-9]+)/)` 从 `index.html` 的 CDN URL 里读版本号，
再与白名单常量 `CY_LIB_VERSION` 比对。URL 一换成本地路径，它立刻以**「（解析不到）」**的姿态红了 ——
**这次是它帮了我们**：那条断言**不许跳过**（宁可红，也不能拿一份来路不明的白名单继续放行，
「假装还在校验」比不校验更糟）。现在它改读 `vendor/MANIFEST.json`。
**判据：动一个数据源时（哪怕只是"换个地方放同一个值"），先 grep 谁在读它。**

`tests/_falsify_v1180.py` **9 个变异 28/28 HIT**（含"换库不换白名单"：把 harness 的
`CY_LIB_VERSION` 改成 3.29.0，§7.4 必须红）。

#### 5. 连带改动

- `tests/measure_code_size.py`：`vendor/` 进 `SKIP_DIRS` —— 那 530 KB 一行都不是本项目写的，
  算进"本项目多少行"会让这个数字失去意义（与排除 `venv_rag/` 同一个理由）。
- `tests/extract_cy_style_whitelist.py` 与 harness 第 20 节的注释：**不再 curl**，
  白名单直接从仓库里那一份 bundle 提取 —— "白名单依据的库"与"页面加载的库"必须是同一个文件。

#### 6. 版本号

`APP_VERSION = 'V11.80'`，`API_VERSION` **停在 V11.78**（后端一行没改，只动 `index.html`
与静态资源）。**这是 V11.19 起两套号第五次分开**（前四次 V11.46 / V11.48 / V11.67 / V11.79），
不是漏改。

规模 **95,431 → 96,066**（+635 = `tests` **+629**「`check_offline_assets.py` 394 + `_falsify_v1180.py` 230 + `measure_code_size.py` +5」/ 前端 js **+2**「`app.js` 版本注释」/ html **+4**「`index.html` 的 vendor 两行 + 那段说明」；`frontend/vue_latest/vendor/` 属第三方固定副本，**不计入**）。

---

### 🛡 V11.81 - 商店版防御层：五件「出事后还能查」的事

**这一版的目的一句话**：把这个 Windows 版本上架（约 30 元）卖给**普通用户**，
所以真正要解决的不是功能，而是「环境问题 → 海量售后」。五项改造都朝同一个方向：
**让程序自己在出事时说出人话**，而不是留给用户一句「打不开」。

#### 1. 五项与本版的落点

| # | 要求 | 落点 | 关键判据 |
|---|---|---|---|
| ① | 全局崩溃日志（留遗言） | `web_service/crashlog.py` **331 行** | 三个捕获点 + 1 MiB 轮转 + 同堆栈 60 s 去重 |
| ② | 启动环境自检 | `web_service/sysenv.py` **176 行** | Win10 看 **build ≥ 10240**；内存看**物理总量** |
| ③ | 首次启动免责声明 | `web_service/consent.py` **119 行** + `consent-module.js` **200 行** | `accepted is True` **且**版本相同 |
| ④ | 前端帮助与 FAQ | `help-module.js` **325 行** | 路径**全部**来自 `/api/sysinfo`；开目录**只送键** |
| ⑤ | 安装包运行库检测 | `tests/check_runtime_deps.py` **381 行** + `.iss` 的 `[Code]` | **先量**（PE 导入表）再决定要不要装 redist |

#### 2. 每一项里那个「必须这么写」的决定

##### 2.1 崩溃日志：**三处**捕获点，少一处就漏掉最常见的那类

`sys.excepthook`（启动期 / 主线程）+ `threading.excepthook`（后台线程，如
`--warm-translate` 的预热线程）+ Flask 的 `@app.errorhandler(Exception)`。

第三处不是「顺手加上」：**Flask 会把请求期异常在内部消化成一个 500 响应，
`sys.excepthook` 永远看不到它** —— 只装两处的话，日志里会安静得像是从来没出过错，
而用户那边每点一次就白屏一次。

配套的四条策略，每条都对应一种真实死法：

| 策略 | 为什么 |
|---|---|
| 1 MiB 轮转（`crash.log` → `crash.log.1`） | 桌面版可能连续崩一整天；没有上限就是磁盘写满 |
| 同堆栈 **60 s 内去重** | 启动期崩溃循环**能在几秒内写满磁盘**，而且日志会被同一堆栈淹没 |
| 附 `console.log` 尾巴 4 KB | windowed 下没有控制台，启动卡死时 `console.log` 比 traceback 更有信息 |
| 跳过 `SystemExit` / `KeyboardInterrupt` | 否则 `--selftest` 的正常退出会被写成「崩溃」 |

`ETYMOLOGY_NO_DIALOG=1` 时只写 stderr：`MessageBoxW` 会一直挂着等人点，
自动化脚本永远等不到返回（本仓库在 `.iss` 与 `_alert` 里都吃过这一口的邻居版本）。
`--crash-test` 是**诊断开关**：主动抛一次，用来验「钩子 → 写盘 → 弹窗」整条链路。

##### 2.2 环境自检：失败要**放行**

- Win10 的判据是 `major == 10 and build >= 10240`，不是「版本号看起来像」；
  Win11 也是 major 10（build 22000+），所以只卡 major 与 build 下界就够。
- 内存用 **`GlobalMemoryStatusEx` 的物理总量**，不用「可用内存」——
  可用量随浏览器/微信浮动，同一台机器隔十分钟结论就可能翻面，
  那种门禁**用户复现不了，我们也解释不清**。
- **检测失败一律放行**：`GlobalMemoryStatusEx` 失败、`getwindowsversion()` 抛异常、
  跑在非 Windows 上，全部返回「满足」。理由：**「检测不出来」不等于「不满足」**，
  把不确定当否会把少数正常用户挡在门外，而他们恰恰是最不会反馈的那批人。
- 阈值只有 `sysenv.MIN_LOCAL_AI_GB` **一处**，前端**不许再写一个 16**：
  两边各写一份，改一处忘一处，用户就会看到「界面说能开、后端说不行」。
- 本机实测 63.9 GiB / build 19045，正常路径**永远走不到**低配分支 ——
  所以留了两个注入点 `ETYMOLOGY_FAKE_MEM_GB` / `ETYMOLOGY_FAKE_WIN_BUILD`，
  否则那两条断言只能靠「读代码相信它」，那是假绿。

处置是**分级**的：Win7/8 **拒绝运行**（依赖压根装不起来，放进去只会变成「双击闪退」）；
内存不够**只禁用「本地模型」这一项**（查词/词源/搭配与内存无关，把它们一起禁掉是迁怒）。

##### 2.3 免责声明：按**版本号**记同意，写不进去也要给一条出路

判据是 `accepted is True` **且** `accepted_version == DOC_VERSION`：

- 只记 `accepted: true`，等于**替老用户同意新条款** —— 文案一改，所有人都被默认签了字；
- 版本号**只认后端的 `consent.DOC_VERSION`**，客户端传什么都不看 ——
  否则一个开着旧页面的标签页能把「旧版条款」记成新版的同意；
- `bool(data.get('accepted'))` 会把字符串 `"yes"` 当成同意 → 改成 `is True`，
  路由对 `"yes"` / `1` 一律 400。

两条方向相反的容错，都是刻意的：

| | 方向 | 理由 |
|---|---|---|
| **显示** | fail-**closed**（后端读不到也弹） | 条款必须先看见 |
| **记录** | fail-**open**（写不进去给一条显式的「仍然进入（本次不记录）」） | **一个永远关不掉的弹窗比没有弹窗更糟** —— 用户会认为程序坏了，然后来退款 |

那条「仍然进入」不是静默绕过：它是一次显式点击，且在 `localStorage` 记一笔，
下次启动后端还说要同意时**会自动补写一次**，不会每次启动都拦。
写盘用 `os.replace` 原子替换（断电不会留下半截 JSON），失败返回
`(record, persisted, error)` → 路由 **200 + `persisted: false`**，不是 500。
遮罩 `z-index 20000` 压过 AI 设置弹窗（3000）：首次启动时它必须是页面上**唯一**能操作的东西。

##### 2.4 帮助页：**一个路径都不许写死**

打包后用户目录在哪由 `paths.py` 决定（`ETYMOLOGY_USER_DIR` 可改道、词库还能被
`--data-dir` 改）。帮助页写死一段 `%LOCALAPPDATA%\...` 等于给用户一条**通向空目录**的路 ——
比不给更糟：他会以为日志真的不存在，然后放弃反馈。所以：

- 环境表（系统版本 / 物理内存 / 运行方式 / 词库目录 / 用户数据 / 日志目录 / 崩溃日志）
  **全部**来自 `/api/sysinfo`；拿不到就显示「读不到」，**不编假路径**；
- 「打开」按钮**只送键**（`log` / `user` / `data`）—— 后端白名单是唯一防线，
  前端这一道是纵深（非法键**一个请求都不发**）；
- 正文里的路径用 `{{token}}` 由后端值填，内存不足的原因用 `mem.reason` **原话**：
  帮助页若也写一句「需要 16 GB」，后端改成 24 之后它就开始骗人；
- 帮助页**只读**：不发任何写请求（唯一的 POST 是 `open-folder`，它不改文件），
  不碰 `localStorage`；打开才读、读到就缓存。

`z-index 3200`：压过 AI 设置（3000），低于免责声明（20000）—— 没同意条款时不能被帮助盖住。

##### 2.5 运行库：先**量**，再决定要不要提权

传统答案两句，两句在这个工程里都站不住：「Python 程序要先装 VC++」——
PyInstaller 已经把 `VCRUNTIME140.dll` / `VCRUNTIME140_1.dll` 打进 `_internal\`，
**带了就不必再装**；「反正系统里有」—— 那是**开发机**的事实，不是目标机的。

所以 `tests/check_runtime_deps.py` 直接读产物的 **PE 导入表**（29 个二进制 / **202 条**
导入边），逐个核对「随包带了 / Windows 自带 / 谁都没提供」。实测结论：**零缺口** ——
非系统依赖全在 `_internal\` 里，**这个包不需要任何 VC++ redist**。
因此 `.iss` 仍然 `PrivilegesRequired=lowest`，只做一件事：装完**静默**核对那两个 DLL
还在不在（真实会缺的原因基本只有杀毒软件误删），缺了才弹一次，并给出两条具体出路。

清单不许手抄：`build/windows/runtime_deps.json` 由 `--freeze` 从实测结果写出，
`.iss` 的检测项从它派生（守卫 §3.5 逐项核对）。手抄一份到安装脚本里，
升一次 Python 版本就会过期，**而过期的检测比没有检测更糟：它会说「没问题」**。

#### 3. 这一版踩到的坑

| 坑 | 现象 | 处置 |
|---|---|---|
| **ISPP 把「行首的 #」当预处理指令** | 续行写成 `#13#10 +` → `Error on line 129: Unknown preprocessor directive`，安装包编译不出来 | `+ #13#10` 挂在上一行末尾；守卫 §3.6 静态钉住（只抓 `#数字`，不误伤 `#define` / `#endif`） |
| **守卫读到自己写的注释（第 6/7/8 次）** | `'err.get_response()' in src` 命中的是**注释里那句「不要写成 err.get_response()」**；帮助页注释里正面写着 `%LOCALAPPDATA%` 与 `16 GB`，于是 §5.4/§5.5 拿解释当违规 | 整行正则 / `return` 语句正则 / AST `Name` 扫描 / `_js_code()` 与 `iss_code()` 剥注释 |
| **`RESULT key = value` 是「一行一个值」** | 把整份 JSON 打进一行 → 解析被截断 → 断言恒假 | 在子进程里先算布尔，只回一个值 |
| **`_out/` 不在根目录的 .gitignore 里** | 探针截图落在仓库根 `_out/`，`git add -A` 会顺手带进去 | 探针产物改到 `%TEMP%`；`.gitignore` 只忽略了 `build/windows/_out/`（这一条留给用户决定要不要补） |
| **无头 dump 的判据不能用体积** | 渲染后 DOM 只有 14 KB，而 Chromium 的**错误页**是 318 KB —— 「体积大」恰恰说明没加载上 | 改判 `data-v-app` 出现次数（0 = 没挂载） |

#### 4. 守卫与假绿

| 守卫 | 项数 | 钉住什么 |
|---|---|---|
| `check_defense.py` | **5 节 114 项** | ①接线 ②崩溃日志真行为（子进程）③sysenv ④consent（子进程 + vm 状态机）⑤帮助页（静态 + vm 状态机） |
| `check_runtime_deps.py` | **16 项** | PE 导入表零缺口 / 清单与快照一致 / `.iss` 不装 redist；`--compile` 调 ISCC **真编译** |
| `check_help_gate.js` | **45 项** | 路径来自假后端、读不到不编、非法键零请求、token 全替换、缓存生效 |
| `check_ai_gate.js` / `check_consent_gate.js` | 11 / 30 项 | 低配机禁用本地模型、同意状态机 |

假绿检验（改坏 → 必红 → 逐字节还原）：

- `_falsify_v1181.py` **31 个变异 / 94 项全中**（A–L 是第 1/2 项，M–V 是免责声明，W–AE 是帮助页）；
- `_falsify_v1181_deps.py` **5 个变异 / 16 项全中**（挪走 `sqlite3.dll` → §1.7 红；
  删快照 → §2.1；塞 `vc_redist` → §3.3；漏检一个 DLL → §3.5；续行 `#13#10` → §3.6）。

其中 A 那个变异动的是**构建产物**（`build/windows/_out/...` 不在 git 里），
只能改名还原，`finally` + 信号接管都会改回来 —— 「改坏留在原地」在这个仓库有过先例（V11.75）。

#### 5. 连带改动

- `tests/ctx_peer_contract.json` **重新冻结**：`help-module.js → ai-settings.openAISettings`
  （帮助页的「打开 AI 设置」是转手，不自己改配置），`hub_baseline` **181 → 182**（多一个 `help` 对象）。
- `README.md` 的计数：「后端 33 个模块 / 31 个路由」「前端 23 个 `window.createXxxModule` 模块」
  「36 个 `tests/check_*.py`」。
- 真实浏览器验证：`tests/_probe_help_page.py` 对**真 index.html** 做一次最小注入
  （`onMounted` 里多一行 `ctx.openHelp('crash')`）→ 离线映射渲染 + 截图 → **逐字节还原**
  （md5 复核）。副本测不出 V11.27 那类「模板编译失败 → 整站白屏」。
  实测环境表里出现的是后端给的真路径（`C:\Users\<用户名>\AppData\Local\EtymologyRAG\logs\crash.log`）。

#### 6. 版本号

`APP_VERSION = 'V11.81'`，`API_VERSION = 'V11.81'` —— **第四十五次同步**。
理由：后端**真的改了**（新增 `crashlog.py` / `sysenv.py` / `consent.py` 三个模块，
新增 `/api/sysinfo`、`/api/app/open-folder`、`/api/app/firstrun`、`/api/app/consent`
四条路由，`/api/ai/status` 多出 `sys` 块）。这是 V11.78 之后第一次真正动接口面。

#### 7. 规模

**96,066 → 100,620（+4,554）** = `web_service` **+1,255** / `tests` **+1,958** /
前端 js **+693** / css **+503** / html **+143** / tools **+2**；
`frontend/vue_latest/vendor/` 仍是第三方固定副本，**不计入**。

---

### 🔏 V11.82 - 作者签名（暗码）+ 安装包补协议页

**先说它「不是」什么**：不是加密，也不是授权。删掉它程序照跑，解开 `pyz` 就能读出来。
唯一作用是**溯源** —— 证明「这份二进制出自本工程」，挡住「抄走代码 / 前端、改名换姓说自研」。
把这个边界写进模块头部，是为了避免后面有人拿它当安全措施去汇报。

#### 1. 一条 161 字符的摩斯码

两段明文拼成一条码：`MAY THIS JOURNEY LEAD US STARWARD`（「愿此行，终抵群星」的官方英文译法）
\+ `TRAVELER CHENW` → `MARKER`（**161 字符**，`/` 是词分隔符）。
码本身不在本文档里抄一份（`watermark.py` 里也是**跨行拼接**的，原文搜不到）：
`tests/check_watermark.py` 用自己那份码表独立解出来，再和三个载体逐字节比对。

三个载体，各自堵一条泄露路径：

| 载体 | 谁带出去 |
|---|---|
| exe 版本资源的 `Comments` 字段 | 装到用户硬盘的那份二进制 |
| `index.html` 的 `<meta name="etym-signature">` | 抄前端的人（最省事的山寨路径） |
| `--selftest` 的 `build` 行 / `/api/sysinfo` 的 `build.watermark` | 售后票据（**只报 ID** `f8d4bd0364f5`，不报码） |

#### 2. 三个刻意的设计

1. **`watermark.py`（41 行）里没有明文，也没有编码器。** 留一个「明文 → 码」的函数，
   明文就必须跟着进代码，规矩立刻作废；签名是编写时算一次的产物。
   明文**只**写在 `tests/check_watermark.py`（不进安装包）。
2. **守卫有自己一份摩斯码表。** 它不 import 被守卫的实现去解码 —— 共享实现的话，
   当初写错一个点，守卫会跟着一起错。改一个点必须让 §2.3 红，另有反证 §2.5。
3. **`.spec` 从 `watermark.py` 解析签名，不手抄。** 抄一份 = 改一处忘一处 =
   同一版本的两个载体写着两段码，而程序照跑，谁都不会发现。

#### 3. §4 的判据改成看内容，不看 mtime

第一版按 mtime 判「产物新旧」：改一个注释就把产物判成旧的，这条断言从此永远在跳过
（跳过等于没验）。现在看内容 —— 当前签名在 → 绿；是**别的**摩斯码 → 「改了码没重打包」，红；
一个都没有 → 签名功能之前的包，明确跳过。
写这条时踩了个真坑：`[.\- ]{40,}` 漏了 `/`，于是「有没有摩斯串」恒为假、过期包被判成旧包。

#### 4. 「LICENSE + 启动弹窗」早就有了，缺的是安装包里没有

`LICENSE` 本来就是 AGPL-3.0 全文（661 行），README 与首次启动的免责声明也都写着
AGPL-3.0-or-later —— 那两件事早已落地。缺的是**用户机器上根本没有协议文本**。本版补两条：

- `LicenseFile=..\..\LICENSE`：安装第一屏显示全文，点「我接受」才能继续；
- `[Files] ... DestName: "LICENSE.txt"`：留在安装目录（不加扩展名的话双击会弹
  「选择打开方式」，而小白用户到这里已经放弃了）。

#### 5. 验证

- `tests/check_watermark.py` **27 PASS / 0 FAIL / 0 SKIP**（§1 源头 / §2 独立解码 /
  §3 三个载体逐字节一致 / §4 产物 / §5 不散落）。
- 重打包（PyInstaller 51 s）：exe **7,999,840 B**；**Windows 自己读出来的**
  `(Get-Item exe).VersionInfo.Comments` = 那 161 字符（不是「在字节里搜到了」，
  是系统 API 读的）；`_internal` 里的 `index.html` 带 meta。
- `--selftest` 多出一行 `build f8d4bd0364f5`，其余 13 行不变。
- 安装包重编译 12.1 s（日志里有 `Compressing: ...\LICENSE`），**15,803,852 B**
  （上一版 15,746,630）。
- `tests/_falsify_v1182.py` **7 变异 / 22 项全中**（改码一个字母 / 删 meta / meta 改一字符 /
  去 `Comments` / ID 写死 / 去掉 import / 签名散落到前端 js），每个都退出码翻转 +
  打中预期断言 + 逐字节还原。

#### 6. 版本号与规模

`APP_VERSION` = `API_VERSION` = V11.83（本版与 V11.83 一起同步，见下）。
规模 **100,620 → 101,155（+535）** = `web_service` **+52**（`watermark.py` **41 新增** +
`launcher.py` / `web_api.py` 接线）+ `tests` **+478**（`check_watermark.py` **260 新增** /
`_falsify_v1182.py` **218 新增**）+ html **+5**（meta 一行 + 说明）。

---

### 🔐 V11.83 - 词库页级加密（SQLCipher）：先量后决定，密钥不进仓库

代码全在仓库里，**词库是唯一不公开的资产**。这一版把交付层的词库做成密文 ——
但结论是**量出来的**，不是照着「加个密更安全」写出来的。

#### 1. 四个必须用数字回答的问题

`tests/measure_sqlcipher.py` **489 行**（只读 + 生成副本，一条命令复现；本机 Win10 19045 / SSD）：

| 问题 | 数字 |
|---|---|
| 连接一次要多久 | 口令模式 **+240 ms/次**（PBKDF2 25.6 万次迭代）；**raw key +0.2～0.6 ms**；明文 0.4 ms |
| 全量加密要多久 | 4.53 GB → **144.8 s（21.7–29.9 MB/s）** —— 构建期一次，装机期零成本 |
| 查询变慢多少 | 索引查询 **0.6–1.1×**（无损失）；全表 `COUNT(*)` **2.3–3×** |
| 加密后读得对不对 | 四张表行数全等（238 万 / 494 万 / 515 万 / 106 万），5 个词逐字节一致 |

**决定性的一条**：本工程是「每请求一个连接」（`get_db()`），口令模式等于给每个接口加
240 ms —— 所以产品里**只能用 raw key**（`PRAGMA key = "x'<64 hex>'"`，跳过密钥派生）。

#### 2. 一个入口，按文件头判

新增 `web_service/opendb.py` **222 行**：看头 16 字节 —— `b'SQLite format 3\x00'` 是明文，
否则走 sqlcipher3 + `PRAGMA key`。**判据不读配置、不依赖扩展名**：配置开关一旦与文件不符，
就会出现「同一个库在两台机器上行为不同」这种最难查的故障。

- 19 处连接、15 处 `except`、6 处 `row_factory` 全部收进这一个入口（12 个模块）。
- 异常**并成元组**导出（`opendb.Error`）：`sqlcipher3.dbapi2.Error` **不是** `sqlite3.Error`
  的子类（实测 `issubclass` 为 False），只捕一家的后果是「表不存在」这种正常降级
  被当成崩溃上报到 500 钩子。
- 只读走 `mode=ro` URI（SQLite 在**打开阶段**就拒写），不用 `PRAGMA query_only`
  （一条 `=0` 就关了）；路径用 `Path.as_uri()` 编码，含空格 / 中文也能开。

#### 3. 两个只在密文下才炸的坑

1. **`sqlite3.Row` 只认 `sqlite3.Cursor`** —— 密文连接在 `fetchall()` 抛
   `TypeError: Row() argument 1 must be sqlite3.Cursor`，而连接和查询本身都正常。
   `db_guard.validate` 是第一个撞上的（**启动即崩**）。行工厂改成按连接类型选。
2. **SQLCipher 的密钥校验是懒的**：装完 key 不读页，错密钥不会当场报，要拖到第一条业务查询
   —— 栈里看不出是密钥问题。所以 `_apply_key` 装完立刻 `SELECT count(*) FROM sqlite_master`
   读一页。

#### 4. 密钥：只在这台机器上

`web_service/dbkey.py` **179 行**，三级查找：环境变量 `ETYMOLOGY_DB_KEY` →
`resource_root()/dbkey.hex`（打包版是 `_internal\`）→ `user_dir()/dbkey.hex`。
**顺序不能反**：用户目录可写，若它优先，能写用户目录的人就能把程序指到他自己的库上。

- `.gitignore` 新增 `dbkey.hex` / `build/private/` / `build/windows/_data_enc/` ——
  **这是整个仓库最重要的一行**（守卫 `check_dbkey.py` §1 钉住）。
- `key_expr()` 只接受 64 位十六进制（raw key）。不接受口令：那会让连接开销变成 240 ms，
  而这种毛病上线后**查不出来**。
- 只报来源不报值：`/api/sysinfo` 的 `db.key` 是 `{present, source}`，`--selftest` 打
  `db_kind` / `db_key` / `db_driver` 三行 —— 售后三连问（装的是加密版吗 / 密钥在哪 /
  找到了吗）看这三行就答完了。

#### 5. 构建期：`build/windows/encrypt_data.py`（175 行）

官方路径 `ATTACH '<明文>' AS plain KEY ''` + `sqlcipher_export('main','plain')`
（SQLCipher 4 拒绝空口令，`PRAGMA key=''` 直接报错 —— 只有 ATTACH 支持明文模式）。
九个只读库，**不含** `vocab_user.db` / `translation_tm.db`（用户自己的数据，加密它们只会让
「看一眼自己的单词本」变难）。产物原子替换，导完自检「是密文且读得回来」。

实测：`collocations` 138.7 MB → 125.6 MB / 4.0 s（34.4 MB/s）；`oewn` 39.8 → 36.4 MB。
密文比明文小是因为 export 是整表重写，等于顺手 VACUUM（主库 4.53 GB 的比值 1.0027，
说明它本来就不碎片）。

#### 6. 验证

- `tests/check_dbkey.py` **39 PASS / 0 FAIL**（§1 密钥不进仓库 / §2 判据 / §3 打开行为 14 条 /
  §4 收口 / §5 sysinfo 不泄密）。§1.1 的口径是 `git ls-files -co --exclude-standard` ——
  **只扫会进版本库的文件**：按目录扫会把本机那把**正确**的密钥判成泄露，等于逼人不要在本机留密钥。
- `tests/_falsify_v1183.py` **10 变异 / 10 命中**（判据恒判明文 / 密钥长度不校验 / Row 写死
  sqlite3 / 去掉读页探针 / 不报 `KeyMissing` / 裸连接 / `from opendb import Error` /
  `.gitignore` 不挡 / 仓库里出现 64 位 hex / sysinfo 少 `db` 段），每个都退出码翻转 +
  逐条打中预期断言 + 逐字节还原。
- **端到端**：同一个 `web_api.py`，`--db data/unified_db/vocabulary.db` 与
  `--db _out/sqlcipher/vocabulary.db.enc`（4.5 GB 密文）+ `ETYMOLOGY_DB_KEY` 各起一个服务，
  7 个词的 `/api/word/<w>` **去掉 `query_time` 后 md5 全等**，`/api/search` 输出一致。
- 无密钥启动：退出码 **2**，提示「找不到密钥 … 把 `dbkey.hex` 放到程序目录或用户目录」，
  并**分开写**「① 加密词库 ② 文件损坏」两条修法（头 16 字节不是魔数时这两种可能无法区分，
  所以不许猜一个）。

#### 7. 顺手挖出来、但**本版没动**的一条

`SELECT DISTINCT word ... WHERE word LIKE 'ru%'` 明文就要 254–529 ms（`SCAN words`），
加密后 1.4–2.1×。换成**区间扫描**（`word >= 'ru' AND word < 'rv'`）后 SQLite 改走
`SEARCH ... (word>? AND word<?)`：**明文 0.08 ms / 密文 0.09 ms**。
那 2× 是 SQL 写法的锅，不是加密的锅 —— 但改它会动业务 SQL，**留作下一项的输入**。

#### 8. 版本号与规模

`APP_VERSION` = `API_VERSION` = **V11.83** —— **第四十六次同步**（第四十五次是 V11.81；
V11.82 与 V11.83 后端都真改了：新增 `watermark.py` / `dbkey.py` / `opendb.py` 三个模块，
**没有新路由**，但 `/api/sysinfo` 多出 `build.watermark` 与 `db` 两块）。

规模 **101,155 → 102,773（+1,618）** = `web_service` **+434**（`dbkey.py` **179** /
`opendb.py` **222** / 12 个模块接线 **+33**）+ `tests` **+1,183**
（`check_dbkey.py` **451 新增** / `measure_sqlcipher.py` **489 新增** /
`_falsify_v1183.py` **232 新增** / `measure_code_size.py` 模块计数口径 **+11**）
\+ 前端 js **+1**（`app.js` 版本注释）。两版合计 **100,620 → 102,773（+2,153）**。
⚠️ 顺手修了 `measure_code_size.py` 的一处口径错：它原来按「文件数 − 1」算模块数，
把 `api.js` / `constants.js` / `utils.js` 三个库文件也算成模块（会打印「26 个模块 + app.js」）；
现在按内容数 `window.createXxxModule =`，实测 **23 个模块 + app.js + 3 个库文件 = 27**，
与 README 的表述一致。

---

### 📐 V11.109 - 分层布局按面板长宽比换列（修 V11.100 的「竖条」）

**现象**（用户截图）：biology 的主图谱是一根**细长竖条** —— 95 个节点挤在几列里，
两侧大片空白，标签缩到看不清。

**量过的数**（真实 biology，220 个关系词；节点 32px 高 + 14px 行距）

| 版本 | 内容尺寸 | 长宽比 |
|---|---|---|
| V11.100（每层一列） | 288 × **10,120** px | **0.03**（竖条） |
| 中间尝试（只按列高上限切） | 5,510 × 492 px | 11.2（横条） |
| **本版（按面板长宽比反解行数）** | 2,128 × 1,964 px | **1.08** |

**根因**：V11.100 的分层布局「每个 depth 一列」，158 个 depth-1 节点堆成 7,254px；
只按「单列高度上限」切又会走到另一个极端（20 列 × 140px = 5,510px 宽）。

**改法**（纯几何）：**全局反解「每列行数」** —— 枚举 rows，算 `宽 = Σ(层内列数 × 列宽)`、
`高 = rows × 行距`，取 `|log(长宽比 / 目标)|` 最小的那个；目标长宽比取**实际容器**的宽高比
（面板宽扁就多切列、高窄就少切列）。同层再按「语义组 → 标签」排序，让同色聚成块。

**守卫**：无头第 37 节重写（**9 项**：小图不乱切 / 左老右新 / 大图必切列 / 每列 ≤ rows /
**整体长宽比贴近目标** / 同列不重叠 / 确定性 / **默认值真从 `GRAPH_CONFIG` 读** / **目标真的生效**）
+ `_falsify_graph_layers.py` **5 变异 5 命中**（新增变异 E：把目标长宽比退回硬编码 `1.7`）。

> **为什么多了后两项**：`layerTargetAspect` 一开始只在 `constants.js` 里定义、代码里写死 `1.7`，
> 「配置项配了没人读」——这正是本仓库反复踩的「加了开关却是摆设」。判据也不许写成
> 「默认值 == 1.7」（恒真，硬编码一样过），改成**把配置临时改成 3.2 看结果跟不跟着变**，
> 再加一条「3.2 的切法必须与 1.6 不同」防止上一条空转。

**两套号**：`APP_VERSION` = **V11.109**、`API_VERSION` 仍停在 **V11.97**（**第二十二次分开** —— 纯前端）。

---

### 📖 V11.134 - 代码审核修复：数据重建两个污染源 + 运行时/SDD/前端一批缺陷

> 本版按 `CODE-REVIEW-2026-11-26.md` 修 P0/P1/P2；`APP_VERSION` = `API_VERSION` = **V11.134**
> （第九十七次同步 —— 这一版 `web_service/` 真的改了，后端号必须跟着走）。

**数据重建（两个会污染主库的系统性 bug）**

- **OEWN 词级指针只解码了 target 半段**（`convert_oewn_to_wordnet_jsonl.py`）：
  实测 `{abaxial, dorsal}` 的 `!` 指针 `src_tgt=0101`，旧实现给 `dorsal` 也挂上
  `adaxial`（dorsal 的真反义是 ventral）。现在同时解码 `src_tgt` 的 source 半段，
  只挂到 `words[src_idx-1]`；复算 103,373 条词级指针、68,418 条落在多 lemma 源
  synset 上，最多 177,485 条错误归因被消除。重建后实测 `dorsal → ventral`、
  `abaxial → adaxial`，假边消失。
- **kaikki 链接标题正则要求 `#Lang:`**（`build_etymology_db_from_kaikki.py`）：
  真实标题是 `dictio#Latin`（无冒号），旧正则实测前 30 万行丢 **63.6%** 的语言。
  改成可选冒号后重建 `etymology_db.jsonl`（476,144 词条 / 1,961,085 词源关系），
  抽样 5 万行：`related_language` 空值率 68.4% → **3.0%**，
  `language_chain` 空值率 81.9% → **1.9%**。
- 模板参数里的 `-` / `<id:…>` / `la-new:` 不再当词素（`data_processing/morph_text.py`
  唯一清洗口径），主库 `target='-'` 16,504 行与含 `<id:` 19,373 行不再新增。
- `index_meta.relation_types` 只在真正新增关系时计数（旧版多报 11.2%）；
  `build_unified_db.py` 改「先写 `.tmp` 后 `os.replace`」（重复 `--apply` 不再翻倍）；
  PMI 用调用方 `--window`（不再固定常量）；`backfill_sense_tags.py` 默认源路径去掉
  多出来的 `wiktionary/`。

**后端运行时**

- 图谱接口的 `max_nodes` / `max_depth` / `max_breadth` 全部夹取（坏值返回默认，
  不再 500）；`query_full_network` 内层也判 `max_nodes`（`max_nodes=2` 不再返回 31 个节点）。
- 5 个 handler 的连接改 `try/finally`；`web_api.py` 的 ImportError 降级分支不再调用
  未定义的 `logger`；`/api/stats` 的 `log_file` 改回 `DEFAULT_LOG_DIR`；反馈接口不再
  在 CWD 建 `logs/`。
- `POST /api/ai/config` 的 `persist_key` 按「请求显式传入 / 请求带 key / 原 key 来自
  文件」判断，`--ai-key` 不再被一次 mode-only 保存写进 `ai.json`。
- `vocab_sync` / `ask` / `analyze_morphology` / `etymology/story` / `translate` /
  `app/open-folder` / `app/consent` 的坏 JSON / 非对象 body / 非字符串字段统一 400；
  `ask` 把 DB 错误收进 `query_errors` 并记日志；`--family-db off` 报 `db-off`（不再
  被说成「尚未构建」）。
- `request_stats` 加锁（`conserved` 不再因并发丢增量永久为 False）；AI provider 的
  Session 在 `finally` 关闭；`/api/translate` 新增 `invalid` 账本桶，坏输入也记账。

**SDD 管线**

- 磁盘扫描出的额外产物按路径推 kind（验收测试不再一律 `code`）；`by_path.get("", "")`
  改为按相对路径取；`CommandAgent` 的 `kind` 由 plan 推导，`allow_exec=false` 对
  `agent.kind=command` 同样生效；契约 diff 补 `pattern` / `multipleOf` /
  `additionalProperties`，`enum` 从无到有判 breaking；生成器与 ACC-002 共用一个
  用例名清洗函数。新增 7 条回归用例（SDD 49 → 56）。

**前端**

- 翻译模块加换词票据：旧词的晚到响应不许写进新词的释义/例句/词源缓存。
- 超过 `EX_TRANSLATE_LIMIT` 的例句不再永远显示「翻译中…」；关系筛选命中 0 条时
  保留整个区块与「清空筛选」。

**验证**：`check_data_scripts.py` 14 项、SDD 56 用例、无头前端回归、架构/路由/
schema/状态/版本/密钥/路径守卫全部通过；`check_translate_ledger.py` 49 项通过。
主库重建后行数以重建日志为准（本版不把 4.5 GB 库提交进 git）。


---

### 📖 V11.133 - 守卫的结论出口只剩一个环没人看着 + 一条 known debt 还掉（生产代码只动一处）

> 生产代码只动 `web_service/collocation.py` 一处（`_RE_CACHE` → `functools.lru_cache`，
> 解冻记录写在 `docs/HANDOFF.md` 顶部）；其余全在 `tests/` 与文档。
> `APP_VERSION` = **V11.133**、`API_VERSION` 仍停在 **V11.126**（**第四十次分开**）。

v11.132 收尾时记下两条没做的：① 68 个守卫里有 2 个（`check_us_syllables` /
`check_version_sync`）没有 `__main__` 块，走的是**模块级** `sys.exit(...)`，而 S5 只审
「有 `__main__` 块」的那 66 个 —— 这条路一个判据都没有；② `check_concurrency` 把
`collocation._RE_CACHE` 登记成「无上限（known debt）」—— 登记了，但没还。

---

## ① 每个守卫都必须有「结论出口」（S6 / S7）

S5 只管一种形状：`if __name__ == '__main__': sys.exit(main())`。可守卫也可以写成脚本，
最后一句 `sys.exit(...)`。**这条路以前没有任何判据**：写成 `print('done')` 跑到文件末尾，
进程 rc=0；`sys.exit(0)` 更糟，判据红成一片也是 rc=0。两种都是「LIE 的源头」——
`run_all_guards` 只看得到退出码，而源头已经把话咽回去了。

- **S6**：每个 `tests/check_*.py` 必须落进两种形状之一 —— `__main__` 块把 `main()` 交给
  `sys.exit()`（S5），或顶层 `sys.exit(...)` / `raise SystemExit(...)`。两者都没有就判红。
- **S7**：顶层出口的**实参不许是常量**。`sys.exit(0)` 永远绿、`sys.exit(2)` 永远红，都跟
  判据无关；`sys.exit(int('0'))` 同理（**被调用的函数名不算状态**，`sys.exit(len(FAIL))` 才算）。
  `if FAIL: sys.exit(1)` 这种早退也判红 —— 成功路径于是直接跑到文件末尾，退出码恒为那个常量。

判据抽成纯函数 `classify()`（`HANDED` / `MODEXIT` / `BARE` / `CONST` / `UNTRACKED`），
只为一件事：`UNTRACKED`（两种出口都没有）在仓库里**一个实例都没有**，留在 `main()` 的循环里
等于永远不执行 —— 现在由「结论分类自测」喂 5 段合成源码跑到。

**假绿**：`_falsify_skip_contract.py` 4 前向 → **6 前向 + 1 反向全 HIT**
（E 把 `check_version_sync` 的出口改成 `sys.exit(0)` → S7；F 把 `check_us_syllables` 的最终
出口换成 `print` → 只剩那处早退常量，S7）。`UNTRACKED` 没有真文件变异体 —— 仓库里 68 个
守卫全都有出口，硬造一个得往 `tests/` 写临时文件；靶子的文档里写明了这一点。

## ② `_RE_CACHE` 不再只涨不落

`collocation._RE_CACHE` 是模块级 `{}`，键是中心词与每条搭配词 —— 查过的词越多涨得越高，
长跑的进程只涨不落。V11.132 把它登记成 known debt 是**诚实的**，但登记不等于修。

改成 `@functools.lru_cache(maxsize=1024)`（常量 `RE_CACHE_MAX`）：同一个 `phrase` 仍然只编译
一次、并发下仍是同一个正则对象，满了淘汰最早用的那条 —— 代价是偶尔重编译一次（微秒级），
换来内存不随访问过的词表线性增长。**接口一个字段没动**，所以 `API_VERSION` 不动。

连带两处测试侧（这次的时间其实花在这里）：

- `check_concurrency` §1 的登记表里**不能留着它** —— 那个模块级容器已经不存在了，留着就是
  「登记表过期」。可删掉之后冒出一个新洞：`@cache` 也能写出同样的无界缓存，而它在装饰器的
  闭包里、**§1 的普查永远看不见**。于是新增 **§1b**：`functools.cache` /
  `lru_cache(maxsize=None)` / `lru_cache(None)` 各判一处红，裸 `@lru_cache`（默认 128）与
  `lru_cache(maxsize=N)` 放过。
- §3 的后置断言从「缓存条目齐全」改成直接量 `cache_info()`：`maxsize == 1024`、
  `currsize == 8`、`hits >= 1`（实测 8 线程 × 60 轮命中 **3,832** 次）。

**假绿**：`_falsify_concurrency.py` 4 前向 → **5 前向 + 1 反向全 HIT**
（E 把 `maxsize=RE_CACHE_MAX` 改成 `None` → §1b + §3 各报一条；B 的锚点随登记表换成
`glossary::TERMS`）。夹具冒烟 **33 条 / 69 项非空覆盖与基线逐项一致** —— 证明换缓存没有
改动任何一条 `/collocations` 的输出。

**两套号**：`APP_VERSION` = **V11.133**、`API_VERSION` 仍停在 **V11.126**（**第四十次分开**
—— 只换了缓存实现，接口一个字段没动）。

---

### 📖 V11.132 - 缺库不再崩：22 个守卫学会说「本机跑不了」+ 后端并发登记表（只动 tests）

> 只动 `tests/` 与文档。`web_service/`、`frontend/vue_latest/` 的 js / css / index.html 一行未改，
> `API_VERSION` 仍停在 **V11.126**（**第三十九次分开**）。

V11.130 装了统一入口（七类结论），V11.131 修了「判据会撒谎」。这一版补的是**结论本身**
的两个洞：① 二十来个守卫缺主库时是**崩**的，单跑那一条只看得到一句 sqlite 报错；
② 后端那几个模块级缓存**没人看着**它们的并发策略。

---

## ① 22 个守卫：缺库从「崩」改成「声明跑不了」

`run_all_guards` 把它们标成 NODATA 只是**贴标签** —— 救得了看汇总的人，救不了直接跑那一条的人：
日志里只有 `sqlite3.OperationalError: unable to open database file`，而且**崩在 `opendb.connect` 里**
（或 `brown_corpus.corpus_files` 里），报错位置和守卫自己的断言毫无关系。

新增 `tests/_needs.py`（88 行，**唯一实现**）：`main_db()` / `data_file()` / `data_files()` / `module()`。
判据全是**客观事实** —— 问文件在不在、模块能不能 import，不猜报错措辞
（`缺少 [...]` / `FileNotFoundError: …\data\…` / `找不到 <路径>` 至少三种写法）。
也不拿「`data/` 目录在不在」当判据：本机 `data/` 目录**是存在的**（只剩 `sources/`），
而 4.53 GB 的 `data/unified_db/vocabulary.db` 早就没了 —— 用目录判永远不触发。

两种改法，按「已经跑出来的结论值不值得保」分：

| 改法 | 守卫 | 理由 |
|---|---|---|
| 早退 `rc=2` | **18 个** | 崩在第一个 DB 触碰点，一条结论都没打出来（`PASS=0`），没什么可保 |
| 跑完再 `rc=2` | **4 个** | `paths` 36 项 / `data_pack` 56 项 / `startup_guards` 32 项 / `ai_modes` 78 项 **保留** |

`check_ai_modes` 还多一步：`start_backend` 原来抛 `RuntimeError`，和「断言红了」是同一个类型。
新增 `BackendWontStart(RuntimeError)`；章节崩的时候先问一句**事实** —— 主库在不在？
在 → 真回归（打 traceback + 记红）；不在 → 记 SKIP。用字符串判断分不开这两件事，
这正是 V11.131 第 ① 条的同一个病。

`check_data_pack` 里本来就有一个 `skip()`，但它**只打印、不影响退出码** ——
于是「跳过了」说出来，汇总表上还是一条 PASS。现在它真的记账，`§6 还没构建出 exe` 也跟着如实报了。

## ② 顺带查出的：入口不交退出码，`return 2` 出不去

给 `check_degree_scale` 加完 `return 2` 之后它**仍然是 rc=0** —— 因为入口写的是裸 `main()`，
返回值被丢掉。全仓扫一遍，同类三处：`check_degree_scale` / `check_etymology_split` /
`check_question_type`。

这个洞**比缺库严重**：同一个入口会让 `return 1` 也变成 rc=0，而 S1（有声明必须有 rc=2 出口）
检查得再严也白搭 —— **声明、出口、入口少一环就全废**。

`check_skip_contract` 加 **S5**：`if __name__ == '__main__':` 块必须把 `main()` 交给
`sys.exit()` / `raise SystemExit()`。判据是纯函数 `judge_entry()` + 5 条合成自测
（`sys.exit` / `raise SystemExit` / 三元里也是 `sys.exit` / 裸 `main()` / 没有 `__main__` 块），
再加一条**条数钉**（≥ 65 个守卫交出退出码）防「`judge_entry` 永远返回 NA」的假绿。

## ③ 后端并发：不是「全加锁」，是「每一处都得表态」

V11.121 记的是「`vocab_sync._TOKENS` / `collocation._RE_CACHE` 都无锁」。查下去发现
**无锁本身不一定是 bug**：

| 全局 | 实际用法 | 为什么今天不炸 |
|---|---|---|
| `vocab_sync._TOKENS` | 只做单键 `get` / `pop` / `[]=`，**没有一处遍历** | CPython 在 GIL 下单键操作是原子的 |
| `collocation._RE_CACHE` | `get` + 单键写入，值写入后不再改写 | 同上；重复编译只是浪费一次 CPU |
| `glossary.TERMS` | import 期 `dict(LABELS)` + `update(...)`，之后只读 | 只读 |
| `ai/providers.py::_PROBE_CACHE` | 读写都套在 `_PROBE_LOCK` 里 | **真加了锁** |

真正的问题是没有**人**看着：前面几个的「安全性」全靠当前这几行恰好只做原子操作。
哪天有人在 `_TOKENS` 上加一句 `for t, rec in _TOKENS.items()` 做过期清理（一个非常自然的改动），
立刻就是 `RuntimeError: dictionary changed size during iteration` —— 而且**偶发**：
本地跑一千次撞不上，线上在并发请求里炸。

新增 `tests/check_concurrency.py`（410 行）：

- **§1 普查**（**递归** `web_service/**/*.py`，含 `routes/` 与 `ai/`）：模块级 dict / list / set
  必须全部在 `POLICY` 里登记 —— 新增一个全局缓存 = **必须表态**。
- **§2 按策略复核用法形态**，三套判据：
  - `atomic-keys`：只许单键 `get` / `pop` / `[]=` / `in`；整容器操作（遍历、`.items()`、
    `.clear()`、`.update()`、解包、函数内整容器替换、整容器 `==`）一律判红；
  - `read-only-after-init`：函数体里不许出现任何写；
  - `locked`：函数里**每一次**访问都必须在 `with <锁>:` 里面，且模块里确实有那个锁对象。
- **§3 压测**：8 线程 × 60 轮并发打 `_phrase_re` 与 `_TOKENS`，断言无异常、缓存条目齐全、
  同一短语只留一个正则对象。
- **§4 自测**：9 条合成源码喂**真的那个** `judge()`。

**递归这一步立刻抓到两个**：`routes/translate.py::_TM_DOWN_WARNED`（不递归就漏）与
`ai/providers.py::_PROBE_CACHE`。最终登记 **5 个**。

⚠️ 它不检查锁用得对不对（死锁、粒度），只检查**有没有** —— 一张看得见的登记表，
不是并发正确性的证明。假绿检验 **4 前向 + 1 反向**：加遍历式清理 / 改登记键 /
改策略标签 / 去掉 `with _lock()` 各一条。

## ④ 记录但没改的

1. `collocation._RE_CACHE` **无上限**：查询短语种类无限多时会一路涨。加 LRU 或上限要动生产代码，
   而 V11.121 之后本仓库只动 `tests/` —— 已写进 `POLICY` 的说明里当 known debt。
2. `check_us_syllables` / `check_version_sync` 没有 `__main__` 块，靠模块级 `sys.exit(...)` 收尾。
   退出码是诚实的，但结构与另外 65 个不一致（S5 对它们判 `NA`）。

## 本机实测（82 个守卫）

| PASS | SKIP | NODATA | FAIL | CRASH | LIE |
|---|---|---|---|---|---|
| **52** | **30** | **0** | **0** | **0** | **0** |

上一版是 51 / 8 / 22 / 0 / 0 / 0。**NODATA 22 → 0、SKIP 8 → 30 不是数字游戏**：
那 22 条原来只能靠 `run_all_guards` **推断**「大概是缺数据」，现在它们自己 `rc=2` 并说出理由。
这一版新增 1 个守卫（`check_concurrency`），故总数 81 → 82。

**规模**：133,052 → **134,001**（+949，全在 `tests/`：`check_concurrency.py` 410 行 +
`_falsify_concurrency.py` 102 行 + `_needs.py` 88 行三个新文件，其余是 22 个守卫的前置判据、
`check_skip_contract` 的 S5、`check_data_pack` / `check_paths` / `check_startup_guards` /
`check_ai_modes` 的 SKIP 改造）。

---

### 📖 V11.131 - 自证系统的结论口径：三条判据会撒谎 + 一条守卫没在验证（只动 tests）

> 只动 `tests/` 与文档。`web_service/`、`frontend/vue_latest/` 的 js / css / index.html 一行未改，
> `API_VERSION` 仍停在 **V11.126**（**第三十八次分开**）。

V11.130 给自证系统装了统一入口。这一版接着审**它自己的结论对不对** —— 四条问题里三条是
「判据会撒谎」，第四条是「守卫压根没在验证那件事」。

---

## ① 我把 `check_translate_ledger` 判成了 CRASH —— 因为判据是「输出里有 traceback」

它 §5 故意让视图抛 `RuntimeError('guard-boom')`，**就是要测「渲染炸了接口怎么降级」**。
Flask 的 logger 把整条 traceback 打到 stderr，而守卫继续跑完了 §6/§7/§8、打出了 46 项结论。
`rc=1` 是因为 **10 条断言真红了**，不是崩了。

「输出里有 traceback」和「守卫崩了」是两件事。真崩溃的判据只有一条：
**traceback 在输出末尾** —— 它后面再没有输出了，异常行就是最后一句话。
`traceback_at_tail()` 就是按这个写的（顺带：一行 `x = 1` 也不该被当成失败项）。

## ② 6 个守卫的失败项是 `x` 打头，`FAIL_MARK` 只认 `✗`

`check_translate_ledger` / `check_warmup` / `check_morph_rules` / `check_rebuild_contract` /
`check_tm_runaway` / `check_translation_memory` 打的是 `'   x ' + msg`。
只认 `✗` 的后果不是「少报几个失败」，而是**这 6 个守卫的 `LIE`（rc=0 却打了失败项）
永远抓不到** —— 假绿检测对它们整个失效。

## ③ `rc=2` 能掩护真红

原来的顺序是 rc=2 直接判 SKIP、根本不看输出。于是「声明本机跑不了」可以**盖住已经打出来的
失败项**：一条守卫打了几条 `✗` 之后 `return 2`，汇总表上是一个干净的 SKIP。
现在 rc=2 也要先查失败项 —— 那条失败比"跑不了"更该被看见。

## ④ `check_translate_ledger` 的 §7 整节没跑

§7 是「每个 `return` 出口前都必须有 `hit()`」，47 行 AST 判据，账本能不能成立全靠它。
它读 `WEB_API = web_service/web_api.py`，而 P3b 把 `/api/translate` 的视图搬进了
`routes/translate.py` → §7.1 报「找不到 translate()」，后面 4 条一条都没跑。
那条消息看着像"少一条断言的小毛病"，实际是**整节静默失效**。
改成按**路由装饰器**在整个后端（`web_api.py` + `routes/*.py`）里找，文件搬去哪儿都跟着走，
并把找到的位置打出来（`web_service/routes/translate.py:139 api_translate()`）。

钉文件名的账在 P1~P4 已经赔过一次，这是第二次。**判据要按语义找宿主，不能按文件名。**

## ⑤ 9 条红是「本机没数据」，不是「账本算错」

`data/ecdict.db` 不在，`hood` 就退化到 MT，于是 §2.2 / §2.7 / §2.9 / §3.5 / §3.6 / §6.1~§6.5
必然红。把这些**报成回归**最贵的不是噪音，是**真回归会混在里面没人看**。
新增 `ok_if(ready, cond, msg)`：前置条件不满足时记 SKIP、整条守卫 `rc=2`
（与 `check_warmup` 缺 requests、`check_ecdict` 缺库同一口径）。
`check_db_switch` 的 §7「默认状态下共现网络应可用」同一处理 —— 99 项里 98 项照跑。

## ⑥ 新增 `check_skip_contract.py`：声明跑不了就必须 rc=2

`[SKIP]` 一旦配上 `return 0`，它就从「没验证」变成「**报告通过**」，而且比 `LIE` 更难抓 ——
LIE 看的是失败项，SKIP 按定义不是失败项。V11.128 那 7 个 JS 守卫死了整整一版没人知道，
就是同一个模式：**「没跑」和「跑绿了」在报告里长得一样**。

判据用 AST，不用文本（否则它自己的文档字符串会把自己判红）：

| 判据 | 内容 |
|---|---|
| S1 | 有 SKIP 声明（`print` 实参含 `[SKIP]`，或 `SKIP.append(...)`）→ 必须存在 rc=2 出口 |
| S2 | rc=2 必须伴随一句话（同一 body 里 `print` 过）—— 反例是 V11.130 之前的 `check_ecdict`：rc=1 却一个字不说 |
| S3 | 以 `SKIP` 为条件的 `if` 里不许 `return 0` / 裸 `return` |
| S4 | 四段合成源码喂**真的那个** `judge()`，判错就红 |

⚠️ `SKIP += 1` **不算声明**：`check_dbkey` / `check_prefix_search` / `check_watermark` 用它记
「这一对跳过了」，不表示整条守卫没跑。把计数当声明，会把三条正常守卫判红。
假绿靶子 `_falsify_skip_contract.py`：**3 前向 + 1 反向全 HIT**，其中
「去掉 `check_warmup` 的 `[SKIP]` 前缀」证明那个「至少 4 个」的钉**真的在数**，
不是注释里的一句期望。

## 本机实测（81 个守卫）

| PASS | SKIP | NODATA | FAIL | CRASH | LIE |
|---|---|---|---|---|---|
| 51 | **8** | 22 | **0** | **0** | 0 |

上一版唯一那条 FAIL（`check_db_switch`，输出里连一个路径都没有、靠字面判不出来）现在以
rc=2 明确说「这一项我判不了」；唯一那条 CRASH 就是 ① 里的误判。
**SKIP 从 6 涨到 8，不是退步** —— 那是两条原本被记成「红了/崩了」的守卫改成了如实说话。

**规模**：132,545 → **133,052**（+507，全在 `tests/`：`check_skip_contract.py` 246 行 +
`_falsify_skip_contract.py` 90 行两个新文件，加上 `run_all_guards.py` 的判据改写、
`check_translate_ledger` / `check_db_switch` 的 `ok_if` / `check_if` 与 §7 定位、
`check_warmup` 的 `[SKIP]` 前缀）。

---

### 📖 V11.130 - 自证系统本身不可信：7 个 JS 守卫从 V11.128 起就是死的（只动 tests）

**前端一行没改**（`app.js` 只动了那一行版本号）、**后端一行没改** ——
`API_VERSION` 仍停在 V11.126（**第三十七次分开**）。

这一版没有新功能。它修的是「**我们用来证明自己没写错的那套东西**」。
起因是按要求把后端自证系统整体盘一遍，结果第一层就查出：昨天（V11.128）的改动
把 7 个 JS 守卫打死了，而没有任何东西发现。

## ① 头号问题：7 个 JS 守卫崩在加载期，整整一版无人察觉

V11.128 在 `utils.js` 里加了跨天信号：

```js
var todayRef = Vue.ref(getTodayStr());   // 模块顶层
```

`utils.js` 外层是**立即执行的 IIFE**，这行在**加载时**就跑。7 个 JS 守卫用 `vm`
沙盒加载它，沙盒里只有 `{ window: {}, console }`：

| 守卫 | 现状（V11.129） |
|---|---|
| `check_graph_center` / `_legend` / `_tip` / `_variants` | `ReferenceError: Vue is not defined` |
| `check_radial_categories` / `_demo` / `_graph` | 同上 |

全部在**第一个断言之前**退出，`0 PASS`。对照实验：换回 `3682c56:utils.js`
（V11.127）→ `check_graph_legend` 立刻 **PASS 36 项 / 0 失败**。

**根因不是"忘了加个键"，是桩有两份**：`verify_frontend_headless.js` 自带一份
（所以它一直绿），另外 4 个守卫各自手写了一份**只有 `computed` 的局部桩**
（`check_ai_gate` / `check_consent_gate` / `check_help_gate` /
`check_etymology_tree_module`），剩下 7 个**一份都没有**。五份桩谁也不校验谁。

四条同时成立，才让"坏掉的东西看起来完全正常"：

1. headless 自带桩，它一直绿 —— 全仓最有存在感的那条回归没意见；
2. 巡检只跑 `check_*.py`，**从没跑过 `check_*.js`**；
3. 崩掉的守卫输出是 `0 PASS`，看起来像"判据写得少"，不像"没跑起来"；
4. 挂在它们上面的 5 个靶子报 0/5、0/4 MISS，看起来像判据失效 —— 而靶子的判据
   是「`rc != 0` **且** 输出含 FAIL」，**崩溃也算 `rc != 0`**，两类失败被混成一类。

修完的实测：**207 项断言重新开始运行**（6 / 36 / 15 / 18 / 27 / 29 / 76）。

## ② 靶子会弄脏工作区：一处真回归 + 六处换行被冲平

假绿靶子的做法是「改坏生产文件 → 跑守卫 → 改回来」。**改回来那句排在异常之后、
没有 `try/finally`**，于是跑守卫那一步一抛异常，还原就永远不执行：

- `_falsify_graph_full` 的 `PY` 写死指向不存在的 `venv_rag`，`run()` 抛
  `FileNotFoundError` —— `constants.js` 的 `fullNetworkMaxDepth` 被永久留在 `3`
  （V11.98 特意从 3 改成 2 的），而注释还写着「3 → 2」。**谁跑谁中**，
  而现象只是"靶子没通过"。
- 另 6 个靶子 `read` 走通用换行（`
` → `
`）、`write` 显式 `newline='\n'`：
  即使"还原成功"，整个文件的 CRLF 也已经被冲成 LF，`git diff` 像重写了一遍。

受控实验（66 个 `rc != 0` 的靶子逐个跑、每个跑完无条件 `git checkout`）：
**7 个留下改动，其中 1 个是真实内容回归**，6 个只丢换行。
实验中途用 SIGTERM 打断一个靶子，`ai_helper.py` 的 citation caps 就被留在字面量
`5/20` 上 —— **`finally` 挡不住 SIGTERM**，这条也一并处理了。

## ③ 修法：把"还原"变成一处实现

**新增 `tests/_vue_stub.js`（唯一一份 Vue 桩）+ `tests/_js_sandbox.js`（唯一沙盒构造器）**

13 个 JS 守卫全部改成 `const sandbox = require('./_js_sandbox')({ ... })`
（5 份手写桩 → 1 份）；`verify_frontend_headless.js` 也改成 require 同一份
（它原来那份搬走，只留 `onMounted` / `createApp` 两个钩子）。
`createApp` 的 `directive` 仍在 —— V11.128 加 `v-press` 时踩过：桩里没这个方法，
整轮回归是**白屏**而不是"某节失败"。

**新增 `tests/_falsify_io.py`（唯一一份"变异 + 还原"）**

- 变异前把文件**原始字节**存下来，`finally` 里原样写回 —— 不猜换行、不重写文本；
- `AnchorMissing` 单独一类：**锚点过时 ≠ 守卫没红**，静默 skip 会让"靶子早就失效"
  看起来像"全绿"；
- `atexit` + `SIGTERM/SIGBREAK/SIGHUP` 兜底（`finally` 管不到硬信号）；
- `verify_restored()`：靶子跑完自己校验"工作区还干净吗"，不干净就 `rc=2`；
- `PY`：`venv_rag` 存在就用它，否则退回 `sys.executable`（38 个靶子里有 4 个
  仍写死路径，现在全部带回退）。

迁移了 10 个标准形状的靶子（family_tree / graph_center / graph_filter / graph_full /
graph_layers / graph_legend / graph_tip / graph_variants / radial / relation_label），
另把 `_falsify_v1174` / `_falsify_v1175` 的快照改成**字节**（它们还原时写的是文本，
同样会冲平 CRLF）、`_falsify_icon` 的读写两端改成 `newline=''`。

**顺手修掉的靶子腐化**：`_falsify_relation_label` 有 3 个锚点指向
`ai_helper.AIHelper._clean_morph_form` 这类写法 —— 那些函数 V11.55 之后搬进了
`web_service/morph_shape.py`（DEBT-004），锚点一直在静默 skip。重定位后
**9/9 HIT**（原来 6/9 + 3 skip，`rc=1`）。这类"靶子慢慢失效"没有任何报错，
只能靠一次全量跑把它翻出来。

## ④ 新增两个守卫（都是"守守卫"）

**`tests/check_js_guard_boot.py`（11 项）**

- §1 每个 `tests/check_*.js` 都要跑完且 `rc=0`，并把 **crash** 与 **fail** 分开报
  （判据：Node 的未捕获异常把错误名打在行首，守卫自己的失败一律带 `  FAIL ` 前缀）；
- §2 每个 `vm.createContext` 的沙盒必须从 `_js_sandbox` 构造 —— 这是 ① 的结构性防复发：
  **沙盒里有什么只有一处**，前端模块多用一个全局时只改一处；
- §3 反向：真的 require 一遍构造器，断言 `Vue` / `Vue.ref` / `window` / `console` 都在
  （防"看起来给了"）。

**`tests/check_falsify_hygiene.py`（16 项）**

- R1 写文件的靶子必须有**可靠的还原保证**，三选一：用 `_falsify_io`、
  自己按字节往返（`'rb'` + `'wb'`）、自己两端 `newline=''`；
- R2 不许 `newline='\n'` 写回；R3 不许写死 `venv_rag` 解释器；
- R4 用了共享模块就必须调 `verify_restored()`（只换写法不校验 = 把"还原了吗"继续交给运气）；
- 判据前**先剥注释**（`tokenize` 定位、原地挖掉）：这条守卫自己的注释里就写着
  `newline='\n'`，不剥会把自己判红 —— 第一版正是这么被 `_falsify_icon` 抓住的，
  而那时它其实已经改好了。SC-05 的老教训（注释能骗过正则）在这里又生效一次。

两条各自的假绿靶子：`_falsify_js_guard_boot.py` **3/3 HIT**
（A 沙盒退回手写 → 加载期崩；B 换回手写但模块不用 Vue → **不崩**、只有 §2 抓得住；
C 反向必须仍绿）、`_falsify_falsify_hygiene.py` **5/5 HIT**（R1~R4 各一条 + 反向）。

## ⑤ 顺手做完的三条（原先记在「没做」里的，本版一并做了）

**1) `_falsify_v1175` 的 5 个锚点重定位 → 7/7 HIT**

V11.87 把词源那批关键词压成一行、`len(flat)` 的钉 92 → 95、`len(et_meta)` 3 → 4，
靶子还在按老排版找。重钉后 A / C / D / E / F 全部命中，反向 G 仍绿。
**顺带修掉一个只在被信号打断时才执行的空壳**：`_emergency_restore` 里写的是
`open(path,'w',encoding='utf-8').write(text)`，而 `snap` 早就是**字节**了 ——
真被打断时第一句就 `TypeError`，「能还原」这个承诺从来没被执行过一次
（正常路径永远走不到它）。改成 `'wb'`，与 `_falsify_io` 同一口径。

**2) `check_ecdict` 缺库改成 `rc=2` + 当场说出理由**

以前是 `check(conn is not None, ...)` 之后立刻 `return 1`：断言已经记进 FAIL，
可失败清单要到函数末尾才打印 —— 于是 `rc=1` 却**一条理由都没有**，看日志的人只能猜
是库缺了还是断言真红了。现在缺库直接 `[SKIP] … 返回 2`（与 `check_warmup` 缺
`requests` 同一口径），把「本机跑不了」和「跑了并且红了」彻底分开。

**3) 新增 `tests/run_all_guards.py`：一次跑完全部守卫**

**95 个靶子 + 80 个守卫**（67 个 `check_*.py` + 13 个 `check_*.js`）原来全靠手点 ——
这次 7 个 JS 守卫死了整整一版没人知道，就是被这条逼出来的。新入口把结论分成六类：

| 结论 | 退出码 | 含义 |
|---|---|---|
| PASS | 0 | 跑了，全绿 |
| SKIP | 2 | **本机跑不了**（缺库 / 缺依赖 / 缺 node） |
| FAIL | 1 | 跑了，有断言红了 |
| CRASH | 其它 | 跑崩了（import 错 / 语法错）= 不是断言失败 |
| **LIE** | **0** | **退出码 0 却打了 `✗` 或 Traceback** |
| TIMEOUT | — | 超时（死循环 / 等输入） |

`LIE` 是它存在的主要理由：退出码是唯一的机器判据，而它**可以是假的**。
分类器**先看输出里有没有失败项、再看退出码** —— 反过来「rc=0 但有 `✗`」会一把被放过。
`--self-test` 拿 16 个合成样本喂**真的那个** `classify`。

自测第一版有个自指的洞：反向断言遍历的是 `BAD_VERDICTS` 本身，于是「把 LIE 从
`BAD_VERDICTS` 里删掉」会**连用例一起删掉**，自测照样全绿。`_falsify_guard_runner.py`
的变异 C（只从 `BAD_VERDICTS` 里摘掉 `'LIE'`）正是这么把它抓出来的 ——
现在用例来自另写的 `MUST_BE_BAD`，并额外断言两个常量同集合。
该靶子 **3 前向 + 1 反向全 HIT**：A 删掉 LIE 判据 / B `rc=2` 不再算 SKIP / C 上面那条。

**4) `tests/test_vocabulary_db.py` 挪进 `archive/query_engine/`**

它 import 的 `vocabulary_db_query` 在 `ff23943`「归档不在主链路上的遗留代码」里
**已经被搬进 `archive/query_engine/`，而用它的这个文件没跟着走** —— 归档只做了一半，
于是它在 `tests/` 里一直 `ModuleNotFoundError`（好几版 HANDOFF 都把它记成"已知的 4 个"之一）。
同去同留：`git mv` 之后归档才自洽，`tests/` 里也不再躺一个永远 import 不了的文件。

## ⑥ 本机全量扫一遍（实测，不假装跑过了）

`python tests/run_all_guards.py` 一次跑完 **80 个守卫**（67 个 `check_*.py` + 13 个 `check_*.js`）：

| 结论 | 数量 | 是谁 |
|---|---|---|
| PASS | **50** | 真跑了、全绿 |
| SKIP | **6** | 守卫**自己**声明跑不了：`ai_context` / `cmudict` / `ecdict` / `oewn` / `polarity` / `wordfreq` |
| NODATA | **22** | 主库（4.53 GB 的 `data/unified_db/vocabulary.db`）不在，逐条核过 |
| FAIL | **1** | **`check_db_switch`**：只打一句「默认状态下共现网络应可用」，输出里**一个路径都没有** —— 靠字面判不出是"没数据"还是"真回归" |
| CRASH | **1** | **`check_translate_ledger`**：见下 |
| LIE | 0 | — |

（扫描时 `check_version_sync` 是红的 —— 那会儿我正改规模数字；改完重跑 **45 / 45 PASS**。）

**唯一一条真问题：`check_translate_ledger` 崩了。** 它把 `def_template.render` 换成
`lambda: throw(RuntimeError('guard-boom'))`，本意是测「渲染炸了、接口怎么降级」，
可那个异常一路逃到顶 —— 整条守卫崩在最后几行，`✗` 一条没打，`rc=1`。
**这不是"红了"，是"没跑完"**，而退出码上看不出来（Python 未捕获异常也是 **1**）。
本版不动它（改法要重写那一段的错误路径断言），但从今往后它会被标成 CRASH 而不是 FAIL。

`NODATA` 的判据分两条路，都不猜：① 输出里有 sqlite 自己的错误串或守卫写的
`主库不存在`；② **主库文件不在**且输出里提到了 `data/` 下的路径。
第二条是为了那些措辞各异的（`缺少 ['cmudict.db', …]` / `FileNotFoundError: …\data\…` /
`找不到 <路径>`）—— 措辞是守卫自己写的、随时会改，而"主库在不在"是客观事实。
⚠️ 反过来说清楚：**NODATA 不是通过**。这 22 条在本机根本没被验证，换台有 `data/`
的机器才算数。

## ⑦ 盘出来但**还是没做**的

1. **`rc=2` 口径只统一了一条**：其余二十来条缺库时仍直接崩。`run_all_guards` 把它们标成
   NODATA 只是**贴标签** —— 能救"看汇总的人"，救不了"直接跑那一个守卫的人"。
   守卫自己该 `return 2`，这一批要逐个改。
2. **`_falsify_graph_filter` 的 7 个 MISS 是假信号**：`check_graph_filter.py` 要 4.2 GB
   主库，本机跑不了 → 输出没有 FAIL → 7 个全报 MISS。**"守卫跑不了"被记成了"判据失效"**，
   这正是 ④ 里 §1 要分开 crash/fail 的同一个问题，只是发生在 Python 侧。
   现在至少先跑 `run_all_guards` 就知道那条是 NODATA，再去看靶子。
3. 后端**没有并发守卫**（`vocab_sync._TOKENS` / `collocation._RE_CACHE` 都无锁）。

**规模**：131,505 → **132,545**（+1,040，全在 `tests/`：①~④ 共 +830 —— `_vue_stub` / `_js_sandbox` /
`_falsify_io` 三个新模块 + 两个新守卫 + 两个新靶子 + 13 个 JS 守卫的沙盒改造；
⑤ 再 +210 = `_falsify_v1175` 重钉 +7 / `check_ecdict` 改 rc=2 +6 /
`run_all_guards.py` 344 + 它的靶子 100 = +450，减去挪进 `archive/` 的 `test_vocabulary_db.py`
247 行（规模口径不计 `archive/`），净 +210）。

---

### 📖 V11.129 - 换词门接到渲染上 + 68 处从来没生效过的字号（只动前端与 tests）

**没动后端一行** —— `API_VERSION` 仍停在 V11.126（**第三十六次分开**）。

## ① 五个 `xxxMatchesWord` 写好了，模板一次都没用

ECDICT / 美式读音 / 词网 / 搭配 / 共现五个面板各有一个 `xxxMatchesWord` computed，
注释写着「防旧词数据串台」，无头测试也逐条验过取值（数据属于 `go`、当前词是 `run`
时必须为 `false`）—— **`index.html` 里一次都没引用**。

于是缺陷一直在：查 `run` 之后、`run` 的响应回来之前，面板里还是 `go` 的释义 / 音标 /
搭配，用户看到的是「run 的过去式是 go」这类**假的屈折关系**。
取值正确的守卫不接到渲染上，等于没写。

V11.128 没接的理由是对的：当时想把它当**存在性门**（`d.word` 为真才显示整块），
那样 `available:false` 的降级响应不带内容，会被一起藏掉 —— 违反铁律 10。
本版的接法是**门只罩内容与空态**：

- `<template v-else-if="xxxMatchesWord">` 包住空态分支 + 内容分支，**不包 error 分支**：
  请求失败是**当前请求**的事实，不能跟旧数据一起被藏；
- 门必须紧跟 `v-if="xxxError"` —— 中间夹任何元素，`v-else-if` 链就断。

五处后端响应（`ecdict._empty` / `oewn` / `us_pron` / `collocation` / `cooccurrence`）
顶层都带 `word` 且回显请求词，所以门不会因为「后端没回 word」而永远关着 ——
那是比串台更糟的假空白。

新增守卫 `tests/check_frontend_word_gate.py`（19 项）：① 门恰好 1 处；② 该面板所有
内容/空态条件的行号都落在门区间**之内**（只包一半是这里最常见的假绿）；③ error 在
门外前方且不夹元素；④ 模块确实导出了那个 computed（模板写着名字、模块没给 = 永远 false）。
自证三个变异体（删门 / 门挪到内容分支前 / error 挪进门内）必须各自判红。
`_falsify_frontend_opt.py` 加 I / J 两条外部靶子（8 → **10/10 HIT**）。

## ② 68 处 `font-size` 从来没生效过

`style.css` 有全局 `button { font-size: 14px !important }` 与
`input, textarea, select { font-size: 14px !important }`。前者特异性只有 (0,0,1)，
但带 `!important`，**任何不带 `!important` 的按钮字号声明都永远被压掉**。

实测 **68 处**：按钮类 43（`.search-btn` 14px、`.def-expand-btn` 12px、
`.filter-close-btn` 18px、`.help-act` 12.5px…… 值各不相同，渲染一直是 14px），
输入类 25（`.filter-select` 12px、`.ai-settings-input` 12.5px……）。

**删除零视觉变化** —— 它们本来就不生效。留着才是害：下一个人把 `12px` 改成 `14px`，
屏幕上什么都不会变，然后开始怀疑 CSS 缓存。
例外照旧生效并保留：`.search-btn, .voice-btn, .translate-btn` 的 15px 带 `!important`、
特异性更高；`.import-file-btn` 挂在 `<label>` 上、`.help-btn-icon` 挂在 `<span>` 上，
全局 `button` 规则管不到它们。

新增守卫 `check_frontend_styles.py` **§6**（6 项，总 14 → 19）：按**宿主标签**判定
（`class_hosts()` 用整个标签解析，`class` 写多行也认），只判宿主全部落在
`button / input / textarea / select` 里的规则；两条反向自证（注入死声明要被抓、
同一条加 `!important` 不许被抓）。

## ③ 顺手修的解析器缺陷：一个撇号吃掉半个模板

写 §6 时发现 `check_frontend_styles.py` 的 `template_tags()` 把文本**任意位置**的
`'` / `"` 当引号开头。模板正文一个撇号就让它卡在引号里，之后所有 `>` 都不认 ——
实测解析出的标签数 **854 / 2825**（旧版丢掉 70%），12.4 万字节之后的
`<label class="import-file-btn">`、`<div class="plan-word-item">` 一个都没收到。

隐蔽之处：**类名集合完全没变**（734 / 734）—— 合并出来的超长「标签」里仍带着
`class` 属性，正则照样能抓到，所以 §1 一直绿。坏的是**类名 → 宿主标签**的映射，
合并标签按第一个标签计名，§6 一上来就把 `.plan-word-item`（div）与
`.import-file-btn`（label）判错。

改成「引号只在属性值位置（紧跟 `=`）才算引号」。修完 2,825 个标签、734 个类名、
0 个未登记的无样式类。

**规模**：131,063 → **131,505**（+442：前端 **−47**（css −62 / html +15，js 未动）/
tests **+489**：`check_frontend_word_gate.py` 新增 + `check_frontend_styles.py` §6 与解析器
+ `_falsify_frontend_opt.py` 两条靶子）。

---

### 📖 V11.128 - 前端四项细节优化（按钮自足 / 键盘可达 / computed / HTTP 收口）

**没动后端一行** —— `API_VERSION` 仍停在 V11.126。

## ① 按钮外观：`.btn` 根本不存在

`.etymology-story-btn` 只给了背景 / 边框 / 字色三样，padding、圆角、cursor 全靠
`.btn` + `.btn-sm` —— 而这两个类在**任何** CSS 文件里都没有定义（单 CSS 文件，无跨文件来源）。
结果这个按钮一直是**浏览器原生外观**，紧挨着 V11.126 的 `.confusable-btn`（自足胶囊）并排，
一新一旧特别扎眼。同一个块里的「收起」还借了 `.btn-xs`，同样不存在。

修法：照 `.confusable-btn` 补齐自足样式，删掉三个死类。
**字号故意不声明** —— `style.css` 里有全局 `button { font-size: 14px !important }`，
在那里写任何 font-size 都不会生效，写了就是假代码。

新增守卫 `tests/check_frontend_styles.py`（14 项）：模板静态类名必须在 CSS 里有归属。
三条防止假绿的设计：
- **注释不算定义**：`/* ... .btn ... */` 如果被当成真规则，§1 就会放过
  `class="btn"`。这是 `check_schema_contract` SC-05 的同一个教训 —— 不剥注释，
  「重抽再比」的守卫用同一个解析器，同错两次照样绿。
- **白名单自证**：登记为「纯包裹、无需样式」的 7 个类，必须**真的仍然**没有样式；
  否则白名单过期会永久掩蔽新出现的同类 bug。
- **反向约束**：注入 `class="btn btn-sm"` 必须被抓；删掉一个真实定义的 `.section`
  也必须被抓（证明判据不是只查白名单）。

## ② 键盘可达：46 个可点击 div/span 本来只能用鼠标

模板里可点击的非 `button` 元素 **46 个**（第一次数成 15 个，是 grep 只匹配单行标签导致的低估）。
`tabindex` / `role="button"` 各 0 个 —— 键盘用户 Tab 不到易混词 chip、快捷词、词族成员。

改法不是把 46 个元素换成 `<button>`（那要重写 46 处样式，button 有 UA 默认
padding/border/字号/居中），而是 `utils.js` 新增 `v-press` 指令：补 `tabindex=0` +
`role=button`，Enter / 空格触发 `el.click()`。**走 `el.click()` 而不是重调一次表达式** ——
表达式只有一份，`.stop` / `.self` / `.prevent` 这些修饰符照旧生效；在这里再拼一次就是第二份实现，早晚走偏。
空格必须 `preventDefault`：否则按空格同时滚动页面，焦点会跑。

原生 `button/a/input/textarea/select` 原样放过（加 role 反而改语义）；已有 `role`/`tabindex`
不覆盖；`v-press="false"` 可停用；`unmounted` 解绑（这些元素大量写在 `v-if` 里，进出频繁）。

配套补全局 `:focus-visible` 焦点环 —— 能 Tab 到不等于看得见。顺带修掉
`.etymology-tree > summary { outline: none }`：summary 是原生可聚焦元素，那条等于把词源树的键盘焦点抹掉了。

三条「点击可关」的提示条（本地数据、错误、旧版收藏）按 live region 处理：
条本身 `role="status"` / `role="alert"`，关闭动作交给内层「（点击关闭）」span ——
否则整条提示会被读成一个巨大的按钮。

## ③ 模板里 60 次 O(N) 重算

模板直接调 `getDailyPlan`（**35 次**）/ `getStudyReport`（**15 次**）/ `getVocabStats`（**10 次**），
三者都遍历全词表；`getStudyReport` 更重，近 7 天趋势是 7 次全词表扫描（内层还要扫每个词的 history）。
本应用是**单根组件** —— 任何一处 ref 变化（连在聊天框里打个字）都会让整棵树重渲染，
于是每次击键要跑 60 × N 次迭代（2000 词 ≈ 12 万次）。

改 `Vue.computed`，**模板 60 处调用点一个字没动** —— 对外仍是函数 `getXxx()`，
内部 `return xxxComputed.value`。

一个容易漏的坑：这三个函数都依赖「今天是哪一天」，而 `getTodayStr()` 是普通函数、
**不是响应式依赖**。直接改 computed 会让应用开着过夜后一直显示昨天的计划（原来每次重渲染都会重算日期）。
所以 `utils.js` 加 `todayRef` 当**跨天信号**：每分钟看一次，**只在日期真的变了才写**
（写 ref 会触发一次全树重渲染，每分钟白写一次等于每分钟白渲染一次），三个 computed 各读一次它建立依赖。

刻意**没动** `getQuizStats`（模板 6 次）：它算的是 O(答题数) 而不是 O(词表)，而且读了
`Date.now()` —— 缓存它会让「已用时」停住不走。
`currentQuestion` 19 次看着多，但只是数组下标查询，O(1)。

## ④ HTTP 收口到 api.js（DEBT-001 关闭）

12 个模块 18 处 `fetch`、**9 份一字不差的 `_json`**（`resp.json().catch(() => ({}))`）
各自复制，错误文案前缀有 4 种写法。`architecture/manifest.json` 里这条债（DEBT-001）挂了很久。

现在 `api.js` 新增 `Http` 作为唯一出口：`json` / `jsonStrict` / `raw` / `get` / `getEnvelope` /
`getOrThrow` / `body` / `post` / `postEnvelope`。

**刻意保留两套语义，不许合并**：
- **宽松**（`get` / `getEnvelope` / `post`）：非 2xx 不抛、解析失败回 `{}`。
  给那些用 `available` / `found` / `status` 表达降级的接口 —— 它们把「库没建」当正常状态，
  前端要是抛异常，界面就只剩错误框了（违反铁律 10）。
- **严格**（`jsonStrict` / `getOrThrow`）：非 2xx 抛错或解析失败即 reject。
  给 AI 问答 / AI 状态 / 全图这类「宁可报错也不能静默空着」的链路 ——
  吞掉解析失败，界面会显示成「AI 没回答」而不是「后端出错了」。

把宽松的统一成严格的，降级提示会变成一片红；把严格的统一成宽松的，真错误会被吞成空对象。
两边都试过，都会坏。

`unique_exit:fetch` warn **12 → 0**，ARCH-012 从「登记的债」变成「必须保持为 0」。

**判据也一起硬化了**：`collect_fetch` 只认 `fetch(` 后面 300 字符内的 `/api` 字面量，
`var url = '/api/x'; fetch(url)` 会被判成「完全动态」并**整条略过**（V11.126 踩过：
warn 从 12 掉到 11，债务没入账）。所以 `check_frontend_architecture.py` 与
`check_architecture.py` 的 fetch 判据现在**两路都要**：码图条目（看得见 target）+ **源码直扫**。
另加反向约束：`api.js` 里一处 `fetch(` 都扫不到就报「判据扫错了位置（空转）」。
已实测：注入 `var url='/api/x'; fetch(url)` 会被抓住（码图看不见它）。

## 一个自己踩的坑，值得记

移动 `report-module.js` / `vocab-module-v2.js` 的 computed 块时，我用「锚点 + 块」拼接，
而锚点串没有对齐到行边界 —— 结果 `var` 被插进了对象字面量里和函数声明同一行，
两个文件都被插坏。语法检查（`new Function(src)`）立刻报错，还原重做才修好。
**教训：拼接式改写之后，先跑一遍全量 `node -e` 语法检查再跑回归** ——
无头回归也会报错，但它报的是「某节抛异常」，看不出是语法烂了。

## 守卫

`check_frontend_styles` 14/14、无头 §40（13 项，键盘行为）+ §41（20 项，数值与源码锚点）、
`check_frontend_architecture` block 0 / warn **0**、`check_architecture` block 0 / warn **0**、
`version_sync` 45/45、`route_table` 45/45、`confusables` 74/74、`ctx_contract` 通过、
`state_ownership` OK、`schema` SC-01~05、冒烟 33/69（`index` 摘要因模板改动重新冻结）。

**两套号**：`APP_VERSION` = **V11.128**、`API_VERSION` 仍停在 **V11.126**（本版只动
`frontend/` 与 `tests` / `tools` / `architecture`，`web_service/` 一行未改；两套号**第三十五次分开**）。

---

### 📖 V11.127 - 前端换词竞态：迟到的旧响应不许覆盖新词（只动前端）

**没动后端一行** —— 这是纯前端的时序缺陷，`API_VERSION` 仍停在 V11.126。

## 现象

连点两个词（易混词 chip 本身就是一键跳词）时，先发出的慢请求后到，会把 A 的释义 / 搭配
写到 B 名下；子面板还会互相错位 —— `wordInfo` 已经是 B，搭配面板还是 A 的。
首次查 `cmudict.db` 要建索引（约 0.3 秒），这个窗口相当可达。另外 `loading` 是单个共享标志，
先回来的那个会把它置回 false，界面提前结束「查询中」，数据再悄悄冒出来。

## 为什么不用 AbortController

本地 Flask 后端 abort 只省一次 JSON 解析，而 abort 与「响应已在途中」是赛跑，各浏览器行为不一致。
真正要保证的是**赋值那一刻的时序**，票据能确定性地做到。

## 一张票守一条链

`utils.js` 新增 `createSeqTicket()`（唯一实现，前端不许各写一套）：`next()` 领票并作废此前
在途请求，`isStale(t)` 判票。**9 个加载器**在赋值前验票，晚到的整条丢弃 —— 包括它的失败
（旧请求的错误不许写成新词的错误框）。

| 加载器 | 票据 |
|---|---|
| `handleSearch`（主查询） | `wordSeq`：连 `wordInfo` / 搜索历史 / 图谱重绘一起挡 |
| `loadCollocations` / `loadCooccurrence` | **各一张**（两条链并行独立，共用会互相作废） |
| `loadEcdict` / `loadWordnet` / `loadUsPron` | 各一张 |
| `loadConfusables` | 一张 |
| `findPath` | 一张（换端点也算换请求） |
| `askEtymologyStory` | 一张 + `_askedWord` |

**顺带修掉一个语义错**：词源故事原来是「只要在途就一律拒绝」（防连点），换词也点不动 ——
旧词的叙事还挂着时点新词没反应，接着旧词的叙事挂到新词下面（比不显示更糟）。
改成「同词防连点、换词接管」。

## 守卫

无头 §39 **21 项**：桩住 `fetch` 让请求悬停，由用例决定谁先回来 ——
改数据假装乱序测不出这个缺陷。假绿 `_falsify_word_race.py` **8/8**：
`isStale` 恒 false / ecdict 成功分支不验票 / ecdict 失败分支不验票 / 搭配与共现共用一张票 /
主查询不验票 / 词源故事退回一律防连点 / path 不验票 / confusables 不验票。

**留下的假绿（本版没动，另记）**：`coocMatchesWord` / `collocMatchesWord` / `ecdictMatchesWord` /
`usPronMatchesWord` / `wordnetMatchesWord` 五个 computed 被无头用例断言着（§「防串台」），
但 `index.html` 里 **0 处引用** —— 写了核对却从未接线，测试却绿。本版改用请求票据
（在数据落地前就挡掉，不依赖响应回显 `word`），没有接线这五个：降级响应未必带 `word`，
接上去会让「库不可用」的提示连整个面板一起消失（违反铁律 10 降级要说话）。

**两套号**：`APP_VERSION` = **V11.127**、`API_VERSION` 仍停在 **V11.126**（本版只动
`frontend/vue_latest/js` 与 `tests/`，`web_service/` 一行未改；两套号**第三十四次分开**）。

---

### 📖 V11.126 - 三档⑧ 形近/音近易混词（三档不合并，不新增库）

三档第二个功能点，也是词汇智能体 roadp 的收尾项。**没有新增任何数据源** ——
`cmudict.db` 的音标和 `wordfreq.db` 的词频早就在了，缺的是「从音标反推谁跟谁像」。

## 两条判据，各自只有一处实现

* **形近** = 小写词形的 **Damerau-Levenshtein 距离 ≤ 1**，且不是同一个词。
  必须含「相邻换位」这一类 —— 只算朴素编辑距离会把 `quiet`/`quite` 判成 2 次替换，
  而那恰恰是最经典的易混对之一。
* **音近** = `us_pron.phoneme_skel()`（ARPAbet **去重音**）之后，音素序列编辑距离 ≤ 1。
  **0 也算** —— `right`/`write` 音完全相同，正是要提示的那类。
  剥重音是硬要求：`affect` 是 `AH0 F EH1 K T`、`effect` 是 `IH0 F EH1 K T`，
  差别在 `AH` vs `IH`，不在 `AH0` vs `IH0`（重音位置本来就随词变）。

## `basis` 三档，不揉成一个「相似度」

| basis | 含义 | 例子 |
|---|---|---|
| `both` | 形近且音近（最高置信） | `affect` / `effect`、`desert` / `dessert` |
| `form` | 只有形近（拼写手误） | `form` / `from`（换位，但 /fɔːrm/ 与 /frʌm/ 念起来差得远） |
| `phon` | 只有音近（同音异形） | `there` / `their`（形距 2，形近判据根本不认它们） |

只留 `both` 会漏掉 `form`/`from` 这类拼写手误；三档混成一堆又让人分不清
「这俩到底是长得像还是念得像」—— 而应对方式不同，所以分开下发、前端可按档折叠。

## 为什么**没有**预生成索引库

roadmap 原方案是「离线生成词对索引」，并担心全库两两 O(n²)。实测这条担心不成立：

1. 这是**单点查询**（查一个词、提示它的邻居），不是全库两两。
2. **形近按长度分桶**：距离 ≤ 1 要求长度差 ≤ 1，所以一个词只跟 `L-1 / L / L+1` 三个桶比。
3. **音近走变体生成 + 哈希**：对目标音素序列生成「距 ≤ 1 的全部可能骨架」（删除 / 替换 /
   插入），再到 `骨架 → 词列表` 的哈希表里 O(1) 取。len=5 时约 440 次字典查找。
4. 两个索引只建一次（惰性，按「路径 + mtime」失效），之后每次查询毫秒级。

还有一条更硬的理由：新增第 10 个库要动 `encrypt_data.READONLY_DBS` /
`DATA_VERSION.json` / MSIX 进包清单，而这三处**都要真库才能跑通**。本机没有 `data/`，
改了只能靠读代码猜它对不对 —— 那正是这个仓库最忌讳的「不可验证的改动」。
派生到内存索引，代价是首查约 0.3 秒（13 万词条），换来整条链路都能用夹具验。

## 改动

* `web_service/confusables.py` 新增：`near_form` / `near_phon` / `phon_dist` /
  `_phon_variants` / `_index` / `get_confusables` / `get_status`；`basis` 三档、
  每档上限 6、合计 15、`hidden` 如实报截断数。
* `us_pron.py` 新增 `phoneme_skel()`（解析复用 `_parse_tokens`，不另写 ARPAbet 拆分），
  `_norm_word` 公开为 `norm_word`（两处归一必须同一份，否则同一个词在一处能查到、另一处查不到）。
* 路由 `/api/word/<word>/confusables` + `/api/confusables/status`（43 → **45**）。
* 前端 `confusables-module.js` + `index.html`「⚠️ 易混词」区块（放在构词法之后）+
  `style.css`；**按钮触发，不做换词自动拉**（首查要建索引，自动拉会让每次词条加载都多等半秒）。
* 判据文案 / 档位标签 / 排序说明 / 截断说明**全部由后端下发**（铁律 12），
  前端字符串字面量里零判据文案 —— 这一条由守卫 §0.10 机械扫描钉子。

## 降级（铁律 10）

* `cmudict.db` 不可用 → `available: false` + `reason` + `reason_text`，**不下发任何词对**
  （没有音标就判不了音近，不许拿词形单独凑答案）。
* `wordfreq.db` 不可用 → **不阻断**，只把 `sort_by` / `sort_text` 如实降成「按差异度」。
* 四种「查不到」分开报（文案后端给）：库没装 / 词没收录 / 词长不在 3~24 / 口径内确实没邻居。

## 守卫

`tests/check_confusables.py` **74/74**：§0 源码级（判据单一实现 / 限缩真的在 / 三档组合 /
文案归后端）、§1 形近金标准 12 条、§2 音近 + 剥重音、§3 端到端、§4 不误报、§5 降级、§6 状态。
假绿 `_falsify_confusables.py` **7/7**（去换位 / 同词算近 / 桶只取同长度 / 同音判不近 /
三档退化成单档 / 去掉 reason_text / 前端自拼排序文案）。无头 §38 **12 项**；夹具冒烟 33 条 / 69 项。

**两个真缺陷**：① `loadConfusables` 没 `return` fetch 链，`await` 在请求发出前就返回、
断言读到旧数据（时序假绿，比断言写错更难查）；② `near_form`/`near_phon` 长度差 1 的分支
切片写反（`a[i+1:]` 应为 `a[i:]`），`abc`/`ab` 这类前缀全同的情形判负，插入/删除整类失效。

**两套号**：`APP_VERSION` = `API_VERSION` = **V11.126**（后端真改，继续同步；自 V11.19 起**第八十九次**）。

---

### 📖 V11.125 - 三档⑦ AI 词源叙事（复用词源链，不杜撰）

三档第一个功能点。**没有新增数据、没有新增模型依赖** —— 词源链数据（`language_chain` /
`pie_roots` / `origin_language`）早在 V11.58 就进了 `build_context`，`etymology_story`
专用系统提示词也早在 `build_context` 里就写好了，缺的只是一个「直接触发它的入口」。

## 核心：不是「新写一个 prompt」，是「复用已有的那个」

`detect_question_type` 的第 1 类就是 `etymology_story`（`词源故事` / `story` 等关键词），
`build_context` 里对应一段**词源故事专用系统提示词**（要求双语对照、基于给定词源链、
不许编造）。但此前它只能靠用户在 `/api/ask` 里**手敲**「讲个词源故事」才触发 ——
词条页没有一个按钮直通它。

V11.125 新增 `AIHelper.etymology_story(word)`，做法与 `_build_morphology_prompt` 完全同构：
构造一条**必命中 `etymology_story` 分支**的问题 → `build_context` 产出完整上下文（含
V11.5 严格性总纲 + 结构化词源链 + 数据边界）→ 交给 LLM。**没有另写一套 prompt** ——
另写就等于把「禁止杜撰」的总纲丢了（V11.4 实测模型编过 `eatan`）。

## 无 AI ≠ 无数据

`--ai off` / 后端全挂时**不编故事**，但结构化词源链照常下发：

```
story: null, story_available: false,
chain: ["  涉及语言：Ancient Greek、Latin", "  PIE 重建形式：*gʷeyh₃-", ...],
etymology_detail: { ... 原始 etymology_detail_by_source ... }
```

`chain` 的判据用 `_render_etymology_chain`（**铁律 1** —— 不许另判
`bool(etymology_detail_by_source)`，那列 100% 非空，V11.50 的坑）。前端据此渲染
「涉及语言 / PIE 重建形式 / 直接来源」的原始数据视图，**不报错** —— 无 AI 是正常状态，
不是故障。

## 改动

* `ai_helper.py` 新增 `etymology_story(word)`：查库 → `_render_etymology_chain` 提链 →
  组必命中分支的问题 → `build_context` → 有 AI 调 `call_qwen_api`、无 AI 返回 `chain` +
  `etymology_detail`。返回键集合在两种状态下一致（前端不用多判一层）。
* `routes/ai_routes.py` 新增 `/api/etymology/story`（POST，与 `api_analyze_morphology`
  同构）。`web_api.py` 的请求统计把该路径并入 `ai_ask`。
* 前端新增 `etymology-story-module.js`：`askEtymologyStory` / `resetEtymologyStory`；
  `index.html` 在「🌱 词源」区块的词源链条带之后加「📖 词源故事」按钮 + 展开块
  （有 AI 显叙事、无 AI 显词源链原始数据）；`style.css` 加故事块样式。

## 守卫

`tests/check_etymology_story.py` **22/22**：§0 源码级先断言（复用 `build_context` /
问题必命中 `etymology_story` 分支 / `chain` 判据走 `_render_etymology_chain` / 无 AI
下发 `chain`，不满足就早退）；§1 行为级（`__new__` 绕过 `__init__` + mock 查库与 LLM，
三态返回结构 + `chain` 与 `_render_etymology_chain` 一致 + 键集合一致）；§2 路由契约。
假绿 `tests/_falsify_etymology_story.py` **4/4**（A 不复用 build_context → §0；B chain
判据改 bool → §0；C 无 AI 不下发 chain → §0；D 问题文本不命中分支 → §0）。

**两套号**：`APP_VERSION` = `API_VERSION` = **V11.125**（后端真改，继续同步；自 V11.19 起**第八十八次**）。

---

### 📖 V11.124 - 二档⑤ 搭配语境例句（只认真共现，不拿义项例句充数）

二档第二个功能点。**没有新增数据源** —— 句子从已有的 `oewn.db` 借，搭配从已有的
`collocations.db` 读。难的不是取数，是**敢不敢说「没有」**。

## 问题：两个库拼不出「一句话」

`collocations` 表的列是 `word / side / colloc / count / pmi / pos / colloc_freq` ——
**只有次数，没有语料原句**。要显示一句真话，只能去 WordNet 借；但 WordNet 的例句挂在
**义项**上，不一定含这个词，更不一定含那条搭配词。

于是很容易拼出一个「看起来有例句」的假象：拿「搭配词自己的义项例句」当这对搭配的共现证据。
用户点开 `bank` 的搭配面板想看「bank 和 account 怎么一起用」，看到的却是
「a financial institution that accepts deposits」的说明句 —— 这不是证据，是编。

## 口径：同一句里必须同时出现中心词与该搭配词

`collocation.EXAMPLE_RULE` 就是这个判据，随响应下发（前端不存第二份口径）：

```
同一句内同时出现中心词与该搭配词（整词匹配、不分大小写）
```

三条实现约束：

1. **整词边界**用 `(?<![0-9A-Za-z])…(?![0-9A-Za-z])`，不用 `\b` —— `\b` 的边界跟着
   `re.UNICODE` 走，遇到 `bank's` / `well-known` 这种带标点、连字符的写法松紧不一致。
2. **不认屈折**（`banks` / `banking` 都不算命中 `bank`）。加一条屈折规则就要为
   「`banker` 算不算 `bank`」辩护一次；一旦松，`items_with_examples` 就不再等于
   「真的有共现证据的搭配数」。少而真是这个功能的前提。
3. **先按中心词过滤，再逐项匹配搭配词**。不含中心词的句子对所有搭配都不可能是证据，
   先滤一次把 O(搭配数 × 句数) 降下来 —— 守卫 §0 会先做源码级断言，防止这一层被改成
   「只看搭配词」（那样所有句子都会命中，守卫就成摆设）。

## 四种空状态不许合并

都是「没有例句」，但用户要做的事完全不同：

| 状态 | 含义 | 用户该做什么 |
|---|---|---|
| `available: false` | 词网库缺失或被 `--oewn-db off` 关掉 | 换部署 / 去启动参数 |
| `oewn_reason: not-found` | 词网没收录这个词（只收 12.7 万词形） | 换个词看，或接受 |
| `oewn_reason: no-examples` | 词在、但它的义项都没带例句（只有 31.71% 的 synset 带） | 覆盖率问题，不是错 |
| `items_with_examples: 0` | 有候选句，但没有一句同时含搭配词 | **有意的严格口径** |

第四种最关键：界面必须明说「这里如实留空，没有拿义项例句充数」，否则用户会以为功能坏了。

## 改动

* `oewn.py` 新增 `get_examples(word)`：轻量出口，只扫 `sense ⋈ synset ⋈ synset_example`，
  **不碰** lemmas / domains / antonyms（`get_word` 那三条查询对一个只需例句的面板是浪费）。
  按 `POS_ORDER + sense_no + idx` 排序（与义项面板同序），按 `text` 去重并保留首条
  （同句可能被同词两个义项共享，不去重会像「两个独立证据」）。三态 `not-found` /
  `no-examples` / `ok` 分开报。
* `collocation.py` 新增 `EXAMPLE_RULE` / `EXAMPLES_PER_ITEM` / `_phrase_re` /
  `attach_examples(items, head, examples)`：原地给每条搭配写 `examples`（≤2 条）与
  `examples_hidden`（截断报数），返回 `example_stats`（扫了多少句、含中心词多少句、
  多少条搭配拿到例句、隐藏多少条）。
* `routes/word.py` 在 `/api/word/<w>/collocations` 里编排：一次 `get_examples` + 一次
  `attach_examples`，**不是**每条搭配各查一次库。
* 前端 `collocation-module.js` 加 `collocExampleList` / `collocExampleCaption` /
  `collocExampleReasonText` / `collocExampleHiddenText`；`index.html` 在两侧 chips 之后
  加**全宽**例句块（句子是整句，挤进侧栏会断成碎行）；`style.css` 加例句条与空状态虚线框。

## 守卫

`tests/check_colloc_examples.py` **39/39**：§0 源码级先断言（先按中心词过滤 / 逐项匹配 /
整词边界 / `re.escape`，不满足就早退不跑用例）；§1 真命中；**§2 拒掉只含中心词的句子**
（这是本功能的立命之处）；§3 整词边界（`accountant` / `banks` 都不算）；§4 不分大小写；
§5 隐藏报数；§6 去重；§7 统计自洽；§8 端到端（真建最小 `oewn.db` 走 `get_examples` →
`attach_examples`）；§9 三态与空响应键集合一致。
假绿 `tests/_falsify_colloc_examples.py` **4/4**（A 不按中心词过滤 → §0；B 边界退化成子串 →
§0；C 不按 `per_item` 截断 → §5；D 不去重 → §6）。无头 `verify_frontend_headless.js`
§24.10~§24.13（例句列表只列真命中 / caption 给口径与覆盖 / 四态文案两两不同 / 截断报数）。
夹具冒烟 30 例 / **60 项** require（新增 `example_stats.sentences_scanned` /
`items_with_examples` / `rule` 三条），两条 digest 重冻（`word_collocations` 新增字段、
`word_wordnet` 因夹具多一条例句）。

**两套号**：`APP_VERSION` = `API_VERSION` = **V11.124**（后端真改，继续同步；自 V11.19 起**第八十七次**）。

---
### 🎵 V11.123 - 二档⑥ 发音音节着色 + 重音高亮（音标可读性）

二档第一个功能点。**没有新增数据** —— 音节边界本来就在 V11.41 的 `ipa_of()` 里算过，
只是一直被丢掉。

## 核心：把「已经算出来的」暴露出来，而不是再写一个切分器

V11.41 的 `ipa_of(tokens)` 为了把 `ˈ` 放到音节首，内部**逐元音**走了一遍「从这个元音往左
取最长合法音节首后缀」的循环（`ONSETS` 那张表就是干这个的）。算完 `marks` 就拼接输出，
**边界信息随之消失**。

V11.123 把那段循环抽成 `_syllable_starts(seq)`（返回 `(音首位置, 元音下标)`），
`syllables_of(tokens)` 按音节返回 `[{ipa, stress}]`，`ipa_of` 退化成
`ipa_from_syllables(syllables_of(tokens))` —— **一份切分，两个出口**。

⚠️ 抽的时候踩到一个真 bug：**重音数字长在元音 token 上（`IH1` 的 `1`），但要画到音首
位置**（`ˈ` 在 `d` 前面）。第一版只返回音首、在音首处读「重音」—— 那里是辅音，永远空串，
**18 个用例的音标全部丢了 `ˈ`/`ˌ`**。所以 `_syllable_starts` 必须两个值一起返回。
判据：`ipa_of` 的 11 组输出与 V11.41 **逐字相同**（守卫 §1.2 的黄金值）。

## 响应形状

`get_word()` 每个 reading 多两个字段：`syllables`（`[{ipa, stress}]`）、`syllable_count`；
顶层另有首条读音的 `syllables` / `syllable_count`，以及 `stress_labels`
（`primary→主重音 / secondary→次重音 / none→弱读`）与 `syllable_note`
（说明「这不是词典标注的音节边界」）。**三档中文文案由后端下发**，前端不存表（铁律 12）。

## 前端

`uspron-module.js` 加 `usPronSyllables` / `usPronSyllableCount` / `usPronStressLabel` /
`usPronSyllableNote`；`index.html` 在美式音标行尾接一条音节条，按 `stress` 上三档颜色
（主重音最实、次重音次之、弱读最淡）；`style.css` 加 `.uspron-syllable-{primary,secondary,none}`。

## 守卫

`tests/check_us_syllables.py` **24/24**：§0 **先做源码级断言**（`ipa_of` 必须调
`syllables_of`、`ONSETS` 只在 `_syllable_starts` 里被读、`ipa_of` 里不许再出现
`for k in range(` —— 切分只许一份，不满足就提前退出、不跑后面的数值检查）；
§1 拼接一致 + **黄金值**（§1.1 自洽检查挡不住「拼接被改」—— 假绿 D 就是这么漏的）；
§2 音节数==元音数；§3 重音个数与符号一致；§4 `singer` 的 NG 不作音节首；§5 `pterodactyl`
的词首 `p` 归第一音节而重音仍在 `t` 前；§6 `ice-cream` 双主重音照源保留；§7 坏 token 抛错；
§8 **独立复算**（硬编码 15 个元音基符自己数，不拿模块输出验自己）；§9 真建临时
`cmudict.db` 走 `get_word()` 全链路。假绿 `_falsify_us_syllables.py` **4/4**
（A `ipa_of` 另写一份 → §0；B NG 进 ONSETS → §4；C 重音档位全丢 → §3；D 拼接改竖线 → §1.2）。
无头 `verify_frontend_headless.js` §29.10~§29.13（音节透传 / 缺 `stress_labels` 退回 token /
坏响应兜底 / 模板锚点）。

**两套号**：`APP_VERSION` = `API_VERSION` = **V11.123**（后端真改，继续同步；自 V11.19 起**第八十六次**）。

---
### 🚀 V11.122 - 词汇智能体一档：词族树 + 语义最短路径 + 词源「涉及语言」条带

解冻后第一档功能（计划书 `docs/VOCAB_AGENT_ROADMAP.md`）。三个功能点全部落地，后端真改：

**② 语义最短路径**（`/api/word/<a>/path/<b>`）：在 `relations` 表上做双向 BFS。存储是**有向**的
（`word → target`），但可达性是**无向**的 —— 双向邻接表 `idx_relations_word`（正向
`WHERE word=?`）+ `idx_relations_target`（反向 `WHERE target=?`）各扫一遍。三态结果
（可达 / 不可达 / 超深），**绝不合流**：可达性判据和深度判据是两码事，混成一个布尔会把
「到不了」误报成「太远」。逆着存储方向走时边带 `reversed: True` + `stored_from` / `stored_to`，
画箭头不会反。`visited` 集合是 BFS 的核心 —— 双向邻接让**连线性链都成环**，去掉
`nbr in visited` 会指数爆炸、子进程直接挂死（守卫 §0 在跑 BFS 前先做源码级断言，判红即早退）。

**③ 词源「涉及语言」条带**（`etymology_chain` 字段）：**不是词源链**。`language_chain` 的顺序是
**数据收录顺序**，不是年代顺序（48.9% 的链 PIE 排最前、15,255 条从 English 起 = 反着）。所以只做
「涉及语言」条带：保序、去重、翻译成中文，`、` 分隔，**不排序、不倒转、不用 `→`**。
`pie_roots` 有 78% 是词缀形状（`*-tōr`），字段名叫 `pie_forms` 不叫 `roots`（**不是词根**）。

**① 词族树**：见 `family-tree.js`（纯几何布局，零依赖）。

后端改动：`web_service/query_graph.py`（`query_shortest_path` + `etymology_chain` 装配）、
`web_service/etymology_origin.py`（`build_etymology_chain` / `_zh_langs`）、
`web_service/routes/graph.py`（新路由 `path`）。路由 41 → **42**。

守卫：`tests/check_shortest_path.py` **19/19** + `tests/_falsify_shortest_path.py` **4/4**（CRLF 安全
`read_bytes`/`restore_all`）；`tests/check_etymology_chain.py` **13/13** +
`tests/_falsify_etymology_chain.py` **4/4**。夹具冒烟 `run_fixture_smoke.py` 重冻（30 例 / 57 require，
新增 `word_path` / `word_path_unreachable` 与 `etymology_chain` 断言 + `is:false` 规则）。

**两套号**：`APP_VERSION` = `API_VERSION` = **V11.122**（**两套号重新合成一个** —— 本版动的是
`web_service/`，`API_VERSION` 从 V11.118 直接跳到 V11.122；自 V11.19 起**第八十五次**）。

---

### 🐛 V11.121 - 免责弹窗底部那条「下面还有条款」不再叠字

V11.113 给弹窗加了这条提示（正文比可视区高时贴在看得见的底部，滚到底自动消失），
但衬底写的是 `#ffffff 62%` —— 12px 的文字正好落在**半透明段**上，正文从字缝里透出来。
用户截图确认：「…AI）模式会把你的搭配访问…」与「下面还有条款，可继续向下滚动（共 8 段）」
糊在一起，看着像又一处「字叠字」。

改法两步（`frontend/vue_latest/css/style.css`，净 +4 行）：

```css
/* 原来 */ padding: 6px 18px 8px;  background: linear-gradient(to bottom, rgba(255,255,255,0), #ffffff 62%);
/* 现在 */ padding: 14px 18px 8px; background: linear-gradient(to bottom, rgba(255,255,255,0) 0, #ffffff 42%, #ffffff 100%);
```

- `padding-top` 6 → **14px**：把文字往下推 8px，离正文更远；
- 渐变改成 `0 → 42% 实白 → 100% 实白`：**在文字开始之前就变实白并保持**，不靠"刚好遮住"。

## 守卫

`check_consent_gate.js` §11.18–§11.19 判的是**两个数**（`padding-top ≥ 12px`、`#ffffff 42%~45%`
且保持到 100%），不是「有没有 gradient」—— 老的 62% 版本**有** gradient 却无效，
只判形状必然假绿。假绿 `_falsify_consent_fouc.py` **6/6**（新增两刀：衬底退回 62% → §11.19；
padding 退回 6px → §11.18）。

⚠️ 两处踩到的：① JS 里 `'...%s' % x` 是**取模**不是格式化 → 消息会变成 `NaN`（判据本身没错，
只是打印坏了）；② 假绿变异用 `[^)]*` 会在渐变里的 `rgba(255, 255, 255, 0)` 的第一个 `)` 处断掉，
剩下 `#ffffff 42%` 还留在文件里 → 守卫照样绿（第一版就是这个假 MISS，改成整条 `background` 换掉）。

## 验证方式（不动本机真实同意记录）

`ETYMOLOGY_USER_DIR` 指向临时目录起服务（`paths.py` 支持），`/api/app/firstrun` 因此回
`needs_consent: true`，无头 Edge 截图 → `outputs/v11121_consent_more_fixed.png`。
本机真实的 `%LOCALAPPDATA%\EtymologyRAG\consent.json` 一字未动。

**两套号**：`APP_VERSION` = **V11.121**、`API_VERSION` 仍停在 **V11.118**（**第三十三次分开** —— 纯前端）。

### 🐛 V11.120 - 挂载前那一帧：免责声明先闪一片 `{{ }}` 乱码，然后"跳过去"

**用户报的原话**：「通过应用图标点开那个弹窗之后，它先显示一段乱码然后跳过去了」。
不是免责声明的内容有问题，是**它还没被 Vue 编译就被画出来了**。

模板是 in-DOM 的（`index.html` 里直接写 `{{ }}` 和 `v-if`）。浏览器解析完 `<body>` 就先画一帧，
而 Vue 挂载在那之后 —— 那一帧画的是**原文**：`{{ sec.title }}` / `{{ para }}` /
`{{ aISettingsSummary.modeText }}` / `{{ consentSaving ? … }}`，外加三个本该 `v-if` 藏起来的遮罩
（AI 设置 / 帮助 / 免责声明）**同时**摊在页面上。挂载后属性一生效，这一屏就"跳过去"变成正常界面。

## 证据（不是猜的）

把 `index.html` 里所有 `<script>` 剥掉（= 挂载前那一帧的 DOM，CSS 照常生效），无头 Edge 截图：

| 图 | 看到什么 |
|---|---|
| `outputs/v11120_fouc_before.png` | 一整屏 `{{ }}` 原文 + 三个遮罩叠在一起 —— 与用户描述一致 |
| `outputs/v11120_fouc_after.png` | 只有启动画面（紫色渐变 + 转圈 + 「正在启动 EngNet…」） |
| `outputs/v11120_mounted_after.png` | 挂载后一切正常（`v-cloak` 已被 Vue 自己删掉） |
| `outputs/v11120_pkg_mounted.png` | **打包后**的 exe 起在 5110，同一张脸（V11.120 徽标） |

## 修法：`v-cloak` + 一个纯 CSS 的启动画面

```html
<div id="app" v-cloak>
    <div class="boot-splash">…正在启动 EngNet…</div>
```

```css
#app[v-cloak] { visibility: hidden; }
.boot-splash { display: none; … }
#app[v-cloak] .boot-splash { display: flex; visibility: visible; }
```

三个细节，都是有代价才这么写的：

1. **`visibility` 不用 `display`**：启动画面在 `#app` 里，父级 `display:none` 的话子元素翻不出来；
   `visibility` 可以被 `visibility:visible` 覆盖，于是启动画面能接管这一帧。另外布局照常算，
   挂载前后不会有重排跳动。
2. **启动画面靠 CSS 自动消失**（`v-cloak` 属性被 Vue 删掉的那一刻）：不需要 `setTimeout` 收尾，
   也就没有"删早了 / 删晚了"这种时序问题。**冷启动那段是硬盘时间，不是常数** —— 写死 200ms 必错。
3. **不用 JS 手动 `removeAttribute('v-cloak')`**：那是把「Vue 什么时候挂好」这件事重新猜一遍。

## 守卫

`tests/check_consent_gate.js` §12（10 项）—— 判的不是「有没有写 v-cloak」（那只判形状），而是
「**所有 `{{ }}` 与遮罩都在 `#app` 内部**」（cloak 只保护 `#app`）、「隐藏方式是 `visibility` 不是
`display`」、「启动画面确实被翻出来」。`tests/_falsify_consent_fouc.py` **4/4** 刀都能把守卫打红
（去掉 `v-cloak` → §12.2；换成 `display:none` → §12.6；删启动画面 → §12.7；去掉 `visibility:visible` → §12.9）。

## 交付层全量重打

冻结 **123 文件 / 35,678,713 B**（体检 61.9 s，PATH 剔掉 1 条 WPT 污染源）；
`Setup-11.120.0.0.exe` **17,369,353 B**（sha256 `2240c6cc`）；
`_11.120.0.0_x64.msix` **19,472,812 B / 128 文件**（sha256 `aa76edef`）；
`_11.120.0.0_x64-withdata.msix` **934,774,675 B / 138 文件**（sha256 `4469a271`）。
词库包**未重打**（词库字节未变）。全量守卫 64 套：`check_msix` 曾因「产物还是 11.119」红过
4 项，重打后 **114 / 0**；`check_network` 在并发扫描里偶发 31.85 ms（上界 25 ms）超时，**单独重跑 22 / 0 绿**。

**两套号**：`APP_VERSION` = **V11.120**、`API_VERSION` 仍停在 **V11.118**（**第三十二次分开** —— 纯前端）。

### 🎨 V11.119 - 换图标：实心圆角方块 + 白四瓣（F-s）

**这是用户拍板的最后一版，项目收尾。** 起先是「方框 + 加粗线」的描边方案（B/B2），
量完 16px 之后被否掉了 —— 描边在 16px 只剩 **34%** 实心像素，任务栏里就是一个小环；
改成实心块（F）是 **90%**，一眼能认。用户选了 F，但又提了一条：方块显得太大、花瓣太小。
把方块从 240 缩到 **220**、四瓣从 0.78 放到 **0.92**（F-s），16px 蓝色占比从 **73% 降到 45%**。

| 指标（256 画布） | 改前（旧徽记） | F 原案 | **F-s（本版）** |
|---|---|---|---|
| 画布占比 | 四瓣 172（67%），无底 | 方块 240（88%） | **方块 220（86%）** |
| 四瓣 bbox | 172 | 134 | **158** |
| 竖切一刀的样子 | 蓝瓣 + 白点，四周透明 | 蓝底 + 小白花 + 蓝点 | **蓝底 + 大花 + 蓝点** |
| 16px 实心占比 | 39% | 90% | **72%** |
| 16px 蓝色占比 | 39% | 73%（方块显得空） | **45%** |

## 新增 `build/windows/make_icon.py`（318 行，零依赖）—— 一次生成四件

| 产物 | 谁在用 | 不换的后果 |
|---|---|---|
| `build/windows/app.ico`（7 帧） | PyInstaller / Inno Setup / MSIX | 装完还是旧图标 |
| `frontend/vue_latest/favicon.ico` | 网页页签 | 这是个**无窗口**启动器，任务栏显示的就是页签图标 |
| `frontend/vue_latest/img/engnet-icon.svg` | 页签（矢量） | 地址栏一个样、桌面另一个样 |
| `frontend/vue_latest/img/apple-touch-icon-180.png` | iOS 收藏 | — |

`gen_assets.py` 仍然负责 MSIX 那三张 PNG（`Square44x44Logo` / `Square150x150Logo` / `StoreLogo`），
它从 `app.ico` **逐像素现算**，所以换图标必须重跑它 —— `make_msix.py` 会 `check_all()` 拦下来。

**为什么不用 Pillow**：`gen_assets.py` 当初就是自己写 PNG/ICO 编解码，为的是打包脚本不带
「只在打包机上有的重依赖」。图标是长期资产，两年后改一个圆角得能拿任何一台装了 Python 的
机器重跑。所以圆角方块、四瓣、圆点全部用**扫描线填充 + 8 倍超采样**自己画，PNG 编码借
`gen_assets.encode_png`（同一份实现，两个工具出同样的字节）；`--check` 是**字节级**比对。

## 三个坑

1. **`ROOT = os.path.dirname(HERE)` 少了一层**。脚本在 `build/windows/`，目录上两级才是仓库根，
   少一层就把图标写进了 `build/frontend/vue_latest/`。而 `build/windows/app.ico` **看着是对的**
   —— 只抽查一个文件就会漏掉。删掉误写目录、改成两级后，四个产物才一起更新。
2. **缩放比例写成 `* ss` 而不是 `* k`**（`k = 超采样画布 / 256`）。256 帧恰好 `ss == k`，
   所以**最大的那一帧完全正确**，128 及以下全错 —— 花瓣撑满画布，整块变成纯白。
   这是「只在最大的那一帧验证」的经典自欺：看图只看大图，验收只看 256。
3. **`apple-touch-icon` 必须满版**（`inset=0, radius=0`）。iOS 会自己套一层圆角遮罩，
   图里再画圆角就是圆角套圆角，四个角露双层边。

## 守卫

- `tests/check_icon.py` **35 项**：§1 七帧规格（尺寸 / 32bpp / header 宽度）· §2 几何取样点
  （四角透明、方块边内侧蓝、中心白、右上瓣里的点是蓝、四个尖角没被裁掉）· §3 favicon 与
  app.ico **逐字节相同** · §4 SVG 的参数与 `make_icon` 的常数对得上（viewBox / 220 / 46 /
  四个旋转角 / 圆点坐标 / 缩放 0.490819 / 颜色取自 `MI.BLUE`）· §5 touch 满版 · §6 四个产物
  与几何同步 + MSIX 三张 PNG 逐像素一致 · §8 小尺寸可读性（16px 蓝 38%~55% / 实心 65%~80%）。
- `tests/_falsify_icon.py` **7 变异 7/7 HIT**：圆角 46→8 / 方块满版 / 四瓣放大 1.30 / 主色换绿 /
  少一帧 / **改常数但不重跑** / SVG 的 scale 写死 0.5。
- ⚠️ 这套守卫有一个**别的守卫没有的坑**：它读的是**磁盘上的产物**，不是源码。所以变异必须
  「改常数 → **重跑 make_icon.py** → 跑守卫」，三步缺一不可。第一次写的 D6 就是漏了中间一步，
  产物一个字节没变，守卫当然还是绿的 —— 那不叫 MISS，叫**变异没生效**。
- 判据仍是「rc≠0 **且** 输出里真有 `FAIL §`」。V11.116 那个「守卫自己崩了」的组合不算命中。

## 两套号与规模

`APP_VERSION` = **V11.119**，`API_VERSION` 仍停在 **V11.118**（**第三十一次分开**，自 V11.19 起
**第八十二次**）—— 本版只动 `frontend/vue_latest` 的静态资产与 `build/`、`tests/`，
`web_service/` 一行未改。

**规模**：116,002 → **116,325**（+323：tests **+320** / html **+3**）。
`build/windows/make_icon.py` **318 行不计入**（与 `build_app.py`、`make_msix.py` 一样属构建工具，
不在 `measure_code_size.py` 的口径里）。

---

### 🧽 V11.118 - 关系 target 出接口前清洗（`la-new:biologia<id:biology>` 这类不再画到图上）

**起因是 V11.115 留下的一个「另说」**：加第 4 环只把 48 个词里的 43 个放下，继续查才发现真瓶颈
不是环数，而是 `morphophonology` 这一类里有个 **212px** 的标签（`la-new:biologia<id:biology>`）
把整类挤成「每环 1 个」，其余 5 个 44~56px 的短词白溢。当时记了一句「数据本身有点脏，
值得单独查」—— 这一版把它查完了：**不是一条脏标签，是一整类。**

## 先量（`tests/measure_relation_labels.py`，判据直接调被测代码）

| 位置 | 行数 | 说明 |
|---|---|---|
| `relations` 全表 | 4,940,254 | — |
| `morphophonology` | **304,170** | target 是 Wiktionary 模板原文，不是给人看的 |
| └ 带 `<…>` 标记 | **13,729** | `-ly<id:adverbial>` 3,968 / `-er<id:agent noun>` 1,559 / `un-<id:negative>` 794 |
| └ 纯语法分隔符 | **15,922** | target 就是 `-` —— 提取时按 ` + ` 切模板，把分隔符切成了「词素」 |
| └ 带语言码前缀 | **14,222** | `la-new:` / `grc:` / `la-lat:` / `ine-pro:` |
| └ 整句英文释义 | **2,462** | `the mating call of a tokay gecko`（302px）、`verb-forming suffix` |
| 标签宽度 | P50 50px / **P99 164px** / max 314px / **>120px 14,524 条** | 按前端 `radialNodeWidth` 同一公式算 |

**为什么之前没修**：V11.54/55/56 在 **AI 上下文**那条路上把同一批脏数据量得很干净，并写了
`AIHelper._clean_morph_form` / `_normalize_morph_variants` / `_is_gloss_morph_form`
（`tests/measure_internal_markers.py`、`tests/measure_comma_forms.py` 的 F1/F2/F3 三桶）。
但**图谱这条路一直没接** —— `relations.target` 从表里出来直接成了节点标签。

## 改法：新增 `web_service/relation_label.py`（115 行），不写第二份判据

`display_label(rel_type, target)` 五刀，前四刀全部**调既有函数**：

1. 剥 `<…>` → `AIHelper._clean_morph_form`（嵌套模板从内往外循环剥，配不成对的 `<` 原样保留）；
2. 逗号串归一 → `AIHelper._normalize_morph_variants`（`bio-, life` → `bio-`、`-āx, -ācis` → `-āx/-ācis`；
   三个语言码那种 F3 桶返回 `None` → 整条剔）；
3. **去语言码前缀**（`la-new:biologia` → `biologia`）—— 这一刀是**只属于显示层的补充**：
   AI 上下文里 `la:` 是有用信息（告诉模型「这是拉丁语形式」），那边故意保留，所以两处判据分叉，
   注释里写死了**不许倒灌回去**；
4. 剥完没有字母数字（`-` / `+` / `~`）→ 剔（`_usable_morph_form`）；
5. 还是英文释义 → 剔（`_is_gloss_morph_form`，V11.55 那次抽两端各 12 + 中段 30 条人工核过、零误伤）。

**只对 `morphophonology` / `inflection` 生效**：其余关系类型的 target 本来就是词或短语，
拿形态判据去筛会误杀真关系（`evolutionary developmental biology` 含空格、`*pel- (fold)` 含括号）。
**不改库**：清洗只发生在出接口那一刻，`relations` 表一字未动；显示值与原文不同时多给
`target_raw`，谁要原文谁拿。

## 结果（同一套量测，改后）

| 指标 | 改前 | 改后 |
|---|---|---|
| biology 的 `morphophonology` | 10 行（含 `-`、`la-new`、`bio-, life`） | **7 条**（`biologia` / `bio-` / `-logy` / `bio` / `log` / `y` / `la-new`） |
| 该类别最宽标签 | **182px** | **68px** |
| 全表标签宽度 P99 | 164px | **98px** |
| 全表 >120px 的标签 | 14,524 条 | **424 条（−97%）** |
| 顶栏（biology 径向） | 画 48 ｜ 折 171（共 219） | 画 46 ｜ 折 169（共 215） |
| 径向画布 | 1,140 × 1,140 | **970 × 1,024** |
| 入场 zoom | 0.546 | **0.569** |

**必须说清楚代价**：`morphophonology` 只有脏行的词（全表 **10,113 / 167,678 = 6.03%**）会**整类消失** ——
它们的这一类原本就只挂着 `-` 或整句释义。界面上「折 N 个」会跟着降，不是静默丢词。

## 守卫

- `tests/check_relation_label.py` **42 项**：§1 剥标记与去前缀（11 条真库原文 + 3 条「非词素类不许动」）/
  §2 整条剔（占位符 6 条 + 释义 5 条 + 纯语言码串，反向再钉 3 条「真词素不许剔」）/
  §3 去重保序（biology 10 行 → 7 条）/ §4 接线（两条接口路径都调、都带 `target_raw`、只对词素类去重、
  前端没有第二份剥离逻辑）/ §5 幂等 + 不碰数据库 + 复用的是既有三个判据。
- `tests/_falsify_relation_label.py` **9 变异 9 命中**：不剥 `<…>`（12 项红）/ 不去前缀（7 项）/
  不剔占位符（6 项）/ 不剔释义（6 项）/ 不去重（2 项）/ 只清一条路径（1 项）/ 非词素类也清洗（2 项）/
  不幂等（15 项）/ 不带 `target_raw`（1 项）。判据是「rc≠0 **且** 输出里真有 FAIL」——
  V11.116 那个「rc=1 但 0 个 FAIL」的坑不再能算命中。

## 两套号与规模

`APP_VERSION` = `API_VERSION` = **V11.118**（**两套号重新合成一个** —— 本版动的是 `web_service/`，
`API_VERSION` 从 V11.97 直接跳到 V11.118；自 V11.19 起**第八十一次**）。

**规模**：115,318 → **116,002**（+684：`relation_label.py` **+115** / `web_api.py` **+44** /
tests **+525**）。

---

### 🔍 V11.117 - 径向模式：折叠 / 筛选不再抢走缩放（视口留在用户手上）

**缘起是一次讨论**。我原本提议「进径向自动收起左栏」或「每类降到 4 个」来解决「字太小」，
用户直接否了：**径向图本来就支持缩放，没必要动界面**。去量了之后 —— 用户是对的，我那两条都不成立：

| 量到的 | 值 |
|---|---|
| 图表面板 | **955 × 643**（窗口 1576×774） |
| 左侧栏宽度 | **591px** |
| 圆形布局 1,140² → 入场 zoom | **0.546** |

- **收起侧栏没用**：画布 955 → 约 1,546，但 zoom 仍是 **0.494** —— **高度才是瓶颈**
  （`(643-80)/1140`）。多给 591px 宽一点也换不来字号。这条建议撤回。
- 想读清要 zoom ≈ 1，此时可见 955×643 世界单位 ≈ 整图的 **47%** —— 一次读一半，
  这是地图式交互的正常代价，不是缺陷。

**但量的时候撞到一个真问题，恰好把「靠缩放看」这条路弄难受了**（CDP 真跑，不是推测）：

```
径向入场              zoom 0.546, pan (481, 314)
用户放大到 1.0 并拖到 (120, 70)
点一个类别方框折叠 →  zoom 0.589, pan 回中      ← 被打回全图
再点一次展开         →  zoom 0.546, pan (481, 314)
```

原因：`applyRadialLayout` 结尾**无条件** `ctx.cy.fit()`，而「折叠/展开类别」「改筛选」都走它。

**改法**（一个状态 + 一处判断）

- 新增 `radialFittedWord`：这一轮视口是**为哪个中心词** fit 的。
- `applyRadialLayout` 只在 `ctx.currentCenterWord !== radialFittedWord` 时 fit ——
  也就是「首次进入 / 换中心词」。折叠、展开、改筛选只重排坐标，**视口一个字节都不动**。
- `resetRadialHistory`（换词搜索）与关掉径向模式时把它清空，避免沿用上一轮的判断。

**修完实测（同一套 CDP 探针）**：

```
进入径向（fit）         zoom 0.546, pan (481, 314)
用户放大 1.0 + 平移     zoom 1,     pan (120, 70)
折叠「下位词」后        zoom 1,     pan (120, 70)   ← 保住了
再展开后                zoom 1,     pan (120, 70)
双击「actinobiology」换中心 → zoom 1.047, pan 回中   ← 该 fit 的照 fit（新图可能整个在屏幕外）
```

**守卫**

- `check_radial_graph.js` 64 → **76 项**：新增 §A7 九项行为（首次 fit 一次 / 折叠不 fit /
  zoom 与 pan 逐位不变 / 展开也不 fit / 改筛选也不 fit / 换中心必须 fit / 换词后重新 fit）
  + §B 三项结构（只在中心词变化时 fit、有 `radialFittedWord`、`resetRadialHistory` 会清空）。
  假 cytoscape 补了 `zoom()` / `pan()` 读写与 `fit()` 计数 —— 没有它们，「视口有没有被抢走」根本无从断言。
- `_falsify_radial.py` 24 → **25 变异 25 命中**：新增 C12「每次都 fit」，改回去立刻红。

**两套号**：`APP_VERSION` = **V11.117**、`API_VERSION` 仍停在 **V11.97**（**第三十次分开** —— 纯前端）。

**规模**：115,299 → **115,318**（+19：js **+12** / tests **+7**）。

---

### 🧹 V11.116 - 删掉两级径向布局与旧状态机（**567 行没人用的代码**）

**起由**：V11.115 之后，V11.110 那一整套「两级布局 + 交互状态机」已经**没有任何消费者** ——
但代码还在仓库里，下一个人一定会以为它还在生效。

**先量**（全仓 grep 引用数）：

| 符号 | graph-module.js | app.js | 两个页面 |
|---|---|---|---|
| `computeRadialLayout`（两级） | 0 | 0 | 0 |
| `radialSetGroups` / `radialToggleGroup` / `radialSetAllGroups` | 0 | 0 | 0 |
| `radialReroot` / `radialGoBack` / `radialBreadcrumb` / `canRadialGoBack` | 0 | 0 | 0 |
| `radialGroupItems` / `buildRadialSpecFromNodes` / `radialGroupOf` | 0 | 0 | 0 |

它们只在 `radial-state.js` **内部互相调用**。而这个项目从 V11.112 起走的是三级拓扑
（主图谱与原型页都自带轻量的历史快照），这套状态机是两级时代的产物。

**删了什么**

- `js/radial-state.js`（**439 行**）整份删除 → 抽出真正在用的 `js/radial-categories.js`（**124 行**：
  `radialNodeWidth` + `buildRadialCategories`）。文件更名不是洁癖：留一个叫「state」却没有任何状态的
  文件，是最容易误导人的那种残留。
- `js/radial-layout.js`：砍掉两级 `computeRadialLayout` + `RADIAL_DEFAULTS` + `radialRingRadius`
  （**363 → 197 行**），只留三级的 `computeRadialTreeLayout`。
- 两个页面的 `<script>` 改指 `radial-categories.js`。

**守卫跟着搬家（这一步最容易漏）**

- 删 `check_radial_state.js`、`check_radial_layout.js`、`_falsify_radial_layout.py`（它们测的东西没了）。
- 新增 `check_radial_categories.js`（**27 项**）：接住原 §11 的判据（一个类型一个类别 / 中文类别名 /
  每类 min(6, 词数) / folded 可查 / 画+折=总 / 跨类去重 / 折叠仍记账 / onlyTypes / 超上限报数 /
  排序确定 / 不改入参 / 估宽口径），并补一条**绝对数**断言（见下）。
- `_falsify_radial_state.py` → **`_falsify_radial.py`**：A 组改打新的类别整形，B/C/D 原样保留，
  合计 **24 变异 24 命中**。
- `check_radial_demo.js` / `check_radial_graph.js` 里写死的 `'radial-state.js'` 换成新文件名。

> **这次真踩到的**：改完先跑假绿，**24 个变异 17 个 MISS，rc=1 却没有 FAIL** —— 因为守卫
> `vm.runInContext` 加载一个已删除的文件，直接**崩了**。rc 非 0 + 没有 FAIL 这一个组合，
> 意思是「守卫没跑起来」，不是「守卫发现有问题」。两个守卫里的文件名是硬编码的字符串，
> 删文件时 grep 到它们靠的是**内容**而不是 import 关系 —— 教训：删/改文件名后，
> 除了 grep 源码，还要 grep **测试里写死的路径**。

> **判据教训**：「画 + 折 = 总词数」在**两边同时漏算**时仍然成立 —— 20 类里丢掉 6 类，
> 画和折都少 6，等式还是平的。变异 A3（丢类不报数）因此 MISS。补一条绝对数
> （`totalWords === 20 && folded === 6`）才红。**恒等式类判据必须再配一个绝对数**。

**两套号**：`APP_VERSION` = **V11.116**、`API_VERSION` 仍停在 **V11.97**（**第二十九次分开** —— 纯前端）。

**规模**：115,866 → **115,299**（**−567**：js **−481**（状态机 −439 + 两级布局 −166 + 新文件 +124）/ tests **−86**）。

---

### 🔵 V11.115 - 径向布局：加第 4 环 + 容量按各自宽度算 + 扇区按弧长需求分

**起因**：V11.114 的顶栏如实报了「画 34 / 折 185 / 另有 14 个放不下」，用户选「加第 4 环」。

**先量**（`/api/word/biology`，10 类 × 每类 6 = 48 个词）：

| 环数 | 落位 | 溢出 | 画布 |
|---|---|---|---|
| 3（V11.114） | 34 | 14 | 1,160px |
| 4 | 43 | 5 | 1,370px |
| 5 | 45 | 3 | 1,580px |

加环有用，但**加了也只到 43**。继续查，发现真正的原因不是环数：

- `morphophonology` 这一类里有个 **212px** 的标签（`la-new:biologia<id:biology>`，数据本身的问题，另说）；
- 老算法的容量是 `floor(弧长 / (最宽 + 间距) * …)` —— **按本类最宽的那个算每一格**。
  于是这一个怪物标签把整类的容量从 3 个/环拖到 **1 个/环**，其余 5 个 44~56px 的短标签白白被挤进 overflow。

**改法（四处，都是纯几何）**

1. **容量按每个叶子自己的宽度累加**：`usable = 弧长`，挨个摆，摆不下换外环。
   长标签只吃自己那份角度，不再连坐同类。
2. **扇区权重从「词数」改成「Σ(标签宽 + 间距)」**：同样 6 个词，`meronym` 最宽 68px、
   `hypernym` 最宽 212px，需要的角度差着 3 倍 —— 按词数分，短标签那类浪费角度、长标签那类挤爆。
3. **环数 3 → 4**（用户选的）。
4. **环距 120/105 → 100/80、`pad` 80 → 60**：原来按「标签可能两行高」留的余量，实测节点高 ~30px，
   120/105 白占了 40% 半径。收完之后**同样放下 48 个词**，画布从 1,370 收到 **1,140px**（省 17%）。

**结果**：**48 个词全部落位、0 溢出**，画布 1,140px。顶栏随之变成「画: 48 ｜ 折: 171」（48 + 171 = 219）。
最紧的一组相邻标签：弧长 103px / 需要 53px（余量 50px，确实不重叠）。

**守卫**

- `check_radial_tree.js` 20 → **24 项**，新增 §10「真实宽度形态」：
  48 个全落位 / 含 212px 超长标签的那一类也 6 个 / 同环同类相邻不重叠（用各自的宽度算）/ 画布 ≤ 1,500px。
  宽度表是 2026-10-23 从 `/api/word/biology` 实测的每类 6 个词的真实估宽 ——
  上面那组「短标签夹具」（44~74px）三环就全放下了，用它测不出这一版的任何一条。
- 假绿 23 → **26 变异 26 命中**，新增 D 组（打 `radial-layout.js` + `check_radial_tree.js`）：
  D1 环数退回 3 / D2 占位只算间距不算标签宽 / D3 扇区权重退回词数。

**遗留（不是 bug，是几何）**：1,140px 的图放进 ~700px 的图表面板约 0.55 倍，字要放大才看得清 ——
折叠左侧栏、或点工具栏的 ➕ 看细节。48 个 100~200px 宽的标签在 700×480 里本来就不可能同时读清。

**两套号**：`APP_VERSION` = **V11.115**、`API_VERSION` 仍停在 **V11.97**（**第二十八次分开** —— 纯前端）。

**规模**：115,813 → **115,866**（+53：js **+25** / tests **+28**）。

---

### 📊 V11.114 - 径向模式的顶栏统计（几类 / 画了几个 / 折了几个）

**问题**：`graphStats.radial` 从 V11.112 起就一直在写，但**没人读** —— 顶栏在径向模式下
还是显示标准图那三个数。实测（无头 Edge + CDP，搜 biology 再点「◉ 径向」）：

| 位置 | 显示 |
|---|---|
| 径向模式前（标准图 / 星形环） | 节点 21 ｜ 边 20 ｜ 深度 1 ｜ 另有 27 个放不下 |
| 径向模式后（改之前） | **没变** —— 还是 21 / 20 / 1 |
| 径向图真实结构 | 1 中心 + 10 方框 + 48 词（其中 34 落位、14 进 overflow） |

三个数在径向里不但**不对**，而且**没法读**：深度恒为 2（三级拓扑），节点数被「每类前 6」砍过。

**改法**

- 顶栏换口径：`类别: 10 ｜ 画: 34 个词 ｜ 折: 185 个 ｜每类只画前 6 个，点方框可折叠/展开`；
  超过 14 类上限时再补一句「另有 N 类未画」。
- **「画」= 真正落位的叶子数**（`res.leaves.length`），不是 `built.stats.drawn`
  （那是「进了类别的词数」）。差别就是环容量不够进 `overflow` 被藏起来的那批 ——
  biology 实测进 48、落 34，报 48 就是「数字和画面打架」，正是 V11.48 立下那条规矩要防的。
  于是 `画 + 折 = 总词数` 恒成立（219 = 34 + 185）。
- `nodes / edges / depth` 也按径向**实际画出来的**重写；`runLayout` **每一轮先 `radial = null`** ——
  布局可能因为「没数据 / 筛到一类不剩」退回标准图，那时顶栏还挂着上一轮的「类别: 10」就是纯假数字。

**顺手修一个真 bug**：径向的两类边没有 `relation` 字段 → `updateGraphStats` 从边上收不到类型
→ **多选面板的选项会被清空，而且再也勾不回来**（V11.104 立的那条规矩正是为这个）。
补上 `relation`，同时让 `updateGraphStats` 在径向模式下**跳过**重写清单 ——
径向图只画「留下的那几类」（还受 14 类上限），边集天然只是一个子集。

**守卫**

- `check_radial_graph.js` 39 → **64 项**：§A6 行为（radial 有值 / 画+折=总词数 / 顶栏节点数 ==
  画布真实节点数 / 折叠后数字跟着动 / 径向下不动类型清单、关掉后照旧重算 / 建不出来时清空）+
  §A6b **溢出场景**（14 类长标签 → 溢出 56，断言「画」== 画布上看得见的叶子）+ §B 结构/模板。
- 假绿 `_falsify_radial_state.py` 22 → **23 变异 23 命中**：新增 C7 统计算了不写 / C8 径向也重写清单 /
  C9 边丢 relation / C10 数字不跟画面 / C11「画」用进了类别的词数（不实的那一个）。

> **坑（第五次）：夹具又不像真实数据。** 溢出场景最初用 `hyp0` / `whole1` 这种 4~6 字符假标签，
> 按 `radialNodeWidth = max(44, 字符数*6+20)` 只有 44px，扇区塞得下 → 溢出 0，
> 「有没有溢出」这条根本测不到（`FAIL 溢出了 0 个词`）。换成 `photosynthesis` 这种真词长度
> （110px）才逼出 56 个溢出。**但凡是跟宽度/容量有关的断言，夹具的标签必须像真词。**

**全量扫抓到的连带红项（已修）**：`check_wordnet_field_map.py` §5 仍从 **app.js** 里
找那张中文名表（V11.113 已经把它搬到 `constants.js` 的 `RELATION_TYPE_NAMES`），于是解析出 0 条、
报「缺 21 个类型」—— **守卫指着已经不存在的字面量**。这类红项最容易被误读成「功能坏了」，
其实表是好的、守卫的位置错了。改成从 `constants.js` 解析，并顺手加一条
「app.js 里不许再出现 `var names = {`」（防止第二份表回来）。证明它会红：
① 删掉表里的 `also_see` → 报缺 `['also_see']`；② 往 app.js 塞一份 `var names = { a: '1' }` → 报「又出现一份」。
两处都当场还原。

**实测约束（本版没动，留给你拍板）**：每类 6 个在 biology 上落不下 —— 48 个只落位 34。
扇区按**可见词数加权**，10 类各约 30°；r=290 / 395 / 500 三环的弧长分别只放得下 1~3 个宽标签，
所以「每类 6 个」实际上每类只看得见 3~4 个。三个选项：
① 加第 4 环（画布 1,160 → 1,370px，标签更小）；② 每类降到 4 个；③ 维持现状（顶栏如实报数）。

**两套号**：`APP_VERSION` = **V11.114**、`API_VERSION` 仍停在 **V11.97**（**第二十七次分开** —— 纯前端）。

**规模**：115,721 → **115,813**（+92：tests **+52**（径向守卫 39→64 项、假绿 5 个新变异、`check_wordnet_field_map` 搬家）/ js **+29** / html **+11**）。

---

### 🩹 V11.113 - 修免责弹窗「最后两段看不见」+ 原型页改成三级 + 关系类别名收成一份

**一、免责声明弹窗**（用户反馈的「小问题」）

先量再改：用无头 Edge + CDP 量真实布局（1366×768）——`.consent-body` **clientHeight 427 / scrollHeight 944**。

- 也就是说：正文 8 段里，**「7. 内容仅供参考」「8. 免责与条款变更」整段在折叠线以下**，
  可见区的最后一行还是**半句话**（「…也能完整使用查词、词」），只有一条 10px 的浅灰滚动条暗示「还有东西」。
  用户第一眼会以为条款只写到第 6 条就没了 —— 而那两段恰恰是免责声明最要紧的部分。
- 功能本身没问题：CDP 实测点勾选框 → 「进入」可点 → 点击后遮罩消失、`consent.json` 真的写入
  （`accepted_at: 2026-10-23T14:42:16`）。所以这**不是**「按钮点不动」，是「看不见还剩多少」。

改法（三件，都很小）：

- 正文外包一层 `.consent-bodywrap`（`position: relative` + `flex: 1` + **`min-height: 0`**）。
  `min-height: 0` 是修 flexbox 的老毛病：列向 flex 子项的 `min-height` 默认是 `auto`，
  `flex: 1` 不会把它压到内容以下，父级 `max-height` 就形同虚设。
- 底部加「⌄ 下面还有条款，可继续向下滚动（共 {{ N }} 段）」提示条：绝对定位在**可视区**底部
  （放进滚动容器里会跟着内容滚走），滚到底自动消失。段数取自 `consentSections.length`，不写死。
- 滚动条改成看得见的（`scrollbar-width: thin` + `::-webkit-scrollbar` 10px 与配色）。

判据是一个纯函数 `consentIsAtBottom(scrollTop, clientHeight, scrollHeight, slack)`：
不用滚 → 到底；差 1~4px（浏览器取整）→ 到底；参数不合法 → 到底（**宁可不提示，也不显示一条假提示**）。

**二、径向原型页改成三级**（上一版留的尾巴）

`radial-demo.html` 原来还是**两级**（中心直连词）—— 上一版只把主图谱改对了，原型页没动，等于仓库里
留着一份「错的示例」。本版重写：与主图谱**同一套纯函数**（`buildRadialCategories` + `computeRadialTreeLayout`），
点方框折叠、点词换中心、`← 返回`/Esc 出栈（数据在历史里，不重新请求）。

**三、关系类别中文名收成一份**

那张 `relation_type → 中文名` 的表原来写在 `app.js` 的 `relationTypeName()` 里，原型页用不到，
复制一份就是「两处映射表」（与「版本号只能有一处」同一个道理）。搬到 `constants.js` 的
`RELATION_TYPE_NAMES`，`app.js` 只做查表 + 兜底。

**守卫**

- `check_consent_gate.js` 加 §11（**17 项**，总 47）：纯函数四个边界 + `onConsentScroll` 真的改状态 +
  「弹窗出现时先假定下面还有」+ 模板/样式的接线（`@scroll`、`.consent-more`、`.consent-bodywrap`、段数不写死）。
  一次性证明它会红：把 `consentIsAtBottom` 改成恒 `true` → §11.4 / §11.7 / §11.10 / §11.11 四条当场红。
- `check_radial_demo.js` **重写为 29 项**：假 cytoscape 改成有状态的（`add()` 真入表、`remove()` 真清空），
  于是能断言原型页的拓扑 ——「中心发出的 10 条边全部连到方框」「叶子边源端点全部是方框」
  「没有任何中心→词的边」，另含折叠、换中心、返回不请求、Esc、换词清历史。
- `_falsify_radial_state.py` 的 B 组 5 个变异跟着原型页重写（**18 变异 18 命中**）。

**规模**：115,621 → **115,721**（+100：js **+39** / css **+52** / html **+20** / tests **−5**，原型页重写净 −11）。

**两套号**：`APP_VERSION` = **V11.113**、`API_VERSION` 仍停在 **V11.97**（**第二十六次分开** —— 纯前端）。

---

### 🔧 V11.112 - 径向语义网：按需求重做拓扑 —— **三级**（中心 → 类别方框 → 扇形）

**为什么重做**：V11.111 做的是**两级** —— 中心词直连具体词，类别用的是 5 个语义组。
用户拿需求逐条比对后指出：要的是「中心词 → 类别方框（写明关系类别名，如 同义词 / 反义词 / 上下位词）
→ 扇形分叉的具体词」，并且明确写了「**不要让同类词直接连到中心词**」。两条都不符合，所以这一版把拓扑改对。

**量过的数**（真实词库 `/api/word/<w>`）

| 词 | 关系类型 | 条目 | 去重词数 | 最大一类 |
|---|---|---|---|---|
| biology | 10 | 275 | 219 | hyponym 83 |
| run | 11 | 582 | 521 | hyponym 157 |
| take | 12 | 909 | 805 | hyponym 342 |
| light | 18 | 1066 | 939 | derivation 417 |

→ 18 类 × 每类 6 个 = 108 个叶子，不分片根本排不下 → **每类必须封顶**（用户定 6 个）。

**改法**

- 新增纯函数 `computeRadialTreeLayout`（`radial-layout.js`）：扇区按**可见词数**加权，
  每类保底 `minSectorDeg`（12°，8° 时 44px 的方框要半径 315px 才塞得下，整图被撑到 1700px）；
  方框落在**自己扇区中线**、半径 `hubRadius`（取「所有方框排一圈」与「单个方框不超出自己扇区」的较大者）；
  叶子从 `hubRadius + hubRingStep` 起按弧长容量往外套环，放不下进 overflow。
  两级版 `computeRadialLayout` 原样留着（原型页还在用）。
- 新增 `buildRadialCategories`（`radial-state.js`）：**按关系类型**分类（不是 5 组），
  类别名由调用方注入 `relationTypeName`（纯函数不去读 app.js 的映射表），每类前 6、
  跨类去重、折叠状态可传、超 14 类只取最大的并报 `droppedTypes`。
- `graph-module.js`：径向模式**自己建一套元素**（中心 + 方框 + 词 + 两类边），退出时
  `renderGraph(word, lastGraphData)` 重建标准图 —— 标准建图逻辑一行没改。
  方框 id 前缀 `__hub__`；单击方框 = 折叠该类（方框留着、标 `+N`）；双击方框**不再**当中心（挡住）；
  筛选（多选面板 / 侧栏 chip）在径向模式下 = 只看这几类，并**重排**（不重排的话扇区中间留空档）。
- `style.css` 不含新东西；样式都在 `initGraph` 的 cytoscape 样式表里：
  `node[kind="hub"]` 白描边方框 + 白字，`edge[kind="hubedge"]` 粗、`edge[kind="leafedge"]` 细。

**几何实测**（biology 形态：10 类 × 每类 6）：hubRadius **170px**、画布 **1160px**、最外环 500px。

**不做力导向**（需求第 5 条后半句）：力会把「同类聚成扇形」这个性质揉掉（V11.99 的老教训）。
重叠靠「按弧长算容量 + 往外套环」解决，可复算、可断言。

**性能**（需求第 6 条）：元素数 = 1 + 类数 + 每类 × 6 ≤ 1 + 14 + 84；几何 O(n) 无迭代；
切模式不查库；缩放平移是 cytoscape 的渲染变换，不触发重新布局。

**守卫**

- `check_radial_tree.js`（新）**20 项**：纯几何 —— 方框在扇区中线 / 叶子在自己类别扇区且不压方框 /
  折叠类别仍有方框 / 每类扇区够放方框 / 扇区扫满 2π / 不丢节点 / 确定性 / 半径尺度。
- `check_radial_graph.js` **重写为 39 项**：假 cy 改成**有状态**的（`add()` 真入表、`remove()` 真清空），
  于是能断言拓扑本身 ——「中心发出的 10 条边**全部**连到方框」「叶子边源端点**全部**是方框」
  「没有任何中心→词的边」。另含折叠、筛选、溢出藏起来、以及 §B 的结构断言。
- `check_radial_state.js` 加 §11（**64 项**）：按类型造类别 / 每类前 6 / folded 可查 / 跨类去重 / 折叠 / onlyTypes。
- `_falsify_radial_state.py`：**7 + 5 + 6 = 18 变异 18 命中**（新增 C2「退回两级拓扑」）。

> **三个坑（都写进注释了）**
> ① 夹具三次不像真实数据：先用 110px 固定宽度、再用 `key+序号` 当标签（19 字符 = 134px），
> 于是「51 个放不下」是夹具造的假象。**跟宽度有关的断言，夹具的 label 必须像真词。**
> ② `radialGroupOf` 那条 5 组老路径还在文件里（原型页在用），所以结构断言要**限定在函数体范围**内判；
> 整文件判「没有它」等于要求顺手删旧代码 —— 那不是这一版的事。
> ③ 溢出节点建了元素却没定位 → 全叠在圆心。补 `overflow.forEach(display:none)` 才修好，
> 而这条**守卫一开始没覆盖**（§A 夹具里 48 个刚好都放得下）→ 补了结构断言 + C3 变异来钉。

**两套号**：`APP_VERSION` = **V11.112**、`API_VERSION` 仍停在 **V11.97**（**第二十五次分开** —— 纯前端）。

**规模**：115,202 → **115,621**（+419：前端 js **+413** / tests **+4** / html **+2**）。

---

### 🎯 V11.111 - 径向语义网：第 3 步「接进主图谱」（一个开关，复用同一份数据）

**要做的**：把第 2 步的状态机搬进主图谱 —— 同一个画布、同一份关系数据，切模式不重新查库。

**做法**（关键决定：**不新建渲染器**）

- 主图谱的画布已经有一整套东西（同形归一、深度、多选筛选、悬停卡片、导出），
  另起一套径向渲染 = 这些都白做一遍，而且两套图会慢慢分叉。
- 所以径向模式做成**一个布局分支**：`applyRadialLayout()` 把**画布上已有的节点**重新摆成
  「中心 + 扇区」，元素一个都不重建。
- 分组与几何都复用第 1、2 步的纯函数：`buildRadialSpecFromNodes`（本版新增）+ `computeRadialLayout`。

**新增 / 改动**

- `radial-state.js`
  - 抽出 `radialGroupItems()` —— 「归类 / 跨组去重 / 每组截断」的**唯一**实现。
    `radialSetGroups`（原型页，数据来自 `relations_flat`）与 `buildRadialSpecFromNodes`
    （主图谱，数据来自已有节点）都走它；两处各写一份 = 迟早分叉。
  - **不给上限就不截断**（`cap = Infinity`）：主图谱的容量该由**几何**决定 ——
    放不下会进 `overflow`，再由调用方藏起来并报数（模板里本来就有 `ringHidden` 那条显示）。
    拿「每组前 8 个」当默认会让主图谱**静默丢掉**第 9 个以后的词。
- `graph-module.js`：`applyRadialLayout` / `toggleRadialMode` / `setRadialCenter` / `radialBack` /
  `resetRadialHistory`。`runLayout` 里径向分支排在**星形环之前**、且在 **display 复位之后**；
  双击在径向模式下 = 换中心（不再展开）；`renderGraph` 记住 `lastGraphData` 供返回时用。
- `app.js`：`radialMode` / `radialCanGoBack` / `radialCrumb` 三个 ref；换词时 `resetRadialHistory()`
  —— 不清的话「返回」会把你退回**上一个搜索词**，看起来像搜索没生效。
- `index.html` / `style.css`：工具栏「◉ 径向」+「← 上一级」+ 面包屑；节点信息框加
  「◉ 以它为中心」（双击之外的第二条路，不用猜）。

**判据（都是能红的）**

- 「看得见」才算：`display:none` 与 `hidden` 类的节点**不许占角度** ——
  占了角度却看不见，扇区里就会出现没人能解释的空档。
- 放不下的**藏起来并报数**（`ringHidden`），绝不留在原位扮成「已经画上了」。
- 换中心：**先压历史再重画**（顺序反了「返回」就丢当前这一级）；返回**不重新请求**（数据在快照里）。
- 连点两个节点用 `reqToken` 作废先发后到的响应。

**守卫**

- `check_radial_graph.js` **33 项**：§A 行为层 —— 假 ctx + 假 cytoscape **真跑** `createGraphModule(ctx)`，
  断言「中心在原点 / 落位与布局输出逐位一致 / 关掉的节点不占角度 / 放不下的藏起来且数对得上 /
  关模式清历史」；§B 结构层 —— 分支顺序、双击分支、压栈顺序、返回不请求、跳过隐藏节点、模板按钮齐全。
- `check_radial_state.js` 加 §10（**51 项**）：从「已画出的节点」造径向输入。
- `_falsify_radial_state.py`：**7 + 5 + 6 = 18 变异 18 命中**（A 状态机 / B 原型页接线 / C 主图谱接线）。

> **顺手修了一条「把格式化当性质」的守卫**：无头 §31.4 原来要求「复位那两行 + 空行 + `var hubId`」
> **紧挨着**，中间插一个布局分支就打碎 —— 等于用守卫禁止 `runLayout` 长脑子。改成判**顺序**：
> 复位必须在任何布局分支之前。

> **一处判据当场被自己打脸**：§B 最初写「`setRadialCenter` 出现在 `expandNode` 之前」，
> 假绿变异把分支条件改成 `if (false)` 之后**仍然绿**（两行字都还在、顺序也没变）。
> 改成判「`expandNode` 之前那一段里必须出现 `radialMode.value`」，C5 才红。
> 又一次印证：**判据只判形状不判语义，就等于没判**。

**两套号**：`APP_VERSION` = **V11.111**、`API_VERSION` 仍停在 **V11.97**（**第二十四次分开** —— 纯前端）。

**规模**：114,883 → **115,202**（+319：js **+206** / tests **+54** / html **+30** / css **+29**）。

---

### 🕸️ V11.110 - 径向语义网：第 2 步「re-root + 折叠 + 历史栈」（只做状态机）

**要做**（用户四条需求里的第 2、3 条）：点任意节点变成**新中心**、展开它自己的关系词；
逐级展开/折叠；能返回上一级。

**本版只做「交互语义」，不接主图谱**：新增纯函数状态机 `js/radial-state.js`，
把「谁是中心 / 哪些组折叠 / 返回到哪」做成一个普通对象 `{root, groups, history}`；
`radial-demo.html` 从「只读原型」变成可点（第 1 步的几何一行没改）。

**为什么单独一个纯函数文件**：这类逻辑最容易写进 `cy.on('tap', ...)` 里，状态藏在图里，
无头跑不了、只能手点。做成 `state -> newState` 之后，「点三级退两级回到哪」「返回时折叠状态还在不在」
「反复换中心会不会把栈撑爆」都能在 Node 里断言。

**新增**

- `frontend/vue_latest/js/radial-state.js`：**264 行，纯函数**（不碰 cytoscape / DOM / fetch）。
  `createRadialState` / `radialSetGroups` / `radialToggleGroup` / `radialSetAllGroups` /
  `radialReroot` / `radialGoBack` / `radialVisibleNodes` / `radialLayoutSpec` /
  `radialHiddenSummary` / `radialBreadcrumb` / `canRadialGoBack` / `radialNodeWidth`。
  五条口径：① 每个操作都返回**新 state**，入参一个字节都不改；② 未知关系类型落 `related`，**不丢**；
  ③ 截断（每组前 8）必须**可查** —— `folded` 记数、界面写「另有 N 个」；
  ④ 历史**封顶 30 条**、超了丢**最旧**的；⑤ 点的是当前中心 → 原样返回（**不重复压栈**，
  否则「返回」按下去像没反应）。
- `radial-demo.html` 可交互：点节点 = 设为中心；点图例 chip = 折叠/展开整组；
  `← 返回` 与 `Esc` = 出栈（**数据在历史快照里，不重新请求**）；面包屑 + 「另有 N 个未画」显式写出来。
  连点两个节点时用 `reqToken` **作废先发后到的响应**（否则慢的那个会把新中心覆盖掉）。

**守卫**：两层。`check_radial_state.js`（真跑 `constants.js` + `utils.js` + `radial-state.js`，不 mock `typeGroup`）**9 节 42 项**（含一条「任何操作产出的 state 字段集合必须与新建一致」）；`check_radial_demo.js` **7 节 22 项** —— 把 `radial-demo.html` 的内联脚本用假 DOM + 假 cytoscape + 假 fetch **真跑一遍**，断言「首屏画出中心词 / 点节点换中心 / 返回不重新请求 / Esc 也返回 / 全折叠后叶子为 0」；`_falsify_radial_state.py` **7 + 5 = 12 变异 12 命中**（A 组打状态机、B 组打页面接线）。

> **为什么要再加一层页面守卫**：状态机 41 项全绿**不代表点得动** —— V11.97 就吃过「模块全对、接线漏一步、界面静默没变化」。底下的假 DOM 那层把 `cy.on('tap','node')` 的处理器抓出来真调一次，接线断了立刻红（B1 变异证明）。

**规模**：114,362 → **114,883**（+521：`radial-state.js` **+265** / `_falsify_radial_state.py` **+165** / `radial-demo.html` **+91**；两个 `check_radial_*.js` 在行数口径外）。

> **一次「锚点选错 = 白测」**：变异 B 最初打在 `radialGroupOf` 的兜底 `return 'related'` 上 → **MISS**。
> 因为 `typeGroup` 自己就把未知类型兜底成 `related`，那行对这类输入**根本走不到**。
> 改成打在「组装组」那一步（整组 `related` 不组装）才红。变异要落在**真的会执行的路径**上。

**两套号**：`APP_VERSION` = **V11.110**、`API_VERSION` 仍停在 **V11.97**（**第二十三次分开** —— 纯前端）。

**下一步（第 3 步）**：把这个状态机接进主图谱 —— 加一个「径向模式」开关，
主图谱的画布与径向视图共用同一份关系数据，切模式不重新查库。

---

### 🎯 V11.108 - 径向语义网：第 1 步「纯几何布局 + 只读原型」（未接进主图谱）

**要做的**（用户提的需求）：中心词在圆心，关系词按语义类别聚成扇区；点任意节点变成**新中心**、
展开它自己的关系词；支持逐级展开/折叠、缩放平移；径向树布局为主。

**本版只做第 1 步**：把布局做成**纯几何函数**并加断言，另给一个只读原型页看效果。
**没动现有图谱**（那套刚验收过），也没做 re-root 交互。

**新增**

- `frontend/vue_latest/js/radial-layout.js`：`computeRadialLayout(spec)` —— 不碰 cytoscape、不读 DOM。
  组的角区间按节点数加权；组内先铺第 1 环，铺不下往第 2、3 环（**同扇区、同心**）；
  每环容量 = 该环扇区弧长 / (最宽节点 + 间距) × 0.92（弦长 < 弧长，留 8% 余量）；
  **半径按节点数自适应**（固定 190px 时 15 个 110px 宽的词根本放不下：周长 1194px 只够 9 个）；
  放不下的进 `overflow`，**绝不静默丢弃**。
- `frontend/vue_latest/radial-demo.html`：只读原型（每组取前 8 个、两环、可缩放拖拽），
  数据直接取 `/api/word/<w>` 的 `relations_flat`，颜色/类别复用 `typeGroup` + `NODE_GROUP_COLORS`。

**量过的数**（真实 biology，219 个关系词去重）

| 字号 | 输入 | 放得下 | 说明 |
|---|---|---|---|
| 当前（charW=10） | 200 | **26** | 宽标签吃掉角度，3 环也放不下 |
| 紧凑（charW=6，11px） | 140 | **52** | 原型采用；每组只取前 8 个 → 32 个节点 |

**结论（写进设计约束）**：径向视图必须**按「每组前 N 个」收口**；想一次铺 150+ 个宽标签是不可能的
（不是性能问题，是角度不够）。单环 ≤ 40、可见总数 ≤ 300 的硬限写进了布局函数。

> 顺带被无头抓到一次「孤儿模块」：`js/` 下的文件必须被 `index.html` 加载，否则「新模块静默不生效」。
> 已在 `index.html` 里挂上 `<script src="js/radial-layout.js"></script>`（第 2 步接线本来就要用）。

**守卫**：`tests/check_radial_layout.js` **8 节 12 项**（扇区归属 / 半径=环半径 / 组间连续且扫满 2π /
同环弦长放得下 / 确定性 / 溢出不丢 / 独苗居中 / 环半径递增）+ `tests/_falsify_radial_layout.py`
**4 变异 4 命中**（角度不受扇区约束 / 溢出静默丢 / 半径不看环 / 掺随机）。

**两套号**：`APP_VERSION` = **V11.108**、`API_VERSION` 仍停在 **V11.97**（**第二十一次分开** —— 纯前端）。

---

### 🫥 V11.107 - 筛选后「没勾选的类型」节点必须真的从图上消失

**现象**（用户截图）：面板显示「已选 3 / 8」，可图里**没勾选的类型**对应的节点还在 ——
只是它们连着的边没了，节点孤零零挂着。

**根因**：节点隐藏的判据是「**没有任何可见边**才藏」。于是一个「类型没勾选、但还连着一条
已选类型的边」的节点就被留了下来。用户看到的就是「取消勾选一类，它的节点没走」。

**改法**（纯前端）：多选筛选与旧的单选筛选**统一**改成按节点自己的 `type` 判 ——
不在选中列表里就 `addClass('hidden')`（中心词例外）；删掉「有可见边就留着」的例外。
节点一藏，端点边也不渲染，图里只剩勾选的类型。

**守卫**：`check_graph_filter.py` 新增 **§7（2 项）** → 共 **30 项**（含反向断言
「`hasVisibleEdge` 已彻底消失」）；`_falsify_graph_filter.py` **7 变异 7 命中**
（新增「节点退回有边就留」）。

**两套号**：`APP_VERSION` = **V11.107**、`API_VERSION` 仍停在 **V11.97**（**第二十次分开** —— 纯前端）。

---

### 🎚️ V11.106 - 多选筛选的勾选语义修正：勾上=显示、取消=隐藏

**现象**（用户指出）：面板一打开**全是 ☑**，可这时「取消勾选某类」并没有把它藏掉 ——
反而变成「只显示这一类」，其余类型全消失。**想隐藏一项，结果只剩这一项。**

**根因**：`selectedRelationTypes` 初值是空数组，而 `isRelationSelected` 把「空」当成「全选」显示成 ☑；
`toggleRelationFilter` 又直接把这一项 `push` 进去 → 从「空（=全显示）」跳成「只有这一项」。
**「空」同时表示「全显示」和「一个都没选」，两条语义撞在一起。**

**改法**（纯前端）：新增 `filterActive` 把两种状态分开：

- `filterActive = false`（没筛过）→ 全显示、面板全勾；
- **第一次改筛选时先 `materializeFilter()`**，把「全显示」物化成显式列表，再对该项取反
  → 取消勾选就是**真的隐藏这一项**，其余保持；
- `filterActive = true` 且列表为空 → **全隐藏**（不再是「空=全显示」）；点「全选」恢复；
- 换词时复位 `filterActive = false`（新词从全显示开始）；
- 徽标/提示按 `filterActive` 区分：`(n/m)` / 「当前显示全部关系类型」/「已全部隐藏 —— 点『全选』恢复」。

**守卫**：`check_graph_filter.py` 新增 **§6（8 项）**：`filterActive` 存在、`isRelationSelected` 不再用
`length===0`、有 `materializeFilter`、toggle 先物化再取反、`applyMultiRelationFilter` 按 `filterActive` 早退、
换词复位、模板徽标/文案 —— 加上前 5 节共 **28 项**；`_falsify_graph_filter.py` **6 变异 6 命中**
（新增「语义退回空=全显示」「去掉物化调用」两条）。

**两套号**：`APP_VERSION` = **V11.106**、`API_VERSION` 仍停在 **V11.97**（**第十九次分开** —— 纯前端）。

---

### 🎨 V11.105 - 关系列表侧栏也用 5 组色（与画布一致）

**现象**：词条页「关系」侧栏的标签/标题/词条底纹还是旧的逐类色（「下位词」紫），
而画布上它属于「语义」组、是蓝的 —— **同一类型，两个颜色**。

**改法**（纯前端，一行）：`getRelationColor()` 改走 `typeGroup()` + `NODE_GROUP_COLORS`，
逐类 `NODE_COLORS` 只作兜底。侧栏三处（类型标签边框/底纹、展开列表标题、词条 chip）共用它 →
**一处改、三处生效**。

**守卫**：`check_graph_legend.js` 新增 §7 两项（`getRelationColor` 走组色、逐类色只作兜底）
+ `_falsify_graph_legend.py` 增一条变异（侧栏退回逐类色）→ **5 变异 5 命中**。

**两套号**：`APP_VERSION` = **V11.105**、`API_VERSION` 仍停在 **V11.97**（**第十八次分开** —— 纯前端）。

---

### 🔍 V11.104 - 图谱「多选筛选」的类型清单不再手抄（B 方案：列全真实类型 + 按 5 组分组）

**现象**（用户截图）：面板列 15 个类型，可有些类型怎么都筛不到；色点还是旧的逐类色
（「下位词」紫），和画布（语义组蓝）对不上。

**量过的数**（全库 `relations` **4,940,254 行 / 21 种类型**）：

| 项 | 数 |
|---|---|
| 库里真实类型 | **21 种** |
| 旧面板能选的**真实**类型 | **只有 7 种**（另 8 种是库里不存在的幽灵：root / prefix / suffix / morpheme / affix / morph / part / etymology） |
| **选不到的行数** | **2,145,791 = 43.4%** |

最要命：**全库最大的 `etymology_relation`（1,530,274 行 = 31%）不在面板里** —— 勾任何类型都会把
整条词源链藏掉，而且勾不回来。biology 实例：10 种里 3 种选不到（`meronym` 62 / `etymology_relation` 20 /
`morphophonology` 10 = **92/275 = 33%**）。

**改法**（纯前端）：面板清单**从当前图现算**（`cy.edges` 的 `relation` 去重 → `graphRelationTypes`），
按 `typeGroup` 的 5 组分组（组标题带组色 + 该组类型数，点组标题 = 整组全选 / 全不选）；
`全选` = 图上全部真实类型（不再手抄 15 条）；色点改用 `NODE_GROUP_COLORS`，与画布同源。

**守卫**：`tests/check_graph_filter.py`（5 节：库↔前端映射 / 模板按组 / 接线从 cy.edges 现算 /
旧硬编码消失 / app.js ref + computed）+ `tests/_falsify_graph_filter.py` **4 变异 4 命中**。

**两套号**：`APP_VERSION` = **V11.104**、`API_VERSION` 仍停在 **V11.97**（**第十七次分开** —— 纯前端）。

---

### 🎯 V11.103 - 中心词在全图模式下没被标成 `center`（真 bug）

**现象**：全图模式走 `/full_network`，API 给的中心节点是 `{type:'word', is_center:true}`。
前端直接 `extractRelationType(n)` 拿到 `'word'`，于是：

- 中心词按「其他/灰」上色，**不是红的**（V11.99 把中心词定为红色，这里被绕过了）；
- 悬停卡片 / 节点信息框的「关系类型」显示英文 `word`。

**改法**（纯前端，两处）：

- 全图加载处：`var nType = (n && n.is_center) ? 'center' : extractRelationType(n);`
- `relationTypeName()` 补 `center: '中心词'`（此前缺这个 key，回退成英文）。

**守卫**：`tests/check_graph_center.js`（5 项：全图接线 / 中文名表 / 真跑 utils 取到红色 `#e24b4a` /
`typeGroup('center') === 'center'`）+ `tests/_falsify_graph_center.py` **3 变异 3 命中**。

> ⚠️ 顺带记一个坑：本守卫**不剥注释** —— app.js 里有字符串含 `/*`，朴素的正则剥注释会把
> 后面几十 KB 全吃掉（实测 stripped 63KB vs raw 112KB），断言随即假红。真正的兜底由假绿检验提供。

**两套号**：`APP_VERSION` = **V11.103**、`API_VERSION` 仍停在 **V11.97**（**第十六次分开** —— 纯前端）。

---

### 🗂️ V11.102 - 图谱悬停卡片：从「一行字」到结构化信息卡（呈现优化第五刀 E）

**现象**：悬停提示只有一句「关系类型: 词源关系」（或三行纯文本），挡着节点、信息量极低，
而且它不告诉你「这个词是什么、第几层、有哪些写法」。

**改法**（纯前端）：

- 悬停提示从 `textContent` 三行纯文本 → **结构化卡片**（`innerHTML`）：词形（大号）、
  关系类型 + **组色圆点**（与 V11.99 的 5 组颜色一致）、`第 N 层 · 单击看释义`，
  有 `variants` 时再列一行「写法：A / B」（接 V11.101 的同形归一）。
- **XSS 是这条改动唯一的事故面**：词形来自词库，可能含 `< > & " '`，卡片用 `innerHTML`
  渲染 → 新增 `escapeHtml`，五个字符全覆盖。

**守卫**：`tests/check_graph_tip.js`（vm 真跑 `buildHoverTipHtml`，15 项）：
节点卡片字段 / 变体列出 / **恶意词形 `<script>` 必须被转义** / 边卡片组色 / 接线 +
`tests/_falsify_graph_tip.py` **4 变异 4 命中**（不转义 / 摘色点 / 摘层级 / 不列变体）。

**两套号**：`APP_VERSION` = **V11.102**、`API_VERSION` 仍停在 **V11.97**（**第十五次分开** —— 纯前端）。

---

### 🔗 V11.101 - 图谱「同形归一」：同一个词形的不同写法并成一个节点（呈现优化第四刀 D）

**现象**：截图里 `-logy / -logia / -λογία / λόγια`、`βίος / βῐ́ος / bios`、`ion / ἰόν / ἴων`
这些**同一个词形的不同写法**各占一个节点，画面里全是重复。

**量过的数**（真库，`query_full_network` depth=2）：exact / NFKC 归一**一个都合并不了**；
「去附标 + 希腊转写」才真正合并 —— biology 159 → **149（省 10）**、dictionary 127 → **124（省 3）**。

**改法**（`utils.js` 的 `variantKey` + `addGraphNode`/`addGraphEdge` 收口）：

- 归一键 = NFD 拆附标 → 去所有组合记号 → 小写 → 希腊字母转拉丁（`λόγος`→`logos`）。
- **只抹平书写的差异，不做语言学判断**：`*` 前缀（重建形）与 `-` 前缀（词缀）保留，
  所以 `*lógos` **不会**并进 `λόγος`；`-logy` 与 `-logia`（不同语言的不同词形）**不硬合**
  —— 数据里没有「同一词源 id」，硬合就是编事实。
- 合并后标签带角标（`-λογία +1`），原始写法收进 `variants` 供后续卡片用；边跟着规范节点走，
  合并产生的自环不画。

**守卫**：`tests/check_graph_variants.js`（vm 真跑 `variantKey`，18 项：7 组「该合必须合」+
6 组「不该合一条都不许合」+ 5 条接线）+ `tests/_falsify_graph_variants.py` **4 变异 4 命中**。

**两套号**：`APP_VERSION` = **V11.101**、`API_VERSION` 仍停在 **V11.97**（**第十四次分开** —— 纯前端）。

---

### 🧭 V11.100 - 图谱分层布局：depth 当「时间轴」（呈现优化第三刀 C）

**现象**：接 V11.98（深度收口）+ V11.99（颜色收敛）。图还是读不出方向 —— 词源边方向是
「现代 → 祖先」（depth 越大越老），但力导向（cose）把这条方向揉掉了，「谁来自谁」只能靠猜。

**改法**（纯前端）：非星形图从 cose 换成**确定性分层布局** `computeLayeredLayout`（纯几何，
与 `computeRingLayout` 同款、可无头复算）：

- 每个 depth 一列；**左 = 老（depth 大，PIE 重建形）、右 = 新（depth 0，中心词）** —— 时间轴一眼可见。
- 同列节点垂直堆叠、居中；列宽取该列最宽节点，相邻列留 `layerColGap`。
- 不用 cytoscape 自带 `breadthfirst`：那是黑盒、无头测不了「列对不对、重不重叠」，
  而本项目铁律是「布局判定必须能复算」。

**守卫**：无头新增**第 37 节**（4 项：同 depth 落同一列 / 左老右新 / 同列不重叠 / 确定性）+
`tests/_falsify_graph_layers.py` **3 变异 3 命中**（时间轴反向 / 同 depth 错开 X / 同列重叠）。

**两套号**：`APP_VERSION` = **V11.100**、`API_VERSION` 仍停在 **V11.97**（**第十三次分开** —— 纯前端）。

> 图谱呈现优化到此**三刀齐**：A 深度收口（V11.98）→ B 颜色/图例/主链（V11.99）→ C 分层时间轴（V11.100）。

---

### 🎨 V11.99 - 图谱颜色收敛 5 组 + 常驻图例 + 主链加粗（呈现优化第二刀）

**现象**：接 V11.98 的深度收口。图谱还是看不懂 —— `NODE_COLORS` 有 **32 种关系类型各一色**，
三条红线（center / antonym / inflection / cause）肉眼分不开，而且**没有图例**（旧图例只在
空状态显示，颜色还和实际渲染对不上 —— 一搜出图就消失，正是最需要它的时候）。

**改法**（只动前端，`web_service/` 一行未改）：

- **颜色收敛**：新增 `RELATION_GROUPS`（32 种类型 → 5 组）+ `NODE_GROUP_COLORS` / `EDGE_GROUP_COLORS`，
  `getNodeColor` / `getEdgeColor` 改走 `typeGroup()`：
  - 中心词 = 红 `#e24b4a`；词源链（etymology / root / pie_root / cognate）= 绿 `#27ae60`；
    构词（derivation / inflection / morph…）= 橙 `#e67e22`；语义（synonym / antonym / hypernym…）= 蓝 `#378add`；
    其他 / 短语成分 = 灰 `#888780`。
- **主链加粗**：词源链的边宽 1.2 → **2.5**、透明度 0.3 → 0.85 —— 主链「绿 + 粗」一眼看出「从哪来」。
- **常驻图例**：画布渲染后仍在（`graph-legend-persistent`），5 个色块与 `NODE_GROUP_COLORS` 逐字一致；
  空状态那份旧图例也换成同 5 色（原来 8 条还是过期的粉彩，和实际渲染对不上）。

**守卫**：`tests/check_graph_legend.js`（Node `vm` 真跑 constants.js + utils.js，34 项：
typeGroup 映射 18 条 + 32 个旧色键无孤儿 + 取到的五色值 + 五色两两不同 + index.html 图例逐字一致 +
graph-module.js 主链加粗）+ `tests/_falsify_graph_legend.py` **4 变异 4 命中**。

**两套号**：`APP_VERSION` = **V11.99**、`API_VERSION` 仍停在 **V11.97**（**第十二次分开** —— 纯前端）。

> 这是图谱呈现优化的**第二刀**（B）。C（时间分层布局）单独立项。

---

### 📉 V11.98 - 图谱「全图模式」默认深度 3 → 2：毛球收口（呈现优化第一刀）

**现象**（用户截图）：biology 的「全图模式」是一团 500 节点的毛球，画面一半是
`collection` / `collect` 那团橙色派生词。它们**不是** biology 的派生词，是同一个 PIE
词根 `*leg-`（采集）经拉丁 `colligō` 下来的远房亲戚 —— 力导向把「同根」当「同族」一锅端。

**量过的数**（`tests/measure_graph_hub.py`，真库全量，与 `web_api.query_full_network`
**共用同一实现**，不复制 BFS）：

| hub 词 | 全图 depth=3 | depth=2 | 缩水 |
|---|---|---|---|
| biology | 509 | 159 | −69% |
| dictionary | 504 | 127 | −75% |
| free | 313 | 89 | −72% |
| encyclopedia | 411 | 63 | −85% |

- 毛球几乎全在第 3 层：biology 第 1 层 28、第 2 层 130、**第 3 层 350 = 69%**。
- 占大头的关系类型只有两种：`etymology_relation`（biology 181 = 36%，跨语言 PIE 链）
  + `derivation`（158 = 31%）。
- collection 远亲团**只在第 3 层**冒出来 —— 压到 depth=2 后 biology 的 collection 家族 = **0 个**。

**改法**：前端 `GRAPH_CONFIG.fullNetworkMaxDepth: 2`，全图模式的 fetch 显式带 `max_depth=2`
（后端 `query_full_network` 默认仍是 3，只作直连 API 的兜底，**接口契约不变**）。
一行前端配置 + 一行接线，不动布局、不动数据。

**守卫**：`tests/check_graph_full.py`（§1 前端接线 / §2 数字复算 / §3 反向判据）+ 
`tests/_falsify_graph_full.py` **3 变异 3 命中**。

**两套号**：`APP_VERSION` = **V11.98**、`API_VERSION` 仍停在 **V11.97**（**第十一次分开** ——
本版只动前端，`web_service/` 一行未改）。

> 这是图谱呈现优化的**第一刀**（A：渐进展开）。下一刀 B（主链高亮 + 图例 + 颜色收敛）
> 同属这个序列；C（时间分层布局）单独立项。

---

### 🌳 V11.97 - 词源散文里压着的那棵「Etymology tree」被切出来、折起来

**现象**（用户截图）：词条页「🌱 词源」第一段是一团
`Proto-Indo-European *deyḱ- Proto-Italic *deikō Latin dīcō …`，
`biology` 那张截图最上面那段就是它。

它**不是写得差的散文**，是**结构化数据被压成一串行**：首行固定是 `Etymology tree`，
后面每行一个「语言 + 词形」，最后那几句才是人写的散文。前端当散文渲染 = 谁也读不懂。

**量过的数**（2026-10-22，主库**全量**，来源 `tests/measure_etymology_tree.py`）

| 口径 | 数 | 分母 |
|---|---|---|
| 有词源散文的行 | 1,009,584 | `words` 共 2,380,743 行 |
| 首行 = `Etymology tree` | **98,699 行 = 9.8%** | 1,009,584 |
| 同上，去重后 | **46,396 个词形**（一行 ≠ 一个词） | — |
| 切出「树 + 散文」两半 | **98,507 = 99.8%** | 98,699 |
| 切不出来 | **192 = 0.2%** → 原样返回，不猜 | 98,699 |
| 树块行数 | 平均 **14.9** 行 / 最多 **151** 行 | 98,507 |
| 树块带 `▲` `der.` `bor.` 等标记 | 75,574 = **76.7%** | 98,507 |
| **树块里 ≥60 字符的行** | **0** —— 散文一句也没被吞进去 | 98,507 |

比例只有 9.8%，但**集中在高频词**（`dictionary` / `free` / `encyclopedia` / `biology` 都是），
用户实际撞见的概率远高于这个数。

**三条纪律**（`web_service/etymology_split.py` 模块头）

1. **不改 `etymology_text`**。AI 上下文、翻译记忆（TM）的键、模板层都挂在它上面。
   本版只在响应里**多给两个字段**（`etymology_tree` / `etymology_prose`），原文一字不动。
2. **不认识就返回空**。不以 `Etymology tree` 开头 → `('', '')`；找不到散文边界 → `('', '')`。
   前端据此退回「原样显示」—— **降级不许比原来更差**。
3. **不重排、不改写**。树块逐行照搬（连 `▲` `der.` `lbor.` 都留着），散文块是原文尾部若干行，
   本模块只做**切一刀**。

判据为什么是「行长 ≥ 60 或 以引导词开头」而不是「以语言名结尾」：树行本来就短
（`dictionary` 最长 31 字符），散文首句通常几百字符；反过来按「语言名」判需要一张
两万多种语言码的表，那是本仓库明确拒绝过的做法（见 `etymology_origin.py` 纪律 1）。

**前端**（`frontend/vue_latest/js/etymology-tree-module.js`，82 行）

- 树收进 `<details>`：「🌳 原始词源树（**N 行**结构化数据，点开查看）」——
  行数写在标题上，用户能判断值不值得展开，而不是点开一堆 `▲` 才发现没内容。
- 正文显示**散文**（有散文时），切不出来就显示原文 —— 与改版前完全一致。
- **翻译源跟着显示走**：有散文时只送散文。整棵树既没有语法可翻，又特别容易让模型
  陷入复读 —— V11.95 的 `biology` 事故就是它触发的。**这是本版第二道修复。**

**两套号**：`APP_VERSION` = `API_VERSION` = **V11.97**（第六十次同步）。

**验证**

- `tests/measure_etymology_tree.py`：全量七组数字（上表的来源）。
- `tests/check_etymology_split.py` **8 节 65 项**：夹具 8 条（含「标记行后紧跟散文」这条
  专门盯切分起点被挪动）、真库数字**独立复算**（首行判断在守卫里重写一遍，不调 `has_tree`）、
  **反向边界**（树块里 ≥60 字符的行必须是 0 条 —— 这条越改越红）、接口行为
  （`dictionary` 原文未改、`water` 两字段空串）、载荷层级、前端不许重做切分、翻译源、折叠契约。
- `tests/_falsify_etymology_split.py` **6 变异 6 命中**：切分起点挪一行 / 阈值 60→500 /
  字段写到顶层 / 原文被改成散文 / 翻译改回送整段 / 前端读错层级。
- `tests/check_etymology_tree_module.js`（Node，`vm` 里把模块真跑起来）**22 项**。
- `tests/verify_frontend_headless.js` 新增**第 36 节**（3 项，36 节全绿）：钉的是
  「app.js **到底接没接上**」—— 模块写对了却没接，界面上什么都不会变。
- `tests/check_ctx_contract.py` 新增**「接线三连」**（见下）。

> ⚠️ **「合进 ctx」不等于「界面有变化」**。本版第一版只做了两步：
> `var m = window.createXxxModule(ctx)` + `for (var k in m) ctx[k] = m[k]` ——
> 模块逻辑全对、ctx 上也有键，可**模板只看 setup 的 `return { ... }`**，
> 漏掉 `...etymologyTreeModule` 就**静默无变化**：不报错、不白屏，
> 只有专门写出来的断言照得出来（第 36 节第一项就是这样红的）。
> 现在它是静态守卫：`measure_ctx_surface.py` 的 `wiring()` 量出每个工厂的
> 「建出来 / 合进 ctx / 摊进 return」三步，`check_ctx_contract.py` 缺一步就红；
> 已用**两处变异**证明它会红（分别抽掉第二步、第三步，各红一次）。

> ⚠️ 这个 Node 侧检查是被**假绿检验逼出来**的：变异 F（前端读成 `metadata.etymology_tree`）
> 在 Python 守卫里**全身而退**（rc=0、一条没红）—— 因为模块头注释里正写着「层级是
> `metadata.merged`」，`'metadata.merged' in js` 被注释掩护着永远为真。
> **源码级检查必须剥注释；涉及「取到什么值」的，还得真跑一遍。**
> 顺带：第一版的「无树探针词」写死了 `cat`，而 `cat` 其实带 5 行树 —— 现改成从库里现找。

---

### 🧾 V11.96 - 形态规则真的进了 AI 上下文 + 「800 多类」这个数字被纠正

**用户报**：「AI 似乎没有结合我们 800 多规则分析」。查下来是**三件事叠在一起**。

**① 规则根本没进 `/api/ask`**

只有 `/api/analyze_morphology`（构词法分析按钮）走 `_build_morphology_prompt` 才带规则；
AI 深度分析 / 问答用的 `build_context` **一处也没有** `variant_rules`。
所以问「构词法」时模型只看到关系表，看不到规则集 —— 现象就是「没结合规则」。

现在 `build_context` 注入 `_render_variant_slots()` 的渲染块：命中几个槽就列几个
（2 个词 × 前 5 条），**没命中就不打标题**（空标题是「词素切分」22.5% 空档的前车之鉴）。

**② 「800 多类形态规则」没有实物**

`rules/morpheme_variant_rules.json` v2.0 实测 **25 组 / 78 个分类槽**（15 组前缀 + 10 组后缀）。
800 要么是把 **735 个语义/语域标签**（`word_sense_tags`：721 topic + 14 register）算了进去，
要么是凭空放大 —— 两种都不该留在对外文案里。已改成实测值（`docs/store/STORE_LISTING.md` 四处、
`docs/DB_ENCRYPTION.md` 一处），并把数字的来源写成「`ai_helper.variant_slot_stats()` 现算」。
**数字不可复核 = 迟早被人当场问住。**

**③ 未命中时的提示在误导**

原话「未匹配到特定的形态变化规则（数据库中没有相关分类槽数据）」把「规则集没命中」说成了
「数据库没有」—— `biology` 的构词信息在词典关系里明明有。改成
「规则集未命中 **≠** 数据库里没有该词的构词信息」。

**一条必须写下来的 caveat**

`identify_morphology_slots` 是**裸拼写匹配**（`startswith` / `endswith`），实测有假阳性：
`antibody` 会命中 `an-`（`ad-` 的同化变体，条件写「词根以 n 开头」），`imagine` 命中 `im-`。
所以渲染块里明确写「**按拼写匹配、未做语义校验**，与数据库冲突时以数据库为准」，
并直接点名 `antibody` 这个例子。**把候选当定论交出去，比不给更糟。**

**两套号**：`APP_VERSION` = `API_VERSION` = **V11.96**（第五十九次同步）。

守卫：`check_morph_rules` **17/0**；假绿 `_falsify_morph_rules` **4/4**
（摘掉调用 / 删掉 caveat / 改回误导话术 / 文案改回 800）。

---

### 🧾 V11.95 - MT 复读防护（译文像采样循环就不进库、也不返回）

**症状**（用户报）：词条页「词源」下面那段中文把 `原始印欧语 *-i-eh₂` 重复上百次，铺满一屏。

**根因链**（实测，非推测）

1. qwen2.5 **偶发采样循环**：1,048 字符的词源文本翻成 **2,557** 字符、`原始印欧语` **180** 次
   （原文里 `Proto-Indo-European` 只有 7 次）。关掉 TM 重翻两次是 439 / 472 字符、7–8 次
   —— 所以是**偶发事故，不是这个词必然翻错**。
2. `remember()` 对译文不做任何合理性校验，坏结果原样入库。
3. TM 的纪律「**已有的行不覆盖**」把它**永久化**：之后每次访问都 `source=tm` 命中坏行，
   模型再也没机会翻对。**这一条才是真正要修的地方** —— 事故只发生一次，永久化才是问题。

**两道闸**

- `tm_store.looks_runaway(dst, src)`（**唯一实现**）：两条独立判据 —— 长度比值
  `> max(200, 1.8 src + 60)`，或同一个 **24 字符窗口出现 > 4 次**。库里 18 行正常译文的
  中/英长度比是 **0.17–0.41**，事故是 **2.44**，阈值放在两者之间。
- `remember()` **在 INSERT 之前**拦（它是唯一写入口）：返回 `(False, 'runaway')`，
  计数器 `skipped_runaway` 记账。
- `api_translate` **在写回之前**也判一次：像复读就**重试一次**，仍复读就按失败返回
  （503 + 人话原因「模型输出出现复读循环…已丢弃，未写入翻译记忆」），
  **绝不**把一屏重复当成译文交出去。

**清理工具**：`tests/purge_tm_runaway.py`（默认 dry-run；`--apply` 会先把整库备份成
`*.bak-purge-<时间>`）。本机已清 1 行（`biology`，备份 `translation_tm.db.bak-purge-20261022-135814`）。

**两套号重新合成一个**：`APP_VERSION` = `API_VERSION` = **V11.95**
（第五十八次同步 —— 这一版真的动了 `web_service/`）。

守卫：`check_tm_runaway` **23/0**；假绿检验 `_falsify_tm_runaway` **4/4**
（放宽比值阈值 / 抬高窗口门槛 / 删掉写入口判据 / 把调用点判断改成恒真，四个变异全部变红）。

---

### 🧾 V11.94 - 网页加 favicon（无窗口启动器唯一能被看见的地方）

**改的是什么**

- `frontend/vue_latest/index.html` → 三条 `<link>`：`img/engnet-icon.svg`（**矢量**，任意 DPI 都锐）、
  `favicon.ico`（`sizes="any"`，7 帧 16…256，其中 16/24 用深一档 `#2E6FD0`）、`apple-touch-icon`（180）
- 新增 `frontend/vue_latest/favicon.ico`（372,526 B）、`img/engnet-icon.svg` 794 B、
  `img/engnet-192.png`、`img/engnet-512.png`、`img/apple-touch-icon-180.png`

**为什么这件事不能省**

`EtymologyRAG.exe` 是 `console=False` 的**无窗口启动器**：起来拉起浏览器后自己隐到后台。
没有窗口的进程**不占任务栏**，所以用户点桌面图标之后，任务栏里那个图标其实是**浏览器标签页**——
标签页图标就是 favicon。没有 favicon 的页面显示空白占位，等于「桌面图标做得再好看，
用户点开第一眼看到的是个空白方框」。

**没有改 spec，也没有改服务端**：`DATAS` 是 `frontend/vue_latest` **整目录**白名单，新文件自动进包；
Flask 的 `static_folder` 已指向该目录且 `static_url_path=''`，`/favicon.ico` 直接可服。

**两套号第十次分开**：`APP_VERSION` = **V11.94**、`API_VERSION` 仍为 **V11.92**（`web_service/` 一行未改）。

---

### 🧾 V11.93 - 品牌更名 EngNet + 新图标（可见名与内部标识分离）

**改的是什么**

只改**用户看得见的名字**，内部标识一个没动：

- `build/windows/msix/identity.json` → `display_name` = `EngNet`（开始菜单 / 磁贴 / 商店里显示这个）
- `build/windows/etymology_rag.iss` → `MyAppName` = `EngNet`（快捷方式、卸载项；新装默认落
  `%LOCALAPPDATA%\Programs\EngNet`，已装过的由 Inno 的 `UsePreviousAppDir` 带回原目录）
- `frontend/vue_latest/index.html` → `<title>EngNet - 词源智能 RAG</title>`
- 图标：`build/windows/app.ico` 换成 EngNet 四叶徽记（7 帧 16…256）

**为什么不动内部标识**

MSIX 的 `name`（`EtymologyRAG.Desktop`）一旦发布就不可改；`publisher` 必须与证书 Subject 逐字符相同；
`%LOCALAPPDATA%\EtymologyRAG` 是数据目录（单词本 / 日志 / `ai.json`），改了等于让老用户数据"消失"。
所以词库包的 `MyAppName` **故意保留** `EtymologyRAG`（它同时用来算兜底落点），只把显示串换成
`{#MyAppDisplay}`。**改名不能连带改路径 —— 这是"改名即丢数据"的分界线。**

**两套号第九次分开**：`APP_VERSION` = **V11.93**、`API_VERSION` 仍为 **V11.92**（`web_service/` 一行未改）。

---

### 🧾 V11.92 - 首启免责声明 v1.1（第一次有意的「再弹一次」）

**改的是什么**

弹窗文案（`frontend/vue_latest/js/consent-module.js` 的 `SECTIONS`）从 6 段扩成 8 段，
`web_service/consent.py` 的 `DOC_VERSION` 从 `'1.0'` 改成 `'1.1'`。**没有新代码路径** ——
判据（`accepted is True` 且 `version == DOC_VERSION`）、遮罩、写盘失败的兜底路径一行没动。

| # | 段落 | 与 v1.0 的差别 / 为什么 |
|---|---|---|
| 1 | 这是什么 | 原第 1 段并入「不联网也能用、没有账号」，把「开源地址」挪出去单独成段 |
| 2 | 源码可查：AGPL-3.0-or-later | **单列一段**并加「可逐行核对」——审核与用户都吃这套，也只在这里放版本号字面量 |
| 3 | 商店版买的是「省事」 | 三件事补上**自动更新**（原文明写「打包 + 放词库 + 快捷方式」，漏掉了商店版的主要卖点） |
| 4 | 不含一对一技术支持 | 原第 3 段，补「也没有 7×24 客服」 |
| 5 | 在线 AI：API Key 与费用自理 | 补「请求由你的电脑**直连**你填的服务商，我们看不到也不保存」+「默认无 AI 也能完整使用」并列功能 |
| 6 | 你的数据只在自己电脑上 | 补**具体路径** `%LOCALAPPDATA%\EtymologyRAG` 与「**卸载会连数据一起删**，先导出」 |
| 7 | 内容仅供参考 | 把「准确性以原始来源为准」换成**用途边界**：不是考试答案 / 翻译定稿 / 医疗法律金融依据 |
| 8 | 免责与条款变更 | 补「不会用旧版本的同意替你默认接受新条款」（代码确实是这么做的，说出来才有说服力） |

**「所有老用户会再弹一次」是有意的**

`consent.py` 从 V11.81 起就把判据定成「`accepted is True` **且** 版本相同」，理由写在文件头：
只记一个 `true` 等于**替老用户点头**。所以改文案就必须加版本号，代价就是所有人在下次启动时
再看一次——这不是 bug，也正是这一版唯一一个「用户会立刻感觉到」的变化。

⚠️ **五个字面量不能丢**（`tests/check_consent_gate.js` §10.1–§10.5 钉着）：
`gitee.com/williamsucas/etymology-rag` / `一键安装` / `一对一技术支持` /
`API Key` 与 `费用`（同段都要有）/ `AGPL-3.0`。改文案时删掉任一条，守卫会红 ——
它防的是「文案改漂亮了，但商店必须写明的那几件事没了」。

**两套号为什么在这一版同步**

`consent.py` 属于 `web_service/`，改它会让 `GET /api/app/firstrun` 下发的 `doc_version`
从 `1.0` 变成 `1.1`（前端拿它显示「条款版本」、也拿它决定要不要弹）。接口**形状**没变、
没加路由，但**取值语义**变了 → `API_VERSION` 跟着到 **V11.92**，这是**第五十五次同步**
（上一版 V11.91 是第八次分开，因为那版后端只改了注释）。

**规模**：110,077 → **110,104**（`web_service` +2 / 前端 js +25）。交付层按规矩重打：
冻结目录 114 文件 / 35,076,820 B（V11.91 是 35,074,996 B，多出的 1,824 B 就是这 25 行文案），
`-withdata` 与 `-x64` 两个 MSIX 都出了新号，`Setup-11.92.0.0.exe` 一并重编。

**顺手做的事**

- 隐私政策（`docs/PRIVACY.md` / `PRIVACY.en.md`）的联系邮箱从占位符换成真实地址，
  `适用版本` 推到 V11.92、`最后更新` 改到 2026-10-22。**交付前填真邮箱是硬要求**，
  审核会去核这个地址。
- `docs/DISCLAIMER.md` 从「v1.1 提案」改成「已落地」（同一份文本，加了落地位置与代价的实测记录）。

### 📦 V11.91 - 词库进 MSIX（商店渠道下定下来的交付形态）

**为什么最终选「进包」**

上架商店只有 MSIX 这一条路能免掉证书（§9），而商店只收 MSIX —— 我们那个
`EtymologyRAG-Data-2026.11.exe`（832.9 MiB）既进不去商店，它自己也**没有签名**，
用户装完程序再下它的时候会被 SmartScreen **再拦一次**。三条后果叠起来：
进包是唯一能「一次装完、中间不弹任何东西、卸载还能回收 4.57 GB」的形态。

（卸载干净这一条是白捡的：词库现在放 `%LOCALAPPDATA%\EtymologyRAG\data`，
**在包容器外面**，MSIX 卸载不会清它 → 用户卸完残留 4.57 GB；进包后随包删除。）

**先量，再改**

| 项 | 实测 |
|---|---:|
| 9 个库原始 | 4,906,573,824 B = **4.570 GiB** |
| 打出来的包 | 934,920,748 B = **891.6 MiB**（探针，`makeappx` 167 s） |
| 压缩率 | **5.25 : 1**（Inno `zip/9` 是 5.88:1，但慢 3.4 倍） |
| 与「MSIX 18.7 MiB + 词库包 832.9 MiB」比 | **+40 MiB（+4.7%）** |
| 单文件 `vocabulary.db` | **4.234 GiB**，`makeappx 10.0.26100` **直接收下** |

⚠️ **4 GiB 单文件墙在 MSIX 上不存在**。这一条是探针证出来的，不是查文档得来的：
官方只公布「单包 25 GB」，没有单文件上限的正式说明。

**改了什么（`build/windows/make_msix.py`，唯一出口）**

| 改动 | 为什么必须这样 |
|---|---|
| `--with-data` / `--data-dir` | 两种产物都要能出；不声明就不许有词库，否则包的体积和内容都不可预期 |
| 清单只认 `data/DATA_VERSION.json` | `data/` 整棵树 12 GB（`sources/` 5.6 G、`unified_index_v2/` 5.2 G、`*.bak`）—— 按目录拷就是灾难 |
| 落点 `<程序目录>\data`（与 exe 同层） | `launcher.data_candidates()` 的第 0 条就是 `app_dir()/data`；放到 `_internal\data` 会「打包、签名、安装全成功，用户点开报请装词库包」 |
| 硬链接优先、跨卷才复制 | 4.57 GB 每次构建拷一遍又慢又塞盘；staging 删掉只删链接，`data/` 不受影响 |
| `precheck` 分档（`MAX_FILE_BYTES` 8 GiB / `MAX_FILE_BYTES_APP` 1 GiB） | 词库 4.234 GiB 合法、程序文件超 1 GiB 基本意味着打错了东西 |
| 文件名带 `-withdata` | 同一版本号下 18 MB 与 900 MB 两个包，名字必须能区分 |
| `verify_package` 改流式 `zf.open` | `zf.read()` 会把 4.534 GiB 一次性读进内存（峰值 4.6 GB）；流式读到 EOF 顺带让 zipfile 校验 CRC，于是那次 `testzip()` 全量解压也省了 |

**一个真被抓住的 bug（写在这里免得下次重犯）**

`precheck` 第一版按 `rel.startswith('data/')` 判词库 —— 而 staging 里的真实路径是
`EtymologyRAG/data/...`，**一个都匹配不上**，于是「没给 `--with-data` 却有词库」
这条闸门形同不存在（绿着，什么也没证明）。夹具当场抓到，改成按
`<app_prefix>/data/` 判。**探针的价值就在这里：它测的是行为，不是字面量。**

**守卫与假绿**

`tests/check_msix.py` 85 → **104 项**：新增 §4.15–§4.24（源码形状：清单唯一来源 /
没有 `os.walk(词库目录)` / 落点 / 内容标签 / 流式读）与 §4.25–§4.33（**假目录夹具**，
9 条行为断言：摆对层、清单进包、硬链接、声明与内容一致、四种不一致都必须红、
`vocab_user.db` 进包必须红、清单过期必须拒、清单里 `../` 必须拒）。

`_falsify_v1191.py` **8 变异 8 命中**：改回 `os.walk` 取库 / 落点改到 `_internal`
/ 去掉 `-withdata` / 词库判定退回裸 `data/` / 放行 `vocab_user.db` / 删掉「声明了却没词库」
/ 清单字节不符照打 / 清单允许 `../`。
⚠️ 第一版 8 个变异**全部未命中**，原因是假绿脚本按 `✗` 找红行，而 `check_msix.py`
的红行前缀是 `FAIL ` —— 换判据后 8/8。**假绿脚本自己也要能红**。

**顺带修了版本守卫一个潜伏的错**

`check_version_sync.py` §5.1 原来取「最后一处」`API_VERSION` 仍停在 Vx —— 而次第段是
**新→旧倒序**写的，取最后一处等于取**最老**那条。之前没暴露纯属巧合：最近两条分开记录
的值相同（V11.88 与 V11.89 都写 V11.87）。这次新记录是 V11.90、老记录是 V11.87，
按原判据会读到老记录、把正确的文档判红。改成「先定位最新一次是 Vx，再取它之后的第一处」。

**版本与交付**

`APP_VERSION` = **V11.91**，`API_VERSION` **仍停在 V11.90** —— 第五十四次，
**两套号第八次分开**。理由：这一版改的是**交付形态**（`build/` + `tests/` + 文档），
`web_service/launcher.py` **只改了注释**（词库进包后 `data\` 在包内、只读，
候选 0 正好命中它），HTTP 接口一个字节没动。

规模 109,310 → **109,727**（`web_service` +5 / `tests` +412）。`build/` 不在口径内，
但 `make_msix.py` **699 → 909 行**。

⚠️ **这一版没做的**：MSIX **真装验证**（要管理员 + 开发人员模式，本机都没有）、
真证书签名。词库包 `2026.11` 仍然保留 —— exe / Inno 渠道还要用它。

### 🔗 V11.90 - `sources` 从「每源一行」改成「每源全部条目」（**一次有意的破坏性变更**）

**这一项是什么（路线图 §11.5 第 1 条，从 V11.34 挂到现在）**

`query_word_metadata()` 里原来写的是：

```python
result['sources'][source] = metadata      # 赋值，不是追加
```

同一个数据源的多行**互相覆盖**，只剩最后一行。实测挡住 **144,884 行（6.09%）**。

**为什么这算缺陷而不是「设计如此」**

`words` 一行是「词 + 词性 + 词源组」条目，不是一个词。`bank` 有 **13 行**、
只有 **4 个源** —— 也就是说 `bank` 的 13 条释义组里，**9 条（69%）的例句、词源、
词素、同源词在响应里根本读不到**。V11.34 补的 `entries` 只是行级视图
（`pos` / `pos_labels` / `def_indices`），**不带正文**，所以它不是这一项的替代品。

**先量，再决定怎么改**

| 口径 | 值 |
|---|---:|
| 8 个常用词样本，`sources` 占整份响应的 | **3.63%** |
| 改成全量后该字段自身 | **+94.0%**（43,312 → 84,031 B） |
| 整份响应因此 | **+3.4%** |
| 旧形状在样本里丢掉的行 | `dictionary` 2 / `free` 8 / `set` 9 / `bank` 9 / `run` 4 … |

**一个关键取舍：为什么不做「`sources` 老形状 + `sources_all` 新字段并存」**

并存看起来更稳，实际是两条路都留着：两套形状永久共存、同一批正文在响应里出现两遍
（`sources_all` 与 `sources` 内容完全重叠），而**仓库内 0 个读者** ——
前端只读 `merged` / `entries`（`grep` 过），唯一读 `sources` 键集合的是
`check_polysemy_split.py` §1，而**键集合一个都没变**。所以按「一个概念只有一份」
改成列表，并在 docstring 里写明这是一次**破坏性变更**、外部消费者怎么迁移
（`sources[x]['definitions']` → `sources[x][0]['definitions']`）。

**改了什么**

| 文件 | 改动 |
|---|---|
| `web_service/web_api.py` | `setdefault(source, []).append(metadata)`（+18/−4），docstring 写清形状与不变量 |
| `tests/check_word_payload.py` | 新增 §6 四条不变量 + 一条「旧形状确实会丢行」的自检（+63/−5，603 项） |

§6 的判据全部**独立复算**，不复用被测代码：

1. 每个源的值必须是 **list**（退回对象 → 红）；
2. `sum(len(v))` == 该词在 `words` 表里的行数（**独立 SQL 数一遍**）；
3. 同一个数 == `len(entries)`（两个视图必须同源）；
4. 条目里的 `source` 字段必须等于它所在的键（防串源）；
5. 自检：`bank` 必须真的「行数 > 源数」（否则本节空转，判绿无效）。

**假绿检验**

`_falsify_v1190.py` **4 变异 4 命中**：改回覆盖赋值（§6.1/§6.2）、只留每源第一行
（§6.2/§6.3，换一种写法丢行）、条目串源（§6.4）、`entries` 少一条（§6.3）。
⚠️ 变异 C 第一版锚点用了 `\n`，而 `web_api.py` 是 **CRLF**、且 `'source': source,`
单行有**两处**（metadata 与 entry 各一个）→ 命中 0 次；改成带 CRLF 的两行锚点才抓住。

**版本与交付**

`API_VERSION` = `APP_VERSION` = **V11.90**（**第五十三次同步**；这一版后端真改了）。
规模 109,062 → **109,310**（`web_service` +14 / `tests` +234）。
词库**这一版没动**（库是 V11.89 改的），所以本版要重打的是**程序层**；
词库包则按 V11.89 的改动从 `2026.10` 升到 `2026.11` 重打（两件事别混成一件）。

**交付层（这一版必须全重打）**

| 产物 | 实测大小 | 构建 |
|---|---|---|
| `_out\EtymologyRAG\`（冻结目录） | **114 个文件 / 35,075,002 B** | PyInstaller 6.22.3，79.6 s |
| `EtymologyRAG-Setup-11.90.0.0.exe` | 17,406,440 B（**16.6 MiB**） | ISCC 21.0 s，sha256 `f4160bb6` |
| `EtymologyRAG_11.90.0.0_x64.msix` | 19,621,675 B（**18.7 MiB**） | 119 文件回读一致，自签 `4aa1d680` |
| `EtymologyRAG-Data-2026.11.exe` | 873,328,874 B（**832.9 MiB**） | ISCC **575.5 s**，sha256 `a3feb924` |

⚠️ **打包时踩到一个「产物取决于打包机 PATH」的坑，这条比版本号本身值得记**

第一次打出来的包比 11.88 大 **711 KB**，`_internal` 里多了 **40 个文件**，
其中 `ucrtbase.dll`（1,122,768 B）与 `F:\Windows Performance Toolkit\ucrtbase.dll`
**逐字节相同**（sha256 `c04daeba7e7c4b71…`），而 System32 里那个是 `3c60056371f82e47…`。

原因：PyInstaller **顺着 `PATH` 解析 DLL 依赖**。`F:\Windows Performance Toolkit`
在 `PATH` 上，那里有一份 `ucrtbase.dll` → 被判成「非系统 DLL」打进包，还连带把
39 个 `api-ms-win-crt-*.dll` 转发器一起拖进来。

两层后果：① **不可复现** —— 同一个 commit，打包机的 `PATH` 不同，产物就不同；
② **运行时风险** —— `_internal` 在冻结程序的 DLL 搜索路径上，这份外来
`ucrtbase.dll` 会**顶掉系统自带的那个**。

修法**不是**往 `.spec` 里加 `excludes`（那会把「本该由系统提供」与「被 PATH
污染抓错」混为一谈，下次换台机器又不一样），而是**打之前把这类目录从 `PATH` 剔掉**。
剔掉后重打：**114 个文件、零 `ucrtbase` / `api-ms-win`、目录 35,075,002 B**
（比 11.88 只多 306 B，正好是这版代码）。两次产物分别留在
`_work/old_EtymologyRAG_v1190_withWPTucrt/` 与 `_out/`，可以随时对比。

⚠️ `check_runtime_deps.py` 在**两次产物上都是 16/0**（70 个二进制 / 245 条导入边 /
0 缺口）—— 也就是说这 40 个文件**没有**造成缺依赖，它只是「多带了不该带的」。
**这个坑靠依赖守卫抓不到**，只能靠「体积对比 + 逐字节比对来源」。

### 🏷️ V11.89 - 语义关系分类槽：183,041 行英文字段名改成中文（**修的是生产者，不只是数据**）

**为什么这一项挂了 11 个版本（V11.32 → V11.89）**

V11.32 建关系分类槽时，kaikki 分支是这么写的：

```python
categories = {'category': '语义关系', 'sub_category': rel_type, 'detail_category': field}
```

也就是**直接把源字段名写进分类槽**。于是同一个面板里 kaikki 是 `related`、
wordnet 是「相关关系」，两套口径并存。它**不会让任何东西报错** —— 接口照常 200、
关系条数一条不少、前端也不白屏，只是用户在下拉筛选和气泡提示里读到
`kaikki / 语义关系 / related / related`。

V11.33 只回填了 `antonym` 一种（那是反义清洗的副产品），**生产者没改** ——
谁重建一次索引，连反义的中文都会被一起打回英文。这才是本版要修的东西。

**先量，再改**

| 旧 sub（= 源字段名） | 行数 |
|---|---:|
| `related` | 92,805 |
| `synonym` | 41,816 |
| `hyponym` | 34,735 |
| `coordinate` | 5,433 |
| `meronym` | 4,719 |
| `hypernym` | 3,533 |
| **合计** | **183,041** |

判据**不是**「看起来像英文」，而是「`sub_category` 的字面值**恰好等于**某个
`relation_type` 键名」—— 分类槽里装了一个类型名，那一定是写错了列。这条判据让
表外的 ASCII（`etymology_db` 的 `词源关系类型` 1,530,274 行、161 组 `前缀派生-…`）
**一条都不碰**，只报数。

**改了三处**

| 文件 | 改动 |
|---|---|
| `data_processing/build_unified_index_v2.py` | kaikki 分支的分类槽改走 `wordnet_fields.classify()`（+12/−2），并在小表旁写明「右边的类型必须是权威表的键」 |
| `data_processing/backfill_relation_names.py`（新，**304 行**） | 只 UPDATE 两列；**干跑默认**，`--apply` 才写；先备份 4.53 GB（16.9 s）再单事务（8.0 s）；五项对账 + 幂等自证 |
| `tests/check_relation_names.py`（新，**497 行 / 7 节 53 项**） | 生产者 AST / 权威表 / 真库取值域 / 小库自测（含 3 条反向约束）/ 真 Flask 路由 / 前端契约 / 文档记账 |

**对账结果（都可复算）**

- `relations` **4,940,254 一条没变**、`relation_categories` **5,156,540 一条没变**、
  id 和未变、按源行数未变；
- 两列长度和 `97,780,711 → 96,709,887`，与「183,041 行全按计划换名」的预期
  **逐个字符算出来的差值相等**（不是「差不多」）；
- 幂等：改完再扫一遍 **0 行**。

**改完什么样**

| 旧 | 新 sub | 新 detail |
|---|---|---|
| `related` | 相关关系 | 相关词 |
| `synonym` | 同义关系 | 同义词 |
| `hyponym` / `hypernym` | 上下位关系 | 下位词（更具体的词）/ 上位词（更泛的词） |
| `coordinate` | 并列关系 | 并列词（同级词） |
| `meronym` | 部分整体关系 | 部分词（组成部分） |

kaikki 与 wordnet 现在落在**同一个**中文子类里（`相关关系` 92,805 + 52,628），
界面上一套口径。

**三条故意不做的**

1. `detail_category` 里 `词源相关（etymologically_related_to）` 这类**中英并列**不动 ——
   括号里的原文标识是给专业用户看的，不是残留；
2. 161 组表外 ASCII 只报数、不改 —— **靠猜改名字是另一种造假**；
3. `relation_type` 仍是英文标识符 —— 那是 API 契约，展示名由前端 `relationTypeName()` 翻
   （V11.32 已经补过 14 个键）。

**守卫与假绿**

`check_relation_names.py` **7 节 53 项**；`_falsify_v1189.py` **8 变异 8 命中**
（含两条反向约束：前端补一份 `subCategoryName` 翻译表 → §6.3 必红；路线图不标「已修」→ §7.2 必红）。
**没有「改坏真库」的变异** —— 主库 4.53 GB，把生产数据当消耗品的检验迟早有人忘了还原；
真库判据（§3）由 §4 的小库自测兜住。

**版本与交付**

`APP_VERSION` = **V11.89**、`API_VERSION` 仍停在 **V11.87**（`web_service/` 一行未动，
**两套号第七次分开**）。⚠️ **这版改的是词库**：`data/unified_db/vocabulary.db` 变了 →
`DATA_VERSION.json` 要重算（字节数 + sha256），词库包要从 `2026.10` 升到 `2026.11` 重打，
否则用户装上的还是英文名。
✅ **已在 V11.90 的交付里做完**：清单重算（主库 4,546,531,328 B / sha256 `6d352d86`），
词库包 `EtymologyRAG-Data-2026.11.exe` **832.9 MiB**（575.5 s），`--selftest` 报
`data_integrity ok(9/9, 4.57 GB, data=2026.11)`。

### 🛡️ V11.88 - 版本号同步守卫：**把「改一次版本号六处一起走」变成可判的**

**为什么做这一版**：AGENTS §6 里从 V11.35 就挂着一条「已知未修：版本号同步至今没有任何守卫」，
挂了五十多个版本。这期间真错过三次：

| 事故 | 现象 |
|---|---|
| V11.34 | `app.js` 的 `APP_VERSION` 仍是 `V11.33`，而四份文档全写 V11.34 —— **四份文档互相校对过，没有一份去读代码** |
| V11.85 / V11.86 | 交接板 §0 的「版本」行停在 V11.84，两版没往上推（只在日志里留了记录） |
| V11.87 | `AGENTS.md` 的规模行盖着 `V11.86 实测`，数字却是 V11.87 量出来的（**本守卫第一次跑就抓到了**） |

**这一版没动任何业务代码**：新增 `tests/check_version_sync.py`（412 行 / 7 节 43 项）与 `tests/_falsify_v1188.py`（225 行 / 11 变异），`web_service/` 与前端一行未改。

**做法（为什么不扫「文件里所有 V11.x」）**：文档里躺着 150 多个历史版本号（演进史、「上一版是…」、
反例引用），那种写法只有两个结局 —— 要么永远红，要么被迫把判据放宽到恒真。所以改成给每份文档钉
**一个锚点**，锚点问的是「**这一版是谁**」，不是「文件里出现过哪些版本号」：

| 落点 | 锚点 |
|---|---|
| `frontend/vue_latest/js/app.js` | `var APP_VERSION = 'Vx';`（**唯一整体号来源**） |
| `web_service/web_api.py` | 模块级 `API_VERSION`（**唯一后端号来源**，用 AST 取，注释里提到不算） |
| `README.md` | 行首 `> 当前版本：**Vx**` |
| `docs/VERSION_HISTORY.md` | 行首 `> 最新版本：Vx` + **本版 `###` 章节存在** + 「本版三数」与**当场上算**一致 |
| `docs/HANDOFF.md` | 状态表行首 `\| 版本 \| **Vx**` |
| `docs/MSIX_PACKAGING.md` | 标题里的 `当前产物 x.y` |
| `docs/ARCHITECTURE.md` | `最新一次是 Vx（自 V11.19 起第N次）` |
| `AGENTS.md` | 次第记录里**次第最大**的那一条指向的版本 + 规模行的「日期 + 版本 实测」戳 |

**四条判据值得单独说**：

1. **次第（第 N 次）两份文档必须同时改且数相同** —— 架构文档与 `AGENTS.md` §1 规则 3 各记一份，
   靠人记就会一边走到第五十一次、另一边停在第五十次。守卫按「**次第最大**」取最新一条，不靠位置取。
2. **两套号分开本身合法，偷偷分开不合法**：`API_VERSION` 不许跑到 `APP_VERSION` 前面；真分开了，
   架构文档必须写「`API_VERSION` 仍停在 Vx」，而且**同一段里要点出整体号**（分开必须成对出现）。
3. **统计三数不许手抄**：`152 / 88 / 89` 这种是可算的（唯一版本号 / 带章节 / 标题行），守卫**当场重算**再比。
4. **规模数字直接调 `measure_code_size.py` 对账**，不抄第二份 —— 于是这一版自己的 637 行（守卫 412 + 假绿 225）也自动被算进去。

**首次运行抓到 3 处真漂移**（守卫不是写完就绿）：AGENTS 规模行的实测版本戳是 `V11.86`；
两处规模数字写着 `107,392`，而加上本守卫后实测 `107,784`。
这三条正是「文档写了、但没人核对」的常态，也是这条待办该早点做的理由。

**守卫自己的两种坑，都记进去当反例**：
- 第一版 §5 用 `re.search` 取**第一处**「`API_VERSION` 仍停在」→ 命中的是 V11.80 那段历史（V11.78），
  于是新版本一分开就假红。改成取**最后一处**（文档是追加式历史）。
- 第一版写了个 `ok(... or True, ...)` —— 判据恒真，等于没写。改成真比较（§5.2 / §5.3）。

**内建自测 §7（9 项）**：把判据喂进**做坏的输入**必须判红 —— 陈旧声明（V11.80）、锚点失联
（措辞被改）、半更新（一处旧一处新）三种形态各一条；另加 `ver_tuple` 只认两段式、
`cn2int`（五十 / 十 / 一百零五）、`recompute_stats` 数得对、区间式标题不算本版、`V11.8` 不算 `V11.88`。

**假绿检验 `tests/_falsify_v1188.py`（11 变异 11 命中）**：逐个把上面每一处锚点弄回旧版，
必须红在对应那一条上；另有一条反向约束（把 `cn2int` 改成常数 → §7 必红）。md5 逐字还原。

**交付层（惯例重打，版本资源跟着走）**：冻结 exe **11.88.0.0**（PyInstaller 3 分 39 秒，8,032,345 B）；`EtymologyRAG-Setup-11.88.0.0.exe` **16.6 MB**（97.6 s）；`EtymologyRAG_11.88.0.0_x64.msix` **18.7 MB**（60 s，119 文件回读 sha256 一致，自签 `CN=EtymologyRAG contributors`，sha256 `702bc651`）。**词库包 `2026.10` 不用重打**（数据版本与程序版本无关）。冻结产物实跑 `--selftest`：rc=**0**、`data_integrity ok(9/9, 4.56 GB, data=2026.10)`。

**这一版的两套号**：只动 `tests/` → `APP_VERSION` = **V11.88**、`API_VERSION` 仍停在 **V11.87**。
这是自 V11.19 起**第六次分开**（前五次 V11.46 / V11.48 / V11.67 / V11.79 / V11.80），
也是守卫 §5 的第一次实战。

### 📦 V11.87 - 问题类型：把最后三个已知缺口清零（**仍然一条裸词都没有**）

> 守卫 `check_question_type.py` 的 §7 从 V11.75 起就钉着三条「还没修」的缺口，
> 而且明写「如实报数，不许假装全修好」。这一版把它们修完，§7 的报数变成 **0**。

#### 1. 三个缺口是什么

| 提问 | 期望 | 当时为什么落空 |
|---|---|---|
| `take 是从哪来的` | etymology | 表里只认 `怎么来的`，`从…来的` 不认 |
| `这个词在上下文里指什么` | wsd | 表里只有 `在这个上下文里`，`在上下文里` 不认 |
| `what does take mean here` | wsd | 英文只有 `in this sentence` / `in this context`，`here` 不认 |

#### 2. 为什么不能直接加这三个词

判据是「匹配跨度最长者胜」，而这三个词都可能是**用户要查的那个词**，或者别的意图的常用词。
新增的 `tests/measure_question_type_gaps3.py`（四节）把裸词候选逐条量了一遍：

| 裸词候选 | 量出来的后果 |
|---|---|
| `here` | 抢走 `here 的意思是什么`（definition）与 `here 的同义词有哪些`（synonym） |
| `在上下文里` | 把 `用 take 在上下文里造个句子` 从 example 压成 wsd |
| `从哪来的` | 把 `这个例句是从哪来的` 从 example 翻成 etymology |

三条都印证 V11.74 那条老教训（裸 `mean` 抢走 6 条探针）：**能不裸词就不裸词**。

#### 3. 修法：三条结构，其中一条带「主语约束」

```
(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来   → etymology
在上下文里(?:指|表示|是)                                        → wsd
\bmean\s+here\b                                                 → wsd
```

第一条的关键是**开头那个主语约束**。不带它时，八个 etymology 候选全都做到
「修满洞 + 0 抢探针」，但都有一条洞外翻面：`这个例句是从哪来的`。
把主语限定成「拉丁词 / 词 / 说法 / 字」之后，翻面降到 **0**，顺带收下
`这个词从何而来`（靠 `(?:而)?`）。

量测四节的结论（全部 `rc=0`）：

- §2 候选表：**11 个** etymology 候选、**2 个** wsd 候选达到「修满 + 0 抢 + 0 压」；
- §3 定选：三个洞全修 / 15 条探针 0 抢 / 12 条相邻保护 0 压 / **洞外翻面 0 条**；
- §4 反向：三个裸词候选**必须**被量出会伤人，否则说明探针没咬合、结论不可信。

#### 4. 数字

| 项 | 值 |
|---|---|
| 关键词 | **92 → 95**（+3，全是结构；类型数仍 12） |
| 守卫 | `check_question_type.py` 12 → **13 段** / **108 项**（§7 改成「报数 = 0」，新增 §13） |
| 假绿检验 | `_falsify_v1187.py` **8 变异 / 8 命中**（含两条「量测脚本与配置漂移」） |
| 量测 | `measure_question_type_gaps3.py` **4 节 / 58 条主语料 / 15 探针 / 12 保护** |
| 性能 | 95 条正则，单次检测仍远低于 §9.1 的 5 ms 上界 |
| 规模 | 106,642 → **107,392（+750）** |
| 版本 | `APP_VERSION` = `API_VERSION` = **V11.87**（第五十次同步）；路由数不变（32 条） |
| 交付层 | 重打三个（`web_service/ai_helper.py` 改了，不重打用户装到的仍是旧判定）：冻结 exe **11.87.0.0**（2 分 39 秒）/ `EtymologyRAG-Setup-11.87.0.0.exe` **16.6 MB**（79.2 s，115 条 `Compressing:`）/ `EtymologyRAG_11.87.0.0_x64.msix` **18.7 MB**（55 s，119 文件回读一致，自签 `dc230b03` → `258fd041`）；词库包 `2026.10` **不用重打** |

#### 5. 仍然不修的（明确放弃，不是忘了）

- `这个词的来历是什么` / `这词打哪儿来的`：同族口语说法。把 `来历` 收进表在本语料上量着
  安全（候选 `从哪来族 + 来历` 是 0 抢 0 压），但**缺一条 `来历 的意思是什么` 的探针** ——
  没有证据就不加，这是 V11.74 起的老规矩。
- `在上下文里这个词指什么`：上下文标记与「指」之间夹了主语。放宽成
  `在上下文里[^，。]{0,6}(?:指|表示)` 会引入一个新跨度，**没量到「0 伤」就不进表**。
- `what does take mean in here`：`in here` 是另一种说法，同类里收益最低，量过但没加。

#### 6. 这一版没有被假绿骗

`_falsify_v1187.py` 的八个变异里有两条专门打「量测与配置漂移」：
往量测脚本的 `CHOICE` 里塞一条**没落码**的条目 → §13.10 必红；
让 `APPLIED` 与 `CHOICE` 不一致 → §13.11 必红。
理由很实际：这一版的核心工作量在量测脚本里，如果脚本可以随便写而没人核对它和
`ai_helper.question_types` 是否一致，那么「量过」就只是一句话。

另一条变异（A）值得单独记：去掉主语约束后，红的**不是** §13.1 的三条洞，
而是 §13.6 的「这个例句是从哪来的」—— 因为洞照样修好了，坏的是旁边那条。
这正是「只测洞、不测邻居」会漏掉的那类回归。
### 📦 V11.86 - 词库完整性对账：**装坏了要能看出来**

> V11.85 解决了「MSIX 能出包」和「词库落在用户目录」两件事，但留下一个售后空洞：
> 4.56 GB 的词库**装到一半**时，程序除了 SQLite 那句 `database disk image is malformed`
> 之外，什么都不会说。这一版补的就是这一句。

#### 1. 问题：最像「程序坏了」的那种坏法，恰恰没有任何提示

词库有三种坏法，前两种早就有话说：

| 坏法 | 现在的表现 |
|---|---|
| 根本没装 | `launcher` 弹窗「词库未安装」，并把三个候选目录列出来 |
| 装了但目录不对 | `--selftest` 打出 `data_source` / `data_candidates`（V11.85） |
| **装了、主库也在，只是短了一截** | **什么都没有** —— 用户看到的是英文的 `malformed` |

第三种才是现实里最常见的：830 MiB 的安装包要解出 4.56 GB 的库，中途磁盘满、
杀毒拦掉一个文件、用户点了取消。主库文件仍然存在，`launcher` 检查通过，服务照常起，
然后每一个查询都失败。

V11.85 其实已经把对账凭据做出来了（`data/DATA_VERSION.json`，9 个库的字节数 + sha256），
但**只有生成方，没有消费方** —— 装进包里给用户，程序却从来不读它。这一版补上消费方。

#### 2. 做法：`web_service/datacheck.py`（302 行，唯一出口）

三条硬约束：

1. **默认只比字节数**。`os.path.getsize` × 9，真实 `data/` 上实测 **2 ms**。
   sha256 走全量要 **96 秒**（实测 49 MB/s，瓶颈是磁盘），只能显式触发。
2. **没有清单不算缺陷**。源码模式、自己重建词库的开发者本来就没有
   `DATA_VERSION.json`；把这种情况判红，等于让每个开发者天天看红字，
   红字就没人看了。此时 `ok=True`、`manifest='missing'`，结论写「无法对账」。
3. **判据是「实际 < 应有」才算截断**。实际**更大**只记 `size_mismatch`：
   用户装的是更新一版词库、程序还没升级，是完全正常的状态。

清单里的 `path` 当**数据**处理，不当代码：绝对路径、盘符、`..` 一律拒绝，
记进 `unlisted` 并把结论判红 —— 对账只做 `getsize`，但「照着数据文件里写的路径
去访问任意位置」这个习惯不该进主流程。

#### 3. 三个出口，一份结论

结论只有 `datacheck.summarize()` 一处生成，三个出口都读它（不各写一套话术）：

| 出口 | 输出 | 用在什么时候 |
|---|---|---|
| `EtymologyRAG.exe --selftest` | `data_version` / `data_integrity` / `data_db_present` / `data_total_bytes`，有问题时再打 4 行明细 | 售后第一步，用户把这段贴过来 |
| `--selftest --deep` | 再逐库算 sha256，每算完一个打一行进度 | 怀疑内容被改过（字节数一样） |
| `GET /api/data-status` | 一行 `summary` + 结构化字段；`?detail=1` 给明细 | 用户能直接把 JSON 贴过来 |

退出码刻意分开：

| 码 | 含义 |
|---|---|
| 0 | 词库完好 |
| 4 | **没装**（主库不存在） |
| 6 | **装了但缺库或截断** —— 这一版新增，自动化能区分「没装」与「装坏了」 |
| 2 | 参数错误（`--deep` 裸用、`--port` 不是整数） |

`summarize()` 的四种结论：

```
ok(9/9, 4.56 GB, data=2026.10)
unknown（没有 DATA_VERSION.json，无法对账）
invalid（DATA_VERSION.json 读不出来：…）
FAIL(data=2026.10) truncated 1: unified_db/vocabulary.db; missing 1: cmudict.db
```

#### 4. 为什么不把 sha256 放进接口

全量 96 秒，而 `app.run` 的线程数有限 —— 用户手滑刷新两次就是两个 96 秒，
还会把别的请求一起拖住。所以路由**只比字节数**，并且显式返回
`hash_verified: false`：没验内容就不许暗示验过。要验内容走命令行。

#### 5. 数字

| 项 | 值 |
|---|---|
| 新增模块 | `web_service/datacheck.py` **302** 行 |
| 守卫 | `tests/check_datacheck.py` **562** 行 / **73 项** / 9 段 |
| 假绿检验 | `tests/_falsify_v1186.py` **251** 行 / **14 变异 / 14 命中** |
| 真实 `data/` 对账 | `ok(9/9, 4.56 GB, data=2026.10)`，**2 ms** |
| 守卫耗时 | **15.6 s**（重写前 3 分 52 秒，见 §6） |
| 路由 | **31 → 32** 条（`/api/data-status`） |
| 规模 | 105,395 → **106,642（+1,247）** |
| 冻结 exe | **11.86.0.0**（`PyInstaller` 2 分 53 秒）；**产物实测**打出 `data_integrity ok(9/9, 4.56 GB, data=2026.10)`，`--deep` 加上 `sha256 9 个`，退出码 0（1 分 45 秒） |
| 程序包 | `EtymologyRAG-Setup-11.86.0.0.exe` **16.6 MB** / 80.9 s（115 条 `Compressing:` = 114 载荷 + LICENSE；首次 36.3 s，重打时前一步刚扫完 4.56 GB，文件缓存被冲掉） |
| MSIX | `EtymologyRAG_11.86.0.0_x64.msix` **18.7 MB**（sha256 `dc230b03…`），119 文件回读 sha256 一致，已自签 |
| 词库包 | `EtymologyRAG-Data-2026.10.exe` **830.8 MB**，**不需要重打** —— 数据版本与程序版本无关 |

> 为什么要重打：这一版改了 `launcher.py`（新增四行自检）和 `web_api.py`（新路由）。
> 不重打的话，用户装到的还是 11.85，`--selftest` 里**根本没有** `data_integrity` 那几行 ——
> 「装完自己测一遍」就测不到本版的东西。冻结产物已用 `--selftest` 实跑确认：
> `data_version 2026.10` / `data_integrity ok(9/9, 4.56 GB, data=2026.10)` /
> `data_db_present 9/9` / `data_total_bytes 4893900800`。
>
> 这是**第二次**重打的产物。第一次打完后实跑 `--deep` 抓到编码崩溃（见 §9），
> 修的是 `_stream_shim.py` —— 它同样在冻结产物里，所以整条链又走了一遍：
> PyInstaller 2 分 53 秒 / ISCC 80.9 s / MSIX 65 s。
> 教训是「改了哪个文件，就按它会不会进包来算重打范围」：
> 打包层之外的改动可以不重打，`web_service/*.py` 里的每一行不行。

#### 6. 一个必须记下来的环境坑：夹具不能删

第一版守卫把夹具建在仓库的 `tests/_tmp_datacheck/`，每个用例前先擦干净，
跑完再删。结果 **67 项断言跑了 3 分 52 秒**，而且自己撞上
`safe-delete ... state lock timeout`。

原因是这台机器上每次 `os.remove` 都要过一层删除守卫：删 ~30 个小文件能把
30 秒的跑变成 4 分钟，而且不保证成功（`rm -f` 直接被拦）。

改法不是「绕过守卫」，而是**让用例本来就不需要删除**：

- 每个用例一个**独立子目录**（`states_ok` / `sizes_trunc` / `paths_escape` …），
  互不共享状态 —— 这比「先擦干净再写」更接近「每段自带夹具」；
- 需要「缺库」就 `drop=('oewn.db',)`（清单照列、磁盘不放），
  而不是写完再 `os.remove`；
- 需要「没清单」就 `manifest=False`，而不是写完再删清单；
- 夹具落到**系统临时目录**（`%TEMP%\etym_check_*`），跑完保留。

结果：**3 分 52 秒 → 15.6 秒**，同 67 项断言。

#### 7. 第 11 次「守卫被自己的注释判红」

`§7.8` 原本写 `'sha256' not in 路由源码`，而这条路由的**注释里就在解释**
「为什么不调 sha256_file」—— 守卫读到了那句解释，判自己红。

这是本项目第 11 次同类失误，改法仍是**看 AST 而不是看字符串**：
只找 `Call(func=sha256_file)` 和 `verify(deep=…)`。注释、文档字符串、
变量名都骗不过 AST。

顺带：假绿检验的变异 G（把 `summarize` 的 `if rep.get('ok')` 改成 `if True`）
报「未命中」—— 但它是**命中的**，只是打在 §3.5 / §3.9 / §4.3 而不是预期的
§5.3 / §5.4。原因是 `summarize` 对「无清单」「坏清单」是**早返回**，
变异只污染 FAIL 那一支。期望值改成事实，不改成「大概也算」。

#### 8. 规模与版本

`APP_VERSION` = `API_VERSION` = **V11.86**（第四十九次同步）。

规模 **105,395 → 106,642（+1,247）**：`web_service` **+434**
（`datacheck.py` 302 / `launcher.py` +38 / `web_api.py` +43 / `_stream_shim.py` +51）、
`tests` **+813**（`check_datacheck.py` 562 / `_falsify_v1186.py` 238→251）。
前端零功能改动，`app.js` 只改版本字符串。

#### 9. 实跑冻结产物抓到的真缺陷：窗口模式下 stdout 的编码

本版四个出口全是「给人看的字符串」，而**只有真跑冻结产物**才暴露的一个必崩点：
打包成 GUI 版（`console=False`）之后，用户按售后指引把自检结果**重定向到文件**，
程序当场崩溃。

`_stream_shim` 早就处理了「没有控制台」的情况（`sys.stdout is None` → 挂一个 UTF-8 的
内存流），漏掉的是**重定向**：这时 `sys.stdout` 不是 `None`，而是 Python 自带的
`TextIOWrapper`，编码取系统区域设置 —— 这台机器上是 **cp1252**：

```
ETYMOLOGY_NO_DIALOG=1 EtymologyRAG.exe --selftest --deep > 自检.txt
→  File "launcher.py", line 379, in selftest
   File "encodings\cp1252.py", line 19, in encode
   UnicodeEncodeError: 'charmap' codec can't encode character '\u4e2a' in position 67
```

`\u4e2a` 就是 `sha256 9 个` 里那个「个」。后果比崩溃本身更糟：崩之前打印的行都在，
崩之后的**全没了** —— 而最关键的正是后面那几行 `data_integrity`。

`tests/` 里的守卫永远发现不了这件事：在 venv 里管道运行就是 UTF-8。所以补丁与守卫一起加：

- `_stream_shim._harden(stream)`：**已经存在的流**也要加固。非 tty →
  `reconfigure(encoding='utf-8', errors='replace')`；tty → **只**改 `errors='replace'`，
  不动编码（控制台的代码页/字体是用户的，我们无权把它变成 UTF-8 再打出一堆方框）。
- 幂等：编码已经是 utf-8 就返回 `False`，不折腾。
- `check_datacheck.py` §9 六项：换掉 `sys.stdout`，用一个真正是 cp1252 的 `TextIOWrapper`
  造出「重定向」现场；假绿检验变异 **N** 去掉 `_harden` 调用 → §9.3 / §9.4 必红。

修完再跑同一条命令（同样重定向到文件）：

```
  [1/9] sha256 unified_db/vocabulary.db
  …
  [9/9] sha256 wordfreq.db
data_integrity             ok(9/9, 4.56 GB, data=2026.10, sha256 9 个)
→ rc=0，1 分 45 秒（sha256 96 秒 + 启动退出）
```

> 教训：**「守卫全绿」不覆盖「产物能跑」**。本版新增的四行自检，前面有三节都是靠
> `check_datacheck.py` 断言的；真把产物跑起来，一分钟内就崩了。
> 凡新增「用户会直接看到或保存」的输出，**跑一次冻结产物 + 重定向**才算验过。

#### 10. 没验证的（诚实声明）

- **两个包都没在这台机器上真装过**：非管理员、开发人员模式关。
  「装完落在 `%LOCALAPPDATA%\EtymologyRAG\data`、启动接上、`--selftest` 出 6」这条链
  是**由代码与 Inno 的展开规则推出来的**，不是实测结论。
- `truncated` 判据只在夹具上验过，**没有一次真实的「4.56 GB 拷到一半」**。
- `/api/data-status` 没在 MSIX 版里跑过：MSIX 下 `data_root()` 指向用户目录，
  靠的是 V11.85 的候选探测，同样是推出来的。

---

### 📦 V11.85 - MSIX 打包：**程序进包、词库不进**（词库落点改成候选探测）

> 上一版把搜索从 1,468 ms 压到 5.6 ms；这一版换的是**分发方式**。
> 所有数字来自本机实测（`docs/MSIX_PACKAGING.md` §6 有完整清单，可复现）。

#### 1. 为什么是 MSIX，以及为什么词库**不**进包

| 目的 | MSIX | Inno 安装包 |
|---|---|---|
| 防「改个名当成自己的」 | 包**必须签名**，Publisher 与证书绑定，改一个字节签名就失效 | exe 谁都能重打包 |
| 干净卸载 | `Remove-AppxPackage` 连文件/注册表/开始菜单一起收 | 靠 `[UninstallDelete]` 手工维护 |
| 升级 | 包身份 + 版本单调递增，系统认「同一个应用的下一版」 | 只能靠 AppId 猜 |
| 商店上架 | 唯一支持格式（`.msixupload`） | 需要另做 |

代价三条，都得认：
· **MSIX 必须签名才能装**，旁加载也一样（自签要先把公钥装进「受信任人」，管理员一次）；
· 安装目录 `C:\Program Files\WindowsApps` **只读**；
· 4.5 GB 主库不能进包 —— 每次升级重写一遍，用户还没法自己换库。

> 顺带纠正一个流传的说法：**25 GB** 才是整包上限，**单文件 4 GiB** 那条限制
> 只针对 **PE 文件签名**（exe/sys），不是 MSIX 内容。所以词库不是「装不进」，
> 是「装进去就废了」（只读 + 每次升级重拷 + 用户换不了库）。

#### 2. 一条命令

```bat
venv\Scripts\python.exe build\windows\make_msix.py --dev-cert        :: 本机验证
venv\Scripts\python.exe build\windows\make_msix.py --pfx cert.pfx --pfx-password *** --timestamp http://timestamp.digicert.com
```

产物 `build\windows\_out\msix\EtymologyRAG_11.85.0.0_x64.msix`（**18.7 MB**）。
未签名时文件名带 `-unsigned` —— 不是美化，是防止「试出来的包」被当成分发件。

包内只有四样：`AppxManifest.xml` + `Assets\*.png`（44/150/50 三种尺寸）+
`EtymologyRAG\`（PyInstaller 全部产物）+ `LICENSE.txt`（AGPL 分发必须带）。

`precheck()` 里有一条**硬闸**：staging 出现 `data/`、`vocab_user.db`、
`translation_tm.db`、`dbkey.hex` → 拒绝打包。不是提醒，是失败。

#### 3. 签名 = 发布者一致性检查（实测）

`Publisher` 必须与证书 `Subject` **逐字符相同** —— 这是 Windows 的规矩，
不一致时 `signtool sign` 直接失败（AppxPackaging `0x8007000B` / 事件 150）。

实测：自签证书 `CN=EtymologyRAG contributors`
（SHA1 `C297929C6A6737454867DF53889308D18CA2D3B0`，1 年有效）签 11.85 包
→ `Successfully signed`。**这一步成功就等于证明了清单的 Publisher 与证书一致**
—— 不一致根本拿不到这个「成功」。

`signtool verify /pa` 的结果是「**签名完整，但根证书未受信**」。这不是包坏了：
自签证书的根不在系统信任列表里，`install_dev.ps1` 才会把它（只装**公钥**）
放进 `LocalMachine\TrustedPeople`。两种结果在脚本里分开判：
`ok` / `untrusted_root`，第三种（签名真的坏了）才报错。

#### 4. 词库落点：从「写死 exe 旁边」改成候选探测（**后端真改了**）

MSIX 版程序在 `WindowsApps`（只读，包里也没有词库），原来那句
`os.environ[...] = <exe 目录>\data` 于是指向一个永远不存在的地方 ——
装完第一次启动就是「词库未安装」，而用户明明装了。

`launcher.data_candidates()` 按顺序探测，谁有主库就接谁：

| 顺序 | 位置 | 谁在用 |
|---|---|---|
| 1 | `<exe 目录>\data` | 便携版 / Inno 安装版（V11.80 以来的行为，**不变**） |
| 2 | `%LOCALAPPDATA%\EtymologyRAG\data` | MSIX 版（推荐） |
| 3 | `%LOCALAPPDATA%\Programs\EtymologyRAG\data` | 词库包装在默认位置、程序却是 MSIX 版 |

`--data-dir` 与 `ETYMOLOGY_DATA_DIR` 仍然**压过**这三条（显式指定永不探测）。
一个都没有时：MSIX 装法把默认值给用户目录，弹窗里三个候选一起列出来
—— 不能把人指向 `WindowsApps`，那地方塞不进去。

`--selftest` 多两行 `data_source` / `data_candidates`：售后第一问「我词库装了没」
看这两行就答完。

实测（冻结后的 exe，把 `ETYMOLOGY_USER_DIR` 指到一个带词库的临时目录）：

```
data_dir(env)              …\Temp\tmp.uNtEkd0myG\data
main_db_exists             True
data_source                found
DATA_DIR_OK                OK
```

#### 5. 守卫与假绿检验

`tests/check_msix.py` **85 项**，七段：身份与版本 / 清单 / 资产 / 打包脚本纪律 /
产物（有才跑）/ 词库落点 / 安装脚本。
`tests/_falsify_v1185.py` **11 变异 11 HIT**（每个变异都打中该红的那一条）。

最有价值的三条判据：
· §2.2 **XML 注释里不许出现 `--`** —— 我们第一版就在注释里写了 `--selftest`，
  `makeappx` 报 `C00CEE23` 指到那一行；
· §2.18 **清单引用的图标集合 == 生成器清单**（多一个白打、少一个装不上）；
· §5 **回读包内容逐文件比 sha256**（119 个文件），并核对 `AppxBlockMap.xml`
  确实点到每一个载荷文件。

#### 6. 实测数字

| 项 | 值 |
|---|---|
| Windows | 10.0.19045.6466，当前会话**非管理员**，开发人员模式**关** |
| SDK | `KitsRoot10 = F:\`（不在默认的 `C:\Program Files (x86)\Windows Kits\10`），makeappx **10.0.26100.9457** |
| staging | **33.5 MB / 119 个文件**（V11.83 之后多出 `sqlcipher3` 的 DLL） |
| 包 | **18.7 MB**，打包（含回读校验）**≈18 s** |
| 图标 | 44×44 6,054 B / 150×150 58,096 B / 50×50 7,692 B |

#### 7. **没验证**的三件事（诚实清单）

本机没有管理员权限、开发人员模式是关的，所以「装一次」这件事做不了：

1. `install_dev.ps1` 真装 → 开始菜单出图标、点开能起服务、`--selftest` 能跑；
2. MSIX 装法下 `%LOCALAPPDATA%` 是否被重定向（理论上 FullTrust 不做文件虚拟化，要实测）；
3. 装 11.85 再装 11.86，确认版本单调递增被识别成升级。

已验证到的是：包结构、清单语义（`makeappx` 做**完整**校验）、119 个文件字节一致、
块映射覆盖齐全、签名成功（=Publisher 一致）、签名完整性可校验、冻结版 exe 的词库探测。

#### 8. 踩过的坑（全部钉进 `check_msix.py`）

| 坑 | 症状 |
|---|---|
| XML **注释**里出现 `--` | `C00CEE23`，报错行是注释里那行 |
| `windows.appExecutionAlias` 放 `uap` / `uap10` | `C00CE169`：那两个命名空间的枚举里都没有它，必须 **uap5** |
| MSIX **百分号编码**文件名 | 包里是 `Lorem%20ipsum.txt`，直接比名字会「缺一个多一个」 |
| 块映射用**反斜杠** | `Name="EtymologyRAG\…"`，用 `/` 比会全判「没覆盖」 |
| `makeappx unpack` 解到**已存在**目录 | 挂死：6 分钟无输出、进程不退出、RSS 不动。改用 `zipfile` 直读 + 一律 `timeout` |
| `certreq` 输出的 PEM 标签 | 写的是 `NEW CERTIFICATE REQUEST`，**内容却是证书**；按标签判断会以为失败 |
| `certutil` 不覆盖导出文件 | `0x80070050`（`ERROR_FILE_EXISTS`），重跑必踩 → 先导临时名再 `os.replace` |
| `certutil -store My "<主题名>" out.cer` | `0x80070057`：certid 只接受索引/序列号/哈希，**不接受主题名** |
| `signtool verify /r <文件>` | `/r` 接的是**主题名**不是路径 |

另外两条是这个仓库的老朋友，这版又各踩一次：
· **判据读到自己的说明文字**（第 9 次）：`'rmtree' not in src` 被
  「为什么不 `shutil.rmtree()`」这句注释判红；`'__file__' not in src` 被
  docstring 里「本文件零 `__file__`」判红。两处都改成 **AST 数真的调用**。
· **假绿检验的变异本身是失效的**：变异 A 把 Publisher 写死成**同一个** CN
  （等于没变，守卫当然绿）；变异 J 只改了 2/3 处 `TrustedPeople`，
  提示行漏网；变异 B/F 用 `\r\n` 锚点去匹配 LF 文件（命中 0 次）。
  这三个「未命中」都不是守卫的功劳，是变异写错了 —— 修完 11/11。

#### 9. 规模与版本

`APP_VERSION` = `API_VERSION` = **V11.85**（第四十八次同步）。
规模 **103,980 → 105,395（+1,415）**：`tests` **+1,347**（`check_msix.py` 460 /
`_falsify_v1185.py` 237 / `check_data_pack.py` 424 / `_falsify_data_pack.py` 226）、
`web_service` **+66**（`launcher.py` 词库候选）、前端 js **+2**（版本注释）。

⚠️ 量测口径**不含** `build/` 与 `docs/` —— 所以本版最主要的新代码
（`make_msix.py` **699** + `gen_assets.py` **322** + `make_data_version.py` **234**）
没有计入合计。按「包含打包脚本」的口径，本版实际新增 **约 2,670 行**。

#### 10. 同日补记：词库包落地（这一条改的是**用户机器上的落点**）

V11.85 当天先出了 MSIX，随后才把词库包真的构建出来，两件事中间发现一个
**只有放到 MSIX 用户机器上才会暴露**的问题，修法值得单独记：

- **词库包原来固定装到 `{app}\data`**（`{app}` = `%LOCALAPPDATA%\Programs\EtymologyRAG`），
  并在 `InitializeSetup` 里查注册表 `Uninstall\{AppId}_is1\InstallLocation` 找程序目录。
  MSIX 版的程序在 `WindowsApps\` 下、那个键根本不存在 → **词库包直接弹窗退出**；
  就算放行，`WindowsApps` 也是只读的，4.56 GB 写不进去。
- **修法是换落点，不是加分支**：词库包固定装到 `%LOCALAPPDATA%\EtymologyRAG\data`，
  它正好是 `launcher.data_candidates()` 的**第 2 条**，Inno 版 / MSIX 版 / 便携版都从这里读。
  于是 `InitializeSetup` 整段删掉（没有前置条件要检查），
  `DisableDirPage=yes` 留着（改路径就落到候选表外面）。
- **没有迁移负担**：这个词库包在今天之前**从没构建出实体**（`_out/installer/` 里
  一个 `-Data-` 文件都没有），所以不存在「老用户装在旧位置」。
- **新落点与用户数据同目录**：`%LOCALAPPDATA%\EtymologyRAG` 里还有单词本 / 翻译记忆 /
  日志 / `ai.json`，所以卸载代码只许删 `{app}\data`；`DelTree({app})` 是事故。
  `check_data_pack.py` §3.5/§3.6 钉住这条，变异 G 验证它真的会红。
- **顺带修掉一个一直存在的版本资源问题**：两个 `.iss` 都没写 `VersionInfoVersion`，
  Inno 只把版本写进**字符串**字段，`VS_FIXEDFILEINFO` 是 `0.0.0.0`
  （11.79 / 11.80 / 11.81 三个包实测全是），后果是资源管理器
  「属性 → 详细信息」里 **File version 是空的**。显式写上之后数值与字符串都对。

`data/DATA_VERSION.json`（`build/windows/make_data_version.py`，234 行）也在这天补上：
9 个库的字节数 + sha256，版本号从 `.iss` 的 `#define DataVersion` 读（**不另存一份**），
`--check` 重算比对、`generated_at` 不参与比较。
本机实测 sha256 吞吐只有 **49 MB/s**（瓶颈是磁盘），全量 4.56 GB 约 **104 秒**。

---

### ⚡ V11.84 - 前缀搜索：`LIKE 'p%'` 换成区间扫描（**262 倍**）

**问题不是「LIKE 慢」，是 LIKE 用不上索引。**
本节所有数字来自 `tests/measure_search_prefix.py`（产物 `tests/report_search_prefix.json`，
**不进库**）；`tests/check_prefix_search.py` 45 项钉判据，`tests/_falsify_v1184.py` 10 变异。

#### 1. 先量：`/api/search` 一直在整表扫

| 写法 | 执行计划 | 中位 | p95 |
|---|---|---|---|
| `word LIKE 'ru%'` | `SCAN words USING COVERING INDEX` | **1,468 ms** | 1,965 ms |
| `word >= 'ru' AND word < 'rv'` | `SEARCH ... (word>? AND word<?)` | **5.60 ms** | 6.58 ms |

同一个库、同一条 LIKE，**只把连接级 `case_sensitive_like` 打开**，计划立刻变成 `SEARCH`
—— 这就是根因：LIKE 默认大小写不敏感，而 `idx_words_word` 是 BINARY 排序，
**为字节比较建的索引服务不了「不区分大小写」的比较**，于是只能整表扫 238 万行 / 141 万词。

两个必须一起看的边角：`a` 开头只要 1.88 ms（词就在索引最前面，`LIMIT 10` 立刻凑满），
`z` 要 1,965 ms —— **用户搜冷门首字母时最慢，正是最需要快的场合**。

**没有去打开那个开关**：它是连接级的，`oewn.py` 里 `name LIKE 'idx_%'` 那类查询会跟着变语义，
而我们不是 LIKE 的所有者。

#### 2. 判据是「开区间上界」，不是「后面加个通配符」

```
s.startswith(p)  ⟺  p <= s < p[:-1] + chr(ord(p[-1]) + 1)
```

三个坑都写进守卫了：

- **跳过代理区**：`chr(0xD800)` 不是合法字符，UTF-8 编不出来，绑到 SQLite 直接
  `UnicodeEncodeError`（§2.5）；
- **U+10FFFF 结尾给不出上界** → 退回 `LIKE`（`FALLBACK_SQL`），宁可慢也不给错答案（§2.2 / §2.3）；
- **不许用 `p + '\uffff'` 这种土办法**：它把 `ab` 的上界算成 `ab\uffff`，`abc` 比它大、
  被关在区间外 —— 搜索框里就少一批词，而且**不会报错**（假绿检验的变异 A 就是它）。

§2 拿 **386 个前缀**（每个词的每一个前缀 + 中文 / emoji / 引号 / 300 字符 / U+10FFFF 结尾）
逐个比对「区间结果 == `startswith` 结果」—— 不靠推导，靠穷举。

#### 3. 顺手收掉两个毛病（都在同一个端点上）

- **`q=%` / `q=_` 是 LIKE 的通配符**：旧写法 `q=%` 返回 10 个跟输入毫无关系的词。
  现在按字面处理 —— `q=%` 真的给你以 `%` 开头的词（语料里真有 6,172 个非 a–z 开头的词，
  所以这不是空集）。
- **`limit` 以前直连 SQL**：`limit=abc` 抛 `ValueError` → 500；`limit=1e8` 把 141 万词全吐出来。
  现在夹到 **[1, 200]**（`clamp_limit`，夹取放在 `prefix_search` 里 —— 它是这条 SQL 的一部分）。

#### 4. 改了哪些地方

- **新模块 `web_service/prefix_search.py`（140 行，唯一出口）**：`normalize` / `upper_bound` /
  `bounds` / `clamp_limit` / `query_prefix`；
- `/api/search` 改走 `query_prefix`，连接用 `try/finally` 关（以前的异常路径会漏连接）；
- `ai_helper.query_same_slot_words` 的**前缀**分支同上；
  **后缀分支（`LIKE '%x'`）不动** —— 没有倒排索引，天生 SCAN，`LIMIT` 让它在常见后缀上提前收工；
- `tests/check_prefix_search.py` 45 项（§1 AST 看被执行的 SQL / §2 穷举 / §3 真库 /
  §4 limit / §5 端点 / §6 **密文连接**）、`tests/_falsify_v1184.py` 10 变异 10 HIT、
  `tests/measure_search_prefix.py`（数字的唯一来源）。

§1 用 AST 而不是正则：本项目栽过 8 次「守卫读到自己写的注释」。而且 §1 判的不是 SQL 文本，
是**绑定值的方向** —— `x + '%'` 判红、`'%' + x` 放行，因为两处 LIKE 的 SQL 长得一模一样。

#### 5. 数据不变量（这条错了一切都白搭）

**141 万词里含大写字母的 0 个**（§3.1，238 万行全扫，2.7 s）。区间是区分大小写的字节比较，
所以入参必须 `lower()`；哪天词库混进大写词，`lower()` 过的入参会**静默漏词**。
守卫盯的就是这条，`_falsify` 的变异 B（去掉 lower）会让它红。

#### 6. 等价性：不是「看起来一样」

13 个前缀的词数逐条相等（`a` 84,776 / `s` 146,536 / `un` 28,531 / `th` 11,499 …），
其中 10 个前缀连**全表词表与顺序**都逐条相同，不一致 0 个；
边界 15 项里**非预期差异 0 个**（`%` / `_` / 空串的差异是第 3 节说的行为变化，逐条标注过）。

#### 7. `API_VERSION` = **V11.84**

后端真改了（新增模块），两套号同步。

---

### 🎛 V11.79 - AI 设置弹窗：把四种模式搬到界面上（**纯前端**）

**这一版一行后端代码都不改**，只把 V11.78 已经做出来的四态（`auto` / `local` / `online` / `off`）
变成用户点得到的东西。在此之前，想换模型只有一条路：**编辑 `ai.json` 或记七个命令行参数**。

#### 1. 是什么

顶栏多一个「⚙️ AI 设置」按钮（带一个 `on`/`off` 状态点，直接绑既有的 `aiEnabled`），
点开是一个 760px 弹窗，含**四块**：

| 块 | 内容 |
|---|---|
| 当前状态 | 模式 / 模式来源（CLI·文件·默认）/ 实际生效后端 / Key 是否已设置 / 降级告警 / `notes` / 配置文件路径 |
| 模式选择 | 4 张单选卡：`auto`（默认，本地→在线→无）/ `local` / `online` / `off` |
| 服务商预设 | 7 条下拉：本地 Ollama、自定义、OpenAI、DeepSeek、通义千问、Kimi、智谱 GLM；「套用到表单」只填地址与模型名，**不填 Key** |
| 地址与密钥 | 本地 `base_url` / `model`；在线 `base_url` / `model` / `api_key`（`type="password"`） |

动作按钮 5 个：**测试连接**、**保存**、**清除配置**、**重新读取**、**关闭**。

`app.js` 只加了一个 `aiSettings` reactive 对象（16 个字段）与一行 `ctx.aiSettings`；
所有逻辑在 **`ai-settings-module.js`（318 行）** —— 沿用既有约定：模块只暴露 `createXxxModule(ctx)`，
不自己建 ref，互不调用只走 `ctx`。

#### 2. 四条硬边界（都是「做不到」而不是「不去做」）

| # | 边界 | 实现方式 | 守卫 |
|---|---|---|---|
| 1 | **Key 不落地** | 不写 `localStorage` / `sessionStorage` / cookie；保存成功与关闭弹窗都 `apiKey = ''` | §4.1 关键词 + §4.3 全库 `sk-` 扫描 + §4.4 仅 3 个文件可提 key |
| 2 | **不直连第三方** | 模块内 **0 个 `fetch`**，全走 `api.js` 的 `AIConfigAPI`；`AIConfigAPI` 的 URL 只有 `API_BASE + '/api/…'` | §1.1 出站调用无绝对 URL、§2 无模型协议路径、§6.1 模块内无 fetch |
| 3 | **Key 不回显**（不是「回显打码」） | 后端 `describe()` 连长度都不给，前端**没有真 key 可截** → `MASK` 是常量 `'••••••••'` | §7.1 常量无字母数字、§7.2 无 `slice/substring/substr`、§5 模板只认那一个 input 标签 |
| 4 | **「测试」≠「保存」** | 见 §3 | §8.2 / §8.3 / §8.4 |

厂商域名只允许出现在 `PRESETS` 数组里且必须 `https://`（§3.1 / §3.2）—— 这一条是
**反向约束**：以后谁在别处硬编码一个 `https://api.openai.com` 兜底，守卫立刻红。

#### 3. 两处必须对用户说实话的地方

**① 「测试连接」会临时生效。** 后端没有独立探针接口，只能 `POST /api/ai/config` 带
`persist: false` —— **不写盘，但立即改变运行中的解析链**。所以测试完弹出的不只是「连通 / 不通」，
而是一条黄色警示：**「已临时生效、未写盘，重启后回到配置文件里的设置」**，由 `testApplied` 控制。
把它做成一个「只读探测」的样子是撒谎。

测试结果按**后端逐个**列（`chain[]` 里每条的 `name / ready / reason / detail / model_pulled / ms / cached`），
因为「在线通但本地没拉模型」和「本地通但在线 Key 过期」修法完全不同 —— 只报一句「连接失败」
等于让用户去猜。

**② 「清除配置」清不干净。** 后端对 `local.model` / `online.model` 的空串返回 **400**，
所以前端只能发 `{ mode: 'auto', clear_key: true }`：**清掉 Key、模式退回 `auto`，地址与模型名仍留在
`ai.json` 里**。`window.confirm` 的文案把这件事写明，而不是叫「恢复默认」。

同理，`_buildBody()` **只塞非空字段** —— 空串发过去就是 400，这不是「留空表示不改」的语义。

#### 4. 后端的 403 要原样透出

`POST /api/ai/config` 只接受**本机回环**（`_is_loopback_addr`），否则 403 + 中文原因。
`AIConfigAPI.saveConfig` 在 `!response.ok` 时抛 `data.error`（后端原文），
**不是** `'保存失败: ' + status` —— 否则用户看到「保存失败: 403」永远猜不到是「你从局域网访问的」。

#### 5. 守卫与假绿

`tests/check_ai_settings_frontend.py`：**10 节 44 项**，全部是**源码级静态断言**
（出站目标 / Key 不持久化 / 掩码为常量这三件事**运行时观察不到**，只能钉源码）。

为此手写了两个解析器：`strip_js_comments()`（状态机，保留字符串内容、只认字符串外的 `//` `/* */`）
与 `call_args()`（括号配平取第一个实参，能穿过 `fetch(API_BASE + '/api/x/' + encodeURIComponent(w))`）。
**这个仓库已经被「守卫读到自己注释」咬过三次**，所以不能省。

`tests/_falsify_v1179.py`：**10 个变异 10/10 HIT**（A 去掉 `persist:false` → §8.2；
B `MASK='sk-123456'` → §7.3；C 模板回显 key → §5.1；D `getConfig` 打 deepseek → §1.1；
E 清除时多带 `online` → §9.4；F 模块里出现字面 `fetch` → §6.1；G `PRESETS` 外出现厂商域名 → §3.1；
H `@click` 打错名字 → §10.1；I `MASK = apiKey.slice(0,4)` → §7.1；J key 输入框改成 `type="text"` → §5.4）。

⚠️ **本版两次自我纠错**：
- §4.1 第一版把 `vocab-sync.js` 的 `setItem(TOKEN_KEY)` 判红了 —— 那是**云同步登录令牌**，不是模型 Key。
  收窄到 `api[_-]?key|apikey|ai[_-]?key`。放宽到「看到 `token` 就红」的正确结局是这个守卫被永久关掉。
- J 先是**假绿**：变异把 `type="password"` 改掉了，但 §5.3/§5.4 查的是**整个 html 文件**，
  云同步面板里还有一个 password 输入框顶着。改成 `_key_input_tag()` **只定位 `v-model="aiSettings.apiKey"`
  的那一个标签**，J 才真的红。**「文件里有 password」不等于「Key 输入框是 password」。**

⚠️ `_falsify_v1179.py` 与 `_falsify_v1178.py` 一样接管了 `SIGINT`/`SIGTERM` 走 `_restore_all()`
—— V11.75 真实发生过「假绿脚本批量跑被信号杀在中途，改坏留在生产代码里」。
**这类脚本一个一个跑，不要 `for f in …`。**

#### 6. 后端不动 → 版本号分叉

`APP_VERSION = 'V11.79'`，`API_VERSION` **停在 V11.78**。两版之间没有新增/修改任何路由契约，
硬把 `API_VERSION` 推到 V11.79 会让「接口版本」这个数字失去意义。
**这是 V11.19 起两套号第四次分开**（前三次 V11.46 / V11.48 / V11.67），不是漏改。

规模 **93,706 → 95,431**（+1,725 = 前端 js **+407**「模块 318 + `api.js` +56 + `app.js` +33」/
css **+393** / html **+168** / `tests` **+757**「`check_ai_settings_frontend.py` 538 +
`_falsify_v1179.py` 219」）。`ctx` 依赖面 **179 → 180 点**（新增一条
`ai-settings-module.js → checkAIStatus`：保存后要刷新对话页状态）。

---

### 🔌 V11.78 - 三种 AI 模式兼容：`off` / `local` / `online`（+ `auto` 降级链）

**这一版把「有没有模型」从一个散在各处的隐含假设，变成一个显式、可配置、可探测、可降级的状态。**
以前它的表现是：`ai_helper` 直连 `11434`、Ollama 没开就抛异常、界面上一句「⚠️ 无法连接」——
用户既分不清这是**配置错了**还是**真出故障**，也**没法主动选择「我不要模型」**。

#### 1. 是什么

新增 **`web_service/ai/` 包**（模块 docstring 明写边界：**⚠️ 本包不碰数据库、不碰 prompt**）：

| 文件 | 行数 | 职责 |
|---|---|---|
| `ai/config.py` | 413 | `MODES`、`MODE_OFF`、`DEFAULT_MODE`、`AIConfig`（`__slots__`）、`load_config()`、`save_config()`、`apply_cli()`、`clean_base_url()` |
| `ai/providers.py` | 708 | `ProviderError`、`OffProvider` / `LocalProvider` / `OnlineProvider`、`build_chain()` / `resolve_chain()`、`Resolution`、真探针 |
| `ai/__init__.py` | 60 | 门面，只做 re-export（外部一律 `from ai import …`） |

**四态，不是三态**：`--ai off|local|online|auto`。`auto` = **本地 → 在线 → 无 AI** 的降级链，
而且**是默认值** —— 双击启动、什么都不配，行为与 V11.77 完全一致，不会因为升级突然没模型。

**七个新启动参数**（全部 `default=None`，理由见 §2）：`--ai`、`--ai-model`、`--ollama-url`、
`--ai-base-url`、`--ai-online-model`、`--ai-key`、`--ai-timeout`、`--ai-config`。

**两个新路由**：`GET /api/ai/config`（只读，key 打码）、`POST /api/ai/config`（**仅本机回环**）。
`/api/ai/status` 的响应体重写，多出 `mode / active / enabled / degraded / degrade_reason / chain /
online{configured,base_url,model,key_set} / config_path / probe / warmup`。

**没有新库、没有新前端模块。**

#### 2. 三件必须做对的事

| # | 规则 | 做错的后果 | 守卫 |
|---|---|---|---|
| 1 | **CLI > `ai.json` > 默认**，唯一实现在 `apply_cli()`；判别式是 **`None` = 没传** | 七个参数里任意一个留了非 `None` 的 `default` → 文件里设的模型**每次重启都被悄悄冲掉**，而且不报错 | §2.11 起真进程、§2.12 CLI 覆盖文件 |
| 2 | **key 只写不读** | `describe()` / `/api/ai/status` / `GET /api/ai/config` 一律只报 `key_set: true/false`，**连长度都不报**；`save_config(persist_key=False)` 是默认（一次性的 `--ai-key` 不该落盘），只有 `POST /api/ai/config` 传 `True` | §3 五路（对象 / 文件 / 真 HTTP / 启动日志 / `_is_loopback_addr` 表） |
| 3 | **探针是真探针**，不是把配置回显一遍 | `GET {local}/api/tags`、`GET {online}/v1/models`，`PROBE_TIMEOUT=1.5`、`PROBE_TTL=10` 秒缓存、改配置 `reset_probe_cache()`。把假服务关掉 `ready` 必须翻 `False` | §6.3 起 |

`LocalProvider.probe` 还区分两件**修法完全不同**的事：**`model-missing`**（Ollama 在跑、模型没拉）
与 **`unreachable`**（服务根本不在）。

#### 3. `degraded` 的语义

`Resolution` = `mode, active, chain, degraded, reason, cached, probed_at`。
**`degraded` 只在「要的不是拿到的」时为真** —— 主动选 `off` **不算降级**，不报红、不道歉。
降级必须**说出来**（`degraded: true` + 人话 `degrade_reason`），不许静默切换。
`online` 模式没配 base_url/model 时会**降到本地**并在 `notes` 里说明，而不是抛异常。

⚠️ **loopback 必须绕系统代理**：`_session_for()` 对 `127.0.0.1 / localhost / ::1 / 0.0.0.0`
设 `trust_env = False`。本地代理一开，探测 127.0.0.1 就报 `unreachable` ——
于是「Ollama 明明在跑」被判成没模型、**整站静默降级，还没有任何地方报错**。

#### 4. 「无 AI」是一等公民，不是异常分支

| 断言 | 证据 |
|---|---|
| `/api/search`、`/api/word/<w>` 在 `off` 与 `local` 下**逐字节相同** | §4 起两个进程 dump 后 byte-compare |
| 模板 / 术语表 / 翻译记忆 / 词条直查**照样工作**（这四层都不需要模型） | §7 逐层验证 |
| 假 Ollama 的**调用次数 delta = 0** | §7 计数器 |
| `/api/ask` 返回 **`answer: null` + `answer_available: false`（HTTP 200）** | §4 形状断言 |
| `--warm-translate on` + `--ai off` ⇒ `warmup.state == 'unavailable'` | §4 |

- `answer` 为 `null` 与「⚠️ 失败文本」是**两件不同的事**，前端据此给不同文案 ——
  「库内已检索到：关键词 … ｜ 可引用条目 N 条 ｜ 耗时 …」，而不是一句报错。
  `citations` / `morphology` / `keywords` 在两种情况下都照旧填。
- **`AI_HELPER is None`（import 失败）与 `ai.enabled == False`（没后端 / 模式 off）必须分开**：
  前者 400（服务真坏了），后者 200/503 + 明确原因。以前都压成 400 + 「装 Ollama 三步」，
  对 `--ai off` 的用户是**纯误导**。
- **`start_warmup()` 在 `off` / 仅在线模式下直接 `unavailable`** —— 没有本地模型就别起一个
  注定失败的后台线程。

#### 5. `'off'` 有两个含义了

`--xxx-db off`（关掉一个库）与 `--ai off`（没有模型）毫无关系。为让
`check_db_switch.py` 那条「除 `db_switch.py` 外不许出现 `== 'off'` 字面量」的 AST 规则
**保持锋利**（而不是把它改松 —— 松了就再也拦不住第 8 处手抄），AI 侧一律比
`ai_config.MODE_OFF` / `OffProvider.name` / `ai.providers.REASON_OFF`。
这是本版唯一一次「为了让守卫不改」而调整生产代码形状的地方。

#### 6. 守卫与假绿

`tests/check_ai_modes.py`：**9 节 108 项**。§1 模式解析（含 `apply_cli` 的 `ValueError` 单元断言
与端到端 `error:` + `必须`）、§2 优先级、§3 key 不外泄、§4 两进程逐字节对比、
§5 降级链、§6 真探针 + 缓存、§7 翻译链路、§8 单一事实源（`ast` + `tokenize`）、§9 请求形状。

`tests/_falsify_v1178.py`：**10 个变异 10/10 HIT**（A `--ai-model` default 退回 `'qwen2.5'` → §2.11；
B `persist_key=True` → §2.8；C `describe()` 泄露 key → §3.1；D `/api/ask` 不可用时 400 → §4.9；
E 本地链丢掉 online → §5.4；F `probe` 恒 ready → §6.3；G 503 回原文 → §7.4；
H `web_api` 里写死 `/api/chat` → §8.1；I 不带 `Authorization` → §9.11；J 不校验协议 → §1.6）。
每个都验三件事：退出码翻转、**打中指定的 §编号**、md5 逐字节还原。

⚠️ **本版两次「自己造假绿」，都是自我纠错掉的**：
- §8.3 / §8.6 第一版是**纯子串扫描**，把我**自己写的 docstring** 也扫了进来（文档里合法地提到
  `deepseek` / `moonshot` / `/api/chat`）→ 改成用 `ast` 收集 docstring 行、再拿 `tokenize` 的
  STRING token 过滤掉。**守卫生来就在读源码，它读不懂注释与字符串的区别就会咬自己。**
- 假绿 A 原本 0 红（变异打在 §2.3 根本不管的地方）、J 打错编号（`--help` 的 usage 文本里也有 `http://`）
  → 补 §2.11 / §2.12 两个**真起进程**的断言，并把 §1.6 改成 `apply_cli` 的单元断言。
  **「守卫红了」不等于「守卫红对了地方」。**

⚠️ **工具坑（又一次）**：在 bash heredoc 里写 python 补丁脚本时，`":\n"` 里的反斜杠被 heredoc 吃掉，
七个替换全变成 `:/n`，`SyntaxError: invalid syntax`。**脚本要先落成文件再跑，别把转义嵌进 heredoc。**

**后端动了、前端也动了** → `API_VERSION` = `APP_VERSION` = **V11.78**（第四十四次）；
规模 **90,701 → 93,706**（+3,005 = `web_service` **+1,742**「`ai/` 1,181 + `ai_helper.py` +177 +
`web_api.py` +384」/ `tests` **+1,205**「`check_ai_modes.py` 925 / `_falsify_v1178.py` 245 /
`check_warmup.py` +35」/ 前端 js **+58**）。同步改动：`check_warmup.py` 的 `FakeHelper` 补 `chain`
（接口真变了，该改的是桩），`check_translate_ledger.py` §7.3 的 `hit('fail')` 位置回归到 `return` 前。

---

### 🛤 V11.77 - 路径收成一条出口：`paths.py`（资源根 / 用户可写目录 / 日志 / 两个可写库）

**这一版不改任何查询逻辑，只回答一个问题：一个路径该在哪算。**
13 个模块各自写过同一行 —— `root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))`，
实测 **19 处**。它有个很坏的属性：**源码运行时永远是对的**（`__file__` 就在 `web_service/` 里，
`dirname` 两次正好是仓库根），所以开发期一次都不会暴露；只在两种场合炸 ——
**打包后**（`__file__` 在 `_internal/` 里，再 `dirname` 两次就跑出安装目录）、
**装进 Program Files**（普通用户不可写，日志 / 单词本直接抛异常）。

**新增 `web_service/paths.py`（唯一实现）**：

| 函数 | 语义 | 可写 | 默认 |
|---|---|---|---|
| `resource_root()` | 程序自带的只读资源根 | 否 | 源码树根 / PyInstaller `_MEIPASS` |
| `data_root()` | 只读词库目录 | 否 | `resource_root()/data` |
| `user_dir()` | 用户数据（配置 / 单词本 / 翻译记忆 / 日志） | **是** | Windows `%LOCALAPPDATA%\EtymologyRAG` / macOS `~/Library/Application Support/EtymologyRAG` / Linux `$XDG_DATA_HOME/etymology-rag` |
| `log_dir()` `user_db(name)` | 日志 / 一个可写库 | **是** | `user_dir()` 之下 |

- **V11.76 那条副作用的直接修复**：上一版把日志从「CWD 相对」改成「项目根**绝对路径**」，
  修对了漂移、却把它钉死在**安装目录**上 —— 装进 `Program Files` 就是**启动即失败**。
  两种错法方向相反、后果同源：都把「用户可写目录」当成了「代码所在目录」。
  现在日志落 `%LOCALAPPDATA%\EtymologyRAG\logs`，源码 / onedir / Program Files 三种部署同一个答案。
- **两个可写库迁出安装目录**：`vocab_user.db`（单词本）、`translation_tm.db`（翻译记忆）
  默认位置改到 `user_dir()`。规则三条：**只复制不删原件**（可回滚）、**目标已存在就不覆盖**
  （用户可能真清空过）、**0 字节老库不搬**（否则等于把目标换成空壳）。
  实测搬完启动日志仍报「翻译记忆 4 行 / 命中 6 次」，与搬之前逐字相同。
- **`FEEDBACK_FILE` 也改了**：以前是 `os.path.join('logs', 'feedback.jsonl')`，纯 CWD 相对 ——
  从哪个目录起服务就写到哪，装进 Program Files 则每次反馈都 500（用户只看到「提交失败」）。
- **形态规则候选 5 条 → 2 条**：原来那 5 条里 **3 条永远命中不了**（实测全仓只有 
  `rules/morpheme_variant_rules.json` 一份，`web_service/` 与 `morpheme/` 下都没有），
  另外两条是 **CWD 相对**。现在两条都从资源根出发，等价且不再依赖站在哪。
- **启动日志多打两行**：`资源根`（标源码/打包）与 `用户目录`。「日志怎么没了」「单词本怎么空了」
  这类问题全都归结到这两个根，让日志第一屏就回答它。

**守卫 `tests/check_paths.py`：8 节 40 项**，核心是两条**在源码模式下就能红**的判据 ——
① 全工程只有 `paths.py` 能读 `__file__`（AST 查 `ast.Name`，注释与 docstring 天然不算）；
② `user_dir()` / `log_dir()` **不在** `resource_root()` 之下 —— 这条正是「装到 Program Files
会写不进去」的可执行形式。另外 §7 **真起一次进程**，断言日志出现在用户目录、
而仓库 `logs/` 一个新文件都没多、已有文件也没被改写。

**假绿 `tests/_falsify_v1177.py`：8 个变异 8/8 HIT**，每个都验三件事 —— 退出码翻转、
**打中指定的 §编号**（防止「变异把代码搞崩了、守卫在别处顺手红」）、md5 逐字节还原。
为了证明「是这一节抓到的」，给守卫加了 `--only 1,6` 参数：变异时**只跑该负责的章节**。

⚠️ **本版的新坑（进 AGENTS 坑表）**：守卫 §5 里先调 `user_db()` 触发老库接管、
再对同一个文件 `CREATE TABLE` —— 直接 `table t already exists`。**测试的夹具自己踩了被测逻辑的坑**：
接管会把表建好，于是「先建目标再验不覆盖」这个顺序必须是**先建目标**。

**后端动了、前端只改版本号** → `API_VERSION` = `APP_VERSION` = **V11.77**（第四十三次）；
规模 **89,699 → 90,701**（+1,002 = `web_service` **+245**（`paths.py` 223 新增）/ `tests` **+757**
（`check_paths.py` 550 / `_falsify_v1177.py` 207））。**没有新库、没有新路由、没有新前端模块。**

---
### 🛡 V11.76 - 四个**静默**缺陷：0 字节空库 / `0.0.0.0` / 死参数 `--api-key` / CWD 相对日志

#### 1. 是什么

四个缺陷的共同点不是"报错"，而是**全都不报错**。它们是在审计"`data/vocabulary.db` 为什么是 0 字节"
这条线索上串出来的（详见下面第 2 节的时间线）。

| # | 缺陷 | 静默的方式 |
|---|---|---|
| 1 | `--db` 只查"传没传"，连库一律 `sqlite3.connect` **create 模式** | 路径写错 → 静默造 0 字节空库 → 服务照常启动 → 第一条查询才 500 |
| 2 | `--host` 默认 **`0.0.0.0`** | 装到家机上 = 把**无鉴权**的 4.2 GB 词库 API 挂到局域网 |
| 3 | `--api-key` 自 V11.1 起**空转**（`AIHelper.api_key` 0 处使用） | 传了就报 `api_key_configured=true`，其实什么也没配；前端与 3 篇文档还在教人传 |
| 4 | 日志目录 `'logs'`（**CWD 相对**） | 从 `web_service/` 起服务，日志写进 `web_service/logs/` —— "日志在哪"取决于站在哪 |

#### 2. 第 1 条的实证：0 字节文件是**症状**，不是元凶

`data/vocabulary.db`（0 字节，mtime 2026-10-19 17:42:52，`od -c` 无输出 = 连 SQLite 头都没写）
是旧布局的主库路径。它长出来只需要两个条件同时成立：`--db` 无校验 + 连接是 create 模式。
全仓 `find -size 0 -name '*.db'` 只有它一个 → 是偶发，不是某条流程每次的产物。

**删掉它并不能消灭这个坑**（谁再敲错一次就会再长一个），所以本版修的是**成因**，不是文件：

- 主库连接唯一出口 `web_service/db_guard.py`：`connect_ro()` 用 `file:` URI + `mode=ro`
  （`Path.as_uri()` 做百分号编码，含空格/中文的路径也不会把 URI 撑坏）
- `validate()` **五道闸门**：存在 / 非 0 字节 / 是 SQLite / 有 `words` 表 / 行数 > 0；
  不过就 `print(fail_message)` + `sys.exit(2)`，**绝不进入 `app.run()`**
- 失败原因**互不相同**（守卫 §8 钉住）：只报一句"数据库不可用"等于把 5 种修法压成一句话

#### 3. 为什么第 4 条要单独修

`setup_logging(log_dir='logs')` 的默认值是相对路径。服务从仓库根起时写 `<repo>\logs\`，
从 `web_service\` 起时写 `web_service\logs\` —— 仓库里那个多出来的 `logs/` 目录就是这么来的（未纳管、
被 `.gitignore` 盖着，只有主动 `ls` 才看得见）。改为 `DEFAULT_LOG_DIR = <项目根>/logs` 绝对路径，
参数签名默认 `None`（测试仍可传临时目录）。

#### 4. 参数收口（17 个里只动该动的）

- **删** `--api-key`：空转 + 谎报 + 教坏用户，三者叠加。在线模式的 `--ai-key` 随 Provider 抽象另加，
  不复用这个名字。
- **改** `--host` 默认 `127.0.0.1`；要对外必须显式 `--host 0.0.0.0`（让"暴露到网络"成为看得见的决定）。
- **改** `/api/ai/status`：删 `api_key_configured`，改 `auth_required: false`。
  ⚠️ 仍然**只报配置不探活** —— 半探活比不探更误导，留给 Provider 抽象那一版一起做。
- **不动** 10 个 `--xxx-db`：已是 `db_switch.resolve()` 三态（未设置 / off / 路径），
  是"该有的形状"，`--ai` 照它抄。

#### 5. 旧路径与误导文案

7 处 `./data/vocabulary.db` 清到只剩"注释里说明历史"：`build_vocabulary_db_multi.py` 的
`--db-path` 改成**必填**（写库路径不许有默认值，否则手滑一条命令就能覆盖 4.2 GB 语料）、
归档查询工具改默认 + **补 `os.path.exists` 前置 + 只读打开**（它才是那个最可能造空壳的调用）、
`POSTGRESQL_SETUP.md` 3 处示例、`docs/ai_usage.md` 整段重写并加"已过期"横幅（它还在教
`--api-key sk-xxx` + `morpheme/` 路径，全是 V10.42 的）、前端两处"AI 未启用"提示改成
Ollama 三步（不再给错误命令）。

#### 6. 验收

- 新守卫 `tests/check_startup_guards.py` **9 节 33 项**，全绿
- 假绿 `tests/_falsify_v1176.py`：**7 个变异逐个改回去，7/7 HIT**（A 去掉 0 字节闸门 → §1.4；
  B 跳过 validate → §2.1；C 只读退回可写 → §3.1；D host 回 0.0.0.0 → §4.2；E 日志回 CWD 相对 → §5.3；
  F status 加回死字段 → §6.2；G 前端文案加回 `--api-key` → §7.1），md5 逐个还原、还原后守卫全绿
- ⚠️ 本版写守卫时**又踩了一次"注释当代码"**：第一版 §3.3/§3.4/§5.4 在源码文本里找子串，
  被 `get_db` 文档里那句"不再由 `sqlite3.connect` 的 create 模式…"打红。改用 `tokenize` 抹掉
  注释/字符串字面量 + `ast` 找真正的 `sqlite3.connect(` **调用**
- 回归：`check_question_type` **89** / `check_ai_context` **725** / `check_warmup` 51 /
  `check_db_switch` 97 / 前端无头 全绿；全量 37 套 **33 rc=0**，4 套非 0 仍是既有已知
  （3 个索引脚本缺 `--index-dir`、`test_vocabulary_db` 缺模块）
- **后端动了（`/api/ai/status` 字段 + 启动行为）、前端只改文案与版本号** →
  `API_VERSION` = `APP_VERSION` = **V11.76**（第四十二次）；规模 88,953 → **89,699**（+746 =
  `web_service` **+176**（`db_guard.py` 124 新增）/ `tests` **+564**（守卫 33 项 + 假绿 7 条）/
  `data_processing` +5 / 前端 js **+1**）

### 🕳 V11.75 - 最后三个覆盖洞：`这个词来自哪里` / 中英混写的 `mean` / `in this context`

#### 1. 是什么

前两版一直把这三条**如实钉在守卫里**（`check_question_type` §7.1 / §7.4），从没假装修好：

| 洞 | 提问 | 以前 | 期望 |
|---|---|---|---|
| H1 | `这个词来自哪里` | `general` | etymology |
| H2 | `what does take mean 在这个上下文里` | `general` | wsd |
| H3 | `what does take mean in this context` | `general` | wsd |

落到 `general` 的后果不是报错，是 AI 拿到通用 `system_prompt`，答非所问且**一句提示都没有**。

#### 2. 根因：三条都不是「正则死了」，而是「关键词不在表里」

| 洞 | 表里现成的 | 缺什么 |
|---|---|---|
| H1 | `词源` / `来源` / `由来` | **`来自` 一个都没有**（`借自` 也没有） |
| H2 | 中文侧有 `在这个上下文里` 的前身、英文侧有 `mean` | 两者**绑不到一起**：中英混写时各说各话 |
| H3 | `in this sentence` | 英文只有「这句话」，**没有「上下文」** |

#### 3. 为什么不能「加个词」：两个字的中文词，跨度刚好够抢

判据是「匹配跨度最长者胜」，平局按表内先后。`来自` 跨度 **2**，`意思` 也是 **2**，
而 `etymology` 在字典里排在 `definition` 前面：

```
'来自 的意思是什么'    意思 跨度 2  vs  来自 跨度 2  →  平局 → etymology 在前 → 判成 etymology（错）
```

`tests/measure_question_type_gaps2.py`（三节，54 条语料 / 9 条探针）量的结果：

| 候选 | 修洞 | 抢走探针 | 洞外翻面 | 结论 |
|---|---|---|---|---|
| 裸 `来自` | ✅ | **1** | 0 | 否 |
| 裸 `借自` | ❌（修不了 H1） | 0 | 0 | 不够 |
| `来自(?:哪里\|哪儿\|什么\|哪个)` | ✅ | 0 | **1**（`这个例句来自哪里` example→etymology） | 否 |
| **`来自(?!\s*的)` / `借自(?!\s*的)`** | ✅ | **0** | **0** | **定选** |
| 裸 `在这个上下文里` | ✅ | 0 | **1**（`用 take 在这个上下文里造个句子` example→wsd） | 否 |
| 裸 `上下文` | ✅ | **1** | 1 | 否 |
| 裸 `in this context` | ✅ | 0 | **1**（`how do i use take in this context` general→wsd） | 否 |
| `mean\s*[^\w]{0,3}(?:在这个上下文里\|在这句话里)` | 只修 H2 | 0 | 0 | 半条 |
| `(?:mean\|meaning)\s+in this context` | 只修 H3 | 0 | 0 | 半条 |
| **两条结构正则一起上** | ✅ | **0** | **0** | **定选** |

#### 4. 定选：四条结构 + 六条同族

```python
'etymology': [..., r'来自(?!\s*的)', r'借自(?!\s*的)',
              '怎么来的', '起源于', '借用自', '借来的', '借词', r'\bcomes? from'],
'wsd': [..., r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)',
        r'(?:mean|meaning)\s+in this context'],
```

- **`(?!\s*的)` 挡的是「话题在前」的形状**：`来自 的意思是什么` 里 `来自` 是**被查的那个词**，
  不是意图。负向预查排掉它，跨度仍是 2，其余判定一条不动。
- **绑定 `mean` 挡的是「没有 mean 的上下文提问」**：`用 take 在这个上下文里造个句子`
  不含 `mean`，所以两条正则都不命中，仍是 `example`（裸加短语就会抢成 wsd）。
- **同族 6 条里有一条是新发现的同类 bug**：`come from` **不是** `comes from` 的子串
  （`come` vs `comes from`）—— 和 V11.74 的 `derive` vs `derivatives` 是**同一个毛病**，
  只是换了个位置。改成 `\bcomes? from`。

#### 5. 验证

| 项目 | 结果 |
|---|---|
| 三个洞 | `来自哪里`→**etymology**、中英混写→**wsd**、`in this context`→**wsd** |
| 同族 9 条 | 全对（含 `comes from`） |
| 54 条主语料 | 洞外 **0 条翻面** |
| 9 条「查询词就是关键词」探针 | **0 抢走**（`来自 的意思是什么` 仍 definition） |
| 8 条相邻类型保护探针 | 全对（`造句` 仍 example） |
| 真实服务 5098 端到端 | 5 条全对（不是 test_client） |
| 守卫 `check_question_type` | **89 项**（11 节 → 12 节，§12 共 18 项） |
| 假绿 `_falsify_v1175` | **6 正向 + 1 反向全 HIT**，md5 逐字还原 |

#### 6. §7 改造：从「钉着缺口」变成「报还剩多少」

原来 §7.1 / §7.4 钉的是「这两条**还没修**」。修完之后它们必须换写法，否则守卫会红着喊「缺口」。
现在 §7 报的是**量出来的、还没修的**三条：

```
'take 是从哪来的'          → general   （`从…来的` 这个说法没进表）
'这个词在上下文里指什么'    → general   （`在上下文里` 没进表；加裸词会抢「造句」）
'what does take mean here' → general   （英文的 `here` 当上下文标记没进表）
```

并且**反向**钉住：这三条对应的关键词确实不在表里 —— 缺口是真的，不是脚本漏测。

#### 7. 本版踩到的新坑：批量跑假绿脚本被 SIGTERM 杀掉，改坏留在生产代码里

几个假绿脚本都是「先改坏 → 跑守卫 → 还原」的模式。把它们放进
`for f in ...; do ...; done` 批量跑，跑到 `_falsify_v1161.py` 时被 SIGTERM 杀掉 ——
那一刻它正处在**已改坏、还没还原**的窗口里：

```python
if best_type is None:   # （假绿检验：第一个命中之后不再覆盖 = 旧的「第一个胜出」）
```

于是生产代码里 `span > best_span` 变成了「第一个命中胜出」，**后续所有量测都错**。
`SIGTERM` 的默认行为是立刻终止，`finally` 不会跑，只能靠信号处理器。

- 新脚本 `_falsify_v1175.py` 装了 `_emergency_restore`（SIGINT / SIGTERM 都接管，先还原再退出）。
- 守卫 §1.4 **本来就守这条**（`span > best_span` 必须在源码里）——
  不是守卫没看出来，是流程把改坏留在了工作区。
- 教训：**批量跑任何「会写回源码」的脚本之前先记 md5，之后逐个核对**；
  或者干脆一个一个跑。

#### 8. 不做什么

- **不加裸词**（同上，三条都量过会抢）。
- **不扩同义词表**：只收「同一个意图的措辞变体」，没有顺手加 `释义` / `派生` 之类。
- **不碰前端逻辑**：`degree-scale-module` 之后前端一行没动，本版只改 `APP_VERSION`。

#### 9. 收尾

- 后端动了（`web_service/ai_helper.py` +18）→ `API_VERSION` V11.74 → **V11.75**
  （自 V11.19 起**第四十一次**），`APP_VERSION` 同步 **V11.75**。
- 规模 88,237 → **88,953**（+716 = `web_service` +19 / `tests` +697）。
- 新增 `tests/measure_question_type_gaps2.py`（三节，只读）与 `tests/_falsify_v1175.py`（6 正向 + 1 反向）。
- 顺手订正 README 四处过时计数（`21 个模块` → **23**、`九个运行期库` → **十个**）。

---

### 🕳 V11.74 - 两个英文覆盖洞：`what does take mean` / `what are the derivatives of take` 不再落到 general

#### 1. 是什么

上一版（V11.73 之后那笔无版本号的审计提交 `ecede43`）用 `tests/measure_dead_regex.py`
量出一件事：46 条语料里有 **2 条一个关键词都不命中**，整条提问落到 `general`。

```
'what are the derivatives of take'   →  期望 derivation，实际 general
'what does take mean'                →  期望 definition，实际 general
```

落到 `general` 的后果不是报错，是**AI 拿到通用提示词**（`build_context` 里有 6 个
`system_prompt` 专用分支），于是答非所问，而且**一句提示都没有**。

本版就修这两条，别的什么都不动。

#### 2. 根因不是「正则死了」，是「关键词不是子串」

| 洞 | 表里现成的词 | 为什么不命中 |
|---|---|---|
| `derivatives` | `派生词 / 衍生 / derivation / derive` | `derive` **不是** `derivatives` 的子串 —— `derive` vs `deriv-**a**-tive` |
| `mean` | `意思 / 定义 / meaning / …` | `meaning` **不是** `mean` 的超串 —— 方向反了（长的那个才是被找的） |

两条都**不能靠「加个词」修**，见下。

#### 3. 为什么不能加裸词：判据是「匹配跨度最长者胜」

`detect_question_type`（V11.61 起）取「匹配到的字符跨度最长」的那条，
而**英文关键词本身很可能就是用户要查的词**。给 definition 加裸 `mean`：

```
'mean 的同义词有哪些'     同义词 跨度 3  vs  mean 跨度 4   →  判成 definition（错）
'mean 的词源是什么'       词源   跨度 2  vs  mean 跨度 4   →  判成 definition（错）
```

实测（`tests/measure_question_type_gaps.py`，三节，只读）——14 条
「查询词就是关键词」探针（`mean` / `derivative` 各 7 条）：

| 候选 | 修洞 | 抢走探针 | 压掉 wsd | 长说法 |
|---|---|---|---|---|
| 裸 `mean` | ✅ | **6 / 14** | 0 | 2 / 2 |
| 裸 `derivative` | ✅ | **5 / 14** | 0 | — |
| 裸 `deriv` | ✅ | 4 / 14 | 0 | — |
| `does \w+ mean`（只认一个词） | ✅ | 0 | 0 | **1 / 2**（`what does the word take mean` 收不下） |
| `does .* mean`（不锚定） | ✅ | 0 | **1** | 2 / 2 |
| **`does .+ mean[^\w]*$`** | ✅ | **0** | **0** | **2 / 2** |
| **`derivatives? of`** | ✅ | **0** | — | — |

#### 4. 定选：两条结构正则

```python
'derivation': [..., r'derivatives? of'],
'definition': [..., r'does .+ mean[^\w]*$'],
```

`$` 是量出来的，不是审美。不锚定时跨度**随句子变长**：

```
'what does the word take mean in this sentence'
  does .* mean      → 23 字符（"does the word take mean"）
  in this sentence  → 16 字符
  → 23 > 16，definition 赢，wsd 的那类提问整类被吃掉
```

锚定之后这条对「还有后半句」的提问**根本不命中**，wsd 才有机会赢。
`does \w+ mean` 虽然也不抢探针，但只认单个词，`what does the word take mean` 收不下 ——
两个都不完美的方案里，选**收得下长说法且不压 wsd** 的那个。

#### 5. 验证

| 项目 | 结果 |
|---|---|
| 两个洞 | `derivatives of` → **derivation**、`does take mean` → **definition** |
| 长说法 | `what does the word take mean` / `what does it mean` → **definition** |
| 46 条主语料 | 两个洞之外 **0 条翻面** |
| 14 条「查询词就是关键词」探针 | **0 抢走** |
| 4 条「带上下文」探针 | **仍是 wsd** |
| **独立**审计 `measure_dead_regex` §3.4 | 落到 general 的提问 **2 / 46 → 0 / 46** |
| 守卫 `check_question_type` | **71 项**（10 节 → 11 节） |
| 假绿 `_falsify_v1174` | **6 正向 + 1 反向全 HIT**，还原后 md5 一致 |

守卫两处收紧：

- §4.4 从「含元字符的条目 **≤ 4 条**」改成**精确集合**（正好这 5 条）。
  松上界只防「表变成正则汤」，防不住「偷偷多一条」—— 而每多一条 `.*` 类正则，
  都可能靠跨度把别的类型吃掉，这一版就是量这个才放弃裸词的。
- 新增 §11 共 12 项：洞判对 / **不许退回裸词** / 探针 0 抢走 / wsd 0 压掉 /
  跨度 14 / 对「还有后半句」不命中。

#### 6. 两处自我纠错（都是守卫自己假绿）

① §11.6 第一版把正则**字面量抄进了脚本**：

```python
re.search(r'does .+ mean[^\w]*$', 'what does the word take mean in this sentence')
```

把生产配置改成不带 `$` 时，这条断言**照样绿** —— 它测的是脚本里那个字符串，不是配置。
改成从 `helper._question_patterns` 里取**实际在用的那条**。

② 第一版按 `'mean' in p.pattern` 找那条正则，而 `meaning` 里也有 `mean` → 命中 **2 条**、
误报「只有 1 条」。改成按「含正则元字符」筛。

连带把假绿脚本的 C 项（去掉 `$` 锚定）从 **MISS** 改成 HIT —— 第一版 MISS 的原因很值得记：
改正则必然也改了 `EXPECTED_META` 集合，**§4.4 抢先红了**，看着像"抓住了"，
其实 §11.8 的效力没被证明。现在 C 项**同时**改集合钉，只有 §11.8 能把它抓出来。

> **要证明某条断言有独立效力，就得让其它断言都闭嘴。**

#### 7. 不做什么

- **不扩关键词表**：只补这两条，没有顺手加 `释义` / `派生` 之类同义词 ——
  那是覆盖面工程，不是修洞。
- **不修第三个缺口**：`what does take mean 在这个上下文里`（中英混写）**今天仍判 general**
  （`上下文` 认、`mean` 不认）。它已钉在守卫 §7.4，属于另一张卡。
- **不动前端**：一行没改。

#### 8. 收尾

- 后端动了（`web_service/ai_helper.py` +15）→ `API_VERSION` V11.73 → **V11.74**
  （自 V11.19 起**第四十次**），`APP_VERSION` 同步 **V11.74**。
- 规模 87,583 → **88,237**（+654：`web_service` +15、`tests` +639）。
- 新增 `tests/measure_question_type_gaps.py`（三节，只读，退出码可判）与
  `tests/_falsify_v1174.py`（6 正向 + 1 反向）。

---

### 📐 V11.73 - 程度级阶：把「sizeable < big < huge < colossal」这行方向做出来

#### 1. 是什么

T10 第 9 项。清单上这条被**判过两次**「不做」（2026-10-19 三轮调研 + 12 个平台搜索），
但那个判断的第 ① 条理由自己写着「未下载实测，属估计」。无版本号的评估提交 `9b70e4d`
把数据真的拉下来量（`tests/measure_degree_scale_verdict.py`）之后，结论被推翻：

- 规模不是「几百对」，实际是 **187 条 scale / 557 档 / 447 个独立词形 / 755 个有序词对**；
- 可展示 **447 / 447 = 100%**（全部能在主库点到、且有非空释义），需要归一化的 **0 个**；
- 词频加权口径下，真实查词有 **3.77%** 会碰到（「均分于 141 万词形」那个 0.03% 是错的分母）。

所以本版定位是**便宜的静态版**：一个小库 + 词条页一段面板。四条自我限制：

1. **不做推断**：源的档位就是档位，不插值、不外推、不合并；
2. **不合并三套源**：deMelo / Cocos / Wilkinson 的「半刻度怎么切」口径不同，
   合并等于造第四个口径（跨源重名只有 **5 组**，合并也省不下什么）；
3. **不喂 AI**：AI 侧还没有【程度级阶】的 prompt 块，只塞路径就是「传了但没人读」
   （V11.62 删白传字段的同一条理由）—— 等界面上跑一阵再决定；
4. **不改主库**：新建 `data/degree_scale.db`（84 KB），`vocabulary.db` 一条没动。

#### 2. 建库前量的六件事（`tests/measure_degree_scale_build.py`，七节，只读）

上一版量的是「值不值得做」，这一版量的是「**怎么建**」—— 六个取舍每个都有实测答案：

| 取舍 | 实测 | 结论 |
|---|---|---|
| 极名能不能当标签 | 从文件名能推出「这一极」的 **187 / 187**，但**极词真在链里**只有 **139 / 187（74.3%）** | **不用**极名，改说「链的两端」（数据本身给的） |
| 极词在链里的位置 | 第 0 档 **48** / 最后一档 **45** / 中间 **46** | 连「极词在最前」这种弱假设都不成立 |
| 档位顺序能不能当依据 | **187 / 187** 的 rank 都是连续 `0..n-1` | **能** —— 这是数据自身的排序，不是从文件名猜的 |
| 要不要词形归一化 | 447 个词形：纯字母 **444** + 含连字符 **3**；大小写混用 **0** | **不需要**（与 oewn 那次「下划线 vs 空格」不同） |
| 一个词最多落几条链 | 单链 **318** / 2 条 **82** / 3 条 **32** / 更多的 15 个（`fine` **9** 条） | 上限 **3**：盖住 **96.6%** 的词形，其余报「另有 N 条」 |
| 短链要不要筛 | 2 档 **62 条（33.2%）**、3 档 85、4 档 28、5 档 9、6–8 档各 1 | **不筛** —— 筛掉等于替数据源表态 |

#### 3. 最关键的一个取舍：文件名是标签，不是证据

`gold_rankings/` 里的文件名是 `XXbig-little.rankings`（big 那一极）与
`big-littleXX.rankings`（little 那一极），看起来 `XX` 前缀 = 前者、后缀 = 后者。
**实测只有 74.3% 能佐证** —— 剩下 25.7% 是「这一极的同义词链，本来就不含那个词」：

```
XXcomprehensive-incomprehensive  →  thorough / complete / …   （没有 comprehensive）
```

而且极词位置不固定（0 档 48 条、末档 45 条、中间 46 条）。所以库里照存
`pole` 与 `pole_in_chain`，**但接口不下发**；界面上说的是「这条链的两端是什么」——
那是数据给的，不需要解释文件名。这条写成了**铁律 52**。

> 反过来说，`rank 升序 = 该极程度越深` 是**能**当依据的：三套源的定义如此，而且
> 实测 187/187 的 rank 都是连续 `0..n-1`（没有乱序、没有重复档）。所以面板上那句
> 「档位从左到右程度依次加深」有出处，不是我们替数据源表态。

#### 4. 落地

| 文件 | 内容 |
|---|---|
| `data_processing/build_degree_scale.py` | **新增**（约 300 行）。解析三套源 → `meta` / `scales` / `members` 三表；默认**只看不写**，加 `--apply` 才落盘（与其它 build 脚本一致）；写完立刻自检「库里的数 == 解析的数」，不一致就删库退出 |
| `web_service/degree_scale.py` | **新增**（约 250 行）。三态 `DbPath` + `get_chains()` + `build_block()` + `status()`；源的中文名、`第 N 档 / 共 M 档`、`另有 N 条` **全部在后端拼** |
| `web_service/web_api.py` | `--degree-scale-db` 开关（`off` 可关）、`metadata.degree_scale` 注入、`/api/degree-scale/status`、启动日志一行。**不进** `EXTRA_DB_FOR_AI` |
| `frontend/vue_latest/js/degree-scale-module.js` | **新增**（约 110 行）。只读 `wordInfo.metadata.degree_scale`，不建 ref、不额外发请求；点链上的词就地跳转 |
| `index.html` / `css/style.css` | 一段模板（`v-if="degreeScaleHasContent"`）+ 一组 `.degree-*` 样式（命中那一档高亮） |

接口形状（`fine` 实测）：

```json
{"available": true, "note": "档位从左到右程度依次加深；三套来源各自独立标注…",
 "count": 3, "total": 9, "more_text": "另有 6 条",
 "chains": [{"source": "crowd", "source_label": "Cocos 2018（众包）",
             "n_levels": 4, "index": 0, "position_text": "第 1 档 / 共 4 档",
             "levels": [{"rank": 0, "forms": ["a-okay", "okay", "fine"], "is_self": true}, …]}]}
```

**没有数据的词，字段整块不出现**（不是 `{available: false, chains: []}`）——
库只覆盖 447 个词形（主库 **0.03%**），所以「看不到」是常态。为此 `/api/degree-scale/status`
把覆盖范围和上游/许可一起报出来，「为什么随手查一个词没有」有据可查。

#### 5. 验证

- `tests/check_degree_scale.py` **8 节 / 76 项**：真实库的形状**独立复算**（直接 `sqlite3`，
  不调被测函数）；`big` 那条链**逐字**钉住（`big < large < huge < enormous < gigantic`，
  五个词的顺序与 `is_self` 位置）；三态（`off` → `db-off`、不存在的库 → `db-missing`、
  `set(None)` → 回默认）；载荷层级（`metadata.degree_scale`，且顶层不许有第二份）。
- `tests/_falsify_v1173.py` **14/14 + 反向 1/1**（md5 逐字还原）。两条自我纠错：
  ① 一开始把「CHAIN_LIMIT 3 → 5」当缺陷 —— 结果 MISS，因为守卫**故意不硬编码**这个数
  （它读模块的 `CHAIN_LIMIT`）：改常数是调参不是缺陷，真正的缺陷是「写了上限但不执行」，
  于是改成摘掉 `LIMIT` 子句；② 「排序降序 → 升序」一开始也 MISS —— 只判前 3 条时，
  前三条档位数恰好相同，升序降序**都对得上**，判据空转。改成取全部 9 条判方向才抓住。
- 无头前端**第 34 节 7 项**（`degree-scale-module.js`）：正常 / 无字段 / `chains: []` /
  形状异常（`chains` 是字符串时 `|| []` 兜不住，用 `Array.isArray`）/
  点自己短路 / **铁律 12 反查**（剥注释后前端 0 处源名、0 处减法）/ 模板锚点。
  这里也踩了一次假红：模块头部正举着「deMelo 2013 / Cocos 2018」当例子，不剥注释就把讲解判成违规。
- `ctx_peer_contract` 的 `hub_baseline` **176 → 179**（新模块读 `wordInfo` / `searchWord` /
  `handleSearch` 三个 hub 点）。中途一次真拦截：第一版里调了 `ctx.switchTab('word')`，
  契约检查立刻报「新增依赖 switchTab（提供者 ai-module.js）」—— 这一块只出现在词条页，
  用户本来就站在 word 页，去掉那行之后依赖面回到 0 增长。

#### 6. 收尾：守卫、假绿、回归、规模

- 回归 **36 套**（新增本版这一套）跑一遍：**32 套 rc=0**；4 个非零全是老问题
  （`test_vocabulary_db` 的 `ModuleNotFoundError`、三个需要我们传 `--index-dir` 的 CLI 脚本）。
- 无头前端 **34 节**通过（本版新增第 34 节 7 项）；`ctx_peer_contract` 的 `hub_baseline`
  **176 → 179**（人工复核后 `--freeze`）。
- **顺手修了一处会漏网的守卫缺陷**：`check_db_switch` 数开关的正则写的是
  `add_argument\('--([a-z_]+-db)'`，而 `--degree-scale-db` **带连字符** —— 它数出来只有 9 个，
  于是先报「开关数 9（应为 9）」假绿、再报「`resolve()` 10 次对 9 个」假红。字符类补上 `-`
  之后 **97/97 通过**。这条网的意义正是「新增开关必须接上三态」，漏一个字符就漏了整张网。
- 规模 **85,563 → 87,108（+1,545）** = `data_processing` **+288**（`build_degree_scale.py` 新增）
  + `web_service` **+278**（`degree_scale.py` **237 新增** / `web_api.py` +41）
  + `tests` **+785**（`check_degree_scale.py` **406 新增** / `measure_degree_scale_build.py`
  **197 新增** / `_falsify_v1173.py` **182 新增**）+ 前端 **+194**
  （`degree-scale-module.js` **85 新增** / `app.js` +5 / `style.css` +72 / `index.html` +32）。
- 新建数据：`data/degree_scale.db` **84 KB**（`data/` 不进仓库，重建一条 `--apply` 命令）。
- 后端动了 → `API_VERSION` V11.72 → **V11.73**（自 V11.19 起**第三十九次**），
  `APP_VERSION` 同步 **V11.73**。

#### 7. 这一版不做什么（写清楚，免得下一版当成漏项）

- **不喂 AI**：`EXTRA_DB_FOR_AI` 里**没有** `degree_scale`。AI 侧要先写一段【程度级阶】的
  prompt 块才谈得上「用上」，只把路径塞进去就是「传了但没人读」。等界面上跑一阵再定。
- **不合并三源**、**不做词形归一化**（不需要）、**不插值外推**（数据的档位就是档位）。
- **不改主库**、**不加新表到 `vocabulary.db`**。
---

### 🧯 V11.72 - 小库开关的最后一个：词族 / 单词本也走三态，`off` 只剩一处判据

#### 1. 是什么

清单第 ⑥ 项写的是「`--xxx-db off` 必须真的关得掉」。V11.60 已经把这条做过一轮
（6 个查询源从两态改成三态），所以本版开工第一件事是**核对这一项到底还剩多少** ——
卡片上的括注「（六/七个小库）」本身就是答案：**修了六个，第七个没修**。

剩下的是三处：

| 位置 | 形态 | 后果 |
|---|---|---|
| `web_api.py` `--user-db` | 手写 `if raw == 'off': USER_DB_PATH = None` | 唯一实现之外的判据；关掉之后 6 条路由 **2 条 500** |
| `web_api.py` `--family-db` | 同上 | `/api/word-family/status` 的 `db` 直接把**字符串 `'off'`** 当路径返回 |
| `word_family.py` 三个 setter | `_MAIN_DB / _FAMILY_DB / _ZIPF_DB = None` | 「关闭」和「没设置」同一个值；`--wordfreq-db off` **只关掉主接口** |

#### 2. 先量（`tests/measure_db_switch_gaps.py`，六节，只读）

| 量什么 | 开工前 | 收尾 |
|---|---|---|
| 唯一实现之外自己比较 `'off'` 的**表达式**（AST 口径） | **4 处** | **0** |
| 没走 `db_switch.resolve()` 的开关 | **2 / 9** | **0 / 9** |
| `--user-db off` 之后 **500** 的路由 | **2 / 6** | **0 / 6**（4 条改 503 + `reason: db-off`） |
| `--family-db off` 之后 `/status` 的 `db` | **`'off'`（字符串）** | `null` |
| `--wordfreq-db off` 之后词族仍报「词频可用」 | **是（`zipf_words: 289023`）** | **否** |
| `web_api.py` 里手抄的默认库路径 | **3 处** | **0** |

#### 3. 最难看的一条：半关 + 谎报

`--wordfreq-db off` 之后主接口确实关了（`zipf.db_path()` 是 `None`），但词族的
`/api/word-family/status` 仍然报：

```
zipf_db = <repo>\data\wordfreq.db
zipf_available = True
zipf_words = 289023
```

因为那一行是 `zpath = _ZIPF_DB or _default_zipf_db()` —— **「关闭」被 `or` 变回了默认路径**。
用户以为关了，排序还在用当代词频，而且接口还亲口说它在用。

同一个病在三处：`/status` 的 `zpath`、`_zipf_map()` 的 `path=`、`_make_signals()` 的
`zcov = zipf_query.coverage(cands, path=_ZIPF_DB)`。**只改一处会剩下两处静默**。

#### 4. 改法（四个文件）

- `db_switch.py`：新增 `is_closed(raw)` —— 「关闭」的**唯一**判据
  （`None` / `False` / `OFF`）。以前 `ai_helper.extra_path()` 自己写了一次
  `v is None or v is False or v == 'off'`，那是全项目第四处自己认 `off` 的地方。
- `word_family.py`：三个路径换成 `DbPath`，新增 `main_db_path()` / `family_db_path()` /
  `zipf_db_path()` / `default_family_db()`；`_zipf_map()` 关闭时**直接返回空表**
  （不许把 `path=None` 传下去 —— 下游会用自己的默认库接回来）；
  `_make_signals()` 关闭时报 `reason: 'db-off'`，排序说明写「当代词频已关闭
  （--wordfreq-db off）」而不是「未构建」。
- `vocab_sync.py`：`_DB_PATH` → `DbPath`，新增 `db_path()` / `_require_db()`；
  4 条数据路由加闸门 → **503 + `reason: db-off`**；`/api/vocab/status` 多出
  `reason` 与 `db` 两个字段。
- `web_api.py`：9 个 `--*-db` 全部 `db_switch.resolve()`，每个值存进**具名变量**
  （`_ecdict_db` / `_colloc_db` / …），`EXTRA_DB_FOR_AI` 直接读这些变量
  —— 以前它**又调了一次 `resolve()`**，两处结果一样只是巧合。
  删掉最后 3 份手抄默认路径（默认值只许在查询模块里有一份，铁律 1）。

#### 5. 修的时候自己踩的三个坑

1. **判据写粗会造假红**：量测把「崩溃」判成 `status_code >= 500`，于是修完之后
   4 条 **503** 也被算成崩 —— 修好的版本（4 崩）看起来比修前（2 崩）**更糟**。
   503 是带 `reason` 的降级，正是要的样子；判据必须是 `== 500`。
2. **三态之后 `None` 不是「关闭」**：`set(None)` 是「恢复默认」。量测脚本拿 `None`
   去测「关闭」，于是打开的是**默认库** `data/vocab_user.db` —— 真写进去一条探针用户
   （已删，`sqlite3` 逐表 `COUNT` 复核为 0）。**量测脚本也会写生产库**，这是 V11.68
   那条提醒的第二个入口。
3. **`DbPath(None)` 让「未设置」等于「关闭」**：`_FAMILY_DB` 改成 `DbPath(None)` 之后，
   「没传 `--family-db`」从「用默认库」变成「关掉」—— 真服务启动日志从
   「已启用 7/7」掉到 6/7 才发现。修法：库模块保持「未设置 = 没配」，
   `web_api` 明确写「没传 → `default_family_db()`」。

#### 6. 改坏检验：它真的在工作目录建了一个叫 `off` 的库

`_falsify_v1172.py`：**11 项正向 + 1 项反向**，全部 HIT，md5 逐字还原。其中 A 项
（把 `DbPath.path()` 的关闭分支改成 `if False`）留下了**一个 45 KB 的 `off` 文件**：

```
$ ls -l off
-rw-r--r-- 45056 off
$ sqlite3 off ".tables"
vocab_users  vocab_decks  vocab_words  vocab_settings  idx_vd_user  idx_vw_user_deck
```

也就是 **`path()` 返回字符串 `'off'` 时，`sqlite3.connect('off')` 会在工作目录真的建一个
叫 `off` 的库，并把表初始化进去**。这个 bug 的破坏方式不是报错，是**悄悄换个地方写**。
（V11.60 的守卫注释里写过「不然它会去开一个叫 off 的文件」——本版是**实测到了**。）

#### 7. 已知未修

- `--user-db off` 时前端仍会显示登录框（点下去拿到 503 + 后端原话
  「单词本后端已关闭（--user-db off）」）。**没加启动探针**：前端目前根本不调
  `/api/vocab/status`，加探针等于新增一条启动请求，收益只在一行文案上。
- `check_word_payload.py` 单跑约 **85 s**，批量回归时会被前台超时打断 —— 这是量测
  脚本的耗时，不是失败。

#### 8. 验证与版本

- 守卫 `tests/check_db_switch.py` **74 → 97 项**：新增 §11（关掉之后 6 条路由 0 个 500、
  `status` 说 `db-off`、给真库回 200 的反向约束）、§9 重写成「已知未修已清零」
  （9 个开关 + 三个 DbPath + `_zipf_map` 行为 + 「没传 = 默认」），§8 的开关数
  从「`len(SOURCES)+1`」改成「**从 argparse 数出来并钉死 9**」。
- 假绿 `tests/_falsify_v1172.py` **11/11 + 反向 1/1**；反向用的是 G 项
  （`_FAMILY_DB` 退回裸 `None`）+ 把那条断言改成恒真 → 消息必须消失。
- 全部 **35 套**跑一遍：**31 套 rc=0**；4 个非零全是老问题
  （`test_vocabulary_db` 的 `ModuleNotFoundError`、三个需要我们传 `--index-dir` 的 CLI 脚本）。
- 无头前端回归 **通过**（本版前端只改 `APP_VERSION` 一行）。
- 规模 **84,751 → 85,563（+812）** = `web_service` **+180**（`word_family` +69 /
  `vocab_sync` +63 / `web_api` +32 / `db_switch` +12 / `ai_helper` +4）
  + `tests` **+632**（`check_db_switch` +145 / `measure_db_switch_gaps` 314 新增 /
  `_falsify_v1172` 173 新增）+ 前端 **+0**。
- 后端动了 → `API_VERSION` V11.71 → **V11.72**（自 V11.19 起**第三十八次**），
  `APP_VERSION` 同步 **V11.72**。

### 🏷️ V11.71 - 跨语言对应：把「借自 新拉丁语 biologia」这行字做出来

> **一句话**：T10 第 11 项。关系数据早就在库里（`etymology_templates` 的 `inh` / `bor` / `cal` / `der` / `cog`），
> 但**从来没有任何一处在显示它** —— 界面上只有整段英文 `etymology_text`。这一版做的是一行中文：
> `借自 新拉丁语 biologia`、`同源 希腊语 βιολογία · 法语 biologie`。
> 难的不是判定关系，是**语言名从哪来**。

#### 1. 先量：两条词源数据在行级完全不重叠

| 分支 | 数据藏在哪 | 词形数 |
|---|---|---|
| 模板链 | `source='kaikki'` 的 `etymology_detail.etymology_templates`（`inh` / `bor` / `cal` / `der` / `cog`…） | **77,227** |
| 语言字段 | `source='etymology_db'` 的 `origin_language` / `origin_forms` | **66,914** |
| 并集 | —— | **154,729** |

两支**没有行级重叠**，所以必须都接。可展示 **125,704 / 154,729 = 81.24%**，前 1000 常用词 **83.2–83.6%**。

#### 2. 语言名从 `expansion` 里切，不能靠码表

模板里出现 **23,342 个不同的语言代码**（`en` / `la` / `sa` / `ira-pro`…），手写码表不可能覆盖。
名字其实就写在 `expansion` 原文里：`<语言名> <词形>[(转写, "注释")]`。三条都是量出来的：

1. **按结尾切不行**。最初想「去掉结尾那个词形，剩下就是语言名」，命中只有 **36–71%** ——
   印地语 / 意第绪语 / 哥特语 / 阿维斯陀语带转写括号，结尾根本不是词形。
   改成「定位已知词形，它前面那段就是语言名」→ **98.48%**。
2. **必须卡词边界**。直接 `find(term)` 会被短词咬掉半个语言名：`Alemannic German` 的 `a`、
   `West Frisian` 的 `is` → 切出 `A` / `West Fr`。判据是「词形前一字符必须是空格」；
   缺这一条时错的**全是最常见的短词**（`a` / `an` / `is` / `on`）。
3. **白名单要排在「像前缀」检查之前**。为拒掉截断（`Ger` / `Middle Engl`）会写「是已知名的前缀就拒绝」，
   但 `German` 是 `German Low German` 的前缀、`Malay` 是 `Malayalam` 的前缀、
   `Norwegian` 是 `Norwegian Nynorsk` 的前缀 —— 三个真语言被自己的守卫误杀，`tea` 的同源行直接消失。

#### 3. 三条被实测改掉的初判

1. **`language_chain` 不上线**：文档里那张表暗示它是年代顺序，实测 `school` 是
   Proto-West Germanic → Proto-Indo-European（倒着）、`email` 十项乱序；而且它只比「直接来源」
   多 **1.5 pp**，不值这个错。
2. **`origin_language == 'English'` 必须丢**：占该分支 **40.7%**，不丢就会显示「派生自 英语 -y」。
3. **语言名里 5.3% 带英文样板词**（`Borrowed from `、`Learned borrowing from `…），必须按
   **最长前缀优先 + 不分大小写**剥掉；`doublet` / `af` / `etymon` 三种模板**整类排除**
   （`doublet` 的 `args["2"]` 是**词**不是语言，例如 `code=pica`）。
4. 另有一处静默错位：**`cog` 的参数位置与 `inh` / `bor` 不同** —— `cog` 是 `{1: 对方语言, 2: 词}`，
   其余是 `{1: 本语言, 2: 源语言, 3: 词}`。用同一套取值，「语言」会变成词、整条被丢。

#### 4. 规则（实现里只有这几条）

- 直接来源按 **继承 > 借自 > 仿译 > 派生** 取第一条命中；模板链一条都没有，才落到 `etymology_db`
  的语言字段（记作**派生**）。
- 同源最多 **3** 个，按语言去重，**没有词形的丢**（不许出现「同源 英语 ——」这种空行）。
- 中文串在**后端拼好**（`direct_text` / `cognate_text`），前端**零映射表**（铁律 12）。
- **有同源、无直接来源照样出同源行**，不整段丢弃。
- 字段名**故意不叫** `etymology_detail`：V11.62 的载荷守卫会把它当成「白传又回来了」。它叫 `metadata.origin`，
  是**派生**字段，原始结构仍然不下发。

#### 5. 真服务实测（5099）

```
dictionary   继承 中古英语 dixionare
free         继承 中古英语 fre        | 同源 苏格兰语 fre · 北弗里西亚语 frai · 萨特兰弗里西亚语 fräi
biology      借自 新拉丁语 biologia   | 同源 希腊语 βιολογία · 法语 biologie
robot        借自 捷克语 robot
tea          借自 荷兰语 thee         | 同源 马来语 teh
computer     （无 —— 该词模板里既无直接来源也无同源，不硬凑）
```

三个短词陷阱 `a` / `is` / `on` 现在都正确落到 `中古英语`（改之前是 `A` / `West Fr` 这类半截名）。

#### 6. 代价

- 载荷 **≈94 B/词**（中位 87 / p95 147 / 最大 326）；
- `build_origin` 中位 **0.54–0.66 ms**，约占一条 120 ms 响应的 **0.5%**；
- 中文译名表 ~120 条，覆盖前 1000 词显示次数的 **99.3%**；剩下 **15 / 2,234 = 0.7%** 是真正罕见的语言
  （古亚美尼亚语、古威尔士语、原始布立吞语、伊特拉斯坎语…），**显示英文名，不猜**。

#### 7. 守卫与复现

`tests/check_origin_line.py`（**8 节 / 101 项**）：§1 边界切分 / §2 名字卫生 / §3 关系优先级与同源规则 /
§4 **真库真词的逐字字符串**（`dictionary` / `biology` / `robot` / `tea` / `free` / `computer`）/
§5 覆盖率（只打印不断言，防「数字一变就红」）/ §6 接口集成（`metadata.origin` 在、`etymology_detail` 不在）/
§7 前端（层级、门、零映射表、模板表达式）/ §8 性能与纯函数（无 `sqlite3`、无写）。
假绿 `_falsify_v1171` **20 / 20 + 反向 1 / 1**（md5 逐字还原）；无头回归新增**第 33 节 5 项**。

```
./venv_rag/Scripts/python.exe tests/measure_origin_line.py    # 只读，8 节，含 40 个真词的成品中文行
./venv_rag/Scripts/python.exe tests/check_origin_line.py      # 约 10 s
./venv_rag/Scripts/python.exe tests/_falsify_v1171.py         # 21 项改坏
node tests/verify_frontend_headless.js                        # 33 节
```

#### 8. 四个坑（三个是「守卫自己骗自己」）

1. **守卫崩了不等于守卫生效**：`o['cognates']` 在解析器**合法**返回 `None` 时抛 `TypeError`，
   `html.index()` 在 `<script>` 被删掉时抛 `ValueError` —— 两者退出码都是 1，但**没有命中预期断言**，
   假绿脚本会报 MISS（等于「改坏了也没测出来」）。改成 `ok(o is not None, …)` / `find()` + 显式 `>= 0`。
2. **两条「改坏」本身是错的**：C 把 `low = n.lower()` 改成 `low = n`，同时弄坏两个用例，
   §2.1 先红、§2.3 保持绿；D 把长度检查设成 `if False`，可前缀检查仍然挡住 `E`。
   改法是让目标断言成为**唯一**失效点。
3. **夹具掩盖了规则**：同源夹具里「无词形」那条排在最后，被 `MAX_COGNATES = 3` 截断，
   「丢掉无词形条目」这条规则**一次都没被跑到**（与 V11.70 的假绿 B 同一类）。挪到第一位。
4. **`plausible_lang_name` 误杀真语言**：`German` / `Malay` / `Norwegian` 都是更长已知名的前缀，
   被自己的「反截断」规则杀掉 —— 已写进铁律 50。

`API_VERSION` = `APP_VERSION` = **V11.71**（后端第三十七次）；规模 **82,578 → 84,751（+2,173）**，
其中 **+366 不属于本版**（那是无版本号的评估提交 `9b70e4d` 的 `measure_degree_scale_verdict.py`），
本版自身 **+1,807** = `web_service` **+470**（`etymology_origin.py` 454 新增 + `web_api.py` +16）
+ `tests` **+1,245**（`measure_origin_line.py` 547 / `check_origin_line.py` 462 / `_falsify_v1171.py` 236）
+ 前端 **+92**（`origin-module.js` 58 新增 / `style.css` +21 / `index.html` +8 / `app.js` +5）。
另有 `verify_frontend_headless.js` **+72 不计入**（它是 `.js`，`measure_code_size.py` 只数 `tests/*.py`）。
新增铁律 **50**。

---

### 🏷️ V11.70 - 冷启动预热：把「模型进显存」从请求路径上挪走

> **一句话**：这一版只处理一个数字。到 V11.69 为止，`TRANSLATION_PLAN.md` 里那句
> 「唯一的断崖是冷启动 22.5 s（一次）」从来没被拆开过 —— 冷的是模型还是服务进程都不知道，
> 那时候谈优化一定打偏。**先量，量完再决定改什么。**

#### 1. 拆开之后：22.5 s 不是稳态，是「开机后第一次」

`tests/measure_cold_start.py`（真模型 qwen2.5 + 真服务 5098 + `--tm-db off`；
时长一律取 Ollama 自报的 `load_duration` 纳秒字段，**不是**「墙钟减去猜的生成时间」）：

| 量什么 | 实测 |
|---|---|
| 模型加载 · **页缓存冷**（开机后第一次） | **21,862 ms** |
| 模型加载 · **页缓存热**（被换出后重载，两轮） | **6,096 / 5,948 ms**（差 2.4%） |
| 服务进程自己的冷启动（进程起到 `/api/stats` 200） | **2.10 s** |
| 首个词页 `/api/word/happy` / 模板命中一条 | 44 ms / 15 ms |
| 模型卸载后第一条真实翻译 | **7,396 ms** |
| 热态三条 | **462 / 534 / 522 ms** |
| 先预热（5.8 s）再翻第一条 | **647 ms** |
| 保活显存 `size_vram` | **4.43 GB** |

三条被这些数字改掉的旧说法：

1. **「冷启动 22.5 s」不是稳态值** —— 它是**页缓存冷**（一次开机一次：4.7 GB 权重从磁盘读进来）；
   模型空闲被换出后重载只要 **6.0 s**。这也是「同一句话量两轮差 72%」的唯一来源
   （第一轮 21.9 s、第二轮 6.0 s；换个会话再跑两轮就都是 6.0 s）。
2. **服务进程自己还有 2.1 s 的冷启动**，以前一直和模型混在一起算，从没单独量过。
   `--db` 打开的是 238 万行的只读库，但连接是惰性的，所以 2.1 s 基本花在 import 与模块初始化上。
3. 冷启动那条翻译的 7.4 s 里，**6.0 s 是加载权重** —— 与用户那句文本**毫无关系**。
   所以「优化生成」没有空间（热态已经 0.46–0.53 s），**能被挪走的只有加载**。

#### 2. 改法只有一处：把加载挪到「还没人在等」的时候

`AIHelper.warmup()` 直连 Ollama 的 `/api/generate`（单字 prompt + `num_predict=1` +
`keep_alive`），`web_api.py` 起一个**后台 daemon 线程** `start_warmup()`，
调用点在 `app.run()` **之前**；`--warm-translate on|off` 控制，默认 **on**。
状态进 `GET /api/ai/status` 的 `warmup`：`state`（`off/pending/running/ready/failed/unavailable`）
+ `load_ms` / `total_ms` / `wall_ms` / `error` / 起止时间。

**为什么用 `/api/generate` 而不是 `/api/chat`**：预热只要「权重进显存」，generate 不套对话模板，
是最小的那次调用。**同一个模型、同一个 runner** —— 实测预热后紧跟的 `/api/chat` 翻译 647 ms
（未预热 7,396 ms），可以互证。

#### 3. 三条纪律（每条都有守卫，坏掉时服务看起来一切正常）

1. **不许影响可用性**。预热是**启动路径上的一次可失败 IO**：Ollama 没开 / 模型没拉 / 超时 / 500，
   全部只留一个 `failed` 状态，服务照常起。**不许 `join()` 同步等** —— 同步的话服务从
   2.10 s 起变成 8.2 s 起，等于把「翻译慢」换成「整站开不了」，是更糟的交换。
2. **可关**。`off` 就**一次都不碰**（预热要占 **4.43 GB** 显存，那是别人的）；
   拼错 `offf` 必须**当场报错退出**，不许静默当成 on —— 那等于偷偷占显存还告诉用户「关掉了」。
3. **不许冒充翻译**。预热直连 Ollama，**不经过 `/api/translate`**：账本的 9 个桶、
   `request_stats['translate']` 一个数都不许动。守卫 §7（运行期）+ §8.6（AST 静态）双查。

#### 4. 真服务实测

冷启动状态下起服务（5098，`--tm-db off`）：

- `/api/ai/status` 在 **1–2 s** 就返回 `running` —— **服务没被预热堵住**；
- **3 s** 变 `ready`，`load_ms = 6064`（与独立量测的 6,096 差 **0.5%**，两个数互相对得上）；
- 紧接着第一条真实翻译 **911 ms**（同一句冷启动是 7,396 ms）；
- 账本 `requests=1 / mt.calls=1` —— **预热那一次没有被记成翻译**；
- 另测「预热进行中到达的请求」：**6.77 s 成功**（排在加载后面），仍比冷启动略快，不会失败。

#### 5. 两个坑（都是「数看着对、其实是假的」）

1. **空 prompt 时 Ollama 只回 `{"done":true,"done_reason":"load"}` —— 一个时长字段都没有。**
   第一版就这么写，于是 `load_ms` 静默变 0，日志打出「加载 **0 ms** / 含往返 6120 ms」：
   既真（确实没取到）又假（让人以为加载不要钱）。**那是 Ollama 的「只加载、不生成」捷径，
   不是加载很快。** 改成单字 prompt + `num_predict=1` 后 `load_duration` 才有值；
   同时把「缺字段」的返回值改成 `None`，不用 `0` 冒充（铁律 26）。
2. **量测脚本自己制造假死**：第一版用 `subprocess.PIPE` 起探测服务、**从不读**它 ——
   Windows 匿名管道只有约 4 KB，启动 banner 一超子进程就阻塞在 `write`，**永远到不了
   `app.run()`**，脚本报「180 s 内没就绪」，看着像服务坏了。改成输出落临时文件。

#### 6. 守卫与复现

`tests/check_warmup.py`（**8 节 / 51 项**）：§1 开关（off 一次不碰 / 拼错当场退出 / 大写归一）、
§2 请求形状（接口、model、keep_alive、`num_predict=1`、**prompt 非空**）、
§3 时长来源（纳秒→毫秒；缺字段必须 `None`）、§4 三种失败都不许抛、
§5 状态机（幂等只打一次 / daemon / 状态迁移）、§6 失败只留状态、§7 不污染账本与分母、
§8 静态（位置在 `app.run` 之前、不许 `.join()`、daemon 关键字、字段集合、接口暴露）。
假绿 `_falsify_v1170` **16/16 + 反向 1/1**（md5 逐字还原）。

```
./venv_rag/Scripts/python.exe tests/measure_cold_start.py     # 3.5 min，含多次真实加载
./venv_rag/Scripts/python.exe tests/check_warmup.py           # 20 s，8 节（假 Ollama，不碰真模型）
./venv_rag/Scripts/python.exe tests/_falsify_v1170.py         # 2.5 min，16 项改坏
```

`API_VERSION` = `APP_VERSION` = **V11.70**（后端第三十六次）；规模
**81,326 → 82,578（+1,252）**（`web_service` **+234** = `ai_helper.py` +81 / `web_api.py` +153；
`tests` **+1,018** = `check_warmup.py` 473 / `measure_cold_start.py` 341 / `_falsify_v1170.py` 204；
前端 **+0**，只换一行版本号）。

---

### 🏷️ V11.69 - 阶段 3：MT 收口 → 链路账本（「只翻没命中的」第一次有了数字）

> **一句话**：这一版**没有新功能**。阶段表里「MT 收口（只翻没命中的，结果落库）」
> 那句话 V11.68 已经做完了；这一版补的是它**没法核对的那一半** —— 到底翻了百分之几。
> 到 V11.68 为止只有 TM 有账本，模板 / 词条 / 术语表各命中多少、几条真进了模型，
> **全部不可见**。一个以「少调模型」为目标的系统，不知道命中率就无法判断它省了多少。

#### 1. 动手前先量：三条「更省」的路，全被实测否掉

| 设想 | 实测（`tests/measure_translate_batch.py`） | 结论 |
|---|---|---|
| 并发 7 条会更快 | 31 条串行 **27.9 s** / 并发 **21.8 s** = **1.28×** | Ollama `NUM_PARALLEL` 默认 1，线程只是在排队；并发时单条被拖到 **12–21 s**（串行 0.3–1.4 s） |
| 让模型一次翻 N 条 | JSON 模式返回 **object**（键值都是译文、重复键被合并）；编号模式 **31 进 32 出** | 与 V11.66 占位符同类失败：模型不保证逐条对齐，且**丢失是静默的** |
| 一页内部去重 | 400 词抽样 **0.3%**（`tests/measure_page_dedup.py`） | 平均每页只有 1.8 条（全库 238 万行 / 253 万条释义）；`hood` 那 31 条是极端个例 |

三个数字合起来：**现有链路上没有「少花时间」的空间了**。warm 后单条 0.3–0.6 s，
唯一的断崖是冷启动 **22.5 s**（一次）。所以这一版只做**可观测**，不做优化。

⚠️ 并发那一条有个副产品值得单独记：**总时长只慢 22%，不代表体感只差 22%** ——
串行是一条条快速出现，并发是等很久然后一起出现（单条 12–21 s）。

#### 2. 实现：`translate_ledger.py`（9 个桶）+ `GET /api/translate/stats`

桶的顺序 = **运行时顺序**（模板 → 词条 → 术语表 → TM → MT → 迷你词典 → 失败），
`empty` / `unrecorded` 是边界情况放最后。**进程内计数，重启清零** ——
这是运行指标不是数据资产；跨重启的持久分布看 `/api/translate/memory`。

#### 3. 三层判据（少一层就只剩一半）

1. **分子**：账本的 9 个桶，每个 `return` 出口记一次。
2. **分母**：`request_stats['translate']`，由 `after_request` 按路径**独立**累加。
3. **守恒**：`sum(桶) == 分母`，接口直接给 `conserved`。

**为什么只有守恒律不够**（本版踩到的设计坑）：
- 分母若也由账本自己加，等式恒真，等于没检查；
- 只要加一个「漏记就记 `unrecorded`」的兜底，**任何出口漏记都变成 `unrecorded` 而非漏账**，
  总数依旧相等。所以逐出口（守卫 §2）与 AST 静态（守卫 §7）是**必需的**，不是重复。
  分工：**守恒抓「整条请求没记」，逐出口 + 静态抓「桶分错」**。

**顺手修掉一个真 bug**：`after_request` 原来写 `'/api/translate' in path`，于是
`/api/translate/memory`（查账本这个动作本身）也算一次翻译请求 —— **查一次账、账上就 +1**。
一个用来对账的数自己去骗自己。改成精确匹配后，账本才成立。这条不是顺手优化，是前提。

**桶与耗时是两件事**：一条请求可能调了模型却最终走兜底（超时 → 迷你词典），
桶记 `mini_dict`、耗时仍算模型占用。所以 `hit()` 只记桶、`note_mt()` 只记耗时。
MT 计时用 `try/finally`：**超时和报错都是真实占用**，只统计成功的会让账本永远好看。

#### 4. 真服务实测（5099 + 真模型 qwen2.5，不是桩）

同一页 6 条打两遍（`tests/probe_translate_ledger.py`）：

| | 第一遍 | 第二遍 |
|---|---|---|
| 出口分布 | template 1 / ecdict 1 / tm 1 / **mt 3** | template 1 / ecdict 1 / **tm 4** / **mt 0** |
| 墙钟 | 2.3 s | **0.3 s** |
| MT 累计 `calls` | 3（avg 613.5 ms / max 843.5 / min 410.5） | **3（没涨）** |

汇总：12 次请求里真的进模型 **3 次 = 25%**，`conserved=True`。
这是阶段 3 唯一能给的承诺 —— **受控层接得越多、重复越少花钱**，而这句话第一次有了数字。

#### 5. 验证

- `tests/check_translate_ledger.py`（新，**8 节 / 50 项**）：§1 模块（桶名受控 /
  快照是拷贝 / 没样本时 `ms_min` 是 `None` 而不是 0）、§2 七个出口逐一、§3 守恒律、
  §4 查账本不污染分母（正向 + 反向）、§5 异常路径记 `unrecorded`、
  §6 MT 耗时含异常调用、§7 AST 静态（每个 `return` 前有 `hit()`，数量相等）、
  §8 隔离（守卫不写生产库）。
- 假绿 `_falsify_v1169` **9/9 + 反向 1/1** 全 HIT（模板漏记 / 分母退回包含匹配 /
  去掉兜底 / 去掉 `try/finally` / 层名不校验 / 快照返本体 / 耗时改桶）。源码 md5 逐字还原。
- 版本文档新增铁律 **48**：账本的分子分母必须来自两条独立的路；有兜底记账就要另配逐出口检查。

#### 6. 规模与版本号

76,849 / 77,200 / …… → 79,981 → **81,326**（+1,345）：
`web_service` **+225**（`translate_ledger.py` 155 + `web_api` 约 70）、
`tests` **+1,120**（`check_translate_ledger` 445 / `measure_translate_batch` 263 /
`measure_page_dedup` 184 / `_falsify_v1169` 146 / `probe_translate_ledger` 82）、
前端 **+0**（只换一行版本号）。
`API_VERSION` = `APP_VERSION` = **V11.69**（后端第三十五次；按 `grep -c "^API_VERSION = "` 的节奏）。

---
### 🏷️ V11.68 - 阶段 2：翻译记忆（TM 表 + 写回），方案里的「32.39%」被证伪

> **一句话**：译文从「模型的一次输出」变成「**库里的一行**」—— 同一句第二次请求
> **不再调 MT**、措辞不再变。但方案里写的「32.39% 的请求是重复串」是**全库静态去重**
> （如果全都预翻过能省多少），TM 是按需长出来的：真实口径是**跨词复用 6.85%**、
> 一页实测 **13.27%**、**70.5% 的词整页一条都不命中**。数字先摆出来，再谈实现。

#### 1. 先证伪口径，再定实现（`tests/measure_tm_scope.py`）

全库 2,380,743 行 / 2,525,917 条释义 / 1,412,855 个词形，2026-10-20 实测：

| 口径 | 释义 | 例句 | 词源 |
|---|---|---|---|
| 原始条数 | 2,525,917 | 857,168 | 1,009,584 |
| 去重后 | 1,725,746 | 751,753 | 482,603 |
| 静态重复率（**只作对照**） | 31.68% | 12.30% | 52.20% |
| **跨词复用**（TM 唯一能自己长出来的来源） | **118,275 种 = 6.85%** | 60,243 = 8.01% | 4,545 = **0.94%** |

抽 **200 个词**、每页按前端真实请求（释义 + 例句 + 词源）算：**324 条请求里
43 条（13.27%）**能在别的词下找到（释义 21.16% / 例句 2.38% / 词源 2.15%），
**141 / 200 = 70.5% 的词整页一条都不命中**。

三条直接结论：

1. **不做预翻**：释义全量去重 172 万条 × 0.5 s ≈ **240 小时**，库约 **441 MB**（平均 49.3 字符估），质量还没人审。
2. TM 的价值不是「跨词命中 13%」，是**同一个词看第二遍不再花钱、措辞不再变**。
3. 词源那 52.20% 的重复是**假象**：真跨词只有 0.94%，重复基本都是同一个词的多行（`bank` 13 行）。

**这也解开了 `TRANSLATION_PLAN.md` §8 那个死结**：「阶段 2 需要真实点击数据，否则表是空的」
—— 写回本身就在产生那份数据（每条 = 一句真被翻过的文本 + 时间 + 模型），
先有鸡还是先有蛋的问题不存在。

#### 2. 表：`data/translation_tm.db`（唯一**可写**的库）

主库只读，TM 是运行时长出来的数据 → 单独一个库，`--tm-db off` 走 `db_switch` 三态。

```sql
CREATE TABLE translation_memory (
    key TEXT PRIMARY KEY,      -- 归一化原文（去首尾空白 + 折叠空白，**不小写**）
    translation TEXT NOT NULL, -- 最终中文（受控层拼好的那个，不是裸 MT 输出）
    source TEXT NOT NULL, model TEXT, glossary TEXT,
    created_at TEXT NOT NULL, hits INTEGER NOT NULL DEFAULT 0, last_hit_at TEXT
) WITHOUT ROWID
```

WAL + `busy_timeout=3000`（Flask `threaded=True`，读写会撞）；每次操作新开连接。

**归一化只做无损的两件事**：折叠大小写实测只多认 **0.56%**（1,725,746 → 1,716,028），
却会让 `Polish`（波兰的）和 `polish`（抛光）撞成同一行 —— 少 0.56% 命中是代价，
静默错译是事故。**门槛 6,000 字符是量出来的**：全库最长真实请求 = 例句 **5,171**
（`json_each` 单条量，不是 `LENGTH(examples)` 那个 31,116 的整个数组）、词源 **3,888**。

#### 3. 三条纪律（每条都有守卫钉住）

1. **只写 MT 真的成功的结果**。迷你词典兜底（V11.19）**不写** —— 降级一旦落库就变永久。
2. **已有的行不覆盖**（`ON CONFLICT DO NOTHING`）。第一行就是权威，改译文用 `UPDATE`，
   不让模型把自己说过的坏话刷回去。
3. **写失败不影响翻译，也不许静默**：`stored: false` + 一次 warning，翻译照常 200。

顺序：模板 → 词条直查 → 术语表 → **TM** → MT → 迷你词典。TM 排在受控层**之后** ——
模板/词条/术语表是**我们定的**，TM 里是**上次模型给的**，撞上时让能改的那个赢。

#### 4. 一个真踩到的坑：写路径建库 → **三个守卫同时假红**

第一版 `remember()` 用 `create=True`。于是任何**没配置过 TM** 的地方（守卫里的
`test_client()`、脚本里 `import web_api`）第一次成功翻译就把库建到
`data/translation_tm.db` 上，并把**桩的假译文**写进去。实测后果：`check_glossary`
的回显桩把 `（法律）A formal accusation.` 存进生产库，随后 `test_translate_contract`
请求同一句直接命中缓存 —— `source` 从 `ai_qwen` 变 `tm`、**该 503 的地方返回 200**，
`check_db_switch` 的计数断言也一起红（`db_switch.resolve(` 6 → 7）。

**三个守卫同时红，而它们各自看代码都没问题** —— 是**用例之间有共享状态**。
两道修法一起上：① 写路径 `create=False`（**只有 `main()` 建库**）；
② 打 `/api/translate` 的守卫统一调 `tests/_isolation.py::tm_off()`（唯一一份隔离实现）。
守卫 §2c 钉住①，假绿 G 证明它能红。

#### 5. 验证

`tests/check_translation_memory.py`（**11 节 / 109 项**）：§1 归一化（含
`Polish`/`polish` 反例）、§2 表结构与门槛（+全库最长请求对账）、§2c 写路径不建库、
§3 三条纪律、§4 **一个词页 7 条：第一遍 7 次 MT / 第二遍 0 次**且全为 `source='tm'`、
§5 受控层优先（库里塞错译文）、§6 降级不落库、§7 `off` 只关缓存不关能力、§8 顺序与来源、
§9 写失败可见、§10 账本口径、§11 守卫自己没写生产库。
假绿 `_falsify_v1168` **11/11 + 反向 1/1**。账本接口 `GET /api/translate/memory`。



















**真服务端到端（5099，真模型 qwen2.5，不是桩）**：同一句
`a small garden tool with a curved blade used for pruning` ——
第一次 `source=ai_qwen` / `stored=true`，服务端 **40,217.4 ms**（含冷启动）；
第二次 `source=tm`、译文逐字相同，服务端 **170.5 ms**（**236×**），
账本 `rows=1 / hits=1 / models=['qwen2.5']`。这一对数字才是「受控」的实际收益：
不是省翻译量，是**同一句不再重花 40 秒、也不会换个说法**。

#### 6. 规模

**78,411 → 79,981（+1,570）**：`web_service` **+457**（`tm_store.py` **332 新增** +
`web_api.py` **+125**）、`tests` **+1,113**（新增 `measure_tm_scope.py` 310 /
`check_translation_memory.py` 597 / `_falsify_v1168.py` 157 / `_isolation.py` 34，
其余是四个守卫各加隔离行 + `check_db_switch` 的计数口径）。前端 **+0**（`app.js` 只换版本号那行）。
基线取自 `72d8ebc` 在临时 worktree 里重跑实测的 **78,411**（与 V11.67 段一致）。

### 🏷️ V11.67 - 判据 6 收口：`off` 时到底显示什么（真浏览器）+ 静态守卫补两个盲区

> **一句话**：翻译四层与判据 1~5 都已落地，只剩判据 6（「关掉不许变空白」）的**行为部分**
> 没验。这一版用**真浏览器**把它验了，同时发现 V11.64 的静态守卫有**两个能绕过去的盲区**，
> 一并补掉。**没有新功能，后端一行没动。**

#### 1. 为什么这一版不能靠无头回归

`docs/TRANSLATION_PLAN.md` §5 原来写着「行为部分在无头回归」。读代码后发现这句话不成立：
`tests/verify_frontend_headless.js` 是**纯桩**（`document` 全是 `noop`、`global.window = global`），
脚本头自己写着「只做运行时能不能跑通，不做长得好不好看」。它数的是**请求条数**和
`showBilingual` 这个状态，**从不渲染 DOM**。

用桩去「验渲染」等于给判据编造证据（铁律 11：无头桩不是真 Vue）。所以这一版改成两条腿：

| | 怎么做 | 进回归吗 |
|---|---|---|
| **行为部分** | 真 Chrome（`agent-browser`）打开 `127.0.0.1:5099`，真实点击、真实切模式 | ❌ 依赖 Chromium，不是每次都能跑 |
| **静态部分** | 补强 `check_def_template.py` §7，覆盖两种绕过写法 | ✅ 每次回归都跑 |

#### 2. 真浏览器验到了什么（判据 6 原文：`off` 时英文原文与中文词义照常显示，只是不自动翻）

搜 `hood`，把下拉切到「🌐 翻译：关」（**走真实 UI，不是改 localStorage**）：

| 检查项 | 结果 |
|---|---|
| `#app` 子节点数 | **2**（模板活着，没白屏） |
| 英文释义 `.def-text` | **4 条，含中文 0 条** |
| 英文例句 `.example-text` | **2 条，含中文 0 条** |
| 词源 `.etymology-text` | **469 字符**（纯英文） |
| ECDICT 中文 `.ecdict-trans` | **照常显示**：`n. 头巾, 兜帽, 覆盖, 强盗` / `vt. 罩上, 覆盖` |
| 译文块 `.def-/example-/etymology-translation` | **0 / 0 / 0**（确实没显示译文） |

再换词到 `happy`（关键：`off` 是**持久状态**，不是当前词的临时状态）：
模式仍是 `off`，英文释义 **3 条全无中文**、例句 **2 条**、
ECDICT `a. 快乐的, 幸福的, 愉快的, 恰当的`、译文块 **0**。

**反向（判据 2「能力常驻」）**：`off` 状态下点一次「🌐 打开翻译」→ 模式回 `ondemand`
并**立刻翻出 7 条**（释义 4 + 例句 2 + 词源 1），`pending` 0、`failed` 0。

#### 3. 静态守卫补的两个盲区

V11.64 的 §7 只有两种判据：`{{ def.text }}` **上方 4 行**内不许有 `showBilingual`；
ECDICT 相关行**同一行**不许有闸门。两种真实写法都能绕过去：

```
① 祖先链：<div v-if="definitionsList.length > 0 && !showBilingual">   ← 在 265 行
              …20 行…
              <span class="def-text">{{ def.text }}</span>             ← 在 285 行
② 间接引用：<div v-if="translateButtonLabel">   而 translateButtonLabel
             = computed(() => … translateMode.value …)     ← 名字对不上，字符串搜不到
```

改法：`html.parser` 建标签栈，取锚点元素的**祖先链上全部** `v-if` / `v-show` / `v-else-if`；
再用 `_computed_bodies()` + 不动点迭代，从 `app.js` 算出「（可能间接）依赖翻译状态」的
**依赖闭包**。gate 里只要出现闭包中任一个标识符就红。

**闭包必须自动展开、不手抄名单**：手抄会随代码过期（铁律 1），而「新加一个 computed
把闸门包起来」正是最像正常重构的写法。

实测闭包 = 6 个名字：根 4 个（`translateMode` / `zhRequestedForWord` / `alwaysHidden` /
`showBilingual`）+ 自动展开出 `translateButtonLabel` / `translateButtonTitle` ——
**这两个正是手抄名单一定会漏的**。

#### 4. 守卫与假绿

| 项 | 数 |
|---|---|
| `check_def_template.py` §7 断言 | 7 → **19 条**（新增 §7.6~§7.9 + 5 个锚点） |
| 全套总数 | 167 → **179 项** |
| 锚点祖先链 | `def-text×1`、`example-text×1`、`etymology-text×1`、`ecdict-body×1`、`ecdict-trans×2` |

`tests/_falsify_v1167.py` **3 正向 + 1 反向全部 HIT**：

- **A 远处祖先**：闸门挂到 20 行外的容器上（4 行窗口看不见）→ `§7.9 .def-text` 红
- **B 间接引用**：gate 改成引用 `translateButtonLabel` → `§7.9 .def-text` 红（闭包真的展开了）
- **C ECDICT 锚点**：`.ecdict-body` 自身的 `v-else-if` 混进闸门 → `§7.9 .ecdict-body` 红
- **D 反向约束**：坏源码 + 把 §7.9 条件改成恒真 → 那条消息**消失**（证明红的是它）

#### 5. 两套版本号：这一版只动前端

`web_service/` **一行没动**（`git diff --stat` 只有 `tests/` 与 `app.js` 一行），
所以照 V11.48 的先例：`APP_VERSION` **V11.66 → V11.67**，`API_VERSION` **停在 V11.66**。
真服务实测：`/js/app.js` → `V11.67`、`/api/stats` → `V11.66`。

#### 6. 顺手修正

`docs/TRANSLATION_PLAN.md` 的更新记录表里，V11.65 与 V11.64 两行**物理顺序颠倒**
（上一版插入位置没放对）。只调行序，**内容一字未改**。

#### 7. 规模

`tests/measure_code_size.py`：**78,170 → 78,411（+241）**，全部在 `tests`
（`check_def_template.py` **+138** / `_falsify_v1167.py` **+103**），前端 **+0**
（`app.js` 只是替换一行版本号，行数不变）。基线取自 `5c8fec8` 的 worktree 实测。

#### 8. 踩到的坑（已进 AGENTS §5 铁律 45）

`agent-browser` 对**不在视口内**的元素执行 `click` 会返回 `✓ Done` 但**事件根本没触发**。
第一次点「翻译本词」就是这么假的：按钮 class 没有 `active`、文本还是「翻译本词」，
看起来像「翻译功能坏了」。真实原因是元素在页面下方没滚进来。
**每次点击后必须回读状态**，不能信工具的 ✓。

### 🏷️ V11.66 - 受控翻译第 ① 层：术语表（括号里的术语固定成中文；机制被实测改了一次）

#### 1. 是什么

V11.64 让模板句不经过模型，V11.65 让单词语义走数据库。剩下的问题在**括号**里：
`(law) A formal accusation…` 的 `(law)` 每次由模型现场译，今天是「（法律）」，
明天是「（法律上而言）」「（法律方面）」——**同一个术语两种译法**，而且错了没地方改。

本版落地 `docs/TRANSLATION_PLAN.md` 四层路线的第 **①** 层（术语表）：

- `(law)` → **（法律）**、`(rare)` → （罕用）、`(by extension)` → （引申）、
  `(computer science)` → （计算机）、`(countable)` → （可数）……
- 表 **71 条**（`labels` 32 + `terms` 39），一个 JSON 进仓库、可 diff、可审；
- 它是**滤镜不是闸门**：不决定「要不要翻」，整句照译，只有括号里那个词由我们定。
  对照 ①b 词条直查：那个是闸门（整条命中就返回、不生成）。两者同在 ① 那一格、机制相反。

#### 2. 先量：这一层到底有多少对象

`tests/measure_glossary_terms.py`（新，全库 2,525,917 条释义 / 55 s）：

| 口径 | 数 | 含义 |
|---|---|---|
| 句首括号标签（旧 32 条白名单内） | 757 = **0.030%** | 受控位置 |
| 任意位置白名单标签 | 1,784 = **0.071%** | 只靠那 32 条，这层几乎没有对象 |
| **本层实际认的全表（71 条）** | 5,231 = **0.207%** | 扩表后约 3 倍 |
| 其中恰好一个标签（本层处理） | **5,156 = 0.204%** | |
| 　· 句首 → 拼到前面 | 2,775 | 位置正确 |
| 　· 其余 → 拼到句末 | **2,381** | **位置会丢，本版已知代价** |
| ≥2 个标签 → 不做 | 75 = 1.4% | 见 §4 |
| 非白名单括号取值 | **93,609 种** | 开放集：`something`(3448)、`ch₃`、`(1608–1763)`、`(richmonds on wikipedia)` |

`(law)` 抽样 **30 条人眼核对**：全部是语域/领域**标签**，没有一条是「法律」这个真词 ——
这定下了本层的判据：**只认「括号内整串等于表键」这个受控位置**，
句子中间的裸词（`the law of the land`）一个字都不许碰。

> 口径提醒：**0.204% 不是命中率**。滤镜不决定「要不要翻」，把覆盖率当命中率读，
> 就会得出「这层没用」的错误结论 —— 它防的是「同一术语两种译法」，不是「省翻译」。

#### 3. 机制被实测改了一次（这是本版最重要的一条）

方案文档原本写的是「术语先换占位符，翻完还原」。**实测不成立**，
`tests/probe_glossary_token.py`（8 条真实带标签释义 × 6 种令牌形态，真模型 qwen2.5）：

| 令牌形态 | 原样保留 | 核心在、包装被改 | 静默丢失 |
|---|---|---|---|
| `⟦GLOS7_1⟧` | 2 | 2 | 4 |
| `GLOS7X1`（裸词） | 5 | 0 | 3 |
| `<<GLOS7_1>>` | 4 | 0 | 4 |
| `[[GLOS7_1]]` | 5 | 0 | 3 |
| `（罕用）`（直接把中文写进去） | 5 | 0 | 3 |
| `【罕用】` | 5 | 0 | 3 |

上限 **62.5%**，而且**丢失是静默的**：模型把令牌整段删掉，甚至把标签自己改写进句子
（`(rare)` → 「（罕见用法）」）。也就是说「还原」这一步**永远等不到要还的东西，
输出看起来却完全正常** —— 这比报错糟得多。

改成**确定性**做法（没有令牌，就没有令牌可丢）：
**把标签整个删掉 → 剩下的英文整句送去翻（上下文完整）→ 把固定中文按「首 / 尾」拼回去。**

为什么不做得更准（按标签切段、位置精确）—— `tests/probe_glossary_splice.py` 实测 6 条里
**4 条译坏**：`…mast, spar, or` 这种残句单独送翻会**选错词义**（`plant` → 「植物」、
`abroad` 原样漏出、`kindred by birth` → 「同源而生」）。
**位置准但词义错，比位置偏但句子通更糟**，所以选前者，并把「位置会丢」写进指标表。

#### 4. 实现

- `web_service/glossary.json`（新，94 行）：表本身。两个区**取值故意不同**：
  `labels` 32 条 = **模板层（②）的白名单**，与 V11.64 逐字相同；
  `terms` 39 条 = 术语表层额外收的。合并会改变 V11.64 已测的 798,616 / 81.28%，
  所以分开存、由守卫用**指纹**（32 条的 md5）钉住。
- `web_service/glossary.py`（新，192 行）：纯函数 + 只读，不查库不联网。
  `plan(text)` 返回「剥掉标签的英文 + 固定中文 + 位置类别」，`compose()` 负责拼回去；
  表读不到 / 不是合法 JSON / 两区键重复 **一律抛 RuntimeError**（空表和「没有固定译法」长得一样，
  不许静默降级）。句末标签插在**句末标点之前**，否则中文里会出现「。（罕用）」。
- `web_service/def_template.py`（**−26 行**）：删掉内联的 32 条 `LABELS`，改成
  `from glossary import LABELS` —— 全项目**只有这一份表**（铁律 1），
  取值逐字未变（`check_def_template` 仍 167 项全绿）。
- `web_service/web_api.py`（+40 行）：在 en→zh 守卫里算 `gplan`，MT 前用 `gplan['masked']`，
  命中时响应多一个 `glossary: ['law']` 字段（让「这条被术语表改过」看得见）。
  **只处理恰好一个标签**：两个括号要两个插入点，而拼接只有首/尾两个位置，硬拼会叠在一起 ——
  75 条（1.4%）明知不做，交 MT。整条输入只有一个括号（`(law)`）时 `source='glossary'`，
  **MT 一次都不调用**。

#### 5. 守卫（9 节 / 84 项）与假绿

`tests/check_glossary.py`（新，495 行）：§1 表形状（键归一化 / 译文是中文 / 两区不许重复 /
文件缺失必须炸）、§2 单一来源（`labels` 指纹 + `def_template` 不许留第二份字面量）、
§3 受控位置（10 条反例：`the law of the land` / `(laws)` / `(born in germany)` / 两个标签…）、
§4 拼接（前缀 / 句末插标点前 / 纯标签不产出空串 / 拼完不许残留英文标签）、
§5 判据 5（**回显桩**：桩把英文原样吐回，标签没剥就会在译文里看见 `law`）、
§6 全库对账（**独立复算，不调 `plan()`** + 抽样交叉核对）、§7 死配置报数、
§8 结构（`plan` 必须在 `translate` 之前且送的是 `masked`）、§9 失败可见。

假绿 `_falsify_v1166`：**5 前向 + 1 反向全 HIT**（句末拼接不认标点 / 标签没剥就送 MT /
模板层白名单取错区 / 两个标签也硬拼 / 语言守卫只剩 en），md5 逐字还原。

⚠️ 第一次跑 D 项是 **MISS**，但**不是守卫生效失败**：D 确实让守卫变红了，
红的是我**预期的同一条断言**、只是 marker 少写了「，交 MT」四个字（铁律 39 的邻居）。
改成整串之后 5/5。

回归 **28 套全绿**（23 套 `check_*.py` + 4 套 `test_*.py` 契约 + 无头 32 节；上一版 22+4+1 = 27）。
死配置报数（只报不删，`labels` 是模板层共用的）：**1 条一次没命中**（`vulgar`）、
**14 条 < 20 次**。真服务 `api_version = V11.66`：

| 输入 | 返回 |
|---|---|
| `(law) A formal accusation against somebody (often in a court of law).` | `（法律）对某人的正式指控（通常是在法庭上）。` + `glossary:["law"]` |
| `A crack which has sprung up in a mast, spar, or (rare) a plank or seam.` | `桅杆、杆索或板缝中出现的裂缝（罕用）。`（**标签移到句末**，见 §2） |
| `(law)` | `source=glossary` / `（法律）`（MT 没被调用） |
| `plural of pie` | 仍是 `source=template` |
| `hood` | 仍是 `source=ecdict` |
| `a small garden tool with a curved blade` | 仍是 `source=ai_qwen`，**不带** `glossary` 字段 |

#### 6. 已知代价与下一步

- **句中标签的位置会丢**（2,381 / 5,156 = 46.2%）。这是「固定译法」换「位置」，
  方向与方案一致（① 的目的就是「同一术语永远同一译法」）；要位置精确需要切段，
  而切段的代价是选错词义（§3 实测）。**不是遗漏，是选择。**
- 多标签 75 条不做；`vulgar` 一次没命中（模板层共用，不删）。
- 表还能长，而且**扩表是安全的**：滤镜部分覆盖没有代价，表外的标签原样留给 MT ——
  这一点和闸门相反（①b 漏了就整条没有译文）。收录门槛：括号内 ≥ 20 次 + 中文是词典惯例；
  地名 / 机构 / 开放集领域名一律不收（`(richmonds on wikipedia)`、`(born in germany)`、
  `(civil parish)` 就混在同一批候选里）。
- 判据 5 在 ① 层补齐了，`docs/TRANSLATION_PLAN.md` §5 现在只剩**判据 6 的行为部分**空着。

#### 7. 规模

**76,887 → 78,170（+1,283）** = `web_service` **+206**（`glossary.py` +192 新增 /
`web_api.py` +40 / `def_template.py` −26）+ `tests` **+1,077**（`check_glossary.py` 495 /
`measure_glossary_terms.py` 235 / `probe_glossary_token.py` 128 / `_falsify_v1166.py` 116 /
`probe_glossary_splice.py` 103）+ 前端 **+0**（只改 `APP_VERSION` 那一行）。
另有 `glossary.json` **94 行不计入**（不是 `.py` / `.js` / `.css` / `.html`，口径见版本统计）。

> ⚠️ **顺手纠正一个数**：V11.65 段记的规模是 **76,849（75,758 +1,091）**，
> 本版在 `78e628f` 的临时 worktree 里重跑 `measure_code_size.py`，实测是 **76,887**
> —— **多 38 行**（`web_service` +8、`tests` +30）。原因是 V11.65 那次数字**量早了**：
> 之后给 `check_dict_layer.py` 和 `web_api.py` 补的注释没有计入。
> 所以 V11.65 的真实增量是 **+1,129**，不是 +1,091；本版基线用**重跑值 76,887**（铁律 26）。
> 旧段里的 76,849 **没有就地改** —— 那是历史快照，改不改要用户点头。

### 🔎 V11.65 - 翻译链第 ①b 层：整条是词条就走数据库（全库释义命中 1.451%）

#### 1. 是什么

V11.64 之后，`plural of pie` 这类模板句已经不经过模型了；但**单词语义**还在花模型调用：
界面搜索框旁边的「翻译」按钮（`index.html:70` → `app.js:2430`）送的正是**一个词**，
而 ECDICT 里本来就有它的中文（`hood → n. 头巾, 兜帽, 覆盖, 强盗`）。
更难看的是：`/api/ecdict/<word>` 的注释从 V11.37 起就写着 `translation` 是
「翻译接口 503 时的离线兜底」，但 `api_translate` **从来没调用过它** —— 兜底一直是
硬编码的 34 条 `_MINI_TRANSLATIONS`。**库早就有，接口没接上。**

本版把它接上，作为 `/api/translate` 的第 ①b 层：整条输入**恰好是某个 ECDICT 词条键**时，
直接返回词典中文，响应带 `source='ecdict'` + `key` + `match='exact'`，**MT 不再被调用**。

#### 2. 先量：这一层能答多少、会不会越界

`tests/measure_dict_layer.py`（新，全库只读扫描）回答了四个问题：

| 问题 | 实测 |
|---|---|
| `entries.word` 唯一吗（`fetchone()` 的前提） | **770,611 行 / 770,611 个 distinct，重复 0** |
| 主库 2,525,917 条释义里有多少条**整条**就是词条键 | **36,663 = 1.451%**（去重 17,534） |
| 命中的键有多长 | 最长 **6 词 / 25 字符**；1 词 13,763、2 词 3,043、3 词 535、4 词 172 |
| 会不会抢走模板层 | **0 条重叠** |

命中的样例也说明这一层答的是**什么**问题：`unconstrained`、`complimentary`、`on the spur of the moment`
—— 全是「这个词/这个词组本身什么意思」，不是「这句话怎么讲」。

#### 3. 门槛是量出来的，不是拍的

真实命中最多 **6 词**；8 词以上的键只有 **214** 个，其中 33 个是 `[网络]`，
其余 181 个**一半是成语、一半是语料整句**：

- 成语：`a friend in need is a friend in deed` → 患难中的朋友才是真正的朋友
- 整句：`an elderly man rented the big red house` → 一位老年人租下了这栋红色大房子
- 软件串：`add the sender of this message to the address book` → 将此消息的发送人加入地址工作薄

这三类在**形态上分不开**（都没有 `[网络]` 标记），所以门槛定在 **7 词**：
真实数据一条都不切，整句键一条都进不来。代价是约 **302 个 8 词以上的长短语**
（`a default in the payment of a loan` → 拖延偿还贷款）也一并交给 MT —— 明知而为之。

#### 4. 抓出来的三件事

1. **「库里有中文」要看它答的是哪一格。** ECDICT **47.57% 是多词条目**（366,599 / 770,611），
   所以「词级 vs 句级」不是判据；真正的分界是**条目（可查的头上词）vs 运行文本（对词条的描述）**。
   实测「主库释义整条等于某个键」只有 1.451%，而且这些命中的样例（`unconstrained`）
   是「单词当同义释义」的巧合，不是它翻过那句话。已写成 ARCHITECTURE 铁律 44。
2. **`translation LIKE '%。%'` 是个陷阱。** 命中 550 条，逐条看**全是噪声**：
   `[网络] 。`、`[网络] 。。`、医学缩写被句号切断。只看这个数会得出「ECDICT 有句级译文」。
3. **归一会「越改越聪明」。** 第一版想过加词形还原/剥冠词，试了一下：`to no degree`
   退化成 `degree` 就会拿到「学位」（正确是「绝不」）——
   **静默错译比不译糟**。所以只做三件事（小写 / 折叠空白 / 去尾部标点），
   守卫 §1 把「the tree 不许变 tree」「holding 不许变 hold」写成反例。

#### 5. 改法（前后端合计 +123 行，前端只动一行版本号）

1. `web_service/ecdict.py`：新增 `normalize_lookup()` + `lookup_translation()`，
   返回 `(entry, reason)`，**七种 reason** 分开（`empty` / `too-long` / `db-off` /
   `db-missing` / `db-broken` / `no-key` / `no-translation`）——
   「库关了」和「库里没有」不是一件事（V11.60 的教训）。
2. `web_api.py`：`/api/translate` 在模板层之后、AI 之前插第 ①b 层；
   库不在时打一行 warning（降级不许静默）；迷你词典的注释改成**实测事实**。
3. 前端**只改了 `APP_VERSION`**：`api.js` 只读 `data.translation`，词条译文天然走同一条路。

#### 6. 验证

`tests/check_dict_layer.py`（新，460 行 / **9 节 / 89 项**）：§1 归一化正反例与幂等、
§2 键唯一性、§3 真命中（中文 / 非空 / 非 key / 多行不截断）、§4 反向约束（自由文本 0 命中）、
§5 门槛常量、§5b 全库复算 + **抽样对账**（键集合口径必须与真函数一致）、
§6 判据 5（把 `AI_HELPER.translate` 换成「一被调用就抛异常」的桩，词条命中必须仍 200 +
`source='ecdict'`；反向要求自由文本必须仍走 MT）、§7 迷你词典名录、§8 库关掉时 reason、
§9 结构（词条分支的源码位置必须在 MT 之前）。

**改了一条旧契约，并说明为什么不是「改判据掩盖回归」**：
`tests/test_translate_contract.py` §4 原来钉死 `happy` 的译文必须等于迷你词典那句 `快乐的`，
第 ①b 层上线后它必然红（现在返回 `a. 快乐的, 幸福的, 愉快的, 恰当的` / `source=ecdict`）。
改法是把它拆成两条：①**能力**（AI 挂了也必须出中文、不许原样返回英文、来源 ∈ {ecdict, local_dictionary}）；
②**迷你词典不许变死配置**（把 ECDICT 关掉后 `happy` 仍须由它兜住）。
14 条 → **19 条**。⚠️ 只改 ① 不改 ② 就是掩盖回归 —— 那 34 条会从此再也测不到。

两处**守卫自己抓出来的错**：
- §5b 第一版复算出 36,683，比真函数多 20 —— 因为键集里收了「有键但无译文」的条目，
  真函数对它们返回 `no-translation`。**是复算口径错了，不是被测代码错了**；
- §7 让我发现代码注释里「34 条全部在 ECDICT 里」是假话：`mishappy` / `nonhappy` / `semihappy`
  是派生词，ECDICT 没有词条，**今天仍会落到迷你词典**。注释已改成事实，名单写进守卫。

假绿 `_falsify_v1165`：**5 前向 + 1 反向全 HIT**（删词条分支 / 归一化去 lower / 门槛 7→99 /
把 key 当译文 / 查不到就退一步用第一个词），md5 逐字还原。
回归 **27 套全绿**（22 套 `check_*.py` + 4 套 `test_*.py` 契约 + 无头 32 节；上一版是 21+4+1 = 26）；
真服务 `api_version = V11.65`：

| 输入 | 返回 |
|---|---|
| `hood` | `source=ecdict` / `n. 头巾, 兜帽, 覆盖, 强盗` |
| `give up` | `source=ecdict` / `放弃, 停止, 献出…` |
| `on the spur of the moment` | `source=ecdict` / `凭一时冲动; 日不移晷` |
| `plural of pie` | 仍是 `source=template` / `pie 的复数`（顺序没被抢） |
| `a small garden tool with a curved blade` | 仍是 `source=ai_qwen`（自由文本不被吞） |

#### 7. 规模

**75,758 → 76,849（+1,091）** = `web_service` **+123**（`ecdict.py` +75 / `web_api.py` +48）
+ `tests` **+968**（`check_dict_layer.py` 460 / `measure_translation_sources.py` 226 /
`measure_dict_layer.py` 154 / `_falsify_v1165.py` 128）+ 前端 **+0**。
基线是 `0a0180f` 在临时 worktree 里跑 `tests/measure_code_size.py` 实测的 75,758。

### 🧩 V11.64 - 受控翻译第 ② 层：模板句不再交给 MT（覆盖模板类 81.28%）

#### 1. 是什么

V11.63 把「请求闸门」做对了，但每条释义**仍然交给模型现场翻**：同一个 `plural of pie`，
今天译「pie 的复数」，换个模型或温度就可能是「pie 的复数形式」甚至「pie 的多个」——**错了也没地方改**。
本版落地 `docs/TRANSLATION_PLAN.md` 四层路线里的第 ② 层（模板）：

- `plural of X` → 「X 的复数」、`third-person singular simple present indicative of X` →
  「X 的现在时第三人称单数」、`a surname from German` → 「源自德语的姓氏」；
- **命中即固定译法，MT 不得覆盖**（判据 5）：`/api/translate` 里受控层分支排在 AI **之前**，
  响应 `source='template'` 并带 `rule`（哪个句式命中的，可追责）；
- 槽位（`X`）**原样保留英文** —— 它指向的是另一个词条，译成中文反而让人不知道该查哪个词。

#### 2. 先量（这一步把「top 10 句式」变成了「31 条」）

`tests/measure_template_patterns.py`（新，全库 2,380,743 行 / 2,525,917 条释义 / 79.7 s）
把模板句拆成「框 + 槽位」再分桶，结论和 `TRANSLATION_PLAN.md` 的初稿不一样：

- top 10 框占模板 **78.81%**，但第 7～11 名的 `a number of …` / `a village in …` /
  `a town in …` 尾部是**开放地名集**（`a village in Fresno County, California`）——
  要译对它需要一张比语言表大两个数量级的地区表，本层**不做**，`render()` 返回 `None` 交 MT；
- `a surname from` 的语言名有 **1,020 种**（前三名只占 40.6%）→ 语言表按实测频次写 100 条，
  表外**不音译**（`Old French` 是「古法语」，不是「旧法语」）；
- 反过来，`a placename:` / `a place name:` / `a male given name` 这类**整句固定**，
  一条规则只要一行代码 → 全收。

所以规则表按「能不能**确定地**译出来」筛，不按「排名前 10」筛 → **31 条**。

#### 3. 全库结果（`tests/check_def_template.py` 实测，约 2 分钟）

| 指标 | 数 |
|---|---|
| 命中 / 全部释义 | **798,616 / 2,525,917 = 31.62%** |
| 命中 / 模板类释义（982,547） | **81.28%** |
| 自由文本被误伤（反向约束） | **0 / 1,543,370** |
| 未命中：框不在表里（绝大多数是地名） | 119,961 |
| 未命中：尾部带逗号/括号/冒号（列表或从句） | 56,246 |
| 未命中：语言名不在表里 | 7,624 |

#### 4. 这一层抓出来的三件事

1. **死配置不是「0 命中」那么干净。** 第一版写了 43 条，全库跑下来
   `antonym of` / `hypernym of` / `hyponym of` / `alternative capitalization of` /
   `past participle form of` / `superlative of` **一条都不命中**（真实用法全在句子中间：
   `… serve as the antonym of …`），另有 8 条只命中 1～79 次 → 共删 14 条，剩 31 条。
   门槛写进守卫：**命中 < 20 条的规则算死配置**（收益不抵维护成本）。
2. **`comparative form of` 看着有 3,321 条，能用的一条都没有。** 真实形态是
   `comparative form of able: more able` —— 冒号后面是它自己给的屈折形式。
   本层**不拆** `A: B` 这种结构（拆错就是错译），整批留给 MT。
3. **量测脚本自己有病（V11.63 那个 38.90% 的判据）。** 守卫 §4 报出 8 条「自由文本被当模板」，
   追下去是粗类判据的屈折-of 正则把 `inflection of` 写进了交替项，而模式后面还要求一个 `\bof\b`
   —— 等于要求两个 `of`，于是 `inflection of be able to:` 这类**真模板**被算成自由文本。
   修完 38.90% 不变（多算进 10 条，小数点后两位没动），但**口径**对了。

#### 5. 改法（四处，前端零改动）

1. `web_service/def_template.py`（新，354 行）：纯函数 `render()`，**不查库、不联网**；
   规则表 / 语言表 / 标签白名单**唯一一份**（前端不存第二份）；`kind` 三种 ——
   `of`（槽位原样保留）/ `lang`（语言名换中文）/ `fixed`（整句固定）。
2. `web_api.py`：`/api/translate` 在 AI 之前插受控层分支（**顺序就是判据 5 的实现**），
   只在 en→zh 生效，返回 `source='template'` + `rule`。
3. 前端**一行没改**：`api.js` 只读 `data.translation`，模板译文天然走同一条路。
   `APP_VERSION` 仍同步到 V11.64（版本号是应用级，不是「改了 JS 才升」）。
4. `docs/`：`TRANSLATION_PLAN.md` 新增 §9（实测与取舍），`ARCHITECTURE.md` 加铁律 42/43。

#### 6. 验证

- `tests/check_def_template.py`（新，426 行 / **8 节**）：§1 规则表自洽（**顺序不变量**：短框不许抢先长框）、
  §1b 逐条契约（不查库，`--skip-db` 时靠它）、§2 每条规则真实命中且 **≥20**、§3 覆盖率、
  §3b 未命中分桶、§4 **反向约束**（自由文本 0 命中）、§5 译文形态（槽位原样 / 框英文不许漏）、
  §6 **判据 5**（把 `AI_HELPER.translate` 换成「一被调用就抛异常」的桩：模板命中必须仍 200 +
  `source=template`；同一节反向要求**自由文本必须仍走 MT**）、
  §7 **判据 6 的静态部分**（释义英文 / 例句英文 / ECDICT 卡片都不许挂在 `showBilingual` / `translateMode` 上）。
- 假绿 `_falsify_v1164`：**5 前向 + 1 反向全 HIT**（删规则 / 短框遮蔽长框 / 槽位小写化 /
  受控层短路（等价 MT 先行）/ 兜底返回假译文），md5 逐字还原。
- 回归 **26 套全绿**（20 套 `check_*.py` + 4 套契约 `test_*.py` + 无头 32 节 + 启动冒烟）；
  真服务 `api_version = V11.64`，`plural of pie` 返回 `source=template` / `translation="pie 的复数"`。

#### 7. 规模

**74,601 → 75,758（+1,157）** = `web_service` **+379**（`def_template.py` 354 + `web_api.py` 25）
+ `tests` **+778**（守卫 426 / 量测 208 / 假绿 140 / 旧量测脚本 +4）+ 前端 **+0**。
基线是 `de4a3b6` 在临时 worktree 里跑 `tests/measure_code_size.py` 实测的 74,601
（数值与 V11.63 段相同，但这是**重跑**，不是照抄）。

### 🔀 V11.63 - 翻译三态化：把「显示开关」改成「请求闸门」（默认按需）+ 词性中文

#### 1. 是什么

V11.3 起是「默认全自动双语」，但 `showBilingual` 只是**显示开关**：它只出现在
`index.html` 的 4 个 `v-if` 上（275 / 315 / 339 / 361），而换词时
`translateDetailContent()` 是**无条件**调用的（`handleSearch` 里）。
也就是说：**把双语关掉，请求照样一条不少地发出去，只是结果不显示。**

本版把「显示」与「请求」拆成两件事：

- `translateMode` = `off` / `ondemand`（**默认**）/ `always`，落 `localStorage`；
- 唯一闸门 `applyTranslateModeOnWordLoad()`：**只有 `always`** 在换词时自动翻；
- `ondemand` 点「翻译本词」才请求 —— 这是翻译记忆（TM）唯一的数据来源；
- `off` 不请求也不显示，但那个按钮点一下就切回 `ondemand` 并**立刻**翻译（能力常驻）；
- 展开释义分组 / 展开例句也受闸门约束（否则「多看点例子」会变成一次隐形请求）。

顺带把**词性**中文化：后端在 `merged` 里补 `pos_labels`（复用 `pos_norm.pos_label()`，
词性的唯一权威），前端顶部词性标签与行内 `def.pos` 显示中文。
**前端不存第二份英文→中文映射**；没配中文的码原样显示（宁可不译，不许猜）。

#### 2. 先量（「默认按需」这个决定就是拿这些数做的）

| 量什么 | 结果 |
|---|---|
| 每换一次词的翻译请求 | **7 条**（4 条可见释义 + 2 条例句 + 1 条词源；`happy` / `bank` / `time` / `dictionary` 都是 7） |
| 7 条并发墙钟（热态） | **2.24 s**（单条 0.80–2.24 s） |
| 冷启动第一条 | **27.9 s**（`keep_alive=30m` 之后重置） |
| 展开全部分组 | ≈ **43 条**（22 释义 + 20 例句 + 1 词源），是默认的 6 倍 |
| 翻译缓存 | **没有**：主库 5 张表无缓存表，`web_service/*.py` 无一句 `INSERT INTO … translation`；换词即清空 → 回看上一个词要全部重翻 |
| 全库词性 | **31 个码**（`noun` 1,342,332 / `verb` 352,084 / `adj` 319,211 …），`POS_LABELS` 已覆盖 29 个 |

还有一条决定了「改默认值不会假红一片」：**现有回归不依赖默认值** ——
`tests/` 下 `grep showBilingual|自动翻译|默认双语` **零命中**，
`verify_frontend_headless.js` 里 4 处翻译断言全是**显式调用** `translateDetailContent()`。

为什么不是「关」：它和「按需」在请求成本上**完全等价**（都靠闸门），
差别只有「入口藏不藏」——藏了就违 `TRANSLATION_PLAN` 判据 2（一屏内可开）。
为什么不是「总是」：它把 2–28 s 挂在**每一次换词**上，且因为没有任何缓存表，
结构上**永远不会变好**。

#### 3. 改法（四处，都是加法）

1. `app.js`：`translateMode` + `loadTranslateMode()`（`localStorage` 值**先验形态**，脏值回退默认）
   + `showBilingual` 从 `ref` 改成**派生 computed**（`off` 永假 / `always` 默认真 / `ondemand` 点过才真）
   + `onTranslateButton()` 一个按钮三种语义 + `applyTranslateModeOnWordLoad()` 闸门。
2. `index.html`：三态 `<select>`；按钮文字改由 `translateButtonLabel` 计算；
   词性标签与 `def.pos` 走 `posZh()`。
3. `web_api.py`：`merged.pos_labels`（与 `pos_list` **同序等长**，末尾统一生成一次）。
4. `style.css`：`.translate-mode-select` 十行（补齐 `<select>` 的原生差异）。

#### 4. 验证

- 无头回归新增 **§32（9 条断言）**：闸门确实挂在 `handleSearch` 上（且没有裸调用绕过它）、
  按需 0 请求 / 点击 4 条 / 收起再展开不重复请求、总是换词即翻、关 ≠ 删除、
  模式落盘且非法值不改状态、词性中文来自后端。
- `check_word_payload.py` 新增 **§5**（总数 249 → **302** 项）：`pos_labels` 同序等长、
  有中文的必须真换成中文、没中文的必须原样，并与 `pos_label()` **独立复算**一致。
- 假绿 `_falsify_v1163`：**4 前向 + 1 反向全 HIT**（md5 逐字还原）。
- 回归 **26 套全绿**（24 套 Python + 无头 32 节 + 启动冒烟）；
  真服务 `api_version = V11.63`，`happy` / `time` 的 `pos_labels` 与 `pos_list` 对齐。

#### 5. 规模

**74,261 → 74,601（+340）**。基线是 `c88fa49` 在临时 worktree 里实测的 74,261
（含前两个提交新增的 `tests/measure_translation_templates.py` 218 行），
不是 V11.62 段那个 74,043 —— 拿旧基线会算出虚的 +558。

### 🧹 V11.62 - 词条详情不再下发 `etymology_detail`（零消费字段，纯白传）

#### 1. 是什么

`query_word_metadata()` 给每个 `sources[source]` 附 **10 个字段**，其中 `etymology_detail`
（`{etymology_templates, etymology_text, …}` 整块原始结构）**前端一次都没读过**。
本版把它从响应里删掉。**数据仍在 `words.etymology_detail` 列里，一行没动**；
`etymology_text` 照旧下发，可见信息一个字没少。

#### 2. 先量：我自己的措辞被否掉了一半（铁律 8）

这件事最早是以「白传的**大头**」提出来的。实测**方向对、量级错**：

| 量什么 | 结果 |
|---|---|
| 12 个常用词，整条 `/api/word/<w>` 响应 | **2,430.3 KB** |
| 其中 `etymology_detail` | **64.5 KB = 2.7%**（模板部分 15.7 KB = 0.6%） |
| 其中 `relations_by_source` | **≈60%**（`time` 单字段 271.1 KB = 62.3%） |
| 其中 `relations_flat` | **≈40%**（`time` 178.8 KB = 41.1%） |
| 全库该列 | **2,380,743 行 / 均 324 B/行** |

所以准确的说法是「**它不是大头，它是零消费**」—— 这两个结论不能混着用。
大头 `relations_by_source` / `relations_flat` 是**同一批关系的两份投影**，
**都有消费者**（`app.js` 主用 + 兜底、`graph-module.js` 建树），
删它们要先改前端兜底逻辑（那是**改契约**），**本版一个字节都没动**。

删的依据只有一条，但足够硬：`grep -rn etymology_detail frontend/vue_latest` → **0 命中**。

⚠️ 顺带记一个必须提防的**分母陷阱**：只算 `metadata` 这一块时，它占 **35.2%**
（6 词 147.0 → 226.8 KB），看上去「三分之一都在白传」；一旦放回整条响应（再加 relations），
只剩 **2.7%**。**同一个字段，两个分母差 13 倍** —— 报数不说清分母就是虚报（铁律 16 的同类）。

#### 3. 改法一件（不新增接口、不改库、不改前端）

删掉 `metadata` 字典里的那一行，换成 10 行注释写明**为什么**（实测占比、消费者在哪、
将来怎么**按需**加回来，别整块搬）。`API_VERSION` / `APP_VERSION` → V11.62。

#### 4. 验证

- 新守卫 `tests/check_word_payload.py` **250 项 / 4 节**：
  §1 该没的必须没（6 个词 × 每个 source 都不许出现该字段 + §1.2 非空转检查）；
  §2 **该在的一个都不许少**（9 个 per-source 字段 × 每个 source + 4 个顶层字段）；
  §3 前端源码不许再引用它 + **判据自检**（拿一个确含该串的文件证明扫描器真能命中 ——
  否则「0 命中」可能只是扫描器坏了）；
  §4 体积**只打印不设阈值**，且**旧值由脚本自己从库里复算**（79.8 KB / 35.2% / 2.7%
  三个数都是它打出来的，本轮没有手抄数字）。
- 假绿 `tests/_falsify_v1162.py` **3 项 + 反向 1 项全 HIT**，md5 逐字还原：
  A 把字段加回去 → §1.1 红；B 删掉 `cognates` → §2.1 红（证明「该在的必须在」不是空话）；
  C 前端加一处引用 → §3.1 红；D 坏源码 + 删掉守卫那条断言 → **消息必须消失**（✅ 消失）。
- 真启动验证（**5099 端口，不是 `test_client`**）：`/api/stats` → `api_version: V11.62`、
  `/` → **200**；6 个词逐个拉 `/api/word/<w>`：`metadata.sources[*]` 里 **0 处**
  `etymology_detail`，per-source 恰好 **9 个键**，`etymology_text` 仍有值（2/4、1/4 非空），
  `relations_by_source` / `relations_flat` 体积与改前一致（`time` 271.1 / 178.8 KB）。
- 全量回归 **26 套全绿**（24 套 Python + 前端无头 **31 节** + 启动冒烟）。

#### 5. 版本号与规模

`API_VERSION` V11.61 → **V11.62**（自 V11.19 起**第二十九次**递增，后端动了），
`APP_VERSION` 同步 **V11.62**。
代码 **73,773 → 74,043（+270）**：

> `web_service/web_api.py` **+10 −2**（删字段 + 加证据注释）、
> `tests/check_word_payload.py` **+168**（新）、`tests/_falsify_v1162.py` **+94**（新）。
> ⚠️ 基线取 **73,773**（= `b1e7dbb` 在 `git worktree` 里实测），**不是** V11.61 段落里那个
> **73,329** —— 中间三个提交（`b71592e` / `b04f58e` / `b1e7dbb`）只动文档 + 新增
> `tests/measure_cross_lingual.py`（+270），拿旧基线会算出假的 **+714**（铁律 26）。

#### 6. 已知未修

- **载荷的真大头还在**：`relations_by_source` + `relations_flat` ≈ **1.7×** 重复下发。
  要删一份得先改前端兜底（`app.js` 两处 + `graph-module.js`），**属于改契约**，本版不动。
- **本版只是「不白传」，没让用户看见「借自 …」** —— 渲染模板分支是 T10 第 11 项
  （`docs/RELATION_ROADMAP.md` §17）的事，仍**未开工**。

### 🎯 V11.61 - `detect_question_type` 的 4 条 `.*` 死配置必须真的能命中（判据换成「最具体者胜」）

#### 1. 是什么

`question_types` 是 **12 类 / 80 条关键词**，`detect_question_type()` 的结果直接决定
`build_context()` 用哪段 `system_prompt`。卡片（V11.49 的「已知未修 ⑤」）写着：

> `detect_question_type` 用**子串匹配**，而 `question_types` 里有 4 条写成了正则
> （`讲一下.*故事` / `给我.*故事` / `给我.*句` / `什么意思.*上下文`）→ **永远匹配不上**。

#### 2. 先量：卡片的数字对，措辞不严（铁律 8）

| 量什么 | 结果 |
|---|---|
| 全表关键词 | **80** 条 / 12 类 |
| 含正则元字符 | **4** 条 —— **与卡片完全一致，不多不少** |
| 「永远匹配不上」 | ❌ **不成立**：字面打出 `.*` 三个字符照样命中 **4/4** |
| 真实提问里能命中 | **0 / 8** 条意图样本 |

所以准确说法是「**意图覆盖为 0**」，不是「实现为 0」。方向写错，结论就会说反 ——
「实现坏了」和「配置没写对」是两件事（这也是本版新增铁律的由来）。

**4 条里 2 条被同列表的粗关键词兜住了，2 条真漏**：

- `讲一下.*故事` / `给我.*故事` → `故事` 已同表存在，行为不变（兜住）；
- `给我.*句` → 表里只有 `例句`/`造句`/`例子`，**没有「句子」**
  → 「给我几个 take 的句子」落 **general**（漏）；
- `什么意思.*上下文` → 无等价兜底 → 「take 在这个上下文里什么意思」落
  **definition**（错类型）。

#### 3. 卡片完全没提的问题：跨类型遮蔽（比死配置严重）

旧判据是 `for q_type: for kw: if kw in q: return` —— **第一个命中胜出**。
于是「谁在 dict 里靠前」而不是「谁更具体」决定答案：

| 短关键词（先遍历到） | 被遮蔽的长关键词 | 实测后果 |
|---|---|---|
| `story`（第 1 类） | `history`（第 7 类） | `what is the history of this word` → **etymology_story** |
| `sentence`（第 4 类） | `in this sentence`（第 5 类） | `what does take mean in this sentence` → **example** |
| `不同`（第 3 类） | `不同含义`（第 5 类） | 「这几个不同含义怎么分辨」→ **difference** |

全表共 **12 对**跨类型包含关系，其中**真遮蔽 3 对**。

**24 条无争议样本：错判 7 条（29.2%）。**

后果不是「降级」而是「给错指令」：`build_context` 里有 **6 个 system_prompt 专用分支**
（覆盖 8 个类型）+ **4 组【重要提醒】**，每段都是一整页角色与格式要求。

#### 4. 改法三件

1. **匹配从子串改成正则**（`re.search`）。那 4 条本来就是正则，现在真的生效；
   其余 76 条不含元字符，`re.search` 与子串**完全等价**，行为不变。
2. **判据从「第一个命中」改成「匹配跨度最长者胜」**。跨度 = `m.end() - m.start()`，
   越长 = 覆盖越多原文 = 越具体；跨度相同才按表里的先后稳定择一。
3. **两条配置真的改**（不是删）：
   - `给我.*句` → `句子`（原正则要求句首是「给我」，「用 take 造几个句子」永远漏）；
   - `什么意思.*上下文` → `(?:什么意思.*上下文|上下文.*什么意思)`
     （原方向把「**上下文在前**」的说法全漏掉 —— 而那是更常见的说法）。

**可测性**：编译逻辑抽成模块级 `_compile_question_patterns(question_types)`，
非法正则退回 `re.escape` 并记进 `self.question_pattern_fallback`。
以前若直接把非法正则扔进 `re.search`，一次提问就是 **500**。

**设计验证（7 种判据在同样 24 条样本上的错判数）**：

| 判据 | 错判 |
|---|---|
| P0 改前（子串 + 第一个命中） | 7 / 24 |
| P1 最具体者胜（表不动） | 4 / 24 |
| P2 最具体者胜 + 4 条语义化 | 2 / 24 |
| P3 正则 + 跨度最长（表只改 1 条） | 2 / 24 |
| **P4 正则 + 跨度最长（表改 2 条）= 落地** | **1 / 24** |

内置 5 条真实文案的路由结果 **0 变化**（它们本来就靠 `故事`/`构词法`/`记忆`/`例句` 命中）。

#### 5. 验证

- 新守卫 `tests/check_question_type.py` **59 项 / 10 节**：源码形状 / 预编译一一对应 /
  非法正则兜底（**真的喂一条 `C++(unclosed` 进去**）/ 表形状 / 判据两个方向 /
  独立复算（不调被测函数）/ 已知缺口报数 / 默认值 / 性能；
- 假绿 `tests/_falsify_v1161.py` **8/8 + 反向 1/1** 全 HIT，md5 逐字还原；
- 全量回归 **24 套全绿**；
- 性能：80 条正则 × 每次提问 = **0.02–0.03 ms**（上界 5 ms）。

#### 6. 版本号与规模

`API_VERSION` / `APP_VERSION` = **V11.61**（后端第二十八次递增）。
代码 **72,265 → 73,329（+1,064）**。

#### 7. 已知未修

- **`这个词来自哪里` → general**：表里只有 `来源`/`由来`，**没有 `来自`**。
  补关键词属于扩覆盖（会改变一批问题的落点），本版只报数、不动（铁律 2 的边界：
  能标不删；但「加」要另一份证据）。
- **表是「关键词表」，不是「意图分类器」**：跨类型同长度冲突（`词根` vs `区别`
  在「这个词根和词缀有什么区别」里都是 2 字）没有信息可判，仍是平局 → 按表序。
  这类样本**故意不进**「无争议」集合（铁律 43：夹具不许自己就是那句废话）。
- **英文覆盖远低于中文**：80 条里只有 8 条含空格/英文，且 `story`/`sentence`
  这类短词是遮蔽的根源。真要补得先量一批真实英文提问，不是拍脑袋加。

#### 8. 本版踩的坑（三条都是「测量工具自己骗人」）

1. C-1 把**死配置**说成「正常运行」的胜者 —— 死配置根本不参与竞争，于是
   `什么意思.*上下文` 被夸大成「长关键词先赢」。已改成三分：真遮蔽 / 死配置造成 / 正常。
2. E 节用正则 `if q_type == '...'` 数专用分支，**漏了 `elif q_type in ('difference', 'synonym')`**
   → **6 个分支数成 4 个**。改用 AST 按「分支体直接做了什么」分类。
3. G-2 给内置第 5 条写死期望 `general`，实际一直是 `usage`（「使**用**频率」命中 `使用`）
   —— 假红。改成「改前 vs 改后逐条对照」，判据是「有没有被带翻」，不是我的猜想。
4. 假绿 D/E/H 把 `#` 注释插进**列表字面量中间**，把后面的 `],` 也注释掉 → **SyntaxError**：
   退出码 1 却没有 `FAIL`，守卫是**崩了**不是**红了**（铁律 52 第三次）。
5. 守卫 §3 第一版**手动模拟**兜底逻辑 = 空转判绿（铁律 6）→ 抽成模块级函数后真的喂非法正则。

---
### 🔌 V11.60 - `--xxx-db off` 必须真的关得掉（小库开关改成三态）

#### 1. 是什么

启动参数里有 7 个「小库开关」：`--ecdict-db` / `--polarity-db` / `--wordfreq-db` /
`--oewn-db` / `--cmudict-db` / `--colloc-db` / `--family-db`，
每个的 help 都写着「设为 off 可关闭 X」。

**文档承诺了，代码做不到** —— 这是本版要修的事。

#### 2. 先量：卡片写的对，但**只说了一半**

「已知未修」的卡片（V11.59 单子）写：「`--xxx-db off` 对主接口本身不生效
（`web_api.py:1837`，跳过了 setter，`db_path()` 会退回默认路径）」。

⚠️ 铁律 60：领卡第一件事是**跑一遍它提到的那个数**。`tests/measure_db_off_switch.py` 实测：

| 测的什么 | 修复前实测 | 修复后实测 |
|---|---|---|
| 传 off 之后**仍然开着**的小库 | **6 / 6** | **0 / 6** |
| 显式 `set_xxx_db(None)` 之后**真关掉**的小库 | **0 / 6** | —（已不需要这条绕路） |
| 接口层（4 个端点）**关不掉**的源 | **4 / 4** | **0 / 4** |
| 没传参数却**没回到默认**的小库（反向约束） | 0 / 6 | **0 / 6** |
| reason 说错的源（「关掉」说成「没建」） | 走不到这条分支 | **0 / 4** |

**根因比卡片写的严重**：不是「跳过 setter」，是

    db_path() = _DB or _default_db()

这一个 `or` 让 `None` **同时**表示「没设置」和「关掉」，两者不可区分 ——
所以就算**显式**调 `set_xxx_db(None)`（卡片没提到的那条路），真关掉的也是 **0 / 6**。

对照组：`word_family` 是 7 个里**唯一能关掉**的，因为它的 `is_ready()` 里
**没有** `_default_db()` 这一层，`None` 就是关。修法照它的形状来。

#### 3. 修的过程中真实踩到的两个坑（都不是原卡片里的）

1. **关掉之后接口全线 500**。`db_path()` 第一次能返回 `None` 之后，六个模块的
   查询入口把 `None` 喂给了 `os.path.exists()` → `TypeError`。
   也就是说「关掉」这条路径**从来没被走到过**（铁律 36：死代码不是没风险）。
   → 六个入口全部补 `if not p or not os.path.exists(p)`（连同 `cooccurrence` 共 7 处）。
2. **「被关掉」被报成「没建」**。原来 reason 只有一个 `db-missing`，
   关掉时也报它 → 界面显示「XX 库尚未构建」。**库明明在，是用户关的**，这是撒谎。
   → 新增 `db-off`，判据只有 `db_switch.reason()` 一处；前端 4 个模块 + 4 处模板分支
   各加一条 `db-off` 文案（「已用启动参数 `--xxx-db off` 关闭，不是没构建」）。

#### 4. 改法（三件事）

- **新增 `web_service/db_switch.py`（123 行）**：三态 `DbPath` ——
  未设置 / 关闭（`OFF = 'off'`）/ 指定；**关闭时 `path()` 返回 `None`**，
  不再是默认路径。`OFF` 用字符串而不是 `None`，就是为了能和「未设置」区分。
- **六个查询模块**把 `_DB = None` + `db_path() = _DB or _default_db()`
  换成 `_DB = DbPath(lambda: _default_db())`（`lambda` 是因为 `_default_db` 定义在下方）。
  顺带把 `web_api.py` 里那 6 份**手抄的默认路径删掉** —— 默认值只剩模块里那**一处**（铁律 1）。
- **`web_api.py` 六个开关改成三态直传**：
  `set_xxx_db(db_switch.resolve(getattr(args, 'xxx_db', None)))`，
  命令行那个 `off` 只在 `resolve()` 里认一次（全项目唯一一处 `== 'off'`）。

#### 5. 向上兼容

- 不传参数的行为**完全不变**（实测 6 / 6 回到默认库，见 §2 反向约束那一行）；
- 端点的降级形状**不变**（`available: false`），只是 reason 从一种变成两种；
- `word_family` 仍是旧二态（`None` = 关），本版**没动**它 ——
  它本来就生效；`web_api` 里只显式把 `OFF` 翻成 `None` 再传给它。

#### 6. 两个坑（留给下一版）

- **假绿的补丁串必须是唯一的**：`OFF = 'off'` 是 `CLI_OFF = 'off'` 的**子串**，
  裸串会命中 2 处、`replace(old, new, 1)` 打偏（铁律 39 的变体）。
  共用驱动器 `_falsify_v1126.py` 的预检已经在 V11.59 升级成「必须恰好出现一次」，本版靠它挡下。
- **源码断言要数代码行**：`_DB = None` / `_DB or _default_db()` 在**注释**里也有
  （讲解「以前这里是……」），守卫第一版照字面 grep，6 个模块**全红**，而代码一个字没问题。

#### 7. 验证

- 新守卫 **`tests/check_db_switch.py` 74 项**（10 节）：三态单元 / 哨兵不许是 None /
  `resolve` 归一 / reason 分家 / 六库正反两面 / **关掉后查询入口不许 500** /
  共现随搭配一起关 / `web_api` 不许有跳过式写法 / 已知未修报数 / 前端认得 `db-off`。
- **假绿检验 `tests/_falsify_v1160.py` 8 / 8 全 HIT + 反向约束 1 / 1**，md5 逐字还原：
  | | 改坏什么 | 必须响哪条 |
  |---|---|---|
  | A | `path()` 关闭时退回默认（**原 bug**） | `传 off 之后**仍然开着**的源` |
  | B | `resolve()` 把 off 当 None | 同上 |
  | C | `reason()` 一律报 db-missing | `关掉之后查询入口没走降级` |
  | D | `is_down()` 不认 db-off（available 反而 True） | 同上 |
  | E | `web_api` 一个开关改回跳过式 | `跳过 setter」式写法` |
  | F | 查询入口去掉 `not p or`（→ 500） | `关掉之后查询入口没走降级` |
  | G | 前端去掉 db-off 判据 | 不认得 db-off |
  | H | `OFF` 改回 None | `OFF 不许是 None` |
  | I | **反向**：坏源码 + 删掉守卫那条断言 → 消息必须消失 | ✅ 消失 |
- **全量回归 24 套全绿**：`check_ai_context` 725 / **`check_db_switch` 74（新）** /
  `check_ctx_contract` 通过 / 模板表达式 22 / 搭配 142 / ECDICT 232 / 极性 170 / 词频 153 /
  词网 194 / 美音 171 / 网络 22 / 共现 283 / 多义 45 / 标签 104 / 反义分层 / 反义回填 /
  WordNet 回填 17 / 字段映射 / 词族 / 同步 / 翻译 14 / 输出编码 6 / 前端无头 30 节 / 启动冒烟。
- **真启动验证**（不是 test_client）：
  `python web_api.py --db … --ecdict-db off --oewn-db off --cmudict-db off --colloc-db off`
  → 启动日志 `V11.49 补充库接入: 已启用 3/7（zipf, family, polarity） | 关闭 ecdict, colloc, oewn, cmudict`，
  四个端点全部 `available:false` + `reason:'db-off'`，`/api/stats` → `version: V11.60`，`/` → **200**。

#### 8. 版本号与规模

`API_VERSION` V11.59 → **V11.60**（自 V11.19 起**第二十七次**递增，后端动了），
`APP_VERSION` 同步 **V11.60**。
代码规模 V11.59 **71,294** → V11.60 **72,265**（**+971**）：

> ⚠️ V11.60 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+971** = 72,265 − 71,294）：
> `web_service/db_switch.py` **+123**（新文件，三态唯一实现）、
> `web_service/web_api.py` **+42 −36**（六个开关改三态直传 + `import db_switch` + 删掉 6 份手抄默认路径）、
> `web_service/polarity.py` **+18 −11**、`web_service/oewn.py` **+13 −8**、
> `web_service/zipf.py` **+16 −9**、`web_service/collocation.py` **+11 −6**、
> `web_service/ecdict.py` **+11 −6**、`web_service/us_pron.py` **+11 −6**、
> `web_service/cooccurrence.py` **+4 −2**（以上七个都是「关掉不许 500 + reason 分家」）、
> `frontend/vue_latest/index.html` **+24**（4 条 `db-off` 模板分支）、
> `js/collocation-module.js` **+7 −2** / `js/ecdict-module.js`、`js/uspron-module.js`、
> `js/wordnet-module.js` 各 **+2 −1**、`js/app.js` **+1 −1**（`APP_VERSION`）、
> `tests/check_db_switch.py` **+338**（新守卫）、`tests/measure_db_off_switch.py` **+265**（新文件）、
> `tests/_falsify_v1160.py` **+171**（新文件）。
> ⚠️ **合计 +971，而 tests 净增 774**（31,109 − 30,335）：338+265+171 = **774**，与净增一致。
> 本版的回归驱动 `tests/_run_all_v1160.py` **没入库**（跑完即删）。

#### 9. 已知未修

- **⑦** `detect_question_type` 里有 4 条 `.*` 正则死配置（代码走子串匹配，永远匹配不上）；
- **⑧** T10 第 9 项「程度级阶」—— 没有现成数据，可选；
- **⑨** T4 ② 移动端 6 项 —— 用户 2026-10-17 已决定搁置；
- **`word_family` 的三个 setter 仍是旧二态**（`None` = 关，没有 `DbPath`）：
  它**本身就生效**（`is_ready()` 无默认回退），但形状与另外六个不一致 ——
  等它要加新能力时一并换，别现在顺手改（改坏了没人报）；
- 只报不修：同词内重复成员 **689 → 747**（V11.57 副作用）、
  **1,191 条**无空白的行内缩写括号。

---

### 📏 V11.59 - 引用条目被截断了多少，必须说出来

#### 1. 是什么

AI 回答里的 `[n]` 引用，来自 `_build_citations()` 从 `word_infos` 里提炼的一份列表。
这份列表有两个**写死在函数里的局部字面量**：

```python
cap_per_type = 5     # 每个关系类型最多 5 条
cap_total = 20       # 总共最多 20 条
```

超出的部分**一个字都不说**。AI 拿到的是一份「看起来很完整」的列表，
于是它会把「**引用列表里没有**」讲成「**数据库里没有**」——
这就是「降级不许静默」在 AI 层的形态，也是本版唯一要修的东西。

#### 2. 先证伪这张卡自己：数是对的，背锅的接口错了

V11.58 的单子写：「引用数据上限 20 条（`take` 有 927 条关系）没在 prompt 里报数」，
另有一处旁注把它归到 `query_network`。`tests/measure_citation_truncation.py` 量完：

- **927 这个数是对的** —— `take` 在 `_build_citations` 里确实有 927 条可引用条目；
- **但它不是被 `query_network` 截掉的**，`query_network` 走的是另一条路径。

这是铁律 60 的第二次：**清单是上一版的结论，不是这一版的证据**。

#### 3. 实测：比卡片上写的严重得多

取**关系最多的 300 个词**（看最坏情况，不看平均值）：

| 指标 | 实测 |
|---|---|
| 这 300 个词能引用的条目（去重后、不截断） | **195,665** 条 |
| 实际进入 `citations` 的 | **5,858** 条 |
| 因「每类 5 条」被砍 | **118,886** 条 |
| 因「总数 20 条」被砍 | **70,921** 条 |
| **真截断率** | **97.0%**（189,807 / 195,665） |
| 被截断的**词** | **300 / 300（100%）** |
| 至少有一个关系类型**一条都没进**的词 | **281 / 300（93.7%）** |
| 去重（`seen`）吃掉的条目 | **0** |

⚠️ **三个分母不许混**：`relations` 表 4,940,254 行 → 展开成条目 **5,156,540**
（`sources` 数组长度只有 1 和 2 两种，2 个源的 216,286 行会展开成 2 条）
→ 这次查询能引用多少条。本节的 195,665 / 5,858 都站在**第三层**上。

⚠️ **「截断」与「去重」必须分两个数报**：`slot` 恒等于 `f"{src} / {rel_type}"`，
而 dedup key 里已经有 `(src, rel_type)`，所以去重能抓到的只有**完全重复的行**——
实测就是 **0**。把这个 0 混进 189,807 里会**虚报损失**（铁律 38 的形态）。

#### 4. 另外两个发现（都不在本版卡片上）

**① 每类 5 条是按 `relation_type` 的字母序取的。**

`query_word_info()` 是 `SELECT * FROM relations WHERE word = ?`，**没有 `ORDER BY`**。
`EXPLAIN QUERY PLAN` 显示它走 `idx_relations_word_type(word, relation_type)`
（`CREATE INDEX idx_relations_word_type ON relations(word, relation_type)`），
于是类型的出场顺序就是**字母序**。`take` 实测：

```
antonym → derivation → domain_topic → entailment → etymology_relation → hypernym
→ hyponym → inflection → morphophonology → related → synonym → verb_group
```

`antonym` **永远第一**、`derivation` **永远第二**（而它往往条数最多：`time` 有 1,182 条）、
`synonym` / `verb_group` **永远排在最后**。**这与信息量毫无关系。**

本版**不换顺序**（换顺序是另一个决定，会改变引用内容的构成），
只把这件事**写进【引用边界】**：
「每个类型取前 N 条」是按类型名的**字母序**取的，不是按信息量取的。

**② 总数上限会「饿死」用户问的第二个词。**

实测最常用的 60 个词里，**58 个（96.7%）单靠自己就能吃满 20 条**。
所以用户一次问两个词时，**第二个词一条都进不来**，而 AI 完全不知道 ——
它会以为「第二个词数据库里什么都没有」。

#### 5. 改法三件，都是「说出来」，不是「不截断」

**① 两个上限提升为模块级常量**（`web_service/ai_helper.py`）：

```python
CITATION_CAP_PER_TYPE = 5
CITATION_CAP_TOTAL = 20
```

以前它们是函数里的局部字面量 —— 要改用法就得改两处，是第二份实现（铁律 1）。
`_build_citations()` 现在读常量，守卫用 `inspect.getsource()` 钉住这一点。

**② 新增 `_build_citation_stats()`**：**同一套循环，按不截断重算一遍**。

为什么是「再走一遍」而不是「在截断时顺手 `+= 1`」：判据只能有一份。
如果在截断分支里顺手计数，两处逻辑会各自演化 ——
本版第一版就栽在这上面（见 §7 的 `types_total` 事故）。
返回：

```
available / kept / dropped_per_type / dropped_total / dropped / truncated
types_total / types_kept / types_starved / order='alphabetical'
```

两条恒等式由守卫钉住：

- `kept + dropped == available`
- `dropped == dropped_per_type + dropped_total`

**③ 新增 `_render_citation_boundary()`**：纯函数，返回 `list[str]`，
**没截断时返回 `[]`**（不许打空标题 —— V11.50 的原始事故）。
被截断时的真实输出（`take`）：

```
【引用边界】上面的可引用条目**被截断了**，「引用列表里没有」不等于「数据库里没有」：
- 该次查询在数据库里共有 **927** 条可引用关系，上面只列出 **20** 条（被截断 **907** 条）。
- 截断原因：每个关系类型最多 5 条（砍掉 289 条）；总数最多 20 条（砍掉 618 条）。
- 该词的 12 个关系类型里，有 **7** 个在引用列表里一条都没有 —— 它们仍然存在于数据库中，只是没进这份列表。
- 「每个类型取前 N 条」是按类型名的**字母序**取的，不是按信息量取的。
```

**插入位置**：在【可引用数据】之后、**在【请回答】之前** ——
AI 必须在自己动笔前就看到这条边界。

#### 6. 向上兼容

- `citations` 里**每一条**仍然带 `truncated: False`。前端目前**完全不消费** `citations`
  （`frontend/vue_latest/js/*.js` 与 `index.html` 都 grep 不到），但**旧调用方**读
  `c['truncated']` 会 KeyError；
- `_inject_citations(..., citation_stats=None)` 时**不渲染**这一段 ——
  旧调用方行为一字不变；
- `/api/ask` 响应新增 `citation_stats` 字段（`jsonify(result)` 自动带出）。

#### 7. 踩到的两个坑

**① `types_total` 虚高（真 bug，已修）。**
第一版把类型计入分母的条件写成了「`rel_list` 非空」，
于是 `take` 报出「12 个类型里 7 个没进」。`relations` 里可能挂着**空列表**，
把空列表算进分母会让 `types_starved` 虚高。改成只数 `type_available`
（去重后真的见到条目的类型）。修完 `take` 仍然报 5/12 —— 这次是**对的**，
12 个类型确实都条目。

**② 假绿驱动器自己打偏了（真事故，已修进共用实现）。**
A 项的改坏串是：

```python
"            'truncated': dropped > 0,\n"     # 12 空格
```

而 docstring 里有一行 **16 空格**的 `'truncated': dropped > 0,` ——
`str.replace(old, new, 1)` **只替换第一处**，于是它改的是 **docstring**，
真代码**一个字没动**，驱动器报 MISS 假绿。
反向约束里同类事故再犯一次：`GUARD_RELAX` 的缩进写成 4 空格（实为 10 空格），
「删掉判据」这一刀**一处都没删掉**。

**修法**：`_falsify_v1126.py` 的 `run_checks` / `reverse_checks` 预检从
「`old` 在不在」升级为「**`old` 必须恰好出现一次**」，多次直接拒绝运行、不改任何文件。
这是铁律 39 的变体：**缩进不同的同名行会互相包含**。

#### 8. 验证

```
check_ai_context                              725 项（+46）
  §15 引用条目截断必须报数 —— 15 节
  · 15.0  两个上限必须是常量，不写回局部字面量
  · 15.1  空输入 → 干净 0；render(None/{}/0) 一律 []
  · 15.2  未截断 → truncated False、render 为 []
  · 15.3  per-type：9 条同义 → 5 kept / 4 dropped_per_type
  · 15.4  total：6 类 × 5 → 20 kept / 10 dropped_total
  · 15.5  饿死：第一个词吃满 20 → 第二个词 types_starved ≥ 1
  · 15.6  反方向：未截断时**不许**出现任何边界文字
  · 15.7  恒等式：kept + dropped == available（三组夹具）
  · 15.8  真库哨兵：关系最多的 40 个词，逐个对账 citations.len == kept
```

- 假绿检验 `tests/_falsify_v1159.py` **8/8 + 反向 1/1 全 HIT**，md5 全部逐字还原：

  | # | 改坏 | 落点 |
  |---|---|---|
  | A | 统计里不数「每类 5 条」砍掉的（**本版原症状**） | `per-type 砍掉 4 条没数对` |
  | B | `truncated` 只判总数 → 只被 per-type 截断时边界整段消失 | `per-type 截断没在边界里说清「每类 5 条」` |
  | C | 边界里不写「每类 5 条」（报了数、不报原因） | 同上 |
  | D | 边界里不写「总数 20 条」 | `total 截断没在边界里说清「总数 20」` |
  | E | 两个上限写回局部字面量（第二份实现） | `「每类 N 条」的上限不是从常量读的` |
  | F | `citations` 不再带 `truncated`（旧调用方 KeyError） | `citations 的每条都必须带 truncated` |
  | G | 「总数满就停」判据丢了（`>=` → `>`） | `total 砍掉 10 条没数对` |
  | H | 饿死类型数报 0 | `第二个词的关系类型全被饿死` |
  | I | **反向**：坏源码 + 删掉守卫那条断言 → 消息必须消失 | ✅ 消失 |

- **全量回归 23 套全绿**：`check_ai_context` 725 / `check_ctx_contract` 通过（hub 175 / 18 模块）
  / 模板表达式 22 / 搭配 142 / ECDICT 232 / 极性 170 / 词频 153 / 词网 194 / 美音 171
  / 网络 22 / 共现 283 / 多义 45 / 标签 104 / 反义分层 / 反义回填 / WordNet 回填 17
  / 字段映射 / 词族 101 / 同步 16 / 翻译 14 / 输出编码 6 / 前端无头 30 节 / 启动冒烟。
- 启动冒烟 `/api/stats` → `version: V11.59`；`/` → **200**。

#### 9. 版本号与规模

`API_VERSION` V11.58 → **V11.59**（自 V11.19 起**第二十六次**递增，后端动了），
`APP_VERSION` 同步 **V11.59**。
代码规模 V11.58 **70,447** → V11.59 **71,294**（**+847**）：

> ⚠️ V11.59 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+847** = 71,294 − 70,447）：
> `web_service/ai_helper.py` **+178 −6**（两个上限常量 + `_build_citation_stats` +
> `_render_citation_boundary` + `_inject_citations` 多一个 `citation_stats` 参数 +
> `ask()` 接线 + docstring 记录三条实测）、
> `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
> `tests/check_ai_context.py` **+177 −3**（新增 §15 整节 **+46 项**，另修 §14 一处乱码注释）、
> `tests/_falsify_v1126.py` **+32 −2**（预检升级：改坏串必须唯一）、
> `tests/measure_citation_truncation.py` **+299**（新文件）、
> `tests/_falsify_v1159.py` **+172**（新文件）。
> ⚠️ **合计只有 +847，而 tests 净增 675**（30,335 − 29,660）——
> 逐文件加总是 178−6+1−1+1−1+177−3+32−2+299+172 = **847**，
> 与合计一致。本版的回归驱动 `tests/_run_all_v1159.py` **没入库**（跑完即删）。

#### 10. 已知未修

- **⑥** `--xxx-db off` 对**主接口本身**不生效（`web_api.py:1837`，跳过 setter，
  `db_path()` 会退回默认路径）；
- **⑦** `detect_question_type` 里有 4 条 `.*` 正则死配置（代码走子串匹配，永远匹配不上）；
- **⑧** T10 第 9 项「程度级阶」—— 没有现成数据，可选；
- **⑨** T4 ② 移动端 6 项 —— 用户 2026-10-17 已决定搁置；
- 只报不修：同词内重复成员 **689 → 747**（V11.57 副作用）、
  **1,191 条**无空白的行内缩写括号。

### 🧬 V11.58 - 【词源】段把结构化的词源链也喂给 AI（涉及语言 / PIE 重建形式 / 直接来源）

#### 1. 是什么

【词源】段以前只把 `etymology_text` 那段**自由文本**喂给 AI。
而 `words.etymology_detail`（JSON）里还有三个**结构化**字段，
数据库里有、AI 一个字都看不到。本版加了一段：

```
词源链（以下均为数据库中的准确数据，必须基于这些数据回答）：
  涉及语言：Proto-Indo-European、Proto-Germanic、Old English、Middle English、English
  PIE 重建形式：*pel- / *plē- / *pleh₁-
  直接来源：Old French pelote；Latin pila
```

#### 2. 先证伪前提：单子上有一半是错的

V11.57 的单子写「`etymology_relations` 453,583 行 / `pie_root` 39,920 行 AI 看不到」。
`tests/measure_etymology_fields.py` 量完发现**前一半早就进去了**：

| 字段 | 有值的词行 | 在 `relations` 表里有没有对应物 |
|---|---|---|
| `etymology_relations` | 453,583 | ✅ **有** —— `build_unified_index_v2.py:559` 导成 `relation_type='etymology_relation'`，**1,530,274 行** |
| `language_chain` | **66,914** | ❌ 没有 |
| `pie_root` / `pie_roots` | **39,920** | ❌ 没有 |
| `origin_language` | 63,887 | ❌ 没有 |
| `origin_forms` | 63,887 | ❌ 没有 |

**逐词对账**（H 节，抽 4,000 个词，比对「`etymology_detail.etymology_relations` 的集合」
与「`relations` 里该词 `etymology_relation` 类型的目标词集合」）：
**4,000 / 4,000 完全一致**。所以「453,583 行 AI 看不到」这句是**旧结论**，
不能再当已知未修挂着。

**真缺口**按词去重取并集 = **66,914 个词**（占 141 万词形的 **4.7%**）。
⚠️ `words` 一行 ≠ 一个词（`bank` 有 13 行），所以本节的数一律**按词**报，
按行报的数只作交叉核对。

**另一件事也得先量**：「这些词是不是连自由文本都没有？」—— E 节：

| 情形 | 行数 |
|---|---|
| 有 `etymology_relations` / `pie_root` 但 `etymology_text` 为空 | **37** |

只有 37 行。所以本版的真价值**不是补空白**，是**给已经有自由文本的词
补上可被引用的准确值**（自由文本是叙述，结构化字段是可以照抄的清单）。

#### 3. 三个字段名都是谎

这是本版最要紧的一段。三个字段的名字都在暗示一种**它们并不具备**的结构，
照原名写进 prompt 等于让 AI 说错话。

**① `language_chain` 不是年代顺序。** 构建脚本 `build_etymology_db_from_kaikki.py:157–174`
是「按 `etymology_links` 的出现顺序、首次出现去重」，**不是拓扑排序**。
实测：

| 判据 | 占比 |
|---|---|
| PIE 在链首 | **48.9%** |
| PIE 在链尾 | **3.5%** |
| 两头都不是 | **47.6%** |
| 链以 `English` 开头 | **15,255 条** |

→ 段里**不许画 `→`**（一画就是声称「A 演变成 B」），标签叫**「涉及语言」**，
用 `、` 连接。

**② `pie_roots` 大多不是词根。** 构建脚本接受的条件只是「link 的语言是 PIE
且形式以 `*` 开头」—— 词缀、后缀、词尾全满足。实测（去掉 `*` 后按形态判据分类）：

| 判据 | 占比 |
|---|---|
| 元素呈**词缀形态**（`-` 在首或尾：`*-tōr` / `*-os` / `*-éh₂`） | **78.0%** |
| 词的**首个元素**就是词缀形态 | **70.7%** |

→ 标签叫**「PIE 重建形式」**，不叫「PIE 词根」（守卫 §14.3 反向钉死：
`'PIE 词根' not in joined`）。

**③ `origin_*` 也只是「直接来源」。** 它同样取自 `etymology_links` 的顺序，
不保证是真正的词源起点 → 标签叫**「直接来源」**，不叫「源头 / 祖先」。

#### 4. 实现

`web_service/ai_helper.py`：

- 三个上限**写成常量**（不许散落在函数里当魔数）：

  ```python
  ETYM_CHAIN_MAX = 10         # language_chain 里的语言个数
  ETYM_PIE_MAX = 6            # PIE 重建形式个数
  ETYM_ORIGIN_MAX = 4         # 直接来源形式个数
  ```

- 新纯函数 `_render_etymology_chain(etym_detail_by_source) -> list[str]`：
  每个源最多 3 行、跨源用 `seen` 集合去重、超上限时报 `（另有%d个）`
  —— **不许静默截断**（铁律 2）。
- 接在 `build_context` 的自由文本【词源】块**之后**：

  ```python
  chain_lines = self._render_etymology_chain(etym_detail_by_source)
  if chain_lines:
      word_part.append("\n词源链（以下均为数据库中的准确数据，必须基于这些数据回答）：")
      word_part.extend(chain_lines)
  ```

- 【数据边界】加一条，**与标题判断共用同一个 `chain_lines`**：

  ```python
  ('词源链（涉及语言/PIE形式/直接来源）', bool(chain_lines)),
  ```

  这一条是 V11.50 那次「空标题」事故的直接教训：**标题说有、下面没内容**
  是最难被发现的一类缺陷，因为两边各自都「没报错」。

#### 5. 量过才敢写

`tests/measure_etymology_prompt.py`：120 词分层抽样（zipf 三档各 40，seed 20261019）。

| 档位 | 命中率（有词源链） |
|---|---|
| zipf ≥ 5（高频） | **58%** |
| 中档 | **28%** |
| 长尾 | **10%** |
| **合计** | **31.7%** |

每词词源链平均 **约 110 字符**（全拉丁字母实测）→ 不会把 prompt 撑爆，
且高频词命中最多，正好是用户最常问的那批。

#### 6. 验证

- **守卫** `tests/check_ai_context.py` **641 → 679 项**（新增 **§14**，共 14 节）：

  | 小节 | 内容 | 项数 |
  |---|---|---|
  | 14.0 | 六种「看着有、其实没有」的形状必须返回 `[]`（含 `None`、非 dict 值） | 6 |
  | 14.1 | 三种字段布局各自出对的行；`pie_roots` 缺失时退回 `pie_root` | — |
  | 14.2 | **不许有方向箭头**（`→` / `->` / `›` 一个都不许），且必须有「涉及语言」 | — |
  | 14.3 | 反向：必须有「PIE 重建形式」，**不许**有「PIE 词根」「源头」 | — |
  | 14.4 | 三条超上限都报数（`（另有5个）` / `（另有4个）` / `（另有5个）`） | 3 |
  | 14.5 | 多源去重 | — |
  | 14.6 | 源码形状：见下面 §7 | — |
  | 14.7 | 真库哨兵：`(rowid % 40) = 0` 扫 **11,855** 行 → **1,674** 个词有链（语言 1674 / PIE 983 / 直接来源 1596） | — |

- **假绿检验** `_falsify_v1158.py` **8 正向 + 1 反向全 HIT**：

  | 项 | 改坏 | 期望命中的消息 |
  |---|---|---|
  | A | `CALL_NOOP`：渲染调用换成 `chain_lines = []` | `找不到「先渲染、再用返回值判标题」那两行` |
  | B | `'、'.join` → `' → '.join`（画箭头） | `涉及语言那条行里出现了方向箭头` |
  | C | 标签 `涉及语言` → `演变脉络` | `标签不是「涉及语言」` |
  | D | `PIE 重建形式` → `PIE 词根` | `PIE 那行丢了「重建形式」这个说法` |
  | E | `tail = ''`（超上限不报数） | `语言超过上限没报数` |
  | F | 删掉 `pie_root` 的退回分支 | `只有 pie_root（没有 pie_roots）时不认了` |
  | G | `if chain_lines:` → `if etym_detail_by_source:`（空标题事故） | `标题判据判的不是 chain_lines` |
  | H | 【数据边界】`bool(chain_lines)` → `bool(etym_detail_by_source)` | `【数据边界】判的不是 chain_lines` |
  | I（反向） | 坏源码（B）+ **删掉守卫 §14.2 那条箭头断言** → 对应消息必须消失 | `涉及语言那条行里出现了方向箭头` |

  九次 md5 全部逐字还原（`692bdc6a2a6e5c42cc5d75d7966964a2`）。

#### 7. ⚠️ 本版又抓到一个「守卫自己空转」

A 项第一版是**直接替换渲染调用**，结果整个守卫**照样全绿（674/674）**。
原因：A 与 G 这两条断言写的是

```python
check('bool(chain_lines))' in src)
check('_render_etymology_chain(etym_detail_by_source)' in src)
```

字面串 grep。而 `_render_etymology_chain(etym_detail_by_source)` 这个串
**注释里就有一份**、`bool(chain_lines))` 在【数据边界】元组里也有一份 ——
把它们删掉，串还在别处，断言永远成立。这是**铁律 57 的又一例**。

改法不是换断言，是**换判据的对象**：用正则抠出那**两行真实代码**：

```python
m_title = _re.search(
    r'\n(\s+)chain_lines = self\._render_etymology_chain\('
    r'etym_detail_by_source\)\n\s+if ([A-Za-z_]+):\n', src)
```

断言 `m_title.group(2) == 'chain_lines'`（标题判的就是这个变量），
然后把**改坏的副本**喂回去重放，证明它确实不认。同时给【数据边界】也配了
一条正则，要求元组里写着 `bool(chain_lines))`。

另有一处**连带修**：`MSG_COUNT` 最初写成 `'超过上限没报数'`，
在守卫里 grep 到 **3 次**（铁律 39）→ 换成 `'语言超过上限没报数'`（唯一）。

#### 8. 两套版本号

本版**动了后端**（`ai_helper.py` 新增常量 + 纯函数 + 接入 `build_context`）→
`API_VERSION` V11.57 → **V11.58**（自 V11.19 起**第二十五次**递增），
`APP_VERSION` 同步 **V11.58**。

#### 9. 回归与规模

- **18 套回归全绿**：`check_ai_context` **679/679**、`check_ctx_contract`（hub **175** 点 / **18** 模块）、
  翻译契约 **14/14**、词族 **101/101**、同步 **16/16**、输出编码 **6/6**、
  搭配 **142**、ECDICT **232**、极性 **170**、词频 **153**、多义拆分 **45**、
  义项标签 **104**、词网 **194**、美式读音 **171**、网络 **22**、共现 **283**、
  模板表达式 **22**、无头前端通过。
- **启动冒烟**：`/api/stats` → `version: V11.58`；`/` → **200**。
- **代码规模**：V11.57 **69,324** → V11.58 **70,447**（**+1,123**）：

  | 项 | V11.57 | V11.58 | 差 |
  |---|---|---|---|
  | 合计 | 69,324 | **70,447** | **+1,123** |
  | 后端 `.py` | 52,863 | 52,811 | −52 |
  | 前端 `.js` | 9,785 | 9,785 | 0 |
  | `.css` | 5,276 | 5,276 | 0 |
  | `.html` | 2,575 | 2,575 | 0 |

  ⚠️ **后端反而少了 52 行**，因为 V11.57 那份临时探针（`tests/_probe_v1158.py`）
  与本版的回归驱动都没入库，而新增的测量脚本（`measure_etymology_fields.py` ≈ 300 行、
  `measure_etymology_prompt.py` ≈ 150 行）与假绿检验计入了 —— 两边一抵，
  净减。**这不是算错**，`tests/measure_code_size.py` 可复现。

#### 10. 已知未修（本版量到但没动）

1. **引用数据上限 20 条**（`take` 有 927 条关系）没在 prompt 里报数 —— `_build_citations` 静默截断。
2. `--xxx-db off` 对**主接口本身**不生效（跳过了 setter，`db_path()` 会退回默认路径，`web_api.py:1837`）。
3. `detect_question_type` 里有 4 条 `.*` 正则是死配置（代码走子串匹配，永远匹配不上）。
4. T10 第 9 项「程度级阶」—— 没有现成数据，可选。
5. T4 ② 移动端 6 项 —— 用户 2026-10-17 已决定搁置。
6. **只报不修的老账**：同词内重复成员 **689 → 747**（V11.57 副作用）；
   **1,191 条**无空白的行内缩写括号（`-aci(ty)` / `(cy)cl(o)-`）。

---

### ✂️ V11.57 - 【词素切分】真词根后面不许挂注解：*pel- (fold) → *pel-

#### 1. 是什么

【词素切分】段在告诉 AI：

```
  etymology_db 词素：ine-pro + *pel- (fold)
  etymology_db 词素：-en#etymology 4
  etymology_db 词素：-archy: rule
```

词根（`*pel-` / `-en` / `-archy`）**是真的**，脏的是**挂在后面那截注解**：
括号里的英文释义、Wiktionary 的页面锚点、冒号后的说明。AI 会照读，
把这些注解当成词素的一部分讲出来。本版把注解**剥掉**、保住词根。

#### 2. 为什么先「量」

V11.56 记的「554 条」是**它自己那一版的分母**。本版在 V11.56 HEAD 上重跑
`tests/measure_dirty_suffix_forms.py`，得 **618 条（0.21%）**，
分母 **299,772** = 299,808 − 36 —— 36 正是 V11.56 F3 剔掉的量，两边对得上。

**但 618 只是「含空白」那一桶，不是波及面。** 剥注解的函数挂在渲染循环里，
对**所有 form** 都跑一遍。全表扫一遍（`tests/measure_annotation_strip_scope.py`）：

| 口径 | 条数 |
|---|---|
| 活词素（`clean` → `usable` → `gloss` 三道旧过滤后） | **299,808** |
| 去重后不同取值 | **39,746** |
| 剥注解**真改动**的 | **514** |
| 其中原 form **含空白** | **401** |
| 其中原 form **不含空白** | **113**（`al-#etymology_2`、`an-#prefix_2`） |
| 剥完变空、被 `_usable_morph_form` 剔掉 | **1**（`(di-)`） |

只看那一桶会把波及面**少报 22%** —— 锚点那一刀根本不吃空白。

#### 3. 三刀与各自的停手条件

| 刀 | 形状 | 停手条件 |
|---|---|---|
| ① `#anchor` | `-en#etymology 4` → `-en` | 正则必须连尾部 ` \d+` 一起吃掉，否则剩一个光秃秃的 `4`（它还长得像「有字母数字」的真词素，会躲过占位符判据） |
| ② ` X: 释义` | `-archy: rule` → `-archy` | **只有 `:` 后紧跟空白**才算释义分隔符 |
| ③ `(...)` | `*pel- (fold)` → `*pel-` | **只剥「独立成 token」的那一对**：`(` 前是行首或空白、`)` 后是行尾或空白；嵌套按深度配对；**配不成对 → 整条原样返回** |

#### 4. 命门：括号在这一段是两套记法

`*(s)ker-` 里的 `(s)` 是 **s-mobile 记法**，是词根拼写**本身**的一部分，
不是注解。照「剥掉所有括号」写，会把 **54 条**真词根削成 `*ker-`：

```
circle / crown / crest / corona / circus / corium / …
（全都是 PIE *sker- 这一条根）
```

所以判据不是「有没有括号」，而是「**这对括号独不独立成 token**」。
全表实测：

| 项 | 数 |
|---|---|
| 内嵌括号（`(` 前不是空白），不同取值 | **470** |
| 内嵌括号行数 | **1,217** |
| 被本函数削掉的 | **0** |

⚠️ 量这一列时**第一版判据写错了**：把「含任意 `(`」都算成内嵌，于是本该剥的
` (fold)` 也被算进去，「零误伤」这一列永远量不到 0。判据要写成
「`(` 前不是空白，且**这一组括号能配平**」。

#### 5. 实现

`web_service/ai_helper.py`：

- 新增类常量 `MORPH_ANCHOR_RE = re.compile(r'#[A-Za-z_][A-Za-z0-9_]*(?:\s+\d+)?')`
- 新增纯函数 `_strip_morph_annotation(form)`（三刀 + 停手条件）
- 渲染循环：

```python
cleaned = AIHelper._clean_morph_form(m.get('form'))
stripped = AIHelper._strip_morph_annotation(cleaned)
if not AIHelper._usable_morph_form(stripped):
    continue
if AIHelper._is_gloss_morph_form(stripped):
    continue
norm = AIHelper._normalize_morph_variants(stripped)
```

**顺序本身就是设计**：

- 剥注解必须排在 `_is_gloss_morph_form` **之前** —— 剥完剩下的才是「词根本体」，
  拿它去判「整串是不是英文释义」才准；反过来先判释义，`-en#etymology 4`
  会被整条剔掉（丢真数据）。
- 剥完必须**再过一遍** `_usable_morph_form` —— `(fold)` 这种剥完是空串。
  但**不在剥的函数里顺手判一次**（铁律 1：判据只许一份）。

#### 6. 结果

定向样本：按目标行**反查**出的 40 个真受影响的词（不是随机抽 —— 随机抽样
对 3,075 条目标行命中过 0 条，铁律 54）；「改之前」是 `git worktree` 检出
`c204355` 加载上一版同名函数实跑的。

| 指标 | V11.56 | V11.57 |
|---|---|---|
| 段落字符 | 2,778 | **2,372（−406，−14.6%）** |
| 样本里渲染变了的词 | — | **40 / 40** |
| 词素行里的左括号 | 23 | **2**（剩下的是内嵌括号，本来就该留） |
| 整段消失的词 | — | **0** |

#### 7. 有意留下的两桶（量过、不该动）

| 桶 | 条数 | 例 | 为什么不动 |
|---|---|---|---|
| `plain` | **141** | `stem pod-`、`in compounds "great-/grand-` | **87 种噪声 token**（`stem` 48 / `of` 23 / `in` 18 / `+` 10 / `variety` 9 / `compounds` 9 / `oblique` 9 / `form` 7 / `suffix` 6 …）——只有词表治得了，而**词表不会自己长** |
| `pie` | **71** | `*in gagin`、`*ḱḗr ~ *ḱr̥d-`、`*æþelmōdes burh` | **确实是真 PIE**，空白是本体的一部分 |

#### 8. 版本号

**后端动了** → `API_VERSION` V11.56 → **V11.57**（自 V11.19 起**第二十四次**递增），
`APP_VERSION` 同步 **V11.57**。

#### 9. 验证

| 项 | 数 |
|---|---|
| `tests/check_ai_context.py` | **575 → 641 项**，13 节，全部通过 |
| 新增 §13 | 13.0 纯函数 42 项 / 13.1 反向 8 项 / 13.2 渲染 6 项 / 13.3 真库 KEPT 10 词 / 13.4 真库 UNTOUCHED 3 词 / 13.5 源码口径 6 项 / 13.6 数据哨兵 5 项 |
| `tests/_falsify_v1157.py` | **8/8 + 反向 1/1 全 HIT** |
| 其余 17 套回归 | 全绿（无头 31 节 / 翻译 14 / 词族 101 / 同步 16 / 控制台 6 + 12 个专项守卫） |
| 启动冒烟 | `/api/stats` → `version: V11.57`；`/` → 200 |

⚠️ **顺带修了 4 条字形断言**：V11.55/56 的 `check('…(cleaned)' in src)`
在本版改成 `(stripped)` 后**假红** —— 判据没变，是字面串变了（铁律 51）。
改成看函数体（`inspect.getsource`）。

#### 10. 假绿检验踩到的三个坑（都是真 MISS）

1. **A 项「改坏」是「改没了」**：第一版直接删掉三行，`stripped` 这个名字
   后文还在用 → `NameError`，守卫是**崩了**不是红了（退出码 1，一条断言都没跑）。
   改成 `stripped = cleaned`（名字在、行为坏）。
2. **期望消息钉的串在源码里 grep 不到**：`'本不该被剥的 form 被改了（%s）' % why`
   里的 `why` 是变量，钉它等于钉空气。而且 B 与 E 会一起命中同一条消息 ——
   都显示 HIT，其实只知道「有东西被削了」。把 §13.1 拆成三段**各写字面量**。
3. **反向约束的 marker 不唯一**：第一版用 `'s-mobile'`，它在守卫里出现 **5 次**
   （2 处注释 + 3 条断言）→ 消息永远「没消失」。改用只出现在那一条断言里的
   `括号是词根拼写的一部分`。

#### 11. 已知未修（本版量到但没动）

- **行内缩写括号 1,191 条**（`-aci(ty)`、`(cy)cl(o)-`、`-ari(um)`、`chlo(ro)-`）——
  那是另一类记法（无空白、括号前不是空白），本版一律不碰。
- **副作用：同词内重复成员 689 → 747** —— `-en#etymology 4` 与 `-en#etymology 2`
  都剥成 `-en`，同一个词里出现两条 `-en`。**只报不修**（去重是另一件事，要单独量）。

#### 12. 代码规模

V11.56 **68,093** → V11.57 **69,324**（**+1,231**）：

| 文件 | ± |
|---|---|
| `web_service/ai_helper.py` | **+94 −4**（`MORPH_ANCHOR_RE` + `_strip_morph_annotation` + 渲染循环改走 `stripped` + docstring） |
| `tests/check_ai_context.py` | **+257 −7**（§13 整节 + 三组夹具 + 4 条字形断言改写） |
| `tests/measure_dirty_suffix_forms.py` | **+559**（新文件；A/B/B2/B3/C/D/H 八节 + worktree 基线加载） |
| `tests/_falsify_v1157.py` | **+174**（新文件） |
| `tests/measure_annotation_strip_scope.py` | **+158**（新文件） |
| `web_api.py` / `app.js` | 各 **+1 −1**（版本号） |

---

### ✂️ V11.56 - 【词素切分】不许有逗号串 form：-āx, -ācis → -āx/-ācis

#### 1. 是什么

V11.55 把整串是英文释义的 form 剔了，还留了一类它**明确保命**的：
逗号/分号串起来的 form。V11.55 的判据第三条「有任何一个 token 以 `-` 首尾」
就是专门为它们留的口子：

```
-acity   etymology_db 词素：-acité + -ācitās + -āx + -āx, -ācis + -i- + -tās + -ācea + -ity
-est     etymology_db 词素：…-ist + gem-pro + *-istaz, *-ōstaz + -ste + -st + …
biology  etymology_db 词素：bio-, life
orh      etymology_db 词素：nan-hbl,yue,cmn
```

`-āx, -ācis` 是拉丁后缀的**主格与属格两个写法**，是**同一个词素**——
但这一段的语法是「` + ` 表示由这几个成分构成」，AI 读到 `-āx, -ācis`
只会理解成「两个后缀」，而且 `bio-, life` 里 `life` 根本是英文释义。

#### 2. 先量：`tests/measure_comma_forms.py`（A 节）

⚠️ **不抄上一版记的数**。V11.55 分桶时量到「逗号串 759 条」，那是**当时**的分母；
V11.55 的判据落地后已经吃掉其中 **503 条**。重跑之后：

| 项 | 数 |
|---|---|
| 当前 HEAD 上**活着**的真词素记录 | **299,808 条** |
| form 含 `,` | **256 条** |
| form 含 `;` | **6 条** |
| 能拆成 ≥2 个成员的 | **303 条（0.10%）** |
| 成员数分布 | 2×268 / 3×29 / 4×4 / 5×2 |
| 受影响的不同词 | **284 个** |

（不可复现的数字 = 负债：先有脚本再写数字，换一版就重跑。）

同时**反向审了 V11.55 一遍**（E 节）：被释义判据剔掉的 3,075 条里
**596 条带逗号**，抽 60 条逐条看——几乎全是真英文释义
（`mushroom, fungus, mushroom-shaped objects`、`defence; counter-intelligence`），
**V11.55 没有连坐真词素**。

#### 3. ⚠️ 最要紧的一步：「逗号串」不是一种东西，是**三桶**（F 节）

| 桶 | 条数 | 例 | 动作 |
|---|---|---|---|
| F1 成员**全是**词缀/PIE 写法 | **156（51.5%）** | `-āx, -ācis`（`-acity`）、`*-istaz, *-ōstaz`（`-est`）、`-ish, -ic, -esque`（`-esque`） | **归一全留** |
| F2 词缀/PIE + 一个光秃秃的词 | **111（36.6%）** | `bio-, life`（`biology`）、`between, inter-`（`understand`）、`-like, resembling`（`styloid`） | **剥掉那个光秃成员** |
| F3 一个词素写法都没有 | **36（11.9%）** | `gmw-cfr,lb`（`broad`）、`nan-hbl,yue,cmn`（`orh`）、`pasture, meadow - their typical habitat`（`nomia`） | **整条剔** |

F3 里**一大半是语言码**，其余是多语种**异体拼写**与纯释义——都不是词素。

#### 4. ⚠️ 方向是「归一」不是「拆成多条」

三条候选方向是**比误伤比出来的**，不是拍的：

| 方向 | 写法 | 在 F1 那 156 条「不该被伤」的上量 |
|---|---|---|
| A | 拆成 `-āx + -ācis`（用段里现成的 ` + `） | **安全的只有 0 条** —— 它**谎报组合关系** |
| B（采用） | `-āx/-ācis` + 总纲第 9 条补一句 | 0 条被伤 |
| C | 只留第一个成员 | 丢 **203 个成员** |

段里 ` + ` 是「由这几个成分构成」的**专用记号**，不能拿来表示「同一个词素的
几个异体写法」——所以总纲第 9 条补的那句才是这版的另一半：

```
段内一格若出现 `/`（如 `-āx/-ācis`、`-ize/-ise`），那是**同一个词素的几个异体写法**，
不是两个成分相加 —— 只有 ` + ` 才表示「由这几个成分构成」。
```

#### 5. ⚠️ 形态判据抽成两层，且**不许合并成一层**

`_is_affix_shape(tok)`（`-` 开头或结尾）给 V11.55 的 `_is_gloss_morph_form` 用；
`_is_morpheme_shape(tok)`（含 `*` **或**词缀写法）给本版的 `_normalize_morph_variants` 用。

**第一版把 `*` 并进 `_is_affix_shape` 合成一层，结果 V11.55 的「不含 `*`」子句
等于有了双重保护 —— 假绿 B 项当场失去鉴别力**（这是本版**真 MISS**，不是假警报）。
共用一层 ≠ 合并成一层：判据被谁用、用了几条，本身就是设计。

`_normalize_morph_variants` 的三条规则：
① 没有 `,` / `;` → 原样返回；② 成员里挑 `_is_morpheme_shape` 的留下；
③ **一个都不剩则返回 `None`** → 渲染器 `continue`（F3 整条剔，并纳入 `silent`
让详情行一起退场，沿用 V11.52 起「不出词素行 ⇔ 不出详情行」）。

#### 6. 效果（定向样本：按目标行反查出的 40 个真受影响的词）

「改之前」是检出 `8d6d77b` 加载上一版同名函数实跑的（`git worktree`）：

| 指标 | V11.55 | V11.56 |
|---|---|---|
| 段落字符 | 4,175 | **3,962（−213，−5.1%）** |
| 样本里渲染变了的词 | — | **40 / 40** |
| 整段消失的词 | — | **1 个** |
| 词素行里的逗号 | 59 | **0** |

```
-acity    … + -āx + -āx, -ācis + -i- + …
     →    … + -āx + -āx/-ācis + -i- + …
-est      … gem-pro + *-istaz, *-ōstaz + -ste …
     →    … gem-pro + *-istaz/*-ōstaz + -ste …
-gnath    -gnatha,-gnathi + -gnathe
     →    -gnatha/-gnathi + -gnathe
orh       nan-hbl,yue,cmn
     →    （空）
```

全表口径：284 个词受影响（**102 个只是被剥掉释义成员**、**35 个整段空**），
成员 **649 → 446**（丢掉的 203 个 = F2 的释义成员 + F3 的语言码，都是该丢的）。

⚠️ 本版**踩到一次自己的测量脚本**：`--only h` 与 `_falsify_v1155.py` **并发跑**，
量出「41 个受影响词」（真值 284）——假绿驱动会**改写被测源码**，并发跑量到的是中间态。
**测量脚本必须等假绿跑完再跑。**

#### 7. 验证

- 守卫 `check_ai_context` **516 → 575 项**（新增 §12：三桶各钉一条 + 「不许丢成员」
  反向 + 纯函数恒等 + 渲染层 + 真库 10 词 / 3 词 + 源码口径 + 每 20 行抽样哨兵）。
  ⚠️ 顺手修了 §11.5 的**空转**：它钉的字面串 `tok.startswith('-')` 本次重构后
  搬进了 `_is_affix_shape`，删掉循环那条断言照样绿 → 改成 `inspect.getsource()` 看函数体。
- 假绿 `_falsify_v1156.py` **8/8 全 HIT**（A 判据恒等 / B 归一成 ` + ` / C 只留第一个 /
  D 不挑成员 / E 不标 silent / F 渲染前不调 / G 删总纲第 9 条那句 /
  **H 把共用判据抄一份写死在拆成员处**）+ 反向 **I** 命中，md5 全部逐字还原。
- `_falsify_v1155.py` 因本次重构失效的**字面片段已修好并重跑**，仍 **8/8 + 反向**。
- 16 个守卫套件 + 无头 31 节 + 翻译 14 / 词族 101 / vocab_sync 16 / console 6 +
  启动冒烟全绿。代码 **66,985 → 68,093（+1,108）**。

#### 8. ⚠️ 本版**故意留着没动**的一类（量到了，但「一项一项来」）

- **词根 + 脏后缀 554 条**：`*pel- (fold)` / `-en#etymology 4` / `-ese en` 里
  词根是真的，脏的是括号释义、`#etymology N` 锚点、语言码 ——
  可以**剥**而不是剔（跟 V11.54 剥尖括号同一套路）。
  本版已经能看到它：`-ino` 那行归一后是 `-ine/-o: forming diminutives`，
  剩下的 `: forming diminutives` 就是这一类。

#### 9. 两套版本号

本版**动了后端**（`ai_helper.py` 新增 `_is_affix_shape` / `_is_morpheme_shape` /
`_normalize_morph_variants` 三个纯函数 + 渲染器第四道过滤 + 总纲第 9 条补一句）
→ `API_VERSION` V11.55 → **V11.56**（自 V11.19 起**第二十三次**递增），
`APP_VERSION` 同步 **V11.56**。

---

### ✂️ V11.55 - 【词素切分】不许有英文释义 form：agent-noun suffix、110-year old

#### 1. 是什么

V11.51/52/53/54 四版把屈折、平凡切分、占位符、模板标记都清了，还漏了一类：
form **带 `type`、含字母、不含尖括号**（所以前四版的形态规则**全都**盖不住它），
但值是**英文说明文字**，不是词素：

```
dilapidate  etymology_db 词素：-ate + dis- + verb-forming suffix
carpenter   etymology_db 词素：la-lat + cel-gau + cel-pro + *karbantos
                                + *karros + a two-wheeled carriage, coach, or chariot, a cart
holstein    etymology_db 词素：nds-de + livestock breeds originated in schleswig-holstein
-bie        etymology_db 词素：descriptor-form nominal suffix
semisupercentenarian  etymology_db 词素：110-year old
caligulan   etymology_db 词素：12 ce
```

`X 由 verb-forming suffix 构成` 跟没说一样 —— AI 拿到后要么照抄，要么瞎猜。

#### 2. 先量：`tests/measure_phrase_forms.py`（A 节，逐条扫 302,883 条）

⚠️ 口径是「**前四版过滤后还活着的**真词素」—— 前面剔掉的那些不算，否则分母会重。

| 项 | 数 |
|---|---|
| 活着的真词素记录 | 302,883 条 |
| form 里**带空白** | **3,951 条（1.30%）** |
| 来源分布 | **全在 etymology_db**；morpholex **0 条** |
| 受影响的不同词 | **3,377 个** |
| 分桶 | 含逗号 759 / 只含空格 3,192 |

高频 token：`suffix` 1,314 / `verb-forming` 686 / `adjective-forming` 455 /
`of` 141 / `from` 92 / `the` 68 —— 看着确实是英文句子。

#### 3. ⚠️ 最要紧的一步：「带空白」不是一种垃圾，是**三种**（B 节）

只看到「带空白 3,951 条」就下刀，是本版最容易犯的错。分桶之后才看得清：

| 桶 | 条数 | 例 | 该不该剔 |
|---|---|---|---|
| 纯英文释义 | **2,638** | `agent-noun suffix`、`third-person singular`、`110-year old` | **该剔** |
| 逗号串 | **759** | `-āx, -ācis`、`*-istaz, *-ōstaz`、`-ish, -ic, -esque` | **不该**——是多个真词素 |
| 带词缀形态 | **554** | `*pel- (fold)`、`-en#etymology 4`、`stem pod-` | **不该**——词根是真的 |

**「含空白就剔」这条一刀切会连坐掉 876 条真词素**（C-2 实测）——
这正是 V11.52 教过的：两条候选在目标分布上一样准，差别只在它们波及的好数据上。

#### 4. 判据 `_is_gloss_morph_form`：形态规则，**不认识** "suffix" 这些词

三条**同时**成立才算英文释义：

1. 含空白（一个词素不会有空格）；
2. 不含 `*`（PIE 重建形式的标志，`*pel- (fold)` 保命靠它）；
3. **没有任何一个** token 以 `-` 开头或结尾（词缀形态，`-āx, -ācis` 保命靠它）。

不写成词典/关键词清单：清单不会自己长，而且「认识 suffix 这个词」是**语义**判断，
库里换个说法（`110-year old`、`a curling-iron`、`12 ce`）就漏了。

**零误伤是核对出来的，不是推出来的**：被判成释义的 3,075 条，抽**最长的 12 条 +
最短的 12 条 + 中段随机 30 条**（seed 20261019）逐条人眼看过，
最长的那批是整句释义（`carpenter → a two-wheeled carriage, coach, or chariot, a cart`）、
最短的是年份（`caligulan → 12 ce`）、中段是 `verb-forming suffix` / `a curling-iron` /
`albert-lászló barabási` —— **没有一条是真词素**。

#### 5. 效果（⚠️ 120 词抽样这一版是**空转**，改看定向样本）

```
D-1 120 个词里有 0 个渲染变了（0.0%）—— 抽样碰不到目标数据
```

那批抽样（常用/中等/生僻各 40）**一个都没碰到**这 3,075 条，D-1..D-5 全是 `0 → 0`。
**「0 变化」看着像这一版什么都没做** —— 所以另捞**定向样本**
（从全表捞出 40 个真受影响的词，「改之前」是检出 `e26838b` 加载上一版同名函数实跑的）：

| 指标 | V11.54 | V11.55 |
|---|---|---|
| 段落字符 | 2,642 | **1,226（−1,416，−53.6%）** |
| 整段消失的词 | — | **15 个** |

```
-ast           la:-asta + -asta + -αστής + -άζω + -τής + agent-noun suffix
         →     la:-asta + -asta + -αστής + -άζω + -τής
-dilol         -dil- + -olol + β-adrenoceptor antagonist
         →     -dil- + -olol
-eth           third-person singular + enm:-eth + -eth + -eþ + gem-pro + *-þi
         →     enm:-eth + -eth + -eþ + gem-pro + *-þi + ine-pro + *-ti + -th
-bie           descriptor-form nominal suffix
         →     （空）
```

#### 6. 验证

- 守卫 `check_ai_context` **440 → 516 项**（新增 §11：判据纯函数 22 正 + 22 反 +
  渲染 3 例 + 真库 8+6 例 + 源码口径 5 条 + 抽样哨兵）。
- 假绿 `_falsify_v1155.py` **8/8 全 HIT**（8 正向 + 1 反向），md5 逐字还原：
  A 判据恒 False / B 删掉「不含 `*`」/ C 删掉「token 像词缀」/
  D 删掉「含空白」前置 / **E 判据退化成「含空白就剔」（就是被 C-2 否掉的那条）** /
  F 渲染前不调判据 / G 剔完不标 silent / H 删总纲第 9 条那句。
- 16 个守卫套件 + 无头 31 节 + 启动冒烟全绿。代码 **66,157 → 66,985（+828）**。

#### 7. ⚠️ 本版**故意留着没动**的两类（量到了，但「一项一项来」）

- **逗号串 759 条**：`-āx, -ācis`、`-andly, -andlike` 是多个真词素塞在一个串里，
  正解是**拆开**显示，不是剔掉。
- **带词缀形态 554 条**：`*pel- (fold)` / `-en#etymology 4` / `-ese en` 里
  词根是真的，脏的是括号释义、`#etymology N` 锚点、语言码 ——
  可以**剥**而不是剔（跟 V11.54 剥尖括号同一套路）。

#### 8. 两套版本号

本版**动了后端**（`ai_helper.py` 新增 `_is_gloss_morph_form` 纯函数与渲染器调用）
→ `API_VERSION` V11.54 → **V11.55**（自 V11.19 起**第二十二次**递增），
`APP_VERSION` 同步 **V11.55**。

---

### ✂️ V11.54 - 【词素切分】不许有内部标记：-er<id:occupation> → -er

#### 1. 是什么

V11.51/52/53 三版把屈折形式、平凡切分、占位符都剔了，还漏了一类：
form **带 `type`、含字母**（所以前两版的形态规则都盖不住它），
但值是**给程序看的模板标记**，不是给 AI 看的词素：

```
grammer   etymology_db 词素：-er<id:occupation>
'ar       etymology_db 词素：la:-āris<t:of, pertaining to> + -al + -ary + -eer + -ier<id:occupation> + …
beatles   etymology_db 词素：<alt:beatals><ety:af<beat all><-s<id:plural>>> + beetles<ety:af<beetle<id:insect>><-s<id:plural>>>
```

`<…>` 里装的是 Wiktionary 的义项 id / 词源模板 / 异体 / 释义 / 语言码，
还有 HTML 残留（`<i class=…>` / `<hiero>`）—— **没有一个是词素怎么写**。
AI 拿到 `-er<id:occupation>` 只能照抄这串怪符号或者瞎猜。

#### 2. 先量：全表 20 种形状（`tests/measure_internal_markers.py` A 节）

| 项 | 数 |
|---|---|
| 真词素记录（带 `type`） | 319,072 条 |
| form 含 `<…>` | **13,729 条（4.30%）** |
| 来源分布 | **全在 etymology_db**；morpholex **0 条** |

标记种类（`Counter` 全取值，铁律 21 —— 别猜「内部标记就是 `<id:…>`」）：

| 形状 | 条数 | 例 |
|---|---|---|
| `<id:…>` | 12,164 | `-er<id:occupation>` / `la:-a<id:nominal>` / `grc:-α<id:o-grade>` |
| `<t:…>` | 990 | `la:-āris<t:of, pertaining to>` |
| `<pos:…>` | 682 | `-ῐ́ᾱ<pos:suffix forming abstract nouns>` |
| `<alt:…>` | 312 | `-n't<alt:-n’t>` |
| `<ety:…>` | 232 | `enm:-an<ety:der<fro:-ain>>`（**嵌套**） |
| `<*>` | 208 | `fr:-gène<bor>` / `<hiero>ab-b-dw:o49</hiero>` |
| `<aftype:…>` / `<gloss:…>` / `<type:…>` / … | 各 2–106 | `-pod<aftype:suffix>` |

嵌套的是难点：`enm:-arie<ety:der<la:-ārius<id:adjective>>>` 一层套一层。

#### 3. 判据：形态规则，不是 key 清单

```python
MORPH_MARKUP = re.compile(r'<[^<>]*>')

def _clean_morph_form(form):
    s = '' if form is None else str(form)
    while '<' in s:
        stripped = AIHelper.MORPH_MARKUP.sub('', s)
        if stripped == s:
            break   # 配不成对 → 源数据残缺，原样返回
        s = stripped
    return s
```

三个「不许」，每条都有一个真样本在守：

- **不许写 key 清单**。清单不会自己长 —— 真按「哪些 key 要剥」写，
  下次库里冒出第 21 种形状就漏了（跟 V11.53 占位符那次同一个道理）。
- **不许只剥一次**。`enm:-arie<ety:der<la:-ārius<id:adjective>>>` 必须从
  **内往外**循环剥；只跑一次会削成 `enm:-arie<id:adjective>>>`。
- **不许硬截断**。`gaijin` 的 form 是 `foreigner, outsider” < “non-relative` ——
  那个 `<` 是**真的小于号**（表示「源自」），配不成对 → 循环停在「削不动」，
  **原样返回**。擅自截断会造出一个**看着像词素的假词**。

#### 4. 两个候选判据比误伤才敢定（C 节）

| 候选 | 剔掉 | 整源静默的「词 × source」 |
|---|---|---|
| A（采用）见到 `<…>` 就**剥标记**，留书写形式 | **12 条**（剥完就空的） | **0** |
| B（对照）见到 `<` 就**整条丢** | 13,729 条 | **11,237** |

候选 B 把 `la:-āris<t:of, pertaining to>` 里的 `la:-āris` 一起扔了。
**按误伤代价选，不按命中数选**（V11.52 教过的同一条）。

#### 5. 不许连坐到详情行

morpholex 的详情行是 `切分={<pre<(sume)}` —— 这里的 `<` 是 morpholex
**自己的括号记法**（标记前缀边界），跟 Wiktionary 的模板标记是**两套记法**。
连坐会把切分结构毁掉。守卫 §10.4 用 `presumed` / `irregular` /
`prohibition` / `recall` 四个词钉住这条。

> ⚠️ 第一版测量脚本的 D-6 判据就写宽了：把详情行里合法的 `<` 当成
> 「没剥干净」，误报 5 个词。**观测口径必须跟被测对象对齐**（铁律 9）。

#### 6. 结果（120 词，seed 20261018，与 V11.50–V11.53 同一批）

| 指标 | V11.53 | V11.54 |
|---|---|---|
| 内容行 | 94 | **94（0）** |
| 段落字符 | 4,350 | **4,232（−118，−2.7%）** |
| 【词素切分】有内容的词 | 60 | **60** |
| 渲染变了样的词 | — | **3**（`beatles` / `refusal` / `polar`） |
| 词素行还带尖括号的 | 3 | **0** |
| 详情行保留 morpholex 记法的 | 5 | **5**（不许连坐） |

**这一版是「改写」不是「删除」**：全表只剔掉 12 条（剥完就空的），
保住 13,717 条真词素的书写形式，一个 source 都没被静默。

#### 7. 主动丢掉的信息要报数

尖括号里有 **1,732 条是释义性内容**（`<t:…>` 990 / `<pos:…>` 682 /
`<gloss:…>` 57 / `<lit:…>` 3）。这是权衡，不是噪声：这一段讲的是
「词由什么构成」，一个 `+` 连接的列表里只有 11% 的元素夹着英文释义
反而读不通。丢什么、丢多少，在总纲第 9 条里讲一次（隐藏必须报数）。

#### 8. 版本号

本版**动了后端**（`ai_helper.py`）→ `API_VERSION` V11.53 → **V11.54**
（**第二十一次**递增），`APP_VERSION` 也是 **V11.54**。
代码 65,337 → **66,157** 行（+820）。

#### 9. 守卫与假绿

- 守卫 `tests/check_ai_context.py` **387 → 440 项**（新增 §10：纯函数 14 例 +
  反向 9 例 + 渲染 3 例 + 真库 8 例 + 详情行不连坐 5 例 + 源码口径 7 条 + 抽样哨兵）。
- 假绿 `_falsify_v1154.py` **8/8 全 HIT**（8 正向 + 1 反向），md5 逐字还原。
- ⚠️ **假绿 B 的第一版是「改没了」不是「改坏」**：把 `while` 换成 `if` 之后，
  循环体里的 `break` 跑到循环外 → `SyntaxError`，守卫是**崩了**不是红了。
  真正的「只剥一次」要把整个函数体换成单次 `sub`（铁律 27）。
- ⚠️ 顺手修了两条**钉死字面写法**的旧断言（§7.2 / §9.4）：V11.54 把列表推导
  改成显式循环后，`m.get('type') in MORPHEME_TYPES` 这个字面串不再出现，
  守卫红了但判据**根本没变** —— 改成看**渲染器函数体内**有没有用这个常量
  （形状无关，且更严格）。**守卫在报字形还是报语义，值得每次都问一句。**

#### 10. 已知未修（本版量到但没动）

**2,264 条 form 是英文短语而不是词素**：`-bie → descriptor-form nominal suffix`、
`-dilol → β-adrenoceptor antagonist`、`-andly, -andlike`（逗号串）。
它们含字母，形态规则盖不住；判「是不是词素」得看它像不像一个词形。
**如实报数，留给下轮决定。**

---

### ✂️ V11.53 - 【词素切分】不许有占位符 form：decision → … + -、rickshaw → -

#### 1. 是什么

V11.50 删空标题、V11.51 剔 kaikki 屈折、V11.52 剔平凡切分之后，【词素切分】段里
还留着第四类废话 —— **占位符 form**。它带 `type`（所以算「真词素」）、形态上也
不是词的屈折，所以前两版都没碰到它：

```
decision        etymology_db 词素：ine-pro + *kh₂eyd- + -      ← 末尾那个 `-`
rickshaw        etymology_db 词素：-                          ← 整段只有它
'em             etymology_db 词素：-
take            etymology_db 词素：ine-pro + *teh₂g- + gmw-pro + *takan + … + - + *tek-
```

告诉 AI「decision 由 `-` 构成」，跟告诉它「three 由 three 构成」是同一类废话，
只是它连 Indians 都懒得重抄一遍。

#### 2. 先量形态（`tests/measure_placeholder_forms.py`，全表逐条扫）

真词素（带 `type` 的）记录一共 **319,072 条**，其中 form 里**一个字母/数字都没有**的
**16,177 条（5.07%）**，**全部来自 etymology_db**（morpholex **0 条**）。

取值频谱（「先 Counter 全取值再决定」，铁律 21 —— 别猜「占位符就是 `-`」）：

| 取值 | 条数 |
|---|---|
| `-` | 15,922 |
| `*` | 248 |
| `-'` | 2 |
| `-&` | 2 |
| `->` / `*(` / `*⏎*(*` | 各 1 |

只有 **7 种**，全是纯符号，**没有一条有语义**。

**白名单对照**（A-4）：`form in ('-','?','')` 这种写法会漏掉其中 5 种
—— 而且清单不会自己长。所以判据要写成形态规则。

#### 3. 判据：只看形态，不许写白名单、也不许写正则字符区间

```python
@staticmethod
def _usable_morph_form(form):
    if not form:
        return False
    return any(ch.isalnum() for ch in str(form))
```

⚠️ **第一版把这里写成了正则字符区间 `[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF]`，
送来 455 条假数据**：`-ский`（西里尔）/ `ἀ-`（古希腊）/ `*板橋`（汉字）/
`ভোট-জলকীয়া`（孟加拉）/ `*𐌲𐌿𐍄𐌰`（哥特）—— 它们都是**真词素**，
只是不在那几个 Unicode 段里。**判「有没有字母数字」必须走 Unicode 属性
`str.isalnum()`**，跨所有文字系统。

这条教训跟 V11.42「归一化不是通则」是同一个：**形态规则要按源的真实面貌写，
不能按自己想到的那几个字符类写。**

#### 4. 顺手统一的一条规矩：不出词素行 ⇔ 不出详情行

V11.52 定过「平凡 source 整源不出（词素行 + 详情行一起剔）」，
本次把**「剔完一条都不剩」**也纳入同一个集合（顺手把变量从 `trivial` 改名为 `silent`，
因为它的含义已经变成「这个 source 一句话都说不上来」）。

**改之前先量了波及面**：详情键（词素数 / PRS特征 / 切分）**只出现在 morpholex 的
68,617 行**，三者**同时出现**（没有「只有 segmentation 没有 nmorph」这种），
且这 68,617 行**全都至少有 1 条真词素** → 推广这条规则影响面为 **0**。

#### 5. 效果（120 词，seed 20261018，与 V11.50–V11.52 同一批）

「改之前」用 `git worktree` 检出 V11.52 的 `dad3cbb`、加载上一版同名函数实跑，
不在工作副本上做减法（铁律 26）。

| 指标 | V11.52 | V11.53 |
|---|---|---|
| 内容行 | 96 | **94（−2，−2.1%）** |
| 段落字符 | 4,440 | **4,350（−90，−2.0%）** |
| 【词素切分】有内容的词 | 62（51.7%） | **60（50.0%）** |
| 抽到的词里含占位符 form 的 | 0 | **15（12.5%）** |
| 整段消失、如实报缺失 | 0 | **2（california、ecranche）** |

抽样里绝对数字不大，是因为 120 词偏常用词；**全表才是它的真实尺寸**：
受影响的 16,170 行里，**9,471 行（58.6%）剔完一条都不剩** → 这些词的 etymology_db
整源静默。剩下的 41.4% 是 `decision` 那种「少一个成分、主体还在」。

#### 6. 报数落点

照 V11.51 / V11.52 的先例**不逐词写**（会让 prompt 净变长），总纲第 9 条
从「三类」扩成「四类」，多讲一句：

> · 占位符 —— 一个字母/数字都没有的形式
>   （`decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`、`rickshaw → -`）；

#### 7. 守卫与假绿

- `tests/check_ai_context.py` **328 → 387 项**（新增 §9：判据纯函数 18 例 /
  渲染 5 例 / 真库夹具 / 源码口径 / 抽样哨兵每 60 行 → 真词素 5,257 条剔 267 条）。
  §9.0 的反向组**故意放非拉丁样本**，专门盯着「不许写 Latin-only 字符区间」这条。
- `tests/_falsify_v1153.py` **8/8 全 HIT + 1 条反向 HIT**，md5 逐字还原：
  A 判据恒 True / B 判据恒 False / **C 判据换成 ASCII 正则（就是第一版真犯的错）** /
  D 丢掉 `if not form` / E 只剔词素行留详情行 / F 渲染前不调判据 / G 删总纲第 9 条 /
  H 第 9 条删「占位符」那句；I = C + 删掉守卫 §9.0 那条非拉丁断言 → 消息必须消失。
- ⚠️ **又一个自家的测量脚本先错了**：`measure_placeholder_forms.py` 的 `_render_with`
  用 `co_argcount` 数参数、阈值却写成 `n >= 4`（实际是 3 个参数），一开始直接崩。
  同一类问题这已经是第三次：**验证脚本的口径要与被测代码一致**（铁律 9）。
- ⚠️ **本版量到但没动**：21 条**字符串化的空值**（`null` 15 / `nan` 3 / `none` 2 /
  `na` 1）。它们**含字母**，形态规则盖不住；而给它们开名字黑名单的风险更高
  （`na` 在别的语言里可能是真词缀）。**如实报数，留给下轮决定**。

#### 8. 版本号

本版**动了后端**（`ai_helper.py`）→ `API_VERSION` V11.52 → **V11.53**（**第二十次**递增），
`APP_VERSION` 也是 **V11.53**。代码 64,503 → **65,337** 行（+834）。

---

### 🔪 V11.52 - 【词素切分】不许有平凡切分：three → three、gives → give 剔出去

#### 1. 是什么

V11.51 剔完 kaikki 那 58 万行屈折形式后，剩下 20.4 万条真词素里还留着第一张卡片：

> ① 真词素里的**平凡切分**：morpholex 45.7% 是单词素，另有 48.3% 是单词 + 屈折尾
> （`gives → give`），其中 20.7% 切出来就是词本身（`alf → alf`）。

也就是说这一段在告诉 AI「**three 由 three 构成**」—— 零信息，而且是
V11.51 那个坑的翻版：标题写着「词素切分」，喂进去的是词本身。

#### 2. 先量（`tests/measure_trivial_morph.py`，新脚本，407 行）

| 项 | 数 |
|---|---|
| morpholex 单词素条目 | **31,116** 行 |
| ├ form == word（`three → three`） | 14,207（45.7%） |
| ├ word = form + 规则屈折尾（`gives → give`） | 15,018（48.3%） |
| ├ form 比 word 长（漏网，安全方向） | 27（0.1%） |
| └ 其他（`amenities → amenity`，漏网） | 1,864（6.0%） |
| **拟议判据命中** | **29,049（93.4%）** |

**81 种尾巴里没有一个是派生词尾**（`+s` 7,317 / `+ing` 2,133 / `+ed` 2,002 /
`+d` 1,252 / `+'s` 727 / `+es` 522，其余 74 种是双写末辅音 + ing/ed：
`zipping→zip`、`wetted→wet`、`wrappings→wrap`）—— 这是判据的安全证词。
最长的尾巴是 `+pings`(11)、`+tings`(7)、`+ities`(1, `enormities→enorm`)。

#### 3. 判据怎么定的：先证「不误伤」，再落地

两个候选判据在 120 词抽样上**完全等价**（都剔 54 行、都 0 误伤），
差别只在**词缀词条**上：

| | 非 morpholex 源（PIE 词根链）上剔除的行 |
|---|---|
| 拟议（词干 + 规则屈折尾） | 436 = 409 条同义反复 + 27 条真屈折 |
| 对照（form 是 word 的前缀） | 2,862，其中 `-acal → -ac` 这类是**真词素关系** |

`-acal` = `-ac` + 派生后缀 `-al`，**不是** `-ac` 的屈折形式 —— 剔掉就是丢数据。
所以取拟议判据，并且**清单里只放屈折词尾，一个派生词尾都不放**。

#### 4. 改法

- 新增 `INFLECTION_TAILS` / `DOUBLING_TAILS` 两个常量 + 两个纯函数
  `_is_inflection_of` / `_is_trivial_morph`；
- `_render_morpheme_block` 多一个 `word` 参数（判平凡需要查询词），
  平凡 source **整源不出** —— 词素行与详情行（词素数 / PRS特征 / 切分）一起剔。
  只剔一半会留下 `切分={(three)}` 这种换个写法的同义反复；
- 报数照 V11.51 的先例，**不逐词写**（实测逐词写 prompt 反而变长），
  在总纲第 9 条里一次性讲清：该段只列真正的构词成分、三类东西不在段内、
  **该段为空 = 库里这个词没有可讲的结构**。

#### 5. 结果（120 词，seed 20261018，与 V11.50 / V11.51 同一批）

| 指标 | V11.51 | V11.52 |
|---|---|---|
| 内容行 | 204 | **96（−108，−52.9%）** |
| 段落字符 | 7,910 | **4,440（−3,470，−43.9%）** |
| 【词素切分】有内容的词 | 80（66.7%） | **62（51.7%）** |
| 整段消失、如实报缺失的词 | 0 | **18** |

`three` 那一类从 3 行（PIE 链 + 平凡词素行 + 平凡详情行）变成 1 行：只留 PIE 词根链。

#### 6. 守卫与假绿检验

- `tests/check_ai_context.py` **240 → 328 项**（新增 §8）：
  判据纯函数自检（10 条正向 + 7 条反向 + 边角）、渲染层「平凡整源不出 /
  真切分两行都在 / 与查询词无关的词素不许剔」、真库 12 个空夹具 + 10 个留存夹具、
  源码口径 + 总纲第 9 条、数据形态哨兵。
- 假绿检验 `_falsify_v1152.py` **9/9 HIT + 1 反向约束**，md5 逐字还原。
- **⚠️ 假绿检验第一版跑出 1 个 MISS，是真 MISS**：把判据改成
  `len(forms) == 1 and True` 之后守卫**全绿** —— 因为没有任何一条断言盯着
  「单词素但 form 与查询词无关」这种情况。补上那条断言后 9/9。

#### 7. 已知未修（本版没动）

① **占位符 form** 15,922 条（`decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`）；
② **内部标记 form** 12,162 条（`-er<id:occupation>`、`grc:-α<id:o-grade>`）；
③ **真词素里的漏网**：`amenities → amenity`（y→ies）、`therm → thermo`（form 比 word 长），
共 1,891 行，多留一行 ≠ 喂错数据，属于安全方向；
④ 引用上限 20 条没报数；⑤ `--xxx-db off` 对主接口本身不生效；
⑥ `detect_question_type` 4 条正则是死配置；
⑦【词源】段只用 `etymology_text` 一列，`etymology_db` 里 453,583 行
`etymology_relations` / 39,920 行 `pie_root` AI 完全看不到。

---

### 🔪 V11.51 - 【词素切分】只认真词素：kaikki 的 58 万行屈折形式剔出去

#### 1. 是什么

V11.50 修完空标题之后留了一张卡片：

> ② kaikki 的 `morphemes` 其实是**屈折形式**（`happy → Happys`、`take → takes`），占比 **25.0%**。

也就是说 prompt 里写着「词素切分（数据库形态学数据）」，底下喂给 AI 的
是变位表。V11.50 把顺序摆正了（先渲染后判标题），V11.51 接着把**内容本身**
洗干净。

#### 2. 先量（`tests/measure_kaikki_morph.py`，新脚本，573 行）

**A. 各 source 的条目形态（全表逐条扫描，1,307,715 条）**

| source | 条目数 | 带 `type` | 无 `type` |
|---|---|---|---|
| kaikki | **988,643** | **0（0.00%）** | 988,643（100.00%） |
| etymology_db | 198,391 | 198,391（100.00%） | **0** |
| morpholex | 120,681 | 120,681（100.00%） | **0** |

kaikki 的 tags 是 `plural` 412,246 / `alternative` 148,117 / `past` 127,987 /
`present` 124,096 / `participle` 122,901 / `superlative` 83,724 / `comparative` 83,666 ——
**没有一个是词素**。

→ 判别式就出来了：**带 `type`（root / prefix / suffix）= 真词素；
只有 `form` + `tags` = 屈折或异体形式**。三个源上都是 0% 或 100%，
所以按条目筛与按来源名拉黑等价，但**按条目筛更抗改**（哪天 kaikki 补了
`type`，这条判别式仍然对）。

**B/C. 真机渲染（120 词，seed 20261018，与 V11.50 同一批）**

| 指标 | 改之前 | 改之后 |
|---|---|---|
| 【词素切分】有内容的词 | 93（77.5%） | **80（66.7%）** |
| 内容总行数 | 285 | **204** |
| 其中来自 kaikki（假词素） | **81（28.4%）** | **0** |
| 只有 kaikki 的词（改后整段消失） | 13 | **0** |
| 段落字符 | 10,443 | **7,910（−24.3%）** |
| 单词段总长（120 份，已扣总纲） | 353,033 | 350,431（−0.74%） |
| 总纲本身（一次性，与词数无关） | 1,379 | 1,531（**+152**） |

> ⚠️ 「改之前」这几行不是在工作副本上做减法做出来的 ——
> 是 `git worktree add` 检出 `d197e9c` 之后，用**上一版同名函数**跑出来的
> （铁律 26）。工作副本里的被测函数已经被本版改过了，减出来的数是假的。

**D/D-5. 那 63.5% 没有被 ecdict 覆盖的形式，是宝还是噪声**

- ecdict 的 `inflections` 表（81,177 行）已经在【补充数据】里给过同一份屈折
  （还带中文标签「复数 / 第三人称单数 / 过去分词」），kaikki 的 156 个形式里
  **36.5%** 是重复的 → 这个概念**不该有第二份**（铁律 1）。
- 剩下 63.5%（103 个）逐个按 tag 分类：**50.9% 是平凡形式**
  （就是词 + s / es / ed / ing，或就是词本身），无论 ecdict 有没有，AI 都不需要
  数据库也知道。
- 真正「非平凡且 ecdict 没有」的那部分，实测全是
  `three → thre / þree / threy / thrie`（obsolete 异体拼写）与
  `nearly → nearlier / nearliest`、`three → free`（Wiktionary 的误解析）。
  **没有一个是有价值的事实。**

→ 所以结论是**剔掉**，不是另开一段【屈折形式】（那就是第二份同概念），
也不是留着（留着就是继续骗）。

#### 3. 改法

- 判别式提为常量 `MORPHEME_TYPES = ('root', 'prefix', 'suffix')`，
  **唯一实现点**在 `_render_morpheme_block` 里：拦在渲染之前，
  不许调用方先过滤一遍（那样又会变成两份判据）。
- **剔掉的条数不逐词报数**：实测逐词写「另排除 N 条」会让 prompt
  **净变长**（+3,645 字符 > 省下的 2,602）。改在**严格性总纲第 9 条**里
  一次性讲清口径 + 告诉 AI 去【补充数据】找 ECDICT 的变形 —— 报数仍然在，
  只是不按词重复。
- 13 个「只有 kaikki」的词改后整段消失，由 V11.50 的空标题守卫接管：
  【数据边界】第一次如实写上「词素切分」缺失。

#### 4. 守卫与假绿检验

- `check_ai_context.py` **179 → 240 项**（新增 §7：纯函数喂真假混合的条目 /
  真库 8 个混合夹具不许出现 kaikki 行 / 源码口径 / 总纲第 9 条 /
  数据形态哨兵——库里出现清单外的 type 必须报）。
- `_falsify_v1151.py` **8/8 HIT + 反向约束 HIT**（md5 逐字还原）：
  判别式删掉 type 检查 / 判别式倒过来 / 跳过整个 morphemes 循环 /
  清单塞进 `stem` / 清单缩成只有 `root` / form 空串照渲染 /
  删掉总纲第 9 条 / 第 9 条删掉 ECDICT 指引。

> 第一版跑出 **3 个 MISS**，三个都是**守卫自己的毛病**，不是代码缺陷：
> ① 守卫循环 `MORPHEME_TYPES`（被测代码的清单）→ 清单缩水时循环也跟着变短，
>    被摘掉的那个 type 就没人再验了 → 改成循环守卫自己的 `EXPECTED_MORPHEME_TYPES`
>    + 用等值断言钉住清单本身；
> ② `check('ECDICT' in rule)` 是**空转** —— 总纲第 1 条里就有 ECDICT 四个字母，
>    第 9 条被删干净它照样绿 → 改成先抠出第 9 条文本再判断；
> ③ 「跳过 morphemes 循环」的预期消息选错了 —— 那些词还有
>    `morpholex：词素数=1, PRS特征=…` 那种详情行顶着 → 补一条
>    「连一条「X 词素：……」都没有」的断言。

#### 5. 已知未修（本版没动）

- 真词素里的**平凡切分**：morpholex 45.3% 是单词素，其中 **20.7%** 切出来
  就是词本身（`alf → alf`、`space → space`）。
- **占位符 form** 15,922 条（`-` / 空 / `?`）：`decision → ine-pro + *kh₂eyd- + -`
  末尾那个 `-` 就是它。
- **内部标记 form** 12,162 条：form 里嵌着 `<id:...>`（`-er<id:occupation>`、
  `grc:-α<id:o-grade>`、`-ly<id:adverbial>`），这些是给程序看的，不是给人看的。
- 【词源】段只用了 `etymology_text` 一列，`etymology_db` 里 453,583 行
  `etymology_relations` / 39,920 行 `pie_root` 的词源链 AI 完全看不到。
- 引用上限 20 条没报数；`--xxx-db off` 对主接口本身不生效；
  `detect_question_type` 里有 4 条正则是死配置。

#### 6. 版本

后端动了 → `API_VERSION` V11.50 → **V11.51**（**第十八次**递增）。
代码 62,732 → **63,620**（+888）。

---

### 🩺 V11.50 - AI 提示词里的「词素切分」不再挂空标题、不再假报已提供

#### 1. 是什么

V11.49 体检顺手量到了主库那一段的形状（`measure_ai_context.py` §D）：

- D-1 「词素切分（数据库形态学数据）：」标题下**没有任何内容**：**22.5%**；
- D-2 标题存在、但【数据边界】把「词素切分」当成**已提供**：**45.8%**。

把两列摊开量一遍，D-2 那个 45.8% 其实是**低估** —— 真正是 **100%**（底下细说）。
用户点名做这一项，于是有了 V11.50。

#### 2. 先量（`tests/measure_morpheme_block.py`，新脚本）

**A. 两列长什么样（全表 2,380,743 行）**

| 列 | 非空 | 说明 |
|---|---|---|
| `words.morphemes` | **32.71%**（778,839 行） | entry 100% 是 dict、1,307,715 条**全带 `form` 键** |
| `words.etymology_detail` | **100.00%**（2,380,743 行） | 一行不落，哪怕是 `{"etymology_templates": [], …}` |

渲染器只认 `nmorph` / `prs_signature` / `segmentation` 三个键，而这三个键
**只来自 morpholex（68,617 行）**。所以：

> `etymology_detail` 恒非空 → 容器判据恒真 → **标题 100% 会打**，
> 而其中 22.5% 底下是一行内容都没有。

**B. 真机 `build_context`（120 词，seed 20261018，跨 S1/S2/S3 三层）**

| 指标 | 改之前 |
|---|---|
| 打了「词素切分」标题 | **120 / 120（100%）** |
| 标题下真的有内容行 | 93（77.5%） |
| 标题下一行内容都没有 | **27（22.5%）** |
| 被【数据边界】当成已提供 | **120 / 120（100%）** |

#### 3. 先回答「补内容还是删标题」—— 结论是删

被渲染器忽略的键一共有 15 个。逐个盘了一遍，**没有一个是词素切分**：

| 来源 | 被忽略的键 | 里面装的其实是 | 值非空的行数 |
|---|---|---|---|
| wordnet | `morphemes` | **空列表**（全表 155,287 行，值全是 `[]`） | **0** |
| unimorph | `unimorph_schemas` / `lemmas` / `inflection_count` | 屈折 schema（`N;PL`、`V;PST`），是**屈折**不是词素 | 189,776 |
| etymology_db | `etymology_relations` / `pie_root` / `language_chain` … | **词源链**，属于【词源】段不是【词素切分】段 | 453,583 / 39,920 / 66,914 |
| kaikki | `etymology_templates` / `head_templates` | 原始 Wiktionary 模板（未展开） | 490,948 / 1,484,960 |

⚠️ 「只看前 4 行就下结论」这一步本身就不可靠（长尾在后面），
所以每个键又**全表数了一遍非空行数** —— 这才敢说「没有可补的内容」。

→ 所以这题的正解是**删空标题**，不是补渲染。补渲染会把屈折变位表
（unimorph 的 `N;PL`）当成词素喂给 AI，那是把 ② 那个坑再挖一遍。

#### 4. 改法

先把**顺序反过来**：旧代码是「判容器空不空 → 打标题 → 进循环渲染」，
改完是「先渲染成行 → 有内容才打标题」。

- 抽出纯函数 `AIHelper._render_morpheme_block(mbs, eds) -> list[str]`，
  **只返回内容行**（不含标题）；
- `build_context` 里 `if morph_lines:` 才 `append` 标题；
- 【数据边界】的判据换成**同一个** `bool(morph_lines)` —— 不许另判一次
  （两套判据必然分叉，铁律 1）；
- 标题文本提出来当常量 `MORPH_BLOCK_HEADER`（两处共用，不手抄第二份）；
- 旧判据 `bool(morphemes_by_source or etymology_detail_by_source)`
  **从源码里删干净** —— 留着就会有人再捡回去。

渲染逻辑本身**一字未改**（`nmorph=0` 这类边角行为与旧代码完全一致），
改的只有判据与标题的先后顺序，这样「新代码渲染出的内容」与旧代码逐行相同。

#### 5. 改完的数字（同一批 120 词、同一个 seed）

| 指标 | 之前 | 之后 |
|---|---|---|
| 空标题 | **27（22.5%）** | **0（0.0%）** |
| 谎报「已提供」 | **120（100%）** | **0（0.0%）** |
| 反向（有内容却写成缺失） | 0 | **0** |
| 没标题 + 边界如实写缺失 | 0 | **27（22.5%）** |
| prompt 总长 | 518,753 字符 | 518,513 字符（−432，0.08%） |

省下的字符是小事。关键是那 27 个词**不再骗 AI 说「有词素数据」** ——
旧行为下 AI 会着这段空标题去编词根词缀，而【数据边界】还替它背书。

#### 6. 守卫与假绿检验

- `tests/check_ai_context.py` 新增 **§6**：146 → **179 项**。
  夹具两类都用真库实测过的词，且**正向夹具只挑 morpholex 有数据的词**
  （kaikki 那批「词素」其实是屈折变位表，V11.51 剔掉后只有 morpholex 站得住 ——
  夹具不许选「下一版就会消失」的样本）。
- `tests/_falsify_v1150.py`：**7/7 HIT** + 反向约束 **HIT**，md5 逐字还原。
  七项里最要紧的是 A（撤掉 `if morph_lines` → 空标题立刻回来）与
  B（边界改回容器真值 → 缺失不再上报）。

#### 7. 顺手量到、但这一版没动的（已知未修）

- **`etymology_db` 的 `etymology_relations` 有 453,583 行非空、`pie_root` 39,920 行非空**，
  而【词源】那一节只用了 `etymology_text` 一列 —— 这可能又是一大批 AI 看不到的事实。
  **新卡片，不在这一项里顺手改。**
- ② kaikki 的 `morphemes` 是屈折变位表（25.0%）。**先把 ① 做完再做 ② 是对的**：
  ② 剔掉那些屈折形式后，会有一批词第一次变成「没有内容」，
  那时 ① 的「不许空标题」才真正承重。顺序反过来就会先出一堆空标题。

#### 8. 一句话

**判据的方向本身就是设计**：判「容器空不空」得到的答案是「这一列有没有内容」，
而列是恒非空的；判「渲染出几行」得到的才是「AI 到底能看到几条」。

---

### 🩺 V11.49 - AI 深度分析终于拿到另外 6 个小库：不再只连主库

#### 1. 是什么

用户问了一句：**「AI 分析一个词汇的深度，有没有改进空间？」**
这一版先量再改 —— 量出来的头号问题不在「分析得深不深」，而在
**「AI 根本没拿到数据」**：7 个库里 AI 只连了 1 个，而且**不会报错**。

- `ai_helper.py` **一个小库模块都不 import**（只 import 了 json/re/sqlite3/time/requests/os）；
- `AIHelper(db_path=args.db, ...)` 只收主库；
- `AIHelper` 实例上**没有任何小库路径字段**（探针输出「（无）」）。

不是崩溃，是**静默缺失**：prompt 照常生成、回答照常返回，
用户看到的「数据库中没有相关信息」和「AI 偷懒」长得一模一样。

#### 2. 先量（`tests/measure_ai_context.py`，120 词，seed 20261018）

跨层抽样（S1 常用 / S2 中等 / S3 生僻），小库里有 **3,671 条事实** AI 一条都看不到：

| 补充库 | 给 AI 的是什么 | 命中率 |
|---|---|---|
| `ecdict.db` | 中文释义 / 考纲标签 / 变形 | **74.2%** |
| `wordfreq.db` | 语料词频 zipf 档位 | **70.0%** |
| `cmudict.db` | 美式读音 / 音节 | **68.3%** |
| `word_family.db` | 同族词 | **61.7%** |
| `collocations.db` | 真实语料搭配（Brown + OANC） | **54.2%** |
| `oewn.db` | 词网义项 / 语义域 | **49.2%** |
| `polarity.db` | 情感倾向 | **20.0%** |

三个最刺眼的：
- 主库 `definitions` **含中文 0.00%**（前 4000 行实测），而 ecdict 有 74.2% 的中文释义
  —— AI 用中文回答，却一直在**自己翻译英文释义**；
- 快捷提问里就有「用这个单词造几个例句」，而 `collocations.db`
  （V11.42 重建后 336 万行真实语料搭配）AI 一条都拿不到；
- 「这个词常不常用」—— `wordfreq.db` 命中 70%，AI 一律只能答「数据库中没有相关信息」。

参考数字：改之前 prompt 均值 **4,142 字符**（常用词 5,223 / 生僻词 2,794）。

#### 3. 改法

- `AIHelper.__init__` 新增 `extra_db`：`main()` 把 `--xxx-db` 的**解析结果**传进来。
  ⚠️ **三种语义必须分开**：① 命令行没传 → 不落表 → 沿用查询模块自己的 `_DB`；
  ② 传 `off` → 落表、值 `None` → AI 侧关闭；③ 传路径 → 用那一个。
  **第一版把 ① 也写成了 `None`，7 个源全被判成关闭**，启动日志打印「已启用 0/7」——
  这个数字救了这次，否则又是「看起来在跑其实没接上」。
- `_query_extra_sources(word)`：调 7 个查询模块的公开 getter
  （**与 `/api/...` 走同一条代码路径，不另写 SQL**）；失败不静默，
  每个源要么给数据、要么给 `{'__error__': 原因}`。
- `_render_extra_sources(extra)`：**纯函数**（`@staticmethod`），
  这样才能无 Ollama、无网络直接断言。
- prompt 新增【补充数据】段，顺序按「对中文使用者最有用」：
  中文释义 / 考纲标签 / 变形 → zipf 词频档位 → 真实语料搭配（左/右 × 实词/虚词）
  → 同族词 → 词网义项（含反义、语义域、例句）→ 美式读音 → 情感倾向。
- **三条硬规矩**：① 有上限就必须报数（「共 N 条，显示前 M 条」）；
  ② 没内容就不打标题；③ 缺哪些源写进【补充数据边界】。
- 情感倾向沿用 `polarity.py` 的**五态口径**（ok / low-share / objective /
  not-found / db-missing）：`bank`（1/18）必须写明「有原始分 0.375 但未达 25% 门槛，
  库判定为不可用」；`people`（收录但全为 0）必须写明「不是中性，是未标注」。
  正值带 `+` 号并写明「偏褒义」—— `0.695` 看不出方向。

#### 4. 结果（跨层抽样 40 词，可复现）

- prompt **3,954 → 4,584 字符（+16%）**；
- **30/40** 的词第一次拿到了补充数据；
- 各源命中率：ecdict 72.5% / zipf 70.0% / cmudict 70.0% / colloc 57.5% /
  family 55.0% / polarity 45.0% / oewn 42.5%。
- `--colloc-db off --polarity-db off` 时启动日志打印
  「已启用 5/7 … | 关闭 colloc, polarity」—— 主接口与 AI 是**同一个开关**。

#### 5. 守卫

- 新增 `tests/check_ai_context.py` **146 项**：§1 接线（关掉就必须消失）/
  §2 报数（含「显示条数 ≤ 共 N 条」自洽）/ §3 不许空标题与缺失边界 /
  §4 纯函数自检（**上限放大到 999 后报数必须消失** —— 钉住报数不是写死的）/
  §5 守卫字段名与被测代码同源。
- `tests/_falsify_v1149.py` **7/7 全 HIT**（6 正向 + 1 反向）：
  摘掉 extra_db（又退回只连主库）/ 无视 off / 报数恒空 / 上限失效 /
  无条件打标题 / 摘掉缺失边界 / 删掉情感 objective 分支。

#### 6. 两套版本号

本版**动了后端** → `API_VERSION` V11.47 → **V11.49**（第十六次递增。
V11.48 只改前端，所以 API 号**跳过 V11.48**，不是漏号），`APP_VERSION` = **V11.49**。

#### 7. 已知未修（不在本版范围）

1. **主库「词素切分」22.5% 是空标题、45.8% 被【数据边界】当成已提供** ——
   根因是判据 `bool(morphemes_by_source or etymology_detail_by_source)`，
   而 `etymology_detail` 列几乎永远是非空 JSON（哪怕是 `{"morphemes": []}`）；
   **「有没有词素数据」被偷换成「这一列有没有内容」**。
2. **kaikki 的 `morphemes` 列其实是屈折形式**：25.0% 的词，
   「kaikki 词素：」第一项是屈折形式（`happy → Happys`、`take → takes`）。
3. **引用数据上限 20 条**（`take` 有 927 条关系）没在 prompt 里报数。
4. **`--xxx-db off` 对主接口本身不生效**：`main()` 是跳过 setter，
   查询模块里 `_DB` 仍是 `None`，而 `db_path()` 会退回默认路径。
5. `detect_question_type` 用**子串匹配**，而 `question_types` 里有 4 条写成了正则
   （`讲一下.*故事` / `给我.*故事` / `给我.*句` / `什么意思.*上下文`）→ **永远匹配不上**。

#### 8. 本版踩的坑

- **「命令行没传」≠「显式关闭」**：两者都写成 `None` 会把 7 个源全关掉，
  而界面上**没有任何异常** —— 只有启动日志里那个「已启用 0/7」露了馅。
  → **配置覆盖表要能表达「未指定」，不能只靠 `None`。**
- **日志遍历了错的对象**：我遍历 `EXTRA_DB_FOR_AI`（平时是空字典）去算「已启用几个」，
  于是打印出「已启用 0/7」，而实际接线是好的。
  → **「已启用 N/M」里的 M 要来自常量全集，不能来自「显式配置的那些」。**
- **测量脚本自己骗自己（与 V11.42 同型）**：第一版 `count_hidden()` 把
  `collocation.get_collocations` 的返回当成 `data.items`、没给 `word_family` 配库路径
  → 「搭配 0%、同族词 0%」。实际 `get_collocations` 返回的是
  `left/right × content/function` 四段，`get_family` 返回裸 dict。
  现在脚本里有 `check_ready()`（未就绪就大声说）+ 整列为 0 就点名。

---

### 🩺 V11.48 - 图谱不再「竖着长成一条」：星形图改椭圆环布局

### 1. 是什么

用户看了一眼就说：**「关系网络图竖着的，横向面积占得挺少，全往竖向长」**。
这一版把它量实、把三个猜测逐个排掉、最后换了布局。**只动前端**（`API_VERSION` 停在 V11.47）。

### 2. 现象（全部是量出来的，不是观感）

| 指标 | 改前 | 改后 | 怎么量的 |
|---|---|---|---|
| 面板 `#cy-graph` | 761 × 411（长宽比 **1.85**） | 同 | `getBoundingClientRect()` |
| 内容包围盒 | 820 × 2056（长宽比 **0.40**） | 896 × 418（**2.14**） | `cy.elements().boundingBox()` |
| `fit` 后 zoom | **0.171** | **0.783** | `cy.zoom()` |
| 实际字号 | **≈2.9 px** | **13.3 px** | `17 × zoom` |
| 横向占用 | **15.8%**（120 / 761） | **72%** | 节点 `renderedPosition` 极差 ÷ 面板宽 |
| 纵向占用 | 83.7% | 72% | 同上 |
| 重叠对数 | 8 | **0** | 两两包围盒相交计数 |
| 画出来的节点 | 51（全画，全看不清） | **17 / 51**（顶栏报「另有 34 个未画」） | `n.visible()` |

### 3. 三个猜测，逐个量掉

| 猜测 | 怎么验的 | 结果 |
|---|---|---|
| 起点 / 随机性 | 起点改成全 `(0,0)`、半径 300 圆环、横向细条、竖向细条 | 五种起点收敛到 **0.378 / 0.406 / 0.370 / 0.363 / 0.394** —— 跟没改一样 |
| `randomize` 没生效 | 跑 `randomize:true`，比对前后坐标 | 51 个节点**全动**了，长宽比仍 **0.382** —— 生效了，但不救 |
| 引擎本身不会画星形 | headless 合成星图：51 个 **120px** 节点、**同一套参数** | 长宽比 **0.998** —— **引擎不背锅** |
| 间距参数太大 | `idealEdgeLength` 150 → 90 → 70、`nodeRepulsion` 12000 → 5000 → 3000 | zoom **0.171 → 0.180 → 0.180**，等于没动 |
| **节点太宽** | 把宽度强制成 200 / 120 / 60 再跑同一套 cose | 长宽比 **0.392 / 0.582 / 0.816** ← **就是它** |

**根因**：真实节点宽 60–440（宽度公式 `len × 10 + 20`，最长的是习语
`give someone an inch and he'll take a yard` = **440px**）。**力导向解横向碰撞最省事的办法，
就是把宽盒子往竖里堆** —— 于是一颗星被摊成了一条竖线。
即便压到 60px 也只有 0.816，所以「截短标签」不够，必须换布局。

### 4. 改法

- **只对星形图生效**（恰有一个 `type=center`，且其它每个节点度数为 1、邻居就是它）。
  展开过第二层、或过滤后出现孤立点 → **照旧走 `cose`**，那条路径一行没动。
- 中心词放原点，叶子按**容器长宽比**摆在椭圆环上；半径按**比例**内缩（`ringInset = 0.08`）。
  ⚠️ 这里踩了一次：按**固定像素**内缩（`w/2 - 30`、`h/2 - 30`）会把
  `(w-2p)/(h-2p) = 701/351 = 2.00` 抬得比面板的 **1.85** 还大 —— 椭圆反而比面板更扁，
  正是要修的东西。**按比例内缩才保得住长宽比。**
- `k`（画几个）取「**放得下的最大个数**」：从全部叶子开始往下试，用**真实宽度 + 6px 间隙**
  两两判重叠，第一个 0 重叠的 k 就是答案。本机 `take` 得 **17**，`biology` 得 **17**。
- 放不下的**不删、只 `display:none`**，顶栏如实写「另有 N 个关系词放不下、未画（见左侧关系列表）」。
  `graphStats.nodes / edges` 一并改成**只数画出来的**，否则数字和画面打架。
- **每次重排前先把 display 复位**（`runLayout` 与 `runIncrementalLayout` 各一处）——
  否则换词/展开后会出现「节点还在图里、却谁也不显示，而且没人报数」。

### 5. 真浏览器实测

| 动作 | 结果 |
|---|---|
| 搜 `take` | zoom **0.783**、字号 **13.3px**、横向 72%、**0 重叠**、17/51、顶栏报「另有 34 个」 |
| 搜 `biology` | zoom **0.839**、长宽比 **1.93**、17/51、0 重叠 |
| 双击叶子展开（图不再是星形） | **63 个节点、0 隐藏、深度 2** —— 自动回 `cose`，且上一轮藏起来的全部复位 |
| 再换一个词 | 回到星形环：14/51、zoom **0.822** |
| 控制台 | 0 错误 |

### 6. 守卫与假绿

- 无头 harness 第 **30 → 31** 节：三组几何算例 + 一组接线检查。
  真实形状必须 **k ≥ 10 / 0 重叠 / zoom ≥ 0.60 / 长宽比不跑偏**；
  窄节点小图必须 **8/8 全画**（「少画几个」不能变成默认行为）；
  窄容器必须**真的少画**（20 个 200px 只留 2 个，钉住重叠判据没空转）。
- **重叠是独立复算的**：只用函数返回的坐标 + 相同宽度重判一遍，**不调用被测函数那套判据** ——
  否则判据写错时两边一起错、一起绿。
- `_falsify_v1148.py` **7/7 全 HIT**：重叠判据恒返回 0 / `hidden` 恒写 0 / 宽度换成常量 /
  摘掉模板报数 / 摘掉 display 复位 / 摘掉星形分支，六条各自变红；
  外加一条**反向约束**（坏源码 + 把对应判据放宽成 `if (false)` → 那条消息必须消失）。

### 7. 又一个「验证脚本骗自己」的坑

改 `node.data('label')` **不会**让 mapped `width` 函数重算（`cy.style().update()` 也没用）：
截断后**节点总宽仍是 7320、最宽节点仍 370**，于是第一版「截断标签没用」的结论是**假阴性**。
要验宽度必须 `style('width', …)` 显式盖掉再量 —— 与「判据的方向本身就是设计」同属一类：
**你以为在验 A，其实 A 根本没被改到。**

---

## 📅 版本统计

- **版本数量**（2026-10-21 V11.88 实测，**每条命令都可直接复现**）：
  - 全文出现过的**唯一版本号 152 个**（V10.1 ～ V11.87）：
    `grep -oE 'V[0-9]+\.[0-9]+(\.[0-9]+)?' docs/VERSION_HISTORY.md | sort -u | wc -l`
  - 其中**带独立 `###` 章节的 V11.x 有 88 个**（V11.0 ～ V11.87，每个都有）：
    `grep -E '^### ' docs/VERSION_HISTORY.md | grep -oE 'V11\.[0-9]+' | sort -u | wc -l`
  - 若换成「**含 V11 的 `###` 标题行数**」则是 **89 行**：
    `grep -E '^### ' docs/VERSION_HISTORY.md | grep -c 'V11'`
  > 本版（V11.134）三个数 **199 / 135 / 136**；V11.133 当时是 **198 / 134 / 135**；V11.132 当时是 **197 / 133 / 134**；V11.131 当时是 **196 / 132 / 133**；V11.130 当时是 **195 / 131 / 132**；V11.129 当时是 **194 / 130 / 131**；V11.128 当时是 **193 / 129 / 130**；V11.127 当时是 **192 / 128 / 129**；V11.126 当时是 **191 / 127 / 128**；V11.125 当时是 **190 / 126 / 127**；V11.124 当时是 **189 / 125 / 126**；V11.123 当时是 **188 / 124 / 125**；V11.122 当时是 **187 / 123 / 124**；V11.121 当时是 **186 / 122 / 123**；V11.120 当时是 **185 / 121 / 122**；V11.119 当时是 **184 / 120 / 121**；V11.118 当时是 **183 / 119 / 120**；V11.117 当时是 **182 / 118 / 119**；V11.116 当时是 **181 / 117 / 118**；V11.115 当时是 **180 / 116 / 117**；V11.114 当时是 **179 / 115 / 116**；V11.113 当时是 **178 / 114 / 115**；V11.112 当时是 **177 / 113 / 114**；V11.111 当时是 **176 / 112 / 113**；V11.110 当时是 **175 / 111 / 112**，都是刚跑出来的（三条命令见上，不许「上次 +1」）；V11.107 当时是 **172 / 108 / 109**；V11.106 当时是 **171 / 107 / 108**；V11.105 当时是 **170 / 106 / 107**；V11.104 当时是 **169 / 105 / 106**；V11.103 当时是 **168 / 104 / 105**；V11.102 当时是 **167 / 103 / 104**；V11.101 当时是 **166 / 102 / 103**；V11.100 当时是 **165 / 101 / 102**；V11.99 当时是 **164 / 100 / 101**；V11.98 当时是 **163 / 99 / 100**；V11.97 当时是 **162 / 98 / 99**；V11.96 当时是 **161 / 97 / 98**；V11.91 当时是 **156 / 92 / 93**；V11.90 当时是 **155 / 91 / 92**；V11.89 当时是 **154 / 90 / 91**；V11.88 当时是 **153 / 89 / 90**；V11.87 当时是 **152 / 88 / 89**，V11.86 当时是 **151 / 87 / 88**，V11.85 当时是 **150 / 86 / 87**，V11.84 当时是 **149 / 85 / 86**，
  > V11.83 当时是 **148 / 84 / 85**，
  > V11.81 当时是 **146 / 82 / 83**，
  > V11.80 当时是 **145 / 81 / 82**，
> V11.79 当时是 **144 / 80 / 81**，
> V11.78 当时是 **143 / 79 / 80**，V11.77 当时是 **142 / 78 / 79**，V11.76 当时是 **141 / 77 / 78**
> ，V11.74 当时是 **139 / 75 / 76**，
> V11.73 当时是 **138 / 74 / 75**，
> V11.72 当时是 **137 / 73 / 74**，
> V11.71 当时是 **136 / 72 / 73**，
> V11.67 当时是 **132 / 68 / 69**，
  > V11.66 当时是 **131 / 67 / 68**，
  > V11.65 当时是 **130 / 66 / 67**，
  > V11.64 当时是 **129 / 65 / 66**，
  > V11.63 当时是 **128 / 64 / 65**，
  > V11.49 当时是 **114 / 50 / 51**，
  > V11.68 / V11.69 / V11.70 三版都只动后端或只动守卫，没有重跑这三个数；本版一次补齐。
  > **这三个数每次都要重跑，不许「上次 + 1」**。
  >
  > 下面几条是 **V11.49 时代（2026-10-18）记下的方法论**，里面的**数字属于那时候**，
  > 留在这里是因为教训仍然成立，不是因为它们还准：
  >
  > V11.49 三个数实测为 114 / 50 / 51（上一版 113 / 49 / 50，各 +1）—— 但也不能不跑：
  > 那一版先是加完章节才跑的，数字正好对得上加了 1。
  > ⚠️ **这三个数上一版（V11.39）各低报了 1**（写的是 103 / 39 / 40，实测应为 104 / 40 / 41）——
  > 原因是加 V11.39 章节时只改了叙述里的「V11.0 ～ V11.38」范围，**没重跑命令**。
  > 本版三个数都是刚跑出来的；**这类数字必须每次重跑，不许「上次 + 1」**。
  > ⚠️ 上一版把这两件事混成了一句：写的「带独立章节 **33 个**」，用第一条命令实测其实是 **32**
  > （V11.31 当时）；**33 是「含 V11 的标题行数」**，不是唯一版本号数。
  > 两个数会差 1，是因为有两条 `###` 标题行**提到了别的版本号**却不算独立章节：
  > `### 🐞 V11.23 - …（V11.22 交付后自查发现）` 与
  > `### 1. 启动 Ollama（V11.1 起 AI 依赖）`（后者在「快速开始」里，根本不是版本章节）。
  > **本版起两个口径分开写，各自带命令** —— 一条命令产出一个数字，别让一个数字背两种含义。
  > ⚠️ 上一版还写「把早期 `####` 级版本也算上是 **63**」—— 这条**用任何合理命令都复现不出来**
  > （`^#### ` 共 82 行、`^#{3,4} ` 含 V1x 的 77 行、全部 `^#{3,4} ` 131 行，都不是 63），
  > 故**本版删除该说法**，不再留一个查不到的数字。
  > 另外「唯一版本号 95 → 97」的差：V11.31 那一版实测就是 96（不是 95），
  > 加上 V11.32 变 97；**旧值低报了 1，本版按实测订正**。
  > ⚠️ 顺带记一个**实测可复现**的工具坑（GNU grep + `en_US.UTF-8`）：
  > 章节标题形如 `### 🛡️ V11.26 - …`，那个 emoji 是**星光平面字符**（码点 > U+FFFF、UTF-8 四字节），
  > 它会让 `grep -E '^### .*V11\.[0-9]+'` **返回 0**（明明匹配却报不匹配）。
  > 复现：
  > ```
  > printf '%s\n' '### 🛡️ V11.26 x' | grep -cE '^### .*V11\.[0-9]+'   # 0  ← 假阴性
  > printf '%s\n' '### ✅ V11.26 x'  | grep -cE '^### .*V11\.[0-9]+'   # 1  ← BMP 字符正常
  > printf '%s\n' '### abc V11.26 x' | grep -cE '^### .*V11\.[0-9]+'   # 1
  > ```
  > （换成 `[.]` 或未转义的 `.` 一样是 0，不是转义写法的问题。
  > 换成 BMP 的 emoji（✅ U+2705 / ✂ U+2702）或纯中文前缀都正常。）
  > **结论**：一行里既有星平面字符又要往里匹配字面量时，一律**两段式** ——
  > 先 `grep -E '^### '` 把标题行挑出来，再管道给第二个 grep，
  > **别**把「`^### ` + `.*` + 更多字面量」写进同一条 `-E` 模式。
  > 这与 `AGENTS.md` §6 的「按行匹配前先归一换行」同属一类：**匹配工具自身的特性会伪造结论**。
- **大版本迭代**：V10.1 → V11.72
- **代码行数**（2026-10-20 V11.72 实测；口径：仓库内 `.py` / `.js` / `.css` / `.html`，
  **含 `tests/` 与 `tools/`，不含 `archive/`、`data/`、`logs/`、`venv_rag/`**；
  **由 `tests/measure_code_size.py` 一条命令复现**）：
  后端 `.py` 67,635 行（web_service 11,735 + data_processing 11,507 + morpheme_processing 1,954
  + tests 41,785 + tools 654）、
  前端 `.js` 10,002 行（`frontend/` 递归，**23 个文件** = 22 个模块 + `app.js`）、
  `css` 5,307 行、`html` 2,619 行，
  合计 **85,563 行**
  > ⚠️ V11.72 的增量是 **84,751 → 85,563（+812）**：`web_service` **+180**
  > （`word_family.py` +69 / `vocab_sync.py` +63 / `web_api.py` +32 / `db_switch.py` +12 /
  > `ai_helper.py` +4）、`tests` **+632**（`check_db_switch.py` **+145** /
  > `measure_db_switch_gaps.py` **314 新增** / `_falsify_v1172.py` **173 新增**）、
  > 前端 **+0**（`app.js` 只换一行版本号）。**本版没有新增数据、没有建库。**
  > ⚠️ V11.71 的增量是 **82,578 → 84,751（+2,173）**，但其中 **+366 不属于本版** ——
  > 那是无版本号的评估提交 `9b70e4d` 的 `measure_degree_scale_verdict.py`。**本版自身 +1,807**：
  > `web_service` **+470**（`etymology_origin.py` **454 新增** + `web_api.py` **+16**）、
  > `tests` **+1,245**（新增 `measure_origin_line.py` 547 / `check_origin_line.py` 462 /
  > `_falsify_v1171.py` 236）、前端 **+92**（`origin-module.js` **58 新增** / `style.css` +21 /
  > `index.html` +8 / `app.js` +5 的接线）。`verify_frontend_headless.js` **+72 不计入**
  > （它是 `.js`，而这个口径里 `tests/` 只数 `.py`）—— 报「tests +1,317」时别把这两个混起来。
  > ⚠️ V11.70 的增量是 **81,326 → 82,578（+1,252）**：`web_service` **+234**
  > （`ai_helper.py` **+81** 的 `warmup()` + `web_api.py` **+153** 的状态机 / 开关 / 接口字段）、
  > `tests` **+1,018**（新增 `check_warmup.py` 473 / `measure_cold_start.py` 341 /
  > `_falsify_v1170.py` 204）、前端 **+0**（`app.js` 只换一行版本号）。
  > ⚠️ V11.69 的增量是 **79,981 → 81,326（+1,345）**：`web_service` **+225**
  > （新增 `translate_ledger.py` **155** + `web_api.py` **约 70**）、`tests` **+1,120**
  > （新增 `check_translate_ledger.py` 445 / `measure_translate_batch.py` 263 /
  > `measure_page_dedup.py` 184 / `_falsify_v1169.py` 146 / `probe_translate_ledger.py` 82）、
  > 前端 **+0**（`app.js` 只换一行版本号）。
  > ⚠️ V11.68 的增量是 **78,411 → 79,981（+1,570）**：`web_service` **+457**
  > （`tm_store.py` **332 新增** + `web_api.py` **+125**）、`tests` **+1,113**
  > （新增 `measure_tm_scope.py` 310 / `check_translation_memory.py` 597 /
  > `_falsify_v1168.py` 157 / `_isolation.py` 34，其余是四个守卫各加隔离行 +
  > `check_db_switch` 的计数口径 6 → 7）、前端 **+0**（`app.js` 只换版本号那一行）。
  > 基线取自 `72d8ebc` 在临时 worktree 里重跑实测的 **78,411**。
  > ⚠️ V11.67 的增量是 **78,170 → 78,411（+241）**：**全部在 `tests`**
  > （`check_def_template.py` **+138** / `_falsify_v1167.py` **+103** 新增）、
  > `web_service` **+0**（**后端一行没动** → `API_VERSION` 停在 V11.66）、
  > 前端 **+0**（`app.js` 只把版本号那一行换掉，行数不变）。
  > 基线取自 `5c8fec8` 在临时 worktree 里重跑实测的 **78,170**（与 V11.66 段一致）。
  > ⚠️ V11.66 的增量是 **76,887 → 78,170（+1,283）**：`web_service` **+206**
  > （`glossary.py` +192 新增 / `web_api.py` +40 / `def_template.py` −26）、
  > `tests` **+1,077**（`check_glossary.py` 495 / `measure_glossary_terms.py` 235 /
  > `probe_glossary_token.py` 128 / `_falsify_v1166.py` 116 / `probe_glossary_splice.py` 103）、
  > 前端 **+0**（只改 `APP_VERSION` 那一行）。另有 `glossary.json` **94 行不计入**
  > （不是 `.py` / `.js` / `.css` / `.html`）。基线是 `78e628f` 在临时 worktree 里重跑实测的
  > **76,887** —— **不是** V11.65 段记的 76,849。
  > ⚠️ **V11.65 那个数低报了 38 行**：段里写 76,849（+1,091），实测应为 **76,887（+1,129）**
  > —— 当时量早了，之后给 `check_dict_layer.py` / `web_api.py` 补的注释没计入。
  > 旧段保留原样（历史快照，改不改由用户定）。
  > ⚠️ V11.65 的增量是 **75,758 → 76,849（+1,091）**：`web_service` **+123**
  > （`ecdict.py` +75 / `web_api.py` +48）、`tests` **+968**（`check_dict_layer.py` 460 /
  > `measure_translation_sources.py` 226 / `measure_dict_layer.py` 154 / `_falsify_v1165.py` 128）、
  > 前端 **+0**（只改了 `APP_VERSION` 那一行）。基线是 `0a0180f` 在临时 worktree 里重跑
  > `measure_code_size.py` 实测的 75,758。
  > ⚠️ V11.64 的增量是 **74,601 → 75,758（+1,157）**：`web_service` **+379**
  > （`def_template.py` 354 + `web_api.py` 25）、`tests` **+778**（`check_def_template.py` 426 /
  > `measure_template_patterns.py` 208 / `_falsify_v1164.py` 140 / `measure_translation_templates.py` +4）、
  > 前端 **+0**（本版 `.js` 净增 0，只改了 `APP_VERSION` 那一行）。基线是 `de4a3b6` 在临时
  > worktree 里跑 `tests/measure_code_size.py` 实测的 74,601（数值与 V11.63 段相同，但那是重跑）。
  > ⚠️ V11.63 的增量是 **74,261 → 74,601（+340）**，基线取自 `c88fa49` 在临时 worktree 里
  > 实测的 **74,261**（含两个纯文档提交新增的 `measure_translation_templates.py` 218 行）；
  > **不要拿 V11.62 段的 74,043 当基线** —— 会算出虚的 +558（铁律 26）。
  > ⚠️ 下面这条 V11.58 的增量是按文件逐个列的历史记录，**保留原样**（当时的基线是 70,447）；
  > 当前口径见上面 V11.67 的 **78,411**。**别把两段混着算**。
  > ⚠️ V11.58 的增量（**按文件逐个列，可单独 `wc -l` 复核**）：
  > `web_service/ai_helper.py` **+123 −1**（三个上限常量 + `_render_etymology_chain`
  > 纯函数 + `build_context` 接入 + 【数据边界】共用 `chain_lines` + docstring 记录三个字段名的谎）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+188 −1**（新增 §14 整节，**+38 项**）、
  > `tests/measure_etymology_fields.py` **+300**（新文件）、
  > `tests/measure_etymology_prompt.py` **+150**（新文件）、
  > `tests/_falsify_v1158.py` **+175**（新文件）。
  > ⚠️ **合计反而只涨 1,123，而后端 `.py` 反而 −52**：V11.57 那份临时探针
  > `tests/_probe_v1158.py` 与本版的回归驱动都没入库（跑完即删），
  > 而新增的两个测量脚本与假绿检验计入了 —— 两边相抵。**不是算错**。
  > ⚠️ V11.57 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,231** = 69,324 − 68,093）：
  > `web_service/ai_helper.py` **+94 −4**（`MORPH_ANCHOR_RE` 常量 + `_strip_morph_annotation`
  > 纯函数、渲染循环改走 `stripped`、docstring 记录分母与 s-mobile 误伤）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+257 −7**（新增 §13 整节 + `MORPH_ANNO_KEPT` /
  > `MORPH_ANNO_DIRTY` / `MORPH_ANNO_UNTOUCHED` 三组夹具 + 4 条字形断言改写）、
  > `tests/measure_dirty_suffix_forms.py` **+559**（新文件）、
  > `tests/measure_annotation_strip_scope.py` **+158**（新文件）、
  > `tests/_falsify_v1157.py` **+174**（新文件）。
  > ⚠️ V11.56 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,108** = 68,093 − 66,985）：
  > `web_service/ai_helper.py` **+84 −3**（`_is_affix_shape` / `_is_morpheme_shape` /
  > `_normalize_morph_variants` 三个纯函数、渲染器加第四道过滤、渲染器 docstring 记录三桶、
  > 总纲第 9 条补「`/` 是异体不是相加」）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+178 −2**（新增 §12 59 项 + `MORPH_COMMA_KEPT` /
  > `MORPH_COMMA_EMPTY` 两组夹具 + 修 §11.5 空转）、
  > `tests/measure_comma_forms.py` **+692**（新文件）、
  > `tests/_falsify_v1156.py` **+153**（新文件）、
  > `tests/_falsify_v1155.py` **+8 −2**（重构后失效的字面片段修好）。
  > ⚠️ V11.55 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+828** = 66,985 − 66,157）：
  > `web_service/ai_helper.py` **+49 −5**（`_is_gloss_morph_form` 纯函数、
  > 渲染器里加一道释义过滤、渲染器 docstring 补「不许写成含空白就剔」、
  > 总纲第 9 条四类扩成五类）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+164 −1**（新增 §11 + `MORPH_GLOSS_KEPT` /
  > `MORPH_GLOSS_EMPTY` 两组夹具）、
  > `tests/measure_phrase_forms.py` **+467**（新文件）、
  > `tests/_falsify_v1155.py` **+154**（新文件）。
  > ⚠️ V11.54 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+820** = 66,157 − 65,337）：
  > `web_service/ai_helper.py` **+65 −7**（`MORPH_MARKUP` 常量 + `_clean_morph_form`
  > 纯函数、渲染器里把列表推导改成显式循环（先剥标记再判占位符）、
  > 总纲第 9 条补「段内不该出现尖括号」）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+187 −3**（新增 §10）、
  > `tests/measure_internal_markers.py` **+413**（新文件）、
  > `tests/_falsify_v1154.py` **+165**（新文件）。
  > ⚠️ V11.53 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+834** = 65,337 − 64,503）：
  > `web_service/ai_helper.py` **+51 −7**（`_usable_morph_form` 纯函数、
  > 渲染器里 `trivial` 集合改名 `silent` 并纳入「只剩占位符」这一种、
  > 总纲第 9 条从三类扩成四类）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+160 −1**（新增 §9）、
  > `tests/measure_placeholder_forms.py` **+459**（新文件）、
  > `tests/_falsify_v1153.py` **+172**（新文件）。
  > ⚠️ V11.52 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+883** = 64,503 − 63,620）：
  > `web_service/ai_helper.py` **+89 −9**（`INFLECTION_TAILS` / `DOUBLING_TAILS` 常量、
  > `_is_inflection_of` / `_is_trivial_morph` 两个纯函数、
  > `_render_morpheme_block` 多一个 `word` 参数 + 详情行跟着整源剔、
  > 总纲第 9 条扩成三类）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+225 −20**（新增 §8、§6/§7 改签名、换掉 4 个失效夹具）、
  > `tests/measure_kaikki_morph.py` **+21 −3**（签名分发）、
  > `tests/measure_trivial_morph.py` **+407**（新文件）、
  > `tests/_falsify_v1152.py` **+173**（新文件）。
  > ⚠️ V11.51 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+888** = 63,620 − 62,732）：
  > `web_service/ai_helper.py` **+25 −1**（`MORPHEME_TYPES` 常量 + 渲染里两行判别式
  > + 严格性总纲第 9 条）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+130 −2**（新增 §7），
  > `tests/measure_kaikki_morph.py` **+573**（新文件）、
  > `tests/_falsify_v1151.py` **+163**（新文件）。
  > ⚠️ V11.50 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+800** = 62,732 − 61,932）：
  > `web_service/ai_helper.py` **+56 −21**（`MORPH_BLOCK_HEADER` / `MORPH_DETAIL_KEYS` /
  > `_render_morpheme_block` 纯函数，两处判据合一）、
  > `web_service/web_api.py` **+1 −1**（`API_VERSION`）、`app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+126 −2**（新增 §6）、
  > `tests/measure_morpheme_block.py` **+494**（新文件）、
  > `tests/_falsify_v1150.py` **+147**（新文件）。
  > ⚠️ V11.49 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,531** = 61,932 − 60,401）：
  > `web_service/ai_helper.py` **+412 −7**（`extra_db` / `_query_extra_sources` /
  > `_render_extra_sources` + 7 个补充库的渲染 + 严格性总纲第 1 条改写）、
  > `web_service/web_api.py` **+49 −3**（`EXTRA_DB_FOR_AI` 解析 + 启动日志报接入个数）、
  > `app.js` **+1 −1**（`APP_VERSION`）、
  > `tests/check_ai_context.py` **+399**（新文件）、`tests/_falsify_v1149.py` **+146**（新文件）、
  > `tests/measure_ai_context.py` **+535**（新文件，含 §F「接入之后进了多少」）。
  > ⚠️ V11.48 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+303** = 60,401 − 60,098）：
  > `frontend/vue_latest/js/graph-module.js` **+173 −2**（`computeRingLayout` / `starHubId` /
  > `applyStarRingLayout` 三个新函数 + `runLayout`/`runIncrementalLayout`/`updateGraphStats` 改动）、
  > `app.js` **+4 −3**（`graphStats.ringHidden`、`APP_VERSION`）、`constants.js` **+2**（`ringGap`/`ringInset`）、
  > `html` **+4**（顶栏报数块）、`css` **+6**（`.graph-ring-note`）、
  > `tests/_falsify_v1148.py` **+119**（新文件）。
  > ⚠️ `tests/verify_frontend_headless.js` **+136** 不计入上表 —— 见下一行口径提醒。
  > ⚠️ V11.47 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,268** = 60,098 − 58,830）：
  > `data_processing/` **+210**（`add_oewn_indexes.py` 202 新文件、`build_oewn.py` +8），
  > `web_service/` **+5**（`oewn.py` 的 `status` 多 `indexes` 字段；`web_api.py` 只改版本串 ±1），
  > `tests/` **+955**（`measure_retrieval_cost.py` 206、`measure_route_sql_profile.py` 209、
  > `measure_panel_coverage.py` 243、`_falsify_v1147.py` 221 四个新文件；
  > `check_oewn.py` **+77 −1**：新增 §1b 与两个索引断言），
  > 前端 `.js` **+39**（`app.js`：`RELATION_PAGE`、三个函数与两处导出）、
  > `css` **+30**（`.relation-more*`）、`html` **+32 −3**（两个视图各加报数块 + 两处换成 `relationLimitOf`）。
  > ⚠️ `tests/verify_frontend_headless.js` **+65** 不计入上表 —— 见下一行口径提醒。
  > ⚠️ V11.46 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+483** = 58,830 − 58,347）：
  > `tests/` **+472 行**（`check_template_expressions.py` 307 新文件、`_falsify_v1146.py` 121 新文件、
  > `_falsify_v1126.py` **+84 −12**：新增共用的 `reverse_checks()`、`_INFLIGHT` 改成多文件字典；
  > `_falsify_v1145.py` **−28**：删掉自己的 `reverse_case` 实现、改成调共用那份），
  > 前端 `.js` **+11 行**（`collocation-module.js` +9：`collocCorpusLabel` 与注释；`app.js` +2：`APP_VERSION` 与它上面那两行说明）；
  > `html` **+7 −7**（净 0：语料名三处换成 `{{ collocCorpusLabel }}`、撤掉「约 97%」那句、
  > 补回 `]`），`css` 0、`data_processing/` 0、`web_service/` 0。
  > ⚠️ 口径提醒：`.js` **只统计 `frontend/` 递归**，`tests/*.js`（4,090 行，含无头回归）
  > **不在内** —— 所以「按文件加总」会多出前端回归脚本的改动量，不是算错
  > （V11.45 就是这么对上的：加总 1,948，实测 1,849，差的 99 = `verify_frontend_headless.js`）。
  > ⚠️ V11.45 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,849** = 58,347 − 56,498；
  >    56,498 是用 `git archive HEAD | tar -x` 检出上一版**实测**出来的，不是「上次 +1」）：
  > `tests/` **+1,305 行**（`check_cooccurrence.py` 451 新文件、`measure_cooccurrence_net.py` 390 新文件、
  > `measure_cooc_edges.py` 276 新文件、`_falsify_v1145.py` 188 新文件），
  > `web_service/` **+261 行**（`cooccurrence.py` 212 新文件、`web_api.py` +34 −1 接口与说明、
  > `brown_corpus.py` +16：`pmi()` 从构建脚本搬过来），
  > 前端 `.js` **+148 行**（`collocation-module.js` +130：共现网络的方法与派生量；`app.js` +19 −1：
  > 4 个 ref + 换词时一起取），`css` **+86**、`html` **+52**（「🕸 共现网络」整块），
  > `data_processing/` **−3 行**（`build_collocations.py` 删掉本地 `pmi` 定义与 `import math`）。
  > ⚠️ V11.44 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,001** = 56,498 − 55,497）：
  > `tests/` **+954 行**（`check_network.py` 340 新文件、`_falsify_v1144.py` 183 新文件、
  > `measure_next_candidates.py` 262 新文件、`measure_network_rotation.py` 169 新文件），
  > `web_service/` **+47 行**（`web_api.py` +53 −6：轮转 SQL + 去重上限 + 注释；
  > 注释占大头 —— 这一版的**设计理由本身就是交付物**，尤其「为什么不共用 type_priority」）。
  > ⚠️ 本版**没有 `frontend/` 与 `data_processing/` 的改动**：这是纯查询口径的修正，
  > 接口返回结构一行没变，所以前端零改动、八个库零改动。
  > ⚠️ V11.43 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,199** = 55,497 − 54,298）：
  > `tests/` **+930 行**（`_falsify_v1143.py` 257 新文件、`measure_family_freq_oanc.py` 199 新文件、
  > `measure_single_letter_rows.py` 88 新文件、`measure_family_doc.py` 63 新文件、
  > `check_wordfreq.py` +41、`check_collocations.py` +18、
  > `verify_frontend_headless.js` +25 —— 这一版**前端也动了**，因为徽标上的「1961」必须撤）、
  > `data_processing/` **+196 行**（`clean_collocations_single_letter.py` 新文件：
  > 删行脚本默认干跑 + 逐行 md5 校验 + meta 记账），
  > `web_service/` **+121 行**（`word_family.py` +43：词频走 `union_sources` + `ranking` 改名；
  > `brown_corpus.py` +24：`union_sources` 修好 `iter_sentences_union` 的旧签名；`web_api.py` +1），
  > 前端 `.js` **+6 行**（`family-module.js` 改 3 处文案 + `app.js` +1 版本号）、
  > `html` +1 / `css` +0（同一处「1961」）。
  > ⚠️ **这一版 `tests/` 仍然涨得最多，但不全是「先量再写」**：五项里只有 2 项是测量脚本
  > （`measure_family_freq_oanc.py` / `measure_single_letter_rows.py`，换语料与删行前各量过一遍），
  > 剩下的是守卫与假绿 —— 它们是**改完必须有**的，不是可选项。
  > ⚠️ V11.42 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,997** = 54,298 − 52,301）：
  > `web_service/` **+343 行**（`brown_corpus.py` 592 现文件，本版加 OANC 适配层 ≈ +300；
  > `web_api.py` +1 行版本号）、
  > `data_processing/` **+111 行**（`build_collocations.py` 401 现文件：多语料句子流 + 投票口径 + CLI）、
  > `tests/` **+1,543 行**（`check_collocations.py` 501、`measure_oanc_scenarios.py` 245、
  > `measure_oanc_db_impact.py` 150、`measure_oanc_dirty.py` 129、`measure_oanc_single_ctx.py` 94、
  > `measure_oanc_cleaned.py` 96、`measure_oanc_fix_result.py` 63、`measure_acronym_forms.py` 48）。
  > ⚠️ **这一版 `tests/` 的增量最大是故意的**：每提出一条形态规则都要有一个可重跑脚本把它的
  > 命中面、误伤面、Brown 侧是否被碰到全量出来。**先量再写，不许在脑子里推 —— 本版有两次
  > 「看起来对」的判据就是这样被数据否掉的**（详见 V11.42 章节）。
  > ⚠️ 注意口径：**`.js` 这一版一行没加**（前端零改动），所以同一张表里前端行数没变。
  > ⚠️ V11.41 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+1,857** = 52,301 − 50,444）：
  > `tests/` **+969 行**（`check_cmudict.py` 626 + `_falsify_v1141.py` 222 + `measure_cmudict_coverage.py` 121）、
  > `web_service/` **+366 行**（`us_pron.py` 320 新文件 + `web_api.py` +46）、
  > `data_processing/` **+276 行**（`build_cmudict.py`，**又是独立小库，主库一条没动**）、
  > 前端 `.js` **+172 行**（`uspron-module.js` 151 新文件 + `app.js` +21）、
  > `css` **+36 行**（`.uspron-*` 5 个类）、
  > `html` **+38 行**（美式一行 + 三种空状态 + 标题里的库规模徽标）。
  > ⚠️ 同一口径**看不见** `tests/verify_frontend_headless.js` 的 **+125 行**（第 29 节）：
  > 它只数 `.py`，harness 是 `.js`（3,797 → 3,922）。
  > 📌 **上一版记的 52,420 是错数**：那是调研脚本 `tests/_probe_cmudict.py`（119 行）
  > 还在工作树里时跑出来的，脚本删掉后没重跑。**规模数字只认「当前工作树上跑一遍」。**
  > ⚠️ V11.40 的增量（**按文件逐个列，可单独 `wc -l` 复核**，合计 **+2,449** = 50,444 − 47,995）：
  > `tests/` **+909 行**（`check_oewn.py` 673 + `_falsify_v1140.py` 236）、
  > `data_processing/` **+652 行**（`build_oewn.py`，**又是独立小库，主库一条没动**）、
  > `web_service/` **+381 行**（`oewn.py` 337 新文件 + `web_api.py` +44）、
  > 前端 `.js` **+208 行**（`wordnet-module.js` 187 新文件 + `app.js` +21）、
  > `css` **+197 行**（`.wordnet-*` 全套 10 个类）、
  > `html` **+102 行**（词网义项块 + 三种空状态 + 两段边界说明）。
  > ⚠️ 同一口径**看不见** `tests/verify_frontend_headless.js` 的 **+134 行**（第 28 节）：
  > 它只数 `.py`，harness 是 `.js`（3,663 → 3,797）。
  > ⚠️ V11.38 的增量（**按文件逐个列，可单独 `wc -l` 复核**）：
  > `tests/` **+843 行**（`check_polarity.py` 604 + `_falsify_v1138.py` 239）、
  > `web_service/` **+381 行**（`polarity.py` 331 新文件 + `web_api.py` +36 + `collocation.py` +14）、
  > `data_processing/` **+321 行**（`build_polarity.py`，**又是独立小库，主库一条没动**）、
  > 前端 `.js` **+143 行**（`collocation-module.js` 147 → 290）、
  > `css` **+128 行**（`.colloc-pol*` 六档 + `.prosody*` 全套）、
  > `html` **+60 行**（极性标记 + 搭配倾向块 + 警示）。
  > ⚠️ 同一口径**看不见** `tests/verify_frontend_headless.js` 的 **+166 行**（第 26 节）：
  > 它只数 `.py`，harness 是 `.js`（3,383 → 3,549）。
  > 📌 **上一版的规模数字曾经三改**（44,396 → 44,414 → 44,396），V11.38 用
  > `git worktree add /tmp/wt1137 HEAD` 在**干净的 HEAD 上**跑同一条脚本才定案：
  > V11.37 = **44,414 行**（`tests` = **10,827**，不是 10,825）。
  > 本版增量 **+1,876** = 46,290 − 44,414，与上面逐文件明细**完全对得上**
  > （`web_service` +381 / `tests` +843 / `data_processing` +321 / 前端 js +143 / css +128 / html +60）。
  > **做法：核对「上一版是多少」要检出上一版再跑，不许在自己的工作副本上做减法。**
  > ⚠️ V11.37 的增量（合计 **+2,697**，相对 V11.36 的 41,717）：
  > `tests/` **+1,571 行**（`check_ecdict.py` 519 + `_falsify_v1137.py` 235 +
  > 2026-10-17 外部数据源调研的 4 个测量脚本 815 —— 那 4 个脚本只加 `tests/`、
  > **没改业务代码也没动版本号**，这次一并计入 —— 再 + `measure_external_coverage.py` §5
  > 改成复用构建脚本的实现净 +2）、
  > `data_processing/` **+362 行**（`build_ecdict.py`，**又是独立小库，主库一条没动**）、
  > `web_service/` **+270 行**（`ecdict.py` 240 + `web_api.py` 新接口与 `--ecdict-db` 30）、
  > 前端 `.js` **+213 行**（`ecdict-module.js` 189 + `app.js` 24）、
  > `css` **+159 行**（`.ecdict-*` 全套）、`html` **+122 行**（词典补充面板 + 三种空状态）。
  > 📌 更早几版曾把「V11.36 交付时的 41,717」与「调研脚本后的 42,532」并列写着 ——
  > 那种「过渡值并列」的写法容易越写越乱，**现在只留实测的当前值**，
  > 差额一次性写进上面的增量明细。
  > ⚠️ 同一口径**看不见** `tests/verify_frontend_headless.js` 的 **+147 行**（第 24 节）：
  > 它只数 `.py`，harness 是 `.js`（3,088 → 3,235）。
  > ⚠️ V11.35 的增量（合计 **+2,398**，本项目单版最大的一次）：
  > `web_service/` **+446 行**（`register_taxonomy.py` 299 + `web_api.py` 的 `definition_tags` /
  > `tag_stats` 与注释 147）、`data_processing/` **+502 行**（`backfill_sense_tags.py`，**这次真的写了库**）、
  > `tests/` **+1,178 行**（`measure_register_gap.py` 548 + `check_sense_tags.py` 497 +
  > `_falsify_v1135.py` 133）、前端 `.js` **+144 行**（`sense-tag-module.js` 139 + `app.js` 5）、
  > `css` **+91 行**（`.def-tag*` 六个组色）、`html` **+37 行**（汇总条 + 每条释义的标签行）。
  > ⚠️ 同一口径**看不见** `tests/verify_frontend_headless.js` 的 **+143 行**（第 23 节）：
  > 它只数 `.py`，harness 是 `.js`（2,945 → 3,088）。
  > ⚠️ V11.34 的增量（合计 +1,455）：**`web_service/` +239 行（V11.31 以来第一次动后端）**
  > （`pos_norm.py` 176 行 + `web_api.py` 的 `entries` 与注释 63 行）、
  > `tests/` **+920 行**（`measure_polysemy_gap.py` 461 + `check_polysemy_split.py` 330
  > + `_falsify_v1134.py` 129）、前端 `.js` **+230 行**（`app.js` 的分组/展开/补翻）、
  > `css` **+40 行**（`.def-group*` / `.def-expand-btn`）、`html` **+26 行**（释义区按组渲染）、
  > **`data_processing/` +0 行 —— 这次数据库一条没动，改的全是「怎么展示」**。
  > ⚠️ 同一口径**看不见** `tests/verify_frontend_headless.js` 的 **+205 行**（第 22 节）：
  > 它只数 `.py`，harness 是 `.js`（2,740 → 2,945）。
  > ⚠️ V11.33 的增量（合计 +1,585）：`data_processing/` **+584 行**
  > （`antonym_taxonomy.py` 权威模块 + `backfill_antonym_taxonomy.py` 回填脚本）、
  > `tests/` **+950 行**（`measure_antonym_quality.py` + `check_antonym_taxonomy.py` +
  > `check_antonym_backfill.py` + `_falsify_v1133.py`）、
  > 前端 `.js` **+37 行**（`app.js` 的 hidden 接线与 `hiddenRelationCount`、`constants.js` 的名单）、
  > `css` **+14 行**（`.relation-hidden-note`）、`html` **+0 行**（只改了一行，行数不变）；
  > **`web_service/` +0 行 —— 后端一行没动**，`API_VERSION` 因此仍是 V11.30。
  > ⚠️ 注意本口径**看不见** `tests/verify_frontend_headless.js` 的 **+103 行**（第 21 节）——
  > 它只数 `.py`，harness 是 `.js`。要看它的体量：`wc -l tests/verify_frontend_headless.js`（2,637 → 2,740）。
  > ⚠️ V11.32 的增量（合计 +1,788）：`data_processing/` **+455 行**
  > （`wordnet_fields.py` 权威模块 + `backfill_wordnet_relations.py` 回填脚本 − 三处删掉的重复清单）、
  > `tests/` **+1,281 行**（`check_wordnet_backfill.py` + `check_wordnet_field_map.py` +
  > `_falsify_v1132.py` + `measure_relation_gap.py` 改写）、前端 **+52 行**（类型名与颜色，只增不改）；
  > **`web_service/` +0 行 —— 本版后端一行没动**，`API_VERSION` 因此仍是 V11.30。
  > ⚠️ V11.31 的增量：`frontend/vue_latest/js/graph-module.js`（+115 行，悬停与边样式）、
  > `css/style.css`（+21 行，`.cy-tooltip`）、`tests/`（+173 行，两个新脚本）、
  > `tests/verify_frontend_headless.js`（+150 行，第 20 节守卫）；**后端一行没动**。
  > ⚠️ V11.30 的增量：`web_service/word_family.py`（+174 行，真功能）、`tests/`（+456 行，两个新脚本）。
  > 更早几版：V11.29 只在 `tests/` 与 `ai-module.js` 的 2 行注释 —— 与 V11.26 / V11.27 同理：
  > **纯验证层的改动也会让这个数字动**，所以数字本身别当功能指标看。

  > 复现命令：
  > ```
  > find frontend -name '*.js' | xargs wc -l | tail -1      # 前端 .js
  > find frontend -name '*.css' | xargs cat | wc -l
  > find frontend -name '*.html' | xargs cat | wc -l
  > for d in web_service data_processing morpheme_processing tests tools; do
  >     echo -n "$d: "; find $d -name '*.py' | xargs cat | wc -l; done
  > ```
  > ⚠️ **本版是 V11.19 之后第一次后端真的改动**（16,338 → 16,813）：
  > `web_service` **+99 行**（`word_family.py` 加词根/词缀判定）、
  > `tests` **+376 行**（`measure_family_quality.py` 97 + `_falsify_v1128.py` 111
  > + `test_word_family.py` 增 144 + `_falsify_v1126.py` 驱动扩展）。
  > 因此 **`API_VERSION` 从 V11.19 递增到 V11.28** —— V11.20～V11.27 全是纯前端，
  > 后端一直停在 V11.19，这是它**第一次动**。
  > `data_processing` / `morpheme_processing` / `tools` 三个数字与 V11.22 起**完全一致**。
  > ⚠️ 口径提醒（**一直如此，只是容易被忽略**）：本口径下 `tests/` 只数 `.py`，
  > 所以 2,200 余行的无头 harness `tests/verify_frontend_headless.js` **不在**上面任何一行里。
  > 要看它的体量：`wc -l tests/verify_frontend_headless.js`。
  > 沿用旧口径是为了能跨版本比较；**不是**说它不重要。
  > ⚠️ 更早几版写过的「前端 .js 5,362 / 5,366 行」都不可复核（没写递归与否），
  > **V11.22 起一律写清「递归目录 + 文件数」**。

---

*文档生成时间：2026-09-11*
*最近更新：2026-10-17（V11.40 - 词网义项：**这一项补的是「义项边界」，不是「多一份词义」** ——
主库 `relations` 里没有义项 id，反义只能挂词级，所以 `buy` 的反义是 `cheap`
（那是副词义项的对手）；正确答案是「购买」义项 → `sell`、名词义项**一个反义都没有**。
接入 Open English WordNet 2025（107,519 synset / 185,129 义项 / 127,311 词形 /
7,988 条义项级反义 / 48,707 条例句 / 14,699 条领域指针）。开工先量出四个会致命的形态：
① 多词 lemma 用下划线（52,934 / 128,511）而主库 0 个下划线 → 不归一化命中率从
**97.30% 掉到 57.84%**；② 914 个 lemma 带括号后缀（`outback(a)`）；
③ `index.sense` 的 sense_key 有**四种转义**（`-apos-`/`--`/`-sol-`/`-plus-`，只做第一种
有 7,752 条对不上）；④ `data.*` **必须按空白分词解析**（按固定列切会让 107,519 个 synset
的词性全变成数字）。义项序号的分组键是 **`lex_id` 不是 `head`**（`heavy` 排到 27、
`cosy` 有三个 `sense_no=1`），且只有 n/v/r 连续（形容词 459 组 / 卫星 1,873 组跳号）；
**offset 不是 ID**（按它跟 SentiWordNet 对齐只中 0.005%）→ 对外只下发 `sense_key`。
新建独立小库 `data/oewn.db`（41,451,520 B / 27 条 meta），**主库与另六个小库一条没动**，
`API_VERSION` V11.39 → V11.40（第九次））*
*（上一版：V11.39 - 当代词频：**这一项的真实价值不是「词频更准」，而是
「过去 97% 的词族成员根本没有词频信号」** —— 抽 400 个词族 / 32,813 个候选成员实测，
Brown（1961）命中 **931 = 2.84%**，wordfreq 命中 **7,204 = 21.95%**，
所以过去排序退化到了「义项数」。开工先量出两件会致命的形态：① `iter_wordlist('en')` 的
**321,180 个 token 不是英语词表**（末尾混着 `ānanda` / `вопросы` / 🌧 / 👶🏻），
纯 `[a-z]+` 只有 **289,023 = 89.99%**；② **`zipf_frequency()` 会先分词再查**，
`e-mail` 拿到 4.61、`well-known` 拿到 5.3 —— 那是 `mail` / `well`+`known` 的值，
两个词**都不在词表里**，所以正确顺序是「`iter_wordlist` 当白名单 → 先过滤 → 再取值」。
`zipf = 0` **不是「很罕见」而是「查不到」**（词表最低 1.01，全库 0 条 0），
查不到一律给 `None` + `reason='not-found'`。新建独立小库 `data/wordfreq.db`
（289,023 词形 / 9,637,888 B / 9.6 MB），`zipf` **没有落进 `word_family.db`**
（那会是同一份数据的第二份存储），排序改成 `Zipf → Brown 次数 → 义项数 → 共享词干数 → 词长 → 词形`
**只做字典序、不相加**（对数值 vs 次数，量纲不同）；实测 top1 变 **109/400 = 27.25%**、
top5 变 **235/400 = 58.75%**；**主库一条没动**，`API_VERSION` V11.38 → V11.39）*
*（上一版：V11.38 - 极性 / 语义韵：**开工先推翻自己上一轮写的覆盖率** ——
`docs/EXTERNAL_DATA_SOURCES.md` 里的 69.37% / 85.60% / 95.07% 是「词典里有这个条目就算覆盖」的
虚高口径，真实能给出褒贬的是 **29.84% / 33.66% / 67.22%**，根因是 SentiWordNet 里
**76.33% 的 synset 是纯客观的**（Pos=Neg=0）。三个聚合决定都是量出来的：只用非零义项
（否则 `kill` 从 -0.238 被稀释成 +0.000）、按义项序号 1/N 加权（等权会让 1,136 个词形极性翻面）、
`share ≥ 0.25` 当门槛（`bank` 1/18 → `polarity=null`）。新建独立小库 `data/polarity.db`
（29,721 极性 + 53,089 客观词形，两表互斥且并集 = 82,810），**不新开接口**，字段挂在
`/collocations` 上；`usable:false` 时分数是 `null` 而不是 `0`，分数旁边必须显示主导词
（`bad` ≈ +0.027，因为头号搭档是 `good`×12）；**主库一条没动**，`API_VERSION` V11.37 → V11.38）*
*（上一版：V11.37 - ECDICT 补充库：上一轮的调研文档把屈折边数写成 196,391、
把音标记法写成「纯 ASCII」，**两条都错** —— `exchange` 里的 `1:` 是**单字母类型码的拼接串**
（`pd`/`s3`/`3s`/`s3d`/`ip`，12,006 条复合码），不拆就与 `d:`/`p:` 边对不上，
多出 11,416 条假边；音标实测 69.59% 含 IPA 专用字符。新建独立小库 `data/ecdict.db`
（770,611 条目 / 81,177 条屈折边 / 74,883,072 B），1,260 个 dangling 指针**保留入库并报数**、
23 条原始串音标**标 `phonetic_raw` 而不清洗**；**主库 `vocabulary.db` 一条没动**，
`API_VERSION` V11.36 → V11.37）*
*（再上一版：V11.36 - 搭配网络：`brown.zip` 是**带词性标注**的语料，而旧分词器把
`np`/`tl` 这些标签当成了单词 —— `word_freq` 频次第一的「词」是 `nn`（169,970 次），
`in` 被高估 6.7 倍。新建 `brown_corpus.py` 作语料读取唯一实现、重建 `word_freq`（241 行纯标签串 → 0），
再建独立小库 `data/collocations.db`（149,123 行 / 10,628 个词，PMI 当门槛、次数当排序）；
**主库 `vocabulary.db` 一条没动**，`API_VERSION` V11.35 → V11.36）*
*项目版本：V11.40*
