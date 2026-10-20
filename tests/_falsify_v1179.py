# -*- coding: utf-8 -*-
"""V11.79 假绿检验：把「AI 设置」前端的三条边界逐个改坏，看守卫是否**真的**红。

## 判据（两条都要满足，缺一算假绿）

1. **退出码翻转**：改坏后 `check_ai_settings_frontend.py` 必须非 0；
2. **打中预期断言**：输出里必须有一行 `FAIL` 含指定 §编号 —— 否则可能是
   「改坏把文件改坏了、守卫在别处顺手红」，那证明不了这条断言有独立力量。

每条变异后 `md5` 必须逐字节还原（还原失败 = 改坏留在生产代码里，比假绿更糟）。

## 10 个变异

| # | 改坏什么 | 期望打中 |
|---|---|---|
| A | 「测试连接」不再带 `persist:false`（等于偷偷保存） | §8.2 |
| B | 掩码写成假 key `sk-123456` | §7.3 |
| C | 模板里加 `{{ aiSettings.apiKey }}` 回显 | §5.1 |
| D | `AIConfigAPI.getConfig` 改打外网地址 | §1.1 |
| E | 「清除配置」夹带 `online: {…}` | §9.4 |
| F | 模块里加一句直连第三方 `fetch` | §6.1 |
| G | 预设表之外再写一个厂商地址 | §3.1 |
| H | 模板里把「保存」按钮的 click 改名 | §10.1 |
| I | 掩码改成 `apiKey.slice(0,4)`（假想前端有真 key） | §7.1/§7.4 |
| J | key 输入框改回 `type="text"` | §5.3 |

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1179.py
"""
import hashlib
import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_ai_settings_frontend.py')
PY = sys.executable

_backup = {}


# ⚠️ V11.75 真实事故：一批变异被 SIGTERM 杀在半路，「已改坏、还没还原」。
#    `finally` 挡不住信号，所以这里用信号接管 + 逐字节还原。
def _restore_all():
    for path, blob in list(_backup.items()):
        try:
            with open(path, 'wb') as fp:
                fp.write(blob)
        except OSError as exc:                       # pragma: no cover
            sys.stderr.write('!! 还原失败 %s: %s\n' % (path, exc))
    _backup.clear()


def _emergency_restore(signum, frame):
    _restore_all()
    sys.stderr.write('\n!! 收到信号 %d，已按备份还原\n' % signum)
    sys.exit(130)


signal.signal(signal.SIGINT, _emergency_restore)
signal.signal(signal.SIGTERM, _emergency_restore)


def md5(blob):
    return hashlib.md5(blob).hexdigest()


def snapshot(path):
    with open(path, 'rb') as fp:
        blob = fp.read()
    _backup[path] = blob
    return md5(blob)


def mutate(path, old, new):
    with io.open(path, encoding='utf-8', newline='') as fp:
        src = fp.read()
    assert src.count(old) == 1, \
        '变异锚点命中 %d 次（期望 1）：%r' % (src.count(old), old[:70])
    with io.open(path, 'w', encoding='utf-8', newline='') as fp:
        fp.write(src.replace(old, new))


MOD = os.path.join('frontend', 'vue_latest', 'js', 'ai-settings-module.js')
API = os.path.join('frontend', 'vue_latest', 'js', 'api.js')
IDX = os.path.join('frontend', 'vue_latest', 'index.html')

MUTATIONS = [
    ('A', '测试连接漏 persist:false（等于偷偷保存）',
     MOD,
     "        var body = _buildBody(false);\n"
     "        body.persist = false;\n",
     "        var body = _buildBody(false);\n",
     '8', ('§8.2',)),

    ('B', '掩码写成假 key',
     MOD,
     "    var MASK = '\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022';\n",
     "    var MASK = 'sk-123456';\n",
     '7', ('§7.3',)),

    ('C', '模板里回显 key',
     IDX,
     '<span class="as-v as-mask">{{ aiSettingsSummary.keyText }}</span>',
     '<span class="as-v as-mask">{{ aiSettingsSummary.keyText }}{{ aiSettings.apiKey }}</span>',
     '5', ('§5.1',)),

    ('D', 'getConfig 改打外网地址',
     API,
     "        return fetch(API_BASE + '/api/ai/config').then(function(response) {\n",
     "        return fetch('https://api.deepseek.com/v1/models').then(function(response) {\n",
     '1', ('§1.1',)),

    ('E', '清除配置夹带 online',
     MOD,
     "        AIConfigAPI.saveConfig({ mode: 'auto', clear_key: true }).then(function(data) {\n",
     "        AIConfigAPI.saveConfig({ mode: 'auto', clear_key: true,"
     " online: { base_url: 'x' } }).then(function(data) {\n",
     '9', ('§9.4',)),

    ('F', '模块里直连第三方',
     MOD,
     "    var trim = function(s) { return (s === null || s === undefined) ? '' : String(s).trim(); };\n",
     "    fetch('https://api.openai.com/v1/chat/completions');\n"
     "    var trim = function(s) { return (s === null || s === undefined) ? '' : String(s).trim(); };\n",
     '6', ('§6.1',)),

    ('G', '预设表之外再写一个厂商地址',
     MOD,
     "    var trim = function(s) { return (s === null || s === undefined) ? '' : String(s).trim(); };\n",
     "    var VENDOR_FALLBACK = 'https://api.openai.com/v1';\n"
     "    var trim = function(s) { return (s === null || s === undefined) ? '' : String(s).trim(); };\n",
     '3', ('§3.1',)),

    ('H', '保存按钮的 click 改名',
     IDX,
     '@click="saveAISettings"',
     '@click="saveAISettingsTypo"',
     '10', ('§10.1',)),

    ('I', '掩码改成从 key 上截（假想前端有真 key）',
     MOD,
     "    var MASK = '\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022';\n",
     "    var MASK = aiSettings.apiKey.slice(0, 4);\n",
     '7', ('§7.1', '§7.4')),

    ('J', 'key 输入框改回明文',
     IDX,
     'class="ai-settings-input as-grow" type="password"',
     'class="ai-settings-input as-grow" type="text"',
     '5', ('§5.4',)),
]

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def main():
    print('=' * 74)
    print('_falsify_v1179 —— 10 个变异，每个都要「退出码翻转 + 打中预期断言 + md5 还原」')
    print('=' * 74)

    # 基线：不干净就不许开始（否则分不清是谁红的）
    base = subprocess.run([PY, GUARD], capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=300)
    ok(base.returncode == 0, '基线（全部 10 节）本来就是绿的（exit=%d）' % base.returncode)
    if base.returncode != 0:
        for line in (base.stdout or '').splitlines():
            if 'FAIL' in line:
                print('    基线红：' + line.strip()[:110])
        return 1

    for code, title, fname, old, new, only, markers in MUTATIONS:
        path = os.path.join(ROOT, fname)
        print('\n--- %s  %s（%s）---' % (code, title, os.path.basename(fname)))
        before = snapshot(path)
        try:
            mutate(path, old, new)
            r = subprocess.run([PY, GUARD, '--only', only],
                               capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=300)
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

        with open(path, 'rb') as fp:
            after = md5(fp.read())
        ok(after == before, '%s.3 md5 逐字节还原（%s → %s）'
           % (code, before[:8], after[:8]))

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
