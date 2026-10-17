# -*- coding: utf-8 -*-
"""情感极性词典对「搭配库」的覆盖率（只读）：第 6 项「语义韵」到底做不做得起来。

为什么要有它：语义韵问的是「这个词的搭配词整体偏褒还是偏贬」，
所以需要极性的对象是**搭配词**（`collocations.db` 的 `colloc` 列），不是主库的义项。
路线图把它记作第 6 项时没量过这一层 —— 本脚本量的就是这一层。

VADER 不是项目依赖，靠 `--vader-path` 把临时安装目录塞进 sys.path：

    pip install --target /tmp/vader vaderSentiment
    ./venv_rag/Scripts/python.exe tests/measure_polarity_coverage.py --vader-path /tmp/vader

只读、不联网（安装那一步除外）。
"""
import argparse
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_COLLOC = os.path.join(ROOT, 'data', 'collocations.db')
EXAMPLE_TARGETS = ('take', 'set', 'money', 'bank', 'risk')


def hr(title):
    print('\n' + '=' * 78)
    print(title)
    print('=' * 78)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vader-path', required=True)
    ap.add_argument('--colloc-db', default=DEFAULT_COLLOC)
    ap.add_argument('--sentiwordnet', default='',
                    help='可选：SentiWordNet_3.0.0.txt 路径，给了就多跑一节 §6 做对比')
    a = ap.parse_args()

    sys.path.insert(0, os.path.abspath(a.vader_path))
    try:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    except ImportError as e:
        raise SystemExit('导入 vaderSentiment 失败（%s）' % e)

    lex = SentimentIntensityAnalyzer().lexicon
    conn = sqlite3.connect('file:%s?mode=ro' % a.colloc_db.replace('\\', '/'), uri=True)
    sys.path.insert(0, os.path.join(ROOT, 'web_service'))
    import brown_corpus as bc          # 实词范围只许有一份定义（铁律 1）

    hr('§1 词典与搭配库的规模')
    print('VADER 词条数            %s' % format(len(lex), ','))
    targets = conn.execute('select count(*) from targets').fetchone()[0]
    pairs = conn.execute('select count(*) from collocations').fetchone()[0]
    collocs = conn.execute('select colloc, count(*) from collocations group by colloc').fetchall()
    print('搭配库 target / 搭配对   %s / %s' % (format(targets, ','), format(pairs, ',')))
    print('搭配词（去重）           %s' % format(len(collocs), ','))

    ph = ','.join('?' * len(bc.CONTENT_POS))
    content = conn.execute(
        'select colloc, sum(count) from collocations where pos in (%s) group by colloc' % ph,
        sorted(bc.CONTENT_POS)).fetchall()
    content_pairs = conn.execute(
        'select count(*) from collocations where pos in (%s)' % ph, sorted(bc.CONTENT_POS)).fetchone()[0]
    print('其中实词搭配             %s 对 / %s 个实词（介词·小品词不算，见 V11.36 分组）'
          % (format(content_pairs, ','), format(len(content), ',')))

    hr('§2 覆盖率：有多少搭配词能拿到极性')
    for label, rows in (('全部搭配词', collocs), ('只算实词', content)):
        tok_all = sum(n for _, n in rows)
        hit = [w for w, _ in rows if w in lex]
        tok_hit = sum(n for w, n in rows if w in lex)
        print('%-10s 词型 %s/%s = %5.2f%%   token %s/%s = %5.2f%%'
              % (label, format(len(hit), ','), format(len(rows), ','), len(hit) * 100.0 / len(rows),
                 format(tok_hit, ','), format(tok_all, ','), tok_hit * 100.0 / tok_all))
    miss = sorted((w, n) for w, n in content if w not in lex)[-8:]
    print('  实词里漏掉的高频词      %s' % ([w for w, _ in miss],))
    print('  ⚠ 全部搭配词口径下 token 覆盖率被 of/to/in/for/with 这些虚词拉低 —— 它们本就无极性，')
    print('    所以判断「做得起来吗」要看**实词**那一行，虚词不该进分母。')

    hr('§3 按 target 汇总（只算实词搭配）：有多少 target 能算出语义韵')
    agg = {}
    for w, c, pos, n in conn.execute('select word, colloc, pos, count from collocations'):
        if pos not in bc.CONTENT_POS:
            continue
        cur = agg.setdefault(w, [0, 0, 0.0])
        cur[0] += n
        if c in lex:
            cur[1] += n
            cur[2] += n * lex[c]
    n_total = len(agg)
    n_any = sum(1 for v in agg.values() if v[1] > 0)
    n_half = sum(1 for v in agg.values() if v[0] and v[1] * 2 >= v[0])
    n_min3 = sum(1 for v in agg.values() if v[1] >= 3)
    print('有实词搭配的 target      %s（全部 target 11,282）' % format(n_total, ','))
    print('至少 1 次带极性          %s  = %.2f%%' % (format(n_any, ','), n_any * 100.0 / n_total))
    print('一半以上次数带极性        %s  = %.2f%%' % (format(n_half, ','), n_half * 100.0 / n_total))
    print('带极性的次数 ≥ 3         %s  = %.2f%%' % (format(n_min3, ','), n_min3 * 100.0 / n_total))

    hr('§4 样例：语义韵分（Σ 次数×极性 / 总次数，正=偏褒）')
    for t in EXAMPLE_TARGETS:
        v = agg.get(t)
        if not v:
            print('%-8s 不在 target 里' % t)
            continue
        score = v[2] / v[1] if v[1] else None
        print('%-8s 总次数 %-6s 带极性次数 %-6s 语义韵分 %s'
              % (t, format(v[0], ','), format(v[1], ','), 'n/a' if score is None else '%+.3f' % score))

    hr('§5 口径警告')
    print('· VADER 是**词级**极性（还带俚语/表情/大写强调），与「义项级」不同；')
    print('  语义韵要的正是搭配词的词级倾向，所以词级反而更对口 —— 义项级（SentiWordNet）是锦上添花。')
    print('· 覆盖率必须报出来：算不出来的 target 就不显示语义韵，不许用 0 冒充「中性」。')
    print('· 语义韵分与 PMI 无关，只回答「搭配词整体偏褒还是偏贬」；不要拿它当搭配强度。')

    if not a.sentiwordnet or not os.path.exists(a.sentiwordnet):
        print('\n（没给 --sentiwordnet，跳过 §6；给了就能看两本词典并集能到什么程度）')
        return 0

    # ---------- §6 SentiWordNet 3.0 词级聚合 ----------
    pol = {}
    cnt = {}
    with open(a.sentiwordnet, encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('#') or not line.strip():
                continue
            p = line.split('\t')
            if len(p) < 5 or not p[1].strip().isdigit():
                continue
            try:
                val = float(p[2]) - float(p[3])
            except ValueError:
                continue
            for term in p[4].split():
                w = term.split('#')[0].replace('_', ' ').lower()
                pol[w] = pol.get(w, 0.0) + val
                cnt[w] = cnt.get(w, 0) + 1
    sw = {w: pol[w] / cnt[w] for w in pol}

    hr('§6 换成 SentiWordNet 3.0（义项聚合到词级）比一比')
    print('SentiWordNet 词形数      %s' % format(len(sw), ','))
    for label, rows in (('VADER', lex), ('SentiWordNet', sw)):
        hit = [w for w, _ in content if w in rows]
        tok_hit = sum(n for w, n in content if w in rows)
        print('%-13s 实词词型 %s/%s = %5.2f%%   token %5.2f%%'
              % (label, format(len(hit), ','), format(len(content), ','), len(hit) * 100.0 / len(content),
                 tok_hit * 100.0 / sum(n for _, n in content)))
    merged = {**sw, **lex}                     # VADER 优先（它带程度副词与俚语）
    hit = [w for w, _ in content if w in merged]
    tok_hit = sum(n for w, n in content if w in merged)
    print('%-13s 实词词型 %s/%s = %5.2f%%   token %5.2f%%'
          % ('两典并集', format(len(hit), ','), format(len(content), ','), len(hit) * 100.0 / len(content),
             tok_hit * 100.0 / sum(n for _, n in content)))

    agg2 = {}
    for w, c, pos, n in conn.execute('select word, colloc, pos, count from collocations'):
        if pos not in bc.CONTENT_POS:
            continue
        cur = agg2.setdefault(w, [0, 0])
        cur[0] += n
        if c in merged:
            cur[1] += n
    n_any2 = sum(1 for v in agg2.values() if v[1] > 0)
    n_min3b = sum(1 for v in agg2.values() if v[1] >= 3)
    print('并集下能算语义韵的 target %s  = %.2f%%（≥3 次的 %s = %.2f%%）'
          % (format(n_any2, ','), n_any2 * 100.0 / len(agg2), format(n_min3b, ','), n_min3b * 100.0 / len(agg2)))
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
