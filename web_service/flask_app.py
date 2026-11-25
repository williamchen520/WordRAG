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

from flask import Flask
from flask_cors import CORS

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
CORS(app)
