# -*- coding: utf-8 -*-
"""三种 AI 后端的**同一形状实现**（V11.78）。

    provider.chat(messages, ...) -> str            失败抛 ProviderError（带 reason）
    provider.probe(timeout)      -> dict           永不抛（探活失败就是数据）
    provider.warmup(timeout)     -> dict           永不抛（预热失败只是降级）
    provider.descriptor()        -> dict           给状态接口的脱敏视图

## 三种实现

| name | 后端 | 协议 | 鉴权 |
|---|---|---|---|
| `off` | 没有后端 | —— | —— |
| `local` | 本机 Ollama | `POST /api/chat`、`GET /api/tags`、`POST /api/generate` | 无 |
| `online` | 任意 OpenAI 兼容服务 | `POST {base}/v1/chat/completions`、`GET {base}/v1/models` | `Authorization: Bearer` |

**不预置任何厂商**：`online` 只认 `base_url`，谁都能接（OpenAI / DeepSeek /
Moonshot / 自己搭的 vLLM / LM Studio / Ollama 的 `/v1`）。所以这里没有
`if vendor == 'xxx'` 这种分支，也不该有 —— 换后端只改配置，不改代码。

## 降级链

`build_chain()` 按模式排顺序，`resolve_chain()` 逐个探活，**第一个 ready 的胜出**：

    off     -> [off]
    local   -> [local, online, off]
    online  -> [online, local, off]
    auto    -> [local, online, off]

`off` 永远在最后，所以「全部不可用」必然落到 `off`，**不会抛异常、不会挂起**。

⚠️ 探活是**真探活**（打一次 `GET /api/tags` 或 `GET /v1/models`），不是回显配置。
`check_ai_modes.py` §6 用假服务端钉死这一条：服务关掉时 `ready` 必须变 False。
"""

import time
from urllib.parse import urlparse

try:
    import requests
except ImportError:                                     # pragma: no cover
    requests = None

from .config import (
    MODE_OFF,
    PROBE_TIMEOUT,
    TRANSLATE_KEEP_ALIVE,
    TRANSLATE_TIMEOUT,
)

# `ProviderError.reason` 里表示「没有 AI」的那个值。
# 与 `OffProvider.name` 同值不同域：一个是**失败原因**，一个是**后端名字**。
# 单独给常量是为了不写裸字面量（`check_db_switch` 会把手写的 `== 'off'` 判成越界）。
REASON_OFF = MODE_OFF

# 探活结果缓存：同一个后端 10 秒内只打一次。
# 为什么需要：前端一进页面就打 `/api/ai/status`，切个标签页又打一次；
# 每次都真连 1.5s 的话，探活本身就成了负担。10s 是个折中 ——
# 比人的「我刚启动了 Ollama，怎么还没好」短，比「刷新十次打十次」长。
PROBE_TTL = 10.0
_PROBE_CACHE = {}
_PROBE_LOCK = None


def _lock():
    """懒创建锁（模块导入时不碰 threading，纯函数测试更好写）。"""
    global _PROBE_LOCK
    if _PROBE_LOCK is None:
        import threading
        _PROBE_LOCK = threading.Lock()
    return _PROBE_LOCK


def reset_probe_cache():
    """清空探活缓存（守卫用；改配置后也应清一次）。"""
    with _lock():
        _PROBE_CACHE.clear()


# ============================================================================
# 错误
# ============================================================================
class ProviderError(Exception):
    """一次 AI 调用失败。`reason` 是**机读**的分类，`message` 是给人看的。

    reason 取值（唯一实现，别在调用方再写字符串判断）：

        off            当前就是无 AI 模式，没有任何后端
        no-requests    `requests` 没装
        not-configured 这个后端没配起来（在线缺 base_url / model）
        unreachable    连不上（服务没起 / 端口不对 / 本机代理拦了）
        timeout        连上了但超时
        auth           鉴权失败（401 / 403）
        http           其它状态码
        empty          返回 200 但内容是空的
    """

    __slots__ = ('reason', 'message', 'provider', 'status')

    def __init__(self, reason, message, provider=None, status=None):
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.provider = provider
        self.status = status

    def __str__(self):
        return self.message


# ============================================================================
# HTTP 小工具
# ============================================================================
LOOPBACK_HOSTS = ('127.0.0.1', 'localhost', '::1', '0.0.0.0')


def is_loopback_url(url):
    host = (urlparse(url or '').hostname or '').lower()
    return host in LOOPBACK_HOSTS


def _session_for(url):
    """给这次请求一个 Session；**环回地址一律不走系统代理**。

    这条踩过：本机开着代理时，`urllib`/`requests` 会把 `127.0.0.1:11434`
    也送到代理上，于是「Ollama 明明开着」却一直 `unreachable`，
    然后整站静默降级成无 AI —— 从日志上看和「没装 Ollama」一模一样。
    `trust_env = False` 就是关掉「读环境变量里的代理设置」。
    """
    if requests is None:
        raise ProviderError('no-requests', 'requests 库未安装')
    s = requests.Session()
    if is_loopback_url(url):
        s.trust_env = False
    return s


def _post(url, payload, timeout, headers=None):
    """POST JSON，把 requests 的异常统一翻译成 ProviderError。"""
    sess = _session_for(url)
    try:
        return sess.post(url, json=payload, timeout=timeout, headers=headers or {})
    except requests.exceptions.ConnectionError:
        raise ProviderError('unreachable', '无法连接 %s' % url)
    except requests.exceptions.Timeout:
        raise ProviderError('timeout', '请求超时（>%ss）：%s' % (timeout, url))
    except requests.exceptions.RequestException as e:
        raise ProviderError('unreachable', '%s: %s' % (type(e).__name__, e))
    finally:
        # 每次调用一个 Session 却不关，连接池/句柄只能等 GC；高频翻译时是纯浪费。
        sess.close()


def _get(url, timeout, headers=None):
    """GET，异常语义同 `_post`。"""
    sess = _session_for(url)
    try:
        return sess.get(url, timeout=timeout, headers=headers or {})
    except requests.exceptions.ConnectionError:
        raise ProviderError('unreachable', '无法连接 %s' % url)
    except requests.exceptions.Timeout:
        raise ProviderError('timeout', '请求超时（>%ss）：%s' % (timeout, url))
    except requests.exceptions.RequestException as e:
        raise ProviderError('unreachable', '%s: %s' % (type(e).__name__, e))
    finally:
        sess.close()


def _probe_error_dict(provider_name, detail, reason='unreachable'):
    return {'ready': False, 'reachable': False, 'reason': reason,
            'detail': detail, 'model_pulled': None,
            'provider': provider_name, 'ms': None}


# ============================================================================
# 基类
# ============================================================================
class Provider:
    """后端基类：三个方法 + 一份描述。子类改 `name` / 协议。"""

    name = 'base'
    label = '基类'
    auth_required = False

    def __init__(self, base_url='', model='', api_key=''):
        self.base_url = (base_url or '').rstrip('/')
        self.model = (model or '').strip()
        self.api_key = api_key or ''

    # ---------------------------------------------------------------- 能力
    def configured(self):
        """这个后端配得起来吗（`off` 永远 True —— 它不需要任何外部条件）。"""
        return True

    def descriptor(self):
        """脱敏描述（**不含 key**）。"""
        return {
            'name': self.name,
            'label': self.label,
            'base_url': self.base_url,
            'model': self.model or None,
            'auth_required': self.auth_required,
            'configured': self.configured(),
        }

    def cache_key(self):
        return (self.name, self.base_url, self.model)

    # ---------------------------------------------------------------- 接口
    def chat(self, messages, temperature=0.3, max_tokens=2000,
             timeout=None, keep_alive=None):
        raise NotImplementedError

    def probe(self, timeout=PROBE_TIMEOUT):
        return _probe_error_dict(self.name, '该后端不支持探活', 'unsupported')

    def warmup(self, timeout=None):
        return {'ok': False, 'load_ms': None, 'total_ms': None, 'wall_ms': 0.0,
                'error': '%s 没有本地模型可预热' % self.label}

    def __repr__(self):                                  # pragma: no cover
        return '<%s %s %s>' % (type(self).__name__, self.base_url, self.model)


# ============================================================================
# 1) 无 AI
# ============================================================================
class OffProvider(Provider):
    """无 AI：**什么都发不出去**，但整个服务照常可用。

    它存在的意义不是「占位」，而是让降级链有一个**一定成功**的终点：
    `resolve_chain()` 找不到任何可用后端时返回它，调用方拿到的是
    「没有 AI」这个事实，而不是一个异常。
    """

    name = 'off'
    label = '无 AI'
    auth_required = False

    def __init__(self):
        super().__init__('', '', '')

    def configured(self):
        return True

    def chat(self, messages, temperature=0.3, max_tokens=2000,
             timeout=None, keep_alive=None):
        raise ProviderError(REASON_OFF, '当前为无 AI 模式（mode=off），没有可用的模型后端',
                            provider=self.name)

    def probe(self, timeout=PROBE_TIMEOUT):
        """无 AI 模式不需要探测 —— 但也不许报 `ready`（那等于假装有后端）。"""
        return {'ready': False, 'reachable': False, 'reason': 'mode-off',
                'detail': '无 AI 模式：不连接任何模型服务', 'model_pulled': None,
                'provider': self.name, 'ms': 0.0}

    def warmup(self, timeout=None):
        return {'ok': False, 'load_ms': None, 'total_ms': None, 'wall_ms': 0.0,
                'error': '无 AI 模式没有可预热的模型'}


# ============================================================================
# 2) 本地 Ollama
# ============================================================================
class LocalProvider(Provider):
    """本机 Ollama（`/api/chat`）。

    请求形状沿用 V11.1~V11.77 的实测结论，**一个字段都没改**：
      · `stream: False`、`options.temperature/top_p/num_predict`
      · 翻译时带 `keep_alive`（不带的话空闲 5 分钟就卸载，下次重新加载 45~55s）
      · 预热走 `/api/generate` + 非空 prompt（空 prompt 时 Ollama 只回
        `{"done_reason":"load"}`，一个时长字段都没有 → load_ms 静默成 0）
    """

    name = 'local'
    label = '本地模型（Ollama）'
    auth_required = False

    def configured(self):
        return bool(self.base_url and self.model)

    # ---------------------------------------------------------------- 对话
    def chat(self, messages, temperature=0.3, max_tokens=2000,
             timeout=None, keep_alive=None):
        if not self.configured():
            raise ProviderError('not-configured',
                                '本地模型未配置（base_url=%r, model=%r）'
                                % (self.base_url, self.model), provider=self.name)
        payload = {
            'model': self.model,
            'messages': messages,
            'stream': False,
            'options': {
                'temperature': temperature,
                'top_p': 0.8,
                'num_predict': max_tokens,
            },
        }
        if keep_alive:
            payload['keep_alive'] = keep_alive

        resp = _post('%s/api/chat' % self.base_url, payload,
                     timeout or TRANSLATE_TIMEOUT)
        if resp.status_code != 200:
            raise ProviderError('http', 'Ollama 状态码 %s：%s'
                                % (resp.status_code, (resp.text or '')[:200]),
                                provider=self.name, status=resp.status_code)
        try:
            body = resp.json()
        except ValueError:
            raise ProviderError('http', 'Ollama 返回的不是 JSON：%s'
                                % (resp.text or '')[:200], provider=self.name)
        text = ((body.get('message') or {}).get('content') or body.get('response') or '')
        text = text.strip()
        if not text:
            raise ProviderError('empty', 'Ollama 返回了空内容（model=%s）。'
                                         '请确认模型已拉取：`ollama pull %s`'
                                % (self.model, self.model), provider=self.name)
        return text

    # ---------------------------------------------------------------- 探活
    def probe(self, timeout=PROBE_TIMEOUT):
        """`GET /api/tags` —— 服务在不在 + 模型拉没拉。

        为什么探 `/api/tags` 而不是 `/`：`/` 在 Ollama 里也回 "Ollama is running"，
        但它**不告诉你模型在不在**。tags 一次回答两件事，代价是一样的。
        """
        if not self.configured():
            return _probe_error_dict(self.name, '本地模型未配置（base_url / model 为空）',
                                     'not-configured')
        t0 = time.time()
        try:
            resp = _get('%s/api/tags' % self.base_url, timeout)
        except ProviderError as e:
            d = _probe_error_dict(self.name, e.message, e.reason)
            d['ms'] = (time.time() - t0) * 1000.0
            return d
        ms = (time.time() - t0) * 1000.0
        if resp.status_code != 200:
            d = _probe_error_dict(self.name, '状态码 %s' % resp.status_code, 'http')
            d['ms'] = ms
            return d

        pulled = None
        try:
            names = []
            for item in (resp.json().get('models') or []):
                names.append(item.get('name') or item.get('model') or '')
            if names:
                # Ollama 的 name 带 tag（`qwen2.5:latest`），用户写的是 `qwen2.5`
                pulled = any(n == self.model or n.split(':')[0] == self.model
                             for n in names)
        except (ValueError, AttributeError):
            pulled = None                       # 响应形状不认识 → 不冒充「没拉」

        if pulled is False:
            return {'ready': False, 'reachable': True, 'reason': 'model-missing',
                    'detail': 'Ollama 在运行，但没有模型 %s —— 执行 `ollama pull %s`'
                              % (self.model, self.model),
                    'model_pulled': False, 'provider': self.name, 'ms': ms}
        return {'ready': True, 'reachable': True, 'reason': None,
                'detail': '本地模型可用', 'model_pulled': pulled,
                'provider': self.name, 'ms': ms}

    # ---------------------------------------------------------------- 预热
    def warmup(self, timeout=None):
        """把模型提前加载进显存（V11.70）。**永不抛**：失败只是降级。"""
        if requests is None:
            return {'ok': False, 'load_ms': None, 'total_ms': None,
                    'wall_ms': 0.0, 'error': 'requests 库未安装'}
        if not self.configured():
            return {'ok': False, 'load_ms': None, 'total_ms': None,
                    'wall_ms': 0.0, 'error': '本地模型未配置'}
        t0 = time.time()
        try:
            resp = _post('%s/api/generate' % self.base_url, {
                'model': self.model,
                # ⚠️ prompt 不能是空串。空 prompt 时 Ollama 只回
                # `{"done":true,"done_reason":"load"}` —— **一个时长字段都没有**，
                # 于是 load_ms 会静默变成 0（第一版就这么写，实测 0 ms/6120 ms）。
                'prompt': 'hi',
                'stream': False,
                'keep_alive': TRANSLATE_KEEP_ALIVE,
                'options': {'num_predict': 1},
            }, timeout or TRANSLATE_TIMEOUT)
        except ProviderError as e:
            # 预热失败的原因**沿用 V11.70 的措辞**（用户与守卫都认识这几句）：
            # 「无法连接 Ollama（…）」而不是通用的「无法连接 http://…/api/generate」。
            if e.reason == 'unreachable':
                msg = '无法连接 Ollama（%s）' % self.base_url
            elif e.reason == 'timeout':
                msg = '预热超时（>%ss）' % (timeout or TRANSLATE_TIMEOUT)
            else:
                msg = e.message
            return {'ok': False, 'load_ms': None, 'total_ms': None,
                    'wall_ms': (time.time() - t0) * 1000.0, 'error': msg}

        wall = (time.time() - t0) * 1000.0
        if resp.status_code != 200:
            return {'ok': False, 'load_ms': None, 'total_ms': None, 'wall_ms': wall,
                    'error': 'Ollama 状态码 %s：%s' % (resp.status_code,
                                                       (resp.text or '')[:160])}
        try:
            body = resp.json()
        except ValueError:
            return {'ok': False, 'load_ms': None, 'total_ms': None, 'wall_ms': wall,
                    'error': 'Ollama 返回的不是 JSON'}
        ns = 1e6     # Ollama 的时长字段是**纳秒**
        # 缺字段时报 None，不许用 0 冒充「加载耗时为 0」
        load_ns = body.get('load_duration')
        total_ns = body.get('total_duration')
        return {'ok': True,
                'load_ms': None if load_ns is None else load_ns / ns,
                'total_ms': None if total_ns is None else total_ns / ns,
                'wall_ms': wall, 'error': None}


# ============================================================================
# 3) 在线（OpenAI 兼容）
# ============================================================================
class OnlineProvider(Provider):
    """任意 OpenAI 兼容服务。

    base_url 三种写法都认（省得用户背 `--ai-base-url` 到底该带不带 `/v1`）：

        https://api.example.com          -> /v1/chat/completions
        https://api.example.com/v1       -> /v1/chat/completions
        https://api.example.com/v1/chat/completions -> 原样

    key **可以没有**：自己搭的 vLLM / LM Studio / Ollama 的 `/v1` 都不鉴权。
    """

    name = 'online'
    label = '在线模型（OpenAI 兼容）'
    auth_required = True

    def configured(self):
        return bool(self.base_url and self.model)

    # ---------------------------------------------------------------- URL
    def _root(self):
        """归一成 `.../v1`。"""
        base = self.base_url
        if base.endswith('/chat/completions'):
            base = base[:-len('/chat/completions')]
        if base.endswith('/v1'):
            return base
        return base + '/v1'

    def chat_url(self):
        return '%s/chat/completions' % self._root()

    def models_url(self):
        return '%s/models' % self._root()

    def _headers(self):
        h = {'Content-Type': 'application/json'}
        if self.api_key:
            h['Authorization'] = 'Bearer %s' % self.api_key
        return h

    # ---------------------------------------------------------------- 对话
    def chat(self, messages, temperature=0.3, max_tokens=2000,
             timeout=None, keep_alive=None):
        if not self.configured():
            raise ProviderError('not-configured',
                                '在线模型未配置（base_url=%r, model=%r）—— '
                                '需要同时给 --ai-base-url 与 --ai-online-model'
                                % (self.base_url, self.model), provider=self.name)
        payload = {
            'model': self.model,
            'messages': messages,
            'temperature': temperature,
            'max_tokens': max_tokens,
            'stream': False,
        }
        resp = _post(self.chat_url(), payload,
                     timeout or getattr(self, 'timeout', None) or 60.0,
                     headers=self._headers())
        if resp.status_code in (401, 403):
            raise ProviderError('auth', '在线服务鉴权失败（%s）：请检查 --ai-key'
                                % resp.status_code, provider=self.name,
                                status=resp.status_code)
        if resp.status_code != 200:
            raise ProviderError('http', '在线服务状态码 %s：%s'
                                % (resp.status_code, (resp.text or '')[:200]),
                                provider=self.name, status=resp.status_code)
        try:
            body = resp.json()
        except ValueError:
            raise ProviderError('http', '在线服务返回的不是 JSON：%s'
                                % (resp.text or '')[:200], provider=self.name)
        try:
            text = ((body.get('choices') or [{}])[0].get('message') or {}).get('content') or ''
        except (AttributeError, IndexError, TypeError):
            text = ''
        text = text.strip()
        if not text:
            raise ProviderError('empty', '在线服务返回了空内容（model=%s）' % self.model,
                                provider=self.name)
        return text

    # ---------------------------------------------------------------- 探活
    def probe(self, timeout=PROBE_TIMEOUT):
        if not self.configured():
            return _probe_error_dict(self.name, '在线模型未配置（base_url / model 为空）',
                                     'not-configured')
        t0 = time.time()
        try:
            resp = _get(self.models_url(), timeout, headers=self._headers())
        except ProviderError as e:
            d = _probe_error_dict(self.name, e.message, e.reason)
            d['ms'] = (time.time() - t0) * 1000.0
            return d
        ms = (time.time() - t0) * 1000.0
        if resp.status_code in (401, 403):
            d = _probe_error_dict(self.name, '鉴权失败（%s）—— 检查 --ai-key'
                                  % resp.status_code, 'auth')
            d['reachable'] = True
            d['ms'] = ms
            return d
        if resp.status_code != 200:
            d = _probe_error_dict(self.name, '状态码 %s' % resp.status_code, 'http')
            d['reachable'] = True
            d['ms'] = ms
            return d
        return {'ready': True, 'reachable': True, 'reason': None,
                'detail': '在线模型可用', 'model_pulled': None,
                'provider': self.name, 'ms': ms}


# ============================================================================
# 链
# ============================================================================
def _make_providers(cfg):
    """按配置造出全部可用后端（不判断可用性，只造对象）。"""
    local = LocalProvider(cfg.local_base, cfg.local_model)
    online = OnlineProvider(cfg.online_base, cfg.online_model, cfg.online_key)
    if online.configured():
        online.timeout = cfg.online_timeout
    off = OffProvider()
    return local, online, off


def build_chain(cfg):
    """按模式排出降级链。**顺序就是优先级**，`off` 永远在末位。

    Args:
        cfg: `ai.config.AIConfig`

    Returns:
        list[Provider]: 至少一个元素（最差是 `[OffProvider()]`）

    ⚠️ 这里的「在线没配」不是错误：`online` 模式下没配在线会**退到本地**
    （本地也没有就到 off）。但 `cfg.notes` 里会留一句 —— 静默降级是这个项目
    反复踩的坑。
    """
    local, online, off = _make_providers(cfg)
    mode = cfg.mode

    if mode == MODE_OFF:
        return [off]

    chain = []
    if mode == 'online':
        if online.configured():
            chain.append(online)
        else:
            cfg.note('mode=online 但没配在线服务（--ai-base-url / --ai-online-model），'
                     '已按降级链退到本地')
    elif mode == 'local' or mode == 'auto':
        chain.append(local)
        if online.configured():
            chain.append(online)
    else:
        # 理论上到不了（normalize_mode 已经在入口挡掉了），但别让它静默：
        cfg.note('未知模式 %r，已按 auto 处理' % mode)
        chain.append(local)
        if online.configured():
            chain.append(online)

    # local / online 互为备份：显式选了一个，另一个配好了也允许兜底
    if mode == 'online' and local.configured():
        chain.append(local)
    chain.append(off)
    return chain


class Resolution:
    """一次「谁在用」的解析结果。

    Attributes:
        mode: 配置里的模式
        active: 实际生效的 Provider（一定是某个对象，最差是 OffProvider）
        chain: 这次参与判断的整条链（含探活结果）
        degraded: **配置想要的和实际拿到的不是同一个** —— 静默降级是缺陷，必须报
        reason: 为什么降级（给人和前端看的一句话）
        cached: 这次探活是不是命中缓存
    """

    __slots__ = ('mode', 'active', 'chain', 'degraded', 'reason', 'cached', 'probed_at')

    def __init__(self, mode, active, chain, degraded, reason, cached, probed_at):
        self.mode = mode
        self.active = active
        self.chain = chain
        self.degraded = degraded
        self.reason = reason
        self.cached = cached
        self.probed_at = probed_at

    @property
    def enabled(self):
        return self.active.name != 'off'

    def to_dict(self):
        """JSON 安全视图（不含 key、不含 Provider 对象）。"""
        return {
            'mode': self.mode,
            'active': self.active.name,
            'enabled': self.enabled,
            'model': self.active.model or None,
            'degraded': self.degraded,
            'reason': self.reason,
            'cached': self.cached,
            'probed_at': self.probed_at,
            'chain': list(self.chain),
        }

    def __repr__(self):                                  # pragma: no cover
        return '<Resolution mode=%s active=%s degraded=%s>' % (
            self.mode, self.active.name, self.degraded)


def _probe_cached(provider, use_cache=True):
    """探活 + 缓存。返回 `(result, cached_bool)`。"""
    key = provider.cache_key()
    now = time.time()
    if use_cache:
        with _lock():
            hit = _PROBE_CACHE.get(key)
        if hit and (now - hit[0]) < PROBE_TTL:
            return dict(hit[1]), True
    result = provider.probe()
    with _lock():
        _PROBE_CACHE[key] = (now, dict(result))
    return result, False


def resolve_chain(cfg, use_cache=True, chain=None):
    """按模式探活，返回第一个可用的后端；全都不可用就落到 `off`。

    Args:
        cfg: AIConfig
        use_cache: 是否用 10 秒探活缓存（守卫要关掉它才能看真结果）
        chain: 直接用这条链（`AIHelper` 已经排好序时传它，避免按 cfg 再排一次
               —— 两条链不一致会让「状态里说的」和「请求真走的」不同）

    Returns:
        Resolution
    """
    chain = list(chain) if chain else build_chain(cfg)
    probed = []
    active = None
    first_reason = None
    any_cached = False

    for provider in chain:
        if provider.name == OffProvider.name:
            # `off` 不进缓存、也不参与「谁胜出」的判断：它是链的终点。
            # 但也必须出现在 chain 里 —— 前端要看到「降级链最后是无 AI」。
            off_probe = provider.probe()
            item = dict(provider.descriptor())
            item.update({
                'ready': False, 'reason': off_probe.get('reason'),
                'detail': off_probe.get('detail'), 'model_pulled': None,
                'ms': 0.0, 'cached': False,
            })
            probed.append(item)
            continue
        result, cached = _probe_cached(provider, use_cache=use_cache)
        any_cached = any_cached or cached
        item = dict(provider.descriptor())
        item.update({
            'ready': bool(result.get('ready')),
            'reason': result.get('reason'),
            'detail': result.get('detail'),
            'model_pulled': result.get('model_pulled'),
            'ms': result.get('ms'),
            'cached': cached,
        })
        probed.append(item)
        if result.get('ready') and active is None:
            active = provider
        elif first_reason is None:
            first_reason = result.get('detail') or result.get('reason')

    if active is None:
        active = chain[-1]                 # 一定是 OffProvider
        degraded = cfg.mode != MODE_OFF
        reason = None
        if degraded:
            reason = ('没有可用的 AI 后端（%s）' % (first_reason or '未配置任何后端'))
    else:
        # 「配置想要 local，实际用了 online」也算降级
        degraded = (cfg.mode != 'auto' and active.name != cfg.mode)
        reason = None
        if degraded:
            reason = ('按降级链从 %s 退到了 %s（%s）'
                      % (cfg.mode, active.name, first_reason or '首选后端不可用'))

    return Resolution(cfg.mode, active, probed, degraded, reason,
                      any_cached, time.time())
