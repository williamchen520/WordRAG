"""check_frontend_word_gate.py —— 面板内容必须属于**当前词**（V11.129）

为什么要有这个守卫（不是"多写一个测试"）：
  五个面板（ECDICT / 美式读音 / 词网 / 搭配 / 共现）各自有一份
  `xxxMatchesWord` computed —— 注释写着「防旧词数据串台」，headless 也逐条测过
  它的取值（数据属于 go、当前词是 run 时必须为 false）。**但模板里一次都没用**。

  于是真实的观感缺陷一直存在：查询 run 之后、run 的响应回来之前，面板里还是
  go 的释义 / 音标 / 搭配，用户看到的是「run 的过去式是 go」这类假的屈折关系。
  取值正确的守卫不接到渲染上，等于没写 —— 这类缺陷运行期不报错、不白屏，
  测试全绿，只能靠静态比对钉住。

  为什么当初没接：最早的想法是把它当**存在性门**（`d.word` 为真才显示整块），
  那样 `available:false` 的降级响应不带内容就一起被藏掉，直接违反铁律 10
  （降级要如实说，不许留白）。本守卫治的是那个错误的接法：
    · 门只罩「内容 + 空态」；
    · `v-if="xxxError"` 留在门外**前方** —— 请求失败是当前请求的事实，
      不能跟旧数据一起被藏掉；而且 v-else-if 链要求它紧邻门外，夹进别的元素链就断。

判据（四件事必须同时成立，缺一个就是假绿）：
  ① 每个门 `<template v-else-if="xxxMatchesWord">` 在模板里**恰好 1 处**；
  ② 该面板所有内容/空态条件（`xxxEmptyReason` / `xxxHasContent` / `xxxFound` …）
     行号都落在门的 [开, 闭] 区间**之内** —— 只包一半是这里最常见的假绿；
  ③ `v-if="xxxError"` 在门外**且在其前方**，两者之间不夹任何元素（链不能断）；
  ④ 模块文件里确实把这个 computed 导出去了（模板里写着名字、模块没给 = 永远 false）。

反向自证（--selftest，默认跟着跑）：造三个变异体，判据必须各自变红 ——
  删掉门 / 把门挪到内容分支之后（只包一半）/ 把 error 挪到门后。

用法（仓库根目录）：退出码 0 = 通过；1 = 有问题。
    python tests/check_frontend_word_gate.py
    python tests/check_frontend_word_gate.py --only 2
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')
INDEX = os.path.join(FRONT, 'index.html')
JS_DIR = os.path.join(FRONT, 'js')

# (模块文件, 变量前缀, 门名, 必须被门罩住的条件关键字)
GROUPS = [
    ('ecdict-module.js', 'ecdict', 'ecdictMatchesWord',
     ['ecdictEmptyReason', 'ecdictHasContent', 'ecdictInflectedFrom']),
    ('uspron-module.js', 'usPron', 'usPronMatchesWord',
     ['usPronEmptyReason', 'usPronHasContent']),
    ('wordnet-module.js', 'wordnet', 'wordnetMatchesWord',
     ['wordnetEmptyReason', 'wordnetHasContent', 'wordnetTruncated']),
    ('collocation-module.js', 'colloc', 'collocMatchesWord',
     ['collocEmptyReason', 'collocFound', 'collocHasExamples', 'collocHidden']),
    ('collocation-module.js', 'cooc', 'coocMatchesWord',
     ['coocEmptyText', 'coocFound', 'coocHiddenText']),
]

PASS = [0]
FAIL = [0]


def say(msg=''):
    print(msg)


def ok(msg):
    PASS[0] += 1
    say('  OK    ' + msg)


def bad(msg):
    FAIL[0] += 1
    say('  FAIL  ' + msg)


# ---------------------------------------------------------------- 解析工具

COND_RE = re.compile(r'v-(?:else-)?if="([^"]*)"')
TAG_RE = re.compile(r'<template\b([^>]*)>|</template>')
COMMENT_RE = re.compile(r'<!--.*?-->', re.S)


def strip_comments(text):
    """把 HTML 注释换成等量换行：行号不变，注释里的字不再被当成元素。

    ★ 跨行注释必须整体剥掉。只按行首 `<!--` / 行尾 `-->` 判断，会把注释的
      中间行当成「门与 error 之间夹了一个元素」—— 自己写的说明注释把自己判红
      （2026-11-25 实测踩到）。
    """
    return COMMENT_RE.sub(lambda m: '\n' * m.group(0).count('\n'), text)


def template_spans(text):
    """按出现顺序配对 <template> … </template>，返回 [(开行, 闭行, 属性串)]。

    用栈而不是计数：模板里有嵌套 template（v-if 包 v-for 之类），
    单纯数开闭数量算不出区间。
    """
    spans = []
    stack = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in TAG_RE.finditer(line):
            if m.group(0) == '</template>':
                if stack:
                    oline, attrs = stack.pop()
                    spans.append((oline, lineno, attrs))
            else:
                stack.append((lineno, m.group(1)))
    return spans


def gate_span(text, gate):
    """找 `v-else-if="<gate>"` 的 template 区间，返回列表。"""
    out = []
    pat = re.compile(r'v-else-if="\s*' + re.escape(gate) + r'\s*"')
    for oline, cline, attrs in template_spans(text):
        if pat.search(attrs):
            out.append((oline, cline))
    return out


def cond_hits(text, prefix, needles):
    """找该面板的内容/空态条件，返回 [(行号, 表达式)]。

    只认 `v-if` / `v-else-if` 且表达式以**该面板前缀 + 大写字母**开头 ——
    否则 `cooc` 会把 `cooccurrence` 之外的东西也捞进来，`colloc` 也会串到 `cooc` 上。
    """
    head = re.compile(r'^' + re.escape(prefix) + r'[A-Z]')
    out = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in COND_RE.finditer(line):
            expr = m.group(1).strip()
            if not head.match(expr):
                continue
            if any(n in expr for n in needles):
                out.append((lineno, expr))
    return out


# ---------------------------------------------------------------- 判据

def audit(text, groups=GROUPS, js_dir=JS_DIR):
    """返回问题列表；空列表 = 全通过。纯函数，selftest 直接喂变异体。"""
    problems = []
    text = strip_comments(text)          # 行号不变，注释不参与「夹元素」判断
    lines = text.splitlines()

    for mod, prefix, gate, needles in groups:
        # ① 门恰好一处
        spans = gate_span(text, gate)
        if len(spans) != 1:
            problems.append('%s：模板里 <template v-else-if="%s"> 应恰好 1 处，实得 %d 处'
                            % (prefix, gate, len(spans)))
            continue
        oline, cline = spans[0]

        # ③ error 在门外前方，且中间不夹元素
        err_pat = re.compile(r'v-if="' + re.escape(prefix) + r'Error"')
        errs = [i for i, ln in enumerate(lines, 1) if err_pat.search(ln)]
        if len(errs) != 1:
            problems.append('%s：v-if="%sError" 应恰好 1 处，实得 %d 处'
                            % (prefix, prefix, len(errs)))
        else:
            eline = errs[0]
            if eline >= oline:
                problems.append('%s：error 分支（第 %d 行）不在门前（门在第 %d 行）'
                                % (prefix, eline, oline))
            # 门与 error 之间只允许空行和注释
            between = lines[eline:oline - 1]
            junk = []
            for k, ln in enumerate(between, start=eline + 1):
                s = ln.strip()
                if not s or s.startswith('<!--') or s.endswith('-->') or s.startswith('·'):
                    continue
                junk.append((k, s[:40]))
            if junk:
                problems.append('%s：门与 error 之间夹了元素（第 %d 行起），'
                                'v-else-if 链会断' % (prefix, junk[0][0]))

        # ② 内容/空态条件全在门内
        hits = cond_hits(text, prefix, needles)
        if not hits:
            problems.append('%s：一个内容条件都没找到（关键字 %s）—— 判据失效'
                            % (prefix, '/'.join(needles)))
        for lineno, expr in hits:
            if not (oline < lineno < cline):
                problems.append('%s：`%s`（第 %d 行）落在门外 [%d, %d]，换词瞬间照旧串台'
                                % (prefix, expr, lineno, oline, cline))

        # ④ 模块真的导出了这个 computed
        path = os.path.join(js_dir, mod)
        if not os.path.isfile(path):
            problems.append('%s：模块文件不存在 %s' % (prefix, mod))
            continue
        src = io_read(path)
        if not re.search(r'\b' + re.escape(gate) + r'\s*:\s*' + re.escape(gate) + r'\b', src):
            problems.append('%s：%s 里没有导出 `%s: %s`（模板写着名字，模块没给）'
                            % (prefix, mod, gate, gate))

    return problems


def io_read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


# ---------------------------------------------------------------- 自证

def selftest(text):
    """三个变异体必须各自变红。返回 (通过数, 失败数)。"""
    p_ok = p_bad = 0

    def expect_red(name, mutant, needle):
        nonlocal p_ok, p_bad
        probs = audit(mutant)
        if any(needle in p for p in probs):
            p_ok += 1
            say('  OK    自证：%s → 判红（%s）' % (name, [p for p in probs if needle in p][0][:70]))
        else:
            p_bad += 1
            say('  FAIL  自证：%s → 没变红（problems=%s）' % (name, probs[:2]))

    # A 删掉门上那个 template 开标签（门没了）
    m = text.replace('<template v-else-if="wordnetMatchesWord">\n', '', 1)
    expect_red('A 删掉词网的门', m, 'wordnet')

    # B 把搭配的门挪到内容分支之前 —— 门还在，但空态全在门外（只包住尾巴）
    marker = '<template v-else-if="collocMatchesWord">\n'
    assert marker in text, '自证 B 失效：锚点不存在'
    moved = text.replace(marker, '', 1)
    anchor = '<div v-else-if="collocFound" class="colloc-body">\n'
    assert anchor in text, '自证 B 失效：锚点不存在'
    moved = moved.replace(anchor, marker + anchor, 1)
    expect_red('B 搭配的门只包半个（内容分支前才开）', moved, 'collocEmptyReason')

    # C 把 ECDICT 的 error 分支挪到门后 —— 请求失败会被旧数据的门藏掉
    err_line = '<div v-if="ecdictError" class="ecdict-note ecdict-note-warn">{{ ecdictError }}</div>\n'
    assert err_line in text, '自证 C 失效：锚点不存在'
    gate_line = '<template v-else-if="ecdictMatchesWord">\n'
    shifted = text.replace(err_line, '', 1).replace(gate_line, gate_line + err_line, 1)
    expect_red('C 把 error 挪进门内', shifted, 'ecdict')

    return p_ok, p_bad


# ---------------------------------------------------------------- 主流程

SECTIONS = []


def sec(fn):
    SECTIONS.append(fn)
    return fn


@sec
def section_1():
    say('§1 门与 error 的位置关系（① ③）')
    text = io_read(INDEX)
    lines = text.splitlines()
    for mod, prefix, gate, needles in GROUPS:
        spans = gate_span(text, gate)
        if len(spans) != 1:
            bad('%s：门应恰好 1 处，实得 %d' % (gate, len(spans)))
            continue
        oline = spans[0][0]
        err_pat = re.compile(r'v-if="' + re.escape(prefix) + r'Error"')
        errs = [i for i, ln in enumerate(lines, 1) if err_pat.search(ln)]
        if len(errs) != 1:
            bad('%s：error 分支应恰好 1 处，实得 %d' % (prefix, len(errs)))
            continue
        if errs[0] >= oline:
            bad('%s：error（第 %d 行）不在门前（门在第 %d 行）' % (prefix, errs[0], oline))
        else:
            ok('%s：error 第 %d 行 → 门第 %d 行，顺序对' % (prefix, errs[0], oline))


@sec
def section_2():
    say('§2 内容与空态条件全部落在门内（②）')
    text = io_read(INDEX)
    for mod, prefix, gate, needles in GROUPS:
        spans = gate_span(text, gate)
        if len(spans) != 1:
            bad('%s：门定位失败，跳过' % gate)
            continue
        oline, cline = spans[0]
        hits = cond_hits(text, prefix, needles)
        if not hits:
            bad('%s：内容条件一个都没找到，判据失效' % prefix)
            continue
        outside = [(ln, e) for ln, e in hits if not (oline < ln < cline)]
        if outside:
            for ln, e in outside:
                bad('%s：`%s`（第 %d 行）在门外 [%d, %d]' % (prefix, e, ln, oline, cline))
        else:
            ok('%s：%d 个内容条件全在门内 [%d, %d]（%s）'
               % (prefix, len(hits), oline, cline, '、'.join(sorted({e for _, e in hits}))[:60]))


@sec
def section_3():
    say('§3 模块确实导出了这些 computed（④）')
    for mod, prefix, gate, needles in GROUPS:
        path = os.path.join(JS_DIR, mod)
        if not os.path.isfile(path):
            bad('%s：模块不存在 %s' % (prefix, mod))
            continue
        src = io_read(path)
        if re.search(r'\b' + re.escape(gate) + r'\s*:\s*' + re.escape(gate) + r'\b', src):
            ok('%s：%s 导出 %s' % (prefix, mod, gate))
        else:
            bad('%s：%s 没有导出 `%s: %s`' % (prefix, mod, gate, gate))


@sec
def section_4():
    say('§4 判据自证（变异体必须判红）')
    text = io_read(INDEX)
    probs = audit(text)
    if probs:
        for p in probs[:5]:
            bad('真实模板本身有问题：' + p)
        return
    ok('真实模板：4 类判据全过')
    p_ok, p_bad = selftest(text)
    PASS[0] += p_ok
    FAIL[0] += p_bad


def main(argv):
    only = None
    if '--only' in argv:
        raw = argv[argv.index('--only') + 1]
        only = set(int(x) for x in raw.split(',') if x.strip())
    say('前端「内容属于当前词」守卫（V11.129）  模板：%s' % os.path.relpath(INDEX, ROOT))
    for idx, fn in enumerate(SECTIONS, 1):
        if only and idx not in only:
            continue
        try:
            fn()
        except Exception as e:                     # 抛异常 = 这一节红，不中断其余
            FAIL[0] += 1
            say('  FAIL  §%d 抛异常：%s' % (idx, e))
    say('')
    say('=' * 74)
    say('%s  PASS %d  FAIL %d' % ('PASS' if FAIL[0] == 0 else 'FAIL', PASS[0], FAIL[0]))
    say('=' * 74)
    return 0 if FAIL[0] == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
