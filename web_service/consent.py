"""consent.py —— 首次启动的免责声明 / 用户协议（V11.81 第 3/5 项）

只做一件事：记住「这台机器上的这个用户，同意过**哪一版**条款」。

为什么按版本号记，而不是只记一个 true
--------------------------------------
商店版的售后里最常见的一句是「我装的时候没看见这条」。条款一旦改过
（比如加一条「不提供一对一技术支持」），只记 `true` 就等于**默认老用户
也同意了新条款** —— 那是在替用户表态，不是免责。

所以判据是两项都对：`accepted is True` **且** `version == DOC_VERSION`。
改了文案 → 把 `DOC_VERSION` 加一 → 所有人（包括老用户）再看一次。

为什么不写 %APPDATA%（Roaming）
-------------------------------
见 `paths.py` 里 `_platform_user_dir()` 的注释：Roaming 会跟着域账户走，
日志/状态这类「属于这台机器」的东西放进去会互相打架。这里与单词本、
翻译记忆、日志同一处：`%LOCALAPPDATA%\\EtymologyRAG\\consent.json`。
（顺带一提：这个位置在**程序目录之外**，所以卸载重装不会重复弹，
换用户账户才会 —— 那正是我们要的粒度。）

写盘失败怎么办（这条最重要）
----------------------------
`accept()` **不抛异常**，返回 `(record, persisted, error)`。路由据此回 200 +
明确字段，前端会把「写不进去」原样说出来，并给一个「仍然进入（本次不记录）」
的按钮 —— 一个永远写不进去、又关不掉的弹窗会把用户锁在门外，那是比没有
弹窗更糟的 bug（本仓库反复踩「静默」与「锁死」两头）。
"""

import json
import os
import time

import paths

#: 条款版本。**改文案必须加一**（前端不写第二份，界面上的版本号也是这里来的）。
#: 1.0 → 1.1（V11.92）：正文 6 段扩成 8 段，补自动更新、请求直连、卸载会删数据、
#: 「不构成考试答案 / 翻译定稿 / 专业决策依据」。**所有老用户会再弹一次**——这是故意的。
DOC_VERSION = '1.1'

FILENAME = 'consent.json'


def consent_path():
    """`<用户目录>/consent.json` 的绝对路径。

    路径只从 `paths.user_dir()` 来（`check_paths.py` §1 的铁律：全工程只许
    `paths.py` 读 `__file__`）。前端要显示这个路径时**问后端要**，不自己拼。
    """
    return os.path.join(paths.user_dir(create=True), FILENAME)


def _now():
    return time.strftime('%Y-%m-%dT%H:%M:%S')


def load():
    """读已有记录。**任何读失败都当作「没同意过」**（fail-closed）。

    半截文件、权限不足、被人手改成乱码 —— 一个都不能让启动崩掉，也一个都
    不能当成"已同意"。
    """
    path = consent_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def status():
    """给 `GET /api/app/firstrun` 的完整状态（前端只读这一个）。"""
    data = load()
    accepted_version = data.get('version') or None
    # `is True` 而不是 `bool(...)`：有人把文件手改成 `"accepted": "yes"` / `1` 时，
    # 隐式真值会把它当成同意。这两个字面量式的差别就是「免责」与「不免责」。
    accepted = (data.get('accepted') is True) and accepted_version == DOC_VERSION
    return {
        'needs_consent': not accepted,
        'doc_version': DOC_VERSION,
        'accepted_version': accepted_version,
        'accepted_at': data.get('accepted_at') or '',
        'path': consent_path(),
    }


def needs_consent():
    return status()['needs_consent']


def accept():
    """记录一次同意。返回 `(record, persisted, error)`；**永不抛异常**。

    `version` 写的是**本模块的 `DOC_VERSION`**，不采信客户端传来的值 ——
    否则一个开着旧页面的标签页就能把「旧版条款」记成新版的同意。
    """
    record = {
        'accepted': True,
        'version': DOC_VERSION,
        'accepted_at': _now(),
    }
    path = consent_path()
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(record, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        # 原子替换：断电/崩溃时要么是旧文件，要么是新文件，不会是半截 JSON
        os.replace(tmp, path)
        return record, True, ''
    except OSError as exc:
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return record, False, '%s: %s' % (type(exc).__name__, exc)
