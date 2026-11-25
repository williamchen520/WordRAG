#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 kaikki JSONL 提取词源数据库 etymology_db.jsonl（结构化保留版）

2026-11-25 按真实下载文件重写（见 docs/SOURCE-FORMAT-ANALYSIS.md）：

  · 真实路径是 `data/sources/kaikki.org-dictionary-English.jsonl`，
    旧版默认值多了 `wiktionary/` 一层子目录，文件根本不存在；
  · 真实 dump 是 **1,499,161 行嵌套 JSON**：一行里有 `senses[]`（含 glosses /
    examples / links / tags / translations …）、`forms[]`、`sounds[]`、`descendants[]`、
    `translations[]`、`synonyms[]`、`antonyms[]`、`head_templates[]`、
    `etymology_templates[]`、`etymology_links[]` 等。
    旧版只取首个 gloss 当 `definition`，其余结构**全丢**；
  · 本版保留兼容字段（`definition` / `etymology` / `morphemes` / `source`），
    同时新增 `structured`，把上述嵌套结构原样写入 JSONL，不压平、不截断。

输入：kaikki 英语 Wiktionary JSONL（UTF-8，每行一个 JSON 对象）
输出：`data/sources/etymology_db.jsonl`，每行一个词条

用法：
  python data_processing/build_etymology_db_from_kaikki.py --dry-run --limit 20000
  python data_processing/build_etymology_db_from_kaikki.py
"""

import argparse
import json
import os
import re
import sys
import time
from collections import defaultdict

# 模板参数清洗的唯一口径（与 build_unified_index_v2 共用，别在这里抄第二份）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from morph_text import clean_template_arg  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_KAIKKI = os.path.join(ROOT, 'data', 'sources',
                              'kaikki.org-dictionary-English.jsonl')
DEFAULT_OUTPUT = os.path.join(ROOT, 'data', 'sources', 'etymology_db.jsonl')

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# 维基标题 → 语言 的解析。
# ⚠️ 真实标题是 `dictio#Latin` / `dixionare#Middle_English`（**没有**冒号），
#    旧正则 `#([^:]+):` 要求冒号，实测前 30 万行丢 63.6% 的语言。
#    这里把冒号改成「可选」：有 `#Latin:gloss` 也吃，只有 `#Latin` 也吃。
RECONSTRUCTION_RE = re.compile(r'^Reconstruction:([^/]+)/')
LINK_TITLE_RE = re.compile(r'^[^#]+#([^:]+)(?::|$)')

LANGUAGE_NORMALIZE = {
    'proto-indo-european': 'Proto-Indo-European',
    'proto-germanic': 'Proto-Germanic',
    'proto-italic': 'Proto-Italic',
    'old english': 'Old English',
    'middle english': 'Middle English',
    'old french': 'Old French',
    'old norse': 'Old Norse',
    'latin': 'Latin',
    'greek': 'Greek',
    'ancient greek': 'Ancient Greek',
}

# 需要无损保留的嵌套字段（实测前 20,001 行的顶层键，按出现频次排序取主要者）
STRUCTURED_LIST_KEYS = (
    'senses', 'forms', 'sounds', 'head_templates', 'etymology_templates',
    'etymology_links', 'descendants', 'derived', 'related', 'translations',
    'synonyms', 'antonyms', 'hypernyms', 'hyponyms', 'coordinate_terms',
    'hyphenations', 'categories', 'wikipedia', 'abbreviations', 'meronyms',
    'holonyms', 'instances', 'troponyms', 'info_templates',
)
STRUCTURED_SCALAR_KEYS = (
    'lang', 'lang_code', 'pos', 'etymology_text', 'etymology_number', 'source',
)


def parse_language(title):
    """从维基链接标题解析语言名"""
    if not title:
        return ''
    m = RECONSTRUCTION_RE.match(title)
    if m:
        lang = m.group(1)
    else:
        m = LINK_TITLE_RE.match(title)
        if not m:
            return ''
        lang = m.group(1)
        lang = LANGUAGE_NORMALIZE.get(lang.lower(), lang)
    lang = lang.replace('_', ' ').strip()
    return LANGUAGE_NORMALIZE.get(lang.lower(), lang)


def classify_morpheme(form):
    """按形态判断词素类型（与 v2 索引的启发式一致）"""
    if form.endswith('-') and len(form) > 1:
        return 'prefix'
    if form.startswith('-') and len(form) > 1:
        return 'suffix'
    return 'root'


def extract_morphemes_from_templates(templates):
    """从 etymology_templates 的 args 提取词素形态（旧启发式，保持不变）"""
    morphemes = []
    seen = set()
    for t in templates:
        if not isinstance(t, dict):
            continue
        args = t.get('args', {})
        for arg_val in args.values():
            form = clean_template_arg(arg_val)
            if (form and len(form) < 50
                    and (form.startswith('*') or '-' in form)):
                form = form.lower()
                if form and form not in seen:
                    seen.add(form)
                    morphemes.append({
                        'form': form,
                        'type': classify_morpheme(form),
                        'source_language': '',
                    })
    return morphemes


def _json_key(x):
    """结构化列表去重用的稳定键（不改原对象）"""
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _merge_list(dst, src):
    if not src:
        return
    seen = {_json_key(x) for x in dst}
    for x in src:
        k = _json_key(x)
        if k not in seen:
            seen.add(k)
            dst.append(x)


def build_structured(d, etymology_text):
    """从一条 kaikki 记录里抽出无损结构（原样保留，不压平、不截断）。"""
    out = {}
    for k in STRUCTURED_SCALAR_KEYS:
        v = d.get(k, '')
        if k == 'etymology_text':
            v = etymology_text
        out[k] = v
    for k in STRUCTURED_LIST_KEYS:
        v = d.get(k)
        out[k] = v if isinstance(v, list) else []
    return out


def convert(kaikki_file, output_file, dry_run=False, limit=0):
    print('[输入] %s' % kaikki_file)
    print('[输出] %s%s' % (output_file, '（干跑，不写文件）' if dry_run else ''))
    if not os.path.exists(kaikki_file):
        raise SystemExit('找不到源文件：%s\n'
                         '应在 data/sources/kaikki.org-dictionary-English.jsonl' % kaikki_file)

    start = time.time()
    stats = defaultdict(int)
    agg = {}

    with open(kaikki_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            if limit and line_num > limit:
                stats['limited'] += 1
                break
            try:
                d = json.loads(line)
                word = d.get('word', '').lower().strip()
                if not word:
                    continue

                has_etymology = (d.get('etymology_text')
                                 or d.get('etymology_links')
                                 or d.get('etymology_templates'))
                if not has_etymology:
                    stats['no_etymology'] += 1
                    continue

                etymology_text = d.get('etymology_text', '')

                etymology_relations = []
                language_chain = []
                pie_roots = []
                seen_rel = set()
                for link in d.get('etymology_links', []):
                    if not (isinstance(link, (list, tuple)) and len(link) >= 2):
                        continue
                    related_word = link[0].lower().strip()
                    lang = parse_language(link[1])
                    if not related_word:
                        continue
                    key = (related_word, lang)
                    if key in seen_rel:
                        continue
                    seen_rel.add(key)
                    etymology_relations.append({
                        'relation_type': 'etymologically_related_to',
                        'related_word': related_word,
                        'related_language': lang,
                    })
                    if lang and lang not in language_chain:
                        language_chain.append(lang)
                    if lang == 'Proto-Indo-European' and related_word.startswith('*'):
                        if related_word not in pie_roots:
                            pie_roots.append(related_word)

                origin_language = ''
                origin_forms = []
                for rel in reversed(etymology_relations):
                    if rel['related_language'] and rel['related_language'] != 'Proto-Indo-European':
                        origin_language = rel['related_language']
                        origin_forms = [rel['related_word']]
                        break

                morphemes = extract_morphemes_from_templates(
                    d.get('etymology_templates', []))

                definition = ''
                for s in d.get('senses', []):
                    if isinstance(s, dict) and s.get('glosses'):
                        definition = s['glosses'][0]
                        break

                entry = {
                    'word': word,
                    'pos': d.get('pos', ''),
                    'definition': definition,
                    'etymology': {
                        'etymology_text': etymology_text,
                        'etymology_type': '',
                        'origin_language': origin_language,
                        'origin_forms': origin_forms,
                        'language_chain': language_chain,
                        'pie_root': pie_roots[0] if pie_roots else '',
                        'pie_roots': pie_roots,
                        'etymology_chain': [],
                        'etymology_relations': etymology_relations,
                    },
                    'morphemes': morphemes,
                    'cognates': [],
                    'source': 'kaikki',
                    # ↓ 无损结构：kaikki 原始嵌套字段，一行都不压平
                    'structured': build_structured(d, etymology_text),
                }

                if word in agg:
                    prev = agg[word]
                    prev_rel = {(r['related_word'], r['related_language'])
                                for r in prev['etymology']['etymology_relations']}
                    for rel in etymology_relations:
                        key = (rel['related_word'], rel['related_language'])
                        if key not in prev_rel:
                            prev_rel.add(key)
                            prev['etymology']['etymology_relations'].append(rel)
                    prev_forms = {m['form'] for m in prev['morphemes']}
                    for m in morphemes:
                        if m['form'] not in prev_forms:
                            prev['morphemes'].append(m)
                            prev_forms.add(m['form'])
                    # 同词多词性：把后续记录的义项/形态等结构合并进来，不丢
                    new_st = entry['structured']
                    old_st = prev['structured']
                    for k in STRUCTURED_LIST_KEYS:
                        _merge_list(old_st[k], new_st[k])
                    for k in STRUCTURED_SCALAR_KEYS:
                        if not old_st.get(k) and new_st.get(k):
                            old_st[k] = new_st[k]
                else:
                    agg[word] = entry
                    stats['words'] += 1

                stats['relations'] += len(etymology_relations)
                stats['morphemes'] += len(morphemes)
                stats['structured_records'] += 1

                if line_num % 500000 == 0:
                    print('  已处理 %s 行，词条 %s' % (
                        format(line_num, ','), format(stats['words'], ',')))

            except Exception:
                stats['errors'] += 1
                continue

    elapsed = time.time() - start
    print('\n' + '=' * 66)
    print('[完成] etymology_db 提取（%s）' % ('干跑' if dry_run else '写入'))
    print('  词条数            %s' % format(stats['words'], ','))
    print('  词源关系数        %s' % format(stats['relations'], ','))
    print('  词素关系数        %s' % format(stats['morphemes'], ','))
    print('  无词源行(跳过)    %s' % format(stats['no_etymology'], ','))
    print('  错误行            %s' % format(stats['errors'], ','))
    print('  行数上限截断      %s' % ('是（--limit %d）' % limit if limit else '否'))
    print('  耗时              %.1f 秒' % elapsed)
    print('=' * 66)

    if dry_run:
        return agg

    out_dir = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(out_dir, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        for word in sorted(agg.keys()):
            f.write(json.dumps(agg[word], ensure_ascii=False) + '\n')
    print('  输出文件 %s (%.1f MB)' % (
        output_file, os.path.getsize(output_file) / 1e6))
    return agg


def main():
    ap = argparse.ArgumentParser(
        description='从 kaikki JSONL 提取 etymology_db.jsonl（结构化保留版）')
    ap.add_argument('--kaikki', default=DEFAULT_KAIKKI,
                    help='kaikki JSONL（默认 data/sources/kaikki.org-dictionary-English.jsonl）')
    ap.add_argument('--output', default=DEFAULT_OUTPUT)
    ap.add_argument('--dry-run', action='store_true', help='只统计、不写文件')
    ap.add_argument('--limit', type=int, default=0, help='只读前 N 行（干跑用，0=全量）')
    a = ap.parse_args()
    convert(a.kaikki, a.output, dry_run=a.dry_run, limit=a.limit)


if __name__ == '__main__':
    main()


# ---------------------------------------------------------------------------
# 改写记录（2026-11-25）
#   1) 默认 --kaikki 去掉不存在的 `wiktionary/` 子目录
#   2) 新增 structured：原样保留 senses / forms / sounds / descendants /
#      translations / synonyms / antonyms / head_templates / etymology_templates /
#      etymology_links 等嵌套字段；同词多词性时按 JSON 稳定键去重合并
#   3) 新增 --dry-run / --limit，便于在 D 盘只跑通解析器
#   4) 兼容字段（definition / etymology / morphemes / source）保持不变，
#      下游 extract_from_etymology_db() 不需要改
# ---------------------------------------------------------------------------
