# -*- coding: utf-8 -*-
"""V11.68 假绿检验：翻译记忆（TM 表 + 写回）必须真的存、真的命中、真的不越权。

要证明的事（每条改坏都必须让**对应**的守卫变红）：

  A 缓存抢到受控层前面（lookup 挪到模板层之前）   —— §5.1 / §5.4 必须红（模板/词条被错译文盖掉）
  B 已有行被后写的覆盖（DO NOTHING → DO UPDATE）  —— §3.5 / §3.6 必须红（模型能刷掉人工改过的译文）
  C 降级也写回（迷你词典兜底调到 remember）      —— §6.5 必须红（降级固化成永久）
  D 键归一化顺手小写（`Polish`/`polish` 撞一行）  —— §1.4 / §4.12 必须红（静默错译）
  E 命中分支被删（缓存等于没生效）                —— §4.7 / §4.8 必须红（第二遍还在调 MT）
  F 写回存裸 MT 输出（丢掉术语表拼装）            —— §8.9 必须红（「（法律）」这种固定译法丢失）
  G 写路径顺手建库（create=True）                 —— §2c.3 必须红（测试的桩译文会落进生产库）

外加一条**反向约束**：
  G 坏源码（A）+ 把 §5.1 断言条件改成恒真，
    '模板句被 TM 抢了' 这条消息必须消失 —— 消息还在 = 红的是别处
    （铁律 34：按「那条消息消失」判，不按整体变绿）。

全部用 `--skip-db` 跑（这六处都不依赖全库扫描，单跑约 3 秒）；
§2.9/§2.10 的全库对账在正向回归里跑，不在这里重复（假绿检验只证明「能红」）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1168.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'store': os.path.join(ROOT, 'web_service', 'tm_store.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'guard': os.path.join(ROOT, 'tests', 'check_translation_memory.py'),
}

# ⚠️ marker 必须是那条断言特有的串（铁律 39）
MSG_TPL = '§5.1 模板句被 TM 抢了'
MSG_ECDICT = '§5.4 词条被 TM 抢了'
MSG_OVERWRITE = '§3.5 第二次写入没被拦'
MSG_AUTHORITY = '§3.6 第一条不是权威了'
MSG_DEGRADE = '§6.5 兜底译文被写进库了'
MSG_CASE = '§1.4 大小写被折了'
MSG_CASE_API = '§4.12 首字母大写后仍命中了同一行'
MSG_NOHIT = '§4.7 第二遍的 source 不全是 tm'
MSG_NOMT = '§4.8 命中之后还调了'
MSG_FINAL = '§8.9 写回的不是 final'
MSG_CREATE = '§2c.3 写一次就把库建出来了'

# ---- A：缓存挪到受控层前面 ----
A_OLD = """    gplan = None
    if str(source_lang).lower().startswith('en')"""
A_BAD = """    _tm_early, _tm_why_early = tm_store.lookup(text)
    if _tm_early:
        return jsonify({'original': text, 'translation': _tm_early,
                        'source': 'tm', 'success': True})
    gplan = None
    if str(source_lang).lower().startswith('en')"""

# ---- B：已有行被覆盖 ----
B_OLD = "'VALUES (?, ?, ?, ?, ?, ?, 0) ON CONFLICT(key) DO NOTHING' % TABLE,"
B_BAD = ("'VALUES (?, ?, ?, ?, ?, ?, 0) ON CONFLICT(key) "
         "DO UPDATE SET translation = excluded.translation' % TABLE,")

# ---- C：降级也写回 ----
C_OLD = """    hit = _MINI_TRANSLATIONS.get(text.strip().lower())
    if hit:
        return jsonify({"""
C_BAD = """    hit = _MINI_TRANSLATIONS.get(text.strip().lower())
    if hit:
        tm_store.remember(text, hit, 'local_dictionary')
        return jsonify({"""

# ---- D：归一化顺手小写 ----
D_OLD = "    return ' '.join(text.split())\n"
D_BAD = "    return ' '.join(text.split()).lower()\n"

# ---- E：命中分支被删 ----
E_OLD = """        if tm_zh:
            return jsonify({
                'original': text,
                'translation': tm_zh,
                'source': 'tm',
                'success': True
            })
"""
E_BAD = """        pass  # 假绿检验：故意让命中不生效
"""

# ---- F：写回裸 MT 输出 ----
F_OLD = "                    text, final, 'ai_qwen', model=AI_HELPER.model,"
F_BAD = "                    text, translation, 'ai_qwen', model=AI_HELPER.model,"

# ---- G：写路径顺手建库 ----
G_OLD = """    conn, why = _connect(path, create=False)
    if conn is None:
        _STATS['write_failed'] += 1"""
G_BAD = """    conn, why = _connect(path, create=True)
    if conn is None:
        _STATS['write_failed'] += 1"""

FORWARD = [
    ('A 缓存抢到受控层前面（模板被错译文盖掉）', 'api', A_OLD, A_BAD, MSG_TPL),
    ('A2 同一个坏法也让词条层被盖', 'api', A_OLD, A_BAD, MSG_ECDICT),
    ('B 已有行被后写的覆盖', 'store', B_OLD, B_BAD, MSG_OVERWRITE),
    ('B2 第一行不再是权威', 'store', B_OLD, B_BAD, MSG_AUTHORITY),
    ('C 降级也写回（迷你词典兜底入库）', 'api', C_OLD, C_BAD, MSG_DEGRADE),
    ('D 归一化顺手小写（Polish/polish 撞行）', 'store', D_OLD, D_BAD, MSG_CASE),
    ('D2 小写之后行为面也错（首字母大写命中同一行）', 'store', D_OLD, D_BAD, MSG_CASE_API),
    ('E 命中分支被删（缓存等于没生效）', 'api', E_OLD, E_BAD, MSG_NOHIT),
    ('E2 删了命中之后第二遍仍在调 MT', 'api', E_OLD, E_BAD, MSG_NOMT),
    ('F 写回裸 MT 输出（丢掉术语表拼装）', 'api', F_OLD, F_BAD, MSG_FINAL),
    ('G 写路径顺手建库（桩译文落进生产库）', 'store', G_OLD, G_BAD, MSG_CREATE),
]

# 反向约束：把 §5.1 那条断言的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = """        ok(j1.get('source') == 'template',
           '§5.1 模板句被 TM 抢了：source=%r' % j1.get('source'))"""
GUARD_RELAX_NEW = """        ok(True,
           '§5.1 模板句被 TM 抢了：source=%r' % j1.get('source'))"""


def run_guard_fast():
    r = subprocess.run([PY, 'tests/check_translation_memory.py', '--skip-db'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.68 假绿检验：翻译记忆（TM 表 + 写回）')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫 --skip-db（§1–§11）',
                          runner=run_guard_fast, red_marker='FAIL ')

    print()
    problems += reverse_checks(
        [('G 坏源码（A）+ 把 §5.1 断言条件改成恒真', [
            ('api', A_OLD, A_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_TPL)],
        dict(FILES), '守卫 §5.1（反向约束）',
        runner=run_guard_fast)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
