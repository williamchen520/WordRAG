# -*- coding: utf-8 -*-
"""打开词库的**唯一入口**：按文件头决定用哪个驱动，调用方不必知道有没有加密。

## 为什么必须有一个唯一入口

词库有两种形态，同一次运行里只可能出现一种，但代码里**同时**要支持：

| 形态 | 谁在用 | 打开方式 |
|---|---|---|
| 明文 | 源码模式 / `data_processing/` 生成的库 | `sqlite3.connect` |
| 密文 | 交付给用户的安装包（SQLCipher 页级加密） | `sqlcipher3` + `PRAGMA key` |

如果每个模块自己判断，一定会演变成「二十几个地方各判一次，其中两个判错」——
而判错的后果是**静默**的：`sqlite3.connect` 打开密文库只会得到
`file is not a database`，被 `except sqlite3.Error` 吞掉之后，界面上就成了
「这个词没有词源数据」—— 和「这个词真的没有」长得一模一样。

## 怎么判：看头 16 字节，不看扩展名、不看配置

    b'SQLite format 3\\x00'  →  明文库（SQLite 自己的魔数）
    其它（随机 salt/IV）      →  密文库

这条判据不需要配置、不需要密钥、不依赖路径，代价是读 16 字节。
反过来，**用配置开关决定驱动**是最容易出事的设计：开关说明文、文件是密文
（或反过来），就会出现「同一个库在两台机器上行为不同」这种最难查的故障。

## 异常类型：两家的类互相不是子类

`sqlcipher3.dbapi2.Error` **不是** `sqlite3.Error` 的子类（实测 `issubclass` 为 False，
它俩各自继承 `Exception`）。所以本模块把两套异常**并成元组**导出：

    except opendb.Error as e:      # 两个驱动都接得住

只写 `except sqlite3.Error` 的后果不是洁癖问题：密文库抛出的 OperationalError
会一路冒到 Flask 的 500 钩子，「表不存在」这种正常降级会被当成崩溃上报。

> 约定：调用方一律写 `opendb.Error` / `opendb.OperationalError`，
> **不要** `from opendb import Error`（那样拿到的是 import 那一刻的元组，之后不再更新）。

## 只读连接用 URI，不用 `PRAGMA query_only`

`file:...?mode=ro` 由 SQLite 在打开阶段就拒写；`PRAGMA query_only` 只是「你可以写但
我不让」，一条 `PRAGMA query_only=0` 就关掉了。词库是用户的资产，交付之后一个字节
都不该改 —— 所以走 `mode=ro`。

`ro_uri()` 用 `Path.as_uri()` 做百分号编码：手写 `'file:%s?mode=ro' % p` 在含空格或
中文的路径上会打不开（`D:/我的 文档/x.db`），这条路是踩过的。
"""
from __future__ import print_function

import os
import sqlite3

import dbkey

PLAIN_HEADER = b'SQLite format 3\x00'
HEADER_BYTES = 16

# 明文模式下没有 sqlcipher3 是**正常**的（源码模式），所以这里只降级、不报错。
try:
    import sqlcipher3.dbapi2 as _SC
    _SC_IMPORT_ERROR = None
except Exception as _e:                          # noqa: BLE001
    _SC = None
    _SC_IMPORT_ERROR = '%s: %s' % (type(_e).__name__, _e)


def _pair(name):
    mine = getattr(sqlite3, name)
    theirs = getattr(_SC, name, None) if _SC is not None else None
    return (mine, theirs) if theirs is not None and theirs is not mine else (mine,)


# `except opendb.Error:` 一句话兜住两个驱动（元组是 except 支持的写法）。
# V11.135：把 `dbkey.KeyMissing` 也并进来 —— 运行期密钥缺失/损坏时，各查询层
# 原本只捕 `opendb.Error`，会从设计的 `available:false` 降级态变成 500。
# 它仍可单独 `except opendb.KeyMissing` 拿到更精确的提示。
Error = _pair('Error') + (dbkey.KeyMissing,)
DatabaseError = _pair('DatabaseError')
OperationalError = _pair('OperationalError')
IntegrityError = _pair('IntegrityError')
ProgrammingError = _pair('ProgrammingError')
InterfaceError = _pair('InterfaceError')

# 密钥缺失**不是**数据库错误（库本身是好的，是环境缺东西）——单独一个类型，
# 让启动器能给出「把 dbkey.hex 放回去」这句话，而不是一句 file is not a database。
KeyMissing = dbkey.KeyMissing


def ro_uri(path):
    """本地路径 → 只读 URI（百分号编码，含空格/中文都不会坏）。"""
    from pathlib import Path
    try:
        return Path(os.path.abspath(path)).as_uri() + '?mode=ro'
    except ValueError:
        # `Path.as_uri()` 在相对路径上会抛；退回手工拼接，至少还能试一次
        return 'file:%s?mode=ro' % os.path.abspath(path).replace('\\', '/')


def file_kind(path):
    """→ 'missing' | 'empty' | 'plain' | 'encrypted'。**只读文件头，不连库。**"""
    try:
        size = os.path.getsize(path)
    except OSError:
        return 'missing'
    if size == 0:
        return 'empty'
    try:
        with open(path, 'rb') as fh:
            head = fh.read(HEADER_BYTES)
    except OSError:
        return 'missing'
    if len(head) < HEADER_BYTES:
        # 短于一个头部的不可能是有效 SQLite；别在这里假装认识，交给驱动去报错
        return 'plain' if head.startswith(PLAIN_HEADER[:len(head)]) else 'encrypted'
    return 'plain' if head == PLAIN_HEADER else 'encrypted'


def is_encrypted(path):
    return file_kind(path) == 'encrypted'


def raw_key_expr(hex_key):
    """64 位十六进制 → SQLCipher 的 raw key 表达式 `"x'<hex>'"`。

    raw key 的意思是「这就是 32 字节密钥本身，别再拿去派生」—— SQLCipher 收到它
    会**跳过口令派生**（25.6 万次迭代），连接开销从 ~240 ms 掉到 ~0.5 ms。
    双引号是语法的一部分：写成 `x'...'`（单引号）会被当成表达式而报语法错。
    """
    return '"x\'%s\'"' % hex_key


def _apply_key(conn, path):
    """给密文连接装密钥。密钥缺失 → 抛 `dbkey.KeyMissing`，**不是** OperationalError。"""
    expr = dbkey.key_expr()
    if not expr:
        _hex, _src, err = dbkey.load()
        raise dbkey.KeyMissing(
            '找不到密钥：%s\n'
            '  词库：%s\n'
            '  「头 16 字节不是 SQLite 魔数」有两种可能，修法不同：\n'
            '    ① 这是加密词库 —— 把 dbkey.hex 放到程序目录（打包版是 _internal\\）'
            '或用户目录，\n'
            '       或用环境变量 ETYMOLOGY_DB_KEY 指定 64 位十六进制密钥；\n'
            '    ② 这个文件不是 SQLite 数据库（复制/下载时损坏）—— 需要重装词库包。'
            % (err, path))
    conn.execute('PRAGMA key = %s' % expr)
    # 触发一次真实读页：SQLCipher 的密钥校验是**懒**的，不读页就不知道对不对。
    # 少了这一步，错密钥会拖到第一条业务查询才炸，栈里看不出是密钥问题。
    conn.execute('SELECT count(*) FROM sqlite_master').fetchone()
    return conn


def _row_class(conn):
    """`sqlite3.Row` **只认 `sqlite3.Cursor`**；换成 sqlcipher 的游标会抛
    `TypeError: Row() argument 1 must be sqlite3.Cursor, not ...Cursor` ——
    而且是在 `fetchall()` 那一刻才炸（连接、查询都正常）。

    这条是实测踩出来的：`db_guard.validate` 是第一个撞上的地方（启动即崩）。
    所以 row_factory 不能由调用方写死 `sqlite3.Row`，必须按连接的实际类型选。
    """
    if _SC is not None and isinstance(conn, _SC.Connection):
        return _SC.Row
    return sqlite3.Row


def connect(path, ro=True, timeout=None, row=False):
    """打开任意一个词库。`ro=True` 时走 `mode=ro`；`row=True` 时设好 `Row` 工厂。"""
    if not path:
        raise ValueError('数据库路径为空')
    if file_kind(path) == 'encrypted':
        if _SC is None:
            raise dbkey.KeyMissing(
                '词库是加密的，但当前 Python 环境没有 sqlcipher3（%s）。\n'
                '  源码模式下先装：./venv_rag/Scripts/python.exe -m pip install '
                'sqlcipher3-wheels' % _SC_IMPORT_ERROR)
        kwargs = {}
        if timeout is not None:
            kwargs['timeout'] = timeout
        conn = _SC.connect(ro_uri(path) if ro else path, uri=bool(ro), **kwargs)
        try:
            conn = _apply_key(conn, path)
        except Exception:
            conn.close()
            raise
    else:
        # 明文（含 missing / empty：让驱动按它本来的方式报错或建库，与改动前完全一致）
        kwargs = {}
        if timeout is not None:
            kwargs['timeout'] = timeout
        if ro:
            conn = sqlite3.connect(ro_uri(path), uri=True, **kwargs)
        else:
            conn = sqlite3.connect(path, **kwargs)
    if row:
        conn.row_factory = _row_class(conn)
    return conn


def connect_ro(path, timeout=None, row=False):
    return connect(path, ro=True, timeout=timeout, row=row)


def connect_rw(path, timeout=None, row=False):
    return connect(path, ro=False, timeout=timeout, row=row)


def describe(path=None):
    """诊断信息，给 `/api/sysinfo` / 排障用。**绝不含密钥本身。**"""
    out = {'sqlcipher': None, 'sqlcipher_error': _SC_IMPORT_ERROR,
           'key': dbkey.describe()}
    if _SC is not None:
        try:
            con = _SC.connect(':memory:')
            out['sqlcipher'] = con.execute('PRAGMA cipher_version').fetchone()[0]
            con.close()
        except Exception as e:                  # noqa: BLE001
            out['sqlcipher_error'] = '%s: %s' % (type(e).__name__, e)
    if path:
        out['kind'] = file_kind(path)
        try:
            out['bytes'] = os.path.getsize(path)
        except OSError:
            out['bytes'] = None
    return out
