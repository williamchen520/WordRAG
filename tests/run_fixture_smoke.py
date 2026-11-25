# -*- coding: utf-8 -*-
"""拿夹具库把接口**真跑一遍**，把响应冻成基线，重构前后逐条比对。

## 它补的是哪个洞

`docs/REFACTOR-WEBAPI-PLAN.md` 第五节那张表列了四种护栏各自证明什么，最后一句话是：
**「本机没有 data/，起不了服务，任何 handler 的行为都没有运行时覆盖」**。
P1（把 6 个可变全局收口）恰好是唯一一个「AST 指纹帮不上忙」的阶段 ——
函数体必须改，指纹必然变。于是那时唯一的判据是"逐点复核"，也就是靠眼睛。

这个脚本把那条空缺补上：`unified_db/vocabulary.db` 换成 100 多行的夹具库，
用 Flask 的 `test_client` 打 25 条不依赖模型/网络的接口，响应规范化后算哈希。
P1 实施后重跑，**任何一条哈希变了就是行为变了** —— 那 92 处变量替换终于有了读数。

## 三条纪律（都是被踩出来的）

1. **非空才算覆盖**。每条用例都写 `require`：`metadata.entries` 至少 3 条、
   `prosody.reason` 必须是 `ok`…… 接口返回 `{"available": false}` 也能拼出一个
   稳定哈希，但那是"全绿的空"。读到空就说明夹具或代码有一边坏了，必须红。
2. **稳定才算仪器**。每个用例跑两遍，哈希不一致就退出码 4 ——
   不稳定的是接口本身（时间戳、随机种子、计数器），不能拿它当基线。
   例外字段得**显式列进** `ignore`（`query_time` / `server_time` / 计数器……），
   而且列进来这件事会出现在 diff 里，不是悄悄放过。
3. **基线只由 --freeze 写**。平时跑就是比对；`--freeze` 是"我知道行为变了，重新冻结"，
   diff 里那份 JSON 就是变更清单。

## 用法

    python tests/run_fixture_smoke.py --data .tmp_fixture/data            # 比对基线
    python tests/run_fixture_smoke.py --data .tmp_fixture/data --freeze   # 重新冻结
    python tests/run_fixture_smoke.py --data .tmp_fixture/data --dump DIR # 响应原文落盘

退出码：0 一致 / 1 行为漂移 / 2 用例没跑起来（异常/非预期状态码）/ 3 覆盖要求未满足 / 4 不稳定
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(ROOT, 'tests', 'fixture_smoke_baseline.json')
DEFAULT_DATA = os.path.join(ROOT, '.tmp_fixture', 'data')

# 这些键**按名字**递归剔除（值由时钟/计数器决定，不是代码行为）。
# 名单是显式的：多加一个都会出现在 review 里，避免"顺手忽略掉真正的字段"。
IGNORE_KEYS = {
    'query_time',      # 每条接口自己报的耗时
    'server_time',     # /api/stats 的当前时间
    'elapsed_ms',      # /api/data-status 的对账耗时
    'uptime_s',        # /api/translate/stats 的进程运行秒数
    'since',           # 同上：进程启动时刻
    'log_file',        # 带日期
}

# /api/stats 的请求计数器：本次运行里每打一条接口它们都变，与代码行为无关。
STATS_COUNTERS = ('total_requests', 'search', 'word_detail', 'network',
                  'ai_ask', 'translate', 'errors')

# 环境差异（同一份代码在不同机器/解释器上必然不同）——只对 /api/sysinfo 生效。
ENV_KEYS = ('os', 'build', 'mem')

LAYOUT_BODY = {
    'nodes': [
        {'id': 'bank', 'type': 'word', 'depth': 0, 'is_center': True},
        {'id': 'deposit', 'type': 'derived', 'depth': 1},
        {'id': 'money', 'type': 'related', 'depth': 1},
        {'id': 'banker', 'type': 'derived', 'depth': 2},
    ],
    'edges': [
        {'source': 'bank', 'target': 'deposit'},
        {'source': 'bank', 'target': 'money'},
        {'source': 'bank', 'target': 'banker'},
    ],
    'layout_type': 'force',
}

# 每条用例：path/method/body + require（非空覆盖要求）
CASES = [
    dict(name='index', path='/', require={}),
    dict(name='stats', path='/api/stats', ignore=STATS_COUNTERS,
         require={'version': 'nonempty', 'architecture': 'nonempty'}),
    dict(name='sysinfo', ignore=ENV_KEYS,
         path='/api/sysinfo', require={'paths.data_root': 'nonempty'}),
    dict(name='data-status', path='/api/data-status',
         require={'data_root': 'nonempty', 'db_path': 'nonempty'}),
    dict(name='word_full', path='/api/word/bank',
         require={'metadata.entries': 'count>=3',
                  'metadata.sources': 'count>=3',
                  'relations_flat': 'count>=3',
                  'relations_by_source': 'count>=2',
                  'metadata.origin.direct_text': 'nonempty',
                  # V11.122：词源「涉及语言 + PIE 形式」条带（一档功能 ③）——
                  # 夹具 etymology_db 行带 language_chain/pie_roots，字段应非空。
                  'metadata.etymology_chain.languages': 'count>=2',
                  'metadata.etymology_chain.pie_forms': 'count>=1',
                  'metadata.definition_tags': 'count>=2',
                  'metadata.tag_stats.available': 'is:true'}),
    dict(name='word_metadata', path='/api/word/bank/metadata',
         require={'entries': 'count>=3', 'sources': 'count>=3',
                  'merged.definitions': 'count>=3', 'merged.pos_list': 'count>=1',
                  'etymology_chain.languages': 'count>=2',
                  'etymology_chain.pie_forms': 'count>=1'}),
    dict(name='word_relations', path='/api/word/bank/relations',
         require={'kaikki': 'count>=1', 'wordnet': 'count>=1'}),
    dict(name='word_network', path='/api/word/bank/network',
         require={'nodes': 'count>=2', 'edges': 'count>=1'}),
    dict(name='word_full_network', path='/api/word/bank/full_network',
         require={'nodes': 'count>=2'}),
    # V11.122：两词最短路径（一档功能 ②）—— bank→account 是 2 跳（bank→deposit→account），
    # 要验 reachable、path 长度、边带 relation_type 这条非空路径。
    dict(name='word_path', path='/api/word/bank/path/account',
         require={'reachable': 'is:true', 'path': 'count>=3', 'edges': 'count>=2'}),
    # V11.122：两词不可达（bank 与 zzz 无关系）—— 要验 reachable=false 而不是报错。
    dict(name='word_path_unreachable', path='/api/word/bank/path/zzzzzz',
         require={'reachable': 'is:false'}),
    dict(name='word_collocations', path='/api/word/bank/collocations',
         # V11.124 ⑤：`example_stats` 必须**真的扫过句子**、且至少有 1 条搭配
         # 拿到「同时含中心词与搭配词」的例句 —— 只断言键存在挡不住「恒为 0」。
         require={'left.content': 'count>=1', 'right.content': 'count>=1',
                  'prosody.reason': 'eq:ok',
                  'example_stats.sentences_scanned': 'count>=1',
                  'example_stats.items_with_examples': 'count>=1',
                  'example_stats.rule': 'nonempty'}),
    dict(name='word_cooccurrence', path='/api/word/bank/cooccurrence',
         require={'nodes': 'count>=2', 'edges': 'count>=1'}),
    dict(name='word_wordnet', path='/api/word/bank/wordnet',
         require={'senses': 'count>=2', 'stats.synsets': 'count>=2'}),
    dict(name='word_pron_us', path='/api/word/bank/pron-us',
         require={'ipa': 'nonempty', 'readings': 'count>=1'}),
    dict(name='word_reference', path='/api/word/bank/reference',
         require={'translation': 'count>=1', 'infl.as_lemma': 'count>=1'}),
    dict(name='search', path='/api/search?q=ban', require={'words': 'count>=1'}),
    dict(name='word_degree', path='/api/word/big',
         require={'metadata.degree_scale.chains': 'count>=1'}),
    # ⚠️ 只比**结构**不比坐标：`nx.spring_layout(seed=42)` 的注释写着"保证结果可复现"，
    # 实测跨进程**不可复现**（同一份输入，两个进程的坐标差 10~20 px；同进程内两次一致）。
    # 原因是节点迭代顺序依赖 str 哈希种子，而 `PYTHONHASHSEED` 每个进程不同。
    # 所以这条用例的读数是"4 个节点都算出了 x/y、字段结构没变"，不是"坐标没变"。
    dict(name='layout', method='POST', path='/api/layout', body=LAYOUT_BODY,
         shape_only=True, require={'positions': 'count>=4'}),
    dict(name='degree_scale_status', path='/api/degree-scale/status',
         require={'reason': 'eq:ok', 'scales': 'count>=1'}),
    dict(name='wordnet_status', path='/api/wordnet/status',
         require={'available': 'is:true'}),
    dict(name='pron_us_status', path='/api/pron-us/status',
         require={'available': 'is:true', 'entries': 'count>=1'}),
    # V11.126：易混词。夹具里 bank 的形近音近邻居是 bang/bunk/rank 三个（both 档），
    # there/their 是音同形距 2（只能进 phon 档）—— 两条读数分别钉住「分档」与「三档都在」。
    # ⚠️ 这里不写 `counts.form: eq:0`：`eq:` 是**字符串**比较（`0 == '0'` 恒假），
    #    别为了这一条去改通用判据。「there 的 form 档必须为空」由
    #    check_confusables.py §3.9 真判（那里能比 dict）。
    dict(name='word_confusables', path='/api/word/bank/confusables',
         require={'form_rule': 'nonempty', 'phon_rule': 'nonempty',
                  'groups': 'count>=3', 'counts.both': 'count>=1'}),
    dict(name='confusables_phon_only', path='/api/word/there/confusables',
         require={'counts.phon': 'count>=1', 'found': 'is:true'}),
    dict(name='confusables_status', path='/api/confusables/status',
         require={'available': 'is:true', 'indexed_words': 'count>=1',
                  'basis_labels': 'nonempty'}),
    dict(name='vocab_status', path='/api/vocab/status', require={}),
    dict(name='word_family_status', path='/api/word-family/status',
         require={'ready': 'is:true', 'stems': 'count>=1'}),
    dict(name='word_family', path='/api/word-family/bank',
         require={'data.members': 'count>=1', 'data.roots': 'count>=1'}),
    dict(name='word_family_roots', path='/api/word-family/bank/roots',
         require={'roots': 'count>=1'}),
    dict(name='ai_status', path='/api/ai/status', require={'mode': 'nonempty'}),
    dict(name='translate_stats', path='/api/translate/stats',
         require={'version': 'nonempty', 'order': 'nonempty'}),
    dict(name='translate_memory', path='/api/translate/memory', require={}),
    dict(name='feedback', path='/api/feedback', require={'message': 'nonempty'}),
]


# ── 规范化 ────────────────────────────────────────────────────────────────

def normalise(value, tokens: dict[str, str], drop: set[str]):
    """递归规范化：去易变键、抹掉本机绝对路径、浮点只留 3 位。

    抹路径是必须的：`/api/degree-scale/status` 会把 `data/degree_scale.db` 的
    **绝对路径**发下来 —— 不归一的话，换个目录跑就全红（"只在原作者机器上绿"）。
    """
    if isinstance(value, dict):
        return {k: normalise(v, tokens, drop)
                for k, v in sorted(value.items()) if k not in drop}
    if isinstance(value, list):
        return [normalise(v, tokens, drop) for v in value]
    if isinstance(value, float):
        return round(value, 3)
    if isinstance(value, str):
        for real, token in tokens.items():
            value = value.replace(real, token)
        return value
    return value


def shape_of(value):
    """把浮点值抹成占位符，只留结构（键、列表长度、整数、字符串）。

    给"跨进程不可复现"的用例用（目前只有 /api/layout）。**不抹整数** ——
    `node_count` / `edge_count` 这类是可比的读数，抹掉就等于不检查了。
    """
    if isinstance(value, dict):
        return {k: shape_of(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shape_of(v) for v in value]
    if isinstance(value, float):
        return '<float>'
    return value


def digest_of(value) -> str:
    blob = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()


# ── require 规则 ──────────────────────────────────────────────────────────

def _get(payload, dotted: str):
    cur = payload
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def check_require(payload, require: dict) -> list[str]:
    bad = []
    for path, rule in require.items():
        value = _get(payload, path)
        if rule == 'nonempty':
            ok = bool(value) if not isinstance(value, (list, dict)) else len(value) > 0
        elif rule.startswith('count>='):
            n = int(rule.split('>=', 1)[1])
            # 数字字段（`scales: 1`）与容器（`nodes: [...]`）都算「几个」：
            # 只认 len() 会把统计型接口误判成"覆盖不足"（第一版就是这么红的）。
            if isinstance(value, bool):
                size = -1
            elif isinstance(value, int):
                size = value
            elif isinstance(value, (list, dict, str)):
                size = len(value)
            else:
                size = -1
            ok = size >= n
        elif rule == 'is:true':
            ok = value is True
        elif rule == 'is:false':
            ok = value is False
        elif rule.startswith('eq:'):
            ok = value == rule[3:]
        else:
            raise SystemExit(f'未知 require 规则：{rule!r}')
        if not ok:
            shown = value if not isinstance(value, (list, dict)) else (
                f'{type(value).__name__}({len(value)})')
            bad.append(f'{path} 要求 {rule}，实际 {shown!r}')
    return bad


# ── 起应用 ────────────────────────────────────────────────────────────────

def _prepare(data_dir: str):
    """把环境指到夹具上再导入 `web_api`。

    必须在 import **之前**设环境变量：`web_api` 模块级就有一行
    `FEEDBACK_FILE = paths.log_dir()`，那是导入期算的。
    """
    data_dir = os.path.abspath(data_dir)
    user_dir = tempfile.mkdtemp(prefix='fixture_user_')
    os.environ['ETYMOLOGY_DATA_DIR'] = data_dir
    os.environ['ETYMOLOGY_USER_DIR'] = user_dir
    sys.path.insert(0, os.path.join(ROOT, 'web_service'))
    try:
        import web_api                                 # noqa: E402  (必须先设 env)
    except ImportError as exc:
        raise SystemExit(
            'FAIL 起不来：%s\n'
            '     这个脚本要 Flask / networkx / numpy ——\n'
            '     pip install -r requirements.txt' % exc)

    main_db = os.path.join(data_dir, 'unified_db', 'vocabulary.db')
    if not os.path.isfile(main_db):
        raise SystemExit(f'FAIL 夹具里没有主库：{main_db}\n'
                         '     先跑 python tests/make_fixture_db.py --out %s' % data_dir)
    web_api.DB_PATH = main_db
    # `main()` 里做的装配这里做一份最小版（本脚本不走 argparse）
    if getattr(web_api, 'WORD_FAMILY_AVAILABLE', False):
        web_api.wf_set_main_db(main_db)
        web_api.wf_set_family_db(os.path.join(data_dir, 'word_family.db'))
        web_api.wf_set_zipf_db(os.path.join(data_dir, 'wordfreq.db'))
    tokens = {data_dir: '<DATA>', user_dir: '<USER>', ROOT: '<ROOT>'}
    return web_api, tokens, user_dir


def _run_case(client, case, tokens) -> dict:
    kwargs = {}
    if case.get('body') is not None:
        kwargs['json'] = case['body']
    resp = client.open(case['path'], method=case.get('method', 'GET'), **kwargs)
    status = resp.status_code
    ctype = (resp.content_type or '')
    if 'json' in ctype:
        payload = resp.get_json()
    else:
        payload = {'_content_type': ctype, '_bytes': len(resp.get_data())}
    drop = set(IGNORE_KEYS) | set(case.get('ignore') or ())
    norm = normalise(payload, tokens, drop)
    if case.get('shape_only'):
        norm = shape_of(norm)
    return {'status': status, 'digest': digest_of(norm), 'norm': norm}


# ── 主流程 ────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(description='夹具接口冒烟（行为基线的护栏）')
    parser.add_argument('--data', default=DEFAULT_DATA, help='夹具目录')
    parser.add_argument('--freeze', action='store_true', help='把当前行为写成基线')
    parser.add_argument('--dump', help='把规范化后的响应落盘到该目录（排查漂移用）')
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    web_api, tokens, user_dir = _prepare(args.data)
    client = web_api.app.test_client()

    results: dict[str, dict] = {}
    unstable: list[str] = []
    broken: list[str] = []
    uncovered: list[str] = []

    for case in CASES:
        first = _run_case(client, case, tokens)
        second = _run_case(client, case, tokens)     # 第二遍：证明这读数可重复
        if first['digest'] != second['digest']:
            unstable.append(case['name'])
        if first['status'] != case.get('expect_status', 200):
            broken.append(f"{case['name']}：状态码 {first['status']}，期望 "
                          f"{case.get('expect_status', 200)}")
        bad = check_require(first['norm'], case.get('require') or {})
        if bad:
            uncovered.append(f"{case['name']}：" + '；'.join(bad))
        results[case['name']] = {'status': first['status'], 'digest': first['digest'],
                                 'require': len(case.get('require') or {}),
                                 'shape_only': bool(case.get('shape_only')),
                                 'norm': first['norm']}
        if args.dump:
            os.makedirs(args.dump, exist_ok=True)
            with open(os.path.join(args.dump, case['name'] + '.json'), 'w',
                      encoding='utf-8', newline='\n') as fh:
                json.dump(first['norm'], fh, ensure_ascii=False, indent=2, sort_keys=True)
                fh.write('\n')

    print(f'夹具冒烟：{len(CASES)} 条用例（每条跑两遍验稳定性）')
    n_req = sum(len(c.get('require') or {}) for c in CASES)
    print(f'  覆盖要求 {n_req} 项；非空覆盖 {n_req - sum(1 for u in uncovered)} 项')

    if unstable:
        print(f'\nFAIL 读数不稳定 {len(unstable)} 条（同一请求两次哈希不同）：')
        for name in unstable:
            print(f'  {name}')
        print('  不稳定的是接口本身或规范化不足 —— 先修仪器，别拿它当基线。')
        return 4
    if broken:
        print(f'\nFAIL 用例没跑起来 {len(broken)} 条：')
        for line in broken:
            print('  ' + line)
        return 2
    if uncovered:
        print(f'\nFAIL 覆盖不足 {len(uncovered)} 条（返回了，但里面没有该有的数据）：')
        for line in uncovered:
            print('  ' + line)
        print('  这多半是夹具缺行/缺 meta 闸门键 —— 不要靠放宽 require 让它变绿。')
        return 3

    if args.freeze:
        payload = {
            '_note': ('接口行为基线（夹具库）。由 tests/run_fixture_smoke.py --freeze 生成，'
                      '不要手改：改了就是"我以为行为是这样"。'
                      '含 digest 与状态码；diff 就是变更清单。'),
            'generated_by': 'tests/run_fixture_smoke.py --freeze',
            'case_count': len(CASES),
            'require_count': n_req,
            'cases': {name: {'status': r['status'], 'digest': r['digest'],
                             'shape_only': r['shape_only']}
                      for name, r in sorted(results.items())},
        }
        with open(BASELINE, 'w', encoding='utf-8', newline='\n') as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write('\n')
        print(f'\nOK 已冻结基线：{os.path.relpath(BASELINE, ROOT)}（{len(CASES)} 条）')
        return 0

    if not os.path.isfile(BASELINE):
        print(f'\nFAIL 还没有基线：{os.path.relpath(BASELINE, ROOT)}\n'
              '     先跑一次 --freeze（并要求自己看一遍那份 diff）。')
        return 1
    with open(BASELINE, encoding='utf-8') as fh:
        base = json.load(fh)

    drift = []
    known = base.get('cases', {})
    for case in CASES:
        name = case['name']
        if name not in known:
            drift.append(f'{name}：基线里没有这条用例（新增了用例？）')
            continue
        now = results[name]
        if now['status'] != known[name]['status']:
            drift.append(f'{name}：状态码 {known[name]["status"]} → {now["status"]}')
        elif now['digest'] != known[name]['digest']:
            drift.append(f'{name}：响应变了（digest {known[name]["digest"][:12]} → '
                         f'{now["digest"][:12]}）')
    for name in sorted(set(known) - {c['name'] for c in CASES}):
        drift.append(f'{name}：基线里有、这次没跑（用例被删了？）')

    if drift:
        print(f'\nFAIL 行为漂移 {len(drift)} 条：')
        for line in drift:
            print('  ' + line)
        print('\n排查：加 --dump DIR 把这次响应落盘，再和上一次的对比。')
        print('如果漂移是**有意**的（新增字段/修 bug），跑 --freeze 重新冻结 —— '
              '那份 diff 就是变更清单。')
        return 1

    print(f'\nOK 行为与基线一致：{len(CASES)} 条用例 / {n_req} 项非空覆盖，'
          '两次读数相同')
    shutil.rmtree(user_dir, ignore_errors=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
