#!/usr/bin/env python3
"""
wiktextract Python API 运行器
把 Wiktionary 官方 XML dump 转成 Wiktextract 格式 JSONL（等效 kaikki.org 数据）。

输入: data/sources/wiktionary/enwiktionary-latest-pages-articles.xml.bz2
输出: data/sources/kaikki.org-dictionary-English.jsonl

用法（用 venv_rag 的 Python）:
  venv_rag/Scripts/python.exe data_processing/run_wiktextract.py
  # 或自定义路径
  venv_rag/Scripts/python.exe data_processing/run_wiktextract.py --input xxx.xml.bz2 --output xxx.jsonl

前置条件（均已就绪）:
- venv_rag 环境已安装 wiktextract（依赖 setuptools<81 的 pkg_resources）
- NLTK brown 语料已手动放到 ~/nltk_data/corpora/brown
- wiktextract/english_words.py 中的 nltk.download("brown") 已注释（本机网络拦截下载器）
"""

import argparse
import json
import os
import sys
import time


def main():
    parser = argparse.ArgumentParser(description='wiktextract Python API 运行器')
    parser.add_argument(
        '--input',
        default='data/sources/wiktionary/enwiktionary-latest-pages-articles.xml.bz2',
        help='Wiktionary XML dump 路径 (.xml.bz2)')
    parser.add_argument(
        '--output',
        default='data/sources/kaikki.org-dictionary-English.jsonl',
        help='输出 JSONL 路径')
    parser.add_argument('--languages', nargs='+',
                        default=['English', 'Translingual'],
                        help='捕获的语言（默认 English + Translingual，与 kaikki 一致）')
    args = parser.parse_args()

    # 延迟导入（import wiktextract 会加载 NLTK brown 词表，稍慢）
    from wikitextprocessor import Wtp
    from wiktextract import WiktionaryConfig, parse_wiktionary

    in_path = os.path.abspath(args.input)
    out_path = os.path.abspath(args.output)

    if not os.path.exists(in_path):
        print(f"[错误] 输入文件不存在: {in_path}")
        sys.exit(1)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    print(f"输入: {in_path} ({os.path.getsize(in_path) / 1e6:.0f} MB)")
    print(f"输出: {out_path}")
    print(f"语言: {args.languages}")
    print(flush=True)

    stats = {'count': 0, 'start': time.time(), 'last_log': time.time()}

    # 单句柄写入，重跑时覆盖旧输出（'w' 模式）
    out_f = open(out_path, 'w', encoding='utf-8')

    def word_cb(data):
        out_f.write(json.dumps(data, ensure_ascii=False) + '\n')
        stats['count'] += 1
        now = time.time()
        if now - stats['last_log'] >= 30:
            elapsed = now - stats['start']
            rate = stats['count'] / elapsed if elapsed > 0 else 0
            print(f"  已写出 {stats['count']:,} 个词条 "
                  f"({rate:.0f} 词/秒, 耗时 {elapsed / 60:.1f} 分钟)", flush=True)
            stats['last_log'] = now
            out_f.flush()

    config = WiktionaryConfig(
        capture_languages=args.languages,
        capture_translations=True,
        capture_pronunciation=True,
        capture_linkages=True,
        capture_compounds=True,
        capture_redirects=True,
        capture_examples=True,
        capture_etymologies=True,
        capture_inflections=True,
        verbose=False,
    )
    ctx = Wtp()
    ctx.quiet = True  # 抑制逐页调试输出

    print("开始解析（phase1 模板展开 → phase2 词条提取）...", flush=True)
    start = time.time()

    try:
        parse_wiktionary(ctx, in_path, config, word_cb)
    finally:
        out_f.close()

    elapsed = time.time() - start
    size_mb = os.path.getsize(out_path) / 1e6
    print()
    print("=" * 60)
    print("[完成] wiktextract 转换完成")
    print(f"  输出文件: {out_path}")
    print(f"  文件大小: {size_mb:.0f} MB")
    print(f"  词条数:   {stats['count']:,}")
    print(f"  总耗时:   {elapsed / 60:.1f} 分钟")
    print("=" * 60)


if __name__ == '__main__':
    main()
