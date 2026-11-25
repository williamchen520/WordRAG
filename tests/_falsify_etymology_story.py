#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_etymology_story.py —— 假绿检验：check_etymology_story.py 会不会红。

每个变异对着守卫里一条具体断言：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或断言写成了恒真）。

变异（都落在 web_service/ai_helper.py 的 AIHelper.etymology_story）：
  A  去掉 build_context 调用（另写死 prompt）—— §0 源码级断言先拦下
  B  chain 判据改成 bool(etymology_detail_by_source)—— §0 的 _render_etymology_chain 断言红
  C  无 AI 分支不下发 chain（删 'chain': chain）—— §0 断言红
  D  问题文本去掉「词源故事」（改成不命中分支）—— §0 命中分支断言红

CRLF 处理：仓库 core.autocrlf=true，工作区是 CRLF。锚点按 LF 写、读盘先归一成 LF
再比，改完按原换行符写回；还原用字节级备份。

用法：python tests/_falsify_etymology_story.py
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web_service', 'ai_helper.py')
GUARD = os.path.join(ROOT, 'tests', 'check_etymology_story.py')
_VENV_PY = ROOT + '/venv_rag/Scripts/python.exe'
PY = _VENV_PY if os.path.isfile(_VENV_PY) else sys.executable
TIMEOUT = 60

_BACKUP = {}


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding='utf-8', newline='') as fh:
        s = fh.read()
    crlf = '\r\n' in s
    norm = s.replace('\r\n', '\n')
    if old not in norm:
        return False
    patched = norm.replace(old, new, 1)
    if crlf:
        patched = patched.replace('\n', '\r\n')
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(patched)
    return True


def restore_all():
    for p, blob in list(_BACKUP.items()):
        with io.open(p, 'wb') as fh:
            fh.write(blob)
    _BACKUP.clear()


def run():
    try:
        r = subprocess.run([PY, GUARD], capture_output=True, text=True,
                           encoding='utf-8', timeout=TIMEOUT)
        return r, False
    except subprocess.TimeoutExpired:
        return None, True


def mutate(name, old, new, expect_section):
    if not replace_text(SRC, old, new):
        print('  [skip] 锚点没命中，变异没生效：%s' % name)
        return False
    try:
        r, timed_out = run()
    finally:
        restore_all()   # 还原（无论红绿/超时都还原）
    if timed_out:
        print('  MISS %s  rc=TIMEOUT（改坏后拖死，守卫没干净地红）' % name)
        return False
    hit = (expect_section in r.stdout)
    ok = (r.returncode != 0) and hit
    print('  %s %s  rc=%d  命中[%s]=%s'
          % ('HIT ' if ok else 'MISS', name, r.returncode, expect_section, hit))
    return ok


def main():
    print('=== 假绿检验：check_etymology_story.py 会不会红 ===')
    results = []

    # A. 去掉 build_context 调用（另写死 prompt）—— §0 源码级断言先拦下
    results.append(mutate(
        'A 不复用 build_context',
        '        context = self.build_context(\n'
        '            question, [word], [word_info] if word_info else [])',
        '        context = "写死的 prompt，绕过严格性总纲"',
        '§0'))

    # B. chain 判据改成 bool(etymology_detail_by_source) —— §0 断言红
    results.append(mutate(
        'B chain 判据改成 bool(etymology_detail)',
        '        chain = self._render_etymology_chain(etym_detail_by_source)',
        '        chain = ["有词源链"] if bool(etym_detail_by_source) else []',
        '§0'))

    # C. 无 AI 分支不下发 chain —— §0 断言红
    results.append(mutate(
        'C 无 AI 分支不下发 chain',
        "                'chain': chain,\n"
        "                'etymology_detail': etym_detail_by_source,\n"
        "                'query_time': round(time.time() - start_time, 2),\n"
        "                'model': None,\n"
        "                'ai': ai,",
        "                'etymology_detail': etym_detail_by_source,\n"
        "                'query_time': round(time.time() - start_time, 2),\n"
        "                'model': None,\n"
        "                'ai': ai,",
        '§0'))

    # D. 问题文本去掉「词源故事」—— §0 命中分支断言红
    results.append(mutate(
        'D 问题文本不命中分支',
        "        question = (\"请讲一下 %s 的词源故事，基于数据库数据分析它的词源演变脉络、\"",
        "        question = (\"请分析 %s 的构词法，基于数据库数据分析它的构词结构。\"",
        '§0'))

    hits = sum(1 for r in results if r)
    total = len(results)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (total, hits, total - hits))
    return 0 if hits == total else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    finally:
        restore_all()
