# -*- coding: utf-8 -*-
"""V11.73 假绿检验：程度级阶 —— 每处逐个改坏，`check_degree_scale.py` 必须针对性红。

要证明的事（每条改坏都必须命中**对应**的断言）：

  A  上限 3 → 5                        —— §5 必须红（截断不再生效）
  B  ORDER BY 降序 → 升序               —— §5 必须红（排序方向反了）
  C  档位文案改写成「档 2/4」            —— §3 必须红（中文句子是后端契约）
  D  `is_self` 恒 False                 —— §3 必须红（命中那一档不再标出来）
  E  链里多塞一个 `pole` 字段            —— §2 必须红（内部记号下发到接口）
  F  `db_path()` 关闭时退回默认路径      —— §4 必须红（V11.60 那个 bug 的形状）
  G  status 的 reason 写死 db-missing    —— §4 必须红（关掉被报成「没建」= 撒谎）
  H  顶层也注入一份 degree_scale         —— §6 必须红（两个位置，前端迟早读错）
  I  注入时传 limit=5                   —— §6 必须红（接口的 3 条契约被绕过）
  J  「另有 N 条」改成 `total`           —— §5 必须红（前端会说「另有 9 条」）
  K  前端出现源名映射表                  —— §7 必须红（铁律 12）
  L  后端 SOURCE_LABELS 少了 crowd       —— §7 必须红（前端拿不到源名）
  M  档位按 rank DESC 取                 —— §3 必须红（链的形状整个反过来）
  N  关掉时 build_block 返回空壳         —— §4 必须红（字段该消失，不该变空对象）

外加一条**反向约束**：F 坏源码 + 把「关掉后 db_path() 必须是 None」那条断言改成恒真
→ 那条消息必须消失（铁律 34：按「那条消息消失」判，不按整体变绿）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1173.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ds': os.path.join(ROOT, 'web_service', 'degree_scale.py'),
    # H 打在 handler 的顶层响应组装上（仍在 entry 层）；
    # I 打在 `query_word_metadata` 的注入点（P2 起在 query_layer 的 query_graph.py）。
    # 两个变异的靶子从此不是同一个文件 —— 混成一个 key 就会有一半改在空处。
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'graph': os.path.join(ROOT, 'web_service', 'query_graph.py'),
    'js': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'degree-scale-module.js'),
    'guard': os.path.join(ROOT, 'tests', 'check_degree_scale.py'),
}

# marker：必须是那条断言**特有**的串（铁律 39）
MSG_LIMIT = '默认应只回'
MSG_ORDER = '排序应按档位数降序'
MSG_POS = '档位文案变了'
MSG_SELF = 'is_self 只该落在'
MSG_POLE = '接口下发了内部字段'
MSG_PATH = '关掉后 db_path() 必须是 None'
MSG_OFF = '关掉后 reason 应是 db-off'
MSG_TOP = '顶层也出现了一份 degree_scale'
MSG_COUNT = 'big 的 count/total 应是 3/6'
MSG_MORE = '「另有 N 条」应由后端算好'
MSG_LEAK = '前端代码里出现源名'
MSG_LABEL = '后端 SOURCE_LABELS 缺'
MSG_SHAPE = 'big 那条链的形状变了'
MSG_BLOCK = '关掉后 build_block 必须是 None'

# ---- A：LIMIT 子句被摘掉（上限写了但不生效）
#    ⚠️ 一开始这条写的是「CHAIN_LIMIT 3 → 5」，结果 MISS —— 因为守卫**故意**不硬编码
#    那个数（它读模块的 CHAIN_LIMIT）。改常数不是缺陷，是调参；真正的缺陷是
#    「写了上限但不执行」，所以改成摘掉 LIMIT 子句。
A_OLD = """            'LIMIT ?', (key, limit)).fetchall()"""
A_BAD = """            '', (key,)).fetchall()"""

# ---- B：排序方向反过来
B_OLD = "'ORDER BY s.n_levels DESC, s.source, s.name '"
B_BAD = "'ORDER BY s.n_levels ASC, s.source, s.name '"

# ---- C：档位文案改写
C_OLD = """            'position_text': '第 %d 档 / 共 %d 档' % (hit_index + 1, r['n_levels']),"""
C_BAD = """            'position_text': '档 %d/%d' % (hit_index + 1, r['n_levels']),"""

# ---- D：命中那一档不再标出来
D_OLD = """                levels[-1]['is_self'] = True"""
D_BAD = """                levels[-1]['is_self'] = False"""

# ---- E：链里多塞内部字段 pole
E_OLD = """            'source': r['source'],"""
E_BAD = """            'source': r['source'],
            'pole': None,"""

# ---- F：关闭时退回默认路径（V11.60 那个 `or` 的形状）
F_OLD = """    return _DB.path()"""
F_BAD = """    return _DB.path() or _default_db()"""

# ---- G：关掉被报成「没建」
G_OLD = """        'reason': _db_reason(p) if not is_ready() else 'ok',"""
G_BAD = """        'reason': 'db-missing' if not is_ready() else 'ok',"""

# ---- H：顶层也注入一份
H_OLD = """        'metadata': metadata,"""
H_BAD = """        'metadata': metadata,
        'degree_scale': metadata.get('degree_scale'),"""

# ---- I：注入时绕过 3 条上限
I_OLD = """    _degree = degree_query.build_block(word)"""
I_BAD = """    _degree = degree_query.build_block(word, limit=5)"""

# ---- J：「另有 N 条」算错
J_OLD = """        'more_text': ('另有 %d 条' % (total - len(chains))) if total > len(chains) else '',"""
J_BAD = """        'more_text': '另有 %d 条' % total,"""

# ---- K：前端加一张源名映射表
K_OLD = """    var _ds = function() {"""
K_BAD = """    var _SRC_LABEL = { demelo: 'deMelo 2013', crowd: 'Cocos 2018' };

    var _ds = function() {"""

# ---- L：后端少一个源名
L_OLD = """    'crowd': 'Cocos 2018（众包）',
"""
L_BAD = ""

# ---- M：档位倒序取
M_OLD = "'WHERE scale_id IN (%s) ORDER BY scale_id, rank, variant_pos' % ph, ids)"
M_BAD = "'WHERE scale_id IN (%s) ORDER BY scale_id, rank DESC, variant_pos' % ph, ids)"

# ---- N：关掉时返回空壳而不是 None
N_OLD = """    if not is_ready():
        return None
    chains, total = get_chains(word, limit=limit)"""
N_BAD = """    if not is_ready():
        return {'available': False, 'chains': []}
    chains, total = get_chains(word, limit=limit)"""

# ---- 反向约束用：把「关闭时 db_path 必须是 None」那条断言改成恒真
GUARD_RELAX_OLD = """    check(degree_scale.db_path() is None, '关掉后 db_path() 必须是 None（不是默认路径）')"""
GUARD_RELAX_NEW = """    check(True, '关掉后 db_path() 必须是 None（不是默认路径）')"""

FORWARD = [
    ('A LIMIT 子句被摘掉', 'ds', A_OLD, A_BAD, MSG_LIMIT),
    ('B 排序降序 → 升序', 'ds', B_OLD, B_BAD, MSG_ORDER),
    ('C 档位文案改写', 'ds', C_OLD, C_BAD, MSG_POS),
    ('D is_self 恒 False', 'ds', D_OLD, D_BAD, MSG_SELF),
    ('E 链里多塞 pole', 'ds', E_OLD, E_BAD, MSG_POLE),
    ('F 关闭时退回默认路径', 'ds', F_OLD, F_BAD, MSG_PATH),
    ('G reason 写死 db-missing', 'ds', G_OLD, G_BAD, MSG_OFF),
    ('H 顶层也注入一份', 'api', H_OLD, H_BAD, MSG_TOP),
    ('I 注入时传 limit=5', 'graph', I_OLD, I_BAD, MSG_COUNT),
    ('J 「另有 N 条」算错', 'ds', J_OLD, J_BAD, MSG_MORE),
    ('K 前端加源名映射表', 'js', K_OLD, K_BAD, MSG_LEAK),
    ('L 后端少一个源名', 'ds', L_OLD, L_BAD, MSG_LABEL),
    ('M 档位倒序取', 'ds', M_OLD, M_BAD, MSG_SHAPE),
    ('N 关掉时返回空壳', 'ds', N_OLD, N_BAD, MSG_BLOCK),
]


def run_guard():
    r = subprocess.run([PY, 'tests/check_degree_scale.py'],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.73 假绿检验：程度级阶（档位顺序 / 极名边界 / 三态 / 载荷层级）')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '程度级阶守卫（§2 / §3 / §4 / §5 / §6 / §7）',
                          runner=run_guard, red_marker='FAIL  ')

    print()
    problems += reverse_checks(
        [('F 坏源码 + 把 §4 的「db_path 必须是 None」断言改成恒真', [
            ('ds', F_OLD, F_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_PATH)],
        dict(FILES), '守卫 §4（反向约束）',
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
