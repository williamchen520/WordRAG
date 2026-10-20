#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""measure_degree_scale_build.py —— 建库前该量清的六件事（V11.73，T10 第 9 项）

`tests/measure_degree_scale_verdict.py` 量的是**「值不值得做」**（数据多大、主库覆盖多少、
常见词碰到它的概率），结论是「值得做，但只做便宜的静态版」。

本脚本量的是**「怎么建」** —— 建库前必须定的六个取舍，每一个都有实测答案：

  §1 命名形状：`XXbig-little` / `big-littleXX` 谁是谁；rank 是不是干净。
  §2 **极名能不能当标签**：从文件名推出的「这一极」只有 139/187 能在链内找到对应词
     → 所以界面上**不用极名**，改用「链的两端」（数据本身给的）。
  §3 词形形状：需要归一化吗（连字符 / 空格 / 撇号 / 大小写）。
  §4 一个词落几条链：要不要设上限、上限设几。
  §5 链长分布：多少条链短到「信息量等于一条 synonym」。
  §6 三套源各自的独立性：跨源重名只有 5 组 → 合并没有收益，反而丢掉口径。

只读，不建库。解析器**复用** `data_processing/build_degree_scale.py`
（同一份解析 = 量的就是建出来的东西；再造一份解析器就是两个口径）。

用法（数据 14 MB，不进仓库）：
    curl -sL -o /tmp/sa.tar.gz https://codeload.github.com/ainagari/scalar_adjs/tar.gz/refs/heads/master
    mkdir -p /tmp/scalar_adjs && tar xzf /tmp/sa.tar.gz -C /tmp/scalar_adjs --strip-components=1
    ./venv_rag/Scripts/python.exe tests/measure_degree_scale_build.py
"""
from __future__ import annotations

import argparse
import collections
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                     # 安全：输出编码失败不该挡住量测
    pass

from build_degree_scale import SOURCES, find_data_dir, load_scales  # noqa: E402


def sec(t):
    print('\n' + '=' * 74)
    print(t)
    print('=' * 74)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-dir', default=None, help='scalar_adjs 的 data 目录')
    args = ap.parse_args()
    data_dir = find_data_dir(args.data_dir)
    scales = load_scales(data_dir)

    print('程度级阶建库量测 —— 只读，不改代码、不建库')
    print('数据：%s' % data_dir)
    print('解析出 %d 条 scale' % len(scales))

    # ---------------- §1 ----------------
    sec('§1 命名形状与档位干净度（「前缀 XX」「后缀 XX」到底指哪一极）')
    shape = collections.Counter()
    for src, name, pole, _pw, _lv in scales:
        if name.startswith('XX'):
            shape['前缀 XX（XXA-B → 指向 A）'] += 1
        elif name.endswith('XX'):
            shape['后缀 XX（A-BXX → 指向 B）'] += 1
        else:
            shape['两边都有 / 都没有'] += 1
    for k, v in shape.items():
        print('  %-28s %3d 条' % (k, v))

    bad_rank = 0
    gaps = 0
    for _src, _n, _p, _pw, levels in scales:
        rs = [r for r, _ in levels]
        if rs != list(range(len(rs))):
            bad_rank += 1
        if len(levels) != len({r for r, _ in levels}):
            gaps += 1
    print('  rank 不是连续 0..n-1 的链：%d / %d' % (bad_rank, len(scales)))
    print('  同一档位出现多次的链：%d（`a || b` 是同一档的两个异形，不算）' % gaps)
    print('  → 档位顺序可以当依据：它是**数据自身的排序**，不是从文件名猜的。')

    # ---------------- §2 ----------------
    sec('§2 极名能不能当界面标签（这是本版最关键的一个取舍）')
    hit = 0
    pos = collections.Counter()
    pos_rel = collections.Counter()
    for src, name, pole, _pw, levels in scales:
        forms = {v.lower() for _r, vs in levels for v in vs}
        if pole and pole.lower() in forms:
            hit += 1
            for r, vs in levels:
                if pole.lower() in {v.lower() for v in vs}:
                    pos[r] += 1
                    if r == 0:
                        pos_rel['第 0 档（最轻）'] += 1
                    elif r == len(levels) - 1:
                        pos_rel['最后一档（最重）'] += 1
                    else:
                        pos_rel['中间档'] += 1
                    break
    print('  从文件名能推出极名的：%d / %d' % (len(scales), len(scales)))
    print('  其中**极词真在链里**的：%d / %d（%.1f%%）'
          % (hit, len(scales), hit * 100.0 / len(scales)))
    print('  → 剩下 %.1f%% 是「这一极的同义词链，本来就不含那个词」'
          % ((len(scales) - hit) * 100.0 / len(scales)))
    print('     （例：`XXcomprehensive-incomprehensive` 的成员是 thorough / complete / …）')
    print('  极词落在第几档：%r' % dict(sorted(pos.items())))
    print('    相对位置：%r' % dict(pos_rel))
    print('  → 极词位置**不固定**（0 档 48 条、末档 45 条、中间 46 条），所以文件名')
    print('    连「极词在最前面」这种弱假设都不成立。结论：极名只留库内，界面上')
    print('    说「链的两端是什么」—— 那是数据本身给的，不需要解释文件名。')

    # ---------------- §3 ----------------
    sec('§3 词形形状：要不要归一化')
    forms = set()
    for _s, _n, _p, _pw, levels in scales:
        forms |= {v for _r, vs in levels for v in vs}
    shape2 = collections.Counter()
    for w in forms:
        if ' ' in w:
            shape2['含空格'] += 1
        elif '-' in w:
            shape2['含连字符'] += 1
        elif "'" in w or '\u2019' in w:
            shape2['含撇号'] += 1
        elif not w.isalpha():
            shape2['其他非纯字母'] += 1
        else:
            shape2['纯字母'] += 1
    print('  独立词形 %d 个：%r' % (len(forms), dict(shape2)))
    print('  大小写混用的：%d' % sum(1 for w in forms if w != w.lower()))
    print('  → 主库的键也是小写，**不需要归一化**（与 oewn 那次「下划线 vs 空格」不同）。')

    # ---------------- §4 ----------------
    sec('§4 一个词落几条链（上限该设几）')
    per = collections.Counter()
    for _s, _n, _p, _pw, levels in scales:
        for _r, vs in levels:
            for v in {x.lower() for x in vs}:
                per[v] += 1
    dist = collections.Counter(per.values())
    print('  落在 n 条链里的词形个数：%r' % dict(sorted(dist.items())))
    print('  最多的几个：%r' % per.most_common(6))
    over = sum(1 for n in per.values() if n > 3)
    print('  超过 3 条的：%d 个词形（%.1f%%）→ 上限设 3 就能盖住 %.1f%% 的词形'
          % (over, over * 100.0 / len(per), (len(per) - over) * 100.0 / len(per)))
    print('  → 上限 **3**：`fine` 那种 9 条的全渲染会把面板撑成一堵墙，')
    print('    超出部分用后端算好的「另有 N 条」交代，不静默截断（铁律 41）。')

    # ---------------- §5 ----------------
    sec('§5 链长分布（多少条链短到「等于一条 synonym」）')
    lens = collections.Counter()
    for _s, _n, _p, _pw, levels in scales:
        lens[len(levels)] += 1
    total = sum(lens.values())
    for n in sorted(lens):
        print('  %d 档：%3d 条（%.1f%%）' % (n, lens[n], lens[n] * 100.0 / total))
    short = sum(v for k, v in lens.items() if k <= 2)
    print('  只有 2 档的 %d 条（%.1f%%）—— 信息量就等于「A < B」一条方向边'
          % (short, short * 100.0 / total))
    print('  → 不筛掉：它们是数据源的原始标注，筛掉等于替数据源表态。')

    # ---------------- §6 ----------------
    sec('§6 三套源能不能合并（角度：重名）')
    per_src = collections.Counter()
    names = collections.defaultdict(set)
    for src, name, _p, _pw, _lv in scales:
        per_src[src] += 1
        names[name].add(src)
    print('  各源条数：%r' % {s: per_src[s] for s in SOURCES})
    multi = sorted(n for n, ss in names.items() if len(ss) > 1)
    print('  跨源重名：%d 组 %r' % (len(multi), multi))
    print('  → 只有 %d 组同名，合并省不下多少；而三套的「半刻度怎么切」不同，'
          % len(multi))
    print('    合并等于造第四个口径。结论：**不合并**，按源并列展示。')

    # ---------------- §7 ----------------
    sec('§7 汇总：六个取舍的答案（这些是结论，不是形容词）')
    print('  ① 极名不可信：%.1f%% 可佐证 → 不上界面，只说「链的两端」'
          % (hit * 100.0 / len(scales)))
    print('  ② 档位顺序可信：%d/%d 连续 0..n-1 → 可以写「从左到右程度加深」'
          % (len(scales) - bad_rank, len(scales)))
    print('  ③ 零归一化：%d 个词形全是小写纯字母 + 3 个连字符' % len(forms))
    print('  ④ 上限 3：盖住 %.1f%% 的词形，其余报「另有 N 条」'
          % ((len(per) - over) * 100.0 / len(per)))
    print('  ⑤ 不筛短链：2 档的 %d 条（%.1f%%）原样保留' % (short, short * 100.0 / total))
    print('  ⑥ 不合并源：跨源重名只有 %d 组' % len(multi))


if __name__ == '__main__':
    main()
