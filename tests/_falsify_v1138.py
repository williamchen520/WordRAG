# -*- coding: utf-8 -*-
"""V11.38 假绿检验：把「极性 / 语义韵」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
极性算错了不会崩、不会抛异常 —— 只是静默给出一个看起来很专业的数字：
  · 把纯客观义项算进平均 → `kill` 变成 +0.000（全表 76% 的 synset 极性为 0）；
  · 无条件放行低 share 的词 → `bank` 拿到 +0.375（它 18 个义项里只有 1 个有极性）；
  · 不可用时给 0.000 而不是留空 → 用户把「证据不足」读成「中性」。
这些在界面上一个都不会红。

三套改坏方式（缺一不可）
------------------------
· 代码侧（pol / bld / cmod / html）：改实现，看守卫的契约断言会不会红；
· 数据侧（K / L / M）：**改库**，看全库不变量与门槛读取会不会红 —— 专门证明
  守卫是**独立复算**的，且门槛真的来自 `meta` 而不是代码里的常量；
· 反向约束（I）：改坏的不是被测代码，而是**守卫自己的判据函数**
  （`bad_polarity_rows` 放水成 `return []`）—— 守卫不许「空转还判绿」。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。
它会把源码归一成 LF 再比对，所以这里写片段时不用管 CRLF。

用法：python tests/_falsify_v1138.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, run_checks  # noqa: E402

MY_FILES = {
    'pol': ROOT + '/web_service/polarity.py',
    'bld': ROOT + '/data_processing/build_polarity.py',
    'cmod': ROOT + '/frontend/vue_latest/js/collocation-module.js',
    'html': ROOT + '/frontend/vue_latest/index.html',
    'guard': ROOT + '/tests/check_polarity.py',
}

DB = ROOT + '/data/polarity.db'
BAD_SHARE = ROOT + '/data/_bad_polarity_share.db'    # meta.share_min 改成 0
BAD_ROWS = ROOT + '/data/_bad_polarity_rows.db'      # 塞坏行（大写 / share 对不上 / 越界）
BAD_DILUTE = ROOT + '/data/_bad_polarity_dilute.db'  # kill 的极性被稀释到 0 附近


def make_bad_dbs():
    """造坏库（跑完就删）。理由同 V11.37：不拿真库做实验。"""
    for p in (BAD_SHARE, BAD_ROWS, BAD_DILUTE):
        if os.path.exists(p):
            os.remove(p)
    shutil.copyfile(DB, BAD_SHARE)
    shutil.copyfile(DB, BAD_ROWS)
    shutil.copyfile(DB, BAD_DILUTE)

    # K：门槛被改成 0 —— 低 share 的词（bank）立刻变成「可用」
    conn = sqlite3.connect(BAD_SHARE)
    n = conn.execute("UPDATE meta SET value='0' WHERE key='share_min'").rowcount
    conn.commit()
    conn.close()
    assert n == 1, '数据侧夹具没造出来：share_min 改到 %d 行' % n

    # L：塞四类坏行（都是真实错法的形状）
    conn = sqlite3.connect(BAD_ROWS)
    conn.execute("INSERT INTO word_polarity VALUES ('BadCase', 0.3, 2, 1, 0.5)")
    conn.execute("INSERT INTO word_polarity VALUES ('badshare', 0.2, 4, 2, 0.9)")
    conn.execute("INSERT INTO word_polarity VALUES ('badrange', 1.9, 3, 1, 0.33)")
    conn.execute("INSERT INTO word_polarity VALUES ('badcount', 0.1, 3, 9, 3.0)")
    # M：同一个词同时进两张表（互斥被破坏）
    row = conn.execute(
        'SELECT word FROM objective_word LIMIT 1').fetchone()
    assert row, 'objective_word 是空的，造不出互斥冲突'
    conn.execute("INSERT INTO objective_word SELECT 'good'")
    conn.commit()
    conn.close()

    # N：kill 的极性被稀释到 0 附近（「客观义项也参与平均」之后就是这个样子）
    conn = sqlite3.connect(BAD_DILUTE)
    n2 = conn.execute(
        "UPDATE word_polarity SET polarity = 0.004 WHERE word = 'kill'").rowcount
    conn.commit()
    conn.close()
    assert n2 == 1, '数据侧夹具没造出来：kill 改到 %d 行' % n2


def drop_bad_dbs():
    for p in (BAD_SHARE, BAD_ROWS, BAD_DILUTE):
        if os.path.exists(p):
            os.remove(p)


def run_all():
    """两套都跑：守卫管库/接口/契约，无头管前端 computed 的真行为。"""
    codes = []
    outs = []
    for cmd in ([PY, 'tests/check_polarity.py'],
                ['node', 'tests/verify_frontend_headless.js']):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        codes.append(r.returncode)
        outs.append((r.stdout or '') + '\n' + (r.stderr or ''))
    return (0 if all(c == 0 for c in codes) else 1), '\n'.join(outs)


CHECKS = [
    # ---------------- 代码侧 ----------------
    (
        'A 门槛判据放水成恒真 —— bank（1/18 义项）会拿到 +0.375 并当成结论',
        'pol',
        "    usable = share >= thr['share_min']\n"
        "    return dict(common, found=True, reason='ok' if usable else 'low-share',\n",
        "    usable = share >= 0.0   # （假绿检验：门槛放水）\n"
        "    return dict(common, found=True, reason='ok' if usable else 'low-share',\n",
        'bank 应是 low-share',
    ),
    (
        'B 不查 objective_word —— people 会被报成「词典不认识它」（两件事被合并）',
        'pol',
        "        for (w,) in conn.execute(\n"
        "                'SELECT word FROM objective_word WHERE word IN (%s)' % ph, chunk):\n"
        "            obj.add(w)\n",
        "        # （假绿检验：不查客观表，objective 全退化成 not-found）\n",
        '应是 objective',
    ),
    (
        'C 缺库也报 available=true —— 界面显示「已就绪」但一条极性都取不到',
        'pol',
        "        return _empty(word, err, meta, available=(err != 'db-missing'))\n",
        "        return _empty(word, err, meta, available=True)   # （假绿检验）\n",
        # 这个改坏点只影响 `available`（`reason` 仍是 db-missing），所以期望串
        # 要选「available 那条」—— 选错断言串会报 MISS 但其实已经红了。
        '缺库时 get_word 的 available 必须是 False',
    ),
    (
        'D 语义韵分母换成总次数 —— 没标注的搭配词被当成「中性」（用 0 冒充）',
        'pol',
        "    score = num / den\n    ev_share = den / total\n",
        "    score = num / total if total else 0.0   # （假绿检验：分母用总次数）\n"
        "    ev_share = den / total\n",
        '语义韵分数无法独立复算',
    ),
    (
        'E 语义韵门槛不看次数 —— 2 次证据也能给出「结论」（goodness -0.833 那种）',
        'pol',
        "    usable = (den >= thr['prosody_min_tokens'] and ev_share >= thr['prosody_min_share'])\n",
        "    usable = ev_share > 0   # （假绿检验：不看次数门槛）\n",
        'thin-evidence',
    ),
    (
        'F 前端不可用时给 0.000 —— 「证据不足」被读成「中性」',
        'cmod',
        "        if (!collocProsodyUsable.value) return '';\n"
        "        var v = p.score;\n",
        "        if (!collocProsodyUsable.value) return '0.000';   // （假绿检验）\n"
        "        var v = p.score;\n",
        '必须是空串',
    ),
    (
        'G 四种不可用原因给同一句话 —— 用户分不清「库没建」和「证据不足」',
        'cmod',
        "        if (r === 'db-missing') return '极性库尚未构建';\n",
        "        if (r === 'db-missing') return '暂无语义韵数据';\n"
        "        if (r === 'no-evidence') return '暂无语义韵数据';\n"
        "        if (r === 'thin-evidence') return '暂无语义韵数据';\n"
        "        if (r === 'db-broken') return '暂无语义韵数据';\n"
        "        if (false) return '极性库尚未构建';\n",
        '四种原因给了重复文案',
    ),
    (
        'H 模板删掉「不是这个词自己的褒贬」—— 用户会把语义韵读成词自身的褒贬',
        'html',
        '不是这个词自己的褒贬',
        '（假绿检验：删掉这句话）',
        '不是这个词自己的褒贬',
    ),
    (
        'I 【反向约束】守卫自己的判据放水成恒空 —— 干净库「不误报」这一条会变成空转',
        'guard',
        "    problems = []\n"
        "    for w, pol, n_s, n_p, share in conn.execute(\n"
        "            'SELECT word, polarity, n_senses, n_polar, share FROM word_polarity'):\n",
        "    problems = []\n"
        "    return problems   # （假绿检验：判据恒空，四类坏行都抓不到）\n"
        "    for w, pol, n_s, n_p, share in conn.execute(\n"
        "            'SELECT word, polarity, n_senses, n_polar, share FROM word_polarity'):\n",
        '四类坏行都应被抓',
    ),
    # ---------------- 数据侧 ----------------
    (
        # 改构建脚本**不会**让守卫红（守卫读的是已建好的库），所以这里换库。
        'J 【数据侧】把 meta.share_min 改成 0 —— 门槛真的来自库里的话，bank 会变可用',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'polarity.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_polarity_share.db')   # （假绿检验）\n",
        'bank 应是 low-share',
    ),
    (
        'K 【数据侧】塞四类坏行（大写 / share 对不上 / 越界 / 计数非法）',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'polarity.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_polarity_rows.db')   # （假绿检验）\n",
        '有 1 个词形没归一成小写',
    ),
    (
        'L 【数据侧】同一个词同时进两张表 —— 互斥被破坏必须被抓',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'polarity.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_polarity_rows.db')   # （假绿检验）\n",
        '同时出现在两张表里',
    ),
    (
        # ⚠ 改 `build_polarity.py` **不会**让守卫红（守卫读的是已建好的库）——
        # V1R7 的 H 项踩过这个坑。所以走数据侧：把 `kill` 的极性改成
        # 「客观义项也参与平均」之后的样子（接近 0）。
        'M 【数据侧】kill 的极性被稀释到 0 附近 —— 「客观义项也参与平均」的真实症状',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'polarity.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_polarity_dilute.db')   # （假绿检验）\n",
        'kill 的极性不许被稀释',
    ),
]


def main():
    make_bad_dbs()
    try:
        rc = run_checks(CHECKS, MY_FILES, 'V11.38 极性 / 语义韵', runner=run_all,
                        red_marker='失败')
    finally:
        drop_bad_dbs()
    return rc


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
