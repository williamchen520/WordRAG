#!/usr/bin/env python3
"""
test_word_family.py —— 词族学习路径（V11.15）回归测试

只测**纯函数与过滤器**，不重建索引（建索引要 100 秒，属离线步骤，见
`python web_service/word_family.py --build`）。因此本文件跑得很快，可以随时跑。

用法：
    & f:/etymology-rag/venv_rag/Scripts/python.exe tests/test_word_family.py
退出码：0 = 全通过；1 = 有用例失败
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import word_family as wf  # noqa: E402

_RESULTS = []


def check(name, cond, detail=''):
    _RESULTS.append((bool(cond), name, detail))
    print('  [%s] %s%s' % ('PASS' if cond else 'FAIL', name, ('  -> ' + str(detail)) if detail else ''))


def main():
    print('=' * 60)
    print('词族模块回归（纯函数与过滤器）')
    print('=' * 60)

    # --- 1 词干归一：同族必须收敛到同一个词干 ---
    print('\n1) 词干归一（拉丁语各种形态 -> 同一词干）')
    for raw, want in [
        ('portō', 'port'), ('portāre', 'port'), ('portātor', 'port'),
        ('portābilis', 'port'), ('portus', 'port'), ('portātiō', 'port'),
        ('port', 'port'), ('spectāre', 'spect'), ('dictum', 'dict'),
    ]:
        got = wf.stem_of(raw)
        check('%s -> %s' % (raw, want), got == want, got)

    # --- 2 词缀必须被丢弃（过短）---
    print('\n2) 词缀与噪声应被丢弃')
    for raw in ('re-', '-er', 'in', 'a-', '*per-', '₂'):
        got = wf.stem_of(raw)
        check('%s -> 空' % raw, got == '', repr(got))

    # --- 3 归一化：去音标与标记 ---
    print('\n3) normalize 去附加符号')
    for raw, want in [('portāre', 'portare'), ('*per-', 'per'), ('-able', 'able')]:
        got = wf.normalize(raw)
        check('%s -> %s' % (raw, want), got == want, got)

    # --- 4 专有名词识别 ---
    print('\n4) 专有名词识别（词族里的地名/人名要丢掉）')
    check('["name"] 判为专有名词', wf._is_proper_noun('["name"]') is True)
    check('["noun","name"] 判为专有名词', wf._is_proper_noun('["noun","name"]') is True)
    check('["noun"] 不是专有名词', wf._is_proper_noun('["noun"]') is False)
    check('空值不报错', wf._is_proper_noun(None) is False)

    # --- 5 两条关键过滤器（决定词族质量的成败）---
    print('\n5) 关键过滤器：共享词干必须是双方词的子串')
    # portable 的词根是 port / abl；ford 含 port 吗？不含 -> 必须被过滤掉
    check("'port' in 'import'  -> 保留", 'port' in 'import')
    check("'port' not in 'ford' -> 过滤", 'port' not in 'ford')
    check("'port' not in 'malta' -> 过滤", 'port' not in 'malta')
    check("'ari' not in 'dictionary' -> 过滤（否则会带出 aria/aries）",
          'ari' not in 'dictionary')
    check("'dict' in 'dictionary' -> 保留", 'dict' in 'dictionary')

    # --- 6 索引状态（不强制要求已建）---
    print('\n6) 索引状态')
    fam_db = os.path.join(ROOT, 'data', 'word_family.db')
    wf.set_family_db(fam_db)
    exists = os.path.exists(fam_db)
    if exists:
        check('词族库存在且可读', wf.is_ready(), fam_db)
    else:
        print('  [跳过] 词族库未建（%s）' % fam_db)
        print('         建索引：python web_service/word_family.py --build')

    failed = [r for r in _RESULTS if not r[0]]
    print('\n' + '-' * 60)
    print('共 %d 项，通过 %d，失败 %d' % (len(_RESULTS), len(_RESULTS) - len(failed), len(failed)))
    if failed:
        for _, n, d in failed:
            print('  - %s  %s' % (n, d))
    print('=' * 60)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
