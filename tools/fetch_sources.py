# -*- coding: utf-8 -*-
"""按 architecture/sources.json 下载外部语料，并生成可复算的指纹锁。

为什么需要这个脚本：原 data/ 已不存在，重建的唯一依据是「哪一份源」。
浏览器下载三个问题——不知道下了哪个版本、断了不能续、下完没有指纹。
所以这里做三件事：

  1. 清单只读 architecture/sources.json（不在这里抄第二份）
  2. 下载走 HTTP Range 分段并发（kaikki 3.4 GB 单流要 3 小时，8 段约 25 分钟）
  3. 落盘后算出 sha256 + 字节数 + HTTP 头的 Last-Modified/ETag，写进
     architecture/sources.lock.json —— 数据不入库，指纹入库

用法：
    python tools/fetch_sources.py --list
    python tools/fetch_sources.py --only ecdict,cmudict
    python tools/fetch_sources.py --all
    python tools/fetch_sources.py --lock        # 只对已存在文件算指纹
    python tools/fetch_sources.py --check       # 校验磁盘文件与锁一致

约定：
    - 数据落 data/sources/（.gitignore 已挡），锁落 architecture/（入库）
    - 只用标准库，不引第三方；HTTPS 走 urllib
    - 中断可续：分段各自落 .partN，长度对上就不重下
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
sys.path.insert(0, ROOT)

from web_service.console_io import make_console_safe  # noqa: E402

MANIFEST = os.path.join(ROOT, 'architecture', 'sources.json')
LOCK = os.path.join(ROOT, 'architecture', 'sources.lock.json')
DATA_DIR = os.path.join(ROOT, 'data', 'sources')

CHUNK_WORKERS = 8
UA = 'etymology-rag-rebuild/1.0 (+local reconstruction)'


def _rel(path):
    """统一成正斜杠相对路径，锁文件里不许出现绝对路径。"""
    try:
        return os.path.relpath(path, ROOT).replace('\\', '/')
    except ValueError:
        return path


def load_manifest():
    with open(MANIFEST, encoding='utf-8') as fh:
        return json.load(fh)


def head(url):
    """取远端头部。返回 content_length / last_modified / etag / ranges。"""
    req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
    try:
        length = int(hdrs.get('content-length', 0))
    except ValueError:
        length = 0
    return {
        'content_length': length,
        'last_modified': hdrs.get('last-modified'),
        'etag': hdrs.get('etag'),
        'accept_ranges': (hdrs.get('accept-ranges', '') or '').lower() == 'bytes',
        'final_url': resp.geturl() if hasattr(resp, 'geturl') else url,
    }


def _progress(state, total, stop, label):
    """每 5 秒打一行，避免刷屏也避免看不见。"""
    last = 0
    while not stop.is_set():
        time.sleep(5)
        done = state['bytes']
        speed = (done - last) / 5.0
        last = done
        pct = (done / total * 100) if total else 0
        print('    %s %6.2f%%  %8.1f MB / %8.1f MB  %6.2f MB/s'
              % (label, pct, done / 1e6, total / 1e6, speed / 1e6), flush=True)


def _fetch_range(url, start, end, path, state, lock):
    """下载 [start, end] 闭区间到 path。已存在且长度正确则跳过。"""
    want = end - start + 1
    if os.path.exists(path) and os.path.getsize(path) == want:
        state['bytes'] += want
        return path
    tmp = path + '.tmp'
    req = urllib.request.Request(
        url, headers={'User-Agent': UA, 'Range': 'bytes=%d-%d' % (start, end)})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, 'wb') as fh:
        while True:
            buf = resp.read(1 << 20)
            if not buf:
                break
            fh.write(buf)
            with lock:
                state['bytes'] += len(buf)
    got = os.path.getsize(tmp)
    if got != want:
        os.replace(tmp, path + '.short')
        raise RuntimeError('分段长度不符：期望 %d 实得 %d（%s）' % (want, got, path))
    os.replace(tmp, path)
    return path


def fetch_http(src, url, dest, workers=CHUNK_WORKERS):
    """分段并发下载到 dest。返回 head 信息。"""
    info = head(url)
    total = info['content_length']
    if os.path.exists(dest) and total and os.path.getsize(dest) == total:
        print('    已存在且字节数对上，跳过下载：%s' % _rel(dest))
        return info
    if not total or not info['accept_ranges'] or workers <= 1:
        print('    单流下载（无 Content-Length 或服务端不支持 Range）')
        _single(url, dest)
        return info

    print('    分段并发：%d 段 / %.1f MB' % (workers, total / 1e6))
    state = {'bytes': 0}
    lock = threading.Lock()
    stop = threading.Event()
    t = threading.Thread(target=_progress, args=(state, total, stop, '↓'), daemon=True)
    t.start()

    # 只保留末段余数，前面等分
    base = total // workers
    spans = []
    for i in range(workers):
        start = i * base
        end = (total - 1) if i == workers - 1 else (start + base - 1)
        spans.append((start, end))

    parts = []
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_fetch_range, url, s, e,
                                '%s.part%d' % (dest, i), state, lock)
                    for i, (s, e) in enumerate(spans)]
            for f in as_completed(futs):
                parts.append(f.result())
    except Exception:
        stop.set()
        raise
    stop.set()
    time.sleep(0.05)

    print('    合并分段…', flush=True)
    tmp = dest + '.join'
    with open(tmp, 'wb') as out:
        for i in range(workers):
            with open('%s.part%d' % (dest, i), 'rb') as fh:
                shutil.copyfileobj(fh, out, 1 << 22)
    size = os.path.getsize(tmp)
    if size != total:
        raise RuntimeError('合并后长度不符：期望 %d 实得 %d' % (total, size))
    os.replace(tmp, dest)
    for i in range(workers):
        p = '%s.part%d' % (dest, i)
        if os.path.exists(p):
            os.remove(p)
    print('    完成：%s  %.1f MB' % (_rel(dest), total / 1e6))
    return info


def _single(url, dest):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, 'wb') as fh:
        shutil.copyfileobj(resp, fh, 1 << 22)


def fetch_pip(src, dest_dir):
    """pip 源：只下载 wheel，不安装（重建机与运行机可以不是同一台）。"""
    os.makedirs(dest_dir, exist_ok=True)
    pkg = '%s==%s' % (src['package'], src['version'])
    import subprocess
    cmd = [sys.executable, '-m', 'pip', 'download', '--no-deps', '--only-binary=:all:',
           '-d', dest_dir, pkg]
    print('    ' + ' '.join(cmd[-4:]))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('pip download 失败：%s' % (r.stderr or r.stdout)[-400:])
    hits = [os.path.join(dest_dir, f) for f in os.listdir(dest_dir)
            if f.lower().startswith(src['package'].lower()) and f.endswith('.whl')]
    if not hits:
        raise RuntimeError('pip download 完成但没找到 wheel')
    return max(hits, key=os.path.getmtime)


def sha256_of(path, blocksize=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for blk in iter(lambda: fh.read(blocksize), b''):
            h.update(blk)
    return h.hexdigest()


def resolve_dest(src):
    """返回该源落盘的绝对路径；pip/nltk 类返回 None。"""
    f = src.get('fetch') or {}
    kind = f.get('kind')
    if kind == 'http':
        return os.path.join(DATA_DIR, f['filename'])
    if kind == 'pip':
        return os.path.join(DATA_DIR, 'wheels', f.get('filename') or '')
    return None


def cmd_list(man):
    print('%-18s %-10s %-12s %s' % ('源', '类型', '期望体积', '落盘'))
    print('-' * 78)
    for sid, src in man['sources'].items():
        f = src.get('fetch') or {}
        exp = src.get('expected_bytes')
        exp_s = ('%.1f MB' % (exp / 1e6)) if exp else '—'
        dest = resolve_dest(src)
        where = _rel(dest) if dest else (f.get('kind') or '未声明')
        print('%-18s %-10s %-12s %s' % (sid, f.get('kind', '—'), exp_s, where))


def fetch_one(man, sid):
    src = man['sources'][sid]
    f = src.get('fetch') or {}
    kind = f.get('kind')
    if not kind:
        print('[%s] 跳过：清单未声明 fetch.kind（尚未确定下载方式）' % sid)
        return None, None
    print('[%s] %s' % (sid, kind))
    meta = {}
    if kind == 'http':
        dest = resolve_dest(src)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        info = fetch_http(src, f.get('url') or src['url'], dest,
                          workers=f.get('workers', CHUNK_WORKERS))
        meta = {'http': info}
        path = dest
    elif kind == 'pip':
        dest = fetch_pip(f, os.path.join(DATA_DIR, 'wheels'))
        path = dest
        f['filename'] = os.path.basename(dest)
    else:
        print('[%s] 跳过：kind=%s 暂不支持' % (sid, kind))
        return None, None

    size = os.path.getsize(path)
    digest = sha256_of(path)
    print('    sha256=%s  bytes=%d' % (digest[:16] + '…', size))
    exp = src.get('expected_bytes')
    if exp and exp != size:
        print('    ⚠ 与清单 expected_bytes=%d 不符（差 %+d）' % (exp, size - exp))
    entry = {
        'path': _rel(path),
        'bytes': size,
        'sha256': digest,
        'fetched_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'source_url': f.get('url') or src.get('url'),
        'version': src.get('version'),
    }
    entry.update(meta)
    return sid, entry


def write_lock(man, results):
    old = {}
    if os.path.exists(LOCK):
        with open(LOCK, encoding='utf-8') as fh:
            old = json.load(fh).get('files', {})
    old.update({k: v for k, v in results.items() if v})
    lock = {
        'lock_version': 1,
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'note': '数据不入库，指纹入库。重建时用 --check 校验磁盘文件与本锁一致。',
        'manifest': 'architecture/sources.json',
        'files': dict(sorted(old.items())),
    }
    with open(LOCK, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(lock, fh, ensure_ascii=False, indent=2)
        fh.write('\n')
    print('\n锁已写入 %s（%d 项）' % (_rel(LOCK), len(lock['files'])))
    return lock


def cmd_check(man):
    if not os.path.exists(LOCK):
        print('没有锁文件，先跑 --lock')
        return 2
    with open(LOCK, encoding='utf-8') as fh:
        lock = json.load(fh)
    bad = 0
    print('%-18s %-10s %s' % ('源', '状态', '说明'))
    print('-' * 78)
    for sid, e in sorted(lock['files'].items()):
        path = os.path.join(ROOT, e['path'].replace('/', os.sep))
        if not os.path.exists(path):
            print('%-18s %-10s %s' % (sid, 'MISSING', e['path']))
            bad += 1
            continue
        size = os.path.getsize(path)
        if size != e['bytes']:
            print('%-18s %-10s 字节 %d ≠ 锁 %d' % (sid, 'SIZE-DIFF', size, e['bytes']))
            bad += 1
            continue
        if sha256_of(path) != e['sha256']:
            print('%-18s %-10s sha256 不符' % (sid, 'SHA-DIFF'))
            bad += 1
            continue
        print('%-18s %-10s %s' % (sid, 'OK', e['path']))
    print('\n%d 项不一致' % bad if bad else '\n全部一致')
    return 1 if bad else 0


def main(argv=None):
    make_console_safe()
    ap = argparse.ArgumentParser(description='按清单下载外部语料并生成指纹锁')
    ap.add_argument('--list', action='store_true', help='列出清单与落盘位置')
    ap.add_argument('--only', default=None, help='只处理这些源（逗号分隔）')
    ap.add_argument('--all', action='store_true', help='处理清单里所有源')
    ap.add_argument('--lock', action='store_true', help='只对已存在文件算指纹，不下载')
    ap.add_argument('--check', action='store_true', help='校验磁盘文件与锁一致')
    ap.add_argument('--workers', type=int, default=CHUNK_WORKERS, help='分段并发数')
    args = ap.parse_args(argv)

    man = load_manifest()
    if args.list:
        cmd_list(man)
        return 0
    if args.check:
        return cmd_check(man)

    if args.only:
        ids = [s.strip() for s in args.only.split(',') if s.strip()]
    elif args.all:
        ids = list(man['sources'])
    else:
        ap.print_help()
        return 0
    unknown = [s for s in ids if s not in man['sources']]
    if unknown:
        print('清单里没有这些源：%s' % ', '.join(unknown))
        return 2

    if args.lock:
        results = {}
        for sid in ids:
            src = man['sources'][sid]
            dest = resolve_dest(src)
            if dest and os.path.exists(dest):
                print('[%s] 算指纹 %s' % (sid, _rel(dest)))
                results[sid] = {
                    'path': _rel(dest),
                    'bytes': os.path.getsize(dest),
                    'sha256': sha256_of(dest),
                    'fetched_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                    'source_url': (src.get('fetch') or {}).get('url') or src.get('url'),
                    'version': src.get('version'),
                }
            else:
                print('[%s] 无本地文件，跳过' % sid)
        write_lock(man, results)
        return 0

    results = {}
    failed = []
    for sid in ids:
        try:
            k, v = fetch_one(man, sid)
            if k:
                results[k] = v
        except Exception as exc:  # 单源失败不影响其它源
            print('    ✗ 失败：%s' % exc)
            failed.append(sid)
    write_lock(man, results)
    if failed:
        print('\n失败 %d 项：%s' % (len(failed), ', '.join(failed)))
        print('重跑同一条命令即可续传（分段文件会保留）。')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
