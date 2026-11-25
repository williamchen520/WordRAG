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
import json
import logging
import math
import os
import random
import sqlite3
import sys
import threading
import time
import types
from collections import defaultdict
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
# V11.76：主库连接的唯一出口（只读打开 + 启动校验）。
# ⚠️ 主库一律走 db_guard，别再出现裸的 sqlite3.connect(DB_PATH) —— 那等于把
#    "敲错路径就静默造一个 0 字节空库" 请回来。
import db_guard
# P1：启动期可变状态的唯一容器（不 import 本文件，所以拆 handler 时不会成环）
import app_state
# V11.34：词性别名/中文标签/排序权重**唯一一份**在 pos_norm.py（前端不另留表）
from pos_norm import normalize_pos, normalize_pos_list, pos_label, pos_rank_of_list
# V11.35：语域/主题的收敛表**唯一一份**在 register_taxonomy.py（前端同样不另留表）
from register_taxonomy import (
    REGISTER_ORDER, TOPIC_DISPLAY_LIMIT, register_group_rank, register_of, topic_label,
)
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
import cooccurrence as cooccurrence_query   # V11.45 共现网络（**不新建库**：同一张搭配表的查询时派生视图）
# V11.64：受控翻译第 ② 层（释义模板）。纯函数、不查库、不联网 —— 命中即固定译法，
# 命中后 MT **不得**覆盖（判据 5）。规则表**唯一一份**在这个模块里，前端不存第二份。
import def_template
# V11.66：受控翻译第 ① 层（术语表）。同样不查库不联网；表本身只有一份，
# 在 `web_service/glossary.json`（`def_template.LABELS` 也从那里取）。
# 它是**滤镜**不是闸门：不决定「要不要翻」，只决定括号里写什么。
import glossary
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
# V11.81：启动环境自检（Windows 版本 / 物理内存）。门禁的**唯一**判据在这里，
# 前端只负责按 `/api/sysinfo` 的结果把「本地模型」那一项灰掉 —— 阈值不许两边各写一份。
import sysenv
# V11.84：前缀搜索的**唯一出口**（`LIKE 'p%'` → 区间扫描）。`LIKE` 默认大小写
# 不敏感、用不上 BINARY 索引，实测整表扫 238 万行（中位 634 ms / p95 1,209 ms）；
# 区间扫描是 `SEARCH ... (word>? AND word<?)`（中位 3.6 ms）。数字见
# `tests/measure_search_prefix.py`，判据见 `tests/check_prefix_search.py`。
import prefix_search
# V11.86：词库完整性对账（`/api/data-status`）。纯 stdlib、只读、不建库连接 ——
# 主库坏掉时它照样能回答，这正是它存在的理由。
import datacheck
# V11.81：首次启动的免责声明（记「同意过哪一版条款」）。条款**版本号只有这里一份**，
# 前端界面上显示的版本也是后端给的 —— 前端再写一份就迟早出现「界面 1.0、记录 1.1」。
import consent
# V11.82：作者签名（暗码）。这里**只取 ID 报给 /api/sysinfo**，不做任何判断 ——
# 它的作用是「这份二进制出自本工程」，删掉它程序照跑，所以别把它写成启动闸门。
import watermark
# V11.83：词库的唯一打开入口（按文件头选 sqlite3 / sqlcipher3）。
# 本模块只经 `db_guard` 打主库，但 `/api/sysinfo` 要报「词库是明文还是密文」，
# 所以这里 import 的是**诊断函数**，不是连接函数。
import opendb
# V11.68：受控翻译第 ③ 层（翻译记忆）。**唯一会写库的一层** —— 译文落成一行，
# 下次原样返回，不再经过模型（`docs/TRANSLATION_PLAN.md` §0「受控」的字面含义）。
# 独立小库 `data/translation_tm.db`（主库只读，不往里写），`--tm-db off` 能真关掉。
import tm_store
# V11.69：翻译链路账本（阶段 3）。**不是新功能**，是把 `/api/translate` 已有的
# 7 个出口各记一个名字 —— 否则「只翻没命中的」这句话永远无法核对：
# 一页 7 条里几条真的进了模型，只有账本能回答。纯内存计数，不落库。
import translate_ledger
# V11.71：T10 第 11 项「跨语言对应」—— 词条页那一行「借自 / 同源」。
# **不新建库、不加查询层**：数据本来就在 `words.etymology_detail` 里（两支互不覆盖：
# 模板支 77,227 词 / 语言字段支 66,914 词，并集 154,729，能展示 125,704 = 81.24%）。
# 本模块只做「解析 + 合成一句中文」，纯函数；**关系标签与语言中文名都在这里**（铁律 12）。
import etymology_origin
# V11.97：把词源散文里压平的「Etymology tree」切出来（全库 98,699 条 / 9.8%，
# 集中在高频词）。**只在响应里多给两个字段，原文一个字都不改** ——
# AI 上下文、翻译记忆的键、模板层都挂在 `etymology_text` 上。
import etymology_split
# V11.118：`relations.target` 里有一类是**模板原文**（`la-new:biologia<id:biology>`、
# `-ly<id:adverbial>`、`-`），前端直接拿它当节点标签画 —— 27 字符 = 182px 的标签
# 会把径向的整个类别挤成「每环 1 个」（V11.115 的真瓶颈）。清洗判据全部复用
# V11.54/55/56 在 AI 上下文档量过的那三条，本模块只做搬运 + 去语言码前缀，见 `relation_label.py`。
import relation_label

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

# ============================================================================
# 前端静态目录
# 直接指向 frontend/vue_latest（等价于 static_folder='../frontend/vue_latest'），
# 不复制副本到 web_service/static/，改前端无需同步两份
#
# V11.77：三根路径全部改走 `paths`（唯一实现）。以前这里是
#     _SERVICE_DIR = dirname(abspath(__file__))
#     _PROJECT_ROOT = dirname(_SERVICE_DIR)
# 源码模式对，打包后 `__file__` 在 `_internal/` 里、再 dirname 两次就出了安装目录。
# ============================================================================
FRONTEND_DIR = paths.resource_path('frontend', 'vue_latest')
# V11.77：日志落到**用户可写目录**（`%LOCALAPPDATA%\EtymologyRAG\logs`）。
# V11.76 曾定成「项目根/logs」的绝对路径 —— 那修掉了「日志随 CWD 漂移」，
# 但把位置钉到安装目录上：装进 `Program Files` 时普通用户建不了 logs/，启动即失败。
# 同一个函数在源码 / onedir / Program Files 三种部署下都对。
DEFAULT_LOG_DIR = paths.log_dir()

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path='')
CORS(app)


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


def get_db():
    """获取主库连接（每个请求一个连接，避免跨线程问题）

    V11.76：改走 `db_guard.connect_ro`。两件事同时成立：
      ① **只读** —— 主库是 4.2 GB 语料，运行期写它一律是缺陷；
      ② 路径不对**立刻抛错**，不再由 `sqlite3.connect` 的 create 模式静默造空库。
    """
    return db_guard.connect_ro(state.db_path)


# ============================================================================
# 页面路由
# ============================================================================

@app.route('/')
def index():
    """首页（前端 Vue 版，直接读 frontend/vue_latest/index.html）"""
    return send_from_directory(FRONTEND_DIR, 'index.html')


# ============================================================================
# API 接口
# ============================================================================

@app.route('/api/search')
def api_search():
    """模糊搜索单词（前缀匹配）

    V11.84：改走 `prefix_search.query_prefix`（区间扫描，走索引）。

    旧写法 `word LIKE ?` + `prefix + '%'` 有两个毛病，这次一起收掉：
      ① 计划是 **SCAN**（`LIKE` 默认大小写不敏感，用不上 BINARY 索引），
         238 万行整表扫，p95 1,209 ms；
      ② `%` / `_` 是 LIKE 的通配符，`q=%` 会返回 10 个与输入无关的词。
    现在两者都没了：`q=%` 只找真正以 `%` 开头的词（有 6,172 个非 a–z 开头的词，
    所以这不是空集合）。
    """
    prefix = request.args.get('q', '').lower().strip()
    # limit 以前直连 SQL：`limit=abc` 抛 ValueError（500）、`limit=1e8` 把全库吐出来。
    # 夹取放在 prefix_search（它是这条 SQL 的一部分），范围 [1, 200]。
    limit = prefix_search.clamp_limit(request.args.get('limit', prefix_search.DEFAULT_LIMIT))

    if not prefix:
        return jsonify({'words': []})

    conn = get_db()
    try:
        words = prefix_search.query_prefix(conn, prefix, limit)
    finally:
        conn.close()

    return jsonify({'words': words})


@app.route('/api/word/<word>')
def api_word_full(word):
    """查询单词完整信息（元数据+关系+分类槽）"""
    word = word.lower().strip()
    start = time.time()

    conn = get_db()
    metadata = query_word_metadata(conn, word)
    relations_by_source = query_relations_by_source(conn, word)
    relations_flat = query_relations_flat(conn, word)
    conn.close()

    return jsonify({
        'word': word,
        'metadata': metadata,
        'relations_by_source': relations_by_source,
        'relations_flat': relations_flat,
        'query_time': time.time() - start
    })


@app.route('/api/word/<word>/metadata')
def api_word_metadata(word):
    """查询单词元数据"""
    word = word.lower().strip()
    conn = get_db()
    metadata = query_word_metadata(conn, word)
    conn.close()
    return jsonify(metadata)


@app.route('/api/word/<word>/relations')
def api_word_relations(word):
    """查询单词关系（按数据源分组，用各自分类槽展示）"""
    word = word.lower().strip()
    conn = get_db()
    relations = query_relations_by_source(conn, word)
    conn.close()
    return jsonify(relations)


@app.route('/api/word/<word>/collocations')
def api_word_collocations(word):
    """查询单词的搭配（V11.36，Brown 语料窗口共现）

    数据来自独立小库 `data/collocations.db`（`data_processing/build_collocations.py`
    构建），**不碰主库**。库不存在时返回 `available: false` 而不是报错 ——
    与词族索引同一种降级方式。
    """
    word = word.lower().strip()
    try:
        limit = int(request.args.get('limit', 8))
    except (TypeError, ValueError):
        limit = 8
    limit = max(1, min(limit, 30))
    data = collocation_query.get_collocations(word, limit, include_all=True)
    # `all_content` 是给语义韵算全量用的（未截断），**不下发给前端**：
    # 它和 `left`/`right` 里的条目重复，发出去只会让响应大一倍。
    all_content = data.pop('all_content', [])

    # 每条搭配标上极性。一次批量查完（不是 N 次建连接）。
    shown = []
    for side in ('left', 'right'):
        for group in ('content', 'function'):
            for item in data.get(side, {}).get(group, []) or []:
                shown.append(item['word'])
    polar = polarity_query.get_words(shown)
    for side in ('left', 'right'):
        for group in ('content', 'function'):
            for item in data.get(side, {}).get(group, []) or []:
                p = polar.get(item['word'].lower())
                # 只下发前端需要的字段；`polarity` 为 None 时前端必须按
                # `reason` 区分「客观 / 证据不足 / 未收录」（三件事，不许合并）。
                item['polarity'] = None if p is None else p['polarity']
                item['polarity_reason'] = None if p is None else p['reason']
                item['polarity_share'] = None if p is None else p['share']
                item['polarity_senses'] = (None if p is None
                                           else [p['n_polar'], p['n_senses']])

    # 语义韵：**只用实词**（介词/小品词没有褒贬），且用全量而不是前 8 条。
    data['prosody'] = polarity_query.compute_prosody(
        [(w, n) for w, n, _ in all_content])
    return jsonify(data)


@app.route('/api/word/<word>/cooccurrence')
def api_word_cooccurrence(word):
    """查询单词的**共现网络**（V11.45，T10 第 7 项）

    与上面的 `/collocations` **不是一件事**：
      `/collocations` 回答「这个词跟谁一起出现」（一阶，左右分侧）；
      这个接口回答「**它的那群搭配词，彼此之间谁跟谁抱团**」（语义场骨架）。

    数据源仍然是 `data/collocations.db`（**不新建库、不碰主库**），
    网络是查询时算出来的派生视图 —— 再存一份就是「一个概念两套存储」（铁律 1）。
    库不存在时返回 `available: false`，与搭配同一种降级方式。

    `nodes` 按与中心词的共现次数排序；`edges` 按 **PMI 降序**（边的次数会被词频带跑，
    实测端点平均 zipf 4.71 vs 5.10）。**边是派生的二次结论，PMI 与次数都下发**，
    前端必须能把「凭什么说它们抱团」显示出来。
    """
    word = word.lower().strip()

    def _int_arg(name, default, lo, hi):
        try:
            v = int(request.args.get(name, default))
        except (TypeError, ValueError):
            return default
        return max(lo, min(v, hi))

    nodes = _int_arg('max_nodes', cooccurrence_query.DEFAULT_MAX_NODES, 2, 40)
    edges = _int_arg('max_edges', cooccurrence_query.DEFAULT_MAX_EDGES, 1, 80)
    data = cooccurrence_query.get_cooccurrence(word, max_nodes=nodes,
                                               max_edges=edges)
    return jsonify(data)


@app.route('/api/word/<word>/reference')
def api_word_reference(word):
    """查询单词的 ECDICT 补充信息（V11.37）

    数据来自独立小库 `data/ecdict.db`（`data_processing/build_ecdict.py` 构建），
    **不碰主库**。返回四类主库没有或极缺的信息：

      · `phonetic` —— ⚠ **英式混排记法**（`'dikʃənəri`：重音写作 `'`、长音写作 `:`，
        但**混入了 IPA 专用字符** `ʃ` / `ә` / `ɑ` —— 实测 69.59% 含这类字符，
        所以它既不是纯 ASCII 也不是标准 IPA）。**不是**主库
        `words.pronunciation` 的真 IPA（`/ˈdɪk.ʃə.nə.ɹi/`）；`phonetic_scheme`
        里写明了这一点，前端必须能标出来源，不许混在同一个字段里显示。
      · `infl.as_lemma` / `infl.as_form` —— 屈折变化（主库一张表都没有）：
        前者是「这个词的变形」，后者是「它是哪个词的变形」（查 `went` → `go`）。
      · `translation` —— 中文释义，翻译接口 503 时的离线兜底。
      · `tags` / `collins` / `oxford` / `ranks` —— 考试难度分层（纯新增）。

    库不存在时返回 `available: false`，与搭配库 / 词族索引同一种降级方式。
    """
    word = word.lower().strip()
    return jsonify(ecdict_query.get_reference(word))


@app.route('/api/word/<word>/wordnet')
def api_word_wordnet(word):
    """查询单词的词网义项（V11.40）

    数据来自独立小库 `data/oewn.db`（`data_processing/build_oewn.py` 构建，
    Open English WordNet 2025，CC BY 4.0），**不碰主库**。

    它补的是主库**结构上补不了**的一块：主库的反义/领域/例句全挂在词形文本上，
    所以 `buy` 的反义会拿到 `cheap`（「便宜地买」那个副词义项），而不是 `sell`。
    WordNet 的 synset 天生带义项边界 —— 本接口把「反义 / 同义词集合 / 例句 / 领域」
    全部**挂在具体义项下**返回。

    ⚠ 两条不许含糊的地方：

      · **不下发 offset**。WNDB 的 offset 是文件字节偏移，OEWN 重排就变
        （与 SentiWordNet 按 offset 对齐只中 0.005%）。对外只给 `sense_key`
        （官方稳定键，`buy%2:40:00::`）与 `sense_no`。
      · **义项序号不是全局唯一的**。形容词主体(a)与卫星(s)各从 1 开始，
        卫星还按 head concept 分组 —— `cosy` 有两个 `sense_no = 1`。
        所以 `head` 随义项一起下发，前端必须能显示它。

    库不存在时返回 `available: false`，与搭配库 / ECDICT / 极性库同一种降级方式。
    """
    word = word.lower().strip()
    try:
        limit = int(request.args.get('limit', 30))
    except (TypeError, ValueError):
        limit = 30
    return jsonify(oewn_query.get_word(word, limit=limit))


@app.route('/api/wordnet/status')
def api_wordnet_status():
    """词网库状态（V11.40）：判「库在不在 / 哪版 / 多大」，也供前端显示覆盖规模。"""
    return jsonify(oewn_query.get_status())


@app.route('/api/word/<word>/pron-us')
def api_word_pron_us(word):
    """查询单词的**美式读音**（V11.41）

    数据来自独立小库 `data/cmudict.db`（`data_processing/build_cmudict.py` 构建，
    CMU Pronouncing Dictionary，BSD 式许可），**不碰主库**。

    它补的是音标这块的**第二套体系**：主库 `words.pronunciation` 只有 **5.88%**，
    ECDICT 那份（V11.37 `/reference`）以**英式**为主，CMUdict 是**美式**
    （源生 ARPAbet，`D IH1 K SH AH0 N EH2 R IY0`）。

    ⚠ 三条不许含糊的地方：

      · **只出转写后的 IPA，不出 ARPAbet**。ARPAbet 不是 IPA（`IH1` / `DH` / `ER0`），
        一旦进了响应，前端迟早会把它直接显示出来。转写实现在
        `web_service/us_pron.py`（唯一一份），包括「最大音节首」重音定位。
      · **转写是有损的**：三级重音照源、不标音节边界/闪音/浊化/长音；1,518 个复合词
        源里两个主重音，转写就出两个 `ˈ`（`/ˈaɪˈskɹim/`），**没有擅自降级**。
      · **一个词可能有多套读音**（`read` 现在时 `/ˈɹid/` / 过去式 `/ˈɹɛd/`，
        `the` 三套）。**全部下发**，`ipa` 只是第一条，`readings` 是全量 ——
        不许「只留第一条」的静默裁剪。

    与 `/reference` 的 `phonetic`（ECDICT 英式混排记法）是**两套体系、并列展示**，
    谁也不冒充谁；`scheme` 字段写明了这一点，前端必须标出来源。

    库不存在时返回 `available: false` + `reason: 'db-missing'`，与搭配库 /
    ECDICT / 极性库 / 词网库同一种降级方式。
    """
    word = word.lower().strip()
    return jsonify(us_pron_query.get_word(word))


@app.route('/api/pron-us/status')
def api_pron_us_status():
    """美式读音库状态（V11.41）：判「库在不在 / 多大 / 哪一版」，也供前端显示覆盖规模。"""
    return jsonify(us_pron_query.get_status())


@app.route('/api/degree-scale/status')
def api_degree_scale_status():
    """程度级阶库状态（V11.73）：规模 / 三源条数 / 上游与许可 / 排序口径。

    「范围」比「可用」重要得多：这个库只覆盖 **447 个词形**，
    所以这一条接口存在的意义就是让「为什么随手查一个词看不到级阶」有据可查。
    """
    return jsonify(degree_query.status())


@app.route('/api/word/<word>/network')
def api_word_network(word):
    """查询单词网络（探索模式，1跳邻居，用于点击节点增量扩展）"""
    word = word.lower().strip()
    max_nodes = int(request.args.get('max_nodes', 50))
    relation_types = request.args.get('relation_types', '')

    conn = get_db()
    network = query_network(conn, word, max_nodes=max_nodes, relation_types=relation_types)
    conn.close()

    return jsonify(network)


@app.route('/api/word/<word>/full_network')
def api_word_full_network(word):
    """查询完整网络（全图模式，BFS多跳扩展，一键生成全图）"""
    word = word.lower().strip()
    max_depth = int(request.args.get('max_depth', 3))
    max_breadth = int(request.args.get('max_breadth', 30))
    max_nodes = int(request.args.get('max_nodes', 500))
    relation_types = request.args.get('relation_types', '')

    conn = get_db()
    network = query_full_network(
        conn, word,
        max_depth=max_depth,
        max_breadth=max_breadth,
        max_nodes=max_nodes,
        relation_types=relation_types
    )
    conn.close()

    return jsonify(network)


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


@app.route('/api/translate', methods=['POST'])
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
    data = request.get_json(silent=True) or {}
    text = data.get('text', '')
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
                    text, final, 'ai_qwen', model=_ai_model(),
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
                    'source': 'ai_qwen',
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
# 数据库查询函数
# ============================================================================

def _definition_key(d):
    """释义项的去重键。

    口径必须与 `d not in merged`（Python 的 dict 内容全等）一致：
    两个 dict 相等 ⇔ 排序后的 JSON 相同。**不能只挑 pos/text 两个键**，
    少比一个键，拍平后的条数就会比用户实际看到的少。
    """
    if isinstance(d, dict):
        try:
            return json.dumps(d, sort_keys=True, ensure_ascii=False)
        except (TypeError, ValueError):
            return repr(d)
    return repr(d)


def _fetch_sense_tags(conn, word_ids):
    """一次把整词的义项标签取出来。

    返回 `(map, available)`：
      map: `word_id -> {def_index: {'register': [原始标签…], 'topic': [原始 topic…]}}`
           两个列表都已按 rank 排好（register 按展示顺序，topic 按**从具体到笼统**）。
      available: 表在不在。**缺表不许静默** —— 由 API 报 `tag_stats.available=false`，
                 而不是让界面「看起来没有语域」和「这个词真的没有语域」长得一样。
    """
    out = {}
    if not word_ids:
        return out, True
    sql = ('SELECT word_id, def_index, kind, tag, rank FROM word_sense_tags '
           'WHERE word_id IN (%s)' % ','.join('?' * len(word_ids)))
    try:
        rows = conn.execute(sql, list(word_ids)).fetchall()
    except opendb.OperationalError:
        return {}, False

    raw = {}
    for r in rows:
        slot = raw.setdefault(r['word_id'], {}).setdefault(
            r['def_index'], {'register': [], 'topic': []})
        key = 'register' if r['kind'] == 'register' else 'topic'
        slot[key].append((r['rank'], r['tag']))
    for wid, defs in raw.items():
        for di, slot in defs.items():
            for key in ('register', 'topic'):
                slot[key] = [t for _r, t in sorted(slot[key])]
        out[wid] = defs
    return out, True


def _sort_registers(raws):
    """原始标签 → 去重后的 `{code,label,group}` 列表，按「组 → 组内固定顺序」排。

    排序位来自收敛表（`REGISTER_ORDER`），**前端不自己定顺序**。
    """
    got = {}
    for r in raws:
        info = register_of(r)
        if info and info['code'] not in got:
            got[info['code']] = info
    order = {c: i for i, c in enumerate(REGISTER_ORDER)}
    return sorted(got.values(),
                  key=lambda x: (register_group_rank(x['group']), order.get(x['code'], 999)))


def _merge_def_tags(store, idx, tagmap):
    """把一行的第 j 条释义的标签并到**合并后**的释义下标 idx 上。

    同一句释义可能被多行重复收录（跨源重复）。这里取**并集**：
    只要有任何一行给这句释义标了某个标签，就保留 —— 因为「哪一行先出现」
    是行序的偶然结果，不是判断依据。
    """
    slot = store.setdefault(idx, {'register': [], 'topic': []})
    for raw in tagmap.get('register') or []:
        if raw not in slot['register']:
            slot['register'].append(raw)
    for raw in tagmap.get('topic') or []:
        if raw not in slot['topic']:
            slot['topic'].append(raw)


def query_word_metadata(conn, word):
    """查询单词元数据（从所有数据源取，合并去重）

    V11.34 新增 `entries`：**逐条目**的视图。

    `words` 表一行不是一个「词」，而是一个「词 + 词性 + 词源组」条目
    （`bank` 有 13 行：银行·名 / 银行·动 / 河岸·名 / 倾斜·动 / 堆·名 / 专名 ×2
    + wordnet 2 + etymology_db 1 + unimorph 1 + morpholex 1）。
    `merged` 把这些行按行序拍平成**一个**列表，前端只显示前 5 条 ——
    实测 26,097 个词超过 5 条，其中 **12,732 个的前 5 条全部来自第一个条目**，
    而它们恰好是 run / set / take / draw / break 这类最高频的词。

    `entries[i]['def_indices']` 指向 `merged['definitions']` 的下标，
    所以释义文本在响应里**只有一份**（不复制），前端按索引分组即可。

    注意 `sources` 的形状（**V11.90 变了**）：
      · 以前是 `sources[source] = metadata` —— 赋值不是追加，同一个源的多行互相覆盖，
        实测挡住 **144,884 行（6.09%）**；
      · 现在是 `sources[source] = [metadata, ...]`，**该源的全部条目按行序**都在里面。
        不变量：`sum(len(v) for v in sources.values()) == len(entries) == words 表里该词的行数`
        （由 `tests/check_word_payload.py` §6 独立复算）。
        ⚠️ 这是一次**破坏性变更**（对象 → 列表），仓库内 0 处读者；外部若有消费者读
        `sources[x]['definitions']`，改成 `sources[x][0]['definitions']` 即可。
    """
    result = {
        'word': word,
        'sources': {},
        'merged': {
            'pos_list': [],
            # V11.63：与 pos_list **同序对齐**的中文标签（pos_list 归一后去重，这里按同一个
            # 列表生成）。前端顶部词性标签与行内 `def.pos` 都靠它显示中文，**不再自己存一份
            # 英文→中文映射**（铁律 1：词性唯一权威仍是 pos_norm.pos_label）。
            'pos_labels': [],
            'pronunciation': [],
            'definitions': [],
            'examples': [],
            'etymology_text': '',
        },
        'entries': [],
        # V11.35：义项级语域 / 主题（key 是 merged.definitions 的下标字符串）
        'definition_tags': {},
        'tag_stats': {},
    }

    cursor = conn.cursor()
    cursor.execute('SELECT * FROM words WHERE word = ?', (word,))
    rows = cursor.fetchall()

    # V11.71：跨语言来源（「借自 新拉丁语 biologia」/「同源 德语 frei」）。
    # **不额外查库**：用的是上面这条 SELECT 已经取到的 `etymology_detail` 列。
    # 数据不足时 `build_origin` 返回 None → 这个字段完全不出现（不是空对象）：
    # 「没有来源数据」和「来源是空的」是两件事，前端不该去猜（铁律 41）。
    # ⚠️ 字段名**不叫** `etymology_detail`：V11.62 把那一坨白传删掉了，
    # `check_word_payload` §1.1/§3.1 会拦住它复活；这里只下发合成好的两句话。
    _origin = etymology_origin.build_origin(
        [r['etymology_detail'] for r in rows])
    if _origin:
        result['origin'] = _origin

    # V11.73：程度级阶（「sizeable < big/large < huge < colossal」）。
    # 数据在独立小库 `data/degree_scale.db`（447 个词形 / 187 条刻度），
    # **不并进主库**。绝大多数词在这里是 None → 字段整个不出现（铁律 41：
    # 「没有级阶数据」和「级阶是空的」不是一回事，前端不该去猜）。
    _degree = degree_query.build_block(word)
    if _degree:
        result['degree_scale'] = _degree

    # V11.35：整词一次取完，不在释义循环里逐条查（`bank` 有 13 行）
    tags_by_row, tags_available = _fetch_sense_tags(conn, [r['id'] for r in rows])

    merged_defs = result['merged']['definitions']
    def_tags = {}           # merged 下标 → {'register': [...], 'topic': [...]}
    def_index = {}          # 释义项键 → 在 merged_defs 里的下标
    claimed = set()         # 已被某个条目「认领」的下标（同一个释义只归第一个条目）

    for row in rows:
        source = row['source']
        # V11.62：**不再下发 `etymology_detail`**。
        # 实测（tests/check_word_payload.py，12 个常用词）：
        #   · 整个响应 2,430 KB，其中 etymology_detail 只有 64.5 KB = **2.7%**
        #     （模板部分 15.7 KB = 0.6%）—— 它不是载荷大头，大头是 relations（60% + 40%）；
        #   · 前端 **一次都没读过** 这个字段（`grep etymology_detail frontend/vue_latest` 零命中），
        #     只读 `etymology_text`；
        #   · AI 上下文是服务端直接从库里读的（`ai_helper`），不经过这个响应。
        # 所以它是纯白传：删掉不减少任何可见信息。数据仍在 `words.etymology_detail` 列里，
        # 将来要用（例如 T10 第 11 项要渲染「借自 …」）再**按需**加最小字段，别整块搬。
        metadata = {
            'source': source,
            'word': row['word'],
            'pos_list': json.loads(row['pos_list']) if row['pos_list'] else [],
            'pronunciation': json.loads(row['pronunciation']) if row['pronunciation'] else [],
            'definitions': json.loads(row['definitions']) if row['definitions'] else [],
            'examples': json.loads(row['examples']) if row['examples'] else [],
            'etymology_text': row['etymology_text'] or '',
            'morphemes': json.loads(row['morphemes']) if row['morphemes'] else [],
            'cognates': json.loads(row['cognates']) if row['cognates'] else [],
        }

        # V11.90：`sources[source]` 是**该源全部条目**的列表。
        # 以前这里是 `result['sources'][source] = metadata`（赋值不是追加）→ 同一个源
        # 的多行互相覆盖，实测**挡住 144,884 行（6.09%）**：`bank` 有 13 行，
        # 而 `sources` 里只有 4 个源各一行，另外 9 行的例句 / 词源 / 词素 / 同源词
        # 在响应里根本读不到（`entries` 只有行级的 pos 与 def_indices，不带正文）。
        # 形状因此从「源 → 对象」变成「源 → 列表」——**这是一次有意的破坏性变更**，
        # 仓库内没有读者（前端只读 `merged` / `entries`），并配了
        # `check_word_payload.py` §6 的四条不变量（行数守恒 / 与 entries 同源 / 不串源）。
        result['sources'].setdefault(source, []).append(metadata)

        # V11.34：逐条目视图（行序 = id 升序，与上面这条 SELECT 一致）
        pos_norm = normalize_pos_list(metadata['pos_list'])
        entry = {
            'source': source,
            'pos': pos_norm,
            'pos_labels': [pos_label(p) for p in pos_norm],
            'pos_rank': pos_rank_of_list(pos_norm),
            'definition_count': len(metadata['definitions']),
            'def_indices': [],
        }

        # 合并到 merged（去重）
        # `def_indices` 是**归属**：同一个释义项被多个条目重复收录时（跨源重复、
        # 同一条目内部的重复），只算给**第一次出现**的那个条目。这样
        #   sum(len(e['def_indices'])) == len(merged['definitions'])
        #  且所有下标正好是 0..n-1 —— 前端按组渲染时不会把同一句释义印两遍。
        row_tagmap = tags_by_row.get(row['id']) or {}
        for j, d in enumerate(metadata['definitions']):
            key = _definition_key(d)
            if key not in def_index:
                def_index[key] = len(merged_defs)
                merged_defs.append(d)
            idx = def_index[key]
            if idx not in claimed:
                claimed.add(idx)
                entry['def_indices'].append(idx)
            # V11.35：标签是**义项级**的 —— 必须挂到这一行的第 j 条释义上，
            # 再随它映射到 merged 的下标。按词打标会把整词说成俚语（实测 19.93%
            # 的条目只有部分义项带语域标签）。
            tagmap = row_tagmap.get(j)
            if tagmap:
                _merge_def_tags(def_tags, idx, tagmap)
        result['entries'].append(entry)

        for pos in metadata['pos_list']:
            # V11.34：词性归一后再进 merged —— 不改的话同一个词性会出现两次
            # （wordnet 写 adjective / adv 写 adverb，其余源写 adj / adv）
            p = normalize_pos(pos)
            if p and p not in result['merged']['pos_list']:
                result['merged']['pos_list'].append(p)

        for p in metadata['pronunciation']:
            if p not in result['merged']['pronunciation']:
                result['merged']['pronunciation'].append(p)

        for e in metadata['examples']:
            if e not in result['merged']['examples']:
                result['merged']['examples'].append(e)

        if not result['merged']['etymology_text'] and metadata['etymology_text']:
            result['merged']['etymology_text'] = metadata['etymology_text']

    # V11.97：词源散文里可能压着一棵树（首行 `Etymology tree`，后面每行是「语言 + 词形」）。
    # 直接当散文渲染 = 用户看到一团「Proto-Indo-European *deyḱ- Proto-Italic *deikō …」。
    # 这里**不改 `etymology_text`**，只额外下发切好的两段，让前端把树收进折叠块。
    # 切不出来就都是空串，前端退回「原样显示」——**降级不许比原来更差**。
    _ety = result['merged'].get('etymology_text') or ''
    _tree, _prose = etymology_split.split_tree(_ety)
    result['merged']['etymology_tree'] = _tree
    result['merged']['etymology_prose'] = _prose

    # V11.63：词性中文标签（与 pos_list 同序）。`pos_label()` 对没把握的值**原样返回**，
    # 所以前端拿到的可能是 'encl' 这种码 —— 那是「宁可不译，不许猜」，不是漏配。
    result['merged']['pos_labels'] = [pos_label(p) for p in result['merged']['pos_list']]
    _finalize_def_tags(result, def_tags, tags_available)
    return result


def _finalize_def_tags(result, def_tags, available):
    """把 `def_tags` 整理成对外形状，并算出**必须报出来的隐藏数**。

    `topics_hidden` 是这个项目的一条硬规则（铁律 10：降级不许静默）：
    收敛表里没有的主题**存库但不展示**，所以必须告诉前端「还有几个没显示」，
    否则用户会以为这个词只属于显示出来的那几个领域。
    """
    out = {}
    reg_defs = 0
    topic_defs = 0
    shown_defs = 0
    all_topics = set()
    shown_topics = set()

    for idx in sorted(def_tags):
        slot = def_tags[idx]
        item = {}

        regs = _sort_registers(slot['register'])
        if regs:
            item['registers'] = regs
            reg_defs += 1

        topics = slot['topic']          # 已按「具体 → 笼统」排好
        if topics:
            topic_defs += 1
            all_topics.update(topics)
        shown = []
        for raw in topics:
            label = topic_label(raw)    # 表外 → None，**不展示**
            if not label:
                continue
            shown.append({'raw': raw, 'label': label})
            if len(shown) >= TOPIC_DISPLAY_LIMIT:
                break
        if shown:
            item['topics'] = shown
            shown_defs += 1
            for t in shown:
                shown_topics.add(t['raw'])

        if item:
            out[str(idx)] = item

    result['definition_tags'] = out
    result['tag_stats'] = {
        'available': bool(available),
        'register_defs': reg_defs,
        'topic_defs': topic_defs,
        'topics_total': len(all_topics),
        'topics_shown': len(shown_topics),
        'topics_hidden': len(all_topics - shown_topics),
    }

    # 条目级：把该条目名下释义的语域并起来（组标题上显示「本组有俚语义项」）
    for entry in result['entries']:
        bag = []
        for idx in entry['def_indices']:
            bag.extend((out.get(str(idx)) or {}).get('registers') or [])
        regs = _sort_registers([r['code'] for r in bag])
        if regs:
            entry['registers'] = regs


def query_relations_flat(conn, word):
    """查询扁平关系（按关系类型分组）

    V11.118：`morphophonology` / `inflection` 的 `target` 是 Wiktionary 模板原文，
    不是给人看的（`la-new:biologia<id:biology>` / `-ly<id:adverbial>` / `-`）。
    出接口前过一次 `relation_label.display_label`：
      剥 `<…>` → 逗号串归一 → 去语言码前缀 → 剔占位符 → 剔英文释义（整条丢）。
    清洗只发生在**这一层**，`relations` 表一个字没动；原文与显示不同时多给
    `target_raw`，谁要原文谁拿原文。
    """
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM relations WHERE word = ?', (word,))
    rows = cursor.fetchall()

    result = defaultdict(list)
    seen = defaultdict(set)
    for row in rows:
        rel_type = row['relation_type']
        raw = row['target']
        label = relation_label.display_label(rel_type, raw)
        if label is None:
            continue          # 整条剔：占位符 / 纯释义，画出来只是噪声
        if relation_label.is_morpheme_relation(rel_type):
            # 词素类按 label 去重（`bio-` 与 `bio-, life` 清洗后是同一个词素，
            # 不去重就两根重叠边 + 两个坐标打架，还白占「每类前 6」的名额）
            key = label.casefold()
            if key in seen[rel_type]:
                continue
            seen[rel_type].add(key)
        sources = json.loads(row['sources']) if row['sources'] else []
        refs = json.loads(row['refs']) if row['refs'] else []

        item = {
            'target': label,
            'sources': sources,
            'refs': refs,
        }
        if label != raw:
            item['target_raw'] = raw
        result[rel_type].append(item)

    return dict(result)


def query_relations_by_source(conn, word):
    """查询关系，按数据源分组，用各自分类槽展示

    每个关系条目同时返回：
    - refs：各数据源的原始引用（行号、tags、schema 等）
    - extra：分类槽的附加标签（tags/pos/morpheme_type/language...），供前端按标签过滤
    """
    cursor = conn.cursor()

    cursor.execute('''
        SELECT r.id, r.word, r.target, r.relation_type, r.sources, r.refs,
               c.source as cat_source, c.category, c.sub_category, c.detail_category, c.extra
        FROM relations r
        LEFT JOIN relation_categories c ON r.id = c.relation_id
        WHERE r.word = ?
        ORDER BY r.id
    ''', (word,))

    rows = cursor.fetchall()

    # 按数据源分组，每个数据源内按分类槽组织（4层：source -> category -> sub_category -> detail_category）
    result = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))

    # V11.118：与 `query_relations_flat` 同一套清洗（同一个 `relation_label`）。
    # 两条路都给前端喂 target，只清一条会出现「主图干净、词条页还是 `-ly<id:…>`」。
    deduped = set()
    for row in rows:
        sources = json.loads(row['sources']) if row['sources'] else []
        refs = json.loads(row['refs']) if row['refs'] else []
        try:
            extra = json.loads(row['extra']) if row['extra'] else {}
        except (TypeError, ValueError):
            extra = {}

        raw = row['target']
        label = relation_label.display_label(row['relation_type'], raw)
        if label is None:
            continue          # 占位符 / 纯释义，不进界面
        if relation_label.is_morpheme_relation(row['relation_type']):
            key = (row['cat_source'] or '', row['category'] or '', row['sub_category'] or '',
                   row['detail_category'] or '', label.casefold())
            if key in deduped:
                continue
            deduped.add(key)

        item = {
            'target': label,
            'relation_type': row['relation_type'],
            'sources': sources,
            'refs': refs,
            'extra': extra,
        }
        if label != raw:
            item['target_raw'] = raw

        if row['cat_source']:
            source = row['cat_source']
            cat = row['category'] or '未分类'
            sub_cat = row['sub_category'] or '未分类'
            detail_cat = row['detail_category'] or '未分类'

            result[source][cat][sub_cat][detail_cat].append(item)
        else:
            # 没有分类信息，放到"未分类"
            for source in sources:
                result[source]['未分类']['未分类']['未分类'].append(item)

    return dict(result)


def lemmatize(word):
    """词形还原：返回可能的原形列表（按优先级排序）
    处理：复数→单数、过去式→原形、现在分词→原形、比较级/最高级→原级
    """
    word = word.lower().strip()
    candidates = []

    # 不规则变化字典（常见的）
    irregular = {
        # 复数不规则
        'men': 'man', 'women': 'woman', 'children': 'child',
        'feet': 'foot', 'teeth': 'tooth', 'mice': 'mouse',
        'geese': 'goose', 'oxen': 'ox', 'lice': 'louse',
        # 过去式不规则
        'ran': 'run', 'went': 'go', 'came': 'come', 'saw': 'see',
        'ate': 'eat', 'took': 'take', 'gave': 'give', 'made': 'make',
        'said': 'say', 'got': 'get', 'found': 'find', 'told': 'tell',
        'thought': 'think', 'knew': 'know', 'put': 'put', 'cut': 'cut',
        'hit': 'hit', 'let': 'let', 'set': 'set', 'read': 'read',
        'wrote': 'write', 'spoke': 'speak', 'broke': 'break',
        'chose': 'choose', 'forgot': 'forget', 'began': 'begin',
        'drank': 'drink', 'sang': 'sing', 'swam': 'swim',
        'flew': 'fly', 'grew': 'grow', 'threw': 'throw',
        'drew': 'draw', 'knew': 'know', 'showed': 'show',
        'felt': 'feel', 'kept': 'keep', 'slept': 'sleep',
        'left': 'leave', 'lost': 'lose', 'meant': 'mean',
        'met': 'meet', 'paid': 'pay', 'sent': 'send',
        'spent': 'spend', 'stood': 'stand', 'understood': 'understand',
        'won': 'win', 'brought': 'bring', 'bought': 'buy',
        'caught': 'catch', 'fought': 'fight', 'taught': 'teach',
        'thought': 'think', 'sought': 'seek', 'worked': 'work',
    }

    # 1. 先查不规则变化
    if word in irregular:
        candidates.append(irregular[word])

    # 2. 复数 → 单数
    if word.endswith('ies') and len(word) > 3:
        candidates.append(word[:-3] + 'y')  # flies → fly
    if word.endswith('ves') and len(word) > 3:
        candidates.append(word[:-3] + 'f')   # knives → knif (可能不对，先加)
        candidates.append(word[:-3] + 'fe')  # knives → knife
    if word.endswith('es') and len(word) > 2:
        # 以 s, x, z, ch, sh 结尾的加 es
        if word[-3] in 'sxz' or word[-4:-2] in ('ch', 'sh'):
            candidates.append(word[:-2])  # boxes → box, watches → watch
    if word.endswith('s') and len(word) > 1 and not word.endswith('ss'):
        candidates.append(word[:-1])  # weapons → weapon

    # 3. 过去式 → 原形
    if word.endswith('ied') and len(word) > 3:
        candidates.append(word[:-3] + 'y')  # studied → study
    if word.endswith('ed') and len(word) > 2:
        candidates.append(word[:-2])  # walked → walk
        # 双写辅音字母的情况：stopped → stop
        if len(word) > 3 and word[-3] == word[-4]:
            candidates.append(word[:-3])  # stopped → stop

    # 4. 现在分词 → 原形
    if word.endswith('ying') and len(word) > 4:
        candidates.append(word[:-4] + 'y')  # studying → study
    if word.endswith('ing') and len(word) > 3:
        candidates.append(word[:-3])  # walking → walk
        # 双写辅音字母的情况：running → run
        if len(word) > 4 and word[-4] == word[-5]:
            candidates.append(word[:-4])  # running → run

    # 5. 比较级/最高级 → 原级
    if word.endswith('ier') and len(word) > 3:
        candidates.append(word[:-3] + 'y')  # happier → happy
    if word.endswith('iest') and len(word) > 4:
        candidates.append(word[:-4] + 'y')  # happiest → happy
    if word.endswith('er') and len(word) > 2:
        candidates.append(word[:-2])  # faster → fast
    if word.endswith('est') and len(word) > 3:
        candidates.append(word[:-3])  # fastest → fast

    # 去重，保持顺序，排除和原词一样的
    seen = set()
    result = []
    for c in candidates:
        if c and c != word and c not in seen:
            seen.add(c)
            result.append(c)

    return result


# V11.44：1 跳邻居的**轮转口径**（每个关系类型轮流露面，而不是先到先得）
#
# 为什么必须改：原来写成 `WHERE word = ? LIMIT ?`，**没有 `ORDER BY`**。
#   SQLite 返回的是物理顺序 = 插入顺序 =「按类型分批导入」的先后，
#   于是先导入的 `etymology_relation` / `derivation` 垄断了前 50 行，
#   后导入的 `synonym` / `hyponym` 一条都挤不进来。
#   实测（300 个常用词，`tests/measure_next_candidates.py` 可复现）：
#     `synonym` 可见率 **12.1%**、`hyponym` **10.7%**，而 `derivation` 51.3%。
#   「补了 30 万条关系但用户在网络里看不见」—— 补数据等于白补。
#
# ⚠️ 与 `query_full_network` 里的 `type_priority` 是**两个不同判据，不许共用**：
#   - 那边是**全图**（max_nodes=500、深度 3），节点必然过多 → 必须按**价值**截断，
#     而它认为词源/词素（3.0）最值钱、派生/同义（2.0）次之；
#   - 这边是**1 跳**（max_nodes=50），要的是**多样性** —— 若照搬那份优先级，
#     `etymology` 还是排最前面，本缺陷**修了等于没修**。
#   两边解决的是不同的问题，共用一份只会让其中一个变错。
#
# 轮转的实现：内层给每个类型内部编号 `rn`（第几条），外层按 `rn` 排序 ——
#   第 1 轮 = 每个类型的第 1 条，第 2 轮 = 每个类型的第 2 条……
#   这样 50 个名额会**先铺满所有类型**再进入下一轮，任何类型都不会被饿死。
#   内层 `rn <= ?` 是给扫描行数加上界（每类型最多取 max_nodes 条，绝不会全表扫）。
#
# 外层为什么多取一倍（`LIMIT` 取 2×max_nodes，但凑满 max_nodes 个节点就停）：
#   轮转之后**同一个 target 会通过多种关系出现**（`time–clock` 同时是 synonym 与
#   derivation），而下游按 target 去重 → 取 50 行只凑得出约 47 个节点（实测 -5.1%）。
#   那 3 个节点是真信息，丢了就是退工。多取一倍让去重后仍能凑满 max_nodes；
#   耗时几乎不变 —— 真正的成本在内层扫该词的全部关系行，与外层取多少行无关。
#
# ⚠️ 用到了窗口函数，**要求 SQLite ≥ 3.25**（仓库实测 3.49.1；守卫会钉这一条）。
# 两处都带上 `id`：内层要用它编号、外层要用它做**同轮次内的 tie-break**
# （少了它结果就不确定，同一个词两次查出来的邻居顺序可能不同，守卫没法判）。
# `id` 只是排序用的，调用方按列名取数，多带一列不碍事。
_NETWORK_SQL = (
    'SELECT word, target, relation_type, sources, refs, id FROM ('
    '  SELECT word, target, relation_type, sources, refs, id,'
    '         ROW_NUMBER() OVER (PARTITION BY relation_type ORDER BY id) AS rn'
    '  FROM relations WHERE word = ?{flt}'
    ') WHERE rn <= ? ORDER BY rn, id LIMIT ?'
)


def query_network(conn, word, max_nodes=50, relation_types=''):
    """查询单词网络（探索模式，1跳邻居，用于点击节点增量扩展）
    支持短语自动拆分：如果 word 是短语（含空格）且精确查询不到，
    自动拆分成单词，优先用最后一个单词（英语核心词通常在最后）查询。

    V11.44：取邻居改用**轮转口径**（见 `_NETWORK_SQL`），保证每种关系类型都露面。
    """
    nodes = {}
    edges = []
    used_word = word  # 实际查询的单词（可能是短语拆分后的）
    is_phrase_fallback = False  # 是否触发了短语拆分回退

    def do_query(query_word):
        """执行单次查询，返回是否查到了关系"""
        cursor = conn.cursor()
        if relation_types:
            types = relation_types.split(',')
            placeholders = ','.join(['?'] * len(types))
            flt = f' AND relation_type IN ({placeholders})'
            params = [query_word] + types
        else:
            flt, params = '', [query_word]
        # 多取一倍（见 `_NETWORK_SQL`）：轮转后同一个 target 会跨类型重复，
        # 去重会吃掉几个名额，多取才能让「凑满 max_nodes 个节点」这件事成立。
        cursor.execute(_NETWORK_SQL.format(flt=flt),
                       params + [max_nodes, max_nodes * 2])
        rows = cursor.fetchall()

        found = False
        for row in rows:
            target = row['target']
            if target and target not in nodes:
                if len(nodes) >= max_nodes:
                    break       # 够了就停，不再吞后面的行
                found = True
                rel_type = row['relation_type']
                sources = json.loads(row['sources']) if row['sources'] else []

                nodes[target] = {
                    'id': target,
                    'label': target,
                    'type': rel_type,
                    'sources': sources,
                    'is_center': False,
                    'depth': 1
                }

                edges.append({
                    'source': query_word,
                    'target': target,
                    'relation_type': rel_type,
                    'sources': sources,
                })
        return found

    # 第一步：先精确查询原词
    found = do_query(word)
    is_lemmatized = False  # 是否触发了词形还原

    # 第二步：如果没查到，且不是短语（不含空格），尝试词形还原
    if not found and ' ' not in word:
        lemma_candidates = lemmatize(word)
        for candidate in lemma_candidates:
            nodes.clear()
            edges.clear()
            found = do_query(candidate)
            if found:
                used_word = candidate
                is_lemmatized = True
                break  # 查到了就停止

    # 第三步：如果没查到，且是短语（含空格），按空格拆分
    if not found and ' ' in word:
        words = word.split()
        if len(words) >= 2:
            # 最多拆3个单词（从最后一个开始取，因为英语核心词通常在最后）
            # 2个单词的短语拆2个，3个及以上的短语也只拆3个
            max_parts = 3
            # 取最后 max_parts 个单词
            words_to_split = words[-max_parts:] if len(words) > max_parts else words

            # 先给每个拆分出来的单词都加节点和边（短语包含关系）
            # 这样即使某个单词查不到关系，也能看到它
            phrase_parts = []
            for w in words_to_split:
                w = w.strip()
                if w and w != word:
                    phrase_parts.append(w)
                    nodes[w] = {
                        'id': w,
                        'label': w,
                        'type': 'phrase_part',
                        'sources': ['phrase_split'],
                        'is_center': False,
                        'depth': 1
                    }
                    edges.append({
                        'source': word,
                        'target': w,
                        'relation_type': 'phrase_part',
                        'sources': ['phrase_split'],
                    })

            # 然后从最后一个单词开始依次往前尝试，第一个查到关系的作为核心词
            for i in range(len(phrase_parts) - 1, -1, -1):
                candidate = phrase_parts[i]
                # 临时保存当前的 nodes 和 edges，避免查询失败时污染
                temp_nodes = dict(nodes)
                temp_edges = list(edges)
                found = do_query(candidate)
                if found:
                    used_word = candidate
                    is_phrase_fallback = True
                    # 把核心词标记为中心节点
                    if used_word in nodes:
                        nodes[used_word]['is_center'] = True
                        nodes[used_word]['depth'] = 0
                    break  # 查到了就停止
                else:
                    # 查询失败，恢复之前的 nodes 和 edges
                    nodes = temp_nodes
                    edges = temp_edges

    # 中心节点（用实际查询的单词）
    center_node = {
        'id': used_word,
        'label': used_word,
        'type': 'word',
        'is_center': True,
        'depth': 0
    }
    # 如果触发了短语拆分，在中心节点里标记原始短语
    if is_phrase_fallback:
        center_node['original_phrase'] = word
        center_node['phrase_fallback'] = True

    # 确保中心节点在最前面
    result_nodes = [center_node] + [n for n in nodes.values() if n['id'] != used_word]

    return {
        'nodes': result_nodes,
        'edges': edges,
        'node_count': len(result_nodes),
        'edge_count': len(edges),
        'used_word': used_word,  # 实际查询的单词
        'is_phrase_fallback': is_phrase_fallback,  # 是否触发了短语拆分
        'is_lemmatized': is_lemmatized,  # 是否触发了词形还原
        'original_word': word,  # 用户原始查询的词
    }


def query_full_network(conn, word, max_depth=3, max_breadth=30, max_nodes=500, relation_types=''):
    """查询完整网络（全图模式，BFS广度优先搜索，多跳扩展，一键生成全图）
    动态权重截断：按关系价值分排序，只取高价值的前 max_breadth 个邻居
    """
    nodes = {}
    edges = []
    visited = set()

    # 关系类型优先级（词源/词素 > 派生词/同义词 > 相关词）
    type_priority = {
        'etymology': 3.0, 'etymology_relation': 3.0, 'cognate': 3.0,
        'root': 3.0, 'pie_root': 3.0, 'prefix': 2.5, 'suffix': 2.5,
        'morpheme': 2.5, 'morphophonology': 2.5,
        'derivation': 2.0, 'synonym': 2.0, 'antonym': 2.0,
        'hypernym': 1.5, 'hyponym': 1.5, 'meronym': 1.5,
        'coordinate': 1.0, 'inflection': 1.0, 'related': 0.5,
    }

    def calc_relation_score(rel_type, sources):
        """计算关系价值分：类型优先级 + 数据源数量加分"""
        base = type_priority.get(rel_type, 1.0)
        source_bonus = len(sources) * 0.3 if sources else 0
        return base + source_bonus

    # 中心节点
    nodes[word] = {
        'id': word,
        'label': word,
        'type': 'word',
        'depth': 0,
        'is_center': True
    }
    visited.add(word)

    # BFS队列：(word, depth)
    queue = [(word, 0)]

    cursor = conn.cursor()
    truncated = False  # 是否因为达到上限被截断

    while queue and len(nodes) < max_nodes:
        current_word, depth = queue.pop(0)

        if depth >= max_depth:
            continue

        # 查询当前节点的所有邻居（不限制数量，后面按价值分排序截断）
        if relation_types:
            types = relation_types.split(',')
            placeholders = ','.join(['?'] * len(types))
            cursor.execute(
                f'SELECT * FROM relations WHERE word = ? AND relation_type IN ({placeholders})',
                [current_word] + types
            )
        else:
            cursor.execute(
                'SELECT * FROM relations WHERE word = ?',
                (current_word,)
            )

        rows = cursor.fetchall()

        # 动态权重截断：计算每个关系的价值分，按分排序，取前 max_breadth 个
        scored_rows = []
        for row in rows:
            target = row['target']
            if target and target not in visited:
                rel_type = row['relation_type']
                sources = json.loads(row['sources']) if row['sources'] else []
                score = calc_relation_score(rel_type, sources)
                scored_rows.append((score, row, sources))

        # 按价值分降序排序，取前 max_breadth 个
        scored_rows.sort(key=lambda x: x[0], reverse=True)
        top_rows = scored_rows[:max_breadth]

        for score, row, sources in top_rows:
            target = row['target']
            if target and target not in visited:
                visited.add(target)
                rel_type = row['relation_type']

                nodes[target] = {
                    'id': target,
                    'label': target,
                    'type': rel_type,
                    'depth': depth + 1,
                    'sources': sources,
                    'is_center': False
                }

                edges.append({
                    'source': current_word,
                    'target': target,
                    'relation_type': rel_type,
                    'sources': sources,
                })

                # 如果还没到最大深度，加入队列继续扩展
                if depth + 1 < max_depth and len(nodes) < max_nodes:
                    queue.append((target, depth + 1))
                elif len(nodes) >= max_nodes:
                    truncated = True

    return {
        'nodes': list(nodes.values()),
        'edges': edges,
        'node_count': len(nodes),
        'edge_count': len(edges),
        'max_depth': max_depth,
        'max_breadth': max_breadth,
        'truncated': truncated,  # 是否因为达到上限被截断
    }


# ============================================================================
# 布局计算接口（用 NetworkX 计算布局，同类型节点自动聚类）
# ============================================================================

@app.route('/api/layout', methods=['POST'])
def api_calculate_layout():
    """
    计算图谱布局坐标
    接收节点和边数据，用 NetworkX 力导向布局计算坐标
    同类型节点之间加虚拟边（高权重），实现自动聚类效果
    """
    import networkx as nx

    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    nodes = data.get('nodes', [])
    edges = data.get('edges', [])
    layout_type = data.get('layout_type', 'force')  # force / cluster / circular

    if not nodes:
        return jsonify({'positions': {}})

    start = time.time()

    # 构建 NetworkX 图
    G = nx.Graph()

    # 添加节点
    node_types = {}
    node_depths = {}
    center_node = None
    for node in nodes:
        nid = node['id']
        ntype = node.get('type', node.get('nodeType', 'unknown'))
        ndepth = node.get('depth', 1)
        is_center = node.get('is_center', False)
        G.add_node(nid)
        node_types[nid] = ntype
        node_depths[nid] = ndepth
        if is_center:
            center_node = nid

    # 添加真实边
    for edge in edges:
        source = edge.get('source')
        target = edge.get('target')
        if source and target and source in G and target in G:
            G.add_edge(source, target, weight=1.0, real=True)

    # 分层聚类：只给同一层(depth) + 同一类型(type)的节点加虚拟边
    # 不同层之间不加虚拟边，只有真实边连接，层间互不干扰聚类
    if layout_type == 'cluster':
        # 按 (depth, type) 分组
        layer_type_groups = {}
        for nid in node_types:
            ntype = node_types[nid]
            ndepth = node_depths[nid]
            key = (ndepth, ntype)
            if key not in layer_type_groups:
                layer_type_groups[key] = []
            layer_type_groups[key].append(nid)

        # 给同一层 + 同一类型的节点之间加虚拟边（高权重，吸引力强）
        for (depth, ntype), group_nodes in layer_type_groups.items():
            if len(group_nodes) > 1 and ntype != 'word':  # 中心词不加虚拟边
                for i in range(len(group_nodes)):
                    for j in range(i + 1, len(group_nodes)):
                        # 虚拟边权重高，让同层同类型节点聚在一起
                        G.add_edge(group_nodes[i], group_nodes[j], weight=8.0, real=False)

    # 计算布局
    try:
        # 根据节点数量自适应布局参数（节点越多，间距越大，迭代越多）
        node_count = len(nodes)
        if node_count <= 100:
            # 小规模：紧凑布局
            layout_k = 2.5
            layout_iterations = 300
            layer_radius_base = 150
            layer_radius_step = 130
        elif node_count <= 300:
            # 中等规模：平衡布局
            layout_k = 3.0
            layout_iterations = 500
            layer_radius_base = 180
            layer_radius_step = 160
        else:
            # 大规模（全图模式）：松散布局，减少重叠
            layout_k = 4.0
            layout_iterations = 800
            layer_radius_base = 220
            layer_radius_step = 200

        if layout_type == 'circular':
            # 环形布局
            pos = nx.circular_layout(G, scale=400)
        else:
            # 力导向布局（spring layout）
            # 中心词固定在中心
            fixed_nodes = [center_node] if center_node else None
            pos = nx.spring_layout(
                G,
                k=layout_k,             # 节点之间的理想距离（根据节点数量自适应）
                iterations=layout_iterations,   # 迭代次数（根据节点数量自适应）
                seed=42,          # 随机种子，保证结果可复现
                weight='weight',  # 使用权重
                fixed=fixed_nodes,
                pos={center_node: (0, 0)} if center_node else None,
            )

        # 手动缩放坐标到合适范围，并按 depth 分层（每一层分布在不同半径的圈层上）
        # 先找到最大距离
        max_dist = 0.001  # 避免除零
        for nid, (x, y) in pos.items():
            dist = (x**2 + y**2) ** 0.5
            if dist > max_dist:
                max_dist = dist
        # 缩放到半径 400px
        scale_factor = 400.0 / max_dist

        # 按 depth 设置目标半径（每一层分布在不同圈层上，层间距离根据节点数量自适应）
        # depth=0/1（中心词）→ 半径0
        # depth=2 → 半径 layer_radius_base
        # depth=3 → 半径 layer_radius_base + layer_radius_step
        # 以此类推
        def get_target_radius(depth):
            if depth <= 1:
                return 0
            return layer_radius_base + (depth - 2) * layer_radius_step

        positions = {}
        for nid, (x, y) in pos.items():
            # 先缩放到基础范围
            sx = float(x) * scale_factor
            sy = float(y) * scale_factor

            # 计算当前半径和角度
            current_r = (sx**2 + sy**2) ** 0.5
            if current_r < 0.001:
                # 已经在中心，不用调整
                positions[nid] = {'x': sx, 'y': sy}
                continue

            angle = math.atan2(sy, sx)

            # 按 depth 设置目标半径（保持角度不变，只调整半径）
            ndepth = node_depths.get(nid, 1)
            target_r = get_target_radius(ndepth)

            # 中心词固定在原点
            if nid == center_node:
                positions[nid] = {'x': 0.0, 'y': 0.0}
            else:
                # 保持角度，调整到目标半径（加一点随机扰动，避免同层节点完全重叠）
                random.seed(hash(nid) % 10000)
                jitter = random.uniform(-30, 30)  # 半径方向的小扰动
                final_r = target_r + jitter
                positions[nid] = {
                    'x': final_r * math.cos(angle),
                    'y': final_r * math.sin(angle)
                }

        elapsed = time.time() - start
        return jsonify({
            'positions': positions,
            'node_count': len(nodes),
            'edge_count': len(edges),
            'layout_type': layout_type,
            'elapsed_ms': round(elapsed * 1000, 2)
        })

    except Exception as e:
        return jsonify({'error': f'Layout calculation failed: {str(e)}'}), 500


# ============================================================================
# AI 智能问答接口
# ============================================================================

@app.route('/api/ask', methods=['POST'])
def api_ask():
    """AI 智能问答（V11.78：无 AI 时**仍然返回库内数据**）

    V11.78 之前这里是 `if AI_HELPER is None: 400` —— 于是「没接 AI」等于
    「连数据库都不给查」。现在两种「没有 AI」要分开：

        `AI_HELPER is None`  -> ai_helper 导入失败（代码/依赖坏了）→ 400
        `ai.enabled == False` -> 模式 off 或后端全挂（**正常状态**）→ 200 + 库内数据

    后者返回 `answer: None` + `answer_available: false` + `ai` 块，
    而 `citations` / `morphology` / `keywords` 一个不少。
    """
    if state.ai_helper is None:
        return jsonify({
            'error': 'AI 模块导入失败（ai_helper 不可用），这不是「无 AI 模式」。'
                     '请看启动日志里的 ImportError。'
        }), 400

    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': '请提供问题内容'}), 400

        question = data.get('question', '').strip()
        if not question:
            return jsonify({'error': '问题不能为空'}), 400

        # 调用 AI 助手回答问题（无 AI 时它自己降级成「只给库内数据」）
        result = state.ai_helper.ask(question)

        return jsonify(result)

    except Exception as e:
        return jsonify({'error': f'AI 问答失败: {str(e)}'}), 500


@app.route('/api/analyze_morphology', methods=['POST'])
def api_analyze_morphology():
    """基于分类槽的构词法分析（V11.78：无 AI 时给槽位与同槽词，不给 AI 分析）"""
    if state.ai_helper is None:
        return jsonify({
            'error': 'AI 模块导入失败（ai_helper 不可用），这不是「无 AI 模式」。'
                     '请看启动日志里的 ImportError。'
        }), 400

    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': '请提供单词'}), 400

        word = data.get('word', '').strip()
        if not word:
            return jsonify({'error': '单词不能为空'}), 400

        # 调用构词法分析
        result = state.ai_helper.analyze_morphology(word)

        return jsonify(result)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'构词法分析失败: {str(e)}'}), 500


# ============================================================================
# V11.70：冷启动预热的状态机
# ----------------------------------------------------------------------------
# 为什么要有它：`docs/TRANSLATION_PLAN.md` 里那句「唯一的断崖是冷启动」一直
# 只写在文档里，没人拆开过。拆开之后（`tests/measure_cold_start.py`）是三件事：
#
#     模型加载 · 页缓存冷（开机后第一次）  21,862 ms
#     模型加载 · 页缓存热（被换出后重载）   6,096 ms
#     服务进程自己的冷启动                 2.10 s   ← 以前和模型混算在一起
#
# 结果就是：模型被换出后第一条真实翻译 **7,396 ms**，热态 462~534 ms。
# 而这 7 秒里 **6 秒是加载权重**，跟用户那句文本毫无关系。所以这一版做的事
# 只有一件 —— **把那 6 秒挪到服务刚起来、还没人在等的时候**（实测预热后
# 第一条翻译 647 ms）。
#
# 三条纪律（都有守卫，见 `tests/check_warmup.py`）：
#   1. **绝不影响服务可用性**：跑在 daemon 线程里，失败只留一个 `failed` 状态；
#      Ollama 没开 / 模型没拉都不许让它成为启动失败的原因。
#   2. **可关**：`--warm-translate off` 就一次模型都不碰（显存是别人的）。
#   3. **不许冒充翻译**：预热直接打 Ollama，不经过 `/api/translate`，
#      所以账本（`translate_ledger`）和 `request_stats['translate']` 一个数都不许动。
# ============================================================================
WARM_TRANSLATE = 'on'          # 'on' / 'off'，由 main() 从 --warm-translate 写入

_WARMUP = {
    # off（开关关着）/ unavailable（没有 AIHelper）/ pending（线程还没起）/ running
    # / ready（模型已进显存）/ failed（Ollama 不在或超时 —— 服务照常可用）
    'state': 'off',
    'switch': 'on',
    'started_at': None,
    'finished_at': None,
    'load_ms': None,       # Ollama 自报的 load_duration，不是「墙钟减生成」
    'total_ms': None,
    'wall_ms': None,
    'error': None,
}
_WARMUP_LOCK = threading.Lock()
_warmup_thread = None


def warmup_snapshot():
    """预热状态的一份浅拷贝 —— 外面拿到的改不到内部状态。"""
    with _WARMUP_LOCK:
        return dict(_WARMUP)


def reset_warmup():
    """把状态机恢复到「还没跑过」（**只给守卫用**；运行时不调）。"""
    global _warmup_thread
    with _WARMUP_LOCK:
        _WARMUP.update({
            'state': 'off', 'switch': 'on', 'started_at': None, 'finished_at': None,
            'load_ms': None, 'total_ms': None, 'wall_ms': None, 'error': None,
        })
        _warmup_thread = None


def _warmup_worker(helper):
    """后台线程体：只做「叫模型进显存」这一件事，所有失败都吞成状态。"""
    with _WARMUP_LOCK:
        _WARMUP['state'] = 'running'
    try:
        r = helper.warmup()
    except Exception as e:      # helper 自己保证不抛；这里是第二道网，防止线程炸掉没痕迹
        r = {'ok': False, 'load_ms': None, 'total_ms': None, 'wall_ms': None,
             'error': f'{type(e).__name__}: {e}'}
    ok = bool(r.get('ok'))
    with _WARMUP_LOCK:
        _WARMUP.update({
            'state': 'ready' if ok else 'failed',
            'load_ms': r.get('load_ms'),
            'total_ms': r.get('total_ms'),
            'wall_ms': r.get('wall_ms'),
            'error': r.get('error'),
            'finished_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        })
    if ok:
        _load = r.get('load_ms')
        app.logger.info("  ♻️ 翻译预热: 就绪（加载 %s / 含往返 %.0f ms）—— 第一条翻译不必再等模型"
                        % ('—' if _load is None else '%.0f ms' % _load,
                           r.get('wall_ms') or 0))
    else:
        # 不是错误，是**降级**：服务照常可用，只是第一次翻译要自己等那 6~22 秒
        app.logger.warning("  ⚠️ 翻译预热失败（%s）—— 服务不受影响，但第一条翻译仍要等模型加载"
                           % r.get('error'))


def start_warmup():
    """起后台预热线程（V11.70）。

    **可重复调用**：已经在跑 / 已经跑过就直接返回同一个线程，不会再打一次 Ollama
    —— 「同一个动作发两次请求」在显存和日志上都是纯浪费（守卫 §6 断言的正是这条）。

    Returns:
        threading.Thread | None: 起了线程就返回它；开关关着 / 没有 AIHelper 返回 None。
    """
    global _warmup_thread
    if WARM_TRANSLATE != 'on':
        with _WARMUP_LOCK:
            _WARMUP['switch'] = WARM_TRANSLATE
            _WARMUP['state'] = 'off'
        return None
    if state.ai_helper is None:
        with _WARMUP_LOCK:
            _WARMUP['switch'] = WARM_TRANSLATE
            _WARMUP['state'] = 'unavailable'
            _WARMUP['error'] = 'AIHelper 未加载（ai_helper.py 导入失败）'
        return None
    # V11.78：预热只对**本地**模型有意义。`off` / 纯在线模式下没有本地模型，
    # 硬跑一次只会得到一条 `failed` 状态 —— 那会让人以为「预热坏了」。
    _local = next((p for p in state.ai_helper.chain if p.name == 'local'), None)
    if _local is None or not _local.configured():
        with _WARMUP_LOCK:
            _WARMUP['switch'] = WARM_TRANSLATE
            _WARMUP['state'] = 'unavailable'
            _WARMUP['error'] = ('当前模式（%s）没有本地模型，无需预热'
                                % (state.ai_config.mode if state.ai_config else 'off'))
        return None
    with _WARMUP_LOCK:
        if _warmup_thread is not None:
            return _warmup_thread
        _WARMUP.update({
            'switch': WARM_TRANSLATE,
            'state': 'pending',
            'started_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'finished_at': None,
            'load_ms': None, 'total_ms': None, 'wall_ms': None, 'error': None,
        })
        t = threading.Thread(target=_warmup_worker, args=(state.ai_helper,),
                             name='translate-warmup', daemon=True)
        _warmup_thread = t
    t.start()
    return t


def _sys_for_ai():
    """AI 状态里带的那一小块系统信息（V11.81）。

    前端据此把「本地模型」那一项灰掉。**阈值只从 `sysenv` 来** ——
    前端再写一个 16 就会两头不一致：界面说能开、后端说不行，或者反过来。
    """
    return {
        'local_ai_allowed': sysenv.local_ai_allowed(),
        'mem_total_gb': sysenv.total_memory_gb(),
        'min_local_ai_gb': sysenv.MIN_LOCAL_AI_GB,
        'reason': sysenv.local_ai_reason(),
        'win_ok': sysenv.windows_ok(),
    }


def _ai_status_payload(refresh=False):
    """AI 状态的**唯一**组装处（`/api/ai/status` 与 `/api/ai/config` POST 共用）。

    V11.76 删掉 `api_key_configured`：它读的是 `AIHelper.api_key` —— 那个字段
    自 V11.1 起**从未参与过任何请求**，于是这个字段只有两种取值：
    传了 `--api-key`（死参数）= true，没传 = false。两种情况都与"AI 能不能用"无关。

    V11.78 补上**真探活**：以前只报配置（"base_url 写着 11434" 就算启用），
    而 Ollama 没开的时候用户看到的是「AI 已启用」，点一下等 120 秒超时。
    现在是 `GET /api/tags` / `GET /v1/models` 的**实际结果**，带 10 秒缓存
    （前端一进页面就打这个接口，不快不行）。
    """
    cfg = state.ai_config
    sys_block = _sys_for_ai()

    def _notes(base):
        """配置自带的备注 + 低配机要说的话（不说就等于静默降级）。"""
        out = list(base or [])
        if not sys_block['local_ai_allowed'] and sys_block.get('reason'):
            out.append(sys_block['reason'])
        return out

    if state.ai_helper is None:
        # 导入失败：连配置对象都可能没有。形状要和正常路径**一致**，
        # 否则前端要写两套判据（那正是「两个真相」的开始）。
        return {
            'mode': 'off' if cfg is None else cfg.mode,
            'mode_source': 'default' if cfg is None else cfg.origin_of('mode'),
            'active': 'off',
            'enabled': False,
            'model': None,
            'backend': None,
            'ollama_base': None,
            'degraded': True,
            'degrade_reason': 'ai_helper 导入失败，AI 能力不可用',
            'chain': [],
            'auth_required': False,
            'config_path': state.ai_config_path,
            'notes': ['ai_helper 模块导入失败（见启动日志）'],
            'probe': {'cached': False},
            'warmup': warmup_snapshot(),
            'sys': sys_block,
        }

    res = state.ai_helper.resolution(refresh=refresh)
    data = res.to_dict()
    online_configured = bool(cfg and cfg.online_configured())
    return {
        # ---- 模式与真实生效者 ----
        'mode': data['mode'],
        'mode_source': cfg.origin_of('mode') if cfg else 'default',
        'active': data['active'],
        'enabled': data['enabled'],
        'model': data['model'],
        # `backend` 保留旧名字（前端/文档已在用），值 = 生效的后端名
        'backend': data['active'] if data['enabled'] else None,
        'ollama_base': (cfg.local_base if cfg else None),
        # ---- 降级必须报出来（静默降级是本项目反复踩的坑）----
        'degraded': data['degraded'],
        'degrade_reason': data['reason'],
        # ---- 链：每个后端**实际探活**的结果，不是配置回显 ----
        'chain': data['chain'],
        'auth_required': bool(online_configured and data['active'] == 'online'),
        'online': {
            'configured': online_configured,
            'base_url': cfg.online_base if cfg else '',
            'model': cfg.online_model if cfg else '',
            # ⚠️ 只报「有没有」，不报 key 本身（连长度都不报）
            'key_set': bool(cfg and cfg.key_set()),
        } if cfg else {'configured': False, 'base_url': '', 'model': '', 'key_set': False},
        'config_path': state.ai_config_path,
        'notes': _notes(cfg.notes if cfg else []),
        'probe': {'cached': data['cached'], 'at': data['probed_at']},
        # V11.70：`ready` 之前，「翻译慢」这件事是**可解释**的，不用再靠猜
        'warmup': warmup_snapshot(),
        # V11.81：内存/系统门禁（前端据此禁用「本地模型」；阈值来自 sysenv）
        'sys': sys_block,
    }


@app.route('/api/ai/status')
def api_ai_status():
    """查询 AI 状态（V11.78：四态模式 + 真探活 + 降级链）。

    Query:
        refresh=1  跳过 10 秒探活缓存（设置界面点「测试连接」时用）
    """
    refresh = request.args.get('refresh') in ('1', 'true', 'yes')
    return jsonify(_ai_status_payload(refresh=refresh))


# ============================================================================
# V11.81：启动环境自检 + 帮助页要用的真实路径
# ============================================================================

@app.route('/api/sysinfo')
def api_sysinfo():
    """系统版本 / 物理内存 / 四根路径。

    为什么前端要**问后端**而不是自己判断：
      - 浏览器拿不到物理内存总量（`navigator.deviceMemory` 只有约数，且被隐私策略
        截断到 0.5/1/2/4/8）；
      - 路径（日志在哪、词库在哪）只有后端知道 —— 帮助页要把**绝对路径**写给用户看，
        写死一段 `%APPDATA%\\...` 等于让人自己去猜。
    """
    data = sysenv.snapshot()
    data['paths'] = {
        'user_dir': paths.user_dir(),
        'log_dir': paths.log_dir(),
        'data_root': paths.data_root(),
        'resource_root': paths.resource_root(),
        'crash_log': crashlog.last_log_path(),
    }
    # V11.82：签名 ID（不是判定，只是「这一份是谁打的包」）。原始暗码**不上网** ——
    # ID 是它的 sha256 前 12 位，够售后对数，也不把签名摊在接口上。
    data['build'] = {'watermark': watermark.ID}
    # V11.83：词库形态（明文/密文）+ 驱动 + **密钥来自哪里**（不报值）。
    # 售后最常碰到的一句话是「我的词库打不开」—— 这一行能直接区分
    # 「装了加密版但没拿到密钥」「密钥放错位置」「词库文件被杀毒删了」。
    data['db'] = opendb.describe(state.db_path)
    return jsonify(data)


@app.route('/api/data-status')
def api_data_status():
    """词库完整性（V11.86）：装进来的 9 个库到底对不对。

    为什么要有这个接口：词库包 4.56 GB，装到一半中断是最现实的坏法，
    而 SQLite 只会说 `database disk image is malformed`。有了这条，用户把
    `http://127.0.0.1:5099/api/data-status?detail=1` 的返回贴过来，
    「哪个库、应该是多少字节、实际多少」就直接在答案里了。

    ⚠️ **只比字节数，刻意不做 sha256**：全量 sha256 要 96 秒（实测 49 MB/s），
    放进 HTTP 路由等于让一次误点占住一个请求线程一分半。要验内容走
    `EtymologyRAG.exe --selftest --deep`。

    Query:
        detail=1   附多行明细（默认只给一行结论）
    """
    rep = datacheck.verify(paths.data_root())
    payload = {
        'ok': bool(rep.get('ok')),
        'summary': datacheck.summarize(rep),
        'manifest': rep.get('manifest'),
        'data_version': rep.get('data_version'),
        'expected': rep.get('expected'),
        'present': rep.get('present'),
        'total_bytes': rep.get('total_bytes'),
        'missing': rep.get('missing'),
        'truncated': rep.get('truncated'),
        'size_mismatch': rep.get('size_mismatch'),
        'elapsed_ms': rep.get('elapsed_ms'),
        'data_root': paths.data_root(),
        'db_path': state.db_path,
        # 接口自证：这里**没有** hash_mismatch —— 没算 sha256 就不该有那个字段，
        # 否则读的人会以为「内容验过了」。
        'hash_verified': False,
    }
    if request.args.get('detail') in ('1', 'true', 'yes'):
        payload['detail'] = datacheck.detail_lines(rep)
    return jsonify(payload)


@app.route('/api/app/open-folder', methods=['POST'])
def api_open_folder():
    """在资源管理器里打开一个**白名单**目录（帮助页的「打开日志文件夹」）。

    ⚠️ 只接受 `log` / `user` / `data` 三个键，**不接受前端传路径** ——
    这个服务虽然只绑 127.0.0.1，但同一台机器上的任何网页都能 POST 到它，
    开放「打开任意路径」等于给了别人一个本地文件系统入口。
    """
    import subprocess
    body = request.get_json(silent=True) or {}
    which = body.get('which')
    targets = {
        'log': paths.log_dir(create=True),
        'user': paths.user_dir(create=True),
        'data': paths.data_root(),
    }
    if which not in targets:
        return jsonify({'error': 'which 只能是 %s 之一，收到 %r'
                                 % ('/'.join(sorted(targets)), which)}), 400
    target = targets[which]
    if not os.path.isdir(target):
        return jsonify({'error': '目录不存在：%s' % target}), 404
    try:
        if os.name == 'nt':
            os.startfile(target)            # noqa: 只在 Windows 上有
        else:
            subprocess.Popen(['xdg-open', target])
        return jsonify({'ok': True, 'path': target})
    except Exception as exc:
        return jsonify({'error': '打开失败：%s' % exc, 'path': target}), 500


# ============================================================================
# V11.81：首次启动的免责声明（第 3/5 项）
# ----------------------------------------------------------------------------
#     GET  /api/app/firstrun  -> 要不要弹 / 条款版本 / 上次同意的时间 / 记在哪
#     POST /api/app/consent   -> 记一笔「同意」，落 <用户目录>/consent.json
#
# ⚠️ 三条边界：
#   ① 写入的版本号**只用后端的 `consent.DOC_VERSION`**，客户端传什么都不看 ——
#      否则一个开着旧页面的标签页能把「旧版条款」记成新版的同意；
#   ② 写盘失败**不是 4xx/5xx**，是 200 + `persisted: false` + 原因。前端据此
#      把话说清楚并给一条「仍然进入（本次不记录）」的路 —— 永远关不掉的弹窗
#      会把用户锁在门外；
#   ③ 这个接口只写一个 json，**不碰词库、不碰用户数据**。
@app.route('/api/app/firstrun', methods=['GET'])
def api_app_firstrun():
    return jsonify(consent.status())


@app.route('/api/app/consent', methods=['POST'])
def api_app_consent():
    body = request.get_json(silent=True) or {}
    if body.get('accepted') is not True:
        return jsonify({'error': '只有 accepted=true 才记录（收到 %r）'
                                 % (body.get('accepted'),)}), 400
    record, persisted, err = consent.accept()
    out = {
        'ok': True,
        'persisted': persisted,
        'doc_version': record['version'],
        'accepted_at': record['accepted_at'],
        'path': consent.consent_path(),
    }
    if not persisted:
        out['error'] = '写入失败：%s' % err
    return jsonify(out)


# ============================================================================
# V11.78：AI 设置的后端接口
# ----------------------------------------------------------------------------
# 本版**只做后端**：前端那个「AI 设置」按钮按用户要求留到下一版（先设计）。
# 这里先把契约定下来，免得界面落地时又反过来改接口：
#
#     GET  /api/ai/config  -> 脱敏配置（模式 / 本地 / 在线 / key 是否已配）
#     POST /api/ai/config  -> 改模式或在线配置，**立刻生效、不用重启**
#
# 安全两条：
#   1. key **只写不读**；`clear_key: true` 才清除。
#   2. POST 只接受**本机**请求。服务默认只听 127.0.0.1，但用户可以 `--host 0.0.0.0`
#      —— 那时局域网里的任何人都能改你的 key 指向（把 base_url 换成他的服务器
#      就等于拿走你所有提问内容）。这一条不是洁癖，是泄漏面。
# ============================================================================
def _is_loopback_addr(addr):
    """这个来源地址算不算「本机」。

    `request.remote_addr` 在 Flask 里是字符串（IPv4 / IPv6 / None）。
    `::1` 与 `127.0.0.1` 都要认；`::ffff:127.0.0.1` 是 IPv4-mapped，也要认。
    """
    if not addr:
        return False
    text = str(addr).strip().lower()
    if text in ('127.0.0.1', '::1', 'localhost'):
        return True
    if text.startswith('::ffff:'):
        text = text[len('::ffff:'):]
    return text.startswith('127.')


@app.route('/api/ai/config', methods=['GET'])
def api_ai_config_get():
    """读脱敏配置（**永不回显 key**）。"""
    if state.ai_config is None:
        return jsonify({'error': 'AI 配置尚未初始化（服务可能未通过 main() 启动）'}), 503
    payload = state.ai_config.describe()
    payload['config_path'] = state.ai_config_path
    payload['status'] = _ai_status_payload()
    return jsonify(payload)


@app.route('/api/ai/config', methods=['POST'])
def api_ai_config_post():
    """改 AI 模式 / 在线配置。**立刻生效**（重建降级链，不重启服务）。

    请求体（都可选，只改传了的）::

        {"mode": "off|local|online|auto",
         "local":  {"base_url": "...", "model": "..."},
         "online": {"base_url": "...", "model": "...", "api_key": "...", "timeout": 60},
         "clear_key": true,          // 清掉已存的 key
         "persist": true}            // 是否写盘（默认 true）
    """
    if not _is_loopback_addr(request.remote_addr):
        return jsonify({
            'error': '只允许本机修改 AI 配置（当前来源 %s）。'
                     '需要远程管理请显式开启反向代理鉴权，别把改 key 的接口开放到网络。'
                     % request.remote_addr
        }), 403
    if state.ai_config is None:
        return jsonify({'error': 'AI 配置尚未初始化'}), 503

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({'error': '请求体必须是 JSON 对象'}), 400

    new_cfg = state.ai_config.copy()

    if 'mode' in body:
        mode = ai_config.normalize_mode(body.get('mode'))
        if mode is None:
            return jsonify({'error': 'mode 只能是 %s 之一，收到 %r'
                                     % ('/'.join(ai_layer.MODES), body.get('mode'))}), 400
        new_cfg.mode = mode
        new_cfg.origins['mode'] = 'file'      # 落盘后的真实来源

    local = body.get('local') if isinstance(body.get('local'), dict) else {}
    online = body.get('online') if isinstance(body.get('online'), dict) else {}
    for field, key, section in (('local_base', 'base_url', local),
                                ('local_model', 'model', local),
                                ('online_base', 'base_url', online),
                                ('online_model', 'model', online)):
        if key not in section:
            continue
        raw = (section.get(key) or '').strip() if isinstance(section.get(key), str) else ''
        if field.endswith('_base'):
            try:
                raw = ai_config.clean_base_url(raw, field)
            except ValueError as e:
                return jsonify({'error': str(e)}), 400
        if field.endswith('_model') and not raw:
            return jsonify({'error': '%s 不能为空' % field}), 400
        setattr(new_cfg, field, raw)
        new_cfg.origins[field] = 'file'

    if body.get('clear_key'):
        new_cfg.online_key = ''
        new_cfg.origins['online_key'] = 'file'
    elif isinstance(online.get('api_key'), str) and online.get('api_key').strip():
        new_cfg.online_key = online['api_key'].strip()
        new_cfg.origins['online_key'] = 'file'

    timeout = online.get('timeout')
    if isinstance(timeout, (int, float)):
        if timeout <= 0:
            return jsonify({'error': 'online.timeout 必须大于 0'}), 400
        new_cfg.online_timeout = float(timeout)

    # 保存失败**不许**静默：用户可以接受「这次没存上」，但不能接受「以为存上了」
    saved_to = None
    if body.get('persist', True):
        try:
            saved_to = ai_config.save_config(new_cfg, state.ai_config_path,
                                            persist_key=True)
        except OSError as e:
            return jsonify({'error': '配置保存失败（%s）：%s —— 本次修改未生效'
                                     % (state.ai_config_path, e)}), 500

    # P1：换配置对象走 setter（路径不动 —— 落盘位置在这次请求里没变）
    state.set_ai_config(new_cfg)
    if state.ai_helper is not None:
        state.ai_helper.reconfigure(new_cfg)
        # 换模式之后预热状态要重来：off/online 模式下没有本地模型可预热
        if new_cfg.mode == ai_config.MODE_OFF:
            with _WARMUP_LOCK:
                _WARMUP['state'] = 'off'
                _WARMUP['error'] = '当前为无 AI 模式'
    app.logger.info('AI 配置已更新：mode=%s（写入 %s）'
                    % (new_cfg.mode, saved_to or '内存（persist=false）'))
    payload = new_cfg.describe()
    payload['config_path'] = state.ai_config_path
    payload['saved_to'] = saved_to
    payload['status'] = _ai_status_payload(refresh=True)
    return jsonify(payload)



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
# 意见反馈接口
# ============================================================================

# V11.77：反馈落盘的目录也走用户可写目录。
# 以前是 `os.path.join('logs', 'feedback.jsonl')` —— **CWD 相对**：
# 从仓库根起服务写 `./logs/`，从 `web_service/` 起服务写 `web_service/logs/`，
# 装进 Program Files 则直接写不进去（每次反馈都 500，而用户只会看到「提交失败」）。
FEEDBACK_FILE = os.path.join(paths.log_dir(), 'feedback.jsonl')


@app.route('/api/feedback', methods=['POST'])
def api_submit_feedback():
    """提交意见反馈"""
    try:
        data = request.get_json(force=True)

        # 基本验证
        suggestion = (data.get('suggestion') or '').strip()
        if not suggestion:
            return jsonify({'error': '请填写您的意见和建议'}), 400

        # 构建反馈记录
        feedback = {
            'id': int(time.time() * 1000),
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'ip': request.remote_addr or 'unknown',
            'user_agent': request.headers.get('User-Agent', '')[:200],
            'name': (data.get('name') or '').strip()[:50],
            'contact': (data.get('contact') or '').strip()[:100],
            'rating': int(data.get('rating', 0)),
            'problems': data.get('problems', []),
            'favorite_features': data.get('favorite_features', []),
            'suggestion': suggestion[:2000],
        }

        # 确保logs目录存在
        os.makedirs('logs', exist_ok=True)

        # 追加写入文件（每行一个JSON）
        with open(FEEDBACK_FILE, 'a', encoding='utf-8') as f:
            f.write(json.dumps(feedback, ensure_ascii=False) + '\n')

        app.logger.info(f"收到新反馈 | 评分:{feedback['rating']} | IP:{feedback['ip']} | 建议:{suggestion[:50]}...")

        return jsonify({
            'success': True,
            'message': '感谢您的反馈！我们会认真阅读每一条意见。',
            'feedback_id': feedback['id']
        })

    except Exception as e:
        app.logger.error(f"提交反馈失败: {str(e)}")
        return jsonify({'error': f'提交失败: {str(e)}'}), 500


@app.route('/api/feedback', methods=['GET'])
def api_get_feedback():
    """查看所有反馈（只允许本地IP访问，保护用户隐私）"""
    # 只允许本地访问
    client_ip = request.remote_addr or ''
    if client_ip not in ('127.0.0.1', 'localhost', '::1'):
        return jsonify({'error': '无权限访问，该接口仅允许本地查看'}), 403

    try:
        if not os.path.exists(FEEDBACK_FILE):
            return jsonify({
                'total': 0,
                'feedbacks': [],
                'average_rating': 0,
                'message': '暂无反馈'
            })

        feedbacks = []
        total_rating = 0
        rating_count = 0

        with open(FEEDBACK_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        fb = json.loads(line)
                        feedbacks.append(fb)
                        if fb.get('rating', 0) > 0:
                            total_rating += fb['rating']
                            rating_count += 1
                    except json.JSONDecodeError:
                        continue

        # 按时间倒序
        feedbacks.sort(key=lambda x: x.get('id', 0), reverse=True)

        avg_rating = round(total_rating / rating_count, 1) if rating_count > 0 else 0

        return jsonify({
            'total': len(feedbacks),
            'average_rating': avg_rating,
            'feedbacks': feedbacks,
            'file': FEEDBACK_FILE
        })

    except Exception as e:
        return jsonify({'error': f'读取反馈失败: {str(e)}'}), 500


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

    global WARM_TRANSLATE
    state.set_main_db(args.db)
    # 开关在解析阶段就已经被 argparse 收敛成 on/off（拼错会直接报错退出，
    # 不会被静默当成 on —— 那样等于偷偷占掉 4.4GB 显存）
    WARM_TRANSLATE = args.warm_translate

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
    if WARM_TRANSLATE != 'on':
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


def __getattr__(name):
    """PEP 562：`web_api.DB_PATH` 读到的就是 app_state 里的那一份。"""
    attr = _STATE_ALIASES.get(name)
    if attr is not None:
        return getattr(app_state.state, attr)
    raise AttributeError('module %r has no attribute %r' % (__name__, name))


def __dir__():
    return sorted(set(globals()) | set(_STATE_ALIASES))


class _StateCompatModule(types.ModuleType):
    """把 6 个旧名字上的赋值转成 `setattr(app_state.state, ...)`。"""

    def __setattr__(self, name, value):
        attr = _STATE_ALIASES.get(name)
        if attr is not None:
            setattr(app_state.state, attr, value)
            return
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _StateCompatModule


if __name__ == '__main__':
    main()
