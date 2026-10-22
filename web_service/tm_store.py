# -*- coding: utf-8 -*-
"""翻译记忆（TM）—— 阶段 2 的存储层：**译文变成库里的一行，而不是模型的一次输出**。

## 它解决的问题

现在是「每次现场生成」：模型一换、提示一改，同一句换个说法；换词即清空，
回看上一个词要全部重翻。TM 把「翻过的那一句」记下来，下次**原样返回**，
不再经过模型 —— 这才是 `docs/TRANSLATION_PLAN.md` §0 说的「受控」。

## 三个数决定它的形状（`tests/measure_tm_scope.py`，2026-10-20 全库实测）

方案文档 §3 写的是「32.39% 的请求是重复串」。那个口径是**全库静态去重**
（1 − distinct/total），它回答的是「如果全都预翻过能省多少」。TM 是按需长出来的，
所以真实口径小得多，两个数**不能互相替代**：

| 口径 | 数 | 含义 |
|---|---|---|
| 静态重复（释义） | 31.68% | 只作对照，**不是** TM 命中率 |
| **跨词复用**（释义） | 118,275 种 / 1,725,746 = **6.85%** | 别的词下也有这句 → TM 自己长出来的唯一来源 |
| 　其中模板层已吃掉 | 29,660 = 25.08% | 那部分不算 TM 的功劳（V11.64 先管了） |
| **一页的命中率**（抽 200 词） | **13.27%** | 释义 21.16% / 例句 2.38% / 词源 2.15% |
| 整页一条都不命中的词 | **70.5%** | 这才是「首访」的常态 |

→ 所以本层**不做预翻**（释义全量去重 172 万条 × 0.5 s ≈ 240 小时，且 441 MB），
只按需写。TM 的主要收益不是「跨词命中 13%」，而是**同一个词看第二遍不再花钱、
措辞不再变**——这件事只有真实点击数据能证明，所以本模块**把每次写入都当点击记录**
（`created_at` + `hits`）。

## 归一化：只做**无损**的两件事

去首尾空白 + 折叠内部空白。**不小写** —— 实测折叠只能多认 **0.56%**，
却会让 `Polish`（波兰的）和 `polish`（抛光）撞成同一行。少 0.56% 命中是代价，
静默错译是事故（铁律 30：归一化不是通则）。

## 为什么不写进主库

`vocabulary.db` 是**只读**的（`data_processing/` 之外谁也不许写）。TM 是运行时
长出来的数据，天然可写，所以单独一个库 `data/translation_tm.db`，用 `db_switch`
的三态开关（`--tm-db off` 能真关掉）。

## 写回的三条纪律

1. **只写 MT 真的成功的结果**（`source='ai_qwen'`）。迷你词典兜底（V11.19）
   **不写** —— 那是降级，降级一旦落库就变成永久（下次再也不重试，铁律 2）。
2. **已有的行不覆盖**（`ON CONFLICT DO NOTHING`）。第一行就是权威；想改译文
   就 `UPDATE` 那一行，别让模型把它刷回去 —— 这正是「受控」的定义。
3. **写失败不许影响翻译**。写库抛异常 → 返回 `(False, reason)`，调用点记一条
   warning 后照常返回译文；但**不许静默**（否则用户以为在攒，其实一条没存）。

## 写路径**不建库**（V11.68 实测踩到的坑）

第一版 `remember()` 用 `create=True`，于是任何**没有配置过 TM** 的地方
（测试里的 `test_client()`、脚本里 `import web_api`）第一次成功翻译就
**把库建到 `data/translation_tm.db` 上**，并且把桩的假译文写进去。
实测后果：`tests/check_glossary.py` 的回显桩把 `（法律）A formal accusation.`
存进了生产库，之后的 `test_translate_contract.py` 第二次请求同一句直接命中缓存，
`source` 从 `ai_qwen` 变成 `tm`、该报失败的地方变成 200 —— **三个守卫同时假红**。

所以：**只有 `main()` 建库**（`ensure_schema`），写路径只往**已经存在**的库里写。
库不在 → `db-missing`，调用点按「库不在」报一次（不刷屏），翻译照常。
"""
import os
import paths   # V11.77：路径唯一出口
import sqlite3
import opendb
from datetime import datetime, timezone

from db_switch import DbPath, reason as _db_reason

#: 三态开关（未设置 / 关闭 / 指定）—— 唯一实现在 `db_switch.py`（V11.60）。
_DB = DbPath(lambda: _default_db())

#: 一行 TM 的键长上限。**不是拍的**：全库真实请求最长的一条是例句 **5,171** 字符
#: （词源最长 3,888、释义 p99 = 218 / max = 710），所以 6,000 能装下全部真实数据，
#: 只挡「有人往接口里灌长文本」这种滥用。被挡的请求记在 `stats()['skipped_long']`。
MAX_KEY_CHARS = 6000

#: 表名/列名只此一处（守卫按列名对账，别再抄第二份）。
TABLE = 'translation_memory'

#: 复读（runaway）判据的四个常数 —— **唯一实现**，调用点与守卫都从这里取。
#:
#: 2026-10-22 实测（`biology` 一次真实事故）：qwen2.5 偶发采样循环，把 1,048 字符的
#: 词源文本翻成 2,557 字符、`原始印欧语` 重复 **180** 次；修好后同一个词只出 439–472
#: 字符、7–8 次（与原文 7 次吻合）。库里 18 行正常译文的中/英长度比值是 **0.17–0.41**，
#: 而那条坏行是 **2.44** —— 所以「比值」这一条就足以分辨，窗口重复是第二道保险。
#:
#: 为什么必须在**入库前**拦：TM 的纪律「已有的行不覆盖」会把一次事故变成永久事故
#: （之后每次访问都 `source=tm` 命中坏行，永远不再重试）。这是那次事故的真正根因。
RUNAWAY_RATIO = 1.8          # 译文长度 / 原文长度 的容忍上限
RUNAWAY_ABS = 60             # 比值判据的绝对余量（短句的中文偶尔会更长）
RUNAWAY_MIN_LEN = 200        # 译文短于这个长度不做绝对值判（避免误伤短句）
RUNAWAY_WIN = 24             # 滑动窗口宽度（字符）
RUNAWAY_WIN_HITS = 4         # 同一个窗口出现 > 4 次即判复读


def looks_runaway(translation, source):
    """译文像不像模型陷入复读。返回 `True` 表示**不可信、不该入库**。

    两条独立的判据，任一条命中即判：
      1. **长度比值**：`len(dst) > max(RUNAWAY_MIN_LEN, 1.8*len(src) + 60)`。
         en→zh 正常是变短（实测 0.17–0.41），变长近一倍只可能是复读或跑题。
      2. **窗口重复**：同一个 24 字符窗口出现 > 4 次。复读的典型形状是
         「原始印欧语 *-i-eh₂ 原始印欧语 *-i-eh₂ …」，窗口法对它最敏感。
         原文太短时窗口法会自己失效（窗口数不够），所以两条要一起用。

    ⚠️ **不做「判出来就丢」的处理在调用方**：本函数只回答「像不像」，
    重试 / 丢弃 / 是否返回 503 由调用点决定（`web_api.api_translate`）。
    """
    if not isinstance(translation, str) or not translation:
        return False
    src_len = len(source) if isinstance(source, str) else 0
    if len(translation) > max(RUNAWAY_MIN_LEN, int(RUNAWAY_RATIO * src_len) + RUNAWAY_ABS):
        return True
    if len(translation) >= RUNAWAY_WIN * (RUNAWAY_WIN_HITS + 1):
        seen = {}
        for i in range(0, len(translation) - RUNAWAY_WIN + 1):
            w = translation[i:i + RUNAWAY_WIN]
            c = seen.get(w, 0) + 1
            if c > RUNAWAY_WIN_HITS:
                return True
            seen[w] = c
    return False

SCHEMA = """
CREATE TABLE IF NOT EXISTS translation_memory (
    key          TEXT PRIMARY KEY,     -- 归一化后的原文（去首尾空白 + 折叠空白，不小写）
    translation  TEXT NOT NULL,        -- 最终中文（受控层拼好的那个，不是裸 MT 输出）
    source       TEXT NOT NULL,        -- 写入时的层：ai_qwen（只有它真的写）
    model        TEXT,                 -- 模型名 —— 换模型之后要能追责
    glossary     TEXT,                 -- 命中的术语（NULL = 没经过术语表）
    created_at   TEXT NOT NULL,        -- UTC ISO8601
    hits         INTEGER NOT NULL DEFAULT 0,
    last_hit_at  TEXT                  -- UTC ISO8601
) WITHOUT ROWID
"""

#: 运行期计数器（不落库，重启清零）—— 只用于「今天到底存了几条」这种观察。
_STATS = {'written': 0, 'skipped_long': 0, 'skipped_empty': 0, 'duplicate': 0,
          'skipped_runaway': 0, 'write_failed': 0, 'hit': 0, 'miss': 0,
          'lookup_failed': 0, 'last_write_error': None}


def normalize_key(text):
    """TM 的键：**只有**去首尾空白 + 折叠内部空白（见模块头「归一化」）。"""
    if not isinstance(text, str):
        return ''
    return ' '.join(text.split())


def set_tm_db(path):
    """路径三态：具体路径 / `db_switch.OFF`（关闭）/ `None`（恢复默认）。"""
    _DB.set(path)


def _default_db():
    # V11.77：可写库落到用户目录（安装目录通常不可写）。老位置有数据就搬一次。
    return paths.user_db('translation_tm.db',
                         legacy=paths.data_path('translation_tm.db'))


def db_path():
    """实际该连哪个库；**关闭时返回 None**（不是默认路径）。"""
    return _DB.path()


def _connect(path=None, create=False):
    """连库。`create=False` 时不建库（读路径不许顺手建一个空库）。

    返回 `(conn, reason)`；reason 为 `''` 表示成功，否则是 `db-off` / `db-missing` /
    `db-broken`（三个都由 `db_switch.is_down()` 认得出「库不在」这一类）。
    """
    p = path or db_path()
    if not p:
        return None, _db_reason(p)
    if not create and not os.path.exists(p):
        return None, _db_reason(p)
    try:
        conn = opendb.connect_rw(p, timeout=3.0)
        conn.execute('PRAGMA busy_timeout=3000')
        # WAL：Flask 是 threaded=True，读和写会撞在同一个库上。
        # 每次 PRAGMA 都写一次也无妨（journal_mode 已 WAL 时是空操作）。
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=NORMAL')
        return conn, ''
    except (sqlite3.Error, OSError):
        return None, 'db-broken'


def ensure_schema(path=None):
    """建表（幂等）。启动时调一次 —— 否则第一次写才建库，错误会晚到用户面前。

    返回 `(ok, reason)`。
    """
    conn, why = _connect(path, create=True)
    if conn is None:
        return False, why
    try:
        conn.execute(SCHEMA)
        conn.commit()
        return True, ''
    except opendb.Error:
        return False, 'db-broken'
    finally:
        conn.close()


def is_ready(path=None):
    """库在、表在 —— 再用 `LIMIT 1` 确认表真能读（铁律 28：不靠命中率判存在）。"""
    conn, _ = _connect(path)
    if conn is None:
        return False
    try:
        conn.execute('SELECT 1 FROM %s LIMIT 1' % TABLE)
        return True
    except opendb.Error:
        return False
    finally:
        conn.close()


def lookup(text, path=None):
    """查 TM。返回 `(translation, reason)`。

    reason：
        'hit'         命中（`translation` 是中文）
        'miss'        库正常，没有这一句
        'empty'       归一化后是空串（本层不适用）
        'too-long'    超过 `MAX_KEY_CHARS`（本层不适用，**不写也不查**）
        'db-off'      被 `--tm-db off` 显式关掉
        'db-missing'  库还没建（正常：还没人翻过）
        'db-broken'   库在但打不开 / 表缺失
    """
    key = normalize_key(text)
    if not key:
        return None, 'empty'
    if len(key) > MAX_KEY_CHARS:
        return None, 'too-long'
    conn, why = _connect(path)
    if conn is None:
        _STATS['lookup_failed'] += 1
        return None, why
    hit = None
    try:
        row = conn.execute(
            'SELECT translation FROM %s WHERE key = ? LIMIT 1' % TABLE, (key,)).fetchone()
        if row and row[0]:
            hit = row[0]
            # 命中计数是**观察数据**，不是业务数据：失败只影响统计，不许影响译文。
            try:
                conn.execute(
                    'UPDATE %s SET hits = hits + 1, last_hit_at = ? WHERE key = ?' % TABLE,
                    (_now(), key))
                conn.commit()
            except opendb.Error:
                pass
    except opendb.Error:
        _STATS['lookup_failed'] += 1
        return None, 'db-broken'
    finally:
        conn.close()
    if hit:
        _STATS['hit'] += 1
        return hit, 'hit'
    _STATS['miss'] += 1
    return None, 'miss'


def remember(text, translation, source, model=None, glossary_term=None, path=None):
    """写回一条。返回 `(written, reason)`。

    `written=True` 才是真写进去了；`False` 的 reason 说清为什么：
        'empty' / 'too-long' / 'no-translation' / 'runaway'（译文像复读，**不入库**）/
        'db-off' / 'db-missing' / 'db-broken' / 'exists'（已有行，**按纪律不覆盖**）

    ⚠️ 只有 `source='ai_qwen'` 的调用点是**对**的（模块头纪律 1）。
    **复读保护例外地放在本函数里**（V11.95）：它是唯一写入口，判在这里才不会漏；
    其余判断（模板/词条直查是否该赢、降级该不该写）仍留在调用点 ——
    那些需要调用点的上下文，本函数看不到。守卫仍可造「语义错但长度正常」的数据。
    """
    key = normalize_key(text)
    zh = normalize_key(translation) if isinstance(translation, str) else ''
    if not key:
        _STATS['skipped_empty'] += 1
        return False, 'empty'
    if len(key) > MAX_KEY_CHARS:
        _STATS['skipped_long'] += 1
        return False, 'too-long'
    if not zh:
        return False, 'no-translation'
    # V11.95：复读的译文**不许进库**。TM 的「已有行不覆盖」会把一次事故变成永久事故
    # （2026-10-22 biology 实测）。拦在这里而不是调用点，是因为 remember() 是唯一写入口。
    if looks_runaway(zh, key):
        _STATS['skipped_runaway'] += 1
        return False, 'runaway'
    conn, why = _connect(path, create=False)
    if conn is None:
        _STATS['write_failed'] += 1
        return False, why
    try:
        conn.execute(SCHEMA)
        cur = conn.execute(
            'INSERT INTO %s (key, translation, source, model, glossary, created_at, hits) '
            'VALUES (?, ?, ?, ?, ?, ?, 0) ON CONFLICT(key) DO NOTHING' % TABLE,
            (key, zh, source, model, glossary_term, _now()))
        conn.commit()
        if cur.rowcount == 0:
            _STATS['duplicate'] += 1
            return False, 'exists'
        _STATS['written'] += 1
        return True, ''
    except opendb.Error as e:
        _STATS['write_failed'] += 1
        _STATS['last_write_error'] = '%s: %s' % (type(e).__name__, e)
        return False, 'db-broken'
    finally:
        conn.close()


def stats(path=None):
    """库里的实际内容 + 本次进程的计数器（`/api/translate/memory` 与守卫用）。

    两个数必须分开：`rows` 是**库里**的（跨重启累加），`runtime` 是**这次进程**的。
    混成一个数就会得出「关了 TM 之后还有命中」这种自相矛盾的结论（铁律 16）。
    """
    out = {'available': False, 'path': path or db_path(), 'reason': '', 'rows': 0,
           'hits': 0, 'never_hit': 0, 'glossary_rows': 0, 'models': [],
           'oldest': None, 'newest': None}
    conn, why = _connect(path)
    if conn is None:
        out['reason'] = why
        out['runtime'] = dict(_STATS)
        return out
    try:
        out['rows'] = conn.execute(
            'SELECT COUNT(*) FROM %s' % TABLE).fetchone()[0]
        out['hits'] = conn.execute(
            'SELECT COALESCE(SUM(hits), 0) FROM %s' % TABLE).fetchone()[0]
        out['never_hit'] = conn.execute(
            'SELECT COUNT(*) FROM %s WHERE hits = 0' % TABLE).fetchone()[0]
        out['glossary_rows'] = conn.execute(
            'SELECT COUNT(*) FROM %s WHERE glossary IS NOT NULL' % TABLE).fetchone()[0]
        out['models'] = [r[0] for r in conn.execute(
            'SELECT model, COUNT(*) FROM %s GROUP BY model ORDER BY 2 DESC' % TABLE)]
        row = conn.execute(
            'SELECT MIN(created_at), MAX(created_at) FROM %s' % TABLE).fetchone()
        out['oldest'], out['newest'] = row[0], row[1]
        out['available'] = True
    except opendb.Error:
        out['reason'] = 'db-broken'
    finally:
        conn.close()
    out['runtime'] = dict(_STATS)
    return out


def _now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


if __name__ == '__main__':
    # 自检：临时库里走一遍「查不到 → 写 → 查到 → 不覆盖 → 计数」
    import tempfile
    tmp = os.path.join(tempfile.mkdtemp(prefix='tm_selfcheck_'), 'tm.db')
    ok_all = True

    def chk(cond, msg):
        global ok_all
        print(('  ✓ ' if cond else '  ✗ ') + msg)
        ok_all = ok_all and cond

    print('库：%s' % tmp)
    chk(ensure_schema(tmp)[0], '建表')
    chk(is_ready(tmp), 'is_ready 认表')
    chk(lookup('plural of pie', tmp) == (None, 'miss'), '空库是 miss，不是报错')
    chk(remember('plural of pie', 'pie 的复数', 'ai_qwen', model='qwen2.5', path=tmp)[0], '写一条')
    chk(lookup('  plural   of pie ', tmp) == ('pie 的复数', 'hit'), '空白归一后能命中')
    chk(remember('plural of pie', '错误的第二版', 'ai_qwen', path=tmp) == (False, 'exists'),
        '已有行不覆盖')
    chk(lookup('plural of pie', tmp)[0] == 'pie 的复数', '第一版仍是权威')
    chk(remember('x', '', 'ai_qwen', path=tmp) == (False, 'no-translation'), '空译文不写')
    chk(lookup('a' * (MAX_KEY_CHARS + 1), tmp)[1] == 'too-long', '超长不查')
    s = stats(tmp)
    chk(s['rows'] == 1 and s['hits'] == 2, '统计：1 行、命中 2 次（%r）' % s)
    print('自检：%s' % ('全过' if ok_all else '有失败'))
    raise SystemExit(0 if ok_all else 1)
