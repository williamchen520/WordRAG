#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Composables 契约守卫（V11.136）。

`app.js` 的 setup 不再继续堆所有领域状态；第一块拆到
`frontend/vue_latest/js/use-search-session.js`。这个守卫钉住四件事：

1. 加载顺序：index.html 里 composable 必须在 `utils.js` 之后、`app.js` 之前；
2. 工厂存在：`window.createSearchSession` 且文件带 `// @ts-check`；
3. 返回契约：app.js 从工厂解构的 7 个名字，工厂必须全部返回；
4. 不回流：app.js 里不许再出现 `var searchWord = ref(` 这类重复定义，
   也不许自己再实现 `addToHistory` / `clearHistory`。

用法：python tests/check_composables.py；rc 0 = 通过。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')
APP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
COMP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-search-session.js')

EXPECTED_KEYS = [
    'searchWord', 'loading', 'error', 'wordInfo',
    'searchHistory', 'addToHistory', 'clearHistory',
]

PASS = 0
FAIL = 0


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % msg)
    else:
        FAIL += 1
        print('  FAIL %s' % msg)
    return bool(cond)


def main():
    global PASS, FAIL
    print('=== Composables 契约 ===')
    if not all(os.path.exists(p) for p in (INDEX, APP, COMP)):
        print('  FAIL 缺少 index.html / app.js / use-search-session.js')
        return 1

    html = open(INDEX, encoding='utf-8').read()
    app = open(APP, encoding='utf-8').read()
    comp = open(COMP, encoding='utf-8').read()

    scripts = re.findall(r'<script\s+src="js/([^"]+)"></script>', html)
    print('\n§1 加载顺序')
    ok('use-search-session.js' in scripts, 'index.html 加载了 use-search-session.js')
    ok('app.js' in scripts, 'index.html 仍加载 app.js')
    if 'use-search-session.js' in scripts and 'app.js' in scripts:
        i_comp = scripts.index('use-search-session.js')
        i_app = scripts.index('app.js')
        i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
        ok(i_comp < i_app, 'composable 排在 app.js 之前')
        ok(i_utils >= 0 and i_comp > i_utils,
           'composable 排在 utils.js 之后（readStoreJson 已定义）')
    else:
        ok(False, '脚本顺序无法检查')

    print('\n§2 工厂与类型标注')
    ok('// @ts-check' in comp, 'use-search-session.js 带 // @ts-check')
    ok('window.createSearchSession = function' in comp, '导出 window.createSearchSession')
    ok('window.createSearchSession(' in app, 'app.js 调用了 createSearchSession')
    ok('Vue.createApp' not in comp and '.mount(' not in comp,
       'composable 不创建/挂载 app（只做状态）')
    ok('fetch(' not in comp, 'composable 不发请求')

    print('\n§3 返回键 == app.js 解构键')
    for key in EXPECTED_KEYS:
        ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), comp) is not None,
           '工厂返回 %s' % key)
        ok(re.search(r'var\s+%s\s*=\s*searchSession\.%s\b' % (key, key), app),
           'app.js 解构 %s = searchSession.%s' % (key, key))

    print('\n§4 状态/逻辑不回流 app.js')
    for pat in (r'var\s+searchWord\s*=\s*ref\(',
                r'var\s+loading\s*=\s*ref\(',
                r'var\s+error\s*=\s*ref\(',
                r'var\s+wordInfo\s*=\s*ref\(',
                r'var\s+searchHistory\s*=\s*ref\(',
                r'var\s+addToHistory\s*=\s*function',
                r'var\s+clearHistory\s*=\s*function'):
        ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§5 AI composable 契约')
    AI = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-ai-session.js')
    if not os.path.exists(AI):
        ok(False, 'use-ai-session.js 存在')
    else:
        ai = open(AI, encoding='utf-8').read()
        ok('use-ai-session.js' in scripts, 'index.html 加载了 use-ai-session.js')
        if 'use-ai-session.js' in scripts and 'app.js' in scripts:
            i_ai = scripts.index('use-ai-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_ai < i_app, 'AI composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_ai > i_utils, 'AI composable 排在 utils.js 之后')
        ok('// @ts-check' in ai, 'use-ai-session.js 带 // @ts-check')
        ok('window.createAISession = function' in ai, '导出 window.createAISession')
        ok('window.createAISession(' in app, 'app.js 调用了 createAISession')
        for key in ('aiEnabled', 'aiStatus', 'aiModel', 'aiSettings',
                    'aiMessages', 'aiInput', 'aiLoading', 'aiSuggestions'):
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), ai) is not None,
               'AI 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*aiSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = aiSession.%s' % (key, key))
        for pat in (r'var\s+aiEnabled\s*=\s*ref\(',
                    r'var\s+aiSettings\s*=\s*reactive\(',
                    r'var\s+aiMessages\s*=\s*ref\(',
                    r'var\s+aiInput\s*=\s*ref\(',
                    r'var\s+aiLoading\s*=\s*ref\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§6 Shell composable 契约')
    SHELL = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-shell-session.js')
    if not os.path.exists(SHELL):
        ok(False, 'use-shell-session.js 存在')
    else:
        shell = open(SHELL, encoding='utf-8').read()
        ok('use-shell-session.js' in scripts, 'index.html 加载了 use-shell-session.js')
        if 'use-shell-session.js' in scripts and 'app.js' in scripts:
            i_shell = scripts.index('use-shell-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_shell < i_app, 'shell composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_shell > i_utils, 'shell composable 排在 utils.js 之后')
        ok('// @ts-check' in shell, 'use-shell-session.js 带 // @ts-check')
        ok('window.createShellSession = function' in shell, '导出 window.createShellSession')
        ok('window.createShellSession(' in app, 'app.js 调用了 createShellSession')
        for key in ('activeTab', 'tabs', 'quickWords', 'storageNotice',
                    'addStorageNotice', 'dismissStorageNotice', 'consent', 'help'):
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), shell) is not None,
               'Shell 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*shellSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = shellSession.%s' % (key, key))
        for pat in (r'var\s+activeTab\s*=\s*ref\(',
                    r'var\s+tabs\s*=\s*reactive\(',
                    r'var\s+quickWords\s*=\s*\[',
                    r'var\s+consent\s*=\s*reactive\(',
                    r'var\s+help\s*=\s*reactive\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§7 Graph composable 契约')
    GRAPH = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-graph-session.js')
    if not os.path.exists(GRAPH):
        ok(False, 'use-graph-session.js 存在')
    else:
        graph = open(GRAPH, encoding='utf-8').read()
        ok('use-graph-session.js' in scripts, 'index.html 加载了 use-graph-session.js')
        if 'use-graph-session.js' in scripts and 'app.js' in scripts:
            i_g = scripts.index('use-graph-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_g < i_app, 'graph composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_g > i_utils, 'graph composable 排在 utils.js 之后')
        ok('// @ts-check' in graph, 'use-graph-session.js 带 // @ts-check')
        ok('window.createGraphSession = function' in graph, '导出 window.createGraphSession')
        ok('window.createGraphSession(' in app, 'app.js 调用了 createGraphSession')
        gkeys = ['sourceFilter', 'slotFilter', 'tagFilter', 'relationsViewMode',
                 'showRelationTagFilter', 'graphReady', 'graphExportMsg', 'graphExportErr',
                 'ankiExportMsg', 'ankiExportErr', 'fullNetworkMode', 'radialMode',
                 'radialCanGoBack', 'radialCrumb', 'physicsEnabled', 'maxDepth',
                 'filterRelationType', 'selectedRelationTypes', 'filterActive',
                 'graphRelationTypes', 'showRelationFilter', 'graphStats',
                 'edgeFocusMode', 'displayDepth', 'fisheyeEnabled', 'edgeStyle',
                 'edgeStyleOptions', 'displayDepthOptions', 'relationTypeOptions',
                 'nodeInfoVisible', 'nodeInfoLoading', 'nodeInfoData', 'nodeInfoPosition']
        for key in gkeys:
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), graph) is not None,
               'Graph 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*graphSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = graphSession.%s' % (key, key))
        for pat in (r'var\s+sourceFilter\s*=\s*ref\(',
                    r'var\s+graphReady\s*=\s*ref\(',
                    r'var\s+graphStats\s*=\s*reactive\(',
                    r'var\s+nodeInfoData\s*=\s*reactive\(',
                    r'var\s+relationTypeOptions\s*=\s*\['):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§8 Vocab composable 契约')
    VOCAB = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-vocab-session.js')
    if not os.path.exists(VOCAB):
        ok(False, 'use-vocab-session.js 存在')
    else:
        vocab = open(VOCAB, encoding='utf-8').read()
        ok('use-vocab-session.js' in scripts, 'index.html 加载了 use-vocab-session.js')
        if 'use-vocab-session.js' in scripts and 'app.js' in scripts:
            i_v = scripts.index('use-vocab-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_v < i_app, 'vocab composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_v > i_utils, 'vocab composable 排在 utils.js 之后')
        ok('// @ts-check' in vocab, 'use-vocab-session.js 带 // @ts-check')
        ok('window.createVocabSession = function' in vocab, '导出 window.createVocabSession')
        ok('window.createVocabSession(' in app, 'app.js 调用了 createVocabSession')
        vkeys = ['vocabWords', 'vocabSettings', 'vocabActiveTab', 'vocabDecks',
                 'activeDeckId', 'newDeckName', 'newDeckPlanDays', 'createNewDeck',
                 'reportTab', 'adviceOpen', 'adviceKind', 'adviceLoading',
                 'adviceText', 'adviceError', 'adviceScope', 'advicePrompt',
                 'tipWord', 'tipLoading', 'tipText', 'tipError',
                 'planFormDailyNew', 'planMsg', 'planErr']
        for key in vkeys:
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), vocab) is not None,
               'Vocab 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*vocabSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = vocabSession.%s' % (key, key))
        for pat in (r'var\s+vocabWords\s*=\s*ref\(',
                    r'var\s+vocabSettings\s*=\s*ref\(',
                    r'var\s+vocabDecks\s*=\s*ref\(',
                    r'var\s+adviceOpen\s*=\s*ref\(',
                    r'var\s+planFormDailyNew\s*=\s*ref\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§9 Quiz composable 契约')
    QUIZ = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-quiz-session.js')
    if not os.path.exists(QUIZ):
        ok(False, 'use-quiz-session.js 存在')
    else:
        quiz = open(QUIZ, encoding='utf-8').read()
        ok('use-quiz-session.js' in scripts, 'index.html 加载了 use-quiz-session.js')
        if 'use-quiz-session.js' in scripts and 'app.js' in scripts:
            i_q = scripts.index('use-quiz-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_q < i_app, 'quiz composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_q > i_utils, 'quiz composable 排在 utils.js 之后')
        ok('// @ts-check' in quiz, 'use-quiz-session.js 带 // @ts-check')
        ok('window.createQuizSession = function' in quiz, '导出 window.createQuizSession')
        ok('window.createQuizSession(' in app, 'app.js 调用了 createQuizSession')
        qkeys = ['quizActive', 'quizMode', 'quizQuestions', 'quizIndex',
                 'quizInput', 'quizPicked', 'quizAnswered', 'quizLastCorrect',
                 'quizResults', 'quizFinished', 'quizStartedAt', 'clozeItems',
                 'clozeLoading', 'clozeProgress', 'clozeSkipped',
                 'clozeHintUsed', 'clozeMsg', 'clozeErr']
        for key in qkeys:
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), quiz) is not None,
               'Quiz 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*quizSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = quizSession.%s' % (key, key))
        for pat in (r'var\s+quizActive\s*=\s*ref\(',
                    r'var\s+quizQuestions\s*=\s*ref\(',
                    r'var\s+clozeItems\s*=\s*ref\(',
                    r'var\s+clozeProgress\s*=\s*ref\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§10 Lookup composable 契约')
    LOOKUP = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-lookup-session.js')
    if not os.path.exists(LOOKUP):
        ok(False, 'use-lookup-session.js 存在')
    else:
        look = open(LOOKUP, encoding='utf-8').read()
        ok('use-lookup-session.js' in scripts, 'index.html 加载了 use-lookup-session.js')
        if 'use-lookup-session.js' in scripts and 'app.js' in scripts:
            i_l = scripts.index('use-lookup-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_l < i_app, 'lookup composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_l > i_utils, 'lookup composable 排在 utils.js 之后')
        ok('// @ts-check' in look, 'use-lookup-session.js 带 // @ts-check')
        ok('window.createLookupSession = function' in look, '导出 window.createLookupSession')
        ok('window.createLookupSession(' in app, 'app.js 调用了 createLookupSession')
        lkeys = ['familyWord', 'familyRoots', 'familyMembers', 'familyLoading',
                 'familyError', 'familyIndexReady', 'familyIndexHint', 'familyIndexStats',
                 'familyPicked', 'familyPickedCount', 'familyAddMsg', 'familyLimit',
                 'familyKind', 'familyIgnored', 'familySignals', 'familyViewMode',
                 'collocations', 'collocLoading', 'collocError', 'collocWord',
                 'cooccurrence', 'coocLoading', 'coocError', 'coocWord',
                 'ecdict', 'ecdictLoading', 'ecdictError', 'ecdictWord',
                 'wordnet', 'wordnetLoading', 'wordnetError', 'wordnetWord',
                 'usPron', 'usPronLoading', 'usPronError', 'usPronWord']
        for key in lkeys:
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), look) is not None,
               'Lookup 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*lookupSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = lookupSession.%s' % (key, key))
        for pat in (r'var\s+familyWord\s*=\s*ref\(',
                    r'var\s+familyMembers\s*=\s*ref\(',
                    r'var\s+collocations\s*=\s*ref\(',
                    r'var\s+ecdict\s*=\s*ref\(',
                    r'var\s+wordnet\s*=\s*ref\(',
                    r'var\s+usPron\s*=\s*ref\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§11 Sync composable 契约')
    SYNC = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-sync-session.js')
    if not os.path.exists(SYNC):
        ok(False, 'use-sync-session.js 存在')
    else:
        sync = open(SYNC, encoding='utf-8').read()
        ok('use-sync-session.js' in scripts, 'index.html 加载了 use-sync-session.js')
        if 'use-sync-session.js' in scripts and 'app.js' in scripts:
            i_s = scripts.index('use-sync-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_s < i_app, 'sync composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_s > i_utils, 'sync composable 排在 utils.js 之后')
        ok('// @ts-check' in sync, 'use-sync-session.js 带 // @ts-check')
        ok('window.createSyncSession = function' in sync, '导出 window.createSyncSession')
        ok('window.createSyncSession(' in app, 'app.js 调用了 createSyncSession')
        skeys = ['syncUser', 'syncPass', 'syncStatus', 'syncMessage', 'syncLastAt',
                 'syncPanelOpen', 'importText', 'showImportPanel', 'importFileName',
                 'importFileInfo', 'importFileError', 'importDragOver', 'importBlockedReason']
        for key in skeys:
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), sync) is not None,
               'Sync 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*syncSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = syncSession.%s' % (key, key))
        for pat in (r'var\s+syncUser\s*=\s*ref\(',
                    r'var\s+syncStatus\s*=\s*ref\(',
                    r'var\s+importText\s*=\s*ref\(',
                    r'var\s+importBlockedReason\s*=\s*ref\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§12 Detail composable 契约')
    DETAIL = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-detail-session.js')
    if not os.path.exists(DETAIL):
        ok(False, 'use-detail-session.js 存在')
    else:
        detail = open(DETAIL, encoding='utf-8').read()
        ok('use-detail-session.js' in scripts, 'index.html 加载了 use-detail-session.js')
        if 'use-detail-session.js' in scripts and 'app.js' in scripts:
            i_d = scripts.index('use-detail-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_d < i_app, 'detail composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_d > i_utils, 'detail composable 排在 utils.js 之后')
        ok('// @ts-check' in detail, 'use-detail-session.js 带 // @ts-check')
        ok('window.createDetailSession = function' in detail, '导出 window.createDetailSession')
        ok('window.createDetailSession(' in app, 'app.js 调用了 createDetailSession')
        dkeys = ['definitionGroupsExpanded', 'expandedDefinitionGroups',
                 'morphologyLoading', 'morphologyAnalysis', 'morphologySlots',
                 'morphologyError', 'morphologyTime',
                 'translatedText', 'isTranslating']
        for key in dkeys:
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), detail) is not None,
               'Detail 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*detailSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = detailSession.%s' % (key, key))
        for pat in (r'var\s+definitionGroupsExpanded\s*=\s*ref\(',
                    r'var\s+morphologyLoading\s*=\s*ref\(',
                    r'var\s+morphologyAnalysis\s*=\s*ref\(',
                    r'var\s+translatedText\s*=\s*ref\(',
                    r'var\s+isTranslating\s*=\s*ref\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n§13 Local UI composable 契约')
    LOCAL = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'use-local-ui-session.js')
    if not os.path.exists(LOCAL):
        ok(False, 'use-local-ui-session.js 存在')
    else:
        local = open(LOCAL, encoding='utf-8').read()
        ok('use-local-ui-session.js' in scripts, 'index.html 加载了 use-local-ui-session.js')
        if 'use-local-ui-session.js' in scripts and 'app.js' in scripts:
            i_u = scripts.index('use-local-ui-session.js')
            i_app = scripts.index('app.js')
            i_utils = scripts.index('utils.js') if 'utils.js' in scripts else -1
            ok(i_u < i_app, 'local-ui composable 排在 app.js 之前')
            ok(i_utils >= 0 and i_u > i_utils, 'local-ui composable 排在 utils.js 之后')
        ok('// @ts-check' in local, 'use-local-ui-session.js 带 // @ts-check')
        ok('window.createLocalUiSession = function' in local, '导出 window.createLocalUiSession')
        ok('window.createLocalUiSession(' in app, 'app.js 调用了 createLocalUiSession')
        lkeys = ['soundEnabled', 'isSearchRecording', 'isAIRecording',
                 'examplesExpanded', 'legacyFavNotice']
        for key in lkeys:
            ok(re.search(r'\b%s\s*:\s*%s\b' % (key, key), local) is not None,
               'LocalUi 工厂返回 %s' % key)
            ok(re.search(r'var\s+%s\s*=\s*localUiSession\.%s\b' % (key, key), app),
               'app.js 解构 %s = localUiSession.%s' % (key, key))
        for pat in (r'var\s+soundEnabled\s*=\s*ref\(',
                    r'var\s+isSearchRecording\s*=\s*ref\(',
                    r'var\s+isAIRecording\s*=\s*ref\(',
                    r'var\s+examplesExpanded\s*=\s*ref\(',
                    r'var\s+legacyFavNotice\s*=\s*ref\('):
            ok(re.search(pat, app) is None, 'app.js 没有回流定义：%s' % pat)

    print('\n' + '=' * 60)
    print('PASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
