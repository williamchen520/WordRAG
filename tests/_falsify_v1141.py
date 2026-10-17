# -*- coding: utf-8 -*-
"""V11.41 假绿检验：把「美式读音」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
转写错了不会崩、不会抛异常 —— 只是**显示一个像模像样的错音标**：
  · 重音贴元音（`/dˈɪkʃənˌɛri/`）而不是音节首（`/ˈdɪkʃəˌnɛɹi/`）→ 用户看不出来，但 IPA 是错的；
  · `AH0 / ER0` 不降级（`/ʌˈbaʊt/`）→ 弱读音节全错，界面上照样好看；
  · 未知音素静默跳过 → **吐出半截音标**（比没有更糟：用户以为它缺了个音）；
  · 多读音按下标 `slice(1)` 猜 → `read` 的第二套能出来，但缺 `variant` 时会把首读音
    重复算成「另一种读法」；
  · 缺库也报 available=true → 界面显示「可用」而一个音标都取不到。
这些在界面上一个都不会红。

三套改坏方式（缺一不可）
------------------------
· 代码侧（pron / wmod / html）：改实现，看守卫的契约断言与无头会不会红；
· 数据侧（I / J / K / L）：**改库**，看全库不变量与 meta 对账会不会红 ——
  专门证明守卫是**独立复算**的（它自己 sqlite3 查库、自己数 token，不调 `ipa_of()` 验证自己）；
· 反向约束（H）：改坏的不是被测代码，而是**守卫自己的判据**（未知音素那条例外变成跳过）——
  守卫必须自己抓住「判据不再是判据」。

⚠ 一条经验写在这里：改 `data_processing/build_cmudict.py` **不会**让守卫红
（守卫读的是已建好的库）。V11.37 / V11.38 / V11.39 / V11.40 都踩过这个坑，所以数据侧一律直接改库。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。
它会把源码归一成 LF 再比对，所以这里不用管 CRLF。

用法：python tests/_falsify_v1141.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, run_checks  # noqa: E402

MY_FILES = {
    'pron': ROOT + '/web_service/us_pron.py',
    'wmod': ROOT + '/frontend/vue_latest/js/uspron-module.js',
    'html': ROOT + '/frontend/vue_latest/index.html',
    'guard': ROOT + '/tests/check_cmudict.py',
}

DB = ROOT + '/data/cmudict.db'
BAD_COMMENT = ROOT + '/data/_bad_cmu_comment.db'   # 音素里混进 `#` 注释词
BAD_GAP = ROOT + '/data/_bad_cmu_gap.db'           # 变体编号跳号
BAD_PHONES = ROOT + '/data/_bad_cmu_phones.db'     # phones 列与实际不符
BAD_META = ROOT + '/data/_bad_cmu_meta.db'         # meta.dual_primary 对不上


def make_bad_dbs():
    """造坏库（跑完就删）。理由同前几版：不拿真库做实验。"""
    for p in (BAD_COMMENT, BAD_GAP, BAD_PHONES, BAD_META):
        if os.path.exists(p):
            os.remove(p)
        shutil.copyfile(DB, p)

    # I：把 `FRENCH` 拼进音素 —— 这正是「行内 `#` 注释没剥干净」的形状
    conn = sqlite3.connect(BAD_COMMENT)
    n1 = conn.execute("UPDATE pron SET arpabet = arpabet || ' FRENCH' "
                      "WHERE word = 'dictionary' AND variant = 0").rowcount
    conn.commit()
    conn.close()
    assert n1 == 1, '数据侧夹具没造出来：注释词拼进去 %d 行' % n1

    # J：变体编号从 0 跳到 5 —— 「同一个词有 6 套读音、中间 5 套丢了」
    conn = sqlite3.connect(BAD_GAP)
    n2 = conn.execute("UPDATE pron SET variant = 5 "
                      "WHERE word = 'dictionary' AND variant = 0").rowcount
    conn.commit()
    conn.close()
    assert n2 == 1, '数据侧夹具没造出来：变体跳号 %d 行' % n2

    # K：phones 列写成假值 —— 守卫必须自己数空格复算
    conn = sqlite3.connect(BAD_PHONES)
    n3 = conn.execute("UPDATE pron SET phones = 99 "
                      "WHERE word = 'dictionary' AND variant = 0").rowcount
    conn.commit()
    conn.close()
    assert n3 == 1, '数据侧夹具没造出来：phones 改到 %d 行' % n3

    # L：meta.dual_primary 写成假数 —— 守卫必须自己数 token 复算
    conn = sqlite3.connect(BAD_META)
    n4 = conn.execute("UPDATE meta SET value = '999' WHERE key = 'dual_primary'").rowcount
    conn.commit()
    conn.close()
    assert n4 == 1, '数据侧夹具没造出来：dual_primary 改到 %d 行' % n4


def drop_bad_dbs():
    for p in (BAD_COMMENT, BAD_GAP, BAD_PHONES, BAD_META):
        if os.path.exists(p):
            os.remove(p)


def run_all():
    """守卫管库/接口/契约；无头管前端模板与 computed 的真行为。"""
    codes, outs = [], []
    for cmd in ([PY, 'tests/check_cmudict.py'],
                ['node', 'tests/verify_frontend_headless.js']):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        codes.append(r.returncode)
        outs.append((r.stdout or '') + '\n' + (r.stderr or ''))
    return (0 if all(c == 0 for c in codes) else 1), '\n'.join(outs)


CHECKS = [
    # ---------------- 代码侧 ----------------
    (
        'A 重音贴元音而不是音节首 —— /dˈɪkʃənˌɛri/ 看起来像模像样，但 IPA 是错的',
        'pron',
        "        onset = i\n"
        "        for k in range(i - run_start, 0, -1):\n"
        "            if tuple(p[0] for p in seq[i - k:i]) in ONSETS:\n"
        "                onset = i - k\n"
        "                break\n",
        "        onset = i   # （假绿检验：不找音节首，重音一律贴元音）\n",
        'dictionary 的 IPA',
    ),
    (
        'B AH0 / ER0 不降级 —— 弱读音节全错（/ʌˈbaʊt/ 而不是 /əˈbaʊt/）',
        'pron',
        "            out.append(sym if (stress != '0' or not reduced) else reduced)\n",
        "            out.append(sym)   # （假绿检验：弱读不降级）\n",
        'about 的 IPA',
    ),
    (
        'C 缺库也报 available=true —— 界面显示「可用」而一个音标都取不到',
        'pron',
        "    if not os.path.exists(p):\n        return _empty(w, 'db-missing')\n",
        "    if not os.path.exists(p):\n"
        "        return _empty(w, 'db-missing', available=True)   # （假绿检验）\n",
        '缺库应 available=False',
    ),
    (
        'D 未知音素静默跳过 —— 会吐出**半截音标**（比没有更糟：用户以为只是少个音）',
        'pron',
        "        else:\n            raise ValueError('unknown ARPAbet token: %r' % (t,))\n",
        "        else:\n            continue   # （假绿检验：未知音素静默跳过）\n",
        'ipa_of 遇到未知音素必须抛 ValueError',
    ),
    (
        'E 不改弯引号 —— 手机键盘打的 don’t 直接查不到（界面只说「CMUdict 没这个词」）',
        'pron',
        "    return w.replace('\\u2019', \"'\").replace('\\u02bc', \"'\")\n",
        "    return w   # （假绿检验：不处理弯引号）\n",
        '弯引号',
    ),
    (
        'F 多读音按下标 slice(1) 猜 —— 缺 variant 时会把首读音重复算成「另一种读法」',
        'wmod',
        "        return lst.filter(function(r) { return r && r.variant > 0 && r.ipa; });\n",
        "        return lst.slice(1);   // （假绿检验：按下标猜）\n",
        '多读音必须过滤',
    ),
    (
        'G 模板用 count 代替 others —— 「另有 N 种读法」的 N 变成总数（把首读音也算进去）',
        'html',
        '                                    <span v-if="usPronOthers.length" class="uspron-alt">\n'
        '                                        另有 <b>{{ usPronOthers.length }}</b> 种读法\n',
        '                                    <span v-if="usPronCount > 1" class="uspron-alt">\n'
        '                                        另有 <b>{{ usPronCount }}</b> 种读法\n',
        'index.html 缺',
    ),
    (
        'H 【反向约束】守卫的「剥注释」被放水成返回空串 —— 扫描恒绿，判据空转',
        'guard',
        "    src = re.sub(r'/\\*.*?\\*/', '', src, flags=re.S)\n",
        "    return ''   # （假绿检验：判据空转，扫空串必然 0 泄漏）\n",
        '判据空转',
    ),
    # ---------------- 数据侧 ----------------
    (
        'I 【数据侧】音素里混进 `#` 注释词 FRENCH —— 行内注释没剥干净的形状',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'cmudict.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_cmu_comment.db')   # （假绿检验）\n",
        '注释词',
    ),
    (
        'J 【数据侧】变体编号从 0 跳到 5 —— 「同一个词 6 套读音、中间 5 套丢了」',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'cmudict.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_cmu_gap.db')   # （假绿检验）\n",
        '变体编号',
    ),
    (
        'K 【数据侧】phones 列写成假值 —— 守卫必须自己数空格复算',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'cmudict.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_cmu_phones.db')   # （假绿检验）\n",
        'phones',
    ),
    (
        'L 【数据侧】meta.dual_primary 写成 999 —— 守卫必须自己数 token 复算',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'cmudict.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_cmu_meta.db')   # （假绿检验）\n",
        'dual_primary',
    ),
]


def main():
    make_bad_dbs()
    try:
        rc = run_checks(CHECKS, MY_FILES, 'V11.41 美式读音', runner=run_all,
                        red_marker='失败')
    finally:
        drop_bad_dbs()
    return rc


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
