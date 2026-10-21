# -*- coding: utf-8 -*-
"""主库连接的**唯一出口**：只读打开 + 启动校验（V11.76）。

## 为什么要有这个文件

`sqlite3.connect(path)` 是 **create 模式**：路径不存在时它不报错，而是当场造出一个
**0 字节空库**。服务照常启动、横幅照常打印，直到第一条查询才抛 `no such table: words`。

仓库里真的长出来过这样一个空壳：`data/vocabulary.db`，0 字节，mtime 2026-10-19 17:42。
它能长出来的条件有两个，缺一不可：

    · `--db` **只查"传没传"，不查"对不对"**（argparse 的 required=True 只管前者）
    · 连库一律 create 模式，**没有任何一处** `mode=ro`

于是"敲错一个路径"的代价不是启动失败，而是**得到一个能启动、查什么都是 500 的假服务**。
这类故障最难查：日志里没有任何异常，用户以为服务是好的。

## 两条规矩

1. **主库只读**（`mode=ro`）。主库是 4.2 GB 的只读语料，运行期写它是缺陷；
   只读还顺带把"路径不对"变成**立刻失败的报错**，而不是静默建库。
2. **启动即校验**（`validate`）。五道闸门全过才允许 `app.run()`：

   | 闸门 | 不过时的症状（改造前） |
   |---|---|
   | 文件存在 | 静默生成 0 字节空库 |
   | 大小 > 0 | 同上（文件头都没写） |
   | 是 SQLite（`sqlite_master` 可读） | `file is not a database` 只出现在请求期 |
   | 有 `words` 表 | `no such table: words` 只出现在请求期 |
   | `words` 行数 > 0 | 空表也能启动，搜索永远 0 结果 |

⚠️ **写库的脚本不许用这里的 `connect_ro`**：`data_processing/` 下的一性建库/回填脚本
必须可写。本模块只服务**运行期只读**的主库。

⚠️ 9 个小库（搭配/词网/词频/音标…）各自已经有 `os.path.exists` 前置判断，
不存在"路径写错就造空库"的问题，因此**不并进这里**（铁律 1 说的是"同一判据不写两遍"，
不是"所有连接都塞进一个函数"）。
"""

import os
import sqlite3
import opendb
from pathlib import Path

# 主库必须有的表。只有 `words` 是硬要求：`relations` / `word_sense_tags` /
# `relation_categories` 在早期库里可能缺，缺了只是功能降级（前端本来就有空态）。
REQUIRED_TABLE = 'words'

# 校验通过时回报的行数下限。等于 1 就够了 —— 目的是区分"真库"和"空壳"，
# 不是评审数据质量（那是 `data_processing/` 的活）。
MIN_WORDS = 1


def ro_uri(path):
    """把本地路径变成 SQLite 的只读 URI。

    `Path.as_uri()` 会做百分号编码，所以**含空格或中文的路径**也不会把 URI 撑坏
    （手写 `file:%s?mode=ro` 在 `D:/我的 文档/x.db` 上会失效）。

    V11.83 起实现搬到了 `opendb.ro_uri`（密文库也要用它），这里留一个薄壳：
    本模块的 `connect_ro` 是主库的入口，历史调用方（含 `tests/` 里的守卫）
    认的是这个名字，改名只会制造无谓的 diff。
    """
    return opendb.ro_uri(path)


def connect_ro(path):
    """只读连接。路径不存在会**抛错**，绝不会造出空库。

    V11.83：真正建连接的是 `opendb.connect_ro` —— 它按**文件头**决定用
    `sqlite3` 还是 `sqlcipher3`（交付给用户的词库是加密的）。本函数只负责
    主库这一层的约定：路径非空、只读、`row_factory = Row`。
    """
    if not path:
        raise ValueError('数据库路径为空（--db 必填）')
    return opendb.connect_ro(path, row=True)


def validate(path):
    """→ (ok: bool, detail: str)。detail 在成功时是"行数"，失败时是**人能看懂的原因**。

    ⚠️ 失败原因要具体到"哪个闸门没过"，因为启动日志是用户唯一能看到的线索 ——
    只报一句"数据库不可用"等于把 5 种完全不同的修法（补文件 / 补数据 / 换路径 /
    重建库 / 别用 create 模式）压成一句话。
    """
    if not path:
        return False, '--db 为空'

    if not os.path.exists(path):
        return False, '文件不存在：%s' % path
    if not os.path.isfile(path):
        return False, '不是文件：%s' % path

    size = os.path.getsize(path)
    if size == 0:
        return False, ('0 字节空文件：%s（这是 sqlite3 create 模式留下的空壳，'
                       '不是数据库）' % path)

    try:
        conn = connect_ro(path)
    except opendb.KeyMissing as e:
        # 加密词库 + 没有密钥。这条必须单独说清楚：库是好的，缺的是环境。
        # 混进「不是有效的 SQLite 文件」里，用户会去重装词库（没用）。
        return False, str(e)
    except opendb.Error as e:
        return False, '无法以只读方式打开：%s' % e

    try:
        try:
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        except opendb.DatabaseError as e:
            return False, '不是有效的 SQLite 文件（%s）：%s' % (e, path)

        if REQUIRED_TABLE not in tables:
            return False, '缺少 %s 表（现有 %d 张：%s）' % (
                REQUIRED_TABLE, len(tables), ', '.join(sorted(tables)) or '无')

        n = conn.execute('SELECT COUNT(*) FROM %s' % REQUIRED_TABLE).fetchone()[0]
        if n < MIN_WORDS:
            return False, '%s 表是空的（0 行）：%s' % (REQUIRED_TABLE, path)
    finally:
        conn.close()

    return True, '%d 行' % n


def fail_message(detail):
    """启动失败时打给人看的一段话（`main()` 直接打印它，别再各写一份）。"""
    return (
        '❌ 主库不可用，拒绝启动：%s\n'
        '   为什么直接退出：sqlite3 的 create 模式会给一个不存在的路径静默造出 0 字节空库，\n'
        '   服务照常起来、横幅照常打印，直到第一条查询才 500 —— 那种"假服务"比启动失败难查得多。\n'
        '   正确做法：--db 指向 data/unified_db/vocabulary.db（4.2 GB 的那个五源主库）。'
        % detail
    )
