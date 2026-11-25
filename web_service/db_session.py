#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""请求期的只读主库连接（P3 从 `web_api.py` 拆出）。

为什么单独一个文件：`/api/word/*`、`/api/search`、`/api/layout` 三组 handler 都要它，
而它们 P3 之后住在不同的 `routes/*.py` 里。留在 `web_api.py` 就是循环导入，
抄一份就是第二份实现（DEBT-004 的形态）。八个字符的东西，也得有唯一的家。

只读这条不是本文件保证的，是 `db_guard.connect_ro` 保证的（ARCH-004：
主库只经 `db_guard` 打开）。本文件只负责把「当前主库路径」交给它。
"""

import app_state
# V11.76：主库连接的唯一出口（只读打开 + 启动校验）
import db_guard

state = app_state.state


def get_db():
    """获取主库连接（每个请求一个连接，避免跨线程问题）

    V11.76：改走 `db_guard.connect_ro`。两件事同时成立：
      ① **只读** —— 主库是 4.2 GB 语料，运行期写它一律是缺陷；
      ② 路径不对**立刻抛错**，不再由 `sqlite3.connect` 的 create 模式静默造空库。
    """
    return db_guard.connect_ro(state.db_path)
