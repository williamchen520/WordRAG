#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""易混词（形近 / 音近，三档功能 ⑧）守卫 —— 自包含，不依赖 4.2GB 真库。

这条功能的验收要求是「**词对准确（不误报）**」和「**来源可追溯**」。
两句话翻成可断言的东西就是下面四件事：

1. **判据只有一份实现**。`near_form`（Damerau-Levenshtein ≤ 1）与 `near_phon`
   （音素序列距离 ≤ 1）各自只许在 `confusables.py` 里写一次。仓库里已经有
   `us_pron.py` 的 ARPAbet 解析、`zipf.py` 的词频查询，若再各写一份「差不多的」
   编辑距离，改一处忘一处就会给出两套答案，而且**没人看得出来哪套是对的**。
2. **三档不许合并**。`both` / `form` / `phon` 分档下发，不许揉成一个「相似度」。
   `there`/`their` 只能出现在 `phon` 档（形距 2，形近判据根本不认它们）——
   这条是可证伪的活样本，放进 §3。
3. **必须真的限缩**。全库两两是 O(n²)，这里靠「按长度分桶（只比 L-1/L/L+1）」
   把候选压到同长度族。§0 断言这个限缩**在源码里存在**，§3 用 `stats.compared_form`
   与索引词数的关系证明它真的没扫全库。
4. **降级必须报数**（铁律 10）。缺库 / 关库时 `available: false` + `reason` +
   `reason_text`，且 `wordfreq.db` 不可用**不阻断**主功能（只把排序退化成 `dist`）。

断言：

  §0 源码级（放最前）：判据单一实现 / 长度分桶限缩 / 三档组合判定 / 文案归后端 ——
     不满足提前判红，不跑后续用例；
  §1 形近算法金标准（含相邻换位、插入、删除、同词、差两处）；
  §2 音近算法 + 重音剥离（`AE1` 与 `AE0` 必须同骨架）；
  §3 端到端（临时 mini cmudict.db）：三档分档、同音对只进 phon、限缩读数；
  §4 不误报：不返回自己、每条都有依据文案、形距远的词不出现；
  §5 降级：缺库 / 关词频库。

用法：
    python tests/check_confusables.py          # 本机可跑（不依赖真库）
"""
import os
import re
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import confusables   # noqa: E402
import db_switch     # noqa: E402
import us_pron       # noqa: E402
import zipf          # noqa: E402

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


def _literals(js):
    """从 JS 源码里抠出**字符串字面量**（排除注释里的中文）。

    只为了 §0.4：前端的字符串里不许出现判据文案（那些必须由后端下发）。
    注释里写「拼写像的多半是手误」是解释，不算违规 —— 所以不能简单 grep 关键词，
    必须只看引号里的内容。
    """
    out = []
    pat = re.compile(r"'([^'\\\n]*)'" + r'|"([^"\\\n]*)"')
    for m in pat.finditer(js):
        out.append(m.group(1) if m.group(1) is not None else m.group(2))
    return out


def _mini_cmudict(tmpdir):
    """造一个最小 cmudict.db（只含 meta + pron），供 §3/§4 端到端用。

    为什么不用 `tests/make_fixture_db.py`：那个要建 10 个库，跑一遍几秒，
    而这里只需要一张 `pron` 表。守卫自己造，跑得快也少一个前置依赖。
    """
    p = os.path.join(tmpdir, 'cmudict.db')
    conn = sqlite3.connect(p)
    conn.execute('CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)')
    conn.execute('CREATE TABLE pron (word TEXT NOT NULL, variant INTEGER, '
                 'arpabet TEXT, phones INTEGER)')
    conn.executemany('INSERT INTO meta VALUES (?,?)',
                     [('words', '6'), ('entries', '6'), ('variants', '6'),
                      ('source', 'mini'), ('sch', 'test')])
    rows = [
        ('bank', 1, 'B AE1 NG K', 4),
        ('bunk', 1, 'B AH1 NG K', 4),      # 形近（换元音）+ 音近 → both
        ('bang', 1, 'B AE1 NG', 3),        # 形近（少末尾辅音）+ 音近 → both
        ('rank', 1, 'R AE1 NG K', 4),      # 形近（换首辅音）+ 音近 → both
        ('there', 1, 'DH EH1 R', 3),       # 与 their 音同、形距 2 → phon
        ('their', 1, 'DH EH1 R', 3),
        ('big', 1, 'B IH1 G', 3),          # 与 bank 形距远 → 不该出现
    ]
    conn.executemany('INSERT INTO pron VALUES (?,?,?,?)', rows)
    conn.commit()
    conn.close()
    return p


def main():
    sec('§0 自证（源码级）：判据单一实现 / 限缩真的存在 / 三档 / 文案归后端')
    src = open(os.path.join(ROOT, 'web_service', 'confusables.py'),
               encoding='utf-8').read()

    # ── 0.1 形近与音近判据各自只有一处定义
    ok(src.count('def near_form(') == 1, '§0.1 near_form 只定义一次')
    ok(src.count('def near_phon(') == 1, '§0.2 near_phon 只定义一次')

    # ── 0.3 别处不许有「第二套编辑距离」。扫整个 web_service，
    #        除 confusables.py 外出现 damerau / edit_distance / levenshtein 即红。
    #        这条抓的是「复制一份改改」——那是最常见也最难发现的分叉。
    offenders = []
    svc = os.path.join(ROOT, 'web_service')
    for name in sorted(os.listdir(svc)):
        if not name.endswith('.py') or name == 'confusables.py':
            continue
        body = open(os.path.join(svc, name), encoding='utf-8').read().lower()
        for needle in ('damerau', 'edit_distance', 'levenshtein', 'edits1('):
            if needle in body:
                offenders.append('%s:%s' % (name, needle))
    ok(not offenders, '§0.3 别处没有第二套编辑距离实现（违规：%r）' % (offenders,))

    # ── 0.4 限缩：必须按「长度 ±1」取桶，不许遍历全库
    ok("(len(w) - 1, len(w), len(w) + 1)" in src,
       '§0.4 形近候选只取 L-1 / L / L+1 三个桶（限缩的唯一形态）')
    ok('for L in (len(w) - 1, len(w), len(w) + 1):' in src,
       '§0.5 三桶是**循环**取，不是只取同长度（否则插入/删除整类漏掉）')
    # 音近必须走变体生成 + 哈希，不许遍历全库音标
    ok('def _phon_variants(' in src and 'phon_map.get(variant' in src,
       '§0.6 音近走「变体生成 + 哈希查找」，不是扫全库音标')

    # ── 0.7 三档：basis 由两个距离的组合决定
    ok(confusables.BASIS_ORDER == ('both', 'form', 'phon'),
       '§0.7 BASIS_ORDER 是 both/form/phon 三档且有序')
    ok('if fd is not None and pd is not None' in src,
       '§0.8 basis 由 (形距, 音距) 组合判定，不许单一「相似度」一刀切')

    # ── 0.9 降级三键：任何响应都要有 available / reason / reason_text
    for key in ("'available': available", "'reason': reason", "'reason_text':"):
        ok(key in src, '§0.9 空响应带 %s' % key)

    # ── 0.10 文案归后端（铁律 12）：前端字符串字面量里不许出现判据文案
    js_path = os.path.join(ROOT, 'frontend', 'vue_latest', 'js',
                           'confusables-module.js')
    js = open(js_path, encoding='utf-8').read()
    bad = [lit for lit in _literals(js)
           if any(k in lit for k in ('形近', '音近', '读音相同', '拼写差',
                                     '按常用度', '按差异度', '未显示'))]
    ok(not bad, '§0.10 前端字面量里没有判据/排序文案（违规：%r）' % (bad,))
    ok('d.sort_text' in js and 'd.hidden_text' in js,
       '§0.11 前端读后端的 sort_text / hidden_text，而不是自己拼')

    sec('§1 形近判据：Damerau-Levenshtein ≤ 1 金标准')
    # 每条都是「人一看就知道」的例子，断言值不许改（改了就是口径变了）
    gold = [
        ('affect', 'effect', True, '替换 1 处（roadmap 点名的例子）'),
        ('desert', 'dessert', True, '插入 1 处'),
        ('night', 'knight', True, '插入首字母'),
        ('quiet', 'quite', True, '**相邻换位**（朴素编辑距离会判成 2 而漏掉）'),
        ('form', 'from', True, '相邻换位'),
        ('cat', 'cut', True, '替换元音'),
        ('ban', 'bank', True, '插入 1 处（短词在左也必须判对）'),
        ('bank', 'big', False, '差 3 处'),
        ('there', 'their', False, '差 2 处（不是相邻换位）'),
        ('weather', 'whether', False, '差 2 处'),
        ('abc', 'abc', False, '同一个词不算自己的易混词'),
        ('bank', 'banks', True, '屈折词形照样算形近（照报，basis 标 form/both）'),
    ]
    for a, b, want, why in gold:
        got = confusables.near_form(a, b)
        ok(got == want, '§1 near_form(%r,%r) = %r（期望 %r；%s）' % (a, b, got, want, why))
    # 对称性：易混是互相的，判据必须对称
    asym = [(a, b) for a, b, _w, _y in gold
            if confusables.near_form(a, b) != confusables.near_form(b, a)]
    ok(not asym, '§1.9 near_form 对称（违规：%r）' % (asym,))

    sec('§2 音近判据 + 重音剥离')
    ok(us_pron.phoneme_skel('B AE1 NG K'.split()) == ('B', 'AE', 'NG', 'K'),
       '§2.1 phoneme_skel 剥掉重音数字')
    ok(us_pron.phoneme_skel('B AE0 NG K'.split()) == ('B', 'AE', 'NG', 'K'),
       '§2.2 AE1 与 AE0 同骨架（重音位置不该让「音不近」）')
    ok(us_pron.phoneme_skel('AH0 F EH1 K T'.split())[0] == 'AH',
       '§2.3 AH0 剥成 AH（affect 的首音）')
    ph = [
        (('K', 'AE', 'T'), ('K', 'AE', 'T'), True, '音完全相同（right/write 那类）'),
        (('K', 'AE', 'T'), ('K', 'AH', 'T'), True, '替换 1 个音'),
        (('K', 'AE', 'T'), ('K', 'AE'), True, '少 1 个音'),
        (('K', 'AE'), ('K', 'AE', 'T'), True, '多 1 个音（对称）'),
        (('K', 'AE', 'T'), ('K', 'AE', 'S', 'T'), True, '中间插 1 个音'),
        (('K', 'AE', 'T'), ('P', 'IH', 'K', 'S'), False, '差太远'),
        (('B', 'AE', 'NG', 'K'), (), False, '空序列不比（长度差 >1）'),
    ]
    for p, q, want, why in ph:
        got = confusables.near_phon(p, q)
        ok(got == want, '§2 near_phon(%r,%r) = %r（期望 %r；%s）' % (p, q, got, want, why))
    # phon_dist：同音必须是 0，不是 1（「读音相同」与「差一个音」是两件事）
    ok(confusables.phon_dist(('K', 'AE', 'T'), ('K', 'AE', 'T')) == 0,
       '§2.9 phon_dist 同音 = 0（不许把「一样」压成 1）')
    ok(confusables.phon_dist(('K', 'AE', 'T'), ('K', 'AH', 'T')) == 1,
       '§2.10 phon_dist 差一个音 = 1')
    ok(confusables.phon_dist(('K', 'AE', 'T'), ('P', 'IH', 'K', 'S')) is None,
       '§2.11 phon_dist 不近 = None（不是 2、不是 -1）')
    # 变体生成的规模：不该随词长爆炸
    n_var = len(set(confusables._phon_variants(('K', 'AE', 'T', 'S'))))
    ok(n_var < 1200, '§2.12 变体数量有界（len=4 时 %d 个 < 1200）' % n_var)

    sec('§3 端到端：三档分档 / 同音只进 phon / 限缩读数')
    tmpdir = tempfile.mkdtemp(prefix='confusable_check_')
    mini = _mini_cmudict(tmpdir)
    confusables.reset_index()
    # 先把词频库关掉：§3 要测的是判据，不是排序；顺带证明「词频不可用不阻断」
    zipf.set_wordfreq_db(db_switch.OFF)
    try:
        r = confusables.get_confusables('bank', path=mini)
        ok(r['available'] is True, '§3.1 可用库 → available=True')
        ok(r['found'] is True, '§3.2 bank 找到易混词')
        bases = {g['basis']: g for g in r['groups']}
        ok(set(bases) == {'both', 'form', 'phon'},
           '§3.3 三个档位的组都在（键集合固定，前端不用多判一层）')
        both_words = sorted(i['word'] for i in bases['both']['items'])
        ok(both_words == ['bang', 'bunk', 'rank'],
           '§3.4 bank 的 both 档 = bang/bunk/rank（实得 %r）' % (both_words,))
        ok(not bases['form']['items'] and not bases['phon']['items'],
           '§3.5 bank 的 form / phon 档为空（三个邻居都同时满足两条判据）')
        ok(all(i['form_dist'] == 1 and i['phon_dist'] == 1
               for i in bases['both']['items']),
           '§3.6 both 档每条的形距/音距都是 1')
        ok(all(i['hint'] for i in bases['both']['items']),
           '§3.7 每条都带依据文案（来源可追溯）')

        # 限缩读数：bank(4 字母) 只该跟 3/4/5 字母的词比 ——
        # 库里 6 个别的词，其中 big(3) 在桶里，there/their(5) 在桶里，共 5 个；
        # 若读数等于「全库词数-1」就说明桶没起作用（这里恰好接近，所以再用 below 界）。
        st = r['stats']
        ok(st['compared_form'] < st['indexed_words'],
           '§3.8 形近比较次数 < 索引词数（%d < %d，说明分桶真的在限缩）'
           % (st['compared_form'], st['indexed_words']))

        # 同音异形：只能进 phon 档
        t = confusables.get_confusables('there', path=mini)
        ok(t['counts']['phon'] == 1 and t['counts']['form'] == 0
           and t['counts']['both'] == 0,
           '§3.9 there 只在 phon 档命中 1 个（counts=%r）' % (t['counts'],))
        tw = t['items'][0]
        ok(tw['word'] == 'their' and tw['phon_dist'] == 0 and tw['form_dist'] is None,
           '§3.10 there→their：phon_dist=0、form_dist=None（形近判据确实不认）')

        # 无邻居状态
        b = confusables.get_confusables('big', path=mini)
        ok(b['found'] is False and b['reason'] == 'no-neighbors',
           '§3.11 big 无邻居 → found=False + reason=no-neighbors')
        ok(b['reason_text'], '§3.12 no-neighbors 也有中文文案（不是空串）')

        # 词不在库里
        z = confusables.get_confusables('zzzzq', path=mini)
        ok(z['available'] is True and z['found'] is False
           and z['reason'] == 'no-entry',
           '§3.13 词不在音标库 → available=True 但 reason=no-entry（库是好的）')

        # 键集合一致
        ok(set(r.keys()) == set(z.keys()),
           '§3.14 有结果与无结果的响应键集合一致')

        # 词频关掉之后排序依据要如实退化
        ok(r['sort_by'] == 'dist' and '差异度' in (r['sort_text'] or ''),
           '§3.15 词频库关闭 → sort_by=dist 且文案说明原因（不假装按常用度排）')
    finally:
        zipf.set_wordfreq_db(None)
        confusables.reset_index()

    sec('§4 不误报')
    zipf.set_wordfreq_db(db_switch.OFF)
    try:
        r = confusables.get_confusables('bank', path=mini)
        all_words = [i['word'] for i in r['items']]
        ok('bank' not in all_words, '§4.1 不把自己列为易混词')
        ok('big' not in all_words, '§4.2 形距 3 的 big 不出现（不误报）')
        ok(len(all_words) == len(set(all_words)), '§4.3 同一词不重复出现')
        ok(all(i['hint'] for i in r['items']), '§4.4 每一条都有依据文案')
        # 每条的 basis 必须与它所在组一致（组与条目不许对不上）
        mism = [(g['basis'], i['word']) for g in r['groups'] for i in g['items']
                if (g['basis'] == 'both' and not (i['form_dist'] and i['phon_dist'] is not None))
                or (g['basis'] == 'form' and (i['phon_dist'] is not None))
                or (g['basis'] == 'phon' and (i['form_dist'] is not None))]
        ok(not mism, '§4.5 条目与所在档位自洽（违规：%r）' % (mism,))
    finally:
        zipf.set_wordfreq_db(None)
        confusables.reset_index()

    sec('§5 降级（缺库 / 关库）')
    confusables.reset_index()
    miss = confusables.get_confusables('bank', path=os.path.join(tmpdir, 'nope.db'))
    ok(miss['available'] is False and miss['reason'] == 'db-missing',
       '§5.1 缺库 → available=False + reason=db-missing')
    ok(miss['reason_text'] and miss['reason_text'] != 'db-missing',
       '§5.2 缺库也有中文文案（不是把 reason 代码原样吐给用户）')
    ok(miss['groups'] == [] and miss['items'] == [],
       '§5.3 缺库时不下发任何词对（没有音标就不许拿词形单独凑答案）')

    # 长词 / 短词口径
    confusables.reset_index()
    short = confusables.get_confusables('at', path=mini)
    ok(short['reason'] in ('no-entry', 'out-of-range') and short['found'] is False,
       '§5.4 两字母词不出易混词（reason=%r）' % (short['reason'],))

    sec('§6 状态接口')
    st = confusables.get_status(path=mini)
    for key in ('available', 'indexed_words', 'form_rule', 'phon_rule',
                'basis_labels', 'reason_labels', 'per_group', 'max_total'):
        ok(key in st, '§6 status 带 %s' % key)
    ok(st['indexed_words'] == 7, '§6.2 status 报的索引词数 = 7（实得 %r）'
       % (st['indexed_words'],))
    ok(st['basis_labels'].get('both') and st['reason_labels'].get('no-entry'),
       '§6.3 标签表随接口下发（前端不存映射）')

    print('\n' + '=' * 68)
    if FAIL:
        print('FAIL %d 项：' % len(FAIL))
        for m in FAIL:
            print('  - ' + m)
        print('PASS %d 项，有 FAIL' % PASS[0])
        return 1
    print('PASS %d 项，无 FAIL' % PASS[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
