"""反查：搭配库里那些「单字母搭配词」在 OANC 原文里到底长什么样。

上一版判据「单字母 + 紧邻句点就删」被自己否掉了 —— 它可能删掉 `Melissa A. Pershing`
的中间名、`S. cerevisiae` 的属名缩写、`I.` 罗马数字，这些都是**合法的**。
所以不能从抽象的形态规则出发，要**从结果倒推**：拿了库里真正脏的那些 colloc，
回原文看它们的上下文，再决定判据长什么样。
"""
import collections
import os
import sqlite3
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
DB = os.path.join(ROOT, 'data', 'collocations.db')


def main():
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    # 库里所有单字母搭配词及其行数
    rows = conn.execute(
        "SELECT colloc, COUNT(*) c, SUM(count) tot FROM collocations "
        "WHERE LENGTH(colloc)=1 GROUP BY colloc ORDER BY c DESC").fetchall()
    conn.close()
    print('搭配库里的单字母 colloc（按行数排）:')
    print('  ' + '  '.join('%s=%s行' % (w, format(c, ',')) for w, c, _t in rows[:12]))
    want = {w for w, _c, _t in rows}
    print('  合计 %s 个不同的单字母字母，本脚本抽样追查其中行数最多的 6 个。'
          % len(rows))

    print()
    print('=' * 70)
    print('回原文抽样：每个字母取 4 处上下文（书面部分）')
    print('=' * 70)
    z = zipfile.ZipFile(ZIP)
    docs = [d for d in bc.oanc_documents(ZIP)
            if bc.is_written_genre(bc.oanc_genre_of(d))]

    # 按「前一个非空字符 / 后一个非空字符」这对组合分类，看哪种组合才是真碎片
    shape = collections.Counter()
    samples = collections.defaultdict(list)
    target_letters = [w for w, _c, _t in rows[:6]]
    for d in docs:
        text, toks, _spans = bc.load_oanc_document(z, d)
        for frm, to, _base, _msd in toks:
            if frm >= len(text):
                continue
            low = text[frm:to].lower()
            if len(low) != 1 or low not in want:
                continue
            p = text[frm - 1] if frm > 0 else ''
            nx = text[to] if to < len(text) else ''
            key = (p, nx)
            shape[key] += 1
            if low in target_letters and len(samples[low]) < 40:
                samples[low].append((p, nx,
                                     text[max(0, frm - 25):min(len(text), to + 25)]
                                     .replace('\n', ' ')))
        if sum(shape.values()) > 400000:
            break

    print()
    print('单字母 token 的「前一字/后一字」组合 Top20：')
    for (p, nx), c in shape.most_common(20):
        print('   前=%-3r 后=%-3r  %8s 次' % (p, nx, format(c, ',')))

    print()
    for w in target_letters:
        pairs = collections.Counter((p, nx) for p, nx, _ctx in samples[w])
        print('  ── %s ──  上下文形态: %s' % (w, dict(pairs.most_common(4))))
        seen = set()
        shown = 0
        for p, nx, ctx in samples[w]:
            if (p, nx) in seen:
                continue
            seen.add((p, nx))
            print('       前=%-3r 后=%-3r …%s…' % (p, nx, ctx.strip()[:58]))
            shown += 1
            if shown >= 4:
                break
    return 0


if __name__ == '__main__':
    sys.exit(main())
