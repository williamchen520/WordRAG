"""临时：直接读 OANC-1.0.1-UTF8.zip 做调研（不落地解压，只读）。

为什么不解压：8,832 篇 × 6 个文件 ≈ 5.3 万个小文件，本机解压速度只有 ~200 个文件/分钟
（实测 25 分钟才出了 5,319 个），而调研只需要 `.txt` + `-hepple.xml` + `-s.xml` 三种。
直接从 zip 流里读，省掉 5 万次文件创建，也不会在磁盘上留 1 GB 垃圾。

格式（都是实测出来的，不是文档抄的）：
- `.txt`      UTF-8 原文，**没有词边界标记**。
- `.anc`      XCES 头，只声明有哪些标注层（内容为 stand-off 指针），不含正文。
- `-hepple.xml` XCES：``<struct type="tok" from="112" to="118">`` + ``feat name="base"``（lemma）
                + ``feat name="msd"``（**Penn Treebank 词性**）。**没有 string 字段** ——
                词形必须拿 from/to 去 .txt 里切。
- `-s.xml`    XCES：``<struct type="u" from=.. to=..>`` 句（口语句叫 utterance）边界。
- ``-np.xml`` / ``-vp.xml`` / ``-logical.xml`` 是句法块与逻辑结构，与搭配无关。

⚠️ **偏移是「字符」下标不是字节下标**（实测：一个含 2 个多字节字符的文件，
按字节切会有 327 个 token 与 lemma 对不上，按字符切只有 131 个 —— 后者全是
minute/minutes 这类正常的 lemma 差异）。

用法：
    python tests/_measure_oanc_zip.py --zip F:/tmp/anc37/OANC-1.0.1-UTF8.zip \\
        --main-db data/unified_db/vocabulary.db
"""

import argparse
import io
import os
import re
import sys
import time
import zipfile
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure_anc_corpus import Stats, load_main_forms, norm  # noqa: E402

TOK_RE = re.compile(
    r'<struct type="tok" from="(\d+)" to="(\d+)">(.*?)</struct>', re.S)
BASE_RE = re.compile(r'name="base"\s+value="([^"]*)"')
MSD_RE = re.compile(r'name="msd"\s+value="([^"]*)"')
# ⚠️ 书面语是 `type="s"`、口语是 `type="u"`（实测）。只匹配其中一个，
# 「落在句子跨度里的 token」会从 97.46% 掉到 19.35%（正好是口语占比）—— 而且不报错。
SENT_RE = re.compile(r'<struct type="([su])" from="(\d+)" to="(\d+)">')


def read_txt_from_zip(zf, name):
    return zf.read(name).decode('utf-8', 'replace')


def measure(zip_path, main_forms, min_freq, limit_docs=None, strict_target=False):
    t0 = time.time()
    st = Stats(strict_target=strict_target)
    zf = zipfile.ZipFile(zip_path)
    names = zf.namelist()
    txts = [n for n in names if n.endswith('.txt')]
    txts.sort()
    has_hepple = set(n for n in names if n.endswith('-hepple.xml'))
    has_sent = set(n for n in names if n.endswith('-s.xml'))

    docs_no_hepple = 0
    docs_no_sent = 0
    sent_total = 0
    tok_in_sent = 0
    pos_unknown = 0

    for i, tn in enumerate(txts):
        if limit_docs and i >= limit_docs:
            break
        stem = tn[:-4]
        text = read_txt_from_zip(zf, tn)
        st.files += 1
        st.bytes += len(text)
        hn = stem + '-hepple.xml'
        if hn not in has_hepple:
            docs_no_hepple += 1
            continue
        sn = stem + '-s.xml'
        spans = []
        if sn in has_sent:
            sx = zf.read(sn).decode('utf-8', 'replace')
            spans = [(int(a), int(b)) for _t, a, b in SENT_RE.findall(sx)]
            sent_total += len(spans)
        else:
            docs_no_sent += 1
        hx = zf.read(hn).decode('utf-8', 'replace')
        for a, b, body in TOK_RE.findall(hx):
            a, b = int(a), int(b)
            surface = text[a:b]
            m = MSD_RE.search(body)
            pos = m.group(1) if m else ''
            bm = BASE_RE.search(body)
            lemma = bm.group(1) if bm else ''
            if not pos:
                pos_unknown += 1
            st.add_token(surface, pos, lemma)
            if spans:
                for sa, sb in spans:
                    if sa <= a < sb:
                        tok_in_sent += 1
                        break
    return st, dict(docs_no_hepple=docs_no_hepple, docs_no_sent=docs_no_sent,
                    sent_total=sent_total, tok_in_sent=tok_in_sent,
                    pos_unknown=pos_unknown, elapsed=time.time() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', required=True)
    ap.add_argument('--main-db', default=None)
    ap.add_argument('--min-freq', type=int, default=5)
    ap.add_argument('--limit-docs', type=int, default=None)
    ap.add_argument('--strict-target', action='store_true',
                    help='只把 NN/NNS/JJ*/VB*（不含专名/副词）算内容词 —— 与 TARGET_POS 同口径')
    ap.add_argument('--dump-targets', default=None,
                    help='把「内容词 + 频次≥N」的词形与频次写成 TSV（供覆盖率对账，不用重跑）')
    args = ap.parse_args()

    main_forms = load_main_forms(args.main_db) if args.main_db else None
    st, extra = measure(args.zip, main_forms, args.min_freq, args.limit_docs,
                        strict_target=args.strict_target)

    print('\n' + '=' * 72)
    print('OANC 1.0.1 UTF-8（直接读 zip：.txt + -hepple.xml + -s.xml）')
    print('=' * 72)
    print('文档数 %d / 原文 %d 字符' % (st.files, st.bytes))
    print('token %d（标点/符号 %d = %.2f%%，真词 %d = %.2f%%）'
          % (st.tokens, st.punct, 100.0 * st.punct / max(st.tokens, 1),
             st.words, 100.0 * st.words / max(st.tokens, 1)))
    print('不同词形 %d / 词形词数比 %.3f' % (len(st.forms), len(st.forms) / max(st.words, 1)))
    print('POS 标签 %d 种 / 缺 msd 的 token %d（%.2f%%）'
          % (len(st.pos_counter), extra['pos_unknown'],
             100.0 * extra['pos_unknown'] / max(st.tokens, 1)))
    top = sorted(st.pos_counter.items(), key=lambda kv: -kv[1])[:12]
    print('POS Top12: ' + ', '.join('%s=%d' % (k, v) for k, v in top))
    print('内容词口径：%s' % ('严格（= TARGET_POS，不含专名/副词）' if args.strict_target
                              else '宽（含专名 NNP/NNPS 与副词 RB）'))
    print('内容词词形 %d / 频次≥%d 的 target %d'
          % (len(st.content_forms), args.min_freq, st.targets(args.min_freq)))
    print('没有 -hepple.xml 的文档 %d / 没有 -s.xml 的文档 %d' % (extra['docs_no_hepple'], extra['docs_no_sent']))
    print('句子（utterance）%d 个 / 落在某个句子跨度里的 token %d（%.2f%%）'
          % (extra['sent_total'], extra['tok_in_sent'],
             100.0 * extra['tok_in_sent'] / max(st.tokens, 1)))
    if main_forms:
        hit = len(set(st.forms) & main_forms)
        print('对主库词形覆盖 %d / %d = %.2f%%' % (hit, len(main_forms), 100.0 * hit / len(main_forms)))
    if st.curve:
        print('target 增长曲线：')
        for n, t in st.curve:
            print('   %10d 词 → %6d 个 target' % (n, t))
    if args.dump_targets:
        with io.open(args.dump_targets, 'w', encoding='utf-8', newline='') as fh:
            for w, c in sorted(st.content_forms.items(), key=lambda kv: (-kv[1], kv[0])):
                if c >= args.min_freq:
                    fh.write('%s\t%d\n' % (w, c))
        print('target 词表已写：%s' % args.dump_targets)
    print('用时 %.1fs' % extra['elapsed'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
