#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Flask 应用对象的唯一创建处（P3 从 `web_api.py` 拆出）。

为什么必须独立成一个文件
------------------------
P3 把 32 个 handler 搬进 `routes/*.py`，而它们（和预热线程 `warmup.py`）都要
`app.logger`。如果 `app` 留在 `web_api.py`，那些模块就得 `from web_api import app`
—— 可 `web_api` 又要 import 它们才能 `register_blueprint`，**循环导入**。
所以 app 必须先于两者存在，且谁都不许反过来依赖它：本文件**只创建 app**，
不注册蓝图、不装错误处理、不配日志（那些都是入口的事）。

`__name__` 变了，影响面已实测
-----------------------------
原来是 `Flask(__name__)` 且 `__name__ == 'web_api'`，现在是 `'flask_app'`。
  · `root_path` / 默认 `templates` 目录：都是同一个 `web_service/`，没变；
  · `static_folder`：显式传绝对路径，与 `__name__` 无关；
  · `app.name` 与 logger 名：全仓库搜过，没有一处依赖。
这三条不是推理，是搜出来的 —— 记在这里，免得下次再搜一遍。

`DEFAULT_LOG_DIR` 仍留在 `web_api.py`：日志配置是入口的事，app 不关心日志落在哪。
"""

from urllib.parse import urlsplit

from flask import Flask, jsonify, request

import paths

# ============================================================================
# 前端静态目录
# 直接指向 frontend/vue_latest（等价于 static_folder='../frontend/vue_latest'），
# 不复制副本到 web_service/static/，改前端无需同步两份
#
# V11.77：三根路径全部改走 `paths`（唯一实现）。以前这里是
#     _SERVICE_DIR = dirname(abspath(__file__))
#     _PROJECT_ROOT = dirname(_SERVICE_DIR)
# 源码模式对，打包后 `__file__` 在 `_internal/` 里、再 dirname 两次就出了安装目录。
# ============================================================================
FRONTEND_DIR = paths.resource_path('frontend', 'vue_latest')

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path='')

_LOOPBACK_HOSTS = {'127.0.0.1', 'localhost', '::1'}


def _origin_host_port(origin):
    """返回 (host, port)；解析失败返回 (None, None)。"""
    try:
        parsed = urlsplit(origin)
        host = (parsed.hostname or '').lower()
        port = parsed.port
    except ValueError:
        return None, None
    if port is None:
        port = 443 if parsed.scheme == 'https' else 80
    return host, port


@app.before_request
def _same_origin_writes():
    """写操作只接受同源页面 / 本机无 Origin 客户端（curl、桌面壳）。

    V11.135：去掉 `CORS(app)`。前端与 API 同源同端口，本来就不需要 CORS；
    全开放反而让用户浏览器里的任意网页能借 127.0.0.1 的 loopback 身份改 AI 配置。
    CORS 是浏览器侧的策略，挡不住「简单请求」已经到达服务端 —— 所以这里在服务端
    再按 Origin / Sec-Fetch-Site 做一次判据。没有 Origin 的本地客户端照常放行。
    """
    if request.method not in ('POST', 'PUT', 'PATCH', 'DELETE'):
        return None
    if (request.headers.get('Sec-Fetch-Site') or '').lower() == 'cross-site':
        return jsonify(ok=False, error='拒绝跨站写操作'), 403
    origin = (request.headers.get('Origin') or '').strip()
    if not origin:
        return None
    o_host, o_port = _origin_host_port(origin)
    if not o_host:
        return jsonify(ok=False, error='Origin 非法'), 403
    r_host = (request.host or '').rsplit(':', 1)[0].strip('[]').lower()
    try:
        r_port = request.host.rsplit(':', 1)[1]
        r_port = int(r_port)
    except (IndexError, ValueError):
        r_port = 80
    if o_host == r_host and o_port == r_port:
        return None
    # 本机应用可能用 localhost / 127.0.0.1 两种写法访问；只放行同端口的 loopback 别名。
    if (o_host in _LOOPBACK_HOSTS and r_host in _LOOPBACK_HOSTS
            and o_port == r_port):
        return None
    return jsonify(ok=False, error='拒绝跨站写操作'), 403
