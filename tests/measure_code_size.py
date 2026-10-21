# -*- coding: utf-8 -*-
"""代码规模口径（只读）：文档里「约 4.25 万行」这类数字必须能被一条命令复现。

口径（与 `docs/VERSION_HISTORY.md` 末尾一节完全一致）：
  · `.py`：`web_service/` + `data_processing/` + `morpheme_processing/` + `tests/` + `tools/`
  · `.js`：`frontend/` **递归**（含 `js/` 与 `css/` 下的）
  · `.css` / `.html`：`frontend/` 递归
  · **不含** `archive/`、`data/`、`logs/`、`venv_rag/`、`.codebuddy/`
  · **不含** `frontend/vue_latest/vendor/`（V11.80 起是第三方固定副本：Vue / Cytoscape，
    一行都不是本项目写的。算进去会让「本项目多少行」这个数字失去意义 ——
    和 `venv_rag/` 被排除是同一个理由。它们的版本与哈希由
    `tests/check_offline_assets.py` 管，不由这里管）
为什么要有它：V11.32 曾把「39,000 行」手抄进 6 份文档，改完代码后谁也不知道
哪份是对的。数字有脚本，才谈得上「每个数字都能复现」。

用法：./venv_rag/Scripts/python.exe tests/measure_code_size.py [--list]
"""
import argparse
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY_DIRS = ('web_service', 'data_processing', 'morpheme_processing', 'tests', 'tools')
SKIP_DIRS = {'archive', 'data', 'logs', 'venv_rag', '.codebuddy', '__pycache__', '.git',
             'vendor'}   # V11.80：frontend/vue_latest/vendor 是第三方固定副本，不是本项目代码


def walk(sub, exts):
    out = []
    for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, sub)):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if os.path.splitext(fn)[1] in exts:
                out.append(os.path.join(dirpath, fn))
    return out


def count(path):
    with open(path, 'rb') as f:
        return f.read().count(b'\n') + (0 if _ends_nl(path) else 1)


def _read(path):
    """只给「数模块」用：js/ 下都是 UTF-8，坏字节直接忽略，别让量测脚本自己崩。"""
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def _ends_nl(path):
    with open(path, 'rb') as f:
        f.seek(0, 2)
        if f.tell() == 0:
            return True
        f.seek(-1, 2)
        return f.read(1) == b'\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', action='store_true', help='逐个文件列出')
    a = ap.parse_args()

    py_by_dir = {}
    py_total = 0
    for d in PY_DIRS:
        files = walk(d, {'.py'})
        n = sum(count(p) for p in files)
        py_by_dir[d] = (len(files), n)
        py_total += n

    js = walk('frontend', {'.js'})
    css = walk('frontend', {'.css'})
    html = walk('frontend', {'.html'})
    js_n, css_n, html_n = (sum(count(p) for p in js), sum(count(p) for p in css),
                           sum(count(p) for p in html))
    total = py_total + js_n + css_n + html_n

    print('后端 .py  %s 行' % format(py_total, ','))
    for d in PY_DIRS:
        cnt, n = py_by_dir[d]
        print('   %-20s %5d 个文件  %s 行' % (d, cnt, format(n, ',')))
    # 模块数按内容数，不按「文件数 - 1」：js/ 下还有 api.js / constants.js / utils.js
    # 三个库文件（它们不是 `window.createXxxModule` 模块），减一法会把它们算成模块。
    js_mods = [p for p in js
               if re.search(r'window\.create[A-Za-z]+Module\s*=', _read(p))]
    print('前端 .js  %s 行（%d 个文件 = %d 个模块 + app.js + %d 个库文件）'
          % (format(js_n, ','), len(js), len(js_mods), len(js) - len(js_mods) - 1))
    print('     .css  %s 行' % format(css_n, ','))
    print('     .html %s 行' % format(html_n, ','))
    print('合计       %s 行' % format(total, ','))

    if a.list:
        print('\n前端 .js 逐文件：')
        for p in sorted(js, key=lambda x: -count(x)):
            print('   %6d  %s' % (count(p), os.path.relpath(p, ROOT).replace('\\', '/')))
        print('\ntests/ 逐文件（前 12 大）：')
        for p in sorted(walk('tests', {'.py'}), key=lambda x: -count(x))[:12]:
            print('   %6d  %s' % (count(p), os.path.relpath(p, ROOT).replace('\\', '/')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
