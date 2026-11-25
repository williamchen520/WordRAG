# -*- coding: utf-8 -*-
"""翻译链路账本（V11.69）：每一层命中多少次、MT 到底花了多少毫秒。

## 为什么要有这个模块

`docs/TRANSLATION_PLAN.md` 阶段 3 的名字叫「MT 收口（**只翻没命中的**，结果落库）」。
到 V11.68 为止，后半句（结果落库）做完了，前半句却**无法核对**：

  · 只有 TM 有账本（`/api/translate/memory`）；
  · 模板 / 词条直查 / 术语表 / 迷你词典各自命中多少，没有任何计数；
  · 于是「一页 7 条里几条真的进了模型」这件事，只能靠读代码猜。

一个以「少调模型」为目标的系统，如果不知道命中率，就没法回答它到底省了多少 ——
这是本模块存在的唯一理由。它不算新功能，是把已有路由的每个出口**记上名字**。

## 三层证据（缺一层就是自欺）

1. **分子**：本模块的桶。每个 `return` 出口记一次。
2. **分母**：`web_api.request_stats['translate']` —— 由 `after_request` 钩子
   按请求路径独立累加，**不经过本模块**。两条独立的路径才算对账。
3. **守恒**：`sum(桶) == 分母`。不等就说明有出口漏记（新增分支忘了记账）
   或重记（同一请求记了两次）。`/api/translate/stats` 的 `conserved` 就是它。

⚠️ **分母曾经是错的**：`after_request` 里写的是 `'/api/translate' in path`，
于是 `/api/translate/memory`（查账本这个动作本身）也被算成一次翻译请求。
查一次账、账上的请求数就 +1。V11.69 改成精确匹配路径。

## 口径

- **进程内计数，不落库，重启清零**。理由：这是**运行指标**不是数据资产。
  要跨重启看分布，用 `data/translation_tm.db` 的 `created_at`（那是持久的数据），
  或者将来的日志聚合；为它单开一张表、每条请求多一次写，收益不抵风险。
- **MT 耗时**只统计真的调用了模型的那几条（含调用失败/超时）。
  据此可以算「一页 7 条的模型开销」，这是阶段 3 唯一能给用户的数字。
- 桶的顺序 = **运行时顺序**（模板 → 词条 → 术语表 → TM → MT → 迷你词典 → 失败），
  `empty` / `unrecorded` 属于边界情况放最后。顺序本身有信息量，别按字母排。
"""

import threading
import time

#: 桶名 → 含义。**顺序 = 运行时顺序**，不是字母序。
LAYER_ORDER = (
    ('invalid', '请求体 / text 形状不合法（400），没有进入任何翻译层'),
    ('template', '模板层命中（`plural of pie` 这类有固定译法）'),
    ('ecdict', '词条直查命中（整条就是 ECDICT 词条）'),
    ('glossary', '术语表命中且整条只有一个标签（无需 MT）'),
    ('tm', '翻译记忆命中（库里已有这一句）'),
    ('mt', '真的调用了模型'),
    ('mini_dict', '迷你词典兜底（V11.19 的降级路径，**不写回**）'),
    ('fail', '连兜底都没命中，返回 503'),
    ('empty', '空输入，直接原样返回'),
    ('unrecorded', '请求没被任何出口记账就结束了（**这是 bug**，见下）'),
)

LAYERS = tuple(k for k, _ in LAYER_ORDER)

#: `mt` 的耗时分布（毫秒）。`min` 用 None 表示「还没有样本」，
#: 不能写成 0 —— 0 会被当成「有一条只花了 0 ms」，那是另一种假数据。
_MT = {'calls': 0, 'ms_total': 0.0, 'ms_max': 0.0, 'ms_min': None}

_STATS = {k: 0 for k in LAYERS}

#: Flask 是 `threaded=True`，`d[k] += 1` 是读-改-写、**不是原子操作**。
#: 不加锁的话并发 7 条一页就会丢计数，而丢的那几次正好让守恒律假红 ——
#: 一个本来用来抓 bug 的判据自己先出假阳性，比没有判据更糟。
_LOCK = threading.Lock()

_STARTED_AT = time.time()


def hit(layer):
    """记一次命中（**只记桶**）。`layer` 必须在 `LAYERS` 里 —— 拼错就抛，不许静默建新桶。

    桶与耗时是**两件事**，故意不合成一个调用：
    一条请求可能调了模型却最终走了兜底（模型超时 → 迷你词典），
    这时桶记 `mini_dict`、耗时仍然算模型占用。合成一个参数就会逼着人选一个，
    另一个数字就没了。
    """
    if layer not in _STATS:
        raise ValueError('未知的翻译层 %r（合法值：%s）' % (layer, ', '.join(LAYERS)))
    with _LOCK:
        _STATS[layer] += 1
    # 标记「这个请求已经记过账」—— `after_request` 靠它发现漏记的出口。
    # 没有 app context 时（守卫直接测本模块）静默跳过，不影响计数本身。
    try:
        from flask import g
        g.tx_recorded = True
    except Exception:
        pass


def note_mt(ms):
    """记一次真实的模型调用耗时（毫秒）。**失败/超时也要记** —— 那是真实占用。"""
    with _LOCK:
        ms = float(ms)
        _MT['calls'] += 1
        _MT['ms_total'] += ms
        if ms > _MT['ms_max']:
            _MT['ms_max'] = ms
        if _MT['ms_min'] is None or ms < _MT['ms_min']:
            _MT['ms_min'] = ms


def snapshot():
    """给 `/api/translate/stats` 的快照。**不返回内部 dict 本体**（防止外部改状态）。"""
    with _LOCK:
        layers = dict(_STATS)
        mt = dict(_MT)
    total = sum(layers.values())
    mt['ms_avg'] = round(mt['ms_total'] / mt['calls'], 1) if mt['calls'] else None
    mt['ms_total'] = round(mt['ms_total'], 1)
    mt['ms_max'] = round(mt['ms_max'], 1)
    mt['ms_min'] = round(mt['ms_min'], 1) if mt['ms_min'] is not None else None
    return {
        'layers': layers,
        'order': list(LAYERS),
        'total': total,
        'mt': mt,
        'since': time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(_STARTED_AT)),
        'uptime_s': round(time.time() - _STARTED_AT, 1),
    }


def reset():
    """清零（守卫用）。生产路径不会调它 —— 账本一旦能被重置，就不该被当证据。"""
    with _LOCK:
        for k in _STATS:
            _STATS[k] = 0
        _MT['calls'] = 0
        _MT['ms_total'] = 0.0
        _MT['ms_max'] = 0.0
        _MT['ms_min'] = None
    global _STARTED_AT
    _STARTED_AT = time.time()


if __name__ == '__main__':
    # 自检：秒级，不起服务
    reset()
    for lyr in ('template', 'ecdict', 'glossary', 'tm', 'mt'):
        hit(lyr)
    note_mt(310.0)
    note_mt(90.0)
    s = snapshot()
    assert s['total'] == 5, s
    assert s['layers']['mt'] == 1, s
    assert s['mt']['calls'] == 2, s
    assert s['mt']['ms_min'] == 90.0 and s['mt']['ms_max'] == 310.0, s
    assert s['mt']['ms_avg'] == 200.0, s
    try:
        hit('nope')
        raise AssertionError('拼错的层名没有抛异常')
    except ValueError:
        pass
    print('translate_ledger 自检通过：total=%d mt=%s' % (s['total'], s['mt']))
