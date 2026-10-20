# -*- coding: utf-8 -*-
"""V11.72 假绿检验：小库开关「最后一个没跟上」—— 每处逐个改坏，守卫必须针对性红。

要证明的事（每条改坏都必须命中**对应**的断言）：

  A  `DbPath.path()` 关闭时不再返回 None       —— §1 必须红（关闭又退回默认路径）
  B  `is_closed()` 只认 False                  —— §1 必须红（OFF/None 不再算关闭）
  C  词频开关又「OFF 翻 None」给词族            —— §9 必须红（半关的老写法）
  D  AI 侧表格改回存 `_raw`                     —— §9 必须红（AI 侧与主接口各算一遍）
  E  「没传 --family-db」不再补默认库            —— §9 必须红（词族默认被关掉）
  F  词族 `/status` 改回 `_ZIPF_DB or 默认`      —— §9 必须红（半关 + 谎报）
  G  `_FAMILY_DB` 退回裸 `None`                 —— §9 必须红（回到二态）
  H  `_zipf_map` 去掉「关闭就返回空表」          —— §9 必须红（排序还在用词频）
  I  `api_register` 摘掉 `_require_db()`        —— §9 / §11 必须红（关掉会 500）
  J  `_require_db()` 恒放行                     —— §11 必须红（4 条路由 500）
  K  `ai_helper` 改回 `v == 'off'`              —— §9 必须红（第四处自己比较 off）

外加一条**反向约束**：G 坏源码 + 把「必须是 DbPath」那条断言改成恒真 →
那条消息必须消失（铁律 34：按「那条消息消失」判，不按整体变绿）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1172.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'sw': os.path.join(ROOT, 'web_service', 'db_switch.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'wf': os.path.join(ROOT, 'web_service', 'word_family.py'),
    'vs': os.path.join(ROOT, 'web_service', 'vocab_sync.py'),
    'ai': os.path.join(ROOT, 'web_service', 'ai_helper.py'),
    'guard': os.path.join(ROOT, 'tests', 'check_db_switch.py'),
}

# marker：必须是那条断言**特有**的串（铁律 39）
MSG_PATH = '关闭时 path() 必须是'
MSG_CLOSED = 'is_closed(OFF) 必须是 True'
MSG_HALF = '词族那路又把 OFF 翻成了 None'
MSG_AI_TBL = 'EXTRA_DB_FOR_AI 没存归一后的值'
MSG_DEFAULT = '「没传 --family-db」必须回到默认库'
MSG_OR = '词族里又出现'
MSG_SHAPE = '_FAMILY_DB 还不是'
MSG_ZIPFMAP = '`_zipf_map` 仍返回数据'
MSG_GATE = '`_require_db()` 只挂在'
MSG_500 = '关掉之后仍 500 的路由'
MSG_LEAK = '唯一实现之外还有 1 处自己比较'

# ---- A：关闭时 path() 不再返回 None（V11.60 那个 bug 的形状）
A_OLD = """        if self._value == OFF:
            return None
"""
A_BAD = """        if False:
            return None
"""

# ---- B：is_closed 只认 False
B_OLD = """    return raw is None or raw is False or raw == OFF"""
B_BAD = """    return raw is False"""

# ---- C：词频开关又翻成 None
C_OLD = """        wf_set_zipf_db(_wordfreq_db)"""
C_BAD = """        wf_set_zipf_db(None if _wordfreq_db == db_switch.OFF else _wordfreq_db)"""

# ---- D：AI 侧表格改回存原始值
D_OLD = """            EXTRA_DB_FOR_AI[_key] = _val"""
D_BAD = """            EXTRA_DB_FOR_AI[_key] = _raw"""

# ---- E：「没传 --family-db」不再补默认库
E_OLD = """        wf_set_family_db(_family_db if _family_db is not None else wf_default_family_db())"""
E_BAD = """        wf_set_family_db(_family_db)"""

# ---- F：词族 /status 改回「关闭 → 默认路径」
F_OLD = """    zpath = _ZIPF_DB.path()"""
F_BAD = """    zpath = _ZIPF_DB or _default_zipf_db()"""

# ---- G：_FAMILY_DB 退回裸 None（二态）
G_OLD = """_FAMILY_DB = DbPath(None)    # 派生反查库（小，可重建）—— 默认 None：不猜路径"""
G_BAD = """_FAMILY_DB = None            # （假绿检验：退回「None = 关」的二态）"""

# ---- H：_zipf_map 去掉「关闭就返回空表」
H_OLD = """    p = _ZIPF_DB.path()
    if not p:
        # 关闭 = **没有**词频信号，排序退回「语料词频 → 义项数」。
        # 不能只传 path=None 就走人：`zipf_query` 那边会回落到它自己的默认库，
        # 于是「关掉」被下游悄悄接回去（V11.72 量到的半关就是这里）。
        return {}
    return zipf_query.get_words(words, path=p)"""
H_BAD = """    p = _ZIPF_DB.path()
    return zipf_query.get_words(words, path=p)"""

# ---- I：注册路由摘掉闸门
I_OLD = """def api_register():
    _gone = _require_db()
    if _gone:
        return _gone
"""
I_BAD = """def api_register():
"""

# ---- J：闸门恒放行
J_OLD = """    if db_path():
        return None
    return jsonify({'ok': False, 'reason': 'db-off',"""
J_BAD = """    if True:
        return None
    return jsonify({'ok': False, 'reason': 'db-off',"""

# ---- K：ai_helper 改回自己比较 'off'
K_OLD = """        return None if db_switch.is_closed(v) else v"""
K_BAD = """        return None if v == 'off' else v"""

# ---- 反向约束用：把「必须是 DbPath」那条断言改成恒真
GUARD_RELAX_OLD = """        check(re.search(r'^%s = DbPath\\(' % name, wf, re.M) is not None,
              '`word_family.py` 的 %s 还不是 `DbPath`（仍是「None = 关」的二态）' % name)"""
GUARD_RELAX_NEW = """        check(True,
              '`word_family.py` 的 %s 还不是 `DbPath`（仍是「None = 关」的二态）' % name)"""

FORWARD = [
    ('A DbPath 关闭时不再返回 None', 'sw', A_OLD, A_BAD, MSG_PATH),
    ('B is_closed 只认 False', 'sw', B_OLD, B_BAD, MSG_CLOSED),
    ('C 词频开关又翻成 None', 'api', C_OLD, C_BAD, MSG_HALF),
    ('D AI 侧表格改回存 _raw', 'api', D_OLD, D_BAD, MSG_AI_TBL),
    ('E 没传 family-db 不再补默认库', 'api', E_OLD, E_BAD, MSG_DEFAULT),
    ('F 词族 /status 改回「关闭→默认」', 'wf', F_OLD, F_BAD, MSG_OR),
    ('G _FAMILY_DB 退回裸 None', 'wf', G_OLD, G_BAD, MSG_SHAPE),
    ('H _zipf_map 去掉关闭短路', 'wf', H_OLD, H_BAD, MSG_ZIPFMAP),
    ('I 注册路由摘掉闸门', 'vs', I_OLD, I_BAD, MSG_GATE),
    ('J 闸门恒放行', 'vs', J_OLD, J_BAD, MSG_500),
    ('K ai_helper 改回自己比较 off', 'ai', K_OLD, K_BAD, MSG_LEAK),
]


def run_guard():
    r = subprocess.run([PY, 'tests/check_db_switch.py'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.72 假绿检验：小库开关的最后一个（词族 / 单词本 / off 判据）')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫（§1 / §9 / §11）',
                          runner=run_guard, red_marker='守卫未通过')

    print()
    problems += reverse_checks(
        [('G 坏源码 + 把 §9 的「必须是 DbPath」断言改成恒真', [
            ('wf', G_OLD, G_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_SHAPE)],
        dict(FILES), '守卫 §9（反向约束）',
        runner=run_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass
    sys.exit(main())
