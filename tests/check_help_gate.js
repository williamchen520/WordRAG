/**
 * check_help_gate.js —— 帮助页的状态机与「不许编造」判据（V11.81 第 4/5 项）
 *
 * 为什么不靠浏览器截图验：
 *   帮助页里最要命的一条是**路径是对的**（用户照着去翻日志）。截图只能证明
 *   「有字」，证明不了「这个字是后端给的而不是写死的」。所以这里把
 *   `help-module.js` 装进 vm，用假的 `SysInfoAPI` 把「后端给什么」捏在手里，
 *   再反过来检查界面上出现的就是那一个值。
 *
 * 六条判据：
 *   1. 打开才读、读到就缓存（反复开关不刷服务端日志）。
 *   2. 路径**真的来自后端**：假后端给一个明显假的路径，界面上就得是那个假路径。
 *   3. 读不到时**不编**：显示「读不到」，不留空、不回落成 `%LOCALAPPDATA%`。
 *   4. 「打开文件夹」只送键；非法键**不发请求**。
 *   5. FAQ 三条（API Key / 日志 / 本地模型）必须在，且正文里的路径/原因被替换成真值。
 *   6. 「打开 AI 设置」是转手，不是自己改配置（关帮助 → 调 ctx.openAISettings）。
 *
 * 退出码 0 = 全过；1 = 有失败。
 * 用法：node tests/check_help_gate.js
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.dirname(__dirname);
const SRC = path.join(ROOT, 'frontend', 'vue_latest', 'js', 'help-module.js');

let pass = 0;
let fail = 0;

function ok(cond, msg) {
    if (cond) { pass += 1; console.log('  PASS  ' + msg); }
    else { fail += 1; console.log('  FAIL  ' + msg); }
}

// 假后端：每个用例换一次
const api = { get: null, openFolder: null, calls: { get: 0, folder: [] } };

const sandbox = {
    window: {},
    console: console,
    Vue: {
        computed: function (fn) { return { get value() { return fn(); } }; }
    },
    SysInfoAPI: {
        get: function () {
            api.calls.get += 1;
            return api.get();
        },
        openFolder: function (which) {
            api.calls.folder.push(which);
            return api.openFolder(which);
        }
    }
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(SRC, 'utf8'), sandbox, { filename: SRC });

if (typeof sandbox.window.createHelpModule !== 'function') {
    console.log('!! 模块没有导出 window.createHelpModule，后面的断言无从谈起');
    process.exit(1);
}

// 假的后端返回：路径故意长得不像任何真实目录，才能证明界面上的字是从这里来的
const FAKE = {
    os: { platform: 'win32', major: 10, build: 19045, ok: true,
          text: 'Windows 10.0 build 19045', min_build: 10240 },
    mem: { total_gb: 7.5, min_local_ai_gb: 16, local_ai_allowed: false,
           reason: '当前机器物理内存 7.5 GB，低于本地大模型建议的 16 GB。' },
    frozen: true,
    paths: {
        user_dir: 'X:\\FAKE_USER_DIR',
        log_dir: 'X:\\FAKE_LOG_DIR',
        data_root: 'X:\\FAKE_DATA_ROOT',
        resource_root: 'X:\\FAKE_RESOURCE',
        crash_log: 'X:\\FAKE_LOG_DIR\\crash.log'
    }
};

function makeModule(extra) {
    const ctx = {
        help: {
            open: false, openFaq: '', loading: false, sys: null, err: '',
            folderBusy: '', folderMsg: '', folderErr: false
        },
        openAISettings: function () { ctx._aiOpened = (ctx._aiOpened || 0) + 1; },
        _aiOpened: 0
    };
    Object.assign(ctx, extra || {});
    const mod = sandbox.window.createHelpModule(ctx);
    mod._ctx = ctx;
    return mod;
}

function flush() {
    return new Promise(function (r) { setTimeout(r, 0); })
        .then(function () { return new Promise(function (r) { setTimeout(r, 0); }); })
        .then(function () { return new Promise(function (r) { setTimeout(r, 0); }); });
}

function envValue(mod, key) {
    const rows = mod.helpEnvRows.value;
    for (let i = 0; i < rows.length; i += 1) {
        if (rows[i].k === key) return rows[i].v;
    }
    return null;
}

function faqItem(mod, id) {
    const list = mod.helpFaq.value;
    for (let i = 0; i < list.length; i += 1) {
        if (list[i].id === id) return list[i];
    }
    return null;
}

(async function main() {
    api.get = function () { return Promise.resolve(JSON.parse(JSON.stringify(FAKE))); };
    api.openFolder = function (w) { return Promise.resolve({ ok: true, path: 'X:\\FAKE_DIR_' + w }); };

    // ---- 1) 打开才读；读到就缓存 ----
    {
        api.calls.get = 0;
        const m = makeModule();
        ok(api.calls.get === 0, '§1.1 仅仅创建模块**不发请求**（帮助页关着时不能打接口）');
        ok(m.help.sys === null, '§1.2 sys 初值 null（模板据此区分「没读过」与「空对象」）');
        m.openHelp();
        await flush();
        ok(m.help.open === true, '§1.3 openHelp() 打开弹窗');
        ok(api.calls.get === 1, '§1.4 打开时读一次 /api/sysinfo（实际 ' + api.calls.get + ' 次）');
        m.closeHelp();
        m.openHelp();
        await flush();
        ok(api.calls.get === 1, '§1.5 再打开走缓存，不再发请求（仍是 ' + api.calls.get + ' 次）');
        m.refreshHelpSys();
        await flush();
        ok(api.calls.get === 2, '§1.6 「↻ 刷新」才强制重读（' + api.calls.get + ' 次）');
    }

    // ---- 2) 路径真的来自后端 ----
    {
        const m = makeModule();
        m.openHelp();
        await flush();
        ok(envValue(m, '词库目录') === FAKE.paths.data_root,
            '§2.1 词库目录 = 后端给的 data_root（' + envValue(m, '词库目录') + '）');
        ok(envValue(m, '日志目录') === FAKE.paths.log_dir, '§2.2 日志目录来自后端');
        ok(envValue(m, '崩溃日志') === FAKE.paths.crash_log, '§2.3 崩溃日志路径来自后端');
        ok(envValue(m, '用户数据') === FAKE.paths.user_dir, '§2.4 用户数据目录来自后端');
        const all = JSON.stringify(m.helpEnvRows.value);
        ok(all.indexOf('%LOCALAPPDATA%') < 0 && all.indexOf('%APPDATA%') < 0,
            '§2.5 界面上没有写死的环境变量路径（打包后可改道，写死就等于指错路）');
        ok(envValue(m, '物理内存') === '7.5 GB',
            '§2.6 内存是后端数字（7.5 GB），前端不自己算');
        ok(envValue(m, '操作系统') === FAKE.os.text, '§2.7 系统版本用后端原话');
        ok(envValue(m, '运行方式') === '安装版（打包）', '§2.8 frozen=true → 显示安装版');
    }

    // ---- 3) 读不到时不编 ----
    {
        api.get = function () { return Promise.reject(new Error('ECONNREFUSED')); };
        const m = makeModule();
        m.openHelp();
        await flush();
        ok(m.help.sys === null, '§3.1 请求失败时 sys 保持 null（宁可没有，不要假数据）');
        ok(m.help.err.length > 0 && m.help.err.indexOf('ECONNREFUSED') >= 0,
            '§3.2 错误原因原样带出来（' + m.help.err.slice(0, 40) + '…）');
        ok(m.helpEnvRows.value.length === 0,
            '§3.3 没有数据就**不渲染环境表**（空表比假路径更难误导）');
        const item = faqItem(m, 'crash');
        const text = item.paras.join('\n');
        ok(text.indexOf('读不到') >= 0,
            '§3.4 FAQ 里的路径占位显示「读不到」，不是空白也不是假路径');
        ok(text.indexOf('X:\\FAKE') < 0, '§3.5 此时不会出现任何像路径的东西');
        api.get = function () { return Promise.resolve(JSON.parse(JSON.stringify(FAKE))); };
    }

    // ---- 4) 打开文件夹：只送键 ----
    {
        const m = makeModule();
        m.openHelp();
        await flush();
        api.calls.folder.length = 0;
        m.openHelpFolder('log');
        await flush();
        ok(api.calls.folder.length === 1 && api.calls.folder[0] === 'log',
            '§4.1 只把键（log）送给后端，不送路径');
        ok(m.help.folderMsg.indexOf('X:\\FAKE_DIR_log') >= 0,
            '§4.2 成功时把后端回的路径显示出来');
        ok(m.help.folderErr === false, '§4.3 成功时不标红');

        api.calls.folder.length = 0;
        m.openHelpFolder('../etc');
        await flush();
        ok(api.calls.folder.length === 0,
            '§4.4 非法键**一个请求都不发**（纵深第一道，后端还会再挡一次）');
        ok(m.help.folderErr === true && m.help.folderMsg.indexOf('只能打开') >= 0,
            '§4.5 并且把「只允许哪几个键」说清楚');
    }

    // ---- 5) 打开文件夹失败：原因不吞 ----
    {
        const m = makeModule();
        m.openHelp();
        await flush();
        api.openFolder = function () { return Promise.reject(new Error('目录不存在：X:\\nope')); };
        m.openHelpFolder('data');
        await flush();
        ok(m.help.folderErr === true, '§5.1 失败时标红');
        ok(m.help.folderMsg.indexOf('目录不存在') >= 0,
            '§5.2 后端的中文原因原样显示（' + m.help.folderMsg.slice(0, 30) + '…）');
        ok(m.help.folderBusy === '', '§5.3 结束时清掉 busy（否则按钮永远禁用）');
        api.openFolder = function (w) { return Promise.resolve({ ok: true, path: 'X:\\FAKE_DIR_' + w }); };
    }

    // ---- 6) FAQ 三条必在，且 token 被替换 ----
    {
        const m = makeModule();
        m.openHelp();
        await flush();
        const list = m.helpFaq.value;
        ok(m.helpFaqCount.value === list.length && list.length >= 7,
            '§6.1 共 ' + list.length + ' 条 FAQ，与 helpFaqCount 一致');

        const apikey = faqItem(m, 'apikey');
        const crash = faqItem(m, 'crash');
        const localai = faqItem(m, 'localai');
        ok(!!apikey && apikey.q.indexOf('API Key') >= 0, '§6.2 有「怎么填 API Key」');
        ok(!!crash && crash.q.indexOf('日志') >= 0, '§6.3 有「闪退看哪日志」');
        ok(!!localai && localai.q.indexOf('本地模型') >= 0, '§6.4 有「本地模型为何用不了」');

        const crashText = crash.paras.join('\n');
        ok(crashText.indexOf(FAKE.paths.crash_log) >= 0,
            '§6.5 崩溃日志那条正文里是后端给的真路径');
        const localText = localai.paras.join('\n');
        ok(localText.indexOf(FAKE.mem.reason) >= 0,
            '§6.6 本地模型那条正文里是后端给的原话（阈值不自己写）');
        ok(localText.indexOf('{{') < 0 && crashText.indexOf('{{') < 0,
            '§6.7 没有漏替换的 {{token}} 直接露给用户');

        ok(apikey.actions.length === 1 && apikey.actions[0].kind === 'ai',
            '§6.8 「怎么填 API Key」给了一个「打开 AI 设置」的按钮');
        const crashActions = crash.actions.map(function (a) { return a.which; });
        ok(crashActions.indexOf('log') >= 0, '§6.9 「闪退」那条给的是 log 目录');
    }

    // ---- 7) 跳转 / 折叠 / 关闭 ----
    {
        const m = makeModule();
        m.openHelp('crash');
        await flush();
        ok(m.help.openFaq === 'crash', '§7.1 openHelp("crash") 直接展开那一条（从别处跳过来用）');
        ok(faqItem(m, 'crash').open === true, '§7.2 item.open 与 openFaq 一致（模板据此展开）');
        m.toggleHelpFaq('apikey');
        ok(m.help.openFaq === 'apikey', '§7.3 点另一条会切过去（单开手风琴）');
        m.toggleHelpFaq('apikey');
        ok(m.help.openFaq === '', '§7.4 再点同一条收起');

        m.help.folderMsg = '残留';
        m.help.folderErr = true;
        m.closeHelp();
        ok(m.help.open === false && m.help.folderMsg === '' && m.help.folderErr === false,
            '§7.5 关闭时清掉上一次的提示（不然下次打开会看到旧消息）');
    }

    // ---- 8) 「打开 AI 设置」是转手，不是自己改 ----
    {
        const m = makeModule();
        m.openHelp();
        await flush();
        m.helpOpenAISettings();
        ok(m._ctx._aiOpened === 1, '§8.1 调了 ctx.openAISettings 一次');
        ok(m.help.open === false, '§8.2 并先关掉帮助页（不要两层弹窗叠着）');
        ok(m.help.sys !== null, '§8.3 关帮助不清缓存（再打开不用重新读）');

        const bare = makeModule({ openAISettings: undefined });
        bare.openHelp();
        await flush();
        bare.helpOpenAISettings();
        ok(bare.help.open === true && bare.help.folderErr === true,
            '§8.4 没有 AI 设置模块时**不静默失败**：留在帮助页并说明原因');
    }

    console.log('');
    console.log('PASS ' + pass + '  FAIL ' + fail);
    process.exit(fail === 0 ? 0 : 1);
})();
