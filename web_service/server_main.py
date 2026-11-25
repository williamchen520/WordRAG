# -*- coding: utf-8 -*-
"""启动装配（P4：从 `web_api.py` 的 `main()` 整块搬来，**函数体一字未改**）。

为什么单独一个文件
------------------
`main()` 414 行，占 `web_api.py` 的一半以上，而它做的事和「HTTP 接口」无关：
argparse、把十来个 `--xxx-db` 解析成三态、灌进 `app_state`、打启动日志、
起预热线程、`app.run()`。放在 `web_api.py` 里，读接口的人要翻过 400 行启动代码
才看到第一个路由；而改启动参数的人又要在 1000 行的接口文件里找。

它从 web_api 取什么（**不是**重新实现，取到的都是同一个对象）
------------------------------------------------------------
`app` / `state` / `setup_logging` / `API_VERSION` / 6 个开关的 setter。
`web_api` 是「装配结果」，本文件是「把装配结果跑起来」的 CLI 层，方向单向：
`server_main → web_api`。反向只允许一处，且是惰性的（`web_api.__getattr__('main')`），
所以 `import server_main` 不会成环。

⚠️ 三件必须知道的事
-------------------
1. `main()` 里写的是 `warmup.WARM_TRANSLATE = args.warm_translate`，**不是** `global`。
   函数级 `global` 会直接写模块 `__dict__`、绕过模块类的 `__setattr__` —— 写进一个
   没人读的副本，`--warm-translate off` 静默失效。P3 踩过，`SO-09`/`SO-10` 钉住。
2. 本文件被 import 时**不许**有副作用：只有调用 `main()` 才碰状态与网络。
3. 打包（PyInstaller）从 `launcher.py` 静态跟 `import web_api` 走，而 `main` 是在
   `__getattr__` 里**惰性** import 的 —— 所以 `.spec` 的 hiddenimports 显式列了
   `server_main`，别以为「函数里的 import 分析器看不见」就漏掉。

`main()` 的指纹锚点键是 `web_service/server_main.py::main`：P4 用
`tools/ast_fingerprint.py` 的 `RELOCATED` 把旧键**连名带哈希**一起搬过来（不重算），
所以 `body_sha256` 仍是搬家前那一个 —— 换位置不等于改逻辑，判据落在函数体上。
`SO-07` 钉的是「恰好一个 `文件::main` 锚点，且指向的文件里真有顶层 `def main`」。
"""

import argparse
import logging
import os
import sys

# 装配结果一律从 web_api 取：少取一个名字，这里导入期就 NameError（不会静默）；
# 多写一份实现则会变成「同一个开关两处解析」—— 铁律 1 明令禁止。
from web_api import (
    AIHelper,
    API_VERSION,
    VOCAB_SYNC_AVAILABLE,
    WORD_FAMILY_AVAILABLE,
    ai_config,
    ai_layer,
    app,
    collocation_query,
    db_guard,
    db_switch,
    degree_query,
    ecdict_query,
    oewn_query,
    paths,
    polarity_query,
    setup_logging,
    start_warmup,
    state,
    tm_store,
    us_pron_query,
    vocab_sync_db_path,
    vocab_sync_set_db,
    warmup,
    wf_default_family_db,
    wf_family_db_path,
    wf_set_family_db,
    wf_set_main_db,
    wf_set_zipf_db,
    zipf_query,
)

# `EXTRA_SOURCE_ORDER` 单独取：ai_helper 导入失败时 web_api 的 except 分支**不定义**
# 这个名字（只把 AIHelper 置 None）。一次性 from-import 会让本文件在那种降级模式下
# 连导入都失败，而原行为是「照常启动、只是没有 AI」。
try:
    from web_api import EXTRA_SOURCE_ORDER
except ImportError:                       # pragma: no cover - 只在缺 ai_helper 时走
    EXTRA_SOURCE_ORDER = ()


def main():
    parser = argparse.ArgumentParser(description='词源智能RAG - Web API 服务')
    parser.add_argument('--db', required=True, help='SQLite数据库路径（必须是已建好的主库，启动即校验）')
    parser.add_argument('--port', type=int, default=5000, help='服务端口')
    # V11.76：默认只绑本机。旧默认是 `0.0.0.0` —— 装在家用机上等于把**无鉴权的**
    # 4.2 GB 词库 API 挂到局域网（同一 WiFi 下任何设备都能查、能翻单词本）。
    # 要对外提供服务就显式传 `--host 0.0.0.0`，让"暴露到网络"成为一个**看得见的决定**。
    parser.add_argument('--host', default='127.0.0.1',
                        help='服务地址（默认 127.0.0.1，仅本机可访问；'
                             '需要局域网/公网访问时显式传 0.0.0.0）')
    # V11.76：`--api-key` 已删除。它是 V11.1 之后的**死参数**：`AIHelper.api_key`
    # 只被赋值（ai_helper.py 里 0 处使用），但 `/api/ai/status` 却拿它报
    # `api_key_configured=true` —— 传了就"显示已配置"，其实什么也没配。
    # 留着一个"看着有用、其实空转"的开关，比没有这个开关更坏。
    #
    # ------------------------------------------------------------------
    # V11.78：AI 三态（+ auto）参数组
    #
    # ⚠️ 这七个参数的 default **必须都是 None**：`ai_config.apply_cli()` 的判据是
    #    「None = 没传」。如果这里写 `default='qwen2.5'`，那么每一次启动都会
    #    **显式覆盖** `ai.json` 里的模型名 —— 用户在设置里改的值下次重启就没了，
    #    而日志上看起来一切正常（踩过：这正是「配置文件不生效」的经典成因）。
    # ------------------------------------------------------------------
    parser.add_argument('--ai', default=None, type=str.lower,
                        choices=ai_layer.MODES,
                        help='V11.78 AI 模式（默认 auto）。'
                             'off=不接任何模型（翻译只走受控层/术语表/记忆/迷你词典，'
                             '问答只返回库内数据）；local=本机 Ollama；'
                             'online=OpenAI 兼容在线服务；'
                             'auto=先本地、再在线，都不行就退到 off')
    parser.add_argument('--ai-model', default=None,
                        help='本地模型名称（Ollama 模型，默认 %s）'
                             % ai_config.DEFAULT_LOCAL_MODEL)
    parser.add_argument('--ollama-url', default=None,
                        help='本机 Ollama 地址（默认 %s）'
                             % ai_config.DEFAULT_LOCAL_BASE)
    parser.add_argument('--ai-base-url', default=None,
                        help='V11.78 在线服务地址（OpenAI 兼容）。'
                             '带不带 /v1 都行；不传=没有在线后端')
    parser.add_argument('--ai-online-model', default=None,
                        help='V11.78 在线模型名（如 gpt-4o-mini / deepseek-chat）')
    parser.add_argument('--ai-key', default=None,
                        help='V11.78 在线服务 API Key（**不会**回显、不会写进日志）。'
                             '自己搭的无鉴权服务可以不传')
    parser.add_argument('--ai-timeout', default=None, type=float,
                        help='V11.78 在线请求超时秒数（默认 60）')
    parser.add_argument('--ai-config', default=None,
                        help='V11.78 AI 配置文件路径（默认 用户目录/ai.json）')
    parser.add_argument('--user-db', default=None,
                        help='V11.11 单词本同步库路径（默认 data/vocab_user.db；设为 off 可关闭后端持久化）')
    parser.add_argument('--family-db', default=None,
                        help='V11.15 词族反查库路径（默认 data/word_family.db；设为 off 可关闭词族功能）')
    parser.add_argument('--colloc-db', default=None,
                        help='V11.36 搭配库路径（默认 data/collocations.db；设为 off 可关闭搭配功能）')
    parser.add_argument('--ecdict-db', default=None,
                        help='V11.37 ECDICT 补充库路径（默认 data/ecdict.db；设为 off 可关闭补充信息）')
    parser.add_argument('--polarity-db', default=None,
                        help='V11.38 极性库路径（默认 data/polarity.db；设为 off 可关闭语义韵）')
    parser.add_argument('--wordfreq-db', default=None,
                        help='V11.39 当代词频库路径（默认 data/wordfreq.db；设为 off 可让词族排序退回 Brown 口径）')
    parser.add_argument('--oewn-db', default=None,
                        help='V11.40 词网义项库路径（默认 data/oewn.db；设为 off 可关闭词网义项块）')
    parser.add_argument('--cmudict-db', default=None,
                        help='V11.41 美式读音库路径（默认 data/cmudict.db；设为 off 可关闭美式音标行）')
    parser.add_argument('--degree-scale-db', default=None,
                        help='V11.73 程度级阶库路径（默认 data/degree_scale.db；'
                             '设为 off 可关闭词条页的级阶面板）')
    parser.add_argument('--tm-db', default=None,
                        help='V11.68 翻译记忆库路径（默认 data/translation_tm.db，首次启动自动建表；'
                             '设为 off 可关闭翻译记忆——关掉后每次翻译都会重新调 MT）')
    parser.add_argument('--warm-translate', default='on', type=str.lower,
                        choices=('on', 'off'),
                        help='V11.70 启动时后台把翻译模型加载进显存（默认 on）。'
                             'on=第一条翻译 0.6s（代价：服务一起来就占 4.4GB 显存，30 分钟无请求自动释放）；'
                             'off=不碰显存，但模型被换出后第一条翻译要等 6~22s')
    args = parser.parse_args()

    # ------------------------------------------------------------------
    # V11.78：AI 配置在这里一次定下来（优先级 CLI > ai.json > 默认）
    #
    # 放在主库校验**之前**：`--ai-base-url ftp://x` 这种明显错误应该和
    # `--warm-translate` 拼错一样，立刻退出并说清原因，而不是带病启动。
    # ⚠️ 优先级只有 `ai_config.apply_cli()` 一处实现 —— 这里不写 `if args.ai`。
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # P1：配置与路径**一次写入**（原来先写路径、再写配置，中间夹着可能
    # parser.error() 的 load_config —— 若那里退出，旧的路径会留在状态里，
    # 而 /api/ai/config 的响应会把它当成"生效中的配置路径"报出去）。
    # ------------------------------------------------------------------
    _ai_cfg_path = args.ai_config or ai_config.default_config_path()
    try:
        state.set_ai_config(
            ai_config.apply_cli(ai_config.load_config(_ai_cfg_path), args),
            path=_ai_cfg_path)
    except ValueError as e:
        parser.error(str(e))

    # ------------------------------------------------------------------
    # V11.76：**启动即校验主库**，不过就 exit(2)，绝不进入 app.run()。
    #
    # 为什么放在这里（而不是等第一次查询）：`sqlite3.connect` 是 create 模式，
    # 路径写错不会报错、只会造一个 0 字节空库；服务照常启动、横幅照常打印，
    # 用户要到"搜什么都是空、点词条 500"才发现 —— 那时已经无从判断是哪一步错了。
    # 校验放在 argparse 之后、任何全局状态落定之前，代价是 0.2s（只读打开 + count）。
    # ------------------------------------------------------------------
    _db_ok, _db_detail = db_guard.validate(args.db)
    if not _db_ok:
        print(db_guard.fail_message(_db_detail), file=sys.stderr)
        sys.exit(2)

    state.set_main_db(args.db)
    # 开关在解析阶段就已经被 argparse 收敛成 on/off（拼错会直接报错退出，
    # 不会被静默当成 on —— 那样等于偷偷占掉 4.4GB 显存）
    warmup.WARM_TRANSLATE = args.warm_translate

    # ------------------------------------------------------------------
    # V11.72：`--user-db` / `--family-db` 也并进三态（此前是手写 `if raw == 'off'`，
    # 是唯一实现之外**最后两处**自己比较 `off` 的地方）。
    #
    # ⚠️ 顺带删掉本文件里最后两份默认路径：默认值只许在查询模块里有一份（铁律 1）。
    #    `USER_DB_PATH` / `FAMILY_DB_PATH` 现在只是**启动日志用的快照**，
    #    真正的状态在 `vocab_sync` / `word_family` 自己的 `DbPath` 里。
    # ------------------------------------------------------------------
    _user_db = db_switch.resolve(getattr(args, 'user_db', None))
    if VOCAB_SYNC_AVAILABLE:
        vocab_sync_set_db(_user_db)
        state.set_user_db(vocab_sync_db_path())
    else:
        # 注意这里的 None 是「关闭后端持久化」，不是「还没配」—— 见 app_state 注释
        state.set_user_db(None)

    # V11.15：词族反查库（独立小库，需要先跑 word_family.py --build 建索引）
    #
    # V11.72：`_family_db` 保留**原始三态**给 AI 侧那张表用（`None` = 没传 → 不落表）；
    # 而 setter 必须收到**实际路径** —— 「没传」在这个开关上的历史语义是
    # 「用默认的 data/word_family.db」，不是「关掉」。
    # ⚠️ 这条区别很容易丢：把 `_FAMILY_DB` 的默认值写进库模块，会让「导入即默认开」。
    _family_db = db_switch.resolve(getattr(args, 'family_db', None))
    if WORD_FAMILY_AVAILABLE:
        # 主库**总是**设上：它与词族开关无关，是词族索引的原料库。
        # 以前只在词族库可用时才设，于是 `--family-db off` 连主库一起没了。
        wf_set_main_db(state.db_path)
        wf_set_family_db(_family_db if _family_db is not None else wf_default_family_db())
        state.set_family_db(wf_family_db_path())
    else:
        state.set_family_db(None)

    # ------------------------------------------------------------------
    # V11.36~41：六个小库（每个都是独立小库，需先跑各自的 data_processing/build_*.py --apply）。
    #
    # V11.60：开关从「跳过 setter」改成**三态直传**（`db_switch.OFF` 就是命令行那个 `off`）：
    #
    #     未传（None）   → 查询模块自己的默认路径（**本文件不抄第二份**，见下）
    #     传 `off`       → 关闭，`db_path()` 返回 **None**
    #     传具体路径     → 就用它
    #
    # 以前这里是 `if raw != 'off': set_xxx(raw or 默认路径)` —— 传 off 时**根本没调 setter**，
    # 模块里的 `_DB` 仍是 None，而 `db_path()` 用 `_DB or _default_db()` 又退回默认路径，
    # 于是 `--xxx-db off` 对主接口**一直不生效**（已知未修⑥：实测传 off 后仍开着 6/6）。
    # 顺带把默认路径从本文件删掉：默认值只剩查询模块里那**一处**（铁律 1）。
    # ------------------------------------------------------------------
    # V11.72：每个开关**归一一次、存进一个具名变量**，然后「查询模块」与「AI 侧」都用
    # 同一个变量 —— 以前 AI 侧那张表是**又调一次** `resolve()`，两处各算一遍。
    # 结果一样，但那只是巧合；同名变量才是「同一份」的结构证明（铁律 1）。
    _colloc_db = db_switch.resolve(getattr(args, 'colloc_db', None))
    collocation_query.set_colloc_db(_colloc_db)
    # V11.37：ECDICT（音标 / 屈折 / 中文离线兜底 / 考试标签）
    _ecdict_db = db_switch.resolve(getattr(args, 'ecdict_db', None))
    ecdict_query.set_ecdict_db(_ecdict_db)
    # V11.38：极性 / 语义韵
    _polarity_db = db_switch.resolve(getattr(args, 'polarity_db', None))
    polarity_query.set_polarity_db(_polarity_db)
    # V11.39：当代词频。与词族库分开设置：它是**另一个来源、另一种单位**，不并进 word_family.db。
    _wordfreq_db = db_switch.resolve(getattr(args, 'wordfreq_db', None))
    zipf_query.set_wordfreq_db(_wordfreq_db)
    if WORD_FAMILY_AVAILABLE:
        # V11.72：词族那套 setter 也换成三态了 → **直传**，不再「OFF 翻成 None」。
        # ⚠️ 翻成 None 是个半关：词族自己会 `_ZIPF_DB or _default_zipf_db()` 把关闭
        #    又变回默认路径，主接口关了、词族排序照常在用（实测还在报 289,023 行）。
        wf_set_zipf_db(_wordfreq_db)
    # V11.40：词网义项（义项级反义 / 例句 / 领域）
    _oewn_db = db_switch.resolve(getattr(args, 'oewn_db', None))
    oewn_query.set_oewn_db(_oewn_db)
    # V11.41：美式读音。与 ECDICT 的英式音标**并存不合并**：两个源、两套记法、两行显示。
    _cmudict_db = db_switch.resolve(getattr(args, 'cmudict_db', None))
    us_pron_query.set_cmudict_db(_cmudict_db)
    # V11.73：程度级阶（四位数的小库：187 条刻度 / 447 个词形）
    _degree_db = db_switch.resolve(getattr(args, 'degree_scale_db', None))
    degree_query.set_degree_scale_db(_degree_db)

    # ------------------------------------------------------------------
    # V11.68：翻译记忆（唯一**可写**的库 —— 其它六个小库和主库都只读）。
    #
    # 三态照 V11.60 的形状直传；**启动时就把表建好**，不留给第一次写：
    # 否则「库建不出来」这件事会晚到用户点翻译时才暴露（那时看到的是 500，
    # 看不到真实原因）。建表失败也不许静默 —— 下面启动日志会把它打成 warning。
    # ------------------------------------------------------------------
    _tm_db = db_switch.resolve(getattr(args, 'tm_db', None))
    tm_store.set_tm_db(_tm_db)
    TM_DB_READY, TM_DB_WHY = (None, 'db-off')
    if _tm_db is not db_switch.OFF:
        TM_DB_READY, TM_DB_WHY = tm_store.ensure_schema()

    # ------------------------------------------------------------------
    # V11.49：把上面这一批「小库开关」的**解析结果**交给 AI 助手。
    #
    # ⚠️ 语义必须分三种，混了就会静默全关（第一版就是这么踩的）：
    #   ① 命令行**没传**这个参数        → 不进这张表 → AIHelper 沿用查询模块自己的 `_DB`
    #   ② 传了 `off`                    → 进表、值为 `None` → AI 侧关闭
    #   ③ 传了具体路径                  → 进表、值为该路径 → AI 用这一个
    # 第一版把 ① 也写成了「传 None」，于是 7 个源全被判成关闭，
    # 启动日志打印「已启用 0/7」—— 这个数字救了这次，否则又是「看起来在跑其实没接上」。
    #
    # 这里**不重新算一份默认路径**：只有显式传了才落表，其余交给查询模块，
    # 于是「库到底在哪」仍然只有一处定义。
    #
    # V11.60 补记：下面这张表当初刻意绕开上面的回退（走「显式传 None」），正是因为
    # `--xxx-db off` 对主接口不生效（已知未修⑥）—— 现在上面已经修好（三态直传），
    # 于是 **AI 侧与主接口侧用的是同一份解析结果**，不会再出现「主接口关了、AI 还开着」。
    # ------------------------------------------------------------------
    EXTRA_DB_FOR_AI = {}
    # V11.72：直接取**上面已经算好的那几个变量**，不再自己调一次 `resolve()`。
    # 三态语义（与 V11.49 完全一致，只是来源变了）：
    #   ① 命令行没传 → 变量是 `None` → **不落表** → AIHelper 沿用查询模块自己的 `_DB`
    #   ② 传了 `off` → 变量是 `OFF` → 落表 → AI 侧 `db_switch.is_closed()` 判关闭
    #   ③ 传了具体路径 → 落表 → AI 用这一个
    for _key, _val in (('ecdict', _ecdict_db),
                       ('zipf', _wordfreq_db),
                       ('colloc', _colloc_db),
                       ('family', _family_db),
                       ('oewn', _oewn_db),
                       ('cmudict', _cmudict_db),
                       ('polarity', _polarity_db)):
        if _val is not None:                       # ① 没传 → 不落表
            EXTRA_DB_FOR_AI[_key] = _val           # `OFF` 原样进表（AI 侧用 is_closed 判）

    # 初始化日志配置
    log_file = setup_logging(console_level=logging.INFO, file_level=logging.DEBUG)
    app.logger.info(f"日志文件: {log_file}")
    app.logger.info("详细请求日志已写入文件，终端只显示重要信息")

    # 初始化 AI 助手（V11.1：本地 Ollama 后端，无需 API Key）
    if AIHelper is not None:
        # 自动查找形态变化规则文件
        #
        # V11.77：候选从 5 条收到 2 条。原来那 5 条里 **3 条永远命中不了** ——
        # `web_service/morpheme_variant_rules.json` 与 `morpheme/...` 在仓库里
        # 都不存在（全仓只有 `rules/morpheme_variant_rules.json` 一份，已实测），
        # 最后两条还是 **CWD 相对**（从别的目录起服务就变未知）。
        # 现在两条都从资源根出发：源码 = 仓库根，打包 = `_MEIPASS`。
        variant_rules_path = None
        possible_paths = [
            # 正确位置（V11.15 起补上）：rules/ 目录 —— 之前漏了这条，
            # 导致构词法分析一直拿不到 78 条形态规则（启动日志显示"分类槽规则: 未找到"）
            paths.resource_path('rules', 'morpheme_variant_rules.json'),
            # 兜底：datas 把规则文件放进 web_service/ 时也能找到
            paths.resource_path('web_service', 'morpheme_variant_rules.json'),
        ]
        for p in possible_paths:
            if os.path.exists(p):
                variant_rules_path = p
                break

        state.set_ai_helper(AIHelper(
            # V11.76：不再传 api_key —— 那个参数自 V11.1 起在 AIHelper 里 0 处使用，
            # 传进去只会让 `/api/ai/status` 谎报"已配置"。
            db_path=args.db,
            # V11.78：模式 / 在线配置全部走 config；`model` / `ollama_base` 两个
            # 旧参数**不再传** —— 它们现在只在「不传 config」的旧调用里生效。
            config=state.ai_config,
            variant_rules_path=variant_rules_path,
            extra_db=EXTRA_DB_FOR_AI,      # V11.49：6 个小库 + 词族库
        ))
        app.logger.info("=" * 60)
        app.logger.info("🤖 AI 智能问答功能已加载（V11.78 - 三种模式 + 降级链）")
        # V11.78：模式、来源、链、每个后端的状态**全部打出来**。
        # 少了这几行，「为什么没走本地」只能靠猜 —— 而配置来源正是最容易看错的东西。
        app.logger.info("  模式: %s（来源: %s）"
                        % (state.ai_config.mode, state.ai_config.origin_of('mode')))
        app.logger.info("  降级链: %s"
                        % ' → '.join(p.name for p in state.ai_helper.chain))
        app.logger.info("  本地: %s / %s（%s）"
                        % (state.ai_config.local_base, state.ai_config.local_model,
                           state.ai_config.origin_of('local_base')))
        if state.ai_config.online_configured():
            app.logger.info("  在线: %s / %s（key %s）"
                            % (state.ai_config.online_base, state.ai_config.online_model,
                               '已配置' if state.ai_config.key_set() else '未配置（无鉴权服务可留空）'))
        else:
            app.logger.info("  在线: 未配置（需要 --ai-base-url 与 --ai-online-model）")
        for _n in state.ai_config.notes:
            app.logger.warning("  ⚠️ AI 配置: %s" % _n)
        if state.ai_config.mode == ai_config.MODE_OFF:
            app.logger.warning("  无 AI 模式：翻译只走受控层/术语表/记忆/迷你词典，"
                               "问答只返回库内数据 —— 词典主功能不受影响")
        app.logger.info("  接口: POST /api/ask")
        app.logger.info("  接口: POST /api/analyze_morphology (构词法分析)")
        app.logger.info("  接口: GET  /api/ai/status · GET/POST /api/ai/config")
        # ⚠️ 必须遍历 **EXTRA_SOURCE_ORDER 的全部 7 个键**，不能遍历 EXTRA_DB_FOR_AI ——
        #    后者只在「命令行显式传了参数」时才有内容，平时是空字典，
        #    遍历它会打印出「已启用 0/7」这种自相矛盾的日志（第一版就是这么骗过自己的）。
        _ai_extra_on = [k for k in EXTRA_SOURCE_ORDER
                        if state.ai_helper.extra_source_enabled(k)]
        _ai_extra_off = [k for k in EXTRA_SOURCE_ORDER if k not in _ai_extra_on]
        app.logger.info(f"  V11.49 补充库接入: 已启用 {len(_ai_extra_on)}/{len(EXTRA_SOURCE_ORDER)}"
                        + (f"（{', '.join(_ai_extra_on)}）" if _ai_extra_on else "")
                        + (f" | 关闭 {', '.join(_ai_extra_off)}" if _ai_extra_off else ""))
        # 一个都没接上 = V11.49 之前那个病还在。启动日志必须红字警告，不许静默。
        if not _ai_extra_on:
            app.logger.warning("  ⚠️ 补充库一个都没接上 —— AI 又退回「只连主库」。"
                               "检查 --xxx-db 参数与各小库是否已构建")
        if variant_rules_path:
            app.logger.info(f"  分类槽规则: 已加载 ({variant_rules_path})")
        else:
            app.logger.info("  分类槽规则: 未找到（构词法分析将仅使用数据库数据）")
        app.logger.info("=" * 60)
    else:
        app.logger.info("=" * 60)
        app.logger.info("💡 AI 智能问答功能未启用（ai_helper.py 未能导入）")
        app.logger.warning("  ⚠️ 这是**导入失败**，不是「没接 AI」——"
                           "没接 AI 是指 --ai off（此时 AI_HELPER 存在，只是没有后端）")
        app.logger.info(f"  本地模式可启动 Ollama：ollama serve; ollama pull {state.ai_config.local_model}")
        app.logger.info("=" * 60)

    app.logger.info("=" * 60)
    app.logger.info(f"🔧 词源智能RAG - Web API 服务（{API_VERSION} - 多源联合检索架构版）")
    app.logger.info("  五源：kaikki / wordnet / etymology_db / unimorph / morpholex")
    app.logger.info("=" * 60)
    app.logger.info(f"  数据库: {state.db_path}")
    # V11.77：把「资源从哪来、用户数据写哪」一次打全。
    # 打包 / 装进 Program Files 之后，"日志怎么没了""单词本怎么空了"这类问题
    # 全都归结为这两个根 —— 让日志第一屏就回答它，别让人去猜。
    _p = paths.describe()
    app.logger.info(f"  资源根: {_p['resource_root']}{'（打包）' if _p['frozen'] else '（源码）'}")
    app.logger.info(f"  用户目录: {_p['user_dir']}")
    app.logger.info(f"  单词本: {state.user_db_path if state.user_db_path else '仅本地（未启用后端持久化）'}")
    if WORD_FAMILY_AVAILABLE and state.family_db_path:
        try:
            import word_family as _wf
            _ready = _wf.is_ready()
        except Exception:
            _ready = False
        app.logger.info(f"  词族: {state.family_db_path}（{'已建索引' if _ready else '未建索引，需跑 word_family.py --build'}）")
    else:
        app.logger.info("  词族: 未启用")
    # V11.73：程度级阶库 —— 三种状态都打一行。
    # 它**只覆盖 447 个词形**（占主库 0.03%），不打这一行的话，
    # 「连着查十几个词都没看到级阶面板」会被当成 bug（其实只是数据本来就这么窄）。
    _degree_s = degree_query.status()
    if _degree_s.get('reason') == 'db-off':
        app.logger.warning("  程度级阶: 已关闭（--degree-scale-db off）")
    elif not _degree_s.get('available'):
        app.logger.info("  程度级阶: 未构建（%s）—— 跑 data_processing/build_degree_scale.py --apply"
                        % _degree_s.get('reason'))
    else:
        app.logger.info("  程度级阶: %s（%d 条刻度 / %d 个词形 / %d 源）"
                        % (_degree_s['db'], _degree_s['scales'], _degree_s['forms'],
                           len(_degree_s['sources'])))
    # V11.68：翻译记忆的状态必须打进启动日志 —— 关掉 / 建不出来 / 从没写过
    # 三种状态看起来都正常（翻译照样出中文），差别只在「措辞会不会变」和「要不要重花钱」。
    if _tm_db is db_switch.OFF:
        app.logger.warning("  翻译记忆: 已关闭（--tm-db off）—— 每次翻译都会重新调 MT，措辞不固定")
    elif TM_DB_READY:
        _tm_s = tm_store.stats()
        app.logger.info("  翻译记忆: %s（%d 行 / 命中 %d 次%s）"
                        % (tm_store.db_path(), _tm_s['rows'], _tm_s['hits'],
                           '，最早 %s' % _tm_s['oldest'] if _tm_s['oldest'] else '，还是空的'))
    else:
        app.logger.warning("  翻译记忆: 建表失败（%s）%s —— 翻译照常可用，但结果不会落库"
                           % (TM_DB_WHY, tm_store.db_path() or ''))
    app.logger.info(f"  服务地址: http://{args.host}:{args.port}")
    app.logger.info(f"  日志文件: {log_file}")
    app.logger.info("=" * 60)
    app.logger.info("  API 接口:")
    app.logger.info("    GET  /api/search?q=xxx              模糊搜索单词")
    app.logger.info("    GET  /api/word/<word>               查询单词完整信息")
    app.logger.info("    GET  /api/word/<word>/network       查询单词网络")
    app.logger.info("    GET  /api/stats                      查看请求统计")
    app.logger.info("    GET  /api/translate/memory          查看翻译记忆账本（V11.68）")
    if state.user_db_path:
        app.logger.info("    POST /api/vocab/auth/register        注册单词本账号")
        app.logger.info("    GET  /api/vocab/state                拉取单词本（含词表）")
        app.logger.info("    POST /api/vocab/sync                 上传单词本（含词表）")
    if state.ai_helper:
        app.logger.info("    POST /api/ask                        AI 智能问答")
    app.logger.info("=" * 60)
    app.logger.info("服务启动中... 详细请求日志将写入文件，终端保持干净")

    # ------------------------------------------------------------------
    # V11.70：冷启动预热 —— **必须在 app.run() 之前起线程，且不许阻塞它**
    #
    # 放在这里而不是放进 AI_HELPER 初始化那段：那一段在「AI 未启用」时整段跳过，
    # 而预热失败/关闭都要有日志。放在最外层，三种状态（就绪 / 失败 / 关闭）都有话说。
    #
    # 为什么不是 await（同步等它加载完）：服务自己的冷启动实测 2.10 s。
    # 同步等的话就变成 2.10 + 6.10 = 8.2 s 才能接第一个请求 ——
    # 把「翻译慢」换成「整个站开不了」，那是更糟的交换。
    # ------------------------------------------------------------------
    # V11.78：三种状态都要说清（以前只看开关，于是无 AI 模式下也打「已启用」）
    _has_local = bool(state.ai_helper is not None and
                      any(p.name == 'local' and p.configured() for p in state.ai_helper.chain))
    if warmup.WARM_TRANSLATE != 'on':
        app.logger.info("  ♻️ 翻译预热: 已关闭（--warm-translate off）"
                        "—— 模型被换出后第一条翻译要等 6~22s")
    elif not _has_local:
        app.logger.info("  ♻️ 翻译预热: 跳过（当前模式 %s 没有本地模型）"
                        % (state.ai_config.mode if state.ai_config else 'off'))
    elif state.ai_helper is None:
        app.logger.info("  ♻️ 翻译预热: 跳过（ai_helper 导入失败）")
    else:
        app.logger.info("  ♻️ 翻译预热: 已启用（后台加载模型，服务立刻可用）")
    start_warmup()

    app.run(host=args.host, port=args.port, debug=False, threaded=True)
