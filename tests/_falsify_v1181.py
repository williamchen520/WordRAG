# -*- coding: utf-8 -*-
"""V11.81 第 1/5 项假绿检验：把「崩溃留遗言」一条条改坏，看 check_defense.py 是否真的红。

## 判据（与 v1180 同一套）

1. **退出码翻转**：改坏后守卫必须非 0；
2. **打中预期断言**：输出里必须有一行 `FAIL` 含指定 §编号。

每条变异后**逐字节还原**（信号接管，见 `_emergency_restore`：
V11.75 出现过「被 SIGTERM 杀在半路，改坏留在生产代码里」）。

## 8 个变异

| # | 改坏什么 | 跑哪节 | 期望打中 |
|---|---|---|---|
| A | `install()` 挪到 `import web_api` 之后 | §1 | §1.11 |
| B | 去掉 SystemExit / KeyboardInterrupt 的放过 | §2 | §2.4 |
| C | 关掉同堆栈去重 | §2 | §2.2 / §2.3b |
| D | 关掉大小轮转 | §2 | §2.7 |
| E | 500 钩子改成自己造一个响应（丢掉 Flask 原响应） | §1 | §1.16 |
| F | 不接 `threading.excepthook` | §1 | §1.3 |
| G | 在 crashlog 里读一次 `__file__` | §1 | §1.8 |
| H | `__main__` 兜底不再问 `is_installed()`（会弹两次窗） | §1 | §1.13 |

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1181.py
"""
import hashlib
import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_defense.py')
PY = sys.executable

CRASHLOG = os.path.join(ROOT, 'web_service', 'crashlog.py')
LAUNCHER = os.path.join(ROOT, 'web_service', 'launcher.py')
WEB_API = os.path.join(ROOT, 'web_service', 'web_api.py')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
AI_SETTINGS_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'ai-settings-module.js')

_backup = {}


def _restore_all():
    for path, blob in list(_backup.items()):
        try:
            if blob is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, 'wb') as fp:
                    fp.write(blob)
        except OSError as exc:                            # pragma: no cover
            sys.stderr.write('!! 还原失败 %s: %s\n' % (path, exc))
    _backup.clear()


def _emergency_restore(signum, frame):
    _restore_all()
    sys.stderr.write('\n!! 收到信号 %d，已按备份还原\n' % signum)
    sys.exit(130)


signal.signal(signal.SIGINT, _emergency_restore)
signal.signal(signal.SIGTERM, _emergency_restore)


def snapshot(path):
    if os.path.exists(path):
        with open(path, 'rb') as fp:
            blob = fp.read()
        _backup[path] = blob
        return hashlib.md5(blob).hexdigest()
    _backup[path] = None
    return '(不存在)'


def md5_of(path):
    if not os.path.exists(path):
        return '(不存在)'
    with open(path, 'rb') as fp:
        return hashlib.md5(fp.read()).hexdigest()


def replace_text(path, old, new):
    with io.open(path, encoding='utf-8', newline='') as fp:
        src = fp.read()
    # ⚠️ 本仓库的 .py 是 CRLF（`newline=''` 读出来带 \r\n），而本脚本里的锚点
    #    是按 LF 写的 —— 不归一化就会出现「锚点命中 0 次」这种假故障。
    nl = '\r\n' if '\r\n' in src else '\n'
    old = old.replace('\r\n', '\n').replace('\n', nl)
    new = new.replace('\r\n', '\n').replace('\n', nl)
    assert src.count(old) == 1, \
        '变异锚点命中 %d 次（期望 1）：%r' % (src.count(old), old[:70])
    with io.open(path, 'w', encoding='utf-8', newline='') as fp:
        fp.write(src.replace(old, new))


# ---------------------------------------------------------------------------
# 变异
# ---------------------------------------------------------------------------
def mut_a():
    """install 挪到 import web_api 之后 —— 启动期异常就一条都留不下。"""
    replace_text(LAUNCHER, 'crashlog.install(notify=_alert)',
                 'pass  # 假绿检验：把 install 挪到 main() 里')
    replace_text(LAUNCHER, '    import web_api\n    web_api.main()',
                 '    import web_api\n    crashlog.install(notify=_alert)\n    web_api.main()')


def mut_b():
    replace_text(CRASHLOG,
                 'issubclass(exc_type, SystemExit) or issubclass(exc_type, KeyboardInterrupt)):',
                 'False):')


def mut_c():
    replace_text(CRASHLOG,
                 '            if _seen_recently(sig):\n                return None',
                 '            if False:  # 假绿检验：去重关掉\n                return None')


def mut_d():
    replace_text(CRASHLOG,
                 '        if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:',
                 '        if False:  # 假绿检验：轮转关掉')


def mut_e():
    replace_text(WEB_API, '        return err.get_response()',
                 "        return 'Internal Server Error', 500  # 假绿检验：丢了 Flask 原响应")


def mut_f():
    replace_text(CRASHLOG, '            threading.excepthook = _thread_excepthook',
                 '            pass  # 假绿检验：子线程异常不接')


def mut_g():
    replace_text(CRASHLOG, 'MAX_BYTES = 1024 * 1024',
                 'MAX_BYTES = 1024 * 1024\n_P = os.path.abspath(__file__)  # 假绿检验：多读一处 __file__')


def mut_h():
    replace_text(LAUNCHER, '        if not crashlog.is_installed():',
                 '        if True:  # 假绿检验：兜底也弹窗 → 两次窗')


def mut_i():
    """前端偷偷写死阈值 —— 这正是"两边各一份"的开端。"""
    replace_text(AI_SETTINGS_JS, "(s.min_local_ai_gb || '?')",
                 '(s.min_local_ai_gb || 16)')


def mut_j():
    """版本闸门挪到装载数据目录之后：Win7 上会先去找词库再来报错。"""
    replace_text(
        LAUNCHER,
        "    if not opts['selftest'] and not sysenv.windows_ok():\n"
        "        _alert('系统版本过低',\n"
        "               '本程序需要 Windows 10 或更高版本。\\n\\n'\n"
        "               '当前系统：%s\\n\\n请升级系统后重试。' % sysenv.windows_text())\n"
        "        return 5\n"
        "\n"
        "    data_dir = apply_data_dir(opts.get('data_dir'))",
        "    data_dir = apply_data_dir(opts.get('data_dir'))\n"
        "\n"
        "    if not opts['selftest'] and not sysenv.windows_ok():\n"
        "        return 5")


def mut_k():
    """open-folder 的白名单失效 = 本地任意目录都能被打开。"""
    replace_text(WEB_API, '    if which not in targets:',
                 '    if False:  # 假绿检验：白名单失效')


def mut_l():
    """前端不再绑定门禁（用户能在 8 GB 机器上选中本地模型）。"""
    replace_text(INDEX, ':disabled="!localAiAllowed"',
                 'data-disabled="!localAiAllowed"')



MUTATIONS = [
    ('A', 'install 挪到 import web_api 之后', mut_a, [LAUNCHER], '1', ('§1.11',)),
    ('B', '不再放过 SystemExit', mut_b, [CRASHLOG], '2', ('§2.4',)),
    ('C', '关掉同堆栈去重', mut_c, [CRASHLOG], '2', ('§2.2', '§2.3b')),
    ('D', '关掉大小轮转', mut_d, [CRASHLOG], '2', ('§2.7',)),
    ('E', '500 钩子丢掉 Flask 原响应', mut_e, [WEB_API], '1', ('§1.16',)),
    ('F', '不接 threading.excepthook', mut_f, [CRASHLOG], '1', ('§1.3',)),
    ('G', 'crashlog 里多读一处 __file__', mut_g, [CRASHLOG], '1', ('§1.8',)),
    ('H', '__main__ 兜底会弹第二次窗', mut_h, [LAUNCHER], '1', ('§1.13',)),
    ('I', '前端偷偷写死阈值 16', mut_i, [AI_SETTINGS_JS], '3', ('§3.19',)),
    ('J', '版本闸门挪到装载数据目录之后', mut_j, [LAUNCHER], '3', ('§3.9',)),
    ('K', 'open-folder 白名单失效', mut_k, [WEB_API], '3', ('§3.15',)),
    ('L', '前端不再绑定门禁', mut_l, [INDEX], '3', ('§3.16',)),
]

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def main():
    print('=' * 74)
    print('_falsify_v1181 —— %d 个变异，每个都要「退出码翻转 + 打中预期断言 + 逐字节还原」'
          % len(MUTATIONS))
    print('=' * 74)

    base = subprocess.run([PY, GUARD], capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=600)
    ok(base.returncode == 0, '基线（§1+§2）本来就是绿的（exit=%d）' % base.returncode)
    if base.returncode != 0:
        for line in (base.stdout or '').splitlines():
            if 'FAIL' in line:
                print('    基线红：' + line.strip()[:110])
        return 1

    for code, title, func, paths, only, markers in MUTATIONS:
        print('\n--- %s  %s ---' % (code, title))
        before = dict((p, snapshot(p)) for p in paths)
        try:
            func()
            r = subprocess.run([PY, GUARD, '--only', only],
                               capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=600)
            out = (r.stdout or '') + (r.stderr or '')
            hit = [ln for ln in out.splitlines()
                   if 'FAIL' in ln and any(m in ln for m in markers)]
            ok(r.returncode != 0, '%s.1 退出码翻转（exit=%d）' % (code, r.returncode))
            ok(bool(hit), '%s.2 打中预期断言 %s（%s）'
               % (code, '/'.join(markers),
                  hit[0].strip()[:80] if hit else '没命中'))
            if not hit:
                for line in out.splitlines()[-12:]:
                    print('      | ' + line[:110])
        finally:
            _restore_all()

        same = all(md5_of(p) == before[p] for p in paths)
        ok(same, '%s.3 逐字节还原（%s）'
           % (code, ', '.join('%s=%s' % (os.path.basename(p), before[p][:8]) for p in paths)))

    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d' % (len(PASS), len(FAIL)))
    for f in FAIL:
        print('  ✗ %s' % f)
    print('=' * 74)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    finally:
        _restore_all()
