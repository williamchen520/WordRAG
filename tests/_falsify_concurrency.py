#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""_falsify_concurrency.py —— 证明 `tests/check_concurrency.py` 会红

## 为什么要给它做假绿检验

这条守卫的全部价值在**判据真的在扫**：§1 的普查、§2 的用法复核。判据一空
（比如 `judge()` 永远返回空列表、或者 POLICY 对账被注释掉），它会对一个
在并发请求里会炸的改动一律点头 —— 而「并发问题」恰恰是最难靠人眼发现、
最需要机器看着的一类。

四个变异，每个都必须让守卫 rc=1：

  A 在 `vocab_sync` 里加一个**遍历式**过期清理              → §2 报「遍历 _TOKENS」
     （这是最真实的改法：`for t, rec in _TOKENS.items()` 顺手清一遍，
       并发下就是 RuntimeError: dictionary changed size during iteration）
  B 把 POLICY 里 `glossary.py::TERMS` 的键改名               → §1 报两条
     （「有全局没登记」+「登记表过期」各一条）
  C 把 `_TOKENS` 的策略从 atomic-keys 改成 read-only-after-init
                                                          → §2 报「函数里写」
     （证明策略不是摆设：改个标签就立刻对不上用法）
  D 把 `reset_probe_cache` 的 `with _lock():` 去掉          → §2 报「没持锁」
     （证明 locked 策略真的在看**每一处**访问，不只是看有没有锁对象）
  E 把 `_phrase_re` 的 `maxsize=RE_CACHE_MAX` 改成 `maxsize=None`
                                                          → §1b + §3 各报一条
     （这是 V11.133 那条债的**回归**形态：写法看着像「用了 lru_cache」，
       其实等于 `@cache`，无上限；而且它不在 §1 的普查里 —— 只剩 §1b 能看见）
  R 不改任何东西必须绿

用法：python tests/_falsify_concurrency.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _falsify_io import PY, AnchorMissing, mutated, verify_restored   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
SERVICE = os.path.join(ROOT, 'web_service')
GUARD = os.path.join(TESTS, 'check_concurrency.py')
SYNC = os.path.join(SERVICE, 'vocab_sync.py')
PROVIDERS = os.path.join(SERVICE, 'ai', 'providers.py')
COLLOC = os.path.join(SERVICE, 'collocation.py')

SWEEP = (
    "def _sweep_expired():\n"
    "    for _t, _rec in _TOKENS.items():\n"
    "        if time.time() - _rec['ts'] > _TOKEN_TTL:\n"
    "            _TOKENS.pop(_t, None)\n"
    "\n"
    "\n"
    "def _user_by_token(token):"
)

FORWARD = [
    ('A vocab_sync 加遍历式清理', SYNC,
     "def _user_by_token(token):", SWEEP),
    ('B POLICY 里 glossary::TERMS 的键改名', GUARD,
     "'glossary.py::TERMS': (", "'glossary.py::TERMS_V2': ("),
    ('C _TOKENS 的策略标签改成只读', GUARD,
     "    'vocab_sync.py::_TOKENS': (\n        'atomic-keys',",
     "    'vocab_sync.py::_TOKENS': (\n        'read-only-after-init',"),
    ('D 去掉 reset_probe_cache 的锁', PROVIDERS,
     "    with _lock():\n        _PROBE_CACHE.clear()",
     "    _PROBE_CACHE.clear()"),
    ('E _phrase_re 的缓存上限改成 None（等于 @cache）', COLLOC,
     "@functools.lru_cache(maxsize=RE_CACHE_MAX)",
     "@functools.lru_cache(maxsize=None)"),
]


def run_guard():
    p = subprocess.run([PY, GUARD], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


results = []
for name, path, old, new in FORWARD:
    try:
        with mutated(path, old, new):
            rc, out = run_guard()
    except AnchorMissing:
        # 锚点过时 ≠ 命中：改坏没落上却报 HIT，是这个靶子最容易骗自己的方式
        print('  [skip] 锚点没命中：%s' % name)
        results.append((name, 'ANCHOR', ''))
        continue
    bad = [l.strip() for l in out.splitlines() if l.strip().startswith('✗')]
    hit = rc != 0 and bool(bad)
    results.append((name, 'HIT' if hit else 'MISS',
                    (bad[0][:76] if bad else 'rc=%d 且没有 ✗ 行' % rc)))

rc, out = run_guard()
reverse_ok = rc == 0

print('%-34s %-7s %s' % ('变异', '结果', '说明'))
print('-' * 108)
for name, verdict, detail in results:
    print('%-34s %-7s %s' % (name, verdict, detail))
print('%-34s %-7s %s' % ('R 不改任何东西（必须绿）',
                         'HIT' if reverse_ok else 'MISS', '守卫 rc=%d' % rc))
print('-' * 108)

ok = (all(v == 'HIT' for _n, v, _d in results) and reverse_ok
      and verify_restored())
print('\n%s（%d 条前向 + 1 条反向）'
      % ('PASS 全部符合预期' if ok else 'FAIL', len(results)))
sys.exit(0 if ok else 1)
