# -*- coding: utf-8 -*-
"""V11.82 第 2 项假绿检验：把「作者签名（暗码）」一条条改坏，
看 `check_watermark.py` 是否真的红。

## 7 个变异

| # | 改坏什么 | 期望打中 | 说明 |
|---|---|---|---|
| A | 签名里把 W 改成 R（`.--` → `.-.`） | §2.3 | 手改一个字母 = 溯源能力悄悄丢一半 |
| B | 删掉 index.html 的 `<meta name="etym-signature">` | §3.1 | 抄前端那条路上没有签名了 |
| C | meta 内容改一个字符 | §3.2 | 两个载体不一致 |
| D | .spec 的 `Comments` 行删掉 | §3.4 | exe 里就没有签名了 |
| E | 把 ID 写死成常量 | §1.3 | 「改了码、没改 ID」从此无人发现 |
| F | launcher 里去掉 `import watermark` | §3.8 | PyInstaller 不会收它，产物里搜不到 |
| G | 往某个前端 js 里塞一份签名 | §5.2 | 散落 = 暗码变明码（会被渲染/打印） |

⚠️ 一个一个跑（本仓库 V11.75 踩过：批量循环被 SIGTERM 杀在半路，
改坏留在生产代码里）。信号接管见 `_emergency_restore`。

⚠️ 别在 PyInstaller 跑的时候跑这个 —— 它改的是 `web_service/*.py`，
正在进行的打包会读到改坏的源码。

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1182.py
"""
import hashlib
import io
import os
import re
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_watermark.py')
PY = sys.executable

WM_PY = os.path.join(ROOT, 'web_service', 'watermark.py')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
SPEC = os.path.join(ROOT, 'build', 'windows', 'etymology_rag.spec')
LAUNCHER = os.path.join(ROOT, 'web_service', 'launcher.py')
UTILS_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'utils.js')

_backup = {}


def _restore_all():
    for path, blob in list(_backup.items()):
        try:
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
    with open(path, 'rb') as fp:
        blob = fp.read()
    _backup[path] = blob
    return hashlib.md5(blob).hexdigest()


def md5_of(path):
    with open(path, 'rb') as fp:
        return hashlib.md5(fp.read()).hexdigest()


def replace_text(path, old, new, expect=1):
    with io.open(path, encoding='utf-8', newline='') as fp:
        src = fp.read()
    nl = '\r\n' if '\r\n' in src else '\n'
    old = old.replace('\r\n', '\n').replace('\n', nl)
    new = new.replace('\r\n', '\n').replace('\n', nl)
    n = src.count(old)
    assert n == expect, '锚点命中 %d 次（期望 %d）：%r' % (n, expect, old[:70])
    with io.open(path, 'w', encoding='utf-8', newline='') as fp:
        fp.write(src.replace(old, new))


def marker_text():
    """从 watermark.py 里把签名原样取出来（变异 G 要用）。"""
    with io.open(WM_PY, encoding='utf-8', newline='') as fp:
        src = fp.read()
    m = re.search(r'^MARKER\s*=\s*\((.*?)\)', src, re.S | re.M)
    assert m, '取不到 MARKER'
    return ''.join(re.findall(r"'([^']*)'", m.group(1)))


# ---------------------------------------------------------------------------
def mut_a():
    """签名末尾的 W（.--）改成 R（.-.）—— 解出来变成 TRAVELER CHENR。"""
    replace_text(WM_PY, "-.-. .... . -. .--'", "-.-. .... . -. .-.'")


def mut_b():
    """删掉 meta —— 前端这条泄露路径就没有溯源了。"""
    with io.open(INDEX, encoding='utf-8', newline='') as fp:
        src = fp.read()
    m = re.search(r'[ \t]*<meta\s+name="etym-signature"[^>]*>\r?\n', src)
    assert m, '找不到 meta 行'
    with io.open(INDEX, 'w', encoding='utf-8', newline='') as fp:
        fp.write(src[:m.start()] + src[m.end():])


def mut_c():
    """meta 里改一个字符 —— 两个载体不一致（改一处忘一处的典型）。"""
    mk = marker_text()
    replace_text(INDEX, 'content="%s"' % mk, 'content="%s"' % (mk[:-2] + '.-'))


def mut_d():
    """去掉 Comments 字段 —— exe 的版本资源里就没有签名了。"""
    replace_text(SPEC, "      StringStruct('Comments', '%(wm)s'),\n", '')


def mut_e():
    """ID 写成常量 —— 从此「MARKER 改了、ID 没改」没人发现。"""
    replace_text(WM_PY,
                 "ID = hashlib.sha256(MARKER.encode('utf-8')).hexdigest()[:12]",
                 "ID = 'f8d4bd0364f5'")


def mut_f():
    """去掉 launcher 里的 import —— PyInstaller 静态分析收不到这个模块。"""
    replace_text(LAUNCHER,
                 "import watermark  # noqa: E402  （V11.82：作者签名；import 在这里 = 它一定会被收进产物）",
                 "# 假绿检验：不再 import watermark")


def mut_g():
    """把签名塞进一个前端 js —— 暗码散落成明码。"""
    mk = marker_text()
    replace_text(UTILS_JS, "/**\n * utils.js（V11.7 模块化拆分）",
                 "// %s\n/**\n * utils.js（V11.7 模块化拆分）" % mk)


MUTATIONS = [
    ('A', '签名里 W 改成 R', mut_a, [WM_PY], ('§2.3',)),
    ('B', '删掉 index.html 的 meta', mut_b, [INDEX], ('§3.1',)),
    ('C', 'meta 内容改一个字符', mut_c, [INDEX], ('§3.2',)),
    ('D', '.spec 去掉 Comments', mut_d, [SPEC], ('§3.4',)),
    ('E', 'ID 写成常量', mut_e, [WM_PY], ('§1.3',)),
    ('F', 'launcher 不 import watermark', mut_f, [LAUNCHER], ('§3.8',)),
    ('G', '签名散落到前端 js', mut_g, [UTILS_JS], ('§5.2',)),
]

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def main():
    print('=' * 74)
    print('_falsify_v1182 —— %d 个变异（作者签名 / 暗码）' % len(MUTATIONS))
    print('=' * 74)

    base = subprocess.run([PY, GUARD], capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=600)
    ok(base.returncode == 0, '基线本来就是绿的（exit=%d）' % base.returncode)
    if base.returncode != 0:
        for line in (base.stdout or '').splitlines():
            if 'FAIL' in line:
                print('    基线红：' + line.strip()[:110])
        return 1

    for code, title, func, paths, markers in MUTATIONS:
        print('\n--- %s  %s ---' % (code, title))
        before = dict((p, snapshot(p)) for p in paths)
        try:
            func()
            r = subprocess.run([PY, GUARD], capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=600)
            out = (r.stdout or '') + (r.stderr or '')
            hit = [ln for ln in out.splitlines()
                   if 'FAIL' in ln and any(m in ln for m in markers)]
            ok(r.returncode != 0, '%s.1 退出码翻转（exit=%d）' % (code, r.returncode))
            ok(bool(hit), '%s.2 打中预期断言 %s（%s）'
               % (code, '/'.join(markers), hit[0].strip()[:80] if hit else '没命中'))
            if not hit:
                for line in out.splitlines()[-10:]:
                    print('      | ' + line[:110])
        finally:
            _restore_all()

        same = all(md5_of(p) == before[p] for p in paths)
        ok(same, '%s.3 逐字节还原（%s）'
           % (code, ', '.join(os.path.basename(p) for p in paths)))

    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d' % (len(PASS), len(FAIL)))
    print('=' * 74)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:                              # pragma: no cover
        import traceback
        traceback.print_exc()
        _restore_all()
        print('!! 脚本自己崩了（已还原）：%s' % exc)
        sys.exit(1)
