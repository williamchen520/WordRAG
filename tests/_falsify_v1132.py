# -*- coding: utf-8 -*-
"""V11.32 假绿检验：把「wordnet 映射/前端覆盖守卫」逐个改坏，确认它**真的会红**。

为什么要有这一节 · 说明：V11.32 修的病是「同一张清单散在三个文件里，两份只有 6 项」，
源里 30 万条关系因此一条没进库，而**整个回归集合里没有任何一节在看这张表**。
新加的守卫 tests/check_wordnet_field_map.py 是唯一的机器防线 —— 那它自己必须先被证明有牙。

驱动器复用 _falsify_v1126.py 的 run_checks（同一份实现，不抄第二份）。

9 项里有两项是**反向约束**，它们改坏的不是被测代码而是**守卫自己**（把「缺失判定」
放水成永远返回空）—— 证明守卫不会「空转还判绿」。这两项对应守卫里的 §4/§5 自测。

用法：python tests/_falsify_v1132.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import FILES, run_checks  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MY_FILES = dict(FILES)
MY_FILES['wfields'] = ROOT + '/data_processing/wordnet_fields.py'
MY_FILES['conv'] = ROOT + '/data_processing/convert_wordnet_to_jsonl.py'
MY_FILES['const'] = ROOT + '/frontend/vue_latest/js/constants.js'
MY_FILES['guard'] = ROOT + '/tests/check_wordnet_field_map.py'


def run_guard_suite():
    import subprocess
    # 与 _falsify_v1126.PY 一致：venv_rag 存在则沿用，否则退回当前解释器。
    _venv_py = ROOT + '/venv_rag/Scripts/python.exe'
    py = _venv_py if os.path.isfile(_venv_py) else sys.executable
    r = subprocess.run([py, 'tests/check_wordnet_field_map.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


CHECKS = [
    (
        'A 删掉一个映射（holonyms → holonym）—— 就是当年丢数据的那个形状',
        'wfields',
        "    'holonyms': 'holonym',\n",
        "",
        'RELATION_FIELDS 里有字段没有映射',
    ),
    (
        'B 改掉一项老映射（related_words 不再映射到 related）',
        'wfields',
        "    'related_words': 'related',\n",
        "    'related_words': 'related_v2',\n",
        '老映射被改了',
    ),
    (
        'C 删掉一个新类型的分类槽（attribute）—— 分类会落到「其他」',
        'wfields',
        "    'attribute': {'category': '语义关系', 'sub_category': '属性关系',"
        " 'detail_category': '属性值'},\n",
        "",
        '映射出的 relation_type 没有分类槽',
    ),
    (
        'D 删掉一个字段映射（verb_groups）—— 源里还有这个字段，属「上游有、下游没接」',
        'wfields',
        "    'verb_groups': 'verb_group',\n",
        "",
        '这些字段不在映射表里',
    ),
    (
        'E 让 convert 脚本又自带一份 RELATION_FIELDS 字面量（回到三份清单的年代）',
        'conv',
        "# 需要单独存列表的关系字段：RELATION_FIELDS 从 wordnet_fields 导入（唯一权威）\n",
        "RELATION_FIELDS = ['holonyms', 'meronyms']   # （假绿检验）\n",
        '又自带了一份映射',
    ),
    (
        'F 从 constants.js 的中文名表里删掉一个库内类型（meronym）',
        'const',
        "    meronym: '组成部分',\n",
        "",
        'RELATION_TYPE_NAMES(constants.js) 缺这些类型（界面会显示英文原名或默认紫色）',
    ),
    (
        'G 从 constants.js 的 NODE_COLORS 里删掉一个库内类型（meronym）',
        'const',
        "    meronym:    '#00cec9',  // 组成部分（青绿，与短语拆分的 part 区分）\n",
        "",
        'NODE_COLORS(constants.js) 缺这些类型',
    ),
    (
        'H 【反向约束】给 §4 的「缺失判定」放水（永远返回空）—— 自测必须抓住',
        'guard',
        "    return sorted(t for t in want if rows.get(t, 0) == 0)\n",
        "    return []   # （假绿检验：放水）\n",
        '§4 自测：缺失判定被改坏了',
    ),
    (
        'I 【反向约束】给 §5 的「覆盖判定」放水（永远返回空）—— 自测必须抓住',
        'guard',
        "    return sorted(set(types) - set(keys))\n",
        "    return []   # （假绿检验：放水）\n",
        '§5 自测：覆盖判定被改坏了',
    ),
]

if __name__ == '__main__':
    sys.exit(run_checks(CHECKS, MY_FILES, 'V11.32 ', runner=run_guard_suite,
                       red_marker='检查未通过'))
