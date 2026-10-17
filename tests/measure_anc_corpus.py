"""临时：ANC 语料（MASC / OANC）调研测量（只读，不建库、不进生产链路）。

回答 `docs/EXTERNAL_DATA_SOURCES.md` §3.7 那三个问题里的后两个：
  ② 分词与词性标注的粒度能不能直接喂 `web_service/brown_corpus.py` 的标签归一？
  ③ 同样本量下，搭配 target 能从 10,628 推到多少？

用法（语料都在临时目录，不进仓库）：
    python tests/_measure_anc.py --masc-dir /f/tmp/anc37/masc/MASC-3.0.0
    python tests/_measure_anc.py --oanc-dir /f/tmp/anc37/oanc/OANC-1.0.1
    python tests/_measure_anc.py --masc-dir ... --oanc-dir ... --main-db data/unified_db/vocabulary.db

口径说明（**与 V11.36 搭配库保持一致，否则数字不可比**）：
- 语料侧 token = 空格分词后的词形；**标点单独计数**，不算词（Brown 里 12.73% 是标点，V11.36 已扣掉）。
- 「词」的判据沿用 `brown_corpus.is_word()` 的形态判据：至少含一个字母、不是纯符号。
- **target** = 内容词（POS 为 NN*/VB*/JJ*/RB*）且语料频次 ≥ 5 的不同词形 —— 与
  `build_collocations.py` 的 `CONTENT_MIN_FREQ=5` 同口径；Brown 上的值是 **10,628**。
- 覆盖率分母是主库 `count(distinct word)` = **1,412,855**（不是 238 万条目）。
"""

import argparse
import os
import re
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET

NS = '{http://www.xces.org/ns/GrAF/1.0/}'
CONTENT_PREFIX = ('NN', 'VB', 'JJ', 'RB')
# 严格口径（= build_collocations.TARGET_POS 的 PTB 等价）：不含专名 NNP/NNPS、不含副词 RB。
# 用 `--strict-target` 切到这一套；默认仍是宽口径（含专名/副词），两者数字**不能混着写**。
TARGET_STRICT = frozenset(('NN', 'NNS', 'JJ', 'JJR', 'JJS',
                           'VB', 'VBD', 'VBG', 'VBN', 'VBP', 'VBZ'))
TOKEN_RE = re.compile(r"[A-Za-z]+(?:['\u2019-][A-Za-z]+)*")


def is_word(tok):
    """与 brown_corpus 同精神：至少一个字母，且不是纯标点/纯数字。"""
    if not tok:
        return False
    return any(ch.isalpha() for ch in tok)


def norm(tok):
    return tok.replace('\u2019', "'").replace('\u02bc', "'").lower()


def parse_masc_penn(path):
    """GrAF XML：每个 <a label="tok"> 里有 string / msd / base 三个 f。

    不用 ElementTree 的完整遍历（3080 个文件、几十万节点，慢一倍），
    但也不用「字符串 find」——XML 实体与属性顺序都不稳定。
    折中：按 <a ... </a> 切片，再在片内取三个 f 的 value。
    """
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        data = f.read()
    out = []
    for m in re.finditer(r'<a\s[^>]*label="tok"[^>]*>(.*?)</a>', data, re.S):
        block = m.group(1)
        s = re.search(r'name="string"\s+value="([^"]*)"', block)
        if not s:
            continue
        p = re.search(r'name="msd"\s+value="([^"]*)"', block)
        b = re.search(r'name="base"\s+value="([^"]*)"', block)
        out.append((s.group(1), p.group(1) if p else '', b.group(1) if b else ''))
    return out


def parse_oanc_anc(path):
    """OANC 的 .anc 行格式：``word|pos|lemma``，一行一个 token；词本身可能含 ``|`` 吗？

    实测 OANC 用 `word|pos|lemma`，三个字段固定。多词 token（如 ``can't``）写成
    ``ca|MD|can`` + ``n't|RB|not`` 这种切分，所以**不能**再把相邻 token 拼回去。
    """
    out = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split('|')
            if len(parts) < 2:
                continue
            word = parts[0]
            pos = parts[1] if len(parts) > 1 else ''
            lemma = parts[2] if len(parts) > 2 else ''
            out.append((word, pos, lemma))
    return out


class Stats(object):
    def __init__(self, strict_target=False):
        self.strict = strict_target
        self.tokens = 0          # 全部 token（含标点）
        self.words = 0           # is_word 的 token
        self.punct = 0
        self.forms = {}          # 归一化词形 → 次数
        self.pos_counter = {}    # 原始 POS → 次数
        self.content_forms = {}  # 内容词词形 → 次数
        self.lemma_missing = 0
        self.files = 0
        self.bytes = 0
        self.curve = []          # [(累计真词数, 当时 targets 数)]
        self._next_mark = 100000

    def add_token(self, raw, pos, lemma=''):
        self.tokens += 1
        if not is_word(raw):
            self.punct += 1
            return
        self.words += 1
        w = norm(raw)
        self.forms[w] = self.forms.get(w, 0) + 1
        p = (pos or '').strip()
        if p:
            self.pos_counter[p] = self.pos_counter.get(p, 0) + 1
            if (p in TARGET_STRICT) if self.strict else p.startswith(CONTENT_PREFIX):
                self.content_forms[w] = self.content_forms.get(w, 0) + 1
        if not lemma:
            self.lemma_missing += 1
        if self.words >= self._next_mark:
            self.curve.append((self.words, self.targets()))
            self._next_mark += 100000

    def targets(self, min_freq=5):
        return sum(1 for c in self.content_forms.values() if c >= min_freq)


def load_main_forms(db):
    conn = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
    cur = conn.execute('SELECT DISTINCT word FROM words')
    forms = set()
    for (w,) in cur:
        if w:
            forms.add(norm(w))
    conn.close()
    return forms


def report(name, st, main_forms, min_freq, elapsed):
    print('\n' + '=' * 72)
    print('%s' % name)
    print('=' * 72)
    print('文件数 %d / 字节 %d' % (st.files, st.bytes))
    print('token %d（其中标点/符号 %d = %.2f%%，真词 %d = %.2f%%）'
          % (st.tokens, st.punct, 100.0 * st.punct / max(st.tokens, 1),
             st.words, 100.0 * st.words / max(st.tokens, 1)))
    print('不同词形 %d / 词形/词数比 %.2f' % (len(st.forms), len(st.forms) / max(st.words, 1)))
    print('POS 标签 %d 种' % len(st.pos_counter))
    top = sorted(st.pos_counter.items(), key=lambda kv: -kv[1])[:12]
    print('POS Top12: ' + ', '.join('%s=%d' % (k, v) for k, v in top))
    print('内容词词形 %d / 频次≥%d 的 target %d'
          % (len(st.content_forms), min_freq, st.targets(min_freq)))
    print('缺 lemma 的 token %d（%.2f%%）'
          % (st.lemma_missing, 100.0 * st.lemma_missing / max(st.tokens, 1)))
    if main_forms:
        hit = len(set(st.forms) & main_forms)
        print('对主库词形覆盖：%d / %d = %.2f%%（反向：主库 %d 个词形里有 %d 个在本语料出现 = %.2f%%）'
              % (hit, len(main_forms), 100.0 * hit / max(len(main_forms), 1),
                 len(main_forms), hit, 100.0 * hit / max(len(main_forms), 1)))
    if st.curve:
        print('target 增长曲线（真词数 → target 数）：')
        for n, t in st.curve:
            print('   %9d 词 → %6d 个 target' % (n, t))
        print('   %9d 词 → %6d 个 target（最终）' % (st.words, st.targets(min_freq)))
    print('用时 %.1fs' % elapsed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--masc-dir', default=None)
    ap.add_argument('--oanc-dir', default=None)
    ap.add_argument('--main-db', default=None)
    ap.add_argument('--min-freq', type=int, default=5)
    ap.add_argument('--strict-target', action='store_true',
                    help='内容词只算 NN/NNS/JJ*/VB*（不含专名/副词）= 与 TARGET_POS 同口径')
    ap.add_argument('--curves', action='store_true',
                    help='按累计 token 打点，看「语料越大 target 涨多快」')
    args = ap.parse_args()

    main_forms = load_main_forms(args.main_db) if args.main_db else None

    if args.masc_dir:
        t0 = time.time()
        st = Stats(strict_target=args.strict_target)
        files = []
        for root, _dirs, names in os.walk(args.masc_dir):
            for n in names:
                if n.endswith('-penn.xml'):
                    files.append(os.path.join(root, n))
        files.sort()
        for path in files:
            toks = parse_masc_penn(path)
            st.files += 1
            st.bytes += os.path.getsize(path)
            for raw, pos, lemma in toks:
                st.add_token(raw, pos, lemma)
        report('MASC 3.0.0（-penn.xml 层：string + msd + base）', st, main_forms,
               args.min_freq, time.time() - t0)

    if args.oanc_dir:
        t0 = time.time()
        st = Stats(strict_target=args.strict_target)
        files = []
        for root, _dirs, names in os.walk(args.oanc_dir):
            for n in names:
                if n.endswith('.anc'):
                    files.append(os.path.join(root, n))
        files.sort()
        for path in files:
            toks = parse_oanc_anc(path)
            st.files += 1
            st.bytes += os.path.getsize(path)
            for raw, pos, lemma in toks:
                st.add_token(raw, pos, lemma)
        report('OANC 1.0.1（.anc 层：word|pos|lemma）', st, main_forms,
               args.min_freq, time.time() - t0)

    return 0


if __name__ == '__main__':
    sys.exit(main())
