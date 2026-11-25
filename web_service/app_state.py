# -*- coding: utf-8 -*-
"""启动期可变状态 —— 唯一容器（P1 状态收口）。

## 为什么要把它们挪出一个文件

`web_api.py` 里有 6 个模块级可变全局：`DB_PATH` / `USER_DB_PATH` /
`FAMILY_DB_PATH` / `AI_HELPER` / `AI_CONFIG` / `AI_CONFIG_PATH`。它们是**启动
期**才定下来、之后只读（`AI_CONFIG` 还被 `/api/ai/config` 换过一次）的东西，
却和 3300 行 handler 挤在同一个模块的命名空间里。后果有三个，都不是风格问题：

1. **拆分即断线**。P2/P3 要把 handler 搬进 `routes/*.py`，那些函数读的是
   `web_api` 的模块全局。搬到别的模块后，`import web_api` 会绕回来（环），
   `from web_api import DB_PATH` 会在导入那一刻定死（之后 `main()` 再赋值不生效）。
   状态必须在**不依赖 web_api** 的地方，才谈得上拆分。
2. **写入点散落**。6 个名字有 8 处赋值，分散在 `main()` 的四个段落和
   一个 POST handler 里，中间还夹着别的副作用；「谁在什么时候写了它」只能靠通读。
3. **默认值不可见**。它们初始是 `None`，而 `None` 在业务上既表示「还没配」，
   又不时表示「关掉」（`USER_DB_PATH = None` 就是关闭后端持久化）。同一个值
   两种含义，靠调用点区分 —— 这是最难查的一类 bug。

## 这个文件的规矩

- **只存不判**。这里不做任何路径推导、开关解析、AI 降级判断；那些各有各的
  唯一实现（`paths.py` / `db_switch.py` / `ai_layer.py`）。这里放进来只是搬运。
- **写入口是 `set_*()`**，不是属性赋值。不是洁癖：守门脚本
  （`tests/check_state_ownership.py`）靠「`web_api` 里出现 `state.x = ...` 即判红」
  来防「一半走 setter、一半直接赋」的半收口状态。
- **不 import 任何业务模块**。除了标准库什么都不依赖，否则又是一个环。
  （`ai_config` 那个对象由调用方传进来，本文件不认识它的类型。）

## 兼容层在哪

`web_api.py` 末尾装了 PEP 562 的 `__getattr__` + 模块类 `__setattr__`，
让外部 `web_api.DB_PATH = x`（16 个旧测试、47 处）继续穿透到这里。
理由见那段注释 —— 关键点是：**只做读代理会让这些写变成静默死赋值**。
"""

# 用于「不传 = 保持不变」的哨兵。不能用 None：`ai_config_path = None` 本身
# 是有意义的状态（还没定下来），混用会让「保持」和「清空」不可区分。
_KEEP = object()


class AppState:
    """启动期状态。字段语义都在注释里，**没有**属性 setter 的隐藏魔法。"""

    __slots__ = ('db_path', 'user_db_path', 'family_db_path',
                 'ai_helper', 'ai_config', 'ai_config_path')

    def __init__(self):
        # 主库（只读）。`main()` 里由 `db_guard.validate()` 验过才写进来。
        self.db_path = None
        # 单词本同步库。None = 关闭后端持久化（**关闭**，不是「还没配」）。
        self.user_db_path = None
        # 词族反查库。None = 关闭词族功能。
        self.family_db_path = None
        # AIHelper 实例。None = 未初始化（`AIHelper` 导入失败时也是 None）。
        self.ai_helper = None
        # 生效中的 AI 配置对象。不 import 它的类型，只用它的属性。
        self.ai_config = None
        # 配置文件路径。与 `ai_config` 分开存：`/api/ai/config` 的响应要报它。
        self.ai_config_path = None

    # ── 写入口 ──────────────────────────────────────────────────────────
    # 每个 setter 对应 `main()` 里的一个赋值点，**不合并成一次 configure()**：
    # 那两次赋值之间隔着 `db_guard.validate()` 与 `sys.exit(2)`，硬合并会改掉
    # 「校验失败时状态是什么样」的时序。P1 只搬家，不动时序。

    def set_main_db(self, path):
        self.db_path = path

    def set_user_db(self, path):
        self.user_db_path = path

    def set_family_db(self, path):
        self.family_db_path = path

    def set_ai_helper(self, helper):
        self.ai_helper = helper

    def set_ai_config(self, cfg, path=_KEEP):
        """`path` 不传 = 保持原值。

        两个调用点语义不同：`main()` 是「配置和路径一起定下来」；
        `POST /api/ai/config` 只换配置对象、路径不动。
        """
        self.ai_config = cfg
        if path is not _KEEP:
            self.ai_config_path = path

    # ── 读入口（只给日志 / 诊断用，业务代码直接读属性）─────────────────

    def snapshot(self):
        """一份可直接 json 化的快照。不含对象本身，只报「有没有」。"""
        return {
            'db_path': self.db_path,
            'user_db_path': self.user_db_path,
            'family_db_path': self.family_db_path,
            'ai_helper': self.ai_helper is not None,
            'ai_config': self.ai_config is not None,
            'ai_config_path': self.ai_config_path,
        }

    def reset(self):
        """回到未初始化状态。**只给测试用**（生产里没有「撤销启动」这回事）。"""
        for name in self.__slots__:
            setattr(self, name, None)


# 单例。不要在别处再造一个 `AppState()` —— 两份状态比没有状态更难查。
state = AppState()
