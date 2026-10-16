#!/usr/bin/env python3
"""
word_family.py（V11.15）—— 词族学习路径：学会一个词根，一次带走一整族单词

解决的问题：
    词源数据里其实已经有完整的同根关系，但它藏在 460 万行的 relations 表里，
    而且指向的是拉丁语/古希腊语的中间形态（portō / portāre / portātor / portābilis），
    直接按字符串反查是查不出词族的：
        - 用 'port' 反查只能得到 airport / carport / heliport（"港口"这一族）
        - import / export / transport / report 指向的是 portō / portāre，串不起来
    本模块把这些形态**归一到同一个词干**（都变成 port），建成一张小反查表，
    于是查 portable 可以直接给出 port 家族的全部成员。

为什么用独立的小库（data/word_family.db）而不是在主库里加索引：
    1. 主库 4GB、是构建产物，改它有风险；派生表放在独立文件里，随时可删可重建
    2. 与 vocab_sync 的做法一致（单词本也是独立库）
    3. 主库缺 (target, relation_type) 复合索引，按 target 反查要 2.9 秒全表扫；
       建成反查表后查询是毫秒级

离线建索引（约 20-30 秒，只需跑一次）：
    & f:/etymology-rag/venv_rag/Scripts/python.exe web_service/word_family.py --build

对外接口（Blueprint，挂载在 /api/word-family）：
    GET /api/word-family/status                  -> {ready, stems, pairs, db}
    GET /api/word-family/<word>?limit=20         -> {word, roots, members}
    GET /api/word-family/<word>/roots            -> 该词自己的词干列表（调试用）
"""

# ---------------------------------------------------------------------------
# 控制台输出安全化（V11.16 修 P1「服务启动即崩」）
# 本模块既被 web_api 导入，也可单独跑（python word_family.py --build），
# 建索引时会把中文进度打到 stdout —— 一旦输出被重定向就会崩，所以自己保证安全。
# 详见 console_io.py 顶部。
# ---------------------------------------------------------------------------
from console_io import make_console_safe

make_console_safe()

import argparse
import json
import logging
import os
import re
import sqlite3
import sys
import time
import unicodedata

from flask import Blueprint, jsonify, request

LOG = logging.getLogger(__name__)

_MAIN_DB = None      # 主库（大，只读）
_FAMILY_DB = None    # 派生反查库（小，可重建）
_READY = None

# ---------------------------------------------------------------- 词干归一

# 拉丁语 / 古希腊语常见屈折后缀。只剥"能让同族词收敛到同一词干"的那些，
# 不去碰真正的词根本体（因此要求剥完之后长度 >= 3）。
_ENDINGS = [
    'abilitatis', 'abilitatum', 'abilitatibus', 'abilitatem', 'abilitate',
    'abilium', 'abilitas', 'abilis', 'abilem', 'abili', 'abilia', 'abile',
    'ationis', 'ationem', 'atione', 'ationes', 'ationum', 'atio',
    'atoris', 'atorem', 'atore', 'atores', 'atorum', 'ator',
    'antis', 'antem', 'antia', 'antium', 'antes', 'ans',
    'entis', 'entem', 'entia', 'entium', 'entes', 'ens',
    'andi', 'ando', 'andum', 'andus', 'anda', 'andae', 'andam',
    'ibus', 'iorum', 'iarum', 'ium', 'iis', 'ia', 'ii', 'io', 'is', 'os', 'on',
    'are', 'ari', 'atus', 'atum', 'ata', 'ate',
    'ere', 'eri', 'iri', 'itus', 'itum', 'ita', 'ire',
    'us', 'um', 'ae', 'em', 'en', 'es', 'a', 'o', 'e', 'i',
]
_ENDINGS = sorted(set(_ENDINGS), key=len, reverse=True)   # 长后缀优先

_MIN_STEM = 4     # 词干最短长度：用来滤掉 re- / -er / in 这类词缀
_MIN_KEEP = 3     # 剥后缀后至少要剩下这么长


def normalize(target):
    """去掉附加符号与标记：portāre -> portare，*per- -> per，-able -> able"""
    s = unicodedata.normalize('NFKD', str(target))
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace('*', '').strip().strip('-')
    return re.sub(r'[^a-z]', '', s)      # 顺带去掉 *terh₂- 里的下标数字


def stem_of(target):
    """归一到词干：portō / portāre / portātor / portābilis / portus -> port
    过短（词缀）或剥完不成词的返回空串，由调用方丢弃。"""
    s = normalize(target)
    if len(s) < _MIN_STEM:
        return ''
    for e in _ENDINGS:
        if len(s) - len(e) >= _MIN_KEEP and s.endswith(e):
            return s[:-len(e)]
    return s


# ---------------------------------------------------------------- 库路径

def set_main_db(path):
    global _MAIN_DB
    _MAIN_DB = path


def set_family_db(path):
    global _FAMILY_DB, _READY
    _FAMILY_DB = path
    _READY = None


def _main_conn():
    if not _MAIN_DB or not os.path.exists(_MAIN_DB):
        raise RuntimeError('主库未配置或不存在：%s' % _MAIN_DB)
    conn = sqlite3.connect(_MAIN_DB)
    conn.row_factory = sqlite3.Row
    return conn


def _family_conn():
    if not _FAMILY_DB:
        raise RuntimeError('词族库未配置')
    conn = sqlite3.connect(_FAMILY_DB)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------- 建索引

def build_index(batch=50000, verbose=True):
    """扫描 relations 里的 etymology_relation，建 (stem, word) 反查表。

    幂等：每次重建都是先 DROP 再 CREATE。
    返回 (词干数, 记录对数, 用时秒)。
    """
    if not _FAMILY_DB:
        raise RuntimeError('请先调用 set_family_db()')
    d = os.path.dirname(os.path.abspath(_FAMILY_DB))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)

    t0 = time.time()
    conn = _family_conn()
    try:
        conn.execute('DROP TABLE IF EXISTS family_stems')
        conn.execute('''CREATE TABLE family_stems (
                            stem TEXT NOT NULL,
                            word TEXT NOT NULL
                        )''')
        conn.commit()
    finally:
        pass

    seen = set()
    rows = []
    written = 0
    src = _main_conn()
    try:
        cur = src.execute(
            "SELECT word, target FROM relations WHERE relation_type = 'etymology_relation'"
        )
        while True:
            chunk = cur.fetchmany(batch)
            if not chunk:
                break
            for r in chunk:
                w = (r['word'] or '').strip().lower()
                if not w or ' ' in w or '-' in w:
                    continue                      # 丢掉短语与带连字符的
                s = stem_of(r['target'])
                if not s:
                    continue
                key = (s, w)
                if key in seen:
                    continue
                seen.add(key)
                rows.append(key)
            if len(rows) >= batch:
                conn.executemany('INSERT INTO family_stems (stem, word) VALUES (?, ?)', rows)
                conn.commit()
                written += len(rows)
                if verbose:
                    print('  已写入 %d 对…' % written)
                rows = []
        if rows:
            conn.executemany('INSERT INTO family_stems (stem, word) VALUES (?, ?)', rows)
            conn.commit()
            written += len(rows)
    finally:
        src.close()

    conn.execute('CREATE INDEX IF NOT EXISTS idx_family_stem ON family_stems(stem)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_family_word ON family_stems(word)')
    conn.commit()
    n_stems = conn.execute('SELECT COUNT(DISTINCT stem) FROM family_stems').fetchone()[0]
    conn.close()

    global _READY
    _READY = True
    dt = time.time() - t0
    if verbose:
        print('建索引完成：%d 个词干 / %d 对关系，用时 %.1fs' % (n_stems, written, dt))
    return n_stems, written, dt


def is_ready():
    """反查表是否已建好（结果缓存，避免每次请求都去查库）"""
    global _READY
    if _READY is True:
        return True
    if not _FAMILY_DB or not os.path.exists(_FAMILY_DB):
        _READY = False
        return False
    try:
        conn = _family_conn()
        n = conn.execute('SELECT COUNT(*) FROM family_stems').fetchone()[0]
        conn.close()
        _READY = n > 0
    except Exception:
        _READY = False
    return _READY


# ---------------------------------------------------------------- 查询

def _first_definition(raw):
    """definitions 列是 JSON 数组：[{"pos":"noun","text":"..."}]，取第一条释义"""
    if not raw:
        return ''
    try:
        arr = json.loads(raw)
        if isinstance(arr, list) and arr:
            for it in arr:
                if isinstance(it, dict) and it.get('text'):
                    return '%s%s' % (('[%s] ' % it['pos']) if it.get('pos') else '', it['text'])
    except Exception:
        return str(raw)[:80]
    return ''


def _first_phonetic(raw):
    if not raw:
        return ''
    try:
        arr = json.loads(raw)
        if isinstance(arr, list) and arr:
            return arr[0] if isinstance(arr[0], str) else ''
        if isinstance(arr, str):
            return arr
    except Exception:
        return str(raw)[:40]
    return ''


def get_roots(word):
    """某词自己的词干（用于展示"这个词由哪些词根构成"）"""
    w = (word or '').strip().lower()
    if not w:
        return []
    conn = _main_conn()
    try:
        rows = conn.execute(
            "SELECT target FROM relations WHERE word = ? AND relation_type = 'etymology_relation'",
            (w,)
        ).fetchall()
    finally:
        conn.close()
    out, seen = [], set()
    for r in rows:
        s = stem_of(r['target'])
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def get_family(word, limit=20):
    """返回同族词。members 按「共享词干数」降序，其次按词长升序（短词更核心）。"""
    w = (word or '').strip().lower()
    if not w:
        return {'word': w, 'roots': [], 'members': []}

    roots = get_roots(w)
    if not roots:
        return {'word': w, 'roots': [], 'members': []}

    # 【关键过滤 2】只保留"字面出现在查询词里"的词根再去匹配。
    # 不加这条时 dictionary 会带出 aria / arian / aries —— 因为它的词源里有个 ari 词干，
    # 而 "dictionary" 本身并不含 ari。要求词根必须是查询词的子串，这类噪音就断了根。
    roots = [s for s in roots if s in w]
    if not roots:
        return {'word': w, 'roots': [], 'members': []}

    conn = _family_conn()
    try:
        # 每个词干 -> 共享这个词干的所有词
        raw_shared = {}      # word -> set(stem)
        for s in roots:
            q = 'SELECT word FROM family_stems WHERE stem = ?'
            for r in conn.execute(q, (s,)).fetchall():
                cand = r['word']
                if cand == w:
                    continue
                raw_shared.setdefault(cand, set()).add(s)
    finally:
        conn.close()

    # 【关键过滤】共享的词干必须是该词字面上的子串。
    # 没有这条，port 会把 ford / firth / fjord / malta / part / posho 全拉进来 ——
    # 它们只是共享更上层的 PIE 词源（*per-，与"搬运"无关）或纯属地名，对学习者毫无价值。
    # 有这条之后，import / deport / sport / transportable 留下，ford 这类出局。
    shared = {}
    for cand, stems in raw_shared.items():
        usable = set(s for s in stems if s in cand)
        if usable:
            shared[cand] = usable

    if not shared:
        return {'word': w, 'roots': roots, 'members': []}

    # 排序：共享词干多的优先，其次词短者优先
    ranked = sorted(shared.items(), key=lambda kv: (-len(kv[1]), len(kv[0])))
    picked = ranked[:max(1, min(int(limit), 100))]
    picked_words = [p[0] for p in picked]

    # 批量取音标与释义（主库 words 按 word 有索引）
    meta = {}
    src = _main_conn()
    try:
        marks = ','.join('?' * len(picked_words))
        rows = src.execute(
            "SELECT word, pronunciation, definitions, pos_list FROM words "
            "WHERE word IN (%s) AND definitions IS NOT NULL AND definitions != ''" % marks,
            picked_words
        ).fetchall()
        for r in rows:
            if _is_proper_noun(r['pos_list']):
                continue          # 丢掉地名 / 人名（malta、porth 之类）
            meta.setdefault(r['word'], (_first_phonetic(r['pronunciation']),
                                        _first_definition(r['definitions'])))
    finally:
        src.close()

    members = []
    for cand, stems in picked:
        if cand not in meta:
            continue
        ph, df = meta[cand]
        members.append({
            'word': cand,
            'phonetic': ph,
            'meaning': df,
            'shared': sorted(stems),
            'score': len(stems),
        })
    return {'word': w, 'roots': roots, 'members': members}


def _is_proper_noun(pos_list_raw):
    """pos_list 形如 ["name"] / ["noun","name"]，含 name 就当专有名词丢掉"""
    if not pos_list_raw:
        return False
    try:
        arr = json.loads(pos_list_raw)
        return isinstance(arr, list) and 'name' in arr
    except Exception:
        return 'name' in str(pos_list_raw)


# ---------------------------------------------------------------- Blueprint

bp = Blueprint('word_family', __name__)


def _not_ready():
    return jsonify({
        'ok': False,
        'error': '词族索引尚未构建',
        'hint': '运行：python web_service/word_family.py --build（约 20-30 秒，只需一次）',
    }), 503


@bp.route('/api/word-family/status')
def api_family_status():
    ready = is_ready()
    info = {'ok': True, 'ready': ready, 'db': _FAMILY_DB}
    if ready:
        conn = _family_conn()
        try:
            info['stems'] = conn.execute('SELECT COUNT(DISTINCT stem) FROM family_stems').fetchone()[0]
            info['pairs'] = conn.execute('SELECT COUNT(*) FROM family_stems').fetchone()[0]
        finally:
            conn.close()
    return jsonify(info)


@bp.route('/api/word-family/<word>')
def api_family(word):
    if not is_ready():
        return _not_ready()
    try:
        limit = int(request.args.get('limit', 20))
    except ValueError:
        limit = 20
    return jsonify({'ok': True, 'data': get_family(word, limit)})


@bp.route('/api/word-family/<word>/roots')
def api_roots(word):
    return jsonify({'ok': True, 'word': word, 'roots': get_roots(word)})


# ---------------------------------------------------------------- CLI

def main(argv=None):
    argv = argv or sys.argv[1:]
    ap = argparse.ArgumentParser(description='词族索引构建与查询')
    ap.add_argument('--build', action='store_true', help='构建 / 重建词族反查表')
    ap.add_argument('--main-db', default=None, help='主库路径（默认 data/unified_db/vocabulary.db）')
    ap.add_argument('--family-db', default=None, help='词族库路径（默认 data/word_family.db）')
    ap.add_argument('--query', default=None, help='建完顺手查一个词，例如 --query portable')
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)-7s | %(message)s')

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    set_main_db(a.main_db or os.path.join(root, 'data', 'unified_db', 'vocabulary.db'))
    set_family_db(a.family_db or os.path.join(root, 'data', 'word_family.db'))

    if a.build:
        print('主库: %s' % _MAIN_DB)
        print('词族库: %s' % _FAMILY_DB)
        build_index()

    if a.query:
        if not is_ready():
            print('索引未就绪，请先 --build')
            return 1
        d = get_family(a.query)
        print('\n%s 的词根: %s' % (d['word'], ', '.join(d['roots'])))
        print('%s 的同族词（共 %d）:' % (d['word'], len(d['members'])))
        for m in d['members'][:20]:
            print('   %-18s %-18s %s   [共享 %s]' %
                  (m['word'], m['phonetic'][:16], m['meaning'][:44], ','.join(m['shared'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
