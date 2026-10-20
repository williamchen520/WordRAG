# -*- coding: utf-8 -*-
"""V11.26 验证证据页：把**真实跑出来的输出**收进一个 HTML，省得逐条翻终端。

不编造任何输出 —— 全部是现场跑出来的 stdout 原文（含失败项，如果有）。
用法：python tools/_build_v1126_evidence.py
"""
import html
import os
import subprocess
import sys

# 仓库根从本文件位置推导（相对 tools/ 的上一级）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\', '/')
NODE = os.environ.get('NODE_BIN') or 'node'
PY = ROOT + '/venv_rag/Scripts/python.exe'
# 3.12 解释器：默认用当前解释器，需要指定时给 PY312_BIN
PY312 = os.environ.get('PY312_BIN') or sys.executable
OUT = 'outputs/v11.26-验证证据/验证证据.html'


def run(cmd, name):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    out = (r.stdout or '') + (r.stderr or '')
    return {'name': name, 'cmd': ' '.join(cmd), 'code': r.returncode, 'out': out.strip()}


def only_section18(text):
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith('=== 18)')), None)
    if start is None:
        return text
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('=== 无头')), len(lines))
    return '\n'.join(lines[start:end + 1])


def main():
    headless = run([NODE, 'tests/verify_frontend_headless.js'], '前端无头运行时验证（第 18 节）')
    sections = [
        dict(headless, out=only_section18(headless['out'])),
        run([PY312, 'tests/_falsify_v1126.py'], '假绿检验（把每处修复逐个改坏，断言必须变红）'),
        run([PY, 'tests/test_translate_contract.py'], '翻译接口契约回归'),
        run([PY, 'tests/test_word_family.py'], '词族回归'),
        run([PY, 'tests/test_vocab_sync.py'], '单词本同步后端回归'),
        run([PY, 'tests/test_console_safety.py'], '输出编码回归'),
        run([PY, 'tests/smoke_service_startup.py'], '服务启动冒烟'),
    ]
    tail = [l for l in headless['out'].splitlines() if '暴露' in l or '关键接口' in l or 'appVersion' in l]

    blocks = []
    for s in sections:
        status = 'PASS' if s['code'] == 0 else 'FAIL'
        blocks.append(
            '<section class="card %s">\n'
            '<h2><span class="badge">%s</span> %s</h2>\n'
            '<p class="cmd">$ %s</p>\n'
            '<pre>%s</pre>\n'
            '</section>' % ('ok' if s['code'] == 0 else 'bad', status,
                            html.escape(s['name']), html.escape(s['cmd']),
                            html.escape(s['out'])))

    total = len(sections)
    passed = sum(1 for s in sections if s['code'] == 0)
    doc = TEMPLATE % {
        'summary': html.escape(' | '.join(l.strip() for l in tail)),
        'headline': '%d / %d 套验证通过' % (passed, total),
        'cls': 'ok' if passed == total else 'bad',
        'blocks': '\n'.join(blocks),
    }
    path = os.path.join(ROOT, OUT)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(doc)
    print('已生成 %s（%d/%d 通过）' % (path, passed, total))
    return 0 if passed == total else 1


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>V11.26 验证证据</title>
<style>
  body { margin:0; padding:28px 20px 60px; background:#f5f6f8; color:#1f2328;
         font:14px/1.6 -apple-system,"Segoe UI",Roboto,"Microsoft YaHei",sans-serif; }
  .wrap { max-width:960px; margin:0 auto; }
  h1 { font-size:22px; margin:0 0 6px; }
  .meta { color:#57606a; font-size:13px; margin-bottom:18px; }
  .headline { display:inline-block; padding:6px 12px; border-radius:999px; font-weight:600;
              margin-bottom:20px; font-size:13px; }
  .ok   { background:#e6f4ea; color:#146c2e; border:1px solid #a8d5b5; }
  .bad  { background:#fdecea; color:#b3261e; border:1px solid #f0a9a3; }
  .card { background:#fff; border:1px solid #d8dee4; border-radius:10px;
          padding:14px 16px; margin-bottom:14px; }
  .card.bad { border-color:#e5a3a0; }
  h2 { font-size:15px; margin:0 0 8px; display:flex; align-items:center; gap:8px; }
  .badge { font-size:11px; padding:2px 8px; border-radius:6px; background:#e6f4ea;
           color:#146c2e; font-weight:700; letter-spacing:.4px; }
  .card.bad .badge { background:#fdecea; color:#b3261e; }
  .cmd { margin:0 0 8px; color:#57606a; font-family:ui-monospace,Consolas,monospace; font-size:12px; }
  pre { margin:0; padding:12px; background:#f6f8fa; border:1px solid #e4e8ed; border-radius:8px;
        font:12px/1.55 ui-monospace,Consolas,monospace; white-space:pre-wrap; word-break:break-word;
        color:#24292f; max-height:520px; overflow:auto; }
  .note { background:#fff8e1; border:1px solid #ffcc80; border-left:4px solid #f57c00;
          border-radius:8px; padding:12px 14px; color:#8d4b00; font-size:13px; margin-bottom:16px; }
  code { background:#eef1f4; padding:1px 5px; border-radius:4px; font-size:12px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>V11.26 本地存储形态加固 — 验证证据</h1>
  <div class="meta">2026-10-16 · 分支 <code>feature/morphology-databases</code> · commit <code>ddeb05b</code><br>%(summary)s</div>
  <div class="headline %(cls)s">%(headline)s</div>

  <div class="note">
    本页所有输出都是<strong>现场跑出来的原文</strong>，没有手写、没有修图。<br>
    重点看第二块「假绿检验」：它把每一处修复逐个改坏，确认测试<strong>真的会变红</strong>再还原 ——
    「测试全绿」本身不构成证据（本项目出现过两次「改坏了测试还是绿的」）。
  </div>

%(blocks)s

  <div class="meta">页面由 <code>tools/_build_v1126_evidence.py</code> 生成，可随时重跑刷新。</div>
</div>
</body>
</html>
"""

if __name__ == '__main__':
    sys.exit(main())
