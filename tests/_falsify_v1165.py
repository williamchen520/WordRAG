# -*- coding: utf-8 -*-
"""V11.65 假绿检验：词条直查层（数据库优先）必须真的挡住 MT、真的不越界。

要证明的事（每条改坏都必须让对应守卫变红）：

  A 删掉 `/api/translate` 里的词条分支                —— §6.2 必须红（source 不再是 ecdict）
  B 归一化里去掉 `.lower()`                          —— §1.1 必须红（`Hood` 查不到）
  C 门槛从 7 放宽到 99                                —— §5.1 必须红（常量与文档不一致）
  D 词条层把 key 当译文返回                            —— §6.4 必须红（译文不是中文）
  E 「越改越聪明」：查不到时退一步用第一个词再查一次     —— §4.1 必须红（`a kind of tree` 撞上 `a`）

外加一条**反向约束**：
  F 坏源码（A）+ 把 §6.2 那条断言的条件改成恒真，
    '§6.2 词条的 source 是' 必须消失 —— 消息还在 = 红的是别处
    （铁律 34：按「那条消息消失」判，不按整体变绿）。

全部用 `--skip-db` 跑（这五处都不依赖全库扫描，单跑约 3 秒）；
§5b 的全库复算在正向回归里跑，不在这里重复（假绿检验只证明「能红」）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1165.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ecdict': os.path.join(ROOT, 'web_service', 'ecdict.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'guard': os.path.join(ROOT, 'tests', 'check_dict_layer.py'),
}

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
MSG_SOURCE = '§6.2 词条的 source 是'
MSG_NORM = "§1.1 normalize('Hood')"
MSG_THRESHOLD = '§5.1 MAX_LOOKUP_WORDS'
MSG_CJK = '§6.4 词条译文不是中文'
MSG_FREE = '§4.1 自由文本被当成词条'

# ---- A：删掉词条分支（整块） ----
A_OLD = """        entry, why = ecdict_query.lookup_translation(text)
        if entry:
            return jsonify({
                'original': text,
                'translation': entry['translation'],
                'source': 'ecdict',
                'match': 'exact',
                'key': entry['key'],
                'success': True
            })
"""
A_BAD = """        # （假绿检验：故意删掉词条分支）
"""

# ---- B：归一化去掉 lower ----
B_OLD = "    return ' '.join(str(text or '').lower().split()).rstrip('.:;,!?、。')\n"
B_BAD = "    return ' '.join(str(text or '').split()).rstrip('.:;,!?、。')\n"

# ---- C：门槛放宽 ----
C_OLD = 'MAX_LOOKUP_WORDS = 7\n'
C_BAD = 'MAX_LOOKUP_WORDS = 99\n'

# ---- D：key 当译文 ----
D_OLD = """                'translation': entry['translation'],
                'source': 'ecdict',"""
D_BAD = """                'translation': entry['key'],
                'source': 'ecdict',"""

# ---- E：查不到就退一步用第一个词（「越改越聪明」） ----
E_OLD = """            row = conn.execute(
                'SELECT word, translation FROM entries WHERE word = ? LIMIT 1',
                (key,)).fetchone()"""
E_BAD = """            row = conn.execute(
                'SELECT word, translation FROM entries WHERE word = ? OR word = ? LIMIT 1',
                (key, key.split()[0])).fetchone()"""

FORWARD = [
    ('A 删掉词条分支（词条落到 MT）', 'api', A_OLD, A_BAD, MSG_SOURCE),
    ('B 归一化去掉 lower（Hood 查不到）', 'ecdict', B_OLD, B_BAD, MSG_NORM),
    ('C 门槛 7 → 99（整句键也能查）', 'ecdict', C_OLD, C_BAD, MSG_THRESHOLD),
    ('D 把 key 当译文返回（不是中文）', 'api', D_OLD, D_BAD, MSG_CJK),
    ('E 查不到就用第一个词再查（越改越聪明）', 'ecdict', E_OLD, E_BAD, MSG_FREE),
]

# 反向约束：把 §6.2 那条断言的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = """        ok(j1.get('source') == 'ecdict',
           '§6.2 词条的 source 是 %r，应为 ecdict（说明没走库）' % j1.get('source'))"""
GUARD_RELAX_NEW = """        ok(True,
           '§6.2 词条的 source 是 %r，应为 ecdict（说明没走库）' % j1.get('source'))"""


def run_guard_fast():
    r = subprocess.run([PY, 'tests/check_dict_layer.py', '--skip-db'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.65 假绿检验：词条直查层（数据库优先）')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫 --skip-db（§1/§4/§5/§6）',
                          runner=run_guard_fast, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('F 坏源码（A）+ 把 §6.2 断言条件改成恒真', [
            ('api', A_OLD, A_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_SOURCE)],
        dict(FILES), '守卫 §6.2（反向约束）',
        runner=run_guard_fast)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
