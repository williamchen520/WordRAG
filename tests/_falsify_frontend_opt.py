"""_falsify_frontend_opt.py —— V11.128 四项前端优化的假绿自证

为什么要有这个脚本（不是"再写一遍测试"）：
  V11.128 的四项改动都**不会在运行期报错**，只会静默退化：
    ① 类名写了但 CSS 没有 → 元素退化成浏览器原生外观（界面上"看起来有点怪"，不报错）；
    ② 可点击 div/span 没 tabindex → 键盘用户按 Tab 跳过去，什么都不发生；
    ③ 模板里的 O(N) 函数没被 computed 包住 → 只是慢，功能全对（最难发现的一类）；
    ④ 模块自己 fetch → 只是多一份 `_json`，请求照样成功。
  所以每条判据都必须证明"**变异之后它会红**"。守着自己绿、改坏了也绿 = 假绿。

做法：把源码改坏一点 → 跑对应守卫 → 断言它变红 → 还原。
每一条变异都写清「为什么这样改才叫坏」——只改注释或改格式不算。

用法（仓库根目录）：
    python tests/_falsify_frontend_opt.py            # 全部
    python tests/_falsify_frontend_opt.py --only A,C
退出码 0 = 每条变异都被抓住（脚本通过）；1 = 有变异逃过了判据。
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(ROOT, 'frontend', 'vue_latest')
PY = sys.executable
NODE = 'node'


def path(*parts):
    return os.path.join(*parts)


def run(cmd, cwd=None):
    """跑一条命令，返回 (rc, 输出尾巴)。"""
    p = subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    return p.returncode, out


class Mutant(object):
    """临时改坏一个文件，跑守卫，再还原。

    用字节读写：这些文件大多是 CRLF，用文本模式写会把整文件换行冲平，
    那样"变红"可能来自换行差异而不是我们要验的判据。
    """

    def __init__(self, rel, old, new, label, expect_count=1):
        self.rel = rel
        self.old = old
        self.new = new
        self.label = label
        self.expect_count = expect_count
        self.backup = None

    def __enter__(self):
        full = path(ROOT, self.rel)
        self.backup = open(full, 'rb').read()
        crlf = self.backup.count(b'\r\n') > 0 and \
            self.backup.count(b'\n') == self.backup.count(b'\r\n')
        o = self.old.encode('utf-8')
        n = self.new.encode('utf-8')
        if crlf:
            o = o.replace(b'\n', b'\r\n')
            n = n.replace(b'\n', b'\r\n')
        cnt = self.backup.count(o)
        # expect_count=None 表示"全部替换，至少要有一处" —— 类名可能在注释里也被提到，
        # 硬写次数会让"我后来在文档注释里多写了一次"变成变异失败。
        if self.expect_count is None:
            if cnt < 1:
                self.__exit__(None, None, None)
                raise AssertionError('%s：锚点一处都没命中\n%s' % (self.rel, self.old[:120]))
        elif cnt != self.expect_count:
            self.__exit__(None, None, None)
            raise AssertionError('%s：锚点命中 %d 次（要求 %d）\n%s'
                                 % (self.rel, cnt, self.expect_count, self.old[:120]))
        open(full, 'wb').write(self.backup.replace(o, n))
        return self

    def __exit__(self, *exc):
        if self.backup is not None:
            open(path(ROOT, self.rel), 'wb').write(self.backup)
            self.backup = None
        return False


def guard_styles():
    return run([PY, 'tests/check_frontend_styles.py'])


def guard_frontend_arch():
    return run([PY, 'tests/check_frontend_architecture.py'])


def guard_backend_arch():
    return run([PY, 'tests/check_architecture.py'])


def guard_headless():
    return run([NODE, 'tests/verify_frontend_headless.js'])


def guard_word_gate():
    return run([PY, 'tests/check_frontend_word_gate.py'])


CASES = []


def case(code, why, mutant, guard, red_hint):
    CASES.append((code, why, mutant, guard, red_hint))


# ---------------------------------------------------------------- ① 样式归属
case('A',
     '把 `.confusable-btn` 的所有规则改名 → 模板里的 class 失去样式（"看着有、其实没样式"）',
     # 必须改**全部**：只改基础规则时 `:hover` / `:disabled` 仍定义了同名类，
     # 判据看到的仍然是"有定义" —— 那种变异改不坏，自然也不会红（我第一版就是这么漏的）。
     Mutant('frontend/vue_latest/css/style.css',
            '.confusable-btn',
            '.confusable-btnRENAMED',
            'style.css 改类名（全部）',
            expect_count=None),
     guard_styles,
     '§1.2')

case('B',
     '把 `.etymology-story-close` 的规则全部塞进注释 → 若判据不剥注释，会以为它还有定义'
     '（`check_schema_contract` SC-05 的同错两次）',
     Mutant('frontend/vue_latest/css/style.css',
            '.etymology-story-close',
            '/* .etymology-story-close */',
            'style.css 把定义注释掉（全部）',
            expect_count=None),
     guard_styles,
     '§1.2')

# ---------------------------------------------------------------- ② 键盘可达
case('C',
     '把易混词 chip 的 v-press 去掉 → 它退回"只能用鼠标点"，键盘 Tab 不到',
     Mutant('frontend/vue_latest/index.html',
            'v-press @click="quickSearch(it.word)"',
            '@click="quickSearch(it.word)"',
            'index.html 摘掉一处 v-press'),
     guard_headless,
     '全部带 v-press')

case('D',
     '空格不 preventDefault → 按空格同时滚动页面，焦点跑掉（能激活但用不了）',
     Mutant('frontend/vue_latest/js/utils.js',
            "if (e.key !== 'Enter') e.preventDefault();",
            "if (e.key !== 'Enter') { /* preventDefault 被拿掉 */ }",
            'utils.js 去掉空格防滚动'),
     guard_headless,
     '空格 preventDefault')

# ---------------------------------------------------------------- ③ computed
case('E',
     '拿掉 computed 里的 todayRef.value → 依赖断了，应用开着过夜仍显示昨天的计划',
     Mutant('frontend/vue_latest/js/plan-module.js',
            '        todayRef.value;          // 只建立依赖：跨天时 ticker 改它 → 本 computed 失效\n',
            '',
            'plan-module.js 去掉 todayRef 依赖'),
     guard_headless,
     '读了 todayRef')

case('F',
     '把 getVocabStats 改成每次直接重算（绕过 computed）→ 模板 10 次调用又变成 10 次全表扫描',
     Mutant('frontend/vue_latest/js/vocab-module-v2.js',
            '        var getVocabStats = function() { return vocabStatsComputed.value; };',
            '        var getVocabStats = function() { return buildVocabStats(); };',
            'vocab-module-v2.js 绕过 computed'),
     guard_headless,
     '真的在读 vocabStatsComputed.value')

# ---------------------------------------------------------------- ④ HTTP 收口
case('G',
     '在模块里直接 fetch（且用 `var url=` 写法 —— 码图会整条略过它，只有源码直扫能看见）',
     Mutant('frontend/vue_latest/js/ecdict-module.js',
            '    var loadEcdict = function(word) {',
            "    var __probe = function() { var url = '/api/probe'; return fetch(url); };\n"
            '    var loadEcdict = function(word) {',
            'ecdict-module.js 直连 fetch'),
     guard_frontend_arch,
     'unique_exit:fetch')

case('H',
     '同上，但验后端守卫那一路（它读的是 architecture/codegraph.json 里的前端 fetch 段）',
     Mutant('frontend/vue_latest/js/wordnet-module.js',
            '    var loadWordnet = function(word) {',
            "    var __probe = function() { return fetch('/api/probe'); };\n"
            '    var loadWordnet = function(word) {',
            'wordnet-module.js 直连 fetch'),
     guard_backend_arch,
     'ARCH-012 / unique_exit:fetch')

# ---------------------------------------------------------------- ⑤ 换词门的接线
case('I',
     '删掉词网面板的门 → 换词后新响应回来前，面板里照旧显示上一个词的义项'
     '（computed 取值是对的，但没接到渲染上，等于没写）',
     Mutant('frontend/vue_latest/index.html',
            '                                <template v-else-if="wordnetMatchesWord">\n',
            '',
            'index.html 摘掉词网的 template 门'),
     guard_word_gate,
     'wordnetMatchesWord')

case('J',
     '把 ECDICT 的门名写成 true（门还在，但永远开着）→ 门变成了摆设，串台照旧',
     Mutant('frontend/vue_latest/index.html',
            '<template v-else-if="ecdictMatchesWord">',
            '<template v-else-if="true">',
            'index.html 把 ECDICT 的门改成永真'),
     guard_word_gate,
     'ecdictMatchesWord')


def main(argv):
    only = None
    if '--only' in argv:
        only = set(x.strip().upper() for x in argv[argv.index('--only') + 1].split(',') if x.strip())

    print('前端四项优化的假绿自证（V11.128）  仓库：%s' % os.path.basename(ROOT))
    print('每条：改坏源码 → 跑守卫 → 断言变红 → 还原')
    print('=' * 78)

    missed = []
    for code, why, mut, guard, hint in CASES:
        if only and code not in only:
            continue
        print('')
        print('[%s] %s' % (code, why))
        try:
            with mut:
                rc, out = guard()
        except AssertionError as exc:
            print('  ✗ 变异没能施加：%s' % exc)
            missed.append(code)
            continue

        if rc != 0:
            # 命中：确认是**我们要的那条判据**红的，而不是它崩在别处
            hit = hint.split()[0] in out or hint in out
            print('  HIT   变异后守卫变红（rc=%d）%s' % (rc, '' if hit else
                  '  ⚠ 但输出里没看到「%s」—— 可能是崩在别处，请人工确认' % hint))
            if not hit:
                tail = [l for l in out.splitlines() if 'FAIL' in l or 'WARN' in l or 'block 违规' in l]
                for l in tail[:4]:
                    print('         %s' % l.strip())
        else:
            print('  MISS  变异后守卫**仍然全绿** —— 这条判据是假的，必须修')
            missed.append(code)

    print('')
    print('=' * 78)
    total = len([c for c in CASES if not only or c[0] in only])
    print('%s  命中 %d / %d' % ('PASS' if not missed else 'FAIL', total - len(missed), total))
    if missed:
        print('逃过的变异：%s' % ', '.join(missed))
    print('=' * 78)
    return 0 if not missed else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
