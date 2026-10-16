#!/usr/bin/env python3
"""
控制台输出安全化（V11.16 —— 修复 P1「服务启动即崩」）

问题背景
--------
本项目所有日志都是中文，且大量使用 emoji（✅ ⚠️ 🤖 …）。在 Windows 上，
Python 只有在 stdout 是**真实控制台**时才用 UTF-8；一旦输出被**重定向或走管道**
（`python web_api.py > server.log`、VS Code 任务捕获输出、CI、Docker、后台任务），
Python 会退回 `locale.getpreferredencoding()` —— 本机是 **cp1252**，
它既编不出中文，也编不出 emoji。此时任何一句 `print("中文")` 都会抛：

    UnicodeEncodeError: 'charmap' codec can't encode character '\\u2705' ...

`logging` 会自己吞掉这个异常（只在 stderr 打一行 "--- Logging error ---"），
所以 `app.logger` 不会崩；但**裸 `print()` 会直接把异常抛出去**。
最致命的一处是 `ai_helper.load_variant_rules()`：

    try:
        ...
        print(f"✅ 已加载形态变化规则：{total_variants} 个分类槽")   # ← 抛出
    except Exception as e:
        print(f"⚠️ 加载形态变化规则失败：{e}")                      # ← 处理器自己也抛
        self.variant_rules = None

第一次报错被捕获后，**异常处理器自身又抛了一次**，于是完全没有降级路径，
异常一路逃出 `AIHelper.__init__` → 逃出 `main()` → 整个 web 服务启动即崩。

修复
----
把 stdout / stderr 显式改成 **UTF-8 + errors='replace'**：

- 控制台场景本来就是 UTF-8（Python 的 `_WindowsConsoleIO`），行为完全不变；
- 重定向场景日志文件变成 UTF-8（中文可读 —— 这正是服务日志该有的样子）；
- 万一还有编不出的字符，退化成 `?`，**绝不再因为一个字符弄死进程**。

为什么要在程序里做，而不是让用户去设 `PYTHONIOENCODING=utf-8`：
程序不应该依赖使用者 shell 的环境变量 —— 换台机器、换个终端、交给 CI 就复发。
（本机 shell 恰好已经设了 `PYTHONIOENCODING=utf-8`，所以这个缺陷平时被掩盖着，
只有"以重定向方式启动服务"时才暴露。）

用法
----
    from console_io import make_console_safe
    make_console_safe()        # 幂等，可重复调用；永不抛异常

约定：**所有可执行入口模块**（web_api.py / ai_helper.py / word_family.py）
在 import 阶段各调用一次，保证「无论怎么启动」都不会因为输出编码崩掉。
新增入口模块时请照抄这一行，详见 AGENTS.md「已知坑」。
"""

import sys

__all__ = ['make_console_safe', 'safe_print']

# 是否已经处理过（幂等标记）
_DONE = False


def make_console_safe():
    """
    把 sys.stdout / sys.stderr 调成 UTF-8 + errors='replace'。

    - 幂等：重复调用直接返回
    - 永不抛异常：任何一步失败都只是记下 ok=False，绝不影响业务启动

    Returns:
        bool: 两路输出是否都成功处理
    """
    global _DONE
    if _DONE:
        return True

    ok = True
    for name in ('stdout', 'stderr'):
        stream = getattr(sys, name, None)
        if stream is None:
            continue

        reconfigure = getattr(stream, 'reconfigure', None)
        if reconfigure is None:
            # 流对象不支持 reconfigure（被 pytest / IDE / 包装器替换过）：
            # 退而求其次，只把 errors 调成 replace —— 编不出就丢字符，不抛异常。
            try:
                stream.errors = 'replace'
            except Exception:
                ok = False
            continue

        try:
            reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            # 连改编码都失败的话，至少把 errors 调松，别再让 print 抛异常
            try:
                reconfigure(errors='replace')
            except Exception:
                ok = False

    _DONE = True
    return ok


def safe_print(msg=''):
    """
    打印一行日志，**保证不抛异常**。

    专供「异常处理分支」这类绝对不能失败的场合使用：`make_console_safe()` 已经
    让普通 `print()` 安全了，这里是最后一道保险 —— 万一 stdout 被换成了别的
    东西且重置失败，也只会退化成 ASCII 输出（非 ASCII 字符变 `?`），不会二次抛出。

    Args:
        msg: 要打印的内容（任意类型，内部会 str() 一次）
    """
    text = str(msg)
    try:
        print(text)
    except UnicodeEncodeError:
        try:
            sys.stdout.write(text.encode('ascii', 'replace').decode('ascii') + '\n')
        except Exception:
            pass
    except Exception:
        pass
