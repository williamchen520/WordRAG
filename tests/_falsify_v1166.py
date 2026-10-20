# -*- coding: utf-8 -*-
"""V11.66 假绿检验：术语表层（滤镜）必须真的换掉那个括号、且不越界。

要证明的事（每条改坏都必须让**对应**的守卫变红）：

  A 句末拼接不认句末标点（`_END_PUNCT` 清空）        —— §4.2 必须红（会拼出「。（罕用）」）
  B 标签没剥就送 MT（`mt_input` 用原文）              —— §5.6 必须红（滤镜只算不生效）
  C 模板层白名单被放宽（`LABELS` 取 terms 区）        —— §2.2 必须红（V11.64 的 32 条被改）
  D 两个标签也硬拼（`len(hits) != 1` → `not hits`）   —— §3.9 必须红（多标签那条例外被吃掉）
  E 语言守卫只剩 en（去掉 target 必须是 zh）          —— §5.14 必须红（会给日语也套中文标签）

外加一条**反向约束**：
  F 坏源码（A）+ 把 §4.2 的断言条件改成恒真，
    '§4.2 句末标签应插在句号' 必须消失 —— 消息还在 = 红的是别处
    （铁律 34：按「那条消息消失」判，不按整体变绿）。

全部用 `--skip-db` 跑（这五处都不依赖全库扫描，单跑约 2 秒）；
§6 的全库对账在正向回归里跑，不在这里重复（假绿检验只证明「能红」）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1166.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'glossary': os.path.join(ROOT, 'web_service', 'glossary.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'guard': os.path.join(ROOT, 'tests', 'check_glossary.py'),
}

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
MSG_PUNCT = '§4.2 句末标签应插在句号'
MSG_MASK = '§5.6 送进 MT 的文本仍带标签'
MSG_LABELS = '§2.2 模板层标签不是 32 条'
MSG_MULTI = '（两个标签：本层不做，交 MT）'
MSG_LANG = '§5.14 target_lang=ja'

# ---- A：句末拼接不认标点 ----
A_OLD = "_END_PUNCT = u'\\u3002\\uff0e.!?\\uff01\\uff1f'\n"
A_BAD = "_END_PUNCT = u''\n"

# ---- B：标签没剥就送 MT ----
B_OLD = "            mt_input = gplan['masked'] if gplan is not None else text\n"
B_BAD = "            mt_input = text\n"

# ---- C：模板层白名单取错了区 ----
C_OLD = "LABELS = _DATA['labels']\n"
C_BAD = "LABELS = _DATA['terms']\n"

# ---- D：两个标签也硬拼 ----
D_OLD = """    if len(hits) != 1:
        return None
"""
D_BAD = """    if not hits:
        return None
"""

# ---- E：语言守卫只剩 en ----
E_OLD = ("    if str(source_lang).lower().startswith('en') "
         "and str(target_lang).lower().startswith('zh'):\n")
E_BAD = "    if str(source_lang).lower().startswith('en'):\n"

FORWARD = [
    ('A 句末拼接不认标点（拼出「。（罕用）」）', 'glossary', A_OLD, A_BAD, MSG_PUNCT),
    ('B 标签没剥就送 MT（滤镜只算不生效）', 'api', B_OLD, B_BAD, MSG_MASK),
    ('C 模板层白名单取了 terms 区（32 条被改）', 'glossary', C_OLD, C_BAD, MSG_LABELS),
    ('D 两个标签也硬拼（多标签例外被吃掉）', 'glossary', D_OLD, D_BAD, MSG_MULTI),
    ('E 语言守卫只剩 en（日语也套中文标签）', 'api', E_OLD, E_BAD, MSG_LANG),
]

# 反向约束：把 §4.2 那条断言的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = """    ok(got == u'\\u4e00\\u9897\\u884c\\u661f\\uff1b\\u547d\\u8fd0\\u6216\\u8fd0\\u6c14\\uff08\\u6bd4\\u55bb\\uff09\\u3002',
       '§4.2 句末标签应插在句号**前**，实得 %r' % got)"""
GUARD_RELAX_NEW = """    ok(True,
       '§4.2 句末标签应插在句号**前**，实得 %r' % got)"""


def run_guard_fast():
    r = subprocess.run([PY, 'tests/check_glossary.py', '--skip-db'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.66 假绿检验：术语表层（滤镜）')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫 --skip-db（§1–§5/§8/§9）',
                          runner=run_guard_fast, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('F 坏源码（A）+ 把 §4.2 断言条件改成恒真', [
            ('glossary', A_OLD, A_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_PUNCT)],
        dict(FILES), '守卫 §4.2（反向约束）',
        runner=run_guard_fast)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
