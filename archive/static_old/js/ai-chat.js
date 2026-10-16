    // ========================================================================
    // AI 智能问答功能
    // ========================================================================

    const aiFab = document.getElementById('aiFab');
    const aiPanel = document.getElementById('aiPanel');
    const aiClose = document.getElementById('aiClose');
    const aiMessages = document.getElementById('aiMessages');
    const aiInput = document.getElementById('aiInput');
    const aiSend = document.getElementById('aiSend');
    const aiStatus = document.getElementById('aiStatus');
    const aiSuggestions = document.getElementById('aiSuggestions');

    let aiEnabled = false;

    // 检查 AI 功能状态
    async function checkAIStatus() {
        try {
            const response = await fetch('/api/ai/status');
            const data = await response.json();
            aiEnabled = data.enabled;
            if (data.enabled) {
                aiStatus.textContent = `已启用 · 模型: ${data.model || 'qwen-turbo'}`;
                aiFab.style.display = 'flex';
            } else {
                aiStatus.textContent = '未启用（请在启动时添加 --api-key 参数）';
                aiFab.style.display = 'flex'; // 还是显示，点击后提示
            }
        } catch (e) {
            aiStatus.textContent = '状态检查失败';
            aiEnabled = false;
        }
    }

    // 切换 AI 面板显示
    function toggleAIChat() {
        const aiPanel = document.getElementById('aiPanel');
        const aiFab = document.getElementById('aiFab');
        if (!aiPanel || !aiFab) return;
        aiPanel.classList.toggle('show');
        aiFab.classList.toggle('active');
        if (aiPanel.classList.contains('show')) {
            const aiInput = document.getElementById('aiInput');
            if (aiInput) aiInput.focus();
        }
    }

    aiFab.addEventListener('click', () => {
        toggleAIChat();
    });

    aiClose.addEventListener('click', () => {
        aiPanel.classList.remove('show');
        aiFab.classList.remove('active');
    });

    // 发送问题
    async function sendQuestion(question) {
        if (!question || !question.trim()) return;

        // 如果 AI 未启用，显示提示
        if (!aiEnabled) {
            addMessage('assistant', '⚠️ AI 功能未启用。<br><br>请在启动后端服务时添加 <code>--api-key</code> 参数配置通义千问 API Key：<br><br><code>python3 web_api.py --db ./data/vocabulary.db --api-key sk-你的API密钥</code>');
            return;
        }

        // 添加用户消息
        addMessage('user', question);
        aiInput.value = '';
        aiInput.style.height = 'auto';

        // 显示加载中
        const loadingMsg = addMessage('assistant', '🤔 正在思考中，请稍候...');
        loadingMsg.classList.add('loading');
        aiSend.disabled = true;

        try {
            const response = await fetch('/api/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: question })
            });

            const data = await response.json();

            // 移除加载消息
            loadingMsg.remove();

            if (data.error) {
                addMessage('error', `❌ ${data.error}`);
            } else if (data.answer) {
                // 格式化回答（简单的 Markdown 转 HTML）
                const formattedAnswer = formatAnswer(data.answer);
                addMessage('assistant', formattedAnswer);

                // 显示查询信息
                if (data.keywords && data.keywords.length > 0) {
                    const infoMsg = document.createElement('div');
                    infoMsg.className = 'ai-message assistant';
                    infoMsg.style.fontSize = '11px';
                    infoMsg.style.color = '#999';
                    infoMsg.style.marginTop = '-8px';
                    infoMsg.innerHTML = `📊 提取关键词: ${data.keywords.join(', ')} | 耗时: ${data.query_time}秒`;
                    aiMessages.appendChild(infoMsg);
                }
            } else {
                addMessage('error', '❌ 未收到有效回答');
            }
        } catch (e) {
            loadingMsg.remove();
            addMessage('error', `❌ 请求失败: ${e.message}`);
        } finally {
            aiSend.disabled = false;
            aiMessages.scrollTop = aiMessages.scrollHeight;
        }
    }

    // 添加消息到聊天窗口
    function addMessage(type, content) {
        const msg = document.createElement('div');
        msg.className = `ai-message ${type}`;
        msg.innerHTML = content;
        aiMessages.appendChild(msg);
        aiMessages.scrollTop = aiMessages.scrollHeight;
        return msg;
    }

    // 简单的 Markdown 格式化
    function formatAnswer(text) {
        if (!text) return '';
        let html = text;
        // 转义 HTML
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
        // 清理多余的 br
        html = html.replace(/(<br>\s*){3,}/g, '<br><br>');
        return html;
    }

    // 发送按钮点击
    aiSend.addEventListener('click', () => {
        sendQuestion(aiInput.value);
    });

    // 回车发送（Shift+Enter 换行）
    aiInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendQuestion(aiInput.value);
        }
    });

    // 自动调整输入框高度
    aiInput.addEventListener('input', () => {
        aiInput.style.height = 'auto';
        aiInput.style.height = Math.min(aiInput.scrollHeight, 100) + 'px';
    });

    // ========================================================================
    // AI 问答语音输入功能（中文识别）
    // ========================================================================
    let aiRecognition = null;
    let aiIsRecording = false;
    let aiFinalTranscript = '';  // 保存最终的识别结果

    // 初始化 AI 语音识别
    function initAiVoiceRecognition() {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            console.warn('当前浏览器不支持语音识别');
            const aiVoiceBtn = document.getElementById('aiVoiceBtn');
            if (aiVoiceBtn) {
                aiVoiceBtn.style.opacity = '0.3';
                aiVoiceBtn.title = '当前浏览器不支持语音识别，请使用 Chrome、Edge 或 Safari';
            }
            return false;
        }
        aiRecognition = new SpeechRecognition();
        aiRecognition.lang = 'zh-CN';  // 中文识别（AI问答主要用中文提问）
        aiRecognition.continuous = true;  // 连续识别，不自动停止
        aiRecognition.interimResults = true;  // 返回中间结果，实时显示
        aiRecognition.maxAlternatives = 1;

        aiRecognition.onresult = function(event) {
            let interimTranscript = '';
            for (let i = event.resultIndex; i < event.results.length; i++) {
                const transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {
                    aiFinalTranscript += transcript + ' ';
                } else {
                    interimTranscript += transcript;
                }
            }
            // 实时显示在输入框里（最终结果 + 中间结果）
            const displayText = (aiFinalTranscript + interimTranscript).trim();
            aiInput.value = displayText;
            // 自动调整高度
            aiInput.style.height = 'auto';
            aiInput.style.height = Math.min(aiInput.scrollHeight, 100) + 'px';
        };

        aiRecognition.onerror = function(event) {
            console.error('AI语音识别错误:', event.error);
            stopAiVoiceInput();
            if (event.error === 'not-allowed') {
                alert('请允许浏览器使用麦克风');
            } else if (event.error === 'no-speech') {
                alert('没有检测到语音，请再试一次');
            } else if (event.error === 'audio-capture') {
                alert('没有检测到麦克风设备');
            } else {
                alert('语音识别失败，请再试一次');
            }
        };

        aiRecognition.onend = function() {
            // 如果还在录音状态，自动重启（连续识别模式下，浏览器可能会自动停止，需要重启）
            if (aiIsRecording) {
                try {
                    aiRecognition.start();
                } catch (e) {}
            } else {
                // 用户手动停止了，处理最终结果
                processAiVoiceResult();
            }
        };

        return true;
    }

    // 处理AI问答语音识别结果
    function processAiVoiceResult() {
        let transcript = aiFinalTranscript.trim();
        console.log('AI语音识别最终结果:', transcript);
        if (!transcript) {
            alert('没有识别到语音内容');
            return;
        }
        // 去掉末尾的标点符号（句号、问号、感叹号、逗号、顿号等）
        transcript = transcript.replace(/[。？！，、；：,.!?;:]+$/g, '');
        // 去掉首尾空格，合并多个空格
        transcript = transcript.replace(/\s+/g, ' ').trim();
        console.log('AI语音识别处理后:', transcript);
        // 填入输入框
        aiInput.value = transcript;
        // 自动调整高度
        aiInput.style.height = 'auto';
        aiInput.style.height = Math.min(aiInput.scrollHeight, 100) + 'px';
        // 自动发送问题
        setTimeout(() => {
            sendQuestion(transcript);
        }, 500);
    }

    // 切换 AI 语音输入
    function toggleAiVoiceInput() {
        if (!aiRecognition) {
            const supported = initAiVoiceRecognition();
            if (!supported) {
                alert('当前浏览器不支持语音识别，请使用 Chrome、Edge 或 Safari');
                return;
            }
        }
        if (aiIsRecording) {
            stopAiVoiceInput();
        } else {
            startAiVoiceInput();
        }
    }

    // 开始 AI 语音输入
    function startAiVoiceInput() {
        if (!aiRecognition) return;
        try {
            aiFinalTranscript = '';  // 清空之前的结果
            aiInput.value = '';  // 清空输入框
            aiRecognition.start();
            aiIsRecording = true;
            const aiVoiceBtn = document.getElementById('aiVoiceBtn');
            if (aiVoiceBtn) {
                aiVoiceBtn.classList.add('recording');
                aiVoiceBtn.title = '正在聆听... 说完后再次点击按钮停止';
            }
        } catch (e) {
            console.error('启动AI语音识别失败:', e);
            alert('启动语音识别失败，请再试一次');
        }
    }

    // 停止 AI 语音输入
    function stopAiVoiceInput() {
        if (aiRecognition && aiIsRecording) {
            try {
                aiRecognition.stop();
            } catch (e) {}
        }
        aiIsRecording = false;
        const aiVoiceBtn = document.getElementById('aiVoiceBtn');
        if (aiVoiceBtn) {
            aiVoiceBtn.classList.remove('recording');
            aiVoiceBtn.title = '语音输入';
        }
    }

    // AI 语音按钮点击事件
    document.getElementById('aiVoiceBtn').addEventListener('click', toggleAiVoiceInput);

    // 页面加载完成后初始化 AI 语音识别
    document.addEventListener('DOMContentLoaded', function() {
        initAiVoiceRecognition();
    });

    // 建议问题点击
    aiSuggestions.addEventListener('click', (e) => {
        if (e.target.classList.contains('ai-suggestion')) {
            // 词源故事按钮（动态生成当前单词的词源故事）
            if (e.target.id === 'etymologyStoryBtn') {
                const word = currentWord || document.getElementById('searchInput').value.trim();
                if (word) {
                    sendQuestion(`给我讲讲 ${word} 的词源故事`);
                } else {
                    alert('请先搜索一个单词，再生成词源故事');
                }
                return;
            }
            // 构词法分析按钮（动态生成当前单词的构词法分析）
            if (e.target.id === 'morphologyBtn') {
                const word = currentWord || document.getElementById('searchInput').value.trim();
                if (word) {
                    sendQuestion(`分析一下 ${word} 的构词法`);
                } else {
                    alert('请先搜索一个单词，再进行构词法分析');
                }
                return;
            }
            // 同义词辨析按钮（动态生成当前单词的同义词辨析）
            if (e.target.id === 'synonymBtn') {
                const word = currentWord || document.getElementById('searchInput').value.trim();
                if (word) {
                    sendQuestion(`${word} 的同义词有哪些？请详细辨析它们之间的区别`);
                } else {
                    alert('请先搜索一个单词，再进行同义词辨析');
                }
                return;
            }
            // 记忆法推荐按钮（动态生成当前单词的记忆方法推荐）
            if (e.target.id === 'memoryBtn') {
                const word = currentWord || document.getElementById('searchInput').value.trim();
                if (word) {
                    sendQuestion(`怎么记忆 ${word} 这个单词？请推荐几种实用的记忆方法`);
                } else {
                    alert('请先搜索一个单词，再推荐记忆方法');
                }
                return;
            }
            // 智能例句按钮（动态生成当前单词的多种场景例句）
            if (e.target.id === 'exampleBtn') {
                const word = currentWord || document.getElementById('searchInput').value.trim();
                if (word) {
                    sendQuestion(`请给我一些 ${word} 这个单词的实用例句，按场景分类，每个例句带中文翻译`);
                } else {
                    alert('请先搜索一个单词，再生成例句');
                }
                return;
            }
            // 词义消歧按钮（根据上下文判断单词的准确含义）
            if (e.target.id === 'wsdBtn') {
                const word = currentWord || document.getElementById('searchInput').value.trim();
                if (word) {
                    // 弹出输入框，让用户输入包含这个单词的句子
                    const sentence = prompt(`请输入包含 "${word}" 的句子（用于判断这个单词在具体语境中的准确含义）：\n\n例如：I went to the bank to deposit money.\n（如果不输入句子，将只列出这个单词的所有主要含义）`, '');
                    if (sentence !== null) {
                        if (sentence.trim()) {
                            // 用户输入了句子，进行词义消歧
                            sendQuestion(`在句子"${sentence}"中，单词 "${word}" 是什么意思？请根据上下文判断它的准确含义，并说明判断依据。`);
                        } else {
                            // 用户没有输入句子，只列出所有含义
                            sendQuestion(`单词 "${word}" 有哪些主要含义？请列出每个含义的词性、中文释义、常见搭配和使用场景。`);
                        }
                    }
                } else {
                    alert('请先搜索一个单词，再进行词义消歧');
                }
                return;
            }
            const question = e.target.getAttribute('data-q');
            sendQuestion(question);
        }
    });

    // ========== 单词本/复习系统 ==========

    // 学习阶段配置
    const STAGE_CONFIG = {
        junior: { name: '初中', newWordGoal: 8, reviewLimit: 20, reviewCount: 8, interval: [1,2,4,7,15,30,60,90] },
        senior: { name: '高中', newWordGoal: 10, reviewLimit: 30, reviewCount: 7, interval: [1,2,4,7,15,30,60] },
        cet4: { name: '四级', newWordGoal: 12, reviewLimit: 40, reviewCount: 6, interval: [1,2,4,7,15,30] },
        cet6: { name: '六级', newWordGoal: 15, reviewLimit: 50, reviewCount: 6, interval: [1,2,4,7,15,30] },
        ielts: { name: '雅思', newWordGoal: 15, reviewLimit: 50, reviewCount: 5, interval: [1,2,4,7,15] },
        toefl: { name: '托福', newWordGoal: 15, reviewLimit: 50, reviewCount: 5, interval: [1,2,4,7,15] },
        kaoyan: { name: '考研', newWordGoal: 20, reviewLimit: 60, reviewCount: 5, interval: [1,2,4,7,15] },
        professional: { name: '专业词汇', newWordGoal: 8, reviewLimit: 30, reviewCount: 8, interval: [1,2,4,7,15,30,60,90] },
        daily: { name: '日常实用', newWordGoal: 8, reviewLimit: 30, reviewCount: 6, interval: [1,2,4,7,15,30] },
    };

    // 工具函数：日期处理
