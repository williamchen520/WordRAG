# -*- coding: utf-8 -*-
"""把明文词库导出成加密副本（构建期一次性，**不改 data/ 里的源文件**）。

做法是 SQLCipher 官方路径：

    ATTACH DATABASE '<明文>' AS plain KEY '';      -- 空 key = 明文模式（仅 ATTACH 支持）
    SELECT sqlcipher_export('main', 'plain');      -- main 是已 keyed 的密文库
    DETACH DATABASE plain;

为什么不用「先打开明文再 rekey」：SQLCipher 4 拒绝空口令（
"PRAGMA key requires a key of one or more characters"），官方指的就是这条路。

用法：
    ./venv_rag/Scripts/python.exe build/windows/encrypt_data.py --genkey
    ./venv_rag/Scripts/python.exe build/windows/encrypt_data.py --out build/windows/_data_enc
    ./venv_rag/Scripts/python.exe build/windows/encrypt_data.py --only collocations oewn

密钥：默认读 `build/private/dbkey.hex`（**已被 .gitignore 挡住**），没有就报错；
`--genkey` 才生成一把新的。**这把 key 丢了这个包就再也读不了自己的词库** ——
生成之后先抄到密码管理器/离线介质，再继续下一步。
"""
from __future__ import print_function

import argparse
import io
import os
import secrets
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

import opendb                                        # noqa: E402
import dbkey                                         # noqa: E402

DEFAULT_KEY_FILE = os.path.join(ROOT, 'build', 'private', 'dbkey.hex')

# 交付给用户的只读词库：主库 + 八个小库。
# **不含** vocab_user.db / translation_tm.db —— 那是用户自己写的数据，
# 加密它们只会让「用户想看一眼自己的单词本」变成一件难事。
READONLY_DBS = [
    ('unified_db/vocabulary.db', 'vocabulary.db'),
    ('cmudict.db', 'cmudict.db'),
    ('collocations.db', 'collocations.db'),
    ('degree_scale.db', 'degree_scale.db'),
    ('ecdict.db', 'ecdict.db'),
    ('oewn.db', 'oewn.db'),
    ('polarity.db', 'polarity.db'),
    ('word_family.db', 'word_family.db'),
    ('wordfreq.db', 'wordfreq.db'),
]


def genkey(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        print('密钥文件已存在，不覆盖：%s' % path)
        return False
    key = secrets.token_hex(32)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(key + '\n')
    print('已生成密钥：%s（64 位十六进制）' % path)
    print('!! 立刻备份它。丢了它 = 打不出能读老用户词库的更新包。')
    return True


def load_key(path):
    if not os.path.isfile(path):
        raise SystemExit('找不到密钥文件：%s\n先跑 --genkey 生成一把，或 --key-file 指一个。'
                         % path)
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        raw = fh.read()
    hex_key, err = dbkey._clean(raw)
    if not hex_key:
        raise SystemExit('密钥文件格式不对（%s）：%s' % (path, err))
    return hex_key


def encrypt_one(src, dst, keyexpr):
    import sqlcipher3.dbapi2 as sc
    tmp = dst + '.tmp'
    for p in (tmp,):
        if os.path.exists(p):
            os.remove(p)
    t0 = time.time()
    con = sc.connect(tmp)
    try:
        con.execute('PRAGMA key = %s' % keyexpr)
        con.execute("ATTACH DATABASE ? AS plain KEY ''", (src,))
        con.execute("SELECT sqlcipher_export('main', 'plain')")
        con.execute('DETACH DATABASE plain')
    finally:
        con.close()
    os.replace(tmp, dst)                            # 原子替换：中途失败不留下半个库
    nb, ne = os.path.getsize(src), os.path.getsize(dst)
    return time.time() - t0, nb, ne


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'build', 'windows', '_data_enc'))
    ap.add_argument('--key-file', default=DEFAULT_KEY_FILE)
    ap.add_argument('--genkey', action='store_true')
    ap.add_argument('--only', nargs='*', default=None,
                    help='只处理这些文件名（不含路径），如 collocations.db')
    ap.add_argument('--skip-big', action='store_true', help='跳过 4.5 GB 主库（调试用）')
    args = ap.parse_args(argv)

    if args.genkey:
        genkey(args.key_file)

    hex_key = load_key(args.key_file)
    keyexpr = opendb.raw_key_expr(hex_key)
    os.makedirs(args.out, exist_ok=True)

    todo = []
    for rel, name in READONLY_DBS:
        src = os.path.join(ROOT, 'data', rel)
        if args.only and name not in args.only:
            continue
        if args.skip_big and rel.endswith('vocabulary.db'):
            continue
        if not os.path.isfile(src):
            print('跳过（缺文件）：%s' % src)
            continue
        todo.append((name, src))

    print('待加密 %d 个库 → %s' % (len(todo), args.out))
    total_n, total_e, total_t = 0, 0, 0.0
    for name, src in todo:
        dst = os.path.join(args.out, name)
        sec, nb, ne = encrypt_one(src, dst, keyexpr)
        total_n += nb
        total_e += ne
        total_t += sec
        print('  %-18s %8.1f MB → %8.1f MB  %6.1f s  %5.1f MB/s'
              % (name, nb / 1048576.0, ne / 1048576.0, sec, nb / 1048576.0 / max(sec, 1e-6)))

    # 自检：产物必须**读得回来**，而且不是明文
    bad = []
    for name, src in todo:
        dst = os.path.join(args.out, name)
        if opendb.file_kind(dst) != 'encrypted':
            bad.append('%s（头不是密文）' % name)
            continue
        os.environ[dbkey.ENV_KEY] = hex_key
        try:
            con = opendb.connect_ro(dst)
            con.execute('SELECT count(*) FROM sqlite_master').fetchone()
            con.close()
        except Exception as e:                      # noqa: BLE001
            bad.append('%s（打不开：%s）' % (name, e))
        finally:
            os.environ.pop(dbkey.ENV_KEY, None)

    print('')
    print('合计 %.1f MB → %.1f MB，用时 %.1f s（%.1f MB/s）'
          % (total_n / 1048576.0, total_e / 1048576.0, total_t,
             total_n / 1048576.0 / max(total_t, 1e-6)))
    if bad:
        print('!! 自检失败：%s' % '；'.join(bad))
        return 1
    print('自检通过：%d 个产物都是密文，且都能用这把 key 读回来。' % len(todo))
    return 0


if __name__ == '__main__':
    sys.exit(main())
