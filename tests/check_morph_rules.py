#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V11.96 守卫：形态规则真的进了 AI 上下文，而且数字没有夸大。

## 为什么要有它

用户报：「AI 似乎没有结合我们 800 多规则分析」。查下来是**三件事叠在一起**：

1. **规则根本没进 `/api/ask`**。只有 `/api/analyze_morphology`（构词法分析按钮）走
   `_build_morphology_prompt` 才带规则；AI 深度分析 / 问答那条路用的 `build_context`
   **一处也没有** `variant_rules`。所以问构词法时模型只看到关系表，看不到规则集。
2. **「800 多类形态规则」没有实物**。`rules/morpheme_variant_rules.json` v2.0 实测
   **25 组 / 78 个分类槽**（15 组前缀 + 10 组后缀）。800 要么是把 735 个语义/语域标签
   算了进去，要么是凭空放大 —— 两种都不该留在对外文案里。
3. **未命中时的提示误导**：原话「未匹配到特定的形态变化规则（数据库中没有相关分类槽数据）」，
   把「规则集没命中」说成了「数据库没有」—— `biology` 的构词信息在词典关系里明明有。

四条断言：

 §1 规则集实数 = **25 组 / 78 槽**（`variant_slot_stats()` 现算，与文案对账）
 §2 `build_context` 里**调用了** `_render_variant_slots`（不是只写了方法没人用）
 §3 渲染出来的块必须**带 caveat**（裸拼写匹配有假阳性：`antibody` 命中 `an-`），
    且**没命中时返回空串**（不许打空标题）
 §4 对外文案里不再出现「800 多类形态规则」；误导话术已改掉

用法：
    ./venv_rag/Scripts/python.exe tests/check_morph_rules.py
"""
import inspect
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import ai_helper      # noqa: E402

RULES = os.path.join(ROOT, 'rules', 'morpheme_variant_rules.json')
DOCS = [os.path.join(ROOT, 'docs', 'store', 'STORE_LISTING.md'),
        os.path.join(ROOT, 'docs', 'DB_ENCRYPTION.md')]

#: 实测值（2026-10-22，`rules/morpheme_variant_rules.json` v2.0）
EXPECT_GROUPS = 25
EXPECT_SLOTS = 78

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)
        print('   x ' + msg)


def sec(t):
    print('\n' + t)


def make_helper():
    h = ai_helper.AIHelper.__new__(ai_helper.AIHelper)
    h.variant_rules = None
    h.variant_rules_path = None
    h.load_variant_rules(RULES)
    return h


# ---------------------------------------------------------------- §1 实数
def check_stats():
    sec('§1 规则集实数：25 组 / 78 槽（与对外文案同一个口径）')
    h = make_helper()
    ok(h.variant_rules is not None, '§1.1 规则文件能加载')
    g, s, v = h.variant_slot_stats()
    ok((g, s) == (EXPECT_GROUPS, EXPECT_SLOTS),
       '§1.2 实测 %d 组 / %d 槽（期望 %d / %d）' % (g, s, EXPECT_GROUPS, EXPECT_SLOTS))

    # 前缀/后缀两组都要有，否则「15+10」这个拆分是假的
    cats = (h.variant_rules or {}).get('categories') or {}
    per = {}
    for name, cat in cats.items():
        per[name] = sum(len(r.get('variants') or {}) for r in (cat.get('rules') or {}).values())
    ok(len(per) == 2 and sum(per.values()) == EXPECT_SLOTS,
       '§1.3 两类（前缀/后缀）合计 = %d（%s）' % (sum(per.values()), per))


# ---------------------------------------------------------------- §2 接上了
def check_wired():
    sec('§2 build_context 里真的调用了渲染（不是只写了个没人用的方法）')
    src = inspect.getsource(ai_helper.AIHelper.build_context)
    ok('_render_variant_slots(' in src, '§2.1 build_context 调用了 _render_variant_slots')
    # 必须在【请回答】之前 —— build_context 是顺序拼 context_parts，位置看行号
    ok(src.find('_render_variant_slots(') < src.find('【重要提醒】' if '【重要提醒】' in src else '\n\n\n'),
       '§2.2 注入位置在强调说明之前（不是追加到指令后面）')


# ---------------------------------------------------------------- §3 内容对不对
def check_render():
    sec('§3 渲染内容：没命中给空串；命中必须带「未做语义校验」的告示')
    h = make_helper()
    ok(h._render_variant_slots(['biology', 'happy']) == '',
       '§3.1 没有任何槽的两次词 → 空串（不打空标题）')
    ok(h._render_variant_slots([]) == '' and h._render_variant_slots(None) == '',
       '§3.2 空输入不抛异常')

    block = h._render_variant_slots(['impossible'])
    ok(bool(block), '§3.3 impossible 命中并渲染')
    ok('未做语义校验' in block, '§3.4 带「未做语义校验」的告示')
    ok('以数据库数据为准' in block or '数据库数据为准' in block,
       '§3.5 明确「与数据库冲突时以数据库为准」')
    ok('%d 组 / %d 个分类槽' % (EXPECT_GROUPS, EXPECT_SLOTS) in block,
       '§3.6 块头写明规则集规模（%d 组 / %d 槽）' % (EXPECT_GROUPS, EXPECT_SLOTS))

    # 已知假阳性：antibody 会字面命中 an-（ad- 的同化变体）—— caveat 里必须点名这种情形
    bad = h._render_variant_slots(['antibody'])
    ok('antibody' in bad and 'an-' in bad,
       '§3.7 夹具前提：antibody 确实会被字面命中 an-（这就是要 caveat 的原因）')


# ---------------------------------------------------------------- §4 文案对账
def check_copy():
    sec('§4 对外文案的存活口径：不许再出现「800 多类形态规则」')
    for p in DOCS:
        s = io.open(p, encoding='utf-8', newline='').read()
        name = os.path.basename(p)
        ok('800 多类' not in s and 'over 800' not in s and '800 morphological' not in s,
           '§4.1 %s 里没有 800 的说法' % name)
    store = io.open(DOCS[0], encoding='utf-8', newline='').read()
    ok('78 个形态分类槽' in store or '78 morphological slots' in store,
       '§4.2 商店文案写出了实测数字（78）')

    sec('§4b 误导话术已改掉')
    src = inspect.getsource(ai_helper.AIHelper._build_morphology_prompt)
    # 锚在**整句原话**上：新代码的注释里还引用着旧措辞（用来说明为什么要改），
    # 只查「数据库中没有」会被自己的注释判红（实测踩到）。
    ok('未匹配到特定的形态变化规则' not in src,
       '§4b.1 不再说「未匹配到特定的形态变化规则（数据库中没有相关分类槽数据）」')
    ok('不等于数据库里没有' in src or '只是说规则集未命中' in src,
       '§4b.2 改成「规则集未命中 ≠ 数据库没有」')


def main():
    print('=' * 74)
    print('V11.96 守卫：形态规则进 AI 上下文 + 数字不夸大')
    print('=' * 74)
    check_stats()
    check_wired()
    check_render()
    check_copy()
    print('\n' + '=' * 74)
    if FAIL:
        print('FAIL %d 项 / PASS %d 项' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  - ' + m)
        return 1
    print('PASS %d 项，全绿' % PASS[0])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
