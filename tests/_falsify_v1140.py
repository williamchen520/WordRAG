# -*- coding: utf-8 -*-
"""V11.40 假绿检验：把「词网义项」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
义项错了不会崩、不会抛异常 —— 只是**把 A 义项的关系挂到 B 义项上**，
而那正是本项要修的病（主库 `buy → cheap`）：
  · 反义不按义项过滤（拍平成词级）→ buy 的每个义项都拿到 sell，
    界面上看起来「更全了」，其实名词义项「划算的买卖」被硬塞了一个反义；
  · 查询层不做「下划线→空格」→ 43% 的词形静默查不到（界面只说「词网没收录」）；
  · 把 offset 下发出去 → 下一个人拿它去跟 SentiWordNet 对齐（只中 0.005%）；
  · 缺库也报 available=true → 界面显示「可用」而一条义项都没有。
这些在界面上一个都不会红。

三套改坏方式（缺一不可）
------------------------
· 代码侧（oewn / html / wmod）：改实现，看守卫的契约断言会不会红；
· 数据侧（I / J / K / L）：**改库**，看全库不变量与 meta 读取会不会红 ——
  专门证明守卫是**独立复算**的（它自己 sqlite3 查库，不调 `oewn.get_word()`）；
· 反向约束（H）：改坏的不是被测代码，而是**守卫自己的判据函数**
  （`bad_rows` 放水成 `return []`）—— 守卫不许「空转还判绿」。

⚠ 一条经验写在这里：改 `data_processing/build_oewn.py` **不会**让守卫红
（守卫读的是已建好的库）。V11.37 / V11.38 都踩过这个坑，所以数据侧一律直接改库。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。
它会把源码归一成 LF 再比对，所以这里不用管 CRLF。

用法：python tests/_falsify_v1140.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, run_checks  # noqa: E402

MY_FILES = {
    'oewn': ROOT + '/web_service/oewn.py',
    'wmod': ROOT + '/frontend/vue_latest/js/wordnet-module.js',
    'html': ROOT + '/frontend/vue_latest/index.html',
    'guard': ROOT + '/tests/check_oewn.py',
}

DB = ROOT + '/data/oewn.db'
BAD_LEMMA = ROOT + '/data/_bad_oewn_lemma.db'    # lemma 没归一化（带下划线）
BAD_SS = ROOT + '/data/_bad_oewn_ss.db'          # sense.ss_type 写成数字
BAD_KINDS = ROOT + '/data/_bad_oewn_kinds.db'    # domain_kinds 的 key 用 ;c 符号
BAD_SENSE = ROOT + '/data/_bad_oewn_sense.db'    # 删掉 cosy 的一个卫星义项


def make_bad_dbs():
    """造坏库（跑完就删）。理由同 V11.37/V11.39：不拿真库做实验。"""
    for p in (BAD_LEMMA, BAD_SS, BAD_KINDS, BAD_SENSE):
        if os.path.exists(p):
            os.remove(p)
        shutil.copyfile(DB, p)

    # I：归一化漏了一条（下划线没换成空格）—— 这正是 43% 词形查不到的形状
    conn = sqlite3.connect(BAD_LEMMA)
    n1 = conn.execute("UPDATE synset_word SET word = 'physical_entity'"
                      " WHERE word = 'physical entity'").rowcount
    conn.commit()
    conn.close()
    assert n1 >= 1, '数据侧夹具没造出来：physical entity 改到 %d 行' % n1

    # J：sense.ss_type 退回数字编码（1=n 2=v …）—— 两套编码混用的真实症状
    conn = sqlite3.connect(BAD_SS)
    n2 = conn.execute("UPDATE sense SET ss_type = '1' WHERE ss_type = 'n'").rowcount
    conn.commit()
    conn.close()
    assert n2 > 0, '数据侧夹具没造出来：ss_type 改到 %d 行' % n2

    # K：domain_kinds 的 key 写成 WNDB 符号 —— 查询层按 kind 查不到中文标签
    conn = sqlite3.connect(BAD_KINDS)
    n3 = conn.execute(
        "UPDATE meta SET value = ? WHERE key = 'domain_kinds'",
        ('{";c": {"label": "主题领域"}, ";r": {"label": "使用地区"},'
         ' ";u": {"label": "用法标记"}}',)).rowcount
    conn.commit()
    conn.close()
    assert n3 == 1, '数据侧夹具没造出来：domain_kinds 改到 %d 行' % n3

    # L：删掉 cosy 的一个卫星义项 —— 「义项序号 1 有三个」这条必须能察觉
    conn = sqlite3.connect(BAD_SENSE)
    n4 = conn.execute("DELETE FROM sense WHERE word = 'cosy'"
                      " AND ss_type = 's' AND head = 'close'").rowcount
    conn.commit()
    conn.close()
    assert n4 == 1, '数据侧夹具没造出来：cosy 卫星义项删到 %d 行' % n4


def drop_bad_dbs():
    for p in (BAD_LEMMA, BAD_SS, BAD_KINDS, BAD_SENSE):
        if os.path.exists(p):
            os.remove(p)


def run_all():
    """守卫管库/接口/契约；无头管前端模板与 computed 的真行为。"""
    codes, outs = [], []
    for cmd in ([PY, 'tests/check_oewn.py'],
                ['node', 'tests/verify_frontend_headless.js']):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        codes.append(r.returncode)
        outs.append((r.stdout or '') + '\n' + (r.stderr or ''))
    return (0 if all(c == 0 for c in codes) else 1), '\n'.join(outs)


CHECKS = [
    # ---------------- 代码侧 ----------------
    (
        'A 反义拍平成词级（只按词查、每个义项挂同一串）—— '
        'buy 的名词义项被硬塞一个 sell',
        'oewn',
        "        ants = {}\n"
        "        for r in conn.execute(\n"
        "                'SELECT pos, off, word, t_pos, t_off, t_word FROM antonym'\n"
        "                ' WHERE %s AND word = ? ORDER BY t_pos, t_off' % want[0],\n"
        "                want[1] + [w]):\n"
        "            ants.setdefault((r['pos'], r['off']), []).append(r)\n",
        "        ants = {}\n"
        "        for r in conn.execute(   # （假绿检验：拍平成词级，只按词查）\n"
        "                'SELECT pos, off, word, t_pos, t_off, t_word FROM antonym'\n"
        "                ' WHERE word = ? ORDER BY t_pos, t_off', [w]):\n"
        "            for r0 in shown:\n"
        "                ants.setdefault((r0['pos'], r0['off']), []).append(r)\n",
        'buy 的名词义项不该有反义',
    ),
    (
        'B 把 offset 下发出去 —— 下一个人会拿它去跟 SentiWordNet 对齐（只中 0.005%）',
        'oewn',
        "            'sense_key': r['sense_key'],\n",
        "            'sense_key': r['sense_key'],\n"
        "            'off': r['off'],   # （假绿检验：下发 offset）\n",
        '不许出现 offset',
    ),
    (
        'C 查询层不做「下划线→空格」—— 43% 的词形静默查不到（界面只说「没收录」）',
        'oewn',
        "    return (word or '').strip().replace('_', ' ').lower()\n",
        "    return (word or '').strip().lower()   # （假绿检验：不归一化）\n",
        'physical_entity',
    ),
    (
        'D 缺库也报 available=true —— 界面显示「可用」而一条义项都取不到',
        'oewn',
        "    if not os.path.exists(p):\n        return None, None, 'db-missing'\n",
        "    if not os.path.exists(p):\n        return None, None, 'db-broken'   # （假绿检验）\n",
        '缺库应 available=False',
    ),
    (
        'E 模板删掉「不做对齐」—— 用户会以为两块义项是一一对应的',
        'html',
        '按词性并列、<b>不做对齐</b>',
        '按词性并列、<b>（假绿检验：删掉这句）</b>',
        # ⚠ 期望串不能写 '不做对齐'：模板里 840 行注释也有这句，
        # 且 check() 的失败文案本身含该词 → 改坏后「命中」为真而退出码为 0（V11.41 踩过）。
        # 只认失败时才出现的串。
        'index.html 缺',
    ),
    (
        'F 前端把词性中文写死 —— 与 pos_norm 两套表各走各的（规则 17）',
        'wmod',
        "        var label = s.pos_label || s.pos || '';\n",
        "        var label = '名词';   // （假绿检验：前端自存词性中文）\n",
        '前端不许出现词性中文',
    ),
    (
        'G 列表 key 改用 offset 思路（把 sense_key 换成 off）—— 诱导别人拿它当跨源 ID',
        'wmod',
        "        return (s && s.sense_key) || '';\n",
        "        return String((s && s.off) || '');   // （假绿检验）\n",
        '列表 key 必须用 sense_key',
    ),
    (
        'H 【反向约束】守卫自己的判据放水成恒空 —— 六类坏行都会漏，自检必须抓住',
        'guard',
        "    out = []\n"
        "    q = lambda sql: one(conn, sql)\n",
        "    out = []\n"
        "    return out   # （假绿检验：判据恒空）\n"
        "    q = lambda sql: one(conn, sql)\n",
        '判据漏掉了',
    ),
    # ---------------- 数据侧 ----------------
    (
        'I 【数据侧】lemma 没归一化（physical_entity 没换成空格）—— 43% 词形查不到的真形状',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'oewn.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_oewn_lemma.db')   # （假绿检验）\n",
        # §2 实际报的是这条（'违反不变量' 是 check_wordfreq 的措辞，本守卫没有这个串）
        '不许有下划线',
    ),
    (
        'J 【数据侧】sense.ss_type 写成数字 —— 两套编码混用，词性会静默变空',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'oewn.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_oewn_ss.db')   # （假绿检验）\n",
        '同一套',
    ),
    (
        'K 【数据侧】domain_kinds 的 key 写成 ;c 符号 —— 查询层取不到中文标签',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'oewn.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_oewn_kinds.db')   # （假绿检验）\n",
        'domain_kinds',
    ),
    (
        'L 【数据侧】删掉 cosy 的一个卫星义项 —— 「义项序号 1 有三个」这条必须察觉',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'oewn.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_oewn_sense.db')   # （假绿检验）\n",
        'cosy',
    ),
]


def main():
    make_bad_dbs()
    try:
        rc = run_checks(CHECKS, MY_FILES, 'V11.40 词网义项', runner=run_all,
                        red_marker='失败')
    finally:
        drop_bad_dbs()
    return rc


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
