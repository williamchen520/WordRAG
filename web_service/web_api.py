#!/usr/bin/env python3
"""
词源智能RAG - Web API 服务（V11.0）
多源联合检索架构 + SQLite数据库

V11.0 架构调整（相对 V10 的单库架构）：
1. 从单库架构升级为多源联合检索架构，五个数据源各自独立存储、联合检索
   - kaikki（维基词典）：形态学三分类（屈折 / 派生 / 形态音位）+ 语义关系
   - wordnet：语义关系（上下位 / 同义 / 反义 / 相关 / 派生）
   - etymology_db：词源关系 + 词素类型 + 语言链
   - unimorph（新增）：屈折形态（schema 级标签）
   - morpholex（新增）：词素切分 + 形态音位学（PRS / 词素数）
2. 数据库规模：464 万条关系、485 万条分类槽（约 4GB），单词 212 万行
3. 关系接口透出 refs / extra，前端可按「数据源 / 分类槽 / 标签」过滤

功能：
1. 模糊搜索单词
2. 查询单词元数据
3. 查询单词关系（按数据源分组，用各自分类槽）
4. 查询单词网络（探索模式，1跳邻居）
5. 查询完整网络（全图模式，BFS多跳扩展）
6. 翻译（英文→中文）

用法:
  python3 morpheme/web_api.py --db ./data/unified_db/vocabulary.db --port 5000
"""

# ---------------------------------------------------------------------------
# 控制台输出安全化（V11.16 修 P1「服务启动即崩」）
# 必须放在**所有 import 和 print 之前**：本机 Python 在输出被重定向/走管道时
# 会退回 cp1252，中文或 emoji 的 print 会抛 UnicodeEncodeError 并直接杀掉进程。
# 完整说明见 console_io.py 顶部。
# ---------------------------------------------------------------------------
from console_io import make_console_safe

make_console_safe()

import argparse
import logging
import os
import sys
import threading
import time
import types
from datetime import datetime
from flask import request, jsonify, send_from_directory
# V11.76：主库连接的唯一出口（只读打开 + 启动校验）。
# ⚠️ 主库一律走 db_guard，别再出现裸的 sqlite3.connect(DB_PATH) —— 那等于把
#    "敲错路径就静默造一个 0 字节空库" 请回来。
import db_guard
# P1：启动期可变状态的唯一容器（不 import 本文件，所以拆 handler 时不会成环）
import app_state
# P3：app 的创建 / 请求期连接 / 预热状态机 / AI 状态组装 都已下沉到独立模块。
# 这里整块 import 回来：原有调用点（`app.run` / `get_db()` / `start_warmup()`）
# 与测试（`web_api.get_db`、`web_api.warmup_snapshot`、`web_api._is_loopback_addr`）
# 一字不改 —— 对 callers 而言名字还在 web_api 的命名空间里。
#
# ⚠️ `WARM_TRANSLATE` 刻意**不在**这张单子里：它是个字符串，import 进来就是副本，
#    而 `main()` 会改它。走文件末尾的读写转发，仓库里只剩 warmup.py 那一份。
from flask_app import FRONTEND_DIR, app
from db_session import get_db
from warmup import (
    _WARMUP, _WARMUP_LOCK, reset_warmup, start_warmup, warmup_snapshot,
)
from ai_status import _ai_status_payload, _is_loopback_addr, _sys_for_ai
import warmup
# P3：32 个 handler 已按 /api 第二段拆进 routes/ 包的 5 个蓝图。
# 这里拿三样东西：注册函数、handler 名字（回填到本模块命名空间）、
# 以及两个「旧测试直接摸」的常量（`web_api._MINI_TRANSLATIONS` / `_TM_DOWN_WARNED`
# 与 routes.translate 里是**同一个对象**，测试的 clear()/update() 仍作用于翻译链路）。
from routes import handler_exports as _handler_exports
from routes import register_blueprints
from routes.translate import _MINI_TRANSLATIONS, _TM_DOWN_WARNED
# P2：查询编排（词条载荷 / 关系 / 网络）已下沉到 query_layer。
# 这里整块 import 回来，原有调用点与测试（`web_api.query_word_metadata` 等）
# 一字不改：对 callers 而言名字还在 `web_api` 的命名空间里。
from query_graph import (
    _NETWORK_SQL, _definition_key, _fetch_sense_tags, _finalize_def_tags,
    _merge_def_tags, _sort_registers, lemmatize, query_full_network,
    query_network, query_relations_by_source, query_relations_flat,
    query_word_metadata,
)
# P3：下面这几个 import 跟着 handler 一起搬走了，本文件不再使用（各自说明写在那边）：
#   cooccurrence / prefix_search          → routes/word.py
#   def_template / glossary               → routes/translate.py
#   sysenv / datacheck / consent / watermark / opendb → routes/app.py
# 留在本文件的那些（collocation / ecdict / polarity / zipf / oewn / us_pron /
# degree_scale / db_switch / tm_store / paths / crashlog）仍在 `main()` 里设库路径。
# V11.36：搭配查询层（只读 data/collocations.db；门槛从库里的 meta 表读，不在代码里写死）
import collocation as collocation_query
# V11.37：ECDICT 补充库（音标 / 屈折 / 中文离线兜底 / 考试标签；独立小库，不碰主库）
import ecdict as ecdict_query
import polarity as polarity_query   # V11.38 极性 / 语义韵（独立小库）
import zipf as zipf_query           # V11.39 当代词频（独立小库；模块名不叫 wordfreq，避免撞 PyPI 同名包）
import oewn as oewn_query           # V11.40 词网义项（独立小库；义项级反义/例句/领域）
import us_pron as us_pron_query     # V11.41 美式读音（独立小库；模块名不叫 cmudict，避免撞 PyPI 同名包）
# V11.73：程度级阶（T10 第 9 项）。与上面六个同构：独立小库、只读、三态开关。
# ⚠️ 它**不进** `EXTRA_DB_FOR_AI`：AI 侧还没写【程度级阶】的 prompt 块，
#    只塞路径就是「传了但没人读」（V11.62 删白传字段的同一条理由）。
import degree_scale as degree_query
# V11.60：小库开关的**唯一**三态实现（未设置 / 关闭 / 指定）。
# 以前这里用 `if raw != 'off': set_xxx(raw or 默认路径)` —— 传 off 时是**跳过 setter**，
# 查询模块里的 `_DB` 仍是 None，而 `db_path()` 用 `_DB or _default_db()` 退回默认路径，
# 于是 `--xxx-db off` 对主接口**根本不生效**（已知未修⑥）。现在改成把「关闭」当成一个
# **能与「未设置」区分的状态**显式传下去，默认值只在查询模块里定义一处（铁律 1）。
# 命令行那个 `off` 由 `db_switch.resolve()` 归一（它才是唯一一处认得 `off` 的代码）；
# 本文件不做二次判断。
import db_switch
# V11.77：平台路径的**唯一出口**（资源根 / 用户可写目录 / 日志 / 可写小库）。
# ⚠️ 本文件里**不许**再出现 `abspath(__file__)` 自己推路径 —— `tests/check_paths.py`
#    用 AST 钉死「全工程只有 paths.py 一处」。理由：源码模式下自己推路径**永远看不出错**，
#    打包 / 装进 Program Files 才会炸，而那时已经出不了包了。
import paths
# V11.81：崩溃留遗言（`web_service/crashlog.py`）。这里只用到 `record()` ——
# 钩子本身由 `launcher.py` 在 import 本模块**之前**装好（启动期异常比请求期常见）。
import crashlog
# V11.68：受控翻译第 ③ 层（翻译记忆）。**唯一会写库的一层** —— 译文落成一行，
# 下次原样返回，不再经过模型（`docs/TRANSLATION_PLAN.md` §0「受控」的字面含义）。
# 独立小库 `data/translation_tm.db`（主库只读，不往里写），`--tm-db off` 能真关掉。
import tm_store
# V11.69：翻译链路账本（阶段 3）。**不是新功能**，是把 `/api/translate` 已有的
# 7 个出口各记一个名字 —— 否则「只翻没命中的」这句话永远无法核对：
# 一页 7 条里几条真的进了模型，只有账本能回答。纯内存计数，不落库。
import translate_ledger

# 导入 AI 助手
try:
    # TRANSLATE_TIMEOUT / TRANSLATE_KEEP_ALIVE 一并取出来，供本模块（含测试）自查
    from ai_helper import (AIHelper, EXTRA_SOURCE_ORDER, TRANSLATE_TIMEOUT,
                           TRANSLATE_KEEP_ALIVE)
except ImportError:
    AIHelper = None
    TRANSLATE_TIMEOUT = None
    TRANSLATE_KEEP_ALIVE = None

# V11.78：AI 模式 / 后端（三种模式兼容）
# ---------------------------------------------------------------
# 这两个模块是**唯一**的型号与出网实现：
#   ai.config    —— 四态模式 + ai.json + 命令行优先级
#   ai.providers —— off / local / online 三个后端 + 降级链
# 本文件只负责「把配置解析好、把状态报出去」，不拼 URL、不认厂商。
import ai as ai_layer
from ai import config as ai_config

# ============================================================================
# 版本号（唯一来源，后续小版本递增只改这里：V11.1、V11.2 ...）
# ============================================================================
API_VERSION = 'V11.134'
API_ARCHITECTURE = 'multi_source_federated_retrieval'


# V11.77：日志落到**用户可写目录**（`%LOCALAPPDATA%\EtymologyRAG\logs`）。
# V11.76 曾定成「项目根/logs」的绝对路径 —— 那修掉了「日志随 CWD 漂移」，
# 但把位置钉到安装目录上：装进 `Program Files` 时普通用户建不了 logs/，启动即失败。
# 同一个函数在源码 / onedir / Program Files 三种部署下都对。
DEFAULT_LOG_DIR = paths.log_dir()


# V11.81：请求处理里的未捕获异常 —— Flask 会自己吃掉并转成 500，
# `sys.excepthook` 根本看不到（那正是「接口报错、日志一片安静」的原因）。
#
# ⚠️ 这里**只记录、不改响应**：`err.get_response()` 返回的仍是 Flask 原本那份，
#    前端和契约测试都按原形状写（改形状会顺手把 500 的语义也改掉）。
@app.errorhandler(500)
def _record_http_500(err):
    try:
        orig = getattr(err, 'original_exception', None) or err
        crashlog.record(getattr(orig, '__class__', type(orig)), orig,
                        getattr(orig, '__traceback__', None), where='http-500')
    except Exception:
        pass
    try:
        return err.get_response()
    except Exception:
        return 'Internal Server Error', 500

# V11.11：单词本后端持久化（vocab_sync 蓝图）
try:
    from vocab_sync import bp as vocab_sync_bp, set_db_path as vocab_sync_set_db
    from vocab_sync import db_path as vocab_sync_db_path
    VOCAB_SYNC_AVAILABLE = True
except ImportError as _e:
    vocab_sync_bp = None
    vocab_sync_set_db = None
    vocab_sync_db_path = None
    VOCAB_SYNC_AVAILABLE = False
    app.logger.warning('vocab_sync 模块未加载（%s），单词本将只存本地', _e)

if VOCAB_SYNC_AVAILABLE:
    app.register_blueprint(vocab_sync_bp)

# V11.15：词族学习路径（word_family 蓝图）
try:
    from word_family import bp as word_family_bp
    from word_family import set_main_db as wf_set_main_db
    from word_family import set_family_db as wf_set_family_db
    from word_family import set_zipf_db as wf_set_zipf_db
    from word_family import family_db_path as wf_family_db_path
    from word_family import default_family_db as wf_default_family_db
    WORD_FAMILY_AVAILABLE = True
except ImportError as _e:
    word_family_bp = None
    wf_set_main_db = None
    wf_set_family_db = None
    wf_family_db_path = None
    wf_default_family_db = None
    WORD_FAMILY_AVAILABLE = False
    app.logger.warning('word_family 模块未加载（%s），词族功能不可用', _e)

if WORD_FAMILY_AVAILABLE:
    app.register_blueprint(word_family_bp)

# ---------------------------------------------------------------------------
# P3：5 个业务蓝图（word / graph / translate / ai / app）。
#
# 注册顺序只影响 url_map 的迭代顺序，不影响匹配（Flask 按规则权重挑，静态段优先）——
# 但路由契约冻结的就是迭代结果，所以顺序写死在 routes/__init__.py 里。
#
# 下面 `globals().update(...)` 把 29 个 handler 名字交回**本模块**命名空间：
# `web_api.api_translate` 这类历史调用点（3 个守卫按源码字形掐它）继续取到同一个
# 函数对象。没有这一行，它们会从「判逻辑」退化成「直接 AttributeError」。
# ---------------------------------------------------------------------------
register_blueprints(app)
globals().update(_handler_exports())

# ---------------------------------------------------------------------------
# 启动期状态（P1 收口）
#
# 这 6 个值原来是本文件的模块全局：DB_PATH / USER_DB_PATH / FAMILY_DB_PATH /
# AI_HELPER / AI_CONFIG / AI_CONFIG_PATH。它们搬到 app_state.py 了，理由在那边
# 文件头写着（核心一条：P2/P3 把 handler 搬到别的模块后，模块全局就断了）。
#
# 本文件里的规矩：**只读属性、只调 set_*() 写**。不出现 `state.x = ...`
# —— `tests/check_state_ownership.py` 会把那种写法判红。
# ---------------------------------------------------------------------------
state = app_state.state

# ============================================================================
# 日志配置
# ============================================================================

def setup_logging(log_dir=None, console_level=logging.INFO, file_level=logging.DEBUG):
    """配置日志：终端显示重要信息，文件记录详细信息

    V11.76：默认目录改为 `DEFAULT_LOG_DIR`（项目根/logs 的**绝对路径**）。
    传 `log_dir` 仍然有效（测试会用临时目录），但**不许**再默认成 `'logs'` 这种
    CWD 相对值 —— 那让日志位置随启动目录漂移。
    """
    if getattr(app.logger, '_etymology_log_file', None):
        return app.logger._etymology_log_file      # V11.135：重复调用不重复挂 handler

    if log_dir is None:
        log_dir = DEFAULT_LOG_DIR
    # 创建日志目录
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    # 日志文件名按日期
    log_file = os.path.join(log_dir, f'app_{datetime.now().strftime("%Y%m%d")}.log')

    # 设置根日志级别
    app.logger.setLevel(logging.DEBUG)

    # 文件处理器：记录所有详细日志
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(file_level)
    file_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_formatter)
    app.logger.addHandler(file_handler)

    # 控制台处理器：只显示重要信息
    console_handler = logging.StreamHandler()
    console_handler.setLevel(console_level)
    console_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_formatter)
    app.logger.addHandler(console_handler)

    # 关闭werkzeug默认的请求日志（太啰嗦），我们自己记录
    logging.getLogger('werkzeug').setLevel(logging.WARNING)

    app.logger._etymology_log_file = log_file
    return log_file


# 请求计数和统计
request_stats = {
    'total': 0,
    'search': 0,
    'word_detail': 0,
    'network': 0,
    'ai_ask': 0,
    'translate': 0,
    'errors': 0,
}
# Flask 是 threaded=True，`d[k] += 1` 是读-改-写、不是原子操作；
# `/api/translate/stats` 又拿这个分母跟加锁的账本对账，丢一次就永久不守恒。
_request_stats_lock = threading.Lock()


@app.before_request
def before_request_log():
    """请求前记录开始时间"""
    request.start_time = time.time()


@app.after_request
def after_request_log(response):
    """请求后记录详细日志到文件"""
    global request_stats

    # 计算耗时
    duration = (time.time() - request.start_time) * 1000  # 毫秒

    # 获取用户IP
    user_ip = request.remote_addr or 'unknown'

    # 请求路径分类（只决定类型，计数统一放到锁里做）
    path = request.path
    req_type = 'other'
    if '/api/search' in path:
        req_type = 'search'
    elif '/api/word/' in path and '/network' not in path and '/relations' not in path and '/metadata' not in path:
        req_type = 'word_detail'
    elif '/network' in path or '/full_network' in path:
        req_type = 'network'
    elif '/api/ask' in path or '/api/etymology/story' in path:
        req_type = 'ai_ask'
    # ⚠️ 必须**精确**匹配：原来是 `'/api/translate' in path`，于是
    # `/api/translate/memory`（查账本这个动作本身）也被算成一次翻译请求 ——
    # 查一次账、账上的请求数就 +1。账本要拿来对账，分母就不能自己骗自己。
    # 这条修复是 V11.69 账本能成立的**前提**，不是顺手优化。
    elif path.rstrip('/') == '/api/translate':
        req_type = 'translate'
        # 兜底记账：正常出口都会在函数里 hit() 过一次（那里能分辨是哪一层）。
        # 走到这里还没记，说明有出口漏记了 —— 或者函数中途抛了异常。
        # 两种都要暴露，不许让它悄悄不计入总数（否则守恒律永远成立、永远抓不到 bug）。
        try:
            from flask import g
            recorded = getattr(g, 'tx_recorded', False)
        except Exception:
            recorded = True
        if not recorded:
            translate_ledger.hit('unrecorded')
    with _request_stats_lock:
        if req_type != 'other':
            request_stats[req_type] += 1
        request_stats['total'] += 1
        if response.status_code >= 400:
            request_stats['errors'] += 1

    # 详细日志写到文件（DEBUG级别，终端不显示）
    app.logger.debug(
        f'[{user_ip}] {request.method} {path} '
        f'| 类型:{req_type} '
        f'| 状态:{response.status_code} '
        f'| 耗时:{duration:.1f}ms'
    )

    # 错误日志（终端和文件都显示）
    if response.status_code >= 400:
        app.logger.warning(
            f'[{user_ip}] {request.method} {path} '
            f'| 状态:{response.status_code} '
            f'| 耗时:{duration:.1f}ms'
        )

    return response


# ============================================================================
# 页面路由
# ============================================================================

@app.route('/')
def index():
    """首页（前端 Vue 版，直接读 frontend/vue_latest/index.html）"""
    return send_from_directory(FRONTEND_DIR, 'index.html')


@app.route('/api/translate/stats', methods=['GET'])
def api_translate_stats():
    """翻译链路的**账本**（V11.69，阶段 3）：每一层命中多少次、MT 花了多少毫秒。

    为什么单开一个接口而不并进 `/api/translate/memory`：那个接口回答的是
    「库里攒了多少」（TM 的持久数据），这个回答的是「这次运行里，多少请求真的
    进了模型」。两个问题的时间尺度不同，混在一个响应里会被当成同一件事。

    **对账（`conserved`）是本接口的重点**：
    分子 = 各层桶之和（本模块记的），分母 = `request_stats['translate']`
    （`after_request` 按路径独立累加的）。两条独立的路子相等，才说明每个出口都
    真的记了名字。不等就是有出口漏记（新增分支忘了记账）或重记。

    ⚠️ 分母口径：`after_request` 在视图返回**之后**才跑，所以在视图里读到的
    `request_stats['translate']` 是「本次请求之前」的累计 —— 正好和桶的口径对齐
    （查账本这个动作本身不进任何桶，也不进分母。V11.69 之前它是进分母的，
    见 `after_request_log` 里的注释）。

    ⚠️ 并发窗口：7 条并发时，某条刚 `hit()` 完、`after_request` 还没跑，
    读数会短暂「分子多 1」。这是采样时刻的偏差，不是记账错误；串行请求下恒等。
    """
    snap = translate_ledger.snapshot()
    with _request_stats_lock:
        requests_seen = request_stats['translate']
    mt = snap['mt']
    return jsonify({
        'layers': snap['layers'],
        'order': snap['order'],
        'total': snap['total'],
        'mt': mt,
        'since': snap['since'],
        'uptime_s': snap['uptime_s'],
        'requests': requests_seen,
        'conserved': snap['total'] == requests_seen,
        'mt_share': (round(float(snap['layers']['mt']) / snap['total'], 4)
                     if snap['total'] else None),
        'version': API_VERSION,
    })


@app.route('/api/translate/memory', methods=['GET'])
def api_translate_memory():
    """翻译记忆的**账本**（V11.68）：库里有多少行、命中多少次、写失败几次。

    为什么要这个接口而不是靠日志：`docs/TRANSLATION_PLAN.md` §8 把阶段 2 卡在
    「需要真实点击数据」上 —— 而 TM 本身**就是**那份点击数据（每条 = 一句被真正
    翻过的文本 + 时间）。不给它一个出口，那些数据只有 `sqlite3` 能看见，
    等于没有（铁律 2：隐藏必报数）。

    `rows` / `hits` 是**库里**的累计（跨重启）；`runtime` 是**这次进程**的计数器。
    两个分开报，混成一个就会得出「关了 TM 还有命中」这种自相矛盾的结论。
    """
    s = tm_store.stats()
    return jsonify({
        'available': s['available'],
        'reason': s['reason'],
        'db': s['path'],
        'rows': s['rows'],
        'hits': s['hits'],
        'never_hit': s['never_hit'],
        'glossary_rows': s['glossary_rows'],
        'models': s['models'],
        'oldest': s['oldest'],
        'newest': s['newest'],
        'runtime': s['runtime'],
        'version': API_VERSION,
    })


# ============================================================================
# AI 智能问答接口
# ============================================================================


# ============================================================================
# V11.81：启动环境自检 + 帮助页要用的真实路径
# ============================================================================


@app.route('/api/stats')
def api_stats():
    """查看请求统计（测试用）"""
    return jsonify({
        'total_requests': request_stats['total'],
        'search': request_stats['search'],
        'word_detail': request_stats['word_detail'],
        'network': request_stats['network'],
        'ai_ask': request_stats['ai_ask'],
        'translate': request_stats['translate'],
        'errors': request_stats['errors'],
        'log_file': os.path.join(DEFAULT_LOG_DIR,
                                 f'app_{datetime.now().strftime("%Y%m%d")}.log'),
        'server_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'version': API_VERSION,
        'architecture': API_ARCHITECTURE,
    })


# ============================================================================
# 主函数 —— P4 已搬到 server_main.py
#
# 414 行的启动装配（argparse / 三态小库开关 / 启动日志 / 预热线程 / app.run）
# 与「HTTP 接口」无关，读接口的人不该先翻 400 行启动代码。
#
# `web_api.main` 仍然可用（launcher / 两个测试都是这么调的），实现走文件末尾
# `__getattr__` 的惰性转发 —— 取到的就是 `server_main.main` 同一个对象。
# 这里**刻意不留**一层 3 行的 `def main()` 转发：留了就是「同名函数两份定义」，
# 指纹工具会把 414 行那个锚点重新冻到这份空壳上（等于自己关掉最该盯的检测）。
# ============================================================================


# ============================================================================
# 兼容层：让 `web_api.DB_PATH = x` 这类旧写法继续穿透到 app_state（P1）
#
# 为什么必须有**写**代理，而不只是读：
#   仓库里有 16 个测试、47 处是这么给假库/假 AI 的 —— `web_api.DB_PATH = '<tmp>'`、
#   `web_api.AI_HELPER = EchoAI()`。如果只做读代理（PEP 562 只覆盖读），这些赋值
#   会变成一个**没人读的模块属性**：测试照旧"通过"，实际跑的是生产库、真 AI。
#   这正是本项目最怕的那种假绿 —— 不报错、数字还好看。
#
# 为什么不是「把 47 处全改掉」：
#   那 16 个测试全都要真库（4.2GB，本机没有），改完**没法跑**。改一批不能验证的
#   调用点，比留一个有守卫的兼容层危险得多。等数据回来（重建批次 B）再统一迁。
#
# 这层自己也被守卫盯着：`tests/check_state_ownership.py` 会实测
#   setattr(web_api, 'DB_PATH', v) → app_state.state.db_path == v
# 映射表少一项就判红。
# ============================================================================
_STATE_ALIASES = {
    'DB_PATH': 'db_path',
    'USER_DB_PATH': 'user_db_path',
    'FAMILY_DB_PATH': 'family_db_path',
    'AI_HELPER': 'ai_helper',
    'AI_CONFIG': 'ai_config',
    'AI_CONFIG_PATH': 'ai_config_path',
}

# P3：`WARM_TRANSLATE` 的**唯一存储**搬到了 warmup.py（理由见那个文件头）。
# 它与上面 6 个不同：那 6 个是「值住在对象里」，这个是「值住在另一个模块的全局里」。
# 为什么不能像它们那样 import 进来就完事：
#   `main()` 里原本是 `global WARM_TRANSLATE` + 赋值 —— 函数内的 global 赋值**直接写
#   本模块 __dict__，绕过下面的 __setattr__**。import 一份进来，`--warm-translate off`
#   会写进副本，而 warmup.start_warmup() 读的是它自己那份 'on' —— 开关静默失效，
#   而且冒烟测不出来（默认就是 on）。
#   所以 main 改成显式写 `warmup.WARM_TRANSLATE`（3 行），这里只做**转发**，
#   不保留本地副本：读永远问 warmup，写永远写 warmup，仓库里只有一份。
_SWITCH_ALIASES = {
    'WARM_TRANSLATE': ('warmup', 'WARM_TRANSLATE'),
}


def __getattr__(name):
    """PEP 562：`web_api.DB_PATH` / `web_api.WARM_TRANSLATE` 读到的都是**唯一那份**。

    P4 多一条：`web_api.main` 也在这里转发到 `server_main.main`。
    launcher 与两个测试都是 `import web_api; web_api.main()` 这么调的，名字不能消失；
    而一旦在**本文件**里写成 `def main()`，指纹工具就会看到「同名函数两份定义」，
    把 414 行那个锚点冻到空壳上 —— 于是最该盯的启动装配失去保护。
    惰性 import 还顺手躲开了循环依赖：本文件不会被 server_main 反向导入。
    """
    if name == 'main':
        from server_main import main as _server_main
        return _server_main
    attr = _STATE_ALIASES.get(name)
    if attr is not None:
        return getattr(app_state.state, attr)
    owner = _SWITCH_ALIASES.get(name)
    if owner is not None:
        return getattr(sys.modules[owner[0]], owner[1])
    raise AttributeError('module %r has no attribute %r' % (__name__, name))


def __dir__():
    return sorted(set(globals()) | set(_STATE_ALIASES) | set(_SWITCH_ALIASES)
                  | {'main'})


class _StateCompatModule(types.ModuleType):
    """把 6 个旧名字上的赋值转成 `setattr(app_state.state, ...)`。"""

    def __setattr__(self, name, value):
        attr = _STATE_ALIASES.get(name)
        if attr is not None:
            setattr(app_state.state, attr, value)
            return
        owner = _SWITCH_ALIASES.get(name)
        if owner is not None:
            # 不写本地副本：留一份就是「两个真相」，而这里没有守卫能看出它们分叉
            setattr(sys.modules[owner[0]], owner[1], value)
            return
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _StateCompatModule


if __name__ == '__main__':
    # P4：main() 的实现搬到 server_main.py 了，而它取装配结果用的是 `import web_api`。
    # 直接 `python web_api.py` 时本模块叫 `__main__`、`sys.modules` 里**没有** 'web_api'，
    # 于是那一次 import 会把本文件**再执行一遍** —— 第二个 Flask app、第二套蓝图注册、
    # 第二个 500 钩子，然后在那个副本上跑起来。先把 `__main__` 登记成 'web_api' 就断了这条路。
    # （launcher 走的是 `import web_api; web_api.main()`，本来就是正常模块名，不受影响。）
    #
    # ⚠️ 这里必须**显式 import**，不能写裸的 `main()`：PEP 562 的 __getattr__ 只对
    #    「从外面取模块属性」生效，模块内部的全局查找不会走它（会 NameError）。
    sys.modules.setdefault('web_api', sys.modules['__main__'])
    from server_main import main as _main_entry
    sys.exit(_main_entry())
