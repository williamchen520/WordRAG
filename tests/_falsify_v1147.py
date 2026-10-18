# -*- coding: utf-8 -*-
"""V11.47 假绿检验：oewn 的 (pos,off) 索引覆盖。

三件事要证明：
  A 判据会红   —— 把 §1b 的「不许 SCAN」判反，守卫必须报出那条具体消息；
  B 产物会红   —— **直接在真库上 DROP INDEX**，守卫必须红（这条最要紧：
                  源码检查只是读文本，真正决定快慢的是库里的索引在不在）；
  C 判据不空转 —— 坏产物 + 把判据放宽成 `check(True, …)`，那条消息必须**消失**。
                  消失不了 = 红的是别处，这条判据本来就是摆设。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。

⚠️ B / C 会临时改动 `data/oewn.db`：改前整份字节留底，`finally` 里写回并核 md5。
   索引丢失不是「数据变更」，但库文件字节会变，所以必须按字节还原，不能靠重建索引糊过去。

用法：python tests/_falsify_v1147.py
"""
import hashlib
import os
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, md5, reverse_checks, run_checks  # noqa: E402

GUARD = os.path.join(ROOT, 'tests', 'check_oewn.py')
DB = os.path.join(ROOT, 'data', 'oewn.db')
FILES = {'oewncheck': GUARD}

# 前端那一半（关系列表报数）用默认的 node 无头 harness 跑
FE_FILES = {
    'app': os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js'),
    'html': os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html'),
}

MSG_SCAN = '§1b synset_domain 在走全表扫描'
MSG_UNUSED = '§1b 执行计划里没用上 idx_dom_synset'


def run_guard():
    r = subprocess.run([PY, 'tests/check_oewn.py'], cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


# ---------------------------------------------------------------- 源码侧

FORWARD = [
    (
        'A 把「不许 SCAN」判反（判据本身会不会红）',
        'oewncheck',
        "            check('SCAN %s' % table not in text,\n"
        "                  '§1b %s 在走全表扫描（缺 %s）：%s' % (table, idxname, text))\n",
        "            check('SCAN %s' % table in text,\n"
        "                  '§1b %s 在走全表扫描（缺 %s）：%s' % (table, idxname, text))\n",
        MSG_SCAN,
    ),
    (
        'A2 把「必须用上索引」判反',
        'oewncheck',
        "            check(idxname in text,\n"
        "                  '§1b 执行计划里没用上 %s（那它就是个摆设）：%s' % (idxname, text))\n",
        "            check(idxname not in text,\n"
        "                  '§1b 执行计划里没用上 %s（那它就是个摆设）：%s' % (idxname, text))\n",
        MSG_UNUSED,
    ),
]


# ---------------------------------------------------------------- 前端侧

FE_CASES = [
    (
        'E 把「还剩多少」改成恒 0（截断又开始不报数）',
        'app',
        """            var hidden = n - relationLimitOf(key);
            return hidden > 0 ? hidden : 0;
""",
        """            return 0;
""",
        '被隐藏的条数应为 15',
    ),
    (
        'F 模板改回 slice(0, 30) 字面量（上限重新散落进模板）',
        'html',
        """getRelationItems(type).slice(0, relationLimitOf(type))""",
        """getRelationItems(type).slice(0, 30)""",
        '模板里仍有数字字面量截断',
    ),
    (
        'G 只把「按大类」那一处改回字面量 30（三视图覆盖不是空转）',
        'html',
        """subData._items.slice(0, relationLimitOf(cat + '::' + sub))""",
        """subData._items.slice(0, 30)""",
        '模板里仍有数字字面量截断',
    ),
]


# ---------------------------------------------------------------- 产物侧

def _drop_indexes():
    conn = sqlite3.connect(DB)
    for name in ('idx_dom_synset', 'idx_ant_synset'):
        conn.execute('DROP INDEX IF EXISTS ' + name)
    conn.commit()
    conn.close()


def artifact_case():
    """在真库上把索引拿掉 —— 守卫必须红，且红在 §1b 上。"""
    origin = open(DB, 'rb').read()
    before = md5(DB)
    try:
        try:
            _drop_indexes()
        except Exception as e:  # noqa: BLE001
            print('  MISS B 无法改坏真库：%s' % e)
            return 1
        code, out = run_guard()
        hit = MSG_SCAN in out
        print('  %s B 在真库上 DROP INDEX → 守卫红' % ('HIT ' if (code != 0 and hit) else 'MISS'))
        print('       退出码=%d 命中「%s」=%s' % (code, MSG_SCAN, hit))
        if not (code != 0 and hit):
            for line in out.splitlines():
                if '§1b' in line:
                    print('       → ' + line.strip())
            return 1
        return 0
    finally:
        with open(DB, 'wb') as f:
            f.write(origin)
        if md5(DB) != before:
            print('       **还原 md5 不一致**：%s' % DB)
            raise SystemExit(1)


def artifact_reverse_case():
    """坏产物 + 放宽判据 —— 那条消息必须消失（证明它真的由这条判据产生）。"""
    origin = open(DB, 'rb').read()
    before = md5(DB)
    guard_src = open(GUARD, 'rb').read()
    gmd5 = md5(GUARD)
    old = ("            check('SCAN %s' % table not in text,\n"
           "                  '§1b %s 在走全表扫描（缺 %s）：%s' % (table, idxname, text))\n")
    new = ("            check(True,\n"
           "                  '§1b %s 在走全表扫描（缺 %s）：%s' % (table, idxname, text))\n")
    try:
        text = guard_src.decode('utf-8')
        if old not in text:
            print('  MISS C（片段不在源码里：脚本过时）')
            return 1
        with open(GUARD, 'wb') as f:
            f.write(text.replace(old, new, 1).encode('utf-8'))
        _drop_indexes()
        _code, out = run_guard()
        gone = MSG_SCAN not in out
        print('  %s C 坏产物 + 放宽判据 → 「%s」不再出现'
              % ('HIT ' if gone else 'MISS', MSG_SCAN))
        if not gone:
            for line in out.splitlines():
                if MSG_SCAN in line:
                    print('       → ' + line.strip())
        return 0 if gone else 1
    finally:
        with open(DB, 'wb') as f:
            f.write(origin)
        with open(GUARD, 'wb') as f:
            f.write(guard_src)
        ok = (md5(DB) == before) and (md5(GUARD) == gmd5)
        if not ok:
            print('       **还原 md5 不一致**：db=%s guard=%s'
                  % (md5(DB) == before, md5(GUARD) == gmd5))
            raise SystemExit(1)


def main():
    print('=' * 74)
    print('V11.47 假绿检验：oewn (pos,off) 索引覆盖 + 关系列表报数')
    print('=' * 74)

    problems = 0
    problems += run_checks(FORWARD, FILES, 'oewn §1b（源码侧）',
                           runner=run_guard, red_marker='失败 ')

    print()
    problems += artifact_case()
    print()
    problems += artifact_reverse_case()
    problems += reverse_checks(
        [('D 放宽 §1b 判据（坏源码 + 恒真判据）', [('oewncheck',
                                                    "            check('SCAN %s' % table not in text,\n",
                                                    "            check(True,\n")],
          MSG_SCAN)],
        FILES, 'oewn §1b（反向约束）', runner=run_guard)

    print()
    problems += run_checks(FE_CASES, FE_FILES, '前端 §30（关系报数）')

    # 收尾自检：库必须回到「有索引」的原状，否则后面所有测量都失真
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    have = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'")}
    conn.close()
    ok = {'idx_dom_synset', 'idx_ant_synset'} <= have
    print('\n收尾：真库索引 %s' % ('已还原 ✅' if ok else '缺失 ❌ %r' % sorted(have)))
    if not ok:
        problems += 1

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
