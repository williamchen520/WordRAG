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

## 除了比对，还查四条硬约束

| 编号 | 约束 | 为什么它会红 |
|---|---|---|
| SC-01 | `WITHOUT ROWID` 的表必须有主键 | SQLite 硬要求，缺了建库当场报错 |
| SC-02 | 每张表至少一列 | 空表在 SQLite 里合法，但一定不是本意 |
| SC-03 | 同一方言下同一张表只许定义一次 | 出现 `#2` = 脚本里有两份同方言建表，二者必有一份是死的 |
| SC-04 | 索引引用的表/列必须存在 | 建索引不会因为表名写错而静默通过 |

## 用法

    python tests/check_schema_contract.py            # 比对 + 不变量
    python tests/check_schema_contract.py --selftest # 额外自证：造假违规必须变红

退出码：0 全通过 / 1 契约漂移 / 2 不变量违反 / 3 自证失败
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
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


# ── 自证 ────────────────────────────────────────────────────────────────────

def selftest(expected: dict) -> list[str]:
    """造假违规，验证每条判据都会红。不会变红的判据等于不存在。"""
    fails: list[str] = []

    def expect_drift(label: str, mutate) -> None:
        cand = copy.deepcopy(expected)
        mutate(cand)
        if not diff_contract(cand, expected):
            fails.append(f'自证失败：{label} 应判漂移，实际没红')

    def expect_violation(label: str, mutate) -> None:
        cand = copy.deepcopy(expected)
        mutate(cand)
        if not check_invariants(cand):
            fails.append(f'自证失败：{label} 应违反不变量，实际没红')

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

    expect_drift('列改名', _rename_col)
    expect_drift('只改列类型不改 raw（手改契约）', _type_only)
    expect_drift('删表', _drop_table)
    expect_drift('加外键', _add_fk)
    expect_violation('WITHOUT ROWID 无主键', _no_pk)
    expect_violation('同方言重复定义', _dup_variant)
    expect_violation('索引列不存在', _bad_index)
    return fails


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

    print('OK 契约与代码逐字一致；不变量 SC-01..SC-04 全通过')

    if args.selftest:
        fails = selftest(expected)
        if fails:
            print(f'\nFAIL 自证 {len(fails)} 条：')
            for line in fails:
                print('  ' + line)
            return 3
        print('OK 自证 7/7：列改名 / 只改类型不动 raw / 删表 / 加外键 / 无主键 WITHOUT ROWID / 重复定义 / 坏索引 均变红')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
