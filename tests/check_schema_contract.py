# -*- coding: utf-8 -*-
"""守卫：`architecture/schema.json` 必须与建库脚本逐字一致。

## 它防的是什么

schema 契约有两种烂法，两种都不报错：

  1. **产物过期**：改了 `build_*.py` 的 `CREATE TABLE`，忘了重跑抽取器。
     契约还是旧的，于是「契约说了算」变成了「契约说谎」。
  2. **有人手改契约**：直接编辑 `schema.json` 让它"看起来对"，代码没动。
     这和手改 `spec_exec/*.json` 是同一个动作。

两种都靠「重新抽一遍，逐字比对」解决 —— 不信任磁盘上的契约，
只信任从源码算出来的那份。

## 除了比对，还查五条硬约束

| 编号 | 约束 | 为什么它会红 |
|---|---|---|
| SC-01 | `WITHOUT ROWID` 的表必须有主键 | SQLite 硬要求，缺了建库当场报错 |
| SC-02 | 每张表至少一列 | 空表在 SQLite 里合法，但一定不是本意 |
| SC-03 | 同一方言下同一张表只许定义一次 | 出现 `#2` = 脚本里有两份同方言建表，二者必有一份是死的 |
| SC-04 | 索引引用的表/列必须存在 | 建索引不会因为表名写错而静默通过 |
| SC-05 | `raw` 能在 sqlite3 里建出表，且 `PRAGMA table_info` 与 `columns` 逐列一致 | 抽取器自己解析错时，SC-01~04 全绿 |

## SC-05 为什么必须有（本文件的第二次假绿）

「重新抽一遍再比」这个办法有个前提：**抽取器是对的**。它错了，两边一起错，比对就是绿的。

真实发生过：v2 的抽取器用正则扫源码文本，遇到

    word TEXT NOT NULL,   -- target 的小写词形
    side TEXT NOT NULL,   -- 'L' 左 / 'R' 右

会先压掉换行（注释失去行尾），再按逗号切列 —— 注释把后面所有列吞掉，
`collocations` 8 列只剩 1 列 + 6 个名字叫 `--` 的幽灵列，而 SC-01~04 全通过
（幽灵列上恰好挂着 primary_key 标记，于是 SC-01 也满足）。契约这么错了整整一版。

SC-05 换了个**外部真理**：让 SQLite 自己解析 `raw`，再看它建出来的列和契约记的是否一致。
抽取器和校验器不再共用同一个脑子 —— 这才是「互校」，不是「自证」。

所以 `raw` 现在是**可直接执行**的 DDL（注释已在抽取阶段剥掉）。

## 用法

    python tests/check_schema_contract.py            # 比对 + 不变量
    python tests/check_schema_contract.py --selftest # 额外自证：造假违规必须变红

退出码：0 全通过 / 1 契约漂移 / 2 不变量或 SC-05 违反 / 3 自证失败
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(ROOT, 'architecture', 'schema.json')
EXTRACTOR = os.path.join(ROOT, 'tools', 'extract_schema.py')


def make_console_safe() -> None:
    try:
        sys.path.insert(0, ROOT)
        from web_service.console_io import make_console_safe as _impl
        _impl()
    except Exception:
        try:
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass


def load_extractor():
    spec = importlib.util.spec_from_file_location('extract_schema_mod', EXTRACTOR)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


# ── 比对 ────────────────────────────────────────────────────────────────────

def diff_contract(expected: dict, actual: dict) -> list[str]:
    """逐层比对，返回人类可读的漂移清单。expected=从代码算的，actual=磁盘上的。"""
    out: list[str] = []
    e_db, a_db = expected['databases'], actual.get('databases', {})

    for db in sorted(set(e_db) - set(a_db)):
        out.append(f'契约缺库：{db}（代码里有，schema.json 里没有）')
    for db in sorted(set(a_db) - set(e_db)):
        out.append(f'契约多库：{db}（schema.json 里有，代码里没有）')

    for db in sorted(set(e_db) & set(a_db)):
        e_t, a_t = e_db[db]['tables'], a_db[db]['tables']
        for t in sorted(set(e_t) - set(a_t)):
            out.append(f'{db}：契约缺表 {t}')
        for t in sorted(set(a_t) - set(e_t)):
            out.append(f'{db}：契约多表 {t}（代码里已删？）')
        for t in sorted(set(e_t) & set(a_t)):
            e_v, a_v = e_t[t]['variants'], a_t[t]['variants']
            for d in sorted(set(e_v) - set(a_v)):
                out.append(f'{db}.{t}：契约缺方言变体 {d}')
            for d in sorted(set(a_v) - set(e_v)):
                out.append(f'{db}.{t}：契约多方言变体 {d}')
            for d in sorted(set(e_v) & set(a_v)):
                ev, av = e_v[d], a_v[d]
                # 逐字段比对，**不只比 raw**。
                # 为什么：手改契约的人改的往往正是 columns/constraints 这些派生字段，
                # 而 raw 是另一个字段 —— 只比 raw 会漏掉「columns 被改了、raw 没动」。
                # 这个漏洞是本文件第一版真实踩到的：手工把 bnc_rank 的类型改成 TEXT，
                # 守卫仍判绿。内置变异测不出来，因为它同时改了 raw。
                if ev['without_rowid'] != av['without_rowid']:
                    out.append(f'{db}.{t}[{d}]：WITHOUT ROWID 变了 {av["without_rowid"]} → {ev["without_rowid"]}')
                ee = {c['name']: c for c in ev['columns']}
                aa = {c['name']: c for c in av['columns']}
                for c in sorted(set(ee) - set(aa)):
                    out.append(f'{db}.{t}[{d}]：代码有、契约无此列 {c} {ee[c]["type"]}')
                for c in sorted(set(aa) - set(ee)):
                    out.append(f'{db}.{t}[{d}]：契约有、代码无此列 {c} {aa[c]["type"]}')
                for c in sorted(set(ee) & set(aa)):
                    for key in ('type', 'not_null', 'primary_key', 'unique', 'default'):
                        if ee[c][key] != aa[c][key]:
                            out.append(f'{db}.{t}[{d}].{c}：{key} {aa[c][key]!r} → {ee[c][key]!r}')
                if ev['constraints'] != av['constraints']:
                    for c in ev['constraints']:
                        if c not in av['constraints']:
                            out.append(f'{db}.{t}[{d}]：代码新增约束 {c}')
                    for c in av['constraints']:
                        if c not in ev['constraints']:
                            out.append(f'{db}.{t}[{d}]：契约有约束、代码已删 {c}')
                if ev['raw'] != av['raw']:
                    out.append(f'{db}.{t}[{d}]：建表语句文本不一致')
        if e_db[db]['indexes'] != a_db[db]['indexes']:
            e_i = {i['name'] for i in e_db[db]['indexes']}
            a_i = {i['name'] for i in a_db[db]['indexes']}
            for i in sorted(e_i - a_i):
                out.append(f'{db}：契约缺索引 {i}')
            for i in sorted(a_i - e_i):
                out.append(f'{db}：契约多索引 {i}')
    return out


# ── 不变量 ──────────────────────────────────────────────────────────────────

def check_invariants(data: dict) -> list[str]:
    out: list[str] = []
    for db, entry in data['databases'].items():
        tables = entry['tables']
        for tname, t in tables.items():
            for dialect, v in t['variants'].items():
                where = f'{db}.{tname}[{dialect}]'
                if not v['columns']:
                    out.append(f'SC-02 {where}：没有列')
                if '#' in dialect:
                    out.append(f'SC-03 {where}：同一方言下重复定义（脚本里有两份同方言建表）')
                has_pk = any(c['primary_key'] for c in v['columns']) or any(
                    c.upper().startswith('PRIMARY KEY') for c in v['constraints']
                )
                if v['without_rowid'] and not has_pk:
                    out.append(f'SC-01 {where}：WITHOUT ROWID 但无主键（SQLite 会拒绝建表）')
        for idx in entry['indexes']:
            t = tables.get(idx['table'])
            if t is None:
                out.append(f'SC-04 {db}.{idx["name"]}：索引指向不存在的表 {idx["table"]}')
                continue
            # 取该索引方言下（或任意方言）的列名集合
            cols: set[str] = set()
            for d, v in t['variants'].items():
                if d == idx['dialect'] or len(t['variants']) == 1:
                    cols |= {c['name'] for c in v['columns']}
            for c in idx['columns']:
                # 表达式索引（函数、括号）不判，只判裸标识符
                if c.isidentifier() and c not in cols:
                    out.append(f'SC-04 {db}.{idx["name"]}：索引列 {c} 不在表 {idx["table"]} 里')
    return out


# ── SC-05：SQLite 当真理 ────────────────────────────────────────────────────

def _pk_from_constraints(constraints: list[str]) -> list[str]:
    """从表级约束里取出主键列**按声明顺序**。

    `PRIMARY KEY (word, side, colloc)` 的三列在契约的 `columns` 里 `primary_key` 都是
    False（主键是表级的），所以只比对列上的标记会把这张表判成「无主键」。
    """
    for c in constraints:
        m = re.match(r'PRIMARY\s+KEY\s*\(([^)]*)\)', c.strip(), re.IGNORECASE)
        if m:
            return [x.strip().strip('"`[]') for x in m.group(1).split(',') if x.strip()]
    return []


def check_sqlite_oracle(data: dict) -> list[str]:
    """SC-05：`raw` 交给 SQLite 建表，逐列核对契约记的东西。

    对不上就是抽取器或契约有一方在说谎 —— 而且这个检查**不依赖抽取器**。
    只对 sqlite 方言做（PG 方言的 `raw` 里是 SERIAL，SQLite 建不出来，也不是我们建的库）。
    """
    out: list[str] = []
    for db, entry in data['databases'].items():
        # 每个库一个独立内存库：同名表（如 9 个库都有 meta）不能互相踩
        conn = sqlite3.connect(':memory:')
        try:
            for tname, t in sorted(entry['tables'].items()):
                v = t['variants'].get('sqlite')
                if v is None:
                    continue
                where = f'{db}.{tname}[sqlite]'
                ddl = f'CREATE TABLE {tname} ({v["raw"]})'
                if v['without_rowid']:
                    ddl += ' WITHOUT ROWID'
                try:
                    conn.execute(ddl)
                except sqlite3.Error as exc:
                    out.append(f'SC-05 {where}：raw 建不出表（{exc}）'
                               f'—— 抽出来的 DDL 不是可执行 SQL，说明解析已经坏了')
                    continue

                info = conn.execute(f'PRAGMA table_info({tname})').fetchall()
                conn.execute(f'DROP TABLE {tname}')
                # PRAGMA 行：(cid, name, type, notnull, dflt_value, pk序号)
                got_names = [r[1] for r in info]
                want_names = [c['name'] for c in v['columns']]
                if got_names != want_names:
                    out.append(f'SC-05 {where}：SQLite 建出 {len(got_names)} 列 {got_names}，'
                               f'契约记了 {len(want_names)} 列 {want_names}')
                    continue        # 列都对不上，后面的逐列比对没有意义

                pk_cols = [c['name'] for c in v['columns'] if c['primary_key']] \
                    or _pk_from_constraints(v['constraints'])
                got_pk = [r[1] for r in sorted(info, key=lambda r: (r[5] or 0)) if r[5]]
                if got_pk != pk_cols:
                    out.append(f'SC-05 {where}：主键 {got_pk} ≠ 契约 {pk_cols}')

                for r in info:
                    cid, name, ctype, notnull, dflt, _pk = r
                    col = v['columns'][cid]
                    if col['type'] != (ctype or '').upper():
                        out.append(f'SC-05 {where}.{name}：类型 {ctype!r} ≠ 契约 {col["type"]!r}')
                    if col['default'] != dflt:
                        out.append(f'SC-05 {where}.{name}：默认值 {dflt!r} ≠ 契约 {col["default"]!r}')
                    if col['not_null'] and not notnull:
                        out.append(f'SC-05 {where}.{name}：契约说 NOT NULL，SQLite 没这个约束')
                    if not col['not_null'] and notnull:
                        # WITHOUT ROWID 表的主键列在 SQLite 里**隐含** NOT NULL，
                        # 而 DDL 里确实没写。这一种不算矛盾，其余都算（契约漏记了 NOT NULL）。
                        implicit = v['without_rowid'] and name in pk_cols
                        if not implicit:
                            out.append(f'SC-05 {where}.{name}：SQLite 有 NOT NULL，契约没记')
        finally:
            conn.close()
    return out


# ── 抽取器自证：那段 DDL 必须解析对 ────────────────────────────────────────

_EXTRACTOR_PROBES = [
    # ① 行尾注释不许吞列（v2 的真实 bug）
    ("""SQL = '''
CREATE TABLE t (
    a TEXT NOT NULL,   -- 第一列，注释里有逗号，也有 'L' 这样的引号
    b INTEGER NOT NULL, -- 第二列（窗口内）
    PRIMARY KEY (a, b)
) WITHOUT ROWID;
'''
""", ['a', 'b'], ['PRIMARY KEY (a, b)']),
    # ② 隐式字符串拼接不许把 Python 引号漏进列名（word_zipf 的真实 bug）
    ("""conn.execute('CREATE TABLE t ('
             'a TEXT PRIMARY KEY, b REAL NOT NULL'
             ') WITHOUT ROWID')
""", ['a', 'b'], []),
]


def check_extractor(mod) -> list[str]:
    """直接喂源码字符串给抽取器，验证它解析出来的列名/约束是对的。

    这条**必须存在**：`diff_contract()` 是「抽取器 vs 抽取器」，抽取器退化时它看不见。
    """
    out: list[str] = []
    for i, (src, want_cols, want_cons) in enumerate(_EXTRACTOR_PROBES, 1):
        tables, _idx, _virt = mod.extract(src)
        t = tables.get('t')
        if t is None:
            out.append(f'自证失败：探针 {i} 没抽到表 t')
            continue
        variant = t['variants']['sqlite']
        got = [c['name'] for c in variant['columns']]
        if got != want_cols:
            out.append(f'自证失败：探针 {i} 列名 {got} ≠ 期望 {want_cols}')
        if variant['constraints'] != want_cons:
            out.append(f'自证失败：探针 {i} 约束 {variant["constraints"]} ≠ 期望 {want_cons}')
    return out


# ── 自证 ────────────────────────────────────────────────────────────────────

def selftest(expected: dict) -> tuple[list[str], int]:
    """造假违规，验证每条判据都会红。不会变红的判据等于不存在。

    返回 `(失败清单, 实际跑了的条数)`。条数是**数出来的**，不是手写的 ——
    手写「自证 11/11」在加了第 12 条探针之后就开始说谎，而没人会去看它。
    """
    fails: list[str] = []
    ran = 0

    def expect_drift(label: str, mutate) -> None:
        nonlocal ran
        ran += 1
        cand = copy.deepcopy(expected)
        mutate(cand)
        if not diff_contract(cand, expected):
            fails.append(f'自证失败：{label} 应判漂移，实际没红')

    def expect_violation(label: str, mutate) -> None:
        nonlocal ran
        ran += 1
        cand = copy.deepcopy(expected)
        mutate(cand)
        if not check_invariants(cand):
            fails.append(f'自证失败：{label} 应违反不变量，实际没红')

    def expect_oracle(label: str, mutate) -> None:
        """动的是**契约自己**（不是代码），SC-05 必须看出 raw 与 columns 对不上。"""
        nonlocal ran
        ran += 1
        cand = copy.deepcopy(expected)
        mutate(cand)
        if not check_sqlite_oracle(cand):
            fails.append(f'自证失败：{label} 应被 SC-05 判红，实际没红')

    first_db = sorted(expected['databases'])[0]
    first_t = sorted(expected['databases'][first_db]['tables'])[0]
    first_d = sorted(expected['databases'][first_db]['tables'][first_t]['variants'])[0]

    def _rename_col(d):
        v = d['databases'][first_db]['tables'][first_t]['variants'][first_d]
        v['columns'][0]['name'] += '_typo'
        v['raw'] += ' '

    def _drop_table(d):
        d['databases'][first_db]['tables'].pop(first_t)

    def _add_fk(d):
        v = d['databases'][first_db]['tables'][first_t]['variants'][first_d]
        v['constraints'].append('FOREIGN KEY (x) REFERENCES y(id)')
        v['raw'] += ' ,'

    def _no_pk(d):
        d['databases']['__probe__.db'] = {
            'builders': ['probe'], 'dialects': ['sqlite'], 'indexes': [], 'virtual_tables': [],
            'tables': {'t': {'variants': {'sqlite': {
                'raw': 'a TEXT', 'without_rowid': True,
                'columns': [{'name': 'a', 'type': 'TEXT', 'not_null': False,
                             'primary_key': False, 'unique': False, 'default': None}],
                'constraints': []}}}},
        }

    def _dup_variant(d):
        t = d['databases'][first_db]['tables'][first_t]
        t['variants']['sqlite#2'] = copy.deepcopy(t['variants'][first_d])

    def _bad_index(d):
        d['databases'][first_db]['indexes'].append(
            {'name': 'idx_probe', 'table': first_t, 'unique': False,
             'columns': ['__no_such_col__'], 'dialect': first_d})

    def _type_only(d):
        """只改 columns 的 type，不动 raw —— 正是「手改契约」的真实形状。"""
        v = d['databases'][first_db]['tables'][first_t]['variants'][first_d]
        v['columns'][0]['type'] = 'TEXT' if v['columns'][0]['type'] != 'TEXT' else 'REAL'

    # ── SC-05 的探针：得先找一张有逗号、有表级主键的表 ──
    oracle_at = None
    pk_at = None
    for db, entry in expected['databases'].items():
        for tname, t in entry['tables'].items():
            v = t['variants'].get('sqlite')
            if not v or len(v['columns']) < 2:
                continue
            if oracle_at is None and ',' in v['raw'] and 'TEXT' in v['raw'].upper():
                oracle_at = (db, tname)
            if pk_at is None and _pk_from_constraints(v['constraints']):
                pk_at = (db, tname)
            if oracle_at and pk_at:
                break

    def _oracle_variant(d, where):
        db, tname = where
        return d['databases'][db]['tables'][tname]['variants']['sqlite']

    def _raw_comment(d):
        """把行尾注释塞回 raw（v2 的 bug 形状）。

        注意：v2 那次的后果是**悄悄吞掉后面所有列**（因为 raw 当时还带换行，注释仍在
        行尾）；现在 raw 按构造是单行的，同样的注释会直接把语句截断成语法错误。
        两种都是红，但**红的理由不同** —— 自证只能证「能发现」，不能证「错法一模一样」。
        """
        v = _oracle_variant(d, oracle_at)
        v['raw'] = v['raw'].replace(',', ', -- 注释', 1)

    def _raw_type(d):
        v = _oracle_variant(d, oracle_at)
        v['raw'] = re.sub(r'\bTEXT\b', 'BLOB', v['raw'], count=1, flags=re.IGNORECASE)

    def _raw_drop_pk(d):
        v = _oracle_variant(d, pk_at)
        v['raw'] = re.sub(r',?\s*PRIMARY\s+KEY\s*\([^)]*\)', '', v['raw'], count=1,
                          flags=re.IGNORECASE)

    def _pk_order(d):
        """契约侧把表级主键的列序倒过来 —— SQLite 仍能建表，但建出来的主键序不同。

        这条专门证 SC-05 的**主键序比对**分支：`PRIMARY KEY (a, b)` 与 `(b, a)`
        是两种不同的索引布局，光比「哪些列在主键里」会漏掉它。
        """
        v = _oracle_variant(d, pk_at)
        for i, c in enumerate(v['constraints']):
            m = re.match(r'(PRIMARY\s+KEY\s*\()([^)]*)(\).*)$', c, re.IGNORECASE | re.DOTALL)
            if m:
                cols = [x.strip() for x in m.group(2).split(',')][::-1]
                v['constraints'][i] = m.group(1) + ', '.join(cols) + m.group(3)
                return
        raise AssertionError('pk_at 那张表没有表级 PRIMARY KEY 约束')

    def _columns_add_ghost(d):
        """契约的 columns 里凭空多一列（raw 里没有）—— SQLite 建出来会少一列。"""
        v = _oracle_variant(d, oracle_at)
        ghost = dict(v['columns'][0])
        ghost['name'] = '__ghost__'
        v['columns'].append(ghost)

    expect_drift('列改名', _rename_col)
    expect_drift('只改列类型不改 raw（手改契约）', _type_only)
    expect_drift('删表', _drop_table)
    expect_drift('加外键', _add_fk)
    expect_violation('WITHOUT ROWID 无主键', _no_pk)
    expect_violation('同方言重复定义', _dup_variant)
    expect_violation('索引列不存在', _bad_index)
    if oracle_at:
        expect_oracle('raw 里塞回行尾注释（建不出表）', _raw_comment)
        expect_oracle('raw 只改类型', _raw_type)
        expect_oracle('columns 凭空多一列', _columns_add_ghost)
    else:
        fails.append('自证失败：找不到可用于 SC-05 探针的表（>=2 列且含逗号）')
    if pk_at:
        expect_oracle('raw 里删掉表级主键', _raw_drop_pk)
        expect_oracle('契约侧把主键列序倒过来', _pk_order)
    else:
        fails.append('自证失败：找不到带表级主键的表，SC-05 的主键分支无从自证')
    return fails, ran


# ── 主流程 ──────────────────────────────────────────────────────────────────

def main() -> int:
    make_console_safe()
    parser = argparse.ArgumentParser(description='schema 契约守卫')
    parser.add_argument('--selftest', action='store_true', help='自证：造假违规必须变红')
    args = parser.parse_args()

    if not os.path.isfile(CONTRACT):
        print(f'FAIL 契约不存在：{os.path.relpath(CONTRACT, ROOT)}')
        print('     先跑 python tools/extract_schema.py --apply')
        return 1

    mod = load_extractor()
    expected = mod.build()
    with open(CONTRACT, encoding='utf-8') as fh:
        actual = json.load(fh)

    drift = diff_contract(expected, actual)
    viol = check_invariants(expected)
    oracle = check_sqlite_oracle(expected)

    n_db = len(expected['databases'])
    n_tab = sum(len(e['tables']) for e in expected['databases'].values())
    n_var = sum(len(t['variants']) for e in expected['databases'].values() for t in e['tables'].values())
    print(f'schema 契约：{n_db} 库 / {n_tab} 表 / {n_var} 方言变体')

    if drift:
        print(f'\nFAIL 契约漂移 {len(drift)} 处（代码已改，contract 未重生成）：')
        for line in drift[:30]:
            print('  ' + line)
        if len(drift) > 30:
            print(f'  …另有 {len(drift) - 30} 处')
        print('\n修法：python tools/extract_schema.py --apply')
        print('若这个漂移不该发生，说明有人手改了 contract —— 那是另一个问题，别用 --apply 掩盖。')
        return 1

    if viol:
        print(f'\nFAIL 不变量违反 {len(viol)} 条：')
        for line in viol:
            print('  ' + line)
        return 2

    if oracle:
        print(f'\nFAIL SC-05（SQLite 建表结果与契约不符）{len(oracle)} 条：')
        for line in oracle[:30]:
            print('  ' + line)
        if len(oracle) > 30:
            print(f'  …另有 {len(oracle) - 30} 条')
        print('\n这一组红意味着**抽取器解析错了**，不是契约过期：重跑 --apply 也改不好。')
        return 2

    print('OK 契约与代码逐字一致；不变量 SC-01..SC-04 全通过')
    n_sqlite = sum(1 for e in expected['databases'].values()
                   for t in e['tables'].values() if 'sqlite' in t['variants'])
    print(f'OK SC-05：{n_sqlite} 张 sqlite 表的 raw 在 sqlite3 里建表成功，'
          'PRAGMA table_info 与契约逐列一致')

    if args.selftest:
        fails, ran = selftest(expected)
        fails = fails + check_extractor(mod)
        if fails:
            print(f'\nFAIL 自证 {len(fails)} 条：')
            for line in fails:
                print('  ' + line)
            return 3
        print(f'OK 自证 {ran}/{ran}（条数由探针自己数出，不是手写）：'
              '列改名 / 只改类型 / 删表 / 加外键 / 无主键 WITHOUT ROWID / 重复定义 / 坏索引 / '
              'raw 塞注释 / raw 改类型 / columns 多幽灵列 / raw 删主键 / 主键列序倒置 均变红；'
              '注释与隐式拼接两段探针解析正确')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
