#!/usr/bin/env python3
"""
test_console_safety.py —— 控制台输出编码回归测试（V11.16，修复 P1）

为什么需要这个测试
------------------
P1「服务启动即崩」是个**只在特定输出环境下才复现**的缺陷：

- stdout 是真实控制台时，Windows 上 Python 用 UTF-8 → 一切正常，看不出问题
- stdout 是**重定向的文件/管道**时，Python 退回 locale 编码（本机 cp1252）
  → 中文和 emoji 的 print() 抛 UnicodeEncodeError

所以测试**必须**把子进程的 stdout/stderr 指向真实文件句柄，并且
清掉 PYTHONIOENCODING、关掉 UTF-8 模式，才能忠实复现。

被修的缺陷（案发现场 web_service/ai_helper.py:load_variant_rules）：
    try:
        ...
        print(f"✅ 已加载形态变化规则：{n} 个分类槽")   # ← UnicodeEncodeError
    except Exception as e:
        print(f"⚠️ 加载形态变化规则失败：{e}")          # ← 处理器自己也抛
        self.variant_rules = None
第一次报错被捕获后，异常处理器二次抛出 → 没有任何降级路径 →
异常逃出 AIHelper.__init__ → 逃出 main() → web 服务启动即死。

用法：
    & f:/etymology-rag/venv_rag/Scripts/python.exe tests/test_console_safety.py
退出码：0 = 全通过（含跳过）；1 = 有用例失败
"""

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.join(ROOT, 'web_service')
RULES = os.path.join(ROOT, 'rules', 'morpheme_variant_rules.json')
PY = sys.executable

_RESULTS = []


def check(status, name, detail=''):
    """status: 'PASS' / 'FAIL' / 'SKIP'"""
    _RESULTS.append((status, name, detail))
    print('  [%s] %s%s' % (status, name, ('  -> ' + str(detail)) if detail else ''))


def run_child(code, tag, hostile=True):
    """
    在子进程里跑 code，stdout/stderr 指向**真实文件句柄**。

    hostile=True 时清掉 PYTHONIOENCODING 并设 PYTHONUTF8=0，
    让 Python 退回 locale 编码（复现缺陷的关键）。

    Returns: (returncode, stdout_bytes, stderr_bytes)
    """
    out_path = os.path.join(_TMP, 'child_%s.out' % tag)
    err_path = os.path.join(_TMP, 'child_%s.err' % tag)

    env = dict(os.environ)
    if hostile:
        env.pop('PYTHONIOENCODING', None)
        env['PYTHONUTF8'] = '0'

    with open(out_path, 'wb') as fo, open(err_path, 'wb') as fe:
        # 传文件对象 = 子进程拿到真实文件句柄（不是控制台、不是 PowerShell 管道）
        proc = subprocess.run([PY, '-c', code], cwd=WS, stdout=fo, stderr=fe, env=env)

    with open(out_path, 'rb') as fo, open(err_path, 'rb') as fe:
        return proc.returncode, fo.read(), fe.read()


def decode(b):
    """尽量用 UTF-8 解码；失败则返回带标记的替代文本。"""
    try:
        return b.decode('utf-8')
    except UnicodeDecodeError:
        return '<非 UTF-8 字节> ' + repr(b[:200])


def main():
    global _TMP
    _TMP = tempfile.mkdtemp(prefix='wb_console_test_')

    print('=' * 70)
    print('控制台输出编码回归测试（V11.16 / P1）')
    print('=' * 70)
    print('Python   : %s' % PY)
    print('工作目录 : %s' % WS)
    print('临时目录 : %s' % _TMP)
    print('规则文件 : %s' % ('存在' if os.path.exists(RULES) else '缺失!'))

    # ----------------------------------------------------------------
    # T1 环境有效性：确认这个测试环境**真的能**暴露该类缺陷
    #    如果本机 locale 本身就是 UTF-8，那这个缺陷不会复现，
    #    测试环境就是"假绿"，必须标 SKIP 而不是假装通过。
    # ----------------------------------------------------------------
    print('\n[T1] 环境有效性检查（未做防护时，重定向下 print 中文/emoji 应当失败）')
    rc, out, err = run_child("print('\\u2705 \\u4e2d\\u6587')", 't1')
    env_is_hostile = (rc != 0)
    if not env_is_hostile:
        check('SKIP', '本机 locale 已是 UTF-8，缺陷不复现，后续编码断言自动跳过',
              'exit=%d out=%s' % (rc, decode(out).strip()[:40]))
    else:
        check('PASS', '测试环境有效：无防护的 print 确实抛 UnicodeEncodeError',
              'exit=%d' % rc)

    # ----------------------------------------------------------------
    # T2 修复生效：真实崩溃路径（构造 AIHelper + 加载规则）
    # ----------------------------------------------------------------
    print('\n[T2] 修复生效：真实崩溃路径在重定向下必须成功启动')
    code = (
        "import sys\n"
        "from ai_helper import AIHelper\n"
        "a = AIHelper(db_path='dummy.db', variant_rules_path=r'%s')\n"
        "assert a.variant_rules is not None, 'rules not loaded'\n"
        "print('INIT_OK')\n" % RULES
    )
    rc, out, err = run_child(code, 't2')
    text = decode(out)
    detail = 'exit=%d | %s' % (rc, text.strip().replace('\n', ' / ')[:90])
    if rc != 0:
        check('FAIL', 'AIHelper 重定向下启动失败', detail + ' | stderr=' + decode(err).strip()[-160:])
    elif 'INIT_OK' not in text:
        check('FAIL', '进程活着但没走到 INIT_OK', detail)
    elif env_is_hostile and '已加载形态变化规则' not in text:
        check('FAIL', '日志里没有"已加载形态变化规则"', detail)
    else:
        check('PASS', 'AIHelper 重定向下启动成功，规则已加载', detail)

    # ----------------------------------------------------------------
    # T3 日志编码：重定向写出的日志必须是可读 UTF-8（中文不能丢）
    # ----------------------------------------------------------------
    print('\n[T3] 重定向日志编码：应为合法 UTF-8 且中文可读')
    if not env_is_hostile:
        check('SKIP', '环境非 cp1252，编码断言无意义')
    else:
        try:
            raw = None
            # 重新取一次原始字节（T2 的结果）
            rc2, raw, _ = run_child(code, 't3')
            decoded = raw.decode('utf-8')
            if '已加载形态变化规则' in decoded and '\u2705' in decoded:
                check('PASS', '日志是合法 UTF-8，中文与 emoji 完整保留', decoded.strip()[:70])
            else:
                check('FAIL', '日志内容不符（中文或 emoji 丢失）', decoded.strip()[:90])
        except UnicodeDecodeError as e:
            check('FAIL', '日志不是合法 UTF-8', str(e))

    # ----------------------------------------------------------------
    # T4 降级路径：规则文件缺失/损坏时，必须降级而不是崩
    #    这正是 CodeBuddy 指出的"完全没有降级路径"那一点
    # ----------------------------------------------------------------
    print('\n[T4] 降级路径：规则文件不存在时不应崩溃，只降级')
    missing = os.path.join(_TMP, 'no_such_rules.json')
    code = (
        "from ai_helper import AIHelper\n"
        "a = AIHelper(db_path='dummy.db', variant_rules_path=r'%s')\n"
        "assert a.variant_rules is None, 'should degrade to None'\n"
        "print('DEGRADED_OK')\n" % missing
    )
    rc, out, err = run_child(code, 't4')
    text = decode(out)
    detail = 'exit=%d | %s' % (rc, text.strip().replace('\n', ' / ')[:90])
    if rc != 0:
        check('FAIL', '规则缺失时进程崩溃（降级路径失效）', detail + ' | stderr=' + decode(err).strip()[-160:])
    elif 'DEGRADED_OK' not in text:
        check('FAIL', '没走到降级分支', detail)
    elif '加载形态变化规则失败' not in text:
        check('FAIL', '降级了但没有打出告警日志', detail)
    else:
        check('PASS', '规则缺失时正确降级（variant_rules=None + 告警日志）', detail)

    # ----------------------------------------------------------------
    # T5 safe_print 保险：即使 stdout 被强设成 cp1252:strict 也不抛
    # ----------------------------------------------------------------
    print('\n[T5] safe_print 保险：stdout 强设 cp1252 也绝不抛异常')
    code = (
        "import io, sys\n"
        "sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='cp1252', errors='strict')\n"
        "from console_io import safe_print\n"
        "safe_print('\\u2705 \\u4e2d\\u6587 \\u26a0\\ufe0f')\n"
        "safe_print('\\\\u2705 \\\\u4e2d\\\\u6587')\n"   # 纯 ASCII，必定成功
        "print('SAFE_OK')\n"
    )
    rc, out, err = run_child(code, 't5')
    text = decode(out)
    if rc != 0:
        check('FAIL', 'safe_print 仍抛异常', 'exit=%d stderr=%s' % (rc, decode(err).strip()[-160:]))
    elif 'SAFE_OK' not in text:
        check('FAIL', 'safe_print 后续代码未执行', text.strip()[:80])
    else:
        check('PASS', 'safe_print 在 cp1252 下未抛异常，后续代码正常执行',
              text.strip().replace('\n', ' / ')[:80])

    # ----------------------------------------------------------------
    # T6 整服务可导入：确认防护在 web_api 侧也生效
    # ----------------------------------------------------------------
    print('\n[T6] web_api 重定向下可正常导入')
    code = (
        "import web_api\n"
        "print('IMPORT_OK', web_api.API_VERSION)\n"
    )
    rc, out, err = run_child(code, 't6')
    text = decode(out)
    if rc != 0:
        check('FAIL', 'import web_api 失败', 'exit=%d stderr=%s' % (rc, decode(err).strip()[-200:]))
    elif 'IMPORT_OK' not in text:
        check('FAIL', '导入成功但未打印版本', text.strip()[:80])
    else:
        check('PASS', 'web_api 可导入', text.strip().replace('\n', ' / ')[:80])

    # ----------------------------------------------------------------
    # 汇总
    # ----------------------------------------------------------------
    shutil.rmtree(_TMP, ignore_errors=True)

    n_pass = sum(1 for s, _, _ in _RESULTS if s == 'PASS')
    n_fail = sum(1 for s, _, _ in _RESULTS if s == 'FAIL')
    n_skip = sum(1 for s, _, _ in _RESULTS if s == 'SKIP')

    print('\n' + '=' * 70)
    print('结果：%d 通过 / %d 失败 / %d 跳过' % (n_pass, n_fail, n_skip))
    print('=' * 70)
    return 1 if n_fail else 0


if __name__ == '__main__':
    sys.exit(main())
