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

标签归一：Brown 的 475 种原始标签带三层修饰 —— `fw-` 前缀（外来词）、`-tl`（标题大小写）、
`-hl`（标题行）、`-nc`（未大写），以及 `a+b` 复合（一个 token 顶两个词性）。
归一后剩下的基础词性才是能用的。
"""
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
