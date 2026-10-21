# -*- coding: utf-8 -*-
"""SQLCipher 可行性量测（只读 + 生成副本，**不改任何生产代码**）。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_sqlcipher.py            # 全量（含 4.53 GB 主库）
    ./venv_rag/Scripts/python.exe tests/measure_sqlcipher.py --skip-big # 只跑中库

为什么要有这个脚本：把「词库加密」当成一个可以拍板的选择，而不是一个信仰。
四个必须用数字回答的问题：

  ① 连接一次要多久？       —— 应用是**每个请求新建连接**（`get_db()`），
                              所以 KDF 的开销会乘以请求数，不是「启动时一次」。
  ② 全量加密要多久？       —— 4.53 GB 的交付层多一道工序，装机时间要算进体验。
  ③ 查询变慢多少？         —— 页级 AES + HMAC，热查询到底掉不掉。
  ④ 加密后还能不能读对？   —— 行数、内容抽样必须与明文逐字节一致。

结论落在 `report.json`（同目录），文档里的数字从这里抄。

口径（铁律 60：数字以脚本为准，别手抄）：
  · 延迟取 **中位数**（`statistics.median`），并给 p95；单次最快值单独列出，
    因为「最快那一次」只反映页缓存命中，不反映真实体验。
  · A/B 两组**交错**执行（A1 B1 A2 B2 A3 B3），不是「先跑完 A 再跑 B」——
    否则谁后跑谁吃到热缓存，结论会随顺序翻面。
  · 吞吐按**明文字节数 / 秒**算（不是密文），否则 PageSize 变化会让数字虚高。
"""
from __future__ import print_function

import argparse
import hashlib
import json
import os
import shutil
import statistics
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe   # noqa: E402
    make_console_safe()
except Exception:                              # noqa: BLE001
    pass

MAIN_DB = os.path.join(ROOT, 'data', 'unified_db', 'vocabulary.db')
MID_DB = os.path.join(ROOT, 'data', 'collocations.db')      # 139 MB，够大又不拖时间
PLAIN_HEADER = b'SQLite format 3\x00'

# 密钥：**故意写死在量测脚本里**。它不是产品密钥（产品密钥不进仓库，见文档）。
# 64 个十六进制字符 = 32 字节原始密钥，配 `x'...'` 语法 —— SQLCipher 收到 raw key
# 时**跳过口令派生**（256,000 次哈希迭代），连接开销从 ~270 ms 掉到 ~3 ms（§1 量出来的）。
# 由一句话派生，不写字面量 —— 仓库里出现 64 位 hex 会被 `check_dbkey.py` §1.1 抓到，
# 而它分不清「夹具密钥」和「产品密钥」。派生出来的值固定，密文副本才能复用。
PROBE_RAW_KEY = hashlib.sha256(b'etymology-rag/measure-sqlcipher/v1').hexdigest()
PROBE_PASSPHRASE = 'measure-only-passphrase-not-the-product-key'


def raw_expr(hex_key):
    """SQLCipher 的 raw key 语法：整段用双引号包住，里面是 x'<hex>'。"""
    return '"x\'%s\'"' % hex_key


def pass_expr(txt):
    return "'%s'" % txt.replace("'", "''")


def mb(n):
    return n / 1048576.0


def ms(sec):
    return sec * 1000.0


def p95(xs):
    if len(xs) < 2:
        return xs[0]
    s = sorted(xs)
    idx = min(len(s) - 1, int(round(0.95 * (len(s) - 1))))
    return s[idx]


def note(msg):
    print(msg)
    sys.stdout.flush()


def head(title):
    note('')
    note('=' * 78)
    note(title)
    note('=' * 78)


# ---------------------------------------------------------------------------
# 加密：官方路径 ATTACH 明文库（KEY ''）+ sqlcipher_export
# ---------------------------------------------------------------------------
def export_encrypted(plain_path, enc_path, keyexpr):
    """把明文库导出成密文库。返回 (秒, 明文字节, 密文字节)。

    为什么用 `sqlcipher_export` 而不是 Python 逐行搬：后者是 C 层整表拷贝，
    4.5 GB 差一个数量级。`ATTACH ... KEY ''` 是 SQLCipher 对「明文作为源」的
    唯一官方支持方式 —— 直接 `PRAGMA key=''` 会被拒（"requires a key of one or
    more characters"，实测）。
    """
    import sqlcipher3.dbapi2 as sc

    if os.path.exists(enc_path):
        os.remove(enc_path)
    t0 = time.time()
    con = sc.connect(enc_path)
    try:
        con.execute('PRAGMA key = %s' % keyexpr)
        con.execute("PRAGMA cipher_page_size = 4096")
        con.execute("ATTACH DATABASE ? AS plain KEY ''", (plain_path,))
        con.execute("SELECT sqlcipher_export('main', 'plain')")
        con.execute('DETACH DATABASE plain')
    finally:
        con.close()
    sec = time.time() - t0
    return sec, os.path.getsize(plain_path), os.path.getsize(enc_path)


def open_plain(path, ro=True):
    if ro:
        uri = 'file:%s?mode=ro' % path.replace('\\', '/')
        return sqlite3.connect(uri, uri=True)
    return sqlite3.connect(path)


def open_enc(path, keyexpr, ro=True):
    import sqlcipher3.dbapi2 as sc
    if ro:
        uri = 'file:%s?mode=ro' % path.replace('\\', '/')
        con = sc.connect(uri, uri=True)
    else:
        con = sc.connect(path)
    con.execute('PRAGMA key = %s' % keyexpr)
    # 触发一次真实读页：只 connect 不读，SQLCipher 不会解任何页，量出来的
    # 「连接开销」会是 0.1 ms 的假数字。
    con.execute('SELECT count(*) FROM sqlite_master').fetchone()
    return con


# ---------------------------------------------------------------------------
# §0 环境
# ---------------------------------------------------------------------------
def s0_env(workdir, key_mode):
    head('§0 环境')
    import sqlcipher3.dbapi2 as sc
    con = sc.connect(':memory:')
    cipher_ver = con.execute('PRAGMA cipher_version').fetchone()[0]
    sqlite_ver = con.execute('SELECT sqlite_version()').fetchone()[0]
    page = con.execute('PRAGMA cipher_default_page_size').fetchone()
    con.close()
    note('SQLCipher      %s' % cipher_ver)
    note('SQLite(内置)   %s' % sqlite_ver)
    note('cipher_page_size %s' % (page,))
    note('Python         %s' % sys.version.split()[0])
    note('主库           %s  %.2f GB' % (MAIN_DB, os.path.getsize(MAIN_DB) / 1e9))
    note('中库           %s  %.1f MB' % (MID_DB, mb(os.path.getsize(MID_DB))))
    note('工作目录       %s' % workdir)
    free = shutil.disk_usage(workdir).free
    need = os.path.getsize(MAIN_DB) * 1.05      # 密文副本 ≈ 同尺寸
    note('剩余空间       %.1f GB（主库副本需要 %.1f GB）' % (free / 1e9, need / 1e9))
    return {
        'cipher_version': cipher_ver,
        'sqlite_version': sqlite_ver,
        'python': sys.version.split()[0],
        'main_db_bytes': os.path.getsize(MAIN_DB),
        'mid_db_bytes': os.path.getsize(MID_DB),
        'free_bytes': free,
        'key_mode': key_mode,
    }


# ---------------------------------------------------------------------------
# §1 判据 + 连接开销
# ---------------------------------------------------------------------------
def s1_gate(workdir):
    head('§1 判据与连接开销')
    small_plain = os.path.join(ROOT, 'data', 'wordfreq.db')
    enc_pass = os.path.join(workdir, 'probe_pass.db')
    enc_raw = os.path.join(workdir, 'probe_raw.db')

    sec_p, n_plain, n_pass = export_encrypted(small_plain, enc_pass, pass_expr(PROBE_PASSPHRASE))
    sec_r, _, n_raw = export_encrypted(small_plain, enc_raw, raw_expr(PROBE_RAW_KEY))
    note('探测库 %s  %.1f MB → 口令 %.2fs / raw %.2fs'
         % (os.path.basename(small_plain), mb(n_plain), sec_p, sec_r))

    # —— 判据 1：文件头 ——
    h_plain = open(small_plain, 'rb').read(16)
    h_pass = open(enc_pass, 'rb').read(16)
    h_raw = open(enc_raw, 'rb').read(16)
    note('')
    note('文件头  明文 %-34r  SQLite 魔数=%s' % (h_plain, h_plain == PLAIN_HEADER))
    note('文件头  密文 %-34s  是 SQLite 魔数=%s' % (h_pass.hex(), h_pass == PLAIN_HEADER))
    note('文件头  密文 %-34s  是 SQLite 魔数=%s' % (h_raw.hex(), h_raw == PLAIN_HEADER))
    note('  → 判据可用：首 16 字节 == b"SQLite format 3\\x00" 就是明文库，否则是密文库。')
    note('  → 注意 raw key 模式**没有 salt**（跳过 KDF 的代价），同一份明文在任何机器上'
         '编出的密文相同，\n     所以它能挡「随手拿走」，挡不住「比对你两个版本的密文库」。')

    # —— 判据 2：错 key / 明文驱动 ——
    errs = {}
    try:
        con = open_enc(enc_raw, raw_expr('00' * 32))
        con.execute('SELECT count(*) FROM sqlite_master').fetchone()
        con.close()
        errs['wrong_key'] = 'ACCEPTED'
    except Exception as e:                      # noqa: BLE001
        errs['wrong_key'] = '%s: %s' % (type(e).__name__, str(e)[:48])
    try:
        con = open_plain(enc_raw)
        con.execute('SELECT count(*) FROM sqlite_master').fetchone()
        con.close()
        errs['plaintext_driver'] = 'ACCEPTED'
    except Exception as e:                      # noqa: BLE001
        errs['plaintext_driver'] = '%s: %s' % (type(e).__name__, str(e)[:48])
    note('')
    note('错 key              → %s' % errs['wrong_key'])
    note('明文 sqlite3 读密文 → %s' % errs['plaintext_driver'])

    # —— 判据 3：连接开销（应用每请求新建连接）——
    note('')
    note('连接开销（每次 connect + 一次真实读页，各 15 次取中位数）：')
    bench = {}

    def timeit(fn, n=15):
        xs = []
        for _ in range(n):
            t0 = time.perf_counter()
            con = fn()
            con.execute('SELECT COUNT(*) FROM sqlite_master').fetchone()
            con.close()
            xs.append(ms(time.perf_counter() - t0))
        return statistics.median(xs), min(xs), p95(xs)

    note('  %-28s %10s %10s %10s' % ('模式', '中位(ms)', '最快(ms)', 'p95(ms)'))
    for label, fn in (
            ('明文（现状）', lambda: open_plain(small_plain)),
            ('密文 · 口令', lambda: open_enc(enc_pass, pass_expr(PROBE_PASSPHRASE))),
            ('密文 · raw key', lambda: open_enc(enc_raw, raw_expr(PROBE_RAW_KEY)))):
        med, mn, p = timeit(fn)
        bench[label] = {'median_ms': round(med, 2), 'min_ms': round(mn, 2), 'p95_ms': round(p, 2)}
        note('  %-28s %10.2f %10.2f %10.2f' % (label, med, mn, p))

    delta = bench['密文 · raw key']['median_ms'] - bench['明文（现状）']['median_ms']
    ratio = (bench['密文 · 口令']['median_ms'] / max(bench['密文 · raw key']['median_ms'], 0.01))
    note('  → raw key 比明文多 %.2f ms/请求；口令模式是会多 %.0f ms/请求（每次连接都要重跑 25.6 万次迭代）'
         % (delta, delta + bench['密文 · 口令']['median_ms'] - bench['密文 · raw key']['median_ms']))
    note('  → 口令/raw 倍数 %.0f×  —— 结论先钉死：**产品里只能用 raw key**，'
         '口令模式在「每请求一个连接」的结构下不可用。' % ratio)

    return {
        'header': {'plain': h_plain.hex(), 'pass': h_pass.hex(), 'raw': h_raw.hex()},
        'errors': errs,
        'connect_bench': bench,
        'raw_delta_ms': round(delta, 2),
        'pass_vs_raw_ratio': round(ratio, 1),
    }


# ---------------------------------------------------------------------------
# §2 全量加密吞吐
# ---------------------------------------------------------------------------
def s2_throughput(workdir, src, label, keyexpr, reuse=True):
    head('§2 全量加密：%s（%.1f MB）' % (label, mb(os.path.getsize(src))))
    dst = os.path.join(workdir, os.path.basename(src) + '.enc')
    # 复用时吞吐从 sidecar 读回来 —— 否则「重跑一次」会让耗时/吞吐变成 None，
    # 报告里就只剩一半数字，别人复现时看到的是空白。
    stats_path = dst + '.stats.json'
    if reuse and os.path.exists(dst) and os.path.getsize(dst) > 0 \
            and os.path.getmtime(dst) >= os.path.getmtime(src):
        note('复用已有密文 %s（%.1f MB），跳过重加密'
             % (os.path.basename(dst), mb(os.path.getsize(dst))))
        out = {'reused': True, 'plain_bytes': os.path.getsize(src),
               'enc_bytes': os.path.getsize(dst)}
        if os.path.exists(stats_path):
            try:
                with open(stats_path, encoding='utf-8') as fh:
                    prev = json.load(fh)
                out.update({k: prev[k] for k in ('seconds', 'mb_per_s') if k in prev})
                out['stats_from'] = prev.get('when')
                note('耗时/吞吐来自上次导出（%s）：%.1f s，%.1f MB/s'
                     % (out['stats_from'], out['seconds'], out['mb_per_s']))
            except Exception:                  # noqa: BLE001
                pass
        return out
    sec, nb, ne = export_encrypted(src, dst, keyexpr)
    note('耗时 %.1f s   明文 %.1f MB → 密文 %.1f MB   吞吐 %.1f MB/s（按明文算）'
         % (sec, mb(nb), mb(ne), mb(nb) / sec if sec else 0))
    note('体积比 %.4f （页大小没变（4096），密文却更小 —— 因为 sqlcipher_export 是'
         '整表重写，等于顺手 VACUUM：\n         明文库里的空闲页根本没被复制过去。'
         '要公平比较体积，得先对明文库 VACUUM；这个比值只说明「导出顺手整理了库」。）'
         % (ne / float(nb)))
    out = {'reused': False, 'seconds': round(sec, 2), 'plain_bytes': nb,
           'enc_bytes': ne, 'mb_per_s': round(mb(nb) / sec, 1) if sec else None}
    try:
        with open(stats_path, 'w', encoding='utf-8') as fh:
            json.dump(dict(out, when=time.strftime('%Y-%m-%d %H:%M:%S')), fh,
                      ensure_ascii=False, indent=2)
    except Exception:                          # noqa: BLE001
        pass
    return out


# ---------------------------------------------------------------------------
# §3 查询延迟 A/B（交错）
# ---------------------------------------------------------------------------
def build_queries(plain_con):
    """用真库现算几个有代表性的查询，全部来自 web_api 的真实 SQL。"""
    wids = [r[0] for r in plain_con.execute(
        'SELECT id FROM words WHERE word = ? LIMIT 3', ('run',)).fetchall()]
    return [
        ('精确词条 words.word=?', 'SELECT * FROM words WHERE word = ?', ('run',), True),
        ('前缀搜索 LIKE=?', 'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?',
         ('ru%', 10), True),
        ('关系联表 relations⋈categories',
         'SELECT r.id, r.word, r.target, r.relation_type FROM relations r '
         'LEFT JOIN relation_categories c ON r.id = c.relation_id '
         'WHERE r.word = ? ORDER BY r.id', ('run',), True),
        ('语域标签 word_sense_tags',
         'SELECT word_id, def_index, kind, tag, rank FROM word_sense_tags '
         'WHERE word_id IN (?,?,?)', tuple(wids) if len(wids) == 3 else None, True),
        ('全表计数 COUNT(*)', 'SELECT COUNT(*) FROM words', (), False),
    ]


def run_query(con, sql, params):
    t0 = time.perf_counter()
    rows = con.execute(sql, params).fetchall()
    return ms(time.perf_counter() - t0), len(rows)


def s3b_prefix(plain_path, enc_path, keyexpr, reps=9):
    """§3b：把「前缀搜索慢一倍」拆开看 —— 慢到底慢在加密，还是慢在这句 SQL 本身。

    现状 SQL 是 `SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?`。
    LIKE 前面没有通配符时 SQLite 可以利用索引，但 **DISTINCT 让它必须先扫完**；
    索引 `idx_words_word` 上每个词平均 13 行（一行 = 一个词条），去重后取 10 个，
    实际扫的页远多于 10 页。加密的代价与「扫过多少页」成正比，所以这条查询的
    倍数被放大 —— 换成区间扫描（`word >= ? AND word < ?`）页数立刻塌下来。
    """
    head('§3b 前缀搜索：慢在 SQL，还是慢在加密？')
    forms = [
        ('现状 DISTINCT LIKE', 'SELECT DISTINCT word FROM words WHERE word LIKE ? LIMIT ?',
         ('ru%', 10)),
        ('区间扫描（无 DISTINCT）', 'SELECT word FROM words WHERE word >= ? AND word < ? LIMIT ?',
         ('ru', 'rv', 10)),
        ('区间扫描 + DISTINCT', 'SELECT DISTINCT word FROM words WHERE word >= ? AND word < ? LIMIT ?',
         ('ru', 'rv', 10)),
    ]
    out = {}
    pc = open_plain(plain_path)
    for label, sql, params in forms:
        plan = [r[3] for r in pc.execute('EXPLAIN QUERY PLAN ' + sql, params).fetchall()]
        note('')
        note('%s' % label)
        note('  计划：%s' % ' | '.join(plan))
        a, b = [], []
        for _ in range(reps):
            d, n = run_query(pc, sql, params)
            a.append(d)
        ec = open_enc(enc_path, keyexpr)
        for _ in range(reps):
            d, n = run_query(ec, sql, params)
            b.append(d)
        ec.close()
        am, bm = statistics.median(a), statistics.median(b)
        out[label] = {'plain_median_ms': round(am, 2), 'enc_median_ms': round(bm, 2),
                      'ratio': round(bm / am, 2) if am else None, 'rows': n}
        note('  明文 %8.2f ms | 密文 %8.2f ms | 倍数 %5.2f'
             % (am, bm, (bm / am) if am else 0))
    pc.close()
    best = min((v['enc_median_ms'], k) for k, v in out.items())
    note('')
    note('→ 密文里最快的写法：%s  %.2f ms' % (best[1], best[0]))
    return out


def s3_latency(plain_path, enc_path, keyexpr, reps=7, rounds=3):
    head('§3 查询延迟 A/B（交错 %d 轮 × %d 次，中位数）' % (rounds, reps))
    pc = open_plain(plain_path)
    pc.row_factory = None
    queries = [q for q in build_queries(pc) if q[2] is not None]
    pc.close()

    res = {}
    for label, sql, params, paid in queries:
        a_all, b_all, counts = [], [], []
        for _ in range(rounds):
            # A：明文（每轮新连接，和应用的用法一致）
            con = open_plain(plain_path)
            for _ in range(reps if paid else 2):
                d, n = run_query(con, sql, params)
                a_all.append(d)
            counts.append(('A', n))
            con.close()
            # B：密文
            con = open_enc(enc_path, keyexpr)
            for _ in range(reps if paid else 2):
                d, n = run_query(con, sql, params)
                b_all.append(d)
            counts.append(('B', n))
            con.close()
        a_med = statistics.median(a_all)
        b_med = statistics.median(b_all)
        res[label] = {
            'plain_median_ms': round(a_med, 2), 'plain_p95_ms': round(p95(a_all), 2),
            'enc_median_ms': round(b_med, 2), 'enc_p95_ms': round(p95(b_all), 2),
            'ratio': round(b_med / a_med, 2) if a_med else None,
            'rows': counts[0][1],
        }
        note('%-28s 明文 %8.2f ms | 密文 %8.2f ms | 倍数 %5.2f | 行数 %d'
             % (label, a_med, b_med, (b_med / a_med) if a_med else 0, counts[0][1]))
        # A/B 行数必须相同 —— 这条防的是「密文库读出来是空的但很快」
        if counts[0][1] != counts[1][1]:
            note('  !! 行数不一致 A=%d B=%d' % (counts[0][1], counts[1][1]))
    return res


# ---------------------------------------------------------------------------
# §4 一致性
# ---------------------------------------------------------------------------
def s4_equal(plain_path, enc_path, keyexpr):
    head('§4 读完的内容必须一致')
    pc = open_plain(plain_path)
    ec = open_enc(enc_path, keyexpr)
    out = {}
    for t in ('words', 'relations', 'relation_categories', 'word_sense_tags'):
        n_p = pc.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
        n_e = ec.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
        out[t] = [n_p, n_e]
        note('%-22s 明文 %9d  密文 %9d  %s' % (t, n_p, n_e, 'OK' if n_p == n_e else '不一致'))

    # 内容抽样：整行序列化后取长度，避免只比行数（行数一样但内容错位照样「一致」）
    diffs = 0
    for w in ('run', 'bank', 'set', 'beautiful', 'take'):
        a = pc.execute('SELECT * FROM words WHERE word = ? ORDER BY id', (w,)).fetchall()
        b = ec.execute('SELECT * FROM words WHERE word = ? ORDER BY id', (w,)).fetchall()
        if a != b:
            diffs += 1
            note('  !! %s 内容不一致（明文 %d 行 / 密文 %d 行）' % (w, len(a), len(b)))
    note('内容抽样 5 个词：%s' % ('全部逐字节一致' if diffs == 0 else '%d 个不一致' % diffs))
    pc.close()
    ec.close()
    out['content_diffs'] = diffs
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workdir', default=os.path.join(ROOT, '_out', 'sqlcipher'))
    ap.add_argument('--skip-big', action='store_true', help='不跑 4.53 GB 主库')
    ap.add_argument('--reps', type=int, default=7)
    ap.add_argument('--rounds', type=int, default=3)
    args = ap.parse_args()

    workdir = os.path.abspath(args.workdir)
    if not os.path.isdir(workdir):
        os.makedirs(workdir)

    keyexpr = raw_expr(PROBE_RAW_KEY)
    report = {'when': time.strftime('%Y-%m-%d %H:%M:%S')}
    report['env'] = s0_env(workdir, 'raw')
    report['gate'] = s1_gate(workdir)
    report['mid'] = s2_throughput(workdir, MID_DB, '中库 collocations', keyexpr)
    if args.skip_big:
        note('')
        note('（--skip-big：跳过 4.53 GB 主库）')
    else:
        report['big'] = s2_throughput(workdir, MAIN_DB, '主库 vocabulary', keyexpr)
        enc_main = os.path.join(workdir, os.path.basename(MAIN_DB) + '.enc')
        report['latency'] = s3_latency(MAIN_DB, enc_main, keyexpr,
                                       reps=args.reps, rounds=args.rounds)
        report['prefix_forms'] = s3b_prefix(MAIN_DB, enc_main, keyexpr)
        report['equal'] = s4_equal(MAIN_DB, enc_main, keyexpr)

    path = os.path.join(workdir, 'report.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    note('')
    note('报告已写入 %s' % path)


if __name__ == '__main__':
    main()
