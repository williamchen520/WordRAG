#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""CMUdict → `data/cmudict.db`（V11.41）

对应 `docs/EXTERNAL_DATA_SOURCES.md` §3.6 / §5 建议接入顺序的**第 6 步（3.6）**。
一句话：给「音标」这块补**第二套体系** —— 主库的 IPA 只有 5.88%，ECDICT 那份以英式为主，
CMUdict 是**美式 ARPAbet**。

**为什么建独立小库**（ARCHITECTURE §5 规则 11 的四问，与 ecdict / oewn 同一答案）：
  ① 键是**词形文本**（`word`），不是 `word_id`；
  ② 查询路径「查一个词 → 取它的美式读音」不需要与 4.5 GB 主库 JOIN；
  ③ 可整库重建 / 换源 / 删除，一条不碰主库；
  ④ 坏了只影响「美式音标」这一行。

**源文件的四个真实形态**（都先量出来才写代码，见 §3.6 订正块）：
  1. **行内有 `#` 注释**（22 行：`# foreign french` / `# place, danish`）——
     不剥掉会把 `french` / `danish` 当音素，音素表就从 69 种涨到 84 种。
     剥掉后正好 **69 = 15 元音 × 3 重音 + 24 辅音**，一个不多一个不少。
  2. **词形已全小写、无空格**（126,052 个词形里 0 个大写、0 个空格），
     带标点的 8,559 个（撇号 7,478 / 连字符 1,012 / 点 114）。
  3. **变体用 `word(2)` 后缀**（9,114 条）—— 这是「同一个词的另一种读音」，
     不是另一个词。剥掉后缀归并，`variant` 从 0 开始编号。
  4. **重音只有三级**（1 主 / 2 次 / 0 弱）：1,518 条首读音有两个 `1`（复合词），
     8 条一个重音数字都没有（`hmm` / `sh` / `ths`）。

**两条硬规矩**：
  1. **不做词形归一化**。实测「连字符→空格」反而**少**命中 206 个主库词
     （主库多词词形用连字符，如 `able-bodied`），「去结尾点」少 56 个。
     源本身就是小写，唯一要动的是把 `(n)` 变体后缀剥掉。
  2. **未知音素不许静默丢**。任何一个 token 不在 `us_pron.ARPABET_TOKENS` 里，
     这一行进 `bad_rows` 计数并打印样例 —— 宁可少一行并报数，也不许存一个
     转写时会炸 / 会吐出半个音标的行。

用法：
    python data_processing/build_cmudict.py                      # 干跑，只报数
    python data_processing/build_cmudict.py --apply               # 写 data/cmudict.db
    python data_processing/build_cmudict.py --dict /tmp/cmudict.dict --apply

CMUdict 不随仓库分发（`data/` 已 gitignore）。下载命令见
`docs/EXTERNAL_DATA_SOURCES.md` §7（3,618,488 B）。
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
import us_pron  # noqa: E402  音素表 / 音首表 / 方案的唯一出处

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

DEFAULT_DICT = os.path.join(ROOT, 'data', 'sources', 'cmudict.dict')

# `word(2)` / `word(12)` → 基词 + 变体号
_VARIANT = re.compile(r'^(.+)\((\d+)\)$')
# 词形允许的字符：小写字母 + 撇号 + 连字符 + 点（`a.d.` / `u.s.`）
_WORD_OK = re.compile(r"^[a-z'.\-]+$")

DDL = """
CREATE TABLE pron (
    word    TEXT NOT NULL,
    variant INTEGER NOT NULL,
    arpabet TEXT NOT NULL,
    phones  INTEGER NOT NULL,
    PRIMARY KEY (word, variant)
) WITHOUT ROWID;

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
"""


def parse_line(line):
    """一行 → `(word, variant, tokens)`；剥 `#` 注释、剥 `(n)` 变体后缀。"""
    s = line.strip()
    if not s:
        return None
    commented = '#' in s
    if commented:
        s = s.split('#', 1)[0].strip()
        if not s:
            return None
    parts = s.split()
    if len(parts) < 2:
        return None
    raw_word, tokens = parts[0], parts[1:]
    m = _VARIANT.match(raw_word)
    if m:
        word, variant = m.group(1), int(m.group(2)) - 1
    else:
        word, variant = raw_word, 0
    return word, variant, tokens, commented


def read_dict(path):
    """一遍扫完。返回 (行列表, 统计)。"""
    rows = []
    stat = Counter()
    seen = Counter()
    bad_samples = []
    stress_of_first = {}
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        for line in f:
            stat['总行'] += 1
            got = parse_line(line)
            if got is None:
                if line.strip():
                    stat['坏行（无法分词）'] += 1
                continue
            word, variant, tokens, commented = got
            if commented:
                stat['带 # 注释的行'] += 1
            stat['条目'] += 1
            if not _WORD_OK.match(word):
                stat['坏行（词形字符）'] += 1
                if len(bad_samples) < 5:
                    bad_samples.append(word)
                continue
            bad = [t for t in tokens if t not in us_pron.ARPABET_TOKENS]
            if bad:
                stat['坏行（未知音素）'] += 1
                if len(bad_samples) < 5:
                    bad_samples.append('%s:%r' % (word, bad[:3]))
                continue
            seen[(word, variant)] += 1
            rows.append((word, variant, ' '.join(tokens), len(tokens)))
            if variant == 0:
                stress_of_first[word] = tokens

    dup = sum(1 for _k, c in seen.items() if c > 1)
    stat['重复(word,variant)'] = dup
    stat['词形'] = len({r[0] for r in rows})
    stat['变体行'] = sum(1 for r in rows if r[1] > 0)
    stat['双主重音'] = sum(
        1 for tok in stress_of_first.values()
        if sum(1 for t in tok if t.endswith('1')) > 1)
    stat['无重音数字'] = sum(
        1 for tok in stress_of_first.values()
        if not any(t[-1:].isdigit() for t in tok))
    stat['首读音套数最多的词'] = max(
        (c for c in Counter(r[0] for r in rows).values()), default=0)
    stat['_bad_samples'] = bad_samples
    return rows, stat


def sha256_of(path):
    h = hashlib.sha256()
    with io.open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def write_db(rows, out_path, meta):
    tmp = out_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(tmp)
    try:
        conn.executescript(DDL)
        conn.executemany(
            'INSERT OR REPLACE INTO pron (word, variant, arpabet, phones) VALUES (?,?,?,?)',
            rows)
        conn.executemany('INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)',
                         sorted(meta.items()))
        conn.commit()
        conn.execute('ANALYZE')
        conn.commit()
    finally:
        conn.close()
    os.replace(tmp, out_path)


def emit_structured(dict_path, out_path):
    """CMUdict 每行的词形 / 变体号 / 音素 token 数组，无损写成 JSONL。"""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    n = 0
    with io.open(dict_path, 'r', encoding='utf-8', newline='') as f, \
            io.open(out_path, 'w', encoding='utf-8') as out:
        for line in f:
            s = line.strip()
            if not s:
                continue
            commented = '#' in s
            if commented:
                s = s.split('#', 1)[0].strip()
            parts = s.split()
            if len(parts) < 2:
                continue
            raw_word, tokens = parts[0], parts[1:]
            m = _VARIANT.match(raw_word)
            word, variant = ((m.group(1), int(m.group(2)) - 1) if m
                             else (raw_word, 0))
            rec = {'word': word, 'variant': variant, 'phonemes': tokens,
                   'arpabet': ' '.join(tokens), 'had_inline_comment': commented}
            out.write(json.dumps(rec, ensure_ascii=False) + '\n')
            n += 1
    print('  结构化 sidecar → %s（%s 行，音素数组 + 变体号）'
          % (out_path, format(n, ',')))
    return n


def main():
    ap = argparse.ArgumentParser(description='构建 CMUdict 美式读音库（V11.41）')
    ap.add_argument('--apply', action='store_true', help='真写库（默认干跑）')
    ap.add_argument('--dict', default=DEFAULT_DICT,
                    help='cmudict.dict 路径（默认 data/sources/cmudict.dict）')
    ap.add_argument('--out', default=os.path.join(ROOT, 'data', 'cmudict.db'))
    ap.add_argument('--structured-out', default=None,
                    help='把词形 / 变体号 / 音素数组无损写成 JSONL')
    a = ap.parse_args()
    if a.structured_out:
        emit_structured(a.dict, a.structured_out)

    if not os.path.exists(a.dict):
        raise SystemExit('找不到 %s\n下载：curl -L -o data/sources/cmudict.dict '
                         'https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict'
                         % a.dict)

    print('读 %s（%s B）' % (a.dict, format(os.path.getsize(a.dict), ',')))
    rows, stat = read_dict(a.dict)
    print('\n【条目】总行 %s → 可入库 %s 行 / 词形 %s 个 / 变体行 %s'
          % (format(stat['总行'], ','), format(len(rows), ','),
             format(stat['词形'], ','), format(stat['变体行'], ',')))
    print('  带 # 行内注释 %s 行（已剥；不剥会把 french/danish 当音素）'
          % format(stat['带 # 注释的行'], ','))
    print('  音素 token %d 种（应 69 = 15 元音×3 + 24 辅音）/ 音首组合 %d 种'
          % (len(us_pron.ARPABET_TOKENS), len(us_pron.ONSETS)))
    print('  重音形态：双主重音 %s 个词（照源保留两个 ˈ）/ 无重音数字 %s 个词'
          % (format(stat['双主重音'], ','), format(stat['无重音数字'], ',')))
    print('  一个词最多 %d 套读音' % stat['首读音套数最多的词'])
    dropped = stat['坏行（词形字符）'] + stat['坏行（未知音素）'] + stat['坏行（无法分词）']
    print('  ⚠ 丢弃坏行 %s（词形字符 %s / 未知音素 %s / 无法分词 %s）%s'
          % (format(dropped, ','), format(stat['坏行（词形字符）'], ','),
             format(stat['坏行（未知音素）'], ','), format(stat['坏行（无法分词）'], ','),
             ('  样例 %r' % (stat['_bad_samples'],)) if stat['_bad_samples'] else ''))
    print('  ⚠ 重复 (word,variant) %s 组（INSERT OR REPLACE 会静默覆盖，必须为 0）'
          % format(stat['重复(word,variant)'], ','))

    if stat['重复(word,variant)']:
        raise SystemExit('有重复主键：先决定保留哪一行，不能静默覆盖（铁律 2）')

    # 自检：转写必须对每一行都成立（未知音素已挡，这里挡的是「空读音 / 炸在转写上」）
    try:
        for _w, _v, arpabet, _n in rows[:2000]:
            us_pron.ipa_of(arpabet.split())
    except ValueError as e:
        raise SystemExit('转写自检失败：%s' % e)
    print('  转写自检：抽样 2,000 行全部可转写（含 /ˈdɪkʃənˌɛri/ 这类多音节）')

    if not a.apply:
        print('\n[干跑] 没有写任何文件。加 --apply 才写 %s' % a.out)
        return 0

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    meta = {
        'built_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'source': 'CMU Pronouncing Dictionary (cmusphinx/cmudict, cmudict.dict)',
        'source_url': 'https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict',
        'license': 'BSD 式（CMU 版权声明，允许再分发）',
        'source_size': str(os.path.getsize(a.dict)),
        'source_sha256': sha256_of(a.dict),
        'entries': str(len(rows)),
        'words': str(stat['词形']),
        'variants': str(stat['变体行']),
        'inline_comment_lines': str(stat['带 # 注释的行']),
        'dropped_bad_rows': str(dropped),
        'dual_primary': str(stat['双主重音']),
        'no_stress': str(stat['无重音数字']),
        'arpabet_tokens': str(len(us_pron.ARPABET_TOKENS)),
        'arpabet_vowels': str(len(us_pron.VOWELS)),
        'arpabet_consonants': str(len(us_pron.CONSONANTS)),
        'onsets': str(len(us_pron.ONSETS)),
        'scheme': us_pron.SCHEME,
        'stress_note': us_pron.STRESS_NOTE,
        'variant_note': 'word(2)/(3) 是同一个词的另一种读音；variant 从 0 开始，0 是源里的首条',
        'normalization_note': ('词形原样使用（源已全小写、连字符写法与主库一致）。'
                               '实测「连字符→空格」「去结尾点」都会减少命中，故不做'),
        'ipa_note': ('ARPAbet → IPA 在查询层转写（web_service/us_pron.py 是唯一实现）；'
                     '不标音节边界/闪音/浊化/长音，三级重音照源'),
    }
    write_db(rows, a.out, meta)
    print('\n已写入 %s（%s B）' % (a.out, format(os.path.getsize(a.out), ',')))

    conn = sqlite3.connect('file:%s?mode=ro' % a.out, uri=True)
    try:
        n_p = conn.execute('SELECT COUNT(*) FROM pron').fetchone()[0]
        n_w = conn.execute('SELECT COUNT(DISTINCT word) FROM pron').fetchone()[0]
        n_m = conn.execute('SELECT COUNT(*) FROM meta').fetchone()[0]
    finally:
        conn.close()
    print('回读：pron %s / 词形 %s / meta %d'
          % (format(n_p, ','), format(n_w, ','), n_m))
    assert n_p == len(rows), 'pron 行数不符：%d != %d' % (n_p, len(rows))
    assert n_w == stat['词形'], '词形数不符：%d != %d' % (n_w, stat['词形'])
    print('✓ 行数自洽')
    return 0


if __name__ == '__main__':
    sys.exit(main())
