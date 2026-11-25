# -*- coding: utf-8 -*-
"""V11.34 假绿检验：把「多义拆分」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
V11.34 改的是「用户看到的那 5 条释义到底是哪 5 条」。这类改动最阴的地方是：
坏了不会崩、不会抛异常、控制台也不报错 —— 只是**少显示几组、或者把动词的
义项永远藏起来**，而界面看着完全正常。所以每一处判据都要证明：
改坏它 -> 立刻红 -> 还原后 md5 逐字节一致。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。
runner 跑两套：后端守卫（小库 + 真库实况）+ 无头回归（第 22 节）。

J 是**反向约束**：改坏的不是被测代码，而是**守卫自己**（把「分区检查」放水成
永远返回空）。它验证的是 §2 内建自测会不会抓住放水 ——
守卫不许「空转还判绿」。

用法：python tests/_falsify_v1134.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import FILES, NODE, ROOT, PY, run_checks  # noqa: E402

MY_FILES = dict(FILES)
MY_FILES['pnorm'] = ROOT + '/web_service/pos_norm.py'
# P2：`query_word_metadata` / `_definition_key` 已迁至 query_layer。
# 靶文件跟着函数走 —— 留在 web_api.py 上改坏，改的是空气（预检会报"脚本过时"，但更该一开始就对）。
MY_FILES['api'] = ROOT + '/web_service/query_graph.py'
MY_FILES['pguard'] = ROOT + '/tests/check_polysemy_split.py'


def run_all():
    """两套验证一起跑，任何一套红就算红（拼接输出，便于按断言串定位）。"""
    code = 0
    parts = []
    for cmd in ([PY, 'tests/check_polysemy_split.py'],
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
        'A 归一表丢掉 adjective 别名 —— wordnet 的形容词会和 adj 分成两组',
        'pnorm',
        "    'adjective': 'adj',\n",
        "",
        'posmix 的 pos_list 应为 adj,adv',
    ),
    (
        'B 中文标签不再查表 —— 组标题会变成赤裸的 adjective / name',
        'pnorm',
        "    return POS_LABELS.get(p, p)\n",
        "    return p   # （假绿检验：不查标签表）\n",
        'pos_labels 不对',
    ),
    (
        'C 归属不再全局认领（每条目各算各的）—— 同一句释义会被印两遍',
        'api',
        "            if idx not in claimed:\n"
        "                claimed.add(idx)\n"
        "                entry['def_indices'].append(idx)\n",
        "            if idx not in entry['def_indices']:   # （假绿检验：不全局认领）\n"
        "                entry['def_indices'].append(idx)\n",
        '归属不是分区',
    ),
    (
        'D 判等键只比 pos+text —— 只差 tags 的两条义项被误并成一条',
        'api',
        "            return json.dumps(d, sort_keys=True, ensure_ascii=False)\n",
        "            return json.dumps({'pos': d.get('pos'), 'text': d.get('text')},\n"
        "                              sort_keys=True, ensure_ascii=False)   # （假绿检验）\n",
        'tagged 的两条义项只差 tags',
    ),
    (
        'E merged.pos_list 不归一直接塞 —— 同一个词性出现两次',
        'api',
        "            p = normalize_pos(pos)\n",
        "            p = pos   # （假绿检验：不归一）\n",
        'posmix 的 pos_list 应为 adj,adv',
    ),
    (
        'F 可见组数忽略「展开全部」—— 点展开永远只能看到前 2 组',
        'app',
        "            var groupLimit = allExpanded ? gs.length : (single ? 1 : DEF_GROUP_LIMIT);\n",
        "            var groupLimit = single ? 1 : DEF_GROUP_LIMIT;   // （假绿检验）\n",
        '展开全部后应 3 组全露',
    ),
    (
        'G 隐藏组数恒为 0 —— 界面静默少显示，用户不知道还有别的组',
        'app',
        "            return Math.max(0, gs.length - DEF_GROUP_LIMIT);\n",
        "            return 0;   // （假绿检验：不报数）\n",
        '应报「还有 1 组（2 条）」',
    ),
    (
        'H 兜底分支关掉 —— 后端没 entries 时所有释义并成一组，等于没拆',
        'app',
        "            if (!groups.length) {\n",
        "            if (false) {   // （假绿检验：关掉兜底）\n",
        '没有 entries 时应按 pos 兜底分成 2 组',
    ),
    (
        'I 建组时不看 def_indices（把整张表都塞进每一组）—— 同一句释义满屏重复',
        'app',
        "                idxs = e.def_indices;\n",
        "                idxs = defs.map(function (_, n2) { return n2; });   // （假绿检验）\n",
        '分组没有正好覆盖 0..5',
    ),
    (
        'J 【反向约束】把守卫的分区检查放水成永远返回空 —— §2 内建自测必须抓住',
        'pguard',
        "    problems = []\n    owner = {}\n",
        "    return []   # （假绿检验：放水）\n"
        "    problems = []\n    owner = {}\n",
        '§2 自测',
    ),
]

if __name__ == '__main__':
    sys.exit(run_checks(CHECKS, MY_FILES, 'V11.34 ', runner=run_all,
                        red_marker='失败 1 项'))
