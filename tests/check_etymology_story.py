#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AI 词源叙事（三档功能 ⑦）守卫 —— 自包含，不依赖 4.2GB 真库。

这条功能的价值在两个**必须守住的边界**上：

1. **叙事必须复用 `build_context`**。`build_context` 里已经有 `etymology_story`
   专用系统提示词 + V11.5 严格性总纲 + 结构化词源链 + 数据边界 —— 这几样缺一个，
   模型就会开始编词源（V11.4 实测它编过 `eatan`）。`etymology_story` 若另写一套
   prompt 绕过 `build_context`，等于把「禁止杜撰」的总纲丢了。
2. **无 AI ≠ 无数据**。`--ai off` 时 `story=None / story_available=False`，
   但结构化词源链（`chain`）**必须照常下发** —— 前端据此渲染「涉及语言 / PIE
   重建形式 / 直接来源」的原始数据视图。`chain` 的判据只能用 `_render_etymology_chain`
   （铁律 1），不许另判 `bool(etymology_detail_by_source)`（那列 100% 非空，V11.50 的坑）。

断言：

  §0 源码级（放最前）：复用 build_context / 问题必命中 etymology_story 分支 /
     chain 判据走 _render_etymology_chain —— 不满足提前判红，不跑后续用例；
  §1 行为级（__new__ 绕过 __init__，mock 掉查库与 LLM）：三态返回结构、chain 一致性；
  §2 路由契约：/api/etymology/story 存在，handler 名 api_etymology_story。

用法：
    python tests/check_etymology_story.py          # 本机可跑（不依赖真库）
"""
import inspect
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import ai_helper      # noqa: E402

PASS = [0]
FAIL = []


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def sec(t):
    print('\n' + t)
    print('-' * 68)


def make_helper():
    """`__new__` 绕过 `__init__`（后者要连真库），只测 etymology_story 的逻辑。"""
    h = ai_helper.AIHelper.__new__(ai_helper.AIHelper)
    h.query_word_info = None     # 由用例按需替换
    h.build_context = None
    h.ai_block = None
    h.call_qwen_api = None
    # active_model 是只读 property，依赖 resolution().active.model —— 这里 mock 掉
    # resolution()，让 property 正常返回 'test-model'（有 AI 分支会读它）。
    class _Active:
        name = 'online'
        model = 'test-model'
    class _Res:
        def __init__(self):
            self.active = _Active
    h.resolution = lambda refresh=False: _Res()
    h._last_route = None
    return h


def main():
    sec('§0 自证（源码级）：复用 build_context / 命中分支 / chain 判据唯一')
    src = inspect.getsource(ai_helper.AIHelper.etymology_story)
    # 1. 复用 build_context —— 不许另写 prompt 绕过严格性总纲
    ok('self.build_context(' in src,
       'etymology_story 必须调用 self.build_context（复用严格性总纲）')
    # 2. 问题文本必命中 etymology_story 分支（detect_question_type 第 1 类）。
    #    从源码里把 question 字符串字面量抠出来（%s 换成代名词），再用真实的
    #    _compile_question_patterns + 类里 question_types 的 etymology_story 词表实测。
    #    ⚠️ 抠的是**方法里的 question**，不是守卫自己写死的句子 —— 变异 D（改 question
    #    文本）才会被这条断言抓住。
    import re
    probe = None
    for line in src.splitlines():
        s = line.strip()
        if s.startswith('question =') or s.startswith('question='):
            # 取出字符串字面量：question = ("请讲一下 %s 的词源故事……" ...)
            # 只取第一个字符串字面量里的静态部分，%s 换成 testword
            m = re.search(r'["\']([^"\']*)%s([^"\']*)["\']', s)
            if m:
                probe = (m.group(1) + 'testword' + m.group(2))
                break
    if probe is None:
        # 兜底：单行字符串里没有 %s（多行拼接），直接看整段有没有「词源故事」
        probe = '请讲一下 testword 的词源故事' if '词源故事' in src else ''
    story_kws = ['词源故事', '词源的故事', '故事', '讲一下.*故事', '给我.*故事',
                 'story', 'etymology story']
    pats = [(k, re.compile(k, re.IGNORECASE)) for k in story_kws]
    best_span = -1
    for _k, p in pats:
        m = p.search(probe.lower())
        if m and (m.end() - m.start()) > best_span:
            best_span = m.end() - m.start()
    ok(best_span > 0, '问题模板命中 etymology_story 关键词（跨度 %d > 0）：%r'
       % (best_span, probe))
    # 反证：etymology 词表里「词源」也匹配，但「词源故事」跨度更长 → 稳赢
    #   （detect_question_type 按最长跨度择一，这正是 V11.61 的修复点）
    ok('词源故事' in probe, '问题模板含字面「词源故事」（最长跨度，稳赢 etymology 分支）')
    # 3. chain 判据走 _render_etymology_chain（铁律 1，不许另判 bool(etymology_detail_by_source)）
    ok('self._render_etymology_chain(' in src,
       'chain 判据必须调用 _render_etymology_chain（唯一判据）')
    # 4. 无 AI 分支返回 chain + etymology_detail
    ok("'chain': chain" in src and "'etymology_detail': etym_detail_by_source" in src,
       '无 AI 分支必须下发 chain + etymology_detail（结构化词源链原始数据）')
    # 5. 不许在方法里写死来源名判据
    ok('etymology_db' not in src,
       '不许写死来源名 etymology_db 做判据（应按字段判据）')
    if FAIL:
        print('   源码级断言未过，后续用例会失去意义，提前判红')
        print('\n' + '=' * 68)
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('   复用 build_context / 命中分支 / chain 判据唯一 / 无 AI 下发 chain 都在')

    sec('§1 行为级（mock）：三态返回结构 + chain 一致性')
    # ---- 1.1 无 AI（正常状态）：story=None 但 chain 照常下发
    h = make_helper()
    word_info = {'word': 'biology',
                 'metadata': {'etymology_detail_by_source': {
                     'etymology_db': {
                         'language_chain': ['Ancient Greek', 'Latin'],
                         'pie_roots': ['*gʷeyh₃-'],
                         'origin_language': 'Latin',
                         'origin_forms': ['biologia'],
                     }}}}
    h.query_word_info = lambda w: word_info
    h.build_context = lambda q, kws, wis, extras=None: 'MOCK-CONTEXT'
    h.ai_block = lambda: {'enabled': False, 'mode': 'off', 'reason': '无 AI 模式'}
    h.call_qwen_api = lambda c: 'SHOULD-NOT-BE-CALLED'
    r = h.etymology_story('biology')
    ok(r['story'] is None, '§1.1 无 AI 时 story=None：%r' % (r['story'],))
    ok(r['story_available'] is False,
       '§1.2 无 AI 时 story_available=False：%r' % (r['story_available'],))
    ok(isinstance(r['chain'], list) and len(r['chain']) >= 1,
       '§1.3 无 AI 时 chain 照常下发（结构化词源链）：%r' % (r['chain'],))
    ok(r['etymology_detail'] == word_info['metadata']['etymology_detail_by_source'],
       '§1.4 etymology_detail 原样下发：%r' % (r['etymology_detail'],))
    # chain 内容行与 _render_etymology_chain 一致（唯一实现）
    expect_chain = ai_helper.AIHelper._render_etymology_chain(
        word_info['metadata']['etymology_detail_by_source'])
    ok(r['chain'] == expect_chain,
       '§1.5 chain 与 _render_etymology_chain 输出一致：%r vs %r'
       % (r['chain'], expect_chain))
    # chain 内容里「涉及语言」用 、 分隔，不画 →
    ok(any('涉及语言' in x for x in r['chain']),
       '§1.6 chain 里有「涉及语言」行：%r' % (r['chain'],))
    ok(not any('→' in x for x in r['chain']),
       '§1.7 chain 不许画 →（语言顺序不是年代顺序）：%r' % (r['chain'],))

    # ---- 1.2 有 AI：story 有值、story_available 正确
    h2 = make_helper()
    h2.query_word_info = lambda w: word_info
    h2.build_context = lambda q, kws, wis, extras=None: 'MOCK-CONTEXT'
    h2.ai_block = lambda: {'mode': 'online', 'active': 'online', 'enabled': True,
                           'model': 'test-model', 'degraded': False, 'reason': ''}
    h2.call_qwen_api = lambda c: '生物学这个词来自……'
    h2._last_route = 'online'
    r2 = h2.etymology_story('biology')
    ok(r2['story'] == '生物学这个词来自……',
       '§1.8 有 AI 时 story 有值：%r' % (r2['story'],))
    ok(r2['story_available'] is True,
       '§1.9 有 AI 时 story_available=True：%r' % (r2['story_available'],))
    ok(r2['model'] == 'test-model', '§1.10 model 回填：%r' % (r2['model'],))

    # ---- 1.3 键集合一致性（空/非空响应，前端不用多判一层）
    ok(set(r.keys()) == set(r2.keys()),
       '§1.11 无 AI 与有 AI 响应键集合一致：%r vs %r'
       % (sorted(r.keys()), sorted(r2.keys())))

    # ---- 1.4 词不在库（query_word_info 返回 None）：不崩，chain 空
    h3 = make_helper()
    h3.query_word_info = lambda w: None
    h3.build_context = lambda q, kws, wis, extras=None: 'MOCK-CONTEXT'
    h3.ai_block = lambda: {'enabled': False, 'mode': 'off', 'reason': ''}
    h3.call_qwen_api = lambda c: 'X'
    r3 = h3.etymology_story('zzzzz')
    ok(r3['chain'] == [] and r3['story'] is None,
       '§1.12 词不在库：chain 空、story=None，不崩：%r' % (r3['chain'],))

    sec('§2 路由契约：/api/etymology/story 存在，handler 名 api_etymology_story')
    # 路由契约由 check_route_table 冻结；这里只钉「新增路由真的挂了 decorator +
    # handler 名符合 api_ 前缀约定」（handler_exports 靠这个前缀拾取）。
    ar_src = None
    try:
        import routes.ai_routes as ar
        ar_src = inspect.getsource(ar)
    except Exception as e:
        ok(False, '§2.1 读取 ai_routes 模块失败：%r' % (e,))
    if ar_src:
        ok("'/api/etymology/story'" in ar_src or '"/api/etymology/story"' in ar_src,
           '§2.1 ai_routes 注册了 /api/etymology/story 路由')
        ok('def api_etymology_story' in ar_src,
           '§2.2 handler 名 api_etymology_story 存在（handler_exports 靠 api_ 前缀拾取）')
    ok(hasattr(ai_helper.AIHelper, 'etymology_story'),
       '§2.3 AIHelper 有 etymology_story 方法')
    try:
        import routes.ai_routes as ar2
        ok(hasattr(ar2, 'api_etymology_story') and callable(ar2.api_etymology_story),
           '§2.4 api_etymology_story 可调用')
    except Exception:
        pass

    print('\n' + '=' * 68)
    if FAIL:
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('PASS %d 项，无 FAIL' % PASS[0])
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
