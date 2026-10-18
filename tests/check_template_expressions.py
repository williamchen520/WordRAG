#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""index.html 的 in-DOM 模板表达式守卫（V11.46）

为什么要有这个守卫：
前端是 **in-DOM 模板**（`createApp(...).mount('#app')`，模板就是 `#app` 的 innerHTML），
所以模板里**任何一个**表达式写坏，坏的不是那一个控件，而是**整份模板编译失败** ——
`App` 拿不到 render 函数，浏览器里就是一张**全白页面**。而这个故障对现有检查全隐形：

  · `/` 仍然是 200、HTML 仍然完整（curl 看不出区别）；
  · 后端探针全绿（V11.45 的共现路由照常返回 21 条边）；
  · 无头自查读的是**代码文本**，不编译模板；
  · 页面错误是**空的** —— Vue 只打一条 `[Vue warn]: Template compilation error`，
    不抛 `pageerror`，`appChildren=0 / appHTMLLen=0` 才是唯一痕迹。

真实事故：V11.27 提交 `85385b3` 在
    `:class="['cz-blank', { revealed: quizAnswered }"` 少了一个 `]`，
于是 **V11.27 → V11.45（19 个版本）在真实浏览器里一直是白屏**，
直到 2026-10-18 的真人验收才被发现。机器一条都没红。

本守卫用机械办法钉住这一族错误：把 `#app` 模板里每个表达式取出来，逐个查括号/引号配对。
「改坏」形状固定为三种（缺括号 / 多括号 / 引号未闭合），每一种都能被 §3 的自测证明抓得住。

用法：
    ./venv_rag/Scripts/python.exe tests/check_template_expressions.py

设计原则：
- 取模板用**配平的 div 深度**，不用「到文件末尾」或固定的行号（后者改一次就假绿）。
- 扫描函数**只有一份**，真模板与 §3 的人造样例共用它 —— 各写一份的话，
  改坏真模板那条时自测照样全绿，反向约束就失效了（见 AGENTS.md §6）。
- 阈值（表达式条数下界）是 2026-10-18 在 V11.46 上**量出来的**，不是拍的。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
MODULE = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'collocation-module.js')

PAIRS = {')': '(', ']': '[', '}': '{'}
CLOSE = {'(': ')', '[': ']', '{': '}'}
OPENS = set('([{')

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


# ---------------------------------------------------------------- 提取与扫描

def comment_spans(src):
    """`<!-- -->` 的区间（模板里大量注释会写 `:class="[...]"` 这类例子，必须排除）。"""
    out = []
    i = 0
    while True:
        a = src.find('<!--', i)
        if a < 0:
            return out
        b = src.find('-->', a + 4)
        if b < 0:
            out.append((a, len(src)))
            return out
        out.append((a, b + 3))
        i = b + 3


def blank_comments(src):
    """把注释内容换成空格，**长度不变** —— 这样偏移量与行号仍然对得上原文。"""
    chars = list(src)
    for a, b in comment_spans(src):
        for k in range(a, b):
            if chars[k] != '\n':
                chars[k] = ' '
    return ''.join(chars)


def template_span(src):
    """`<div id="app">` 到它**配平**的 `</div>` 之间；找不到返回 None。

    ⚠️ 不许用「到文件末尾」：文件末尾还有 ~550 行 `<script>`，那是代码不是模板。
    """
    m = re.search(r'<div\s+id="app"[^>]*>', src)
    if not m:
        return None
    start = m.end()
    spans = comment_spans(src)
    depth = 1
    pos = start
    while True:
        nxt = re.search(r'<div\b|</div\s*>', src[pos:])
        if not nxt:
            return None
        p = pos + nxt.start()
        inside = any(a <= p < b for a, b in spans)
        pos = pos + nxt.end()
        if inside:
            continue
        if nxt.group(0).startswith('</'):
            depth -= 1
            if depth == 0:
                return (start, p)
        else:
            depth += 1


def imbalance(exp):
    """返回 (ok, 原因)。**字符串字面量里面的括号不算**（`x ? ')' : '('` 是合法的）。"""
    st = []
    quote = None
    i = 0
    n = len(exp)
    while i < n:
        ch = exp[i]
        if quote:
            if ch == '\\':
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in '\'"`':
            quote = ch
            i += 1
            continue
        if ch in OPENS:
            st.append(ch)
            i += 1
            continue
        if ch in PAIRS:
            if not st:
                return False, '多了一个 %s' % ch
            if st[-1] != PAIRS[ch]:
                return False, '括号交叉：%s 里遇到 %s' % (st[-1], ch)
            st.pop()
            i += 1
            continue
        i += 1
    if quote:
        return False, '引号未闭合 %s' % quote
    if st:
        return False, '缺少 %s' % ''.join(CLOSE[c] for c in reversed(st))
    return True, ''


INTERP_RE = re.compile(r'\{\{(.*?)\}\}', re.S)
ATTR_RE = re.compile(
    r'\s((?:v-[a-zA-Z0-9:._\-]+|:[a-zA-Z][\w.\-]*|@[a-zA-Z][\w.\-]*))'
    r'=(?:"([^"]*)"|\'([^\']*)\')')


def scan(text):
    """扫一段模板文本，返回 (表达式条数, 坏表达式列表)。

    坏表达式 = (行号, 种类, 名字, 原因, 片段)。`line0` 由调用方给基准行。
    """
    clean = blank_comments(text)
    total = 0
    bad = []
    for m in INTERP_RE.finditer(clean):
        exp = m.group(1)
        if not exp.strip():
            continue
        total += 1
        ok, why = imbalance(exp)
        if not ok:
            bad.append((m.start(1), 'interp', '{{ }}', why, exp.strip()[:80]))
    for m in ATTR_RE.finditer(clean):
        name = m.group(1)
        val = m.group(2) if m.group(2) is not None else m.group(3)
        if not val or not any(c in val for c in '([{'):
            continue
        total += 1
        ok, why = imbalance(val)
        if not ok:
            bad.append((m.start(2) if m.group(2) is not None else m.start(3),
                        'attr', name, why, val.strip()[:80]))
    return total, bad


def line_of(src, off):
    return src.count('\n', 0, off) + 1


# ---------------------------------------------------------------- 主流程

def main():
    src = open(PAGE, encoding='utf-8').read()

    says('§1 取到的是「整个 #app 模板」，不是一个片段')
    span = template_span(src)
    check(span is not None, '§1 找不到 <div id="app"> 或它的配平 </div>')
    if span is None:
        report()
        return 1
    a, b = span
    tpl = src[a:b]
    print('模板区间 = 字符 %d..%d，长度 %d' % (a, b, len(tpl)))
    check(len(tpl) > 100000, '§1 模板只有 %d 字符，取短了' % len(tpl))
    for marker in ('search-input', 'cz-blank', 'cooc-edge', 'plan-panel', 'quiz-question'):
        check(marker in tpl, '§1 模板里没有 %s —— 说明取到的不是整份模板' % marker)
    check('<script' not in tpl, '§1 模板里出现了 <script>，取过了头（尾部脚本被算进模板）')
    # 反向：注释必须已经被排除在扫描之外，否则注释里的示例会把守卫逼红
    check('<!--' in tpl, '§1 模板里居然没有注释 —— 不该为真，注释是这一页的常态')
    check(blank_comments('<!-- :class="[a" -->x').strip() == 'x',
          '§1 注释屏蔽函数失效（注释里的坏表达式没被屏蔽）')

    says('§2 全量扫描：每个表达式括号与引号都配对')
    total, bad = scan(tpl)
    n_interp = len([m for m in INTERP_RE.finditer(blank_comments(tpl)) if m.group(1).strip()])
    print('插值 %d 条，带括号的属性表达式 %d 条，合计 %d 条' % (n_interp, total - n_interp, total))
    # 阈值 = 2026-10-18 在 V11.46 上量出来的实际条数（插值 357 / 合计 607）打底，
    # 只留很小余量 —— 它的作用只有一个：扫描**不许空转**。
    check(n_interp >= 340, '§2 插值只有 %d 条（实测 357），扫描大概率空转' % n_interp)
    check(total >= 580, '§2 表达式只有 %d 条（实测 607），扫描大概率空转' % total)
    for off, kind, name, why, frag in bad[:10]:
        print('  ✗ 行 %d  [%s %s]  %s  >>>%s<<<' % (line_of(src, a + off), kind, name, why, frag))
    check(len(bad) == 0, '§2 有 %d 处表达式括号/引号不配对（整站会白屏）' % len(bad))

    says('§3 内建自测：坏样本必须被抓，好样本必须不被抓（共用同一个 imbalance）')
    bad_samples = [
        ("['cz-blank', { revealed: quizAnswered }", '缺少 ]', 'V11.27 真实事故原样'),
        ('f(a, b))', '多了一个 )', '多一个右括号'),
        ('(a, b in list', '缺少 )', '漏一个右括号'),
        ("x ? 'a : 'b'", '引号未闭合', '单引号没闭合'),
        ('[a, b}', '括号交叉：[ 里遇到 }', '括号交叉'),
    ]
    caught = 0
    for exp, want, note in bad_samples:
        ok, why = imbalance(exp)
        if (not ok) and want in why:
            caught += 1
        else:
            print('  MISS 坏样本没抓到/原因不对：%r -> ok=%s why=%r（期望含 %r，%s）'
                  % (exp, ok, why, want, note))
    check(caught == len(bad_samples), '§3 坏样本只抓到 %d/%d' % (caught, len(bad_samples)))

    good_samples = [
        ("['cz-blank', { revealed: quizAnswered }]", '修复后的原样'),
        ("x ? ')' : '('", '括号在字符串里，不算'),
        ('(p, i) in currentQuestion().parts', 'v-for 的别名'),
        ('a[i[j]]', '嵌套下标'),
        ('{ a: [1, 2], b: { c: 3 } }', '对象字面量'),
        ('m["}"]', '字符串里是右括号'),
    ]
    clean_n = 0
    for exp, note in good_samples:
        ok, why = imbalance(exp)
        if ok:
            clean_n += 1
        else:
            print('  FALSE-ALARM 好样本被误杀：%r -> %r（%s）' % (exp, why, note))
    check(clean_n == len(good_samples), '§3 好样本误杀 %d/%d' % (len(good_samples) - clean_n, len(good_samples)))

    says('§4 历史缺陷不回潮：那一行必须**带着 ]** 存在')
    good_line = ':class="[\'cz-blank\', { revealed: quizAnswered }]"'
    bad_line = ':class="[\'cz-blank\', { revealed: quizAnswered }"'
    check(src.count(good_line) == 1,
          '§4 修复后的 cz-blank 表达式不唯一/不存在（应恰好 1 处）—— 别用「删掉这段」来糊弄')
    # 反向约束：坏串必须**已经不在**文件里。这一条防的是「只改文案不改括号」式的假修复。
    check(bad_line not in src, '§4 历史坏串又回来了：cz-blank 的 :class 少了 ]')
    print('文本层：带 ] 的表达式 %d 处，不带 ] 的 %d 处'
          % (src.count(good_line), src.count(bad_line)))

    says('§5 搭配语料名只能来自后端 meta（V11.46 修掉的第二处）')
    mod = open(MODULE, encoding='utf-8').read()
    check('collocCorpusLabel' in mod, '§5 collocation-module.js 里没有 collocCorpusLabel')
    check('collocStats.value.corpus' in mod, '§5 collocCorpusLabel 没有从 stats.corpus 取值')
    check('collocCorpusLabel: collocCorpusLabel' in mod, '§5 collocCorpusLabel 没有导出（模板看不见）')
    check(tpl.count('{{ collocCorpusLabel }}') >= 2, '§5 模板里 collocCorpusLabel 用得少于 2 处')
    check('Brown {{' not in tpl, '§5 模板里还在把语料名写死成「Brown」')
    print('语料名前端出现次数：collocCorpusLabel =', tpl.count('{{ collocCorpusLabel }}'))

    return report()


def report():
    print('\n' + '-' * 74)
    if FAIL:
        print('FAIL  %d 项通过，%d 项失败：' % (PASS[0], len(FAIL)))
        for m in FAIL:
            print('  · ' + m)
        return 1
    print('PASS  %d 项全部通过' % PASS[0])
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    sys.exit(main())
