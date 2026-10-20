/**
 * help-module.js（V11.81 第 4/5 项）—— 帮助与常见问题
 *
 * 顶栏一个「?」按钮 → 弹窗，里面是：环境信息（只读）+ 七条 FAQ + 开源地址。
 * 目标读者是**没装过 Python、不知道什么是 API Key** 的普通用户：
 * 商店版卖的是「双击就能用」，所以「出事了去哪看」必须写在程序里，
 * 不能只写在商品页上（商品页关掉就找不着了）。
 *
 * 五条设计决定，都不是风格问题：
 *
 * 1. **所有路径都问 `/api/sysinfo`，一个都不许写死**。
 *    打包后用户目录在哪由 `paths.py` 决定（`%LOCALAPPDATA%` 可被
 *    `ETYMOLOGY_USER_DIR` 改道，词库目录还能被 `--data-dir` 改）。
 *    帮助页写死一段 `%APPDATA%\\...` 等于给用户一条**通向空目录**的路 ——
 *    比不给更糟：他会以为日志真的不存在，然后放弃反馈。
 *    所以路径是「后端给什么显示什么」，拿不到就**明说拿不到**。
 *
 * 2. **「打开文件夹」只送键，不送路径**（`log` / `user` / `data`）。
 *    后端 `/api/app/open-folder` 的白名单是唯一防线：这个服务虽然只绑
 *    127.0.0.1，但同一台机器上的任何网页都能 POST 到它 ——
 *    前端若能传任意路径，就等于给本机开了个「打开任意目录」的入口。
 *    前端这里再挡一道（非法键**不发请求**），是纵深，不是重复。
 *
 * 3. **一个数字都不自己算**。内存门槛、系统版本结论、能不能开本地模型，
 *    全部显示后端 `sys.mem.reason` / `sys.os.text` 的原话。
 *    帮助页再写一句「需要 16 GB」，就会出现「帮助说 16、后端改成 24 之后
 *    帮助还在说 16」——本仓库已经因为「同一件事两份实现」栽过多次。
 *
 * 4. **只读**。这个模块不发任何写请求（唯一的 POST 是 open-folder，
 *    它只让资源管理器打开一个白名单目录，不改任何文件）。
 *    帮助页不应该成为「点一下顺手改了配置」的地方。
 *
 * 5. **打开才读，读到就缓存**。`/api/sysinfo` 在打开时打一次；
 *    再打开用缓存，只有点「刷新环境信息」才重读 —— 帮助页反复开关不该
 *    在服务端日志里刷出一串请求。
 */

window.createHelpModule = function(ctx) {
    // 只读 ctx 上那一个 reactive 对象（在 app.js 的 setup 里建），不新建 ref。
    var help = ctx.help;

    // 与后端 `/api/app/open-folder` 的白名单**同名**（顺序也照抄，便于对照）。
    var FOLDER_KEYS = ['log', 'user', 'data'];

    var OPEN_SOURCE = 'https://gitee.com/williamsucas/etymology-rag';

    // ==================== 路径 / 后端原话 ====================
    // 拿不到就直说，**不编一个看起来像真的路径**。
    var pathText = function(key) {
        if (!help.sys) {
            return help.loading ? '（正在读取…）' : '（读不到：点上方「刷新环境信息」再试）';
        }
        var p = (help.sys.paths || {})[key];
        return p || ('（后端没有返回 ' + key + '）');
    };

    // `{{token}}` 的取值：四个路径 + 一句后端原话（本地 AI 的判断）。
    var tokenText = function(key) {
        if (key === 'local_ai_reason') {
            var mem = (help.sys && help.sys.mem) || {};
            if (mem.local_ai_allowed === false) {
                return mem.reason || '本机不满足本地模型的运行条件。';
            }
            if (mem.local_ai_allowed === true) {
                return '本机满足本地模型的运行条件'
                    + '（这时候用不了，通常是 Ollama 没装 / 没启动，见下一条）。';
            }
            return '（读不到本机内存信息，判断不了）';
        }
        return pathText(key);
    };

    // 用函数式 replace：路径里出现 `$&` 之类也不会被当成替换模式。
    var fill = function(text) {
        return String(text).replace(/\{\{(\w+)\}\}/g, function(_m, key) {
            return tokenText(key);
        });
    };

    // ==================== FAQ 正文 ====================
    // ⚠️ 这里**只写能核对的事实**：路径用 {{token}}（后端给），
    //    判断用后端原话（{{local_ai_reason}}），数字不自己写。
    //    改这里的任何一条，都要顺手跑一遍 tests/check_help_gate.js。
    var FAQ = [
        {
            id: 'apikey',
            q: '怎么填 API Key？在线 AI 怎么打开？',
            a: [
                '顶栏点「⚙️ AI 设置」→ 模式选「在线服务」→ Base URL 填服务商给的地址'
                + '（通常以 /v1 结尾），模型名填你账号下真实存在的那个名字 → 粘贴 API Key'
                + ' → 点「🔌 测试连接」确认能通 → 点「💾 保存」。保存后立刻生效，不用重启。',
                'Key 只保存在本机的配置文件里，不会上传到本程序作者这边；'
                + '走网络的请求由本机后端直连你填的那家服务商。',
                '不填 Key 也完全能用：模式选「无 AI」时，查词、词源、同源词族、搭配、'
                + '单词本、背单词、模板翻译全都正常，只是没有模型生成的那段分析文字。',
                '费用与额度由你的服务商账户决定，本程序不经手、不代充、不提供 Key。'
            ],
            actions: [
                { label: '打开 AI 设置', kind: 'ai' }
            ]
        },
        {
            id: 'offline',
            q: '断网 / 没网能用吗？',
            a: [
                '能。词典、词源、搭配、语料全都在你本机的词库里查，不经过网络；'
                + '界面用到的两个前端库也已经随程序一起安装（不再从网上加载），'
                + '所以断网、公司防火墙拦 CDN 都不影响打开页面。',
                '唯一需要网络的是「在线服务」这一种 AI 模式 —— 因为它本来就要访问你填的那家服务商。'
            ],
            actions: []
        },
        {
            id: 'crash',
            q: '程序闪退 / 打不开，该看哪个日志？',
            a: [
                '崩溃日志在这里：{{crash_log}}',
                '同一个错误在 60 秒内只记一条（防止反复崩溃把磁盘写满），'
                + '所以看到的时间戳比较旧，不代表这次没记 —— 请以文件末尾那几条为准。',
                '同目录下 crash.log.1 是上一个滚动文件（每个文件到 1 MB 就滚动），'
                + 'console.log 是启动过程的标准输出（启动卡住 / 起不来时它更有用）。',
                '反馈问题时把 crash.log 和 console.log 一起发出来，比描述"打不开"有用得多。'
            ],
            actions: [
                { label: '打开日志文件夹', kind: 'folder', which: 'log' },
                { label: '打开用户数据目录', kind: 'folder', which: 'user' }
            ]
        },
        {
            id: 'localai',
            q: '为什么「本地模型」是灰的 / 用不了？',
            a: [
                '「本地模型」要在你自己机器上跑一个大模型，机器不够时程序会直接把它禁用'
                + '（设置里那一项是灰的）。本机的判断结果是：{{local_ai_reason}}',
                '如果内存够了还是连不上，通常是 Ollama 没装或没启动：'
                + '本地地址默认是 http://127.0.0.1:11434 ，用浏览器打开这个地址，'
                + '能返回一行 JSON 才算真的在跑。',
                '本地模型不可用不影响查词；也可以改用「在线服务」模式。'
            ],
            actions: [
                { label: '打开 AI 设置', kind: 'ai' }
            ]
        },
        {
            id: 'nodata',
            q: '查不到单词 / 提示「词库未安装」',
            a: [
                '程序在找这个文件：{{data_root}}\\unified_db\\vocabulary.db',
                '词库是单独的一个词库包（体积有好几个 GB），只装程序包是查不了词的 ——'
                + '请确认词库包装在了同一个目录下，或把词库目录放到程序旁边的 data 文件夹。',
                '词库装好了却查不到某个词，可能只是这个词没被收录：查不到不等于程序坏了。'
                + '可以换用搜索框的模糊匹配再试一次。'
            ],
            actions: [
                { label: '打开词库目录', kind: 'folder', which: 'data' }
            ]
        },
        {
            id: 'port',
            q: '双击图标后浏览器没反应 / 提示端口被占用',
            a: [
                '程序会自己从 5099 起找第一个空端口，找到才打开浏览器。'
                + '如果一直没打开，通常是安全软件拦了本地端口，或浏览器没有设默认值 ——'
                + '可以先手动访问 http://127.0.0.1:5099/ 看有没有页面。',
                '已经开着一个窗口时再双击图标，不会启动第二个服务，'
                + '而是把已经在跑的那个页面再打开一次（单实例，不会占两份内存）。',
                '只有在命令行用 --port 指定了端口、而那个端口被别的程序占着时，'
                + '程序才会弹窗后退出 —— 那种情况换一个端口重来即可。'
            ],
            actions: []
        },
        {
            id: 'backup',
            q: '单词本和 AI 配置怎么备份？',
            a: [
                '都在这一个目录里：{{user_dir}}',
                'vocab_user.db 是单词本，ai.json 是 AI 配置，consent.json 是条款同意记录，'
                + 'translation_tm.db 是翻译记忆。整个目录复制走就是完整备份，换机器时复制回去即可。',
                '卸载程序不会删这个目录；要彻底清空，只能你自己手动删除。'
            ],
            actions: [
                { label: '打开用户数据目录', kind: 'folder', which: 'user' }
            ]
        }
    ];

    // ==================== 计算属性 ====================
    var helpFaq = Vue.computed(function() {
        var out = [];
        for (var i = 0; i < FAQ.length; i++) {
            var it = FAQ[i];
            var paras = [];
            for (var j = 0; j < it.a.length; j++) paras.push(fill(it.a[j]));
            out.push({
                id: it.id,
                q: it.q,
                paras: paras,
                actions: it.actions || [],
                open: help.openFaq === it.id
            });
        }
        return out;
    });

    // 环境信息：**全部来自后端**（`/api/sysinfo`），拿不到就返回空数组，
    // 由模板显示「读不到」那一行 —— 不用假数据占位。
    var helpEnvRows = Vue.computed(function() {
        var sys = help.sys;
        if (!sys) return [];
        var os = sys.os || {};
        var mem = sys.mem || {};
        var rows = [
            { k: '操作系统', v: os.text || '（后端没返回）',
              note: (os.ok === false) ? '低于本程序要求（需要 Windows 10 及以上）' : '', which: '' },
            { k: '物理内存',
              v: (mem.total_gb === null || mem.total_gb === undefined)
                  ? '（读不到）' : (mem.total_gb + ' GB'),
              note: (mem.local_ai_allowed === false) ? '本地模型已禁用（查词不受影响）' : '',
              which: '' },
            { k: '运行方式', v: sys.frozen ? '安装版（打包）' : '源码运行', note: '', which: '' },
            { k: '词库目录', v: pathText('data_root'), note: '', which: 'data' },
            { k: '用户数据', v: pathText('user_dir'), note: '单词本 / AI 配置 / 同意记录', which: 'user' },
            { k: '日志目录', v: pathText('log_dir'), note: 'crash.log / console.log 在这里', which: 'log' },
            { k: '崩溃日志', v: pathText('crash_log'),
              note: '文件不存在 = 到目前为止没崩过', which: 'log' }
        ];
        return rows;
    });

    var helpFaqCount = Vue.computed(function() { return FAQ.length; });

    var helpOpenSource = OPEN_SOURCE;

    // ==================== 读系统信息 ====================
    // `force=false` 时命中缓存就不发请求（帮助页反复开关不该刷服务端日志）。
    var loadHelpSys = function(force) {
        if (help.loading) return;
        if (!force && help.sys) return;
        help.loading = true;
        help.err = '';
        SysInfoAPI.get().then(function(d) {
            help.sys = d || null;
        }).catch(function(e) {
            // 失败**保留旧的 sys**（有旧数据总比空着强），只把原因说出来。
            help.err = '读不到系统信息：' + e.message
                + '（下面的路径与内存信息可能显示不全，但「打开文件夹」仍可试）';
        }).finally(function() {
            help.loading = false;
        });
    };

    var refreshHelpSys = function() { loadHelpSys(true); };

    // ==================== 打开 / 关闭 ====================
    // `topic` 用于「从别处跳过来就展开那一条」（例如 AI 设置里点了「看帮助」）。
    var openHelp = function(topic) {
        help.open = true;
        help.folderMsg = '';
        help.folderErr = false;
        help.openFaq = topic ? String(topic) : '';
        loadHelpSys(false);
    };

    var closeHelp = function() {
        help.open = false;
        help.openFaq = '';
        help.folderMsg = '';
        help.folderErr = false;
    };

    var toggleHelpFaq = function(id) {
        help.openFaq = (help.openFaq === id) ? '' : String(id);
    };

    // ==================== 打开文件夹 ====================
    var openHelpFolder = function(which) {
        // 纵深第一道：非法键**不发请求**（后端还会再挡一次并回 400）。
        if (FOLDER_KEYS.indexOf(which) < 0) {
            help.folderMsg = '只能打开这几类目录：' + FOLDER_KEYS.join(' / ')
                + '（收到 ' + which + '）';
            help.folderErr = true;
            return;
        }
        if (help.folderBusy) return;
        help.folderBusy = which;
        help.folderMsg = '';
        help.folderErr = false;
        SysInfoAPI.openFolder(which).then(function(d) {
            help.folderMsg = '已在资源管理器里打开：' + ((d && d.path) || '（后端没返回路径）');
        }).catch(function(e) {
            // 后端的中文原因（目录不存在 / 没权限）原样显示，不吞。
            help.folderMsg = '打开失败：' + e.message;
            help.folderErr = true;
        }).finally(function() {
            help.folderBusy = '';
        });
    };

    // ==================== 跳到 AI 设置 ====================
    // ⚠️ 帮助页只负责「把人送过去」，不替他改配置。
    var helpOpenAISettings = function() {
        if (typeof ctx.openAISettings !== 'function') {
            help.folderMsg = '找不到 AI 设置入口（模块没有加载），请刷新页面后重试。';
            help.folderErr = true;
            return;
        }
        closeHelp();
        ctx.openAISettings();
    };

    return {
        help: help,
        helpFaq: helpFaq,
        helpFaqCount: helpFaqCount,
        helpEnvRows: helpEnvRows,
        helpOpenSource: helpOpenSource,
        openHelp: openHelp,
        closeHelp: closeHelp,
        toggleHelpFaq: toggleHelpFaq,
        loadHelpSys: loadHelpSys,
        refreshHelpSys: refreshHelpSys,
        openHelpFolder: openHelpFolder,
        helpOpenAISettings: helpOpenAISettings,
    };
};
