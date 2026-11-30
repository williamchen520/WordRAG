#!/usr/bin/env python3
"""
vocab_sync.py（V11.11）—— 单词本后端持久化与云同步

解决的问题：
    单词本此前只存在浏览器 localStorage 里，换设备 / 清缓存 / 换浏览器即全部丢失。
    本模块把单词本（含 V11.10 的词表）搬到服务端 SQLite，前端仍保留 localStorage
    作为离线缓存，联网时双向同步。

设计取舍：
    - 独立的 SQLite 文件（默认 data/vocab_user.db），不混进 4GB 的 vocabulary.db
    - 同步策略用「整表 upsert + 客户端拉取覆盖」，实现简单、冲突行为可预测
      （服务端为准；单词以 word 为主键，后写覆盖）
    - 鉴权最简：用户名 + 口令（pbkdf2_hmac / sha256 加盐哈希，10 万轮），登录后发内存态 token，
      前端存 localStorage，每次同步带在请求头里

对外接口（Blueprint，挂载在 /api/vocab）：
    POST /api/vocab/auth/register   {name, pass}          -> {ok, token}
    POST /api/vocab/auth/login      {name, pass}          -> {ok, token}
    GET  /api/vocab/state           (X-Vocab-Token)       -> {decks, words, settings}
    POST /api/vocab/sync            (X-Vocab-Token)       -> {ok, saved}
    GET  /api/vocab/status                                -> {enabled, version}
"""

import contextlib
import hashlib
import hmac
import json
import logging
import os
import paths   # V11.77：路径唯一出口
import secrets
import sqlite3
import opendb
import threading
import time
from datetime import datetime

from flask import Blueprint, request, jsonify

from db_switch import DbPath, OFF  # noqa: F401  （同目录；唯一三态实现，V11.72）

logger = logging.getLogger(__name__)

SYNC_VERSION = 'V11.11'

# ---------------------------------------------------------------------------
# 数据库
# ---------------------------------------------------------------------------
# V11.72：三态（未设置 / **关闭** / 指定）—— 与其余 8 个小库同一个实现。
# ⚠️ 以前这里是裸的 `_DB_PATH = None`，于是 `set_db_path(None)` 当场抛
#    `TypeError: path should be string…not NoneType`（`os.path.abspath(None)`）。
#    也就是说这个模块**连「关闭」都表达不出来** —— 和 V11.60 那个
#    「`None` 同时表示没设置和关闭」是同一个病的另一种发作形式。
_DB = DbPath(lambda: _default_db())   # lambda：_default_db 定义在下方
_TOKENS = {}          # token -> {'user_id': int, 'name': str, 'ts': float}
_TOKEN_TTL = 60 * 60 * 24 * 30   # 30 天
_TOKEN_LOCK = threading.Lock()   # V11.135：注册/登录/校验并发读写 dict


def set_db_path(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。

    ⚠️ **只有真路径才建库**：关闭时还去 `makedirs(abspath(None))` 就是本版开工时
    撞到的那个崩溃。建库这件事只属于「要写」的那一态。
    """
    _DB.set(path)
    if _DB.path():
        _init_db()


def _default_db():
    # V11.77：可写库落到用户目录（安装目录通常不可写）。老位置有数据就搬一次。
    return paths.user_db('vocab_user.db',
                         legacy=paths.data_path('vocab_user.db'))


def db_path():
    """实际该连哪个库；**关闭时返回 None**（不是默认路径）。"""
    return _DB.path()


@contextlib.contextmanager
def _conn():
    """**上下文管理器**：退出时一定 close（旧实现 `with _conn() as conn` 只提交、
    不关闭，长期运行会积累连接）。"""
    p = _DB.path()
    if not p:
        # 走不到这里才对：所有路由入口都先过 `_require_db()`。
        # 留着是为了「万一漏了一个入口」时报一句人话，而不是 TypeError。
        raise RuntimeError('单词本后端已关闭（--user-db off），没有可连的库')
    conn = opendb.connect_rw(p, row=True)
    try:
        yield conn
    finally:
        conn.close()


def _init_db():
    p = _DB.path()
    if not p:                       # 关闭态不建库（V11.72）
        return
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with _conn() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS vocab_users (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL UNIQUE,
                salt        TEXT NOT NULL,
                pass_hash   TEXT NOT NULL,
                created_at  TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS vocab_decks (
                id            TEXT PRIMARY KEY,
                user_id       INTEGER NOT NULL,
                name          TEXT NOT NULL,
                source        TEXT DEFAULT '',
                plan_days     INTEGER DEFAULT 30,
                words_per_day INTEGER DEFAULT 0,
                created_at    TEXT DEFAULT '',
                target_date   TEXT DEFAULT '',
                payload       TEXT DEFAULT '{}',
                updated_at    TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS vocab_words (
                user_id          INTEGER NOT NULL,
                word             TEXT NOT NULL,
                phonetic         TEXT DEFAULT '',
                meaning          TEXT DEFAULT '',
                deck_id          TEXT DEFAULT '',
                added_date       TEXT DEFAULT '',
                review_count     INTEGER DEFAULT 0,
                next_review_date TEXT DEFAULT '',
                last_review_date TEXT DEFAULT '',
                mastered         INTEGER DEFAULT 0,
                payload          TEXT DEFAULT '{}',
                updated_at       TEXT NOT NULL,
                PRIMARY KEY (user_id, word)
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS vocab_settings (
                user_id    INTEGER PRIMARY KEY,
                payload    TEXT DEFAULT '{}',
                updated_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_vw_user_deck ON vocab_words(user_id, deck_id)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_vd_user ON vocab_decks(user_id)')
    logger.info('单词本同步库已就绪：%s', _DB.path())


# ---------------------------------------------------------------------------
# 口令哈希
# ---------------------------------------------------------------------------
def _hash_pass(passwd, salt):
    return hashlib.pbkdf2_hmac('sha256', passwd.encode('utf-8'), salt.encode('utf-8'), 100000).hex()


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _int_field(obj, key, default, label):
    """取一个整数字段；坏值抛 ValueError（由路由翻成 400，不许 500）。

    旧版直接 `int(d.get('planDays', 30) or 30)`：客户端传 `"abc"` 时
    ValueError 一路冒到 Flask，整次同步 500，客户端拿不到是哪条坏。
    """
    value = obj.get(key, default)
    if value is None or value == '':
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError('%s.%s 必须是整数（收到 %r）' % (label, key, value))


def _remember_token(token, user_id, name):
    """写入 token 并顺手清掉过期的，dict 不随登录次数无限增长。"""
    now = time.time()
    with _TOKEN_LOCK:
        expired = [k for k, v in _TOKENS.items()
                   if now - v.get('ts', 0) > _TOKEN_TTL]
        for k in expired:
            _TOKENS.pop(k, None)
        _TOKENS[token] = {'user_id': user_id, 'name': name, 'ts': now}


def _user_by_token(token):
    if not token:
        return None
    with _TOKEN_LOCK:
        rec = _TOKENS.get(token)
        if not rec:
            return None
        if time.time() - rec['ts'] > _TOKEN_TTL:
            _TOKENS.pop(token, None)
            return None
        return rec


def _require_user():
    token = request.headers.get('X-Vocab-Token') or request.args.get('token')
    return _user_by_token(token)


def _require_db():
    """库被关掉（或没配置）时，四条数据路由一律 **503 降级**，不许 500。

    V11.72 量到的现状：`--user-db off` 之后
    `/api/vocab/auth/register` 与 `/api/vocab/auth/login` **两条都 500**
    （`sqlite3.connect(None)` → `TypeError`）。
    根因同 V11.60：**「关掉」这条路以前从没被走到过**（铁律 36：死代码不是没风险）。

    返回 None 表示放行；否则返回该直接 `return` 的响应（403/503 由调用方原样返回）。
    """
    if db_path():
        return None
    return jsonify({'ok': False, 'reason': 'db-off',
                    'error': '单词本后端已关闭（--user-db off）'}), 503


# ---------------------------------------------------------------------------
# Blueprint
# ---------------------------------------------------------------------------
bp = Blueprint('vocab_sync', __name__)


@bp.route('/api/vocab/status', methods=['GET'])
def api_status():
    # `reason` 与其余小库同一个说法（`db-off` / `db-missing`）——
    # 「被关掉」和「没建」不是一件事（铁律：reason 也是要给人看的事实）。
    p = db_path()
    return jsonify({'enabled': p is not None,
                    'reason': 'ok' if p else 'db-off',
                    'db': p, 'version': SYNC_VERSION})


@bp.route('/api/vocab/auth/register', methods=['POST'])
def api_register():
    _gone = _require_db()
    if _gone:
        return _gone
    data = request.get_json(silent=True) or {}
    raw_name = data.get('name')
    raw_pass = data.get('pass')
    if not isinstance(raw_name, str) or not isinstance(raw_pass, str):
        return jsonify({'ok': False, 'error': '用户名和密码必须是字符串'}), 400
    name = raw_name.strip()
    passwd = raw_pass
    if not name or not passwd:
        return jsonify({'ok': False, 'error': '用户名和密码都不能为空'}), 400
    if len(passwd) < 4:
        return jsonify({'ok': False, 'error': '密码至少 4 位'}), 400

    with _conn() as conn:
        row = conn.execute('SELECT id FROM vocab_users WHERE name = ?', (name,)).fetchone()
        if row:
            return jsonify({'ok': False, 'error': '用户名已存在'}), 409
        salt = secrets.token_hex(16)
        try:
            conn.execute(
                'INSERT INTO vocab_users (name, salt, pass_hash, created_at) VALUES (?, ?, ?, ?)',
                (name, salt, _hash_pass(passwd, salt), _now())
            )
        except opendb.IntegrityError:
            # 并发注册同名：UNIQUE 冲突转 409，不冒到 500
            return jsonify({'ok': False, 'error': '用户名已存在'}), 409
        row = conn.execute('SELECT id FROM vocab_users WHERE name = ?', (name,)).fetchone()

    token = secrets.token_urlsafe(32)
    _remember_token(token, row['id'], name)
    logger.info('新用户注册：%s', name)
    return jsonify({'ok': True, 'token': token, 'name': name})


@bp.route('/api/vocab/auth/login', methods=['POST'])
def api_login():
    _gone = _require_db()
    if _gone:
        return _gone
    data = request.get_json(silent=True) or {}
    raw_name = data.get('name')
    raw_pass = data.get('pass')
    if not isinstance(raw_name, str) or not isinstance(raw_pass, str):
        return jsonify({'ok': False, 'error': '用户名和密码必须是字符串'}), 400
    name = raw_name.strip()
    passwd = raw_pass
    with _conn() as conn:
        row = conn.execute('SELECT * FROM vocab_users WHERE name = ?', (name,)).fetchone()
    if not row or not hmac.compare_digest(row['pass_hash'], _hash_pass(passwd, row['salt'])):
        return jsonify({'ok': False, 'error': '用户名或密码错误'}), 401
    token = secrets.token_urlsafe(32)
    _remember_token(token, row['id'], name)
    return jsonify({'ok': True, 'token': token, 'name': name})


@bp.route('/api/vocab/state', methods=['GET'])
def api_get_state():
    _gone = _require_db()
    if _gone:
        return _gone
    user = _require_user()
    if not user:
        return jsonify({'ok': False, 'error': '未登录或登录已过期'}), 401
    uid = user['user_id']
    with _conn() as conn:
        decks = {}
        for r in conn.execute('SELECT * FROM vocab_decks WHERE user_id = ?', (uid,)).fetchall():
            d = json.loads(r['payload'] or '{}')
            d.update({
                'id': r['id'], 'name': r['name'], 'source': r['source'],
                'planDays': r['plan_days'], 'wordsPerDay': r['words_per_day'],
                'createdAt': r['created_at'], 'targetDate': r['target_date'],
            })
            decks[r['id']] = d
        words = {}
        for r in conn.execute('SELECT * FROM vocab_words WHERE user_id = ?', (uid,)).fetchall():
            w = json.loads(r['payload'] or '{}')
            w.update({
                'word': r['word'], 'phonetic': r['phonetic'], 'meaning': r['meaning'],
                'deckId': r['deck_id'], 'addedDate': r['added_date'],
                'reviewCount': r['review_count'], 'nextReviewDate': r['next_review_date'],
                'lastReviewDate': r['last_review_date'] or None,
                'mastered': bool(r['mastered']),
            })
            words[r['word']] = w
        srow = conn.execute('SELECT payload FROM vocab_settings WHERE user_id = ?', (uid,)).fetchone()
    settings = json.loads(srow['payload']) if srow else {}
    return jsonify({'ok': True, 'decks': decks, 'words': words, 'settings': settings, 'syncedAt': _now()})


@bp.route('/api/vocab/sync', methods=['POST'])
def api_sync():
    _gone = _require_db()
    if _gone:
        return _gone
    user = _require_user()
    if not user:
        return jsonify({'ok': False, 'error': '未登录或登录已过期'}), 401
    uid = user['user_id']
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'ok': False, 'error': '请求体必须是 JSON 对象'}), 400
    decks = data.get('decks') or {}
    words = data.get('words') or {}
    settings = data.get('settings') or {}
    if not isinstance(decks, dict) or not isinstance(words, dict):
        return jsonify({'ok': False, 'error': 'decks / words 必须是对象'}), 400
    if not isinstance(settings, dict):
        return jsonify({'ok': False, 'error': 'settings 必须是对象'}), 400

    # 先验形状与整数，再碰库：坏输入返回 400 + 具体字段，而不是 500 丢整次同步。
    for did, d in decks.items():
        if not isinstance(d, dict):
            return jsonify({'ok': False, 'error': 'decks.%s 必须是对象' % did}), 400
        try:
            _int_field(d, 'planDays', 30, 'decks.%s' % did)
            _int_field(d, 'wordsPerDay', 0, 'decks.%s' % did)
        except ValueError as e:
            return jsonify({'ok': False, 'error': str(e)}), 400
    for wname, w in words.items():
        if not isinstance(w, dict):
            return jsonify({'ok': False, 'error': 'words.%s 必须是对象' % wname}), 400
        try:
            _int_field(w, 'reviewCount', 0, 'words.%s' % wname)
        except ValueError as e:
            return jsonify({'ok': False, 'error': str(e)}), 400
    now = _now()

    with _conn() as conn:
        for did, d in decks.items():
            conn.execute('''
                INSERT INTO vocab_decks (id, user_id, name, source, plan_days, words_per_day,
                                         created_at, target_date, payload, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, source=excluded.source, plan_days=excluded.plan_days,
                    words_per_day=excluded.words_per_day, created_at=excluded.created_at,
                    target_date=excluded.target_date, payload=excluded.payload,
                    updated_at=excluded.updated_at
            ''', (
                str(did), uid, d.get('name', ''), d.get('source', ''),
                _int_field(d, 'planDays', 30, 'decks.%s' % did),
                _int_field(d, 'wordsPerDay', 0, 'decks.%s' % did),
                d.get('createdAt', ''), d.get('targetDate', ''),
                json.dumps(d, ensure_ascii=False), now
            ))
        for wname, w in words.items():
            conn.execute('''
                INSERT INTO vocab_words (user_id, word, phonetic, meaning, deck_id, added_date,
                                         review_count, next_review_date, last_review_date,
                                         mastered, payload, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, word) DO UPDATE SET
                    phonetic=excluded.phonetic, meaning=excluded.meaning, deck_id=excluded.deck_id,
                    added_date=excluded.added_date, review_count=excluded.review_count,
                    next_review_date=excluded.next_review_date,
                    last_review_date=excluded.last_review_date, mastered=excluded.mastered,
                    payload=excluded.payload, updated_at=excluded.updated_at
            ''', (
                uid, str(wname), w.get('phonetic', ''), w.get('meaning', ''),
                w.get('deckId', '') or '', w.get('addedDate', ''),
                _int_field(w, 'reviewCount', 0, 'words.%s' % wname),
                w.get('nextReviewDate', ''),
                w.get('lastReviewDate') or '', 1 if w.get('mastered') else 0,
                json.dumps(w, ensure_ascii=False), now
            ))
        # settings 用「合并」语义：客户端只带上自己关心的键，
        # 避免空对象 / 不完整对象把服务端已有配置整块清空
        # （与前端 syncPull 的 Object.assign 行为保持一致）
        merged_settings = settings
        try:
            row = conn.execute(
                'SELECT payload FROM vocab_settings WHERE user_id = ?', (uid,)
            ).fetchone()
            if row and row['payload']:
                base = json.loads(row['payload'])
                if isinstance(base, dict) and isinstance(settings, dict):
                    merged_settings = dict(base)
                    merged_settings.update(settings)
        except Exception as e:
            logging.warning('[vocab_sync] settings 合并失败，回退为直接覆盖: %s', e)

        conn.execute('''
            INSERT INTO vocab_settings (user_id, payload, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at
        ''', (uid, json.dumps(merged_settings, ensure_ascii=False), now))

    return jsonify({'ok': True, 'saved': {'decks': len(decks), 'words': len(words)}, 'syncedAt': now})


@bp.route('/api/vocab/logout', methods=['POST'])
def api_logout():
    token = request.headers.get('X-Vocab-Token')
    with _TOKEN_LOCK:
        _TOKENS.pop(token, None)
    return jsonify({'ok': True})
