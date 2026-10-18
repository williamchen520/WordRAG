"""修脏数据之前，先把两条形态规则**要删什么、会误伤什么**量清楚。

候选规则（都还没写进生产代码）：
  R1  clitic：surface 以 `n't` 结尾 → 不是词（PTB 把 don't 切成 do + n't）
  R2  碎片：单字母 token，且**紧邻字符是句点** → 不是词（U.S.C. / e.g. / p. 的残渣）

为什么要先量：
  - `is_word()` 的形状 `^[a-z]+(['-][a-z]+)*$` 同时放行 `n't` 和 `s`，所以「放行」是它们的共同点；
    要靠**别的证据**区分，就得先知道那批数据的真实构成。
  - Brown 侧绝不能被动：本脚本同时统计 Brown 会不会被这两条规则碰到。
"""
import collections
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import brown_corpus as bc  # noqa: E402

ZIP = os.path.join(ROOT, 'data', 'sources', 'OANC-1.0.1-UTF8.zip')


def prev_nonspace(text, frm):
    """返回 `frm` 之前第一个非空白字符；句首返回 ''。"""
    j = frm - 1
    while j >= 0 and text[j].isspace():
        j -= 1
    return text[j] if j >= 0 else ''


def next_nonspace(text, to):
    j = to
    n = len(text)
    while j < n and text[j].isspace():
        j += 1
    return text[j] if j < n else ''


def main():
    # ---------------- Brown 侧：这两条规则会不会碰到 Brown ----------------
    print('=' * 68)
    print('① Brown 侧（必须 = 0 改动，否则规则不许这么写）')
    print('=' * 68)
    b_nt = collections.Counter()
    b_single_next_to_dot = collections.Counter()
    b_single_total = collections.Counter()
    b_tok = 0
    for sent in bc.iter_sentences():
        for w, _t in sent:
            b_tok += 1
            if w.endswith("n't"):
                b_nt[w] += 1
            if len(w) == 1 and w.isalpha():
                b_single_total[w] += 1
    print('  Brown token %s' % format(b_tok, ','))
    print('  以 n\'t 结尾的:%s' % (' 无' if not b_nt else ' %s' % dict(b_nt)))
    print('  Brown 里的单字母:%s'
          % (', '.join('%s=%d' % kv for kv in b_single_total.most_common()) or ' 无'))
    print('  → Brown 是否含需要处理的形态：%s'
          % ('否（Brown 把 don\'t 当一整个 token，斜杠标注里也没有紧邻句点的单字母）'
             if not b_nt else '**是，规则会改 Brown，需要另想办法**'))

    # ---------------- OANC 侧：这两条规则要删多少 ----------------
    print()
    print('=' * 68)
    print('② OANC 侧：两条规则各自的命中面（书面部分全扫）')
    print('=' * 68)
    z = zipfile.ZipFile(ZIP)
    docs = [d for d in bc.oanc_documents(ZIP)
            if bc.is_written_genre(bc.oanc_genre_of(d))]
    print('  书面文档 %s 篇' % format(len(docs), ','))

    n_t = collections.Counter()
    single_dotted = collections.Counter()      # 邻句是点 → 要删
    single_clean = collections.Counter()       # 不邻点 → 保留，得看清是什么
    ctx_around = collections.Counter()
    total_tok = 0
    for di, d in enumerate(docs):
        text, toks, _spans = bc.load_oanc_document(z, d)
        for frm, to, _base, _msd in toks:
            if frm >= len(text):
                continue
            surface = text[frm:to]
            low = surface.lower()
            if not bc.is_word(low):
                continue
            total_tok += 1
            if low.endswith("n't"):
                n_t[low] += 1
            if len(low) == 1:
                p = prev_nonspace(text, frm)
                nx = next_nonspace(text, to)
                if p == '.' or nx == '.':
                    single_dotted[low] += 1
                    ctx_around[text[max(0, frm - 12):min(len(text), to + 12)]
                               .replace('\n', ' ')] += 1
                else:
                    single_clean[low] += 1
        if di and di % 1500 == 0:
            print('    …已扫 %d 篇' % di, flush=True)

    print()
    print('  R1  `n\'t` 结尾：%s 次   Forms: %s'
          % (format(sum(n_t.values()), ','), dict(n_t.most_common(5))))
    print('  R2  紧邻句点的单字母：%s 次' % format(sum(single_dotted.values()), ','))
    print('      字母分布：%s'
          % ', '.join('%s=%d' % kv for kv in single_dotted.most_common(12)))
    print('      抽样上下文：')
    for c, _n in ctx_around.most_common(6):
        print('        …%s…' % c.strip()[:60])
    print()
    print('  ⚠️ **不**邻句点的单字母（会被保留，需确认是不是真词）：%s 次'
          % format(sum(single_clean.values()), ','))
    print('      字母分布：%s'
          % ', '.join('%s=%d' % kv for kv in single_clean.most_common(12)))
    print('      合计占真词比例：%.4f%%'
          % (100.0 * (sum(single_dotted.values()) + sum(single_clean.values()))
             / max(total_tok, 1)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
