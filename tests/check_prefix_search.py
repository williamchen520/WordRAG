# -*- coding: utf-8 -*-
"""前缀搜索的守卫：判据对、出口唯一、limit 有夹取（V11.84）。

为什么要有它：`LIKE 'p%'` → 区间扫描 换的是**一个手写判据**（自己算开区间上界），
而这类判据错了**不会崩**，只会悄悄少给几个词 ——「搜索框里少一个词」没人会报 bug，
只会有人觉得「这软件词库不全」。所以这里不靠推导，靠**穷举**：

  §1 出口唯一    —— 用 AST 看「真正被执行的 SQL」，前缀形态的 LIKE 一处都不许留
  §2 判据穷举    —— 词表里每个词的所有前缀都试，区间结果必须逐条等于 startswith
  §3 真实库不变量 —— 141 万词全小写（`lower()` 才安全）+ 词数与 LIKE 逐条相等
  §4 limit 夹取  —— `abc` / `0` / `1e8` 都不许原样穿进 SQL
  §5 端点        —— `/api/search` 的九种输入（含 `%` 与超长 limit）

§1 为什么用 AST 而不是正则：本项目已经栽过 8 次「守卫读到自己写的说明」——
注释、docstring、改名后的常量都会让正则假红/假绿。`execute(...)` 的**第一实参**
才是 SQL，别的都是文本。

跑法：./venv_rag/Scripts/python.exe tests/check_prefix_search.py
"""
from __future__ import print_function

import ast
import io
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

import prefix_search                                # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0
FAILED = []

WEB = os.path.join(ROOT, 'web_service')
MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
EXECUTORS = ('execute', 'executemany', 'executescript')

# §1：允许存在的 LIKE（逐条核对过）。键是（文件名, 归一化后的 SQL）。
#   oewn.py      —— `sqlite_master` 里找索引名，不是查词
#   ai_helper.py —— 词缀的**后缀**分支（`'%' + variant`），没有倒排索引，改不了
ALLOWED_LIKE = {
    ('oewn.py', "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"):
        'schema 自省，不碰 words',
    ('ai_helper.py', "SELECT DISTINCT word FROM words WHERE word LIKE ? ESCAPE '\\' LIMIT ?"):
        '后缀分支：绑定的是 %x，没有倒排索引只能 SCAN',
}

# 夹具词表：故意把「互相是前缀」「大小写」「非 ASCII」「emoji」「通配符字符」
# 「U+10FFFF 结尾」「300 字符」全放进去 —— §2 要把每个词拆成所有前缀逐个验。
WORDS = [
    'r', 'ru', 'rub', 'ruby', 'ruby', 'rust', 'rus', 'rusk', 'run', 'runs',
    'running', 'runner', 'rut', 'ruts', 'ruf', 'rug', 'rugs', 'rum', 'rums',
    'a', 'ab', 'abc', 'abcd', 'abce', 'abd', 'z', 'zz', 'zzz', 'zygote',
    'pre', 'prefix', 'preface', 'prefer', 'con', 'conc', 'conch',
    'Ruby',                                     # 大写：区间是字节比较，必须与 startswith 一致
    '\u00fc', '\u00fcber', '\u00fcberall',      # ü / über / überall
    '\u4e2d\u6587', '\u4e2d\u6587\u8bcd',       # 中文 / 中文词
    '\U0001f600', '\U0001f600x', '\U0001f601',  # 😀 / 😀x / 😁
    '', "'", '%', '_', 'r%', 'r_', 'ru%', 'a b', 'a b c',
    'a\U0010FFFF', 'a\U0010FFFFx', 'a\U0010FFFEx',   # 上界函数的天花板
    'x' * 300, 'x' * 300 + 'y',
]


def sec(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


def ok(cond, label):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ✓ %s' % label)
    else:
        FAIL += 1
        FAILED.append(label)
        print('  ✗ %s' % label)
    return bool(cond)


def skip(label):
    global SKIP
    SKIP += 1
    print('  - %s（跳过）' % label)


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding='utf-8', errors='replace', newline='') as fh:
        return fh.read()


def http_layer_files():
    """HTTP 层的全部源码文件：web_api.py + routes/*.py。

    P3 之后路由函数按主题搬进 routes/，`/api/search` 的实现在 word.py 里。
    守卫要跟着函数走，所以把「HTTP 层」当一个整体来扫，而非钉死某个文件名。
    """
    rels = ['web_service/web_api.py']
    routes_dir = os.path.join(WEB, 'routes')
    if os.path.isdir(routes_dir):
        for name in sorted(os.listdir(routes_dir)):
            if name.endswith('.py'):
                rels.append('web_service/routes/' + name)
    return [r for r in rels if os.path.isfile(os.path.join(ROOT, r))]


def route_handlers(path_literal):
    """→ [(相对路径, 函数名, AST 节点)]：用 `@x.route(<path_literal>)` 注册的顶层函数。

    按**路径**找宿主而不是按文件名：搬家不该让守卫变红，但「注册没了」
    或「函数体不再走唯一出口」必须变红。
    """
    out = []
    for rel in http_layer_files():
        try:
            tree = ast.parse(read(rel))
        except SyntaxError as exc:
            print('  WARN 无法解析 %s：%s' % (rel, exc))
            continue
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not dec.args:
                    continue
                if getattr(dec.func, 'attr', None) != 'route':
                    continue
                arg = dec.args[0]
                if isinstance(arg, ast.Constant) and arg.value == path_literal:
                    out.append((rel, node.name, node))
    return out


# ===========================================================================
# §1
# ===========================================================================
def module_constants(tree):
    """→ 模块级 `NAME = '字符串'` 的映射（SQL 常量的常见形态）。"""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    out[tgt.id] = node.value.value
    return out


def _is_pct_const(expr, at_start):
    """判断常量是否**以** `%` 开头（或结尾）。"""
    if not (isinstance(expr, ast.Constant) and isinstance(expr.value, str)):
        return False
    s = expr.value
    return s.startswith('%') if at_start else s.endswith('%')


def binding_kind(expr):
    """绑定值的前缀/后缀形态：`x + '%'` = prefix，`'%' + x` = suffix，其余 unknown。

    这一步是 §1 的关键：两处 LIKE 的 **SQL 长得一模一样**，区别只在绑定的那一侧。
    只看 SQL 分不出来，只看注释又会被注释骗。
    """
    if expr is None:
        return 'none'
    if isinstance(expr, ast.Tuple):
        return binding_kind(expr.elts[0]) if expr.elts else 'none'
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        if _is_pct_const(expr.right, at_start=False):
            return 'prefix'
        if _is_pct_const(expr.left, at_start=True):
            return 'suffix'
        return 'unknown'
    if isinstance(expr, ast.JoinedStr):           # f'...{x}%'
        tail = [v for v in expr.values if isinstance(v, ast.Constant)]
        if tail and isinstance(tail[-1].value, str) and tail[-1].value.endswith('%'):
            return 'prefix'
        if tail and isinstance(tail[0].value, str) and tail[0].value.startswith('%'):
            return 'suffix'
        return 'unknown'
    return 'unknown'


def scan_sql_calls(path):
    """→ [{line, sql, kind}]，只收「真的会被执行」的 SQL。"""
    src = read(path)
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        return [{'line': 0, 'sql': 'PARSE_ERROR %s' % exc, 'kind': 'unknown'}]
    consts = module_constants(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (isinstance(fn, ast.Attribute) and fn.attr in EXECUTORS):
            continue
        if not node.args:
            continue
        a0 = node.args[0]
        sql = None
        if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
            sql = a0.value
        elif isinstance(a0, ast.Name):
            sql = consts.get(a0.id)
        elif isinstance(a0, ast.JoinedStr):
            sql = ' '.join(v.value for v in a0.values
                           if isinstance(v, ast.Constant) and isinstance(v.value, str))
        if not sql:
            continue
        found.append({'line': node.lineno, 'sql': ' '.join(sql.split()),
                      'kind': binding_kind(node.args[1] if len(node.args) > 1 else None)})
    return found


def s1_exit():
    sec('§1  前缀 LIKE 只剩一个出口（AST 看被执行的 SQL）')
    files = []
    for name in sorted(os.listdir(WEB)):
        if name.endswith('.py'):
            files.append(os.path.join(WEB, name))
    ai_dir = os.path.join(WEB, 'ai')
    if os.path.isdir(ai_dir):
        for name in sorted(os.listdir(ai_dir)):
            if name.endswith('.py'):
                files.append(os.path.join(ai_dir, name))
    ok(len(files) >= 20, '§1.0 扫到 %d 个生产 .py（少于 20 说明扫描路径坏了）' % len(files))

    offenders = []
    seen_like = []
    parsed = 0
    for path in files:
        rel = os.path.relpath(path, WEB).replace('\\', '/')
        base = os.path.basename(path)
        # 预筛：文件里连 `LIKE` 三个字母都没有，就不可能执行一条 LIKE SQL。
        # 全量 AST 解析 37 个文件要 8 s，够把这条守卫从「顺手跑」变成「懒得跑」。
        # （拆成 'LIK'+'E' 能躲过预筛，但那种写法本身就该判红；
        #  `_falsify_v1184.py` 的 C / F 两个变异证明「改回 LIKE」仍然会被抓。）
        with io.open(path, encoding='utf-8', errors='replace') as fh:
            if 'LIKE' not in fh.read().upper():
                continue
        parsed += 1
        for hit in scan_sql_calls(path):
            up = hit['sql'].upper()
            if ' LIKE ' not in up:
                continue
            seen_like.append((base, hit['line'], hit['sql'], hit['kind']))
            if 'WORDS' not in up:
                continue
            if hit['kind'] == 'prefix' and base != 'prefix_search.py':
                offenders.append('%s:%s %s' % (rel, hit['line'], hit['sql']))
    ok(parsed >= 2, '§1.0b 预筛后仍解析 %d 个文件（≥2：web_api + ai_helper）' % parsed)
    ok(not offenders,
       '§1.1 words 表上没有「前缀形态」的 LIKE（%s）' % (offenders or '无'))

    unknown = [s for s in seen_like if s[3] == 'unknown' and s[0] != 'prefix_search.py']
    ok(not unknown, '§1.2 没有「分不出前缀还是后缀」的 LIKE（%s）'
       % (['%s:%s' % (u[0], u[1]) for u in unknown] or '无'))

    allowed_hit = [s for s in seen_like if (s[0], s[2]) in ALLOWED_LIKE]
    ok(len(allowed_hit) == len(ALLOWED_LIKE),
       '§1.3 允许清单里的两条 LIKE 都还在（实际 %d / 期望 %d）：%s'
       % (len(allowed_hit), len(ALLOWED_LIKE),
          ['%s:%s(%s)' % (a[0], a[1], a[3]) for a in allowed_hit]))
    ok(all(a[3] == 'suffix' for a in allowed_hit if a[0] == 'ai_helper.py'),
       '§1.4 ai_helper 剩下的那条绑定的是 `%x`（后缀），不是 `x%`')

    src = read('web_service/prefix_search.py')
    tree = ast.parse(src)
    ok(prefix_search.PREFIX_SQL.count('?') == 3
       and '>=' in prefix_search.PREFIX_SQL and '<' in prefix_search.PREFIX_SQL
       and 'LIKE' not in prefix_search.PREFIX_SQL.upper(),
       '§1.5 PREFIX_SQL 是区间形态、3 个占位符：%s' % prefix_search.PREFIX_SQL)
    ok('LIKE' in prefix_search.FALLBACK_SQL.upper(),
       '§1.6 退回路径仍保留 LIKE（只给「没有上界」的前缀用）')
    sql_consts = {k: v for k, v in module_constants(tree).items() if 'SELECT' in v.upper()}
    ok(set(sql_consts) == {'PREFIX_SQL', 'FALLBACK_SQL'},
       '§1.7 模块级 SQL 常量恰好两个（实际 %r）' % sorted(sql_consts))
    defs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    ok({'query_prefix', 'upper_bound', 'clamp_limit', 'normalize'} <= defs,
       '§1.8 模块定义 query_prefix / upper_bound / clamp_limit / normalize（%r）'
       % sorted(defs))

    # P3 把 `/api/search` 的实现搬去了 routes/word.py，所以按**路径字面量**找宿主，
    # 不钉死文件名：钉死的话搬家后只会判红，而那不是缺陷。
    # 只断言「HTTP 层某处调了 query_prefix」太松 —— 别的接口也调它时会假绿，
    # 所以这里定位到**注册 /api/search 的那个函数**，在它函数体里数调用点。
    handlers = route_handlers('/api/search')
    qp = []
    if len(handlers) == 1:
        qp = [n for n in ast.walk(handlers[0][2])
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
              and n.func.attr == 'query_prefix'
              and isinstance(n.func.value, ast.Name)
              and n.func.value.id == 'prefix_search']
    ok(len(handlers) == 1 and bool(qp),
       '§1.10 注册 /api/search 的函数调的是 prefix_search.query_prefix（%s）'
       % (('%s::%s —— %d 处' % (handlers[0][0].split('/')[-1],
                                handlers[0][1], len(qp)))
          if len(handlers) == 1 else
          '注册点 %d 处：%r' % (len(handlers),
                             [r.split('/')[-1] + '::' + n for r, n, _ in handlers])))
    ai_calls = [n for n in ast.walk(ast.parse(read('web_service/ai_helper.py')))
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == 'query_prefix'
                and isinstance(n.func.value, ast.Name)
                and n.func.value.id == 'prefix_search']
    ok(bool(ai_calls),
       '§1.11 ai_helper 调的是 prefix_search.query_prefix（%d 处）' % len(ai_calls))


# ===========================================================================
# §2
# ===========================================================================
def build_fixture():
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE words (id INTEGER PRIMARY KEY, '
                 'word TEXT NOT NULL, source TEXT NOT NULL)')
    conn.execute('CREATE INDEX idx_words_word ON words(word)')
    rows = []
    for i, w in enumerate(WORDS):
        rows.append((w, 'fixture'))
        if i % 3 == 0:                       # 故意造重复：DISTINCT 必须真的去重
            rows.append((w, 'fixture2'))
    conn.executemany('INSERT INTO words (word, source) VALUES (?, ?)', rows)
    conn.commit()
    return conn


def s2_bounds():
    sec('§2  区间判据穷举（每个词的所有前缀）')
    conn = build_fixture()
    distinct = sorted({w for w in WORDS})
    prefixes = set()
    for w in distinct:
        for i in range(1, len(w) + 1):
            prefixes.add(w[:i])
    prefixes |= {'zzzz', 'RU', 'Ru', '%', '_', 'r%', 'a b', '\u4e2d'}
    prefixes.discard('')
    ok(len(prefixes) > 200, '§2.0 共 %d 个前缀参与穷举' % len(prefixes))

    bad = []
    fallback = []
    for p in sorted(prefixes):
        # 注意 `query_prefix` 会 `lower()` 入参 —— 期望那侧也要先归一，
        # 否则 'R' 这种输入会被判成「少给了 Ruby」（其实是**故意**不区分大小写）。
        expected = sorted(w for w in distinct if w.startswith(prefix_search.normalize(p)))
        got = prefix_search.query_prefix(conn, p, prefix_search.MAX_LIMIT)
        if len(expected) > prefix_search.MAX_LIMIT:
            bad.append('%r 夹具太大' % p)
            continue
        if got != expected:
            # 报**第一处差异**，别只报前 4 个（前 4 个往往相同，看着像没错）
            idx = next((i for i in range(min(len(got), len(expected)))
                        if got[i] != expected[i]), min(len(got), len(expected)))
            bad.append('%r 第 %d 项：期望 %r 实际 %r（共 %d/%d 项）'
                       % (p[:16], idx,
                          expected[idx:idx + 2], got[idx:idx + 2],
                          len(expected), len(got)))
        if prefix_search.upper_bound(prefix_search.normalize(p)) is None:
            fallback.append(p)
    ok(not bad, '§2.1 全部前缀：区间结果 == startswith 结果（前 3 个不一致：%s）'
       % (bad[:3] or '无'))
    ok(len(fallback) == 1,
       '§2.2 只有一个前缀走退回路径（以 U+10FFFF 结尾）：%r' % [f[:3] for f in fallback])
    ok(bool(prefix_search.query_prefix(conn, 'a\U0010FFFF', 10)),
       '§2.3 退回路径真的能查到词（%r）'
       % (prefix_search.query_prefix(conn, 'a\U0010FFFF', 3),))

    # 上界函数本身：不许拿 p + '\uffff' 糊弄（那样 `ab\uffff` 之外的词会被圈进来）
    hi = prefix_search.upper_bound('ab')
    ok(hi == 'ac', '§2.4 upper_bound("ab") == "ac"（实际 %r）' % hi)
    ok(prefix_search.upper_bound('a' + chr(0xD7FF)) == 'a' + chr(0xE000),
       '§2.5 上界跳过代理区（chr(0xD800) 编不成 UTF-8，绑上去会抛 UnicodeEncodeError）')
    ok(prefix_search.upper_bound('a' + chr(0x10FFFF)) is None,
       '§2.6 U+10FFFF 结尾给不出上界 → None（不返回错的上界）')

    # 空 / 非法入参
    ok(prefix_search.query_prefix(conn, '', 10) == [],
       '§2.7 空前缀 → []（不返回全库）')
    ok(prefix_search.query_prefix(conn, None, 10) == [],
       '§2.8 非字符串入参 → []（不抛异常）')
    ok(prefix_search.query_prefix(conn, '  ru  ', 10)
       == prefix_search.query_prefix(conn, 'ru', 10),
       '§2.9 两端空白被 strip 掉')
    ok(prefix_search.query_prefix(conn, 'RU', 10)
       == prefix_search.query_prefix(conn, 'ru', 10),
       '§2.10 入参被 lower（词库里没有大写词，见 §3）')

    # 通配符按字面处理 —— 这是**行为变化**，必须是故意的
    ok('%' in prefix_search.query_prefix(conn, '%', 10),
       '§2.11 `q=%%` 按字面找「以 %% 开头的词」，不再当通配符'
       '（%r）' % (prefix_search.query_prefix(conn, '%', 5),))
    ok('rub' not in prefix_search.query_prefix(conn, '%', 10),
       '§2.12 `q=%%` 不再返回与输入无关的词')
    conn.close()


# ===========================================================================
# §3
# ===========================================================================
def s3_real_db():
    sec('§3  真实库：全小写不变量 + 词数与 LIKE 逐条相等')
    if not os.path.exists(MAIN_DB):
        skip('主库不存在：%s' % MAIN_DB)
        return
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB.replace('\\', '/'), uri=True)
    try:
        # 这一条是**唯一**能让「入口 lower()」变成缺陷的检查：区间比较是区分大小写的
        # 字节比较，词库里只要有一个词带大写，`lower()` 过的入参就会静默漏掉它。
        # 代价 2.7 s（238 万行全扫），值。
        upper = conn.execute(
            "SELECT count(DISTINCT word) FROM words WHERE word GLOB '*[A-Z]*'").fetchone()[0]
        ok(upper == 0, '§3.1 141 万词里含大写字母的 %d 个（必须 0，`lower()` 才安全）' % upper)
        rows = conn.execute('SELECT count(*) FROM words').fetchone()[0]
        ok(rows > 2000000, '§3.2 行数 %s（> 200 万，说明挂的是真库不是夹具）' % format(rows, ','))

        # 注意口径：`count(DISTINCT word) ... LIKE` 是整表扫，一条 ≈1.9 s。
        # 判据的正确性已由 §2 穷举证明，这里只验证「真数据上也成立」——
        # 所以取 2 个前缀做词数比对、3 个前缀做词表比对，不再 4×4 全跑。
        bad = []
        for p in ('ru', 'pre'):
            n_like = conn.execute(
                'SELECT count(DISTINCT word) FROM words WHERE word LIKE ?',
                (p + '%',)).fetchone()[0]
            n_range = conn.execute(
                'SELECT count(*) FROM (SELECT DISTINCT word FROM words '
                'WHERE word >= ? AND word < ?)', prefix_search.bounds(p)).fetchone()[0]
            if n_like != n_range:
                bad.append('%s 词数 %d/%d' % (p, n_like, n_range))
        for p in ('ru', 'pre', 'etymo'):
            got = prefix_search.query_prefix(conn, p, 10)
            like = [r[0] for r in conn.execute(
                'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT 10', (p + '%',))]
            if got != like:
                bad.append('%s 词表 %r/%r' % (p, got[:3], like[:3]))
        ok(not bad, '§3.3 真库上词数（2 个前缀）与词表（3 个前缀）都与 LIKE 相同（%s）'
           % (bad or '无'))
    finally:
        conn.close()


# ===========================================================================
# §4
# ===========================================================================
def s4_limit():
    sec('§4  limit 夹取')
    cases = [(10, 10), ('7', 7), (0, 1), (-5, 1), (201, prefix_search.MAX_LIMIT),
             (10 ** 8, prefix_search.MAX_LIMIT), ('abc', prefix_search.DEFAULT_LIMIT),
             (None, prefix_search.DEFAULT_LIMIT), ('', prefix_search.DEFAULT_LIMIT),
             ('200', 200)]
    bad = []
    for raw, want in cases:
        got = prefix_search.clamp_limit(raw)
        if got != want:
            bad.append('%r→%r(期望 %r)' % (raw, got, want))
    ok(not bad, '§4.1 十个入参都夹到 [1, %d]（%s）' % (prefix_search.MAX_LIMIT, bad or '无'))
    ok(prefix_search.MAX_LIMIT <= 1000,
       '§4.2 上限 %d ≤ 1000（全库 141 万词，不夹取会把响应撑爆）'
       % prefix_search.MAX_LIMIT)


# ===========================================================================
# §5
# ===========================================================================
def s5_endpoint():
    sec('§5  /api/search 端点')
    import web_api
    tmp = tempfile.mkdtemp(prefix='etym_prefix_')
    path = os.path.join(tmp, 'words.db')
    try:
        conn = sqlite3.connect(path)
        conn.execute('CREATE TABLE words (id INTEGER PRIMARY KEY, word TEXT NOT NULL, '
                     'source TEXT NOT NULL)')
        conn.execute('CREATE INDEX idx_words_word ON words(word)')
        conn.executemany('INSERT INTO words (word, source) VALUES (?, ?)',
                         [(w, 's') for w in ('ru', 'rub', 'ruby', 'rust', 'run',
                                             'pre', 'prefix', '%', 'r%')])
        conn.commit()
        conn.close()

        web_api.DB_PATH = path
        with web_api.app.test_client() as cli:
            def get(qs):
                r = cli.get('/api/search' + qs)
                return r.status_code, (r.get_json() or {}).get('words')

            code, words = get('?q=ru')
            ok(code == 200 and words == ['ru', 'rub', 'ruby', 'run', 'rust'],
               '§5.1 `q=ru` → 按词序的 5 个词（%r）' % (words,))
            code, words2 = get('?q=RU')
            ok(words2 == words, '§5.2 `q=RU` 与 `q=ru` 一致（入参已 lower）')
            code, words = get('?q=')
            ok(code == 200 and words == [], '§5.3 `q=` → []')
            code, words = get('')
            ok(code == 200 and words == [], '§5.4 没有 q → []')
            code, words = get('?q=zzz')
            ok(code == 200 and words == [], '§5.5 查不到 → []（不是 404/500）')
            code, words = get('?q=%25')          # q=%
            ok(code == 200 and words == ['%'],
               '§5.6 `q=%%` → 只返回字面以 %% 开头的词（%r）' % (words,))
            code, words = get('?q=ru&limit=2')
            ok(words == ['ru', 'rub'], '§5.7 `limit=2` → 2 个（%r）' % (words,))
            r_words = ['r%', 'ru', 'rub', 'ruby', 'run', 'rust']
            code, words = get('?q=r&limit=abc')
            ok(code == 200 and words == r_words,
               '§5.8 `limit=abc` → 200 + 默认 10，不再 500（%r）' % (words,))
            code, words = get('?q=r&limit=100000')
            ok(code == 200 and words == r_words,
               '§5.9 `limit=100000` → 夹到 %d 后返回全部 6 个（不是 100000）'
               % prefix_search.MAX_LIMIT)
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def s6_encrypted():
    sec('§6  密文连接上也要对（sqlcipher 的 Row 与 sqlite3 不是同一个类）')
    try:
        import sqlcipher3
    except Exception as exc:                        # noqa: BLE001
        skip('没有 sqlcipher3（%s）：密文这一路验不了' % exc)
        return
    import opendb
    tmp = tempfile.mkdtemp(prefix='etym_prefix_enc_')
    path = os.path.join(tmp, 'enc.db')
    key = 'ab' * 32                                 # 夹具密钥，不是产品密钥
    old_env = os.environ.get('ETYMOLOGY_DB_KEY')
    try:
        raw = sqlcipher3.connect(path)
        raw.execute('PRAGMA key = "x\'%s\'"' % key)
        raw.execute('CREATE TABLE words (id INTEGER PRIMARY KEY, '
                    'word TEXT NOT NULL, source TEXT NOT NULL)')
        raw.execute('CREATE INDEX idx_words_word ON words(word)')
        raw.executemany('INSERT INTO words (word, source) VALUES (?, ?)',
                        [(w, 's') for w in ('ab', 'abc', 'abcd', 'abd', 'zz', 'ab')])
        raw.commit()
        raw.close()

        os.environ['ETYMOLOGY_DB_KEY'] = key
        ok(opendb.file_kind(path) == 'encrypted', '§6.1 夹具确实是密文库')
        ok(b'SQLite format 3' not in open(path, 'rb').read(16),
           '§6.2 文件头不是明文魔数')

        conn = opendb.connect_ro(path)
        try:
            ok(prefix_search.query_prefix(conn, 'ab', 10) == ['ab', 'abc', 'abcd', 'abd'],
               '§6.3 密文连接上区间结果正确（去重 + 词序）')
        finally:
            conn.close()

        conn = opendb.connect_ro(path, row=True)
        try:
            ok(prefix_search.query_prefix(conn, 'ab', 2) == ['ab', 'abc'],
               '§6.4 row=True（Row 工厂）也走 index 访问，不依赖 conn.row_factory')
        finally:
            conn.close()

        # 换一把错密钥**重新开一个连接**再查。注意：不能在本连接上再发一次
        # `PRAGMA key` —— 已经 keyed 的连接上它是**静默无操作**（SQLCipher 要求在
        # 任何其他操作之前发），实测「换完还能查」，差点写成一条假断言。
        os.environ['ETYMOLOGY_DB_KEY'] = 'cd' * 32
        try:
            conn = opendb.connect_ro(path)
            conn.close()
            ok(False, '§6.5 错密钥居然打开了（不该发生）')
        except Exception as exc:                # noqa: BLE001
            ok(isinstance(exc, tuple(opendb.Error)),
               '§6.5 错密钥被 `opendb.Error`（元组）接住：%s' % type(exc).__name__)
            ok(not isinstance(exc, sqlite3.Error),
               '§6.6 同一个异常**不是** sqlite3.Error 的子类 —— 写裸 except 会漏掉它'
               '（%s，%s）' % (type(exc).__module__, type(exc).__name__))
        finally:
            os.environ['ETYMOLOGY_DB_KEY'] = key
    finally:
        if old_env is None:
            os.environ.pop('ETYMOLOGY_DB_KEY', None)
        else:
            os.environ['ETYMOLOGY_DB_KEY'] = old_env
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    s1_exit()
    s2_bounds()
    s3_real_db()
    s4_limit()
    s5_endpoint()
    s6_encrypted()

    print('\n' + '=' * 74)
    print('PASS %d / FAIL %d / SKIP %d' % (PASS, FAIL, SKIP))
    if FAILED:
        print('失败项：')
        for f in FAILED:
            print('  · %s' % f)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
