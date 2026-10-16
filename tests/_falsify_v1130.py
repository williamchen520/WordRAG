# -*- coding: utf-8 -*-
"""V11.30 假绿检验：把「拉丁前缀归一」的每一处判据逐个改坏，确认断言**真的会红**。

被检验的代码全在后端（Python），所以 runner 传 run_py_family_suite
（跑 tests/test_word_family.py）；驱动器复用 _falsify_v1126.py 的 run_checks，不抄第二份。

⚠️ 日志里那行「整体报红=」来自 run_checks 的 red_marker 观测串，默认值是无头 JS 套件的失败标志；
   本脚本跑的是 Python 套件，所以它恒为 False —— **这只是打印观测，不参与判定**
   （判定 = 退出码非 0 且命中预期断言；这两项 7/7 都成立）。

七项里有两项是**反向约束**（C / E）：它们钉的不是「该接的接不上」，
而是「**不该接的别接上**」—— 这一层最容易翻车的地方恰好在后者。
V11.30 的开发过程本身就是这条教训的现场：宽口径前缀剥离一开始接出了
`jan`(+2677) / `adespota→spot` / `expert→per` 三类垃圾，全靠反向守卫压下去。

用法：python tests/_falsify_v1130.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import FILES, run_checks, run_py_family_suite  # noqa: E402

CHECKS = [
    (
        'A 撤掉「剥出的形态必须被语料承认」判据（退回纯字符串剥离）',
        'family',
        '        if len(r) < _MIN_STEM or r not in forms:',
        '        if len(r) < _MIN_STEM:   # （假绿检验：撤掉「语料承认这个形态」判据）',
        '剥出的形态不在 forms 里 -> 不接',
    ),
    (
        'B 撤掉正字法对齐（词根可以在词里任意位置）',
        'family',
        """    if not (word.startswith(prefix) and word[len(prefix):].startswith(stem)):
        return False""",
        """    if False:      # （假绿检验：撤掉正字法对齐）
        return False""",
        '词根在词里但要错位（antiexport 不以 ex 开头）-> 不许接',
    ),
    (
        'C 【反向约束】撤掉「词根不许本身是前缀形体」守卫（证明这条断言会红）',
        'family',
        """    if stem in PREFIX_LIKE:
        return False""",
        """    if False:      # （假绿检验：撤掉「词根不许是前缀形体」守卫）
        return False""",
        'per 是前缀形体 -> expert 不许接上 per',
    ),
    (
        'D 把「被接上的词根最小规模」放到 0（小节律词根也接）',
        'family',
        "PREFIX_ROOT_MIN = 20   # 被接上的词根最小规模（`pect`(13) 太小、`port`(191) 够格）",
        "PREFIX_ROOT_MIN = 0    # （假绿检验：下限失效）",
        'pect(13) 太小 -> expect 不许接上 pect',
    ),
    (
        'E 【反向约束】撤掉规模上限 / 词缀表判据（词缀又能冒充词根）',
        'family',
        """    if not (0 < n <= MAX_ROOT_FAMILY) or stem in AFFIX_STEMS:
        return False""",
        """    if False:      # （假绿检验：撤掉规模/词缀表判据）
        return False""",
        'ness(10848) 超规模上限 -> 不许当词根',
    ),
    (
        'F get_roots 不再并入索引里派生出的词根（前端就看不到那条边）',
        'family',
        """    # 【拉丁前缀归一（V11.30）】把索引里属于这个词的额外词根并进来。
    # 例如 export -> {export, port}：`port` 这条边是 build_index 第二遍算出来的。
    # 这里**不重算前缀逻辑**，只读索引 —— 单一实现，避免两处判据漂移。
    if is_ready():
        fconn = _family_conn()
        try:
            for r in fconn.execute('SELECT stem FROM family_stems WHERE word = ?', (w,)):
                s = r['stem']
                if s and s not in seen:
                    seen.add(s)
                    out.append(s)
        finally:
            fconn.close()
    return out""",
        """    return out   # （假绿检验：不并入索引派生词根）""",
        'export 的词根含 port（修复前只有 export）',
    ),
    (
        'G 把噪音前缀 ad 加回前缀表（证明「前缀表只留复核过的」那条断言会红）',
        'family',
        """PREFIX_STEMS = ('trans', 'inter', 'dis', 'pre', 'per', 'pro', 'sub', 'sup',
                'ex', 'de', 'in', 're', 'co', 'ec', 'ob', 'ab', 'ac')""",
        """PREFIX_STEMS = ('trans', 'inter', 'dis', 'pre', 'per', 'pro', 'sub', 'sup', 'ad',
                'ex', 'de', 'in', 're', 'co', 'ec', 'ob', 'ab', 'ac')   # （假绿检验：加回 ad）""",
        '前缀表只留复核过的那批（无 ad / com / im 这类噪音源）',
    ),
]


if __name__ == '__main__':
    sys.exit(run_checks(CHECKS, FILES, 'V11.30', runner=run_py_family_suite))
