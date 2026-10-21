# -*- coding: utf-8 -*-
"""生成 `data/DATA_VERSION.json` —— 「用户装的是哪版词库」的唯一对账凭据。

为什么需要它：程序包和词库包是**两个独立的安装包**，版本号各走各的
（程序 V11.85 / 词库 2026.10）。用户报「词条查不到」时，第一个要问的就是
「你装的是哪版库、库有没有被改过」—— 没有这个文件就只能靠猜。

文件里记 9 个只读库的字节数与 sha256，**不含** `vocab_user.db` /
`translation_tm.db`（那是用户自己写的数据，每个人都不一样，记进来没有意义）。

版本号从 `etymology_rag_data.iss` 的 `#define DataVersion "..."` 读
—— 那里是版本号的**唯一出处**，本脚本不另存一份，免得两边对不上。

用法（仓库根目录）：

    ./venv_rag/Scripts/python.exe build/windows/make_data_version.py
    ./venv_rag/Scripts/python.exe build/windows/make_data_version.py --check
    ./venv_rag/Scripts/python.exe build/windows/make_data_version.py --version 2026.11

`--check` 是**校验**：重算当前 `data/` 里 9 个库的 sha256，和 JSON 里记的比。
词库被替换/改写过就会报出来（退出码 1）。`generated_at` 不参与比较
—— 时间戳每次都不一样，比较它等于比较不出任何东西。

耗时：4.56 GB 约 **96 秒**（本机实测 49 MB/s，瓶颈是磁盘不是 CPU），
所以每读完一个库打一行，不要让人以为卡死了。
"""
from __future__ import print_function

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

try:
    from console_io import make_console_safe
    make_console_safe()
except Exception:                                   # noqa: BLE001
    pass

# 交付给用户的只读词库清单：**从 encrypt_data 借过来，不另抄一份**。
# 那份清单是给加密脚本用的，这里是给清单文件用的，两边必须一致 ——
# 抄一份新的就等于给「加了第 10 个库但漏改一处」留了门。
sys.path.insert(0, os.path.join(ROOT, 'build', 'windows'))
import encrypt_data                                 # noqa: E402

READONLY_DBS = encrypt_data.READONLY_DBS

DATA_DIR = os.path.join(ROOT, 'data')
OUT_PATH = os.path.join(DATA_DIR, 'DATA_VERSION.json')
ISS_PATH = os.path.join(ROOT, 'build', 'windows', 'etymology_rag_data.iss')

SCHEMA = 1
CHUNK = 4 * 1024 * 1024
# 「年.月」：和 .iss 里 DataVersion 的推荐格式一致。
VERSION_RE = re.compile(r'^[0-9]{4}\.[0-9]{2}$')


def iss_data_version(iss_path=ISS_PATH):
    """从 .iss 里读 `#define DataVersion "2026.10"`。

    不用正则一次扫全文：万一以后有人在注释里写了 `#define DataVersion`，
    全文扫会读到注释。所以逐行跳过 `;` 开头的行。
    """
    if not os.path.isfile(iss_path):
        return None, '找不到 %s' % iss_path
    with io.open(iss_path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            s = line.strip()
            if not s or s.startswith(';'):
                continue
            m = re.match(r'^#define\s+DataVersion\s+"([^"]*)"', s)
            if m:
                return m.group(1).strip(), None
    return None, '%s 里没有 #define DataVersion' % os.path.basename(iss_path)


def sha256_file(path):
    """分块算 sha256，顺带返回字节数。

    `hashlib.file_digest` 是 3.11+ 才有，这里用 3.8 也能跑的写法。
    """
    h = hashlib.sha256()
    n = 0
    with open(path, 'rb') as fh:
        while True:
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
            n += len(b)
    return h.hexdigest(), n


def collect(data_dir=DATA_DIR, verbose=True):
    """把 9 个库的实际状态收成一份 dict（不含 generated_at，便于比较）。"""
    dbs = []
    missing = []
    total = 0
    for rel, label in READONLY_DBS:
        p = os.path.join(data_dir, rel.replace('/', os.sep))
        if not os.path.isfile(p):
            missing.append(rel)
            if verbose:
                print('  缺失 %-28s' % rel)
            continue
        t0 = time.time()
        digest, size = sha256_file(p)
        total += size
        dbs.append({'path': rel, 'bytes': size, 'sha256': digest})
        if verbose:
            print('  %-28s %9.1f MB  %s  (%.0f s)'
                  % (rel, size / 1048576.0, digest[:16], time.time() - t0))
    out = {
        'schema': SCHEMA,
        'db_count': len(dbs),
        'total_bytes': total,
        'databases': dbs,
    }
    return out, missing


def write_manifest(data_version, payload, out_path=OUT_PATH, data_dir=DATA_DIR):
    """写 JSON。`newline='\\n'` 是刻意的：这个文件要能跨平台一致地比对。"""
    doc = {
        'schema': payload['schema'],
        'data_version': data_version,
        'generated_by': 'build/windows/make_data_version.py',
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
        'data_dir_name': os.path.basename(os.path.abspath(data_dir)),
        'db_count': payload['db_count'],
        'total_bytes': payload['total_bytes'],
        'databases': payload['databases'],
    }
    tmp = out_path + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
        fh.write('\n')
    os.replace(tmp, out_path)
    return doc


def load_manifest(path=OUT_PATH):
    with io.open(path, encoding='utf-8') as fh:
        return json.load(fh)


def diff_manifest(old, new):
    """比较两份清单，只比**内容**（路径 / 字节数 / sha256），不比时间戳。

    返回人类可读的差异行；空列表 = 一致。
    """
    issues = []
    a = {d['path']: d for d in old.get('databases', [])}
    b = {d['path']: d for d in new.get('databases', [])}
    for rel in sorted(set(a) - set(b)):
        issues.append('清单里有、磁盘上没有：%s' % rel)
    for rel in sorted(set(b) - set(a)):
        issues.append('磁盘上有、清单里没有：%s' % rel)
    for rel in sorted(set(a) & set(b)):
        if a[rel].get('sha256') != b[rel].get('sha256'):
            issues.append('内容变了：%s（清单 %s… / 实际 %s…）'
                          % (rel, str(a[rel].get('sha256'))[:16],
                             str(b[rel].get('sha256'))[:16]))
        elif a[rel].get('bytes') != b[rel].get('bytes'):
            issues.append('字节数变了：%s（%s / %s）'
                          % (rel, a[rel].get('bytes'), b[rel].get('bytes')))
    return issues


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='生成或校验 data/DATA_VERSION.json（词库版本对账凭据）')
    ap.add_argument('--check', action='store_true',
                    help='只校验，不写文件；不一致时退出码 1')
    ap.add_argument('--version', default=None,
                    help='数据版本（默认从 etymology_rag_data.iss 的 DataVersion 读）')
    ap.add_argument('--out', default=OUT_PATH, help='输出路径（默认 data/DATA_VERSION.json）')
    ap.add_argument('--data-dir', default=DATA_DIR, help='词库目录（默认仓库的 data/）')
    args = ap.parse_args(argv)

    version = args.version
    if not version:
        version, err = iss_data_version()
        if err:
            print('!! %s' % err)
            return 2
    if not VERSION_RE.match(version):
        print('!! 版本号格式不对：%r（要求「年.月」，例如 2026.10）' % version)
        return 2
    print('数据版本 %s（%s）' % (version, '命令行指定' if args.version else '读自 .iss'))

    print('计算 %d 个库的 sha256（4.56 GB 约 96 秒，瓶颈是磁盘）…' % len(READONLY_DBS))
    payload, missing = collect(data_dir=args.data_dir)
    if missing:
        print('!! 缺 %d 个库，不生成清单：%s' % (len(missing), '；'.join(missing)))
        return 2
    print('合计 %d 个库 / %.2f GB' % (payload['db_count'],
                                      payload['total_bytes'] / 1024.0 ** 3))

    if args.check:
        if not os.path.isfile(args.out):
            print('!! 没有清单文件：%s（先不带 --check 跑一次）' % args.out)
            return 2
        old = load_manifest(args.out)
        issues = diff_manifest(old, payload)
        if old.get('data_version') != version:
            issues.append('数据版本不一致：清单 %r / 当前 %r'
                          % (old.get('data_version'), version))
        if issues:
            print('!! 清单与磁盘不一致（%d 处）：' % len(issues))
            for s in issues:
                print('   - %s' % s)
            return 1
        print('校验通过：清单与磁盘上的 %d 个库逐字节一致（data_version=%s）'
              % (payload['db_count'], version))
        return 0

    doc = write_manifest(version, payload, out_path=args.out, data_dir=args.data_dir)
    print('已写出 %s（data_version=%s，%d 个库，%.2f GB）'
          % (args.out, doc['data_version'], doc['db_count'],
             doc['total_bytes'] / 1024.0 ** 3))
    print('提示：这个词库包要重新编译才会把它带进安装包（etymology_rag_data.iss）。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
