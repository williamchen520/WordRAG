# -*- coding: utf-8 -*-
"""V11.85（MSIX 打包）的假绿检验：每个变异必须让 `check_msix.py` 变红，
且打中**该红的那条**断言。

为什么这一版特别需要它：MSIX 的失败**全部发生在别人的机器上**
（装不上 / 点图标没反应 / 词库找不到）。本机没有管理员权限，装不了包，
所以「守卫绿了」不能只靠肉眼 —— 必须能证明判据真的会红。

十一个变异，覆盖五类失效：
  · 身份错（Publisher 写死 / 包名非法）
  · 清单错（EntryPoint 不是 FullTrust / 最低系统不一致 / 注释里出现 `--`）
  · 资产错（清单引用与生成器清单不一致）
  · 脚本纪律破（用 rmtree / 未签名包不带 -unsigned）
  · 词库落点错（候选顺序颠倒）

跑法：./venv_rag/Scripts/python.exe tests/_falsify_v1185.py
"""
from __future__ import print_function

import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

GUARD = os.path.join(ROOT, 'tests', 'check_msix.py')
TPL = os.path.join(ROOT, 'build', 'windows', 'msix', 'AppxManifest.xml.in')
IDENT = os.path.join(ROOT, 'build', 'windows', 'msix', 'identity.json')
GEN = os.path.join(ROOT, 'build', 'windows', 'msix', 'gen_assets.py')
MAKE = os.path.join(ROOT, 'build', 'windows', 'make_msix.py')
LAUNCH = os.path.join(ROOT, 'web_service', 'launcher.py')
INSTALL = os.path.join(ROOT, 'build', 'windows', 'msix', 'install_dev.ps1')
APPJS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')

_BACKUP = {}
HITS = []
MISSES = []
SKIPS = []


def read_bytes(p):
    with io.open(p, 'rb') as fh:
        return fh.read()


def replace_text(p, old, new, count=1, encoding='utf-8'):
    if p not in _BACKUP:
        _BACKUP[p] = read_bytes(p)
    with io.open(p, encoding=encoding, newline='') as fh:
        s = fh.read()
    # 与共享驱动器 _falsify_v1126.run_checks 一致：锚点按 LF 写，盘上可能是 CRLF
    # （core.autocrlf=true）。先归一成 LF 再比，改完按原换行符写回。
    crlf = '\r\n' in s
    norm = s.replace('\r\n', '\n')
    n = norm.count(old)
    assert n == count, '%s：锚点命中 %d 次（期望 %d）：%r' % (
        os.path.basename(p), n, count, old[:60])
    patched = norm.replace(old, new)
    if crlf:
        patched = patched.replace('\n', '\r\n')
    with io.open(p, 'w', encoding=encoding, newline='') as fh:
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
    """清单里的 Publisher 写死，不再来自 identity.json —— 换证书时必漏改。"""
    # 注意写死的值必须与 identity.json 里那个**不同**：
    # 第一版写的就是同一个 CN，于是清单和配置仍然一致，守卫当然绿 —— 假绿。
    replace_text(TPL, 'Publisher="{{PUBLISHER}}"',
                 'Publisher="CN=Somebody Else"')


def mut_b():
    """EntryPoint 改成 UWP 入口 —— 装完点图标什么都不会发生。

    锚点用 `\n`：清单模板是 LF（脚本生成的 AppxManifest 才是 CRLF）。
    第一版这里写了 `\r\n`，锚点一次都没命中，变异直接报「本身出错」。
    """
    replace_text(TPL, 'EntryPoint="Windows.FullTrustApplication">\n      <uap:VisualElements',
                 'EntryPoint="App">\n      <uap:VisualElements')


def mut_c():
    """最低系统版本与 Inno 安装包不一致（两套安装包支持的系统不一样）。"""
    replace_text(TPL, 'MinVersion="{{MIN_VERSION}}"', 'MinVersion="10.0.10240.0"')


def mut_d():
    """注释里写回两个连续短横线 —— makeappx 报 C00CEE23，打包直接停。"""
    replace_text(TPL, '（注意：本段注释里同样不能出现两个连续短横线，见文件头第 2 条说明）。',
                 '（跑 --selftest 即可。注意：注释里不能出现两个连续短横线）。')


def mut_e():
    """生成器多要一个清单没引用的资产 —— 装的时候 0x80073CF3 找不到图标。"""
    replace_text(GEN, "TARGETS = {\n    'Square44x44Logo.png': 44,",
                 "TARGETS = {\n    'Square71x71Logo.png': 71,\n    'Square44x44Logo.png': 44,")


def mut_f():
    """词库候选顺序颠倒 —— 便携版会被用户目录里一个旧的词库抢走。

    锚点只取**一行**：`launcher.py` 是 CRLF，多行锚点里的 `\n` 对不上
    （第一版就是这样误报成「变异本身出错」）。把遍历方向反过来的效果相同。
    """
    replace_text(LAUNCH, "        for cand in cands:",
                 "        for cand in reversed(cands):")


def mut_g():
    """打包脚本用 rmtree 清 staging —— 沙箱会拦，而且顺手删掉不该删的东西就没得查了。"""
    replace_text(MAKE, "    stale = _sync_clean(STAGE, want)",
                 "    import shutil as _sh\n    _sh.rmtree(STAGE, ignore_errors=True)\n"
                 "    stale = _sync_clean(STAGE, want)")


def mut_h():
    """未签名的包不再带 -unsigned —— 试出来的包会被当成分发件。"""
    replace_text(MAKE, "    tags = ('-withdata' if args.with_data else '') + ('-unsigned' if args.no_sign else '')",
                 "    tags = ('-withdata' if args.with_data else '') + ''")


def mut_i():
    """包名里塞下划线 —— MSIX 只认字母/数字/点/短横。"""
    replace_text(IDENT, '"name": "EtymologyRAG.Desktop"',
                 '"name": "EtymologyRAG_Desktop"')


def mut_j():
    """安装脚本把公钥装进 Root（权限更大，且不该为了装一个应用信任整张根）。

    **三处**都要改**：注释里的说明、`Import-Certificate` 那行、结尾「撤销信任」的提示。
    少改一处，§7.4 仍能在别处搜到 `TrustedPeople` —— 假绿（第一版只改了 2 处，
    提示行漏网，于是这个变异「没命中」）。
    """
    replace_text(INSTALL, "Cert:\\LocalMachine\\TrustedPeople",
                 "Cert:\\LocalMachine\\Root", count=2)
    replace_text(INSTALL, "（TrustedPeople）", "（Root）", count=1)


def mut_k():
    """版本号涨了但没重打包 —— 用户装完发现还是上一版。"""
    replace_text(APPJS, "var APP_VERSION = 'V11.121';", "var APP_VERSION = 'V11.122';")


MUTATIONS = [
    ('A', '清单里写死 Publisher', mut_a, ('§2.6',)),
    ('B', 'EntryPoint 换成 UWP 入口', mut_b, ('§2.10',)),
    ('C', '最低系统版本不一致', mut_c, ('§2.20',)),
    ('D', '注释里写 `--`', mut_d, ('§2.2',)),
    ('E', '生成器多要一个资产', mut_e, ('§2.18', '§3.2')),
    ('F', '词库候选顺序颠倒', mut_f, ('§6.10',)),
    ('G', '打包脚本用 rmtree', mut_g, ('§4.11',)),
    ('H', '未签名包不带 -unsigned', mut_h, ('§4.12',)),
    ('I', '包名含下划线', mut_i, ('§1.3',)),
    ('J', '把公钥装进 Root', mut_j, ('§7.4',)),
    ('K', '版本涨了但没重打包', mut_k, ('§5.1', '§5.5')),
]


def run_guard():
    r = subprocess.run([sys.executable, GUARD], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=ROOT, timeout=900)
    out = (r.stdout or b'').decode('utf-8', 'replace')
    return r.returncode, out


def main():
    rc, out = run_guard()
    tail = [l for l in out.splitlines() if l.startswith('PASS ')]
    print('基线：rc=%d  %s' % (rc, tail[-1:]))
    if rc != 0:
        print('!! 基线就是红的，先修好再谈假绿检验')
        return 2

    for name, desc, fn, expects in MUTATIONS:
        line = '\n--- %s  %s' % (name, desc)
        try:
            fn()
            rc, out = run_guard()
            red = [l.strip() for l in out.splitlines() if l.strip().startswith('FAIL')]
            hit = [e for e in expects if any(e in l for l in red)]
            # K 依赖「已打好的包」：没打包产物时守卫 §5 整节 SKIP（正确行为），
            # 此时 K 无包可比，判 SKIP 而非 MISS（与 check_warmup 缺 requests 同口径）。
            if name == 'K' and rc == 0 and not hit and any('§5.*' in l for l in out.splitlines()):
                SKIPS.append(name)
                print('%s\n    [SKIP] 无打包产物，§5 跳过（%s 需已打好的 .msix 才能比）'
                      % (line, desc))
                continue
            if rc != 0 and hit:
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
            print('%s\n    !! 变异本身出错：%s: %s'
                  % (line, type(e).__name__, str(e)[:120]))
        finally:
            restore_all()

    rc2, out2 = run_guard()
    tail2 = [l for l in out2.splitlines() if l.startswith('PASS ')]
    print('\n还原后：rc=%d  %s' % (rc2, tail2[-1:]))
    print('=' * 74)
    print('变异 %d 个：命中 %d，未命中 %d，跳过 %d'
          % (len(MUTATIONS), len(HITS), len(MISSES), len(SKIPS)))
    print('=' * 74)
    return 0 if (rc2 == 0 and not MISSES) else 1


if __name__ == '__main__':
    sys.exit(main())
