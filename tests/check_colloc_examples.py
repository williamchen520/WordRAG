#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""搭配面板「真共现例句」（二档功能 ⑤）守卫 —— 自包含，不依赖 4.2GB 真库。

这条功能的全部价值在**一条否定规则**上：

    只含搭配词、不含中心词的句子，**不算**这对搭配的共现证据。

因为 WordNet 的例句挂在义项上，而搭配库（`collocations.db`）只存共现次数、没有原句。
两条数据一拼，很容易拼出「看起来有例句、其实是搭配词自己的义项例句」—— 那不是证据，
是编。所以本守卫的重点不是「能不能配上句子」，而是**拒得对不对**：

  §0 源码级先断言：`attach_examples` 必须**先按中心词**过滤、再逐项匹配搭配词，
     且用整词正则（`_phrase_re`）而不是裸 `in` —— 不满足就提前判红，不跑后面的用例；
  §1 真命中：同一句里既有中心词又有搭配词 → 必须挂上；
  §2 **拒掉只含中心词的句子**（`he cashed a check at the bank` 对搭配 `account` 不算）；
  §3 整词边界：`accountant` 不算命中 `account`，`banks` 不算命中 `bank`；
  §4 不分大小写，但**不认屈折**（说清这是有意的松紧口径）；
  §5 隐藏报数：`per_item` 截断时 `examples_hidden` > 0 且汇总 `hidden` 自洽；
  §6 去重：同一条句子重复出现只算一条；
  §7 统计自洽：`items_with_examples` / `examples_shown` 与逐项明细对得上；
  §8 端到端：真建一个最小 `oewn.db`，走 `oewn.get_examples()` → `attach_examples()`；
  §9 `get_examples` 的三态（not-found / no-examples / ok）与排序、跨义项去重。

用法：
    python tests/check_colloc_examples.py          # 本机可跑（不依赖真库）
"""
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import collocation           # noqa: E402
import oewn                  # noqa: E402

COLLOC_SRC = os.path.join(ROOT, 'web_service', 'collocation.py')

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


def ex(text, pos='noun', sense_no=1, gloss=''):
    """造一条 `oewn.get_examples()` 形状的例句。"""
    return {'pos': pos, 'pos_label': '名词', 'sense_no': sense_no,
            'head': '', 'gloss': gloss, 'text': text}


def make_oewn_db(path):
    """最小 `oewn.db`：只建 `get_examples` 需要的四张表（口径照契约原文）。"""
    conn = sqlite3.connect(path)
    conn.executescript(
        'CREATE TABLE meta (key TEXT NOT NULL PRIMARY KEY, value TEXT NOT NULL);'
        'CREATE TABLE sense (word TEXT NOT NULL, pos TEXT NOT NULL, ss_type TEXT NOT NULL,'
        '  lex_id INTEGER NOT NULL, sense_no INTEGER NOT NULL, head TEXT NOT NULL,'
        '  off INTEGER NOT NULL, sense_key TEXT NOT NULL, tag_cnt INTEGER NOT NULL,'
        '  PRIMARY KEY (word, pos, ss_type, lex_id, sense_no));'
        'CREATE TABLE synset (pos TEXT NOT NULL, off INTEGER NOT NULL,'
        '  lex_filenum INTEGER NOT NULL, ss_type TEXT NOT NULL, gloss TEXT NOT NULL,'
        '  PRIMARY KEY (pos, off));'
        'CREATE TABLE synset_example (pos TEXT NOT NULL, off INTEGER NOT NULL,'
        '  idx INTEGER NOT NULL, text TEXT NOT NULL, PRIMARY KEY (pos, off, idx));'
    )
    # `_open` 要求 meta 里有 lemmas（缺了会判 meta-broken:lemmas）
    conn.executemany('INSERT INTO meta VALUES (?, ?)', [
        ('lemmas', '3'), ('senses', '3'), ('synsets', '2'), ('examples', '3'),
        ('source', 'Open English WordNet'), ('license', 'CC BY 4.0'),
    ])
    # bank: 名词义项 1（金融） + 名词义项 2（河岸）；例句挂在 synset 上
    conn.executemany('INSERT INTO synset VALUES (?, ?, ?, ?, ?)', [
        ('n', 1000, 14, 'n', 'a financial institution'),
        ('n', 2000, 17, 'n', 'the shore of a river'),
    ])
    conn.executemany('INSERT INTO sense VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', [
        ('bank', 'n', 'n', 0, 2, 'bank', 2000, 'bank%1:17:00::', 4),
        ('bank', 'n', 'n', 0, 1, 'bank', 1000, 'bank%1:14:00::', 10),
    ])
    conn.executemany('INSERT INTO synset_example VALUES (?, ?, ?, ?)', [
        ('n', 1000, 1, 'he cashed a check at the bank'),
        ('n', 1000, 2, 'he opened a bank account at the branch'),
        ('n', 2000, 1, 'the river bank was muddy'),
    ])
    conn.commit()
    conn.close()


def main():
    sec('§0 自证（源码级）：先按中心词过滤，再逐项匹配搭配词，且用整词正则')
    # ⚠️ 放在最前。这条规则一旦被改成「只看搭配词」，§1/§2 的用例会一起变绿
    #    （因为多数句子都含搭配词），守卫就成了摆设 —— 必须在跑用例前先拦下。
    src = open(COLLOC_SRC, encoding='utf-8', newline='').read().replace('\r\n', '\n')
    body = src[src.index('def attach_examples('):]
    ok('head_re = _phrase_re(head)' in body,
       'attach_examples 应为中心词建正则（head_re = _phrase_re(head)）')
    ok('head_re.search(e[\'text\'])' in body or "head_re.search(e['text'])" in body,
       'attach_examples 应先用中心词过滤句子（head_re.search）')
    ok('sentences_with_head' in body,
       'attach_examples 应统计「含中心词的句子数」（否则看不出拒了多少）')
    ok('rx.search(e[\'text\'])' in body or "rx.search(e['text'])" in body,
       'attach_examples 应逐条用搭配词正则匹配')
    ok('EXAMPLE_RULE' in src, '规则文案 EXAMPLE_RULE 必须存在（前端要下发）')
    # 整词边界：不许用 `phrase in text` 这种裸子串判断
    ok('(?<![0-9A-Za-z])' in src,
       '_phrase_re 必须用「左右都不是字母数字」做整词边界（不许裸子串）')
    ok('re.escape(phrase)' in src, '_phrase_re 必须 re.escape（搭配词可能含 . - 空格）')
    if FAIL:
        print('   源码级断言未过，后续用例会失去意义，提前判红')
        print('\n' + '=' * 68)
        print('FAIL %d 项（PASS %d）' % (len(FAIL), PASS[0]))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('   先按中心词过滤 / 逐项匹配 / 整词边界 / re.escape 都在')

    sec('§1 真命中：同一句既含中心词又含搭配词')
    items = [{'word': 'account'}, {'word': 'river'}]
    stats = collocation.attach_examples(items, 'bank', [
        ex('he opened a bank account at the branch'),
        ex('the river bank was muddy'),
    ])
    ok(items[0]['examples'] == ['he opened a bank account at the branch'],
       '§1.1 bank+account 的句子应挂到 account 上：%r' % (items[0]['examples'],))
    ok(items[1]['examples'] == ['the river bank was muddy'],
       '§1.2 bank+river 的句子应挂到 river 上：%r' % (items[1]['examples'],))
    ok(stats['items_with_examples'] == 2, '§1.3 两条搭配都应拿到例句：%r' % (stats,))

    sec('§2 拒掉「只含中心词」的句子（本功能的立命之处）')
    items = [{'word': 'account'}]
    collocation.attach_examples(items, 'bank', [
        ex('he cashed a check at the bank'),       # 含 bank，不含 account
    ])
    ok(items[0]['examples'] == [],
       '§2.1 只含 bank 不含 account 的句子**不许**挂到 account 上：%r'
       % (items[0]['examples'],))
    ok(items[0]['examples_hidden'] == 0,
       '§2.2 被拒掉的句子不计入 examples_hidden（那是「命中后截断」的数）：%r'
       % (items[0]['examples_hidden'],))

    sec('§3 整词边界：派生/屈折不算命中')
    items = [{'word': 'account'}, {'word': 'bank'}]
    collocation.attach_examples(items, 'bank', [
        ex('the accountant checked the numbers'),   # accountant ≠ account
        ex('the banks were closed'),               # banks ≠ bank（原形）
    ])
    ok(items[0]['examples'] == [], '§3.1 accountant 不算命中 account：%r'
       % (items[0]['examples'],))
    ok(items[1]['examples'] == [],
       '§3.2 banks 不算命中 bank（不认屈折，口径有意如此）：%r'
       % (items[1]['examples'],))
    # 反证整词匹配不是「两侧都要标点」：句首/句末也要能命中
    items = [{'word': 'account'}]
    collocation.attach_examples(items, 'bank', [ex('bank account')])
    ok(items[0]['examples'] == ['bank account'],
       '§3.3 句首/句末的词（无标点）也必须命中：%r' % (items[0]['examples'],))

    sec('§4 不分大小写')
    items = [{'word': 'Account'}]
    collocation.attach_examples(items, 'Bank', [ex('The BANK ACCOUNT was frozen.')])
    ok(items[0]['examples'] == ['The BANK ACCOUNT was frozen.'],
       '§4.1 大小写不影响命中：%r' % (items[0]['examples'],))

    sec('§5 隐藏报数（per_item 截断）')
    items = [{'word': 'account'}]
    collocation.attach_examples(items, 'bank', [
        ex('a bank account one'), ex('a bank account two'), ex('a bank account three'),
    ], per_item=2)
    ok(len(items[0]['examples']) == 2, '§5.1 最多只留 per_item 条：%r'
       % (items[0]['examples'],))
    ok(items[0]['examples_hidden'] == 1,
       '§5.2 被截掉的条数必须报出来：%r' % (items[0]['examples_hidden'],))

    sec('§6 去重：同一条句子只算一条')
    items = [{'word': 'account'}]
    s = collocation.attach_examples(items, 'bank', [
        ex('bank account'), ex('bank account'), ex('Bank Account'),
    ])
    ok(items[0]['examples'] == ['bank account'],
       '§6.1 重复句子（含仅大小写不同）只留一条：%r' % (items[0]['examples'],))
    ok(s['examples_shown'] == 1, '§6.2 examples_shown 只数去重后的：%r' % (s,))

    sec('§7 统计自洽')
    items = [{'word': 'account'}, {'word': 'river'}, {'word': 'loan'}]
    s = collocation.attach_examples(items, 'bank', [
        ex('he opened a bank account'), ex('the river bank was muddy'),
        ex('he cashed a check at the bank'),      # 只含 bank，必然被拒
    ])
    manual_items = sum(1 for it in items if it['examples'])
    manual_shown = sum(len(it['examples']) for it in items)
    ok(s['items_total'] == 3, '§7.1 items_total：%r' % (s,))
    ok(s['sentences_scanned'] == 3, '§7.2 sentences_scanned：%r' % (s,))
    ok(s['sentences_with_head'] == 3,
       '§7.3 sentences_with_head（三条都含 bank）：%r' % (s,))
    ok(s['items_with_examples'] == manual_items,
       '§7.4 items_with_examples 与逐项明细一致：%r vs %r' % (s['items_with_examples'], manual_items))
    ok(s['examples_shown'] == manual_shown,
       '§7.5 examples_shown 与逐项明细一致：%r vs %r' % (s['examples_shown'], manual_shown))
    ok(s['rule'] == collocation.EXAMPLE_RULE,
       '§7.6 rule 文案必须随统计一起下发（前端不存第二份）：%r' % (s.get('rule'),))
    ok(items[2]['examples'] == [], '§7.7 loan 一条都没命中：%r' % (items[2]['examples'],))

    sec('§8 端到端：真 oewn.db → get_examples() → attach_examples()')
    tmp = tempfile.mkdtemp(prefix='colloc_ex_')
    dbp = os.path.join(tmp, 'oewn.db')
    make_oewn_db(dbp)
    try:
        got = oewn.get_examples('bank', path=dbp)
        ok(got['available'] is True and got['found'] is True,
           '§8.1 get_examples 应可用且有结果：%r' % (got.get('reason'),))
        ok(got['total'] == 3, '§8.2 三条例句（跨两个义项）：%r' % (got['total'],))
        ok(got['examples'][0]['sense_no'] == 1,
           '§8.3 排序按 sense_no（义项 1 在前）：%r'
           % ([e['sense_no'] for e in got['examples']],))
        ok(all(e['pos_label'] for e in got['examples']),
           '§8.4 词性中文标签必须由 pos_norm 给出：%r'
           % ([e['pos_label'] for e in got['examples']],))
        items = [{'word': 'account'}, {'word': 'river'}]
        s2 = collocation.attach_examples(items, 'bank', got['examples'])
        ok(items[0]['examples'] == ['he opened a bank account at the branch'],
           '§8.5 端到端命中 account：%r' % (items[0]['examples'],))
        ok(items[1]['examples'] == ['the river bank was muddy'],
           '§8.6 端到端命中 river：%r' % (items[1]['examples'],))
        ok(s2['items_with_examples'] == 2,
           '§8.7 端到端两条都有例句：%r' % (s2,))
    finally:
        try:
            os.remove(dbp)
            os.rmdir(tmp)
        except OSError:
            pass

    sec('§9 get_examples 的三态与去重')
    tmp = tempfile.mkdtemp(prefix='colloc_ex2_')
    dbp = os.path.join(tmp, 'oewn.db')
    make_oewn_db(dbp)
    try:
        nt = oewn.get_examples('zzzzzz', path=dbp)
        ok(nt['found'] is False and nt['reason'] == 'not-found',
           '§9.1 词不在库里 → not-found：%r' % (nt.get('reason'),))
        # 造一个「词在库里但义项都没例句」的 synset
        conn = sqlite3.connect(dbp)
        conn.execute("INSERT INTO synset VALUES ('n', 3000, 20, 'n', 'no example here')")
        conn.execute("INSERT INTO sense VALUES ('lonely', 'n', 'n', 0, 1, 'lonely',"
                     " 3000, 'lonely%1:00:00::', 0)")
        conn.commit()
        conn.close()
        ne = oewn.get_examples('lonely', path=dbp)
        ok(ne['found'] is False and ne['reason'] == 'no-examples',
           '§9.2 词在、义项无例句 → no-examples（不是 not-found）：%r'
           % (ne.get('reason'),))
        ok(ne['available'] is True,
           '§9.3 no-examples 时库本身仍是可用的（available=True）：%r' % (ne,))
        # 库不存在 → 不可用
        miss = oewn.get_examples('bank', path=os.path.join(tmp, 'nope.db'))
        ok(miss['available'] is False and miss['found'] is False,
           '§9.4 库不存在 → available=False：%r' % (miss,))
        # 空响应的键集合要与**成功**响应一致（否则前端每处都要多判一层）
        ok(set(got.keys()) == set(miss.keys()),
           '§9.5 空响应与成功响应键集合一致：成功 %r vs 空 %r'
           % (sorted(got.keys()), sorted(miss.keys())))
    finally:
        try:
            os.remove(dbp)
            os.rmdir(tmp)
        except OSError:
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
