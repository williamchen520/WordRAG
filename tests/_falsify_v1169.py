# -*- coding: utf-8 -*-
"""V11.69 假绿检验：翻译链路账本必须真的记、记对、记全。

要证明的事（每条改坏都必须让**对应**的守卫变红）：

  A  删掉模板分支的 hit('template')            —— §2.6 + §7.3 必须红
  B  分母改回 `'/api/translate' in path`        —— §4.2 / §4.3 必须红（查账本自己加数）
  C  删掉 after_request 的 unrecorded 兜底      —— §5.2 必须红（异常路径静默消失）
  D  MT 计时去掉 try/finally                    —— §6.5 必须红（只统计成功的调用）
  E  hit() 不再校验层名（静默建桶）             —— §1.2 必须红
  F  snapshot() 返回内部 dict 本体              —— §1.4 必须红
  G  note_mt() 顺手也改桶                       —— §1.9 必须红（桶与耗时混算）

⚠️ 注意 A 的失败面**不包含守恒律**（§3.2 不会红）：漏记的出口会被
`after_request` 记成 `unrecorded`，总数仍然对得上。这不是缺陷，是分工 ——
**守恒律抓「整条请求没记」，逐出口（§2）和静态（§7）抓「桶分错」**。
两者少一个都不够，所以这一条的 marker 必须落在 §2.6 / §7.3 上。

外加一条**反向约束**：
  A 坏源码 + 把 §2.6 断言条件改成恒真，
    '§2.6 template 桶不是 1' 这条消息必须消失 —— 消息还在 = 红的是别处
    （铁律 34：按「那条消息消失」判，不按整体变绿）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1169.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ledger': os.path.join(ROOT, 'web_service', 'translate_ledger.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'guard': os.path.join(ROOT, 'tests', 'check_translate_ledger.py'),
}

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
MSG_TPL_BUCKET = '§2.6 template 桶不是 1'
MSG_STATIC = '§7.3 这些 return 出口前面没有'
MSG_DENOM = '§4.2 查账本污染了分母'
MSG_TOTAL = '§4.3 查账本污染了账本本身'
MSG_UNREC = '§5.2 异常请求没被记成 unrecorded'
MSG_TIMING = '§6.5 模型抛异常的调用没计入耗时'
MSG_BADNAME = '§1.2 拼错的层名没有抛异常'
MSG_ALIAS = '§1.4 snapshot() 返回的是内部 dict 本体'
MSG_MIXED = '§1.9 note_mt() 不该改桶'

# ---- A：删掉模板分支的记账 ----
A_OLD = """        if tpl:
            translate_ledger.hit('template')
            return jsonify({"""
A_BAD = """        if tpl:
            return jsonify({"""

# ---- B：分母退回「包含」匹配 ----
B_OLD = "    elif path.rstrip('/') == '/api/translate':"
B_BAD = "    elif '/api/translate' in path:"

# ---- C：去掉 unrecorded 兜底 ----
C_OLD = """        if not recorded:
            translate_ledger.hit('unrecorded')"""
C_BAD = """        if False:
            translate_ledger.hit('unrecorded')"""

# ---- D：MT 计时不用 try/finally ----
D_OLD = """            _mt_t0 = time.time()
            try:
                translation = AI_HELPER.translate(mt_input, source_lang=source_lang, target_lang=target_lang)
            finally:
                translate_ledger.note_mt((time.time() - _mt_t0) * 1000)"""
D_BAD = """            _mt_t0 = time.time()
            translation = AI_HELPER.translate(mt_input, source_lang=source_lang, target_lang=target_lang)
            translate_ledger.note_mt((time.time() - _mt_t0) * 1000)"""

# ---- E：层名校验去掉，静默建桶 ----
E_OLD = """    if layer not in _STATS:
        raise ValueError('未知的翻译层 %r（合法值：%s）' % (layer, ', '.join(LAYERS)))"""
E_BAD = """    _STATS.setdefault(layer, 0)"""

# ---- F：快照返回内部本体 ----
F_OLD = "        layers = dict(_STATS)"
F_BAD = "        layers = _STATS"

# ---- G：耗时统计顺手改桶 ----
G_OLD = """    with _LOCK:
        ms = float(ms)
        _MT['calls'] += 1"""
G_BAD = """    with _LOCK:
        ms = float(ms)
        _STATS['mt'] += 1
        _MT['calls'] += 1"""

FORWARD = [
    ('A 删掉模板分支的记账（那一层流量凭空消失）', 'api', A_OLD, A_BAD, MSG_TPL_BUCKET),
    ('A2 同一个坏法也被静态检查抓住', 'api', A_OLD, A_BAD, MSG_STATIC),
    ('B 分母退回包含匹配（查账本 = 一次翻译）', 'api', B_OLD, B_BAD, MSG_DENOM),
    ('B2 查账本把自己的数加进了账本', 'api', B_OLD, B_BAD, MSG_TOTAL),
    ('C 去掉 unrecorded 兜底（异常静默消失）', 'api', C_OLD, C_BAD, MSG_UNREC),
    ('D MT 计时去掉 try/finally（只统计成功的）', 'api', D_OLD, D_BAD, MSG_TIMING),
    ('E hit() 不校验层名（静默建桶）', 'ledger', E_OLD, E_BAD, MSG_BADNAME),
    ('F 快照返回内部本体（外部能改账本）', 'ledger', F_OLD, F_BAD, MSG_ALIAS),
    ('G 耗时统计顺手改桶（桶与耗时混算）', 'ledger', G_OLD, G_BAD, MSG_MIXED),
]

# 反向约束：把 §2.6 那条断言的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = """        ok(L['template'] == 1, '§2.6 template 桶不是 1：%r' % L['template'])"""
GUARD_RELAX_NEW = """        ok(True, '§2.6 template 桶不是 1：%r' % L['template'])"""


def run_guard():
    r = subprocess.run([PY, 'tests/check_translate_ledger.py'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.69 假绿检验：翻译链路账本')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫（§1–§8）',
                          runner=run_guard, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('A 坏源码 + 把 §2.6 断言条件改成恒真', [
            ('api', A_OLD, A_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_TPL_BUCKET)],
        dict(FILES), '守卫 §2.6（反向约束）',
        runner=run_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
