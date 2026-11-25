#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""程度级阶守卫（V11.73，T10 第 9 项）

守的是什么：**「档位顺序」这件事一旦被悄悄改掉，界面上看不出任何异常**。
`big < large < huge` 如果某天变成 `large < big < huge`，接口照样 200、字段照样齐、
面板照样好看 —— 只有用户把意思读反了。而读反**不会有人报 bug**（他会以为数据就是这样）。

所以这个守卫的重心不是「有没有数据」，而是三件容易被当成小事的事：

1. **档位顺序**（§1 / §3）：`rank` 必须连续 `0..n-1`，且逐字钉住 `big` 那条链
   的确切形状（`big < large < huge < enormous < gigantic`，五个词、顺序不许动）。
2. **「极名」不能当证据**（§2）：文件名 `XXbig-little` 推出的「极」只有 **139 / 187**
   能在链内找到对应词。这条数字一旦被人「顺手优化」成「极名总是存在」，
   界面就会开始拿文件名当标注用。守卫直接把这个计数钉死，并且钉住**接口不下发 pole**。
3. **没数据 ≠ 有数据但为空**（§4 / §6）：库只覆盖 447 个词形（主库 0.03%），
   所以「字段不存在」是常态。字段该整块消失，不许变成 `{available: true, chains: []}`。

设计原则（与前几个守卫一致）：
- 判据不自己实现一份：形状、顺序、文案全部直接读 `degree_scale` 模块的返回值（铁律 25）；
- 「关掉」与「没建」报不同的 reason（§4），报成同一句就是撒谎；
- 真实库的数字**独立复算**（直接 `sqlite3` 查，不调被测函数），因为量测脚本自己会造假；
- 载荷层级单独钉（§6）：`metadata.degree_scale` 写错层级不会报错，只会永远取不到。

用法：
    ./venv_rag/Scripts/python.exe tests/check_degree_scale.py     # 8 节
"""
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import db_switch              # noqa: E402
import degree_scale           # noqa: E402

DB = os.path.join(ROOT, 'data', 'degree_scale.db')
WEB_API = os.path.join(ROOT, 'web_service', 'web_api.py')
# P2：注入点（`query_word_metadata`）已迁至 query_layer
QUERY_GRAPH = os.path.join(ROOT, 'web_service', 'query_graph.py')
MODULE = os.path.join(ROOT, 'web_service', 'degree_scale.py')
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest', 'js', 'degree-scale-module.js')
INDEX_HTML = os.path.join(ROOT, 'frontend', 'vue_latest', 'index.html')

# 构建时实测（2026-10-20，三套源全量）。**改这些数就是要改这条守卫** ——
# 它们不是阈值，是「数据源本身有多少」的实测值，变了说明源换了。
N_SCALES = 187
PER_SRC = {'demelo': 87, 'crowd': 79, 'wilkinson': 21}
N_LEVELS = 557
N_MEMBERS = 649
N_FORMS = 447
POLE_IN_CHAIN = 139        # 139 / 187 = 74.3%

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def head(t):
    print('\n' + '-' * 70)
    print(t)
    print('-' * 70)


def _read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


# ================================================================== §1
def s1():
    head('§1 真实库的形状（独立复算：直接 sqlite3，不调被测函数）')
    check(os.path.exists(DB), '库里没有 %s —— 跑 data_processing/build_degree_scale.py --apply' % DB)
    if not os.path.exists(DB):
        return
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    try:
        n_scales = conn.execute('SELECT count(*) FROM scales').fetchone()[0]
        per_src = {r[0]: r[1] for r in conn.execute(
            'SELECT source, count(*) FROM scales GROUP BY source')}
        n_levels = conn.execute('SELECT coalesce(sum(n_levels), 0) FROM scales').fetchone()[0]
        n_lvl_rows = conn.execute(
            'SELECT count(*) FROM (SELECT DISTINCT scale_id, rank FROM members)').fetchone()[0]
        n_members = conn.execute('SELECT count(*) FROM members').fetchone()[0]
        n_forms = conn.execute('SELECT count(DISTINCT form_key) FROM members').fetchone()[0]
        sum_forms = conn.execute('SELECT coalesce(sum(n_forms), 0) FROM scales').fetchone()[0]
        meta = {k: v for k, v in conn.execute('SELECT key, value FROM meta')}

        check(n_scales == N_SCALES, 'scale 数应为 %d，实际 %d' % (N_SCALES, n_scales))
        check(per_src == PER_SRC, '三源条数应为 %r，实际 %r' % (PER_SRC, per_src))
        check(n_levels == N_LEVELS, '档位行应为 %d，实际 %d' % (N_LEVELS, n_levels))
        # 两种算法必须相等：`scales.n_levels` 是写入时算的，`DISTINCT(scale_id,rank)` 是数据本身
        check(n_lvl_rows == n_levels,
              'scales.n_levels 之和(%d) 与 DISTINCT(scale_id,rank)(%d) 不等 —— 有一边在撒谎'
              % (n_levels, n_lvl_rows))
        check(n_members == N_MEMBERS, '成员行应为 %d，实际 %d' % (N_MEMBERS, n_members))
        check(sum_forms == n_members,
              'scales.n_forms 之和(%d) 与成员行数(%d) 不等' % (sum_forms, n_members))
        check(n_forms == N_FORMS, '独立词形应为 %d，实际 %d' % (N_FORMS, n_forms))

        # rank 必须每条链都是**连续 0..n-1**：这是「从左到右程度加深」唯一的事实依据
        bad_rank = 0
        for sid, n in conn.execute('SELECT id, n_levels FROM scales'):
            rs = [r[0] for r in conn.execute(
                'SELECT DISTINCT rank FROM members WHERE scale_id = ? ORDER BY rank', (sid,))]
            if rs != list(range(len(rs))) or len(rs) != n:
                bad_rank += 1
        check(bad_rank == 0, '%d 条链的 rank 不是连续 0..n-1 —— 档位顺序不可信' % bad_rank)

        # 查表键必须是小写的词形本身（`bank` 那种大小写差异会漏查）
        bad_key = conn.execute(
            'SELECT count(*) FROM members WHERE form_key <> lower(form)').fetchone()[0]
        check(bad_key == 0, '%d 行的 form_key 不是 form 的小写' % bad_key)
        empty = conn.execute(
            "SELECT count(*) FROM members WHERE trim(form) = '' OR form_key = ''").fetchone()[0]
        check(empty == 0, '%d 行是空词形' % empty)

        for key in ('upstream', 'license', 'rank_order', 'sources', 'n_scales', 'n_forms'):
            check(bool(meta.get(key)), 'meta 缺 %s（上游/许可/口径必须留档）' % key)
        check(str(N_SCALES) == meta.get('n_scales'),
              'meta.n_scales 与实测不一致：%r' % (meta.get('n_scales'),))
    finally:
        conn.close()
    print('  187 条链 / 557 档 / 649 成员行 / 447 词形；rank 全部连续；meta 留档齐全')


# ================================================================== §2
def s2():
    head('§2 「极名」只是标签不是证据（这条数字被钉死，防止有人拿文件名当标注用）')
    if not os.path.exists(DB):
        check(False, '库不存在，§2 无法执行')
        return
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    try:
        hit = conn.execute('SELECT count(*) FROM scales WHERE pole_in_chain = 1').fetchone()[0]
        with_pole = conn.execute(
            'SELECT count(*) FROM scales WHERE pole IS NOT NULL').fetchone()[0]
        check(hit == POLE_IN_CHAIN,
              '极词在链内的条数应为 %d，实际 %d（这个数变了就要重新看「能不能当标签」）'
              % (POLE_IN_CHAIN, hit))
        check(with_pole == N_SCALES,
              '现在 %d/%d 条能从文件名推出极名 —— 但只有 %d 条极词真在链里'
              % (with_pole, N_SCALES, hit))
    finally:
        conn.close()

    # 接口形状里**不许**出现 pole / pole_in_chain / name（文件名）—— 都是内部记号
    chains, _ = degree_scale.get_chains('big')
    keys = set(chains[0].keys()) if chains else set()
    for forbidden in ('pole', 'pole_in_chain', 'name', 'form_key'):
        check(forbidden not in keys, '接口下发了内部字段 %r（界面上不该出现）' % forbidden)
    check('source_label' in keys, '接口必须下发 source_label（前端零映射表，铁律 12）')
    print('  139/187 = 74.3% 的极词真在链里 → 极名只留库内，不下发接口')


# ================================================================== §3
def s3():
    head('§3 档位顺序逐字钉住（改一个字就是把人读反）')
    if not os.path.exists(DB):
        check(False, '库不存在，§3 无法执行')
        return

    chains, total = degree_scale.get_chains('big')
    check(total == 6, 'big 应落在 6 条链里，实际 %d' % total)
    wilk = [c for c in chains if c['source'] == 'wilkinson']
    check(len(wilk) == 1, 'big 的 wilkinson 链应有且只有 1 条，实际 %d' % len(wilk))
    if wilk:
        c = wilk[0]
        flat = [lv['forms'] for lv in c['levels']]
        check(flat == [['big'], ['large'], ['huge'], ['enormous'], ['gigantic']],
              'big 那条链的形状变了：%r' % (flat,))
        check(c['index'] == 0, 'big 在 wilkinson 链里应是第 1 档（index 0），实际 %d' % c['index'])
        check(c['position_text'] == '第 1 档 / 共 5 档',
              '档位文案变了：%r' % (c['position_text'],))
        check(c['source_label'] == 'Wilkinson 2018',
              '源的中文名应由后端给，实际 %r' % (c['source_label'],))
        selfs = [lv['is_self'] for lv in c['levels']]
        check(selfs == [True, False, False, False, False],
              'is_self 只该落在命中的那一档，实际 %r' % (selfs,))

    # 同一个词在**另一条**链里必须落在另一档（不是拿第一条的结果凑）
    huge, _ = degree_scale.get_chains('huge')
    hw = [c for c in huge if c['source'] == 'wilkinson']
    check(bool(hw) and hw[0]['index'] == 2,
          'huge 在 wilkinson 链里应是第 3 档（index 2），实际 %r'
          % ([c['index'] for c in hw],))

    # 库外词必须干净地空着（不是抛异常、也不是返回一条空链）
    none_chains, none_total = degree_scale.get_chains('szzznotaword')
    check(none_chains == [] and none_total == 0,
          '库外词应返回 ([], 0)，实际 (%r, %r)' % (none_chains, none_total))
    check(degree_scale.build_block('szzznotaword') is None,
          '库外词的 build_block 必须是 None（字段整块不出现，不许返回空壳）')
    print('  big 的链逐字一致；huge 落在第 3 档；库外词干净返回空')


# ================================================================== §4
def s4():
    head('§4 三态：关掉 / 没建 / 指定（「关掉」与「没建」必须报不同的 reason）')
    default = degree_scale.db_path()
    check(bool(default) and default.endswith('degree_scale.db'),
          '默认路径应是 data/degree_scale.db，实际 %r' % (default,))

    # ① 关闭
    degree_scale.set_degree_scale_db(db_switch.OFF)
    check(degree_scale.db_path() is None, '关掉后 db_path() 必须是 None（不是默认路径）')
    check(degree_scale.is_ready() is False, '关掉后 is_ready() 必须是 False')
    st = degree_scale.status()
    check(st['available'] is False, '关掉后 status.available 应为 False')
    check(st['reason'] == 'db-off', '关掉后 reason 应是 db-off，实际 %r' % (st['reason'],))
    check(st['db'] is None, '关掉后 status.db 必须是 None（不能把字符串 off 当路径返回）')
    check(degree_scale.get_chains('big') == ([], 0), '关掉后查询必须返回空（不许还查得到）')
    check(degree_scale.build_block('big') is None, '关掉后 build_block 必须是 None')

    # ② 指向一个不存在的库：reason 必须换成 db-missing（不许和 db-off 混）
    degree_scale.set_degree_scale_db(os.path.join(ROOT, 'data', '_no_such_degree.db'))
    st2 = degree_scale.status()
    check(st2['reason'] == 'db-missing',
          '库不存在时 reason 应是 db-missing，实际 %r（与 db-off 混了就是撒谎）' % (st2['reason'],))
    check(st2['available'] is False, '库不存在时 available 应为 False')

    # ③ 恢复默认（三态里的 None = 未设置，不是关闭）
    degree_scale.set_degree_scale_db(None)
    check(degree_scale.db_path() == default, 'set(None) 应恢复默认路径，实际 %r'
          % (degree_scale.db_path(),))
    check(degree_scale.is_ready() is True, '恢复默认后 is_ready() 应为 True')
    st3 = degree_scale.status()
    check(st3['available'] is True and st3['reason'] == 'ok',
          '恢复默认后状态应是 available/ok，实际 %r' % (st3.get('reason'),))
    check(st3['scales'] == N_SCALES and st3['forms'] == N_FORMS,
          'status 的规模与实测不一致：%r' % ({'scales': st3['scales'], 'forms': st3['forms']},))
    print('  off → None/db-off；不存在的库 → db-missing；set(None) → 回默认')


# ================================================================== §5
def s5():
    head('§5 上限、确定性排序与「另有 N 条」（前端不做减法）')
    if not os.path.exists(DB):
        check(False, '库不存在，§5 无法执行')
        return
    chains, total = degree_scale.get_chains('fine')          # fine 实测落在 9 条链里
    check(total == 9, 'fine 应落在 9 条链里，实际 %d' % total)
    check(len(chains) == degree_scale.CHAIN_LIMIT,
          '默认应只回 %d 条，实际 %d' % (degree_scale.CHAIN_LIMIT, len(chains)))

    block = degree_scale.build_block('fine')
    check(block['total'] == 9 and block['count'] == 3,
          'build_block 的 total/count 应是 9/3，实际 %r'
          % ({'total': block['total'], 'count': block['count']},))
    check(block['more_text'] == '另有 6 条',
          '「另有 N 条」应由后端算好，实际 %r' % (block['more_text'],))

    # 排序必须确定：两次调用完全同序（LIMIT + 无 ORDER BY 会让这个断言随机红）
    a = [(c['source'], c['n_levels']) for c in degree_scale.get_chains('fine')[0]]
    b = [(c['source'], c['n_levels']) for c in degree_scale.get_chains('fine')[0]]
    check(a == b, '两次查询顺序不一致（排序不确定，LIMIT 取哪几条会漂）')
    # ⚠️ 判方向必须取**全部 9 条**（limit=50）：只取前 3 条时，前三条档位数恰好相同时
    #    升序和降序都对得上 —— 这条判据就会空转。假绿检验的 B 项当场证明了这一点：
    #    把 ORDER BY 改成 ASC，只判前 3 条竟然全绿，红的是 §3 的链形状。
    allc = degree_scale.get_chains('fine', limit=50)[0]
    lens = [c['n_levels'] for c in allc]
    check(len(lens) == 9, 'limit=50 应取回全部 9 条，实际 %d 条' % len(lens))
    check(all(x >= y for x, y in zip(lens, lens[1:])),
          '排序应按档位数降序（信息量大的先说），实际 %r' % (lens,))

    # 上限是参数，不是常量：传 1 就要真只回 1 条（但 total 仍要说实话）
    one, tot1 = degree_scale.get_chains('fine', limit=1)
    check(len(one) == 1 and tot1 == 9, 'limit=1 时应回 1 条但 total 仍是 9，实际 (%d, %d)'
          % (len(one), tot1))
    print('  fine: 9 条里只回 3 条 + 「另有 6 条」；两次查询同序；limit 参数生效')


# ================================================================== §6
def s6():
    head('§6 载荷层级：必须挂在 metadata 下（写错层级不报错，只会永远取不到）')
    # ⚠️ P2 起注入点在 `web_service/query_graph.py`（`query_word_metadata` 搬家了）。
    #    下面三条判据必须读**宿主文件**，否则会变成"永远找不到"的假红；
    #    顶层注入那条反例则要两个文件都看 —— 搬到哪儿都不能再冒出第二个位置。
    src = _read(QUERY_GRAPH)
    check("result['degree_scale'] = _degree" in src,
          'query_graph 里没有把 degree_scale 注入 result（= metadata）的那一行')
    # 顶层注入会造出第二个位置，前端读 metadata 就永远读不到
    top = [ln for ln in (_read(WEB_API) + _read(QUERY_GRAPH)).splitlines()
           if 'degree_scale' in ln and ln.strip().startswith("data['")]
    check(not top, '出现了顶层注入：%r' % (top,))
    check('degree_query.build_block(word)' in src,
          '注入点必须调 degree_query.build_block(word)（判据只有一份）')

    try:
        import web_api
        app = web_api.app
    except Exception as e:                                   # noqa: BLE001
        check(False, 'web_api 导入失败（%s: %s）—— §6 无法执行' % (type(e).__name__, e))
        return
    # ⚠️ `DB_PATH` 只在 `main()` 里赋值，import 时是 None —— 不补这一行，
    #    `/api/word/<w>` 会在 `sqlite3.connect(None)` 处 500（本节第一版就是这么假红的）。
    web_api.DB_PATH = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
    c = app.test_client()

    degree_scale.set_degree_scale_db(None)                   # 默认库（只读，不会写）
    r = c.get('/api/word/big')
    check(r.status_code == 200, '/api/word/big 应 200，实际 %d' % r.status_code)
    body = r.get_json() or {}
    meta = body.get('metadata') or {}
    check('degree_scale' in meta, 'metadata 里没有 degree_scale（层级写错了？）')
    check('degree_scale' not in body, '顶层也出现了一份 degree_scale（两个位置 = 迟早读错）')
    ds = meta.get('degree_scale') or {}
    check(ds.get('count') == 3 and ds.get('total') == 6,
          'big 的 count/total 应是 3/6，实际 %r'
          % ({'count': ds.get('count'), 'total': ds.get('total')},))
    check(bool(ds.get('note')) and '档位' in (ds.get('note') or ''),
          'note 应由后端给中文句子，实际 %r' % (ds.get('note'),))
    check(isinstance(ds.get('chains'), list) and len(ds['chains']) == 3,
          'chains 应是 3 条的列表')

    # 没有数据的词：字段**整块不存在**（不是空对象，也不许 available:false）
    r2 = c.get('/api/word/cat')
    m2 = (r2.get_json() or {}).get('metadata') or {}
    check('degree_scale' not in m2,
          '没有级阶数据的词也带了 degree_scale 字段（会露一个空面板）')
    print('  big → metadata.degree_scale（3/6，note 中文）；cat → 字段整个不存在')


# ================================================================== §7
def s7():
    head('§7 铁律 12：源名映射表只许在后端')
    mod = _read(MODULE)
    for src_key, label in (('demelo', 'deMelo 2013'), ('crowd', 'Cocos 2018'),
                           ('wilkinson', 'Wilkinson 2018')):
        check("'%s':" % src_key in mod and label in mod,
              '后端 SOURCE_LABELS 缺 %s → %s' % (src_key, label))

    js = _read(FRONT)
    # 剥掉注释再查：模块头部正举着源名当例子，不剥就是假红（V11.72 踩过同款）
    import re as _re
    code = _re.sub(r'/\*[\s\S]*?\*/', '', js)
    code = _re.sub(r'(?m)^\s*//.*$', '', code)
    leaks = [x for x in ('demelo', 'crowd', 'wilkinson') if x in code.lower()]
    check(not leaks, '前端代码里出现源名：%r（源名必须由后端 source_label 下发）' % (leaks,))
    check('source_label' in js, '前端没有读 source_label（那它怎么显示源名？）')
    check('total -' not in code and '- count' not in code,
          '前端自己算「另有 N 条」（截断时会算错，应由后端 more_text 下发）')
    print('  后端 3 个源名齐全；前端代码 0 处源名 / 0 处减法（已剥注释）')


# ================================================================== §8
def s8():
    head('§8 关掉之后接口不许 500（降级要说话，不是崩）')
    try:
        import web_api
        app = web_api.app
    except Exception as e:                                   # noqa: BLE001
        check(False, 'web_api 导入失败（%s: %s）—— §8 无法执行' % (type(e).__name__, e))
        return
    web_api.DB_PATH = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
    c = app.test_client()

    degree_scale.set_degree_scale_db(db_switch.OFF)
    try:
        st = c.get('/api/degree-scale/status')
        check(st.status_code == 200, '关掉后 status 应 200，实际 %d' % st.status_code)
        j = st.get_json() or {}
        check(j.get('reason') == 'db-off' and j.get('db') is None,
              '关掉后 status 应报 db-off / db=None，实际 %r' % (j,))

        # 判 **500**，不是 `>= 500`：503 是带 reason 的降级，是要的样子
        crashers = []
        for ep in ('/api/word/big', '/api/word/cat'):
            r = c.get(ep)
            if r.status_code == 500:
                crashers.append('%s → 500' % ep)
            if 'degree_scale' in ((r.get_json() or {}).get('metadata') or {}):
                crashers.append('%s 仍带 degree_scale' % ep)
        check(not crashers, '关掉之后：%s' % '、'.join(crashers))
    finally:
        degree_scale.set_degree_scale_db(None)               # 收尾回默认（只读，安全）
    print('  off → status 200 + db-off；/api/word 不 500 且不带该字段（收尾已复位）')


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.main_db()
    if why:
        print('[SKIP] ' + why)
        return 2
    why = _needs.data_file('data/degree_scale.db', '程度量表库')
    if why:
        print('[SKIP] ' + why)
        return 2
    print('=' * 70)
    print('程度级阶守卫（V11.73）—— 档位顺序、极名边界、三态与载荷层级')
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
