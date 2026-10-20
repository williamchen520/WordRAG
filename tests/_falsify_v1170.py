# -*- coding: utf-8 -*-
"""V11.70 假绿检验：冷启动预热 —— 把每一处保证逐个改坏，守卫必须针对性地红。

要证明的事（每条改坏都必须命中**对应**的断言）：

  A  预热请求换成空 prompt                  —— §2.7 必须红（空 prompt 会丢时长字段）
  B  num_predict 改成 64                    —— §2.5 必须红（预热去生成正文了）
  C  keep_alive 不带                        —— §2.4 必须红（5 分钟就卸载，预热白做）
  D  load_ms 用 0 冒充「缺字段」            —— §3.6 必须红
  E  超时不再单独处理                       —— §4.3 必须红
  F  线程不再是 daemon                      —— §5.6 必须红
  G  去掉「已经在跑就别再起」               —— §5.10 必须红（打两次 Ollama）
  H  开关判断恒真（off 也预热）             —— §5.1 必须红
  I  预热顺手记记账本                       —— §7.1 必须红（冒充翻译）
  J  start_warmup 挪到 app.run 之后         —— §8.3 必须红
  K  main 里同步 .join() 等它加载完          —— §8.4 必须红
  L  状态字段少一个                         —— §8.9 必须红
  M  /api/ai/status 不报 warmup             —— §8.11 必须红
  N  argparse 去掉 choices（拼错也接受）     —— §1.2 必须红
  O  状态迁移和 warmup() 结果脱钩            —— §5.7 必须红
  P  预热改了账本的桶（静态那条也得抓）      —— §8.6 必须红

外加一条**反向约束**：A 坏源码 + 把 §2.7 断言改成恒真 → 那条消息必须消失
（铁律 34：按「那条消息消失」判，不按整体变绿）。

驱动器复用 `_falsify_v1126.run_checks` / `reverse_checks`（同一份实现，不抄第二份）。
用法：python tests/_falsify_v1170.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

FILES = {
    'ai': os.path.join(ROOT, 'web_service', 'ai_helper.py'),
    'api': os.path.join(ROOT, 'web_service', 'web_api.py'),
    'guard': os.path.join(ROOT, 'tests', 'check_warmup.py'),
}

# ---- marker：必须是那条断言特有的串（铁律 39）
MSG_PROMPT = '§2.7 prompt 是空串'
MSG_NPREDICT = '§2.5 num_predict 不是 1'
MSG_KEEPALIVE = '§2.4 keep_alive 没带或不对'
MSG_LOADNULL = '§3.6 响应里没有 load_duration 时 load_ms 必须是 None'
MSG_TIMEOUT = '§4.3 超时没有被降级'
MSG_DAEMON = '§5.6 预热线程不是 daemon'
MSG_ONCE = '§5.10 重复调用又打了'
MSG_OFFCALL = '§5.1 `--warm-translate off` 竟然起了线程'
MSG_LEDGER = '§7.1 预热记进了账本'
MSG_BEFORE = '§8.3 start_warmup() 不在'
MSG_JOIN = '§8.4 main() 第'
MSG_FIELDS = '§8.9 状态字段缺'
MSG_STATUS = '§8.11 /api/ai/status 没把 warmup 报出来'
MSG_CHOICES = '§1.2 `--warm-translate offf` 没有报错退出'
MSG_READY = '§5.7 跑完状态不是 ready'
MSG_STATIC_LEDGER = '§8.6 _warmup_worker 里调了账本'

# ---- A：预热请求换成空 prompt（Ollama 会只回 done_reason=load，时长字段全丢）
A_OLD = "                    'prompt': 'hi',"
A_BAD = "                    'prompt': '',"

# ---- B：num_predict 改成 64
B_OLD = "                    'options': {'num_predict': 1},"
B_BAD = "                    'options': {'num_predict': 64},"

# ---- C：不带 keep_alive
C_OLD = """                    'stream': False,
                    'keep_alive': TRANSLATE_KEEP_ALIVE,
                    'options': {'num_predict': 1},"""
C_BAD = """                    'stream': False,
                    'options': {'num_predict': 1},"""

# ---- D：缺字段用 0 冒充
D_OLD = "                    'load_ms': None if load_ns is None else load_ns / ns,"
D_BAD = "                    'load_ms': (load_ns or 0) / ns,"

# ---- E：超时不再单独处理（ReadTimeout 落到通用 except）
# 片段必须带上下面那行 return：`except requests.exceptions.Timeout:` 在 ai_helper.py 里
# 出现 3 次（call_qwen_api / translate / warmup），只写这一行会被预检判「不唯一」。
E_OLD = """        except requests.exceptions.Timeout:
            return {'ok': False, 'load_ms': None, 'total_ms': None,
                    'wall_ms': (time.time() - t0) * 1000.0,
                    'error': f'预热超时（>{(timeout or TRANSLATE_TIMEOUT)}s）'}"""
E_BAD = """        except requests.exceptions.ConnectTimeout:
            return {'ok': False, 'load_ms': None, 'total_ms': None,
                    'wall_ms': (time.time() - t0) * 1000.0,
                    'error': f'预热超时（>{(timeout or TRANSLATE_TIMEOUT)}s）'}"""

# ---- F：线程不是 daemon
F_OLD = "                             name='translate-warmup', daemon=True)"
F_BAD = "                             name='translate-warmup', daemon=False)"

# ---- G：去掉幂等判断
G_OLD = """        if _warmup_thread is not None:
            return _warmup_thread"""
G_BAD = """        if False:
            return _warmup_thread"""

# ---- H：开关判断恒真
H_OLD = "    if WARM_TRANSLATE != 'on':"
H_BAD = "    if False:"

# ---- I：预热顺手记账
I_OLD = """    with _WARMUP_LOCK:
        _WARMUP['state'] = 'running'"""
I_BAD = """    with _WARMUP_LOCK:
        _WARMUP['state'] = 'running'
    translate_ledger.hit('mt')"""

# ---- J：挪到 app.run 之后
J_OLD = """    start_warmup()

    app.run(host=args.host, port=args.port, debug=False, threaded=True)"""
J_BAD = """    app.run(host=args.host, port=args.port, debug=False, threaded=True)
    start_warmup()"""

# ---- K：同步等它加载完
K_OLD = """    start_warmup()

    app.run"""
K_BAD = """    start_warmup().join()

    app.run"""

# ---- L：状态字段少一个
L_OLD = """    'wall_ms': None,
    'error': None,
}"""
L_BAD = """    'error': None,
}"""

# ---- M：/api/ai/status 不报 warmup
M_OLD = """        # V11.70：`ready` 之前，「翻译慢」这件事是**可解释**的，不用再靠猜
        'warmup': warmup_snapshot(),"""
M_BAD = """        # V11.70：（假绿检验：故意不报预热状态）"""

# ---- N：argparse 不校验取值
N_OLD = """    parser.add_argument('--warm-translate', default='on', type=str.lower,
                        choices=('on', 'off'),"""
N_BAD = """    parser.add_argument('--warm-translate', default='on', type=str.lower,"""

# ---- O：状态迁移和结果脱钩
O_OLD = "            'state': 'ready' if ok else 'failed',"
O_BAD = "            'state': 'failed' if ok else 'failed',"

FORWARD = [
    ('A 预热请求换成空 prompt（时长字段全丢）', 'ai', A_OLD, A_BAD, MSG_PROMPT),
    ('B num_predict 改成 64（预热去生成正文）', 'ai', B_OLD, B_BAD, MSG_NPREDICT),
    ('C 不带 keep_alive（5 分钟就卸载）', 'ai', C_OLD, C_BAD, MSG_KEEPALIVE),
    ('D 缺字段用 0 冒充加载耗时', 'ai', D_OLD, D_BAD, MSG_LOADNULL),
    ('E 超时不再单独处理', 'ai', E_OLD, E_BAD, MSG_TIMEOUT),
    ('F 线程不再是 daemon', 'api', F_OLD, F_BAD, MSG_DAEMON),
    ('G 去掉「已经在跑就别再起」', 'api', G_OLD, G_BAD, MSG_ONCE),
    ('H 开关判断恒真（off 也预热）', 'api', H_OLD, H_BAD, MSG_OFFCALL),
    ('I 预热顺手记进账本', 'api', I_OLD, I_BAD, MSG_LEDGER),
    ('I2 同一个坏法也被静态检查抓住', 'api', I_OLD, I_BAD, MSG_STATIC_LEDGER),
    ('J start_warmup 挪到 app.run 之后', 'api', J_OLD, J_BAD, MSG_BEFORE),
    ('K main 里同步等加载完', 'api', K_OLD, K_BAD, MSG_JOIN),
    ('L 状态字段少一个', 'api', L_OLD, L_BAD, MSG_FIELDS),
    ('M /api/ai/status 不报 warmup', 'api', M_OLD, M_BAD, MSG_STATUS),
    ('N argparse 去掉 choices', 'api', N_OLD, N_BAD, MSG_CHOICES),
    ('O 状态迁移和结果脱钩', 'api', O_OLD, O_BAD, MSG_READY),
]

# 反向约束：把 §2.7 断言的条件改成恒真（不删整段，避免 IndentationError —— 铁律 52）
GUARD_RELAX_OLD = "    ok((pl.get('prompt') or '') != '',"
GUARD_RELAX_NEW = "    ok(True or (pl.get('prompt') or '') != '',"


def run_guard():
    r = subprocess.run([PY, 'tests/check_warmup.py'], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main():
    print('=' * 74)
    print('V11.70 假绿检验：冷启动预热')
    print('=' * 74)

    problems = run_checks(FORWARD, FILES, '守卫（§1–§8）',
                          runner=run_guard, red_marker='FAILED:')

    print()
    problems += reverse_checks(
        [('A 坏源码 + 把 §2.7 断言改成恒真', [
            ('ai', A_OLD, A_BAD),
            ('guard', GUARD_RELAX_OLD, GUARD_RELAX_NEW),
        ], MSG_PROMPT)],
        dict(FILES), '守卫 §2.7（反向约束）',
        runner=run_guard)

    print('-' * 74)
    print('%s：%d 项有问题' % ('全部 HIT' if problems == 0 else '有 MISS', problems))
    return 0 if problems == 0 else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
