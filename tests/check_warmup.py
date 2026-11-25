#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.70 守卫：冷启动预热（把「模型进显存」从请求路径上挪走）。

这一版只做一件事：服务起来时后台把模型拉进显存。所以它能坏的地方都很具体 ——
坏掉之后**服务一切正常**，只是「第一条翻译要不要等 6 秒」这件事悄悄回到原样：

 1. **开关形同虚设**（§1）。`--warm-translate off` 必须**一次模型都不碰**
    （显存是别人的）；拼错（`offf`）必须**当场报错退出**，不许被静默当成 on ——
    那样等于偷偷占掉 4.43 GB 显存还告诉用户「关掉了」。
 2. **请求形状不对**（§2）。`/api/generate`、`num_predict=1`、`keep_alive` 带上；
    **prompt 不能是空串** —— 空 prompt 时 Ollama 只回 `{"done_reason":"load"}`，
    一个时长字段都没有（第一版就这么写，日志里打出「加载 0 ms / 含往返 6120 ms」）。
 3. **时长是编的**（§3）。`load_ms` 必须来自 Ollama 自报的 `load_duration`（纳秒→毫秒）；
    **缺字段时要报 None，不许用 0 冒充**「加载耗时为 0」。
 4. **失败把服务搞挂**（§4/§6）。Ollama 没开 / 模型没拉 / 超时 / 500，全都只能变成一个
    `failed` 状态 —— 这是启动路径上的调用，它不许成为服务起不来的原因。
 5. **发两次**（§5）。`start_warmup()` 可重复调用，但**只许打一次 Ollama**。
 6. **冒充翻译**（§7）。预热直接打 Ollama，不经过 `/api/translate` ——
    账本的 9 个桶和 `request_stats['translate']` 一个数都不许动。
 7. **线程不是 daemon**（§8）。否则 Ctrl+C 之后进程退不干净。
 8. **位置错了**（§8）。`start_warmup()` 必须在 `app.run()` **之前**、
    且**不许 await**（同步等它加载 = 把「翻译慢」换成「整站 8 秒开不了」）。

用法：
    python tests/check_warmup.py
（需要 flask 与 requests。缺 requests 时守卫会明确说明「运行时用例未执行」并以
 rc=2 退出 —— 「没验证」不是「通过」，绝不输出 PASS。）
"""
import ast
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import requests as _requests
except ImportError:                                  # pragma: no cover
    _requests = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))

# 本机代理会拦 127.0.0.1（项目里踩过），假服务器必须走直连
os.environ['NO_PROXY'] = '127.0.0.1,localhost'
os.environ['no_proxy'] = '127.0.0.1,localhost'

import _isolation          # noqa: E402
_isolation.tm_off()

import translate_ledger    # noqa: E402

WEB_API = os.path.join(ROOT, 'web_service', 'web_api.py')
# P3：预热状态机整块搬到 warmup.py，AI 状态体搬到 ai_status.py。
# 下面 §8 是按**源码文本**判的，靶文件必须跟着函数走 —— 留在 web_api.py 上查
# `_warmup_worker` / `_WARMUP` 会直接「找不到」（崩），而崩了很容易被顺手改成
# `if x is not None:` 一句了事，那等于把这条判据删了。
WARM_MODULE = os.path.join(ROOT, 'web_service', 'warmup.py')
AI_STATUS = os.path.join(ROOT, 'web_service', 'ai_status.py')
# P3：`api_ai_status` 这个 handler 搬进了蓝图模块
ROUTES_AI = os.path.join(ROOT, 'web_service', 'routes', 'ai_routes.py')
# P4：`main()` 整块搬进 server_main.py —— §8.1~§8.4 断的是「预热调用与 app.run 的先后」，
# 那四行现在住在那儿。web_api.py 只剩装配，里面**不该**再有 main（§8.14 钉着）。
MAIN_MODULE = os.path.join(ROOT, 'web_service', 'server_main.py')
AI_HELPER_PY = os.path.join(ROOT, 'web_service', 'ai_helper.py')

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)
        print('   x ' + msg)


def sec(title):
    print('\n' + title)


# ---------------------------------------------------------------- 假 Ollama
class _FakeOllama(BaseHTTPRequestHandler):
    """假 Ollama：记下每次收到的路径与请求体，按 mode 决定怎么回。

    mode:
        ok        —— 带 load_duration / total_duration（正常）
        nofields  —— 只有 done/done_reason（**空 prompt 时 Ollama 的真实形状**）
        err500    —— 500
        slow      —— 先睡 1.5s（测超时）
    """
    mode = 'ok'
    captured = []

    def do_POST(self):                                   # noqa: N802
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n)
        try:
            payload = json.loads(raw.decode('utf-8'))
        except Exception:
            payload = None
        type(self).captured.append((self.path, payload))
        mode = type(self).mode
        if mode == 'slow':
            time.sleep(1.5)
        if mode == 'err500':
            body = b'{"error":"boom"}'
            self.send_response(500)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        payload_out = {'done': True, 'response': 'x'}
        if mode == 'ok':
            payload_out.update({
                'load_duration': 6096000000,      # 6,096 ms，取自真实量测
                'total_duration': 6200000000,
                'eval_duration': 5000000,
            })
        elif mode == 'nofields':
            payload_out.update({'done_reason': 'load'})
        data = json.dumps(payload_out).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):                        # 别刷屏
        pass


def serve_fake(mode):
    _FakeOllama.mode = mode
    _FakeOllama.captured = []
    srv = ThreadingHTTPServer(('127.0.0.1', 0), _FakeOllama)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, 'http://127.0.0.1:%d' % srv.server_address[1]


class FakeHelper(object):
    """给 start_warmup 用的桩：只验状态机，不碰网络。

    V11.78：`start_warmup()` 现在要先看**链里有没有本地后端**（off / 纯在线模式
    不该预热）。所以桩必须带一个最小的 chain —— 这不是为了让守卫变绿，
    而是这条接口真的变了：没有本地模型的模式不预热，本身就是要守住的行为
    （见 `check_ai_modes.py` §4.8）。
    """

    class _Local(object):
        name = 'local'
        label = '本地模型（桩）'

        def configured(self):
            return True

    def __init__(self, result=None, raises=None, chain=None):
        self.calls = [0]
        self._result = result or {'ok': True, 'load_ms': 6096.0, 'total_ms': 6200.0,
                                  'wall_ms': 6339.0, 'error': None}
        self._raises = raises
        self.chain = list(chain) if chain is not None else [self._Local()]

    def warmup(self):
        self.calls[0] += 1
        if self._raises:
            raise self._raises
        return dict(self._result)


# ---------------------------------------------------------------- §1
def check_switch():
    sec('§1 开关：off 就一次都不碰，拼错就当场报错')
    import web_api
    ok(web_api.WARM_TRANSLATE == 'on', '§1.1 默认不是 on（实为 %r）' % web_api.WARM_TRANSLATE)

    # 拼错必须退出码非 0 —— 不许静默当 on（那样是偷偷占 4.43 GB 显存）
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    r = subprocess.run([sys.executable, WEB_API, '--db', os.path.join(ROOT, 'data', 'x.db'),
                        '--warm-translate', 'offf', '--help'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env=env, timeout=120)
    ok(r.returncode != 0, '§1.2 `--warm-translate offf` 没有报错退出（rc=%s）—— 拼错被静默接受'
       % r.returncode)
    ok('invalid' in (r.stderr + r.stdout).lower(),
       '§1.3 拼错时没说出「invalid」：%r' % (r.stderr or r.stdout)[-200:])

    # 大写要能归一（type=str.lower），否则用户写 ON 就得再猜一次
    r2 = subprocess.run([sys.executable, WEB_API, '--db', os.path.join(ROOT, 'data', 'x.db'),
                         '--warm-translate', 'ON', '--help'],
                        capture_output=True, text=True, encoding='utf-8', errors='replace',
                        env=env, timeout=120)
    ok(r2.returncode == 0, '§1.4 `--warm-translate ON` 被拒（rc=%s）—— 大写没有归一'
       % r2.returncode)
    ok('--warm-translate' in r2.stdout, '§1.5 --help 里没有 --warm-translate')


# ---------------------------------------------------------------- §2
def check_payload():
    sec('§2 请求形状：打哪个接口、带什么参数（prompt 不许为空）')
    import ai_helper
    srv, base = serve_fake('ok')
    try:
        h = ai_helper.AIHelper(db_path=None, model='guard-model', ollama_base=base)
        h.warmup(timeout=30)
    finally:
        srv.shutdown()
    n = len(_FakeOllama.captured)
    ok(n == 1,
       '§2.1 应该恰好打一次 Ollama，实为 %d 次%s'
       % (n, '（requests 没装时 warmup() 会直接返回、一次都不打）' if n == 0 else ''))
    if n == 0:
        # 别让 captured[0] 抛 IndexError 把整份报告吞掉：那是「缺依赖」不是
        # 「断言失败」，读者应该看到上面那条 §2.1 和一句人话。main() 有依赖预检，
        # 这里防的是直接 import 本模块调 check_payload() 的旁路。
        return
    path, pl = _FakeOllama.captured[0]
    ok(path == '/api/generate', '§2.2 打错接口：%r（预热走 generate，不套对话模板）' % path)
    ok(pl.get('model') == 'guard-model', '§2.3 model 没传对：%r' % (pl or {}).get('model'))
    ok(pl.get('keep_alive') == ai_helper.TRANSLATE_KEEP_ALIVE,
       '§2.4 keep_alive 没带或不对：%r（不带则默认 5 分钟就卸载，预热白做）'
       % (pl or {}).get('keep_alive'))
    ok((pl.get('options') or {}).get('num_predict') == 1,
       '§2.5 num_predict 不是 1：%r（预热不该生成正文）' % (pl.get('options') or {}))
    ok(pl.get('stream') is False, '§2.6 stream 不是 False：%r' % (pl or {}).get('stream'))
    # 踩坑记录：空 prompt 时 Ollama 只回 {"done":true,"done_reason":"load"}，
    # **没有任何时长字段** → load_ms 静默变 0。所以 prompt 必须非空。
    ok((pl.get('prompt') or '') != '',
       '§2.7 prompt 是空串 —— Ollama 会只回 done_reason=load、不带时长字段，load_ms 就成 0 了')


# ---------------------------------------------------------------- §3
def check_durations():
    sec('§3 时长必须来自 Ollama 自报的纳秒字段，缺字段不许用 0 冒充')
    import ai_helper
    srv, base = serve_fake('ok')
    try:
        h = ai_helper.AIHelper(db_path=None, model='guard-model', ollama_base=base)
        r = h.warmup(timeout=30)
    finally:
        srv.shutdown()
    ok(r['ok'] is True, '§3.1 正常响应被判成失败：%r' % r)
    ok(r['load_ms'] is not None and abs(r['load_ms'] - 6096.0) < 0.01,
       '§3.2 load_ms 不是 6096（纳秒→毫秒换算错）：%r' % r['load_ms'])
    ok(r['total_ms'] is not None and abs(r['total_ms'] - 6200.0) < 0.01,
       '§3.3 total_ms 换算错：%r' % r['total_ms'])
    ok((r['wall_ms'] or 0) > 0, '§3.4 wall_ms 没记：%r' % r['wall_ms'])

    srv2, base2 = serve_fake('nofields')      # 复刻「空 prompt」那种响应
    try:
        h2 = ai_helper.AIHelper(db_path=None, model='guard-model', ollama_base=base2)
        r2 = h2.warmup(timeout=30)
    finally:
        srv2.shutdown()
    ok(r2['ok'] is True, '§3.5 只有 done/done_reason 的响应被判成失败：%r' % r2)
    ok(r2['load_ms'] is None,
       '§3.6 响应里没有 load_duration 时 load_ms 必须是 None（用 0 冒充就是假数字）：%r'
       % r2['load_ms'])


# ---------------------------------------------------------------- §4
def check_failures():
    sec('§4 三种失败都只能变成返回值，不许抛')
    import ai_helper

    def call(base, timeout=30):
        h = ai_helper.AIHelper(db_path=None, model='guard-model', ollama_base=base)
        try:
            return h.warmup(timeout=timeout), None
        except Exception as e:                       # 抛了就是红
            return None, e

    srv, base = serve_fake('err500')
    try:
        r, exc = call(base)
    finally:
        srv.shutdown()
    ok(exc is None and r and r['ok'] is False and '状态码' in (r['error'] or ''),
       '§4.1 500 没有被降级成 ok=False：%r / %r' % (r, exc))

    r2, exc2 = call('http://127.0.0.1:9', timeout=3)     # 没人听
    ok(exc2 is None and r2 and r2['ok'] is False and 'Ollama' in (r2['error'] or ''),
       '§4.2 连不上没有被降级：%r / %r' % (r2, exc2))

    srv3, base3 = serve_fake('slow')
    try:
        r3, exc3 = call(base3, timeout=0.2)
    finally:
        srv3.shutdown()
    ok(exc3 is None and r3 and r3['ok'] is False and '超时' in (r3['error'] or ''),
       '§4.3 超时没有被降级：%r / %r' % (r3, exc3))


# ---------------------------------------------------------------- §5
def check_state_machine():
    sec('§5 状态机：off 一次不碰 / 幂等只打一次 / 线程是 daemon')
    import web_api

    # 5.1 开关关着 → 一次都不碰
    web_api.reset_warmup()
    old_switch, old_helper = web_api.WARM_TRANSLATE, web_api.AI_HELPER
    try:
        web_api.WARM_TRANSLATE = 'off'
        f = FakeHelper()
        web_api.AI_HELPER = f
        t = web_api.start_warmup()
        ok(t is None, '§5.1 `--warm-translate off` 竟然起了线程')
        ok(f.calls[0] == 0, '§5.2 开关关着仍然调了 %d 次模型（显存是别人的）' % f.calls[0])
        ok(web_api.warmup_snapshot()['state'] == 'off',
           '§5.3 关着时状态不是 off：%r' % web_api.warmup_snapshot()['state'])

        # 5.4 没有 AIHelper
        web_api.WARM_TRANSLATE = 'on'
        web_api.AI_HELPER = None
        ok(web_api.start_warmup() is None
           and web_api.warmup_snapshot()['state'] == 'unavailable',
           '§5.4 没有 AIHelper 时状态不是 unavailable：%r' % web_api.warmup_snapshot()['state'])

        # 5.5 正常一遍
        web_api.reset_warmup()
        f = FakeHelper()
        web_api.AI_HELPER = f
        t = web_api.start_warmup()
        ok(t is not None, '§5.5 开关开着却没起线程')
        ok(getattr(t, 'daemon', False) is True,
           '§5.6 预热线程不是 daemon —— Ctrl+C 之后进程退不干净')
        t.join(10)
        snap = web_api.warmup_snapshot()
        ok(snap['state'] == 'ready', '§5.7 跑完状态不是 ready：%r' % snap['state'])
        ok(snap['load_ms'] == 6096.0, '§5.8 load_ms 没从 warmup() 透传上来：%r' % snap['load_ms'])
        ok(snap['started_at'] and snap['finished_at'],
           '§5.9 起止时间没记：%r' % snap)

        # 5.10 幂等：再调一次不许再打
        t2 = web_api.start_warmup()
        t2.join(10) if t2 is not None else None
        ok(f.calls[0] == 1, '§5.10 重复调用又打了 %d 次模型（应该永远只有 1 次）' % f.calls[0])
        ok(t2 is t, '§5.11 重复调用返回了另一个线程对象')
    finally:
        web_api.WARM_TRANSLATE, web_api.AI_HELPER = old_switch, old_helper
        web_api.reset_warmup()


# ---------------------------------------------------------------- §6
def check_failure_state():
    sec('§6 失败只留状态，不许把服务搞挂')
    import web_api
    old_switch, old_helper = web_api.WARM_TRANSLATE, web_api.AI_HELPER
    try:
        web_api.WARM_TRANSLATE = 'on'

        # 6.1 warmup 自己抛（第二道网）
        web_api.reset_warmup()
        web_api.AI_HELPER = FakeHelper(raises=RuntimeError('boom'))
        t = web_api.start_warmup()
        t.join(10)
        snap = web_api.warmup_snapshot()
        ok(snap['state'] == 'failed', '§6.1 warmup 抛异常后状态不是 failed：%r' % snap['state'])
        ok('boom' in (snap['error'] or ''), '§6.2 异常信息没留在状态里：%r' % snap['error'])

        # 6.3 warmup 返回 ok=False
        web_api.reset_warmup()
        web_api.AI_HELPER = FakeHelper(result={'ok': False, 'load_ms': None, 'total_ms': None,
                                               'wall_ms': 12.0, 'error': '无法连接 Ollama'})
        t = web_api.start_warmup()
        t.join(10)
        snap = web_api.warmup_snapshot()
        ok(snap['state'] == 'failed' and 'Ollama' in (snap['error'] or ''),
           '§6.3 ok=False 没有变成 failed：%r' % snap)
    finally:
        web_api.WARM_TRANSLATE, web_api.AI_HELPER = old_switch, old_helper
        web_api.reset_warmup()


# ---------------------------------------------------------------- §7
def check_isolation():
    sec('§7 预热不许冒充翻译：账本与分母一个数都不许动')
    import web_api
    old_switch, old_helper = web_api.WARM_TRANSLATE, web_api.AI_HELPER
    try:
        translate_ledger.reset()
        web_api.request_stats['translate'] = 0
        web_api.WARM_TRANSLATE = 'on'
        web_api.reset_warmup()
        web_api.AI_HELPER = FakeHelper()
        t = web_api.start_warmup()
        t.join(10)
        snap = translate_ledger.snapshot()
        ok(snap['total'] == 0,
           '§7.1 预热记进了账本（total=%d）—— 那会把「几条真进了模型」算多' % snap['total'])
        ok(all(v == 0 for v in snap['layers'].values()),
           '§7.2 预热污染了桶：%r' % snap['layers'])
        ok(snap['mt']['calls'] == 0,
           '§7.3 预热被算成一次 MT 调用（calls=%d）—— 耗时统计会被摊薄' % snap['mt']['calls'])
        ok(web_api.request_stats['translate'] == 0,
           '§7.4 预热让 request_stats["translate"] 加了 %d —— 查一次账本就会骗自己'
           % web_api.request_stats['translate'])
    finally:
        web_api.WARM_TRANSLATE, web_api.AI_HELPER = old_switch, old_helper
        web_api.reset_warmup()
        translate_ledger.reset()


# ---------------------------------------------------------------- §8
def check_static():
    sec('§8 静态：位置、daemon、字段集合（改坏也看不出来的那些）')
    src = open(WEB_API, encoding='utf-8').read()
    tree = ast.parse(src)
    # P4：main() 搬进 server_main.py。这里同时留两份解析结果，各有各的用处：
    #   main_tree —— §8.1~§8.4 断「预热调用与 app.run 的先后」，那四行只在那里；
    #   tree      —— §8.14 断「这些名字在 web_api.py 里**没有**第二份」。
    main_src = open(MAIN_MODULE, encoding='utf-8').read()
    main_tree = ast.parse(main_src)
    # 三个宿主文件：入口（main 的位置）/ 预热状态机 / AI 状态体。
    # 每条判据只打**它真正住着的**那个文件，并额外断言它在别的文件里**没有第二份**
    # （判据见 §8.14）。
    warm_src = open(WARM_MODULE, encoding='utf-8').read()
    warm_tree = ast.parse(warm_src)
    ai_src = open(AI_STATUS, encoding='utf-8').read()
    ai_tree = ast.parse(ai_src)

    fn = next((n for n in main_tree.body if isinstance(n, ast.FunctionDef)
               and n.name == 'main'), None)
    ok(fn is not None, '§8.1 找不到 main()（应在 server_main.py）')
    if fn is not None:
        calls = []
        joins = []
        for n in ast.walk(fn):
            if isinstance(n, ast.Call):
                f = n.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
                # `.join(` 只收**线程**那一种：main() 里还有一堆 `' | '.join(...)`
                # 字符串拼接的日志行，全收进来就会假红（第一版就是这么红的）。
                # 认得出的线程：`start_warmup().join()` 或 `_warmup_thread.join()`。
                if isinstance(f, ast.Attribute) and f.attr == 'join':
                    recv = f.value
                    is_thread = (
                        isinstance(recv, ast.Call) and isinstance(recv.func, ast.Name)
                        and recv.func.id == 'start_warmup'
                    ) or (isinstance(recv, ast.Name) and 'warmup' in recv.id.lower())
                    if is_thread:
                        joins.append(n.lineno)
                if nm in ('start_warmup', 'run'):
                    calls.append((nm, n.lineno))
        warm = [ln for nm, ln in calls if nm == 'start_warmup']
        run = [ln for nm, ln in calls if nm == 'run']
        ok(len(warm) == 1, '§8.2 main() 里 start_warmup() 调了 %d 次（应为 1）' % len(warm))
        ok(warm and run and warm[0] < run[0],
           '§8.3 start_warmup() 不在 app.run() 之前（预热晚于服务开始接客）')
        # 不许同步等：等的话服务要 2.1+6.1 秒才可用（把「翻译慢」换成「整站开不了」）
        ok(not joins,
           '§8.4 main() 第 %r 行出现 .join() —— 同步等待会把「翻译慢」变成「整站开不了」'
           % joins)

    worker = next((n for n in warm_tree.body if isinstance(n, ast.FunctionDef)
                   and n.name == '_warmup_worker'), None)
    ok(worker is not None, '§8.5 找不到 _warmup_worker()')
    if worker is not None:
        bad = [n for n in ast.walk(worker)
               if isinstance(n, ast.Attribute) and n.attr in ('hit', 'note_mt')
               and isinstance(n.value, ast.Name) and n.value.id == 'translate_ledger']
        ok(not bad, '§8.6 _warmup_worker 里调了账本（预热会冒充翻译）')

    # 线程关键字里必须有 daemon=True（运行期那条 §5.6 也测了，这里防的是「靠默认值」）
    daemon_kw = [n for n in ast.walk(warm_tree) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute) and n.func.attr == 'Thread'
                 and any(k.arg == 'daemon' and isinstance(k.value, ast.Constant)
                         and k.value.value is True for k in n.keywords)]
    ok(len(daemon_kw) >= 1, '§8.7 threading.Thread 没写 daemon=True（靠默认值是脆的）')

    # 状态字段集合：少一个 = 接口悄悄少一个数
    assign = next((n for n in warm_tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == '_WARMUP' for t in n.targets)), None)
    ok(assign is not None and isinstance(assign.value, ast.Dict), '§8.8 找不到 _WARMUP 字面量')
    if assign is not None and isinstance(assign.value, ast.Dict):
        keys = {k.value for k in assign.value.keys if isinstance(k, ast.Constant)}
        need = {'state', 'switch', 'started_at', 'finished_at',
                'load_ms', 'total_ms', 'wall_ms', 'error'}
        ok(need <= keys, '§8.9 状态字段缺：%r' % sorted(need - keys))

    # P3：这个 handler 搬进了 `routes/ai_routes.py`。判据仍然是"它存在"，
    # 只是要在**它现在住的那个文件**里找 —— 留在 web_api.py 上找必然找不到，
    # 而"找不到"很容易被顺手改成 `if status_fn is not None:`，那等于删了这条。
    routes_ai_tree = ast.parse(open(ROUTES_AI, encoding='utf-8').read())
    status_fn = next((n for n in routes_ai_tree.body if isinstance(n, ast.FunctionDef)
                      and n.name == 'api_ai_status'), None)
    ok(status_fn is not None, '§8.10 找不到 api_ai_status()（应在 routes/ai_routes.py）')

    # V11.78：状态体搬进了 `_ai_status_payload()`（`/api/ai/config` POST 也要用它），
    # 所以「warmup 必须在响应里」这条判据换个落点：先找 payload 函数里的返回字典，
    # 再补一条**运行期**检查（真打一次接口）—— 结构变了，判据的含义不变。
    payload_fn = next((n for n in ai_tree.body if isinstance(n, ast.FunctionDef)
                       and n.name == '_ai_status_payload'), None)
    keys = set()
    if payload_fn is not None:
        for node in ast.walk(payload_fn):
            if isinstance(node, ast.Dict):
                keys |= {k.value for k in node.keys if isinstance(k, ast.Constant)}
    ok('warmup' in keys,
       '§8.11 状态负载里没把 warmup 报出来（接口少了这个数，payload 键=%r）'
       % sorted(k for k in keys if isinstance(k, str))[:6])

    try:
        import web_api as _wa
        _saved = _wa.AI_HELPER
        _wa.AI_HELPER = None          # 只验形状，不打网络
        try:
            with _wa.app.test_client() as cli:
                _payload = cli.get('/api/ai/status').get_json()
            ok(isinstance(_payload, dict) and 'warmup' in _payload,
               '§8.13 运行期 /api/ai/status 真的有 warmup 字段')
        finally:
            _wa.AI_HELPER = _saved
    except Exception as exc:
        ok(False, '§8.13 调 /api/ai/status 失败：%r' % exc)

    # 状态机的「就绪」必须由 ok 决定，不许写死
    ok("'state': 'ready' if ok else 'failed'" in warm_src,
       '§8.12 状态迁移被改过 —— ready 不该和 warmup() 的结果脱钩')

    # P3 新增：搬完之后「源头只有一份」这件事也得有人看着。
    # 判据不是"新文件里有"，而是"老文件里没有 + 老名字仍能取到同一个对象"。
    # P4 把 `main` 加进这张单子：web_api.py 里**不许**再长出 `def main()`。
    # 理由不是洁癖 —— 指纹锚点按「文件::函数」冻结，一旦这里出现一个 3 行的空壳
    # `def main()`，下次 `--freeze` 就会把 414 行那个锚点重新冻到空壳上，
    # 最该盯的启动装配从此失去保护，而输出只会说"已冻结 62 个函数"。
    for name in ('_warmup_worker', 'warmup_snapshot', 'start_warmup', 'main'):
        ok(not any(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body),
           '§8.14 `%s` 在 web_api.py 里又长出了第二份定义' % name)
    ok(not any(isinstance(n, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id == '_WARMUP' for t in n.targets) for n in tree.body),
       '§8.15 `_WARMUP` 在 web_api.py 里有第二份字面量')
    try:
        import warmup as _w

        import web_api as _a
        ok(_a.warmup_snapshot is _w.warmup_snapshot,
           '§8.16 `web_api.warmup_snapshot` 不是 warmup.py 里那一个（旧调用点会看到旧状态）')
        ok(_a.get_db is __import__('db_session').get_db,
           '§8.17 `web_api.get_db` 不是 db_session 里那一个')
    except ImportError as exc:
        ok(False, '§8.16 导入失败：%r' % exc)


def main():
    # 依赖预检：requests 没装时 LocalProvider.warmup() 会直接返回「未安装」，
    # 假 Ollama 一次都收不到请求 —— §2 的 captured[0] 就会抛 IndexError，
    # 整份报告只剩一个 traceback，读者根本看不出是「环境缺包」。
    # 这里明确说清楚并以 rc=2 退出；**不输出 PASS** —— 没验证不等于通过。
    if _requests is None:
        print('=' * 62)
        # 前缀统一成 `[SKIP]`：`check_skip_contract` 靠这个**结构**认出
        # 「这条守卫声明了自己本机跑不了」，并要求它必须 rc=2、不许 return 0。
        # 措辞各写一套的话，那条契约就只能靠穷举字符串，迟早漏。
        print('[SKIP] 运行时用例未执行：本机没有安装 requests。')
        print('  · 受影响：§2 请求形状 / §3 时长 / §4 失败降级 / §5~§7 状态机')
        print('            与隔离 / §8.13 运行期接口（都要真打一次假 Ollama）')
        print('  · 装依赖：python -m pip install requests')
        print('  · 本守卫以 rc=2 退出（区别于真失败 rc=1），且不输出 PASS。')
        print('=' * 62)
        return 2
    check_switch()
    check_payload()
    check_durations()
    check_failures()
    check_state_machine()
    check_failure_state()
    check_isolation()
    check_static()

    print('\n' + '=' * 62)
    if FAIL:
        print('FAILED: %d 项通过，%d 项失败' % (PASS[0], len(FAIL)))
        for m in FAIL:
            print('  - ' + m)
        return 1
    print('PASS: %d 项全部通过' % PASS[0])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
