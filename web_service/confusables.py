#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""易混词（形近 / 音近）判据层（V11.126，三档⑧）：`cmudict.db` + `wordfreq.db` → 接口形状

**为什么没有「预生成的索引库」** —— 这一条先写在最前面，免得下一个人以为是漏做：

roadmap 原话是「离线生成『形近/音近词对』索引」，并担心「全库两两编辑距离 O(n²)」。
但这个问题本质是**单点查询**（用户查 `affect`，提示 `effect`），不是「全库两两」。
按下面的限缩之后，O(n²) 根本不存在：

1. **形近按长度分桶**。Damerau-Levenshtein ≤ 1 要求长度差 ≤ 1，所以一个词只需要跟
   `L-1 / L / L+1` 三个桶比，跟「词长相差 5 的词」一次都不用比。
2. **音近走变体生成 + 哈希**。对目标音素序列生成「距 ≤ 1 的全部可能骨架」（删除 /
   替换 / 插入），再到 `骨架 → 词列表` 的哈希表里 O(1) 取。一次查询约 400 次字典查找，
   不必扫全库音标。
3. **两个索引都只建一次**（惰性，按「路径 + mtime」失效），之后每次查询是毫秒级。

不新增 `.db` 还有一条更硬的理由：新增第 10 个库要动 `encrypt_data.READONLY_DBS` /
`DATA_VERSION.json` / MSIX 进包清单，而这三处**都要真库才能跑通**。本机没有 `data/`，
改了只能靠读代码猜它对不对 —— 那正是这个仓库最忌讳的「不可验证的改动」。
派生到内存索引，代价是首查约 0.3 秒（13 万词条），换来整条链路都能用夹具验。

## 判据（**唯一实现就在本文件**；别处不许再写一遍编辑距离）

- **形近** = 小写词形的 **Damerau-Levenshtein 距离 ≤ 1**，且不是同一个词。
  必须含「相邻换位」这一类 —— 只算朴素编辑距离会漏掉 `quiet` / `quite`
  （换位算 2 次替换），而它恰恰是最经典的易混对之一。
- **音近** = `us_pron.phoneme_skel`（ARPAbet **去重音**）之后，音素序列的
  编辑距离 ≤ 1（**0 也算**：`right` / `write` 音完全相同，正是要提示的那类）。
  去掉重音数字是必须的：`affect` 是 `AH0 F EH1 K T`，`effect` 是 `IH0 F EH1 K T`，
  差别在 `AH` vs `IH`，不在 `AH0` vs `IH0`（重音位置本来就随词变）。
- **`basis` 三档**，不是「一条 AND 一刀切」：
  - `both` = 形近且音近（`affect`/`effect`、`desert`/`dessert`）—— 最高置信；
  - `form` = 只有形近（`form`/`from`：换位，但 /fɔːrm/ 与 /frʌm/ 念起来差得远）；
  - `phon` = 只有音近（`right`/`write`、`there`/`their`：同音异形）。
  只留 `both` 会漏掉 `form`/`from` 这类**拼写手误**；把三档混成一堆又会让人
  分不清「这俩到底是长得像还是念得像」。分档下发，前端可以按档折叠。

## 口径的已知边界（不是 bug，写出来免得被当成 bug）

- **两处以上差异的不报**：`weather` / `whether`、`their` / `there` 都是「形距 2 但音同」，
  形近判据不认它们，于是落到 `phon` 档（那正是 `phon` 档存在的理由）。
  真正因为「差两个字母」而不报的是 `conscience` / `conscious` 这一类 —— 那更像同源词，
  是词源/词族该管的事，不是手误。（`through` / `though` 只差一个 `r`，属于形距 1，照报。）
- **不判语义**：`bank`（银行）/ `bank`（河岸）是同形异义，不是易混词，本模块按词形
  去重后只有一条，不会自己跟自己配对。
- **不认屈折**：`banks` / `bank` 差 1 个字母，会被算成形近。它们确实容易看混，
  所以照报，`basis` 里如实标 `form` 或 `both`。

## 降级（铁律 10：缺数据必须报数，不许静默）

- `cmudict.db` 不可用（缺库 / `--cmudict-db off` / 库坏）→ `available: False` + `reason`，
  `groups` 为空。**没有音标就判不了音近，也就没有易混词**，不能瞎猜。
- `wordfreq.db` 不可用 → **不阻断**，只是词频排序退化成「单纯按距排序」，
  `sort_by` 如实写 `'dist'` 而不是 `'zipf'`。
"""

import os

import opendb
import paths
import us_pron
import zipf
from db_switch import is_down as _db_is_down, reason as _db_reason

# ── 口径参数（**唯一出处**，前端不许再抄一份）
FORM_RULE = 'Damerau-Levenshtein ≤ 1（含相邻换位）'
PHON_RULE = 'ARPAbet 去重音后，音素序列编辑距离 ≤ 1（0 也算）'
COMBINE_RULE = ('both = 形近且音近（最高置信）；form = 只有形近（拼写手误）；'
                'phon = 只有音近（同音异形）')
# basis → 中文标签。放在后端（铁律 12：映射表归后端，前端只取 label）。
BASIS_LABELS = {
    'both': '形近且音近',
    'form': '形近',
    'phon': '音近',
}
BASIS_ORDER = ('both', 'form', 'phon')

# reason → 中文说明（**唯一出处**）。前端只显示 `reason_text`，不存这张表 ——
# 铁律 12。四种「查不到」的原因对用户是四件不同的事：库没装、词没收录、
# 词长不在口径里、口径内确实没有邻居。混成一句「没有易混词」等于什么都没说。
REASON_LABELS = {
    'empty-word': '没有输入词形',
    'db-missing': '美语音标库不存在（cmudict.db 缺失）',
    'db-off': '美语音标库被关闭（--cmudict-db off）',
    'db-broken': '美语音标库读不出来（表缺失或内容损坏）',
    'no-entry': '这个词不在美语音标库里，判不了形近/音近',
    'out-of-range': '词长不在 3~24 之间，本口径不覆盖（太短的没有提示价值）',
    'no-neighbors': '在「形近」「音近」两条判据下都没找到邻居',
}

# `sort_by` → 中文（**唯一出处**）。前端曾经自己写 `sort_by === 'zipf' ? '按常用度' : …`，
# 那就是把后端的枚举在前端又翻了一遍 —— 后端加一个排序档位，前端会静默显示错的话。
SORT_LABELS = {
    'zipf': '按常用度排序（同档内看差异度）',
    'dist': '按差异度排序（候选都没有当代词频，或词频库不可用）',
    'none': '',
}


# 每组上限 / 总数上限。短词（3~4 个字母）的形近邻居天然很多（`cat` 有 bat/hat/cut/cot/
# cap/car…），不设上限会把整块变成字母表。上限按「组」给，避免 phon 组被 form 组挤掉。
PER_GROUP = 6
MAX_TOTAL = 15
MIN_LEN = 3          # 2 个字母以内的词（`an` / `in` / `to`）形近邻居没有提示价值
MAX_LEN = 24         # 更长的几乎都是专名/化学名，跳过（省内存也不丢有用信息）

NOTE = ('易混词按「形近」与「音近」两条判据分档：both 两类都像，form 只拼写像，'
        'phon 只读音像（there/their 这种同音异形只会出现在 phon 档）。')


# 放在 PER_GROUP / MAX_TOTAL 之后定义 —— 它们被函数体引用，先定义再让函数引用，
# 免得后来人改常量时以为要往上翻。
def hidden_text(hidden):
    """截断说明。数字与口径都在后端，前端只显示这句话。"""
    if not hidden:
        return ''
    return ('另有 %d 个未显示（每组最多 %d 个、合计最多 %d 个，'
            '按常用度与差异度排序）' % (hidden, PER_GROUP, MAX_TOTAL))


# ── 形近判据：Damerau-Levenshtein ≤ 1（**唯一实现**）
def near_form(a, b):
    """两个词形是否相差「一次编辑」（含相邻换位）。同一个词返回 False。

    只答「≤ 1 吗」，不返回具体距离 —— 这样判定可以 O(n) 早退，不必跑完整 DP。
    ⚠️ 别把它改写成「返回距离」再在外面判 `<= 1`：那会把 O(n) 变成 O(n²)，
       而这里每次查询要对同一个桶里的上千个词各判一次。
    """
    if a == b:
        return False                     # 自己不是自己的易混词
    la, lb = len(a), len(b)
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        if len(diff) == 1:
            return True                  # 替换 1 处
        if (len(diff) == 2 and diff[1] == diff[0] + 1
                and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]):
            return True                  # 相邻换位（quiet / quite）
        return False
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    if lb - la != 1:
        return False
    # 此时 a 是短的。找到第一个不同的位置 i，验证「把 b 的第 i 个字符删掉」正好等于 a，
    # 也就是 a[i:] == b[i+1:]。⚠️ 切片别写反：写成 a[i+1:] == b[i:] 时，前缀全同的情形
    # （`abc` / `ab`，i 走到 la）会变成 '' vs 'c'，插入/删除整类判据全部判负。
    i = 0
    while i < la and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


# ── 音近判据：音素序列编辑距离 ≤ 1（**唯一实现**）
def near_phon(p, q):
    """两条音素骨架是否相差「一次编辑」。完全相同返回 True（同音异形正是要报的）。"""
    if p == q:
        return True
    lp, lq = len(p), len(q)
    if lp == lq:
        diff = [i for i in range(lp) if p[i] != q[i]]
        if len(diff) == 1:
            return True
        if (len(diff) == 2 and diff[1] == diff[0] + 1
                and p[diff[0]] == q[diff[1]] and p[diff[1]] == q[diff[0]]):
            return True
        return False
    if lp > lq:
        p, q = q, p
        lp, lq = lq, lp
    if lq - lp != 1:
        return False
    i = 0
    while i < lp and p[i] == q[i]:
        i += 1
    return p[i:] == q[i + 1:]


def phon_dist(p, q):
    """音素骨架距离，只区分 0 / 1 / None（>1 返 None，表示「不近」）。

    只用于**展示依据**（「音同」还是「差一个音」），判据仍然只走 `near_phon`。
    """
    if p == q:
        return 0
    if near_phon(p, q):
        return 1
    return None


def form_dist(a, b):
    """词形距离，只区分 1（判据只认 ≤1，所以非近就返 None）。"""
    return 1 if near_form(a, b) else None


def pair_hint(form_dist_v, phon_dist_v):
    """一对易混词的**依据说明**（中文，**唯一出处**）。

    文案在这里拼、由接口下发，前端只显示 —— 铁律 12：前端不许存「代码 → 文案」
    映射表。否则同一个 `form_dist=1, phon_dist=0` 在前后端各写一句话，改一处忘
    另一处就会自相矛盾，而且没人看得出是哪边过期了。
    """
    has_f = form_dist_v is not None
    has_p = phon_dist_v is not None
    if has_f and has_p:
        return '拼写差一处、读音相同' if phon_dist_v == 0 else '拼写差一处、读音差一个音'
    if has_f:
        return '拼写差一处（读音不同）'
    if has_p:
        return '读音相同、拼写不同' if phon_dist_v == 0 else '读音差一个音、拼写不同'
    return ''                      # 两条都不沾：不该进来（进来就是判据出了洞，留空不编话）


# ── 音素骨架全集（给变体生成用）。从 us_pron 的元音/辅音表推，不另抄一份基符表。
PHONEMES = tuple(sorted(set(us_pron.VOWELS) | set(us_pron.CONSONANTS)))


def _phon_variants(skel):
    """骨架的全部「距 ≤ 1」变体（含自身）。用于哈希查找，不用于判定。

    规模：len × |PHONEMES|（替换）+ (len+1) × |PHONEMES|（插入）+ len+1（删除）。
    len=5 时约 5×39 + 6×39 + 6 ≈ 440 个，一次查询的字典查找量，毫秒级。
    """
    yield skel
    n = len(skel)
    for i in range(n):
        yield skel[:i] + skel[i + 1:]
        for ph in PHONEMES:
            if ph != skel[i]:
                yield skel[:i] + (ph,) + skel[i + 1:]
    for i in range(n + 1):
        for ph in PHONEMES:
            yield skel[:i] + (ph,) + skel[i:]


# ── 索引（惰性，按「路径 + mtime」失效）
_INDEX = {'key': None, 'form': None, 'phon': None}


def reset_index():
    """清空内存索引（换库 / 测试用）。"""
    _INDEX.update(key=None, form=None, phon=None)


def _index(conn, path):
    """建 / 取索引 → `(form_buckets, phon_map)`。

    `form_buckets`: `{词长: [(word, skel)]}`
    `phon_map`   : `{骨架: [word, …]}`

    **一次扫表建两个索引** —— 扫两遍就多一份「同一个词在两边不一致」的机会
    （比如一边跳过了坏行、一边没跳）。坏行统一跳过并计数。
    """
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = None
    key = (path, mtime)
    if _INDEX['key'] == key and _INDEX['form'] is not None:
        return _INDEX['form'], _INDEX['phon']

    form = {}
    phon = {}
    seen = set()
    # `ORDER BY word, variant`：同一个词有多套读音时只取 variant 最小的那条
    # （`read` 现在时/过去式差别在元音，取错会把音近判成不近）。us_pron 里
    # `get_word` 是全部下发，这里必须选一条 —— 索引只留主读音。
    for word, arpabet in conn.execute(
            'SELECT word, arpabet FROM pron ORDER BY word, variant'):
        w = us_pron.norm_word(word)
        if not w or w in seen:
            continue
        seen.add(w)
        if not (MIN_LEN <= len(w) <= MAX_LEN):
            continue                     # 太短的没提示价值、太长的几乎都是专名
        try:
            skel = us_pron.phoneme_skel(arpabet.split())
        except ValueError:
            continue                     # 坏行跳过（不静默改口径：不参与索引即不产生词对）
        form.setdefault(len(w), []).append((w, skel))
        phon.setdefault(skel, []).append(w)

    _INDEX.update(key=key, form=form, phon=phon)
    return form, phon


# ── 主查询
def _empty(word, reason, available=False, extra=None):
    """空响应与成功响应的**键集合必须一致**，否则前端每处都要多判一层。"""
    out = {
        'word': word,
        'available': available,
        'found': False,
        'reason': reason,
        'reason_text': REASON_LABELS.get(reason, reason),
        'form_rule': FORM_RULE,
        'phon_rule': PHON_RULE,
        'combine_rule': COMBINE_RULE,
        'basis_labels': dict(BASIS_LABELS),
        'groups': [],
        'items': [],
        'counts': {'both': 0, 'form': 0, 'phon': 0, 'total': 0},
        'hidden': 0,
        'sort_by': 'none',
        'sort_text': '',
        'hidden_text': '',
        'zipf_covered': 0,
        'stats': {},
        'note': NOTE,
    }
    if extra:
        out.update(extra)
    return out


def _own_skel(conn, w):
    """目标词自己的音素骨架（取 variant 最小的一条）；没有返回 None。"""
    row = conn.execute(
        'SELECT arpabet FROM pron WHERE word = ? ORDER BY variant LIMIT 1', (w,)).fetchone()
    if not row:
        return None
    try:
        return us_pron.phoneme_skel(row[0].split())
    except ValueError:
        return None


def get_confusables(word, path=None):
    """一个词的易混词 → 接口形状。

    取词形 / 音标都从 `cmudict.db`（只读）；词频从 `wordfreq.db`（只用来排序，
    缺了不阻断）。判据见模块 docstring。
    """
    w = us_pron.norm_word(word)
    if not w:
        return _empty(w, 'empty-word')

    p = path or us_pron.db_path()
    if not p or not os.path.exists(p):
        return _empty(w, _db_reason(p), available=(not _db_is_down(
            _db_reason(p))))

    conn = opendb.connect_ro(p)
    try:
        skel = _own_skel(conn, w)
        if skel is None:
            return _empty(w, 'no-entry', available=True)
        form_buckets, phon_map = _index(conn, p)
    except opendb.Error:
        return _empty(w, 'db-broken', available=True)
    finally:
        conn.close()

    if len(w) < MIN_LEN or len(w) > MAX_LEN:
        # 库里有这个词，但长度在「不出易混词」的范围里 —— 这是口径，不是错误
        return _empty(w, 'out-of-range', available=True,
                      extra={'stats': {'own_len': len(w), 'min_len': MIN_LEN,
                                       'max_len': MAX_LEN}})

    # ── 形近候选：只在 L-1 / L / L+1 三个桶里找
    found = {}                           # word -> (form_dist, phon_dist)
    compared_form = 0
    for L in (len(w) - 1, len(w), len(w) + 1):
        for other, other_skel in form_buckets.get(L, ()):
            if other == w:
                continue
            compared_form += 1
            if not near_form(w, other):
                continue
            fd = 1
            pd = phon_dist(skel, other_skel)
            found[other] = (fd, pd)

    # ── 音近候选：变体生成 + 哈希（补「形不近但音近」那一类）
    compared_phon = 0
    for variant in _phon_variants(skel):
        for other in phon_map.get(variant, ()):
            if other == w or other in found:
                continue
            compared_phon += 1
            other_skel = variant            # 变体本身就是它的骨架（距 ≤1）
            if not near_phon(skel, other_skel):
                continue
            found[other] = (None, phon_dist(skel, other_skel))

    # ── 分档
    buckets = {'both': [], 'form': [], 'phon': []}
    for other, (fd, pd) in found.items():
        if fd is not None and pd is not None:
            basis = 'both'
        elif fd is not None:
            basis = 'form'
        else:
            basis = 'phon'
        buckets[basis].append({'word': other, 'form_dist': fd, 'phon_dist': pd,
                               'hint': pair_hint(fd, pd)})

    # ── 词频（只用于排序；缺库不阻断）
    words = [it['word'] for g in buckets.values() for it in g]
    zipf_map = {}
    sort_by = 'dist'
    try:
        zres = zipf.get_words(words) if words else {}
        for k, v in zres.items():
            if v.get('found'):
                zipf_map[k] = {'zipf': v.get('zipf'), 'band': v.get('band'),
                               'band_label': v.get('band_label')}
        if zipf_map:
            sort_by = 'zipf'
    except Exception:                    # noqa: BLE001 —— 词频是加分项，坏了不该拖垮主功能
        zipf_map = {}
        sort_by = 'dist'

    def _rank(basis):
        def _key(it):
            z = zipf_map.get(it['word'], {}).get('zipf')
            # zipf 高（更常见）排前面；查不到的词频缺省为 0，排在常见词之后。
            # 同档内按「距的总和」再按字母序，保证结果稳定（两次调用顺序一致）。
            d = (it['form_dist'] or 0) + (it['phon_dist'] or 0)
            return (-(z or 0), d, it['word'])
        return _key

    groups = []
    total = 0
    hidden = 0
    for basis in BASIS_ORDER:
        items = buckets[basis]
        items.sort(key=_rank(basis))
        keep = items[:PER_GROUP]
        room = MAX_TOTAL - total
        if room <= 0:
            hidden += len(items)
            continue
        if len(keep) > room:
            hidden += len(items) - room
            keep = keep[:room]
        else:
            hidden += len(items) - len(keep)
        for it in keep:
            z = zipf_map.get(it['word'], {})
            it['zipf'] = z.get('zipf')
            it['band'] = z.get('band')
            it['band_label'] = z.get('band_label')
        total += len(keep)
        groups.append({
            'basis': basis,
            'label': BASIS_LABELS[basis],
            'count': len(items),
            'items': keep,
        })

    flat = [it for g in groups for it in g['items']]
    return {
        'word': w,
        'available': True,
        'found': bool(flat),
        'reason': '' if flat else 'no-neighbors',
        'reason_text': '' if flat else REASON_LABELS['no-neighbors'],
        'form_rule': FORM_RULE,
        'phon_rule': PHON_RULE,
        'combine_rule': COMBINE_RULE,
        'basis_labels': dict(BASIS_LABELS),
        'groups': groups,
        'items': flat,
        'counts': {
            'both': len(buckets['both']),
            'form': len(buckets['form']),
            'phon': len(buckets['phon']),
            'total': len(found),
        },
        'hidden': hidden,
        'hidden_text': hidden_text(hidden),
        'sort_by': sort_by,
        'sort_text': SORT_LABELS.get(sort_by, ''),
        'zipf_covered': len(zipf_map),
        'stats': {
            'own_len': len(w),
            'compared_form': compared_form,
            'compared_phon': compared_phon,
            'indexed_words': sum(len(v) for v in form_buckets.values()),
            'per_group': PER_GROUP,
            'max_total': MAX_TOTAL,
        },
        'note': NOTE,
    }


def get_status(path=None):
    """库状态：`cmudict.db` 在不在、索引有没有建。供 `/api/confusables/status` 用。"""
    p = path or us_pron.db_path()
    out = {
        'available': False,
        'db': p,
        'reason': '',
        'form_rule': FORM_RULE,
        'phon_rule': PHON_RULE,
        'combine_rule': COMBINE_RULE,
        'basis_labels': dict(BASIS_LABELS),
        'reason_labels': dict(REASON_LABELS),
        'sort_labels': dict(SORT_LABELS),
        'per_group': PER_GROUP,
        'max_total': MAX_TOTAL,
        'min_len': MIN_LEN,
        'max_len': MAX_LEN,
        'indexed': False,
        'indexed_words': 0,
        'sort_by': 'none',
        'wordfreq_ready': zipf.is_ready(),
        'note': NOTE,
    }
    if not p or not os.path.exists(p):
        out['reason'] = _db_reason(p)
        return out
    try:
        conn = opendb.connect_ro(p)
        try:
            form_buckets, _phon = _index(conn, p)
        finally:
            conn.close()
    except opendb.Error:
        out['reason'] = 'db-broken'
        return out
    out.update(available=True, reason='ok', indexed=True,
               indexed_words=sum(len(v) for v in form_buckets.values()),
               sort_by='zipf' if zipf.is_ready() else 'dist')
    return out
