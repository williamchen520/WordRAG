# -*- coding: utf-8 -*-
"""造一套**只有几百行**的夹具词库，让接口能在没有 4.03 GB 真库的机器上真跑一遍。

## 为什么需要它

`docs/REFACTOR-WEBAPI-PLAN.md` 第四节 P1（状态收口）之前没有任何运行时安全网：
本机没有 `data/`，服务起不来，**32 个 handler 的行为一行都没被执行过**。
路由契约只能证「路由还在」，AST 指纹只能证「函数体没动」，
两者都证不了「换了全局变量之后这个 handler 还返回同样的东西」。

夹具库就是补这个洞的：表结构来自 `architecture/schema.json`（**契约就是建库脚本**），
种子数据手写但覆盖真实形状（多源释义合并、词素关系清洗、义项级语域、跨语言来源……）。

## 三条设计纪律

1. **表结构不手抄**。DDL 一律从契约的 `variant.raw` 拼出来，`--check` 会再比一遍
   `PRAGMA table_info` 与契约列 —— 契约错了这里就红，不会两处各写一份。
2. **种子必须能看见"空"**。每个接口的快照都要求命中非空业务数据（见
   `run_fixture_smoke.py` 的 `require`），所以这里的数据是**为了被判绿而存在**的：
   `bank` 有 3 个源、7 条关系、4 条搭配、1 条语域标签、1 条跨语言来源。
   哪天夹具变成空库，冒烟会红，而不是"全绿的空"。
3. **过期即红**。生成时把契约的 sha256 记进 `MANIFEST.fixture.json`；
   契约一改，`--check` 立刻报"夹具过期"。与 `tools/build_codegraph.py --check` 同一套办法。

## 不是真实数据

行数是几百，不是 238 万。**它只能证明"代码路径还能走通、返回结构没变"**，
不能证明"数字对不对" —— 那个要靠真库（`docs/REBUILD-DOWNLOAD.md` 那条线）。

## 用法

    python tests/make_fixture_db.py --out .tmp_fixture/data      # 生成
    python tests/make_fixture_db.py --out .tmp_fixture/data --check   # 校验未过期
    python tests/run_fixture_smoke.py --data .tmp_fixture/data         # 拿它跑接口

退出码：0 成功 / 1 夹具与契约不一致 / 2 种子写错（列名或非空列漏填）
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(ROOT, 'architecture', 'schema.json')
MANIFEST_NAME = 'MANIFEST.fixture.json'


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


# ============================================================================
# 种子数据
# ============================================================================
#
# 形状说明（都是**真实库里的形状**，不是编的）：
#   · `words` 一行 = 一个「词 + 词性 + 词源组」条目，同一个词多行（bank 有 13 行）；
#   · `definitions` / `examples` / `morphemes` / `cognates` / `sources` 都是 JSON 字符串；
#   · `word_sense_tags` 挂在**行**（word_id）的**第 j 条释义**（def_index）上，不是整词；
#   · 词素类关系（morphophonology / inflection）的 target 是 Wiktionary 模板原文，
#     要经过 `relation_label.display_label` 清洗 —— 所以故意塞一条 `-er<id:agentive>`。

WORDS = [
    dict(word='bank', source='kaikki', pos_list=['noun'],
         pronunciation=[{'ipa': '/bæŋk/', 'scheme': 'IPA'}],
         definitions=[{'pos': 'noun', 'text': 'an institution where people keep money'}],
         examples=['The bank opens at nine.'],
         etymology_text='From Middle English banke, from Middle French banque.',
         etymology_detail=json.dumps({'etymology_templates': [
             {'name': 'bor', 'args': {'1': 'frm', '2': 'banque'},
              'expansion': 'Borrowed from Middle French banque'},
             {'name': 'cog', 'args': {'1': 'de', '2': 'Bank'},
              'expansion': 'German Bank'},
         ]}, ensure_ascii=False),
         morphemes=[], cognates=[], line_num=11),
    dict(word='bank', source='wordnet', pos_list=['noun', 'verb'],
         pronunciation=[],
         definitions=[{'pos': 'noun', 'text': 'sloping land beside a body of water'},
                      {'pos': 'verb', 'text': 'tip sideways'}],
         examples=[],
         etymology_text='',
         etymology_detail=None,
         morphemes=[{'form': 'bank', 'type': 'free'}], cognates=[], line_num=12),
    dict(word='bank', source='etymology_db', pos_list=['noun'],
         pronunciation=[],
         definitions=[{'pos': 'noun', 'text': 'a financial institution'}],
         examples=[],
         etymology_text='',
         # V11.122：词源「涉及语言 + PIE 形式」条带（一档功能 ③）读的就是这一支的
         # language_chain / pie_roots。语言链故意写成**倒序**（English 开头）——
         # 守卫要验「保序不反转」，夹具得提供一条真的倒序样本。
         etymology_detail=json.dumps({'origin_language': 'Middle French',
                                      'origin_forms': ['banque'],
                                      'language_chain': ['English', 'Middle English',
                                                         'Old French', 'Proto-Germanic'],
                                      'pie_roots': ['*bʰeg-']}, ensure_ascii=False),
         morphemes=[], cognates=[], line_num=13),
    dict(word='big', source='kaikki', pos_list=['adj'],
         pronunciation=[{'ipa': '/bɪɡ/', 'scheme': 'IPA'}],
         definitions=[{'pos': 'adj', 'text': 'of great size'}],
         examples=['A big dog barked.'],
         etymology_text='From Middle English bigge.',
         etymology_detail=None,
         morphemes=[{'form': 'big', 'type': 'free'}], cognates=[], line_num=21),
    # 词族成员必须在**主库里有行**：`_candidate_meta()` 从主库取音标/释义/义项数，
    # 取不到的词会被静默丢掉（不是报错）—— 夹具少了这两行，/api/word-family 就永远是 0 个成员。
    dict(word='banking', source='kaikki', pos_list=['noun'],
         pronunciation=[], definitions=[{'pos': 'noun', 'text': 'the business of a bank'}],
         examples=[], etymology_text='', etymology_detail=None,
         morphemes=[{'form': 'bank', 'type': 'free'}], cognates=[], line_num=31),
    dict(word='banker', source='kaikki', pos_list=['noun'],
         pronunciation=[], definitions=[{'pos': 'noun', 'text': 'one who owns or runs a bank'}],
         examples=[], etymology_text='', etymology_detail=None,
         morphemes=[{'form': 'bank', 'type': 'free'}], cognates=[], line_num=32),
    dict(word='big', source='wordnet', pos_list=['adj', 'adv'],
         pronunciation=[],
         definitions=[{'pos': 'adj', 'text': 'above average in size'},
                      {'pos': 'adv', 'text': 'in a boastful manner'}],
         examples=[], etymology_text='', etymology_detail=None,
         morphemes=[], cognates=[], line_num=22),
]

# (word, source, def_index, kind, tag, rank)
# ⚠️ 不写数字 word_id：自增 id 取决于插入顺序，写死就等于把"顺序"当成契约的一部分。
# 这里按 (word, source) 反查 id —— 种子改动不会再悄悄指向别的行。
SENSE_TAGS = [
    ('bank', 'kaikki', 0, 'register', 'informal', 1),
    ('bank', 'kaikki', 0, 'topic', 'finance', 1),
    ('bank', 'kaikki', 0, 'topic', 'business', 2),
    ('bank', 'wordnet', 1, 'register', 'slang', 1),
    ('bank', 'kaikki', 0, 'topic', 'unmapped-domain', 3),  # 收敛表外的主题 → topics_hidden
]

# (word, target, relation_type, sources, refs)
RELATIONS = [
    ('bank', 'deposit', 'derived', ['kaikki'], [{'line': 11, 'template': 'der'}],),
    ('bank', 'banker', 'derived', ['kaikki'], [{'line': 11, 'template': 'der'}],),
    ('bank', 'money', 'etymologically_related', ['etymology_db'], [{'line': 13}],),
    ('bank', 'shore', 'synonym', ['wordnet'], [{'synset': 'n.1000'}],),
    ('bank', '-er<id:agentive>', 'morphophonology', ['kaikki'], [{'line': 11}],),
    ('bank', 'banks', 'inflection', ['kaikki'], [{'line': 11}],),
    ('bank', '-', 'morphophonology', ['kaikki'], [{'line': 11}],),   # 占位符：必须被整条剔掉
    ('big', 'bigger', 'inflection', ['kaikki'], [{'line': 21}],),
    # V11.122：让 /api/word/<a>/path/<b> 有一条 2 跳路径 bank→deposit→account，
    # 冒烟要验「可达 + path 长度 + 边带 relation_type」这条非空路径。
    ('deposit', 'account', 'related', ['kaikki'], [{'line': 99}],),
]

# (relation_index_in_RELATIONS, source, category, sub_category, detail_category, extra)
RELATION_CATEGORIES = [
    (0, 'kaikki', '构词', '派生', '名转名', {'pos': 'noun'}),
    (1, 'kaikki', '构词', '派生', '名转动', {'pos': 'noun'}),
    (3, 'wordnet', '语义', '同义', '名词', {'pos': 'noun'}),
    (4, 'kaikki', '词素', '后缀', '施事', {'morpheme_type': 'suffix'}),
]

COLLOCATIONS = [
    ('bank', 'L', 'river', 120, 4.21, 'nn', 5000),
    ('bank', 'L', 'blood', 60, 3.87, 'nn', 3000),
    ('bank', 'R', 'account', 200, 5.13, 'nn', 8000),
    ('bank', 'R', 'loan', 90, 4.62, 'nn', 4000),
    ('bank', 'R', 'on', 30, 1.20, 'in', 9000),      # 虚词：走 function 分组
    # 搭配词**彼此之间**的共现：/cooccurrence 的边就靠这一行派生
    # （没有它，节点有 4 个而边恒为 0 —— 一种"看起来跑了其实没跑"的空）。
    # ⚠️ count 不能太小：边上的 PMI 是**查询时按两端语料频次重算**的
    #    （`brown_corpus.pmi(count, fa, fb, n_tok, window)`）。实测这条尺子下
    #    400 次 = 0.645 bit、800 次 = 1.645 bit、门槛 MIN_PMI = 1.0 ——
    #    写 400 时边会被静默丢掉（`dropped_low_pmi: 1`），节点照常显示。
    ('loan', 'L', 'account', 800, 1.65, 'nn', 8000),
]
TARGETS = [('bank', 1200, 'nn'), ('river', 5000, 'nn'), ('blood', 3000, 'nn'),
           ('account', 8000, 'nn'), ('loan', 4000, 'nn'), ('on', 9000, 'in')]

PRON = [
    ('bank', 1, 'B AE1 NG K', 4), ('big', 1, 'B IH1 G', 3),
    # V11.126：易混词的端到端夹具。`bank` 的三个邻居都是**单次编辑** ——
    # bunk 换元音、bang 少一个末尾辅音、rank 换首辅音 —— 所以它们落在 both 档
    # （形近且音近）。要测「形近但音不近」得另造词，这里不掺进来，免得
    # 一个用例同时依赖两条判据、失败时分不清是谁的问题。
    ('bunk', 1, 'B AH1 NG K', 4),
    ('bang', 1, 'B AE1 NG', 3),
    ('rank', 1, 'R AE1 NG K', 4),
    # 音完全相同、词形差两处（there/their）—— 形近判据**不**认它们（差 2 处），
    # 只能靠 phon 档捞。这一对是「phon 档存在的理由」的活样本，别删。
    ('there', 1, 'DH EH1 R', 3),
    ('their', 1, 'DH EH1 R', 3),
]

SCALES = [dict(id=1, source='sentiwordnet', name='size', pole=None, pole_in_chain=1,
               n_levels=4, n_forms=4)]
MEMBERS = [
    (1, 1, 0, 'sizeable', 'sizeable'),
    (1, 2, 0, 'big', 'big'),
    (1, 3, 0, 'large', 'large'),
    (1, 4, 0, 'huge', 'huge'),
]

ECDICT_ENTRIES = [
    dict(word='bank', phonetic="bæŋk", translation='n. 银行；岸', definition='a financial institution',
         bnc_rank=1500, frq_rank=1600, collins=4, oxford=1, tag='cet4 cet6 ky'),
    dict(word='big', phonetic='bɪɡ', translation='adj. 大的', definition='of great size',
         bnc_rank=300, frq_rank=320, collins=5, oxford=1, tag='cet4'),
]
INFLECTIONS = [('bank', 'banks', 'plural'), ('big', 'bigger', 'comparative'),
               ('big', 'biggest', 'superlative')]

SYNSETS = [
    ('n', 1000, 14, 'n', 'a financial institution that accepts deposits'),
    ('n', 2000, 17, 'n', 'the shore of a river'),
]
SYNSET_WORDS = [
    ('n', 1000, 1, 'bank', 'bank', 0),
    ('n', 1000, 2, 'depository financial institution', 'depository_financial_institution', 1),
    ('n', 2000, 1, 'bank', 'bank', 0),
]
SENSES = [
    ('bank', 'n', 'n', 0, 1, 'bank', 1000, 'bank%1:14:00::', 10),
    ('bank', 'n', 'n', 0, 2, 'bank', 2000, 'bank%1:17:00::', 4),
]
ANTONYMS = [('n', 2000, 'bank', 'n', 3000, 'shore')]
SYNSET_EXAMPLES = [('n', 1000, 1, 'he cashed a check at the bank'),
                   # V11.124 ⑤：**含中心词也含搭配词**（bank + account）才算共现例句；
                   # 上面那条只含 bank，正是「严格过滤要拒掉」的反例，故意留着。
                   ('n', 1000, 2, 'he opened a bank account at the branch')]
SYNSET_DOMAINS = [('n', 1000, 'topic', 'finance'), ('n', 2000, 'topic', 'geography')]

WORD_POLARITY = [
    ('bank', 0.0, 6, 0, 0.0),
    ('account', 0.0, 8, 0, 0.0),
    ('loan', -0.25, 5, 2, 0.4),
    ('excellent', 0.75, 4, 3, 0.75),
]
OBJECTIVE_WORDS = [('bank',), ('account',)]

ZIPF = [('bank', 5.32, 'C'), ('big', 5.61, 'C'), ('account', 5.10, 'C'),
        ('river', 4.62, 'C'), ('loan', 4.41, 'C')]

SEEDS: dict[str, dict[str, list]] = {
    'unified.db': {
        'words': WORDS,
        'relations': [dict(word=w, target=t, relation_type=rt,
                           sources=json.dumps(s, ensure_ascii=False),
                           refs=json.dumps(r, ensure_ascii=False))
                      for w, t, rt, s, r in RELATIONS],
        'relation_categories': [],   # 依赖 relations 的自增 id，在 build 里补
        'word_sense_tags': [],       # 依赖 words 的自增 id，在 build 里补
    },
    'collocations.db': {
        'collocations': [dict(word=w, side=sd, colloc=c, count=n, pmi=p, pos=ps,
                              colloc_freq=f) for w, sd, c, n, p, ps, f in COLLOCATIONS],
        'targets': [dict(word=w, freq=f, pos=ps) for w, f, ps in TARGETS],
    },
    'cmudict.db': {
        'pron': [dict(word=w, variant=v, arpabet=a, phones=n) for w, v, a, n in PRON],
    },
    'degree_scale.db': {'scales': SCALES,
                        'members': [dict(scale_id=a, rank=b, variant_pos=c, form=d, form_key=e)
                                    for a, b, c, d, e in MEMBERS]},
    'ecdict.db': {
        'entries': ECDICT_ENTRIES,
        'inflections': [dict(lemma=a, form=b, kind=c) for a, b, c in INFLECTIONS],
    },
    'oewn.db': {
        'synset': [dict(pos=a, off=b, lex_filenum=c, ss_type=d, gloss=e)
                   for a, b, c, d, e in SYNSETS],
        'synset_word': [dict(pos=a, off=b, rank=c, word=d, raw=e, lex_id=f)
                        for a, b, c, d, e, f in SYNSET_WORDS],
        'sense': [dict(word=a, pos=b, ss_type=c, lex_id=d, sense_no=e, head=f, off=g,
                       sense_key=h, tag_cnt=i) for a, b, c, d, e, f, g, h, i in SENSES],
        'antonym': [dict(pos=a, off=b, word=c, t_pos=d, t_off=e, t_word=f)
                    for a, b, c, d, e, f in ANTONYMS],
        'synset_example': [dict(pos=a, off=b, idx=c, text=d)
                           for a, b, c, d in SYNSET_EXAMPLES],
        'synset_domain': [dict(pos=a, off=b, kind=c, label=d)
                          for a, b, c, d in SYNSET_DOMAINS],
    },
    'polarity.db': {
        'word_polarity': [dict(word=w, polarity=p, n_senses=ns, n_polar=np_, share=s)
                          for w, p, ns, np_, s in WORD_POLARITY],
        'objective_word': [dict(word=w) for (w,) in OBJECTIVE_WORDS],
    },
    'wordfreq.db': {
        'word_zipf': [dict(word=w, zipf=z, band=b) for w, z, b in ZIPF],
    },
}

# 每个库该有几行 —— 手写一遍，build 与 check 都拿它当"读数"，而不是从别处再猜一次
# 每个库的 meta 行。**这些键不是装饰**：查询层用它们当"库是否可用"的闸门 ——
# 缺 `corpus_tokens` / `share_min` / `lemmas` / `band_edges` 时接口会返回
# `meta-broken:…` 并降级成空结果（V11.33 之后一律不猜默认值）。
# 夹具要跑的是**成功路径**，所以键值照各 build_*.py 真实写入的名字与量级抄。
# ⚠️ 不写 `built_at`：那是时钟，会让 `--check` 每次都说"夹具被改过"。
META_ROWS = {
    'collocations.db': [
        dict(key='corpus', value='brown'),
        dict(key='corpora', value='brown.zip'),
        dict(key='corpus_tokens', value='1001000'),
        dict(key='window', value='4'),
        dict(key='min_count', value='2'),
        dict(key='min_target_freq', value='5'),
        dict(key='target_rule', value='any-target-pos-with-5-occurrences'),
    ],
    'cmudict.db': [
        dict(key='source', value='cmudict-0.7b'),
        dict(key='entries', value=str(len(PRON))),
    ],
    'degree_scale.db': [
        dict(key='source', value='sentiwordnet'),
        dict(key='n_scales', value=str(len(SCALES))),
        dict(key='n_forms', value=str(len(MEMBERS))),
        dict(key='upstream', value='sentiwordnet-3.0'),
        dict(key='rank_order', value='asc'),
    ],
    'ecdict.db': [
        dict(key='source', value='ecdict'),
        dict(key='rows', value=str(len(ECDICT_ENTRIES))),
    ],
    'oewn.db': [
        dict(key='source', value='oewn'),
        dict(key='version', value='2025'),
        dict(key='synsets', value=str(len(SYNSETS))),
        dict(key='synset_words', value=str(len(SYNSET_WORDS))),
        dict(key='lemmas', value=str(len(SYNSET_WORDS))),
        dict(key='senses', value=str(len(SENSES))),
    ],
    'polarity.db': [
        dict(key='source', value='sentiwordnet'),
        dict(key='rows', value=str(len(WORD_POLARITY))),
        dict(key='objective_words', value=str(len(OBJECTIVE_WORDS))),
        # 三个门槛：缺一个就 `meta-broken`，整个极性/语义韵能力关闭
        dict(key='share_min', value='0.25'),
        dict(key='prosody_min_tokens', value='10'),
        dict(key='prosody_min_share', value='0.15'),
    ],
    'wordfreq.db': [
        dict(key='source', value='wordfreq'),
        dict(key='rows', value=str(len(ZIPF))),
        # 档位阈值与中文标签必须成对：半套阈值比没有阈值更危险（zipf.bands 的原话）
        dict(key='band_edges', value='5,4,3,2,0'),
        dict(key='band_labels', value='very-common:极常见,common:常见,normal:一般,'
                                      'rare:少见,very-rare:罕见'),
    ],
}

# 不在契约里的库：word_family.db 由 `web_service/word_family.py --build` 从主库现算，
# `data_processing/` 里没有它的建库脚本，所以 DDL 只能写在这里（并标出来）。
EXTRA_DBS = {
    'word_family.db': {
        'ddl': [
            'CREATE TABLE family_stems (stem TEXT NOT NULL, word TEXT NOT NULL)',
            'CREATE TABLE word_freq (word TEXT PRIMARY KEY, freq INTEGER NOT NULL)',
            'CREATE INDEX idx_family_stem ON family_stems (stem)',
        ],
        'rows': {
            # 索引里**含自身**（stem → 自己那个词）：/api/word-family/<w>/roots
            # 就是从这张表反查"这个词由哪些词根构成"，只放派生词会得到空表。
            'family_stems': [dict(stem='bank', word='bank'),
                             dict(stem='bank', word='banking'),
                             dict(stem='bank', word='banker'),
                             dict(stem='big', word='big'),
                             dict(stem='big', word='bigger')],
            'word_freq': [dict(word='bank', freq=1200), dict(word='big', freq=2400),
                          dict(word='banker', freq=300)],
        },
        'note': 'word_family.py --build 的产物，非 data_processing 建库脚本',
    },
}


# ============================================================================
# 生成
# ============================================================================

def load_contract() -> dict:
    with open(CONTRACT, encoding='utf-8') as fh:
        return json.load(fh)


def contract_sha256() -> str:
    """契约内容的指纹（**CRLF 归一后**）。

    为什么不能直接哈希文件字节：仓库 `core.autocrlf=true`，同一份 schema.json
    在这台机器的工作区是 CRLF、在 HEAD 里是 LF、在别人的 clone 里又是 CRLF。
    按字节哈希会让「换行符状态」冒充「契约变了」—— 实测踩过：把几个文件
    转回 CRLF 之后，夹具立刻报「契约已变」，而契约一个字没改。
    所以先归一成 LF 再算，口径与 `sdd_audit` 的 C-02 一致。
    """
    with open(CONTRACT, 'rb') as fh:
        return hashlib.sha256(fh.read().replace(b'\r\n', b'\n')).hexdigest()


def _sqlite_variant(contract: dict, db: str, table: str) -> dict:
    variant = contract['databases'][db]['tables'][table]['variants'].get('sqlite')
    if variant is None:
        raise SystemExit(f'FAIL {db}.{table} 没有 sqlite 方言变体，夹具只建 sqlite 库')
    return variant


def _create_table(conn: sqlite3.Connection, db: str, table: str, variant: dict) -> None:
    ddl = f'CREATE TABLE {table} ({variant["raw"]})'
    if variant['without_rowid']:
        ddl += ' WITHOUT ROWID'
    conn.execute(ddl)


def _create_indexes(conn: sqlite3.Connection, entry: dict) -> None:
    for idx in entry['indexes']:
        if idx['dialect'] != 'sqlite':
            continue
        cols = ', '.join(idx['columns'])
        unique = 'UNIQUE ' if idx['unique'] else ''
        conn.execute(f'CREATE {unique}INDEX IF NOT EXISTS {idx["name"]} '
                     f'ON {idx["table"]} ({cols})')


def _insert(conn: sqlite3.Connection, db: str, table: str, variant: dict,
            rows: list[dict]) -> int:
    """按列名插入。列名不认识、或者非空列漏了值 —— 都当场报错，不靠 SQLite 兜。"""
    cols = {c['name']: c for c in variant['columns']}
    n = 0
    for row in rows:
        unknown = sorted(set(row) - set(cols))
        if unknown:
            raise SystemExit(f'FAIL {db}.{table} 种子里有契约没有的列：{unknown}'
                             f'（契约列：{sorted(cols)}）')
        missing = [name for name, c in cols.items()
                   if c['not_null'] and c['default'] is None and name not in row]
        if missing:
            raise SystemExit(f'FAIL {db}.{table} 种子漏了非空列：{missing}')
        keys = sorted(row)
        sql = 'INSERT INTO %s (%s) VALUES (%s)' % (
            table, ', '.join(keys), ', '.join('?' * len(keys)))
        conn.execute(sql, [row[k] for k in keys])
        n += 1
    return n


def _sense_tag_rows(conn: sqlite3.Connection) -> list[dict]:
    """word_sense_tags 要引用 words 的自增 id，只能建完再补。"""
    ids = {(r[0], r[1]): r[2] for r in
           conn.execute('SELECT word, source, id FROM words')}
    rows = []
    for word, source, def_index, kind, tag, rank in SENSE_TAGS:
        key = (word, source)
        if key not in ids:
            raise SystemExit(f'FAIL 种子 SENSE_TAGS 指向不存在的行 {key}'
                             f'（words 里有 {sorted(ids)}）')
        rows.append(dict(word_id=ids[key], def_index=def_index, kind=kind,
                         tag=tag, rank=rank))
    return rows


def _relative_category_rows(conn: sqlite3.Connection) -> list[dict]:
    """relation_categories 要用 relations 的自增 id，只能建完再补。"""
    ids = [r[0] for r in conn.execute('SELECT id FROM relations ORDER BY id')]
    rows = []
    for rel_index, source, cat, sub, detail, extra in RELATION_CATEGORIES:
        rows.append(dict(relation_id=ids[rel_index], source=source, category=cat,
                         sub_category=sub, detail_category=detail,
                         extra=json.dumps(extra, ensure_ascii=False)))
    return rows


def build(out_dir: str) -> dict:
    contract = load_contract()
    os.makedirs(out_dir, exist_ok=True)
    summary: dict[str, dict] = {}

    for db, entry in sorted(contract['databases'].items()):
        # 落盘位置**按契约记的 path**，不是按库名猜：主库是 unified_db/vocabulary.db
        # （`launcher.py:217` 只认这个路径），不是 data/ 根上的 unified.db。
        rel_path = entry.get('path', db)
        path = os.path.join(out_dir, *rel_path.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            os.remove(path)
        conn = sqlite3.connect(path)
        try:
            conn.execute('PRAGMA foreign_keys = OFF')   # 种子按逻辑顺序插，不靠外键顺序
            for table in sorted(entry['tables']):
                _create_table(conn, db, table, _sqlite_variant(contract, db, table))
            _create_indexes(conn, entry)

            seeds = dict(SEEDS.get(db, {}))
            counts = {}
            # relation_categories 要引用 relations 的自增 id，必须**等 relations 插完**再补，
            # 不能按表名字母序来（字母序里它排在 relations 前面）。
            deferred = {'relation_categories', 'word_sense_tags'}
            for table in sorted(set(seeds) - deferred):
                variant = _sqlite_variant(contract, db, table)
                rows = seeds[table]
                if table == 'words':
                    rows = [dict(r, pos_list=json.dumps(r.get('pos_list') or [], ensure_ascii=False),
                                 pronunciation=json.dumps(r.get('pronunciation') or [], ensure_ascii=False),
                                 definitions=json.dumps(r.get('definitions') or [], ensure_ascii=False),
                                 examples=json.dumps(r.get('examples') or [], ensure_ascii=False),
                                 morphemes=json.dumps(r.get('morphemes') or [], ensure_ascii=False),
                                 cognates=json.dumps(r.get('cognates') or [], ensure_ascii=False))
                            for r in rows]
                counts[table] = _insert(conn, db, table, variant, rows)

            if 'relation_categories' in seeds:
                variant = _sqlite_variant(contract, db, 'relation_categories')
                counts['relation_categories'] = _insert(
                    conn, db, 'relation_categories', variant, _relative_category_rows(conn))

            if 'word_sense_tags' in seeds:
                variant = _sqlite_variant(contract, db, 'word_sense_tags')
                counts['word_sense_tags'] = _insert(
                    conn, db, 'word_sense_tags', variant, _sense_tag_rows(conn))

            if db in META_ROWS:
                variant = _sqlite_variant(contract, db, 'meta')
                counts['meta'] = _insert(conn, db, 'meta', variant, META_ROWS[db])

            conn.commit()
            summary[db] = {'path': rel_path, 'rows': counts,
                           'tables': sorted(entry['tables'])}
        finally:
            conn.close()

    for db, spec in EXTRA_DBS.items():
        path = os.path.join(out_dir, db)
        if os.path.exists(path):
            os.remove(path)
        conn = sqlite3.connect(path)
        try:
            for ddl in spec['ddl']:
                conn.execute(ddl)
            counts = {}
            for table, rows in spec['rows'].items():
                keys = sorted(rows[0]) if rows else []
                for row in rows:
                    conn.execute('INSERT INTO %s (%s) VALUES (%s)'
                                 % (table, ', '.join(keys), ', '.join('?' * len(keys))),
                                 [row[k] for k in keys])
                counts[table] = len(rows)
            conn.commit()
            summary[db] = {'path': db, 'rows': counts, 'tables': sorted(spec['rows']),
                           'note': spec['note']}
        finally:
            conn.close()

    manifest = {
        'generated_by': 'tests/make_fixture_db.py',
        'contract': os.path.relpath(CONTRACT, ROOT).replace('\\', '/'),
        'contract_sha256': contract_sha256(),
        'note': ('夹具库：表结构来自 schema 契约，行数是几百不是几百万。'
                 '只用于跑通代码路径，不能用来验数字。契约一改，--check 就会说过期。'),
        'databases': summary,
    }
    with open(os.path.join(out_dir, MANIFEST_NAME), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write('\n')
    return manifest


# ============================================================================
# 校验
# ============================================================================

def _table_digest(conn: sqlite3.Connection, table: str, skip=()) -> str:
    """一张表的内容哈希（按全部列排序后序列化）。

    `skip` 用来排除**由时钟决定**的列（`created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP`）：
    它们在两次生成之间必然不同，算进去会让"内容一致"永远为假 —— 那是仪器噪声，
    不是夹具被改过。这条也是被实测逼出来的：第一版 verify 就是在这两列上红了两张表。
    """
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info({table})') if r[1] not in skip]
    order = ', '.join(cols)
    rows = conn.execute(f'SELECT {order} FROM {table} ORDER BY {order}').fetchall()
    payload = json.dumps([list(r) for r in rows], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _clock_columns(db: str, table: str) -> list[str]:
    """契约里默认值是 `CURRENT_TIMESTAMP` 的列 —— 由时钟决定，比对时必须排除。"""
    contract = load_contract()
    entry = contract['databases'].get(db)
    if not entry or table not in entry['tables']:
        return []
    variant = entry['tables'][table]['variants'].get('sqlite')
    if not variant:
        return []
    return [c['name'] for c in variant['columns']
            if (c['default'] or '').upper().startswith('CURRENT_TIMESTAMP')]


def verify(out_dir: str) -> list[str]:
    """夹具是否与契约、与种子三方一致。

    三项都要对：
      ① 契约没变（sha256 相符）—— 变了就该重新生成；
      ② 每个库的表列 = 契约列（PRAGMA 说的，不是我们记的）；
      ③ 每个库的内容与"重新生成一份到临时目录"逐表哈希相同 —— 防手改夹具。
    """
    out: list[str] = []
    manifest_path = os.path.join(out_dir, MANIFEST_NAME)
    if not os.path.isfile(manifest_path):
        return [f'没有 {MANIFEST_NAME}：{out_dir} 不是夹具目录（先跑 --out 生成）']
    with open(manifest_path, encoding='utf-8') as fh:
        manifest = json.load(fh)

    if manifest.get('contract_sha256') != contract_sha256():
        out.append('夹具过期：schema 契约已变（sha256 不符）→ 重跑 --out 重新生成')
        return out                      # 契约都变了，后面比表列没有意义

    contract = load_contract()
    for db, entry in sorted(contract['databases'].items()):
        rel_path = entry.get('path', db)
        path = os.path.join(out_dir, *rel_path.split('/'))
        if not os.path.isfile(path):
            out.append(f'{db}：夹具里没有这个库文件（应在 {rel_path}）')
            continue
        conn = sqlite3.connect(path)
        try:
            for table in sorted(entry['tables']):
                want = [c['name'] for c in _sqlite_variant(contract, db, table)['columns']]
                got = [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]
                if got != want:
                    out.append(f'{db}.{table}：夹具建出 {len(got)} 列 {got}，契约 {len(want)} 列 {want}')
        finally:
            conn.close()

    # 内容比对：重新生成到临时目录，逐表比哈希
    tmp = tempfile.mkdtemp(prefix='fixture_check_')
    try:
        build(tmp)
        for db in sorted(set(manifest['databases'])):
            rel_path = manifest['databases'][db].get('path', db)
            a = os.path.join(out_dir, *rel_path.split('/'))
            b = os.path.join(tmp, *rel_path.split('/'))
            if not (os.path.isfile(a) and os.path.isfile(b)):
                out.append(f'{db}：一侧缺文件，无法比内容')
                continue
            ca, cb = sqlite3.connect(a), sqlite3.connect(b)
            try:
                ta = sorted(r[0] for r in ca.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
                tb = sorted(r[0] for r in cb.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
                if ta != tb:
                    out.append(f'{db}：表集合不同 {ta} ≠ {tb}')
                    continue
                for table in ta:
                    skip = _clock_columns(db, table)
                    if _table_digest(ca, table, skip) != _table_digest(cb, table, skip):
                        out.append(f'{db}.{table}：内容与种子不一致（有人手改过夹具？）')
            finally:
                ca.close()
                cb.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def summarize(manifest: dict) -> str:
    lines = []
    total = 0
    for db, info in sorted(manifest['databases'].items()):
        n = sum(info['rows'].values())
        total += n
        detail = ', '.join(f'{t}={c}' for t, c in sorted(info['rows'].items()) if c)
        where = info.get('path', db)
        lines.append(f'  {db:<16} {n:>3} 行  {where:<26} {detail or "(无种子)"}')
    lines.append(f'  合计 {len(manifest["databases"])} 库 / {total} 行')
    return '\n'.join(lines)


def main() -> int:
    make_console_safe()
    parser = argparse.ArgumentParser(description='造夹具词库（表结构来自 schema 契约）')
    parser.add_argument('--out', required=True, help='夹具目录（如 .tmp_fixture/data）')
    parser.add_argument('--check', action='store_true',
                        help='只校验：契约没变、表列与契约一致、内容与种子一致')
    args = parser.parse_args()

    if args.check:
        problems = verify(args.out)
        if problems:
            print(f'FAIL 夹具校验 {len(problems)} 处：')
            for line in problems[:20]:
                print('  ' + line)
            if len(problems) > 20:
                print(f'  …另有 {len(problems) - 20} 处')
            return 1
        print(f'OK 夹具与契约一致：{os.path.relpath(args.out, ROOT)}')
        return 0

    manifest = build(args.out)
    print('夹具已生成：')
    print(summarize(manifest))
    print(f'\n目录：{os.path.relpath(args.out, ROOT)}')
    print('下一步：python tests/run_fixture_smoke.py --data %s' % os.path.relpath(args.out, ROOT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
