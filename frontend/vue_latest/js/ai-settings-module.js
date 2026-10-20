/**
 * ai-settings-module.js（V11.79）—— 「AI 设置」对话框
 *
 * 顶栏一个 ⚙️ 按钮 → 弹窗，里面能改：模式 / 服务商预设 / 本地地址与模型 /
 * 在线地址与模型与 Key / 测试连接 / 保存 / 清除配置 / 看当前状态。
 *
 * 四条边界（都是**安全边界**，不是风格问题）：
 *
 * 1. **前端不保存 Key，也不使用 Key**。Key 只活在 `aiSettings.apiKey` 这一个
 *    内存字段里，只有点「保存 / 测试」时才随 POST 发给**本机后端**；存完立刻清空，
 *    关弹窗也清空。**不写 localStorage / sessionStorage / cookie** —— 本地存储是
 *    同域任何脚本都读得到的，而这份 key 能花用户的钱。
 * 2. **前端不直连第三方大模型**。这个模块**一次 out-bound 请求都没有**：所有
 *    `fetch` 都打 `/api/ai/*`（见 `api.js` 的 `AIConfigAPI`）。真正的出网只有
 *    后端 `ai/providers.py` 一处 —— 否则「换后端只改配置」就成了空话。
 * 3. **读回来的配置里没有 key**。后端 `describe()` 只给 `key_set: true/false`，
 *    **连长度都不给**。所以这里显示的是固定掩码 `••••••••`，**不是**把真 key
 *    抹掉几位 —— 前端根本拿不到真 key，也就没有"回显一点"这回事。
 * 4. **不许把「测试」说成「保存」**。后端没有独立的探活接口，测试走的是
 *    `POST /api/ai/config` + `persist: false`：**不写盘，但会临时生效**。
 *    这一点在界面上必须**明说**（`testApplied` 那行黄字），否则用户以为
 *    "只是测一下"，实际运行的链路已经被换掉了。
 *
 * 另外两条与后端契约有关的**限制**（不是 bug，是后端有意为之）：
 *   - 后端拒绝空值：`local.model` / `online.model` 传空串会 400。所以「保存」
 *     只能**填/改**，不能**清空**某个地址或模型；表单里空着的字段**不发**。
 *   - 「清除配置」因此只能清掉 **Key** 并把模式切回 `auto`；在线地址与模型名
 *     会留在配置文件里（要彻底不用，把模式设成「无 AI」）。
 */

window.createAISettingsModule = function(ctx) {
    // ⚠️ 只读 ctx 上的那一个 reactive 对象（在 app.js 的 setup 里建）。
    //    模块里**不新建 ref** —— 与 origin / degree-scale 两个模块同一套约定。
    var aiSettings = ctx.aiSettings;

    // 固定掩码：不含任何真实字符，纯粹表示「这里有一份已保存的 Key」
    var MASK = '••••••••';

    // 服务商预设：**只用来填表**，不参与任何请求（出网地址永远以后端配置为准）。
    // `local` 预设填本地那一组字段，其余填在线那一组；`model` 是常见默认值，
    // 用户可以改成自己账号下真实存在的模型名。
    var PRESETS = [
        { id: 'local-ollama', label: '本地 Ollama（默认，不需要 Key）', mode: 'local',
          base: 'http://127.0.0.1:11434', model: 'qwen2.5' },
        { id: 'custom-online', label: '自定义（任何 OpenAI 兼容服务）', mode: 'online',
          base: '', model: '' },
        { id: 'openai', label: 'OpenAI', mode: 'online',
          base: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
        { id: 'deepseek', label: 'DeepSeek', mode: 'online',
          base: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
        { id: 'dashscope', label: '通义千问（DashScope 兼容模式）', mode: 'online',
          base: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
        { id: 'moonshot', label: '月之暗面 Kimi', mode: 'online',
          base: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k' },
        { id: 'zhipu', label: '智谱 GLM', mode: 'online',
          base: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4-flash' }
    ];

    var trim = function(s) { return (s === null || s === undefined) ? '' : String(s).trim(); };

    var say2 = function(text, isErr) {
        aiSettings.msg = text || '';
        aiSettings.msgErr = !!isErr;
    };

    // 「上次从后端读到 / 上次存上去」的快照 —— 只用来判断"改没改过"，
    // **不含 key**（key 前端拿不到，也不该拿）。
    var saved = {
        mode: 'auto', localBase: '', localModel: '',
        onlineBase: '', onlineModel: '', keySet: false
    };

    var modeLabel = function(m) {
        if (m === 'off') return '无 AI';
        if (m === 'local') return '本地模型';
        if (m === 'online') return '在线服务';
        if (m === 'auto') return '自动（本地优先）';
        return m || '未知';
    };

    var sourceLabel = function(s) {
        if (s === 'cli') return '命令行参数';
        if (s === 'file') return '配置文件';
        if (s === 'default') return '默认值';
        return s || '';
    };

    // 把后端 `describe()` + 可选 `status` 灌进表单。**apiKey 永远置空**。
    var _applyPayload = function(data) {
        var cfg = data || {};
        var local = cfg.local || {};
        var online = cfg.online || {};
        aiSettings.mode = cfg.mode || 'auto';
        aiSettings.localBase = local.base_url || '';
        aiSettings.localModel = local.model || '';
        aiSettings.onlineBase = online.base_url || '';
        aiSettings.onlineModel = online.model || '';
        aiSettings.keySet = !!online.key_set;
        aiSettings.apiKey = '';            // 不回填、不缓存、不留夜
        aiSettings.configPath = cfg.config_path || aiSettings.configPath;
        aiSettings.modeSource = cfg.mode_source || '';
        var st = cfg.status || (data && data.status) || null;
        if (st) aiSettings.status = st;
        saved = {
            mode: aiSettings.mode,
            localBase: aiSettings.localBase,
            localModel: aiSettings.localModel,
            onlineBase: aiSettings.onlineBase,
            onlineModel: aiSettings.onlineModel,
            keySet: aiSettings.keySet
        };
    };

    // 组请求体：**空字段不发**（后端拒绝空 model，发了就是 400）；
    // key 只有用户这次真的敲了才发。
    var _buildBody = function(persist) {
        var body = { mode: aiSettings.mode };
        var local = {};
        var online = {};
        if (trim(aiSettings.localBase)) local.base_url = trim(aiSettings.localBase);
        if (trim(aiSettings.localModel)) local.model = trim(aiSettings.localModel);
        if (trim(aiSettings.onlineBase)) online.base_url = trim(aiSettings.onlineBase);
        if (trim(aiSettings.onlineModel)) online.model = trim(aiSettings.onlineModel);
        if (trim(aiSettings.apiKey)) online.api_key = trim(aiSettings.apiKey);
        if (Object.keys(local).length) body.local = local;
        if (Object.keys(online).length) body.online = online;
        if (persist === false) body.persist = false;
        return body;
    };

    // 把 status.chain 翻成模板能直接渲染的行（中文与判定都在这里，模板保持"哑"）
    var _chainRows = function(chain) {
        var rows = [];
        for (var i = 0; i < (chain || []).length; i++) {
            var it = chain[i] || {};
            rows.push({
                label: it.label || it.name || '未命名后端',
                base_url: it.base_url || '',
                model: it.model || '',
                ok: !!it.ready,
                text: it.ready ? '可用' : '不可用',
                detail: it.detail || it.reason || '',
                ms: (typeof it.ms === 'number') ? Math.round(it.ms) : null,
                cached: !!it.cached
            });
        }
        return rows;
    };

    // ==================== 打开 / 关闭 / 读配置 ====================
    var openAISettings = function() {
        aiSettings.open = true;
        aiSettings.testChain = [];
        aiSettings.testApplied = false;
        say2('');
        loadAIConfig();
    };

    var closeAISettings = function() {
        aiSettings.open = false;
        aiSettings.apiKey = '';            // 关掉就不留在内存里
        aiSettings.testApplied = false;
    };

    var loadAIConfig = function() {
        aiSettings.loading = true;
        say2('');
        AIConfigAPI.getConfig().then(function(data) {
            _applyPayload(data);
        }).catch(function(e) {
            say2('读取配置失败：' + e.message, true);
        }).finally(function() {
            aiSettings.loading = false;
        });
    };

    // ==================== 服务商预设 ====================
    // 预设只改「表单里的值」，不发请求，也不代表后端已经切了服务商。
    var applyAISettingPreset = function() {
        var id = aiSettings.preset;
        var p = null;
        for (var i = 0; i < PRESETS.length; i++) {
            if (PRESETS[i].id === id) { p = PRESETS[i]; break; }
        }
        if (!p) return;
        // V11.81：低配机上点「本地 Ollama」——直接说清楚，别把表单改成一份注定连不上的配置
        if (p.mode === 'local' && !localAiAllowed.value) {
            say2('本机内存不足，本地模型已禁用：' + localAiReason.value, true);
            return;
        }
        aiSettings.mode = p.mode;
        if (p.mode === 'local') {
            if (p.base) aiSettings.localBase = p.base;
            if (p.model) aiSettings.localModel = p.model;
        } else {
            if (p.base) aiSettings.onlineBase = p.base;
            if (p.model) aiSettings.onlineModel = p.model;
        }
        say2('已套用预设「' + p.label + '」——还要点「保存」才会生效。');
    };

    // ==================== 测试连接 ====================
    // 走 persist:false：**不写盘**，但后端会立刻按这份配置重建降级链并真探活。
    // 所以结果里既有「能不能连上」，也有「服务现在实际在用谁」。
    var testAIConnection = function() {
        if (aiSettings.testing) return;
        aiSettings.testing = true;
        aiSettings.testChain = [];
        say2('正在测试（会真发一次探活请求，最多等 1.5 秒 × 后端个数）…');
        var body = _buildBody(false);
        body.persist = false;
        AIConfigAPI.saveConfig(body).then(function(data) {
            var st = data.status || null;
            aiSettings.status = st;
            aiSettings.keySet = !!(data.online && data.online.key_set);
            aiSettings.testChain = _chainRows(st && st.chain);
            aiSettings.testApplied = true;
            var any = false;
            for (var i = 0; i < aiSettings.testChain.length; i++) {
                if (aiSettings.testChain[i].ok) { any = true; break; }
            }
            say2(any
                ? '测试完成：有可用后端（见下方逐项结果）。注意：这次是**临时生效、未写盘**。'
                : '测试完成：**没有**任何可用后端 —— 问答与翻译的模型层会一直降级到「无 AI」。'
                  + '另外这次配置已临时生效、未写盘。', !any);
            // 让页面其它地方（AI 标签页的状态）也跟上真实情况
            if (ctx.checkAIStatus) ctx.checkAIStatus();
        }).catch(function(e) {
            say2('测试失败：' + e.message, true);
        }).finally(function() {
            aiSettings.testing = false;
        });
    };

    // ==================== 保存 ====================
    var saveAISettings = function() {
        if (aiSettings.saving) return;
        aiSettings.saving = true;
        say2('正在保存…');
        AIConfigAPI.saveConfig(_buildBody(true)).then(function(data) {
            _applyPayload(data);
            aiSettings.testChain = _chainRows((data.status && data.status.chain) || []);
            aiSettings.testApplied = false;
            var where = data.saved_to || aiSettings.configPath || '（未返回路径）';
            say2('已保存到 ' + where + '，立即生效（无需重启）。');
            if (ctx.checkAIStatus) ctx.checkAIStatus();
        }).catch(function(e) {
            say2('保存失败：' + e.message, true);
        }).finally(function() {
            aiSettings.saving = false;
        });
    };

    // ==================== 清除配置 ====================
    // 后端不允许空值，所以这里能清的只有 **Key**（clear_key）+ 模式回 auto。
    // 这一点在确认框里必须写清楚 —— 否则用户以为"清干净了"，而地址还留在文件里。
    var clearAISettings = function() {
        var tip = '清除配置会做两件事：\n'
            + '1) 删掉已保存在服务端的 API Key；\n'
            + '2) 把模式改回「自动（本地优先）」。\n\n'
            + '不会删：在线服务地址与模型名（后端不允许把这两项清空，'
            + '不想用在线就把模式选「无 AI」）。\n\n继续？';
        if (typeof window.confirm === 'function' && !window.confirm(tip)) {
            say2('已取消。');
            return;
        }
        if (aiSettings.clearing) return;
        aiSettings.clearing = true;
        say2('正在清除…');
        AIConfigAPI.saveConfig({ mode: 'auto', clear_key: true }).then(function(data) {
            _applyPayload(data);
            aiSettings.testChain = _chainRows((data.status && data.status.chain) || []);
            aiSettings.testApplied = false;
            say2('已清除 API Key，并把模式改回「自动（本地优先）」。');
            if (ctx.checkAIStatus) ctx.checkAIStatus();
        }).catch(function(e) {
            say2('清除失败：' + e.message, true);
        }).finally(function() {
            aiSettings.clearing = false;
        });
    };

    // ==================== V11.81：内存门禁 ====================
    // `aiSettings.sys` 来自 `/api/sysinfo` 的 mem 块。null（还没拉到 / 拉失败）
    // **一律当作允许** —— 「检测不出来」不等于「不满足」，锁死门禁会把正常用户挡在门外。
    var localAiAllowed = Vue.computed(function() {
        var s = aiSettings.sys;
        if (!s) return true;
        return s.local_ai_allowed !== false;
    });

    var localAiReason = Vue.computed(function() {
        var s = aiSettings.sys;
        if (!s || s.local_ai_allowed !== false) return '';
        // 数字只从后端来（`sysenv.MIN_LOCAL_AI_GB`）。这里**不写死 16**：
        // 两边各写一份，改一处忘一处就会出现「界面说够、后端说不够」。
        return s.reason || ('当前机器物理内存 ' + (s.total_gb || '?') + ' GB，'
            + '低于本地大模型建议的 ' + (s.min_local_ai_gb || '?') + ' GB。');
    });

    // 禁用时把「本地 Ollama」从预设下拉里拿掉 —— 留着能选却不能用的项，
    // 比直接不显示更让人困惑（用户会以为是 bug）。
    var aiPresetsAvailable = Vue.computed(function() {
        if (localAiAllowed.value) return PRESETS;
        return PRESETS.filter(function(p) { return p.mode !== 'local'; });
    });

    // ==================== 给模板用的派生文案 ====================
    // 一句话状态：优先说「实际在用谁」，降级必须**说出来**（静默降级是本项目反复踩的坑）。
    var aiSettingsSummary = Vue.computed(function() {
        var st = aiSettings.status || {};
        var out = {
            modeText: modeLabel(aiSettings.mode),
            sourceText: sourceLabel(st.mode_source || aiSettings.modeSource),
            activeText: '—',
            degraded: false,
            degradeText: '',
            keyText: aiSettings.keySet ? MASK : '未设置',
            notesText: (st.notes && st.notes.length) ? st.notes.join('；') : ''
        };
        if (!st || !st.mode) {
            out.activeText = '未知（读不到状态）';
            return out;
        }
        if (st.active === 'off' || !st.enabled) {
            out.activeText = '无（不调用任何模型）';
        } else {
            out.activeText = modeLabel(st.active) + (st.model ? ' · ' + st.model : '');
        }
        out.degraded = !!st.degraded;
        out.degradeText = st.degrade_reason || '';
        return out;
    });

    return {
        aiSettings: aiSettings,
        aiSettingsSummary: aiSettingsSummary,
        aiPresets: PRESETS,
        aiPresetsAvailable: aiPresetsAvailable,
        localAiAllowed: localAiAllowed,
        localAiReason: localAiReason,
        aiMask: MASK,
        openAISettings: openAISettings,
        closeAISettings: closeAISettings,
        loadAIConfig: loadAIConfig,
        applyAISettingPreset: applyAISettingPreset,
        testAIConnection: testAIConnection,
        saveAISettings: saveAISettings,
        clearAISettings: clearAISettings,
    };
};
