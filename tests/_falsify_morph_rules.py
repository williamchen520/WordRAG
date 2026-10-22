# -*- coding: utf-8 -*-
"""V11.96（形态规则进上下文 + 数字纠偏）的假绿检验。

守卫要能红，否则「接上了」「数字对了」都只是纸面结论。四个变异各自打掉一条：

  A. 把 build_context 里的调用摘掉（方法还在，没人用）—— 最容易犯的错
  B. 把 caveat 删掉（规则块变成「像是权威结论」）
  C. 把误导话术改回「数据库中没有相关分类槽数据」
  D. 把对外文案改回「800 多类形态规则」

跑法：./venv_rag/Scripts/python.exe tests/_falsify_morph_rules.py
"""
from __future__ import print_function

import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

GUARD = os.path.join(ROOT, 'tests', 'check_morph_rules.py')
AI = os.path.join(ROOT, 'web_service', 'ai_helper.py')
STORE = os.path.join(ROOT, 'docs', 'store', 'STORE_LISTING.md')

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
    n = s.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:60])
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s.replace(old, new))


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


def mut_a():
    """方法还在、调用被摘掉 —— 「写了没人用」是最容易发生的退化。"""
    replace_text(AI, '        _slots_block = self._render_variant_slots(keywords)',
                 "        _slots_block = ''")


def mut_b():
    """删掉「未做语义校验」的告示 —— 规则块会被模型当成定论。"""
    replace_text(AI, '**未做语义校验**', '**已经校验**')


def mut_c():
    """把误导话术改回去。"""
    replace_text(AI, '这只是说规则集未命中，**不等于数据库里没有该词的构词信息**', '数据库中没有该词的分类槽数据')


def mut_d():
    """对外文案回到「800 多类形态规则」。"""
    # 文案里 4 处都写着这个数（简介 / 功能列表 / 对照表 / 数字表），一起改回去
    replace_text(STORE, '78 个形态分类槽', '800 多类形态规则', count=4)


MUTATIONS = [
    ('A', '摘掉 build_context 里的调用（写了没人用）', mut_a, ['§2.1']),
    ('B', '删掉「未做语义校验」告示', mut_b, ['§3.4', '§3.5']),
    ('C', '把误导话术改回去', mut_c, ['§4b.2']),
    ('D', '文案改回 800 多类', mut_d, ['§4.1']),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=600)
    return r.returncode, (r.stdout or b'').decode('utf-8', 'replace')


def main():
    rc, out = run_guard()
    tail = [l for l in out.splitlines() if l.startswith('PASS ')]
    print('基线：rc=%d  %s' % (rc, tail[-1:]))
    if rc != 0:
        print('!! 基线就是红的，先修好再谈假绿检验')
        for l in out.splitlines():
            if l.strip().startswith('- '):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        print('\n--- %s  %s' % (name, desc))
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('- §')]
            hit = [e for e in expects if any(e in l for l in red)]
            if rc != 0 and hit:
                HITS.append(name)
                print('    rc=%d  命中 %s' % (rc, hit))
            else:
                MISSES.append(name)
                print('    !! rc=%d 期望 %s，实际红：%s' % (rc, list(expects), red[:3]))
            for l in red[:2]:
                print('    %s' % l[:110])
        except Exception as e:                      # noqa: BLE001
            MISSES.append(name)
            print('    !! 变异本身出错：%s: %s' % (type(e).__name__, str(e)[:120]))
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
