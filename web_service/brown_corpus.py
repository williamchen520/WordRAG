#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Brown 语料的**唯一**读取实现（V11.36）

为什么要有这个模块（三件事，都是实测出来的，不是设计洁癖）：

1. **`brown.zip` 是带词性标注的 Brown**：`The/at Fulton/np-tl County/nn-tl …`。
   V11.36 之前 `word_family.py::count_words()` 用 `[A-Za-z]+` 在整行原文上 `findall`，
   于是 `Fulton/np-tl` 被切成 `Fulton` + `np` + `tl` 三个「词」，而只保留全小写的策略
   正好把 `np` / `tl` 全留下了 —— `word_freq` 表里频次**第一**的「词」是 `nn`（169,970 次，
   比 `the` 的 62,946 还高），`in` 被算成 142,488（真值 19,726）。
2. **zip 里不只有语料**：500 个 `ca01` 式语料文件之外还有 `CONTENTS` / `cats.txt` / `README`
   三个元数据文件（索引用词、授权声明、分类说明）。旧实现把它们一起数了，
   `words` / `quotes` / `permission` / `typographical` 这些词凭空多出几百次。
3. **搭配统计需要句子边界和词性**，旧实现两者都不产出。

所以「怎么读 brown.zip、怎么切 token、词性怎么归一」只在这里实现一次；
`web_service/word_family.py`（词频）与 `data_processing/build_collocations.py`（搭配）
都 import 它（铁律 1：同一件事只许一份实现）。

**同一份规则现在也管第二个语料：OANC**（见下方「OANC」一节）。原因是：只要在别处
新起一个 XCES 解析器、或第二张 PTB 映射表，就会出现两把尺子 —— 那正是 V11.36 之前
`word_freq` 里 `nn` 排第一那种事故的源头。

标签归一：Brown 的 475 种原始标签带三层修饰 —— `fw-` 前缀（外来词）、`-tl`（标题大小写）、
`-hl`（标题行）、`-nc`（未大写），以及 `a+b` 复合（一个 token 顶两个词性）。
归一后剩下的基础词性才是能用的。
"""
import bisect
import os
import re
import zipfile

# 真实语料文件的命名：brown/ca01 … brown/cr09（两个小写字母 + 两位数字）。
# 用命名而非黑名单，是因为黑名单每次加文件都得改代码，而命名规律是语料自带的。
TEXT_FILE_RE = re.compile(r'^[a-z]{2}\d{2}$')

_TAG_SUFFIXES = ('-hl', '-nc', '-tl')

# 实词（能当搭配词的词性）。虚词不列 —— 它们由「不在表内」自然排除，
# 而不是靠一份手写停用词表（停用词表会是第二个需要维护的清单）。
CONTENT_POS = frozenset((
    'nn', 'nns', 'np', 'nps', 'nr', 'nrs',           # 名词（含专名）
    'jj', 'jjr', 'jjs', 'jjt',                        # 形容词
    'vb', 'vbd', 'vbg', 'vbn', 'vbz',                 # 动词
    'rb', 'rbr', 'rbt', 'ql', 'qlp',                  # 副词 / 修饰语
))

# Brown 基础词性 → 中文标签。**只此一份**：前端不存任何中文（铁律 12），
# 接口把 label 一起下发。表外的词性返回 None，由调用方决定怎么显示，不猜。
POS_LABEL = {
    'nn': '名词', 'nns': '名词复数', 'np': '专名', 'nps': '专名复数',
    'nr': '专名', 'nrs': '专名复数',
    'jj': '形容词', 'jjr': '形容词比较级', 'jjs': '形容词最高级', 'jjt': '形容词',
    'vb': '动词原形', 'vbd': '动词过去式', 'vbg': '动词现在分词',
    'vbn': '动词过去分词', 'vbz': '动词第三人称单数',
    'rb': '副词', 'rbr': '副词比较级', 'rbt': '副词最高级',
    'ql': '程度副词', 'qlp': '程度副词',
    'in': '介词', 'rp': '小品词', 'to': '不定式标记',
    'at': '冠词', 'dt': '限定词', 'cc': '并列连词', 'cs': '从属连词',
    'ppss': '人称代词', 'pps': '人称代词', 'pp$': '物主代词', 'pp$$': '物主代词',
    'ppo': '宾格代词', 'ppl': '反身代词', 'ppls': '反身代词', 'pn': '不定代词',
    'md': '情态动词', 'be': 'be 动词', 'bed': 'be 动词过去式', 'bedz': 'be 动词',
    'beg': 'be 动词', 'bem': 'be 动词', 'ben': 'be 动词过去分词',
    'ber': 'be 动词', 'bez': 'be 动词',
    'hv': 'have 助动词', 'hvd': 'have 助动词', 'hvg': 'have 助动词',
    'hvn': 'have 助动词', 'hvz': 'have 助动词',
    'do': 'do 助动词', 'dod': 'do 助动词', 'doz': 'do 助动词',
    'cd': '数词', 'od': '序数词', 'ap': '形容词', 'abn': '形容词',
    'uh': '感叹词', 'ex': '存在词 there',
    'wdt': '疑问限定词', 'wp$': '疑问物主词', 'wpo': '疑问代词',
    'wps': '疑问代词', 'wrb': '疑问副词', 'wql': '疑问程度词',
}


def pos_label(base):
    """Brown 基础词性 → 中文。**表外返回 None**（不返回英文标识符当标签）。"""
    return POS_LABEL.get(base)


def pmi(c_pair, f_a, f_b, n_tok, window):
    """窗口共现的 PMI（bit）。`P(a,b)=c/(N·2W)`、`P(a)=f_a/N` —— **两边同单位**。

    ⚠️ **全仓库只此一份**（V11.45 从 `data_processing/build_collocations.py` 搬过来）：
    共现网络（V11.45）要在**查询时**对「无向边的合计次数」重算 PMI，
    而查询层不能 import `data_processing/`（构建脚本不属于运行时依赖）。
    搬到这里之后，构建侧 `bc.pmi(...)`、查询侧 `brown_corpus.pmi(...)`
    用的是同一个函数 —— 否则「建库时的 PMI」和「查网络时的 PMI」会是两个数。
    """
    import math
    if c_pair <= 0 or f_a <= 0 or f_b <= 0:
        return 0.0
    return math.log((c_pair / float(n_tok * 2 * window)) /
                    ((f_a / float(n_tok)) * (f_b / float(n_tok))), 2)

# 标注语料的判定门槛：一行里 >= 90% 的 whitespace token 带 `/` 就当标注语料。
_TAGGED_RATIO = 0.9

# 纯文本分支的切词正则 —— 与 V11.36 之前 `word_family._TOKEN_RE` 一模一样，
# 保留它是为了不改变 `count_words('The port is Port.')` 这类既有调用点的语义
# （句子末尾的 `port.` 必须切成 `port`，而不是留下一个带句号的词形）。
_WORD_RE = re.compile(r"[A-Za-z]+(?:'[a-z]+)?")

# 语料 token 的**形态**门槛：纯字母，允许词内撇号与连字符（`let's` / `export-import`）。
# 为什么需要它：Brown 里有一批「不是词」的 token —— `$1,000` / `80%` / `b-52` /
# `3,000-foot` / `10-year-old`。它们有字母也有数字，`is_punct()` 判不掉，
# 于是会以「搭配词」的身份混进结果（实测 148,908 行里有一批 count=2 的这类噪声）。
# 判据放在这里而不是各个消费方，是因为「什么算语料里的一个词」只该有一份定义。
_WORD_SHAPE = re.compile(r"^[a-z]+(?:['\-][a-z]+)*$")


def is_word(word):
    """token 形态是否算一个「词」（小写判定，调用方传小写形式）。"""
    return bool(_WORD_SHAPE.match(word))


def norm_tag(raw):
    """Brown 原始标签 → 基础词性。

    `fw-at+nn-tl` → `at`；`jj$-tl` → `jj`；`ber*-nc` → `ber`。
    **表外原样返回**（调用方自己决定要不要用），不猜、不抛。
    """
    t = raw or ''
    if t.startswith('fw-'):
        t = t[3:]
    t = t.split('+')[0]
    changed = True
    while changed:
        changed = False
        for suf in _TAG_SUFFIXES:
            if t.endswith(suf):
                t = t[:-len(suf)]
                changed = True
    return t.rstrip('$*')


def is_punct(word):
    """没有任何字母数字的就是标点（Brown 里标点的「词」是 `.` `,` `--` `''` 这类）。"""
    for ch in word:
        if ch.isalnum():
            return False
    return True


def tokenize(text):
    """把一段文本切成 `(word, tag_or_None)`。

    **自动识别**标注语料与纯文本：同一行里 >=90% 的 token 含 `/` 才按 `word/tag` 拆。
    这样 `count_words('The port is Port.')` 这类纯文本调用保持原语义
    （`tests/test_word_family.py` 第 7 节就是照这个语义写的），
    而语料文件走标注分支。
    """
    if not text:
        return
    toks = text.split()
    if not toks:
        return
    n_tagged = 0
    for t in toks:
        if '/' in t:
            n_tagged += 1
    tagged = (n_tagged / float(len(toks))) >= _TAGGED_RATIO
    if not tagged:
        for m in _WORD_RE.findall(text):
            yield m, None
        return
    for t in toks:
        if '/' not in t:
            # 标注语料里偶尔的游离 token（页眉、元数据行）：当纯文本词处理，不整段丢
            for m in _WORD_RE.findall(t):
                yield m, None
            continue
        w, tag = t.rsplit('/', 1)
        if w:
            yield w, tag


def iter_sentences(zip_path=None, keep_case=False, include_meta=False):
    """流式产出每一「句」的 token 列表 —— Brown 一行是一句。

    `keep_case=True`：保留原大小写（词频表要用它执行「只数全小写形式」的策略，
    那是「这不是专有名词」的便宜证据，见 `word_family.count_words` 的注释）。
    `include_meta=True`：连 `CONTENTS` / `cats.txt` / `README` 一起读
    —— **只给测量脚本复现旧行为用**，正式流程一律不读。
    """
    path = zip_path or default_zip()
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.endswith('/'):
                continue
            if not include_meta and not TEXT_FILE_RE.match(name.rsplit('/', 1)[-1]):
                continue
            text = z.read(name).decode('latin-1', 'ignore')
            for line in text.split('\n'):
                toks = []
                for w, tag in tokenize(line):
                    if not w or is_punct(w) or not is_word(w.lower()):
                        continue
                    toks.append((w if keep_case else w.lower(), norm_tag(tag) if tag else None))
                if toks:
                    yield toks


def corpus_files(zip_path=None, include_meta=False):
    """列出会被当成语料读的文件名（测量与守卫要拿它和 zip 对账）。"""
    path = zip_path or default_zip()
    with zipfile.ZipFile(path) as z:
        out = []
        for name in z.namelist():
            if name.endswith('/'):
                continue
            if not include_meta and not TEXT_FILE_RE.match(name.rsplit('/', 1)[-1]):
                continue
            out.append(name)
        return out


def default_zip():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'sources', 'brown.zip')


# ===========================================================================
# OANC（Open American National Corpus，XCES 格式）
# ===========================================================================
#
# **为什么接它**（数字都是实测，出处 `docs/ANC_RESEARCH.md`）：Brown 是 1961 年的
# 99.8 万真词，`collocations.db` 建在它上面，前 1 万常用词里只有 **64.71%** 能凑出
# target。OANC 是 2000 年代的 **14,516,037 真词 / 8,826 篇**，同一把尺子下把这个数
# 提到 **88.25%**（前 2 万 40.21% → 81.60%）。
#
# **它和 Brown 有三处结构上的不一样，每一处都单独踩过**：
#
#   1. **token 里没有词形**。`-hepple.xml` 的 `<struct type="tok">` 只有 `from`/`to`
#      **字符**偏移，加 `base`（原形）与 `msd`（PTB 词性）。词形必须回 `.txt` 原文切。
#      而且偏移是**字符不是字节** —— 实测含多字节字符的文件：按字节切 327 个对不上，
#      按字符切 131 个（对不上的不是「差不多」）。
#   2. **句子层有两种 type**。书面 `type="s"`，口语（Switchboard / Charlotte）`type="u"`。
#      只认 `u` 会让「token 落在句内」从 **97.46% 掉到 19.35%**，**且不报错**。
#   3. **词性是 Penn Treebank**，本模块判定用的却全是 Brown 小写标签。二者之间必须有
#      一张映射表，而这张表只许存在这一份。
#
# **两张标签体系不是一一对应**（这是接 OANC 真正的隐性代价，不是洁癖）：
# Brown 有一批 Brown 专属标签把高频虚词从实词里摘出去 —— `do` / `be`*` / `hv`* /
# `ql` / `ap` / `md`。PTB **没有**这些区别，`do` 就是 `VBP`、`have` 就是 `VB`。
# 所以 PTB 语料合进来之后，`do` / `have` / `be` 这类词会**重新变成 target**（它们在大
# 多数学习者词典里本来就有搭配条目）。这是口径变化，不是脏数据 —— 允许它，但必须：
#   ① 映射表写明哪些 PTB 标签落到了哪个 Brown 标签（下面 `PTB_TO_BROWN` 的注释）；
#   ② 把这个变化造成的 target 增量**报数**（`tests/measure_oanc_scenarios.py`）。
#
# **PTB 会把屈折附属词切开**（`it's` → `it` + `'s`，`don't` → `do` + `n't`），
# 而 **Brown 不切**（`don't` 在 Brown 里就是一个 token —— 实测 Brown 有
# `don't` 489 次 / `didn't` 401 次 / `can't` 169 次）。所以这两个语料对同一句话的
# token 形状不一样，必须处理，否则 OANC 会凭空多出一类 Brown 根本没有的 token：
#
#   R1 **`n't` 合回前一个 token**（`do` + `n't` → `don't`） —— 还原成 Brown 的形状。
#      ❗早期注释写的是「clitic 的形状通不过 `is_word()`，会自然剔除」，**这句是错的**：
#      `is_word()` 要求撇号**前后**都有字母，`'s` 确实过不了，但 `n't` 撇号前有一个 `n`，
#      **恰好满足**。于是 `n't` 以「词」的身份进了搭配表 5,006 行（`do→n't` 4,289 /
#      `does→n't` 2,412 / `did→n't` 1,998），而 Brown 侧一条都没有。教训：形状规则的
#      **边界情况要用数据验，不要在脑子里推**。
#      ⚠️ 这条规则**只能加在 OANC 一侧**（见 `iter_sentences_oanc`）：Brown 里本来就没被
#      切开，加上去会把 `don't` 这些正经词删掉。
#
#   R2 **单字母只在被空白包围时才算词**。OANC 里有大量缩写/代号的残渣：
#      `U.S.` / `P.S.` / `e.g.` / `i.e.` / `P.P.S.` / `K.A.U.` / `19th C` / `C(FE):`，
#      以及被撇号切开的所有格残留（`’s` → `s` 11,056 次）。它们**全都**跟非空白字符
#      紧挨着；而真正当单词用的单字母只有 `a` 和 `I`，前后必然是空白。
#      判据落在**字符邻接**上而不是字母黑名单上 —— 我们恰好有字符偏移（坑 1），用它。
#      ⚠️ 同样只在 OANC 一侧生效：Brown 的 `c=121` / `b=105` / `t=77` 是它自己的旧问题，
#      量很小（旧库里 `s` 7 行 / `c` 36 行 / `u` 2 行），改它会破坏「Brown 逐项可复现」。
#
_OANC_TEXT_RE = re.compile(r'\.txt$')

# XCES：token 只有 from/to，**词形要回 .txt 切**（坑 1）
_OANC_TOK_RE = re.compile(
    r'<struct\s+type="tok"\s+from="(\d+)"\s+to="(\d+)"\s*>(.*?)</struct>', re.S)
_OANC_MSD_RE = re.compile(r'name="msd"\s+value="([^"]*)"')
_OANC_BASE_RE = re.compile(r'name="base"\s+value="([^"]*)"')
# 句子层：书面 "s" / 口语 "u" —— **两个都得认**（坑 2）
_OANC_SENT_RE = re.compile(r'<struct\s+type="([su])"\s+from="(\d+)"\s+to="(\d+)"\s*>')


def default_oanc_zip():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, 'data', 'sources', 'OANC-1.0.1-UTF8.zip')


def ptb_to_brown(tag):
    """Penn Treebank → Brown 基础词性（坑 3）。**表外返回 None**，不猜。

    只登记「PTB 与 Brown 确实指同一件事」的那些：名词 / 动词 / 形容词 / 副词 /
    介词 / 小品词 / 不定式标记 —— 它们正好覆盖 `TARGET_POS` 与 `COLLOC_POS`。
    剩下的 PTB 标签（`DT` `PRP` `MD` `CC` `CD` `POS` `UH` …）返回 `None`，
    与 Brown 里「不为实词」的处理方式一致（Brown 那边会留下 `at`/`ppss`/`md` 原标签，
    PTB 这边没得留，因为 PTB 标签混进 Brown 的表里会被当成 Brown 标签）。

    ⚠️ `VBP → vb` 是**有损**的：`do` / `have` / `be` 在 Brown 里有专属标签
    （`do` / `hv` / `be`），PTB 里统统是 `VBP`。转写成 `vb` 意味着这层信息丢了 ——
    丢就丢了，但**要写进 `collocations.db` 的 meta**，不许悄悄过去（规则 30）。
    """
    return PTB_TO_BROWN.get(tag)


PTB_TO_BROWN = {
    # 名词：PTB 与 Brown 一一对应
    'NN': 'nn', 'NNS': 'nns', 'NNP': 'np', 'NNPS': 'nps',
    # 动词：VBP（非三单现在时）在 Brown 里可能被拆成 do/hv/be，**这里统一退成 vb**
    'VB': 'vb', 'VBD': 'vbd', 'VBG': 'vbg', 'VBN': 'vbn', 'VBP': 'vb', 'VBZ': 'vbz',
    # 形容词：PTB 没有 Brown 的 jjt（泛指形容词），不虚构
    'JJ': 'jj', 'JJR': 'jjr', 'JJS': 'jjs',
    # 副词：Brown 的最高副词是 rbt（PTB 用 RBS 表达同一件事）
    'RB': 'rb', 'RBR': 'rbr', 'RBS': 'rbt',
    # 介词 / 小品词 / 不定式标记：搭配合词要留着它们（`happy with` / `set up`）
    'IN': 'in', 'TO': 'to', 'RP': 'rp',
}


def oanc_genre_of(txt_name):
    """从 zip 内路径取 `(mode, genre)`：`OANC/data/written_1/journal/...` → `('written_1','journal')`。

    路径不足两级的返回 `None`（全库只有 **2 篇**这种残篇，它们同时缺 `-hepple.xml`，
    走不到这一步；返回 `None` 而不是猜）。

    **这张体裁表不写常量** —— 体裁是源数据自带的，写常量就是手抄第二份清单（铁律 1）。
    """
    parts = txt_name.replace('\\', '/').split('/')
    for i, p in enumerate(parts):
        if p == 'data' and i + 2 < len(parts):
            return parts[i + 1], parts[i + 2]
    return None


def is_written_genre(genre):
    """`(mode, genre)` 是否书面。口语 = `spoken/*`（Switchboard 电话 + Charlotte 面谈）。"""
    return bool(genre) and genre[0].startswith('written')


def oanc_documents(zip_path=None):
    """列出 zip 里的**语料**文档（`.txt` 路径）。

    ⚠️ **按路径规律筛，不按黑名单**：zip 根目录下有 `readme.txt` / `license.txt` 两个非语料文件，
    它们没有 `-hepple.xml`（它们是 Slate 原文的免责声明，来自 journal 那批文件里带的那份）。
    判定用 `oanc_genre_of()`（必须落在 `data/<mode>/<genre>/` 下），与 Brown 用 `TEXT_FILE_RE`
    的思路一致 —— 靠目录结构而不是背一份「不要读的文件」清单（清单手抄就要维护两份，铁律 1）。
    """
    path = zip_path or default_oanc_zip()
    with zipfile.ZipFile(path) as z:
        return sorted(n for n in z.namelist()
                      if _OANC_TEXT_RE.search(n) and oanc_genre_of(n) is not None)


def oanc_missing(zip_path=None):
    """缺件清单：`[(txt_path, 缺什么)]`。

    **「跳过」必须能被守卫看见**：一篇 `-hepple.xml` 缺失的文档没法读词性和偏移，
    `iter_sentences_oanc()` 只能跳过。跳过多少由这里独立报数，而不是让调用方
    「发现句子少了」才知道（铁律 2：隐藏必须报数）。
    """
    path = zip_path or default_oanc_zip()
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
    out = []
    for n in oanc_documents(path):
        stem = n[:-len('.txt')]
        for piece, why in ((stem + '-hepple.xml', 'hepple（词形偏移/词性）'),
                           (stem + '-s.xml', 's（句子边界）')):
            if piece not in names:
                out.append((n, why))
    return out


def load_oanc_document(zf, txt_name):
    """读一篇：`(text, [(from, to, surface, base, msd)], [(start, end)])`。

    偏移是**字符**（坑 1），所以切片对象是解码后的 `str`，不是 bytes。
    句子边界两种 type 都收（坑 2）；两个序列都按起点排序，方便后面二分。
    """
    stem = txt_name[:-len('.txt')]
    text = zf.read(txt_name).decode('utf-8', 'replace')
    hep = zf.read(stem + '-hepple.xml').decode('utf-8', 'replace')
    sent = zf.read(stem + '-s.xml').decode('utf-8', 'replace')
    toks = []
    for a, b, body in _OANC_TOK_RE.findall(hep):
        m = _OANC_MSD_RE.search(body)
        k = _OANC_BASE_RE.search(body)
        toks.append((int(a), int(b),
                     k.group(1) if k else '', m.group(1) if m else ''))
    toks.sort()
    spans = sorted((int(a), int(b)) for _t, a, b in _OANC_SENT_RE.findall(sent))
    return text, toks, spans


def is_oanc_clitic(surface):
    """PTB 切出来的否定附属词？（R1）**必须精确等于 `n't`**，大小写不敏感。

    ❗不能写成 `endswith("n't")`：那样 Brown 的 `don't` / `didn't` / `can't` / `won't` /
    `shan't` / `ain't` 全会被判成附属词 —— 它们是**完整的词**（Brown 里 `don't` 出现
    489 次），会被整批删掉。自检第 ④ 组专门钉这条。教训：形状的**否定写法**（affixed
    vs 独立 token）不能用后缀匹配，因为后者是前者的子串。

    PTB 的标准做法是 `don't` → `do` + `n't`，所以孤儿 token 永远是 `n't` 这一个样子；
    别的附属词（`'s` / `'ve` / `'ll`）形状上都过不了 `is_word()`（撇号前没有字母），
    不需要单独判。
    """
    return surface.lower() == "n't"


def is_oanc_fragment(text, frm, to):
    """单字母 token 是不是「缩写残渣」（R2）—— 判据是**字符邻接**，不是字母黑名单。

    判据：单字母只有在**前后都被空白或文本边界包围**时才可能是真正的单词（`a` / `I`）。
    凡是一侧紧挨着非空白字符的，都是 `U.S.` / `P.S.` / `e.g.` / `19th C` / `’s` 的碎片。

    这是**形态判据不是字母黑名单**：不区分 `s` 和 `a`，只看它们在原文里挨着什么。
    """
    prev_ch = text[frm - 1] if frm > 0 else ' '
    next_ch = text[to] if to < len(text) else ' '
    return not (prev_ch.isspace() and next_ch.isspace())


def iter_sentences_oanc(zip_path=None, written_only=False, keep_case=False,
                        include_missing=False):
    """流式产出 OANC 的每一「句」—— 与 `iter_sentences()` **同形状**：`[(词形小写, Brown词性或None), ...]`。

    `written_only=True`：跳过 `spoken/*`（Switchboard 电话转写 3.13M 词里 `uh` 83,104 /
    `yeah` 45,925 / `um` 37,134 / `you know` 35,738，见 `docs/ANC_RESEARCH.md` §6）。
    `include_missing=False`：缺 `-hepple.xml` / `-s.xml` 的篇直接跳过 —— 数量由
    `oanc_missing()` 报给守卫，这里不 print（生产模块不往 stdout 写东西）。
    """
    path = zip_path or default_oanc_zip()
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for txt_name in oanc_documents(path):
            stem = txt_name[:-len('.txt')]
            if stem + '-hepple.xml' not in names or stem + '-s.xml' not in names:
                if include_missing:
                    raise KeyError('缺标注文件（先查 oanc_missing()）：%s' % txt_name)
                continue
            if written_only and not is_written_genre(oanc_genre_of(txt_name)):
                continue
            text, toks, spans = load_oanc_document(z, txt_name)
            starts = [s for s, _e in spans]
            cur = []
            cur_i = None                      # 当前句子序号；None = 本 token 不在任何句子里
            for frm, to, _base, msd in toks:
                if frm >= len(text):
                    continue
                # 归属：**按 token 起点**落在哪个句子区间（与调研期口径逐行一致）
                i = bisect.bisect_right(starts, frm) - 1
                if i < 0 or frm >= spans[i][1]:
                    i = None
                if i != cur_i:
                    if cur:
                        yield cur
                    cur = []
                    cur_i = i
                if i is None:
                    continue
                surface = text[frm:to]
                low = surface.lower()
                # R1：PTB 切开的否定附属词合回前一个 token（`do`+`n't` → `don't`），
                #     还原成 Brown 的形状。句首孤立出现（前面没有可合并的）则丢弃。
                if is_oanc_clitic(surface):
                    if cur:
                        prev_w, prev_t = cur[-1]
                        merged = prev_w + surface
                        cur[-1] = ((merged if keep_case else merged.lower()),
                                   prev_t)
                    continue
                if not low or is_punct(low) or not is_word(low):
                    continue
                # R2：缩写残渣（`U.S.` / `P.S.` / `e.g.` / `’s` 切剩的单字母）
                if len(low) == 1 and is_oanc_fragment(text, frm, to):
                    continue
                cur.append((low if not keep_case else surface,
                            ptb_to_brown(msd)))
            if cur:
                yield cur


def union_sources(brown_zip=None, oanc_zip=None, written_only=True,
                  keep_case=False):
    """`[(语料名, 句子流工厂)]` —— **「用哪些语料」只有这一份清单**（规则 1）。

    zip 不存在就**不进清单**（缺语料要降级，但不许假装用了）：清单会明显变短，
    报数、守卫、测量脚本一眼都能看出来。

    ⚠️ 与 `build_collocations.corpora_factory` 不是同一件事：那边必须**分语料**记账
    （target 资格按语料分别投票），这里只给「不需要分语料」的调用方（词频表）。
    """
    out = []
    b = brown_zip or default_zip()
    if os.path.exists(b):
        out.append(('brown', lambda: iter_sentences(b, keep_case=keep_case)))
    o = oanc_zip or default_oanc_zip()
    if os.path.exists(o):
        out.append(('oanc', lambda: iter_sentences_oanc(o, written_only, keep_case)))
    return out


def iter_sentences_union(brown_zip=None, oanc_zip=None, written_only=True,
                         keep_case=False, extra_factory=None):
    """Brown + OANC 的句子流。`extra_factory` 用于测试注入（替换掉 OANC 那一支）。

    ⚠️ 旧签名把同一个 `zip_path` 同时喂给 Brown 和 OANC —— 传 OANC 的路径会让
    Brown 去打开一个 334 MB 的 OANC 包。分语料的两条路径必须分开。
    """
    import itertools
    if extra_factory is not None:
        b = brown_zip or default_zip()
        return itertools.chain(iter_sentences(b, keep_case=keep_case), extra_factory())
    return itertools.chain(*[f() for _n, f in union_sources(
        brown_zip, oanc_zip, written_only, keep_case)])


def _self_test_oanc():
    """OANC 分支的自检 —— 三条形态全踩过的才写进来。"""
    ok = 0

    # ① 词性映射：转出来的必须是真 Brown 标签，且 PTB 的虚词标签不许混进来
    assert ptb_to_brown('NN') == 'nn' and ptb_to_brown('VBZ') == 'vbz'
    assert ptb_to_brown('RBS') == 'rbt' and ptb_to_brown('VBP') == 'vb'
    # 表外的 PTB 标签返回 None（不是原样透传 —— PTB 标签混进 Brown 表会被误认）
    assert ptb_to_brown('DT') is None and ptb_to_brown('UH') is None
    assert ptb_to_brown('MD') is None and ptb_to_brown('PRP') is None
    ok += 1

    # ② 体裁解析：从路径取，**不靠常量表**
    assert oanc_genre_of('OANC/data/written_1/journal/slate/1/A.txt') == (
        'written_1', 'journal')
    assert oanc_genre_of('OANC/data/spoken/telephone/swb/A.txt') == (
        'spoken', 'telephone')
    assert oanc_genre_of('loose.txt') is None
    assert is_written_genre(('written_2', 'technical'))
    assert not is_written_genre(('spoken', 'telephone'))
    assert not is_written_genre(None)
    ok += 1

    # ③ 正则能认出**两种**句子 type —— 只认 "u" 会让句内 token 从 97.46% 掉到 19.35%
    fake = ('<struct type="s" from="0" to="5">'
            '<struct type="u" from="10" to="20">')
    assert sorted(_OANC_SENT_RE.findall(fake)) == [('s', '0', '5'), ('u', '10', '20')], \
        _OANC_SENT_RE.findall(fake)
    # token 正则要取到偏移 —— 词形就在原文里按这两个数切出来
    ft = '<struct type="tok" from="0" to="3"><f name="msd" value="NN"/></struct>'
    got = _OANC_TOK_RE.findall(ft)
    assert got and got[0][0] == '0' and got[0][1] == '3', got
    ok += 1

    # ④ R1 clitic：`n't` 必须被认出来，而 Brown 的完整写法 **`don't` 不许被认出来**
    #    —— 这条规则加错地方（比如塞进共享的 is_word）Brown 就废了。
    assert is_oanc_clitic("n't") and is_oanc_clitic("N'T")
    # 反向（这条更要紧）：Brown 里**完整的词**一个都不许被判成附属词 ——
    # 写 endswith 就会在这里翻车，实测 Brown 有 don't 489 / didn't 401 / can't 169 次。
    for whole in ("don't", "didn't", "can't", "won't", "shan't", "ain't",
                  "wasn't", "couldn't", "wouldn't", "doesn't", "shouldn't"):
        assert not is_oanc_clitic(whole), '把整词判成了附属词：%r' % whole
    assert not is_oanc_clitic("'s") and not is_oanc_clitic('cannon')
    ok += 1

    # ⑤ R2 碎片判据：下面六种上下文都是实测数据里出现过的形状。
    #    反向那条更重要 —— 被空白包围的单字母（`a` / `I`）**必须保留**。
    T = 'the U.S. and e.g. item'
    #            ^0123456789...
    frags = [(T.index('U'), T.index('U') + 1),      # U 后紧跟 '.'
             (T.index('.S') + 1, T.index('.S') + 2),  # S 前后都是 '.'
             (T.index('e.g.'), T.index('e.g.') + 1),  # e 后紧跟 '.'
             (T.index('g.'), T.index('g.') + 1)]      # g 前后都是 '.'
    for a, b in frags:
        assert is_oanc_fragment(T, a, b), '碎片没认出来：%r' % T[a:b]
    # 反向：正常单词用法必须放过 —— 不验这条，判据就可能把 `a` / `I` 整词删掉
    ok_text = 'take a look at what I said'
    for letter in ('a', 'I'):
        a = ok_text.index(' ' + letter + ' ') + 1
        assert not is_oanc_fragment(ok_text, a, a + 1), \
            '把正经单词判成了碎片：%r' % letter
    ok += 1

    print('OANC 自检通过：%d 组（PTB→Brown 映射 / 体裁解析 / 句子层双 type / '
          'clitic / 碎片判据）' % ok)


def _self_test():
    """自检：这五条都是曾经错过的形态，不是想出来的。"""
    ok = 0

    # ① 标注语料：标签不许被当成词
    toks = list(tokenize('The/at Fulton/np-tl County/nn-tl said/vbd'))
    assert toks == [('The', 'at'), ('Fulton', 'np-tl'), ('County', 'nn-tl'), ('said', 'vbd')], toks
    ok += 1

    # ② 纯文本：不按 `/` 拆（旧语义），句末句号仍要切掉
    toks = list(tokenize('The port is Port.'))
    assert [t[0] for t in toks] == ['The', 'port', 'is', 'Port'], toks
    ok += 1

    # ③ 标签归一
    assert norm_tag('np-tl') == 'np'
    assert norm_tag('fw-at+nn-tl') == 'at'
    assert norm_tag('jj$-tl') == 'jj'
    assert norm_tag('ber*-nc') == 'ber'
    assert norm_tag('pp$$') == 'pp'
    ok += 1

    # ④ 标点判定
    assert is_punct('--') and is_punct("''") and not is_punct('nn')
    ok += 1

    # ⑤ 形态门槛：带数字的不是词（Brown 里有 `$1,000` / `b-52` / `80%`）
    assert is_word('port') and is_word("let's") and is_word('export-import')
    assert not is_word('$1,000') and not is_word('b-52') and not is_word('80%')
    assert not is_word('3,000-foot') and not is_word('u.s.')
    ok += 1

    # ⑥ 只读真实语料文件：zip 里 503 个非目录条目 → 500 个
    names = corpus_files()
    assert len(names) == 500, len(names)
    assert all(TEXT_FILE_RE.match(n.rsplit('/', 1)[-1]) for n in names)
    ok += 1

    print('自检通过：%d 组（标注 / 纯文本 / 标签归一 / 标点 / 形态门槛 / 文件筛选）' % ok)


if __name__ == '__main__':
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    _self_test()
    _self_test_oanc()
