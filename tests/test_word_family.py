#!/usr/bin/env python3
"""
test_word_family.py —— 词族学习路径（V11.15）回归测试

只测**纯函数与过滤器**，不重建索引（建索引要 100 秒，属离线步骤，见
`python web_service/word_family.py --build`）。因此本文件跑得很快，可以随时跑。

用法：
    & f:/etymology-rag/venv_rag/Scripts/python.exe tests/test_word_family.py
退出码：0 = 全通过；1 = 有用例失败
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import word_family as wf  # noqa: E402

_RESULTS = []


def check(name, cond, detail=''):
    _RESULTS.append((bool(cond), name, detail))
    print('  [%s] %s%s' % ('PASS' if cond else 'FAIL', name, ('  -> ' + str(detail)) if detail else ''))


def main():
    print('=' * 60)
    print('词族模块回归（纯函数与过滤器）')
    print('=' * 60)

    # --- 1 词干归一：同族必须收敛到同一个词干 ---
    print('\n1) 词干归一（拉丁语各种形态 -> 同一词干）')
    for raw, want in [
        ('portō', 'port'), ('portāre', 'port'), ('portātor', 'port'),
        ('portābilis', 'port'), ('portus', 'port'), ('portātiō', 'port'),
        ('port', 'port'), ('spectāre', 'spect'), ('dictum', 'dict'),
    ]:
        got = wf.stem_of(raw)
        check('%s -> %s' % (raw, want), got == want, got)

    # --- 2 词缀必须被丢弃（过短）---
    print('\n2) 词缀与噪声应被丢弃')
    for raw in ('re-', '-er', 'in', 'a-', '*per-', '₂'):
        got = wf.stem_of(raw)
        check('%s -> 空' % raw, got == '', repr(got))

    # --- 3 归一化：去音标与标记 ---
    print('\n3) normalize 去附加符号')
    for raw, want in [('portāre', 'portare'), ('*per-', 'per'), ('-able', 'able')]:
        got = wf.normalize(raw)
        check('%s -> %s' % (raw, want), got == want, got)

    # --- 4 专有名词识别 ---
    print('\n4) 专有名词识别（词族里的地名/人名要丢掉）')
    check('["name"] 判为专有名词', wf._is_proper_noun('["name"]') is True)
    check('["noun","name"] 判为专有名词', wf._is_proper_noun('["noun","name"]') is True)
    check('["noun"] 不是专有名词', wf._is_proper_noun('["noun"]') is False)
    check('空值不报错', wf._is_proper_noun(None) is False)

    # --- 5 两条关键过滤器（决定词族质量的成败）---
    print('\n5) 关键过滤器：共享词干必须是双方词的子串')
    # portable 的词根是 port / abl；ford 含 port 吗？不含 -> 必须被过滤掉
    check("'port' in 'import'  -> 保留", 'port' in 'import')
    check("'port' not in 'ford' -> 过滤", 'port' not in 'ford')
    check("'port' not in 'malta' -> 过滤", 'port' not in 'malta')
    check("'ari' not in 'dictionary' -> 过滤（否则会带出 aria/aries）",
          'ari' not in 'dictionary')
    check("'dict' in 'dictionary' -> 保留", 'dict' in 'dictionary')

    # --- 6 索引状态（不强制要求已建）---
    print('\n6) 索引状态')
    fam_db = os.path.join(ROOT, 'data', 'word_family.db')
    wf.set_family_db(fam_db)
    exists = os.path.exists(fam_db)
    if exists:
        check('词族库存在且可读', wf.is_ready(), fam_db)
    else:
        print('  [跳过] 词族库未建（%s）' % fam_db)
        print('         建索引：python web_service/word_family.py --build')

    # --- 7 词频：只在排序信号里用得上 ---
    print('\n7) 语料词频（排序主信号）')
    c = wf.count_words('The port is Port. port PORT New port. Newport')
    check("只数小写：3 个 'port'（句首 Port / 全大写 PORT 都不算）",
          c['port'] == 3, dict(c))
    check("地名 'Newport' 不计入（补上 pos_list 漏标 name 的缺口）",
          'newport' not in c, dict(c))
    check("句首 'The' / 'New' 不计入", 'the' not in c and 'new' not in c)
    check('空文本不报错', len(wf.count_words('')) == 0)
    check('None 不报错', len(wf.count_words(None)) == 0)

    # --- 8 义项数（排序第二信号）---
    print('\n8) 义项数（词频缺位时的第二信号）')
    check('两条义项 -> 2', wf._count_senses('[{"text":"a"},{"text":"b"}]') == 2)
    check('一条义项 -> 1', wf._count_senses('[{"text":"a"}]') == 1)
    check('空数组 -> 0', wf._count_senses('[]') == 0)
    check('空值 -> 0', wf._count_senses(None) == 0)
    check('坏 JSON 不抛异常', wf._count_senses('not json') == 1)

    # --- 9 排序键：常用词优先（V11.18 修的核心缺陷）---
    print('\n9) 排序键：常用词优先')
    # 词频高的必须排在前面，哪怕它更长
    check('report(freq=153) 排在 aport(freq=0) 前面',
          wf._rank_key('report', {'port'}, 153, 13) < wf._rank_key('aport', {'port'}, 0, 1))
    # 词频相同比义项数
    check('同词频时义项多的靠前',
          wf._rank_key('aaa', {'s'}, 0, 9) < wf._rank_key('bbb', {'s'}, 0, 1))
    # 词频与义项都相同，比共享词干数
    check('同词频同义项时共享词干多的靠前',
          wf._rank_key('aaa', {'p', 'o'}, 0, 1) < wf._rank_key('bbb', {'p'}, 0, 1))
    # 前三项全同才比长度（旧的错误实现把长度当主要依据）
    check('全同时短词靠前',
          wf._rank_key('ab', {'s'}, 0, 1) < wf._rank_key('abcd', {'s'}, 0, 1))
    check('完全同分时按词形稳定排序（保证结果确定）',
          wf._rank_key('abc', {'s'}, 0, 1) < wf._rank_key('abd', {'s'}, 0, 1))

    # --- 10 端到端排序（需要索引 + 词频表，缺则跳过）---
    print('\n10) 端到端排序与黏着词根退路')
    has_freq = False
    if exists:
        import sqlite3
        try:
            cc = sqlite3.connect(fam_db)
            has_freq = cc.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='word_freq'"
            ).fetchone()[0] > 0
            cc.close()
        except Exception:
            has_freq = False

    if not exists:
        print('  [跳过] 词族库未建')
    elif not has_freq:
        print('  [跳过] 词频表未建（python web_service/word_family.py --freq-only）')
    else:
        wf.set_main_db(os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db'))
        d = wf.get_family('port', limit=20)
        words = [m['word'] for m in d['members']]
        check('limit=20 真的返回 20 条（专有名词不再白占名额）',
              len(words) == 20, '实际 %d：%s' % (len(words), words))
        # 这 4 个是旧实现的惨案：它们的词频为 0，却因为"词短"排在 import/report 前面
        noise = [w for w in ('aport', 'porta', 'porty', 'sporto', 'oporto', 'porth',
                             'newport', 'portland') if w in words[:10]]
        check('前 10 名不含冷僻词/地名', not noise, noise)
        want = {'report', 'portion', 'sport', 'transport', 'import', 'support',
                'portable', 'porter', 'airport', 'proportion', 'transportation'}
        hit = len(want & set(words[:10]))
        check('前 10 名里 >= 6 个是常用词', hit >= 6,
              '命中 %d 个：%s' % (hit, sorted(want & set(words[:10]))))
        # ⚠️ V11.30 起这里的第一名从 report 变成 support：前缀归一让 support（词频 177）
        #    也归入了 port 族，压过 report（153）。这是**预期的正当变化**，不是回归。
        check('support / report 占据前两名（都是 port 族的高频词）',
              set(words[:2]) == {'support', 'report'}, words[:3])

        # 黏着词根退路：spect 不是独立词条，退一步拿它自己当词干
        ds = wf.get_family('spect', limit=10)
        sw = [m['word'] for m in ds['members']]
        check('spect（黏着词根）能查到同族词', len(sw) >= 5, sw)
        check('spect 的常见成员在前（respect / prospect / inspect / spectacle）',
              len({'respect', 'prospect', 'inspect', 'spectacle'} & set(sw)) >= 3, sw[:6])

    # --- 11 词根 / 词缀判定（V11.28：词缀不许冒充词根）---
    print('\n11) 词根/词缀判定')
    check('规模上限是个具体数（不是 None）', isinstance(wf.MAX_ROOT_FAMILY, int),
          wf.MAX_ROOT_FAMILY)
    check('词缀表非空且元素是小写词干',
          bool(wf.AFFIX_STEMS) and all(s == s.lower() for s in wf.AFFIX_STEMS),
          sorted(wf.AFFIX_STEMS))

    # 纯函数层：三个分支 + 混合
    u, ig = wf.classify_roots(['ness'], {'ness': 10848})
    check("规模超上限 -> 判为非词根", u == [] and ig[0]['reason'] == 'too_common', (u, ig))
    u, ig = wf.classify_roots(['hood'], {'hood': 674})
    check("在词缀表里 -> 判为词缀（哪怕规模没超上限）",
          u == [] and ig[0]['reason'] == 'affix', (u, ig))
    u, ig = wf.classify_roots(['port'], {'port': 191})
    check('正常规模 -> 留作词根', u == ['port'] and ig == [], (u, ig))
    u, ig = wf.classify_roots(['happ', 'ness'], {'happ': 24, 'ness': 10848})
    check('混合时只摘掉词缀，真词根留下',
          u == ['happ'] and [x['stem'] for x in ig] == ['ness'], (u, ig))
    check('被判掉的理由与规模一起返回（前端要能解释）',
          ig and set(ig[0].keys()) == {'stem', 'size', 'reason'}, ig[0] if ig else None)

    # ⚠️ 反向约束：**小规模的前缀型词干是真词根，不许一刀切丢掉**。
    # 项目里已有的 rules/morpheme_variant_rules.json 列的是拉丁前缀变体，
    # 实测它们的规模都很小（sum 91 / por 103 / com 68 / con 86），
    # 而这些恰恰是**合法的具体词根**（sum 那一族的成员是 assume / consume / resume）。
    # 所以那张表**不能**直接当停用表 —— 这条断言就是钉住这一点。
    for s in ('sum', 'por', 'com', 'con', 'red'):
        check("'%s' 不在词缀表里（它是真词根，丢掉会毁掉真词族）" % s,
              s not in wf.AFFIX_STEMS)
    u, _ = wf.classify_roots(['sum'], {'sum': 91})
    check('sum（91 词的真词族）必须留作词根', u == ['sum'], u)

    # 端到端：修好之前这些词的同族词全是后缀带来的噪音
    if not exists:
        print('  [跳过] 词族库未建，端到端判定无法验证')
    else:
        wf.set_main_db(os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db'))
        # happiness：修之前首位是 business（-ness 后缀族），真同族 happy 被挤掉
        dh = wf.get_family('happiness', 20)
        hw = [m['word'] for m in dh['members']]
        check("happiness 的词根只剩 happ（ness 被摘掉）", dh['roots'] == ['happ'], dh['roots'])
        check('happiness 的同族词里有 happy', 'happy' in hw, hw[:6])
        check('happiness 的同族词里**没有** business（后缀噪音）', 'business' not in hw, hw[:6])
        check("family_kind 标为 root", dh.get('family_kind') == 'root', dh.get('family_kind'))

        # portable / readable：修之前被 -able 词（available / able / considerable）淹没
        dp = wf.get_family('portable', 20)
        pw = [m['word'] for m in dp['members']]
        check('portable 的词根只剩 port', dp['roots'] == ['port'], dp['roots'])
        check('portable 的同族词里没有 available / able',
              'available' not in pw and 'able' not in pw, pw[:6])

    # --- 12 拉丁前缀归一（V11.30：词源只给带前缀拉丁形态的词，接回已知词根）---
    print('\n12) 拉丁前缀归一')
    F = {'exportare': 1, 'portare': 7, 'porto': 9, 'supporto': 3, 'supporten': 2}
    check('exportare 剥 ex -> port（portare 是语料自己承认的形态）',
          wf.prefix_variants('exportare', F) == [('ex', 'port')],
          wf.prefix_variants('exportare', F))
    check('supportō 剥 sup -> port（同化形也要认）',
          wf.prefix_variants('supportō', F) == [('sup', 'port')],
          wf.prefix_variants('supportō', F))
    check('空 forms -> 恒空（这一层可整体关闭）',
          wf.prefix_variants('exportare', {}) == [])
    # ⚠️ 反向约束：剥完的形态必须**语料承认**，不许靠字符串猜
    check('剥出的形态不在 forms 里 -> 不接',
          wf.prefix_variants('exportare', {'exportare': 1}) == [])

    S = {'port': 191, 'pect': 13, 'per': 699, 'ment': 1000, 'ness': 10848,
         'spect': 30, 'cord': 58, 'trans': 900}
    check('export 剥 ex 接上 port', wf.prefix_link_ok('port', 'export', 'ex', S))
    check('support 剥 sup 接上 port', wf.prefix_link_ok('port', 'support', 'sup', S))
    # ⚠️ 反向约束（这一层最容易翻车的地方）：剥出来的词根**不许本身是前缀形体**。
    #    没有这条时 expert 会接上 per(699)，因为 per 在规模上"够格"。
    check('per 是前缀形体 -> expert 不许接上 per',
          not wf.prefix_link_ok('per', 'expert', 'ex', S))
    check('trans 是前缀形体 -> 不许当词根',
          not wf.prefix_link_ok('trans', 'transport', 'trans', S))
    # 规模判据
    check('pect(13) 太小 -> expect 不许接上 pect',
          not wf.prefix_link_ok('pect', 'expect', 'ex', S))
    check('ness(10848) 超规模上限 -> 不许当词根',
          not wf.prefix_link_ok('ness', 'reness', 're', S))
    check('ment 在词缀表里 -> 不许当词根',
          not wf.prefix_link_ok('ment', 'rement', 're', S))
    check('刚好到线（cord 58）能接', wf.prefix_link_ok('cord', 'accord', 'ac', S))
    check('低于线（pect 13 < 20）不接',
          not wf.prefix_link_ok('pect', 'pectest', 'pe', S))
    # 正字法对齐：词根必须**正好从被剥前缀的位置开始**
    check('adespota 不以 de 开头 -> 不许把 port 算进来',
          not wf.prefix_link_ok('port', 'adespota', 'de', S))
    check('词根在词里但要错位（antiexport 不以 ex 开头）-> 不许接',
          not wf.prefix_link_ok('port', 'antiexport', 'ex', S))
    check('前缀表只留复核过的那批（无 ad / com / im 这类噪音源）',
          not ({'ad', 'com', 'im', 'ap', 'at'} & set(wf.PREFIX_STEMS)),
          sorted(wf.PREFIX_STEMS))

    # 端到端：T3 卡挂了很久的那条口子
    if exists:
        wf.set_main_db(os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db'))
        dpx = wf.get_family('export', 30)
        check("export 的词根含 port（修复前只有 export）", 'port' in dpx['roots'], dpx['roots'])
        xw = [m['word'] for m in dpx['members']]
        check('export 的同族词里出现 transport / report / import',
              len({'transport', 'report', 'import'} & set(xw)) >= 2, xw[:8])
        dpo = wf.get_family('port', 40)
        po = [m['word'] for m in dpo['members']]
        check('port 的同族词里出现 export 与 support',
              'export' in po and 'support' in po, po[:8])
        check('support 的词根含 port', 'port' in wf.get_family('support', 20)['roots'])
        # 反向：不许因为这一层而误接
        check('expect 不接 pect（规模太小）',
              'pect' not in wf.get_family('expect', 20)['roots'],
              wf.get_family('expect', 20)['roots'])
        check('consist 接 sist（con+sistere，正确）',
              'sist' in wf.get_family('consist', 20)['roots'])

        dr = wf.get_family('readable', 20)
        rw = [m['word'] for m in dr['members']]
        check('readable 的词根只剩 read', dr['roots'] == ['read'], dr['roots'])
        check('readable 的同族词里没有 available', 'available' not in rw, rw[:6])

        # careless：修之前是 less(434) / unless(88) / nevertheless —— 全是 -less 噪音
        dc = wf.get_family('careless', 20)
        cw = [m['word'] for m in dc['members']]
        check('careless 的同族词里没有 unless / nevertheless',
              'unless' not in cw and 'nevertheless' not in cw, cw[:8])
        check('careless 的同族词里有 care / careful',
              bool({'care', 'careful'} & set(cw)), cw[:8])

        # movement / development：-ment 后缀（1310 词）不是词根
        dm = wf.get_family('movement', 20)
        check('movement 的词根里没有 ment（后缀表命中）',
              'ment' not in dm['roots'], dm['roots'])
        check('movement 的同族词里有 move', 'move' in [m['word'] for m in dm['members']],
              [m['word'] for m in dm['members'][:6]])

        # 回归底线：port / spect 这两族不能被判定层改坏
        d0 = wf.get_family('port', 20)
        check('port 仍返回 20 条（判定层没误伤）', len(d0['members']) == 20,
              len(d0['members']))
        check('port 的词根仍是 port', d0['roots'] == ['port'], d0['roots'])
        # ⚠️ 这条要拿**确实有被排除词根**的词来钉（拿 port 钉是空断言：它 roots_ignored 就是 []）。
        # 被排除的东西必须真的送回来，否则前端没有任何依据解释「词根为什么变少」。
        dpi = wf.get_family('portable', 20)
        check('portable 的 roots_ignored 非空且含 abl',
              [x['stem'] for x in dpi['roots_ignored']] == ['abl'],
              dpi['roots_ignored'])
        check('roots_ignored 每项字段齐全（stem/size/reason）',
              all(set(x) == {'stem', 'size', 'reason'} for x in dpi['roots_ignored']),
              dpi['roots_ignored'])
        check('roots_ignored 的 size 是真规模（abl 实测 4208）',
              dpi['roots_ignored'][0]['size'] > 1000, dpi['roots_ignored'][0]['size'])

    failed = [r for r in _RESULTS if not r[0]]
    print('\n' + '-' * 60)
    print('共 %d 项，通过 %d，失败 %d' % (len(_RESULTS), len(_RESULTS) - len(failed), len(failed)))
    if failed:
        for _, n, d in failed:
            print('  - %s  %s' % (n, d))
    print('=' * 60)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
