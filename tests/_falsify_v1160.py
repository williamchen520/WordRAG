# -*- coding: utf-8 -*-
"""V11.60 假绿检验：`--xxx-db off` 必须真的关得掉。

要证明的事（每条改坏都必须让 `check_db_switch.py` 变红）：

  A `DbPath.path()` 关闭时**退回默认路径**    —— V11.60 的原始 bug（`_DB or _default_db()`）；
  B `resolve()` 把 `off` 当成 None            —— off 传不进 DbPath，等于没传；
  C `reason()` 一律报 `db-missing`            —— 「被关掉」说成「没建」；
  D `is_down()` 不认 `db-off`                 —— 关掉之后 `available` 反而变 True；
  E `web_api` 一个开关改回**跳过式** `!= 'off'` —— 只有五分之五，漏一个就漏一个源；
  F 某个查询入口去掉 `not p or`               —— 关掉后 `os.path.exists(None)` → 500；
  G 前端把 `db-off` 判据去掉                  —— 关掉时界面显示「尚未构建」的假话；
  H `OFF` 改回 `None`                         —— 「关闭」与「未设置」又不可区分。

外加一条**反向约束**：
  I 坏源码（A）+ 删掉守卫 §5 那条「传 off 之后仍然开着」的断言，
    那条消息必须消失 —— 消息还在 = 红的是别处（铁律 34），这条判据本来就在空转。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1160.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'sw': os.path.join(ROOT, 'web_service', 'db_switch.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'coll': os.path.join(ROOT, 'web_service', 'collocation.py'),
    'fe': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'ecdict-module.js'),
}
GUARD = os.path.join(ROOT, 'tests', 'check_db_switch.py')

# ⚠️ 每条 marker 都用**唯一串**（铁律 39）；末尾留了 `grep -c -F` 的核对记录。
MSG_STILL_ON = '传 off 之后**仍然开着**的源'
MSG_NOT_DEFAULT = '没回到默认**的源'
MSG_REASON = '关掉之后查询入口没走降级'
MSG_MISSING = '指向不存在的库时 reason 必须是 db-missing'
MSG_API = '跳过 setter」式写法'
MSG_FE = '不认得 `db-off`'
MSG_OFF_NONE = 'OFF 不许是 None'

# ---- A：`path()` 关闭时退回默认（V11.60 的原始 bug）----
# ⚠️ 只改 `OFF` 那一支，留住 `is_off()`；改 `if` 条件会连 `raw()` 一起影响（铁律 52）。
PATH_OLD = ("        if self._value == OFF:\n"
            "            return None\n")
PATH_BAD = ("        if self._value == OFF:\n"
            "            return (self._default() if callable(self._default) "
            "else self._default)   # （假绿检验：关闭时退回默认）\n")

# ---- B：`resolve()` 把 off 当 None ----
RES_OLD = "    return OFF if raw == CLI_OFF else raw\n"
RES_BAD = ("    return None if raw == CLI_OFF else raw   "
           "# （假绿检验：off 当没传）\n")

# ---- C：`reason()` 一律报 db-missing ----
RSN_OLD = "    return 'db-off' if path is None else 'db-missing'\n"
RSN_BAD = ("    return 'db-missing'   "
           "# （假绿检验：关掉也说成没建）\n")

# ---- D：`is_down()` 不认 db-off ----
DOWN_OLD = "DOWN_REASONS = ('db-missing', 'db-off')\n"
DOWN_BAD = ("DOWN_REASONS = ('db-missing',)   "
            "# （假绿检验：db-off 不算「库不在」）\n")

# ---- E：web_api 一个开关改回跳过式 ----
# ⚠️ 必须带 `polarity_query.` 前缀：裸的 `set_polarity_db(db_switch.resolve(` 只有 1 处，
#    但带上前缀更不容易打偏；同时保留 `_db` 参数名一致。
API_OLD = ("    polarity_query.set_polarity_db("
           "db_switch.resolve(getattr(args, 'polarity_db', None)))\n")
API_BAD = ("    if getattr(args, 'polarity_db', None) != 'off':   "
           "# （假绿检验：改回跳过 setter）\n"
           "        polarity_query.set_polarity_db("
           "getattr(args, 'polarity_db', None))\n")

# ---- F：查询入口去掉 `not p or`（关掉后 os.path.exists(None) → 500）----
COLL_OLD = ("    if not p or not os.path.exists(p):\n"
            "        return _empty(w, _db_reason(p))\n")
COLL_BAD = ("    if not os.path.exists(p):   "
            "# （假绿检验：None 会喂给 os.path.exists）\n"
            "        return _empty(w, 'db-missing')\n")

# ---- G：前端去掉 db-off 判据 ----
FE_OLD = ("        if (d.available === false) return d.reason === 'db-off' "
          "? 'db-off' : 'db-missing';\n")
FE_BAD = ("        if (d.available === false) return 'db-missing';   "
          "// （假绿检验：关掉也说没建）\n")

# ---- H：`OFF` 改回 None ----
# ⚠️ 必须带前导换行：裸 `OFF = 'off'` 也是 `CLI_OFF = 'off'` 的**子串**（铁律 39 的变体），
#    不带锚点会命中 2 处、`replace(..., 1)` 打偏。
OFF_OLD = "\nOFF = 'off'\n"
OFF_BAD = ("\nOFF = None   "
           "# （假绿检验：哨兵改回 None，关闭与未设置又不可区分）\n")

FORWARD = [
    ('A `DbPath.path()` 关闭时退回默认路径（V11.60 的原始 bug）',
     'sw', PATH_OLD, PATH_BAD, MSG_STILL_ON),
    ('B `resolve()` 把 `off` 当成 None（off 传不进 DbPath）',
     'sw', RES_OLD, RES_BAD, MSG_STILL_ON),
    ('C `reason()` 一律报 db-missing（「被关掉」说成「没建」）',
     'sw', RSN_OLD, RSN_BAD, MSG_REASON),
    ('D `is_down()` 不认 db-off（关掉之后 available 反而变 True）',
     'sw', DOWN_OLD, DOWN_BAD, MSG_REASON),
    ('E `web_api` 一个开关改回跳过式 `!= \'off\'`',
     'api', API_OLD, API_BAD, MSG_API),
    ('F 查询入口去掉 `not p or`（关掉后 os.path.exists(None) → 500）',
     'coll', COLL_OLD, COLL_BAD, MSG_REASON),
    ('G 前端去掉 `db-off` 判据（界面显示「尚未构建」的假话）',
     'fe', FE_OLD, FE_BAD, MSG_FE),
    ('H `OFF` 改回 None（关闭与未设置又不可区分）',
     'sw', OFF_OLD, OFF_BAD, MSG_OFF_NONE),
]

# 反向约束：坏源码（A）+ 删掉守卫 §5 那条「传 off 之后仍然开着」的断言。
# ⚠️ 被删的片段必须与守卫**现在**的形状**逐字节**一致（缩进写错一个档就是假的反向约束）。
GUARD_RELAX = (
    "    check(not still_on, '传 off 之后**仍然开着**的源：%s' % '、'.join(still_on))\n")
GUARD_RELAX_NEW = "    pass  # （假绿检验：故意放宽这条判据）\n"


def run_guard():
    r = subprocess.run([PY, 'tests/check_db_switch.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.60 假绿检验：--xxx-db off 必须真的关得掉')
    print('=' * 74)

    # ⚠️ red_marker 要给准（铁律 48）：check_db_switch 的失败标志是 'FAIL '。
    problems = run_checks(FORWARD, FILES, 'check_db_switch',
                          runner=run_guard, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('I 坏源码（A）+ 删掉守卫 §5 那条「传 off 之后仍然开着」的断言', [
            ('sw', PATH_OLD, PATH_BAD),
            ('guard', GUARD_RELAX, GUARD_RELAX_NEW),
        ], MSG_STILL_ON)],
        dict(FILES, guard=GUARD), 'check_db_switch（反向约束）',
        runner=run_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())

# ── marker 唯一性核对（写这份文件时实跑，`grep -c -F` 对 tests/check_db_switch.py）──
#   '传 off 之后**仍然开着**的源'      → 2   ← §5 与反向约束各一处，见下
#   'still_on'                        → 3   ← 太泛，不用
#   '没回到默认**的源'                 → 1
#   '关掉之后查询入口没走降级'          → 1
#   '指向不存在的库时 reason 必须是 db-missing' → 1
#   '跳过 setter」式写法'              → 1
#   '不认得 `db-off`'                 → 1
#   'OFF 不许是 None'                 → 1
# ⚠️ '传 off 之后**仍然开着**的源' 出现 2 次（§5 断言 + 反向约束里那条被删的片段），
#    而反向约束正是要把那一整行删掉 → marker 消失，判定成立；
#    若哪天 §5 又多出一处同文案，这个 marker 就不唯一了，必须换（铁律 39）。
