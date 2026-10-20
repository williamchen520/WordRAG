#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""小库开关的**残余缺口**量测（V11.72 开工前 / 收尾各跑一次，只读）

V11.60 把 6 个查询源改成了三态（`DbPath`），但**剩下三个没跟上**：
  · `--user-db`（单词本 `vocab_user.db`）—— 仍是手写 `if raw == 'off'`
  · `--family-db`（词族 `word_family.db`）—— 仍是手写 `if raw == 'off'`
  · `word_family.py` 内部三个 setter —— 仍是「`None` = 关」的旧二态

这张卡（⑥）在清单里写作「`--xxx-db off`（六/七个小库）」——
**数量本身就说明问题**：六个修了、第七个没修，而文档承诺的是「统一可关」。
本脚本量的不是「六个关不关得掉」（V11.60 已量），而是**第七个及以后**：

  A. 源码形状：唯一实现之外还有几处自己比较 `'off'`
  B. 覆盖表：9 个启动开关，几个走了 `db_switch.resolve()`
  C. `--user-db off` 端到端：6 条路由几条 **500**（关掉不许崩，只许降级）
  D. `--family-db off` 端到端：状态接口说什么、数据接口给什么
  E. `--wordfreq-db off` 的**半关**：主接口关了、词族排序还在用吗
  F. 默认路径字面：`web_api.py` 里还剩几份「第二份清单」

⚠️ 只读：不写任何库。C 节要建临时库时一律用 `tempfile.mkdtemp()`，跑完删。

用法：
    ./venv_rag/Scripts/python.exe tests/measure_db_switch_gaps.py
"""
import io
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web_service'))

import db_switch  # noqa: E402

WEB = os.path.join(ROOT, 'web_service')
WEB_API = os.path.join(WEB, 'web_api.py')


def read(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def _state(mod, getter, legacy_attr):
    """取一个模块的「当前库状态」—— **本脚本要对「修之前」和「修之后」都能跑**。

    V11.72 之前是裸的 `_DB_PATH`（字符串或 None），之后是 `db_path()`（三态）。
    量测脚本如果只会读其中一种，那它就只能证明一种状态 —— 那不算量。
    """
    fn = getattr(mod, getter, None)
    if callable(fn):
        return fn()
    return getattr(mod, legacy_attr, None)


def head(t):
    print('\n' + '=' * 78)
    print(t)
    print('=' * 78)


# ====================================================================== A
def a_source_shape():
    head('A. 源码形状：`db_switch` 之外还有几处自己比较 `\'off\'`')
    # ⚠️ 不能用正则扫全文：`ecdict.py` 的**文档字符串**里就写着这句教训
    #    （「调用点只用 is_down()，不自己写 `== 'off'`」），正则会把它也算成一处缺陷
    #    —— 那就成了「数自己的注释」。用 AST 只数**真的比较表达式**。
    import ast

    def off_compares(path):
        try:
            tree = ast.parse(read(path))
        except SyntaxError:
            return []
        out = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            vals = [node.left] + list(node.comparators)
            for v in vals:
                if isinstance(v, ast.Constant) and v.value == 'off':
                    out.append(node.lineno)
                    break
        return out

    rows = []
    for fn in sorted(os.listdir(WEB)):
        if not fn.endswith('.py') or fn == 'db_switch.py':
            continue
        lines = read(os.path.join(WEB, fn)).split('\n')
        for ln in off_compares(os.path.join(WEB, fn)):
            rows.append((fn, ln, lines[ln - 1].strip()[:96]))
    for fn, i, t in rows:
        print('  %-22s :%-5d %s' % (fn, i, t))
    print('-' * 78)
    print('**唯一实现之外**真的比较 `off` 的表达式：**%d 处**' % len(rows))
    print('  （铁律 1：`off` 只许在 `db_switch.resolve()` 里认一次）')
    print('  注：只数 AST 里的 `Compare` 节点 —— 文档字符串里提到这句话**不算**缺陷。')
    return len(rows)


# ====================================================================== B
def b_coverage():
    head('B. 覆盖表：9 个启动开关，几个走 `db_switch.resolve()`')
    src = read(WEB_API)
    # 从 argparse 里取开关名（`--xxx-db`），比手抄清单可靠
    flags = re.findall(r"add_argument\('--([a-z_]+-db)'", src)
    print('  argparse 里的 `--*-db`：%d 个 → %s' % (len(flags), '、'.join(flags)))
    resolve_args = re.findall(r"db_switch\.resolve\(getattr\(args, '([a-z_]+)'", src)
    print('  走 `db_switch.resolve()` 的：%d 个 → %s'
          % (len(resolve_args), '、'.join(resolve_args)))
    missing = [f for f in flags if f.replace('-', '_') not in resolve_args]
    print('-' * 78)
    print('**没走唯一实现**的开关：**%d / %d** → %s'
          % (len(missing), len(flags), '、'.join('--' + m for m in missing) or '（无）'))
    return len(missing)


# ====================================================================== C
def c_user_db():
    head('C. `--user-db off` 端到端：6 条路由几条 500')
    import vocab_sync
    # 「传 off」在 main() 里等价于**根本不调 setter**（`_DB_PATH` 保持 None）——
    # 这正是关掉之后服务真实的初始状态，不用假装。
    #
    # ⚠️ 但先试一次「显式用 setter 关掉」：V11.72 开工时就撞到它**抛异常** ——
    #    `set_db_path(None)` → `_init_db()` → `os.path.abspath(None)` → TypeError。
    #    也就是说这个模块**连「关闭」都表达不出来**，和 V11.60 那个
    #    「`None` 兼职两种意思」是同一个病的另一种发作形式。异常本身就是数据。
    # ⚠️ 三态（V11.72 之后）：`None` = **回到默认库**，`db_switch.OFF` = 关闭。
    #    用 `None` 当「关闭」去测，等于拿**生产库** `data/vocab_user.db` 做实验 ——
    #    本脚本第一版就这么干过一次，真写进去一条 `probe_x`（已删）。
    try:
        vocab_sync.set_db_path(db_switch.OFF)
        setter_off = '正常返回'
    except Exception as e:          # noqa: BLE001  —— 量测要看见失败，不许 except 掉
        setter_off = '%s: %s' % (type(e).__name__, e)
    print('  显式 `set_db_path(OFF)`：%s' % setter_off)
    print('  `vocab_sync.db_path()` = %r（= 传了 off 之后的真实状态）'
          % (_state(vocab_sync, 'db_path', '_DB_PATH'),))

    from web_api import app
    c = app.test_client()
    cases = [
        ('GET', '/api/vocab/status', None),
        ('POST', '/api/vocab/auth/register', {'name': 'probe_x', 'pass': 'abcd'}),
        ('POST', '/api/vocab/auth/login', {'name': 'probe_x', 'pass': 'abcd'}),
        ('GET', '/api/vocab/state', None),
        ('POST', '/api/vocab/sync', {'token': 'nope', 'decks': []}),
        ('POST', '/api/vocab/logout', {'token': 'nope'}),
    ]
    print('  %-6s %-30s %-6s %s' % ('方法', '路由', '状态', '结论'))
    print('-' * 78)
    # ⚠️ 判据必须是 **500**，不能写 `>= 500`：503 是「带 reason 的降级」，是**要的样子**。
    #    本脚本第一版写成 `>= 500`，于是修完之后把 4 条 503 也报成「崩了」——
    #    修好的版本看起来比修前（2 条 500）更糟。**判据写粗了会造出假红**。
    boom = []
    for method, ep, body in cases:
        r = c.open(ep, method=method, json=body) if body is not None else c.open(ep, method=method)
        code = r.status_code
        if code == 500:
            boom.append(ep)
            verdict = '❌ 崩了（500）'
        elif code == 503:
            _j = r.get_json() or {}
            verdict = '✅ 降级 503（reason=%s）' % (_j.get('reason') or _j.get('error') or '?')
        else:
            verdict = '✅ 正常/降级 %d' % code
        print('  %-6s %-30s %-6s %s' % (method, ep, code, verdict))
    print('-' * 78)
    print('关掉之后 **500（真崩）** 的路由：**%d / %d**' % (len(boom), len(cases)))
    print('  （铁律 50：关掉是**降级**，不是崩溃 —— 关掉这条路以前从没被走到过）')
    print('  （503 不算崩：它带 `reason: db-off`，前端据此显示「已关闭」而不是「尚未构建」）')

    # 反向：真的给了库就必须一切正常（不许把「关掉」修成「永远关」）
    tmp = tempfile.mkdtemp(prefix='probe_vocab_')
    try:
        p = os.path.join(tmp, 'vocab_user.db')
        vocab_sync.set_db_path(p)
        r = c.get('/api/vocab/status')
        ok_on = (r.status_code == 200 and r.get_json().get('enabled') is True)
        print('  反向约束：给了真实库之后 `/api/vocab/status`.enabled = %r（必须 True）'
              % (r.get_json().get('enabled'),))
        r = c.post('/api/vocab/auth/register', json={'name': 'probe_x', 'pass': 'abcd'})
        print('  反向约束：注册 = %d（必须 200 且真建库）' % r.status_code)
        ok_on = ok_on and r.status_code == 200
    finally:
        try:
            vocab_sync.set_db_path(db_switch.OFF)   # 收尾也指回「关闭」，绝不指回生产库
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    print('  反向往回切：%s' % ('✅ 开得回来' if ok_on else '❌ 开不回来（修过头了）'))
    return len(boom), ok_on


# ====================================================================== D
def d_family_db():
    head('D. `--family-db off` 端到端：状态接口说什么、数据接口给什么')
    import word_family as wf
    from web_api import app
    c = app.test_client()

    wf.set_family_db(db_switch.OFF)
    st = c.get('/api/word-family/status')
    print('  `set_family_db(OFF)` 之后：')
    print('    /api/word-family/status → %d' % st.status_code)
    body = st.get_json() if st.status_code == 200 else {}
    print('      ready = %r  db = %r' % (body.get('ready'), body.get('db')))
    r = c.get('/api/word-family/dictionary')
    print('    /api/word-family/dictionary → %d' % r.status_code)

    # 旧二态下 OFF 是个字符串，`if not _FAMILY_DB` 判不出来 → 会去连一个叫 off 的文件
    print('    词族库状态 = %r（旧二态下这里会是字符串 \'off\'，`not _FAMILY_DB` 判不出关闭）'
          % (_state(wf, 'family_db_path', '_FAMILY_DB'),))

    # 反向：回到**真实默认库**（这一步不能用 `set(None)` 代替 ——
    # 本进程没跑过 `main()`，`None` 在旧二态里就是「关」，
    # 用它做反向约束会得出「关掉了才对」的假结论）。
    real = os.path.join(ROOT, 'data', 'word_family.db')
    wf.set_family_db(real)
    st2 = c.get('/api/word-family/status')
    b2 = st2.get_json() if st2.status_code == 200 else {}
    print('  反向约束：指向真库 `data/word_family.db` 之后 ready = %r（必须 True）'
          % (b2.get('ready'),))
    return body.get('db'), b2.get('ready')


# ====================================================================== E
def e_zipf_half_off():
    head('E. `--wordfreq-db off` 的**半关**：主接口关了，词族排序还在用吗')
    import word_family as wf
    import zipf as zipf_q
    from web_api import app
    c = app.test_client()

    zipf_q.set_wordfreq_db(db_switch.OFF)
    wf.set_zipf_db(db_switch.OFF)   # V11.72 之后：两边直传同一个 OFF（以前这里传 None）
    print('  主接口侧：`zipf.db_path()` = %r（V11.60 已修，这里是 None = 关）'
          % (zipf_q.db_path(),))
    print('  词族侧：词频库状态 = %r（None = 关）'
          % (_state(wf, 'zipf_db_path', '_ZIPF_DB'),))

    st = c.get('/api/word-family/status').get_json()
    print('-' * 78)
    print('  词族状态接口现在报：')
    print('    zipf_db        = %r' % (st.get('zipf_db'),))
    print('    zipf_available = %r' % (st.get('zipf_available'),))
    print('    zipf_words     = %r' % (st.get('zipf_words'),))
    lie = (st.get('zipf_available') is True)
    print('-' * 78)
    if lie:
        print('  ❌ **半关 + 谎报**：用户写了 `--wordfreq-db off`，主接口确实关了，')
        print('     但词族的 `/status` 仍报 `zipf_available: True`、还报出词表行数 ——')
        print('     因为 `zpath = _ZIPF_DB or _default_zipf_db()` 把关闭又变回了默认路径。')
    else:
        print('  ✅ 关得干净：词族也不再报词频可用。')

    # 排序是否还在用？`get_words(path=None)` 会回落到 `zipf.db_path()`（=None）→ 不可用
    res = zipf_q.get_words(['the'], path=None)
    print('  `zipf.get_words([\'the\'], path=None)` → available = %r（主接口侧确实是关的）'
          % (res.get('available'),))
    # 反向约束：`None` = 回到默认，两个库都必须**重新可用**（别把「关掉」修成「永远关」）
    zipf_q.set_wordfreq_db(None)
    wf.set_zipf_db(None)
    st2 = c.get('/api/word-family/status').get_json()
    print('  反向约束：`set_zipf_db(None)` 之后 zipf_db = %r（必须回到默认路径）'
          % (st2.get('zipf_db'),))
    print('              zipf_available = %r（必须 True）' % (st2.get('zipf_available'),))
    return lie, st.get('zipf_db')


# ====================================================================== F
def f_default_paths():
    head('F. 默认路径字面：`web_api.py` 里还剩几份「第二份清单」')
    src = read(WEB_API)
    hits = [(i, l.strip()) for i, l in enumerate(src.split('\n'), 1)
            if re.search(r"os\.path\.join\(_PROJECT_ROOT,\s*'data',\s*'[a-z_]+\.db'\)", l)]
    for i, t in hits:
        print('  :%-5d %s' % (i, t[:100]))
    print('-' * 78)
    print('**查询模块之外**还写死的默认库路径：**%d 处**（铁律 1：默认值只许有一处）'
          % len(hits))
    return len(hits)


def main():
    print('小库开关残余缺口量测（V11.72）—— 只读，不写任何库')
    n_off = a_source_shape()
    n_missing = b_coverage()
    n_500, rev_ok = c_user_db()
    fam_db, fam_ready = d_family_db()
    lie, zpath = e_zipf_half_off()
    n_paths = f_default_paths()

    head('结论')
    print('  ① 唯一实现之外自己比较 `off`：**%d 处**（目标 0）' % n_off)
    print('  ② 没走 `db_switch.resolve()` 的开关：**%d 个**（目标 0）' % n_missing)
    print('  ③ `--user-db off` 之后崩掉的路由：**%d 条**（目标 0）；反向往回切 %s'
          % (n_500, '✅' if rev_ok else '❌'))
    print('  ④ `--family-db off` 之后 `status.db` = %r（目标 None，不是默认路径）' % (fam_db,))
    print('  ⑤ `--wordfreq-db off` 之后词族仍报词频可用：%s（目标 False）'
          % ('❌ 是' if lie else '✅ 否'))
    print('  ⑥ `web_api.py` 里多余的默认路径：**%d 处**（目标 0）' % n_paths)
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
