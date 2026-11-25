#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""词源「涉及语言 + PIE 形式」条带（一档功能 ③）守卫 —— 自包含。

为什么这一版特别需要守卫：**它的失败方式全是「静默」**，与 check_origin_line.py
同一批教训：
  · language_chain 顺序是「数据收录顺序」不是「年代顺序」，若有人画 → 或排序，
    一半词会读反（15,255 条以 English 开头 = 倒序）—— 不报错，只是「看着像时间线」；
  · PIE 形式若被叫成「词根」，78% 的元素其实是词缀形状（`*-tōr`）—— 撒谎不报错；
  · 前端若读错层级，条带永不出现，控制台安静。

所以本守卫钉三件事（都自包含、不依赖 4.2GB 真库）：
  §1 涉及语言：去重 + 保持出现顺序 + 中文名翻译，**不排序、不反转**；
  §2 PIE 形式：pie_roots 优先、pie_root 兜底，**不叫「词根」**；
  §3 上限报数：语言超 CHAIN_MAX / PIE 超 PIE_MAX 时，hidden 计数必须如实报（铁律 10）；
  §4 无数据 → None：字段整个不出现，不造假空条带；
  §5 源码级：`→` 箭头、`join(' → ')` 之类断言方向的写法不许出现在实现里。

用法：
    python tests/check_etymology_chain.py        # 本机可跑（不依赖真库）
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import etymology_origin as eo  # noqa: E402

ORIGIN = os.path.join(ROOT, 'web_service', 'etymology_origin.py')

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


def d(**kw):
    """造一条 etymology_detail（dict 直接传，避免 JSON 转义干扰）。"""
    return kw


def main():
    sec('§1 涉及语言：去重 + 保序 + 中文名，不排序不反转')
    # 倒序的 language_chain（English 开头）→ 必须原样保序，不许反转成 PIE 在前
    r = eo.build_etymology_chain([
        {'language_chain': ['English', 'Middle English', 'Old English', 'Proto-Germanic'],
         'pie_roots': [], 'origin_language': '', 'origin_forms': []},
    ])
    ok(r is not None, '有 language_chain 不应返回 None')
    ok(r['languages'] == ['English', '中古英语', '古英语', '原始日耳曼语'],
       '语言应保序 + 中文名，实际 %r' % r['languages'])
    print('   倒序链保序：%r' % r['languages'])

    # 重复语言去重
    r2 = eo.build_etymology_chain([
        {'language_chain': ['Latin', 'Latin', 'French'], 'pie_roots': []},
    ])
    ok(r2['languages'] == ['拉丁语', '法语'],
       '重复语言应去重，实际 %r' % r2['languages'])
    print('   去重：%r' % r2['languages'])

    sec('§2 PIE 形式：pie_roots 优先、pie_root 兜底，不叫「词根」')
    r3 = eo.build_etymology_chain([
        {'language_chain': [], 'pie_roots': ['*gʷeyh₃-', '*deyḱ-']},
    ])
    ok(r3['pie_forms'] == ['*gʷeyh₃-', '*deyḱ-'],
       'pie_roots 应完整下发，实际 %r' % r3['pie_forms'])
    r4 = eo.build_etymology_chain([
        {'language_chain': [], 'pie_root': '*gʷeyh₃-'},
    ])
    ok(r4['pie_forms'] == ['*gʷeyh₃-'],
       '无 pie_roots 时应 pie_root 兜底，实际 %r' % r4['pie_forms'])
    print('   pie_roots 全量 / pie_root 兜底都通；字段名是 pie_forms（不叫 roots，不暗示「词根」）')

    sec('§3 上限报数（铁律 10：隐藏必须报数）')
    many_langs = ['L%d' % i for i in range(30)]
    r5 = eo.build_etymology_chain([{'language_chain': many_langs, 'pie_roots': []}])
    ok(len(r5['languages']) == eo.CHAIN_MAX,
       '语言应截到 CHAIN_MAX=%d，实际 %d' % (eo.CHAIN_MAX, len(r5['languages'])))
    ok(r5['languages_hidden'] == 30 - eo.CHAIN_MAX,
       '语言 hidden 应报 %d，实际 %r' % (30 - eo.CHAIN_MAX, r5['languages_hidden']))
    many_pie = ['*x%d-' % i for i in range(20)]
    r6 = eo.build_etymology_chain([{'language_chain': [], 'pie_roots': many_pie}])
    ok(r6['pie_forms_hidden'] == 20 - eo.PIE_MAX,
       'PIE hidden 应报 %d，实际 %r' % (20 - eo.PIE_MAX, r6['pie_forms_hidden']))
    print('   语言 %d/%d、PIE %d/%d，hidden 都如实报'
          % (len(r5['languages']), 30, len(r6['pie_forms']), 20))

    sec('§4 无数据 → None（字段整个不出现，不造假空条带）')
    ok(eo.build_etymology_chain([{'etymology_templates': []}]) is None,
       '无 language_chain / pie 时应返回 None')
    ok(eo.build_etymology_chain([None, 'not-json', {}]) is None,
       '坏 JSON / 非 dict / 空 dict 都应返回 None')
    print('   空数据 → None，与 build_origin 同一纪律')

    sec('§5 源码级：不许画 → / 排序（断言方向的写法）')
    src = open(ORIGIN, encoding='utf-8', newline='').read().replace('\r\n', '\n')
    body = src[src.index('def build_etymology_chain('):]
    # 下一个顶层 def 之前就是 build_etymology_chain 的函数体
    nxt = body.find('\ndef ', 1)
    if nxt > 0:
        body = body[:nxt]
    # 判「代码里有没有把语言链拼成带 → 的串」，不是「文档里有没有解释为什么不用 →」。
    # 所以只盯 `join(' → ')` / `' → '.join` 这类**渲染方向**的写法。
    ok("join(' → ')" not in body and "' → '.join" not in body and "'→'.join" not in body,
       'build_etymology_chain 里出现用 → 拼接语言（等于断言方向）')
    ok('sort(' not in body and 'sorted(' not in body,
       'build_etymology_chain 里出现排序（language_chain 是收录顺序，不许按年代排）')
    ok('reverse' not in body,
       'build_etymology_chain 里出现 reverse（不许反转语言顺序）')
    print('   无 → 拼接 / 无 sort / 无 reverse —— 不造假方向、不造假年代')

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
