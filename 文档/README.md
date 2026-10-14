# 词素倒排索引系统 - 运行说明

## 版本历史

### v1.1（2026-09-09）- 三个保险丝
针对未来必然遇到的5个隐藏风险，加了三个保险丝：
1. **规则集版本号**：变体表、每条词素标注、索引元数据都带 `rule_version` 字段，防止规则迭代时数据混乱（骨牌效应）
2. **不可拆词黑名单**：新增 `unbreakable_words.json`，收录20个常见不可拆词（如understand），防止语义污染
3. **位图索引（可选加速器）**：新增 `bitmap_index.py`，用Python int实现位图，多槽交集用CPU原生AND运算，毫秒级完成（组合爆炸）

### v1.0（2026-09-09）- 初始版本
核心框架：词素提取器 + 前置词源路由器 + 倒排索引构建 + 查询测试

## 一、核心设计思路

**先枚举，后归类；语义形态双轨分离；倒排索引查询。**

1. **先枚举**：只从词典明确标注里提取词素（wiktionary模板、etymology-db关系），绝不推断陌生单词的词素构成
2. **后归类**：提取完之后，用变体表把变体形式归到标准形式（il-/im-/ir- -> in-）
3. **语义形态分离**：形态规则（50条）只管拼写变形，语义归属靠词源溯源（前置词源路由器五层判定）
4. **倒排索引**：离线一次性建好多维度倒排索引，在线由单词反查槽、由槽扩展单词

## 二、文件清单

| 文件 | 作用 |
|---|---|
| `morpheme_variant_rules.json` | 变体表（18条高优先级前缀同化规则，只管拼写变形） |
| `morpheme_extractor.py` | 词素提取器（从wiktionary模板+etymology-db提取已知词素） |
| `morpheme_semantic_router.py` | 前置词源路由器（五层优先级判定词素语义，区分同形异义） |
| `morpheme_annotator.py` | 词素标注脚本（遍历JSONL给每个单词的词素打标签） |
| `build_morpheme_index.py` | 倒排索引构建脚本（词素槽+规则槽+语义槽+标准形式槽+单词正排+位图索引） |
| `test_morpheme_index.py` | 查询测试脚本（验证由单词反查槽、由槽扩展单词） |
| `bitmap_index.py` | **[v1.1新增]** 位图索引（可选加速器，用Python int实现，支持快速交集/并集查询） |
| `unbreakable_words.json` | **[v1.1新增]** 不可拆词黑名单（20个常见不可拆词，防止语义污染） |

## 三、使用步骤

### 第1步：词素标注（离线，一次性）

遍历数据源JSONL，给每个单词的词素打标签（语义+形态规则）。

```bash
python3 morpheme/morpheme_annotator.py \
  --input ./data/sources/wiktionary.jsonl \
  --output ./data/sources_annotated/wiktionary.jsonl \
  --source wiktionary \
  --variant-rules ./morpheme/morpheme_variant_rules.json
```

**参数说明：**
- `--input`: 原始JSONL文件
- `--output`: 标注后的JSONL文件（新增 morphemes_annotated 字段）
- `--source`: 数据源名称（wiktionary/etymology_db/ahd4/ldoce等）
- `--variant-rules`: 变体表路径
- `--max-lines`: 最多处理多少行（0=全部，用于测试）

**测试模式（先跑1000行看看效果）：**
```bash
python3 morpheme/morpheme_annotator.py \
  --input ./data/sources/wiktionary.jsonl \
  --output ./data/sources_annotated/wiktionary_test.jsonl \
  --source wiktionary \
  --variant-rules ./morpheme/morpheme_variant_rules.json \
  --max-lines 1000
```

### 第2步：构建倒排索引（离线，一次性）

读取标注后的JSONL，构建六维度倒排索引。

```bash
python3 morpheme/build_morpheme_index.py \
  --input ./data/sources_annotated/wiktionary.jsonl \
  --output-dir ./data/morpheme_index/ \
  --source wiktionary
```

**输出文件：**
- `index_meta.json` - 索引元数据
- `morpheme_index.json` - 词素槽索引（morpheme_id -> 单词列表）
- `standard_form_index.json` - 标准形式索引（standard_form -> morpheme_id列表）
- `rule_index.json` - 规则槽索引（rule_id -> 单词列表）
- `meaning_index.json` - 语义槽索引（meaning -> morpheme_id列表）
- `word_forward_index.json` - 单词正排索引（word -> 词素标注列表）
- `form_lookup.json` - 形式快速查找（变体形式 -> 标准形式信息）

### 第3步：查询测试（在线）

验证由单词反查槽、由槽扩展单词的核心功能。

```bash
# 查询单个单词
python3 morpheme/test_morpheme_index.py \
  --index-dir ./data/morpheme_index/ \
  --word impossible

# 查询多个单词
python3 morpheme/test_morpheme_index.py \
  --index-dir ./data/morpheme_index/ \
  --word impossible,illegal,biology,inactive

# 直接查询一个词素槽
python3 morpheme/test_morpheme_index.py \
  --index-dir ./data/morpheme_index/ \
  --query-morpheme "(in-, not, Latin, prefix)"

# 直接查询一个规则槽
python3 morpheme/test_morpheme_index.py \
  --index-dir ./data/morpheme_index/ \
  --query-rule R01c

# 列出所有 ambiguous（含义待确认）的词素
python3 morpheme/test_morpheme_index.py \
  --index-dir ./data/morpheme_index/ \
  --list-ambiguous
```

## 四、查询流程演示

以 `impossible` 为例：

```
用户输入 impossible
  │
  ├─ 第1步：查单词正排索引
  │    impossible 包含哪些词素？
  │    -> im-(标准形式in-, 语义not, 规则R01c, 置信度high)
  │    -> possible(词根)
  │
  ├─ 第2步：查词素槽索引
  │    (in-, not, Latin, prefix) 槽里还有哪些单词？
  │    -> [inactive, invisible, incorrect, illegal, irregular, ...]
  │
  ├─ 第3步：查规则槽索引
  │    R01c(鼻音同化n→m) 槽里还有哪些单词？
  │    -> [impossible, imbalance, immature, impolite, ...]
  │
  ├─ 第4步：查标准形式索引（同形异义）
  │    in- 有哪些语义？
  │    -> (in-, not, Latin, prefix) ★当前
  │    -> (in-, into, Latin, prefix)
  │    -> (in-, intensive, Latin, prefix)
  │
  └─ 第5步：多槽合并去重
       扩展出 N 个相关词，用于构建词素网络
```

## 五、前置词源路由器的五层判定优先级

| 层级 | 方法 | 置信度 | 说明 |
|---|---|---|---|
| 第1层 | 词典结构化标注 | high | wiktionary prefix模板第4参数（如 "not"），最可靠 |
| 第2层 | 词源文本关键词匹配 | medium | 从 etymology_text 提取 not/into/again 等关键词 |
| 第3层 | 词干词性二次验证 | low | 形容词词干→否定，动词/名词词干→方向，特例白名单 |
| 第4层 | 高频同形异义词素人工表 | low | 20-30个常见词素的语义列表+例词匹配 |
| 第5层 | 保守兜底 | ambiguous | 标记为 unknown，不合并，单独显示 |

## 六、注意事项

1. **不会修改原始文件**：标注输出到新文件，原始JSONL保持不变
2. **只标注不推断**：提取器只提取词典明确标注的词素，绝不推断
3. **ambiguous 不合并**：语义判定不了的词素标记为 ambiguous，单独成槽，不与其他语义合并
4. **查询时限制每槽数量**：默认每槽最多显示20个单词，避免网络节点爆炸
5. **全量处理时间参考**：wiktionary 148万条，标注约5-10分钟，建索引约2-3分钟
6. **索引大小参考**：预计200-300MB，比现有 unified_index.json（548MB）还小

## 七、后续扩展方向

- [ ] 接入 etymology-db 数据源（has_prefix/has_suffix/has_root 关系）
- [ ] 接入 ahd4/ldoce/websters 等其他数据源
- [ ] 后缀同形异义处理（-er/-ly/-al/-y）
- [ ] 词根同形异义处理（man/ped/bat/bank）
- [ ] 词素网络前端展示（点击词素节点展示词群）
- [ ] 多数据源索引合并
- [ ] ambiguous 词素人工审核工具
