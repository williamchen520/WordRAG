# -*- coding: utf-8 -*-
"""V11.36 假绿检验：把「搭配网络」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
搭配表是**统计产物**：它不会崩、不会抛异常、控制台也不报错 ——
只是静默给出一个看起来很像回事的错答案（`take → hetman`、介词混进实词组、
或者把语料里的词性标注 `nn` 当成单词）。这类错法在界面上一个都不会红，
所以每一处判据都必须证明：改坏它 -> 立刻红 -> 还原后 md5 逐字节一致。

三套改坏方式（缺一不可）
------------------------
· 代码侧（be / collq / cmod / app / html）：改实现，看契约断言会不会红；
· 数据侧（N / O）：**改库**，看全库不变量会不会红 —— 这一条专门证明守卫是
  **独立复算** PMI 的，而不是把库里那列 `pmi` 原样读回来再跟自己比；
· 反向约束（M）：改坏的不是被测代码，而是**守卫自己的自测判据** ——
  守卫不许「空转还判绿」。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。

用法：python tests/_falsify_v1136.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import NODE, PY, ROOT, run_checks  # noqa: E402

MY_FILES = {
    'bc': ROOT + '/web_service/brown_corpus.py',
    'collq': ROOT + '/web_service/collocation.py',
    'cmod': ROOT + '/frontend/vue_latest/js/collocation-module.js',
    'app': ROOT + '/frontend/vue_latest/js/app.js',
    'html': ROOT + '/frontend/vue_latest/index.html',
    'cguard': ROOT + '/tests/check_collocations.py',
}

DB = ROOT + '/data/collocations.db'
BAD_LEAK = ROOT + '/data/_bad_leak.db'      # 数据侧：搭配词里混进标签串
BAD_PMI = ROOT + '/data/_bad_pmi.db'        # 数据侧：把某行的 pmi 改掉 0.5


def make_bad_dbs():
    """造两个只用于假绿检验的坏库（跑完就删）。

    为什么不直接改真库：真库 6.4 MB 是构建产物，改坏了要重跑 2 分钟；
    复制一份再改，既安全又不需要重新构建。
    """
    for p in (BAD_LEAK, BAD_PMI):
        if os.path.exists(p):
            os.remove(p)
    shutil.copyfile(DB, BAD_LEAK)
    shutil.copyfile(DB, BAD_PMI)

    conn = sqlite3.connect(BAD_LEAK)
    conn.execute("INSERT INTO collocations (word, side, colloc, count, pmi, pos, colloc_freq) "
                 "VALUES ('take', 'R', 'nn', 9, 5.0, 'nn', 9)")
    conn.commit()
    conn.close()

    conn = sqlite3.connect(BAD_PMI)
    # ⚠️ 必须带 side：`take ↔ place` 左右两侧各有一行，只按 (word, colloc) 改会改到 2 行
    n = conn.execute("UPDATE collocations SET pmi = pmi + 0.5 "
                     "WHERE word = 'take' AND side = 'R' AND colloc = 'place'").rowcount
    conn.commit()
    conn.close()
    assert n == 1, '数据侧夹具没造出来：只改到 %d 行' % n


def drop_bad_dbs():
    for p in (BAD_LEAK, BAD_PMI):
        if os.path.exists(p):
            os.remove(p)


def run_all():
    """两套验证一起跑，任何一套红就算红（拼接输出，便于按断言串定位）。"""
    code = 0
    parts = []
    for cmd in ([PY, 'tests/check_collocations.py'],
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
        'A 标签归一不再剥 -tl —— `np-tl` 会原样当词性入库，专名与名词分不到一组',
        'bc',
        "_TAG_SUFFIXES = ('-hl', '-nc', '-tl')\n",
        "_TAG_SUFFIXES = ('-hl', '-nc')   # （假绿检验：故意不剥 -tl）\n",
        'np-tl 应归一成 np',
    ),
    (
        'B 实词集合里塞进介词 in —— 分组会打架（同一个词既算实词又算虚词）',
        'bc',
        "CONTENT_POS = frozenset((\n    'nn', 'nns', 'np', 'nps', 'nr', 'nrs',",
        "CONTENT_POS = frozenset((\n    'in',   # （假绿检验：故意让两组重叠）\n"
        "    'nn', 'nns', 'np', 'nps', 'nr', 'nrs',",
        'CONTENT_POS 与介词集合重叠',
    ),
    (
        'C 表外词性瞎猜（把标识符当标签返回）—— 界面上会露出 `zzz-not-a-tag`',
        'bc',
        "    return POS_LABEL.get(base)\n",
        "    return POS_LABEL.get(base, base)   # （假绿检验：表外瞎猜）\n",
        '表外词性必须返回 None',
    ),
    (
        'D 语料文件筛选放行一切 —— zip 里的 CONTENTS / README 也会被当语料数进去',
        'bc',
        "TEXT_FILE_RE = re.compile(r'^[a-z]{2}\\d{2}$')\n",
        "TEXT_FILE_RE = re.compile(r'.*')   # （假绿检验：元数据文件也算语料）\n",
        '语料文件应为 500',
    ),
    (
        'E 词形门槛收紧成「至少 5 个字母」—— 过严的门槛同样会把真搭配滤掉',
        'bc',
        '_WORD_SHAPE = re.compile(r"^[a-z]+(?:[\'\\-][a-z]+)*$")\n',
        '_WORD_SHAPE = re.compile(r"^[a-z]{5,}$")   # （假绿检验：门槛收紧）\n',
        '不是词形',
    ),
    (
        'F 分组写死 content —— 介词被当成实词塞进实词组（PMI 排序还说它很「强」）',
        'collq',
        "    group = 'content' if pos in brown_corpus.CONTENT_POS else 'function'\n",
        "    group = 'content'   # （假绿检验：不分实词/虚词）\n",
        '混进了 pos=',
    ),
    (
        'G 缺库也报 available=true —— 界面会显示「已就绪」但一条搭配都没有',
        'collq',
        "    if not os.path.exists(p):\n        return _empty(w, 'db-missing')\n",
        "    if not os.path.exists(p):\n"
        "        return _empty(w, 'db-missing', available=True)   # （假绿检验）\n",
        '缺库时 available 应为 false',
    ),
    (
        'H 不下发中文词性标签 —— 界面上只能看到 nn / vbd 这种标识符',
        'collq',
        "        'pos_label': brown_corpus.pos_label(pos),\n",
        "        'pos_label': None,   # （假绿检验：不下发标签）\n",
        '没有中文词性标签',
    ),
    (
        'I 忽略 limit —— 「显示上限」变成了「全部吐出」，前端一次渲染上百条',
        'collq',
        "            buckets[side][g] = lst[:limit]\n",
        "            buckets[side][g] = lst   # （假绿检验：不吃 limit）\n",
        'limit=2 时每侧每组最多 2 条',
    ),
    (
        'J app.js 不展开搭配模块 —— 名字不进 return，模板全成 undefined（白屏）',
        'app',
        "        ...collocationModule,   // V11.36：搭配网络（左/右 × 实词/介词）\n",
        "",
        'app.js 必须把 collocationModule 展开',
    ),
    (
        'K 模板不显示门槛 —— 用户看到「没有搭配」却不知道门槛是多少',
        'html',
        "够门槛（≥{{ collocStats.min_count }} 次）的搭配。\n",
        "够门槛的搭配。\n",
        '模板必须把「门槛」显示出来',
    ),
    (
        'L 前端私存一份中文词性表 —— 后端改标签时前端不会跟着改（铁律 12）',
        'cmod',
        "window.createCollocationModule = function(ctx) {\n",
        "window.createCollocationModule = function(ctx) {\n"
        "    var _localPosTable = '名词';   // （假绿检验：前端私存中文表）\n",
        '中文词性标签',
    ),
    (
        'M 【反向约束】把守卫自测的判据放水成恒假 —— §3 内建自测必须自己抓住',
        'cguard',
        "    leak_bad = [r[0] for r in mem.execute('SELECT colloc FROM c') if r[0] in TAG_ONLY]\n",
        "    leak_bad = [r[0] for r in mem.execute('SELECT colloc FROM c')\n"
        "                if False and r[0] in TAG_ONLY]   # （假绿检验：放水）\n",
        '内建自测甲',
    ),
    (
        'N 【数据侧】搭配词里混进词性标注串 nn —— 全库不变量必须抓到',
        'cguard',
        "DB = os.path.join(ROOT, 'data', 'collocations.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_leak.db')   # （假绿检验：坏库）\n",
        '搭配词里混进了',
    ),
    (
        'O 【数据侧】把一行 pmi 改掉 0.5 —— 守卫必须复算出不一致，而不是照抄那一列',
        'cguard',
        "DB = os.path.join(ROOT, 'data', 'collocations.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_pmi.db')   # （假绿检验：坏库）\n",
        'PMI 与 (count',
    ),
]


def main():
    if not os.path.exists(DB):
        print('搭配库不存在：%s（先跑 data/build_collocations.py --apply）' % DB)
        return 1
    make_bad_dbs()
    try:
        return run_checks(CHECKS, MY_FILES, 'V11.36 ', runner=run_all,
                          red_marker='失败')
    finally:
        drop_bad_dbs()


if __name__ == '__main__':
    sys.exit(main())
