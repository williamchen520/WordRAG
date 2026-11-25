# -*- coding: utf-8 -*-
"""V11.86（词库完整性对账）的假绿检验：每个变异必须让 `check_datacheck.py` 变红，
且打中**该红的那条**断言。

这一版要防的失败全在用户机器上：830 MiB 的安装包解出 4.56 GB 的库，中途被中断，
主库还在但短了一截，SQLite 只说 `database disk image is malformed`。
本机装不了包（非管理员），所以「守卫绿了」必须能被证伪，否则等于没验。

十三个变异，覆盖五类失效：
  · 判据反向 / 缺失（截断当成好的、只查存在不查尺寸）
  · 口径错位（没有清单被判红、坏清单被判绿、清单自相矛盾不查）
  · 内容不验（deep 模式不算 sha256）
  · 信任清单里的路径（../../ 逃出词库目录）
  · 接线断了（路由偷偷算 sha256、`--deep` 转发给 web_api、selftest 不打印完整性）
  · 自证撒谎（hash_verified 写成 True）

跑法：./venv_rag/Scripts/python.exe tests/_falsify_v1186.py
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

GUARD = os.path.join(ROOT, 'tests', 'check_datacheck.py')
DK = os.path.join(ROOT, 'web_service', 'datacheck.py')
LAUNCHER = os.path.join(ROOT, 'web_service', 'launcher.py')
# P3b：`/api/data-status` handler 已从 web_api.py 拆进 routes/app.py，变异 I/M 靶点跟着搬。
WEBAPI = os.path.join(ROOT, 'web_service', 'routes', 'app.py')
SHIM = os.path.join(ROOT, 'web_service', '_stream_shim.py')

_BACKUP = {}
HITS = []
MISSES = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new, count=1, encoding='utf-8'):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding=encoding, newline='') as fh:
        s = fh.read()
    n = s.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:70])
    with io.open(p, 'w', encoding=encoding, newline='') as fh:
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
# 变异（锚点全部取**单行**，避免 CRLF / LF 混用时跨行锚点对不上）
# ---------------------------------------------------------------------------

def mut_a():
    """截断判据反向：`actual < want` 改成 `>` —— 短了一截的主库被当成好的。"""
    replace_text(DK, '            if actual < want:', '            if actual > want:')


def mut_b():
    """deep 模式不算 sha256 ——「验过内容」变成一句空话。"""
    replace_text(DK, '                digest, _ = sha256_file(p)',
                 "                digest, _ = hashlib.sha256(b'').hexdigest(), 0")


def mut_c():
    """没有清单判红 —— 每个源码模式的开发者天天看红字，红字就没人看了。"""
    replace_text(DK, "        rep['ok'] = (state == M_MISSING)",
                 "        rep['ok'] = False")


def mut_d():
    """坏清单判绿 —— 安装包解压坏掉的清单被当成正常。"""
    replace_text(DK, "        rep['ok'] = (state == M_MISSING)",
                 "        rep['ok'] = True")


def mut_e():
    """不再拒绝清单里的 `..` —— 对账会跑到词库目录外面去。"""
    replace_text(DK, "    if not parts or any(p == '..' for p in parts):",
                 '    if not parts:')


def mut_f():
    """不查 db_count 与 databases 是否自相矛盾。"""
    replace_text(DK,
                 "    if rep['declared_count'] is not None "
                 "and rep['declared_count'] != len(entries):",
                 '    if False:')


def mut_g():
    """结论话术恒为 ok —— 坏了也说好，这比没有结论更糟。"""
    replace_text(DK, "    if rep.get('ok'):", '    if True:')


def mut_h():
    """只查存在不查尺寸 —— 截断的主库完全看不出来。"""
    replace_text(DK, '        if isinstance(want, int) and actual != want:',
                 '        if False:')


def mut_i():
    """路由里偷偷算 sha256 —— 一次误点占住一个请求线程 96 秒。"""
    replace_text(WEBAPI, '    rep = datacheck.verify(paths.data_root())',
                 '    rep = datacheck.verify(paths.data_root(), deep=True)')


def mut_j():
    """`--deep` 转发给 web_api —— 它不认识，启动直接报未知参数。"""
    replace_text(LAUNCHER,
                 "        if a in ('--no-browser', '--selftest', '--crash-test', '--deep'):",
                 "        if a in ('--no-browser', '--selftest', '--crash-test'):")


def mut_k():
    """`--selftest` 不打印完整性那一行 —— 售后拿到的票据上什么都没说。"""
    replace_text(LAUNCHER,
                 "              'data_version', 'data_integrity', 'data_db_present', "
                 "'data_total_bytes',",
                 "              'data_version', 'data_db_present', 'data_total_bytes',")


def mut_l():
    """对账模块读了 `__file__` —— 打包后算出来的目录不是用户机器上的。"""
    replace_text(DK, "MANIFEST_NAME = 'DATA_VERSION.json'",
                 "_HERE = os.path.dirname(__file__)\nMANIFEST_NAME = 'DATA_VERSION.json'")


def mut_m():
    """自证撒谎：没算 sha256 却报 hash_verified=True。"""
    replace_text(WEBAPI, "        'hash_verified': False,", "        'hash_verified': True,")


def mut_n():
    """去掉「已有流」的编码加固 —— 重定向时中文结论会抛 UnicodeEncodeError。

    这是实跑冻结 exe 时抓到的真缺陷（cp1252 + `sha256 9 个`）。
    """
    replace_text(SHIM, '        changed = _harden(sys.stdout)',
                 '        changed = False')


MUTATIONS = [
    ('A', '截断判据反向', mut_a, ('§3.3', '§3.8')),
    ('B', 'deep 不算 sha256', mut_b, ('§3.11',)),
    ('C', '无清单判红', mut_c, ('§2.5',)),
    ('D', '坏清单判绿', mut_d, ('§2.7',)),
    ('E', '路径逃逸不拒', mut_e, ('§4.1',)),
    ('F', 'db_count 自相矛盾不查', mut_f, ('§4.4',)),
    # 「恒为 ok」不会打到 §5.3/§5.4 —— summarize() 对「无清单」「坏清单」是**早返回**，
    # 变异只污染 FAIL 那一支。实际红的是三个「结论里必须写明坏在哪」的断言。
    ('G', '结论恒为 ok', mut_g, ('§3.5', '§3.9', '§4.3')),
    ('H', '只查存在不查尺寸', mut_h, ('§3.2',)),
    ('I', '路由偷偷算 sha256', mut_i, ('§7.9',)),
    ('J', 'deep 转发给 web_api', mut_j, ('§7.4',)),
    ('K', 'selftest 不打印完整性', mut_k, ('§7.2', '§8.2')),
    ('L', '对账模块读 __file__', mut_l, ('§1.1',)),
    ('M', 'hash_verified 谎报', mut_m, ('§7.10',)),
    ('N', '去掉输出编码加固', mut_n, ('§9.2', '§9.3')),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=1800)
    out = (r.stdout or b'').decode('utf-8', 'replace')
    return r.returncode, out


def main():
    rc, out = run_guard()
    tail = [l for l in out.splitlines() if l.startswith('PASS ')]
    print('基线：rc=%d  %s' % (rc, tail[-1:]))
    if rc != 0:
        print('!! 基线就是红的，先修好再谈假绿检验')
        for l in out.splitlines():
            if l.strip().startswith('FAIL'):
                print('   %s' % l.strip())
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('FAIL')]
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
