#!/usr/bin/env python3
"""
AI 智能问答辅助模块（V11.6 - 构词法分析接入统一严格性 prompt 版）
基于本地 Ollama（Qwen）大语言模型，结合本地词汇数据库，实现智能问答

功能：
1. 从用户问题中提取关键词（单词、短语）
2. 查询本地数据库，获取相关单词的定义、例句、关系、词源
3. 调用通义千问 API，把查询结果整理成易懂的中文回答
4. 支持中英文混合问答

用法：
  from ai_helper import AIHelper
  ai = AIHelper(api_key="your-api-key")
  answer = ai.ask("happy 和 glad 有什么区别？")
"""

# ---------------------------------------------------------------------------
# 控制台输出安全化（V11.16 修 P1「服务启动即崩」）
# 本模块可以被单独运行（python ai_helper.py --db ... --question ...），
# 所以自己要保证输出安全，不能指望调用方。详见 console_io.py 顶部。
# ---------------------------------------------------------------------------
from console_io import make_console_safe, safe_print

make_console_safe()

import json
import os
import re
import sqlite3

import db_switch   # V11.72：`off` 的唯一判据（以前这里自己写了一次 `v == 'off'`）
import db_guard    # V11.76：主库只读连接（create 模式会给错路径造 0 字节空库）
import prefix_search  # V11.84：前缀分支的唯一出口（区间扫描；`LIKE 'p%'` 是整表 SCAN）
import time
from collections import defaultdict

try:
    import requests
except ImportError:
    requests = None

import os as _os

# ---------------------------------------------------------------------------
# V11.78：AI 能力层（模式 / 配置 / 三个后端）
#
# 以前本文件**直接写死** Ollama：三处出网点各自拼 `{ollama_base}/api/xxx`。
# 现在出网只有一条出口 —— `self.chain`（Provider 降级链），
# 本文件只负责「查库 + 拼 prompt + 解析结果」。
# ---------------------------------------------------------------------------
from ai import (
    OffProvider,
    LocalProvider,
    OnlineProvider,
    ProviderError,
    build_chain,
    resolve_chain,
)
from ai.providers import REASON_OFF     # `ProviderError.reason` 里的「没有 AI」
from ai.config import (          # noqa: F401  —— V11.19 起的两个常量，原地 re-export
    TRANSLATE_TIMEOUT,
    TRANSLATE_KEEP_ALIVE,
)
from ai.providers import reset_probe_cache     # noqa: F401



# ============================================================
# V11.5 严格性总纲（取代 V11.4 的 DEEP_ANALYSIS_RULE_V114）
# ------------------------------------------------------------
# V11.4 遗留问题：总纲第 5 条留了一个兜底口子——
#   "只有在标注「以下为AI通用知识，仅供参考」之后，才允许补充数据库之外的内容"
# 小模型（qwen2.5）正是顺着这个口子继续编：例如词源答"来自希腊语 bios/logia"，
# 并标注一句"以下为AI通用知识"就算合规。用户明确要求堵死。
#
# V11.5 的收紧点：
#   - **彻底删除通用知识兜底**：不许补、不许标注后补，一律只说"数据库中没有相关信息"
#   - **禁止推测**：删掉"据推测/可能/大概"这类措辞（不再只是要求"标注推测"）
#   - 仍允许"基于库内数据做分析/对比/归纳"，但每条结论必须可追溯
#   - 问题本身在库里无答案时，直接回"数据库中没有相关信息"，不做任何发挥
# ============================================================
DEEP_ANALYSIS_RULE_V115 = """【V11.5 严格性总纲 - 最高优先级，必须严格遵守】

你的身份是「词源数据库检索结果的解释器」。你**不拥有**数据库之外的任何发言权。

1. **唯一事实来源**：下面【单词数据】与【补充数据】里的全部内容
   （释义、例句、相关关系、词素切分、词源，以及中文释义、语料词频、真实语料搭配、
   同族词、词网义项、美式读音、情感倾向）
   就是本次回答**唯一**可用的事实。它们逐条来自 kaikki / wordnet / morpholex /
   unimorph / etymology_db / ECDICT / wordfreq / Brown+OANC / CMUdict /
   Open English WordNet / SentiWordNet 等真实语料库。除此之外的一切，你都**不知道**。
   V11.49 起【补充数据】也是数据库事实，与【单词数据】**同等可引用**。

2. **严格禁止凭空编造**：任何在【单词数据】和【可引用数据】中找不到依据的说法都不得出现。
   - 不得编造数据库里没有的释义、例句、搭配、同义词、反义词、词根词缀
   - 不得编造词源、演变脉络、历史背景、文化背景
   - 不得凭"英语常识"给出具体断言（如"该词常用于正式场合"、"常见搭配是……"）

3. **严禁推测**：禁止出现"据推测""可能""大概""应该是""或许""我想"这类措辞。
   - 数据库里有什么就说什么，没有就说没有
   - 不要用"虽然没有数据，但一般来说……"来绕过约束

4. **彻底禁止用通用知识补位**（V11.5 关键收紧点）：
   - **不允许**用你自己的语言知识、词源知识、语法知识去补充数据库里没有的内容
   - **不允许**以"以下为AI通用知识，仅供参考""补充说明""一般来说"等任何形式做标记后再补充
   - 标注了也不行 —— 只要内容不在数据库里，就一律不得输出

5. **数据缺失 / 问题无解时的标准答复**：
   - 某项数据缺失 → 直接输出「数据库中没有相关信息」
   - 用户问的内容数据库完全没有覆盖 → 整题直接回答「数据库中没有相关信息」
   - 不要为了"让回答看起来完整"而添加任何数据库之外的内容

6. **允许做的事**（这才是"深度分析"的正确姿势）：
   仅允许对**数据库里实际存在的数据**做分析、对比、归纳：
   - 对比多条释义之间的细微差别，归纳核心义项
   - 从例句归纳真实搭配、句法位置、语域
   - 从相关关系（同义 / 反义 / 上下位 / 派生 / 词素 / 词源关系）归纳语义网络与构词规律
   - 从词素切分推导构词结构
   但**每一条结论都必须能追溯到上面数据中的某一项**，
   措辞上要体现依据，例如"数据库给出的 3 条释义中，第 1 条是……说明……"。

7. **优先引用数据库原文**：释义、例句原样引用数据库文本，再跟中文说明，
   不要改写成另一句你自己造的英语。

8. **回答结构**：先给基于数据的核心结论，再展开分析；不要写"好的""当然可以"之类客套话。
   无话可说时就直说"数据库中没有相关信息"，不要硬凑篇幅。

9. **【词素切分】段只列真正的构词成分**：段内每条都带 root / prefix / suffix 标注，
   且**已经剥掉了库里的模板标记**（`-er<id:occupation>` 只显示 `-er`）——
   段内不该出现尖括号，看见了也不要去解释它，那是库的**义项 id / 词源模板 /
   异体 / 释义**等内部记号，不是词素怎么写。
   库里另有五类东西**不是构词分析**，**不会出现在该段**，别拿它们当词素去讲：
   · 屈折与异体形式（`take → takes`、`three → thre`）；
   · 平凡记录 —— 单词素且就是该词本身或其词干
     （`three → three`、`gives → give`、`places → place`）；
   · 占位符 —— 一个字母/数字都没有的形式
     （`decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`、`rickshaw → -`）；
   · 英文释义 —— 整串是英文说明文字而不是一个词形
     （`agent-noun suffix`、`third-person singular`、`110-year old`）；
   · 前四类（以及剥完就空了的内部标记）的计数视图（词素数 / PRS特征 / 切分）。
   段内一格若出现 `/`（如 `-āx/-ācis`、`-ize/-ise`），那是**同一个词素的几个异体写法**，
   不是两个成分相加 —— 只有 ` + ` 才表示「由这几个成分构成」。
   因此**该段为空 = 库里这个词没有可讲的结构**，直说没有，
   不要用【词源】或【补充数据】里的东西顶替，也不要自己去猜词素。
   要讲屈折变化，用【补充数据】里 ECDICT 的变形。
"""


# ============================================================================
# V11.49：把 6 个小库 + 词族库接进 AI 的上下文
# ----------------------------------------------------------------------------
# 背景（有量过的数字，别只听结论）：在 V11.49 之前，**AI 只连了主库一个**。
# `tests/measure_ai_context.py` 分层抽样 120 个词（seed 20261018）实测：
# 小库里共有 **3,671 条**事实 AI 一条都看不到，命中率分别是
#   ecdict 74.2% / wordfreq 70.0% / cmudict 68.3% / word_family 61.7%
#   / collocations 54.2% / oewn 49.2% / polarity 20.0%
# 最刺眼的一条：主库 `definitions` 含中文 **0.00%**（前 4000 行实测），
# 而 ecdict 有 74.2% 的中文释义 —— 也就是说 AI 一直在**自己翻译英文释义**。
#
# 设计取舍（三条，都写在代码里免得后来人推翻）：
#   1. **不复制路径**：小库路径的唯一权威仍是各查询模块自己的 `_DB`，
#      本文件只在 `extra_db` 里收一份**解析后的覆盖值**（`web_api.main()` 传入），
#      调用 getter 时以 `path=` 显式传参。这样「库在哪」仍然只有一处定义。
#      只有 `word_family` 必须走 setter（它的 getter 没有 `path=` 参数），
#      那就调用它自己的 setter —— 值来自同一个 `main()`，不会分叉。
#   2. **每个来源都要报数**（铁律 2：隐藏必须报数）：只要显示条数 < 总数，
#      就必须写「共 N 条，显示前 M 条」。宁可 prompt 长一点，也不许静默截断。
#   3. **缺失就明说**：某个源没命中时，写「（该库未提供该词）」并计入
#      【数据边界】，不给 AI 留「看起来应该有」的想象空间。
# ============================================================================

# 7 个补充来源。顺序 = prompt 里的呈现顺序（按「对中文使用者最有用」排）。
EXTRA_SOURCE_ORDER = ('ecdict', 'zipf', 'colloc', 'family', 'oewn', 'cmudict', 'polarity')

EXTRA_SOURCE_LABEL = {
    'ecdict': 'ECDICT 补充词条（中文释义 / 考纲标签 / 变形）',
    'zipf': '当代语料词频（wordfreq）',
    'colloc': '真实语料搭配（Brown + OANC 窗口共现）',
    'family': '同族词（共享词干）',
    'oewn': '词网义项（Open English WordNet 2025）',
    'cmudict': '美式读音（CMUdict）',
    'polarity': '情感倾向（SentiWordNet）',
}

# V11.50：【词素切分】段落。标题文本单独拎成常量，是因为它同时被
# 「打不打标题」和「【数据边界】算不算已提供」两处用到 ——
# 两处各写一份字符串，改一处就会分叉（「清单不许手抄第二份」）。
MORPH_BLOCK_HEADER = '词素切分（数据库形态学数据）：'
# 只有这三个键能被渲染成内容，且它们**只来自 morpholex**。
MORPH_DETAIL_KEYS = ('nmorph', 'prs_signature', 'segmentation')
MORPH_DETAIL_LABEL = {'nmorph': '词素数',
                      'prs_signature': 'PRS特征',
                      'segmentation': '切分'}

# V11.51：一条 morphemes 记录要算「词素」，必须带 `type` 且是这三个值之一。
# 这条判别式是**先量出来**的（tests/measure_kaikki_morph.py 全表逐条扫描）：
#   kaikki        988,643 条 → 带 type 的 **0 条**（100% 是 form + tags 的
#                 屈折 / 异体形式：`take → takes`、`three → thre`）
#   etymology_db  198,391 条 → 带 type 的 **100%**
#   morpholex     120,681 条 → 带 type 的 **100%**
# 三个源上都是 0% 或 100%，所以按条目筛（而不是按来源名拉黑）**零误伤、零漏筛**；
# 而且哪天某个源改了形状，这条判别式仍然对，写死来源名就不对了。
MORPHEME_TYPES = ('root', 'prefix', 'suffix')

# V11.52：规则屈折词尾。单词素 + 这些词尾 = 「平凡切分」（该剔）。
# 同样是**先量出来**的（tests/measure_trivial_morph.py A 节，全表 31,116 条
# morpholex 单词素记录，`word` 与 `form` 的差值分布）：
#   +s     7,317（23.5%）  +ing  2,133（6.9%）  +ed  2,002（6.4%）
#   +d     1,252（4.0%）   +'s     727（2.3%）  +es    522（1.7%）
#   +ings    145          其余 74 种尾巴共 920 行，全是双写末辅音 + ing/ed
#   （zipping→zip、wetted→wet、yodelled→yodel、wrappings→wrap）
# **81 种尾巴里没有一个是派生词尾**（没有 +ation / +ment / +ness / +er）——
# 这是本判据的安全证词：派生词尾一出现，这条判别式就会误伤真词素。
INFLECTION_TAILS = ('ings', 'ing', 'ed', 'es', 's', "'s", 'd')
# 末辅音双写后再接 ing / ed / ings：
#   `zipping  → zip`    先从 `zipping` 剥掉 `ing` 得 `zipp`，再去掉双写的末位得 `zip`
#   `wettings → wet`    剥掉 `ings` 得 `wett`，再去末位得 `wet`
#   `yodelled → yodel`  剥掉 `ed`  得 `yodell`，再去末位得 `yodel`
# ⚠️ `ings` 必须在这里：光靠 INFLECTION_TAILS 剥 `wettings` 会得到 `wett` ≠ `wet`，
#    这条是守卫 §8.0 抓出来的（第一版漏了它）。
DOUBLING_TAILS = ('ings', 'ing', 'ed')

# V11.53：**占位符 form**（`decision → ine-pro + *kh₂eyd- + -` 末尾那个 `-`）。
# 也是**先量出来**的（tests/measure_placeholder_forms.py 全表逐条扫描）：
#   真词素（带 type 的）记录 319,072 条，其中 form 里一个字母/数字都没有的 **16,177 条（5.07%）**
#   全部来自 etymology_db（morpholex 一条都没有），取值只有 **7 种**：
#     `-` 15,922   `*` 248   `-'` 2   `-&` 2   `->` 1   `*\n*(*` 1   `*(` 1
#   → 没有一条有语义，`rickshaw 词素：-` 是真事，不是特例。
# 判据是**形态**不是白名单（见下面 `_usable_morph_form` 的注释）。

# 每个来源的显示上限。**超过就要报数**，见下面 `_render_extra_sources`。
EXTRA_CAPS = {
    'ecdict': {'translation': 2, 'definition': 2, 'tags': 8, 'infl': 8},
    'zipf': {},
    'colloc': {'content': 6, 'function': 4},
    'family': {'members': 8},
    'oewn': {'senses': 5, 'examples': 2, 'domains': 4, 'antonyms': 4},
    'cmudict': {'readings': 3},
    'polarity': {},
}

# V11.59：引用条目（`[n]` 那个东西）的两个上限。
# ⚠️ 这两个数以前是写在 `_build_citations` 里的局部变量，**砍掉了多少一个字都不说** ——
#    实测（`tests/measure_citation_truncation.py`，300 个关系最多的词）：
#    能引用 195,665 条，实际只给 **5,858** 条，**真截断 97.0%**，300/300 个词全被截，
#    **93.7% 的词至少有一个关系类型一条都没进** citations。
# ⚠️ 而且「每类 5 条」取的是 **`relation_type` 的字母序**前 5 条
#    （`query_word_info` 的 `SELECT * FROM relations WHERE word = ?` 没有 `ORDER BY`，
#    实测走 `idx_relations_word_type(word, relation_type)`）——
#    `antonym` 永远第一、`derivation` 永远第二、`synonym` 永远最后，与信息量无关。
#    **这不是要改顺序（改顺序是另一个决定），是要把它说出来。**
CITATION_CAP_PER_TYPE = 5
CITATION_CAP_TOTAL = 20

# 小库查询模块：能 import 就用，不能就用 None 并**如实报缺失**（不许静默降级）。
try:
    import zipf as _zipf_q
except Exception as _e:                                   # pragma: no cover
    _zipf_q = None
try:
    import ecdict as _ecdict_q
except Exception as _e:                                   # pragma: no cover
    _ecdict_q = None
try:
    import collocation as _collocation_q
except Exception as _e:                                   # pragma: no cover
    _collocation_q = None
try:
    import polarity as _polarity_q
except Exception as _e:                                   # pragma: no cover
    _polarity_q = None
try:
    import oewn as _oewn_q
except Exception as _e:                                   # pragma: no cover
    _oewn_q = None
try:
    import us_pron as _us_pron_q
except Exception as _e:                                   # pragma: no cover
    _us_pron_q = None
try:
    import word_family as _word_family_q
except Exception as _e:                                   # pragma: no cover
    _word_family_q = None


def _compile_question_patterns(question_types):
    """把问题类型关键词表编译成 `[(类型, 关键词, 已编译正则)]` 与「兜底记录」两样。

    V11.61 抽成模块级函数，理由是**可测**：守卫 `check_question_type.py` §3 要喂一条
    非法正则进去，验证「不进 `re.search` 就 500，而是退回 `re.escape` 并记下来」。
    原先这段写在 `__init__` 里，守卫只能自己手动模拟一遍 —— 那等于没测真实路径（铁律 6）。

    顺序 = 「类型在 dict 里的先后」→「类型内关键词的先后」，
    `detect_question_type` 在匹配跨度相同时靠这个顺序稳定择一。

    Args:
        question_types: `{类型: [关键词/正则, ...]}`

    Returns:
        (patterns, fallback)
        patterns: `[(类型, 关键词, compiled), ...]`
        fallback: `[(类型, 关键词, 错误原因), ...]` —— 编译失败而退回字面匹配的那些，
                  **必须能被读到**（不许静默：以前直接扔进 `re.search` 就是一次提问一个 500）
    """
    patterns = []
    fallback = []
    for q_type, kws in question_types.items():
        for kw in kws:
            try:
                pat = re.compile(kw)
            except re.error as e:
                pat = re.compile(re.escape(kw))
                fallback.append((q_type, kw, str(e)))
            patterns.append((q_type, kw, pat))
    return patterns, fallback


class AIHelper:
    """AI 智能问答助手。

    V11.78 起它分成**两半**，这条边界是「无 AI 也能用」的关键：

        查库那一半（extract_keywords / query_word_info / build_context / ...）
            —— 不依赖任何模型，`mode=off` 时照常工作
        AI 那一半（`_chat` -> Provider.chat）
            —— 唯一出网点；`mode=off` 时根本没有后端可调

    所以「AI 不可用」不再是 `AI_HELPER is None`（那表示模块没导入），
    而是 `helper.ai_available() == False`。
    """

    def __init__(self, api_key=None, db_path=None, model=None,
                 ollama_base=None, variant_rules_path=None,
                 extra_db=None, config=None, chain=None):
        """
        初始化 AI 助手（V11.6：后端 Ollama + 引用来源 + 构词法 + 严格只基于库内数据作答
        V11.49：额外接入 6 个小库 + 词族库
        V11.78：出网改走 Provider 降级链，`config` / `chain` 由 web_api 传入）

        Args:
            api_key: 已废弃，保留仅为兼容旧调用（本机 Ollama 无需鉴权）
            db_path: SQLite 数据库路径（主库）
            model: 本地模型名；**仅在不传 `config` 时生效**（旧调用方式）
            ollama_base: 本机 Ollama 地址；**仅在不传 `config` 时生效**（旧调用方式）
            variant_rules_path: 形态变化规则文件路径（morpheme_variant_rules.json）
            extra_db: V11.49 补充库路径覆盖表，键取自 `EXTRA_SOURCE_ORDER`
                      （`'ecdict' / 'zipf' / 'colloc' / 'family' / 'oewn' /
                        'cmudict' / 'polarity'`），值为路径；
                      **`None` 或 `'off'` 表示关闭该来源**。
                      不传（或某个键不传）= 沿用各查询模块自己已配好的路径。
                      `web_api.main()` 会把 `--xxx-db off` 解析成 `None` 传进来，
                      这样「关掉某个库」在主接口和 AI 上下文里是**同一个开关**。
            config: `ai.config.AIConfig`（四态模式 + 在线配置）。传了它就不再理
                    `model` / `ollama_base` —— 那两条是旧调用方式的兼容入口。
            chain: 直接给一条 Provider 链（守卫注入假后端时用，优先级最高）。

        用法（旧）：
            1) ollama serve        # 启动 Ollama
            2) ollama pull qwen2.5  # 拉取模型（首次）
        用法（新）：由 `web_api.main()` 读 `ai.json` + 命令行后传 `config=`。
        """
        self.api_key = api_key
        self.db_path = db_path

        # ---------------------------------------------------------------
        # 出网：唯一一条链
        # ---------------------------------------------------------------
        # `config` 一定有值：旧调用（model/ollama_base）在这里被翻译成一份
        # 「只要本地」的配置。**不能让 self.config 是 None** —— 否则
        # `resolution()` 只能拿一个 mode=off 的假配置去算「降级了吗」，
        # 于是「local 明明可用」也会被报成 degraded（实测第一版就是 True）。
        self.config = config if config is not None else self._legacy_config(model, ollama_base)
        self.chain = list(chain) if chain else build_chain(self.config)
        self._resolution = None          # 上次解析结果（懒算，避免构造时打网络）
        self._last_route = None          # 上一次真的把请求送出去的后端名（审计用）
        # `model` / `ollama_base` 保留成**配置快照**（旧代码与旧守卫要读）：
        # 它们表达「配的是什么」，不表达「这次实际用了谁」—— 后者是 `active_model`。
        local = next((p for p in self.chain if p.name == 'local'), None)
        self.ollama_base = (local.base_url if local else (ollama_base or '')) or ''
        self.model = (self.config.online_model
                      if self.config.mode == 'online' and self.config.online_model
                      else self.config.local_model)

        # V11.49：补充库路径覆盖表（**不是**库路径的第二份拷贝 ——
        # 真正的默认值仍在各查询模块里，这里只收 `main()` 解析出来的覆盖值）
        self.extra_db = dict(extra_db) if extra_db else {}

        # 常见英语单词模式（用于从问题中提取单词）
        self.word_pattern = re.compile(r'\b[a-zA-Z][a-zA-Z\-]{1,30}\b')

        # 问题类型关键词
        # V11.61：这几条是**正则**，不是子串（`给我.*句` 要的是「给我…句」这个顺序关系）。
        # 以前 detect_question_type 用 `kw in question` 子串匹配，于是这 4 条
        # （`讲一下.*故事` / `给我.*故事` / `给我.*句` / `什么意思.*上下文`）
        # **只有把 `.*` 三个字符原样打进问题才命中** —— 意图覆盖为 0。
        # 现在改成 `re.search`，它们是真的正则；判据也一并换成「匹配跨度最长者胜」。
        #
        # V11.74：补掉两个英文覆盖洞（`what does take mean` / `what are the
        # derivatives of take` 以前一个关键词都不命中，落到 general）。
        # **两条都不是裸词，也不许改成裸词** —— 判据是「跨度最长者胜」，而英文
        # 关键词本身可能就是用户要查的词：
        #   · 加裸 `mean` → `mean 的同义词有哪些`（同义词 跨度 3）输给 `mean`(4)，
        #     变成 definition；实测抢走 6 条探针。
        #   · 加裸 `derivative` → `derivative 的意思是什么`（意思 跨度 2）同样被抢；
        #     实测抢走 5 条。`deriv` 也一样（4 条）。
        # 所以写成**结构**：
        #   · `does .+ mean[^\w]*$` —— 有 `does`、有中间成分、**且 mean 收尾**。
        #     `$` 是量出来的：无锚定 `does .* mean` 会把
        #     `what does the word take mean in this sentence` 判成 definition
        #     （跨度 23 > `in this sentence` 的 16），把 wsd 的那类提问吃掉。
        #   · `derivatives? of` —— 「derivative(s) of X」这个结构。
        # 量测与判据见 `tests/measure_question_type_gaps.py`。
        #
        # V11.75：同样方式补掉剩下三个洞（守卫 §7.1 / §7.4 里钉着的那两个，
        # 以及本版量出来的第三个英文说法）。**还是没有一条裸词**：
        #   · `来自(?!\s*的)` / `借自(?!\s*的)` —— 收「这个词来自哪里」「这个词借自哪里」。
        #     裸 `来自` 跨度 2，与 `意思`(2) 持平，按表内先后 etymology 在 definition
        #     之前 → `来自 的意思是什么` 会被判成 etymology（实测抢 1 条探针）。
        #     负向预查 `(?!\s*的)` 把「X 的…」这种**话题在前**的形状排除掉：
        #     那种提问里 X 是被查的词，不是意图。
        #   · `mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)` ——
        #     中英混写（`what does take mean 在这个上下文里`）。把英文 `mean` 与中文
        #     上下文词**绑在一起**，所以 `用 take 在这个上下文里造个句子` 完全不受影响
        #     （裸加 `在这个上下文里` 会把这条从 example 抢成 wsd，实测 1 条翻面）。
        #   · `(?:mean|meaning)\s+in this context` —— 英文侧，同理绑 `mean`。
        # 量测见 `tests/measure_question_type_gaps2.py`（三节，54 条语料 / 9 条探针）。
        #   · 同族措辞 `怎么来的` / `起源于` / `借用自` / `借来的` / `借词` / `\bcomes? from`：
        #     同一个「词源」意图的变体，本版一并收（量过：0 翻面 / 0 抢探针）。
        #     ⚠️ 最后那条第一版写成 `come from`，量的时候发现 `this word comes from where`
        #     仍是 general —— `come from` **不是** `comes from` 的子串（V11.74 的
        #     `derive` vs `derivatives` 是同一个毛病）。`\b` 是为了不把 `becomes from` 算进来。
        # V11.87：把守卫 §7 里**钉了两版**的最后三个缺口修掉。做法与前两版一致：
        # 只收结构，且结构必须先量出来（`tests/measure_question_type_gaps3.py`，
        # 四节：基线 / 候选对比 / 定选 / 反向约束）。
        #   · `(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来`
        #     —— 收「X 是从哪来的」。**关键是开头那个主语约束**：不带它时
        #     `这个例句是从哪来的` 会被判成 etymology（量出来唯一一条洞外翻面），
        #     而例句的来历不是词源。主语限定为「拉丁词 / 词 / 说法 / 字」之后
        #     洞外翻面 0 条；顺带收下 `这个词从何而来`（`(?:而)?`）。
        #   · `在上下文里(?:指|表示|是)` —— 收「在上下文里指什么」。裸词
        #     `在上下文里` 量出来会压坏 `用 take 在上下文里造个句子`（example→wsd），
        #     所以必须跟「指/表示/是」绑在一起。
        #   · `\bmean\s+here\b` —— 收 `what does take mean here`。裸 `here` 会抢走
        #     `here 的意思是什么` 与 `here 的同义词有哪些`（`here` 本身是英语词，
        #     与 V11.74 的裸 `mean` 同一类错误），所以只收 `mean + here` 这个结构。
        self.question_types = {
            'etymology_story': ['词源故事', '词源的故事', '故事', '讲一下.*故事', '给我.*故事', 'story', 'etymology story'],
            'morphology': ['构词法', '构词', '词根词缀', '词根', '词缀', '前缀', '后缀', 'morphology', 'word formation', 'prefix', 'suffix', 'root'],
            'difference': ['区别', '不同', '差异', 'difference', 'distinguish', 'compare'],
            'example': ['例句', '造句', '例子', '句子', 'example', 'sentence', 'make a sentence', 'examples of'],
            'wsd': ['词义消歧', '歧义', '多个意思', '不同含义', '几种意思', '哪个意思', '(?:什么意思.*上下文|上下文.*什么意思)', '在这句话里', '在这个句子', 'word sense', 'disambiguation', 'wsd', 'which meaning', 'in this sentence', r'mean\s*[^\w]{0,3}(?:在这个上下文里|在这句话里|在这个句子里)', r'(?:mean|meaning)\s+in this context', r'在上下文里(?:指|表示|是)', r'\bmean\s+here\b'],
            'usage': ['用法', '怎么用', '使用', 'usage', 'how to use'],
            'etymology': ['词源', '来源', '由来', 'etymology', 'origin', 'history', r'来自(?!\s*的)', r'借自(?!\s*的)', '怎么来的', '起源于', '借用自', '借来的', '借词', r'\bcomes? from', r'(?:\b[a-z]{2,}|词|说法|字)\s*是?从(?:哪|何)(?:儿|里)?(?:而)?来'],
            'synonym': ['同义词', '近义词', 'synonym', 'similar'],
            'antonym': ['反义词', 'antonym', 'opposite'],
            'derivation': ['派生词', '衍生', 'derivation', 'derive', r'derivatives? of'],
            'definition': ['意思', '定义', '解释', '什么意思', 'meaning', 'definition', r'does .+ mean[^\w]*$'],
            'memory': ['怎么记', '记忆', 'memory', 'remember', 'memorize'],
        }

        # V11.61：预编译。**这是唯一一份匹配用的实现** —— detect_question_type 只用它。
        # 编译失败不许静默：退回 re.escape 并记进 question_pattern_fallback，守卫会读它。
        self._question_patterns, self.question_pattern_fallback = \
            _compile_question_patterns(self.question_types)

        # 加载形态变化规则（分类槽）
        self.variant_rules = None
        self.variant_rules_path = variant_rules_path
        if variant_rules_path:
            self.load_variant_rules(variant_rules_path)

    # ==================================================================
    # V11.78：AI 能力层 —— 出网只有这一个出口
    # ==================================================================
    @staticmethod
    def _legacy_config(model, ollama_base):
        """把旧调用（`model=` / `ollama_base=`）翻译成一份配置。

        旧调用在仓库里还有守卫与 `__main__` 在用，**不许把它们改坏** ——
        所以这里是「只配本地」，而不是硬塞一个 auto（auto 会去探在线，
        构造时就可能打网络，而旧调用者从未预期这一点）。
        """
        from ai import AIConfig
        cfg = AIConfig(mode='local')
        if model:
            cfg.local_model = model
        if ollama_base:
            cfg.local_base = ollama_base.rstrip('/')
        return cfg

    def reconfigure(self, config):
        """换一套配置（`/api/ai/config` POST 之后调）。**不重启服务**。

        Returns:
            self（方便链式写法）
        """
        self.config = config
        self.chain = build_chain(config)
        self._resolution = None
        self._last_route = None
        reset_probe_cache()                 # 配置变了，旧探活结果立刻作废
        local = next((p for p in self.chain if p.name == 'local'), None)
        self.ollama_base = (local.base_url if local else '') or ''
        self.model = (config.online_model if config.mode == 'online' and config.online_model
                      else config.local_model)
        return self

    def resolution(self, refresh=False):
        """当前「谁在用」——探活结果（10s 缓存，`refresh=True` 强制重探）。

        Returns:
            ai.providers.Resolution
        """
        if self._resolution is None or refresh:
            cfg = self.config
            if cfg is None:                 # 显式 chain 且没给 config（守卫场景）
                from ai import AIConfig
                cfg = AIConfig(mode='off')
            self._resolution = resolve_chain(cfg, use_cache=not refresh,
                                            chain=self.chain)
        return self._resolution

    def ai_available(self, refresh=False):
        """有没有**真的能用**的 AI 后端（`off` / 全部探活失败都算没有）。"""
        return self.resolution(refresh).enabled

    @property
    def active_provider(self):
        return self.resolution().active

    @property
    def active_model(self):
        """这次实际会用的模型名（降级到在线时**不是**本地模型名）。

        `off` 时返回 **None** —— 没有后端就没有模型。回退到 `self.model`
        会让状态接口在无 AI 模式下报出一个「正在用 qwen2.5」的假信号
        （实测第一版就是这么错的）。
        """
        res = self.resolution()
        if res.active.name == OffProvider.name:
            return None
        return res.active.model or None

    def ai_block(self, refresh=False):
        """给响应体用的 `ai` 字段 —— 让「用没用 AI」在 JSON 里看得见。

        ⚠️ 不含 key、不含对象（只有字符串和布尔），可以直接 `jsonify`。
        """
        res = self.resolution(refresh=refresh)
        return {
            'mode': res.mode,
            'active': res.active.name,
            'enabled': res.enabled,
            'model': self.active_model,
            'degraded': res.degraded,
            'reason': res.reason,
        }

    def _chat(self, messages, temperature=0.3, max_tokens=2000,
              timeout=None, keep_alive=None):
        """沿降级链请求，返回文本。**全部失败才抛** `ProviderError`。

        这是本文件**唯一**的出网点（V11.78 之前有三处，各自拼 URL）。
        沿链重试而不是只打第一个：`local` 挂了的时候，配了在线就该用在线 ——
        这正是「降级链」要的东西。`off` 是终点，遇到它立刻停（没有第 4 个可选）。
        """
        errors = []
        for provider in self.chain:
            if provider.name == OffProvider.name:
                break
            try:
                text = provider.chat(messages, temperature=temperature,
                                     max_tokens=max_tokens, timeout=timeout,
                                     keep_alive=keep_alive)
                self._last_route = provider.name
                return text
            except ProviderError as e:
                errors.append(e)
                continue
        if errors:
            last = errors[-1]
            raise ProviderError(last.reason,
                                '；'.join(e.message for e in errors if e.message),
                                provider=last.provider, status=last.status)
        raise ProviderError(REASON_OFF, '当前为无 AI 模式（未启用任何模型后端）',
                            provider='off')

    # ---------------------------------------------------------------- 错误文案
    def _error_text(self, err, action='chat'):
        """把 `ProviderError` 翻成**旧版一模一样的 ⚠️ 文案**。

        为什么要保持文案：前端与用户已经认识这几句（「无法连接 Ollama 服务」
        「请确认已启动 ollama serve」），换措辞等于让已有的排查经验失效。
        但**不许**再用「英文原文冒充译文」那种降级 —— 那从 V11.19 起就禁了。
        """
        where = err.provider or ''
        is_local = where == 'local' or (not where and self.ollama_base)
        base = self.ollama_base if is_local else (getattr(self.active_provider, 'base_url', '') or '')
        model = self.model
        if err.reason == REASON_OFF:
            return ('⚠️ 当前为**无 AI 模式**：未启用任何模型后端。'
                    '词典查询、单词本、背单词等功能不受影响。')
        if err.reason == 'no-requests':
            return '⚠️ 未安装 requests 库，请运行 pip install requests'
        if err.reason == 'not-configured':
            return '⚠️ %s' % err.message
        if err.reason == 'unreachable':
            if is_local:
                return (f"⚠️ 无法连接 Ollama 服务（{base}）。\n"
                        f"   请确认 Ollama 已启动：`ollama serve`\n"
                        f"   并执行：`ollama pull {model}`")
            return f'⚠️ 无法连接在线模型服务（{base}）：{err.message}'
        if err.reason == 'timeout':
            if action == 'translate':
                return (f'⚠️ 翻译超时（超过 {TRANSLATE_TIMEOUT}s，模型 {model}）。'
                        f'首次翻译需要把模型加载进显存，稍等片刻后重试即可。')
            if is_local:
                return f'⚠️ Ollama 调用超时（{model}），请稍后重试或换用更小的模型'
            return f'⚠️ 在线模型调用超时（{model}）'
        if err.reason == 'auth':
            return f'⚠️ {err.message}'
        if err.reason == 'empty':
            return '⚠️ %s' % err.message
        if err.reason == 'http':
            if action == 'translate':
                return '⚠️ 翻译调用失败（%s）' % err.message
            return '⚠️ %s' % err.message
        return '⚠️ AI 调用出错：%s' % err.message

    def set_api_key(self, api_key):
        """设置 API Key"""
        self.api_key = api_key

    def set_db_path(self, db_path):
        """设置数据库路径"""
        self.db_path = db_path

    def load_variant_rules(self, rules_path):
        """
        加载形态变化规则（分类槽）

        V11.16 修复：这里曾经是「服务启动即崩」的案发现场 ——
        两处 print 都带 emoji，在输出被重定向（stdout=cp1252）时会抛
        UnicodeEncodeError；**except 分支自己也 print emoji**，第一次报错被
        捕获后处理器立刻二次抛出，完全没有降级路径，异常最终杀掉整个服务。
        现在两处都改用 safe_print()，保证「无论输出编码如何都能降级」：
        规则加载失败只会让 self.variant_rules = None（构词法分析退化为
        仅使用数据库数据），绝不会中断服务启动。

        Args:
            rules_path: 规则文件路径
        """
        try:
            with open(rules_path, 'r', encoding='utf-8') as f:
                self.variant_rules = json.load(f)
            self.variant_rules_path = rules_path
            # 统计规则数量
            total_variants = 0
            for cat_name, cat in self.variant_rules.get('categories', {}).items():
                for rule_name, rule in cat.get('rules', {}).items():
                    total_variants += len(rule.get('variants', {}))
            safe_print(f"✅ 已加载形态变化规则：{total_variants} 个分类槽")
        except Exception as e:
            safe_print(f"⚠️ 加载形态变化规则失败：{e}")
            self.variant_rules = None

    def identify_morphology_slots(self, word):
        """
        识别单词属于哪些分类槽

        Args:
            word: 单词

        Returns:
            list: 匹配的分类槽列表，每个元素包含：
                - category: 大类（prefix_assimilation / suffix_assimilation）
                - rule_group: 规则组（如 R01）
                - standard_form: 标准形式（如 in-）
                - variant: 变体形式（如 im-）
                - sub_rule: 子规则ID（如 R01c）
                - condition: 触发条件
                - examples: 例词
        """
        if not self.variant_rules:
            return []

        word_lower = word.lower()
        matched_slots = []

        for cat_name, cat in self.variant_rules.get('categories', {}).items():
            for rule_name, rule in cat.get('rules', {}).items():
                standard_form = rule.get('standard_form', '')
                rule_group = rule.get('rule_group', '')
                language = rule.get('language', '')
                rule_type = rule.get('type', '')

                for variant_form, variant_info in rule.get('variants', {}).items():
                    # 检查单词是否以这个变体开头（前缀）或结尾（后缀）
                    if rule_type == 'prefix':
                        if word_lower.startswith(variant_form.rstrip('-')):
                            matched_slots.append({
                                'category': cat_name,
                                'rule_group': rule_group,
                                'standard_form': standard_form,
                                'variant': variant_form,
                                'sub_rule': variant_info.get('sub_rule', ''),
                                'condition': variant_info.get('condition', ''),
                                'examples': variant_info.get('examples', []),
                                'language': language,
                                'type': rule_type,
                            })
                    elif rule_type == 'suffix':
                        if word_lower.endswith(variant_form.lstrip('-')):
                            matched_slots.append({
                                'category': cat_name,
                                'rule_group': rule_group,
                                'standard_form': standard_form,
                                'variant': variant_form,
                                'sub_rule': variant_info.get('sub_rule', ''),
                                'condition': variant_info.get('condition', ''),
                                'examples': variant_info.get('examples', []),
                                'language': language,
                                'type': rule_type,
                            })

        return matched_slots

    def query_same_slot_words(self, slot, max_words=20):
        """
        查询同分类槽的其他单词（从数据库中查询）

        Args:
            slot: 分类槽信息
            max_words: 最多返回多少个单词

        Returns:
            list: 同分类槽的单词列表
        """
        conn = self.get_db_connection()
        if not conn:
            return slot.get('examples', [])[:max_words]

        try:
            cursor = conn.cursor()
            variant = slot.get('variant', '').rstrip('-').lstrip('-')
            slot_type = slot.get('type', 'prefix')

            if slot_type == 'prefix':
                # 查询以这个变体开头的单词（V11.84：走区间扫描，索引可用）
                words = prefix_search.query_prefix(conn, variant, max_words)
            else:
                # 查询以这个变体结尾的单词 —— **只能 LIKE**：没有倒排索引，
                # 后缀匹配天生是 SCAN（`LIMIT` 会让它在常见后缀上提前收工）。
                cursor.execute(
                    'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?',
                    ('%' + variant, max_words)
                )
                words = [row[0] for row in cursor.fetchall() if row and row[0]]

            conn.close()
            # 如果数据库中没有，使用规则中的例词
            if not words:
                words = slot.get('examples', [])
            return words[:max_words]
        except Exception as e:
            conn.close()
            return slot.get('examples', [])[:max_words]

    def analyze_morphology(self, word):
        """
        基于分类槽的构词法分析（核心功能）

        输入一个单词，基于100多个分类槽规则，结合数据库数据，
        生成详细的构词法分析。

        V11.6 P0：本方法的 AI 提示词已改为复用 build_context，与 /api/ask
        **共用同一套 prompt**（含 V11.5 严格性总纲），因此：
          - 数据库没有的内容会直说「数据库中没有相关信息」
          - 禁止推测、禁止用通用知识补位
        在此之前它走的是一套独立的 Few Shot prompt，会编造词源
        （如 happy 来自古英语 heofodcwide / 拉丁语 felix）。

        Args:
            word: 单词

        Returns:
            dict: 分析结果
                - word: 单词
                - slots: 识别到的分类槽
                - word_info: 数据库中的单词信息
                - same_slot_words: 同分类槽的其他单词
                - analysis: AI生成的构词法分析（严格基于数据库）
                - query_time: 查询耗时
        """
        start_time = time.time()

        # 1. 查询数据库中的单词信息
        word_info = self.query_word_info(word)

        # 2. 识别分类槽
        slots = self.identify_morphology_slots(word)

        # 3. 查询同分类槽的其他单词
        same_slot_words = {}
        for slot in slots:
            slot_key = f"{slot['sub_rule']}_{slot['variant']}"
            same_slot_words[slot_key] = {
                'slot_info': slot,
                'words': self.query_same_slot_words(slot, max_words=15),
            }

        # 4. 构建提示词
        prompt = self._build_morphology_prompt(word, word_info, slots, same_slot_words)

        # 5. V11.78：没有可用 AI 时**不生成分析**，但分类槽与同槽词照常返回。
        #    这一段数据本来就是查库得到的（`identify_morphology_slots` /
        #    `query_same_slot_words`），不该被「AI 没开」一起带走 ——
        #    以前 `AI_HELPER is None` 就直接 400，等于把库里的东西也扣下了。
        self._last_route = None
        ai = self.ai_block()
        if not ai['enabled']:
            return {
                'word': word,
                'slots': slots,
                'word_info': word_info,
                'same_slot_words': same_slot_words,
                'analysis': None,
                'analysis_available': False,
                'query_time': round(time.time() - start_time, 2),
                'model': None,
                'ai': ai,
            }

        # 6. 调用AI生成分析
        analysis = self.call_qwen_api(prompt)
        if self._last_route:
            ai['active'] = self._last_route
            ai['model'] = self.active_model

        # 7. 返回结果
        return {
            'word': word,
            'slots': slots,
            'word_info': word_info,
            'same_slot_words': same_slot_words,
            'analysis': analysis,
            'analysis_available': not str(analysis).lstrip().startswith('⚠️'),
            'query_time': round(time.time() - start_time, 2),
            'model': ai['model'],
            'ai': ai,
        }

    # ------------------------------------------------------------------
    # V11.96：形态规则进 prompt —— /api/ask 与 /api/analyze_morphology 共用
    # ------------------------------------------------------------------

    def variant_slot_stats(self):
        """规则集的**实数**：`(规则组数, 分类槽数, 变体形式数)`。

        V11.96 实测（`rules/morpheme_variant_rules.json` v2.0）：
        **25 组 / 78 槽**（15 组前缀 + 10 组后缀）。
        （文件自己的 `stats.total_variant_forms` 写 103，那是把标准形式也数了一遍；
        按可匹配的「变体」数就是 78 —— 对外文案用 78，别混用两个口径。）
        文档与商店文案里曾经写的「800 多类形态规则」**没有实物支撑** —— 那句话要么是
        把 735 个语义/语域标签算了进去，要么是凭空放大，两种都不该留在对外文案里。
        这里给出唯一可对接的数，守卫 `check_morph_rules` §1 与文案对账。
        """
        groups = slots = variants = 0
        if not self.variant_rules:
            return 0, 0, 0
        for _cat_name, cat in (self.variant_rules.get('categories') or {}).items():
            for _rule_name, rule in (cat.get('rules') or {}).items():
                groups += 1
                variants += len(rule.get('variants') or {})
                slots += len(rule.get('variants') or {})
        return groups, slots, variants

    def _render_variant_slots(self, words, limit=5, max_words=2):
        """把命中的分类槽渲染成一段【形态变化规则】。**没有命中就返回 ''**。

        为什么必须带 caveat：`identify_morphology_slots` 是**裸拼写匹配**
        （`startswith` / `endswith`），实测有假阳性 —— `antibody` 会命中 `an-`（R05f）、
        `imagine` 会命中 `im-`（R01c）。把这种候选当成定论交给模型，比不给更糟。
        所以这里明确写「按拼写匹配、未做语义校验、与数据库冲突以数据库为准」。

        参数取小（2 个词 × 前 5 条）：一个词页最多十几条槽，全塞进去会把 prompt 冲稀。
        """
        if not self.variant_rules or not words:
            return ''
        groups, slots_total, _v = self.variant_slot_stats()
        lines = []
        for w in [x for x in words if x][:max_words]:
            try:
                slots = self.identify_morphology_slots(w)
            except Exception:                       # 规则文件坏了也不许拖垮问答
                continue
            if not slots:
                continue
            lines.append('## %s：命中 %d 条分类槽（列前 %d 条）'
                         % (w, len(slots), min(limit, len(slots))))
            for s in slots[:limit]:
                lines.append(
                    '- **%s**（标准形式 %s → 变体 %s）：类型 %s / 语言 %s / 规则组 %s'
                    % (s.get('sub_rule', ''), s.get('standard_form', ''), s.get('variant', ''),
                       s.get('type', ''), s.get('language', ''), s.get('rule_group', '')))
                if s.get('condition'):
                    lines.append('  - 触发条件：%s' % s['condition'])
                if s.get('examples'):
                    lines.append('  - 规则例词：%s' % '、'.join(s['examples'][:5]))
        if not lines:
            return ''
        return ('\n【形态变化规则】（本地规则集 `rules/morpheme_variant_rules.json`：'
                '%d 组 / %d 个分类槽）\n' % (groups, slots_total)
                + '\n'.join(lines)
                + '\n\n⚠️ 本节是**按拼写匹配**得到的候选（前缀/后缀同化），**未做语义校验** ——'
                  '例如 `antibody` 会字面命中 `an-`，而它其实来自 `anti- + body`。'
                  '与上面【单词数据】【相关关系】冲突时，**一律以上面的数据库数据为准**；'
                  '不要因为这里列了某条规则就断定该词一定由它构成。')

    def _build_morphology_prompt(self, word, word_info, slots, same_slot_words):
        """
        V11.6 P0：与 /api/ask 共用同一套严格性 prompt 与同一份数据库数据。

        背景：这个方法原先自己拼了一套**独立**的 prompt（构词法专家人设 + 约束1~6 +
        Few Shot 示例），完全没有包含 V11.5 的 DEEP_ANALYSIS_RULE_V115，
        导致 /api/analyze_morphology 仍在公开编造
        （如 "happy 来自古英语 heofodcwide"、"可追溯到拉丁语 felix"、"同分类槽 unhappyly"）。

        现在改为直接复用 build_context —— 也就是 /api/ask 用的那一个，从而自动获得：
          - V11.5 严格性总纲（禁止编造 / 禁止推测 / 禁止通用知识补位）
          - 构词法类型的系统提示
          - 完整的单词数据（释义 / 例句 / 关系 / 词素切分 / 词源 / 数据来源）
          - 【数据边界】/【关系边界】（V11.4）
          - 【重要提醒】+【请回答】
        再把构词法特有的「分类槽 / 同分类槽单词」插到【请回答】之前。

        Args:
            word: 单词
            word_info: 数据库中的单词信息
            slots: 识别到的分类槽
            same_slot_words: 同分类槽的其他单词

        Returns:
            str: 构建好的提示词
        """
        # 问题里必须含"构词法"，才能命中 detect_question_type 的 morphology 分支
        question = f"请分析 {word} 的构词法，基于数据库数据分析它的构词结构、词根词缀与词素切分。"

        # 与 /api/ask 完全相同的上下文
        context = self.build_context(question, [word], [word_info] if word_info else [])

        # 构词法特有的数据（build_context 不覆盖这部分）
        extra = ["\n【构词法专有数据 - 分类槽】"]
        if slots:
            extra.append("## 📐 识别到的分类槽（形态变化规则）：\n")
            for i, slot in enumerate(slots, 1):
                extra.append(f"{i}. **{slot['sub_rule']}** - {slot['variant']}（标准形式：{slot['standard_form']}）")
                extra.append(f"   - 类型：{slot['type']}，语言：{slot['language']}")
                extra.append(f"   - 规则组：{slot['rule_group']}")
                extra.append(f"   - 触发条件：{slot['condition']}")
                if slot.get('examples'):
                    extra.append(f"   - 规则中的例词：{', '.join(slot['examples'][:5])}")
                extra.append("")
        else:
            # V11.96：原话是「数据库中没有相关分类槽数据」，**这是误导** ——
            # 真实情况是「规则集里没有能按拼写匹配到这个词的槽」，与数据库有没有
            # 该词的构词数据是两件事（例如 biology 有 bi-/-logy 的词典关系，但不在规则集里）。
            _g, _s, _v = self.variant_slot_stats()
            extra.append("规则集（%d 组 / %d 个分类槽）里没有能**按拼写**匹配到这个词的槽。"
                         "这只是说规则集未命中，**不等于数据库里没有该词的构词信息** —— "
                         "构词信息请看上面的【单词数据】【相关关系】。\n" % (_g, _s))

        if same_slot_words:
            extra.append("## 🔗 同分类槽的其他单词（从数据库查询）：\n")
            for slot_key, slot_data in same_slot_words.items():
                slot_info = slot_data['slot_info']
                words = slot_data['words']
                if words:
                    extra.append(f"- **{slot_info['sub_rule']}** ({slot_info['variant']}): {', '.join(words[:10])}")
            extra.append("")

        # 插到【请回答】之前，保证收尾指令仍在最后
        marker = '\n【请回答】'
        if marker in context:
            head, tail = context.split(marker, 1)
            return head + '\n'.join(extra) + marker + tail
        return context + '\n'.join(extra)


    def extract_keywords(self, question):
        """
        从用户问题中提取英语单词关键词

        Args:
            question: 用户问题（中英文混合）

        Returns:
            list: 提取到的单词列表
        """
        # 提取所有英语单词
        words = self.word_pattern.findall(question)

        # 过滤掉常见的无意义单词
        stop_words = {
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
            'could', 'should', 'may', 'might', 'can', 'shall', 'to', 'of',
            'in', 'for', 'on', 'with', 'at', 'by', 'from', 'as', 'into',
            'through', 'during', 'before', 'after', 'above', 'below',
            'between', 'out', 'off', 'over', 'under', 'again', 'further',
            'then', 'once', 'and', 'but', 'or', 'nor', 'not', 'so', 'yet',
            'both', 'either', 'neither', 'each', 'every', 'all', 'any',
            'few', 'more', 'most', 'other', 'some', 'such', 'no', 'only',
            'own', 'same', 'than', 'too', 'very', 'just', 'also', 'about',
            'what', 'which', 'who', 'whom', 'this', 'that', 'these', 'those',
            'i', 'me', 'my', 'we', 'our', 'you', 'your', 'he', 'him', 'his',
            'she', 'her', 'it', 'its', 'they', 'them', 'their',
            'how', 'why', 'when', 'where', 'if', 'because', 'although',
        }

        # 去重并过滤
        keywords = []
        seen = set()
        for word in words:
            word_lower = word.lower()
            if word_lower not in stop_words and word_lower not in seen:
                keywords.append(word_lower)
                seen.add(word_lower)

        return keywords

    def detect_question_type(self, question):
        """检测问题类型。

        V11.61 改了两件事（都是「配置看起来在路由、其实已死」的收口）：

        1. **匹配方式从子串改成正则**（`re.search`）。配置里本来就有 4 条是正则
           （`讲一下.*故事` / `给我.*故事` / `给我.*句` / `什么意思.*上下文`），
           在子串匹配下它们**只有把 `.*` 三个字符原样打进问题才命中** ——
           真实提问里概率为 0，等于「意图覆盖为 0」。现在它们是真的正则。
           其余 76 条不含正则元字符，`re.search` 与子串等价，行为不变。

        2. **判据从「第一个命中胜出」改成「匹配跨度最长者胜」**。以前是
           `for q_type: for kw: if kw in q: return` —— 谁在 dict 里靠前谁赢，
           于是 `story`(etymology_story，第 1 类) 会抢走 `history`(etymology，第 7 类)，
           `sentence`(example) 会抢走 `in this sentence`(wsd)，
           `不同`(difference) 会抢走 `不同含义`(wsd)。现在按**匹配到的字符跨度**
           比较（越长 = 覆盖越多原文 = 越具体），跨度相同才按表里的先后稳定择一。

        实测（`tests/measure_question_type.py`）：24 条无争议样本的错判
        **7 → 1**；前端内置 5 条文案的路由结果 **0 变化**。

        Args:
            question: 用户问题

        Returns:
            str: 问题类型（`self.question_types` 的键，或 `'general'`）
        """
        question_lower = question.lower()
        best_type = None
        best_span = -1
        for q_type, _kw, pattern in self._question_patterns:
            m = pattern.search(question_lower)
            if not m:
                continue
            span = m.end() - m.start()
            if span > best_span:          # 严格大于 → 跨度平局时保留先出现的那条
                best_span = span
                best_type = q_type
        return best_type or 'general'

    def get_db_connection(self):
        """获取数据库连接（V11.76：只读；走 db_guard 的唯一出口）"""
        if not self.db_path:
            return None
        return db_guard.connect_ro(self.db_path)

    def query_word_info(self, word):
        """
        查询单个单词的详细信息（V11.0 schema：多源联合存储）

        words 表：每个 source 一行（word, source, pos_list, definitions, examples,
                                  etymology_text, etymology_detail, morphemes, ...）
        relations 表：单行存跨源关系 (word, target, relation_type, sources=JSON[], refs=JSON[])

        Returns:
            dict: 单词信息
                - metadata: 合并后的多源元数据（含 morphemes_by_source /
                          etymology_detail_by_source；兼容旧字段 etymology/pos/phonetics）
                - relations: {rel_type: [{target, source, slot, ref}, ...]}
        """
        conn = self.get_db_connection()
        if not conn:
            return None

        try:
            cursor = conn.cursor()

            # V11.0 schema: words 表每个 source 一行，合并多源 metadata
            cursor.execute('SELECT * FROM words WHERE word = ?', (word,))
            rows = cursor.fetchall()

            metadata = {
                'word': word,
                'sources': [],
                'pos_list': [],
                'definitions': [],
                'examples': [],
                'etymology_text': '',
                'phonetics': [],
                'morphemes_by_source': {},       # {source: [{form, type}, ...]}
                'etymology_detail_by_source': {},  # {source: {nmorph, prs_signature, ...}}
            }
            for row in rows:
                r = dict(row)
                src = r.get('source') or ''
                if src and src not in metadata['sources']:
                    metadata['sources'].append(src)

                # pos_list
                try:
                    pos_raw = r.get('pos_list')
                    pos = json.loads(pos_raw) if pos_raw else []
                    for p in pos:
                        if p and p not in metadata['pos_list']:
                            metadata['pos_list'].append(p)
                except (json.JSONDecodeError, TypeError):
                    pass

                # definitions
                try:
                    defs_raw = r.get('definitions')
                    defs = json.loads(defs_raw) if defs_raw else []
                    for d in defs:
                        if d and d not in metadata['definitions']:
                            metadata['definitions'].append(d)
                except (json.JSONDecodeError, TypeError):
                    pass

                # examples
                try:
                    exs_raw = r.get('examples')
                    exs = json.loads(exs_raw) if exs_raw else []
                    for e in exs:
                        if e and e not in metadata['examples']:
                            metadata['examples'].append(e)
                except (json.JSONDecodeError, TypeError):
                    pass

                # phonetics（V11.0 schema 列名 pronunciation）
                pron = (r.get('pronunciation') or '').strip()
                if pron and pron not in metadata['phonetics']:
                    metadata['phonetics'].append(pron)

                # etymology_text（取第一个非空）
                if r.get('etymology_text') and not metadata['etymology_text']:
                    metadata['etymology_text'] = r['etymology_text']

                # morphemes（按 source 分组）
                try:
                    morphs_raw = r.get('morphemes')
                    morphs = json.loads(morphs_raw) if morphs_raw else []
                    if morphs and src:
                        metadata['morphemes_by_source'][src] = morphs
                except (json.JSONDecodeError, TypeError):
                    pass

                # etymology_detail（按 source 分组，含 morpholex 的 nmorph/prs_signature）
                try:
                    ed_raw = r.get('etymology_detail')
                    ed = json.loads(ed_raw) if ed_raw else {}
                    if ed and src:
                        metadata['etymology_detail_by_source'][src] = ed
                except (json.JSONDecodeError, TypeError):
                    pass

            # 兼容旧字段名（build_context 仍读 pos / phonetics / etymology）
            metadata['pos'] = metadata['pos_list']
            metadata['etymology'] = metadata['etymology_text']

            # V11.0 schema: relations 表用 sources/refs JSON 数组
            cursor.execute('SELECT * FROM relations WHERE word = ?', (word,))
            relation_rows = cursor.fetchall()

            relations_by_type = defaultdict(list)
            for row in relation_rows:
                rel = dict(row)
                rel_type = rel.get('relation_type', 'unknown')
                target = rel.get('target', '')
                # sources 是 JSON 数组
                try:
                    sources_raw = rel.get('sources')
                    sources_list = json.loads(sources_raw) if sources_raw else []
                except (json.JSONDecodeError, TypeError):
                    sources_list = []
                # refs 是按 sources 顺序对应的 ref 列表
                try:
                    refs_raw = rel.get('refs')
                    refs_list = json.loads(refs_raw) if refs_raw else []
                except (json.JSONDecodeError, TypeError):
                    refs_list = []

                if not sources_list:
                    sources_list = ['未知']
                for i, src in enumerate(sources_list):
                    ref = refs_list[i] if i < len(refs_list) else {}
                    relations_by_type[rel_type].append({
                        'target': target,
                        'source': src,
                        'slot': f"{src} / {rel_type}",   # V11.0 关系表无大/子类，用源+类型
                        'ref': ref,
                    })

            conn.close()

            return {
                'word': word,
                'metadata': metadata,
                'relations': dict(relations_by_type),
            }
        except Exception as e:
            try:
                conn.close()
            except Exception:
                pass
            return {'word': word, 'error': str(e)}

    # ---------------------------------------------------------------- V11.49
    def extra_path(self, key):
        """取某个补充库的路径；**关闭**（`OFF` / `None` / `False`）一律返回 None。

        V11.72：判据换成 `db_switch.is_closed()` —— 以前这里是全项目**第四处**
        自己写 `v == 'off'` 的地方（铁律 1：`off` 只许在唯一实现里认一次）。
        """
        v = self.extra_db.get(key, None)
        return None if db_switch.is_closed(v) else v

    def extra_source_enabled(self, key):
        """这个来源这次要不要查。三道关：模块导入成功 / 没被显式关掉 / 库就绪。"""
        mod = {
            'ecdict': _ecdict_q, 'zipf': _zipf_q, 'colloc': _collocation_q,
            'family': _word_family_q, 'oewn': _oewn_q,
            'cmudict': _us_pron_q, 'polarity': _polarity_q,
        }.get(key)
        if mod is None:
            return False
        # 只有显式传了 `off`/None 才关；没传就沿用模块自己的配置
        if key in self.extra_db and self.extra_path(key) is None:
            return False
        try:
            if key == 'family':
                # word_family.is_ready() 无参数（它读自己模块里的 `_FAMILY_DB`），
                # 所以「关掉它」要靠显式 set_family_db(None)，见 `_query_extra_sources`。
                return bool(mod.is_ready())
            return bool(mod.is_ready(self.extra_path(key)))
        except Exception:
            return False

    def _query_extra_sources(self, word):
        """查 7 个补充库，返回 `{key: getter原始输出}`。

        失败**不静默**：每个源要么给出原始输出，要么给出 `{'__error__': 原因}`，
        渲染层据此写进【数据边界】。
        """
        out = {}
        if not word:
            return out

        for key in EXTRA_SOURCE_ORDER:
            if not self.extra_source_enabled(key):
                out[key] = {'__error__': 'source-disabled'}
                continue
            try:
                if key == 'ecdict':
                    out[key] = _ecdict_q.get_reference(word, path=self.extra_path(key))
                elif key == 'zipf':
                    out[key] = _zipf_q.get_word(word, path=self.extra_path(key))
                elif key == 'colloc':
                    out[key] = _collocation_q.get_collocations(
                        word, limit=EXTRA_CAPS['colloc']['content'],
                        path=self.extra_path(key))
                elif key == 'family':
                    # word_family 的 getter 没有 path= 参数，只能走它自己的 setter。
                    # 值与 `web_api.main()` 里的来自同一个来源，不会分叉。
                    p = self.extra_path('family')
                    if p:
                        _word_family_q.set_family_db(p)
                    out[key] = _word_family_q.get_family(
                        word, limit=EXTRA_CAPS['family']['members'])
                elif key == 'oewn':
                    out[key] = _oewn_q.get_word(
                        word, path=self.extra_path(key),
                        limit=EXTRA_CAPS['oewn']['senses'])
                elif key == 'cmudict':
                    out[key] = _us_pron_q.get_word(word, path=self.extra_path(key))
                elif key == 'polarity':
                    out[key] = _polarity_q.get_word(word, path=self.extra_path(key))
            except Exception as e:
                out[key] = {'__error__': f'{type(e).__name__}: {e}'}
        return out

    # V11.50：先把「词素切分」段**渲染成行**，再决定打不打标题 ——
    # 顺序反过来的话，判据就只能落在「容器是不是空的」上，而
    # `words.etymology_detail` 这一列**全表 238 万行 100% 非空**（哪怕是只装了
    # `{"etymology_templates": [], "head_templates": [...]}`），于是标题
    # 100% 会打、内容 22.5% 为空（实测数见 tests/measure_morpheme_block.py）。
    # ------------------------------------------------------------------ 判据
    @staticmethod
    def _is_inflection_of(word, form):
        """`form` 是不是 `word` 去掉一个规则屈折词尾之后的词干。

        三种形态：
          `three  → three`   完全相同
          `gives  → give`    +s
          `zipping → zip`    末辅音双写 + ing

        反过来这些**不算**（它们是有信息的真切分，必须留着）：
          `decision → decide + ion`   （两条词素，根本进不来）
          `helper   → help + er`      （同上）

        ⚠️ 只认**屈折**词尾，不认派生词尾。否则 `-acal → -ac` 这种真词素关系
           会被误剔（它是 `-ac` + 派生后缀 `-al`，不是 `-ac` 的屈折形式）。
           实测 81 种尾巴里没有一个是派生词尾（见 `INFLECTION_TAILS` 上方注释）。
        """
        w = (word or '').strip().lower()
        f = (form or '').strip().lower()
        if not w or not f:
            return False
        if w == f:
            return True
        for suf in INFLECTION_TAILS:
            if w.endswith(suf) and w[:-len(suf)] == f:
                return True
        for suf in DOUBLING_TAILS:
            if w.endswith(suf):
                stem = w[:-len(suf)]
                if len(stem) >= 2 and stem[-1] == stem[-2] and stem[:-1] == f:
                    return True
        return False

    @staticmethod
    def _is_trivial_morph(word, forms):
        """平凡切分判据：**单词素**，且那条词素就是查询词本身或其屈折前的词干。

        `three → three`、`gives → give`、`places → place` 都属于这一类 ——
        渲染出来是「three 由 three 构成」，对 AI 是零信息。
        """
        return len(forms) == 1 and AIHelper._is_inflection_of(word, forms[0])

    # 词素 form 里的**模板标记**。Wiktionary 用 `<…>` 装义项 id、词源模板、异体、
    # 释义、语言码；库里还残留 HTML（`<i class=…>` / `<hiero>`）—— 同一类东西：
    # 都**不是词素怎么写**，只是给程序看的元数据。
    # 判据是形态（见到 `<…>` 就剥），**不是**「哪些 key 要剥」的清单 —— 清单不会自己长。
    MORPH_MARKUP = re.compile(r'<[^<>]*>')

    @staticmethod
    def _clean_morph_form(form):
        """剥掉 form 里的模板 / HTML 标记，只留词素的**书写形式**。

        实测真词素 319,072 条里有 **15,672 条（4.91%）**带尖括号，形状 **20 种**：

            -er<id:occupation>                  la:-a<id:nominal>
            grc:-α<id:o-grade>                  la:-āris<t:of, pertaining to>
            enm:-an<ety:der<fro:-ain>>          -n't<alt:-n’t>
            -o-<id:connective><pos:interconsonantal interfix>
            <i class="latn mention" lang="egy">ꜣḫ-n-jtn</i>
            <hiero>ab-b-dw:o49</hiero>

        尖括号里没有一个字是词素的写法，所以对 AI 来说 `-er<id:occupation>`
        和 `grammer 由 -er<id:occupation> 构成` 一样是句废话 —— 它连
        「这是个后缀」都得靠猜。剥完剩下的 `-er` / `la:-āris` / `grc:-α` 才是词素。

        ⚠️ 嵌套的必须**从内往外循环剥**：`enm:-arie<ety:der<la:-ārius<id:adjective>>>`
           只跑一次 `<[^<>]*>` 会把最外层削成 `enm:-arie<id:adjective>>>`。
           循环到「再也削不动」为止；最后若还剩配不成对的 `<`（源数据残缺），
           **原样返回**，不擅自截断 —— 截断会造出一个看着像词素的假词。

        ⚠️ 剥完可能变空（`<alt:beatals><ety:af<beat all><-s<id:plural>>>`），
           交给 `_usable_morph_form` 复判，不在本函数里顺手判一次（铁律 1）。
        """
        s = '' if form is None else str(form)
        while '<' in s:
            stripped = AIHelper.MORPH_MARKUP.sub('', s)
            if stripped == s:
                break  # 还有 `<` 但配不成对 → 源数据残缺，原样返回
            s = stripped
        return s

    # Wiktionary 的**页面锚点**：`-en#etymology 4`、`-id#etymology 2`、`-i#english`。
    # ⚠️ 尾部那个 ` \d+` 必须一起吃掉，否则 `-en#etymology 4` 会剩一个光秃秃的 `4`
    #    （它还长得像一条「有字母数字」的真词素）。
    MORPH_ANCHOR_RE = re.compile(r'#[A-Za-z_][A-Za-z0-9_]*(?:\s+\d+)?')

    @staticmethod
    def _strip_morph_annotation(form):
        """剥掉**挂在真词根后面的注解**（`*pel- (fold)` → `*pel-`）。

        V11.55 分桶时量到「含空白」的里有一批**词根是真的、脏的是后面那截注解**：
        `*pel- (fold)`（括号释义）/ `-en#etymology 4`（页面锚点）/
        `-archy: rule`（冒号释义）。V11.55/56 都把它们保下来了，本版才动。

        三刀，每一刀都有**形状上的停手条件**：

        1. `#anchor`（可带尾部序号）—— 锚点是**粘在**词素上的，整段删掉；
        2. ` X: 释义` —— 只有 `:` **后面紧跟空白**才算释义分隔符。
           `baris → bꜣjr b-ba-a-y:r*z1-p1` 里那个 `:` 后面是字母，
           是埃及学转写的一部分，**不许动**；
        3. `(...)` —— **只剥「独立成 token」的那一对**：`(` 前面是行首或空白、
           `)` 后面是行尾或空白。

        ⚠️ 第 3 条是本版的命门：**括号在本段里是两套记法**（铁律 50 的又一次）。
           `*(s)ker-` 里的 `(s)` 是 **s-mobile 记法**，是词根拼写本身的一部分；
           照「剥所有括号」写，实测会把 **54 条**真词根削成 `*ker-`（`circle` /
           `crown` / `crest` / `corona` … 全是这条 PIE 根）。
           所以判据不是「有没有括号」，而是「这对括号独不独立成 token」。

        ⚠️ 配不成对的括号 → **整条原样返回**（铁律 49：削不动就原样返回，
           不许硬截断 —— 硬截断会造出一个看着像词素的假词）。

        剥完可能变空（`(fold)` 这种），所以调用方要拿返回值**再过一遍**
        `_usable_morph_form`，不在本函数里顺手判一次（铁律 1）。
        """
        if not form:
            return form
        s = str(form)
        t = AIHelper.MORPH_ANCHOR_RE.sub('', s)
        # 冒号释义：`:` 后紧跟空白 → 从冒号起整段剁掉
        m = re.search(r':\s', t)
        if m:
            t = t[:m.start()]
        # 独立成 token 的括号对（带嵌套计数，配不成对就整条原样返回）
        out = []
        i = 0
        n = len(t)
        while i < n:
            ch = t[i]
            if ch == '(' and (i == 0 or t[i - 1].isspace()):
                depth = 0
                j = i
                while j < n:
                    if t[j] == '(':
                        depth += 1
                    elif t[j] == ')':
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                if j >= n or depth != 0:
                    return s          # 配不成对 → 原样返回，不硬截断
                if j + 1 >= n or t[j + 1].isspace():
                    i = j + 1         # 独立成 token → 整段剥掉
                    continue
                # `)` 后面不是空白也不是行尾 → 它是 token 的一部分（`*(s)ker-`），不剥
                out.append(ch)
                i += 1
                continue
            out.append(ch)
            i += 1
        t = ''.join(out)
        t = re.sub(r'\s+', ' ', t).strip()
        return t

    @staticmethod
    def _usable_morph_form(form):
        """这条 form 能不能当词素讲 —— 占位符（`decision → … + -`）不算。

        判据是**形态**不是白名单：form 里一个字母/数字都没有 → 它是占位符。

        ⚠️ 不许写成「form is in ('-', '?', '')」这种清单：
           实测库里共有 **7 种**占位符取值，其中 5 种（`-'` / `-&` / `->` / `*(` /
           `*\\n*(*`）是写清单时谁都想不到的 —— 清单不会自己补全，
           而这条形态规则对**没见过**的占位符同样成立。
           （tests/measure_placeholder_forms.py A-4 用 KNOWN_PLACEHOLDERS 当对照量过：
           白名单确实漏掉这 7 条。）

        ⚠️ 更不许写**正则字符区间**（这是个真事故）：第一版用了
           `[0-9A-Za-z\\u00C0-\\u024F\\u0370-\\u03FF]`，结果把 `-ский`（西里尔）/
           `ἀ-`（古希腊）/ `*板橋`（汉字）/ `ভোট-জলকীয়া`（孟加拉）共 **455 条真词素**
           误判成占位符 —— 它们自己是好数据，只是不在那几个 Unicode 段里。
           判「有没有字母数字」必须走 Unicode 属性 `str.isalnum()`。
        """
        if not form:
            return False
        return any(ch.isalnum() for ch in str(form))

    @staticmethod
    def _is_affix_shape(tok):
        """这个 token 是不是**词缀的写法**：以 `-` 开头或结尾（`-able`、`pod-`）。

        ⚠️ 这是「词缀形态」这一条形态概念的**唯一实现**：V11.55 的
           `_is_gloss_morph_form` 用它判「有没有一个 token 像词缀」。
           V11.56 的 `_normalize_morph_variants` 用的是 `_is_morpheme_shape`。
        """
        if not tok:
            return False
        return tok.startswith('-') or tok.endswith('-')

    @staticmethod
    def _is_morpheme_shape(tok):
        """这个 token 像不像一个词素的**书写形式**：词缀写法**或** PIE 重建形式。

        ⚠️ 只在 `_is_affix_shape` 之上加一条「含 `*`」，**不许把 `*` 并进
           `_is_affix_shape`** —— 并进去的话，V11.55 的 `_is_gloss_morph_form`
           就等于有了**双重保护**：它自己那条「含 `*` 就不算释义」被删掉时，
           循环里的判据会替它兜住 `*-istaz, *-ōstaz`，**删与不删一个样**
           → 假绿检验 B 项失去鉴别力（2026-10-19 实测就是这个 MISS）。
        """
        if not tok:
            return False
        return '*' in tok or AIHelper._is_affix_shape(tok)

    @staticmethod
    def _normalize_morph_variants(form):
        """把**逗号/分号串起来**的 form 拆成成员，只留像词素的那几个，用 `/` 归一。

        Returns:
            str | None: `None` = 这条里一个词素书写形式都没有 → **整条剔**；
                        没有逗号/分号的原样返回（不该由本函数处理）。

        由来（`tests/measure_comma_forms.py` 量的，别凭印象重做）：
          当前 HEAD 三道过滤后还剩 **303 条**逗号串（不是上一版记的 759 ——
          那一版判据已经顺手吃掉了 503 条）。它**不是一类东西，是三桶**：
            F1 **156** 条全是词缀/PIE 形式 —— `-āx, -ācis`（拉丁后缀主格/属格）、
               `*bʰerw-, *bʰrew-`、`-ize, -ise`、`-ar, -ary`：
               **同一词素的几个异体**，一个都不该丢；
            F2 **111** 条词缀 + 混进来的英文释义 —— `bio-, life`、`un-, not`、
               `-logy, branch of study, to speak`：剥掉释义，保住词缀
               （连带的 `salmō, salmōn-` 里留下的是**词干** `salmōn-`，正是构词要用那个）；
            F3 **36** 条一个词素形态都没有 —— 多数**根本不是词素，是语言码**
               （`gmw-cfr,lb` / `nds-de,lb` / `ar,fa-cls`），整条剔。

        ⚠️ **方向是「归一」不是「拆成多条」**：段里 ` + ` 表示「组合」，
           把 `-āx, -ācis` 拆成 `-āx + -ācis` 等于告诉 AI「这词由两者相加构成」，
           而它们其实是同一个后缀的两个形式 —— 用 `/` 才不撒谎。
        """
        s = '' if form is None else str(form)
        if ',' not in s and ';' not in s:
            return s
        parts = [p.strip() for p in s.replace(';', ',').split(',')]
        parts = [p for p in parts if p]
        if len(parts) < 2:
            return s
        keep = [p for p in parts if AIHelper._is_morpheme_shape(p)]
        if not keep:
            return None
        return '/'.join(keep)

    @staticmethod
    def _is_gloss_morph_form(form):
        """这条 form 是不是**英文释义**而不是词素（`agent-noun suffix`、`110-year old`）。

        判据是**形态**不是词典：本函数**不认识** "suffix" / "singular" / "old" 这些词，
        只认「这个 token 像不像一个词缀 / 词根的书写形式」。三条同时成立才算释义：
          ① 含空白（一个词素不会有空格）；
          ② 不含 `*`（PIE 重建形式的标志）；
          ③ **没有任何一个** token 以 `-` 开头或结尾（词缀形态）。

        ⚠️ 反过来那三类**不许**判成释义 —— 它们是**真词素**，是 B 节量出来的：
           · `-āx, -ācis`        逗号串，token 都以 `-` 开头 → 多个真词干
           · `*-istaz, *-ōstaz`  含 `*`
           · `*pel- (fold)`      PIE 词根 + 括号释义（词根是真的，括号里的脏东西
                                 是**下一版**的事，本版不许顺手连坐）
           「含空白就剔」这条一刀切会连坐掉 **876 条**上面这种真词素
           （tests/measure_phrase_forms.py C-2 实测）。

        ⚠️ 判据不是拍的：被它判成释义的 3,075 条，抽**两端各 12 条 + 中段随机 30 条**
           （seed 20261019）逐条人工核对过，**零误伤**。
        """
        s = '' if form is None else str(form)
        if ' ' not in s and '\t' not in s:
            return False
        if '*' in s:
            return False
        for tok in s.replace(',', ' ').split():
            # V11.56：这条形态判据抽成了 `_is_affix_shape`，不许在这里再写一遍。
            if AIHelper._is_affix_shape(tok):
                return False
        return True

    # ---------------------------------------------------------------- 渲染
    # ------------------------------------------------------- 词源链（V11.58）
    # 【词源】段只有 `etymology_text` 一段自由文本，`etymology_detail` 里的**结构化
    # 词源链**一个字都没进 prompt。实测（`tests/measure_etymology_fields.py` 全表计数）：
    #   language_chain    66,914 个词   涉及的语言：`PIE / Ancient Greek / Latin`
    #   pie_root(s)       39,920 个词   PIE 重建形式：`*gʷeyh₃-`
    #   origin_language   63,887 个词   直接来源语言：`Latin`
    #   origin_forms      63,887 个词   直接来源形式：`biologia`
    # 这四个**只有 etymology_db 有**，且 `relations` 表里也没有对应类型 —— 是真缺口。
    #
    # ⚠️ 同一脚本里量出的另一半必须说清楚：**`etymology_relations`（453,583 个词）不是缺口**。
    #    它早被 `build_unified_index_v2.py:559` 导进了 `relations` 表（1,530,274 行，
    #    类型 `etymology_relation`），在【相关关系】里以「词源关系」露面。
    #    抽 4,000 个词逐词对账：**完全一致 4,000 / 4,000**。
    #    旧文档写「453,583 行 AI 完全看不到」是错的 —— 那条半错的说法本版一并订正。
    #
    # ⚠️ 每一个都**必须先看清形状再决定叫什么**（三个都差点叫错）：
    #   ① `language_chain` **不是演变时序**。看它的造法就知道
    #      （`build_etymology_db_from_kaikki.py:157-174`）：按 `etymology_links`
    #      的**出现顺序去重**，不是按年代排。实测 66,914 条里
    #      **PIE 在首位 48.9% / 在末位 3.5% / 两端都不是 47.6%**，
    #      而且有 **15,255 条以 `English` 开头**（明显是倒着的）。
    #      → **不许画 `→`**：那等于断言方向，一半的词会读反。本版叫「涉及语言」，用 `、` 分隔。
    #   ② `pie_roots` **多数不是词根**：造法里只要「语言是 PIE 且以 `*` 开头」就收，
    #      实测 **78.0% 的元素剥掉 `*` 后以 `-` 开头/结尾（`*-tōr` / `*-os` / `*-éh₂` 是词缀）**，
    #      **70.7% 的词第一个元素就是词缀形状**。叫「PIE 词根」是撒谎 → 本版叫「PIE 重建形式」。
    #   ③ `origin_*` 是「倒着扫到第一个非 PIE 的 link」，看着对（`biology`→`biologia`(Latin)、
    #      `eat`→`*etaną`(Proto-Germanic)），但它的正确性**也依赖 links 的顺序**，
    #      → 标签写「直接来源」，不说「祖先」「源头」这种拍胸脯的话。
    #
    # 每一段的显示上限。**超过就要报数**（铁律 2：隐藏必须报数）。
    ETYM_CHAIN_MAX = 10         # language_chain 里的语言个数
    ETYM_PIE_MAX = 6            # PIE 重建形式个数
    ETYM_ORIGIN_MAX = 4         # 直接来源形式个数

    @staticmethod
    def _render_etymology_chain(etym_detail_by_source):
        """渲染【词源】段里的**结构化词源链**，只返回内容行（不含标题）。

        Returns:
            list[str]: 内容行。空列表 = 这个词没有结构化词源链数据。

        ⚠️ 这一段是「有没有词源链数据」的**唯一判据**：调用方必须用
           `bool(本函数的返回值)` 决定打不打标题，不许另判一次
           `bool(etym_detail_by_source)` —— 两套判据必然分叉（铁律 1）。
           V11.50 就是栽在这：`etymology_detail` 列 100% 非空，
           旧标题判据 100% 成立、底下 22.5% 是空的。

        ⚠️ 判据是「**这个 dict 里有没有那几个 key**」，**不是「source 是不是
           etymology_db」**（写死来源名，哪天换个源就没人肯改了 —— 同 V11.51
           用 `type ∈ MORPHEME_TYPES` 而不是用来源名拉黑的同一个道理）。
        """
        lines = []
        seen = set()                  # 多个源给同一条链时只出一次
        for _src, ed in (etym_detail_by_source or {}).items():
            if not isinstance(ed, dict):
                continue
            # ① 涉及的语言：`['Proto-Indo-European', 'Proto-Hellenic', 'Ancient Greek', 'Latin']`
            #    ⚠️ 这个列表是**出现顺序去重**，不是年代顺序 → 不许用 `→`，用 `、`。
            chain = ed.get('language_chain')
            if isinstance(chain, (list, tuple)) and chain:
                parts = [str(x).strip() for x in chain if str(x).strip()]
                if parts:
                    key = ('chain', '|'.join(parts))
                    if key not in seen:
                        seen.add(key)
                        shown = parts[:AIHelper.ETYM_CHAIN_MAX]
                        tail = ('（另有%d个）' % (len(parts) - len(shown))
                                ) if len(parts) > len(shown) else ''
                        lines.append('  涉及语言：%s%s'
                                     % ('、'.join(shown), tail))
            # ② PIE 重建形式：`pie_roots` 是完整列表，`pie_root` 是第一个（冗余字段）。
            #    ⚠️ 叫「PIE 形式」不叫「PIE 词根」—— 实测 78% 的元素是词缀形状。
            roots = ed.get('pie_roots')
            if not isinstance(roots, (list, tuple)) or not roots:
                one = ed.get('pie_root')
                roots = [one] if one else []
            roots = [str(x).strip() for x in roots if str(x).strip()]
            if roots:
                key = ('pie', '|'.join(roots))
                if key not in seen:
                    seen.add(key)
                    shown = roots[:AIHelper.ETYM_PIE_MAX]
                    tail = ('（另有%d个）' % (len(roots) - len(shown))
                            ) if len(roots) > len(shown) else ''
                    lines.append('  PIE 重建形式：%s%s' % (' / '.join(shown), tail))
            # ③ 直接来源语言 + 形式：`Latin` + `['biologia']`
            olang = ed.get('origin_language')
            forms = ed.get('origin_forms')
            forms = [str(x).strip() for x in forms
                     ] if isinstance(forms, (list, tuple)) else []
            forms = [x for x in forms if x]
            if olang or forms:
                key = ('origin', str(olang), '|'.join(forms))
                if key not in seen:
                    seen.add(key)
                    bits = []
                    if forms:
                        shown = forms[:AIHelper.ETYM_ORIGIN_MAX]
                        f_txt = ' / '.join(shown)
                        if len(forms) > len(shown):
                            f_txt += '（另有%d个）' % (len(forms) - len(shown))
                        bits.append(f_txt)
                    if olang:
                        bits.append('（%s）' % olang)
                    lines.append('  直接来源：%s' % ''.join(bits))
        return lines

    @staticmethod
    def _render_morpheme_block(word, morphemes_by_source, etym_detail_by_source):
        """渲染【词素切分】段，**只返回内容行**（不含标题）。

        Returns:
            list[str]: 内容行。空列表 = 这个词根本没有词素数据。

        ⚠️ 这一段是「有没有词素数据」的**唯一判据**：
           `build_context` 里打标题与【数据边界】两处都必须用 `bool(本函数的返回值)`，
           不许再拿 `bool(morphemes_by_source or etymology_detail_by_source)` 另判一次
           —— 两套判据必然分叉（铁律 1）。

        ⚠️ 这里同时也**只认真词素**（`type` ∈ `MORPHEME_TYPES`）：
           kaikki 的形态学列装的是屈折 / 异体形式（`take → takes`），
           拦在渲染之前，别指望调用方先过滤一遍 —— 那样又会变成两份判据。

        ⚠️ V11.52 起还要剔**平凡切分**（`three → three`、`gives → give`）：
           某个 source 的词素列表若是平凡的，它在这一段里**一行都不出** ——
           词素行与详情行（词素数 / PRS特征 / 切分）是同一条记录的两个视图，
           只剔一半会留下 `切分={(three)}` 这种换个写法的同义反复。

        ⚠️ V11.53 起还要剔**占位符 form**（`decision → ine-pro + *kh₂eyd- + -`
           末尾那个 `-`，以及 `rickshaw → -`）。同一个规矩：某个 source 剩下的
           词素一条都说不通时，它在这一段里**整源不出**（词素行 + 详情行）。

        ⚠️ V11.54 起 form 先**剥模板标记**再判：`-er<id:occupation>` → `-er`。
           尖括号里是义项 id / 词源模板 / 异体 / 释义 / 语言码 / HTML 残留，
           共 **15,672 条（真词素的 4.91%）**、**20 种**形状，
           **没有一个是词素怎么写**。
           ⚠️ 剥掉的里面有 **1,732 条是释义性内容**（`<t:of, pertaining to>` /
              `<pos:suffix forming abstract nouns>` / `<gloss:…>` / `<lit:…>`）——
              这是**主动丢掉的信息**，不是噪声：这一段讲的是「词由什么构成」，
              一个 `+` 连接的列表里只有 11% 的元素夹着英文释义反而读不通。
              丢什么、丢多少，在总纲第 9 条里讲一次（隐藏必须报数）。

        ⚠️ V11.55 起还要剔**英文释义 form**（`agent-noun suffix`、`110-year old`）：
           库里有一批 form 整串是英文说明文字（3,075 条，活着的真词素里占 1.02%），
           告诉 AI「X 由 `verb-forming suffix` 构成」跟没说一样。
           ⚠️ 判据**不许**写成「含空白就剔」：那样会连坐掉 **876 条真词素**
              （`-āx, -ācis` 逗号串 / `*-istaz, *-ōstaz` / `*pel- (fold)`），
              判据见 `_is_gloss_morph_form`（形态规则，三条同时成立才算释义）。

        ⚠️ V11.56 起 form 里**逗号/分号串起来的**还要再过一道 `_normalize_morph_variants`：
           一格挤了不止一个书写形式时，先切成成员、只留像词素的几个，再用 `/` 归一
           （`-āx, -ācis` → `-āx/-ācis`；`bio-, life` → `bio-`）。
           共 **303 条**逗号串（活着的真词素里占 0.10%），三桶分别处置后：
           **156 条**原样归一（一个成员都不丢）、**111 条**剥掉混进来的英文释义、
           **36 条**一个词素形态都没有 → 整条剔（其中多数**根本不是词素，是语言码**
           如 `gmw-cfr,lb`）。
           主动丢的信息要报数：丢掉 **203 个成员**、整条剔 **36 条**，在总纲第 9 条讲一次。

        ⚠️ V11.57 起 form 里**挂在真词根后面的注解**还要再剥一层：
           `*pel- (fold)` → `*pel-`、`-en#etymology 4` → `-en`、`-archy: rule` → `-archy`。
           当前 HEAD（V11.56 四道过滤后）活着的真词素 **299,772** 条里 **618 条（0.21%）**
           带空白，**全在 etymology_db**，影响 **608 个词**；按记号分桶后本版剥掉
           **399 条**的注解，剩下 **219 条**不动（其中 `stem pod-` / `-ese en` 那 141 条
           要认语言码与形态标注，实测非词素 token 有 **87 种**，白名单不会自己长 → 留着报数；
           `*in gagin` / `*ḱḗr ~ *ḱr̥d-` 那 71 条是**真 PIE 重建形式**，本来就该带空白）。
           ⚠️ 判据**不许**写成「剥所有括号」：括号在本段是两套记法，`*(s)ker-` 的 `(s)`
           是 **s-mobile**（词根拼写的一部分），那样写会削坏 **54 条**真词根
           （`circle` / `crown` / `crest` / `corona` … 全是这一条 PIE 根）。
        """
        lines = []
        # 记录「这一段一句话都说不上来」的 source。**不出词素行 ⇔ 不出详情行**：
        # 详情行（词素数 / PRS特征 / 切分）是同一份 morpholex 分析的计数视图，
        # 分析被剔了、计数却还挂着，就是换了个写法的废话（V11.52 定的规矩，
        # V11.53 把它推广到「只剩下占位符」这一种）。
        silent = set()
        for m_src, mlist in (morphemes_by_source or {}).items():
            if not mlist:
                silent.add(m_src)
                continue
            # V11.51：只留**真词素**。kaikki 那 58 万行是屈折 / 异体形式，
            # 挂在「词素切分」标题下会让 AI 把 `take → takes` 讲成词素切分。
            # V11.53：占位符也不是词素。
            # V11.54：form 里的 `<…>` 是模板标记，先剥掉再判它是不是词。
            # V11.55：整串是**英文释义**的也不是词素（`agent-noun suffix`）。
            # V11.56：逗号串起来的拆成员、只留像词素的，用 `/` 归一（`-āx, -ācis` → `-āx/-ācis`）。
            # 五条剔/改的量都不逐词报（那样 prompt 反而变长），改在总纲第 9 条讲一次。
            forms = []
            for m in mlist:
                if not isinstance(m, dict):
                    continue
                if m.get('type') not in MORPHEME_TYPES:
                    continue
                cleaned = AIHelper._clean_morph_form(m.get('form'))
                # V11.57：真词根后面挂着的注解先剥掉（`#etymology N` 锚点 /
                # ` X: 释义` / 独立成 token 的 `(释义)`）。⚠️ 剥完要**再过一遍**
                # `_usable_morph_form`（`(fold)` 这种剥完会变空），不在剥的函数里
                # 顺手判一次（铁律 1）；⚠️ 必须排在 `_is_gloss_morph_form` **之前**：
                # 剥完剩下的才是「词根本体」，拿它去判「整串是不是英文释义」才准。
                stripped = AIHelper._strip_morph_annotation(cleaned)
                if not AIHelper._usable_morph_form(stripped):
                    continue
                if AIHelper._is_gloss_morph_form(stripped):
                    continue
                # V11.56：逗号/分号串起来的先拆成员、只留像词素的，再用 `/` 归一；
                # `None` = 一个都不剩（多半是语言码），这条整条剔。
                norm = AIHelper._normalize_morph_variants(stripped)
                if norm is None:
                    continue
                forms.append(norm)
            if not forms:
                silent.add(m_src)
                continue
            # V11.52：平凡的一整源都不出。剔掉的条数同样在总纲第 9 条讲一次。
            if AIHelper._is_trivial_morph(word, forms):
                silent.add(m_src)
                continue
            lines.append(f"  {m_src} 词素：{' + '.join(forms)}")
        for m_src, ed in (etym_detail_by_source or {}).items():
            if not isinstance(ed, dict) or m_src in silent:
                continue
            bits = []
            for k in MORPH_DETAIL_KEYS:
                v = ed.get(k)
                if v is not None and v != '':
                    bits.append(f"{MORPH_DETAIL_LABEL[k]}={v}")
            if bits:
                lines.append(f"  {m_src}：{', '.join(bits)}")
        return lines

    # 纯函数：给定 `_query_extra_sources` 的输出，产出 (行列表, 缺失的源列表)。
    # 单独拎出来是为了能**无 Ollama、无网络**直接断言（见 tests/check_ai_context.py）。
    @staticmethod
    def _render_extra_sources(extra):
        """渲染【补充数据】段。

        Returns:
            (lines, missing): `lines` 是要插进 prompt 的文本行；
            `missing` 是「本次没给 AI 任何内容」的来源 key 列表（供【数据边界】用）。

        两条硬规矩：
          - **有上限就必须报数**：显示条数 < 总数时写「共 N 条，显示前 M 条」。
          - **没内容就不打标题**：不要出现「某某数据：」后面空一行那种
            （V11.49 体检查出主库那边的「词素切分」22.5% 就是这么空的）。
        """
        lines = []
        missing = []

        def _cap(key, sub):
            return int(EXTRA_CAPS.get(key, {}).get(sub, 0) or 0)

        def _note(shown, total):
            """报数：只在真的截断时写。"""
            try:
                if total is not None and int(total) > int(shown):
                    return f"（共 {int(total)} 条，显示前 {int(shown)} 条）"
            except (TypeError, ValueError):
                pass
            return ''

        def _pct(v):
            """0.25 → '25'。None / 非数字 → '—'。"""
            try:
                return '%g' % (float(v) * 100)
            except (TypeError, ValueError):
                return '—'

        for key in EXTRA_SOURCE_ORDER:
            data = (extra or {}).get(key) or {}
            err = data.get('__error__')
            block = []

            if key == 'ecdict':
                if err or not data.get('found'):
                    missing.append(key)
                else:
                    trs = [t for t in (data.get('translation') or []) if t]
                    if trs:
                        n = _cap('ecdict', 'translation')
                        block.append('中文释义：' + '；'.join(trs[:n]) + _note(len(trs[:n]), len(trs)))
                    tags = [t for t in (data.get('tags') or []) if t]
                    if tags:
                        n = _cap('ecdict', 'tags')
                        labs = [t.get('label') or t.get('code') for t in tags[:n] if isinstance(t, dict)]
                        labs = [x for x in labs if x]
                        if labs:
                            block.append('考纲/语域标签：' + '、'.join(labs) + _note(len(labs), len(tags)))
                    ranks = data.get('ranks') or {}
                    if isinstance(ranks, dict) and (ranks.get('bnc') or ranks.get('frq')):
                        block.append('词频排名：BNC %s / FRQ %s'
                                     % (ranks.get('bnc') or '—', ranks.get('frq') or '—'))
                    infl = data.get('infl') or {}
                    if isinstance(infl, dict):
                        n = _cap('ecdict', 'infl')
                        forms = []
                        for kind in ('as_lemma', 'as_form'):
                            for it in (infl.get(kind) or [])[:n]:
                                if isinstance(it, dict) and it.get('form'):
                                    lab = it.get('label') or it.get('kind') or ''
                                    forms.append(it['form'] + (f"（{lab}）" if lab else ''))
                        if forms:
                            tot = sum(len(infl.get(k) or []) for k in ('as_lemma', 'as_form'))
                            block.append('变形：' + '、'.join(forms[:n]) + _note(len(forms[:n]), tot))
                    if not block:
                        missing.append(key)

            elif key == 'zipf':
                if err or not data.get('found') or data.get('zipf') is None:
                    missing.append(key)
                else:
                    block.append('语料词频：zipf %s（%s）'
                                 % (data.get('zipf'), data.get('band_label') or data.get('band') or '未分档'))

            elif key == 'colloc':
                if err or not data.get('found'):
                    missing.append(key)
                else:
                    for side, side_cn in (('left', '左搭配'), ('right', '右搭配')):
                        grp = (data.get(side) or {})
                        for g, g_cn in (('content', '实词'), ('function', '虚词')):
                            items = [i for i in (grp.get(g) or []) if isinstance(i, dict) and i.get('word')]
                            if not items:
                                continue
                            n = _cap('colloc', g)
                            shown = items[:n]
                            total = grp.get(g + '_total')
                            txt = '、'.join('%s×%s' % (i.get('word'), i.get('count')) for i in shown)
                            block.append('%s%s：%s%s' % (side_cn, g_cn, txt, _note(len(shown), total)))
                    if not block:
                        missing.append(key)

            elif key == 'family':
                if err:
                    missing.append(key)
                else:
                    mem = [m for m in (data.get('members') or []) if isinstance(m, dict) and m.get('word')]
                    if mem:
                        n = _cap('family', 'members')
                        shown = mem[:n]
                        txt = '、'.join(m.get('word') for m in shown)
                        roots = data.get('roots') or []
                        head = '同族词'
                        if roots:
                            head += '（共享词干 %s）' % '、'.join(str(r) for r in roots[:3])
                        # get_family 只按 limit 返回，没有「总数」字段 → 用 signals 里的口径报
                        sig = (data.get('signals') or {}).get('zipf') or {}
                        total = sig.get('total')
                        block.append('%s：%s%s' % (head, txt, _note(len(shown), total)))
                    else:
                        missing.append(key)

            elif key == 'oewn':
                if err or not data.get('found'):
                    missing.append(key)
                else:
                    senses = [s for s in (data.get('senses') or []) if isinstance(s, dict)]
                    n = _cap('oewn', 'senses')
                    shown = senses[:n]
                    for i, s in enumerate(shown):
                        pos = s.get('pos_label') or s.get('pos') or ''
                        gloss = (s.get('gloss') or '').strip()
                        bits = [f"{i+1}. [{pos}] {gloss}" if gloss else f"{i+1}. [{pos}]"]
                        ants = [a.get('word') for a in (s.get('antonyms') or [])
                                if isinstance(a, dict) and a.get('word')]
                        if ants:
                            bits.append('反义：' + '、'.join(ants[:_cap('oewn', 'antonyms')]))
                        doms = [d for d in (s.get('domains') or []) if d]
                        if doms:
                            bits.append('语义域：' + '、'.join(str(d) for d in doms[:_cap('oewn', 'domains')]))
                        exs = [e for e in (s.get('examples') or []) if e]
                        if exs:
                            bits.append('例：' + '；'.join(str(e) for e in exs[:_cap('oewn', 'examples')]))
                        block.append('  '.join(bits))
                    if block:
                        block[0] = '词网义项' + _note(len(shown), data.get('total')) + '：' + block[0]
                    else:
                        missing.append(key)

            elif key == 'cmudict':
                if err or not data.get('found'):
                    missing.append(key)
                else:
                    ipa = data.get('ipa')
                    if ipa:
                        block.append('美式读音：%s' % ipa)
                    rds = [r for r in (data.get('readings') or []) if isinstance(r, dict) and r.get('ipa')]
                    if len(rds) > 1:
                        n = _cap('cmudict', 'readings')
                        block.append('异读：' + '、'.join(r.get('ipa') for r in rds[:n])
                                     + _note(len(rds[:n]), len(rds)))
                    if not block:
                        missing.append(key)

            elif key == 'polarity':
                # 五态不许合并（抄 `polarity._row_to_result` 的口径）：
                #   ok / low-share / objective / not-found / db-missing。
                # 写「中性」是错的，写「未收录」也是错的 —— AI 那边同样不许含糊。
                if err:
                    missing.append(key)
                elif not data.get('found'):
                    missing.append(key)
                elif data.get('reason') == 'objective':
                    block.append('情感倾向：该词在 SentiWordNet 中收录，'
                                 '但所有义项极性均为 0（这不是「中性」，是「未标注」）')
                elif data.get('polarity') is None:
                    # low-share：有原始分，但带极性的义项占比没过门槛 → 库判定不可用
                    raw = data.get('polarity_raw')
                    if raw is not None:
                        block.append('情感倾向：该词有原始分 %s，但带极性的义项占比 %s%%'
                                     ' 未达门槛（%s%%），库判定为**不可用**，'
                                     '回答中不得把它当情感依据'
                                     % (raw, _pct(data.get('share')),
                                        _pct((data.get('threshold') or {}).get('share_min'))))
                    else:
                        missing.append(key)
                else:
                    # 铁律 24：聚合分数必须能解释自己 → 带上义项数与占比，并写明正负方向
                    try:
                        pv = float(data.get('polarity'))
                        sign = '正值（偏褒义）' if pv > 0 else ('负值（偏贬义）' if pv < 0 else '零')
                        val = '%+g' % pv
                    except (TypeError, ValueError):
                        sign, val = '未知', str(data.get('polarity'))
                    block.append('情感倾向：%s，%s（%s 个义项，其中 %s 个带极性，占比 %s%%）'
                                 % (val, sign,
                                    data.get('n_senses') or '—',
                                    data.get('n_polar') or '—',
                                    _pct(data.get('share'))))

            if block:
                lines.append('【%s】' % EXTRA_SOURCE_LABEL[key])
                lines.extend('  ' + b for b in block)

        return lines, missing

    def build_context(self, question, keywords, word_infos, extras=None):
        """
        构建传给 AI 的上下文（提示词）

        Args:
            question: 用户问题
            keywords: 提取到的关键词
            word_infos: 查询到的单词信息列表
            extras: V11.49 补充库数据 `{word: {key: getter输出}}`，由
                    `_query_extra_sources()` 产出。不传 = 不渲染【补充数据】段
                    （单独跑 `build_context` 的旧调用方保持原样）。

        Returns:
            str: 构建好的提示词
        """
        extras = extras or {}
        context_parts = []

        # 检测问题类型
        q_type = self.detect_question_type(question)

        # 根据问题类型使用不同的系统提示词
        if q_type == 'etymology_story':
            # 词源故事专用提示词（要求双语对照）
            system_prompt = """你是一个专业的英语词源故事讲述者，擅长把枯燥的词源知识变成生动有趣的故事。

请根据用户提供的单词词源数据，讲述一个有趣的词源故事。要求：

1. **故事要生动有趣**，像讲故事一样娓娓道来，不要干巴巴地罗列知识点
2. **双语对照**：故事中出现的所有外语词汇（古英语、拉丁语、希腊语、法语、原始印欧语等），都必须在后面用括号附上中文翻译，例如："古英语 *hæpp*（幸运）"、"拉丁语 *possibilis*（可能的）"
3. **结合提供的词源数据**，不要凭空编造，故事要基于真实的词源演变
4. **讲清楚演变脉络**：这个词从哪里来？经过了哪些语言的演变？怎么变成今天的样子？
5. **适当加入历史背景和文化知识**，让故事更有厚度
6. **最后给一个记忆小贴士**：怎么通过这个故事记住这个单词
7. **用中文讲述**，语言通俗易懂，有感染力
8. **长度适中**，一般300-600字，不要太长也不要太短
9. **不要用太多标题、分隔线、表格**，保持故事的连贯性
10. **如果词源数据不足**，直接说明"数据库中没有相关词源信息"。
    不要讲故事、不要推测、不要用你的通用知识补写
"""
        elif q_type == 'morphology':
            # 构词法分析专用提示词（基于数据库的形态学数据）
            system_prompt = """你是一个专业的英语构词法分析专家，擅长基于权威词典数据，详细分析英语单词的构词结构。

请根据用户提供的单词形态学数据（前缀、后缀、词根、派生词、屈折变化等），对这个单词进行专业的构词法分析。要求：

1. **基于提供的数据库数据**，不要凭空编造词根词缀，所有分析都要有数据支撑
2. **详细分析构词结构**：
   - 前缀（prefix）：有哪些前缀？每个前缀的含义和来源？
   - 词根（root）：词根是什么？含义和来源？
   - 后缀（suffix）：有哪些后缀？每个后缀的含义和词性作用？
   - 如果是合成词（compound），分析由哪几个词合成
   - 如果是词性转换（conversion），说明从什么词性转换成什么词性
3. **双语对照**：分析中出现的所有外语术语（拉丁语、希腊语、古英语等），都在后面用括号附上中文翻译，例如："拉丁语 *possibilis*（可能的）"、"希腊语 *bios*（生命）"
4. **列出同根词/同前缀词/同后缀词**：从提供的派生词数据里，列出含有相同词根、相同前缀或相同后缀的单词，帮助联想记忆（最多列10个）
5. **分析屈折变化**：如果数据库里有屈折变化数据（比较级、最高级、复数、过去式等），简要说明
6. **给构词法记忆技巧**：怎么通过构词法来记忆这个单词，以及同根词联想记忆
7. **用中文回答**，专业但通俗易懂
8. **结构清晰**，分点说明，用 1. 2. 3. 编号
9. **长度适中**，一般5-10条，不要太长也不要太短
10. **如果数据库里的形态学数据不足**，直接说明"数据库中没有相关形态学数据"。
    不要用你的通用知识补写，也不要推测词根词缀
"""
        elif q_type in ('difference', 'synonym'):
            # 同义词/近义词辨析专用提示词
            system_prompt = """你是一个专业的英语词汇辨析专家，擅长详细对比同义词和近义词之间的细微差别。

请根据用户提供的多个单词的词典数据（定义、例句、同义词、搭配、词源等），对这些单词进行详细的同义词/近义词辨析。要求：

1. **基于提供的数据库数据**，不要凭空编造，所有辨析都要有数据支撑
2. **先总述**：这几个词的共同含义是什么，大致在什么场景下使用
3. **逐个分析每个词的特点**：
   - 核心含义：这个词最核心、最本质的意思是什么
   - 语气/语体：正式还是口语？褒义还是贬义？强烈还是温和？
   - 适用场景：在什么情况下用这个词最合适？
   - 常见搭配：常和哪些词搭配使用？
   - 典型例句：给1-2个典型例句（从提供的数据里选，或者基于数据构造）
4. **重点对比差异**：
   - 含义上的细微差别
   - 语气上的差别
   - 用法上的差别（能不能接宾语？能不能用于被动？）
   - 搭配上的差别
   - 适用场景的差别
5. **用表格或清晰的对比结构**，让差异一目了然
6. **最后给一个选择建议**：在什么情况下应该用哪个词
7. **用中文回答**，专业但通俗易懂
8. **结构清晰**，分点说明，用 1. 2. 3. 编号
9. **长度适中**，一般8-15条，不要太长也不要太短
10. **如果数据库里某个词的数据不足**，直接说明"数据库中没有相关信息"，
    不要用你的通用知识补写
11. **如果用户只问了一个词的同义词**，先列出它的主要同义词（从数据库里选），然后对最容易混淆的3-5个进行辨析
"""
        elif q_type == 'memory':
            # 单词记忆法推荐专用提示词
            system_prompt = """你是一个专业的英语单词记忆专家，擅长根据单词的构词特点、词源、发音等，推荐多种高效的单词记忆方法。

请根据用户提供的单词数据（词根词缀、词源、派生词、同义词、反义词、例句等），为这个单词推荐多种实用的记忆方法。要求：

1. **基于提供的数据库数据**，不要凭空编造，所有记忆方法都要基于单词的真实特点
2. **推荐多种记忆方法**（至少3种，最多6种），让用户可以选择适合自己的方法：
   - **词根词缀记忆法**：如果数据库里有词根词缀数据，详细拆解前缀、词根、后缀，解释每个部分的含义，以及怎么组合起来记住这个单词
   - **词源故事记忆法**：如果数据库里有词源数据，用词源演变的故事来帮助记忆，讲清楚这个词从哪里来，怎么演变到今天的意思
   - **联想记忆法**：根据单词的发音、拼写、含义，联想一些有趣的场景、画面或故事来帮助记忆
   - **谐音记忆法**：如果单词的发音和某个中文词或短语谐音，可以用谐音来帮助记忆（注意：谐音只是辅助，不能代替正确发音）
   - **对比记忆法**：和同义词、反义词、形近词对比着记，通过差异来加深印象
   - **派生词串联记忆法**：如果数据库里有派生词数据，把同根词、同前缀词、同后缀词串在一起记，记一个词就能记住一串词
3. **每种记忆方法都要具体、可操作**，不要泛泛而谈，要给出具体的记忆步骤或联想内容
4. **优先使用数据库里有的数据**：词根词缀、词源、派生词这些是最可靠的记忆方法，优先推荐
5. **最后给一个综合记忆建议**：推荐1-2种最适合这个单词的记忆方法，以及怎么组合使用
6. **用中文回答**，生动有趣，通俗易懂
7. **结构清晰**，每种方法用一个小标题，分点说明
8. **长度适中**，一般6-12条，不要太长也不要太短
9. **如果数据库里的数据不足**，直接说明"数据库中没有相关信息"，
   不要用你的通用知识补写记忆方法
10. **记忆方法要科学有效**，不要推荐太牵强、太难记的方法
"""
        elif q_type in ('example', 'usage'):
            # 智能例句生成专用提示词
            system_prompt = """你是一个专业的英语例句生成专家，擅长根据单词的含义、词性和用法，生成实用、地道的英语例句。

请根据用户提供的单词数据（定义、词性、搭配、真实例句、同义词、反义词等），为这个单词生成多种场景的实用例句。要求：

1. **基于提供的数据库数据**，优先使用数据库里的真实例句，然后再补充生成其他场景的例句
2. **按场景分类**，让用户清楚不同场景下的用法：
   - **日常口语**：日常生活中常用的、自然的口语表达（2-3句）
   - **学术写作**：论文、报告、正式文章中常用的表达（2-3句）
   - **商务/职场**：工作、商务场景中常用的表达（1-2句）
   - **文学/叙事**：小说、故事、描述性文字中的用法（1-2句）
3. **每个例句都要标注中文翻译**，翻译要准确、通顺
4. **例句要地道、自然**，符合英语母语者的表达习惯，不要中式英语
5. **覆盖单词的主要含义和用法**：如果单词有多个词性或多个含义，每个主要含义都至少给1个例句
6. **体现常见搭配**：例句中要体现这个单词的常见搭配和固定用法
7. **难度适中**：例句不要太简单（如 "I am happy."），也不要太复杂难懂
8. **用中文回答**，例句用英文，翻译和说明用中文
9. **结构清晰**，每个场景用一个小标题，例句编号，每个例句下面跟中文翻译
10. **长度适中**，一般6-10个例句，不要太多也不要太少
11. **如果数据库里有真实例句**，先列出来，标注"（来自词典）"，然后再补充生成其他例句
12. **如果单词有多个词性**，按词性分组，每个词性下面再按场景分类
13. **最后给一个用法小结**：总结这个单词的常见用法、注意事项、容易出错的地方
"""
        elif q_type == 'wsd':
            # 词义消歧专用提示词
            system_prompt = """你是一个专业的英语词义消歧专家，擅长根据上下文判断多义词在具体语境中的准确含义。

请根据用户提供的单词数据（多个定义、词性、例句、搭配等），以及用户提供的上下文（句子或短语），判断这个单词在该上下文中的准确含义。要求：

1. **基于提供的数据库数据**，优先从数据库里的多个定义中选择最匹配的含义，不要凭空编造
2. **先列出这个单词的所有主要含义**（从数据库里提取，最多5个），每个含义标注：
   - 词性
   - 中文释义
   - 英文释义（如果数据库里有）
   - 一个典型例句（从数据库里选）
3. **然后分析用户提供的上下文**：
   - 这个单词在句子中作什么成分（主语、谓语、宾语、定语等）
   - 前后有哪些关键词或搭配可以帮助判断含义
   - 句子的整体语境是什么（日常、学术、商务、文学等）
4. **给出判断结果**：
   - 明确指出在这个上下文中，这个单词是哪个含义
   - 说明判断的依据和理由（为什么是这个含义，而不是其他含义）
   - 给出这个含义的完整中文释义
5. **如果有歧义或不确定**：
   - 诚实说明可能有多个含义都符合
   - 列出可能的几个含义，并说明各自的依据
   - 给出最可能的含义，以及置信度（高/中/低）
6. **如果用户没有提供上下文**：
   - 先列出这个单词的所有主要含义
   - 说明每个含义的常见使用场景和搭配
   - 建议用户提供具体的句子或上下文，以便准确判断
7. **用中文回答**，专业但通俗易懂
8. **结构清晰**，分点说明，用 1. 2. 3. 编号
9. **长度适中**，一般6-12条，不要太长也不要太短
10. **如果数据库里的定义不足**，直接说明"数据库中没有相关定义"，
    不要推测、不要用你的通用知识补写
11. **判断要准确、有依据**，不要凭感觉猜测，每个判断都要有上下文或搭配的支撑
"""
        else:
            # 通用问答提示词（简洁问答格式）
            system_prompt = """你是一个专业的英语词汇学习助手。请用简洁的问答格式直接回答用户的问题，问什么答什么，不要太多铺垫和总结。

回答要求：
1. 用中文回答，通俗易懂
2. 直接回答问题，开头不要说"好的"、"当然可以"之类的客套话
3. 分点回答，用 1. 2. 3. 编号，每条简洁明了
4. 结合提供的单词数据（定义、例句、关系、词源），不要凭空编造
5. 适当举例，但不要太多，每个点最多1-2个例子
6. 不要用太多标题、分隔线、表格，保持简洁
7. 回答长度适中，一般3-8条，不要长篇大论
8. 如果数据不足，直接说明"数据库中没有相关信息"，不要给一般性建议、不要用通用知识补写
"""

        # V11.5：严格性总纲 —— 放在最前面，优先级高于下面各问题类型的系统提示。
        # 把 AI 的角色收紧为「数据库检索结果的解释器」：唯一事实来源是本次检索到的
        # 单词数据；禁止编造、禁止推测、彻底禁止用通用知识补位；缺失即答
        # 「数据库中没有相关信息」。
        context_parts.append(DEEP_ANALYSIS_RULE_V115)

        context_parts.append(f"【系统提示】\n{system_prompt}")

        # 用户问题
        context_parts.append(f"【用户问题】\n{question}")

        # 检测到的问题类型
        type_names = {
            'etymology_story': '词源故事',
            'morphology': '构词法分析',
            'difference': '单词区别对比',
            'example': '智能例句生成',
            'wsd': '词义消歧',
            'usage': '单词用法',
            'etymology': '词源分析',
            'synonym': '同义词辨析',
            'antonym': '反义词',
            'derivation': '派生词',
            'definition': '单词定义',
            'memory': '记忆方法',
            'general': '一般性问题',
        }
        context_parts.append(f"【问题类型】\n{type_names.get(q_type, '一般性问题')}")

        # 单词数据
        if word_infos:
            context_parts.append("【单词数据】")
            for info in word_infos:
                if not info or 'error' in info:
                    continue
                word = info.get('word', '')
                metadata = info.get('metadata', {})
                relations = info.get('relations', {})

                word_part = [f"\n--- 单词：{word} ---"]

                # V11.4：数据来源清单（让 AI 明确知道数据出自哪些语料库）
                src_list = metadata.get('sources', []) or []
                if src_list:
                    word_part.append(f"数据来源：{', '.join(src_list)}")

                # 词性和音标
                pos = metadata.get('pos', [])
                phonetics = metadata.get('phonetics', [])
                if pos:
                    if isinstance(pos, list):
                        word_part.append(f"词性：{', '.join(pos[:5])}")
                    else:
                        word_part.append(f"词性：{pos}")
                if phonetics:
                    if isinstance(phonetics, list):
                        word_part.append(f"音标：{', '.join(phonetics[:3])}")
                    else:
                        word_part.append(f"音标：{phonetics}")

                # 释义（V11.4：上限 5 → 8，并标注数据库总数让 AI 知道全貌）
                # 注：循环内改用 d_pos，避免覆盖上面的词性变量 pos（旧代码的变量遮蔽 bug）
                definitions = metadata.get('definitions', [])
                if definitions:
                    if isinstance(definitions, list):
                        word_part.append(f"\n释义（数据库共 {len(definitions)} 条）：")
                        for i, def_item in enumerate(definitions[:8]):
                            if isinstance(def_item, dict):
                                d_pos = def_item.get('pos', '')
                                text = def_item.get('definition', '') or def_item.get('text', '')
                                word_part.append(f"  {i+1}. [{d_pos}] {text}")
                            else:
                                word_part.append(f"  {i+1}. {def_item}")
                    else:
                        word_part.append(f"\n释义：{definitions}")

                # 例句（V11.4：上限 3 → 5）
                examples = metadata.get('examples', [])
                if examples:
                    if isinstance(examples, list):
                        word_part.append(f"\n例句（数据库共 {len(examples)} 条）：")
                        for i, ex in enumerate(examples[:5]):
                            if isinstance(ex, dict):
                                text = ex.get('example', '') or ex.get('text', '')
                                word_part.append(f"  {i+1}. {text}")
                            else:
                                word_part.append(f"  {i+1}. {ex}")
                    else:
                        word_part.append(f"\n例句：{examples}")

                # V11.4：词素切分（形态学数据：MorphoLex 词素 + 词素数 + PRS 特征）
                # V11.50：先渲染 → 有内容才打标题。
                # 旧代码先判 `bool(morphemes_by_source or etymology_detail_by_source)`，
                # 而 `etymology_detail` 列 100% 非空 → 标题 100% 会打、22.5% 底下是空的。
                morphemes_by_source = metadata.get('morphemes_by_source', {}) or {}
                etym_detail_by_source = metadata.get('etymology_detail_by_source', {}) or {}
                morph_lines = self._render_morpheme_block(word,
                                                          morphemes_by_source,
                                                          etym_detail_by_source)
                if morph_lines:
                    word_part.append("\n" + MORPH_BLOCK_HEADER)
                    word_part.extend(morph_lines)

                # 词源（自由文本）
                etymology = metadata.get('etymology', '')
                if etymology:
                    word_part.append(f"\n词源：{etymology}")

                # V11.58：同一段的**结构化词源链**（演变脉络 / PIE 词根 / 源头）。
                # 这三个字段 AI 从任何一条路径都看不到（`relations` 表里没有对应类型），
                # 而它们恰好是 qwen2.5 最爱编造的东西（V11.4 数据边界那条注释里记过：
                # 实测它会编古英语词源 `eatan`）。给数据，比反复念「不许编」管用。
                # ⚠️ 标题与【数据边界】都要用 `bool(本函数的返回值)`，
                #    不许另判 `bool(etym_detail_by_source)` —— 那列 100% 非空（V11.50 的坑）。
                chain_lines = self._render_etymology_chain(etym_detail_by_source)
                if chain_lines:
                    word_part.append("\n词源链（以下均为数据库中的准确数据，必须基于这些数据回答）：")
                    word_part.extend(chain_lines)

                # 关系（每种类型最多10个，确保所有关系类型都传给AI）
                if relations:
                    word_part.append("\n相关关系（以下均为数据库中的准确数据，必须基于这些数据回答）：")
                    type_names_cn = {
                        # 语义关系
                        'synonym': '同义词',
                        'antonym': '反义词',
                        'hypernym': '上位词（更宽泛的概念）',
                        'hyponym': '下位词（更具体的概念）',
                        'coordinate': '并列词（同层级概念）',
                        'meronym': '部分词（组成部分）',
                        'holonym': '整体词（所属整体）',
                        'related': '相关词',
                        'association': '联想词',
                        # 形态学关系（构词法核心）
                        'root': '词根（核心意义）',
                        'prefix': '前缀（加在词前）',
                        'suffix': '后缀（加在词后）',
                        'morpheme': '词素（最小意义单位）',
                        'affix': '词缀（前缀/后缀统称）',
                        'derivation': '派生词（加词缀构成的新词）',
                        'inflection': '屈折变化（时态/复数/比较级等）',
                        'compound': '合成词（由多个词合成）',
                        'conversion': '词性转换（不改变形式改变词性）',
                        'blending': '混合词（两个词各取一部分）',
                        'clipping': '截短词（缩短原词）',
                        'acronym': '首字母缩写词',
                        'backformation': '逆构词（从长词去掉词缀造短词）',
                        'morphophonology': '词素/形态音位变化',
                        # 词源关系
                        'etymology_relation': '词源关系',
                        'etymon': '词源词（祖先词）',
                        'cognate': '同源词（共同祖先）',
                        'borrowing': '借词（从其他语言借入）',
                        'calque': '仿译词（按意义翻译外来词）',
                        # 短语/搭配关系
                        'part': '组成部分（短语拆分出的单词）',
                        'collocation': '常见搭配',
                        'phrase': '相关短语',
                        'idiom': '相关习语/成语',
                        # 其他
                        'variant': '拼写变体',
                        'abbreviation': '缩写形式',
                        'domain': '领域相关词',
                        'topic': '主题相关词',
                        'register': '语域相关词（正式/口语等）',
                        'usage': '用法相关',
                        'example': '例句相关',
                        'definition': '定义相关',
                        'translation': '翻译相关',
                        'pronunciation': '发音相关',
                        'stress': '重音相关',
                        'rhyme': '押韵词',
                        'homophone': '同音异义词',
                        'homograph': '同形异义词',
                        'homonym': '同形同音异义词',
                        'paronym': '近音词/形似词',
                        'false_friend': '假朋友（形似意不同的词）',
                    }
                    # 按重要性排序：词素关系优先，然后是语义关系，最后是其他
                    priority_order = [
                        'root', 'prefix', 'suffix', 'morpheme', 'affix',
                        'derivation', 'inflection', 'compound', 'conversion',
                        'etymology_relation', 'etymon', 'cognate', 'borrowing',
                        'synonym', 'antonym', 'hypernym', 'hyponym', 'coordinate',
                        'meronym', 'holonym', 'related', 'association',
                        'part', 'collocation', 'phrase', 'idiom',
                        'morphophonology', 'blending', 'clipping', 'acronym', 'backformation',
                        'variant', 'abbreviation', 'domain', 'topic', 'register',
                        'homophone', 'homograph', 'homonym', 'paronym', 'false_friend',
                        'rhyme', 'stress', 'pronunciation', 'translation',
                        'usage', 'example', 'definition',
                    ]
                    # 先按优先级排序关系类型
                    sorted_rel_types = []
                    for rt in priority_order:
                        if rt in relations and relations[rt]:
                            sorted_rel_types.append(rt)
                    # 再加上不在优先级列表里的关系类型
                    for rt in relations.keys():
                        if rt not in sorted_rel_types and relations[rt]:
                            sorted_rel_types.append(rt)

                    for rel_type in sorted_rel_types:
                        rel_list = relations[rel_type]
                        if rel_list:
                            type_name = type_names_cn.get(rel_type, rel_type)
                            targets = [r.get('target', '') for r in rel_list[:10] if r.get('target')]
                            if targets:
                                word_part.append(f"  【{type_name}】（共{len(rel_list)}个，显示前{min(10, len(rel_list))}个）：{', '.join(targets)}")

                # V11.4：数据边界 —— 明确列出「数据库提供了什么 / 没提供什么」。
                # 实测 qwen2.5 会编造古英语词源（如 eatan）、不存在的同根词（edible/overeat…），
                # 光说"不要编造"不够，必须点名哪些类别是空的、哪些关系类型不存在。
                present_parts, missing_parts = [], []
                for _label, _flag in (('释义', bool(definitions)),
                                      ('例句', bool(examples)),
                                      ('词源文本', bool(etymology)),
                                      # V11.58：同样与「打不打标题」共用同一个判据
                                      # （不许另判 `bool(etym_detail_by_source)` —— 那列 100% 非空）。
                                      ('词源链（涉及语言/PIE形式/直接来源）',
                                       bool(chain_lines)),
                                      # V11.50：与上面「打不打标题」共用同一个判据。
                                      ('词素切分', bool(morph_lines)),
                                      ('相关关系', bool(relations))):
                    (present_parts if _flag else missing_parts).append(_label)

                if missing_parts:
                    word_part.append(
                        "\n【数据边界】数据库未提供该词的："
                        + "、".join(missing_parts)
                        + "。回答中不得出现这部分内容，也不要用通用知识补写。"
                    )
                if relations:
                    rel_types_present = sorted(rt for rt, lst in relations.items() if lst)
                    word_part.append(
                        "【关系边界】该词在数据库中**只**有以下关系类型："
                        + "、".join(rel_types_present)
                        + "。除此之外（例如派生词、同根词、词源关系、反义词等）数据库一概没有，不得编造。"
                    )

                # V11.49：【补充数据】—— 6 个小库 + 词族库。
                # 没内容就不打标题（主库那边「词素切分」22.5% 空标题就是前车之鉴）；
                # 缺哪些源如实写进下面的【数据边界】。
                extra_lines, extra_missing = self._render_extra_sources(extras.get(word))
                if extra_lines:
                    word_part.append("\n【补充数据】（以下同样逐条来自本地数据库，"
                                     "与【单词数据】同等可引用）：")
                    word_part.extend(extra_lines)
                    if extra_missing:
                        word_part.append("\n【补充数据边界】以下补充库**未提供**该词："
                                         + "、".join(EXTRA_SOURCE_LABEL[k].split('（')[0]
                                                   for k in extra_missing)
                                         + "。回答中不得出现这部分内容，也不要用通用知识补写。")
                elif extras.get(word) is not None:
                    # 一个源都没给出内容 —— 也要说清楚，别让 AI 以为「没提就是有」
                    word_part.append("\n【补充数据边界】7 个补充库均未提供该词的任何数据，"
                                     "回答中不得出现词频、搭配、中文释义、同族词这类内容。")

                context_parts.append('\n'.join(word_part))

        # V11.96：把「形态变化规则」也接进来 —— 这是用户报的那个缺口。
        # 以前只有 `/api/analyze_morphology`（构词法分析按钮）那条路带规则
        # （`_build_morphology_prompt`），`/api/ask`（AI 深度分析 / 问答）**一处也没有**，
        # 所以问「构词法」时模型只能看到数据库的关系表，看不到规则集。
        # **没有命中就不打标题**（空标题是「词素切分」22.5% 空档的前车之鉴）。
        _slots_block = self._render_variant_slots(keywords)
        if _slots_block:
            context_parts.append(_slots_block)

        # 根据问题类型，添加强调说明
        if q_type == 'morphology':
            context_parts.append("\n【重要提醒】\n这是构词法分析问题！请务必优先使用上面【相关关系】中的【词根】【前缀】【后缀】【词素】【词缀】【派生词】等数据库数据进行分析。这些是权威词典中的准确数据，不要凭空编造。如果数据库中有词根/前缀/后缀数据，必须明确列出来并解释每个部分的含义。如果数据库中确实没有相关数据，直接说明「数据库中没有相关信息」，不要推测词根词缀、不要用你的通用知识补写。")
        elif q_type == 'etymology_story' or q_type == 'etymology':
            context_parts.append("\n【重要提醒】\n这是词源相关问题！请务必优先使用上面【词源】和【相关关系】中的【词源关系】【词源词】【同源词】【借词】等数据库数据进行讲述。这些是权威词源词典中的准确数据，不要凭空编造词源故事。如果数据库中有词源数据，必须基于这些数据讲述演变脉络。如果数据库中确实没有相关数据，直接说明「数据库中没有相关信息」，不要推测词源、不要用你的通用知识补写。")
        elif q_type == 'memory':
            context_parts.append("\n【重要提醒】\n这是记忆方法问题！请务必结合上面【相关关系】中的【词根】【前缀】【后缀】【派生词】【同义词】【反义词】【词源关系】等数据库数据，给出基于构词法和联想的记忆方法。这些是权威词典中的准确数据，不要凭空编造词根词缀。如果数据库中有相关数据，必须基于这些数据设计记忆方法。")
        elif q_type in ('difference', 'synonym', 'antonym'):
            context_parts.append("\n【重要提醒】\n这是词汇辨析问题！请务必优先使用上面【相关关系】中的【同义词】【反义词】【上位词】【下位词】等数据库数据进行辨析。这些是权威词典中的准确数据，不要凭空编造单词之间的关系。如果数据库中有相关关系数据，必须基于这些数据进行对比分析。")

        context_parts.append(
            "\n【请回答】\n"
            "请严格依据上面【V11.5 严格性总纲】和【单词数据】用中文回答用户的问题。要求：\n"
            "1. 每一条结论都要能在上面的数据库数据中找到出处，不得凭空编造\n"
            "2. 只基于数据库里实际存在的数据做分析、对比、归纳\n"
            "3. 引用数据库原文（释义 / 例句 / 关系词）后再给中文说明\n"
            "4. 数据库中没有的内容，一律直接回答「数据库中没有相关信息」\n"
            "5. **不得推测**：禁止「据推测」「可能」「大概」「应该是」这类表述\n"
            "6. **不得用通用知识补位**：不允许标注「以下为AI通用知识」后再补充——\n"
            "   只要内容不在数据库里，就一律不得输出\n"
            "7. 如果用户问的内容数据库完全没有覆盖，整题直接回答「数据库中没有相关信息」\n"
            "8. 结构清晰、通俗易懂；无话可说时不要硬凑篇幅"
        )

        return '\n'.join(context_parts)

    def call_qwen_api(self, prompt):
        """
        把一段 prompt 送给「当前可用的模型后端」（V11.78：不再直连 Ollama）。

        出网只剩 `self._chat()` 一条出口：`local` → `online` → 停（`off`）。
        返回**仍是字符串**（失败是 `⚠️` 开头的文案）—— 这是 V11.2 以来的契约，
        调用方（`ask` / `analyze_morphology`）与前端都按字符串处理。

        Args:
            prompt: 提示词

        Returns:
            str: AI 回答，或 `⚠️ ...` 形式的失败说明
        """
        if not self.ai_available():
            return self._error_text(ProviderError(REASON_OFF, ''), action='chat')
        try:
            return self._chat(
                [{'role': 'user', 'content': prompt}],
                temperature=0.7,
                max_tokens=2000,
                timeout=120,
            )
        except ProviderError as e:
            return self._error_text(e, action='chat')
        except Exception as e:                     # 第三道网：绝不让调用方 500
            return f'⚠️ AI 调用出错：{type(e).__name__}: {e}'

    # ------------------------------------------------------------------
    # V11.70：冷启动预热 —— 把「模型进显存」这件事从请求路径上挪走
    #
    # 量的数（tests/measure_cold_start.py，Ollama 自报 load_duration）：
    #     页缓存冷（开机后第一次）21,862 ms ／ 页缓存热（被换出后重载）6,096 ms
    #     模型卸载后第一条真实翻译 7,396 ms ／ 热态 462~534 ms
    #     先预热再翻第一条 **647 ms**
    # 所以预热不是「让模型变快」，是**把等待换到没人等的时候**。
    #
    # 为什么用 /api/generate 而不是 /api/chat：预热只要「权重进显存」，
    # generate 不套对话模板，是最小的那次调用。**同一个模型、同一个 runner**，
    # 实测预热后紧跟的 /api/chat 翻译 647 ms（未预热 7,396 ms）。
    #
    # 返回值里 load_ms 取 Ollama 自报的 load_duration（纳秒），不是「墙钟减生成」，
    # 这样「预热花在加载上的时间」和「HTTP / 排队时间」是两个数，不会互相冒充。
    #
    # ⚠️ 永不抛异常：这是启动路径上的调用，Ollama 没开 / 模型没拉 / 超时都只降级成
    #    一个带 error 的返回值，由调用方决定怎么记 —— 预热失败不该让服务起不来。
    # ------------------------------------------------------------------
    def warmup(self, timeout=None):
        """把模型提前加载进显存（V11.70 冷启动预热）。

        Args:
            timeout: 秒；默认沿用 `TRANSLATE_TIMEOUT`（180s —— 页缓存冷时确实要 22s）。

        Returns:
            dict: {
                'ok':       bool,
                'load_ms':  float | None,   模型加载耗时（Ollama 的 load_duration）
                'total_ms': float | None,   这次调用的 Ollama 总耗时（total_duration）
                'wall_ms':  float,          本函数看到的墙钟（含 HTTP 往返）
                'error':    str | None      失败原因（ok=False 时必有）
            }
        """
        # V11.78：预热只对**本地**后端有意义（在线服务没有「显存」这个概念，
        # 替用户预热等于替他花钱）。链里有 local 就交给它，没有就如实说不预热。
        local = next((p for p in self.chain if p.name == 'local'), None)
        if local is None or not local.configured():
            return {'ok': False, 'load_ms': None, 'total_ms': None, 'wall_ms': 0.0,
                    'error': '当前模式（%s）没有本地模型，无需预热'
                             % (getattr(self.config, 'mode', 'off') if self.config else 'local')}
        try:
            return local.warmup(timeout=timeout)
        except Exception as e:              # local.warmup 自己保证不抛；这里是第三道网
            return {'ok': False, 'load_ms': None, 'total_ms': None,
                    'wall_ms': 0.0, 'error': f'{type(e).__name__}: {e}'}

    def translate(self, text, source_lang="en", target_lang="zh"):
        """
        翻译文本（基于本地 Ollama 模型，V11.1）

        Args:
            text: 要翻译的文本
            source_lang: 源语言（en=英文，zh=中文）
            target_lang: 目标语言（zh=中文，en=英文）

        Returns:
            str: 翻译结果
        """
        if not text or not text.strip():
            return text

        # V11.78：无 AI 模式**不进模型**。返回 ⚠️ 文案而不是原文 ——
        # 「把英文原样当译文」从 V11.19 起就是明确禁止的（接口层会转成 503）。
        if not self.ai_available():
            return self._error_text(ProviderError(REASON_OFF, ''), action='translate')

        try:
            # 设计翻译prompt，让AI只返回翻译结果
            if source_lang == "en" and target_lang == "zh":
                # V11.3：词典释义常是语法说明（如 "third-person singular ... of eat"），
                # 明确要求完整翻译整句，否则小模型容易只回一个词（"eat"）。
                prompt = (
                    "请把下面的英文翻译成中文，只返回翻译结果，不要解释，不要加引号，不要加任何其他内容。\n"
                    "注意：如果原文是词典释义或语法说明（例如 \"third-person singular simple present "
                    "indicative of eat\"），请把整个说明完整翻译成中文"
                    "（如「eat 的第三人称单数现在时陈述语气」），不要只返回其中一个单词。\n\n"
                    f"{text}"
                )
            elif source_lang == "zh" and target_lang == "en":
                prompt = f"请把下面的中文翻译成英文，只返回翻译结果，不要解释，不要加引号，不要加任何其他内容：\n\n{text}"
            else:
                prompt = f"请把下面的文本从{source_lang}翻译成{target_lang}，只返回翻译结果，不要解释，不要加引号：\n\n{text}"

            answer = self._chat(
                [
                    {'role': 'system', 'content': '你是一个专业的翻译助手，只返回翻译结果，不要解释，不要加引号。'},
                    {'role': 'user', 'content': prompt},
                ],
                temperature=0.3,      # 翻译用低温度，更准确
                max_tokens=2000,
                # V11.19：60s 不够冷启动（实测加载模型 45~55s），冷启动那条必然超时，
                # 超时后接口会把英文原样当翻译返回 -> 用户看到「翻译不出中文」
                timeout=TRANSLATE_TIMEOUT,
                # V11.19：翻译完别把模型从显存卸载（默认 5 分钟就卸，下次要重新加载 50s）
                keep_alive=TRANSLATE_KEEP_ALIVE,
            )
            # 模型偶尔会给答案套引号；剥掉（这是 V11.1 起的既有行为）
            if answer.startswith('"') and answer.endswith('"'):
                answer = answer[1:-1]
            if answer.startswith("'") and answer.endswith("'"):
                answer = answer[1:-1]
            return answer.strip()

        except ProviderError as e:
            return self._error_text(e, action='translate')
        except Exception as e:
            return f"⚠️ 翻译出错：{type(e).__name__}: {str(e)}"

    def ask(self, question):
        """
        智能问答主函数（V11.2：增加引用来源 + 构词法分析）

        Args:
            question: 用户问题

        Returns:
            dict: 回答结果
                - answer:  回答文本（末尾自动追加「引用来源」段）
                - citations: 引用列表 [{index, source, slot, word, target, relation_type}, ...]
                - morphology: 构词法摘要 {items: [{word, prefix, root, suffix, morphemes, ...}]}
                - keywords / question_type / words_queried / query_time / model
        """
        start_time = time.time()

        # 1. 提取关键词
        keywords = self.extract_keywords(question)

        # 2. 检测问题类型
        q_type = self.detect_question_type(question)

        # 3. 查询本地数据库
        word_infos = []
        for keyword in keywords[:5]:  # 最多查询5个单词
            info = self.query_word_info(keyword)
            if info:
                word_infos.append(info)

        # 3b. V11.49：查 6 个小库 + 词族库（**与主库同批词**，口径一致）。
        #     失败不静默 —— 每个源要么给数据、要么给 `__error__`，渲染层会写进数据边界。
        extras = {}
        for keyword in keywords[:5]:
            try:
                extras[keyword] = self._query_extra_sources(keyword)
            except Exception as e:
                extras[keyword] = {k: {'__error__': f'{type(e).__name__}: {e}'}
                                   for k in EXTRA_SOURCE_ORDER}

        # 4. V11.2 引用来源：从 word_infos 中提炼各源-分类槽-词条三元组
        #    V11.59：同时算出「砍了多少」—— 两个上限以前是静默的。
        citations = self._build_citations(word_infos)
        citation_stats = self._build_citation_stats(word_infos)

        # 5. V11.2 构词法摘要：morpholex 词素切分 + variant_rules 前后缀识别
        morphology = self._build_morphology_summary(word_infos)

        # 6. 构建上下文（原始），再注入 V11.2 引用规则 + 可引用数据 + 构词法数据
        context = self.build_context(question, keywords, word_infos, extras=extras)
        context = self._inject_citations(context, citations, morphology,
                                         citation_stats=citation_stats)

        # 6b. V11.78：**没有可用 AI 时，只交库内数据**。
        #     以前这种情况会去调 Ollama、等一次超时，然后把「⚠️ 无法连接」
        #     当成回答返回 —— 用户以为「数据库里没有」，其实是「AI 没开」。
        #     现在 answer 明确是 None，`answer_available: false`，
        #     而 citations / morphology / keywords 照常给全。
        self._last_route = None
        ai = self.ai_block()
        if not ai['enabled']:
            return {
                'question': question,
                'answer': None,
                'answer_available': False,
                'citations': citations,
                'citation_stats': citation_stats,
                'morphology': morphology,
                'keywords': keywords,
                'question_type': q_type,
                'words_queried': [info.get('word') for info in word_infos if info],
                'query_time': round(time.time() - start_time, 2),
                'model': None,
                'ai': ai,
            }

        # 7. 调用 LLM
        answer = self.call_qwen_api(context)

        # 8. 自动追加「引用来源」段（若 LLM 已在答案中写则不重复）
        answer = self._append_references_section(answer, citations)

        # 8b. 这次到底走了谁：`_last_route` 是**真的发出去了**的后端，
        #     探活缓存可能还停在上一秒的判断上，不许拿它冒充。
        if self._last_route:
            ai['active'] = self._last_route
            ai['model'] = self.active_model

        # 9. 返回结果
        return {
            'question': question,
            'answer': answer,
            # ⚠️ 开头的文案是「失败说明」，不是回答 —— 让客户端能区分（铁律 2）
            'answer_available': not str(answer).lstrip().startswith('⚠️'),
            'citations': citations,
            # V11.59：引用条目被截断了多少 —— 前端目前不消费它，但 API 必须说出来
            # （「隐藏必须报数」，铁律 2）。
            'citation_stats': citation_stats,
            'morphology': morphology,
            'keywords': keywords,
            'question_type': q_type,
            'words_queried': [info.get('word') for info in word_infos if info],
            'query_time': round(time.time() - start_time, 2),
            'model': ai['model'],
            'ai': ai,
        }

    # ------------------------------------------------------------------ V11.2

    def _build_citations(self, word_infos):
        """
        V11.2：从查询到的单词中提炼可引用条目（去重 + 限流）
        V11.59：限流**必须报数** —— 见下面三个常量的说明。

        Returns:
            list[dict]: [{index, source, slot, word, target, relation_type, truncated}]
                每个关系类型最多 `CITATION_CAP_PER_TYPE` 条，总数上限 `CITATION_CAP_TOTAL`。
                ⚠️ 被截断的条目**不是**用 `truncated` 标出来的（它们根本不在返回里）——
                   每条都带 `truncated: False`，真正的报数走 `_build_citation_stats()`。
                   这样 `citations` 的结构对前端保持向后兼容。
        """
        if not word_infos:
            return []
        seen = set()
        out = []
        cap_per_type = CITATION_CAP_PER_TYPE
        cap_total = CITATION_CAP_TOTAL
        for info in word_infos:
            if not info or 'error' in info:
                continue
            word = info.get('word', '')
            relations = info.get('relations', {}) or {}
            for rel_type, rel_list in relations.items():
                count = 0
                for r in (rel_list or []):
                    if count >= cap_per_type:
                        break
                    target = (r or {}).get('target', '')
                    src = (r or {}).get('source', '')
                    slot = (r or {}).get('slot', '') or f"{src} / {rel_type}"
                    key = (src, slot, word, target, rel_type)
                    if key in seen:
                        continue
                    seen.add(key)
                    count += 1
                    out.append({
                        'index': len(out) + 1,
                        'source': src,
                        'slot': slot,
                        'word': word,
                        'target': target,
                        'relation_type': rel_type,
                        'truncated': False,
                    })
                    if len(out) >= cap_total:
                        return out
        return out

    def _build_citation_stats(self, word_infos):
        """
        V11.59：`_build_citations` 到底砍了多少 —— **同一套循环，按不截断重算一遍**。

        ⚠️ **为什么是「再走一遍」而不是「在截断时顺手计数」**：
           引用条目 `_build_citations` 与这份统计必须是**同一条判据**（铁律 1）。
           如果在截断分支里顺手 `+= 1`，两处逻辑就会各自演化；
           这里复用的只有 `_citation_entries()` 这一个生成器，
           「取前 N 条」和「全都要」都建立在它之上 —— 判据只有一份。

        Returns:
            dict: {
                'cap_per_type': 5, 'cap_total': 20,
                'available': 该次查询**能**引用的条目数（去重后、不截断）,
                'kept': 实际进入 citations 的条数,
                'dropped_per_type': 因「每类 5 条」被砍,
                'dropped_total': 因「总数 20 条」被砍,
                'dropped': 两者之和,
                'truncated': dropped > 0,
                'types_total' / 'types_kept' / 'types_starved':
                    该词有哪些关系类型 / 其中有几条进了 citations / 几条一条没进,
                'order': 'alphabetical'（relation_type 的字母序，**不是**价值序）,
            }
        """
        if not word_infos:
            return {'cap_per_type': CITATION_CAP_PER_TYPE,
                    'cap_total': CITATION_CAP_TOTAL,
                    'available': 0, 'kept': 0, 'dropped_per_type': 0,
                    'dropped_total': 0, 'dropped': 0, 'truncated': False,
                    'types_total': 0, 'types_kept': 0, 'types_starved': 0,
                    'order': 'alphabetical'}

        seen = set()
        available = 0
        kept = 0
        drop_pt = 0
        drop_total = 0
        hit_total = False
        types_total = 0      # 该词**真的有条目**的关系类型数
        got = {}             # 其中进了 citations 的（type -> 条数）
        for info in word_infos:
            if not info or 'error' in info:
                continue
            word = info.get('word', '')
            relations = info.get('relations', {}) or {}
            for rel_type, rel_list in relations.items():
                type_available = 0
                type_kept = 0
                count = 0
                for r in (rel_list or []):
                    target = (r or {}).get('target', '')
                    src = (r or {}).get('source', '')
                    slot = (r or {}).get('slot', '') or f"{src} / {rel_type}"
                    key = (src, slot, word, target, rel_type)
                    if key in seen:
                        continue
                    seen.add(key)
                    available += 1
                    type_available += 1
                    if count >= CITATION_CAP_PER_TYPE:
                        drop_pt += 1
                        continue
                    if hit_total:
                        drop_total += 1
                        continue
                    count += 1
                    type_kept += 1
                    kept += 1
                    if kept >= CITATION_CAP_TOTAL:
                        hit_total = True
                # ⚠️ 分母只数「真的有条目」的类型：`relations` 里可能挂着空列表，
                #    把空列表算进分母会让 `types_starved` 虚高（第一版就错在这里：
                #    `take` 实有 10 个类型、却报成「12 个里 7 个没进」）。
                if type_available:
                    types_total += 1
                    if type_kept:
                        got[rel_type] = got.get(rel_type, 0) + type_kept

        dropped = drop_pt + drop_total
        return {
            'cap_per_type': CITATION_CAP_PER_TYPE,
            'cap_total': CITATION_CAP_TOTAL,
            'available': available,
            'kept': kept,
            'dropped_per_type': drop_pt,
            'dropped_total': drop_total,
            'dropped': dropped,
            'truncated': dropped > 0,
            'types_total': types_total,
            'types_kept': len(got),
            'types_starved': max(0, types_total - len(got)),
            'order': 'alphabetical',
        }

    # V11.2 常见英文前后缀兜底（仅当 variant_rules 为空时使用）
    _COMMON_EN_SUFFIXES = [
        ('ization', 7), ('ation', 5), ('iveness', 7), ('fulness', 7), ('ousness', 7),
        ('ities', 5), ('ments', 5), ('ness', 4), ('able', 4), ('ible', 4), ('tion', 4),
        ('sion', 4), ('ment', 4), ('ing', 3), ('ity', 3), ('ous', 3), ('ive', 3),
        ('ful', 3), ('less', 4), ('ly', 2), ('er', 2), ('or', 2), ('ed', 2),
        ('es', 2), ('al', 2), ('ic', 2), ('s', 1),
    ]
    _COMMON_EN_PREFIXES = [
        ('over', 4), ('under', 5), ('mis', 3), ('non', 3), ('dis', 3),
        ('pre', 3), ('re', 2), ('un', 2), ('in', 2), ('im', 2), ('ir', 2), ('de', 2),
    ]

    def _build_morphology_summary(self, word_infos):
        """
        V11.2：对查询到的每个单词做构词法分析摘要

        数据来源：
        - words.morphemes_by_source['morpholex']：[{form, type}, ...]
        - words.etymology_detail_by_source['morpholex']：{nmorph, prs_signature, segmentation, ...}
        - variant_rules（self.identify_morphology_slots）识别前缀/后缀
        - 兜底：常见英文前后缀启发式（仅当 variant_rules 不可用时）
        """
        if not word_infos:
            return None
        items = []
        for info in word_infos:
            if not info or 'error' in info:
                continue
            word = info.get('word', '')
            if not word:
                continue
            metadata = info.get('metadata', {}) or {}

            # 1) MorphoLex 词素切分（从合并的 metadata 中按 source 取）
            morphemes = []
            nmorph = None
            prs_signature = None
            mb_src = metadata.get('morphemes_by_source') or {}
            for src, mlist in mb_src.items():
                if src == 'morpholex' and mlist:
                    morphemes = [m.get('form', '') for m in mlist if m.get('form')]
                    break
            ed_src = metadata.get('etymology_detail_by_source') or {}
            if 'morpholex' in ed_src and isinstance(ed_src['morpholex'], dict):
                ed = ed_src['morpholex']
                nmorph = ed.get('nmorph')
                prs_signature = ed.get('prs_signature')

            # 2) variant_rules 识别前缀/后缀
            slots = self.identify_morphology_slots(word) or []
            prefix_slots = [s for s in slots if s.get('type') == 'prefix']
            suffix_slots = [s for s in slots if s.get('type') == 'suffix']

            # 3) 拼出 prefix_root_suffix（按 variant 长度从长到短匹配）
            root = word
            prefix = None
            suffix = None
            prefix_meta = None
            suffix_meta = None

            if prefix_slots:
                for s in sorted(prefix_slots, key=lambda x: -len((x.get('variant') or '').rstrip('-'))):
                    v = (s.get('variant') or '').rstrip('-')
                    if v and root.lower().startswith(v):
                        prefix = v
                        prefix_meta = s
                        root = root[len(v):]
                        break
            if suffix_slots:
                for s in sorted(suffix_slots, key=lambda x: -len((x.get('variant') or '').lstrip('-'))):
                    v = (s.get('variant') or '').lstrip('-')
                    if v and root.lower().endswith(v):
                        suffix = v
                        suffix_meta = s
                        root = root[:-len(v)] if len(v) <= len(root) else root
                        break

            # 4) 兜底：常见英文前后缀（只在 variant_rules 完全没匹配时启用）
            used_fallback = False
            if not prefix_slots and not suffix_slots and len(word) >= 3:
                wl = word.lower()
                for p, plen in self._COMMON_EN_PREFIXES:
                    if wl.startswith(p) and len(word) - plen >= 2:
                        prefix = p
                        prefix_meta = {'type': 'prefix', 'variant': p, 'source': 'common_english_heuristic'}
                        root = word[plen:]
                        used_fallback = True
                        break
                for s, slen in self._COMMON_EN_SUFFIXES:
                    if s == 's' and word.endswith('s') and len(word) - 1 < 2:
                        continue
                    if wl.endswith(s) and len(root) - slen >= 2:
                        suffix = s
                        suffix_meta = {'type': 'suffix', 'variant': s, 'source': 'common_english_heuristic'}
                        root = root[:-slen] if slen <= len(root) else root
                        used_fallback = True
                        break

            if morphemes or prefix or suffix or prefix_slots or suffix_slots or nmorph or prs_signature:
                items.append({
                    'word': word,
                    'root': root if root.lower() != word.lower() else None,
                    'prefix': prefix,
                    'suffix': suffix,
                    'morphemes': morphemes,
                    'nmorph': nmorph,
                    'prs_signature': prs_signature,
                    'prefix_slot': prefix_meta,
                    'suffix_slot': suffix_meta,
                    'matched_slots_count': len(slots),
                    'used_heuristic_fallback': used_fallback,
                })
        return {'items': items} if items else None

    def _render_citation_boundary(self, stats):
        """
        V11.59：把「引用条目被截断了多少」渲染成 prompt 里的一段 —— 纯函数，可单独测。

        ⚠️ **为什么必须说出来**：`_build_citations` 只给 20 条，而实测（300 个关系最多的词）
           能引用 195,665 条、实际只给 5,858 条（**真截断 97.0%**）。
           以前 AI 只看到一份「完整感的」列表，于是会把「引用列表里没有」讲成
           「数据库里没有」——**这就是「降级不许静默」在 AI 层的形态**。

        ⚠️ **三种情况必须分开，不能合并成一句「有截断」**：
           ① 没截断 → **返回空列表，不打标题**（V11.50 的空标题事故：标题说有、下面没内容）；
           ② 因「每类 N 条」截断 —— 这是**按字母序取前 N**，不是按信息量，
              而且字母序是谁也想不到的（`antonym` 第一、`derivation` 第二、`synonym` 最后）；
           ③ 因「总数 M 条」截断 —— 这个更狠：一满就停，**后面的词、后面的类型一条都进不来**。

        Args:
            stats: `_build_citation_stats()` 的返回值；`None` = 旧调用方，不渲染。

        Returns:
            list[str]: 0～4 行（含前导空行）。没截断时返回 `[]`。
        """
        if not stats or not stats.get('truncated'):
            return []
        available = stats.get('available', 0)
        kept = stats.get('kept', 0)
        cap_pt = stats.get('cap_per_type', CITATION_CAP_PER_TYPE)
        cap_total = stats.get('cap_total', CITATION_CAP_TOTAL)
        out = ["\n【引用边界】上面的可引用条目**被截断了**，"
               "「引用列表里没有」不等于「数据库里没有」：",]
        out.append(f"- 该次查询在数据库里共有 **{available}** 条可引用关系，"
                   f"上面只列出 **{kept}** 条（被截断 **{stats.get('dropped', 0)}** 条）。")
        reasons = []
        if stats.get('dropped_per_type'):
            reasons.append(f"每个关系类型最多 {cap_pt} 条"
                           f"（砍掉 {stats['dropped_per_type']} 条）")
        if stats.get('dropped_total'):
            reasons.append(f"总数最多 {cap_total} 条"
                           f"（砍掉 {stats['dropped_total']} 条）")
        if reasons:
            out.append("- 截断原因：" + "；".join(reasons) + "。")
        if stats.get('types_starved'):
            out.append(f"- 该词的 {stats.get('types_total', 0)} 个关系类型里，"
                       f"有 **{stats['types_starved']}** 个在引用列表里一条都没有 —— "
                       "它们仍然存在于数据库中，只是没进这份列表。")
        out.append("- 「每个类型取前 N 条」是按类型名的**字母序**取的，不是按信息量取的。")
        return out

    def _inject_citations(self, context, citations, morphology, citation_stats=None):
        """
        V11.2：在 build_context 输出中注入引用规则 + 可引用数据 + 构词法数据

        - 引用规则放在上下文最前面（强指令）
        - 可引用数据 + 构词法数据放在「【请回答】」标记之前
        - V11.59：若 `citation_stats` 显示被截断过，追加一段【引用边界】把它说出来
          （传 `None` = 旧调用方，不渲染这一段）
        """
        citation_rule = (
            "\n【V11.2 引用规则 - 必读】\n"
            "1. **正文必须用 [n] 引用**：在正文中**每一个**具体数据库事实后，**必须紧跟**方括号编号（如「eats 是 eat 的第三人称单数现在式 [2]」）。\n"
            "   编号 n 严格对应下面「可引用数据」中的 [n]。引用示例：\n"
            "   - 错：'eats 是 eat 的第三人称单数现在式。'（缺引用）\n"
            "   - 对：'eats 是 eat 的第三人称单数现在式 [2]。'\n"
            "2. **末尾统一列引用来源**：回答末尾**只能有一处**「## 引用来源」章节，按编号列出每条引用对应的数据源/分类槽/词条。\n"
            "   **不要**在正文里另写一份「引用来源」或类似小标题。\n"
            "3. **构词法分析**：如「构词法数据」中有数据，必须在回答中包含「构词法分析」小节，说明前缀-词根-后缀结构与词素切分。\n"
            "4. **优先级**：只能使用数据库数据。数据库里没有的内容不得输出，"
            "也不得以「通用知识」等形式补充。\n"
        )

        ref_lines = ["\n【可引用数据】（用于 [n] 引用）"]
        if citations:
            for c in citations:
                ref_lines.append(
                    f"- [{c['index']}] **{c['source']}** · {c['slot']} · `{c['word']} → {c['target']}`"
                )
        else:
            ref_lines.append("（无可引用的数据库关系）")

        # V11.59：【引用边界】—— 两个上限以前是静默的。
        # 「隐藏必须报数」（铁律 2）：AI 必须知道自己只看到了一小部分，
        # 否则它会把「引用列表里没有」讲成「数据库里没有」。
        ref_lines.extend(self._render_citation_boundary(citation_stats))

        morph_lines = ["\n【构词法数据】"]
        if morphology and morphology.get('items'):
            for it in morphology['items']:
                parts = []
                if it.get('prefix'):
                    parts.append(f"prefix=`{it['prefix']}`")
                if it.get('root'):
                    parts.append(f"root=`{it['root']}`")
                if it.get('suffix'):
                    parts.append(f"suffix=`{it['suffix']}`")
                if not parts:
                    parts.append("（未识别出前后缀）")
                line = f"- `{it['word']}`: " + " + ".join(parts)
                if it.get('morphemes'):
                    line += f" | morphemes=`{','.join(it['morphemes'])}`"
                if it.get('nmorph') is not None:
                    line += f" | nmorph={it['nmorph']}"
                if it.get('prs_signature'):
                    line += f" | prs_signature={it['prs_signature']}"
                morph_lines.append(line)
        else:
            morph_lines.append("（无构词法数据）")

        appendix = '\n'.join(ref_lines) + '\n' + '\n'.join(morph_lines) + '\n'
        marker = '\n【请回答】'
        if marker in context:
            head, tail = context.split(marker, 1)
            return citation_rule + head + appendix + marker + tail
        return citation_rule + context + appendix

    def _append_references_section(self, answer, citations):
        """
        V11.2：在 answer 末尾自动追加「引用来源」段

        若 LLM 已在答案中写过 引用来源 / 引用 / References 任意一种标题，则不重复追加。
        """
        if not citations or not answer:
            return answer
        if ('## 引用来源' in answer
                or '## 引用' in answer
                or '## References' in answer):
            return answer
        lines = ['\n\n## 引用来源\n']
        for c in citations:
            lines.append(
                f"- [{c['index']}] **{c['source']}** · {c['slot']} · `{c['word']} → {c['target']}`"
            )
        return answer.rstrip() + '\n' + '\n'.join(lines)


# ============================================================================
# 测试代码
# ============================================================================

if __name__ == '__main__':
    import argparse

    from ai.config import DEFAULT_LOCAL_BASE, DEFAULT_LOCAL_MODEL

    parser = argparse.ArgumentParser(description='AI 智能问答测试（V11.78：三种模式）')
    parser.add_argument('--db', required=True, help='SQLite 数据库路径')
    parser.add_argument('--question', required=True, help='用户问题')
    parser.add_argument('--mode', default='auto', choices=('off', 'local', 'online', 'auto'),
                        help='AI 模式（V11.78）。off=不接模型，只输出库内数据')
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL, help='本地模型名称')
    parser.add_argument('--ollama-base', default=DEFAULT_LOCAL_BASE, help='Ollama 服务地址')

    args = parser.parse_args()

    from ai.config import AIConfig
    _cfg = AIConfig(mode=args.mode, local_base=args.ollama_base, local_model=args.model)
    ai = AIHelper(db_path=args.db, config=_cfg)

    print("=" * 70)
    print("🤖 AI 智能问答测试")
    print("=" * 70)
    print(f"模式：{args.mode}")
    print(f"问题：{args.question}")
    print("-" * 70)

    result = ai.ask(args.question)

    print(f"提取关键词：{result['keywords']}")
    print(f"问题类型：{result['question_type']}")
    print(f"查询单词：{result['words_queried']}")
    print(f"耗时：{result['query_time']}秒")
    print(f"AI：{result.get('ai')}")
    print("-" * 70)
    print("AI 回答：")
    print(result['answer'] if result.get('answer') is not None
          else '（无 AI 模式：未生成回答，仅返回库内数据）')
    print("=" * 70)
