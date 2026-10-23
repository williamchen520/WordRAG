/**
 * consent-module.js（V11.81 第 3/5 项）—— 首次启动的免责声明 / 用户协议
 *
 * 一个全屏遮罩，**没有关闭按钮**：必须勾选「我已阅读并同意」再点「进入」。
 * 同意记录由后端落盘（`<用户目录>/consent.json`），按条款版本号判：
 * 文案改了 → 后端 `DOC_VERSION` 加一 → 老用户也会再看一次。
 *
 * 四条设计决定，都不是风格问题：
 *
 * 1. **条款正文放在前端**（下面这个 SECTIONS），版本号放在后端。
 *    正文放前端是因为「后端没起来」时也必须先把条款显示出来（那时候页面
 *    静态资源还是好的）；版本号放后端是因为**只能有一份**——两边各写一份，
 *    改一处忘一处就会出现「界面显示 1.0、文件里记的是 1.1」。
 *
 * 2. **显示是 fail-closed，记录是 fail-open**。
 *    后端读不到 / 读出错 → 照样弹（条款必须先看见）；
 *    但点「同意」写不进去时 → 把原因原样说出来，再给一条
 *    「仍然进入（本次不记录）」的路。理由：**一个永远关不掉的弹窗比没有弹窗
 *    更糟** —— 用户会认为程序坏了，然后来退款。那条路也不是静默绕过：
 *    它是一次显式点击，且会在 localStorage 记一笔，下次启动后端还说要同意时
 *    会自动补写一次，不会每次启动都拦。
 *
 * 3. **不读也不写 consent.json**。前端只打 `/api/app/firstrun` 与
 *    `/api/app/consent`，文件路径由后端给（`path` 字段）—— 打包后用户目录
 *    在哪只有后端知道（`paths.py`），前端猜出来的路径一定是错的。
 *
 * 4. **勾选状态不持久化**。localStorage 里只放「点了同意但没写成」的**版本号**，
 *    不放"已同意"这个结论 —— 结论只能由后端文件说了算。
 */

window.createConsentModule = function(ctx) {
    // 只读 ctx 上那一个 reactive 对象（在 app.js 的 setup 里建），不新建 ref。
    var consent = ctx.consent;

    // localStorage 的键：值是「没写进去的那一版条款版本号」。
    // 它只在 accept 失败后出现，写成功后立刻清掉。
    var LS_KEY = 'etymology.consent.pending';

    var _lsGet = function() {
        try {
            return (window.localStorage && window.localStorage.getItem(LS_KEY)) || '';
        } catch (e) {
            return '';                 // 无痕模式 / 被策略禁用：当没有
        }
    };

    var _lsSet = function(v) {
        try {
            if (!window.localStorage) return false;
            if (v) window.localStorage.setItem(LS_KEY, v);
            else window.localStorage.removeItem(LS_KEY);
            return true;
        } catch (e) {
            return false;
        }
    };

    // ==================== 条款正文 ====================
    // 改这里的任何一句话，都要同步把后端 `web_service/consent.py` 的
    // `DOC_VERSION` 加一 —— 否则老用户不会看到新条款（守卫 §4 会盯这条链路）。
    // v1.1（V11.92 起）：8 段，每段更短。四件事**不能删**（tests/check_consent_gate.js
    // §10.1–§10.5 钉着）：开源地址 / 「一键安装」的便利 / 「一对一技术支持」 /
    // 「API Key」与「费用」同段出现 / 「AGPL-3.0」。
    var SECTIONS = [
        {
            title: '1. 这是什么',
            paras: [
                '本程序是一个开源的英语词源查询工具：词库与检索服务都跑在你自己的电脑上，'
                + '输入一个单词即可查看词源链、同根词族、语义关系、搭配与真实语料例句。',
                '它不联网也能用，也没有账号：没有注册、没有登录、没有云端同步。'
            ]
        },
        {
            title: '2. 源码可查：AGPL-3.0-or-later',
            paras: [
                '本软件以 AGPL-3.0-or-later 发布：完整源码、构建脚本、词库处理流程都在仓库里，'
                + '可以自由查看、修改、再分发。',
                '开源地址：https://gitee.com/williamsucas/etymology-rag '
                + '—— 你在这里看到的每一句承诺，都可以在那个仓库里逐行核对。'
            ]
        },
        {
            title: '3. 商店版买到的是「省事」，不是「更多功能」',
            paras: [
                '本商店版本与上述开源仓库是同一份程序。我们额外做的只有几件事：'
                + '打成一个安装包（一键安装）、替你放好 4.57 GB 的词库、'
                + '提供一个双击就能用的快捷方式，以及由 Microsoft Store 负责的自动更新。',
                '它不包含开源版没有的功能，付费也不会解锁任何东西。'
                + '如果你愿意自己动手，完全可以免费从仓库获取源码自行构建。'
            ]
        },
        {
            title: '4. 不含一对一技术支持',
            paras: [
                '本商店版本不提供一对一技术支持、远程协助、定制开发或教学服务，也没有 7×24 客服。'
                + '使用中遇到的问题，请通过开源仓库的 Issue 反馈。',
                '程序本身会尽量把问题说清楚（例如崩溃时会把日志写到固定位置，界面「帮助」里'
                + '能一键打开那个目录），但它是软件，不是"有人随时待命"的服务。'
            ]
        },
        {
            title: '5. 在线 AI：API Key 与费用都由你自理',
            paras: [
                '「在线 AI」模式需要你自行申请第三方大模型服务的 API Key，'
                + '并由你自行承担该服务产生的费用。我们不提供任何默认密钥、不代充、不代付。',
                '请求由你的电脑直接发给你填写的服务商，我们既看不到、也不保存。'
                + '默认是「无 AI」模式：不填 Key 也能完整使用查词、词源、词族、搭配、'
                + '单词本与复习计划。'
            ]
        },
        {
            title: '6. 你的数据只在你自己的电脑上',
            paras: [
                '单词本、翻译记忆、AI 配置（含你填的 Key）与运行日志都在本机用户目录：'
                + '%LOCALAPPDATA%\\EtymologyRAG。除「在线 AI」模式会按你的配置访问'
                + '你指定的模型服务外，本程序不向外部发送任何数据。',
                '⚠️ 卸载会连同这些数据一起删除。重要内容请先导出（右栏「单词本 → 导出」），'
                + '或把整个目录复制一份备份。'
            ]
        },
        {
            title: '7. 内容仅供参考，不构成任何专业依据',
            paras: [
                '词库内容来自 ECDICT、Open English WordNet、CMUdict、wordfreq、SentiWordNet、'
                + 'Tatoeba、Brown / OANC 语料等公开数据源，经本地结构化处理。'
                + '词源与形态分析本质是"基于语料的整理与推断"，会有争议、会有缺漏、'
                + '会有不同学派的不同说法，请当作参考，不要当作规律。',
                '本程序的输出不构成考试答案、翻译定稿、医疗、法律、金融或任何其他'
                + '专业决策的依据。'
            ]
        },
        {
            title: '8. 免责与条款变更',
            paras: [
                '本程序按「现状」（as is）提供，不对特定用途的适用性、不间断运行或'
                + '结果准确性作出担保。因使用本程序产生的任何直接或间接损失，作者不承担责任。'
                + '请自行备份重要数据。',
                '条款有实质修改时版本号会变，届时会再弹一次请你重新确认 —— '
                + '不会用旧版本的同意替你默认接受新条款。'
            ]
        }
    ];

    // ==================== 「下面还有内容」提示 ====================
    // 为什么需要：条款正文 8 段 ≈ 940px，1366×768 的笔记本上正文区只有 ~430px
    // ——实测（CDP 量 `.consent-body`）：clientHeight 427 / scrollHeight 944。
    // 于是「7. 内容仅供参考」「8. 免责与条款变更」整段在折叠线以下，正文还在一句话中间被切断，
    // 只有一条 10px 的细滚动条暗示「还有东西」。用户第一眼会以为条款只写到第 6 条就没了
    // （—— 而那两段恰恰是免责声明最要紧的部分）。
    var CONSENT_BOTTOM_SLACK = 4;   // 4px 以内算「到底」：浏览器取整会差 1px

    /**
     * 纯函数：滚到底了吗？（无头可断言，不碰 DOM）
     * 三个边界要写清楚，否则「提示永远不消失」或「提示从不出现」都会发生：
     *   · 不需要滚（内容比容器矮）→ 算到底
     *   · 差 1~4px（浏览器取整）→ 算到底
     *   · 参数不合法（undefined / NaN）→ 算到底（宁可不提示，也不显示一条假的提示）
     */
    var consentIsAtBottom = function(scrollTop, clientHeight, scrollHeight, slack) {
        var s = (typeof slack === 'number' && isFinite(slack)) ? slack : CONSENT_BOTTOM_SLACK;
        if (!isFinite(scrollTop) || !isFinite(clientHeight) || !isFinite(scrollHeight)) return true;
        if (!(scrollHeight > clientHeight)) return true;
        return (scrollTop + clientHeight) >= (scrollHeight - s);
    };

    var onConsentScroll = function(ev) {
        var el = ev && ev.target;
        if (!el) return;
        consent.moreBelow = !consentIsAtBottom(el.scrollTop, el.clientHeight, el.scrollHeight);
    };

    // ==================== 读状态 ====================
    var loadConsent = function() {
        ConsentAPI.getFirstRun().then(function(d) {
            consent.docVersion = (d && d.doc_version) || '';
            consent.acceptedAt = (d && d.accepted_at) || '';

            var pending = _lsGet();
            if (d && d.needs_consent && pending && pending === consent.docVersion) {
                // 上次点了同意但没写进去（磁盘 / 网络）。这次**先放行、再补写**：
                // 不能因为一次写盘失败就每次启动都拦一遍。
                consent.needs = false;
                consent.agreed = true;
                ConsentAPI.accept().then(function(r) {
                    if (r && r.persisted) _lsSet('');
                }).catch(function() { /* 下次启动再补，不打扰用户 */ });
                return;
            }
            // fail-closed：后端说要弹就弹（`needs_consent !== false` 也算要弹）
            consent.needs = !(d && d.needs_consent === false);
            if (consent.needs) consent.moreBelow = true;   // 先假设「下面还有」，一滚到底就撤掉
        }).catch(function() {
            // 后端读不到：照样弹。条款必须先看见，而「进入」失败时走的是
            // 「仍然进入（本次不记录）」那条显式路径，不会把人锁死。
            consent.needs = true;
            consent.moreBelow = true;
            consent.docVersion = '';
        });
    };

    // ==================== 同意 ====================
    // `override === true` 是「写不进去时的那次显式放行」：只在 accept 已经失败、
    // 界面已经显示出原因之后才可能被点到（按钮由 consent.overridable 控制）。
    var acceptConsent = function(override) {
        if (consent.saving) return;
        if (!consent.agreed) {
            consent.error = '请先勾选「我已阅读并同意上述条款」。';
            return;
        }
        if (override) {
            _lsSet(consent.docVersion || '1');
            consent.needs = false;
            consent.error = '';
            return;
        }
        consent.saving = true;
        consent.error = '';
        ConsentAPI.accept().then(function(d) {
            consent.acceptedAt = (d && d.accepted_at) || '';
            if (d && d.persisted) {
                _lsSet('');
                consent.overridable = false;
                consent.needs = false;
            } else {
                // 后端连上了、但写不进磁盘：**原样说出来**，别假装成功。
                _lsSet(consent.docVersion || '1');
                consent.error = (d && d.error)
                    ? ('同意没能写入文件 —— ' + d.error
                       + ' 你可以再试一次，或选择「仍然进入（本次不记录）」。')
                    : '同意没能写入文件。你可以再试一次，或选择「仍然进入（本次不记录）」。';
                consent.overridable = true;
            }
        }).catch(function(e) {
            _lsSet(consent.docVersion || '1');
            consent.error = '记录失败：' + e.message
                + '。你可以再试一次，或选择「仍然进入（本次不记录）」。';
            consent.overridable = true;
        }).finally(function() {
            consent.saving = false;
        });
    };

    // 勾了 + 不在提交中 才让点「进入」。勾选本身不持久化（见文件头第 4 条）。
    var consentCanEnter = Vue.computed(function() {
        return !!consent.agreed && !consent.saving;
    });

    return {
        consent: consent,
        consentSections: SECTIONS,
        consentCanEnter: consentCanEnter,
        consentIsAtBottom: consentIsAtBottom,
        onConsentScroll: onConsentScroll,
        loadConsent: loadConsent,
        acceptConsent: acceptConsent,
    };
};
