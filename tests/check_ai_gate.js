/**
 * check_ai_gate.js —— 「内存不足时禁用本地模型」的前端门禁（V11.81 第 2/5 项）
 *
 * 为什么不靠浏览器截图验：
 *   这段逻辑在**弹窗里**，弹窗默认关着。用 `--dump-dom` 截图必须先点一下 ⚙️，
 *   而无头浏览器点不动；靠人眼点一次又不构成回归。所以这里直接把
 *   `ai-settings-module.js` 装进 vm，用假的 `Vue` / `AIConfigAPI` 跑它的 computed。
 *
 * 三条判据：
 *   1. `sys === null`（还没拉到 / 拉失败）→ **允许**本地模型。
 *      「检测不出来」不等于「配置不够」，锁死门禁会把正常用户挡在门外。
 *   2. `local_ai_allowed === false` → 禁用，且原因文案里带真实内存数字。
 *   3. 禁用时「本地 Ollama」必须从预设下拉里消失（留着能选却不能用的项更困惑）。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_ai_gate.js
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const SRC = path.join(ROOT, 'frontend', 'vue_latest', 'js', 'ai-settings-module.js');

let pass = 0;
let fail = 0;

function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

// ---- 最小 Vue 替身：模块只用到 Vue.computed ----
const sandbox = {
    window: {},
    console: console,
    Vue: {
        computed: function (fn) {
            return {
                get value() { return fn(); }
            };
        }
    },
    // 模块里只在「点按钮」时才用这两个，构造期不会调
    AIConfigAPI: {
        getConfig: function () { return { then: function () { return { catch: function () {}, finally: function () {} }; }, catch: function () {}, finally: function () {} }; },
        saveConfig: function () { return { then: function () { return { catch: function () {}, finally: function () {} }; }, catch: function () {}, finally: function () {} }; }
    }
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(SRC, 'utf8'), sandbox, { filename: SRC });

if (typeof sandbox.window.createAISettingsModule !== 'function') {
    console.log('!! 模块没有导出 window.createAISettingsModule，后面的断言无从谈起');
    process.exit(1);
}

function makeModule(sys) {
    const ctx = {
        aiSettings: {
            open: false, loading: false, saving: false, testing: false, clearing: false,
            mode: 'auto', modeSource: '', preset: 'local-ollama',
            localBase: '', localModel: '', onlineBase: '', onlineModel: '',
            apiKey: '', keySet: false, configPath: '', status: null,
            testChain: [], testApplied: false, msg: '', msgErr: false,
            sys: sys
        }
    };
    return sandbox.window.createAISettingsModule(ctx);
}

// ---- 1) 还没拿到系统信息：允许 ----
(function () {
    const m = makeModule(null);
    ok(m.localAiAllowed.value === true,
        '§1.1 sys = null 时 localAiAllowed 为 true（拿不到 ≠ 不够）');
    ok(m.aiPresetsAvailable.value.some(function (p) { return p.id === 'local-ollama'; }),
        '§1.2 sys = null 时预设里仍有本地 Ollama');
    ok(m.localAiReason.value === '',
        '§1.3 sys = null 时不显示「内存不足」的提示');
})();

// ---- 2) 内存够：允许 ----
(function () {
    const m = makeModule({ local_ai_allowed: true, total_gb: 63.9, min_local_ai_gb: 16, reason: '' });
    ok(m.localAiAllowed.value === true, '§2.1 内存足够时允许本地模型');
    ok(m.localAiReason.value === '', '§2.2 内存足够时没有警告文案');
})();

// ---- 3) 内存不足：禁用 + 说原因 + 预设去掉 ----
(function () {
    const reason = '当前机器物理内存 8.0 GB，低于本地大模型建议的 16 GB。请使用在线 AI 或「无 AI」模式；其余查词功能不受影响。';
    const m = makeModule({ local_ai_allowed: false, total_gb: 8.0, min_local_ai_gb: 16, reason: reason });
    ok(m.localAiAllowed.value === false, '§3.1 local_ai_allowed=false 时禁用本地模型');
    ok(m.localAiReason.value.indexOf('8.0') >= 0,
        '§3.2 原因文案里带真实内存数字（8.0）');
    ok(m.localAiReason.value.indexOf('16') >= 0,
        '§3.3 原因文案里带建议阈值（16）—— 数字由后端给，不是前端写死');
    const ids = m.aiPresetsAvailable.value.map(function (p) { return p.id; });
    ok(ids.indexOf('local-ollama') < 0,
        '§3.4 禁用时「本地 Ollama」从预设列表消失（' + ids.join(',') + '）');
    // ⚠️ aiPresets 是**普通数组**（模块 return 的是 PRESETS 本身），
    //    只有 aiPresetsAvailable 是 computed —— 两者取值方式不同，别一律写 .value。
    ok(ids.length === m.aiPresets.length - 1,
        '§3.5 只少了本地那一条（' + ids.length + ' / ' + m.aiPresets.length + '）');
    // 其余预设必须还在 —— 别把在线服务也一起藏了
    ok(ids.indexOf('deepseek') >= 0, '§3.6 在线预设（deepseek）仍在列表里');
})();

console.log('');
console.log('PASS ' + pass + '  FAIL ' + fail);
process.exit(fail === 0 ? 0 : 1);
