# -*- coding: utf-8 -*-
"""词库加密层的守卫：密钥不进仓库、判据不靠配置、连接只走一个入口。

为什么要有它：V11.83 把词库做成可选加密（SQLCipher），而这是**唯一**一个
「错了也不会立刻响」的改动 —— 加密词库打不开时，业务层拿到的是
`file is not a database`，被 `except` 一吞，界面就成了「这个词没有词源数据」。
所以这里逐条钉住判据与出口：

  §1 密钥不进仓库          —— 进了就等于没加密
  §2 判据（看文件头）      —— 四种形态 + 一个已知歧义
  §3 打开行为              —— 明文/密文/无密钥/错密钥/只读/非 ASCII 路径/Row
  §4 收口                  —— 除 opendb.py 外不许再出现裸连接与裸 except
  §5 对外只报来源          —— /api/sysinfo 有 db 段，但绝不含密钥

跑法：./venv_rag/Scripts/python.exe tests/check_dbkey.py
"""
from __future__ import print_function

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

import opendb                                        # noqa: E402
import dbkey                                         # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0
FAILED = []

TEST_KEY = 'ab' * 32                                 # 64 位十六进制 = 32 字节，**只用于夹具**
TEST_KEY2 = 'cd' * 32

PLAIN_HEADER = b'SQLite format 3\x00'
SKIP_DIRS = {'venv_rag', 'data', 'logs', 'archive', '.git', '__pycache__',
             '_out', '.codebuddy', 'node_modules', 'vendor'}

# 64 位十六进制串的误报清单：**逐个核对过，确认不是密钥**。
#   tests/_falsify_v1180.py —— 里面是 `vendor/MANIFEST.json` 的 sha256（改一个字符
#   做假绿检验用），与 `MANIFEST.json` 里的值逐字节相同，不是任何密钥。
# 其余任何文件出现 64 位 hex 一律判红 —— 包括 tests/ 自己。
HEX_ALLOWLIST = {'tests/_falsify_v1180.py'}


def sec(title):
    print('\n' + '=' * 74)
    print(title)
    print('=' * 74)


def ok(cond, label):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ✓ %s' % label)
    else:
        FAIL += 1
        FAILED.append(label)
        print('  ✗ %s' % label)
    return bool(cond)


def skip(label):
    global SKIP
    SKIP += 1
    print('  - %s（跳过）' % label)


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding='utf-8', errors='replace', newline='') as fh:
        return fh.read()


def walk_files(exts):
    """→ 会说「这个文件会不会进版本库」的文件清单。

    不能直接 os.walk：真正的密钥就摆在 `build/private/dbkey.hex`（正确被 .gitignore
    挡住），按目录扫会把它判成「密钥进了仓库」—— 那等于**逼着人不要在本机留密钥**。

    口径：`git ls-files -co --exclude-standard` = 已跟踪 + 未跟踪但**没被忽略**。
      · 被 .gitignore 挡住的（dbkey.hex / build/private/ / data/）→ 不扫
      · 新写的、还没 add 的文件 → 照扫（否则开发期漏掉一整个文件）
    没有 git 时退回 os.walk（少一点精度，但不至于不工作）。
    """
    try:
        r = subprocess.run(['git', '-C', ROOT, 'ls-files', '-co', '--exclude-standard', '-z'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120)
        raw = (r.stdout or b'').decode('utf-8', 'replace')
        names = [x for x in raw.split('\0') if x]
    except Exception:                               # noqa: BLE001
        names = None
    if names is None:
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                if name.endswith(exts):
                    yield os.path.join(dirpath, name)
        return
    for rel in names:
        if not rel.endswith(exts):
            continue
        # 按**路径段**跳过（不是只看第一段）：vendor/ 里的 MANIFEST.json 记着
        # 第三方包自己的 sha256，那是哈希不是密钥。
        parts = rel.split('/')[:-1]
        if any(seg in SKIP_DIRS for seg in parts):
            continue
        yield os.path.join(ROOT, rel.replace('/', os.sep))


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------
def make_plain(path):
    import sqlite3
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.execute('CREATE TABLE words (id INTEGER PRIMARY KEY, word TEXT)')
    con.executemany('INSERT INTO words (word) VALUES (?)',
                    [('run',), ('bank',), ('\u4e2d\u6587',)])
    con.commit()
    con.close()
    return path


def make_encrypted(plain_path, enc_path, key_hex):
    """用官方 sqlcipher_export 路径导出密文库（和构建时同一个做法）。"""
    import sqlcipher3.dbapi2 as sc
    con = sc.connect(enc_path)
    try:
        con.execute('PRAGMA key = %s' % opendb.raw_key_expr(key_hex))
        con.execute("ATTACH DATABASE ? AS plain KEY ''", (plain_path,))
        con.execute("SELECT sqlcipher_export('main', 'plain')")
        con.execute('DETACH DATABASE plain')
    finally:
        con.close()
    return enc_path


# ---------------------------------------------------------------------------
def s1_key_not_in_repo(tmp):
    sec('§1  密钥不进仓库')
    hits = []
    pat = re.compile(r'\b[0-9a-fA-F]{64}\b')
    for p in walk_files(('.py', '.js', '.json', '.txt', '.md', '.iss', '.spec',
                         '.hex', '.ini', '.cfg', '.yaml', '.yml')):
        rel = os.path.relpath(p, ROOT).replace('\\', '/')
        try:
            with io.open(p, encoding='utf-8', errors='replace') as fh:
                text = fh.read()
        except OSError:
            continue
        if rel in HEX_ALLOWLIST:
            continue
        for m in pat.finditer(text):
            line = text[:m.start()].count('\n') + 1
            hits.append('%s:%d' % (rel, line))
    ok(not hits, '§1.1 全仓 0 处 64 位十六进制串（命中 %d：%s）'
       % (len(hits), hits[:3] if hits else '无'))

    src = read('web_service/dbkey.py')
    ok('KEY_HEX_LEN = 64' in src, '§1.2 dbkey.py 里只有长度常量，没有密钥字面量')
    ok(not re.search(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])", src),
       '§1.3 dbkey.py 本体没有 64 位十六进制字面量')

    gi = read('.gitignore')
    ok(re.search(r'^dbkey\.hex\s*$', gi, re.M) is not None,
       '§1.4 .gitignore 挡住 dbkey.hex（放仓库根也不会被提交）')
    ok(re.search(r'^build/private/\s*$', gi, re.M) is not None,
       '§1.5 .gitignore 挡住 build/private/（构建机上的密钥目录）')

    # 反向：把密钥写进一个被扫描的文件，§1.1 必须红。
    # （这条是假绿检验的常驻版：扫描器自己也要有反证。）
    probe = os.path.join(tmp, 'leak.py')
    with io.open(probe, 'w', encoding='utf-8') as fh:
        fh.write("KEY = '%s'\n" % TEST_KEY)
    found = bool(pat.search(io.open(probe, encoding='utf-8').read()))
    ok(found, '§1.6 反证：写一份 64 位 hex 到文件，扫描器确实能抓到')


def s2_file_kind(tmp):
    sec('§2  判据：只看文件头 16 字节')
    plain = make_plain(os.path.join(tmp, 'p.db'))
    enc = make_encrypted(plain, os.path.join(tmp, 'e.db'), TEST_KEY)

    ok(opendb.file_kind(plain) == 'plain', '§2.1 明文库 → plain')
    ok(opendb.file_kind(enc) == 'encrypted', '§2.2 密文库 → encrypted')
    ok(opendb.file_kind(os.path.join(tmp, 'nope.db')) == 'missing',
       '§2.3 不存在的路径 → missing')
    empty = os.path.join(tmp, 'empty.db')
    io.open(empty, 'wb').close()
    ok(opendb.file_kind(empty) == 'empty', '§2.4 0 字节 → empty')

    junk = os.path.join(tmp, 'junk.db')
    with io.open(junk, 'wb') as fh:
        fh.write(b'\x01\x02\x03' * 100)
    ok(opendb.file_kind(junk) == 'encrypted',
       '§2.5 随机字节 → 按 encrypted 处理（**已知歧义**：坏文件与密文库的头都是随机的，'
       '只能靠报错文案区分「缺密钥」与「文件损坏」）')

    ok(open(enc, 'rb').read(16) != PLAIN_HEADER,
       '§2.6 密文库的头不是 SQLite 魔数（SQLCipher 用 salt/IV 顶掉了它）')


def s3_open(tmp):
    sec('§3  打开行为')
    plain = make_plain(os.path.join(tmp, 'p2.db'))
    enc = make_encrypted(plain, os.path.join(tmp, 'e2.db'), TEST_KEY)

    con = opendb.connect_ro(plain)
    ok(con.execute('SELECT COUNT(*) FROM words').fetchone()[0] == 3,
       '§3.1 明文库可直接读')
    con.close()

    old = os.environ.pop(dbkey.ENV_KEY, None)
    try:
        try:
            opendb.connect_ro(enc)
            raised = None
        except Exception as e:                      # noqa: BLE001
            raised = e
        ok(isinstance(raised, opendb.KeyMissing),
           '§3.2 密文库 + 无密钥 → KeyMissing（不是 OperationalError）')
        msg = str(raised or '')
        ok('dbkey.hex' in msg, '§3.3 报错里写明要放 dbkey.hex')
        ok('SQLite' in msg, '§3.4 报错里点明「头不是 SQLite 魔数」的两种可能')

        os.environ[dbkey.ENV_KEY] = TEST_KEY
        con = opendb.connect_ro(enc)
        rows = con.execute('SELECT word FROM words ORDER BY id').fetchall()
        con.close()
        ok([r[0] for r in rows] == ['run', 'bank', '\u4e2d\u6587'],
           '§3.5 密文库 + 正确密钥 → 内容与明文逐行一致')

        os.environ[dbkey.ENV_KEY] = TEST_KEY2
        try:
            opendb.connect_ro(enc)
            wrong = None
        except Exception as e:                      # noqa: BLE001
            wrong = e
        ok(isinstance(wrong, opendb.DatabaseError),
           '§3.6 密文库 + 错密钥 → DatabaseError（%s）'
           % (type(wrong).__name__ if wrong else '竟然打开了'))

        os.environ[dbkey.ENV_KEY] = TEST_KEY
        # 只读：写必抛
        for label, path in (('明文', plain), ('密文', enc)):
            con = opendb.connect_ro(path)
            wrote = True
            try:
                con.execute("INSERT INTO words (word) VALUES ('x')")
            except opendb.OperationalError:
                wrote = False
            finally:
                con.close()
            ok(wrote is False, '§3.7 %s只读连接写入必抛错' % label)

        # Row 工厂：sqlite3.Row 只认 sqlite3.Cursor，密文连接必须换 sqlcipher 的
        # 这处**必须**接住异常：Row 选错的后果是 `fetchall()` 抛 TypeError
        # （`Row() argument 1 must be sqlite3.Cursor`）。不接的话守卫直接崩，
        # 崩和红在退出码上一样，但崩溃的日志里没有「哪条断言没过」。
        try:
            con = opendb.connect_ro(enc, row=True)
            r = con.execute('SELECT word FROM words ORDER BY id LIMIT 1').fetchone()
            mod = type(r).__module__
            word = r['word']
            con.close()
        except Exception as e:                      # noqa: BLE001
            mod = 'error'
            word = '%s: %s' % (type(e).__name__, e)
        ok(mod.startswith('sqlcipher3'), '§3.8 密文连接的 Row 来自 sqlcipher3（%s）' % mod)
        ok(word == 'run', '§3.9 按列名取值可用（%s）' % str(word)[:60])
        con = opendb.connect_ro(plain, row=True)
        r = con.execute('SELECT word FROM words ORDER BY id LIMIT 1').fetchone()
        ok(type(r).__module__.startswith('sqlite3'),
           '§3.10 明文连接的 Row 来自 sqlite3（%s）' % type(r).__module__)
        con.close()

        # 非 ASCII / 含空格路径
        weird = os.path.join(tmp, '\u4e2d\u6587 \u76ee\u5f55', 'e 3.db')
        os.makedirs(os.path.dirname(weird), exist_ok=True)
        make_encrypted(plain, weird, TEST_KEY)
        con = opendb.connect_ro(weird)
        ok(con.execute('SELECT COUNT(*) FROM words').fetchone()[0] == 3,
           '§3.11 路径含中文与空格也能打开（URI 百分号编码）')
        con.close()

        # 缓存：换环境变量必须立刻生效（不能等重启）
        os.environ[dbkey.ENV_KEY] = TEST_KEY2
        ok(dbkey.describe()['present'] is True and dbkey.load()[0] == TEST_KEY2,
           '§3.12 换环境变量后 load() 立刻返回新值（缓存按值失效）')

        # 密钥写法：只收 64 位十六进制（raw key）。口令模式每次 connect 重跑 25.6 万次
        # 迭代（实测 +240 ms/请求），在这个「每请求一个连接」的结构里不可用 —— 所以
        # 长度不对必须**当场拒绝**，不能默默当口令用。
        ok(dbkey._clean('abc')[0] is None, '§3.14 长度不对的密钥被拒')
        ok(dbkey._clean('zz' * 32)[0] is None, '§3.15 非十六进制被拒')
        spaced = '0x' + ':'.join(TEST_KEY[i:i + 8] for i in range(0, 64, 8))
        ok(dbkey._clean(spaced)[0] == TEST_KEY,
           '§3.16 0x 前缀 + 冒号分组会被归一（从密钥工具里复制出来的形状）')

        import db_guard
        os.environ.pop(dbkey.ENV_KEY, None)
        dbkey.load()
        r, d = db_guard.validate(enc)
        ok(r is False and 'dbkey.hex' in d,
           '§3.17 db_guard.validate 对「密文 + 无密钥」给出可执行的修法（%s）'
           % d.splitlines()[0][:40])
        ok('words' not in d, '§3.18 它没有被误报成「缺少 words 表」')

        os.environ[dbkey.ENV_KEY] = TEST_KEY
        ok(dbkey._raw_key_expr(TEST_KEY) == opendb.raw_key_expr(TEST_KEY)
           and dbkey._raw_key_expr(TEST_KEY).startswith('"x\''),
           '§3.13 两处 raw key 表达式逐字节一致（dbkey 与 opendb 各有一份，防改一处）')
    finally:
        os.environ.pop(dbkey.ENV_KEY, None)
        if old is not None:
            os.environ[dbkey.ENV_KEY] = old
        dbkey.load()                               # 让缓存回到「没有密钥」的状态


def s4_single_door():
    sec('§4  收口：只允许 opendb 建连接')
    bad_connect = []
    bad_except = []
    bad_import = []
    for p in sorted(os.listdir(os.path.join(ROOT, 'web_service'))):
        if not p.endswith('.py') or p in ('opendb.py',):
            continue
        text = read(os.path.join('web_service', p))
        # 只看代码行：注释与 docstring 里出现 sqlite3.connect 是合法的（讲解用）
        code = strip_strings_and_comments(text)
        for i, line in enumerate(code.splitlines(), 1):
            if 'sqlite3.connect(' in line:
                bad_connect.append('%s:%d' % (p, i))
            if 'except sqlite3.' in line:
                bad_except.append('%s:%d' % (p, i))
            if 'from opendb import' in line:
                bad_import.append('%s:%d' % (p, i))
    ok(not bad_connect, '§4.1 web_service 里没有裸 sqlite3.connect（%s）'
       % (bad_connect[:3] or '无'))
    ok(not bad_except, '§4.2 捕获一律用 opendb.XxxError（元组，两个驱动都接得住）：%s'
       % (bad_except[:3] or '无'))
    ok(not bad_import, '§4.3 没有 `from opendb import Error`（元组会被拷走，之后不再更新）：%s'
       % (bad_import[:3] or '无'))

    ok('row=True' in read('web_service/db_guard.py'),
       '§4.4 db_guard.connect_ro 走 opendb 的 Row 选择（不是写死 sqlite3.Row）')
    ok('sqlite3.Row' not in strip_strings_and_comments(read('web_service/db_guard.py')),
       '§4.5 db_guard 本体里不再出现 sqlite3.Row')


def s5_sysinfo():
    sec('§5  /api/sysinfo 报形态、不报密钥')
    import web_api
    # 守卫自己起的时候没有 --db，`DB_PATH` 是 None —— 那样 `db.kind` 压根不存在，
    # 这条断言会「因为没东西可查」而假绿。指一个夹具进去。
    tmp = tempfile.mkdtemp(prefix='etym_dbkey_sysinfo_')
    try:
        web_api.DB_PATH = make_plain(os.path.join(tmp, 'sysinfo.db'))
        with web_api.app.test_client() as cli:
            payload = (cli.get('/api/sysinfo').get_json() or {})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    db = payload.get('db') or {}
    ok(db.get('kind') == 'plain', '§5.1 有 db.kind（%r）' % db.get('kind'))
    ok('key' in db and 'present' in db['key'],
       '§5.2 有 db.key.present（%r）' % (db.get('key') or {}).get('present'))
    blob = repr(payload)
    ok(re.search(r'[0-9a-fA-F]{64}', blob) is None,
       '§5.3 响应里没有任何 64 位十六进制串（密钥不会上网）')


def strip_strings_and_comments(text):
    """剥掉注释与字符串字面量（含跨行的三引号 docstring）—— 只留**代码**，行号不变。

    为什么要剥：「讲解用的注释里写着 sqlite3.connect(...)」是合法的，本项目已经栽过
    8 次「守卫读到自己写的说明」。为什么要**保住行号**：整篇扫一遍会把注释里的换行
    一起吃掉，行号整体错位 —— 第一版就报了个 `web_api.py:948`（那一行其实是注释，
    真正的命中在 1147）。行号错位比漏报更坏：照着它去改，改的是无辜的代码。
    """
    out = []
    in_tri = None                      # 跨行三引号的状态
    for line in text.splitlines():
        buf = []
        i = 0
        while i < len(line):
            if in_tri:
                j = line.find(in_tri, i)
                if j < 0:
                    i = len(line)
                else:
                    i = j + 3
                    in_tri = None
                continue
            if line.startswith('"""', i) or line.startswith("\'\'\'", i):
                in_tri = line[i:i + 3]
                i += 3
                continue
            ch = line[i]
            if ch in ('"', "\'"):
                k = i + 1
                while k < len(line):
                    if line[k] == '\\':
                        k += 2
                        continue
                    if line[k] == ch:
                        k += 1
                        break
                    k += 1
                i = k
                continue
            if ch == '#':
                break
            buf.append(ch)
            i += 1
        out.append(''.join(buf))
    return '\n'.join(out)


sys.path.insert(0, os.path.join(ROOT, 'tests'))
import _needs  # noqa: E402  本机跑不了的统一声明（V11.132）


def main():
    why = _needs.module('sqlcipher3', 'sqlcipher3（加密词库）')
    if why:
        print('[SKIP] ' + why)
        return 2
    tmp = tempfile.mkdtemp(prefix='etym_dbkey_')
    try:
        s1_key_not_in_repo(tmp)
        s2_file_kind(tmp)
        s3_open(tmp)
        s4_single_door()
        s5_sysinfo()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n' + '=' * 74)
    print('PASS %d  FAIL %d  SKIP %d' % (PASS, FAIL, SKIP))
    print('=' * 74)
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
