# -*- coding: utf-8 -*-
"""词库密钥：读得到就用，读不到就明说 —— **绝不在代码里留一份**。

## 为什么密钥必须外置

词库（`vocabulary.db` 与八个小库）是这个工程唯一不公开的资产：代码全在仓库里，
词库不进 git，只随安装包交付。对交付层做页级加密（SQLCipher）之后，密钥就是
那把锁 —— **它一旦进仓库，加密等于没做**（`git log` 里翻一下就拿到了）。

所以本模块只做三件事：去哪儿找、找到怎么用、找不到怎么报。

## 查找顺序（先环境变量，再文件）

1. 环境变量 `ETYMOLOGY_DB_KEY`：64 位十六进制。开发/排障时临时指一把，不用落盘。
2. `resource_root()/dbkey.hex`：打包后是 `_internal\\dbkey.hex`（由 `.spec` 收进去，
   构建机上那份在 `build/private/`，已被 `.gitignore` 挡住）；源码模式下是仓库根。
3. `user_dir()/dbkey.hex`：用户目录。用途只有一个 —— 换库/换密钥时不必重装程序。

**顺序不能反**：用户目录里的文件是可写的，若它优先，一个能写用户目录的人就能
把程序指到他自己的库上。程序自带的那份优先，才谈得上「这是我们的库」。

## 只报来源，不报值

`describe()` 返回的是 `{'present': bool, 'source': 'env'|'resource'|'user'|None}`，
**永远不含密钥本身**。它会出现在 `/api/sysinfo` 与启动日志里，而这两样都会被
用户贴到反馈里 —— 密钥进聊天窗口等于公开。

## 与「明文词库」的关系

没有密钥不是错误：源码模式的词库本来就是明文（`data/unified_db/vocabulary.db`
直接从 `data_processing/` 生成），`opendb` 按**文件头**判断用哪个驱动，
压根不会来问密钥。只有当文件是密文、密钥又找不到时，这里才报错 —— 而且报的是
「怎么办」（把 dbkey.hex 放回哪里），不是「file is not a database」。
"""
from __future__ import print_function

import os

ENV_KEY = 'ETYMOLOGY_DB_KEY'
KEY_FILENAME = 'dbkey.hex'
KEY_HEX_LEN = 64          # 32 字节 = AES-256 的密钥长度


class KeyMissing(Exception):
    """密钥缺失或格式不对。单独一个类型，是为了让启动器能把它翻译成一句人话。"""


# 缓存（见 `load()`）。只存「上一次的结论」，不存别的东西。
_CACHE = {'sig': None, 'result': None}


def _clean(raw):
    """→ (hex, error)。只接受 64 位十六进制；刻意不接受任意口令。

    为什么不接受口令：口令模式每次 `connect` 都要重跑 25.6 万次迭代（实测
    +240 ms/请求，见 `tests/measure_sqlcipher.py` §1），而本工程是「每请求一个
    连接」。所以产品里只有 raw key —— 长度不对就直接报错，别让它在运行时变成
    「打开慢 200 倍」这种查不出来的毛病。
    """
    if raw is None:
        return None, '没有内容'
    text = raw.strip().lstrip('\ufeff')
    # 允许写成 0x 前缀或带空格/冒号分组的十六进制（从某些密钥工具里复制出来的样子）
    for ch in (' ', '\t', '\r', '\n', ':', '-'):
        text = text.replace(ch, '')
    if text.lower().startswith('0x'):
        text = text[2:]
    if len(text) != KEY_HEX_LEN:
        return None, '长度是 %d 个字符，要求 %d 个（32 字节十六进制）' % (len(text), KEY_HEX_LEN)
    try:
        int(text, 16)
    except ValueError:
        return None, '含有非十六进制字符'
    return text.lower(), None


def candidates():
    """→ [(来源, 路径或 None)]，按优先级排列。**不读文件**，只列位置。"""
    out = [('env', None)]
    try:
        import paths
        out.append(('resource', os.path.join(paths.resource_root(), KEY_FILENAME)))
        try:
            out.append(('user', os.path.join(paths.user_dir(), KEY_FILENAME)))
        except Exception:                       # noqa: BLE001
            pass
    except Exception:                           # noqa: BLE001
        # paths 不可用时（比如被单独 import 进测试）只留环境变量这一条，
        # **不要**在这里用 `__file__` 兜底 —— 全工程只有 paths.py 允许读 `__file__`
        # （`tests/check_paths.py` §1 用 AST 钉死）。
        pass
    return out


def load():
    """→ (hex | None, source | None, error | None)。

    三步都失败时 `hex` 是 None 而 `error` 说明最后一个失败原因 ——
    调用方据此决定「按明文打开」还是「拒绝打开」。

    **带缓存**：应用是「每请求一个连接」，每个连接都要密钥，每次都重读文件等于
    给每个请求加一次 `open()`。缓存键是「环境变量的值 + 文件 mtime/size」，
    所以换密钥、换文件、改环境变量都会立刻生效，不需要重启。
    """
    sig = []
    for source, path in candidates():
        if source == 'env':
            sig.append(('env', os.environ.get(ENV_KEY)))
        elif path and os.path.isfile(path):
            try:
                st = os.stat(path)
                sig.append((path, st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((path, None, None))
        else:
            sig.append((path, None, None))
    sig = tuple(sig)
    if _CACHE.get('sig') == sig and _CACHE.get('result') is not None:
        return _CACHE['result']
    result = _load_uncached()
    _CACHE['sig'] = sig
    _CACHE['result'] = result
    return result


def _load_uncached():
    errors = []
    for source, path in candidates():
        if source == 'env':
            raw = os.environ.get(ENV_KEY)
            if not raw:
                continue
        else:
            if not path or not os.path.isfile(path):
                continue
            try:
                with open(path, 'r', encoding='utf-8', errors='replace') as fh:
                    raw = fh.read(4096)
            except OSError as e:
                errors.append('%s 读不出来（%s）' % (os.path.basename(path), e))
                continue
        hex_key, err = _clean(raw)
        if hex_key:
            return hex_key, source, None
        errors.append('%s：%s' % (source, err))
    if not errors:
        return None, None, '没有找到密钥（环境变量 %s 未设置，%s 也不存在）' % (
            ENV_KEY, KEY_FILENAME)
    return None, None, '；'.join(errors)


def _raw_key_expr(hex_key):
    """`"x'<64 hex>'"` —— 与 `opendb.raw_key_expr()` 必须逐字节一致。

    为什么这里不 import opendb：opendb 要 import dbkey（取密钥），反过来 import
    会成环。两份实现由 `tests/check_dbkey.py` §3.13 比对，改一处忘了另一处会红。
    """
    return '"x\'%s\'"' % hex_key


def key_expr():
    """→ 可直接拼进 `PRAGMA key = ...` 的表达式，或 None。

    用 raw key 语法 `"x'<64 hex>'"`：SQLCipher 收到它时**跳过口令派生**，
    连接开销从 ~240 ms 掉到 ~0.5 ms（实测）。双引号是语法的一部分，别去改。
    """
    hex_key, _src, _err = load()
    if not hex_key:
        return None
    return _raw_key_expr(hex_key)


def describe():
    """给 `/api/sysinfo` 与启动日志：**只有「有没有、从哪来」，没有值**。"""
    hex_key, source, err = load()
    out = {'present': bool(hex_key), 'source': source}
    if not hex_key:
        out['error'] = err
    return out
