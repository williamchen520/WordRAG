"""measure_ctx_surface.py —— 量出 ctx（事实上的上帝对象）的真实表面

用途：回答「模块之间到底耦合到什么程度」。纯静态分析（读源码 + 词法去注释），
      不需要 Vue/浏览器，秒级可复现。

口径（写全，避免数字打架）：
  - **先做词法去噪**：把 // 与 /* */ 注释替换成空格（保留行结构、不碰字符串）。
    不去噪就会把注释里的 `ctx.xxx` 当成依赖 —— 实测 app.js:1259 的注释真被算过一次。
  - 「读」= 去噪后源码里出现的 `ctx.<name>`，按 (文件, 名字) 去重。字符串里的 `ctx.`
    仍会被算（上限口径，宁可多算不少算）。
  - 「提供」= 该文件 `return {` 顶层键（模块导出面）；app.js 另加 `var ctx = { ... }` 的键。
  - 「跨模块依赖」= A 读的名字由**另一个**模块提供。这才是「我依赖你，但你不知道」
    的那部分，也是契约测试该钉住的部分。
  - 「悬空读」= 读了但没有任何文件提供。**正常应为空**；非空说明有同名局部变量遮蔽
    （真实事故：ai-module.js 里 `var ctx = initAudioContext()`）或名字拼错。
  - 只统计 frontend/vue_latest/js/ 下的文件；不含 tests/、tools/。

用法（仓库根目录）：
    ./venv_rag/Scripts/python.exe tests/measure_ctx_surface.py            # 打印报告
    ./venv_rag/Scripts/python.exe tests/measure_ctx_surface.py --freeze   # 另存契约快照
"""
import json
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js')
SNAPSHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ctx_peer_contract.json')

READ_RE = re.compile(r'\bctx\.([A-Za-z_$][A-Za-z0-9_$]*)')
CTX_LITERAL_RE = re.compile(r'var ctx = \{', re.M)
RETURN_KEYS_RE = re.compile(r'^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*:\s*', re.M)


def strip_noise(src):
    """把注释换成空格。字符串内容原样保留（含里面的 ctx.）。"""
    out = []
    i, n = 0, len(src)
    state = 'code'
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ''
        if state == 'code':
            if c == '/' and nxt == '/':
                state = 'line'; out.append('  '); i += 2; continue
            if c == '/' and nxt == '*':
                state = 'block'; out.append('  '); i += 2; continue
            if c in ('"', "'", '`'):
                state = c; out.append(c); i += 1; continue
            out.append(c); i += 1; continue
        if state == 'line':
            if c == '\n':
                state = 'code'; out.append(c); i += 1; continue
            out.append(' '); i += 1; continue
        if state == 'block':
            if c == '*' and nxt == '/':
                state = 'code'; out.append('  '); i += 2; continue
            out.append('\n' if c == '\n' else ' '); i += 1; continue
        # 字符串状态
        if c == '\\':
            out.append(c); out.append(nxt); i += 2; continue
        if c == state:
            state = 'code'
        out.append(c); i += 1
    return ''.join(out)


def read_file(p):
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def top_level_keys(block):
    return set(RETURN_KEYS_RE.findall(block))


def _brace_block(src, start):
    """从 start（'{' 的位置）配平到对应 '}'，返回块文本。"""
    depth = 0
    for j in range(start, len(src)):
        if src[j] == '{':
            depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0:
                return src[start:j + 1]
    return ''


def extract_ctx_literal(src):
    """取 app.js 里 var ctx = { ... } 的顶层键。"""
    m = CTX_LITERAL_RE.search(src)
    if not m:
        return set()
    return top_level_keys(_brace_block(src, src.index('{', m.start())))


def last_return_block(src):
    """取最后一个顶层 `return {` ... `}` 的**块文本**（模块工厂的导出面）。"""
    idx = src.rfind('return {')
    if idx < 0:
        return ''
    return _brace_block(src, src.index('{', idx))


def extract_last_return(src):
    """取最后一个顶层 `return {` ... `};` 的键（模块工厂的导出面）。"""
    return top_level_keys(last_return_block(src))


# V11.97：接线三连 —— 建出来 / 合进 ctx / 摊进 setup 的 return。
# 真实事故：`etymologyTreeModule` 三步只做了前两步，模块逻辑全对、ctx 上也有键，
# 可模板只看 setup 的 return —— 界面上**什么都没发生**，并且不报错、不白屏。
# 这是比「没接进 ctx」更静默的一种失效，必须能被静态看出来。
CREATE_RE = re.compile(r'var\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*window\.create[A-Za-z0-9_$]*Module\s*\(\s*ctx\s*\)')
MERGE_RE = re.compile(
    r'for\s*\(\s*var\s+[A-Za-z_$][A-Za-z0-9_$]*\s+in\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\)\s*\{\s*ctx\[')
SPREAD_RE = re.compile(r'\.\.\.([A-Za-z_$][A-Za-z0-9_$]*)\s*,')


def wiring():
    """app.js 里每个模块工厂的接线状态：建了没 / 进 ctx 没 / 进 return 没。"""
    src = strip_noise(read_file(os.path.join(JS, 'app.js')))
    created, seen = [], set()
    for nm in CREATE_RE.findall(src):
        if nm not in seen:
            seen.add(nm)
            created.append(nm)
    merged = set(MERGE_RE.findall(src))
    spread = set(SPREAD_RE.findall(last_return_block(src)))
    return {
        'created': created,
        'merged': sorted(merged & set(created)),
        'spread': sorted(spread & set(created)),
        'not_merged': [n for n in created if n not in merged],
        'not_spread': [n for n in created if n in merged and n not in spread],
    }


def analyze():
    """返回结构化结果：reads / provides / owner / peer / dangling。"""
    files = sorted(f for f in os.listdir(JS) if f.endswith('.js'))
    srcs = {f: strip_noise(read_file(os.path.join(JS, f))) for f in files}

    reads = {f: set(READ_RE.findall(srcs[f])) for f in files}
    provides = {}
    for f in files:
        keys = extract_last_return(srcs[f])
        if f == 'app.js':
            keys = keys | extract_ctx_literal(srcs[f])
        provides[f] = keys

    owner = defaultdict(set)
    for f, names in provides.items():
        for nm in names:
            owner[nm].add(f)

    peer = {}          # consumer -> {name: "module/module"}（只算**另一个模块**，不含 app.js）
    hub = {}           # consumer -> {name: owner}（提供方含 app.js 的核心 ref/方法）
    for f, names in reads.items():
        pd, hd = {}, {}
        for nm in names:
            others = owner.get(nm, set()) - {f}
            if not others:
                continue
            mods = sorted(others - {'app.js'})
            if mods:
                pd[nm] = '/'.join(mods)
            if 'app.js' in others:
                hd[nm] = 'app.js'
        peer[f] = pd
        hub[f] = hd

    provided_all = set().union(*provides.values()) if provides else set()
    read_all = set().union(*reads.values()) if reads else set()
    dangling = sorted(read_all - provided_all)
    return {
        'files': files,
        'reads': reads,
        'provides': provides,
        'peer': peer,
        'hub': hub,
        'dangling': dangling,
        'read_total': len(read_all),
        'provided_total': len(provided_all),
    }


def main():
    res = analyze()
    files = res['files']
    peer = res['peer']

    print('=== ctx 表面（静态口径；已去注释；字符串里的 ctx. 仍计入，属上限） ===')
    print('  被读取的不同名字总数      : %d' % res['read_total'])
    print('  被提供的不同名字总数      : %d' % res['provided_total'])
    print('  悬空读（读了但无人提供）  : %d %s' % (
        len(res['dangling']), ('→ ' + ', '.join(res['dangling'])) if res['dangling'] else '✓'))
    print()
    print('=== 依赖方向切分 ===')
    print('  A) 读 app.js 的核心 ref/方法（hub 依赖）  : %d 个点 / %d 个模块' % (
        sum(len(res['hub'][f]) for f in files), len([f for f in files if res['hub'][f]])))
    print('  B) 读**另一个模块**的导出（模块↔模块）    : %d 个点 / %d 个模块' % (
        sum(len(peer[f]) for f in files), len([f for f in files if peer[f]])))
    print()
    print('  ---- B) 模块↔模块 的全部依赖点（= 契约快照的内容） ----')
    for f in sorted(peer, key=lambda k: (-len(peer[k]), k)):
        if peer[f]:
            items = ['%s<-%s' % (nm, peer[f][nm]) for nm in sorted(peer[f])]
            print('  %-24s %s' % (f, ', '.join(items)))
    print()
    print('=== 谁被跨模块依赖最多（= 事实上的公共 API） ===')
    cnt = defaultdict(int)
    for f, d in peer.items():
        for nm in d:
            cnt[nm] += 1
    for nm, c in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:15]:
        print('  %-24s 被 %d 个模块依赖  （提供者: %s）' % (nm, c, res['provides'] and
              '/'.join(sorted(owner_of(res, nm)))))

    if '--freeze' in sys.argv:
        snap = {
            'generated_by': 'tests/measure_ctx_surface.py --freeze',
            'note': '模块↔模块依赖快照。给 tests/check_ctx_contract.py 做漂移检测：'
                    '提供方改名/删除 → 必须变红；依赖面变化 → 需人工复核后重新 --freeze。',
            'peer_deps': {f: dict(sorted(d.items())) for f, d in sorted(peer.items()) if d},
            'hub_baseline': sum(len(res['hub'][f]) for f in files),
            'dangling_must_be_empty': True,
        }
        with open(SNAPSHOT, 'w', encoding='utf-8', newline='\n') as fh:
            json.dump(snap, fh, ensure_ascii=False, indent=2, sort_keys=False)
            fh.write('\n')
        print('\n已写出 %s（%d 个消费模块 / %d 个依赖点）' %
              (os.path.relpath(SNAPSHOT, ROOT),
               len(snap['peer_deps']), sum(len(v) for v in snap['peer_deps'].values())))
    return 0


def owner_of(res, name):
    return [f for f, keys in res['provides'].items() if name in keys]


if __name__ == '__main__':
    sys.exit(main())
