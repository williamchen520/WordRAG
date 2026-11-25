"""AI 状态的**唯一**组装处 + 两处小判据（P3 从 `web_api.py` 拆出）。

为什么单独一个文件：`/api/ai/status`、`/api/ai/config` GET/POST 三个 handler 都要
`_ai_status_payload()`（V11.78 起它们共用同一个状态体 —— 前端只认这一份形状）。
P3 之后这三个 handler 住在 `routes/ai.py`，状态体若留在 `web_api.py` 就是循环导入，
抄一份就是「两个真相」（V11.76 删掉 `api_key_configured` 的病根就是那个）。

这里只有三样东西，都是**纯组装**，不查库、不联网：
  · `_sys_for_ai()`      —— 系统门禁那几项（阈值只从 `sysenv` 来）
  · `_ai_status_payload()` —— 状态体本身（含真探活与 10 秒缓存）
  · `_is_loopback_addr()`  —— 只允许本机改 key 的那条安全判据
探活在 `AIHelper` 里，本文件不碰。
"""

import sysenv

import app_state
# 预热状态机：状态体里要带 `warmup` 块（读的是同一份状态，不是再问一遍）
from warmup import warmup_snapshot

state = app_state.state

def _sys_for_ai():
    """AI 状态里带的那一小块系统信息（V11.81）。

    前端据此把「本地模型」那一项灰掉。**阈值只从 `sysenv` 来** ——
    前端再写一个 16 就会两头不一致：界面说能开、后端说不行，或者反过来。
    """
    return {
        'local_ai_allowed': sysenv.local_ai_allowed(),
        'mem_total_gb': sysenv.total_memory_gb(),
        'min_local_ai_gb': sysenv.MIN_LOCAL_AI_GB,
        'reason': sysenv.local_ai_reason(),
        'win_ok': sysenv.windows_ok(),
    }


def _ai_status_payload(refresh=False):
    """AI 状态的**唯一**组装处（`/api/ai/status` 与 `/api/ai/config` POST 共用）。

    V11.76 删掉 `api_key_configured`：它读的是 `AIHelper.api_key` —— 那个字段
    自 V11.1 起**从未参与过任何请求**，于是这个字段只有两种取值：
    传了 `--api-key`（死参数）= true，没传 = false。两种情况都与"AI 能不能用"无关。

    V11.78 补上**真探活**：以前只报配置（"base_url 写着 11434" 就算启用），
    而 Ollama 没开的时候用户看到的是「AI 已启用」，点一下等 120 秒超时。
    现在是 `GET /api/tags` / `GET /v1/models` 的**实际结果**，带 10 秒缓存
    （前端一进页面就打这个接口，不快不行）。
    """
    cfg = state.ai_config
    sys_block = _sys_for_ai()

    def _notes(base):
        """配置自带的备注 + 低配机要说的话（不说就等于静默降级）。"""
        out = list(base or [])
        if not sys_block['local_ai_allowed'] and sys_block.get('reason'):
            out.append(sys_block['reason'])
        return out

    if state.ai_helper is None:
        # 导入失败：连配置对象都可能没有。形状要和正常路径**一致**，
        # 否则前端要写两套判据（那正是「两个真相」的开始）。
        return {
            'mode': 'off' if cfg is None else cfg.mode,
            'mode_source': 'default' if cfg is None else cfg.origin_of('mode'),
            'active': 'off',
            'enabled': False,
            'model': None,
            'backend': None,
            'ollama_base': None,
            'degraded': True,
            'degrade_reason': 'ai_helper 导入失败，AI 能力不可用',
            'chain': [],
            'auth_required': False,
            'config_path': state.ai_config_path,
            'notes': ['ai_helper 模块导入失败（见启动日志）'],
            'probe': {'cached': False},
            'warmup': warmup_snapshot(),
            'sys': sys_block,
        }

    res = state.ai_helper.resolution(refresh=refresh)
    data = res.to_dict()
    online_configured = bool(cfg and cfg.online_configured())
    return {
        # ---- 模式与真实生效者 ----
        'mode': data['mode'],
        'mode_source': cfg.origin_of('mode') if cfg else 'default',
        'active': data['active'],
        'enabled': data['enabled'],
        'model': data['model'],
        # `backend` 保留旧名字（前端/文档已在用），值 = 生效的后端名
        'backend': data['active'] if data['enabled'] else None,
        'ollama_base': (cfg.local_base if cfg else None),
        # ---- 降级必须报出来（静默降级是本项目反复踩的坑）----
        'degraded': data['degraded'],
        'degrade_reason': data['reason'],
        # ---- 链：每个后端**实际探活**的结果，不是配置回显 ----
        'chain': data['chain'],
        'auth_required': bool(online_configured and data['active'] == 'online'),
        'online': {
            'configured': online_configured,
            'base_url': cfg.online_base if cfg else '',
            'model': cfg.online_model if cfg else '',
            # ⚠️ 只报「有没有」，不报 key 本身（连长度都不报）
            'key_set': bool(cfg and cfg.key_set()),
        } if cfg else {'configured': False, 'base_url': '', 'model': '', 'key_set': False},
        'config_path': state.ai_config_path,
        'notes': _notes(cfg.notes if cfg else []),
        'probe': {'cached': data['cached'], 'at': data['probed_at']},
        # V11.70：`ready` 之前，「翻译慢」这件事是**可解释**的，不用再靠猜
        'warmup': warmup_snapshot(),
        # V11.81：内存/系统门禁（前端据此禁用「本地模型」；阈值来自 sysenv）
        'sys': sys_block,
    }


def _is_loopback_addr(addr):
    """这个来源地址算不算「本机」。

    `request.remote_addr` 在 Flask 里是字符串（IPv4 / IPv6 / None）。
    `::1` 与 `127.0.0.1` 都要认；`::ffff:127.0.0.1` 是 IPv4-mapped，也要认。
    """
    if not addr:
        return False
    text = str(addr).strip().lower()
    if text in ('127.0.0.1', '::1', 'localhost'):
        return True
    if text.startswith('::ffff:'):
        text = text[len('::ffff:'):]
    return text.startswith('127.')
