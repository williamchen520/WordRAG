'use strict';
/*
 * tests/_js_sandbox.js —— JS 守卫的 vm 沙盒构造器（唯一入口）。
 *
 * 为什么不让每个守卫自己写 `{ window: {}, console: console }`：
 *   那样"沙盒里有什么"这件事就有 13 份副本。前端模块在**加载期**多用一个全局，
 *   13 个地方就得同时改；漏一个不会有任何提示 —— 守卫在第一个断言之前崩掉，
 *   输出的却是"0 PASS"，看起来像判据写错了。V11.128 的 `Vue.ref(...)` 就是这么
 *   打红 7 个守卫的（V11.130 修）。
 *
 * 用法：
 *   const sandbox = require('./_js_sandbox')({ Math: Math, JSON: JSON });
 *   vm.createContext(sandbox);
 *
 * 需要定制桩行为（收集 onMounted / 抓 createApp 的 options）时：
 *   require('./_js_sandbox')({ vueHooks: { onCreateApp: (o) => { captured = o; } } })
 */

var makeVue = require('./_vue_stub');

module.exports = function makeSandbox(extra) {
    extra = Object.assign({}, extra || {});
    var vueHooks = extra.vueHooks || null;
    delete extra.vueHooks;

    var base = {
        window: {},
        console: console,
        // 桩固定在这里给，不给调用方选择 —— 沙盒里没有 Vue 就是加载期崩溃，
        // 而崩溃会被误读成"判据失效"，正是本文件要根治的那种失败。
        Vue: makeVue(vueHooks)
    };
    return Object.assign(base, extra);
};
