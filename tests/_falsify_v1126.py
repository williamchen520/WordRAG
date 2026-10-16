# -*- coding: utf-8 -*-
"""V11.26 假绿检验：把每一处修复逐个改坏，确认第 18 节**真的会失败**。

「测试通过」本身不构成证据 —— 测试可能根本没碰到那条路径（17 节就踩过一次：
watch 桩写错导致所有依赖 watch 的用例永远绿）。所以每处修复都要证明：
改坏它 -> 断言立刻红 -> 还原后 md5 与改坏前逐字节一致。

V11.27 起本文件同时充当**共用驱动器**（run_checks / FILES），
tests/_falsify_v1127.py 直接复用，不抄第二份。

用法：python tests/_falsify_v1126.py
"""
import hashlib
import os
import signal
import subprocess
import sys

ROOT = 'F:/etymology-rag'
NODE = 'C:/Users/chenwei/.workbuddy/binaries/node/versions/22.22.2-6/node.exe'
PY = ROOT + '/venv_rag/Scripts/python.exe'
FILES = {
    'utils': ROOT + '/frontend/vue_latest/js/utils.js',
    'app': ROOT + '/frontend/vue_latest/js/app.js',
    'vocab': ROOT + '/frontend/vue_latest/js/vocab-module-v2.js',
    'sync': ROOT + '/frontend/vue_latest/js/vocab-sync.js',
    # V11.27 用到的（_falsify_v1127.py 复用这份表与驱动器）
    'cloze': ROOT + '/frontend/vue_latest/js/cloze-module.js',
    'quiz': ROOT + '/frontend/vue_latest/js/quiz-module.js',
    'anki': ROOT + '/frontend/vue_latest/js/anki-module.js',
    # V11.28：词族判定（后端）与词族 UI（_falsify_v1128.py 用）
    'family': ROOT + '/web_service/word_family.py',
    'fammod': ROOT + '/frontend/vue_latest/js/family-module.js',
}


def md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def run_suite():
    r = subprocess.run([NODE, 'tests/verify_frontend_headless.js'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def run_py_family_suite():
    """跑 Python 侧的词族回归（test_word_family.py）。

    V11.28 起假绿检验要覆盖**后端**，而原来的驱动器只会跑 node 无头 harness ——
    所以把「跑哪套」抽成参数，而不是抄一份新驱动器（抄第二份必然分叉）。
    """
    r = subprocess.run([PY, 'tests/test_word_family.py'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


CHECKS = [
    (
        'A 撤掉 readStoreJson 的「字典」形态判断',
        'utils',
        """            if (!isPlainObject(parsed)) {
                backupCorruptStore(bak, raw, key, '期望字典，实际是' + storeShapeName(parsed));
                return { status: 'bad-shape', value: {}, raw: raw };
            }
""",
        """            // （假绿检验：故意撤掉形态判断，数组会原样塞进状态）
""",
        'FAIL 数组形态应被换成空字典再启动',
    ),
    (
        'B 搜索历史改回裸 JSON.parse（V11.26 前的写法）',
        'app',
        """        var historyRead = readStoreJson('vue_demo_history', 'array', 'vue_demo_history__bak');
        var searchHistory = ref(historyRead.value);
""",
        """        var historyRead = {
            status: 'ok',
            value: JSON.parse(localStorage.getItem('vue_demo_history') || '[]')
        };
        var searchHistory = ref(historyRead.value);
""",
        'FAIL 历史坏 JSON 让 setup 抛错',
    ),
    (
        'C 撤掉单条记录的字段归一（history / reviewCount / mastered）',
        'vocab',
        """            var rc = Number(w.reviewCount);
            w.reviewCount = (isFinite(rc) && rc >= 0) ? rc : 0;
            if (!Array.isArray(w.history)) w.history = [];
            // 注意不能用 !!/Boolean 一刀切：字符串 'false' 和 '0' 都是真值，
            // 会把「没掌握」算成「已掌握」，而掌握率又直接喂给报告页。
            if (typeof w.mastered !== 'boolean') {
                w.mastered = (w.mastered === true || w.mastered === 1 || w.mastered === 'true');
            }
""",
        """            // （假绿检验：故意撤掉字段归一）
""",
        'FAIL history 不是数组时复习直接抛错',
    ),
    (
        'D 撤掉 settings 的值级校验（只留顶层形态）',
        'vocab',
        """            if (typeof raw.stage === 'string' && raw.stage.trim()) out.stage = raw.stage;
            ['wordsPerDay', 'streak', 'totalReviews'].forEach(function(k) {
                if (typeof raw[k] === 'number' && isFinite(raw[k])) out[k] = raw[k];
            });
""",
        """            // （假绿检验：故意不校验值，脏值直接盖上去）
            Object.assign(out, raw);
""",
        'FAIL wordsPerDay 是字符串应落回默认 30',
    ),
    (
        'E 撤掉「写不进去」的界面提示',
        'vocab',
        """            if (!okWords || !okDecks || !okSettings) {
                addNotice('⚠️ 本地保存失败（浏览器存储空间已满或被禁用）。' +
                    '刚做的改动只在这个页面里有效，刷新就会丢 —— 建议先导出词表备份。');
                return false;
            }
""",
        """            if (!okWords || !okDecks || !okSettings) {
                // （假绿检验：故意不提示）
                return false;
            }
""",
        'FAIL 没存住却没有任何提示',
    ),
    (
        'F 撤掉云端响应的形态校验（第三个入口）',
        'sync',
        """                if (!isPlainObject(data.words) || !isPlainObject(data.decks)) {
                    throw new Error('云端返回的数据形态不对（words/decks 应为字典，实际是 ' +
                        storeShapeName(data.words) + '/' + storeShapeName(data.decks) + '），已保留本地数据');
                }
""",
        """                // （假绿检验：故意撤掉云端形态校验，服务端给 [] 就覆盖本地）
""",
        'FAIL 云端返回数组，把本地单词本覆盖成了数组',
    ),
]


# 正在被「改坏」的那份文件的原始字节。信号处理与 finally 都靠它还原。
_INFLIGHT = {'path': None, 'data': None}


def _restore_inflight():
    if _INFLIGHT['path'] is not None and _INFLIGHT['data'] is not None:
        try:
            with open(_INFLIGHT['path'], 'wb') as f:
                f.write(_INFLIGHT['data'])
        except Exception:
            pass
        _INFLIGHT['path'] = None
        _INFLIGHT['data'] = None


def _on_signal(signum, frame):
    """被 kill / Ctrl-C 打断时也必须把文件还原。

    为什么非要有这个：`try/finally` 只挡得住 Python 异常，**挡不住 SIGTERM** ——
    进程被直接终止，finally 不会执行，仓库就停在「改坏」的状态里。
    V11.27 真踩过：脚本被超时杀掉，`anki-module.js` 少了两行守卫
    （`if (isCloze) rows = [];` 与 `if (!rows.length) return '';`），
    而此后无头回归**照样是绿的** —— 直到假绿检验自己报「找不到要改坏的片段」才暴露。
    """
    _restore_inflight()
    sys.stderr.write('\n[假绿检验] 收到信号 %s，已还原在改的文件后退出。\n' % signum)
    os._exit(2)


def _install_signal_handlers():
    for name in ('SIGTERM', 'SIGINT', 'SIGBREAK'):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, _on_signal)
            except (ValueError, OSError):
                pass


def run_checks(checks, files, label, runner=None, red_marker='=== 无头运行时验证：发现问题'):
    """驱动器（各版检验共用一份实现 —— 抄第二遍必然分叉）。

    runner：跑哪套回归。默认 node 无头 harness；后端那几项传 run_py_family_suite。
    red_marker：整套报红的标志串（只用于打印观测，判定仍看退出码 + 命中断言）。

    返回 0 = 全部命中，1 = 有问题。
    """
    runner = runner or run_suite
    _install_signal_handlers()

    # 先做**完整预检**再动任何文件：任何一条片段对不上就整体不跑。
    # 否则会「改坏前几条、后面才发现脚本过时」，把工作副本停在半坏状态。
    staleness = []
    for name, target, old, _new, _expect in checks:
        path = files[target]
        text = open(path, 'rb').read().decode('utf-8').replace('\r\n', '\n')
        if old not in text:
            staleness.append(name)
    if staleness:
        print('预检未通过：以下 %d 项在源码里找不到要改坏的片段（脚本已过时，未改动任何文件）：'
              % len(staleness))
        for name in staleness:
            print('  - ' + name)
        print('\n%s假绿检验有问题：%d 项（未执行）' % (label, len(staleness)))
        return 1

    problems = 0
    for name, target, old, new, expect in checks:
        path = files[target]
        original = open(path, 'rb').read()
        before = md5(path)
        text = original.decode('utf-8')
        # app.js 是 CRLF、其余 JS 是 LF（仓库里就这现状，见 AGENTS §6）。
        # 按行匹配前必须先统一换行，否则「片段找不到」会被误当成「测试脚本过时」。
        crlf = '\r\n' in text
        norm = text.replace('\r\n', '\n')
        patched = norm.replace(old, new, 1)
        if crlf:
            patched = patched.replace('\n', '\r\n')
        _INFLIGHT['path'] = path
        _INFLIGHT['data'] = original
        try:
            with open(path, 'wb') as f:
                f.write(patched.encode('utf-8'))
            code, out = runner()
            hit = expect in out
            other_fail = red_marker in out
            print('  %s %s' % ('HIT ' if (code != 0 and hit) else 'MISS', name))
            print('       退出码=%d 命中预期断言=%s 整体报红=%s' % (code, hit, other_fail))
            if not (code != 0 and hit):
                problems += 1
                line = [l for l in out.splitlines() if 'FAIL' in l][:3]
                print('       !! 假绿：改坏了测试却没过 -> ' + ' / '.join(line))
        finally:
            with open(path, 'wb') as f:
                f.write(original)
            _INFLIGHT['path'] = None
            _INFLIGHT['data'] = None
            after = md5(path)
            print('       还原 md5 %s %s' % (before, '一致' if before == after else '**不一致**'))
            if before != after:
                problems += 1

    print('\n%s假绿检验%s（%d 项）' % (
        label, '全部命中' if problems == 0 else '有问题：%d 项' % problems, len(checks)))
    return 1 if problems else 0


def main():
    return run_checks(CHECKS, FILES, 'V11.26 ')


if __name__ == '__main__':
    sys.exit(main())
