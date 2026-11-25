# -*- coding: utf-8 -*-
"""T10 第 11 项「跨语言对应」（V11.71）—— 词条页那一行「借自 / 同源」。

**数据本来就在库里**，两支互不覆盖（实测 `tests/measure_origin_line.py`）：

| 支 | 在哪 | 覆盖 |
|---|---|---|
| 模板支 | `source='kaikki'` 行的 `etymology_detail.etymology_templates` | 77,227 词 |
| 语言字段支 | `source='etymology_db'` 行的 `origin_language` / `origin_forms` | 66,914 词 |
| 并集 | — | **154,729 词形**，其中 **125,704 能展示（81.24%）**；前 1000 常用词 **83.2%** |

这一版只做「把已有的两支解析成一行能读的注记」，**不导入任何新数据**
（`translations` 那条 3.1 GB 的路已在路线图 §17.1 判掉：它是「这个词在 3203 种语言里
叫什么」，不是「它从哪来」）。

## 四条纪律（每条都来自实测，不是偏好）

1. **不做语言码表**。模板里出现 **23,342 个不同语言码**（含各方言细分），手写映射必然
   大半落空。语言名改从模板的 `expansion` 切：`expansion` 的形状是
   `<语言名> <外文词>[(转写, "释义")]`，而外文词（term）我们**已经知道**（在 `args` 里），
   拿它在 `expansion` 里定位、取前缀就是语言名。
   ⚠️ **不能用「以 term 结尾」判** —— 带转写括号的（Hindi / Yiddish / Gothic / Avestan）
   全部失败，实测九种模板只 36–71% 命中；按位置切是 98.48%。
2. **`language_chain` 不展示**。它的顺序不可靠：`school` 是
   `Proto-West Germanic → Proto-Indo-European`（**倒着走**），`email` 十条乱序。
   而且它与「直接来源」高度重叠 —— 前 1000 词：直接来源 83.1%、三行并集 84.6%，
   链只多 **1.5pp**。展示一条顺序错的「链」比不展示更糟。
3. **不猜**。切不出语言名就丢（98.48% 能切出，剩下 1.52% 直接不显示），
   绝不拿语言码当名字（`enm` 不是名字）。
4. **关系标签与语言中文名都在后端**（铁律 12）。前端只显示 `*_text`，
   自己**一处映射表都没有**，也就没机会把 `bor` 写成「继承」。

## 被排除的模板（各有理由，不是漏了）

- `doublet`：「Doublet of pica and speight」—— **同语言内部**的同源双式词，
  `args["2"]` 是**词**不是语言码（实测出现 `code=pica` / `verb` / `August`），
  当成来源会渲染出「借自 pica」这种错话。
- `af`：词缀拼装，不是「从哪种语言来」。
- `etymon`：词源树模板，`expansion` 是多行树（13,844 条只有 5 条能解析），
  信息已在 `inh` / `der` 里。
- `der` 保留，但排在最后：它只说「派生自」，101,189 条里大量是构词（`Latin dīcō + -tiō`）。
  实测 6.7% 是「自己派生自己」（term == 本词），但仍比「什么都不显示」有用。
"""

import json

REL_LABEL = {
    'inherit': '继承',
    'borrow': '借自',
    'calque': '仿译',
    'derive': '派生自',
}

# 模板名 → 关系。**唯一**一张「哪些模板算跨语言来源」的清单。
TEMPLATE_REL = {
    'inh': 'inherit',
    'bor': 'borrow',
    'bor+': 'borrow',
    'lbor': 'borrow',      # learned borrowing 学术借词
    'slbor': 'borrow',     # semi-learned borrowing
    'obor': 'borrow',      # orthographic borrowing
    'cal': 'calque',
    'der': 'derive',
    'cog': 'cognate',
}

# 直接来源的优先级：**越具体的越前**。「继承」比「借自」具体，「派生自」最泛。
DIRECT_ORDER = ('inherit', 'borrow', 'calque', 'derive')

# `expansion` 前面的英文引导语（实测 5.3% 的语言名带它，`biology` 就是
# 「Borrowed from New Latin biologia」）。**长的在前**，否则 `Borrowed from` 会先吃掉
# `Learned borrowing from` 的一部分。大小写不敏感（库里有小写 `borrowed from Latin`）。
BOILERPLATE_PREFIXES = (
    'semi-learned borrowing from ',
    'learned borrowing from ',
    'orthographic borrowing from ',
    'unadapted borrowing from ',
    'adapted borrowing from ',
    'borrowed from ',
    'inherited from ',
    'derived from ',
    'calque of ',
    'from ',
)

# 不是「语言」的伪语言名：留着会渲染出「借自 跨语言 X」「借自 分类学名 X」。
# `English` 也在内 —— 一条「从英语来」对英语词条没有跨语言信息。
PSEUDO_LANGS = frozenset(['', 'translingual', 'taxonomic name', 'unknown',
                          'uncertain', 'english'])

MAX_COGNATES = 3

# 语言名 → 中文。**只收录实测出现频次高的**：前 60 名覆盖 90.7%、前 100 名 94.9%
# （分母 = 实际会显示出来的语言名次数，见 `tests/measure_origin_line.py` §D）。
# 未收录的**显示英文原名**，不做二次猜测。
LANG_ZH = {
    'Middle English': '中古英语',
    'Latin': '拉丁语',
    'French': '法语',
    'Ancient Greek': '古希腊语',
    'Greek': '希腊语',
    'German': '德语',
    'Proto-Italic': '原始意大利语',
    'Proto-Indo-European': '原始印欧语',
    'Proto-Germanic': '原始日耳曼语',
    'Proto-West Germanic': '原始西日耳曼语',
    'Proto-Hellenic': '原始希腊语',
    'Proto-Norse': '原始诺斯语',
    'Proto-Celtic': '原始凯尔特语',
    'Proto-Slavic': '原始斯拉夫语',
    'Proto-Sino-Tibetan': '原始汉藏语',
    'Spanish': '西班牙语',
    'Italian': '意大利语',
    'Dutch': '荷兰语',
    'Old English': '古英语',
    'Mandarin': '官话',
    'Chinese': '汉语',
    'Cantonese': '粤语',
    'Hokkien': '闽南语',
    'Japanese': '日语',
    'Korean': '韩语',
    'Old French': '古法语',
    'Middle French': '中古法语',
    'Sanskrit': '梵语',
    'Arabic': '阿拉伯语',
    'Russian': '俄语',
    'Polish': '波兰语',
    'Scots': '苏格兰语',
    'Irish': '爱尔兰语',
    'West Frisian': '西弗里西亚语',
    'North Frisian': '北弗里西亚语',
    'Saterland Frisian': '萨特兰弗里西亚语',
    'Old Frisian': '古弗里西亚语',
    'Swedish': '瑞典语',
    'Danish': '丹麦语',
    'Norwegian': '挪威语',
    'Icelandic': '冰岛语',
    'Hindi': '印地语',
    'Romanian': '罗马尼亚语',
    'New Latin': '新拉丁语',
    'Late Latin': '晚期拉丁语',
    'Medieval Latin': '中世纪拉丁语',
    'Old Norse': '古诺斯语',
    'Hebrew': '希伯来语',
    'Ukrainian': '乌克兰语',
    'Portuguese': '葡萄牙语',
    'Brazilian Portuguese': '巴西葡萄牙语',
    'Welsh': '威尔士语',
    'Old High German': '古高地德语',
    'Middle High German': '中古高地德语',
    'Middle Low German': '中古低地德语',
    'Low German': '低地德语',
    'German Low German': '德国低地德语',
    'Old Saxon': '古撒克逊语',
    'Middle Dutch': '中古荷兰语',
    'Scottish Gaelic': '苏格兰盖尔语',
    'Armenian': '亚美尼亚语',
    'Czech': '捷克语',
    'Slovak': '斯洛伐克语',
    'Persian': '波斯语',
    'Classical Persian': '古典波斯语',
    'Yiddish': '意第绪语',
    'Manipuri': '曼尼普尔语',
    'Māori': '毛利语',
    'Malay': '马来语',
    'Afrikaans': '南非荷兰语',
    'Turkish': '土耳其语',
    'Ottoman Turkish': '奥斯曼土耳其语',
    'Tagalog': '他加禄语',
    'Tamil': '泰米尔语',
    'Serbo-Croatian': '塞尔维亚-克罗地亚语',
    'Hawaiian': '夏威夷语',
    'Vietnamese': '越南语',
    'Anglo-Norman': '盎格鲁-诺曼语',
    'Bengali': '孟加拉语',
    'Catalan': '加泰罗尼亚语',
    'Hungarian': '匈牙利语',
    'Thai': '泰语',
    'Indonesian': '印尼语',
    'Lithuanian': '立陶宛语',
    'Latvian': '拉脱维亚语',
    'Dzongkha': '宗喀语',
    'Gothic': '哥特语',
    'Urdu': '乌尔都语',
    'Burmese': '缅甸语',
    'Punjabi': '旁遮普语',
    'Uyghur': '维吾尔语',
    'Tibetan': '藏语',
    'Georgian': '格鲁吉亚语',
    'Yola': '约拉语',
    'Cornish': '康沃尔语',
    'Finnish': '芬兰语',
    'Aramaic': '亚拉姆语',
    'Albanian': '阿尔巴尼亚语',
    'Bulgarian': '保加利亚语',
    'Egyptian': '埃及语',
    'Marathi': '马拉地语',
    'Mongolian': '蒙古语',
    'Nepali': '尼泊尔语',
    'Sinhalese': '僧伽罗语',
    'Telugu': '泰卢固语',
    'Kannada': '卡纳达语',
    'Malayalam': '马拉雅拉姆语',
    'Gujarati': '古吉拉特语',
    'Khmer': '高棉语',
    'Lao': '老挝语',
    'Javanese': '爪哇语',
    'Old Church Slavonic': '古教会斯拉夫语',
    'Esperanto': '世界语',
    # 下面这批是「前 1000 词里仍会出现的未收录名」补齐（实测 88 次 → 见守卫 §D），
    # 都是真的语言名，不是靠猜：Cimbrian 辛布里语、Alemannic German 阿勒曼尼德语……
    'Faroese': '法罗语',
    'Norwegian Nynorsk': '新挪威语',
    'Norwegian Bokmål': '书面挪威语',
    'Alemannic German': '阿勒曼尼德语',
    'Cimbrian': '辛布里语',
    'Bavarian': '巴伐利亚语',
    'Swabian': '施瓦本语',
    'East Franconian': '东法兰克语',
    'Vilamovian': '维拉莫维安语',
    'Luxembourgish': '卢森堡语',
    'Limburgish': '林堡语',
    'Occitan': '奥克语',
    'Breton': '布列塔尼语',
    'Asturian': '阿斯图里亚斯语',
    'Estonian': '爱沙尼亚语',
    'Old Swedish': '古瑞典语',
    'Old Dutch': '古荷兰语',
    'Old Persian': '古波斯语',
    'Classical Latin': '古典拉丁语',
    'Northern Middle English': '北部中古英语',
    'West Saxon Old English': '西撒克逊古英语',
}

DASHES = frozenset(['-', '–', '—', '―'])


def _strip_boilerplate(name):
    """剥掉 `expansion` 前的英文引导语。返回 `(名字, 被剥掉的前缀)`。"""
    n = (name or '').strip()
    low = n.lower()
    for pre in BOILERPLATE_PREFIXES:
        if low.startswith(pre):
            return n[len(pre):].strip(), pre.strip()
    return n, ''


def split_lang_name(expansion, term):
    """从 `expansion` 里切出语言名（切不出返回 `''`）。

    `expansion` 的形状（实测三种）：
        Middle English dixionare                  → 语言名 + 词
        Hindi पाई (pāī, "low-denomination coin")   → 语言名 + 词 + (转写, 释义)
        Middle English                            → 只有语言名（term 为 "-"）

    **用 `find` 而不是「以 term 结尾」判** —— 后者把带转写括号的（Hindi / Yiddish /
    Gothic / Avestan）全判失败，实测九种模板只 36–71% 命中，按位置切是 98.48%。

    ⚠️ 但 `find` 会踩「短词出现在语言名内部」：`Alemannic German a` 里找 `a`
    命中的是 **Alemannic 的第 2 个字母**，切出语言名 `A`；`West Frisian is` 切出
    `West Fr`；`Yola a` 切出 `Yol`。所以必须要求**词边界**（前一个字符是空格），
    短词（a / an / is / on）才不会把名字咬掉一半。
    """
    exp = str(expansion or '').strip()
    if not exp:
        return ''
    t = (term or '').strip()
    if t in DASHES or not t:
        return exp                     # 没有外文词：整串就是语言名
    start = 0
    while True:
        i = exp.find(t, start)
        if i < 0:
            return ''                  # 定位不到 —— 不猜
        if i == 0:
            return ''                  # term 就在开头 → 前面没有语言名
        if exp[i - 1] == ' ':
            return exp[:i].strip()
        start = i + 1


def _template_code_term(name, args):
    """按模板名取 `(语言码, 外文词)`。**位置不同是实测的**，不是猜的。"""
    if not isinstance(args, dict):
        return None, None
    if name == 'cog':
        # {1: 对方语言码, 2: 词}  —— cog 的 args["1"] 才是**对方**语言
        return args.get('1'), args.get('2')
    # inh / bor / bor+ / cal / der / lbor ...：{1: 本语言, 2: 来源语言, 3: 词}
    return args.get('2'), args.get('3')


def _parse_detail(raw):
    """`etymology_detail` 一列 → dict。坏 JSON / 非 dict 一律当空。"""
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        o = json.loads(raw)
    except Exception:
        return {}
    return o if isinstance(o, dict) else {}


def _clean(raw_details):
    """把该词所有行的 `etymology_detail` 收成 `(模板列表, 语言字段)`。

    模板列表按**行序 + 模板序**保存 —— 行序就是 `SELECT * FROM words WHERE word=?`
    的顺序（id 升序），与页面上释义的显示顺序同源；模板序是维基原文顺序
    （最近的一支在前）。所以「第一条」= 最直接的来源。
    """
    tpl = []
    db_lang, db_forms = '', []
    for raw in raw_details:
        o = _parse_detail(raw)
        if not o:
            continue
        # 语言字段支（source='etymology_db'）
        if not db_lang:
            ol = (o.get('origin_language') or '').strip()
            if ol and plausible_lang_name(ol):
                db_lang = ol
                db_forms = [f for f in (o.get('origin_forms') or [])
                            if isinstance(f, str) and f.strip() not in DASHES]
        # 模板支（source='kaikki'）
        for tp in (o.get('etymology_templates') or []):
            if not isinstance(tp, dict):
                continue
            name = tp.get('name')
            rel = TEMPLATE_REL.get(name)
            if rel is None:
                continue
            code, term = _template_code_term(name, tp.get('args') or {})
            if not code:
                continue
            lang = _strip_boilerplate(split_lang_name(tp.get('expansion'), term))[0]
            term = (term or '').strip() if isinstance(term, str) else ''
            if not plausible_lang_name(lang):
                continue
            tpl.append((rel, lang, term))
    return tpl, db_lang, db_forms


def _usable_lang(lang):
    return bool(lang) and lang.strip().lower() not in PSEUDO_LANGS


# 名字里出现这些就不是**一个**语言名：多语言模板（`args["2"] = "stq,fy"`）会把
# 渲染结果拼成 `Saterland Frisian and West Frisian`；`Middle English around, ...`
# 那种是整句被当成 expansion。
_NAME_REJECT_CHARS = (',', ';', '(', ')')


def plausible_lang_name(name):
    """语言名看起来**像**一个语言名吗（不是截断、不是句子、不是多语言拼接）。

    四种拒绝形状，全部来自实测的脏数据（`tests/measure_origin_line.py` §D 的输出）：

    | 形状 | 例子 | 为什么出现 |
    |---|---|---|
    | 单字母 / 极短 | `E` | 短词 term 咬掉首字母（已在 `split_lang_name` 修掉，这里是兜底） |
    | 是已知语言名的**前缀** | `Ger` / `Middle Engl` | 同上（截断） |
    | 多语言拼接 | `Saterland Frisian and West Frisian` | 模板 `args["2"]` 支持逗号多语言 |
    | 整句 | `Middle English around,` | term 为 `-` 时整串当名字，而整串其实是句子 |
    """
    n = (name or '').strip()
    if len(n) < 3 or len(' '.join(n.split())) > 40:
        return False
    if any(ch in n for ch in _NAME_REJECT_CHARS):
        return False
    words = n.split()
    if len(words) > 4:
        return False                   # `Middle High German` 3 个词，4 个已到顶
    if ' and ' in n:
        return False
    # 已知语言名直接放行。**这一步不能省**：`German` 是 `German Low German` 的前缀、
    # `Malay` 是 `Malayalam` 的前缀、`Norwegian` 是 `Norwegian Nynorsk` 的前缀 ——
    # 少了这一条，三个最常见的语言名会被当成「截断」全丢掉（实测：`tea` 的同源行直接消失）。
    if n in LANG_ZH:
        return True
    low = n.lower()
    for known in LANG_ZH:
        if known.lower().startswith(low):
            return False               # 不是已知名字、又是已知名字的前缀 → 截断了
    return True


def _item(rel, lang, term):
    return {
        'rel': rel,
        'rel_label': REL_LABEL.get(rel, ''),
        'lang': lang,
        'lang_zh': LANG_ZH.get(lang, ''),
        'term': term,
    }


def _label(lang):
    """显示用语言名：有中文用中文，没有就用英文原名（**不猜**）。"""
    return LANG_ZH.get(lang) or lang


def build_origin(raw_details):
    """该词所有行的 `etymology_detail`（原始字符串或 dict）→ `origin` 字典。

    返回 `None` 表示「没有可展示的内容」—— 调用方**不下发这个字段**，
    不给前端一个「空的 origin」去猜是什么意思。
    """
    tpl, db_lang, db_forms = _clean(raw_details)
    direct = None
    for rel in DIRECT_ORDER:
        for r, lang, term in tpl:
            if r != rel or not _usable_lang(lang):
                continue
            if term in DASHES:
                term = ''
            direct = _item(rel, lang, term)
            break
        if direct:
            break

    # 语言字段支兜底。`origin_language == 'English'` 弃用：实测占该支 40.7%，
    # 语义是「英语内部派生」（`happy` 会渲染成「派生自 英语 -y」，等于没说）。
    if direct is None and _usable_lang(db_lang) and db_forms:
        direct = _item('derive', db_lang, db_forms[0].strip())

    cognates, seen = [], set()
    for rel, lang, term in tpl:
        if rel != 'cognate' or lang in seen or not _usable_lang(lang):
            continue
        if not term or term in DASHES:
            continue          # 只有语言没有词（`take` 冰岛语 = "-"）→ 没有信息量
        seen.add(lang)
        cognates.append(_item('cognate', lang, term))
        if len(cognates) >= MAX_COGNATES:
            break

    if direct is None and not cognates:
        return None

    out = {'direct': direct, 'cognates': cognates,
           'direct_text': '', 'cognate_text': ''}
    if direct:
        # 「借自 新拉丁语 biologia」——term 与本词同名时也照写（`robot` ← 捷克语 robot
        # 是**真话**，不是重复噪声；实测 39,727 条 term == 本词，绝大多数是借词原样）。
        out['direct_text'] = '%s %s%s' % (
            direct['rel_label'], _label(direct['lang']),
            (' ' + direct['term']) if direct['term'] else '')
    if cognates:
        out['cognate_text'] = '同源 ' + ' · '.join(
            '%s %s' % (_label(c['lang']), c['term']) for c in cognates)
    return out


# ============================================================================
# V11.122：词源「涉及语言 / PIE 形式」条带（一档功能 ③）
# ----------------------------------------------------------------------------
# 为什么叫「涉及语言」不叫「词源链」、也不画 → ：
#   `language_chain` 的造法（build_etymology_db_from_kaikki.py）是按
#   `etymology_links` 的**出现顺序去重**，不是按年代排。实测 66,914 条里
#   PIE 在首位 48.9% / 在末位 3.5% / 两端都不是 47.6%，且有 15,255 条以
#   `English` 开头（明显倒着）。画 → 等于断言方向，一半词会读反。
#   所以这里只给「**涉及**了哪些语言」+「PIE 重建形式」+「直接来源形式」，
#   用 · 分隔、显式标注「顺序不代表年代」，**不造假方向、不造假年份**。
#
# 与 `build_origin` 的分工（**不合并，两件事**）：
#   `build_origin` 回答「从哪种语言来」（直接来源 + 同源，模板支推导，能切中文）；
#   本函数回答「历史上一路**经过**了哪些语言」（etymology_db 的 language_chain 原文，
#   只去重、不推导、不排序）。
# 数据来源只有 `etymology_db` 那一支（`language_chain` / `pie_roots` /
# `origin_forms`），与 `build_origin` 的模板支互不覆盖 —— 同一套 `etymology_detail`，
# 各自读各自关心的字段。
# ============================================================================

# 显示上限（与 ai_helper.ETYM_CHAIN_MAX / ETYM_PIE_MAX 同口径的**独立**常量：
# 那边是 AI 上下文的 prose，这边是 HTTP 结构化字段，上限值可以各自定，不共享常量）。
CHAIN_MAX = 12          # 涉及语言最多展示几个
PIE_MAX = 6             # PIE 重建形式最多展示几个


def _zh_langs(chain):
    """语言列表 → 去重、剥空、**保持出现顺序**（不排序、不反转）的中文名列表。

    语言名翻译走 `LANG_ZH`；没收录的**原样保留英文**（不猜）。返回
    `(列表, 被裁掉的个数)`。
    """
    seen, out = [], []
    for x in chain or []:
        name = str(x).strip() if isinstance(x, str) else ''
        if not name or name in seen:
            continue
        seen.append(name)
        out.append(LANG_ZH.get(name, name))
    hidden = max(0, len(out) - CHAIN_MAX)
    return out[:CHAIN_MAX], hidden


def build_etymology_chain(raw_details):
    """`etymology_detail` → 「涉及语言 + PIE 形式」结构化条带，或 None。

    返回 None 表示**这一支（etymology_db）没有任何可展示的结构化词源链数据**，
    调用方不下发字段 —— 与 `build_origin` 的「无数据 → 字段整个不出现」同一纪律。

    返回形状：
      {
        'languages': [中文/原名…],      # 涉及语言（出现顺序去重，不排序）
        'languages_hidden': int,        # 被 CHAIN_MAX 裁掉的个数（铁律 10 报数）
        'pie_forms': [str…],            # PIE 重建形式（含前导 *）
        'pie_forms_hidden': int,
        'source': 'etymology_db',       # 这一支唯一的数据来源，明说
        'order_note': '…',              # 顺序不代表年代的显式声明（文案后端唯一一份）
      }
    """
    languages, pie, seen_pie = [], [], set()
    for raw in raw_details:
        o = _parse_detail(raw)
        if not o:
            continue
        chain = o.get('language_chain')
        if isinstance(chain, (list, tuple)) and chain:
            for x in chain:
                name = str(x).strip() if isinstance(x, str) else ''
                if name and name not in languages:
                    languages.append(name)
        roots = o.get('pie_roots')
        if not isinstance(roots, (list, tuple)) or not roots:
            one = o.get('pie_root')
            roots = [one] if one else []
        for x in roots:
            r = str(x).strip() if isinstance(x, str) else ''
            if r and r not in seen_pie:
                seen_pie.add(r)
                pie.append(r)

    zh, lang_hidden = _zh_langs(languages)
    pie_shown = pie[:PIE_MAX]
    pie_hidden = max(0, len(pie) - PIE_MAX)

    if not zh and not pie_shown:
        return None

    return {
        'languages': zh,
        'languages_hidden': lang_hidden,
        'pie_forms': pie_shown,
        'pie_forms_hidden': pie_hidden,
        'source': 'etymology_db',
        # 文案是**判断的一部分**，只能在后端有一份 —— 前端不存这句话。
        'order_note': '顺序为数据收录顺序，不代表年代先后',
    }
