#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
measure_cold_start.py —— 量「冷启动 22.5 s」到底是什么冷、冷在哪一步

文档里那句「唯一的断崖是冷启动 22.5 s」一直没有被拆开过。本脚本只量，不改代码。
冷启动在这个项目里其实是**两件不相干的事**，混在一起就永远优化错东西：

  A. **Ollama 权重加载**（4.7 GB 进显存）—— 只要模型被换出，第一次就要重付。
  B. **服务进程冷启动**（Python import + 模块初始化 + 打开 238 万行只读库）——
     每次重启服务都要付，跟模型无关。

再加两件必须一起量的事，否则「优化」只是把等待挪个地方：

  C. **预热到底管不管用**：先打一次极小生成把模型拉起来，紧接着的真实翻译
     是不是立刻变成热态？（是 → 预热能把「请求等」换成「启动等」）
  D. **保活要占多少显存**：预热之后 `size_vram` 是多少（决定能不能常驻）。

口径：
  - 模型加载时间取 Ollama 自己返回的 `load_duration`（纳秒，精确值），
    不是「墙钟减去猜的生成时间」。
  - 探测服务起在 **5098**、`--tm-db off`（不读不写生产翻译记忆），
    所以同一句不会被 TM 缓存成「热态」—— 否则量到的全是缓存命中。
  - 每条请求都记录 `source`，确认它真的走到了想量的那一层（`ai_qwen` / `tm` / `template`）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_cold_start.py
    ./venv_rag/Scripts/python.exe tests/measure_cold_start.py --skip-boot   # 只量模型
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                    # 安全：输出编码失败不该影响量测
    pass

PY = sys.executable
SERVICE_PY = os.path.join(ROOT, 'web_service', 'web_api.py')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

PROBE_PORT = 5098
PROBE_BASE = 'http://127.0.0.1:%d' % PROBE_PORT
OLLAMA = 'http://127.0.0.1:11434'
MODEL = 'qwen2.5'
KEEP_ALIVE = '30m'

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# --------------------------------------------------------------------------- 工具
def http_json(url, payload=None, timeout=300):
    """返回 (json, 墙钟秒)。payload 为 None 时走 GET。"""
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers)
    t0 = time.time()
    with _OPENER.open(req, timeout=timeout) as r:
        body = json.loads(r.read().decode('utf-8'))
    return body, time.time() - t0


def try_json(url, timeout=3):
    try:
        return http_json(url, timeout=timeout)[0]
    except Exception:
        return None


def loaded_models():
    ps = try_json(OLLAMA + '/api/ps') or {}
    return {m.get('name') or m.get('model'): m for m in (ps.get('models') or [])}


def unload(wait_s=40.0):
    """把模型踢出显存，并等它真的走掉（返回等待秒数）。"""
    t0 = time.time()
    subprocess.run(['ollama', 'stop', MODEL], capture_output=True, text=True,
                   encoding='utf-8', errors='replace', timeout=120)
    while time.time() - t0 < wait_s:
        if not loaded_models():
            return time.time() - t0
        time.sleep(0.2)
    return time.time() - t0


def fmt_ms(v):
    return '—' if v is None else '%.0f' % v


def ns_ms(v):
    """Ollama 的时长字段是纳秒。"""
    return None if v is None else v / 1e6


# --------------------------------------------------------------------------- A / C / D
def probe_ollama_round(label):
    """踢掉模型 → 一次极小生成，量「纯加载」与「加载后第一口生成」。"""
    wait = unload()
    models = loaded_models()
    print('  [%s] ollama stop 生效耗时 %.1fs，当前已载模型: %s'
          % (label, wait, list(models) or '无'))
    assert not models, '模型没被卸载，后面的数不是冷启动'

    body, wall = http_json(OLLAMA + '/api/generate', {
        'model': MODEL,
        'prompt': 'hi',
        'stream': False,
        'keep_alive': KEEP_ALIVE,
        'options': {'num_predict': 1},
    })
    load = ns_ms(body.get('load_duration'))
    ev = ns_ms(body.get('eval_duration'))
    total = ns_ms(body.get('total_duration'))
    print('    墙钟 %6.1f ms   load %6.1f ms   eval %5.1f ms   total %6.1f ms'
          % (wall * 1000, load or 0, ev or 0, total or 0))
    print('    注: load/total 是 Ollama 自报的纳秒字段，不是推算值')

    ps = loaded_models().get(MODEL) or loaded_models()
    m = list(ps.values())[0] if ps else {}
    vram = m.get('size_vram')
    print('    显存占用 size_vram = %s（%.2f GB）'
          % (vram, (vram or 0) / 1024 ** 3))
    return {'wall_ms': wall * 1000, 'load_ms': load, 'eval_ms': ev,
            'total_ms': total, 'vram': vram}


# --------------------------------------------------------------------------- B
def boot_probe_service(extra_env=None, timeout=180):
    """起探测服务（5098，TM off），量「进程起到能接请求」多久。

    子进程输出必须落文件，不能用 PIPE：Windows 匿名管道只有 4 KB 左右，
    启动 banner 一超就把子进程卡在 write 上，永远到不了 `app.run()` ——
    量测脚本自己制造假死，第一次跑就踩到了（180 s 未就绪）。
    """
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    if extra_env:
        env.update(extra_env)
    cmd = [PY, SERVICE_PY, '--db', MAIN_DB, '--port', str(PROBE_PORT),
           '--host', '127.0.0.1', '--tm-db', 'off']
    log_path = os.path.join(tempfile.gettempdir(), 'probe_service_5098.log')
    log_fh = open(log_path, 'w', encoding='utf-8', errors='replace')
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log_fh,
                            stderr=subprocess.STDOUT, env=env)
    boot = {'ready': None}
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            log_fh.close()
            with open(log_path, encoding='utf-8', errors='replace') as f:
                out = f.read()
            raise RuntimeError('探测服务起不来，退出码 %s\n%s' % (proc.returncode, out[-3000:]))
        try:
            with _OPENER.open(PROBE_BASE + '/api/stats', timeout=1) as r:
                if r.status == 200:
                    boot['ready'] = time.time() - t0
                    break
        except Exception:
            pass
        time.sleep(0.02)
    if boot['ready'] is None:
        proc.terminate()
        log_fh.close()
        raise RuntimeError('探测服务 %.0fs 内没就绪（日志: %s）' % (timeout, log_path))
    proc._probe_log = log_path
    proc._probe_fh = log_fh
    return proc, boot['ready']


def stop_proc(proc):
    try:
        proc.terminate()
        proc.wait(timeout=15)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    fh = getattr(proc, '_probe_fh', None)
    if fh and not fh.closed:
        fh.close()


# --------------------------------------------------------------------------- 真服务翻译
FREE_TEXTS = [
    'A small garden tool with a curved blade used for pruning shrubs.',
    'The committee reached a decision after three long meetings in autumn.',
    'From Middle English, probably borrowed from an Old Norse compound word.',
    'She refused to acknowledge the letter because it was never delivered.',
]
_idx = {'n': 0}


def next_text():
    t = FREE_TEXTS[_idx['n'] % len(FREE_TEXTS)]
    _idx['n'] += 1
    return t


def translate(text):
    body, wall = http_json(PROBE_BASE + '/api/translate', {'text': text}, timeout=300)
    return body, wall


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-boot', action='store_true', help='只量模型加载，不起探测服务')
    args = ap.parse_args()

    print('=' * 78)
    print('冷启动量测 —— 机器: %s' % sys.platform)
    print('=' * 78)

    result = {}

    # ---------- A. 纯模型加载（两轮，看稳不稳）
    print('\n【A】Ollama 权重加载（直连 11434，绕开本项目代码）')
    rounds = [probe_ollama_round('第 1 轮'), probe_ollama_round('第 2 轮')]
    loads = [r['load_ms'] for r in rounds if r['load_ms']]
    result['model_load_ms'] = loads
    result['vram'] = rounds[-1]['vram']
    if len(loads) >= 2:
        print('  两轮 load: %s ms（差 %.1f%%）'
              % (' / '.join(fmt_ms(x) for x in loads),
                 100.0 * abs(loads[1] - loads[0]) / max(loads)))

    if args.skip_boot:
        return summarize(result)

    # ---------- B. 服务进程冷启动
    print('\n【B】服务进程冷启动（5098，--tm-db off）')
    proc, ready = boot_probe_service()
    print('  进程起到 /api/stats 200：%.2f s' % ready)
    result['boot_s'] = ready
    try:
        # 结构：进程就绪 ≠ 业务路径就绪。先打一条模板命中（绝不该碰模型）。
        tpl, dt = translate('plural of pie')
        print('  模板命中一条（不该碰模型）：%.3f s  source=%s'
              % (dt, tpl.get('source')))
        result['template_first_ms'] = dt * 1000

        # 一条真实查词（走读库路径，仍不该碰模型）
        try:
            _w, dt_w = http_json(PROBE_BASE + '/api/word/happy', timeout=120)
            print('  首个词页 /api/word/happy：%.3f s' % dt_w)
            result['first_word_ms'] = dt_w * 1000
        except Exception as e:
            print('  首个词页失败（不影响结论）: %s' % e)

        # ---------- C. 模型被踢掉之后，第一条真实翻译
        print('\n【C】真服务冷启动第一条翻译（模型已卸载）')
        wait = unload()
        print('  ollama stop 生效 %.1fs' % wait)
        txt = next_text()
        body, wall = translate(txt)
        print('  第一条：%6.1f ms  source=%s  text=%s'
              % (wall * 1000, body.get('source'), txt[:44]))
        result['first_translate_ms'] = wall * 1000
        result['first_source'] = body.get('source')

        # ---------- D. 热态稳定值
        print('\n【D】热态（模型已加载）连续三条')
        warm = []
        for _ in range(3):
            txt = next_text()
            body, wall = translate(txt)
            warm.append(wall * 1000)
            print('  %6.0f ms  source=%s  text=%s'
                  % (wall * 1000, body.get('source'), txt[:40]))
        result['warm_ms'] = warm

        # ---------- E. 预热是否等价于「把等待搬到启动时」
        print('\n【E】先预热再翻译（验证预热真的能免掉请求侧的等待）')
        wait = unload()
        print('  ollama stop 生效 %.1fs' % wait)
        t0 = time.time()
        http_json(OLLAMA + '/api/generate', {
            'model': MODEL, 'prompt': '', 'stream': False,
            'keep_alive': KEEP_ALIVE, 'options': {'num_predict': 1},
        })
        warm_cost = time.time() - t0
        print('  预热一次耗时 %.1f s（这就是搬去启动时的代价）' % warm_cost)
        body, wall = translate(next_text())
        print('  预热后第一条真实翻译：%6.0f ms  source=%s'
              % (wall * 1000, body.get('source')))
        result['warmup_cost_s'] = warm_cost
        result['after_warmup_ms'] = wall * 1000

        # ---------- F. 账本视角：MT 调用耗时
        stats = try_json(PROBE_BASE + '/api/translate/stats') or {}
        if stats:
            mt = stats.get('mt') or {}
            print('\n【F】账本（本次探测进程）: requests=%s mt.calls=%s avg=%s max=%s'
                  % (stats.get('requests'), mt.get('calls'), mt.get('ms_avg'), mt.get('ms_max')))
    finally:
        stop_proc(proc)

    return summarize(result)


def summarize(result):
    print('\n' + '=' * 78)
    print('结论（数字都在上面，这里只做算术）')
    print('=' * 78)
    loads = result.get('model_load_ms') or []
    if loads:
        print('  模型加载        : %s ms（均值 %s）'
              % (' / '.join(fmt_ms(x) for x in loads), fmt_ms(sum(loads) / len(loads))))
    if result.get('boot_s') is not None:
        print('  服务进程冷启动  : %.2f s' % result['boot_s'])
    if result.get('first_translate_ms') is not None:
        print('  首条翻译（冷）  : %.0f ms' % result['first_translate_ms'])
    if result.get('warm_ms'):
        print('  热态三条        : %s ms' % ' / '.join('%.0f' % x for x in result['warm_ms']))
    if result.get('after_warmup_ms') is not None:
        print('  预热后第一条    : %.0f ms' % result['after_warmup_ms'])
    if result.get('vram'):
        print('  保活显存        : %.2f GB' % (result['vram'] / 1024 ** 3))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
