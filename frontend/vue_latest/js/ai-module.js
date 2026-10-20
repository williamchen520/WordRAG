/**
 * ai-module.js（V11.7 模块化拆分）
 *
 * 由 app.js 拆分而来。工厂函数接收 ctx（共享上下文），
 * 返回暴露给模板的方法。所有模块在 setup() 末尾统一创建。
 */
window.createAIModule = function(ctx) {
    var activeTab = ctx.activeTab;
    var aiEnabled = ctx.aiEnabled;
    var aiInput = ctx.aiInput;
    var aiLoading = ctx.aiLoading;
    var aiMessages = ctx.aiMessages;
    var aiModel = ctx.aiModel;
    var aiStatus = ctx.aiStatus;
    var loading = ctx.loading;
    var searchWord = ctx.searchWord;
    var soundEnabled = ctx.soundEnabled;
    var wordInfo = ctx.wordInfo;

        // V11.78：AI 有四态（off / local / online / auto），「没启用」的**原因不同**，
        // 给用户的话也必须不同 —— 以前不管什么原因都写「装 Ollama、拉模型、重启」，
        // 而 --ai off 的用户照着做一百遍也没用（后端根本不会连模型）。
        // ⚠️ 用普通变量而不是 ref：模块里不新建响应式（ref 只在 app.js 的 setup 里建），
        //    这里只在函数内部读一下，不需要驱动模板。
        var aiModeValue = '';
        var aiOffHint = function(data) {
            var mode = (data && data.mode) || aiModeValue || '';
            var detail = (data && (data.degrade_reason || data.reason)) || '';
            if (mode === 'off') {
                return '💤 当前是<b>无 AI 模式</b>（后端以 <code>--ai off</code> 启动）。<br><br>'
                    + '词典查询、单词本、背单词、词源/关系/搭配等全部照常可用；'
                    + '翻译仍会走模板 / 词条直查 / 术语表 / 翻译记忆这些<b>不花钱的层</b>；'
                    + '只有需要大模型的问答与分析不生成内容。<br><br>'
                    + '想要 AI：在「AI 设置」里切换模式，或让后端改用 <code>--ai local</code> / <code>--ai online</code>。';
            }
            if (detail) {
                return '⚠️ 暂时没有可用的模型后端。<br><br>原因：' + detail + '<br><br>'
                    + (mode === 'local'
                        ? '本地模式三步确认：<br>1. 已启动 <code>ollama serve</code><br>2. 已拉取模型 <code>ollama pull qwen2.5</code><br>3. 模型名与后端配置一致。'
                        : '检查「AI 设置」里的在线服务地址 / 模型名 / Key，或者改用本地模式。')
                    + '<br><br>词典主功能不受影响。';
            }
            return '⚠️ AI 功能未启用。词典主功能（查词 / 单词本 / 背单词）不依赖 AI，仍可正常使用。';
        };
        var checkAIStatus = function() {
            fetch('/api/ai/status')
                .then(function(response) { return response.json(); })
                .then(function(data) {
                    aiEnabled.value = data.enabled;
                    aiModeValue = data.mode || '';
                    if (data.enabled) {
                        aiStatus.value = '已启用';
                        aiModel.value = data.model || '';
                        // 添加欢迎消息
                        if (aiMessages.value.length === 0) {
                            aiMessages.value.push({
                                type: 'assistant',
                                content: '你好！我是你的英语词汇学习助手 📚<br><br>你可以问我任何关于英语单词的问题，比如：<br>• happy 和 glad 有什么区别？<br>• impossible 的词源是什么？<br>• 怎么记忆 biological 这个词？<br>• 给我几个用 emotional 的例句<br><br>我会结合本地词汇数据库，用通俗易懂的中文回答你的问题！'
                            });
                        }
                    } else {
                        aiStatus.value = (data.mode === 'off') ? '无 AI 模式' : '未启用';
                        aiModel.value = '';
                        aiMessages.value.push({
                            type: 'assistant',
                            content: aiOffHint(data)
                        });
                    }
                })
                .catch(function(e) {
                    aiStatus.value = '状态检查失败';
                    aiEnabled.value = false;
                });
        };
        var sendAIQuestion = function(question) {
            if (!question || !question.trim()) return;

            // 添加用户消息
            aiMessages.value.push({
                type: 'user',
                content: question
            });
            aiInput.value = '';

            // 如果AI未启用，显示提示
            if (!aiEnabled.value) {
                aiMessages.value.push({
                    type: 'assistant',
                    content: aiOffHint(null)
                });
                return;
            }

            // 显示加载中
            aiLoading.value = true;
            var loadingMsg = {
                type: 'assistant',
                content: '🤔 正在思考中，请稍候...',
                loading: true
            };
            aiMessages.value.push(loadingMsg);

            fetch('/api/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: question })
            })
            .then(function(response) { return response.json(); })
            .then(function(data) {
                // 移除加载消息
                aiMessages.value = aiMessages.value.filter(function(msg) {
                    return !msg.loading;
                });

                if (data.error) {
                    aiMessages.value.push({
                        type: 'error',
                        content: '❌ ' + data.error
                    });
                } else if (data.answer) {
                    // 格式化回答
                    var formattedAnswer = formatAIAnswer(data.answer);
                    aiMessages.value.push({
                        type: 'assistant',
                        content: formattedAnswer
                    });

                    // 显示查询信息
                    if (data.keywords && data.keywords.length > 0) {
                        aiMessages.value.push({
                            type: 'info',
                            content: '📊 提取关键词: ' + data.keywords.join(', ') + ' | 耗时: ' + data.query_time + '秒'
                        });
                    }
                } else if (data.ai && data.ai.enabled === false) {
                    // V11.78：这是**无 AI 模式**的正常返回（后端仍然查了库），
                    // 不是「未收到有效回答」—— 那条错误提示会让用户以为服务坏了。
                    aiMessages.value.push({
                        type: 'assistant',
                        content: aiOffHint(data.ai)
                    });
                    var _hits = (data.citations || []).length;
                    if (_hits > 0 || (data.keywords || []).length > 0) {
                        aiMessages.value.push({
                            type: 'info',
                            content: '📚 库内已检索到：关键词 ' + ((data.keywords || []).join(', ') || '—')
                                + ' ｜ 可引用条目 ' + _hits + ' 条 ｜ 耗时 ' + data.query_time + ' 秒'
                        });
                    }
                } else {
                    aiMessages.value.push({
                        type: 'error',
                        content: '❌ 未收到有效回答'
                    });
                }
            })
            .catch(function(e) {
                // 移除加载消息
                aiMessages.value = aiMessages.value.filter(function(msg) {
                    return !msg.loading;
                });
                aiMessages.value.push({
                    type: 'error',
                    content: '❌ 请求失败: ' + e.message
                });
            })
            .finally(function() {
                aiLoading.value = false;
            });
        };
        var formatAIAnswer = function(text) {
            if (!text) return '';
            var html = text;
            // 转义HTML
            html = html.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
            // 标题
            html = html.replace(/^### (.*$)/gm, '<h4>$1</h4>');
            html = html.replace(/^## (.*$)/gm, '<h4>$1</h4>');
            html = html.replace(/^# (.*$)/gm, '<h4>$1</h4>');
            // 粗体
            html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
            // 斜体
            html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
            // 无序列表
            html = html.replace(/^- (.*$)/gm, '<li>$1</li>');
            html = html.replace(/(<li>.*<\/li>\n?)+/g, '<ul>$&</ul>');
            // 有序列表
            html = html.replace(/^\d+\. (.*$)/gm, '<li>$1</li>');
            // 换行
            html = html.replace(/\n/g, '<br>');
            // 清理多余的br
            html = html.replace(/(<br>\s*){3,}/g, '<br><br>');
            return html;
        };
        var quickAIQuestion = function(template) {
            var word = searchWord.value || (wordInfo.value && wordInfo.value.word) || '';
            var question = template;
            if (word) {
                question = template.replace(/这个单词/g, '"' + word + '"');
            }
            sendAIQuestion(question);
        };
        var clearAIChat = function() {
            aiMessages.value = [];
            if (aiEnabled.value) {
                aiMessages.value.push({
                    type: 'assistant',
                    content: '聊天记录已清空。有什么关于英语单词的问题想问我吗？📚'
                });
            }
        };
        var initAudioContext = function() {
            if (!ctx.audioContext) {
                try {
                    ctx.audioContext = new (window.AudioContext || window.webkitAudioContext)();
                } catch (e) {
                    console.warn('Web Audio API不支持');
                }
            }
            // 如果是suspended状态，resume
            if (ctx.audioContext && ctx.audioContext.state === 'suspended') {
                ctx.audioContext.resume();
            }
            return ctx.audioContext;
        };
        // V11.7：参数改名 audioCtx，避免遮蔽工厂参数 ctx（调用方传入的是 AudioContext）
        // V11.29：playAISound 里的局部 var ctx 同样改名 actx —— 与全局 ctx 同名会让
        //        任何静态分析把 AudioContext 的 API 读成 ctx 依赖（实测 6 个「悬空读」）。
        var createWhiteNoise = function(audioCtx, duration) {
            var bufferSize = audioCtx.sampleRate * duration;
            var buffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate);
            var data = buffer.getChannelData(0);
            for (var i = 0; i < bufferSize; i++) {
                data[i] = Math.random() * 2 - 1;
            }
            return buffer;
        };
        var playAISound = function() {
            if (!soundEnabled.value) return;
            var actx = initAudioContext();
            if (!actx) return;

            var now = actx.currentTime;
            var duration = 2.5;  // 总时长2.5秒

            // ========== 1. 电流声（滋滋滋） ==========
            var noiseBuffer = createWhiteNoise(actx, duration);
            var noiseSource = actx.createBufferSource();
            noiseSource.buffer = noiseBuffer;

            // 带通滤波，让声音更像电流声
            var noiseFilter = actx.createBiquadFilter();
            noiseFilter.type = 'bandpass';
            noiseFilter.frequency.value = 2500;  // 中心频率
            noiseFilter.Q.value = 3;  // 品质因数

            // 用LFO调制滤波器频率，产生"滋滋滋"的变化
            var lfo = actx.createOscillator();
            lfo.type = 'sine';
            lfo.frequency.value = 12;  // 12Hz的调制频率
            var lfoGain = actx.createGain();
            lfoGain.gain.value = 800;  // 调制深度
            lfo.connect(lfoGain);
            lfoGain.connect(noiseFilter.frequency);

            // 电流声音量
            var noiseGain = actx.createGain();
            noiseGain.gain.setValueAtTime(0, now);
            noiseGain.gain.linearRampToValueAtTime(0.08, now + 0.1);  // 淡入
            noiseGain.gain.setValueAtTime(0.08, now + duration - 0.4);
            noiseGain.gain.linearRampToValueAtTime(0, now + duration);  // 淡出

            noiseSource.connect(noiseFilter);
            noiseFilter.connect(noiseGain);
            noiseGain.connect(actx.destination);

            // ========== 2. 摩斯码滴滴声 ==========
            var morseGain = actx.createGain();
            morseGain.gain.setValueAtTime(0, now);
            morseGain.gain.linearRampToValueAtTime(0.12, now + 0.05);
            morseGain.gain.setValueAtTime(0.12, now + duration - 0.3);
            morseGain.gain.linearRampToValueAtTime(0, now + duration);
            morseGain.connect(actx.destination);

            // 随机生成摩斯码序列（滴=短音，嗒=长音）
            var morseOsc = actx.createOscillator();
            morseOsc.type = 'square';  // 方波，更像电子声
            morseOsc.frequency.value = 950;  // 频率
            morseOsc.connect(morseGain);

            // 生成随机摩斯码序列
            var morseSequence = [];
            var t = 0.15;  // 起始时间
            while (t < duration - 0.5) {
                var isLong = Math.random() > 0.65;  // 35%概率是长音
                var toneDuration = isLong ? 0.18 : 0.07;  // 长音0.18秒，短音0.07秒
                var gap = 0.05 + Math.random() * 0.1;  // 间隔0.05-0.15秒

                // 随机变化频率，更有数据传输的感觉
                var freq = 850 + Math.random() * 300;
                morseOsc.frequency.setValueAtTime(freq, now + t);

                // 用gain控制摩斯码的开关（更精确）
                morseGain.gain.setValueAtTime(0.12, now + t);
                morseGain.gain.setValueAtTime(0, now + t + toneDuration);

                morseSequence.push({ time: t, duration: toneDuration, isLong: isLong });
                t += toneDuration + gap;
            }

            // ========== 3. 偶尔的高频脉冲（像数据突发） ==========
            var pulseCount = 2 + Math.floor(Math.random() * 3);  // 2-4个脉冲
            for (var i = 0; i < pulseCount; i++) {
                var pulseTime = 0.3 + Math.random() * (duration - 0.8);
                var pulseOsc = actx.createOscillator();
                pulseOsc.type = 'sine';
                pulseOsc.frequency.value = 1800 + Math.random() * 800;
                var pulseGain = actx.createGain();
                pulseGain.gain.setValueAtTime(0, now + pulseTime);
                pulseGain.gain.linearRampToValueAtTime(0.06, now + pulseTime + 0.01);
                pulseGain.gain.exponentialRampToValueAtTime(0.001, now + pulseTime + 0.15);
                pulseOsc.connect(pulseGain);
                pulseGain.connect(actx.destination);
                pulseOsc.start(now + pulseTime);
                pulseOsc.stop(now + pulseTime + 0.2);
            }

            // 启动所有声源
            noiseSource.start(now);
            noiseSource.stop(now + duration);
            lfo.start(now);
            lfo.stop(now + duration);
            morseOsc.start(now);
            morseOsc.stop(now + duration);
        };
        var toggleSound = function() {
            soundEnabled.value = !soundEnabled.value;
        };
        var switchTab = function(tabId) {
            activeTab.value = tabId;
            if (tabId === 'ai') {
                playAISound();
            }
        };
        var sendAIQuestionWithSound = function(question) {
            playAISound();
            sendAIQuestion(question);
        };

    return {
        checkAIStatus: checkAIStatus,
        sendAIQuestion: sendAIQuestion,
        formatAIAnswer: formatAIAnswer,
        quickAIQuestion: quickAIQuestion,
        clearAIChat: clearAIChat,
        initAudioContext: initAudioContext,
        createWhiteNoise: createWhiteNoise,
        playAISound: playAISound,
        toggleSound: toggleSound,
        switchTab: switchTab,
        sendAIQuestionWithSound: sendAIQuestionWithSound,
    };
};
