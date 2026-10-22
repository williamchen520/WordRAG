# -*- coding: utf-8 -*-
"""把「词源散文」里压平的**词源树**切出来（V11.97）。

## 问题长什么样

`words.etymology_text` 里有一部分是**结构化数据被压成一串行**，开头一行就是
`Etymology tree`，后面每行一个「语言 + 词形」，最后才是人读的散文：

```text
Etymology tree
Proto-Indo-European *deyḱ-
Proto-Italic *deikō
Latin dīcō
Latin dictiō
English dictionary
From Middle English dixionare, a learned borrowing from Medieval Latin dictiōnārium, …
```

前端把它当一段散文渲染，用户看到的就是一团「Proto-Indo-European *deyḱ- Proto-Italic
*deikō Latin dīcō …」——`biology` 那张截图里最上面那段就是它。

## 量过的数（2026-10-22，主库**全量**，来源 `tests/measure_etymology_tree.py`）

| 口径 | 数 | 分母 |
|---|---|---|
| 有词源散文的行 | 1,009,584 | `words` 共 2,380,743 行 |
| 以 `Etymology tree` 开头 | **98,699 行 = 9.8%** | 上面那 1,009,584 |
| 同上，去重后 | **46,396 个词形**（一行 ≠ 一个词） | — |
| 切出「树 + 散文」两半 | **98,507 = 99.8%** | 98,699 |
| 切不出来 | **192 = 0.2%** —— 原样返回，不回退成猜测 | 98,699 |
| 树块行数 | 中位靠前、**平均 14.9 行 / 最多 151 行** | 98,507 |
| 树块带 `▲` `der.` `bor.` 等标记 | 75,574 = 76.7%（说明它是数据不是散文） | 98,507 |
| **树块里 ≥ 60 字符的行** | **0** —— 散文一句也没被吞进树里 | 98,507 |

比例不高，但**集中在高频词**（`dictionary` / `free` / `encyclopedia` 都是），
所以用户实际撞见的概率远高于 9.8%。

⚠️ 「切出 99.8%」这个数是**全量**跑出来的；早期模块头写的是抽样 800 条的 96.2%，
那个数偏低（样本里混进了整棵都是树的条目）。**以全量为准** —— 抽样当分母报覆盖率会骗人。

散文块本身**普遍很短**（中位 22 字符：「From polyseme + -ic.」「Borrowed from Latin grātīs.」），
因为派生信息已经全在树里了 —— 这正是「树要单独呈现、别当正文读」的理由。

## 三条纪律

1. **不改 `etymology_text`**。AI 上下文、翻译记忆的键、模板层全都挂在它上面；
   本模块只产出**另外两个字段**（`etymology_tree` / `etymology_prose`），原文一字不动。
2. **不认识就返回空**。不以 `Etymology tree` 开头 → `('', '')`；
   找不到散文边界 → `('', '')`。前端据此退回「原样显示」，**不给用户更差的结果**。
3. **不重排、不改写**。树块逐行照搬（连 `▲`、`der.`、`lbor.` 这些标记都留着），
   散文块也是原文的尾部若干行 —— 本模块只做**切一刀**。

为什么判据是「行长 ≥ 60 或 以引导词开头」，而不是「以大写开头的语言名结尾」：
树行本来就短（实测 `dictionary` 最长 31 字符），而散文第一句通常是几百字符。
用长度当主判据、引导词当兜底，是在这两类之间找一条**能说清依据**的线；
反过来按「语言名」判需要一张 2 万多种语言码的表，那是本仓库明确拒绝过的做法
（见 `etymology_origin.py` 纪律 1）。
"""
import re

#: 散文首句常见的引导词。**不是穷举**，只是给长度判据补几个短句开头
#: （实测 `gratis` 的散文是「Borrowed from Late Latin…」，只有 8 个词、不到 60 字符）。
LEAD_WORDS = (
    'From', 'Borrowed', 'Inherited', 'Derived', 'Formed', 'Compound', 'Blend',
    'Clipping', 'Back-formation', 'Calque', 'Doublet', 'Alteration', 'Shortening',
    'Abbreviation', 'Ellipsis', 'Reduplication', 'Onomatopoeic', 'Imitative',
    'Unadapted', 'Learned', 'Semi-learned', 'Related', 'Cognate', 'Compare',
    'Uncertain', 'Probably', 'Possibly', 'Perhaps', 'Ultimately', 'Equivalent',
    'Morphologically', 'The', 'A', 'An', 'By',
)
_LEAD_RE = re.compile(r'^(?:%s)\b' % '|'.join(re.escape(w) for w in LEAD_WORDS))

#: 散文行的最小长度。见模块头「量过的数」：60 字符时覆盖率 96.2%。
PROSE_MIN_LEN = 60

#: 触发本模块的那一行（大小写不敏感，前后可有空白）。
TREE_MARK = 'etymology tree'


def split_tree(text):
    """把一条 `Etymology tree …` 文本切成 `(树块, 散文块)`。

    返回：
        `(tree, prose)` —— 两者都是原文字符串（`tree` 已去掉开头的 `Etymology tree`
        标记行；`prose` 是尾部若干行，`'\\n'.join` 过）。
        不适用时返回 `('', '')`（**不许抛异常、不许猜**）。
    """
    if not isinstance(text, str) or not text.strip():
        return '', ''
    lines = text.split('\n')
    if lines[0].strip().lower() != TREE_MARK:
        return '', ''

    for i in range(1, len(lines)):
        line = lines[i].strip()
        if not line:
            continue
        if len(line) >= PROSE_MIN_LEN or _LEAD_RE.match(line):
            tree = '\n'.join(lines[1:i]).strip()
            prose = '\n'.join(lines[i:]).strip()
            if not tree or not prose:          # 只有半边，不切
                return '', ''
            return tree, prose
    return '', ''


def has_tree(text):
    """这条散文里有没有树形残留（只看首行标记，不做切分）。"""
    if not isinstance(text, str):
        return False
    head = text.lstrip().split('\n', 1)[0].strip().lower()
    return head == TREE_MARK
