# -*- coding: utf-8 -*-
"""AST 指纹：证明「重构只搬了位置，没改逻辑」。

为什么需要它：
    拆分 web_api.py 时，最怕的是"搬完看起来没事，三个月后在某个冷分支炸"。
    字符串断言（`'X' in src`）在这里没用；行数变化说明不了任何事；
    唯一能证明"逻辑没改"的，是把函数体规范化成 AST 再取哈希 —— 位置可以变，
    哈希不能变。

指纹的口径（**两个哈希，不是一个**）：
    full = ast.dump(函数节点, annotate_fields=True, include_attributes=False)
    不含行号、列号（include_attributes=False），所以换位置、改缩进、加空行都不影响；
    但改任何常量、运算符、调用参数，哈希立刻变。

    body = 同一个 dump，但先把 decorator_list 清空。

为什么必须分两个（P3 实测出来的，不是设计洁癖）：
    `ast.dump` **包含 decorator_list**。而 P3 要把 `@app.route('/api/x')` 改成
    `@bp.route('/api/x')` —— 32 个 handler 的 full 哈希会全部变，可函数体一个字都
    没动。只用 full 哈希，P3 就只能给 32 个函数开 --allow-changed，那等于对这 32 个
    函数**关掉**逻辑变更检测，纯搬运的证明反而没了。
    所以：**body 哈希判逻辑**（必须一致），**装饰器变更单独报 info**（它改的是接线，
    由 `tests/check_route_table.py` 的 41 条契约负责）。两边各管一件事，不重叠也不留空。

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
import copy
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

# 整体搬家、而且**没法按名字在别处找**的那几个（P4）。
#
# 普通的搬运靠「旧基线里有、web_api.py 里没有 → 去全仓库找唯一位置」就够了。
# `main` 不行：`def main` 在 launcher.py / word_family.py 里也有，按名字找必然多份，
# 于是冻结时会掉进「找不到唯一位置」而被**悄悄删掉** —— 414 行的启动装配就此失去
# 保护，而输出只会说"已冻结 N 个函数"，看不出少了什么。
# 所以这里写明它现在住哪：锚点键也一起改过去，避免键说 web_api、代码在别处的别扭。
#
# ⚠️ 只在**目标文件里确实没有同名定义**时才生效（见 cmd_freeze 的 `key in funcs` 早退）：
#    哪天有人在 web_api.py 里补一个 3 行的 `def main()` 空壳，这里不会把锚点搬过去，
#    而是照样冻在空壳上 —— 那种情况由 `tests/check_warmup.py` §8.14 判红。
RELOCATED = {
    'web_service/web_api.py::main': 'web_service/server_main.py::main',
}


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def parse(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return ast.parse(fh.read(), filename=path)


def fingerprint(node):
    """函数节点的规范化哈希：不含行号列号，含全部语法结构（含装饰器）。"""
    dumped = ast.dump(node, annotate_fields=True, include_attributes=False)
    return hashlib.sha256(dumped.encode('utf-8')).hexdigest()


def body_fingerprint(node):
    """只算**函数体**的哈希：把 decorator_list 清空后再 dump。

    P3 把 `@app.route` 换成 `@bp.route` 时，只有这个哈希该保持不变。
    清空而不是"忽略差异"，是为了让判据仍然是一个纯函数：同一段源码永远同一个值。
    """
    clone = copy.deepcopy(node)
    clone.decorator_list = []
    dumped = ast.dump(clone, annotate_fields=True, include_attributes=False)
    return hashlib.sha256(dumped.encode('utf-8')).hexdigest()


def top_level_funcs(path):
    """→ {name: (full_sha, body_sha, 起始行, 结束行)}，只取模块顶层 def。"""
    out = {}
    for node in parse(path).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = (fingerprint(node), body_fingerprint(node),
                              node.lineno, node.end_lineno)
    return out


def scan_definitions():
    """→ {name: [(relative_path, full_sha, body_sha, lineno), ...]}，扫全 web_service/。"""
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
                for name, (h, bh, a, b) in funcs.items():
                    found.setdefault(name, []).append((rel(full), h, bh, a))
    return found


def _parse_accept(items):
    """`--accept 名字:理由` → {名字: 理由}。没写理由的一律拒收。"""
    out = {}
    for raw in items or []:
        # 键本身可能带 `::`（`文件::函数`），所以冒号要从 `::` 之后开始找，
        # 否则 `web_api.py::main:理由` 会被切成 `web_service/web_api.py` —— 名字没了。
        base = raw.find('::')
        at = raw.find(':', base + 2 if base >= 0 else 0)
        name = raw[:at].strip() if at >= 0 else raw.strip()
        reason = raw[at + 1:].strip() if at >= 0 else ''
        sep = at >= 0
        if not sep or not name or not reason:
            raise SystemExit('--accept 要写成「名字:理由」（缺理由的放行等于没放行）：%r' % raw)
        out[name] = reason
    return out


def cmd_freeze(accept=None):
    accept = accept or {}
    target = os.path.join(ROOT, TARGET)
    if not os.path.isfile(target):
        print('FAIL  找不到 %s' % TARGET)
        return 1
    funcs = top_level_funcs(target)
    found = scan_definitions()

    # ---- 继承旧基线里「已经搬走」的那些函数
    #
    # 只扫 web_api.py 是不够的：P2 把 11 个 query 函数搬进 query_graph.py 后，
    # 旧基线仍按名字核对它们（这正是它该做的事）。若 freeze 只取 web_api.py，
    # 重新冻结一次就把这 11 个锚点**悄悄删掉**了 —— 覆盖范围缩水，而输出只会
    # 说"已冻结 51 个"，看不出少了什么。
    #
    # 所以：旧基线里有、而 web_api.py 里没有的条目，去全仓库找它现在住在哪，
    # **原样继承旧哈希**（不重算 —— 重算等于在冻结时默认接受逻辑改动，
    # 那这条门禁就自己把自己废了）。找不到或找到多份 → 留给 --check 判红。
    carried, lost = [], []
    old_by_key = {}
    old = {'functions': []}          # 没有基线时也要有定义：accept 段要读它的 accepted_changes
    if os.path.isfile(BASELINE):
        try:
            old = json.loads(io.open(BASELINE, encoding='utf-8').read())
        except (ValueError, KeyError):
            old = {'functions': []}
        for rec in old.get('functions', []):
            old_by_key[rec['name']] = rec
            key = rec['name']
            if key in funcs:
                continue
            # 键名可能整体改到新文件（RELOCATED，见文件头的说明）：连键一起搬。
            # 值必须是**完整的新键**（`文件::函数`）；只写路径会让 `'::' in new_key`
            # 为假，于是退化成「按名字全仓库找」—— `def main` 有三份，被判成
            # "找不到唯一位置"直接删掉，而输出只会在角落提一句。
            new_key = RELOCATED.get(key, key)
            if new_key in funcs:                # 新键已有同名定义（不该发生）→ 留给判红
                lost.append(key)
                continue
            bare = new_key.split('::')[-1]
            if '::' in new_key:
                hits = [h for h in found.get(bare, []) if h[0] == new_key.split('::')[0]]
            else:
                hits = found.get(bare, [])
            if len(hits) != 1:
                lost.append(key)
                continue
            path, cur_full, cur_body, line = hits[0]
            ln = rec.get('lines') or [line, line]
            funcs[new_key] = (rec['sha256'], rec.get('body_sha256') or cur_body, ln[0], ln[1])
            carried.append((new_key, path))

    # 通用名（main / setup / run）在多个模块里都存在，按名字跨模块核对必然误报。
    # 冻结时就跳过它们并明确列出 —— 不许等到核对时才"容忍重名"，
    # 那会把真正的"同一逻辑长两份"一起放过去。
    #
    # 例外是 QUALIFIED 里那几个：`web_api.main()` 是 400 行的启动装配，P2/P3
    # 一定会动它，跳过等于把最该盯的函数留在盲区。它们按「文件::函数」冻结，
    # 核对时只在这一个文件里找 —— 别处的同名函数不影响。
    skipped = {}
    qualified = []
    carried_keys = {k for k, _p in carried}
    for name in list(funcs):
        # 继承来的锚点：它本来就住在别处（web_api.py 里没有同名定义），
        # 所以"别处也有同名"不是歧义，正是它搬过去的结果。别再删一次。
        if name in carried_keys or '::' in name:
            continue
        others = [p for p, _h, _b, _a in found.get(name, []) if p != TARGET]
        if others:
            if name in QUALIFIED:
                funcs['%s::%s' % (TARGET, name)] = funcs.pop(name)
                qualified.append((name, others))
                continue
            skipped[name] = others
            del funcs[name]

    # ---- 有意改动：名字必须在基线里，且新旧哈希确实不同；理由写进基线留痕
    #
    # 为什么不用 --allow-changed 每次跑都带上：那等于把那个函数的逻辑检测**永久关掉**，
    # 而它恰恰是最该盯的（P3 改的就是 main 的 3 行）。这里改成「冻结时把新哈希写进去，
    # 并记下理由」—— 之后任何人对它的再改动仍然会判红，审计线索留在 JSON 里。
    accepted = []
    for name, reason in accept.items():
        key = name if name in funcs else None
        if key is None:
            cand = [k for k in funcs if k.split('::')[-1] == name]
            key = cand[0] if len(cand) == 1 else None
        if key is None:
            raise SystemExit('--accept 的名字 %r 不在本次冻结的 %d 个函数里' % (name, len(funcs)))
        new_sha, new_body = funcs[key][0], funcs[key][1]
        old_rec = old_by_key.get(key)
        if old_rec is not None and old_rec['sha256'] == new_sha:
            print('WARN  --accept %r：哈希其实没变，理由白写了' % name)
        accepted.append({
            'name': key,
            'reason': reason,
            'sha256_before': (old_rec or {}).get('sha256'),
            'body_sha256_before': (old_rec or {}).get('body_sha256'),
        })

    sample = sorted(funcs.items(), key=lambda kv: kv[1][3])
    data = {
        '_note': 'web_api.py 顶层函数的 AST 指纹基线。拆分期间每个函数必须哈希不变；'
                 '确需改逻辑时用 --allow-changed 显式放行，并在提交信息里写理由。'
                 '键里的 `文件::函数` 表示该名字在别处也有定义，只能按文件核对。'
                 '**两个哈希**：sha256 = 含装饰器的整体（装饰器变了会变）；'
                 'body_sha256 = 清空 decorator_list 后（只有函数体变了才变）。'
                 '核对以 body_sha256 为准，装饰器变更单独报 info —— 理由见工具头。'
                 '由 tools/ast_fingerprint.py --freeze 生成，不许手改。',
        'source': TARGET,
        'count': len(funcs),
        'skipped_ambiguous': skipped,
        'qualified': [{'name': n, 'also_in': w} for n, w in qualified],
        'functions': [{'name': n, 'sha256': h, 'body_sha256': bh, 'lines': [a, b]}
                      for n, (h, bh, a, b) in sample],
        'accepted_changes': list(old.get('accepted_changes') or []) + accepted,
    }
    with io.open(BASELINE, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print('已冻结 %d 个顶层函数 → %s' % (len(funcs), rel(BASELINE)))
    if carried:
        print('继承 %d 个已迁走的锚点（不在 web_api.py，仍要核对）：' % len(carried))
        for name, path in sorted(carried):
            print('  %-16s 现居于 %s' % (name, path))
    if accepted:
        print('有意改动 %d 个（已写进基线，之后再改仍会判红）：' % len(accepted))
        for a in accepted:
            print('  %-16s %s' % (a['name'], a['reason']))
    if lost:
        print('⚠️  %d 个旧锚点找不到唯一位置（已从基线移除，请人工确认）：%s'
              % (len(lost), '、'.join(sorted(lost))))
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
    expected = {f['name']: f for f in data['functions']}
    found = scan_definitions()
    if any('body_sha256' not in f for f in data['functions']):
        print('WARN  基线是旧格式（只有 sha256）—— 装饰器变更会被当成逻辑变更。'
              '先跑 --freeze 重新冻结。')

    problems, moved, rewired, ok = [], [], [], 0
    for name, rec in sorted(expected.items()):
        want = rec['sha256']
        want_body = rec.get('body_sha256')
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
        path, got, got_body, _ = hits[0]

        # 判据一：函数体（不含装饰器）。这条不一致 = 逻辑被改过，没有任何解释空间。
        body_bad = (want_body is not None and got_body != want_body)
        if body_bad:
            if label in allow or name in allow:
                print('  info  %s 函数体变了（已显式放行）：%s' % (label, path))
                continue
            problems.append('%s：**函数体**变了（%s）—— 逻辑被改过，或基线过期；'
                            '确认是有意改动后用 --allow-changed %s' % (label, path, name))
            continue
        # 判据二：整体（含装饰器）。只有装饰器不同 → 接线变更，由路由契约负责。
        if got != want:
            rewired.append((label, path))
        if path != data['source']:
            moved.append((label, path))
        ok += 1

    print('AST 指纹：基线 %d 个函数 / 函数体一致 %d 个 / 换了位置 %d 个 / 只改接线 %d 个'
          % (len(expected), ok, len(moved), len(rewired)))
    for name, path in rewired:
        print('  info  %s 装饰器变了、函数体没变（%s）—— 接线由路由契约判' % (name, path))
    for name, path in moved:
        print('  info  %s 已迁至 %s（逻辑未变）' % (name, path))
    if problems:
        print('')
        for p in problems:
            print('  FAIL  ' + p)
        return 1
    print('OK  全部函数**函数体**指纹一致；搬位置／换装饰器不算改逻辑，改逻辑才算')
    return 0


def cmd_selftest():
    """验证判定本身：函数体变了要红，位置/装饰器变了要绿。"""
    src_a = 'def f(x):\n    return x + 1\n'
    src_b = 'def f(x):\n    return x + 1\n'          # 同内容
    src_c = 'def f(x):\n    return x + 2\n'          # 改常量
    src_d = 'def f(x):\n    return x - 1\n'          # 改运算符
    src_e = '\n\n# 前面多两行\ndef f(x):\n\n    return x + 1\n'   # 换位置+空行
    # P3 的真实形变：@app.route → @bp.route，函数体一字不动
    src_f = "@app.route('/api/x')\ndef f(x):\n    return x + 1\n"
    src_g = "@bp.route('/api/x')\ndef f(x):\n    return x + 1\n"
    # 反例：装饰器没变、函数体变了（不能因为"有装饰器"就放过函数体）
    src_h = "@app.route('/api/x')\ndef f(x):\n    return x + 2\n"

    def both(s):
        node = ast.parse(s).body[-1]
        return fingerprint(node), body_fingerprint(node)

    fa, fb = both(src_a), both(src_b)
    fc, fd = both(src_c), both(src_d)
    fe = both(src_e)
    ff, fg, fh = both(src_f), both(src_g), both(src_h)

    cases = [
        ('同源码两个哈希都稳定', fa == fb, True),
        ('改常量 → 两个哈希都变', (fa[0] != fc[0]) and (fa[1] != fc[1]), True),
        ('改运算符 → 两个哈希都变', (fa[0] != fd[0]) and (fa[1] != fd[1]), True),
        ('换位置/加空行 → 两个都不变', (fa[0] == fe[0]) and (fa[1] == fe[1]), True),
        ('换装饰器 → full 变', ff[0] != fg[0], True),
        ('换装饰器 → body 不变', ff[1] == fg[1], True),
        ('装饰器在、函数体变 → body 变', ff[1] != fh[1], True),
    ]
    bad = 0
    for label, got, want in cases:
        ok = got == want
        print('  %-28s %s' % (label, 'OK' if ok else 'FAIL'))
        if not ok:
            bad += 1
    print('自证：%d 条样本，%d 条不符预期' % (len(cases), bad))
    return 0 if bad == 0 else 2


def main():
    ap = argparse.ArgumentParser(description='AST 指纹：证明重构只搬位置、没改逻辑')
    ap.add_argument('--freeze', action='store_true', help='冻结当前基线')
    ap.add_argument('--accept', action='append', nargs='*', default=[],
                    help='冻结时接受有意改动，格式「名字:理由」（理由会写进基线）；'
                         '可重复传，也可一次跟多个值。以前是纯 nargs="*" —— 传两次时'
                         'argparse 会用后一次覆盖前一次，第一条理由静默丢失、哈希却被'
                         '洗白，等于造出一条没有审计记录的改动')
    ap.add_argument('--check', action='store_true', help='核对指纹')
    ap.add_argument('--allow-changed', nargs='*', default=[], help='允许逻辑变更的函数名')
    ap.add_argument('--selftest', action='store_true', help='验证判定逻辑本身')
    args = ap.parse_args()

    if args.selftest:
        return cmd_selftest()
    if args.freeze:
        # action='append' + nargs='*' → [[a, b], [c]]，先摊平再解析
        return cmd_freeze(_parse_accept([x for group in args.accept for x in group]))
    return cmd_check(set(args.allow_changed))


if __name__ == '__main__':
    make_console_safe()
    sys.exit(main())
