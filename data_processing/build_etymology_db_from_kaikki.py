#!/usr/bin/env python3
"""
从 kaikki JSONL 提取词源数据库 etymology_db.jsonl（方案A）

输入: data/sources/wiktionary/kaikki.org-dictionary-English.jsonl
输出: data/sources/etymology_db.jsonl

输出格式对齐流水线 extract_from_etymology_db() 的读取结构:
{
  "word": <单词>,
  "pos": <词性>,
  "definition": <首个释义>,
  "etymology": {
    "etymology_text": <词源全文>,
    "origin_language": <直接来源语言>,
    "origin_forms": [<直接来源词形>],
    "language_chain": [<语言演变链>],
    "pie_root": <PIE 词根（若有）>,
    "pie_roots": [<PIE 词根列表>],
    "etymology_relations": [{"relation_type": "etymologically_related_to",
                              "related_word": <相关词>, "related_language": <语言>}]
  },
  "morphemes": [{"form": <词素>, "type": "root|prefix|suffix", "source_language": ""}],
  "cognates": [],
  "source": "kaikki"
}

提取逻辑:
- etymology_text  ← kaikki.etymology_text
- etymology_relations ← kaikki.etymology_links（[词形, 维基标题]，标题解析语言）
- morphemes       ← kaikki.etymology_templates.args（*-开头/含连字符的词素形态，
                    与 build_unified_index_v2.extract_from_kaikki 同一启发式）
- 同一单词多词性行合并，取首个含词源的条目

用法:
  python build_etymology_db_from_kaikki.py \
    --kaikki data/sources/wiktionary/kaikki.org-dictionary-English.jsonl \
    --output data/sources/etymology_db.jsonl
"""

import argparse
import json
import os
import re
import time
from collections import defaultdict

# 维基标题 → 语言 的解析
RECONSTRUCTION_RE = re.compile(r'^Reconstruction:([^/]+)/')
LINK_TITLE_RE = re.compile(r'^[^#]+#([^:]+):')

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
    # 语言名规整化（Middle_English → Middle English）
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
    """从 etymology_templates 的 args 提取词素形态

    启发式（与 build_unified_index_v2.extract_from_kaikki 第405行一致）：
    值以 * 开头或含 - 的视为词素形态
    """
    morphemes = []
    seen = set()
    for t in templates:
        if not isinstance(t, dict):
            continue
        args = t.get('args', {})
        for arg_val in args.values():
            if (isinstance(arg_val, str) and arg_val
                    and len(arg_val) < 50
                    and (arg_val.startswith('*') or '-' in arg_val)):
                form = arg_val.lower().strip()
                if form and form not in seen:
                    seen.add(form)
                    morphemes.append({
                        'form': form,
                        'type': classify_morpheme(form),
                        'source_language': '',
                    })
    return morphemes


def convert(kaikki_file, output_file):
    print(f"[输入] {kaikki_file}")
    print(f"[输出] {output_file}")
    print()

    start = time.time()
    stats = defaultdict(int)

    # 按 word 聚合（同词多词性合并，取首个含词源的条目）
    agg = {}

    with open(kaikki_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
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

                if word in agg and agg[word].get('_done'):
                    continue

                # 词源文本
                etymology_text = d.get('etymology_text', '')

                # 词源关系（etymology_links）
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

                # 直接来源：语言链中最近一层非 PIE 的祖先（links 顺序从古到今，取最后一个）
                origin_language = ''
                origin_forms = []
                for rel in reversed(etymology_relations):
                    if rel['related_language'] and rel['related_language'] != 'Proto-Indo-European':
                        origin_language = rel['related_language']
                        origin_forms = [rel['related_word']]
                        break

                # 词素（etymology_templates）
                morphemes = extract_morphemes_from_templates(
                    d.get('etymology_templates', []))

                # 首个释义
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
                }

                if word in agg:
                    # 已有条目：合并补充（如词性不同但都有词源，保留首个，补 relations/morphemes）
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
                else:
                    agg[word] = entry
                    stats['words'] += 1

                stats['relations'] += len(etymology_relations)
                stats['morphemes'] += len(morphemes)

                if line_num % 500000 == 0:
                    print(f"  已处理 {line_num:,} 行，词条 {stats['words']:,}")

            except Exception:
                stats['errors'] += 1
                continue

    # 写出
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        for word in sorted(agg.keys()):
            f.write(json.dumps(agg[word], ensure_ascii=False) + '\n')

    elapsed = time.time() - start
    print()
    print("=" * 60)
    print("[完成] etymology_db 提取完成")
    print(f"  输出文件: {output_file} ({os.path.getsize(output_file) / 1e6:.1f} MB)")
    print(f"  词条数: {stats['words']:,}")
    print(f"  词源关系数: {stats['relations']:,}")
    print(f"  词素关系数: {stats['morphemes']:,}")
    print(f"  无词源行(跳过): {stats['no_etymology']:,}")
    print(f"  错误行: {stats['errors']:,}")
    print(f"  耗时: {elapsed:.1f}秒")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description='从 kaikki JSONL 提取 etymology_db.jsonl')
    parser.add_argument('--kaikki', default='data/sources/wiktionary/kaikki.org-dictionary-English.jsonl')
    parser.add_argument('--output', default='data/sources/etymology_db.jsonl')
    args = parser.parse_args()
    convert(args.kaikki, args.output)


if __name__ == '__main__':
    main()
