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
PY 由驱动器解析：venv_rag 存在就用它，否则回退 sys.executable —— 不挑解释器。

靶文件迁移记录（2026-11-25 复活，之前误记为「16 个锚点全死」）：
  · A~E  V11.78 AI 后端搬进 ai/providers.py，payload 缩进 20→16 空格，
          超时破坏点改成 _post() 的 Timeout 分支（带 sess.post 上下文消歧）
  · F~O  P3/P4 状态机→warmup.py、main()→server_main.py、AI 状态体→ai_status.py
守卫 check_warmup.py 的 16 条消息一个没改，所以「改坏 → 对应断言红」仍成立。
用法：python tests/_falsify_v1170.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _falsify_v1126 import PY, ROOT, reverse_checks, run_checks  # noqa: E402

# 靶文件必须跟着函数走（P2 起立下的规矩）：V11.78 把预热请求搬进
# ai/providers.py（LocalProvider.warmup），P3 把状态机 / AI 状态体拆进
# warmup.py / ai_status.py，P4 把 main() 拆进 server_main.py。
# 守卫 check_warmup.py 的 16 条消息（MSG_*）一个都没变 —— 所以锚点换到
# 新宿主之后，这 16 条判据仍然有效；之前的「16 个全死」是只查了旧文件得出的结论。
FILES = {
    'prov': os.path.join(ROOT, 'web_service', 'ai', 'providers.py'),
    'warm': os.path.join(ROOT, 'web_service', 'warmup.py'),
    'main': os.path.join(ROOT, 'web_service', 'server_main.py'),
    'status': os.path.join(ROOT, 'web_service', 'ai_status.py'),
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
MSG_STATUS = '§8.11 状态负载里没把 warmup 报出来'
MSG_CHOICES = '§1.2 `--warm-translate offf` 没有报错退出'
MSG_READY = '§5.7 跑完状态不是 ready'
MSG_STATIC_LEDGER = '§8.6 _warmup_worker 里调了账本'

# ---- A~E：预热请求的实现现在住在 ai/providers.py 的 LocalProvider.warmup()。
# V11.78 之后 payload 是传给 _post(...) 的字典，缩进从 20 空格变成 16 空格；
# 守卫 §2/§3/§4 是**真跑** AIHelper.warmup() 打假 Ollama，不是读源码，
# 所以改这里就能让对应的断言变红。
A_OLD = "                'prompt': 'hi',"
A_BAD = "                'prompt': '',"

B_OLD = "                'options': {'num_predict': 1},"
B_BAD = "                'options': {'num_predict': 64},"

C_OLD = """                'stream': False,
                'keep_alive': TRANSLATE_KEEP_ALIVE,
                'options': {'num_predict': 1},"""
C_BAD = """                'stream': False,
                'options': {'num_predict': 1},"""

D_OLD = "                'load_ms': None if load_ns is None else load_ns / ns,"
D_BAD = "                'load_ms': (load_ns or 0) / ns,"

# ---- E：超时不再单独处理。
# 新实现里超时由 _post() 抛 ProviderError('timeout', ...)，warmup() 按
# e.reason == 'timeout' 给出「预热超时（>Ns）」。把 _post 的 Timeout 分支换成
# ConnectTimeout，ReadTimeout 就会落到通用 RequestException → reason 变
# unreachable → 消息里再没有「超时」二字，§4.3 立刻红。
# ⚠️ `except requests.exceptions.Timeout:` 在 _post 与 _get 里各有一份、下一行也
#    完全相同，只写它会被引擎的「不唯一」预检拦下 —— 必须带上 sess.post 那行消歧。
E_OLD = """        return sess.post(url, json=payload, timeout=timeout, headers=headers or {})
    except requests.exceptions.ConnectionError:
        raise ProviderError('unreachable', '无法连接 %s' % url)
    except requests.exceptions.Timeout:
        raise ProviderError('timeout', '请求超时（>%ss）：%s' % (timeout, url))"""
E_BAD = """        return sess.post(url, json=payload, timeout=timeout, headers=headers or {})
    except requests.exceptions.ConnectionError:
        raise ProviderError('unreachable', '无法连接 %s' % url)
    except requests.exceptions.ConnectTimeout:
        raise ProviderError('timeout', '请求超时（>%ss）：%s' % (timeout, url))"""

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
    import translate_ledger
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
# ---- M：/api/ai/status 不报 warmup
# §8.11 现在是「按 _ai_status_payload 找**所有**返回字典的常量键」，而状态体有
# 两条返回路径（ai_helper 为 None / 正常），各带一个 warmup 键 —— 只删一条不红。
# 所以锚点必须一次覆盖两条路径，把两个键一起改名；不改结构、不动 import。
M_OLD = """            'warmup': warmup_snapshot(),
            'sys': sys_block,
        }

    res = state.ai_helper.resolution(refresh=refresh)
    data = res.to_dict()
    online_configured = bool(cfg and cfg.online_configured())
    return {
        # ---- 模式与真实生效者 ----
        'mode': data['mode'],
        'mode_source': cfg.origin_of('mode') if cfg else 'default',
        'active': data['active'],
        'enabled': data['enabled'],
        'model': data['model'],
        # `backend` 保留旧名字（前端/文档已在用），值 = 生效的后端名
        'backend': data['active'] if data['enabled'] else None,
        'ollama_base': (cfg.local_base if cfg else None),
        # ---- 降级必须报出来（静默降级是本项目反复踩的坑）----
        'degraded': data['degraded'],
        'degrade_reason': data['reason'],
        # ---- 链：每个后端**实际探活**的结果，不是配置回显 ----
        'chain': data['chain'],
        'auth_required': bool(online_configured and data['active'] == 'online'),
        'online': {
            'configured': online_configured,
            'base_url': cfg.online_base if cfg else '',
            'model': cfg.online_model if cfg else '',
            # ⚠️ 只报「有没有」，不报 key 本身（连长度都不报）
            'key_set': bool(cfg and cfg.key_set()),
        } if cfg else {'configured': False, 'base_url': '', 'model': '', 'key_set': False},
        'config_path': state.ai_config_path,
        'notes': _notes(cfg.notes if cfg else []),
        'probe': {'cached': data['cached'], 'at': data['probed_at']},
        # V11.70：`ready` 之前，「翻译慢」这件事是**可解释**的，不用再靠猜
        'warmup': warmup_snapshot(),"""
M_BAD = """            'warmup_disabled': warmup_snapshot(),
            'sys': sys_block,
        }

    res = state.ai_helper.resolution(refresh=refresh)
    data = res.to_dict()
    online_configured = bool(cfg and cfg.online_configured())
    return {
        # ---- 模式与真实生效者 ----
        'mode': data['mode'],
        'mode_source': cfg.origin_of('mode') if cfg else 'default',
        'active': data['active'],
        'enabled': data['enabled'],
        'model': data['model'],
        # `backend` 保留旧名字（前端/文档已在用），值 = 生效的后端名
        'backend': data['active'] if data['enabled'] else None,
        'ollama_base': (cfg.local_base if cfg else None),
        # ---- 降级必须报出来（静默降级是本项目反复踩的坑）----
        'degraded': data['degraded'],
        'degrade_reason': data['reason'],
        # ---- 链：每个后端**实际探活**的结果，不是配置回显 ----
        'chain': data['chain'],
        'auth_required': bool(online_configured and data['active'] == 'online'),
        'online': {
            'configured': online_configured,
            'base_url': cfg.online_base if cfg else '',
            'model': cfg.online_model if cfg else '',
            # ⚠️ 只报「有没有」，不报 key 本身（连长度都不报）
            'key_set': bool(cfg and cfg.key_set()),
        } if cfg else {'configured': False, 'base_url': '', 'model': '', 'key_set': False},
        'config_path': state.ai_config_path,
        'notes': _notes(cfg.notes if cfg else []),
        'probe': {'cached': data['cached'], 'at': data['probed_at']},
        # V11.70：`ready` 之前，「翻译慢」这件事是**可解释**的，不用再靠猜
        'warmup_disabled': warmup_snapshot(),"""

# ---- N：argparse 不校验取值
N_OLD = """    parser.add_argument('--warm-translate', default='on', type=str.lower,
                        choices=('on', 'off'),"""
N_BAD = """    parser.add_argument('--warm-translate', default='on', type=str.lower,"""

# ---- O：状态迁移和结果脱钩
O_OLD = "            'state': 'ready' if ok else 'failed',"
O_BAD = "            'state': 'failed' if ok else 'failed',"

# target 是「这段源码现在住在哪个文件」，不是「哪个版本的接口」——
# 守卫判据（MSG_*）没变，换的只是被改坏的那份文件。
FORWARD = [
    ('A 预热请求换成空 prompt（时长字段全丢）', 'prov', A_OLD, A_BAD, MSG_PROMPT),
    ('B num_predict 改成 64（预热去生成正文）', 'prov', B_OLD, B_BAD, MSG_NPREDICT),
    ('C 不带 keep_alive（5 分钟就卸载）', 'prov', C_OLD, C_BAD, MSG_KEEPALIVE),
    ('D 缺字段用 0 冒充加载耗时', 'prov', D_OLD, D_BAD, MSG_LOADNULL),
    ('E 超时不再单独处理', 'prov', E_OLD, E_BAD, MSG_TIMEOUT),
    ('F 线程不再是 daemon', 'warm', F_OLD, F_BAD, MSG_DAEMON),
    ('G 去掉「已经在跑就别再起」', 'warm', G_OLD, G_BAD, MSG_ONCE),
    ('H 开关判断恒真（off 也预热）', 'warm', H_OLD, H_BAD, MSG_OFFCALL),
    ('I 预热顺手记进账本', 'warm', I_OLD, I_BAD, MSG_LEDGER),
    ('I2 同一个坏法也被静态检查抓住', 'warm', I_OLD, I_BAD, MSG_STATIC_LEDGER),
    ('J start_warmup 挪到 app.run 之后', 'main', J_OLD, J_BAD, MSG_BEFORE),
    ('K main 里同步等加载完', 'main', K_OLD, K_BAD, MSG_JOIN),
    ('L 状态字段少一个', 'warm', L_OLD, L_BAD, MSG_FIELDS),
    ('M /api/ai/status 不报 warmup', 'status', M_OLD, M_BAD, MSG_STATUS),
    ('N argparse 去掉 choices', 'main', N_OLD, N_BAD, MSG_CHOICES),
    ('O 状态迁移和结果脱钩', 'warm', O_OLD, O_BAD, MSG_READY),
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
            ('prov', A_OLD, A_BAD),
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
