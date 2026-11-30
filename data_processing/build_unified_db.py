#!/usr/bin/env python3
"""
统一数据库构建器（分层联合检索架构 - 数据库存储）

把统一索引和元数据导入到 SQLite 数据库，提升查询性能。

数据库表：
1. words：单词元数据（从各个数据源提取）
2. relations：关系（从统一索引导入）
3. relation_categories：关系分类（按数据源分类槽）

用法:
  python3 morpheme/build_unified_db.py \
    --index-dir ./data/unified_index_v2/ \
    --kaikki ./data/sources/kaikki.org-dictionary-English.jsonl \
    --wordnet ./data/sources/wordnet.jsonl \
    --etymology-db ./data/sources/etymology_db.jsonl \
    --output ./data/unified_db/vocabulary.db
"""

import argparse
import json
import os
import sqlite3
import sys
import time
from collections import defaultdict


# UniMorph schema 首段 → 词性（用于 words.pos_list）
UNIMORPH_POS = {
    'N': 'noun', 'V': 'verb', 'ADJ': 'adj', 'ADV': 'adv',
    'PTCP': 'verb', 'PRO': 'pron', 'PRON': 'pron', 'DET': 'det',
    'NUM': 'num', 'PST': 'verb', 'NFIN': 'verb', 'CMP': 'adj', 'SUP': 'adj',
}


class UnifiedDBBuilder:
    """统一数据库构建器"""
    
    def __init__(self, db_path):
        # 先写 `<out>.tmp`，全部成功后再 os.replace —— 否则重复 --apply 会在
        # 旧库上继续 INSERT（CREATE TABLE IF NOT EXISTS + 无 DELETE），words/
        # relations 直接翻倍；中途失败还会留下一个永久半成品库。
        self.final_path = db_path
        self.db_path = db_path + '.tmp'
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        self.conn = None
        self.stats = defaultdict(int)

    def _record_error(self, kind, line_num, exc):
        """坏行统一报数：计数 + 首 5 条样例；不许静默 continue。"""
        key = 'errors_%s' % kind
        self.stats[key] += 1
        if self.stats[key] <= 5:
            print(f"    ⚠️  {kind} 第 {line_num} 行解析失败: {exc}")
    
    def create_tables(self):
        """创建数据库表"""
        print("  创建数据库表...")
        
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        self.conn = sqlite3.connect(self.db_path)
        cursor = self.conn.cursor()
        
        # 1. words 表：单词元数据
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT NOT NULL,
                source TEXT NOT NULL,
                pos_list TEXT,
                pronunciation TEXT,
                definitions TEXT,
                examples TEXT,
                etymology_text TEXT,
                etymology_detail TEXT,
                morphemes TEXT,
                cognates TEXT,
                line_num INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 2. relations 表：关系
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS relations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT NOT NULL,
                target TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                sources TEXT,
                refs TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 3. relation_categories 表：关系分类
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS relation_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                relation_id INTEGER NOT NULL,
                source TEXT NOT NULL,
                category TEXT,
                sub_category TEXT,
                detail_category TEXT,
                extra TEXT,
                FOREIGN KEY (relation_id) REFERENCES relations(id)
            )
        ''')
        
        self.conn.commit()
        print("    表创建完成")
    
    def create_indexes(self):
        """创建索引"""
        print("  创建索引...")
        cursor = self.conn.cursor()
        
        # words 表索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_words_word ON words(word)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_words_source ON words(source)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_words_word_source ON words(word, source)')
        
        # relations 表索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_word ON relations(word)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_target ON relations(target)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_type ON relations(relation_type)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_relations_word_type ON relations(word, relation_type)')
        
        # relation_categories 表索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_relation ON relation_categories(relation_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_source ON relation_categories(source)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_category ON relation_categories(category)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_sub ON relation_categories(sub_category)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_detail ON relation_categories(detail_category)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_categories_source_cat ON relation_categories(source, category, sub_category)')
        
        self.conn.commit()
        print("    索引创建完成")
    
    def import_words_from_kaikki(self, filepath):
        """从 kaikki 导入单词元数据"""
        print(f"  从 kaikki 导入单词元数据: {filepath}")
        cursor = self.conn.cursor()
        
        count = 0
        batch = []
        
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    pos = r.get('pos', '')
                    pos_list = json.dumps([pos]) if pos else '[]'
                    
                    # 发音
                    pronunciation = []
                    sounds = r.get('sounds', [])
                    for s in sounds:
                        if isinstance(s, dict) and s.get('ipa'):
                            pronunciation.append(s['ipa'])
                    
                    # 定义和例句
                    definitions = []
                    examples = []
                    senses = r.get('senses', [])
                    for sense in senses:
                        if isinstance(sense, dict):
                            glosses = sense.get('glosses', [])
                            for gloss in glosses:
                                if gloss:
                                    definitions.append({'pos': pos, 'text': gloss})
                            sense_examples = sense.get('examples', [])
                            for ex in sense_examples:
                                if isinstance(ex, dict) and ex.get('text'):
                                    examples.append(ex['text'])
                                elif isinstance(ex, str):
                                    examples.append(ex)
                    
                    # V11.135：kaikki 的 forms / derived 原来被塞进 morphemes / cognates 两列，
                    # 列名与语义不符（230 万行）。forms/derived 仍保留在 etymology_detail 里，
                    # 但 morphemes/cognates 只写语义真的对得上的值（kaikki 未提供 → 空）。
                    etymology_text = r.get('etymology_text', '') or ''
                    etymology_detail = json.dumps({
                        'etymology_templates': r.get('etymology_templates', []),
                        'head_templates': r.get('head_templates', []),
                        'forms': r.get('forms', []),
                        'derived': r.get('derived', []),
                    })
                    
                    batch.append((
                        word, 'kaikki', pos_list, json.dumps(pronunciation),
                        json.dumps(definitions), json.dumps(examples),
                        etymology_text, etymology_detail,
                        json.dumps([]), json.dumps([]),
                        line_num
                    ))
                    
                    count += 1
                    
                    if len(batch) >= 10000:
                        cursor.executemany('''
                            INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                                etymology_text, etymology_detail, morphemes, cognates, line_num)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', batch)
                        self.conn.commit()
                        batch = []
                        
                        if count % 100000 == 0:
                            print(f"    已导入 {count:,} 个单词")
                            
                except Exception as e:
                    self._record_error('line', line_num, e)
                    continue
        
        if batch:
            cursor.executemany('''
                INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                    etymology_text, etymology_detail, morphemes, cognates, line_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', batch)
            self.conn.commit()
        
        print(f"    完成，共导入 {count:,} 个单词")
        self.stats['kaikki_words'] = count
    
    def import_words_from_wordnet(self, filepath):
        """从 WordNet 导入单词元数据"""
        print(f"  从 WordNet 导入单词元数据: {filepath}")
        cursor = self.conn.cursor()
        
        count = 0
        batch = []
        
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    pos = r.get('pos', '')
                    pos_list = json.dumps([pos]) if pos else '[]'
                    
                    # 定义
                    definition = r.get('definition', '')
                    definitions = []
                    if definition:
                        defs = definition.split(' | ') if ' | ' in definition else [definition]
                        for d in defs:
                            definitions.append({'pos': pos, 'text': d.strip()})
                    
                    # 例句
                    examples = r.get('examples', [])
                    examples_text = []
                    for ex in examples:
                        if isinstance(ex, str):
                            examples_text.append(ex)
                        elif isinstance(ex, dict) and ex.get('text'):
                            examples_text.append(ex['text'])
                    
                    # 词源（WordNet 的 etymology 可能是 dict 或字符串）
                    etymology_raw = r.get('etymology', '')
                    if isinstance(etymology_raw, dict):
                        etymology_text = etymology_raw.get('text', '') or json.dumps(etymology_raw, ensure_ascii=False)
                        etymology_detail = json.dumps(etymology_raw, ensure_ascii=False)
                    elif isinstance(etymology_raw, str):
                        etymology_text = etymology_raw
                        etymology_detail = json.dumps({'morphemes': r.get('morphemes', [])})
                    else:
                        etymology_text = str(etymology_raw) if etymology_raw else ''
                        etymology_detail = json.dumps({'morphemes': r.get('morphemes', [])})
                    
                    batch.append((
                        word, 'wordnet', pos_list, '[]',
                        json.dumps(definitions), json.dumps(examples_text),
                        etymology_text, etymology_detail,
                        json.dumps(r.get('morphemes', [])), '[]',
                        line_num
                    ))
                    
                    count += 1
                    
                    if len(batch) >= 10000:
                        cursor.executemany('''
                            INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                                etymology_text, etymology_detail, morphemes, cognates, line_num)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', batch)
                        self.conn.commit()
                        batch = []
                        
                except Exception as e:
                    self._record_error('line', line_num, e)
                    continue
        
        if batch:
            cursor.executemany('''
                INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                    etymology_text, etymology_detail, morphemes, cognates, line_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', batch)
            self.conn.commit()
        
        print(f"    完成，共导入 {count:,} 个单词")
        self.stats['wordnet_words'] = count
    
    def import_words_from_etymology_db(self, filepath):
        """从 Etymology DB 导入单词元数据"""
        print(f"  从 Etymology DB 导入单词元数据: {filepath}")
        cursor = self.conn.cursor()
        
        count = 0
        batch = []
        
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    pos = r.get('pos', '')
                    pos_list = json.dumps([pos]) if pos else '[]'
                    
                    # 定义
                    definition = r.get('definition', '')
                    definitions = [{'pos': pos, 'text': definition}] if definition else []
                    
                    # 词源
                    etym = r.get('etymology', {})
                    etymology_text = etym.get('etymology_text', '')
                    etymology_detail = json.dumps({
                        'etymology_type': etym.get('etymology_type', ''),
                        'origin_language': etym.get('origin_language', ''),
                        'origin_forms': etym.get('origin_forms', []),
                        'language_chain': etym.get('language_chain', []),
                        'pie_root': etym.get('pie_root', ''),
                        'pie_roots': etym.get('pie_roots', []),
                        'etymology_chain': etym.get('etymology_chain', []),
                        'etymology_relations': etym.get('etymology_relations', []),
                    })
                    
                    # 词素和同源词
                    morphemes = r.get('morphemes', [])
                    cognates = r.get('cognates', [])
                    
                    batch.append((
                        word, 'etymology_db', pos_list, '[]',
                        json.dumps(definitions), '[]',
                        etymology_text, etymology_detail,
                        json.dumps(morphemes), json.dumps(cognates),
                        line_num
                    ))
                    
                    count += 1
                    
                    if len(batch) >= 10000:
                        cursor.executemany('''
                            INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                                etymology_text, etymology_detail, morphemes, cognates, line_num)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', batch)
                        self.conn.commit()
                        batch = []
                        
                        if count % 50000 == 0:
                            print(f"    已导入 {count:,} 个单词")
                            
                except Exception as e:
                    self._record_error('line', line_num, e)
                    continue
        
        if batch:
            cursor.executemany('''
                INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                    etymology_text, etymology_detail, morphemes, cognates, line_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', batch)
            self.conn.commit()
        
        print(f"    完成，共导入 {count:,} 个单词")
        self.stats['etymology_db_words'] = count
    
    def import_words_from_unimorph(self, filepath):
        """从 UniMorph 关系数据导入词级元数据（按词形聚合）
        
        输入（convert_unimorph_to_jsonl.py 产出）:
        {word, target, relation_type: 'inflection', tags: [...], unimorph_schema}
        
        UniMorph 只有屈折关系、没有释义，这里存：
        - pos_list：从 schema 首段推断的词性
        - etymology_detail：{'unimorph_schemas', 'lemmas', 'inflection_count'}
        """
        print(f"  从 UniMorph 导入单词元数据: {filepath}")
        cursor = self.conn.cursor()
        
        agg = defaultdict(lambda: {'pos': [], 'schemas': [], 'lemmas': [], 'count': 0, 'line': 0})
        
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    a = agg[word]
                    if not a['line']:
                        a['line'] = line_num
                    
                    schema = r.get('unimorph_schema', '') or ''
                    for s in schema.split('|'):
                        s = s.strip()
                        if not s:
                            continue
                        if s not in a['schemas'] and len(a['schemas']) < 10:
                            a['schemas'].append(s)
                        pos = UNIMORPH_POS.get(s.split(';')[0].strip().upper(), '')
                        if pos and pos not in a['pos']:
                            a['pos'].append(pos)
                    
                    lemma = r.get('target', '').lower().strip()
                    if lemma and lemma not in a['lemmas'] and len(a['lemmas']) < 10:
                        a['lemmas'].append(lemma)
                    
                    a['count'] += 1
                    
                except Exception as e:
                    self._record_error('line', line_num, e)
                    continue
        
        batch = []
        count = 0
        for word, a in agg.items():
            detail = json.dumps({
                'unimorph_schemas': a['schemas'],
                'lemmas': a['lemmas'],
                'inflection_count': a['count'],
            }, ensure_ascii=False)
            batch.append((
                word, 'unimorph', json.dumps(a['pos']), '[]',
                '[]', '[]', '', detail, '[]', '[]', a['line']
            ))
            count += 1
            
            if len(batch) >= 10000:
                cursor.executemany('''
                    INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                        etymology_text, etymology_detail, morphemes, cognates, line_num)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', batch)
                self.conn.commit()
                batch = []
                
                if count % 50000 == 0:
                    print(f"    已导入 {count:,} 个单词")
        
        if batch:
            cursor.executemany('''
                INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                    etymology_text, etymology_detail, morphemes, cognates, line_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', batch)
            self.conn.commit()
        
        print(f"    完成，共导入 {count:,} 个单词")
        self.stats['unimorph_words'] = count
    
    def import_words_from_morpholex(self, filepath):
        """从 MorphoLex 词素数据导入词级元数据
        
        输入（convert_morpholex_to_jsonl.py 产出）:
        {word, pos, nmorph, prs_signature, segmentation, morphemes: [{form, type}]}
        
        这里存：
        - pos_list：POS（转换脚本已映射为中英词性名）
        - morphemes：完整词素切分 [{form, type}]
        - etymology_detail：{'nmorph', 'prs_signature', 'segmentation'}
        """
        print(f"  从 MorphoLex 导入单词元数据: {filepath}")
        cursor = self.conn.cursor()
        
        batch = []
        count = 0
        
        with open(filepath, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    if not word:
                        continue
                    
                    pos = r.get('pos', '')
                    morphemes = r.get('morphemes', [])
                    detail = json.dumps({
                        'nmorph': r.get('nmorph'),
                        'prs_signature': r.get('prs_signature', ''),
                        'segmentation': r.get('segmentation', ''),
                    }, ensure_ascii=False)
                    
                    batch.append((
                        word, 'morpholex', json.dumps([pos]) if pos else '[]', '[]',
                        '[]', '[]', '', detail, json.dumps(morphemes, ensure_ascii=False), '[]',
                        line_num
                    ))
                    count += 1
                    
                    if len(batch) >= 10000:
                        cursor.executemany('''
                            INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                                etymology_text, etymology_detail, morphemes, cognates, line_num)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', batch)
                        self.conn.commit()
                        batch = []
                        
                        if count % 50000 == 0:
                            print(f"    已导入 {count:,} 个单词")
                            
                except Exception as e:
                    self._record_error('line', line_num, e)
                    continue
        
        if batch:
            cursor.executemany('''
                INSERT INTO words (word, source, pos_list, pronunciation, definitions, examples, 
                    etymology_text, etymology_detail, morphemes, cognates, line_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', batch)
            self.conn.commit()
        
        print(f"    完成，共导入 {count:,} 个单词")
        self.stats['morpholex_words'] = count
    
    def import_relations(self, index_dir):
        """从统一索引导入关系"""
        print(f"  从统一索引导入关系: {index_dir}")
        cursor = self.conn.cursor()
        
        relations_file = os.path.join(index_dir, 'unified_relations.jsonl')
        if not os.path.exists(relations_file):
            print(f"    ⚠️  关系文件不存在: {relations_file}")
            return
        
        count = 0
        batch = []
        
        with open(relations_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    target = r.get('target', '').lower().strip()
                    relation_type = r.get('relation_type', '')
                    
                    if not word or not target:
                        continue
                    
                    sources = r.get('sources', [])
                    sources_list = [s.get('source', '') for s in sources]
                    refs_list = [s.get('ref', {}) for s in sources]
                    
                    batch.append((
                        word, target, relation_type,
                        json.dumps(sources_list), json.dumps(refs_list)
                    ))
                    
                    count += 1
                    
                    if len(batch) >= 10000:
                        cursor.executemany('''
                            INSERT INTO relations (word, target, relation_type, sources, refs)
                            VALUES (?, ?, ?, ?, ?)
                        ''', batch)
                        self.conn.commit()
                        batch = []
                        
                        if count % 100000 == 0:
                            print(f"    已导入 {count:,} 条关系")
                            
                except Exception as e:
                    self._record_error('relation', 0, e)
                    continue
        
        if batch:
            cursor.executemany('''
                INSERT INTO relations (word, target, relation_type, sources, refs)
                VALUES (?, ?, ?, ?, ?)
            ''', batch)
            self.conn.commit()
        
        print(f"    完成，共导入 {count:,} 条关系")
        self.stats['relations'] = count
    
    def import_categories(self, index_dir):
        """从统一索引导入关系分类"""
        print(f"  从统一索引导入关系分类: {index_dir}")
        cursor = self.conn.cursor()
        
        relations_file = os.path.join(index_dir, 'unified_relations.jsonl')
        if not os.path.exists(relations_file):
            return
        
        # 先建立 word+target+relation_type -> id 的映射
        print("    构建关系 ID 映射...")
        cursor.execute('SELECT id, word, target, relation_type FROM relations')
        rel_map = {}
        for row in cursor.fetchall():
            key = (row[1], row[2], row[3])
            rel_map[key] = row[0]
        
        print(f"    映射完成，共 {len(rel_map):,} 条关系")
        
        count = 0
        batch = []
        
        with open(relations_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    r = json.loads(line)
                    word = r.get('word', '').lower().strip()
                    target = r.get('target', '').lower().strip()
                    relation_type = r.get('relation_type', '')
                    
                    key = (word, target, relation_type)
                    if key not in rel_map:
                        continue
                    
                    rel_id = rel_map[key]
                    
                    sources = r.get('sources', [])
                    for source_info in sources:
                        source = source_info.get('source', '')
                        categories = source_info.get('categories', {})
                        
                        if categories:
                            batch.append((
                                rel_id, source,
                                categories.get('category', ''),
                                categories.get('sub_category', ''),
                                categories.get('detail_category', ''),
                                json.dumps({k: v for k, v in categories.items() 
                                           if k not in ['category', 'sub_category', 'detail_category']})
                            ))
                            
                            count += 1
                    
                    if len(batch) >= 10000:
                        cursor.executemany('''
                            INSERT INTO relation_categories (relation_id, source, category, sub_category, detail_category, extra)
                            VALUES (?, ?, ?, ?, ?, ?)
                        ''', batch)
                        self.conn.commit()
                        batch = []
                        
                        if count % 100000 == 0:
                            print(f"    已导入 {count:,} 条分类")
                            
                except Exception as e:
                    self._record_error('category', 0, e)
                    continue
        
        if batch:
            cursor.executemany('''
                INSERT INTO relation_categories (relation_id, source, category, sub_category, detail_category, extra)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', batch)
            self.conn.commit()
        
        print(f"    完成，共导入 {count:,} 条分类")
        self.stats['categories'] = count
    
    def build(self, index_dir, kaikki_path, wordnet_path, etymology_db_path,
              unimorph_path=None, morpholex_path=None):
        """构建数据库"""
        start = time.time()
        
        print("=" * 70)
        print("🔧 统一数据库构建器")
        print("=" * 70)
        print(f"  数据库: {self.final_path}（先写 .tmp，成功后替换）")
        print(f"  索引目录: {index_dir}")
        print("=" * 70)
        
        # 创建表
        self.create_tables()
        
        # 导入单词元数据
        if kaikki_path:
            self.import_words_from_kaikki(kaikki_path)
        if wordnet_path:
            self.import_words_from_wordnet(wordnet_path)
        if etymology_db_path:
            self.import_words_from_etymology_db(etymology_db_path)
        if unimorph_path:
            self.import_words_from_unimorph(unimorph_path)
        if morpholex_path:
            self.import_words_from_morpholex(morpholex_path)
        
        # 导入关系
        self.import_relations(index_dir)
        
        # 导入分类
        self.import_categories(index_dir)
        
        # 创建索引
        self.create_indexes()
        
        elapsed = time.time() - start
        
        # 统计
        cursor = self.conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM words')
        word_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM relations')
        relation_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM relation_categories')
        category_count = cursor.fetchone()[0]
        
        print("\n" + "=" * 70)
        print("📊 数据库构建完成")
        print("=" * 70)
        print(f"  数据库文件: {self.final_path}")
        print(f"  单词数: {word_count:,}")
        print(f"  关系数: {relation_count:,}")
        print(f"  分类数: {category_count:,}")
        errors = {k: v for k, v in self.stats.items() if k.startswith('errors_')}
        if errors:
            print("  坏行统计: " + " / ".join('%s=%s' % (k[7:], v) for k, v in sorted(errors.items())))
        print(f"  总耗时: {elapsed:.1f}秒")
        print("=" * 70)

        self.conn.close()
        if os.path.abspath(self.db_path) != os.path.abspath(self.final_path):
            os.replace(self.db_path, self.final_path)


def main():
    parser = argparse.ArgumentParser(description='统一数据库构建器')
    parser.add_argument('--index-dir', required=True, help='统一索引目录')
    parser.add_argument('--kaikki', help='kaikki.org 数据文件')
    parser.add_argument('--wordnet', help='WordNet 数据文件')
    parser.add_argument('--etymology-db', help='Etymology DB 数据文件')
    parser.add_argument('--unimorph', help='UniMorph 关系数据文件（词级元数据，可选）')
    parser.add_argument('--morpholex', help='MorphoLex 词素数据文件（词级元数据，可选）')
    parser.add_argument('--output', required=True, help='输出数据库文件路径')
    
    args = parser.parse_args()
    
    builder = UnifiedDBBuilder(args.output)
    builder.build(args.index_dir, args.kaikki, args.wordnet, args.etymology_db,
                  args.unimorph, args.morpholex)


if __name__ == '__main__':
    main()
