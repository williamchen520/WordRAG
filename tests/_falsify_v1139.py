# -*- coding: utf-8 -*-
"""V11.39 假绿检验：把「当代词频」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
词频错了不会崩、不会抛异常 —— 只是把顺序排得看起来很合理：
  · 把「查不到」存成 0 → 下一个读它的人以为「极罕见」（词表里最低是 1.01，没有 0）；
  · 把 Zipf 塞进 1961 年 Brown 的 `count` → 两种单位混成一个「词频」；
  · 档位阈值前后端各写一份 → 界面说「常见」而排序按「罕见」在走；
  · 排序键漏掉 zipf → 一切照常，只是顺序退回了 V11.18 的老口径。
这些在界面上一个都不会红。

三套改坏方式（缺一不可）
------------------------
· 代码侧（fam / zq / html / fmod）：改实现，看守卫的契约断言会不会红；
· 数据侧（I / J / K / L）：**改库**，看全库不变量与 meta 读取会不会红 —— 专门证明
  守卫是**独立复算**的，且阈值真的来自 `meta` 而不是代码里的常量；
· 反向约束（H）：改坏的不是被测代码，而是**守卫自己的判据函数**
  （`bad_rows` 放水成 `return []`）—— 守卫不许「空转还判绿」。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。
它会把源码归一成 LF 再比对，所以这里不用管 CRLF。

用法：python tests/_falsify_v1139.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, run_checks  # noqa: E402

MY_FILES = {
    'fam': ROOT + '/web_service/word_family.py',
    'zq': ROOT + '/web_service/zipf.py',
    'fmod': ROOT + '/frontend/vue_latest/js/family-module.js',
    'html': ROOT + '/frontend/vue_latest/index.html',
    'guard': ROOT + '/tests/check_wordfreq.py',
}

DB = ROOT + '/data/wordfreq.db'
BAD_ZERO = ROOT + '/data/_bad_zipf_zero.db'      # 塞 zipf=0 的行
BAD_CASE = ROOT + '/data/_bad_zipf_case.db'      # 塞大写 / 带连字符的词形
BAD_META = ROOT + '/data/_bad_zipf_meta.db'      # meta.kept 与行数对不上
BAD_BAND = ROOT + '/data/_bad_zipf_band.db'      # 档位与 meta 阈值不一致


def make_bad_dbs():
    """造坏库（跑完就删）。理由同 V11.37：不拿真库做实验。"""
    for p in (BAD_ZERO, BAD_CASE, BAD_META, BAD_BAND):
        if os.path.exists(p):
            os.remove(p)
        shutil.copyfile(DB, p)

    # I：把「查不到」当成「极罕见」存成 0 —— 真实错法的形状
    conn = sqlite3.connect(BAD_ZERO)
    conn.execute("INSERT INTO word_zipf VALUES ('zzznotaword', 0.0, 'very-rare')")
    conn.commit()
    conn.close()

    # J：过滤顺序反了（先取值后过滤）→ 大写与带连字符的词混进来
    conn = sqlite3.connect(BAD_CASE)
    conn.execute("INSERT INTO word_zipf VALUES ('Abacus', 2.65, 'rare')")
    conn.execute("INSERT INTO word_zipf VALUES ('e-mail', 4.61, 'common')")
    conn.commit()
    conn.close()

    # K：meta.kept 与真实行数对不上（构建时最容易犯的「清单手抄第二份」）
    conn = sqlite3.connect(BAD_META)
    n = conn.execute("UPDATE meta SET value='289024' WHERE key='kept'").rowcount
    conn.commit()
    conn.close()
    assert n == 1, '数据侧夹具没造出来：kept 改到 %d 行' % n

    # L：档位与阈值不一致（阈值两份实现时的真实症状）
    conn = sqlite3.connect(BAD_BAND)
    n2 = conn.execute("UPDATE word_zipf SET band='very-common' WHERE word='abacus'").rowcount
    conn.commit()
    conn.close()
    assert n2 == 1, '数据侧夹具没造出来：abacus 的档位改到 %d 行' % n2


def drop_bad_dbs():
    for p in (BAD_ZERO, BAD_CASE, BAD_META, BAD_BAND):
        if os.path.exists(p):
            os.remove(p)


def run_all():
    """两套都跑：守卫管库/接口/契约，无头管前端 computed 的真行为。"""
    codes, outs = [], []
    for cmd in ([PY, 'tests/check_wordfreq.py'],
                ['node', 'tests/verify_frontend_headless.js']):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        codes.append(r.returncode)
        outs.append((r.stdout or '') + '\n' + (r.stderr or ''))
    return (0 if all(c == 0 for c in codes) else 1), '\n'.join(outs)


CHECKS = [
    # ---------------- 代码侧 ----------------
    (
        'A 排序键漏掉 zipf —— 一切照常，只是顺序退回 1961 年口径（这正是要防的静默退化）',
        'fam',
        "    return (-zipf, -freq, -senses, -len(shared_stems), len(cand), cand)\n",
        "    return (-freq, -senses, -len(shared_stems), len(cand), cand)   # （假绿检验）\n",
        '成员必须按 zipf 降序',
    ),
    (
        'B 查不到时给 0.0 —— 「没有这个词」被读成「极罕见」',
        'zq',
        "        out['reason'] = 'not-found'\n        return out\n",
        "        out['reason'] = 'not-found'\n"
        "        out['zipf'] = 0.0   # （假绿检验：用 0 冒充）\n"
        "        return out\n",
        '查不到时 zipf 必须是 None',
    ),
    (
        'C 档位算法忽略阈值 —— 全库都算成最高档（阈值形同虚设）',
        'zq',
        "    for edge, code, label in table:\n        if zipf >= edge:\n            return code, label\n",
        "    for edge, code, label in table:\n        return code, label   # （假绿检验）\n",
        '的档位与 reason 都应是正常',
    ),
    (
        'D 排序说明硬写成「只用当代词频」—— 缺库时界面还在说当代口径',
        'fam',
        "        code, text = 'corpus-freq', '1961 语料词频 → 义项数（当代词频库未构建）'\n",
        "        code, text = 'corpus-freq', '当代词频 → 义项数'   # （假绿检验）\n",
        '缺库时排序说明必须改成「1961 语料词频」',
    ),
    (
        'E 缺库也报 available=true —— 界面显示「可用」而一条 zipf 都取不到',
        'zq',
        "    if not os.path.exists(p):\n        return None, None, 'db-missing'\n",
        "    if not os.path.exists(p):\n        return None, None, 'db-broken'   # （假绿检验）\n",
        '缺库时 get_word 应 available=False',
    ),
    (
        'F 前端把档位中文写死 —— 文案与库里的阈值会各走各的（规则 17）',
        'fmod',
        "    var familyZipfBand = function(m) {\n        return (m && m.zipf_band_label) || '';\n    };\n",
        "    var familyZipfBand = function(m) {\n"
        "        return '极常见';   // （假绿检验：前端自存档位文案）\n"
        "    };\n",
        '模块里不许出现档位中文',
    ),
    (
        'G 模板删掉「只用来排序，不相加」—— 用户会把两套口径当成一个「词频」',
        'html',
        '只用来排序，不相加',
        '（假绿检验：删掉这句）',
        '两套词频口径不同',
    ),
    (
        'H 【反向约束】守卫自己的判据放水成恒空 —— 四类坏行都会漏，自检必须抓住',
        'guard',
        "    out = []\n"
        "    for w, z, b in conn.execute('SELECT word, zipf, band FROM word_zipf'):\n",
        "    out = []\n"
        "    return out   # （假绿检验：判据恒空）\n"
        "    for w, z, b in conn.execute('SELECT word, zipf, band FROM word_zipf'):\n",
        '判据漏掉了',
    ),
    # ---------------- 数据侧 ----------------
    (
        # ⚠ 改 `build_wordfreq.py` **不会**让守卫红（守卫读的是已建好的库）——
        # V11.37 / V11.38 都踩过这个坑。所以走数据侧。
        'I 【数据侧】库里多一行 zipf=0 —— 「查不到」被存成「极罕见」',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'wordfreq.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_zipf_zero.db')   # （假绿检验）\n",
        '违反不变量',
    ),
    (
        'J 【数据侧】混进大写 / 带连字符的词形 —— 过滤顺序反了的真实症状',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'wordfreq.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_zipf_case.db')   # （假绿检验）\n",
        '违反不变量',
    ),
    (
        'K 【数据侧】meta.kept 与行数对不上 —— 清单手抄第二份的经典事故',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'wordfreq.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_zipf_meta.db')   # （假绿检验）\n",
        '与真实行数',
    ),
    (
        'L 【数据侧】档位与 meta 阈值不一致 —— 阈值两份实现的真实症状',
        'guard',
        "DB = os.path.join(ROOT, 'data', 'wordfreq.db')\n",
        "DB = os.path.join(ROOT, 'data', '_bad_zipf_band.db')   # （假绿检验）\n",
        '违反不变量',
    ),
]


def main():
    make_bad_dbs()
    try:
        rc = run_checks(CHECKS, MY_FILES, 'V11.39 当代词频', runner=run_all,
                        red_marker='失败')
    finally:
        drop_bad_dbs()
    return rc


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
