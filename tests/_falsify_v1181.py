# -*- coding: utf-8 -*-
"""V11.81 假绿检验：把「崩溃留遗言 / 环境自检 / 免责声明」一条条改坏，
看 check_defense.py 是否真的红。

## 判据（与 v1180 同一套）

1. **退出码翻转**：改坏后守卫必须非 0；
2. **打中预期断言**：输出里必须有一行 `FAIL` 含指定 §编号。

每条变异后**逐字节还原**（信号接管，见 `_emergency_restore`：
V11.75 出现过「被 SIGTERM 杀在半路，改坏留在生产代码里」）。

## 31 个变异（A–L 是第 1/2 项，M–V 是第 3/5 项免责声明，W–AE 是第 4/5 项帮助页）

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
| I | 前端偷偷写死阈值 16 | §3 | §3.19 |
| J | 版本闸门挪到装载数据目录之后 | §3 | §3.9 |
| K | open-folder 白名单失效 | §3 | §3.15 |
| L | 前端不再绑定内存门禁 | §3 | §3.16 |
| M | 同意判据不看版本号 | §4 | §4.3 / §4.31 |
| N | 写盘失败改成往外抛 | §4 | §4.5 / §4.24 |
| O | `accepted` 用隐式真值 | §4 | §4.32 |
| P | POST 只判真值 | §4 | §4.11 |
| Q | 没写进去却报 `persisted=True` | §4 | §4.13 |
| R | 遮罩加了个关闭按钮 | §4 | §4.16 |
| S | 遮罩层级降到 AI 弹窗之下 | §4 | §4.19 |
| T | reactive 初值改成 true | §4 | §4.20 |
| U | `v-if` 改成 `v-show` | §4 | §4.14 |
| V | 挂载时不再问后端 | §4 | §4.23 |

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
CONSENT = os.path.join(ROOT, 'web_service', 'consent.py')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
AI_SETTINGS_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'ai-settings-module.js')
HELP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'help-module.js')
CSS = os.path.join(ROOT, 'frontend', 'vue_latest', 'css', 'style.css')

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


# ---------------------------------------------------------------------------
# V11.81 第 3/5 项：免责声明
# ---------------------------------------------------------------------------
def mut_m():
    """同意判据退化成「只看 accepted」，不看版本 —— 改文案就等于替老用户同意。"""
    replace_text(CONSENT, 'and accepted_version == DOC_VERSION',
                 'and True  # 假绿检验：不看版本号')


def mut_n():
    """写盘失败改成往外抛 —— 前端会拿到 500，然后被一个关不掉的弹窗锁死。"""
    replace_text(CONSENT, '    except OSError as exc:', '    except ZeroDivisionError as exc:')


def mut_o():
    """布尔判断改用隐式真值 —— `"accepted": "yes"` 也会被当成同意。"""
    replace_text(CONSENT, "(data.get('accepted') is True)",
                 "bool(data.get('accepted'))")


def mut_p():
    """POST 只判真值 —— 传 `"accepted": "yes"` 也能把同意写进去。"""
    replace_text(WEB_API, "    if body.get('accepted') is not True:",
                 "    if not body.get('accepted'):")


def mut_q():
    """明明没写进去，却回报 persisted=True —— 前端会直接放行且不补写。"""
    replace_text(WEB_API, "        'persisted': persisted,", "        'persisted': True,")


def mut_r():
    """给遮罩加一个关闭按钮 —— 免责声明变成随手能点掉的横幅。"""
    replace_text(INDEX, '<span class="consent-head-title">使用条款与免责声明</span>',
                 '<span class="consent-head-title">✕ 使用条款与免责声明</span>')


def mut_s():
    """遮罩的层级降到 AI 设置弹窗之下 —— 首次启动能绕过去点别的。"""
    replace_text(CSS, '    z-index: 20000;', '    z-index: 1000;')


def mut_t():
    """reactive 初值改成 true —— 无头回归里平白多出一层全屏遮罩。"""
    replace_text(APP_JS, '            needs: false,            // 要不要显示遮罩（后端说了算）',
                 '            needs: true,             // 假绿检验')


def mut_u():
    """v-if 改成 v-show —— 关掉之后遮罩还留在 DOM 里（能被脚本改回来）。"""
    replace_text(INDEX, 'class="consent-mask" v-if="consent.needs"',
                 'class="consent-mask" v-show="consent.needs"')


def mut_v():
    """写了模块却不在挂载时问一次 —— 永远不弹，等于没有免责声明。"""
    replace_text(APP_JS, '            if (ctx.loadConsent) ctx.loadConsent();',
                 '            // 假绿检验：不再问后端')


# ---------------------------------------------------------------------------
# V11.81 第 4/5 项：帮助与常见问题
# ---------------------------------------------------------------------------
def mut_w():
    """路径改成写死的环境变量 —— 打包后可改道，写死就等于给用户指个空目录。"""
    replace_text(HELP_JS, "        return p || ('（后端没有返回 ' + key + '）');",
                 "        return p || '%LOCALAPPDATA%/logs';  # 假绿检验")


def mut_x():
    """非法键不再提前 return —— 前端的纵深第一道没了。"""
    replace_text(HELP_JS, '        if (FOLDER_KEYS.indexOf(which) < 0) {',
                 '        if (false) {  # 假绿检验：不挡非法键')


def mut_y():
    """帮助页偷偷往 localStorage 里写东西 —— 它应该是只读模块。"""
    replace_text(HELP_JS, "        help.open = true;",
                 "        help.open = true;\n        localStorage.setItem('help', '1');  # 假绿检验")


def mut_z():
    """帮助层级降到 AI 设置之下 —— 从设置里点「看帮助」会被自己的弹窗盖住。"""
    replace_text(CSS, '    z-index: 3200;', '    z-index: 1000;')


def mut_aa():
    """帮助层级提到免责声明之上 —— 没同意条款时能绕过去。"""
    replace_text(CSS, '    z-index: 3200;', '    z-index: 30000;')


def mut_ab():
    """帮助正文里再写一份内存阈值 —— 后端改阈值后这句话就开始骗人。"""
    replace_text(HELP_JS,
                 "                '本地模型不可用不影响查词；也可以改用「在线服务」模式。'",
                 "                '本地模型需要 16 GB 以上内存。'\n"
                 "                + '本地模型不可用不影响查词；也可以改用「在线服务」模式。'")


def mut_ac():
    """帮助页绕过 api.js 自己拼请求 —— 出网面就从一处变成两处。"""
    replace_text(HELP_JS, '        SysInfoAPI.get().then(function(d) {',
                 "        fetch('/api/sysinfo').then(function(r) { return r.json(); })"
                 '.then(function(d) {')


def mut_ad():
    """模板里写死一段路径 —— 界面上就会出现一条通向空目录的路。"""
    replace_text(INDEX, '<div class="help-env-row" v-for="row in helpEnvRows" :key="row.k">',
                 '<!-- %LOCALAPPDATA% -->'
                 '<div class="help-env-row" v-for="row in helpEnvRows" :key="row.k">')


def mut_ae():
    """去掉「读到就缓存」—— 帮助页每开一次就打一次接口。"""
    replace_text(HELP_JS, '        if (!force && help.sys) return;',
                 '        if (false) return;  # 假绿检验：缓存关掉')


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
    # V11.81 第 3/5 项
    ('M', '同意判据不看版本号', mut_m, [CONSENT], '4', ('§4.3', '§4.31')),
    ('N', '写盘失败改成往外抛', mut_n, [CONSENT], '4', ('§4.5', '§4.24')),
    ('O', 'accepted 用隐式真值', mut_o, [CONSENT], '4', ('§4.32',)),
    ('P', 'POST 只判真值', mut_p, [WEB_API], '4', ('§4.11',)),
    ('Q', '没写进去却报 persisted=True', mut_q, [WEB_API], '4', ('§4.13',)),
    ('R', '遮罩加了个关闭按钮', mut_r, [INDEX], '4', ('§4.16',)),
    ('S', '遮罩层级降到 AI 弹窗之下', mut_s, [CSS], '4', ('§4.19',)),
    ('T', 'reactive 初值改成 true', mut_t, [APP_JS], '4', ('§4.20',)),
    ('U', 'v-if 改成 v-show', mut_u, [INDEX], '4', ('§4.14',)),
    ('V', '挂载时不再问后端', mut_v, [APP_JS], '4', ('§4.23',)),
    # V11.81 第 4/5 项
    ('W', '帮助页把路径写死', mut_w, [HELP_JS], '5', ('§5.4',)),
    ('X', '非法目录键不再挡', mut_x, [HELP_JS], '5', ('§5.8',)),
    ('Y', '帮助页往 localStorage 写字', mut_y, [HELP_JS], '5', ('§5.3',)),
    ('Z', '帮助层级降到 AI 设置之下', mut_z, [CSS], '5', ('§5.18',)),
    ('AA', '帮助层级提到免责声明之上', mut_aa, [CSS], '5', ('§5.19',)),
    ('AB', '帮助正文再写一份阈值', mut_ab, [HELP_JS], '5', ('§5.5',)),
    ('AC', '帮助页自己拼请求', mut_ac, [HELP_JS], '5', ('§5.6',)),
    ('AD', '模板里写死路径', mut_ad, [INDEX], '5', ('§5.14',)),
    ('AE', '去掉「读到就缓存」', mut_ae, [HELP_JS], '5', ('§5.27',)),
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
