# -*- coding: utf-8 -*-
"""守卫共用的隔离：**把翻译记忆关掉**（V11.68）。

为什么必须有这一步（不是洁癖，是踩过的坑）：

`/api/translate` 从 V11.68 起会把成功的译文写回 `data/translation_tm.db`。
守卫里普遍用「桩」冒充 MT —— 桩的输出**不是真译文**。于是：

  · `check_glossary` 的回显桩把 `（法律）A formal accusation.` 写进了生产库；
  · 随后 `test_translate_contract` 再请求同一句，直接命中缓存：
    `source` 从 `ai_qwen` 变成 `tm`、**该报 503 的地方返回 200**；
  · 同时 `check_db_switch` 的计数断言也红（那是另一件事，见那一节的注释）。

**三个守卫同时假红**，而它们各自看代码都没问题 —— 是「用例之间有共享状态」。
所以凡是打 `/api/translate` 的守卫，**第一件事就是把 TM 关掉**：
断言只测自己那一层，不测「上一次谁跑过」。

（`tm_store.remember()` 也从 `create=True` 改成了 `create=False`：
写路径不许建库，库只由 `main()` 建。两道一起上，测试才碰不到生产数据。）
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, 'web_service') not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import db_switch   # noqa: E402
import tm_store    # noqa: E402


def tm_off():
    """把翻译记忆切到「关闭」——读不命中、写不落库，行为与 V11.67 之前一致。"""
    tm_store.set_tm_db(db_switch.OFF)
