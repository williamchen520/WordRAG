#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AI 深度分析上下文（V11.49：6 个小库 + 词族库接入）守卫

为什么要有这个守卫：
在 V11.49 之前，**AI 只连了主库一个**，而这件事**不会报错**——
`ai_helper.py` 只是不 import 那几个模块，prompt 照常生成、回答照常返回，
用户在界面上看到的「数据库中没有相关信息」和「AI 偷懒」长得一模一样。

`tests/measure_ai_context.py` 分层抽样 120 词量出来的缺口（seed 20261018）：
小库里有 **3,671 条**事实 AI 一条都看不到，命中率
    ecdict 74.2% / wordfreq 70.0% / cmudict 68.3% / word_family 61.7%
    / collocations 54.2% / oewn 49.2% / polarity 20.0%
最刺眼的一条：主库 `definitions` 含中文 **0.00%**（前 4000 行实测），
而 ecdict 有 74.2% 的中文释义 —— AI 其实一直在自己翻译英文释义。

所以这个守卫盯三件事：
  §1 **接线**：7 个补充库真的被查了吗？关掉一个，它就**必须**从 prompt 里消失。
  §2 **报数**：显示条数 < 总数时必须出现「共 N 条，显示前 M 条」。
     静默截断是这个项目反复踩的坑（铁律 2）。
  §3 **不撒谎**：没给内容就**不许打印标题**（主库那边「词素切分」22.5% 空标题
     正是前车之鉴，见 `measure_ai_context.py` §D-1）；缺失的源必须写进
     【补充数据边界】。

外加两条自我保护：
  §4 **判据自检**：`_render_extra_sources` 是纯函数，直接喂假数据验它自己的
     上限与报数 —— 否则「全绿」可能只是因为真库恰好没触发截断。
  §5 **口径一致**：守卫读的字段名与 `ai_helper` 渲染时用的是同一批
     （不许守卫另写一套 `data['items']` —— 第一版 measure 脚本就栽在这）。
  §6 **词素切分不许空标题**：V11.50 体检查出主库那 22.5% 的空标题，
     根因是判据落在「容器是否非空」而不是「渲染出几行」。现在渲染与判据
     共用 `_render_morpheme_block`，§6 两头都盯（空的不许有标题、
     有的不许被写成缺失），并禁止旧判据的源码残留。
  §7 **只认真词素**：V11.51 把 kaikki 那 58 万行屈折 / 异体形式剔出去。
  §8 **不许有平凡切分**：V11.52 把 `three → three`、`gives → give`
     这类同义反复剔出去（单词素且就是该词本身或其屈折前的词干），
     并**只认屈折词尾、不认派生词尾** —— 认了派生词尾就会把
     `-acal → -ac` 这种真词素关系误剔掉。

后面几节都是「词素切分」段的**逐类清零**，一类一节：
  §9 占位符 `decision → … + -`（V11.53）/ §10 内部标记 `<id:occupation>`（V11.54）
  §11 英文释义 `agent-noun suffix`（V11.55）/ §12 逗号串 `-āx, -ācis`（V11.56）
  §13 **真词根后面挂着的注解** `*pel- (fold)` / `-en#etymology 4` / `-archy: rule`（V11.57）
  §14 **词源链**：涉及语言 / PIE 重建形式 / 直接来源（V11.58，三个字段名都是谎）

§15 换了个对象，但盯的是同一条铁律（「隐藏必须报数」）：
  **引用条目 `[n]` 被砍掉了多少**。`_build_citations` 每类只给 5 条、总共只给 20 条，
  以前**一个字都不说** —— 实测 300 个关系最多的词：能引用 195,665 条、只给 5,858 条，
  **真截断 97.0%**，且 **93.7% 的词至少有一个关系类型一条都没进**列表。
  AI 以为那就是全部，于是把「引用列表里没有」讲成「数据库里没有」。

用法：
    ./venv_rag/Scripts/python.exe tests/check_ai_context.py    # 15 节
"""
import inspect
import io
import json
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

from console_io import make_console_safe  # noqa: E402

make_console_safe()

PASS = [0]
FAIL = []


def check(cond, msg):
    if cond:
        PASS[0] += 1
    else:
        FAIL.append(msg)


def says(head):
    print('\n' + '=' * 74)
    print(head)
    print('=' * 74)


DATA = os.path.join(ROOT, 'data')
MAIN_DB = os.path.join(DATA, 'unified_db', 'vocabulary.db')
AI_SRC = os.path.join(ROOT, 'web_service', 'ai_helper.py')
API_SRC = os.path.join(ROOT, 'web_service', 'web_api.py')
# 「词素的书写形式」那套判据的唯一实现（DEBT-004：从 AIHelper 下沉，显示层
# relation_label 也用同一份）。原来钉在 ai_helper 源码上的几条断言，现在钉这里。
MORPH_SRC = os.path.join(ROOT, 'web_service', 'morph_shape.py')


def morph_src():
    return io.open(MORPH_SRC, encoding='utf-8').read()

# 与 ai_helper 里同一批键 —— 守卫不许另立一套名字
KEYS = ('ecdict', 'zipf', 'colloc', 'family', 'oewn', 'cmudict', 'polarity')

# 【补充数据】那一节的**整行开头**。用它当判据，而不是拿「【补充数据】」这四个字
# 去 grep —— 严格性总纲第 1 条的文本里也有这四个字，用后者当判据会恒真。
RENDERED_BLOCK_MARK = '\n【补充数据】（以下同样逐条来自本地数据库，'

# V11.50：「词素切分」段的夹具。两类都必须用**真库里实测过**的词：
#   空夹具 —— seed 20261018 抽样 120 词，这 6 个词有 etymology_detail 但
#     三个 morpholex 键一个都没有（旧判据会给它们打 22.5% 的空标题）。
#   有内容夹具 —— **只挑 morpholex 有数据的词**：kaikki 那批「词素」其实是
#     屈折变位表，等 V11.51 把它们剔掉后，只有 morpholex 的行还站得住。
#     （夹具不许选「下一版就会消失」的样本，否则守卫会突然失效。）
MORPH_EMPTY_WORDS = ('visuals', 'parapeted', 'technosceptics',
                     'duomining', 'untermeyer', 'underaids',
                     # V11.51：这 5 个词**只有 kaikki 的形态学记录**（屈折 / 异体形式），
                     # 剔掉假词素后它们就一条都不剩 —— 属于「该红的那一半」。
                     'healthcare', 'obamacare', 'regularizer', 'drugome',
                     'coguarantor')
# ⚠️ V11.52 换过一批：原来这儿的 `videos` / `programme` / `tweeted` / `gives`
#    在 V11.52 里**全部变成空的** —— 它们的数据本身就是平凡切分
#    （`videos → video`、`tweeted → tweet`，词素行 == 词干）。
#    V11.51 挑它们时只看见「morpholex 有数据」，没看见「那条数据是同义反复」。
#    → 挑夹具**不能只看「有没有数据」，还要看「那份数据下一版还站不站得住」**。
#    现在这批全是真真切分出来的多词素词（decide+ion、treat+ment、teach+er…）。
MORPH_FULL_WORDS = ('decision', 'treatment', 'helper', 'teacher',
                    'kindness', 'three')
# V11.51：kaikki 与真词素源**同时有记录**的词。
# 这些词最要紧：旧代码会给它们多打一行「kaikki 词素：…」，
# 且这行的内容根本不是词素（实测 `three → free/t'ree/thre`、`told → tolds`）。
# （`programme` 已挪走 —— 它 V11.52 之后整段是空的。）
MORPH_MIXED_WORDS = ('three', 'space', 'decision', 'ball', 'told',
                     'source', 'likely')
# V11.52：平凡 source 被剔掉之后**整段变空**的词
# （`gives → give`、`places → place`、`england → england`）。
MORPH_TRIVIAL_EMPTY = ('gives', 'places', 'seems', 'ways',
                       'england', 'states', 'began', 'went',
                       'stressed', 'branding', 'schooling', 'tags')
# V11.52：少了平凡行、但**仍留有真内容**的词（多为 PIE 词根链顶着）。
MORPH_TRIVIAL_KEPT = ('three', 'space', 'source', 'ball', 'told',
                      'media', 'won', 'standard', 'decision', 'treatment')
# V11.53：原本**只剩占位符 form** 的词（`rickshaw → -`、`'em → -`），
# 剔掉占位符后整段变空。⚠️ 夹具一样要能活过下一版：这批词在 morpholex 里
# **没有**词素记录（不像 `decision` 那样靠 decide+ion 顶着），
# 所以以后再剔别的类别也不会反过来把它们救回来。
MORPH_PH_EMPTY = ('rickshaw', "'em", "'prentice")
# V11.53：占位符剔掉之后**仍留真内容**的词（`decision → ine-pro + *kh₂eyd-`、
# `take` / `helper` / `biology` 的 PIE 词根链）。
MORPH_PH_KEPT = ('decision', 'take', 'helper', 'biology')
# V11.54：库里 form **带模板标记**、剥完之后**仍留有真内容**的词
# （`abactinal → ab-<id:away>` → `ab-`、`polar → la-lat:polāris + -ar<id:adjectival>`）。
# ⚠️ 夹具要能活过下一版：这批词剥完剩下的都是**有字母的真词素**，
# 不是「下一版会顺便剔掉的东西」—— 否则守卫会空转或误报。
MORPH_MARK_KEPT = ('abactinal', 'abampere', 'abaxial', 'polar', 'refusal',
                   'beatles', 'abasedly', 'abandonee')
# V11.54：morpholex 的**详情行**里 `<` 是它自己的括号记法
# （`切分={<pre<(sume)}`，`<` 标记前缀边界），**与本版的模板标记是两套记法** ——
# 剥标记时**不许连坐**到详情行。这批词专门盯这条。
MORPH_DETAIL_KEEP = ('presumed', 'irregular', 'prohibition', 'recall', 'refusal')
# V11.55：库里 form **带英文释义**、剔掉之后**仍留有真内容**的词
# （`dilapidate → -ate + dis-`（剔掉 `verb-forming suffix`）、
#   `carpenter → la-lat + cel-gau + …`（剔掉 `a two-wheeled carriage, coach, …`））。
# ⚠️ 夹具要能活过下一版：这批词剩下的是**带连字符的真词缀 / PIE 词根链**，
# 不是「下一版（括号释义 / `#etymology N` 锚点 / 语言码）会顺手剔掉的东西」。
# 特意**没选** `mat` —— 它剩下的 `probably from french -mat- …` 本身就是下一版的靶子。
MORPH_GLOSS_KEPT = ('dilapidate', 'carpenter', 'holstein', 'gurry', 'host',
                    'undulate', 'connate', 'verdure')
# V11.55：**只剩英文释义 form** 的词（`cobol → common business-oriented language`、
# `osl → object-source lighting`、`amoled → active matrix organic light-emitting diode`），
# 剔掉后整段变空。这批词在 morpholex 里**没有**词素记录（实测渲染后为空），
# 所以以后再剔别的类别也不会把它们救回来。
MORPH_GLOSS_EMPTY = ('vamachara', 'cobol', 'osl', 'dubstep', 'calamistrum',
                     'amoled')
# 守卫**自己**的期望值。不许直接循环被测代码的 MORPHEME_TYPES：
# 那样改坏清单时循环也跟着变短，被摘掉的那个 type 就没人再验了（假绿检验 E 项）。
EXPECTED_MORPHEME_TYPES = ('root', 'prefix', 'suffix')
# 同理，屈折词尾清单也要由守卫自己钉住：
# 谁往里面加一个**派生**词尾（如 `er`），`helper → help` 就会被误剔。
# 参考值来自 tests/measure_trivial_morph.py A 节（全表 81 种尾巴里 0 个派生）。
EXPECTED_INFLECTION_TAILS = ('ings', 'ing', 'ed', 'es', 's', "'s", 'd')
EXPECTED_DOUBLING_TAILS = ('ings', 'ing', 'ed')
# V11.56：逗号串 form 的夹具。同样是**真库实测过才钉**（写 §12 前逐个跑过
# `_render_morpheme_block` 看输出，不是猜的）：
#   KEPT —— 改完仍有内容，且**词素行里的逗号必须消失**：
#     `-acity`(-āx/-ācis) / `glandular`(-ar/-ary) / `horse`(*hors/*hross) /
#     `-son`(-son/-eson/-…) / `-y`(-y/-ic) / `-s-`(-s/-es) 都是「同一词素的异体」；
#     `biology`(bio-, life→bio-) / `velocious` / `relucent` / `jess`(*iectus, jectus→*iectus)
#     是「词缀 + 混进来的英文释义」，剥掉释义后保住词缀。
#   EMPTY —— 唯一的词素是**语言码**（`nan-hbl,yue,cmn` / `es-ear,pt` /
#     `gmq-oda,gmq-osw`），那根本不是词素，整条剔 → 整段为空。
MORPH_COMMA_KEPT = ('-acity', 'glandular', 'horse', '-son', '-y', '-s-',
                    'biology', 'velocious', 'relucent', 'jess')
MORPH_COMMA_EMPTY = ('orh', 'alguazil', 'black plague')
# V11.57：真词根后面**挂着注解**的夹具。同样是**真库实测过才钉**
# （`tests/measure_dirty_suffix_forms.py --only d` 逐个看过输出，不是猜的）。
#   KEPT —— 剥完之后仍有内容（剩下的都是**带连字符/星号的真词素**，
#     不是下一版会顺手剔掉的东西）：
#     `abolish`(*h₂el- (grow)→*h₂el-) / `acarid`(-id#etymology 2→-id) /
#     `analysand` / `adipose` / `arrange`(*(s)ker- (turn)→*(s)ker-) /
#     `-land`(*lendʰ- (land)) / `-odont`(*h₃ed- (bite)) /
#     `-ino`(-ine, -o: forming diminutives→-ine/-o，V11.56 归一 + 本版剥注解两步) /
#     `binarchy`(-archy: rule→-archy) / `speculator`(-er: forming agent nouns→-er)。
MORPH_ANNO_KEPT = ('abolish', 'acarid', 'analysand', 'adipose', 'arrange',
                   '-land', '-odont', '-ino', 'binarchy', 'speculator')
#   （词, 必须从渲染结果里消失的脏片段）—— 逐个钉，不许写成「不许有 `(`」：
#     `arrange` 剩下的 `*(s)ker-` 里**本来就有括号**（s-mobile），一刀切会误报。
MORPH_ANNO_DIRTY = (('abolish', '(grow)'), ('acarid', '#etymology'),
                    ('analysand', '#etymology'), ('adipose', '#etymology'),
                    ('arrange', '(turn)'), ('-land', '(land)'),
                    ('-odont', '(bite)'), ('-ino', ': forming'),
                    ('binarchy', ': rule'), ('speculator', ': forming'))
#   UNTOUCHED —— **不许被剥**的真数据（词, 必须原样留在渲染结果里的片段）：
#     `accord`(*ḱḗr ~ *ḱr̥d-) / `carabao`(*(kr)puh) 属于「71 条真 PIE / 内嵌括号」，
#     空白与括号都是**本体的一部分**；`baris`(bꜣjr b-ba-a-y:r*z1-p1) 的冒号后面
#     是字母，属于埃及学转写，不是释义分隔符。
MORPH_ANNO_UNTOUCHED = (('accord', '*ḱḗr ~ *ḱr̥d-'),
                        ('carabao', '*(kr)puh'),
                        ('baris', 'bꜣjr b-ba-a-y:r*z1-p1'))

MORPH_Q = '帮我深度分析一下这个单词：它的核心含义、常见搭配、使用频率和记忆方法。'

# 每个键：一个有数据的探针词。选词原则（与铁律 28 一致）：**别挑极端值**，
# 挑「普通用户真的会查」的词，否则守卫会因为样本特殊而空转。
PROBE = {
    'ecdict': 'happy',      # 有中文释义 + 中考/高考标签 + 比较级变形
    'zipf': 'happy',        # zipf 5.35，极常见
    'colloc': 'happy',      # 左右搭配各 73/97 个实词 → 必然触发截断
    'family': 'happy',      # 同族词 18 个，limit 8 → 必然触发截断
    'oewn': 'happy',        # 4 个义项
    'cmudict': 'happy',     # /ˈhæpi/
    'polarity': 'happy',    # +0.695，4/4 义项带极性
}


def _configure():
    """按 web_api.main() 的口径把各查询模块配好（**唯一一份**解析逻辑的镜像）。"""
    import zipf as zipf_q
    import ecdict as ecdict_q
    import collocation as collocation_q
    import polarity as polarity_q
    import oewn as oewn_q
    import us_pron as us_pron_q
    import word_family as word_family_q
    zipf_q.set_wordfreq_db(os.path.join(DATA, 'wordfreq.db'))
    ecdict_q.set_ecdict_db(os.path.join(DATA, 'ecdict.db'))
    collocation_q.set_colloc_db(os.path.join(DATA, 'collocations.db'))
    polarity_q.set_polarity_db(os.path.join(DATA, 'polarity.db'))
    oewn_q.set_oewn_db(os.path.join(DATA, 'oewn.db'))
    us_pron_q.set_cmudict_db(os.path.join(DATA, 'cmudict.db'))
    word_family_q.set_main_db(MAIN_DB)
    word_family_q.set_family_db(os.path.join(DATA, 'word_family.db'))
    word_family_q.set_zipf_db(os.path.join(DATA, 'wordfreq.db'))
    return {
        'ecdict': ecdict_q, 'zipf': zipf_q, 'colloc': collocation_q,
        'family': word_family_q, 'oewn': oewn_q,
        'cmudict': us_pron_q, 'polarity': polarity_q,
    }


def sec1_wiring():
    says('§1 接线：7 个补充库真的被查了吗')
    mods = _configure()
    from ai_helper import AIHelper, EXTRA_SOURCE_ORDER

    check(list(EXTRA_SOURCE_ORDER) == list(KEYS),
          'EXTRA_SOURCE_ORDER 与守卫的 KEYS 不一致 —— 守卫与被测代码分叉了')

    h = AIHelper(db_path=MAIN_DB)
    for k in KEYS:
        check(h.extra_source_enabled(k),
              f'补充库 {k} 明明存在且已配置，extra_source_enabled() 却说没启用')

    # 关掉一个 → 它必须从 prompt 里消失（「接口关了、AI 还在用」是静默不一致）
    off = AIHelper(db_path=MAIN_DB,
                   extra_db={k: 'off' for k in KEYS})
    for k in KEYS:
        check(not off.extra_source_enabled(k),
              f'extra_db 把 {k} 关掉了，extra_source_enabled() 仍返回 True')
    empty_lines, empty_missing = AIHelper._render_extra_sources(
        {k: {'__error__': 'source-disabled'} for k in KEYS})
    check(empty_lines == [], '全部关闭时【补充数据】不该有任何内容行')
    check(sorted(empty_missing) == sorted(KEYS),
          '全部关闭时 missing 应该等于全部 7 个源')

    # 单个关闭：只影响那一个
    only = dict.fromkeys(KEYS, None)
    h2 = AIHelper(db_path=MAIN_DB, extra_db={'colloc': 'off'})
    check(not h2.extra_source_enabled('colloc'), "extra_db={'colloc':'off'} 没生效")
    check(h2.extra_source_enabled('ecdict'),
          "只关 colloc 却把 ecdict 也一起关了")
    check(all(v is None for v in only.values()), 'guard internal: only dict broken')

    # 源码层面：入口必须把 extra_db 传进去
    # P4：`AIHelper(...)` 的构造在 `main()` 里，已搬进 server_main.py ——
    # 两处都读，因为「传没传」这件事不该取决于它住在哪个文件。
    api = (io.open(API_SRC, encoding='utf-8').read()
           + io.open(os.path.join(os.path.dirname(API_SRC), 'server_main.py'),
                     encoding='utf-8').read())
    check('extra_db=EXTRA_DB_FOR_AI' in api,
          '入口没有把 extra_db 传给 AIHelper —— AI 会退回「只连主库」')


def sec2_accounting():
    says('§2 报数：截断的地方必须写「共 N 条，显示前 M 条」')
    _configure()
    from ai_helper import AIHelper

    h = AIHelper(db_path=MAIN_DB)
    for w in ('happy', 'take', 'bank'):
        extra = h._query_extra_sources(w)
        lines, _missing = AIHelper._render_extra_sources(extra)
        text = '\n'.join(lines)
        if not lines:
            check(False, f'{w} 一个补充数据行都没渲染出来 —— 接线或字段名有问题')
            continue
        # 搭配与同族词是本守卫已知「必然截断」的两处
        for must in ('共', ):
            pass
        coll = extra.get('colloc') or {}
        if coll.get('found'):
            check('共' in text and '显示前' in text,
                  f'{w} 的搭配被截断了却没报数（铁律 2：隐藏必须报数）')
            # 逐行核对：每条搭配行都得带报数
            for ln in lines:
                if ln.strip().startswith(('左搭配', '右搭配')):
                    check('共' in ln and '显示前' in ln,
                          f'{w} 的搭配行没有报数：{ln.strip()[:60]}')
        fam = extra.get('family') or {}
        mem = fam.get('members') or []
        if mem:
            ok = any('同族词' in ln and '共' in ln and '显示前' in ln for ln in lines)
            check(ok, f'{w} 的同族词被截断了却没报数')

        # 报数里的数字必须**自洽**：显示的条数 ≤ 共 N 条
        for ln in lines:
            if '共' in ln and '显示前' in ln:
                import re as _re
                m = _re.search(r'共\s*(\d+)\s*条，显示前\s*(\d+)\s*条', ln)
                check(m is not None, f'报数格式不对：{ln.strip()[:70]}')
                if m:
                    check(int(m.group(2)) <= int(m.group(1)),
                          f'显示条数 {m.group(2)} 大于总数 {m.group(1)}：{ln.strip()[:70]}')


def sec3_no_lying():
    says('§3 不撒谎：没内容就不打标题，缺失要写进边界')
    _configure()
    from ai_helper import AIHelper, EXTRA_SOURCE_LABEL

    h = AIHelper(db_path=MAIN_DB)

    # 3.1 生造词：七个源全空 → 一行都不许有，且 missing = 全部
    extra = h._query_extra_sources('zzznotaword')
    lines, missing = AIHelper._render_extra_sources(extra)
    check(lines == [], '生造词不该渲染出任何【补充数据】行')
    check(sorted(missing) == sorted(KEYS),
          f'生造词的 missing 应该是全部 7 个源，实际 {sorted(missing)}')

    # 3.2 真词：绝不允许出现「标题在、内容空」
    for w in ('happy', 'take', 'bank', 'people', 'aalto', 'zymurgy'):
        ex = h._query_extra_sources(w)
        ln2, _miss2 = AIHelper._render_extra_sources(ex)
        for i, ln in enumerate(ln2):
            if ln.startswith('【') and ln.endswith('】'):
                nxt = ln2[i + 1] if i + 1 < len(ln2) else ''
                check(nxt.startswith('  '),
                      f'{w} 的「{ln}」标题下面没有内容行 —— 空标题（同 §D-1 那个坑）')
        # 3.3 缺的源必须落进【补充数据边界】
        ctx = h.build_context('帮我深度分析这个单词', [w],
                              [h.query_word_info(w)], extras={w: ex})
        if _miss2:
            check('【补充数据边界】' in ctx,
                  f'{w} 有 {len(_miss2)} 个源缺数据，prompt 里却没有【补充数据边界】')
            for k in _miss2:
                short = EXTRA_SOURCE_LABEL[k].split('（')[0]
                check(short in ctx.split('【补充数据边界】')[-1][:400],
                      f'{w} 的缺失源 {k} 没写进【补充数据边界】')

    # 3.4 build_context 不传 extras 时行为不变（旧调用方不受影响）
    #     ⚠️ 不能拿「prompt 里有没有『【补充数据】』这四个字」当判据 ——
    #        严格性总纲第 1 条里就有这四个字（那是规则文本，不是数据段）。
    #        要认**渲染出来的那一节的开头整行**。
    info = h.query_word_info('happy')
    old = h.build_context('帮我深度分析这个单词', ['happy'], [info])
    check(RENDERED_BLOCK_MARK not in old,
          'build_context 不传 extras 时不该渲染出【补充数据】那一节')


def sec4_selfcheck():
    says('§4 判据自检：_render_extra_sources 是纯函数，直接喂假数据验它')
    from ai_helper import AIHelper

    render = AIHelper._render_extra_sources

    # 4.1 搭配：给 20 个、上限 6 → 必须只画 6 个并报「共 20 条，显示前 6 条」
    def _items(n):
        return [{'word': 'w%d' % i, 'count': 100 - i, 'pmi': 3.0,
                 'pos': 'nn', 'pos_label': '名词', 'group': 'content'}
                for i in range(n)]

    fake = {
        'colloc': {
            'found': True,
            'left': {'content': _items(20), 'function': [],
                     'content_total': 20, 'function_total': 0},
            'right': {'content': [], 'function': [],
                      'content_total': 0, 'function_total': 0},
        }
    }
    lines, missing = render(fake)
    joined = '\n'.join(lines)
    check('共 20 条，显示前 6 条' in joined,
          '20 个搭配、上限 6，报数里却没写「共 20 条，显示前 6 条」')
    check(joined.count('w0×100') == 1, '第一个搭配词没出现')
    check('w6×94' not in joined, '第 7 个搭配词不该出现（上限 6 失效）')
    check('colloc' not in missing, '搭配明明有数据却被算成缺失')

    # 4.2 不截断时**不该**硬写报数（写了是噪音，也让「截断」这件事失去信号）
    few = {
        'colloc': {
            'found': True,
            'left': {'content': _items(3), 'function': [],
                     'content_total': 3, 'function_total': 0},
            'right': {'content': [], 'function': [],
                      'content_total': 0, 'function_total': 0},
        }
    }
    l2, _m2 = render(few)
    joined2 = '\n'.join(l2)
    check('共 3 条' not in joined2,
          '3 个搭配、没截断，却写了「共 3 条」—— 报数只在截断时写')

    # 4.3 空数据 → 不打标题
    empty = {'colloc': {'found': True, 'left': {'content': [], 'function': []},
                        'right': {'content': [], 'function': []}}}
    l3, m3 = render(empty)
    check(l3 == [], '搭配四段全空，却渲染出了内容')
    check('colloc' in m3, '搭配四段全空，却没被算进 missing')

    # 4.4 情感五态不许合并
    for reason, exp in (('objective', '未标注'),
                        ('low-share', '未达门槛')):
        pass
    st = {'polarity': {'available': True, 'found': True, 'reason': 'objective',
                       'polarity': None, 'polarity_raw': None,
                       'n_senses': 3, 'n_polar': 0, 'share': 0.0, 'usable': False}}
    l4, _m4 = render(st)
    check(any('未标注' in x for x in l4),
          'objective（收录但全为 0）必须写明「不是中性，是未标注」')
    check(not any('中性' in x and '未标注' not in x for x in l4),
          'objective 状态不该出现「中性」字样')

    ls = {'polarity': {'available': True, 'found': True, 'reason': 'low-share',
                       'polarity': None, 'polarity_raw': 0.375,
                       'n_senses': 18, 'n_polar': 1, 'share': 0.0556,
                       'usable': False,
                       'threshold': {'share_min': 0.25}}}
    l5, _m5 = render(ls)
    check(any('不可用' in x for x in l5),
          'low-share 必须明说「库判定为不可用」，不能静默当成没数据')
    check(any('0.375' in x for x in l5),
          'low-share 要保留原始分，让 AI 知道「不是 0，是没过门槛」')

    ok = {'polarity': {'available': True, 'found': True, 'reason': 'ok',
                       'polarity': 0.695, 'polarity_raw': 0.695,
                       'n_senses': 4, 'n_polar': 4, 'share': 1.0, 'usable': True}}
    l6, _m6 = render(ok)
    check(any('+0.695' in x for x in l6), '正值必须带 + 号（0.695 看不出褒贬）')
    check(any('偏褒义' in x for x in l6), '要写明方向，别让 AI 自己猜正负')

    # 4.5 反向约束：把上限放大到不截断 → 报数必须**消失**
    #     （否则「报数」是写死的，改坏上限也照样绿）
    import ai_helper as _ah
    saved = _ah.EXTRA_CAPS['colloc']['content']
    try:
        _ah.EXTRA_CAPS['colloc']['content'] = 999
        l7, _m7 = render(fake)
        joined7 = '\n'.join(l7)
        check('显示前' not in joined7,
              '上限放到 999 之后仍在报「显示前 N 条」—— 报数是写死的')
        check('w19×81' in joined7, '上限放到 999 之后第 20 个搭配词仍没出现')
    finally:
        _ah.EXTRA_CAPS['colloc']['content'] = saved


def sec5_source_text():
    says('§5 源码口径：守卫读的字段与 ai_helper 渲染时用的是同一批')
    _configure()
    from ai_helper import AIHelper

    src = io.open(AI_SRC, encoding='utf-8').read()
    check('def _render_extra_sources' in src, 'ai_helper 里找不到 _render_extra_sources')
    check('def _query_extra_sources' in src, 'ai_helper 里找不到 _query_extra_sources')
    # 严格性总纲必须同时承认【补充数据】，否则 AI 会以为它不算数据库事实
    # ⚠️ `DEEP_ANALYSIS_RULE_V115 = """..."""` —— 正文在 `"""` 的第 1 段，
    #    取 [0] 拿到的是 `=` 与开头引号之间的空串（第一版就是这里取错了段）。
    rule = src.split('DEEP_ANALYSIS_RULE_V115 = ')[1].split('"""')[1]
    check('【补充数据】' in rule,
          'DEEP_ANALYSIS_RULE_V115 里没提【补充数据】—— AI 会把它当「库外内容」不敢用')
    # 关掉某个源时渲染层要能说出原因，不许静默
    check("'__error__'" in src, "缺少 __error__ 通道（失败不许静默）")

    # 守卫自己用的字段名必须真的存在于 getter 的返回里
    h = AIHelper(db_path=MAIN_DB)
    ex = h._query_extra_sources('happy')
    coll = ex.get('colloc') or {}
    check(coll.get('found'), '探针词 happy 的搭配没查到 —— 后面的字段断言会空转')
    left = (coll.get('left') or {})
    check(isinstance(left.get('content'), list) and left['content'],
          "collocation 返回结构变了：left.content 不是非空 list")
    check('content_total' in left,
          "collocation 返回里没有 left.content_total —— 报数会失效")
    fam = ex.get('family') or {}
    check(isinstance(fam.get('members'), list) and fam['members'],
          '探针词 happy 的同族词为空 —— 报数断言会空转')
    check('zipf' in (fam.get('signals') or {}),
          'family 返回里没有 signals.zipf.total —— 同族词报数会失效')


# ------------------------------------------------------------------ V11.50 §6
def _morph_ctx(h, w):
    info = h.query_word_info(w)
    if not info or 'error' in info:
        return None
    return h.build_context(MORPH_Q, [w], [info])


def _morph_body(ctx, header):
    """抠出「词素切分」标题下的内容行。

    Returns:
        None  = 没有这个标题；[] = 有标题但底下空的；[...] = 内容行。
    """
    lines = [l.rstrip() for l in ctx.split('\n')]
    for i, l in enumerate(lines):
        if l.strip() == header.strip():
            body = []
            for l2 in lines[i + 1:]:
                if not l2.strip():
                    continue
                if l2.startswith('  '):     # 顶格 = 下一段开始
                    body.append(l2.strip())
                else:
                    break
            return body
    return None


def _morph_boundary(ctx):
    for l in ctx.split('\n'):
        if '【数据边界】' in l:
            return l
    return ''


def sec6_morpheme_block():
    says('§6 词素切分：先渲染 → 再决定打不打标题（V11.50）')
    _configure()
    from ai_helper import AIHelper, MORPH_BLOCK_HEADER
    import ai_helper as _ah

    hdr = MORPH_BLOCK_HEADER
    render = AIHelper._render_morpheme_block

    # 6.0 纯函数自检：不碰真库，喂「旧判据会误判成有数据」的假形状
    check(render('', {}, {}) == [], '两个容器都空却渲染出了内容')
    # 下面这个形状就是 22.5% 空标题的元凶：容器**非空**，但装的键一个都不认
    kaikki_shape = {'etymology_templates': [{'name': 'en-noun', 'args': {}}],
                    'head_templates': [{'name': 'en-noun', 'args': {},
                                        'expansion': 'x (plural xs)'}]}
    check(render('', {}, {'kaikki': kaikki_shape}) == [],
          'etymology_detail 只有模板（渲染不出任何内容）却算成了有词素数据')
    # 全表 155,287 行 wordnet 的 `morphemes` 值全是空列表
    check(render('', {}, {'wordnet': {'morphemes': []}}) == [],
          "wordnet 的 morphemes 是空列表，却渲染出了内容")
    # form 是空串 → 不出行（空串拼进「a + b」会变成凭空的词素）
    check(render('', {'kaikki': [{'form': '', 'tags': ['plural']}]}, {}) == [],
          'form 是空串却渲染出了内容行')
    # 真内容必须出得来
    one = render('qqzz', {'morpholex': [{'form': 'video', 'type': 'root'}]}, {})
    check(one == ['  morpholex 词素：video'],
          'morpholex 的 form 没被渲染出来：%r' % (one,))
    seg = render('unhappiness', {}, {'morpholex': {'segmentation': 'un+happy+ness'}})
    check(seg == ['  morpholex：切分=un+happy+ness'],
          'segmentation 键没被渲染出来：%r' % (seg,))
    nm = render('qqzz', {}, {'morpholex': {'nmorph': 2, 'prs_signature': 'A'}})
    check(len(nm) == 1 and '词素数=2' in nm[0] and 'PRS特征=A' in nm[0],
          'nmorph / prs_signature 没被渲染出来：%r' % (nm,))

    # 6.1 真库：没词素数据的词 → **不许**打标题，且边界必须如实报缺失
    h = AIHelper(db_path=MAIN_DB)
    for w in MORPH_EMPTY_WORDS:
        ctx = _morph_ctx(h, w)
        if ctx is None:
            check(False, '空夹具 %s 在主库里查不到 —— 后面两条断言会空转' % w)
            continue
        body = _morph_body(ctx, hdr)
        check(body is None,
              '根本没有词素数据，prompt 里却打了「词素切分」标题：%s' % w)
        check('词素切分' in _morph_boundary(ctx),
              '没有词素数据，【数据边界】却没把它列为缺失：%s' % w)

    # 6.2 真库：有词素数据的词 → 标题在、内容在，且**不许**被写成缺失
    for w in MORPH_FULL_WORDS:
        ctx = _morph_ctx(h, w)
        if ctx is None:
            check(False, '正向夹具 %s 在主库里查不到 —— 后面两条断言会空转' % w)
            continue
        body = _morph_body(ctx, hdr)
        check(body, '该词明明有词素数据，prompt 里却没有「词素切分」段：%s' % w)
        b = _morph_boundary(ctx)
        check('词素切分' not in b,
              '该词有词素数据，却被写进【数据边界】的缺失里：%s（%s）' % (w, b[:40]))

    # 6.3 源码口径：打标题与【数据边界】必须是**同一个**判据
    src = io.open(AI_SRC, encoding='utf-8').read()
    check('def _render_morpheme_block' in src, 'ai_helper 里找不到 _render_morpheme_block')
    check('MORPH_BLOCK_HEADER' in src, 'ai_helper 里没有 MORPH_BLOCK_HEADER 常量')
    check('if morph_lines:' in src, 'build_context 里打标题前没有判据（又会回到 100% 打标题）')
    check("('词素切分', bool(morph_lines))," in src,
          '【数据边界】没用 morph_lines 当判据 —— 与渲染分叉了')
    check('bool(morphemes_by_source or etym_detail_by_source)' not in src,
          '旧判据（容器是否非空）还留在源码里 —— 它会把空内容当成有数据')
    # 守卫用的标题常量必须与被测代码同源
    check(_ah.MORPH_BLOCK_HEADER == hdr, '守卫读到的标题常量与 ai_helper 不一致')


# ------------------------------------------------------------------ V11.51 §7
def sec7_morpheme_types():
    says('§7 词素切分只认真词素：kaikki 的屈折形式不许混进来（V11.51）')
    _configure()
    from ai_helper import AIHelper, MORPHEME_TYPES, MORPH_BLOCK_HEADER
    import ai_helper as _ah

    render = AIHelper._render_morpheme_block

    # 7.0 纯函数自检：喂「kaikki 形状」与「真词素形状」，各走一遍
    #     kaikki 的完整形状就是 form + tags，**没有 type**（全表 988,643 条 0 有）
    kaikki_only = {'kaikki': [{'form': 'takes', 'tags': ['plural']}]}
    check(render('take', kaikki_only, {}) == [],
          '只有 form+tags、没有 type 的屈折形式被当成了词素：%r'
          % (render('take', kaikki_only, {}),))
    # 同一个词源里有真有假 → 只留真的
    mixed = {'kaikki': [{'form': 'takes', 'tags': ['plural']}],
             'morpholex': [{'form': 'take', 'type': 'root'}]}
    got = render('qqzz', mixed, {})
    check(got == ['  morpholex 词素：take'],
          '真假混在一起时没把 kaikki 那条剔掉：%r' % (got,))
    # 三个词素类型都要认。
    # ⚠️ 循环必须走**守卫自己的期望值**，不能走 `MORPHEME_TYPES`：
    #     那样「把清单缩成 ('root',)」这个改动会同时改掉循环本身，
    #     suffix / prefix 就没人再验了 —— 守卫跟着被测代码一起变 = 自证。
    #     清单本身的取值由下面那条等值断言钉住。
    check(tuple(MORPHEME_TYPES) == EXPECTED_MORPHEME_TYPES,
          'MORPHEME_TYPES 变成 %r 了 —— 改清单要同步本守卫的 EXPECTED 与总纲第 9 条'
          % (MORPHEME_TYPES,))
    for t in EXPECTED_MORPHEME_TYPES:
        one = render('qqzz', {'morpholex': [{'form': 'zz', 'type': t}]}, {})
        check(one == ['  morpholex 词素：zz'],
              'type=%s 的真词素被剔掉了：%r' % (t, one))
    # 反向：加一条**不在**清单里的 type → 必须剔除（否则清单只是摆设）
    bad = render('qqzz', {'x': [{'form': 'zz', 'type': 'stem'}]}, {})
    check(bad == [], 'type=stem 不在 MORPHEME_TYPES 里却渲染出来了：%r' % (bad,))
    # 边角：type 对但 form 空 → 不能渲染出空词素
    check(render('qqzz', {'morpholex': [{'form': '', 'type': 'root'}]}, {}) == [],
          'type 对但 form 是空串，却渲染出了内容行')

    # 7.1 真库：kaikki 与真词素源都有的词 → 渲染结果里**不许**出现 kaikki 行
    h = AIHelper(db_path=MAIN_DB)
    for w in MORPH_MIXED_WORDS:
        info = h.query_word_info(w)
        if not info or 'error' in info:
            check(False, '混合夹具 %s 在主库里查不到 —— 后面两条断言会空转' % w)
            continue
        md = info.get('metadata', {}) or {}
        srcs = (md.get('morphemes_by_source') or {}).keys()
        if 'kaikki' not in srcs:
            check(False, '%s 的 morphemes_by_source 里没有 kaikki'
                         ' —— 这个夹具失效了，换词' % w)
            continue
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        check(body, '%s 剔掉 kaikki 之后一条词素都没有了 —— 夹具该挪到空夹具' % w)
        # 「X 词素：a + b」这种行本身也要在 —— 否则整段可能只剩
        # 「morpholex：词素数=1, PRS特征=…」那种详情行，词素其实一条没给。
        check(any(' 词素：' in l for l in body),
              '%s 的【词素切分】里连一条「X 词素：……」都没有了：%r' % (w, body[:1]))
        check(not any(l.startswith('kaikki') for l in body),
              '%s 的【词素切分】里还留着 kaikki 行：%r' % (w, body[:1]))
        # 顺带把被剔掉的那批形式挡在整段 prompt 之外（不只是本段）
        check('kaikki 词素：' not in ctx,
              '%s 的 prompt 里还有「kaikki 词素：」—— 屈折形式换个位置又混进来了' % w)

    # 7.2 源码口径：判别式必须是常量，且渲染里真的用了它
    src = io.open(AI_SRC, encoding='utf-8').read()
    check('MORPHEME_TYPES' in src, 'ai_helper 里没有 MORPHEME_TYPES 常量')
    #     ⚠️ 别钉死 `m.get('type') in MORPHEME_TYPES` 这种**字面写法**：
    #        V11.54 把列表推导改成显式循环（`not in` → `continue`），
    #        字面串一变这条就红了，可判据**根本没变** —— 守卫在报字形不在报语义。
    #        改看**渲染器函数体内**有没有用这个常量（形状无关，且更严格：
    #        钉的是「渲染器里用了」，不是「文件里某处出现过」）。
    import inspect
    _rb = inspect.getsource(AIHelper._render_morpheme_block)
    check('MORPHEME_TYPES' in _rb,
          '_render_morpheme_block 里没用 MORPHEME_TYPES 筛 —— 判别式与渲染分叉了')
    check(_rb.count('MORPHEME_TYPES') >= 1 and 'type' in _rb,
          '渲染器里没有按 type 筛词素 —— 屈折形式会重新混进来')
    # 报数落点：总纲第 9 条（一次性，不逐词加长 prompt）
    # ⚠️ 别写 `check('ECDICT' in rule)` —— 总纲第 1 条里就有 ECDICT 四个字母，
    #    那样第 9 条被删干净它照样绿（假绿检验 H 项就是这么抓出来的）。
    rule = src.split('DEEP_ANALYSIS_RULE_V115 = ')[1].split('"""')[1]
    i9 = rule.find('9. **')
    item9 = rule[i9:] if i9 >= 0 else ''
    check('9. **【词素切分】段只列真正的构词成分**' in rule,
          '总纲里没有第 9 条「只列真正的构词成分」'
          ' —— 剔掉的东西没跟 AI 报备（隐藏必须报数）')
    check('ECDICT' in item9,
          '第 9 条没告诉 AI 去【补充数据】找屈折形式 —— AI 会直接答「数据库中没有」')

    # 7.3 数据形态哨兵：库里出现的 type 必须都在清单里。
    #     否则「不在清单里就剔除」会静默吞掉一个新类型（隐藏必须报数）。
    #     ⚠️ 这是**抽样**（每 60 行取 1 行），不是全表：
    #        能挡住系统性出现的新类型，挡不住极个别的；全表真值在
    #        tests/measure_kaikki_morph.py 的 A 节。
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    seen_types, typed_entries, scanned = set(), 0, 0
    for (raw,) in conn.execute(
            'SELECT morphemes FROM words WHERE (rowid % 60) = 0 '
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        scanned += 1
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for m in (ms if isinstance(ms, list) else []):
            if isinstance(m, dict) and m.get('type'):
                typed_entries += 1
                seen_types.add(m['type'])
    conn.close()
    check(scanned > 100,
          '哨兵只扫到 %d 行非空 morphemes —— 抽样太稀，这条断言会空转' % scanned)
    check(typed_entries > 100,
          '哨兵扫到 %d 条带 type 的记录 —— 太少，type 断言会空转' % typed_entries)
    unknown = sorted(t for t in seen_types if t not in MORPHEME_TYPES)
    check(not unknown,
          '库里出现了 MORPHEME_TYPES 之外的新 type：%s —— 它会被静默剔除'
          % unknown)


# ------------------------------------------------------------------ V11.52 §8
def sec8_trivial_morph():
    says('§8 词素切分不许有平凡切分：three → three、gives → give（V11.52）')
    _configure()
    from ai_helper import (AIHelper, MORPH_BLOCK_HEADER, MORPHEME_TYPES,
                           INFLECTION_TAILS, DOUBLING_TAILS)
    import ai_helper as _ah

    render = AIHelper._render_morpheme_block
    is_infl = AIHelper._is_inflection_of
    is_triv = AIHelper._is_trivial_morph

    # 8.0 纯函数自检：判据本身（先钉「认什么」，再钉「渲染怎么用」）
    #     正向：词干 + 规则屈折尾巴
    for w, f in (('three', 'three'), ('gives', 'give'), ('places', 'place'),
                 ('cats', 'cat'), ('zipping', 'zip'), ('wetted', 'wet'),
                 ('walked', 'walk'), ('wettings', 'wet'),
                 ("anderson's", 'anderson'), ('algebras', 'algebra')):
        check(is_infl(w, f),
              '判据漏了：%s → %s 明明是「词干 + 规则屈折」' % (w, f))
    #     反向：**派生**词尾不算屈折。认了就会误伤真正有内容的词素关系。
    #     ⚠️ 这是本判据最要紧的一条：`-acal → -ac` 是 -ac 加派生后缀 -al，
    #        不是 -ac 的屈折形式，剔掉就是丢数据。
    for w, f in (('-acal', '-ac'), ('helper', 'help'), ('teacher', 'teach'),
                 ('readable', 'read'), ('kindness', 'kind'),
                 ('creation', 'create'), ('government', 'govern')):
        check(not is_infl(w, f),
              '判据把派生词尾当成屈折了：%s → %s 会被误剔' % (w, f))
    #     边角
    check(not is_infl('', ''), '空 word / 空 form 被判成了屈折')
    check(not is_infl('three', ''), 'form 是空串却被判成屈折')
    #     两条词素不可能平凡（否则 `decide + ion` 就没了）
    check(not is_triv('helper', ['help', 'er']),
          '两条词素被判成平凡了 —— 真切分会被整条剔掉')

    # 8.1 渲染层：平凡 source **整源不出**（词素行 + 详情行一起剔）
    triv_src = {'morpholex': [{'form': 'three', 'type': 'root'}]}
    triv_det = {'morpholex': {'nmorph': 1, 'prs_signature': '0,1,0',
                              'segmentation': '{(three)}'}}
    got = render('three', triv_src, triv_det)
    check(got == [], '平凡切分没剔干净（词素行或详情行还留着）：%r' % (got,))
    #     只剔一半也不行：详情行里的 `切分={(three)}` 是同一条同义反复
    check(render('three', triv_src, {}) == [],
          '平凡切分的「词素行」还留着')
    check(render('three', {}, triv_det) != [],
          '没有词素列表时不该牵连详情行（无从判断平凡）')
    #     反向：真切分必须两行都在
    real = render('helper',
                  {'morpholex': [{'form': 'help', 'type': 'root'},
                                 {'form': 'er', 'type': 'suffix'}]},
                  {'morpholex': {'nmorph': 2, 'prs_signature': '0,1,1',
                                 'segmentation': '{(help)}>er>'}})
    check(real == ['  morpholex 词素：help + er',
                   '  morpholex：词素数=2, PRS特征=0,1,1, 切分={(help)}>er>'],
          '真切分被当成平凡剔掉了：%r' % (real,))
    #     单词素、但 form 与查询词**没有屈折关系** → 必须留着。
    #     ⚠️ 这条盯着 `len(forms) == 1` 后面那半句：
    #        只判「单词素」而不判屈折关系的实现，会把 `take` 这种
    #        与查询词无关的真正词素也剔掉（假绿检验 B 项）。
    unrelated = render('qqzz', {'morpholex': [{'form': 'take', 'type': 'root'}]}, {})
    check(unrelated == ['  morpholex 词素：take'],
          '与查询词无关的词素被当成平凡剔掉了：%r' % (unrelated,))
    #     平凡 source 与真 source 并存时，只剔平凡的那一个
    both = render('three',
                  {'morpholex': [{'form': 'three', 'type': 'root'}],
                   'etymology_db': [{'form': 'ine-pro', 'type': 'root'},
                                    {'form': '*tréyes', 'type': 'root'}]},
                  {'morpholex': {'nmorph': 1}})
    check(both == ['  etymology_db 词素：ine-pro + *tréyes'],
          '平凡 source 与真 source 并存时剔错了：%r' % (both,))

    # 8.2 真库：只剩平凡切分的词 → 整段消失，且边界如实报缺失
    h = AIHelper(db_path=MAIN_DB)
    for w in MORPH_TRIVIAL_EMPTY:
        info = h.query_word_info(w)
        if not info or 'error' in info:
            check(False, '平凡空夹具 %s 在主库里查不到 —— 断言会空转' % w)
            continue
        mbs = (info.get('metadata', {}) or {}).get('morphemes_by_source') or {}
        if 'morpholex' not in mbs:
            check(False, '%s 的 morphemes_by_source 里没有 morpholex'
                         ' —— 这个夹具失效了，换词' % w)
            continue
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        check(not body,
              '%s 只剩平凡切分，prompt 里却还有【词素切分】段：%r' % (w, body))
        check('词素切分' in _morph_boundary(ctx),
              '%s 已经没有可讲的词素结构，【数据边界】却没报缺失' % w)

    # 8.3 真库：少了平凡行但仍留真内容的词
    for w in MORPH_TRIVIAL_KEPT:
        info = h.query_word_info(w)
        if not info or 'error' in info:
            check(False, '平凡夹具 %s 在主库里查不到 —— 断言会空转' % w)
            continue
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        check(body, '%s 剔掉平凡切分后一条都不剩了 —— 夹具该挪到空夹具' % w)
        for l in body:
            if ' 词素：' not in l:
                continue
            forms = [x.strip() for x in l.split('词素：', 1)[1].split('+')]
            check(not is_triv(w, forms),
                  '%s 的【词素切分】里还留着平凡行：%s' % (w, l.strip()))
            check(' '.join(forms).lower() != w.lower(),
                  '%s 的【词素切分】里还有「%s 词素：%s」这种同义反复'
                  % (w, w, w))

    # 8.4 源码口径：清单由守卫钉死，别的清单不许另立
    src = io.open(AI_SRC, encoding='utf-8').read()
    check(tuple(INFLECTION_TAILS) == EXPECTED_INFLECTION_TAILS,
          'INFLECTION_TAILS 变成 %r 了 —— 往里加派生词尾会开始误伤真词素'
          % (INFLECTION_TAILS,))
    check(tuple(DOUBLING_TAILS) == EXPECTED_DOUBLING_TAILS,
          'DOUBLING_TAILS 变成 %r 了' % (DOUBLING_TAILS,))
    check('def _render_morpheme_block(word,' in src,
          '_render_morpheme_block 的第一个参数不是 word —— 判平凡需要查询词')
    check('AIHelper._is_trivial_morph(word, forms)' in src,
          '渲染前没调 _is_trivial_morph —— 判据与渲染分叉了')
    # 报数落点：总纲第 9 条（一次性，不逐词加长 prompt）
    # ⚠️ 先抠出第 9 条再判断：总纲别处也提到 ECDICT，整份匹配会空转。
    rule = src.split('DEEP_ANALYSIS_RULE_V115 = ')[1].split('"""')[1]
    i9 = rule.find('9. **')
    item9 = rule[i9:] if i9 >= 0 else ''
    check('9. **【词素切分】段只列真正的构词成分**' in rule,
          '总纲里没有第 9 条 —— 剔掉的东西没跟 AI 报备（隐藏必须报数）')
    check('平凡记录' in item9,
          '第 9 条没跟 AI 讲清「平凡记录不在该段」—— AI 会以为漏了数据')
    check('ECDICT' in item9,
          '第 9 条没告诉 AI 去【补充数据】找屈折形式')

    # 8.5 数据形态哨兵（**抽样**，每 60 行取 1 行；全表真值在
    #     tests/measure_trivial_morph.py 的 A / B 节）。
    #     这里只报数与兜底，**不拿被测判据当期望值**（那样是自证）：
    #     真正钉住清单的是 8.4 那两条等值断言。
    check(tuple(MORPHEME_TYPES) == EXPECTED_MORPHEME_TYPES,
          'MORPHEME_TYPES 变成 %r 了' % (MORPHEME_TYPES,))
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    scanned = 0
    single = 0
    suppressed = 0
    left = 0
    tails = Counter()
    for w, raw in conn.execute(
            'SELECT word, morphemes FROM words WHERE (rowid % 60) = 0 '
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        keep = [m for m in ms if isinstance(m, dict)
                and m.get('type') in MORPHEME_TYPES and m.get('form')]
        if len(keep) != 1:
            continue
        single += 1
        scanned += 1
        ww = (w or '').lower()
        f = keep[0].get('form', '').strip().lower()
        if is_infl(ww, f):
            suppressed += 1
        elif ww.startswith(f) and ww != f:
            left += 1
            tails[ww[len(f):]] += 1
    conn.close()
    check(scanned > 50,
          '哨兵只扫到 %d 条单词素记录 —— 抽样太稀，这条节会空转' % scanned)
    check(suppressed > 20,
          '哨兵只剔掉 %d 条 —— 判据在真库上几乎没生效，可能已经被绕过去了'
          % suppressed)
    print('      · 单词素记录 %d 条 → 判据剔 %d 条、留 %d 条（留的是派生/其他，'
          '属于安全方向）' % (single, suppressed, left))
    if tails:
        print('      · 留着的那些尾巴（前 6）：%s'
              % ', '.join('+%s×%d' % (t, n) for t, n in tails.most_common(6)))


# ------------------------------------------------------------------ V11.53 §9
def sec9_placeholder_forms():
    says('§9 词素切分不许有占位符 form：decision → … + -、rickshaw → -（V11.53）')
    _configure()
    from ai_helper import AIHelper, MORPHEME_TYPES, MORPH_BLOCK_HEADER
    import ai_helper as _ah

    render = AIHelper._render_morpheme_block
    usable = AIHelper._usable_morph_form

    # 9.0 纯函数自检：form 到底能不能当词素讲。
    #     反向这组里**故意放非拉丁文字** —— 它们是本判据的头号假 Positive：
    #     第一版写了 `[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF]` 这样的字符区间，
    #     把 `-ский`（西里尔）/ `ἀ-`（古希腊）/ `*板橋`（汉字）当成了占位符（455 条真词素）。
    #     判「有没有字母数字」必须走 Unicode 属性，不许写字符区间（9.4 也会钉一次）。
    for f in ('-', '*', '', None, "-'", '-&', '->', '*(', '*\n*(*', '.', '_'):
        check(not usable(f), '占位符被当成词素了：%r' % (f,))
    for f in ('-er', '-in-', 'bio-', '*kh₂eyd-', 'ine-pro',
              'ἀ-', '-ский', '*板橋', 'ভোট-জলকীয়া', '*𐌲𐌿𐍄𐌰', 'ꝓ-', 'अ-'):
        check(usable(f),
              '真词素被当成占位符剔了：%r（这条专门盯着「不许写 Latin-only 字符区间」）'
              % (f,))

    # 9.1 渲染层：占位符剔掉、剩下的照留；整源只剩占位符时**整源不出**
    chain = {'etymology_db': [{'form': 'ine-pro', 'type': 'root'},
                              {'form': '*kh₂eyd-', 'type': 'root'},
                              {'form': '-', 'type': 'suffix'}]}
    got = render('decision', chain, {})
    check(got == ['  etymology_db 词素：ine-pro + *kh₂eyd-'],
          '占位符没剔掉：%r' % (got,))
    #     中间冒出来的 `-` 也要剔（`take → … + *te-th₂g- + - + *tek-`）
    mid = render('take', {'etymology_db': [{'form': '*teh₂g-', 'type': 'root'},
                                           {'form': '-', 'type': 'root'},
                                           {'form': '*tek-', 'type': 'root'}]}, {})
    check(mid == ['  etymology_db 词素：*teh₂g- + *tek-'],
          '链中间的占位符没剔掉：%r' % (mid,))
    #     整源只剩占位符 → 词素行与详情行一起消失
    only = {'etymology_db': [{'form': '-', 'type': 'root'}]}
    det = {'etymology_db': {'nmorph': 1}}
    check(render('rickshaw', only, det) == [],
          '只剩占位符的 source 还在出词素行/详情行：%r'
          % (render('rickshaw', only, det),))
    #     占位符 source 与真 source 并存 → 只剔前者，后者的详情行也必须还在
    both = render('decision',
                  {'etymology_db': [{'form': '-', 'type': 'root'}],
                   'morpholex': [{'form': 'decide', 'type': 'root'},
                                 {'form': 'ion', 'type': 'suffix'}]},
                  {'etymology_db': {'nmorph': 1},
                   'morpholex': {'nmorph': 2, 'prs_signature': '0,1,1',
                                 'segmentation': '{(decide)}>ion>'}})
    check(both == ['  morpholex 词素：decide + ion',
                   '  morpholex：词素数=2, PRS特征=0,1,1, 切分={(decide)}>ion>'],
          '占位符 source 与真 source 并存时剔错了：%r' % (both,))

    # 9.2 真库：原本只剩占位符的词 → 整段消失，且边界如实报缺失
    h = AIHelper(db_path=MAIN_DB)
    for w in MORPH_PH_EMPTY:
        info = h.query_word_info(w)
        if not info or 'error' in info:
            check(False, '占位符空夹具 %s 在主库里查不到 —— 断言会空转' % w)
            continue
        mbs = (info.get('metadata', {}) or {}).get('morphemes_by_source') or {}
        if 'etymology_db' not in mbs:
            check(False, '%s 的 morphemes_by_source 里没有 etymology_db'
                         ' —— 这个夹具失效了，换词' % w)
            continue
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        check(not body,
              '%s 只剩占位符 form，prompt 里却还有【词素切分】段：%r' % (w, body))
        check('词素切分' in _morph_boundary(ctx),
              '%s 已经没有可讲的词素结构，【数据边界】却没报缺失' % w)

    # 9.3 真库：剔掉占位符后仍留内容的词 → 行里不许再留 `+ -` 这种片段
    for w in MORPH_PH_KEPT:
        info = h.query_word_info(w)
        if not info or 'error' in info:
            check(False, '占位符夹具 %s 在主库里查不到 —— 断言会空转' % w)
            continue
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        check(body, '%s 剔掉占位符后一条都不剩了 —— 夹具该挪到空夹具' % w)
        for l in body:
            if ' 词素：' not in l:
                continue
            parts = [x.strip() for x in l.split('词素：', 1)[1].split('+')]
            check(all(parts),
                  '%s 的【词素切分】里出现了空片段：%s' % (w, l.strip()))
            check(parts.count('-') == 0,
                  '%s 的【词素切分】里还留着单独的 `-`：%s' % (w, l.strip()))

    # 9.4 源码口径：判据的实现方式由一个已经发生过的事故倒逼
    src = io.open(AI_SRC, encoding='utf-8').read()
    #     ⚠️ 同样别钉字面参数（V11.54 起传的是剥完标记的 `cleaned`）。
    #        看渲染器函数体里有没有调这个函数，形状无关。
    import inspect
    _rb9 = inspect.getsource(AIHelper._render_morpheme_block)
    check('_usable_morph_form(' in _rb9,
          '渲染前没调 _usable_morph_form —— 判据与渲染分叉了')
    #     ⚠️ 这条盯着「第一版写了 Latin-only 字符区间」那个 bug：
    #        用 `isalnum()` 才跨得动所有文字系统，用 re 字符区间必然漏趾给非拉丁词素。
    check('any(ch.isalnum() for ch in str(form))' in morph_src(),
          '_usable_morph_form 不用 str.isalnum() 了 —— 换成字符区间会把 '
          '`-ский` / `ἀ-` / `*板橋` 判成占位符')
    #     ⚠️ DEBT-004 起判据住在 morph_shape.py；ai_helper 里再出现一份实现就是分叉。
    check('any(ch.isalnum() for ch in str(form))' not in src,
          'ai_helper 里又出现了一份 `isalnum` 占位符判据 —— 唯一实现在 morph_shape.py')
    check('MORPH_DETAIL_LABEL[k]' in src,
          '详情行的渲染口不见了 —— 词素行与详情行可能已经不是一个爸爸了')
    rule = src.split('DEEP_ANALYSIS_RULE_V115 = ')[1].split('"""')[1]
    i9 = rule.find('9. **')
    item9 = rule[i9:] if i9 >= 0 else ''
    check('占位符' in item9,
          '第 9 条没跟 AI 讲清「占位符不在该段」—— AI 会以为漏了数据')
    check('ECDICT' in item9,
          '第 9 条没告诉 AI 去【补充数据】找屈折形式')

    # 9.5 数据形态哨兵（**抽样**，每 60 行取 1 行；全表真值在
    #     tests/measure_placeholder_forms.py 的 A / B / C 节）。
    #     这里只报数与兜底：判据换成 True 的话，`dropped` 会掉到 0。
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    scanned = 0
    dropped = 0
    kept = 0
    vals = Counter()
    for _w, _src, raw in conn.execute(
            'SELECT word, source, morphemes FROM words WHERE (rowid % 60) = 0 '
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for m in ms:
            if not isinstance(m, dict) or m.get('type') not in MORPHEME_TYPES:
                continue
            f = m.get('form')
            scanned += 1
            if not usable(f):
                dropped += 1
                vals['' if f is None else str(f).strip()] += 1
            else:
                kept += 1
    conn.close()
    check(scanned > 500,
          '哨兵只扫到 %d 条真词素 —— 抽样太稀，这条节会空转' % scanned)
    if dropped == 0:
        # V11.134 已把占位符清成 0 条；再要求「必须剔掉 N 条」等于
        # 把旧脏数据当预期，修好了反而判红。有则验、无则断言 0。
        check(True, '本机主库已无占位符 form（V11.134 清洗后）')
    else:
        check(dropped > 20,
              '哨兵只剔掉 %d 条占位符 —— 判据在真库上几乎没生效，可能已经被绕过去了'
              % dropped)
    check(kept > dropped,
          '哨兵剔掉 %d 条、只留 %d 条 —— 判据明显过宽，开始误伤了' % (dropped, kept))
    print('      · 真词素 %d 条 → 占位符剔 %d 条、留 %d 条'
          % (scanned, dropped, kept))
    if vals:
        print('      · 剔掉的取值：%s'
              % ', '.join('%r×%d' % (v or '<空>', n) for v, n in vals.most_common(6)))


def sec10_internal_markers():
    says('§10 词素切分不许有内部标记：-er<id:occupation> → -er（V11.54）')
    _configure()
    from ai_helper import AIHelper, MORPHEME_TYPES, MORPH_BLOCK_HEADER

    render = AIHelper._render_morpheme_block
    clean = AIHelper._clean_morph_form
    usable = AIHelper._usable_morph_form

    # 10.0 纯函数自检：**剥掉** `<…>`，只留书写形式。
    #      尖括号里装的是义项 id / 词源模板 / 异体 / 释义 / 语言码 / HTML 残留，
    #      实测真词素 319,072 条里有 **13,729 条（4.30%）**，形状 20 种。
    for raw, want in (
        ('-er<id:occupation>', '-er'),
        ('la:-a<id:nominal>', 'la:-a'),
        ('grc:-α<id:o-grade>', 'grc:-α'),
        ('la:-āris<t:of, pertaining to>', 'la:-āris'),
        ('enm:-able<id:able to>', 'enm:-able'),
        # 嵌套：Wiktionary 的 {{der}}/{{af}} 模板会一层套一层
        ('enm:-an<ety:der<fro:-ain>>', 'enm:-an'),
        ('enm:-arie<ety:der<la:-ārius<id:adjective>>>', 'enm:-arie'),
        ('frm:-cide<ety:der<la:-cīdium>>', 'frm:-cide'),
        # 一个 form 挂两个标记
        ('-o-<id:connective><pos:interconsonantal interfix>', '-o-'),
        ("-n't<alt:-n’t>", "-n't"),
        # HTML 残留：标签剥掉、**内容**要留下（那是真的书写形式）
        ('<i class="latn mention" lang="egy">ꜣḫ-n-jtn</i>', 'ꜣḫ-n-jtn'),
        ('<hiero>ab-b-dw:o49</hiero>', 'ab-b-dw:o49'),
        # 整条都是模板 → 剥完为空，交给 _usable_morph_form 剔掉
        ('beetles<ety:af<beetle<id:insect>><-s<id:plural>>>', 'beetles'),
        ('<alt:beatals><ety:af<beat all><-s<id:plural>>>', ''),
    ):
        got = clean(raw)
        check(got == want,
              '模板标记没剥干净：%r → %r，应为 %r' % (raw, got, want))

    # 10.1 反向：**不许剥**的三类。这几条是本判据的头号假 Positive。
    #      ① 真的小于号 —— `gaijin` 的 form 是 'foreigner, outsider” < “non-relative'，
    #         `<` 表示「源自」，配不成对；削掉它就等于把一条真词源改成半句胡话。
    #      ② 源数据残缺 —— `-i-<id:latinate` 少了右尖括号，循环停在「削不动」，
    #         按规矩**原样返回**：擅自截断会造出一个**看着像词素的假词**。
    #      ③ 本来就没尖括号的（含非拉丁文字，钉住「不许连坐」）。
    for raw in ('foreigner, outsider” < “non-relative', '-i-<id:latinate',
                'ine-pro', '*-nós', '*kh₂eyd-', 'la-lat:polāris', 'grc:-α',
                'ꜣḫ-n-jtn', ''):
        got = clean(raw)
        check(got == raw, '不该剥的也被剥了：%r → %r' % (raw, got))
    check(clean(None) == '', 'None 没被当成空串处理')

    # 10.2 渲染层：先剥标记、再判是不是词；剥完就空的那条剔掉
    one = render('grammer', {'etymology_db': [{'form': '-er<id:occupation>',
                                               'type': 'suffix'}]}, {})
    check(one == ['  etymology_db 词素：-er'],
          '内部标记没剥：%r' % (one,))
    #      剥完变空的整条剔掉，剩下的照留
    two = render('beatles',
                 {'etymology_db': [
                     {'form': '<alt:beatals><ety:af<beat all><-s<id:plural>>>',
                      'type': 'root'},
                     {'form': 'beetles<ety:af<beetle<id:insect>><-s<id:plural>>>',
                      'type': 'root'}]}, {})
    check(two == ['  etymology_db 词素：beetles'],
          '剥完变空的那条没剔掉：%r' % (two,))
    #      整源只剩模板标记 → 整源不出（沿用 V11.53 的 silent 规矩）
    only = {'etymology_db': [{'form': '<alt:-el->', 'type': 'root'}]}
    check(render('mycelium', only, {'etymology_db': {'nmorph': 1}}) == [],
          '只剩模板标记的 source 还在出词素行/详情行：%r'
          % (render('mycelium', only, {'etymology_db': {'nmorph': 1}}),))

    # 10.3 真库：带标记的词，词素行里不许再出现尖括号
    h = AIHelper(db_path=MAIN_DB)
    for w in MORPH_MARK_KEPT:
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        if not body:
            check(False, '%s 剥完标记后一条都不剩了 —— 夹具该换词' % w)
            continue
        for l in body:
            if ' 词素：' not in l:
                continue
            check('<' not in l and '>' not in l,
                  '%s 的【词素切分】行里还留着尖括号：%r' % (w, l.strip()))

    # 10.4 真库：**详情行不许连坐**。
    #      morpholex 的 `切分={<pre<(sume)}` 里 `<` 是它自己的括号记法
    #      （标记前缀边界），跟 Wiktionary 的模板标记是**两套记法** ——
    #      剥模板时连它一起剥，会把 morpholex 的切分结构毁掉。
    #      （V11.42「同一套符号可能是两套记法」的同一个教训。）
    for w in MORPH_DETAIL_KEEP:
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        detail = [l for l in body if ' 词素：' not in l]
        if not detail:
            check(False, '%s 没有详情行 —— 这条会空转，换词' % w)
            continue
        check(any('<' in l for l in detail),
              '%s 的 morpholex 详情行里的 `<` 被连坐剥掉了：%r'
              % (w, [l.strip() for l in detail]))

    # 10.5 源码口径：本判据的实现方式由真实事故倒逼，逐条钉住
    src = io.open(AI_SRC, encoding='utf-8').read()
    check('AIHelper._clean_morph_form(m.get(\'form\'))' in src,
          '渲染前没调 _clean_morph_form —— 判据与渲染分叉了')
    #      ⚠️ V11.57 起「能不能用」那道判据吃的是**剥完注解**的 `stripped`，
    #         不再是 `cleaned` —— 字面串换成 `(stripped)` 就红了，可判据没变。
    #         改成判**语义**：`_usable_morph_form` 必须在渲染循环里被调用，
    #         且不许出现「拿 cleaned 再判一次」那种两份判据（铁律 1 / 51）。
    _loop = inspect.getsource(AIHelper._render_morpheme_block)
    check('_usable_morph_form(' in _loop,
          '剥完标记后没再过一遍占位符判据 —— 剥空的那条会留下来')
    check('_usable_morph_form(cleaned)' not in src,
          '渲染循环里拿剥之前的 cleaned 又判了一次「能不能用」—— '
          '`(fold)` 那种剥完会变空的照样漏过去')
    #      ⚠️ DEBT-004：`_clean_morph_form` 的实现搬到 `morph_shape.py` 了（显示层
    #         也要用同一份）。这四条**跟着实现走**，并且各配一条「不许长第二份」的
    #         反向断言 —— 只搬家不改判据，钉的还是同四件事故。
    check('MORPH_MARKUP.sub' in morph_src(),
          '剥标记用的不是 MORPH_MARKUP 常量 —— 又抄了第二份正则')
    check('MORPH_MARKUP.sub' not in src and 'def _clean_morph_form' not in src,
          'ai_helper 里又出现了剥标记的实现 —— 唯一实现在 morph_shape.py')
    check('\'<[^<>]*>\'' in morph_src() or '"<[^<>]*>"' in morph_src(),
          'MORPH_MARKUP 的正则变了 —— `<[^<>]*>` 是「只削最内层」的关键，'
          '换成 `<.*?>` 会把嵌套模板削坏')
    #     从内往外循环剥 + 削不动就停（不许截断）
    check("while '<' in s:" in morph_src(),
          '_clean_morph_form 不循环了 —— 嵌套模板（<ety:der<la:-ārius<id:…>>>）剥不干净')
    check('if stripped == s:' in morph_src(),
          '_clean_morph_form 没有「削不动就停」—— 配不成对的 `<`（真小于号）会被削坏')
    rule = src.split('DEEP_ANALYSIS_RULE_V115 = ')[1].split('"""')[1]
    i9 = rule.find('9. **')
    item9 = rule[i9:] if i9 >= 0 else ''
    check('尖括号' in item9,
          '第 9 条没跟 AI 讲清「段内不该出现尖括号」—— AI 会去解释库的 id')

    # 10.6 数据形态哨兵（**抽样**，每 60 行取 1 行；全表真值在
    #      tests/measure_internal_markers.py 的 A / B / C 节）。
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    scanned = marked = emptied = 0
    residual = []
    for _w, raw in conn.execute(
            'SELECT word, morphemes FROM words WHERE (rowid % 60) = 0 '
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for m in ms:
            if not isinstance(m, dict) or m.get('type') not in MORPHEME_TYPES:
                continue
            f = m.get('form')
            scanned += 1
            if not isinstance(f, str) or '<' not in f:
                continue
            marked += 1
            got = clean(f)
            if not usable(got):
                emptied += 1
            # 剥完**不许**还剩配成对的 `<…>`
            if re.search(r'<[^<>]*>', got):
                residual.append((f, got))
    conn.close()
    check(scanned > 500,
          '哨兵只扫到 %d 条真词素 —— 抽样太稀，这条节会空转' % scanned)
    check(marked > 20,
          '哨兵只碰到 %d 条带标记的 form —— 判据在真库上几乎没生效，'
          '可能已经被绕过去了' % marked)
    check(not residual,
          '剥完还剩配成对的 `<…>`：%r' % (residual[:3],))
    print('      · 真词素 %d 条 → 带标记 %d 条、剥完变空被剔 %d 条'
          % (scanned, marked, emptied))


def sec11_gloss_forms():
    says('§11 词素切分不许有英文释义 form：agent-noun suffix、110-year old（V11.55）')
    _configure()
    from ai_helper import AIHelper, MORPHEME_TYPES, MORPH_BLOCK_HEADER

    render = AIHelper._render_morpheme_block
    clean = AIHelper._clean_morph_form
    usable = AIHelper._usable_morph_form
    gloss = AIHelper._is_gloss_morph_form

    # 11.0 纯函数自检：这几条**是**英文释义，不是词素。
    #      实测全表 3,075 条（活着的真词素里占 1.02%），抽两端各 12 条 +
    #      中段随机 30 条（seed 20261019）人工核对过，**零误伤**才敢定判据。
    for raw in ('agent-noun suffix', 'descriptor-form nominal suffix',
                'third-person singular', 'verb-forming suffix',
                'adjective-forming suffix', 'abstract noun-forming suffix',
                '110-year old', '2-step garage', 'a curling-iron',
                'from bed-related origins', 'from sacrifice-referent origins',
                'probably from bottom-referent origins', '12 ce', '570 bce',
                'β-adrenoceptor antagonist', 'common business-oriented language',
                'active matrix organic light-emitting diode',
                'object-source lighting', 'albert-lászló barabási',
                'half-digested stomach contents; faeces; manure',
                'the mating call of a tokay gecko (fuck-you gecko)',
                'left (-hand) path; left-handed attainment'):
        check(gloss(raw), '英文释义没被判出来：%r' % (raw,))

    # 11.1 反向：**不许**判成释义的三类真词素 —— 这是本判据的头号假 Positive。
    #      ① 逗号串（`-āx, -ācis`）：多个真词干，token 都以 `-` 开头；
    #      ② PIE 重建形式（含 `*`）；
    #      ③ 词根 + 括号释义 / 语言码 / `#etymology N` 锚点 —— 词根是真的，
    #         括号里的脏东西是**下一版**的事，本版**不许顺手连坐**。
    #      「含空白就剔」这条一刀切会连坐掉 **876 条**上面这种。
    for raw in ('-āx, -ācis', '-andly, -andlike', '-ish, -ic, -esque',
                '-ere, -er', '-est, -ast, -st', '*-istaz, *-ōstaz',
                '*-kos, *-ḱos', '*-ingō, *-ungō', '*/da͡ɪ, bɹu/',
                '*pel- (fold)', '*h₃ed- (bite)', '*ḱḗr ~ *ḱr̥d-',
                '*mey- (change)', '*swer- (swear)',
                '-ese en', 'stem pod-', 'same as; -some',
                '-en#etymology 4', '-id#etymology 2', '-ose#etymology 1',
                'ine-pro', '*kh₂eyd-', '-ate', 'dis-', 'la-lat:polāris',
                'abactinal'):
        check(not gloss(raw), '真词素被当成英文释义剔掉了：%r' % (raw,))
    check(not gloss(None), 'None 被当成英文释义了')
    check(not gloss(''), '空串被当成英文释义了')
    check(not gloss('ine-pro'), '没有空白的单-token 词素被当成释义了')

    # 11.2 渲染层：整源只剩释义 → **整源不出**（词素行 + 详情行）
    only = {'etymology_db': [{'form': 'agent-noun suffix', 'type': 'suffix'}]}
    check(render('dilapidate', only, {'etymology_db': {'nmorph': 1}}) == [],
          '只剩英文释义的 source 还在出词素行/详情行：%r'
          % (render('dilapidate', only, {'etymology_db': {'nmorph': 1}}),))
    #      释义 + 真词素并存 → 只留真词素
    mixed = render('dilapidate',
                   {'etymology_db': [
                       {'form': '-ate', 'type': 'suffix'},
                       {'form': 'verb-forming suffix', 'type': 'suffix'},
                       {'form': 'dis-', 'type': 'prefix'}]}, {})
    check(mixed == ['  etymology_db 词素：-ate + dis-'],
          '释义与真词素并存时没只留真词素：%r' % (mixed,))
    #      ⚠️ 与查询词**无关**的真词素不许被当成释义连带剔掉
    #         （V11.52 那次 MISS 的同一个形状：判据只盯前半、忘了后半）
    unrelated = render('qqzz', {'morpholex': [
        {'form': 'take', 'type': 'root'}]}, {})
    check(unrelated == ['  morpholex 词素：take'],
          '与查询词无关的真词素被当成释义剔掉了：%r' % (unrelated,))

    # 11.3 真库：剔掉释义后**仍留内容**，且留下的每一段都不是英文释义
    h = AIHelper(db_path=MAIN_DB)
    for w in MORPH_GLOSS_KEPT:
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        if not body:
            check(False, '%s 剔掉释义后一条都不剩了 —— 夹具该换词' % w)
            continue
        for l in body:
            if ' 词素：' not in l:
                continue
            parts = l.split('词素：', 1)[1].split(' + ')
            bad = [p for p in parts if gloss(p.strip())]
            check(not bad,
                  '%s 的【词素切分】行里还留着英文释义：%r' % (w, bad))

    # 11.4 真库：**只剩释义**的词整段为空（且如实报缺失，不挂空标题）
    for w in MORPH_GLOSS_EMPTY:
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER)
        check(not body,
              '%s 只剩英文释义，整段却还挂着内容：%r' % (w, body))

    # 11.5 源码口径：判据的实现方式由真实事故倒逼，逐条钉住
    src = io.open(AI_SRC, encoding='utf-8').read()
    #      ⚠️ V11.57 起判据吃的是剥完注解的 `stripped`（顺序见 §13.5），
    #         所以这里只许钉「在渲染循环里被调过」，不许钉参数名。
    check('_is_gloss_morph_form(' in inspect.getsource(
        AIHelper._render_morpheme_block),
        '渲染前没调 _is_gloss_morph_form —— 判据与渲染分叉了')
    check("if '*' in s:" in morph_src(),
          '_is_gloss_morph_form 没有「含 `*` 就不算释义」—— '
          'PIE 重建形式（`*pel- (fold)`）会被连坐')
    #      ⚠️ 2026-10-19 V11.56 把这条形态判据抽成了共享的 `_is_morpheme_shape`，
    #         原来钉的**字面串**从此只活在 `_is_morpheme_shape` 里 —— 那就是空转：
    #         把 `_is_gloss_morph_form` 的循环整段删掉，字面串照样在，这条照样判绿
    #         （铁律 51：守卫报的是字形还是语义，每次都值得问一句）。
    #         改看**这个函数自己的函数体**。
    #      ⚠️ getsource 跟着函数对象走：`AIHelper._is_gloss_morph_form` 现在是
    #         morph_shape 里那个函数的别名，拿到的仍是真函数体（不是一行转发）。
    gsrc = inspect.getsource(AIHelper._is_gloss_morph_form)
    check('is_affix_shape(' in gsrc,
          '_is_gloss_morph_form 没有「token 像词缀就不算释义」—— '
          '逗号串真词素（`-āx, -ācis`）会被连坐')
    check("if ' ' not in s and '\\t' not in s:" in morph_src(),
          '_is_gloss_morph_form 没有「没空白就不算释义」的前置判断 —— '
          '单 token 词素会被误判')
    rule = src.split('DEEP_ANALYSIS_RULE_V115 = ')[1].split('"""')[1]
    i9 = rule.find('9. **')
    item9 = rule[i9:] if i9 >= 0 else ''
    check('英文释义' in item9,
          '第 9 条没跟 AI 讲清「英文说明文字不是词素」—— AI 会去解释它')

    # 11.6 数据形态哨兵（**抽样**，每 60 行取 1 行；全表真值在
    #      tests/measure_phrase_forms.py 的 A / B / C 节）。
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    scanned = n_gloss = 0
    collateral = []
    for _w, raw in conn.execute(
            'SELECT word, morphemes FROM words WHERE (rowid % 60) = 0 '
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for m in ms:
            if not isinstance(m, dict) or m.get('type') not in MORPHEME_TYPES:
                continue
            f = m.get('form')
            scanned += 1
            c = clean(f)
            if not usable(c):
                continue
            if not gloss(c):
                continue
            n_gloss += 1
            # 被判成释义的**不许**含真词素形态（`*` 或词缀 token）——
            # 若出现，说明判据被改坏了（假绿检验 B 项专盯这条）
            if '*' in c or any(t.startswith('-') or t.endswith('-')
                               for t in c.replace(',', ' ').split()):
                collateral.append(c)
    conn.close()
    check(scanned > 500,
          '哨兵只扫到 %d 条真词素 —— 抽样太稀，这条节会空转' % scanned)
    check(n_gloss > 10,
          '哨兵只碰到 %d 条英文释义 —— 判据在真库上几乎没生效，'
          '可能已经被绕过去了' % n_gloss)
    check(not collateral,
          '被判成「英文释义」的里头混进了真词素形态：%r' % (collateral[:3],))
    print('      · 真词素 %d 条 → 英文释义剔 %d 条' % (scanned, n_gloss))


def sec12_comma_forms():
    says('§12 词素切分不许有逗号串 form：-āx, -ācis 归一成 -āx/-ācis（V11.56）')
    _configure()
    from ai_helper import AIHelper, MORPHEME_TYPES, MORPH_BLOCK_HEADER

    render = AIHelper._render_morpheme_block
    norm = AIHelper._normalize_morph_variants

    # 12.0 纯函数自检：三桶各自的落点（`tests/measure_comma_forms.py` F/G 节实测）。
    #      F1 全是词缀/PIE 形式（156 条）→ **一个成员都不许丢**，只把分隔符归一；
    #      F2 词缀 + 混进来的英文释义（111 条）→ 剥掉释义，保住词缀；
    #      F3 一个词素形态都没有（36 条，多是**语言码**）→ 整条剔（返回 None）。
    f1 = {'-āx, -ācis': '-āx/-ācis',
          '-ize, -ise': '-ize/-ise',
          '-ar, -ary': '-ar/-ary',
          '-self, -selves': '-self/-selves',
          '-s, -es': '-s/-es',
          '*bʰerw-, *bʰrew-': '*bʰerw-/*bʰrew-',
          '-son, -eson, -esson, -essone, -essonne':
              '-son/-eson/-esson/-essone/-essonne'}
    f2 = {'bio-, life': 'bio-',
          'un-, not': 'un-',
          '-logy, branch of study, to speak': '-logy',
          'salmō, salmōn-': 'salmōn-',
          'vēlōci-, vēlōx': 'vēlōci-',
          '*iectus, jectus': '*iectus',
          'relūcent-, relūcēns': 'relūcent-'}
    f3 = ('gmw-cfr,lb', 'nds-de,lb', 'ar,fa-cls', 'es-ear,pt',
          'ca,roa-leo,pt', 'reed; small reed- or tube-shaped object')
    for raw, want in f1.items():
        got = norm(raw)
        check(got == want, 'F1 逗号串没被正确归一：%r → %r（要 %r）' % (raw, got, want))
        #      反向（本判据的头号风险）：归一**不许顺手丢成员**
        check(got is not None and len(got.split('/')) == len(raw.split(',')),
              'F1 归一后成员少了：%r → %r' % (raw, got))
    for raw, want in f2.items():
        got = norm(raw)
        check(got == want, 'F2 词缀+释义没剥干净：%r → %r（要 %r）' % (raw, got, want))
    for raw in f3:
        got = norm(raw)
        check(got is None, 'F3 语言码/纯释义没被整条剔：%r → %r' % (raw, got))

    # 12.1 反向：没有逗号/分号的**原样返回**，不许凭空加 `/`、不许被削
    for raw in ('pod-', '*kh₂eyd-', 'ine-pro', 'bio-', '-able', 'enm:-ist'):
        got = norm(raw)
        check(got == raw, '没有逗号的 form 被改了：%r → %r' % (raw, got))

    # 12.2 渲染层
    #      F1 → 渲染成**一个成分**（`-āx/-ācis`），不是 `-āx + -ācis`
    one = render('acity', {'etymology_db': [
        {'form': '-āx, -ācis', 'type': 'suffix'}]}, {})
    check(one == ['  etymology_db 词素：-āx/-ācis'],
          'F1 逗号串渲染错了：%r' % (one,))
    #      F2 → 只剩词缀
    two = render('biology', {'etymology_db': [
        {'form': 'bio-, life', 'type': 'prefix'},
        {'form': '-logy, branch of study, to speak', 'type': 'suffix'}]}, {})
    check(two == ['  etymology_db 词素：bio- + -logy'],
          'F2 词缀+释义渲染错了：%r' % (two,))
    #      F3 → 整源只剩语言码 → **整源不出**（词素行 + 详情行）
    lang = render('broad', {'etymology_db': [
        {'form': 'gmw-cfr,lb', 'type': 'root'}]},
        {'etymology_db': {'nmorph': 1}})
    check(lang == [], '只剩语言码的 source 还在出词素行/详情行：%r' % (lang,))
    #      ⚠️ 与查询词**无关**的真词素不许被连坐（V11.52 那次 MISS 的同一个形状）
    unrelated = render('qqzz', {'morpholex': [
        {'form': '-āx, -ācis', 'type': 'suffix'}]}, {})
    check(unrelated == ['  morpholex 词素：-āx/-ācis'],
          '与查询词无关的真词素被连坐了：%r' % (unrelated,))

    # 12.3 真库：改完**仍有内容**，且词素行里**不许再出现逗号/分号**
    h = AIHelper(db_path=MAIN_DB)
    for w in MORPH_COMMA_KEPT:
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        if not body:
            check(False, '%s 归一后一条都不剩了 —— 夹具该换词' % w)
            continue
        dirty = [l for l in body if ' 词素：' in l
                 and (',' in l.split('词素：', 1)[1])]
        check(not dirty, '%s 的【词素切分】行里还留着逗号：%r' % (w, dirty))

    # 12.4 真库：唯一的词素是**语言码**的词 → 整段为空（如实报缺失，不挂空标题）
    for w in MORPH_COMMA_EMPTY:
        ctx = _morph_ctx(h, w)
        body = _morph_body(ctx, MORPH_BLOCK_HEADER)
        check(not body, '%s 只有语言码，整段却还挂着内容：%r' % (w, body))

    # 12.5 源码口径
    src = io.open(AI_SRC, encoding='utf-8').read()
    #      ⚠️ 同上：V11.57 起它吃的是 `stripped`，§13.5 另有一条钉住
    #         「两步串上了」的断言，这里只钉「在渲染循环里被调过」。
    check('_normalize_morph_variants(' in inspect.getsource(
        AIHelper._render_morpheme_block),
        '渲染前没调 _normalize_morph_variants —— 判据与渲染分叉了')
    #      「词缀形态」这条概念**只许一份实现**，且两处**各用各的那一层**：
    #      `_is_gloss_morph_form` 用 `_is_affix_shape`（不含 `*`），
    #      `_normalize_morph_variants` 用 `_is_morpheme_shape`（含 `*`）。
    #      ⚠️ 并成一个会让 V11.55 的「含 `*`」那条被双重保护 → 假绿 B 项失去鉴别力。
    #      ⚠️ DEBT-004 起两个判据在 morph_shape.py；`AIHelper._xxx` 是别名，
    #         getsource 仍返回真函数体，所以这里只把**函数名**从 `_x(` 换成 `x(`。
    check('is_affix_shape(' in inspect.getsource(AIHelper._is_gloss_morph_form),
          '_is_gloss_morph_form 没走共享的 _is_affix_shape')
    check('is_morpheme_shape(' in inspect.getsource(AIHelper._normalize_morph_variants),
          '_normalize_morph_variants 没走共享的 _is_morpheme_shape')
    check("'*' in tok" in inspect.getsource(AIHelper._is_morpheme_shape),
          '_is_morpheme_shape 少了 PIE 重建形式那条 —— `*-istaz, *-ōstaz` 会被丢')
    check(not ('*' in inspect.getsource(AIHelper._is_affix_shape)
               and "'*' in tok" in inspect.getsource(AIHelper._is_affix_shape)),
          '_is_affix_shape 里混进了 `*` 判据 —— 会让 V11.55 的判据被双重保护')
    rule = src.split('DEEP_ANALYSIS_RULE_V115 = ')[1].split('"""')[1]
    i9 = rule.find('9. **')
    item9 = rule[i9:] if i9 >= 0 else ''
    #      ⚠️ 判据不许用「异体」两个字：第 9 条里本来就有「屈折与异体形式」，
    #         用它当判据会恒真（铁律 39：marker 必须特有）。
    check('不是两个成分相加' in item9,
          '第 9 条没跟 AI 讲清「`/` 是同一词素的异体、不是相加」')

    # 12.6 数据形态哨兵（**抽样**，每 20 行取 1 行；全表真值在
    #      tests/measure_comma_forms.py 的 A / F / G 节）
    #      ⚠️ 抽样密度要够：逗号串全表只有 303 条（0.10%），
    #         按 V11.55 那节的 1/60 抽可能抽到 0 条 → 本节空转（铁律 54）。
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    scanned = n_comma = 0
    residual = []
    for _w, raw in conn.execute(
            'SELECT word, morphemes FROM words WHERE (rowid % 20) = 0 '
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for m in ms:
            if not isinstance(m, dict) or m.get('type') not in MORPHEME_TYPES:
                continue
            scanned += 1
            f = m.get('form')
            c = AIHelper._clean_morph_form(f)
            if not AIHelper._usable_morph_form(c):
                continue
            if AIHelper._is_gloss_morph_form(c):
                continue
            if ',' not in c and ';' not in c:
                continue
            n_comma += 1
            got = norm(c)
            if got is not None and (',' in got or ';' in got):
                residual.append((c, got))
    conn.close()
    check(scanned > 5000,
          '哨兵只扫到 %d 条真词素 —— 抽样太稀，这条节会空转' % scanned)
    check(n_comma >= 3,
          '哨兵只碰到 %d 条逗号串 —— 本节在真库上几乎没生效（抽样太稀或判据被绕过了）'
          % n_comma)
    check(not residual,
          '归一半的逗号串里还剩逗号/分号：%r' % (residual[:3],))
    print('      · 真词素 %d 条 → 逗号串命中 %d 条（全表真值 303 条）'
          % (scanned, n_comma))


def sec13_annotation_forms():
    says('§13 真词根后面不许挂注解：*pel- (fold) → *pel-、-en#etymology 4 → -en（V11.57）')
    _configure()
    from ai_helper import AIHelper, MORPHEME_TYPES, MORPH_BLOCK_HEADER

    render = AIHelper._render_morpheme_block
    strip = AIHelper._strip_morph_annotation

    # 13.0 纯函数自检：三刀各自的落点（数值来自
    #      `tests/measure_dirty_suffix_forms.py` B/B2 节 +
    #      `tests/measure_annotation_strip_scope.py` 全表扫描）。
    #      ① `#anchor`（可带尾部序号）② ` X: 释义`（`:` 后紧跟空白才算）
    #      ③ 独立成 token 的 `(...)`（括号前后都是空白 / 边界）
    anchor = {'-en#etymology 4': '-en',
              '-id#etymology 2': '-id',
              '-ose#etymology 1': '-ose',
              '-i#english': '-i',
              # ⚠️ 锚点那刀**不吃空白**：这两种 form 里根本没有空格，
              #    不在「含空白」那一桶里（全表 113 条都是这个形状）。
              'al-#etymology_2': 'al-',
              'an-#prefix_2': 'an-'}
    colon = {'-archy: rule': '-archy',
             '-er: forming agent nouns': '-er',
             '-ine/-o: forming diminutives': '-ine/-o'}
    paren = {'*pel- (fold)': '*pel-',
             '*lendʰ- (land)': '*lendʰ-',
             '*h₃ed- (bite)': '*h₃ed-',
             '*h₂el- (grow)': '*h₂el-',
             # ⚠️ s-mobile：剥掉的是后半个 ` (turn)`，前半个 `*(s)ker-` 不许动
             '*(s)ker- (turn)': '*(s)ker-'}
    #      ⚠️ 三刀各写各的消息字面量，不许用 `%s没剥干净` 拼出来：
    #         拼出来的串在源码里 grep 不到，假绿检验就认不出**是哪一刀**坏了
    #         （只能认出「有一条没剥干净」，A/B/C 三项会一起命中同一条 → 分不清）。
    for raw, want in anchor.items():
        got = strip(raw)
        check(got == want, '锚点没剥干净：%r → %r（要 %r）' % (raw, got, want))
    for raw, want in colon.items():
        got = strip(raw)
        check(got == want, '冒号释义没剥干净：%r → %r（要 %r）' % (raw, got, want))
    for raw, want in paren.items():
        got = strip(raw)
        check(got == want, '独立括号没剥干净：%r → %r（要 %r）' % (raw, got, want))
    #      反向（三刀共同的头号风险）：剥完之后**还得是个词素**
    for raw, want in list(anchor.items()) + list(colon.items()) + list(paren.items()):
        check(AIHelper._usable_morph_form(want),
              '剥完连「有没有字母数字」都过不了：%r → %r' % (raw, want))

    # 13.1 反向：这些**不许被剥**。每一条都对应一个「照直觉写就会误伤」的形状。
    #      ⚠️ 消息按「这条为什么不许剥」分三段写死字面量，不许统一成
    #         `'本不该被剥的 form 被改了（%s）' % why` —— `why` 拼出来的串
    #         在源码里 grep 不到，假绿检验就分不清是哪一刀坏了（B 与 E 会
    #         一起命中同一条消息，看着都 HIT，其实只知道「有东西被削了」）。
    s_mobile = ('*(s)ker-', '*(kr)puh', 'chlo(ro)-', '-aci(ty)')
    for raw in s_mobile:
        got = strip(raw)
        check(got == raw,
              '本不该被剥的 form 被改了（括号不是独立 token → s-mobile / 行内缩写）：'
              '%r → %r' % (raw, got))
    got = strip('bꜣjr b-ba-a-y:r*z1-p1')
    check(got == 'bꜣjr b-ba-a-y:r*z1-p1',
          '本不该被剥的 form 被改了（冒号后面是字母 → 埃及学转写，不是释义分隔符）：'
          '%r → %r' % ('bꜣjr b-ba-a-y:r*z1-p1', got))
    for raw in ('*ḱḗr ~ *ḱr̥d-', '*in gagin'):
        got = strip(raw)
        check(got == raw,
              '本不该被剥的 form 被改了（真 PIE：空白是本体的一部分）：%r → %r'
              % (raw, got))
    got = strip('*kawəs- / kawes-')
    check(got == '*kawəs- / kawes-',
          '本不该被剥的 form 被改了（V11.56 归一出来的异体，不许被再削）：'
          '%r → %r' % ('*kawəs- / kawes-', got))
    got = strip('*pel- (fold')
    check(got == '*pel- (fold',
          '括号配不成对时没原样返回，被硬截断成了假词根：%r → %r'
          % ('*pel- (fold', got))

    # 13.2 渲染层：三刀都真的走进了渲染循环
    one = render('abolish', {'etymology_db': [
        {'form': '*h₂el- (grow)', 'type': 'root'}]}, {})
    check(one == ['  etymology_db 词素：*h₂el-'],
          '括号释义在渲染路径上没剥：%r' % (one,))
    two = render('range', {'etymology_db': [
        {'form': '*(s)ker- (turn)', 'type': 'root'}]}, {})
    check(two == ['  etymology_db 词素：*(s)ker-'],
          's-mobile 在渲染路径上被削了：%r' % (two,))
    thr = render('acarid', {'etymology_db': [
        {'form': '-id#etymology 2', 'type': 'suffix'}]}, {})
    check(thr == ['  etymology_db 词素：-id'],
          '锚点在渲染路径上没剥：%r' % (thr,))
    fou = render('binarchy', {'etymology_db': [
        {'form': '-archy: rule', 'type': 'suffix'}]}, {})
    check(fou == ['  etymology_db 词素：-archy'],
          '冒号释义在渲染路径上没剥：%r' % (fou,))
    #      两步流水线：`-ine, -o: forming diminutives` → 先剥注解 → 再归一成 `-ine/-o`
    fif = render('-ino', {'etymology_db': [
        {'form': '-ine, -o: forming diminutives', 'type': 'suffix'}]}, {})
    check(fif == ['  etymology_db 词素：-ine/-o'],
          'V11.56 归一 + 本版剥注解没串起来：%r' % (fif,))
    #      整条剥空 → **整源不出**（词素行 + 详情行）
    empty = render('broad', {'etymology_db': [
        {'form': '(fold)', 'type': 'root'}]}, {'etymology_db': {'nmorph': 1}})
    check(empty == [], '整条都是注解的 source 还在出词素行/详情行：%r' % (empty,))

    # 13.3 真库：改完**仍有内容**，且那截脏注解必须消失
    h = AIHelper(db_path=MAIN_DB)
    cache = {}

    def _body(w):
        if w not in cache:
            ctx = _morph_ctx(h, w)
            cache[w] = _morph_body(ctx, MORPH_BLOCK_HEADER) or []
        return cache[w]

    for w in MORPH_ANNO_KEPT:
        body = _body(w)
        if not body:
            check(False, '%s 剥完注解后一条都不剩 —— 夹具该换词' % w)
            continue
        joined = '\n'.join(body)
        for frag in [f for ww, f in MORPH_ANNO_DIRTY if ww == w]:
            check(frag not in joined,
                  '%s 的【词素切分】里还留着注解 %r：%r' % (w, frag, joined[:120]))

    # 13.4 真库：**不许被剥**的那批（真 PIE / 内嵌括号 / 埃及学转写）
    for w, frag in MORPH_ANNO_UNTOUCHED:
        body = _body(w)
        if not body:
            check(False, '%s 整段空了 —— 夹具该换词' % w)
            continue
        joined = '\n'.join(body)
        check(frag in joined,
              '%s 的真数据被削了，找不到 %r：%r' % (w, frag, joined[:120]))

    # 13.5 源码口径
    src = io.open(AI_SRC, encoding='utf-8').read()
    body_src = inspect.getsource(AIHelper._render_morpheme_block)
    i_strip = body_src.find('_strip_morph_annotation(')
    i_gloss = body_src.find('_is_gloss_morph_form(')
    i_usable = body_src.find('_usable_morph_form(stripped)')
    check(i_strip >= 0, '渲染循环里没调 _strip_morph_annotation —— 判据与渲染分叉了')
    #      ⚠️ 顺序本身就是设计：剥完剩下的才是「词根本体」，
    #         拿它去判「整串是不是英文释义」才准（`*pel- (fold)` 剥前带空白，
    #         但它是真词根；`-en#etymology 4` 剥完才不像释义串）。
    check(0 <= i_strip < i_gloss,
          '剥注解必须排在 _is_gloss_morph_form **之前**（现在是 %d / %d）'
          % (i_strip, i_gloss))
    check(0 <= i_strip < i_usable,
          '剥完必须**再过一遍** _usable_morph_form（`(fold)` 剥完是空的）')
    check('_normalize_morph_variants(stripped)' in src,
          '归一用的还是剥之前的 cleaned —— 两步没串上')
    #      铁律 1：剥的函数里不许顺手判一次「能不能用」—— 那会让 `(fold)`
    #      在函数内部被静默丢弃，「剥完变空 1 条」这个数字再也没人报得出来。
    #      ⚠️ 只查 docstring **之外**的代码：本函数的 docstring 里就该写明
    #         「交给 `_usable_morph_form` 复判」（那是给人看的约定，不是第二份判据）。
    strip_src = inspect.getsource(AIHelper._strip_morph_annotation)
    strip_code = re.sub(r'"""[\s\S]*?"""', '', strip_src)
    check('_usable_morph_form' not in strip_code,
          '_strip_morph_annotation 里混进了 _usable_morph_form —— 判据两份了')

    # 13.6 数据形态哨兵（**抽样**，每 20 行取 1 行；全表真值在
    #      tests/measure_annotation_strip_scope.py）
    #      ⚠️ 抽样密度要够：本版改动 514 条，1/20 抽大约能碰到 25 条（铁律 54）。
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    scanned = n_changed = 0
    paren_before = paren_after = 0
    embedded_after = 0
    for _w, raw in conn.execute(
            'SELECT word, morphemes FROM words WHERE (rowid % 20) = 0 '
            "AND morphemes IS NOT NULL AND morphemes != '' AND morphemes != '[]'"):
        try:
            ms = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for m in ms:
            if not isinstance(m, dict) or m.get('type') not in MORPHEME_TYPES:
                continue
            c = AIHelper._clean_morph_form(m.get('form'))
            if not AIHelper._usable_morph_form(c):
                continue
            if AIHelper._is_gloss_morph_form(c):
                continue
            scanned += 1
            paren_before += c.count('(')
            s = strip(c)
            if s != c:
                n_changed += 1
            paren_after += s.count('(')
            if '(' in s:
                embedded_after += 1
    conn.close()
    check(scanned > 5000,
          '哨兵只扫到 %d 条真词素 —— 抽样太稀，本节会空转' % scanned)
    check(n_changed >= 3,
          '哨兵只碰到 %d 条被改的 —— 本节在真库上几乎没生效' % n_changed)
    check(paren_after < paren_before,
          '剥完之后左括号一个都没少（%d → %d）—— 这一刀在真库上没落下去'
          % (paren_before, paren_after))
    #      反向：内嵌括号必须**还在**。这一条要是红了，说明改成了「有括号就剥」
    check(embedded_after >= 1,
          '剥完之后一条内嵌括号都不剩了 —— s-mobile 那批（真库 1,217 行）被削了')
    print('      · 真词素 %d 条 → 改动 %d 条；左括号 %d → %d；'
          '仍含括号 %d 条（内嵌，不许剥）'
          % (scanned, n_changed, paren_before, paren_after, embedded_after))


def sec14_etymology_chain():
    says('§14 词源链：涉及语言 / PIE 重建形式 / 直接来源（V11.58）')
    _configure()
    from ai_helper import AIHelper, MORPHEME_TYPES

    chain = AIHelper._render_etymology_chain

    # 14.0 空内容不许假装有：三种「看起来有数据其实没有」的形状
    for ed in ({}, {'language_chain': []}, {'pie_roots': []},
               {'language_chain': None, 'pie_root': ''},
               {'origin_language': '', 'origin_forms': []},
               {'language_chain': ['', '  ']}):
        got = chain({'etymology_db': ed})
        check(got == [],
              '空 Details 竟然渲染出了词源链（打空标题的前车之鉴）：%r → %r'
              % (ed, got))
    check(chain(None) == [] and chain({}) == [],
          'None / 空 dict 不许出词源链行')
    #      非 dict 的值不许把它带崩（真库里有 JSON 数组等非 dict 形状）
    check(chain({'x': ['not', 'a', 'dict']}) == [],
          'etymology_detail 的值不是 dict 时不许出词源链行')

    # 14.1 三个字段各自的落点（样本形状取自真库：`biology` / `history` / `dog`）
    one = {'language_chain': ['Proto-Indo-European', 'Ancient Greek', 'Latin']}
    got = chain({'etymology_db': one})
    check(got == ['  涉及语言：Proto-Indo-European、Ancient Greek、Latin'],
          'language_chain 渲染不对：%r' % (got,))
    one = {'pie_roots': ['*gʷeyh₃-', '*leǵ-'], 'pie_root': '*gʷeyh₃-'}
    got = chain({'etymology_db': one})
    check(got == ['  PIE 重建形式：*gʷeyh₃- / *leǵ-'],
          'pie_roots 渲染不对：%r' % (got,))
    one = {'origin_language': 'Latin', 'origin_forms': ['biologia']}
    got = chain({'etymology_db': one})
    check(got == ['  直接来源：biologia（Latin）'],
          'origin_* 渲染不对：%r' % (got,))
    #      `pie_roots` 缺失时退回 `pie_root`（冗余字段，两个都存在）
    got = chain({'etymology_db': {'pie_root': '*h₁ed-'}})
    check(got == ['  PIE 重建形式：*h₁ed-'],
          '只有 pie_root（没有 pie_roots）时不认了：%r' % (got,))

    # 14.2 **不许画箭头** —— `language_chain` 是出现顺序去重，不是年代顺序。
    #      实测 66,914 条：PIE 在首 48.9% / 在末 3.5% / 两端都不是 47.6%，
    #      另有 15,255 条以 `English` 开头。画 `→` 等于断言方向，一半会读反。
    got = chain({'etymology_db': {
        'language_chain': ['English', 'Old English', 'Proto-Germanic']}})
    check(got == ['  涉及语言：English、Old English、Proto-Germanic'],
          'language_chain 被画成了别的样子：%r' % (got,))
    joined = ''.join(got)
    check('→' not in joined and '->' not in joined and '›' not in joined,
          '涉及语言那条行里出现了方向箭头 —— language_chain 不是年代顺序，'
          '画箭头等于断言演变方向：%r' % (joined,))
    check('涉及语言' in joined,
          '标签不是「涉及语言」——改名会让「这是条路径」的错觉回来：%r' % (joined,))

    # 14.3 反向：不许叫「PIE 词根」。实测 78.0% 的元素剥掉 `*` 后是词缀形状
    #      （`*-tōr` / `*-os` / `*-éh₂`），70.7% 的词第一个元素就是词缀。
    got = chain({'etymology_db': {'pie_roots': ['*-tōr', '*-os']}})
    joined = ''.join(got)
    check('PIE 重建形式' in joined,
          'PIE 那行丢了「重建形式」这个说法：%r' % (joined,))
    check('PIE 词根' not in joined,
          'PIE 那行自称「词根」—— 78%% 的元素其实是词缀，这是在撒谎：%r'
          % (joined,))
    check('源头' not in joined,
          '直接来源那行自称「源头」—— origin_* 的正确性依赖 links 顺序，'
          '不能拍胸脯：%r' % (joined,))

    # 14.4 超限必须报数（铁律 2：隐藏必须报数）
    got = chain({'etymology_db': {
        'language_chain': ['L%d' % i for i in range(15)]}})
    joined = got[0]
    check('（另有5个）' in joined,
          '语言超过上限没报数（.hidden 了 5 个语言）：%r' % (joined,))
    got = chain({'etymology_db': {
        'pie_roots': ['*r%d' % i for i in range(10)]}})
    joined = got[0]
    check('（另有4个）' in joined,
          'PIE 形式超过上限没报数：%r' % (joined,))
    got = chain({'etymology_db': {
        'origin_language': 'Latin',
        'origin_forms': ['f%d' % i for i in range(9)]}})
    joined = got[0]
    check('（另有5个）' in joined,
          '直接来源形式超过上限没报数：%r' % (joined,))

    # 14.5 多源去重：同一个源给了两份一样的链不许出两遍
    same = {'language_chain': ['Latin'], 'origin_language': 'Latin'}
    got = chain({'etymology_db': same, 'another_src': dict(same)})
    check(got.count(got[0]) == 1 if got else True,
          '两个源给了同一条链，词源链行重复了：%r' % (got,))
    #      但不同内容的源要各自出
    got = chain({'a': {'language_chain': ['Latin']},
                 'b': {'language_chain': ['Greek']}})
    check(len(got) == 2, '两个不同内容的源只出了一行：%r' % (got,))

    # 14.6 渲染联动：`build_context` 里「打不打标题」与【数据边界】共用同一个判据。
    #      不许出现 `bool(etym_detail_by_source)` 那种旧形状（那列 100% 非空）。
    #
    # ⚠️ 这里**不许只查源码里有没有那串字**（2026-10-19 真事故，铁律 58 的反向版）：
    #    第一版写了 `check('_render_etymology_chain(etym_detail_by_source)' in src)`
    #    与 `check('bool(chain_lines))' in src)`，**把实现换成 `chain_lines = []`
    #    照样全绿** —— 那两串还在注释与【数据边界】里（`bool(chain_lines))` 甚至
    #    在旧写法里就出现过）。**「字在源码里」不等于「它在干活」。**
    #    现在改成：从源码里**取出** title 判据与边界那一项，把改坏后的文本喂回去，
    #    判据必须跟着变 —— 这样删掉/换掉任何一处，下面的断言就会红。
    import re as _re
    src = io.open(AI_SRC, encoding='utf-8').read()
    check('_render_etymology_chain(etym_detail_by_source)' in src,
          'build_context 没调用 _render_etymology_chain')
    m_title = _re.search(
        r'\n(\s+)chain_lines = self\._render_etymology_chain\('
        r'etym_detail_by_source\)\n\s+if ([A-Za-z_]+):\n', src)
    check(m_title is not None,
          '找不到「先渲染、再用返回值判标题」那两行 —— 判据可能又被写成了别的形状')
    if m_title:
        check(m_title.group(2) == 'chain_lines',
              '标题判据判的不是 chain_lines（而是 %r）—— 渲染与判据分叉了'
              % (m_title.group(2),))
        #      改坏：把渲染换成空列表 → 判据必须跟着变成「永假」
        mutated = src[:m_title.start(0)] + (
            '\n%schain_lines = []\n%sif chain_lines:\n'
            % (m_title.group(1), m_title.group(1))) + src[m_title.end():]
        m2 = _re.search(r'\n(\s+)chain_lines = \[\]\n\s+if chain_lines:\n', mutated)
        check(m2 is not None,
              '把渲染换成空列表后判据仍然成立 —— 标题判据没跟着渲染走（空标题会回来）')
        #      反向：把判据换成旧形状 → 必须能被下面这条源码断言抓出来
        old_shape = src[:m_title.start(0)] + (
            '\n%sif etym_detail_by_source:\n' % m_title.group(1)) + src[m_title.end():]
        check('if etym_detail_by_source:\n' in old_shape,
              '反向构造失败：替换后没出现旧形状')  # 只是证明上面那个替换真的改了东西
        check(old_shape != src, '反向构造没改动任何字符 —— 这条断言是空转的')
    #      【数据边界】那一项必须与 title 共用同一个变量
    m_bound = _re.search(
        r"\('词源链（涉及语言/PIE形式/直接来源）',\s*\n\s*bool\(([A-Za-z_]+)\)\)", src)
    check(m_bound is not None,
          '【数据边界】里找不到词源链那一项 —— 标题与边界会分叉')
    if m_bound:
        check(m_bound.group(1) == 'chain_lines',
              '【数据边界】判的不是 chain_lines（而是 %r）—— 与标题分叉了'
              % (m_bound.group(1),))
    body = inspect.getsource(AIHelper._render_etymology_chain)
    check("ed.get('etymology_db')" not in body,
          '_render_etymology_chain 里写死了来源名 etymology_db —— '
          '写来源名就得靠人记得改')

    # 14.7 真数据哨兵：这一刀在真库上真的落下了（全表真值在
    #      tests/measure_etymology_fields.py；这里必须断言到**正值**，不许空转）
    conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    scanned = hit = 0
    n_chain = n_pie = n_origin = 0
    for raw, in conn.execute(
            "SELECT etymology_detail FROM words WHERE source='etymology_db' "
            'AND (rowid % 40) = 0'):
        try:
            ed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(ed, dict):
            continue
        scanned += 1
        got = chain({'etymology_db': ed})
        if got:
            hit += 1
            joined = ''.join(got)
            if '涉及语言' in joined:
                n_chain += 1
            if 'PIE 重建形式' in joined:
                n_pie += 1
            if '直接来源' in joined:
                n_origin += 1
    conn.close()
    check(scanned > 3000,
          '哨兵只扫到 %d 行 —— 抽样太稀，本节会空转' % scanned)
    check(hit > 100,
          '哨兵只碰到 %d 行有词源链 —— 本节在真库上几乎没生效' % hit)
    check(n_chain > 100, '真库上没跑出「涉及语言」行（%d 条）' % n_chain)
    check(n_pie > 20, '真库上没跑出「PIE 重建形式」行（%d 条）' % n_pie)
    check(n_origin > 20, '真库上没跑出「直接来源」行（%d 条）' % n_origin)
    check(n_chain >= n_pie,
          '「涉及语言」比「PIE 重建形式」还少（%d < %d）—— 与全表口径相反'
          % (n_chain, n_pie))
    print('      · etymology_db 抽 %d 行 → 有词源链 %d 行'
          '（语言 %d / PIE %d / 直接来源 %d）'
          % (scanned, hit, n_chain, n_pie, n_origin))


def sec15_citation_truncation():
    says('§15 引用条目截断必须报数（V11.59）')
    _configure()
    from ai_helper import (AIHelper, CITATION_CAP_PER_TYPE, CITATION_CAP_TOTAL)

    # 三个都是**普通方法**（第一个参数是 self），所以先造一个实例再取绑定方法；
    # 直接取 AIHelper._build_citations 会少传 self（第一次就这么炸的）。
    _h = [None]

    def helper():
        if _h[0] is None:
            _h[0] = AIHelper(db_path=MAIN_DB)
        return _h[0]

    build = lambda infos: helper()._build_citations(infos)
    stats_of = lambda infos: helper()._build_citation_stats(infos)
    render = lambda st: helper()._render_citation_boundary(st)

    def wi(word, relations):
        return {'word': word, 'metadata': {}, 'relations': relations}

    def rel(target, source='kaikki'):
        return {'target': target, 'source': source,
                'slot': '%s / x' % source}

    # 15.0 两个上限必须是**常量**，不许又写回函数里的局部变量
    #      （写回局部变量 = 第二份实现；改常量却不改用法 = 守卫看不见）
    src = inspect.getsource(AIHelper._build_citations)
    check('cap_per_type = CITATION_CAP_PER_TYPE' in src,
          '「每类 N 条」的上限不是从常量读的（又写成了字面量）')
    check('cap_total = CITATION_CAP_TOTAL' in src,
          '「总数 M 条」的上限不是从常量读的（又写成了字面量）')
    check((CITATION_CAP_PER_TYPE, CITATION_CAP_TOTAL) == (5, 20),
          '两个上限被改成了 %r —— 与文档/实测口径不符'
          % ((CITATION_CAP_PER_TYPE, CITATION_CAP_TOTAL),))

    # 15.0b 结构契约：citations 里**每一条**都必须带 `truncated: False`。
    #       这是前端 / 旧调用方的向后兼容面 —— 少了这个键，老代码读 `c['truncated']`
    #       会 KeyError；而「被砍的那些不在列表里」这件事由 stats 负责说，不靠这个键。
    #       （哨兵放 15.8 的真数据上一起验，这里只钉结构。）

    # 15.1 空输入：三个函数都得给「干净的 0」，不许抛异常、不许假装有截断
    check(build([]) == [], '空 word_infos 时 citations 必须为空列表')
    st0 = stats_of([])
    check(st0['available'] == 0 and st0['kept'] == 0
          and st0['dropped'] == 0 and st0['truncated'] is False,
          '空 word_infos 的 stats 不是干净 0：%r' % (st0,))
    check(render(None) == [], 'stats 传 None（旧调用方）时不许渲染边界')
    check(render({}) == [], 'stats 是空 dict 时不许渲染边界')
    check(render(st0) == [], '没截断（全 0）时不许渲染边界 —— 打空标题是 V11.50 的事故')

    # 15.2 未截断：`truncated` 必须是 False，边界行数必须是 0
    small = wi('demo', {'antonym': [rel('a1'), rel('a2')],
                        'synonym': [rel('s1', 'wordnet')]})
    st = stats_of([small])
    check(st['available'] == 3 and st['kept'] == 3 and st['dropped'] == 0,
          '小样本 stats 不对：available=%r kept=%r dropped=%r'
          % (st['available'], st['kept'], st['dropped']))
    check(st['truncated'] is False, '小样本明明没截断，却标了 truncated')
    check(len(build([small])) == 3, '小样本 citations 条数不对')
    check(all(c.get('truncated') is False for c in build([small])),
          'citations 的每条都必须带 truncated: False（后端向前兼容面）')
    check(render(st) == [], '小样本明明没截断，却渲染了【引用边界】')

    # 15.3 per-type 截断：每类 5 条，第 6 条起砍 —— 且**要报出来**
    many = wi('demo', {'synonym': [rel('s%d' % i) for i in range(9)]})
    check(len(build([many])) == CITATION_CAP_PER_TYPE,
          '每类 5 条的上限没生效：%d 条' % len(build([many])))
    st = stats_of([many])
    check(st['available'] == 9, 'per-type 截断时 available 不认了：%r' % (st['available'],))
    check(st['kept'] == CITATION_CAP_PER_TYPE, 'per-type 截断时 kept 不对：%r' % (st['kept'],))
    check(st['dropped_per_type'] == 4,
          'per-type 砍掉 4 条没数对：%r（应 9−5=4）' % (st['dropped_per_type'],))
    check(st['dropped_total'] == 0, 'per-type 截断不该记到 total 头上')
    check(st['truncated'] is True, 'per-type 截断了却标 truncated=False')
    joined = '\n'.join(render(st))
    check('每个关系类型最多 5 条' in joined,
          'per-type 截断没在边界里说清「每类 5 条」：%r' % (joined,))
    check('砍掉 4 条' in joined, 'per-type 截断没报出被砍的条数：%r' % (joined,))
    # 15.3b 三个类型数：9 条同义词只来自 1 个类型 → 分母是 1，饿死 0
    check((st['types_total'], st['types_kept'], st['types_starved']) == (1, 1, 0),
          '关系类型数不对：total=%r kept=%r starved=%r（应 1/1/0）'
          % (st['types_total'], st['types_kept'], st['types_starved']))

    # 15.4 total 截断：总数 20 —— 而且**一个词就能吃满**（实测 96.7% 的常用词如此）
    wide = wi('demo', {'t%s' % c: [rel('%s%d' % (c, i)) for i in range(5)]
                       for c in 'abcdef'})
    check(len(build([wide])) == CITATION_CAP_TOTAL,
          '总数 20 的上限没生效：%d 条' % len(build([wide])))
    st = stats_of([wide])
    check(st['available'] == 30, 'total 截断时 available 不认了：%r' % (st['available'],))
    check(st['kept'] == CITATION_CAP_TOTAL, 'total 截断时 kept 不对：%r' % (st['kept'],))
    check(st['dropped_total'] == 10,
          'total 砍掉 10 条没数对：%r（应 30−20=10）' % (st['dropped_total'],))
    check(st['dropped_per_type'] == 0, 'total 截断不该记到 per-type 头上')
    joined = '\n'.join(render(st))
    check('总数最多 20 条' in joined, 'total 截断没在边界里说清「总数 20」：%r' % (joined,))
    check('砍掉 10 条' in joined, 'total 截断没报出被砍的条数：%r' % (joined,))
    # 15.4b 被砍掉的类型也是「一条都没进」—— 不能只数词内饿死，还要数被总数挤掉的
    check((st['types_total'], st['types_kept']) == (6, 4),
          'total 截断下的类型数不对：total=%r kept=%r（应 6/4）'
          % (st['types_total'], st['types_kept']))
    check(st['types_starved'] == 2,
          '总数为 20 时后两个类型一条都没进，types_starved 却是 %r' % (st['types_starved'],))

    # 15.5 **饿死**：20 条被吃满之后，后面的词一条都进不来 —— 这个必须报
    two = [wi('first', {'t%s' % c: [rel('%s%d' % (c, i)) for i in range(5)]
                        for c in 'abcde'}),          # 25 条，够吃满 20
           wi('second', {'synonym': [rel('x1')]})]   # 一条都进不来
    got = build(two)
    check(len(got) == CITATION_CAP_TOTAL, '两词合计应正好 20 条：%d' % len(got))
    check(all(c['word'] == 'first' for c in got),
          '第二个词竟然挤进了 citations —— 与「总数满就 return」的实测不符')
    st = stats_of(two)
    check(st['types_starved'] >= 1,
          '第二个词的关系类型全被饿死，types_starved 却是 %r' % (st['types_starved'],))
    check('一条都没有' in '\n'.join(render(st)),
          '「有类型一条都没进引用列表」没在边界里说明')

    # 15.6 反方向：**不许虚报**。没被截断时不许出现任何边界文字
    check('\n'.join(render(stats_of([small]))) == '',
          '没截断时不许产出任何边界文字')

    # 15.7 恒等式：kept + dropped 必须等于 available（三个数不许各自漂）
    for name, sample in (('per-type', [many]), ('total', [wide]), ('two', two)):
        s = stats_of(sample)
        check(s['kept'] + s['dropped'] == s['available'],
              '%s 装配不守恒：kept %r + dropped %r != available %r'
              % (name, s['kept'], s['dropped'], s['available']))
        check(s['dropped'] == s['dropped_per_type'] + s['dropped_total'],
              '%s 的 dropped 不等于两个分项之和' % name)

    # 15.8 真库哨兵：caps 在真数据上确实生效，而且这两个数**永远**对得上
    conn = sqlite3.connect(MAIN_DB)
    rows = conn.execute(
        'SELECT word FROM relations GROUP BY word ORDER BY COUNT(*) DESC LIMIT 40'
    ).fetchall()
    conn.close()
    h = helper()
    scanned = hit = capped = 0
    bad = []
    for (w,) in rows:
        info = h.query_word_info(w)
        if not info:
            continue
        scanned += 1
        cits = build([info])
        st = stats_of([info])
        if st['available']:
            hit += 1
        if len(cits) != st['kept']:
            bad.append('%s: citations %d != kept %d' % (w, len(cits), st['kept']))
        if st['kept'] + st['dropped'] != st['available']:
            bad.append('%s: 不守恒 %r' % (w, st))
        if st['truncated']:
            capped += 1
    check(not bad, '真库上 citations 与 stats 对不上：%s' % ('；'.join(bad[:3]),))
    check(scanned > 30, '真库哨兵只扫到 %d 个词' % scanned)
    check(hit > 30, '真库哨兵里有可引用条目的词只有 %d 个' % hit)
    check(capped > 30,
          '真库上被截断的词只有 %d 个 —— 与实测（关系最多的词 100%% 被截断）相反'
          % capped)
    print('      · 真库抽 %d 个关系最多的词 → %d 个有可引用条目、%d 个被截断'
          % (scanned, hit, capped))


def main():
    print('=' * 74)
    print('check_ai_context —— V11.59 AI 上下文守卫（15 节）')
    print('=' * 74)
    for f in (MAIN_DB, os.path.join(DATA, 'collocations.db'),
              os.path.join(DATA, 'ecdict.db'), os.path.join(DATA, 'wordfreq.db'),
              os.path.join(DATA, 'oewn.db'), os.path.join(DATA, 'cmudict.db'),
              os.path.join(DATA, 'polarity.db'),
              os.path.join(DATA, 'word_family.db')):
        if not os.path.exists(f):
            print('  缺少 %s —— 守卫无法运行' % f)
            return 2

    # V11.134 起主库允许不带 MorphoLex 源（本机数据包就没有）。
    # 这个守卫有十几条夹具是「morpholex 有数据」的词；源不在时它们必然
    # 报「夹具失效」，那是**数据包不完整**，不是代码坏了 —— 按 SKIP 处理，
    # 不拿缺源的数据包判红。有 morpholex 的官方数据包仍会跑完整 15 节。
    _conn = sqlite3.connect('file:%s?mode=ro' % MAIN_DB, uri=True)
    try:
        _has_morpholex = _conn.execute(
            "SELECT 1 FROM relations WHERE sources LIKE '%morpholex%' LIMIT 1"
        ).fetchone()
    finally:
        _conn.close()
    if not _has_morpholex:
        print('  [SKIP] 本机主库没有 morpholex 源 —— 词素夹具无法验证；'
              '官方数据包带 MorphoLex 时会跑完整 15 节')
        return 2

    sec1_wiring()
    sec2_accounting()
    sec3_no_lying()
    sec4_selfcheck()
    sec5_source_text()
    sec6_morpheme_block()
    sec7_morpheme_types()
    sec8_trivial_morph()
    sec9_placeholder_forms()
    sec10_internal_markers()
    sec11_gloss_forms()
    sec12_comma_forms()
    sec13_annotation_forms()
    sec14_etymology_chain()
    sec15_citation_truncation()

    print('\n' + '-' * 74)
    print('通过 %d 项' % PASS[0])
    if FAIL:
        print('失败 %d 项：' % len(FAIL))
        for m in FAIL:
            print('  ✗ ' + m)
        return 1
    print('全部通过 ✅')
    return 0


if __name__ == '__main__':
    sys.exit(main())
