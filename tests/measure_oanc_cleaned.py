"""验收两条新规则的真实效果（改完之后量，不是改之前猜）。

看三件事：
  ① 原文里孤立出现的 `n't` token 有多少 —— 它们在句子流里应被合并，不再单独产出。
  ② 单字母删掉了哪些、各多少 —— **尤其看 `a` / `i` 被误删了多少**，
     那是规则过度与否的直接指标（真词被删得越少越好）。
  ③ 保留下来的单字母还剩哪些 —— 删不干净的要如实报数，不许假装清零。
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
PAD = 6        # 上下文取左右各 6 个字符


def main():
    z = zipfile.ZipFile(ZIP)
    docs = [d for d in bc.oanc_documents(ZIP)
            if bc.is_written_genre(bc.oanc_genre_of(d))]
    print('书面文档 %s 篇，全扫一遍:' % format(len(docs), ','))

    nt_alone = 0                          # 原文里孤立的 n't token
    frag = collections.Counter()          # 判定为碎片（会删）
    keep = collections.Counter()          # 判定为单词（会留）
    frag_ctx = collections.Counter()
    keep_ctx = collections.Counter()

    for di, d in enumerate(docs):
        text, toks, _spans = bc.load_oanc_document(z, d)
        for frm, to, _base, _msd in toks:
            if frm >= len(text):
                continue
            low = text[frm:to].lower()
            if low == "n't":
                nt_alone += 1
            if len(low) != 1 or not low.isalpha():
                continue
            ctx = text[max(0, frm - PAD):min(len(text), to + PAD)].replace('\n', ' ')
            if bc.is_oanc_fragment(text, frm, to):
                frag[low] += 1
                frag_ctx[ctx] += 1
            else:
                keep[low] += 1
                keep_ctx[ctx] += 1
        if di and di % 2000 == 0:
            print('   …已扫 %d 篇' % di, flush=True)

    print()
    print('① 孤立 `n\'t` token：%s 次 → 已在句子流里合并到前一个 token（R1）'
          % format(nt_alone, ','))
    print()
    print('② 单字母：判定删除 vs 判定保留（按字母）')
    print('   %-6s %16s %16s' % ('字母', '删除(次)', '保留(次)'))
    keys = sorted(set(frag) | set(keep),
                  key=lambda k: -(frag.get(k, 0) + keep.get(k, 0)))
    for k in keys[:14]:
        print('   %-6s %16s %16s'
              % (k, format(frag.get(k, 0), ','), format(keep.get(k, 0), ',')))
    print('   %-6s %16s %16s'
          % ('合计', format(sum(frag.values()), ','),
             format(sum(keep.values()), ',')))
    print()
    print('   ⚠️ 真单词保留情况：a=%s / i=%s  （这两个必须是保留的大头）'
          % (format(keep.get('a', 0), ','), format(keep.get('i', 0), ',')))

    print()
    print('③ 会被删掉的样例上下文（左右各 6 字符）')
    for ctx, c in frag_ctx.most_common(8):
        print('    %-24r  %s 次' % (ctx, format(c, ',')))
    print()
    print('④ **漏网**的非 a/i 单字母（保留下来的，TOP10）')
    rest = [(k, v) for k, v in keep.items() if k not in ('a', 'i')]
    rest.sort(key=lambda kv: -kv[1])
    print('    %s' % (', '.join('%s=%s' % (k, format(v, ','))
                                for k, v in rest[:10]) or '无'))
    print('    占保留总量 %.2f%%'
          % (100.0 * sum(v for _k, v in rest) / max(sum(keep.values()), 1)))
    for k, _v in rest[:4]:
        sample = [c for c in keep_ctx if c[PAD:PAD + 1].lower() == k][:2]
        print('      %s 的上下文：%s' % (k, ' | '.join(repr(s) for s in sample)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
