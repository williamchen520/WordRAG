# -*- coding: utf-8 -*-
"""临时探针：把帮助页打开一次，截图 + dump-dom，然后**逐字节还原** app.js。

为什么不用「复制一份 index.html 改一改」验：
    副本测的是副本。模板编译错误（V11.27 那次白屏 19 个版本）恰恰是
    「真模板坏、副本好」—— 只有对真文件做一次最小注入再渲染，才算验到。

注入点只有一行：`ctx.loadConsent();` 之后加 `if (ctx.openHelp) ctx.openHelp('crash');`。
还原走 try/finally + md5 复核；不用信号处理，脚本是同步的、几秒就结束。
"""
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
# 产物不进仓库（根目录的 `_out/` 没有被 .gitignore 覆盖，见 build/windows/_out 那一条）
OUT_DIR = os.path.join(tempfile.gettempdir(), 'etym_help_probe')
# 目标地址：默认 5099；要验「首次启动之后」的状态时，用临时用户目录起第二个服务
# （`ETYMOLOGY_USER_DIR=<临时目录>`），再传 --url 指过去 —— 别去动真实用户目录里的 consent.json。
URL = sys.argv[sys.argv.index('--url') + 1] if '--url' in sys.argv else 'http://127.0.0.1:5099/'

ANCHOR = '            if (ctx.loadConsent) ctx.loadConsent();\r\n'
PROBE = ANCHOR + "            if (ctx.openHelp) ctx.openHelp('crash');   // PROBE-HELP\r\n"


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    orig = io.open(APP, 'rb').read()
    before = md5(orig)
    if ANCHOR.encode('utf-8') not in orig:
        print('!! 找不到注入锚点（app.js 变了？）')
        return 2
    if not os.path.isdir(OUT_DIR):
        os.makedirs(OUT_DIR)

    patched = orig.replace(ANCHOR.encode('utf-8'), PROBE.encode('utf-8'), 1)
    try:
        io.open(APP, 'wb').write(patched)

        shot = os.path.join(OUT_DIR, 'help.png')
        dom = os.path.join(OUT_DIR, 'help.html')
        # ⚠️ 必须走 list 直接 exec，不要 shell=True 后字符串拼接：
        #    `--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1` 里有空格和逗号，
        #    拼成字符串会被 shell 拆成 5 个参数，Edge 报「Multiple targets」直接不跑。
        base = [EDGE, '--headless=new', '--disable-gpu', '--no-first-run',
                '--user-data-dir=' + os.path.join(OUT_DIR, 'profile'),
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                '--virtual-time-budget=6000']

        rc1 = subprocess.call(base + ['--window-size=1400,1000',
                                      '--screenshot=' + shot,
                                      URL])
        fh = io.open(dom, 'w', encoding='utf-8')
        try:
            rc2 = subprocess.call(base + ['--dump-dom', URL],
                                  stdout=fh)
        finally:
            fh.close()
        print('screenshot rc=%s  dom rc=%s' % (rc1, rc2))

        html = io.open(dom, encoding='utf-8').read()
        checks = [
            ('help-dialog 渲染出来了', 'class="help-dialog"' in html),
            ('崩溃日志那条被展开（openHelp("crash")）', 'help-faq-a' in html),
            ('环境表有行', 'help-env-row' in html),
            ('环境表里出现真实日志路径', 'logs' in html or 'crash.log' in html),
            ('没有 {{ 泄漏', '{{' not in html),
            # ⚠️ 判据不能用「字节数 > 20000」：Vue 渲染后 DOM 只有源模板的一小半
            #    （实测 14 KB），而**错误页**反而是 300 KB+。用挂载标记才判得准。
            ('页面挂上了（data-v-app=1，没白屏）', html.count('data-v-app') == 1),
        ]
        bad = 0
        for name, cond in checks:
            print('  %s  %s' % ('PASS' if cond else 'FAIL', name))
            if not cond:
                bad += 1
        i = html.find('class="help-env"')
        if i > 0:
            print('---- 环境表片段 ----')
            print(html[i:i + 1200].replace('\r', ''))
        i = html.find('help-faq-a')
        if i > 0:
            print('---- 展开的 FAQ 片段 ----')
            print(html[i:i + 900].replace('\r', ''))
        return 0 if bad == 0 else 1
    finally:
        io.open(APP, 'wb').write(orig)
        time.sleep(0.2)
        after = md5(io.open(APP, 'rb').read())
        print('app.js 还原: %s (%s -> %s)' % ('OK' if after == before else '!! 不一致', before, after))


if __name__ == '__main__':
    sys.exit(main())
