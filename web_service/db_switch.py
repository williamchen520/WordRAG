# -*- coding: utf-8 -*-
"""小库路径的**三态开关** —— 唯一实现（V11.60）。

## 为什么要有这个文件

以前每个查询模块里都各写一遍：

    _DB = None
    def db_path():
        return _DB or _default_db()

这**一个 `or`** 让 `None` 同时表达了两种意思：

    · 启动时没传 `--xxx-db`      → `_DB` 是 None → 想表达「用默认」
    · 启动时传了 `--xxx-db off`  → `_DB` 也是 None → 想表达「关掉」

两者无法区分，于是 **`off` 永远关不掉** —— 实测（`tests/measure_db_off_switch.py`）：

    · 传 off（跳过 setter）之后仍然开着：**6 / 6**
    · 就算显式 `set_xxx_db(None)` 之后真关掉的：**0 / 6**

而 7 个启动参数的 help 全都写着「设为 off 可关闭 X」——
**文档承诺了、代码做不到**，用户以为关了、其实还开着（降级静默的一种）。

## 三态

| 状态 | 怎么进入 | `path()` 返回 |
|---|---|---|
| 未设置 | 没调 `set()`，或 `set(None)` | 默认路径（沿用旧行为） |
| **关闭** | `set(OFF)` | **`None`** |
| 指定 | `set('/some/x.db')` | 那个路径 |

⚠️ `None` **只**表示「未设置」，不再兼职表示「关闭」—— 这是本版唯一要修的事。

## 为什么照 `word_family` 那个对的形状

`word_family.is_ready()` 里是 `if not _FAMILY_DB or not exists(...)`，
**没有** `_default_db()` 这一层，所以 `None` 就是关，它是 7 个里**唯一能关掉**的。
本文件只是把那个形状抽出来共用（铁律 1：7 处同样的判据不许各写一遍）。
"""

# 「关闭」的标记值。用字符串而不是 None，就是为了**能和「未设置」区分**。
# ⚠️ 不许改成 None —— 改回 None 就是把这个 bug 原样请回来。
OFF = 'off'

# 命令行 / 配置里用户写的那个「关掉」记号。它与 OFF 是同一件事的两面：
# 用户写 `--xxx-db off`，`DbPath` 存 `OFF`。两者**只在 `resolve()` 这里碰头**，
# 别的地方不许再写 `== 'off'`（以前 web_api 里那 6 处就是这么漏的）。
CLI_OFF = 'off'


def resolve(raw):
    """把命令行/配置里的原始值归一成 `DbPath` 认得的三态入参。

    未设置（None） → None（= 用模块默认）；`off` → `OFF`；其它 → 原样当路径。
    """
    if raw is None:
        return None
    return OFF if raw == CLI_OFF else raw


def reason(path):
    """库不可用时该报的 reason —— **「被关掉」和「没建」必须分开说**。

    以前 `db_path()` 永不返回 None，所有调用点只会遇到「文件不存在」一种情况，
    reason 写死 `'db-missing'`。三态之后多了「显式关掉」这种，
    再报 `'db-missing'` 就是**撒谎**（库明明在，是用户关的）——
    判据只有这一处，调用点不许自己写 `== 'off'`（铁律 1）。
    """
    return 'db-off' if path is None else 'db-missing'


def is_closed(raw):
    """这个原始值是不是「关闭」。

    V11.72：`ai_helper` 里原有一句 `v is None or v is False or v == 'off'` ——
    它是**唯一实现之外的第四处**自己比较 `off` 的地方。补成本函数后，
    `'off'` 仍然只在 `resolve()` 与这里被认，别处一律调本函数。

    `False` 也算关闭：AI 侧的补充库表历史上有过布尔值，兼容保留。
    """
    return raw is None or raw is False or raw == OFF


# 「库压根不在」这一类的 reason —— 它们**不算错误**（缺库和被关掉都是启动时的正常状态），
# 所以调用点要报 `available: False` 而不是当异常抛。判据只有这一处。
DOWN_REASONS = ('db-missing', 'db-off')


def is_down(err):
    """这个 reason 是不是「库不在」（缺库 / 被关掉）—— 是就走降级，不算错。"""
    return err in DOWN_REASONS


class DbPath:
    """一个小库的路径状态机（三态：未设置 / 关闭 / 指定）。"""

    __slots__ = ('_default', '_value')

    def __init__(self, default):
        """
        Args:
            default: 默认路径（字符串），或一个返回路径的 callable
                     （路径要现算时用它，避免 import 时就拼路径）。
        """
        self._default = default
        self._value = None          # None = 未设置

    def set(self, path):
        """设置状态。

        Args:
            path: 具体路径 / `OFF`（关闭）/ `None`（恢复「未设置」）。
        """
        self._value = path

    def is_off(self):
        """这个库是不是被**显式关掉**了（不是「没设置」）。"""
        return self._value == OFF

    def is_set(self):
        """有没有被显式指定过路径（不含「关闭」）。"""
        return bool(self._value) and not self.is_off()

    def raw(self):
        """当前存的值（未设置时是 None，关闭时是 `OFF`）—— 只给日志/测试看。"""
        return self._value

    def path(self):
        """实际该连哪个库；**关闭时返回 None**（不是默认路径）。"""
        if self._value == OFF:
            return None
        if self._value:
            return self._value
        return self._default() if callable(self._default) else self._default
