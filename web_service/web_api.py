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
API_VERSION = 'V11.118'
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
    logger.warning('vocab_sync 模块未加载（%s），单词本将只存本地', _e)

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
    logger.warning('word_family 模块未加载（%s），词族功能不可用', _e)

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

    # 请求路径分类
    path = request.path
    req_type = 'other'
    if '/api/search' in path:
        req_type = 'search'
        request_stats['search'] += 1
    elif '/api/word/' in path and '/network' not in path and '/relations' not in path and '/metadata' not in path:
        req_type = 'word_detail'
        request_stats['word_detail'] += 1
    elif '/network' in path or '/full_network' in path:
        req_type = 'network'
        request_stats['network'] += 1
    elif '/api/ask' in path:
        req_type = 'ai_ask'
        request_stats['ai_ask'] += 1
    # ⚠️ 必须**精确**匹配：原来是 `'/api/translate' in path`，于是
    # `/api/translate/memory`（查账本这个动作本身）也被算成一次翻译请求 ——
    # 查一次账、账上的请求数就 +1。账本要拿来对账，分母就不能自己骗自己。
    # 这条修复是 V11.69 账本能成立的**前提**，不是顺手优化。
    elif path.rstrip('/') == '/api/translate':
        req_type = 'translate'
        request_stats['translate'] += 1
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
    request_stats['total'] += 1

    # 详细日志写到文件（DEBUG级别，终端不显示）
    app.logger.debug(
        f'[{user_ip}] {request.method} {path} '
        f'| 类型:{req_type} '
        f'| 状态:{response.status_code} '
        f'| 耗时:{duration:.1f}ms'
    )

    # 错误日志（终端和文件都显示）
    if response.status_code >= 400:
        request_stats['errors'] += 1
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
        'log_file': os.path.join('logs', f'app_{datetime.now().strftime("%Y%m%d")}.log'),
        'server_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'version': API_VERSION,
        'architecture': API_ARCHITECTURE,
    })


# ============================================================================
# 主函数
# ============================================================================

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
    """PEP 562：`web_api.DB_PATH` / `web_api.WARM_TRANSLATE` 读到的都是**唯一那份**。"""
    attr = _STATE_ALIASES.get(name)
    if attr is not None:
        return getattr(app_state.state, attr)
    owner = _SWITCH_ALIASES.get(name)
    if owner is not None:
        return getattr(sys.modules[owner[0]], owner[1])
    raise AttributeError('module %r has no attribute %r' % (__name__, name))


def __dir__():
    return sorted(set(globals()) | set(_STATE_ALIASES) | set(_SWITCH_ALIASES))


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
    main()
