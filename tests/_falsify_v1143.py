# -*- coding: utf-8 -*-
"""V11.43 假绿检验：把「词族换 OANC 词频」+「删单字母行」的判据逐个改坏，确认断言**真的会红**。

这一版的两处改动都是**安静的失败**
--------------------------------
· 词频语料从 Brown 换成 Brown+OANC，退回「只有 Brown」时**词族顺序看起来仍然合理**
  （Zipf 还是第一信号，语料频次只是次级判据）—— 只有数字会变小（21,569 / `the` 62,713）；
· 单字母行删掉之后，库里干净得看不出少过东西 —— 判据若只钉「上界 12,000」，
  清洗规则整个失效它照样判绿（V11.42 就是这么留的口子）。

用例怎么分组
------------
· A     ：改前端（把 1961 写回徽标文案）—— 守卫读源码，必须红；
· D / E ：数据侧 —— 直接改库（源码一行不动），证明守卫是**独立查库**的：
          D 把删掉的单字母行塞回去 / E 把 word_freq 换成旧 Brown 口径；
· B / C ：**反向约束** —— 改坏的不是被测代码，是**守卫自己的判据**（放宽成恒真），
          此时对应的那条**具体断言消息必须消失** —— 这才证明「红」来自那条判据本身，
          而不是被别的连带失败顶红的。

⚠ 反向约束为什么按「消息消失」判、不按「整体变绿」判：
  往库里塞行会同时踩到 meta 行数对账等其它不变量，整体必然还是红的；
  只有盯住**那一条自己的消息**才能证明这条判据没空转（规则 31.6）。

⚠ 改 `web_service/word_family.py`、`data_processing/clean_*.py` **不会**让守卫红
  （守卫读的是已建好的库），所以数据侧一律直接改库 —— 与 V11.42 同一条经验。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。

用法：python tests/_falsify_v1143.py
"""
import os
import shutil
import signal
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, md5, run_checks  # noqa: E402

MY_FILES = {
    'fam': ROOT + '/frontend/vue_latest/js/family-module.js',
    'guard_col': ROOT + '/tests/check_collocations.py',
    'guard_wf': ROOT + '/tests/check_wordfreq.py',
}

DB_COL = ROOT + '/data/collocations.db'
DB_FAM = ROOT + '/data/word_family.db'
BAD_COL = ROOT + '/data/_bad_v1143_collocations.db'
BAD_FAM = ROOT + '/data/_bad_v1143_family.db'

# 旧 Brown 口径的规模（V11.42 及以前）：21,569 个词 / `the` 62,713
BROWN_TOP = [('the', 62713), ('of', 36080), ('and', 27915), ('to', 25732),
             ('in', 19536), ('that', 10237), ('is', 10011), ('was', 9777)]
BROWN_ROWS = 21569


# ---------------------------------------------------------------- runner

def _run(script):
    r = subprocess.run([PY, script], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def run_guard_col():
    return _run('tests/check_collocations.py')


def run_guard_wf():
    return _run('tests/check_wordfreq.py')


def _with_bad_db(bad, db, fn):
    """把真库临时换成坏库跑一次，再还原（真库路径是守卫写死的，只能换文件）。"""
    backup = db + '.tmpkeep'
    if os.path.exists(backup):
        os.remove(backup)
    shutil.move(db, backup)
    shutil.copyfile(bad, db)
    try:
        return fn()
    finally:
        os.remove(db)
        shutil.move(backup, db)


# ---------------------------------------------------------------- 造坏库

def make_bad_collocations():
    """把 V11.43 删掉的单字母行**塞回去**（只塞 colloc 侧，形态照 V11.42 残留的原样）。"""
    if os.path.exists(BAD_COL):
        os.remove(BAD_COL)
    shutil.copyfile(DB_COL, BAD_COL)
    con = sqlite3.connect(BAD_COL)
    for w, s, c, n, p in (('cells', 'L', 't', 727, 'nn'),
                          ('take', 'R', 'p', 521, 'np')):
        con.execute('INSERT OR REPLACE INTO collocations '
                    '(word, side, colloc, count, pmi, pos, colloc_freq) '
                    'VALUES (?, ?, ?, ?, 3.0, ?, ?)', (w, s, c, n, p, n))
    con.commit()
    con.close()


def make_bad_family():
    """把 word_freq 换成旧 Brown 口径：21,569 个词、`the` 62,713。"""
    if os.path.exists(BAD_FAM):
        os.remove(BAD_FAM)
    shutil.copyfile(DB_FAM, BAD_FAM)
    con = sqlite3.connect(BAD_FAM)
    con.execute('DELETE FROM word_freq')
    con.executemany('INSERT INTO word_freq (word, freq) VALUES (?, ?)', BROWN_TOP)
    # 补齐到旧口径的 21,569 行 —— 只造规模不造内容：守卫判的是规模与 `the` 的量级
    con.executemany('INSERT INTO word_freq (word, freq) VALUES (?, ?)',
                    [('brownword%d' % i, (i % 90) + 2)
                     for i in range(BROWN_ROWS - len(BROWN_TOP))])
    con.commit()
    con.close()


# ---------------------------------------------------------------- 数据侧

def data_side(label, bad, db, guard, marker):
    """换库 → 跑守卫 → 还原。必须**报红且命中指定消息**。"""
    code, out = _with_bad_db(bad, db, lambda: guard())
    hit = code != 0 and marker in out
    print('  %s %s' % ('HIT ' if hit else 'MISS', label))
    print('       退出码=%d 命中「%s」=%s' % (code, marker, marker in out))
    if not hit:
        for line in out.splitlines():
            if '失败' in line or 'FAIL' in line:
                print('       → ' + line.strip())
    return 0 if hit else 1


def reverse_side(label, target, old, new, bad, db, guard, marker):
    """反向约束：把守卫的判据**放宽成恒真**，同一份坏库里那条**具体消息必须消失**。

    改坏之后消息还在 = 红的是别处，这条判据本来就是空转的。
    """
    path = MY_FILES[target]
    original = open(path, 'rb').read()
    before = md5(path)
    text = original.decode('utf-8')
    if old not in text:
        print('  MISS %s（要改坏的片段不在源码里：脚本过时，未改动任何文件）' % label)
        return 1
    with open(path, 'wb') as f:
        f.write(text.replace(old, new, 1).encode('utf-8'))
    try:
        code, out = _with_bad_db(bad, db, lambda: guard())
    finally:
        with open(path, 'wb') as f:
            f.write(original)
        after = md5(path)
        if before != after:
            print('       **还原 md5 不一致**')
            return 1
    gone = marker not in out
    print('  %s %s' % ('HIT ' if gone else 'MISS', label))
    print('       判据放宽后「%s」%s（退出码 %d）'
          % (marker, '不再出现 → 原来确实是它抓的' if gone else '照样出现 → 判据空转',
             code))
    return 0 if gone else 1


# ---------------------------------------------------------------- main

def main():
    print('=' * 74)
    print('V11.43 假绿检验（词族换 OANC 词频 / 删单字母行）')
    print('=' * 74)

    def _cleanup(signum, frame):
        for p in (BAD_COL, BAD_FAM, DB_COL + '.tmpkeep', DB_FAM + '.tmpkeep'):
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        sys.stderr.write('\n[假绿检验] 收到信号 %s，已清临时文件后退出。\n' % signum)
        os._exit(2)

    for name in ('SIGTERM', 'SIGINT', 'SIGBREAK'):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, _cleanup)
            except (ValueError, OSError):
                pass

    make_bad_collocations()
    make_bad_family()
    total = 0

    # -------- 基线：干净库必须是绿的 --------
    print('\n⓪ 基线（干净库）')
    for name, fn in (('check_collocations', run_guard_col),
                     ('check_wordfreq', run_guard_wf)):
        code, _out = fn()
        ok = code == 0
        print('  %s %s 干净库应为绿（退出码 %d）' % ('OK  ' if ok else '!!  ', name, code))
        if not ok:
            total += 1
    if total:
        print('\n!! 基线就是红的，后面的判定没有意义')
        return 1

    # -------- A：改前端（守卫读源码） --------
    checks = [
        ('A 把 1961 写回词频徽标的 tooltip（语料换了、文案没换）',
         'fam',
         "        return '书面语料（Brown + OANC，约 1,060 万词）里出现 '",
         "        return '1961 年 Brown 语料（100 万词）出现 '",
         '里还在说 1961'),
    ]
    print('\n① 前端契约（driver = check_wordfreq §6）')
    total += run_checks(checks, MY_FILES, '前端契约', runner=run_guard_wf,
                        red_marker='失败')

    # -------- D / E：数据侧 --------
    print('\n② 数据侧（只换库，源码一行不动）')
    total += data_side('D 坏搭配库（塞回单字母行）→ 守卫必须红',
                       BAD_COL, DB_COL, run_guard_col, '单字母搭配词还剩')
    total += data_side('E 坏词族库（word_freq 退回旧 Brown 口径）→ 守卫必须红',
                       BAD_FAM, DB_FAM, run_guard_wf, 'word_freq 只有')

    # -------- B / C：反向约束 --------
    print('\n③ 反向约束（改坏守卫自己的判据 → 那条消息必须消失）')
    total += reverse_side(
        'B 把 col 守卫的「单字母 == 0」放宽成「>= 0」',
        'guard_col',
        "    check(single_rows == 0,\n"
        "          '单字母搭配词还剩 %d 行 —— 应已按名单删干净' % single_rows)",
        "    check(single_rows >= 0,\n"
        "          '单字母搭配词还剩 %d 行 —— 应已按名单删干净' % single_rows)",
        BAD_COL, DB_COL, run_guard_col, '单字母搭配词还剩')
    total += reverse_side(
        'C 把 wf 守卫的「n_freq > 60000」放宽成「> 0」',
        'guard_wf',
        "            check(n_freq > 60000,",
        "            check(n_freq > 0,",
        BAD_FAM, DB_FAM, run_guard_wf, 'word_freq 只有')

    for p in (BAD_COL, BAD_FAM):
        if os.path.exists(p):
            os.remove(p)

    print('\n' + '=' * 74)
    print('%s（若进程中途被杀，检查 data/_bad_v1143_*.db 与 *.tmpkeep 是否残留）'
          % ('全部 HIT' if total == 0 else '有 %d 项 MISS' % total))
    return total


if __name__ == '__main__':
    sys.exit(0 if main() == 0 else 1)
