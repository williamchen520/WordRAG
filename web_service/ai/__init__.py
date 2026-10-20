# -*- coding: utf-8 -*-
"""AI 能力层（V11.78）：**四态模式 + 统一 Provider 接口 + 降级链**。

这个包只做三件事：

1. `config`  —— 模式与在线配置的**唯一**读取/落盘出口（`ai.json` + 命令行覆盖）
2. `providers` —— `off` / `local` / `online` 三个后端，接口完全相同
3. `resolve` —— 按模式排出降级链，逐个探活，第一个能用的胜出

## 为什么要有它

V11.77 之前，`ai_helper.py` 里**直接写死**了 Ollama：三处出网点
（`call_qwen_api` / `translate` / `warmup`）各自拼 `{ollama_base}/api/xxx`。
于是「换一个后端」这件事只能靠改代码，而「没有后端」这件事**没有表达方式** ——
`AI_HELPER is None` 只在 `ai_helper` 导入失败时成立，`requests` 装了、Ollama 没开，
`AI_HELPER` 照样不是 None，每个请求都要等一次超时才降级。

现在把这三种能力做成**同一形状的三个实现**，调用方只认接口：

    provider.chat(messages, ...)   -> 文本（失败抛 ProviderError）
    provider.probe(timeout)        -> 探活结果（不抛）
    provider.warmup(timeout)       -> 预热结果（不抛）

⚠️ 本包**不碰数据库、不碰 prompt**。它只负责「把这段对话送出去、把文本拿回来」。
"""

from .config import (                      # noqa: F401
    AIConfig,
    MODES,
    DEFAULT_MODE,
    DEFAULT_LOCAL_BASE,
    DEFAULT_LOCAL_MODEL,
    CONFIG_FILENAME,
    PROBE_TIMEOUT,
    TRANSLATE_TIMEOUT,
    TRANSLATE_KEEP_ALIVE,
    load_config,
    save_config,
    apply_cli,
    normalize_mode,
    default_config_path,
)
from .providers import (                   # noqa: F401
    Provider,
    OffProvider,
    LocalProvider,
    OnlineProvider,
    ProviderError,
    build_chain,
    resolve_chain,
    reset_probe_cache,
)

__all__ = [
    'AIConfig', 'MODES', 'DEFAULT_MODE', 'DEFAULT_LOCAL_BASE', 'DEFAULT_LOCAL_MODEL',
    'CONFIG_FILENAME', 'PROBE_TIMEOUT', 'TRANSLATE_TIMEOUT', 'TRANSLATE_KEEP_ALIVE',
    'load_config', 'save_config', 'apply_cli', 'normalize_mode', 'default_config_path',
    'Provider', 'OffProvider', 'LocalProvider', 'OnlineProvider', 'ProviderError',
    'build_chain', 'resolve_chain', 'reset_probe_cache',
]
