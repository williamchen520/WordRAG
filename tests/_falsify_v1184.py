# -*- coding: utf-8 -*-
"""V11.84（前缀区间扫描）的假绿检验：每个变异必须让 `check_prefix_search.py` 变红，
且打中**该红的那条**断言。

为什么这一版特别需要它：区间扫描换掉的是一个**手写判据**（自己算开区间上界），
它错了不崩、不报错，只会在搜索框里少几个词。所以「守卫绿了」必须能被反证。

十个变异，覆盖四类失效：
  · 判据错（上界用土办法 / 不跳过代理区）
  · 归一错（不 lower / 去掉 DISTINCT）
  · 出口漏（web_api 与 ai_helper 各自回到 LIKE / 退回路径被删）
  · 纪律破（limit 不夹 / 上限放到百万）

跑法：./venv_rag/Scripts/python.exe tests/_falsify_v1184.py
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

GUARD = os.path.join(ROOT, 'tests', 'check_prefix_search.py')
PS = os.path.join(ROOT, 'web_service', 'prefix_search.py')
# P3b：`/api/prefix` 的 handler 已从 web_api.py 拆进 routes/word.py，变异 C 靶点跟着搬。
ROUTES_WORD = os.path.join(ROOT, 'web_service', 'routes', 'word.py')
AIHELPER = os.path.join(ROOT, 'web_service', 'ai_helper.py')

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
    # 与共享驱动器 _falsify_v1126.run_checks 一致：锚点按 LF 写，盘上可能是 CRLF
    # （core.autocrlf=true）。先归一成 LF 再比，改完按原换行符写回。
    crlf = '\r\n' in s
    norm = s.replace('\r\n', '\n')
    n = norm.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:60])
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
    """上界用 `p + chr(0xFFFF)` 的土办法 —— 'ab' 的上界成了 'ab\\uffff'，
    'abc' 比它大、被关在区间外，搜索框里就**少一批词**。"""
    replace_text(PS, "    return prefix[:-1] + nxt", "    return prefix + '\\uffff'")


def mut_b():
    """入参不再 lower —— 输入 'RU' 直接去比字节，一个词都匹配不到。"""
    replace_text(PS, "    return prefix.strip().lower()", "    return prefix.strip()")


def mut_c():
    """routes/word.py 回到 `LIKE 'p%'`（整表 SCAN，且通配符当通配符）。"""
    replace_text(ROUTES_WORD,
                 "        words = prefix_search.query_prefix(conn, prefix, limit)",
                 "        cur = conn.cursor()\n"
                 "        cur.execute('SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?',"
                 "\n                    (prefix + '%', limit))\n"
                 "        words = [r[0] for r in cur.fetchall()]")


def mut_d():
    """limit 不再夹上限 —— `limit=100000` 直接进 SQL。"""
    replace_text(PS, "    if n > MAX_LIMIT:\n        return MAX_LIMIT",
                 "    if False:\n        return MAX_LIMIT")


def mut_e():
    """非法 limit 返回 0 —— SQL 一个词都不给，而且看起来「没报错」。"""
    replace_text(PS, "    except (TypeError, ValueError):\n        return default",
                 "    except (TypeError, ValueError):\n        return 0")


def mut_f():
    """ai_helper 的前缀分支回到 LIKE —— 词缀分析那条路重新变成整表扫。"""
    replace_text(AIHELPER,
                 "                words = prefix_search.query_prefix(conn, variant, max_words)",
                 "                cursor.execute(\n"
                 "                    'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?',\n"
                 "                    (variant + '%', max_words)\n"
                 "                )\n"
                 "                words = [r[0] for r in cursor.fetchall()]")


def mut_g():
    """退回路径删掉 —— 以 U+10FFFF 结尾的前缀查到空集（静默漏词）。"""
    replace_text(PS, "    if hi is None:\n        cur.execute(FALLBACK_SQL, (p + '%', n))",
                 "    if hi is None:\n        return []")


def mut_h():
    """去掉 DISTINCT —— words 表 238 万行只有 141 万不同词，结果会重复。"""
    replace_text(PS, "PREFIX_SQL = ('SELECT DISTINCT word FROM words '",
                 "PREFIX_SQL = ('SELECT word FROM words '")


def mut_i():
    """上界不跳过代理区 —— chr(0xD800) 绑不进 SQLite（UnicodeEncodeError）。"""
    replace_text(PS, "    if 0xD800 <= cp <= 0xDFFF:\n        cp = 0xE000",
                 "    if False:\n        cp = 0xE000")


def mut_j():
    """上限放到一百万 —— 一次请求能把全库吐出来。"""
    replace_text(PS, "MAX_LIMIT = 200", "MAX_LIMIT = 10 ** 6")


MUTATIONS = [
    ('A', '上界用 p+0xFFFF 的土办法', mut_a, ('§2.1', '§2.4')),
    ('B', '入参不 lower', mut_b, ('§2.10', '§2.1')),
    ('C', 'web_api 回到 LIKE', mut_c, ('§1.1',)),
    ('D', 'limit 不夹上限', mut_d, ('§4.1',)),
    ('E', '非法 limit 返回 0', mut_e, ('§4.1',)),
    ('F', 'ai_helper 前缀回到 LIKE', mut_f, ('§1.1',)),
    ('G', '删掉 U+10FFFF 退回路径', mut_g, ('§2.3',)),
    ('H', '去掉 DISTINCT', mut_h, ('§2.1',)),
    ('I', '上界不跳过代理区', mut_i, ('§2.5',)),
    ('J', 'MAX_LIMIT 放到一百万', mut_j, ('§4.2',)),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=900)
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
