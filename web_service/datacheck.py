# -*- coding: utf-8 -*-
"""词库完整性对账 —— 「装进来的那些库，到底对不对」。

## 为什么需要它（V11.86）

程序包和词库包是**两个独立安装包**，用户报「页面能打开、查词就报错」时，
现在只能靠猜。而词库最现实的坏法**不是「没装」**——那种情况 `launcher` 已经弹窗了
——而是**装到一半**：

  - 830 MiB 的安装包解出 4.56 GB 的库，中途被中断 / 磁盘写满 / 杀毒软件拦掉一个文件；
  - 主库还在，只是**短了一截**。

这时 SQLite 报的是 `database disk image is malformed`（英文、无上下文），
用户不可能从中知道「该重装词库包」。有了这份对账，`--selftest` 与
`/api/data-status` 能直接给出「哪个库、应该是多少字节、实际多少」。

## 对账依据是 `DATA_VERSION.json`

词库包里带着它，由 `build/windows/make_data_version.py` 生成，记 9 个只读库的
**字节数 + sha256**。本模块只是**读它**，不生成、不修改、不写盘。

三条设计约束：

1. **默认只比字节数**（9 次 `os.path.getsize`，约 1 ms）。sha256 走完全量要
   **96 秒**（实测 49 MB/s，瓶颈是磁盘），只能由命令行 `--selftest --deep`
   显式触发 —— **绝不放进 HTTP 路由**：那等于让一次误点占住一个请求线程 96 秒。
2. **没有清单不算缺陷**。源码模式 / 自己重建词库的开发者本来就不会有
   `DATA_VERSION.json`，此时 `ok=True`、`manifest='missing'`，
   只在备注里说一句「无法对账」。把这种情况判红，会让每个开发者天天看红字。
3. **判据是「实际 < 应有」才算截断**（`truncated`）。实际**更大**只记为
   `size_mismatch`：用户装的是更新一版词库、程序还没升级，是完全正常的状态。

## 一句话结论

`summarize()` 输出单行，直接进 `--selftest` 和接口，例如：

    ok(9/9, 4.56 GB, data=2026.10)
    truncated 1: unified_db/vocabulary.db（应 4533140480 / 实际 2118123520）
"""
from __future__ import print_function

import hashlib
import io
import json
import os
import time

# 清单文件名（与 `build/windows/make_data_version.py` 的 OUT_PATH 同一个名字）
MANIFEST_NAME = 'DATA_VERSION.json'

# 本程序认识的最高 schema。比它新 = 先按认识的字段对账，只在备注里说一句。
SCHEMA_MAX = 1

CHUNK = 4 * 1024 * 1024

# `load_manifest()` 的三种结论（调用方按字符串分支，别用魔法数字）
M_OK = 'ok'
M_MISSING = 'missing'
M_INVALID = 'invalid'


def manifest_path(data_dir):
    """清单在词库目录的**根**上（不在 `unified_db/` 里）。"""
    return os.path.join(data_dir, MANIFEST_NAME)


def _safe_rel(rel):
    """把清单里的 `path` 变成安全的相对路径；不安全就返回 None。

    清单是**从安装包解出来的数据**，不是可信代码。`../..` / 绝对路径 /
    盘符 一律拒绝：否则 `os.path.join(data_dir, rel)` 会跑到词库目录外面去，
    虽然只做 `getsize` 不改文件，但「按数据文件里写的路径去访问任意位置」
    这种习惯本身就不该进主流程。
    """
    if not isinstance(rel, str) or not rel.strip():
        return None
    s = rel.replace('\\', '/').strip()
    if s.startswith('/') or (len(s) > 1 and s[1] == ':'):
        return None
    parts = [p for p in s.split('/') if p not in ('', '.')]
    if not parts or any(p == '..' for p in parts):
        return None
    return os.path.join(*parts)


def load_manifest(data_dir):
    """→ (doc, state, note)。**永远不抛异常**：清单坏了要能报出来，而不是崩。

    `state` 取 `M_OK` / `M_MISSING` / `M_INVALID` 三者之一。
    """
    p = manifest_path(data_dir)
    if not os.path.isfile(p):
        return None, M_MISSING, '没有 %s' % MANIFEST_NAME
    try:
        with io.open(p, encoding='utf-8') as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as e:
        return None, M_INVALID, '%s 读不出来：%s' % (MANIFEST_NAME, e)
    if not isinstance(doc, dict):
        return None, M_INVALID, '%s 顶层不是对象' % MANIFEST_NAME
    dbs = doc.get('databases')
    if not isinstance(dbs, list) or not dbs:
        return None, M_INVALID, '%s 里没有 databases 列表' % MANIFEST_NAME
    return doc, M_OK, ''


def sha256_file(path):
    """分块算 sha256，顺带返回字节数（3.8 也能跑，不用 `hashlib.file_digest`）。"""
    h = hashlib.sha256()
    n = 0
    with open(path, 'rb') as fh:
        while True:
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
            n += len(b)
    return h.hexdigest(), n


def verify(data_dir, deep=False, on_progress=None):
    """对账一次。**只读**，不写盘、不建库、不改环境变量。

    参数
        data_dir     词库根目录（`paths.data_root()`）
        deep         True 时逐个库算 sha256（4.56 GB ≈ 96 秒）；默认只比字节数
        on_progress  可选回调 `fn(rel, done, total)`，deep 模式下每算完一个库调一次

    返回 dict（字段见模块头；`ok` 是唯一结论位）
    """
    t0 = time.time()
    rep = {
        'data_dir': data_dir,
        'manifest': M_MISSING,
        'manifest_note': '',
        'data_version': None,
        'schema': None,
        'expected': 0,          # 清单里记了几个库
        'declared_count': None, # 清单自己写的 db_count（与 expected 不一致 = 清单坏了）
        'present': 0,           # 磁盘上真的存在的
        'total_bytes': 0,       # 实际字节数合计
        'missing': [],          # 清单里有、磁盘上没有
        'unreadable': [],       # 存在但 stat/读 失败（被占用、权限、被杀毒锁住）
        'size_mismatch': [],    # 字节数不符（含更大）
        'truncated': [],        # 实际 < 应有（`size_mismatch` 的子集）
        'hash_mismatch': [],    # deep 模式下内容不符
        'hash_checked': 0,
        'unlisted': [],         # 清单里没写、但路径不安全的条目
        'deep': bool(deep),
        'elapsed_ms': 0,
        'ok': True,
        'notes': [],
    }

    doc, state, note = load_manifest(data_dir)
    rep['manifest'] = state
    rep['manifest_note'] = note
    if doc is None:
        # 没有清单 / 清单坏了。前者正常（源码模式），后者是真问题（安装包解压坏了）
        rep['ok'] = (state == M_MISSING)
        if state == M_MISSING:
            rep['notes'].append('没有词库清单，无法对账（源码模式或自行重建词库时属正常）')
        else:
            rep['notes'].append(note)
        rep['elapsed_ms'] = int((time.time() - t0) * 1000)
        return rep

    entries = []
    for d in doc['databases']:
        if not isinstance(d, dict):
            continue
        rel = _safe_rel(d.get('path'))
        if rel is None:
            rep['unlisted'].append(str(d.get('path')))
            continue
        entries.append((rel, d))

    rep['data_version'] = doc.get('data_version')
    rep['schema'] = doc.get('schema')
    rep['expected'] = len(entries)
    rep['declared_count'] = doc.get('db_count')

    if rep['declared_count'] is not None and rep['declared_count'] != len(entries):
        rep['ok'] = False
        rep['notes'].append('清单自相矛盾：db_count=%s，databases 实际 %d 条'
                            % (rep['declared_count'], len(entries)))
    if isinstance(rep['schema'], int) and rep['schema'] > SCHEMA_MAX:
        rep['notes'].append('清单 schema=%s 比本程序认识的 %d 新，按已知字段对账'
                            % (rep['schema'], SCHEMA_MAX))

    total = max(1, len(entries))
    for idx, (rel, d) in enumerate(entries):
        p = os.path.join(data_dir, rel)
        # 报告里一律用**清单里的写法**（正斜杠）：`unified_db/vocabulary.db`。
        # 用 os.sep 拼出来的 `unified_db\vocabulary.db` 在 Windows 上看是对的，
        # 但用户把这段话贴进 issue、或与清单对照时，多一层转义就成了噪声。
        disp = rel.replace(os.sep, '/')
        want = d.get('bytes')
        try:
            actual = os.path.getsize(p)
        except OSError:
            if os.path.exists(p):
                rep['unreadable'].append(disp)
                rep['ok'] = False
            else:
                rep['missing'].append(disp)
                rep['ok'] = False
            if deep and on_progress:
                on_progress(disp, idx + 1, total)
            continue
        rep['present'] += 1
        rep['total_bytes'] += actual
        if isinstance(want, int) and actual != want:
            rep['size_mismatch'].append({'path': disp, 'expect': want, 'actual': actual})
            if actual < want:
                rep['truncated'].append(disp)
            rep['ok'] = False
        if deep:
            try:
                digest, _ = sha256_file(p)
            except OSError as e:
                rep['unreadable'].append(disp)
                rep['ok'] = False
                digest = None
                rep['notes'].append('%s 算 sha256 失败：%s' % (disp, e))
            if digest is not None:
                rep['hash_checked'] += 1
                if d.get('sha256') and digest != d.get('sha256'):
                    rep['hash_mismatch'].append(disp)
                    rep['ok'] = False
            if on_progress:
                on_progress(disp, idx + 1, total)

    if rep['unlisted']:
        rep['ok'] = False
        rep['notes'].append('清单里有 %d 条路径不安全（绝对路径或含 ..），已拒绝'
                            % len(rep['unlisted']))

    rep['elapsed_ms'] = int((time.time() - t0) * 1000)
    return rep


def _mb(n):
    return '%.2f GB' % (n / 1024.0 ** 3) if n >= 1024 ** 3 else '%.1f MB' % (n / 1048576.0)


def summarize(rep):
    """把报告压成**一行**（`--selftest` 与接口共用，避免两处各写一套话术）。"""
    if rep.get('manifest') == M_MISSING:
        return 'unknown（没有 %s，无法对账）' % MANIFEST_NAME
    if rep.get('manifest') == M_INVALID:
        return 'invalid（%s）' % (rep.get('manifest_note') or '清单读不出来')
    bits = []
    ver = rep.get('data_version') or '?'
    if rep.get('ok'):
        head = 'ok(%d/%d, %s, data=%s' % (rep.get('present', 0), rep.get('expected', 0),
                                          _mb(rep.get('total_bytes', 0)), ver)
        if rep.get('deep'):
            head += ', sha256 %d 个' % rep.get('hash_checked', 0)
        return head + ')'
    if rep.get('truncated'):
        bits.append('truncated %d: %s' % (len(rep['truncated']),
                                          ', '.join(rep['truncated'][:3])))
    if rep.get('missing'):
        bits.append('missing %d: %s' % (len(rep['missing']),
                                        ', '.join(rep['missing'][:3])))
    grow = [m for m in rep.get('size_mismatch', [])
            if m['path'] not in rep.get('truncated', [])]
    if grow:
        bits.append('size %d: %s' % (len(grow), ', '.join(m['path'] for m in grow[:3])))
    if rep.get('hash_mismatch'):
        bits.append('sha256 %d: %s' % (len(rep['hash_mismatch']),
                                       ', '.join(rep['hash_mismatch'][:3])))
    if rep.get('unreadable'):
        bits.append('unreadable %d: %s' % (len(rep['unreadable']),
                                           ', '.join(rep['unreadable'][:3])))
    if rep.get('unlisted'):
        bits.append('bad-path %d' % len(rep['unlisted']))
    if not bits:
        bits.append('; '.join(rep.get('notes') or ['not ok']))
    return 'FAIL(data=%s) %s' % (ver, '; '.join(bits))


def detail_lines(rep, limit=12):
    """多行明细（`--selftest --deep` 与 `/api/data-status` 的 `detail` 字段用）。"""
    out = []
    for m in rep.get('size_mismatch', [])[:limit]:
        flag = '截断' if m['path'] in rep.get('truncated', []) else '偏大'
        out.append('%s %s：应 %d 字节 / 实际 %d 字节（%s）'
                   % (flag, m['path'], m['expect'], m['actual'],
                      _mb(m['expect']) + ' / ' + _mb(m['actual'])))
    for rel in rep.get('missing', [])[:limit]:
        out.append('缺失 %s' % rel)
    for rel in rep.get('unreadable', [])[:limit]:
        out.append('读不出 %s（被占用 / 权限 / 被杀毒锁住）' % rel)
    for rel in rep.get('hash_mismatch', [])[:limit]:
        out.append('内容不符 %s（字节数对得上，内容被改过）' % rel)
    for rel in rep.get('unlisted', [])[:limit]:
        out.append('路径不安全，已拒绝 %r' % rel)
    for s in rep.get('notes', [])[:limit]:
        out.append(s)
    return out
