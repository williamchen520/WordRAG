#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""D 盘重建契约守卫：把用户重申的两条铁律变成可复算的断言。

用户 2026-11-25 要求：
  1. 数据的建立遵循「各自独立建库，联邦索引」——每个源自己建自己的库，
     索引层只存引用，**不强行合成一个数据库**。
  2. 建库时不要忘掉规则 JSON（``rules/morpheme_variant_rules.json`` 与
     ``rules/unbreakable_words.json``）——它不是下载件，而是随代码入库的必带输入。

判据只从「事实」取，不抄第二份清单：
  ``architecture/schema.json``  = 9 个库 / 各自 builder / 表名（生成物）
  ``architecture/sources.json`` = ``rule_resources`` 声明（人写意图 + 指纹）
  ``architecture/sources.lock.json`` = 指纹锁（``--check`` 会一起校验）
  ``web_service/paths.py``      = 启动装配的资源根解析（真跑，不是字符串比对）

RC-01 独立建库：9 个库 path 两两不同；每库至少 1 个 builder；
                 builder 不跨库共享（一个 builder 只属于一个库）。
RC-02 联邦索引：``unified.db`` 独立成库、不与主库同 path；
                 它的表只落在引用/关系表集合里，且不含任何源库的专有原始表。
RC-03 规则 JSON：两份文件存在且可解析；字节/sha256 与清单、指纹锁三方一致；
                 实测 25 组 / 78 槽；启动装配的 ``resource_path`` 命中真文件；
                 词素标注的 ``--variant-rules`` 是必填；
                 ``morpheme_processing/`` 下无别的机器的绝对路径残留。

用法：
    venv\\Scripts\\python.exe tests\\check_rebuild_contract.py
    venv\\Scripts\\python.exe tests\\check_rebuild_contract.py --selftest
"""
import argparse
import copy
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))
try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:
    pass

SCHEMA = 'architecture/schema.json'
MANIFEST = 'architecture/sources.json'
LOCK = 'architecture/sources.lock.json'
RULE_FILES = (
    'rules/morpheme_variant_rules.json',
    'rules/unbreakable_words.json',
)
#: 联邦索引层允许出现的表（只存引用 / 分类槽 / 词级元数据，不复制源库原始行）
INDEX_TABLES = {'words', 'relations', 'relation_categories', 'word_sense_tags'}
#: 与 tests/check_morph_rules.py 的 EXPECT_GROUPS / EXPECT_SLOTS 同一口径
EXPECT_GROUPS, EXPECT_SLOTS = 25, 78


def _abs(rel):
    return os.path.join(ROOT, rel.replace('/', os.sep))


def _load(rel):
    with open(_abs(rel), 'r', encoding='utf-8') as fh:
        return json.load(fh)


def _bytes_sha(rel):
    p = _abs(rel)
    if not os.path.exists(p):
        return None, None
    with open(p, 'rb') as fh:
        b = fh.read()
    return len(b), hashlib.sha256(b).hexdigest()


def _rule_shape(rel):
    """现算规则集的组数 / 分类槽数，不读文件里写的 stats。"""
    obj = _load(rel)
    groups = slots = 0
    for cat in obj.get('categories', {}).values():
        for rule in (cat.get('rules') or {}).values():
            groups += 1
            slots += len(rule.get('variants') or {})
    return groups, slots


def gather():
    """把三份 JSON + 磁盘实测收成一个事实字典；check() 只读这个字典。"""
    schema = _load(SCHEMA)
    man = _load(MANIFEST)
    lock = _load(LOCK)
    dbs = schema.get('databases') or {}

    db_paths = {k: v.get('path') for k, v in dbs.items()}
    db_builders = {k: list(v.get('builders') or []) for k, v in dbs.items()}
    unified_tables = list((dbs.get('unified.db') or {}).get('tables') or [])
    source_raw_tables = set()
    for name, v in dbs.items():
        if name in ('unified.db', 'vocabulary.db'):
            continue
        for t in (v.get('tables') or {}):
            if t != 'meta':
                source_raw_tables.add(t)

    rules = {}
    for rel in RULE_FILES:
        n, sha = _bytes_sha(rel)
        try:
            groups, slots = _rule_shape(rel)
            parses = True
        except Exception:
            groups, slots, parses = 0, 0, False
        rules[rel] = {'bytes': n, 'sha256': sha, 'parses': parses,
                      'groups': groups, 'slots': slots}

    # 真跑启动装配用的资源根解析，而不是比对源码字符串
    try:
        import paths
        resource_hit = os.path.exists(paths.resource_path('rules', 'morpheme_variant_rules.json'))
    except Exception:
        resource_hit = False

    foreign = []
    mdir = _abs('morpheme_processing')
    for fn in sorted(os.listdir(mdir)):
        if not fn.endswith('.py'):
            continue
        with open(os.path.join(mdir, fn), 'r', encoding='utf-8', errors='replace') as fh:
            for i, line in enumerate(fh, 1):
                if '/home/user/' in line:
                    foreign.append('%s:%d' % (fn, i))

    annotator = ''
    try:
        with open(_abs('morpheme_processing/morpheme_annotator.py'), 'r', encoding='utf-8') as fh:
            annotator = fh.read()
    except Exception:
        pass

    return {
        'db_paths': db_paths,
        'db_builders': db_builders,
        'unified_tables': unified_tables,
        'source_raw_tables': source_raw_tables,
        'rules': rules,
        'manifest_rules': man.get('rule_resources') or [],
        'lock_files': lock.get('files') or {},
        'lock_note': lock.get('note') or '',
        'resource_hit': resource_hit,
        'foreign': foreign,
        'annotator_required': ('--variant-rules' in annotator and 'required=True' in annotator),
    }


def check(ctx):
    """返回失败消息列表；空列表 = 全绿。"""
    fail = []

    # ---- RC-01 各自独立建库 ------------------------------------------------
    paths = ctx['db_paths']
    if len(paths) < 9:
        fail.append('RC-01a 库数量 %d < 9：疑似被合成一个数据库' % len(paths))
    seen = {}
    for name, p in paths.items():
        if p in seen:
            fail.append('RC-01b %s 与 %s 共用 path %s' % (name, seen[p], p))
        seen[p] = name
        if not p:
            fail.append('RC-01c %s 没有 path' % name)
    for name, bs in ctx['db_builders'].items():
        if not bs:
            fail.append('RC-01d %s 没有 builder' % name)
    owner = {}
    for name, bs in ctx['db_builders'].items():
        for b in bs:
            if b in owner and owner[b] != name:
                fail.append('RC-01e builder %s 同时属于 %s 与 %s（跨库共享）'
                            % (b, owner[b], name))
            owner[b] = name

    # ---- RC-02 联邦索引：独立成库、只存引用 --------------------------------
    if 'unified.db' not in paths:
        fail.append('RC-02a 缺 unified.db 联邦索引库')
    else:
        if paths['unified.db'] == paths.get('vocabulary.db'):
            fail.append('RC-02b unified.db 与主库同 path：索引与数据被合成了')
        if not set(ctx['unified_tables']).issubset(INDEX_TABLES):
            fail.append('RC-02c unified.db 出现非引用表：%s'
                        % sorted(set(ctx['unified_tables']) - INDEX_TABLES))
        copied = set(ctx['unified_tables']) & ctx['source_raw_tables']
        if copied:
            fail.append('RC-02d unified.db 复制了源库原始表：%s' % sorted(copied))

    # ---- RC-03 规则 JSON 三方一致、必带、可加载 ----------------------------
    man_by_path = {r['path']: r for r in ctx['manifest_rules'] if 'path' in r}
    lock_by_path = {e.get('path'): (k, e) for k, e in ctx['lock_files'].items()}
    for rel in RULE_FILES:
        r = ctx['rules'].get(rel) or {}
        if not r.get('parses') or not r.get('bytes'):
            fail.append('RC-03a %s 不存在或不是合法 JSON' % rel)
            continue
        m = man_by_path.get(rel)
        if not m:
            fail.append('RC-03b 清单 rule_resources 漏了 %s' % rel)
        else:
            if m.get('bytes') != r['bytes'] or m.get('sha256') != r['sha256']:
                fail.append('RC-03c %s 与清单声明的 bytes/sha256 不一致' % rel)
        lk = lock_by_path.get(rel)
        if not lk:
            fail.append('RC-03d 指纹锁漏了 %s（--check 覆盖不到它）' % rel)
        elif (lk[1].get('bytes') != r['bytes'] or lk[1].get('sha256') != r['sha256']):
            fail.append('RC-03e %s 与指纹锁的 bytes/sha256 不一致' % rel)
    mr = man_by_path.get(RULE_FILES[0]) or {}
    g, s = ctx['rules'].get(RULE_FILES[0], {}).get('groups', 0), ctx['rules'].get(RULE_FILES[0], {}).get('slots', 0)
    if (g, s) != (EXPECT_GROUPS, EXPECT_SLOTS):
        fail.append('RC-03f 规则集实测 %d 组 / %d 槽，与 %d/%d 不符'
                    % (g, s, EXPECT_GROUPS, EXPECT_SLOTS))
    if mr.get('groups') != g or mr.get('slots') != s:
        fail.append('RC-03g 清单声明的组/槽数与实测不符')
    if not ctx['resource_hit']:
        fail.append('RC-03h 启动装配 resource_path 找不到 rules/morpheme_variant_rules.json')
    if ctx['foreign']:
        fail.append('RC-03i 词素处理里残留别的机器绝对路径：%s' % ', '.join(ctx['foreign']))
    if not ctx['annotator_required']:
        fail.append('RC-03j 词素标注的 --variant-rules 不再是必填，建库会静默漏掉规则表')
    return fail


def selftest():
    """逐个篡改事实副本，证明每条判据真的会红（不是空转）。"""
    base = gather()
    cases = []

    def case(name, mutate):
        cases.append((name, mutate))

    def dup_path(c):
        c['db_paths']['ecdict.db'] = c['db_paths']['polarity.db']

    def one_db(c):
        c['db_paths'] = {'merged.db': 'merged.db'}

    def shared_builder(c):
        c['db_builders']['polarity.db'].append(c['db_builders']['ecdict.db'][0])

    def raw_table_in_index(c):
        c['unified_tables'].append('pron')

    def index_dropped(c):
        c['db_paths'].pop('unified.db', None)

    def index_same_as_main(c):
        # 索引与主库同 path 必然同时触发 RC-01b（重复 path）与 RC-02b，任一变红即算命中
        c['db_paths']['unified.db'] = c['db_paths']['vocabulary.db']

    def rule_sha_drift(c):
        c['rules'][RULE_FILES[0]]['sha256'] = '0' * 64

    def lock_missing(c):
        c['lock_files'] = {k: v for k, v in c['lock_files'].items()
                           if v.get('path') not in RULE_FILES}

    def foreign_path(c):
        c['foreign'].append('morpheme_extractor.py:1')

    def resource_miss(c):
        c['resource_hit'] = False

    def annotator_optional(c):
        c['annotator_required'] = False

    def group_drift(c):
        c['rules'][RULE_FILES[0]]['groups'] = 24

    case('两个库共用 path', dup_path)
    case('合成一个数据库', one_db)
    case('builder 跨库共享', shared_builder)
    case('联邦索引塞进源库原始表', raw_table_in_index)
    case('联邦索引库被删掉', index_dropped)
    case('索引与主库同 path', index_same_as_main)
    case('规则文件 sha256 漂移', rule_sha_drift)
    case('指纹锁漏掉规则文件', lock_missing)
    case('残留外部绝对路径', foreign_path)
    case('启动装配找不到规则文件', resource_miss)
    case('--variant-rules 变可选', annotator_optional)
    case('规则组数漂移', group_drift)

    passed = 0
    for name, mutate in cases:
        c = copy.deepcopy(base)
        mutate(c)
        red = check(c)
        if red:
            passed += 1
            print('  HIT  %-28s -> %s' % (name, red[0][:60]))
        else:
            print('  MISS %-28s -> 守卫没红（假绿！）' % name)
    print('\n自证 %d/%d' % (passed, len(cases)))
    return 0 if passed == len(cases) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description='D 盘重建契约：独立建库 / 联邦索引 / 规则 JSON')
    ap.add_argument('--selftest', action='store_true', help='反向篡改，证明守卫会红')
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    fail = check(gather())
    print('=' * 72)
    print('重建契约守卫：RC-01 独立建库 / RC-02 联邦索引 / RC-03 规则 JSON')
    print('=' * 72)
    if fail:
        for f in fail:
            print('  x ' + f)
        print('\n%d 项不一致' % len(fail))
        return 1
    print('  9 个库各自独立、联邦索引只存引用、两份规则 JSON 三方一致且可加载')
    print('\n全部通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
