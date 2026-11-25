# -*- coding: utf-8 -*-
"""HTTP 路由契约守卫：Flask 的 url_map 是事实，codegraph 的抽取是另一份实现。

为什么需要第二份实现：
    architecture/codegraph.json 的路由表来自 AST 正则抽取，它可能抽错、也可能漏抽。
    Flask 自己的 url_map 是运行期真值，两者独立。互校通过，才说明"41 处声明 /
    39 个唯一路径"这个数字不是抽取器的幻觉。

为什么还需要冻结一份契约（route_contract.json）：
    codegraph 会被重新生成 —— 重构时两边都变，互校就变成自己跟自己比。
    所以核对"重构没改坏 HTTP 契约"必须有一个不动的参照物：拆分前 --freeze 一次，
    拆分后必须零差异。这与"golden sample"是同一件事：先固定答案，再动代码。

不比较 endpoint 名：
    blueprint 拆分会让 endpoint 从 `api_word_full` 变成 `word.api_word_full`。
    仓库里 url_for( 的使用为 0 处（前端走字面量 URL），所以改名是允许的；
    但改名会以 info 形式打印出来，方便确认没有意外接错蓝图。

用法：
    python tests/check_route_table.py             # 校验（缺 flask 时 SKIP，不算通过）
    python tests/check_route_table.py --freeze    # 重新冻结契约
    python tests/check_route_table.py --selftest  # 造违规，必须变红
"""

import argparse
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
SERVICE = os.path.join(ROOT, 'web_service')
sys.path.insert(0, ROOT)

from web_service.console_io import make_console_safe  # noqa: E402

CONTRACT = os.path.join(_HERE, 'route_contract.json')
GRAPH = os.path.join(ROOT, 'architecture', 'codegraph.json')

SKIP_METHODS = frozenset(['HEAD', 'OPTIONS'])


def read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def load_json(path):
    if not os.path.isfile(path):
        return None
    try:
        return json.loads(read(path))
    except ValueError as exc:
        print('FAIL  无法解析 %s：%s' % (os.path.relpath(path, ROOT), exc))
        return None


def import_app():
    """→ (app, 错误信息)。缺依赖时返回 (None, 'no-flask')，其余异常照实返回。"""
    if SERVICE not in sys.path:
        sys.path.insert(0, SERVICE)
    cwd = os.getcwd()
    try:
        os.chdir(SERVICE)          # web_api 用的是扁平 import（from console_io import ...）
        import web_api             # noqa: F401
        return web_api.app, None
    except ImportError as exc:
        if 'flask' in str(exc).lower():
            return None, 'no-flask'
        return None, str(exc)
    except Exception as exc:       # noqa: BLE001  导入期任何异常都要如实报，不许吞
        return None, '%s: %s' % (type(exc).__name__, exc)
    finally:
        os.chdir(cwd)


def live_routes(app):
    """→ {(rule, (method, ...)), ...}，剔除 static 与自动补的 HEAD/OPTIONS。"""
    out = {}
    for r in app.url_map.iter_rules():
        if r.endpoint == 'static':
            continue
        methods = tuple(sorted(set(r.methods) - SKIP_METHODS))
        out[(r.rule, methods)] = r.endpoint
    return out


def frozen_routes(contract):
    out = {}
    for item in contract.get('rules', []):
        out[(item['rule'], tuple(sorted(item['methods'])))] = item.get('endpoint', '')
    return out


def diff(expected, actual):
    """→ (missing, extra, endpoint_changed)。纯函数，selftest 直接喂它。"""
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    changed = sorted(k for k in set(expected) & set(actual)
                     if expected[k] != actual[k])
    return missing, extra, changed


def fmt(key):
    rule, methods = key
    return '%-42s %s' % (rule, '/'.join(methods) or '-')


# P3：这 5 个蓝图是从 web_api.py 拆出去的。它们的 endpoint 现在带前缀
# （`word.api_word_full`），但**函数名不许变** —— 仓库里还有
# `inspect.getsource(web_api.api_translate)` 这类按老名字取的调用点。
# 没有这条断言，"web_api 末尾忘了 globals().update(...)" 只会让 3 个守卫
# 从"判逻辑"变成"AttributeError"，而那种崩很容易被改成 try/except 放过去。
P3_BLUEPRINTS = ('word', 'graph', 'translate', 'ai', 'app')


def check_handler_exports(app, mod, names=P3_BLUEPRINTS):
    """→ 问题列表。endpoint 可以带前缀，但 `web_api.<函数名>` 必须还是同一个对象。"""
    problems = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint == 'static':
            continue
        if rule.endpoint.split('.')[0] not in names:
            continue
        fn_name = rule.endpoint.split('.')[-1]
        if not hasattr(mod, fn_name):
            problems.append('handler 名字取不到：%s（%s 搬到蓝图后，web_api 里没有这个名字）'
                            % (fn_name, rule.rule))
            continue
        if getattr(mod, fn_name) is not app.view_functions[rule.endpoint]:
            problems.append('handler 不是同一个对象：web_api.%s 与 %s'
                            % (fn_name, rule.endpoint))
    return problems


def cmd_freeze(app):
    routes = live_routes(app)
    rows = [{'rule': k[0], 'methods': list(k[1]), 'endpoint': v}
            for k, v in sorted(routes.items(), key=lambda kv: (kv[0][0], kv[0][1]))]
    data = {
        '_note': 'HTTP 路由契约（冻结基线）。由 tests/check_route_table.py --freeze 生成，'
                 '取自 Flask app.url_map —— 不是手抄。重构期间必须零差异；'
                 '确需变更时有意识地重冻结，diff 就是变更清单。',
        'count': len(rows),
        'rules': rows,
    }
    with io.open(CONTRACT, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print('已冻结 %d 条路由 → %s' % (len(rows), os.path.relpath(CONTRACT, ROOT)))
    return 0


def cross_check_codegraph(actual):
    """url_map 与 codegraph.json 互校。返回问题列表。"""
    graph = load_json(GRAPH)
    if graph is None:
        return []
    seen = set()
    for r in graph.get('routes', []):
        methods = tuple(sorted(set(r.get('methods') or ['GET'])))
        seen.add((r['path'], methods))
    out = []
    for key in sorted(seen - set(actual)):
        out.append('codegraph 有、Flask 里没有：' + fmt(key))
    for key in sorted(set(actual) - seen):
        out.append('Flask 有、codegraph 漏抽：' + fmt(key))
    return out


def cmd_selftest():
    """三条违规 + 一条合规，全部必须按预期判。"""
    base = {('/api/a', ('GET',)): 'a', ('/api/b', ('POST',)): 'b'}
    cases = [
        ('合规：完全相同', base, dict(base), False),
        ('少一条路由', base, {('/api/a', ('GET',)): 'a'}, True),
        ('多一条路由', base, dict(base, **{'/api/c': ('GET',)}), True),
        ('方法变了', base, {('/api/a', ('GET',)): 'a', ('/api/b', ('PUT',)): 'b'}, True),
        ('endpoint 改名（拆分允许）', base, {('/api/a', ('GET',)): 'x.a', ('/api/b', ('POST',)): 'x.b'}, False),
    ]
    bad = 0
    for label, exp, act, want_red in cases:
        missing, extra, changed = diff(exp, act)
        is_red = bool(missing or extra)
        ok = is_red == want_red
        print('  %-26s %s' % (label, 'OK' if ok else 'FAIL'))
        if not ok:
            bad += 1
        if label.startswith('endpoint') and not changed:
            print('      endpoint 改名应被记录为 info，但没记录下来')
            bad += 1
    print('自证：%d 条样本，%d 条不符预期' % (len(cases), bad))
    return 0 if bad == 0 else 2


def main():
    ap = argparse.ArgumentParser(description='HTTP 路由契约守卫')
    ap.add_argument('--freeze', action='store_true', help='用当前 url_map 重新冻结契约')
    ap.add_argument('--selftest', action='store_true', help='造违规样本，验证判定会红')
    args = ap.parse_args()

    if args.selftest:
        return cmd_selftest()

    app, err = import_app()
    if err == 'no-flask':
        print('SKIP  路由契约本次未验证：环境里没有 flask（pip install -r requirements.txt）')
        return 0
    if err:
        print('FAIL  无法导入 web_api：%s' % err)
        return 1

    if args.freeze:
        return cmd_freeze(app)

    contract = load_json(CONTRACT)
    if contract is None:
        print('FAIL  缺少 %s；先跑 --freeze' % os.path.relpath(CONTRACT, ROOT))
        return 1

    expected = frozen_routes(contract)
    actual = live_routes(app)
    missing, extra, changed = diff(expected, actual)

    print('路由契约：冻结 %d 条 / 实际 %d 条' % (len(expected), len(actual)))
    problems = []
    for key in missing:
        problems.append('契约有、实际没有（路由丢了）：' + fmt(key))
    for key in extra:
        problems.append('实际有、契约没有（新增未冻结）：' + fmt(key))
    problems.extend(cross_check_codegraph(actual))
    try:
        import web_api as _w
        problems.extend(check_handler_exports(app, _w))
    except ImportError as exc:                    # 没 flask 时上面已经 return 了
        problems.append('无法核对 handler 名字：%s' % exc)
    for key in changed:
        print('  info  endpoint 改名：%s  %s → %s' % (fmt(key), expected[key], actual[key]))

    if problems:
        print('')
        for p in problems:
            print('  FAIL  ' + p)
        return 1

    print('OK  %d 条路由与冻结契约零差异；与 codegraph 互校一致' % len(actual))
    return 0


if __name__ == '__main__':
    make_console_safe()
    sys.exit(main())
