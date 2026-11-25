#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""受控翻译第 ② 层守卫：释义模板（V11.64）

守卫要防的**四种**事故（都不是「跑一遍看看对不对」能发现的）：

 1. **死配置**（V11.61 的教训）：规则写进表里但真实数据一条都匹配不上 ——
    看起来「有 43 条规则」，实际生效的只有 20 条。§2 全库扫一遍，
    **每条规则必须至少命中一次**，一条不中就是红。
 2. **自由文本被误伤**：把 `a kind of tree` 当成模板译成「tree 的异体形式」。
    误伤比漏译糟得多（漏译用户还能看到英文，误伤用户看到的是**错译**）。
    §4 用与量测脚本**同一套粗类判据**（`tests/measure_translation_templates.py`
    的 `classify`，独立于被测的 `def_template.render`）把「自由文本」圈出来，
    这些句子 `render()` 必须**一条都不命中**。
 3. **受控层被 MT 覆盖**（`docs/TRANSLATION_PLAN.md` 判据 5）：模板命中时
    仍然调了模型。§6 把 `AI_HELPER.translate` 换成一个**一被调用就抛异常**的桩，
    再打 `/api/translate` —— 命中模板必须 200 + `source='template'`，
    否则桩会炸出来，说明 MT 真的被调了。
    同一个桩还负责反向约束：**自由文本必须仍然走 MT**（模板层不许把真句子吞掉）。
 4. **译文形态走样**：尾部被小写化 / 被截断 / 框的英文漏进译文。§5 逐条查。

§7 是判据 6（`off` 时不许变空白）的**静态**部分：英文原文与 ECDICT 中文
不得挂在翻译闸门上。行为部分在无头回归（`verify_frontend_headless.js`）。

口径与代价：§2/§3/§4 全库扫 `words.definitions`（2,380,743 行 / 2,525,917 条，约 90 秒）。
    `--limit N` 只扫前 N 行（抽样模式会**跳过 §2**，因为抽样下「这条规则没出现」
    不等于死配置 —— 跳过要打印出来，不许静默）。

用法：
    ./venv_rag/Scripts/python.exe tests/check_def_template.py
    ./venv_rag/Scripts/python.exe tests/check_def_template.py --limit 200000
"""
import argparse
import html.parser
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))

import def_template  # noqa: E402
import measure_translation_templates as mtpl  # noqa: E402  粗类判据唯一一份
import measure_template_patterns as mtpat  # noqa: E402  拆框口径唯一一份

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
INDEX_HTML = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
TRANS_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'translation-module.js')

# §2 的期望规则集：**故意**抄第二份。
# 铁律 1 禁止手抄第二份清单，这里是有理由的例外 —— 如果只遍历 def_template.RULES，
# 「规则被整条删掉」在循环里根本看不见（少一条就少迭代一次，仍然全绿）。
# 守卫必须能发现「少了一条」，所以期望值写在守卫里，多一条少一条都红。
EXPECTED_RULES = {
    'third_person_singular', 'second_person_singular', 'present_participle_gerund',
    'simple_past_past_participle', 'past_participle', 'simple_past',
    'plural', 'singular', 'a_form_of',
    'letter_case', 'alternative_form', 'alternative_spelling',
    'obsolete_form', 'obsolete_spelling', 'archaic_form', 'misspelling',
    'initialism', 'abbreviation', 'acronym', 'contraction', 'clipping', 'diminutive',
    'synonym',
    'surname_from', 'male_given_name_from', 'female_given_name_from',
    'surname', 'placename', 'place_name', 'male_given_name', 'female_given_name',
}

MIN_RULE_HITS = 20

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)
    return cond


def sec(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


def has_cjk(s):
    return any('\u4e00' <= ch <= '\u9fff' for ch in s)


# ---------------------------------------------------------------- §1
def check_table():
    sec('§1 规则表自洽（顺序 / 唯一 / 形态）')
    ids = [r['id'] for r in def_template.RULES]
    ok(len(ids) == len(set(ids)), '§1.1 规则 id 有重复：%s'
       % [i for i in set(ids) if ids.count(i) > 1])
    ok(set(ids) == EXPECTED_RULES,
       '§1.2 规则集与期望不一致：少了 %s / 多了 %s'
       % (sorted(EXPECTED_RULES - set(ids)), sorted(set(ids) - EXPECTED_RULES)))
    for r in def_template.RULES:
        ok(r['pattern'] == r['pattern'].lower().strip(),
           '§1.3 规则 %s 的 pattern 不是小写/无首尾空白：%r' % (r['id'], r['pattern']))
        ok(r['kind'] in ('of', 'lang', 'fixed'),
           '§1.4 规则 %s 的 kind 非法：%r' % (r['id'], r['kind']))
        ok(has_cjk(r['zh']), '§1.5 规则 %s 的译文里没有中文：%r' % (r['id'], r['zh']))
        if r['kind'] == 'of':
            ok('{tail}' in r['zh'], '§1.6 规则 %s 是 of 类却没有 {tail} 槽位' % r['id'])
        if r['kind'] == 'lang':
            ok('{lang}' in r['zh'], '§1.7 规则 %s 是 lang 类却没有 {lang} 槽位' % r['id'])
        if r['kind'] == 'fixed':
            ok('{' not in r['zh'], '§1.8 规则 %s 是 fixed 类却带槽位：%r' % (r['id'], r['zh']))
    # 顺序不变量：**先匹配的更长的框**。若前面的 pattern 是后面某条的严格前缀，
    # 后面那条永远轮不到（静默死规则，且 §2 仍可能因为别的原因命中而看不出来）。
    shadow = []
    for i, a in enumerate(def_template.RULES):
        for b in def_template.RULES[i + 1:]:
            if b['pattern'].startswith(a['pattern']):
                shadow.append('%s(%r) 抢先 %s(%r)' % (a['id'], a['pattern'], b['id'], b['pattern']))
    ok(not shadow, '§1.9 规则顺序有遮蔽：%s' % '；'.join(shadow))
    # 尾部形态判据不许把空格/撇号拒掉（`everybody and his brother` 是真实词条）
    ok(def_template._TAIL_OK.match("everybody and his brother"),
       '§1.10 尾部判据连多词词条都不认')
    ok(not def_template._TAIL_OK.match('pie, the food'),
       '§1.11 尾部判据放过了带逗号的从句')
    print('   规则 %d 条 / 语言 %d 种 / 标签 %d 种'
          % (len(def_template.RULES), len(def_template.LANGUAGES), len(def_template.LABELS)))

    sec('§1b 逐条契约（不查库，快；`--skip-db` 时就靠这一节）')
    cases = [
        ('plural of Pie', 'Pie 的复数', '尾部大小写必须原样'),
        ('Alternative form of everybody and his brother',
         'everybody and his brother 的异体形式', '匹配大小写不敏感、尾部原样'),
        ('a surname', '姓氏', '固定句式'),
        ('a placename:', '地名', '带冒号的固定句式'),
        ('(obsolete) Plural of pie', '（废弃）pie 的复数', '标签要译出来'),
        ('A surname from German', '源自德语的姓氏', '语言名换成中文'),
        ('(weird) plural of pie', None, '不认的标签整条放弃'),
        ('a surname from Klingon', None, '语言名不在表里不猜'),
        ('plural of pie, the food', None, '带逗号的从句不是模板'),
        ('a small garden tool with a curved blade', None, '自由文本'),
        ('plural forms are irregular', None, '自由文本（框在中间）'),
        ('a kind of tree', None, '自由文本'),
    ]
    for src, want, why in cases:
        got = def_template.render_zh(src)
        ok(got == want, '§1.11 %r -> %r，应为 %r（%s）' % (src, got, want, why))


# ---------------------------------------------------------------- §2/§3/§4
def check_whole_db(limit=0):
    sec('§2 每条规则在真实数据上都命中（死配置 = 红）')
    if not os.path.exists(MAIN_DB):
        ok(False, '§2.0 找不到 %s' % MAIN_DB)
        return
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    sql = "SELECT definitions FROM words WHERE definitions IS NOT NULL AND definitions <> ''"
    if limit:
        sql += ' LIMIT %d' % limit

    t0 = time.time()
    rows = total = 0
    rule_hits = Counter()
    rule_example = {}
    hits = 0
    coarse_tpl = 0
    free_hits = []            # 自由文本被模板命中 → 反向约束违反
    free_total = 0
    tpl_total = 0
    bad_shape = []
    tail_lost = []
    label_refused = 0
    miss_reason = Counter()
    miss_frames = Counter()

    for (raw,) in conn.execute(sql):
        rows += 1
        try:
            items = json.loads(raw)
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for it in items:
            if isinstance(it, dict):
                text = (it.get('text') or '').strip()
            elif isinstance(it, str):
                text = it.strip()
            else:
                continue
            if not text:
                continue
            total += 1
            # 粗类判据：与量测脚本同一份实现，独立于被测的 render()
            cat = mtpl.classify(text)[0]
            is_tpl = (cat != '自由文本')
            if is_tpl:
                tpl_total += 1
            else:
                free_total += 1
            hit = def_template.render(text)
            if hit is None:
                if is_tpl:
                    # 诊断用：为什么没命中（只解释、不判定；决定阶段 2/3 做什么）
                    if text.lstrip().startswith('('):
                        label_refused += 1
                    core = ' '.join(text.split())
                    while True:
                        m = def_template._LABEL_LEAD.match(core)
                        if not m:
                            break
                        core = core[m.end():]
                    low = core.rstrip(':.').rstrip().lower()
                    rule = next((r for r in def_template.RULES
                                 if low.startswith(r['pattern'])), None)
                    if rule is None:
                        miss_reason['框不在表里'] += 1
                        miss_frames[mtpat.split_frame(low)[0]] += 1
                    elif rule['kind'] == 'lang' and \
                            low[len(rule['pattern']):].strip() not in def_template.LANGUAGES:
                        miss_reason['语言名不在表里（不猜）'] += 1
                    else:
                        miss_reason['尾部形态不合格（带逗号/括号/超长）'] += 1
                continue
            hits += 1
            rule_hits[hit['rule']] += 1
            rule_example.setdefault(hit['rule'], text)
            if not is_tpl:
                if len(free_hits) < 8:
                    free_hits.append((text, hit['zh'], cat))
            if not has_cjk(hit['zh']):
                bad_shape.append((text, hit['zh']))
            kind = def_template._BY_ID[hit['rule']]['kind']
            if kind == 'of':
                # of 类：尾部是被指向的词条，必须**原样**出现且只出现一次
                if not hit['tail'] or hit['tail'] not in hit['zh'] \
                        or hit['zh'].count(hit['tail']) != 1:
                    tail_lost.append((text, hit['zh']))
            elif kind == 'lang':
                # lang 类：尾部是英文语言名，译文里必须**没有**它（换成了中文）
                if hit['tail'] and hit['tail'] in hit['zh']:
                    tail_lost.append((text, hit['zh'], '语言名没换成中文'))
        if rows % 500000 == 0:
            print('   ... %d 行 / 命中 %d（%.0fs）' % (rows, hits, time.time() - t0))
            sys.stdout.flush()
    conn.close()
    dt = time.time() - t0
    print('   扫完：%d 行 / %d 条释义 / 模板类 %d 条 / 命中 %d 条（%.1fs）'
          % (rows, total, tpl_total, hits, dt))

    if limit:
        print('   ⚠️ 抽样模式（--limit %d）：跳过 §2 断言 —— 抽样下「规则没出现」' % limit
              + '不等于死配置，但也不能当成通过，故本节无判定。')
    else:
        dead = sorted(EXPECTED_RULES - set(rule_hits))
        ok(not dead, '§2.1 以下规则在全库**一条都没命中**（死配置）：%s' % dead)
        # 「1 条命中」也是死配置的一种：它从不生效，却要跟着改、跟着测。
        # V11.64 实测把命中 1/1/1/2/5/10/79 的 8 条全删了，门槛定在 20。
        thin = sorted((rule_hits[r['id']], r['id']) for r in def_template.RULES
                      if rule_hits[r['id']] < MIN_RULE_HITS)
        ok(not thin, '§2.3 以下规则命中不足 %d 条，收益不抵维护成本（实测数）：%s'
           % (MIN_RULE_HITS, thin))
        extra = sorted(set(rule_hits) - EXPECTED_RULES)
        ok(not extra, '§2.2 出现了规则表里没有的 rule id：%s' % extra)
        for r in def_template.RULES:
            print('   %-28s %8d   例：%s'
                  % (r['id'], rule_hits[r['id']], (rule_example.get(r['id']) or '')[:44]))

    sec('§3 覆盖率（模板层到底省掉多少 MT）')
    ok(hits > 0, '§3.1 一条都没命中（整层空转，后面所有判绿都无效）')
    if total:
        print('   命中 / 全部释义      = %d / %d = %.2f%%' % (hits, total, 100.0 * hits / total))
    if tpl_total:
        cov = 100.0 * hits / tpl_total
        print('   命中 / 模板类释义    = %d / %d = %.2f%%' % (hits, tpl_total, cov))
        # 门槛是**回归检测**，不是目标：V11.64 实测见 docs/TRANSLATION_PLAN.md。
        # 低于 60% 说明规则表被改坏了（漏掉的不是长尾，是前几名）。
        ok(cov >= 60.0, '§3.2 模板覆盖只有 %.2f%%，规则表被改坏了（V11.64 实测约 79%%）' % cov)
    print('   带标签但我方白名单不认而放弃：%d 条（设计如此：宁可不译，不许猜）' % label_refused)

    sec('§3b 没命中的模板句为什么没命中（诊断，不判定；决定阶段 2/3 该做什么）')
    for k, n in miss_reason.most_common():
        print('   %-30s %8d' % (k, n))
    print('\n   框不在表里 —— 出现最多的 10 个框：')
    for f, n in miss_frames.most_common(10):
        print('   %8d  %s' % (n, f[:52]))

    sec('§4 反向约束：自由文本一条都不许命中')
    print('   自由文本样本 %d 条 / 被误伤 %d 条' % (free_total, len(free_hits)))
    ok(not free_hits, '§4.1 自由文本被当成模板（误伤 = 错译）：%s' % free_hits[:3])

    sec('§5 译文形态（尾部原样 / 不带框英文 / 含中文）')
    ok(not bad_shape, '§5.1 有译文不含中文：%s' % bad_shape[:3])
    ok(not tail_lost, '§5.2 有译文把尾部丢了或改了大小写：%s' % tail_lost[:3])
    # 框的英文不许漏进译文：拿规则表里每条 of/lang 规则的 pattern 逐词查，
    # 查的时候先把「原样保留的尾部」摘掉（尾部是英文是**设计**）。
    leaks = []
    leaks_probe = 0
    for r in def_template.RULES:
        sample = rule_example.get(r['id'])
        if not sample:
            continue
        hit = def_template.render(sample) or {}
        zh = hit.get('zh') or ''
        core_zh = zh.replace(hit.get('tail') or '\x00', '')
        leaks_probe += 1
        for word in r['pattern'].split():
            if word in ('a', 'an', 'of', 'from'):
                continue
            if word in core_zh.lower():
                leaks.append((sample, zh, word))
                break
    ok(leaks_probe > 0, '§5.3 一条都没探到（本节空转）')
    ok(not leaks, '§5.4 框的英文漏进了译文：%s' % leaks[:3])


# ---------------------------------------------------------------- §6
def check_api_criterion5():
    sec('§6 判据 5：模板命中时 MT 不许被调用（API 层）')
    import web_api
    from _isolation import tm_off
    tm_off()          # 关掉翻译记忆：本节测的是模板层，不测「上一次谁跑过」

    calls = {'n': 0}

    class ExplodingAI:
        model = 'exploding-stub'

        def translate(self, text, source_lang='en', target_lang='zh'):
            calls['n'] += 1
            raise AssertionError('MT 被调用了：%r（模板命中时不许调）' % text[:40])

    old_ai = web_api.AI_HELPER
    web_api.AI_HELPER = ExplodingAI()
    try:
        client = web_api.app.test_client()

        r1 = client.post('/api/translate', json={'text': 'plural of pie'})
        j1 = r1.get_json() or {}
        ok(r1.status_code == 200, '§6.1 模板句没返回 200，而是 %d' % r1.status_code)
        ok(j1.get('source') == 'template',
           '§6.2 模板句的 source 是 %r，应为 template（说明走的不是受控层）' % j1.get('source'))
        ok(j1.get('translation') == 'pie 的复数',
           '§6.3 模板句译文是 %r，应为「pie 的复数」' % j1.get('translation'))
        ok(j1.get('rule') == 'plural', '§6.4 模板句没带 rule 字段（没法追责）：%r' % j1.get('rule'))
        ok(calls['n'] == 0, '§6.5 模板句居然调了 MT %d 次' % calls['n'])

        # 语言对不是 en→zh 时不许套中文模板
        r2 = client.post('/api/translate', json={'text': 'plural of pie', 'target_lang': 'ja'})
        ok(r2.status_code == 503,
           '§6.6 target_lang=ja 时模板层仍生效了（%d）—— 会静默给出中文' % r2.status_code)

        # 反向：自由文本必须仍然走 MT（桩被调用 → 抛异常 → 503，且 calls 增加）
        before = calls['n']
        r3 = client.post('/api/translate', json={'text': 'a small garden tool with a curved blade'})
        ok(calls['n'] == before + 1,
           '§6.7 自由文本没有走 MT（calls %d → %d）—— 模板层把真句子吞了' % (before, calls['n']))
        ok(r3.status_code == 503, '§6.8 MT 抛异常时应 503（判据 4），实际 %d' % r3.status_code)
        j3 = r3.get_json() or {}
        ok(j3.get('success') is False and j3.get('source') == 'unavailable',
           '§6.9 失败时字段不诚实：success=%r source=%r'
           % (j3.get('success'), j3.get('source')))
    finally:
        web_api.AI_HELPER = old_ai


# ---------------------------------------------------------------- §7
# 判据 6（`off` 时不许变空白）的**静态**部分。
#
# V11.67 补两个盲区 —— V11.64 那版只查「元素上方 4 行」和「ECDICT 同一行」：
#   ① **祖先链**：v-if 可以写在包住整个释义区的 20 行外的 <div> 上，行窗口看不见；
#   ② **间接引用**：`v-if="showDefText"` 里那个 `showDefText` 自己 computed 里用了
#      showBilingual —— 名字对不上，任何字符串搜索都搜不到。
#      所以这里从 app.js 提取 computed 的**依赖闭包**，gate 引用闭包里任一名即红。
#
# 闭包必须**自动**展开而不是手抄名单：手抄的名单会随代码过期（铁律 1），
# 而「新加一个 computed 把闸门包起来」正是最容易漏、也最像正常重构的写法。

# 翻译状态的**根**；其余名字靠依赖闭包自动纳入
TRANSLATE_STATE_ROOTS = ('translateMode', 'zhRequestedForWord', 'alwaysHidden',
                         'showBilingual')

# V11.121 后：翻译状态的 computed 从 app.js 拆到 translation-module.js，
# 且那里用的是 Vue.computed（模块工厂里没有 setup 的 computed 别名）。
_COMPUTED_DEF = re.compile(
    r'var\s+([A-Za-z_$][\w$]*)\s*=\s*(?:Vue\.)?computed\s*\(\s*function\s*\([^)]*\)\s*\{')


def _strip_literals(expr):
    """去掉字符串字面量与行注释 —— 否则提示语里的 "showBilingual" 会被当成引用。"""
    e = re.sub(r"'[^'\\]*'|\"[^\"\\]*\"", ' ', expr)
    return re.sub(r'//[^\n]*', ' ', e)


def _identifiers(expr):
    return set(re.findall(r'[A-Za-z_$][\w$]*', _strip_literals(expr or '')))


def _computed_bodies(src):
    """取出 `var NAME = computed(function () { ... });` 的名字 → 函数体（花括号配平）。"""
    out = {}
    pos = 0
    while True:
        m = _COMPUTED_DEF.search(src, pos)
        if not m:
            break
        depth = 1
        j = m.end()
        while j < len(src) and depth:
            ch = src[j]
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
            j += 1
        if depth:
            break                      # 没配平：源码形状变了，不猜
        out[m.group(1)] = src[m.end():j - 1]
        pos = j
    return out


def translate_state_closure(app_js_src):
    """返回（「可能间接依赖翻译状态」的全部名字, computed 体表）。"""
    bodies = _computed_bodies(app_js_src)
    names = set(TRANSLATE_STATE_ROOTS)
    changed = True
    while changed:
        changed = False
        for name, body in bodies.items():
            if name not in names and _identifiers(body) & names:
                names.add(name)
                changed = True
    return names, bodies


class _GateCollector(html.parser.HTMLParser):
    """按标签栈收集锚点元素**祖先链上**所有 v-if / v-show / v-else-if 表达式。"""

    VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
            'link', 'meta', 'param', 'source', 'track', 'wbr'}

    def __init__(self, anchors):
        super().__init__(convert_charrefs=True)
        self.stack = []          # [(tag, gate_text)]
        self.anchors = set(anchors)
        self.found = {}          # anchor_class -> [ [gate, ...], ... ]

    def handle_starttag(self, tag, attrs):
        gates = ' '.join(v for k, v in attrs
                         if k in ('v-if', 'v-show', 'v-else-if') and v)
        classes = set((dict(attrs).get('class') or '').split())
        for a in classes & self.anchors:
            chain = [g for _, g in self.stack if g]
            if gates:
                chain.append(gates)
            self.found.setdefault(a, []).append(chain)
        if tag not in self.VOID:
            self.stack.append((tag, gates))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k][0] == tag:
                del self.stack[k:]
                return


def check_criterion6_static():
    sec('§7 判据 6（静态）：`off` 不变空白 —— 英文原文 / ECDICT 不许挂在翻译闸门上')
    with open(INDEX_HTML, encoding='utf-8') as f:
        html = f.read()
    lines = html.splitlines()
    # 英文原文所在元素：`{{ def.text }}` / `{{ ex }}`，它们所在的标签不许带 showBilingual
    gates = [i + 1 for i, ln in enumerate(lines) if 'showBilingual' in ln]
    ok(gates, '§7.1 index.html 里找不到 showBilingual（模板结构变了，本节失效）')
    print('   showBilingual 出现在行：%s' % gates)
    for name, needle in (('释义英文', '{{ def.text }}'), ('例句英文', '{{ ex }}')):
        ln = next((i + 1 for i, s in enumerate(lines) if needle in s), 0)
        ok(ln > 0, '§7.2 找不到%s元素 %r' % (name, needle))
        if not ln:
            continue
        # 往上找 3 行内不许出现翻译闸门（同一个元素的开标签）
        window = '\n'.join(lines[max(0, ln - 4):ln])
        ok('showBilingual' not in window,
           '§7.3 %s 被翻译闸门挡住了（行 %d 上方 4 行内有 showBilingual）' % (name, ln))
    # ECDICT 卡片整块不许依赖翻译状态
    ecdict_lines = [i + 1 for i, ln in enumerate(lines) if 'ecdict' in ln.lower()]
    ok(ecdict_lines, '§7.4 找不到 ECDICT 卡片（V11.37 的结构没了？本节失效）')
    bad = [n for n in ecdict_lines
           if 'showBilingual' in lines[n - 1] or 'translateMode' in lines[n - 1]]
    ok(not bad, '§7.5 ECDICT 卡片里有翻译闸门（行 %s）—— off 时中文词义会消失' % bad)
    print('   ECDICT 相关行 %d 处，均不依赖翻译状态' % len(ecdict_lines))

    # ---- §7.6~7.9 祖先链 + 间接引用（V11.67 补盲区）----
    # 上面 §7.1~7.5 只覆盖「同一行 / 上方 4 行」，两种真实写法能绕过去：
    #   <div v-if="!showBilingual">   ← 包住整个释义区，锚点在 20 行之外
    #   <span v-if="defTextVisible">  ← 间接：defTextVisible = computed(() => !showBilingual.value)
    # 这一段沿祖先链收集 gate，并用 translation-module.js 的依赖闭包判「间接引用」。
    # V11.121 后：showBilingual / translateButtonLabel 等 computed 从 app.js 拆到这里。
    with open(TRANS_JS, encoding='utf-8') as f:
        trans_js = f.read()
    state, bodies = translate_state_closure(trans_js)
    ok('showBilingual' in bodies,
       '§7.6 没在 translation-module.js 里解析到 showBilingual 的 computed 体（源码形状变了，§7.8 会空转）')
    ok(len(state) >= len(TRANSLATE_STATE_ROOTS),
       '§7.7 依赖闭包比根还少（%d < %d），解析坏了'
       % (len(state), len(TRANSLATE_STATE_ROOTS)))

    anchors = ('def-text', 'example-text', 'etymology-text', 'ecdict-body', 'ecdict-trans')
    col = _GateCollector(anchors)
    col.feed(html)
    print('   依赖闭包 %d 个名字：%s'
          % (len(state), '、'.join(sorted(state - set(TRANSLATE_STATE_ROOTS))) or '（无间接引用）'))
    for a in anchors:
        chains = col.found.get(a, [])
        ok(chains, '§7.8 模板里找不到 .%s（锚点没了，本节会空转）' % a)
        hits = []
        for chain in chains:
            for g in chain:
                refs = _identifiers(g) & state
                if refs:
                    hits.append((g.strip(), sorted(refs)))
        ok(not hits, '§7.9 .%s 的祖先链上有翻译闸门 %r —— off 时这块会消失' % (a, hits[:3]))
    print('   祖先链检查：%s'
          % '、'.join('%s×%d' % (a, len(col.found.get(a, []))) for a in anchors))


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='只扫前 N 行（抽样，会跳过 §2 断言）')
    ap.add_argument('--skip-db', action='store_true',
                    help='完全不查库（假绿检验用：§1/§1b/§6/§7 仍然生效，§2/§3/§4/§5 跳过）')
    args = ap.parse_args()

    print('受控翻译第 ② 层守卫（V11.64）')
    print('  被测：web_service/def_template.py + /api/translate 的受控层分支')

    check_table()
    if args.skip_db:
        print('\n   ⚠️ --skip-db：§2/§3/§4/§5（全库扫描）**没有跑**，本次结果不构成覆盖率证据。')
    else:
        check_whole_db(args.limit)
    check_api_criterion5()
    check_criterion6_static()

    print('\n' + '=' * 72)
    if FAIL:
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('PASS %d 项，无 FAIL' % PASS[0])
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    sys.exit(main())
