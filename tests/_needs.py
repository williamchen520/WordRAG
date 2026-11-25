#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tests/_needs.py —— 「本机跑不了」的唯一判据实现（V11.132）

为什么需要它
------------
有二十来个守卫在缺主库时是**崩**的（traceback + rc=1），而不是「声明跑不了」。
后果有两层：

  · 单跑那一条：看日志的人只看到一句 `sqlite3.OperationalError: unable to open
    database file`，分不清是「本机没数据」还是「真回归」。`run_all_guards` 在汇总里
    替它推断出 NODATA 只是**贴标签** —— 救得了看汇总的人，救不了直接跑那一条的人。
  · 更难看的：崩在别的模块里（`opendb.connect` / `brown_corpus.corpus_files`），
    报错位置和守卫自己的断言毫无关系。

判据必须**客观**：问文件在不在、模块能不能 import。不猜报错措辞 —— 措辞是各守卫自己
写的、随时会改（`缺少 [...]` / `FileNotFoundError: …\\data\\…` / `找不到 <路径>`）。
也不拿「`data/` 目录在不在」当判据：本机 `data/` 目录**是存在的**（只剩 `sources/`），
而 4.53 GB 的 `data/unified_db/vocabulary.db` 早就没了 —— 用目录判永远不触发。

用法（`check_skip_contract` 会审这个形状）
------------------------------------------
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2

约定：返回 `None` = 有条件；返回字符串 = 为什么没有（直接打给人看，不带前缀）。
前缀 `[SKIP]` 由调用方打 —— 这样 `check_skip_contract` 的 S1/S2 判据（声明必须
配 rc=2、rc=2 必须说话）能落到**守卫自己**的源码上，而不是藏进这个模块里。
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 主库：4.53 GB 的统一词库。所有「词条 / 释义 / 词源 / 网络」类守卫最终都落到它身上。
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')


def _rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def _detail(rels):
    """把缺失清单压成一句人话：最多列 4 个，其余折成「等 N 个」。"""
    shown = ', '.join(_rel(r) for r in rels[:4])
    if len(rels) > 4:
        shown += ' 等 %d 个' % len(rels)
    return shown


def main_db():
    """主库在不在。返回 None = 在；否则返回原因。"""
    if os.path.isfile(MAIN_DB):
        return None
    return ('本机没有主库 %s（4.53 GB 统一词库）—— 这条守卫没跑，不是通过也不是失败'
            % _rel(MAIN_DB))


def data_file(rel, label='数据文件'):
    """单个数据文件（相对仓库根的路径，如 `data/sources/brown.zip`）。"""
    p = os.path.join(ROOT, rel)
    if os.path.isfile(p):
        return None
    return '本机没有%s %s —— 这条守卫没跑，不是通过也不是失败' % (label, _rel(p))


def data_files(rels, label='数据文件'):
    """一组数据文件：缺任何一个就算跑不了（缺的列出来，不猜）。"""
    missing = [os.path.join(ROOT, r) for r in rels
               if not os.path.isfile(os.path.join(ROOT, r))]
    if not missing:
        return None
    return ('本机缺 %d 个%s：%s —— 这条守卫没跑，不是通过也不是失败'
            % (len(missing), label, _detail(missing)))


def module(name, label=None):
    """可选依赖（`sqlcipher3` 这类）。返回 None = 装了。"""
    try:
        found = importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        found = False
    if found:
        return None
    return ('当前 Python 环境没有 %s（`import %s` 失败）—— 这条守卫没跑，'
            '不是通过也不是失败' % (label or name, name))
