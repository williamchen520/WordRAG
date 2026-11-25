#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""美式读音音节切分（二档功能 ⑥）守卫 —— 自包含，不依赖 4.2GB 真库。

背景：V11.41 的 `us_pron.ipa_of()` 里本来就算出了音节边界（最大音节首那段循环），
但算完就丢掉，只留下一个整串 IPA。V11.123 要「按音节着色 + 高亮重音」，就得把那段
边界**暴露出来**。这里的核心风险不是切分算法（那是 V11.41 就有、已被 check_cmudict
守住的），而是**多写一份切分** —— 一旦 `ipa_of` 与 `syllables_of` 各算一套，
迟早对不上，而且对不上时用户看到的是「音标」和「音节条」互相矛盾。

所以本守卫查九件事：

  §0 **先做源码级断言**（铁律 1）：`ipa_of` 必须调用 `syllables_of`；`ONSETS`（最大
     音节首规则的唯一数据表）只许在 `_syllable_starts` 里被读；谁在这儿另写一份
     切分，本段直接判红 —— 后面的数值检查全都不用跑了；
  §1 拼接一致：`ipa_from_syllables(syllables_of(t))` 必须与 `ipa_of(t)` **逐字相同**；
  §2 音节数 == 元音数（多一个少一个都是错的切分）；
  §3 重音落点：primary/secondary 的**个数**必须等于 ARPAbet 里 `1`/`2` 的个数，
     且 `ˈ` 只出现在 primary 音节、`ˌ` 只在 secondary 音节；
  §4 最大音节首：`singer` 必须是 /ˈsɪŋ.ɚ/（NG 是 ŋ，英语里从不做音节首）；
  §5 词首辅音归属：`pterodactyl` 的 `p` 归第一音节，但重音符号仍落在 `t` 前
     （音节范围起点 ≠ 重音落点，这两件事在本音节上故意不同）；
  §6 双主重音照源保留：`ice-cream` 两个 `1` → 两个 primary（不擅自降成次重音）；
  §7 坏 token / 空读音必须抛 `ValueError`（不静默吐半截音节）；
  §8 **独立复算**：不调 `syllables_of` 自己数元音（硬编码 15 个元音基符），
     与 `len(syllables)` 对账 —— 防「用自己的输出验证自己」；
  §9 集成：真建一个临时 `cmudict.db`，走 `get_word()` 全链路，确认顶层
     `syllables` == `readings[0].syllables`、`syllable_count` 与之一致。

用法：
    python tests/check_us_syllables.py            # 本机可跑（不依赖真库）
"""
import io
import os
import re
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import us_pron  # noqa: E402

US_PRON = os.path.join(ROOT, 'web_service', 'us_pron.py')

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


def check(cond, msg):
    ok(cond, msg)
    print(('  PASS ' if cond else '  FAIL ') + msg)


# 15 个元音基符（**硬编码**：§8 要拿它独立数元音，不许 import 模块的 VOWELS 来数自己）
VOWEL_BASES = frozenset(['AA', 'AE', 'AH', 'AO', 'AW', 'AY', 'EH', 'ER', 'EY',
                         'IH', 'IY', 'OW', 'OY', 'UH', 'UW'])


def src_of(path):
    with io.open(path, encoding='utf-8', errors='replace', newline='') as fp:
        return fp.read()


def func_body(src, name):
    """粗切一个顶层函数的源码（到下一个顶层 `def ` 或文件尾）。够用且不依赖 AST 偏移。"""
    m = re.search(r'^def %s\(' % re.escape(name), src, re.M)
    if not m:
        return ''
    rest = src[m.end():]
    nxt = re.search(r'^def ', rest, re.M)
    return rest[:nxt.start()] if nxt else rest


# ══════════════════════════════════════════════════════════════ §0 源码级（铁律 1）

sec('§0 源码级：切分只许一份实现（ipa_of 必须复用 syllables_of）')
src = src_of(US_PRON)
body_ipa = func_body(src, 'ipa_of')
body_syll = func_body(src, 'syllables_of')
body_starts = func_body(src, '_syllable_starts')

check('syllables_of(' in body_ipa,
      '§0.1 ipa_of 的源码里出现 syllables_of( —— 它是拼接，不是另算一套')
check('_syllable_starts(' in body_syll,
      '§0.2 syllables_of 的源码里出现 _syllable_starts( —— 切分从那里来')
check(('ONSETS' in body_starts) and ('ONSETS' not in body_ipa) and ('ONSETS' not in body_syll),
      '§0.3 ONSETS（最大音节首规则的唯一数据表）只在 _syllable_starts 里被读；'
      'ipa_of / syllables_of 都不许再碰它')
# 逐元音走查是切分的骨架：这个循环若出现在 ipa_of 里，说明有人把切分又写了一遍
check('for k in range(' not in body_ipa,
      '§0.4 ipa_of 里没有 `for k in range(` —— 没有第二份「取最长合法音节首后缀」的循环')

if FAIL:
    print('\n§0 未通过：切分被写成了两份，后面的数值检查没有意义，提前退出。')
    print('\n' + '=' * 68)
    print('音节切分守卫：PASS %d / FAIL %d' % (PASS[0], len(FAIL)))
    sys.exit(1)

# ══════════════════════════════════════════════════════════════ §1~§7 纯函数

CASES = [
    'D IH1 K SH AH0 N EH2 R IY0',      # dictionary：主 + 次重音，4 音节
    'S IH1 NG ER0',                    # singer：NG 不作音节首
    'AY1 S K R IY1 M',                 # ice-cream：双主重音
    'P T EH1 R OW0 D AE2 K T AH0 L',   # pterodactyl：词首 p 归第一音节
    'B AE1 NG K',                      # bank：单音节
    'HH AE1 P IY0 N EH1 S',            # happiness：两个主重音
    'DH AH0', 'DH IY1',                # the 的两个变体
    'AH0', 'EY1',                      # 单音节退化用例
    'S T R IY1 T',                     # street：三辅音音节首
]

sec('§1 拼接一致 + 黄金值：syllables 拼出的 IPA 必须等于 V11.41 的原始转写')
# ⚠️ §1.1 是**自洽检查**（两条路都走模块，恒真风险高），单靠它挡不住「拼接被改」。
# 真正的判据是 §1.2 的**黄金值**：这些串是从 V11.41 的 ipa_of 逐字核对下来的，
# 写死在守卫里 —— 任何拼接/切分改动都必须让它们保持一致，否则就是转写回归。
GOLDEN = {
    'D IH1 K SH AH0 N EH2 R IY0': '/ˈdɪkʃəˌnɛɹi/',      # dictionary（实测值，见 docstring 订正）
    'S IH1 NG ER0': '/ˈsɪŋɚ/',                          # singer
    'AY1 S K R IY1 M': '/ˈaɪˈskɹim/',                   # ice-cream（双主重音）
    'P T EH1 R OW0 D AE2 K T AH0 L': '/pˈtɛɹoʊˌdæktəl/',  # pterodactyl
    'B AE1 NG K': '/ˈbæŋk/',                            # bank
    'HH AE1 P IY0 N EH1 S': '/ˈhæpiˈnɛs/',              # happiness
    'DH AH0': '/ðə/', 'DH IY1': '/ˈði/',                # the 的两个变体
    'AH0': '/ə/', 'EY1': '/ˈeɪ/',                       # 单音节退化
    'S T R IY1 T': '/ˈstɹit/',                          # street
}

bad = []
for c in CASES:
    toks = c.split()
    joined = us_pron.ipa_from_syllables(us_pron.syllables_of(toks))
    direct = us_pron.ipa_of(toks)
    if joined != direct:
        bad.append((c, joined, direct))
check(not bad, '§1.1 拼接 == 直取（自洽，必要但不足）%s'
      % ('' if not bad else '；不一致：%r' % (bad[:2],)))

bad = []
for c, want in GOLDEN.items():
    got = us_pron.ipa_of(c.split())
    if got != want:
        bad.append((c, want, got))
check(not bad, '§1.2 黄金值：11 组 IPA 与 V11.41 原始转写逐字相同%s'
      % ('' if not bad else '；不一致：%r' % (bad[:3],)))

sec('§2 音节数 == 元音数')
bad = []
for c in CASES:
    toks = c.split()
    n_v = sum(1 for t in toks if t.rstrip('012').upper() in VOWEL_BASES)
    n_s = len(us_pron.syllables_of(toks))
    if n_v != n_s:
        bad.append((c, n_v, n_s))
check(not bad, '§2.1 音节数处处等于元音数%s'
      % ('' if not bad else '；不等：%r' % (bad[:2],)))

sec('§3 重音落点：个数对得上、符号在正确的音节里')
bad = []
for c in CASES:
    toks = c.split()
    n_primary = sum(1 for t in toks if t.endswith('1'))
    n_secondary = sum(1 for t in toks if t.endswith('2'))
    sylls = us_pron.syllables_of(toks)
    got_p = sum(1 for s in sylls if s['stress'] == 'primary')
    got_s = sum(1 for s in sylls if s['stress'] == 'secondary')
    # 符号与档位必须一致：primary 带 ˈ、secondary 带 ˌ、none 两个都不带
    sym_bad = []
    for s in sylls:
        has_p = us_pron.STRESS_PRIMARY in s['ipa']
        has_s = us_pron.STRESS_SECONDARY in s['ipa']
        if s['stress'] == 'primary' and not has_p:
            sym_bad.append(('primary-but-no-mark', s['ipa']))
        if s['stress'] == 'secondary' and not has_s:
            sym_bad.append(('secondary-but-no-mark', s['ipa']))
        if s['stress'] == 'none' and (has_p or has_s):
            sym_bad.append(('none-but-has-mark', s['ipa']))
    if (n_primary, n_secondary) != (got_p, got_s) or sym_bad:
        bad.append((c, (n_primary, n_secondary), (got_p, got_s), sym_bad[:1]))
check(not bad, '§3.1 主/次重音个数与符号处处一致%s'
      % ('' if not bad else '；不符：%r' % (bad[:2],)))

sec('§4 最大音节首：singer 的 NG 不作音节首')
syl_singer = us_pron.syllables_of('S IH1 NG ER0'.split())
check([s['ipa'] for s in syl_singer] == ['ˈsɪŋ', 'ɚ'],
      "§4.1 singer == ['ˈsɪŋ', 'ɚ']（NG 留在第一音节，不是 ˈsɪ / ŋɚ）：%r"
      % ([s['ipa'] for s in syl_singer],))

sec('§5 词首辅音归属：pterodactyl 的 p 归第一音节，重音仍落在 t 前')
syl_ptero = us_pron.syllables_of('P T EH1 R OW0 D AE2 K T AH0 L'.split())
# 注意：R 是下一个音节的音节首（OW0 的 onset），所以第一音节只到 ɛ 为止 ——
# 整串仍是 /pˈtɛɹoʊˌdæktəl/，只是切在 ɛ|ɹ 之间。
check(syl_ptero and syl_ptero[0]['ipa'] == 'pˈtɛ',
      "§5.1 第一音节是 'pˈtɛ'（p 在前、ˈ 在 t 前、ɹ 归下一音节）：%r"
      % (syl_ptero[0]['ipa'] if syl_ptero else None,))
check([s['ipa'] for s in syl_ptero] == ['pˈtɛ', 'ɹoʊ', 'ˌdæk', 'təl'],
      "§5.2 四个音节是 ['pˈtɛ','ɹoʊ','ˌdæk','təl']：%r"
      % ([s['ipa'] for s in syl_ptero],))

sec('§6 双主重音照源保留：ice-cream 两个 primary')
syl_ice = us_pron.syllables_of('AY1 S K R IY1 M'.split())
check([s['stress'] for s in syl_ice] == ['primary', 'primary'],
      "§6.1 ice-cream 两个音节都是 primary（不降成次重音）：%r"
      % ([s['stress'] for s in syl_ice],))

sec('§7 坏输入必须抛 ValueError（不静默吐半截）')
raised_unknown = False
try:
    us_pron.syllables_of(['D', 'IH1', 'Q'])
except ValueError:
    raised_unknown = True
check(raised_unknown, '§7.1 未知音素 Q 抛 ValueError')
raised_empty = False
try:
    us_pron.syllables_of([])
except ValueError:
    raised_empty = True
check(raised_empty, '§7.2 空读音抛 ValueError')
# ipa_of 走同一条路，也必须抛（它是拼接，异常从 syllables_of 冒上来）
raised_ipa = False
try:
    us_pron.ipa_of(['ZZ'])
except ValueError:
    raised_ipa = True
check(raised_ipa, '§7.3 ipa_of 遇未知音素同样抛 ValueError（异常没被吞）')

sec('§8 独立复算：不调 syllables_of 自己数元音')
bad = []
for c in CASES:
    toks = c.split()
    n_v = sum(1 for t in toks if t.rstrip('012').upper() in VOWEL_BASES)
    # 独立断言：音首位置个数 == 元音数（_syllable_starts 的返回长度）
    spans = us_pron._syllable_starts(us_pron._parse_tokens(toks))
    if len(spans) != n_v:
        bad.append((c, n_v, len(spans)))
    # 音首位置必须严格递增（否则音节范围会重叠或倒退）
    onsets = [s[0] for s in spans]
    if onsets != sorted(set(onsets)):
        bad.append((c, 'onsets-not-increasing', onsets))
check(not bad, '§8.1 音首个数 == 元音数，且音首严格递增%s'
      % ('' if not bad else '；不符：%r' % (bad[:2],)))

# ══════════════════════════════════════════════════════════════ §9 集成（临时 CMUdict 库）

sec('§9 集成：真建临时 cmudict.db，走 get_word() 全链路')


def build_tmp_cmudict():
    d = tempfile.mkdtemp(prefix='cmudict_syll_')
    p = os.path.join(d, 'cmudict.db')
    conn = sqlite3.connect(p)
    try:
        conn.execute('CREATE TABLE pron (word TEXT NOT NULL, variant INTEGER NOT NULL,'
                     ' arpabet TEXT NOT NULL, phones INTEGER NOT NULL,'
                     ' PRIMARY KEY (word, variant))')
        conn.execute('CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)')
        conn.executemany(
            'INSERT INTO pron (word, variant, arpabet, phones) VALUES (?,?,?,?)',
            [('bank', 1, 'B AE1 NG K', 4),
             ('dictionary', 1, 'D IH1 K SH AH0 N EH2 R IY0', 9)])
        conn.executemany('INSERT INTO meta (key, value) VALUES (?,?)',
                         [('source', 'cmudict-test'), ('entries', '2'),
                          ('words', '2'), ('variants', '0')])
        conn.commit()
    finally:
        conn.close()
    return p


tmp_db = build_tmp_cmudict()
res = us_pron.get_word('bank', path=tmp_db)
check(bool(res.get('syllables')), '§9.1 bank 的顶层 syllables 非空：%r'
      % (res.get('syllables'),))
check(res.get('syllable_count') == len(res.get('syllables') or []),
      '§9.2 syllable_count == len(syllables)（%r vs %r）'
      % (res.get('syllable_count'), len(res.get('syllables') or [])))
check(res.get('syllables') == (res.get('readings') or [{}])[0].get('syllables'),
      '§9.3 顶层 syllables 与 readings[0].syllables 是同一份（不是各算一次）')
check(res.get('ipa') == us_pron.ipa_from_syllables(res.get('syllables') or []),
      '§9.4 顶层 ipa 与 syllables 拼出来的完全一致：%r' % (res.get('ipa'),))
check(isinstance(res.get('stress_labels'), dict)
      and set(res['stress_labels']) == {'primary', 'secondary', 'none'},
      '§9.5 stress_labels 三档齐全（文案由后端下发，前端不存表）')
check(bool(res.get('syllable_note')), '§9.6 syllable_note 有说明文字（切分来源可解释）')

res2 = us_pron.get_word('dictionary', path=tmp_db)
check(len(res2.get('syllables') or []) == 4,
      '§9.7 dictionary 切出 4 个音节：%r'
      % ([s['ipa'] for s in res2.get('syllables') or []],))

# 空响应形状必须与成功一致（否则前端每处都要多判一层）
res3 = us_pron.get_word('nonexistent-word', path=tmp_db)
check(res3.get('syllables') == [] and res3.get('syllable_count') == 0
      and isinstance(res3.get('stress_labels'), dict),
      '§9.8 no-entry 时空响应也带 syllables / syllable_count / stress_labels（形状一致）')

try:
    os.remove(tmp_db)
    os.rmdir(os.path.dirname(tmp_db))
except OSError:
    pass

# ══════════════════════════════════════════════════════════════ 收尾

print('\n' + '=' * 68)
print('音节切分守卫：PASS %d / FAIL %d' % (PASS[0], len(FAIL)))
if FAIL:
    for m in FAIL:
        print('  - ' + m)
sys.exit(0 if not FAIL else 1)
