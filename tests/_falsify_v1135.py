# -*- coding: utf-8 -*-
"""V11.35 假绿检验：把「语域 / 主题打标」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
这一版改的是「哪一条释义是俚语」。坏掉时不会崩、不会抛异常、控制台也不报错 ——
只会把标签挂到**别的释义**上（用户看到「银行」被标成俚语），或者把整行共用一组标签。
界面看起来完全正常。所以每一处判据都要证明：
改坏它 -> 立刻红 -> 还原后 md5 逐字节一致。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。
runner 跑两套：后端守卫（真库 + 内存库）+ 无头回归（第 23 节）。

J 是**反向约束**：改坏的不是被测代码，而是**守卫自己**（把「部分义项带标签」的判据
放水成恒返回 0）。它验证的是内建自测会不会抓住放水 —— 守卫不许「空转还判绿」。

用法：python tests/_falsify_v1135.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import FILES, NODE, ROOT, PY, run_checks  # noqa: E402

MY_FILES = dict(FILES)
MY_FILES['tax'] = ROOT + '/web_service/register_taxonomy.py'
# P2：`_fetch_sense_tags` / `_merge_def_tags` / `_finalize_def_tags` 已迁至 query_layer。
# 靶文件跟着函数走，否则改坏的是空处（预检会报"脚本过时"，但靶子一开始就该对）。
MY_FILES['api'] = ROOT + '/web_service/query_graph.py'
MY_FILES['tagsmod'] = ROOT + '/frontend/vue_latest/js/sense-tag-module.js'
MY_FILES['guard'] = ROOT + '/tests/check_sense_tags.py'


def run_all():
    """两套验证一起跑，任何一套红就算红（拼接输出，便于按断言串定位）。"""
    code = 0
    parts = []
    for cmd in ([PY, 'tests/check_sense_tags.py'],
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
        'A 语域表丢掉 slang —— 库里的俚语标签立刻变成「表外标签」',
        'tax',
        "    'slang':        ('slang',        '俚语',     '口语'),\n",
        "",
        '库里有收敛表外的语域标签',
    ),
    (
        'B registers_of_raw 不排序 —— 同一句释义的标签顺序会随源文件顺序漂移',
        'tax',
        "    return sorted(hit, key=lambda t: order.get(t, 999))\n",
        "    return hit\n",
        'registers_of_raw 应按 REGISTER_ORDER 排序',
    ),
    (
        'C primary_topic 方向反了（取最笼统的）—— 化学义项会被标成「自然科学」',
        'tax',
        "    return sorted(cand, key=lambda t: (freq.get(t, 1 << 30), t))[0]\n",
        "    return sorted(cand, key=lambda t: (-freq.get(t, 1 << 30), t))[0]\n",
        'primary_topic 应选频次最低',
    ),
    (
        'D 主题收敛表删掉 chemistry —— 这个主题会退化成「不展示」',
        'tax',
        "    'chemistry': '化学',\n",
        "",
        'chemistry 应映射到「化学」',
    ),
    (
        'E 标签不再按义项下挂，全挂到第 0 条 —— 「银行」会被标成俚语',
        'api',
        """    slot = store.setdefault(idx, {'register': [], 'topic': []})""",
        """    slot = store.setdefault(0, {'register': [], 'topic': []})""",
        'API 标了俚语的释义与库里的不是同一批',
    ),
    (
        'F 隐藏的领域标签不报数（恒 0）—— 用户以为只有显示出来的那几个领域',
        'api',
        "        'topics_hidden': len(all_topics - shown_topics),\n",
        "        'topics_hidden': 0,\n",
        'topics_hidden 与 total-shown 对不上',
    ),
    (
        'G 缺表时说「有」—— 「这个词没标签」和「数据没导入」就分不清了',
        'api',
        """    except sqlite3.OperationalError:
        return {}, False
""",
        """    except sqlite3.OperationalError:
        return {}, True
""",
        'available 必须为 False',
    ),
    (
        'H 前端按词取标签（忽略 def.index）—— 整行都被标成俚语',
        'tagsmod',
        """    function defRegisters(index) {
        var item = itemOf(index);""",
        """    function defRegisters(index) {
        var item = itemOf(0);""",
        '第 1 条不该有语域标签',
    ),
    (
        'I 前端把 topics_hidden 吞成 0 —— 界面上再也看不到「还有几个没显示」',
        'tagsmod',
        "            topics_hidden: Number(s.topics_hidden) || 0\n",
        "            topics_hidden: 0\n",
        'tag_stats 透传不对',
    ),
    (
        'J（反向）把守卫自己的「部分义项带标签」判据放水成永不成立 —— 内建自测必须抓住',
        'guard',
        """        'HAVING COUNT(DISTINCT t.def_index) < (SELECT json_array_length(w.definitions) '""",
        # ⚠️ 不能用 `return 0 or ...` 来「放水」—— Python 里 `0 or X` 就是 X，
        # 等于**没改坏**（第一次就是这么 MISS 的）。要动判据本身，让它永不成立。
        """        'HAVING COUNT(DISTINCT t.def_index) < -999 + 0 * (SELECT json_array_length(w.definitions) '""",
        '内建自测',
    ),
]


if __name__ == '__main__':
    sys.exit(run_checks(CHECKS, MY_FILES, 'V11.35 ',
                        runner=run_all, red_marker='失败'))
