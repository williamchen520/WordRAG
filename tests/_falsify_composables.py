#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""_falsify_composables.py —— 证明 check_composables 的判据真的会红。

三个变异：
  A 去掉 composable 的 `// @ts-check`
  B index.html 不再加载 composable
  C 工厂不再返回 searchHistory

还原统一走 `_falsify_io`（原始字节 + finally + atexit/SIGTERM 兜底）。
用法：python tests/_falsify_composables.py
"""
import os
import subprocess
import sys

from _falsify_io import PY, AnchorMissing, mutated, verify_restored

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, 'tests', 'check_composables.py')
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
COMP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-search-session.js')
AI = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-ai-session.js')
SHELL = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-shell-session.js')
GRAPH = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-graph-session.js')
VOCAB = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-vocab-session.js')
QUIZ = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-quiz-session.js')
LOOKUP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-lookup-session.js')
SYNC = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-sync-session.js')
DETAIL = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-detail-session.js')
LOCAL = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-local-ui-session.js')


def mutate(name, path, old, new):
    try:
        with mutated(path, old, new):
            r = subprocess.run([PY, GUARD], capture_output=True, text=True,
                               encoding='utf-8', timeout=30)
    except AnchorMissing:
        print('  [skip] 锚点没命中：%s' % name)
        return False
    except subprocess.TimeoutExpired:
        print('  MISS %s  rc=TIMEOUT' % name)
        return False
    hit = r.returncode != 0
    print('  %s %s  rc=%d' % ('HIT ' if hit else 'MISS', name, r.returncode))
    return hit


def main():
    print('=== 假绿检验：composables 契约 ===')
    results = [
        mutate('A 去掉 @ts-check', COMP,
               '// @ts-check\n', ''),
        mutate('B index 不再加载 composable', INDEX,
               '    <script src="js/use-search-session.js"></script>\n', ''),
        mutate('C 工厂不再返回 searchHistory', COMP,
               '        searchHistory: searchHistory,\n', ''),
        mutate('D AI 工厂不再返回 aiSettings', AI,
               '        aiSettings: aiSettings,\n', ''),
        mutate('E Shell 工厂不再返回 activeTab', SHELL,
               '        activeTab: activeTab,\n', ''),
        mutate('F Graph 工厂不再返回 graphReady', GRAPH,
               '        graphReady: graphReady,\n', ''),
        mutate('G Vocab 工厂不再返回 vocabWords', VOCAB,
               '        vocabWords: vocabWords,\n', ''),
        mutate('H Quiz 工厂不再返回 quizActive', QUIZ,
               '        quizActive: quizActive,\n', ''),
        mutate('I Lookup 工厂不再返回 familyWord', LOOKUP,
               '        familyWord: familyWord,\n', ''),
        mutate('J Sync 工厂不再返回 syncUser', SYNC,
               '        syncUser: syncUser,\n', ''),
        mutate('K Detail 工厂不再返回 morphologyLoading', DETAIL,
               '        morphologyLoading: morphologyLoading,\n', ''),
        mutate('L LocalUi 工厂不再返回 soundEnabled', LOCAL,
               '        soundEnabled: soundEnabled,\n', ''),
    ]
    hits = sum(1 for r in results if r)
    print('\n变异 %d 个：命中 %d，未命中 %d' % (len(results), hits, len(results) - hits))
    if not verify_restored():
        return 1
    return 0 if hits == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
