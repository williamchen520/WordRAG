# -*- coding: utf-8 -*-
"""V11.97（词源树切分）的假绿检验：每个变异必须让 `check_etymology_split.py` 变红，
且打中**该红的那一条**。

这一版的失效方式全是静默的，所以「守卫绿了」必须能被证伪 —— 否则等于没验。
六个变异，覆盖六类失效：

  · A 切分边界往后挪一行        → 散文少一句（§1 夹具 / §4 接口）
  · B 阈值放宽 60 → 500         → 整段散文被吞进树块（§3 反向边界 / §2 数字）
  · C 字段写到 result 顶层       → 前端永远取不到（§5 载荷层级）
  · D 原文被改成「切好的散文」   → AI 上下文 / 翻译记忆的键被悄悄换掉（§4）
  · E 翻译改回送整段原文         → V11.95 的 biology 复读事故原样回来（§7）
  · F 前端读成 metadata.etymology_tree（错层级）→ 折叠块永不出现（§5 / §6）

跑法：./venv_rag/Scripts/python.exe tests/_falsify_etymology_split.py
（每个变异都要重跑一次守卫，守卫要全量扫主库 ≈ 30 s，全套约 5 分钟）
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

GUARD = os.path.join(ROOT, 'tests', 'check_etymology_split.py')
SPLIT = os.path.join(ROOT, 'web_service', 'etymology_split.py')
# P2：注入点（`query_word_metadata`）已迁至 query_layer 的 query_graph.py
API = os.path.join(ROOT, 'web_service', 'query_graph.py')
# V11.121 后：词源翻译从 app.js 拆到 translation-module.js，变异 E 靶点跟着搬。
TRANSLATION_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'translation-module.js')
MOD_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'etymology-tree-module.js')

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
        os.path.basename(p), n, count, old[:70])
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


# ---------------------------------------------------------------------------
# 变异（锚点全部取单行，避免 CRLF 跨行对不上）
# ---------------------------------------------------------------------------

def mut_a():
    """切分起点往后挪一行：真库里 7 条「标记行后紧跟散文」的词会把**散文首句**
    当成树块切出去（界面上看不出来，只是散文少了一句）。"""
    replace_text(SPLIT, '    for i in range(1, len(lines)):',
                 '    for i in range(2, len(lines)):')


def mut_b():
    """阈值 60 → 500：短散文不再触发切分，整段被吞进树块（§3 的 0 条会变成一大批）。"""
    replace_text(SPLIT, 'PROSE_MIN_LEN = 60', 'PROSE_MIN_LEN = 500')


def mut_c():
    """字段写到 result 顶层：接口不报错，前端读 metadata.merged 永远取不到。"""
    replace_text(API, "    result['merged']['etymology_tree'] = _tree",
                 "    result['etymology_tree'] = _tree          # 变异 C：写错层级")
    replace_text(API, "    result['merged']['etymology_prose'] = _prose",
                 "    result['etymology_prose'] = _prose        # 变异 C：写错层级")


def mut_d():
    """原文被改成「切好的散文」：AI 上下文 / 翻译记忆的键被悄悄换掉，界面更干净了。"""
    replace_text(API, "    result['merged']['etymology_tree'] = _tree",
                 "    result['merged']['etymology_text'] = _prose   # 变异 D：改了原文\n"
                 "    result['merged']['etymology_tree'] = _tree")


def mut_e():
    """翻译改回送整段原文：整棵树又进模型（V11.95 biology 复读事故的原样回归）。"""
    replace_text(TRANSLATION_JS, 'WordAPI.translate(etySource)',
                 'WordAPI.translate(etymologyText.value)   // 变异 E：又送整棵树')


def mut_f():
    """前端读错层级（metadata.etymology_tree）：折叠块永不出现，控制台一片安静。"""
    replace_text(MOD_JS, 'return (wi && wi.metadata && wi.metadata.merged) || {};',
                 'return (wi && wi.metadata) || {};   // 变异 F：错层级')


MUTATIONS = [
    ('A', '切分边界往后挪一行（散文首句被当成树切出去）', mut_a, ['§1', '§2', '§3']),
    ('B', '阈值 60 → 500（散文被吞进树块）', mut_b, ['§3', '§2']),
    ('C', '字段写到 result 顶层（前端永远取不到）', mut_c, ['§5']),
    ('D', '原文被改成切好的散文（TM 的键被换掉）', mut_d, ['§4']),
    ('E', '翻译改回送整段原文（复读事故回归）', mut_e, ['§7']),
    ('F', '前端读成 metadata.etymology_tree（错层级）', mut_f, ['§5', '§6']),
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
            if l.strip().startswith('- '):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('- [')]
            hit = [e for e in expects if any(('[%s]' % e) in l for l in red)]
            if rc != 0 and hit:
                HITS.append(name)
                print('%s\n    rc=%d  命中 %s' % (line, rc, hit))
            else:
                MISSES.append(name)
                print('%s\n    !! rc=%d 期望 %s，实际红：%s'
                      % (line, rc, list(expects), red[:3]))
            for l in red[:2]:
                print('    %s' % l[:110])
        except Exception as e:                      # noqa: BLE001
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
