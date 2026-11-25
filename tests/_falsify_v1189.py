#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_falsify_v1189.py —— V11.89 语义关系分类槽守卫的假绿检验

判据（与 `_falsify_v1186.py` / `_falsify_v1187.py` / `_falsify_v1188.py` 一致）：
  · 每个变异必须让 `check_relation_names.py` **退出码非 0**，且红的行里出现预期断言编号；
  · 跑完必须**还原**（逐字节比 md5）并复跑一次基线。

八个变异：
  A  生产者改回手写 `{'sub_category': rel_type, ...}` —— 这一项的病根
  B  生产者的小表漏掉 `related`
  C  权威表把 `related` 的中文名改回英文
  D  回填脚本的判据缩到只剩 `antonym`（等于只修 V11.33 修过的那一种）
  E  回填只写 `sub_category`、不写 `detail_category`
  F  对账函数放水成恒真
  G  反向约束：前端补一份 `subCategoryName` 翻译表 → §6.3 必须红
  H  反向约束：路线图不再标「V11.89 已修」→ §7.2 必须红

⚠️ 这里**没有**「改坏真库」的变异：主库 4.53 GB，改它要备份 + 回滚，
   而分类槽的真库判据（§3）由 §4 的小库自测覆盖 —— 一个会把生产数据当消耗品的检验
   迟早有人忘了还原。

用法：
    ./venv_rag/Scripts/python.exe tests/_falsify_v1189.py
"""
from __future__ import annotations

import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

GUARD = os.path.join(ROOT, 'tests', 'check_relation_names.py')
BUILD = os.path.join(ROOT, 'data_processing', 'build_unified_index_v2.py')
FIELDS = os.path.join(ROOT, 'data_processing', 'wordnet_fields.py')
BACKFILL = os.path.join(ROOT, 'data_processing', 'backfill_relation_names.py')
CONSTS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')
ROADMAP = os.path.join(ROOT, 'docs', 'RELATION_ROADMAP.md')

_BACKUP = {}
HITS = []
MISSES = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new, count=1):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding='utf-8', newline='') as fh:
        s = fh.read()
    # 与共享驱动器 _falsify_v1126.run_checks 一致：锚点按 LF 写，但盘上可能是
    # CRLF（core.autocrlf=true）。先把内容归一到 LF 再比，改完按原换行符写回。
    crlf = '\r\n' in s
    norm = s.replace('\r\n', '\n')
    n = norm.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    patched = norm.replace(old, new, 1)
    if crlf:
        patched = patched.replace('\n', '\r\n')
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(patched)


def restore_all():
    for p, blob in list(_BACKUP.items()):
        with io.open(p, 'wb') as fh:
            fh.write(blob)
        assert read_bytes(p) == blob, '还原失败：%s' % p
    _BACKUP.clear()


def _emergency_restore(signum, frame):
    try:
        restore_all()
        print('\n[信号 %s] 已还原所有改动' % signum)
    finally:
        os._exit(130)


for _sig in (signal.SIGINT, getattr(signal, 'SIGTERM', None)):
    if _sig is not None:
        try:
            signal.signal(_sig, _emergency_restore)
        except (ValueError, OSError):
            pass


# ---------------------------------------------------------------------------
# 变异
# ---------------------------------------------------------------------------


def mut_a():
    """生产者改回手写分类槽 —— 这一项的病根（英文名就是这么进库的）。"""
    replace_text(BUILD,
                 '                                categories = wordnet_classify(rel_type)',
                 "                                categories = {'category': '语义关系', "
                 "'sub_category': rel_type, 'detail_category': field}")


def mut_b():
    """生产者的小表漏掉 related —— 少一种就在库里留一批英文行。"""
    replace_text(BUILD, "                        'related': 'related',\n", '')


def mut_c():
    """权威表的中文名改回英文 —— 回填会把整库改成英文，而接口照常 200。"""
    replace_text(FIELDS,
                 "'related': {'category': '语义关系', 'sub_category': '相关关系', "
                 "'detail_category': '相关词'},",
                 "'related': {'category': '语义关系', 'sub_category': 'related', "
                 "'detail_category': 'related'},")


def mut_d():
    """回填判据缩到只剩 antonym —— 等于只修 V11.33 已经修过的那一种。"""
    replace_text(BACKFILL,
                 'ENGLISH_KEYS = frozenset(RELATION_CATEGORIES)',
                 "ENGLISH_KEYS = frozenset({'antonym'})")


def mut_e():
    """回填只写 sub_category、不写 detail_category —— 一半的英文名会留在界面上。"""
    replace_text(BACKFILL,
                 "'UPDATE relation_categories SET sub_category=?, detail_category=? '",
                 "'UPDATE relation_categories SET sub_category=? '")
    replace_text(BACKFILL, "'WHERE id=?', (new_sub, new_det, cat_id))",
                 "'WHERE id=?', (new_sub, cat_id))")


def mut_f():
    """对账函数放水成恒真 —— 「写完就说对账通过」是最容易造的假绿。"""
    replace_text(BACKFILL,
                 'def diff_snapshot(before, after, updates):\n    problems = []',
                 'def diff_snapshot(before, after, updates):\n    return []\n    problems = []')


def mut_g():
    """反向约束：前端补一份 sub 翻译表（把数据缺陷藏起来）。"""
    replace_text(CONSTS,
                 "var HIDDEN_RELATION_SUB_CATEGORIES = ['反义关系·无效条目'];",
                 "var HIDDEN_RELATION_SUB_CATEGORIES = ['反义关系·无效条目'];\n"
                 "var subCategoryName = function(s) { return s; };")


def mut_h():
    """反向约束：路线图不再标「V11.89 已修」（修完不记账）。"""
    replace_text(ROADMAP, 'V11.89 已修', 'V11.90 已修')


MUTATIONS = [
    ('A', '生产者改回手写分类槽', mut_a, ('§1.7', '§1.8')),
    ('B', '生产者小表漏掉 related', mut_b, ('§1.6',)),
    ('C', '权威表改回英文', mut_c, ('§2.2', '§2.6')),
    ('D', '回填判据只剩 antonym', mut_d, ('§4.1',)),
    ('E', '回填不写 detail', mut_e, ('§4.9',)),
    ('F', '对账恒真', mut_f, ('§4.11', '§4.12', '§4.13')),
    ('G', '前端加 sub 翻译表（反向）', mut_g, ('§6.3',)),
    ('H', '路线图不标已修（反向）', mut_h, ('§7.2',)),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=900)
    out = (r.stdout or b'').decode('utf-8', 'replace')
    return r.returncode, out


def main():
    rc, out = run_guard()
    tail = [l for l in out.splitlines() if l.startswith('PASS ')]
    print('基线：rc=%d  %s' % (rc, tail[-1:]))
    if rc != 0:
        print('!! 基线就是红的，先修好再谈假绿检验')
        for l in out.splitlines():
            if l.strip().startswith('✗'):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('✗')]
            hit = [e for e in expects if any(e in l for l in red)]
            if rc != 0 and hit:
                HITS.append(name)
                print('%s\n    rc=%d  命中 %s' % (line, rc, hit))
            else:
                MISSES.append(name)
                print('%s\n    !! rc=%d 期望 %s，实际红：%s'
                      % (line, rc, list(expects), red[:3]))
            for l in red[:2]:
                print('    %s' % l[:110])
        except Exception as e:                  # noqa: BLE001
            MISSES.append(name)
            print('%s\n    !! 变异本身出错：%s: %s'
                  % (line, type(e).__name__, str(e)[:120]))
        finally:
            restore_all()

    rc2, out2 = run_guard()
    tail2 = [l for l in out2.splitlines() if l.startswith('PASS ')]
    print('\n还原后：rc=%d  %s' % (rc2, tail2[-1:]))
    print('=' * 74)
    print('变异 %d 个：命中 %d，未命中 %d' % (len(MUTATIONS), len(HITS), len(MISSES)))
    print('=' * 74)
    return 0 if (rc2 == 0 and not MISSES) else 1


if __name__ == '__main__':
    sys.exit(main())
