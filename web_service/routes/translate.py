#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""翻译接口：/api/translate（P3 从 web_api.py 拆出）。

一个 handler，但它是全仓最长的（289 行、7 个出口、四层链路：TM → 术语表 → 释义模板 → MT）。
它连带把**只属于它**的四个助手与两份常量带走了：

  `_MINI_TRANSLATIONS` / `_TM_DOWN_WARNED` / `_warn_tm_down_once` /
  `_ai_available` / `_ai_model` / `_ai_block`

判据是"唯一调用者搬了，它就得跟着搬"（P2 那条规矩的字面执行）：把这些留在
`web_api.py`，这里只能反向 import 入口模块 —— 循环；或者抄一份 —— 第二份判据。

`/api/translate/stats` 与 `/api/translate/memory` **没**跟过来：它们读
`request_stats`（请求计数，由 `after_request_log` 在入口维护）和 `API_VERSION`
（版本号的唯一定义处按 `tests/check_version_sync.py` 必须在 web_api.py）。
为 27+37 行去搬两个"入口级"常量，代价大于收益。

⚠️ 本模块**不写主库**。唯一的写是 `tm_store`（翻译记忆，独立小库）。
"""

import time

from flask import Blueprint, jsonify, request

import app_state
import db_switch
import def_template
import ecdict as ecdict_query
import glossary
import tm_store
import translate_ledger
# 预热/翻译失败只留 warning，不静默 —— 但也不许把请求变成 500
from flask_app import app

state = app_state.state

bp = Blueprint('translate', __name__)


# ============================================================================
# 迷你翻译词典（V11.19：只在「真的收录」时才作为兜底译文）
# 早期版本把它当成 AI 失败的通用兜底，词典没命中就返回英文原文，
# 前端会把英文渲染进中文栏 —— 见 api_translate 的说明。
# 现在只做「命中才用」，并额外加了 happy 词族的几个词形，避免常用词漏网。
#
# V11.65 之后它的**实际角色**变了：单词语义已经由 ECDICT 词条直查（文档里记作 ①b）负责。
# 34 条里 **31 条**在 ECDICT 键里，正常启动时会被那一层先接走；剩下 3 条派生词
# （`mishappy` / `nonhappy` / `semihappy`）ECDICT 根本没有词条，**今天仍会落到这里**。
# 守卫 `check_dict_layer` §7 把这份名单写死并断言，新增一条「不在 ECDICT」的词会让它红。
# 保留而不是删掉，是因为「库关了还能翻几个常用词」比「库关了全 503」体面，
# 而且它从 V11.19 起就一直是**真译文**，不是伪装的。
# ============================================================================
_MINI_TRANSLATIONS = {
    'happy': '快乐的', 'sad': '悲伤的', 'go': '去', 'dog': '狗',
    'tree': '树', 'impossible': '不可能的', 'father': '父亲',
    'mother': '母亲', 'biology': '生物学', 'phone': '电话',
    'famous': '著名的', 'fable': '寓言', 'confess': '承认',
    'profession': '职业', 'prophet': '先知', 'glad': '高兴的',
    'joyful': '欢乐的', 'cheerful': '开朗的', 'blissful': '幸福的',
    'unhappy': '不快乐的', 'depressed': '沮丧的', 'dejected': '垂头丧气的',
    'emotional': '情绪化的', 'pleasure': '快乐', 'lucky': '幸运的',
    'blessed': '受祝福的', 'happier': '更快乐的', 'happiest': '最快乐的',
    'happiness': '幸福', 'happily': '快乐地', 'mishappy': '不幸的',
    'overhappy': '过于快乐的', 'semihappy': '半快乐的', 'nonhappy': '不快乐的',
}


_TM_DOWN_WARNED = set()


def _warn_tm_down_once(why):
    """翻译记忆「库不在」只报一次（每个 reason 一次），不刷屏。

    为什么不做成「每次请求都 warning」：一个词页 7 条请求，TM 没建过时会把日志刷满，
    然后运维学会无视它 —— 那比不报还糟（铁律 2 的另一面：报告要看得见，不是要吵）。
    """
    if why in _TM_DOWN_WARNED:
        return
    _TM_DOWN_WARNED.add(why)
    app.logger.warning('翻译记忆不可用（%s）—— 每次翻译都会重新调 MT，'
                       '且这次进程内只提示这一遍' % why)


# ============================================================================
# V11.78：翻译路径上三处「问 AI 助手一个问题」
# ----------------------------------------------------------------------------
# 为什么单独抽成函数（而不是到处 `AI_HELPER.xxx`）：
#
#   1. **只有一个判据**。「这次要不要调 MT」在翻译路径上只能有一个答案，
#      写三次 `AI_HELPER.xxx` 就有三次分叉的机会（V11.3 就是这么出的事：
#      守卫读 `api_key`，其它地方读 `is not None`）。
#   2. **AI 助手对本模块是鸭子类型**。守卫会把 `AI_HELPER` 换成一个只实现
#      `translate()` 的桩 —— 那正是「一个能翻译的后端」的最小表达。
#      生产实现 `AIHelper` 有全套方法，但这里不该假设传进来的一定是完整对象。
#   3. 兜底方向必须**保守**：没有 `ai_available` 就当「可用」（否则桩永远翻不了译，
#      守卫会被迫长成生产类的复制品）；没有 `ai_block` 就**不报** `ai` 块
#      （宁可不报，也不编一个状态出来）。
# ============================================================================
def _ai_available():
    """现在有没有可用后端（`off` / 全部探活失败都是 False）。"""
    if state.ai_helper is None:
        return False
    fn = getattr(state.ai_helper, 'ai_available', None)
    if fn is None:
        return True                  # 鸭子类型：只实现 translate 的桩 = 可用
    try:
        return bool(fn())
    except Exception as exc:         # 探活自己炸了也不许把翻译变成 500
        app.logger.warning('AI 可用性判断失败（%s）—— 按不可用处理' % exc)
        return False


def _ai_model():
    """生成这段译文的模型名（写进翻译记忆用）。

    `active_model` 是**运行期真实值**（降级到在线时不是本地模型名）；
    老桩没有这个属性时退回它自己的 `model` 字段。
    """
    if state.ai_helper is None:
        return None
    return getattr(state.ai_helper, 'active_model', None) or getattr(state.ai_helper, 'model', None)


def _ai_source():
    """翻译记忆的 source：按实际后端落，不再一律写 `ai_qwen`。

    兼容旧行与旧测试：没有 provider 信息 / 本地 qwen 仍返回 `ai_qwen`；
    本地非 qwen 返回 `ai_local`；在线返回 `ai_online`。
    """
    helper = state.ai_helper
    if helper is None:
        return 'ai_qwen'
    provider = getattr(helper, 'active_provider', None)
    name = getattr(provider, 'name', '') if provider is not None else ''
    model = (_ai_model() or '').lower()
    if name == 'online':
        return 'ai_online'
    if name == 'local' and 'qwen' not in model:
        return 'ai_local'
    return 'ai_qwen'


def _ai_block():
    """响应里的 `ai` 块（没有就返回 None，调用方不塞这个字段）。"""
    if state.ai_helper is None:
        return None
    fn = getattr(state.ai_helper, 'ai_block', None)
    if not callable(fn):
        return None
    try:
        return fn()
    except Exception:
        return None


@bp.route('/api/translate', methods=['POST'])
def api_translate():
    """翻译（英文→中文）。

    六层，**下面是运行时顺序**；括号里是 `docs/TRANSLATION_PLAN.md` 的层号
    （文档按「谁控制」编号，不按先后 —— ①b / ① 都排在 ② 之后，理由见那一行的说明）：

        1. 模板层（V11.64，文档 ②）       `plural of pie` → 「pie 的复数」，**不查库不联网**
        2. 词条直查（V11.65，文档 ①b）    `hood` → ECDICT 的中文，**只在整条输入恰好是词条时**
        3. 术语表滤镜（V11.66，文档 ①）    `(law)` → 「（法律）」，**不决定要不要翻**，只决定括号里写什么
        4. 翻译记忆（V11.68，文档 ③）      翻过的那一句原样返回（`source='tm'`），**不生成**
        5. MT（模型）                     任意句子（3 命中时送进去的是**去掉标签**的英文）
        6. 迷你词典（V11.19）             只在 5 也失败、且**真的收录**时兜底

    为什么 1 排在 2 前面（尽管文档编号反着）：两层实测重叠 **0 条**，顺序不影响今天的
    任何输入；但模板的译文是我们自己校准、能改的，ECDICT 是外部数据、错了只能等上游 ——
    真撞上时让**能改的那个**赢。3 包着 4 和 5（不是并列），因为它是滤镜：过一遍就还给 MT。

    1/2 命中时 5 **根本不会被调用**（判据 5，守卫 §6 / `check_dict_layer` §6 用
    「一被调用就抛异常」的桩证明）；3 命中且整条只有一个括号时 5 也不会被调用
    （`check_glossary` §5）。4 命中同样不生成（`check_translation_memory` §5）。
    数据库优先：能查到的绝不生成，该固定的绝不交给模型。

    5 成功后**必须写回 4**（V11.68）——否则「受控」无从谈起：同一句今天一个说法、
    明天另一个说法，错了也没地方改。反过来，6 的兜底**不写回**：降级不许固化成永久。

    5 的输出**先过复读判据**（V11.95，`tm_store.looks_runaway`）：像复读就重试一次，
    仍复读就按失败返回、且**绝不写回 4**。理由是 TM 的「已有行不覆盖」会把一次
    采样事故变成永久事故 —— 2026-10-22 `biology` 实测：双语料翻出的复读译文入库后，
    之后每次访问都命中坏行，模型再也没机会翻对。

    V11.19 修复用户报的「英文翻译不出中文」：
        旧实现在 AI 翻译失败时（最常见的是 Ollama 冷启动超时）会静默退回一个
        只有 33 个词条的迷你词典，词典没命中就把**英文原文当翻译返回**，
        HTTP 状态码仍是 200、source 还标成 'local_dictionary'。
        前端 api.js 直接取 data.translation 渲染到中文栏 ——
        用户看到英文出现在「中文翻译」的位置，现象就是「英文翻译不出中文」。
        真实日志证据：logs/app_20261016.log 里两条 62192ms / 60075ms 的
        POST /api/translate，状态 200，紧跟 "AI翻译失败，使用词典兜底" 警告。
        现在：迷你词典只在**真的命中**时才兜底（那是真中文，不是撒谎）；
        没命中就如实返回失败（503 + success=false），前端据此显示「翻译失败」，
        绝不把英文原文伪装成译文。
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        translate_ledger.hit('invalid')
        return jsonify({'error': '请求体必须是 JSON 对象'}), 400
    text = data.get('text', '')
    if not isinstance(text, str):
        translate_ledger.hit('invalid')
        return jsonify({'error': 'text 必须是字符串'}), 400
    source_lang = data.get('source_lang', 'en')
    target_lang = data.get('target_lang', 'zh')

    if not text or not text.strip():
        translate_ledger.hit('empty')
        return jsonify({
            'original': text,
            'translation': text,
            'source': 'empty',
            'success': True
        })

    # ------------------------------------------------------------------
    # 受控层优先（V11.64，docs/TRANSLATION_PLAN.md 判据 5）
    #
    # 模板句（`plural of pie` / `a surname from German` …）有**固定译法**，
    # 一旦命中就**绝不**再交给 MT —— 否则同一句每次措辞不同，而且实测错法很稳定
    # （`Old French` → 「旧法语」）。顺序必须是「受控层 → MT → 迷你词典」：
    # 模板在前面，MT 才会真的**不被调用**（守卫 check_def_template §6 用
    # 「把 AI_HELPER.translate 换成一调用就抛异常的桩」来证明这一点）。
    #
    # 只在 en→zh 时生效：其它语言对模板没有意义，硬套中文会是静默错译。
    # ------------------------------------------------------------------
    gplan = None
    if str(source_lang).lower().startswith('en') and str(target_lang).lower().startswith('zh'):
        tpl = def_template.render(text)
        if tpl:
            translate_ledger.hit('template')
            return jsonify({
                'original': text,
                'translation': tpl['zh'],
                'source': 'template',
                'rule': tpl['rule'],
                'success': True
            })

        # --------------------------------------------------------------
        # 词条直查（V11.65，文档层号 ①b）——「数据库优先」的那一半
        #
        # `hood` / `give up` / `on the spur of the moment` 这类**整条就是词条**的输入，
        # ECDICT 里有现成中文（`n. 头巾, 兜帽, 覆盖`），没有理由再花一次模型调用。
        # 判据只有一条：**整条输入归一化后恰好等于 entries 的某个键**
        # （小写 + 折叠空白 + 去尾部标点），别的什么都不改 —— 不做词形还原、不剥冠词，
        # 否则 `to no degree` 会撞上 `degree` 的「学位」（静默错译比不译糟）。
        #
        # 为什么排在模板**之后**：两层重叠实测 **0 条**（`tests/measure_dict_layer.py` §3），
        # 顺序不影响今天的任何一条输入；但模板的译文是**我们自己校准、能改**的，
        # ECDICT 是外部数据、错了只能等上游，所以两层真撞上时让模板赢。
        #
        # 命中就**立刻返回**，MT 不会被调用（判据 5 对这一层同样成立：
        # 守卫 `check_dict_layer` §6 用「一被调用就抛异常」的桩证明）。
        # --------------------------------------------------------------
        entry, why = ecdict_query.lookup_translation(text)
        if entry:
            translate_ledger.hit('ecdict')
            return jsonify({
                'original': text,
                'translation': entry['translation'],
                'source': 'ecdict',
                'match': 'exact',
                'key': entry['key'],
                'success': True
            })
        # 「库不在」不许静默：被 `--ecdict-db off` 关掉 / 库没构建，都要留一行日志，
        # 否则运维看到的只是「翻译变慢了」，看不出这层已经塌了。
        if db_switch.is_down(why):
            app.logger.warning('ECDICT 词表层不可用（%s），单词语义将全部走 MT' % why)

        # --------------------------------------------------------------
        # 术语表层（V11.66，文档层号 ①）—— **滤镜**，不是闸门
        #
        # `(law) A formal accusation…` 里的 `(law)` 必须是固定的「（法律）」，
        # 不能每次由模型改写（实测它会写成「（法律上而言）」「（法律方面）」）。
        # 但它**不决定要不要翻** —— 整句照样要译，只是括号里那个词由我们定。
        # 对照：上面 ①b 词条直查是闸门（命中就整条返回、不生成）。
        #
        # 机制为什么不是「换占位符」：实测六种令牌形态上限只有 5/8，
        # 且丢失是静默的（`tests/probe_glossary_token.py`）。现在改成确定性做法：
        # 把标签整个删掉 → 整句送 MT → 把固定中文按首/尾拼回去。
        # 代价（已知、已报数）：句中标签会被移到句末，全库 1,027 / 1,784 条。
        # 为什么不做「按标签切段」：残句单独送翻会选错词义（`plant` → 「植物」），
        # 实测见 `tests/probe_glossary_splice.py`。详细取舍写在 `glossary.py` 头部。
        # --------------------------------------------------------------
        gplan = glossary.plan(text)

        # --------------------------------------------------------------
        # 翻译记忆（V11.68，文档层号 ③）—— 唯一「命中就原样返回、不再生成」的一层
        #
        # 为什么排在受控层**之后**：模板 / 词条直查 / 术语表是**我们定的**译法，
        # TM 里是**上次模型给的**译法。两层撞上时让能改的那个赢（判据 5 的同一条道理）。
        # 排在 ① 之后还有一个好处：TM 命中时术语表已经决定了括号里写什么，
        # 不会出现「先拿旧译文、再被滤镜改写」的二次拼装。
        #
        # 为什么值得：一次 SQLite 点查（~0.1 ms）对一次 Ollama 调用（0.5–28 s，
        # 冷启动实测 27.9 s）。但**别把它当命中率**——全库实测跨词复用只有 6.85%，
        # 抽 200 个词的一页请求里 13.27% 能靠「别人先翻过」命中，70.5% 的词整页
        # 一条都不命中（`tests/measure_tm_scope.py`）。它真正的价值是「同一个词看第二遍
        # 不再花钱、措辞不再变」，不是省翻译量。数字写在 `docs/TRANSLATION_PLAN.md` §12。
        # --------------------------------------------------------------
        tm_zh, tm_why = tm_store.lookup(text)
        if tm_zh:
            translate_ledger.hit('tm')
            return jsonify({
                'original': text,
                'translation': tm_zh,
                'source': 'tm',
                'success': True
            })
        if db_switch.is_down(tm_why):
            # 「库不在」不许静默，但也不许每次请求都喊一遍（一个词页 7 条会刷满日志）。
            _warn_tm_down_once(tm_why)

    # 优先使用AI大模型翻译
    # V11.3 修复：V11.1 切到本地 Ollama 后不再需要 api_key，但这里仍用
    # `AI_HELPER.api_key` 作守卫，导致条件恒为 False、AI 翻译从未生效，
    # 一直静默退回下面那个只有几十个单词的迷你词典（句子原样返回英文）。
    # 与 /api/ask 保持一致，改为只判断「有没有可用后端」（V11.78：`_ai_available()`）。
    ai_error = None
    if state.ai_helper is not None:
        try:
            if gplan is not None and not gplan['masked']:
                # 整条输入只有一个括号（`(law)` 这种）：没有散文要翻，
                # MT **不该被调用**（判据 5 在这一层的边界情形）。
                # ⚠️ V11.78：这一层**不需要 AI**，所以放在可用性判断之前 ——
                #    无 AI 模式下 `(law)` 仍然要给「（法律）」。
                translate_ledger.hit('glossary')
                return jsonify({
                    'original': text,
                    'translation': gplan['zh'],
                    'source': 'glossary',
                    'glossary': [gplan['term']],
                    'success': True
                })
            # V11.78：无 AI 模式 / 后端全挂时**根本不进模型**。
            # 以前会去调 Ollama、等一次超时，然后把 ⚠️ 文案当 `ai_error` 往下走 ——
            # 结果一样是 503，但每次翻译白等 120 秒，日志里还看不出「只是没开 AI」。
            if not _ai_available():
                ai_error = ('当前为无 AI 模式（未启用任何模型后端）：'
                            '只走了受控层 / 术语表 / 翻译记忆 / 迷你词典')
                # 落到下面的迷你词典与 503，**不写翻译记忆**（见 tm_store 纪律 1）
                translation = None
            else:
                # 术语表命中时送 MT 的是**去掉标签**的英文（滤镜），不是原文
                mt_input = gplan['masked'] if gplan is not None else text
                # V11.95：模型偶发**复读**（采样循环）—— 判据与实测记录在
                # `tm_store.RUNAWAY_*`（biology：1,048 字符翻成 2,557 字符、同一句重复 180 次）。
                # 最多试 2 次：第一次像复读就重试一次（换一次采样通常就正常），
                # 第二次还像复读就**当失败**处理 —— 宁可显示「翻译失败」，
                # 也不把几百次重复的中文铺满屏幕，更不许它进翻译记忆。
                # 计时用 try/finally：抛异常也要记 —— 超时/报错是**真实占用**，
                # 只统计「成功的调用」会让账本上的 MT 耗时永远好看，那是假数据。
                translation = None
                for _attempt in (1, 2):
                    _mt_t0 = time.time()
                    try:
                        translation = state.ai_helper.translate(
                            mt_input, source_lang=source_lang, target_lang=target_lang)
                    finally:
                        translate_ledger.note_mt((time.time() - _mt_t0) * 1000)
                    if not translation or translation.startswith('⚠️'):
                        break
                    if not tm_store.looks_runaway(translation, mt_input):
                        break
                    app.logger.warning(
                        'MT 输出疑似复读（第 %d 次）：译文 %d 字符 / 原文 %d 字符 —— %r'
                        % (_attempt, len(translation), len(mt_input), translation[:40]))
                    if _attempt == 2:
                        ai_error = ('模型输出出现复读循环（译文 %d 字符 / 原文 %d 字符），'
                                    '已丢弃，未写入翻译记忆'
                                    % (len(translation), len(mt_input)))
                        translation = None
            # 如果翻译结果不是错误提示，就返回AI翻译结果
            if translation and not translation.startswith('⚠️'):
                # 受控层拼装**只做一次**，写回与响应共用同一个值 —— 否则「库里存的」
                # 和「用户看到的」会慢慢对不上（铁律 1）。
                final = glossary.compose(gplan, translation) if gplan is not None else translation
                # 写回（V11.68 阶段 2 的核心）：**只有 MT 真的成功了才写**。
                # 下面的迷你词典兜底是 V11.19 的降级路径，**不写** —— 降级一旦落库
                # 就变成永久（下次再也不重试真 MT），见 `tm_store.py` 模块头纪律 1。
                stored, why = tm_store.remember(
                    text, final, _ai_source(), model=_ai_model(),
                    glossary_term=(gplan['term'] if gplan is not None else None))
                if not stored:
                    if why in ('db-off', 'db-missing', 'db-broken'):
                        # 「库不在」按 reason 只喊一遍（一个词页 7 条，不能刷屏）
                        _warn_tm_down_once(why)
                    elif why not in ('exists', 'empty', 'too-long', 'no-translation'):
                        app.logger.warning('翻译记忆写回失败（%s）: %r' % (why, text[:40]))
                body = {
                    'original': text,
                    'translation': final,
                    'source': _ai_source(),
                    # V11.78：记的是**真正生成它的模型**（降级到在线时不是本地模型名）
                    'model': _ai_model(),
                    'stored': stored,      # 这一条有没有真的落库（能标不删）
                    'success': True
                }
                if gplan is not None:
                    # 让「这一条被术语表改过」在响应里看得见，不用猜（铁律 2）
                    body['glossary'] = [gplan['term']]
                translate_ledger.hit('mt')
                return jsonify(body)
            # 如果是错误提示，记录日志，继续尝试迷你词典兜底
            # ⚠️ 不许写成 `ai_error = translation or 'AI 返回了空翻译'`：
            #    无 AI 模式那条路径 translation 是 None，`ai_error` 早就有原因了，
            #    再赋一次会把「无 AI 模式」覆盖成「空翻译」（实测踩过）。
            if translation:
                ai_error = translation
            elif not ai_error:
                ai_error = 'AI 返回了空翻译'
            app.logger.warning(f'AI翻译失败（不再用原文冒充译文）: {ai_error}')
        except Exception as e:
            ai_error = f'{type(e).__name__}: {str(e)}'
            app.logger.error(f'AI翻译异常（不再用原文冒充译文）: {ai_error}')
    else:
        ai_error = 'AI 模块导入失败（ai_helper 不可用）—— 这不是「无 AI 模式」，请看启动日志'

    # 迷你词典兜底：只在**真的收录**这个词时返回（这是真译文）
    hit = _MINI_TRANSLATIONS.get(text.strip().lower())
    if hit:
        translate_ledger.hit('mini_dict')
        return jsonify({
            'original': text,
            'translation': hit,
            'source': 'local_dictionary',
            'success': True
        })

    # 没命中：如实报失败，绝不把英文原文塞进 translation 字段
    app.logger.warning(f'翻译失败且迷你词典无此词条: {text[:60]!r}')
    body = {
        'original': text,
        'translation': '',
        'source': 'unavailable',
        'success': False,
        'error': ai_error or '翻译服务暂不可用',
    }
    # V11.78：503 的**原因**也要能在 JSON 里区分「没开 AI」和「AI 挂了」
    _block = _ai_block()
    if _block is not None:
        body['ai'] = _block
    # ⚠️ hit() 必须紧贴 return：账本守卫 `check_translate_ledger` §7.3 只看
    #    前一两条语句里有没有 `hit()`（把「顺手加的一行代码」当成漏记）。
    translate_ledger.hit('fail')
    return jsonify(body), 503
