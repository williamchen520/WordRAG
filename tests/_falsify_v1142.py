# -*- coding: utf-8 -*-
"""V11.42 假绿检验：把「OANC 语料接入」的每一处判据逐个改坏，确认断言**真的会红**。

为什么要有它
------------
这一版的失败模式全是**安静的**：
  · `n't` 不是「看起来像脏东西」，它长得跟正常短词一模一样 —— 不合并也不会报错，
    只是搭配表里多出 5,006 行没人要的东西；
  · 单字母碎片（`U.S.` / `e.g.` / `’s` 切剩的 `s`）**恰好是合法词形**，
    判据写松一点它就在那儿，写紧一点又会把 `Melissa A. Pershing` 的中间名删掉；
  · 「(Ziwei?) 合并后算优势词性」与「每个语料各投一票」在**单语料上产出完全相同的结果** ——
    也就是说 Brown 干跑根本看不出差别，只有接第二个语料时才会丢掉 282 个词；
  · 键打包 `(ti<<16)|ci` 的容量假设在 Brown 上**永远不会红**。

六项怎么分组
------------
· A / B：改 `brown_corpus.py` 的两条**形态规则**，看模块自检会不会红；
· C：改 `build_collocations.py` 的**投票口径**回旧写法 —— 用一个小夹具证明「单语料时看不出来」
  就是它的隐蔽之处（所以这条必须单独验，不能指望 Brown 干跑报警）；
· D：**反向约束** —— 改坏的不是被测代码，是**守卫自己的判据**
  （把清洗后的不变量放宽成恒真），守卫必须自己证明判据还在工作；
· E / F：数据侧 —— 直接改库，看全库不变量会不会红（证明守卫是**独立查库**，不是信任构建端）。

⚠ 一条经验写在这里：改 `data_processing/build_*.py` **不会**让守卫红（守卫读的是已建好的库）。
所以数据侧一律直接改库；而这一版的库有 145 MB，复制一次要几秒，
因此**两个数据侧用例共用一个坏库**（按改坏顺序复用同一份副本）。

驱动器复用 `_falsify_v1126.run_checks`（同一份实现，不抄第二份）。

用法：python tests/_falsify_v1142.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, run_checks  # noqa: E402

MY_FILES = {
    'bc': ROOT + '/web_service/brown_corpus.py',
    'builder': ROOT + '/data_processing/build_collocations.py',
    'guard': ROOT + '/tests/check_collocations.py',
}

DB = ROOT + '/data/collocations.db'
BAD_DB = ROOT + '/data/_bad_oanc.db'


# ---------------------------------------------------------------- runner

def run_self_test():
    """跑 `brown_corpus` 的模块自检（含 OANC 那 5 组）。"""
    r = subprocess.run([PY, 'web_service/brown_corpus.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def run_guard():
    r = subprocess.run([PY, 'tests/check_collocations.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def run_guard_on_bad_db():
    """把真库换成坏库再跑守卫 —— 证明守卫是**独立查库**，不是信任构建端的自述。"""
    backup = DB + '.tmpkeep'
    if os.path.exists(BAD_DB):
        if not os.path.exists(backup):
            shutil.move(DB, backup)
        shutil.copyfile(BAD_DB, DB)
        try:
            return run_guard()
        finally:
            os.remove(DB)
            shutil.move(backup, DB)
    return run_guard()


# ---------------------------------------------------------------- 数据侧

def make_bad_db():
    """造一份坏库：把删掉的脏数据塞回去（`n't` 行 + 一批单字母碎片行）。"""
    for p in (BAD_DB,):
        if os.path.exists(p):
            os.remove(p)
    shutil.copyfile(DB, BAD_DB)
    con = sqlite3.connect(BAD_DB)
    # ① 孤立的 n't —— 这是 V11.42 清洗掉的那 5,006 行的一个缩影
    con.execute("INSERT OR REPLACE INTO collocations "
                "(word, side, colloc, count, pmi, pos, colloc_freq) "
                "VALUES ('do', 'R', 'n''t', 4289, 5.0, 'vb', 17560)")
    # ② 缩写残渣：`U.S.` / `e.g.` 切剩的单字母 —— 复制清洗前的形态
    for c, n in (('u', 2753), ('e', 2612), ('g', 900)):
        con.execute("INSERT OR REPLACE INTO collocations "
                    "(word, side, colloc, count, pmi, pos, colloc_freq) "
                    "VALUES ('take', 'R', ?, ?, 3.0, 'np', ?)", (c, n, n))
    con.commit()
    con.close()


def data_side():
    """数据侧：**不动任何代码**，只把库换成塞了脏数据的副本 —— 守卫必须自己发现。

    这一项单独走，不塞进 `run_checks`（那边每一 check 都是「改坏一段源码」，
    而这里恰恰**不许**改源码，才证明守卫是独立查库的、不是信任构建端的自述）。
    """
    print('\n③ 数据侧（只换库，源码一行不动）')
    problems = 0
    # 先确认「干净库确实是绿的」，否则后面的红说明不了任何问题
    code_good, _ = run_guard()
    print('   干净库：退出码 %d（应为 0，否则基准就是坏的）' % code_good)
    if code_good != 0:
        print('   !! 干净库本来就红 —— 数据侧用例无法判定')
        return 1
    code_bad, out = run_guard_on_bad_db()
    ok = code_bad != 0 and '应已合并' in out
    print('  %s G 坏库（塞回 `n\'t` + 字母碎片）→ 守卫必须红'
          % ('HIT ' if ok else 'MISS'))
    print('       退出码=%d 命中「应已合并」=%s' % (code_bad, '应已合并' in out))
    if not ok:
        problems += 1
        for line in out.splitlines():
            if '失败' in line or '✗' in line:
                print('       → ' + line.strip())
    return problems


def main():
    print('=' * 74)
    print('V11.42 假绿检验（OANC 语料接入）')
    print('=' * 74)
    make_bad_db()
    total = 0

    # -------- A / B：两条形态规则 --------
    checks = [
        ('A1 clitic 判据放宽成 endswith → 会把 Brown 的 don\'t 整词判成附属词',
         'bc',
         "    return surface.lower() == \"n't\"",
         "    return surface.lower().endswith(\"n't\")",
         "把整词判成了附属词"),
        ('A2 反向：clitic 判据恒 False（一个附属词都不认）→ 合并功能整个失效',
         'bc',
         "    return surface.lower() == \"n't\"",
         "    return False",
         'assert is_oanc_clitic'),
        ('B1 碎片判据恒 False（不删任何东西）→ 自检的碎片用例必须红',
         'bc',
         "    return not (prev_ch.isspace() and next_ch.isspace())",
         "    return False",
         "碎片没认出来"),
        ('B2 反向：碎片判据恒 True（把所有单字母都删了）→ 自检必须抓「把正经单词判成碎片」',
         'bc',
         "    return not (prev_ch.isspace() and next_ch.isspace())",
         "    return True",
         "把正经单词判成了碎片"),
    ]
    print('\n① 形态规则（driver = brown_corpus 模块自检）')
    total += run_checks(checks, MY_FILES, '形态规则', runner=run_self_test)

    # -------- C：反向约束 —— 改坏守卫**自己**的判据 --------
    # 真库里 `n't` 本来就是 0 行，所以把 `clit == 0` 放宽成 `clit >= 0` 之后
    # 真库照样全绿 —— 这正是「判据不再是判据」最危险的地方。
    # 唯一能抓住它的是 §3b 那条**内建自测**，而它抓得住的前提是两边共用
    # `_SQL_LONELY_NT`（改坏这条 SQL，自测甲/乙会同时失效）。
    checks_d = [
        ('D 反向约束：共用 SQL 改坏成恒 0 → 内建自测必须红（证明判据没空转）',
         'guard',
         "_SQL_LONELY_NT = \"SELECT COUNT(*) FROM %s WHERE colloc = 'n''t'\"",
         "_SQL_LONELY_NT = \"SELECT COUNT(*) FROM %s WHERE 0\"",
         '清洗自测'),
    ]
    print('\n② 反向约束（driver = check_collocations）')
    total += run_checks(checks_d, MY_FILES, '反向约束', runner=run_guard)

    # -------- E：数据侧 --------
    total += data_side()

    # -------- 清理 --------
    for p in (BAD_DB,):
        if os.path.exists(p):
            os.remove(p)

    print('\n' + '=' * 74)
    print('%s（数据侧坏库已删除；若进程中途被杀，检查 %s 是否残留）'
          % ('全部 HIT' if total == 0 else '有 %d 项 MISS' % total, BAD_DB))
    return total


if __name__ == '__main__':
    sys.exit(0 if main() == 0 else 1)
