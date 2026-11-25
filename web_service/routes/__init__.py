#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTTP 路由层（P3）：32 个 handler 按 `/api` 第二段拆成 5 个蓝图。

为什么拆
--------
`web_api.py` 原来同时装着三件不同的事：路由 handler、查询编排、启动装配
（见 `docs/REFACTOR-WEBAPI-PLAN.md` §1）。P2 把查询编排搬进 `query_graph.py`，
P3 把 handler 搬到这里，入口文件才回到"入口"的样子。

搬到哪个文件，是按**这一组接口靠什么活着**分的，不是按行数：

| 蓝图 | handler | 靠什么 |
|---|---|---|
| `word` | 12 | 主库只读连接 + 四个独立小库 |
| `graph` | 3 | 同样的只读连接，但只产出节点与边 |
| `translate` | 1（+4 个私有助手） | 四层受控翻译链（TM/术语表/模板/MT） |
| `ai_routes` | 5 | AI 状态体（`ai_status`）与预热状态机（`warmup`） |
| `app` | 7 | 不查业务表，只回答"这台机器/这份数据什么状态" |

留在 `web_api.py` 的 4 个：`/`、`/api/stats`、`/api/translate/stats`、
`/api/translate/memory`。后三个读 `request_stats`（由入口的 `after_request_log` 维护）
和 `API_VERSION`（版本号唯一定义处按 `tests/check_version_sync.py` 必须在 web_api.py）
—— 为它们把两个"入口级"常量搬走，代价大于收益。

注册顺序
--------
Flask 按规则权重匹配（静态段优先于 `<converter>`），**不是**按注册先后 ——
所以 `/api/word/<word>` 与 `/api/word/<word>/metadata` 不会互相遮蔽。
顺序仍然写死在这里，只为了让 `url_map` 的迭代结果稳定：路由契约冻结的就是它。

endpoint 名变了（`api_word_full` → `word.api_word_full`）
----------------------------------------------------------
这是允许的：全仓库 `url_for(` 使用 **0 处**（前端走字面量 URL），
`tests/check_route_table.py` 会把改名逐条打印成 info。
但**函数名不许变** —— `handler_exports()` 把它们原样交回 `web_api`，
`inspect.getsource(web_api.api_translate)` 这类历史调用点因此继续有效。
"""

from . import ai_routes as _ai
from . import app as _app
from . import graph as _graph
from . import translate as _translate
from . import word as _word

# 顺序 = 契约里 url_map 的顺序。改这里等于改契约，`check_route_table` 会逐条报出来。
BLUEPRINTS = (_word.bp, _graph.bp, _translate.bp, _ai.bp, _app.bp)

_MODULES = (_word, _graph, _translate, _ai, _app)


def register_blueprints(app):
    """把 5 个蓝图挂到 app 上。只许调用一次（重复注册会在 url_map 里长两份）。"""
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)


def handler_exports():
    """{老名字: 同一个函数对象}。

    为什么需要：handler 虽然搬了地方，但仓库里还有 `web_api.api_translate`
    这种按老名字取的调用点（3 个守卫用 `inspect.getsource` 掐它的源码字形）。
    搬完就 AttributeError 的话，那些守卫会从"判逻辑"退化成"直接崩"——
    崩了很容易被顺手改成 `try/except: pass`，那才是真正的损失。
    """
    out = {}
    for mod in _MODULES:
        for name, obj in vars(mod).items():
            if callable(obj) and name.startswith('api_'):
                out[name] = obj
    return out
