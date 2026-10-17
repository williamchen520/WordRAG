# -*- coding: utf-8 -*-
"""wordfreq 与主库的对账（只读）：现代词频到底能补多少。

为什么要有它：现在的词频信号来自 **1961 年**的 Brown（`word_family.db` 的 `word_freq`，21,569 行），
而它是词族排序（V11.18）的主信号。wordfreq 的数据源是 Wikipedia + 字幕 + 新闻 + Twitter，
比 Brown 晚 60 年，且直接给 **Zipf 值**（0–8，越大越常见），不是排名 —— 两者单位不同，不能混。

wordfreq 不是项目依赖，本脚本靠 `--wordfreq-path` 把临时安装目录塞进 sys.path：

    pip install --target /tmp/wf wordfreq==3.1.1
    ./venv_rag/Scripts/python.exe tests/measure_wordfreq_coverage.py --wordfreq-path /tmp/wf

不写文件、不联网（安装那一步除外）。
"""
import argparse
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
DEFAULT_FAMILY = os.path.join(ROOT, 'data', 'word_family.db')


def hr(title):
    print('\n' + '=' * 78)
    print(title)
    print('=' * 78)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wordfreq-path', required=True, help='pip --target 装出来的目录')
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--family', default=DEFAULT_FAMILY)
    a = ap.parse_args()

    sys.path.insert(0, os.path.abspath(a.wordfreq_path))
    try:
        from wordfreq import zipf_frequency, iter_wordlist
        import wordfreq as wf
    except ImportError as e:
        raise SystemExit('导入 wordfreq 失败（%s）——先 pip install --target <dir> wordfreq==3.1.1' % e)

    conn = sqlite3.connect('file:%s?mode=ro' % a.db.replace('\\', '/'), uri=True)
    main_words = {r[0] for r in conn.execute('select distinct lower(word) from words')}
    rows = conn.execute(
        "select lower(word) as w, sum(json_array_length(definitions)) as d "
        "from words where json_valid(definitions) group by w order by d desc limit 200000"
    ).fetchall()

    hr('§1 wordfreq 版本与语言表')
    try:
        from importlib.metadata import version as _pkg_version
        _ver = _pkg_version('wordfreq')
    except Exception:
        _ver = '?'
    print('版本               %s' % _ver)
    en = list(iter_wordlist('en'))
    en_set = set(en)
    print('英语词表大小        %s（`iter_wordlist` 按频次降序）' % format(len(en), ','))
    print('排名 → Zipf 对照    %s' % ', '.join(
        '#%s=%.2f' % (format(i + 1, ','), zipf_frequency(en[i], 'en')) for i in (0, 99, 999, 4999, 19999, 49999, 99999)))

    hr('§2 对主库词形的覆盖（分母：去重词形）')
    hit = main_words & en_set
    print('主库去重词形        %s' % format(len(main_words), ','))
    print('wordfreq 能查到      %s  = %.2f%%' % (format(len(hit), ','), len(hit) * 100.0 / len(main_words)))

    fam = sqlite3.connect('file:%s?mode=ro' % a.family.replace('\\', '/'), uri=True)
    freq = {r[0] for r in fam.execute('select word from word_freq')}
    print('现存 word_freq      %s  = %.2f%%' % (format(len(freq), ','), len(freq & main_words) * 100.0 / len(main_words)))
    print('两源并集            %s  = %.2f%%' % (format(len((hit | freq) & main_words), ','),
                                          len((hit | freq) & main_words) * 100.0 / len(main_words)))
    print('只在 wordfreq       %s' % format(len(hit - freq), ','))

    hr('§3 按义项数排序的前 N 个词（近似「用户真会查的词」）')
    for n in (20000, 50000, 100000, 200000):
        head = {r[0] for r in rows[:n]}
        if not head:
            continue
        h = head & en_set
        print('前 %-8s 词：wordfreq 覆盖 %-8s = %5.2f%%  | 现 word_freq 覆盖 %5.2f%%'
              % (format(n, ','), format(len(h), ','), len(h) * 100.0 / len(head),
                 len(head & freq) * 100.0 / len(head)))

    hr('§4 口径警告')
    print('· wordfreq 给的是 **Zipf 值**（浮点，0–8），不是频次也不是排名。')
    print('  要和现有 `word_freq.count` 混用，必须先定义同一口径（例如只当排序键、且降级规则说清楚），')
    print('  否则就是 V11.36 那类「单位不同却直接比大小」的事故。')
    print('· wordfreq 的英语数据主要来自 Wikipedia/字幕/新闻/Twitter，**口语与网络词偏多**，')
    print('  书面学术词偏少 —— 与 Brown（书面）正好互补，不是替代关系。')
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
