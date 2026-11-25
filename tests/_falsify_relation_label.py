#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_relation_label.py —— 假绿检验：证明 `check_relation_label.py` 会红。

每个变异对着守卫里**一条具体断言**：变异 → 那条必须 FAIL。
命中 = 守卫真在守；MISS = 守卫是摆设（或者断言写成了恒真）。

为什么要这份：V11.116 踩过「rc=1 但 0 个 FAIL」——那时是守卫自己崩了，不是发现了问题。
所以这里同时要求：**变异后 rc≠0 且输出里真的有 FAIL**；只有 rc≠0 但一个 FAIL 都没有 = MISS。

变异清单（都在 `web_service/relation_label.py`，D6 在 `web_api.py`）：
  D1 不剥 `<…>`               → §1 全部该红
  D2 不去语言码前缀            → §1 的 `la-new:` / `grc:` 该红
  D3 不剔占位符                → §2 的 `-` / `+` 该红
  D4 不剔英文释义              → §2 的 300px 释义该红
  D5 不去重                    → §3「10 行 → 7 条」该红
  D6 只清 flat 不清 by_source  → §4.3 该红（词条页仍是脏的）
  D7 非词素类也清洗            → §1.12/§1.13 该红（多词短语被当成释义剔掉）
  D8 清洗不幂等（再补一刀）     → §5.1 该红
  D9 只清 target 不带 target_raw → §4.4 该红

用法：./venv_rag/Scripts/python.exe tests/_falsify_relation_label.py
"""
import os
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import AnchorMissing, mutated, verify_restored  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
LIB = os.path.join(ROOT, 'web_service', 'relation_label.py')
# P2：`query_relations_flat` / `query_relations_by_source` 已迁至 query_layer 的
# query_graph.py。D6/D9 打的是这两条接线，靶文件必须跟着函数走。
API = os.path.join(ROOT, 'web_service', 'query_graph.py')
GUARD = os.path.join(ROOT, 'tests', 'check_relation_label.py')


def read(p):
    # 按通用换行读：checkout 后工作区是 CRLF，带 \n 的多行锚点会静默失配。
    with open(p, 'r', encoding='utf-8') as fh:
        return fh.read()


def run():
    return subprocess.run([PY, GUARD], capture_output=True, text=True, encoding='utf-8')


def mutate(name, old, new, path=LIB):
    try:
        with mutated(path, old, new):
            r = run()
    except AnchorMissing:
        # 锚点过时 ≠ 守卫没红。静默 skip 会让「靶子早就失效」看起来像「全绿」。
        print('  [skip] 锚点没命中（靶子需要重新定位）：%s' % name)
        return None
    out = (r.stdout or '') + (r.stderr or '')
    fails = out.count('FAIL §')
    # 「rc≠0 但 0 个 FAIL」= 守卫自己崩了 → 不算命中
    hit = r.returncode != 0 and fails > 0
    print('  %-5s %-22s rc=%d  FAIL=%d' % ('HIT' if hit else 'MISS', name, r.returncode, fails))
    return hit


def main():
    results = []
    results.append(mutate('D1 不剥 <…>',
                          's = morph_shape.clean_morph_form(raw)',
                          's = raw'))
    results.append(mutate('D2 不去语言码前缀',
                          "s = _LANG_PREFIX.sub('', s).strip()",
                          's = s.strip()'))
    results.append(mutate('D3 不剔占位符',
                          'if not morph_shape.usable_morph_form(s):\n        return None',
                          'pass'))
    results.append(mutate('D4 不剔英文释义',
                          'if morph_shape.is_gloss_morph_form(s):\n        return None',
                          'pass'))
    results.append(mutate('D5 不去重',
                          'if key in seen:\n            continue\n        seen.add(key)',
                          'pass'))
    results.append(mutate('D6 只清 flat 不清 by_source',
                          '        label = relation_label.display_label(row[\'relation_type\'], raw)\n'
                          "        if label is None:\n            continue          # 占位符 / 纯释义，不进界面",
                          "        label = raw\n        if False:\n            continue",
                          path=API))
    results.append(mutate('D7 非词素类也清洗',
                          'if rel_type not in MORPHEME_RELATION_TYPES:\n        return raw',
                          'pass'))
    results.append(mutate('D8 清洗不幂等',
                          'return s\n\n\ndef clean_targets',
                          'return s + (\' \' if s and s[-1] != \' \' else \'\')\n\n\ndef clean_targets'))
    results.append(mutate('D9 不带 target_raw',
                          "if label != raw:\n            item['target_raw'] = raw",
                          'if label != raw:\n            pass',
                          path=API))

    hit = sum(1 for r in results if r)
    skipped = sum(1 for r in results if r is None)
    print('\n变异 %d 个：命中 %d / 未命中 %d / 跳过 %d'
          % (len(results) - skipped, hit, len(results) - skipped - hit, skipped))
    if not verify_restored():
        return 2            # 没还原比没命中更严重：生产文件被留在改坏状态

    return 0 if hit == len(results) - skipped and skipped == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
