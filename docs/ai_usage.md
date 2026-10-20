# AI 智能问答功能使用说明（V10.42.0）

> ⚠️ **本文档大部分已过期，留作历史记录（V11.78 标注）。**
> 它描述的是 **V10.42 的云端通义千问方案**（`--api-key sk-xxx`），该方案在 **V11.1 已被替换**：
> AI 后端改为**本机 Ollama**，不再需要任何 API Key。**V11.78 起是四种模式**
> （`--ai off|local|online|auto`），完整的启用方式见本文 §「启动服务」两节；快速版：
>
> ```bash
> ollama serve                 # 本机起模型服务
> ollama pull qwen2.5          # 拉模型（默认模型名）
> python3 web_service/web_api.py --db ./data/unified_db/vocabulary.db --ai local
> ```
>
> `--api-key` 参数在 **V11.76 已删除**（它自 V11.1 起就不再参与任何请求）。
> 在线大模型（千问/网易/任意 OpenAI 兼容端点）在 **V11.78 已落地**，用
> `--ai online --ai-base-url … --ai-online-model … --ai-key …`，**不复用** `--api-key` 这个名字。
> 下文所有涉及 `--api-key` 与 `morpheme/` 路径的命令均已失效，请勿照抄。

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

### 不启用 AI 功能（V11.78 起这叫 `--ai off`，是一个**显式**模式）

```bash
python3 web_service/web_api.py --db ./data/unified_db/vocabulary.db --port 5000 --ai off
```

词典主功能（查词 / 单词本 / 背单词 / 图谱）**全部可用**，而且**响应与非 off 模式逐字节相同**
（`check_ai_modes.py` §4 拿两个进程 dump 后对比）。不需要模型的四层翻译
（**受控模板 / 词条直查 / 术语表 / 翻译记忆**）**照样工作**；只有「四层全未命中 + 又没模型」
才 503，并且 `ai_error` 明写「当前为无 AI 模式」—— **不是**「无法连接 Ollama」。

`/api/ask` 与 `/api/analyze_morphology` 在无模型时返回 **HTTP 200**，但
`answer` / `analysis` 为 `null` 且 `answer_available` / `analysis_available` 为 `false`，
`citations` / `morphology` / `keywords` **照旧填好**（库内检索到的东西不会被丢掉）。

### 启用 AI 功能（V11.78 起的三种模式 + 一条降级链）

V11.78 把「有没有模型」变成一个显式状态，共四态：

| `--ai` | 行为 |
|---|---|
| `off` | 永远不用模型（不探测、不预热、不请求） |
| `local` | 只用本机 Ollama |
| `online` | 只用 OpenAI 兼容的在线端点（需 `--ai-base-url` + `--ai-online-model`，可选 `--ai-key`） |
| `auto`（**默认**） | **本地 → 在线 → 无 AI**，前一个不可用就自动降级，并在 `/api/ai/status` 里**报出降级原因** |

**本机 Ollama（最常用）**：

```bash
ollama serve
ollama pull qwen2.5

python3 web_service/web_api.py \
  --db ./data/unified_db/vocabulary.db \
  --port 5000 \
  --ai local
```

**在线端点（任意 OpenAI 兼容服务）**：

```bash
python3 web_service/web_api.py \
  --db ./data/unified_db/vocabulary.db \
  --port 5000 \
  --ai online \
  --ai-base-url https://api.example.com/v1 \
  --ai-online-model <模型名> \
  --ai-key sk-xxx
```

参数说明（**七个参数只在传了的时候才覆盖配置文件，不传就沿用 `ai.json`**）：

| 参数 | 含义 | 默认 |
|---|---|---|
| `--ai` | 模式：`off` / `local` / `online` / `auto` | `auto` |
| `--ai-model` | 本机 Ollama 模型名 | `qwen2.5` |
| `--ollama-url` | Ollama 地址 | `http://127.0.0.1:11434`（**不是 `localhost`** —— 有的机器解析成 `::1` 会假失败） |
| `--ai-base-url` | 在线端点，`…` / `…/v1` / `…/v1/chat/completions` 三种写法都能认 | 空 |
| `--ai-online-model` | 在线模型名 | 空 |
| `--ai-key` | 在线端点的 key（**只写不读**，见下） | 空 |
| `--ai-timeout` | 请求超时（秒） | `180` |
| `--ai-config` | 配置文件路径 | 用户目录下的 `ai.json` |

⚠️ **key 只写不读**：`/api/ai/status`、`GET /api/ai/config`、启动日志都只报
`key_set: true/false`，**连长度都不报**。一次性传的 `--ai-key` **不会落盘**
（要持久化请调 `POST /api/ai/config`，该接口**仅本机回环可调**）。
`--api-key` 已于 V11.76 删除（自 V11.1 起它就不参与任何请求，留着只会谎报「已配置」）。

启动时会打印模式、来源、降级链、本地/在线配置与 notes，例如：

```
🤖 AI 模式: auto（来源: 默认）
   降级链: local → online → off
   本地: http://127.0.0.1:11434 / qwen2.5
   在线: 未配置
```

要看**实际**在用哪个后端，看 `GET /api/ai/status` 的 `active` 与 `degraded`：
`degraded: true` 表示「要的不是拿到的」，`degrade_reason` 用中文说明为什么。
**主动选 `off` 不算降级**，不会报红。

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

返回（**V11.78 起的真实形状**，字段只多不少；`key_set` 只说有没有，**不透露内容与长度**）：
```json
{
  "mode": "auto",
  "active": "local",
  "enabled": true,
  "model": "qwen2.5",
  "backend": "ollama",
  "degraded": false,
  "degrade_reason": null,
  "chain": ["local", "online", "off"],
  "auth_required": false,
  "online": {"configured": false, "base_url": null, "model": null, "key_set": false},
  "config_path": "…/ai.json",
  "probe": {"local": {"ready": true, "reason": null}, "online": {"ready": false, "reason": "not-configured"}},
  "warmup": {"state": "ready"},
  "notes": []
}
```

`?refresh=1` 可强制重探（否则用 10 秒缓存）。`degraded` **只在「要的不是拿到的」时为真**，
主动 `--ai off` 不算降级。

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
  "answer_available": true,
  "keywords": ["happy", "glad"],
  "question_type": "difference",
  "words_queried": ["happy", "glad"],
  "query_time": 2.35,
  "model": "qwen2.5",
  "ai": {"enabled": true, "mode": "auto", "active": "local", "degraded": false}
}
```

⚠️ **V11.78 起「没有模型」也是 HTTP 200**：`answer: null` + `answer_available: false`，
`citations` / `morphology` / `keywords` 照旧填。**消费者要按 `answer_available` 判**，
不能按 `answer` 空不空判 —— 「没检索到内容」与「没模型」都可能是空。
只有 `AI_HELPER is None`（模块 import 失败 = 服务真坏了）才是 400。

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
