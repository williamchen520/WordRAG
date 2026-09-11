# 词源智能RAG - Web应用（V10.1）

## 概述

基于分层联合检索架构的探索式知识网络Web应用，使用 AntV G6 可视化，支持两种模式（探索模式/全图模式）和多种布局（力导向/树状/脑图/环形）。

## 功能特性

### 🎯 两种图谱模式
1. **探索模式**（Incremental Exploration）
   - 从一个节点开始，点击节点查看详情
   - 双击节点增量扩展，一层一层深入
   - 面包屑导航记录浏览路径，可点击回退
   - 算法：广度优先搜索（BFS）+ 增量式图构建

2. **全图模式**（Full Graph Overview）
   - 一键生成完整知识网络（BFS多跳扩展）
   - 支持缩放、平移、小地图定位
   - 可设置扩展深度、每节点最大扩展数、全图最大节点数
   - 适合整体浏览，网络太大时可缩放查看局部

### 🎨 四种布局方式
1. **力导向布局**（Force）：节点自动排列，适合知识网络探索
2. **树状布局**（Tree）：层级分明，适合词源衍生树、形态学变化树
3. **脑图布局**（Mindmap）：以中心词向四周发散，适合词汇关联
4. **环形布局**（Circular）：按度数排列，适合整体观察网络结构

### 📚 分层联合检索架构
- **数据层**：三个数据源保持独立（kaikki.org / WordNet / Etymology DB）
- **索引层**：统一索引只存引用，不存完整数据
- **查询层**：根据索引从各数据源取完整数据
- **展示层**：合并展示，去重，标注来源

### 🗂️ 分类槽展示（按数据源分组，不统一）
- **kaikki.org**：形态学（屈折/派生/形态音位）+ 语义关系（同义/反义/上下位等）
- **WordNet**：语义关系（同义/反义/上下位/派生/相关）
- **Etymology DB**：词源关系（词素类型/词源关系类型）
- 每个数据源用自己的分类槽，不强制统一

### 🔍 其他功能
- 节点类型筛选（单词/同义词/反义词/派生词/屈折变化/上位词/下位词/相关词/词源词素）
- 图谱统计（节点数/边数/平均度数/网络密度）
- 节点详情面板（词性/音标/定义/词源/关系分类槽）
- 缩放/平移/适应视图/清空
- 小地图（Minimap）快速定位

## 文件结构

```
morpheme/
├── web_api.py              # 后端API（Flask）
├── static/
│   └── index.html          # 前端页面（AntV G6）
├── requirements_web.txt    # Python依赖
├── start_web.sh            # 启动脚本
└── README.md               # 说明文档
```

## 快速开始

### 1. 安装依赖
```bash
pip install flask flask-cors
```

### 2. 确保数据库已构建
```bash
python3 morpheme/build_unified_db.py \
  --index-dir ./data/unified_index_v2/ \
  --kaikki ./data/sources/kaikki.org-dictionary-English.jsonl \
  --wordnet ./data/sources/wordnet.jsonl \
  --etymology-db ./data/sources/etymology_db.jsonl \
  --output ./data/unified_db/vocabulary.db
```

### 3. 启动Web应用
```bash
# 方式1：使用启动脚本
chmod +x morpheme/start_web.sh
./morpheme/start_web.sh 5000 ./data/unified_db/vocabulary.db

# 方式2：直接启动
python3 morpheme/web_api.py --db ./data/unified_db/vocabulary.db --port 5000
```

### 4. 访问
打开浏览器访问：http://localhost:5000

## API接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/search?q=xxx` | 模糊搜索单词 |
| GET | `/api/word/<word>` | 查询单词完整信息（元数据+关系+分类槽） |
| GET | `/api/word/<word>/metadata` | 查询单词元数据 |
| GET | `/api/word/<word>/relations` | 查询单词关系（按数据源分组，分类槽） |
| GET | `/api/word/<word>/network` | 查询单词网络（探索模式，1跳邻居） |
| GET | `/api/word/<word>/full_network` | 查询完整网络（全图模式，BFS多跳） |
| POST | `/api/translate` | 翻译（英文→中文） |

### 全图模式参数
- `max_depth`：扩展深度（1-6，默认2）
- `max_breadth`：每节点最大扩展数（5-50，默认15）
- `max_nodes`：全图最大节点数（50-1000，默认200）

## 使用说明

### 探索模式
1. 输入单词，点击"探索搜索"
2. 点击节点查看详情（右侧面板）
3. **双击节点**扩展该节点的知识网络
4. 面包屑导航记录路径，可点击回退
5. 可切换布局方式（力导向/树状/脑图/环形）

### 全图模式
1. 切换到"全图模式"
2. 设置扩展深度、每节点最大扩展数、全图最大节点数
3. 输入单词，点击"生成全图"
4. 一键生成完整知识网络
5. 使用缩放/平移/小地图浏览
6. 点击节点查看详情

### 分类槽查看
1. 点击任意节点，右侧弹出详情面板
2. 向下滚动找到"关系分类槽"
3. 按数据源分组（kaikki / WordNet / Etymology DB）
4. 点击分类标题展开/收起
5. 点击关系词可直接跳转到该词

## 技术栈

- **后端**：Python + Flask + SQLite
- **前端**：HTML + CSS + JavaScript + AntV G6 4.8.24
- **算法**：广度优先搜索（BFS）+ 增量式图构建
- **架构**：分层联合检索（数据层独立 + 索引层只存引用 + 查询层调度 + 展示层去重标注）

## 版本历史

- **V10.1**（当前）
  - 使用 AntV G6 替换 vis-network
  - 新增两种模式：探索模式 + 全图模式
  - 新增四种布局：力导向/树状/脑图/环形
  - 新增小地图（Minimap）
  - 新增分类槽展示（按数据源分组，不统一）
  - 适配分层联合检索架构 + SQLite数据库
  - 保留面包屑导航、节点筛选、统计等功能

## 注意事项

1. 首次启动前请确保数据库已构建
2. 全图模式节点数过多可能影响性能，建议控制在500以内
3. 树状/脑图布局适合层级关系，力导向布局适合网络探索
4. 探索模式下双击节点扩展，全图模式下双击节点无效
5. 如需修改API地址，编辑 `static/index.html` 中的 `apiBase` 变量
