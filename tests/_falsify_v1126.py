# -*- coding: utf-8 -*-
"""V11.26 假绿检验：把每一处修复逐个改坏，确认第 18 节**真的会失败**。

「测试通过」本身不构成证据 —— 测试可能根本没碰到那条路径（17 节就踩过一次：
watch 桩写错导致所有依赖 watch 的用例永远绿）。所以每处修复都要证明：
改坏它 -> 断言立刻红 -> 还原后 md5 与改坏前逐字节一致。

用法：python tests/_falsify_v1126.py
"""
import hashlib
import subprocess
import sys

ROOT = 'F:/etymology-rag'
NODE = 'C:/Users/chenwei/.workbuddy/binaries/node/versions/22.22.2-6/node.exe'
FILES = {
    'utils': ROOT + '/frontend/vue_latest/js/utils.js',
    'app': ROOT + '/frontend/vue_latest/js/app.js',
    'vocab': ROOT + '/frontend/vue_latest/js/vocab-module-v2.js',
    'sync': ROOT + '/frontend/vue_latest/js/vocab-sync.js',
}


def md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def run_suite():
    r = subprocess.run([NODE, 'tests/verify_frontend_headless.js'],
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


def main():
    problems = 0
    for name, target, old, new, expect in CHECKS:
        path = FILES[target]
        original = open(path, 'rb').read()
        before = md5(path)
        text = original.decode('utf-8')
        # app.js 是 CRLF、其余 JS 是 LF（仓库里就这现状，见 AGENTS §6）。
        # 按行匹配前必须先统一换行，否则「片段找不到」会被误当成「测试脚本过时」。
        crlf = '\r\n' in text
        norm = text.replace('\r\n', '\n')
        if old not in norm:
            print('  SKIP %s —— 找不到要改坏的片段（脚本已过时）' % name)
            problems += 1
            continue
        patched = norm.replace(old, new, 1)
        if crlf:
            patched = patched.replace('\n', '\r\n')
        try:
            with open(path, 'wb') as f:
                f.write(patched.encode('utf-8'))
            code, out = run_suite()
            hit = expect in out
            other_fail = '=== 无头运行时验证：发现问题' in out
            print('  %s %s' % ('HIT ' if (code != 0 and hit) else 'MISS', name))
            print('       退出码=%d 命中预期断言=%s 整体报红=%s' % (code, hit, other_fail))
            if not (code != 0 and hit):
                problems += 1
                line = [l for l in out.splitlines() if 'FAIL' in l][:3]
                print('       !! 假绿：改坏了测试却没过 -> ' + ' / '.join(line))
        finally:
            with open(path, 'wb') as f:
                f.write(original)
            after = md5(path)
            print('       还原 md5 %s %s' % (before, '一致' if before == after else '**不一致**'))
            if before != after:
                problems += 1

    print('\n假绿检验%s（%d 项）' % ('全部命中' if problems == 0 else '有问题：%d 项' % problems, len(CHECKS)))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
