# -*- coding: utf-8 -*-
"""阶段 3 前置量测：一个词页现在是「7 条 HTTP + 7 次模型调用」，批量化到底值多少。

**只量，不改代码。** 三件事必须量，否则阶段 3 就是凭感觉开工：

  1. 串行 7 条 vs 并发 7 条的真实耗时 —— 并发是不是真并发（Ollama 默认
     `OLLAMA_NUM_PARALLEL=1`，7 个线程打进去可能只是排队）。
  2. 一次 prompt 塞 N 条、要求按编号返回，模型**能不能老实返回 N 条**。
     ⚠️ 这与 V11.66 占位符被证伪是同一类风险：模型会静默丢段/改写，
     所以必须数「返回几条」而不是「看起来对不对」。
  3. 批量结果与单条结果的**质量差异**（尤其短释义与长词源混在一批）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_translate_batch.py --page hood
    ./venv_rag/Scripts/python.exe tests/measure_translate_batch.py --batch-only

⚠️ 依赖 5099 已启动；脚本自己不做任何写库动作（但服务端会写回 TM，
   所以第二次跑同一页会命中缓存 —— 每次量测前换词，或用未翻过的句子）。
"""

import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web_service'))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
BASE = 'http://127.0.0.1:5099'
OLLAMA = 'http://127.0.0.1:11434'

# 本地代理会拦 127.0.0.1（见 AGENTS.md 的坑），一律绕开
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post_json(url, payload, timeout=300):
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, data=data,
                                 headers={'Content-Type': 'application/json'})
    t0 = time.time()
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            body = json.loads(r.read().decode('utf-8'))
            return r.status, body, time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, {'error': e.read().decode('utf-8', 'replace')[:200]}, time.time() - t0


def get_json(url, timeout=30):
    with _OPENER.open(url, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def page_texts(word):
    """取一个词「前端真实会发的」那批请求：可见释义 + 例句 + 词源。"""
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    try:
        row = conn.execute(
            'SELECT definitions, examples, etymology_text FROM words '
            'WHERE word = ? ORDER BY id LIMIT 1', (word,)).fetchone()
    finally:
        conn.close()
    if not row:
        raise SystemExit('库里没有 %r' % word)
    defs, ex_raw, etym = row
    out = []
    try:
        arr = json.loads(defs) if defs else []
        for x in arr:
            t = x.get('text') if isinstance(x, dict) else x
            if isinstance(t, str) and t.strip():
                out.append(('def', t.strip()))
    except ValueError:
        pass
    try:
        arr = json.loads(ex_raw) if ex_raw else []
        for x in arr:
            t = x.get('text') if isinstance(x, dict) else x
            if isinstance(t, str) and t.strip():
                out.append(('example', t.strip()))
    except ValueError:
        pass
    if etym and etym.strip():
        out.append(('etymology', etym.strip()))
    return out


def seq_and_concurrent(items, tag):
    import threading
    print('\n=== §1 串行 vs 并发（%s，%d 条）===' % (tag, len(items)))
    # 先热一次，排除冷启动（冷启动 40 s 会污染所有结论）
    s, b, dt = post_json(BASE + '/api/translate', {'text': items[0][1]})
    print('   热身 1 条: %.1f s  source=%s' % (dt, b.get('source')))

    t0 = time.time()
    seq = []
    for kind, text in items:
        s, b, dt = post_json(BASE + '/api/translate', {'text': text})
        seq.append((kind, dt, b.get('source')))
    seq_total = time.time() - t0
    print('   串行 %d 条总耗时: %.1f s' % (len(items), seq_total))
    for kind, dt, src in seq:
        print('     %-10s %6.1f s  %s' % (kind, dt, src))

    t0 = time.time()
    conc = {}
    lock = threading.Lock()

    def one(i, kind, text):
        s, b, dt = post_json(BASE + '/api/translate', {'text': text})
        with lock:
            conc[i] = (kind, dt, b.get('source'))

    ths = [threading.Thread(target=one, args=(i, k, t))
           for i, (k, t) in enumerate(items)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    conc_total = time.time() - t0
    print('   并发 %d 条总耗时: %.1f s  （串行 %.1f s，加速 %.2fx）'
          % (len(items), conc_total, seq_total, seq_total / conc_total if conc_total else 0))

    call_sum = sum(1 for v in conc.values()) + sum(1 for v in seq)
    print('   模型调用总数: 串行 %d 次 + 并发 %d 次 = %d 次'
          % (len(seq), len(conc), call_sum))
    return seq_total, conc_total


def ollama_parallel():
    print('\n=== §2 Ollama 并行度 ===')
    for k in ('OLLAMA_NUM_PARALLEL', 'OLLAMA_MAX_LOADED_MODELS'):
        print('   %-26s = %s' % (k, os.environ.get(k, '(未设置，默认 1/1 或按显存自动)')))
    try:
        ps = get_json(OLLAMA + '/api/ps')
        models = ps.get('models') or []
        if not models:
            print('   /api/ps: 当前没有已加载模型')
        for m in models:
            print('   /api/ps: %s  size_vram=%.1f GB  expires=%s'
                  % (m.get('name'), (m.get('size_vram') or 0) / 1e9, m.get('expires_at')))
    except Exception as e:
        print('   /api/ps 失败: %r' % e)


BATCH_SYSTEM = ('你是一个专业的翻译助手。用户会给你一个 JSON 数组，每个元素是一条待翻译的英文。'
                '请返回一个 **同样长度的 JSON 数组**，第 i 个元素是第 i 条的简体中文翻译，'
                '顺序必须与输入完全一致，不要合并、不要拆分、不要省略任何一条。'
                '只返回 JSON 数组本身，不要解释。')


def batch_probe(items, model, mode):
    """量「一次调用翻 N 条」的忠实度：返回几条 / 顺序对不对。"""
    payload_items = [t for _, t in items]
    if mode == 'json':
        sys_p = BATCH_SYSTEM
        user_p = json.dumps(payload_items, ensure_ascii=False)
        fmt = 'json'
    else:
        sys_p = ('你是一个专业的翻译助手。下面有 %d 条英文，每条前面有编号。'
                 '请逐条翻译成中文，输出格式严格为「编号|||译文」，每条一行，不许省略。'
                 % len(payload_items))
        user_p = '\n'.join('%d|||%s' % (i + 1, t) for i, t in enumerate(payload_items))
        fmt = None

    body = {
        'model': model,
        'messages': [{'role': 'system', 'content': sys_p},
                     {'role': 'user', 'content': user_p}],
        'stream': False,
        'keep_alive': '30m',
        'options': {'temperature': 0.3, 'top_p': 0.8,
                    'num_predict': 2000 * max(1, len(payload_items) // 3)},
    }
    if fmt:
        body['format'] = fmt

    t0 = time.time()
    req = urllib.request.Request(OLLAMA + '/api/chat',
                                 data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    try:
        with _OPENER.open(req, timeout=600) as r:
            res = json.loads(r.read().decode('utf-8'))
    except Exception as e:
        return {'ok': False, 'err': repr(e), 'dt': time.time() - t0, 'n_in': len(payload_items)}
    dt = time.time() - t0
    answer = ((res.get('message') or {}).get('content') or '').strip()

    got = None
    if mode == 'json':
        try:
            parsed = json.loads(answer)
            if isinstance(parsed, list):
                got = [str(x) for x in parsed]
        except ValueError:
            got = None
    else:
        lines = [ln for ln in answer.splitlines() if ln.strip()]
        got = lines

    return {'ok': True, 'dt': dt, 'n_in': len(payload_items),
            'n_out': len(got) if got is not None else -1,
            'parsed': mode == 'json' and got is not None,
            'answer': answer, 'items': got}


def batch_measure(items, model):
    print('\n=== §3 一次调用翻 N 条：模型是否老实返回 N 条 ===')
    for mode in ('json', 'numbered'):
        r = batch_probe(items, model, mode)
        if not r.get('ok'):
            print('   [%s] 调用失败: %s' % (mode, r.get('err')))
            continue
        verdict = 'OK' if r['n_out'] == r['n_in'] else '**条数不符**'
        print('   [%-9s] %2d 条进 / %2d 条出  %6.1f s  %s%s'
              % (mode, r['n_in'], r['n_out'], r['dt'], verdict,
                 '' if mode != 'json' else ('  (JSON 解析%s)' % ('成功' if r['parsed'] else '失败'))))
        if r['n_out'] != r['n_in']:
            print('       原始输出前 300 字: %r' % r['answer'][:300])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--page', default='hood', help='用哪个词的页面做样本')
    ap.add_argument('--limit', type=int, default=0, help='只取前 N 条（0=全部）')
    ap.add_argument('--batch-only', action='store_true', help='只量 §3（§1 慢，会写 TM）')
    ap.add_argument('--skip-seq', action='store_true', help='跳过串行那一遍')
    args = ap.parse_args()

    items = page_texts(args.page)
    if args.limit:
        items = items[:args.limit]
    print('样本 %r：%d 条 → %s' % (args.page, len(items),
                                  ' / '.join('%s(%d)' % (k, sum(1 for a, _ in items if a == k))
                                             for k in dict.fromkeys(k for k, _ in items))))
    for i, (kind, text) in enumerate(items):
        print('   %d. [%s] %s' % (i + 1, kind, text[:70].replace('\n', ' ')))

    model = 'qwen2.5'
    try:
        tags = get_json(OLLAMA + '/api/tags')
        names = [m.get('name') for m in (tags.get('models') or [])]
        print('\nOllama 已装模型: %s' % ', '.join(names[:8]))
        for n in names:
            if n and n.split(':')[0] == 'qwen2.5':
                model = n
                break
    except Exception as e:
        print('\n取模型列表失败（%r），按默认 %s 试' % (e, model))

    ollama_parallel()
    if not args.batch_only:
        seq_and_concurrent(items[1:], args.page) if args.skip_seq else seq_and_concurrent(items, args.page)
    batch_measure(items, model)


if __name__ == '__main__':
    main()
