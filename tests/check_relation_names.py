#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""语义关系分类槽「英文字段名」守卫（V11.89）

为什么要有这个守卫
------------------
`relation_categories.sub_category` 里的英文字段名**不会让任何东西报错**：
接口照常 200、关系条数一条不少、前端也不白屏。它只是让用户在下拉筛选与气泡提示里
读到 `kaikki / 语义关系 / related / related`，而紧挨着的 wordnet 行写的是
「kaikki / 语义关系 / 相关关系 / 相关词」—— 同一个面板两套口径。

这正是它躲了 **11 个版本**（V11.32 建立关系分类槽 → V11.89 才修）的原因：
没有任何守卫会因为「名字是英文」而红。所以本守卫的判据必须落在**数据侧**
（分类槽的取值域），而不是「源码里有没有那个字符串」。

它验七件事
----------
  §1 生产者源码形状：kaikki 分支的分类槽必须由 `wordnet_fields.classify()` 产出，
     不许再手写 `{'sub_category': rel_type, ...}`（AST 判，注释里提到不算）
  §2 权威表自洽：`RELATION_CATEGORIES` 的 sub/detail 全是中文、category 统一、kaikki 用的 7 个类型都在表里
  §3 真库现状：分类槽里 `sub_category` **恰好等于**某个 relation_type 键名的行 = 0；
     且按 relation_type 反查，每种关系的子类集合都只有中文一项
  §4 小库自测（真 DDL + 假数据，调用真函数）：只改该改的，中文行/表外 ASCII 行一个字不动；
     含三条反向约束（对账恒真就会在 §4.6～§4.8 红）
  §5 API 端到端（真 Flask 路由）：`relations_by_source` 的 sub 键全是中文，
     而 `relation_type` **仍然是英文标识符**（那是 API 契约，不许一起翻）
  §6 前端契约：前端只在 `relationTypeName()` 里翻 `relation_type`，
     不许再为 sub_category 写第二份「英文 → 中文」的映射表（那会把数据缺陷藏起来）
  §7 文档与事实同步：路线图 §10.5 标了「已修」、版本历史有 V11.89 段落

用法：
    ./venv_rag/Scripts/python.exe tests/check_relation_names.py
"""

import ast
import io
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'data_processing'))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

from wordnet_fields import (  # noqa: E402
    RELATION_CATEGORIES, classify, DEFAULT_CATEGORY,
)
import backfill_relation_names as BR  # noqa: E402

DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
BUILD = os.path.join(ROOT, 'data_processing', 'build_unified_index_v2.py')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')

PASS = [0]
FAIL = []

# kaikki 语义关系用到的 7 个字段 → 类型（生产者里那张小表就是它）
KAIKKI_TYPES = ('synonym', 'antonym', 'hypernym', 'hyponym',
                'meronym', 'coordinate', 'related')


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


def read(path):
    with io.open(path, encoding='utf-8', newline='') as f:
        return f.read()


def is_ascii_word(s):
    """纯 ASCII 字母/下划线 —— 这就是「英文字段名」的样子（中文行一律 False）。"""
    return bool(s) and all(('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or ch == '_'
                           for ch in s)


# ---------------------------------------------------------------- §1 生产者
def sec_producer():
    says('§1 生产者源码形状（AST —— 注释里提到不算）')
    src = read(BUILD)
    tree = ast.parse(src)

    fns = [n for n in ast.walk(tree)
           if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
           and n.name == 'extract_from_kaikki']
    check(len(fns) == 1, '§1.1 恰好一个 extract_from_kaikki（实际 %d 个）' % len(fns))
    if not fns:
        return
    fn = fns[0]

    # 1.2 semantic_fields 的 values 必须都是权威表里的类型
    assigns = [n for n in ast.walk(fn)
               if isinstance(n, ast.Assign)
               and any(getattr(t, 'id', '') == 'semantic_fields' for t in n.targets)]
    check(len(assigns) == 1, '§1.2 semantic_fields 恰好赋值一次（实际 %d）' % len(assigns))
    types = []
    if assigns:
        val = assigns[0].value
        check(isinstance(val, ast.Dict), '§1.3 semantic_fields 是 dict 字面量')
        if isinstance(val, ast.Dict):
            types = [v.value for v in val.values if isinstance(v, ast.Constant)]
            check(len(types) == len(val.keys),
                  '§1.4 semantic_fields 每个值都是字符串字面量（%d/%d）'
                  % (len(types), len(val.keys)))
    unknown = [t for t in types if t not in RELATION_CATEGORIES]
    check(not unknown,
          '§1.5 kaikki 用到的类型全在权威表里（表外：%r）' % (unknown,))
    check(set(KAIKKI_TYPES) <= set(types),
          '§1.6 7 个语义类型一个不少（实际 %r）' % (sorted(types),))

    # 1.7 分类槽必须由权威函数产出
    calls = [n for n in ast.walk(fn)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
             and n.func.id == 'wordnet_classify']
    check(len(calls) >= 1,
          '§1.7 extract_from_kaikki 里调用了 wordnet_classify()（实际 %d 次）' % len(calls))

    # 1.8 反向：函数体里不许再有手写 sub_category 的 dict 字面量
    bad = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Dict):
            keys = [k.value for k in n.keys if isinstance(k, ast.Constant)]
            if 'sub_category' in keys:
                bad.append(n.lineno)
    check(not bad,
          '§1.8 函数体里没有手写 sub_category 的 dict（行号 %r）' % (bad,))

    # 1.9 导入仍然在（删掉导入 = 静默退回旧表）
    imps = [n for n in ast.walk(tree)
            if isinstance(n, ast.ImportFrom) and n.module == 'wordnet_fields']
    names = set()
    for imp in imps:
        for a in imp.names:
            names.add(a.asname or a.name)
    check('wordnet_classify' in names,
          '§1.9 从 wordnet_fields 导入了 classify（as wordnet_classify）：%r' % (sorted(names),))


# ---------------------------------------------------------------- §2 权威表
def sec_table():
    says('§2 权威表自洽（wordnet_fields.RELATION_CATEGORIES）')
    bad_cat = [k for k, v in RELATION_CATEGORIES.items()
               if v.get('category') != '语义关系']
    check(not bad_cat, '§2.1 每一项的 category 都是「语义关系」（例外 %r）' % (bad_cat,))

    bad_sub = [k for k, v in RELATION_CATEGORIES.items()
               if is_ascii_word(v.get('sub_category', ''))
               or not v.get('sub_category')]
    check(not bad_sub,
          '§2.2 sub_category 全是中文且非空（英文/空：%r）' % (bad_sub,))

    bad_det = [k for k, v in RELATION_CATEGORIES.items()
               if is_ascii_word(v.get('detail_category', ''))
               or not v.get('detail_category')]
    check(not bad_det,
          '§2.3 detail_category 全是中文且非空（英文/空：%r）' % (bad_det,))

    missing = [t for t in KAIKKI_TYPES if t not in RELATION_CATEGORIES]
    check(not missing, '§2.4 kaikki 的 7 个类型都在表里（缺 %r）' % (missing,))

    # 2.5 classify() 不许对这些类型落到兜底
    fell = [t for t in KAIKKI_TYPES
            if classify(t) == DEFAULT_CATEGORY or classify(t)['sub_category'] == '其他']
    check(not fell, '§2.5 classify() 对 7 个类型都不落「其他」（落了的：%r）' % (fell,))

    # 2.6 已知的中文名（外部事实，不是「表自己这么说」）
    facts = {'related': '相关关系', 'synonym': '同义关系',
             'hypernym': '上下位关系', 'hyponym': '上下位关系',
             'meronym': '部分整体关系', 'coordinate': '并列关系',
             'antonym': '反义关系'}
    wrong = {k: (v, RELATION_CATEGORIES.get(k, {}).get('sub_category'))
             for k, v in facts.items()
             if RELATION_CATEGORIES.get(k, {}).get('sub_category') != v}
    check(not wrong, '§2.6 7 个类型的中文名与约定一致（不符：%r）' % (wrong,))

    # 2.7 上位/下位共用同一个 sub，detail 必须能区分
    check(RELATION_CATEGORIES['hypernym']['sub_category']
          == RELATION_CATEGORIES['hyponym']['sub_category'],
          '§2.7 上位/下位共用 sub_category「上下位关系」')
    check(RELATION_CATEGORIES['hypernym']['detail_category']
          != RELATION_CATEGORIES['hyponym']['detail_category'],
          '§2.8 上位/下位的 detail_category 能区分开')


# ---------------------------------------------------------------- §3 真库
def sec_db():
    says('§3 真库现状（分类槽的取值域）')
    if not os.path.exists(DB):
        check(False, '§3.0 主库不存在：%s' % DB)
        return None
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)

    keys = sorted(RELATION_CATEGORIES)
    marks = ','.join('?' * len(keys))
    left = conn.execute(
        'SELECT COUNT(*) FROM relation_categories WHERE sub_category IN (%s)' % marks,
        keys).fetchone()[0]
    check(left == 0, '§3.1 分类槽里残留的英文字段名 = 0 行（实际 %d 行）' % left)

    left_det = conn.execute(
        'SELECT COUNT(*) FROM relation_categories '
        'WHERE sub_category NOT IN (%s) AND detail_category IN (%s)' % (marks, marks),
        keys + keys).fetchone()[0]
    check(left_det == 0,
          '§3.2 「sub 已中文、detail 还是英文」的行 = 0（实际 %d 行）' % left_det)

    # 3.3 按类型反查：每种关系在 kaikki 侧的子类集合只能是权威表那一项
    wrong = []
    for t in KAIKKI_TYPES:
        rows = conn.execute(
            'SELECT DISTINCT c.sub_category FROM relation_categories c '
            'JOIN relations r ON r.id = c.relation_id '
            "WHERE c.source='kaikki' AND r.relation_type=?", (t,)).fetchall()
        got = sorted({r[0] for r in rows})
        want = RELATION_CATEGORIES[t]['sub_category']
        # 反义在 V11.33 里被细分成 5 类，前缀相同也算对
        ok = bool(got) and all(g == want or g.startswith(want) for g in got)
        if not ok:
            wrong.append((t, want, got))
    check(not wrong, '§3.3 每种 kaikki 关系的子类都落在权威名上（不符：%r）' % (wrong,))

    # 3.4 规模：这 6 种关系的分类行规模（V11.89 回填 183,041 行）
    total = 0
    per = {}
    for t in ('related', 'synonym', 'hyponym', 'coordinate', 'meronym', 'hypernym'):
        n = conn.execute(
            'SELECT COUNT(*) FROM relation_categories c JOIN relations r ON r.id=c.relation_id '
            "WHERE c.source='kaikki' AND r.relation_type=?", (t,)).fetchone()[0]
        per[t] = n
        total += n
    check(total >= 180000,
          '§3.4 6 种 kaikki 关系的分类行合计 %s（回填 183,041，允许数据版本漂移）' % format(total, ','))
    print('     明细：%s' % ', '.join('%s=%s' % (k, format(v, ','))
                                     for k, v in per.items()))

    # 3.5 反向：V11.33 的反义细分没被这次回填抹平
    subs = {r[0] for r in conn.execute(
        "SELECT DISTINCT c.sub_category FROM relation_categories c "
        "JOIN relations r ON r.id=c.relation_id WHERE r.relation_type='antonym'")}
    want_ant = {'反义关系', '反义关系·否定派生', '反义关系·生造形', '反义关系·无效条目'}
    check(want_ant <= subs,
          '§3.5 V11.33 的 4 个反义子类仍在（缺 %r；实有 %r）'
          % (sorted(want_ant - subs), sorted(subs)))

    # 3.6 反向：表外的 ASCII 明细（词源关系类型 / 前缀派生-…）没被误伤
    other = conn.execute(
        "SELECT COUNT(*) FROM relation_categories "
        "WHERE category='词源关系' AND sub_category='词源关系类型'").fetchone()[0]
    check(other > 1000000,
          '§3.6 词源关系的分类行仍有 %s 行（未被过度归一）' % format(other, ','))

    # 3.7 正向：归一之后 kaikki 与 wordnet 落在**同一个**中文子类里（这才是「一套口径」）
    merged = conn.execute(
        "SELECT COUNT(*) FROM relation_categories "
        "WHERE sub_category='相关关系' GROUP BY source").fetchall()
    check(len(merged) == 2,
          '§3.7 kaikki 与 wordnet 都有「相关关系」行（实得 %d 个来源）' % len(merged))

    conn.close()
    return per


# ---------------------------------------------------------------- §4 小库自测
def real_ddl():
    src = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    try:
        out = {}
        for name in ('relations', 'relation_categories'):
            row = src.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)
            ).fetchone()
            if not row:
                raise SystemExit('主库里没有表 %s' % name)
            out[name] = row[0]
        return out
    finally:
        src.close()


def make_tmp_db():
    """真 DDL + 8 行假数据：6 条英文、1 条已是中文、1 条表外 ASCII。"""
    conn = sqlite3.connect(':memory:')
    conn.isolation_level = None
    ddl = real_ddl()
    cur = conn.cursor()
    cur.execute(ddl['relations'])
    cur.execute(ddl['relation_categories'])

    rels = []
    for i, t in enumerate(KAIKKI_TYPES, 1):
        rels.append((i, 'w%d' % i, 't%d' % i, t, '["kaikki"]', '[]'))
    rels.append((99, 'w99', 't99', 'related', '["wordnet"]', '[]'))
    rels.append((100, 'w100', 't100', 'related', '["kaikki"]', '[]'))
    cur.executemany(
        'INSERT INTO relations (id, word, target, relation_type, sources, refs) '
        'VALUES (?,?,?,?,?,?)', rels)

    cats = []
    for i, t in enumerate(KAIKKI_TYPES, 1):
        cats.append((i, 'kaikki', '语义关系', t, t))      # 英文残留（旧生产者写的）
    cats.append((99, 'wordnet', '语义关系', '相关关系', '相关词'))   # 已经是中文
    cats.append((100, 'kaikki', '语义关系', 'foo_bar', 'foo_bar'))  # 表外的 ASCII
    cur.executemany(
        'INSERT INTO relation_categories (id, relation_id, source, category, '
        'sub_category, detail_category, extra) VALUES (?,?,?,?,?,?,?)',
        [(c[0], c[0], c[1], c[2], c[3], c[4], '{}') for c in cats])
    return conn


def sec_selftest():
    says('§4 小库自测（真 DDL + 假数据，调用回填脚本里的真函数）')
    conn = make_tmp_db()

    rows = BR.load_english_rows(conn)
    n_en = len(KAIKKI_TYPES)          # 生产者会写 7 种（含 antonym），真库里反义已被 V11.33 改中文
    check(len(rows) == n_en,
          '§4.1 只挑出 %d 条英文字段名行（实际 %d）' % (n_en, len(rows)))
    check(all(r[3] in RELATION_CATEGORIES for r in rows),
          '§4.2 挑出来的每一条的 sub 都是关系类型键名')

    updates, unchanged, dist = BR.plan(rows)
    check(len(updates) == n_en, '§4.3 计划要改 %d 行（实际 %d，已是目标值 %d）'
          % (n_en, len(updates), unchanged))
    plan_map = {u[1]: (u[3], u[4]) for u in updates}
    check(plan_map.get('related') == ('相关关系', '相关词'),
          '§4.4 related → 相关关系/相关词（实际 %r）' % (plan_map.get('related'),))
    check(len(dist) == n_en, '§4.5 分布按 %d 个旧值分组（实际 %d 组）'
          % (n_en, len(dist)))

    before = BR.snapshot(conn)
    BR.apply_updates(conn, updates)
    after = BR.snapshot(conn)

    check(before['english_rows'] == n_en and after['english_rows'] == 0,
          '§4.6 写入前 %d 行英文、写入后 0 行（%d → %d）'
          % (n_en, before['english_rows'], after['english_rows']))
    got = dict(conn.execute(
        'SELECT id, sub_category FROM relation_categories').fetchall())
    check(got[99] == '相关关系',
          '§4.7 已经是中文的第 99 行一个字没动（%r）' % (got[99],))
    check(got[100] == 'foo_bar',
          '§4.8 表外 ASCII 的第 100 行没被猜着改（%r）' % (got[100],))
    check(BR.diff_snapshot(before, after, updates) == [],
          '§4.9 对账通过（行数/id 和/按源行数/长度和/英文归零）')

    rows2 = BR.load_english_rows(conn)
    check(len(rows2) == 0, '§4.10 幂等：再扫一遍 0 条（实际 %d）' % len(rows2))

    # ---- 三条反向约束：把对账判据弄失效必须能红 ----
    conn.execute("UPDATE relation_categories SET sub_category='错字' WHERE id=99")
    bad = BR.diff_snapshot(before, BR.snapshot(conn), updates)
    check(any('长度和' in p for p in bad),
          '§4.11 反向：改坏一行后「长度和」必须报错（实得 %r）' % (bad,))

    conn2 = make_tmp_db()
    before2 = BR.snapshot(conn2)
    BR.apply_updates(conn2, BR.plan(BR.load_english_rows(conn2))[0])
    conn2.execute("INSERT INTO relation_categories (id, relation_id, source, category, "
                  "sub_category, detail_category) VALUES (1000, 1, 'kaikki', '语义关系', "
                  "'相关关系', '相关词')")
    bad2 = BR.diff_snapshot(before2, BR.snapshot(conn2), updates)
    check(any('行数' in p for p in bad2),
          '§4.12 反向：多插一行后「行数」必须报错（实得 %r）' % (bad2,))

    conn3 = make_tmp_db()
    before3 = BR.snapshot(conn3)
    bad3 = BR.diff_snapshot(before3, BR.snapshot(conn3), [])   # 什么都没改
    check(any('英文字段名' in p for p in bad3),
          '§4.13 反向：一行都没改时「英文残留」必须报错（实得 %r）' % (bad3,))

    conn.close()
    conn2.close()
    conn3.close()


# ---------------------------------------------------------------- §5 API
def sec_api():
    says('§5 API 端到端（Flask 测试客户端，真走路由）')
    import web_api
    web_api.DB_PATH = DB          # 路由里的库路径由 main() 设置，守卫必须自己给
    client = web_api.app.test_client()

    r = client.get('/api/word/happy')
    check(r.status_code == 200, '§5.1 /api/word/happy 状态码 %s' % r.status_code)
    if r.status_code != 200:
        return
    d = r.get_json() or {}
    by_src = d.get('relations_by_source') or {}
    check(bool(by_src), '§5.2 响应里有 relations_by_source')

    keys = set(RELATION_CATEGORIES)
    eng = []
    for src, cats in by_src.items():
        for cat, subs in (cats or {}).items():
            for sub in (subs or {}):
                if sub in keys:
                    eng.append((src, cat, sub))
    check(not eng, '§5.3 分类槽的 sub 键里没有关系类型名（实得 %r）' % (eng[:5],))

    kaikki_subs = set((by_src.get('kaikki') or {}).get('语义关系') or {})
    check(bool(kaikki_subs) and all(not is_ascii_word(s) for s in kaikki_subs),
          '§5.4 kaikki 的语义关系子类全是中文（实得 %r）' % (sorted(kaikki_subs),))
    check('同义关系' in kaikki_subs,
          '§5.5 happy 在 kaikki 侧有「同义关系」一组（实得 %r）' % (sorted(kaikki_subs),))

    # 反向：relation_type 是 API 契约，不许跟着翻成中文
    flat = d.get('relations_flat') or {}
    types = [t for t in flat if t]
    check(bool(types) and all(is_ascii_word(t) for t in types),
          '§5.6 relation_type 仍是英文标识符（实得 %r）' % (types[:5],))


# ---------------------------------------------------------------- §6 前端
def sec_frontend():
    says('§6 前端契约（只翻 relation_type，不许为 sub 写第二份映射表）')
    app_js = read(os.path.join(FRONT, 'js', 'app.js'))
    # V11.121 后：relationTypeName / sub_category 处理从 app.js 拆到 relation-module.js
    rel_js = read(os.path.join(FRONT, 'js', 'relation-module.js'))
    consts = read(os.path.join(FRONT, 'js', 'constants.js'))
    html = read(os.path.join(FRONT, 'index.html'))

    check('var relationTypeName = function' in rel_js,
          '§6.1 relation-module.js 里仍有 relationTypeName()（relation_type 的展示名）')
    check("sub_category: sub" in rel_js,
          '§6.2 relation-module.js 的 sub_category 直接取自接口（不经过翻译表）')

    # 6.3 不许出现「英文 sub → 中文」的第二份表（那会把数据缺陷藏起来）。
    #     判据是**符号名**，不是字面量：`related: '相关词'`（V11.32 的 relationTypeName）
    #     是合法的（它翻的是 relation_type），而一张 sub 专用的表一定有自己的名字。
    bad = [n for n in ('subCategoryName', 'subName', 'SUB_LABELS',
                       'subCategoryLabel', 'RELATION_SUB_LABELS')
           if n in app_js or n in rel_js or n in consts or n in html]
    check(not bad,
          '§6.3 前端没有为 sub_category 另写翻译表（实得 %r）' % (bad,))
    # 反向：同一个搜索方法必须能在前端找到 relationTypeName（证明判据不是恒真）
    check('relationTypeName' in rel_js and 'relationTypeName' in html,
          '§6.3b 反向：relationTypeName 确实出现在前端（判据本身有效）')

    # 6.4 隐藏名单只有中文（它比对的是 sub_category）
    check("HIDDEN_RELATION_SUB_CATEGORIES = ['反义关系·无效条目']" in consts,
          '§6.4 constants.js 的隐藏名单仍是中文子类（比对的是 sub_category）')

    # 6.5 分类槽是**用户看得见**的（这是本项值得修的理由，别以后又变成「内部字段」）
    check('it.slot' in html and 'opt.detail' in html,
          '§6.5 界面确实把分类槽（slot / detail）显示给用户')


# ---------------------------------------------------------------- §7 文档
def sec_docs():
    says('§7 文档与事实同步（不许修完不记账）')
    roadmap = read(os.path.join(ROOT, 'docs', 'RELATION_ROADMAP.md'))
    i = roadmap.find('### 10.5')
    check(i >= 0, '§7.1 路线图有 §10.5 这一节')
    if i >= 0:
        seg = roadmap[i:i + 3000]
        check('V11.89 已修' in seg,
              '§7.2 §10.5 里标注了修复版本 V11.89（修完不记账 = 下一个人还会踩）')
        check('183,041' in seg or '183,041' in roadmap,
              '§7.3 §10.5 里的行数仍在（数字是当时的分母，保留作对照）')

    vh = read(os.path.join(ROOT, 'docs', 'VERSION_HISTORY.md'))
    check('V11.89' in vh, '§7.4 版本历史里有 V11.89 段落')


# ---------------------------------------------------------------- main
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    print('=' * 74)
    print('语义关系分类槽「英文字段名」守卫（V11.89）')
    print('=' * 74)

    sec_producer()
    sec_table()
    sec_db()
    sec_selftest()
    sec_api()
    sec_frontend()
    sec_docs()

    print('\n' + '=' * 74)
    if FAIL:
        print('FAIL %d 项：' % len(FAIL))
        for f in FAIL:
            print('  ✗ ' + f)
    print('PASS %d / FAIL %d' % (PASS[0], len(FAIL)))
    print('=' * 74)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    raise SystemExit(main())
