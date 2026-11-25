# -*- coding: utf-8 -*-
"""AST 指纹：证明「重构只搬了位置，没改逻辑」。

为什么需要它：
    拆分 web_api.py 时，最怕的是"搬完看起来没事，三个月后在某个冷分支炸"。
    字符串断言（`'X' in src`）在这里没用；行数变化说明不了任何事；
    唯一能证明"逻辑没改"的，是把函数体规范化成 AST 再取哈希 —— 位置可以变，
    哈希不能变。

指纹的口径：
    ast.dump(函数节点, annotate_fields=True, include_attributes=False)
    不含行号、列号（include_attributes=False），所以换位置、改缩进、加空行都不影响；
    但改任何常量、运算符、调用参数，哈希立刻变。

跨模块按名字找：
    拆分后函数会从 web_api.py 搬到 query_graph.py / routes/*.py，所以核对时按
    **函数名**在全 web_service/ 里找，而不是按原文件路径。找到多处即判红 ——
    那意味着"同一件事长出第二份实现"，也就是 DEBT-004 的形态。

用法：
    python tools/ast_fingerprint.py --freeze   # 把当前 web_api.py 的顶层函数冻结为基线
    python tools/ast_fingerprint.py --check    # 核对（默认目标就是基线记录的模块集合）
    python tools/ast_fingerprint.py --check --allow-changed main   # 有意改动的函数显式放行
    python tools/ast_fingerprint.py --selftest
"""

import argparse
import ast
import hashlib
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
sys.path.insert(0, ROOT)

from web_service.console_io import make_console_safe  # noqa: E402

BASELINE = os.path.join(ROOT, 'architecture', 'ast_baseline.json')
SCAN_DIRS = ('web_service',)
TARGET = 'web_service/web_api.py'
# 这些名字在别处也有定义，但**必须**被冻结（按「文件::函数」核对）。
# `main` 是 400 行的启动装配：P2/P3 一定会动它，跳过等于把最该盯的留在盲区。
QUALIFIED = {'main'}


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def parse(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return ast.parse(fh.read(), filename=path)


def fingerprint(node):
    """函数节点的规范化哈希：不含行号列号，含全部语法结构。"""
    dumped = ast.dump(node, annotate_fields=True, include_attributes=False)
    return hashlib.sha256(dumped.encode('utf-8')).hexdigest()


def top_level_funcs(path):
    """→ {name: (sha256, 起始行, 结束行)}，只取模块顶层 def。"""
    out = {}
    for node in parse(path).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = (fingerprint(node), node.lineno, node.end_lineno)
    return out


def scan_definitions():
    """→ {name: [(relative_path, sha256, lineno), ...]}，扫全 web_service/。"""
    found = {}
    for base in SCAN_DIRS:
        for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, base)):
            dirnames[:] = [d for d in dirnames if d not in ('__pycache__', '.git')]
            for fn in sorted(filenames):
                if not fn.endswith('.py'):
                    continue
                full = os.path.join(dirpath, fn)
                try:
                    funcs = top_level_funcs(full)
                except SyntaxError as exc:
                    print('WARN  跳过无法解析的文件 %s：%s' % (rel(full), exc))
                    continue
                for name, (h, a, b) in funcs.items():
                    found.setdefault(name, []).append((rel(full), h, a))
    return found


def cmd_freeze():
    target = os.path.join(ROOT, TARGET)
    if not os.path.isfile(target):
        print('FAIL  找不到 %s' % TARGET)
        return 1
    funcs = top_level_funcs(target)

    # 通用名（main / setup / run）在多个模块里都存在，按名字跨模块核对必然误报。
    # 冻结时就跳过它们并明确列出 —— 不许等到核对时才"容忍重名"，
    # 那会把真正的"同一逻辑长两份"一起放过去。
    #
    # 例外是 QUALIFIED 里那几个：`web_api.main()` 是 400 行的启动装配，P2/P3
    # 一定会动它，跳过等于把最该盯的函数留在盲区。它们按「文件::函数」冻结，
    # 核对时只在这一个文件里找 —— 别处的同名函数不影响。
    found = scan_definitions()
    skipped = {}
    qualified = []
    for name in list(funcs):
        others = [p for p, _h, _a in found.get(name, []) if p != TARGET]
        if others:
            if name in QUALIFIED:
                funcs['%s::%s' % (TARGET, name)] = funcs.pop(name)
                qualified.append((name, others))
                continue
            skipped[name] = others
            del funcs[name]

    sample = sorted(funcs.items(), key=lambda kv: kv[1][1])
    data = {
        '_note': 'web_api.py 顶层函数的 AST 指纹基线。拆分期间每个函数必须哈希不变；'
                 '确需改逻辑时用 --allow-changed 显式放行，并在提交信息里写理由。'
                 '键里的 `文件::函数` 表示该名字在别处也有定义，只能按文件核对。'
                 '由 tools/ast_fingerprint.py --freeze 生成，不许手改。',
        'source': TARGET,
        'count': len(funcs),
        'skipped_ambiguous': skipped,
        'qualified': [{'name': n, 'also_in': w} for n, w in qualified],
        'functions': [{'name': n, 'sha256': h, 'lines': [a, b]} for n, (h, a, b) in sample],
    }
    with io.open(BASELINE, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print('已冻结 %d 个顶层函数 → %s' % (len(funcs), rel(BASELINE)))
    if qualified:
        print('按文件名冻结 %d 个通用名（别处也有同名定义）：' % len(qualified))
        for name, where in sorted(qualified):
            print('  %-16s %s::%s  也存在于 %s' % (name, TARGET, name, '、'.join(where)))
    if skipped:
        print('跳过 %d 个通用名（别处已有同名定义，按名字核对会误报）：' % len(skipped))
        for name, where in sorted(skipped.items()):
            print('  %-16s 也存在于 %s' % (name, '、'.join(where)))
    return 0


def cmd_check(allow):
    if not os.path.isfile(BASELINE):
        print('FAIL  缺少 %s；先跑 --freeze' % rel(BASELINE))
        return 1
    data = json.loads(io.open(BASELINE, encoding='utf-8').read())
    expected = {f['name']: f['sha256'] for f in data['functions']}
    found = scan_definitions()

    problems, moved, ok = [], [], 0
    for name, want in sorted(expected.items()):
        # `文件::函数` 的键：只在该文件里找同名定义（别处的同名字不算"两份实现"）
        if '::' in name:
            path_t, fn = name.split('::', 1)
            candidates = found.get(fn, [])
            at = [c for c in candidates if c[0] == path_t]
            hits = at or candidates      # 该文件里没有 → 可能整体搬走了，按剩下的判"移动"
            label = name
        else:
            hits = found.get(name, [])
            label = name
        if not hits:
            problems.append('%s：全仓库都找不到这个函数（被删了或改名了）' % label)
            continue
        if len(hits) > 1:
            where = '、'.join(h[0] for h in hits)
            problems.append('%s：出现 %d 份定义（%s）—— 同一逻辑不许长两份'
                            % (label, len(hits), where))
            continue
        path, got, _ = hits[0]
        if got != want:
            if label in allow or name in allow:
                print('  info  %s 指纹变了（已显式放行）：%s' % (label, path))
                continue
            problems.append('%s：指纹变了（%s）—— 逻辑被改过，或基线过期；'
                            '确认是有意改动后用 --allow-changed %s' % (label, path, name))
            continue
        if path != data['source']:
            moved.append((label, path))
        ok += 1

    print('AST 指纹：基线 %d 个函数 / 哈希一致 %d 个 / 换了位置 %d 个'
          % (len(expected), ok, len(moved)))
    for name, path in moved:
        print('  info  %s 已迁至 %s（逻辑未变）' % (name, path))
    if problems:
        print('')
        for p in problems:
            print('  FAIL  ' + p)
        return 1
    print('OK  全部函数 AST 指纹一致；搬位置不算改逻辑，改逻辑才算')
    return 0


def cmd_selftest():
    """四条：同样的源码哈希稳定；改常量哈希变；改运算符哈希变；换位置哈希不变。"""
    src_a = 'def f(x):\n    return x + 1\n'
    src_b = 'def f(x):\n    return x + 1\n'          # 同内容
    src_c = 'def f(x):\n    return x + 2\n'          # 改常量
    src_d = 'def f(x):\n    return x - 1\n'          # 改运算符
    src_e = '\n\n# 前面多两行\ndef f(x):\n\n    return x + 1\n'   # 换位置+空行

    def h(s):
        return fingerprint(ast.parse(s).body[0])

    cases = [
        ('同源码哈希稳定', h(src_a) == h(src_b), True),
        ('改常量哈希变', h(src_a) != h(src_c), True),
        ('改运算符哈希变', h(src_a) != h(src_d), True),
        ('换位置/加空行哈希不变', h(src_a) == h(src_e), True),
    ]
    bad = 0
    for label, got, want in cases:
        ok = got == want
        print('  %-22s %s' % (label, 'OK' if ok else 'FAIL'))
        if not ok:
            bad += 1
    print('自证：%d 条样本，%d 条不符预期' % (len(cases), bad))
    return 0 if bad == 0 else 2


def main():
    ap = argparse.ArgumentParser(description='AST 指纹：证明重构只搬位置、没改逻辑')
    ap.add_argument('--freeze', action='store_true', help='冻结当前基线')
    ap.add_argument('--check', action='store_true', help='核对指纹')
    ap.add_argument('--allow-changed', nargs='*', default=[], help='允许逻辑变更的函数名')
    ap.add_argument('--selftest', action='store_true', help='验证判定逻辑本身')
    args = ap.parse_args()

    if args.selftest:
        return cmd_selftest()
    if args.freeze:
        return cmd_freeze()
    return cmd_check(set(args.allow_changed))


if __name__ == '__main__':
    make_console_safe()
    sys.exit(main())
