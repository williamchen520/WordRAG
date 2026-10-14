#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从标注结果中抽取 ambiguous 词素样本，供 AI 助手分析语义
============================================================
用法：
  python3 extract_ambiguous_samples.py \
    --input ./data/sources_annotated/wiktionary_v7.jsonl \
    --output ./ambiguous_samples.json \
    --count 100 \
    --source-dir ./data/sources/wiktionary.jsonl

生成的 JSON 文件可以直接发给 AI 助手分析。
"""

import json
import argparse
import random
from typing import List, Dict, Any


def load_word_etymology(source_path: str, words: set) -> Dict[str, str]:
    """从原始数据源中加载单词的词源文本"""
    etymology_map = {}
    try:
        with open(source_path, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    record = json.loads(line)
                    word = record.get('word', '')
                    if word in words:
                        etym = record.get('etymology', {})
                        if isinstance(etym, dict):
                            etym_text = etym.get('etymology_text', '')
                            templates = etym.get('etymology_templates', [])
                            template_info = []
                            for t in templates[:3]:
                                if isinstance(t, dict):
                                    template_info.append({
                                        'name': t.get('name', ''),
                                        'args': t.get('args', {})
                                    })
                            etymology_map[word] = {
                                'etymology_text': etym_text,
                                'templates': template_info
                            }
                except json.JSONDecodeError:
                    continue
    except FileNotFoundError:
        print(f"[警告] 原始数据源文件不存在: {source_path}")
    return etymology_map


def main():
    parser = argparse.ArgumentParser(description='从标注结果中抽取 ambiguous 词素样本')
    parser.add_argument('--input', required=True, help='标注后的 JSONL 文件')
    parser.add_argument('--output', default='./ambiguous_samples.json', help='输出样本文件')
    parser.add_argument('--count', type=int, default=100, help='抽取样本数量')
    parser.add_argument('--source-dir', default='', help='原始数据源 JSONL 文件（用于获取词源文本）')
    parser.add_argument('--seed', type=int, default=42, help='随机种子')
    args = parser.parse_args()

    random.seed(args.seed)

    print("=" * 70)
    print("🔍 抽取 ambiguous 词素样本")
    print("=" * 70)
    print(f"  输入文件: {args.input}")
    print(f"  输出文件: {args.output}")
    print(f"  样本数量: {args.count}")
    print()

    # 第1步：扫描所有标注，收集 ambiguous 词素
    print("📌 第1步：扫描标注文件，收集 ambiguous 词素...")
    all_ambiguous = []
    total_words = 0
    words_with_morphemes = 0

    with open(args.input, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                record = json.loads(line)
                total_words += 1
                morphemes = record.get('morphemes_annotated', [])
                if not morphemes:
                    continue
                words_with_morphemes += 1

                word = record.get('word', '')
                for m in morphemes:
                    if m.get('is_ambiguous', False) or m.get('confidence') == 'ambiguous':
                        all_ambiguous.append({
                            'word': word,
                            'morpheme_form': m.get('form', ''),
                            'morpheme_type': m.get('type', ''),
                            'standard_form': m.get('standard_form', ''),
                            'stem': m.get('stem', ''),
                            'meaning': m.get('meaning', ''),
                            'confidence': m.get('confidence', ''),
                            'rule_id': m.get('rule_id', ''),
                            'language': m.get('language', '')
                        })
            except json.JSONDecodeError:
                continue

    print(f"  总单词数: {total_words:,}")
    print(f"  有词素标注的单词: {words_with_morphemes:,}")
    print(f"  ambiguous 词素总数: {len(all_ambiguous):,}")
    print()

    # 第2步：随机抽样
    print(f"📌 第2步：随机抽取 {args.count} 个样本...")
    if len(all_ambiguous) <= args.count:
        samples = all_ambiguous
    else:
        samples = random.sample(all_ambiguous, args.count)

    # 收集需要查询词源文本的单词
    sample_words = set(s['word'] for s in samples)

    # 第3步：从原始数据源获取词源文本
    if args.source_dir:
        print(f"📌 第3步：从原始数据源获取词源文本...")
        etymology_map = load_word_etymology(args.source_dir, sample_words)
        print(f"  获取到 {len(etymology_map)} 个单词的词源文本")
    else:
        etymology_map = {}
        print("📌 第3步：跳过（未指定原始数据源）")

    # 第4步：组装样本
    print()
    print("📌 第4步：组装样本文件...")
    output_samples = []
    for i, s in enumerate(samples):
        word = s['word']
        etym_info = etymology_map.get(word, {})
        output_samples.append({
            'sample_id': i + 1,
            'word': word,
            'morpheme_form': s['morpheme_form'],
            'morpheme_type': s['morpheme_type'],
            'standard_form': s['standard_form'],
            'stem': s['stem'],
            'current_meaning': s['meaning'],
            'confidence': s['confidence'],
            'rule_id': s['rule_id'],
            'language': s['language'],
            'etymology_text': etym_info.get('etymology_text', ''),
            'etymology_templates': etym_info.get('templates', [])
        })

    # 第5步：保存
    output = {
        'metadata': {
            'source_file': args.input,
            'total_words': total_words,
            'words_with_morphemes': words_with_morphemes,
            'total_ambiguous_morphemes': len(all_ambiguous),
            'sample_count': len(output_samples),
            'random_seed': args.seed
        },
        'samples': output_samples,
        'instructions': '''
请分析每个 ambiguous 词素的语义，从以下选项中选择：
- not（否定）
- into（方向/进入）
- intensive（强调）
- together（共同）
- under（在下）
- against（反对）
- out（向外）
- apart（分离）
- down（向下）
- again（再/重新）
- to（朝向）
- of（所属）
- other（其他，请说明）

对每个样本，请输出：
1. 判定的语义标签
2. 一句话理由（基于词源文本和上下文）
3. 置信度（高/中/低）
'''
    }

    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    file_size = os.path.getsize(args.output)
    print(f"  样本数: {len(output_samples)}")
    print(f"  文件大小: {file_size / 1024:.1f} KB")
    print()
    print("=" * 70)
    print(f"✅ 样本已保存到: {args.output}")
    print("=" * 70)
    print()
    print("下一步：把这个文件发给 AI 助手，让它分析每个词素的语义。")


if __name__ == '__main__':
    import os
    main()
