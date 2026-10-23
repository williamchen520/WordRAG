#!/usr/bin/env python3
"""守卫：WordNet「字段 → 关系类型 → 分类槽」的映射不许漂移，前端名字/颜色必须覆盖库里的类型。

为什么要有它
------------
V11.32 之前，「字段 → relation_type」这张表在三个文件里各抄了一份，其中两份只有 6 项
—— 源文件里约 30 万条关系因此一条都没进库，而且**没有任何测试会红**（全量回归里
没有任何一节去看这张表）。这类"清单散落多处"的错误不会自己暴露，所以必须有守卫。

它盯四件事（每一件都能红）：
  §1 权威模块 `data_processing/wordnet_fields.py` 自洽
     · RELATION_FIELDS 每个字段都有映射
     · 映射出的每个 relation_type 都有分类槽（否则前端会归到「其他」）
     · NEW_FIELDS 是 FIELD_TO_RELATION_TYPE 的子集
     · 6 项老映射**一个都没被改**（改了就会和库里的 400 万行对不上）
  §2 三处消费方都引用权威模块，且**不再自带**映射字面量
  §3 wordnet.jsonl 里出现的字段都在映射表里（上游加字段、下游没接 → 红）
  §4 库里的 11 个新类型真的到位（行数 > 0，且每条都有分类行）
  §5 **前端名字表/颜色表覆盖库里出现过的每一个 relation_type**
     —— 这一条抓的是「库里有的类型，界面上显示成英文原名/默认紫色」。
     V11.32 之前库里已有 `etymology_relation`(153 万) / `morphophonology`(30 万) /
     `meronym` / `coordinate`，而三张前端表里一个都没有 —— 老守卫管不到，
     新守卫从**库**出发反查前端，所以这类错配以后会立刻红。

用法：
    ./venv_rag/Scripts/python.exe tests/check_wordnet_field_map.py
"""

import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DP = os.path.join(ROOT, 'data_processing')
sys.path.insert(0, DP)

WORDNET_JSONL = os.path.join(ROOT, 'data', 'sources', 'wordnet', 'wordnet.jsonl')
DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')

FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('  FAIL %s' % msg)


def ok(msg):
    print('  ok   %s' % msg)


def read_text(path):
    with open(path, 'rb') as f:
        return f.read().decode('utf-8').replace('\r\n', '\n')


def hr(t):
    print()
    print('=' * 78)
    print(t)
    print('=' * 78)


# ---------------------------------------------------------------------------
def sec1():
    hr('§1 权威模块自洽（data_processing/wordnet_fields.py）')
    from wordnet_fields import (  # noqa: E402
        FIELD_TO_RELATION_TYPE, NEW_FIELDS, RELATION_CATEGORIES, RELATION_FIELDS,
    )

    missing = [f for f in RELATION_FIELDS if f not in FIELD_TO_RELATION_TYPE]
    if missing:
        fail('RELATION_FIELDS 里有字段没有映射: %s' % missing)
    else:
        ok('RELATION_FIELDS(%d 项) 全部有映射' % len(RELATION_FIELDS))

    no_cat = sorted({t for t in FIELD_TO_RELATION_TYPE.values()
                     if t not in RELATION_CATEGORIES})
    if no_cat:
        fail('映射出的 relation_type 没有分类槽（会落到「其他」）: %s' % no_cat)
    else:
        ok('映射出的 %d 个 relation_type 全部有分类槽'
           % len(set(FIELD_TO_RELATION_TYPE.values())))

    extra = sorted(set(NEW_FIELDS) - set(FIELD_TO_RELATION_TYPE))
    if extra:
        fail('NEW_FIELDS 里有字段不在映射表里: %s' % extra)
    else:
        ok('NEW_FIELDS(%d 项) 都在映射表里' % len(NEW_FIELDS))

    # 6 项老映射必须一个都没改
    legacy = {
        'synonyms': 'synonym', 'antonyms': 'antonym', 'hypernyms': 'hypernym',
        'hyponyms': 'hyponym', 'derived_words': 'derivation', 'related_words': 'related',
    }
    drift = {k: (legacy[k], FIELD_TO_RELATION_TYPE.get(k))
             for k in legacy if FIELD_TO_RELATION_TYPE.get(k) != legacy[k]}
    if drift:
        fail('老映射被改了（会让库里既有 400 万行对不上）: %s' % drift)
    else:
        ok('6 项老映射逐字未变')

    ok('总览：字段 %d / 映射 %d / 分类槽 %d / 新增字段 %d'
       % (len(RELATION_FIELDS), len(FIELD_TO_RELATION_TYPE),
          len(RELATION_CATEGORIES), len(NEW_FIELDS)))


# ---------------------------------------------------------------------------
def sec2():
    hr('§2 三处消费方引用权威模块，且不再自带映射字面量')
    for fname in ('build_unified_index_v2.py', 'integrate_wordnet.py',
                  'convert_wordnet_to_jsonl.py'):
        src = read_text(os.path.join(DP, fname))
        if 'wordnet_fields' not in src:
            fail('%s 没有引用 wordnet_fields（唯一权威）' % fname)
            continue
        # 判据必须落在**wordnet 专有**的形状上：
        #   · 本地又写了 `field_mapping = {`（词网那段的变量名）
        #   · 或又把 `'holonyms': 'holonym'` 这类只有词网才有的字面量抄回来
        # 注意不能拿 `'synonyms': 'synonym'` 当判据 —— kaikki 侧也有一张
        # `semantic_fields` 表（字段集不同、合法的），会误报。
        local_map = re.search(r'field_mapping\s*=\s*\{', src)
        local_tuple = re.search(r'RELATION_FIELDS\s*=\s*\[', src)
        local_pair = re.search(r"'holonyms'\s*:\s*'holonym'", src)
        bad = []
        if local_map:
            bad.append('本地 field_mapping')
        if local_tuple:
            bad.append('本地 RELATION_FIELDS 字面量')
        if local_pair:
            bad.append("本地 'holonyms': 'holonym'")
        if bad:
            fail('%s 又自带了一份映射（%s）—— 两份必然漂移' % (fname, '、'.join(bad)))
        else:
            ok('%s 引用权威模块且无自带清单' % fname)

    # kaikki 侧另有一张表（字段集不同，来自另一个源文件）—— 只记录，不算失败
    v2 = read_text(os.path.join(DP, 'build_unified_index_v2.py'))
    m = re.search(r'semantic_fields\s*=\s*\{(.*?)\n\s*\}', v2, re.S)
    if m:
        n = len(re.findall(r"'[a-z_]+'\s*:", m.group(1)))
        ok('已知并存：kaikki 侧 semantic_fields（%d 项，字段集不同，本次未合并）' % n)


# ---------------------------------------------------------------------------
def stride_sample(path, n, keys_wanted=None):
    """按**行序等距**抽样（不是按字节 —— 见 docs/RELATION_ROADMAP.md §8.1）。"""
    total = 0
    with open(path, 'rb') as f:
        for _ in f:
            total += 1
    step = max(1, total // n)
    recs = []
    with open(path, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            if i % step:
                continue
            try:
                recs.append(json.loads(line))
            except Exception:
                pass
    return recs, total, step


def sec3():
    hr('§3 wordnet.jsonl 里出现的字段都在映射表里')
    if not os.path.exists(WORDNET_JSONL):
        print('  跳过：找不到 %s（data/ 未生成）' % os.path.relpath(WORDNET_JSONL, ROOT))
        return
    from wordnet_fields import FIELD_TO_RELATION_TYPE  # noqa: E402

    recs, total, step = stride_sample(WORDNET_JSONL, 1000)
    print('  %s：%s 行；按行序每 %d 行取 1，抽到 %d 条'
          % (os.path.basename(WORDNET_JSONL), format(total, ','), step, len(recs)))
    seen = set()
    for r in recs:
        seen |= set(r.keys())
    structural = {'word', 'pos', 'definition', 'examples'}
    relationish = sorted(seen - structural)
    # 判据落在**映射表**上，不落在 RELATION_FIELDS 上 —— 只"列出来"不算数，
    # 必须真的映射到某个 relation_type，否则这条字段就是下一个「源里有、库里没有」。
    unknown = [k for k in relationish if k not in FIELD_TO_RELATION_TYPE]
    print('  抽样里出现的「非结构性」字段（%d）：%s' % (len(relationish), ', '.join(relationish)))
    if unknown:
        fail('这些字段不在映射表里（上游加了字段、下游没接）: %s' % unknown)
    else:
        ok('抽样字段全部在映射表覆盖范围内')


def _db_types():
    conn = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    try:
        types = [r[0] for r in conn.execute(
            'SELECT DISTINCT relation_type FROM relations').fetchall()]
        return types, conn
    except Exception:
        conn.close()
        raise


def _missing_data(rows, want):
    """返回「明明该有数据、却一行都没有」的类型。

    抽成函数是为了给它配**自测**：一个统计口径如果只会在真实数据上算，
    就没人能证明它「算不出来时真的会报」。
    """
    return sorted(t for t in want if rows.get(t, 0) == 0)


def _self_test_missing_data():
    want = ['a', 'b']
    assert _missing_data({}, want) == want, '空库时必须全部报缺'
    assert _missing_data({'a': 1, 'b': 1}, want) == [], '都有数据时必须为空'
    assert _missing_data({'a': 1}, want) == ['b'], '只缺一个时只报一个'


def sec4():
    hr('§4 库里的 11 个新类型真的到位')
    try:                                    # 自测：证明「算不出来」真的会报
        _self_test_missing_data()
        ok('§4 自测：空库/部分缺/齐全三种输入都能算出正确结论')
    except AssertionError as e:
        fail('§4 自测：缺失判定被改坏了 —— %s' % e)
    if not os.path.exists(DB):
        print('  跳过：找不到 %s（data/ 未生成）' % os.path.relpath(DB, ROOT))
        return None
    from wordnet_fields import FIELD_TO_RELATION_TYPE, NEW_FIELDS  # noqa: E402

    want = sorted({FIELD_TO_RELATION_TYPE[f] for f in NEW_FIELDS})
    conn = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    rows = dict(conn.execute('SELECT relation_type, COUNT(*) FROM relations GROUP BY 1'))
    no_cat = {}
    for t in want:
        n = conn.execute(
            'SELECT COUNT(*) FROM relations r WHERE r.relation_type = ? AND NOT EXISTS '
            '(SELECT 1 FROM relation_categories c WHERE c.relation_id = r.id)',
            (t,)).fetchone()[0]
        no_cat[t] = n
    conn.close()

    zero = _missing_data(rows, want)
    if zero:
        fail('这些新类型在库里是 0 行（回填没跑？跑 '
             'data_processing/backfill_wordnet_relations.py --apply）: %s' % zero)
    else:
        print('  新类型行数：')
        for t in want:
            print('     %-14s %9s' % (t, format(rows[t], ',')))
        ok('%d 个新类型全部有数据' % len(want))

    bad = {t: n for t, n in no_cat.items() if n}
    if bad:
        fail('这些新类型有「没有分类行」的关系（破坏了不变量）: %s' % bad)
    else:
        ok('新类型的关系全部有分类行')


# ---------------------------------------------------------------------------
APP_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'app.js')
CONST_JS = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'constants.js')


def frontend_keys():
    """从源码解析三张前端表的 key（解析来源本身，不手抄）。

    V11.114：中文名表从 `app.js` 的 `relationTypeName()` **搬到了** `constants.js`
    的 `RELATION_TYPE_NAMES`（V11.113 收成一份 —— 径向方框上的类别名也要用它）。
    这里必须跟着搬家：判据要解析**真实来源**，否则守卫会对着一个已经不存在于 app.js
    的字面量报「缺 21 个类型」—— 那正是本版全量扫出来的红项（`relationTypeName=0`）。
    """
    app = read_text(APP_JS)
    const = read_text(CONST_JS)

    m = re.search(r'var RELATION_TYPE_NAMES = \{(.*?)\n\};', const, re.S)
    names = set(re.findall(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:', m.group(1), re.M)) if m else set()

    def color_keys(var):
        m2 = re.search(r'var %s = \{(.*?)\n\};' % var, const, re.S)
        return set(re.findall(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:', m2.group(1), re.M)) if m2 else set()

    return names, color_keys('NODE_COLORS'), color_keys('EDGE_COLORS')


def _missing_keys(types, keys):
    """返回「库里有、前端表里没有」的类型（抽出来是为了给它配自测）。"""
    return sorted(set(types) - set(keys))


def _self_test_missing_keys():
    assert _missing_keys(['a', 'b'], []) == ['a', 'b'], '前端表为空时必须全部报缺'
    assert _missing_keys(['a'], ['a', 'b']) == [], '覆盖全时必须为空'
    assert _missing_keys(['a', 'b'], ['a']) == ['b'], '只缺一个时只报一个'


def sec5():
    hr('§5 前端名字/颜色覆盖「库里出现过的每一个 relation_type」')
    try:
        _self_test_missing_keys()
        ok('§5 自测：空表/部分缺/齐全三种输入都能算出正确结论')
    except AssertionError as e:
        fail('§5 自测：覆盖判定被改坏了 —— %s' % e)
    if not os.path.exists(DB):
        print('  跳过：找不到 %s' % os.path.relpath(DB, ROOT))
        return
    types, conn = _db_types()
    conn.close()
    names, node_colors, edge_colors = frontend_keys()
    print('  库里 relation_type 共 %d 个' % len(types))
    print('  前端表规模：relationTypeName=%d  NODE_COLORS=%d  EDGE_COLORS=%d'
          % (len(names), len(node_colors), len(edge_colors)))

    # app.js 里不许再留第二份 —— 两处映射表迟早改一处忘一处（V11.113 那条）。
    # 判据：app.js 里不能再出现「一张字面量表」的形状（`var names = {`）。
    if re.search(r'var names = \{', read_text(APP_JS)):
        fail('app.js 里又出现了一份中文名表（应只查 constants.js 的 RELATION_TYPE_NAMES）')

    for label, keys in (('RELATION_TYPE_NAMES(constants.js)', names),
                        ('NODE_COLORS(constants.js)', node_colors),
                        ('EDGE_COLORS(constants.js)', edge_colors)):
        miss = _missing_keys(types, keys)
        if miss:
            fail('%s 缺这些类型（界面会显示英文原名或默认紫色）: %s' % (label, miss))
        else:
            ok('%s 覆盖全部 %d 个库内类型' % (label, len(types)))


def main():
    print('守卫：wordnet 字段映射一致性 / 前端覆盖')
    sec1()
    sec2()
    sec3()
    sec4()
    sec5()
    print()
    print('=' * 78)
    if FAILS:
        print('检查未通过：%d 项' % len(FAILS))
        return 1
    print('全部通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
