# AI 智能问答功能使用说明（V10.42.0）

> ⚠️ **本文档已过期，留作历史记录（V11.76 标注）。**
> 它描述的是 **V10.42 的云端通义千问方案**（`--api-key sk-xxx`），该方案在 **V11.1 已被替换**：
> AI 后端改为**本机 Ollama**，不再需要任何 API Key。当前正确的启用方式只有两步：
>
> ```bash
> ollama serve                 # 本机起模型服务
> ollama pull qwen2.5          # 拉模型（默认模型名）
> python3 web_service/web_api.py --db ./data/unified_db/vocabulary.db --ai-model qwen2.5
> ```
>
> `--api-key` 参数在 **V11.76 已删除**（它自 V11.1 起就不再参与任何请求）。
> 在线大模型（千问/网易/任意 OpenAI 兼容端点）属于后续版本，届时用新的 `--ai-key` 系列参数，
> 不复用这个名字。下文所有涉及 `--api-key` 与 `morpheme/` 路径的命令均已失效，请勿照抄。

## 功能概述

V10.42.0 版本新增了 **AI 智能问答功能**，基于通义千问（Qwen）大语言模型，结合本地词汇数据库，实现自然语言问答。

用户可以用中文提问关于英语单词的问题，系统会：
1. 从问题中提取英语单词关键词
2. 查询本地 SQLite 数据库，获取单词的定义、例句、关系、词源等数据
3. 调用通义千问 API，把查询结果整理成易懂的中文回答
4. 返回给用户

## 核心特性

- ✅ **中英文双支持**：中文提问，AI 用中文回答，同时处理英文单词数据
- ✅ **本地数据库 + AI 结合**：本地数据库保证数据准确，AI 负责理解和整理
- ✅ **智能关键词提取**：自动从问题中提取英语单词
- ✅ **问题类型识别**：自动识别区别、用法、词源、同义词等问题类型
- ✅ **浮动问答窗口**：不影响图谱浏览，随时可以提问
- ✅ **建议问题**：提供常用问题快捷按钮

## 安装依赖

AI 功能需要额外安装 `requests` 库：

```bash
pip install requests
```

或者安装完整依赖：

```bash
pip install -r requirements_web.txt
```

## 申请通义千问 API Key

### 第一步：注册/登录阿里云账号

1. 打开阿里云官网：https://www.aliyun.com/
2. 注册或登录账号

### 第二步：进入百炼平台

1. 打开百炼平台：https://bailian.console.aliyun.com/
2. 用阿里云账号登录
3. 首次登录点击"开通服务"（免费开通）

### 第三步：创建 API Key

1. 点击右上角的"API Key"
2. 点击"创建新的 API Key"
3. 给密钥起个名字（比如"etymology-rag"）
4. 点击"确定"
5. **重要：复制生成的 API Key 并保存好！**（只显示一次）

API Key 格式：`sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`

### 免费额度

- **qwen-turbo**：免费，不限量（速度快，效果够用，推荐开发阶段使用）
- **qwen-plus**：有免费额度（效果更好）
- **qwen-max**：有免费额度（效果最好，免费额度较少）

## 启动服务（启用 AI 功能）

### 不启用 AI 功能

```bash
python3 web_service/web_api.py --db ./data/unified_db/vocabulary.db --port 5000
```

此时不传任何 AI 参数即可，词典主功能（查词 / 单词本 / 背单词 / 图谱）**全部可用**，
只有 `/api/ask`、`/api/analyze_morphology` 的分析文字和 `/api/translate` 的模型层不可用
（翻译如实返回 503，不会把英文伪装成中文）。

### 启用 AI 功能（V11.1 起：本机 Ollama，无需 API Key）

```bash
ollama serve
ollama pull qwen2.5

python3 web_service/web_api.py \
  --db ./data/unified_db/vocabulary.db \
  --port 5000 \
  --ai-model qwen2.5
```

参数说明：
- `--ai-model`：Ollama 模型名（可选，默认 `qwen2.5`）
- `--ollama-url`：Ollama 服务地址（可选，默认 `http://localhost:11434`）
- （`--api-key` 已于 V11.76 删除：自 V11.1 起它就不参与任何请求，留着只会谎报"已配置"）

启动成功后会显示：
```
🤖 AI 智能问答功能已启用
  模型: qwen-turbo
  接口: POST /api/ask
```

## 使用方法

### 前端使用

1. 启动服务后，打开浏览器访问 http://localhost:5000
2. 页面右下角会出现一个 🤖 浮动按钮
3. 点击按钮打开 AI 问答窗口
4. 在输入框中输入问题，按 Enter 发送（或点击发送按钮）
5. 也可以点击建议问题快捷按钮

### 示例问题

- `happy 和 glad 有什么区别？`
- `impossible 的词源是什么？`
- `怎么记忆 biological 这个词？`
- `emotional 怎么用？给几个例句`
- `biology 的派生词有哪些？`
- `同义词和近义词有什么区别？`

### API 接口

#### 1. 查询 AI 功能状态

```
GET /api/ai/status
```

返回：
```json
{
  "enabled": true,
  "model": "qwen2.5",
  "backend": "ollama",
  "auth_required": false
}
```

#### 2. AI 智能问答

```
POST /api/ask
Content-Type: application/json

{
  "question": "happy 和 glad 有什么区别？"
}
```

返回：
```json
{
  "question": "happy 和 glad 有什么区别？",
  "answer": "happy 和 glad 都表示...（AI 整理的回答）",
  "keywords": ["happy", "glad"],
  "question_type": "difference",
  "words_queried": ["happy", "glad"],
  "query_time": 2.35,
  "model": "qwen-turbo"
}
```

## 技术架构

```
用户提问（中文）
    ↓
后端接收问题
    ↓
┌─────────────────────────────────────┐
│  问题解析（ai_helper.py）             │
│  - 提取关键词（英语单词）             │
│  - 判断问题类型（区别/用法/词源/...） │
└──────────────────┬──────────────────┘
                   ↓
┌─────────────────────────────────────┐
│  查询本地数据库（SQLite）             │
│  - 查询单词定义、例句、关系、词源      │
│  - 拿到结构化数据                      │
└──────────────────┬──────────────────┘
                   ↓
┌─────────────────────────────────────┐
│  构建提示词（Prompt）                 │
│  - 系统提示（角色设定）                │
│  - 用户问题                            │
│  - 单词数据（定义/例句/关系/词源）     │
└──────────────────┬──────────────────┘
                   ↓
┌─────────────────────────────────────┐
│  调用通义千问 API                     │
│  - 把提示词传给 AI                    │
│  - AI 整理成易懂的中文回答             │
└──────────────────┬──────────────────┘
                   ↓
返回给用户（中文回答）
```

## 核心设计理念

### 本地数据库 + AI 结合

- **本地数据库负责准确数据**：定义、例句、关系、词源，都是从权威数据源导入的，不会出错
- **AI 负责理解和整理**：把结构化数据变成易懂的自然语言回答，支持灵活的提问方式

这样既保证了准确性，又有 AI 的灵活性，避免了 AI 凭空编造数据。

### 中英文双支持

- 用户用中文提问
- 系统提取英文单词关键词
- 查询英文单词数据
- AI 用中文回答，同时包含英文内容

## 文件说明

| 文件 | 说明 |
|------|------|
| `ai_helper.py` | AI 助手核心模块（关键词提取、数据库查询、提示词构建、API调用） |
| `web_api.py` | Web API 服务（新增 /api/ask 和 /api/ai/status 接口） |
| `static/index.html` | 前端页面（新增 AI 浮动问答窗口） |
| `requirements_web.txt` | Python 依赖（新增 requests） |

## 常见问题

### Q: AI 功能需要付费吗？

A: 开发阶段使用 qwen-turbo 模型完全免费，不限量。qwen-plus 和 qwen-max 有免费额度，超出后需要付费。

### Q: 没有 API Key 可以使用吗？

A: 可以正常使用图谱功能，只是 AI 问答功能不可用。点击 AI 按钮会提示配置 API Key。

### Q: AI 回答不准确怎么办？

A: AI 回答基于本地数据库的数据，如果发现不准确，可以：
1. 检查本地数据库是否有该单词的数据
2. 换一种提问方式
3. 在问题中明确说明想要的信息

### Q: 可以换其他 AI 模型吗？

A: 目前支持通义千问的 qwen-turbo、qwen-plus、qwen-max。如果需要支持其他模型（如智谱GLM、百度文心等），可以修改 `ai_helper.py` 中的 API 调用部分。

### Q: 可以本地部署 AI 模型吗？

A: 可以，通义千问有开源版（Qwen-7B、Qwen-14B等），可以本地部署。需要有足够显存的显卡（至少8GB）。本地部署后修改 `ai_helper.py` 中的 API 地址即可。

## 版本历史

- **V10.42.0**：新增 AI 智能问答功能（通义千问 + 本地数据库结合）
