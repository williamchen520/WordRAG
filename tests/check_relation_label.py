# -*- coding: utf-8 -*-
"""关系标签清洗守卫（V11.118）

钉住 `web_service/relation_label.py` 的四类东西，每一类都对应一个**用户能看见**的失败：

| 段 | 防的是什么 | 真实失败长什么样 |
|---|---|---|
| §1 | 剥标记 / 去语言码前缀 | 径向节点上还是 `la-new:biologia<id:biology>`（182px），一个标签把整类挤成每环 1 个 |
| §2 | 该整条剔的没剔 | 图上出现 `-`、`+`、`the mating call of a tokay gecko`（302px 的"词素"） |
| §3 | 去重 / 保序 | `bio-` 与 `bio-, life` 清洗后是同一个词素 → 两根重叠边，还白占「每类前 6」的名额 |
| §4 | 接线：两条接口路径都过清洗 | 主图干净了、词条页还是 `-ly<id:adverbial>`（只清了一条路） |
| §5 | 幂等 / 不改库 | 清洗过的标签再洗一遍又变一次（说明规则里带了状态）；或者守卫自己去写库 |

⚠️ 夹具全部是**从真库抽的原文**（`tests/measure_relation_labels.py` 的抽样谱系），
   不是凭印象编的 —— 编出来的夹具永远测不出真实形态（V11.115 第五次踩）。

跑法：`venv\\Scripts\\python.exe tests/check_relation_label.py`
"""

import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SERVICE = os.path.join(ROOT, 'web_service')
for p in (SERVICE,):
    if p not in sys.path:
        sys.path.insert(0, p)

import relation_label as RL  # noqa: E402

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


def read(rel):
    with io.open(os.path.join(ROOT, rel), 'r', encoding='utf-8', newline='') as f:
        return f.read()


def _imports(mod_src):
    """模块**真的** import 了哪些顶层模块名（走 AST，不看注释里的字）。"""
    import ast
    names = set()
    for n in ast.walk(ast.parse(mod_src)):
        if isinstance(n, ast.Import):
            names |= {a.name.split('.')[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            names.add(n.module.split('.')[0])
    return names


# ============================================================ §1 剥 / 去前缀
def s1_strip():
    print('=== §1 剥 `<…>` 与去语言码前缀（这些是真库原文） ===')
    cases = [
        # (原文, 期望)
        ('la-new:biologia<id:biology>', 'biologia'),
        ('la-new:encyclopaedīa<id:encyclopedia>', 'encyclopaedīa'),
        ('-ly<id:adverbial>', '-ly'),
        ('-er<id:agent noun>', '-er'),
        ('un-<id:negative>', 'un-'),
        ('-ate<pos:verb-forming suffix><id:verb>', '-ate'),
        ('-o-<id:connective><pos:interconsonantal interfix>', '-o-'),
        ('enm:a-<ety:inh<ang:ā->>', 'a-'),          # 嵌套模板：从内往外剥
        ('grc:ἀ-<id:un->', 'ἀ-'),
        ('la:-āris<t:of, pertaining to>', '-āris'),
        ('it:-', None),                              # 去前缀后只剩 `-` → 占位符
    ]
    for raw, want in cases:
        got = RL.display_label('morphophonology', raw)
        ok(got == want, '§1 %-42r → %r（期望 %r）' % (raw, got, want))

    # 非词素类**不许动**：hyponym 的 target 就是词/短语，拿形态判据筛会误杀
    ok(RL.display_label('hyponym', 'evolutionary developmental biology')
       == 'evolutionary developmental biology',
       '§1.12 hyponym 的 target 原样返回（多词短语是真关系，不是脏数据）')
    ok(RL.display_label('related', 'outline of biology on wikipedia.wikipedia')
       == 'outline of biology on wikipedia.wikipedia',
       '§1.13 related 的 target 原样返回（同上）')
    ok(RL.display_label('morphophonology', 'ine-pro') == 'ine-pro',
       '§1.14 `ine-pro` 保留 —— AI 上下文那条路 V11.54 已判定它是可接受的形态，'
       '这里不另立新规矩（同一个字符串两个消费者两种读法，但判据只有一份）')


# ============================================================ §2 整条剔
def s2_drop():
    print('=== §2 该整条剔的（占位符 / 纯释义 / 纯语言码串） ===')
    for raw in ('-', '+', '~', '', '   ', '<id:occupation>'):
        ok(RL.display_label('morphophonology', raw) is None,
           '§2 %r → 剔掉' % raw)

    glosses = ('the mating call of a tokay gecko (fuck-you gecko)',
               'verb-forming suffix',
               'from corvid-referent origins',
               'low-denomination coin',
               'to perform a repetitive self-stimulating action')
    for raw in glosses:
        ok(RL.display_label('morphophonology', raw) is None,
           '§2 英文释义 %-46r → 剔掉（否则就是图上 300px 的「标签」）' % raw[:46])

    # 纯语言码逗号串：F3 桶，一个词素形态都没有
    ok(RL.display_label('morphophonology', 'fo,is,gmq-scy') is None,
       '§2 `fo,is,gmq-scy`（三个语言码）→ 剔掉')

    # 反过来：真词素的逗号串**不许**被剔（F1/F2 桶）
    ok(RL.display_label('morphophonology', 'bio-, life') == 'bio-',
       '§2 `bio-, life` → `bio-`（剥释义，保住词缀）')
    ok(RL.display_label('morphophonology', '-logy, branch of study, to speak') == '-logy',
       '§2 `-logy, branch of study, to speak` → `-logy`')
    ok(RL.display_label('morphophonology', '-āx, -ācis') == '-āx/-ācis',
       '§2 `-āx, -ācis` → `-āx/-ācis`（同一词素的两个形式，一个都不许丢，也不许画成两条；'
       '斜杠是 `_normalize_morph_variants` 的原样输出，别在守卫里改成带空格的样子）')


# ============================================================ §3 去重
def s3_dedupe():
    print('=== §3 去重（biology 的 morphophonology 10 行） ===')
    raws = ['la-new:biologia<id:biology>', 'la-new', '-', 'bio-, life',
            '-logy, branch of study, to speak', 'bio-', '-logy', 'bio', 'log', 'y']
    out = RL.clean_targets('morphophonology', raws)
    labels = [l for l, _ in out]
    ok(labels == ['biologia', 'la-new', 'bio-', '-logy', 'bio', 'log', 'y'],
       '§3 10 行 → %d 条且保序：%s' % (len(labels), labels))
    ok(len(out) == len({l.casefold() for l in labels}), '§3 结果里没有大小写重复')
    ok([raw for _, raw in out][0] == 'la-new:biologia<id:biology>',
       '§3 原始字符串跟着走（`target_raw` 才有东西可给）')


# ============================================================ §4 接线
def segment(src, name):
    """按**函数边界**切片（`def name(` 到下一个顶层 `def`），不用字符数猜长度。

    第一版 `src[i_by:i_by + 3000]` 是拍脑袋的长度：查询函数一搬家/一改行数，
    它就会悄悄把后面的函数一起算进来（断言仍绿，但测的已经不是那个函数了 ——
    假绿的标准形态）。既然要改文件路径，顺手把这个隐患也钉死。
    """
    # 仓库 `core.autocrlf=true`：`read()` 用 newline='' 读，文本里是 CRLF。
    # 不归一就永远找不到 `\ndef `，切片会一路切到文件末尾（断言仍可能绿）。
    src = src.replace('\r\n', '\n')
    i = src.index('def %s(' % name)
    j = src.find('\ndef ', i + 1)
    return src[i:] if j < 0 else src[i:j]


def s4_wiring():
    print('=== §4 接线：两条接口路径都得过清洗 ===')
    # ⚠️ P2 起这两个函数住在 `web_service/query_graph.py`（query_layer），
    #    `web_api.py` 只把它们 import 回来。断言必须跟着**真正的宿主**走：
    #    留在 web_api.py 上查，就会在搬家后变成"永远查不到"的假绿。
    src = read('web_service/query_graph.py')
    ok('relation_label' in _imports(src), '§4.1 query_graph 里 import 了 relation_label')
    seg_flat = segment(src, 'query_relations_flat')
    seg_by = segment(src, 'query_relations_by_source')
    ok('relation_label.display_label' in seg_flat,
       '§4.2 `query_relations_flat` 调了 display_label')
    ok('relation_label.display_label' in seg_by,
       '§4.3 `query_relations_by_source` 也调了（只清一条 = 词条页还是脏的）')
    ok("item['target_raw'] = raw" in seg_flat and "item['target_raw'] = raw" in seg_by,
       '§4.4 两条路都带出 `target_raw`（原文没被吞掉）')
    ok('relation_label.is_morpheme_relation' in seg_flat,
       '§4.5 只对词素类去重（给 hyponym 去重会吞掉「同目标不同数据源」）')
    ok("'target': label" in seg_flat and "'target': label" in seg_by,
       '§4.6 出接口的是**清洗后**的 label，不是 raw')
    # 前端不许自己再写一份清理（两份实现 = 迟早分叉）
    js = read('frontend/vue_latest/js/graph-module.js')
    ok('id:adverbial' not in js and 'MORPH_MARKUP' not in js,
       '§4.7 前端没有第二份标记剥离逻辑（清洗只在服务端一处）')


# ============================================================ §5 幂等 / 只读
def s5_idempotent():
    print('=== §5 幂等 / 只读 ===')
    samples = ['la-new:biologia<id:biology>', '-ly<id:adverbial>', 'bio-, life',
               'grc:ἀ-<id:un->', 'ine-pro', 'bio']
    bad = []
    for raw in samples:
        one = RL.display_label('morphophonology', raw)
        two = RL.display_label('morphophonology', one) if one else None
        if one != two:
            bad.append((raw, one, two))
    ok(not bad, '§5.1 洗过的不再变（幂等）：%s' % (bad[:2] if bad else '6/6'))

    mod = read('web_service/relation_label.py')
    ok('db_guard' not in mod and 'sqlite3' not in mod,
       '§5.2 relation_label 不碰数据库（主库只读的铁律：清洗只发生在出接口那一刻）')
    #      ⚠️ DEBT-004：这三个判据的实现从 `AIHelper` 下沉到了 `morph_shape.py`
    #         ——「显示层复用 AI 那条路量过的判据」这件事没变，变的是判据住在哪。
    #         所以断言跟着实现走，同时**加一条防回退**：relation_label 一旦再
    #         import ai 层，`query_layer → ai` 的层间环就回来了（manifest ARCH-001）。
    ok('morph_shape.clean_morph_form' in mod
       and 'morph_shape.normalize_morph_variants' in mod
       and 'morph_shape.is_gloss_morph_form' in mod
       and 'morph_shape.usable_morph_form' in mod,
       '§5.3 复用 V11.54/55/56 量过的判据（morph_shape），没有另写一份')
    ok('ai_helper' not in _imports(mod),
       '§5.3b relation_label 不许 import ai_helper —— 那是 query_layer → ai 的层间环（DEBT-004）')


def main():
    s1_strip()
    s2_drop()
    s3_dedupe()
    s4_wiring()
    s5_idempotent()
    print('\nPASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
