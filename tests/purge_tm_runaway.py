#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""清掉翻译记忆里**已经写进去的复读行**（V11.95 的事故清理工具）。

## 为什么需要它

`tm_store.looks_runaway` 拦的是**以后**的写入；已经被污染的行不会自己消失。
而 TM 的纪律是「已有的行不覆盖」—— 坏行一旦在库里，模型就永远没机会重翻
（2026-10-22 `biology` 实测：之后每次访问都 `source=tm` 命中它）。

所以清理只有一条路：**删掉那一行**，下次访问重新翻译（`remember()` 会写新的）。

## 用法

    # 先看（默认 dry-run，什么都不改）
    ./venv_rag/Scripts/python.exe tests/purge_tm_runaway.py
    ./venv_rag/Scripts/python.exe tests/purge_tm_runaway.py --db "C:/Users/x/AppData/Local/EtymologyRAG/translation_tm.db"

    # 真删（删之前先把整个库备份到同目录 *.bak-purge-<时间>）
    ./venv_rag/Scripts/python.exe tests/purge_tm_runaway.py --apply

默认库走 `tm_store.db_path()`（用户目录），与程序运行时用的是同一个。
"""
import argparse
import io
import os
import shutil
import sqlite3
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import tm_store      # noqa: E402


def find_runaway(path):
    """返回 [(key, translation), ...]，全部通过 `tm_store.looks_runaway` 判定。"""
    conn = sqlite3.connect('file:%s?mode=ro' % path.replace('\\', '/'), uri=True)
    try:
        rows = conn.execute(
            'SELECT key, translation FROM %s' % tm_store.TABLE).fetchall()
    finally:
        conn.close()
    return [(k, t) for k, t in rows if tm_store.looks_runaway(t, k)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None, help='默认走 tm_store.db_path()')
    ap.add_argument('--apply', action='store_true', help='真删（默认只看）')
    a = ap.parse_args()

    path = a.db or tm_store.db_path()
    if not path or not os.path.exists(path):
        print('库不存在：%r（没有可清理的东西）' % path)
        return 0
    print('库：%s' % path)

    bad = find_runaway(path)
    print('可疑行：%d 条' % len(bad))
    for k, t in bad:
        print('  key %5d 字符 / 译文 %5d 字符（比值 %.2f）' % (
            len(k), len(t), len(t) / max(1, len(k))))
        print('    原文头：%s' % k[:70].replace('\n', ' '))
        print('    译文头：%s' % t[:70].replace('\n', ' '))

    if not bad:
        print('无需处理。')
        return 0
    if not a.apply:
        print('\n（dry-run，未改动。加 --apply 才会删）')
        return 0

    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    bak = path + '.bak-purge-' + stamp
    shutil.copyfile(path, bak)
    print('\n已备份：%s' % bak)

    conn = sqlite3.connect(path)
    try:
        cur = conn.executemany('DELETE FROM %s WHERE key = ?' % tm_store.TABLE,
                               [(k,) for k, _ in bad])
        conn.commit()
        print('已删除 %d 行 —— 下次访问会重新翻译' % cur.rowcount)
    finally:
        conn.close()
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
