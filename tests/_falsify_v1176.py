# -*- coding: utf-8 -*-
"""V11.76 假绿检验：把修好的四个缺陷**逐个改回去**，守卫必须红在**那一条**上。

## 为什么不能只看"守卫全绿"

一眼全绿有三种来源，只有第一种是好事：

    ① 代码对的、守卫真的在测它；
    ② 守卫恒真（比如 `assert True`、或者判据写成了"没有这串字"而被注释带过）；
    ③ 代码坏了但守卫测的是别的东西。

本脚本只认一种证据：**改坏之后，退出码翻转，且红的正是那条断言**。

## 7 个变异（逐个跑，不批量）

| # | 改什么 | 期望红的断言 |
|---|---|---|
| A | `db_guard.validate` 去掉"0 字节"闸门 | §1.4 |
| B | `main()` 不调用 validate（等于回到"能启动的假服务"） | §2.1 |
| C | `connect_ro` 退回 create 模式 | §2.3 / §3.1 |
| D | `--host` 默认改回 `0.0.0.0` | §4.2 |
| E | `log_dir` 默认改回 `'logs'` | §5.3 |
| F | `/api/ai/status` 加回 `api_key_configured` | §6.2 |
| G | 前端文案加回 `--api-key` | §7.1 |

## 两个必须守的纪律（都是 V11.75 血的教训）

1. **一个一个跑，别用 `for f in ...; do ...; done` 批量**：批量跑到一半被 SIGTERM，
   会停在"已改坏、还没还原"的窗口里 —— V11.75 真的把 `span > best_span` 留在了生产代码里。
2. **`finally` 挡不住信号**：SIGINT/SIGTERM 直接接管，所以这里另装
   `_emergency_restore`，用 signal 处理器还原并校验 md5。

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1176.py
"""
import hashlib
import os
import re
import signal
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
GUARD = os.path.join(ROOT, 'tests', 'check_startup_guards.py')

ACTIVE = []          # [(path, original_bytes, md5)]，供信号处理器还原


def md5(b):
    return hashlib.md5(b).hexdigest()


def _emergency_restore(*_a):
    for path, original, _ in list(ACTIVE):
        with open(path, 'wb') as fp:
            fp.write(original)
        print('\n[emrg] 已还原 %s' % os.path.relpath(path, ROOT))
    ACTIVE.clear()
    sys.exit(130)


signal.signal(signal.SIGINT, _emergency_restore)
signal.signal(signal.SIGTERM, _emergency_restore)


def run_guard():
    p = subprocess.run([PY, GUARD], cwd=ROOT, capture_output=True,
                       encoding='utf-8', errors='replace', timeout=600)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def mutate(path, old, new, marker, label):
    """改坏 → 跑守卫 → 断言"退出码非 0 且红在 marker 上" → 还原（md5 必须一致）。"""
    full = os.path.join(ROOT, path)
    with open(full, 'rb') as fp:
        original = fp.read()
    before = md5(original)
    text = original.decode('utf-8')

    n = text.count(old)
    if n != 1:
        print('  SKIP  %s：目标串出现 %d 次（要求恰好 1 次）' % (label, n))
        return False

    ACTIVE.append((full, original, before))
    try:
        with open(full, 'w', encoding='utf-8', newline='') as fp:
            fp.write(text.replace(old, new, 1))
        rc, out = run_guard()
    finally:
        with open(full, 'wb') as fp:
            fp.write(original)
        ACTIVE.remove((full, original, before))

    after = md5(open(full, 'rb').read())
    restored = (after == before)

    hit = re.search(r'FAIL\s+%s' % re.escape(marker), out) is not None
    good = (rc != 0) and hit and restored
    print('  %s  %s（rc=%s 命中=%s 还原=%s）'
          % ('HIT ' if good else 'MISS', label, rc, hit, restored))
    if not good:
        print('------- 守卫输出尾部 -------')
        print('\n'.join(out.splitlines()[-12:]))
    return good


def main():
    print('=' * 74)
    print('V11.76 假绿检验（逐条，单进程串行）')
    print('=' * 74)

    cases = [
        # A：删掉"0 字节"这道闸门
        ('web_service/db_guard.py',
         "    if size == 0:\n"
         "        return False, ('0 字节空文件：%s（这是 sqlite3 create 模式留下的空壳，'\n"
         "                       '不是数据库）' % path)\n",
         "    if False:\n        return False, 'disabled'\n",
         '§1.4', 'A 去掉 0 字节闸门'),

        # B：不调用 validate（回到"能启动的假服务"）
        ('web_service/web_api.py',
         "    _db_ok, _db_detail = db_guard.validate(args.db)",
         "    _db_ok, _db_detail = True, ''",
         '§2.1', 'B 跳过启动校验'),

        # C：只读退回 create 模式
        ('web_service/db_guard.py',
         "    return Path(os.path.abspath(path)).as_uri() + '?mode=ro'",
         "    return os.path.abspath(path)",
         '§3.1', 'C 只读退回可写'),

        # D：host 默认改回 0.0.0.0
        ('web_service/web_api.py',
         "parser.add_argument('--host', default='127.0.0.1',",
         "parser.add_argument('--host', default='0.0.0.0',",
         '§4.2', 'D host 默认 0.0.0.0'),

        # E：日志目录退回 CWD 相对
        ('web_service/web_api.py',
         "def setup_logging(log_dir=None,",
         "def setup_logging(log_dir='logs',",
         '§5.3', 'E 日志目录退回 CWD 相对'),

        # F：status 加回死字段
        ('web_service/web_api.py',
         "        'auth_required': False,",
         "        'api_key_configured': AI_HELPER is not None,"
         "\n        'auth_required': False,",
         '§6.2', 'F status 加回 api_key_configured'),

        # G：前端文案加回废弃参数
        ('frontend/vue_latest/js/ai-module.js',
         '本机 AI 由 Ollama 提供：先启动 <code>ollama serve</code>',
         '请加 <code>--api-key</code>：先启动 <code>ollama serve</code>',
         '§7.1', 'G 前端文案加回 --api-key'),
    ]

    results = []
    for path, old, new, marker, label in cases:
        results.append(mutate(path, old, new, marker, label))

    print('-' * 74)
    rc, out = run_guard()
    green = (rc == 0)
    print('  还原后守卫：%s（rc=%s）' % ('全绿' if green else '仍然红', rc))
    if not green:
        print('\n'.join(out.splitlines()[-10:]))

    total = len(results)
    hit = sum(1 for r in results if r)
    print('=' * 74)
    print('HIT %d/%d   还原后守卫%s' % (hit, total, '全绿' if green else '未恢复'))
    print('=' * 74)
    return 0 if (hit == total and green) else 1


if __name__ == '__main__':
    sys.exit(main())
