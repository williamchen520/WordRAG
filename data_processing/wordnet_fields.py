#!/usr/bin/env python3
"""WordNet 关系字段 ↔ 统一关系类型 —— **唯一权威映射**。

为什么单独一个文件
------------------
这张表原先在三个文件里各抄了一份，而其中两份（`integrate_wordnet.py`、
`build_unified_index_v2.py`）**只有 6 项**，漏掉了 11 个字段 —— 结果
`data/sources/wordnet/wordnet.jsonl` 里约 **30 万条**关系一条都没进库。
「同一份清单出现在多个文件」的地方迟早漂移（铁律 1 / 12），所以提成唯一来源，
上下游一律引用，禁止再手抄。

谁引用它
--------
    生产者  convert_wordnet_to_jsonl.py    写 wordnet.jsonl 时决定写哪些字段
    消费者  build_unified_index_v2.py      全量建索引时 字段 → relation_type
    消费者  integrate_wordnet.py           旧的合并脚本（不在当前流水线内，一并纠正）
    消费者  backfill_wordnet_relations.py  增量回填（只补新增字段）

改这里 = 改全链路
-----------------
加字段时**必须同时**在 `RELATION_CATEGORIES` 里补分类槽，否则该类型的分类会落到
「语义关系 / 其他」，前端按大类分组时会被丢进「其他」。`RELATION_FIELDS`、
`FIELD_TO_RELATION_TYPE`、`RELATION_CATEGORIES` 三者的一致性由
`tests/check_wordnet_field_map.py` 守着（漂移即红）。
"""

# ---------------------------------------------------------------------------
# 1. wordnet.jsonl 里存放**关系**的字段（也是写进 jsonl 的顺序）
# ---------------------------------------------------------------------------
RELATION_FIELDS = (
    'synonyms', 'antonyms', 'hypernyms', 'hyponyms', 'holonyms', 'meronyms',
    'derived_words', 'entailments', 'causes', 'verb_groups', 'similar_to',
    'also_see', 'attribute', 'topic_domains', 'region_domains', 'usage_domains',
)

# ---------------------------------------------------------------------------
# 2. 字段 → 统一库里的 relation_type
#
#    前 6 项是**一直在用**的映射（不许改，改了会让既有 400 万行对不上）；
#    后 11 项是 V11.32 补上的（此前只在源文件里躺着）。
# ---------------------------------------------------------------------------
FIELD_TO_RELATION_TYPE = {
    # —— 既有（6）——
    'synonyms': 'synonym',
    'antonyms': 'antonym',
    'hypernyms': 'hypernym',
    'hyponyms': 'hyponym',
    'derived_words': 'derivation',
    'related_words': 'related',
    # —— V11.32 新增（11）——
    'holonyms': 'holonym',
    'meronyms': 'meronym',
    'entailments': 'entailment',
    'causes': 'cause',
    'verb_groups': 'verb_group',
    'similar_to': 'similar_to',
    'also_see': 'also_see',
    'attribute': 'attribute',
    'topic_domains': 'domain_topic',
    'region_domains': 'domain_region',
    'usage_domains': 'domain_usage',
}

# V11.32 补进来的字段（回填脚本只处理这些；判据取自上面这份映射本身，不另抄一份）
NEW_FIELDS = (
    'holonyms', 'meronyms', 'entailments', 'causes', 'verb_groups',
    'similar_to', 'also_see', 'attribute',
    'topic_domains', 'region_domains', 'usage_domains',
)

# ---------------------------------------------------------------------------
# 3. relation_type → 分类槽
#
#    这套分类槽与 `WordNetClassifier.classify_relation()` 原来的 9 项**逐字一致**
#    （前 9 项就是它原来的内容，一个字符都没动）；后 9 项是新加的。
#    注意数目对不上不是笔误：新增的是 **11 个字段**，但它们只映射到 **9 个新类型**
#    —— `holonyms`/`meronyms` 用的 `holonym`/`meronym` 分类行**早就写好了**，
#    只是从来没有数据源（见 docs/RELATION_ROADMAP.md §2）。
#    另有 `coordinate` 一项不属于 wordnet（它来自 kaikki 的 `coordinate_terms`），
#    保留在此是为了让 9 项原样不动、且 kaikki 侧将来也能复用同一张表。
#    词性（pos）由 classify() 在运行时补进 categories，不写在这里。
# ---------------------------------------------------------------------------
RELATION_CATEGORIES = {
    # —— 既有（9）——
    'synonym': {'category': '语义关系', 'sub_category': '同义关系', 'detail_category': '同义词'},
    'antonym': {'category': '语义关系', 'sub_category': '反义关系', 'detail_category': '反义词'},
    'hypernym': {'category': '语义关系', 'sub_category': '上下位关系', 'detail_category': '上位词（更泛的词）'},
    'hyponym': {'category': '语义关系', 'sub_category': '上下位关系', 'detail_category': '下位词（更具体的词）'},
    'meronym': {'category': '语义关系', 'sub_category': '部分整体关系', 'detail_category': '部分词（组成部分）'},
    'holonym': {'category': '语义关系', 'sub_category': '部分整体关系', 'detail_category': '整体词（包含整体）'},
    'coordinate': {'category': '语义关系', 'sub_category': '并列关系', 'detail_category': '并列词（同级词）'},
    'related': {'category': '语义关系', 'sub_category': '相关关系', 'detail_category': '相关词'},
    'derivation': {'category': '语义关系', 'sub_category': '派生关系', 'detail_category': '派生词'},
    # —— V11.32 新增（9 个类型 / 11 个字段）——
    'entailment': {'category': '语义关系', 'sub_category': '蕴涵关系', 'detail_category': '蕴涵词（做了 A 必然涉及 B）'},
    'cause': {'category': '语义关系', 'sub_category': '因果关系', 'detail_category': '致使词（因为 A 所以 B）'},
    'verb_group': {'category': '语义关系', 'sub_category': '动词组', 'detail_category': '同组动词'},
    'similar_to': {'category': '语义关系', 'sub_category': '相似关系', 'detail_category': '相似词'},
    'also_see': {'category': '语义关系', 'sub_category': '参见关系', 'detail_category': '参见词'},
    'attribute': {'category': '语义关系', 'sub_category': '属性关系', 'detail_category': '属性值'},
    'domain_topic': {'category': '语义关系', 'sub_category': '领域关系', 'detail_category': '主题域'},
    'domain_region': {'category': '语义关系', 'sub_category': '领域关系', 'detail_category': '地域域'},
    'domain_usage': {'category': '语义关系', 'sub_category': '领域关系', 'detail_category': '用法域'},
}

# 该类型没有分类槽时使用的兜底（与 build_unified_index_v2.py 原行为一致）
DEFAULT_CATEGORY = {'category': '语义关系', 'sub_category': '其他'}


def classify(relation_type, pos=''):
    """relation_type → 分类槽（可选附词性）。

    这是**唯一**的 WordNet 分类实现；`WordNetClassifier.classify_relation()`
    只是它的薄包装。返回的永远是**新的 dict**（调用方可以随便改，不会污染映射表）。
    """
    result = dict(RELATION_CATEGORIES.get(relation_type, DEFAULT_CATEGORY))
    if relation_type not in RELATION_CATEGORIES:
        # 与旧行为一致：未登记的类型把类型名本身当 detail_category
        result['detail_category'] = relation_type
    if pos:
        pos_map = {'n': '名词', 'v': '动词', 'a': '形容词', 'r': '副词', 's': '形容词（卫星）'}
        result['pos'] = pos_map.get(pos, pos)
    return result
