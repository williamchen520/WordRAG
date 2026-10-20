# -*- coding: utf-8 -*-
"""V11.81 第 5/5 项假绿检验：把「运行库依赖 / 安装包检测」一条条改坏，
看 `check_runtime_deps.py` 是否真的红。

## 5 个变异

| # | 改坏什么 | 期望打中 |
|---|---|---|
| A | 从 _internal 里挪走一个被依赖的 DLL（sqlite3.dll） | §1.7 零缺口 |
| B | 删掉 runtime_deps.json（清单没了） | §2.1 |
| C | 往安装包里塞 vc_redist（要提权） | §3.3 |
| D | 检测清单只剩一个 DLL（漏 vcruntime140_1） | §3.5 |
| E | 续行以 #13#10 开头（ISPP 当指令，编译失败） | §3.6 |

A 动的是**构建产物**（`build/windows/_out/...`，已被 .gitignore 忽略）：
用改名实现，且必须 `finally` 改回来 —— 产物不在 git 里，"改坏留在原地"没有
`git checkout` 可以救。B–E 动的是仓库里的文件，逐字节还原 + md5 复核。

⚠️ 一个一个跑（本仓库 V11.75 踩过：批量循环被 SIGTERM 杀在半路，
改坏留在生产代码里）。信号接管见 `_emergency_restore`。

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1181_deps.py
"""
import hashlib
import io
import os
import shutil
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_runtime_deps.py')
PY = sys.executable

ISS = os.path.join(ROOT, 'build', 'windows', 'etymology_rag.iss')
SNAPSHOT = os.path.join(ROOT, 'build', 'windows', 'runtime_deps.json')
INTERNAL = os.path.join(ROOT, 'build', 'windows', '_out', 'EtymologyRAG', '_internal')
VICTIM = os.path.join(INTERNAL, 'sqlite3.dll')
VICTIM_OFF = VICTIM + '.falsify_bak'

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
    # 构建产物：改名还原（它不在 git 里）
    try:
        if os.path.exists(VICTIM_OFF) and not os.path.exists(VICTIM):
            os.rename(VICTIM_OFF, VICTIM)
        elif os.path.exists(VICTIM_OFF) and os.path.exists(VICTIM):
            os.remove(VICTIM_OFF)
    except OSError as exc:                                # pragma: no cover
        sys.stderr.write('!! 还原 DLL 失败: %s\n' % exc)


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
    with io.open(path, encoding='utf-8-sig', newline='') as fp:
        src = fp.read()
    nl = '\r\n' if '\r\n' in src else '\n'
    old = old.replace('\r\n', '\n').replace('\n', nl)
    new = new.replace('\r\n', '\n').replace('\n', nl)
    assert src.count(old) == 1, '锚点命中 %d 次（期望 1）：%r' % (src.count(old), old[:70])
    with io.open(path, 'w', encoding='utf-8', newline='') as fp:
        fp.write(src.replace(old, new))


# ---------------------------------------------------------------------------
def mut_a():
    """把被依赖的 sqlite3.dll 挪走 —— 干净机器上 _sqlite3.pyd 就加载不了。"""
    assert os.path.isfile(VICTIM), '找不到 %s（先跑一次 PyInstaller）' % VICTIM
    os.rename(VICTIM, VICTIM_OFF)


def mut_b():
    """删掉快照 —— 「清单不是手抄的」这条判据就没有依据了。"""
    os.remove(SNAPSHOT)


def mut_c():
    """往安装包里塞 vc_redist —— 与 PrivilegesRequired=lowest 冲突。"""
    replace_text(ISS, '[Run]',
                 '[Run]\nFilename: "{tmp}\\vc_redist.x64.exe"; Parameters: "/quiet"')


def mut_d():
    """检测清单漏掉一个 DLL —— 恰好是 Win10 上最容易缺的那个。"""
    replace_text(ISS, "    if not RuntimeFilePresent('vcruntime140_1.dll') then\n"
                      "      Missing := Missing + '  vcruntime140_1.dll' + #13#10;",
                 "    // 假绿检验：漏检 vcruntime140_1.dll")


def mut_e():
    """把 + #13#10 挪到下一行行首 —— ISPP 当预处理指令，编译直接失败。"""
    replace_text(ISS, "Missing + #13#10 +",
                 "Missing +\n             #13#10 +")


MUTATIONS = [
    ('A', '挪走被依赖的 sqlite3.dll', mut_a, [], ('§1.7',)),
    ('B', '删掉 runtime_deps.json', mut_b, [SNAPSHOT], ('§2.1',)),
    ('C', '安装包塞 vc_redist', mut_c, [ISS], ('§3.3',)),
    ('D', '检测清单漏一个 DLL', mut_d, [ISS], ('§3.5',)),
    ('E', '续行以 #13#10 开头', mut_e, [ISS], ('§3.6',)),
]

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def main():
    print('=' * 74)
    print('_falsify_v1181_deps —— %d 个变异（运行库依赖 / 安装包检测）' % len(MUTATIONS))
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
        ok(same, '%s.3 逐字节还原（%s）' % (code, ', '.join(os.path.basename(p) for p in paths) or '产物已改回'))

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
