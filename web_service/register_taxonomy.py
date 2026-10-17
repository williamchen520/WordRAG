#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语域 / 主题标签的唯一权威（RELATION_ROADMAP 第 4 项）

为什么要有这个文件
------------------
kaikki 源里 `senses[].tags` 有 **627 种**原始标签、`senses[].topics` 有 **721 种**，
其中真正的语域标签只有 **14 种**（实测，见 `tests/measure_register_gap.py`）。
这些原始串绝对不能直接暴露给用户：
  · `tags` 里 69.75% 是语法标签（`plural` / `form-of` / `uncountable`…），
    混进「语域」会把「复数」说成一种语域；
  · `topics` 是**层级累积**的（一个化学义项同时带 `organic-chemistry` /
    `chemistry` / `physical-sciences` / `sciences` / `natural-sciences` 五层），
    平均 3.65 个/义项 —— 全列出来等于把分类树拍成一排。

所以本文件是**唯一一份**收敛表（铁律 1）。后端、回填脚本、测量脚本、守卫
全部 import 这里；**前端不另写一份**，标签文字由 API 下发（铁律 12）。

语域：14 个原始标签 → 14 个 code + 中文标签 + 6 个组
----------------------------------------------------
组只用于配色与排序，展示用**精确标签**（`俚语` 比 `口语` 准确）。

⚠️ 故意**不纳入**的标签（`derogatory` / `vulgar` / `humorous` / `offensive` /
`euphemistic` / `idiomatic` / `uncommon` / `broadly` / `usually` / `especially` /
`often`，合计 65,568 次）：它们是**态度/用法**而不是语域，归 RELATION_ROADMAP
第 10 项「情感极性」。混进来会让「贬义」和「口语」变成同一个维度。

主题：只给**受控表里有的**主题下发中文标签
------------------------------------------
主题本身是开放词表（721 种），不能穷举。做法是给高频主题配中文标签，
表外的主题**照原样存库但不展示**，且 API 要**报出被藏了多少个**（铁律 10：
隐藏必须报数）—— 而不是把 `rail-transport` 这种英文标识符印在界面上。

「最具体的那一个主题」
--------------------
topics 是树，义项带的是从根到叶的整条路径。展示时取**全表频次最低的那一个**
（`set-theory` 比 `mathematics` 具体；`hydrology` 比 `geography` 具体），
同频按字典序，保证可复现。这条判据没有用任何「猜」的层级先验 ——
它只依赖「越具体的类目挂的词越少」这个可测量的事实。
"""

# ---------------------------------------------------------------------------
# 语域
# ---------------------------------------------------------------------------
# 原始标签 → (code, 中文标签, 组)
REGISTER_TAGS = {
    'obsolete':     ('obsolete',     '已废弃',   '古旧'),
    'archaic':      ('archaic',      '古语',     '古旧'),
    'historical':   ('historical',   '历史用语', '古旧'),
    'dated':        ('dated',        '过时',     '古旧'),
    'rare':         ('rare',         '罕用',     '罕见'),
    'nonstandard':  ('nonstandard',  '非规范',   '罕见'),
    'dialectal':    ('dialectal',    '方言',     '方言'),
    'informal':     ('informal',     '非正式',   '口语'),
    'colloquial':   ('colloquial',   '口语',     '口语'),
    'slang':        ('slang',        '俚语',     '口语'),
    'formal':       ('formal',       '正式',     '书面'),
    'literary':     ('literary',     '书面语',   '书面'),
    'poetic':       ('poetic',       '诗歌用语', '书面'),
    'figuratively': ('figuratively', '比喻',     '比喻'),
}

# 组 → 展示顺序（索引即排序位；前端按这个顺序排，不自己定）
REGISTER_GROUPS = ['古旧', '罕见', '方言', '口语', '书面', '比喻']

# 同一义项内的排序：组顺序 → 标签在组内的固定顺序 → code 字典序兜底。
# 写死而不是用 set 迭代，因为 set 的迭代顺序在不同进程里不稳定（PYTHONHASHSEED）。
REGISTER_ORDER = [
    'obsolete', 'archaic', 'historical', 'dated',
    'rare', 'nonstandard',
    'dialectal',
    'informal', 'colloquial', 'slang',
    'formal', 'literary', 'poetic',
    'figuratively',
]

# 看起来像语域、但**故意没纳入**的（属第 10 项 情感/态度）。
# 放在这里是为了让守卫能断言「它们不在 REGISTER_TAGS 里」，而不是靠谁记得。
NOT_REGISTER_BUT_USAGE = (
    'derogatory', 'vulgar', 'humorous', 'offensive', 'euphemistic',
    'idiomatic', 'uncommon', 'broadly', 'usually', 'especially', 'often',
)


def register_of(raw):
    """原始 Wiktionary 标签 → {'code','label','group'}；不是语域标签则返回 None。

    **表里没有的一律返回 None，绝不猜**（铁律：失败不许伪装成功）。
    """
    if not isinstance(raw, str):
        return None
    hit = REGISTER_TAGS.get(raw)
    if not hit:
        return None
    return {'code': hit[0], 'label': hit[1], 'group': hit[2]}


def registers_of_raw(raw_tags):
    """一串原始标签 → 去重、按 REGISTER_ORDER 排好的**原始标签**列表。

    回填时存进库的就是这串（库里的 `tag` 是原始串，`register_of()` 负责翻译），
    这样收敛表以后改标签文字**不需要重跑回填**。
    """
    hit = []
    if not isinstance(raw_tags, (list, tuple)):
        return hit
    for t in raw_tags:
        if isinstance(t, str) and t in REGISTER_TAGS and t not in hit:
            hit.append(t)
    order = {c: i for i, c in enumerate(REGISTER_ORDER)}
    return sorted(hit, key=lambda t: order.get(t, 999))


def register_codes(raw_tags):
    """一串原始标签 → 去重、按 REGISTER_ORDER 排好序的 register 字典列表。"""
    return [register_of(t) for t in registers_of_raw(raw_tags)]


def register_group_rank(group):
    """组的排序位；未知组排最后（不抛异常 —— 前端配色表新增组时不该炸）。"""
    try:
        return REGISTER_GROUPS.index(group)
    except ValueError:
        return len(REGISTER_GROUPS)


# ---------------------------------------------------------------------------
# 主题
# ---------------------------------------------------------------------------
# 原始 topic → 中文标签。表外的主题**存库但不展示**，由 API 报隐藏数。
# 这份表按实测频次收：见 tests/measure_register_gap.py §4 的累计覆盖率。
# 判据（可复核）：收 Top 80 种，覆盖全部 topic 出现次数的 90.23%；
# 出现 1 次的长尾有 48 种，收进来只会让界面出现谁也看不懂的英文标识符。
TOPIC_LABELS = {
    'natural-sciences': '自然科学',
    'sciences': '科学',
    'physical-sciences': '物理科学',
    'chemistry': '化学',
    'medicine': '医学',
    'biology': '生物学',
    'lifestyle': '生活',
    'mathematics': '数学',
    'engineering': '工程',
    'human-sciences': '人文社科',
    'organic-chemistry': '有机化学',
    'hobbies': '兴趣爱好',
    'computing': '计算机',
    'business': '商业',
    'government': '政府',
    'politics': '政治',
    'sports': '体育',
    'geography': '地理',
    'geology': '地质',
    'zoology': '动物学',
    'anatomy': '解剖学',
    'microbiology': '微生物学',
    'biochemistry': '生物化学',
    'physics': '物理',
    'transport': '交通',
    'linguistics': '语言学',
    'games': '游戏',
    'law': '法律',
    'war': '战争',
    'military': '军事',
    'media': '媒体',
    'entertainment': '娱乐',
    'botany': '植物学',
    'music': '音乐',
    'mineralogy': '矿物学',
    'philosophy': '哲学',
    'pathology': '病理学',
    'pharmacology': '药理学',
    'ball-games': '球类运动',
    'nautical': '航海',
    'publishing': '出版',
    'religion': '宗教',
    'astronomy': '天文学',
    'finance': '金融',
    'literature': '文学',
    'aerospace': '航空航天',
    'mysticism': '神秘主义',
    'genetics': '遗传学',
    'electrical-engineering': '电气工程',
    'arts': '艺术',
    'Christianity': '基督教',
    'grammar': '语法',
    'mythology': '神话',
    'aeronautics': '航空学',
    'broadcasting': '广播',
    'manufacturing': '制造业',
    'aviation': '航空',
    'history': '历史',
    'surgery': '外科',
    'inorganic-chemistry': '无机化学',
    'psychology': '心理学',
    'video-games': '电子游戏',
    'television': '电视',
    'architecture': '建筑',
    'geometry': '几何',
    'economics': '经济学',
    'electromagnetism': '电磁学',
    'energy': '能源',
    'programming': '编程',
    'electricity': '电学',
    'food': '饮食',
    'railways': '铁路',
    'communications': '通信',
    'rail-transport': '轨道交通',
    'education': '教育',
    'science-fiction': '科幻',
    'cooking': '烹饪',
    'electronics': '电子学',
    'film': '电影',
    'vehicles': '车辆',
}

# 主题的展示上限：一条释义最多印几个主题（目前只用 primary，留作上限保护）
TOPIC_DISPLAY_LIMIT = 1


def topic_label(raw):
    """原始 topic → 中文标签；表外返回 None（**不返回原始英文串**，避免泄漏标识符）。"""
    if not isinstance(raw, str):
        return None
    return TOPIC_LABELS.get(raw)


def primary_topic(topics, freq):
    """从义项的 topics 里挑「最具体的那一个」：全表频次最低者，同频按字典序。

    `freq` 必须是**全表** topic 计数（Counter / dict）。缺失的 key 当作频次很大，
    以免把一个没统计到的（= 极罕见）主题误当成最具体的。
    """
    if not isinstance(topics, (list, tuple)):
        return None
    cand = [t for t in topics if isinstance(t, str)]
    if not cand:
        return None
    return sorted(cand, key=lambda t: (freq.get(t, 1 << 30), t))[0]


# ---------------------------------------------------------------------------
# 自检：本文件是「唯一权威」，它自己得先说清楚自己覆盖了什么
# ---------------------------------------------------------------------------
def _self_test():
    problems = []

    # ① 每张表的 code 不重复、组都在 REGISTER_GROUPS 里
    codes = [v[0] for v in REGISTER_TAGS.values()]
    if len(codes) != len(set(codes)):
        problems.append('REGISTER_TAGS 的 code 有重复')
    for raw, (code, label, group) in REGISTER_TAGS.items():
        if group not in REGISTER_GROUPS:
            problems.append('组不存在：%s → %s' % (raw, group))
        if not label or not code:
            problems.append('标签或 code 为空：%s' % raw)

    # ② REGISTER_ORDER 必须**恰好**覆盖全部 code（多一个/少一个都是漏）
    if sorted(REGISTER_ORDER) != sorted(set(codes)):
        problems.append('REGISTER_ORDER 与 REGISTER_TAGS 不一一对应')

    # ③ 故意不纳入的标签不许混进来
    for t in NOT_REGISTER_BUT_USAGE:
        if t in REGISTER_TAGS:
            problems.append('态度标签被误纳入语域：%s' % t)

    # ④ 主题表里不许出现原始标识符风格的空洞（有 key 必须有标签）
    for raw, label in TOPIC_LABELS.items():
        if not label or not raw:
            problems.append('主题表有空标签：%r' % raw)
        if raw in label:
            problems.append('主题标签只是原样回显：%s' % raw)

    # ⑤ primary_topic 的方向要能验：越罕见越优先
    freq = {'natural-sciences': 99022, 'chemistry': 38483, 'organic-chemistry': 16299}
    got = primary_topic(['natural-sciences', 'chemistry', 'organic-chemistry'], freq)
    if got != 'organic-chemistry':
        problems.append('primary_topic 选错了：%r' % got)
    if primary_topic([], freq) is not None:
        problems.append('空 topics 应返回 None')
    if primary_topic(['unknown-topic'], freq) != 'unknown-topic':
        problems.append('单个未知 topic 应原样返回（是否展示由 topic_label 决定）')

    # ⑥ 表外的标签必须原样拒绝，不许「猜一个最像的」
    if register_of('adjective') is not None:
        problems.append('register_of 对非语域标签应返回 None')
    if register_of(None) is not None:
        problems.append('register_of(None) 应返回 None')

    if problems:
        for p in problems:
            print('自检失败：%s' % p)
        raise SystemExit(1)
    print('自检通过：%d 个语域标签 / %d 个组 / %d 个主题标签 / 6 类未知值行为'
          % (len(REGISTER_TAGS), len(REGISTER_GROUPS), len(TOPIC_LABELS)))


if __name__ == '__main__':
    _self_test()
