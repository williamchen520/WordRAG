"""冷启动预热的状态机（P3 从 `web_api.py` 整块拆出）。

搬家的原因只有一个：P3 之后 `/api/ai/config` POST 住在 `routes/ai.py`，它要直接
改预热状态（切到 off 模式时把 `_WARMUP['state']` 置成 off）。同一个状态机若留在
`web_api.py`，`routes/ai.py` 就只能反过来 import 入口模块 —— 循环。

开关为什么从「模块级字符串」变成「唯一存储 + 双向转发」
------------------------------------------------------
`WARM_TRANSLATE` 原来是个模块级字符串，`main()` 里用 `global WARM_TRANSLATE` 写它。
函数里的 `global` 赋值**直接写模块 `__dict__`**，绕过模块类的 `__setattr__` ——
换句话说，它没法像 P1 那 6 个状态那样靠兼容层转发。不处理的话，`--warm-translate off`
会写进 `web_api` 的那份，而这里读的还是 'on'：**开关静默失效**，而且冒烟测不出来
（默认就是 on）。

所以开关的唯一存储在这里：
  · `main()` 改成 `warmup.WARM_TRANSLATE = args.warm_translate`（共 3 行，见提交信息）；
  · `web_api.WARM_TRANSLATE` 的**读**走模块 `__getattr__`、**写**走 `__setattr__`，
    两边都转发到这里；
  · 结果：仓库里只剩一个字符串，不是"两份碰巧一样"。

这是 P3 唯一改了函数体的地方（`main`），改的理由就是它。守卫 `check_state_ownership`
的 SO-09 会把"再用 global 写一个住在别处的名字"判红。
"""

# ============================================================================
# V11.70：冷启动预热的状态机
# ----------------------------------------------------------------------------
# 为什么要有它：`docs/TRANSLATION_PLAN.md` 里那句「唯一的断崖是冷启动」一直
# 只写在文档里，没人拆开过。拆开之后（`tests/measure_cold_start.py`）是三件事：
#
#     模型加载 · 页缓存冷（开机后第一次）  21,862 ms
#     模型加载 · 页缓存热（被换出后重载）   6,096 ms
#     服务进程自己的冷启动                 2.10 s   ← 以前和模型混算在一起
#
# 结果就是：模型被换出后第一条真实翻译 **7,396 ms**，热态 462~534 ms。
# 而这 7 秒里 **6 秒是加载权重**，跟用户那句文本毫无关系。所以这一版做的事
# 只有一件 —— **把那 6 秒挪到服务刚起来、还没人在等的时候**（实测预热后
# 第一条翻译 647 ms）。
#
# 三条纪律（都有守卫，见 `tests/check_warmup.py`）：
#   1. **绝不影响服务可用性**：跑在 daemon 线程里，失败只留一个 `failed` 状态；
#      Ollama 没开 / 模型没拉都不许让它成为启动失败的原因。
#   2. **可关**：`--warm-translate off` 就一次模型都不碰（显存是别人的）。
#   3. **不许冒充翻译**：预热直接打 Ollama，不经过 `/api/translate`，
#      所以账本（`translate_ledger`）和 `request_stats['translate']` 一个数都不许动。
# ============================================================================

import threading
from datetime import datetime

import app_state
# app 只用来打日志（预热失败是**降级**不是错误，但必须在日志里看得见）
from flask_app import app

state = app_state.state

WARM_TRANSLATE = 'on'          # 'on' / 'off'，由 main() 从 --warm-translate 写入

_WARMUP = {
    # off（开关关着）/ unavailable（没有 AIHelper）/ pending（线程还没起）/ running
    # / ready（模型已进显存）/ failed（Ollama 不在或超时 —— 服务照常可用）
    'state': 'off',
    'switch': 'on',
    'started_at': None,
    'finished_at': None,
    'load_ms': None,       # Ollama 自报的 load_duration，不是「墙钟减生成」
    'total_ms': None,
    'wall_ms': None,
    'error': None,
}
_WARMUP_LOCK = threading.Lock()
_warmup_thread = None


def warmup_snapshot():
    """预热状态的一份浅拷贝 —— 外面拿到的改不到内部状态。"""
    with _WARMUP_LOCK:
        return dict(_WARMUP)


def reset_warmup():
    """把状态机恢复到「还没跑过」（**只给守卫用**；运行时不调）。"""
    global _warmup_thread
    with _WARMUP_LOCK:
        _WARMUP.update({
            'state': 'off', 'switch': 'on', 'started_at': None, 'finished_at': None,
            'load_ms': None, 'total_ms': None, 'wall_ms': None, 'error': None,
        })
        _warmup_thread = None


def _warmup_worker(helper):
    """后台线程体：只做「叫模型进显存」这一件事，所有失败都吞成状态。"""
    with _WARMUP_LOCK:
        _WARMUP['state'] = 'running'
    try:
        r = helper.warmup()
    except Exception as e:      # helper 自己保证不抛；这里是第二道网，防止线程炸掉没痕迹
        r = {'ok': False, 'load_ms': None, 'total_ms': None, 'wall_ms': None,
             'error': f'{type(e).__name__}: {e}'}
    ok = bool(r.get('ok'))
    with _WARMUP_LOCK:
        _WARMUP.update({
            'state': 'ready' if ok else 'failed',
            'load_ms': r.get('load_ms'),
            'total_ms': r.get('total_ms'),
            'wall_ms': r.get('wall_ms'),
            'error': r.get('error'),
            'finished_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        })
    if ok:
        _load = r.get('load_ms')
        app.logger.info("  ♻️ 翻译预热: 就绪（加载 %s / 含往返 %.0f ms）—— 第一条翻译不必再等模型"
                        % ('—' if _load is None else '%.0f ms' % _load,
                           r.get('wall_ms') or 0))
    else:
        # 不是错误，是**降级**：服务照常可用，只是第一次翻译要自己等那 6~22 秒
        app.logger.warning("  ⚠️ 翻译预热失败（%s）—— 服务不受影响，但第一条翻译仍要等模型加载"
                           % r.get('error'))


def start_warmup():
    """起后台预热线程（V11.70）。

    **可重复调用**：已经在跑 / 已经跑过就直接返回同一个线程，不会再打一次 Ollama
    —— 「同一个动作发两次请求」在显存和日志上都是纯浪费（守卫 §6 断言的正是这条）。

    Returns:
        threading.Thread | None: 起了线程就返回它；开关关着 / 没有 AIHelper 返回 None。
    """
    global _warmup_thread
    if WARM_TRANSLATE != 'on':
        with _WARMUP_LOCK:
            _WARMUP['switch'] = WARM_TRANSLATE
            _WARMUP['state'] = 'off'
        return None
    if state.ai_helper is None:
        with _WARMUP_LOCK:
            _WARMUP['switch'] = WARM_TRANSLATE
            _WARMUP['state'] = 'unavailable'
            _WARMUP['error'] = 'AIHelper 未加载（ai_helper.py 导入失败）'
        return None
    # V11.78：预热只对**本地**模型有意义。`off` / 纯在线模式下没有本地模型，
    # 硬跑一次只会得到一条 `failed` 状态 —— 那会让人以为「预热坏了」。
    _local = next((p for p in state.ai_helper.chain if p.name == 'local'), None)
    if _local is None or not _local.configured():
        with _WARMUP_LOCK:
            _WARMUP['switch'] = WARM_TRANSLATE
            _WARMUP['state'] = 'unavailable'
            _WARMUP['error'] = ('当前模式（%s）没有本地模型，无需预热'
                                % (state.ai_config.mode if state.ai_config else 'off'))
        return None
    with _WARMUP_LOCK:
        if _warmup_thread is not None:
            return _warmup_thread
        _WARMUP.update({
            'switch': WARM_TRANSLATE,
            'state': 'pending',
            'started_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'finished_at': None,
            'load_ms': None, 'total_ms': None, 'wall_ms': None, 'error': None,
        })
        t = threading.Thread(target=_warmup_worker, args=(state.ai_helper,),
                             name='translate-warmup', daemon=True)
        _warmup_thread = t
    t.start()
    return t
