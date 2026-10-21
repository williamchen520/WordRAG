# -*- coding: utf-8 -*-
"""V11.83（词库加密层）的假绿检验：每个变异必须让 `check_dbkey.py` 变红，且打中预期断言。

假绿的定义（本工程的用法）：守卫跑绿了，但**它其实什么都没验到**。
所以光看「改坏之后红了」不够，还要看「红的是不是那条该红的断言」——
改坏 A 却让 B 红，说明 B 在依赖 A 的实现，两条断言绑在了一起。

九个变异，覆盖三类失效：
  · 判据错（永远判明文 / 跳过密钥校验）
  · 出口漏（错密钥不再当场报 / 只读连接换了 Row / 提示文案丢了修法）
  · 纪律破（密钥能进仓库 / 裸连接回来了 / 元组被拷走 / sysinfo 少了 db 段）

跑法：./venv_rag/Scripts/python.exe tests/_falsify_v1183.py
"""
from __future__ import print_function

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

GUARD = os.path.join(ROOT, 'tests', 'check_dbkey.py')

OPENDB = os.path.join(ROOT, 'web_service', 'opendb.py')
DBKEY = os.path.join(ROOT, 'web_service', 'dbkey.py')
DBGUARD = os.path.join(ROOT, 'web_service', 'db_guard.py')
ZIPF = os.path.join(ROOT, 'web_service', 'zipf.py')
WEBAPI = os.path.join(ROOT, 'web_service', 'web_api.py')
GITIGNORE = os.path.join(ROOT, '.gitignore')
LEAK = os.path.join(ROOT, 'tests', '_tmp_leak_hex.py')

_BACKUP = {}
_CREATED = []
HITS = []
MISSES = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def _remember(p):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)


def replace_text(p, old, new, count=1):
    _remember(p)
    with io.open(p, encoding='utf-8', newline='') as fh:
        s = fh.read()
    n = s.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:60])
    s = s.replace(old, new)
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(s)


def restore_all():
    for p, blob in list(_BACKUP.items()):
        with io.open(p, 'wb') as fh:
            fh.write(blob)
        assert read_bytes(p) == blob, '还原失败：%s' % p
    for p in _CREATED:
        if os.path.exists(p):
            os.remove(p)
    _BACKUP.clear()
    del _CREATED[:]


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
    """判据恒真：任何文件都当明文 → 密文库会被 sqlite3 打开（然后静默失败）。"""
    replace_text(OPENDB, "    return 'plain' if head == PLAIN_HEADER else 'encrypted'",
                 "    return 'plain'")


def mut_b():
    """密钥写法不再校验长度（口令也能过）→ 200 ms/连接的门就开了。"""
    replace_text(DBKEY, "    if len(text) != KEY_HEX_LEN:", "    if False:")


def mut_c():
    """Row 工厂写死 sqlite3.Row → 密文库在 fetchall 时 TypeError。"""
    replace_text(OPENDB,
                 "    if _SC is not None and isinstance(conn, _SC.Connection):\n"
                 "        return _SC.Row",
                 "    if False:\n        return _SC.Row")


def mut_d():
    """去掉「装完密钥立刻读一页」→ 错密钥不再当场报，拖到第一条业务查询才炸。"""
    replace_text(OPENDB,
                 "    conn.execute('SELECT count(*) FROM sqlite_master').fetchone()\n"
                 "    return conn",
                 "    return conn")


def mut_e():
    """没有密钥时不再主动报 KeyMissing → 变成驱动层一句怪错误（"PRAGMA key"），
    用户和售后都看不出「缺的是密钥文件」。"""
    replace_text(OPENDB,
                 "    if not expr:\n        _hex, _src, err = dbkey.load()",
                 "    if False:\n        _hex, _src, err = dbkey.load()")


def mut_f():
    """业务模块绕过 opendb 直接建连接 → 密文库在这一路会静默变成「没有数据」。"""
    _remember(ZIPF)
    with io.open(ZIPF, 'rb') as fh:
        blob = fh.read()
    with io.open(ZIPF, 'ab') as fh:
        fh.write(b'\n\ndef _sneaky(p):\n    return sqlite3.connect(p)\n')


def mut_g():
    """`from opendb import Error` → 拿到的是 import 那一刻的元组，之后不再更新。"""
    replace_text(DBGUARD, "import opendb\n", "import opendb\nfrom opendb import Error\n")


def mut_h():
    """`.gitignore` 不再挡 dbkey.hex → 密钥有资格被提交。"""
    with io.open(GITIGNORE, encoding='utf-8', newline='') as fh:
        nl = '\r\n' if '\r\n' in fh.read() else '\n'
    replace_text(GITIGNORE, "dbkey.hex" + nl, "")


def mut_i():
    """往仓库里塞一个 64 位十六进制串（等于把密钥写进版本库）。"""
    if os.path.exists(LEAK):
        os.remove(LEAK)
    with io.open(LEAK, 'w', encoding='utf-8') as fh:
        fh.write("KEY = '%s'\n" % ('5a' * 32))
    _CREATED.append(LEAK)


def mut_j():
    """`/api/sysinfo` 少了 db 段 → 售后看不到「词库是明文还是密文 / 密钥有没有」。"""
    replace_text(WEBAPI, "    data['db'] = opendb.describe(DB_PATH)\n", "")


MUTATIONS = [
    ('A', '判据恒判明文', mut_a, ('§2.2',)),
    ('B', '密钥长度不校验', mut_b, ('§3.14', '§3.15')),
    ('C', 'Row 写死 sqlite3', mut_c, ('§3.8',)),
    ('D', '去掉装密钥后的读页探针', mut_d, ('§3.6',)),
    ('E', '没有密钥时不报 KeyMissing', mut_e, ('§3.2',)),
    ('F', '业务模块裸 sqlite3.connect', mut_f, ('§4.1',)),
    ('G', 'from opendb import Error', mut_g, ('§4.3',)),
    ('H', '.gitignore 不再挡密钥', mut_h, ('§1.4',)),
    ('I', '仓库里出现 64 位 hex', mut_i, ('§1.1',)),
    ('J', 'sysinfo 少了 db 段', mut_j, ('§5.1', '§5.2')),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=600)
    out = (r.stdout or b'').decode('utf-8', 'replace')
    return r.returncode, out


def main():
    rc, out = run_guard()
    print('基线：rc=%d  %s' % (rc, [l for l in out.splitlines() if l.startswith('PASS ')][-1:]))
    if rc != 0:
        print('!! 基线就是红的，先修好再谈假绿检验')
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if '✗' in l]
            hit = [e for e in expects if any(e in l for l in red)]
            good = (rc != 0) and bool(hit)
            if good:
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
            print('%s\n    !! 变异本身出错：%s: %s' % (line, type(e).__name__, str(e)[:100]))
        finally:
            restore_all()

    rc2, out2 = run_guard()
    print('\n还原后：rc=%d  %s' % (rc2, [l for l in out2.splitlines()
                                      if l.startswith('PASS ')][-1:]))
    print('=' * 74)
    print('变异 %d 个：命中 %d，未命中 %d' % (len(MUTATIONS), len(HITS), len(MISSES)))
    print('=' * 74)
    return 0 if (rc2 == 0 and not MISSES) else 1


if __name__ == '__main__':
    sys.exit(main())
