/**
 * check_consent_gate.js —— 首次启动免责声明的状态机（V11.81 第 3/5 项）
 *
 * 为什么不靠浏览器截图验：
 *   遮罩只在**第一次启动**出现（consent.json 写过就不再出现），而且它压住
 *   整个页面 —— 用 `--dump-dom` 验一次就得先把真实用户目录里的 consent.json
 *   删掉再装回去，这种「验一次要动用户数据」的测试不算回归。
 *   所以这里把 `consent-module.js` 装进 vm，用假的 `Vue` / `ConsentAPI` /
 *   `localStorage` 直接把状态机跑一遍。
 *
 * 五条判据：
 *   1. **显示是 fail-closed**：后端说 `needs_consent:true`、或者根本读不到，
 *      都必须弹（条款必须先看见）。
 *   2. **记录是 fail-open**：写盘失败 / 请求失败时，**不许假装成功**
 *      （`needs` 仍为 true，并把原因说出来），但同时放出「仍然进入」那条显式路径，
 *      否则用户会被一个永远关不掉的弹窗锁在门外。
 *   3. **没勾选不许进**（`acceptConsent()` 直接拒，且不发请求）。
 *   4. **成功才关**，并把 localStorage 里那条「待补写」清掉。
 *   5. **上次点了同意但没写成** → 这次先放行再补写，不重复拦人。
 *
 * 另有 §6–§11（商店文案、显式放行、滚动提示等）与 §12（V11.120：挂载前那一帧
 * 不许把 `{{ }}` 原文画出来 —— 用户实测的「先一段乱码再跳过去」就是它）。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_consent_gate.js
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const SRC = path.join(ROOT, 'frontend', 'vue_latest', 'js', 'consent-module.js');

let pass = 0;
let fail = 0;

function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

const store = {};
const api = {};          // 每个用例换一次，模块里通过 sandbox.ConsentAPI 转调

const sandbox = {
    window: {
        localStorage: {
            getItem: function (k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
            setItem: function (k, v) { store[k] = String(v); },
            removeItem: function (k) { delete store[k]; }
        }
    },
    console: console,
    Vue: {
        computed: function (fn) {
            return { get value() { return fn(); } };
        }
    },
    ConsentAPI: {
        getFirstRun: function () { return api.getFirstRun(); },
        accept: function () { return api.accept(); }
    }
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(SRC, 'utf8'), sandbox, { filename: SRC });

if (typeof sandbox.window.createConsentModule !== 'function') {
    console.log('!! 模块没有导出 window.createConsentModule，后面的断言无从谈起');
    process.exit(1);
}

function makeModule() {
    const ctx = {
        consent: {
            needs: false, docVersion: '', acceptedAt: '',
            agreed: false, saving: false, error: '', overridable: false, moreBelow: false
        }
    };
    return sandbox.window.createConsentModule(ctx);
}

// 让 then/catch/finally 的链条跑完（模块内部是 Promise，不能同步断言）
function flush() {
    return new Promise(function (r) { setTimeout(r, 0); }).then(function () {
        return new Promise(function (r) { setTimeout(r, 0); });
    }).then(function () {
        return new Promise(function (r) { setTimeout(r, 0); });
    });
}

const LS_KEY = 'etymology.consent.pending';

(async function main() {
    // ---- 1) 后端说要弹 ----
    api.getFirstRun = function () {
        return Promise.resolve({ needs_consent: true, doc_version: '1.0', accepted_at: '' });
    };
    api.accept = function () { return Promise.resolve({ ok: true, persisted: true }); };
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        ok(m.consent.needs === true, '§1.1 needs_consent=true → 弹遮罩');
        ok(m.consent.docVersion === '1.0', '§1.2 版本号来自后端（1.0）');
        ok(m.consentCanEnter.value === false, '§1.3 没勾选时「进入」不可点');
    }

    // ---- 2) 后端说不用弹（已同意过同一版）----
    api.getFirstRun = function () {
        return Promise.resolve({ needs_consent: false, doc_version: '1.0', accepted_at: '2026-10-21T05:00:00' });
    };
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        ok(m.consent.needs === false, '§2.1 needs_consent=false → 不弹');
        ok(m.consent.acceptedAt === '2026-10-21T05:00:00', '§2.2 记住上次同意时间（只显示，不参与判断）');
    }

    // ---- 3) 后端读不到：照样弹（fail-closed）----
    api.getFirstRun = function () { return Promise.reject(new Error('ECONNREFUSED')); };
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        ok(m.consent.needs === true, '§3.1 后端读不到时**仍然弹**（条款必须先看见）');
        ok(m.consent.error === '', '§3.2 读不到不报错（还没到「同意」那一步，别先吓人）');
    }

    // ---- 4) 没勾选就点「进入」：拒绝，且不发请求 ----
    api.getFirstRun = function () {
        return Promise.resolve({ needs_consent: true, doc_version: '1.0' });
    };
    let acceptCalls = 0;
    api.accept = function () { acceptCalls += 1; return Promise.resolve({ ok: true, persisted: true }); };
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        m.acceptConsent();
        await flush();
        ok(acceptCalls === 0, '§4.1 没勾选时**不发请求**（前端先挡一道）');
        ok(m.consent.needs === true, '§4.2 没勾选时遮罩不动');
        ok(m.consent.error.length > 0, '§4.3 给出原因（' + m.consent.error + '）');
    }

    // ---- 5) 勾选 + 写盘成功 → 关掉，清掉待补写 ----
    store[LS_KEY] = '1.0';        // 假装之前留过一条
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        // 上面这条会命中「上次没写成 → 先放行再补写」，因此 needs 已经是 false
        ok(m.consent.needs === false, '§5.1 有待补写记录时先放行（不重复拦人）');
        ok(acceptCalls === 1, '§5.2 并且**自动补写**一次（acceptCalls=' + acceptCalls + '）');
        ok(!(LS_KEY in store), '§5.3 补写成功后清掉 localStorage 里的待补写');
    }

    // ---- 6) 勾选 + 后端 200 但 persisted:false → 不许假装成功 ----
    delete store[LS_KEY];         // 每个用例都从「没有待补写」开始，否则会走 §5 那条路
    api.getFirstRun = function () {
        return Promise.resolve({ needs_consent: true, doc_version: '1.0' });
    };
    api.accept = function () {
        return Promise.resolve({ ok: true, persisted: false, error: '写入失败：PermissionError: [Errno 13]' });
    };
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        m.consent.agreed = true;
        m.acceptConsent();
        await flush();
        ok(m.consent.needs === true,
            '§6.1 没写进磁盘时**不关遮罩**（200 不等于成功）');
        ok(m.consent.overridable === true, '§6.2 放出「仍然进入（本次不记录）」');
        ok(m.consent.error.indexOf('PermissionError') >= 0,
            '§6.3 后端给的原因原样带出来（不吞）');
        ok(store[LS_KEY] === '1.0', '§6.4 localStorage 记下待补写版本');
        ok(m.consentCanEnter.value === true, '§6.5 勾选后「进入」可点（可以再试一次）');
    }

    // ---- 7) 请求直接失败（后端没起来）→ 同样不假装成功 ----
    delete store[LS_KEY];         // 上一节失败时留下的待补写会让我们走「自动放行」，那是另一条用例
    api.accept = function () { return Promise.reject(new Error('Failed to fetch')); };
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        m.consent.agreed = true;
        m.acceptConsent();
        await flush();
        ok(m.consent.needs === true, '§7.1 请求失败时不关遮罩');
        ok(m.consent.overridable === true, '§7.2 同样给出「仍然进入」这条路（不许把人锁死）');
        ok(m.consent.error.indexOf('记录失败') >= 0, '§7.3 错误文案说清楚是"记录失败"');
    }

    // ---- 8) 显式放行：关掉遮罩 + 本地记一笔 ----
    delete store[LS_KEY];
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        m.consent.agreed = true;
        m.acceptConsent(true);          // 模板里「仍然进入」按钮走的就是这个分支
        await flush();
        ok(m.consent.needs === false, '§8.1 显式放行后遮罩关闭');
        ok(m.consent.error === '', '§8.2 放行后不再挂错误');
        ok(store[LS_KEY] === '1.0', '§8.3 本地记下版本（下次启动会自动补写）');
    }

    // ---- 9) 显式放行也要先勾选（放行的是"记录"，不是"同意"）----
    delete store[LS_KEY];
    {
        const m = makeModule();
        m.loadConsent();
        await flush();
        m.consent.agreed = false;
        m.acceptConsent(true);
        await flush();
        ok(m.consent.needs === true, '§9.1 没勾选时连「仍然进入」也不放行（那是对记录放行，不是对条款放行）');
    }

    // ---- 10) 条款正文包含商店版必须写明的四件事 ----
    {
        const m = makeModule();
        const text = JSON.stringify(m.consentSections);
        ok(text.indexOf('gitee.com/williamsucas/etymology-rag') >= 0,
            '§10.1 正文含开源地址');
        ok(text.indexOf('一键安装') >= 0, '§10.2 正文说明「商店版只提供一键安装的便利」');
        ok(text.indexOf('一对一技术支持') >= 0, '§10.3 正文说明「不含一对一技术指导」');
        ok(text.indexOf('API Key') >= 0 && text.indexOf('费用') >= 0,
            '§10.4 正文说明「在线 API Key 与费用自理」');
        ok(text.indexOf('AGPL-3.0') >= 0, '§10.5 正文写明 AGPL-3.0');
    }

    // ---- 11) V11.113：「下面还有条款」提示（正文比可视区高时）----
    //  实测（CDP 量 1366×768）：`.consent-body` clientHeight 427 / scrollHeight 944
    //  —— 最后两段（含免责）在折叠线以下，正文还在一句话中间被切断。
    console.log('');
    console.log('== 11) 「下面还有条款」提示 ==');
    {
        const m0 = makeModule();
        ok(typeof m0.consentIsAtBottom === 'function', '§11.1 导出了纯函数 consentIsAtBottom');
        ok(typeof m0.onConsentScroll === 'function', '§11.2 导出了 onConsentScroll');

        const atBottom = m0.consentIsAtBottom;
        ok(atBottom(0, 400, 300) === true, '§11.3 内容比容器矮（不用滚）→ 算到底');
        ok(atBottom(0, 400, 944) === false, '§11.4 顶部（0/427/944）→ 不算到底');
        ok(atBottom(544, 400, 944) === true, '§11.5 正好滚到底 → 算到底');
        ok(atBottom(543, 400, 944) === true, '§11.6 差 1px（浏览器取整）也算到底');
        ok(atBottom(500, 400, 944) === false, '§11.7 差 44px → 不算到底');
        ok(atBottom(undefined, 400, 944) === true && atBottom(0, NaN, 944) === true,
            '§11.8 参数不合法 → 算到底（宁可不提示，也不显示假提示）');

        // onConsentScroll 真的会改 moreBelow
        const m1 = makeModule();
        m1.consent.moreBelow = true;
        m1.onConsentScroll({ target: { scrollTop: 544, clientHeight: 400, scrollHeight: 944 } });
        ok(m1.consent.moreBelow === false, '§11.9 滚到底 → moreBelow 变 false（提示自己消失）');
        m1.onConsentScroll({ target: { scrollTop: 0, clientHeight: 400, scrollHeight: 944 } });
        ok(m1.consent.moreBelow === true, '§11.10 滚回顶部 → moreBelow 变 true');
        m1.onConsentScroll({});
        ok(m1.consent.moreBelow === true, '§11.11 没有 target 时不崩、也不乱改');

        // loadConsent 说「要弹」时，先把提示打开
        api.getFirstRun = function () {
            return Promise.resolve({ needs_consent: true, doc_version: '1.1', accepted_at: '' });
        };
        const m2 = makeModule();
        m2.loadConsent();
        await flush();
        ok(m2.consent.needs === true && m2.consent.moreBelow === true,
            '§11.12 弹窗出现时先假定「下面还有」（一滚到底就撤）');

        // 模板与样式：接线三连（否则提示条根本不存在）
        const tpl = fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'index.html'), 'utf8');
        const css = fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'css', 'style.css'), 'utf8');
        ok(tpl.indexOf('@scroll="onConsentScroll($event)"') > 0, '§11.13 模板给 .consent-body 绑了 @scroll');
        ok(tpl.indexOf('class="consent-more"') > 0 && tpl.indexOf('consent.moreBelow') > 0,
            '§11.14 模板里有提示条，且由 consent.moreBelow 控制');
        ok(tpl.indexOf('consentSections.length') > 0, '§11.15 提示条上写出「共 N 段」（数字不写死）');
        ok(css.indexOf('.consent-more') > 0 && css.indexOf('position: absolute') > 0,
            '§11.16 样式里提示条是绝对定位（不跟着正文滚走）');
        ok(css.indexOf('.consent-bodywrap') > 0 && css.indexOf('min-height: 0') > 0,
            '§11.17 正文包了 wrap + min-height:0（列向 flex 子项不压到内容以下就滚不动）');

        // V11.121：提示条压在正文最后一行上，看着像「字叠字」（用户实测截图）。
        // 判据要判**两个数**，只判「有没有 gradient」不够 —— 原来的 62% 就是有 gradient 却无效。
        // ⚠️ 别用 `'...%s' % x` 拼消息：JS 的 `%` 是取模，不是 Python 的格式化 → 消息会变成 NaN。
        const moreBlock = (css.match(/\.consent-more\s*\{([^}]*)\}/) || [null, ''])[1];
        const mPad = /padding:\s*(\d+)px\s+\d+px\s+\d+px/.exec(moreBlock);
        ok(!!mPad && parseInt(mPad[1], 10) >= 12,
            '§11.18 提示条 padding-top ≥ 12px（把文字推离正文，写的是 '
            + (mPad ? mPad[1] + 'px' : '没找到 padding') + '）');
        // 注意：渐变里有 rgba(255, 255, 255, 0)，用 [^)]* 会在第一个 ) 处断掉 ——
        // 按「同一个 background 声明里出现两个色标」判，不跨 ; 号。
        ok(/background:[^;]*#ffffff\s+4[0-5]%[^;]*#ffffff\s+100%/.test(moreBlock),
            '§11.19 衬底在 42%~45% 就变实白并保持到 100%（文字不落在半透明段上）');
    }

    // ---- 12) V11.120：Vue 挂载前的那一帧不许把原文画出来 ----
    //  症状（用户实测，2026-10-23）：「点图标 → 浏览器打开 → 先显示一段乱码，然后跳过去」。
    //  那一帧是这样的：`{{ sec.title }}` / `{{ para }}` / `{{ consentSaving ? … }}` 全是原文，
    //  外加上三个本该 v-if 藏起来的遮罩（AI 设置 / 帮助 / 免责声明）**同时**显示。
    //  原因是模板 in-DOM：浏览器解析完就画，Vue 挂载在后面。
    //  判据不是「加了 v-cloak 没有」（那只判形状），而是：
    //    ① 遮罩/`{{ }}` 的容器必须**在 #app 里面**（#app 是唯一被隐藏的那个）；
    //    ② 隐藏用的是 visibility 而不是 display（不然启动画面翻不出来）；
    //    ③ 启动画面自己得能被翻出来（漏了 → 用户看到纯紫屏，等于「卡住了」）。
    console.log('');
    console.log('== 12) 挂载前不许画原文（v-cloak） ==');
    {
        const tpl = fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'index.html'), 'utf8');
        const css = fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'css', 'style.css'), 'utf8');

        const appAt = tpl.indexOf('id="app"');
        ok(appAt > 0, '§12.1 模板里有 #app');
        ok(/id="app"[^>]*\bv-cloak\b/.test(tpl),
            '§12.2 #app 标签上带 v-cloak（挂载时由 Vue 自己删掉）');

        // ① 所有 `{{` 都必须在 #app 之后 —— 否则那一段不受 cloak 保护，照样会闪
        //    （比之前先剥掉 HTML 注释：注释里的 `{{ sec.title }}` 是为说明问题写的，不渲染）
        const tplNoComment = tpl.replace(/<!--[\s\S]*?-->/g, '');
        const firstMustache = tplNoComment.indexOf('{{');
        const appAtNC = tplNoComment.indexOf('id="app"');
        ok(firstMustache > 0 && firstMustache > appAtNC,
            '§12.3 模板里每个 `{{ }}` 都在 #app 内部（cloak 只保护 #app）');

        // ② 遮罩也在 #app 里面
        const maskAt = tpl.indexOf('class="consent-mask"');
        ok(maskAt > appAt, '§12.4 免责声明遮罩在 #app 内部');

        // ③ 样式：必须真的把 #app 藏起来，且隐藏方式允许子元素翻出来
        ok(/#app\[v-cloak\]\s*\{[^}]*visibility:\s*hidden/.test(css),
            '§12.5 CSS 用 `visibility: hidden` 藏 #app（不是 display:none —— 子元素翻不出来）');
        ok(!/#app\[v-cloak\]\s*\{[^}]*display:\s*none/.test(css),
            '§12.6 没有把 #app[v-cloak] 写成 display:none');

        // ④ 启动画面：存在、在 #app 里、cloak 期间被翻出来
        ok(tpl.indexOf('class="boot-splash"') > appAt,
            '§12.7 启动画面在 #app 内部（靠父级的 hidden 才轮得到它接管这一帧）');
        ok(/\.boot-splash\s*\{[^}]*display:\s*none/.test(css),
            '§12.8 启动画面默认不显示（挂载后它必须消失）');
        ok(/#app\[v-cloak\]\s+\.boot-splash\s*\{[^}]*display:\s*flex[^}]*visibility:\s*visible/.test(css),
            '§12.9 cloak 期间启动画面翻出来（display:flex + visibility:visible）');

        // ⑤ 不许用「延时删属性」代替 —— 冷启动那段时间不是常数
        const jsAll = ['app.js', 'consent-module.js']
            .map((f) => fs.readFileSync(path.join(ROOT, 'frontend', 'vue_latest', 'js', f), 'utf8'))
            .join('\n');
        ok(!/removeAttribute\(\s*['"]v-cloak['"]\s*\)/.test(jsAll),
            '§12.10 没有用 JS 手动删 v-cloak（交给 Vue，且不写死延时）');
    }

    console.log('');
    console.log('PASS ' + pass + '  FAIL ' + fail);
    process.exit(fail === 0 ? 0 : 1);
})();
