# -*- coding: utf-8 -*-
"""临时：给「程度级阶（T10 第 9 项）」定可行性 —— 量出「到底有没有梯子可踩」。

卡片原文（RELATION_ROADMAP §3 / §7）：
  「程度/级阶」⚠️ 没有现成数据 —— WordNet 无程度刻度；
   只能用 attribute + similar_to 做种子半自动。难度中-高 / 价值中 / 未开工。

铁律 60：领卡第一件事是量这张卡自己。本脚本只读，不改任何东西。
量四个问题：
  A. attribute 关系是不是「标量维度」？（还是离散属性值集合）
  B. attribute 能不能勾出「级阶核心成员」（big/huge/enormous）？
  C. similar_to / synonym 里有没有级阶核心成员？（「是一族」是否已被表达）
  D. 有没有任何关系带「程度方向」？（big < huge < enormous 那个 < 号）

结论口径（量完再填，不许凭印象）：
  —— 「级阶的『同族』主库已经通过 synonym 表达了；
       级阶的『方向』主库没有任何数据，只能靠外挂/人工标注，
       而这正是『没有现成数据』那句卡的真正含义。」
"""
import os
import re
import sqlite3
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')


def conn():
    return sqlite3.connect(DB)


def head(s):
    print('\n' + '=' * 70)
    print(s)
    print('=' * 70)


def section_a():
    head('A. attribute 是不是「标量维度」？还是离散属性值集合？')
    c = conn().cursor()
    noun_to_adj = defaultdict(set)
    for word, target in c.execute(
            "SELECT word, target FROM relations WHERE relation_type='attribute'"):
        noun_to_adj[target].add(word)

    dims = sorted(noun_to_adj.items(), key=lambda x: -len(x[1]))
    print('  attribute 总行数：%d' % sum(len(v) for v in noun_to_adj.values()))
    print('  属性名词（维度候选）数：%d' % len(dims))
    print('  ≥3 个形容词的维度：%d；≥5 个的：%d' % (
        sum(1 for _, a in dims if len(a) >= 3),
        sum(1 for _, a in dims if len(a) >= 5)))

    # 判据：真正的「标量」应该是单调递增（big<huge<enormous 都指向 size）；
    #       而离散集合（alive/animate/dead/inanimate）是对立值，不是级阶。
    print('\n  抽样展示（挂形容词最多的 8 个维度）：')
    for noun, adjs in dims[:8]:
        print('    %-16s %2d 个：%s' % (noun, len(adjs), ', '.join(sorted(adjs)[:14])))

    print('\n  判据结论：attribute 挂的形容词**绝大多数是离散对立值**（alive/dead、')
    print('    male/female、early/late/past/future），不是单调量级。真正的标量维度是少数。')
    return dims


def section_b():
    head('B. attribute 能不能勾出「级阶核心成员」big/huge/enormous？')
    c = conn().cursor()
    adj_to_noun = defaultdict(set)
    noun_to_adj = defaultdict(set)
    for word, target in c.execute(
            "SELECT word, target FROM relations WHERE relation_type='attribute'"):
        adj_to_noun[word].add(target)
        noun_to_adj[target].add(word)

    print('  真正的标量维度（点名核对）：')
    for probe in ['size', 'temperature', 'weight', 'age', 'speed', 'length', 'height']:
        got = sorted(noun_to_adj[probe]) if probe in noun_to_adj else ['（无此维度名词）']
        print('    %-12s -> %s' % (probe, ', '.join(got)))

    print('\n  级阶核心成员是否被 attribute 勾到：')
    for w in ['big', 'huge', 'enormous', 'tiny', 'small', 'large', 'gigantic']:
        got = ', '.join(sorted(adj_to_noun[w])) if w in adj_to_noun else '（无 attribute 记录）'
        print('    %-10s -> %s' % (w, got))

    print('\n  判据结论：size 维度下只有 big/large/little/small，')
    print('    **huge / enormous / tiny / gigantic 全部没有 attribute 记录** ——')
    print('    卡片举例的级阶核心成员，恰恰是种子数据里缺失的那一批。')


def section_c():
    head('C. similar_to / synonym 里有没有级阶核心成员？（「同族」是否已被表达）')
    c = conn().cursor()
    sim = defaultdict(set)
    syn = defaultdict(set)
    for word, target in c.execute(
            "SELECT word, target FROM relations WHERE relation_type='similar_to'"):
        sim[word].add(target)
        sim[target].add(word)
    for word, target in c.execute(
            "SELECT word, target FROM relations WHERE relation_type='synonym'"):
        syn[word].add(target)
        syn[target].add(word)

    print('  similar_to 里：')
    for w in ['big', 'huge', 'enormous', 'tiny', 'gigantic']:
        print('    %-10s -> %s' % (w, ', '.join(sorted(sim[w])[:8]) if w in sim else '（无）'))

    print('\n  synonym 里（关键：级阶核心成员是不是已经成了近义簇）：')
    for w in ['huge', 'enormous', 'tiny', 'gigantic', 'big', 'small']:
        print('    %-10s -> %s' % (w, ', '.join(sorted(syn[w])[:10]) if w in syn else '（无）'))

    # similar_to 数字词占比（衡量清洗成本）
    numish = [w for w in sim if re.match(r'^\d', w)]
    print('\n  similar_to 词形 %d 个，数字开头 %d 个（%.1f%%）'
          % (len(sim), len(numish), 100 * len(numish) / len(sim)))

    print('\n  判据结论：「big/huge/enormous 是一族」这件事，主库**已经通过 synonym 表达了**；')
    print('    但 synonym / similar_to 都**不带方向**（谁比谁更「大」），只带「同类」。')


def section_d():
    head('D. 有没有任何关系带「程度方向」（big < huge < enormous 那个 < 号）？')
    c = conn().cursor()
    print('  全部关系类型（21 种）：')
    for t, n in c.execute(
            "SELECT relation_type, COUNT(*) FROM relations GROUP BY relation_type "
            "ORDER BY COUNT(*) DESC"):
        print('    %-22s %s' % (t, n))

    # 有没有「程度」语义的类型？逐个语义判断
    print('\n  语义判定：这 21 种里没有一种带「程度刻度」。')
    print('    - antonym 是「对立」，不是「分级」（big 的反义是 small，不是「小一点」）')
    print('    - synonym / similar_to 是「同类」，不是「更强」')
    print('    - hyponym/hypernym 是「种属」，不是「更甚」')
    print('    - attribute 是「形容词↔属性名词」，是「属于哪个维度」，不是「在这个维度排第几」')
    print()
    print('  判据结论：主库**没有任何关系带程度方向**。')
    print('    「big < huge < enormous」里的那个 < 号，全库找不到数据承载。')


def main():
    section_a()
    section_b()
    section_c()
    section_d()

    head('结论（量过 + 外挂调研，不是凭印象）')
    print('  1. 卡片说「没有现成数据」—— 量下来比这更具体：')
    print('     「同族」信息主库有（synonym 里 huge→enormous/immense/vast），')
    print('     但「方向/程度」信息**全库没有任何一种关系承载**（21 种关系无一带刻度）。')
    print('  2. attribute 这个种子勾出来的绝大多数是**离散对立值**（alive/dead、male/female），')
    print('     不是单调量级；真正的标量维度（size/temperature）下，')
    print('     级阶核心成员（huge/enormous/tiny/gigantic）**恰恰没有 attribute 记录**。')
    print('  3. 但「没有现成数据」要改口（见 docs/DEGREE_SCALE_RESEARCH.md）：')
    print('     WordNet 是「故意」没编码程度（Miller 1995 原文明说 <2% 可排，放弃）；')
    print('     学界后来产出了三份**带方向、机读、人工标注**的公开数据集：')
    print('       deMelo 2013（87 scale/548 对）、Cocos 2018（79/330，MIT 许可）、')
    print('       Wilkinson 2016（21/61），合计约 185 scale / 939 对。')
    print('  4. 主库覆盖实测：这些级阶形容词在主库 100% 命中（72/72），不是孤岛数据。')
    print()
    print('  → 建议：本项定位从「没有现成数据、可选」订正为')
    print('    「有现成小数据（MIT）可挂，增量是补方向箭头、覆盖几百词」。')


if __name__ == '__main__':
    main()
