# -*- coding: utf-8 -*-
"""密钥 / 个人路径守卫：开源前和每次提交前都能跑一遍。

    venv_rag\\Scripts\\python.exe tests\\check_secrets.py

扫的是 **`git ls-files`**（已纳管文件）——`data/`、`logs/`、`venv_rag/` 本来就没进仓库，
扫它们没有意义。

四条硬断言：

| 节 | 断言 | 为什么 |
|---|---|---|
| §1 | 全仓 **0 处** 开发者个人用户名 | 个人用户名进了公开仓库，等于把开发机目录结构送给所有人 |
| §2 | 云厂商 token 形状（`sk-…` / `AKIA…` / `ghp_…` / `AIza…`）**只允许出现在白名单夹具里** | 真 Key 混进来一次就够出事 |
| §3 | `password=` / `api_key=` 之类的**字面量赋值**只允许占位符 | 同 §2 |
| §4 | 仓库里 **0 个** `.db/.exe/.zip/.7z/.bak` | 词库 4.7 GB，一个都不该进 git |

§5（本地绝对路径）只做**报告**并允许白名单：`docs/` 里的历史日志偶尔会带一条，
它不构成泄露，但值得看一眼。

白名单里每一条都必须写明"为什么它不是问题"。**加白名单要在这里写理由**，
不然这个守卫三个月后就会变成一张"永远绿"的贴纸。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CODE_EXT = ('.py', '.js', '.mjs', '.json', '.css', '.html', '.iss', '.spec',
            '.ps1', '.bat', '.sh')
DOC_EXT = ('.md', '.txt')
SKIP_PREFIX = ('venv_rag/', 'data/', 'logs/', 'outputs/', 'node_modules/', 'build/windows/_out/',
               'build/windows/_work/')

# 拆开拼：这个文件自己也会被扫，写整词就等于把守卫判成红（本仓库第三次踩）
PAT_PERSONAL = re.compile('chen' + 'wei', re.I)
PAT_KEY = re.compile(r'\b(sk-[A-Za-z0-9_\-]{16,}|AKIA[0-9A-Z]{16}|'
                     r'ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_\-]{30,})')
PAT_SECRET = re.compile(r'(?i)\b(password|passwd|secret|api[_-]?key)\b\s*[:=]\s*'
                        r'["\']([^"\']{6,})["\']')
PAT_ABS = re.compile(r'\b[A-Za-z]:[\\/][\w.\- ]+[\\/][\w.\- ]+')
PLACEHOLDER = re.compile(r'(?i)your|xxx|example|placeholder|<')

# ── 白名单：(相对路径, 该行必须包含的片段) → 理由 ───────────────────────────
WHITELIST = {
    ('tests/check_ai_modes.py', 'sk-GUARD-UNIQUE'):
        '守卫自己的假 Key（断言"不得从命令行传 key"的夹具），不是真凭据',
    ('tests/verify_frontend_headless.js', 'sk-typed-once'):
        '无头测试假服务器里用户**敲进去**的 key，断言保存后必须被清空',
    ('tests/verify_frontend_headless.js', 'sk-should-be-gone'):
        '无头测试假服务器的夹具（断言保存后 key 必须被清空），不是真凭据',
    ('web_service/db_guard.py', 'D:/我的 文档/x.db'):
        '注释里的「带空格的路径」反例，用来说明 file: URI 会被空格坑',
}
ABS_WHITELIST = {('web_service/db_guard.py', 'D:/我的 文档/x.db')}

PASS = 0
FAIL = 0


def sec(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ✓ ' + msg)
    else:
        FAIL += 1
        print('  ✗ ' + msg)
    return cond


def tracked():
    out = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True).stdout
    return [p for p in out.splitlines() if p and not p.startswith(SKIP_PREFIX)]


def scan(files, pat, exts, secret=False):
    """返回 [(rel, lineno, line)]，已过滤白名单与占位符。"""
    hits = []
    for rel in files:
        if not rel.endswith(exts):
            continue
        full = os.path.join(ROOT, rel.replace('/', os.sep))
        try:
            with open(full, encoding='utf-8', errors='replace') as fp:
                for i, line in enumerate(fp, 1):
                    probe = line.replace('\\n', ' ').replace('\\t', ' ').replace('\\r', ' ')
                    m = pat.search(probe)
                    if not m:
                        continue
                    if secret and PLACEHOLDER.search(m.group(2)):
                        continue
                    # 文档里写「Key 格式：sk-xxxx…」这种也是占位符，不是真凭据
                    if pat is PAT_KEY and 'xxx' in m.group(1).lower():
                        continue
                    if any(rel == w[0] and w[1] in line for w in WHITELIST):
                        continue
                    hits.append((rel, i, line.strip()[:110]))
                    break
        except OSError:
            continue
    return hits


def main():
    files = tracked()
    print('扫描 %d 个已纳管文件（跳过 venv / data / logs / outputs / 打包产物）' % len(files))

    sec('§1  没有任何一个文件提到个人用户名')
    hits = scan(files, PAT_PERSONAL, CODE_EXT + DOC_EXT)
    ok(not hits, '§1.1 全仓 0 处个人用户名（命中 %d）' % len(hits))
    for h in hits[:5]:
        print('      %s:%d | %s' % h)

    sec('§2  没有真实云厂商凭据')
    hits = scan(files, PAT_KEY, CODE_EXT + DOC_EXT)
    ok(not hits, '§2.1 只允许白名单夹具（命中 %d）' % len(hits))
    for h in hits[:5]:
        print('      %s:%d | %s' % h)

    sec('§3  凭据赋值只允许占位符')
    hits = scan(files, PAT_SECRET, CODE_EXT, secret=True)
    ok(not hits, '§3.1 代码里 0 处真凭据字面量（命中 %d）' % len(hits))
    for h in hits[:5]:
        print('      %s:%d | %s' % h)

    sec('§4  仓库里没有二进制数据 / 安装包')
    bins = [f for f in files if f.lower().endswith(
        ('.db', '.sqlite', '.exe', '.zip', '.7z', '.msi', '.bak'))]
    ok(not bins, '§4.1 0 个 .db/.exe/.zip/.7z/.bak（%s）' % (bins[:4] or '干净'))

    sec('§5  本地绝对路径（只报告，白名单除外）')
    hits = [h for h in scan(files, PAT_ABS, CODE_EXT + DOC_EXT)
            if (h[0], h[2]) not in ABS_WHITELIST and not any(
                h[0] == w[0] and w[1] in h[2] for w in WHITELIST)]
    print('  报告 %d 处（不算失败；非白名单命中的请看下面）' % len(hits))
    for h in hits[:8]:
        print('      %s:%d | %s' % h)

    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d' % (PASS, FAIL))
    print('=' * 74)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
