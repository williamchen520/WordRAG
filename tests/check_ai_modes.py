# -*- coding: utf-8 -*-
"""V11.78 守卫：三种 AI 模式兼容（无 AI / 本地 / 在线 + 自动降级）。

## 这一版要证明的事

用户的要求是「**只改共同主干**，让项目支持 无 AI / 本地 AI / 在线 AI 三种模式，
不接 AI 时核心功能照常可用」。所以本守卫的重点不是「代码结构好看」，而是三条
**能证伪**的判据：

  1. `--ai off` 时，**非 AI 接口一个字节都不变**（§4.2 / §4.3 真起两个进程对比）；
  2. AI 后端挂掉时**必须降级并说出来**，不许假装可用（§5 / §6：探活是真探活，
     把假服务关掉后 `ready` 必须变 False）；
  3. 没有 AI 时**不许把英文原文当译文**（§7.2：必须 503 + 空译文）。

## 9 节

§1 模式解析：四个值 / 大写归一 / 拼错拒绝 / 非法 base_url 拒绝
§2 配置优先级：CLI > ai.json > 默认；坏文件不崩；存盘可回读
§3 密钥不外泄：describe / HTTP 响应 / 落盘三处都不许有 key 明文
§4 **无 AI 也能用**：两进程对比（off vs local），搜索/词条的响应字节一致
§5 降级链：本地挂了退在线、在线也没了退 off；`degraded` 必须报
§6 真探活：服务关掉后 ready 变 False；缓存 10s 且 refresh 能绕过
§7 翻译：off 时受控层照常工作，MT 一次都不调，未命中就 503
§8 单一来源：出网只在 `ai/providers.py`；web_service 下没有第二份 base_url
§9 请求形状：local 打 /api/chat、online 打 /v1/chat/completions + Bearer

用法：
    ./venv_rag/Scripts/python.exe tests/check_ai_modes.py
    ./venv_rag/Scripts/python.exe tests/check_ai_modes.py --only 4,7   # 假绿检验用
"""
import ast
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tokenize
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICE = os.path.join(ROOT, 'web_service')
ENTRY = os.path.join(SERVICE, 'web_api.py')
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs   # noqa: E402  本机跑不了的统一声明（V11.132）
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
PY = sys.executable

# ⚠️ 先改道再 import：`web_api` 在 import 期就算 `DEFAULT_LOG_DIR = paths.log_dir()`，
#    守卫必须一行都不写进真实用户目录（V11.77 踩过「跑一次测试 = 改一次用户数据」）。
_TMP = tempfile.mkdtemp(prefix='check_ai_modes_')
os.environ['ETYMOLOGY_USER_DIR'] = os.path.join(_TMP, 'user')

sys.path.insert(0, SERVICE)

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                        # pragma: no cover
    pass

import ai as ai_layer          # noqa: E402
from ai import config as ai_config   # noqa: E402
from ai import providers as ai_providers   # noqa: E402

PASS = []
SKIP = []          # 判不了的章节：本机缺主库 —— 既不是通过，也不是失败
FAIL = []


def ok(cond, msg):
    (PASS if cond else FAIL).append(msg)
    print('  %s %s' % ('✓' if cond else '✗', msg))
    return cond


def sec(title):
    print('\n' + '-' * 74)
    print(title)
    print('-' * 74)


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fp:
        return fp.read()


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


# ============================================================================
# 假后端（Ollama / OpenAI 两种形状都用一个 handler）
# ============================================================================
class _FakeState:
    def __init__(self):
        self.calls = []          # [(path, payload)]
        self.routes = {}         # path -> (status, body)

    def count(self, path=None):
        if path is None:
            return len(self.calls)
        return len([c for c in self.calls if c[0] == path])


def serve_fake(routes):
    state = _FakeState()
    state.routes.update(routes)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _handle(self, method):
            length = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(length) if length else b''
            try:
                payload = json.loads(raw.decode('utf-8')) if raw else {}
            except ValueError:
                payload = {'__raw__': raw[:200].decode('utf-8', 'replace')}
            state.calls.append((self.path, payload))
            status, body = state.routes.get(self.path, (404, {'error': 'not found'}))
            data = json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._handle('GET')

        def do_POST(self):
            self._handle('POST')

    srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, 'http://127.0.0.1:%d' % port, state


def ollama_routes(model='guard-model', status=200):
    return {
        '/api/tags': (status, {'models': [{'name': '%s:latest' % model}]}),
        '/api/chat': (200, {'message': {'role': 'assistant', 'content': '好的'}}),
        '/api/generate': (200, {'load_duration': 6096000000,
                                'total_duration': 6200000000}),
    }


def openai_routes(status=200):
    return {
        '/v1/models': (status, {'data': [{'id': 'fake-online'}]}),
        '/v1/chat/completions': (200, {'choices': [
            {'message': {'role': 'assistant', 'content': '在线回答'}}]}),
    }


# ============================================================================
# 真进程
# ============================================================================
class BackendWontStart(RuntimeError):
    """后端自己退出了（rc≠0）。缺主库时**每条**要起进程的章节都会撞上它。

    单独一个类型，是为了分得清「起不来」和「断言红了」：前者在**没有数据**的机器上
    是环境，在数据齐全的机器上才是回归。用 `RuntimeError` + 字符串判断分不开
    （V11.131 的教训：traceback 不等于崩了）。
    """


def start_backend(extra_args, user_dir, wait=90, warm='off'):
    """起一个真的 web_api 进程。**日志必须落文件**（PIPE 会在 4KB 后卡死子进程）。

    `warm` 默认 'off'：守卫不该真的去占显存 / 摸用户的 Ollama。
    需要验证「预热在 off 模式下不启动」时传 'on'（那种情况下它必须**立刻**
    变成 unavailable，而不是去连模型）。
    """
    port = free_port()
    env = dict(os.environ)
    env['ETYMOLOGY_USER_DIR'] = user_dir
    log_path = os.path.join(user_dir, 'srv_%d.log' % port)
    os.makedirs(user_dir, exist_ok=True)
    log = open(log_path, 'wb')
    cmd = [PY, ENTRY, '--db', MAIN_DB, '--port', str(port),
           '--warm-translate', warm] + list(extra_args)
    proc = subprocess.Popen(cmd, cwd=SERVICE, env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    base = 'http://127.0.0.1:%d' % port
    deadline = time.time() + wait
    while time.time() < deadline:
        if proc.poll() is not None:
            log.close()
            raise BackendWontStart('后端启动即退出（rc=%s）：\n%s'
                               % (proc.returncode, _tail(log_path)))
        try:
            with urllib.request.urlopen(base + '/api/stats', timeout=2) as r:
                if r.status == 200:
                    return proc, base, log_path
        except Exception:
            time.sleep(0.25)
    proc.kill()
    log.close()
    raise RuntimeError('后端 %ss 内没起来：\n%s' % (wait, _tail(log_path)))


def _tail(path, n=25):
    try:
        lines = read(path).splitlines()
        return '\n'.join(lines[-n:])
    except OSError:
        return '(无日志)'


def stop_backend(proc, log):
    try:
        proc.terminate()
        proc.wait(timeout=15)
    except Exception:
        proc.kill()
    try:
        log.close()
    except Exception:
        pass


def http_json(url, payload=None, timeout=90):
    """返回 (status, dict)。4xx/5xx 也要拿到 body（那正是我们要看的东西）。"""
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers)
    # 本机代理会把 127.0.0.1 也拦走（项目里踩过），所以显式不走代理
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, {'__raw__': body}


def http_raw(url, timeout=90):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as r:
        return r.read()


VOLATILE = ('time', 'ms', 'duration', 'elapsed', 'at')


def scrub(obj):
    """去掉时间类字段 —— 两次运行的耗时不可能一样，那不是「内容不同」。"""
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()
                if not any(t in k.lower() for t in VOLATILE)}
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    return obj


# ============================================================================
# §1 模式解析
# ============================================================================
def run_cli(args, user_dir=None):
    env = dict(os.environ)
    env['ETYMOLOGY_USER_DIR'] = user_dir or os.path.join(_TMP, 'cli_user')
    return subprocess.run([PY, ENTRY] + list(args), capture_output=True,
                          text=True, encoding='utf-8', errors='replace',
                          env=env, timeout=180, cwd=SERVICE)


def sec1():
    sec('§1  模式解析：四个值 / 大写归一 / 拼错拒绝 / 非法 base_url 拒绝')

    r = run_cli(['--db', 'x.db', '--help'])
    for flag in ('--ai', '--ai-base-url', '--ai-key', '--ai-config',
                 '--ai-online-model', '--ai-timeout'):
        ok(flag in r.stdout, '§1.1 --help 里有 %s' % flag)
    for mode in ai_layer.MODES:
        ok(mode in r.stdout, '§1.2 --help 里说明了模式 %r' % mode)

    bad = run_cli(['--db', 'x.db', '--ai', 'ofl'])
    ok(bad.returncode != 0,
       '§1.3 `--ai ofl` 被拒绝（rc=%d）—— 拼错不许被猜成 off' % bad.returncode)
    ok('invalid choice' in (bad.stderr + bad.stdout).lower(),
       '§1.4 拒绝时说清了是取值不合法')

    upper = run_cli(['--db', 'x.db', '--ai', 'OFF', '--help'])
    ok(upper.returncode == 0, '§1.5 `--ai OFF` 大写能归一（type=str.lower）')

    # 1.6 走**单元**判据：apply_cli 必须直接拒绝。为什么不在这一条上靠子进程的
    #     退出码 —— 那是假的证据：`--db x.db` 不存在时 db_guard 也会 exit(2)，
    #     于是「非法 base_url」这条断言会**因为别的原因**通过（实测过）。
    class _A:
        ai = 'online'
        ollama_url = None
        ai_model = None
        ai_base_url = 'ftp://example.com'
        ai_online_model = 'm'
        ai_key = None
        ai_timeout = None

    try:
        ai_config.apply_cli(ai_config.AIConfig(), _A())
        ok(False, '§1.6 非法 base_url 必须抛 ValueError')
    except ValueError as exc:
        ok('http://' in str(exc),
           '§1.6 ⭐ 非法 base_url 被拒且说清「必须以 http:// 或 https:// 开头」')

    # 1.7 端到端：真起进程也必须立刻失败，而且错误信息要指向 base_url
    #
    # ⚠️ 判据不能只写 `'http://' in out`：`--help` 文本里就带着这个字样，
    #    任何 usage 输出都会让它通过（第一次写就是这样假绿的）。要认 argparse
    #    的 `error:` 行 + 「必须」这两个字。
    badurl = run_cli(['--db', 'x.db', '--ai', 'online',
                      '--ai-base-url', 'ftp://example.com'])
    out = badurl.stderr + badurl.stdout
    ok(badurl.returncode != 0 and 'error:' in out and '必须' in out,
       '§1.7 端到端：非法 base_url 让启动立即失败并指名协议'
       '（rc=%d，末尾 %r）' % (badurl.returncode, out.strip().splitlines()[-1][:70]))

    # 默认值必须是 auto（没有配置文件时）
    probe = subprocess.run(
        [PY, '-c', 'import sys,os;sys.path.insert(0,%r);import ai;'
                   'print(ai.load_config(os.path.join(%r,"nope.json")).mode)'
                   % (SERVICE, _TMP)],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        env=dict(os.environ, ETYMOLOGY_USER_DIR=os.path.join(_TMP, 'probe_user')),
        timeout=60)
    ok(probe.stdout.strip() == ai_config.DEFAULT_MODE,
       '§1.8 没有配置文件时默认 %r（实际 %r）'
       % (ai_config.DEFAULT_MODE, probe.stdout.strip()))


# ============================================================================
# §2 配置优先级
# ============================================================================
def sec2():
    sec('§2  配置优先级：CLI > ai.json > 默认')
    work = os.path.join(_TMP, 'cfg')
    os.makedirs(work, exist_ok=True)
    path = os.path.join(work, 'ai.json')

    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'version': 1, 'mode': 'off',
                   'local': {'base_url': 'http://127.0.0.1:1234', 'model': 'file-model'},
                   'online': {'base_url': 'https://api.example.com', 'model': 'file-online',
                              'api_key': 'file-key-123456'}}, f)
    cfg = ai_config.load_config(path)
    ok(cfg.mode == 'off' and cfg.origin_of('mode') == 'file',
       '§2.1 文件里的 mode 生效且来源记为 file')

    class A:
        ai = 'online'
        ollama_url = None
        ai_model = None
        ai_base_url = None
        ai_online_model = None
        ai_key = None
        ai_timeout = None

    merged = ai_config.apply_cli(cfg, A())
    ok(merged.mode == 'online' and merged.origin_of('mode') == 'cli',
       '§2.2 命令行覆盖文件（mode=online，来源 cli）')
    ok(merged.local_model == 'file-model',
       '§2.3 没传 --ai-model 时**不许**把文件里的模型盖掉（argparse default 必须是 None）')
    ok(merged.online_key == 'file-key-123456',
       '§2.4 没传 --ai-key 时沿用文件里的 key')

    with open(path, 'w', encoding='utf-8') as f:
        f.write('{ this is not json')
    broken = ai_config.load_config(path)
    ok(broken.mode == ai_config.DEFAULT_MODE and broken.notes,
       '§2.5 坏 JSON 不崩：退回默认值并留下 note（%r）'
       % (broken.notes[0][:40] if broken.notes else ''))

    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'mode': 'ofl'}, f)
    typo = ai_config.load_config(path)
    ok(typo.mode == ai_config.DEFAULT_MODE and any('不是' in n for n in typo.notes),
       '§2.6 未知 mode 退回默认并留 note（不静默、也不猜）')

    # 存盘 → 回读
    round_path = os.path.join(work, 'round.json')
    src = ai_config.AIConfig(mode='online', online_base='https://x.example.com',
                             online_model='m1', online_key='secret-should-not-be-saved')
    ai_config.save_config(src, round_path)                  # 默认 persist_key=False
    back = ai_config.load_config(round_path)
    ok(back.mode == 'online' and back.online_model == 'm1'
       and back.online_base == 'https://x.example.com',
       '§2.7 save → load 往返一致')
    ok(back.online_key == '',
       '§2.8 save_config 默认**不落盘 key**（CLI 里随手传的一次性 key 不该永久留在磁盘）')
    ai_config.save_config(src, round_path, persist_key=True)
    ok(ai_config.load_config(round_path).online_key == 'secret-should-not-be-saved',
       '§2.9 显式 persist_key=True 才写盘（设置界面「保存」用这条）')

    # 功能级证据：文件写 off、命令行不传 → 真起服务必须是 off
    user = os.path.join(_TMP, 'cfg_user')
    os.makedirs(user, exist_ok=True)
    with open(os.path.join(user, 'ai.json'), 'w', encoding='utf-8') as f:
        json.dump({'mode': 'off', 'local': {'model': 'file-model'}}, f)
    proc, base, log = start_backend([], user)
    try:
        st, body = http_json(base + '/api/ai/status')
        ok(st == 200 and body['mode'] == 'off' and body['mode_source'] == 'file',
           '§2.10 ⭐ 只写 ai.json（不传 --ai）时服务真的按文件走 off'
           '（实际 mode=%r 来源=%r）' % (body.get('mode'), body.get('mode_source')))
        cfg_from_api = http_json(base + '/api/ai/config')[1]
        ok(cfg_from_api['local']['model'] == 'file-model',
           '§2.11 ⭐ 不传 --ai-model 时**文件里的模型名生效**（实际 %r）'
           '—— argparse 的 default 若写成字符串，这里会变成 qwen2.5'
           % cfg_from_api['local']['model'])
    finally:
        stop_backend(proc, log)

    # 反过来：命令行显式传了 → 必须盖过文件
    user2 = os.path.join(_TMP, 'cfg_user2')
    os.makedirs(user2, exist_ok=True)
    with open(os.path.join(user2, 'ai.json'), 'w', encoding='utf-8') as f:
        json.dump({'mode': 'off', 'local': {'model': 'file-model'}}, f)
    proc2, base2, log2 = start_backend(['--ai-model', 'cli-model'], user2)
    try:
        cfg2 = http_json(base2 + '/api/ai/config')[1]
        ok(cfg2['local']['model'] == 'cli-model',
           '§2.12 命令行 --ai-model 盖过文件（实际 %r）' % cfg2['local']['model'])
    finally:
        stop_backend(proc2, log2)


# ============================================================================
# §3 密钥不外泄
# ============================================================================
KEY = 'sk-GUARD-UNIQUE-0123456789'


def sec3():
    sec('§3  密钥不外泄：describe / 落盘 / HTTP 响应三处都没有明文')
    cfg = ai_config.AIConfig(mode='online', online_base='https://api.example.com',
                            online_model='m', online_key=KEY)
    blob = json.dumps(cfg.describe(), ensure_ascii=False)
    ok(KEY not in blob, '§3.1 describe() 里没有 key 明文')
    ok(str(len(KEY)) not in blob, '§3.2 连 key 长度都没报（长度也是信息）')
    ok(cfg.describe()['online']['key_set'] is True, '§3.3 只报 key_set=True')
    ok(ai_config.AIConfig().describe()['online']['key_set'] is False,
       '§3.4 没配时 key_set=False')

    saved = os.path.join(_TMP, 'cfg', 'keytest.json')
    ai_config.save_config(cfg, saved)                     # 默认不写 key
    ok(KEY not in read(saved), '§3.5 默认落盘文件里没有 key')

    ok(ai_providers.is_loopback_url('http://127.0.0.1:11434'), '§3.6 127.0.0.1 判为环回')
    import web_api                     # noqa: F401  (下面要用它的来源地址判据)
    for addr, want in (('127.0.0.1', True), ('::1', True), ('::ffff:127.0.0.1', True),
                       ('10.0.0.5', False), ('192.168.1.9', False), (None, False)):
        got = web_api._is_loopback_addr(addr)
        ok(got is want, '§3.7 来源 %r → 本机=%s' % (addr, want))

    # 真服务：GET /api/ai/config 与 /api/ai/status 的响应里都不许出现 key
    user = os.path.join(_TMP, 'key_user')
    proc, base, log = start_backend(['--ai', 'online', '--ai-key', KEY,
                                     '--ai-base-url', 'http://127.0.0.1:9',
                                     '--ai-online-model', 'm'], user)
    try:
        raw = http_raw(base + '/api/ai/config').decode('utf-8')
        raw2 = http_raw(base + '/api/ai/status').decode('utf-8')
        ok(KEY not in raw, '§3.8 ⭐ GET /api/ai/config 不回显 key（响应 %d 字节）' % len(raw))
        ok(KEY not in raw2, '§3.9 GET /api/ai/status 不回显 key')
        ok(KEY not in read(log), '§3.10 启动日志里也没有 key 明文')
        cfgj = json.loads(raw)
        ok(cfgj['online']['key_set'] is True, '§3.11 但 key_set 如实为 true')
    finally:
        stop_backend(proc, log)


# ============================================================================
# §4 无 AI 也能用（两进程对比）
# ============================================================================
def sec4():
    sec('§4  ⭐ 核心：--ai off 时非 AI 接口一个字节都不变')
    if not os.path.exists(MAIN_DB):
        SKIP.append('§4.0 本机没有主库，无法验证两进程对比：%s' % MAIN_DB)
        print('  · §4.0 本机没有主库，跳过两进程对比')
        return

    off_user = os.path.join(_TMP, 'off_user')
    local_user = os.path.join(_TMP, 'local_user')
    # off 这一个**故意开着预热开关**：用来证明「无 AI 模式下连预热都不启动」
    p_off, b_off, l_off = start_backend(['--ai', 'off'], off_user, warm='on')
    try:
        p_l, b_l, l_l = start_backend(
            ['--ai', 'local', '--ollama-url', 'http://127.0.0.1:9'], local_user)
    except Exception as exc:
        stop_backend(p_off, l_off)
        ok(False, '§4.0 起 local 模式后端失败：%r' % exc)
        return

    try:
        # 4.1 搜索：字节级一致
        j_off = scrub(http_json(b_off + '/api/search?q=happy&limit=5')[1])
        j_loc = scrub(http_json(b_l + '/api/search?q=happy&limit=5')[1])
        ok(j_off == j_loc,
           '§4.1 ⭐ /api/search 两种模式响应**完全一致**（内容键 %d 个）' % len(j_off))
        ok(len(json.dumps(j_off)) > 50, '§4.2 搜索不是空响应（证明真的查了库）')

        w_off = scrub(http_json(b_off + '/api/word/happy')[1])
        w_loc = scrub(http_json(b_l + '/api/word/happy')[1])
        ok(w_off == w_loc, '§4.3 ⭐ /api/word/happy 两种模式响应完全一致')
        ok(bool(w_off.get('word')), '§4.4 词条内容非空（%r）' % (w_off.get('word')))

        # 4.5 状态：off 是「没有后端」，不是「模块坏了」
        st, body = http_json(b_off + '/api/ai/status')
        ok(st == 200 and body['enabled'] is False and body['active'] == 'off',
           '§4.5 off 模式 /api/ai/status：enabled=False active=off（HTTP 200）')
        ok(body['degraded'] is False,
           '§4.6 主动选 off **不算降级**（degraded 必须 False，否则告警永远亮着）')
        ok([c['name'] for c in body['chain']] == ['off'],
           '§4.7 off 模式的链只有 off（%r）' % [c['name'] for c in body['chain']])
        ok(body['warmup']['state'] == 'unavailable',
           '§4.8 off 模式即使开着 --warm-translate on，预热也必须跳过'
           '（state=%r，不许去连模型）' % body['warmup']['state'])

        # 4.9 问答：200 + 库内数据，没有 AI 文本
        st, ask = http_json(b_off + '/api/ask', {'question': 'happy 的同义词有哪些'})
        ok(st == 200, '§4.9 ⭐ off 模式 /api/ask 返回 200（不是 400/503）—— HTTP %d' % st)
        ok(ask.get('answer') is None, '§4.10 off 模式 answer 是 None（不编、也不放 ⚠️ 假回答）')
        ok(ask.get('answer_available') is False, '§4.11 answer_available=False')
        ok(bool(ask.get('keywords')) and len(ask.get('citations') or []) > 0,
           '§4.12 但库内数据照给：关键词 %r / 引用 %d 条'
           % (ask.get('keywords'), len(ask.get('citations') or [])))
        ok((ask.get('ai') or {}).get('enabled') is False, '§4.13 响应里带 ai 块（可机读）')

        # 4.14 构词法：槽位照给，分析为空
        st, mo = http_json(b_off + '/api/analyze_morphology', {'word': 'impossible'})
        ok(st == 200, '§4.14 off 模式 /api/analyze_morphology 返回 200（HTTP %d）' % st)
        ok(mo.get('analysis') is None and mo.get('analysis_available') is False,
           '§4.15 没有 AI 就没有 analysis（不拿库内数据冒充分析）')
        ok(len(mo.get('slots') or []) > 0,
           '§4.16 但分类槽照给（%d 个）—— 那是查库得到的，不该被 AI 开关扣下'
           % len(mo.get('slots') or []))
    finally:
        stop_backend(p_off, l_off)
        try:
            stop_backend(p_l, l_l)
        except NameError:
            pass


# ============================================================================
# §5 降级链
# ============================================================================
def sec5():
    sec('§5  降级链：local → online → off，降级必须说出来')
    srv_ok, base_ok, state_ok = serve_fake(ollama_routes('guard-model'))
    # 「服务在、模型没拉」：tags 里只有别的模型
    srv_miss, base_miss, _ = serve_fake(
        {'/api/tags': (200, {'models': [{'name': 'other:latest'}]})})
    srv_on, base_on, state_on = serve_fake(openai_routes())
    try:
        # 5.1 local 配好且可用 → 用 local，不降级
        cfg = ai_config.AIConfig(mode='local', local_base=base_ok, local_model='guard-model')
        res = ai_providers.resolve_chain(cfg, use_cache=False)
        ok(res.active.name == 'local' and not res.degraded,
           '§5.1 本地可用 → active=local，degraded=False（%r）' % res.active.name)

        # 5.2 local 死 → off，且必须报原因
        cfg2 = ai_config.AIConfig(mode='local', local_base='http://127.0.0.1:9',
                                  local_model='guard-model')
        res2 = ai_providers.resolve_chain(cfg2, use_cache=False)
        ok(res2.active.name == 'off' and res2.degraded,
           '§5.2 本地连不上 → 退到 off 且 degraded=True')
        ok('无法连接' in (res2.reason or ''),
           '§5.3 降级原因写清了是什么问题（%r）' % (res2.reason or '')[:60])

        # 5.4 本地死 + 在线通 → 用在线
        cfg3 = ai_config.AIConfig(mode='local', local_base='http://127.0.0.1:9',
                                  local_model='guard-model',
                                  online_base=base_on, online_model='fake-online',
                                  online_key='k')
        res3 = ai_providers.resolve_chain(cfg3, use_cache=False)
        ok(res3.active.name == 'online',
           '§5.4 ⭐ 本地挂了自动用在线（active=%r）' % res3.active.name)
        ok(res3.degraded and 'online' in (res3.reason or ''),
           '§5.5 但**必须报**这是降级（理由 %r）' % (res3.reason or '')[:50])

        # 5.6 模型没拉 → 不许当成可用
        cfg4 = ai_config.AIConfig(mode='local', local_base=base_miss,
                                  local_model='guard-model')
        res4 = ai_providers.resolve_chain(cfg4, use_cache=False)
        ok(res4.active.name == 'off', '§5.6 服务在但模型没拉 → 不可用（active=%r）'
           % res4.active.name)
        item = [c for c in res4.chain if c['name'] == 'local'][0]
        ok(item['reason'] == 'model-missing',
           '§5.7 原因必须是 model-missing（%r），不是笼统的 unreachable'
           % item.get('reason'))

        # 5.8 显式 online 但没配 → 退本地（不静默变成 off）
        cfg5 = ai_config.AIConfig(mode='online', local_base=base_ok,
                                  local_model='guard-model')
        res5 = ai_providers.resolve_chain(cfg5, use_cache=False)
        ok(res5.active.name == 'local' and res5.degraded,
           '§5.8 mode=online 但没配在线 → 退到本地并报降级')
        ok(any('没配在线' in n for n in cfg5.notes),
           '§5.9 并且有一条 note 说明为什么（%r）' % (cfg5.notes[:1] or ''))

        # 5.10 auto 且两边都通 → 本地优先（在线省钱）
        cfg6 = ai_config.AIConfig(mode='auto', local_base=base_ok,
                                  local_model='guard-model',
                                  online_base=base_on, online_model='fake-online')
        res6 = ai_providers.resolve_chain(cfg6, use_cache=False)
        ok(res6.active.name == 'local',
           '§5.10 auto 模式本地可用时**优先本地**（不偷偷走在线花钱）')
    finally:
        for s in (srv_ok, srv_miss, srv_on):
            s.shutdown()


# ============================================================================
# §6 真探活
# ============================================================================
def sec6():
    sec('§6  探活是真探活（不是回显配置），且有缓存')
    srv, base, state = serve_fake(ollama_routes('guard-model'))
    p = ai_providers.LocalProvider(base, 'guard-model')
    try:
        r1 = p.probe()
        ok(r1['ready'] is True and r1['reachable'] is True,
           '§6.1 假服务在 → ready=True（ms=%.1f）' % (r1['ms'] or 0))
        ok(state.count('/api/tags') == 1,
           '§6.2 探活打的是 GET /api/tags（%d 次）' % state.count('/api/tags'))
    finally:
        srv.shutdown()
    # 关掉之后同一个 base 必须变不可用
    r2 = p.probe()
    ok(r2['ready'] is False and r2['reason'] in ('unreachable', 'timeout'),
       '§6.3 ⭐ 服务关掉后同一 base_url 立刻 ready=False（reason=%r）——'
       '证明不是回显配置' % r2.get('reason'))

    # off provider 永不 ready
    ok(ai_providers.OffProvider().probe()['ready'] is False,
       '§6.4 OffProvider.probe() 永不为 ready（否则等于假装有后端）')

    # 缓存：同 10s 内第二次命中缓存
    ai_providers.reset_probe_cache()
    srv, base, state = serve_fake(ollama_routes('guard-model'))
    try:
        cfg = ai_config.AIConfig(mode='local', local_base=base, local_model='guard-model')
        r_a = ai_providers.resolve_chain(cfg, use_cache=True)
        r_b = ai_providers.resolve_chain(cfg, use_cache=True)
        ok(r_a.cached is False and r_b.cached is True,
           '§6.5 第一次真探、第二次命中缓存（10s TTL）')
        ok(state.count('/api/tags') == 1,
           '§6.6 缓存真的少打了一次（%d 次）' % state.count('/api/tags'))
        r_c = ai_providers.resolve_chain(cfg, use_cache=True)
        ok(r_c.cached is True, '§6.7 TTL 内仍然命中')
        ai_providers.reset_probe_cache()
        r_d = ai_providers.resolve_chain(cfg, use_cache=True)
        ok(r_d.cached is False and state.count('/api/tags') == 2,
           '§6.8 reset 之后重新探活（%d 次）' % state.count('/api/tags'))
    finally:
        srv.shutdown()


# ============================================================================
# §7 翻译：无 AI 时不许假装
# ============================================================================
def sec7():
    sec('§7  翻译链：off 时受控层照常、MT 一次不调、未命中就 503')
    # 假 Ollama：**不是**给 off 模式用的，而是用来数「off 模式有没有偷偷打它」
    srv, base, state = serve_fake(ollama_routes('guard-model'))
    user2 = os.path.join(_TMP, 'tr_off_user')
    proc2, b2, log2 = start_backend(['--ai', 'off', '--ollama-url', base], user2)
    try:
        before = state.count()
        st, tpl = http_json(b2 + '/api/translate', {'text': 'plural of pie'})
        ok(st == 200 and tpl.get('source') == 'template' and tpl.get('translation'),
           '§7.1 off 模式模板层照常：%r → %r' % ('plural of pie', tpl.get('translation')))

        st, glo = http_json(b2 + '/api/translate', {'text': '(law)'})
        ok(st == 200 and glo.get('source') == 'glossary' and glo.get('translation'),
           '§7.2 off 模式术语表照常：%r → %r' % ('(law)', glo.get('translation')))

        st, fail = http_json(b2 + '/api/translate',
                             {'text': 'A quick brown fox jumps over the lazy dog'})
        ok(st == 503, '§7.3 ⭐ 未命中且无 AI → 503（HTTP %d）' % st)
        ok(fail.get('success') is False and fail.get('translation') == '',
           '§7.4 ⭐ 译文是空串，**不是英文原文**（不许拿原文冒充译文）')
        ok('无 AI 模式' in (fail.get('error') or ''),
           '§7.5 错误原因说清是「无 AI 模式」（%r）' % (fail.get('error') or '')[:40])
        ok((fail.get('ai') or {}).get('active') == 'off',
           '§7.6 503 响应里也带了 ai 块')

        after = state.count()
        ok(after == before,
           '§7.7 ⭐ off 模式对假 Ollama 的调用次数 = %d（必须 0 增量）'
           % (after - before))
    finally:
        stop_backend(proc2, log2)
        srv.shutdown()


# ============================================================================
# §8 单一来源
# ============================================================================
URL_TOKENS = ('/api/chat', '/api/tags', '/api/generate', '/v1/chat/completions',
              '/v1/models')


def runtime_py_files():
    """web_service 下的运行期 .py（跳过 __pycache__）。"""
    out = []
    for name in sorted(os.listdir(SERVICE)):
        if name.endswith('.py'):
            out.append(os.path.join(SERVICE, name))
    ai_dir = os.path.join(SERVICE, 'ai')
    for name in sorted(os.listdir(ai_dir)):
        if name.endswith('.py'):
            out.append(os.path.join(ai_dir, name))
    return out


def string_literals(src):
    """源码里的字符串常量（**docstring 与注释不算**）—— tokenize + ast 配合。

    为什么要这么麻烦：本项目的 docstring 里大量引用接口路径（解释用），
    拿正则扫会把说明文字当成代码；而单靠 `tokenize` 分不出 docstring
    （docstring 也是 STRING token）。所以先用 `ast` 找出所有 docstring 的起始行，
    再把那些行的 STRING token 剔掉。
    """
    out = []
    try:
        tree = ast.parse(src)
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (SyntaxError, tokenize.TokenError, IndentationError):
        return out

    doc_lines = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        body = getattr(node, 'body', None) or []
        if not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                and isinstance(first.value.value, str):
            doc_lines.add(first.value.lineno)

    for tok in toks:
        if tok.type == tokenize.STRING and tok.start[0] not in doc_lines:
            out.append((tok.start[0], tok.string))
    return out


def sec8():
    sec('§8  单一来源：出网只在 ai/providers.py，别处不许有第二份 base_url')
    others = []
    for path in runtime_py_files():
        name = os.path.relpath(path, SERVICE).replace('\\', '/')
        if name == 'ai/providers.py':
            continue
        for lineno, lit in string_literals(read(path)):
            for token in URL_TOKENS:
                if token in lit:
                    others.append('%s:%d %s' % (name, lineno, token))
    ok(not others, '§8.1 除 ai/providers.py 外没有别处拼这些接口路径（%r）'
       % (others[:3] or ''))

    # base_url / 模型默认值只许在 ai/config.py
    dup = []
    for path in runtime_py_files():
        name = os.path.relpath(path, SERVICE).replace('\\', '/')
        if name in ('ai/config.py', 'ai/providers.py'):
            continue
        for lineno, lit in string_literals(read(path)):
            if '11434' in lit:
                dup.append('%s:%d' % (name, lineno))
    ok(not dup, '§8.2 只有 ai/config.py 定义本机 Ollama 地址（重复定义处：%r）' % (dup or ''))

    vendors = ('openai.com', 'dashscope', 'moonshot', 'deepseek', 'bigmodel',
               'hunyuan', 'qianfan', 'volces', 'anthropic', 'gpt-4o')
    hits = []
    url_re = re.compile(r'https?://[^\s\'"\\]+')
    for path in runtime_py_files():
        name = os.path.relpath(path, SERVICE).replace('\\', '/')
        for lineno, lit in string_literals(read(path)):
            for url in url_re.findall(lit):
                low = url.lower()
                for v in vendors:
                    if v in low:
                        hits.append('%s:%d %s' % (name, lineno, url))
    ok(not hits, '§8.3 没有任何厂商**端点**被写进代码（%r）—— 换后端只改配置' % (hits[:3] or ''))

    # ai_helper 里不许再有 requests.post / self.api_url 之类直连
    src = read(os.path.join(SERVICE, 'ai_helper.py'))
    tree = ast.parse(src)
    posts = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ('post', 'get') and isinstance(node.func.value, ast.Name) \
                    and node.func.value.id == 'requests':
                posts.append(node.lineno)
    ok(not posts, '§8.4 ai_helper.py 里 0 处直连 requests（实际 %r）—— 出网只剩 _chat' % posts)
    ok('def _chat' in src, '§8.5 ai_helper 有唯一的出网入口 _chat()')

    api_lits = [lit for _ln, lit in string_literals(read(os.path.join(SERVICE, 'web_api.py')))]
    bad_api = [lit for lit in api_lits if 'api/chat' in lit or 'api/tags' in lit]
    ok(not bad_api,
       '§8.6 web_api.py 里不拼模型接口路径（命中 %r）—— 它只调 AI_HELPER / Provider'
       % (bad_api[:2] or ''))

    # 前端：不许再教用户「--api-key」（那是 V11.76 删掉的死参数）
    fe = []
    jsdir = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')
    for name in sorted(os.listdir(jsdir)):
        if name.endswith('.js') and '--api-key' in read(os.path.join(jsdir, name)):
            fe.append(name)
    ok(not fe, '§8.7 前端不再出现死参数 --api-key（%r）' % (fe or ''))


# ============================================================================
# §9 请求形状
# ============================================================================
def sec9():
    sec('§9  请求形状：local 打 /api/chat，online 打 /v1/chat/completions + Bearer')
    srv, base, state = serve_fake(ollama_routes('guard-model'))
    try:
        p = ai_providers.LocalProvider(base, 'guard-model')
        text = p.chat([{'role': 'user', 'content': 'hi'}], temperature=0.7,
                      max_tokens=1234, timeout=20, keep_alive='30m')
        ok(text == '好的', '§9.1 local 能解析 message.content（%r）' % text)
        path, payload = state.calls[-1]
        ok(path == '/api/chat', '§9.2 local 打 /api/chat（%r）' % path)
        ok(payload.get('model') == 'guard-model', '§9.3 带 model')
        ok(payload.get('stream') is False, '§9.4 stream=False')
        opts = payload.get('options') or {}
        ok(opts.get('temperature') == 0.7 and opts.get('num_predict') == 1234,
           '§9.5 options 里 temperature / num_predict 透传（%r）' % opts)
        ok(payload.get('keep_alive') == '30m',
           '§9.6 keep_alive 透传（不带则空闲 5 分钟卸载，翻译下次冷启动 45s）')

        empty = ai_providers.LocalProvider(base, 'guard-model')
        state.routes['/api/chat'] = (200, {'message': {'content': '   '}})
        try:
            empty.chat([{'role': 'user', 'content': 'x'}])
            ok(False, '§9.7 空内容必须抛 ProviderError')
        except ai_providers.ProviderError as e:
            ok(e.reason == 'empty', '§9.7 空内容 → reason=empty（%r）' % e.reason)
    finally:
        srv.shutdown()

    srv2, base2, st2 = serve_fake(openai_routes())
    try:
        on = ai_providers.OnlineProvider(base2, 'fake-online', 'sk-test')
        t = on.chat([{'role': 'user', 'content': 'hi'}], temperature=0.3, max_tokens=99)
        ok(t == '在线回答', '§9.8 online 能解析 choices[0].message.content（%r）' % t)
        path, payload = st2.calls[-1]
        ok(path == '/v1/chat/completions', '§9.9 online 打 /v1/chat/completions（%r）' % path)
        ok(payload.get('model') == 'fake-online' and payload.get('max_tokens') == 99,
           '§9.10 带 model / max_tokens')
        # header 不在 payload 里，只能从 provider 的方法看
        ok(on._headers().get('Authorization') == 'Bearer sk-test',
           '§9.11 带 Authorization: Bearer')
        ok('Authorization' not in ai_providers.OnlineProvider(base2, 'm', '')._headers(),
           '§9.12 没有 key 时不硬塞空 Authorization（自己搭的服务不鉴权）')

        for raw, want in ((base2, base2 + '/v1/chat/completions'),
                          (base2 + '/v1', base2 + '/v1/chat/completions'),
                          (base2 + '/v1/chat/completions', base2 + '/v1/chat/completions')):
            got = ai_providers.OnlineProvider(raw, 'm').chat_url()
            ok(got == want, '§9.13 base_url 归一：%r → %r' % (raw, got))

        st2.routes['/v1/models'] = (401, {'error': 'bad key'})
        pr = on.probe()
        ok(pr['ready'] is False and pr['reason'] == 'auth',
           '§9.14 401 → reason=auth（不重试、不假装）')
    finally:
        srv2.shutdown()


# ============================================================================
SECTIONS = (sec1, sec2, sec3, sec4, sec5, sec6, sec7, sec8, sec9)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    only = None
    if '--only' in argv:
        # `--only 4,7` 只跑指定章节：假绿检验要证明「是这一节抓住了改坏的地方」
        only = {int(x) for x in argv[argv.index('--only') + 1].split(',') if x.strip()}

    print('=' * 74)
    print('check_ai_modes —— V11.78 三种 AI 模式兼容守卫')
    print('临时目录: %s' % _TMP)
    print('主库: %s' % MAIN_DB)
    if only:
        print('只跑章节: %s' % sorted(only))
    print('=' * 74)

    for idx, fn in enumerate(SECTIONS, 1):
        if only and idx not in only:
            continue
        try:
            fn()
        except BackendWontStart as exc:
            # 起不来是因为本机没主库，还是后端真坏了？看**事实**：主库在不在。
            why = _needs.main_db()
            if why:
                SKIP.append('%s 未跑：%s' % (fn.__name__, why))
                print('  · %s 未跑（本机没有主库）' % fn.__name__)
            else:
                import traceback
                traceback.print_exc()
                ok(False, '%s 起不来：%r' % (fn.__name__, exc))
        except Exception as exc:
            import traceback
            traceback.print_exc()
            ok(False, '%s 抛异常：%r' % (fn.__name__, exc))

    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d  SKIP %d' % (len(PASS), len(FAIL), len(SKIP)))
    for f in FAIL:
        print('  ✗ %s' % f)
    for m in SKIP:
        print('  · %s' % m)
    print('=' * 74)
    shutil.rmtree(_TMP, ignore_errors=True)
    if FAIL:
        return 1
    if SKIP:
        print('返回 2 = 本机缺主库、有章节没跑（既不是 PASS，也不是 FAIL）。')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
