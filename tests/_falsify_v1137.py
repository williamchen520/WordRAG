# -*- coding: utf-8 -*-
"""V11.37 假绿检验：把「ECDICT 补充库」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
屈折表错了不会崩、不会抛异常、控制台也不报错 —— 只是静默给出一个很像回事的
错答案（`go` 的过去式写成 `goed`、`pd` 这种复合码被当成一种独立类型、
`bnc` 排名被当成出现次数）。这类错法界面上一个都不会红。

三套改坏方式（缺一不可）
------------------------
· 代码侧（ec / bld / app / html / emod / eguard）：改实现，看契约断言会不会红；
· 数据侧（L / M）：**改库**，看全库不变量会不会红 —— 专门证明守卫是
  **独立复算**的（`meta.dangling` 与重算对账、排名越界要能被抓）；
· 反向约束（N）：改坏的不是被测代码，而是**守卫自己的判据函数**
  （`bad_kinds` 放水成恒空）—— 守卫不许「空转还判绿」。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。

用法：python tests/_falsify_v1137.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, run_checks  # noqa: E402

MY_FILES = {
    'ec': ROOT + '/web_service/ecdict.py',
    'bld': ROOT + '/data_processing/build_ecdict.py',
    'emod': ROOT + '/frontend/vue_latest/js/ecdict-module.js',
    'app': ROOT + '/frontend/vue_latest/js/app.js',
    'html': ROOT + '/frontend/vue_latest/index.html',
    'eguard': ROOT + '/tests/check_ecdict.py',
}

DB = ROOT + '/data/ecdict.db'
BAD_COMBO = ROOT + '/data/_bad_ecdict_combo.db'        # 插一条复合码 pd + 排名越界
BAD_DANGLE = ROOT + '/data/_bad_ecdict_dangle.db'      # 删一条 dangling 边


def make_bad_dbs():
    """造两个只用于假绿检验的坏库（跑完就删）。

    为什么不直接改真库：真库 71 MB 是构建产物，改坏了要重跑 1 分钟；
    复制一份再改，既安全又不用重建。
    """
    for p in (BAD_COMBO, BAD_DANGLE):
        if os.path.exists(p):
            os.remove(p)
    shutil.copyfile(DB, BAD_COMBO)
    shutil.copyfile(DB, BAD_DANGLE)

    # L：复合码 pd 入库（`go` 的过去式本来只有 p）+ bnc_rank 越界到 6 万
    # + meta.phonetic_raw 改成一个假数（守卫必须按库里重算才发现）
    conn = sqlite3.connect(BAD_COMBO)
    conn.execute("INSERT INTO inflections (lemma, form, kind) VALUES ('go', 'went', 'pd')")
    n = conn.execute("UPDATE entries SET bnc_rank = 60000 WHERE word = 'go'").rowcount
    m = conn.execute("UPDATE meta SET value = '999' WHERE key = 'phonetic_raw'").rowcount
    conn.commit()
    conn.close()
    assert n == 1, '数据侧夹具没造出来：go 的 bnc_rank 改到 %d 行' % n
    assert m == 1, '数据侧夹具没造出来：meta.phonetic_raw 改到 %d 行' % m

    # M：删掉一条 dangling 边（选只含一条边的 lemma，保证计数真的会变）
    conn = sqlite3.connect(BAD_DANGLE)
    row = conn.execute(
        "SELECT lemma FROM inflections WHERE lemma NOT IN (SELECT word FROM entries) "
        "GROUP BY lemma HAVING COUNT(*) = 1 LIMIT 1").fetchone()
    assert row, '找不到只有一条 dangling 边的 lemma'
    n2 = conn.execute('DELETE FROM inflections WHERE lemma = ? AND (lemma, form, kind) IN '
                      '(SELECT lemma, form, kind FROM inflections WHERE lemma = ?)',
                      (row[0], row[0])).rowcount
    conn.commit()
    conn.close()
    assert n2 == 1, '删 dangling 边删到 %d 行（应为 1）' % n2


def drop_bad_dbs():
    for p in (BAD_COMBO, BAD_DANGLE):
        if os.path.exists(p):
            os.remove(p)


def run_all():
    """只跑 ECDICT 守卫：它同时覆盖库、接口与前端契约（§1~§6）。"""
    r = subprocess.run([PY, 'tests/check_ecdict.py'], cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + '\n' + (r.stderr or '')


CHECKS = [
    (
        'A 屈折类型表删掉 f —— 不规则复数（DJs / courts-martial / frescos）会静默丢',
        'ec',
        "    'f': '不规则复数',\n",
        "",
        '`f`（不规则复数',
    ),
    (
        'B 考试标签表删掉 cet4 —— 四级词标不出来，且库里 3,849 条标签变成表外码',
        'ec',
        "    'cet4': '四级',\n",
        "    # （假绿检验：故意删掉 cet4）\n",
        '考试标签缺 cet4',
    ),
    (
        'C 屈折标签不下发（一律返回 None）—— 界面只能看到 p / d 这种标识符',
        'ec',
        "    return INFLECTION_KINDS.get(code)\n",
        "    return None   # （假绿检验：不下发标签）\n",
        '没有中文标签',
    ),
    (
        'D 原始串判据放水成恒假 —— 23 条没规范化的音标会被当成规范音标显示',
        'ec',
        "    return ('/' in text) or ('[' in text) or (']' in text) or ('IPA:' in text)\n",
        "    return False   # （假绿检验：判据恒假）\n",
        '≠ 从库里重算',
    ),
    (
        'E 音标体系说明不下发 —— 前端会把 ECDICT 的英式写法当成主库那套 IPA',
        'ec',
        # ⚠ 不能写 `'' or "..."`：Python 里 `X or Y` 当 X 为假就取 Y，等于没改
        # （V11.36 踩过一次，这是第二次）。要真的让它是空串。
        "PHONETIC_SCHEME = \"ECDICT 英式音标",
        "PHONETIC_SCHEME = '' if True else \"ECDICT 英式音标",
        '音标体系说明没提到体系名称',
    ),
    (
        'F 缺库也报 available=true —— 界面显示「已就绪」但一条都取不到',
        'ec',
        "    if not os.path.exists(p):\n        return _empty(w, 'db-missing')\n",
        "    if not os.path.exists(p):\n"
        "        return _empty(w, 'db-missing', available=True)   # （假绿检验）\n",
        '缺库时 available 应为 false',
    ),
    (
        'G 缺库时 infl 给 None —— 模板 v-for 会炸（应给空结构）',
        'ec',
        "        'infl': {'as_lemma': [], 'as_form': []},\n        'stats': {",
        "        'infl': None,   # （假绿检验：空结构缺失）\n        'stats': {",
        '缺库时屈折应是空列表',
    ),
    (
        # ⚠ 改构建脚本**不会**让守卫红：守卫读的是「已建好那个库」的 meta，
        # 除非重建（1 分钟）。所以这里走数据侧 —— 直接把 meta 里的数改掉。
        'H 【数据侧】meta 里的 phonetic_raw 被改掉 —— 守卫必须按库里重算抓出来',
        'eguard',
        "DB = os.path.join(ROOT, 'data', 'ecdict.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_ecdict_combo.db')   # （假绿检验：坏库）\n",
        'meta.phonetic_raw',
    ),
    (
        'I app.js 不展开 ECDICT 模块 —— 名字不进 return，整块面板成 undefined',
        'app',
        "        ...ecdictModule,        // V11.37：ECDICT 补充信息（音标/屈折/中文/考试标签）\n",
        "",
        'app.js 没展开 ecdictModule',
    ),
    (
        'J app.js 不调用 loadEcdict —— 面板永远空着，且不报错',
        'app',
        "                    if (ctx.loadEcdict) ctx.loadEcdict(word);\n",
        "",
        'app.js 没在取词成功后调用 loadEcdict',
    ),
    (
        'K 前端私存一份屈折中文表 —— 后端改标签时前端不会跟着改（铁律 12）',
        'emod',
        "window.createEcdictModule = function(ctx) {\n",
        "window.createEcdictModule = function(ctx) {\n"
        "    var _localKind = '过去式';   // （假绿检验：前端私存中文表）\n",
        '出现了标签中文',
    ),
    (
        'L 排名文案不加 # —— 3332 会被读成「出现 3,332 次」（单位冒充）',
        'emod',
        "        return '#' + Number(rank).toLocaleString('en-US');\n",
        "        return Number(rank).toLocaleString('en-US');   // （假绿检验：不加 #）\n",
        '没给排名加 `#`',
    ),
    (
        'M 模板不显示音标体系说明 —— 用户以为这就是 IPA',
        'html',
        '<span class="ecdict-scheme">{{ ecdictPhoneticScheme }}</span>\n',
        "",
        '没显示音标体系说明',
    ),
    (
        'N 【反向约束】把守卫的 bad_kinds 放水成恒空 —— §4 判据自检必须自己抓住',
        'eguard',
        "    return [(k, n) for k, n in\n"
        "            conn.execute('SELECT kind, COUNT(*) FROM inflections GROUP BY kind').fetchall()\n"
        "            if k not in ecdict.INFLECTION_KINDS]\n",
        "    return []   # （假绿检验：判据恒空，永远说「干净」）\n",
        '复合码 pd 没被 bad_kinds 抓住',
    ),
    (
        'O 【数据侧】库里插一条复合码 pd + 把 bnc_rank 改到 6 万 —— 全库不变量必须抓到',
        'eguard',
        "DB = os.path.join(ROOT, 'data', 'ecdict.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_ecdict_combo.db')   # （假绿检验：坏库）\n",
        '复合类型码',
    ),
    (
        'P 【数据侧】删掉一条 dangling 边 —— meta.dangling 必须与独立复算对上',
        'eguard',
        "DB = os.path.join(ROOT, 'data', 'ecdict.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_ecdict_dangle.db')   # （假绿检验：坏库）\n",
        '≠ 独立复算',
    ),
]


def main():
    if not os.path.exists(DB):
        print('ECDICT 库不存在：%s（先跑 data_processing/build_ecdict.py --apply）' % DB)
        return 1
    if not os.path.exists(ROOT + '/data/sources/ecdict.csv'):
        print('提示：data/sources/ecdict.csv 不在，构建类检验项（H）会因缺源文件而无法复现')
    make_bad_dbs()
    try:
        return run_checks(CHECKS, MY_FILES, 'V11.37 ', runner=run_all,
                          red_marker='失败')
    finally:
        drop_bad_dbs()


if __name__ == '__main__':
    sys.exit(main())
