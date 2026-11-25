'use strict';
/*
 * tests/_vue_stub.js —— 全仓唯一一份 Vue 桩。
 *
 * 为什么要有这个文件（V11.130）：
 *   JS 守卫用 vm 沙盒加载前端的 constants.js / utils.js，而 utils.js 在
 *   **模块加载期**就会执行 `Vue.ref(getTodayStr())`（V11.128 加的跨天信号）。
 *   沙盒里没有 Vue，7 个守卫在第一个断言跑之前就 ReferenceError 崩掉：
 *       check_graph_center / _legend / _tip / _variants
 *       check_radial_categories / _demo / _graph
 *   它们的"失败"看起来像判据失效（靶子报 0/5 MISS），实际是守卫根本没启动。
 *
 *   根因不是"忘了加个键"，是**桩有两份**：verify_frontend_headless.js 自带一份
 *   （所以它一直绿），13 个 JS 守卫各自手写沙盒（都没有 Vue）。两份谁也不校验
 *   谁，于是 headless 绿、守卫全崩，而没人发现。
 *
 *   ⇒ 现在只有这一份：headless 与所有 JS 守卫都 require 它。
 *     tests/check_js_guard_boot.py 会跑遍所有 check_*.js，任何"加载期崩溃"都判红。
 *
 * 语义边界（故意近似，别当成完整 Vue）：
 *   - ref：只追踪「整个 .value 被换掉」这一层，不做深层 proxy；写相同值不触发订阅。
 *   - computed：惰性 getter，每次读都重算（真 Vue 有缓存；桩不缓存，宁可多算）。
 *     求值抛异常返回 null —— computed 里读到半初始化状态是测试常态，不该把守卫炸掉。
 *   - watch：必须真的调回调。曾经写成 `watch: () => noop`，于是所有靠 watch 驱动的
 *     行为在无头环境里完全是瞎的，测试照样全绿（V11.22 踩过，见 headless 原注释）。
 *   - onMounted / createApp：只是钩子，由调用方决定收不收。
 */

var noop = function () {};

/**
 * @param {{onMounted?: function(function), onCreateApp?: function(Object)}} [hooks]
 * @returns {Object} 一个最小可用的 Vue 全局对象
 */
module.exports = function makeVue(hooks) {
    hooks = hooks || {};

    // ref 对象 -> { v, subs }。用 WeakMap 避免改动 ref 自身的形状（真 Vue 里 ref 是
    // 带 __v_isRef 的普通对象，多加一个属性不会报错，但会让"桩比真货多字段"更难发现）。
    var refState = new WeakMap();

    var nextTick = function (f) {
        if (typeof f === 'function') f();
    };

    var makeRef = function (v) {
        var st = { v: v, subs: [] };
        var r = {};
        Object.defineProperty(r, 'value', {
            get: function () { return st.v; },
            set: function (nv) {
                var old = st.v;
                st.v = nv;
                if (old === nv) return;          // 同值不触发：与 Vue 一致，也让 ticker 的
                                                 // "只在日期真变时写" 这条判据可被断言
                var subs = st.subs.slice();
                for (var i = 0; i < subs.length; i++) {
                    (function (w) {
                        if (w.sync) w.cb(nv, old);
                        else nextTick(function () { w.cb(nv, old); });
                    })(subs[i]);
                }
            },
            enumerable: true,
            configurable: true
        });
        refState.set(r, st);
        return r;
    };

    var makeWatch = function (src, cb, opts) {
        var w = { sync: !!(opts && opts.flush === 'sync'), cb: cb };
        var list = Array.isArray(src) ? src : [src];
        list.forEach(function (s) {
            var st = refState.get(s);
            if (st) st.subs.push(w);
        });
        return function () {
            list.forEach(function (s) {
                var st = refState.get(s);
                if (!st) return;
                var i = st.subs.indexOf(w);
                if (i >= 0) st.subs.splice(i, 1);
            });
        };
    };

    return {
        ref: makeRef,
        reactive: function (o) { return o; },

        computed: function (fn) {
            return {
                get value() {
                    try { return fn(); } catch (e) { return null; }
                }
            };
        },

        watch: makeWatch,
        nextTick: nextTick,

        onMounted: function (fn) {
            if (hooks.onMounted) hooks.onMounted(fn);
        },

        createApp: function (opts) {
            if (hooks.onCreateApp) hooks.onCreateApp(opts);
            return {
                mount: function () { return {}; },
                use: noop,
                component: noop,
                config: {},
                // V11.128：app.js 在 mount 前注册 v-press。没有这个方法就是启动期
                // TypeError —— 整轮回归变成"白屏"而不是"某节失败"，更难查。
                directive: noop
            };
        }
    };
};
