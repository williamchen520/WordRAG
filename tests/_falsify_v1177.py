# -*- coding: utf-8 -*-
"""V11.77 假绿检验：把 paths 收敛逐个改坏，看 `check_paths.py` 是否**真的**红。

## 判据（两条都要满足，缺一算"假绿"）

1. **退出码翻转**：改坏后 `check_paths.py` 必须非 0；
2. **打中预期断言**：输出里必须有一行 `✗` 含指定的 §编号 ——
   否则可能是"变异把代码搞崩了、守卫在别处顺手红"，那证明不了这条断言有独立力量。

每条变异后 `md5` 必须逐字节还原（还原失败 = 生产代码留在改坏状态，比假绿更糟）。

## 为什么要 `--only`

只跑**该负责的章节**。跑全套也能红，但红了之后说不清是这一节抓到的、
还是别的节顺手抓到的。缩小到单节，证据才干净。

## 8 个变异

| # | 改坏什么 | 期望打中 |
|---|---|---|
| A | 某个小库恢复 `dirname(dirname(abspath(__file__)))` | §1.1 / §1.2 |
| B | 单词本默认路径改回 `data/`（不落用户目录） | §6.2 |
| C | `DEFAULT_LOG_DIR` 改回资源目录下的 `logs/` | §7.3 / §7.4 |
| D | `paths.log_dir()` 改回 `resource_root()/logs` | §3.5 |
| E | 关掉老库接管 | §5.2 |
| F | 老库接管改成"总是覆盖" | §5.4 |
| G | 相对值不再报错（放过 CWD 补全） | §8.1 |
| H | 运行期字符串里加一个 `C:\\ProgramData` | §2.1 |

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1177.py
"""
import hashlib
import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, 'web_service')
GUARD = os.path.join(ROOT, 'tests', 'check_paths.py')
PY = sys.executable

_backup = {}          # path -> (bytes, md5)
_current = None


def _restore_all():
    """把**所有**改过的文件按字节还原（`finally` + 信号共用）。"""
    for path, (blob, _md5) in list(_backup.items()):
        try:
            with open(path, 'wb') as fp:
                fp.write(blob)
        except OSError as exc:                    # pragma: no cover
            sys.stderr.write('!! 还原失败 %s: %s\n' % (path, exc))
    _backup.clear()


def _emergency_restore(signum, frame):
    """`finally` 挡不住 SIGTERM —— V11.75 真的把一处改坏留在了生产代码里。"""
    _restore_all()
    sys.stderr.write('\n!! 收到信号 %d，已按备份还原\n' % signum)
    sys.exit(130)


signal.signal(signal.SIGINT, _emergency_restore)
signal.signal(signal.SIGTERM, _emergency_restore)


def md5(b):
    return hashlib.md5(b).hexdigest()


def snapshot(path):
    with open(path, 'rb') as fp:
        blob = fp.read()
    _backup[path] = (blob, md5(blob))
    return blob, md5(blob)


def mutate(path, old, new):
    with io.open(path, encoding='utf-8', newline='') as fp:
        s = fp.read()
    assert s.count(old) == 1, '变异锚点命中 %d 次（期望 1）：%s' % (s.count(old), old[:60])
    with io.open(path, 'w', encoding='utf-8', newline='') as fp:
        fp.write(s.replace(old, new))


MUTATIONS = [
    # 编号, 标题, 文件, old, new, 只跑哪节, 期望打中的断言（任一命中即可）
    ('A', '小库恢复自己推 __file__',
     'collocation.py',
     "    return paths.data_path('collocations.db')\n",
     "    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n"
     "    return os.path.join(root, 'data', 'collocations.db')\n",
     '1', ('§1.1', '§1.2')),

    ('B', '单词本默认路径改回 data/',
     'vocab_sync.py',
     "    return paths.user_db('vocab_user.db',\n"
     "                         legacy=paths.data_path('vocab_user.db'))\n",
     "    return paths.data_path('vocab_user.db')\n",
     '6', ('§6.2',)),

    ('C', 'DEFAULT_LOG_DIR 改回资源目录',
     'web_api.py',
     "DEFAULT_LOG_DIR = paths.log_dir()\n",
     "DEFAULT_LOG_DIR = os.path.join(paths.resource_root(), 'logs')\n",
     '7', ('§7.3', '§7.4')),

    ('D', 'paths.log_dir() 指向资源目录',
     'paths.py',
     "    path = os.path.join(user_dir(create=create), 'logs')\n",
     "    path = os.path.join(resource_root(), 'logs')\n",
     '3', ('§3.5',)),

    ('E', '关掉老库接管',
     'paths.py',
     "    if legacy and not os.path.exists(target):\n        _adopt_legacy(target, legacy)\n",
     "    if False and legacy and not os.path.exists(target):\n        _adopt_legacy(target, legacy)\n",
     '5', ('§5.2',)),

    ('F', '老库接管总是覆盖',
     'paths.py',
     "    if legacy and not os.path.exists(target):\n        _adopt_legacy(target, legacy)\n",
     "    if legacy:\n        _adopt_legacy(target, legacy)\n",
     '5', ('§5.4',)),

    ('G', '相对值不再报错',
     'paths.py',
     "    if not os.path.isabs(raw):\n",
     "    if False:\n",
     '8', ('§8.1',)),

    ('H', '运行期字符串里塞一个盘符',
     'paths.py',
     "APP_DIR_NAME = 'EtymologyRAG'\n",
     "APP_DIR_NAME = 'EtymologyRAG'\n_DRIVE_PROBE = 'C:\\\\ProgramData'\n",
     '2', ('§2.1',)),
]

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def main():
    print('=' * 74)
    print('_falsify_v1177 —— 8 个变异，每个都要「退出码翻转 + 打中预期断言 + md5 还原」')
    print('=' * 74)

    # 基线：不干净就不许开始（否则分不清是谁红的）
    base = subprocess.run([PY, GUARD, '--only', '1,2,3,5,6,8'],
                          capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=600)
    ok(base.returncode == 0, '基线（§1/2/3/5/6/8）本来就是绿的（exit=%d）'
       % base.returncode)
    if base.returncode != 0:
        for line in (base.stdout or '').splitlines():
            if '✗' in line:
                print('    基线红：' + line.strip()[:110])
        return 1

    for code, title, fname, old, new, only, markers in MUTATIONS:
        path = os.path.join(SERVICE, fname)
        print('\n--- %s  %s（%s）---' % (code, title, fname))
        _blob, before = snapshot(path)
        try:
            mutate(path, old, new)
            r = subprocess.run([PY, GUARD, '--only', only],
                               capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=600)
            out = (r.stdout or '') + (r.stderr or '')
            hit = [ln for ln in out.splitlines()
                   if '✗' in ln and any(m in ln for m in markers)]
            ok(r.returncode != 0, '%s.1 退出码翻转（exit=%d）' % (code, r.returncode))
            ok(bool(hit), '%s.2 打中预期断言 %s（%s）'
               % (code, '/'.join(markers), (hit[0].strip()[:80] if hit else '没命中')))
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
