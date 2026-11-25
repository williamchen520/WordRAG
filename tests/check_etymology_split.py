#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""词源树切分守卫（V11.97）

守的是什么：**这一版的失败方式全是「静默」**。

  · 切分边界往后挪一行 → 散文少一句，页面照样渲染，没人报 bug；
  · 前端读错层级（`metadata.etymology_tree` 而不是 `metadata.merged.etymology_tree`）
    → 折叠块**永不出现**，控制台一片安静；
  · 有人顺手把 `etymology_text` 也改成「切好的散文」→ AI 上下文、翻译记忆的键（TM）
    全部悄悄换掉，而界面看起来更干净了；
  · 翻译继续送整棵树 → V11.95 的 `biology` 复读事故原样回来，而这次没人盯着看。

这四件没有一件会让既有守卫变红，所以本文件按「行为 → 真库 → 反向边界 → 接口 →
载荷层级 → 前端不许重做 → 翻译源 → 折叠契约」八层钉住。

三条自定的硬要求（与仓库其它守卫一致）：
- **判据不自己实现一份**：形状全部读 `etymology_split` 的返回值（铁律 25）；
- **真库数字独立复算**：§2 的首行判断在本文件里重写一遍，**不调 `has_tree`** ——
  否则守卫和被测函数是同一个 bug；
- **不做「覆盖率 >= X%」这种脆断言**（`check_origin_line.py` 的教训）：覆盖率只**打印**，
  判定用「确切的词 → 确切的字符串」。唯一钉死的是**反向**边界（§3 的 0 条），
  那条越改越红，不是越改越绿。

用法：
    ./venv_rag/Scripts/python.exe tests/check_etymology_split.py     # 8 节，约 25 s（全量扫主库）

配套还有一个 **Node 侧行为检查** `tests/check_etymology_tree_module.js`
（`node tests/check_etymology_tree_module.js`）：本文件是源码级的，源码级对
「读错层级」天然无力（注释里写着正确层级就绿了），那个文件把模块真跑起来看取值。
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
from console_io import make_console_safe  # noqa: E402

make_console_safe()

import etymology_split as es          # noqa: E402
import web_api                        # noqa: E402

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')
MODULE_JS = os.path.join(FRONT, 'js', 'etymology-tree-module.js')
APP_JS = os.path.join(FRONT, 'js', 'app.js')
# V11.121 后：单词详情双语翻译（含词源翻译）从 app.js 拆到 translation-module.js
TRANSLATION_JS = os.path.join(FRONT, 'js', 'translation-module.js')
INDEX_HTML = os.path.join(FRONT, 'index.html')
BACKEND = os.path.join(ROOT, 'web_service', 'web_api.py')
# P2：注入点（`query_word_metadata`）已迁至 query_layer
QUERY_GRAPH = os.path.join(ROOT, 'web_service', 'query_graph.py')

# 构建时全量实测（主库；来源 tests/measure_etymology_tree.py）。
# **改这些数就是要改这条守卫** —— 它们不是阈值，是「数据源本身有多少」的实测值。
# 2026-11-25 D 盘重建重基线：跳过 nltk/morphelex/Brown、OEWN 2025 取代旧 wordnet，
# 故 8 个数全部与 2026-10-22 原始库不同（words 2,380,743 → 2,300,362 等）。
N_ROWS = 2300362          # words 总行数
N_HAS_TEXT = 1013418      # etymology_text 非空
N_MARKED = 107238         # 首行 = Etymology tree（行）
N_WORDS = 50272           # 同上，去重后词形
N_SPLIT_OK = 107009       # 切出两半
N_SPLIT_FAIL = 229        # 切不出（前端退回原样）
N_MARK_IN_TREE = 82539    # 树块带 ▲ / der. / bor. 等标记
TREE_LINE_MAX = 170       # 最长的一棵树有多少行

PASS = [0]
FAIL = []
#: 当前节号。`ok()` 把它打进 FAIL 条目里 —— 假绿脚本靠这个前缀判断
#: 「打中的是不是该红的那一条」（`_falsify_tm_runaway.py` 同款做法）。
TAG = ['§?']


def ok(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append('[%s] %s' % (TAG[0], msg))


def sec(t):
    print('\n' + '-' * 70)
    print(t)
    print('-' * 70)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


#: 候选探针：只用来**现找一个**「有散文、无树」的词，不写死某一个词
NO_TREE_PROBES = ('water', 'run', 'book', 'good', 'house', 'strong', 'light', 'stone')


def _pick_no_tree_word():
    """从库里现找一个「有 etymology_text、但没有 Etymology tree」的词。

    为什么不写死一个词：`cat` 就是反例 —— 它普普通通，却带着 5 行树。
    """
    if not os.path.exists(MAIN_DB):
        return None
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB.replace('\\', '/'), uri=True)
    try:
        for w in NO_TREE_PROBES:
            row = conn.execute(
                'SELECT etymology_text FROM words WHERE word = ? LIMIT 1', (w,)).fetchone()
            if not row or not row[0] or not str(row[0]).strip():
                continue
            if str(row[0]).lstrip().split('\n', 1)[0].strip().lower() == 'etymology tree':
                continue
            return w
    finally:
        conn.close()
    return None


def strip_comments(js):
    """剥掉注释再查源码：模块头部常举着关键字当例子，不剥就是假红（V11.72 踩过同款）。"""
    code = re.sub(r'/\*[\s\S]*?\*/', '', js)
    code = re.sub(r'(?m)^\s*//.*$', '', code)
    return code


# 夹具：一棵标准树（dictionary 的真实形状，缩到 5 行）+ 一句散文
TREE_SAMPLE = '\n'.join([
    'Etymology tree',
    'Proto-Indo-European *deyḱ-',
    'Proto-Italic *deikō',
    'Latin dīcō',
    'English dictionary',
    'From Middle English dixionare, a learned borrowing from Medieval Latin '
    'dictiōnārium, from Latin dictiōnārius, from dictiō (“a saying”).',
])
# 只有树、没有散文（真库里 `abelian` 就是这种）→ 必须切不出来，不许猜
TREE_ONLY = '\n'.join([
    'Etymology tree',
    'Norwegian Abel',
    'Proto-Indo-European *-(i)yós',
    'Latin -ius',
])
# 标记行**后面紧跟着就是散文**（真库里 7 条是这种）→ 树块会是空的，必须整体返回空串。
# ⚠️ 这条夹具专门盯着「切分起点往后挪一行」那类改动：起点从 1 挪到 2，
# 这 7 条就会把**散文首句当成树块**切出去（假绿变异 A 就是这么逃逸到 §2 才被发现的）。
PROSE_RIGHT_AFTER = 'Etymology tree\n' + 'x' * 80 + '\n' + 'y' * 80
# 纯散文（没有树）→ 不许碰
PROSE_ONLY = 'From Middle English fre, from Old English frēo, frīoh (“free”).'


# ================================================================== §1
def s1():
    TAG[0] = '§1'
    sec('§1 切分行为（夹具：先证明判据不是恒真）')
    t, p = es.split_tree(TREE_SAMPLE)
    ok(t and p, '标准树应能切出两半，实际 (%r, %r)' % (t[:20], p[:20]))
    ok('Etymology tree' not in t, '树块里不许留着标记行，实际开头 %r' % t[:30])
    ok(t.split('\n')[0] == 'Proto-Indo-European *deyḱ-', '树块首行不对：%r' % t.split('\n')[0])
    ok(t.count('\n') == 3, '树块应 4 行（去掉标记行），实际 %d 行' % (t.count('\n') + 1))
    ok(p.startswith('From Middle English'), '散文块应接在树后，实际 %r' % p[:40])
    # 两块拼回去 == 去掉标记行后的原文（**不重排、不改写**，纪律 3）
    ok(t + '\n' + p == TREE_SAMPLE.split('\n', 1)[1].strip(),
       '树 + 散文 ≠ 去掉标记行的原文 —— 有内容被改写了')

    ok(es.split_tree(TREE_ONLY) == ('', ''), '只有树没有散文必须返回空串（不许猜边界）')
    ok(es.split_tree(PROSE_RIGHT_AFTER) == ('', ''),
       '标记行后紧跟着散文 → 树块会是空的，必须整体返回空串（不许把散文首句当树切出去）')
    ok(es.split_tree(PROSE_ONLY) == ('', ''), '纯散文必须返回空串（不以标记开头就不许动）')
    ok(es.split_tree('') == ('', ''), '空串 → 空')
    ok(es.split_tree(None) == ('', ''), 'None → 空（不许抛异常）')
    ok(es.split_tree(123) == ('', ''), '非字符串 → 空（不许抛异常）')
    ok(es.split_tree('Etymology Tree\nLatin dīcō\n' + 'x' * 80) != ('', ''),
       '标记行大小写不敏感也应能切（真库里有 `Etymology Tree`）')

    # 输入不许被改（纪律 1：AI 上下文 / TM 的键都挂在原文本上）
    src = TREE_SAMPLE
    es.split_tree(src)
    ok(src == TREE_SAMPLE, 'split_tree 改了传入的字符串')

    ok(es.has_tree(TREE_SAMPLE) and not es.has_tree(PROSE_ONLY), 'has_tree 判据反了')
    ok(es.has_tree(None) is False, 'has_tree(None) 应为 False')
    print('  夹具 8 条：切出 / 只树 / 纯散文 / 空 / None / 非字符串 / 大小写 / 不改入参')


# ================================================================== §2
def s2():
    TAG[0] = '§2'
    sec('§2 真库全量数字（独立复算：首行判断在本文件重写，不调 has_tree）')
    if not os.path.exists(MAIN_DB):
        ok(False, '主库不存在：%s' % MAIN_DB)
        return
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB.replace('\\', '/'), uri=True)
    try:
        rows = has_text = marked = split_ok = split_fail = has_mark = 0
        words = set()
        tree_max = 0
        for w, etext in conn.execute('SELECT word, etymology_text FROM words'):
            rows += 1
            if not etext or not str(etext).strip():
                continue
            has_text += 1
            # ---- 独立复算：不调 es.has_tree ----
            head_line = str(etext).lstrip().split('\n', 1)[0].strip().lower()
            if head_line != 'etymology tree':
                continue
            marked += 1
            words.add(w)
            tree, prose = es.split_tree(etext)
            if tree and prose:
                split_ok += 1
                n = tree.count('\n') + 1
                tree_max = max(tree_max, n)
                if any(m in tree for m in ('▲', 'der.', 'lbor.', 'bor.', 'cf.')):
                    has_mark += 1
            else:
                split_fail += 1
    finally:
        conn.close()

    ok(rows == N_ROWS, 'words 总行应为 %d，实际 %d' % (N_ROWS, rows))
    ok(has_text == N_HAS_TEXT, '有散文的行应为 %d，实际 %d' % (N_HAS_TEXT, has_text))
    ok(marked == N_MARKED, '首行 Etymology tree 应为 %d，实际 %d' % (N_MARKED, marked))
    ok(len(words) == N_WORDS, '去重后词形应为 %d，实际 %d（一行 ≠ 一个词）'
       % (N_WORDS, len(words)))
    ok(split_ok == N_SPLIT_OK, '切出应为 %d，实际 %d' % (N_SPLIT_OK, split_ok))
    ok(split_fail == N_SPLIT_FAIL, '切不出应为 %d，实际 %d' % (N_SPLIT_FAIL, split_fail))
    ok(split_ok + split_fail == marked, '切出 + 切不出 ≠ 标记总数（%d + %d ≠ %d）'
       % (split_ok, split_fail, marked))
    ok(has_mark == N_MARK_IN_TREE, '树块带标记应为 %d，实际 %d' % (N_MARK_IN_TREE, has_mark))
    ok(tree_max == TREE_LINE_MAX, '最长树应为 %d 行，实际 %d' % (TREE_LINE_MAX, tree_max))
    print('  %d 行 / %d 词形，切出 %.1f%%、切不出 %.1f%%（只打印，不作判据）'
          % (marked, len(words), 100.0 * split_ok / marked, 100.0 * split_fail / marked))


# ================================================================== §3
def s3():
    TAG[0] = '§3'
    sec('§3 反向边界：散文一句也不许被吞进树块（这条越改越红）')
    if not os.path.exists(MAIN_DB):
        ok(False, '主库不存在，§3 无法执行')
        return
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB.replace('\\', '/'), uri=True)
    try:
        swallowed = 0        # 树块里出现「长行」= 散文被切进了树里
        empty_prose = 0      # 散文块为空却自称切出（不该发生，split_tree 已挡）
        for etext, in conn.execute('SELECT etymology_text FROM words'):
            if not etext:
                continue
            if str(etext).lstrip().split('\n', 1)[0].strip().lower() != 'etymology tree':
                continue
            tree, prose = es.split_tree(etext)
            if not tree:
                continue
            if not prose:
                empty_prose += 1
            for line in tree.split('\n'):
                if len(line) >= es.PROSE_MIN_LEN:
                    swallowed += 1
                    break
    finally:
        conn.close()
    ok(swallowed == 0,
       '%d 条树块里混进了 ≥%d 字符的长行 —— 散文被吞进树里了（阈值或引导词被改坏）'
       % (swallowed, es.PROSE_MIN_LEN))
    ok(empty_prose == 0, '%d 条自称切出但散文为空（半边结果不许下发）' % empty_prose)
    ok(es.PROSE_MIN_LEN == 60, 'PROSE_MIN_LEN 应为 60，实际 %r（改它就得改 §2 的数）'
       % es.PROSE_MIN_LEN)
    print('  树块 ≥60 字符的行：%d 条；半边结果：%d 条' % (swallowed, empty_prose))


# ================================================================== §4
def s4():
    TAG[0] = '§4'
    sec('§4 接口行为：`etymology_text` 原文一个字都不许改')
    web_api.DB_PATH = MAIN_DB
    c = web_api.app.test_client()

    r = c.get('/api/word/dictionary')
    ok(r.status_code == 200, '/api/word/dictionary 应 200，实际 %d' % r.status_code)
    j = (r.get_json() or {})
    merged = ((j.get('metadata') or {}).get('merged') or {})
    ok(bool(merged), '响应里没有 metadata.merged')

    ety = merged.get('etymology_text') or ''
    tree = merged.get('etymology_tree') or ''
    prose = merged.get('etymology_prose') or ''
    ok(ety.startswith('Etymology tree'),
       'dictionary 的 etymology_text 应以 Etymology tree 开头（**不许被改成散文**），实际 %r'
       % ety[:40])
    ok(bool(tree) and bool(prose), 'dictionary 应切出树 + 散文，实际 tree=%d prose=%d 字符'
       % (len(tree), len(prose)))
    ok('Etymology tree' not in tree, '接口下发的树块里不许带标记行')
    ok(prose in ety, '散文块必须是原文的尾部（不是新编的句子）')
    ok(tree in ety, '树块必须是原文的一段（不是重排过的）')

    # 无树的词：两个字段必须是**空串**（前端据此退回原样），不许是 null / 缺字段。
    # ⚠️ 探针词**不许写死**：`cat` 看起来是普通词，它其实带树（实测切出 5 行）——
    # 写死一个「我以为没树」的词，守卫就会在某天假红。这里**现找一个**真的没树的词。
    probe = _pick_no_tree_word()
    ok(bool(probe), '库里找不到一个「有散文但没树」的词 —— §4 降级用例无法执行')
    r2 = c.get('/api/word/%s' % probe)
    ok(r2.status_code == 200, '/api/word/%s 应 200，实际 %d' % (probe, r2.status_code))
    m2 = ((r2.get_json() or {}).get('metadata') or {}).get('merged') or {}
    ok(m2.get('etymology_tree') == '' and m2.get('etymology_prose') == '',
       '无树的词（%s）两个字段必须是空串（降级不许更差），实际 %r / %r'
       % (probe, m2.get('etymology_tree'), m2.get('etymology_prose')))
    ok(bool(m2.get('etymology_text')),
       '降级用例 %s 自己得有散文，否则这条什么也没证明' % probe)
    print('  dictionary：原文未改 / 树+散文都在；%s（无树）：两字段都是空串' % probe)


# ================================================================== §5
def s5():
    TAG[0] = '§5'
    sec('§5 载荷层级：`metadata.merged` 写错不报错，只会永远取不到')
    # ⚠️ P2 起注入点在 `web_service/query_graph.py`（`query_word_metadata` 搬家了）。
    #    正例读宿主文件；**反例（顶层注入）两个文件都要看** —— 搬家不等于可以多写一处。
    mod = read(QUERY_GRAPH)
    ok("result['merged']['etymology_tree']" in mod,
       '后端没往 result[merged][etymology_tree] 写（写错层级不报错）')
    ok("result['merged']['etymology_prose']" in mod,
       '后端没往 result[merged][etymology_prose] 写')
    both = read(BACKEND) + mod
    ok(not re.search(r"result\['etymology_tree'\]", both),
       '字段被写到了 result 顶层 —— 前端读的是 metadata.merged，取不到')

    # ⚠️ 必须**剥掉注释**再查：模块头注释里正写着「层级是 metadata.merged」，
    # 不剥的话「前端读错层级」这个 bug 会被注释掩护过去，守卫永远绿
    # （假绿变异 F 就是这么全身而退的 —— rc=0、一条没红）。
    js = strip_comments(read(MODULE_JS))
    ok('metadata.merged' in js, '前端没读 metadata.merged（已剥注释）')
    ok(not re.search(r"metadata\.etymology_tree|metadata\.etymology_prose", js),
       '前端读成了 metadata.etymology_*（那是错层级，永远 undefined）')

    web_api.DB_PATH = MAIN_DB
    c = web_api.app.test_client()
    meta = ((c.get('/api/word/dictionary').get_json() or {}).get('metadata') or {})
    ok('etymology_tree' not in meta,
       'metadata 顶层不该有 etymology_tree（层级错了）')
    ok('etymology_tree' in (meta.get('merged') or {}), 'merged 里没有 etymology_tree')
    print('  后端写 merged、前端读 merged、顶层无字段（三处一致）')
    print('  （读错层级这类失效另有 Node 侧行为检查：tests/check_etymology_tree_module.js）')


# ================================================================== §6
def s6():
    TAG[0] = '§6'
    sec('§6 切分规则只在后端一处（前端再写一份必然分叉）')
    js = strip_comments(read(MODULE_JS))
    app = strip_comments(read(APP_JS))
    html = read(INDEX_HTML)
    leaks = []
    for name, src in (('etymology-tree-module.js', js), ('app.js', app)):
        if 'etymology tree' in src.lower():
            leaks.append('%s 出现 "etymology tree" 字面量' % name)
        if re.search(r'\b60\b', src) and 'PROSE' in src:
            leaks.append('%s 出现 60 阈值' % name)
        for w in ('Borrowed', 'Inherited', 'Onomatopoeic'):
            if "'%s'" % w in src or '"%s"' % w in src:
                leaks.append('%s 出现引导词 %s' % (name, w))
    ok(not leaks, '前端自己实现了一份切分规则：%s' % '；'.join(leaks))
    # ⚠️ 不许写成「前端不许出现 split」—— 数行数也要用 split('\n')，那样是假红。
    # 真要钉的是：**没有第二份切分判据**（阈值 / 引导词 / 标记行），上面 leaks 已覆盖。
    ok(re.search(r"split\('\\n'\)", js),
       '前端没用 split(\'\\n\') 数行数（折叠标题上的行数就没了）')
    # 反过来：前端必须真的用上那两个字段
    for key in ('etymology_tree', 'etymology_prose'):
        ok(key in js, '前端模块没读 %s' % key)
    ok('etymology-tree-module.js' in html, 'index.html 没加载 etymology-tree-module.js')
    print('  前端 0 处切分规则；两个字段都在读；模块已加载')


# ================================================================== §7
def s7():
    TAG[0] = '§7'
    sec('§7 翻译源跟着显示走（不许再把整棵树送进模型）')
    js = read(MODULE_JS)
    ok('etymologyTranslationSource' in js, '模块没有暴露 etymologyTranslationSource')
    ok(re.search(r'etymologyProseText\.value\s*\|\|\s*_raw\(\)', js),
       '翻译源应是「有散文用散文，否则原文」，实际不是（会退回送整棵树）')
    ok(re.search(r'etymologyDisplayText\s*=\s*Vue\.computed', js),
       '没有 etymologyDisplayText 计算属性')

    app = read(APP_JS)
    tjs = read(TRANSLATION_JS)
    # V11.121 后：词源翻译从 app.js 拆到 translation-module.js，判据跟着搬。
    ok('etySource' in tjs, 'translation-module.js 没用 etySource（翻译仍在送整段 etymologyText）')
    ok(re.search(r'WordAPI\.translate\(etySource\)', tjs),
       'WordAPI.translate 的入参不是 etySource —— 整棵树还是会进模型（V11.95 复读事故）')
    ok('WordAPI.translate(etymologyText.value)' not in tjs,
       'translation-module.js 里还有 WordAPI.translate(etymologyText.value)')
    ok('etySource' not in app,
       'app.js 里又出现了一份 etySource（应只查 translation-module.js）')
    print('  模块暴露 source=prose||raw；translation-module.js 用 etySource 调 translate')


# ================================================================== §8
def s8():
    TAG[0] = '§8'
    sec('§8 折叠块契约：标题上的行数、降级显示、脚本顺序')
    html = read(INDEX_HTML)
    ok('hasEtymologyTree' in html, 'index.html 没有 v-if="hasEtymologyTree"')
    ok('etymologyTreeLines' in html, '折叠标题上没有行数（用户无法判断值不值得展开）')
    ok('etymologyDisplayText' in html, '正文用的是 etymologyText 而不是 etymologyDisplayText')
    ok(re.search(r'<p v-if="etymologyDisplayText"', html),
       '正文 <p> 的 v-if 不是 etymologyDisplayText（切不出来时会显示空段）')
    ok('etymology-tree' in html, 'index.html 没有 etymology-tree 折叠块')

    js = read(MODULE_JS)
    ok(re.search(r'etymologyTreeLines[\s\S]{0,200}split\(.\\n.\)\.length', js),
       '行数不是「树块的行数」（标题会撒谎）')

    # 脚本顺序：模块必须在 app.js 之前（app.js 里 window.createEtymologyTreeModule）
    i_mod = html.find('js/etymology-tree-module.js')
    i_app = html.find('js/app.js')
    ok(0 < i_mod < i_app, 'etymology-tree-module.js 必须排在 app.js 之前（否则 createXxx 未定义）')

    css = read(os.path.join(FRONT, 'css', 'style.css'))
    ok('.etymology-tree' in css, 'style.css 没有 .etymology-tree 样式（折叠块会是裸 <details>）')
    print('  标题带行数 / 正文走 display / 脚本顺序正确 / 样式在位')


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    print('=' * 70)
    print('词源树切分守卫（V11.97）—— 边界、层级、翻译源、降级不许更差')
    print('=' * 70)
    s1()
    s2()
    s3()
    s4()
    s5()
    s6()
    s7()
    s8()
    print('\n' + '=' * 70)
    if FAIL:
        print('FAIL  %d 项未通过：' % len(FAIL))
        for m in FAIL:
            print('  - %s' % m)
        print('=' * 70)
        sys.exit(1)
    print('PASS  %d 项全部通过' % PASS[0])
    print('=' * 70)


if __name__ == '__main__':
    # 必须把 main() 的返回值交出去：`return 2`（本机跑不了）
    # 被裸 `main()` 丢掉时，SKIP 会在汇总表上变成 rc=0 的 PASS。
    sys.exit(main())
