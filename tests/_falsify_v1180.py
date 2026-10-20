# -*- coding: utf-8 -*-
"""V11.80 假绿检验：把「前端离线自足」一条条改坏，看 check_offline_assets.py 是否**真的**红。

## 判据（两条都要满足，缺一算假绿）

1. **退出码翻转**：改坏后守卫必须非 0；
2. **打中预期断言**：输出里必须有一行 `FAIL` 含指定 §编号 —— 否则可能只是
   「文件被改崩了、守卫在别处顺手红」，那证明不了这条断言有独立力量。

每条变异后都必须**逐字节还原**（含"本来不存在的文件" → 还原成不存在）。

## 8 个变异

| # | 改坏什么 | 期望打中 |
|---|---|---|
| A | `index.html` 里 vue 改回 unpkg CDN | §1.1 |
| B | `index.html` 删掉 cytoscape 的 `<script>` | §4.1 / §5.1 |
| C | 删掉 `vendor/cytoscape.min.js` | §2.1 / §3.2 |
| D | `MANIFEST` 里 vue 的 sha256 改一位 | §3.3 |
| E | `vendor/` 里多扔一个未登记 `.js` | §4.2 |
| F | 把 `vue.global.prod.js` 覆盖成一段 HTML（模拟"下载到错误页"） | §3.3 / §3.4 |
| G | `style.css` 里加一条 `url(https://…)` | §1.2 |
| H | 两个 `<script>` 顺序对调 | §5.2 |
| I | 换库不换白名单：harness 的 `CY_LIB_VERSION` 改成 3.29.0 | §7.4 |

⚠️ 变异 G 是专门给 `§1.2` 造牙的：本仓库 `style.css` 目前**一个 `url()` 都没有**，
   不加这条的话"css 里 0 个外链"是**恒真断言**，等于没写。

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1180.py
"""
import hashlib
import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_offline_assets.py')
PY = sys.executable

IDX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
CSS = os.path.join(ROOT, 'frontend', 'vue_latest', 'css', 'style.css')
VENDOR = os.path.join(ROOT, 'frontend', 'vue_latest', 'vendor')
MANIFEST = os.path.join(VENDOR, 'MANIFEST.json')
VUE = os.path.join(VENDOR, 'vue.global.prod.js')
CY = os.path.join(VENDOR, 'cytoscape.min.js')
HARNESS = os.path.join(ROOT, 'tests', 'verify_frontend_headless.js')

_backup = {}


# ⚠️ V11.75 真实事故：一批变异被 SIGTERM 杀在半路，「已改坏、还没还原」。
#    `finally` 挡不住信号，所以这里用信号接管 + 逐字节还原。
def _restore_all():
    for path, blob in list(_backup.items()):
        try:
            if blob is None:                      # 本来不存在 → 还原成不存在
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, 'wb') as fp:
                    fp.write(blob)
        except OSError as exc:                    # pragma: no cover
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
    assert src.count(old) == 1, \
        '变异锚点命中 %d 次（期望 1）：%r' % (src.count(old), old[:70])
    with io.open(path, 'w', encoding='utf-8', newline='') as fp:
        fp.write(src.replace(old, new))


# ---------------------------------------------------------------------------
# 变异
# ---------------------------------------------------------------------------
def mut_a():
    replace_text(IDX, '<script src="vendor/vue.global.prod.js"></script>',
                 '<script src="https://unpkg.com/vue@3.5.44/dist/vue.global.prod.js"></script>')


def mut_b():
    replace_text(IDX, '    <script src="vendor/cytoscape.min.js"></script>\n', '')


def mut_c():
    os.remove(CY)


def mut_d():
    replace_text(MANIFEST, '"sha256": "e0a2a0866a8de8887542e24f3c218aad3d907b88f30966068792ba992296dc9f"',
                 '"sha256": "e0a2a0866a8de8887542e24f3c218aad3d907b88f30966068792ba992296dc9e"')


def mut_e():
    with io.open(os.path.join(VENDOR, 'old-cytoscape.js'), 'w', encoding='utf-8') as fp:
        fp.write('/* 手工扔进来的旧版本 */\n')


def mut_f():
    with io.open(VUE, 'w', encoding='utf-8', newline='') as fp:
        fp.write('<!DOCTYPE html><html><body>404 Not Found</body></html>\n')


def mut_g():
    with io.open(CSS, 'a', encoding='utf-8', newline='') as fp:
        fp.write('\n/* 假绿检验用 */\nbody { background: url(https://example.com/a.png); }\n')


def mut_h():
    replace_text(
        IDX,
        '    <script src="vendor/vue.global.prod.js"></script>\n'
        '    <script src="vendor/cytoscape.min.js"></script>',
        '    <script src="vendor/cytoscape.min.js"></script>\n'
        '    <script src="vendor/vue.global.prod.js"></script>')


def mut_i():
    replace_text(HARNESS, "const CY_LIB_VERSION = '3.28.1';",
                 "const CY_LIB_VERSION = '3.29.0';")


MUTATIONS = [
    ('A', 'vue 改回 unpkg CDN', mut_a, [IDX], '1', ('§1.1',)),
    ('B', '删掉 cytoscape 的 script', mut_b, [IDX], '4,5', ('§4.1', '§5.1')),
    ('C', '删掉 vendor/cytoscape.min.js', mut_c, [CY], '2,3', ('§2.1', '§3.2')),
    ('D', 'MANIFEST 的 sha256 改一位', mut_d, [MANIFEST], '3', ('§3.3',)),
    ('E', 'vendor 里多扔一个未登记 .js', mut_e, [os.path.join(VENDOR, 'old-cytoscape.js')],
     '4', ('§4.2',)),
    ('F', 'vue 文件被覆盖成 HTML 错误页', mut_f, [VUE], '3', ('§3.3', '§3.4')),
    ('G', 'style.css 里加一条外链 url()', mut_g, [CSS], '1', ('§1.2',)),
    ('H', '两个 script 顺序对调', mut_h, [IDX], '5', ('§5.2',)),
    ('I', '换库不换白名单（CY_LIB_VERSION 漂移）', mut_i, [HARNESS], '7', ('§7.4',)),
]

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def main():
    print('=' * 74)
    print('_falsify_v1180 —— 8 个变异，每个都要「退出码翻转 + 打中预期断言 + 逐字节还原」')
    print('=' * 74)

    # 基线：不干净就不许开始（否则分不清是谁红的）
    base = subprocess.run([PY, GUARD], capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=300)
    ok(base.returncode == 0, '基线（全部 6 节）本来就是绿的（exit=%d）' % base.returncode)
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
