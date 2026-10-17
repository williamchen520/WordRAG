#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""语域 + 主题打标 前置测量（只读，不改任何数据）

RELATION_ROADMAP.md 第 4 项「语域 + 主题打标」的前置测量。
路线图 §7 那一行写的是「数据在（topics 13.2% / 语域 14.7% 上界），但标签词表要收敛」，
§3.1 还专门写了一段「千万别拿 tags 的总覆盖率当语域覆盖率」。这两句都要先量，
因为本项目已经连续三次量出路线图自己的前提不准。

要回答的四个问题：

1. **语域到底有多少**：`senses[].tags` 里真正的语域标签有多少条？
   注意要看**三个不同分母** —— 义项级（sense）/ 条目级（entry）/ 词级（去重 word），
   用户感知的是「这个词有没有语域标记」，所以词级覆盖率会明显高于义项级的 14.7%。
2. **标签词表有多长**：`tags` 的完整词表（不是只有路线图列的那 15 个），
   以及 `raw_tags` / `topics` 各自是什么。**收敛表要照实测词表写，不能照回忆写。**
3. **能不能挂回库**：库里 `words` 表**没有 tags 列**（`build_unified_db.py:161-166`
   只取了 `glosses`，`sense['tags']` 整段被丢掉），所以语域是「源里有、库里 0」。
   要量：kaikki 的 `line_num` 与 `words.line_num`（source='kaikki'）的对账率，
   以及「按释义文本挂语域」会不会撞歧义（同一句释义带两种语域）。
4. **主题域现在什么状态**：V11.32 已把 WordNet 的 `topic_domains` 导成
   `relation_type='domain_topic'`（21,777 条），但它们全被塞进**同一个**分类槽
   （`语义关系/领域关系/主题域`），主题名只在 `relations.target` 里 ——
   这种形状能不能用来筛选？要量主题名去重数与覆盖词数。

用法：
    python tests/measure_register_gap.py                 # 全部 8 节
    python tests/measure_register_gap.py --section 2
    python tests/measure_register_gap.py --no-scan       # 只跑不依赖大扫描的节

设计原则（与 measure_polysemy_gap.py 一致）：
- 只读（`mode=ro`），一条都不写。
- 每个百分比都同时打印**分子/分母**，不给孤零零的百分数。
- **全量**一遍过（1,492,836 行 / 3.3 GB），不抽样 —— 这个项目的抽样偏差已经吃过两次亏
  （见 RELATION_ROADMAP §8.1：按字节等距把音标覆盖率量成 41.3%，真值 9.37%）。
- 一遍流式扫描，只保留聚合量。逐行「有没有语域」用 `bytearray` 存一位，
  1.5 MB 就能装下全表，不在内存里攒 149 万个 dict（会被 OOM 杀掉）。
"""
import argparse
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

try:  # Windows 下重定向到文件时 locale 是 cp1252，中文/emoji 会抛 UnicodeEncodeError
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
KAIKKI = os.path.join(ROOT, 'data', 'sources', 'wiktionary',
                      'kaikki.org-dictionary-English.jsonl')

# ---------------------------------------------------------------------------
# 收敛表**不在这里写**：唯一权威是 `web_service/register_taxonomy.py`（铁律 1）。
# 这里只 import。口径说明：14 个语域标签 → 6 个组，态度类标签（derogatory /
# vulgar / humorous / offensive / euphemistic / idiomatic …）**故意不纳入**
# 语域，它们归 RELATION_ROADMAP 第 10 项。
# ---------------------------------------------------------------------------
# 文档与守卫要引用的具体词（扫描时顺手留下它们的义项标签，避免为看样例再扫一遍 3.3 GB）
WATCHLIST = ('run', 'set', 'bank', 'happy', 'free', 'nice', 'gay', 'dictionary',
             'ain\'t', 'mice', 'colour', 'whilst', 'kids', 'phone')

sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from register_taxonomy import (  # noqa: E402
    NOT_REGISTER_BUT_USAGE, REGISTER_GROUPS, REGISTER_TAGS, register_of,
)


def connect():
    if not os.path.exists(DB):
        raise SystemExit('主库不存在：%s' % DB)
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    conn.execute('PRAGMA cache_size=-200000')
    return conn


def pct(n, d):
    return '%d/%d = %.2f%%' % (n, d, (100.0 * n / d) if d else 0.0)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


# ---------------------------------------------------------------------------
# 一遍流式扫描
# ---------------------------------------------------------------------------
def scan():
    """返回一个聚合字典。逐行只存一位标记，不攒记录。"""
    if not os.path.exists(KAIKKI):
        raise SystemExit('kaikki 源不存在：%s' % KAIKKI)

    st = {
        'lines': 0,            # 成功解析的行数
        'bad_lines': 0,        # 解析失败的行
        'entries': 0,          # 有 senses 的条目
        'senses': 0,           # 义项总数
        'senses_with_tags': 0,
        'senses_with_topics': 0,
        'senses_with_raw_tags': 0,
        'entries_with_reg': 0,       # 条目级：至少一个义项带语域标签
        'entries_with_topic': 0,     # 条目级：至少一个义项带 topics
        'tag_all': Counter(),        # 全量 tag 词表
        'tag_reg': Counter(),        # 命中 REGISTER_MAP 的 tag
        'topic_all': Counter(),      # 全量 topics 词表
        'raw_tag_all': Counter(),    # 全量 raw_tags 词表
        # 条目级形态：带语域的条目里，注册标签数 / 覆盖义项数 / 全部义项是否都带
        'reg_tags_per_entry': Counter(),
        'reg_senses_ratio': Counter(),  # (带语域义项数, 义项总数) 的分布
        'topics_per_sense': Counter(),  # 一个义项带几个 topic
        'watch': {},                    # 观察名单词 → 义项明细
        'reg_all_senses': 0,            # 所有义项都带语域标签的条目数
        'reg_none_senses': 0,           # 一个义项都不带的（不算覆盖）
        'reg_pairs': Counter(),         # 同一义项内出现的语域组合（看是否互斥）
        # 歧义：同一文本在同一个条目内 / 不同条目间带不同语域
        'entry_text_conflict': 0,       # 条目内：同文本 → 两种以上语域
        'entry_text_conflict_samples': [],
        'pos_reg': Counter(),           # (pos, 有无语域)
        # 存一位标记：bit0 = 该行有条目级语域，bit1 = 该行有 topics
        'flags': bytearray(),
        'reg_word': set(),              # 词级去重（只存 str，约 10 万量级，可接受）
        'topic_word': set(),
    }

    word_reg = st['reg_word']
    word_topic = st['topic_word']
    flags = st['flags']
    tag_all = st['tag_all']
    tag_reg = st['tag_reg']

    with open(KAIKKI, 'r', encoding='utf-8', errors='replace') as f:
        for i, line in enumerate(f, 1):
            # 一行一个标记字节，先占位
            flags.append(0)
            try:
                d = json.loads(line)
            except Exception:
                st['bad_lines'] += 1
                continue
            if not isinstance(d, dict):
                st['bad_lines'] += 1
                continue
            st['lines'] += 1
            senses = d.get('senses') or []
            if not isinstance(senses, list):
                senses = []
            pos = d.get('pos') or ''
            word = d.get('word') or ''

            has_reg = False
            has_topic = False
            reg_tags_here = set()
            reg_senses = 0
            # 条目内 文本 → 语域集合
            text_reg = defaultdict(set)

            for s in senses:
                if not isinstance(s, dict):
                    continue
                st['senses'] += 1
                tags = s.get('tags') or []
                topics = s.get('topics') or []
                raw_tags = s.get('raw_tags') or []
                if not isinstance(tags, list):
                    tags = []
                if not isinstance(topics, list):
                    topics = []
                if not isinstance(raw_tags, list):
                    raw_tags = []

                if tags:
                    st['senses_with_tags'] += 1
                    for t in tags:
                        if isinstance(t, str):
                            tag_all[t] += 1
                if topics:
                    st['senses_with_topics'] += 1
                    has_topic = True
                    st['topics_per_sense'][len(topics)] += 1
                    for t in topics:
                        if isinstance(t, str):
                            st['topic_all'][t] += 1
                if raw_tags:
                    st['senses_with_raw_tags'] += 1
                    for t in raw_tags:
                        if isinstance(t, str):
                            st['raw_tag_all'][t] += 1

                regs = set()
                for t in tags:
                    if not isinstance(t, str):
                        continue
                    r = register_of(t)
                    if r:
                        tag_reg[t] += 1
                        regs.add(r['group'])
                if regs:
                    reg_senses += 1
                    has_reg = True
                    reg_tags_here |= regs
                    glosses = s.get('glosses') or []
                    if isinstance(glosses, list):
                        for g in glosses:
                            if isinstance(g, str) and g:
                                text_reg[g].add(tuple(sorted(regs)))

            if senses:
                st['entries'] += 1
            if has_reg:
                st['entries_with_reg'] += 1
                flags[-1] |= 1
                st['reg_tags_per_entry'][len(reg_tags_here)] += 1
                st['reg_senses_ratio'][(reg_senses, len(senses))] += 1
                if reg_senses == len(senses):
                    st['reg_all_senses'] += 1
                if word:
                    word_reg.add(word)
                pos_reg_key = (pos, 1)
                st['pos_reg'][pos_reg_key] += 1
                # 条目内同文本撞不同语域
                for txt, regset in text_reg.items():
                    if len(regset) > 1:
                        st['entry_text_conflict'] += 1
                        if len(st['entry_text_conflict_samples']) < 8:
                            st['entry_text_conflict_samples'].append(
                                (word, pos, txt[:60],
                                 ['+'.join(x) for x in sorted(regset)]))
                        break
            elif senses:
                pos_reg_key = (pos, 0)
                st['pos_reg'][pos_reg_key] += 1
            if word and word.lower() in WATCHLIST:
                st['watch'].setdefault(word.lower(), []).append({
                    'line': i, 'pos': pos,
                    'senses': [{'g': (s2.get('glosses') or [''])[0][:70],
                                'tags': [t for t in (s2.get('tags') or []) if isinstance(t, str)],
                                'topics': [t for t in (s2.get('topics') or []) if isinstance(t, str)][:6]}
                               for s2 in senses if isinstance(s2, dict)][:8],
                })
            if has_topic:
                st['entries_with_topic'] += 1
                flags[-1] |= 2
                if word:
                    word_topic.add(word)

            if i % 300000 == 0:
                print('  已扫描 %s 行…' % format(i, ','))
                sys.stdout.flush()

    st['total_lines_seen'] = i if st['lines'] else 0
    st['reg_word_count'] = len(word_reg)
    st['topic_word_count'] = len(word_topic)
    return st


# ---------------------------------------------------------------------------
# 各节
# ---------------------------------------------------------------------------
def sec_overview(st):
    says('§1 源侧总览（全量精确值，非抽样）')
    print('  文件            : %s' % KAIKKI)
    print('  文件大小        : %.1f MB' % (os.path.getsize(KAIKKI) / 1048576.0))
    print('  行数（成功解析）: %s' % format(st['lines'], ','))
    print('  解析失败        : %s' % format(st['bad_lines'], ','))
    print('  有 senses 的条目: %s' % format(st['entries'], ','))
    print('  义项总数        : %s' % format(st['senses'], ','))
    print()
    print('  senses 带 tags      : %s' % pct(st['senses_with_tags'], st['senses']))
    print('  senses 带 raw_tags  : %s' % pct(st['senses_with_raw_tags'], st['senses']))
    print('  senses 带 topics    : %s' % pct(st['senses_with_topics'], st['senses']))
    print('  条目 至少一个语域义项: %s' % pct(st['entries_with_reg'], st['entries']))
    print('  条目 至少一个 topic : %s' % pct(st['entries_with_topic'], st['entries']))
    print('  词级（去重 word）有语域: %s 个' % format(st['reg_word_count'], ','))
    print('  词级（去重 word）有 topic: %s 个' % format(st['topic_word_count'], ','))


def sec_tag_vocab(st, topn=60):
    says('§2 标签词表（全量，按频次）—— 收敛表要照这里写')
    tag_all = st['tag_all']
    print('  tags 词表大小   : %d 种，出现 %s 次' % (len(tag_all), format(sum(tag_all.values()), ',')))
    print('  topics 词表大小 : %d 种，出现 %s 次' % (len(st['topic_all']), format(sum(st['topic_all'].values()), ',')))
    print('  raw_tags 词表   : %d 种，出现 %s 次' % (len(st['raw_tag_all']), format(sum(st['raw_tag_all'].values()), ',')))
    print()
    print('  --- tags 全量 Top %d ---' % topn)
    for t, n in tag_all.most_common(topn):
        mark = ' <== 语域' if t in REGISTER_TAGS else ''
        print('    %-26s %9s%s' % (t, format(n, ','), mark))
    if len(tag_all) > topn:
        rest = sum(tag_all.values()) - sum(n for _, n in tag_all.most_common(topn))
        print('    … 其余 %d 种，合计 %s 次（长尾）' % (len(tag_all) - topn, format(rest, ',')))
    print()
    print('  --- 命中语域表的 %d 个标签 ---' % len(st['tag_reg']))
    total_reg_hits = sum(st['tag_reg'].values())
    for t, n in st['tag_reg'].most_common():
        print('    %-16s → %-4s %9s  (%.2f%%)'
              % (t, REGISTER_TAGS[t][1], format(n, ','), 100.0 * n / total_reg_hits))
    print('    合计 %s 次（含重叠：一个义项可带多个语域标签）' % format(total_reg_hits, ','))
    print()
    print('  --- 看起来像语域、但**故意没纳入**的（属第 10 项 情感/态度，不是语域）---')
    for t in NOT_REGISTER_BUT_USAGE:
        n = tag_all.get(t, 0)
        if n:
            print('    %-14s %8s' % (t, format(n, ',')))
    print('    合计 %s 次 —— 纳入会把「态度」混进「语域」，两者用户用法不同'
          % format(sum(tag_all.get(t, 0) for t in NOT_REGISTER_BUT_USAGE), ','))


def sec_register_coverage(st):
    says('§3 语域覆盖：三个分母不同，别混着比')
    reg_senses = sum(k[0] * v for k, v in st['reg_senses_ratio'].items())
    print('  义项级 : %s   (带语域标签的义项 / 全部义项)'
          % pct(reg_senses, st['senses']))
    print('  条目级 : %s' % pct(st['entries_with_reg'], st['entries']))
    print('  词 级  : %s 个词（去重 word，占源里词型未去重，见 §5 的库侧口径）'
          % format(st['reg_word_count'], ','))
    print()
    print('  带语域的条目里，**全部**义项都带语域标签的: %s'
          % pct(st['reg_all_senses'], st['entries_with_reg']))
    print('  → 其余 %s 是「只有部分义项带语域」→ **词级打标会把整词说成古语/俚语**'
          % pct(st['entries_with_reg'] - st['reg_all_senses'], st['entries_with_reg']))
    print()
    print('  每个条目的语域标签种数分布：')
    for k in sorted(st['reg_tags_per_entry']):
        print('    %d 种: %s' % (k, format(st['reg_tags_per_entry'][k], ',')))
    print()
    print('  (带语域义项数, 条目义项总数) 高频前 12：')
    for (a, b), n in st['reg_senses_ratio'].most_common(12):
        print('    %2d/%2d 义项有语域 : %s 个条目' % (a, b, format(n, ',')))


def sec_topics(st, topn=80):
    says('§4 topics（主题域）现状')
    print('  义项级 topics: %s' % pct(st['senses_with_topics'], st['senses']))
    print('  条目级 topics: %s' % pct(st['entries_with_topic'], st['entries']))
    print('  词级  topics : %s 个词' % format(st['topic_word_count'], ','))
    print('  topics 词表  : %d 种' % len(st['topic_all']))
    print()
    print('  --- topics Top %d（带累计覆盖率：据此定「收敛表收到第几个」）---' % topn)
    total = sum(st['topic_all'].values())
    acc = 0
    for rank, (t, n) in enumerate(st['topic_all'].most_common(topn), 1):
        acc += n
        print('    %3d. %-30s %8s  累计 %.2f%%' % (rank, t, format(n, ','), 100.0 * acc / total))
    print()
    print('  长尾：出现 1 次的 topic 有 %d 种'
          % sum(1 for n in st['topic_all'].values() if n == 1))
    print()
    print('  一个义项带几个 topic（→ 说明 topic 是**层级累积**，不是并列标签）：')
    tot = sum(st['topics_per_sense'].values())
    for k in sorted(st['topics_per_sense'])[:12]:
        print('    %2d 个: %s  (%.1f%%)' % (k, format(st['topics_per_sense'][k], ','),
                                            100.0 * st['topics_per_sense'][k] / tot))
    print('    平均 %.2f 个/义项 → 全列给用户等于把 5 层分类树拍成一排'
          % (sum(k * v for k, v in st['topics_per_sense'].items()) / max(1, tot)))
    print()
    print('  层级证据（频次单调递减 = 上层被下层连带写入）：')
    for t in ('natural-sciences', 'sciences', 'physical-sciences', 'chemistry', 'organic-chemistry'):
        print('    %-22s %9s' % (t, format(st['topic_all'].get(t, 0), ',')))


def sec_db_join(st, conn):
    says('§5 与主库对账：语域能不能挂回 words 行')
    total_words = conn.execute('SELECT COUNT(*) FROM words').fetchone()[0]
    kai_rows = conn.execute(
        "SELECT COUNT(*) FROM words WHERE source='kaikki'").fetchone()[0]
    kai_lines = conn.execute(
        "SELECT COUNT(*), MIN(line_num), MAX(line_num) FROM words WHERE source='kaikki'"
    ).fetchone()
    dup = conn.execute(
        "SELECT COUNT(*) FROM (SELECT line_num FROM words WHERE source='kaikki' "
        "GROUP BY line_num HAVING COUNT(*)>1)").fetchone()[0]
    print('  words 总行数            : %s' % format(total_words, ','))
    print('  source=kaikki 行数      : %s' % format(kai_rows, ','))
    print('  line_num 范围           : %s .. %s' % (kai_lines[1], kai_lines[2]))
    print('  line_num 重复的行号数   : %d（0 才说明 1:1）' % dup)
    print('  源行数 %s → 库行数 %s，差 %d（末行无换行 / 空词被跳过，见 §5.3）'
          % (format(st['lines'], ','), format(kai_rows, ','), st['lines'] - kai_rows))
    print()
    print('  → 语域是**义项级**数据，要落库必须能定位到「哪一行的第几条释义」。')
    print('    库侧可用的定位锚点：')
    print('      a) `words.line_num`（source=kaikki）→ 行唯一：%s' % ('是' if dup == 0 else '否'))
    print('      b) `words.definitions` 的**下标**（build_unified_db 按 sense 顺序追加 gloss）')
    print()
    defs = conn.execute(
        "SELECT COUNT(*), SUM(json_array_length(definitions)) FROM words "
        "WHERE source='kaikki'").fetchone()
    print('  kaikki 行的释义条数合计 : %s（%s 行有释义）'
          % (format(defs[1] or 0, ','), format(defs[0], ',')))
    print('  其中带语域标签的义项   : 需要按 §3 的义项级分子换算（约为义项总数的 %.1f%%）'
          % (100.0 * (sum(k[0] * v for k, v in st['reg_senses_ratio'].items()) or 0)
             / max(1, st['senses'])))


def sec_ambiguity(st):
    says('§6 歧义：同一句释义带两种语域 → 按文本挂标签会撞车')
    print('  条目内「同文本不同语域」: %s 个条目' % format(st['entry_text_conflict'], ','))
    if st['entry_text_conflict_samples']:
        print('  样例：')
        for w, pos, txt, regs in st['entry_text_conflict_samples']:
            print('    %-14s %-6s %s  ← %s' % (w, pos, txt[:50], '+'.join(regs)))
    else:
        print('  没有撞车样例 → 条目内按文本挂语域是安全的')


def sec_wordnet_topic(conn):
    says('§7 WordNet 主题域现状（V11.32 已导入，看能不能直接当筛选用）')
    n = conn.execute(
        "SELECT COUNT(*) FROM relations WHERE relation_type='domain_topic'").fetchone()[0]
    words = conn.execute(
        "SELECT COUNT(DISTINCT word) FROM relations WHERE relation_type='domain_topic'").fetchone()[0]
    tops = conn.execute(
        "SELECT COUNT(DISTINCT target) FROM relations WHERE relation_type='domain_topic'").fetchone()[0]
    print('  domain_topic 关系条数      : %s' % format(n, ','))
    print('  覆盖词数（DISTINCT word）  : %s' % format(words, ','))
    print('  主题名数（DISTINCT target）: %s' % format(tops, ','))
    print()
    print('  --- 主题名 Top 15（按挂了多少词）---')
    for t, c in conn.execute(
            "SELECT target, COUNT(*) FROM relations WHERE relation_type='domain_topic' "
            "GROUP BY target ORDER BY 2 DESC LIMIT 15"):
        print('    %-38s %6s' % (t, format(c, ',')))
    print()
    # 同一个 synset 的多个同义词会各写一条 target（law / jurisprudence 挂的是同一批词），
    # 所以「836 个主题名」不等于「836 个主题域」。按**词集**折叠一次，看虚数有多大。
    sets = {}
    for t, w in conn.execute(
            "SELECT target, word FROM relations WHERE relation_type='domain_topic'"):
        sets.setdefault(t, set()).add(w)
    bucket = {}
    for t, ws in sets.items():
        bucket.setdefault(frozenset(ws), []).append(t)
    folded = sum(len(v) - 1 for v in bucket.values() if len(v) > 1)
    print('  --- 按「挂了哪些词」折叠（同义词重复计数）---')
    print('    目标名 %d 个 → 不同词集 %d 个' % (len(sets), len(bucket)))
    print('    共享同一词集的分组 %d 个，折叠掉 %d 个重复名'
          % (sum(1 for v in bucket.values() if len(v) > 1), folded))
    for ws, ts in sorted(bucket.items(), key=lambda kv: -len(kv[1]))[:3]:
        if len(ts) > 1:
            print('      %-52s ← %d 个名（%d 词）' % ('+'.join(sorted(ts)[:5]), len(ts), len(ws)))
    print()
    print('  --- 每词挂几个主题（分布）---')
    for k, c in conn.execute(
            "SELECT cnt, COUNT(*) FROM (SELECT word, COUNT(*) cnt FROM relations "
            "WHERE relation_type='domain_topic' GROUP BY word) GROUP BY cnt ORDER BY cnt LIMIT 10"):
        print('    %d 个主题: %s 个词' % (k, format(c, ',')))
    print()
    print('  --- 分类槽（全被塞进同一个）---')
    for r in conn.execute(
            "SELECT rc.category, rc.sub_category, rc.detail_category, COUNT(*) "
            "FROM relation_categories rc JOIN relations r ON r.id=rc.relation_id "
            "WHERE r.relation_type='domain_topic' GROUP BY 1,2,3"):
        print('    %s / %s / %s → %s' % (r[0], r[1], r[2], format(r[3], ',')))
    print()
    print('  --- domain_region / domain_usage 同样形状 ---')
    for rt in ('domain_region', 'domain_usage'):
        a = conn.execute("SELECT COUNT(*), COUNT(DISTINCT target) FROM relations "
                         "WHERE relation_type=?", (rt,)).fetchone()
        print('    %-14s %s 条 / %d 个目标名' % (rt, format(a[0], ','), a[1]))


def sec_samples(conn):
    says('§8 真实样例（看标签落在什么词上，别只看聚合数）')
    print('  --- 高语域密度的词（obsolete / archaic 最多的 8 个词）---')
    # 这些词只有源里有；库侧没有 tags，所以直接用源里的已扫标记给不出词形
    print('  （源侧没有把「哪个词」写进内存 —— 用 §2 的标签反查需要重扫，'
          '本节的目的是看分布不猜词，故从库侧取样）')
    print()
    print('  --- 库里 domain_topic 的几个具体词 ---')
    for w in ('bank', 'run', 'happy', 'money', 'surgery'):
        rows = conn.execute(
            "SELECT target FROM relations WHERE relation_type='domain_topic' AND word=? "
            "ORDER BY target LIMIT 6", (w,)).fetchall()
        if rows:
            print('    %-8s → %s' % (w, ', '.join(r[0] for r in rows)))
        else:
            print('    %-8s → （无 topic）' % w)


def sec_watch(st):
    says('§9 观察名单的词（用户真会查的词，语域到底标了什么）')
    for w in WATCHLIST:
        rows = st['watch'].get(w)
        if not rows:
            print('\n  %-12s （源里没有这个词条）' % w)
            continue
        print('\n  %-12s 共 %d 个条目' % (w, len(rows)))
        for r in rows[:4]:
            print('    line %-8d pos=%-11s' % (r['line'], r['pos']))
            for sn in r['senses']:
                if not sn['g']:
                    continue
                regs = [t for t in sn['tags'] if t in REGISTER_TAGS]
                other = [t for t in sn['tags'] if t not in REGISTER_TAGS]
                print('      · %s' % sn['g'])
                if regs:
                    print('        语域: %s' % ', '.join('%s→%s' % (t, REGISTER_TAGS[t][1]) for t in regs))
                if sn['topics']:
                    print('        主题: %s' % ', '.join(sn['topics']))
                if other:
                    print('        其他标签: %s' % ', '.join(other[:8]))


SECTIONS = {
    1: ('源侧总览', lambda st, conn: sec_overview(st)),
    2: ('标签词表', lambda st, conn: sec_tag_vocab(st)),
    3: ('语域覆盖', lambda st, conn: sec_register_coverage(st)),
    4: ('topics 现状', lambda st, conn: sec_topics(st)),
    5: ('与主库对账', sec_db_join),
    6: ('歧义', lambda st, conn: sec_ambiguity(st)),
    7: ('WordNet 主题域', lambda st, conn: sec_wordnet_topic(conn)),
    8: ('真实样例', lambda st, conn: sec_samples(conn)),
    9: ('观察名单', lambda st, conn: sec_watch(st)),
}
NEEDS_SCAN = {1, 2, 3, 4, 5, 6, 9}


def main():
    ap = argparse.ArgumentParser(description='语域 + 主题打标前置测量（只读）')
    ap.add_argument('--section', type=int, default=0, help='只跑某一节（默认全部）')
    ap.add_argument('--no-scan', action='store_true', help='跳过依赖大扫描的节')
    args = ap.parse_args()

    todo = [args.section] if args.section else sorted(SECTIONS)
    need_scan = any(s in NEEDS_SCAN for s in todo) and not args.no_scan
    st = scan() if need_scan else None
    conn = connect()
    print('\n测量口径：语域表直接 import 自 web_service/register_taxonomy.py'
          '（14 个 code → 6 个组，唯一权威，脚本里没有第二份表）；'
          '\n全量扫描，未抽样。')

    for s in todo:
        name, fn = SECTIONS[s]
        if s in NEEDS_SCAN and st is None:
            print('\n（跳过 §%d %s：--no-scan）' % (s, name))
            continue
        fn(st, conn)

    print('\n\n测量完成。本脚本自身只读：不建表、不写库。'
          '（写入是 data_processing/backfill_sense_tags.py 的事，需显式 --apply）')


if __name__ == '__main__':
    main()
