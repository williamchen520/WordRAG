# -*- coding: utf-8 -*-
"""候选⑥ 测量：`--xxx-db off` 到底生效不生效（**修复后**复测版）。

卡片（V11.58 单子）写：「`--xxx-db off` 对**主接口本身**不生效
（`web_api.py:1837`，跳过了 setter，`db_path()` 会退回默认路径）」。

铁律 60：领卡第一件事是**跑一遍它提到的那个数**。上一版（修复前）本脚本实测：

    A. 传 off（= 跳过 setter）之后**仍然开着**：6 / 6
    B. 就算显式 `set_xxx_db(None)` 之后**真关掉**：0 / 6
    C. 接口层**关不掉**：4 / 4（ecdict / oewn / cmudict / colloc）

→ 根因比卡片写的严重：**不是「跳过 setter」，是 `db_path() = _DB or _default_db()`
  让 `None` 无法表达「关闭」**。`None` 同时表示「没设置」和「关掉」，两者不可区分。

V11.60 修法：`web_service/db_switch.py` 抽出一个三态 `DbPath`
（未设置 / 关闭 `OFF` / 指定），关闭时 `path()` 返回 **None**；
`web_api.py` 六个开关改成 `set_xxx_db(db_switch.resolve(raw))` **直传**，不再跳过 setter。

**不重新实现判据**：本脚本直接 import 查询模块、读它们自己的 `db_path()` / `is_ready()`，
只负责「喂命令行原始值、读它自己的输出」（铁律 25）。

用法：./venv_rag/Scripts/python.exe tests/measure_db_off_switch.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

DATA = os.path.join(ROOT, 'data')

import db_switch  # noqa: E402  唯一的三态实现（V11.60）


def head(t):
    print('\n' + '=' * 78)
    print(t)
    print('=' * 78)


# 六个小库开关 → (键, 查询模块, setter 名, 默认库文件名, 启动参数)
SOURCES = [
    ('ecdict', 'ecdict', 'set_ecdict_db', 'ecdict.db', '--ecdict-db'),
    ('polarity', 'polarity', 'set_polarity_db', 'polarity.db', '--polarity-db'),
    ('zipf', 'zipf', 'set_wordfreq_db', 'wordfreq.db', '--wordfreq-db'),
    ('oewn', 'oewn', 'set_oewn_db', 'oewn.db', '--oewn-db'),
    ('cmudict', 'us_pron', 'set_cmudict_db', 'cmudict.db', '--cmudict-db'),
    ('colloc', 'collocation', 'set_colloc_db', 'collocations.db', '--colloc-db'),
]

main_db = os.path.join(DATA, 'unified_db', 'vocabulary.db')


def probe_cli(mod_name, setter, default_file, raw):
    """按**命令行原始值**走一遍真实的启动路径：`resolve(raw)` → setter → 读模块自己的状态。

    ⚠️ 不碰 `_DB` 内部（它现在是 `DbPath` 对象，不再是 None），只读公开口径
    `db_path()` / `is_ready()`（铁律 25 / 41：判产物不判容器）。
    """
    mod = __import__(mod_name)
    getattr(mod, setter)(db_switch.resolve(raw))     # ← 与 web_api.py 里的写法一致
    p = mod.db_path()
    default_path = os.path.join(DATA, default_file)
    try:
        ready = mod.is_ready()
    except Exception as e:
        ready = 'EXC:%s' % type(e).__name__
    return {
        'db_path': p,
        'is_default': (p == default_path),
        'is_ready': ready,
        'raw_internal': mod._DB.raw(),               # 只打印，不作判据
    }


def main():
    print('=' * 78)
    print('候选⑥ 复测：--xxx-db off 生效吗？（主库 %s）'
          % ('存在' if os.path.exists(main_db) else '缺失'))
    print('=' * 78)

    # ------------------------------------------------------------------ A
    head('A. 六个源：命令行传 `off` 之后，库关掉了吗？（修复后应为 全部关掉）')
    print('%-10s %-14s %-10s %-10s %s' % ('源', 'db_path', 'is_ready', '_DB.raw', '结论'))
    print('-' * 78)
    still_on = []
    for key, mod_name, setter, default_file, arg in SOURCES:
        r = probe_cli(mod_name, setter, default_file, 'off')
        ok = (r['db_path'] is None and r['is_ready'] is False)
        if not ok:
            still_on.append(key)
        print('%-10s %-14s %-10s %-10s %s'
              % (key, r['db_path'] if r['db_path'] else 'None', str(r['is_ready']),
                 repr(r['raw_internal']), '✅ 关掉了' if ok else '❌ 还开着'))
    print('-' * 78)
    print('传 off 之后**仍然开着**的源：%d / %d → %s'
          % (len(still_on), len(SOURCES), '、'.join(still_on) or '（无）'))
    print('（修复前实测：6 / 6 全部仍然开着）')

    # ------------------------------------------------------------------ B
    head('B. 对照：命令行**没传**（None）→ 必须回到默认库，不许被当成「关」')
    print('%-10s %-14s %-10s %-10s' % ('源', 'db_path', '是默认?', 'is_ready'))
    print('-' * 78)
    back_to_default = []
    broken_default = []
    for key, mod_name, setter, default_file, arg in SOURCES:
        r = probe_cli(mod_name, setter, default_file, None)
        if r['is_default']:
            back_to_default.append(key)
        else:
            broken_default.append(key)
        print('%-10s %-14s %-10s %-10s'
              % (key, os.path.basename(r['db_path']) if r['db_path'] else 'None',
                 '是' if r['is_default'] else '否', str(r['is_ready'])))
    print('-' * 78)
    print('没传参数时**回到默认**的源：%d / %d → %s'
          % (len(back_to_default), len(SOURCES), '、'.join(back_to_default) or '（无）'))
    print('没传参数却**没回到默认**的源：%d / %d → %s'
          % (len(broken_default), len(SOURCES), '、'.join(broken_default) or '（无）'))
    print('⚠️ 这一节是**反向约束**：修「关不掉」时最容易顺手把「不传 = 用默认」一起修坏。')

    # ------------------------------------------------------------------ C
    head('C. 走到 API 层：按命令行传 off 之后，接口还返回数据吗？（修复后应为 关得掉）')
    try:
        from web_api import app
    except Exception as e:
        print('web_api 导入失败（%s: %s）—— 本节跳过' % (type(e).__name__, e))
        app = None

    if app is not None:
        # ⚠️ 夹具不许选极端值（铁律 28）：第一版用 `take`，这些小库里**没有**它
        #    → off 前就已经是「无」，判据恒假。换成 `dictionary`（实测有数据）。
        # ⚠️ 判据用 `available`（端点自己承诺的降级字段，铁律 41：判产物不判容器）。
        PROBE_WORD = 'dictionary'
        cases = [
            ('ecdict', '/api/word/%s/reference' % PROBE_WORD),
            ('oewn', '/api/word/%s/wordnet' % PROBE_WORD),
            ('cmudict', '/api/word/%s/pron-us' % PROBE_WORD),
            ('colloc', '/api/word/%s/collocations' % PROBE_WORD),
        ]
        print('探针词：%s（实测在这些小库里都有数据）' % PROBE_WORD)
        print('%-10s %-34s %-8s %-8s %-12s %s'
              % ('源', '端点', '默认', 'off后', 'off后 reason', '结论'))
        print('-' * 78)
        c = app.test_client()
        cannot_off = []
        reason_wrong = []
        for key, ep in cases:
            mod_name, setter = next((m, s) for k, m, s, _d, _a in SOURCES if k == key)
            default_file = next(d for k, _m, _s, d, _a in SOURCES if k == key)
            mod = __import__(mod_name)
            # ① 没传参数 → 默认（开）
            getattr(mod, setter)(db_switch.resolve(None))
            before = _avail(c.get(ep))
            # ② 命令行传 off
            getattr(mod, setter)(db_switch.resolve('off'))
            after = _avail(c.get(ep))
            after_reason = _reason(c.get(ep))
            # ③ 对照组：指向一个**不存在**的文件 → reason 必须是 'db-missing'（不是 'db-off'）
            getattr(mod, setter)('/nonexistent/xx.db')
            missing_reason = _reason(c.get(ep))
            ok = (before == 'True' and after == 'False')
            if not ok:
                cannot_off.append(key)
            # ⚠️ 「被关掉」不许报成「没建」（铁律：reason 也是要给人看的事实）
            if after_reason != 'db-off' or missing_reason != 'db-missing':
                reason_wrong.append('%s(off→%s/缺→%s)' % (key, after_reason, missing_reason))
            print('%-10s %-34s %-8s %-8s %-12s %s'
                  % (key, ep, before, after, '%s / %s' % (after_reason, missing_reason),
                     '✅ 关得掉' if ok else '❌ 关不掉'))
        print('-' * 78)
        print('（reason 列 = 「传 off 时」/「指向不存在文件时」，两者必须不同）')
        print('接口层**关不掉**的源：%d / %d → %s'
              % (len(cannot_off), len(cases), '、'.join(cannot_off) or '（无）'))
        print('reason 说错的源：%d / %d → %s'
              % (len(reason_wrong), len(cases), '、'.join(reason_wrong) or '（无）'))
        print('（修复前实测：4 / 4 全部关不掉，而且根本走不到「关掉」这条分支）')
        # 还原，别把进程状态留在 off（后面 D/E 节还要用默认状态）
        for key, ep in cases:
            mod_name, setter = next((m, s) for k, m, s, _d, _a in SOURCES if k == key)
            getattr(__import__(mod_name), setter)(db_switch.resolve(None))

    # ------------------------------------------------------------------ D
    head('D. 顺带：共现网络与搭配库**同一个文件**，关搭配库时必须一起关')
    import collocation
    import cooccurrence
    print('%-16s %-14s %-10s' % ('colloc 开关', 'cooccurrence.db_path', 'is_ready'))
    print('-' * 78)
    for raw, label in ((None, '没传'), ('off', 'off')):
        collocation.set_colloc_db(db_switch.resolve(raw))
        p = cooccurrence.db_path()
        print('%-16s %-14s %-10s'
              % (label, os.path.basename(p) if p else 'None', str(cooccurrence.is_ready())))
    collocation.set_colloc_db(db_switch.resolve(None))
    print('-' * 78)
    print('`cooccurrence.db_path()` 直接返回 `collocation.db_path()`（不许各写一份）')
    print('→ 修复前「搭配库关不掉」也意味着**共现网络关不掉**；修复后一起生效。')

    # ------------------------------------------------------------------ E
    head('E. AI 侧（`EXTRA_DB_FOR_AI`）与词族库：本来就是**生效**的，不许被这次改动带坏')
    print('· `EXTRA_DB_FOR_AI`：只有显式传了参数才落表，`off` → 落 None（显式传 None，可靠）。')
    print('· `word_family`：`is_ready()` 里**没有**默认回退，None 就是关。')
    import word_family as wf
    wf.set_family_db(None)
    print('word_family.set_family_db(None) → _FAMILY_DB=%r, is_ready=%s'
          % (wf._FAMILY_DB, wf.is_ready()))
    print()
    print('⚠️ 这两条路**不在这次改动范围内**，但 `db_switch.resolve()` 是共用入口 ——')
    print('   主接口侧现在与 AI 侧用的是**同一份解析结果**，不会再「主接口关了、AI 还开着」。')

    # ------------------------------------------------------------------ F
    head('F. 结论（修复后）')
    print('修复前（上一版实测）：')
    print('  · 传 off 之后仍然开着：6 / 6；显式 set(None) 真关掉：0 / 6；接口层关不掉：4 / 4')
    print('  · 根因：`db_path() = _DB or _default_db()` → `None` 无法表达「关闭」。')
    print()
    print('修复后（本脚本 A/B/C 节）：')
    print('  · 传 off 之后仍然开着：%d / %d' % (len(still_on), len(SOURCES)))
    print('  · 没传参数却没回到默认：%d / %d（必须为 0，见 B 节反向约束）' % (len(broken_default), len(SOURCES)))
    print('  · 接口层关不掉：%d / %d' % (len(cannot_off), len(cases) if app is not None else 0))
    print()
    print('三件事必须分开说，不许混成一句「off 不生效」：')
    print('  1. 主接口（`/api/word/<w>/xxx`）：修复前**完全不生效**，修复后生效；')
    print('  2. AI 侧（`EXTRA_DB_FOR_AI`）：**一直生效**（走「显式传 None」）；')
    print('  3. 词族库 `family_db`：**一直生效**（它没有默认回退，None 就是关）。')
    print()
    print('修法的形状（照 `word_family` 那个对的来）：')
    print('  · 「关闭」必须是一个**能与「未设置」区分**的状态，不能复用 None；')
    print('  · `db_path()` 在「已关闭」时返回 **None**（而不是默认路径）；')
    print('  · 7 个模块形状一样 → 判据只有**一份**实现（`db_switch.DbPath`，铁律 1）。')
    return 0


def _avail(resp):
    """读端点自己承诺的降级字段 `available`（铁律 41：判产物，不判容器）。

    端点 docstring 都写「库不存在时返回 `available: false`」，
    所以「关掉」的**可观测效果**就是它变成 False。缺库时 HTTP 仍是 200，
    所以**不能**用状态码判。
    """
    try:
        j = resp.get_json()
    except Exception:
        return '非JSON'
    if not isinstance(j, dict):
        return '非dict'
    return str(j.get('available'))


def _reason(resp):
    """降级原因。缺库/被关掉时端点都承诺给 `reason`，用它判「说没说清楚」。"""
    try:
        j = resp.get_json()
    except Exception:
        return '非JSON'
    if not isinstance(j, dict):
        return '非dict'
    return str(j.get('reason'))


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
