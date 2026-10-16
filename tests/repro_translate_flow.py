# -*- coding: utf-8 -*-
"""复现前端「单词详情」双语翻译流程：并行打 /api/translate，测总耗时 + 是否真出中文。

前端 app.js translateDetailContent() 一次并发：
  - 最多 5 条释义
  - 折叠态 2 条例句
  - 1 条词源
= 最多 8 个并发 /api/translate

用法:
  python tests/repro_translate_flow.py [port] [word]
"""
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5099
WORD = sys.argv[2] if len(sys.argv) > 2 else "happy"
BASE = f"http://localhost:{PORT}"


def post(path, payload, timeout=180):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = json.loads(r.read().decode("utf-8"))
    return body, time.time() - t0


def has_chinese(s):
    return any("\u4e00" <= ch <= "\u9fff" for ch in str(s))


def main():
    print(f"[1] 拉取词条 /api/word/{WORD} ...")
    with urllib.request.urlopen(f"{BASE}/api/word/{WORD}", timeout=30) as r:
        detail = json.loads(r.read().decode("utf-8"))

    merged = (detail.get("metadata") or {}).get("merged") or {}
    defs = merged.get("definitions") or []
    exs = merged.get("examples") or []
    ety = merged.get("etymology_text") or ""

    def norm_def(d):
        if isinstance(d, str):
            return d
        if isinstance(d, dict):
            return d.get("text") or d.get("definition") or d.get("gloss") or d.get("meaning") or d.get("def") or ""
        return ""

    def norm_ex(e):
        if isinstance(e, str):
            return e
        if isinstance(e, dict):
            return e.get("text") or e.get("sentence") or e.get("example") or ""
        return ""

    defs = [norm_def(d) for d in defs][:5]
    defs = [d for d in defs if d]
    exs = [norm_ex(e) for e in exs][:2]
    exs = [e for e in exs if e]

    print(f"    释义 {len(defs)} 条 / 例句 {len(exs)} 条 / 词源 {'有' if ety else '无'}")
    for i, d in enumerate(defs):
        print(f"      def[{i}] {d[:70]}")

    reqs = [("def_%d" % i, d) for i, d in enumerate(defs)]
    reqs += [("ex_%d" % i, e) for i, e in enumerate(exs)]
    if ety:
        reqs.append(("etymology", ety))

    if not reqs:
        print("!! 该词条没有可翻译内容，换个词再试")
        return

    print(f"\n[2] 并发发起 {len(reqs)} 个 /api/translate（模拟前端一次打满）...")
    t0 = time.time()
    results = {}

    def job(item):
        key, text = item
        try:
            body, dt = post("/api/translate", {"text": text})
            return key, text, body.get("translation", ""), body.get("source", ""), dt, None
        except Exception as e:
            return key, text, "", "", time.time() - t0, e

    with ThreadPoolExecutor(max_workers=len(reqs)) as pool:
        for key, text, tr, src, dt, err in pool.map(job, reqs):
            results[key] = (text, tr, src, dt, err)

    total = time.time() - t0

    print(f"\n[3] 结果（总耗时 {total:.1f}s）")
    ok = 0
    bad = 0
    for key, text in reqs:
        t, tr, src, dt, err = results[key]
        if err:
            print(f"  ✗ {key:10s} {dt:6.1f}s  请求异常: {type(err).__name__}: {err}")
            bad += 1
            continue
        chinese = has_chinese(tr)
        same = tr.strip().lower() == t.strip().lower()
        flag = "✓" if (chinese and not same) else "✗"
        if flag == "✓":
            ok += 1
        else:
            bad += 1
        print(f"  {flag} {key:10s} {dt:6.1f}s [{src or '-':8s}] {tr[:60]!r}")
        if flag == "✗":
            print(f"      原文: {t[:70]!r}  同原文={same} 含中文={chinese}")

    print(f"\n[4] 判定: 出中文 {ok}/{len(reqs)}，异常/未出中文 {bad}/{len(reqs)}，总耗时 {total:.1f}s")
    if total > 30:
        print("    ⚠️ 总耗时超过 30 秒 —— 用户端会长时间停在「翻译中…」，观感等同「翻译不出来」")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main() or 0)
