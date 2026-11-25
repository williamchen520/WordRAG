# -*- coding: utf-8 -*-
"""从建库脚本抽取 schema，产出 `architecture/schema.json`。

## 为什么要有这个脚本

8 个建库脚本里的 `CREATE TABLE` 目前是**散落的、靠人读的**。重构架构时
（拆查询层、改字段职责）没有任何东西能回答「我改的这个字段属于哪个库、
还有谁在用」。手抄一份 schema 文档更糟 —— 它第二天就和代码脱钩，而且
脱钩之后**不会报错**（这正是本项目踩过的第 N 次「文档式约束」）。

所以：schema 是**生成物**，不是手写物。改了建库脚本 → 重跑本脚本 →
`tests/check_schema_contract.py` 会把差异算出来。与 `spec_compile.py`
的「产物过期即红」同一套办法。

## 为什么必须按方言分开

`build_vocabulary_db_multi.py` 里有**两套**建表语句：SQLite 那套带
`FOREIGN KEY`，PostgreSQL 那套故意不带（注释：提高批量插入性能、
避免 ID 映射不一致），且主键是 `SERIAL` 而非 `INTEGER`。

这是**有意的方言差异**，不是笔误。把它当"同一张表的两种写法"合并，
契约就会永远报假警；而当"两张表"处理，又会丢掉"它们本是同一个逻辑表"。
所以本文件记成 `tables.<名>.variants.<方言>`，一表两形。

**重建时必须先选方言**：选 sqlite 得到带外键的库，选 postgresql 得到
不带的。这个选择会改变约束集，不能默认。

## 抽什么

  · 表名、列名、列类型、列级约束（NOT NULL / PRIMARY KEY / DEFAULT / UNIQUE）
  · 表级约束（PRIMARY KEY(...) / UNIQUE(...) / CHECK / FOREIGN KEY）
  · `WITHOUT ROWID`
  · 索引（`CREATE INDEX` / `CREATE UNIQUE INDEX`）
  · 虚拟表（`CREATE VIRTUAL TABLE ... USING fts5(...)`）

**不抽**：`INSERT`、`ALTER TABLE`、业务逻辑、注释里的解释。schema 只管形状。

## 两个真实踩过的坑（v3 修掉）

第一版是**正则扫源码文本**（`re.finditer('CREATE TABLE ...')` 直接跑在 `.py` 文件内容上），
有两处会静默产出错的契约 —— 而且守卫查不出来，因为守卫「重新抽一遍再比」用的是**同一个**
抽取器：**同错两次等于一致**（V11.x 之前那版 schema.json 里 `collocations` 表的列名就是
`['word', '--', '--', ...]`，一直是绿的）。

  1. **SQL 注释吃列**。`collocations` / `word_polarity` 的 DDL 里每列后面跟 `-- 中文说明`。
     `_norm()` 先把换行压成空格，注释就吞掉了本行后面**所有列**（8 列变 1 列）。
     现在：**先剥注释再压空格**，且剥的时候认引号（`'--'` 是字面量不是注释）。
  2. **Python 引号外泄**。DDL 用隐式字符串拼接写（`'CREATE TABLE x ('` 换行 `'a TEXT'`）时，
     正则从源码文本里截出来的是带 `'` 的片段 → `word_zipf` 第一列名字变成 `'`。
     现在：**用 AST 取字符串常量**（拼接在 AST 里已经合并成单个 str，引号不可能漏进来）。

代价：`raw` 字段不再保留注释（与「不抽注释」的定位一致），因此可以直接 `CREATE TABLE t (<raw>)`
执行 —— `check_schema_contract.py` 的 SC-05 就靠这一点拿 SQLite 自己当真理。

## 用法

    python tools/extract_schema.py            # 打印摘要，不写文件
    python tools/extract_schema.py --apply    # 写 architecture/schema.json
"""

from __future__ import annotations

import argparse
import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT, 'architecture', 'schema.json')

SOURCE_GLOB = os.path.join(ROOT, 'data_processing', 'build_*.py')

# 建表脚本不止 build_*。**表集合必须覆盖"真实库里有的表"，不是"叫 build 的脚本建的表"**：
#   · backfill_sense_tags.py 给主库补 `word_sense_tags`（义项级语域/主题标签），
#     它是 `query_graph._fetch_sense_tags` 唯一读的表（P2 起该函数住在 query_graph.py）——
#     漏了它，按契约重建出来的主库会让 tag_stats.available 永远 false，
#     而那是「静默降级」不是报错。
EXTRA_SOURCES = [os.path.join(ROOT, 'data_processing', 'backfill_*.py')]

# 文件名 → 库名。只在**推不出来**的时候用（推得出来的不许写进这张表，那会变成第二处真相）。
DB_NAME_OVERRIDES = {
    # 这个脚本没有 `<x>.db` 字面量，只有 `os.path.join(_ROOT,'data','unified_db','vocabulary.db')`
    # 里那个 `vocabulary.db` —— 按它归属会**并进遗留的 vocabulary.db**（另一张表、另一个库）。
    'backfill_sense_tags.py': 'unified.db',
}

# 库名 → 它在 `data/` 下的**真实相对路径**。
# 为什么需要：`unified.db` 这个键是从文件名推出来的（`build_unified_db.py` 里没有任何
# `.db` 字面量），而真实主库是 `data/unified_db/vocabulary.db`（`launcher.py:217`
# 与 `backfill_sense_tags.DEFAULT_DB` 两处独立指到它）。契约里不写清楚这件事，
# "按契约重建"就会在 `data/` 根上造一个没人读的 `unified.db`。
DB_PATH_OVERRIDES = {
    'unified.db': 'unified_db/vocabulary.db',
}

# 列类型白名单。SQLite 允许任意类型名，但本项目只用这几种（PG 侧多 SERIAL）。
TYPE_WHITELIST = {'TEXT', 'INTEGER', 'REAL', 'BLOB', 'NUMERIC', 'SERIAL', 'BIGSERIAL'}

TABLE_CONSTRAINT_KEYWORDS = ('PRIMARY', 'UNIQUE', 'CHECK', 'FOREIGN', 'CONSTRAINT')
COLUMN_CONSTRAINT_KEYWORDS = (
    'NOT', 'NULL', 'PRIMARY', 'DEFAULT', 'UNIQUE', 'CHECK',
    'REFERENCES', 'COLLATE', 'GENERATED',
)

DEFAULT_DIALECT = 'sqlite'


def make_console_safe() -> None:
    """Windows 控制台按 GBK 解码，输出中文会抛 UnicodeEncodeError。

    `web_service/console_io.py` 是唯一实现；这里只做兜底引用 —— 抽取器
    不应该因为导入业务包失败而跑不起来。
    """
    try:
        sys.path.insert(0, ROOT)
        from web_service.console_io import make_console_safe as _impl
        _impl()
    except Exception:
        try:
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass


def _split_top_level(body: str) -> list[str]:
    """按顶层逗号切分，忽略括号内的逗号（`PRIMARY KEY(a, b)` 要整体保留）。"""
    parts: list[str] = []
    depth = 0
    buf: list[str] = []
    for ch in body:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(''.join(buf))
            buf = []
            continue
        buf.append(ch)
    if ''.join(buf).strip():
        parts.append(''.join(buf))
    return [p.strip() for p in parts if p.strip()]


def _norm(text: str) -> str:
    """把任意缩进/换行压成单空格，让比较不受排版影响。"""
    return re.sub(r'\s+', ' ', text).strip()


def _dialect_marks(src: str) -> list[tuple[int, str]]:
    """找出源码里所有 `db_type == 'x'` 的位置，用来把建表语句归到方言分支。

    这不是语法分析，是**就近归属**：从建表语句的位置往回找最近的一个
    分支标记。本项目里分支都是 `if/elif self.db_type == '...'` 且一屏之内，
    够用；哪天写法变了，`check_schema_contract.py` 会因为方言归属变化而红，
    不会静默错。
    """
    marks = []
    for m in re.finditer(r"db_type\s*==\s*['\"](\w+)['\"]", src):
        marks.append((m.start(), m.group(1)))
    return marks


def _dialect_at(marks: list[tuple[int, str]], pos: int) -> str:
    best = DEFAULT_DIALECT
    for mpos, name in marks:
        if mpos < pos:
            best = name
        else:
            break
    return best


def strip_sql_comments(sql: str) -> str:
    """剥掉 SQL 注释（`--` 到行尾、`/* */`），**引号内的不动**。

    必须剥在 `_norm()` **之前**：`_norm()` 把换行压成空格，注释就再也找不到行尾，
    于是它会把本行后面的列一起吞掉 —— 这正是 v2 的真实 bug（见模块文档坑 1）。
    引号要认，因为 DDL 里会出现 `'--'` 这种字面量。
    """
    out: list[str] = []
    i, n = 0, len(sql)
    quote: str | None = None
    while i < n:
        ch = sql[i]
        if quote:
            out.append(ch)
            if ch == quote:
                # SQL 里的转义是连写两个引号（'' / ""），不是反斜杠
                if i + 1 < n and sql[i + 1] == quote:
                    out.append(sql[i + 1])
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == '-' and i + 1 < n and sql[i + 1] == '-':
            while i < n and sql[i] != '\n':
                i += 1
            continue
        if ch == '/' and i + 1 < n and sql[i + 1] == '*':
            i += 2
            while i + 1 < n and not (sql[i] == '*' and sql[i + 1] == '/'):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return ''.join(out)


def _line_starts(src: str) -> list[int]:
    """每行首字符的偏移，用来把 AST 的 (lineno, col_offset) 换算成绝对偏移。"""
    starts = [0]
    for i, ch in enumerate(src):
        if ch == '\n':
            starts.append(i + 1)
    return starts


def _sql_blocks(src: str) -> list[tuple[int, str]]:
    """从 AST 取出所有含 DDL 的**字符串常量**，按出现位置排序。

    为什么走 AST 而不是正则扫源码（见模块文档坑 2）：DDL 常用隐式拼接写
    （`'CREATE TABLE x ('` 换行 `'a TEXT'`），正则从源码文本里截到的是**带引号**的
    片段，`word_zipf` 的首列名曾因此变成 `'`。AST 里拼接已经合并成一个 str，
    引号不可能漏进来。
    """
    starts = _line_starts(src)
    tree = ast.parse(src)
    blocks: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
            if re.search(r'CREATE\s+(TABLE|VIRTUAL\s+TABLE|(UNIQUE\s+)?INDEX)', text, re.I):
                blocks.append((starts[node.lineno - 1] + node.col_offset, text))
    blocks.sort()
    return blocks


def _parse_column(part: str) -> dict | None:
    tokens = _norm(part).split(' ')
    if not tokens:
        return None
    name = tokens[0]
    rest = tokens[1:]
    ctype = ''
    if rest and rest[0].upper() not in COLUMN_CONSTRAINT_KEYWORDS:
        ctype = rest[0].upper()
        rest = rest[1:]
    upper = ' '.join(rest).upper()
    col = {
        'name': name,
        'type': ctype,
        'not_null': 'NOT NULL' in upper,
        'primary_key': 'PRIMARY KEY' in upper,
        'unique': re.search(r'\bUNIQUE\b', upper) is not None,
        'default': None,
    }
    m = re.search(r'\bDEFAULT\s+(\S+(?:\s+\S+)?)', ' '.join(rest), re.IGNORECASE)
    if m:
        col['default'] = m.group(1).strip()
    return col


def _parse_body(body: str) -> tuple[list[dict], list[str]]:
    columns: list[dict] = []
    constraints: list[str] = []
    for part in _split_top_level(body):
        first = _norm(part).split(' ')[0].upper()
        if first in TABLE_CONSTRAINT_KEYWORDS:
            constraints.append(_norm(part))
            continue
        col = _parse_column(part)
        if col:
            columns.append(col)
    return columns, constraints


def _match_paren(src: str, open_pos: int) -> int:
    """从 `(` 的位置起做括号配平，返回配对的 `)` 之后的位置。

    不能用正则非贪婪：列定义里会出现嵌套括号（`DEFAULT (datetime('now'))`），
    非贪婪会在第一个 `)` 处截断。
    """
    depth = 1
    i = open_pos + 1
    while i < len(src) and depth:
        if src[i] == '(':
            depth += 1
        elif src[i] == ')':
            depth -= 1
        i += 1
    return i


def extract(src: str) -> tuple[dict, list[dict], list[dict]]:
    """从一个建库脚本的源码里抽出（表, 索引, 虚拟表）。

    流程：AST 取 DDL 字符串 → 剥 SQL 注释 → 正则定位语句 → 括号配平取表体 → 解析列。
    `src` 仍是源码文本（方言标记 `db_type == '...'` 要按位置就近归属），
    但**DDL 本体一律来自 AST 的字符串值**，不再从源码文本里截。
    """
    marks = _dialect_marks(src)
    tables: dict[str, dict] = {}
    indexes: list[dict] = []
    virtual_tables: list[dict] = []

    for offset, block in _sql_blocks(src):
        sql = strip_sql_comments(block)

        for m in re.finditer(
            r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_]\w*)\s*\(',
            sql, re.IGNORECASE,
        ):
            name = m.group(1)
            end = _match_paren(sql, m.end() - 1)
            body = sql[m.end():end - 1]
            tail = sql[end:end + 80]
            columns, constraints = _parse_body(body)
            dialect = _dialect_at(marks, offset)
            variant = {
                'raw': _norm(body),
                'without_rowid': 'WITHOUT ROWID' in tail.upper(),
                'columns': columns,
                'constraints': constraints,
            }
            entry = tables.setdefault(name, {'variants': {}})
            # 同一方言下重复定义 → 记成第 2 份，让契约检查能看见
            key = dialect
            n = 2
            while key in entry['variants']:
                key = f'{dialect}#{n}'
                n += 1
            entry['variants'][key] = variant

        for m in re.finditer(
            r'CREATE\s+VIRTUAL\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_]\w*)\s+USING\s+(\w+)',
            sql, re.IGNORECASE,
        ):
            virtual_tables.append({'name': m.group(1), 'using': m.group(2),
                                   'dialect': _dialect_at(marks, offset)})

        for m in re.finditer(
            r'CREATE\s+(UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_]\w*)\s+ON\s+([A-Za-z_]\w*)\s*\(([^)]*)\)',
            sql, re.IGNORECASE,
        ):
            indexes.append({
                'name': m.group(2),
                'table': m.group(3),
                'unique': bool(m.group(1)),
                'columns': [c.strip() for c in m.group(4).split(',') if c.strip()],
                'dialect': _dialect_at(marks, offset),
            })

    return tables, indexes, virtual_tables


def _db_name_for(path: str, src: str) -> str:
    """这个建库脚本往哪个库写。

    顺序：显式覆盖表 → 源码里出现次数最多的 `xxx.db` 字面量 → 文件名推导。
    """
    base = os.path.basename(path)
    if base in DB_NAME_OVERRIDES:
        return DB_NAME_OVERRIDES[base]
    hits = re.findall(r"['\"]([a-z_]+\.db)['\"]", src)
    if hits:
        counts: dict[str, int] = {}
        for h in hits:
            counts[h] = counts.get(h, 0) + 1
        best = sorted(counts.items(), key=lambda kv: (-kv[1], len(kv[0]), kv[0]))
        return best[0][0]
    stem = os.path.splitext(os.path.basename(path))[0].replace('build_', '')
    if stem.endswith('_db_multi'):
        stem = stem[:-len('_db_multi')] + '_multi'
    elif stem.endswith('_db'):
        stem = stem[:-3]
    return stem + '.db'


def _all_sources() -> list[str]:
    paths = glob.glob(SOURCE_GLOB)
    for pattern in EXTRA_SOURCES:
        paths.extend(glob.glob(pattern))
    return sorted(set(paths))


def build() -> dict:
    dbs: dict[str, dict] = {}
    for path in _all_sources():
        with open(path, encoding='utf-8') as fh:
            src = fh.read()
        tables, indexes, virtual = extract(src)
        # 覆盖性自查：源码里出现 `CREATE TABLE` 的次数应当等于 AST 里找到的语句数。
        # 对不上只有两种可能 —— ①DDL 是**拼出来**的（`'CREATE TABLE ' + name`），
        # AST 取不到字符串常量，那张表就会从契约里消失；②只是文档/注释里提了一句。
        # 两种情况都必须让人看见：前者是漏抽，后者是噪音，靠这行字眼自己判断。
        n_text = len(re.findall(r'CREATE\s+TABLE', src, re.IGNORECASE))
        n_ast = sum(len(re.findall(r'CREATE\s+TABLE', b, re.IGNORECASE))
                    for _o, b in _sql_blocks(src))
        if n_text != n_ast:
            print(f'  ! {os.path.basename(path)}：源码里 CREATE TABLE {n_text} 处，'
                  f'AST 只取到 {n_ast} 处 —— 可能有拼出来的 DDL（漏抽）或注释里的举例',
                  file=sys.stderr)
        if not tables:
            continue
        db = _db_name_for(path, src)
        rel = os.path.relpath(path, ROOT).replace('\\', '/')
        entry = dbs.setdefault(db, {'builders': [], 'tables': {}, 'indexes': [], 'virtual_tables': []})
        entry['builders'].append(rel)
        for name in sorted(tables):
            entry['tables'].setdefault(name, {'variants': {}})
            entry['tables'][name]['variants'].update(tables[name]['variants'])
        entry['indexes'].extend(indexes)
        entry['virtual_tables'].extend(virtual)

    for entry in dbs.values():
        entry['builders'] = sorted(set(entry['builders']))
        entry['indexes'] = sorted(entry['indexes'], key=lambda x: (x['name'], x['dialect']))
        entry['virtual_tables'] = sorted(entry['virtual_tables'], key=lambda x: x['name'])
        for t in entry['tables'].values():
            t['variants'] = dict(sorted(t['variants'].items()))
        dialects = sorted({d for t in entry['tables'].values() for d in t['variants']})
        entry['dialects'] = dialects

    for db, entry in dbs.items():
        entry['path'] = DB_PATH_OVERRIDES.get(db, db)

    return {
        'schema_version': 2,
        'generated_by': 'tools/extract_schema.py',
        'source_glob': 'data_processing/build_*.py',
        'note': '本文件是生成物。改建库脚本后必须重跑 tools/extract_schema.py --apply，'
                '否则 tests/check_schema_contract.py 会判红。',
        'databases': dict(sorted(dbs.items())),
    }


def summarize(data: dict) -> str:
    lines = []
    nt = nc = 0
    for db, entry in data['databases'].items():
        tables = entry['tables']
        cols = sum(len(v['columns']) for t in tables.values() for v in t['variants'].values())
        nt += len(tables)
        nc += cols
        multi = [n for n, t in tables.items() if len(t['variants']) > 1]
        extra = f'  多方言表: {", ".join(sorted(multi))}' if multi else ''
        lines.append(
            f'  {db:<22} {len(tables):>2} 表 / {cols:>3} 列 / '
            f'{len(entry["indexes"])} 索引 / 方言 {",".join(entry["dialects"])}{extra}'
        )
    lines.append(f'  合计：{len(data["databases"])} 库 / {nt} 表 / {nc} 列（含各方言变体）')
    return '\n'.join(lines)


def main() -> int:
    make_console_safe()
    parser = argparse.ArgumentParser(description='抽取建库脚本的 schema')
    parser.add_argument('--apply', action='store_true', help='写入 architecture/schema.json')
    args = parser.parse_args()

    data = build()
    print('库结构摘要：')
    print(summarize(data))

    if args.apply:
        os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
        with open(OUT_PATH, 'w', encoding='utf-8', newline='\n') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write('\n')
        print(f'\n已写入 {os.path.relpath(OUT_PATH, ROOT)}')
    else:
        print('\n（干跑，未写文件；加 --apply 才落盘）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
