"""_falsify_consent_fouc.py —— 证明 check_consent_gate.js §12 不是恒真

一个只有「PASS」的守卫等于没写。这里把 V11.120 的四处接线逐个改坏，
要求守卫**变红**，并且红在预期的那一节上（红在别处 = 判据写歪了）。

⚠️ 判据读磁盘产物（index.html / style.css），所以每刀都是「改文件 → 跑守卫 → 还原」，
   还原用**进程内保存的原文**，不依赖 git（工作区脏着的时候也能跑）。
   行尾一律按 `\\r?\\n` 匹配：仓库 core.autocrlf=true，工作区是 CRLF。

用法：python tests/_falsify_consent_fouc.py
"""
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TPL = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
CSS = os.path.join(ROOT, 'frontend', 'vue_latest', 'css', 'style.css')
GUARD = os.path.join(HERE, 'check_consent_gate.js')


def read(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


def run_guard():
    r = subprocess.run(['node', GUARD], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', cwd=ROOT)
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def mutate(desc, path, pattern, repl, expect):
    """改坏一处 → 跑守卫 → 还原。expect = 预期变红的那一节编号。"""
    orig = read(path)
    new = re.sub(pattern, repl, orig, count=1, flags=re.S)
    if new == orig:
        print('  MISS  %-46s 变异没生效（正则没命中）' % desc)
        return False
    write(path, new)
    try:
        rc, out = run_guard()
    finally:
        write(path, orig)
    if rc == 0:
        print('  MISS  %-46s 改坏了守卫还是绿（判据恒真）' % desc)
        return False
    if expect not in out:
        print('  MISS  %-46s 红了但不是 %s（红在别处 = 判据写歪）' % (desc, expect))
        print('        ' + '\n        '.join([l for l in out.splitlines() if 'FAIL' in l][:4]))
        return False
    print('  OK    %-46s → %s 变红' % (desc, expect))
    return True


def main():
    print('== 假绿检验：check_consent_gate.js §12（挂载前不许画原文） ==')
    cases = [
        ('去掉 #app 的 v-cloak',
         TPL, r'id="app" v-cloak', 'id="app"', '§12.2'),
        ('CSS 把 visibility:hidden 换成 display:none',
         CSS, r'#app\[v-cloak\]\s*\{\r?\n\s*visibility:\s*hidden;',
         '#app[v-cloak] {\n    display: none;', '§12.6'),
        ('删掉启动画面',
         TPL, r'<div class="boot-splash".*?</div>\s*?', '', '§12.7'),
        ('启动画面不再翻出来（去掉 visibility:visible）',
         CSS, r'(#app\[v-cloak\]\s+\.boot-splash\s*\{[^}]*?)visibility:\s*visible;',
         r'\1', '§12.9'),
        # V11.121：提示条衬底。原来 62% 那一版**有** gradient，但文字落在半透明段上 → 字叠字。
        # ⚠️ 变异必须整条 background 换掉：渐变里有 rgba(...)，用 `[^)]*` 只会吃到第一个 `)`，
        #    剩下 `0, #ffffff 42%, #ffffff 100%` 还留在原地 → 守卫照样绿（第一版就是这个假 MISS）。
        ('提示条衬底退回 62%（半透明段压字）',
         CSS, r'(\.consent-more\s*\{[^}]*?background:\s*)linear-gradient\([^;]*\)',
         r'\1linear-gradient(to bottom, rgba(255, 255, 255, 0), #ffffff 62%)', '§11.19'),
        ('提示条 padding-top 退回 6px',
         CSS, r'(\.consent-more\s*\{[^}]*?padding:\s*)14px', r'\g<1>6px', '§11.18'),
    ]
    good = 0
    for desc, path, pattern, repl, expect in cases:
        if mutate(desc, path, pattern, repl, expect):
            good += 1

    print('')
    print('假绿检验：%d/%d 刀都能把守卫打红' % (good, len(cases)))
    return 0 if good == len(cases) else 1


if __name__ == '__main__':
    sys.exit(main())
