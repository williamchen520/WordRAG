# -*- coding: utf-8 -*-
"""V11.33 假绿检验：把反义分类的每一处修复逐个改坏，确认断言**真的会红**。

为什么要有它
------------
V11.33 做的是一次**改写既有数据**（25,365 条分类槽）。这类改动最容易骗人：
「跑完了、没报错、界面看着也对」—— 因为它既不会崩也不会抛异常。
所以每一处判据都要证明：改坏它 -> 立刻红 -> 还原后 md5 逐字节一致。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。
runner 跑三套：分类守卫 + 小库回填验证 + 无头回归（第 21 节）。

10 项里有两项是**反向约束**（I / J）：它们改坏的不是被测代码，而是**守卫自己**
（把「重算比对 / 前端名单比对」放水成永远返回空）。这类检验的意义是：
守卫不会「空转还判绿」。只证明「该红的会红」不够，还要证明「不该绿的也没绿」。

用法：python tests/_falsify_v1133.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import FILES, NODE, ROOT, PY, run_checks  # noqa: E402

MY_FILES = dict(FILES)
MY_FILES['const'] = ROOT + '/frontend/vue_latest/js/constants.js'   # V11.32 起才用到
MY_FILES['tax'] = ROOT + '/data_processing/antonym_taxonomy.py'
MY_FILES['aguard'] = ROOT + '/tests/check_antonym_taxonomy.py'
# V11.121 后：关系面板（含 hidden 标记/过滤）从 app.js 拆到 relation-module.js，G/H 靶点跟着搬。
MY_FILES['rel'] = ROOT + '/frontend/vue_latest/js/relation-module.js'


def run_all():
    """三套验证一起跑，任何一套红就算红（拼接输出，便于按断言串定位）。"""
    code = 0
    parts = []
    for cmd in ([PY, 'tests/check_antonym_taxonomy.py'],
                [PY, 'tests/check_antonym_backfill.py'],
                [NODE, 'tests/verify_frontend_headless.js']):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8')
        parts.append(r.stdout or '')
        parts.append(r.stderr or '')
        if r.returncode != 0:
            code = r.returncode
    return code, '\n'.join(parts)


CHECKS = [
    (
        'A 生造形判据失效（一概判成 derived）—— 「不是词」的那 1,717 条又混回反义里',
        'tax',
        "        return _result('derived' if pref_ok else 'coined', ev)\n",
        "        return _result('derived', ev)   # （假绿检验：不再区分带前缀侧是不是词）\n",
        '逐行重算与库里完全一致',
    ),
    (
        'B 撤掉「多词且不是词条 → 无效」的判据 —— 义项注解（by choice）又当反义词',
        'tax',
        "    if ' ' in target and target not in multiword_headwords:\n"
        "        return True\n",
        "    # （假绿检验：撤掉多词判据）\n",
        '逐行重算与库里完全一致',
    ),
    (
        'C 前缀表改回短前缀优先 —— antagonist 会被拆成 an + tagonist',
        'tax',
        "    key=lambda p: (-len(p), p),\n",
        "    key=lambda p: (len(p), p),   # （假绿检验：短前缀优先）\n",
        '前缀表按长度降序',
    ),
    (
        'D 可分级判据放水成「任一侧可分级」—— 等级反义会把一大片吞进去',
        'tax',
        "    if word in lexicon.gradable_words and target in lexicon.gradable_words:\n",
        "    if word in lexicon.gradable_words or target in lexicon.gradable_words:\n",
        '逐行重算与库里完全一致',
    ),
    (
        'E 改掉子类常量（无效条目 → 坏条目）—— 前端名单与库里取值立刻对不上',
        'tax',
        "SUB_INVALID = '反义关系·无效条目'\n",
        "SUB_INVALID = '反义关系·坏条目'   # （假绿检验）\n",
        '隐藏名单 == 库里取值 == 权威常量',
    ),
    (
        'F 把 constants.js 的隐藏名单清空 —— 第 21 节会退化成什么都没测',
        'const',
        "var HIDDEN_RELATION_SUB_CATEGORIES = ['反义关系·无效条目'];\n",
        "var HIDDEN_RELATION_SUB_CATEGORIES = [];   // （假绿检验）\n",
        '是空名单',
    ),
    (
        'G relation-module.js 的过滤不再跳过 hidden —— 无效条目会重新出现在关系词里',
        'rel',
        "            if (it.hidden) continue;\n",
        "",
        'relationsCount 应为 2',
    ),
    (
        'H relation-module.js 不再给条目打 hidden 标记 —— 隐藏逻辑整个失效',
        'rel',
        "                                    hidden: isHiddenRelationSub(sub),\n",
        "                                    hidden: false,\n",
        'hiddenRelationCount 应为 2',
    ),
    (
        'I 【反向约束】给守卫的「重算比对」放水（永远返回空）—— §3 自测必须抓住',
        'aguard',
        "    out = []\n    for _cat_id, source, sub, det, _extra, word, target in rows:\n",
        "    return []   # （假绿检验：放水）\n"
        "    out = []\n    for _cat_id, source, sub, det, _extra, word, target in rows:\n",
        '§3 自测',
    ),
    (
        'J 【反向约束】给守卫的「前端名单比对」放水（永远返回空）—— §5 自测必须抓住',
        'aguard',
        "    out = []\n    if set(js_list) != set(db_invalid):\n",
        "    return []   # （假绿检验：放水）\n"
        "    out = []\n    if set(js_list) != set(db_invalid):\n",
        '§5 自测',
    ),
]

if __name__ == '__main__':
    sys.exit(run_checks(CHECKS, MY_FILES, 'V11.33 ', runner=run_all,
                        red_marker='失败 1 项'))
