"""measure_ctx_surface.py —— 量出 ctx（事实上的上帝对象）的真实表面

用途：回答「模块之间到底耦合到什么程度」。纯静态分析（读源码正则），
      不需要 Vue/浏览器，秒级可复现。

口径（写全，避免数字打架）：
  - 「读」= 模块源码里出现的 `ctx.<name>` 标识符，按 (文件, 名字) 去重；
    `ctx` 本身出现在注释里也算 —— 因此这是**上限**（偏保守，不会少算依赖）。
  - 「提供」= 该文件 `return {` 顶层键，加上 app.js 里给 ctx 赋值的键（var ctx = { ... }）。
  - 「跨模块依赖」= A 读的名字，由**另一个**模块提供。
    这才是「我依赖你，但你不知道」的那部分 —— 也是契约测试该钉住的部分。
  - 只统计 frontend/vue_latest/js/ 下的 17 个文件；不含 tests/、tools/。

用法（仓库根目录）：
    ./venv_rag/Scripts/python.exe tests/measure_ctx_surface.py
"""
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')

READ_RE = re.compile(r'\bctx\.([A-Za-z_$][A-Za-z0-9_$]*)')
# app.js 里 var ctx = { ... }; 与各模块 return { ... };
CTX_LITERAL_RE = re.compile(r'var ctx = \{', re.M)
RETURN_KEYS_RE = re.compile(r'^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*:\s*', re.M)


def read_file(p):
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def top_level_keys(block):
    """从 `{ ... }` 块文本里取顶层键（缩进 8 空格一层 = 顶层，够用）。"""
    return set(RETURN_KEYS_RE.findall(block))


def extract_ctx_literal(src):
    """取 app.js 里 var ctx = { ... } 的顶层键（按大括号配平截断）。"""
    m = CTX_LITERAL_RE.search(src)
    if not m:
        return set()
    i = src.index('{', m.start())
    depth = 0
    for j in range(i, len(src)):
        if src[j] == '{':
            depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0:
                return top_level_keys(src[i:j + 1])
    return set()


def extract_last_return(src):
    """取最后一个顶层 `return {` ... `};` 的键（模块工厂的导出面）。"""
    idx = src.rfind('return {')
    if idx < 0:
        return set()
    i = src.index('{', idx)
    depth = 0
    for j in range(i, len(src)):
        if src[j] == '{':
            depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0:
                return top_level_keys(src[i:j + 1])
    return set()


def main():
    files = sorted(f for f in os.listdir(JS) if f.endswith('.js'))
    srcs = {f: read_file(os.path.join(JS, f)) for f in files}

    reads = defaultdict(set)      # file -> names read from ctx
    provides = defaultdict(set)   # file -> names provided onto ctx
    for f in files:
        reads[f] = set(READ_RE.findall(srcs[f]))
        if f == 'app.js':
            provides[f] = extract_ctx_literal(srcs[f]) | extract_last_return(srcs[f])
        else:
            provides[f] = extract_last_return(srcs[f])

    owner = {}
    for f, names in provides.items():
        for n in names:
            owner.setdefault(n, set()).add(f)

    all_read = set().union(*reads.values()) if reads else set()
    all_provided = set().union(*provides.values()) if provides else set()

    cross = defaultdict(set)   # file -> names read that belong to OTHER modules
    for f, names in reads.items():
        for n in names:
            others = owner.get(n, set()) - {f}
            if others:
                cross[f].add(n)

    print('=== ctx 表面（静态口径，含注释，属上限） ===')
    print('  被读取的不同名字总数      : %d' % len(all_read))
    print('  被提供的不同名字总数      : %d' % len(all_provided))
    print('  读了但无人提供（悬空读）  : %d' % len(all_read - all_provided))
    if all_read - all_provided:
        print('      %s' % ', '.join(sorted(all_read - all_provided)))
    print()
    print('=== 跨模块依赖（读别人的导出） ===')
    pairs = 0
    for f in sorted(cross, key=lambda k: -len(cross[k])):
        if cross[f]:
            pairs += len(cross[f])
            print('  %-26s %2d 个: %s' % (f, len(cross[f]), ', '.join(sorted(cross[f]))))
    print('  --- 合计 %d 个跨模块依赖点，涉及 %d 个消费模块' %
          (pairs, len([f for f in cross if cross[f]])))
    print()

    # 关键切分：依赖 app.js 的核心 ref（hub） vs 依赖**另一个模块**的导出（真正的隐式契约）
    core, peer = defaultdict(set), defaultdict(set)
    for f, names in cross.items():
        for n in names:
            (core if 'app.js' in owner.get(n, set()) else peer)[f].add(n)
    print('=== 依赖方向切分（这才是「耦合有多深」的关键） ===')
    print('  A) 读 app.js 的核心 ref/方法（hub 依赖）  : %d 个点 / %d 个模块' %
          (sum(len(v) for v in core.values()), len([f for f in core if core[f]])))
    print('  B) 读**另一个模块**的导出（模块↔模块）    : %d 个点 / %d 个模块' %
          (sum(len(v) for v in peer.values()), len([f for f in peer if peer[f]])))
    print()
    print('  ---- B) 模块↔模块 的全部依赖点（= 缺契约的那部分） ----')
    for f in sorted(peer, key=lambda k: -len(peer[k])):
        if peer[f]:
            items = []
            for n in sorted(peer[f]):
                prov = '/'.join(sorted(owner.get(n, set())))
                items.append('%s<-%s' % (n, prov))
            print('  %-24s %s' % (f, ', '.join(items)))
    print()
    print('=== 谁被跨模块依赖最多（= 事实上的公共 API） ===')
    dep_count = defaultdict(int)
    for f, names in cross.items():
        for n in names:
            dep_count[n] += 1
    for n, c in sorted(dep_count.items(), key=lambda kv: (-kv[1], kv[0]))[:20]:
        prov = '/'.join(sorted(owner.get(n, [])))
        print('  %-24s 被 %d 个模块依赖   （提供者: %s）' % (n, c, prov or 'app.js 内联'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
