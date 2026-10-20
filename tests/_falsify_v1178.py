# -*- coding: utf-8 -*-
"""V11.78 假绿检验：把「三种模式兼容」逐个改坏，看 `check_ai_modes.py` 是否**真的**红。

## 判据（两条都要满足，缺一算假绿）

1. **退出码翻转**：改坏后守卫必须非 0；
2. **打中预期断言**：输出里必须有一行 `✗` 含指定 §编号 —— 否则可能是
   「变异把代码搞崩了、守卫在别处顺手红」，那证明不了这条断言有独立力量。

每条变异后 `md5` 必须逐字节还原（还原失败 = 改坏留在生产代码里，比假绿更糟）。

## 10 个变异

| # | 改坏什么 | 期望打中 |
|---|---|---|
| A | `--ai-model` 的 default 改回 `'qwen2.5'`（会盖掉 ai.json） | §2.3 |
| B | `save_config` 默认就落盘 key | §2.8 |
| C | `describe()` 里加回 `api_key` | §3.1 |
| D | `/api/ask` 在无 AI 时恢复成 400 | §4.9 |
| E | `build_chain` 的 local 分支不再带 online | §5.4 |
| F | `LocalProvider.probe` 恒返回 ready（假探活） | §6.3 |
| G | 翻译未命中时把**原文**当译文返回 | §7.4 |
| H | `web_api.py` 里塞一个 `'/api/chat'` 字面量 | §8.1 |
| I | `OnlineProvider` 不再带 Authorization | §9.11 |
| J | base_url 不再校验协议（ftp 也能过） | §1.6 |

用法：./venv_rag/Scripts/python.exe tests/_falsify_v1178.py
"""
import hashlib
import io
import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, 'web_service')
GUARD = os.path.join(ROOT, 'tests', 'check_ai_modes.py')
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


MUTATIONS = [
    ('A', '--ai-model default 改回字符串（会盖掉 ai.json）',
     'web_api.py',
     "    parser.add_argument('--ai-model', default=None,\n",
     "    parser.add_argument('--ai-model', default='qwen2.5',\n",
     '2', ('§2.11',)),

    ('B', 'save_config 默认落盘 key',
     os.path.join('ai', 'config.py'),
     "def save_config(cfg, path=None, persist_key=False):\n",
     "def save_config(cfg, path=None, persist_key=True):\n",
     '2', ('§2.8',)),

    ('C', 'describe() 泄露 key',
     os.path.join('ai', 'config.py'),
     "                'key_set': self.key_set(),\n",
     "                'key_set': self.key_set(),\n"
     "                'api_key': self.online_key,\n",
     '3', ('§3.1',)),

    ('D', '/api/ask 在无 AI 时恢复成 400',
     'web_api.py',
     "    而 `citations` / `morphology` / `keywords` 一个不少。\n"
     "    \"\"\"\n"
     "    if AI_HELPER is None:\n",
     "    而 `citations` / `morphology` / `keywords` 一个不少。\n"
     "    \"\"\"\n"
     "    if AI_HELPER is None or not AI_HELPER.ai_available():\n",
     '4', ('§4.9',)),

    ('E', 'local 模式的链不再带 online（降级断掉）',
     os.path.join('ai', 'providers.py'),
     "    elif mode == 'local' or mode == 'auto':\n"
     "        chain.append(local)\n"
     "        if online.configured():\n"
     "            chain.append(online)\n",
     "    elif mode == 'local' or mode == 'auto':\n"
     "        chain.append(local)\n",
     '5', ('§5.4',)),

    ('F', 'LocalProvider.probe 恒返回 ready（假探活）',
     os.path.join('ai', 'providers.py'),
     "        t0 = time.time()\n"
     "        try:\n"
     "            resp = _get('%s/api/tags' % self.base_url, timeout)\n",
     "        return {'ready': True, 'reachable': True, 'reason': None,\n"
     "                'detail': 'guard-mutation', 'model_pulled': True,\n"
     "                'provider': self.name, 'ms': 0.0}\n"
     "        t0 = time.time()\n"
     "        try:\n"
     "            resp = _get('%s/api/tags' % self.base_url, timeout)\n",
     '6', ('§6.3',)),

    ('G', '翻译未命中时把原文当译文',
     'web_api.py',
     "    body = {\n"
     "        'original': text,\n"
     "        'translation': '',\n"
     "        'source': 'unavailable',\n",
     "    body = {\n"
     "        'original': text,\n"
     "        'translation': text,\n"
     "        'source': 'unavailable',\n",
     '7', ('§7.4',)),

    ('H', 'web_api 里塞一个 /api/chat 字面量',
     'web_api.py',
     "        'config_path': AI_CONFIG_PATH,\n"
     "        'notes': list(cfg.notes) if cfg else [],\n",
     "        'config_path': AI_CONFIG_PATH,\n"
     "        'chat_path': '/api/chat',\n"
     "        'notes': list(cfg.notes) if cfg else [],\n",
     '8', ('§8.1', '§8.6')),

    ('I', 'OnlineProvider 不带 Authorization',
     os.path.join('ai', 'providers.py'),
     "    def _headers(self):\n"
     "        h = {'Content-Type': 'application/json'}\n"
     "        if self.api_key:\n"
     "            h['Authorization'] = 'Bearer %s' % self.api_key\n"
     "        return h\n",
     "    def _headers(self):\n"
     "        return {'Content-Type': 'application/json'}\n",
     '9', ('§9.11',)),

    ('J', 'base_url 不再校验协议',
     os.path.join('ai', 'config.py'),
     "    if not (value.startswith('http://') or value.startswith('https://')):\n"
     "        raise ValueError('%s 必须以 http:// 或 https:// 开头，收到 %r' % (flag, raw))\n",
     "    if False:\n"
     "        raise ValueError('%s 必须以 http:// 或 https:// 开头，收到 %r' % (flag, raw))\n",
     '1', ('§1.6',)),
]

PASS = []
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def main():
    print('=' * 74)
    print('_falsify_v1178 —— 10 个变异，每个都要「退出码翻转 + 打中预期断言 + md5 还原」')
    print('=' * 74)

    # 基线：不干净就不许开始（否则分不清是谁红的）
    base = subprocess.run([PY, GUARD, '--only', '1,2,3,5,6,8,9'],
                          capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=900)
    ok(base.returncode == 0,
       '基线（§1/2/3/5/6/8/9）本来就是绿的（exit=%d）' % base.returncode)
    if base.returncode != 0:
        for line in (base.stdout or '').splitlines():
            if '✗' in line:
                print('    基线红：' + line.strip()[:110])
        return 1

    for code, title, fname, old, new, only, markers in MUTATIONS:
        path = os.path.join(SERVICE, fname)
        print('\n--- %s  %s（%s）---' % (code, title, fname))
        before = snapshot(path)
        try:
            mutate(path, old, new)
            r = subprocess.run([PY, GUARD, '--only', only],
                               capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=900)
            out = (r.stdout or '') + (r.stderr or '')
            hit = [ln for ln in out.splitlines()
                   if '✗' in ln and any(m in ln for m in markers)]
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
